# -*- coding: utf-8 -*-
import os
import shutil
import time

from .controller import Controller, EmptyController, ThreadWithResult
from .single_controllers import LexerController, GlobalParserController, ExprParserController, CompilerVMController
from backend import statement, symbol
from backend.compiler_vm import CompilerVM
from backend.project import Project
from maker import TargetSourceRecorder
from utils import CommandException, CompilerException
from utils.compiler_exceptions import fn_dropped_statement_summary, reset_fn_dropped_statements
from utils.file_marks import CACHE_DIR, LOG_DIR, CACHE_VERSION, CACHE_VERSION_FILENAME, GENERIC_INDEXES_FILENAME


def _clear_dir(path: str) -> None:
    """清空目录。

    Windows上刚结束的进程（如上一次测试运行的可执行文件）可能仍短暂持有
    目录句柄，导致rmtree抛出PermissionError；此处重试若干次，
    仍失败时忽略（后续写入会覆盖文件），避免编译偶发失败
    （见.ai_changes/0.1/71、94关于偶发失败的分析）。
    """
    for _ in range(10):
        try:
            if os.path.exists(path):
                shutil.rmtree(path)
            os.makedirs(path, exist_ok=True)
            return
        except (PermissionError, OSError):
            time.sleep(0.1)
from utils.logger import LOGGER_CONTROLLER, Logger
from utils.task import TaskStack, TaskResultState

import os
import shutil
import subprocess
import sys
import time


