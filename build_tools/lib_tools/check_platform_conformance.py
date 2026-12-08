# -*- coding: utf-8 -*-
"""核对「本库的平台口径判断」与「CPython 在该平台上的真实属性表」（见.ai_changes/0.1/216二.8）。

背景（215.txt五.3）：215 轮的平台口径审计发现，本库的 Windows 平台清单里
"CPython 在该平台上没有该接口"的**三条**判断是错的（lchmod/readlink/fchmod），
根因是这些判断当初是按印象写的、没有实测过。本脚本把"按印象写"这条路径自动化：

  在本机枚举 CPython 的真实属性表（`os` 与 `os.path` 中不以 `_` 开头的名字），
  与 `viola_libs/viola/os.vla`、`viola_libs/viola/os/path.vla` 里声明的名字
  **双向**对照，输出差异清单：

    · CPython 有、本库没有  —— 两种可能：一是本库确实漏了该接口（缺陷，
      如 215.txt五.3 记的路径版 `truncate`）；二是 0.1 的覆盖范围本就不含它
      （进程/信号/终端/遍历/环境族等）。
    · 本库有、CPython 没有  —— 本库的"平台判断"：这些名字要么是既定偏离
      （no-op/约定值/抛"not supported on this platform"），要么是命名或形态上
      的刻意差异（getEnv/getenv、Stat/stat_result…）。**这一侧是 215 轮
      三条误判所在的侧**：若某条判断是错的（CPython 其实有），这里就会报 FAIL。

差异的分类（判据一律"以 CPython 的实现为准"，见 os.vla 文件头）：

  ① 已写明的刻意偏离——本文件里的 `DOCUMENTED` 表（逐名字带理由，理由取自
     215.txt五.3 与 os.vla 的注释），这类**只打印、不判失败**；
  ② 可疑（需处理）——不在该表里的差异，逐个打印 FAIL 并以非零码退出
     （这就是"按印象写的平台判断"下次被自动发现的地方）。

解释器版本门槛（215.txt二.8 的答复）：本机的对照物是 CPython 3.14.7
（Windows 的 C:\\Python314；WSL 的 python3 是 3.14.4，有补丁号差）。若当前
解释器不是 3.14.x，属性表可能因版本而异，此时工具**只报告、不判定**（打印
NOTICE 后以 0 退出），避免版本噪声。另外 WSL 与 Windows 的平台期望表不同
（`EXPECTED` 按平台分表）。

用法（仓库根目录）：
    python build_tools/lib_tools/check_platform_conformance.py [--verbose]
退出码：0＝无未写明的差异（或解释器非 3.14.x，只报告），1＝发现可疑差异。

本脚本被 violac/unit_test/src/test_platform_conformance.py 当作一条单元测试用例
跑起来（见 run_test.py），故"按印象写的平台判断"能在单元测试里被拦住。
"""
from __future__ import annotations

import os
import re
import sys
from typing import Iterable, Optional

# 复用异步包装生成器的声明解析器（与 check_runtime_decls.py 同一份）
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen_async_wrappers import collect_decls  # noqa: E402

REPO_ROOT: str = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                              "..", ".."))
LIBS_ROOT: str = os.path.join(REPO_ROOT, "viola_libs")
# 参与核对的声明文件：模块名 -> .vla 路径（模块名与 CPython 的同名模块对应）
DECL_FILES: dict[str, str] = {
    "os": os.path.join(LIBS_ROOT, "viola", "os.vla"),
    "os.path": os.path.join(LIBS_ROOT, "viola", "os", "path.vla"),
}
# 对照用的 CPython 版本（判据：以 CPython 3.14.7 的实现为准）
REFERENCE_VERSION: tuple[int, int] = (3, 14)

# 名字别名：本库的名字 -> CPython 的名字。这两侧是同一个接口的不同拼写，
# 不构成差异（对照前先按此表归一）。
ALIASES: dict[str, dict[str, str]] = {
    "os": {
        "getEnv": "getenv",
        "Stat": "stat_result",
        "StatVFS": "statvfs_result",
    },
    "os.path": {},
}
# CPython 侧要剔除的名字：`dir(os.path)`会把模块自己导入的东西（os/sys/...）
# 一并列出来，`ALLOW_MISSING`是 ntpath 内部的哨兵对象；它们不是"os 的接口"。
CPYTHON_EXCLUDED: frozenset[str] = frozenset({"ALLOW_MISSING"})

