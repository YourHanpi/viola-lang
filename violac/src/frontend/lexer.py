# -*- coding: utf-8 -*-
from .utils import TokenStreamIO
from utils import SourceInfo, CompilerException, COMPILER_PARAMS, VIOLA_INIT
from utils.file_marks import TOKEN_POSTFIX, CACHE_DIR, remove_file_lock, get_cache_path
from utils.cache_io import acquire_file_lock
from utils.compiler_fingerprint import (
    dependency_source_stamp, cache_matches_dependency_sources,
    write_cache_dependency_fingerprint)
from utils.fsm import Token, StateNode, FSM
from utils.logger import Logger
from utils.task import TaskResult, TaskResultState

import bisect
import os
from typing import Optional


# 标识符字符的判定（见.ai_changes/0.1/205，即205.txt二.3的答复"允许BMP字符、非BMP报错"）。
#
# C99 6.4.2.1允许标识符中出现非ASCII字符，但只限附录D（由ISO 10646-1:1993派生）
# 列出的那些；集合之外的字符由C编译器直接报硬错误——clang在-std=c99/-std=gnu99下
# 报`character <U+FF21> not allowed in an identifier`，-std=c11起才放宽到全部
# Unicode字母。因此词法层不能按Python的str.isalpha()放行：它覆盖全部Unicode字母，
# 于是C99不接受的字符（C99之后新增的字母，如扩充B区汉字U+9FA6、U+2E80、U+2C60、
# ẞ U+1E9E、拉丁扩展U+1D49、全角Ａ U+FF21、罗马数字U+2160等14446个码点）也会被
# 当成字母写进C标识符，最终由C编译器报一条与源码位置/原因都无关的错误。
#
# 下表是C99集合的BMP部分（十六进制码点闭区间），由探针对BMP的全部48921个isalpha
# 码点逐个以`zig cc -std=c99`编译实测得到（接受34475个，其余14446个被C编译器拒绝；
# 判定只把`error:`计为拒绝——U+01C3"ǃ"clang接受但会告-Wunicode-homoglyph，
# 首轮扫描曾把它误并入拒绝集，见c_ident_rescan.py的复核）。词法层据此判定标识符
# 字符，集合外的字符一律在词法阶段报错，于是"能通过词法层的标识符，其C标识符C99
# 必定接受"。实测数据与扫描脚本见 scratch_projects/ai205b_bmp1
# （c_ident_scan.py/c_ident_rescan.py/c_ident_table2.py）。
_C99_IDENTIFIER_LETTER_RANGES: str = (
    "00AA,00B5,00BA,00C0-00D6,00D8-00F6,00F8-01F5,01FA-0217,0250-02A8,02B0-02B8,02BB,02BD-02C1,"
    "02D0-02D1,02E0-02E4,037A,0386,0388-038A,038C,038E-03A1,03A3-03CE,03D0-03D6,03DA,03DC,03DE,03E0,"
    "03E2-03F3,0401-040C,040E-044F,0451-045C,045E-0481,0490-04C4,04C7-04C8,04CB-04CC,04D0-04EB,"
    "04EE-04F5,04F8-04F9,0531-0556,0559,0561-0587,05D0-05EA,05F0-05F2,0621-063A,0640-064A,0671-06B7,"
    "06BA-06BE,06C0-06CE,06D0-06D3,06D5,06E5-06E6,0905-0939,093D,0950,0958-0961,0985-098C,098F-0990,"
    "0993-09A8,09AA-09B0,09B2,09B6-09B9,09DC-09DD,09DF-09E1,09F0-09F1,0A05-0A0A,0A0F-0A10,0A13-0A28,"
    "0A2A-0A30,0A32-0A33,0A35-0A36,0A38-0A39,0A59-0A5C,0A5E,0A74,0A85-0A8B,0A8D,0A8F-0A91,0A93-0AA8,"
    "0AAA-0AB0,0AB2-0AB3,0AB5-0AB9,0ABD,0AD0,0AE0,0B05-0B0C,0B0F-0B10,0B13-0B28,0B2A-0B30,0B32-0B33,"
    "0B36-0B39,0B3D,0B5C-0B5D,0B5F-0B61,0B83,0B85-0B8A,0B8E-0B90,0B92-0B95,0B99-0B9A,0B9C,0B9E-0B9F,"
    "0BA3-0BA4,0BA8-0BAA,0BAE-0BB5,0BB7-0BB9,0C05-0C0C,0C0E-0C10,0C12-0C28,0C2A-0C33,0C35-0C39,"
    "0C60-0C61,0C85-0C8C,0C8E-0C90,0C92-0CA8,0CAA-0CB3,0CB5-0CB9,0CDE,0CE0-0CE1,0D05-0D0C,0D0E-0D10,"
    "0D12-0D28,0D2A-0D39,0D60-0D61,0E01-0E30,0E32-0E33,0E40-0E46,0E81-0E82,0E84,0E87-0E88,0E8A,0E8D,"
    "0E94-0E97,0E99-0E9F,0EA1-0EA3,0EA5,0EA7,0EAA-0EAB,0EAD-0EAE,0EB0,0EB2-0EB3,0EBD,0EC0-0EC4,0EC6,"
    "0EDC-0EDD,0F00,0F40-0F47,0F49-0F69,0F88-0F8B,10A0-10C5,10D0-10F6,1E00-1E9B,1EA0-1EF9,1F00-1F15,"
    "1F18-1F1D,1F20-1F45,1F48-1F4D,1F50-1F57,1F59,1F5B,1F5D,1F5F-1F7D,1F80-1FB4,1FB6-1FBC,1FBE,"
    "1FC2-1FC4,1FC6-1FCC,1FD0-1FD3,1FD6-1FDB,1FE0-1FEC,1FF2-1FF4,1FF6-1FFC,207F,2102,2107,210A-2113,"
    "2115,2119-211D,2124,2126,2128,212A-212D,212F-2131,2133-2138,3005-3006,3041-3093,30A1-30F6,30FC,"
    "3105-312C,4E00-9FA5,AC00-D7A3"
)
_ASCII_LETTERS: str = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
_ASCII_DIGITS: str = "0123456789"


def _parse_code_point_ranges(text: str) -> tuple[tuple[int, int], ...]:
    """
    把"XXXX,YYYY-ZZZZ,..."形式的码点表解析为(起点, 终点)元组（闭区间）。
    :param text: 码点表，逗号分隔，单点写作"XXXX"，区间写作"YYYY-ZZZZ"。
    :return: 按起点升序排列的区间元组。
    """
    ranges: list[tuple[int, int]] = []
    for item in text.split(","):
        if item == "":
            continue
        start, _, end = item.partition("-")
        ranges.append((int(start, 16), int(end, 16) if end != "" else int(start, 16)))
    ranges.sort()
    return tuple(ranges)


_C99_IDENTIFIER_LETTERS: tuple[tuple[int, int], ...] = _parse_code_point_ranges(_C99_IDENTIFIER_LETTER_RANGES)
# 各区间的起点，供二分查找定位（区间数很少，逐个比较亦可，但二分更直观地表明是有序表）
_C99_IDENTIFIER_LETTER_BOUNDS: tuple[int, ...] = tuple(r[0] for r in _C99_IDENTIFIER_LETTERS)


def _is_c99_identifier_letter(char: str) -> bool:
    """
    判断非ASCII字符能否出现在C标识符中（C99附录D集合的BMP部分，见.ai_changes/0.1/205）。
    :param char: 待判定的字符。
    :return: 该字符的码点在C99集合内时为True；非BMP字符一律为False。
    """
    code_point: int = ord(char)
    index: int = bisect.bisect_right(_C99_IDENTIFIER_LETTER_BOUNDS, code_point) - 1
    return index >= 0 and code_point <= _C99_IDENTIFIER_LETTERS[index][1]


def _is_identifier_start(char: str) -> bool:
    """
    判断字符能否作为一个标识符的首字符（供状态机的LETTER记号判定）。

    ASCII字母、下划线，以及C99允许用作标识符的BMP字母为真；其余为假。
    :param char: 待判定的字符。
    :return: 能作标识符首字符时为True。
    """
    if char == "_" or char in _ASCII_LETTERS:
        return True
    return not char.isascii() and _is_c99_identifier_letter(char)


def _is_letter_token(char: str) -> bool:
    """
    判断字符是否应带上"LETTER"记号类型（见.ai_changes/0.1/205）。

    与_is_identifier_start的区别是下划线：下划线同样能开始/续接标识符（状态机
    以字面字符"_"建转移，不依赖LETTER），但按既有约定**不带**LETTER类型
    （见unit_test/src/test_lexer.py的test_underscore_not_letter）。
    :param char: 待判定的字符。
    :return: 应为字母记号时为True。
    """
    return char != "_" and _is_identifier_start(char)


