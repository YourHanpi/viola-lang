# -*- coding: utf-8 -*-
"""缓存文件的原子写出与韧性读取（见.ai_changes/0.1/211五.16）。

前端与后端把记号流、命令流、符号表、符号类型表、导入表等中间结果写在
工作区的缓存目录下（后缀见utils.file_marks），下一次编译时再读回。这些文件
在"检查存在"与"读取"之间可能消失或尚未写出：同一工作区上的并发编译进程会
删除/重建同一个缓存目录（--clear-cache即整目录清空，见main_controller._clear_dir），
同一进程内的调度也会删掉派生的表达式命令流（见global_parser._invalidate_expr_command_cache）。
读侧原先在"存在性检查"与"open"之间没有任何保护，抛出的FileNotFoundError以
内部错误打断整次编译，控制台只剩"[CRITICAL] Critical error occurred. Stop."，
真正的报错正文被丢掉（本机实测HEAD上约1/16，满载时更高）。

本模块提供两类保证：

- **写出**：文本走file_marks.write_text_atomic（写临时文件+原子改名），二进制
  （记号流）走write_bytes_atomic。读者在任何时刻都只会看到某个完整版本。
- **读取**：调用方用read_text_or_none/read_bytes_or_none把"文件缺失/内容不完整/
  解码失败"统一当作"缓存未命中"，退化为重建该缓存。重建次数由
  note_cache_rebuild_attempt限制（同一个缓存重建尝试过多时不再重建，
  调用方应报出真正的错误正文而不是无限循环）。
"""
import os
import threading
import time
from typing import Optional

from .compiler_params import COMPILER_PARAMS
# 文本缓存一律走既有的原子写出（写临时文件+原子改名，见.ai_changes/0.1/128）：
# 本模块不重复实现一份，避免两处实现漂移
from .file_marks import set_file_lock, break_stale_file_lock, write_text_atomic, \
    describe_pending_file_lock
from .logger import Logger

__all__ = ["write_text_atomic", "write_text_atomic_resilient", "write_bytes_atomic",
           "read_text_or_none", "read_lines_or_none", "read_lines_complete_or_none",
           "read_bytes_or_none", "note_cache_rebuild_attempt", "acquire_file_lock",
           "note_rebuild_cycle", "clear_rebuild_cycles",
           "MAX_CACHE_REBUILD_ATTEMPTS", "MAX_REBUILD_CYCLES"]

# 同一个缓存文件允许的"重建尝试"次数（见note_cache_rebuild_attempt）。
# 一次正常的重建（缓存过期/缺失）不算在内：只有"读到不可用的缓存"才计数，
# 正常情形下最多发生一次。取小值即可拦住死循环。
MAX_CACHE_REBUILD_ATTEMPTS: int = 4

# 同一个（阶段, 缓存路径）允许的"重新入队等待重建"次数（见note_rebuild_cycle）。
# 取值依据（见.ai_changes/0.1/211五.16的实测）：一次正常的冷启动里，一个模块的
# parse任务因"导入的模块尚未解析"而自我重排的次数不超过它的导入语句条数
# （全仓实测最多11条；本机冷启动实测单模块最大9次），加上并发取锁时的重试，
# 合法构建的连续重排次数在数十以内。取64既留出数倍余量，又能在"缓存目录被
# 并发清空、重建又立刻被删"的死循环里很快收敛到一条真实报错。
MAX_REBUILD_CYCLES: int = 64

# 重建尝试计数（进程内，键为(阶段, 缓存路径)）。加锁是因为前端与后端都在
# 多线程下跑（见main_controller的线程池）
_REBUILD_ATTEMPTS_LOCK: threading.Lock = threading.Lock()
_REBUILD_ATTEMPTS: dict[tuple[str, str], int] = {}
# 重新入队计数（进程内，键为(阶段, 缓存路径)）：与上面的"读到不可用缓存"计数
# 分开，因为两者的正常上界与处置都不同（见note_rebuild_cycle）
_REBUILD_CYCLES: dict[tuple[str, str], int] = {}


