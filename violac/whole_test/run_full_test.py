# -*- coding: utf-8 -*-
"""Viola整体测试（完整流程）：viola -> C -> gcc编译链接 -> 运行。

用法：
    python run_full_test.py [start [end]]
    python run_full_test.py --runtime-only

对 template_projects 中的每个工程执行：
    1. violac compile（生成C代码）；
    2. gcc 将生成的C代码与运行库（viola_libs）编译链接为可执行文件；
    3. 运行可执行文件，检查退出码。
"""
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import uuid

from platform_marker import validate_platform_marker

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECTS_DIR = os.path.join(BASE_DIR, "template_projects")
OUTPUT_ROOT = os.path.join(BASE_DIR, "test_compiled")
COMPILER = os.path.join(BASE_DIR, "..", "src", "main.py")
VIOLA_LIBS = os.path.join(BASE_DIR, "..", "..", "viola_libs")
COMPILER_SRC_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "src"))
sys.path.insert(0, COMPILER_SRC_DIR)

from utils.compiler_fingerprint import (  # noqa: E402
    TEST_DEPENDENCY_FINGERPRINT_ENV, source_tree_fingerprint)

RUNTIME_SOURCES = [
    os.path.join("viola", "runtime.c"),
    os.path.join("viola", "threads.c"),
    os.path.join("viola", "lang", "global_resource_manager.c"),
    os.path.join("viola", "lang", "string.c"),
    os.path.join("viola", "lang", "exception.c"),
    os.path.join("viola", "io", "print.c"),
    os.path.join("viola", "io", "file.c"),
    # 文件读写的编码支持（编码名解析、UTF-8/UTF-16/代码页转换，见io/encoding.h）
    os.path.join("viola", "io", "encoding.c"),
    os.path.join("viola", "math.c"),
    # JSON库的C助手（float64最短往返repr与单码元构串，见util/json.c与
    # viola/util/json.vla的声明处；270轮新增）
    os.path.join("viola", "util", "json.c"),
    # hashmap字符串键的进程级随机key SipHash-2-4助手（UTF-16LE码元输入，
    # 见util/hashmap.vla）
    os.path.join("viola", "util", "hashmap.c"),
    # 原生函数的异步包装（由build_tools/lib_tools/gen_async_wrappers.py生成，见.ai_changes/0.1/106）
    os.path.join("viola", "native_async.c"),
    os.path.join("viola", "os.c"),
    os.path.join("viola", "os", "path.c"),
    os.path.join("viola", "stat.c"),
]
# Linux的getrandom原型受glibc特性宏控制；-include runtime.h先于源码处理，
# 所以在命令行定义宏，确保它早于强制头。
LINUX_RANDOM_SOURCE_FLAGS = (
    ["-D_GNU_SOURCE"] if sys.platform.startswith("linux") else [])
GCC_FLAGS = [*LINUX_RANDOM_SOURCE_FLAGS, "-std=gnu99", "-Wall", "-Wextra", "-O2"]
# C编译器命令：默认为gcc；可用环境变量VIOLA_CC指定别的C编译器
# （如VIOLA_CC="zig cc"，便于在没有gcc的机器上跑完整测试）
CC_CMD = shlex.split(os.environ.get("VIOLA_CC", "gcc")) or ["gcc"]


def clang_bracket_depth_flags(cc_cmd: list[str]) -> list[str]:
    """clang内核的C编译器（`zig cc`/`clang`）需要的括号嵌套上限（见.ai_changes/0.1/214二.21）。

    生成的C里"嵌套调用"与"嵌套字面量"是按层嵌套的括号，而clang默认
    `-fbracket-depth=256`：超过约250层时**C编译阶段**就会拒收，比本语言允许的
    表达式嵌套上限（1000层，见frontend/utils.py的MAX_NESTING_DEPTH）低得多——
    用户拿到的是C编译器的报错而不是本语言的诊断。用户答复"暂时不需要补充更多层，
    如果你认为有需要的话，也可以进一步增加此值"，本轮据此补到2048（既覆盖1000层
    表达式嵌套，也给语句块嵌套250层叠加留出余量）。gcc没有这个上限、也不认识该
    选项，故只对clang内核的命令行追加（判据是编译器可执行文件名含zig或clang）。
    """
    if not cc_cmd:
        return []
    program: str = os.path.basename(cc_cmd[0]).lower()
    if "zig" not in program and "clang" not in program:
        return []
    return ["-fbracket-depth=2048"]

