# -*- coding: utf-8 -*-
from .global_parser import GlobalParser
from .utils import (ParsingResult, MAX_NESTING_DEPTH, NESTING_TOO_DEEP_MESSAGE,
                    count_nesting, nesting_entry)
from utils import Token, SourceInfo
from utils.file_marks import COMMAND_POSTFIX, GLOBAL_COMMAND_POSTFIX, CACHE_DIR, get_cache_path
from utils.cache_io import note_cache_rebuild_attempt, write_text_atomic_resilient, \
    note_rebuild_cycle, clear_rebuild_cycles, MAX_REBUILD_CYCLES
from utils.compiler_fingerprint import (
    dependency_source_stamp, cache_matches_dependency_sources,
    write_cache_dependency_fingerprint)
from utils.logger import Logger
from utils.task import TaskResult, TaskResultState

from enum import Enum
import os
from typing import Optional, Callable, Sequence, Mapping, Any, Union


class _ExprState(Enum):
    """
    表达式状态类，用来表示当前的表达式状态。其中：
    - EXPR_ENDING表示刚刚结束了一个表达式，后续可以添加二元运算符等中缀符号。
    - EXPR_STARTING表示期望一个新的表达式，此时添加的中缀符号应当视为非法，或者视为一元运算符。
    - INDEXABLE_ENDING是EXPR_ENDING的一种子状态，这一状态表示前一表达式（可能）可以取索引。
    - CALLABLE_ENDING是INDEXABLE_ENDING的一种子状态。这一状态表示前一表达式（可能）可以被调用。
    - CAST_STARTING是EXPR_STARTING的一种子状态。结束此状态时，应当连接如下文本到IR：["SET_EXPR"]
    - UPDATE_STARTING表示对象更新表达式的花括号的开始，此时应当只接受左花括号和对象更新表达式，直至匹配的右花括号结束。
    """
    EXPR_ENDING = ("EXPR_ENDING", None)
    EXPR_STARTING = ("EXPR_STARTING", None)
    INDEXABLE_ENDING = ("INDEXABLE_ENDING", EXPR_ENDING)
    CALLABLE_ENDING = ("CALLABLE_ENDING", INDEXABLE_ENDING)
    CAST_STARTING = ("CAST_STARTING", EXPR_STARTING)
    UPDATE_STARTING = ("UPDATE_STARTING", None)
    # 后续按需添加状态

    def __eq__(self, other: Union["_ExprState", tuple[str, Optional["_ExprState"]]]) -> bool:
        if isinstance(other, _ExprState):
            return self.value[0] == other.value[0]
        elif isinstance(other, tuple):
            return self.value[0] == other[0]
        else:
            return False


def _is_substate(substate: _ExprState | tuple[str, _ExprState], state: _ExprState | tuple[str, _ExprState]) -> bool:
    """
    检查substate是否为state的子状态。
    """
    target_name: str = substate.value[0] if isinstance(substate, _ExprState) else substate[0]
    while state is not None:
        state_tuple = state.value if isinstance(state, _ExprState) else state
        if target_name == state_tuple[0]:
            return True
        # noinspection PyTypeChecker
        state = state_tuple[1]
    return False


__PARSER_UTILS_WITH_ARGS_TYPE = Callable[["ExprParser", Sequence[Any], Mapping[Any, Any]], Optional[list[str]]]
__PARSER_UTILS_WITHOUT_ARGS_TYPE = Callable[["ExprParser"], Optional[list[str]]]
__PARSER_UTILS_TYPE = __PARSER_UTILS_WITH_ARGS_TYPE | __PARSER_UTILS_WITHOUT_ARGS_TYPE

__PARSER_UTILS_WITH_STATE_WITH_ARGS_TYPE = Callable[["ExprParser", Sequence[Any], Mapping[Any, Any]], Optional[tuple[list[str], _ExprState]]]
__PARSER_UTILS_WITH_STATE_WITHOUT_ARGS_TYPE = Callable[["ExprParser"], Optional[tuple[list[str], _ExprState]]]
__PARSER_UTILS_WITH_STATE_TYPE = __PARSER_UTILS_WITH_STATE_WITH_ARGS_TYPE | __PARSER_UTILS_WITH_STATE_WITHOUT_ARGS_TYPE


_OPERATOR_TYPES: set[str] = {
    "ADD", "SUB", "MUL", "MATMUL", "DIV", "MOD", "POW", "LSHIFT", "RSHIFT", "AND", "BIT_AND", "OR", "BIT_OR",
    "BIT_XOR", "EQ", "NE", "LT", "GT", "LE", "GE"
}
_EXPR_SPLITTERS: set[str] = {"COMMA", "L_BRACKET", "L_SQUARE_BRACKET", "L_CURLY_BRACKET", "QUESTION", "COLON"}

# _lex_unary_op里"其后期望一个操作数"的记号：表达式分隔符与赋值号。赋值号右侧是
# 一个**新的表达式**（声明/赋值的初值、关键字实参`f(x = -3)`、更新项`.x = -1`都
# 可能是以一元运算符开头的表达式），故它后面同样期望操作数。原先只看
# _EXPR_SPLITTERS，ASSIGN不在其中，`f(x = -3)`里的`-`于是没被改写成NEG、在
# 操作数位置以`Unexpected token: -`报错（位置实参`f(-3)`正常，见开发疑问记录239五
# 的agStd探针r2_negkw）。
_OPERAND_EXPECTING_TYPES: set[str] = _EXPR_SPLITTERS | {"ASSIGN"}

# 前缀运算符记号（一元`+ - ! ~`与解包`*`）：_lex_unary_op的check_unary_op问的是
# "下一个记号是否开启一个操作数"，而前缀运算符之后必然跟操作数——紧随其后的
# `+`/`-`/`*`也必须按一元改写（`!-x`的`-`是NEG、`- -x`的后一个`-`是NEG、
# `**-1`的`-`是NEG）。原先不把它们计入该判定，于是前缀运算符之后
# check_unary_op=False，`!-x`/`~-x`/`~+x`/`!+x`/`- -x`这类**合法**写法在需要
# 操作数的位置看到SUB/ADD而以`Unexpected token: -`报错，与手册"运算符优先级"
# 一节的"一元运算符从右到左结合"相悖（同一个`-`在`-!x`里能解析、在`!-x`里不能，
# 见开发疑问记录222任务D）。_OPERATOR_TYPES本身只描述二元运算符，故另立一个
# 集合，避免"二元"这一含义被稀释。
_PREFIX_OPERATOR_TYPES: set[str] = {"POS", "NEG", "NOT", "INVERSE", "UNPACK"}

# 能开启一个操作数的记号（_parse_operand与_parse_unary_op的入口集合，见
# __check_operand_end）：字面量、标识符与本层关键字、左括号、一元运算符。
# SCOPE（方括号外的`::`）也在其中：方括号内的`::`在加载记号时已被拆成两个
# COLON（见_expand_scope_tokens），泛型起点是另一个记号GENERIC_START，故落在
# 操作数里的SCOPE一定是误写（`5::-1`，见开发疑问记录208）。
_OPERAND_START_TYPES: set[str] = {
    "IDENTIFIER", "THIS", "L_BRACKET", "L_SQUARE_BRACKET", "L_CURLY_BRACKET",
    "INT32", "UINT32", "INT_N", "UINT_N", "SIZE_T", "FLOAT", "DOUBLE",
    "STRING", "LONG_STRING", "RAW_STRING", "TRUE", "FALSE", "SQ", "FN",
    "POS", "NEG", "NOT", "INVERSE", "UNPACK", "SCOPE",
}

# 对象更新块（`src => { ... }`）中条目之间的分隔记号。第256轮按60.txt二.9的
# 答复"考虑严格化为只允许分号形式"收紧为**只允许分号**（见开发疑问记录
# 256三.x）：逗号分隔不再是等价写法，报定向错误；尾随分号仍可写、最后一项后的
# 分号可省略；空块合法。前导与连续分号同样拒绝（改前二者都被静默接受，
# 见开发疑问记录207五.6与255三.6）。
_UPDATE_ITEM_SEPARATORS: list[str] = ["SEMICOLON"]
# 更新项的值表达式在此结束：除条目分隔符外，**逗号**也要结束值——这样
# `{ .x = 1, .y = 2 }` 的逗号留给_parse_update报"只允许分号"的定向错误，
# 而不是被当作值表达式的一部分（原先逗号是合法分隔符，不需要这条）。
_UPDATE_VALUE_ENDS: list[str] = _UPDATE_ITEM_SEPARATORS + ["COMMA", "R_CURLY_BRACKET"]

_BLANK_TOKEN: Token = Token("", ["_BLANK"])

# 无后缀整数字面量的提升范围（见_parse_int，开发疑问记录204五）
_INT32_MAX: int = 0x7FFFFFFF
_INT64_MAX: int = 0x7FFFFFFFFFFFFFFF
_UINT64_MAX: int = 0xFFFFFFFFFFFFFFFF


def _parse_int_literal_value(text: str) -> Optional[int]:
    """按进制前缀把整数字面量的文本解析为Python int；非法数字返回None。

    与后端IntegerLiteral._parse_int的约定一致：0x十六进制、0o/前导0八进制、
    0b二进制（见开发疑问记录204五）。

    词法器只按前缀吞下记号，**不校验该进制里的数字是否合法**：`08`、`0x`、
    `0xZZ`、`0o8` 都会成为INT32记号，原先在此直接`int(text, base)`会抛
    `ValueError`，用户拿到的是编译器的Python回溯（无`[ERROR]`行、无源位置，
    见开发疑问记录223五H2）。现在返回None，由调用方按普通编译错误报出。
    """
    try:
        if text.startswith(("0x", "0X")):
            return int(text, 16)
        if text.startswith(("0o", "0O")):
            return int(text[2:], 8)
        if text.startswith(("0b", "0B")):
            return int(text[2:], 2)
        if len(text) > 1 and text[0] == "0":
            # 前导0的八进制形式（C99兼容）
            return int(text, 8)
        return int(text, 10)
    except ValueError:
        return None


def _set_loc_command(parse_func: __PARSER_UTILS_TYPE) -> __PARSER_UTILS_TYPE:
    """
    装饰器：自动为解析函数注入位置信息和源代码文本，并生成SET_INFO命令。
    :param parse_func: 被装饰的解析函数。
    :return: 装饰后的包装函数。
    """
    def wrapper(self: "ExprParser", *args, **kwargs) -> Optional[list[str]]:
        # self._logger.debug(f"Enter function {parse_func.__name__}")
        start_line, start_col, _, _ = self._src_info.location_tuple
        start_token_count: int = self._current
        result = parse_func(self, *args, **kwargs)
        end_token_count: int = self._current
        codes: str = "".join([token.text for token in self._tokens[start_token_count:end_token_count]])
        self._src_info.set_text(codes)
        if result is not None:
            command = result
            _, _, end_line, end_col = self._src_info.location_tuple
            return [f"SET_INFO {start_line} {start_col} {end_line} {end_col}"] + command
        self._logger.debug(f"Exit function {parse_func.__name__}")
        return None

    return wrapper


def _set_loc_command_with_state(parse_func: __PARSER_UTILS_WITH_STATE_TYPE) -> __PARSER_UTILS_WITH_STATE_TYPE:
    """
    装饰器：自动为解析函数注入位置信息和源代码文本，并生成SET_INFO命令（带表达式状态）。
    :param parse_func: 被装饰的解析函数。
    :return: 装饰后的包装函数。
    """
    def wrapper(self: "ExprParser", *args, **kwargs) -> Optional[tuple[list[str], _ExprState]]:
        # self._logger.debug(f"Enter function {parse_func.__name__}")
        start_line, start_col, _, _ = self._src_info.location_tuple
        start_token_count: int = self._current
        result = parse_func(self, *args, **kwargs)
        end_token_count: int = self._current
        codes: str = "".join([token.text for token in self._tokens[start_token_count:end_token_count]])
        self._src_info.set_text(codes)
        if result is not None:
            command, state = result
            _, _, end_line, end_col = self._src_info.location_tuple
            return [f"SET_INFO {start_line} {start_col} {end_line} {end_col}"] + command, state
        self._logger.debug(f"Exit function {parse_func.__name__}")
        return None

    return wrapper