# ================= 已写明的刻意偏离（名字 -> 理由） =================
# 理由文本里的编号指.ai_changes/0.1/（215.txt五.3＝215轮的平台口径审计结论）。
_R_SCOPE = "0.1范围外：CPython有该接口，本库0.1未实现（覆盖范围见os.vla文件头）"
_R_ABSENT = ("平台判断正确：CPython在该平台上确实没有该接口（215轮实测），"
             "本库按os.vla的平台清单保留no-op/约定值/抛\"not supported on this platform\"")
_R_POSIX_CONST = ("本库按POSIX取值补充的常量（CPython在该平台上没有这些名字，"
                  "见os.vla的“0.1补充的flags常量”一节）")
_R_SPELLING = "拼写/形态上的刻意差异（见os.vla与path.vla的声明注释）"
_R_PATH_CONST = ("本库0.1只给了os.path.pathsep，未给CPython这一族路径常量"
                 "（sep/altsep/curdir/pardir/extsep/devnull/defpath，CPython在os与os.path"
                 "两侧都有）——下轮候选")
_R_LIB_VALUE = ("CPython在该平台上没有可等价比较的名字，本库保留为既定形态"
                "（见os.vla的类声明与平台清单）")
_R_EXTRA_IMPL = ("CPython在该平台上**没有**该接口（215轮实测），本库按用户裁定"
                 "额外实现/给出明确异常（见os.vla该函数的声明注释与214二.15）")
_R_ENVIRON_HELPER = ("environ类的模块级原生辅助函数：CPython的os.environ是映射对象，"
                     "本库没有映射类型，故用静态方法类environ+这些自由函数实现"
                     "（见os.vla的environ声明处）；它们不是CPython的模块级接口")
_R_WALK_INTERNAL = ("scandir/walk的内部实现细节：scandirNative是原生辅助入口，"
                    "scandirEntries/walkSplit负责条目装配，WalkPending/walkPushChildren/"
                    "walkIterate实现显式DFS栈，walkCollect/walkFinish/walkJoinChunks分块"
                    "收集结果；WalkResult是walk每层的结果类。CPython的对位实现是C内部"
                    "函数/生成器，没有公开名字（见os.vla，自第269、273轮起）")

# 平台键：win32（Windows）/ posix（Linux 等 POSIX）
_WIN: str = "win32"
_POSIX: str = "posix"


def _names(text: str) -> list[str]:
    """把空白分隔的名字清单切成列表（便于在源码里按族分组书写）。

    行内 `#` 起为注释（可用来按 CPython 的族分组、或标注"表项已过期"）。
    """
    result: list[str] = []
    for line in text.splitlines():
        body: str = line.split("#", 1)[0]
        result.extend(body.split())
    return result


