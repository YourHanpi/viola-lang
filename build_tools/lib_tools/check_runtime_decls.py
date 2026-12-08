# -*- coding: utf-8 -*-
"""校验运行库原生函数的「.vla声明」与「C实现」是否一致（见.ai_changes/0.1/197一.4）。

背景：编译器对原生（声明式）函数的实参校验按其 .vla 声明进行，生成的调用
按声明拼写实参（形参按值、输出形参传地址）与返回值槽位。运行库的实现若与
声明不符（漏了输出形参、参数顺序不同、类型不同），编译器不会报错——调用点
与实现各自编译通过，行为在运行期才出问题（读到错误的寄存器/栈位置）。
本脚本把这条一致性检查自动化，供修改 .vla 声明或运行库实现后运行。

检查内容：
  1. 每条 .vla 声明都有同名的 C 实现，且参数表逐个一致
     （类型文本规范化后比较；参数名不参与比较）；
  2. 实现的返回类型为 void（Viola的函数一律经形参回传返回值）；
  3. 报告有 C 实现但没有 .vla 声明的函数（可能是漏了声明，也可能是运行库
     内部函数——仅提示，不判为失败）；
  4. viola_libs/viola/native_async.c 是否为生成器的最新输出（见.ai_changes/0.1/
     228一.35、二.2）：在临时文件里按DECL_FILES重新生成一次并逐字节比对，
     不一致即报"[过期]"——改了.vla却忘记重跑生成器时，在检查期就发现，
     而不是留到链接期报undefined symbol。
  5. ClassTypeInfo位置初始化器的字段数（.ai_changes/0.1/254二.5的答复"可以纳入
     检查"）：runtime.h里viola$dynamic$ClassTypeInfo的字段表是顺序约定，
     exception.c的12处位置初始化与definition.py给每个类生成的初始化模板
     都按位置书写；给结构体末尾加字段（如253的$clone）时漏改任何一处，
     C编译器只会警告/补零，运行期才表现为虚表错位。本项逐个比对初始化项
     数与字段数。

用法（在仓库根目录执行）：
    python build_tools/lib_tools/check_runtime_decls.py
退出码：0＝全部通过，1＝发现不一致。
"""
from __future__ import annotations

import io
import os
import re
import sys
import tempfile
from typing import Optional

# 复用异步包装生成器的解析器：类型映射与C名规则必须与它完全一致
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen_async_wrappers import (  # noqa: E402
    FuncDecl, collect_decls, namespace_of, parse_runtime_structs, render_output)

# 参与检查的声明文件（相对仓库根目录）：与gen_async_wrappers的用法一致。
# viola/lang/exception.vla自.ai_changes/0.1/218二.4起加入：原生绑定类Exception的
# 方法（__new__/what/__del__）也是"实现由运行库提供"的原生方法，此前不在清单里
# 既漏了检查、也漏了$async实现（用户代码`async string m = e.what();`在链接期报
# undefined symbol，见报告）。
DECL_FILES: list[str] = [
    os.path.join("viola", "math.vla"),
    os.path.join("viola", "stat.vla"),
    os.path.join("viola", "threads.vla"),
    os.path.join("viola", "lang.vla"),
    os.path.join("viola", "io.vla"),
    os.path.join("viola", "os.vla"),
    os.path.join("viola", "os", "path.vla"),
    os.path.join("viola", "lang", "exception.vla"),
    # JSON库的C助手声明（float64最短往返repr与单码元构串；270轮新增，与
    # gen_async_wrappers.py用法的文件清单保持一致）
    os.path.join("viola", "util", "json.vla"),
    # hashmap进程级随机key SipHash-2-4 C助手声明（字符串键，与异步包装清单一致）
    os.path.join("viola", "util", "hashmap.vla"),
]
# 运行库根目录（--root）与实现所在目录
LIBS_ROOT: str = os.path.join("viola_libs")
RUNTIME_DIR: str = os.path.join("viola_libs", "viola")
LISTENER_T: str = "viola$threads$Listener"
# ClassTypeInfo布局检查（检查内容5）：结构体定义在runtime.h，位置初始化器在
# 运行库.c（目前是exception.c的12处）与编译器definition.py的每类模板。
CLASS_TYPE_INFO_NAME: str = "viola$dynamic$ClassTypeInfo"
RUNTIME_HEADER: str = os.path.join(RUNTIME_DIR, "runtime.h")
COMPILER_CLASS_DEF_SRC: str = os.path.join("violac", "src", "backend", "definition.py")
# 允许实现与声明在参数名之外完全一致时，实现多出的"忽略"参数？不允许：
# 参数表必须逐个对应。