GCC_FLAGS = [*GCC_FLAGS, *clang_bracket_depth_flags(CC_CMD)]
# POSIX上数学库（libm）需要显式链接：生成的C用到remainder等函数，glibc把libm
# 单独成库（Windows的CRT内含），不加-lm时链接期报"undefined reference to
# `remainder'"（WSL实测，见.ai_changes/0.1/213二.15）。Windows下不加（其CRT无-lm）。
LIBM_FLAGS = [] if os.name == "nt" else ["-lm"]
# hashmap.c uses BCryptGenRandom on Windows and pthread_once on POSIX.
WINDOWS_CRYPTO_FLAGS = ["-lbcrypt"] if os.name == "nt" else []
LINK_LIB_FLAGS = ["-lpthread", *WINDOWS_CRYPTO_FLAGS, *LIBM_FLAGS]
# gcc编译链接阶段的超时（秒）。超时时间按待编译的C代码总量缩放：工程之间差别
# 很大，大工程（regression_*等）单个工程生成的C就有5MB上下（约10个.c文件，
# 连同运行库共5.4MB/22个文件），本机空载实测该工程的gcc阶段约67s（见开发疑问
# 记录205第3项）；C代码量与gcc耗时近似成正比，而分片并行跑板时是满载，固定
# 120s已被观察到超时。原先超时即抛TimeoutExpired，越出test_one后整个批次中止，
# 后面的工程一个都不跑。现在基础120s、每MB再加60s、上限600s（5.4MB的工程得到
# 445s），且超时只判该工程FAIL(gcc-timeout)，批次继续。
GCC_TIMEOUT_BASE: int = 120
GCC_TIMEOUT_PER_MB: int = 60
GCC_TIMEOUT_MAX: int = 600

# 子进程输出的解码（见.ai_changes/0.1/205五.13）：本机locale是GBK，而程序的输出
# （运行库按UTF-8写出，见io/print.c）与C编译器的诊断都是UTF-8——按locale解码
# 会让含CJK/emoji的输出在读取线程里抛UnicodeDecodeError（判PASS但输出丢失）。
# 一律用 encoding="utf-8", errors="replace"。编译器（Python）自身往管道写的是
# **locale**编码，故调用它的地方必须同时给它PYTHONIOENCODING=utf-8
# （见child_python_env），否则中文报错会解成乱码。
TEXT_KWARGS = {"text": True, "encoding": "utf-8", "errors": "replace"}


# C编译阶段的缓存击穿（见.ai_changes/0.1/208一.3）：
# zig cc 命中缓存时不重放C诊断——manifest里只记输入文件的路径/大小/mtime/哈希，
# 不存诊断文本，命中时cc1根本不执行（ziglang/zig#10800，0.14.1仍未修）。
# 表现是"同一命令第二次编译得到0告警"的假象；删掉产物（--clear-output）也不解除
# 命中。默认保持缓存（跑板速度）；做"静态编译零告警"复核时置 VIOLA_CC_NO_CACHE=1：
# C命令附一个本进程唯一的宏定义，使zig的缓存键必然不同，强制真编译。
# 非零值时每次编译都全量重编，故只用于诊断复核，不用于常规全量测试。
_CC_NONCE = uuid.uuid4().hex[:16]


def cc_cache_buster() -> list[str]:
    """返回用于击穿zig缓存的附加C命令行参数；未开复核时为[]（即使用缓存）。

    只加一个未被任何源文件引用的宏定义（默认路径下不改变编译结果），
    它进入cc1的命令行即进入zig的缓存键。"""
    if os.environ.get("VIOLA_CC_NO_CACHE"):
        return [f"-D__VIOLA_CC_NONCE__={_CC_NONCE}"]
    return []


def uses_zig_cc() -> bool:
    """Whether this runner will invoke Zig's C compiler/cache."""
    return bool(CC_CMD) and "zig" in os.path.basename(CC_CMD[0]).lower()