# --- 0.1 范围外（CPython 有、本库没有）：按 CPython 的族分组，便于阅读 ---
_SCOPE_OS_WIN: list[str] = _names("""
    GenericAlias Mapping MutableMapping PathLike
    EX_OK F_OK R_OK W_OK X_OK TMP_MAX
    O_NOINHERIT O_RANDOM O_SEQUENTIAL O_SHORT_LIVED O_TEMPORARY O_TEXT
    P_DETACH P_NOWAIT P_NOWAITO P_OVERLAY P_WAIT
    SEEK_CUR SEEK_END SEEK_SET
    abort add_dll_directory device_encoding error
    execl execle execlp execlpe execv execve execvp execvpe
    fsdecode fsencode fspath fsync get_blocking get_exec_path
    get_handle_inheritable get_inheritable get_terminal_size getlogin
    getppid kill linesep listdrives listmounts listvolumes name
    process_cpu_count putenv readinto reload_environ
    set_blocking set_handle_inheritable set_inheritable
    spawnl spawnle spawnv spawnve startfile strerror
    supports_bytes_environ supports_dir_fd supports_effective_ids
    supports_fd supports_follow_symlinks terminal_size
    times times_result umask uname_result unsetenv urandom
    waitpid waitstatus_to_exitcode
    # 注：`truncate`（路径版）自216轮起已实现（原来登记在本表里），故已从
    #     本表移除——留在表里会被判为"表项已过期"（工具会打印提示，不判失败）。
    #     `getpid`/`cpu_count`/`environ` 自第268轮起已实现（getpid/cpu_count为
    #     模块级函数，environ为静态方法类；见os.vla），故同样已从本表移除。
    #     `scandir`/`walk`/`DirEntry` 自第269轮起已实现（DirEntry为普通Viola
    #     类，walk返回WalkResult数组；见os.vla），同样已从本表移除。
""")
_SCOPE_OS_POSIX: list[str] = _names("""
    CLD_CONTINUED CLD_DUMPED CLD_EXITED CLD_KILLED CLD_STOPPED CLD_TRAPPED
    CLONE_FILES CLONE_FS CLONE_NEWCGROUP CLONE_NEWIPC CLONE_NEWNET CLONE_NEWNS
    CLONE_NEWPID CLONE_NEWTIME CLONE_NEWUSER CLONE_NEWUTS CLONE_SIGHAND
    CLONE_SYSVSEM CLONE_THREAD CLONE_VM
    EFD_CLOEXEC EFD_NONBLOCK EFD_SEMAPHORE
    EX_CANTCREAT EX_CONFIG EX_DATAERR EX_IOERR EX_NOHOST EX_NOINPUT EX_NOPERM
    EX_NOUSER EX_OK EX_OSERR EX_OSFILE EX_PROTOCOL EX_SOFTWARE EX_TEMPFAIL
    EX_UNAVAILABLE EX_USAGE
    F_LOCK F_OK F_TEST F_TLOCK F_ULOCK
    GRND_NONBLOCK GRND_RANDOM GenericAlias
    MFD_ALLOW_SEALING MFD_CLOEXEC MFD_HUGETLB MFD_HUGE_16GB MFD_HUGE_16MB
    MFD_HUGE_1GB MFD_HUGE_1MB MFD_HUGE_256MB MFD_HUGE_2GB MFD_HUGE_2MB
    MFD_HUGE_32MB MFD_HUGE_512KB MFD_HUGE_512MB MFD_HUGE_64KB MFD_HUGE_8MB
    MFD_HUGE_MASK MFD_HUGE_SHIFT Mapping MutableMapping NGROUPS_MAX
    O_FSYNC O_LARGEFILE O_TMPFILE PIDFD_NONBLOCK
    POSIX_FADV_DONTNEED POSIX_FADV_NOREUSE POSIX_FADV_NORMAL POSIX_FADV_RANDOM
    POSIX_FADV_SEQUENTIAL POSIX_FADV_WILLNEED
    POSIX_SPAWN_CLOSE POSIX_SPAWN_CLOSEFROM POSIX_SPAWN_DUP2 POSIX_SPAWN_OPEN
    PRIO_PGRP PRIO_PROCESS PRIO_USER P_ALL P_NOWAIT P_NOWAITO P_PGID P_PID
    P_PIDFD P_WAIT PathLike
    RTLD_DEEPBIND RTLD_GLOBAL RTLD_LAZY RTLD_LOCAL RTLD_NODELETE RTLD_NOLOAD
    RTLD_NOW RWF_APPEND RWF_DSYNC RWF_HIPRI RWF_NOWAIT RWF_SYNC R_OK
    SCHED_BATCH SCHED_DEADLINE SCHED_FIFO SCHED_IDLE SCHED_NORMAL SCHED_OTHER
    SCHED_RESET_ON_FORK SCHED_RR SEEK_CUR SEEK_DATA SEEK_END SEEK_HOLE SEEK_SET
    SPLICE_F_MORE SPLICE_F_MOVE SPLICE_F_NONBLOCK
    ST_APPEND ST_MANDLOCK ST_NOATIME ST_NODEV ST_NODIRATIME ST_NOEXEC ST_NOSUID
    ST_RDONLY ST_RELATIME ST_SYNCHRONOUS ST_WRITE
    TFD_CLOEXEC TFD_NONBLOCK TFD_TIMER_ABSTIME TFD_TIMER_CANCEL_ON_SET TMP_MAX
    WCONTINUED WCOREDUMP WEXITED WEXITSTATUS WIFCONTINUED WIFEXITED WIFSIGNALED
    WIFSTOPPED WNOHANG WNOWAIT WSTOPPED WSTOPSIG WTERMSIG WUNTRACED W_OK
    XATTR_CREATE XATTR_REPLACE XATTR_SIZE_MAX X_OK
    abort altsep confstr confstr_names copy_file_range ctermid
    device_encoding environb error eventfd eventfd_read eventfd_write
    execl execle execlp execlpe execv execve execvp execvpe fork forkpty
    fsdecode fsencode fspath fstatvfs fsync fwalk get_blocking get_exec_path
    get_inheritable get_terminal_size getegid getenv getenvb geteuid
    getgrouplist getgroups getloadavg getlogin getpgid getpgrp getppid
    getpriority getrandom getresgid getresuid getsid getxattr grantpt initgroups
    kill killpg linesep listxattr lockf login_tty memfd_create name nice
    pathconf_names pidfd_open pipe2 posix_fadvise posix_fallocate posix_openpt
    posix_spawn posix_spawnp pread preadv process_cpu_count ptsname putenv
    pwrite pwritev readinto readv register_at_fork reload_environ removexattr
    sched_get_priority_max sched_get_priority_min sched_getaffinity
    sched_getparam sched_getscheduler sched_param sched_rr_get_interval
    sched_setaffinity sched_setparam sched_setscheduler sched_yield sendfile
    set_blocking set_inheritable setegid seteuid setgid setgroups setns setpgid
    setpgrp setpriority setregid setresgid setresuid setreuid setsid setuid
    setxattr spawnl spawnle spawnlp spawnlpe spawnv spawnve spawnvp spawnvpe
    splice stat_result statvfs_result strerror supports_bytes_environ
    supports_dir_fd supports_effective_ids supports_fd supports_follow_symlinks
    sync sysconf sysconf_names terminal_size timerfd_create
    timerfd_gettime timerfd_gettime_ns timerfd_settime timerfd_settime_ns times
    times_result umask uname uname_result unlockpt unsetenv unshare
    urandom wait wait3 wait4 waitid waitid_result waitpid waitstatus_to_exitcode
    writev
    # 注：`getpid`/`cpu_count`/`environ` 自第268轮起已实现（见Windows表的说明）；
    #     `scandir`/`walk`/`DirEntry` 自第269轮起已实现（同上）。
""")
# os.path 侧的范围外名字（两平台基本一致，逐平台列出以便"过期表项"检查）
# 注：sep/altsep/curdir/pardir/extsep/devnull/defpath 不在这里——它们是
#     "路径常量族"，单独归入 _R_PATH_CONST（见下）。
_SCOPE_PATH_WIN: list[str] = _names("""
    isdevdrive isreserved lexists
    samestat splitroot supports_unicode_filenames
    # 注：`normcase`/`expanduser`/`expandvars` 自241轮起已实现（见.ai_changes/0.1/
    #     240.txt二.4的答复"应当补充实现"）；`splitdrive` 自267轮起已实现
    #     （见266.txt二.9的答复"可以"），故都已从本表移除——留在表里会被判为
    #     "表项已过期"（工具会打印提示，不判失败）。`relpath` 自第268轮起已实现
    #     （见path.vla的声明处）。
""")
_SCOPE_PATH_POSIX: list[str] = _names("""
    isdevdrive lexists samestat
    splitroot supports_unicode_filenames
    # 注：`normcase`/`expanduser`/`expandvars` 自241轮起已实现；`splitdrive`
    #     自267轮起已实现（同上）；`relpath` 自第268轮起已实现。
""")
# CPython 在 os 与 os.path 两侧都有的路径常量族；本库 0.1 只给了 os.path.pathsep
_PATH_CONSTS: list[str] = _names("""
    sep pathsep altsep curdir pardir extsep devnull defpath
""")

