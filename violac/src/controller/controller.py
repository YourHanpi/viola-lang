# -*- coding: utf-8 -*-
from utils import CommandException
from utils.task import TaskResult, TaskResultState

from abc import ABC, abstractmethod
from threading import Condition, Thread
from traceback import format_exc
from typing import Optional, Callable


class FinishSignal:
    """工作线程完成信号：主控线程在它上面等待"有线程完成了任务"。

    主控线程原先用定时轮询发现控制器空闲（见.ai_changes/0.1/225二.9）：小工程一次
    编译有几十个任务，任务完成到被主控发现之间平均要白等半个轮询周期（-j=1的
    实测墙钟里轮询占了大头，真正干活的时间只有一小半）。改为工作线程结束处发
    一次通知、主控线程被即时唤醒，等待时间就从"轮询周期"降到"线程切换"。

    计数（_count）是单调递增的完成次数。等待方若需要"自某时刻起有新完成"，
    取快照并在锁内反复判断即可：通知也在同一把锁内发生，故判断之后发生的完成
    一定会唤醒等待方，不会丢唤醒。

    超时参数是兜底：正常路径上完成通知即时到达；线程异常退出（拿不到通知）时
    由超时让等待方重新检查状态，避免永久挂住。
    """

    def __init__(self) -> None:
        """初始化完成信号：计数为0，无等待者。"""
        self._condition: Condition = Condition()
        self._count: int = 0

    def count(self) -> int:
        """返回当前完成次数（等待"有新完成"前先取快照）。"""
        with self._condition:
            return self._count

    def notify(self) -> None:
        """工作线程结束时调用：完成次数加一，唤醒所有等待者。"""
        with self._condition:
            self._count += 1
            self._condition.notify_all()

    def wait_until(self, predicate: Callable[[], bool], timeout: float) -> None:
        """反复判断predicate，为假时等待通知或超时。

        predicate在锁内求值（通知方持同一把锁），故"求值为假"之后发生的完成
        不会被漏掉。
        :param predicate: 状态判断函数。
        :param timeout: 兜底超时（秒）。
        """
        with self._condition:
            while not predicate():
                self._condition.wait(timeout)

    def wait_for_change(self, snapshot: int, timeout: float) -> None:
        """等到完成次数不再等于snapshot（或超时）。

        :param snapshot: 之前由count()取到的快照。
        :param timeout: 兜底超时（秒）。
        """
        self.wait_until(lambda: self._count != snapshot, timeout)


class ThreadWithResult:
    """带返回值的线程封装类。"""

    # 所有工作线程共享的完成信号（见FinishSignal与.ai_changes/0.1/225二.9）。
    finish_signal: FinishSignal = FinishSignal()

    def __init__(self, target: Callable[[...], TaskResult]) -> None:
        """初始化带返回值的线程对象。
        :param target: 线程目标函数，应返回TaskResult对象。
        """
        self._result: Optional[TaskResult] = None
        self._target: Callable[[...], None] = self.__target_wrapper(target)
        self._thread: Optional[Thread] = None

    @property
    def is_busy(self) -> bool:
        """获取线程是否仍在运行。未启动或已结束时均视为空闲。

        判据是"还没有结果"：__target_wrapper在**所有**退出路径上都会写入结果
        （正常返回、RecursionError、Exception、BaseException，以及目标函数
        返回None的兜底），故"线程已结束"与"_result非None"等价，不会出现
        "线程早已结束而此处永远为真"的情形（见.ai_changes/0.1/226二.13）。
        """
        return self._thread is not None and self._result is None

    def join(self) -> TaskResult:
        """等待线程执行完毕并获取返回值。"""
        if self._thread is None:
            return TaskResult(TaskResultState.PASSED)
        self._thread.join()
        # noinspection PyTypeChecker
        return self._result

    def start(self, *args, **kwargs) -> None:
        """启动线程。"""
        if self.is_busy:
            raise CommandException("Thread is already running.")
        self._result = None
        self._thread = Thread(target=self._target, args=args, kwargs=kwargs)
        self._thread.start()

    _RECURSION_ERROR_MESSAGE: str = (
        "CompilerException: The program is too deeply nested for this compiler: building the "
        "output exhausted the compiler's own stack (about 2.9 MB of C stack; the practical limit "
        "is roughly 900~1000 levels of nested expressions or 250 nested blocks). Split the "
        "expression into several statements or intermediate variables (see the manual's "
        "compile-time limits section).")

    def __target_wrapper(self, target: Callable[[...], TaskResult]) -> Callable[[...], None]:
        """包装目标函数，将返回值保存到实例变量中，并将异常转为失败结果。"""
        def wrapper(*args, **kwargs):
            try:
                try:
                    self._result = target(*args, **kwargs)
                    if self._result is None:
                        # 目标函数没有给出结果：同样按失败记，否则_result恒为None，
                        # 而is_busy正是以"有没有结果"判断线程空闲，主控会像下面
                        # BaseException穿透时一样永远等不到该控制器空闲
                        print("The task thread returned no result: the task is treated as failed.")
                        self._result = TaskResult(TaskResultState.FAILURE)
                except RecursionError:
                    # 编译器自己的C栈耗尽（见.ai_changes/0.1/214五）：写产物阶段沿语句树/
                    # 表达式树/类型树递归下降，深到约900~1000层就会撞上CPython的C栈软
                    # 预算（约2.9MB、不随threading.stack_size放大），报
                    # "RecursionError: Stack overflow"。原先这种情况把编译器的Python
                    # 回溯整段甩给用户（既没有源位置，也看不出是自己的程序嵌套过深），
                    # 此处改报一条明确的用户级错误；**不**捕获其他异常。
                    # 注：这类深度目前没有更早的静态判据——表达式/语句块的上限由前端按
                    # 层计数（1000/250），而"类型语法"（如嵌套元组/数组的类型名）不经
                    # 该计数，故运行期兜底是唯一能覆盖全部形状的判据。
                    print(self._RECURSION_ERROR_MESSAGE)
                    self._result = TaskResult(TaskResultState.FAILURE)
                except Exception:
                    print(format_exc())
                    self._result = TaskResult(TaskResultState.FAILURE)
                except BaseException as exc:
                    # 任务线程以非正常方式结束（SystemExit、KeyboardInterrupt等
                    # BaseException，见.ai_changes/0.1/226二.13）：SystemExit在任务线程里
                    # 表示"请求退出"，但退出的决定权在主控——这里按任务失败记下，
                    # 让主控报出来并正常收尾（线程模块对线程里抛出的SystemExit是
                    # 静默吞掉的，进程不会因此退出）。原先这类异常直接穿透包装函数：
                    # _result保持None，而is_busy正是以"有没有结果"判断线程空闲，
                    # 主控于是每0.5秒超时重查一遍、永远等不到该控制器空闲——
                    # 编译既不报错也不结束。与上面的Exception分支一样，这里打印
                    # 异常类型、消息与回溯（控制台），状态记为FAILURE由主控报出。
                    print(f"The task thread ended abnormally: {type(exc).__name__}: {exc}")
                    print(format_exc())
                    self._result = TaskResult(TaskResultState.FAILURE)
            finally:
                # 无论正常结束还是异常退出都要发完成通知（含BaseException：主控线程
                # 不能因为一个线程异常退出就等不到通知），见finish_signal
                ThreadWithResult.finish_signal.notify()
        return wrapper