def write_bytes_atomic(path: str, data: bytes) -> bool:
    """原子写出二进制文件：先写同目录下的临时文件，再改名到目标路径。

    与file_marks.write_text_atomic同理（见.ai_changes/0.1/128）：直接以"wb"打开
    目标文件会先把文件截断，并发读者可能读到写了一半的内容——记号流
    （.vlatoken/.vlaexpr）是二进制且按长度解析，读到半截内容会解析出错误的
    记号序列。改名（os.replace）在Windows上对已打开的目标文件会被拒绝，
    故与write_text_atomic一样重试若干次，长时间失败才退化为直接写出。
    :param path: 目标文件路径。
    :param data: 要写入的字节。
    :return: 缓存成功写入时为True，否则为False。
    """
    directory: str = os.path.dirname(path)
    if directory != "":
        # 缓存目录由_set_file_lock等创建；此处兜底，避免目录缺失时写出失败
        try:
            os.makedirs(directory, exist_ok=True)
        except OSError:
            pass
    temp_path: str = f"{path}.tmp${os.getpid()}${threading.get_ident()}"
    try:
        with open(temp_path, "wb") as file:
            file.write(data)
        for _ in range(50):
            try:
                os.replace(temp_path, path)
                return True
            except OSError:
                if not os.path.exists(temp_path):
                    # 临时文件已不在（目录被清空等）：改名永远不会成功，
                    # 直接退化为下面的直接写出
                    break
                # 目标文件可能正被读者/其他进程打开（Windows下改名会被拒绝），
                # 稍后重试
                time.sleep(0.02)
        # 长时间无法改名（如目标被其他进程独占）：退化为直接写出，
        # 与改动前行为一致，避免此处直接失败
        with open(path, "wb") as file:
            file.write(data)
        return True
    except OSError as e:
        # 连临时文件都写不出（目录被清空/磁盘只读等）：不在此处中断编译，
        # 调用方按"缓存未写出"处理（下次编译重建）
        Logger("CacheIO").debug(f"Cannot write cache file {path}: {e}")
        return False
    finally:
        try:
            os.remove(temp_path)
        except OSError:
            pass


def write_text_atomic_resilient(path: str, text: str) -> bool:
    """缓存文件的原子写出：对"缓存目录刚被并发进程清空"容错，不向调用方抛异常。

    write_text_atomic（utils.file_marks）在"建目录"与"写临时文件"之间没有保护：
    同一工作区上另一个编译进程的--clear-cache把整个缓存目录删掉时，临时文件的
    open会抛FileNotFoundError，从**写出**侧以内部错误打断整次编译、丢掉真正的
    报错正文（实测：30次并发编译同一份报错源文件，改前有4次以
    `...vlasymt.tmp$14828$14428`的FileNotFoundError中止，见.ai_changes/0.1/211五.16）。
    缓存是可选产物：写不出就不写（读侧按"缓存未命中"重建，见本模块其余部分），
    绝不能因此中断编译。故首次失败后重建目录并重试一次，仍失败则放弃并记debug。

    **只用于缓存文件**：产物（.c/.h、__main__.c）的写出不走本函数——产物写不出
    必须报错，静默跳过会产出"编译成功但没有产物"的假象。
    :param path: 目标文件路径。
    :param text: 要写入的文本。
    :return: 是否写出成功。
    """
    for attempt in (0, 1):
        try:
            write_text_atomic(path, text)
            return True
        except OSError as e:
            if attempt == 0:
                directory: str = os.path.dirname(path)
                if directory != "":
                    try:
                        os.makedirs(directory, exist_ok=True)
                    except OSError:
                        pass
                continue
            Logger("CacheIO").debug(f"Cannot write cache file {path}: {e}")
    return False