# --- 本库有、CPython 没有：按上面四条理由分组 ---
_ABSENT_WIN: list[str] = _names("""
    chflags chown chroot fchown lchflags lchown mkfifo mknod
    openpty pathconf fpathconf tcgetpgrp tcsetpgrp ttyname
    getgid getuid major makedev minor statvfs stat_float_times
    sleep time exit
""")
# 本库在 Windows 上"额外实现"的两个：CPython 没有，本库给了真实实现/明确异常
_EXTRA_IMPL_WIN: list[str] = _names("""
    fchdir fdatasync
    # 226二.15：递归删除目录树。CPython的对位是shutil.rmtree（不在os里），
    # 本库没有shutil模块，故按用户答复放在os里；两平台都有。
    rmtree
""")
_ABSENT_POSIX: list[str] = _names("""
    lchmod chflags lchflags stat_float_times sleep time exit
    # 注：sleep/time/exit 在**两个平台**上CPython的os都没有（实测3.14.7与3.14.4
    #     的hasattr均为False），本库给了（0.1的补充接口）；Windows侧同样列在
    #     _ABSENT_WIN里——本表按平台分别登记，故两处都要写。
""")
# rmtree对应CPython的shutil.rmtree，而非os.rmtree；本库按用户裁定放在os中，
# 两平台均为真实实现，故归入“额外实现”而非平台缺失/no-op。
_EXTRA_IMPL_POSIX: list[str] = _names("""
    rmtree
""")
# 本库有、CPython 没有：environ 类的方法体调用的模块级原生辅助函数
# （CPython 的 os.environ 是映射对象，本库用静态方法类实现，见 os.vla）
_ENVIRON_HELPERS: list[str] = _names("""
    environGet environHas environSet environUnset environKeys
""")
# 本库有、CPython 没有：scandir/walk的内部实现细节（见os.vla）。
# scandirNative是原生辅助入口（一次系统调用取齐名字/路径/类型位）；
# scandirEntries/walkSplit负责条目处理；WalkPending/walkPushChildren/walkIterate以
# 显式栈实现迭代DFS；walkCollect/walkFinish/walkJoinChunks分块收集遍历结果；
# WalkResult是walk每层的结果类。CPython的对位实现是C内部函数/生成器，没有公开名字。
_WALK_INTERNAL: list[str] = _names("""
    scandirNative scandirEntries walkSplit WalkPending walkPushChildren walkIterate
    walkCollect walkFinish walkJoinChunks WalkResult
""")
_POSIX_CONST_WIN: list[str] = _names("""
    O_ACCMODE O_ASYNC O_CLOEXEC O_DIRECT O_DIRECTORY O_DSYNC O_NDELAY
    O_NOATIME O_NOCTTY O_NOFOLLOW O_NONBLOCK O_PATH O_RSYNC O_SYNC
    STDERR_FILENO STDIN_FILENO STDOUT_FILENO
""")
_POSIX_CONST_POSIX: list[str] = _names("""
    O_BINARY STDERR_FILENO STDIN_FILENO STDOUT_FILENO
""")


