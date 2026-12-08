# -*- coding: utf-8 -*-
from controller.controller import ThreadWithResult
from controller.main_controller import MainController
from controller.utils_controller import UtilsController
from frontend.utils import required_recursion_limit
from maker.build_driver import print_build_help, run_build
from utils import CommandException
from utils.logger import LOGGER_CONTROLLER, Logger, LogLevel, LogMessage
from utils.workspace_lock import workspace_compile_lock

import os
import sys
import threading

# 工作线程的栈大小（见.ai_changes/0.1/212二.6）。抬高了Python递归上限后，深嵌套
# 输入不再以"干净的RecursionError"收场，而是继续往深处跑；Python自身对
# Python-to-Python的调用不占C栈（3.11+），但经过C层的递归（如C实现的
# 高阶函数回调、解释器内部的C递归）仍按帧消耗C栈，而C层的递归上限
# （Py_C_RECURSION_LIMIT，约1500帧）配Windows默认线程栈（1MB）余量很小。
# 前端与后端的工作都在controller创建的工作线程上跑，故在这里先放大线程栈，
# 使一次编译内的所有线程都拿到它（threading.stack_size只对之后创建的线程生效，
# 本函数在main()最开始调用，之前没有任何线程被创建）。
# 该大小与表达式嵌套上限无关（见.ai_changes/0.1/213二.1：表达式上限降到1000后此值
# 不动）——决定它的是"CPython的C栈软预算（实测约2912kB、不随threading.stack_size
# 放大）必须真的落在物理栈上"这一点：线程栈若小于该预算，深层C递归（后端写产物
# 阶段的语句树遍历，由MAX_BLOCK_NESTING_DEPTH约束（214轮已由500降到250，
# 见frontend/utils.py））会在预算
# 用尽前先踩穿真实栈而段错误。留32MB是给该预算的余量，与表达式上限无关。
THREAD_STACK_SIZE: int = 32 * 1024 * 1024


def _setup_recursion_limit() -> None:
    """抬高Python递归上限与工作线程栈，使深嵌套输入能编过（见.ai_changes/0.1/212二.6）。

    前端按"每层嵌套一次递归"解析：默认的sys.setrecursionlimit(1000)下，括号
    嵌套只能编过12层（第13层起Python抛RecursionError——进程级异常、无源位置，
    用户看到的是编译器自己的堆栈），语句块约160层。上限值按
    frontend.utils.required_recursion_limit()（最大嵌套层数×每层帧数+余量）取，
    超过该层数的输入由前端按层计数报出带源位置的编译错误（见count_nesting），
    不再以Python的RecursionError收场。

    表达式上限由2000降到1000（见.ai_changes/0.1/213二.1）后，此处取到的值随之由
    184000降到112000（=1000×72+40000）；实测1000层括号需约73084帧
    （见whole_test/scratch_fe213/measure_limit.py），余量约3.9万帧。
    """
    limit: int = required_recursion_limit()
    if sys.getrecursionlimit() < limit:
        sys.setrecursionlimit(limit)
    try:
        # 允许失败（部分平台/嵌入环境不接受该大小）：此处只是给深嵌套留余量，
        # 拿不到大栈时行为与改动前一致，不该反过来让编译器起不来
        threading.stack_size(THREAD_STACK_SIZE)
    except (ValueError, RuntimeError):
        pass


def _default_viola_home() -> None:
    """VIOLA_HOME未设置时把它指向仓库自带的viola_libs（见.ai_changes/0.1/44）。

    原先不带VIOLA_HOME直接跑`main.py compile`时，`from viola.io import *`报
    "viola.io is not a valid module path."——运行库位置是仓库自带的已知信息，
    不该要求用户配置。测试跑板（whole_test/*.py）与旧build.py都各自设置该变量，
    它们的行为不受影响；此处只在未设置（或为空）时补默认值，已设置时一律不覆盖。
    """
    if os.environ.get("VIOLA_HOME"):
        return
    # realpath：经符号链接/联接点启动时也指向仓库真实的viola_libs
    os.environ["VIOLA_HOME"] = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))),
        "viola_libs")