# 被占用的解析锁的周期性warning（见.ai_changes/0.1/223二.8：持有者活着或pid被复用时，
# 按STALE_LOCK_TIMEOUT*6=3600秒的上限接管，此前该模块在"取锁失败→重新入队"里以约
# 9条/秒空转，日志里只有DEBUG级的`File is being parsed by another thread`，用户看不到
# 任何诊断，最长静默3600秒。
#
# 节奏：同一模块（缓存路径）连续等待超过LOCK_WAIT_WARN_AFTER_S秒给出**第一条**，
# 之后每LOCK_WAIT_WARN_REPEAT_S秒至多一条（不能每秒一条）。首条前留一个小宽限，
# 而不是"第一次取锁失败就给"：正常并发编译里两个进程短暂抢同一把锁是常态
# （各方在秒级内完成），逐次争用各记一条会把日志淹没；宽限只影响"什么时候开始报"，
# 不影响"报不报"——真被卡住时（探针p05的活pid用例）等待以小时计，宽限可以忽略。
LOCK_WAIT_WARN_AFTER_S: float = 5.0
LOCK_WAIT_WARN_REPEAT_S: float = 60.0

# 同一模块的等待起点与上次warning时刻（进程内，键为缓存路径）。
# 取锁成功或接管后清掉该条目：下一次争用是新的一轮等待。
_LOCK_WAITS: dict[str, list[float]] = {}
_LOCK_WAITS_LOCK: threading.Lock = threading.Lock()


def _forget_lock_wait(cache_path: str) -> None:
    """取到锁（或已接管）后忘掉等待记录，使下一次争用从头计时。"""
    with _LOCK_WAITS_LOCK:
        _LOCK_WAITS.pop(cache_path, None)


def _note_lock_wait(cache_path: str) -> None:
    """取锁失败且未达到接管条件时，按周期性节奏记一条warning。

    内容给出三件事：持有者/锁龄（file_marks.describe_pending_file_lock）、已经等了
    多久、以及按接管规则**最长还要等多久**（或"没有接管上限"）。锁文件已经消失
    （刚被释放）时不记、也不计时——那不是"等待"，调用方下一次取锁即可。
    :param cache_path: 缓存路径（不含后缀）。
    """
    info: Optional[tuple[str, Optional[float]]] = describe_pending_file_lock(cache_path)
    now: float = time.time()
    with _LOCK_WAITS_LOCK:
        if info is None:
            _LOCK_WAITS.pop(cache_path, None)
            return
        state: Optional[list[float]] = _LOCK_WAITS.get(cache_path)
        if state is None:
            _LOCK_WAITS[cache_path] = [now, 0.0]
            return                      # 首次失败：只记等待起点（宽限期见常量说明）
        first: float = state[0]
        last: float = state[1]
        if now - first < LOCK_WAIT_WARN_AFTER_S:
            return
        if last != 0.0 and now - last < LOCK_WAIT_WARN_REPEAT_S:
            return
        state[1] = now
    description, remaining = info
    if remaining is None:
        # describe_pending_file_lock只在"本进程持有"这一种情形下返回None（另一个
        # 线程正在解析同一模块，解析完即释放）。"持有者存活但锁记录里没有取得时刻"
        # 自224轮起改按锁文件的mtime兜底接管，不再落在这一支（见.ai_changes/0.1/224二.11）
        bound: str = "and no takeover bound applies (this process holds it)"
    elif remaining <= 0.0:
        bound = "and it will be taken over on the next attempt"
    else:
        bound = f"and it will be taken over after at most {int(remaining)}s more"
    Logger("CacheIO").warning(
        f"Waiting for the parsing lock of {cache_path}: {description}; "
        f"waited {int(now - first)}s so far, {bound}")