class ExprParser(GlobalParser):
    """
    表达式解析器，负责解析Viola语言中的各种表达式。
    """

    def __init__(self, workspace: str) -> None:
        """
        初始化表达式解析器。
        :param workspace: 工作区路径。
        """
        super().__init__(workspace)
        # _parse_type刚刚解析的类型的泛型参数列表是否被`>>`多闭合了一层
        # （见_parse_type与_parse_type_list）
        self._type_extra_closures: int = 0
        # 二元运算符的区间分类缓存（见_split_by_bin_op）：键为(起点,终点)，值为
        # _scan_top_level_bin_ops的结果。同一段区间会被优先级阶梯上的每一层各扫
        # 一遍（11层），这里让每段区间只分类一次；换一份记号流时在_load_tokens里
        # 清空（按下标缓存只在同一段记号流内有意义）。
        self._bin_op_scan_cache: dict[tuple[int, int],
                                      tuple[list[tuple[int, str, int]], int]] = {}

    def _load_tokens(self, tokens: list[Token]) -> None:
        """加载记号流（见GlobalParser._load_tokens），同时清空二元运算符分类缓存。

        分类缓存按(起点,终点)记下区间内顶层运算符的位置，下标只在**同一段记号流**
        内有意义：换了一份记号后同一对下标指向别的记号，故必须清空。
        """
        super()._load_tokens(tokens)
        self._bin_op_scan_cache.clear()

    def parse_all_expr(self, parsing_result: ParsingResult) -> Optional[list[str]]:
        """
        解析解析结果中的所有表达式。
        :param parsing_result: 解析结果对象。
        :return: 完整命令列表，失败返回None。
        """
        command = parsing_result.command
        # 闭包字面量在表达式层展开（282.txt三.4(a)）：表达式解析期间闭包体内
        # 的新表达式切片经_add_parsing_slice记入**本解析结果共享的**切片表
        # （RAW下标是全表绝对下标），故这里让本解析器的_expr_tokens与它同体。
        self._expr_tokens = parsing_result.expr_tokens
        # 单趟构建结果列表：原先每替换一个RAW都要把整条命令表重建两次
        # （command[:i] + result + command[i+1:]），E个表达式×C条命令即O(E×C)，
        # 且每轮都要重新求一次len(command)（见开发疑问记录224二.9）。语义等价：
        # 原实现替换后把游标跳过插入的len(result)条，所以游标始终停在"原表里
        # 未被替换的下一条"上，插入的命令本身从不被再扫描——正是下面遇到RAW就
        # extend、否则append的同一顺序；result为空时两者同样把该RAW条目删掉。
        # 282轮起例外：表达式层的闭包字面量展开时，其**函数体里的表达式**以RAW
        # 形式出现在插入的命令里（闭包体的语句解析复用语句层机制，内部表达式
        # 记切片发RAW）——这些嵌套RAW必须继续展开，故对插入结果做一次嵌套
        # 展开循环（仅当其中确有RAW时才进循环，常规表达式零开销）。
        out: list[str] = []
        current_command_count: int = 0
        expr_count: int = 0
        command_count: int = len(command)
        while current_command_count < command_count:
            if command[current_command_count].startswith("RAW "):
                result = self.__expand_raw(command[current_command_count], parsing_result, expr_count)
                if result is None:
                    return None
                expr_count += 1
                out.extend(result)
            else:
                out.append(command[current_command_count])
            current_command_count += 1
        return out

    def __expand_raw(self, raw_command: str, parsing_result: ParsingResult,
                     expr_count: int) -> Optional[list[str]]:
        """展开一条RAW命令为它的表达式命令（含嵌套RAW的继续展开）。

        RAW的第二个字段是**切片下标**（见_add_parsing_slice）：命令流里RAW的
        出现顺序不一定等于切片的记录顺序——类的**静态属性**命令由_parse_class_body
        统一排在方法命令之前（`prop_command + func_command`），而切片按源码顺序
        记录，于是"写在某个方法之后的静态属性初值"在命令流里先于该方法体里的
        表达式出现。原先按出现顺序取`expr_tokens[expr_count]`，两者就错位：静态
        属性初值被解析成方法体里那个表达式（实测`public static int32 s = 5;`写在
        带参数构造函数之后时，s的初值被解析成构造函数体的`n0`，构造函数的形参
        因此报`Name n0 is not defined.`；探针p36_static_plain在HEAD上同样复现，
        属预存在缺陷，见开发疑问记录267五·D1）。按记录下来的下标取切片，与顺序
        无关；下标异常（旧缓存/手工改写的命令流）时退回顺序取值，保持原有行为。

        嵌套展开（282轮）：切片的解析结果里若还有RAW（闭包体里的表达式），逐个
        原位替换继续展开——RAW的下标是共享切片表的绝对下标（见parse_all_expr的
        _expr_tokens同体说明），展开顺序不影响取片。
        :param raw_command: 形如`RAW <下标> <位置> <源文本>`的命令。
        :param parsing_result: 本模块的解析结果（切片表的所有者）。
        :param expr_count: 顺序取值的回退用计数。
        :return: 展开后的命令列表（不含RAW）；解析失败返回None。
        """
        raw_data = raw_command.split(" ")
        location_str = raw_data[2].split(":")
        self._src_info.set_loc(int(location_str[0]), int(location_str[1]), int(location_str[2]), int(location_str[3]))
        self._src_info.set_text(" ".join(raw_data[3:]))
        try:
            expr_index: int = int(raw_data[1])
        except (IndexError, ValueError):
            expr_index = expr_count
        if expr_index < 0 or expr_index >= len(parsing_result.expr_tokens):
            expr_index = expr_count
        expr_token = parsing_result.expr_tokens[expr_index]
        result = self.parse_single_expr(expr_token)
        if result is None:
            return None
        # 嵌套RAW的继续展开：原位替换直到结果里没有RAW（闭包体可多层嵌套）
        while True:
            nested_pos: Optional[int] = next(
                (i for i, c in enumerate(result) if c.startswith("RAW ")), None)
            if nested_pos is None:
                break
            nested_result = self.__expand_raw(result[nested_pos], parsing_result, expr_count)
            if nested_result is None:
                return None
            result[nested_pos:nested_pos + 1] = nested_result
        return result

    def parse_expr_to_file(self, file_path: str, thread_index: int = 0) -> TaskResult:
        """
        解析表达式并将结果写入文件。
        :param file_path: 源文件路径。
        :param thread_index: 线程索引。
        :return: 任务结果。
        """
        self._logger = Logger(f"Expression Parser[{thread_index}]")
        self._logger.info(f"Start parsing expressions from {file_path}")
        # 本次解析中_raise报出的错误数（见_error_count）：报错后不再进入后端
        self._error_count = 0
        self._src_info = SourceInfo(file_path)
        file_abs_path = os.path.abspath(file_path)
        cache_path = get_cache_path(self._workspace, file_abs_path)
        cache_file_path = cache_path + COMMAND_POSTFIX
        global_command_path = cache_path + GLOBAL_COMMAND_POSTFIX
        if not self._set_file_lock(cache_path):
            # 该文件正在被其他线程解析，重新入队等待
            return TaskResult(TaskResultState.DELAYED, [["violac", "parse-expr", file_path]])
        self._held_locks.add(cache_path)
        try:
            passed: bool = False
            if os.path.exists(cache_file_path) and os.path.exists(global_command_path):
                try:
                    cache_mtime: float = os.path.getmtime(cache_file_path)
                    passed = cache_mtime >= os.path.getmtime(global_command_path)
                    if passed:
                        # 被导入模块的声明面变化不会改写本模块的命令流：表达式缓存
                        # 还必须不早于"依赖源文件时间戳"（见开发疑问记录247五·D1）
                        passed = cache_mtime >= dependency_source_stamp(cache_path)
                    if passed:
                        # 也验证写入缓存时的源内容摘要，防同mtime改写复用旧表达式
                        # （开发疑问记录271·D2）。
                        passed = cache_matches_dependency_sources(cache_file_path) \
                            and cache_matches_dependency_sources(global_command_path)
                except OSError:
                    # 两个命令流之一在"检查存在"与"取mtime"之间被并发进程删掉
                    # （同一工作区上的另一次编译、--clear-cache，见开发疑问记录211五.16）：
                    # 按"缓存不可用"处理（下面按未命中重建），而不是让FileNotFoundError
                    # 以内部错误打断整次编译
                    passed = False
            if passed:
                # 已解析过表达式且全局命令未更新，直接复用已有结果
                self._logger.info(f"Passed: {file_path}")
                clear_rebuild_cycles("parse-expr", cache_path)
                return TaskResult(TaskResultState.SUCCESS, [["violac", "run-vm", file_path]])
            if not os.path.exists(cache_file_path) and not os.path.exists(global_command_path):
                # 全局命令流与表达式命令流都不在：本模块的解析结果尚未写出（或刚被
                # 清掉），此时读数只会抛FileNotFoundError、把整次编译以内部错误打断
                # （偶发，实测在满载并发时约1/16~2/3次不等；HEAD上同样偶发，见
                # 开发疑问记录210五"缓存文件读写竞态"）。重新安排全局解析：它会把
                # 两个命令流写出（或报出真正的解析错误），比在此崩溃可诊断得多。
                if not note_cache_rebuild_attempt("parse-expr", global_command_path):
                    self._logger.error(f"Cannot read the parse cache of {file_path}; "
                                       f"delete the cache directory (--clear-cache) and try again")
                    return TaskResult(TaskResultState.FAILURE)
                if not note_rebuild_cycle("parse-expr", cache_path):
                    self._logger.error(f"Cannot make progress on {file_path}: its expression "
                                       f"cache has been rebuilt {MAX_REBUILD_CYCLES} times and "
                                       f"is still not available; the workspace cache directory "
                                       f"is probably being changed concurrently (--clear-cache "
                                       f"by another process), or a source file's timestamp is "
                                       f"always newer than its cache (check the file timestamps "
                                       f"/ system clock). Retry the compile, or give each compiler "
                                       f"process its own workspace cache.")
                    return TaskResult(TaskResultState.FAILURE)
                self._logger.debug(f"Cache of {file_path} is not ready, retrying")
                return TaskResult(TaskResultState.DELAYED, [["violac", "parse", file_path]])
            parsing_result: ParsingResult = ParsingResult.try_read(cache_path)
            if parsing_result is None:
                # 命令流/符号表/表达式记号缓存中有一个在"检查存在"与"读取"之间
                # 消失或读不出来（并发编译、--clear-cache，见开发疑问记录211五.16）：
                # 重新安排全局解析重建它们（有界重试），而不是让FileNotFoundError
                # 以内部错误打断整次编译、丢掉真正的报错正文
                if not note_cache_rebuild_attempt("parse-expr", cache_path):
                    self._logger.error(f"Cannot read the parse cache of {file_path}; "
                                       f"delete the cache directory (--clear-cache) and try again")
                    return TaskResult(TaskResultState.FAILURE)
                if not note_rebuild_cycle("parse-expr", cache_path):
                    self._logger.error(f"Cannot make progress on {file_path}: its expression "
                                       f"cache has been rebuilt {MAX_REBUILD_CYCLES} times and "
                                       f"is still not readable; the workspace cache directory "
                                       f"is probably being changed concurrently (--clear-cache "
                                       f"by another process), or a source file's timestamp is "
                                       f"always newer than its cache (check the file timestamps "
                                       f"/ system clock). Retry the compile, or give each compiler "
                                       f"process its own workspace cache.")
                    return TaskResult(TaskResultState.FAILURE)
                self._logger.debug(f"Cache of {file_path} is not readable, retrying")
                return TaskResult(TaskResultState.DELAYED, [["violac", "parse", file_path]])
            self._imports = parsing_result.imports if parsing_result.imports is not None else {}
            command = self.parse_all_expr(parsing_result)
            if command is None or self._error_count > 0:
                # _raise报出的错误（如模块里没有该成员）：结果里对应位置是残缺的，
                # 不再进入后端，否则后端会在残缺结果上再报一条与真实原因无关的
                # 错误（见开发疑问记录202二.2）
                self._logger.error(f"Failed to parse {file_path}")
                return TaskResult(TaskResultState.FAILURE)
            os.makedirs(os.path.dirname(cache_file_path), exist_ok=True)
            # 原子写出（写临时文件+改名）：命令流在写出期间不会以"截断到一半"
            # 的形态被并发读者看到（见utils.cache_io与开发疑问记录211五.16）
            # 缓存文件的写出对"缓存目录刚被并发进程清空"容错（见utils.cache_io）
            if write_text_atomic_resilient(
                    cache_file_path, "\n".join(command).replace("\n\n", "\n")):
                write_cache_dependency_fingerprint(cache_file_path)
            self._logger.info(f"Successfully parsed expressions from {file_path}")
            # 本模块的表达式解析已成功：清零它的重排计数（见note_rebuild_cycle）
            clear_rebuild_cycles("parse-expr", cache_path)
            return TaskResult(TaskResultState.SUCCESS, [["violac", "run-vm", file_path]])
        finally:
            self._held_locks.discard(cache_path)
            self._remove_file_lock(cache_path)

    @nesting_entry
    def parse_single_expr(self, expr_tokens: list[Token]) -> Optional[list[str]]:
        """
        解析单个表达式。
        :param expr_tokens: 表达式的记号列表。
        :return: 表达式对应的命令列表，失败返回None。
        """
        self._load_tokens(expr_tokens)
        self._lex_unary_op()
        self._current = 0
        if len(expr_tokens) == 0:
            self._raise("Empty expression")
            return None
        result: Optional[list[str]] = self._parse_expr(len(expr_tokens))
        if result is not None and self._current < len(expr_tokens):
            # 表达式未消费完全部记号：余下的记号不再产生任何命令，语句会被静默
            # 改变含义（如把不是运算符的标识符写进表达式：`a >= 0 and b >= 0`
            # 生成`a >= 0 >= 0`，见开发疑问记录197）。此处按语法错误报出
            self._raise_unexpected_token()
            return None
        return result

    def _lex_unary_op(self) -> None:
        """
        预处理一元运算符，将加减乘等标记转换为一元运算符标记。

        改写与否只看**当前记号左侧**的信息（check_unary_op：期望一个操作数），
        故按右结合连着写的一元运算符（`- -x`、`!-x`）逐个都能改写
        （见_PREFIX_OPERATOR_TYPES与开发疑问记录222任务D）。
        """
        check_unary_op: bool = True
        while self._current < self._tokens_num:
            t: Token = self._get_current()
            if check_unary_op:
                if "ADD" in t.type:
                    t.set_types(["POS"])
                elif "SUB" in t.type:
                    t.set_types(["NEG"])
                elif "MUL" in t.type:
                    t.set_types(["UNPACK"])
            # 注意这里看的是**改写之后**的记号类型：改写出的POS/NEG/UNPACK也是
            # 前缀运算符，其后仍然期望操作数
            check_unary_op = len(
                (_OPERATOR_TYPES | _OPERAND_EXPECTING_TYPES | _PREFIX_OPERATOR_TYPES) & set(t.type)) > 0
            self._next()

    @_set_loc_command_with_state
    def _parse_add_sub(self, end_pos: int) -> Optional[tuple[list[str], _ExprState]]:
        """解析加减法表达式。"""
        return self._parse_bin_math_op(
            {"ADD": "MAKE EXPR ADD_OP", "SUB": "MAKE EXPR SUB_OP"},
            end_pos, self._parse_mul_div_mod
        )

    @_set_loc_command_with_state
    def _parse_and(self, end_pos: int) -> Optional[tuple[list[str], _ExprState]]:
        """解析逻辑与表达式。"""
        return self._parse_bin_math_op(
            {"AND": "MAKE EXPR AND_OP"},
            end_pos, self._parse_bit_or
        )

    @_set_loc_command
    @count_nesting(MAX_NESTING_DEPTH)
    def _parse_arg_list(self) -> Optional[list[str]]:
        """解析函数调用参数列表。

        每层实参列表（`f(f(f(...)))`）都是一层嵌套：按层计数，超限时报出带源
        位置的编译错误（见frontend.utils.count_nesting与开发疑问记录212二.6）；上限取
        MAX_NESTING_DEPTH=1000（213轮由2000降到1000，见开发疑问记录213二.1）。
        """
        command: list[str] = []
        if not self._match_type("L_BRACKET"):
            self._raise_unexpected_token()
            return None
        self._next()
        if self._match_type("R_BRACKET"):
            self._next()
            return []
        # 本实参表里是否已经出现过关键字实参（见开发疑问记录68二.7/B17）
        seen_kwarg: bool = False
        while self._current < self._tokens_num:
            if self._match_type("R_BRACKET"):
                self._next()
                break
            start_pos: int = self._current
            expr_start_pos: int = start_pos
            kwarg_name: str = ""
            # kwarg 检测：仅当实参以 IDENTIFIER ASSIGN 开头
            if self._match_type("IDENTIFIER"):
                name: str = self._get_current().text
                self._next()
                if self._match_type("ASSIGN"):
                    kwarg_name = name
                    self._next()
                    expr_start_pos = self._current
                else:
                    self._back_to(start_pos)
            if kwarg_name == "" and seen_kwarg and not self._match_types(
                    ["COMMA", "R_BRACKET", "R_SQUARE_BRACKET", "R_CURLY_BRACKET", "SEMICOLON"]):
                # 位置实参跟在关键字实参之后：手册要求乱序传值的部分（关键字实参）
                # 必须位于实参表最后。原先前端放行、由后端在构造调用AST时才报
                # "Trying to set an argument without name after keyword arguments."
                # （`f(a = 1, 2)`因此能过前端），现在按语法错误在实参起点直接
                # 拒绝（见开发疑问记录68二.7/B17）。位置实参在前、关键字实参在
                # 后（`f(1, a = 2)`）与纯关键字调用不受影响。
                # 分隔符/右括号不是实参的开头（如`f(a = 1, , b)`的空实参、
                # `f(a = 1, }`的括号错配）：留给下面的表达式解析报更贴切的
                # "Unexpected token"。
                self._raise("Positional argument follows keyword argument: all positional "
                            "arguments must come before the keyword arguments.")
                return None
            if kwarg_name != "":
                seen_kwarg = True
            # 扫描到实参列表结束的 R_BRACKET 或顶层 COMMA。
            # 泛型参数表的尖括号同样要计数：`f::<int, string>(...)`作为实参时，
            # 类型实参之间的逗号不是实参分隔符——原先不计数，实参在第一个逗号处
            # 被截断，其后的记号无法归属而报出与真实原因无关的"Unexpected token"
            # （见开发疑问记录202二.5）
            bracket_count: int = 0
            square_bracket_count: int = 0
            curly_bracket_count: int = 0
            angle_bracket_count: int = 0
            while self._current < self._tokens_num:
                if self._match_type("L_BRACKET"):
                    bracket_count += 1
                elif self._match_type("R_BRACKET"):
                    if bracket_count == 0:
                        break
                    bracket_count -= 1
                elif self._match_type("L_SQUARE_BRACKET"):
                    square_bracket_count += 1
                elif self._match_type("R_SQUARE_BRACKET"):
                    square_bracket_count -= 1
                elif self._match_type("L_CURLY_BRACKET"):
                    curly_bracket_count += 1
                elif self._match_type("R_CURLY_BRACKET"):
                    curly_bracket_count -= 1
                elif self._match_type("GENERIC_START"):
                    angle_bracket_count += 1
                elif self._match_type("GT") and angle_bracket_count > 0:
                    angle_bracket_count -= 1
                elif self._match_type("RSHIFT") and angle_bracket_count >= 2:
                    angle_bracket_count -= 2
                elif self._match_type("COMMA") and bracket_count == 0 and square_bracket_count == 0 and \
                        curly_bracket_count == 0 and angle_bracket_count == 0:
                    break
                self._next()
            end_pos: int = self._current
            self._back_to(expr_start_pos)
            expr_result = self._parse_expr(end_pos)
            if expr_result is None:
                return None
            command += expr_result
            command.append("CALL ADD_ARG" if kwarg_name == "" else f"CALL ADD_ARG {kwarg_name}")
            self._next_to(end_pos)
            if self._match_type("COMMA"):
                self._next()
            elif self._match_type("R_BRACKET"):
                self._next()
                break
        return command

    @_set_loc_command_with_state
    def _parse_attr_expr(self) -> Optional[tuple[list[str], _ExprState]]:
        """解析属性访问表达式（包括链式调用和索引）。"""
        id_list: list[str] = []
        is_prefix: bool = True
        expect_dot: bool = False
        command: list[str] = []
        while self._current < self._tokens_num:
            token = self._get_current()
            if self._match_types(["IDENTIFIER", "THIS"]):
                if expect_dot:
                    self._raise_unexpected_token("Expected dot. ")
                    return None
                if is_prefix:
                    if self._match_type("THIS") and len(id_list) > 0:
                        self._raise_unexpected_token()
                        return None
                    id_list.append(token.text if not self._match_type("THIS") else "_this")
                else:
                    command = ["MAKE EXPR ATTR_OP"] + command + ["CALL SET_CALLER", "CALL SET_ATTR " + token.text]
                expect_dot = True
                self._next()
            elif self._match_type("L_BRACKET"):
                if not expect_dot:
                    self._raise_unexpected_token()
                    return None
                expr_result = self._parse_arg_list()
                if expr_result is None:
                    return None
                if is_prefix:
                    is_prefix = False
                    command += self.__handle_id_prefix(id_list)
                command = ["MAKE EXPR CALL_OP"] + expr_result + command + ["CALL SET_FUNC"]
            elif self._match_type("L_SQUARE_BRACKET"):
                if not expect_dot:
                    self._raise_unexpected_token()
                    return None
                if is_prefix and len(id_list) > 0 and "_this" not in id_list \
                        and self.__type_brackets_then_dot_follow() > 0:
                    # `int32[].方法名`（未绑定数组方法值，见开发疑问记录244二.7）：
                    # **类型名**后跟空下标（可多级，`int32[][]`）再接成员，按
                    # "数组类型引用的成员"解析——与`using Ints = int32[];`之后写
                    # `Ints.方法名`同一形状（那条路径一直可用）。改前空下标不产生
                    # 任何命令、类型名被当值引用，报`Type name 'int32' can not be
                    # used as a value`。
                    # 名字不是类型时（`arr[].m`）发**空下标专用**的类型引用命令：
                    # 后端据此报定向报文（见开发疑问记录245二.6的答复"可以"——
                    # 原先只报`TypeRef is not a type`，读不出问题在哪）。值后面的
                    # 空下标本就无意义（改前静默丢掉`[]`、当作`arr.m`），两种
                    # 形状都不再有静默分支。
                    # 只认"空下标串后紧跟`.`"的写法：其余空下标形状（如`arr[]`
                    # 单独出现）维持既有解析，交给既有诊断。
                    type_name: str = ".".join(id_list)
                    imported_type_name: Optional[str] = self._import_qualified_type_name(type_name)
                    if imported_type_name is not None:
                        type_name = imported_type_name
                    bracket_count: int = self.__type_brackets_then_dot_follow()
                    command = ["MAKE EXPR EMPTY_SUBSCRIPT_TYPE_REF " + type_name]
                    for _ in range(bracket_count):
                        command = ["MAKE EXPR ARRAY_TYPE_REF"] + command + \
                            ["CALL SET_TYPE", "CALL POP"]
                    for _ in range(bracket_count * 2):
                        self._next()   # 空下标的每个记号
                    is_prefix = False
                else:
                    expr_result = self._parse_square_bracket_expr(_ExprState.INDEXABLE_ENDING)
                    if expr_result is None:
                        return None
                    if is_prefix:
                        is_prefix = False
                        command += self.__handle_id_prefix(id_list)
                    command = ["MAKE EXPR ITEM_OP"] + expr_result[0] + command + ["CALL SET_EXPR_LEFT"]
            elif self._match_type("GENERIC_START"):
                if not expect_dot:
                    self._raise_unexpected_token()
                    return None
                if is_prefix:
                    is_prefix = False
                    command += self.__handle_id_prefix(id_list)
                expr_result = self._parse_generic_expr()
                if expr_result is None:
                    return None
                command = ["MAKE EXPR GENERIC_CALL"] + command + ["CALL SET_GENERIC_EXPR"] + expr_result + ["CALL FINISH_GENERIC"]
            elif self._match_type("DOT"):
                if not expect_dot:
                    self._raise_unexpected_token()
                    return None
                expect_dot = False
                self._next()
            else:
                if not expect_dot:
                    self._raise_unexpected_token()
                    return None
                if is_prefix:
                    command += self.__handle_id_prefix(id_list)
                return command, _ExprState.CALLABLE_ENDING
        if is_prefix:
            command += self.__handle_id_prefix(id_list)
        return command, _ExprState.CALLABLE_ENDING

    def _parse_bin_math_op(
            self, op_maker_commands: dict[str, str], end_pos: int,
            inner_parser: Callable[[int], Optional[tuple[list[str], _ExprState]]],
            associativity_left: bool = True
    ) -> Optional[tuple[list[str], _ExprState]]:
        """解析二元数学运算表达式，支持左右结合性。"""
        if associativity_left:
            commands = self._parse_bin_op_left_associativity(op_maker_commands, end_pos, inner_parser)
        else:
            commands = self._parse_bin_op_right_associativity(op_maker_commands, end_pos, inner_parser)
        return commands

    @_set_loc_command_with_state
    def _parse_bin_op_left_associativity(
            self, op_maker_commands: dict[str, str], end_pos: int,
            inner_parser: Callable[[int], Optional[tuple[list[str], _ExprState]]]
    ) -> Optional[tuple[list[str], _ExprState]]:
        """解析左结合二元运算符表达式。"""
        token_start, token_end, op_list = self._split_by_bin_op(list(op_maker_commands.keys()), end_pos)
        if len(op_list) == 0:
            # 本层没有运算符：整段交给下一层。此时同样要检查是否解析到了结束位置——
            # 否则落在操作数尾部、又不是运算符的记号会被_next_to静默跳过，表达式
            # 的含义被悄悄改变（`f("abc"中"")`里的实参`中""`整段消失，见开发疑问
            # 记录208；有运算符时由下面循环里的同一检查拦住）
            sub_commands = inner_parser(end_pos)
            if sub_commands is None:
                return None
            if not self.__check_operand_end(end_pos):
                return None
            return sub_commands
        commands = list(map(lambda op: op_maker_commands[op], op_list[::-1]))
        state: _ExprState = _ExprState.CALLABLE_ENDING
        for i, start in enumerate(token_start):
            self._next_to(start)
            sub_commands = inner_parser(token_end[i])
            if sub_commands is None:
                return None
            if not self.__check_operand_end(token_end[i]):
                return None
            commands += sub_commands[0]
            state = sub_commands[1]
            if i > 0:
                commands += ["CALL SET_EXPR_RIGHT"]
            if i < len(token_start) - 1:
                commands += ["CALL SET_EXPR_LEFT"]
        return commands, state

    def __check_operand_end(self, end_pos: int) -> bool:
        """检查一个操作数是否解析到了它的结束位置。

        运算符切分（见_split_by_bin_op）把表达式切成若干操作数，每个操作数各自的
        结束位置由切分结果确定；子解析器若提前返回，其后的记号会被_next_to跳过而
        不产生任何命令，表达式因而被静默改变含义（如`a >= 0 and b >= 0`中的
        `and b`：and不是运算符，子解析器解析完`0`即返回，余下记号被跳过，生成
        `a >= 0 >= 0`，见开发疑问记录197）。此处报错并使解析失败，而不是生成错误的
        代码。

        判据看的是残余记号的**形态**，而不是列举某个"坏记号"清单：合法的提前返回
        只会停在不开启新操作数的记号上（本层或外层的二元运算符、实参表与切片的分隔
        逗号与冒号、三元运算符的问号、语句结束的分号，以及括号表达式的范围内那一个
        配对的`)`——_parse_bracket_expr按括号计数扫描，把`)`也包进了范围里），而残余
        里只要出现一个能开启操作数的记号（见_OPERAND_START_TYPES），它之后整段就必然
        是被静默丢弃的操作数。原先只查标识符与SCOPE，故这些形态直到本轮仍被放行：
        `f(5 5)`的第二个5、`f("a" 5)`的5、`f(true false)`的false、`f(g(1) 2)`的2、
        `(5 5) + 1`里括号内的第二个5、`f(5 (1))`与`f(5[0])`里的一整段后缀都会消失
        （见开发疑问记录209）。相邻的字符串字面量是合法的（_parse_string会连续读入
        拼成一个字面量），故不会留在残余里。

        :return: 操作数是否恰好解析到结束位置（否则已报出错误）。
        """
        # 空白与注释记号不参与判定（_next跳过它们，但按下标扫描时会遇到）
        remains: list[Token] = [
            self._tokens[pos] for pos in range(self._current, min(end_pos, self._tokens_num))
            if self._tokens[pos].type[0] not in ("_BLANK", "_COMMENT")
        ]
        for index, token in enumerate(remains):
            if index == len(remains) - 1 and "R_BRACKET" in token.type:
                # 范围末尾的那一个闭合括号是合法的：内层表达式正常停在它上面，
                # 随后由_parse_bracket_expr消费（见上）。只有它是残余里最后一个
                # 记号时才如此——`f((5) 5)`这类残余以`)`开头、其后还有操作数的
                # 情形仍要报错
                return True
            if len(_OPERAND_START_TYPES & set(token.type)) == 0:
                continue
            # 报错位置取该记号自身：残余可能以`)`等合法记号开头，而_src_info此时
            # 停在第一个残余记号上
            self._src_info.set_loc(*token.src_info.location_tuple)
            self._raise("Unexpected token: " + token.text)
            return False
        return True

    @_set_loc_command_with_state
    def _parse_bin_op_right_associativity(
            self, op_maker_commands: dict[str, str], end_pos: int,
            inner_parser: Callable[[int], Optional[tuple[list[str], _ExprState]]]
    ) -> Optional[tuple[list[str], _ExprState]]:
        """解析右结合二元运算符表达式（目前仅幂运算`**`）。

        右结合链中第一个运算符的右侧是"第二个运算符及其之后的整段"，故右侧
        递归调用本函数（同一优先级）解析，而不是把链上所有运算符一次性建好：
        递归解析出的命令流为`MAKE op1; <左>; SET_EXPR_LEFT; [MAKE op2; <左2>;
        SET_EXPR_LEFT; <右2>; SET_EXPR_RIGHT]; SET_EXPR_RIGHT`，在VM的栈式协议
        下最内层运算符先配齐两个操作数，再逐层成为外层运算符的右操作数。
        原先的写法是建好全部运算符后按源顺序给操作数赋值（`SET_EXPR_LEFT`一次、
        随后全为`SET_EXPR_RIGHT`）：第二个操作数就落进最外层运算符的右侧槽位，
        第三个操作数再赋同一槽位，报内部异常"Expression is already set"，
        最小例`int w = 2 ** 3 ** 2;`无法编译（见开发疑问记录205）。
        """
        token_start, token_end, op_list = self._split_by_bin_op(list(op_maker_commands.keys()), end_pos)
        if len(op_list) == 0:
            return inner_parser(end_pos)
        self._next_to(token_start[0])
        left_commands = inner_parser(token_end[0])
        if left_commands is None:
            return None
        if not self.__check_operand_end(token_end[0]):
            return None
        # 跳过第一个运算符，其右侧整段（到end_pos）由本函数递归解析
        self._next_to(token_start[1])
        if len(op_list) == 1:
            right_commands = inner_parser(end_pos)
        else:
            right_commands = self._parse_bin_op_right_associativity(op_maker_commands, end_pos, inner_parser)
        if right_commands is None:
            return None
        return [op_maker_commands[op_list[0]]] + left_commands[0] + ["CALL SET_EXPR_LEFT"] + right_commands[0] + \
            ["CALL SET_EXPR_RIGHT"], right_commands[1]

    @_set_loc_command_with_state
    def _parse_bit_and(self, end_pos: int) -> Optional[tuple[list[str], _ExprState]]:
        """解析按位与表达式。"""
        return self._parse_bin_math_op(
            {"BIT_AND": "MAKE EXPR BIT_AND_OP"},
            end_pos,
            self._parse_equal_expr
        )

    @_set_loc_command_with_state
    def _parse_bit_or(self, end_pos: int) -> Optional[tuple[list[str], _ExprState]]:
        """解析按位或表达式（优先级低于按位异或，见手册"运算符优先级"）。"""
        return self._parse_bin_math_op(
            {"BIT_OR": "MAKE EXPR BIT_OR_OP"},
            end_pos,
            self._parse_bit_xor
        )

    @_set_loc_command_with_state
    def _parse_bit_xor(self, end_pos: int) -> Optional[tuple[list[str], _ExprState]]:
        """解析按位异或表达式（优先级低于按位与、高于按位或，见手册"运算符优先级"）。"""
        return self._parse_bin_math_op(
            {"BIT_XOR": "MAKE EXPR BIT_XOR_OP"},
            end_pos,
            self._parse_bit_and
        )

    @_set_loc_command_with_state
    def _parse_bool(self) -> Optional[tuple[list[str], _ExprState]]:
        """解析布尔字面量（true/false）。"""
        result = [f"MAKE EXPR BOOL_LITERAL {self._get_current().text}"]
        self._next()
        return result, _ExprState.EXPR_ENDING

    @_set_loc_command_with_state
    @count_nesting(MAX_NESTING_DEPTH)
    def _parse_bracket_expr(self, current_state: _ExprState) -> Optional[tuple[list[str], _ExprState]]:
        """解析圆括号表达式（分组、调用、元组、类型转换）。

        每层圆括号都是一层嵌套：按层计数，超限时报出带源位置的编译错误
        （见frontend.utils.count_nesting与开发疑问记录212二.6）；上限取
        MAX_NESTING_DEPTH=1000（213轮由2000降到1000，见开发疑问记录213二.1）。
        """
        if not self._match_type("L_BRACKET"):
            self._raise_unexpected_token()
            return None
        command: list[str] = []
        start_pos: int = self._current
        is_tuple: bool = False
        bracket_count: int = 0
        square_bracket_count: int = 0
        curly_bracket_count: int = 0
        self._next()
        # 类型转换`(as T)value`：判定须在左括号之后立刻进行——原先该分支位于
        # self._back()之后，那时当前记号又回到了左括号本身，`_match_type("AS")`
        # 永远不成立，手册记载的类型转换因此从未解析成功（`(as int32)x`被当作
        # 实参列表解析并报"Unexpected token: as"，见开发疑问记录200）。
        if self._match_type("AS"):
            self._next()
            type_name = self._parse_type()
            if type_name is None:
                return None
            if not self._match_type("R_BRACKET"):
                self._raise_unexpected_token()
                return None
            self._next()
            operand_result = self._parse_operand()
            if operand_result is None:
                return None
            # SET_TYPE不弹出类型引用（类型别名共用该命令），故此处显式弹出，
            # 使SET_EXPR取到的待设置项是CAST_OP
            return (["MAKE EXPR CAST_OP"] + type_name + ["CALL SET_TYPE", "CALL POP"] +
                    operand_result[0] + ["CALL SET_EXPR"], _ExprState.CALLABLE_ENDING)
        if self._match_type("R_BRACKET"):
            self._next()
            if _is_substate(_ExprState.CALLABLE_ENDING, current_state):
                return [], _ExprState.CALLABLE_ENDING
            return ["MAKE EXPR TUPLE_REF", "CALL FINISH"], _ExprState.CALLABLE_ENDING
        self._back()
        if _is_substate(_ExprState.CALLABLE_ENDING, current_state):
            arg_list_result = self._parse_arg_list()
            if arg_list_result is None:
                return None
            return arg_list_result, _ExprState.CALLABLE_ENDING
        while self._current < self._tokens_num and bracket_count >= 0:
            if self._match_type("L_BRACKET"):
                bracket_count += 1
            elif self._match_type("R_BRACKET"):
                bracket_count -= 1
            elif self._match_type("L_SQUARE_BRACKET"):
                square_bracket_count += 1
            elif self._match_type("R_SQUARE_BRACKET"):
                square_bracket_count -= 1
            elif self._match_type("L_CURLY_BRACKET"):
                curly_bracket_count += 1
            elif self._match_type("R_CURLY_BRACKET"):
                curly_bracket_count -= 1
            elif self._match_type("COMMA") and bracket_count == 1 and square_bracket_count == 0 and curly_bracket_count == 0:
                end_pos: int = self._current
                self._back_to(start_pos)
                self._next()
                start_pos = end_pos
                expr_result = self._parse_expr(end_pos)
                if expr_result is None:
                    return None
                command += expr_result + ["CALL ADD_VALUE"]
                self._next()
                is_tuple = True
                continue
            if square_bracket_count < 0 or curly_bracket_count < 0:
                self._raise("Unbalanced brackets")
                return None
            self._next()
            if bracket_count <= 0:
                break
        if bracket_count > 0 or square_bracket_count != 0 or curly_bracket_count != 0:
            self._raise("Unbalanced brackets")
            return None
        end_pos: int = self._current
        self._back_to(start_pos)
        self._next()
        # 尾随逗号（一元组`(val,)`，见开发疑问记录219二.6）：comma分支把start_pos
        # 停在逗号上，故此处退回来再前进一格后正好落在本层的`)`上——最后一段是空的。
        # 空段只允许出现在**末尾**，此时不解析表达式（直接解析`)`会报
        # "Unexpected token: )"），且本层的`)`留给下面统一消费：若在此处`_next()`
        # 越过它，下面那一步会把**外层**的`)`也一并吃掉（如`f((5,))`，记号位置
        # 随即错位）。中间的空段（`(1,, 2)`）不在此列，仍由_parse_expr在逗号上报错。
        if self._current < end_pos and not self._match_type("R_BRACKET"):
            expr_result = self._parse_expr(end_pos)
            if expr_result is None:
                return None
            command += expr_result
            if is_tuple:
                command.append("CALL ADD_VALUE")
            else:
                command.append("CALL SET_EXPR")
        elif self._current >= end_pos:
            self._next()
        # 子表达式的解析停在本层的右括号上（_parse_expr以end_pos为界，
        # 不在界内消费括号），此处消费它，否则括号表达式之后的后缀
        # （如(a + 1).toString()）无法解析（见开发疑问记录166）
        if self._match_type("R_BRACKET"):
            self._next()
        if is_tuple:
            return ["MAKE EXPR TUPLE_REF"] + command + ["CALL FINISH"], _ExprState.EXPR_ENDING
        # 括号表达式之后允许继续调用与取索引（如(f)(x)、(arr)[0]）：
        # CALLABLE_ENDING是INDEXABLE_ENDING的子状态、后者又是EXPR_ENDING的子状态，
        # 故原先以EXPR_ENDING收尾的用法（二元运算符等）不受影响
        # （见开发疑问记录175(a)）
        return ["MAKE EXPR BRACKETS_OP"] + command, _ExprState.CALLABLE_ENDING

    @_set_loc_command_with_state
    def _parse_closure_expr(self) -> Optional[tuple[list[str], _ExprState]]:
        """表达式位置的闭包字面量（282.txt三.4(a)的放开）：`sq/fn(...) -> (...) { 体 }`。

        改前此处一律拒绝（"Please use auto type here."，闭包字面量只支持
        `auto 名 = sq/fn(...)...;`的声明语句形式，见开发疑问记录68二.7与附录B9）；
        282轮按用户答复放开为**任意操作数位置**可用——声明语句形态照旧由语句层
        直解（见_parse_decl_assign_op_stmt的auto形态拦截），其余位置（赋值右值、
        调用实参、数组/元组元素、返回表达式等）在此按与语句层同一套机制内联展开：
        `MAKE EXPR CLOSURE` + 匿名DEF（`_parse_func`的闭包路径，经_def载荷改写）
        + 体块 + `CALL SET_DEF`。

        展开的命令与`_parse_closure_stmt`的声明形态逐字节同构（仅外层语句命令
        不同），故语义与手写完全一致：函数体里的语句由语句层机制解析、体内的
        表达式记入共享切片表发RAW（见parse_all_expr的_expr_tokens同体说明与
        __expand_raw的嵌套展开）、闭包体可以再嵌闭包。
        """
        kind: str = "SQ" if "SQ" in self._get_current().type else "FN"
        closure_result = self._parse_func([], kind, True, True)
        if closure_result is None:
            return None
        closure_commands, closure_symbol = closure_result
        # 闭包为匿名函数，无符号表条目：把参数名与返回类型信息附加到DEF命令
        # （格式：MAKE DEF SQ/FN !ANONYMOUS <参数类型%参数名%...>!<返回类型%返回名%...>，
        # 与_parse_closure_stmt一致）
        rets_info: str = closure_symbol[3] if len(closure_symbol) > 3 else ""
        for i, cmd_line in enumerate(closure_commands):
            if cmd_line.startswith("MAKE DEF "):
                closure_commands[i] = " ".join(cmd_line.split(" ")[:4]) + " " + closure_symbol[2] + \
                    ("!" + rets_info if rets_info != "" else "")
                break
        return ["MAKE EXPR CLOSURE"] + closure_commands + ["CALL SET_DEF"], _ExprState.CALLABLE_ENDING

    @_set_loc_command_with_state
    def _parse_compare_expr(self, end_pos: int) -> Optional[tuple[list[str], _ExprState]]:
        """解析比较表达式（> < >= <=）。"""
        return self._parse_bin_math_op({
            "GT": "MAKE EXPR GT_OP",
            "LT": "MAKE EXPR LT_OP",
            "GE": "MAKE EXPR GE_OP",
            "LE": "MAKE EXPR LE_OP"
        }, end_pos, self._parse_shift)

    @_set_loc_command_with_state
    @count_nesting(MAX_NESTING_DEPTH)
    def _parse_curly_bracket_expr(self, current_state: _ExprState) -> Optional[tuple[list[str], _ExprState]]:
        """解析花括号表达式（对象更新）。

        每层花括号都是一层嵌套：按层计数，超限时报出带源位置的编译错误
        （见frontend.utils.count_nesting与开发疑问记录212二.6）；上限取
        MAX_NESTING_DEPTH=1000（213轮由2000降到1000，见开发疑问记录213二.1）。
        """
        if not self._match_type("L_CURLY_BRACKET"):
            self._raise_unexpected_token()
            return None
        is_update: bool = _is_substate(_ExprState.UPDATE_STARTING, current_state)
        if is_update:
            update_result = self._parse_update()
            if update_result is None:
                return None
            return update_result, _ExprState.CALLABLE_ENDING
        # 0.2：字典/集合字面量（versions_dev_plan_zh.md"语法"）。空字面量与
        # dict/set形态的判读在后端按期望类型消解（见BraceRef与statement.
        # infer_brace_literal_type）
        return self._parse_brace_literal()

    def _bracket_starts_short_lambda(self) -> bool:
        """前瞻：操作数起点的`(`配平后是否紧跟`->`（短lambda判别，0.2）。

        只数圆括号：方括号/花括号/泛型尖括号不影响圆括号配平，嵌套的元组
        类型与内层短lambda各有自己的括号计数。操作数位置的`(...)`后跟`->`
        只有短lambda一种解释（函数类型引用不在操作数位置出现，见grammar_zh.md
        附录B22与开发疑问记录81），判据无歧义；括号倒挂/找不到配平（EOF）按
        非短lambda处理，交给既有括号表达式解析给出报错。
        """
        pos: int = self._current
        # 初始为0：当前位置的`(`本身由循环的第一个记号计入（起始就是1）。
        # 写成1会把它双重计数，配平深度永远多1、判别器恒为假（短lambda于是
        # 全部漏检，实测277轮探针A的报错正是这一漏检的下游症状）。
        depth: int = 0
        while pos < self._tokens_num:
            token_type = self._tokens[pos].type
            # 记号列表保留空白/注释（由_next跳过，见_filter_tokens的调用方）：
            # 裸扫self._tokens会把`)`与`->`之间的空白当成"下一个记号"，判别
            # 恒为假（实测探针A：`)->(`中间恰好一个空白记号）。逐个跳过它们。
            if "_BLANK" in token_type or "_COMMENT" in token_type:
                pos += 1
                continue
            if "L_BRACKET" in token_type:
                depth += 1
            elif "R_BRACKET" in token_type:
                depth -= 1
                if depth == 0:
                    check_pos: int = pos + 1
                    while check_pos < self._tokens_num and (
                            "_BLANK" in self._tokens[check_pos].type
                            or "_COMMENT" in self._tokens[check_pos].type):
                        check_pos += 1
                    return check_pos < self._tokens_num and "ARROW" in self._tokens[check_pos].type
            pos += 1
        return False

    @_set_loc_command_with_state
    @count_nesting(MAX_NESTING_DEPTH)
    def _parse_short_lambda(self) -> Optional[tuple[list[str], _ExprState]]:
        """解析短lambda表达式（`(类型 名, ...) -> (表达式, ...)`，0.2，见开发疑问
        记录81/82）。

        语法糖：展开为匿名sq闭包（与`auto 名 = sq(...) -> (...) {...};`同一
        匿名DEF机制），返回类型一律auto——体内按源码顺序为每个返回表达式生成
        一条对槽位的赋值语句，类型由首次赋值推断、函数完成时回填签名（见
        SqDef.finish的回填与AssignStmt.finish的auto槽推断）。命令流与闭包
        声明语句同构（见_parse_closure_stmt与.vlacmd实录）：Closure先入栈、
        匿名DEF紧随（打开函数作用域与SQ执行态）、体块、逐条赋值、DEF完成、
        SET_DEF挂接。

        - 至少一个参数：零参`()`与零参函数类型同形，按81.txt的设计取舍拒绝，
          提示写显式闭包；参数表不允许尾随逗号（与函数形参同一口径）。
        - 参数类型复用**声明位置**的类型文本扫描器（GlobalParser._parse_type：
        含导入别名限定、成员名改写与类型切片复核）——表达式解析器自己的
        _parse_type返回TYPE_REF命令而非类型文本，不能直接进DEF载荷。
        - 返回表达式是完整表达式（与花括号字面量项同口径；三目内的冒号由
          _parse_expr_ends_with的QUESTION计数保护），尾随逗号与调用实参表
          同一口径；空列表拒绝。
        - 槽位名`$1..$n`：`$`不属于用户标识符字符集（词法层在cpart外拒绝，
          见lexer与开发疑问记录222二.5），永不与用户形参冲突。
        """
        if not self._match_type("L_BRACKET"):
            self._raise_unexpected_token()
            return None
        self._next()
        # 参数表：`类型 名`对，至少一项，逗号分隔，不允许尾随逗号
        arg_items: list[str] = []
        expect_comma: bool = False
        while True:
            if self._current >= self._tokens_num:
                self._raise_unexpected_token(expected="')'")
                return None
            if self._match_type("R_BRACKET"):
                break
            if expect_comma:
                if not self._match_type("COMMA"):
                    self._raise_unexpected_token("Expected comma. ", expected="',' or ')'")
                    return None
                self._next()
                if self._match_type("R_BRACKET"):
                    self._raise("A short lambda parameter list can not end with a comma.")
                    return None
            # 参数类型：走声明位置的类型文本扫描（见方法docstring）
            type_text: Optional[str] = GlobalParser._parse_type(self)
            if type_text is None:
                return None
            if not self._match_type("IDENTIFIER"):
                self._raise("A short lambda parameter must be a `type name` pair: "
                            "expected a parameter name after the type.")
                return None
            arg_items.append(f"{type_text}%{self._get_current().text}")
            self._next()
            expect_comma = True
        if len(arg_items) == 0:
            self._raise("A short lambda requires at least one parameter: write "
                        "`auto name = sq() -> (...) {...};` for a zero-parameter closure.")
            return None
        self._next()
        if not self._match_type("ARROW"):
            self._raise_unexpected_token()
            return None
        self._next()
        if not self._match_type("L_BRACKET"):
            self._raise("Short lambda return values must be parenthesized: "
                        "write `-> (expr1, expr2)`.")
            return None
        self._next()
        # 返回表达式列表：至少一项；尾随逗号与调用实参表同一口径
        ret_exprs: list[list[str]] = []
        ret_starts: list[tuple[int, int, int, int]] = []
        while True:
            if self._current >= self._tokens_num:
                self._raise_unexpected_token(expected="')'")
                return None
            if self._match_type("R_BRACKET"):
                self._next()
                break
            expr_start: int = self._current
            expr_result = self._parse_expr_ends_with(["COMMA", "R_BRACKET"], self._parse_expr)
            if expr_result is None:
                return None
            if len(expr_result) == 0:
                self._raise("Missing expression in the short lambda return list.")
                return None
            ret_exprs.append(expr_result)
            ret_starts.append(self._tokens[expr_start].src_info.location_tuple)
            if self._match_type("COMMA"):
                self._next()
                if self._match_type("R_BRACKET"):
                    self._next()
                    break
                continue
            if self._match_type("R_BRACKET"):
                self._next()
                break
            self._raise_unexpected_token()
            return None
        if len(ret_exprs) == 0:
            self._raise("A short lambda return list can not be empty: write `-> (expr)`.")
            return None
        slots: list[str] = [f"${index + 1}" for index in range(len(ret_exprs))]
        ret_payload: str = "%".join(f"auto%{slot}" for slot in slots)
        command: list[str] = [
            "MAKE EXPR CLOSURE",
            f"MAKE DEF SQ !ANONYMOUS {'%'.join(arg_items)}!{ret_payload}",
            "MAKE STMT BLOCK",
        ]
        for slot, expr_commands, expr_loc in zip(slots, ret_exprs, ret_starts):
            # 赋值语句指向其返回表达式的起点：槽位是编译器生成的名字，
            # 报错（如auto槽推断失败）应指到用户书写的表达式
            command.append(f"SET_INFO {expr_loc[0]} {expr_loc[1]} {expr_loc[2]} {expr_loc[3]}")
            command.append("MAKE STMT ASSIGN")
            command += expr_commands
            command += ["CALL SET_VAR_VALUE", f"CALL ADD_VAR_NAME {slot}",
                        "CALL FINISH", "CALL ADD_STMT"]
        command += ["CALL FINISH", "CALL ADD_STMT", "CALL FINISH", "CALL SET_DEF"]
        return command, _ExprState.CALLABLE_ENDING

    @_set_loc_command_with_state
    def _parse_brace_literal(self) -> Optional[tuple[list[str], _ExprState]]:
        """解析字典/集合字面量（`{键: 值, ...}`与`{元素, ...}`，0.2）。

        项的形态在解析层判别：项表达式之后停在冒号上是字典对（再解析值表达式
        到逗号/右花括号），停在逗号/右花括号上是集合元素。三目条件内的冒号由
        _parse_expr_ends_with的QUESTION计数保护，不会截断项；键与值都允许是
        任意表达式（含三目、括号内逗号等）。同一字面量内两种形态混用报定向
        错误（`{k: v, x}`与`{x, k: v}`），不给"猜测其中一种"的假成功。
        尾随逗号与数组字面量同一口径（`{1, 2,}`合法，见开发疑问记录68二.7/B10）；
        空项（`{,}`、`{k:}`、`{:v}`）按"缺少表达式"报出。
        """
        if not self._match_type("L_CURLY_BRACKET"):
            self._raise_unexpected_token()
            return None
        self._next()
        if self._match_type("R_CURLY_BRACKET"):
            self._next()
            return ["MAKE EXPR BRACE_REF", "CALL FINISH"], _ExprState.CALLABLE_ENDING
        command: list[str] = ["MAKE EXPR BRACE_REF"]
        is_dict: Optional[bool] = None
        while self._current < self._tokens_num:
            key_result = self._parse_expr_ends_with(
                ["COLON", "COMMA", "R_CURLY_BRACKET"], self._parse_expr)
            if key_result is None:
                return None
            if len(key_result) == 0:
                self._raise("Missing expression in a brace literal item.")
                return None
            command += key_result
            if self._match_type("COLON"):
                if is_dict is False:
                    self._raise("Mixed brace literal items: a set literal takes bare items "
                                "without `key:` prefixes.")
                    return None
                is_dict = True
                self._next()
                value_result = self._parse_expr_ends_with(
                    ["COMMA", "R_CURLY_BRACKET"], self._parse_expr)
                if value_result is None:
                    return None
                if len(value_result) == 0:
                    self._raise("Missing expression in a brace literal item.")
                    return None
                command += value_result + ["CALL BRACE_ADD_PAIR"]
            else:
                if is_dict is True:
                    self._raise("Mixed brace literal items: a dict literal takes `key: value` pairs.")
                    return None
                is_dict = False
                command += ["CALL BRACE_ADD_ITEM"]
            if self._match_type("COMMA"):
                self._next()
                if self._match_type("R_CURLY_BRACKET"):
                    self._next()
                    break
                continue
            if self._match_type("R_CURLY_BRACKET"):
                self._next()
                break
            self._raise_unexpected_token()
            return None
        command.append("CALL FINISH")
        return command, _ExprState.CALLABLE_ENDING

    @_set_loc_command
    def _parse_expr(self, end_pos: int) -> Optional[list[str]]:
        """解析表达式（顶层入口，分发到切片解析）。"""
        result = self._parse_update_arrow(end_pos)
        return result

    @_set_loc_command_with_state
    def _parse_equal_expr(self, end_pos: int) -> Optional[tuple[list[str], _ExprState]]:
        """解析相等性比较表达式（== !=）。"""
        return self._parse_bin_math_op({
            "EQ": "MAKE EXPR EQ_OP",
            "NE": "MAKE EXPR NE_OP"
        }, end_pos, self._parse_compare_expr)

    @_set_loc_command
    def _parse_expr_ends_with(
            self, end_token_types: list[str], parser: Callable[[int], Optional[list[str]]],
            end_pos: Optional[int] = None
    ) -> Optional[list[str]]:
        """解析以指定类型记号结尾的表达式。"""
        bracket_count: int = 0
        square_bracket_count: int = 0
        curly_bracket_count: int = 0
        question_mark_count: int = 0
        # 首个记号必须在此单独计数：循环体先_next再检查括号，因而看不到起始记号，
        # 若表达式以括号开头（如`(cond ? a : b) + x`、`[a ? b : c][0]`），
        # 括号内的`?`会被当作顶层`?`而在此提前结束扫描，括号之后的部分被静默丢弃
        # （语句中余下的记号不再产生任何命令，见开发疑问记录193）。
        if self._match_type("L_BRACKET"):
            bracket_count += 1
        elif self._match_type("L_SQUARE_BRACKET"):
            square_bracket_count += 1
        elif self._match_type("L_CURLY_BRACKET"):
            curly_bracket_count += 1
        # 刚消费掉一个与本层左括号配对的右括号：该记号是本层内容的一部分，不能
        # 再被下面的循环条件当成终结符。外层左括号由调用者先行消费（数组字面量的
        # `[`、对象更新体的`{`、索引项的`[`），并未计入此处的计数，故`t[0] + 1`里的
        # `]`曾按"计数回到1"被判成外层右界，元素被截成`t[0]`、其后的`+ 1`另成一个
        # 元素（见开发疑问记录204五）
        matched_closer: bool = False
        start_pos: int = self._current
        while self._current < self._tokens_num and (
            matched_closer or not self._match_types(end_token_types) or bracket_count > 0 or
            square_bracket_count > 0 or curly_bracket_count > 0 or question_mark_count > 0
        ):
            matched_closer = False
            self._next()
            if end_pos is not None and self._current >= end_pos:
                break
            if self._match_type("L_BRACKET"):
                bracket_count += 1
            elif self._match_type("R_BRACKET"):
                if bracket_count == 0:
                    break
                bracket_count -= 1
                matched_closer = True
            elif self._match_type("L_SQUARE_BRACKET"):
                square_bracket_count += 1
            elif self._match_type("R_SQUARE_BRACKET"):
                if square_bracket_count == 0:
                    break
                square_bracket_count -= 1
                matched_closer = True
            elif self._match_type("L_CURLY_BRACKET"):
                curly_bracket_count += 1
            elif self._match_type("R_CURLY_BRACKET"):
                if curly_bracket_count == 0:
                    break
                curly_bracket_count -= 1
                matched_closer = True
            if bracket_count == 0 and square_bracket_count == 0 and curly_bracket_count == 0:
                if self._match_type("QUESTION_MARK"):
                    question_mark_count += 1
                elif self._match_type("COLON"):
                    question_mark_count -= 1
        end_pos: int = self._current
        self._back_to(start_pos)
        return parser(end_pos)

    @_set_loc_command_with_state
    def _parse_expr_splits_with(self, splitters: list[str], end_token_types: list[str], expr_end_command: list[str],
                                parser: Callable[[int], Optional[list[str]]],
                                allow_trailing_comma: bool = False) -> Optional[tuple[list[str], int]]:
        """解析以分隔符分割的表达式列表。

        allow_trailing_comma：消费掉分隔符（逗号）后若立刻落在结束记号上，
        一并接受。仅用于数组字面量（`[1, 2,]`，见开发疑问记录68二.7/B10）；
        索引列表与对象更新项保持原行为。空列表`[,]`与连续逗号`[1,,2]`不受
        影响：本分支只在**已解析出元素**后、刚跳过逗号时生效，而空的末段在
        这里被当作"尾随逗号"而不是"缺少元素"。
        """
        command: list[str] = []
        expr_count: int = 0
        while self._current < self._tokens_num:
            sub_command = self._parse_expr_ends_with(splitters + end_token_types, parser)
            expr_count += 1
            if sub_command is None:
                return None
            if len(sub_command) > 0:
                command += sub_command + expr_end_command
            else:
                return command, expr_count
            if self._match_types(end_token_types):
                self._next()
                return command, expr_count
            self._next()
            if allow_trailing_comma and self._match_types(end_token_types):
                # 数组字面量的尾随逗号：逗号之后直接就是结束记号
                self._next()
                return command, expr_count
        # self._raise("Unexpected end of expression")
        return command, expr_count

    @_set_loc_command_with_state
    def _parse_float(self) -> Optional[tuple[list[str], _ExprState]]:
        """解析浮点数字面量。"""
        result = [f"MAKE EXPR FLOAT_LITERAL {self._get_current().text}"]
        self._next()
        return result, _ExprState.EXPR_ENDING

    @_set_loc_command
    def _parse_generic_expr(self) -> Optional[list[str]]:
        """解析泛型参数表达式（::<T>）。"""
        if not self._match_type("GENERIC_START"):
            self._raise_unexpected_token()
            return None
        self._next()
        if self._match_types(["GT", "RSHIFT"]):
            # 空的类型实参列表（如`f::<>(...)`）：此处即可判定，不必交给_parse_type
            # ——原先它会按类型解析`>`并报出"Unexpected token: >"，与真实原因无关。
            # 文本与后端GenericCall.finish的校验一致（见开发疑问记录203一.10）
            self._raise("Type arguments should not be empty")
            return None
        result = self._parse_type_list(["CALL ADD_TYPE_ARG"])
        if result is None:
            return None
        if result[1] < 0:
            self._raise("Unbalanced angle brackets")
            return None
        return result[0]

    @_set_loc_command_with_state
    def _parse_int(self) -> Optional[tuple[list[str], _ExprState]]:
        """解析整数字面量。

        不带后缀的字面量（词法类型INT32）在词法层没有类型信息，后端会按INT32
        解释，值超出int32范围时按int32回绕：如(4294967295).toString()得到"-1"、
        (4294967296).toString()得到"0"（变量形式因有目标类型而正确，见开发疑问
        记录203二.6）。此处按"能容纳则提升"补上显式后缀（int32 -> int64 ->
        uint64，与手册的后缀写法一致），值在int32范围内时不做任何改动；
        超出uint64范围时给出明确报错，而不是静默回绕。
        """
        value_text: str = self._get_current().text
        lexing_type: str = self._get_current().type[0]
        if lexing_type == "INT32":
            value: Optional[int] = _parse_int_literal_value(value_text)
            if value is None:
                # 该进制里含非法数字（`08`、`0x`、`0o8`…）：按普通编译错误报出，
                # 而不是抛Python的ValueError回溯（见开发疑问记录223五H2）
                self._raise(f"Invalid integer literal: {value_text}")
                return None
            if value > _INT32_MAX:
                if value <= _INT64_MAX:
                    value_text, lexing_type = value_text + "i64", "INT_N"
                elif value <= _UINT64_MAX:
                    value_text, lexing_type = value_text + "u64", "UINT_N"
                else:
                    self._raise(f"Integer literal out of range: {value_text}")
                    return None
        result = [f"MAKE EXPR INTEGER_LITERAL {value_text} {lexing_type}"]
        self._next()
        return result, _ExprState.EXPR_ENDING

    @_set_loc_command_with_state
    def _parse_mul_div_mod(self, end_pos: int) -> Optional[tuple[list[str], _ExprState]]:
        """解析乘除模表达式（* / % @）。"""
        return self._parse_bin_math_op(
            {"MUL": "MAKE EXPR MUL_OP", "DIV": "MAKE EXPR DIV_OP", "MOD": "MAKE EXPR MOD_OP", "MATMUL": "MAKE EXPR MATMUL_OP"},
            end_pos, self._parse_pow
        )

    @_set_loc_command_with_state
    def _parse_operand(self) -> Optional[tuple[list[str], _ExprState]]:
        """解析操作数（字面量、标识符、括号表达式等）。"""
        if self._match_type("_EOF"):
            self._raise("Unexpected end of expression")
            return None
        is_identifier_chain: bool = False
        if self._match_type("L_BRACKET"):
            if self._bracket_starts_short_lambda():
                # 短lambda（0.2，`(T x) -> (expr)`）：判别器只认"配平`)`后跟
                # `->`"的形态，其余`(开头的操作数照旧走括号表达式/类型转换
                result = self._parse_short_lambda()
            else:
                result = self._parse_bracket_expr(_ExprState.EXPR_STARTING)
        elif self._match_type("L_SQUARE_BRACKET"):
            result = self._parse_square_bracket_expr(_ExprState.EXPR_STARTING)
        elif self._match_type("L_CURLY_BRACKET"):
            result = self._parse_curly_bracket_expr(_ExprState.EXPR_STARTING)
        elif self._match_types(["IDENTIFIER", "THIS"]):
            result = self._parse_attr_expr()
            is_identifier_chain = True
        elif self._match_types(["INT32", "UINT32", "INT_N", "UINT_N", "SIZE_T"]):
            result = self._parse_int()
        elif self._match_types(["FLOAT", "DOUBLE"]):
            result = self._parse_float()
        elif self._match_types(["STRING", "LONG_STRING", "RAW_STRING"]):
            result = self._parse_string()
        elif self._match_types(["TRUE", "FALSE"]):
            result = self._parse_bool()
        elif self._match_types(["SQ", "FN"]):
            result = self._parse_closure_expr()
        else:
            self._raise_unexpected_token()
            return None
        if result is None:
            return None
        if not is_identifier_chain:
            # 非标识符链的操作数（如字符串字面量）同样支持
            # 属性访问/调用/索引等后缀操作（如"abc".count("a")）
            result = self.__parse_postfix_chain(result)
        return result

    def __parse_postfix_chain(self, operand: tuple[list[str], _ExprState]) -> tuple[list[str], _ExprState]:
        """解析操作数的后缀链（.属性、调用、索引）。"""
        result: tuple[list[str], _ExprState] = operand
        while True:
            if self._match_type("DOT"):
                self._next()
                if not self._match_type("IDENTIFIER"):
                    self._raise_unexpected_token()
                    return result
                attr: str = self._get_current().text
                self._next()
                result = (["MAKE EXPR ATTR_OP"] + result[0] +
                          ["CALL SET_CALLER", "CALL SET_ATTR " + attr], _ExprState.CALLABLE_ENDING)
            elif self._match_type("L_BRACKET") and \
                    _is_substate(_ExprState.CALLABLE_ENDING, result[1]):
                arg_list_result = self._parse_arg_list()
                if arg_list_result is None:
                    return result
                result = (["MAKE EXPR CALL_OP"] + arg_list_result + result[0] + ["CALL SET_FUNC"],
                          _ExprState.CALLABLE_ENDING)
            elif self._match_type("L_SQUARE_BRACKET") and \
                    _is_substate(_ExprState.INDEXABLE_ENDING, result[1]):
                index_result = self._parse_square_bracket_expr(result[1])
                if index_result is None:
                    return result
                result = (["MAKE EXPR ITEM_OP"] + index_result[0] + result[0] + ["CALL SET_EXPR_LEFT"],
                          _ExprState.CALLABLE_ENDING)
            else:
                return result

    @_set_loc_command_with_state
    def _parse_or(self, end_pos: int) -> Optional[tuple[list[str], _ExprState]]:
        """解析逻辑或表达式。"""
        return self._parse_bin_math_op({"OR": "MAKE EXPR OR_OP"}, end_pos, self._parse_and)

    def _parse_or_no_state(self, end_pos: int) -> Optional[list[str]]:
        """解析逻辑或表达式（无状态版本，用于条件表达式内部）。"""
        result = self._parse_or(end_pos)
        if result is None:
            return None
        return result[0]

    @_set_loc_command_with_state
    def _parse_pow(self, end_pos: int) -> Optional[tuple[list[str], _ExprState]]:
        """解析幂运算表达式（**，右结合）。"""
        return self._parse_bin_math_op({"POW": "MAKE EXPR POW_OP"}, end_pos, self._parse_unary_op, False)

    @_set_loc_command_with_state
    def _parse_question_expr(self, end_pos: int) -> Optional[tuple[list[str], _ExprState]]:
        """解析条件表达式（三元运算符 ? :）。"""
        cond_commands = self._parse_expr_ends_with(["QUESTION"], self._parse_or_no_state, end_pos)
        if cond_commands is None:
            return None
        if not self._match_type("QUESTION"):
            return cond_commands, _ExprState.EXPR_ENDING
        self._next()
        then_commands = self._parse_expr_ends_with(["COLON"], self._parse_question_expr_no_state)
        if then_commands is None:
            return None
        self._next()
        else_commands = self._parse_expr_ends_with([], self._parse_question_expr_no_state, end_pos)
        if else_commands is None:
            return None
        return ["MAKE EXPR COND_OP"] + cond_commands + ["CALL SET_EXPR_COND"] + then_commands + ["CALL SET_EXPR_THEN"] + \
            else_commands + ["CALL SET_EXPR_ELSE"], _ExprState.EXPR_ENDING

    def _parse_question_expr_no_state(self, end_pos: int) -> Optional[list[str]]:
        """解析条件表达式（无状态版本，用于嵌套调用）。"""
        result = self._parse_question_expr(end_pos)
        if result is None:
            return None
        return result[0]

    @_set_loc_command_with_state
    def _parse_shift(self, end_pos: int) -> Optional[tuple[list[str], _ExprState]]:
        """解析移位表达式（<< >>）。"""
        return self._parse_bin_math_op(
            {"LSHIFT": "MAKE EXPR LSHIFT_OP", "RSHIFT": "MAKE EXPR RSHIFT_OP"},
            end_pos, self._parse_add_sub
        )

    @_set_loc_command_with_state
    def _parse_slice(self, end_pos: int) -> Optional[tuple[list[str], _ExprState]]:
        """解析切片表达式或顶层表达式（包含三元运算符）。"""
        question_count: int = 0
        slice_count: int = 0
        bracket_count: int = 0
        square_bracket_count: int = 0
        curly_bracket_count: int = 0
        start_token_begin: Optional[int] = self._current if not self._match_type("COLON") else None
        stop_token_begin: Optional[int] = None
        step_token_begin: Optional[int] = None
        steps: int = 0
        while self._current < end_pos:
            if self._match_type("QUESTION") and bracket_count == 0 and square_bracket_count == 0 and curly_bracket_count == 0:
                question_count += 1
            elif self._match_type("COLON") and bracket_count == 0 and square_bracket_count == 0 and curly_bracket_count == 0:
                if question_count > 0:
                    question_count -= 1
                else:
                    slice_count += 1
                    if slice_count == 1:
                        stop_token_begin = self._current
                    elif slice_count == 2:
                        step_token_begin = self._current
                    elif slice_count > 2:
                        self._raise_unexpected_token()
                        return None
            elif self._match_type("L_BRACKET"):
                bracket_count += 1
            elif self._match_type("R_BRACKET"):
                bracket_count -= 1
            elif self._match_type("L_SQUARE_BRACKET"):
                square_bracket_count += 1
            elif self._match_type("R_SQUARE_BRACKET"):
                square_bracket_count -= 1
            elif self._match_type("L_CURLY_BRACKET"):
                curly_bracket_count += 1
            elif self._match_type("R_CURLY_BRACKET"):
                curly_bracket_count -= 1
            self._next()
            steps += 1
        is_slice = slice_count > 0
        command: list[str] = ["MAKE EXPR SLICE_REF"] if is_slice else []
        self._back(steps)
        if start_token_begin is not None:
            if stop_token_begin is not None:
                start_expr_end_pos: int = stop_token_begin - 1
            elif step_token_begin is not None:
                start_expr_end_pos: int = step_token_begin - 2
            else:
                start_expr_end_pos: int = end_pos
            start_result = self._parse_question_expr(start_expr_end_pos)
            if start_result is None:
                return None
            command += start_result[0]
            if not is_slice:
                return command, start_result[1]
            else:
                command.append("CALL SET_START")
        self._next()
        # 上界省略而写了步长（如s[a::c]）：方括号内的SCOPE在加载记号时已被拆成
        # 两个相邻的COLON（见global_parser._expand_scope_tokens），越过第一个
        # 冒号即落在第二个冒号上，此处不再解析上界——不发SET_END，上界按"没写"
        # 处理（hasEnd=0，见开发疑问记录206一.5(b)与205）
        if stop_token_begin is not None and self._current != step_token_begin:
            if step_token_begin is not None:
                stop_expr_end_pos: int = step_token_begin - 1
            else:
                stop_expr_end_pos: int = end_pos
            if self._current >= end_pos:
                return command, _ExprState.CALLABLE_ENDING
            stop_result = self._parse_question_expr(stop_expr_end_pos)
            if stop_result is None:
                return None
            command += stop_result[0] + ["CALL SET_END"]
            if slice_count < 2:
                return command, _ExprState.CALLABLE_ENDING
        self._next()
        # 步长也省略时（s[a::]、s[a:b:]、s[::]）此处已落在end_pos上：不发
        # SET_STEP，步长取默认值1（见开发疑问记录206一.5(b)）
        if self._current >= end_pos:
            return command, _ExprState.CALLABLE_ENDING
        step_result = self._parse_question_expr(end_pos)
        if step_result is None:
            return None
        command += step_result[0] + ["CALL SET_STEP"]
        return command, _ExprState.CALLABLE_ENDING

    @_set_loc_command_with_state
    @count_nesting(MAX_NESTING_DEPTH)
    def _parse_square_bracket_expr(self, expr_state: _ExprState) -> Optional[tuple[list[str], _ExprState]]:
        """解析方括号表达式（数组、索引）。

        每层方括号都是一层嵌套：按层计数，超限时报出带源位置的编译错误
        （见frontend.utils.count_nesting与开发疑问记录212二.6）；上限取
        MAX_NESTING_DEPTH=1000（213轮由2000降到1000，见开发疑问记录213二.1）。
        """
        if not self._match_type("L_SQUARE_BRACKET"):
            self._raise_unexpected_token()
            return None
        self._next()
        is_index: bool = _is_substate(_ExprState.INDEXABLE_ENDING, expr_state)
        if self._match_type("R_SQUARE_BRACKET"):
            self._next()
            if is_index:
                return [], _ExprState.CALLABLE_ENDING
            return ["MAKE EXPR ARRAY_REF", "CALL FINISH"], _ExprState.CALLABLE_ENDING
        command: list[str] = ["MAKE EXPR ARRAY_REF"] if not is_index else []
        if is_index:
            result = self._parse_expr_splits_with(["COMMA"], ["R_SQUARE_BRACKET"], ["CALL ADD_ARG"], self._parse_expr)
        else:
            # 数组字面量允许尾随逗号（`[1, 2,]`）；索引列表`a[i,]`不允许（见
            # 开发疑问记录68二.7/B10）
            result = self._parse_expr_splits_with(["COMMA"], ["R_SQUARE_BRACKET"], ["CALL ADD_VALUE"],
                                                  self._parse_expr, allow_trailing_comma=True)
        if result is None:
            return None
        command += result[0]
        if not is_index:
            command.append("CALL FINISH")
        return command, _ExprState.CALLABLE_ENDING

    @staticmethod
    def _escape_raw_content(content: str) -> str:
        r"""把原始字符串（r前缀）的原文编码为命令载荷。

        r前缀不做转义（手册291~294行：r"Hello, world!\n"的值等于
        "Hello, world!\\n"），但后端仍会对载荷做一趟转义扫描，故须先把原文
        编码成"扫描后还原为原文"的载荷：反斜杠加倍、换行与空格写成\n与\s
        （与普通字符串一致）。原先只加倍了反斜杠，原始字符串里的空格会被
        命令的分词吃掉（见开发疑问记录204五）。
        """
        return content.replace("\\", "\\\\").replace("\n", "\\n").replace(" ", "\\s")

    @staticmethod
    def _escape_content(content: str) -> str:
        r"""把普通字符串（含三引号长字符串）的原文编码为命令载荷。

        载荷约定（与后端compiler_vm.__decode_string_payload的单趟解码、
        表达式层StringLiteral._unescape的转义表一致，见开发疑问记录204五）：
        * 真实空格写成`\s`（命令按空格分词且执行时会strip，原样写会丢空格）；
        * 真实换行写成`\n`（与转义表的`\n`写法相同，由_unescape还原为换行）；
        * `\\`（源文的转义反斜杠，值为一个反斜杠）整对原样写出；
        * 其余字符（含源文里已识别的转义序列，如`\n`、`\t`、`\"`）原样写出，
          由_unescape按转义表还原。

        关键点：源文里反斜杠紧跟`s`、空格或换行时，须先把这个反斜杠加倍成
        `\\`再写出。否则它与后面那个字符凑出的`\s`/`\n`会与"编码出来的空格/
        换行"撞车：`"\\s"`（值 反斜杠+s）与`"\s"`（值 空格）的载荷都成了
        `\s`，而后者必被解码成空格。加倍后这两个反斜杠自成一对，后端扫描时
        整对跳过，后面的s不再与它配对（见开发疑问记录204五）。
        """
        result: list[str] = []
        index: int = 0
        length: int = len(content)
        while index < length:
            char: str = content[index]
            if char == "\\":
                next_char: str = content[index + 1] if index + 1 < length else ""
                if next_char == "\\":
                    result.append("\\\\")
                    index += 2
                    continue
                if next_char == "s" or next_char == " " or next_char == "\n":
                    result.append("\\\\")
                    index += 1
                    continue
                result.append("\\")
                index += 1
                continue
            if char == "\n":
                result.append("\\n")
            elif char == " ":
                result.append("\\s")
            else:
                result.append(char)
            index += 1
        return "".join(result)

    @_set_loc_command_with_state
    def _parse_string(self) -> Optional[tuple[list[str], _ExprState]]:
        """解析字符串字面量（支持连续字符串拼接）。"""
        string_buffer: list[str] = []
        while self._match_types(["STRING", "LONG_STRING", "RAW_STRING"]):
            if self._match_type("LONG_STRING"):
                skip_length: int = 3
            elif self._match_type("RAW_STRING"):
                # r 前缀原始字符串：内容不做任何转义处理，只做载荷编码
                skip_length: int = 2
                string_buffer.append(self._escape_raw_content(self._get_current().text[skip_length:-1]))
                self._next()
                continue
            else:
                skip_length: int = 1
            # 统一按_escape_content编码：空格/换行转义为\s与\n（命令按空白分割且
            # 执行时会strip，否则首尾空格会丢失），并消掉"反斜杠+s"与空格的歧义
            string_buffer.append(self._escape_content(self._get_current().text[skip_length:-skip_length]))
            self._next()
        return ["MAKE EXPR STRING_LITERAL " + "".join(string_buffer)], _ExprState.INDEXABLE_ENDING

    def __type_brackets_then_dot_follow(self) -> int:
        """当前位置起的空下标串（`[]`的个数）后是否紧跟`.`（见_parse_attr_expr）。

        返回空下标对的个数（`[ ]`为1、`[ ][ ]`为2……）；不是"空下标串后紧跟点号"
        的形状时返回0。与_peek_after_dot_is_identifier同一手法：向后跳过空白与注释
        记号。返回0时该分支不生效，`[`仍走原先的下标解析。
        """
        pos: int = self._current
        count: int = 0
        while pos < self._tokens_num:
            if self._tokens[pos].type[0] in ("_COMMENT", "_BLANK"):
                pos += 1
                continue
            if "L_SQUARE_BRACKET" not in self._tokens[pos].type:
                break
            pos += 1
            while pos < self._tokens_num and self._tokens[pos].type[0] in ("_COMMENT", "_BLANK"):
                pos += 1
            if pos >= self._tokens_num or "R_SQUARE_BRACKET" not in self._tokens[pos].type:
                return 0
            pos += 1
            count += 1
        if count == 0:
            return 0
        while pos < self._tokens_num and self._tokens[pos].type[0] in ("_COMMENT", "_BLANK"):
            pos += 1
        if pos < self._tokens_num and "DOT" in self._tokens[pos].type:
            return count
        return 0

    def _peek_after_dot_is_identifier(self) -> bool:
        """判断当前位置的点号之后是否紧跟一个标识符（见_parse_type的限定名分支）。

        与`_starts_func_literal`同一手法（global_parser）：向后跳过空白与注释记号，
        看第一个有效记号是否为标识符。不是时限定名分支不消费这个点号，把点号留给
        上层按"非法记号"报错——报错文本与改动前一致。
        """
        pos: int = self._current + 1
        while pos < self._tokens_num:
            if self._tokens[pos].type[0] not in ("_COMMENT", "_BLANK"):
                return "IDENTIFIER" in self._tokens[pos].type
            pos += 1
        return False

    def _import_qualified_type_name(self, name: str) -> Optional[str]:
        """类型名按导入映射改写为其限定名；不是导入的限定名时返回None。

        与global_parser._import_qualified_type_name同规则：点号限定名按最长前缀
        匹配导入映射（`array.Array`→`viola.util.array.Array`）。只处理限定名——
        单个标识符的改写需要符号类型表（用于区分导入的类/类型别名与函数名），
        本解析器没有那张表（global_parser才有）；非限定名由后端按符号表直接解析
        （显式导入的类以裸名登记，别名导入的裸名在声明位置也不可用），行为一致。
        表达式位置解析类型名时调用（见_parse_type；原先只有声明位置调用，见开发
        疑问记录238五）。
        """
        if "." not in name:
            return None
        parts: list[str] = name.split(".")
        for i in range(len(parts), 1, -1):
            prefix: str = ".".join(parts[:i])
            if prefix in self._imports:
                return self._imports[prefix] + name[len(prefix):]
        return None

    @_set_loc_command
    @count_nesting(MAX_NESTING_DEPTH)
    def _parse_type(self) -> Optional[list[str]]:
        """解析类型表达式（类型引用、泛型、函数类型等）。

        `::<T>`分支在匹配后先跳过GENERIC_START记号：原先缺少这一步，递归调用
        _parse_type_list时当前记号仍是`::<`，内层_parse_type因此直接报
        "Unexpected token: :<"，泛型函数的类型实参于是不能写成泛型类型
        （如`idOf::<Box::<int>>(b)`，见开发疑问记录202二.6(b)）。泛型类的构造
        调用`Box::<Box::<int>>(...)`此前正常只是因为声明位置由global_parser的
        类型解析器处理，与表达式位置无关。

        嵌套泛型被`>>`一次闭合两层时，超出本类型自身一层的闭合数记入
        _type_extra_closures，供_parse_type_list递减自己的层级（见其注释）。

        表达式位置的类型语法（类型转换`(as T)value`与泛型实参`f::<T>(...)`）
        从本轮（215）起也要按层计数（见开发疑问记录215二.5）：本方法经_parse_type_list
        递归解析嵌套的元组/泛型类型，**每层嵌套恰好经过本方法一次**，故装饰
        count_nesting(MAX_NESTING_DEPTH)；数组后缀`[]`由本方法末尾的循环顺序
        消费、不进递归（同一层的多个后缀不会互相累计），故在那里按本层的
        额外层数自行与MAX_NESTING_DEPTH比较。超限时报出与count_nesting同一份
        文案（NESTING_TOO_DEEP_MESSAGE）并返回None——与"解析失败"的既有约定
        一致，解析中止、后端不会拿到残缺结果。
        """
        self._type_extra_closures = 0
        result: list[str] = []
        if self._match_type("IDENTIFIER"):
            # 点号限定的类型名（模块路径或模块别名，如`viola.lang.exception.Exception`）：
            # 手册允许多种位置书写限定名（"泛型"一节：声明与表达式两种位置均可；
            # "类型转换"一节同样），而表达式位置原先只接受单个标识符——类型实参
            # `f::<mod.Class>(...)`与转换`(as mod.Class)value`都在点号处报
            # `Unexpected token: .`（见开发疑问记录232五D1）。逐个消费`DOT IDENTIFIER`
            # 并拼成一个类型名（类型名进的是按空白分割的命令流，故各段之间不能有
            # 空格），与声明位置（global_parser._parse_type）同一形状。只看DOT之后
            # 紧跟标识符的情形，其余（如点号后是空白/其它记号）交给上层的既有报错。
            type_name_parts: list[str] = [self._get_current().text]
            self._next()
            while self._match_type("DOT") and self._peek_after_dot_is_identifier():
                self._next()
                type_name_parts.append(self._get_current().text)
                self._next()
            # 导入映射改写（与global_parser的_qualify_imported_type同一规则）：
            # `import viola.util.array as array;`后，表达式位置的类型实参
            # `maybe::<array.Array::<int32>>(...)`按别名原名查找会报
            # `Type array.Array not found`——别名此前只在**声明**位置被改写，
            # 表达式位置（类型实参与转换）的类型名按用户书写原样进命令流
            # （见开发疑问记录238五）。本方法经_parse_type_list递归解析嵌套类型，
            # 故`array.Array::<array.Array::<int32>>`里里外外两层都在此改写。
            type_name: str = ".".join(type_name_parts)
            imported_type_name: Optional[str] = self._import_qualified_type_name(type_name)
            if imported_type_name is not None:
                type_name = imported_type_name
            result.append("MAKE EXPR TYPE_REF " + type_name)
            if self._match_type("GENERIC_START"):
                self._next()
                if self._match_types(["GT", "RSHIFT"]):
                    # 类型位置上的空类型实参列表（如`Box::<> x;`）：与表达式位置
                    # 同样在此报出（见_parse_generic_expr）
                    self._raise("Type arguments should not be empty")
                    return None
                result = ["MAKE EXPR GENERIC_CALL"] + result + ["CALL SET_GENERIC_EXPR"]
                inner_result = self._parse_type_list(["CALL ADD_TYPE_ARG"])
                if inner_result is None:
                    return None
                result += inner_result[0] + ["CALL FINISH_GENERIC"]
                if inner_result[1] < 0:
                    self._type_extra_closures = -inner_result[1]
                    return result
        elif self._match_type("L_BRACKET"):
            result.append("MAKE EXPR TUPLE_TYPE_REF")
            self._next()
            if self._match_type("R_BRACKET"):
                # 空元组类型`()`（第266轮起，见开发疑问记录266二.3/二.5）：
                # 表达式位置的类型语法（转换`(as ()[])x`、泛型实参`id::<()>`、
                # 函数类型`() -> (int32)`）原先要求类型表至少一项，`()`在
                # `_parse_type_list`的首项处报`Unexpected token: )`；空元组
                # 直接越过闭合括号，命令流只发TUPLE_TYPE_REF + FINISH（后端
                # 按零成员元组构造，与声明位置同一口径）。
                self._next()
            else:
                inner_result = self._parse_type_list(["CALL ADD_TYPE"])
                if inner_result is None:
                    return None
                result += inner_result[0]
                if inner_result[1] < 0:
                    self._type_extra_closures = -inner_result[1]
                    return result
            result.append("CALL FINISH")
            if self._match_type("ARROW"):
                result = ["MAKE EXPR FUNCTION_TYPE_REF"] + result + ["CALL SET_ARG_TYPES"]
                self._next()
                if not self._match_type("L_BRACKET"):
                    self._raise_unexpected_token()
                    return None
                result.append("MAKE EXPR TUPLE_TYPE_REF")
                self._next()
                # 空的返回组`()`（`(as () -> ())x`，见开发疑问记录266二.2）：
                # 返回表没有元素，直接越过闭合括号
                if self._match_type("R_BRACKET"):
                    self._next()
                    inner_result = ([], 0)
                else:
                    inner_result = self._parse_type_list(["CALL ADD_TYPE"])
                    if inner_result is None:
                        return None
                    result += inner_result[0]
                # 命令名与后端注册的一致（见compiler_vm.py的SET_RETURN_TYPES）：
                # 原先写的是单数 SET_RETURN_TYPE，后端没有这个名字，于是**表达式位置**
                # 出现函数类型（如`(as (int)->(int))x`、泛型实参写函数类型）时以
                # KeyError: 'SET_RETURN_TYPE' 崩掉编译器（见开发疑问记录216）
                result += ["CALL FINISH", "CALL SET_RETURN_TYPES", "CALL FINISH"]
                if inner_result[1] < 0:
                    self._type_extra_closures = -inner_result[1]
                    return result
        else:
            self._raise_unexpected_token()
            return None
        array_depth: int = 0
        while self._match_type("L_SQUARE_BRACKET"):
            # 数组后缀`[]`由本循环顺序消费、不进递归，同一层的兄弟后缀（`int[][]`）
            # 与同层多元素（`(int, int, int)`）都不会互相累计，故这里按"本类型自身的
            # 第几个后缀"计数，并加上本方法在解析阶梯上的层号（self._nesting_depth，
            # 由count_nesting维护）与上限比较（见开发疑问记录215二.5）
            array_depth += 1
            if self._nesting_depth + array_depth > MAX_NESTING_DEPTH:
                self._raise(NESTING_TOO_DEEP_MESSAGE)
                return None
            # 元素类型的引用由SET_TYPE取用后须显式弹出（SET_TYPE不弹出，见上）：
            # 否则上层（如`f::<int[]>(...)`）取到的栈顶是元素类型的引用而不是
            # 数组类型的引用（见开发疑问记录200）
            result = ["MAKE EXPR ARRAY_TYPE_REF"] + result + ["CALL SET_TYPE", "CALL POP"]
            self._next()
            if not self._match_type("R_SQUARE_BRACKET"):
                self._raise_unexpected_token()
                return None
            self._next()
        return result

    @_set_loc_command_with_state
    def _parse_type_list(self, type_ending_commands: list[str]) -> Optional[tuple[list[str], int]]:
        """解析类型列表（逗号分隔的类型序列）。

        返回值第二项是本列表自身那层`<`之外的额外闭合数（`-额外数`）：
        `>`（GT）与`)`（R_BRACKET）闭合本层时返回0，`>>`（RSHIFT）多闭合一层
        时返回-1。某一项是嵌套泛型（如`Box::<int>`）且它消费了本层的一个`>`时，
        把_parse_type报出的额外闭合数减一后继续向上传递——这样`f::<Box::<int>>(x)`
        与`f::<int, Box::<int>>(x)`都能正确闭合，而真正的括号不匹配仍由调用方
        （_parse_generic_expr）报"Unbalanced angle brackets"。
        """
        result: list[str] = []
        expect_comma: bool = False
        while self._current < self._tokens_num:
            if not expect_comma:
                inner_result = self._parse_type()
                if inner_result is None:
                    return None
                extra_closures: int = self._type_extra_closures
                # 读后清零：本字段是解析器级的状态，内层_parse_type可能已经设置过
                # 它（其列表把额外闭合数消费成0后字段仍是旧值），外层列表若再读到
                # 陈旧值就会把本层自己的闭合也当成"已被内层消费"——三层嵌套泛型
                # （`Box::<Box::<Box::<int32>>>(x)`，闭合记号是`>>`+`>`）因此在
                # 表达式位置报`Unexpected token: (`（两层时恰好抵消、不触发；见
                # 开发疑问记录239五的agParse探针N_deep_*与_parse_type的计数器）
                self._type_extra_closures = 0
                result += inner_result + type_ending_commands
                if extra_closures > 0:
                    # 嵌套泛型消费掉的`>`中有一层闭合本列表自身
                    return result, 1 - extra_closures
                expect_comma = True
            elif self._match_type("R_BRACKET"):
                self._next()
                return result, 0
            elif self._match_type("COMMA") and expect_comma:
                self._next()
                # 尾随逗号（一元组类型`(T,)`，见开发疑问记录219二.6）：逗号之后直接
                # 闭合本层，与CPython的`(val,)`同形；只认`)`（本列表的元组形态），
                # 泛型实参表的`::<int,>`（由GT/RSHIFT闭合）仍按原样报错。
                if self._match_type("R_BRACKET"):
                    self._next()
                    return result, 0
                expect_comma = False
            elif self._match_type("GT"):
                self._next()
                return result, 0
            elif self._match_type("RSHIFT"):
                # >>一次闭合两层泛型参数（如Box::<Box::<int>>）
                self._next()
                return result, -1
            else:
                self._raise_unexpected_token()
                return None
        self._raise("Unexpected end of expression")
        return None

    @_set_loc_command_with_state
    def _parse_unary_op(self, _end_pos: int) -> Optional[tuple[list[str], _ExprState]]:
        """解析一元运算符表达式（正、负、非、取反、解包）。"""
        if self._current >= self._tokens_num:
            self._raise("Unexpected end of expression")
            return None
        command: list[str] = []
        steps: int = 0
        while self._match_types(["POS", "NEG", "NOT", "INVERSE", "UNPACK"]):
            if self._match_type("POS"):
                command.append("MAKE EXPR POSITIVE_OP")
            elif self._match_type("NEG"):
                command.append("MAKE EXPR NEGATIVE_OP")
            elif self._match_type("NOT"):
                command.append("MAKE EXPR NOT_OP")
            elif self._match_type("INVERSE"):
                command.append("MAKE EXPR BIT_NOT_OP")
            elif self._match_type("UNPACK"):
                command.append("MAKE EXPR UNPACK")
            self._next()
            steps += 1
        operand = self._parse_operand()
        if operand is None:
            return None
        command += operand[0]
        command += ["CALL SET_EXPR"] * steps
        return command, operand[1]

    @_set_loc_command
    def _parse_update(self) -> Optional[list[str]]:
        """解析对象更新表达式（花括号内的属性和索引更新）。

        分隔符只允许**分号**（见开发疑问记录256二.9的答复与_UPDATE_ITEM_SEPARATORS）：
        空块合法；最后一项后的分号可省略；尾随分号合法。逗号、前导分号与
        连续分号都是**编译错误**（改前逗号是等价分隔符、前导/连续分隔符被静默
        接受，见开发疑问记录207五.6与255三.6）。
        """
        command: list[str] = []
        if not self._match_type("L_CURLY_BRACKET"):
            self._raise_unexpected_token()
            return None
        # 块起始位置：块没有配对的`}`时用它报错（见下方的记号耗尽处）
        start_line, start_col, _, _ = self._src_info.location_tuple
        self._next()
        # 自上一项/块开始以来是否已经写入过一项（用于区分前导/连续分隔符）
        item_count: int = 0
        # 刚写完一项、尚未消费其后的分隔符
        after_item: bool = False
        while self._current < self._tokens_num:
            if self._match_type("SEMICOLON"):
                if item_count == 0:
                    self._raise("Object update items can not start with ';': write the first "
                                "item directly after '{' (the block separates items with ';', "
                                "and the last item needs no separator)")
                    return None
                if not after_item:
                    self._raise("Unexpected ';' in the object update block: two separators in "
                                "a row (or a trailing one is fine, but an empty item is not)")
                    return None
                self._next()
                after_item = False
            elif self._match_type("COMMA"):
                self._raise("The object update block separates its items with ';', not ',': "
                            "write '.x = 1; .y = 2' (the last item needs no separator)")
                return None
            elif self._match_type("L_SQUARE_BRACKET"):
                self._next()
                result = self._parse_update_item()
                if result is None:
                    return None
                command += result
                item_count += 1
                after_item = True
            elif self._match_type("DOT"):
                result = self._parse_update_prop()
                if result is None:
                    return None
                command += result
                item_count += 1
                after_item = True
            elif self._match_type("R_CURLY_BRACKET"):
                command.append("CALL FINISH")
                self._next()
                return command
            else:
                self._raise_unexpected_token()
                return None
        # 记号耗尽：位置落在记号流末尾（语句被截断时甚至指到文件末尾），与真正的
        # 问题（这个块没有配对的`}`）无关，故改报块起始位置（见开发疑问记录207五.6）
        self._src_info.set_loc(start_line, start_col, start_line, start_col)
        self._raise(f"Unexpected end of expression: the object update block starting at line "
                    f"{start_line} col {start_col} has no matching '}}'")
        return None

    @_set_loc_command
    def _parse_update_arrow(self, end_pos: int) -> Optional[list[str]]:
        start_pos = self._current
        bracket_count = 0
        square_bracket_count = 0
        curly_bracket_count = 0
        while self._current < end_pos:
            if self._match_type("L_BRACKET"):
                bracket_count += 1
            elif self._match_type("R_BRACKET"):
                bracket_count -= 1
            elif self._match_type("L_SQUARE_BRACKET"):
                square_bracket_count += 1
            elif self._match_type("R_SQUARE_BRACKET"):
                square_bracket_count -= 1
            elif self._match_type("L_CURLY_BRACKET"):
                curly_bracket_count += 1
            elif self._match_type("R_CURLY_BRACKET"):
                curly_bracket_count -= 1
            elif self._match_type("UPDATE") and bracket_count == 0 and square_bracket_count == 0 and curly_bracket_count == 0:
                arrow_loc = self._current
                self._back_to(start_pos)
                source_result = self._parse_expr(arrow_loc)
                if source_result is None:
                    return None
                self._next()
                modifier_result = self._parse_curly_bracket_expr(_ExprState.UPDATE_STARTING)
                if modifier_result is None:
                    return None
                command: list[str] = ["MAKE EXPR UPDATE"] + source_result + \
                                      ["CALL SET_SRC_EXPR"] + modifier_result[0]
                # 裸链式写法`p => {.a = 1} => {.b = 2}`（开发疑问记录253二.10的
                # 答复"可以按此修并覆盖裸链式写法"）：按左结合逐段包装，
                # 等价于`(p => {.a = 1}) => {.b = 2}`——后一段的源是前一段的
                # 更新式。原先这里只消费第一个`=>`就返回，第二个留在记号流里，
                # parse_single_expr的"还有剩余记号"检查把它报成
                # `Unexpected token: =>`（语法错误）。循环把前一整条更新命令
                # 当作后一段的源表达式命令再包一层，与括号形式产生的命令流
                # 结构相同（只是没有BracketsOp）。
                while self._current < end_pos and self._match_type("UPDATE"):
                    self._next()
                    modifier_result = self._parse_curly_bracket_expr(_ExprState.UPDATE_STARTING)
                    if modifier_result is None:
                        return None
                    command = ["MAKE EXPR UPDATE"] + command + \
                              ["CALL SET_SRC_EXPR"] + modifier_result[0]
                return command
            self._next()
        self._back_to(start_pos)
        result = self._parse_slice(end_pos)
        if result is None:
            return None
        return result[0]

    @_set_loc_command
    def _parse_update_item(self) -> Optional[list[str]]:
        """解析对象更新中的索引项。[expr] = value。"""
        command: list[str] = []
        # self._logger.debug(self._get_current().text)
        result = self._parse_expr_splits_with(["COMMA"], ["R_SQUARE_BRACKET"], [], self._parse_expr)
        if result is None:
            return None
        command += result[0]
        expr_count = result[1]
        if not self._match_type("ASSIGN"):
            self._raise(f"Expected \"=\", but got unexpected token: {self._get_current().text}")
        self._next()
        value = self._parse_expr_ends_with(_UPDATE_VALUE_ENDS, self._parse_expr)
        if value is None:
            return None
        command += value
        command.append(f"CALL ADD_ITEM {expr_count}")
        return command

    @_set_loc_command
    def _parse_update_prop(self) -> Optional[list[str]]:
        """解析对象更新中的属性项。.prop = value。"""
        command: list[str] = []
        self._next()
        if not self._match_type("IDENTIFIER"):
            self._raise(f"Expected identifier, but got unexpected token: {self._get_current().text}")
            return None
        prop_name: str = self._get_current().text
        self._next()
        if not self._match_type("ASSIGN"):
            self._raise(f"Expected '=', but got unexpected token: {self._get_current().text}")
            return None
        self._next()
        value = self._parse_expr_ends_with(_UPDATE_VALUE_ENDS, self._parse_expr)
        if value is None:
            return None
        command += value
        command.append(f"CALL ADD_PROP {prop_name}")
        return command

    def _split_by_bin_op(self, op_types: list[str], end_pos: int) -> tuple[list[int], list[int], list[str]]:
        """
        根据二元运算符分割表达式，返回操作数起始位置和运算符列表。

        原先本函数对同一段区间会被优先级阶梯上的**每一层**各扫一遍：最松的一层
        没找到本层运算符就把整段原样交给下一层，11层各扫一遍同一区间。区间本身还
        随调用链嵌套（`f(g(h(...)))`的每层区间几乎同样长），两者相乘使整次编译的
        这一形状是O(n²)（见开发疑问记录225二.2(b)；实测callchain400：4466次调用、
        平均区间1187个记号、占编译墙钟64.5%）。

        改为"每段区间只分类一次"：区间内**顶层运算符**与具体是哪一层无关，一次
        扫出全部候选（见_scan_top_level_bin_ops），各层只是在结果上按自己的运算符
        集合筛选；分类结果按(起点,终点)缓存，更下面的层直接命中，不再重复扫描、
        也不重复移动光标（见_scan_top_level_bin_ops对位置簿记的说明）。

        :param op_types: 运算符类型列表。
        :param end_pos: 结束位置。
        :return: 起始位置列表和运算符类型列表。
        """
        start_pos: int = self._current
        key: tuple[int, int] = (start_pos, end_pos)
        scanned: Optional[tuple[list[tuple[int, str, int]], int]] = self._bin_op_scan_cache.get(key)
        if scanned is None:
            scanned = self._scan_top_level_bin_ops(start_pos, end_pos)
            self._bin_op_scan_cache[key] = scanned
        classified, last_pos = scanned
        if last_pos >= 0:
            # 复现原实现"边扫边_next、最后_back_to(起点)"在源码位置上的净效果：
            # 位置回到区间首记号，文本停在最后访问到的记号（见_scan_top_level_bin_ops）
            self._src_info.set_loc(*self._tokens[start_pos].src_info.location_tuple)
            self._src_info.set_text(self._tokens[last_pos].src_info.src_text)
        op_set: set[str] = set(op_types)
        tokens_start_pos: list[int] = [start_pos]
        tokens_end_pos: list[int] = []
        operators: list[str] = []
        for op_pos, op_type, operand_start in classified:
            if op_type not in op_set:
                continue
            tokens_end_pos.append(op_pos)
            operators.append(op_type)
            tokens_start_pos.append(operand_start)
        tokens_end_pos.append(end_pos)
        return tokens_start_pos, tokens_end_pos, operators

    def _scan_top_level_bin_ops(self, start_pos: int, end_pos: int) -> tuple[list[tuple[int, str, int]], int]:
        """一次扫描[ start_pos, end_pos )内的顶层二元运算符（见_split_by_bin_op）。

        返回 (候选运算符表, 最后访问到的记号下标)：
        - 候选运算符表按扫描顺序给出 (运算符记号下标, 运算符类型, 右侧操作数起始下标)，
          类型取自记号的第一个类型标签（与原先 `operators.append(type[0])` 一致）；
        - 最后访问到的记号下标是原实现正向扫描结束时游标所在的位置（没有移动时为-1），
          仅供调用方复现位置簿记。

        判据与原先逐层扫描逐字相同：圆/方/花括号与泛型尖括号各自计数，四种计数都为0
        的记号才可能是运算符；泛型参数列表内的`>`与`>>`按闭合尖括号处理，不算运算符。
        与原先的差别只有两点：不移动光标（原来的每一步都要更新源码位置，这才是这一
        形状的主要代价），以及一次记下**所有**运算符类型的候选（各层自行筛选）。

        原先的扫描等价于"对区间内每个非空白记号依次处理、每步前进一个记号"：本函数
        用局部下标复现同一次遍历（空白/注释记号按_next的规则跳过），故记录的运算符
        位置与操作数起点与原实现逐字相同。
        """
        tokens: list[Token] = self._tokens
        tokens_num: int = self._tokens_num
        classified: list[tuple[int, str, int]] = []
        bracket_count: int = 0
        square_bracket_count: int = 0
        curly_bracket_count: int = 0
        angle_bracket_count: int = 0
        pos: int = start_pos
        last_pos: int = -1
        while pos < end_pos:
            types: list[str] = tokens[pos].type
            if "L_BRACKET" in types:
                bracket_count += 1
            elif "R_BRACKET" in types:
                bracket_count -= 1
            elif "L_SQUARE_BRACKET" in types:
                square_bracket_count += 1
            elif "R_SQUARE_BRACKET" in types:
                square_bracket_count -= 1
            elif "L_CURLY_BRACKET" in types:
                curly_bracket_count += 1
            elif "R_CURLY_BRACKET" in types:
                curly_bracket_count -= 1
            elif "GENERIC_START" in types:
                # 泛型参数列表中的>是闭合尖括号，不是比较运算符
                angle_bracket_count += 1
            elif "GT" in types and angle_bracket_count > 0:
                # 仅在泛型参数列表内部，>才作为闭合尖括号处理；
                # 否则（如a > b）交由下面的运算符分支处理
                angle_bracket_count -= 1
            elif "RSHIFT" in types and angle_bracket_count >= 2:
                # >>闭合两层泛型参数（如Array::<Array::<T>>）；
                # 不在泛型列表中时作为右移运算符处理
                angle_bracket_count -= 2
            elif types[0] in _OPERATOR_TYPES and bracket_count == 0 and square_bracket_count == 0 and \
                    curly_bracket_count == 0 and angle_bracket_count == 0:
                next_pos: int = pos + 1
                # 算子右侧操作数的起点即原实现里运算符之后那一次_next的落点
                # （跳过空白与注释），之后的循环条件也从该落点继续判断
                while next_pos < tokens_num and tokens[next_pos].type[0] in ("_COMMENT", "_BLANK"):
                    next_pos += 1
                classified.append((pos, types[0], next_pos))
                # 不移到操作数的第二个记号：_next会跳过操作数的首个记号，
                # 使其后的括号不再被计数（如a + (b + 1).y中的(，见开发疑问记录166）
                pos = next_pos
                last_pos = pos
                continue
            pos += 1
            while pos < tokens_num and tokens[pos].type[0] in ("_COMMENT", "_BLANK"):
                pos += 1
            last_pos = pos
        return classified, last_pos

    def __handle_id_prefix(self, id_list: list[str]) -> list[str]:
        """
        处理标识符前缀，将其转换为属性访问命令序列。
        :param id_list: 标识符列表。
        :return: 属性访问命令列表。
        """
        id_list = self._get_import_prefix(id_list)
        command: list[str] = ["MAKE EXPR ATTR_OP"] * (len(id_list) - 1)
        command += ["MAKE EXPR VARIABLE_REF auto " + id_list[0]]
        for id_item in id_list[1:]:
            command += ["CALL SET_CALLER", "CALL SET_ATTR " + id_item]
        return command