def _is_bad_identifier_char(char: str) -> bool:
    """
    判断字符是否为"在Unicode里是字母/数字，但在Viola里无处可用"的字符。

    即非ASCII、不在C99标识符字母表内，且是Unicode字母或数字（含全部非BMP字符）
    ——这类字符不能作标识符（C编译器会拒绝），也不能作数字字面量的一部分。
    若沿用Python的宽判定放行，它们或者被写进C标识符后由C编译器报错，或者因
    状态机没有对应转移而在lex()里被当作空白静默丢弃（`int x = 𝟎;`会变成
    `int x = ;`），故一律在此报错（见.ai_changes/0.1/205）。
    :param char: 待判定的字符。
    :return: 需要报错时为True。
    """
    if char.isascii() or _is_c99_identifier_letter(char):
        return False
    return ord(char) > 0xFFFF or char.isalnum()


def _bad_identifier_char_message(char: str) -> str:
    """
    构造"C层标识符不允许该字符"的报错文本（见.ai_changes/0.1/205）。

    只按码点描述字符本身（形如U+1D54F），不把字符原样写进消息：非BMP字符无法用
    本机locale（简体中文Windows下为GBK）的编码写出，消息一旦含它就会在日志输出
    时抛UnicodeEncodeError。字符本身由回溯里的源码行与插入符指示。
    :param char: 出错的字符。
    :return: 报错文本。
    """
    code_point: int = ord(char)
    if code_point > 0xFFFF:
        return (f"Non-BMP character U+{code_point:04X} can not be used in an identifier "
                f"(non-BMP characters are only allowed in string literals and comments).")
    return (f"Character U+{code_point:04X} can not be used in an identifier "
            f"(it is not in the identifier character set of C99).")


def _visible_char(char: str) -> str:
    """
    把要写进诊断文本的字符渲染成"看得见"的形式（见.ai_changes/0.1/221二.12(a)）。

    原先直接把字符原样插进消息：字符是换行符时，消息末尾的它看不见——用户读到的是
    `Unexpected character ` 后跟一个空行，看不出究竟是哪个字符不对；这条诊断还被拆
    成了两行，日志"一条诊断一行"的格式随之破坏。命中这条消息的恰是最常见的输入错误：
    字符串/字符字面量忘了写收尾引号，被行尾的换行终止。
    现在不可打印字符（换行、制表、其余控制字符、不换行空格等）按转义形式显示
    （\\n、\\t、\\xa0……），可打印字符原样保留——如'@'等常见字符的消息文本逐字不变。
    :param char: 出错的字符。
    :return: 可打印字符原样返回，其余返回其转义写法。
    """
    if char.isprintable():
        return char
    return char.encode("unicode_escape").decode("ascii")


# 整数字面量后缀的白名单（见grammar_zh.md附录B14与.ai_changes/0.1/68二.7的答复）：
# 手册写的后缀正则`^[ui](8|16|32|64)?$`只允许这十种写法、且只允许小写。
_VALID_UNSIGNED_INTEGER_SUFFIXES: frozenset[str] = frozenset({"u", "u8", "u16", "u32", "u64"})
_VALID_SIGNED_INTEGER_SUFFIXES: frozenset[str] = frozenset({"i", "i8", "i16", "i32", "i64"})
# 带这些输出的记号是一个完整的字符串字面量：若它的下一个字符又是引号（中间没有
# 空白/注释），就是"无空白相邻的字符串"（见B15），词法层报错而不是继续吞。
_STRING_LITERAL_OUTPUTS: frozenset[str] = frozenset({"STRING", "LONG_STRING", "RAW_STRING"})


def _mark_incomplete(state: StateNode, kind: str) -> None:
    """
    给"文件在此处结束则记号尚未完成"的状态打标（见grammar_zh.md附录B15）。

    这些状态没有输出（output为None），词法器原先在文件末尾直接丢弃已读入的文本、
    不报错：`1e`、`1s`、未收尾的字符串都一个记号都不产生。lex()在文件末尾据本标
    报出对应的词法错误。标在状态对象上（而不是另建"状态→种类"的映射表），是因为
    _set_states_list可能被重新调用生成一套新状态，映射表会与FSM实际使用的旧状态
    脱节；标在状态上则每套状态图都自描述。
    :param state: 未完成记号的状态。
    :param kind: 种类（number/string/long_string/raw_string/escape）。
    """
    state.incomplete_kind = kind