def acquire_file_lock(cache_path: str) -> bool:
    """获取缓存文件的解析锁：对"缓存目录刚被并发进程清空"的建目录竞态容错。

    file_marks.set_file_lock在建锁文件目录时用的os.makedirs(exist_ok=True)在
    Windows上仍可能抛FileExistsError（"刚被另一个进程的--clear-cache删掉、又在
    检查之后被重建"这一瞬间）或FileNotFoundError（目录被删且未重建）：该异常从
    **取锁**这一步以内部错误打断整次编译、丢掉真正的报错正文（实测：6进程并发
    编译同一工作区30次中有1次以`FileExistsError: [WinError 183] ... __viola_cache__`
    中止，见.ai_changes/0.1/211五.16）。此处重建目录后重试一次；仍失败则按"锁被其他
    处理者占用"返回False，调用方会把该模块重新入队（与锁真的被占用时同一处理）。

    注：锁机制本身（以及"锁被永久占用时反复重排"）是原有的，本函数不改变其语义，
    只把建目录这一瞬的异常挡在编译流程之外。

    取锁失败后再试一次"接管陈旧锁"（见.ai_changes/0.1/222二.7）：持锁进程被强杀
    （timeout、任务管理器、Ctrl+C）时锁文件留在磁盘上，原先该模块的每次编译都在
    "锁被占用→重新入队"之间无限重排、编译永不结束。接管逻辑在
    file_marks.break_stale_file_lock，这里只负责记一条warning。
    没能接管（持有者还活着或判活不了、且未到接管时限）时，另按"首次等待一条、
    之后分钟级"的节奏给出周期性warning，说明已等待多久、最长还要等多久
    （见.ai_changes/0.1/223二.8与_note_lock_wait）。
    :param cache_path: 缓存路径（不含后缀）。
    :return: 取得锁返回True；被占用或取不到时返回False。
    """
    for attempt in (0, 1):
        try:
            if set_file_lock(cache_path):
                _forget_lock_wait(cache_path)
                return True
            reason: Optional[str] = break_stale_file_lock(cache_path)
            if reason is None:
                _note_lock_wait(cache_path)
                return False
            _forget_lock_wait(cache_path)
            Logger("CacheIO").warning(
                f"Took over a stale parsing lock of {cache_path}: {reason}")
            continue
        except OSError as e:
            if attempt == 0:
                directory: str = os.path.dirname(cache_path)
                if directory != "":
                    try:
                        os.makedirs(directory, exist_ok=True)
                    except OSError:
                        pass
                time.sleep(0.02)
                continue
            Logger("CacheIO").debug(f"Cannot acquire the parse lock of {cache_path}: {e}")
    return False


def read_text_or_none(path: str, encoding: Optional[str] = None) -> Optional[str]:
    """读取文本缓存文件，文件缺失/不可读/解码失败时返回None（视为缓存未命中）。

    :param path: 文件路径。
    :param encoding: 编码，默认为编译器统一的源码编码。
    :return: 文件内容；读不到时返回None。
    """
    try:
        with open(path, "r", encoding=encoding if encoding is not None else COMPILER_PARAMS["encoding"]) as file:
            return file.read()
    except (OSError, UnicodeError, ValueError):
        # FileNotFoundError/NotADirectoryError/PermissionError（文件在读的一瞬间
        # 被删除或替换）、UnicodeDecodeError（内容不完整或不是文本）都按未命中处理
        return None


def read_lines_or_none(path: str, encoding: Optional[str] = None) -> Optional[list[str]]:
    """按行读取文本缓存文件（语义与open(...).readlines()相同），读不到时返回None。

    与read_text_or_none分开是因为调用方需要保留原有的"按行读"语义
    （readlines只按换行分行，且open的通用换行会把\\r\\n归一为\\n；
    str.splitlines还会在其它Unicode行界上切分，命令流里可能含这类字符）。
    """
    try:
        with open(path, "r", encoding=encoding if encoding is not None else COMPILER_PARAMS["encoding"]) as file:
            return file.readlines()
    except (OSError, UnicodeError, ValueError):
        return None


def read_lines_complete_or_none(path: str, encoding: Optional[str] = None) -> Optional[list[str]]:
    """按行读取"不可能合法为空"的文本缓存，空内容按未命中处理（返回None）。

    命令流（.vlacmd/.vlacmd0）这类缓存只要有内容就至少有一行（每个模块的命令流
    都以自身头部的CPART_IMPORT等命令开头，实测全仓538份命令流最小389字节），
    因此**0字节的命令流一定是写了一半/被截断的残片**——按普通read_lines_or_none
    读回空列表会被当作"该模块没有任何命令"静默接受：模块的类型标签等声明从产物里
    消失，而编译仍报成功（本机实测：注入空内容的.vlacmd0后__main__.c与各.vla.h
    少了_VIOLA_FUNC_T_*等声明，见.ai_changes/0.1/211五.16的验收探针）。
    注意：导入映射（.vlaimports）与符号类型表（.vlasymt）**可以**合法为空；
    前者仍含完整性footer（见ParsingResult.write），不要用本函数读它们。
    """
    lines: Optional[list[str]] = read_lines_or_none(path, encoding)
    if lines is None or len(lines) == 0:
        return None
    return lines