def _get_params(command: list[str]) -> tuple[list[str], dict[str, str]]:
    """解析命令行参数，将其分割为位置参数和关键字参数。"""
    args: list[str] = []
    kwargs: dict[str, str] = {}
    for arg in command:
        if not arg.startswith("-"):
            if arg.startswith('"') and arg.endswith('"'):
                arg = arg[1:-1]
            elif arg.startswith("'") and arg.endswith("'"):
                arg = arg[1:-1]
            args.append(arg)
            continue
        if arg.startswith("--"):
            arg = arg[2:]
        elif arg.startswith("-"):
            arg = arg[1:]
        if "=" in arg:
            key, value = arg.split("=", 1)
            if value.startswith('"') and value.endswith('"'):
                value = value[1:-1]
            elif value.startswith("'") and value.endswith("'"):
                value = value[1:-1]
            kwargs[key] = value
        else:
            kwargs[arg] = "true"
    return args, kwargs


def _set_default(args: list[str], kwargs: dict[str, str]) -> tuple[list[str], dict[str, str]]:
    """为未指定的参数设置默认值。"""
    if "o" not in kwargs and len(args) > 0 and args[0] not in ("build", "run"):
        # args[0]是子命令（compile等），其后第一个参数才是工作区（未给出时按
        # 帮助文本取CWD）；原先直接取args[0]会得到"compile/viola-compiled"这样的
        # 输出目录（见.ai_changes/0.1/44）。build/run的默认输出目录由BuildDriver按
        # 项目目录算（入口可以是.vla文件，这里只看得见路径字符串）。
        workspace: str = args[1] if len(args) > 1 else "."
        kwargs["o"] = os.path.join(workspace, "viola-compiled")
    if "j" not in kwargs:
        kwargs["j"] = "1"
    elif kwargs["j"] == "true":
        kwargs["j"] = str(os.cpu_count() - 1)
    return args, kwargs


def _check_entry_path(entry_path: str, workspace: str, output_path: str) -> None:
    """检查入口源文件，不存在时按普通编译错误报告并结束（见.ai_changes/0.1/212二.13）。

    `-i=`写错文件名、指向目录或写空时，原先报的是Python回溯：文件名不存在/指向
    目录时是Lexer.lex里open()抛出的FileNotFoundError/PermissionError（经
    controller的任务线程打印到控制台），空文件名时是后端Project取命名空间时
    os.path.relpath("")抛出的ValueError（打印在main.py的调用处）。两种都带
    Python堆栈、退出码虽为1但不是编译错误。

    此处按"源文件不存在"统一成普通编译错误：正文形如
    `Source file not found: <路径>`，走与其它编译错误相同的报告路径
    （日志的[ERROR]行与收尾的[CRITICAL]行，见main_controller里的错误报告），
    以非零退出码结束。与后端的同名检查不冲突、不重复报——后端的
    "Source file not found"（compiler_vm.compile）针对的是"编译途中源文件消失"
    （以及被导入模块的缓存与源文件不同步），入口文件在这里就已被拒绝，
    不会再进到后端。

    :param entry_path: 入口源文件路径（-i的值，未给出时为空串）。
    :param workspace: 工作区路径（日志目录用它定位）。
    :param output_path: 输出目录（日志文件按它命名）。
    """
    if entry_path != "" and os.path.isfile(entry_path):
        return
    # 空路径（-i=或未给出-i）没有可打印的名字，按"(empty)"报，避免正文只剩冒号
    display: str = entry_path if entry_path != "" else "(empty)"
    message: str = f"Source file not found: {display}"
    LOGGER_CONTROLLER.config_workspace(workspace, output_path)
    try:
        LOGGER_CONTROLLER.open()
    except OSError:
        # 工作区不可写（日志文件建不出来）不该盖掉真正的报错：Logger会因日志文件
        # 未打开而抛内部异常，故这里直接按同样的格式写到stderr
        sys.stderr.write(str(LogMessage(LogLevel.ERROR, "Main", message)) + "\n")
        sys.stderr.write(str(LogMessage(LogLevel.CRITICAL, "Main", "Critical error occurred. Stop.")) + "\n")
        sys.exit(1)
    logger: Logger = Logger("Main")
    logger.error(message)
    logger.critical("Critical error occurred. Stop.")
    LOGGER_CONTROLLER.close()
    sys.exit(1)


# 编译器自身C栈耗尽时的报错文本：与controller.Controller的同名常量**同一份**
# （原先两处各写一份，改文案时容易漏改一处——本轮改为只保留控制器里的那份，
# 此处按名引用；见.ai_changes/0.1/215）。
_RECURSION_ERROR_MESSAGE: str = ThreadWithResult._RECURSION_ERROR_MESSAGE