def normalize_type(text: str) -> str:
    """规范化C参数类型文本：去掉多余空白、去掉指针前的空格。

    比较的是类型而非拼写：`viola$lang$string *`与`viola$lang$string*`相同。
    const限定符参与比较（它与声明的写法一致时才会出现在实现里）。
    """
    return " ".join(text.replace("*", " * ").split()).replace(" *", "*").replace("* ", "*")


def split_top_level(text: str) -> list[str]:
    """按顶层逗号切分参数表（函数指针参数中的逗号不计）。"""
    result: list[str] = []
    depth: int = 0
    current: list[str] = []
    for c in text:
        if c in "([":
            depth += 1
        elif c in ")]":
            depth -= 1
        if c == "," and depth == 0:
            result.append("".join(current))
            current = []
            continue
        current.append(c)
    if "".join(current).strip() != "":
        result.append("".join(current))
    return result


def extract_signatures(text: str, c_name: str) -> list[tuple[str, str]]:
    """从C文本中取出某函数所有「定义」（非声明）的(返回类型, 参数表文本)。

    声明（以分号结尾、或带`extern`）与定义按参数表之后是否紧接`;`区分。
    """
    results: list[tuple[str, str]] = []
    index: int = 0
    while True:
        index = text.find(c_name, index)
        if index < 0:
            return results
        # 名字必须是独立标识符（前后不是标识符字符）
        before: str = text[index - 1] if index > 0 else " "
        after_index: int = index + len(c_name)
        after: str = text[after_index] if after_index < len(text) else " "
        if (before.isalnum() or before in "_$") or (after.isalnum() or after in "_$"):
            index = after_index
            continue
        if after != "(":
            index = after_index
            continue
        # 取出参数表（括号配对）
        depth: int = 0
        end: int = after_index
        while end < len(text):
            if text[end] == "(":
                depth += 1
            elif text[end] == ")":
                depth -= 1
                if depth == 0:
                    break
            end += 1
        if end >= len(text):
            return results
        params_text: str = text[after_index + 1:end]
        rest: str = text[end + 1:].lstrip()
        # 定义：参数表之后是`{`；声明：是`;`
        if rest.startswith("{"):
            # 返回类型：从本行行首到函数名
            line_start: int = text.rfind("\n", 0, index) + 1
            head: str = text[line_start:index].strip()
            results.append((normalize_type(head), params_text))
        index = end + 1


def expected_params(decl: FuncDecl) -> list[str]:
    """按声明推出实现应有的参数类型表（与编译器的调用约定一致）。"""
    result: list[str] = [t.calling for _, t in decl.args]
    result.extend(t.assigning for _, t in decl.rets)
    result.append(f"{LISTENER_T} *")
    return [normalize_type(x) for x in result]


def actual_params(params_text: str) -> list[str]:
    """取实现参数表的类型部分（去掉参数名）。"""
    result: list[str] = []
    for item in split_top_level(params_text):
        item = item.strip()
        if item == "":
            continue
        if item == "void":
            continue
        # 参数名位于末尾；函数指针参数（含括号）整体作为类型
        if "(" in item:
            result.append(normalize_type(item))
            continue
        parts = item.rsplit(None, 1)
        if len(parts) != 2:
            result.append(normalize_type(item))
            continue
        # 形如`T *name`时指针号属于类型（rsplit只按空白切分，`*`会跟着名字）
        name: str = parts[1]
        stars: str = ""
        while name.startswith("*"):
            stars += "*"
            name = name[1:]
        result.append(normalize_type(parts[0] + (" " + stars if stars != "" else "")))
    return result


def strip_comments_keep_lines(text: str) -> str:
    """去掉C块注释，但保留注释占用的换行数（使行号与源文件一致）。

    gen_async_wrappers.strip_c_comments会把整段注释（含其中的换行）删掉，
    后续按行号报告位置时会整体前移。本脚本的ClassTypeInfo检查要报
    `文件:行号`，故这里用等量换行代替注释。
    """
    result: list[str] = []
    index: int = 0
    while True:
        start: int = text.find("/*", index)
        if start < 0:
            result.append(text[index:])
            return "".join(result)
        result.append(text[index:start])
        end: int = text.find("*/", start + 2)
        if end < 0:
            return "".join(result)
        result.append("\n" * text.count("\n", start, end + 2))
        index = end + 2


def read_text(path: str) -> str:
    # newline=""：按原样读入，不依赖平台的换行翻译（仓库文件是LF）
    with io.open(path, encoding="utf-8", newline="") as f:
        return strip_comments_keep_lines(f.read())


