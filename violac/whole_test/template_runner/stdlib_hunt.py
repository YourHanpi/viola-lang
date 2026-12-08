"""stdlib_hunt 模板生成器：标准库矩阵的期望值（见.ai_changes/0.1/209）。

用法：
    python stdlib_hunt.py <project_id> [<project_id> ...]

**project_id请用 0..10 的小整数**（见.ai_changes/0.1/225）：模板里有一处
`math.factorial(10 + int(pid))`，id ≥ 11 会让阶乘超出uint64（用例自身变成
"溢出抛异常"的无效形状），三位数以上的id还会撞CPython的int→str 4300位上限、
生成阶段直接失败。跑板（generate_test.py）用的是 0..7，故不受影响。

生成：template_projects/stdlib_hunt_<project_id>/stdlib_hunt.vla

期望值来源（三重把关）：
  (1) 本机 CPython 现算：math / os.path（PATH_MOD） / stat 模块 / os.access / os.stat；
  (2) 少数只能由运行库约定的量（Windows 的 filemode 字符串、整数溢出的异常文本、
      其它异常文本、expand 的累积语义）由本文件按手册/实现说明**独立重算**一次
      （见 windows_filemode / wrap_i64 / expand_simulate 的注释）；
  (3) self_check 在替换完毕的文本上核对：没有残留占位符、提供的占位符都被
      用到——"模板改了断言而期望值没跟着改"这类静默错配不会溜过去。

平台（见.ai_changes/0.1/46二.6的答复"按平台切换期望"）：
  期望值按**宿主平台**的 os.path 语义生成——Windows 用 ntpath、POSIX 用
  posixpath（`PATH_MOD`）；文件系统路径的分隔符同理取 os.sep（模板里的
  ${SEP_LIT}/${SEP_RAW}）。模板的输入（同一批断言、同一批随机数据）不随平台
  变化，变的只是期望值与分隔符，因此 Windows 上生成的结果与按平台切换前
  逐字节相同（PATH_MOD 在 Windows 上就是 ntpath）。少数**语义本身**分平台的
  地方在模板里按 hunt_isWindows() 分两支（os.system 的返回值、rename 覆盖、
  环境变量大小写、access 的uid规则、打开目录、getsize目录、listdir("C:")）。
  生成器与跑板必须在同一个平台上跑：生成在 Windows、编译运行在 WSL 会让
  Windows 期望值被POSIX运行判为FAIL（模板文件头有说明）。

变体（project_id）只影响随机数据（random.seed(project_id+"209")）与
"变体专属"一节的随机点，断言集合不随变体变化；8 个变体都应 PASS。

两平台**合法地不同**的期望值清单（模板按 hunt_isWindows() 分两支，即模板差异
11-18；改这些断言前先核对该清单）：
  - os.path 纯字符串/查询族（normpath/join/split/splitext/dirname/basename/abspath/
    commonpath/commonprefix/isabs/ismount/…）：Windows 按 ntpath、POSIX 按 posixpath；
    分隔符按 os.sep。盘符/UNC/设备命名空间形态（盘符"C:"、盘符加根反斜杠、
    双反斜杠开头的主机共享路径、问号前缀的设备路径等）在 POSIX 上只是普通
    名字（一律 false/空串）；
    J 节的 listdir("C:") 在 POSIX 侧换成 listdir("g_err/..")（盘符相对路径无对应物）。
  - os.system 返回值：Windows 是退出码（"cmd /c exit 3"→3、未知命令→1）；
    POSIX 是原始 wait 状态（"exit 3"→768、"exit 0"→0、未知命令→32512）。
  - rename 目标已存在：Windows 抛异常且不覆盖；POSIX 覆盖（同 CPython）。
  - access(只读文件, W_OK)：Windows false；POSIX 为 getuid()==0（root 绕过权限位）。
  - open(目录)：Windows 一律抛；POSIX O_RDONLY 成功、O_WRONLY 抛 EISDIR。
  - getsize(目录)：Windows 0；POSIX 与 stat 的 st_size 一致（文件系统相关）。
  - getEnv 变量名大小写：Windows 不敏感；POSIX 敏感。
  - remove(目录) 原因文本：Windows "Permission denied"；POSIX "Is a directory"。
  - st_mode/chmod 数值：Windows 固定（文件 33206、只读 33060、目录 16895）；
    POSIX 随文件系统与 umask 变（ext4 0o644/0o444/0o755；WSL 的 drvfs 新建一律
    0o777、chmod 只保留"写位有无"），故 POSIX 侧只断言语义位（写位/执行位、
    filemode 中有无 "w"）。
  - ismount("/") 两平台都为真（各自的根）；getuid/getgid Windows 恒 0，
    POSIX 取生成器运行账户的真实值（与platform marker一同校验，避免跨UID复用）。


与 CPython 的有意差异（模板文件头有完整清单，这里只记生成侧的处理）：
  - viola.os 的失败上报分两族（见模板的差异 1）：remove/rmdir/rename/mkdir/makedirs/
    utime/chmod/stat 与 write 抛可捕获异常（文本含路径与 strerror 原因）；自213二.5
    起 open/close/dup/fstat/ftruncate/statvfs/listdir/unlink/removedirs/getcwd 也抛，
    os.path 的取值族（getsize/getmtime/getatime/getctime/samefile）连"目标不存在"
    也抛（realpath 的 strict=False 回退保留）；仍给哨兵值的只剩未列入清单的
    read/lseek/dup2/isatty/ttyname/fpathconf/access；
  - math 的定义域外输入按 C 的 math.h 返回（-inf/nan），round 是 C 的 round；
  - factorial/perm/comb/lcm/gcd 的真值超出返回类型时**抛可捕获异常**（自.ai_changes/0.1/
    218二.5起；219.txt 二.10 起类型是具体的 viola.lang.exception.OverflowError，此前是
    Exception 基类；更早则按位宽回绕）。期望值因此是**异常文本**（MI_*_MSG占位符，
    见C节与B2节；文本不随类型变化），
    放得下的规模仍按 CPython 的精确值断言；CPython 在这些输入上返回任意精度整数；
  - gcd/lcm 返回 int64、factorial/perm/comb 返回 uint64：非负的 int64 结果按
    wrap_i64 渲染（这些规模都不溢出，渲染结果即真值）；
  - fmin/fmax 忽略 NaN（C 的 fmin/fmax 语义；CPython 无 math.fmin，min/max 会返回 NaN）；
  - Windows 的权限位口径：st_mode 直接来自 CRT（文件 0o100666、目录 0o40777、只读文件
    0o100444 等），
    filemode 字符串按"组/其他位与用户位同值"的约定（手册 stat 一节）由
    windows_filemode 独立算出，不复用 CPython 的 stat.filemode（后者按 POSIX 的
    0o040/0o020/0o001 解释这些位，给出 -rw------- / drw------- 这样的字符串）。
"""