def _documented() -> dict[str, dict[str, dict[str, str]]]:
    """构造"已写明的刻意偏离"表：平台 -> 模块 -> 名字 -> 理由。

    CPython 侧的名字逐模块统计，故本表也逐模块登记：某个名字在 `os` 里是
    刻意偏离，不代表在 `os.path` 里也是（os.path 只有 18-19 个差异）。
    """
    tables: dict[str, dict[str, dict[str, str]]] = {
        _WIN: {"os": {}, "os.path": {}},
        _POSIX: {"os": {}, "os.path": {}},
    }

    def fill(platform: str, module: str, names: list[str], reason: str) -> None:
        for name in names:
            tables[platform][module][name] = reason

    fill(_WIN, "os", _SCOPE_OS_WIN, _R_SCOPE)
    fill(_WIN, "os.path", _SCOPE_PATH_WIN, _R_SCOPE)
    fill(_POSIX, "os", _SCOPE_OS_POSIX, _R_SCOPE)
    fill(_POSIX, "os.path", _SCOPE_PATH_POSIX, _R_SCOPE)
    fill(_WIN, "os", _ABSENT_WIN, _R_ABSENT)
    fill(_WIN, "os", _EXTRA_IMPL_WIN, _R_EXTRA_IMPL)
    fill(_POSIX, "os", _ABSENT_POSIX, _R_ABSENT)
    fill(_POSIX, "os", _EXTRA_IMPL_POSIX, _R_EXTRA_IMPL)
    # environ 的模块级原生辅助函数：两平台都有、CPython 都没有（见上）
    fill(_WIN, "os", _ENVIRON_HELPERS, _R_ENVIRON_HELPER)
    fill(_POSIX, "os", _ENVIRON_HELPERS, _R_ENVIRON_HELPER)
    # scandir/walk 的内部辅助函数与结果类：两平台都有、CPython 都没有（见上）
    fill(_WIN, "os", _WALK_INTERNAL, _R_WALK_INTERNAL)
    fill(_POSIX, "os", _WALK_INTERNAL, _R_WALK_INTERNAL)
    fill(_WIN, "os", _POSIX_CONST_WIN, _R_POSIX_CONST)
    fill(_POSIX, "os", _POSIX_CONST_POSIX, _R_POSIX_CONST)
    # 路径常量族：CPython 在 os 与 os.path 两侧都有，本库只给了 os.path.pathsep
    for platform in (_WIN, _POSIX):
        for module in ("os", "os.path"):
            fill(platform, module, _PATH_CONSTS, _R_PATH_CONST)
    # 命名/形态上的刻意差异只在 `os` 侧存在（getEnv是对os.getenv的拼写、
    # Stat/StatVFS是本库给os.stat_result/statvfs_result的wrapper类）；
    # os.path 侧没有这几个名字，登记进去会变成"过期表项"噪声
    for platform in (_WIN, _POSIX):
        for name in ("getEnv", "getenv"):
            tables[platform]["os"][name] = _R_SPELLING
        for name in ("Stat", "StatVFS", "stat_result", "statvfs_result"):
            tables[platform]["os"][name] = _R_LIB_VALUE
    return tables


