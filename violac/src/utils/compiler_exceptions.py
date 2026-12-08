# -*- coding: utf-8 -*-
from .source_info import SourceInfo, VIOLA_INIT
from .compiler_params import COMPILER_PARAMS

import os
from threading import Lock
from typing import Optional


class CommandException(Exception):
    """
    命令异常类。
    """

    def __init__(self, message: str) -> None:
        """
        初始化命令异常对象。
        :param message: 错误信息。
        """
        self._message: str = message

    def __str__(self) -> str:
        return self.__class__.__name__ + ": " + self._message

    @property
    def message(self) -> str:
        """获取异常正文（不含类名前缀）。

        调用方据此判断消息是否为空：任务循环在报告完编译错误后抛出空消息的
        CommandException来中止编译（见main_controller._post_task），此时不应
        再往控制台写一行无内容的"CommandException: "（见.ai_changes/0.1/210二.1）。
        """
        return self._message


class InternalCommandException(CommandException):

    def __init__(self, message: str) -> None:
        """
        初始化内部命令异常对象。
        :param message: 错误信息。
        """
        super().__init__("Internal exception occurred, please report this exception.\n" + message)


class CompilerException(Exception):
    """
    编译异常类。
    """

    def __init__(self, message: str, src_info: SourceInfo) -> None:
        """
        初始化编译异常对象。
        :param message: 异常信息。
        :param src_info: 源代码信息。
        """
        self._message: str = message
        self._src_info: SourceInfo = src_info

    def __str__(self) -> str:
        return "\n" + self._src_info.traceback + "\n" + self.__class__.__name__ + ": " + self._message

    @property
    def message(self) -> str:
        """获取异常正文（不含类名前缀与源码位置）。

        调用方据此判别"这是不是同一条报错"（如symbol._resolve_alias按正文里的
        循环标记区分"循环定义"与"未知类型"，见.ai_changes/0.1/230五.16），
        与CommandException.message同一口径。
        """
        return self._message


class InternalCompilerException(CompilerException):
    """
    内部编译异常类。
    """

    def __init__(self, message: str, src_info: SourceInfo) -> None:
        """
        初始化内部编译异常对象。
        :param message: 错误信息。
        :param src_info: 源代码信息。
        """
        super().__init__("Internal exception occurred, please report this exception.\n" + message, src_info)


class CompilerParamError(Exception):
    """
    参数错误。
    """

    def __init__(self, message: str, key: str, value: str) -> None:
        """
        初始化参数错误对象。
        :param message: 错误信息。
        :param key: 出错的参数名。
        :param value: 出错的参数值。
        """
        self._message: str = message
        self._key: str = key
        self._value: str = value

    def __str__(self) -> str:
        return (f"{self._message}\n"
                f"\tat {self._key}:{self._value}\n")


class CompilerExceptionGroup(CompilerException):
    """
    编译异常组类。
    """

    def __init__(self, exceptions: list[CompilerException]) -> None:
        """
        初始化编译异常组对象。
        :param exceptions: 错误列表。
        """
        super().__init__("", src_info=VIOLA_INIT)
        self._exceptions: list[CompilerException] = exceptions

    def __str__(self) -> str:
        return "\n\n".join([str(e) for e in self._exceptions])


def unreachable_warning(message: str, src_info: SourceInfo):
    """
    无法执行警告。
    同时登记该语句，供编译结束时汇总打印（见fn_dropped_statement_summary与
    .ai_changes/0.1/203二.2）：fn体中语句被丢弃时只给出一条警告，警告与生成的代码
    之间夹着大量编译信息，用户很容易漏看。
    :param message: 警告信息。
    :param src_info: 源代码信息。
    """
    # 渲染前按需补上报错位置的源码行（见.ai_changes/0.1/222二.6）：本警告在**记录时**
    # 就把src_info.traceback拼成了文本，而语句的SourceInfo经命令流SET_INFO传过来时
    # 不带源文本（见compiler_vm._set_info），原先插入符上方是空行。口径与前端
    # global_parser._fill_src_text、后端compiler_vm._fill_src_text完全一致；本文件
    # 已有按文件缓存的行表（_read_source_lines），不额外读文件。
    if src_info.src_text == "" and src_info.lineno >= 1:
        lines: list[str] = _read_source_lines(src_info.path)
        if src_info.lineno <= len(lines):
            src_info.set_text(lines[src_info.lineno - 1])
    _report_unreachable_warning(f"{src_info.traceback}\nUnreachableWarning: {message}")
    _record_fn_dropped_statement(src_info)


def _report_unreachable_warning(text: str) -> None:
    """把一条"无法执行"警告写到用户的控制台与日志文件（见.ai_changes/0.1/223二.18）。

    原先走warnings.warn：Python会在正文前后各加一行与用户程序无关的内部信息——
    首行是编译器自己的源码路径与`UserWarning:`（形如
    `...\\src\\utils\\compiler_exceptions.py:135: UserWarning:`，行号随本文件改动
    而变），末行是报错处的`warn(f"{src_info.traceback}\\nUnreachableWarning: ...")`
    源码本身（实测见scratch_M223/agFe223/p15_fn_main的输出）。改走项目自己的logger
    （与backend.compiler_vm._report_compiler_error的报告口径一致）：控制台只剩
    警告正文（源码行、插入符与`UnreachableWarning: <消息>`），日志文件里同样留一份。
    可见渠道不变——Logger的WARNING级既打印到控制台、也写进日志文件；级别过滤与
    其它warning（如编译结束时的丢弃语句汇总，见main_controller）一致。
    :param text: 警告正文（源码行+插入符+位置+`UnreachableWarning: <消息>`）。
    """
    # logger在函数内导入：utils.logger模块本身要导入本模块的CommandException与
    # InternalCompilerException，模块级导入会在"本模块先被加载"（utils/__init__.py
    # 的第一条导入就是本模块）时形成循环导入
    from .logger import Logger
    Logger("Compiler").warning(text)