import errno
import math
import ntpath
import os
import posixpath
import random
import re
import stat
import sys

U64 = 1 << 64

# os.path 语义按宿主平台切换（见.ai_changes/0.1/46二.6"按平台切换期望"）：
# Windows 用 ntpath（与按平台切换前逐字节相同），POSIX 用 posixpath。
# 模板里用 ${SEP_LIT}/${SEP_RAW} 掺进路径字面量，这里的期望值必须与跑板
# 所在平台一致（生成在 Windows、跑在 WSL = 期望错配，见文件头说明）。
IS_POSIX = os.name == "posix"
PATH_MOD = posixpath if IS_POSIX else ntpath

_SECTION_MARKER = re.compile(r"^\s*// =+ .* =+\s*$")


def split_main_sections(content: str) -> str:
    """把 main 的函数体按分节注释拆成多个小函数（见.ai_changes/0.1/209）。

    456 条断言全写在一个 main 里时，生成的 C 里 main 是上万行的**单个巨型函数**，
    zig cc（LLVM）在 -O2 下优化它的耗时是超线性的：实测单变体 >30 分钟（超过跑板
    的 C 编译超时 1800 秒、逐变体都跑不完），而同样内容的工程拆成"每节一个函数"
    后每个函数都小得多、-O2 编译回到分钟级。断言、顺序与期望值都不变，只是把
    "一节"装进一个函数、由 main 依次调用。

    只在能找到 `sq main() -> () {` 时改写；找不到就原样返回。
    """
    lines: list[str] = content.split("\n")
    start: int = -1
    for index, line in enumerate(lines):
        if line.startswith("sq main() -> () {"):
            start = index
            break
    if start < 0:
        return content
    end: int = -1
    for index in range(len(lines) - 1, start, -1):
        if lines[index].rstrip() == "}":
            end = index
            break
    if end < 0:
        return content
    body: list[str] = lines[start + 1:end]
    # 按分节注释切块：注释行作为下一块的首行
    chunks: list[list[str]] = []
    current: list[str] = []
    for line in body:
        if _SECTION_MARKER.match(line) and current:
            chunks.append(current)
            current = [line]
        else:
            current.append(line)
    chunks.append(current)
    functions: list[str] = []
    calls: list[str] = []
    for index, chunk in enumerate(chunks):
        while chunk and chunk[-1].strip() == "":
            chunk.pop()
        if not any(line.strip() for line in chunk):
            continue
        name: str = "huntSection%d" % index
        functions.append("sq %s() -> () {\n%s\n}" % (name, "\n".join(chunk)))
        calls.append("    %s();" % name)
    head: str = "\n".join(lines[:start])
    tail: str = "\n".join(lines[end + 1:])
    pieces: list[str] = [head, "\n\n".join(functions), "sq main() -> () {", "\n".join(calls), "}"]
    if tail.strip() != "":
        pieces.append(tail)
    return "\n".join(pieces)


def vl(value: str) -> str:
    """渲染成 Viola 字符串字面量。"""
    out = (value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
           .replace("\r", "\\r").replace("\t", "\\t").replace("\0", "\\0"))
    return '"%s"' % out


# 文件系统路径分隔符的两种渲染（放在 vl 之后：Windows 上渲染出来与旧版逐字节
# 相同）。SEP_LIT 用于 `a + SEP_LIT + b` 式拼接；SEP_RAW 嵌进已有字面量内部。
SEP_LIT = vl(os.sep)
SEP_RAW = "\\\\" if not IS_POSIX else "/"


def vd(value: float) -> str:
    """渲染成 Viola 浮点字面量（用 repr 保证往返一致；nan/inf 用常量代替）。"""
    if math.isnan(value):
        return "viola.math.nan"
    if math.isinf(value):
        return "viola.math.inf" if value > 0 else "(-viola.math.inf)"
    return repr(value)


def dump_int(values) -> str:
    """与模板里的 dumpInt 同形：[1,2,3]。"""
    return "[" + ",".join(str(v) for v in values) + "]"