class Lexer(FSM):
    """
    词法分析器，将源代码文本转换为记号流。
    """

    def __init__(self, workspace: str) -> None:
        """
        初始化词法分析器。
        :param workspace: 工作区路径。
        """
        super().__init__()
        self._workspace: str = workspace
        self._src_info: SourceInfo = VIOLA_INIT
        self._start_line: int = 1
        self._start_col: int = 1
        self._end_line: int = 1
        self._end_col: int = 1
        self._logger = Logger(f"Lexer[0]")
        self._is_error: bool = False
        # cpart区域跟踪（见.ai_changes/0.1/222二.5）：cpart体内的C代码里`$`/`` ` ``/`#`
        # 以及任何本语言不认识的字符都按普通字符并入记号（由解析器按原文拼回C代码），
        # cpart体外则一律报错。词法器是整文件一趟分词、解析器随后消费记号，故"当前
        # 是否在cpart体内"只能由词法器自己在记号序列上判出来（见_update_c_part_state）
        self._c_part_pending: bool = False
        self._c_part_depth: int = 0

    def lex(self, path: str) -> list[Token]:
        """
        对指定文件进行词法分析。
        :param path: 源文件路径。
        :return: 记号列表，失败返回None。
        """
        self._src_info = SourceInfo(path)
        self._is_error = False
        self._start_line: int = 1
        self._start_col: int = 1
        self._end_line: int = 1
        self._end_col: int = 1
        try:
            with open(path, "r", encoding=COMPILER_PARAMS["encoding"]) as f:
                text: str = f.read()
            # UTF-8 BOM（U+FEFF）是合法的编码签名（Windows编辑器常见），不是
            # 源码字符：剥掉后再分词，列号按用户可见文本从1起算（见开发疑问
            # 记录254五·255.10）。真正的非法编码仍由下面的UnicodeDecodeError
            # 分支报出。
            if text.startswith("\ufeff"):
                text = text[1:]
        except OSError:
            # 源文件不存在/不可读（含"把目录当文件用"）：按普通编译错误报出，而不是
            # 让FileNotFoundError/PermissionError以Python堆栈的形态冲出去
            # （见.ai_changes/0.1/212二.13与五.26）。入口文件在main.py已先检查，
            # 这里是"编译途中源文件消失"（并发删除、同工作区的另一次编译、
            # --clear-cache）与其它调用方的兜底：置_is_error使lex_with_writer
            # 按词法失败返回FAILURE，进入既有的编译错误报告路径
            self._logger.error(str(CompilerException(f"Source file not found: {path}",
                                                     self._src_info.copy())))
            self._is_error = True
            return []
        except UnicodeDecodeError as error:
            # 源文件不是合法的<encoding>文本（含非法UTF-8字节、UTF-16的BOM、
            # 截断的多字节序列、代理对编码等）：与"文件不存在"同一处置——
            # Python的UnicodeDecodeError原先以裸堆栈冲出去（无CompilerException、
            # 无源码位置，只有codecs的报错文本，见.ai_changes/0.1/245五·F2的探测：
            # 单字节0xFF的源文件即触发），现在报出带位置与字节偏移的编译错误，
            # 位置取该文件本身（编译入口逐层深入，报错点就是坏文件）
            start: int = error.start if error.start is not None else 0
            self._logger.error(str(CompilerException(
                f"Source file is not valid {COMPILER_PARAMS['encoding']} text: {path} "
                f"(byte 0x{error.object[start]:02X} at offset {start})"
                if error.object is not None and start < len(error.object)
                else f"Source file is not valid {COMPILER_PARAMS['encoding']} text: {path}",
                self._src_info.copy())))
            self._is_error = True
            return []
        text_lines: list[str] = text.split("\n")
        self.reset()
        self._c_part_pending = False
        self._c_part_depth = 0
        tokens: list[Token] = []
        char_buf: list[str] = []
        current_loc: int = 0
        text_length: int = len(text)
        while current_loc < text_length:
            # 当前字符自身的行列：进入本次迭代时_end_*指向"上一个字符之后"，也就是
            # 当前字符所在处，下面的自增才让它越过当前字符。刷出记号时需要的正是
            # "当前字符所在处"——它是上一个记号的结束位置（不含当前字符），也是
            # 新记号的起点（含当前字符）；原先直接用自增后的_end_*当这两个值，于是
            # 每个记号的起点列与终点列都比真实位置大1（见.ai_changes/0.1/221(e)）。
            char_line: int = self._end_line
            char_col: int = self._end_col
            char: str = text[current_loc]
            token: Token = self._get_char_token(char)
            if char == "\n":
                self._end_line += 1
                self._end_col = 1
            else:
                self._end_col += 1
            next_state = self.transfer(token)
            # 正处在"没有输出"的中间状态（`\`的转义状态、字符串/指数等未完成的
            # 记号）却又无法继续转移，且本字符在cpart体内（_is_unknown_char_allowed）：
            # 放行，不报错。体内是原样写进C代码的C文本，典型写法就是`#define X(a) \`
            # 的行继续与C代码里的`\`——`\`开始的是`\{`/`\}`转义记号，下一个字符不是
            # 花括号时状态机转移失败，而报错分支原先没有询问_is_unknown_char_allowed
            # （它只挂在"刷出待定记号后重试"的路径上，见下方），于是体内合法的C文本
            # 被报成`Unexpected character`（见.ai_changes/0.1/222二.5与D3的a05/a39）。
            # 放行的语义与其它体内字符一致：当前字符并入记号文本（`\`已在char_buf里），
            # 状态机放弃这个未完成的记号、回到起始状态继续（见本条件之后的公共尾部）。
            allowed: bool = next_state is None and self._current.output is None and \
                self._is_unknown_char_allowed(char, char_line, char_col, text_lines)
            if next_state is None and not allowed:
                self._src_info.set_loc(self._start_line, self._start_col, char_line, char_col)
                # 本字符是否已按"词法错误"报出（下面的前两个分支会报，并跳过出错记号）：
                # 报过之后重试转移用的是**旧记号**的类型，其结果没有意义，不能再报一次
                # （见下方"重试仍无法转移"的新增分支）
                lex_error: bool = False
                if _is_bad_identifier_char(char):
                    # 标识符里不能用的字符（非BMP字符、C99不接受的BMP字母/数字）：
                    # 在词法阶段直接报错，而不是让它进入C标识符、由C编译器报
                    # "unexpected character"（见.ai_changes/0.1/205）。字符串字面量与
                    # 注释中的同类字符不受影响——状态机在字符串/注释状态下一律接受
                    # CHAR，不会走到这里。
                    self._report_bad_identifier_char(char, text_lines)
                    current_loc, char = Lexer._skip_error_token(text, current_loc)
                    tokens.append(Token("", ["_ERROR"], self._src_info.copy()))
                    self._is_error = True
                    lex_error = True
                elif getattr(self._current, "incomplete_kind", None) == "number":
                    # `1e`/`1s`这类尚未完成的数字后接无法续接的字符（如`1e;`）：
                    # 报"数字未完成"，并把当前字符交给下面的重试路径当作新记号的
                    # 开始（原先报的是与之无关的`Unexpected character ;`，见B15）
                    self._src_info.set_loc(self._start_line, self._start_col, char_line, char_col)
                    if 0 <= self._start_line - 1 < len(text_lines):
                        self._src_info.set_text(text_lines[self._start_line - 1])
                    self._logger.error(str(CompilerException(
                        Lexer._incomplete_token_message("number", "".join(char_buf)),
                        self._src_info.copy())))
                    tokens.append(Token("", ["_ERROR"], self._src_info.copy()))
                    self._is_error = True
                    # 不置lex_error：当前字符本身可能也无法开始记号，由下面的
                    # "重试仍无法转移"分支照常报出（那一分支会跳过该字符）
                elif getattr(self._current, "incomplete_kind", None) in (
                        "string", "long_string", "raw_string"):
                    # 短字符串里遇到换行（`"abc`后直接回车）或转义后遇到换行：
                    # 短字符串状态没有换行转移，改前落到下面的"Unexpected
                    # character \n"（看不见的字符，也看不出是字符串没写完）。
                    # 与文件末尾的同类形状统一按"未收尾的字符串"报出（B15，
                    # 见.ai_changes/0.1/265五·D45）；位置取记号起点到出错字符之前。
                    # 与数字分支同样不置lex_error：当前字符（换行）随后按空白
                    # 正常开始新记号。
                    self._src_info.set_loc(self._start_line, self._start_col, char_line, char_col)
                    if 0 <= self._start_line - 1 < len(text_lines):
                        self._src_info.set_text(text_lines[self._start_line - 1])
                    self._logger.error(str(CompilerException(
                        Lexer._incomplete_token_message(
                            str(getattr(self._current, "incomplete_kind")), "".join(char_buf)),
                        self._src_info.copy())))
                    tokens.append(Token("", ["_ERROR"], self._src_info.copy()))
                    self._is_error = True
                elif self._current.output is None:
                    # 字符按"看得见"的形式写进消息：换行等不可见字符原先会让消息出现
                    # 看不见的尾巴（见_visible_char与.ai_changes/0.1/221二.12(a)）
                    self._logger.error(str(CompilerException(f"Unexpected character {_visible_char(char)}",
                                                             self._src_info.copy())))
                    current_loc, char = Lexer._skip_error_token(text, current_loc)
                    tokens.append(Token("", ["_ERROR"], self._src_info.copy()))
                    self._is_error = True
                    lex_error = True
                elif self._is_member_access_after_int(char_buf, char):
                    # 形如`1.toString()`：数字后的点号被状态机读作浮点字面量的一部分
                    # （1.），但点号之后不是数字（否则状态机会继续读入）而是标识符，
                    # 故此处把`1`与`.`拆成整数与点号两个记号，使整数/浮点字面量之后
                    # 可以直接接成员访问（见.ai_changes/0.1/175(b)）
                    tokens.append(Token("".join(char_buf[:-1]), ["INT32"], self._src_info.copy()))
                    tokens.append(Token(".", ["DOT"], self._src_info.copy()))
                else:
                    # 待定记号已完整、当前字符无法续接它：普通刷出路径。两条检查：
                    # (1) 字符串记号之后**紧跟**另一个引号（中间无空白/注释）：无空白
                    #     相邻的字符串字面量（`"a""b"`、`'a''b'`），报词法错误（B15）。
                    #     cpart体内是原样C代码（C允许相邻字符串拼接），不在此报。
                    # (2) UINT_N/INT_N的位宽后缀必须是8/16/32/64且小写，SIZE_T的
                    #     s/sz后缀在手册的后缀正则里不存在：报非法后缀（B14）。
                    #     cpart体内的`1U`/`1UL`等C后缀由_check_integer_literal_suffix放行。
                    output: str = self._current.output
                    token_text: str = "".join(char_buf)
                    token_info: SourceInfo = self._src_info.copy()
                    adjacent_col: int = -1
                    if char in ("\"", "\'"):
                        adjacent_col = char_col
                    elif char == "r":
                        # 第二个字面量带raw前缀（`"a"r"b"`、`r"a"r"b"`）：前缀与
                        # 引号之间没有空白，同样属于"无空白相邻的字符串字面量"。
                        # 原先只看紧随的字符是不是引号，r开头的这一形状漏过、
                        # 两个串被表达式层拼成一个（见.ai_changes/0.1/264五·D31）。
                        next_char: str = ""
                        if 0 <= char_line - 1 < len(text_lines):
                            line_text: str = text_lines[char_line - 1]
                            if 0 <= char_col < len(line_text):
                                next_char = line_text[char_col]
                        if next_char in ("\"", "\'"):
                            adjacent_col = char_col + 1
                    if self._c_part_depth == 0 and output in _STRING_LITERAL_OUTPUTS \
                            and adjacent_col >= 0:
                        self._report_adjacent_string(char_line, adjacent_col, text_lines)
                        self._is_error = True
                    if self._check_integer_literal_suffix(token_text, output, text_lines):
                        # 非法后缀的数字记号不交给解析器（与其它词法错误一样出_ERROR）
                        tokens.append(Token("", ["_ERROR"], self._src_info.copy()))
                        self._is_error = True
                    else:
                        tokens.append(Token(token_text, [output], token_info))
                self._start_line = char_line
                self._start_col = char_col
                char_buf.clear()
                self.reset()
                next_state = self.transfer(token)
                if next_state is None and not lex_error and \
                        not self._is_unknown_char_allowed(char, char_line, char_col, text_lines):
                    # 前面的记号已经刷出、状态机回到起始状态，当前字符仍无法开始任何
                    # 记号：它不属于本语言（`$`、`` ` ``、`#`以及其余状态图没有转移的
                    # 字符）。原先这种字符被并入随后的空白记号、解析器跳过，于是
                    # `int32 x$ = 1;`编译通过（见.ai_changes/0.1/222二.5）。现在在词法
                    # 阶段报出，位置取该字符自身（与_report_bad_identifier_char同一
                    # 口径，见.ai_changes/0.1/221(f)的列号约定）。
                    self._report_unexpected_char(char, char_line, char_col, text_lines)
                    current_loc, char = Lexer._skip_error_token(text, current_loc)
                    tokens.append(Token("", ["_ERROR"], self._src_info.copy()))
                    self._is_error = True
            if self._current.output == "_BLANK" and next_state is not None and next_state.output != "_BLANK":
                # 空白记号也要补设位置：原先直接沿用_src_info（上一个记号刷出时的
                # 位置，文件开头的空白记号因此带着VIOLA_INIT的0:0），列号无从核对；
                # 现在与其它记号同一口径：起点是空白串首字符、终点是当前字符所在处
                # （见.ai_changes/0.1/221(e)）
                self._src_info.set_loc(self._start_line, self._start_col, char_line, char_col)
                tokens.append(Token("".join(char_buf), ["_BLANK"], self._src_info.copy()))
                self._start_line = char_line
                self._start_col = char_col
                char_buf.clear()
            char_buf.append(char)
            # cpart区域跟踪要用"转移前"的状态，故在更新_current之前调用（见
            # _update_c_part_state）
            self._update_c_part_state(next_state)
            self._current = next_state if next_state is not None else self._start
            if 0 <= self._start_line - 1 < len(text_lines):
                self._src_info.set_text(text_lines[self._start_line - 1])
            else:
                self._src_info.set_text("")
            current_loc += 1
        if self._is_in_block_comment():
            # 未终止的块注释（`/*`没有配对的`*/`）：明显的输入错误，报出而不是
            # 静默通过。原先两种写法都零诊断：停在"块注释内部"状态（comment2，
            # 无输出）时文件末尾的注释文本被直接丢弃，停在comment3（刚读到`*`）
            # 时注释以_COMMENT记号写出、被语法层当作普通注释跳过——后者把本该
            # 终止块的`}`一并吞掉，解析器随即在记号耗尽处越界（见.ai_changes/0.1/
            # 220）。位置取该注释的起点（_start_line/_start_col，见下方报错
            # 约定与"Unexpected character"同一口径）。
            self._src_info.set_loc(self._start_line, self._start_col, self._end_line, self._end_col)
            if 0 <= self._start_line - 1 < len(text_lines):
                self._src_info.set_text(text_lines[self._start_line - 1])
            self._logger.error(str(CompilerException("Unterminated block comment", self._src_info.copy())))
            self._is_error = True
            return tokens
        incomplete_kind: Optional[str] = getattr(self._current, "incomplete_kind", None)
        if len(char_buf) > 0 and self._current.output is None and incomplete_kind is not None \
                and self._c_part_depth == 0:
            # 文件在记号中途结束（见grammar_zh.md附录B15）：`1e`、`1s`、未收尾的
            # 字符串（含`""""`这种长字符串起始状态、`r"abc`、字符串末尾的`\`）。
            # 原先这里只处理"有输出"的状态，这些文本被整段静默丢弃、没有任何诊断。
            # 位置取记号起点到文件末尾；cpart体内是原样C代码，不在此报。
            self._src_info.set_loc(self._start_line, self._start_col, self._end_line, self._end_col)
            if 0 <= self._start_line - 1 < len(text_lines):
                self._src_info.set_text(text_lines[self._start_line - 1])
            self._logger.error(str(CompilerException(
                Lexer._incomplete_token_message(incomplete_kind, "".join(char_buf)),
                self._src_info.copy())))
            self._is_error = True
            tokens.append(Token("", ["_ERROR"], self._src_info.copy()))
            return tokens
        if len(char_buf) > 0 and self._current.output is not None and self._current.output != "_BLANK":
            # 文件末尾没有换行符时，刷新最后一个记号（如孤立的"}"）。位置要在这里
            # 补设：正常路径的最后一次set_loc发生在"上一个记号刷出时"，沿用_src_info
            # 会带上陈旧（文件只有一个记号时是VIOLA_INIT的0:0）的行列，报错因此指到
            # 毫不相干的位置（见.ai_changes/0.1/221(e)与(d)）。终点的口径与其它记号一致：
            # 循环末尾的_end_*已经停在最后一个字符之后
            self._src_info.set_loc(self._start_line, self._start_col, self._end_line, self._end_col)
            if 0 <= self._start_line - 1 < len(text_lines):
                self._src_info.set_text(text_lines[self._start_line - 1])
            # 末尾的整数字面量同样要校验后缀（如文件最后是`1u123`，见B14）
            token_text: str = "".join(char_buf)
            if self._check_integer_literal_suffix(token_text, self._current.output, text_lines):
                tokens.append(Token("", ["_ERROR"], self._src_info.copy()))
                self._is_error = True
            else:
                tokens.append(Token(token_text, [self._current.output], self._src_info.copy()))
        return tokens

    def _update_c_part_state(self, next_state: Optional[StateNode]) -> None:
        """按刚转移到的状态更新"当前是否在cpart体内"（见.ai_changes/0.1/222二.5）。

        词法器是整文件一趟分词、解析器随后消费记号，故cpart体的范围只能由词法器
        自己在记号序列上判出来。判据是记号层面的（与解析器拼回cpart原文的口径
        一致，见global_parser._parse_c_part_stmt）：

        - 见到`cpart`关键字即登记"等体"；此后第一个`{`就是cpart体的起点。cpart的
          各种写法（`cpart { ... }`、`cpart sq 名字(...) -> (T) { ... }`、
          `cpart class 名字 { ... }`）的体都是从这个`{`开始的（函数声明部分只有
          括号与类型名，不会有花括号）；
        - 登记只发生在体**之外**（_c_part_depth == 0）：体内是原样C文本，完全可以
          有名叫`cpart`的C函数/变量（`static int cpart(void) { return 7; }`），它们
          不带体，也不该把体之后的Viola代码拖进"体内"。原先无条件登记，体内的这个
          词残留到体结束之后，下一个`{`（如紧跟其后的`sq main() -> () { ... }`的
          函数体）就被当成cpart体的起点，整个函数体按cpart原文处理、其中的
          `$`/`` ` ``/`#`被静默放行（见.ai_changes/0.1/222二.5与D1）；深度归零时再
          清一次登记，作为同一陷阱的兜底；
        - 体按花括号深度配对，深度归零的`}`结束；`\\{`/`\\}`是独立记号
          （ESCAPED_CURLY_BRACKET），不计入深度，与解析器一致；
        - `= cpart sq <C名>;`与`import cpart <文件名>;`没有体：分号处撤销登记；
        - `cparts`这类以cpart开头的普通标识符：`cpart`之后又接了标识符字符时，
          状态机会转入identifier状态，据此撤销登记。

        字符串与注释里的`{`/`}`不影响本状态：状态机在字符串/注释状态下一律接受
        CHAR，转移到的状态输出是STRING/_COMMENT，不是L_CURLY_BRACKET。
        :param next_state: 本次转移到的状态；本次字符没能转移时为None。
        """
        if next_state is None:
            return
        output: Optional[str] = next_state.output
        if self._current.output == "CPART" and output == "IDENTIFIER":
            # `cpart`之后又接了字母/数字/下划线（如`cparts`）：那是普通标识符
            self._c_part_pending = False
        elif output == "CPART":
            if self._c_part_depth == 0:
                # 只在体之外登记（见docstring）：体内的`cpart`是C代码里的普通
                # 标识符，登记了就会在体结束后残留、把下一个`{`误当成体起点
                self._c_part_pending = True
        elif output == "L_CURLY_BRACKET":
            if self._c_part_depth > 0:
                self._c_part_depth += 1
            elif self._c_part_pending:
                self._c_part_pending = False
                self._c_part_depth = 1
        elif output == "R_CURLY_BRACKET":
            if self._c_part_depth > 0:
                self._c_part_depth -= 1
                if self._c_part_depth == 0:
                    # 体结束：清掉登记（体内那条登记不该存在，见CPART分支）
                    self._c_part_pending = False
        elif output == "SEMICOLON":
            # 体之外的`;`：`import cpart 名字;`、`sq f(...) = cpart sq 名字;`
            if self._c_part_depth == 0:
                self._c_part_pending = False

    def _is_unknown_char_allowed(self, char: str, line: int, col: int, text_lines: list[str]) -> bool:
        """判断"状态图里没有转移的字符"是否放行（不报错）。

        两处放行（见.ai_changes/0.1/222二.5）；lex()在两处失败路径上询问本判据：
        未完成记号（`\\`的转义状态、字符串等没有输出的中间状态）转移失败时（见
        D3的`#define`行继续），以及起始状态下转移失败时（刷出待定记号后重试的
        路径，见D1）：

        - **cpart体内一律放行**：cpart体是原样写进生成的C代码的C文本，其中的
          `viola$lang$…`、`` ` ``、`#include`/`#define`等不是本语言的东西，由C编译器
          按用户自己的编译选项诊断；这些记号的文本由解析器拼回C代码，故此处只放行
          不报错，字符照旧并入记号文本（见_parse_c_part_stmt）。
        - **行首的`#include`**：C的预处理包含指令只写在行首，而本语言的"向生成代码里
          引入C头文件"是`import cpart <文件名>;`。这个形状交给解析器的C风格诊断给出
          可操作的提示（`C style '#include <stdio.h>' is not supported ... write
          'import cpart <stdio.h>;' instead`，见global_parser.__c_style_include_hint，
          负向用例negative_tests/neg_c_include_directive.vla固定了它）；词法器在这里
          报错会把这个提示顶掉，故按"行首+`include`+尖括号或引号"的形状放行。其余
          行首`#`（如单独一个`#`、`#define`）与一切非行首的`#`（如`int32 x# = 1;`）
          都照常报错。
        :param char: 出错位置的字符。
        :param line: 该字符所在行。
        :param col: 该字符所在列。
        :param text_lines: 源文件按行拆分的文本。
        :return: 放行时为True。
        """
        if self._c_part_depth > 0:
            return True
        if char != "#":
            return False
        text: str = text_lines[line - 1] if 0 < line <= len(text_lines) else ""
        if text[:col - 1].strip() != "":
            # 非行首的`#`：`int32 x# = 1;`这种写法没有任何含义
            return False
        rest: str = text[col:].lstrip()
        if not rest.startswith("include"):
            return False
        # `#include`之后允许有空白（`# include <stdio.h>`）：解析器按记号看这个形状，
        # 空白记号不影响它的判定
        return rest[len("include"):].lstrip()[:1] in ("<", '"')

    def _report_unexpected_char(self, char: str, line: int, col: int, text_lines: list[str]) -> None:
        """报告"起始状态下无法识别的字符"（见.ai_changes/0.1/222二.5）。

        消息与既有的"Unexpected character"一致（不可见字符按_visible_char转义），
        位置取该字符自身——[_end_col-1, _end_col]在本分支里正是它的起止列，与
        _report_bad_identifier_char同一口径，使回溯里的插入符指向出错的那个字符
        （而不是它前面那串空白/记号的起点）。
        :param char: 出错的字符。
        :param line: 该字符所在行。
        :param col: 该字符所在列。
        :param text_lines: 源文件按行拆分的文本。
        """
        self._src_info.set_loc(line, col, line, col + 1)
        if 0 <= line - 1 < len(text_lines):
            self._src_info.set_text(text_lines[line - 1])
        self._logger.error(str(CompilerException(f"Unexpected character {_visible_char(char)}",
                                                 self._src_info.copy())))

    def _is_in_block_comment(self) -> bool:
        """判断状态机当前是否停在块注释内部（尚未读到配对的`*/`）。

        状态由__comment_states_list在构建状态图时登记（见_block_comment_states）：
        只有lex()在文件末尾需要这个信息，用状态身份比较而不是记号文本——文本
        判据会把`/*/`（末两字符恰为`*/`）误判为已终止的注释。
        :return: 停在块注释内部时为True。
        """
        return any(self._current is state for state in self._block_comment_states)

    @staticmethod
    def _incomplete_token_message(kind: str, token_text: str) -> str:
        """按"未完成记号"的种类构造报错文本（见grammar_zh.md附录B15）。

        :param kind: _mark_incomplete打上的种类。
        :param token_text: 已读入的记号文本（只有数字种类会写进消息）。
        :return: 报错文本。
        """
        if kind == "number":
            return f"Incomplete numeric literal: '{token_text}'"
        if kind == "string":
            return "Unterminated string literal"
        if kind == "long_string":
            return "Unterminated long string literal"
        if kind == "raw_string":
            return "Unterminated raw string literal"
        return "Incomplete escape sequence at end of file"

    def _report_adjacent_string(self, line: int, col: int, text_lines: list[str]) -> None:
        """报告无空白相邻的字符串字面量（见grammar_zh.md附录B15）。

        触发点是"一个完整的字符串记号之后紧跟另一个引号"（`"a""b"`、`'a''b'`）：
        两个字面量之间必须有空白或注释，否则词法层报错，而不是像原先那样被长字符串
        起始状态吞掉、一个记号都不产生。位置取第二个字面量的开引号（与
        _report_bad_identifier_char同一"指向出错字符自身"的口径）。
        :param line: 第二个字面量开引号所在行。
        :param col: 该引号所在列。
        :param text_lines: 源文件按行拆分的文本。
        """
        self._src_info.set_loc(line, col, line, col + 1)
        if 0 <= line - 1 < len(text_lines):
            self._src_info.set_text(text_lines[line - 1])
        self._logger.error(str(CompilerException(
            "Adjacent string literals must be separated by whitespace", self._src_info.copy())))

    def _check_integer_literal_suffix(self, text: str, output: str, text_lines: list[str]) -> bool:
        """校验整数字面量的类型后缀（见grammar_zh.md附录B14与263.txt二.7的答复）。

        手册的后缀正则`^[ui](8|16|32|64)?$`只允许`u`/`i`（小写）加可选的
        8/16/32/64；词法器原先照单全收`1u123`、`1u128`、`1U`、`1I32`，以及手册里
        根本没有的`1sz`/`0b1s`（SIZE_T）。这里在记号完整时按输出类型校验，非法时
        报`Invalid integer literal suffix: '...'`并返回True。cpart体内是原样C代码
        （`1U`、`1UL`、`0xFFULL`等C后缀都合法，由解析器拼回），一律放行。
        :param text: 记号文本。
        :param output: 记号的词法输出类型（INT32/UINT_N/INT_N/SIZE_T/...）。
        :param text_lines: 源文件按行拆分的文本。
        :return: 已报错（后缀非法）时为True。
        """
        if output not in ("UINT_N", "INT_N", "SIZE_T"):
            return False
        if self._c_part_depth > 0:
            # cpart体内：C代码里的`1U`/`1UL`等照旧按一段记号文本拼回，不按Viola校验
            return False
        if output == "SIZE_T":
            # SIZE_T只可能来自`<数字>s`（二进制）或`<数字>sz`（其它进制）
            suffix_start: int = len(text) - (2 if text[-1] in "zZ" else 1)
        else:
            # 进制数字的字母只有A-F，故u/U/i/I只可能出现在后缀处
            suffix_start = max(text.rfind(mark) for mark in "uUiI")
        suffix: str = text[suffix_start:]
        if output == "UINT_N":
            valid: bool = suffix in _VALID_UNSIGNED_INTEGER_SUFFIXES
        elif output == "INT_N":
            valid = suffix in _VALID_SIGNED_INTEGER_SUFFIXES
        else:
            valid = False
        if valid:
            return False
        # 位置指向后缀本身（数字字面量不可能跨行；起点列加上后缀在记号内的偏移）
        line: int = self._start_line
        col: int = self._start_col + suffix_start
        self._src_info.set_loc(line, col, line, col + len(suffix))
        if 0 <= line - 1 < len(text_lines):
            self._src_info.set_text(text_lines[line - 1])
        self._logger.error(str(CompilerException(f"Invalid integer literal suffix: '{suffix}'",
                                                 self._src_info.copy())))
        return True

    def _report_bad_identifier_char(self, char: str, text_lines: list[str]) -> None:
        """报告"该字符不能用在标识符里"（见.ai_changes/0.1/205）。

        位置取该字符自身——进入本函数时`_end_col`已越过当前字符，故它占
        [_end_col-1, _end_col]；源码文本改设为其所在行，使回溯里的插入符指向它
        （而不像"Unexpected character"那样指到当前记号的起点）。
        :param char: 出错的字符。
        :param text_lines: 源文件按行拆分的文本。
        """
        line: int = self._end_line
        self._src_info.set_loc(line, self._end_col - 1, line, self._end_col)
        if 0 <= line - 1 < len(text_lines):
            self._src_info.set_text(text_lines[line - 1])
        self._logger.error(str(CompilerException(_bad_identifier_char_message(char), self._src_info.copy())))

    @staticmethod
    def _skip_error_token(text: str, current_loc: int) -> tuple[int, str]:
        """跳过当前出错的记号（直到空白字符或文件末尾）。

        原先是"Unexpected character"分支里的内联循环，现在分词法层的两个出错
        分支（未知字符、标识符里不能用的字符）共用。
        :param text: 源文件全文。
        :param current_loc: 当前位置（指向空白字符时不动）。
        :return: (新的位置, 该位置的字符)。
        """
        text_length: int = len(text)
        char: str = text[current_loc]
        while current_loc < text_length and char not in " \n\t":
            current_loc += 1
            if current_loc < text_length:
                char = text[current_loc]
        return current_loc, char

    def lex_with_writer(self, file_path: str, thread_index: int = 0) -> TaskResult:
        """
        对文件进行词法分析并将结果写入缓存。
        :param file_path: 源文件路径。
        :param thread_index: 线程索引。
        :return: 任务结果。
        """
        self._logger = Logger(f"Lexer[{thread_index}]")
        file_path = os.path.abspath(file_path)
        cache_path = get_cache_path(self._workspace, file_path)
        # 取锁走utils.cache_io.acquire_file_lock：并发编译时另一个进程的--clear-cache
        # 会让建锁文件目录这一瞬抛FileExistsError并中止整次编译（见.ai_changes/0.1/211五.16）
        if not acquire_file_lock(cache_path):
            # 该文件正在被其他线程处理，重新入队等待
            return TaskResult(TaskResultState.DELAYED, [["violac", "lex", file_path]])
        try:
            # 跳过条件与增量编译的其它跳过点同一判据：记号缓存必须比源文件新
            # （见global_parser._cache_is_fresh）。本判据此前形同虚设——调度方
            # （global_parser.parse_from_file）只在记号缓存不存在时才安排lex任务，
            # 源文件改动后根本不会走到这里（见.ai_changes/0.1/210主会话报告）
            fresh: bool = False
            if os.path.exists(file_path) and os.path.exists(cache_path + TOKEN_POSTFIX):
                try:
                    # 取mtime的顺序保持与改动前一致（先源文件、后缓存）：
                    # unit_test/src/test_lexer.py的用例按这个顺序摆mock返回值
                    src_mtime: float = os.path.getmtime(file_path)
                    cache_mtime: float = os.path.getmtime(cache_path + TOKEN_POSTFIX)
                    fresh = src_mtime < cache_mtime
                    if fresh:
                        # 被导入模块的声明面变化不改变本模块源文件的mtime：记号缓存
                        # 还必须不早于"依赖源文件时间戳"（见.ai_changes/0.1/247五·D1）
                        fresh = cache_mtime >= dependency_source_stamp(cache_path)
                    if fresh:
                        # 时间戳精度内的同长改写也必须使旧记号缓存失效
                        # （.ai_changes/0.1/271·D2）。
                        fresh = cache_matches_dependency_sources(cache_path + TOKEN_POSTFIX)
                except OSError:
                    # 记号缓存/源文件在"检查存在"与"取mtime"之间被并发进程删掉
                    # （同一工作区上的另一次编译、--clear-cache，见.ai_changes/0.1/211五.16）：
                    # 按"缓存不可用"处理（下面走真正的词法），而不是让FileNotFoundError
                    # 以内部错误打断整次编译
                    fresh = False
            if fresh:
                # 记号缓存已是最新：不再重新词法。但必须继续安排本模块的parse任务：
                # 本分支的调用方是"解析器读到不可用的记号缓存、重新安排lex任务"的
                # 重建路径（见global_parser.parse_from_file与.ai_changes/0.1/211五.16），
                # 此处若不续上parse任务，任务链到此为止、模块被静默丢掉——实测
                # 注掉一次记号缓存读取后整次编译"成功"却只写出一份空__main__.c，
                # 各模块的.c/.h连产物都没有
                self._logger.info(f"Passed: {file_path}")
                return TaskResult(TaskResultState.SUCCESS, [["violac", "parse", file_path]])
            self._logger.info(f"Lexing: {file_path}")
            result = self.lex(file_path)
            if self._is_error:
                self._logger.error(f"Failed to lex: {file_path}")
                return TaskResult(TaskResultState.FAILURE)
            token_cache_path: str = cache_path + TOKEN_POSTFIX
            if TokenStreamIO.write(token_cache_path, result):
                write_cache_dependency_fingerprint(token_cache_path)
            self._logger.info(f"Successfully lexed: {file_path}")
            return TaskResult(TaskResultState.SUCCESS, [["violac", "parse", file_path]])
        finally:
            remove_file_lock(cache_path)

    @staticmethod
    def _is_member_access_after_int(char_buf: list[str], char: str) -> bool:
        """判断当前位置是否为"整数后接成员访问"（如`1.toString()`中的`.`）。

        条件：已读入的文本是"<数字>."（末字符为点号、其前为数字），且当前字符
        不能续接该数字（状态机在点号之后只接受数字、e/E、f/F、l/L，故此处只需
        确认它是标识符的首字符）。此时"1."应拆分为整数1与点号。
        """
        if len(char_buf) < 2 or char_buf[-1] != "." or char_buf[-2] not in _ASCII_DIGITS:
            # 只认ASCII数字：非ASCII数字已不再被状态机当作DIGIT（见.ai_changes/0.1/205）
            return False
        return _is_identifier_start(char)

    def _get_char_token(self, char: str) -> Token:
        """
        获取字符对应的记号类型。
        :param char: 输入字符。
        :return: 记号对象。
        """
        type_list: list[str] = [char]
        if char in "01":
            type_list.append("BIN_DIGIT")
        if char in "01234567":
            type_list.append("OCT_DIGIT")
        if char in _ASCII_DIGITS:
            # 只认ASCII数字：Python的str.isdigit()对全角数字、上标数字、其它文种的
            # 数字都返回真，会把它们当作数字字面量的一部分（见.ai_changes/0.1/205）
            if char != "0":
                type_list.append("DIGIT_NO_ZERO")
            type_list.append("DIGIT")
        if _is_letter_token(char):
            # ASCII字母与C99允许的BMP字母（见.ai_changes/0.1/205）；非BMP字符与
            # C99不接受的BMP字母不给LETTER，由lex()报错而不是写进C标识符。
            # 下划线不带LETTER（既有约定，见_is_letter_token）
            type_list.append(f"CHAR_{char.upper()}")
            type_list.append("LETTER")
        if char in "0123456789abcdefABCDEF":
            type_list.append("HEX_DIGIT")
        if char != "\n":
            type_list.append("CHAR")
        return Token(char, type_list, self._src_info.copy())
        
    def _set_states_list(self) -> StateNode:
        """
        设置词法分析器的状态列表（DFA状态图）。
        :return: 起始状态结点。
        """
        start: StateNode = StateNode()
        start = Lexer.__string_states_list(start, True)
        start = Lexer.__string_states_list(start, False)
        start = Lexer.__number_states_list(start)
        start = Lexer.__identifier_states_list(start)
        start = Lexer.__blank_states_list(start)
        start = self.__bin_math_op_states_list(start)
        start = Lexer.__compare_states_list(start)
        start = Lexer.__logical_states_list(start)
        start = Lexer.__brackets_states_list(start)
        start = Lexer.__punctuation_states_list(start)
        return start

    def __bin_math_op_states_list(self, first: StateNode) -> StateNode:
        """
        构建二元数学运算符的状态列表（+ - * / % @ ->）。
        :param first: 起始状态结点。
        :return: 更新后的起始状态结点。
        """
        add_op: StateNode = StateNode()
        sub_op: StateNode = StateNode()
        ret_ptr: StateNode = StateNode()
        mul_op: StateNode = StateNode()
        div_op: StateNode = self.__comment_states_list(StateNode())
        mod_op: StateNode = StateNode()
        pow_op: StateNode = StateNode()
        matmul_op: StateNode = StateNode()
        first.add_transfer("+", add_op)
        first.add_transfer("-", sub_op)
        first.add_transfer("*", mul_op)
        first.add_transfer("/", div_op)
        first.add_transfer("%", mod_op)
        first.add_transfer("@", matmul_op)
        add_op.set_output("ADD")
        sub_op.set_output("SUB")
        sub_op.add_transfer(">", ret_ptr)
        ret_ptr.set_output("ARROW")
        mul_op.set_output("MUL")
        mul_op.add_transfer("*", pow_op)
        div_op.set_output("DIV")
        mod_op.set_output("MOD")
        pow_op.set_output("POW")
        matmul_op.set_output("MATMUL")
        return first

    @staticmethod
    def __blank_states_list(first: StateNode) -> StateNode:
        """
        构建空白字符的状态列表（空格、换行、制表符）。
        :param first: 起始状态结点。
        :return: 更新后的起始状态结点。
        """
        first.add_transfer(" ", first)
        first.add_transfer("\n", first)
        first.add_transfer("\t", first)
        first.set_output("_BLANK")
        return first

    @staticmethod
    def __brackets_states_list(first: StateNode) -> StateNode:
        """
        构建括号类字符的状态列表（()[]{}以及转义花括号）。
        :param first: 起始状态结点。
        :return: 更新后的起始状态结点。
        """
        l_bracket: StateNode = StateNode()
        r_bracket: StateNode = StateNode()
        l_square_bracket: StateNode = StateNode()
        r_square_bracket: StateNode = StateNode()
        l_curly_bracket: StateNode = StateNode()
        r_curly_bracket: StateNode = StateNode()
        escape: StateNode = StateNode()
        escaped_curly_bracket: StateNode = StateNode()
        first.add_transfer("(", l_bracket)
        first.add_transfer(")", r_bracket)
        first.add_transfer("[", l_square_bracket)
        first.add_transfer("]", r_square_bracket)
        first.add_transfer("{", l_curly_bracket)
        first.add_transfer("}", r_curly_bracket)
        first.add_transfer("\\", escape)
        escape.add_transfer("{", escaped_curly_bracket)
        escape.add_transfer("}", escaped_curly_bracket)
        # 文件以孤立的`\`结束时该状态没有输出，文本原先被静默丢弃（见B15）
        _mark_incomplete(escape, "escape")
        escaped_curly_bracket.set_output("ESCAPED_CURLY_BRACKET")
        l_bracket.set_output("L_BRACKET")
        r_bracket.set_output("R_BRACKET")
        l_square_bracket.set_output("L_SQUARE_BRACKET")
        r_square_bracket.set_output("R_SQUARE_BRACKET")
        l_curly_bracket.set_output("L_CURLY_BRACKET")
        r_curly_bracket.set_output("R_CURLY_BRACKET")
        return first

    def __comment_states_list(self, div_op: StateNode) -> StateNode:
        """
        构建注释的状态列表（// 和 /* */）。
        :param div_op: 除法运算符状态结点。
        :return: 更新后的除法运算符状态结点。
        """
        line_comment2: StateNode = StateNode()
        multi_lines_comment2: StateNode = StateNode()
        multi_lines_comment3: StateNode = StateNode()
        multi_lines_comment4: StateNode = StateNode()
        # "停在块注释内部"的两个状态（刚读到`/*`或`/* ...`、刚读到`/* ... *`）：
        # lex()在文件末尾据此报告未终止的块注释（见_is_in_block_comment）。
        # comment4（读完了`*/`）不在其中。
        self._block_comment_states: tuple[StateNode, StateNode] = (multi_lines_comment2, multi_lines_comment3)
        div_op.add_transfer("/", line_comment2)
        div_op.add_transfer("*", multi_lines_comment2)
        line_comment2.add_transfer("CHAR", line_comment2)
        line_comment2.set_output("_COMMENT")
        multi_lines_comment2.add_transfer("CHAR", multi_lines_comment2)
        multi_lines_comment2.add_transfer("\n", multi_lines_comment2)
        multi_lines_comment2.add_transfer("*", multi_lines_comment3)
        multi_lines_comment3.add_transfer("/", multi_lines_comment4)
        multi_lines_comment3.add_transfer("*", multi_lines_comment3)
        multi_lines_comment3.add_transfer("CHAR", multi_lines_comment2)
        # `*`之后直接换行（`/*\n*\n/\n*/`这种星号独占一行的注释）：换行不是CHAR，
        # 状态3原先没有`\n`转移，记号在`*`处被当作完整注释刷出，下一行的`/`变成
        # DIV、再下一行的`*/`拆成MUL/DIV，注释的后半段落进记号流（见开发疑问
        # 记录266二.15）。换行在这里与其它字符一样回到状态2继续。
        multi_lines_comment3.add_transfer("\n", multi_lines_comment2)
        multi_lines_comment3.set_output("_COMMENT")
        # 块注释在`*/`处即结束：此状态不接任何字符（原先接了CHAR→自身），否则
        # `*/`之后同一行余下的内容会被一并吞进注释记号，如
        # `int x = 1; /* 注释 */ int y = 2;`里的`int y = 2;`被静默丢弃
        # （见.ai_changes/0.1/207五.6）。记号在下一个字符无法转移时按output输出，
        # 故注释文本仍是完整的`/* ... */`。
        multi_lines_comment4.set_output("_COMMENT")
        return div_op

    @staticmethod
    def __compare_states_list(first: StateNode) -> StateNode:
        """
        构建比较运算符的状态列表（= == != < > <= >= << >> ~ !）。
        :param first: 起始状态结点。
        :return: 更新后的起始状态结点。
        """
        assign: StateNode = StateNode()
        update: StateNode = StateNode()
        eq: StateNode = StateNode()
        ne: StateNode = StateNode()
        lt: StateNode = StateNode()
        lshift: StateNode = StateNode()
        gt: StateNode = StateNode()
        rshift: StateNode = StateNode()
        le: StateNode = StateNode()
        ge: StateNode = StateNode()
        not_state: StateNode = StateNode()
        invert: StateNode = StateNode()
        first.add_transfer("=", assign)
        first.add_transfer("<", lt)
        first.add_transfer(">", gt)
        first.add_transfer("!", not_state)
        first.add_transfer("~", invert)
        assign.add_transfer("=", eq)
        assign.add_transfer(">", update)
        assign.set_output("ASSIGN")
        update.set_output("UPDATE")
        eq.set_output("EQ")
        not_state.add_transfer("=", ne)
        ne.set_output("NE")
        not_state.set_output("NOT")
        ne.set_output("NE")
        lt.add_transfer("=", le)
        lt.add_transfer("<", lshift)
        lt.set_output("LT")
        lshift.set_output("LSHIFT")
        gt.add_transfer("=", ge)
        gt.add_transfer(">", rshift)
        gt.set_output("GT")
        rshift.set_output("RSHIFT")
        le.set_output("LE")
        ge.set_output("GE")
        invert.set_output("INVERSE")
        return first

    @staticmethod
    def __identifier_states_list(first: StateNode) -> StateNode:
        """
        构建标识符和关键字的状态列表。
        :param first: 起始状态结点。
        :return: 更新后的起始状态结点。
        """
        identifier_state: StateNode = StateNode()
        first.add_transfer("LETTER", identifier_state)
        first.add_transfer("_", identifier_state)
        identifier_state.add_transfer("DIGIT", identifier_state)
        identifier_state.add_transfer("LETTER", identifier_state)
        identifier_state.add_transfer("_", identifier_state)
        identifier_state.set_output("IDENTIFIER")
        keywords: list[str] = [
            "abstract",
            "as",
            "async",
            "catch",
            "class",
            "cpart",
            "elif",
            "else",
            "enum",
            "export",
            "extends",
            "false",
            "final",
            "finally",
            "fn",
            "from",
            "if",
            "impl",
            "import",
            "interface",
            "public",
            "private",
            "protected",
            "return",
            "sq",
            "super",
            "static",
            "this",
            "throw",
            "true",
            "try",
            "unsafe",
            "using",
            "wrapper"
        ]
        for keyword in keywords:
            current: StateNode = first
            kw_len: int = len(keyword)
            for i, ch in enumerate(keyword):
                next_state = current.transfer(Token(ch, [ch]))
                if next_state is None:
                    next_state = StateNode()
                    current.add_transfer(ch, next_state)
                if i < kw_len - 1:
                    if next_state.output is None:
                        next_state.set_output("IDENTIFIER")
                    next_state.add_transfer("LETTER", identifier_state)
                    next_state.add_transfer("DIGIT", identifier_state)
                    next_state.add_transfer("_", identifier_state)
                current = next_state
            current.set_output(keyword.upper())
            current.add_transfer("LETTER", identifier_state)
            current.add_transfer("DIGIT", identifier_state)
            current.add_transfer("_", identifier_state)
        # r 前缀原始字符串（不做转义处理）。双引号与单引号各用一条状态链：
        # 原先两者共用一个raw_body状态、`"`与`'`都能收尾，于是 r"a'b" 会在
        # 单引号处提前结束（见.ai_changes/0.1/204五）
        r_state = first.transfer(Token("r", ["r"]))
        if r_state is not None:
            for quote in ("\"", "\'"):
                raw_body: StateNode = StateNode()
                raw_end: StateNode = StateNode()
                r_state.add_transfer(quote, raw_body)
                raw_body.add_transfer("CHAR", raw_body)
                raw_body.add_transfer(quote, raw_end)
                # `r"abc`在文件末尾没有收尾引号：原先零记号、零诊断（见B15）
                _mark_incomplete(raw_body, "raw_string")
                raw_end.set_output("RAW_STRING")
        return first

    @staticmethod
    def __logical_states_list(first: StateNode) -> StateNode:
        """
        构建逻辑和位运算符的状态列表（& && | || ^）。
        :param first: 起始状态结点。
        :return: 更新后的起始状态结点。
        """
        bit_and: StateNode = StateNode()
        logical_and: StateNode = StateNode()
        bit_or: StateNode = StateNode()
        logical_or: StateNode = StateNode()
        bit_xor: StateNode = StateNode()
        first.add_transfer("&", bit_and)
        first.add_transfer("|", bit_or)
        first.add_transfer("^", bit_xor)
        bit_and.add_transfer("&", logical_and)
        bit_or.add_transfer("|", logical_or)
        bit_and.set_output("BIT_AND")
        logical_and.set_output("AND")
        bit_or.set_output("BIT_OR")
        logical_or.set_output("OR")
        bit_xor.set_output("BIT_XOR")
        return first

    @staticmethod
    def __number_states_list(first: StateNode) -> StateNode:
        """
        构建数字常量的状态列表（整数、浮点数、十六进制、八进制、二进制等）。
        :param first: 起始状态结点。
        :return: 更新后的起始状态结点。
        """
        int_state: StateNode = StateNode()
        zero_state: StateNode = StateNode()
        double_float_state: StateNode = StateNode()
        exponential_state1: StateNode = StateNode()
        exponential_state2: StateNode = StateNode()
        exponential_sign_state: StateNode = StateNode()
        hex_state: StateNode = StateNode()
        oct_state: StateNode = StateNode()
        bin_state: StateNode = StateNode()
        float_state: StateNode = StateNode()
        long_float_state: StateNode = StateNode()
        unsigned_state: StateNode = StateNode()
        size_state1: StateNode = StateNode()
        size_state2: StateNode = StateNode()
        signed_state: StateNode = StateNode()
        unsigned_n_state: StateNode = StateNode()
        signed_n_state: StateNode = StateNode()
        first.add_transfer("DIGIT_NO_ZERO", int_state)
        first.add_transfer("0", zero_state)
        int_state.add_transfer("DIGIT", int_state)
        int_state.add_transfer(".", double_float_state)
        int_state.add_transfer("CHAR_E", exponential_state1)
        int_state.add_transfer("CHAR_U", unsigned_state)
        int_state.add_transfer("CHAR_I", signed_state)
        int_state.add_transfer("CHAR_S", size_state1)
        int_state.set_output("INT32")
        zero_state.add_transfer(".", double_float_state)
        zero_state.add_transfer("CHAR_X", hex_state)
        zero_state.add_transfer("DIGIT", oct_state)
        zero_state.add_transfer("CHAR_B", bin_state)
        zero_state.add_transfer("CHAR_O", oct_state)
        # 与int_state/hex_state/oct_state/bin_state保持一致：0u16、0i64等后缀（此前缺失
        # 会把"0u16"切成INT32的0加标识符u16并报语法错，见.ai_changes/0.1/204五）
        zero_state.add_transfer("CHAR_U", unsigned_state)
        zero_state.add_transfer("CHAR_I", signed_state)
        zero_state.add_transfer("CHAR_S", size_state1)
        zero_state.set_output("INT32")
        double_float_state.add_transfer("DIGIT", double_float_state)
        double_float_state.add_transfer("CHAR_E", exponential_state1)
        double_float_state.add_transfer("CHAR_F", float_state)
        double_float_state.add_transfer("CHAR_L", long_float_state)
        double_float_state.set_output("DOUBLE")
        long_float_state.set_output("DOUBLE")
        exponential_state1.add_transfer("DIGIT", exponential_state2)
        # 指数符号之后必须至少有一位数字：`1e+`/`1e-`原先由exponential_state1直接
        # 转到有输出的exponential_state2，于是产生一个DOUBLE记号、值非法，后端
        # float("1e+")抛裸的Python ValueError（无源位置、无[ERROR]行的内部错误）。
        # 现在符号先到无输出的exponential_sign_state，只有再接数字才完整；文件末尾
        # 或无法续接时由B15的"未完成数字"分支报错。
        exponential_state1.add_transfer("+", exponential_sign_state)
        exponential_state1.add_transfer("-", exponential_sign_state)
        exponential_sign_state.add_transfer("DIGIT", exponential_state2)
        # `1e`尚未读到指数数字：文件末尾/遇到无法继续的字符时原先零记号、零诊断
        # （见B15）。同类的还有exponential_sign_state（`1e+`）与下面的size_state1
        # （`1s`、`0x1s`）。
        _mark_incomplete(exponential_state1, "number")
        _mark_incomplete(exponential_sign_state, "number")
        _mark_incomplete(size_state1, "number")
        exponential_state2.add_transfer("DIGIT", exponential_state2)
        exponential_state2.add_transfer("CHAR_F", float_state)
        # 指数形式的长双精度后缀`1e3l`/`1E3L`（见.ai_changes/0.1/254五·255.9）：
        # 小数形式`1.5l`已由double_float_state接受，指数形式原先只接受F，
        # `1e3l`被拆成`1e3`与标识符`l`
        exponential_state2.add_transfer("CHAR_L", long_float_state)
        exponential_state2.set_output("DOUBLE")
        hex_state.add_transfer("HEX_DIGIT", hex_state)
        hex_state.add_transfer("CHAR_U", unsigned_state)
        hex_state.add_transfer("CHAR_I", signed_state)
        hex_state.add_transfer("CHAR_S", size_state1)
        hex_state.set_output("INT32")
        oct_state.add_transfer("OCT_DIGIT", oct_state)
        oct_state.add_transfer("CHAR_U", unsigned_state)
        oct_state.add_transfer("CHAR_I", signed_state)
        oct_state.add_transfer("CHAR_S", size_state1)
        oct_state.set_output("INT32")
        bin_state.add_transfer("BIN_DIGIT", bin_state)
        bin_state.add_transfer("CHAR_U", unsigned_state)
        bin_state.add_transfer("CHAR_I", signed_state)
        bin_state.add_transfer("CHAR_S", size_state2)
        bin_state.set_output("INT32")
        float_state.set_output("FLOAT")
        size_state1.add_transfer("CHAR_Z", size_state2)
        size_state2.set_output("SIZE_T")
        unsigned_state.add_transfer("DIGIT", unsigned_n_state)
        unsigned_state.set_output("UINT_N")
        unsigned_n_state.add_transfer("DIGIT", unsigned_n_state)
        unsigned_n_state.set_output("UINT_N")
        signed_state.add_transfer("DIGIT", signed_n_state)
        signed_state.set_output("INT_N")
        signed_n_state.add_transfer("DIGIT", signed_n_state)
        signed_n_state.set_output("INT_N")
        return first

    @staticmethod
    def __punctuation_states_list(first: StateNode) -> StateNode:
        """
        构建标点符号的状态列表（, ; : :: ::< ?）。
        :param first: 起始状态结点。
        :return: 更新后的起始状态结点。
        """
        comma: StateNode = StateNode()
        semicolon: StateNode = StateNode()
        generic_start1: StateNode = StateNode()
        generic_start2: StateNode = StateNode()
        colon: StateNode = StateNode()
        question: StateNode = StateNode()
        dot: StateNode = StateNode()
        first.add_transfer(",", comma)
        first.add_transfer(";", semicolon)
        first.add_transfer(":", colon)
        first.add_transfer("?", question)
        first.add_transfer(".", dot)
        comma.set_output("COMMA")
        semicolon.set_output("SEMICOLON")
        colon.add_transfer(":", generic_start1)
        generic_start1.add_transfer("<", generic_start2)
        colon.set_output("COLON")
        # 两个冒号后不跟"<"时不是泛型起始，而是"省略的切片中段"（如s[a::c]，
        # 见.ai_changes/0.1/206一.5(b)）。原先此状态没有输出，整个`::`被判为
        # "Unexpected character"而无法写出该切片；现输出SCOPE，由解析器在方括号
        # 内拆成两个COLON（见global_parser的_expand_scope_tokens），方括号外的
        # SCOPE仍按"Unexpected token"报错
        generic_start1.set_output("SCOPE")
        question.set_output("QUESTION")
        generic_start2.set_output("GENERIC_START")
        dot.set_output("DOT")
        return first
        
    @staticmethod
    def __string_states_list(first_state: StateNode, double_quote: bool) -> StateNode:
        """
        构建字符串常量的状态列表（双引号或单引号字符串）。
        :param first_state: 起始状态结点。
        :param double_quote: 是否使用双引号。
        :return: 更新后的起始状态结点。
        """
        quote: str = "\"" if double_quote else "\'"
        # 刚读到开引号：其后若还是同种引号，既可能是空短字符串`""`、也可能是长字符
        # 串`"""`的开头（由second_empty继续判定）；否则进first_body读内容。
        first: StateNode = StateNode()
        # 空短字符串（`""`，输出STRING）：仍保留到长字符串起始状态third的同种引号
        # 转移——第三个引号把`""`与后续内容连成长字符串。
        second_empty: StateNode = StateNode()
        # 已读到内容（first_body）与它收尾的状态（second_body）。second_body**没有**
        # 同种引号转移：紧跟着再来一个引号是"无空白相邻的字符串"（`"a""b"`），由
        # lex()报词法错误（见B15）。原先first自环后无法区分"空串"与"有内容的串"，
        # `"a""b"`被`"a""`+长字符串起始状态吞掉，一个记号都不产生。
        first_body: StateNode = StateNode()
        second_body: StateNode = StateNode()
        third: StateNode = StateNode()
        forth: StateNode = StateNode()
        fifth: StateNode = StateNode()
        sixth: StateNode = StateNode()
        escape1: StateNode = StateNode()
        escape2: StateNode = StateNode()
        first_state.add_transfer(quote, first)
        first.add_transfer(quote, second_empty)
        first.add_transfer("CHAR", first_body)
        first.add_transfer("\\", escape1)
        escape1.add_transfer("CHAR", first_body)
        second_empty.add_transfer(quote, third)
        second_empty.set_output("STRING")
        first_body.add_transfer(quote, second_body)
        first_body.add_transfer("CHAR", first_body)
        first_body.add_transfer("\\", escape1)
        second_body.set_output("STRING")
        third.add_transfer(quote, forth)
        third.add_transfer("CHAR", third)
        third.add_transfer("\n", third)
        third.add_transfer("\\", escape2)
        escape2.add_transfer("CHAR", third)
        forth.add_transfer(quote, fifth)
        forth.add_transfer("CHAR", third)
        fifth.add_transfer(quote, sixth)
        fifth.add_transfer("CHAR", third)
        sixth.set_output("LONG_STRING")
        # 文件在字符串内结束时原先零记号、零诊断（见B15）
        _mark_incomplete(first, "string")
        _mark_incomplete(first_body, "string")
        _mark_incomplete(escape1, "string")
        _mark_incomplete(third, "long_string")
        _mark_incomplete(forth, "long_string")
        _mark_incomplete(fifth, "long_string")
        _mark_incomplete(escape2, "long_string")
        return first_state
