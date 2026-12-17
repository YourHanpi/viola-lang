# -*- coding: utf-8 -*-
from .utils import (ParserGenericTable, ParsingResult, TokenStreamIO, MAX_BLOCK_NESTING_DEPTH,
                    MAX_NESTING_DEPTH, NESTING_TOO_DEEP_MESSAGE, count_nesting, nesting_entry)
from utils import CompilerException, SourceInfo, VIOLA_INIT, Token, COMPILER_PARAMS, SUPER_ASSIGN_MARKER, \
    NESTED_DECL_MARKER
from utils.file_marks import TOKEN_POSTFIX, PARSING_LOCK_POSTFIX, SYMBOL_TABLE_POSTFIX, SYMBOL_TYPE_POSTFIX, IMPORTS_POSTFIX, COMMAND_POSTFIX, CACHE_DIR, remove_file_lock, get_cache_path
from utils.cache_io import read_lines_or_none, read_text_or_none, note_cache_rebuild_attempt, \
    write_text_atomic_resilient, acquire_file_lock, note_rebuild_cycle, clear_rebuild_cycles, \
    MAX_REBUILD_CYCLES
from utils.import_cache import read_import_cache
from utils.compiler_fingerprint import (
    dependency_source_stamp, cache_matches_dependency_sources,
    write_cache_dependency_fingerprint)
from utils.logger import Logger
from utils.name_marks import mark_rewritten_name
from utils.task import TaskResult, TaskResultState

import os
import time
from contextlib import contextmanager
from typing import Optional, Callable, Sequence, Mapping, Any, Iterator

__PARSER_UTILS_WITH_ARGS_TYPE = Callable[["GlobalParser", Sequence[Any], Mapping[Any, Any]], Optional[tuple[list[str], list[str]]]]
__PARSER_UTILS_WITHOUT_ARGS_TYPE = Callable[["GlobalParser"], Optional[tuple[list[str], list[str]]]]
__PARSER_UTILS_TYPE = __PARSER_UTILS_WITH_ARGS_TYPE | __PARSER_UTILS_WITHOUT_ARGS_TYPE

# 保留的导入表键前缀：通配导入之间的同名歧义推迟到名字解析时再报
# （见开发疑问记录53二.2与二.12的答复）。记号与源码标识符都不含`$`，
# 故该前缀不会与真实的导入名冲突；导入表（.vlaimports）按key=value原样
# 序列化，表达式解析器（另一个进程）读回同一张表后也按同一规则检查。
_AMBIGUOUS_IMPORT_PREFIX: str = "$ambiguous$"
# 保留键的值里用`|`分隔两个来源模块、用`$`代替命名空间中的点号：导入表的
# 其他使用方（如backend.symbol._read_imported_namespaces与
# _record_import_module_paths）会把值当成点分限定名解释，值里不含点号时
# 它们按"与模块无关的行"安全跳过。
_AMBIGUOUS_NAMESPACE_SEPARATOR: str = "|"
_AMBIGUOUS_NAMESPACE_DOT: str = "$"
# 与backend.symbol.SymbolTable._NAMESPACES_WITHOUT_IMPORT保持一致：这些命名空间
# 里的类在后端按裸self_name登记，复合类型里的名字也必须保留裸写法，不能改成
# `viola.lang.x.Type`（后端类型解析器无法把点分路径还原到该裸名键）。
_MODULE_TYPE_NAMESPACES_WITHOUT_IMPORT: tuple[str, ...] = (
    "viola.lang.exception",
    "viola.lang",
    "viola.io",
    "viola.collections",
)


def _set_loc_command(parse_func: __PARSER_UTILS_TYPE) -> __PARSER_UTILS_TYPE:
    """
    装饰器：自动为解析函数注入位置信息和源代码文本，并生成SET_INFO命令。
    :param parse_func: 被装饰的解析函数。
    :return: 装饰后的包装函数。
    """
    def wrapper(self: "GlobalParser", *args, **kwargs) -> Optional[tuple[list[str], list[str]]]:
        start_line, start_col, _, _ = self._src_info.location_tuple
        result = parse_func(self, *args, **kwargs)
        if result is not None:
            command, symbol = result
            _, _, end_line, end_col = self._src_info.location_tuple
            return [f"SET_INFO {start_line} {start_col} {end_line} {end_col}"] + command, symbol
        self._logger.debug(f"Exit function {parse_func.__name__}")
        return None

    return wrapper


def _is_valid_c_name(name: str) -> bool:
    """检查是否为合法的显式C名（C标识符，允许$作为命名空间分隔符）。

    与后端 symbol.SymbolTable._is_valid_c_name 同一口径：前端先把不合法的名字
    报成编译错误（见开发疑问记录213二.4的`= cpart sq <C名>;`绑定），后端仍有
    同一检查作为兜底。
    """
    if name == "":
        return False
    return all(char.isalnum() or char == "_" or char == "$" for char in name) and \
        not name[0].isdigit()


def _record_head(kind: str, start: tuple[int, int, int, int], end: tuple[int, int, int, int]) -> str:
    """
    构造符号表记录的头行：`<种类> <开始行>:<开始列>:<结束行>:<结束列>`。

    符号表的读侧（backend.symbol.SymbolTable._read_item）在头行的第二个字段里
    读取位置：含冒号即按"开始行:开始列:结束行:结束列"解析并设为随后的报错位置。
    前端原先只在类属性等成员行上写位置，方法/函数/类自身的记录头不写，读侧的
    当前位置便停留在**上一条记录**上——`__del__`误用的报错因此指向"前一个成员"
    （见开发疑问记录209一.4(f)/12.txt五.6）。

    读侧比较记录种类时（前端自己的_load_symbol/_qualify_symbol_entries也要比较）
    取头行的第一段，故带位置的头行不影响种类判别。
    :param kind: 记录种类（FUNCTION/METHOD/CLASS等）。
    :param start: 记录首个记号的位置（开始行、开始列取自它）。
    :param end: 记录末个记号之后的位置（结束行、结束列取自它）。
    :return: 记录的头行文本。
    """
    if start[0] <= 0 or end[2] <= 0:
        # 位置未知（0）：不写位置，读侧保持原行为（见开发疑问记录209一.4(f)）
        return kind
    return f"{kind} {start[0]}:{start[1]}:{end[2]}:{end[3]}"


_OPERATOR_TYPES: set[str] = {
    "ADD", "SUB", "MUL", "MATMUL", "DIV", "MOD", "POW", "LSHIFT", "RSHIFT", "AND", "BIT_AND", "OR", "BIT_OR",
    "BIT_XOR", "NOT", "INVERT", "EQ", "NE", "LT", "GT", "LE", "GE"
}

# 语句分类用的"运算符"记号集合（见__get_segments_num与开发疑问记录237二.2）：
# 顶层的这些记号出现在第一条语句的最外层`=`**之前**时，本条不可能是"类型-名称
# 列表"构成的声明语句（类型名与变量名里不可能有运算符），故段计数到此为止——
# `a[i] == v;`这类表达式语句（手册`op_stmt = expr SEMICOLON;`）因此交给操作语句
# 解析，而不是被误判为声明、在`==`处报"Unexpected token: =="。
# 二元运算符与expression_parser._OPERATOR_TYPES同一份（两边刻意各留一份，
# 免得前端语句分类依赖表达式解析器的内部常量）；`NOT`/`INVERSE`是词法器直接
# 产生的`!`/`~`记号；`QUESTION`是三目运算符的开头；`POS`/`NEG`/`UNPACK`由表达式
# 解析器在表达式切片里改写产生、正常到不了本处，一并列入以防记号流预处理变化。
# `GT`/`RSHIFT`既可能是比较运算符、也可能是泛型参数表的收尾：泛型形状的语句在
# 到达段计数之前已被__starts_with_generic_call分流（见该函数），故此处按运算符处理。
_STMT_EXPR_OPERATOR_TYPES: set[str] = {
    "ADD", "SUB", "MUL", "MATMUL", "DIV", "MOD", "POW", "LSHIFT", "RSHIFT",
    "AND", "BIT_AND", "OR", "BIT_OR", "BIT_XOR",
    "EQ", "NE", "LT", "GT", "LE", "GE",
    "NOT", "INVERSE", "POS", "NEG", "UNPACK", "QUESTION",
}

# 保留字记号的类型（与lexer.py的keywords列表一一对应，均为keyword.upper()）：
# 这些记号不能出现在标识符位置（见_raise_if_keyword与开发疑问记录196）
_KEYWORD_TOKEN_TYPES: set[str] = {
    "ABSTRACT", "AS", "ASYNC", "CATCH", "CLASS", "CPART", "ELIF", "ELSE", "ENUM",
    "EXPORT", "EXTENDS", "FALSE", "FINAL", "FINALLY", "FN", "FROM", "IF", "IMPL", "IMPORT",
    "INTERFACE", "PRIVATE", "PROTECTED", "PUBLIC", "RETURN", "SQ", "STATIC", "SUPER", "THIS",
    "THROW", "TRUE", "TRY", "UNSAFE", "USING", "WRAPPER"
}
_EXPR_SPLITTERS: set[str] = {"COMMA", "L_BRACKET", "L_SQUARE_BRACKET", "L_CURLY_BRACKET", "QUESTION", "COLON"}

# 类头错误恢复（__skip_class_header_and_body）的停止集合：扫描类体左花括号途中
# 遇到这些记号就停（见开发疑问记录269与73.txt二.11的答复"尽可能这么做"）。
# 类头（`class 名字 [泛型形参表] [extends 类型] [impl 类型表]`）里只会出现
# IDENTIFIER/DOT/COMMA（名字与分隔）、GENERIC_START/GT/RSHIFT（泛型实参表及其
# 收尾，`>>`由_parse_type按两层计数）、L_BRACKET/R_BRACKET/L_SQUARE_BRACKET/
# R_SQUARE_BRACKET/ARROW（extends/impl类型的元组、数组后缀与函数类型）、
# EXTENDS/IMPL与作为扫描目标的L_CURLY_BRACKET——这些记号之外的任何记号都说明
# 类头已经残缺、后面的`{...}`属于后续模块级代码（数组/元组/更新式/字面量块
# 等），不能当类体吞掉。两点刻意的例外：
# - INTERFACE不在集合里：`static interface I { ... }`报错时游标正停在interface
#   关键字上（见_parse_class），而_handle_error的重启记号只有FN/SQ/CLASS/ENUM，
#   停在这里会让类体里的fn被当顶层定义再解析（正是开发疑问记录266二.8要消除
#   的级联）；
# - CLASS/ENUM/FN/SQ保持停止：它们是_handle_error的重启记号，停在这里后续定义
#   会被正常重解析（如`static class`报错后该类自身按普通类再解析一遍，报错
#   不重复）。
_CLASS_HEADER_STOP_TYPES: frozenset[str] = frozenset({
    # 字面量与布尔关键字：不可能出现在类型名或类头关键字的位置
    "INT32", "INT_N", "UINT_N", "SIZE_T", "FLOAT", "DOUBLE",
    "STRING", "LONG_STRING", "RAW_STRING", "TRUE", "FALSE",
    # 其它顶层定义/语句的开始记号（CLASS/ENUM/FN/SQ即266轮起的停止记号；
    # INTERFACE的例外见上）
    "IMPORT", "FROM", "USING", "CPART",
    "PUBLIC", "PROTECTED", "PRIVATE", "STATIC", "ABSTRACT", "FINAL", "EXPORT",
    "UNSAFE", "WRAPPER",
    "IF", "ELIF", "ELSE", "TRY", "CATCH", "FINALLY", "THROW", "RETURN", "ASYNC",
    "AS", "SUPER", "THIS",
    "CLASS", "ENUM", "FN", "SQ",
    # 分号说明这个类没有类体（`class C::<>;`）；右花括号不可能属于类头；
    # `\{`转义只出现在字符串记号内部
    "SEMICOLON", "R_CURLY_BRACKET", "ESCAPED_CURLY_BRACKET",
    # 赋值/更新式之后的`{`属于表达式（268轮已收），其余运算符同理：类头里
    # 只有泛型与括号，没有中缀/前缀运算（GT/RSHIFT除外——泛型收尾，见上）
    "ASSIGN", "UPDATE",
    "ADD", "SUB", "MUL", "MATMUL", "DIV", "MOD", "POW",
    "AND", "BIT_AND", "OR", "BIT_OR", "BIT_XOR",
    "EQ", "NE", "LT", "LE", "GE", "LSHIFT",
    "NOT", "INVERSE", "QUESTION", "COLON", "SCOPE",
})

# 结束记号类型到源码文本的映射：_collect_until在记号耗尽时用它报出期望的记号，
# 否则用户只看到"Unexpected EOF"而不知道缺了什么（见开发疑问记录207五.6）
_END_TOKEN_TEXTS: dict[str, str] = {
    "SEMICOLON": ";", "COMMA": ",", "R_CURLY_BRACKET": "}", "R_BRACKET": ")",
    "R_SQUARE_BRACKET": "]", "L_BRACKET": "(", "L_CURLY_BRACKET": "{", "GT": ">",
    "ARROW": "->"
}


def _expected_texts(token_types: list[str]) -> str:
    """把期望的记号类型列表渲染成`','`或`',' or ')'`形式的文本（见开发疑问记录221(a)）。

    EOF处的诊断要回答"这里该补什么"（见_raise_unexpected_token）：单个期望记号
    直接写`','`，多个期望记号按_collect_until的既有写法用` or `连接。
    :param token_types: 期望的记号类型列表。
    :return: 期望文本。
    """
    return " or ".join(f"'{_END_TOKEN_TEXTS.get(t, t)}'" for t in token_types)

_BLANK_TOKEN: Token = Token("", ["_BLANK"])

# C习惯写法里"声明处的C关键字"到Viola写法的提示文本（见__c_style_decl_hint）。
# 这些关键字既不是Viola的保留字、也不是Viola的类型名（Viola的类型见手册"基本数据
# 类型"一节：int/int8..int64、uint/uint8..uint64、float/float32/float64/float128、
# double、bool、string、size_t、unit等——`size_t`是Viola自己的类型，不可列入本表；
# 空元组类型自第279轮起写作`unit`，此前写作`void`）。
# 用户按C的习惯写出`const int C = 3;`、`long x = 5;`这类声明时，报错要么来自前端的
# "类型-名称段计数"（`Expected comma. Unexpected token: ...`），要么来自后端的
# `Type long not found`，都没说清Viola里该写成什么（见开发疑问记录209五.22）。
_C_STYLE_DECL_HINTS: dict[str, str] = {
    "const": "Viola has no 'const' keyword; a module level variable definition ('int C = 3;') is a "
             "constant (it can only be assigned once, at its definition)",
    "typedef": "use the Viola type alias form 'using <name> = <type>;' instead",
    "struct": "use a Viola class instead",
    "union": "Viola has no 'union'; use a class instead",
    "long": "use the Viola type 'int64' instead",
    "short": "use the Viola type 'int16' instead",
    "char": "use the Viola type 'int8' instead (or 'string' for text)",
    "unsigned": "use the Viola types 'uint'/'uint8'/'uint16'/'uint32'/'uint64' instead",
    "signed": "drop 'signed': Viola's integer types are signed by default (the unsigned ones use the "
              "'u' prefix, e.g. 'uint32')",
    "int8_t": "use the Viola type 'int8' instead",
    "int16_t": "use the Viola type 'int16' instead",
    "int32_t": "use the Viola type 'int32' instead",
    "int64_t": "use the Viola type 'int64' instead",
    "uint8_t": "use the Viola type 'uint8' instead",
    "uint16_t": "use the Viola type 'uint16' instead",
    "uint32_t": "use the Viola type 'uint32' instead",
    "uint64_t": "use the Viola type 'uint64' instead",
}

# `(T)value`/`(is T)value`这两种C风格转换写法中，紧跟在`)`之后的"操作数起始记号"类型
# （_OPERAND_START_TYPES的子集）。刻意不含`(`、`[`、`{`与各类运算符：`(f)(x)`是合法的
# "括号表达式+后缀调用"、`(a) - b`是合法的减法，把它们算进来会把合法语句误报成C风格
# 的转换（见__c_style_cast_hint）。
_C_CAST_OPERAND_TYPES: set[str] = {
    "IDENTIFIER", "THIS", "SUPER", "TRUE", "FALSE",
    "INT32", "UINT32", "INT_N", "UINT_N", "SIZE_T", "FLOAT", "DOUBLE",
    "STRING", "LONG_STRING", "RAW_STRING",
}

# "开头的记号不是类型名"的定向提示（见_not_type_name_message与开发疑问记录223二.16(b)）：
# 首记号是下表里的拼写时，除了"这不是类型名"再给出用户真正需要的写法。
_NOT_TYPE_NAME_HINTS: dict[str, str] = {
    "*": " Viola has no pointer dereference and a statement can not start with '*': write '*' only "
         "before the source expression of an unpacking assignment (e.g. 'int a, int b = "
         "*makePair(1, 2);'), and put C code in a 'cpart { ... }' block or in a 'cpart sq' function.",
    "&": " Viola has no address-of operator (non-basic types are already passed by reference, see "
         "the manual); to write this in C, use a 'cpart { ... }' block or a 'cpart sq' function.",
}

# 模块文件存在性探测的结果缓存（键为（工作区，命名空间））：同一次编译中
# 文件系统不变，而每个解析文件都要为每个点分链探测其模块前缀
# （用于"完整点分路径未导入"的报错，见开发疑问记录196二.5）
_MODULE_EXISTENCE_CACHE: dict[tuple[str, str], bool] = {}

# 当前解析文件自身的模块名（精确大小写集合，键为源文件绝对路径）：同一次编译中
# 每个文件一次即可，而属性访问的每个点分链都要比较（见开发疑问记录225-1、226-二.9）
_CURRENT_MODULE_NAMES_CACHE: dict[str, set[str]] = {}

# 目录项名字的缓存（键为目录路径的os.path.normcase形式）：模块名的**大小写敏感**
# 比对要逐级读目录项（见find_module_source_path），而每次编译会对同一个目录问
# 很多次（每个导入、每个点分前缀），故缓存。本进程存活期间源文件目录不变
# ——这正是_MODULE_EXISTENCE_CACHE的前提（见开发疑问记录226二.9）
_MODULE_DIR_ENTRIES_CACHE: dict[str, Optional[frozenset[str]]] = {}


def _module_dir_entries(dir_path: str) -> Optional[frozenset[str]]:
    """目录下的**真实**目录项名字（大小写与磁盘一致）；目录不可读时返回None。

    读不到（不存在、不是目录、无权限）一律按"没有这个目录"处理：Windows上
    os.path.exists对大小写不敏感，本编译器的模块名匹配要大小写敏感（与POSIX
    一致，见开发疑问记录226二.9），故不能靠exists判断，只能逐级列出目录项按
    原样名字比对。

    空字符串按"."处理：VIOLA_HOME以分隔符结尾时（跑板固定拼一个分隔符）根目录
    列表里会出现空项，原先os.path.join("", rel)是相对当前工作目录查找，此处
    保持同一口径（见_root_paths）。
    :param dir_path: 目录路径。
    :return: 目录项名字的集合；目录不可读时为None。
    """
    if dir_path == "":
        dir_path = "."
    key: str = os.path.normcase(os.path.abspath(dir_path))
    if key in _MODULE_DIR_ENTRIES_CACHE:
        return _MODULE_DIR_ENTRIES_CACHE[key]
    entries: Optional[frozenset[str]]
    try:
        entries = frozenset(os.listdir(dir_path))
    except OSError:
        entries = None
    _MODULE_DIR_ENTRIES_CACHE[key] = entries
    return entries


def find_module_source_path(root_path: str, module_rel: str) -> Optional[str]:
    """在root_path下按**大小写敏感**的方式解析模块相对路径，返回真实路径。

    逐级比对目录项的原样名字（见_module_dir_entries），故Windows等不区分大小写
    的文件系统上`wordcount`也匹配不到`wordCount.vla`——与POSIX同一口径
    （见开发疑问记录226二.9）。root_path自身按调用方给出的路径使用（它的写法
    不属于模块名，不参与比对）；最后一段只要求"存在"，与原先的os.path.exists
    同一判据。
    :param root_path: 根目录（工作区或VIOLA_HOME的一项）。
    :param module_rel: 相对路径（如viola/os.vla，分隔符为os.sep）。
    :return: 真实存在的模块源文件路径；不存在时返回None。
    """
    # 起点用调用方给出的root_path原样拼写（不做abspath）：调用方拿到的路径与
    # 原先os.path.join(root_path, ...)的形状一致，只是各级改用了磁盘上的真实名字
    current: str = root_path
    for part in module_rel.split(os.sep):
        entries: Optional[frozenset[str]] = _module_dir_entries(current)
        if entries is None or part not in entries:
            return None
        current = os.path.join(current, part)
    return current if os.path.exists(current) else None


def _not_type_name_message(text: str) -> str:
    """构造"开头的记号不是类型名"的报错正文（见开发疑问记录223二.16(b)）。

    声明位置的类型名原先不校验首记号：`*x = 1;`（`+x = 1;`、`*x;`同形）被当成
    "类型名 + 名字"的声明语句送到后端，直到后端的**类型词法器**才报
    `Unexpected character *`（`[ERROR] Compiler VM`）——用户看不出是"这里的类型名
    写错了"。正文给出该记号的原样拼写（如`*`），并说明类型名可以怎么写。
    :param text: 首记号的原样拼写。
    :return: 报错正文。
    """
    return (f"Unexpected token: {text}: this is not a type name. A declaration starts with a type "
            f"name: a built-in type such as int32, a class name, or a tuple/function type in "
            f"parentheses." + _NOT_TYPE_NAME_HINTS.get(text, ""))


# 类型切片校验用的记号种类（见GlobalParser._check_type_slice与开发疑问记录264二.7的B13）。
# 记号按类型列表里出现的第一个已知种类归一；识别不了的记号归为OTHER，校验器一律拒绝。
_TYPE_SLICE_KINDS: tuple[str, ...] = (
    "IDENTIFIER", "GENERIC_START", "DOT", "L_BRACKET", "R_BRACKET",
    "L_SQUARE_BRACKET", "R_SQUARE_BRACKET", "COMMA", "ARROW", "GT", "RSHIFT",
)


def _type_token_kind(token: Token) -> str:
    """把记号归一为类型切片校验使用的种类名（见GlobalParser._check_type_slice）。"""
    for token_type in _TYPE_SLICE_KINDS:
        if token_type in token.type:
            return token_type
    return "OTHER"


def _invalid_type_message(text: str) -> str:
    """构造"类型语法不合法"的报错正文（见开发疑问记录264二.7的B13）。"""
    return (f"Invalid type syntax: {text} (a type is a qualified name, an optional "
            f"'::<...>' argument list, a tuple type '(T, U)', a function type "
            f"'(T) -> (R)', or an array type with '[]' suffixes)")


def _cache_is_fresh(cache_path: str, src_path: str) -> bool:
    """判断缓存文件是否比它对应的源文件新（不早于源文件）。

    增量编译的每个跳过点共用这一判据：缓存必须比源文件新，否则必须重建。
    原先的跳过点只看"缓存文件在不在"（记号缓存、被导入模块的符号表/符号类型表），
    源文件改动后仍复用旧缓存，于是编译出陈旧程序——开发跑板一直用--clear-cache
    掩盖了这一点（见开发疑问记录210主会话报告）。注意这里比较的源文件是**该缓存
    自己的源文件**（被导入模块的缓存用该模块的.vla路径，由_find_import给出），
    不是工作区里别的文件。

    缓存不存在时返回False（必须重建）；源文件不存在时（被移动/删除）无从比较
    新旧，返回True沿用缓存——此时由后端报"Source file not found"（见
    compiler_vm.compile），比在此处抛文件不存在异常更清楚。

    比较用">="（不早于）：与_check_skip、lex_with_writer等既有站点的判据一致，
    同一时刻写出的两个文件会得到相等的时间，按"缓存已是最新"处理。
    :param cache_path: 缓存文件路径（含后缀）。
    :param src_path: 该缓存对应的源文件路径。
    :return: 是否可以复用该缓存。
    """
    if not os.path.exists(cache_path):
        return False
    if not os.path.exists(src_path):
        return True
    try:
        cache_mtime: float = os.path.getmtime(cache_path)
    except OSError:
        # 缓存文件在"检查存在"与"取mtime"之间被并发进程删掉（同一工作区上的
        # 另一次编译、--clear-cache，见开发疑问记录211五.16）：按"缓存不可用"
        # 处理，退化为重建，而不是让FileNotFoundError以内部错误打断整次编译
        return False
    try:
        src_mtime: float = os.path.getmtime(src_path)
    except OSError:
        # 源文件不见了：沿用原有语义（缓存可用，由后端报出Source file not found）
        return True
    # 被导入模块的声明面变化不会改变本模块源文件的mtime：再与"依赖源文件时间戳"
    # 比较（见utils.compiler_fingerprint.dependency_source_stamp与开发疑问记录
    # 247五·D1）。工作区/运行库任一.vla更新即让本缓存过期，宁可多编不可陈旧。
    try:
        dependency_mtime: float = dependency_source_stamp(cache_path)
    except OSError:
        dependency_mtime = 0.0
    return cache_mtime >= max(src_mtime, dependency_mtime) \
        and cache_matches_dependency_sources(cache_path)


# 每个编译单元自动导入的模块（见开发疑问记录205一.3(b)与206一.2）。
#
# 1) viola.lang.exception：(as T)的向下转换在运行期检查失败时要抛出
#    viola.lang.exception.RuntimeException，该类型由运行库模块viola/lang/exception.vla
#    定义（见开发疑问记录203一.7）：未导入该模块的单元在后端解析不到它，转换处报
#    "Type viola.lang.exception.RuntimeException not found: import viola.lang.exception
#    to use a type conversion."。转换是语言自身的语法，用户无从预知"用转换就得先导入
#    异常模块"，故改为由编译器注入隐式导入——在解析结果里等价于用户在该文件开头写了
#    `import viola.lang.exception;`（含把该模块排入编译与链接，其C提供RuntimeException
#    的构造函数与虚表）。
#
# 2) viola.lang.function：函数值类型Function与函数指针类型SyncPtr/AsyncPtr由运行库
#    模块viola/lang/function.vla声明（实现见runtime.h）。声明函数类型的变量、把函数
#    值赋给它、以及(as Function)转换同样是语言自身的语法，不应要求用户先写
#    `import viola.lang.function;`（见开发疑问记录206一.2），故同样注入。裸名写法
#    Function/SyncPtr/AsyncPtr本就由后端的原生类型绑定提供（见symbol.py的
#    _init_builtin_types），这里注入的是限定名与模块的编译、链接。
#
# 都只注入"限定名"（plain import）：不引入裸名绑定，用户自己的同名定义与
# from ... import *的裸名映射都不受影响（后端按限定名查找这些类型）。
IMPLICIT_IMPORT_MODULES: list[str] = ["viola.lang.exception", "viola.lang.function"]


class GlobalParser:
    """
    全局解析器基类，负责Viola语言源文件的语法分析。
    包含预处理、导入解析、定义解析及语句解析等功能。
    """
    _ENCODING: str = COMPILER_PARAMS["encoding"]

    def __init__(self, workspace: str) -> None:
        """
        初始化全局解析器。
        :param workspace: 工作区路径。
        """
        self._workspace: str = os.path.abspath(workspace)
        self._tokens: list[Token] = []
        self._tokens_num: int = 0
        self._current: int = 0
        self._messages: list[str] = []
        self._exceptions: list[CompilerException] = []
        # 本次解析中由_raise报出的错误数（每次解析开始时清零）。前端报错后
        # 后端不再运行：解析结果里对应位置是残缺的，后端会再报出与真实原因
        # 无关的第二条错误（如模块里没有的成员先报"没有该成员"、随后报
        # "Variable to get attribute is not a class type"，见开发疑问记录202二.2）
        self._error_count: int = 0
        self._src_info: SourceInfo = VIOLA_INIT.copy()
        self._imports: dict[str, str] = {}
        # 通配导入绑定的裸名 -> (原始符号限定名, 导出它的模块路径)：两次
        # `from A import *; from B import *;`导出同名但不同来源的符号时，
        # 在_imports里登记`$ambiguous$裸名`保留键，歧义推迟到**名字解析时**
        # 才报（开发疑问记录53二.12的答复）；同一来源（重复导入同一模块）
        # 不算歧义。两个导入在导入处都不产生诊断（二.2的答复：先导入者优先）。
        self._wildcard_imports: dict[str, tuple[str, str]] = {}
        # `import 模块;`引入的类**裸名** -> [类的完整限定名...]（0.2，283.txt
        # 四.5）：普通模块导入只在_imports里登记"别名.符号"的限定写法（裸名
        # 的解析由后端按可见命名空间搜索完成，见bareuse探针），而类外重载符号
        # 的**点名导入**（`from m import Class.method;`/`Class.*;`）要把导入方
        # 写的裸类名对应到记录条目里的限定类名——本表是前端侧的同一解析。
        # 一个裸名可对应多个模块的同名类（各自append，逐条比对：记录条目的
        # 类名命中其一即匹配，多模块同名类的扩展都加载，与后端"按接收者类型
        # 分派"的语义一致）
        self._module_import_bare: dict[str, list[str]] = {}
        self._import_module_paths: list[str] = []
        # 由import引入的符号裸名集合（写入符号类型表时需过滤，避免
        # 把导入符号误当作本模块自身导出的符号）
        self._imported_names: set[str] = set()
        # 已由import语句加载的符号条目正文（内容相同即重复导入，见_load_symbol）
        self._loaded_entries: set[str] = set()
        self._parser_generic_table: ParserGenericTable = ParserGenericTable()
        self._symbol_types: dict[str, tuple[str, list[str]]] = {}
        # 当前正在解析的声明（类/函数/方法）的泛型参数名（见_qualify_imported_type
        # 与开发疑问记录251二.5）：泛型参数在签名的类型位置上遮蔽同名的导入类型，
        # 前端不能把这种裸名改写成限定名——否则后端按导入的类解析，函数声明的
        # （名, 形参类型）键与泛型函数实例查找（GenericArgument）对不上，声明处
        # 报`Symbol g not found`。类体解析期间类泛型参数一并留在集合里，方法
        # 自身的泛型参数与之取并集。
        self._decl_generic_names: set[str] = set()
        # 最近一次函数/方法声明解析完成时的泛型参数集合（类泛型参数 ∪ 自身
        # 泛型参数）：_parse_func在解析函数体期间把它设为_decl_generic_names，
        # 使体`Foo x;`这类**函数体内**的类型写法同样按泛型参数遮蔽导入类型
        # （而不是被改写成限定名）。声明无函数体时不会被读取。
        self._body_generic_names: set[str] = set()
        # 当前是否正在解析**静态方法**的方法体（见开发疑问记录243五·13）：
        # 静态方法没有接收者，`this`在其体内无处可取——改前`this.成员`照常解析成
        # `_this->成员`，直到C阶段才报`use of undeclared identifier '_this'`
        # （静态方法没有名为_this的形参）。本标记在_parse_func进入方法体时置位，
        # 表达式与语句两条解析路径据此在**源码位置**报出定向错误。
        self._in_static_method: bool = False
        # 当前是否正在解析**构造函数**（`__new__`）的方法体（见开发疑问记录244
        # 二.6的答复"可以给出报错"）：构造函数里`this`只支持作为成员赋值的接收者
        # （`this.成员 = 值;`），把`this`当值用——读成员、调用方法、取方法值——
        # 生成的C里是`(*_this)`，而超级构造函数克隆里接收者的C名是`_thisObj`，
        # 直到C阶段才报`use of undeclared identifier '_this'`（见手册"`this`作为
        # 值在构造函数里不可用"一节）。本标记在_parse_func进入构造函数体时置位，
        # _add_parsing_slice据此在**源码位置**报出定向错误
        self._in_constructor: bool = False
        # 当前解析的函数声明是否为**类外重载符号**（`sq Cat.meow(...)`，0.2，
        # 见283.txt四.5）：_parse_func_decl的名字位置识别、_parse_func收尾
        # 改写符号条目（METHOD+extension标记、不发CALL ADD_METHOD）
        self._extension_method: bool = False
        # 类成员表（见开发疑问记录225二.3）：类名 -> {成员名: (是否静态, 是否方法)}。
        # "类名.成员 = 值;"的报错据此分流为"静态成员只读"与"实例成员请用this.成员"，
        # 而不是对两种成员给同一句文案。只登记本文件里定义的类：被导入的类其成员
        # 表不在符号类型表里（见_load_symbol），查不到时退回不区分静态性的通用文案。
        self._class_members: dict[str, dict[str, tuple[bool, bool]]] = {}
        # 本文件里各类的直接父类名（class X extends A, B {...} -> [A, B]）：
        # 查成员表时沿继承链上溯（父类可能由其它模块导入，那时名字查不到、
        # 该链在该处自然中断）
        self._class_parents: dict[str, list[str]] = {}
        # 类型别名（`using 别名 = 类型;`）的目标名：接收者写成别名时（如
        # `MyCounter.total = 9;`）据此解析到真正的类，再查类成员表
        # （见__class_member_info）
        self._type_alias_targets: dict[str, str] = {}
        self._logger: Logger = Logger(f"Parser[0]")
        self._tasks: list[list[str]] = []
        self._static_libs_to_link: list[str] = []
        self._dynamic_libs_to_link: list[str] = []
        self._expr_count: int = 0
        self._expr_tokens: list[list[Token]] = []
        # 本解析器实例当前持有的缓存文件解析锁（缓存路径，不含后缀）。
        # 读取被导入模块的缓存时需要在同一把锁内进行（见开发疑问记录128），
        # 据此避免对自身已持有的锁重复加锁而死等。
        self._held_locks: set[str] = set()
        # 当前所在的花括号块层数（函数体为1，函数体内的嵌套块为2及以上）。
        # 用于标记"声明位于嵌套块（其C声明因此处在嵌套的C作用域中）"的变量：
        # 这类变量在C层的名字必须唯一，否则兄弟块中的同名声明在函数体作用域
        # 提升时会互相冲突（见开发疑问记录197二.3）。
        self._block_depth: int = 0
        # 当前解析阶梯的嵌套层数（见frontend.utils.count_nesting与开发疑问记录
        # 212二.6）：解析入口清零，每进入一层括号/块加一、离开减一
        self._nesting_depth: int = 0

    @nesting_entry
    def parse(self, tokens: list[Token]) -> Optional[ParsingResult]:
        """
        解析记号流，返回解析结果。
        :param tokens: 记号列表。
        :return: 解析结果对象，失败返回None。
        """
        self._tasks.clear()
        self._expr_tokens.clear()
        self._symbol_types.clear()
        self._class_members.clear()
        self._class_parents.clear()
        self._type_alias_targets.clear()
        self._imports = {}
        # 通配导入的裸名来源表必须随本次解析清空：解析器实例在线程池中复用，
        # 残留的上一文件记录会让本文件第二个通配导入误判为"不同来源的歧义"
        self._wildcard_imports.clear()
        # 同理：模块导入的类裸名表也按文件清空（解析器实例复用）
        self._module_import_bare.clear()
        self._import_module_paths.clear()
        self._imported_names.clear()
        self._loaded_entries.clear()
        self._load_tokens(tokens)
        self._move_to_first_token()
        command: list[str] = []
        symbol: list[str] = []
        is_error: bool = False
        while self._match_types(["_BLANK", "_COMMENT"]):
            self._next()
        while self._starts_import_line():
            last_task_count: int = len(self._tasks)
            result = self._parse_import_line()
            if result is None and len(self._tasks) - last_task_count == 0:
                is_error = True
                self._handle_error_from_import()
            elif result is not None:
                command += result[0]
                symbol += result[1]
        # 隐式导入异常模块与函数模块（见开发疑问记录205一.3(b)与206一.2）：
        # 用户未导入时注入，使(as T)的向下转换、函数类型的声明与转换都无须显式导入。
        # 隐式类型的提供者模块（即IMPLICIT_IMPORT_MODULES里的模块）自身不注入，
        # 见__is_implicit_import_provider
        if not self.__is_implicit_import_provider():
            for implicit_module in IMPLICIT_IMPORT_MODULES:
                implicit_import: Optional[tuple[list[str], list[str]]] = \
                    self.__load_implicit_import(implicit_module)
                if implicit_import is not None:
                    command += implicit_import[0]
                    symbol += implicit_import[1]
                if len(self._tasks) > 0:
                    # 该模块尚未解析：本文件重新入队，待其符号表就绪后再注入
                    # （与_parse_import同理，见开发疑问记录205一.3(b)）
                    break
        if len(self._tasks) > 0:
            self._tasks.insert(0, ["violac", "parse", self._src_info.path])
            return None
        while not self._match_type("_EOF"):
            result = self._parse_def()
            if result is None:
                is_error = True
                self._handle_error()
            else:
                command += result[0]
                symbol += result[1]
        if is_error:
            return None
        return ParsingResult(command, symbol, self._expr_tokens, True, self._imports)
    
    def parse_from_file(self, file_path: str, src_path: str = "") -> Optional[ParsingResult]:
        """
        从文件中读取记号流并进行解析。
        注意：调用方需自行管理文件解析锁（见parse_to_file）。
        :param file_path: 缓存文件路径。
        :param src_path: 源文件路径，如果为空则使用缓存文件路径。
        :return: 解析结果对象，失败或需要其他任务时返回None。
        """
        file_path = os.path.abspath(file_path)
        self._tasks.clear()
        src_path = src_path if src_path else file_path
        if not _cache_is_fresh(file_path + TOKEN_POSTFIX, src_path):
            # 记号缓存不存在或比源文件旧：重新词法分析（原先只检查"记号缓存存在"，
            # 源文件改动后仍读旧记号，编译出的程序与源文件不符；lexer自己那套
            # "源文件比缓存新就重词法"的判据因任务不会被安排而形同虚设）
            self._add_task(["violac", "lex", src_path])
            return None
        if _cache_is_fresh(file_path + SYMBOL_TABLE_POSTFIX, src_path):
            # 已解析过且源文件未更新，直接复用已有结果。
            # 被导入的模块同样需要编译：从导入缓存恢复模块路径并记录，
            # 由parse_to_file安排其run-vm任务（输出已是最新时会被跳过）
            #
            # 缓存文件仍可能在"判据成立"与"实际读取"之间消失或内容不完整
            # （同一工作区上的并发编译进程、--clear-cache正在清空缓存目录，
            # 见开发疑问记录211五.16）：此时按"缓存未命中"处理，落到下面
            # 重新解析（记号流还在，不必重新词法），而不是抛FileNotFoundError
            # 把整次编译以内部错误打断、丢掉真正的报错正文
            result = ParsingResult.try_read(file_path)
            if result is not None and self._record_import_module_paths(
                    file_path, src_path, result.imports):
                return result
            if not note_cache_rebuild_attempt("parse", file_path + SYMBOL_TABLE_POSTFIX):
                # 重建多次仍读不到缓存（如写出被拒、磁盘故障）：报出真正的错误
                # 正文，而不是在"重建→又读不到"之间无限循环
                # （见note_cache_rebuild_attempt）
                self._raise(f"Cannot read the parse cache of {src_path}; "
                            f"delete the cache directory (--clear-cache) and try again")
                return None
            self._logger.debug(f"Parse cache of {file_path} is not available, parsing it again")
        tokens: Optional[list[Token]] = TokenStreamIO.try_read(file_path + TOKEN_POSTFIX)
        if tokens is None:
            # 记号缓存也在读的一瞬间消失/内容不完整：重新词法分析（有界重试）
            if not note_cache_rebuild_attempt("lex", file_path + TOKEN_POSTFIX):
                self._raise(f"Cannot read the token cache of {src_path}; "
                            f"delete the cache directory (--clear-cache) and try again")
                return None
            self._add_task(["violac", "lex", src_path])
            return None
        result = self.parse(tokens)
        # .vlasymt供并发解析器读取。parse返回None表示本模块仍在等待导入依赖
        # 或已有语法错误；此时_symbol_types只是已解析前缀，不能以“比源文件新”的
        # 缓存形式发布。否则另一个解析器可能先读到这份半成品类型表，稍后再读到
        # 依赖模块完整的.vlasymtab，于是写出摘要完全有效、但缺少某些module.member
        # 导入映射的.vlaimports（T73：并行冷编译偶发`Module viola.os is not imported`）。
        # 只在整份文件解析成功且没有错误时提交类型列表；解析等待时由parse_to_file
        # 重排任务，依赖就绪后的完整解析会负责生成它。
        if result is not None and self._error_count == 0:
            self._dump_symbol_type_list(file_path, src_path)
            self._invalidate_expr_command_cache(file_path)
        return result

    def _invalidate_expr_command_cache(self, file_path: str) -> None:
        """删除由全局命令流派生的表达式命令流缓存（.vlacmd）。

        全局命令流（.vlacmd0）刚按新记号重建时，上一轮编译留下的表达式命令流
        随之失效——它是在**旧的**全局命令流上做表达式解析得到的。不删除的话，
        下一站（expression_parser.parse_expr_to_file）经ParsingResult.read会优先
        读到这份旧的.vlacmd（read优先取表达式命令流，存在时即认为已解析过表达式），
        于是没有任何RAW记号需要重新解析，旧表达式被原样写回：源文件的改动在
        表达式里丢失（实测print("BBB")仍生成"AAA"，见开发疑问记录210主会话报告）。

        调用方（parse_to_file）持有该缓存文件的解析锁，而表达式解析器用的是同一
        把锁，故此处删除不会与正在读取该文件的表达式解析器并发。
        :param file_path: 缓存路径（不含后缀）。
        """
        try:
            os.remove(file_path + COMMAND_POSTFIX)
        except OSError:
            # 本来就不存在（首次编译）或正被占用：后续读取会按"文件不在"处理
            pass

    def parse_to_file(self, file_path: str, thread_index: int = 0) -> TaskResult:
        """
        解析文件并将结果写入缓存。
        :param file_path: 源文件路径。
        :param thread_index: 线程索引。
        :return: 任务结果。
        """
        self._logger: Logger = Logger(f"Parser[{thread_index}]")
        file_abs_path = os.path.abspath(file_path)
        cache_file_path = get_cache_path(self._workspace, file_abs_path)
        self._src_info: SourceInfo = SourceInfo(file_abs_path)
        self._logger.info(f"Start parsing {file_path}")
        # 解析器实例在线程池中复用，防止上一次解析的记录残留
        self._import_module_paths.clear()
        self._imported_names.clear()
        self._error_count = 0
        if not self._set_file_lock(cache_file_path):
            # 该文件正在被其他线程解析，重新入队等待
            self._logger.debug("File is being parsed by another thread")
            return TaskResult(TaskResultState.DELAYED, [["violac", "parse", file_path]])
        self._held_locks.add(cache_file_path)
        try:
            result = self.parse_from_file(cache_file_path, file_abs_path)
            if result is not None and self._error_count > 0:
                # 本次解析已报出错误（_raise）：结果里对应位置是残缺的，不再
                # 进入后端。后端在此残缺结果上会再报出与真实原因无关的错误
                # （见_error_count与开发疑问记录202二.2）
                self._logger.error(f"Failed to parse {file_path}")
                return TaskResult(TaskResultState.FAILURE)
            if result is None:
                if len(self._tasks) == 0:
                    self._logger.error(f"Failed to parse {file_path}")
                else:
                    self._logger.debug("Required some other modules")
            else:
                self._logger.info(f"Successfully parsed {file_path}")
            if result is not None:
                result.write(cache_file_path, file_abs_path, self._workspace)
                # 本模块的解析已成功：清零它的重排计数（见note_rebuild_cycle）
                clear_rebuild_cycles("parse", cache_file_path)
                data: list[list[str]] = [["violac", "parse-expr", file_path]]
                # 导入的模块（缓存命中，未走自身任务链）也需要被编译，
                # 安排其run-vm任务（输出已是最新时会被_skip检查跳过）
                for module_src in self._import_module_paths:
                    data.append(["violac", "run-vm", module_src])
                return TaskResult(TaskResultState.SUCCESS, data)
            elif len(self._tasks) > 0:
                # 本模块尚未解析完（还要先解析导入的模块）：重新入队等待。等待
                # 必须是有限次——工作区缓存目录被并发进程反复清空时，"重建→又
                # 被删"会永不收敛（见note_rebuild_cycle与开发疑问记录211五.16）
                if not note_rebuild_cycle("parse", cache_file_path):
                    self._raise(f"Cannot make progress on {file_abs_path}: its parse cache "
                                f"has been rebuilt {MAX_REBUILD_CYCLES} times and still "
                                f"requires other modules; the workspace cache directory "
                                f"is probably being changed concurrently (--clear-cache "
                                f"by another process), or a source file's timestamp is "
                                f"always newer than its cache (check the file timestamps "
                                f"/ system clock). A circular import (two modules importing "
                                f"each other) also produces this symptom: check the import "
                                f"graph; the language requires imports to form a DAG. "
                                f"Retry the compile, or give each compiler "
                                f"process its own workspace cache.")
                    return TaskResult(TaskResultState.FAILURE)
                return TaskResult(TaskResultState.DELAYED, self._tasks)
            return TaskResult(TaskResultState.FAILURE)
        finally:
            self._held_locks.discard(cache_file_path)
            self._remove_file_lock(cache_file_path)

    def _add_parsing_slice(self, expr_tokens: list[Token]) -> str:
        """
        添加表达式切片到表达式列表，并返回其RAW引用。
        :param expr_tokens: 表达式的记号列表。
        :return: RAW命令字符串。
        """
        if self._in_static_method:
            # 静态方法的方法体里不能出现`this`（见开发疑问记录243五·13）：
            # 静态方法没有接收者，`this`在其体内无处可取。这里的检查点选在
            # **记录表达式切片**处——表达式由GlobalParser记成记号切片、稍后由
            # ExprParser在**没有方法上下文**的情况下解析（那时无从知道所属方法
            # 是否静态），而本方法在第3089行设置的标记仍在作用域内，且拿得到
            # 记号自身的源位置。改前`this.成员`一路解析成`_this->成员`，直到
            # C阶段才报`use of undeclared identifier '_this'`。
            for token in expr_tokens:
                if "THIS" in token.type:
                    self._src_info.set_loc(*token.src_info.location_tuple)
                    self._src_info.set_text(token.src_info.src_text)
                    self._raise("'this' can not be used in a static method: a static method has "
                                "no receiver (make the method non-static, or take the object as "
                                "a parameter).")
                    break
        elif self._in_constructor:
            # 构造函数的方法体里`this`只能出现在**成员赋值的左边**（见开发疑问
            # 记录244二.6的答复"可以给出报错"）：与上一分支同一检查点（表达式
            # 切片记录处）。赋值目标不走表达式切片（`this.成员`由_parse_id_list
            # 按标识符列表解析），故`this.成员 = 值;`不受影响；读成员、调用方法、
            # 取方法值等把`this`当值用的写法在此报出（改前要等到C阶段报
            # `use of undeclared identifier '_this'`，见手册"`this`作为值在构造
            # 函数里不可用"一节）
            for token in expr_tokens:
                if "THIS" in token.type:
                    self._src_info.set_loc(*token.src_info.location_tuple)
                    self._src_info.set_text(token.src_info.src_text)
                    self._raise("'this' can not be used as a value in a constructor: it is only "
                                "allowed on the left of a member assignment ('this.member = value;'). "
                                "Initialize members one by one, and call other methods after the "
                                "object is constructed.")
                    break
        self._expr_tokens.append(expr_tokens)
        # RAW里的位置取**切片首记号**的位置：部分调用方在收集完切片后已经把游标
        # 移到了结束符之后（如_parse_property先`_next()`越过分号再记切片），此时
        # self._src_info指向下一个成员甚至类的`}`，表达式里的错误会指到与出错
        # 表达式无关的位置（实测"写在类体最后的静态属性初值"RAW位置是类体右花
        # 括号8:1）。切片为空（理论上不出现）时退回当前位置。
        location: str = expr_tokens[0].src_info.location if len(expr_tokens) > 0 \
            else self._src_info.location
        return f"RAW {len(self._expr_tokens) - 1} {location} {''.join([token.text for token in expr_tokens]).replace('\n', ' ').replace('\t', ' ')}"

    def _add_task(self, task_command: list[str]) -> None:
        """
        添加一个待执行的任务。
        :param task_command: 任务命令列表。
        """
        self._tasks.append(task_command)

    def _back(self, steps: int = 1) -> None:
        """
        向后移动指定步数（跳过空白和注释）。
        :param steps: 移动步数。
        """
        for _ in range(steps):
            self._current -= 1
            self.__back_loc()
            while self._current >= 0 and self._get_current().type[0] in ["_COMMENT", "_BLANK"]:
                self._current -= 1
                self.__back_loc()

    def _back_to(self, pos: int) -> None:
        """
        向后移动到指定位置。
        :param pos: 目标位置。
        """
        while self._current > pos:
            self._current -= 1
            self.__back_loc()

    @staticmethod
    def _buffer_match_types(tokens: list[Token], types: list[str]) -> bool:
        """
        判断缓冲区中的记号类型是否与指定类型列表匹配。
        :param tokens: 记号缓冲区。
        :param types: 期望的类型列表。
        :return: 是否匹配。
        """
        if len(tokens) != len(types):
            return False
        for i, token in enumerate(tokens):
            if types[i] not in token.type:
                return False
        return True

    def _change_tokens(self, token: Token, start_pos: int, end_pos: int) -> None:
        """
        替换指定范围内的记号为新的记号（其余设为空白）。
        :param token: 新记号。
        :param start_pos: 起始位置。
        :param end_pos: 结束位置。
        """
        self._tokens[start_pos] = token
        self._tokens[start_pos + 1:end_pos] = [_BLANK_TOKEN] * (end_pos - start_pos - 1)
        
    @staticmethod
    def _check_file_lock(path: str) -> bool:
        """
        检查文件解析锁是否存在。
        :param path: 文件路径。
        :return: 是否存在锁文件。
        """
        return os.path.exists(path + PARSING_LOCK_POSTFIX)

    def _collect_until(self, end_token_type: list[str], track_nesting: bool = False) -> Optional[list[Token]]:
        """
        收集记号直到遇到指定类型的结束记号（跳过空白和注释）。
        :param end_token_type: 结束记号类型。
        :param track_nesting: 是否跟踪括号嵌套：为True时只有嵌套深度为0的结束记号
            才终止收集。形如`Marker m = Marker("default")`的默认实参中的右括号与
            形如`f(1, 2)`中的逗号因此不会提前终止收集（见开发疑问记录205）；
            对象更新块（`a => { [1] = 10; }`）内的分号同理（见开发疑问记录207五.6）。
        :return: 收集的记号列表。
        """
        tokens: list[Token] = []
        depth: int = 0
        # 未闭合的括号记号（track_nesting时）：记号在文件末尾耗尽时，用它报出
        # 到底缺哪个右括号、并指回对应的左括号（见开发疑问记录254五·255.11）
        open_tokens: list[Token] = []
        while self._current < self._tokens_num:
            token = self._get_current()
            token_type: str = token.type[0]
            if token_type in end_token_type and depth == 0:
                return tokens
            if track_nesting:
                if token_type in ("L_BRACKET", "L_SQUARE_BRACKET", "L_CURLY_BRACKET"):
                    depth += 1
                    open_tokens.append(token)
                elif token_type in ("R_BRACKET", "R_SQUARE_BRACKET", "R_CURLY_BRACKET"):
                    if depth > 0:
                        depth -= 1
                        if len(open_tokens) > 0:
                            open_tokens.pop()
            tokens.append(token)
            self._next_no_skip()
        # 记号耗尽（如语句末尾漏写`;`、块没有配对的`}`）：报出期望的结束记号，
        # 否则用户只看到"Unexpected EOF"而不知道缺了什么（见开发疑问记录207五.6）。
        # 若还有未闭合的左括号，问题不是"少写分号"而是那个括号没有配对：指回
        # 左括号并报缺的右括号；对象更新块（`=> {`）用与表达式解析器同一句文案
        # （见开发疑问记录254五·255.11）。
        if len(open_tokens) > 0:
            opener: Token = open_tokens[-1]
            expected_close: dict[str, str] = {
                "L_BRACKET": "')'", "L_SQUARE_BRACKET": "']'", "L_CURLY_BRACKET": "'}'"}
            line, col, _, _ = opener.src_info.location_tuple
            self._src_info.set_loc(line, col, line, col)
            # 在**完整**记号流里找左括号的前一个有效记号：语句收集可能从
            # `=>`之后才开始，tokens里看不到箭头本身
            opener_index: int = next(
                (i for i, t in enumerate(self._tokens) if t is opener), -1)
            previous_index: int = opener_index - 1
            while previous_index >= 0 and self._tokens[previous_index].type[0].startswith("_"):
                previous_index -= 1
            is_update_block: bool = opener.type[0] == "L_CURLY_BRACKET" and \
                previous_index >= 0 and self._tokens[previous_index].type[0] == "UPDATE"
            if is_update_block:
                self._raise(f"Unexpected end of expression: the object update block "
                            f"starting at line {line} col {col} has no matching '}}'")
            else:
                self._raise(f"Unexpected EOF: expected {expected_close[opener.type[0]]} "
                            f"(the '{opener.text}' at line {line} col {col} is not closed)")
            return None
        # 位置改取收集起点的记号：此时_src_info停在最后一个记号上（通常是文件末尾），
        # 按它报错等于"指到文件末尾"，与真正的问题（从这里开始的这段语句没有写完）
        # 无关，用户据此定位不到出错的语句（见开发疑问记录207五.6）
        start_line, start_col, _, _ = (
            tokens[0].src_info.location_tuple if len(tokens) > 0 else self._src_info.location_tuple
        )
        self._src_info.set_loc(start_line, start_col, start_line, start_col)
        self._raise(f"Unexpected EOF: expected {_expected_texts(end_token_type)}")
        return None

    def _dump_symbol_type_list(self, file_path: str, src_path: str) -> None:
        """
        将符号类型表写入文件。
        :param file_path: 文件路径（不含后缀）。
        """
        lines: list[str] = []
        for name, (t, type_args) in self._symbol_types.items():
            if "." in name:
                continue
            if name in self._imported_names:
                # 由import引入的符号不属于本模块，不写入符号类型表
                continue
            lines.append(f"{name}%{t}%{type_args}")
        # 原子写出（见开发疑问记录128）：读者即便未持锁，也不会读到写了一半的内容
        # 缓存文件的写出对"缓存目录刚被并发进程清空"容错（见utils.cache_io）
        symbol_types_path: str = file_path + SYMBOL_TYPE_POSTFIX
        if write_text_atomic_resilient(symbol_types_path, "\n".join(lines)):
            write_cache_dependency_fingerprint(symbol_types_path)

    @contextmanager
    def _cache_read_lock(self, cache_path: str, timeout: float = 30.0) -> Iterator[bool]:
        """
        在缓存文件的解析锁内读取该缓存。

        原先读侧只在读取前检查一次锁文件是否存在，随后直接读取缓存文件；
        而写侧在持锁状态下以"w"打开文件（先截断再写入），若写侧恰好在
        "读侧检查锁"与"读侧读取"之间取得锁并开始写入，读侧就会读到写了一半
        的内容——据其建立的导入映射不完整，最终在后端报"Type xxx not found"
        （见开发疑问记录128）。

        现在读侧与写侧共用同一把锁：读侧先取得锁（取得锁即说明当前没有写侧，
        因为写侧在锁内写出），读完释放；写侧的写出同时改为原子改名，二者
        共同保证读到的缓存始终是完整版本。

        超时（如进程异常退出留下陈旧锁文件，或写侧长时间持锁）后退化为直接
        读取——此时依赖原子写出保证内容完整，只是可能读到稍旧的版本，优于
        无限期等待。重入（本实例已持有该锁）不重复加锁。
        :param cache_path: 缓存路径（不含后缀）。
        :param timeout: 等待锁的最长时间（秒）。
        :return: 上下文管理器，产出是否成功取得了锁。
        """
        acquired: bool = False
        if cache_path not in self._held_locks:
            deadline: float = time.time() + timeout
            while True:
                if acquire_file_lock(cache_path):
                    acquired = True
                    break
                if time.time() >= deadline:
                    # 超时退化的目的是"不阻塞"，故日志本身不可用时也不应中断读取
                    try:
                        self._logger.warning(
                            f"Timeout waiting for the parsing lock of {cache_path}, reading cache directly")
                    except Exception:
                        pass
                    break
                time.sleep(0.02)
        try:
            yield acquired
        finally:
            if acquired:
                remove_file_lock(cache_path)

    @staticmethod
    def _filter_blank(tokens: list[Token]) -> list[Token]:
        """
        过滤掉空白和注释记号。
        :param tokens: 原始记号列表。
        :return: 过滤后的记号列表。
        """
        return [token for token in tokens if "_BLANK" not in token.type and "_COMMENT" not in token.type]
    
    def _record_import_module_paths(self, cache_file_path: str, src_path: str,
                                    imports: Optional[dict[str, str]] = None) -> bool:
        """
        从导入缓存（.vlaimports）恢复被导入模块的路径并记录，
        供parse_to_file安排其编译任务（模块解析命中缓存时使用）。
        :param cache_file_path: 缓存路径（不含后缀）。
        :param src_path: 该缓存对应的源文件路径。
        :return: 导入表完整、与符号表同代且新鲜时返回True；否则返回False并重建缓存。
        """
        imports_path: str = cache_file_path + IMPORTS_POSTFIX
        symbol_table_path: str = cache_file_path + SYMBOL_TABLE_POSTFIX
        if not _cache_is_fresh(imports_path, src_path):
            return False
        try:
            imports_mtime: float = os.path.getmtime(imports_path)
            symbol_table_mtime: float = os.path.getmtime(symbol_table_path)
        except OSError:
            return False
        # ParsingResult.write先写符号表、最后写导入表（同一解析代际）。导入表
        # 比符号表旧说明缓存文件集不完整，必须重解析，避免按空/旧映射编译。
        if imports_mtime < symbol_table_mtime:
            return False
        if imports is None:
            imports = read_import_cache(imports_path, symbol_table_path)
            if imports is None:
                return False
        root_paths: list[str] = self._root_paths()
        for value in imports.values():
            # 导入缓存的值是符号限定名（如viola.io.file），
            # 逐级截短以找到所属模块（直接检查文件存在性，
            # 不走_find_import以免对非模块名记录错误；大小写敏感，见开发疑问记录226二.9）
            parts: list[str] = value.split(".")
            while len(parts) > 0:
                module_rel = ".".join(parts).replace(".", os.sep) + ".vla"
                found = False
                for root_path in root_paths:
                    found_path: Optional[str] = find_module_source_path(root_path, module_rel)
                    if found_path is None:
                        continue
                    src_path: str = os.path.abspath(found_path)
                    if src_path not in self._import_module_paths:
                        self._import_module_paths.append(src_path)
                    found = True
                    break
                if found:
                    break
                parts = parts[:-1]
        return True

    def _module_source_exists(self, namespace: str) -> bool:
        """
        判断命名空间是否对应一个存在的.vla模块文件（不报错、不建任务）。

        用于识别以完整点分路径书写的模块引用（见开发疑问记录196原条目：
        第195条新增疑问3）；与_find_import不同，未找到时不产生任何错误。
        本方法对每个解析文件都会调用（识别完整点分路径的模块前缀），故结果
        按（工作区，命名空间）缓存：同一次编译中文件系统不变。

        模块名的比对**大小写敏感**（见开发疑问记录226二.9）：Windows上
        os.path.exists大小写不敏感，`wordcount`/`wordCount`/`WORDCOUNT`都会匹配
        wordCount.vla，于是"局部名是别的已存在模块名的大小写变体"时会把变量的
        属性访问误判成模块引用（`wordCount.toString()`报"Module wordCount is not
        imported"）。逐级比对目录项的原样名字即可与POSIX同一口径
        （见find_module_source_path）。
        :param namespace: 点分的命名空间。
        :return: 模块文件是否存在。
        """
        cache_key: tuple[str, str] = (self._workspace, namespace)
        cached: Optional[bool] = _MODULE_EXISTENCE_CACHE.get(cache_key)
        if cached is not None:
            return cached
        result: bool = self._module_source(namespace) is not None
        _MODULE_EXISTENCE_CACHE[cache_key] = result
        return result

    def _module_source(self, namespace: str) -> Optional[str]:
        """按大小写敏感的方式找namespace对应的模块源文件（不报错、不建任务）。

        返回的路径取自磁盘上的真实目录项名字（见find_module_source_path），
        故调用方拿到的路径大小写正确。
        :param namespace: 点分的命名空间。
        :return: 模块源文件路径；不存在时返回None。
        """
        module_rel: str = namespace.replace(".", os.sep) + ".vla"
        for root_path in self._root_paths():
            path: Optional[str] = find_module_source_path(root_path, module_rel)
            if path is not None:
                return path
        return None

    def _root_paths(self) -> list[str]:
        """模块查找的根目录列表：工作区，外加VIOLA_HOME的各项（见_find_import）。"""
        root_paths: list[str] = [self._workspace]
        if "VIOLA_HOME" in os.environ:
            root_paths += os.environ["VIOLA_HOME"].split(";" if os.name == "nt" else ":")
        return root_paths

    def _current_module_names(self) -> set[str]:
        """当前解析文件**自身**的模块名，见开发疑问记录225-1。

        模块名按工作区/VIOLA_HOME根目录解析（与_module_source_exists同一口径，
        含子模块的`a.b`写法），并补上文件名本身（`viola/os.vla`写`os.path`时
        也指自己）。集合里的名字取自源文件的绝对路径，故**大小写与磁盘一致**：
        模块名匹配自本轮（226二.9）起大小写敏感，`wordcount.vla`里的`WORDCOUNT`
        不再是本模块名（它与模块名只是大小写不同的另一个拼写，见_is_current_module_name）。

        用途：模块对自己的符号天然可见，`wordcount.vla`里不存在"未导入
        wordcount"这回事；而与本模块同名的形参/局部变量按手册"内层绑定优先"
        解析为变量。这两条都要求把本模块名从"完整点分路径未导入"的探测里排除，
        否则`wordCount.toString()`（形参wordCount）会被误判成模块引用
        （见_get_import_prefix）。
        """
        path: Optional[str] = getattr(self._src_info, "path", None)
        if not path:
            return set()
        abs_path: str = os.path.abspath(path)
        cached: Optional[set[str]] = _CURRENT_MODULE_NAMES_CACHE.get(abs_path)
        if cached is not None:
            return cached
        names: set[str] = set()
        for root_path in self._root_paths():
            try:
                rel: str = os.path.relpath(abs_path, os.path.abspath(root_path))
            except ValueError:
                # 不同盘符（Windows）等无法取相对路径的情形：跳过该根目录
                continue
            if rel != ".." and not rel.startswith(".." + os.sep) and rel.lower().endswith(".vla"):
                names.add(rel[:-len(".vla")].replace(os.sep, ".").replace("/", "."))
        names.add(os.path.splitext(os.path.basename(abs_path))[0])
        _CURRENT_MODULE_NAMES_CACHE[abs_path] = names
        return names

    def _is_current_module_name(self, namespace: str) -> bool:
        """`namespace`是否就是当前解析文件自身的模块名（见_current_module_names）。

        精确大小写比较（见开发疑问记录226二.9）：模块名匹配整条链都是大小写敏感的，
        本处若仍按小写比较，`wordcount.vla`里的`WORDCOUNT`会跳过"完整点分路径未导入"
        的报错路径，而_module_source_exists对`WORDCOUNT`是假——两条判据的口径必须一致。
        """
        return namespace in self._current_module_names()

    def _find_import(self, namespace: str) -> Optional[tuple[str, str, str, str]]:
        """
        根据命名空间寻找需要导入的模块位置。

        模块名的比对大小写敏感（见_module_source_exists与开发疑问记录226二.9）：
        Windows上`import WORDCOUNT;`原先会命中wordCount.vla，与POSIX不一致——
        导入一个拼写不同的模块应当报"Cannot find module"（大小写写错时用户看到
        的就是这条，而不是"导入了另一个模块"）。
        TODO: 增加对Viola元数据（viola.metadata）的格式与解析
        （header_path = os.path.join(root_path, namespace.replace(".", os.sep) + ".vlah")）。

        Args:
            namespace: 导入的命名空间。

        Returns:
            依次为目标的符号表路径、符号类型表路径、语法分析锁路径和源代码路径。
        """
        path: Optional[str] = self._module_source(namespace)
        if path is not None:
            # 缓存路径与lexer/parser的写入位置一致：
            # 工作区缓存目录 + 相对工作区的路径（库文件会解析到工作区之外）
            cache_path = get_cache_path(self._workspace, path)
            return cache_path + SYMBOL_TABLE_POSTFIX, cache_path + SYMBOL_TYPE_POSTFIX, \
                cache_path + PARSING_LOCK_POSTFIX, path
        self._raise(f"Cannot find module {namespace}")
        return None

    def _get_current(self) -> Token:
        """
        获取当前位置的记号。
        :return: 当前记号对象。
        """
        return self._tokens[self._current]

    def __skip_class_header_and_body(self) -> None:
        """类声明在头部报错时跳过它的类体（见开发疑问记录266二.8）。

        `static interface I { ... }`的static前缀在_parse_class最前面就被拒绝，
        游标停在该声明上；错误恢复只跳到下一个FN/SQ/CLASS/ENUM，类体里的
        `fn f(...);`因此被当成**顶层**定义再解析，末尾的`}`又被报一次
        `Unexpected token: }`（探针p_iface_static2）。这里先找到类体的左花括号
        （途中遇到_CLASS_HEADER_STOP_TYPES里的记号就停，不越界——该集合是"任何
        不可能出现在类头与`{`之间的记号"，见开发疑问记录269与73.txt二.11），
        再从它起按花括号配平、消费掉整个类体。与__skip_class_body_after_error
        同一用途，区别只是本函数从"头部尚未消费"的位置开始扫描。
        """
        while self._current < self._tokens_num:
            if self._match_type("L_CURLY_BRACKET"):
                break
            # 头部先遇到分号说明这个类根本没有类体（`class C::<>;`）：此后
            # 出现的`{`属于后续语句（如模块级对象更新式），不能当下一个类体吞掉。
            # 第268轮补：更新式/赋值/其它顶层定义前的`{`同样不是类体——畸形类
            # 没有类体又没写分号时（`class C`后直接是`v => {...};`），原先扫描
            # 会把更新式的`{...}`当类体吞掉（72.txt二.9的答复"尽可能收紧"）。
            # 第269轮起停止集合扩大到"任何不可能出现在类头与`{`之间的记号"
            # （73.txt二.11的答复"尽可能这么做"）：完整集合与例外说明见
            # _CLASS_HEADER_STOP_TYPES的注释。
            if len(_CLASS_HEADER_STOP_TYPES & set(self._get_current().type)) > 0:
                return
            self._next()
        if not self._match_type("L_CURLY_BRACKET"):
            return
        depth: int = 0
        index: int = self._current
        while index < self._tokens_num:
            token_type: tuple[str, ...] = self._tokens[index].type
            if "L_CURLY_BRACKET" in token_type:
                depth += 1
            elif "R_CURLY_BRACKET" in token_type:
                depth -= 1
                if depth == 0:
                    while self._current < index:
                        self._next()
                    if index < self._tokens_num:
                        self._next()
                    return
            index += 1
        while self._current < self._tokens_num:
            self._next()

    def __skip_import_line_after_error(self) -> None:
        """导入行报错后跳过本行剩余记号（见开发疑问记录266二.8）。

        `from m. import a;`的尾随点由_parse_name报出后，原先直接返回None；
        错误恢复（_handle_error_from_import）只跳到下一个IMPORT/FROM/FN/...，
        停在行内的`import`上，于是`import a`被当成一条新的导入语句解析、报出
        `Cannot find module a`（重复两次）——与真实原因（点号后没有标识符）
        无关的级联。这里把本行消费到分号（含分号）；没写分号时停在下一个顶层
        定义记号上，不吞掉后面的定义。
        """
        while self._current < self._tokens_num:
            if self._match_type("SEMICOLON"):
                self._next()
                return
            # 不在此停在IMPORT/FROM上：报错的这一行里往往就有一个`import`
            # （`from m. import a;`），停在它上面会让顶层循环把后半行当成新
            # 导入语句再解析一次——级联的正是这一步
            if self._match_types(["FN", "SQ", "CLASS", "ENUM"]):
                return
            self._next()

    def __skip_class_body_after_error(self, body_start: int) -> None:
        """类体里的成员解析报错后，跳过本类体剩余的记号（见开发疑问记录266二.8）。

        类体里某个成员报错时_parse_class_body原先直接返回None，游标停在出错
        成员的中途；parse的错误恢复（_handle_error）只跳到下一个FN/SQ/CLASS/
        ENUM，于是类体里稍后的构造函数/方法被当作**顶层定义**再解析一遍，报出
        与真实原因无关的级联（`auto x;`报错后，构造函数上的`-> (this)`被报
        `this is only allowed as the constructor return type.`，探针
        p_auto_field2）。这里从类体左花括号之后的位置重新按花括号配平扫描
        （嵌套的方法体一并计入），把本类体的右花括号连同其前的记号一起消费掉；
        本文件已记过错误（_error_count>0），解析结果不会进入后端，故跳过不影响
        其它诊断。**只在确实报过错时调用**：成员解析也可能因为"需要先解析导入
        的模块"返回None（self._tasks非空），那种情况必须保留记号、等重新入队
        后从头再解析。
        :param body_start: 类体左花括号之后第一个记号的下标。
        """
        depth: int = 1
        index: int = body_start
        while index < self._tokens_num:
            token_type: tuple[str, ...] = self._tokens[index].type
            if "L_CURLY_BRACKET" in token_type:
                depth += 1
            elif "R_CURLY_BRACKET" in token_type:
                depth -= 1
                if depth == 0:
                    break
            index += 1
        # 用_next推进（它跳过空白/注释并同步_src_info），停在类体的右花括号上，
        # 再前进一次越过它
        while self._current < index:
            self._next()
        if index < self._tokens_num:
            self._next()

    def _handle_error(self) -> None:
        """
        跳过错误记号直到下一个顶层定义（FN/SQ/CLASS/ENUM）。
        """
        while self._current < self._tokens_num:
            if self._match_types(["FN", "SQ", "CLASS", "ENUM"]):
                break
            self._next()

    def _handle_error_from_import(self) -> None:
        """
        跳过导入语句中的错误，直到下一个有效关键字。
        """
        while self._current < self._tokens_num:
            if self._match_types(["FN", "SQ", "CLASS", "ENUM", "IMPORT", "FROM"]):
                break
            self._next()

    def _load_symbol(self, namespace: str, to_load: Optional[list[str]] = None) -> Optional[list[str]]:
        """
        加载指定命名空间的符号表。
        :param namespace: 命名空间。
        :param to_load: 需要加载的符号列表，为None则加载全部。
        :return: 符号列表。
        """
        file_path = self._find_import(namespace)
        if file_path is None:
            return None
        symbol_table_path, _, parsing_lock_path, token_path = file_path
        # 与符号类型表同理，在解析锁内读取符号表（见开发疑问记录128）
        text_list: list[str] = []
        with self._cache_read_lock(parsing_lock_path[:-len(PARSING_LOCK_POSTFIX)]):
            # token_path是**被导入模块的源文件路径**（_find_import返回的第4项），
            # 符号表必须比它新：模块源文件改动后仍读旧符号表，本模块会按旧接口
            # 编译（原先只检查"符号表存在"，见_cache_is_fresh）
            if not _cache_is_fresh(symbol_table_path, token_path):
                self._add_task(["violac", "parse", token_path])
                return None
            # 模块缓存已存在：记录其源文件路径，解析成功后由parse_to_file
            # 安排run-vm任务，确保导入的模块也被编译（缓存命中的模块
            # 不会走其自身的parse→run-vm任务链）
            if token_path not in self._import_module_paths:
                self._import_module_paths.append(token_path)
            symbol_text: Optional[str] = read_text_or_none(symbol_table_path, COMPILER_PARAMS["encoding"])
            if symbol_text is None:
                # 符号表在判据成立与读取之间消失/读不出来（并发编译、--clear-cache，
                # 见开发疑问记录211五.16）：按"缓存未命中"重新解析该模块，
                # 而不是抛FileNotFoundError打断整次编译
                if not note_cache_rebuild_attempt("import-symbol", symbol_table_path):
                    self._raise(f"Cannot read the symbol table of {token_path}; "
                                f"delete the cache directory (--clear-cache) and try again")
                    return None
                self._logger.debug(f"Symbol table of {token_path} is not available, parsing it again")
                self._add_task(["violac", "parse", token_path])
                return None
            text_list = symbol_text.split("\n")
        # 符号表文件头部固定为三行：源路径、缓存目录、分隔符
        if len(text_list) > 2 and text_list[2].strip() == "---":
            text_list = text_list[3:]
        if to_load is None:
            return self._qualify_symbol_entries(text_list, namespace)
        load_all: bool = "*" in to_load
        # 点名导入的类外重载符号（`Class.method`/`Class.*`）命中的具体写名：
        # to_load下标 -> [定义模块书写形式的具体名...]。主循环结束后把通配/
        # 裸写的导入名替换为具体名——FROM_IMPORT的导入宏按具体名给出，与
        # 各扩展原型的导入守卫一致（见_load_symbol返回前的统一替换）
        dotted_rewrites: dict[int, list[str]] = {}
        current_line: int = 0
        total_lines: int = len(text_list)
        to_load_locations: list[int] = []
        # 符号名 -> 条目头所在行（按需加载签名中引用的同模块类型时使用）
        entry_locations: dict[str, int] = {}
        while current_line < total_lines:
            head: str = text_list[current_line].strip()
            head_line: int = current_line
            current_line += 1
            # 跳过空行与条目尾部的分隔符（函数条目尾部可能连续出现多个）
            if head in ["", "---"]:
                continue
            if current_line >= total_lines:
                break
            line: str = text_list[current_line].strip()
            entry_name: Optional[str] = None
            matched: bool = load_all
            # 记录头可能带位置（`FUNCTION 12:5:14:6`，见_record_head）：种类判别
            # 只取第一段
            head_type: str = head.split(" ")[0] if head != "" else head
            if head_type in ["BASE", "FUNC", "FUNCTION", "METHOD"]:
                entry_name = line.split(" ", 1)[0]
                matched = matched or entry_name in to_load
                if head_type == "METHOD" and not matched:
                    # 类外重载符号的**点名导入**（0.2，283.txt四.5；用户指示
                    # `from module import Class.method;`与`from module import
                    # Class.*;`）：条目行是"<类> <方法> extension [修饰符...]"
                    # ——只匹配extension条目（`Class.*`导入的是类外符号，不含
                    # 类的自身方法，后者由类自身的导入带入）。类名按**定义模块
                    # 的书写形式**记录（本模块类裸名、导入类限定名），而导入方
                    # 写的是自己看到的类名——裸名经导入映射补上限定后比对
                    # （`Cat.describe`对`cat.Cat describe`条目），条目类名是
                    # 裸名时按被导入模块命名空间补限定比对（`cat.Cat.describe`
                    # 对`Cat describe`条目）
                    name_line: list[str] = line.split(" ")
                    if len(name_line) > 2 and "extension" in name_line[2:]:
                        entry_cls: str = name_line[0]
                        entry_method: str = name_line[1]
                        for wanted_index, wanted in enumerate(to_load):
                            if "." not in wanted:
                                continue
                            written_cls: str
                            written_method: str
                            written_cls, _, written_method = wanted.rpartition(".")
                            if written_method != "*" and written_method != entry_method:
                                # `Class.*`对任意方法名命中；点名形式必须同方法名
                                continue
                            if entry_cls == written_cls:
                                # 条目类名与书写形式逐字一致（同模块扩展的裸名、
                                # 或导入方也写了定义模块的限定形式）
                                pass
                            elif "." not in entry_cls and \
                                    namespace + "." + entry_cls == written_cls:
                                # 条目类名是定义模块的裸名，导入方写了限定形式
                                pass
                            elif "." in written_cls:
                                # 导入方写了别的限定形式：不匹配（类的书写形式
                                # 编码其所属模块，乱写会在后端解析不到）
                                continue
                            else:
                                # 导入方裸写类名：经导入映射（from...import来的
                                # 类）或模块导入裸名表（`import m;`来的类）补
                                # 限定后比对
                                mapped_cls: Optional[str] = self._imports.get(written_cls)
                                if mapped_cls is not None:
                                    if entry_cls != mapped_cls:
                                        continue
                                else:
                                    bare_candidates: Optional[list[str]] = \
                                        self._module_import_bare.get(written_cls)
                                    if bare_candidates is None or entry_cls not in bare_candidates:
                                        continue
                            matched = True
                            # 通配的`Class.*`命中多个条目：具体写名（定义模块
                            # 的书写形式）逐条收集，主循环结束后统一替换
                            # （直接改写会吞掉后续同类的匹配）。同一名字表里
                            # 点名与通配并存时（`Cat.describe, Cat.*`）继续
                            # 扫描其余项，两者都要替换成具体名
                            concrete: str = f"{entry_cls}.{entry_method}"
                            dotted_rewrites.setdefault(wanted_index, []).append(concrete)
            elif head_type in ["CLASS", "ENUM", "TYPE_ALIAS"]:
                entry_name = line.split("%", 1)[0]
                matched = matched or entry_name in to_load
            elif head_type == "VAR":
                line_parts: list[str] = line.split("%")
                if len(line_parts) > 1:
                    # 变量条目的首行是"类型%名字[ 可见性修饰符]"（见
                    # _parse_decl_stmt的symbol与_qualify_symbol_entry）：按需
                    # 加载的匹配要用空格前的**名字**。原先整段（如"a public"）
                    # 与to_load里的"a"比较恒不相等，`from helper import a;`
                    # （a是模块级public变量）因而一个条目都不加载，后端报
                    # `Name helper.a is not defined.`；`import helper`后按限定名
                    # 访问与`from helper import *`都不受影响（探针agV/tmp7，
                    # 见开发疑问记录265五·D52）。
                    entry_name = line_parts[1].split(" ")[0]
                matched = matched or (entry_name is not None and entry_name in to_load)
            else:
                self._logger.warning(f"Unknown symbol table head: {head}")
            if entry_name is not None and entry_name not in entry_locations:
                entry_locations[entry_name] = head_line
            if matched:
                to_load_locations.append(head_line)
            while current_line < total_lines and text_list[current_line].strip() != "---":
                current_line += 1
        # 把点名导入里命中的类外重载符号名替换为具体写名（定义模块的书写形式，
        # 如`Cat.*`->`cat.Cat.describe cat.Cat.legsPlus`）：FROM_IMPORT定义按
        # 这些名字生成导入宏（`_VIOLA_IMPORT_模块$cat$Cat$describe`），与各扩展
        # 原型的导入守卫（SqDef._import_name）逐字一致。没命中的名字保持原样
        # ——扩展不存在时方法条目不会被加载，调用点按"类没有这个方法"报出
        for rewrite_index in sorted(dotted_rewrites):
            to_load[rewrite_index:rewrite_index + 1] = dotted_rewrites[rewrite_index]
        # 收集模块自身定义的类型名（用于条目中的类型限定）
        module_type_names: set[str] = set()
        _, symbol_types_path, _, _ = file_path
        # 符号类型表在读取的一瞬间消失/读不出来时按"没有该表"处理（与文件本就不
        # 存在同一语义，见上）：它只影响条目中类型的模块限定，读不到时的降级
        # 与既有行为一致（见开发疑问记录211五.16）
        symbol_type_lines: Optional[list[str]] = read_lines_or_none(symbol_types_path, COMPILER_PARAMS["encoding"]) \
            if os.path.exists(symbol_types_path) else None
        if symbol_type_lines is not None:
            for text in symbol_type_lines:
                text = text.strip()
                if "%" in text:
                    name_parts: list[str] = text.split("%")
                    bare_name: str = name_parts[0].split(".")[-1]
                    if len(name_parts) > 1 and name_parts[1] in ("CLASS", "TYPE_ALIAS", "ENUM"):
                        module_type_names.add(bare_name)
        # 被导入符号签名中引用的同模块类型一并加载（见开发疑问记录165）：
        # from...import只加载被点名的符号，若其签名引用了同模块的其他类型
        # （如fn libMake() -> (LibInt result)中的LibInt），后端解析签名时会报
        # "Type ... not found"。此处沿“签名引用的同模块类型”迭代到不动点：
        # 不加载其他模块，也不拉入未被引用的同模块符号
        selected: set[int] = set(to_load_locations)
        scan_cursor: int = 0
        while scan_cursor < len(to_load_locations):
            for loc in to_load_locations[scan_cursor:]:
                head: str = text_list[loc].strip()
                entry: list[str] = []
                cursor: int = loc + 1
                while cursor < total_lines and text_list[cursor].strip() != "---":
                    entry.append(text_list[cursor])
                    cursor += 1
                # 种类判别只取头行第一段（记录头可能带位置，见_record_head）
                for type_text in GlobalParser._entry_type_names(head.split(" ")[0], entry):
                    # 类型写法可能是复合类型（`Inner[]`、`(Inner, int)`、
                    # `Box::<Inner>`、`(int) -> (Inner)`）：必须从中提取出
                    # 属于被导入模块的类型名，整串比较会漏掉元素/成员/实参里的
                    # 同模块类型（见D4：Inner[]与Inner不相等，按名导入Outer后
                    # 其成员类型Inner未加载，后端报Type Inner[] not found）
                    for type_name in GlobalParser._module_type_references(type_text, module_type_names):
                        referenced_loc: Optional[int] = entry_locations.get(type_name)
                        if referenced_loc is None or referenced_loc in selected:
                            continue
                        selected.add(referenced_loc)
                        to_load_locations.append(referenced_loc)
            scan_cursor = len(to_load_locations)
        # 按条目在模块中的顺序输出：类型的声明可能先于引用它的符号，
        # 后端按顺序读回条目，顺序颠倒时类型尚未注册
        to_load_locations.sort()
        symbols: list[str] = []
        for loc in to_load_locations:
            head: str = text_list[loc].strip()
            # 记录头带的位置指被导入模块的源文件（见_record_head），写进本模块的
            # 符号表时会让报错指向本模块的源文件里的无关行，故只保留种类名
            head_type: str = head.split(" ")[0]
            entry: list[str] = []
            cursor: int = loc + 1
            while text_list[cursor].strip() != "---":
                entry.append(text_list[cursor])
                cursor += 1
            # from...import的符号同样需要模块命名空间限定，
            # 否则后端会以导入方模块的命名空间注册符号
            qualified: list[str] = GlobalParser._qualify_symbol_entry(
                head_type, entry, namespace, module_type_names)
            # 同一模块同时以import与from...import导入时（手册给出的两种形式），
            # 同一符号会产生内容相同的重复条目：后端读回时以"Function ... already
            # exists"拒绝非原生函数的重复声明（见开发疑问记录162），故此处只保留
            # 首份。条目正文相同才是重复导入：同一模块内的重名定义仍会因条目内容
            # 不同而照常报出
            if not self._add_loaded_entry(head_type, qualified):
                continue
            symbols.extend([head_type] + qualified + ["---"])
        return symbols

    def _add_loaded_entry(self, head: str, entry: list[str]) -> bool:
        """
        登记一个已加载的符号条目。
        :param head: 条目头（FUNCTION/METHOD/VAR/CLASS等）。
        :param entry: 限定后的条目内容。
        :return: 是否为首次加载（同一模块的重复导入只保留首份）。
        """
        text: str = head + "\n" + "\n".join(entry)
        if text in self._loaded_entries:
            return False
        self._loaded_entries.add(text)
        return True

    @staticmethod
    def _qualify_type_name(type_name: str, namespace: str, module_type_names: set[str],
                           generic_names: Optional[set[str]] = None) -> str:
        """
        将复合类型写法中属于导入模块的每个类型名加上模块命名空间限定。
        限定名中点号后的标识符不改写；当前函数/类的泛型参数也不改写，
        因为它们会遮蔽同名的模块类型。
        :param type_name: 类型写法（可为数组、元组、泛型或函数类型）。
        :param namespace: 模块命名空间。
        :param module_type_names: 模块自身定义的类型名集合。
        :param generic_names: 当前声明的泛型参数名集合。
        :return: 限定后的类型名。
        """
        if type_name == "" or len(module_type_names) == 0:
            return type_name
        if any(namespace == prefix or namespace.startswith(prefix + ".")
               for prefix in _MODULE_TYPE_NAMESPACES_WITHOUT_IMPORT):
            return type_name
        shadowed_names: set[str] = generic_names if generic_names is not None else set()
        qualified: list[str] = []
        index: int = 0
        while index < len(type_name):
            ch: str = type_name[index]
            if ch.isalpha() or ch == "_":
                start: int = index
                index += 1
                while index < len(type_name) and (type_name[index].isalnum()
                                                    or type_name[index] in "_$"):
                    index += 1
                name: str = type_name[start:index]
                is_part_of_qualified_name: bool = (
                    (start > 0 and type_name[start - 1] == ".")
                    or (index < len(type_name) and type_name[index] == ".")
                )
                is_module_type: bool = (
                    name in module_type_names
                    and name not in shadowed_names
                    and not is_part_of_qualified_name
                )
                qualified.append(f"{namespace}.{name}" if is_module_type else name)
                continue
            qualified.append(ch)
            index += 1
        return "".join(qualified)

    @staticmethod
    def _entry_type_names(head: str, entry: list[str]) -> list[str]:
        """提取符号条目中引用的类型名（用于加载签名中引用的同模块类型）。

        位置与_qualify_symbol_entry做模块限定的位置一致：函数的参数行/返回行中的
        类型位、类的父类与属性类型、VAR的类型、类型别名的目标类型、枚举的基于类型
        （见开发疑问记录165）。
        :param head: 条目头（FUNCTION/METHOD/VAR/CLASS/TYPE_ALIAS/ENUM）。
        :param entry: 条目内容（不含条目头与尾部分隔符）。
        :return: 条目中引用的类型名列表。
        """
        if not entry:
            return []
        names: list[str] = []
        if head in ["FUNC", "FUNCTION", "METHOD"]:
            for line in entry[1:]:
                if "%" not in line:
                    continue
                names.extend(line.split("%")[::2])
        elif head == "VAR":
            for line in entry:
                parts: list[str] = line.split("%")
                if len(parts) > 1:
                    names.append(parts[0])
        elif head in ["TYPE_ALIAS", "ENUM"]:
            parts: list[str] = entry[0].split(" ")[0].split("%")
            if len(parts) > 1:
                names.append(parts[1])
        elif head == "CLASS":
            parts: list[str] = entry[0].split(" ")[0].split("%")
            if len(parts) > 1:
                names.extend(parts[1].split("!"))
            for line in entry[1:]:
                line = line.strip()
                if line == "END CLASS":
                    break
                line_parts: list[str] = line.split(" ")
                if len(line_parts) > 1 and ":" in line_parts[0] and "%" in line_parts[1]:
                    names.append(line_parts[1].split("%")[0])
        return list(filter(lambda name: name != "", names))

    @staticmethod
    def _module_type_references(type_text: str, module_type_names: set[str]) -> list[str]:
        """从一处类型写法中提取**属于被导入模块**的类型名（见D4）。

        `_entry_type_names`给出的是签名里的类型原文，可能是复合类型：
        `Inner[]`、`Inner[][]`、`(Inner, int)`、`(int) -> (Inner)`、
        `Box::<Inner>`。改前拿整串与模块自身的类型名集合比较，`Inner[]`必然
        匹配不上`Inner`——按名导入`Outer`时，其成员/构造形参引用的同模块类
        `Inner`因此没有被一并加载，后端在解析`Outer`布局时报
        `Type Inner[] not found`（且位置落在文件末尾之后，见D4）。

        这里按标识符切分：`$`参与标识符（避免把内部C名`viola$lang$int32`
        拆出`viola`/`int32`误匹配），紧跟`.`之后的标识符属于其它模块的限定名
        （如`othermod.Foo`里的`Foo`）跳过；其余标识符与模块自身类型名逐个
        比对。限定名链的首段与后续段都跳过（避免它恰好与本模块类型同名）。
        返回去重后的名字列表（顺序按出现顺序）。
        """
        if type_text == "" or len(module_type_names) == 0:
            return []
        result: list[str] = []
        text: str = type_text
        index: int = 0
        length: int = len(text)
        while index < length:
            ch: str = text[index]
            if ch.isalpha() or ch == "_":
                start: int = index
                index += 1
                while index < length and (text[index].isalnum() or text[index] in "_$"):
                    index += 1
                name: str = text[start:index]
                if (start > 0 and text[start - 1] == ".") or \
                        (index < length and text[index] == "."):
                    # 点号限定名的所有部分都不属于被导入模块：既跳过
                    # `othermod.Foo`的Foo，也跳过可能与本地类型同名的othermod。
                    continue
                if name in module_type_names and name not in result:
                    result.append(name)
                continue
            index += 1
        return result

    @staticmethod
    def _qualify_symbol_entry(head: str, entry: list[str], namespace: str,
                              module_type_names: set[str]) -> list[str]:
        """
        对导入模块的单个符号条目做模块命名空间限定，供 `import X;` 使用。
        :param head: 条目头（FUNCTION/METHOD/VAR/CLASS等）。
        :param entry: 条目内容（不含条目头与尾部分隔符）。
        :param namespace: 模块命名空间。
        :param module_type_names: 模块自身定义的类型名集合。
        :return: 限定后的条目内容。
        """
        if not entry:
            return []
        result: list[str] = entry.copy()
        generic_names: set[str] = set()
        if head in ["FUNC", "FUNCTION", "METHOD"] and len(result) > 1:
            generic_names = set(result[1].split())
        elif head == "CLASS" and len(result) > 1:
            generic_names = set(result[1].split())
        if head in ["FUNC", "FUNCTION", "METHOD"]:
            # 名称行：函数名或"类名 方法名"（后接修饰符）
            name_parts: list[str] = result[0].split(" ")
            if "." not in name_parts[0]:
                # 未限定的名称属于被导入模块自身，加上其命名空间限定；
                # 已含点号的名称是该模块导入的其他模块符号，保持原限定
                name_parts[0] = namespace + "." + name_parts[0]
            # 类外重载符号（0.2，extension标记）：方法名同样补上定义模块
            # （=被导入模块）限定——读侧据此区分"同一扩展经不同导入路径
            # 重复读入"（同键跳过）与"两个不同定义模块的同签名扩展"
            # （ClassName.add_method报冲突）。类名不动：它按自己的来源模块
            # 限定（本模块类由上一行补、导入类已带点保持）
            if head == "METHOD" and len(name_parts) > 1 and "extension" in name_parts[2:] \
                    and "." not in name_parts[1]:
                name_parts[1] = namespace + "." + name_parts[1]
            result[0] = " ".join(name_parts)
            # 参数行与返回行中的类型名（%分隔的偶数位）
            for i in range(1, len(result)):
                if "%" not in result[i]:
                    continue
                segments: list[str] = result[i].split("%")
                for j in range(0, len(segments), 2):
                    segments[j] = GlobalParser._qualify_type_name(
                        segments[j], namespace, module_type_names, generic_names)
                result[i] = "%".join(segments)
        elif head == "VAR":
            for i in range(len(result)):
                parts: list[str] = result[i].split("%")
                if len(parts) > 1:
                    parts[0] = GlobalParser._qualify_type_name(parts[0], namespace, module_type_names)
                    if "." not in parts[1]:
                        parts[1] = namespace + "." + parts[1]
                    result[i] = "%".join(parts)
        elif head == "TYPE_ALIAS":
            # 名称行：别名%被别名的类型（后接修饰符）。两者都按需做模块限定：
            # 别名属于被导入模块自身，被别名的类型若也在该模块中定义则同样限定
            name_line: list[str] = result[0].split(" ")
            alias_target: list[str] = name_line[0].split("%")
            if "." not in alias_target[0]:
                alias_target[0] = namespace + "." + alias_target[0]
            if len(alias_target) > 1:
                alias_target[1] = GlobalParser._qualify_type_name(
                    alias_target[1], namespace, module_type_names)
            name_line[0] = "%".join(alias_target)
            result[0] = " ".join(name_line)
        elif head == "ENUM":
            # 名称行：枚举名%基于类型（后接修饰符）。与类型别名同理：枚举名属于
            # 被导入模块自身，基于类型若也在该模块中定义则同样限定
            name_line: list[str] = result[0].split(" ")
            enum_parts: list[str] = name_line[0].split("%")
            if "." not in enum_parts[0]:
                enum_parts[0] = namespace + "." + enum_parts[0]
            if len(enum_parts) > 1:
                enum_parts[1] = GlobalParser._qualify_type_name(
                    enum_parts[1], namespace, module_type_names)
            name_line[0] = "%".join(enum_parts)
            result[0] = " ".join(name_line)
        elif head == "CLASS":
            # 名称行：类名%父类名（后接修饰符）
            name_line: list[str] = result[0].split(" ")
            cls_parent: list[str] = name_line[0].split("%")
            if "." not in cls_parent[0]:
                cls_parent[0] = namespace + "." + cls_parent[0]
            if len(cls_parent) > 1:
                cls_parent[1] = GlobalParser._qualify_type_name(
                    cls_parent[1], namespace, module_type_names, generic_names)
            name_line[0] = "%".join(cls_parent)
            result[0] = " ".join(name_line)
            # 属性行：<位置> 类型%名称 [修饰符]（泛型行不含位置标记，跳过）
            for i in range(1, len(result)):
                line: str = result[i].strip()
                if line == "END CLASS":
                    break
                parts = line.split(" ")
                if len(parts) > 1 and ":" in parts[0] and "%" in parts[1]:
                    type_parts: list[str] = parts[1].split("%")
                    type_parts[0] = GlobalParser._qualify_type_name(
                        type_parts[0], namespace, module_type_names, generic_names)
                    parts[1] = "%".join(type_parts)
                    result[i] = " ".join(parts)
        return result

    def _qualify_symbol_entries(self, text_list: list[str], namespace: str) -> list[str]:
        """
        为导入模块的符号表条目添加模块命名空间限定，供 `import X;` 使用。
        :param text_list: 模块符号表条目（已去除文件头）。
        :param namespace: 模块命名空间。
        :return: 限定后的符号条目列表。
        """
        file_path = self._find_import(namespace)
        if file_path is None:
            return []
        _, symbol_types_path, _, _ = file_path
        module_type_names: set[str] = set()
        # 符号类型表读不到时按"没有该表"处理（与文件本就不存在同一语义，
        # 见开发疑问记录211五.16）
        symbol_type_lines: Optional[list[str]] = read_lines_or_none(symbol_types_path, COMPILER_PARAMS["encoding"]) \
            if os.path.exists(symbol_types_path) else None
        for text in (symbol_type_lines if symbol_type_lines is not None else []):
            kv_list: list[str] = text.strip().split("%")
            if len(kv_list) > 1 and kv_list[0] and \
                    kv_list[1] in ("CLASS", "TYPE_ALIAS", "ENUM"):
                module_type_names.add(kv_list[0])
        symbols: list[str] = []
        current_line: int = 0
        total_lines: int = len(text_list)
        while current_line < total_lines:
            head: str = text_list[current_line].strip()
            current_line += 1
            if head in ["", "---"]:
                continue
            if current_line >= total_lines:
                break
            # 记录头带的位置指被导入模块的源文件（见_record_head）：与_load_symbol
            # 一致，写进本模块的符号表时只保留种类名
            head_type: str = head.split(" ")[0]
            entry: list[str] = []
            while current_line < total_lines and text_list[current_line].strip() != "---":
                entry.append(text_list[current_line])
                current_line += 1
            qualified: list[str] = self._qualify_symbol_entry(
                head_type, entry, namespace, module_type_names)
            if not self._add_loaded_entry(head_type, qualified):
                # 同一模块的重复导入（见_load_symbol）：只保留首份
                continue
            symbols.append(head_type)
            symbols += qualified
            symbols.append("---")
        return symbols
                
    @staticmethod
    def _encode_ambiguous_namespace(namespace: str) -> str:
        """把命名空间编码进保留键的值（见_AMBIGUOUS_NAMESPACE_DOT的说明）。"""
        return namespace.replace(".", _AMBIGUOUS_NAMESPACE_DOT)

    def _register_import_module_member(self, namespace: str, bare_name: str) -> None:
        """为通配导入的符号登记"模块名.符号名"的限定写法（见开发疑问记录53
        二.12：限定名lib2.g/`lib2.Foo`必须能编译，即便裸名存在歧义）。

        普通`import 模块;`在_load_symbol_type_list里以别名.符号名登记整条
        限定名；通配导入原先只登记裸名，表达式位置的`lib2.g`因此走到
        _get_import_prefix的"模块未导入"报错。限定名按"指向自身"登记后，
        _get_import_prefix按最长前缀整条命中，后端在符号表里查找
        `lib2.g`（from...import已把条目按模块命名空间限定）。
        先导入者胜出：同一限定名已登记时不覆盖。
        """
        qualified: str = namespace + "." + bare_name
        if qualified in self._imports:
            return
        self._imports[qualified] = qualified

    def _shadow_import(self, name: str) -> None:
        """模块级本地声明覆盖同名的导入绑定（见开发疑问记录53二.2的答复）。

        导入行总在声明之前（parse先处理全部导入行），故声明处直接移除导入
        登记即可：之后的裸名使用、符号类型表导出与表达式解析都看到本地符号。
        只用于**模块级**声明；方法/形参/局部变量在函数作用域内解析，且导入
        表只服务模块级名字。
        :param name: 声明的名字。
        """
        if name not in self._imported_names and name not in self._imports and \
                (_AMBIGUOUS_IMPORT_PREFIX + name) not in self._imports:
            # 不是导入来的名字（本文件自身的声明）：不算覆盖，保持原样——
            # 同一模块内的重复声明仍由各自的"already exists"检查报出
            return
        self._imports.pop(name, None)
        self._imports.pop(_AMBIGUOUS_IMPORT_PREFIX + name, None)
        self._imported_names.discard(name)
        self._wildcard_imports.pop(name, None)
        self._symbol_types.pop(name, None)
        self._parser_generic_table.remove(name)

    def _load_symbol_type_list(self, namespace: str, alias: str, to_load: Optional[list[str]] = None,
                               alias_map: Optional[dict[str, str]] = None) -> None:
        """
        加载指定命名空间的符号类型列表。
        :param namespace: 命名空间。
        :param alias: 别名。
        :param to_load: 需要加载的符号列表。
        :param alias_map: from...import的as别名表（别名 -> 原名），见开发疑问记录164。
        """
        file_path = self._find_import(namespace)
        if file_path is None:
            return
        _, symbol_types_path, parsing_lock_path, token_path = file_path        # 在解析锁内读取符号类型表：写侧在持锁状态下写出该文件，
        # 未持锁读取可能读到写了一半的内容（见_cache_read_lock与开发疑问记录128）
        texts: list[str] = []
        with self._cache_read_lock(parsing_lock_path[:-len(PARSING_LOCK_POSTFIX)]):
            # token_path是被导入模块的源文件路径（见_load_symbol）：符号类型表
            # 同样必须比该模块的源文件新（原先只检查"符号类型表存在"）
            if not _cache_is_fresh(symbol_types_path, token_path):
                self._add_task(["violac", "parse", token_path])
                return
            # 模块缓存已存在：记录其源文件路径（见_load_symbol中的说明）
            if token_path not in self._import_module_paths:
                self._import_module_paths.append(token_path)
            symbol_type_lines: Optional[list[str]] = \
                read_lines_or_none(symbol_types_path, COMPILER_PARAMS["encoding"])
            if symbol_type_lines is None:
                # 符号类型表在判据成立与读取之间消失/读不出来（并发编译、
                # --clear-cache，见开发疑问记录211五.16）：按"缓存未命中"重新
                # 解析该模块，而不是抛FileNotFoundError打断整次编译
                if not note_cache_rebuild_attempt("import-symbol-types", symbol_types_path):
                    self._raise(f"Cannot read the symbol type table of {token_path}; "
                                f"delete the cache directory (--clear-cache) and try again")
                    return
                self._logger.debug(
                    f"Symbol type table of {token_path} is not available, parsing it again")
                self._add_task(["violac", "parse", token_path])
                return
            texts = symbol_type_lines
        for text in texts:
            text = text.strip()
            kv_list: list[str] = text.split("%")
            if len(kv_list) < 2:
                # 只有符号名、没有"%"及其后的条目（多半是空行或残缺行）：
                # 原先按kv_list[1]取值会抛IndexError（见开发疑问记录211五.16）
                continue
            type_args: list[str] = kv_list[2:]
            if to_load is None or "*" in to_load or kv_list[0] in to_load:
                # 本模块自身类型的裸名（kv_list[0]在下方被改写为"别名.符号"的
                # 限定形式，先取出来）：普通模块导入把它登记进裸名表，供类外
                # 重载符号点名导入的类名匹配使用（见_module_import_bare）
                entry_bare: str = kv_list[0]
                original_name: str = kv_list[0]
                if to_load is None:
                    original_name = namespace + "." + original_name
                    kv_list[0] = alias + "." + kv_list[0]
                else:
                    # from...import：导入名保持原名，但原始符号名需要模块限定
                    original_name = namespace + "." + original_name
                is_wildcard: bool = to_load is not None and "*" in to_load
                if is_wildcard:
                    bare_name: str = kv_list[0]
                    # 限定名写法（lib2.g、lib2.Foo）始终可用：即便裸名有歧义，
                    # 按模块命名空间的整条限定名也要能解析（见开发疑问记录53
                    # 二.12的答复）。原先通配导入只登记裸名，限定名走到
                    # _get_import_prefix的"模块未导入"报错。
                    self._register_import_module_member(namespace, bare_name)
                    previous = self._wildcard_imports.get(bare_name)
                    if previous is not None and previous[0] != original_name:
                        # 两个不同来源的通配导入导出同一裸名：歧义推迟到名字
                        # 解析时再报（见开发疑问记录53二.12），此处只登记保留
                        # 键；导入处不作任何诊断，先导入者的绑定与签名原样保留
                        # （二.2的答复"任何导入都统一为先导入者优先"）。
                        marker: str = _AMBIGUOUS_IMPORT_PREFIX + bare_name
                        if marker not in self._imports:
                            self._imports[marker] = (
                                self._encode_ambiguous_namespace(previous[1])
                                + _AMBIGUOUS_NAMESPACE_SEPARATOR
                                + self._encode_ambiguous_namespace(namespace))
                        continue
                    if bare_name in self._symbol_types or bare_name in self._imports:
                        # 已由更早的导入绑定（显式的from...import，或同一模块的
                        # 上一次通配导入）：先导入者胜出，不覆盖其符号类型与
                        # 签名。重复导入同一模块因此保持幂等。
                        continue
                    self._wildcard_imports[bare_name] = (original_name, namespace)
                # 以别名导入时，除“别名.符号”外同时登记完整模块路径：同一文件中
                # 混用两种写法时（如array.Array::<int>与viola.util.array.Array::<int>），
                # 限定名需按导入映射解析到可解析的根符号，否则表达式位置的完整路径
                # 无法解析（见开发疑问记录120）
                names: list[str] = [kv_list[0], original_name] \
                    if to_load is None and alias != namespace else [kv_list[0]]
                for name in names:
                    if name in self._symbol_types or name in self._imports:
                        # 先导入者胜出（见开发疑问记录53二.2的答复）：同名导入
                        # 不再覆盖已有的符号类型（显式导入与通配导入任意顺序都
                        # 一样），两条表也不会再互相矛盾。
                        continue
                    self._symbol_types[name] = kv_list[1], type_args
                    self._imports[name] = original_name
                    self._imported_names.add(name)
                    if len(type_args) > 0:
                        self._parser_generic_table.add(name, type_args)
                if to_load is None and kv_list[1] == "CLASS":
                    # `import 模块;`把模块的类裸名登记进裸名表（重复导入同一
                    # 模块时先导入者胜出——上面的continue会跳过整块，故此处
                    # 只需防同一表内的重复追加）
                    qualified_bare: str = namespace + "." + entry_bare
                    bare_members: list[str] = self._module_import_bare.setdefault(
                        entry_bare.rsplit(".", 1)[-1], [])
                    if qualified_bare not in bare_members:
                        bare_members.append(qualified_bare)
                # as别名：登记为指向同一原始符号的导入名，使用处（类型位置与
                # 表达式位置）经导入映射改写为原符号（见开发疑问记录164）
                if to_load is not None and alias_map is not None:
                    for alias_name, aliased_symbol in alias_map.items():
                        if aliased_symbol != kv_list[0] or alias_name == kv_list[0]:
                            continue
                        if alias_name in self._symbol_types or alias_name in self._imports:
                            # 别名同样先导入者胜出（两个不同的别名是不同名字）
                            continue
                        self._symbol_types[alias_name] = kv_list[1], type_args
                        self._imports[alias_name] = original_name
                        self._imported_names.add(alias_name)
                        if len(type_args) > 0:
                            self._parser_generic_table.add(alias_name, type_args)

    def _load_tokens(self, tokens: list[Token]) -> None:
        """
        加载记号流到解析器（追加EOF标记）。
        :param tokens: 记号列表。
        """
        self._expand_scope_tokens(tokens)
        self._tokens = tokens + [Token("", ["_EOF"], tokens[-1].src_info if len(tokens) > 0 else self._src_info)]
        self._tokens_num = len(tokens)
        self._current = 0
        self._exceptions.clear()

    @staticmethod
    def _expand_scope_tokens(tokens: list[Token]) -> None:
        """把方括号内的`::`（SCOPE记号）就地拆成两个COLON记号（见开发疑问记录206一.5(b)）。

        切片的上界可以省略而只写步长，如`s[a::c]`，但词法层把不成泛型起始
        （`::<`输出GENERIC_START）的两个冒号读作一个SCOPE记号。此处按"方括号内的
        `::`就是省略的上界加分隔步长的冒号"拆成两个COLON，使`[a::c]`与`[a:b:c]`
        走同一条解析路径（_parse_slice按COLON计数、按两个冒号定位上界与步长）。

        就地修改而不是返回新列表：加载后的记号列表仍被调用方按自己的长度与下标
        使用（parse_single_expr以len(expr_tokens)为结束位置、并检查是否有多余
        记号），拆出的记号必须同样计入调用方的列表，否则两边长度不一致会让解析
        在记号中间停下。方括号外的SCOPE（如误写的`a::b`）保持原样，由解析器按
        "Unexpected token"报错；字面量（数组/元组）内的`::`本来就不合法，只是
        报错形态由词法错变为语法错。
        :param tokens: 记号列表（就地修改）。
        """
        square_bracket_depth: int = 0
        expanded: list[Token] = []
        for token in tokens:
            if "L_SQUARE_BRACKET" in token.type:
                square_bracket_depth += 1
            elif "R_SQUARE_BRACKET" in token.type:
                square_bracket_depth -= 1
            elif square_bracket_depth > 0 and "SCOPE" in token.type:
                # 两个原样的冒号：拼回源码文本时与`::`一致（见_add_parsing_slice），
                # 位置信息沿用该SCOPE记号（两个冒号同处一个位置）
                expanded.append(Token(":", ["COLON"], token.src_info))
                expanded.append(Token(":", ["COLON"], token.src_info))
                continue
            expanded.append(token)
        if len(expanded) != len(tokens):
            tokens[:] = expanded

    def _match_import(self, end_pos: int) -> Optional[list[Token]]:
        """
        匹配导入路径并解析为完整记号的序列。
        :param end_pos: 结束位置。
        :return: 解析后的记号列表。
        """
        expect_dot: bool = False
        str_buffer: list[str] = []
        tokens: list[Token] = []
        while self._current < end_pos:
            token = self._get_current()
            if "DOT" in token.type:
                if not expect_dot:
                    self._raise_unexpected_token()
                    return None
                expect_dot = False
            elif "IDENTIFIER" in token.type:
                if expect_dot:
                    self._raise_unexpected_token()
                    return None
                str_buffer.append(token.text)
                expect_dot = True
            else:
                self._raise_unexpected_token()
                return None
            tokens.append(token)
        for i in range(len(str_buffer) - 1, -1, -1):
            prefix_string = ".".join(str_buffer[:i + 1])
            if prefix_string in self._imports:
                return [Token(
                    self._imports[prefix_string] + "." + tokens[i].text, ["IDENTIFIER", "OPERAND"],
                    SourceInfo.concat([tokens[0].src_info, tokens[i].src_info])
                )] + tokens[2 * i + 1:]
        return tokens

    def _match_type(self, token_type: str) -> bool:
        """
        判断当前记号是否包含指定类型。
        :param token_type: 记号类型。
        :return: 是否匹配。
        """
        return token_type in self._get_current().type

    def _raise_if_keyword(self) -> bool:
        """
        当前记号是关键字时，报出"关键字不能用作标识符"的明确错误。

        标识符位置上的关键字若沿用通用的"Unexpected token"报错，用户（尤其是写成
        函数类型声明、变量名恰好是fn/sq时）只能看到与真实原因无关的后续报错，如
        "Please use auto type here."（见开发疑问记录196）。
        :return: 当前记号是否为关键字（即是否已报错）。
        """
        keyword_types: set[str] = _KEYWORD_TOKEN_TYPES & set(self._get_current().type)
        if len(keyword_types) == 0:
            return False
        self._raise(f"Keyword '{self._get_current().text}' can not be used as an identifier.")
        return True

    def _match_types(self, types: list[str]) -> bool:
        """
        判断当前记号是否包含指定类型列表中的任一类型。
        :param types: 类型列表。
        :return: 是否匹配。
        """
        return len(set(types) & set(self._get_current().type)) > 0

    def _move_to_first_token(self) -> None:
        """
        移动到第一个有效的非空白、非注释记号。
        """
        while self._current < self._tokens_num and self._get_current().type[0] in ["_COMMENT", "_BLANK"]:
            self._current += 1
            self.__next_loc()

    def _next(self, steps: int = 1) -> str:
        """
        向前移动指定步数（跳过空白和注释），返回经过的文本。

        游标不越过末尾的EOF记号（_load_tokens把它放在下标_tokens_num处，即
        _tokens的最后一个元素）：`self._current += 1`原先没有上界检查，游标已经
        停在EOF上时再前进一次，随后的_get_current()就以越界下标访问记号列表
        （IndexError: list index out of range），用户拿到的是Python堆栈而不是
        编译错误（函数体/分支体没有配对的`}`时必现，见开发疑问记录220）。
        到EOF后的_next()因此是空操作，与"EOF记号可以反复读"的既有约定一致。
        :param steps: 移动步数。
        :return: 经过的文本内容。
        """
        output: list[str] = []
        for _ in range(steps):
            self._current = min(self._current + 1, self._tokens_num)
            output.append(self._get_current().text)
            self.__next_loc()
            while self._current < self._tokens_num and self._get_current().type[0] in ["_COMMENT", "_BLANK"]:
                self._current += 1
                self.__next_loc()
                output.append(self._get_current().text)
        return "".join(output)

    def _next_no_skip(self, steps: int = 1) -> str:
        """
        向前移动指定步数（不跳过空白和注释）。

        与_next同理，游标不越过末尾的EOF记号（见_next）。
        :param steps: 移动步数。
        :return: 经过的文本内容。
        """
        output: list[str] = []
        for _ in range(steps):
            self._current = min(self._current + 1, self._tokens_num)
            output.append(self._get_current().text)
            self.__next_loc()
        return "".join(output)

    def _next_to(self, pos: int) -> None:
        """
        向前移动到指定位置。
        :param pos: 目标位置。
        """
        while self._current < pos:
            self._current += 1
            self.__next_loc()

    @_set_loc_command
    def _parse_assign_stmt(self) -> Optional[tuple[list[str], list[str]]]:
        """解析赋值语句（变量 = 表达式）。"""
        if not self._match_types(["IDENTIFIER", "THIS"]):
            self._raise_unexpected_token()
            return None
        names_result = self._parse_id_list()
        if names_result is None:
            return None
        name_commands: list[str] = [f"CALL ADD_VAR_NAME {name}" for name in names_result]
        if not self._match_type("ASSIGN"):
            self._raise_unexpected_token()
            return None
        self._next()
        # track_nesting：右值可以是以花括号结尾的对象更新表达式（`b = a => { [1] = 10; };`），
        # 块内的`;`不是语句的结束记号（见开发疑问记录207五.6）
        expr_results = self._collect_until(["SEMICOLON"], track_nesting=True)
        if expr_results is None:
            return None
        expr_commands = self._add_parsing_slice(expr_results)
        # self._expr_count += 1
        if not self._match_type("SEMICOLON"):
            self._raise_unexpected_token()
            return None
        self._next()
        return ["MAKE STMT ASSIGN", expr_commands, "CALL SET_VAR_VALUE"] + name_commands + ["CALL FINISH"], []

    @_set_loc_command
    def _parse_super_assign_stmt(self) -> Optional[tuple[list[str], list[str]]]:
        """解析父类构造调用语句（super = 父类名(参数);，见开发疑问记录107）。

        赋值目标使用标记名$super$（后端AssignStmt的super标记），由后端按
        当前类的父类解析__new__并生成对&_this的构造调用。该标记不是用户
        可见语法：原先的this.super形式已移除（见开发疑问记录114）。
        """
        self._next()  # 跳过super
        if not self._match_type("ASSIGN"):
            self._raise_unexpected_token()
            return None
        self._next()
        expr_results = self._collect_until(["SEMICOLON"], track_nesting=True)
        if expr_results is None:
            return None
        expr_commands = self._add_parsing_slice(expr_results)
        if not self._match_type("SEMICOLON"):
            self._raise_unexpected_token()
            return None
        self._next()
        return ["MAKE STMT ASSIGN", expr_commands, "CALL SET_VAR_VALUE",
                f"CALL ADD_VAR_NAME {SUPER_ASSIGN_MARKER}", "CALL FINISH"], []

    @_set_loc_command
    @count_nesting(MAX_BLOCK_NESTING_DEPTH)
    def _parse_block_stmt(self, new_scope: bool) -> Optional[tuple[list[str], list[str]]]:
        """解析块语句（花括号内的语句序列）。

        每层花括号块都是一层嵌套：本方法按层计数，超过MAX_BLOCK_NESTING_DEPTH时报出
        带源位置的编译错误，而不是让Python的RecursionError冲出去（见开发疑问记录
        212二.6与frontend.utils.count_nesting）。**函数体自身也由本方法解析、也计一层**
        （函数体内部仍然可以有函数体，即闭包），故计数是"从文件级作用域算起"的层数
        （见开发疑问记录214二.13的答复）：250层上限对应函数体内249层嵌套块。

        上限的依据在C工具链侧（214轮实测，见whole_test/scratch_fe214）：生成的C里
        嵌套块是嵌套的`do { ... } while(0);`，clang（zig cc的内核）默认
        -fbracket-depth=256；实测从文件级算254层（函数体内253层块）可通过全流程、
        255层（254层块）在C编译阶段被拒。常量因此取250，详见
        frontend.utils.MAX_BLOCK_NESTING_DEPTH的说明。该256层预算是**语句块嵌套
        专用**的（与表达式里的圆括号各占一份，不叠加），故块内再写深括号不吃这里的
        余量（见214轮的任务5实测）。

        new_scope为真时本块在C层输出`do { ... } while(0);`，因而引入一个C作用域：
        块内声明的变量在块外不可见，函数级统一释放不得引用它们（见开发疑问记录196）。

        本方法同时维护_block_depth：进入块体时加一、离开时减一。块内声明的变量
        据该层数标记为"位于嵌套块"（见_decl_in_nested_scope），其C名在声明时即
        被改为唯一名（见DeclStmt.add_var与开发疑问记录197二.3）。
        """
        if new_scope:
            block_command: str = "MAKE STMT BLOCK_SCOPE"
        elif self._block_depth >= 1:
            # 函数体内的分支体（if/try/catch/finally体）：其花括号由所属语句输出，
            # 块内声明的变量在块外不可见（与BLOCK_SCOPE同理）
            block_command = "MAKE STMT BLOCK_NESTED"
        else:
            block_command = "MAKE STMT BLOCK"
        command: list[str] = [block_command]
        symbol: list[str] = []
        if not self._match_type("L_CURLY_BRACKET"):
            self._raise_unexpected_token(expected="'{'")
            return None
        # 本块左花括号的位置：记号耗尽（块没有配对的`}`）时按它报错，用户据此
        # 定位到"从这里开始的这个块没有关闭"（见下方循环与开发疑问记录220）
        block_open_info: SourceInfo = self._get_current().src_info.copy()
        self._next()
        if new_scope:
            command += ["MAKE STMT C", "CALL ADD_TEXT do {", "CALL ADD_STMT"]
        self._block_depth += 1
        try:
            while not self._match_type("R_CURLY_BRACKET"):
                if self._current >= self._tokens_num:
                    # 记号耗尽而本块没有配对的`}`：函数体/分支体/裸块未闭合，或
                    # 右花括号被未终止的块注释吞掉。原先本循环以"当前记号是否为
                    # `}`"为唯一终止条件，EOF记号既不匹配`}`、其后的语句解析又
                    # 在EOF上越界访问记号列表（IndexError，见开发疑问记录220），
                    # 用户拿到的是Python堆栈。此处报出本方法期望的结束记号，
                    # 位置取本块左花括号（见block_open_info），与_collect_until
                    # 的"指到未写完的那段构造的起点"同一口径。
                    self._src_info.set_loc(*block_open_info.location_tuple)
                    self._src_info.set_text(block_open_info.src_text)
                    self._raise(f"Unexpected EOF: expected '{_END_TOKEN_TEXTS['R_CURLY_BRACKET']}'")
                    return None
                stmt_pos: int = self._current
                stmt_result = self._parse_stmt()
                if stmt_result is None:
                    return None
                if self._current == stmt_pos:
                    # 防御：语句解析返回了"成功"但一个记号都没消费。本循环按
                    # "逐语句"推进，若在此重试就是在同一位置反复解析同一条语句——
                    # 既不报错也不前进，编译器死循环、内存持续增长（单标识符语句
                    # `a;`曾经如此，见_parse_decl_assign_op_stmt里的说明与开发疑问
                    # 记录209）。这里把"没有进展"当作错误报出：任何此类缺陷都不会
                    # 再挂住编译器，用户至少能看到出错的记号。
                    token_text: str = self._get_current().text if self._current < self._tokens_num else "EOF"
                    if self._current >= self._tokens_num:
                        # 记号耗尽（见开发疑问记录221(a)）：不再报"Unexpected token: EOF"
                        self._raise_unexpected_token()
                    else:
                        self._raise("Unexpected token: " + token_text)
                    return None
                command += stmt_result[0] + ["CALL ADD_STMT"]
                symbol += stmt_result[1]
        finally:
            self._block_depth -= 1
        if new_scope:
            command += ["MAKE STMT C", "CALL ADD_TEXT } while(0);", "CALL ADD_STMT"]
        command.append("CALL FINISH")
        self._next()
        return command, symbol

    def _decl_in_nested_scope(self) -> bool:
        """当前解析位置是否位于函数体内的嵌套块中（见_block_depth）。

        函数体的花括号使_block_depth为1，函数体内的嵌套块（源码`{}`块、
        if/elif/else/try/catch/finally体）为2及以上。函数体本身声明的变量其C
        声明与函数体同一作用域，不需要唯一名。
        """
        return self._block_depth > 1

    @_set_loc_command
    def _parse_c_part_sq(self, prefixes: list[str]) -> Optional[tuple[list[str], list[str]]]:
        """解析C语言函数（cpart sq）。

        修饰符（见开发疑问记录224一.41、225二.4）：接受`cpart`加可见性修饰符
        （public/protected/private）、`static`与`export`——即在类方法
        _parse_c_part_method白名单（无export）之上多一个`export`，理由见下。
        原先只接受单独的`cpart`
        （`len(prefixes) > 1`一律拒），于是类方法在223二.16(a)放开后可以写
        `public cpart sq`，模块级却报`Unexpected prefix for C part sq: public cpart`，
        两处前缀面不对称；`export`原先按"与类方法对称"一并拒绝，但模块级的
        export有实际意义（见开发疑问记录225二.4）：export声明的符号在头文件里
        不加导入条件直接暴露，可被外部C代码（以及不导入本模块的其它模块）链接，
        故模块级`export cpart sq`自本轮起放行（`export sq`/`export fn`本就允许）。
        其余修饰符（abstract/final/unsafe/wrapper）在此一并拒绝：没有对应实现，
        报错文本给出改写方式（改用`sq`函数+体内`cpart { ... }`块）。
        可见性修饰符与static照常进入符号表条目（与模块级`public sq`同一路径，
        后端__get_modifier据此做跨模块访问检查），export进入符号表条目后由
        后端_read_func_decl识别（SqDef.header据此不加导入守卫），`cpart`自身
        不进符号表："体是C代码"由体语句本身表达（见_parse_c_part_method同一约定）。
        :param prefixes: 前缀修饰符列表（含cpart）。
        :return: 命令和符号列表。
        """
        unsupported: list[str] = [p for p in prefixes
                                  if p not in ("cpart", "public", "protected", "private", "static",
                                               "export")]
        if len(unsupported) > 0:
            self._raise(f"The prefix '{unsupported[0]}' is not supported on a 'cpart sq' function: "
                        f"only the visibility modifiers (public/protected/private), 'static' and "
                        f"'export' can be combined with 'cpart'. Write a 'sq' function with a "
                        f"'cpart {{ ... }}' block inside its body instead (see the manual section "
                        f"about cpart).")
            return None
        # `cpart`自身不进符号表（"体是C代码"由体语句本身表达，见下），但**记一条
        # `cbody`标记**（见开发疑问记录231二.6）：这样的函数既非原生（is_native为假）
        # 也不含编译器生成的归还代码，调用点因而必须自己归还槽位旧值
        # （见statement.AssignStmt._value_returns_slot_to_callee）；跨模块调用时
        # 调用方只有符号表条目可用，故标记必须进条目
        decl_result = self._parse_func_decl(
            "SQ", [p for p in prefixes if p != "cpart"] + ["cbody"], False)
        if decl_result is not None:
            command, symbol = decl_result
        else:
            return None
        body_result = self._parse_c_part_stmt(
            "a 'cpart sq' function writes its body in C: expected a '{ ... }' block with the C "
            "code, and the return value is written to the return-slot parameter (e.g. "
            "'{ *result = 1; }'). To declare a function whose implementation is an existing C "
            "function, write 'sq name(...) -> (T) = cpart sq <C name>;' instead")
        if body_result is not None:
            body_result, _ = body_result
            # cpart函数的函数体就是这段C代码，没有块语句：直接加入函数定义
            command += body_result + ["CALL ADD_STMT"]
        else:
            return None
        command.append("CALL FINISH")
        return command, symbol

    @_set_loc_command
    def _parse_c_part_method(self, class_name: str, prefixes: list[str]) -> Optional[tuple[list[str], list[str]]]:
        """解析以C书写函数体的类方法（`cpart sq`，见开发疑问记录223二.16(a)）。

        原先类体里的`cpart`前缀被**静默忽略**（前端只把它记进符号表条目、后端不认
        这个修饰符）：`class A { public cpart sq get() -> (int32 r) { r = 9; } }`照常
        编译运行；而按模块级`cpart sq`的约定写成C体的
        `public cpart sq get() -> (int32 r) { *r = 9; }`时，`*r = 9;`被当成Viola源码
        解析，用户拿到的是后端类型词法器的`Unexpected character *`——既看不出是
        `cpart`没生效，也不知道该怎么改。

        现在与模块级的`cpart sq`（见_parse_c_part_sq）走同一套机制：声明照常解析，
        **函数体整段是C代码**（_parse_c_part_stmt），插入到该方法的C函数体中执行。
        C层可按源码名访问形参与返回槽（返回槽是指针形参，如`*r = 9;`），接收者在
        方法体中是`_this`（构造函数中是`_thisObj`，见手册"在cpart块中按源码名引用
        Viola局部变量"一节）。因此`this.成员 = 值;`这类成员赋值在C体里要写成
        `_this->成员 = 值;`。

        修饰符：接受`cpart`加可见性修饰符（public/protected/private）与`static`。
        方法这里必须放开可见性修饰符——否则`public cpart sq`无法书写；static方法
        只是C层没有接收者的普通函数，同样适用。（模块级`cpart sq`原先只接受单独的
        `cpart`，`len(prefixes) > 1`一律拒；224起也按同一份白名单放开，见开发疑问
        记录224一.41与_parse_c_part_sq，两处前缀面一致。）
        其余修饰符（abstract/final/export/unsafe）在此一并拒绝：abstract与"有函数体"
        矛盾，其余的组合没有对应实现，报错文本给出改写方式（改用`sq`方法+体内
        `cpart { ... }`块）。export在**类方法**上仍然拒绝（见开发疑问记录225二.4）：
        方法级没有export的实现——方法的C声明随所属类的头文件一起给出，能否被
        外部链接由**类的**export决定（MethodSymbol.export被读出后无处消费）；
        模块级的`export cpart sq`则放行（那里export进入SqDef.header的判据）。
        :param class_name: 所属类名。
        :param prefixes: 前缀修饰符列表（含cpart）。
        :return: 命令和符号列表。
        """
        unsupported: list[str] = [p for p in prefixes
                                  if p not in ("cpart", "public", "protected", "private", "static")]
        if len(unsupported) > 0:
            export_note: str = \
                (" 'export' only makes sense at the module level (it exposes a C symbol to the " \
                 "linker): put it on the class itself or on a module-level 'cpart sq' function.") \
                if unsupported[0] == "export" else ""
            self._raise(f"The prefix '{unsupported[0]}' is not supported on a 'cpart sq' method: "
                        f"only the visibility modifiers (public/protected/private) and 'static' can "
                        f"be combined with 'cpart'. Write a 'sq' method with a 'cpart {{ ... }}' block "
                        f"inside its body instead (see the manual section about cpart)." + export_note)
            return None
        # 符号表条目里不带`cpart`：与模块级`cpart sq`一致，后端只按可见性判定访问
        # 权限，而"体是C代码"由体语句本身表达；但**记一条`cbody`标记**
        # （见开发疑问记录231二.6）：这样的方法既非原生也不含编译器生成的归还代码，
        # 调用点必须自己归还槽位旧值（见statement.AssignStmt._value_returns_slot_to_callee），
        # 跨模块调用时调用方只有符号表条目可用
        decl_result = self._parse_func_decl("SQ", [p for p in prefixes if p != "cpart"] + ["cbody"],
                                            False, cls_name=class_name)
        if decl_result is None:
            return None
        command, symbol = decl_result
        body_result = self._parse_c_part_stmt(
            "a 'cpart sq' method writes its body in C: expected a '{ ... }' block with the C "
            "code, the receiver is '_this' and the return value is written to the return-slot "
            "parameter (e.g. '{ *r = _this->value; }')")
        if body_result is None:
            return None
        # cpart方法的函数体就是这段C代码，没有块语句：直接加入方法定义
        command += body_result[0] + ["CALL ADD_STMT"]
        command.append("CALL FINISH")
        # 符号表条目的收尾标记：与_parse_func的普通函数体路径一致（写有函数体的
        # 条目以"---"收尾）。少了它，读侧（symbol._read_method_decl）会把下一条
        # 记录当成本方法的续行——实测表现为类体条目错位、编译器自动补的默认构造
        # 函数条目被吞掉，调用点报`Symbol A.__new__ not found`
        symbol.append("---")
        return command, symbol

    @_set_loc_command
    def _parse_c_part_stmt(self, body_note: str = "") -> Optional[tuple[list[str], list[str]]]:
        """解析C代码片段语句（cpart { ... }）。

        与其它语句解析器一样，本方法只构建语句（以CALL FINISH结束），
        加入所属块（CALL ADD_STMT）由调用方负责：模块级的`cpart { ... }`
        经常量定义（CALL SET_STMT）进入模块的全局初始化函数，不在函数体内。

        FINISH同时使语句登记"所在作用域的局部变量名映射"（见CStmt.finish）：
        函数体内的cpart块据此在生成的C代码中以`#define`给出源码名到C名的映射。

        :param body_note: 调用方对"此处为什么必须是`{ ... }`C体"的说明文本。
            只在`cpart sq`的函数体位置（_parse_c_part_sq与_parse_c_part_method）
            给出：那里`cpart`是"函数体用C写"的声明，用户漏写C体（`public cpart
            sq f() -> (T);`）时原先只报`Unexpected token: ;`，看不出`cpart`要求
            什么（见开发疑问记录224一.42）；给出说明后报`Unexpected token: ;
            (a 'cpart sq' ...)`。`cpart { ... }`语句/块路径不传（空串），
            报错逐字不变。
        """
        if not self._match_type("L_CURLY_BRACKET"):
            if body_note == "":
                self._raise_unexpected_token(expected="'{'")
            elif self._current >= self._tokens_num:
                # 记号耗尽（`cpart sq`的声明后就是文件末尾）：仍按EOF口径报出
                # "期望`{`"，并补上调用方的说明（见开发疑问记录224一.42）
                self._raise(f"Unexpected EOF: expected '{{' ({body_note})")
            else:
                self._raise_unexpected_token(suffix=f" ({body_note})")
            return None
        # 本cpart块左花括号的位置：记号耗尽（块没有配对的`}`）时按它报错，用户据此
        # 定位到"从这个`cpart`开始的那段C代码没有关闭"（与块体、类体同一口径，
        # 见开发疑问记录221(b)）
        body_open_info: SourceInfo = self._get_current().src_info.copy()
        # 越过`{`用_next_no_skip而不是_next：块内原文是按记号逐个拼回来的（下方
        # 循环用的就是_next_no_skip），块内第一个记号同样属于原文。_next会跳过空白
        # 与注释记号，而cpart体里写的`#include`/`#define`行，行首的`#`在词法层是
        # 没有转移的字符、被并入空白记号（见开发疑问记录222二.5"在cpart体内一律
        # 放行"）：块体第一行以`#`开头时，原先这一跳把`#`连同行首缩进一起丢掉，
        # 生成的C里`#include <string.h>`只剩`include <string.h>`、`#define`行只剩
        # `define`行，C编译报`unknown type name 'include'`（实测，见探针p02）。
        self._next_no_skip()
        codes: list[str] = []
        # 块内的普通花括号（`{`/`}`）按深度配对：块内C代码直接写成对的花括号（函数体、
        # 结构体、初始化列表等）是常见写法，原先在遇到的第一个`}`处就结束代码块，块内
        # 第一层嵌套的`}`会把cpart提前截断、其余部分被当成Viola源码解析并报出与真实
        # 原因无关的错误（见开发疑问记录209一.2(c)）。现在只有深度回到0的那个`}`才结束
        # 本块。转义写法`\{`/`\}`是独立记号（见词法器的ESCAPED_CURLY_BRACKET），不计入
        # 深度，故手册中的转义写法行为不变。
        depth: int = 0
        while True:
            if self._current >= self._tokens_num:
                # 记号耗尽而本cpart块没有配对的`}`（或`}`被未终止的块注释吞掉）：
                # 原先只报裸的`Unexpected EOF`，用户不知道缺的是`}`、也不知道该
                # 从哪里找起；现在补上"期望记号"并把位置指到本块左花括号（见
                # 开发疑问记录221(b)与_parse_block_stmt的同一口径说明）
                self._src_info.set_loc(*body_open_info.location_tuple)
                self._src_info.set_text(body_open_info.src_text)
                self._raise(f"Unexpected EOF: expected '{_END_TOKEN_TEXTS['R_CURLY_BRACKET']}'")
                return None
            if self._match_type("R_CURLY_BRACKET"):
                if depth == 0:
                    break
                depth -= 1
            elif self._match_type("L_CURLY_BRACKET"):
                depth += 1
            code: str = self._get_current().text
            if self._match_type("ESCAPED_CURLY_BRACKET"):
                # 转义的花括号（`\{`、`\}`）：去掉转义用的反斜杠，花括号本身是C代码的一部分
                code = code[1:]
            # 先取当前记号的原文再前进：_next_no_skip返回的是前进**到**的记号，
            # 此前直接取它的返回值会丢掉块内第一个记号（如cpart函数体的`return`，
            # 见开发疑问记录200一.5），并多捕获收尾的`}`
            codes.append(code)
            self._next_no_skip()
        self._next()
        codes = "".join(codes).split("\n")
        result = ["MAKE STMT C"]
        has_text: bool = False
        for code in codes:
            if code.strip():
                result.append(f"CALL ADD_TEXT {code}")
                has_text = True
        if not has_text:
            # 空的cpart体（`cpart { }`、`cpart sq f() -> (unit) { }`）：没有
            # ADD_TEXT的C语句其is_finished为假（见CStmt.is_finished），加入语句块
            # 时被BlockStmt.add_stmt报成内部口径的`Statement is not finished.`
            # ——用户写的是一段合法（且为空）的C代码，却看不出与cpart有关。
            # 输出一条C的空语句`;`，既让语句完成，也不改变语义（见开发疑问记录
            # 265与69.txt一·T20；模块级空cpart原先恰好走不经该检查的路径）。
            result.append("CALL ADD_TEXT ;")
        result.append("CALL FINISH")
        return result, []

    @_set_loc_command
    def _parse_catch_stmt(self) -> Optional[tuple[list[str], list[str]]]:
        """解析catch语句（异常捕获）。

        手册记载的写法是`catch 类型 名称 { ... }`（名称与类型都可以省略，见
        "异常处理"一节）。括号形式`catch (类型 名称) { ... }`同样接受：原先
        catch关键字未被消费，"消费"由下方多出的一次_next代偿，于是括号被当作
        元组类型的起始，类型文本连同异常变量名一起变成类型的一部分
        （`catch (a.b.C e)`报"Type (a.b.Ce) not found"，与真实原因无关）。
        """
        if not self._match_type("CATCH"):
            self._raise_unexpected_token()
            return None
        # 消费catch关键字
        self._next()
        type_result: Optional[str] = "viola$lang$exception$Exception"
        exc_name: str = "_"
        parenthesized: bool = False
        if self._match_type("L_BRACKET"):
            parenthesized = True
            self._next()
        if self._match_type("L_CURLY_BRACKET"):
            if parenthesized:
                self._raise_unexpected_token()
                return None
            # 省略异常类型时为catch {} 形式：捕获任何异常
            # （类型默认为所有异常的基类，见本方法开头）
        else:
            # 类型文本按**声明位置**的扫描器取（GlobalParser._parse_type）：本语句
            # 也可能在表达式解析器实例上运行（282轮B9放开后，表达式层的闭包体的
            # catch子句走到这里），而ExprParser遮蔽了_parse_type（返回TYPE_REF
            # 命令而非类型文本）
            type_result = GlobalParser._parse_type(self)
            if type_result is None:
                return None
            if self._match_type("IDENTIFIER"):
                # 异常变量名同样可以省略（catch 类型 { ... }），此时异常对象
                # 按丢弃变量处理。原先此处无条件消费一个记号：省略变量名时
                # 被消费的是左花括号，块解析随即把块体当作块外语句而失败
                # （见开发疑问记录199二.8）
                exc_name = self._get_current().text
                self._next()
            if parenthesized:
                if not self._match_type("R_BRACKET"):
                    self._raise_unexpected_token()
                    return None
                self._next()
        block_result = self._parse_block_stmt(False)
        if block_result is None:
            return None
        return ["MAKE STMT CATCH", f"MAKE EXPR TYPE_REF {type_result}", f"CALL SET_EXCEPT_DECL {exc_name}"] + block_result[0] + ["CALL SET_STMT"], []

    @_set_loc_command
    def _parse_class(self, prefixes: list[str]) -> Optional[tuple[list[str], list[str]]]:
        """解析类定义（class ClassName { ... }）。"""
        if "static" in prefixes:
            # interface复用本解析器（调用方在prefixes里加"interface"）：报文
            # 按实际声明种类给，不再把interface报成class（探针agB/pd_static_
            # interface，见开发疑问记录265五·O6）。
            self._raise(f"Unexpected prefix for "
                        f"{'interface' if 'interface' in prefixes else 'class'}: static")
            # 类体里的成员不能被当成顶层定义再解析一次（见__skip_class_header_
            # and_body与开发疑问记录266二.8）
            self.__skip_class_header_and_body()
            return None
        commands: list[str] = []
        symbol: list[str] = ["CLASS"]
        # 记录的开始位置取`class`记号自身（见_record_head）
        record_start: tuple[int, int, int, int] = self._get_current().src_info.location_tuple
        self._next()
        if not self._match_type("IDENTIFIER"):
            self._raise_unexpected_token()
            # 类头错误后跳过类体，避免成员被当作顶层定义再解析（见
            # __skip_class_header_and_body与开发疑问记录266二.8）
            self.__skip_class_header_and_body()
            return None
        class_name = self._get_current().text
        # 模块级本地类覆盖同名的导入绑定（见开发疑问记录53二.2的答复）
        self._shadow_import(class_name)
        existing_symbol_type: Optional[tuple[str, list[str]]] = self._symbol_types.get(class_name)
        if existing_symbol_type is not None and existing_symbol_type[0] == "FUNCTION":
            self._raise(
                f"Type {class_name} and module-level function {class_name} cannot share a name.")
            self.__skip_class_header_and_body()
            return None
        commands.append(f"MAKE DEF CLASS {class_name}")
        self._next()
        generic_args: list[str] = []
        if self._match_type("GENERIC_START"):
            self._next()
            expect_comma: bool = False
            while not self._match_type("GT"):
                if self._match_type("IDENTIFIER"):
                    if expect_comma:
                        self._raise_unexpected_token()
                        self.__skip_class_header_and_body()
                        return None
                    # 泛型参数位允许限定名（`class G::<helper.Color>`）：判据由
                    # 后端按"该名字当前能解析到一个类型"给出，前端只负责把点号
                    # 链完整交给符号条目。原先只接受单个IDENTIFIER，`.`落在
                    # 下一轮循环里报`Unexpected token: .`，与其它具体类型实参
                    # （`class G::<int32>`/`<Color>`）的定向错误不一致（探针
                    # agExpl253A/d06；开发疑问记录253二.15的答复"请统一"）。
                    # 逐段读取后按导入映射改写别名（`h.Color` -> `helper.Color`），
                    # 与其它类型位置同一口径（见_import_qualified_type_name）。
                    name_parts: list[str] = [self._get_current().text]
                    while True:
                        self._next()
                        if not self._match_type("DOT"):
                            break
                        self._next()
                        if not self._match_type("IDENTIFIER"):
                            self._raise_unexpected_token(expected="an identifier after '.'")
                            self.__skip_class_header_and_body()
                            return None
                        name_parts.append(self._get_current().text)
                    if len(name_parts) > 1:
                        qualified_name: str = ".".join(name_parts)
                        resolved_name: Optional[str] = self._import_qualified_type_name(qualified_name)
                        generic_args.append(resolved_name if resolved_name is not None else qualified_name)
                    else:
                        generic_args.append(name_parts[0])
                    expect_comma = True
                    continue
                elif self._match_type("COMMA"):
                    if not expect_comma:
                        self._raise_unexpected_token()
                        self.__skip_class_header_and_body()
                        return None
                    expect_comma = False
                elif self._current >= self._tokens_num:
                    # 类的泛型实参表没有闭合的`>`（见开发疑问记录221(a)）
                    self._raise_unexpected_token(expected="'>'")
                    self.__skip_class_header_and_body()
                    return None
                else:
                    self._raise_unexpected_token()
                    self.__skip_class_header_and_body()
                    return None
                self._next()
            if len(generic_args) == 0 or not expect_comma:
                # B12：声明位置的泛型参数表必须非空、且不能以逗号结尾
                # （`class C::<>`/`class C::<T,>`；见开发疑问记录264二.7）。
                # 位置停在收尾的`>`上。
                self._raise("A generic parameter list cannot be empty or end with a comma.")
                self.__skip_class_header_and_body()
                return None
            self._parser_generic_table.add(class_name, generic_args)
            self._next()
        self._symbol_types[class_name] = "CLASS", generic_args
        parent_names: list[str] = []
        interface_names: list[str] = []
        # 类的泛型参数在父类型列表与整个类体（属性类型、方法签名）里遮蔽同名
        # 的导入类型：前端不能把这些裸名改写成限定名（见_decl_generic_names与
        # 开发疑问记录251二.5）。方法自身的泛型参数在_parse_func_decl里取并集。
        previous_generic_names: set[str] = self._decl_generic_names
        self._decl_generic_names = previous_generic_names | set(generic_args)
        try:
            # extends声明父类型（接口可多继承），impl声明实现的接口
            for keyword in ["EXTENDS", "IMPL"]:
                if not self._match_type(keyword):
                    continue
                if keyword == "IMPL" and "interface" in prefixes:
                    # B19：接口用extends继承接口，不接受impl（手册"接口"；
                    # 开发疑问记录264二.7）。位置停在`impl`关键字上。
                    self._raise("Interfaces inherit with 'extends': 'impl' is not allowed "
                                "on an interface.")
                    self.__skip_class_header_and_body()
                    return None
                self._next()
                while True:
                    parent_start_info: SourceInfo = self._src_info.copy()
                    parent_errors_before: int = self._error_count
                    parent_name: Optional[str] = self._parse_type()
                    if parent_name is None:
                        # _parse_type失败时通常已报过错（如`class C extends {`的
                        # `{ : this is not a type name`）：再报一次裸的
                        # `Unexpected token` 是同一处错误的重复诊断
                        if self._error_count == parent_errors_before:
                            self._raise_unexpected_token()
                        self.__skip_class_header_and_body()
                        return None
                    if keyword == "IMPL":
                        interface_names.append(parent_name)
                    else:
                        if "interface" not in prefixes and len(parent_names) > 0:
                            # B19：类不支持多重继承（手册"类继承"；开发疑问记录
                            # 264二.7）。位置指到第二个父类名。
                            self._src_info.set_loc(*parent_start_info.location_tuple)
                            self._src_info.set_text(parent_start_info.src_text)
                            self._raise("Classes cannot extend multiple parent classes.")
                            self.__skip_class_header_and_body()
                            return None
                        parent_names.append(parent_name)
                    if self._match_type("COMMA"):
                        self._next()
                        continue
                    break
            # 登记直接父类：查类成员表时沿继承链上溯（见_parse_class_body的登记与
            # __class_member_info）
            self._class_parents[class_name] = list(parent_names)
            parent_name: str = "object" if len(parent_names) == 0 else ",".join(parent_names)
            if len(interface_names) > 0:
                # impl的接口以"!"与父类型列表分隔（后端据此区分父类与接口）
                parent_name += "!" + ",".join(interface_names)
            if self._match_type("L_CURLY_BRACKET"):
                symbol.append(f"{class_name}%" + " ".join([parent_name] + prefixes))
                symbol.append(" ".join(generic_args))
            else:
                # 类体必须由`{`开始（见开发疑问记录221(a)）
                self._raise_unexpected_token(expected="'{'")
                # 若后面还有看起来像类体的`{`，一并跳过；没有时扫描在下一个
                # 顶层定义处停下，不吞掉后续定义（见__skip_class_header_and_body）
                self.__skip_class_header_and_body()
                return None
            body_result = self._parse_class_body(class_name, prefixes)
        finally:
            self._decl_generic_names = previous_generic_names
        if body_result is None:
            return None
        commands += body_result[0]
        symbol += body_result[1]
        # 记录头补上本类的位置（覆盖整个类体，见_record_head与开发疑问记录209一.4(f)）
        symbol[0] = _record_head("CLASS", record_start, self._src_info.location_tuple)
        return commands, symbol

    @_set_loc_command
    def _parse_class_body(self, class_name: str, class_prefixes: list[str]) -> Optional[tuple[list[str], list[str]]]:
        """解析类体（成员方法和属性）。"""
        prop_command: list[str] = []
        prop_symbol: list[str] = []
        func_command: list[str] = []
        func_symbol: list[str] = []
        has_new: bool = False
        has_instance_property: bool = False
        if not self._match_type("L_CURLY_BRACKET"):
            self._raise_unexpected_token(expected="'{'")
            return None
        # 类体左花括号的位置：记号耗尽（类体没有配对的`}`）时按它报错，用户据此
        # 定位到"从这里开始的类体没有关闭"（与块体的报错同一口径，见开发疑问记录
        # 220/221(b)）
        body_open_info: SourceInfo = self._get_current().src_info.copy()
        self._next()
        # 类体第一个记号的下标：成员解析报错后按它重新配平扫描、跳过本类体
        # （见__skip_class_body_after_error与开发疑问记录266二.8）
        body_first_index: int = self._current
        while self._current < self._tokens_num:
            errors_before: int = self._error_count
            prefixes = self._parse_prefixes(["ABSTRACT", "CPART", "STATIC", "PUBLIC", "PROTECTED", "PRIVATE", "FINAL", "EXPORT", "UNSAFE"])
            if prefixes is None:
                if self._error_count > errors_before:
                    self.__skip_class_body_after_error(body_first_index)
                return None
            if self._match_type("SQ") or self._match_type("FN"):
                result: Optional[tuple[list[str], list[str]]] = self._parse_method(
                    class_name, prefixes, class_prefixes)
                if not result:
                    # 只在**报过错**时跳过类体：返回None也可能只是"要先解析导入
                    # 的模块"（self._tasks非空），那时记号必须留给重新入队后的
                    # 完整解析（见__skip_class_body_after_error）
                    if self._error_count > errors_before:
                        self.__skip_class_body_after_error(body_first_index)
                    return None
                func_command += result[0]
                func_symbol += result[1]
                if self.__is_new_method(result[1]):
                    has_new = True
            elif self._match_type("R_CURLY_BRACKET"):
                self._next()
                if self.__needs_default_constructor(has_new, has_instance_property, class_prefixes):
                    # !DEFAULT标记编译器补的默认构造函数：后端据此判断是否可以
                    # 隐式调用父类的构造函数（见开发疑问记录197二.3(b)）
                    func_command += [f"MAKE DEF CONSTRUCTOR {class_name} !DEFAULT",
                                     "CALL FINISH", "CALL ADD_METHOD"]
                    # "default"标记编译器补的默认构造函数：子类中用户自己写的
                    # 构造函数对这样的父类构造可以自动调用（见开发疑问记录202一.3）
                    func_symbol += ["METHOD", f"{class_name} __new__ public default", "", "",
                                    f"{class_name}%_this", "", "---"]
                return prop_command + func_command, [*prop_symbol, "END CLASS", "---", *func_symbol]
            else:
                result = self._parse_property(class_name, prefixes, "interface" in class_prefixes)
                if not result:
                    if self._error_count > errors_before:
                        self.__skip_class_body_after_error(body_first_index)
                    return None
                prop_command += result[0]
                prop_symbol += result[1]
                if "static" not in prefixes:
                    has_instance_property = True
        # 记号耗尽而类体没有配对的`}`：原先只报裸的`Unexpected EOF`，用户不知道
        # 缺的是`}`、也不知道从哪找起；现在补上"期望记号"并把位置指到类体的左
        # 花括号（见开发疑问记录221(b)与_parse_block_stmt的同一口径说明）
        self._src_info.set_loc(*body_open_info.location_tuple)
        self._src_info.set_text(body_open_info.src_text)
        self._raise(f"Unexpected EOF: expected '{_END_TOKEN_TEXTS['R_CURLY_BRACKET']}'")
        return None

    @staticmethod
    def __is_new_method(method_symbol: list[str]) -> bool:
        """判断方法符号条目是否为构造函数（__new__）。"""
        if len(method_symbol) < 2:
            return False
        name_parts: list[str] = method_symbol[1].split(" ")
        return len(name_parts) > 1 and name_parts[1] == "__new__"

    @staticmethod
    def __decl_head_loc(head: str) -> Optional[tuple[int, int, int, int]]:
        """从符号表记录头取回声明起点的位置（`FUNCTION 12:5:14:6`，见_record_head）。

        类成员名冲突的报错要指到**第二处声明**（同名的方法或成员）上；登记发生在
        声明解析完之后，当前位置已在该声明末尾（方法体之后），故从记录头取回起点
        （`fn`/`sq`记号处）。取不到时返回None，调用方退回当前位置。
        """
        parts: list[str] = head.split(" ")
        if len(parts) < 2:
            return None
        loc: list[str] = parts[1].split(":")
        if len(loc) != 4:
            return None
        try:
            return int(loc[0]), int(loc[1]), int(loc[0]), int(loc[1])
        except ValueError:
            return None

    def __register_class_member(self, class_name: str, member_name: str, is_static: bool,
                                is_method: bool,
                                decl_loc: Optional[tuple[int, int, int, int]] = None) -> bool:
        """登记类成员（见开发疑问记录225二.3与二.2），名字冲突时返回False。

        成员表用于两件事：`类名.成员 = 值;`的报错分流（静态成员报"只读"、实例
        成员报"请用`this.成员`（或经对象）赋值"，见_parse_decl_assign_op_stmt），
        以及**成员与方法同名**的检查。

        同名冲突（见开发疑问记录225二.2）：同一个类里既有成员`value`又有方法
        `value()`时，`o.value`在AttrOp里按成员解析（validate先命中properties表），
        于是`o.value()`成了"调用成员的值"（`Inner.__call__`），方法**永远无法经
        `o.value()`调用**：实测报`Method not found: Inner.__call__()`——从这条
        报文只能看出"成员的类型没有__call__"，看不出真实原因是成员与方法同名。
        手册（"类"与"static"两节）没有规定这种写法，这里按"报名字冲突"处理：
        在第二处声明上报错并让用户改名。**不**静默改判优先级（例如把`o.成员()`
        改判给方法）：那会改变"成员类型带__call__"这类今天可编译程序的含义。
        :param decl_loc: 第二处声明的位置（报错定位用），None取当前位置。
        :return: 登记成功为True；检出名字冲突（已报错）为False，调用方须中止。
        """
        members: dict[str, tuple[bool, bool]] = self._class_members.setdefault(class_name, {})
        existing: Optional[tuple[bool, bool]] = members.get(member_name)
        if existing is not None and existing[1] != is_method:
            if decl_loc is not None:
                self._src_info.set_loc(*decl_loc)
                # 清空源文本：_raise会按新位置重新读源文件那一行（见_fill_src_text），
                # 否则会打印上一处位置的旧文本
                self._src_info.set_text("")
            self._raise(f"Class '{class_name}' declares both a member '{member_name}' and a "
                        f"method '{member_name}()': the member shadows the method, so "
                        f"'{member_name}()' reads the member instead of calling the method. "
                        f"Rename the member or the method.")
            return False
        members[member_name] = (is_static, is_method)
        return True

    def __class_member_info(self, receiver: str, member: str) -> Optional[tuple[bool, bool]]:
        """查询`接收者.成员`里成员的静态性，返回(是否静态, 是否方法)。

        接收者是类型别名时先按别名表解析到目标类（别名可链式书写，循环的链
        在别名定义处就被拒绝，这里再加一个上限兜底）。成员在本类里没有登记时
        沿直接父类链上溯（父类由其它模块导入、或名字写成限定名、或成员名写错时
        查不到）。查不到成员时返回None：调用方据此退回不区分静态性的通用文案
        （例如类是其它模块导入的，其成员表不在本地——见_load_symbol只加载符号
        类型表）。
        """
        class_name: str = receiver
        for _ in range(8):
            target: Optional[str] = self._type_alias_targets.get(class_name)
            if target is None:
                break
            class_name = target
        visited: set[str] = set()
        pending: list[str] = [class_name]
        while len(pending) > 0 and len(visited) < 64:
            current: str = pending.pop(0)
            # 限定名（`viola.util.array.Array`）按末段匹配本文件里登记的类名
            keys: list[str] = [current]
            if "." in current:
                keys.append(current.rsplit(".", 1)[-1])
            key: Optional[str] = None
            for candidate in keys:
                if candidate in self._class_members or candidate in self._class_parents:
                    key = candidate
                    break
            if key is None or key in visited:
                visited.add(current)
                continue
            visited.add(key)
            members: Optional[dict[str, tuple[bool, bool]]] = self._class_members.get(key)
            if members is not None:
                info: Optional[tuple[bool, bool]] = members.get(member)
                if info is not None:
                    return info
            pending.extend(self._class_parents.get(key, []))
        return None

    @staticmethod
    def __needs_default_constructor(has_new: bool, has_instance_property: bool,
                                    class_prefixes: list[str]) -> bool:
        """判断类是否需要补一个默认（无参数）构造函数。

        定义了`__new__`的类不再补；声明了动态属性的类按手册要求必须自行实现
        构造函数（"包含动态属性的类必须添加构造方法"），故也不补。抽象类、接口、
        C结构体类、wrapper类与unsafe类不补（它们各有自己的构造约定，见
        开发疑问记录196一.3(c)）。
        """
        if has_new or has_instance_property:
            return False
        return not any(prefix in class_prefixes
                       for prefix in ["abstract", "cpart", "wrapper", "unsafe", "interface"])

    @_set_loc_command
    def _parse_closure_stmt(self, token_buffer: list[Token]) -> Optional[tuple[list[str], list[str]]]:
        """解析闭包声明语句（auto 名称 = sq/fn(...) -> (...) {...};）。"""
        if len(token_buffer) < 2:
            self._raise_unexpected_token()
            return None
        self._back(len(token_buffer))
        if not (self._match_type("IDENTIFIER") and self._get_current().text == "auto"):
            self._raise("Please use auto type here.")
            return None
        self._next()
        if not self._match_type("IDENTIFIER"):
            self._raise_unexpected_token()
            return None
        func_name = self._get_current().text
        self._next()
        if not self._match_type("ASSIGN"):
            self._raise_unexpected_token()
            return None
        self._next()
        closure_result = self._parse_func([], "SQ" if "SQ" in self._get_current().type else "FN", True, True)
        if closure_result is None:
            return None
        commands = closure_result[0]
        # 闭包为匿名函数，无符号表条目：把参数名与返回类型信息附加到DEF命令
        # （格式：MAKE DEF SQ/FN !ANONYMOUS <参数类型%参数名%...>!<返回类型%返回名%...>）
        closure_symbol = closure_result[1]
        rets_info: str = closure_symbol[3] if len(closure_symbol) > 3 else ""
        # 找到DEF命令行（可能位于若干SET_INFO位置信息命令之后）
        for i, cmd_line in enumerate(commands):
            if cmd_line.startswith("MAKE DEF "):
                commands[i] = " ".join(cmd_line.split(" ")[:4]) + " " + closure_symbol[2] + \
                    ("!" + rets_info if rets_info != "" else "")
                break
        # 结尾的`;`在此消费：与`_parse_decl_stmt`的`类型 名称 = 表达式;`一致。
        # 原先不消费它，语句分派在下一轮看到这个`;`时按"空语句"再发一条
        # `MAKE STMT OP`（空操作语句，见本文件"记号缓冲区为空"分支）：在`fn`
        # 函数体里那条空语句会被依赖排序丢弃，并给出一条"语句被丢弃"的
        # UnreachableWarning——用户看到的是一条指向闭包声明处、内容却是
        # "返回值用不到的调用会被丢弃"的**误报**（闭包声明本身并未被丢弃，
        # 见开发疑问记录217二.7）
        if not self._match_type("SEMICOLON"):
            self._raise_unexpected_token()
            return None
        self._next()
        return ["MAKE STMT DECL", "MAKE EXPR CLOSURE"] + commands + [
            "CALL SET_DEF", "CALL SET_VAR_VALUE", "MAKE EXPR AUTO_TYPE_REF", f"CALL ADD_VAR {func_name}",
            "CALL FINISH"
        ], []

    def _parse_cond_expr(self) -> Optional[str]:
        """
        解析条件表达式（括号括起的条件）。
        :return: RAW命令字符串。
        """
        tokens: list[Token] = []
        if not self._match_type("L_BRACKET"):
            self._raise_unexpected_token("Expected \"(\". ", expected="'('")
            return None
        bracket_count: int = 1
        self._next_no_skip()
        while self._current < self._tokens_num:
            tokens.append(self._get_current())
            if self._match_type("L_BRACKET"):
                bracket_count += 1
            elif self._match_type("R_BRACKET"):
                bracket_count -= 1
            if bracket_count == 0:
                result = self._add_parsing_slice(tokens[1:-1])
                self._next()
                # self._expr_count += 1
                return result
            self._next()
        # 条件表达式的`(`没有闭合的`)`就到达文件末尾：原先只报裸的
        # `Unexpected EOF`（见开发疑问记录221(a)）
        self._raise_unexpected_token(expected="')'")
        return None

    @_set_loc_command
    def _parse_cond_stmt(self, keyword: str) -> Optional[tuple[list[str], list[str]]]:
        """解析条件语句（if/elif/else）。"""
        if keyword not in ["IF", "ELIF", "ELSE"]:
            self._raise(f"Expected \"IF\", \"ELIF\", or \"ELSE\". Unexpected keyword: {keyword}")
            return None
        command: list[str] = ["MAKE STMT " + keyword]
        if not self._match_type(keyword):
            self._raise_unexpected_token("Expected \"IF\", \"ELIF\", or \"ELSE\". ",
                                        expected="\"IF\", \"ELIF\", or \"ELSE\"")
            return None
        self._next()
        if keyword != "ELSE":
            expr_result = self._parse_cond_expr()
            if expr_result is None:
                return None
            command += [expr_result, "CALL SET_EXPR_COND"]
        if not self._match_type("L_CURLY_BRACKET"):
            # 悬空的else（`else`后直接是文件末尾）：报`Unexpected EOF: expected '{'`
            # （见开发疑问记录221(a)）
            self._raise_unexpected_token("Expected \"{\". ", expected="'{'")
            return None
        block_result = self._parse_block_stmt(False)
        if block_result is None:
            return None
        command += block_result[0] + ["CALL SET_STMT"]
        return command, []

    @_set_loc_command
    def _parse_const_def(self, prefixes: list[str]) -> Optional[tuple[list[str], list[str]]]:
        """解析常量定义（模块级变量声明或模块级语句）。

        可见性修饰符（`public`/`protected`/`private`）按模块语义生效（见手册
        "访问修饰符"）：前缀写进符号条目，后端`GlobalVariableName.modifier`据此
        检查跨模块访问。`_parse_prefixes`返回的是记号**文本**（小写），原先这里
        与全大写常量比较，任何可见性前缀都被误报`Unexpected prefix`（探索发现，
        见开发疑问记录263）。
        """
        unexpected: list[str] = list(filter(lambda p: p not in ["public", "protected", "private"], prefixes))
        if len(unexpected) > 0:
            self._raise(f"Unexpected prefix: {' '.join(unexpected)}")
        command: list[str] = ["MAKE DEF CONST"]
        # 本语句首个记号的位置：模块级变量（VAR）的符号条目原先不写位置，后端
        # 读回时_src_info停在上一条条目上，声明处的语义检查因此报0:0或指向
        # 前一个函数（见开发疑问记录266二.8的探索探针n_void_global*）。记录头
        # 写位置后，_read_item按同一格式读出，报错落在本声明上。
        record_start: tuple[int, int, int, int] = self._get_current().src_info.location_tuple
        stmt_result = self._parse_stmt()
        if stmt_result is None:
            return None
        first_command: str = next(
            (c for c in stmt_result[0] if not c.startswith("SET_INFO")), "")
        if len(prefixes) > 0 and not first_command.startswith("MAKE STMT DECL"):
            # 可见性修饰符只对模块级**变量声明**有意义。裸块`public { int32 x =
            # 1; }`里的声明会冒泡进语句符号表（预存在的登记口径），若只看
            # `%` 条目就会把前缀贴到块内变量上、静默接受；if/try 语句同理。
            # 只认声明语句的第一个非SET_INFO命令（探针 p15，见开发疑问记录
            # 263五·D17）
            self._raise(f"Unexpected prefix: {' '.join(prefixes)}")
            return None
        command += stmt_result[0] + ["CALL SET_STMT"]
        if self._match_types(["CATCH", "FINALLY", "ELIF", "ELSE"]):
            if len(prefixes) > 0:
                # 可见性修饰符只对模块级变量有意义：不能静默丢弃
                self._raise(f"Unexpected prefix: {' '.join(prefixes)}")
                return None
            # 模块级的try语句与if语句：其catch/finally/elif/else子句紧随其后，
            # 与首个子句同属一条语句。函数体内由语句块的add_stmt聚合这些子句
            # （见BlockStmt.add_stmt），模块级语句不经过语句块，故在此把它们
            # 并入同一个定义（见开发疑问记录202二.8）
            while self._match_types(["CATCH", "FINALLY", "ELIF", "ELSE"]):
                clause_result = self._parse_stmt()
                if clause_result is None:
                    return None
                command += clause_result[0] + ["CALL SET_STMT"]
            return command + ["CALL FINISH"], ["---"]
        if len(stmt_result[1]) == 0:
            # 模块级的非声明语句（如`print("x");`）：它不声明符号，包进常量定义
            # 是为了让它在模块的__global__中执行（见开发疑问记录202二.8）。
            # 原先一律拼成["VAR"]+[]即["VAR"]，读回符号表时索引越界
            # （IndexError: list index out of range），或在更早处报出与语句
            # 无关的内部属性错误
            if len(prefixes) > 0:
                # 可见性修饰符只对模块级变量有意义：`public if (...)`一类写错
                # 位置的前缀在此报出，不能静默丢弃
                self._raise(f"Unexpected prefix: {' '.join(prefixes)}")
                return None
            return command + ["CALL FINISH"], ["---"]
        symbol = [_record_head("VAR", record_start, self._src_info.location_tuple)] + stmt_result[1]
        # 每个声明的名字都要处理：`int32 a = 1, b = 2;`的后续目标同样可能覆盖
        # 导入名（见开发疑问记录53二.2的答复），可见性前缀也要写到每一项上
        has_declaration: bool = False
        for i in range(1, len(symbol)):
            if "%" not in symbol[i]:
                continue
            has_declaration = True
            if len(prefixes) > 0:
                symbol[i] = " ".join([symbol[i].rstrip()] + prefixes)
            var_name: str = symbol[i].split(" ")[0].split("%")[1]
            self._shadow_import(var_name)
            self._symbol_types[var_name] = ("VAR", [])
        if len(prefixes) > 0 and not has_declaration:
            self._raise(f"Unexpected prefix: {' '.join(prefixes)}")
            return None
        command += ["CALL FINISH"]
        return command, symbol

    @_set_loc_command
    def _parse_constructor_call_stmt(self) -> Optional[tuple[list[str], list[str]]]:
        """解析构造函数调用语句。"""
        # 类型文本按**声明位置**的扫描器取（GlobalParser._parse_type）：本语句也
        # 可能在表达式解析器实例上运行（282轮B9放开后，表达式层的闭包体内的
        # `Box b = Box(...);`走到这里），而ExprParser遮蔽了_parse_type（返回
        # TYPE_REF命令而非类型文本）
        cls_name = GlobalParser._parse_type(self)
        if cls_name is None:
            return None
        if not self._match_type("IDENTIFIER"):
            self._raise_unexpected_token("Expected identifier. ", expected="an identifier")
            return None
        var_name = self._get_current().text
        self._next()
        expr_tokens = self._collect_until(["SEMICOLON"], track_nesting=True)
        if expr_tokens is None:
            return None
        expr_tokens = [Token(cls_name, ["IDENTIFIER"], self._src_info.copy())] + expr_tokens
        raw_command = self._add_parsing_slice(expr_tokens)
        decl_command: list[str] = [
            "MAKE STMT DECL" + (f" {NESTED_DECL_MARKER}" if self._decl_in_nested_scope() else "")]
        command: list[str] = decl_command + [
            f"MAKE EXPR TYPE_REF {cls_name}", f"CALL ADD_VAR {var_name}",
            raw_command, "CALL SET_VAR_VALUE", "CALL FINISH"
        ]
        # self._expr_count += 1
        symbol = [f"{cls_name}%{var_name}"]
        return command, symbol

    @_set_loc_command
    def _parse_decl_stmt(self, pure_decl_expected: Optional[bool] = None) -> Optional[tuple[list[str], list[str]]]:
        """解析变量声明语句（类型 名称 = 表达式;）。"""
        start_pos: int = self._current
        in_nested_scope: bool = self._decl_in_nested_scope()
        # `auto`只允许函数体内带初始值的局部变量（见开发疑问记录239二.11）。
        # _block_depth为0说明本语句是模块级定义的直接语句（_parse_const_def包裹的
        # 模块级变量），此时按"非局部位置"报出：原先模块级`auto g = 5;`一路走到
        # 后端读符号表条目（auto%g）才报`Type auto not found`，且位置丢失
        # （line 0 col 0）。模块级**块内**的声明与闭包体内的声明不走这里或不在
        # 深度0上——它们与函数体内一样是局部作用域（实测可用），不在此列
        # （见开发疑问记录240二.4）
        name_results = self._parse_type_name_list(["ASSIGN", "SEMICOLON"],
                                                  allow_auto=self._block_depth > 0)
        if name_results is None:
            return None
        name_command, symbol = name_results
        decl_command: list[str] = [
            "MAKE STMT DECL" + (f" {NESTED_DECL_MARKER}" if in_nested_scope else "")]
        if self._match_type("L_BRACKET"):
            if pure_decl_expected is not None and not pure_decl_expected:
                self._raise_unexpected_token("Pure declaration expected. ", expected="a declaration")
                return None
            if len(name_command) > 3:
                self._raise_unexpected_token()
                return None
            self._back_to(start_pos)
            return self._parse_constructor_call_stmt()
        if self._match_type("SEMICOLON"):
            if pure_decl_expected is not None and not pure_decl_expected:
                self._raise_unexpected_token()
                return None
            if any(entry.startswith("auto%") for entry in symbol):
                # 没有初始值的`auto 名称;`：没有可供推断类型的表达式，是编译错误。
                # 原先该声明一路走到后端：AUTO_TYPE_REF生成未解析的AutoTypeName，
                # statement.finish在_var_value为None时提前返回，错误推迟到"使用
                # 该变量"时才以`Can not infer type.`报出（不用则静默通过）。此处
                # 按声明位置报出（见开发疑问记录239二.11）。
                self._back_to(start_pos)
                self._raise("Can not infer variable type. "
                            "(an 'auto' declaration needs an initializer)")
                return None
            self._next()
            return decl_command + name_command + ["CALL FINISH"], symbol
        if not self._match_type("ASSIGN"):
            if pure_decl_expected is not None and pure_decl_expected:
                self._raise_unexpected_token()
                return None
            self._raise_unexpected_token()
            return None
        self._next()
        # track_nesting：初始值可以是对象更新表达式（`int[] b = a => { [1] = 10; };`），
        # 块内的`;`不是语句的结束记号，否则表达式切片在块中途被截断
        # （见开发疑问记录207五.6）
        expr_results = self._collect_until(["SEMICOLON"], track_nesting=True)
        if expr_results is None:
            return None
        if not self._match_type("SEMICOLON"):
            self._raise_unexpected_token()
            return None
        self._next()
        expr_commands = self._add_parsing_slice(expr_results)
        # self._expr_count += 1
        # `函数类型 f = 重载名;`：把声明的函数类型**先于初始值表达式**发给后端
        # （配对清除在该语句的值之后）。重载名在符号表里没有无类型的默认键，初始值
        # 求值时解析不出被引用的是哪个重载（原先报`Name ov is not defined.`）；
        # 44.txt按`(int32) -> (int32) f = ov;`改写的建议正是让后端按声明的类型
        # 选出唯一重载（见开发疑问记录240二.3）。只对"单个目标、类型是函数类型"
        # 发：多目标解包时各目标的值与类型列表不对应；非函数类型（如元素是函数
        # 类型的数组）也会发，后端按类型自行判定，配对由CLEAR保证。
        # 类型命令按前缀在列表里找：name_command首元素是_set_loc_command补的
        # SET_INFO行（不是第0个命令）
        decl_func_type: list[str] = []
        if len(symbol) == 1:
            for type_command in name_command:
                if type_command.startswith("MAKE EXPR TYPE_REF ") and "->" in type_command:
                    decl_func_type = [type_command.replace(
                        "MAKE EXPR TYPE_REF ", "CALL SET_DECL_FUNC_TYPE ", 1)]
                    break
        return decl_command + decl_func_type + [expr_commands, "CALL SET_VAR_VALUE"] \
            + (["CALL CLEAR_DECL_FUNC_TYPE"] if len(decl_func_type) > 0 else []) \
            + name_command + ["CALL FINISH"], symbol

    @_set_loc_command
    def _parse_decl_assign_op_stmt(self) -> Optional[tuple[list[str], list[str]]]:
        """
        解析语句（声明/赋值/操作语句的统合入口）。

        pure_decl_stmt = type_name_list SEMICOLON; -- 纯声明语句
        decl_stmt = type_name_list ASSIGN expr SEMICOLON; -- 声明语句
        assign_stmt = name_list ASSIGN expr SEMICOLON; -- 赋值语句
        op_stmt = expr SEMICOLON; -- 操作语句
        """
        start_pos: int = self._current
        token_buffer: list[Token] = []
        # 顶层收集语句记号：花括号块（闭包体等）内的分号与fn/sq不终止收集
        brace_count: int = 0
        while self._current < self._tokens_num and \
                not (self._match_type("SEMICOLON") and brace_count == 0) and \
                not (self._match_type("FN") and brace_count == 0
                     and self._starts_func_literal()) and \
                not (self._match_type("SQ") and brace_count == 0
                     and self._starts_func_literal()):
            if self._match_type("L_CURLY_BRACKET"):
                brace_count += 1
            elif self._match_type("R_CURLY_BRACKET"):
                brace_count -= 1
            token_buffer.append(self._get_current())
            self._next()
        if len(token_buffer) == 0:
            if self._current >= self._tokens_num:
                # 记号耗尽（缓冲区一个记号都没收到，且当前就是EOF记号）：没有
                # 可解析的语句。原先无条件_next()会把游标推过EOF记号，随后的
                # _get_current()越界访问记号列表（IndexError，见_next与开发疑问
                # 记录220）。空语句`;`由下方的正常路径消费，不在此列。
                self._raise("Unexpected EOF")
                return None
            self._next()
            return ["MAKE STMT OP"], []
        # C习惯写法的定向诊断（只改报错文本，不改变接受/拒绝判定，见开发疑问记录209五.22）：
        # `for (int i = 0; ...)`、`while (i < 3) { ... }`、`const int C = 3;`、`(int64)x`
        if self.__c_style_stmt_diagnostic(token_buffer, start_pos):
            return None
        is_closure: bool = ("FN" in self._get_current().type or "SQ" in self._get_current().type) \
            and self._starts_func_literal()
        if is_closure and GlobalParser.__is_closure_decl_buffer(token_buffer):
            # 仅`auto 名 = sq/fn(...) -> (...) {...};`的**声明形态**仍由语句层直接
            # 解析（auto目标类型的既有口径，见_parse_closure_stmt）。其余位置——
            # 赋值右值（`result = sq(...) {...};`）、调用实参（`apply(1, sq(...){...})`）、
            # 显式类型声明的初值等——自282.txt三.4(a)的放开起交回普通语句分派：
            # 游标退回语句起点重新收集（赋值/声明路径的_collect_until把整个闭包
            # 字面量收进表达式切片），闭包在表达式层内联展开（见
            # expression_parser._parse_closure_expr）。
            return self._parse_closure_stmt(token_buffer)
        self._back_to(start_pos)
        # 单标识符语句（`a;`、`break;`）：原先在此按"记号缓冲区只有一个IDENTIFIER"
        # 直接返回MAKE STMT OP，但语句缓冲区的收集只前进游标、_back_to又把游标退回了
        # 语句开头，该分支因此既不消费结尾的`;`、也不经过表达式的正常解析——外层
        # "逐语句"循环（见_parse_block_stmt）在同一位置反复解析同一条语句，既不报错
        # 也不前进，编译器于是死循环、内存持续增长（见开发疑问记录209）。
        # 语句缓冲在此只剩一个标识符时，一律交给_parse_op_stmt按"表达式语句"处理
        # （与`print("x");`同一条路径）：它消费结尾的`;`，缺`;`时报`Unexpected EOF`，
        # 与本文档的`op_stmt = expr SEMICOLON;`一致。
        if GlobalParser._buffer_match_types(token_buffer[:2], ["IDENTIFIER", "IDENTIFIER"]):
            return self._parse_decl_stmt()
        if GlobalParser.__starts_with_generic_call(token_buffer):
            # 泛型函数调用语句（如 forEachEach::<T>(...)、control_flow.forEach::<int>(...)）：
            # 点号限定的调用同样要先在此识别——语句分派的"类型-名称段计数"会把
            # `::<`、类型名、逗号、`>` 都计成段（如 control_flow.forEach::<int>(...) 得5段）
            # 而被误判为声明语句，报"Unexpected token: ("（见开发疑问记录204五）
            if self.__is_generic_call(token_buffer):
                return self._parse_op_stmt()
            instantiated_kind: Optional[str] = \
                GlobalParser.__instantiated_member_stmt_kind(token_buffer)
            if instantiated_kind == "expr":
                # 泛型实例类型名+成员的表达式语句（`Box::<int32>.sibs.length();`、
                # `Box::<int32>.count();`，见开发疑问记录242二.7(c)）：类型实参列表
                # 闭合后紧跟`.成员`的语句只可能是表达式语句——声明语句里
                # `名称::<...>`之后要么直接是变量名（`Box::<int32> b;`），要么是
                # 数组后缀（`Box::<int32>[] a;`），不会出现点号。此前这类语句落到
                # 下面的_parse_decl_stmt，在成员后的`(`/`;`处报`Unexpected token`；
                # 而同一表达式放在值位置（`int32 n = Box::<int32>.count();`）能正常
                # 解析，报错位置与真实原因无关。
                return self._parse_op_stmt()
            if instantiated_kind != "assign":
                return self._parse_decl_stmt()
            # 成员赋值形状（`Box::<int32>.sibs = ...;`）不在此返回：落到下面的
            # 成员赋值分支处理（把接收者剥去类型实参后按类名给出"静态成员只读"
            # 的定向报错，与`Counter.total = 9;`同一口径）
        # 就地元素赋值（`a[i] = v;`、`s[0] = "x";`）的定向诊断（见开发疑问记录237二.2）：
        # 数组与字符串都是值类型，本语言没有就地元素赋值，正确写法是对象更新式
        # （`b = a => { [i] = v; }`，见手册"对象更新操作符"一节）。该形状原先被
        # "类型-名称段计数"误判为声明语句（`a[i]`数出多段、`=`及右侧表达式又各计
        # 一段），在`=`处报`Unexpected token: =`——看不出真实原因，也看不出改写方向。
        # 判定只看语法形状（见__inplace_element_assign_pos）：合法写法都不命中
        # ——`a[i] == v;`的`==`是EQ不是ASSIGN，`boxes[0].show();`没有`=`，
        # `int32[] a = ...`的方括号为空组且`]`后是变量名。报错位置取那个`=`记号
        # （与236轮"位置指向真实原因"同一口径），不指到下标内部。
        # 位置在泛型分支之后：以`名称::<...>`开头的语句（含泛型的声明）由上一分支
        # 处理，不会走到这里（那里的C风格数组后缀`名称::<T> 变量[3] = ...`不报本诊断）。
        inplace_pos: int = GlobalParser.__inplace_element_assign_pos(token_buffer)
        if inplace_pos >= 0:
            assign_info: SourceInfo = token_buffer[inplace_pos].src_info
            self._src_info.set_loc(*assign_info.location_tuple)
            self._src_info.set_text(assign_info.src_text)
            self._raise("Arrays and strings are value types: there is no in-place element "
                        "assignment; build the updated value instead. For an array, use the "
                        "object update form 'b = a => { [i] = v; }'.")
            return None
        if GlobalParser._buffer_match_types(token_buffer[:2], ["SUPER", "ASSIGN"]):
            # 父类构造调用语句（super = 父类名(...);，见开发疑问记录107）
            return self._parse_super_assign_stmt()
        if GlobalParser._buffer_match_types(token_buffer[:2], ["IDENTIFIER", "ASSIGN"]) or \
                GlobalParser._buffer_match_types(token_buffer[:2], ["IDENTIFIER", "COMMA"]) or \
                (GlobalParser._buffer_match_types(token_buffer[:2], ["THIS", "DOT"]) and
                 GlobalParser.__starts_with_assign_target(token_buffer)):
            # this开头的语句只有确实是成员赋值（this.成员 = 值;，见
            # __starts_with_assign_target）时才走赋值语句：语句形态的成员方法调用
            # `this.方法(...);`前两个记号同样是[THIS, DOT]，若一并送进赋值语句解析，
            # _parse_id_list会在消费掉this.方法后于`(`处报"Unexpected token"，
            # 且解析游标停在原地、后续记号错位解释（见开发疑问记录206）
            return self._parse_assign_stmt()
        if GlobalParser._buffer_match_types(token_buffer[:2], ["THIS", "DOT"]):
            # 以this开头的语句，最外层带`=`但不是合法的赋值目标（如this.成员.成员 = ...;）：
            # 语言只支持直接成员赋值，此处明确报出。若放任它落到下面的"类型-名称段计数"，
            # 段数会把`=`右侧的记号一并计成段而误判为声明语句，报出与真实原因无关的错误；
            # 最外层没有`=`的（this.方法(...)、this.成员.方法(...)等）则继续往下走，
            # 由"类型-名称段计数"交给操作语句按表达式处理（见开发疑问记录206）
            assign_pos: int = GlobalParser.__top_level_assign_pos(token_buffer)
            if assign_pos >= 0:
                target: str = "".join(token.text for token in token_buffer[:assign_pos])
                self._raise(f"Member assignment target must be a direct member of the receiver: "
                            f"'{target}' can not be assigned (only 'this.member = ...' is "
                            f"supported; for a member of a member, write the value back with a "
                            f"cpart block or assign through the object update operator).")
                return None
        if GlobalParser.__is_update_expr_stmt(token_buffer):
            # 语句形式的对象更新表达式（expr => { ... };）：其中更新项的 `=` 与
            # 源表达式后的 `(` 会使"类型-名称段计数"把它误判为声明语句，故先行
            # 识别（见开发疑问记录142）
            return self._parse_op_stmt()
        member_target: Optional[str] = self.__member_assign_target(token_buffer)
        if member_target is not None and member_target not in self._imports:
            # 非this接收者的成员赋值（`slice s = 1:3; s.step = -1;`、`o.inner.v = 5;`）：
            # 语言只支持直接给本对象的成员赋值（this.成员 = 值），其它接收者的成员
            # 赋值原先落到下面的"类型-名称段计数"、被当成声明语句（`s.step`读作限定
            # 类型名），在`=`处报`Unexpected token: =`——用户看不出真实原因，也不知道
            # 改用哪种写法（见开发疑问记录209二.4）。
            # 目标是导入的模块符号时（`viola.os.O_CREAT = 1;`）不在此列：那是给模块级
            # 常量赋值，报错交由原路径给出（见负例neg_assign_to_imported_constant）
            receiver: str = member_target.rsplit(".", 1)[0]
            member: str = member_target.rsplit(".", 1)[1]
            # 接收者是泛型实例类型名（`Box::<int32>`，见开发疑问记录242二.7(c)）时，
            # 查符号表与类成员表都要用**剥去类型实参**的类名（`Box`）：类在
            # _symbol_types/类成员表里按声明名登记；报文里仍用源码里写的完整文本
            receiver_lookup: str = GlobalParser.__strip_type_args(receiver)
            if self._symbol_types.get(receiver_lookup, ("", []))[0] in ("CLASS", "TYPE_ALIAS"):
                # 接收者是类型名（`Counter.total = 9;`、`MyInt.x = 1;`；导入的类写成
                # `模块.类名.成员`时 receiver 是限定名，"CLASS"/"TYPE_ALIAS"同样命中）：
                # 类型名不是值，这类赋值要么是静态成员（本版本只读，见开发疑问记录
                # 224二.5）、要么是把成员当成类上的存储位置，两者都不成立。原先在这里
                # 统一推荐的对象更新式对类型名同样不成立——照着推荐改写成
                # `Counter => { .total = 9; }`会生成把类型名当表达式的非法C
                # （`$$_N->total = main$Counter->total;`，见开发疑问记录223五H7）。
                # 故单独报出原因，不再推荐那个不成立的写法（与后端_check_src_is_value
                # 对`类名 => {...}`的报错同一口径）。
                # 前端登记的类成员表（__register_class_member）能区分成员的静态性，
                # 两类成员分别给精确文案（见开发疑问记录225二.3）：静态成员在本
                # 版本只读（见开发疑问记录224二.5，改为"用unsafe设施"的指引）；
                # 实例成员不是类上的存储位置，要经对象（类内的`this.成员 = ...`，
                # 或一个对象值的更新式）赋值——注意不能把接收者（类名）代进更新式，
                # 那个改写本身不成立。成员未登记（类由其它模块导入、或名字写错）
                # 时退回不区分静态性的通用文案。
                member_info: Optional[tuple[bool, bool]] = \
                    self.__class_member_info(receiver_lookup, member)
                if member_info is not None:
                    is_static, is_method = member_info
                    if is_static and is_method:
                        self._raise(f"'{member_target}' is a static method: it can not be assigned "
                                    f"through a class name (a class name is not a value).")
                        return None
                    if is_static:
                        self._raise(f"Static members are read-only: '{member_target}' can not be "
                                    f"assigned (a class name is not a value; static members can not be "
                                    f"written in this version. For mutable storage use an instance "
                                    f"member, or an 'unsafe' member of a wrapper class).")
                        return None
                    self._raise(f"'{member_target}' is an "
                                f"{'instance method' if is_method else 'instance member'}: it can "
                                f"not be assigned through a class name (a class name is not a value). "
                                f"Assign it inside the class with 'this.{member} = ...', or through an "
                                f"object value with 'obj => {{ .{member} = <value>; }}'.")
                    return None
                self._raise(f"Members can not be assigned through a class name: '{member_target}' "
                            f"(a class name is not a value; static members are read-only in this "
                            f"version). Write through an instance member or a cpart block instead.")
                return None
            if receiver_lookup not in self._symbol_types and \
                    any(k.startswith(receiver_lookup + ".") for k in self._symbol_types):
                # 接收者是**模块路径**（`viola.os.x = 1;`）：导入的符号以
                # `<模块路径>.<符号名>`的形式登记在_symbol_types里，故按前缀判定
                # （receiver自身不是已登记符号时才算模块）。模块不是值，照旧推荐
                # 的对象更新式不成立，只报原因
                self._raise(f"Members can not be assigned on '{receiver}': it is a module path, "
                            f"not a value (only 'this.member = ...' and updating a member of an "
                            f"object value are supported).")
                return None
            receiver_kind: str = self._symbol_types.get(receiver, ("", []))[0]
            if receiver_kind in ("ENUM", "FUNCTION") or receiver in self._imports:
                # 接收者是**非值的具名符号**：枚举名（`Color.RED = 1;`）、函数名
                # （`f.x = 1;`）、模块名（`viola.os.x = 1;`，见_imports）。照旧推荐
                # 的对象更新式对一个不是对象的接收者同样不成立，照着改写会在下一处
                # 报别的错（`Name viola is not defined.`/`Type Color ... is not an
                # object.`，见开发疑问记录224五的agHunt224实证）——故与类型名同一
                # 口径：只报原因，不给不成立的改写建议。
                self._raise(f"Members can not be assigned on '{receiver}': it is a "
                            f"{'module' if receiver in self._imports else ('enum' if receiver_kind == 'ENUM' else 'function')} "
                            f"name, not a value (only 'this.member = ...' and updating a member of "
                            f"an object value are supported).")
                return None
            if receiver_lookup.split(".")[0] in self._symbol_types and \
                    self._symbol_types[receiver_lookup.split(".")[0]][0] in ("CLASS", "TYPE_ALIAS"):
                # 接收者是"类型名.成员"（`Counter.get.r = 1;`，如静态方法/静态属性的成员
                # 访问）：链上第一段是类型名，整个接收者不是值，同样不推荐对象更新式
                self._raise(f"Members can not be assigned through a class name: '{member_target}' "
                            f"(only the members of an object value can be updated).")
                return None
            self._raise(f"Member assignment outside 'this' is not supported: '{member_target}' can not "
                        f"be assigned (only 'this.member = ...' can be assigned directly). To set a "
                        f"member of another object, use the object update form: "
                        f"'{receiver} => {{ .{member} = <value>; }}'.")
            return None
        segments_num = self.__get_segments_num(token_buffer)
        if segments_num is None:
            return None
        if segments_num > 1:
            return self._parse_decl_stmt()
        if GlobalParser.__starts_with_tuple_decl(token_buffer):
            # 元组类型的声明（`(int, int) t;`、`(int, int) x = (1, 2);`）：
            # 段计数只在`=`之后才有第二段，故裸声明会落到操作语句并被表达式
            # 解析器按"括号表达式 + 标识符"报错。此处按形状先行识别
            # （见__starts_with_tuple_decl与开发疑问记录209一.2(c)）
            return self._parse_decl_stmt()
        return self._parse_op_stmt()

    def _split_call_args(self, tokens: list[Token]) -> Optional[list[tuple[Optional[str], list[Token]]]]:
        """把装饰器的实参记号按顶层逗号拆成（关键字名或None，记号切片）列表。

        拆分规则与expression_parser._parse_arg_list同一口径（见开发疑问记录
        68二.7/B17）：括号/方括号/花括号与泛型尖括号内的逗号不是分隔符；
        位置实参跟在关键字实参之后是编译错误。空表（`@dec()`）返回空列表。
        :param tokens: 实参表内层的记号（不含首尾括号）。
        :return: 每项为(关键字名或None，该实参的记号切片)；语法错时返回None。
        """
        if len(tokens) == 0:
            # `@dec()`：空实参表（调用只带隐式的原函数实参）
            return []
        args: list[tuple[Optional[str], list[Token]]] = []
        seen_kwarg: bool = False
        start: int = 0
        bracket_count: int = 0
        square_bracket_count: int = 0
        curly_bracket_count: int = 0
        angle_bracket_count: int = 0
        index: int = 0
        while index <= len(tokens):
            is_end: bool = index == len(tokens)
            if not is_end:
                token_type: str = tokens[index].type[0]
                if "L_BRACKET" in token_type:
                    bracket_count += 1
                elif "R_BRACKET" in token_type:
                    bracket_count -= 1
                elif "L_SQUARE_BRACKET" in token_type:
                    square_bracket_count += 1
                elif "R_SQUARE_BRACKET" in token_type:
                    square_bracket_count -= 1
                elif "L_CURLY_BRACKET" in token_type:
                    curly_bracket_count += 1
                elif "R_CURLY_BRACKET" in token_type:
                    curly_bracket_count -= 1
                elif "GENERIC_START" in token_type:
                    angle_bracket_count += 1
                elif "GT" in token_type and angle_bracket_count > 0:
                    angle_bracket_count -= 1
                elif "RSHIFT" in token_type and angle_bracket_count >= 2:
                    angle_bracket_count -= 2
                elif "COMMA" in token_type and bracket_count == 0 and square_bracket_count == 0 \
                        and curly_bracket_count == 0 and angle_bracket_count == 0:
                    is_end = True
            if is_end:
                arg_tokens: list[Token] = [t for t in tokens[start:index]
                                           if not (t.type[0] in ("_BLANK", "_COMMENT"))]
                if len(arg_tokens) == 0:
                    self._raise("Empty decorator argument: write an expression between the commas "
                                "of the decorator's argument list.")
                    return None
                kwarg_name: Optional[str] = None
                if len(arg_tokens) >= 2 and "IDENTIFIER" in arg_tokens[0].type \
                        and "ASSIGN" in arg_tokens[1].type:
                    kwarg_name = arg_tokens[0].text
                    arg_tokens = arg_tokens[2:]
                    if len(arg_tokens) == 0:
                        self._raise(f"Missing value for keyword argument '{kwarg_name}' in the "
                                    "decorator's argument list.")
                        return None
                if kwarg_name is None and seen_kwarg:
                    self._raise("Positional argument follows keyword argument: all positional "
                                "arguments must come before the keyword arguments.")
                    return None
                seen_kwarg = seen_kwarg or kwarg_name is not None
                args.append((kwarg_name, arg_tokens))
                start = index + 1
            index += 1
        return args

    def _parse_decorator_type_args(self) -> Optional[list[str]]:
        """解析装饰器名的泛型实参表（`::<T1, T2>`，282.txt三.4(b)的放开）。

        游标在GENERIC_START（`::<`）上：先扫描到配平的`>`（或一次闭合两层的`>>`）
        做形状校验（花括号/方括号/圆括号内的逗号不是分隔符），再回到首个实参的
        起点按**声明位置**的类型扫描器逐个解析出类型文本（_parse_type会做导入名
        限定与嵌套层数检查）。类型实参以文本进`MAKE EXPR TYPE_REF <文本>`——后端
        的类型名解析器接受全部类型文本形状（元组/数组/泛型/函数类型），与
        TypeRef.from_name同一入口。
        :return: 每个类型实参的类型文本；语法错时返回None。
        """
        self._next()
        start: int = self._current
        first_start: int = self._current
        slice_bounds: list[tuple[int, int]] = []
        angle: int = 1
        bracket: int = 0
        square: int = 0
        curly: int = 0
        arg_start: int = self._current
        index: int = self._current
        while index < self._tokens_num:
            token_type: str = self._tokens[index].type[0]
            if token_type in ("_BLANK", "_COMMENT"):
                index += 1
                continue
            if "GENERIC_START" in token_type:
                angle += 1
            elif "GT" in token_type:
                if angle == 1:
                    slice_bounds.append((arg_start, index))
                    start = index
                    break
                angle -= 1
            elif "RSHIFT" in token_type:
                if angle == 2:
                    # `>>`一次闭合两层：本层是最后一层
                    slice_bounds.append((arg_start, index))
                    start = index
                    break
                angle -= 2
            elif "L_BRACKET" in token_type:
                bracket += 1
            elif "R_BRACKET" in token_type:
                bracket -= 1
            elif "L_SQUARE_BRACKET" in token_type:
                square += 1
            elif "R_SQUARE_BRACKET" in token_type:
                square -= 1
            elif "L_CURLY_BRACKET" in token_type:
                curly += 1
            elif "R_CURLY_BRACKET" in token_type:
                curly -= 1
            elif "COMMA" in token_type and angle == 1 and bracket == 0 and square == 0 and curly == 0:
                slice_bounds.append((arg_start, index))
                arg_start = index + 1
            index += 1
        else:
            self._raise_unexpected_token(expected="'>'")
            return None
        if angle != 1 or not slice_bounds:
            self._raise_unexpected_token(expected="'>'")
            return None
        # 形状校验通过：回到首个实参的起点，按类型文本逐个解析
        self._back_to(first_start)
        type_texts: list[str] = []
        for _, bound in slice_bounds:
            type_text: Optional[str] = GlobalParser._parse_type(self)
            if type_text is None:
                return None
            type_texts.append(type_text)
        # 游标越过收尾的`>`（_next顺带跳过空白/注释）
        self._current = start
        self._next()
        return type_texts

    @_set_loc_command
    def _parse_decorated_func(self, prefixes: list[str]) -> Optional[tuple[list[str], list[str]]]:
        """解析装饰的模块级函数定义（0.2，见281.txt二与versions_dev_plan_zh.md"语法"）。

        语法：`@名字`或`@名字(实参...)`（叠加任意多次，实参表可带关键字实参），
        之后必须是一个模块级`fn`/`sq`定义。计划示例：

            @decorator
            fn divmod(int32 a, int32 b) -> (int32 divResult, int32 modResult) { ... }

        降露（281.txt二.1已勘察确认的命令形态；全部复用既有机制，后端零改动）：
        - 原函数编译为**匿名闭包定义**（`MAKE EXPR CLOSURE`+`MAKE DEF FN/SQ
          !ANONYMOUS`，与`auto 名 = sq/fn(...) -> (...) {...};`同一机制）——
          匿名定义不占符号表名字，装饰结果的模块级变量才能占用原函数名；
        - 模块级声明语句`<签名类型> f = 装饰器调用;`：初始值是装饰器调用，
          首实参隐式为原函数的闭包值；叠加按`@a @b f`→`a(b(f))`的CPython口径
          从内到外套（281.txt二.3的裁定：限定名+可选实参表已足够）；
        - 此后`f(...)`经函数值变量的结构体调用分派到装饰结果。

        体内语义按281.txt二.1的裁定取(b)：`fn`的副作用**在被裁剪之后再被装饰**——
        匿名DEF保持原函数的关键字（`fn`→FN按需裁剪、`sq`→SQ全保留）。

        递归按281.txt二.4的裁定支持：变量先于初始值表达式登记（`CALL ADD_VAR`
        在表达式命令之前），被装饰函数体内对自身名字的引用解析到**装饰后的**
        模块级变量，运行期经结构体调用走装饰结果（与CPython"递归也走装饰后的
        名字"一致）；该引用在闭包体内求值（非模块初始化期），不参与"模块级
        变量先用后声明"检查（运行期变量必已定值——装饰语句先于任何调用完成）。

        边界（281.txt二.2/二.5的裁定）：`export`与`@`的组合暂不支持（定向报错；
        裁定"可以暂缓，但应当在0.3之前完成"）；只支持模块级`fn`/`sq`（类与方法
        的装饰涉及虚表与方法解析，后续轮次再做）。泛型参数：装饰的函数编译为
        匿名闭包、闭包没有自己的泛型参数表，故在此定向报错。
        """
        unexpected: list[str] = list(filter(
            lambda p: p not in ["public", "protected", "private"], prefixes))
        if len(unexpected) > 0:
            if "export" in unexpected:
                # 281.txt二.5的裁定：export+@的组合暂不支持，待基础形态落地后再扩展
                # （导出的应是装饰后的函数值变量，现行.vlasymtab按FunctionName登记的
                # 函数导出机制要支持"导出函数值变量"才能放开）
                self._raise("A decorated function can not be exported: the export of a "
                            "decorated function is not supported yet (it exports a function "
                            "value variable, not a function). Remove 'export' or the decorator "
                            "for now.")
                return None
            if "cpart" in unexpected:
                self._raise("The cpart function can not be decorated: a cpart function has no "
                            "Viola body to compile as a closure.")
                return None
            self._raise(f"Unexpected prefix for decorated function: {' '.join(unexpected)}")
            return None
        # 记录头取本定义的首记号（第一个`@`）的位置（见_record_head与_parse_const_def）
        record_start: tuple[int, int, int, int] = self._get_current().src_info.location_tuple
        # 装饰器链：按源码顺序收集（最外层在前），降露时从内到外套
        decorators: list[tuple[list[Token], Optional[list[tuple[Optional[str], list[Token]]]]]] = []
        while self._match_type("MATMUL"):
            # `@`与matmul运算符共用一个记号：定义起点处（前缀之后、fn/sq之前）
            # 只有装饰器一种解释，函数体内与表达式里的`@`照旧按matmul解析
            self._next()
            name_start: int = self._current
            name: Optional[str] = self._parse_name()
            if name is None or name == "":
                self._raise_unexpected_token(expected="a decorator name")
                return None
            name_tokens: list[Token] = self._tokens[name_start:self._current]
            call_args: Optional[list[tuple[Optional[str], list[Token]]]] = []
            # 装饰器名的泛型实参表（可省略，282.txt三.4(b)的放开）：`@dec::<int32>`
            type_args: Optional[list[str]] = None
            if self._match_type("GENERIC_START"):
                type_args = self._parse_decorator_type_args()
                if type_args is None:
                    return None
            if self._match_type("L_BRACKET"):
                # 实参表（可省略）：收集配平的`(...)`内层记号，交给表达式解析器
                # 解析每个实参（与模块级初值同一套RAW机制）
                self._next()
                inner_tokens: Optional[list[Token]] = self._collect_until(["R_BRACKET"], track_nesting=True)
                if inner_tokens is None:
                    return None
                if not self._match_type("R_BRACKET"):
                    self._raise_unexpected_token(expected="')'")
                    return None
                self._next()
                call_args = self._split_call_args(inner_tokens)
                if call_args is None:
                    return None
            decorators.append((name_tokens, type_args, call_args))
        if self._match_type("FN"):
            func_type: str = "FN"
        elif self._match_type("SQ"):
            func_type = "SQ"
        else:
            self._raise_unexpected_token(
                suffix=" (a decorator must be followed by a module-level function definition: "
                       "write 'fn name(...) -> (...) { ... }' or 'sq name(...)')")
            return None
        # 先读出函数名（名字属于装饰结果的模块级变量），并检查它不与类型名相撞
        # （与_parse_func_decl的模块级函数同一口径，见开发疑问记录53二.2的答复）
        saved_pos: int = self._current
        self._next()
        if not self._match_type("IDENTIFIER"):
            self._raise_unexpected_token(expected="a function name")
            return None
        decorated_name: str = self._get_current().text
        self._next()
        if self._match_type("GENERIC_START"):
            self._raise(f"A decorated function can not declare generic parameters: it is compiled "
                        f"as an anonymous closure, and {decorated_name} is declared as a "
                        "module-level variable of function type.")
            return None
        self._back_to(saved_pos)
        self._shadow_import(decorated_name)
        existing_symbol_type: Optional[tuple[str, list[str]]] = self._symbol_types.get(decorated_name)
        if existing_symbol_type is not None and \
                existing_symbol_type[0] in ("CLASS", "TYPE_ALIAS", "ENUM"):
            self._raise(
                f"Type {decorated_name} and module-level function {decorated_name} cannot share a name.")
            return None
        # 原函数编译为匿名闭包（名字记号由_parse_func_decl的consume_name路径消费）
        closure_result: Optional[tuple[list[str], list[str]]] = \
            self._parse_func([], func_type, True, True, consume_name=True)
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
        # 闭包的返回表允许auto（is_closure路径，见_parse_func）——装饰结果的变量类型
        # 是源码写下的签名，auto推断不出来，故在此拒绝
        ret_items: list[str] = closure_symbol[3].split("%") if closure_symbol[3] != "" else []
        for ret_type in ret_items[::2]:
            if ret_type == "auto":
                self._raise("'auto' is not allowed in the return list of a decorated function: "
                            "the decorated name is declared with the written signature, so the "
                            "return types must be explicit.")
                return None
        # 签名类型文本（无空格——它要写进按空白切分的命令流，见_parse_type的说明）：
        # 形参/返回项的载荷是`类型%名字`交替，类型在偶数位
        arg_items: list[str] = closure_symbol[2].split("%") if closure_symbol[2] != "" else []
        sig_text: str = "(" + ",".join(arg_items[::2]) + ")->(" + ",".join(ret_items[::2]) + ")"
        # 装饰器调用表达式：叠加按CPython口径`@a @b f`→`a(b(f))`（最上层的
        # 装饰器是最外层包装），首实参是闭包值。闭包实参是内联命令（表达式
        # 解析器不接受闭包字面量，见_parse_closure_expr）；其余实参与被调方
        # 名字走RAW切片（与模块级初值同一机制，导入名限定与关键字实参都由
        # 表达式解析器照常处理）
        def build_decorated_call(index: int) -> list[str]:
            if index == len(decorators):
                # 最内层：原函数的闭包值
                return ["MAKE EXPR CLOSURE"] + closure_commands + ["CALL SET_DEF"]
            dec_name_tokens, dec_type_args, dec_args = decorators[index]
            result: list[str] = ["MAKE EXPR CALL_OP"]
            result += build_decorated_call(index + 1)
            result.append("CALL ADD_ARG")
            if dec_args is not None:
                for kwarg_name, arg_tokens in dec_args:
                    result.append(self._add_parsing_slice(arg_tokens))
                    result.append("CALL ADD_ARG" if kwarg_name is None else f"CALL ADD_ARG {kwarg_name}")
            if dec_type_args is None:
                result.append(self._add_parsing_slice(dec_name_tokens))
                result.append("CALL SET_FUNC")
            else:
                # 泛型特化的装饰器名（`@dec::<int32>`）：被调方按表达式位置泛型
                # 调用的命令序列组装（与expression_parser._parse_type的GENERIC_CALL
                # 分支同形），类型实参走RAW切片（实参类型文本由表达式解析器的
                # 类型命令展开）。被调名按导入表改写（裸名/点号链的同一口径，
                # 见_get_import_prefix）后进VARIABLE_REF
                name_segments: list[str] = [t.text for t in dec_name_tokens
                                            if t.type[0] not in ("_BLANK", "_COMMENT") and t.text != "."]
                rewritten_segments: list[str] = self._get_import_prefix(name_segments)
                qualified_name: str = ".".join(rewritten_segments)
                result.append("MAKE EXPR GENERIC_CALL")
                result.append(f"MAKE EXPR VARIABLE_REF auto {qualified_name}")
                result.append("CALL SET_GENERIC_EXPR")
                for type_arg_text in dec_type_args:
                    result.append(f"MAKE EXPR TYPE_REF {type_arg_text}")
                    result.append("CALL ADD_TYPE_ARG")
                result.append("CALL FINISH_GENERIC")
                result.append("CALL SET_FUNC")
            return result
        # 模块级声明语句：变量先登记（递归引用在闭包体内解析到它），初始值是
        # 装饰器调用；函数类型先于初始值登记（CALL SET_DECL_FUNC_TYPE，供被调方
        # 的重载解析按声明类型进行，见_parse_decl_stmt与开发疑问记录240二.3）
        command: list[str] = ["MAKE DEF CONST", "MAKE STMT DECL",
                              f"CALL SET_DECL_FUNC_TYPE {sig_text}",
                              f"MAKE EXPR TYPE_REF {sig_text}",
                              f"CALL ADD_VAR {decorated_name}"] + \
            build_decorated_call(0) + [
            "CALL SET_VAR_VALUE", "CALL CLEAR_DECL_FUNC_TYPE", "CALL FINISH", "CALL SET_STMT",
            "CALL FINISH"]
        symbol: list[str] = [_record_head("VAR", record_start, self._src_info.location_tuple),
                             f"{sig_text}%{decorated_name}"]
        for prefix in prefixes:
            symbol[1] = symbol[1].rstrip() + " " + prefix
        return command, symbol

    @_set_loc_command
    def _parse_def(self) -> Optional[tuple[list[str], list[str]]]:
        """解析顶层定义（声明式函数、过程式函数、类、枚举、常量、类型别名）。"""
        if self._match_type("R_CURLY_BRACKET"):
            # 顶层多出来的`}`：它是一个真实记号，而不是"文件没写完"。原先它落到
            # 常量/模块变量分支，由_collect_until在文件末尾报出
            # `Unexpected EOF: expected ';'`——方向相反：用户会去找"少写了什么"，
            # 而不是"多写了一个`}`"（见开发疑问记录221(d)）。此处直接指出这个
            # `}`。能走到顶层的`}`说明前面各定义的花括号都已配平：少写`}`时它会被
            # 当作那个未闭合块的收尾，所以这里能报出的就是"多写的"。
            # 报错后不前进游标：parse的循环在解析失败时调用_handle_error跳过错误
            # 记号，它保证向前推进（跳过直到FN/SQ/CLASS/ENUM或文件末尾）。
            self._raise_unexpected_token(
                suffix=" (at the module level this '}' has no matching '{': "
                       "the declarations above are already closed, so this '}' is extra)")
            return None
        prefixes = self._parse_prefixes(["ABSTRACT", "CPART", "EXPORT", "STATIC", "FINAL", "UNSAFE", "WRAPPER",
                                         "PUBLIC", "PROTECTED", "PRIVATE"])
        if prefixes is None:
            return None
        if "cpart" not in prefixes and (self._match_type("SQ") or self._match_type("FN")) \
                and any(p in prefixes for p in ("final", "unsafe")):
            # `final fn f(...)` / `unsafe fn f(...)`：final 修饰类/方法、unsafe 修饰
            # 类/成员，自由函数上都没有意义。改前这两个前缀被静默接受、按普通
            # 函数工作（n97/n98 实测，见开发疑问记录247五·D12）；这里与类声明上
            # 的同类检查同一口径报出。（cpart函数走各自的组合检查，报错更具体。）
            bad: list[str] = [p for p in prefixes if p in ("final", "unsafe")]
            self._raise(f"Unexpected prefix for function: {' '.join(bad)}")
            return None
        if "cpart" not in prefixes and (self._match_type("SQ") or self._match_type("FN")) \
                and any(p in prefixes for p in ("static", "wrapper", "abstract")):
            # `static fn/sq`、`wrapper fn/sq`、`abstract fn/sq`：手册只为类成员
            # 描述static、只为类描述wrapper、只为类/类方法描述abstract，自由函数
            # 上没有这些修饰符（开发疑问记录264二.7的B20）。改前它们被静默接受、
            # 按普通函数工作；这里按第一个多余修饰符报出。（cpart函数走各自的
            # 组合检查，报错更具体；模块级`static cpart sq`按C的static语义保留。）
            bad = [p for p in prefixes if p in ("static", "wrapper", "abstract")][0]
            note: str = {
                "static": "static is only allowed on class members",
                "wrapper": "only classes can be wrapper classes",
                "abstract": "only classes and class methods can be abstract",
            }[bad]
            self._raise(f"'{bad}' is not allowed on a free function ({note}).")
            return None
        if self._match_type("USING"):
            # 类型别名只有符号表条目、没有C代码，故不产生定义命令
            result = self._parse_type_alias_def(prefixes)
            if result is None:
                return None
            command, symbol = result
            symbol.append("---")
            return command, symbol
        if self._match_type("MATMUL"):
            # 装饰的模块级函数（0.2，_parse_decorated_func）：`@`与matmul运算符
            # 共用记号，但前缀之后、fn/sq之前的`@`只有装饰器一种解释
            result = self._parse_decorated_func(prefixes)
        elif self._match_type("SQ"):
            if "cpart" in prefixes:
                result = self._parse_c_part_sq(prefixes)
            else:
                result = self._parse_sq(prefixes)
        elif "cpart" in prefixes and self._match_type("L_CURLY_BRACKET"):
            # 模块级的`cpart { ... }`语句：与模块级变量一样包进常量定义
            # （MAKE DEF CONST），其C代码由常量定义插入到文件作用域
            # （见ConstDef.outer_text与CStmt.file_scope_text）。
            # 原先此处落到常量定义分支而被拒（"Unexpected prefix: cpart"），
            # 随后又把C文本当作Viola源码解析（见开发疑问记录200一.5）
            if len(prefixes) > 1:
                self._raise(f"Unexpected prefix for C part: {' '.join(prefixes)}")
                return None
            stmt_result = self._parse_c_part_stmt()
            if stmt_result is None:
                return None
            # 与_parse_def末尾的约定一致：定义须加入源文件（CALL ADD_DEF），
            # 符号表条目以"---"结尾（该定义本身不贡献符号）
            return (["MAKE DEF CONST"] + stmt_result[0] + ["CALL SET_STMT", "CALL FINISH", "CALL ADD_DEF"],
                    ["---"])
        elif self._match_type("FN"):
            result = self._parse_fn(prefixes)
        elif self._match_type("CLASS"):
            result = self._parse_class(prefixes)
        elif self._match_type("INTERFACE"):
            # interface关键字标记接口类
            result = self._parse_class(prefixes + ["interface"])
        elif self._match_type("ENUM"):
            result = self._parse_enum(prefixes)
        else:
            result = self._parse_const_def(prefixes)
        if result is None:
            return None
        command, symbol = result
        command += ["CALL ADD_DEF"]
        symbol.append("---")
        return command, symbol

    def _parse_elif_stmt(self) -> Optional[tuple[list[str], list[str]]]:
        """解析elif语句。"""
        return self._parse_cond_stmt("ELIF")

    def _parse_else_stmt(self) -> Optional[tuple[list[str], list[str]]]:
        """解析else语句。"""
        return self._parse_cond_stmt("ELSE")

    @_set_loc_command
    def _parse_enum(self, prefixes: list[str]) -> Optional[tuple[list[str], list[str]]]:
        """解析枚举定义。

        语法：`enum 名称 [extends 基于类型] { 项名 [= 值] [, 或 ;] ... }`。
        省略取值的项取前一项的值加一（第一项从0开始）；前一项的取值不是
        整数字面量时代码里无法推算，此时后续项必须显式给出取值。
        基于类型默认为int32，条目格式为`<名称>%<基于类型>`（见开发疑问记录160、171）。
        """
        if len(prefixes) > 0:
            self._raise(f"Unexpected prefix: {' '.join(prefixes)}")
            return None
        self._next()
        if not self._match_type("IDENTIFIER"):
            self._raise_unexpected_token()
            return None
        enum_name: str = self._get_current().text
        based_type: str = "int32"
        self._next()
        if self._match_type("EXTENDS"):
            # `extends`关键字的位置：缺基于类型名时按它报出（见下）
            extends_info: SourceInfo = self._src_info.copy()
            self._next()
            name: Optional[str] = self._parse_name()
            if name is None:
                return None
            if name == "":
                # `enum E extends {`：`_parse_name`没有标识符可读时返回空串
                # （不是None），改前空串一路成为基于类型，后端在默认位置0:0报
                # `Enum E has no based type.`（探针agB/mf_enum_extends_empty，
                # 见开发疑问记录265五·D44）。
                self._src_info.set_loc(*extends_info.location_tuple)
                self._src_info.set_text(extends_info.src_text)
                self._raise("Expected a based type name after 'extends'.")
                return None
            based_type = name
            # _parse_name已消费基础类型名（它越过名称停在下一个记号上），
            # 此处不能再前进：多消费一个记号会吃掉左花括号，枚举体便从第一个
            # 项名开始解析并报"Unexpected token: RED"（见开发疑问记录200）
        if not self._match_type("L_CURLY_BRACKET"):
            # 枚举体必须由`{`开始（见开发疑问记录221(a)）
            self._raise_unexpected_token(expected="'{'")
            return None
        # 模块级本地枚举覆盖同名的导入绑定（须先于重复检查：导入名不算
        # "已存在"，见开发疑问记录53二.2的答复）
        self._shadow_import(enum_name)
        if enum_name in self._symbol_types:
            self._raise(f"Symbol {enum_name} already exists.")
            return None
        # 枚举与类一样是类型名：登记到符号类型表，使其可被导入与限定
        self._symbol_types[enum_name] = "ENUM", []
        # 枚举体左花括号的位置：记号耗尽（枚举体没有配对的`}`）时按它报错，
        # 用户据此定位到"从这个`enum`开始的枚举体没有关闭"（与块体、类体同一
        # 口径，见开发疑问记录221(b)）
        body_open_info: SourceInfo = self._get_current().src_info.copy()
        self._next()
        body_result = self._parse_enum_body(body_open_info, enum_name)
        if body_result is None:
            return None
        # 枚举体解析停在右花括号上
        self._next()
        command: list[str] = [f"MAKE DEF ENUM {enum_name}"] + body_result[0]
        # 枚举项随符号条目一起导出（见开发疑问记录236五的D2）：原先条目只有
        # 名称行，导入方读到的EnumName没有成员表，`Level.HIGH`报
        # `Unknown enum item`（同模块内可用）。项的格式与类属性行一致
        # （`<位置> <类型>%<名称>`），类型位由后端按枚举自身解释
        symbol: list[str] = ["ENUM", f"{enum_name}%{based_type}"] + body_result[1]
        return command, symbol

    @_set_loc_command
    def _parse_enum_body(self, body_open_info: SourceInfo,
                         enum_name: str) -> Optional[tuple[list[str], list[str]]]:
        """解析枚举体（枚举项列表）。

        项之间只允许**分号**（见开发疑问记录257二.4的答复：与对象更新项
        256二.9的口径统一）：最后一项后的分号可省略，尾随分号合法；逗号、
        前导分号与连续分号都是**编译错误**。省略取值的项按递增取值生成。

        body_open_info为本枚举体左花括号的位置：记号耗尽（枚举体没有配对的
        `}`、或是`}`被未终止的块注释吞掉）时按它报错，用户据此定位到"从这个
        `enum`开始的枚举体没有关闭"（与块体、类体同一口径，见开发疑问记录
        221(b)）。

        返回的第二项是**符号条目**里的枚举项行（见_parse_enum与开发疑问记录
        236五的D2）：格式与类属性行一致（`<位置> <枚举名>%<项名>`），导入方
        据此重建成员表；原先条目里没有成员，`from lib import Level; Level.HIGH`
        报`Unknown enum item`（同模块内可用）。
        """
        command: list[str] = []
        symbol: list[str] = []
        next_value: Optional[int] = 0
        # 自上一项/块开始以来是否已经写入过一项（用于区分前导/连续分隔符）
        item_count: int = 0
        # 刚写完一项、尚未消费其后的分隔符
        after_item: bool = False
        while True:
            if self._match_type("R_CURLY_BRACKET"):
                break
            if self._current >= self._tokens_num:
                # 原先只报裸的`Unexpected EOF`，用户不知道缺的是`}`、也不知道
                # 该从哪里找起；现在补上"期望记号"并把位置指到枚举体的左花括号
                self._src_info.set_loc(*body_open_info.location_tuple)
                self._src_info.set_text(body_open_info.src_text)
                self._raise(f"Unexpected EOF: expected '{_END_TOKEN_TEXTS['R_CURLY_BRACKET']}'")
                return None
            if self._match_type("SEMICOLON"):
                if item_count == 0:
                    self._raise("Enum items can not start with ';': write the first item "
                                "directly after '{' (the enum body separates items with ';', "
                                "and the last item needs no separator)")
                    return None
                if not after_item:
                    self._raise("Unexpected ';' in the enum body: two separators in a row "
                                "(or a trailing one is fine, but an empty item is not)")
                    return None
                self._next()
                after_item = False
                continue
            if self._match_type("COMMA"):
                self._raise("The enum body separates its items with ';', not ',': "
                            "write 'A = 1; B = 2' (the last item needs no separator)")
                return None
            if after_item and self._match_type("IDENTIFIER"):
                # 上一项之后既没有分号也不是'}':只允许分号作分隔符（第257轮起，
                # 见开发疑问记录257二.4的答复）。改前换行/空白即可分隔，
                # `enum E { A B }`被静默接受
                self._raise(f"The enum body separates its items with ';': "
                            f"'{self._get_current().text}' follows the previous item "
                            f"without a separator (the last item needs no separator)")
                return None
            if not self._match_type("IDENTIFIER"):
                self._raise_unexpected_token()
                return None
            item_name: str = self._get_current().text
            item_line, item_col, _, _ = self._get_current().src_info.location_tuple
            self._next()
            if self._match_type("ASSIGN"):
                self._next()
                # track_nesting：取值表达式里的逗号/分号可能是函数实参分隔符或
                # 对象更新项分隔符（`A = f(1, 2)`），只有顶层的那一个是枚举项
                # 的分隔符（见开发疑问记录257二.4；原先不跟踪嵌套，逗号一律
                # 结束取值，合法实参被当成枚举项分隔符）
                value_tokens: Optional[list[Token]] = self._collect_until(
                    ["COMMA", "SEMICOLON", "R_CURLY_BRACKET"], track_nesting=True)
                if value_tokens is None:
                    return None
                if len(list(filter(lambda t: not t.type[0].startswith("_"), value_tokens))) == 0:
                    self._raise("Expected a value for the enum item.")
                    return None
                # 漏写分隔符的带取值形状：`A = 1`换行`B = 2`——值记号一直收到`}`
                # 或分隔符，`B = 2`被整段收进A的值表达式，后端只会报无关的
                # `Unexpected token: B`。表达式里不允许赋值（命名实参的`=`在
                # 括号内），故值记号中**深度0**的ASSIGN说明下一项没有分隔符，
                # 按项名给出定向诊断（第257轮起，见开发疑问记录257二.4的答复）
                missing_prev: Optional[Token] = self._enum_value_missing_separator(value_tokens)
                if missing_prev is not None:
                    self._src_info.set_loc(*missing_prev.src_info.location_tuple)
                    self._src_info.set_text(missing_prev.src_info.src_text)
                    self._raise(f"The enum body separates its items with ';': "
                                f"'{missing_prev.text}' follows '{item_name}' without a "
                                f"separator (the last item needs no separator)")
                    return None
                command.append(self._add_parsing_slice(value_tokens))
                command.append(f"CALL ADD_ENUM {item_name}")
                explicit_value: Optional[int] = GlobalParser._literal_int_value(value_tokens)
                next_value = explicit_value + 1 if explicit_value is not None else None
            else:
                if next_value is None:
                    self._raise(f"The value of enum item {item_name} must be given explicitly: "
                                "the previous item's value is not an integer literal.")
                    return None
                # 省略取值：按递增取值生成一个字面量记号（见开发疑问记录160）
                command.append(self._add_parsing_slice(
                    [Token(str(next_value), ["INT32"], self._src_info)]))
                command.append(f"CALL ADD_ENUM {item_name}")
                next_value += 1
            item_count += 1
            after_item = True
            symbol.append(f"{item_line}:{item_col}:{item_line}:{item_col} {enum_name}%{item_name} ")
        return command, symbol

    @staticmethod
    def _enum_value_missing_separator(tokens: list[Token]) -> Optional[Token]:
        """在枚举项的值记号里找"下一项漏写分号"的迹象（见_parse_enum_body）。

        返回下一项的项名记号；找不到时返回None。两种迹象：
          1. **深度0的赋值号**（`A = 1`换行`B = 2`）：赋值号之前的标识符就是
             下一项的项名。括号内的赋值号（命名实参`f(kw = 1)`）不算。
          2. **相邻原子**（`A = 1`换行`B }`，下一项没有取值，见开发疑问记录
             258二·2的答复"可以做"）：一个标识符直接跟在"能结束值表达式的记号"
             （字面量、标识符、`)`/`]`/`}`）之后，中间只有空白/注释。Viola的
             表达式没有并置语法，`1 B`、`f(1) B`都不是合法表达式；报文按项名
             给出（`'B' follows 'A'`），数据仍然来自后端。
             **类型转换不误报**：`)`前面若是`(as ...)`转换的左括号，它结束的是
             类型而不是值，后面的标识符是转换的操作数（`(as int32) x`）——
             括号栈据此区分。数组/元组/对象更新的右括号之后出现标识符仍是
             非法形状，照常报告。
        """
        # 能作为一个值的末尾的记号：字面量、标识符与右括号
        value_end_types: set[str] = {
            "IDENTIFIER", "INT32", "UINT32", "INT_N", "UINT_N", "SIZE_T",
            "FLOAT", "DOUBLE", "STRING", "LONG_STRING", "RAW_STRING", "TRUE", "FALSE",
            "R_BRACKET", "R_SQUARE_BRACKET", "R_CURLY_BRACKET",
        }
        meaningful: list[Token] = [
            token for token in tokens if not token.type[0].startswith("_")]
        depth: int = 0
        previous: Optional[Token] = None
        # 上一个有效记号能否结束一个值表达式，以及它是否是"(as ...)"的右括号
        previous_ends_value: bool = False
        previous_closes_cast: bool = False
        # 左括号是否为类型转换的括号（`(as ...)`），与右括号配对弹出
        cast_parens: list[bool] = []
        for index, token in enumerate(meaningful):
            token_type: str = token.type[0]
            if token_type == "ASSIGN" and depth == 0 and previous is not None \
                    and previous.type[0] == "IDENTIFIER":
                return previous
            if token_type == "IDENTIFIER" and previous_ends_value and not previous_closes_cast:
                return token
            if token_type in ("L_BRACKET", "L_SQUARE_BRACKET", "L_CURLY_BRACKET"):
                if token_type == "L_BRACKET":
                    following: Optional[Token] = meaningful[index + 1] \
                        if index + 1 < len(meaningful) else None
                    cast_parens.append(following is not None and "AS" in following.type)
                depth += 1
                previous_ends_value = False
                previous_closes_cast = False
            elif token_type in ("R_BRACKET", "R_SQUARE_BRACKET", "R_CURLY_BRACKET"):
                depth = max(0, depth - 1)
                previous_closes_cast = token_type == "R_BRACKET" \
                    and len(cast_parens) > 0 and cast_parens.pop()
                previous_ends_value = True
            else:
                previous_ends_value = token_type in value_end_types
                previous_closes_cast = False
            previous = token
        return None

    @staticmethod
    def _literal_int_value(tokens: list[Token]) -> Optional[int]:
        """获取记号序列表示的整数字面量的值（非整数字面量时返回None）。"""
        # 切片中可能残留空白/注释记号，先剔除
        tokens = list(filter(lambda t: not t.type[0].startswith("_"), tokens))
        if len(tokens) != 1:
            return None
        text: str = tokens[0].text.replace("_", "")
        for suffix in ["i8", "i16", "i32", "i64", "u8", "u16", "u32", "u64", "s"]:
            if text.endswith(suffix) and len(text) > len(suffix):
                text = text[:-len(suffix)]
                break
        try:
            return int(text, 0)
        except ValueError:
            return None

    def _parse_expr(self) -> Optional[list[str]]:
        """
        解析表达式并返回RAW引用。
        :return: RAW命令列表。
        """
        # track_nesting：表达式可以是以花括号结尾的对象更新表达式
        # （`throw e => { [0] = 1; };`），见开发疑问记录207五.6
        result_tokens = self._collect_until(["SEMICOLON"], track_nesting=True)
        if result_tokens is None:
            return None
        result = self._add_parsing_slice(result_tokens)
        # self._expr_count += 1
        return [result]

    @_set_loc_command
    def _parse_finally_stmt(self) -> Optional[tuple[list[str], list[str]]]:
        """解析finally语句。"""
        if not self._match_type("FINALLY"):
            self._raise_unexpected_token()
            return None
        self._next()
        block_result = self._parse_block_stmt(False)
        if block_result is None:
            return None
        return ["MAKE STMT FINALLY"] + block_result[0] + ["CALL SET_STMT"], []

    def _parse_fn(self, prefixes: list[str], cls_name: str = "") -> Optional[tuple[list[str], list[str]]]:
        """
        解析声明式函数定义。
        :param prefixes: 前缀修饰符列表。
        :return: 命令和符号列表。
        """
        if "cpart" in prefixes:
            self._raise("Unexpected prefix: cpart")
            return None
        # 入口名必须是sq（见开发疑问记录223二.15）：判定在**后端**按"本次编译的入口
        # 模块"给出（见backend.project.Project._check_entry_function）——前端按文件
        # 独立解析、不知道哪个文件是入口，按"任何模块里的模块级fn main"近似会把
        # 库里恰好叫main的辅助函数一并拒掉。
        return self._parse_func(prefixes, "FN", cls_name=cls_name)

    @_set_loc_command
    def _parse_from_import(self, visibility: Optional[str] = None) -> Optional[tuple[list[str], list[str]]]:
        """解析from...import语句。

        :param visibility: 导入可见性（public/protected，写在模块路径与`import`
            之间，见_parse_import_line）。
        """
        self._next()
        module_path: Optional[str] = self._parse_name()
        if module_path is None:
            # 尾随点等错误已由_parse_name报出：把本行剩余记号消费掉，避免
            # `import a`被当成新导入语句再解析（见__skip_import_line_after_error
            # 与开发疑问记录266二.8）
            self.__skip_import_line_after_error()
            return None
        if self._match_types(["PUBLIC", "PROTECTED", "PRIVATE"]):
            # `from 模块 [public|protected] import ...`：可见性写在import之前
            # （283.txt三·用户指示）。`from 模块 public import ...`与普通
            # from...import同义；private按_parse_import_line的同一口径拒绝
            visibility = self._get_current().text
            self._next()
            if visibility == "private":
                self._raise("'private' is not a meaningful visibility for an import: this module "
                            "always sees its own imports (write 'protected import' to hide the "
                            "import from other modules, or plain 'import').")
                return None
        if not self._match_type("IMPORT"):
            self._raise_unexpected_token()
            return None
        self._next()
        expect_comma: bool = False
        import_symbols: list[str] = []
        # as别名：别名 -> 被导入符号的原名（符号条目本身仍按原名加载，
        # 别名只在导入名映射中登记，见开发疑问记录164）
        alias_map: dict[str, str] = {}
        is_wildcard: bool = False
        while True:
            if self._current >= self._tokens_num:
                # `from 模块 import 名字表`在文件末尾处断开：期望的是"名字"、
                # `*`、`,`或收尾的`;`（见开发疑问记录221(a)）
                self._raise_unexpected_token(expected="an imported name, '*' or ';'")
                return None
            # 通配符必须独占导入表（B18）：`from m import *, a;`与`from m import * a;`
            # 两种顺序都按同一条文案报出。改前只有`a, *`这一种被拦（`*`分支检查
            # 已有符号），`*, a`报`Unexpected token: ,`、`* a`被静默接受
            # （见开发疑问记录265五·D43）。
            if is_wildcard and (self._match_type("IDENTIFIER") or self._match_type("COMMA")):
                self._raise("Wildcard imports must stand alone.")
                return None
            # 导入项之间必须以逗号分隔：`from m import a b;`原先两个名字都被静默
            # 接受（IDENTIFIER分支未检查前一项是否已要求逗号），`a as x b`同理
            # （见开发疑问记录265五·D43）。
            if expect_comma and self._match_type("IDENTIFIER"):
                self._raise("Expected a comma between imported names "
                            "(write 'from m import a, b;').")
                return None
            if self._match_type("COMMA") and expect_comma:
                # 逗号后必须还有导入项：`from m import a,;` 的尾随逗号是编译错误
                # （B18，开发疑问记录264二.7）。位置指到逗号上。
                comma_info: SourceInfo = self._src_info.copy()
                expect_comma = False
                self._next()
                if self._match_type("SEMICOLON"):
                    self._src_info.set_loc(*comma_info.location_tuple)
                    self._src_info.set_text(comma_info.src_text)
                    self._raise("A trailing comma is not allowed in an import list.")
                    return None
            elif self._match_type("COMMA") and not expect_comma:
                self._raise_unexpected_token()
                return None
            elif self._match_type("IDENTIFIER"):
                imported_name: str = self._get_current().text
                # 类外重载符号的点名导入（0.2，283.txt四.5）：`Class.method`与
                # `Class.*`（IDENTIFIER DOT IDENTIFIER / IDENTIFIER DOT MUL）——
                # 只有类外符号有这两形态（普通类/函数仍是裸名）。点链中类的
                # 段与`.`一并消费，名字表里记完整形态
                self._next()
                while self._match_type("DOT"):
                    # 前瞻点后的记号（从点本身之后开始；`_next`会跳过空白，故
                    # 点后紧邻的记号没有空白间隔问题）
                    pos: int = self._current + 1
                    while pos < self._tokens_num and \
                            self._tokens[pos].type[0] in ("_BLANK", "_COMMENT"):
                        pos += 1
                    if pos >= self._tokens_num or \
                            ("IDENTIFIER" not in self._tokens[pos].type and
                             "MUL" not in self._tokens[pos].type):
                        # 点后不是名字也不是`*`：不消费，交由既有路径报错
                        # （如`from m import a.;`的尾随点，见__skip_import_line_after_error）
                        break
                    self._next()   # 消费`.`
                    if self._match_type("MUL"):
                        imported_name += ".*"
                    elif self._match_type("IDENTIFIER"):
                        imported_name += "." + self._get_current().text
                    else:
                        self._raise_unexpected_token()
                        return None
                    self._next()
                import_symbols.append(imported_name)
                expect_comma = True
                if self._match_type("AS"):
                    self._next()
                    if not self._match_type("IDENTIFIER"):
                        # `as`后必须跟别名（见开发疑问记录221(a)）
                        self._raise_unexpected_token(expected="an alias name")
                        return None
                    alias_map[self._get_current().text] = imported_name
                    self._next()
            elif self._match_type("MUL"):
                if len(import_symbols) > 0 or is_wildcard:
                    # B18：通配符必须独占导入表，`from m import a, *;`（`*, *`同理）
                    # 是编译错误（原先把实际导入当作`*`、名字被静默忽略；见开发
                    # 疑问记录264二.7）
                    self._raise("Wildcard imports must stand alone.")
                    return None
                is_wildcard = True
                self._next()
            elif self._match_type("SEMICOLON"):
                if len(import_symbols) == 0 and not is_wildcard:
                    # `from m import ;` 的空导入表（B18，开发疑问记录264五·D32）：
                    # 原先前端接受、后端按"没有任何导入项"放行。
                    self._raise("Expected an imported name after 'import'.")
                    return None
                break
            else:
                self._raise_unexpected_token()
                return None
        if is_wildcard:
            if len(alias_map) > 0:
                self._raise("Unexpected token: as")
                return None
            import_symbols = ["*"]
        self._load_symbol_type_list(module_path, module_path, import_symbols, alias_map)
        if len(self._tasks) > 0:
            return None
        # 先加载符号条目（_load_symbol会把点名导入的类外重载符号名替换为具体
        # 写名，见_load_symbol），再生成FROM_IMPORT命令——命令里的名字表必须
        # 是替换后的（每个具体扩展名对应一条导入宏，与原型守卫一致）
        symbol = self._load_symbol(module_path, import_symbols)
        if symbol is None:
            return None
        command_line: str = f"MAKE DEF FROM_IMPORT {module_path} " + " ".join(import_symbols)
        if visibility is not None:
            command_line += " " + visibility
        command: list[str] = [command_line, "CALL ADD_DEF"]
        self._next()
        return command, symbol

    @_set_loc_command
    def _parse_func(self, prefixes: list[str], func_type: str, is_closure: bool = False, without_name: bool = False,
                    cls_name: str = "", consume_name: bool = False) -> Optional[tuple[list[str], list[str]]]:
        """
        解析函数定义（函数体包括声明和块语句）。
        :param prefixes: 前缀修饰符列表。
        :param func_type: 函数类型（FN/SQ）。
        :param is_closure: 是否为闭包。
        :param without_name: 是否匿名。
        :param consume_name: 是否消费名字记号。仅供装饰的模块级函数使用
            （_parse_decorated_func，0.2）：DEF保持匿名（不占符号表名字，
            装饰结果的模块级变量才能占用原函数名，见281.txt二.1），但源码里
            写下的函数名记号要在此消费掉。
        :return: 命令和符号列表。
        """
        decl_result = self._parse_func_decl(func_type, prefixes, is_closure, without_name, cls_name, consume_name)
        if decl_result is not None:
            command, symbol = decl_result
        else:
            return None
        if self._extension_method:
            # 类外重载符号：不接`= cpart sq`绑定与无体`;`声明（扩展的实现就是
            # 本函数体），也不发CALL ADD_METHOD——C代码经普通ADD_DEF输出到
            # 本模块、头文件原型照常；调用分派为"接收者前置+直调"
            # （MethodName的extension标记使is_virtual=False，见_read_method_decl）
            if self._match_type("ASSIGN"):
                self._raise("An out-of-class method definition can not use a native binding "
                            "('= cpart sq ...'): write the body in Viola.")
                return None
            if self._match_type("SEMICOLON"):
                self._raise(f"An out-of-class method definition must have a body: "
                            f"{symbol[1].split(' ')[0]} is defined outside the class, so there "
                            f"is no other implementation to bind to (write '{{ ... }}').")
                return None
        if self._match_type("ASSIGN"):
            # 原生函数绑定（见开发疑问记录213二.4）：`= cpart sq <C名>;`表示
            # 本函数的实现是运行库里的那个C函数（C名即"函数体"），取代原先的
            # `cname "..."`关键字——C名改由cpart语法书写，与`cpart sq`（C函数
            # 定义）同一套写法。
            return self._parse_native_binding(command, symbol, cls_name != "", is_closure)
        if self._match_type("SEMICOLON"):
            # 仅声明不定义（原生函数/方法原型，实现由运行库提供；
            # 接口内的无体方法仍按抽象方法处理，见_read_method_decl）。
            # 另记一条`bodyless`标记（见开发疑问记录243五·10）：只有"没有方法体"
            # 的声明才有本标记（`= cpart sq <C名>;`的原生绑定走上面的ASSIGN分支，
            # 不进这里）；读侧据此把"普通类里无体的非抽象方法"在**声明处**报出
            # ——改前这种声明被当成原生方法接受，直到调用/取值时才在C链接阶段
            # 报`undefined symbol`，诊断与源码位置全无关联。
            self._next()
            symbol[1] += " native"
            symbol[1] += " bodyless"
            command.append("CALL FINISH")
            symbol.append("---")
            return command, symbol
        # 进入函数体：块层数归零重新计数（闭包可以定义在嵌套块内，其函数体的
        # 直接声明同样是函数级声明，见_block_depth）
        saved_depth: int = self._block_depth
        self._block_depth = 0
        # 静态方法的方法体：`this`不可用（见_in_static_method）。闭包体（函数名
        # 为`!ANONYMOUS`、cls_name为空）保持外层的标记——静态方法里的闭包同样
        # 没有接收者；非静态方法体把标记还原为假（方法内嵌套的普通函数不可见
        # 实例成员，但那种写法本就解析不到`this`，由变量解析报错）
        saved_static: bool = self._in_static_method
        self._in_static_method = saved_static or (cls_name != "" and "static" in prefixes)
        # 构造函数体（`__new__`）：`this`只允许作为成员赋值的接收者（见
        # _in_constructor与开发疑问记录244二.6）。判据同静态方法：解析器在此处
        # 持有"是否构造函数"与记号的源位置，而表达式稍后由另一个ExprParser实例
        # 在**没有方法上下文**的情况下解析。闭包体保持外层的标记（构造函数里的
        # 闭包同样没有可用的`this`）
        saved_ctor: bool = self._in_constructor
        func_name: str = symbol[1].split(" ")[0] if len(symbol) > 1 else ""
        self._in_constructor = saved_ctor or \
            (cls_name != "" and func_name.startswith("__new__"))
        # 函数体内的类型写法同样受本声明的泛型参数遮蔽（见_decl_generic_names
        # 与_body_generic_names）：体的块解析会解析声明语句的类型名。
        saved_generic_names: set[str] = self._decl_generic_names
        self._decl_generic_names = self._body_generic_names
        try:
            body_result = self._parse_block_stmt(False)
        finally:
            self._block_depth = saved_depth
            self._in_static_method = saved_static
            self._in_constructor = saved_ctor
            self._decl_generic_names = saved_generic_names
        if body_result is not None:
            command += body_result[0]
        else:
            return None
        command += ["CALL ADD_STMT", "CALL FINISH"]
        symbol.append("---")
        return command, symbol

    @_set_loc_command
    def _parse_func_decl(self, func_type: str, prefixes: list[str], is_closure: bool = False,
                         without_name: bool = False, cls_name: str = "",
                         consume_name: bool = False) -> Optional[tuple[list[str], list[str]]]:
        """
        解析函数声明（函数名称、泛型参数、参数列表和返回类型）。
        :param func_type: 函数类型。
        :param prefixes: 前缀修饰符列表。
        :param is_closure: 是否为闭包。
        :param without_name: 是否匿名。
        :param consume_name: 是否消费名字记号（装饰的函数，见_parse_func）。
        :return: 命令和符号列表。
        """
        if func_type not in ["FN", "SQ"]:
            self._raise(f"Unexpected func type: {func_type}")
            return None
        # 记录的开始位置取`fn`/`sq`记号自身（见_record_head）
        record_start: tuple[int, int, int, int] = self._get_current().src_info.location_tuple
        self._extension_method = False
        self._next()
        if is_closure:
            # 闭包为匿名函数，无函数名
            func_name: str = "!ANONYMOUS"
            if consume_name:
                # 装饰的模块级函数（0.2，_parse_decorated_func）：DEF保持匿名，
                # 名字记号在此消费——名字属于装饰结果的模块级变量
                if not self._match_type("IDENTIFIER"):
                    self._raise_unexpected_token(expected="a function name")
                    return None
                self._next()
        else:
            if not self._match_type("IDENTIFIER"):
                self._raise_unexpected_token(expected="a function name")
                return None
            func_name = self._get_current().text
            # 类外重载符号前瞻（不消费记号）：`sq Cat.meow(`、`sq zoo.Cat.meow(`
            # 形状（标识符点链后紧跟`(`）→ 链的末段是方法名、其余是类名
            # （支持导入类的限定写法）。见283.txt四.5
            peek_pos: int = self._current
            name_segments: list[str] = []
            expect_segment: bool = True
            chain_ends_at_paren: bool = False
            while peek_pos < self._tokens_num:
                token_type: str = self._tokens[peek_pos].type[0]
                if token_type in ("_BLANK", "_COMMENT"):
                    peek_pos += 1
                    continue
                if expect_segment:
                    if "IDENTIFIER" not in token_type:
                        break
                    name_segments.append(self._tokens[peek_pos].text)
                    expect_segment = False
                    peek_pos += 1
                elif "DOT" in token_type:
                    expect_segment = True
                    peek_pos += 1
                elif "L_BRACKET" in token_type or "GENERIC_START" in token_type:
                    # 链的收尾记号：`(`直接开始形参表；`<`开始泛型形参表
                    # （`sq Cat.meow<T>(...)`——扩展不能声明泛型参数，但形状
                    # 识别必须在先，否则点链被当成模块级函数名、与同名类相撞
                    # 报出无关的"cannot share a name"）
                    chain_ends_at_paren = True
                    break
                else:
                    break
            if len(name_segments) > 1 and chain_ends_at_paren and not expect_segment:
                # 类外重载符号：cls_name=类名（点链除末段）、func_name=末段；
                # is_method路径照常（命令`MAKE DEF SQ <类>.<方法>`、方法语义），
                # 但本定义不走CALL ADD_METHOD（没有打开的ClassDef）——符号条目
                # 由下方改写为METHOD+extension标记，C代码经普通ADD_DEF输出到
                # 本模块（见_parse_func的extension分支）
                cls_name = ".".join(name_segments[:-1])
                func_name = name_segments[-1]
                self._extension_method = True
                # 类名按书写形式解析出符号条目里要写的形式：本模块自己的类保持
                # 裸名（导入限定过程会补本模块命名空间）、导入的类写**限定名**
                # （限定过程见点号保持原样）、显式写限定名的原样保留
                if "." not in cls_name:
                    imported: Optional[str] = self._imports.get(cls_name)
                    entry_cls: str = imported if imported is not None else cls_name
                else:
                    entry_cls = cls_name
                # 类必须可见且是类类型：裸名查符号类型表（本模块CLASS或导入的
                # CLASS都在其中）；限定写法由后端的条目读取校验
                first_segment_pos: int = self._current
                while first_segment_pos < self._tokens_num and \
                        self._tokens[first_segment_pos].type[0] in ("_BLANK", "_COMMENT"):
                    first_segment_pos += 1
                self._extension_cls_info: SourceInfo = self._tokens[first_segment_pos].src_info.copy()
                if "." not in cls_name and \
                        self._symbol_types.get(entry_cls, ("", []))[0] != "CLASS":
                    self._src_info.set_loc(*self._extension_cls_info.location_tuple)
                    self._src_info.set_text(self._extension_cls_info.src_text)
                    self._raise(f"Class {cls_name} is not defined: an out-of-class method "
                                f"definition requires the class to be visible in this module "
                                f"(define it here or import its module first).")
                    return None
                cls_name = entry_cls
            else:
                self._extension_method = False
        is_method = cls_name != ""
        if self._extension_method:
            # 类外重载符号的边界：生命周期方法不是扩展目标（构造/析构由类定义
            # 承担）；泛型参数表暂不支持（类的方法表/虚身份与实例化的交互
            # 留待后续，见283.txt四.5）
            if func_name in ("__new__", "__del__"):
                self._raise(f"{func_name} can not be defined out of class: constructors and "
                            f"destructors belong to the class definition of {cls_name}.")
                return None
        if not is_closure and not is_method:
            # 模块级本地函数覆盖同名的导入绑定（见开发疑问记录53二.2的答复）：
            # 在解析泛型形参之前登记，导入时留下的泛型表不会残留在本函数名下
            self._shadow_import(func_name)
            existing_symbol_type: Optional[tuple[str, list[str]]] = self._symbol_types.get(func_name)
            if existing_symbol_type is not None and \
                    existing_symbol_type[0] in ("CLASS", "TYPE_ALIAS", "ENUM"):
                self._raise(
                    f"Type {func_name} and module-level function {func_name} cannot share a name.")
                return None
        if func_type == "SQ" and func_name == "__new__" and is_method:
            func_type = "CONSTRUCTOR"
        elif func_type == "SQ" and func_name == "__del__" and is_method:
            func_type = "DESTRUCTOR"
        if func_type in ["CONSTRUCTOR", "DESTRUCTOR"]:
            command: list[str] = [f"MAKE DEF {func_type} {cls_name} "]
        else:
            command: list[str] = [f"MAKE DEF {func_type} {func_name} " if not is_method else f"MAKE DEF {func_type} {cls_name}.{func_name} "]
        symbol: list[str] = ["FUNCTION", " ".join([func_name] + prefixes)]
        if not without_name:
            self._next()
            if self._extension_method:
                # 类外重载符号的名字是点链（Cat.meow / zoo.Cat.meow）：整体消费
                # 到链的末段标识符（游标此后停在`(`上，与普通声明一致）
                while self._match_type("DOT"):
                    self._next()
                    if not self._match_type("IDENTIFIER"):
                        self._raise_unexpected_token(expected="a name segment")
                        return None
                    self._next()
        # 闭包没有自己的泛型参数表（其形参类型仍受外层类/函数的泛型参数遮蔽，
        # 见下方_decl_generic_names），故先给出空表
        generic_names: list[str] = []
        if not is_closure:
            if self._match_type("GENERIC_START"):
                if self._extension_method:
                    self._raise("An out-of-class method definition can not declare generic "
                                f"parameters: {cls_name}.{func_name} is defined outside the "
                                "class body, and generic extensions are not supported yet.")
                    return None
                if func_type in ("CONSTRUCTOR", "DESTRUCTOR"):
                    # B7：构造函数与析构函数不能声明类型参数（手册"泛型"；
                    # 开发疑问记录264二.7）。它们由编译器自动调用，调用点无法给出
                    # 类型实参。后端原先在符号表读侧才报
                    # `__new__ of class X can not be a generic method.`；前端在此
                    # 按声明位置提前报出，并保留后半句（负向用例
                    # neg_generic_method_ctor 按该片段比对）。
                    self._raise(f"Constructors and destructors cannot declare generic "
                                f"parameters. {func_name} of class {cls_name} can not be "
                                f"a generic method.")
                    return None
                expect_comma: bool = False
                self._next()
                while True:
                    if self._current >= self._tokens_num:
                        # 泛型形参表在文件末尾处断开：期望的是收尾的`>`
                        # （见开发疑问记录221(a)(b)）
                        self._raise_unexpected_token(expected="'>'")
                        return None
                    if self._match_type("GT"):
                        break
                    if self._match_type("IDENTIFIER") and not expect_comma:
                        generic_names.append(self._get_current().text)
                        self._next()
                        expect_comma = True
                    elif self._match_type("COMMA") and expect_comma:
                        expect_comma = False
                        self._next()
                    else:
                        self._raise_unexpected_token()
                        return None
                if len(generic_names) == 0 or not expect_comma:
                    # B12：声明位置的泛型参数表必须非空、且不能以逗号结尾
                    # （见开发疑问记录264二.7）；位置停在收尾的`>`上
                    self._raise("A generic parameter list cannot be empty or end with a comma.")
                    return None
                symbol.append(" ".join(generic_names))
                self._parser_generic_table.add(func_name, generic_names)
                self._next()
            else:
                symbol.append("")
            if not is_method:
                # 符号类型表（.vlasymt，供其它模块的import读取）只登记**模块级
                # 导出符号**：类方法属于类命名空间，登记成裸名会让
                # `from 模块 import *` 把方法名（如`compact`/`length`）当作模块级
                # 可导入名复制进导入表，进而顶掉导入方同名的局部变量/形参并产生
                # 与真实原因无关的诊断甚至编译器内部错误（见D1）。方法本身照旧
                # 经类的符号表/成员表解析（构造/析构也只需类符号）。
                self._symbol_types[func_name] = "FUNCTION", generic_names
        if not self._match_type("L_BRACKET"):
            self._raise_unexpected_token(expected="'('")
            return None
        self._next()
        # 本声明的泛型参数名（类泛型参数与自身泛型参数的并集）在形参/返回类型
        # 位置上遮蔽同名的导入类型（见_decl_generic_names与开发疑问记录251二.5）；
        # 同一集合在函数体解析期间继续生效（见_parse_func的body_active_names）
        previous_generic_names: set[str] = self._decl_generic_names
        body_active_names: set[str] = previous_generic_names | set(generic_names)
        self._body_generic_names = body_active_names
        self._decl_generic_names = body_active_names
        try:
            args_result = self._parse_type_name_list_with_default(["R_BRACKET"])
        finally:
            self._decl_generic_names = previous_generic_names
        if args_result is None:
            return None
        command[0] += "%".join([t.split("%")[0] for t in args_result[1]]) if len(args_result[1]) > 0 else ""
        command += args_result[0]
        symbol += ["%".join(args_result[1])]
        if not self._match_type("R_BRACKET"):
            self._raise_unexpected_token(expected="')'")
            return None
        self._next()
        if not self._match_type("ARROW"):
            self._raise_unexpected_token(expected="'->'")
            return None
        self._next()
        if not self._match_type("L_BRACKET"):
            # 返回类型列表的`(`：`sq main() ->`后直接是文件末尾时，原先报冒号后
            # 空无一物的`Unexpected token: `（见开发疑问记录221(a)）
            self._raise_unexpected_token(expected="'('")
            return None
        self._next()
        previous_generic_names = self._decl_generic_names
        self._decl_generic_names = previous_generic_names | set(generic_names)
        try:
            # 闭包的返回表允许auto（第276轮，闭包auto返回槽：体内首次赋值推断，
            # 见开发疑问记录81）；具名函数的返回表不放开
            rets_result = self._parse_type_name_list(
                ["R_BRACKET"], is_return_list=True, allow_auto_returns=is_closure)
        finally:
            self._decl_generic_names = previous_generic_names
        if rets_result is None:
            return None
        rets = rets_result[1]
        if "THIS" in rets and func_type != "CONSTRUCTOR":
            # B6：`this`只能作为构造函数的唯一返回项（`_parse_type_name_list`已拒绝
            # 它与其它返回项混写；这里拒绝非构造函数返回单个`this`，含模块级
            # `fn __new__`与`fn __del__`——它们不是构造/析构函数，见开发疑问记录
            # 264二.7）
            self._raise("this is only allowed as the constructor return type.")
            return None
        if func_type == "DESTRUCTOR" and len(rets) > 0:
            # B7：析构函数的返回表只能是`()`或`(unit)`（开发疑问记录264二.7；
            # 第279轮起空元组类型名是unit）
            self._raise("__del__ cannot declare return items: a destructor returns nothing "
                        "(write '-> ()').")
            return None
        if func_name == "__new__":
            if len(rets) != 1 or rets[0] != "THIS":
                self._raise("__new__ must return this")
                return None
            rets = [f"{cls_name}%_this"]
        symbol += ["%".join(rets), " ".join(args_result[2])]
        if not self._match_type("R_BRACKET"):
            self._raise_unexpected_token(expected="')'")
            return None
        self._next()
        if not is_closure:
            # 显式C名的槽位：由`= cpart sq <C名>;`在_parse_func里填入（见开发疑问
            # 记录213二.4），无绑定时为空串。显式C名使C名可独立于.vla所在命名
            # 空间，从而按计划的前缀规则与.c文件路径一致（见开发疑问记录103）
            symbol.append("")
        # 记录头补上本声明的位置（读侧据此设置报错位置，见_record_head与开发疑问记录
        # 209一.4(f)）：结束位置取声明解析完时的当前位置（与_set_loc_command给
        # SET_INFO的结束位置同源）
        if self._extension_method:
            # 类外重载符号：条目改写为METHOD行，方法名带`extension`标记
            # （读侧据此建MethodName的扩展标记，见_read_method_decl）。条目的
            # 类名按解析形式（本模块类裸名/导入类限定名），方法名保持裸写——
            # 导入限定过程对extension条目会把方法名补上定义模块限定（见
            # _qualify_symbol_entry），读侧据此区分不同定义模块的扩展
            symbol[0] = _record_head("METHOD", record_start, self._src_info.location_tuple)
            symbol[1] = f"{cls_name} {func_name} extension" + \
                        ("" if len(prefixes) == 0 else " " + " ".join(prefixes))
            return command, symbol
        symbol[0] = _record_head("FUNCTION", record_start, self._src_info.location_tuple)
        return command, symbol

    def _parse_native_binding(self, command: list[str], symbol: list[str], is_method: bool,
                              is_closure: bool) -> Optional[tuple[list[str], list[str]]]:
        """解析原生函数绑定`= cpart sq <C名>;`（见开发疑问记录213二.4）。

        该形式取代原先的`cname "..."`：声明本函数的实现由运行库的C函数提供，
        C名就写在`cpart sq`之后——与`cpart sq 函数名(...) -> (T) {函数体}`
        （用C书写函数体）同一套语法，只是这里"函数体"直接是既有C函数的名字。

        C名可以写成裸标识符（如`addOne`），也可以写成字符串字面量
        （如`"viola$io$file$read"`：C名里的`$`不是本语言的标识符字符，
        故带命名空间分隔符的名字用字符串书写）。
        """
        self._next()
        if not self._match_type("CPART"):
            self._raise_unexpected_token()
            return None
        self._next()
        if not self._match_type("SQ"):
            self._raise_unexpected_token()
            return None
        self._next()
        if not self._match_type("IDENTIFIER") and not self._match_type("STRING"):
            self._raise_unexpected_token()
            return None
        is_string_token: bool = "STRING" in self._get_current().type
        c_name: str = self._get_current().text
        # 字符串记号含引号：只在**字符串**记号上剥引号。原先不看记号种类，
        # 裸标识符的首尾字符相同时也会被当作引号剥掉——`fn inc(...) = cpart sq
        # abc_a;`被绑到`bc_`上（链接期undefined symbol；若被截断的名字恰好存在，
        # 还会静默调用另一个C函数；两字符的`aa`更是剥成空串），见探针
        # agExpl267/bind_cname与开发疑问记录267五·E1。
        if is_string_token and len(c_name) > 1 and c_name[0] == c_name[-1]:
            c_name = c_name[1:-1]
        self._next()
        if not self._match_type("SEMICOLON"):
            self._raise_unexpected_token()
            return None
        self._next()
        if is_closure:
            self._raise("C name binding is only allowed on function declarations.")
            return None
        if is_method:
            self._raise("C name binding is only allowed on function declarations.")
            return None
        if not _is_valid_c_name(c_name):
            self._raise(f"Invalid C name for native function binding: {c_name}")
            return None
        symbol[1] += " native"
        # 显式C名占符号表的最后一个槽位（_parse_func_decl已追加空串）
        symbol[-1] = c_name
        command.append("CALL FINISH")
        symbol.append("---")
        return command, symbol

    def _parse_id_list(self) -> Optional[list[str]]:
        """
        解析标识符列表（逗号分隔）。
        :return: 标识符列表。
        """
        id_list: list[str] = []
        expect_comma: bool = False
        while self._current < self._tokens_num:
            if self._match_type("THIS"):
                if expect_comma:
                    self._raise_unexpected_token()
                    return None
                id_list.append("this.")
                self._next()
                if not self._match_type("DOT"):
                    self._raise_unexpected_token()
                    return None
                self._next()
                if not self._match_type("IDENTIFIER") and not self._match_type("SUPER"):
                    self._raise_unexpected_token()
                    return None
                id_list[-1] += self._get_current().text
                expect_comma = True
                self._next()
            elif self._match_type("IDENTIFIER"):
                if expect_comma:
                    self._raise_unexpected_token()
                    return None
                id_list.append(self._get_current().text)
                expect_comma = True
                self._next()
            elif self._match_type("COMMA"):
                if not expect_comma:
                    self._raise_unexpected_token()
                    return None
                self._next()
                expect_comma = False
            else:
                return id_list
        self._raise("Unexpected EOF")
        return None

    def _parse_if_stmt(self) -> Optional[tuple[list[str], list[str]]]:
        """解析if语句。"""
        return self._parse_cond_stmt("IF")

    @_set_loc_command
    def _parse_import(self, visibility: Optional[str] = None) -> Optional[tuple[list[str], list[str]]]:
        """解析import语句。:param visibility: 导入可见性（public/protected，见_parse_import_line）。"""
        # `import`关键字自身的位置：空模块名的报错要指到这里（见下，B18）
        import_info: SourceInfo = self._src_info.copy()
        self._next()
        if self._match_type("CPART"):
            # `cpart`关键字自身的位置：空的include文本要指到这里（见下）
            cpart_info: SourceInfo = self._src_info.copy()
            self._next()
            name_buffer: list[str] = []
            while self._current < self._tokens_num and not self._match_type("SEMICOLON"):
                name_buffer.append(self._get_current().text)
                self._next_no_skip()
            if self._current >= self._tokens_num:
                # `import cpart 名字`后没有结尾的`;`就到达文件末尾（见开发疑问
                # 记录221(a)）
                self._raise_unexpected_token(expected="';'")
                return None
            include_text: str = "".join(name_buffer)
            if include_text.strip() == "":
                # `import cpart ;`（含只有注释的形状：注释不产生文本记号）：
                # 改前命令流是`MAKE DEF CPART_IMPORT `（无载荷），后端按
                # cmd[0]取include文本时以IndexError崩出Python回溯（探针
                # agB/lx_import_cpart_empty，见开发疑问记录265五·D42）。
                # 这里按`cpart`关键字的位置报出。
                self._src_info.set_loc(*cpart_info.location_tuple)
                self._src_info.set_text(cpart_info.src_text)
                self._raise("Expected a C include after 'import cpart': write the "
                            "header as it appears in '#include', e.g. "
                            "import cpart <stdio.h>; or import cpart \"local.h\";")
                return None
            self._next()
            return [f"MAKE DEF CPART_IMPORT {include_text}", "CALL ADD_DEF"], []
        module_path: Optional[str] = self._parse_name()
        if module_path is None:
            return None
        if module_path == "":
            # B18：`import ;` 的空模块名原先一路走到后端的"Cannot find module"；
            # 这里按`import`关键字的位置报出（见开发疑问记录264二.7）
            self._src_info.set_loc(*import_info.location_tuple)
            self._src_info.set_text(import_info.src_text)
            self._raise("Expected a module name after 'import'.")
            return None
        alias: str = module_path
        if self._match_type("AS"):
            self._next()
            if not self._match_type("IDENTIFIER"):
                # `as`后必须跟别名（见开发疑问记录221(a)）
                self._raise_unexpected_token(expected="an alias name")
                return None
            alias = self._get_current().text
            self._next()
        if not self._match_type("SEMICOLON"):
            # `import 模块名`后必须跟`;`（见开发疑问记录221(a)）
            self._raise_unexpected_token(expected="';'")
            return None
        self._load_symbol_type_list(module_path, alias)
        if len(self._tasks) > 0:
            return None
        symbol = self._load_symbol(module_path)
        if symbol is None:
            return None
        self._next()
        command_line: str = "MAKE DEF IMPORT " + module_path
        if visibility is not None:
            command_line += " " + visibility
        return [command_line, "CALL ADD_DEF"], symbol

    def __is_implicit_import_provider(self) -> bool:
        """
        判断当前解析的文件本身是否是某个隐式导入模块（隐式类型的提供者）。

        隐式导入只面向"使用"这些类型的编译单元，提供者模块（viola.lang.exception、
        viola.lang.function）自身不注入，理由有二：
        - 自导入会把本模块的类型记成导入名，_dump_symbol_type_list因此不再写出它们，
          其他模块随之解析不到该模块的类型；
        - 两个提供者互相注入时，双方的解析都在等对方的符号表而反复重新入队，编译
          停在原地不再前进（互锁，见开发疑问记录206一.2）。
        提供者模块若要用其他隐式类型（如(as T)转换），显式import即可。

        :return: 当前文件是隐式导入模块时为True。
        """
        current_path: str = os.path.abspath(self._src_info.path)
        for module in IMPLICIT_IMPORT_MODULES:
            if not self._module_source_exists(module):
                continue
            file_path = self._find_import(module)
            if file_path is None:
                continue
            if os.path.abspath(file_path[3]) == current_path:
                return True
        return False

    def __load_implicit_import(self, module: str) -> Optional[tuple[list[str], list[str]]]:
        """
        注入隐式导入（见开发疑问记录205一.3(b)与206一.2）：把IMPLICIT_IMPORT_MODULES
        里的模块按普通import语句处理，等价于用户在该文件开头写了
        `import viola.lang.exception;`、`import viola.lang.function;`。

        与_parse_import的普通形式同一套动作：登记该模块的符号类型表与符号表
        （内容进入本模块的解析结果，后端据此注册其类型），并记录其源文件路径
        （由parse_to_file安排其编译任务，使该模块的C——如RuntimeException的构造
        函数与虚表——参与链接）。

        不注入的两种情形（"当前文件就是提供者模块"由parse按
        __is_implicit_import_provider先行跳过）：
        - 环境里没有该模块（_module_source_exists为假）：保持原有的"未导入"报错；
        - 本单元已经以任一种写法导入了该模块（import、from...import *、as别名）：
          重复导入会让符号条目重复登记（后端对非原生函数的重复声明报
          "already exists"），且注入的意义只是"可用"，无需重复。

        :param module: 要注入的模块名（IMPLICIT_IMPORT_MODULES的元素）。
        :return: 命令与符号列表；无需注入、或需要先解析被导入模块（返回None后
                 由parse把本文件重新入队）时为None。
        """
        if not self._module_source_exists(module):
            return None
        file_path = self._find_import(module)
        if file_path is None:
            return None
        if any(name.startswith(module + ".") for name in self._imports.values()):
            return None
        self._load_symbol_type_list(module, module)
        if len(self._tasks) > 0:
            return None
        symbol = self._load_symbol(module)
        if symbol is None:
            return None
        # `$implicit`标记该导入是编译器注入的（见开发疑问记录230二.3）：后端据此
        # 不把它当作"用户显式导入"——它的符号对源码可见（catch/throw照常可用），
        # 但不构成"内置异常族类名在本模块保留"的判据
        return [f"MAKE DEF IMPORT {module} $implicit", "CALL ADD_DEF"], symbol

    @_set_loc_command
    def _parse_import_line(self) -> Optional[tuple[list[str], list[str]]]:
        """解析导入行（import或from...import，可带导入可见性，0.2见283轮）。

        可见性写法（283.txt三·用户指示）：`public import module;`与`import module;`
        同义、`from module public import symbol;`与`from module import symbol;`同义；
        `protected import module;`/`from module protected import symbol;`声明
        "该导入对本模块之外不可见"（外部模块不能经由本模块再导入它/它的符号）。
        可见性记号随命令流传给后端（ImportDef/FromImportDef记录，见
        symbol.SymbolTable.mark_source_imported_namespace）——当前没有可观察的
        再导出语义，它是后续隐式导入（类外重载符号/类外接口实现）控制外部
        可见性的基础。`private`在导入行上没有意义（本模块对自己的导入天然
        可见），按定向错误拒绝。
        """
        visibility: Optional[str] = None
        if self._match_types(["PUBLIC", "PROTECTED", "PRIVATE"]):
            visibility = self._get_current().text
            self._next()
            if visibility == "private":
                self._raise("'private' is not a meaningful visibility for an import: this module "
                            "always sees its own imports (write 'protected import' to hide the "
                            "import from other modules, or plain 'import').")
                return None
            if not (self._match_type("IMPORT") or self._match_type("FROM")):
                self._raise_unexpected_token(expected="'import' or 'from'")
                return None
        if self._match_type("IMPORT"):
            result: Optional[tuple[list[str], list[str]]] = self._parse_import(visibility)
        elif self._match_type("FROM"):
            result = self._parse_from_import(visibility)
        else:
            # 走到import行的解析而当前记号既不是`import`也不是`from`（见开发
            # 疑问记录221(a)）
            self._raise_unexpected_token(expected="'import' or 'from'")
            return None
        return result

    @_set_loc_command
    def _check_method_body_allowed(self, class_name: str, prefixes: list[str],
                                   symbol: list[str], is_interface_class: bool) -> None:
        """拒绝"抽象方法/接口实例方法却写了函数体"的声明（见开发疑问记录247五·D12）。

        解析器在无体声明（`... ;`）时给符号追加`bodyless`标记（见_parse_func的
        SEMICOLON分支）；没有该标记即写了函数体（含空体`{ }`）。抽象方法没有
        实现（手工册"接口"与"类继承"两节）：`abstract fn` 带体、接口的非静态
        方法带体都按编译错误报出，而不是把体静默忽略（改前 n71/n83 实测：
        接口体被忽略、抽象体被忽略，具体子类不实现时调用还经NULL虚槽位崩溃，
        见开发疑问记录247五·D1）。
        """
        parts: list[str] = symbol[1].split(" ") if len(symbol) > 1 else []
        if len(parts) == 0 or "bodyless" in parts:
            return
        method_name: str = parts[0]
        if "abstract" in prefixes:
            self._raise(
                f"Abstract method {class_name}.{method_name}() must not have a body: declare it "
                f"with ';' and implement it in a concrete subclass.")
            return
        if is_interface_class and "static" not in prefixes:
            self._raise(
                f"Interface method {class_name}.{method_name}() must not have a body: interface "
                f"methods are abstract (declare it with ';' and implement it in the classes that "
                f"'impl' this interface).")

    def _parse_method(self, class_name: str, prefixes: list[str],
                      class_prefixes: list[str]) -> Optional[tuple[list[str], list[str]]]:
        """解析类方法定义。

        class_prefixes 是所属类声明的前缀（含"interface"/"abstract"）：接口的
        实例方法都是抽象方法、`abstract fn` 声明的方法必须没有函数体，两者都在
        此处按"有没有写函数体"拒绝（见开发疑问记录247五·D12）。接口的
        `static fn` 没有虚槽位、可以写函数体，不受此限制。
        """
        if sum(modifier in prefixes for modifier in ["public", "protected", "private"]) > 1:
            self._raise("Unexpected modifiers: " + " ".join(prefixes))
            return None
        is_interface_class: bool = "interface" in class_prefixes
        if self._match_type("SQ"):
            if "cpart" in prefixes:
                # `cpart sq 方法(...) { C代码 }`：方法体整段是C代码（见开发疑问
                # 记录223二.16(a)与_parse_c_part_method）
                result = self._parse_c_part_method(class_name, prefixes)
            else:
                result = self._parse_sq(prefixes, class_name)
            if result is None:
                return None
            command, symbol = result
            self._check_method_body_allowed(class_name, prefixes, symbol, is_interface_class)
            # 方法名在_parse_func_decl写下的符号条目里（"名字 前缀..."），
            # 补类名之前先取出，供类成员表使用（见开发疑问记录225二.3）
            if not self.__register_class_member(class_name, symbol[1].split(" ")[0],
                                                "static" in prefixes, True,
                                                self.__decl_head_loc(symbol[0])):
                # 成员与方法同名（见开发疑问记录225二.2）：已报错，中止本方法
                return None
            # 保留_parse_func_decl写下的记录头位置（见_record_head），只换种类名
            symbol[0] = "METHOD" + symbol[0][len("FUNCTION"):]
            symbol[1] = class_name + " " + symbol[1]
            command.append("CALL ADD_METHOD")
            return command, symbol
        if self._match_type("FN"):
            result = self._parse_fn(prefixes, class_name)
            if result is None:
                return None
            command, symbol = result
            self._check_method_body_allowed(class_name, prefixes, symbol, is_interface_class)
            if not self.__register_class_member(class_name, symbol[1].split(" ")[0],
                                                "static" in prefixes, True,
                                                self.__decl_head_loc(symbol[0])):
                # 成员与方法同名（见开发疑问记录225二.2）：已报错，中止本方法
                return None
            symbol[0] = "METHOD" + symbol[0][len("FUNCTION"):]
            symbol[1] = class_name + " " + symbol[1]
            command.append("CALL ADD_METHOD")
            return command, symbol
        self._raise_unexpected_token()
        return None

    def _parse_name(self) -> Optional[str]:
        """
        解析点分隔的名称（命名空间路径）。
        :return: 完整的点分隔名称字符串。
        """
        names: list[str] = []
        expect_dot: bool = False
        while True:
            if self._match_type("IDENTIFIER"):
                names.append(self._get_current().text)
                expect_dot = True
                self._next()
            elif self._match_type("DOT"):
                if not expect_dot:
                    self._raise_unexpected_token()
                    return None
                expect_dot = False
                self._next()
            else:
                break
        if len(names) > 0 and not expect_dot:
            # 点号后没有标识符（`import a.;`）：原先尾随点被静默吃掉、模块按`a`
            # 解析；这里给定向错误（B18，开发疑问记录264二.7）
            self._raise("Expected an identifier after '.'.")
            return None
        return ".".join(names)

    @_set_loc_command
    def _parse_op_stmt(self) -> Optional[tuple[list[str], list[str]]]:
        """解析操作语句（表达式语句）。"""
        # track_nesting：语句形式的对象更新表达式（`a => { [1] = 10; };`）由本函数
        # 按表达式处理，块内的`;`不是语句的结束记号（见开发疑问记录207五.6）
        expr_result = self._collect_until(["SEMICOLON"], track_nesting=True)
        if expr_result is None:
            return None
        if not self._match_type("SEMICOLON"):
            self._raise_unexpected_token()
            return None
        self._next()
        parsing_slice = self._add_parsing_slice(expr_result)
        # self._expr_count += 1
        return ["MAKE STMT OP", parsing_slice, "CALL SET_EXPR"], []

    def _parse_prefixes(self, matches: list[str]) -> Optional[list[str]]:
        """
        解析修饰符前缀列表。
        :param matches: 允许的修饰符列表。
        :return: 解析到的修饰符列表。
        """
        prefixes: list[str] = []
        while self._match_types(matches):
            token = self._get_current()
            # 与同名前缀的比较要用记号**文本**（小写）：`token`是Token对象，
            # 原先与字符串列表比较恒为假，重复修饰符（`public public class`、
            # `static static fn`）因此不被前端拒绝（探索发现，见开发疑问记录263）
            if token.text in prefixes:
                self._raise(f"Unexpected prefix: {token.text}")
                return None
            prefixes.append(token.text)
            self._next()
        return prefixes

    @_set_loc_command
    def _parse_property(self, class_name: str, prefixes: list[str],
                        is_interface_class: bool = False) -> Optional[tuple[list[str], list[str]]]:
        """解析类属性定义。

        :param class_name: 成员所属的类名（登记类成员表用，见开发疑问记录225二.3）。
        :param prefixes: 前缀修饰符列表。
        :param is_interface_class: 所属类是否为接口（接口只能声明static属性，见B19）。
        :return: 命令和符号列表。
        """
        if sum(modifier in prefixes for modifier in ["public", "protected", "private"]) > 1:
            self._raise("Unexpected modifiers: " + " ".join(prefixes))
            return None
        if "cpart" in prefixes:
            self._raise("Unexpected prefix: cpart")
            return None
        if "abstract" in prefixes:
            self._raise("Unexpected prefix: abstract")
            return None
        if is_interface_class and "static" not in prefixes:
            # B19：接口不能声明实例属性（手册"接口"；开发疑问记录264二.7）。
            # 接口的static属性与实例方法、static方法仍然合法。
            self._raise("Interfaces cannot declare instance properties.")
            return None
        is_static: bool = "static" in prefixes
        start_line, start_col, _, _ = self._src_info.location_tuple
        # 成员声明起点处的完整位置信息（含源代码行）：动态成员带初始值的报错要把
        # 位置扩回本成员的开头，需要它（见下方ASSIGN分支，开发疑问记录221(c)）
        start_info: SourceInfo = self._src_info.copy()
        type_decl: Optional[str] = self._parse_type()
        if type_decl is None:
            return None
        if type_decl == "auto":
            # B24：`auto`只用于函数体内带初始值的局部变量（手册"变量的使用方式"；
            # 开发疑问记录264二.7）。类成员的所有写法（`auto x;`、
            # `static auto x = 1;`等）都在类型位置拒绝；原先留给后端报错。
            # 位置回到成员声明的起点（`auto`记号），而不是其后的成员名。
            self._src_info.set_loc(*start_info.location_tuple)
            self._src_info.set_text(start_info.src_text)
            self._raise("'auto' is only allowed for local variables with an initializer "
                        "(class members can not use 'auto').")
            return None
        if not self._match_type("IDENTIFIER"):
            self._raise_unexpected_token()
            return None
        prop_name: str = self._get_current().text
        # 成员名记号的位置：成员与方法同名的报错要指到本成员名上
        # （见__register_class_member与开发疑问记录225二.2）
        name_line, name_col, _, _ = self._get_current().src_info.location_tuple
        self._next()
        commands: list[str] = []
        if self._match_type("ASSIGN"):
            # 带初始值（静态属性必须有初始值，动态属性不允许）
            if not is_static:
                # 动态（非static）成员不允许带初始值（手册："静态属性必须有初始值，
                # 动态属性不允许"）。原先在`=`处报`Unexpected token: =`：这是记号
                # 层面的措辞，用户看不出"这个`=`哪里写错了"，位置又落在`=`上
                # （见开发疑问记录221(c)），与"整条成员声明的写法不对"这一事实
                # 对不上。现在把位置扩到"成员声明的起点 → 这个`=`"（起点取
                # start_info、终点取当前记号`=`的终点），并报出原因与两种可行写法。
                _, _, end_line, end_col = self._src_info.location_tuple
                self._src_info.set_loc(start_line, start_col, end_line, end_col)
                self._src_info.set_text(start_info.src_text)
                self._raise(f"Unexpected token: = (a dynamic member '{prop_name}' can not "
                            f"have an initial value: declare it as "
                            f"'static {type_decl} {prop_name} = ...;' or remove the initializer)")
                return None
            self._next()
            # track_nesting：静态属性的初始值同样可以是对象更新表达式
            # （见开发疑问记录207五.6）
            expr_results = self._collect_until(["SEMICOLON"], track_nesting=True)
            if expr_results is None:
                return None
            if not self._match_type("SEMICOLON"):
                self._raise_unexpected_token()
                return None
            self._next()
            commands = [self._add_parsing_slice(expr_results), f"CALL ADD_STATIC_PROP {prop_name}"]
        elif self._match_type("SEMICOLON"):
            if is_static:
                # 静态属性是全局唯一的，要求有初始值
                self._raise("Static properties must have an initial value.")
                return None
            self._next()
        else:
            self._raise_unexpected_token()
            return None
        if not self.__register_class_member(class_name, prop_name, is_static, False,
                                            (name_line, name_col, name_line, name_col)):
            # 成员与方法同名（见开发疑问记录225二.2）：已报错，中止本成员声明
            return None
        _, _, end_line, end_col = self._src_info.location_tuple
        symbol = f"{start_line}:{start_col}:{end_line}:{end_col} {type_decl}%{prop_name} {' '.join(prefixes)}"
        return commands, [symbol]

    @_set_loc_command
    def _parse_del_stmt(self) -> Optional[tuple[list[str], list[str]]]:
        """识别已移除的del语句并给出明确报错（见开发疑问记录216二.11(e)）。

        del是viola.lang模块的内置函数（不是关键字），其原先唯一的有效写法
        del(super);（wrapper类的__del__中释放普通成员）已由编译器接管：非unsafe
        成员与对象回收由编译器生成的尾部在用户的__del__体之后自动完成，未书写
        __del__时连析构函数都由编译器补出（见DestructorDef.finish与
        ClassDef.__init__）。此处保留del语句的识别，是为了让旧写法报出可据以
        修改的错误，而不是含混的"Unexpected token"。

        其余写法（如del(x)）沿用原有行为：此处只识别到`del(`，其后的报错与
        原先按内置函数语义解析时一致。
        """
        self._next()
        if not self._match_type("L_BRACKET"):
            self._raise_unexpected_token()
            return None
        self._next()
        if self._match_type("SUPER"):
            self._raise("Unexpected token: super. del(super) has been removed: the compiler now "
                        "releases the non-unsafe members of wrapper/unsafe classes automatically "
                        "and reclaims the object after the __del__ body; a wrapper/unsafe class "
                        "without __del__ gets one generated by the compiler "
                        "(编译器已自动释放 wrapper/unsafe 的非 unsafe 成员并回收对象，"
                        "请删除该语句)")
            return None
        self._raise_unexpected_token()
        return None

    @_set_loc_command
    def _parse_return_stmt(self) -> Optional[tuple[list[str], list[str]]]:
        """解析return语句。"""
        if not self._match_type("RETURN"):
            self._raise_unexpected_token()
            return None
        self._next()
        if not self._match_type("SEMICOLON"):
            # C习惯：`return 表达式;`。Viola的return只带分号、返回值在函数声明处
            # （`-> (T name)`）已确定，故此处明确给出正确写法；只替换报错文本，
            # 判定不变（原先也是报错），且保留"Unexpected token: X"的前缀
            # （见开发疑问记录209五.22）。结尾是文件末尾时（如`return`后直接换行
            # 结束文件）没有"表达式"可言，那句话不适用，改报缺分号
            # （见开发疑问记录221(a)）
            self._raise_unexpected_token(
                suffix=" (Viola's 'return' takes no return value: assign the function's return "
                       "slots, declared in its header as '-> (T name)', and then write 'return;')",
                expected="';'")
            return None
        # 分号须一并消费：不消费时块解析循环会把分号当作下一条语句，
        # 生成一条空的表达式语句（尾随的空语句还会挡住尾递归检测，见
        # BlockStmt.check_tail_recursive与开发疑问记录197二.2）
        self._next()
        return ["MAKE STMT RETURN"], []

    @_set_loc_command
    def _parse_sq(self, prefixes: list[str], cls_name: str = "") -> Optional[tuple[list[str], list[str]]]:
        """解析序列（sq）函数定义。"""
        return self._parse_func(prefixes, "SQ", cls_name=cls_name)

    @_set_loc_command
    def _parse_stmt(self) -> Optional[tuple[list[str], list[str]]]:
        """解析语句（支持async修饰）。"""
        if self._match_type("ASYNC"):
            self._next()
            result = self._parse_stmt_no_async()
            if result is None:
                return None
            command, symbol = result
            command += ["CALL AS_ASYNC"]
            return command, symbol
        return self._parse_stmt_no_async()

    @_set_loc_command
    def _parse_stmt_no_async(self) -> Optional[tuple[list[str], list[str]]]:
        """解析非async语句（分派到各类具体语句解析器）。"""
        if self._match_type("RETURN"):
            return self._parse_return_stmt()
        if self._match_type("IDENTIFIER") and self._get_current().text == "del":
            # del不是关键字，而是viola.lang模块的内置函数；其原先唯一的有效
            # 写法del(super);已移除，此处识别它并给出明确报错
            return self._parse_del_stmt()
        if self._match_type("THROW"):
            return self._parse_throw_stmt()
        if self._match_type("CPART"):
            # 消费cpart关键字：_parse_c_part_stmt从`{`开始（模块级路径由_parse_def
            # 经_parse_prefixes先行消费，此处是函数体内的语句路径）
            self._next()
            # cpart块内的C代码按源码名引用Viola局部变量：嵌套块中声明的局部变量
            # 其C名是唯一名（<名>$<序号>，见DeclStmt.add_var），故语句构建时
            # 登记作用域内的变量名映射，输出时以`#define`给出（见CStmt.finish与
            # 开发疑问记录199一.4、200一.5）。fn函数体内的cpart由后端报错
            # （其函数体按依赖排序，裸C代码没有可排序的输入输出变量）
            return self._parse_c_part_stmt()
        if self._match_type("IF"):
            return self._parse_if_stmt()
        if self._match_type("ELIF"):
            return self._parse_elif_stmt()
        if self._match_type("ELSE"):
            return self._parse_else_stmt()
        if self._match_type("TRY"):
            return self._parse_try_stmt()
        if self._match_type("CATCH"):
            return self._parse_catch_stmt()
        if self._match_type("FINALLY"):
            return self._parse_finally_stmt()
        if self._match_type("USING"):
            return self._parse_typedef_stmt()
        if self._match_type("L_CURLY_BRACKET"):
            return self._parse_block_stmt(True)
        return self._parse_decl_assign_op_stmt()

    @_set_loc_command
    def _parse_throw_stmt(self) -> Optional[tuple[list[str], list[str]]]:
        """解析throw语句。"""
        if not self._match_type("THROW"):
            self._raise_unexpected_token()
            return None
        self._next()
        to_throw_expr_result = self._parse_expr()
        if to_throw_expr_result is None:
            return None
        if not self._match_type("SEMICOLON"):
            self._raise_unexpected_token()
            return None
        self._next()
        return ["MAKE STMT THROW", *to_throw_expr_result, "CALL SET_EXPR"], []

    @_set_loc_command
    def _parse_try_stmt(self) -> Optional[tuple[list[str], list[str]]]:
        """解析try语句。"""
        if not self._match_type("TRY"):
            self._raise_unexpected_token("Expected try. ", expected="'try'")
            return None
        self._next()
        block_result = self._parse_block_stmt(False)
        if block_result is None:
            return None
        return ["MAKE STMT TRY"] + block_result[0] + ["CALL SET_STMT"], []

    @count_nesting(MAX_NESTING_DEPTH)
    def _parse_type(self) -> Optional[str]:
        """
        解析类型表达式（返回类型名称字符串）。

        声明位置的类型语法（变量声明、函数签名/形参、类成员、`extends`/`impl`
        子句、catch子句的异常类型等）从本轮（215）起也要按层计数（见开发疑问
        记录215二.5）：原先它不经过前端的count_nesting，深到约2000层的嵌套元组类型
        （如`(int,(int,(int,...))) x;`）时用户拿到的是入口兜底（main.py/
        controller.py捕获RecursionError后打印的"The program is too deeply
        nested for this compiler..."，没有源位置、不是按层报出的）。

        本方法是**迭代式**扫描（`(T,T)`、`::<...>`、`[]`各层由同一个循环顺序
        消费，只有函数类型的返回类型列表会递归调用本方法），故计数分两处：
        装饰count_nesting统计递归阶梯（每层函数类型一层，同层兄弟不累计），
        扫描循环里用已有的括号计数器算"本类型自身的层号"再与上限比较（同一层
        的多个元素不会累计；顶层的`[]`后缀链由array_depth单独累计——它每层
        都会让三个计数器归零再从1数起，不单列就会漏计）。超限时报出与
        count_nesting同一份文案（NESTING_TOO_DEEP_MESSAGE）并返回None——与
        "解析失败"的既有约定一致，解析中止、后端不会拿到残缺结果。

        注意本层号与语句块/表达式共用同一份 self._nesting_depth（见
        frontend.utils.count_nesting）：这个计数表达的是"解析阶梯的嵌套深度"，
        故类型嵌套写在本就深达数百层的语句块里时，可供类型自身使用的层数会
        相应减少（与表达式侧同一口径）。
        :return: 类型名称字符串。
        """
        # 本次类型扫描的起始记号下标：扫描结束后按它复核整段切片是否属于文档化的
        # 类型语法（见_check_type_slice与开发疑问记录264二.7的B13）
        start_pos: int = self._current
        # 类型名的首记号校验（见开发疑问记录223二.16(b)）：本方法原先对首记号不作
        # 校验、任何记号都收进类型名里，于是`*x = 1;`（`+x = 1;`、`*x;`同形）作为
        # "类型名 + 名字"的声明语句一路送到后端，直到**后端的类型词法器**才报
        # `Unexpected character *`（`[ERROR] Compiler VM`）——正文只说"有个字符不认"，
        # 看不出出错的是类型名，位置虽在语句起点但报告来自编译器虚拟机。
        # 类型只能以类型名（标识符，含点号限定的类名）或以`(`开始的元组/函数类型开头，
        # 故在此报出；游标此刻正停在本条语句的类型首记号上（_next会同步_src_info），
        # 位置即语句起点。EOF（`self._current == self._tokens_num`）不在此报：那是
        # "文件没写完"，交由本方法的既有路径与调用方按`Unexpected EOF`处理。
        if self._current < self._tokens_num:
            first_token: Token = self._get_current()
            if "IDENTIFIER" not in first_token.type and "L_BRACKET" not in first_token.type:
                self._raise(_not_type_name_message(first_token.text))
                return None
        l_bracket_count: int = 0
        l_angle_bracket_count: int = 0
        l_square_bracket_count: int = 0
        # 顶层数组后缀`[]`的层数：这类后缀由下面的"计数器回到0"分支重新进入
        # （每层后缀都会让三个计数器先归零、下一个`[`再从1数起），故它不进
        # l_square_bracket_count的累计，必须单独累计（见类型层数检查）
        array_depth: int = 0
        is_tuple: bool = False
        is_array: bool = False
        result: list[str] = []
        first_identifier: Optional[str] = None
        # 上一个已累积记号的类型：元组类型里"成员类型名"的位置由它判定（见下）
        previous_type: Optional[str] = None
        while self._current < self._tokens_num:
            token = self._get_current()
            if first_identifier is None and "IDENTIFIER" in token.type:
                first_identifier = token.text
            # 元组类型里的**成员**类型名（如`(string, string)`里的两个string）：
            # 每个成员都是独立的类型名，须各自按导入映射改写为限定名——原先只有
            # 末尾的_qualify_imported_type按"首个标识符是整串类型名的前缀"改写，
            # 成员位置因而既没被改写、又把整串拼坏（见开发疑问记录226五.15与
            # _qualify_imported_type）。成员位置的判定：括号计数非零（本类型自身的
            # 元组/函数类型形参表内）或`::<`计数非零（泛型实参表内，见开发疑问
            # 记录239二.12）且上一个记号是`(`、`,`或`::<`——紧随DOT的标识符是同一
            # 限定名的后续段，不在其列。泛型实参表内的成员位置原先不计入：外层
            # 类型名由末尾的_qualify_imported_type改写、内层（如
            # `array.Array::<array.Array::<int32>>`的第二个array.Array）保持原名，
            # 后端按限定名查找失败（Type viola.util.array.Array::<array.Array::
            # <int32>> not found）。
            member_name: Optional[tuple[str, int]] = None
            if "IDENTIFIER" in token.type and \
                    (l_bracket_count > 0 or l_angle_bracket_count > 0) and \
                    (previous_type is None or "L_BRACKET" in previous_type or
                     "COMMA" in previous_type or "GENERIC_START" in previous_type):
                member_name = self._rewritten_member_type_name()
            if member_name is not None:
                result.append(member_name[0])
                # 点号链的其余记号由本次改写一并消费（这些记号只贡献名字文本，
                # 不参与括号计数），游标直接移到改写结果之后
                while self._current < member_name[1]:
                    self._next()
                previous_type = token.type
                continue
            result.append(token.text)
            previous_type = token.type
            if "L_BRACKET" in token.type:
                l_bracket_count += 1
                is_tuple = True
            elif "R_BRACKET" in token.type:
                l_bracket_count -= 1
            elif "GENERIC_START" in token.type:
                l_angle_bracket_count += 1
            elif "GT" in token.type:
                l_angle_bracket_count -= 1
            elif "RSHIFT" in token.type:
                l_angle_bracket_count -= 2
            elif "L_SQUARE_BRACKET" in token.type:
                l_square_bracket_count += 1
            elif "R_SQUARE_BRACKET" in token.type:
                l_square_bracket_count -= 1
            # 类型语法的每一层嵌套都在这里经过一次（见本方法说明与开发疑问记录
            # 215二.5）：层号取"本类型自身扫到的括号层数"（三个计数器之和，闭合的
            # 记号会让它减小，故同一层的多个元素不会互相累计），加上顶层数组后缀的
            # 层数array_depth与解析阶梯的层号self._nesting_depth
            type_depth: int = (l_bracket_count + l_angle_bracket_count + l_square_bracket_count +
                               array_depth)
            if self._nesting_depth + type_depth > MAX_NESTING_DEPTH:
                self._raise(NESTING_TOO_DEEP_MESSAGE)
                return None
            if l_bracket_count == 0 and l_angle_bracket_count == 0 and l_square_bracket_count == 0:
                self._next()
                if self._match_type("L_SQUARE_BRACKET"):
                    # 顶层的一层数组后缀（`int32[]`）：每一层在这里经过一次
                    array_depth += 1
                    if self._nesting_depth + array_depth > MAX_NESTING_DEPTH:
                        self._raise(NESTING_TOO_DEEP_MESSAGE)
                        return None
                    result.append(self._get_current().text)
                    l_square_bracket_count += 1
                    is_array = True
                    self._next()
                    continue
                if not is_array and not is_tuple and self._match_type("GENERIC_START"):
                    result.append(self._get_current().text)
                    # previous_type要跟着更新为GENERIC_START（本记号是在"计数器
                    # 归零"分支里被消费的，不是循环体每次设置的那个token）：
                    # 泛型实参表内的成员位置判定依赖它（`::<`后紧跟的名字要按
                    # 导入映射改写），不更新的话`array.Array::<array.Array::<int32>>`
                    # 的内层名字前面的记号仍是外层名字的IDENTIFIER（见开发疑问
                    # 记录239二.12）
                    previous_type = self._get_current().type
                    l_angle_bracket_count += 1
                    self._next()
                    continue
                if self._match_type("ARROW"):
                    if not is_tuple:
                        self._raise_unexpected_token()
                        return None
                    result.append(self._get_current().text)
                    self._next()
                    if not self._match_type("L_BRACKET"):
                        self._raise_unexpected_token(expected="'('")
                        return None
                    result.append(self._get_current().text)
                    self._next()
                    if self._match_type("R_BRACKET"):
                        # 空返回类型 ()
                        result.append(self._get_current().text)
                        self._next()
                        return self._consume_array_suffix(result, array_depth, first_identifier,
                                                          start_pos)
                    # 返回类型可以有多个（`(T1, T2) -> (R1, R2)`，见手册
                    # "集合数据类型"）：原先此处只解析一个类型，遇到逗号即报
                    # "Unexpected token"，多返回值的函数类型因而无法在声明处书写
                    # （见开发疑问记录199二.8）
                    dst_types: list[str] = []
                    while True:
                        # 类限定调用（第277轮，短lambda）：本方法的`self`可能是
                        # ExprParser子类实例（短lambda的参数类型经
                        # GlobalParser._parse_type(self)借用本扫描器，见
                        # expression_parser._parse_short_lambda），而ExprParser
                        # 遮蔽了_parse_type（它自己的版本返回TYPE_REF命令而非
                        # 类型文本）。动态派发在此会把函数类型的返回列表解析
                        # 成命令表、随后",".join拼出垃圾文本，故显式按本类调用。
                        dst_type = GlobalParser._parse_type(self)
                        if dst_type is None:
                            return None
                        dst_types.append(dst_type)
                        if not self._match_type("COMMA"):
                            break
                        self._next()
                    if not self._match_type("R_BRACKET"):
                        self._raise_unexpected_token()
                        return None
                    # 类型名里不能出现空格：这条类型名随后要写进命令流
                    # （`MAKE DEF SQ 名字 <类型串>`），而命令流是按空白切分的
                    # （见compiler_vm._exec_line），带空格的类型名会被切成两半，
                    # 后端拿到的名字成了"(int,int)->(int,"这样被截断的前缀，
                    # 于是报"Name (int,int)->(int, is not defined."——多返回值
                    # 的函数类型（如`(int, int) -> (int, int)`）因此无法作为
                    # 形参/返回值类型书写（见开发疑问记录217二.5）
                    result.append(",".join(dst_types))
                    result.append(self._get_current().text)
                    self._next()
                    # 尾随的`[]`链（`(int) -> (int)[]`）在此消费：函数类型到此
                    # 已是完整类型，其后的`[]`修饰的是整个函数类型（见本方法说明）
                    return self._consume_array_suffix(result, array_depth, first_identifier,
                                                      start_pos)
                if "DOT" in token.type or self._match_type("DOT"):
                    # 限定名（如viola.util.array.Array）：点号前后仍是类型名的一部分，
                    # 继续累积后续标识符（其后的泛型参数由本循环的GENERIC_START
                    # 分支处理），见开发疑问记录112
                    continue
                # 扫描结束：整段切片必须符合文档化的类型语法（见开发疑问记录264
                # 二.7的B13与_check_type_slice）。原先任意配平的记号序列都被当作
                # 类型名放行，`int[3] a;`、`int[int32] a;` 等直到后端才报错。
                if not self._check_type_slice(start_pos, self._current):
                    return None
                return self._qualify_imported_type("".join(result), first_identifier)
            if l_bracket_count < 0 or l_angle_bracket_count < 0 or l_square_bracket_count < 0:
                self._raise(f"Unexpected token {token.text}")
                return None
            self._next()
        self._raise("Unexpected EOF")
        return None

    def _consume_array_suffix(self, result: list[str], array_depth: int,
                              first_identifier: Optional[str], start_pos: int) -> Optional[str]:
        """消费一个已解析完的**函数类型**之后的顶层`[]`后缀链（见开发疑问记录218二.2）。

        数组的元素类型是函数类型时写`(int) -> (int)[]`（见开发疑问记录22.txt二.2
        的答复）。这个`[]`跟在返回类型元组的右括号之后，而_ARROW分支原先解析完返回
        类型就返回：尾随的`[]`留给调用方，任何声明位置（形参/返回值/局部变量/类
        成员/类型实参）都会以"Unexpected token: ["中止。

        歧义规则：`[]`恒修饰**紧邻其前**的那个完整类型。`(int) -> (int[])`里的
        `[]`在返回类型元组内部，由返回类型的递归解析消费，仍读作"返回数组的
        函数"；只有写在返回类型元组之后（本方法处理的位置）的`[]`读作"函数类型的
        数组"。元组的多套一层括号`((int) -> (int))[]`是"元素为一项元组的数组"，
        不是函数类型的数组——那是元组类型的数组，其`[]`由本方法的调用者（主循环的
        顶层数组后缀分支）处理，调用函数类型会得到"外层括号使其成为一项元组类型"
        的诊断（见expression._check_callable）。

        层数累计与主循环的顶层数组后缀同一口径：array_depth每层加一，再与
        self._nesting_depth一起与上限比较，故`((int)->(int))[][]...`这类深链仍被
        拦住（见开发疑问记录215二.5）。
        :param result: 已累积的类型记号文本。
        :param array_depth: 已消费的顶层数组后缀层数。
        :param first_identifier: 类型名里的首个标识符（用于导入名限定）。
        :param start_pos: 本次类型扫描的起始记号下标（用于最后的类型语法复核）。
        :return: 类型名称字符串，超限或语法错时返回None。
        """
        while self._current < self._tokens_num and self._match_type("L_SQUARE_BRACKET"):
            array_depth += 1
            if self._nesting_depth + array_depth > MAX_NESTING_DEPTH:
                self._raise(NESTING_TOO_DEEP_MESSAGE)
                return None
            result.append(self._get_current().text)
            self._next()
            if not self._match_type("R_SQUARE_BRACKET"):
                self._raise_unexpected_token()
                return None
            result.append(self._get_current().text)
            self._next()
        # 整段切片必须符合文档化的类型语法（见开发疑问记录264二.7的B13与
        # _check_type_slice）
        if not self._check_type_slice(start_pos, self._current):
            return None
        return self._qualify_imported_type("".join(result), first_identifier)

    def _check_type_slice(self, start_pos: int, end_pos: int) -> bool:
        """复核`_parse_type`刚扫过的记号切片是否属于文档化的类型语法（开发疑问记录264二.7的B13）。

        `_parse_type`按括号配平累积记号，原先任意配平的记号序列都能过前端：
        `int[3] a;`、`int[int32] a;` 等被当成合法类型一路送到后端才报错。本方法
        按grammar_zh.md"3. 类型语法"的产生式复核该切片：

            类型     = 类型原子 { "[]" } ;
            类型原子 = 限定名 [ "::<" 类型 { "," 类型 } ">" ]
                     | "(" 类型组 ")" [ "->" "(" [ 类型列表 ] ")" ] ;
            类型组   = [ 类型 { "," 类型 } [ "," ] ] ;
            类型列表 = 类型 { "," 类型 } ;

        元组类型允许空表与尾随逗号（`(T,)`一元组，`(T)`与`(T,)`同义）；函数类型的
        返回表允许为空、不允许尾随逗号；泛型实参表必须非空、不允许尾随逗号，且可
        任意嵌套（源码里的`>>`词法上是RSHIFT，校验时按"一次闭合两层"拆成两个`>`）。
        `()`只在`->`之前作为函数类型的空形参组、或作为零元组类型出现；紧跟返回表
        之后的`[]`修饰整个函数类型（`(int) -> (int)[]`），而`(int)[] -> (int)` 这类
        "后缀之后又出现`->`"的写法不在类型语法内。

        失败时把报错位置设为整个类型切片（首个记号到末个记号），并记录一条
        "Invalid type syntax"错误；返回False由调用方中止解析。
        :param start_pos: 切片起始记号下标（含）。
        :param end_pos: 切片结束记号下标（不含）。
        :return: 切片合法时为True；否则已报错、返回False。
        """
        kinds: list[str] = []
        texts: list[str] = []
        first_info: Optional[SourceInfo] = None
        last_info: Optional[SourceInfo] = None
        for index in range(start_pos, min(end_pos, self._tokens_num)):
            token: Token = self._tokens[index]
            if "_BLANK" in token.type or "_COMMENT" in token.type:
                continue
            if first_info is None:
                first_info = token.src_info
            last_info = token.src_info
            texts.append(token.text)
            if "RSHIFT" in token.type:
                # `>>`一次闭合两层泛型（与_parse_type的角度计数同一口径）
                kinds.extend(["GT", "GT"])
            else:
                kinds.append(_type_token_kind(token))
        if first_info is None or last_info is None:
            return True
        index_pos: int = 0
        total: int = len(kinds)

        def parse_type() -> bool:
            """类型 = 类型原子 { "[]" }"""
            nonlocal index_pos
            if not parse_atom():
                return False
            while index_pos < total and kinds[index_pos] == "L_SQUARE_BRACKET":
                index_pos += 1
                if index_pos >= total or kinds[index_pos] != "R_SQUARE_BRACKET":
                    return False
                index_pos += 1
            return True

        def parse_atom() -> bool:
            """类型原子：限定名[泛型实参] 或 括号类型组[函数返回表]。"""
            nonlocal index_pos
            if index_pos >= total:
                return False
            kind: str = kinds[index_pos]
            if kind == "IDENTIFIER":
                index_pos += 1
                while index_pos < total and kinds[index_pos] == "DOT":
                    index_pos += 1
                    if index_pos >= total or kinds[index_pos] != "IDENTIFIER":
                        return False
                    index_pos += 1
                if index_pos < total and kinds[index_pos] == "GENERIC_START":
                    index_pos += 1
                    if not parse_type():
                        return False
                    while index_pos < total and kinds[index_pos] == "COMMA":
                        index_pos += 1
                        if not parse_type():
                            return False
                    if index_pos >= total or kinds[index_pos] != "GT":
                        return False
                    index_pos += 1
                return True
            if kind != "L_BRACKET":
                return False
            index_pos += 1
            if index_pos < total and kinds[index_pos] == "R_BRACKET":
                # 空括号：零元组类型`()`或函数类型的空形参组
                index_pos += 1
            else:
                if not parse_type():
                    return False
                while index_pos < total and kinds[index_pos] == "COMMA":
                    index_pos += 1
                    if index_pos < total and kinds[index_pos] == "R_BRACKET":
                        break
                    if not parse_type():
                        return False
                if index_pos >= total or kinds[index_pos] != "R_BRACKET":
                    return False
                index_pos += 1
            if index_pos < total and kinds[index_pos] == "ARROW":
                # 函数类型：`->`必须紧跟形参组的右括号；返回表允许为空
                index_pos += 1
                if index_pos >= total or kinds[index_pos] != "L_BRACKET":
                    return False
                index_pos += 1
                if index_pos < total and kinds[index_pos] == "R_BRACKET":
                    index_pos += 1
                else:
                    if not parse_type():
                        return False
                    while index_pos < total and kinds[index_pos] == "COMMA":
                        index_pos += 1
                        if not parse_type():
                            return False
                    if index_pos >= total or kinds[index_pos] != "R_BRACKET":
                        return False
                    index_pos += 1
            return True

        if parse_type() and index_pos == total:
            return True
        start_loc: tuple[int, int, int, int] = first_info.location_tuple
        end_loc: tuple[int, int, int, int] = last_info.location_tuple
        self._src_info.set_loc(start_loc[0], start_loc[1], end_loc[2], end_loc[3])
        self._src_info.set_text(first_info.src_text)
        self._raise(_invalid_type_message("".join(texts)))
        return False

    def _rewritten_member_type_name(self) -> Optional[tuple[str, int]]:
        """元组/函数类型形参表里**成员位置**的类型名：改写为限定名（见_parse_type）。

        成员与顶层类型同样是独立的类型名（如`(string, string)`的两个成员），故
        与_qualify_imported_type对单个类型名同一口径改写；不同之处是这里的点号链
        （限定名，如os.Stat）由本方法一并消费，因为调用方是"逐记号累积"的扫描循环，
        链尾的标识符若不一起吃掉，会被当成下一个成员的开头再改写一次
        （`os.Stat`会变成`os.viola.os.Stat`）。

        :return: (改写后的类型名, 该名字之后的下一个记号下标)；名字未命中导入映射
                 （无需改写）时返回None，调用方保持原有的逐记号累积。
        """
        pos: int = self._current
        parts: list[str] = [self._tokens[pos].text]
        end: int = pos + 1
        while True:
            dot_pos: int = self._skip_blanks_from(end)
            if dot_pos >= self._tokens_num or "DOT" not in self._tokens[dot_pos].type:
                break
            ident_pos: int = self._skip_blanks_from(dot_pos + 1)
            if ident_pos >= self._tokens_num or "IDENTIFIER" not in self._tokens[ident_pos].type:
                break
            parts.append(self._tokens[ident_pos].text)
            end = ident_pos + 1
        qualified: Optional[str] = self._import_qualified_type_name(".".join(parts))
        if qualified is None:
            return None
        return qualified, end

    def _skip_blanks_from(self, pos: int) -> int:
        """从下标pos起跳过空白/注释记号，返回下一个记号的下标（_next同一口径）。"""
        while pos < self._tokens_num and self._tokens[pos].type[0] in ("_BLANK", "_COMMENT"):
            pos += 1
        return pos

    def _import_qualified_type_name(self, name: str) -> Optional[str]:
        """类型名按导入映射改写为其限定名；不是导入的类型时返回None。

        规则与_qualify_imported_type一致：点号限定名（如os.Stat、arr.Array）按
        最长前缀匹配导入映射；单个标识符只在它是导入的类/类型别名/枚举名时改写
        （导入映射里的函数名不是类型，不改写）。
        """
        if "." in name:
            parts: list[str] = name.split(".")
            for i in range(len(parts), 1, -1):
                prefix: str = ".".join(parts[:i])
                if prefix in self._imports:
                    if (_AMBIGUOUS_IMPORT_PREFIX + prefix) in self._imports:
                        # 首段是歧义裸名（`X.Inner`）：不改写，交给后端报歧义
                        # （见开发疑问记录249五·A1/B3）
                        return None
                    return self._imports[prefix] + name[len(prefix):]
            return None
        if name in self._decl_generic_names:
            # 当前声明的泛型参数在类型位置上遮蔽同名导入类型（见_decl_generic_names
            # 与开发疑问记录251二.5）：保持裸名，后端按GenericArgument解析
            return None
        if (_AMBIGUOUS_IMPORT_PREFIX + name) in self._imports:
            # 裸类型名有歧义：**不改写**、保持裸名交给后端名字解析
            # （开发疑问记录249二.12）：后端在内层有同名绑定（形参/局部量）时
            # 解析到它，没有绑定才报"名字歧义"。若在这里报错，形参与歧义导入
            # 同名会连编译都过不去（实测 `sq f(int32 g)` + 两个导出g的通配导入）。
            # 限定名（lib2.Foo）不经过这条分支。
            return None
        if name in self._imports and name in self._symbol_types and \
                self._symbol_types[name][0] in ("CLASS", "TYPE_ALIAS", "ENUM"):
            return self._imports[name]
        return None

    def _qualify_imported_type(self, type_str: str, first_identifier: Optional[str]) -> str:
        """
        类型若以导入的类名开头，替换为其限定名（如Stat -> viola.os.Stat）。
        导入映射中的函数名不会被替换（它们不是类型）。
        限定名（如arr.Array::<int>）按其最长前缀查导入映射，替换为完整路径
        （见开发疑问记录112）。

        本方法只处理"整串类型名就是这一条名字"的情形（含其后的`[]`/`::<...>`后缀）：
        元组/函数类型以`(`开头，其成员名在_parse_type里已逐个改写（见
        _rewritten_member_type_name），整串不能再按首个标识符的长度截前缀。
        原先没有这道判据，`(string, string)`这类以导入类名开头的元组类型被拼成
        `viola.lang.string` + `g,string)`（截掉的首段长度不含开头的`(`），后端拿到
        的名字是`viola.lang.stringg,string)`，报`Type stringg,string) not found`
        ——缺逗号、少括号的报文正是这么来的（见开发疑问记录226五.15）。
        """
        if first_identifier is None:
            return type_str
        if not type_str.startswith(first_identifier):
            return type_str
        if "." in type_str:
            # 限定名：按最长前缀匹配导入映射（如arr.Array::<int> -> viola.util.array.Array::<int>）
            name_end: int = 0
            for i, char in enumerate(type_str):
                if char.isalnum() or char == "_" or char == ".":
                    name_end = i + 1
                else:
                    break
            parts: list[str] = type_str[:name_end].split(".")
            for i in range(len(parts), 1, -1):
                prefix: str = ".".join(parts[:i])
                if prefix in self._imports:
                    if (_AMBIGUOUS_IMPORT_PREFIX + prefix) in self._imports:
                        # 首段是歧义裸名（`X.Inner`）：保持裸名，交给后端报歧义
                        return type_str
                    return self._imports[prefix] + type_str[len(prefix):]
            return type_str
        if first_identifier in self._decl_generic_names:
            # 当前声明的泛型参数在类型位置上遮蔽同名导入类型（见_decl_generic_names
            # 与开发疑问记录251二.5）：保持裸名，后端按GenericArgument解析。
            # 形如`Foo[]`/`Foo`的整体类型名一并保持——泛型参数的数组由后端
            # 类型解析器按元素名解析。
            return type_str
        if (_AMBIGUOUS_IMPORT_PREFIX + first_identifier) in self._imports:
            # 裸类型名由两个通配导入导出：保持裸名交给后端解析（见开发疑问
            # 记录249二.12）——后端在内层有同名绑定时解析到它，否则报名字歧义。
            # 限定名（type_str里有"."）已在上面按最长前缀处理，不会到这里
            return type_str
        if first_identifier in self._imports and first_identifier in self._symbol_types and \
                self._symbol_types[first_identifier][0] in ("CLASS", "TYPE_ALIAS", "ENUM"):
            return self._imports[first_identifier] + type_str[len(first_identifier):]
        return type_str

    @_set_loc_command
    def _parse_typedef_stmt(self) -> Optional[tuple[list[str], list[str]]]:
        """解析类型别名定义语句（using）。

        函数体内的类型别名生成一条TYPE_DEF语句：后端把被别名的类型注册到
        当前作用域的符号表（随作用域生灭，见开发疑问记录163），因此别名仅在
        其所在的块及其内层块中可见。模块级别名不生成定义命令、只有符号条目
        （见_parse_type_alias_def）。
        """
        if not self._match_type("USING"):
            self._raise_unexpected_token()
            return None
        parsed = self._parse_type_alias()
        if parsed is None:
            return None
        alias_name, target_name = parsed
        if alias_name in self._symbol_types:
            self._raise(f"Symbol {alias_name} already exists.")
            return None
        # 记录别名的目标：接收者写成别名时按它查类成员表（见开发疑问记录225
        # 二.3与__class_member_info）
        self._type_alias_targets[alias_name] = target_name
        # 目的名称用$前缀：C层的typedef需要合法标识符，且避免与用户符号重名。
        # 该typedef只在符号表登记（别名不产生C代码引用），文本本身不影响语义
        command: list[str] = [
            f"MAKE STMT TYPE_DEF {alias_name}",
            f"MAKE EXPR TYPE_REF {target_name}",
            "CALL SET_TYPE",
            # 类型定义语句的完成状态由其类型决定（is_finished），无需CALL FINISH；
            # SET_TYPE不弹出类型引用（类型转换共用该命令），故此处显式弹出
            "CALL POP"
        ]
        return command, []

    @_set_loc_command
    def _parse_type_alias_def(self, prefixes: list[str]) -> Optional[tuple[list[str], list[str]]]:
        """解析模块级的类型别名定义（using 别名 = 类型;）。

        别名以独立条目写入符号表（TYPE_ALIAS，见开发疑问记录157）：后端据此
        注册一个独立的别名符号，查找该名称时解析为被别名的类型。因此别名不需要
        生成C代码，也不产生定义命令——本解析器返回空命令，由_parse_def跳过
        ADD_DEF。

        条目格式：`<别名>%<被别名的类型> [public | protected | private]`。
        类型名与类/常量同样按模块命名空间限定，故别名可以跨模块导入使用。
        """
        unexpected: list[str] = list(filter(lambda p: p not in ["public", "protected", "private"], prefixes))
        if len(unexpected) > 0:
            self._raise(f"Unexpected prefix: {' '.join(unexpected)}")
        parsed = self._parse_type_alias()
        if parsed is None:
            return None
        alias_name, target_name = parsed
        # 模块级本地类型别名覆盖同名的导入绑定（须先于重复检查：导入名不算
        # "已存在"，见开发疑问记录53二.2的答复）
        self._shadow_import(alias_name)
        if alias_name in self._symbol_types:
            self._raise(f"Symbol {alias_name} already exists.")
            return None
        # 别名与类一样是类型名：登记到符号类型表，使其可被其他模块导入与限定
        self._symbol_types[alias_name] = "TYPE_ALIAS", []
        # 别名的目标同样登记：接收者写成别名时的成员分流要用它查类成员表
        # （见开发疑问记录225二.3与__class_member_info）
        self._type_alias_targets[alias_name] = target_name
        modifier: str = " ".join(prefixes)
        symbol: list[str] = ["TYPE_ALIAS", f"{alias_name}%{target_name}" + (" " + modifier if modifier != "" else "")]
        return [], symbol

    def _parse_type_alias(self) -> Optional[tuple[str, str]]:
        """解析`using 别名 = 类型`（不含结尾的分号位置之后的记号）。"""
        if not self._match_type("USING"):
            self._raise_unexpected_token()
            return None
        self._next()
        if not self._match_type("IDENTIFIER"):
            self._raise_unexpected_token("Expected an alias name. ", expected="an alias name")
            return None
        alias_name: str = self._get_current().text
        if alias_name in ("unit", "auto"):
            # 这两个词在**类型位置**有专门含义（unit即空元组类型`()`的名字、
            # auto为自动推断），后端/前端的类型解析先于符号表查别名，以它们
            # 命名的别名永远用不上：`using unit = int32;`会被静默接受，而
            # `unit x = 5;`仍按unit的规则拒绝（探针agB/using_void_only与
            # using_void_alias_local，见开发疑问记录265五·D50；第279轮
            # void改名为unit）。按"不可用作别名"报出；`using V = unit;`
            # （unit作用目标）不受影响。void自第279轮起是普通标识符，
            # `using void = int32;`合法。
            self._raise(f"The type name '{alias_name}' can not be used as an alias "
                        f"name: it has a special meaning in type position.")
            return None
        self._next()
        if not self._match_type("ASSIGN"):
            self._raise_unexpected_token("Expected '='. ", expected="'='")
            return None
        self._next()
        # 类型文本按**声明位置**的扫描器取（GlobalParser._parse_type）：本语句也
        # 可能在表达式解析器实例上运行（282轮B9放开后，表达式层的闭包体内的
        # `using X = T;`走到这里），而ExprParser遮蔽了_parse_type（返回TYPE_REF
        # 命令而非类型文本）
        target_name: Optional[str] = GlobalParser._parse_type(self)
        if target_name is None:
            return None
        if not self._match_type("SEMICOLON"):
            self._raise_unexpected_token()
            return None
        self._next()
        return alias_name, target_name

    @_set_loc_command
    def _parse_type_name_list(self, end_symbols: list[str],
                              allow_auto: bool = False,
                              is_return_list: bool = False,
                              allow_auto_returns: bool = False) -> Optional[tuple[list[str], list[str]]]:
        """解析类型-名称列表（类型声明中的参数列表）。

        allow_auto：类型名恰为`auto`时发AUTO_TYPE_REF（自动类型推导），而不是
        按类型名去符号表查找（后者报`Type auto not found`）。仅声明语句（
        _parse_decl_stmt）传True；函数返回值列表不传——那里的`auto`不是合法
        类型（见开发疑问记录239二.11）。

        is_return_list：本列表是函数/方法的**返回表**（`-> (...)`）时为True。
        返回表对`unit`与`this`有专门约束（见开发疑问记录264二.7的B5/B6）：
        `unit`只能作为表中唯一的项（`-> (unit)`等价于`-> ()`），不能与其它项
        混写；`this`只能单独出现（由_parse_func_decl按"构造函数的唯一返回项"
        再校验）。其余位置（局部变量/模块级变量声明）保持原行为。

        allow_auto_returns：返回表里的`auto`类型（第276轮，闭包auto返回槽，
        见开发疑问记录81）。仅闭包声明传True：闭包没有符号表条目，其返回类型
        由体内首次赋值推断（SqDef.finish回填）；具名函数的返回表仍拒绝auto。
        """
        expect_comma: bool = False
        command: list[str] = []
        symbol: list[str] = []
        # 返回表里`unit`/`this`的出现情况（仅is_return_list时使用）：用于报出
        # "与其他项混写"的定向错误，并把位置指到第一个出问题的项上（B5/B6）
        unit_count: int = 0
        unit_info: Optional[SourceInfo] = None
        this_info: Optional[SourceInfo] = None

        def raise_unit_mix(info: Optional[SourceInfo]) -> None:
            """报出"unit与其它返回项混写"（B5），位置取第一个unit项。"""
            if info is not None:
                self._src_info.set_loc(*info.location_tuple)
                self._src_info.set_text(info.src_text)
            self._raise("unit must be the only item of a return type list "
                        "(write '-> (unit)' or '-> ()' for no return values).")

        def raise_this_mix(info: Optional[SourceInfo]) -> None:
            """报出"this与其它返回项混写/重复"（B6），位置取第一个this项。"""
            if info is not None:
                self._src_info.set_loc(*info.location_tuple)
                self._src_info.set_text(info.src_text)
            self._raise("this is only allowed as the constructor return type.")

        while True:
            if self._match_types(end_symbols):
                break
            # 左括号表示构造函数调用形式的声明（TypeName var(...)），
            # 仅在已解析完至少一个类型-变量对后生效
            if expect_comma and self._match_type("L_BRACKET"):
                break
            if expect_comma and not self._match_type("COMMA"):
                # 记号耗尽（如`sq main(int32 a`后直接是文件末尾）：报出本处期望的记号
                # ——参数表/返回类型列表在这里要么接`,`、要么接列表的结束括号；原先
                # 拼出的是冒号后空无一物的`Unexpected token: `（见开发疑问记录221(a)）
                self._raise_unexpected_token("Expected comma. ",
                                            expected=_expected_texts(["COMMA"] + end_symbols))
                return None
            if expect_comma and self._match_type("COMMA"):
                self._next()
                expect_comma = False
            else:
                if self._match_type("THIS"):
                    if not is_return_list:
                        # 变量声明列表里的`this`沿用原有的"只能出现在首位"检查
                        if len(symbol) > 0:
                            self._raise_unexpected_token()
                            return None
                    else:
                        # B6：返回表里的`this`只能单独出现（是否真的是构造函数的
                        # 唯一返回项由_parse_func_decl以声明种类再校验）
                        if unit_count > 0:
                            raise_unit_mix(unit_info)
                            return None
                        if len(symbol) > 0:
                            raise_this_mix(this_info if this_info is not None
                                           else self._src_info.copy())
                            return None
                        if this_info is None:
                            this_info = self._src_info.copy()
                    self._next()
                    symbol.append("THIS")
                    if is_return_list and not self._match_types(end_symbols):
                        # `-> (this, int32 x)`（含尾随逗号的`-> (this,)`）：this必须
                        # 单独出现（B6，开发疑问记录264二.7）；原先该形状在逗号处报
                        # "Unexpected token: ,: this is not a type name"，看不出真正
                        # 原因是this与其它返回项混写
                        raise_this_mix(this_info)
                        return None
                    continue
                type_start_info: SourceInfo = self._src_info.copy()
                # 类型文本按**声明位置**的扫描器取（GlobalParser._parse_type）：
                # 本函数也可能在表达式解析器实例上运行（282轮B9放开后，表达式层的
                # 闭包体的声明/返回表经_parse_func/_parse_decl_stmt走到这里），
                # 而ExprParser遮蔽了_parse_type（它自己的版本返回TYPE_REF命令而非
                # 类型文本）——与_parse_short_lambda的形参类型扫描同一处理
                type_decl = GlobalParser._parse_type(self)
                if type_decl is None:
                    return None
                if type_decl == "unit":
                    # unit是空元组类型`()`的名字（第279轮起；此前写作void）：
                    # 可以作数据变量类型与**有名**返回项（`unit x;`、
                    # `-> (unit r)`）。返回表里**不带名字**的`unit`仍是"没有
                    # 返回值"的独立标记（`-> (unit)`），必须唯一（B5）；带名字
                    # 时按普通空元组类型项处理。
                    if is_return_list and not self._match_type("IDENTIFIER"):
                        if len(symbol) > 0 or unit_count > 0:
                            raise_unit_mix(type_start_info)
                            return None
                        unit_count = 1
                        unit_info = type_start_info
                        expect_comma = True
                        continue
                if is_return_list and unit_count > 0:
                    # `-> (unit, int32 x)`：unit与其它返回项混写（B5）
                    raise_unit_mix(unit_info if unit_info is not None else type_start_info)
                    return None
                if not self._match_type("IDENTIFIER"):
                    if self._match_type("COMMA"):
                        # 形参表与返回值表的每一项都要写成"类型 名字"，紧跟类型出现的
                        # 逗号说明用户把元组类型的逗号写到了括号之外（`-> (int,)`，
                        # 本意是`-> ((int,) r)`，见219后续诊断改进）：原来的
                        # "Unexpected token: ,"看不出该写什么
                        self._raise(
                            "Unexpected token: , (each item of a parameter or return list "
                            "is written as 'Type name': for a tuple type put the comma "
                            "inside the parentheses and give the item a name, "
                            "e.g. '-> ((int,) r)')")
                        return None
                    if not self._raise_if_keyword():
                        self._raise_unexpected_token()
                    return None
                symbol.append(type_decl + "%" + self._get_current().text)
                if type_decl == "auto" and not allow_auto and not (
                        is_return_list and allow_auto_returns):
                    # 函数返回值、模块级变量等**非局部变量**位置的`auto`：只用于
                    # 函数体内带初始值的局部变量（见开发疑问记录239二.11）；
                    # 第276轮起闭包的返回表允许auto（体内赋值推断，见
                    # 开发疑问记录81），其余位置维持拒绝。原先这些位置一律报
                    # 后端的`Type auto not found`（模块级变量那条还丢位置、报
                    # line 0 col 0），看不出auto该用在哪
                    self._raise("'auto' is only allowed for local variables with an "
                                "initializer (or a closure return slot).")
                    return None
                if allow_auto and type_decl == "auto":
                    # `auto 名称 = 表达式;`：发专门的自动类型引用（与闭包声明
                    # `auto 名称 = sq(...) -> (...) {...};`同一命令，见
                    # _parse_closure_stmt），后端据初始值表达式推断变量的实际
                    # 类型（如`auto f = inc;`推断为inc的函数类型）。原先这里按
                    # 普通类型名发TYPE_REF auto，后端查符号表报`Type auto not
                    # found`（见开发疑问记录239二.11）
                    command.append("MAKE EXPR AUTO_TYPE_REF")
                else:
                    command.append(f"MAKE EXPR TYPE_REF {type_decl}")
                command.append(f"CALL ADD_VAR {self._get_current().text}")
                expect_comma = True
                self._next()
        return command, symbol

    def _parse_type_name_list_with_default(self, end_symbols: list[str]) -> Optional[tuple[list[str], list[str], list[str]]]:
        """解析类型-名称列表（类型声明中的参数列表），但是带有默认参数。"""
        expect_comma: bool = False
        command: list[str] = []
        args_symbol: list[str] = []
        defaults: list[str] = []
        while True:
            if self._match_types(end_symbols):
                break
            if expect_comma and not self._match_type("COMMA"):
                # 与_parse_type_name_list同理（见开发疑问记录221(a)）
                self._raise_unexpected_token("Expected comma. ",
                                            expected=_expected_texts(["COMMA"] + end_symbols))
                return None
            if expect_comma and self._match_type("COMMA"):
                self._next()
                expect_comma = False
            else:
                if self._match_type("THIS"):
                    # B6：`this`只能作为构造函数的唯一返回项，不能作形参
                    # （原先首个位置的`this`被接受，且其后直接跟类型时不要求
                    # 逗号，如`fn f(this int32 x)`；见开发疑问记录264二.7）
                    self._raise("this is only allowed as the constructor return type.")
                    return None
                type_start_info: SourceInfo = self._src_info.copy()
                # 类型文本按**声明位置**的扫描器取（GlobalParser._parse_type）：
                # 本函数也可能在表达式解析器实例上运行（282轮B9放开后，表达式层的
                # 闭包体的形参表经_parse_func走到这里），而ExprParser遮蔽了
                # _parse_type（它自己的版本返回TYPE_REF命令而非类型文本，见
                # expression_parser._parse_type）——与_parse_short_lambda的形参
                # 类型扫描同一处理（见开发疑问记录277）
                type_decl = GlobalParser._parse_type(self)
                if type_decl is None:
                    return None
                # unit是空元组类型`()`的名字（第279轮起，此前写作void），可以
                # 作形参类型：`fn f(unit x)`与`fn f(() x)`同义，都是普通的零成员
                # 元组形参；没有名字的`fn f(unit)`与其它类型一样按缺少形参名报错。
                if not self._match_type("IDENTIFIER"):
                    self._raise_unexpected_token()
                    return None
                arg_name = self._get_current().text
                if type_decl == "auto":
                    # 形参写`auto`：只用于函数体内带初始值的局部变量（与
                    # _parse_type_name_list的同一检查、同一文案，见开发疑问记录
                    # 239二.11）；原先报后端的`Type auto not found`
                    self._raise("'auto' is only allowed for local variables with an initializer.")
                    return None
                args_symbol.append(type_decl + "%" + arg_name)
                expect_comma = True
                # 形参名的位置：报"默认参数不在末尾"时用它（见下），因为_next之后
                # _src_info停在形参之后的记号（逗号或右括号）上
                param_loc: tuple[int, int, int, int] = self._src_info.location_tuple
                self._next()
                if len(defaults) > 0 and not self._match_type("ASSIGN"):
                    # 无默认值的形参跟在带默认值的形参之后（见开发疑问记录246二.4的
                    # 答复"应当改成编译错误"）：CPython的语法在此直接拒绝
                    # （SyntaxError: non-default argument follows default argument），
                    # 手册也写"默认参数必须位于参数表末尾"，改前本编译器接受
                    # （`fn bad2(int64 a = 1, int64 b)`可编译，且`bad2(b = 5)`
                    # 还能调用）。位置回退到形参名（见param_loc）。
                    self._src_info.set_loc(*param_loc)
                    self._raise(f"Non-default argument follows default argument: "
                                f"'{arg_name}' has no default value, but an earlier "
                                f"parameter does (default parameters must be at the "
                                f"end of the parameter list).")
                    return None
                if self._match_type("ASSIGN"):
                    self._next()
                    expr_tokens = self._collect_until(["COMMA", "R_BRACKET"], track_nesting=True)
                    if expr_tokens is None:
                        return None
                    command.append(self._add_parsing_slice(expr_tokens))
                    command.append(f"CALL SET_DEFAULT_PARAM {arg_name}")
                    defaults.append(arg_name)
        return command, args_symbol, defaults

    def _raise(self, message: str) -> None:
        """
        记录解析错误日志，并计入本次解析的错误数（见_error_count）。
        :param message: 错误消息。
        """
        self._error_count += 1
        self._fill_src_text()
        self._logger.error(str(CompilerException(message, self._src_info)))

    def _fill_src_text(self) -> None:
        """诊断按报错位置所在的那一行补上源文本（见开发疑问记录221(e)与265五·D41）。

        记号若来自记号缓存，它的src_info里没有源文本：TokenStreamIO只序列化记号的
        文本与位置，不序列化源文本（把整行文本写进每条记号记录会让记号缓存膨胀一倍
        以上，实测87个源文件共+149%）。于是原先解析阶段的诊断在控制台上只有插入符、
        其上一行是空的——用户看不出插入符指的是哪段源码；本轮的列号修正让先前"不可见"
        的插入符显形后，"插入符指向空行"更刺眼。
        这里在**记录诊断时**才读源文件里的那一行：正常路径零开销、记号缓存体积不变，
        读法与词法分析器一致（同一编码、通用换行），故行号口径与词法器相同。词法阶段
        的诊断本身带源文本（词法器就地设置），不会走到这里；后台位置（如
        _collect_until只设位置不设文本）报错时也由此处补上正确的行。

        第265轮起**总是按报错位置重读那一行**（改前"已有源文本就不动"）。表达式
        解析器的`_set_loc_command`系列装饰器在每次子表达式解析成功后把`_src_info`的
        文本设成**刚消费的记号切片**，而位置仍停在其后的记号上；父级随后就在该记号
        上报错时，控制台显示的是上一段表达式文本（跨行时甚至是另一行的内容），插入符
        还对不上（探针agB/stale_text_across_lines、b14_octal_078：`078`显示成`07`、
        插入符停在行尾之外）。源文件里的那一行才是"报错位置所在的源码行"，各处刻意
        set_text的调用也都指向同一行（指向先前记号时该记号的行就是报错位置的行）。
        读不到文件时（单元测试的假路径等）保留已有文本。
        """
        line_number: int = self._src_info.lineno
        if line_number < 1:
            return
        try:
            with open(self._src_info.path, "r", encoding=COMPILER_PARAMS["encoding"]) as file:
                lines: list[str] = file.read().split("\n")
        except OSError:
            # 源文件打不开（如单元测试里用"<test>"这样的假路径）：保留已有文本
            return
        if line_number <= len(lines):
            self._src_info.set_text(lines[line_number - 1])

    def _raise_unexpected_token(self, prefix: str = "", suffix: str = "",
                                expected: Optional[str] = None) -> None:
        """报出"当前记号不是本处语法允许的记号"（见开发疑问记录221(a)）。

        记号流耗尽时当前记号是文本为空串的EOF记号（见_load_tokens），原先各处直接写
        `"Unexpected token: " + self._get_current().text`，于是EOF处的消息是
        `Unexpected token: `——冒号后空无一物：用户看不出这里是"文件没写完"还是
        "记号写错了"，也拿不到"该补什么"的线索。现在EOF处一律改报`Unexpected EOF`
        （与上一轮块体的`Unexpected EOF: expected '}'`同一形状，见开发疑问记录220），
        并在本处语法知道期望什么记号时用expected补上期望文本；不知道时保持裸的
        `Unexpected EOF`（如类型表达式处，任何能开始一个类型的记号都可接受）。
        非EOF情形的措辞**逐字节不变**：prefix/suffix只用于那种"半句话在前后"的
        既有消息（如`Expected comma. `与`... (Viola's 'return' takes no return value...)`）。

        本方法只记录错误（与_raise一致），调用方仍须自行return None中止解析。
        :param prefix: 非EOF情形的消息前缀。
        :param suffix: 非EOF情形的消息后缀。
        :param expected: EOF情形期望的记号文本（如`"';'"`、`"an identifier"`），未知为None。
        """
        if self._current >= self._tokens_num:
            self._raise(f"Unexpected EOF: expected {expected}" if expected is not None else "Unexpected EOF")
            return
        self._raise(prefix + "Unexpected token: " + self._get_current().text + suffix)
        
    @staticmethod
    def _remove_file_lock(path: str) -> None:
        """
        移除文件解析锁。
        :param path: 文件路径。
        """
        remove_file_lock(path)
    
    @staticmethod
    def _set_file_lock(path: str) -> bool:
        """
        设置文件解析锁（防止并发解析）。
        走utils.cache_io.acquire_file_lock：并发编译时另一个进程的--clear-cache
        会让"建锁文件目录"这一瞬抛FileExistsError并中止整次编译（见开发疑问记录211五.16）。
        :param path: 文件路径。
        :return: 锁文件已存在（其他线程正在解析）时返回False，否则返回True。
        """
        return acquire_file_lock(path)

    def __back_loc(self) -> None:
        """
        向后更新源代码位置信息。
        """
        token: Token = self._get_current()
        self._src_info.set_loc(*token.src_info.location_tuple)

    def _get_import_prefix(self, id_list: list[str]) -> list[str]:
        """
        获取标识符中匹配导入路径的前缀部分。
        :param id_list: 标识符分段列表。
        :return: 替换后的标识符列表。
        """
        if len(id_list) == 1:
            # 裸名由两个不同来源的通配导入导出时，只有真正用到裸名才报歧义
            # （见开发疑问记录249二.12）：歧义不在导入处报出，这里也**不改写**
            # 成先导入者的限定名——保持裸名交给后端解析，内层同名绑定（形参/
            # 局部量）才有机会遮蔽它；后端查不到本地绑定时报名字歧义。
            # 限定名（lib2.g）走下面的最长前缀匹配，不受影响
            if (_AMBIGUOUS_IMPORT_PREFIX + id_list[0]) in self._imports:
                return id_list
            # 单一标识符也可能来自from...import（如compute_0(...)）
            if id_list[0] in self._imports:
                target: str = self._imports[id_list[0]]
                if target == id_list[0]:
                    return id_list
                # 实际发生了改写：带上原裸名标记，后端只对改写名做内层遮蔽
                # （见utils.name_marks与开发疑问记录252二.4）
                return [mark_rewritten_name(id_list[0], target)]
            return id_list
        for i in range(len(id_list), 0, -1):
            prefix: str = ".".join(id_list[:i])
            if prefix in self._imports:
                if (_AMBIGUOUS_IMPORT_PREFIX + prefix) in self._imports:
                    # 成员/调用链的首段是歧义裸名（`X.toString()`、`Color.RED`、
                    # `QFoo.KIND`）：不能按先导入者改写成`lib1.X`再静默取第一个
                    # （那样导入顺序会改变结果，且与手册"裸名歧义须报错"矛盾；
                    # 见开发疑问记录249五·A1）。整条链保持裸名，由后端名字解析
                    # 报歧义；内层绑定（形参/局部量）仍可遮蔽它。
                    return id_list
                target: str = self._imports[prefix]
                rewritten: list[str] = [target] + id_list[i:]
                if i == 1 and target != prefix:
                    # 只有"首段单独命中导入表"才是**裸名**改写（`e`→viola.math.e、
                    # `Foo.BAR`的Foo段）：内层同名绑定可以遮蔽它。整条链或前几段
                    # 命中的（`h.Foo`、`os.path.Stat`、`h.Foo.BAR`）是用户显式
                    # 书写的限定名（别名/模块路径），内层同名绑定不得劫持
                    # （开发疑问记录252二.4；探针agExpl252B/q24_alias_local_alias）
                    return [mark_rewritten_name(id_list[0], target)] + id_list[i:]
                return rewritten
        # 未匹配到任何前缀：若其中一段前缀确实是模块（完整点分路径写法），则报出
        # 明确的错误——完整点分路径不隐式导入模块，须先以import语句引入
        # （见开发疑问记录196二.5）；否则该链会被当作逐级取属性，报出与真实原因
        # 无关的"Type <首段> not found"
        for i in range(len(id_list) - 1, 0, -1):
            prefix: str = ".".join(id_list[:i])
            if self._is_current_module_name(prefix):
                # 本文件自己的模块名（见开发疑问记录225-1）：模块对自己的符号
                # 天然可见，不存在"未导入自己"；而与本模块同名的形参/局部变量
                # 按手册"内层绑定优先"解析为变量（`wordCount.toString()`里的
                # wordCount是形参）。原先这里把它当模块引用，报`Module wordCount
                # is not imported: ...`，与真实原因对不上，位置也指在属性访问处。
                # 排除后该链按普通"值.属性"处理——局部存在时解析到局部，不存在
                # 时由后端报"未知的名字/类型"
                break
            if self._module_source_exists(prefix):
                member: str = ".".join(id_list[i:])
                # 已导入的模块：此时是"模块里没有该成员"，报"未导入"会误导
                # （见开发疑问记录196、200）。导入表按成员登记（`import a.b;`登记
                # 的是a.b.成员），故以"存在以该前缀开头的成员"判断模块是否已导入
                if any(name.startswith(prefix + ".") for name in self._imports):
                    self._raise(f"Module {prefix} has no member {member}.")
                else:
                    self._raise(f"Module {prefix} is not imported: add `import {prefix};` "
                                f"before using {member}.")
                return id_list
        return id_list

    @staticmethod
    def __starts_with_assign_target(token_buffer: list[Token]) -> bool:
        """
        判断记号缓冲区是否以赋值语句的目标名称列表开头（即形如`名称列表 = ...`）。

        名称列表是逗号分隔的`名称`或`this.成员`（与_parse_id_list同一形状），
        只有该列表之后紧跟`=`才是赋值语句。

        语句分派原先只按前两个记号是否为[THIS, DOT]就把整套语句当作成员赋值
        （this.成员 = 值;）解析，于是**语句形态的成员方法调用**`this.方法(...);`
        （以及`this.成员.方法(...);`）前两个记号同样命中：_parse_id_list消费掉
        `this.方法`后没有等到`=`，在`(`处报"Unexpected token"并返回None，而解析
        游标停在原地——调用方（块解析）随即把`( ... )`当作下一条语句继续解析，
        后面的记号全部错位，在无关的行上报出"Keyword 'sq' can not be used as an
        identifier"这类误导性错误（见开发疑问记录206）。此处按同一形状向前走一步，
        把非赋值形态留给下面的操作语句按表达式处理。
        :param token_buffer: 记号缓冲区。
        :return: 是否为赋值语句（名称列表之后紧跟`=`）。
        """
        pos: int = 0
        while pos < len(token_buffer):
            if "THIS" in token_buffer[pos].type:
                # this.成员：成员名可以是标识符，也可以是super（this.super形式已移除，
                # 但_parse_id_list仍接受该记号，此处与它保持一致）
                if pos + 2 >= len(token_buffer) or "DOT" not in token_buffer[pos + 1].type or \
                        ("IDENTIFIER" not in token_buffer[pos + 2].type and
                         "SUPER" not in token_buffer[pos + 2].type):
                    return False
                pos += 3
            elif "IDENTIFIER" in token_buffer[pos].type:
                pos += 1
            else:
                return False
            if pos >= len(token_buffer):
                return False
            if "ASSIGN" in token_buffer[pos].type:
                return True
            if "COMMA" not in token_buffer[pos].type:
                return False
            pos += 1
        return False

    @staticmethod
    def __top_level_assign_pos(token_buffer: list[Token]) -> int:
        """
        返回记号缓冲区中第一处位于任何括号之外的`=`的下标（无则-1）。

        多级成员链赋值（this.成员.成员 = ...;）的失败诊断用它识别"确实是赋值语句"：
        此时报出"赋值目标只能是直接成员"，而不是把它当作声明语句去解析（见开发疑问
        记录206）。
        :param token_buffer: 记号缓冲区。
        :return: 最外层`=`的下标，不存在时为-1。
        """
        bracket_level: int = 0
        for pos, token in enumerate(token_buffer):
            if "L_BRACKET" in token.type or "L_SQUARE_BRACKET" in token.type or \
                    "L_CURLY_BRACKET" in token.type:
                bracket_level += 1
            elif "R_BRACKET" in token.type or "R_SQUARE_BRACKET" in token.type or \
                    "R_CURLY_BRACKET" in token.type:
                bracket_level -= 1
            elif bracket_level == 0 and "ASSIGN" in token.type:
                return pos
        return -1

    @staticmethod
    def __inplace_element_assign_pos(token_buffer: list[Token]) -> int:
        """
        返回"就地元素赋值"形状（`a[i] = v;`、`s[0] = "x";`）里最外层`=`的下标，
        不是该形状时返回-1（见开发疑问记录237二.2）。

        本语言按值语义（手册"对象更新操作符"一节与"数组"一节）：`a[i] = v`不是
        合法语句——数组（字符串同样是值）没有就地元素赋值，正确的写法是对象更新式
        `b = a => { [i] = v; }`。该形状原先被"类型-名称段计数"误判为声明语句
        （`a[i]`数出多段、`=`与右侧表达式又各计一段），在`=`处报
        `Unexpected token: =`：看不出真实原因，也不知道该改写成什么。

        判定只看**语法形状**：最外层的`=`（任何括号之外）紧跟在**非空**下标组
        `[...]`的`]`之后。故以下写法都不命中：
        - `a[i] == v;`的`==`是EQ记号、不是ASSIGN（合法表达式语句，段计数的运算符
          提前返回负责放行，见__get_segments_num）；
        - `int32[] a = ...`、`(int, int)[] a = ...`里`]`之后是变量名、`=`之前不是
          `]`，且方括号为空组（类型后缀）；
        - `a => { [i] = v; }`里的`=`在花括号内，不在最外层；
        - `boxes[0].show();`(236轮修好的语句位置元素接收者方法调用)没有`=`。

        `a[i] = v`写在if/try等块内时同样经过本判定（块内语句独立解析与收集）。
        :param token_buffer: 记号缓冲区（不含语句末尾的分号）。
        :return: 该`=`在缓冲区中的下标；不是就地元素赋值时为-1。
        """
        # C风格的"类型 变量名[大小] = ..."声明形状（`int32 a[3] = [1, 2, 3];`）：
        # 第二个标识符之后的`[`与元素赋值的`[`形状相同，无法从语法上区分，但那是
        # 声明意图——不在此报"没有就地元素赋值"，留给原有的声明路径报
        # `Expected comma. Unexpected token: [`（与`int32 a[] = ...`同一口径）
        if len(token_buffer) >= 3 and "IDENTIFIER" in token_buffer[0].type and \
                "IDENTIFIER" in token_buffer[1].type and \
                "L_SQUARE_BRACKET" in token_buffer[2].type:
            return -1
        open_stack: list[int] = []
        # 最近一个收尾的`]`及其配对的`[`下标（元组(open_pos, close_pos)）；圆括号
        # 或花括号收尾会把"最近的下标组"作废，故也记不匹配时为None
        last_square: Optional[tuple[int, int]] = None
        for pos, token in enumerate(token_buffer):
            if "L_BRACKET" in token.type or "L_SQUARE_BRACKET" in token.type or \
                    "L_CURLY_BRACKET" in token.type:
                open_stack.append(pos)
            elif "R_BRACKET" in token.type or "R_SQUARE_BRACKET" in token.type or \
                    "R_CURLY_BRACKET" in token.type:
                if len(open_stack) == 0:
                    return -1
                open_pos: int = open_stack.pop()
                last_square = (open_pos, pos) if "R_SQUARE_BRACKET" in token.type else None
            elif len(open_stack) == 0 and "ASSIGN" in token.type:
                if last_square is None or last_square[1] != pos - 1:
                    # 最外层的第一个`=`不是紧跟在下标组的`]`之后：不是本形状
                    # （如`x = a[i] = 5;`的首个`=`、`this.member = ...`）
                    return -1
                if last_square[1] == last_square[0] + 1:
                    # 空下标组`[]`是数组类型后缀（`int32[] a = ...`），不是元素赋值
                    return -1
                return pos
        return -1

    def __get_segments_num(self, token_buffer: list[Token]) -> Optional[int]:
        """
        计算记号缓冲区中的类型-名称段数量。
        :param token_buffer: 记号缓冲区。
        :return: 段数量。
        """
        bracket_level: int = 0
        segments_num: int = 0
        local_token_buffer: list[Token] = []
        last_was_dot: bool = False
        # 是否已越过最外层的赋值号`=`（见下方分支：`=`之前的运算符意味着本条是
        # 表达式语句而不是声明语句，见开发疑问记录237二.2）
        assign_seen: bool = False
        for pos, token in enumerate(token_buffer):
            if bracket_level == 0:
                if "ARROW" in token.type:
                    if local_token_buffer and "R_BRACKET" in local_token_buffer[-1].type:
                        local_token_buffer.append(token)
                    else:
                        local_token_buffer.clear()
                elif "L_BRACKET" in token.type or "L_SQUARE_BRACKET" in token.type:
                    if local_token_buffer and "ARROW" in local_token_buffer[-1].type:
                        local_token_buffer.append(token)
                    else:
                        local_token_buffer.clear()
                elif "ASSIGN" in token.type:
                    assign_seen = True
                    if not last_was_dot:
                        segments_num += 1
                elif pos > 0 and not assign_seen and \
                        len(set(token.type) & _STMT_EXPR_OPERATOR_TYPES) > 0:
                    # 顶层运算符（**非首记号**）出现在第一个`=`之前：声明语句的
                    # "类型-名称列表"里不可能出现运算符，故本条是表达式语句
                    # （如`a[i] == v;`）。段计数到此为止——`a[i]`只数出一段，
                    # 调用方据此交给操作语句按表达式解析。原先这类语句被段计数
                    # 误判为声明，在运算符处报`Unexpected token: ==`
                    # （见开发疑问记录237二.2）。
                    # 首记号是运算符时不走本分支：`*x = 1;`这类写法的"真实原因"
                    # 是`*`被当成了类型名（见223二.16(b)），交给声明路径的类型名
                    # 检查报`Unexpected token: *: this is not a type name`
                    # ——按表达式语句解析会在`=`处报出指向无关位置的
                    # `Unexpected token: 1`（负向用例neg_star_stmt_type的本义）。
                    return segments_num
                elif "DOT" not in token.type:
                    # DOT 连接的限定名链（如 collections.print_msg_0）作为一个整体只计一段
                    if not last_was_dot:
                        segments_num += 1
                last_was_dot = "DOT" in token.type
            # 方括号与圆括号一样是"括号"（方括号里的下标/切片表达式不计段）。
            # 判据写作`"L_BRACKET" in token.type`曾漏掉`L_SQUARE_BRACKET`
            # （`"L_BRACKET"`不是它的子串）：`boxes[0].show();`里的`[`、`0`、`]`
            # 因此各计一段，段数>1被判为声明语句，在`(`处报"Unexpected token"——
            # 同为语句位置的`b.show();`（段数1）与表达式位置的
            # `int32 y = boxes[0].get();`却都能编过（见开发疑问记录236五）。
            # 数组类型声明`T[] name`仍有两段（名字在后），分类不变。
            if "L_BRACKET" in token.type or "L_SQUARE_BRACKET" in token.type:
                bracket_level += 1
            elif "R_BRACKET" in token.type or "R_SQUARE_BRACKET" in token.type:
                bracket_level -= 1
                if bracket_level == 0 and len(local_token_buffer) == 0:
                    local_token_buffer.append(token)
            if bracket_level < 0:
                self._raise("Unexpected token: " + token.text)
                return None
        return segments_num

    @staticmethod
    def __skip_type_shape(token_buffer: list[Token], pos: int) -> int:
        """
        从`pos`开始跳过一个"类型形状"的记号序列，返回其后一个记号的下标。

        类型形状是标识符（可带限定名链`mod.Cls`与`[]`数组后缀），或者是嵌套的
        元组类型`( T , T [, ...] )`（同样至少两个元素，或者"一个元素 + 尾随逗号"
        的一元组`( T , )`）。本判断刻意比_parse_type
        严格——只认这两种形状，运算符、字面量等一律不认，以免把括号表达式或
        元组字面量误当成类型（见__starts_with_tuple_decl）。
        :param token_buffer: 记号缓冲区。
        :param pos: 起始下标。
        :return: 该形状之后一个记号的下标；形状不符或越界时返回-1。
        """
        if pos >= len(token_buffer):
            return -1
        if "L_BRACKET" in token_buffer[pos].type:
            pos += 1
            if pos < len(token_buffer) and "R_BRACKET" in token_buffer[pos].type:
                # 空元组类型`()`（其类型名是unit）：作为**成员类型**或顶层类型都是
                # 合法的类型语法（`((), int32) t;`、`(int32, ()) t;`）。原先这里
                # 要求括号里至少两个元素（或"一个元素 + 尾随逗号"），`()`被当作
                # 非类型形状，元组类型**裸声明**因此落到表达式解析器报
                # `Unexpected token: t`（带初始化器的写法由段计数识别，不受影响；
                # 探针agA/pv11b与vt2，见开发疑问记录265五·D48）。
                pos += 1
                # 数组后缀`[]`同样粘在类型上（`()[] a;`，见开发疑问记录266
                # 二.3的答复"考虑放开"）：空元组的早退分支原先直接返回，后缀
                # 留给调用方当成表达式，`()[] a;`因此报`Unexpected token: a`。
                while pos + 1 < len(token_buffer) and \
                        "L_SQUARE_BRACKET" in token_buffer[pos].type and \
                        "R_SQUARE_BRACKET" in token_buffer[pos + 1].type:
                    pos += 2
                return pos
            has_comma: bool = False
            while True:
                pos = GlobalParser.__skip_type_shape(token_buffer, pos)
                if pos < 0 or pos >= len(token_buffer):
                    return -1
                if "R_BRACKET" in token_buffer[pos].type:
                    # 嵌套的元组类型同样至少两个元素：`(int)`不是类型
                    return pos + 1 if has_comma else -1
                if "COMMA" not in token_buffer[pos].type:
                    return -1
                if pos + 1 < len(token_buffer) and "R_BRACKET" in token_buffer[pos + 1].type:
                    # 尾随逗号（一元组类型`(T,)`，与CPython的`(val,)`同形，见开发疑问
                    # 记录219二.6）：逗号之后直接闭合括号，本形状合法。返回下标与
                    # 常规分支同一口径（都是"闭合括号之后"）
                    return pos + 2
                has_comma = True
                pos += 1
        elif "IDENTIFIER" in token_buffer[pos].type:
            pos += 1
            while pos + 1 < len(token_buffer) and "DOT" in token_buffer[pos].type and \
                    "IDENTIFIER" in token_buffer[pos + 1].type:
                pos += 2
            # 泛型实例（`Box::<int32>`、`array.Array::<int32>`）：`::<`之后是类型
            # 实参表，按`<`/`>`（含一次闭合两层的`>>`）配对，表内允许类型语法用到的
            # 记号（类型名、点号、逗号、括号、方括号、箭头与嵌套的`::<`）。原先不认
            # 这一段，含泛型实参的**元组类型裸声明**（`(Box::<int32>, int32) x;`）
            # 被判为不是声明、落到表达式解析器报`Unexpected token: x`（带初始化器
            # 的写法由"类型-名称段计数"识别，不受影响；见开发疑问记录239五的
            # agParse探针）。只认类型语法里可能出现的记号：其它记号（运算符、
            # 字面量等）一律按形状不符返回-1，避免把表达式误判成声明。
            if pos + 1 < len(token_buffer) and "GENERIC_START" in token_buffer[pos].type:
                depth: int = 1
                pos += 1
                while pos < len(token_buffer):
                    token_type: tuple[str, ...] = token_buffer[pos].type
                    if "GENERIC_START" in token_type:
                        depth += 1
                    elif "GT" in token_type:
                        depth -= 1
                        if depth == 0:
                            pos += 1
                            break
                    elif "RSHIFT" in token_type:
                        # `>>`一次闭合两层（见_parse_type_list的同一处理）
                        depth -= 2
                        if depth <= 0:
                            pos += 1
                            break
                    elif not any(kind in token_type for kind in (
                            "IDENTIFIER", "DOT", "COMMA", "L_BRACKET", "R_BRACKET",
                            "L_SQUARE_BRACKET", "R_SQUARE_BRACKET", "ARROW")):
                        return -1
                    pos += 1
                else:
                    return -1
            while pos + 1 < len(token_buffer) and "L_SQUARE_BRACKET" in token_buffer[pos].type and \
                    "R_SQUARE_BRACKET" in token_buffer[pos + 1].type:
                pos += 2
            return pos
        return -1

    @staticmethod
    def __starts_with_tuple_decl(token_buffer: list[Token]) -> bool:
        """
        判断记号缓冲区是否以"元组类型 + 变量名"开头的声明（如`(int, int) t;`）。

        带初始化器的元组声明（`(int, int) x = (1, 2);`）由"类型-名称段计数"识别
        ——`=`右侧的表达式至少给出一段；而**不带初始化器**的裸声明
        （`(int, int) t;`，手册"元组的访问"一节写明"元组类型的局部变量可以直接
        声明并整体赋值"）整条语句只数出一段（括号组不计段），段计数把它交给
        操作语句、由表达式解析器按"括号表达式 + 标识符"处理并报
        `Unexpected token: t`（见开发疑问记录209一.2(c)）。

        形状为`( T , T [, T ...] ) 标识符 (;|=|,)`：括号内是以逗号分隔的类型名
        （见__skip_type_shape），右括号之后紧跟变量名，再之后是`;`（裸声明）、
        `=`（带初始化器）或`,`（同一语句内继续声明，如`(int, int) t, int u;`）。
        至少要有两个元素（单个类型不加括号）；**一元组**要写成`(T,)`（尾随逗号，
        与CPython的`(val,)`同形，见开发疑问记录219二.6）。

        一元组`(T)`（**不带**尾随逗号）只在带初始化器（`=`）时才接受为声明，
        见函数末尾：不带初始化器的`(T) 标识符;`与C风格转换语句（`(int64)d;`）
        同形，二者无法区分——若把它读成声明，C用户写的转换语句会被**静默接受**
        为"声明了一个一元组变量"（比报错更糟），故该形状一律按原有的C风格转换
        提示处理（见__c_style_cast_hint）。

        形状不符时一律返回False、由后续分支按原样处理，故**保守优先**：
        `(a + b) * c;`的括号组里有运算符、`(x, y);`的右括号之后没有标识符，
        两者仍按表达式语句（前者是操作语句）处理，不接受为声明。
        :param token_buffer: 记号缓冲区。
        :return: 是否为元组类型的声明语句。
        """
        if "L_BRACKET" not in token_buffer[0].type:
            return False
        pos: int = 1
        has_comma: bool = False
        trailing_comma: bool = False
        is_empty_tuple_type: bool = False
        if len(token_buffer) > 1 and "R_BRACKET" in token_buffer[1].type:
            # 以空元组类型`()`开头的声明（`()[] a;`，见开发疑问记录266二.3的
            # 答复"考虑放开"）：括号里没有成员，`()`自身就是完整类型，游标直接
            # 落在右括号之后，再交给下面的数组后缀/函数类型/变量名判定。
            # 第267轮起用户答复"考虑支持`()`类型变量"（71.txt二.7），裸声明
            # `() a;`同样合法（见下方single_element判据的例外）；第279轮起
            # 空元组类型名写作`unit`（`unit a;`同义；此前写作void）。
            pos = 2
            is_empty_tuple_type = True
        else:
            while True:
                pos = GlobalParser.__skip_type_shape(token_buffer, pos)
                if pos < 0 or pos >= len(token_buffer):
                    return False
                if "R_BRACKET" in token_buffer[pos].type:
                    break
                if "COMMA" not in token_buffer[pos].type:
                    return False
                if pos + 1 < len(token_buffer) and "R_BRACKET" in token_buffer[pos + 1].type:
                    # 尾随逗号（一元组类型`(T,)`）：括号到此闭合，括号里只有一个类型名。
                    # 与常规分支同一口径，跳出后pos停在那个`)`上（其后的`pos += 1`越过它）
                    trailing_comma = True
                    pos += 1
                    break
                has_comma = True
                pos += 1
            pos += 1
        # 函数类型（`(形参组) -> (返回组)`，见开发疑问记录218：`[]`绑定完整的
        # 前置类型，故`(int) -> (int)[] fns;`是"函数类型的数组"声明）：形参组
        # 之后跟`->`时跳过箭头与返回组。返回组与形参组不同——单个元素（`(int)`）
        # 不带尾随逗号也是合法类型，故用"至少一个元素"的循环。
        is_function_type: bool = False
        if pos < len(token_buffer) and "ARROW" in token_buffer[pos].type:
            is_function_type = True
            pos += 1
            if pos >= len(token_buffer) or "L_BRACKET" not in token_buffer[pos].type:
                return False
            pos += 1
            if pos < len(token_buffer) and "R_BRACKET" in token_buffer[pos].type:
                # 空的返回组`()`（`() -> () f;`，无返回值的过程指针；
                # 见开发疑问记录266二.2/二.3对空元组类型的放开）：返回组
                # 为零个元素，与形参组不同——返回组的单个元素不带尾随逗号
                # 也是合法类型，故这里只需直接越过闭合括号。
                pos += 1
            else:
                while True:
                    pos = GlobalParser.__skip_type_shape(token_buffer, pos)
                    if pos < 0 or pos >= len(token_buffer):
                        return False
                    if "R_BRACKET" in token_buffer[pos].type:
                        pos += 1
                        break
                    if "COMMA" not in token_buffer[pos].type:
                        return False
                    pos += 1
        # 类型之后的数组后缀`[]`（`(int, int)[] a;`、`(int,)[] q;`、
        # `(int) -> (int)[] fns;`）：方括号自本轮起与圆括号同等计为括号
        # （见__get_segments_num与开发疑问记录236），这几种形状的段计数因此
        # 只剩变量名一段，必须在此识别——否则落到操作语句、被表达式解析器
        # 按"括号表达式 + 标识符"拒绝（实测`(int32, int32)[] bare;`报
        # `Unexpected token: [`）。
        has_array_suffix: bool = False
        while pos + 1 < len(token_buffer) and "L_SQUARE_BRACKET" in token_buffer[pos].type \
                and "R_SQUARE_BRACKET" in token_buffer[pos + 1].type:
            has_array_suffix = True
            pos += 2
        if pos >= len(token_buffer) or "IDENTIFIER" not in token_buffer[pos].type:
            return False
        pos += 1
        # 括号里只有一个元素、且没有尾随逗号（`(T) 标识符`）：只有带初始化器时
        # 才是声明（见本函数说明；`=`的存在把它与C风格转换语句区分开）。
        # 带箭头或数组后缀时无此二义（C风格转换语句不含`->`，`(int64)d;`也不含
        # `]`），不受该约束。
        single_element: bool = not has_comma and not trailing_comma \
            and not is_function_type and not has_array_suffix and not is_empty_tuple_type
        if pos < len(token_buffer) and "ASSIGN" in token_buffer[pos].type:
            return True
        if single_element:
            return False
        # 记号缓冲区不含语句末尾的分号（收集时把它留在缓冲区之外，见本函数的调用方），
        # 故"变量名即缓冲区的末尾"也是裸声明的形状
        if pos >= len(token_buffer):
            return True
        return "SEMICOLON" in token_buffer[pos].type or "COMMA" in token_buffer[pos].type

    def __member_assign_target(self, token_buffer: list[Token]) -> Optional[str]:
        """
        目标形如`名称(.名称)+ =`时返回该目标的点号文本，否则返回None。

        只认最外层（任何括号之外）的`=`，且目标是纯点号链——`arr[0].f = x`等
        形态不在此列（本函数返回None，语句按原样交给后续分支）。
        名称段可带类型实参列表（`Box::<int32>.sibs = ...`，见开发疑问记录242
        二.7(c)）：该文本随名称一起拼回（`Box::<int32>.sibs`），供调用方
        剥去类型实参后按类名查成员表。
        :param token_buffer: 记号缓冲区。
        :return: 点号文本（如`s.step`），或None。
        """
        pos: int = 0
        names: list[str] = []
        while pos < len(token_buffer) and "IDENTIFIER" in token_buffer[pos].type:
            name: str = token_buffer[pos].text
            pos += 1
            if pos < len(token_buffer) and "GENERIC_START" in token_buffer[pos].type:
                # 泛型实例类型名（`Box::<int32>.sibs = ...;`）：跳过并原样拼回
                # `::<...>`；未闭合的类型实参列表不作本形状处理
                args_end: int = GlobalParser.__type_args_end(token_buffer, pos)
                if args_end < 0:
                    return None
                name += "".join(token.text for token in token_buffer[pos:args_end])
                pos = args_end
            names.append(name)
            if pos < len(token_buffer) and "DOT" in token_buffer[pos].type:
                pos += 1
                continue
            break
        if len(names) < 2 or pos >= len(token_buffer) or "ASSIGN" not in token_buffer[pos].type:
            return None
        return ".".join(names)

    def __c_style_stmt_diagnostic(self, token_buffer: list[Token], start_pos: int) -> bool:
        """
        对"明显是C习惯写法"的语句给出有指向性的报错（返回True表示已报错）。

        这些语句在Viola里本来就不能通过解析，但原有报错与真实原因无关、也看不出该
        怎么改写：`for (int i = 0; ...)`报"Unexpected EOF: expected ';'"（语句收集
        在括号内的第一个分号处就被截断）、`while (i < 3) { ... }`报
        "Unexpected token: ("、`(int64)x`报"Unexpected token: x"、`const int C = 3;`
        报"Expected comma. Unexpected token: C"、`#include <stdio.h>`报
        "Unexpected token: <"、`printf("x");`报"Type printf not found"（把函数名读成
        了类型名）（见开发疑问记录209五.22）。

        此处**只替换报错文本，不改变接受/拒绝判定**：各诊断各自只覆盖原本就无法
        解析的形状（详见各个__c_style_*_hint），能编译的语句不会命中它们。
        报错位置改取语句首记号、不改动判定（原先落在语句收集停下处的后续记号上，
        见下方注释与开发疑问记录222二.5与D4）。
        :param token_buffer: 记号缓冲区（不含语句末尾的分号）。
        :param start_pos: 记号缓冲区首记号在记号流里的下标（报错位置取它，见下）。
        :return: 是否已报错。
        """
        hint: Optional[str] = self.__c_style_loop_hint(token_buffer)
        if hint is None:
            hint = self.__c_style_include_hint(token_buffer)
        if hint is None:
            hint = self.__c_style_decl_hint(token_buffer)
        if hint is None:
            hint = self.__c_style_printf_hint(token_buffer)
        if hint is None:
            hint = self.__c_style_cast_hint(token_buffer)
        if hint is None:
            return False
        # 报错位置改取语句缓冲区的**首记号**：`#include <stdio.h>`这类C习惯写法
        # 不像Viola语句那样以分号结束，语句收集会一直读到文件里下一个顶层分号，
        # 收完时_src_info停在随后那条语句上——原先就着它报错，位置（连同显示出来
        # 的源码行与插入符）落在与提示所说的指令无关的地方（实测`#include`报在
        # 几行之后的`}`上），用户看不出是哪里写错了（见开发疑问记录222二.5与D4）。
        # 源码行随位置一起取首记号的（记号缓存里的src_info不序列化源文本，此时
        # 置空、由_fill_src_text按新位置补读，见开发疑问记录221(e)）。
        first_info: SourceInfo = token_buffer[0].src_info
        start_line, start_col, end_line, end_col = first_info.location_tuple
        if start_pos > 0:
            # `#include`的`#`不在记号里：词法器把它当作空白、写成紧邻首记号的
            # 一个_BLANK记号（见lexer._is_unknown_char_allowed），提示文本里的
            # `#include`与插入符都会少这一个字符。该空白记号的终点与首记号的
            # 起点重合时，`#`正占着首记号起点左边的那一列，把起点左移一格，
            # 让插入符从一个`#`的指令真正开头画起。
            leading: Token = self._tokens[start_pos - 1]
            if "_BLANK" in leading.type and leading.text.endswith("#") and \
                    leading.src_info.location_tuple[2:] == (start_line, start_col):
                start_col -= 1
        self._src_info.set_loc(start_line, start_col, end_line, end_col)
        self._src_info.set_text(first_info.src_text)
        self._raise(hint)
        return True

    def __c_style_loop_hint(self, token_buffer: list[Token]) -> Optional[str]:
        """
        语句是C风格的控制流语句（`for (初值; 条件; 步进) { ... }`、`while (条件) { ... }`、
        `switch (值) { case ...: }`）时返回提示文本，否则返回None。

        Viola因数据不可变而不提供循环语句（手册"循环"一节），也没有`switch`语句，
        C用户的第一反应却是写C的循环/分支，于是拿到与真实原因无关的报错。

        `for`的判定额外要求缓冲区里的圆括号不配对：语句收集只跟踪花括号，遇到括号内
        的分号就停下，故`for (int i = 0; ...)`的缓冲区是`for ( int i = 0`；而合法的
        `for(...)`调用语句（用户自定义了同名函数）括号是配对的，不会命中。
        名字是用户自己定义的符号（`_symbol_types`/`_imports`）时一律不提示——那种
        情况下`while(...)`等写法由用户自己的定义决定含义（如
        `control_flow.while::<int>(...)`的正常用法以`control_flow`开头，本就不在
        此列）。
        :param token_buffer: 记号缓冲区。
        :return: 提示文本，或None。
        """
        first: Token = token_buffer[0]
        if "IDENTIFIER" not in first.type or first.text not in ("for", "while", "switch"):
            return None
        if len(token_buffer) < 2 or "L_BRACKET" not in token_buffer[1].type:
            return None
        if first.text in self._symbol_types or first.text in self._imports:
            return None
        if first.text == "switch":
            return ("C style 'switch' statement is not supported: 'switch (<value>) { case ...: }'. "
                    "Viola has no switch statement; use an if/elif/else chain instead.")
        if first.text == "for":
            if GlobalParser.__is_bracket_balanced(token_buffer):
                return None
            return ("C style 'for' loop is not supported: 'for (<init>; <condition>; <step>)'. "
                    "Viola has no loop statements (data is immutable); use recursion, or the loop "
                    "functions of 'viola.util.control_flow' (forEach/while/doWhile), instead.")
        return ("C style 'while' loop is not supported: 'while (<condition>) { ... }'. "
                "Viola has no loop statements (data is immutable); use recursion, or "
                "'viola.util.control_flow.while', instead.")

    def __c_style_include_hint(self, token_buffer: list[Token]) -> Optional[str]:
        """
        语句是C的预处理包含指令（`#include <stdio.h>`、`#include "myheader.h"`）时
        返回提示文本，否则返回None。

        Viola没有预处理器（手册"向Viola源代码中直接导入C代码"一节）：正确的写法是
        `import cpart <文件名>;`（相当于`#include <文件名>`）。词法器把`#`当作空白
        跳过（见lexer），故缓冲区里剩下的是`include < stdio . h >`——原本被当成
        "比较表达式 + 点号链"解析，报出与真实原因无关的`Unexpected token: <`。

        只认`include < 名 . 名 >`与`include "字符串"`这两种头文件名形状，且
        `include`是用户自己定义的符号时一律不提示；只替换报错文本，不改变判定
        （见开发疑问记录209五.22）。
        :param token_buffer: 记号缓冲区。
        :return: 提示文本，或None。
        """
        first: Token = token_buffer[0]
        if "IDENTIFIER" not in first.type or first.text != "include" or len(token_buffer) < 2:
            return None
        if first.text in self._symbol_types or first.text in self._imports:
            return None
        quoted: bool = len(set(token_buffer[1].type) & {"STRING", "LONG_STRING", "RAW_STRING"}) > 0
        angled: bool = len(token_buffer) >= 6 and "LT" in token_buffer[1].type and \
            "IDENTIFIER" in token_buffer[2].type and "DOT" in token_buffer[3].type and \
            "IDENTIFIER" in token_buffer[4].type and "GT" in token_buffer[5].type
        if not quoted and not angled:
            return None
        # 头文件名只取`include`之后的那一段：`#include`不像Viola语句那样以分号结束，
        # 语句收集会一直读到文件里下一个顶层分号，缓冲区里因此可能粘着后续语句
        if quoted:
            header: str = token_buffer[1].text
        else:
            # 有棱角号的头文件名是`< 名 . 名 >`（见上面的判定），固定5个记号
            header: str = "".join(token.text for token in token_buffer[1:6])
        return f"C style '{'#include ' + header}' is not supported: Viola has no preprocessor; " \
               f"write 'import cpart {header};' instead (see the manual)."

    def __c_style_decl_hint(self, token_buffer: list[Token]) -> Optional[str]:
        """
        语句以C的声明关键字开头（`const int C = 3;`、`long x = 5;`、`typedef int myint;`）时
        返回带Viola写法的提示文本，否则返回None。

        只认"起始处的一个C关键字（见_C_STYLE_DECL_HINTS）之后紧跟一个标识符"的形状——
        即一个C风格的声明。该形状在Viola里本来就无法通过（前端报"Expected comma"或
        后端报"Type long not found"），此处只替换报错文本，不改变判定。
        关键字恰好是用户自己定义的符号（同名类型/函数/变量，含导入的）时一律不提示。
        :param token_buffer: 记号缓冲区。
        :return: 提示文本，或None。
        """
        first: Token = token_buffer[0]
        if "IDENTIFIER" not in first.type or first.text not in _C_STYLE_DECL_HINTS:
            return None
        if len(token_buffer) < 2 or "IDENTIFIER" not in token_buffer[1].type:
            return None
        if first.text in self._symbol_types or first.text in self._imports:
            return None
        return f"C style declaration keyword '{first.text}' is not supported: " \
               f"{_C_STYLE_DECL_HINTS[first.text]}."

    def __c_style_printf_hint(self, token_buffer: list[Token]) -> Optional[str]:
        """
        语句以C的`printf(`开头时返回带Viola写法的提示文本，否则返回None。

        `printf`是C的习惯写法，Viola里没有这个函数：语句`printf("x");`本来就编译
        不过（后端在解析`printf`这个名字时报"Type printf not found"——把函数名读成了
        类型名，看不出该用什么），此处只替换报错文本，不改变判定。

        只认"起始处的标识符`printf`之后紧跟`(`"的形状（点号限定的`io.printf(...)`、
        赋值与声明里的`printf`都不提示）。名字是用户自己定义的符号（含`cpart sq`
        声明的C函数、导入的名字）时一律不提示——`cpart { printf(...); }`块内的C代码
        不经过本诊断。局限：局部变量名为`printf`的函数值调用会被误提示，与其它C习惯
        提示（见_C_STYLE_DECL_HINTS）的既有取舍一致。
        :param token_buffer: 记号缓冲区。
        :return: 提示文本，或None。
        """
        first: Token = token_buffer[0]
        if "IDENTIFIER" not in first.type or first.text != "printf":
            return None
        if len(token_buffer) < 2 or "L_BRACKET" not in token_buffer[1].type:
            return None
        if first.text in self._symbol_types or first.text in self._imports:
            return None
        return "C style 'printf(...)' is not supported: Viola has no C 'printf'; " \
               "use the 'print' function of 'viola.io' instead, or write the C call " \
               "inside a 'cpart { ... }' block (see the manual)."

    def __c_style_cast_hint(self, token_buffer: list[Token]) -> Optional[str]:
        """
        语句里出现C风格的类型转换写法（`(int64)x`、`(is int64)x`）时返回提示文本，
        否则返回None。

        形状是"`(` 类型名 `)` 操作数"：括号内是单个标识符（可带点号链与`[]`后缀，
        即类型名，见__skip_type_shape；不含运算符与字面量），右括号之后紧跟操作数的
        起始记号（见_C_CAST_OPERAND_TYPES，刻意不含`(`与各类运算符，免得把合法的
        `(f)(x)`与`(a) - b`误报成C风格的转换）。Viola的写法`(as T)value`在括号内以
        关键字`as`开头，不会命中；`(is T)value`里的`is`只是标识符，故单独识别。

        紧跟在`->`之后的括号组不判为转换：函数类型声明`(int) -> (int[]) g = f;`的
        返回值一组的形状与`(T)操作数`完全相同（`(int[])`之后是变量名`g`），若一并
        判为C风格转换就会把合法的写法误报（如template_projects/functions_values_0
        的`(int) -> (int) doubleIt = twice;`）。

        该形状本身无法解析（表达式解析器把括号里的类型名当作操作数、随后在真正的
        操作数上停下：`(int64)d`报"Unexpected token: d"、`(is int64)d`报
        "Expected dot. Unexpected token: int64"），此处只替换报错文本
        （见开发疑问记录209五.22）。

        语句开头的`( T ) 标识符`若整体是"元组类型 + 变量名 + 初始化器"的声明形状
        （`(int) t1 = (5,);`；括号里只有一个不带尾随逗号的类型时**必须**带初始化器
        才算，见__starts_with_tuple_decl），则不在此提示：该语句本来就能按声明解析，
        提示它会**改变接受/拒绝判定**（与本函数"只替换报错文本"的约定冲突）。
        语句开头的`(int64)d;`（无初始化器）不在该形状内，仍按C风格转换提示。
        :param token_buffer: 记号缓冲区。
        :return: 提示文本，或None。
        """
        if GlobalParser.__starts_with_tuple_decl(token_buffer):
            # 整体是元组类型的声明形状：本条语句按声明解析（见上），只跳过语句开头
            # 那处匹配，其余位置（如`(int, int) t = (int64)d;`里的`(int64)d`）照旧提示
            start_pos: int = 1
        else:
            start_pos = 0
        for pos in range(start_pos, len(token_buffer) - 2):
            if "L_BRACKET" not in token_buffer[pos].type or "IDENTIFIER" not in token_buffer[pos + 1].type:
                continue
            if pos > 0 and "ARROW" in token_buffer[pos - 1].type:
                continue
            is_form: bool = token_buffer[pos + 1].text == "is"
            shape_start: int = pos + 2 if is_form else pos + 1
            after_type: int = GlobalParser.__skip_type_shape(token_buffer, shape_start)
            if after_type < 0 or after_type + 1 >= len(token_buffer) or \
                    "R_BRACKET" not in token_buffer[after_type].type:
                continue
            operand: Token = token_buffer[after_type + 1]
            if len(set(operand.type) & _C_CAST_OPERAND_TYPES) == 0:
                continue
            type_text: str = "".join(token.text for token in token_buffer[shape_start:after_type])
            if is_form:
                # 记号里不含空白（词法器已把空白去掉），故按源码形状重新拼出`(is T)value`
                return f"'(is {type_text}){operand.text}' is not the Viola cast form: write the " \
                       f"cast as '(as {type_text}){operand.text}', instead."
            source_text: str = "".join(token.text for token in token_buffer[pos:after_type + 2])
            return f"C style cast '{source_text}' is not supported: write the cast as " \
                   f"'(as {type_text}){operand.text}', instead."
        return None

    @staticmethod
    def __is_bracket_balanced(token_buffer: list[Token]) -> bool:
        """
        判断记号缓冲区里的圆括号是否配对。

        语句的记号缓冲在顶层分号处结束，而分号出现在括号内时收集不会停止，故括号
        不配对的缓冲意味着语句在括号中途被截断（见__c_style_loop_hint）。
        :param token_buffer: 记号缓冲区。
        :return: 圆括号是否配对。
        """
        level: int = 0
        for token in token_buffer:
            if "L_BRACKET" in token.type:
                level += 1
            elif "R_BRACKET" in token.type:
                level -= 1
        return level == 0

    @staticmethod
    def __is_update_expr_stmt(token_buffer: list[Token]) -> bool:
        """
        判断记号缓冲区是否为语句形式的对象更新表达式（expr => { ... }）。
        `=>` 记号为UPDATE；若它在任何括号之外、且其前面（同样在任何括号之外）
        没有ASSIGN，则该语句以更新表达式开头，是操作语句而非声明/赋值语句
        （声明与赋值语句的 `=` 一定在源表达式之前，见开发疑问记录142）。
        :param token_buffer: 记号缓冲区。
        :return: 是否为语句形式的对象更新表达式。
        """
        bracket_level: int = 0
        for token in token_buffer:
            if "L_BRACKET" in token.type or "L_SQUARE_BRACKET" in token.type or \
                    "L_CURLY_BRACKET" in token.type:
                bracket_level += 1
            elif "R_BRACKET" in token.type or "R_SQUARE_BRACKET" in token.type or \
                    "R_CURLY_BRACKET" in token.type:
                bracket_level -= 1
            elif bracket_level == 0 and ("UPDATE" in token.type or "ASSIGN" in token.type):
                return "UPDATE" in token.type
        return False

    def _starts_func_literal(self) -> bool:
        """
        判断当前记号（fn/sq）是否是一个函数字面量的开头（auto 名 = sq(...) -> (...) {...}）。

        紧跟其后的有效记号必须是左括号。变量名恰好写成fn/sq时（如
        `(int) -> (int) fn = addOne;`），该记号位于名称位置而非值位置，其后是
        赋值号，不能当作闭包声明处理（见开发疑问记录196）。
        :return: 是否为函数字面量的开头。
        """
        pos: int = self._current + 1
        while pos < self._tokens_num:
            if self._tokens[pos].type[0] not in ("_COMMENT", "_BLANK"):
                return "L_BRACKET" in self._tokens[pos].type
            pos += 1
        return False

    def _starts_import_line(self) -> bool:
        """判断当前记号是否开始一条导入行（import/from，可带可见性前缀，0.2）。

        `import`/`from`直接开始；`public`/`protected`/`private`在前且其后
        （跳过空白/注释）紧跟`import`/`from`的也算（`public import M;`，
        283.txt三·用户指示）。其余可见性开头的记号不算（如`private x = 1;`
        不是导入行——private作为导入可见性按_parse_import_line拒绝）。
        :return: 是否为导入行的起点。
        """
        if self._match_type("IMPORT") or self._match_type("FROM"):
            return True
        if not self._match_types(["PUBLIC", "PROTECTED", "PRIVATE"]):
            return False
        pos: int = self._current + 1
        while pos < self._tokens_num:
            token_type: str = self._tokens[pos].type[0]
            if token_type in ("_BLANK", "_COMMENT"):
                pos += 1
                continue
            return "IMPORT" in token_type or "FROM" in token_type
        return False

    @staticmethod
    def __is_closure_decl_buffer(token_buffer: list[Token]) -> bool:
        """判断语句记号缓冲区是否为闭包**声明**语句的左部（`auto 名 =`）。

        语句收集在函数字面量的`sq`/`fn`记号处停下（见_parse_decl_assign_op_stmt），
        故"auto 名 = sq(...) {...};"的缓冲区恰为`auto`、名字、`=`（可有空白/注释）。
        只有这一形态仍走语句层的闭包声明解析（auto目标类型）；其余形状（赋值右值、
        显式类型声明的初值等）自282.txt三.4(a)的放开起交给表达式层。
        :param token_buffer: 收集到的语句记号（不含当前`sq`/`fn`）。
        :return: 是否为闭包声明语句的左部。
        """
        effective: list[Token] = [t for t in token_buffer if t.type[0] not in ("_BLANK", "_COMMENT")]
        return len(effective) == 3 \
            and "IDENTIFIER" in effective[0].type and effective[0].text == "auto" \
            and "IDENTIFIER" in effective[1].type \
            and "ASSIGN" in effective[2].type

    @staticmethod
    def __starts_with_generic_call(token_buffer: list[Token]) -> bool:
        """
        判断记号缓冲区开头是否为"[限定名链] IDENTIFIER ::<"。

        限定名链是若干级"IDENTIFIER DOT"（模块名/模块别名，如 mod.func::<T>），
        其后的GENERIC_START才是泛型参数列表的开头。裸名调用（IDENTIFIER ::<）是
        本形式的特例（链长为0），故两种写法共用同一判断（见开发疑问记录204五）。
        :param token_buffer: 记号缓冲区。
        :return: 是否以泛型调用的名称部分开头。
        """
        pos: int = 1
        while pos < len(token_buffer) and "DOT" in token_buffer[pos].type:
            if pos + 1 >= len(token_buffer) or "IDENTIFIER" not in token_buffer[pos + 1].type:
                return False
            pos += 2
        return pos < len(token_buffer) and "GENERIC_START" in token_buffer[pos].type

    @staticmethod
    def __is_generic_call(token_buffer: list[Token]) -> bool:
        """
        判断记号缓冲区是否为泛型函数调用语句（[限定名] IDENTIFIER ::<...>(...)。

        泛型参数列表的开头之前是名称（可能还有限定名链），故在遇到GENERIC_START
        之前即使角度深度为0也不得提前返回：否则点号限定的调用（mod.func::<T>(...)）
        会在名称链的DOT处（角度深度仍为0）被判为"非调用"，补丁无效
        （见开发疑问记录204五）。
        :param token_buffer: 记号缓冲区。
        :return: 是否为泛型调用。
        """
        angle_depth: int = 0
        generic_start_seen: bool = False
        for i in range(1, len(token_buffer)):
            if "GENERIC_START" in token_buffer[i].type:
                angle_depth += 1
                generic_start_seen = True
            elif "GT" in token_buffer[i].type:
                angle_depth -= 1
            elif "RSHIFT" in token_buffer[i].type:
                angle_depth -= 2
            if angle_depth < 0:
                return False
            if angle_depth == 0 and generic_start_seen:
                # 泛型参数列表结束：之后紧跟 ( 则为调用，否则为类型声明
                if i + 1 >= len(token_buffer):
                    return False
                return "L_BRACKET" in token_buffer[i + 1].type
        return False

    @staticmethod
    def __type_args_end(token_buffer: list[Token], start_pos: int) -> int:
        """
        跳过从`start_pos`（GENERIC_START记号）开始的类型实参列表，返回列表闭合
        之后的位置；未闭合（记号耗尽前角度深度回不到0）或角度深度先变负时返回-1
        （见开发疑问记录242二.7(c)）。
        :param token_buffer: 记号缓冲区。
        :param start_pos: 类型实参列表开头（GENERIC_START）的下标。
        :return: 闭合后的下标，或-1。
        """
        if start_pos >= len(token_buffer) or "GENERIC_START" not in token_buffer[start_pos].type:
            return -1
        angle_depth: int = 0
        for pos in range(start_pos, len(token_buffer)):
            if "GENERIC_START" in token_buffer[pos].type:
                angle_depth += 1
            elif "GT" in token_buffer[pos].type:
                angle_depth -= 1
            elif "RSHIFT" in token_buffer[pos].type:
                angle_depth -= 2
            if angle_depth < 0:
                return -1
            if angle_depth == 0:
                return pos + 1
        return -1

    @staticmethod
    def __strip_type_args(name_text: str) -> str:
        """
        剥去文本里全部`::<...>`类型实参列表（`Box::<int32>`→`Box`、
        `mod.Box::<int32>`→`mod.Box`，见开发疑问记录242二.7(c)）。

        用于把泛型实例类型名还原成登记的类名（_symbol_types与类成员表里类都按
        声明名登记）；没有类型实参时原样返回。
        :param name_text: 源码里写的接收者文本。
        :return: 剥去类型实参后的文本。
        """
        result: list[str] = []
        pos: int = 0
        while pos < len(name_text):
            marker: int = name_text.find("::<", pos)
            if marker < 0:
                result.append(name_text[pos:])
                break
            result.append(name_text[pos:marker])
            depth: int = 0
            end: int = marker + 3
            while end < len(name_text):
                if name_text.startswith("::<", end):
                    depth += 1
                    end += 3
                    continue
                if name_text[end] == "<":
                    depth += 1
                elif name_text[end] == ">":
                    if depth == 0:
                        end += 1
                        break
                    depth -= 1
                end += 1
            pos = end
        return "".join(result)

    @staticmethod
    def __instantiated_member_stmt_kind(token_buffer: list[Token]) -> Optional[str]:
        """
        判定"泛型实例类型名+成员"语句的类别（见开发疑问记录242二.7(c)）。

        形如`[限定名链] 名称::<类型实参>.成员...`的语句只可能是表达式语句
        （声明语句里类型实参列表之后只能是变量名或数组后缀），返回'expr'；
        其中成员链之后存在**最外层**（圆/方/花括号之外）的`=`时返回'assign'
        （成员赋值的形状，调用方交给成员赋值分支给定向报错）；不是这一形状时
        返回None（调用方照旧按声明语句解析）。
        :param token_buffer: 记号缓冲区。
        :return: 'expr'、'assign'或None。
        """
        pos: int = 1
        while pos < len(token_buffer) and "DOT" in token_buffer[pos].type:
            if pos + 1 >= len(token_buffer) or "IDENTIFIER" not in token_buffer[pos + 1].type:
                return None
            pos += 2
        if pos >= len(token_buffer) or "GENERIC_START" not in token_buffer[pos].type:
            return None
        pos = GlobalParser.__type_args_end(token_buffer, pos)
        if pos < 0 or pos >= len(token_buffer) or "DOT" not in token_buffer[pos].type:
            return None
        bracket_level: int = 0
        for token in token_buffer[pos:]:
            if "L_BRACKET" in token.type or "L_SQUARE_BRACKET" in token.type or \
                    "L_CURLY_BRACKET" in token.type:
                bracket_level += 1
            elif "R_BRACKET" in token.type or "R_SQUARE_BRACKET" in token.type or \
                    "R_CURLY_BRACKET" in token.type:
                bracket_level -= 1
            elif bracket_level == 0 and "ASSIGN" in token.type:
                return "assign"
        return "expr"

    def __next_loc(self, token: Optional[Token] = None) -> None:
        """
        向前更新源代码位置信息。
        :param token: 可选的记号对象，为None则使用当前记号。
        """
        token: Token = self._get_current() if token is None else token
        self._src_info.set_loc(*token.src_info.location_tuple)
        self._src_info.set_text(token.src_info.src_text)