def wrap_i64(value: int) -> int:
    """按 2^64 回绕后再按 int64 解释（gcd/lcm 的返回类型是 int64）。

    返回的是"打印出来会长什么样"的那个数：3*2^62 的位型正确，但被 int64 解释成
    -2^62，所以模板里断言的是 "-4611686018427387904"。取余后落在 [-2^63, 2^63)。
    """
    return ((value % U64) + (1 << 63)) % U64 - (1 << 63)


def windows_filemode(mode: int) -> str:
    """按手册的 stat 约定（Windows 上组/其他位与用户位同值）独立算 filemode。

    与 stat.c 的 viola$stat$filemode 同一套规则：类型字符 + 9 位（含 s/S/t/T 特判），
    但这里的 S_IRGRP/S_IROTH 等与 S_IRUSR 同值（0o400/0o200/0o100），
    即目录也会有 rw-rw-rw- 这样的串（不含 x 位，因为 CRT 的 st_mode 里没有）。
    """
    type_char = {0o040000: "d", 0o020000: "c", 0o060000: "b", 0o100000: "-",
                 0o010000: "p", 0o120000: "l", 0o140000: "s"}.get(mode & 0o170000, "?")
    r, w, x = 0o400, 0o200, 0o100
    suid, sgid, svtx = 0o4000, 0o2000, 0o1000
    out = [type_char]
    out.append("r" if mode & r else "-")
    out.append("w" if mode & w else "-")
    out.append(("s" if mode & x else "S") if mode & suid else ("x" if mode & x else "-"))
    out.append("r" if mode & r else "-")
    out.append("w" if mode & w else "-")
    out.append(("s" if mode & x else "S") if mode & sgid else ("x" if mode & x else "-"))
    out.append("r" if mode & r else "-")
    out.append("w" if mode & w else "-")
    out.append(("t" if mode & x else "T") if mode & svtx else ("x" if mode & x else "-"))
    return "".join(out)


def filemode_of(mode: int) -> str:
    """按宿主平台算 filemode：POSIX 上就是 CPython 的 stat.filemode（运行库
    viola$stat$filemode 的 POSIX 分支与它同一套 POSIX 位语义），Windows 上按
    手册约定独立算（见 windows_filemode）。"""
    return stat.filemode(mode) if IS_POSIX else windows_filemode(mode)


def byte_view(value: str) -> str:
    """按手册 1402 行的字节口径：write 每个码元取低 8 位写 1 字节，
    read 每个字节映射为 1 个码元。故读回值 = 各码元低 8 位对应的码元。"""
    return "".join(chr(ord(ch) & 0xFF) for ch in value)


def mode_reference() -> tuple:
    """用 CPython 现造文件/目录取 st_mode 作参照（Windows 上按只读属性合成）。

    返回 (可写文件, 只读文件, 目录) 的 st_mode。Windows 上实测本库的 _wstat64
    给出同样的数值（0o100666 / 0o100444 / 0o40777），故模板可以直接逐位断言
    st_mode；若本机 CPython 的口径不是这一组，这里直接报错而不是无声地放宽断言。

    POSIX 上本库给的是真实的 stat(2) 位，其数字随 umask（以及文件系统——drvfs
    上一切新建文件都是 0o777）变，模板的 POSIX 分支因此改断"语义位"而不用这里的
    数字；这三个值在 POSIX 侧只落进 Windows 分支的死文本，故 umask 非 0022 时
    只提醒不中止（生成的期望值仍自洽）。
    """
    import tempfile
    base = tempfile.mkdtemp(prefix="stdlib_hunt_mode_")
    try:
        path = os.path.join(base, "f.txt")
        with open(path, "w") as handle:
            handle.write("x")
        writable = os.stat(path).st_mode
        os.chmod(path, 0o444)
        readonly = os.stat(path).st_mode
        sub = os.path.join(base, "sub")
        os.mkdir(sub)
        directory = os.stat(sub).st_mode
    finally:
        try:
            os.chmod(os.path.join(base, "f.txt"), 0o666)
        except OSError:
            pass
        import shutil
        shutil.rmtree(base, ignore_errors=True)
    # POSIX 一组的参照值受 umask 影响（0o644/0o755 是 umask=0022 下的结果）；
    # Windows 一组的合成值是固定的，必须实测吻合（模板逐位断言它）
    if IS_POSIX:
        reference = (0o100644, 0o100444, 0o40755)
        if (writable, readonly, directory) != reference:
            print("note: host st_mode reference is %s (umask-dependent; POSIX "
                  "assertions use semantic bits instead)"
                  % [oct(v) for v in (writable, readonly, directory)], file=sys.stderr)
    else:
        expected = (0o100666, 0o100444, 0o40777)
        if (writable, readonly, directory) != expected:
            raise SystemExit("ERROR: unexpected cpystone st_mode values on this machine: %s"
                             % [oct(v) for v in (writable, readonly, directory)])
    return writable, readonly, directory


def reduce_simulate(values, reduce_size):
    """reduce 的按块归并：每轮按 reduceSize 切块，块内交给 sumChunk（求和）。"""
    acc = list(values)
    while len(acc) > 1:
        acc = [sum(acc[i:i + reduce_size]) for i in range(0, len(acc), reduce_size)]
    return acc[0]


