# -*- coding: utf-8 -*-
"""文本处理的轻量工具（不依赖re模块）。

为将来能够自举，编译器不使用第三方库，也不使用C语言没有原生实现的
标准库功能（包括正则表达式，见README_zh.md与versions_dev_plan_zh.md
"漏洞修复"），故原先使用re模块的少量文本处理改为此处的手写实现。
"""


_KEEP_SETS: dict[str, frozenset[str]] = {}


def sanitize_c_identifier(text: str, keep: str = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
                                             "abcdefghijklmnopqrstuvwxyz0123456789_$",
                          replacement: str = "$") -> str:
    """把text中不属于keep的字符逐个替换为replacement，返回新字符串。

    等价于原先的re.sub(r"[^A-Za-z0-9_$]", "$", text)：逐个字符判断，
    非ASCII字符一律视为需要替换（Python的str.isalnum对非ASCII字符也返回True，
    故不能直接使用isalnum）。

    单字符对字符串keep的`in`是O(len(keep))的线性扫描；本函数在深嵌套类型的
    类型名生成里被调用上亿次（深度200的嵌套数组实测9千2百万次字符判断，见
    .ai_changes/0.1/247五·2），故把keep预先转成frozenset缓存（成员的判据与
    `c in keep`逐字等价，keep按原字符串作键）。
    """
    member_set: frozenset[str] | None = _KEEP_SETS.get(keep)
    if member_set is None:
        member_set = frozenset(keep)
        _KEEP_SETS[keep] = member_set
    return "".join(c if c in member_set else replacement for c in text)


def strip_trailing_overload_suffix(name: str) -> str:
    """去掉名称末尾连续的重载序号（形如"$_0"、"$_12"），返回裸名称。

    等价于原先的re.sub(r"(\\$_\\d+)+$", "", name)：末尾可能连续出现多个序号
    （声明时的前置序号与set_cls追加的序号），故需反复剥离直至不再变化。
    """
    end: int = len(name)
    while True:
        stripped: int = _strip_one_overload_suffix(name, end)
        if stripped == end:
            return name[:end]
        end = stripped


def _strip_one_overload_suffix(name: str, end: int) -> int:
    """若name[:end]以"$_<数字>"结尾，返回剥离该序号后的新末尾位置，否则返回end。"""
    digit_end: int = end
    while digit_end > 0 and name[digit_end - 1].isdigit() and name[digit_end - 1].isascii():
        digit_end -= 1
    if digit_end == end:
        return end
    # 数字之前应当是"$_"
    if digit_end < 2 or name[digit_end - 1] != "_" or name[digit_end - 2] != "$":
        return end
    return digit_end - 2


def find_placeholder(text: str, prefix: str = "@", suffix: str = "@") -> str:
    """查找文本中形如"@名称@"的占位符（名称由ASCII字母与下划线组成）。

    等价于原先的re.findall(r"@[a-zA-Z_]+@", text)的首个匹配，未找到时返回空串。
    用于检查模板替换后是否仍有未展开的占位符。
    """
    index: int = 0
    while True:
        start: int = text.find(prefix, index)
        if start < 0:
            return ""
        pos: int = start + len(prefix)
        name_end: int = pos
        while name_end < len(text) and _is_ascii_alpha_or_underscore(text[name_end]):
            name_end += 1
        if name_end > pos and text.startswith(suffix, name_end):
            return text[start:name_end + len(suffix)]
        index = start + 1


def _is_ascii_alpha_or_underscore(c: str) -> bool:
    """判断字符是否为ASCII字母或下划线（等价于正则的[a-zA-Z_]）。"""
    return c == "_" or ("a" <= c <= "z") or ("A" <= c <= "Z")


def renumber_marks(text: str, prefix: str = "$$_MARK_") -> str:
    """将文本中的调试标记占位名（$$_MARK_<数字>_<数字>）按出现顺序重编号。

    等价于原先的re.sub(r"\\$\\$_MARK_\\d+_\\d+", ...)：占位名由符号表序号与
    符号表内编号构成，并行编译下同一符号在不同线程中的编号可能不同；按各自
    出现的顺序统一重编号，可使同一编译单元内的标记编号与线程交错无关
    （见.ai_changes/0.1/117、123）。同一占位名只分配一个编号。
    """
    mapping: dict[str, str] = {}
    result: list[str] = []
    index: int = 0
    while True:
        start: int = text.find(prefix, index)
        if start < 0:
            result.append(text[index:])
            return "".join(result)
        end: int = _match_mark_placeholder(text, start, prefix)
        if end < 0:
            # 不是占位名：原样输出该前缀，继续向后查找
            result.append(text[index:start + len(prefix)])
            index = start + len(prefix)
            continue
        name: str = text[start:end]
        if name not in mapping:
            mapping[name] = f"$$_MARK_{len(mapping)}"
        result.append(text[index:start])
        result.append(mapping[name])
        index = end