class Controller(ABC):
    """控制器抽象基类，定义控制器的基本接口。"""

    def __init__(self, matching_command: list[str]) -> None:
        """初始化控制器对象。
        :param matching_command: 匹配的命令列表。
        """
        self._matching_command = matching_command
        self._current_command: list[str] = []

    @property
    def current_command(self) -> list[str]:
        """获取当前正在处理的命令。"""
        return self._current_command

    @abstractmethod
    def handle(self, command: list[str]) -> None:
        """处理命令。"""
        self._current_command = command

    @property
    @abstractmethod
    def is_busy(self) -> bool:
        """获取控制器是否正忙。"""
        pass

    @abstractmethod
    def join(self) -> TaskResult:
        """等待控制器完成任务并获取结果。"""
        pass

    @staticmethod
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


class SingleController(Controller, ABC):

    def __init__(self, matching_command: str) -> None:
        """初始化单命令控制器对象。
        :param matching_command: 匹配的命令名。
        """
        super().__init__([matching_command])
        self._thread: Optional[ThreadWithResult] = None

    def handle(self, command: list[str]) -> None:
        """处理命令并调用内部处理方法。"""
        super().handle(command)
        if command[0] in self._matching_command:
            try:
                self._handle(*self._get_params(command[1:]))
            except Exception as exc:
                self._handle_error(exc)
                raise CommandException(str(exc)) from exc

    @property
    def is_busy(self) -> bool:
        """获取控制器是否正忙。"""
        return self._thread is not None and self._thread.is_busy

    def join(self) -> TaskResult:
        """等待当前任务执行完毕。"""
        if self._thread is None:
            return TaskResult(TaskResultState.PASSED)
        return self._thread.join()

    @abstractmethod
    def _handle(self, args: list[str], kwargs: dict[str, str]) -> None:
        """内部处理方法，由子类实现具体逻辑。"""
        pass

    def _handle_error(self, exc: Exception) -> None:
        """处理错误。"""
        self._thread.join()
        self._thread = None


class EmptyController(SingleController):
    """空控制器类，用于占位，始终处于空闲状态。"""

    def __init__(self) -> None:
        """初始化空控制器对象。"""
        super().__init__("\0")

    @property
    def is_busy(self) -> bool:
        """获取控制器是否正忙，空控制器始终返回False。"""
        return False

    def _handle(self, args: list[str], kwargs: dict[str, str]) -> None:
        """空处理函数，不执行任何操作。"""
        pass

    def _handle_error(self, exc: Exception) -> None:
        """空错误处理函数，不执行任何操作。"""
        pass