def expand_simulate(inputs, expander, target_size, cut):
    """expand/expandWithCut：反复把累积量末尾 inputs.length() 个元素交给 expander。"""
    acc = list(inputs)
    while len(acc) < target_size:
        new_items = expander(acc[len(acc) - len(inputs):])
        if not new_items:
            raise ValueError("the expander produced no new element")
        acc = acc + new_items
    return acc[:target_size] if cut else acc


def _substitution(project_id: str) -> dict:
    seed = str(project_id) + "209"
    random.seed(seed)
    pid = str(project_id)

    # ===================== 随机数据 =====================
    word = random.choice(["hunt", "stdlib", "matrix", "path", "probe", "check"]) + str(random.randint(10, 99))
    word2 = random.choice(["delta", "bravo", "alpha", "gamma", "sigma"]) + str(random.randint(10, 99))
    nums = [random.randint(1, 40) * random.choice([1, 1, -1]) for _ in range(4)]
    arr = [random.randint(-99, 99) for _ in range(4)]
    a_set = random.randint(100, 199)
    a_append = random.randint(200, 299)
    a_insert = random.randint(300, 399)
    x = round(random.uniform(0.5, 9.5), 6)
    gcd_a = random.randint(-500, 500)
    gcd_b = random.randint(1, 500)
    comb_n = 20 + int(pid)
    path_word = "p" + str(random.randint(100, 999))

    # 变体专属路径（含 . / .. / 混合分隔符 / 双分隔符）
    v_path = "%s/./%s//../%s/x/" % (path_word, word, word2)
    v_splitext_name = "%s.%d.txt" % (word, random.randint(10, 99))

    # ===================== 文件名与临时内容（都在相对路径下） =====================
    # 文件系统路径一律用宿主分隔符（os.sep）：Windows 上 os.sep 就是 "\"，
    # 渲染结果与按平台切换前逐字节相同；POSIX 上必须用 "/"，否则整串是一个
    # 含反斜杠的文件名、makedirs 那一节根本建不出多级目录。
    root = "hunt_%s_%s" % (pid, word)
    nested = root + os.sep + "a" + os.sep + "b"
    leaf = nested + os.sep + "leaf"
    missing = "hunt_%s_missing" % pid + os.sep + "nope.txt"
    txt = leaf + os.sep + "hunt_%s.txt" % pid
    txt2 = leaf + os.sep + "hunt_%s_renamed.txt" % pid
    src_base = "hunt_%s_src.txt" % pid
    deep_root = root + os.sep + "x"
    deep_dir = deep_root + os.sep + "y" + os.sep + "z"
    deep_txt = deep_dir + os.sep + "hunt_%s_deep.txt" % pid
    bytes_txt = "hunt_%s_bytes.bin" % pid
    file_word = word2 + str(random.randint(10, 99))
    time_a, time_m = 1600000000, 1600000123

    # 字节口径的样本：含 \r\n、制表符、空字符与非 ASCII（都是 BMP，一个码元一个字节）
    byte_sample = "A\r\n\u4e2d\t\0\u00e9" + "Z"
    byte_len = len(byte_sample)
    pipe_sample = "pip" + ("e\n" if pid in "0246" else "E\t")

    s = {}
    s["PID"] = pid
    s["UID"] = str(os.getuid()) if IS_POSIX else "0"
    s["GID"] = str(os.getgid()) if IS_POSIX else "0"
    # 路径分隔符的两种渲染（见模块头"平台"）：SEP_LIT 用于 `a + SEP_LIT + b` 式
    # 拼接，SEP_RAW 嵌进已有字面量内部
    s["SEP_LIT"] = SEP_LIT
    s["SEP_RAW"] = SEP_RAW
    s["IMPORTS"] = "\n".join([
        "import viola.math;",
        "import viola.os;",
        "import viola.os.path;",
        "import viola.stat;",
        "import viola.util.array as array;",
        "import viola.util.functools;",
        "import viola.lang.exception;",
    ])

    # ===================== A/B：math 一元与二元 =====================
    s["M_SQRT2"] = vd(math.sqrt(2.0))
    s["M_SIN05"] = vd(math.sin(0.5))
    s["M_COS05"] = vd(math.cos(0.5))
    s["M_TAN05"] = vd(math.tan(0.5))
    s["M_ASIN05"] = vd(math.asin(0.5))
    s["M_ACOS05"] = vd(math.acos(0.5))
    s["M_ATAN05"] = vd(math.atan(0.5))
    s["M_SINH05"] = vd(math.sinh(0.5))
    s["M_COSH05"] = vd(math.cosh(0.5))
    s["M_TANH05"] = vd(math.tanh(0.5))
    s["M_ASINH05"] = vd(math.asinh(0.5))
    s["M_ACOSH2"] = vd(math.acosh(2.0))
    s["M_ATANH05"] = vd(math.atanh(0.5))
    s["M_EXP05"] = vd(math.exp(0.5))
    s["M_LOG2"] = vd(math.log(2.0))
    s["M_LOG1P05"] = vd(math.log1p(0.5))
    s["M_ERF1"] = vd(math.erf(1.0))
    s["M_ERFC1"] = vd(math.erfc(1.0))
    s["M_TGAMMA05"] = vd(math.gamma(0.5))
    s["M_LGAMMA5"] = vd(math.lgamma(5.0))
    s["M_PI"] = vd(math.pi)
    s["M_E"] = vd(math.e)
    s["M_TAU"] = vd(math.tau)
    s["M_HALF_PI"] = vd(math.pi / 2)
    s["M_NEG_HALF_PI"] = vd(-math.pi / 2)
    s["M_QUARTER_PI"] = vd(math.pi / 4)
    s["FREXP8_EXP"] = str(math.frexp(8.0)[1])
    s["FREXP0_EXP"] = str(math.frexp(0.0)[1])
    s["M_HYPOT_BIG"] = vd(math.hypot(1e308, 1e308))
    s["M_HYPOT_BIG3"] = vd(math.hypot(1e308, 1e308, 1e308))
    s["M_TGAMMA_NEG_HALF"] = vd(math.gamma(-0.5))
    s["M_LGAMMA_NEG_HALF"] = vd(math.lgamma(-0.5))

    # ===================== C：整数族 =====================
    # 溢出（真值超出返回类型）自.ai_changes/0.1/218二.5起抛可捕获异常，不再是
    # 2^64/int64 的回绕值：这里给出**异常文本**的期望值（文本由运行库按
    # "<函数名>: <实参> overflows <返回类型>"给出，见viola_libs/viola/math.c；
    # 运行库上报点不带位置，故what()就是这段文本本身）。
    s["MI_FACT21_MSG"] = vl("math.factorial: 21! overflows uint64")
    s["MI_COMB100_50_MSG"] = vl("math.comb: comb(100, 50) overflows uint64")
    # gcd/lcm 返回 int64（factorial/perm/comb 返回 uint64），toString 按有符号打印，
    # 所以"位型正确的 3*2^62"要按 int64 渲染成负数。
    s["MI_GCD_2P62_2P61"] = str(wrap_i64(math.gcd(4611686018427387904, 2305843009213693952)))
    s["MI_GCD_NEG2P62_0"] = str(wrap_i64(math.gcd(-4611686018427387904, 0)))
    s["MI_LCM_2P62_2"] = str(wrap_i64(math.lcm(4611686018427387904, 2)))
    s["MI_LCM_NEG2P62_3_MSG"] = vl("math.lcm: lcm(-4611686018427387904, 3) overflows int64")
    s["MI_COMB30_15"] = str(math.comb(30, 15))
    s["MI_PERM30_20_MSG"] = vl("math.perm: perm(30, 20) overflows uint64")
    s["MI_FACT25_MSG"] = vl("math.factorial: 25! overflows uint64")

    # ===================== D：os.path 纯字符串 =====================
    # 长路径的**输入**也按宿主分隔符拼（"同一批模板输入、只切期望值"的一个例外）：
    # POSIX 上若仍用反斜杠，整串是一个普通文件名、normpath 无从折叠，"长路径折叠"
    # 这条断言就变空了；Windows 上 os.sep 还是 "\"，生成文本不变。
    long_lit = os.sep.join(["C:"] + ["seg%d" % i for i in range(24)] + ["..", "..", ".", "tail"])
    s["P_LONG_LIT"] = vl(long_lit)
    s["P_LONG_NORM"] = vl(PATH_MOD.normpath(long_lit))
    mixed_lit = "%s\\\\%s///%s//.." % (word, word2, word)
    s["P_MIXED_LIT"] = vl(mixed_lit)
    s["P_MIXED_NORM"] = vl(PATH_MOD.normpath(mixed_lit))
    dev_lit = "\\\\.\\C:\\a\\..\\b"
    s["P_DEV_LIT"] = vl(dev_lit)
    s["P_DEV_NORM"] = vl(PATH_MOD.normpath(dev_lit))
    devx_lit = "\\\\?\\C:\\x"
    s["P_DEVX_LIT"] = vl(devx_lit)
    s["P_DEV_DIRNAME"] = vl(PATH_MOD.dirname(devx_lit))
    s["P_DEV_BASENAME"] = vl(PATH_MOD.basename(devx_lit))
    s["P_DEV_ISABS"] = "true" if PATH_MOD.isabs(devx_lit) else "false"
    unc_lit = "//server/share/x/../y"
    s["P_UNC_LIT"] = vl(unc_lit)
    s["P_UNC_NORM"] = vl(PATH_MOD.normpath(unc_lit))
    s["P_UNC_SPLIT_HEAD"] = vl(PATH_MOD.split("//s/share/x")[0])
    cp_args = ["//s/share/a", "//s/share/b"]
    s["P_CP_LIT"] = "[" + ", ".join(vl(p) for p in cp_args) + "]"
    s["P_CP_NORM"] = vl(PATH_MOD.commonpath(cp_args))
    cprefix_args = ["C:/%s/bc" % word, "C:/%s/bd" % word]
    s["P_CPREFIX_LIT"] = "[" + ", ".join(vl(p) for p in cprefix_args) + "]"
    s["P_CPREFIX_NORM"] = vl(PATH_MOD.commonprefix(cprefix_args))
    s["P_ONE_LIT"] = vl("%s_%s" % (word, word2))
    join_args = ["%s\\%s" % (word, word2), "seg%d/down" % random.randint(1, 9)]
    s["P_JOIN_LIT"] = "[" + ", ".join(vl(p) for p in join_args) + "]"
    s["P_JOIN_NORM"] = vl(PATH_MOD.join(*join_args))
    s["P_MISSING_LIT"] = vl(missing)
    # ismount 的盘符/UNC 形态是 Windows 特有的路径语法：Windows 上是挂载点为真，
    # POSIX 上它们就是普通相对名字（实测 posixpath 一律给 false，见.ai_changes/0.1/46
    # 二.6）；"两个分隔符"已在模板里按运行时平台判（只POSIX侧为假的根），"/"在两个
    # 平台上都是各自的根（Windows 的 abspath("/") 是当前盘根）。
    s["P_ISM_DRIVE_BS"] = "true" if PATH_MOD.ismount("C:\\") else "false"
    s["P_ISM_DRIVE_FS"] = "true" if PATH_MOD.ismount("C:/") else "false"
    s["P_ISM_BARE_DRIVE"] = "true" if PATH_MOD.ismount("C:") else "false"
    s["P_ISM_UNC"] = "true" if PATH_MOD.ismount("\\\\srv\\share") else "false"
    s["P_ISM_UNC_TRAIL"] = "true" if PATH_MOD.ismount("\\\\srv\\share\\") else "false"
    s["P_ISM_UNC_CHILD"] = "true" if PATH_MOD.ismount("\\\\srv\\share\\sub") else "false"
    s["P_ISM_ROOT"] = "true" if PATH_MOD.ismount("/") else "false"
    # abspath("C:\\Windows") 在 POSIX 上是"把相对名字接到 cwd 后面"，值随运行时
    # cwd 变（生成器与跑板的 cwd 不同），故模板用 getcwd() + SEP_LIT 现拼，
    # 这里只需要把那个相对名字本身渲染出来。
    s["P_WIN_ABS_LIT"] = vl("C:\\Windows")

    # ===================== E：目录与文件 =====================
    s["E_ROOT"] = vl(root)
    s["E_NESTED"] = vl(nested)
    s["E_LEAF"] = vl(leaf)
    s["E_MISSING"] = vl(missing)
    s["E_TXT"] = vl(txt)
    s["E_TXT2"] = vl(txt2)
    s["E_TXT_BASE"] = vl(PATH_MOD.basename(txt))
    s["E_TXT2_BASE"] = vl(PATH_MOD.basename(txt2))
    s["E_SRC_BASE"] = vl(src_base)
    s["E_DEEP_ROOT"] = vl(deep_root)
    s["E_DEEP_DIR"] = vl(deep_dir)
    s["E_DEEP_TXT"] = vl(deep_txt)
    s["E_WORD"] = vl(file_word)
    s["E_WORD_LEN"] = str(len(file_word))
    s["E_TIME_A"] = str(time_a)
    s["E_TIME_M"] = str(time_m)
    # 失败路径的报错原因：运行库的文本来自 strerror(errno)，本机 CPython 的
    # os.strerror 给出同一张表（实测逐字符相同），故期望值照样由本机现算。
    # 模板用 find() 断言异常文本里含这个原因（见差异 1）。
    s["E_REASON_NOENT"] = vl(os.strerror(errno.ENOENT))
    s["E_REASON_EXIST"] = vl(os.strerror(errno.EEXIST))
    s["E_REASON_INVAL"] = vl(os.strerror(errno.EINVAL))
    # 对目录 remove：Windows 的 CRT 给 EACCES（"Permission denied"），POSIX 的
    # unlink(2) 给 EISDIR（"Is a directory"，CPython 同样是 IsADirectoryError）
    s["E_REASON_RM_DIR"] = vl(os.strerror(errno.EISDIR if IS_POSIX else errno.EACCES))
    # 以 O_WRONLY 打开目录：POSIX 报 EISDIR（模板只在 POSIX 分支里用它；
    # Windows 的 CPython 这里报 EACCES，不作为期望值）
    s["E_REASON_ISDIR"] = vl(os.strerror(errno.EISDIR))
    # "把文件当目录用/过长路径"本轮起识别并上报（见.ai_changes/0.1/212二.9）
    s["E_REASON_NOTDIR"] = vl(os.strerror(errno.ENOTDIR))
    s["E_REASON_NOTEMPTY"] = vl(os.strerror(errno.ENOTEMPTY))
    s["E_REASON_BADF"] = vl(os.strerror(errno.EBADF))

    # ===================== F：描述符与字节口径 =====================
    s["F_TXT"] = vl(bytes_txt)
    s["F_BYTES"] = vl(byte_sample)
    s["F_BYTES_LEN"] = str(byte_len)
    s["F_READ_N"] = "3"
    s["F_READ_HEAD"] = vl(byte_view(byte_sample)[:3])
    s["F_TAIL_POS"] = str(byte_len - 4)
    s["F_TAIL"] = vl(byte_view(byte_sample)[-4:])
    s["F_HEAD4"] = vl(byte_view(byte_sample)[:4])
    s["F_MID_POS"] = str(byte_sample.index("中"))
    s["F_MID_UNIT"] = vl(byte_view(byte_sample)[byte_sample.index("中")])
    s["F_DUP2_TARGET"] = "42"
    s["F_PIPE_BYTES"] = vl(pipe_sample)
    s["F_PIPE_LEN"] = str(len(pipe_sample))
    s["F_ABSENT_ENV"] = vl("VIOLA_HUNT_ABSENT_%s" % pid)
    # os.system 的返回值口径（见模板差异 9）：Windows 的 CRT system() 直接给退出码，
    # POSIX 的 system() 给**原始的 wait 状态**（CPython 的 os.system 在两边同样如此：
    # 实测 "exit 3" 给 768、未知命令给 32512），故命令文本与期望值都按平台给。
    if IS_POSIX:
        s["SYS_CMD_EXIT3"] = vl("exit 3")
        s["SYS_STATUS_EXIT3"] = str(3 << 8)
        s["SYS_CMD_EXIT0"] = vl("exit 0")
        s["SYS_STATUS_EXIT0"] = "0"
        s["SYS_CMD_UNKNOWN"] = vl("nonexistent_cmd_xyz_209")
        s["SYS_STATUS_UNKNOWN"] = str(127 << 8)
    else:
        s["SYS_CMD_EXIT3"] = vl("cmd /c exit 3")
        s["SYS_STATUS_EXIT3"] = "3"
        s["SYS_CMD_EXIT0"] = vl("cmd /c exit 0")
        s["SYS_STATUS_EXIT0"] = "0"
        s["SYS_CMD_UNKNOWN"] = vl("nonexistent_cmd_xyz_209")
        s["SYS_STATUS_UNKNOWN"] = "1"
    # POSIX 的环境变量名大小写敏感：'Path' 一般不存在，取生成环境里的值
    # （生成与跑板必须在同一个环境里跑，见文件头说明）。Windows 上这个占位符
    # 落在不执行的分支里、且本机环境里的大小写不敏感查找会把整条 PATH 取出来，
    # 故那边固定给空串，避免把本机的 PATH 嵌进生成文件。
    s["E_ENV_ALT_CASE"] = vl(os.environ.get("Path", "")) if IS_POSIX else vl("")

    # ===================== G：stat =====================
    # 真实文件/目录的 st_mode 由 CRT（本机 zig 的 UCRT/mingw 口径）给出，
    # 实测与 CPython 在 Windows 上合成的值一致：可写文件 0o100666、
    # 只读文件 0o100444、目录 0o40777（见 mode_reference 的自检）；
    # POSIX 上是真实的 stat(2) 值（0o100644 / 0o100444 / 0o40755，受 umask 影响）
    mode_file, mode_ro, mode_dir = mode_reference()
    s["S_MODE_FILE"] = str(mode_file)
    s["S_MODE_RO"] = str(mode_ro)
    s["S_MODE_DIR"] = str(mode_dir)
    s["S_FILEMODE_REG"] = vl(filemode_of(mode_file))
    s["S_FILEMODE_DIR"] = vl(filemode_of(mode_dir))
    s["S_FILEMODE_RO"] = vl(filemode_of(mode_ro))
    # chmod 0o666 之后的文件模式是真实的 0666：POSIX 上不能复用 S_FILEMODE_REG
    # （新建文件受 umask 后是 0644）；Windows 上两者同值，模板文本不变
    s["S_FILEMODE_666"] = vl(filemode_of(0o100666))
    for name, mode in [
        ("S_FM_644", 0o100644), ("S_FM_755_DIR", 0o40755), ("S_FM_SUID", 0o104755),
        ("S_FM_SGID", 0o102755), ("S_FM_SUID_NOX", 0o104644), ("S_FM_STICKY", 0o101777),
        ("S_FM_STICKY_NOWRITE", 0o101644), ("S_FM_CHR", 0o60123), ("S_FM_FIFO", 0o10000),
        ("S_FM_BLK", 0o60600), ("S_FM_LNK", 0o120777), ("S_FM_SOCK", 0o140755),
        ("S_FM_UNKNOWN", 0), ("S_FM_EMPTY_PERM", 0o100000),
    ]:
        s[name] = vl(filemode_of(mode))
    # 常量：用户位取 CPython 的 stat 模块（= Windows 的 _S_IREAD/_S_IWRITE/_S_IEXEC）。
    # 组/其他位：Windows 上按手册与用户位同值；POSIX 上就是真实的 POSIX 位
    # （stat.S_IRGRP=0o40 等，运行库的常量在那边也是真实 POSIX 位）
    s["S_IRUSR"] = str(stat.S_IRUSR)
    s["S_IWUSR"] = str(stat.S_IWUSR)
    s["S_IXUSR"] = str(stat.S_IXUSR)
    if IS_POSIX:
        s["S_IRGRP"] = str(stat.S_IRGRP)
        s["S_IWGRP"] = str(stat.S_IWGRP)
        s["S_IXGRP"] = str(stat.S_IXGRP)
        s["S_IROTH"] = str(stat.S_IROTH)
        s["S_IWOTH"] = str(stat.S_IWOTH)
        s["S_IXOTH"] = str(stat.S_IXOTH)
    else:
        s["S_IRGRP"] = str(stat.S_IRUSR)
        s["S_IWGRP"] = str(stat.S_IWUSR)
        s["S_IXGRP"] = str(stat.S_IXUSR)
        s["S_IROTH"] = str(stat.S_IRUSR)
        s["S_IWOTH"] = str(stat.S_IWUSR)
        s["S_IXOTH"] = str(stat.S_IXUSR)
    s["S_IFDIR"] = str(stat.S_IFDIR)
    s["S_IFREG"] = str(stat.S_IFREG)
    s["S_IFCHR"] = str(stat.S_IFCHR)
    s["S_IFIFO"] = str(stat.S_IFIFO)
    s["S_IFBLK"] = str(stat.S_IFBLK)
    s["S_IFLNK"] = str(stat.S_IFLNK)
    s["S_IFSOCK"] = str(stat.S_IFSOCK)
    s["S_IFMT"] = str(0o170000)

    # ===================== H：util.array =====================
    s["A0"], s["A1"], s["A2"], s["A3"] = (str(v) for v in arr)
    s["A_LAST"] = "3"
    s["A_SET"] = str(a_set)
    s["A_APPEND"] = str(a_append)
    s["A_INSERT"] = str(a_insert)

    # ===================== I：functools =====================
    s["N0"], s["N1"], s["N2"], s["N3"] = (str(v) for v in nums)
    s["W0"] = vl(word)
    s["W1"] = vl(word2)
    s["F_MAP_SYNC"] = vl(dump_int([v * 2 for v in nums]))
    s["F_MAP_ONE"] = vl(dump_int([nums[0] * 2]))
    s["F_MAP_SUM"] = vl(dump_int([sum(v * 2 for v in nums)]))
    s["F_FILTER_SYNC"] = vl(dump_int([v for v in nums if v > 0]))
    s["F_REDUCE2"] = str(reduce_simulate(nums, 2))
    s["F_REDUCE3"] = str(reduce_simulate(nums, 3))
    s["F_REDUCE4"] = str(reduce_simulate(nums, 4))
    s["F_REDUCE_TWO"] = str(nums[0] + nums[1])
    s["F_MSG_REDUCE_SIZE"] = vl("reduceSize must be at least 2: 1")
    s["F_MSG_REDUCE_SIZE0"] = vl("reduceSize must be at least 2: 0")
    s["F_MSG_REDUCE_EMPTY"] = vl("reduce of an empty array is not defined")
    fib = lambda tail: [tail[0] + tail[1]]
    two = lambda tail: [tail[0] + tail[1], tail[0] * 2]
    s["F_EXPAND_TARGET"] = "8"
    s["F_EXPAND"] = vl(dump_int(expand_simulate([1, 2], fib, 8, False)))
    s["F_CUT_TARGET"] = "5"
    s["F_EXPAND_CUT"] = vl(dump_int(expand_simulate([1, 2], fib, 5, True)))
    s["F_EXPAND_TWO"] = vl(dump_int(expand_simulate([1, 2], two, 5, False)))
    s["F_CUT_TWO"] = vl(dump_int(expand_simulate([1, 2], two, 5, True)))
    s["F_MSG_EXPAND_EMPTY"] = vl("expand: the expander produced no new element (the loop would not terminate)")
    s["F_MSG_EXPAND_CUT_EMPTY"] = vl("expandWithCut: the expander produced no new element (the loop would not terminate)")

    # ===================== 变体专属 =====================
    s["V_X"] = vd(x)
    s["V_SQRT"] = vd(math.sqrt(x))
    s["V_LOG"] = vd(math.log(x))
    s["V_EXP"] = vd(math.exp(x))
    s["V_SIN"] = vd(math.sin(x))
    s["V_ATAN"] = vd(math.atan(x))
    s["V_CUBE"] = vd(x ** 3)
    s["V_FMOD"] = vd(math.fmod(x, 7.0))
    s["V_REMAINDER"] = vd(math.remainder(x, 7.0))
    s["V_FACT_N"] = str(10 + int(pid))
    s["V_FACT"] = str(math.factorial(10 + int(pid)))
    s["V_GCD_A"] = str(gcd_a)
    s["V_GCD_B"] = str(gcd_b)
    s["V_GCD"] = str(math.gcd(gcd_a, gcd_b))
    s["V_COMB_N"] = str(comb_n)
    s["V_COMB_K"] = "3"
    s["V_COMB"] = str(math.comb(comb_n, 3))
    s["V_PATH_LIT"] = vl(v_path)
    s["V_PATH_NORM"] = vl(PATH_MOD.normpath(v_path))
    v_cprefix = ["%s/%s/aa" % (path_word, word), "%s/%s/ab" % (path_word, word)]
    s["V_CPREFIX_LIT"] = "[" + ", ".join(vl(p) for p in v_cprefix) + "]"
    s["V_CPREFIX"] = vl(PATH_MOD.commonprefix(v_cprefix))
    s["V_SPLITEXT_LIT"] = vl(v_splitext_name)
    s["V_SPLITEXT"] = vl(PATH_MOD.splitext(v_splitext_name)[1])
    s["V_MAP"] = vl(dump_int([nums[0] * 2, nums[1] * 2]))
    s["V_REDUCE"] = str(reduce_simulate(nums, 2))
    return s


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "stdlib_hunt", "stdlib_hunt.vla")
    output_dir = os.path.join(project_root, "template_projects", "stdlib_hunt_%s" % project_id)

    with open(template_path, "r", encoding="utf-8") as f:
        template_text = f.read()
    substitution = _substitution(project_id)
    content = template_text
    for key, value in substitution.items():
        content = content.replace("${" + key + "}", value)
    content = split_main_sections(content)
    self_check(content, template_text, substitution)

    os.makedirs(output_dir, exist_ok=True)
    out_path = os.path.join(output_dir, "stdlib_hunt.vla")
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)
    print("Generated: %s" % out_path)


def self_check(content: str, template_text: str, substitution: dict) -> None:
    """核对替换完毕的文本：没有残留占位符，且提供的占位符都被用到。"""
    remaining = sorted({part.split("}")[0] for part in content.split("${")[1:]})
    if remaining:
        raise SystemExit("ERROR: unresolved placeholders: %s" % remaining)
    unused = sorted(key for key in substitution if "${" + key + "}" not in template_text)
    if unused:
        raise SystemExit("ERROR: placeholders provided but never used: %s" % unused)


if __name__ == "__main__":
    for argument in (sys.argv[1:] or ["0"]):
        generate(argument)