def main() -> None:
    """Viola编译器入口函数。"""
    _default_viola_home()
    _setup_recursion_limit()
    # -h/--help与不带参数一样直接给帮助（见.ai_changes/0.1/212二.13：入口的参数处理
    # 不该以Python回溯收场——_get_params会滤掉"--"开头的记号，args为空时
    # 走到下面的args[0]就会抛IndexError）
    if len(sys.argv) < 2 or any(a in ("-h", "--help") for a in sys.argv[1:]):
        UtilsController().run("help", [], {})
        # build/run的帮助不在UtilsController里（该文件不由本会话维护），追加打印
        print_build_help()
        return
    args, kwargs = _get_params(sys.argv[1:])
    args, kwargs = _set_default(args, kwargs)
    if kwargs["j"].isdecimal():
        threads_num: int = int(kwargs["j"])
    else:
        raise CommandException("Parameter '-j' should be integer")
    if args[0] == "compile":
        # 工作区未给出时取CWD（与帮助文本一致；原先args[1]直接越界抛IndexError）
        workspace: str = args[1] if len(args) > 1 else "."
        # 入口源文件先检查（见_check_entry_path）：不存在时在这里就以普通编译错误
        # 结束，不进编译流水线——后端Project的构造对空路径会先抛ValueError
        entry_path: str = kwargs.get("i", "")
        _check_entry_path(entry_path, workspace, kwargs["o"])
        try:
            if os.environ.get("VIOLA_INTERNAL_WORKSPACE_LOCK_HELD") == "1":
                # build/run holds the same lock across compile, link and optional execution.
                MainController(workspace, entry_path, kwargs["o"], threads_num, kwargs).run()
            else:
                # Cache, module registry and generic indexes are workspace-wide; serialize
                # complete compile sessions, including --clear-cache (development record 271·D3).
                with workspace_compile_lock(workspace):
                    MainController(workspace, entry_path, kwargs["o"], threads_num, kwargs).run()
        except RecursionError:
            # 编译器自己的C栈耗尽（见.ai_changes/0.1/214五）：写产物阶段沿语句树/
            # 表达式树/类型树递归下降，深到约900~1000层就撞上CPython的C栈软预算
            # （约2.9MB、不随threading.stack_size放大）。原先这种情况以编译器的
            # Python回溯收场（既没有源位置、也看不出是自己的程序嵌套过深），
            # 此处改报一条明确的用户级错误；只捕获RecursionError，其他异常照旧
            # 由各控制器自己的包装处理。
            # 注：这类深度目前没有更早的静态判据——表达式/语句块的上限由前端按
            # 层计数（1000/250），而"类型语法"（嵌套元组/数组的类型名）不经该
            # 计数，故入口兜底是唯一能覆盖全部形状的判据。
            print(_RECURSION_ERROR_MESSAGE)
            sys.exit(1)
    elif args[0] in ("build", "run"):
        # 编译Viola->C并用C编译器与运行库一起链接（可选运行），见maker/build_driver.py
        target: str = args[1] if len(args) > 1 else "."
        workspace: str = os.path.abspath(
            os.path.dirname(target) if os.path.isfile(target) and target.endswith(".vla") else target)
        if not os.path.isdir(workspace):
            # Let build_driver preserve its normal "project directory not found" diagnostic.
            # Trying to place a lock under a nonexistent workspace would instead leak an
            # unrelated FileNotFoundError before argument validation.
            run_build(args[1:], kwargs, run_after=(args[0] == "run"))
            return
        with workspace_compile_lock(workspace):
            # The child compile process belongs to this locked build and must not try to
            # acquire the same non-reentrant workspace lock.
            env_name = "VIOLA_INTERNAL_WORKSPACE_LOCK_HELD"
            old_value = os.environ.get(env_name)
            os.environ[env_name] = "1"
            try:
                run_build(args[1:], kwargs, run_after=(args[0] == "run"))
            finally:
                if old_value is None:
                    os.environ.pop(env_name, None)
                else:
                    os.environ[env_name] = old_value
    else:
        UtilsController().run(args[0], args[1:], kwargs)
        if args[0] == "help":
            # 帮助里也要列出build/run（见.ai_changes/0.1/44），追加打印
            print_build_help()


if __name__ == "__main__":
    main()