def _keep_test_output() -> bool:
    """Keep generated output only when explicitly requested for debugging."""
    value: str = os.environ.get("VIOLA_KEEP_TEST_OUTPUT", "").strip().lower()
    return value not in ("", "0", "false", "no")


def child_python_env() -> dict:
    """编译器子进程的环境：强制其stdout/stderr按UTF-8写出，与TEXT_KWARGS配套。

    另固定PYTHONHASHSEED（见.ai_changes/0.1/224二.12）：生成的C里若有任何一处取决于
    set/dict的迭代顺序，同一工程两次编译就会得到不同的字节（哈希种子随进程随机，
    用户答复"只在测试跑板上固定"，不改编译器内部）。种子在**解释器启动时**就定下，
    跑板进程内改os.environ对自身无效，只能在这里（派生子进程处）传下去——
    本函数是run_full_test.py与scratch_runner.py共用的子进程环境构造点，
    改这里即覆盖两者的全部编译器调用。
    未指定时固定为0；已指定为别的具体值（含"random"以外的写法）时尊重调用方
    （便于用不同种子复现哈希序问题）；"random"按未指定处理。
    """
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env.setdefault("PYTHONHASHSEED", "0")
    if env["PYTHONHASHSEED"].strip().lower() == "random":
        env["PYTHONHASHSEED"] = "0"
    return env