class MainController:
    """主控制器类，负责编译流程的整体调度。"""

    # 等待完成信号的最长时间（秒，见ThreadWithResult.finish_signal与.ai_changes/0.1/
    # 225二.9）：正常路径上工作线程一结束就发通知、等待方即时被唤醒，这个超时
    # 只是兜底（线程异常退出、通知没发出时让等待方重新检查状态，不永久挂住）。
    _WAIT_TIMEOUT: float = 0.5

    def __init__(self, workspace: str, entry_path: str, output_path: str, thread_num: int, kwargs: dict[str, str]) -> None:
        """初始化主控制器对象。
        :param workspace: 工作空间路径。
        :param entry_path: 入口文件路径。
        :param output_path: 输出路径。
        :param thread_num: 线程数。
        :param kwargs: 其他参数。
        """
        self._project: Project = Project(workspace, entry_path, output_path)
        # 第二趟编译要重建项目对象（见run），故此处保留其构造参数
        self._output_path: str = output_path
        self._thread_num: int = thread_num
        self._controllers: list[Controller] = [EmptyController() for _ in range(thread_num)]
        self._task_stack: TaskStack = TaskStack()
        LOGGER_CONTROLLER.config_workspace(workspace, output_path)
        self._logger: Logger = Logger("Main")
        self._maker: TargetSourceRecorder = TargetSourceRecorder(workspace, output_path)
        self._workspace: str = workspace
        self._entry_path: str = entry_path
        cache_dir: str = os.path.join(workspace, CACHE_DIR)
        if "clear-cache" in kwargs and kwargs["clear-cache"] == "true":
            _clear_dir(cache_dir)
        self._check_cache_version(cache_dir)
        if "clear-output" in kwargs and kwargs["clear-output"] == "true":
            _clear_dir(output_path)
        if "clear-log" in kwargs and kwargs["clear-log"] == "true":
            _clear_dir(os.path.join(workspace, LOG_DIR))
        # 调试构建开关（见.ai_changes/0.1/223二.5(b)）：为真的编译在每个调试标记
        # （$$_MARK_*）的文本里补上该语句的源码行。默认关闭——开启会改变全部
        # 产物的字节。无条件按kwargs置位：同一进程内可能多次构造（测试跑板、
        # 两趟编译），只有显式给出--debug-marks的那一次才是调试构建。
        statement.set_debug_marks("debug-marks" in kwargs and kwargs["debug-marks"] == "true")

    def _check_cache_version(self, cache_dir: str) -> None:
        """按缓存格式版本校验工作区缓存，版本不符时清空（见.ai_changes/0.1/196二.5(c)）。

        缓存只在"源文件比缓存新"时才重建，而旧版本编译器写下的记号/符号表与
        新版本的解析语义可能不符：不校验版本时它们会被当作最新而一直复用。
        """
        version_path: str = os.path.join(cache_dir, CACHE_VERSION_FILENAME)
        try:
            if os.path.exists(version_path):
                with open(version_path, "r", encoding="utf-8") as file:
                    if file.read().strip() == CACHE_VERSION:
                        return
        except OSError:
            pass
        # 版本缺失或不符：清空缓存目录（含旧版本标记文件），再写入当前版本
        _clear_dir(cache_dir)
        try:
            with open(version_path, "w", encoding="utf-8") as file:
                file.write(CACHE_VERSION)
        except OSError:
            # 无法写入版本文件时不清空已是空目录的缓存：本次编译仍可正常进行，
            # 只是下次仍会走一遍清空（此处不记录日志：logger尚未打开）
            pass

    def run(self) -> None:
        """运行编译流程（两趟编译，见.ai_changes/0.1/200一.2）。

        泛型实例的C名序号原先按"谁先请求谁先编号"分配，请求顺序取决于模块与
        线程的调度，于是同一实例在不同次编译中得到不同的C名。改为两趟：第一趟
        （发现趟）跑完整条流水线但只登记、不写出产物，跑完即得到本次编译的全部
        实例化请求，按类型实参名排序定出确定的序号；第二趟沿用该序号表真正编译
        并写出。序号表持久化在工作区缓存目录下，被跳过的模块沿用其中的旧序号。
        """
        LOGGER_CONTROLLER.open()
        # 丢弃语句的登记表是模块级状态，同一进程内可能反复编译（见run_test.py）
        reset_fn_dropped_statements()
        # 跨模块类登记表同样是进程内状态（一次运行 = 一个工程的一次编译，见
        # symbol.reset_class_facts与.ai_changes/0.1/212二.1）：两趟共用一份，不清
        symbol.reset_class_facts()
        self._logger.info(f"The compiler will run with {self._thread_num} thread{'s' if self._thread_num > 1 else ''}.")
        try:
            # 序号表在编译开始前读入：被跳过的模块沿用其中的旧序号。它不存在时
            # （首次编译、--clear-cache、缓存版本不符清空缓存）不允许跳过任何
            # 模块（见symbol.is_module_skippable），本次编译按冷启动重新编号
            symbol.load_generic_instance_indexes(
                os.path.join(self._workspace, CACHE_DIR, GENERIC_INDEXES_FILENAME))
            self._compile(write_outputs=False)
            # 冻结序号表：本次新出现的实例按类型实参名排序编号，此后不再重排，
            # 故同一实例在第二趟、在后续各次编译中得到同一C名
            new_instances: int = symbol.freeze_generic_instance_indexes()
            symbol.save_generic_instance_indexes(
                os.path.join(self._workspace, CACHE_DIR, GENERIC_INDEXES_FILENAME))
            if new_instances == 0 and not symbol.tail_recursive_second_pass_needed():
                # 发现趟没有得到新实例（且跨模块类登记表没有要求重做，见下）：
                # 序号表与第一趟所用者完全一致，第一趟的编译结果即为最终产物，
                # 补上写出即可（增量编译的常规情形）。finish是幂等的：不动点迭代
                # 已收敛，再跑一次不会新增实例
                self._project.set_write_outputs(True)
                self._project.finish()
            else:
                # 第二趟：第一趟登记的类型对象按临时序号算出了C名，故清空进程内的
                # 泛型注册表重新开始，用冻结后的序号表再编译一遍并写出产物
                symbol.reset_generic_registries()
                self._project = Project(self._workspace, self._entry_path, self._output_path)
                self._task_stack = TaskStack()
                self._controllers = [EmptyController() for _ in range(self._thread_num)]
                self._compile(write_outputs=True)
            self._project.write()
            self._maker.write()
            self._report_fn_dropped_statements()
        except CompilerException as e:
            # 收尾阶段（泛型实例合并、生成产物写出）抛出的编译错误：这部分工作不在
            # VM任务里，错误不经过任务循环的"Critical error"报告。此处按同样方式
            # 报告（编译器拒绝该输入的判定与错误文本都由它给出，见.ai_changes/0.1/200一.2）
            # 报告前同样按需补上报错位置的源码行（见.ai_changes/0.1/222二.6）：这是
            # 后端诊断的第二个报告点（VM任务之外的那一个），负向用例
            # neg_call_too_many_args 走的就是这里
            CompilerVM._fill_src_text(e)
            self._logger.critical(f"Critical error occurred. Stop.\n{e}")
            exit(1)
        except CommandException as e:
            # 空消息的CommandException是任务循环在报告完编译错误后用来中止编译的
            # （见_post_task）：错误正文已由报错的任务记入日志与stderr，此处再写
            # 一行无内容的"CommandException: "只会给每次编译错误添一行噪声
            # （见.ai_changes/0.1/210二.1）
            if e.message != "":
                sys.stderr.write(str(e))
            exit(1)
        finally:
            for controller in self._controllers:
                controller.join()
            LOGGER_CONTROLLER.close()

    def _report_fn_dropped_statements(self) -> None:
        """在编译成功结束时汇总被丢弃的fn体语句（见.ai_changes/0.1/203二.2）。

        fn体的语句被丢弃时，后端只对每条语句发一条Python警告（打在stderr上，
        见utils.compiler_exceptions.unreachable_warning），用户往往漏看；此处
        在编译产物写完之后再列出文件名、行号与代码内容。没有丢弃语句时
        fn_dropped_statement_summary返回空串，不产生任何输出。
        """
        summary: str = fn_dropped_statement_summary()
        if summary != "":
            self._logger.warning(summary)

    def _compile(self, write_outputs: bool) -> None:
        """跑一趟完整的编译流水线。

        :param write_outputs: 是否写出生成产物（第一趟为False，见run）。
        """
        self._project.set_write_outputs(write_outputs)
        entry_path = os.path.abspath(self._entry_path)
        self._task_stack.put(["violac", "parse", entry_path])
        while not self._task_stack.is_finished:
            if self._post_task():
                break
        self._project.finish()

    def _post_task(self) -> bool:
        """处理任务队列中的下一个任务，返回所有任务是否已完成。"""
        # 完成信号快照（见.ai_changes/0.1/225二.9）：先取快照再处理。下面的处理里
        # 一次任务都没派发出去时，要等"自此刻起的任何一次完成"；快照必须先取，
        # 否则会把之前已发生的完成计进新快照，等下去只能等到超时
        snapshot: int = ThreadWithResult.finish_signal.count()
        not_busy: list[int] = self._wait()
        progressed: bool = False
        for i in not_busy:
            result = self._controllers[i].join()
            if result.state != TaskResultState.PASSED:
                self._task_stack.finish_task()
                self._controllers[i] = EmptyController()
            if result.state == TaskResultState.FAILURE:
                self._logger.critical("Critical error occurred. Stop.")
                raise CommandException("")
            if result.state == TaskResultState.DELAYED or result.state == TaskResultState.SUCCESS:
                for task in result.data:
                    self._task_stack.put(task)
            if self._task_stack.is_empty:
                continue
            command = self._task_stack.get()
            progressed = True
            if command[0] == "violac":
                if command[1] == "add-make":
                    self._maker.add_make(command[2])
                    self._task_stack.finish_task()
                else:
                    self._controllers[i] = self._get_controller(command)
                    self._controllers[i].handle(command[1:] + [f"--thread-index={i}"])
            else:
                subprocess.run(command)
                self._task_stack.finish_task()
        if not progressed and not self._task_stack.is_finished:
            # 任务栈为空但仍有任务在执行时，等任一工作线程完成再重试（原先在此
            # time.sleep(0.05)忙等：一样是干等，却最多白拖50ms，见.ai_changes/0.1/225二.9）。
            # 不上"空闲控制器"判断：此时空闲的多半是没活可派的空控制器，拿它当
            # 条件会立刻返回、变成忙等
            ThreadWithResult.finish_signal.wait_for_change(snapshot, self._WAIT_TIMEOUT)
        return self._task_stack.is_finished

    def _get_controller(self, command: list[str]) -> Controller:
        """根据命令创建对应的控制器，每个任务使用独立的控制器实例。"""
        if command[1] == "lex":
            return LexerController(self._workspace)
        elif command[1] == "parse":
            return GlobalParserController(self._workspace)
        elif command[1] == "parse-expr":
            return ExprParserController(self._workspace)
        elif command[1] == "run-vm":
            return CompilerVMController(self._project)
        else:
            raise CommandException("Invalid command")

    def _wait(self) -> list[int]:
        """等待至少一个控制器空闲，返回所有空闲控制器的索引。

        原先每0.1秒轮询一遍所有控制器（见.ai_changes/0.1/225二.9）：小工程一次编译
        有几十个任务，每个任务从完成到被主控发现平均要白等半个轮询周期
        （-j=1实测：8.5s墙钟里6.6s是这种轮询等待，真正的编译只有1.8s）。改为在
        工作线程结束时的完成信号上等待：判断函数在信号的锁内求值，通知也在同一
        把锁内发出，故"判断为全忙"之后发生的完成不会丢失唤醒。
        """
        if len(self._controllers) == 0:
            return [0]
        ThreadWithResult.finish_signal.wait_until(self._has_idle_controller, self._WAIT_TIMEOUT)
        return [i for i, controller in enumerate(self._controllers) if not controller.is_busy]

    def _has_idle_controller(self) -> bool:
        """是否有控制器空闲（作为等待完成信号时的判断函数）。"""
        return any(not controller.is_busy for controller in self._controllers)