def skip_c_lexeme(text: str, index: int) -> int:
    """跳过index处的字符串/字符字面量或注释，返回其后的位置（不跳过时返回index+1）。"""
    char: str = text[index]
    if char in "\"'":
        quote: str = char
        index += 1
        while index < len(text):
            if text[index] == "\\":
                index += 2
                continue
            if text[index] == quote:
                return index + 1
            index += 1
        return index
    if char == "/" and index + 1 < len(text):
        if text[index + 1] == "/":
            end: int = text.find("\n", index + 2)
            return len(text) if end < 0 else end + 1
        if text[index + 1] == "*":
            end = text.find("*/", index + 2)
            return len(text) if end < 0 else end + 2
    return index + 1


def split_initializer_items(body: str) -> list[str]:
    """按顶层逗号切分初始化器体（括号、字符串与注释里的逗号不计）。"""
    items: list[str] = []
    current: list[str] = []
    depth: int = 0
    index: int = 0
    while index < len(body):
        char: str = body[index]
        if char in "\"'/":
            end: int = skip_c_lexeme(body, index)
            current.append(body[index:end])
            index = end
            continue
        if char in "([{":
            depth += 1
            current.append(char)
        elif char in ")]}":
            depth -= 1
            current.append(char)
        elif char == "," and depth == 0:
            item: str = "".join(current).strip()
            if item != "":
                items.append(item)
            current = []
        else:
            current.append(char)
        index += 1
    item = "".join(current).strip()
    if item != "":
        items.append(item)
    return items


def extract_braced_body(text: str, open_index: int) -> Optional[str]:
    """取text[open_index]处`{`配对的括号体（不含两侧括号）；不配对时返回None。"""
    depth: int = 0
    index: int = open_index
    while index < len(text):
        char: str = text[index]
        if char in "\"'/":
            index = skip_c_lexeme(text, index)
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[open_index + 1:index]
        index += 1
    return None


# `viola$dynamic$ClassTypeInfo <变量名> = {`
CLASS_TYPE_INFO_INIT_RE = re.compile(
    r"\bviola\$dynamic\$ClassTypeInfo\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*\{")


def class_type_info_initializers(text: str) -> list[tuple[int, str, list[str]]]:
    """取出文本里所有ClassTypeInfo位置初始化器：(行号, 变量名, 顶层初始化项)。"""
    results: list[tuple[int, str, list[str]]] = []
    for match in CLASS_TYPE_INFO_INIT_RE.finditer(text):
        body: Optional[str] = extract_braced_body(text, match.end() - 1)
        if body is None:
            continue
        line: int = text.count("\n", 0, match.start()) + 1
        results.append((line, match.group(1), split_initializer_items(body)))
    return results


def compiler_vtable_initializer_items() -> tuple[Optional[list[str]], str]:
    """取definition.py里为每个类生成的位置初始化器模板的顶层项。

    文本形如`f"{{NULL, NULL, {kind_text}, ..., NULL}};"`：f-string的`{{`/`}}`
    是字面括号，`{kind_text}`等是编译期填写的一个初始化项。返回(项表, 说明)；
    找不到模板时项表为None，说明给出提示（不判为失败，便于重构生成代码）。
    """
    if not os.path.exists(COMPILER_CLASS_DEF_SRC):
        return None, f"[提示] 找不到 {COMPILER_CLASS_DEF_SRC}，跳过编译器侧检查"
    with io.open(COMPILER_CLASS_DEF_SRC, encoding="utf-8", newline="") as f:
        source: str = f.read()
    start: int = source.find('vtable_def: str = f"')
    if start < 0:
        return None, "[提示] definition.py中未找到vtable_def，跳过编译器侧检查"
    end: int = source.find("};", start)
    brace_start: int = source.find("{{", start)
    if end < 0 or brace_start < 0 or brace_start > end:
        return None, "[提示] definition.py的vtable_def中没有位置初始化模板，跳过编译器侧检查"
    brace_end: int = source.rfind("}}", brace_start, end + 1)
    if brace_end < 0:
        return None, "[提示] definition.py的vtable_def模板括号不完整，跳过编译器侧检查"
    # 去掉f-string的字面括号转义；`{kind_text}`等占位符保留为一个初始化项
    body: str = source[brace_start + 2:brace_end]
    return split_initializer_items(body), ""