def use_utf8_streams() -> None:
    """把本进程的stdout/stderr固定为UTF-8+errors="replace"。

    输出重定向到文件/管道时（跑板分片、`> log.txt`），Python按locale(GBK)写，
    程序输出里的emoji会让 `print(r.stdout)` 抛UnicodeEncodeError——子进程的输出
    明明取回来了，却在打印这一步丢掉（见.ai_changes/0.1/205五.13）。
    固定为UTF-8后与仓库其余部分一致（缓存/中间产物已统一UTF-8，见.ai_changes/0.1/204
    三.20）；errors="replace"保证任何情况下都不因编码而中断。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):   # 被替换过的流（如测试里的StringIO）
            pass


def get_c_sources(output_dir: str) -> list[str]:
    sources: list[str] = []
    for root, _, files in os.walk(output_dir):
        for f in files:
            if f.endswith(".c"):
                sources.append(os.path.join(root, f))
    return sources


def gcc_timeout(sources: list[str]) -> int:
    """按待编译C代码总量计算gcc阶段的超时（秒，见GCC_TIMEOUT_BASE等三个常量）。

    固定值对工程间的大小差别不够用：5MB的工程空载就要约67s，满载下超过120s。
    按总量缩放后给大工程留足时间，只影响"真需要这么久的工程"是否被误判为超时
    （超时本身已不再中止批次，见test_one里gcc那一步）。"""
    total: int = 0
    for path in sources:
        try:
            total += os.path.getsize(path)
        except OSError:     # 取不到大小（文件已被清理）时按其余文件计算
            continue
    scaled: float = GCC_TIMEOUT_BASE + GCC_TIMEOUT_PER_MB * total / (1024 * 1024)
    return int(min(GCC_TIMEOUT_MAX, scaled))


def _test_one(project: str, output_dir: str, env: dict) -> bool:
    if os.path.isabs(project):
        project_dir = project
        project = os.path.basename(project)
    else:
        project_dir = os.path.join(PROJECTS_DIR, project)
    entries = sorted(os.listdir(project_dir))
    # 入口文件：优先main.vla，否则取第一个.vla（限定扩展名，避免把目录中的
    # 其他文件——如调试时留下的日志——当作入口而报出无关的编译错误）
    main_file = os.path.join(project_dir, "main.vla") if "main.vla" in entries else \
        os.path.join(project_dir, next(e for e in entries if not e.startswith("__") and e.endswith(".vla")))
    env["VIOLA_HOME"] = VIOLA_LIBS + (";" if os.name == "nt" else ":") + env.get("VIOLA_HOME", "")
    # 所有缓存（含工作区外运行库模块的缓存）都位于工作区的__viola_cache__下，
    # 由编译器的--clear-cache统一清除（见.ai_changes/0.1/94）
    # 1. viola -> C
    try:
        r = subprocess.run(
            [sys.executable, COMPILER, "compile", project_dir, f"-i={main_file}", f"-o={output_dir}",
             "-j=4", "--clear-cache", "--clear-output", "--clear-log"],
            # 泛型实例化较多的工程（如runtime_test_project）编译耗时较长
            capture_output=True, timeout=900, env=env, **TEXT_KWARGS
        )
    except subprocess.TimeoutExpired:
        # 原先此处未捕获超时：TimeoutExpired越出test_one后整个批次中止，后面的工程
        # 一个都不跑（与gcc阶段同因，见gcc_timeout的说明与.ai_changes/0.1/205五.23）。
        # 现在只判该工程FAIL(viola-timeout)，批次继续。
        print(f"FAIL(viola-timeout) {project}")
        return False
    if r.returncode != 0 or "Critical error" in r.stderr:
        print(f"FAIL(compile) {project} (rc={r.returncode})")
        # 打印首个错误行，便于定位（编译失败的现场只在此处可见）。
        # 两个流都要看：诊断正文可能整个落在另一个流里——编译器线程里未捕获的
        # Python异常由Controller.__target_wrapper打印到**stdout**，而stderr上
        # 只有`[CRITICAL] … Stop.`，原先只取stderr时正文一个字都看不到
        # （见.ai_changes/0.1/210二.11）
        for text in (r.stderr, r.stdout):
            for line in (text or "").split("\n"):
                if "rror" in line or "Exception" in line:
                    print("   ", line.strip()[:200])
                    break
        return False
    # 2. gcc 编译链接
    sources = get_c_sources(output_dir)
    sources.extend(os.path.join(VIOLA_LIBS, s) for s in RUNTIME_SOURCES)
    exe = os.path.join(output_dir, "main.exe" if os.name == "nt" else "main")
    timeout: int = gcc_timeout(sources)
    try:
        r = subprocess.run(
            [*CC_CMD, *GCC_FLAGS, *cc_cache_buster(), f"-I{os.path.join(VIOLA_LIBS, 'viola')}",
             # 嵌套模块（如viola/os.vla.h）以"viola/io.vla.h"形式包含其他模块头文件，
             # 需将输出目录加入头文件搜索路径
             f"-I{output_dir}",
             f"-include{os.path.join(VIOLA_LIBS, 'viola', 'runtime.h')}",
             "-o", exe, *sources, *LINK_LIB_FLAGS],
            capture_output=True, timeout=timeout, env=env, **TEXT_KWARGS
        )
    except subprocess.TimeoutExpired:
        # 超时不再越出test_one：原先它会把整个批次中止，后面的工程一个都不跑
        # （见.ai_changes/0.1/205第3项）
        print(f"FAIL(gcc-timeout) {project} (>{timeout}s)")
        return False
    if r.returncode != 0:
        print(f"FAIL(gcc) {project}")
        for line in r.stderr.split("\n"):
            if "error" in line:
                print("   ", line.strip()[:150])
                break
        return False
    # 3. 运行（以输出目录为工作目录，使测试产生的相对路径文件
    #    落在输出目录内，不在仓库根目录留下test_output*.txt）
    try:
        # 被运行的程序的输出是UTF-8（运行库按UTF-8写出，见io/print.c的
        # writeStringToStream）：按locale(GBK)解码会让含CJK/emoji的输出在读取
        # 线程里抛UnicodeDecodeError（判PASS但输出丢失，见.ai_changes/0.1/205五.13）
        r = subprocess.run([exe], capture_output=True, timeout=60, cwd=output_dir,
                           **TEXT_KWARGS)
    except subprocess.TimeoutExpired:
        print(f"FAIL(timeout) {project}")
        return False
    if r.returncode != 0:
        print(f"FAIL(run rc={r.returncode}) {project}")
        print("   ", (r.stderr or r.stdout).strip()[:200])
        return False
    print(f"PASS {project}")
    return True


def test_one(project: str) -> bool:
    """Run one project with disposable compiler/link artifacts."""
    project_name: str = os.path.basename(os.path.normpath(project))
    output_dir: str = os.path.join(OUTPUT_ROOT, project_name)
    env: dict = child_python_env()
    zig_cache_dir: str | None = None
    if uses_zig_cc():
        # zig cc缓存完整的链接结果与对象文件。默认每工程独立一个缓存目录，
        # 限制并行分片的磁盘峰值；但全量跑板（数百工程）时每工程都要重新编译
        # 全部运行库C（约2MB，viola_libs对所有工程字节相同），耗时不可接受。
        # 置VIOLA_ZIG_SHARED_CACHE=1改用跨工程共享目录：运行库对象按内容哈希
        # 命中，每工程只编译自己的生成C。zig的全局缓存目录按设计支持多进程
        # 并发访问；共享目录不随单个工程删除，由调用方在整轮结束后清理。
        temp_root: str = os.environ.get("VIOLA_TEST_TMPDIR") or \
            os.path.join(tempfile.gettempdir(), "opencode")
        os.makedirs(temp_root, exist_ok=True)
        if os.environ.get("VIOLA_ZIG_SHARED_CACHE"):
            zig_cache_dir = os.path.join(temp_root, "viola-zig-shared")
            os.makedirs(zig_cache_dir, exist_ok=True)
        else:
            zig_cache_dir = tempfile.mkdtemp(
                prefix=f"viola-zig-{uuid.uuid4().hex[:8]}-", dir=temp_root)
        env["ZIG_GLOBAL_CACHE_DIR"] = zig_cache_dir
    try:
        return _test_one(project, output_dir, env)
    finally:
        if zig_cache_dir is not None and not os.environ.get("VIOLA_ZIG_SHARED_CACHE"):
            shutil.rmtree(zig_cache_dir, ignore_errors=True)
        # test_compiled contains only generated output. Set VIOLA_KEEP_TEST_OUTPUT=1
        # to retain it when investigating a failure.
        if not _keep_test_output():
            shutil.rmtree(output_dir, ignore_errors=True)


def main() -> None:
    use_utf8_streams()
    platform_ok, platform_message = validate_platform_marker(PROJECTS_DIR)
    if not platform_ok:
        print(f"FAIL(template-platform) {platform_message}")
        sys.exit(2)
    # template_projects also contains a platform marker file; run only generated projects.
    projects = sorted(name for name in os.listdir(PROJECTS_DIR)
                      if os.path.isdir(os.path.join(PROJECTS_DIR, name)))
    # Every full-test compile is cold (--clear-cache), and the generated source set is
    # fixed for this run. Hash it once in the parent; each compiler child reuses the
    # snapshot instead of rereading all fixtures (important for Zig/GCC sharded runs).
    home = VIOLA_LIBS + (";" if os.name == "nt" else ":") + os.environ.get("VIOLA_HOME", "")
    roots: list[str] = [PROJECTS_DIR, os.path.join(BASE_DIR, "runtime_test_project")]
    roots.extend(item.strip() for item in home.split(";" if os.name == "nt" else ":")
                 if item.strip())
    os.environ[TEST_DEPENDENCY_FINGERPRINT_ENV] = source_tree_fingerprint(roots)
    args = sys.argv[1:]
    if args == ["--runtime-only"]:
        start = len(projects)
        end = len(projects)
        include_runtime = True
    elif len(args) <= 1:
        # Legacy one-argument form remains "skip this many projects" (default 96).
        start = int(args[0]) if args else 96
        end = len(projects)
        include_runtime = True
    elif len(args) == 2:
        # Explicit half-open range enables independent shards. Run the runtime project
        # separately with --runtime-only so it is linked only once.
        start = int(args[0])
        end = int(args[1])
        include_runtime = False
    else:
        print("Usage: python run_full_test.py [start [end]] | --runtime-only")
        sys.exit(2)
    start = max(0, min(start, len(projects)))
    end = max(start, min(end, len(projects)))
    selected = projects[start:end]
    passed = 0
    failed: list[str] = []
    for project in selected:
        if test_one(project):
            passed += 1
        else:
            failed.append(project)
    # 0.1运行库综合测试（viola_libs的.vla模块 + main.vla）
    if include_runtime:
        if test_one(os.path.join(BASE_DIR, "runtime_test_project")):
            passed += 1
        else:
            failed.append("runtime_test_project")
    print(f"\nTOTAL: {len(selected) + int(include_runtime)} "
          f"PASS: {passed} FAIL: {failed}")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