def read_bytes_or_none(path: str) -> Optional[bytes]:
    """读取二进制缓存文件，文件缺失/不可读时返回None（视为缓存未命中）。"""
    try:
        with open(path, "rb") as file:
            return file.read()
    except (OSError, ValueError):
        return None


def note_rebuild_cycle(phase: str, path: str) -> bool:
    """登记一次"该模块该阶段重新入队、等待重建"，返回是否还允许继续重排。

    任务通过"重新入队等待"（TaskResultState.DELAYED）表达"这次还做不了，等
    依赖就绪/等锁"：parse任务等它导入的模块先解析完，parse-expr任务等全局命令
    流就绪。这些等待本身是正常的，但**必须是有限次**：若工作区缓存目录被并发
    进程反复清空（同一工作区上另一次编译的--clear-cache，见.ai_changes/0.1/211
    五.16），"重建→缓存立刻又被删→再重建"会永远不收敛——整次编译既不结束也
    不报错（实测：8个编译进程共享一个工作区、各自--clear-cache，其中7个进程
    在exception.vla/io.vla之间空转12分钟、写满1.4MB日志仍未结束，见开发疑问
    记录211五.16的稳定性探针）。故按(阶段, 缓存路径)计数：超过
    MAX_REBUILD_CYCLES后返回False，调用方应报出真实错误正文并让本次编译
    失败（而不是无限重建或静默中止）。
    该计数在对应阶段成功后清零（见clear_rebuild_cycles）。
    :param phase: 阶段名（如"parse"/"parse-expr"）。
    :param path: 缓存文件路径（不含后缀，与其它计数一致）。
    :return: 还允许继续重排时返回True。
    """
    key: tuple[str, str] = (phase, path)
    with _REBUILD_ATTEMPTS_LOCK:
        count: int = _REBUILD_CYCLES.get(key, 0) + 1
        _REBUILD_CYCLES[key] = count
    return count <= MAX_REBUILD_CYCLES


def clear_rebuild_cycles(phase: str, path: str) -> None:
    """该模块该阶段已成功（已写出缓存/已命中缓存）：清零重排计数。

    不清零的话，一个模块在整次编译里累计的重排次数会跨模块、跨任务继续累加，
    长寿命进程（测试板上一个进程编译多个工程）里迟早会误判为死循环。
    :param phase: 阶段名（与note_rebuild_cycle一致）。
    :param path: 缓存文件路径（与note_rebuild_cycle一致）。
    """
    with _REBUILD_ATTEMPTS_LOCK:
        _REBUILD_CYCLES.pop((phase, path), None)


def note_cache_rebuild_attempt(phase: str, path: str) -> bool:
    """登记一次"读到不可用的缓存、准备重建"的尝试，返回是否还允许重建。

    重建路径（重新词法/重新解析/重新编译）会重新写出该缓存，正常情况下一次
    即可收敛；若某个缓存文件始终读不出来（如写出被拒、磁盘故障），读侧就会
    在"重建→又读到不可用"之间循环，整次编译既不成功也不报错。故按
    (阶段, 缓存路径)计数，超过MAX_CACHE_REBUILD_ATTEMPTS后返回False，调用方
    应报出真正的错误正文（提示删除缓存目录后重试）并让本次编译失败。
    :param phase: 阶段名（如"lex"/"parse"/"parse-expr"/"run-vm"）。
    :param path: 缓存文件路径（含后缀）。
    :return: 还允许重建时返回True。
    """
    key: tuple[str, str] = (phase, path)
    with _REBUILD_ATTEMPTS_LOCK:
        count: int = _REBUILD_ATTEMPTS.get(key, 0) + 1
        _REBUILD_ATTEMPTS[key] = count
    return count <= MAX_CACHE_REBUILD_ATTEMPTS