def check_class_type_info_layout() -> tuple[list[str], list[str], int, int]:
    """检查ClassTypeInfo的位置初始化项数与runtime.h的字段数一致（检查内容5）。

    返回：(问题列表, 提示列表, 已检查的初始化器数, runtime.h的字段数)。
    """
    problems: list[str] = []
    notes: list[str] = []
    if not os.path.exists(RUNTIME_HEADER):
        return [f"[ClassTypeInfo] 找不到 {RUNTIME_HEADER}"], notes, 0, 0
    try:
        structs = parse_runtime_structs(RUNTIME_HEADER)
    except Exception as exc:  # 解析失败同样算检查失败，不向使用者抛traceback
        return [f"[ClassTypeInfo] 解析 {RUNTIME_HEADER} 失败：{exc}"], notes, 0, 0
    fields: list[str] = [name for name, _ in structs.get(CLASS_TYPE_INFO_NAME, [])]
    if not fields:
        return ([f"[ClassTypeInfo] {RUNTIME_HEADER} 中找不到 "
                 f"{CLASS_TYPE_INFO_NAME} 的结构体定义"], notes, 0, 0)
    checked: int = 0
    for root, _, files in os.walk(RUNTIME_DIR):
        for name in sorted(files):
            if not name.endswith(".c"):
                continue
            path: str = os.path.join(root, name)
            for line, variable, items in class_type_info_initializers(read_text(path)):
                checked += 1
                if len(items) != len(fields):
                    problems.append(
                        f"[ClassTypeInfo] {path.replace(os.sep, '/')}:{line} 的 "
                        f"{variable} 有 {len(items)} 个初始化项，"
                        f"{CLASS_TYPE_INFO_NAME} 有 {len(fields)} 个字段"
                        f"（{', '.join(fields)}）；给结构体增删字段后请同步更新")
    compiled_items, note = compiler_vtable_initializer_items()
    if compiled_items is None:
        notes.append(note)
    else:
        checked += 1
        if len(compiled_items) != len(fields):
            problems.append(
                f"[ClassTypeInfo] definition.py的vtable_def位置初始化模板有 "
                f"{len(compiled_items)} 项，{CLASS_TYPE_INFO_NAME} 有 {len(fields)} 个字段"
                f"（{', '.join(fields)}）；给结构体增删字段后请同步更新")
    return problems, notes, checked, len(fields)