DOCUMENTED: dict[str, dict[str, dict[str, str]]] = _documented()
# "module.名字"：表里登记过、但当前**不在**差异清单里的项（改名/新增实现之后
# 会出现的"过期表项"，打印提示即可，不判失败）
STALE_ALLOWED: frozenset[str] = frozenset({
    # 本库已有、CPython 也有 → 不是差异（表里留着是为记录"这一族只剩它"）
    "os.path.pathsep", "os.path.Stat", "os.path.StatVFS",
    # 别名：归一之后就不是差异了
    "os.getenv", "os.getEnv", "os.stat_result", "os.statvfs_result",
    "os.Stat", "os.StatVFS",
})

# ================= 本库声明的名字 =================
# 常量声明行：`uint32 O_APPEND;` / `string pathsep;`（顶层，不在类体内）
_CONST_PATTERN = re.compile(
    r"^(?:public\s+)?(?:uint8|uint16|uint32|uint64|int8|int16|int32|int64|"
    r"string|bool|byte|float32|float64|double)\s+([A-Za-z_][A-Za-z0-9_]*)\s*;$")
# 模块级类声明：wrapper类与普通类都算（普通类如os.vla的environ——CPython的
# os.environ是映射对象，本库用静态方法类实现；类体的方法不算模块级名字）
_CLASS_START = re.compile(
    r"^(?:wrapper\s+)?class\s+([A-Za-z_][A-Za-z0-9_]*)\s*\{$")
# 带函数体的模块级函数声明（sq/fn）：collect_decls只覆盖分号结尾的原生声明，
# 而scandir/walk与其递归工具函数自第269轮起在os.vla里以Viola源码实现（带函数体，
# 见.ai_changes/0.1/269）——它们也是"本库声明的名字"，否则scandir/walk会被误报为
# "CPython有/本库没有"。名字重复（原生声明也匹配）不影响结果（set去重）。
_FUNC_WITH_BODY = re.compile(
    r"^(?:public\s+)?(?:sq|fn)\s+([A-Za-z_][A-Za-z0-9_]*)\s*(?:::|\()")


def library_names(decl_path: str) -> list[str]:
    """取一个声明文件里声明的全部名字（模块级函数、常量、类）。

    类（wrapper类与普通类）的名字算模块级名字（如os.vla的environ与CPython的
    os.environ对位）；类体内的字段与方法**都不**算（它们是类的成员，不是模块级
    名字——CPython侧的`stat_result.st_mode`同理）。方法由gen_async_wrappers.
    collect_decls一并返回（它同时服务于check_runtime_decls：wrapper类体内的
    原生方法也要有C实现），故此处按FuncDecl.is_method排除（见.ai_changes/0.1/218二.4）。
    """
    names: set[str] = set()
    for decl in collect_decls([decl_path], LIBS_ROOT):
        if decl.is_method:
            continue
        names.add(decl.name)
    depth: int = 0
    with open(decl_path, encoding="utf-8") as f:
        for line in f:
            text: str = line.strip()
            if text.startswith("//"):
                continue
            if depth == 0:
                match = _CLASS_START.match(text)
                if match is not None:
                    names.add(match.group(1))
                    depth = 1
                    continue
                match = _CONST_PATTERN.match(text)
                if match is not None:
                    names.add(match.group(1))
                match = _FUNC_WITH_BODY.match(text)
                if match is not None:
                    names.add(match.group(1))
            depth += text.count("{") - text.count("}")
            if depth < 0:
                depth = 0
    return sorted(names)