def _match_mark_placeholder(text: str, start: int, prefix: str) -> int:
    """若text[start:]是"<prefix><数字>_<数字>"，返回其结束位置，否则返回-1。"""
    pos: int = start + len(prefix)
    pos = _skip_ascii_digits(text, pos)
    if pos == start + len(prefix) or not text.startswith("_", pos):
        return -1
    second_start: int = pos + 1
    pos = _skip_ascii_digits(text, second_start)
    if pos == second_start:
        return -1
    return pos


def _skip_ascii_digits(text: str, pos: int) -> int:
    """从pos起跳过连续的ASCII数字，返回第一个非数字字符的位置。"""
    while pos < len(text) and "0" <= text[pos] <= "9":
        pos += 1
    return pos


def iter_cpart_static_function_names(text: str) -> "Iterator[str]":
    """按出现顺序产出cpart文本里以static定义的C函数名（同一名字可重复出现）。

    等价于原先的re.finditer(
    r"\\bstatic\\b[^;{}]*?\\b([A-Za-z_$][A-Za-z0-9_$]*)\\s*\\(", text)逐个匹配的
    group(1)（收集"绑定到本模块模块级cpart块里static定义的C函数"的名字以抑制其
    头文件同步原型，见.ai_changes/0.1/247五·D9；re模块的整体移除见0.1漏洞修复）：
    先定位作为独立单词的"static"（re的\\b以ASCII字母、数字与下划线为单词字符，
    '$'不是），再在该static之后、遇到';''{''}'之前的第一个"标识符+可选空白+("处
    取标识符为函数名；一次匹配消费到左括号为止，下一次查找从左括号之后继续，
    与finditer的非重叠语义一致。

    未命中的标识符按整词推进而不是逐字符回溯：被跳过的标识符内部不存在下一个
    合法的匹配起点——re的\\b要么在标识符之首（两种推进方式都会把它作为起点尝试
    一次，结果相同），要么紧跟在'$'之后，而后一种情况下该子标识符与完整标识符
    面对同样的后继文本：完整标识符匹配失败时子标识符同样失败。空白按C源码的
    ASCII空白（空格与\\t\\r\\n\\f\\v）判断；Python的\\s还匹配少量Unicode空白字符，
    cpart里的C代码不会包含它们。
    """
    length: int = len(text)
    index: int = 0
    while True:
        start: int = text.find("static", index)
        if start < 0:
            return
        after: int = start + len("static")
        if _is_re_word_char_at(text, start - 1) or _is_re_word_char_at(text, after):
            # 不是独立的"static"单词：\bstatic\b不在此处匹配
            index = start + 1
            continue
        pos: int = after
        # 未命中（遇到';''{''}'或到文本末尾）时从该static之后继续找下一个；
        # 命中时改为左括号之后（非重叠）
        resume: int = start + 1
        while pos < length:
            ch: str = text[pos]
            if ch == ";" or ch == "{" or ch == "}":
                # 到声明头结束都未见到函数名：[^;{}]*?不跨过这三类字符
                break
            if ch == "$":
                # '$'不是re的单词字符：\b要求前一字符是单词字符才能在'$'处开始
                if not _is_re_word_char_at(text, pos - 1):
                    pos += 1
                    continue
            elif not _is_ascii_alpha_or_underscore(ch) or _is_re_word_char_at(text, pos - 1):
                # 非标识符起点（含数字：标识符首字符不含数字），或字母/下划线的
                # 前一字符是单词字符（\b不成立）——逐字符前进，与re一致
                pos += 1
                continue
            end: int = pos + 1
            while end < length and _is_c_identifier_body(text[end]):
                end += 1
            name: str = text[pos:end]
            skip: int = end
            while skip < length and text[skip] in " \t\n\r\f\v":
                skip += 1
            if skip < length and text[skip] == "(":
                yield name
                resume = skip + 1
                break
            # 该标识符后不是左括号：整词推进（等价性见docstring）
            pos = end
        index = resume


def _is_c_identifier_body(c: str) -> bool:
    """判断字符是否为本仓库C标识符字符集（含'$'）的非首字符。"""
    return _is_ascii_alpha_or_underscore(c) or ("0" <= c <= "9") or c == "$"


def _is_re_word_char_at(text: str, index: int) -> bool:
    """按re的\\b语义判断text[index]是否为单词字符（ASCII字母、数字与下划线；
    '$'不是）。index越界时视为非单词字符——字符串首尾的虚拟邻字符按此处理。"""
    if index < 0 or index >= len(text):
        return False
    char: str = text[index]
    return _is_ascii_alpha_or_underscore(char) or ("0" <= char <= "9")