# fn函数体中被丢弃语句的登记表（见.ai_changes/0.1/203二.2）。
# 键为（源文件路径, 起始行, 起始列, 结束行, 结束列），值为该语句的源码文本
# （源码不可读时为None）：同一语句可能因两趟编译、泛型实例化被多次丢弃，
# 按位置去重后的条数即源码中实际被丢弃的语句数。
_FN_DROPPED_STATEMENTS: "dict[tuple[str, int, int, int, int], Optional[str]]" = {}
# 源文件按行切分结果的缓存：同一模块中可能有多条被丢弃的语句。
# 键为源文件路径，值为该文件按"\n"切分出的行表（与Lexer的读法一致）。
_SOURCE_LINES_CACHE: "dict[str, list[str]]" = {}
# 编译由多个线程驱动（见compiler_vm），登记与读取都必须加锁。
_FN_DROPPED_LOCK: Lock = Lock()


def reset_fn_dropped_statements() -> None:
    """
    清空被丢弃语句的登记表（见.ai_changes/0.1/203二.2）。

    由MainController在每次编译开始时调用：登记表是模块级状态，编译器对象与
    各测试框架可能在同一进程内反复编译，不清空会累积上一次编译的记录。
    """
    with _FN_DROPPED_LOCK:
        _FN_DROPPED_STATEMENTS.clear()


def _read_source_lines(path: str) -> list[str]:
    """
    读取源文件的所有行（读法、编码与Lexer一致，见frontend/lexer.py）。
    :param path: 源文件路径。
    :return: 按"\n"切分出的行表；读取失败时为空表。
    """
    with _FN_DROPPED_LOCK:
        cached: Optional[list[str]] = _SOURCE_LINES_CACHE.get(path)
    if cached is not None:
        return cached
    try:
        with open(path, "r", encoding=COMPILER_PARAMS["encoding"]) as file:
            lines: list[str] = file.read().split("\n")
    except OSError:
        # 编译期间源文件被移动或删除：不影响编译，只是取不到代码内容
        lines = []
    with _FN_DROPPED_LOCK:
        _SOURCE_LINES_CACHE[path] = lines
    return lines


def _statement_source_text(src_info: SourceInfo) -> Optional[str]:
    """
    取被丢弃语句所在源码行的文本（取不到时返回None）。
    语句的源码文本没有随编译命令传到后端：SET_INFO命令只携带位置信息
    （见compiler_vm._set_info），故此处按位置回读源文件。只取起始行：位置中的
    结束位置取自记号的收尾位置（实测为起始位置的下一行，按它截取多行语句会
    连带取到无关的后续语句），所以多行语句只显示首行，末尾以省略号提示
    未显示完整。
    :param src_info: 源代码信息。
    :return: 该语句所在行的文本；源码不可读时返回None。
    """
    lines: list[str] = _read_source_lines(src_info.path)
    lineno: int = src_info.lineno
    if lineno <= 0 or lineno > len(lines):
        return None
    text: str = lines[lineno - 1].strip()
    if text == "":
        return None
    if not text.endswith(";") and not text.endswith("}"):
        # 形似未结束的多行语句：只显示了首行，加省略号提示
        text += " ..."
    return text


def _record_fn_dropped_statement(src_info: SourceInfo) -> None:
    """
    登记一条被丢弃的fn体语句（按位置去重，见.ai_changes/0.1/203二.2）。
    :param src_info: 源代码信息。
    """
    key: tuple[str, int, int, int, int] = (src_info.path, *src_info.location_tuple)
    with _FN_DROPPED_LOCK:
        if key in _FN_DROPPED_STATEMENTS:
            return
    text: Optional[str] = _statement_source_text(src_info)
    with _FN_DROPPED_LOCK:
        _FN_DROPPED_STATEMENTS[key] = text


def fn_dropped_statement_summary() -> str:
    """
    获取fn体被丢弃语句的汇总文本（没有被丢弃的语句时返回空串）。
    逐条给出"文件:行: 代码内容"并给出本模块的条数：fn的函数体只保留计算返回值
    所需的语句，写副作用语句是常见错误（见.ai_changes/0.1/203二.2），在编译结束时
    汇总一次比每条语句一条警告更容易被看到。
    :return: 汇总文本；没有丢弃语句时为空串。
    """
    with _FN_DROPPED_LOCK:
        # 先按位置排序，保证多次编译、多线程下的输出顺序稳定
        records = sorted(_FN_DROPPED_STATEMENTS.items())
    if len(records) == 0:
        return ""
    by_path: "dict[str, list[tuple[int, Optional[str]]]]" = {}
    for (path, lineno, _, _, _), text in records:
        by_path.setdefault(path, []).append((lineno, text))
    result: list[str] = []
    for path, items in by_path.items():
        # 每行明细只写文件名：完整路径已经在分组标题里给出，逐条重复会淹没代码内容
        name: str = os.path.basename(path)
        result.append(f"本模块有{len(items)}条fn体语句被丢弃：{path}")
        for lineno, text in items:
            result.append(f"\t{name}:{lineno}: {text if text is not None else '(源码不可读)'}")
    if len(by_path) > 1:
        # 多模块时再给一个总数：分组标题里的条数只覆盖各自的模块
        result.append(f"（以上{len(by_path)}个模块共有{len(records)}条fn体语句被丢弃。）")
    result.append("（fn的函数体只保留计算返回值所需的语句，被丢弃的语句不会执行；"
                  "需要执行副作用时请改用sq定义该函数。）")
    return "\n".join(result)