def check_native_async_fresh(decls: list[FuncDecl]) -> Optional[str]:
    """检查提交的native_async.c是否为生成器的最新输出（见.ai_changes/0.1/228一.35、二.2）。

    用与生成器docstring相同的10个声明文件（即DECL_FILES；调用方已收集为decls）
    渲染一次，在临时文件里与viola_libs/viola/native_async.c逐字节比较（先按
    字节把行尾CRLF归一化为LF，避免Windows上的换行差异）。返回None表示一致，
    否则返回一行说明。临时文件在finally里删除。
    """
    target: str = os.path.join(RUNTIME_DIR, "native_async.c")
    if not os.path.exists(target):
        return f"[缺失] {target} 不存在（应由gen_async_wrappers.py生成）"
    try:
        generated: str = render_output(decls)
    except Exception as exc:  # 生成失败同样算检查失败，不向使用者抛traceback
        return f"[生成失败] 无法渲染native_async.c进行比对：{exc}"
    fd, tmp_path = tempfile.mkstemp(prefix="viola_native_async_", suffix=".c")
    os.close(fd)
    try:
        with open(tmp_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(generated)
        with open(tmp_path, "rb") as f:
            generated_bytes: bytes = f.read()
    finally:
        os.unlink(tmp_path)
    with open(target, "rb") as f:
        committed_bytes: bytes = f.read()
    generated_norm: bytes = generated_bytes.replace(b"\r\n", b"\n")
    committed_norm: bytes = committed_bytes.replace(b"\r\n", b"\n")
    if generated_norm == committed_norm:
        return None
    generated_lines: list[bytes] = generated_norm.split(b"\n")
    committed_lines: list[bytes] = committed_norm.split(b"\n")
    first: int = 0
    while first < len(generated_lines) and first < len(committed_lines) \
            and generated_lines[first] == committed_lines[first]:
        first += 1
    return (f"[过期] {target.replace(os.sep, '/')} 与生成器输出不一致"
            f"（第{first + 1}行起不同：生成{len(generated_lines)}行，"
            f"提交{len(committed_lines)}行）；在.vla里新增/改名原生函数后请重跑"
            "build_tools/lib_tools/gen_async_wrappers.py（命令见其docstring）")


def macro_generated(text: str, namespace_prefix: str) -> bool:
    """判断某命名空间的函数是否由宏批量生成（如math的MATH_UNARY_FUNC）。

    宏生成的实现取不到逐条的函数定义文本，无法逐个比较参数表；此时只要求
    宏定义体把该命名空间的函数名拼进C名（`void viola$math$##func_name(...)`）——
    宏体与`#define`行由续行反斜杠连成一片，故在整个文本里找该片段。
    """
    return namespace_prefix + "##" in text


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    repo_root: str = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    os.chdir(repo_root)
    decl_paths: list[str] = [os.path.join(LIBS_ROOT, p) for p in DECL_FILES]
    missing_files: list[str] = [p for p in decl_paths if not os.path.exists(p)]
    if missing_files:
        print("找不到声明文件：" + ", ".join(missing_files))
        return 1
    decls: list[FuncDecl] = collect_decls(decl_paths, LIBS_ROOT)
    # 运行库的全部C文本
    c_text: str = ""
    for root, _, files in os.walk(RUNTIME_DIR):
        for name in sorted(files):
            if name.endswith(".c"):
                c_text += read_text(os.path.join(root, name)) + "\n"
    problems: list[str] = []
    declared_names: set[str] = set()
    macro_count: int = 0
    for decl in decls:
        declared_names.add(decl.c_name)
        signatures: list[tuple[str, str]] = extract_signatures(c_text, decl.c_name)
        if len(signatures) == 0:
            # 宏批量生成的实现（math的VIOLA_MATH_UNARY/VIOLA_MATH_BINARY、
            # 226起min/max那20个重载的MATH_MINMAX_FUNC）没有逐条的定义文本：
            # 存在把本命名空间的函数名拼进C名的宏定义即认为已实现。
            # 命名空间前缀要先把重载序号`$_N`剥掉再取：`viola$math$min$_1`的
            # 前缀是`viola$math$`而非`viola$math$min$`（否则宏生成的**重载**
            # 会被误报为"缺少实现"，见.ai_changes/0.1/226）。
            macro_count += 1
            base_name: str = re.sub(r"\$_\d+$", "", decl.c_name)
            if macro_generated(c_text, base_name[:base_name.rfind("$") + 1]):
                continue
            problems.append(f"[缺少实现] {decl.src}（期望C函数 {decl.c_name}）")
            continue
        if len(signatures) > 1:
            problems.append(f"[重复定义] {decl.c_name} 在运行库中有 {len(signatures)} 个定义")
        return_type, params_text = signatures[0]
        if return_type != "void":
            problems.append(f"[返回类型] {decl.c_name} 的实现返回 {return_type}，应为 void")
        expected: list[str] = expected_params(decl)
        actual: list[str] = actual_params(params_text)
        if expected != actual:
            problems.append(
                f"[参数表] {decl.c_name}\n    声明推出：{expected}\n    实现导出：{actual}")
    # 反向检查：有实现而无声明
    for root, _, files in os.walk(RUNTIME_DIR):
        for name in sorted(files):
            if not name.endswith(".c"):
                continue
            text: str = read_text(os.path.join(root, name))
            for line_index, line in enumerate(text.split("\n")):
                stripped: str = line.strip()
                if not stripped.startswith("void viola$"):
                    continue
                # 形如 void viola$...(...) {  的函数定义
                paren: int = stripped.find("(")
                if paren < 0 or not stripped.rstrip().endswith("{"):
                    continue
                func_name: str = stripped[len("void "):paren].strip()
                if func_name in declared_names or func_name.endswith("$async"):
                    continue
                print(f"[提示] {name}:{line_index + 1} 有实现但.vla中无声明：{func_name}")
    # ClassTypeInfo的位置初始化器（见检查内容5）
    layout_problems, layout_notes, layout_checked, layout_fields = \
        check_class_type_info_layout()
    problems.extend(layout_problems)
    # native_async.c的新鲜度（见检查内容4）：与生成器输出比对
    stale = check_native_async_fresh(decls)
    if stale is not None:
        problems.append(stale)
    if len(problems) == 0:
        print(f"一致性检查通过：共校验 {len(decls)} 条原生函数声明"
              + (f"（其中 {macro_count} 条由宏批量生成，未逐条校验参数表）。" if macro_count else "。"))
        print("native_async.c 新鲜度检查通过：与生成器输出逐字节一致。")
        print(f"ClassTypeInfo 布局检查通过：{layout_checked} 处位置初始化器的字段数"
              f"与 runtime.h 的 {layout_fields} 个字段一致。")
        for note in layout_notes:
            print(note)
        return 0
    print(f"发现 {len(problems)} 处不一致：")
    for problem in problems:
        print("  " + problem)
    return 1


if __name__ == "__main__":
    sys.exit(main())