def cpython_names(module_name: str) -> list[str]:
    """枚举 CPython 的属性表（不以"_"开头的名字）。"""
    import os.path as osp
    module = {"os": os, "os.path": osp}[module_name]
    result: list[str] = []
    for name in dir(module):
        if name.startswith("_") or name in CPYTHON_EXCLUDED:
            continue
        value = getattr(module, name)
        if isinstance(value, type(os)):  # 模块（os.path会把自己导入的模块列出来）
            continue
        result.append(name)
    return sorted(result)


def platform_key() -> str:
    return _WIN if os.name == "nt" else _POSIX


def normalize(names: Iterable[str], module_name: str) -> set[str]:
    """按别名表归一（本库的名字换成 CPython 的名字）。"""
    aliases: dict[str, str] = ALIASES.get(module_name, {})
    return {aliases.get(n, n) for n in names}


def collect_diff(module_name: str) -> tuple[list[str], list[str]]:
    """返回 (CPython有本库没有, 本库有CPython没有)，两边都已按别名归一。"""
    cpython: set[str] = set(cpython_names(module_name))
    library: set[str] = normalize(library_names(DECL_FILES[module_name]), module_name)
    return sorted(cpython - library), sorted(library - cpython)


def main(argv: Optional[list[str]] = None) -> int:
    args: list[str] = list(sys.argv[1:] if argv is None else argv)
    verbose: bool = "--verbose" in args
    version: tuple[int, int] = (sys.version_info[0], sys.version_info[1])
    version_ok: bool = version == REFERENCE_VERSION
    platform: str = platform_key()
    documented_tables: dict[str, dict[str, str]] = DOCUMENTED[platform]

    print(f"平台口径核对（基准：CPython {REFERENCE_VERSION[0]}.{REFERENCE_VERSION[1]}.x 的实现）")
    print(f"  解释器：{sys.version.split()[0]}（{sys.executable}）")
    print(f"  平台：{platform}（os.name={os.name}）")
    if not version_ok:
        print(f"  NOTICE：解释器不是 {REFERENCE_VERSION[0]}.{REFERENCE_VERSION[1]}.x，"
              f"属性表可能与基准不同 —— 本次**只报告、不判定**。")
    print()

    suspicious: list[tuple[str, str, str]] = []
    stale: list[str] = []
    for module_name in DECL_FILES:
        documented: dict[str, str] = documented_tables[module_name]
        library: list[str] = library_names(DECL_FILES[module_name])
        only_cpython, only_library = collect_diff(module_name)
        print(f"=== {module_name}：本库声明 {len(library)} 个名字，"
              f"CPython {len(cpython_names(module_name))} 个；"
              f"CPython有本库没有 {len(only_cpython)}，本库有CPython没有 {len(only_library)}")
        # 按理由分组打印（已写明的刻意偏离）
        grouped: dict[str, list[str]] = {}
        for direction, names in (("CPython有/本库没有", only_cpython),
                                 ("本库有/CPython没有", only_library)):
            for name in names:
                reason: Optional[str] = documented.get(name)
                if reason is None:
                    suspicious.append((module_name, direction, name))
                    continue
                grouped.setdefault(f"{reason}", []).append(f"{name}")
        for reason, names in sorted(grouped.items()):
            print(f"  · 已写明（{len(names)}）：{reason}")
            if verbose or len(names) <= 12:
                print(f"      {' '.join(names)}")
            else:
                print(f"      {' '.join(names[:12])} …")
        # 表里登记过、当前已不在差异里的项
        present: set[str] = set(only_cpython) | set(only_library)
        for name in sorted(n for n in documented if n not in present):
            if f"{module_name}.{name}" not in STALE_ALLOWED:
                stale.append(f"{module_name}.{name}")
        print()

    if stale:
        print(f"提示：{len(stale)} 个表项已不在差异清单里（改名/新增实现后未清理，不判失败）：")
        print("      " + " ".join(stale))
        print()

    if suspicious:
        print(f"FAIL：{len(suspicious)} 处差异不在'已写明的刻意偏离'表里，需逐条处理：")
        for module_name, direction, name in suspicious:
            print(f"      {module_name}.{name}  [{direction}]")
        if not version_ok:
            print("（解释器版本非基准版本：按 215.txt二.8 的答复只报告、不判定）")
            return 0
        return 1
    print("PASS：没有未写明的差异。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
