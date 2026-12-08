# -*- coding: utf-8 -*-
"""把词法层的C99标识符字母表机械生成为运行库的C静态数组（见.ai_changes/0.1/206一.6(b)）。

背景：string.isidentifier()原先只认ASCII，与语言的标识符规则不一致。语言的规则
由 lexer.py 的 `_C99_IDENTIFIER_LETTER_RANGES` 给出（C99附录D集合的BMP部分，由
探针对BMP的全部isalpha码点逐个以`zig cc -std=c99`编译实测得到，见.ai_changes/0.1/205），
运行库要把同一张表带进去，二者必须逐码点一致。本脚本是那张表的唯一生成入口：
    string.c 里的表由 `--emit` 的输出原样粘贴，`--check` 校验两边是否仍一致。

用法（在仓库根目录执行）：
    python build_tools/lib_tools/gen_c99_ident_table.py --emit    # 打印C表与注释（含标记行）
    python build_tools/lib_tools/gen_c99_ident_table.py --check   # 校验string.c中的表与lexer.py一致
退出码：--check 模式下发现不一致时为1，否则为0。
"""
from __future__ import annotations

import ast
import os
import re
import sys

REPO_ROOT: str = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LEXER_PATH: str = os.path.join(REPO_ROOT, "violac", "src", "frontend", "lexer.py")
STRING_C_PATH: str = os.path.join(REPO_ROOT, "viola_libs", "viola", "lang", "string.c")

# 生成区的起止标记：string.c里由这两个标记围起来的文本就是本脚本的输出，
# --check按同一对标记取出实际写进运行库的表来比较
BEGIN_MARK: str = "/* ==== 生成区开始：C99标识符字母表（由build_tools/lib_tools/gen_c99_ident_table.py生成） ==== */"
END_MARK: str = "/* ==== 生成区结束 ==== */"

# 每行排放的区间个数
RANGES_PER_LINE: int = 3


def collect_lexer_ranges() -> list[tuple[int, int]]:
    """从lexer.py取回C99标识符字母表的区间表（闭区间，按起点升序）。

    按AST取出模块级变量 `_C99_IDENTIFIER_LETTER_RANGES` 的字面量后解析，
    不import该模块：lexer.py用的是包内相对导入，单独import会失败。
    :return: (起点, 终点)列表。
    """
    with open(LEXER_PATH, encoding="utf-8") as file:
        tree = ast.parse(file.read())
    text: str | None = None
    for node in tree.body:
        # 该变量带类型注解（`_C99_IDENTIFIER_LETTER_RANGES: str = (...)`），
        # 故在AST里是AnnAssign；带与不带注解两种写法都认
        if isinstance(node, ast.AnnAssign):
            target = node.target
            value = node.value
        elif isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            value = node.value
        else:
            continue
        if (isinstance(target, ast.Name) and target.id == "_C99_IDENTIFIER_LETTER_RANGES"
                and value is not None):
            text = ast.literal_eval(value)
            break
    if text is None:
        raise SystemExit(f"FAIL: {LEXER_PATH} 中找不到 _C99_IDENTIFIER_LETTER_RANGES")
    ranges: list[tuple[int, int]] = []
    for item in text.split(","):
        if item == "":
            continue
        start, _, end = item.partition("-")
        ranges.append((int(start, 16), int(end, 16) if end != "" else int(start, 16)))
    ranges.sort()
    return ranges


def format_table(ranges: list[tuple[int, int]]) -> str:
    """把区间表排版为C数组文本（不含数组声明本身）。"""
    lines: list[str] = []
    for i in range(0, len(ranges), RANGES_PER_LINE):
        chunk = ranges[i:i + RANGES_PER_LINE]
        lines.append("    " + " ".join(f"{{0x{start:04X}, 0x{end:04X}}}," for start, end in chunk))
    return "\n".join(lines)


def emit(ranges: list[tuple[int, int]]) -> str:
    """生成写入string.c的完整文本块（含起止标记）。"""
    return "\n".join([
        BEGIN_MARK,
        "/* C99标识符字母表（C99附录D集合的BMP部分，闭区间，按起点升序）。",
        f"   共{len(ranges)}个区间、{sum(end - start + 1 for start, end in ranges)}个码点。",
        "   本表来自 lexer.py 的 `_C99_IDENTIFIER_LETTER_RANGES`：词法层据此判定标识符",
        "   字符，运行库的string.isidentifier()必须与之一致（见.ai_changes/0.1/206一.6(b)）。",
        "   改动需同步：先改lexer.py，再用本脚本的--emit重新生成此块（--check校验一致性）。 */",
        "static const violaC99IdentRange violaC99IdentifierLetterRanges[] = {",
        format_table(ranges),
        "};",
        END_MARK,
    ])


def extract_from_string_c() -> str:
    """取回string.c中生成区内的文本（不含标记行本身）。"""
    with open(STRING_C_PATH, encoding="utf-8") as file:
        content = file.read()
    begin = content.find(BEGIN_MARK)
    end = content.find(END_MARK)
    if begin < 0 or end < 0 or end < begin:
        raise SystemExit(f"FAIL: {STRING_C_PATH} 中找不到生成区标记")
    return content[begin + len(BEGIN_MARK):end]


def parse_c_ranges(text: str) -> list[tuple[int, int]]:
    """从C数组文本中解析出区间表。"""
    return sorted((int(start, 16), int(end, 16))
                  for start, end in re.findall(r"\{0x([0-9A-Fa-f]+),\s*0x([0-9A-Fa-f]+)\}", text))


def main() -> None:
    args: set[str] = set(sys.argv[1:])
    lexer_ranges: list[tuple[int, int]] = collect_lexer_ranges()
    if "--emit" in args or not args:
        print(emit(lexer_ranges))
        return
    if "--check" in args:
        c_ranges: list[tuple[int, int]] = parse_c_ranges(extract_from_string_c())
        only_lexer = sorted(set(lexer_ranges) - set(c_ranges))
        only_c = sorted(set(c_ranges) - set(lexer_ranges))
        print(f"lexer.py: {len(lexer_ranges)}个区间 / "
              f"{sum(end - start + 1 for start, end in lexer_ranges)}个码点")
        print(f"string.c: {len(c_ranges)}个区间 / "
              f"{sum(end - start + 1 for start, end in c_ranges)}个码点")
        print(f"差异: 仅lexer.py有{len(only_lexer)}个, 仅string.c有{len(only_c)}个")
        for item in only_lexer[:10]:
            print(f"  仅lexer.py: 0x{item[0]:04X}-0x{item[1]:04X}")
        for item in only_c[:10]:
            print(f"  仅string.c: 0x{item[0]:04X}-0x{item[1]:04X}")
        if only_lexer or only_c:
            print("FAIL: 两表不一致，请用--emit重新生成string.c中的生成区")
            raise SystemExit(1)
        print("OK: string.c中的C99标识符字母表与lexer.py逐区间一致")
        return
    raise SystemExit(f"未知参数: {' '.join(sorted(args))}（可用：--emit / --check）")


if __name__ == "__main__":
    main()
