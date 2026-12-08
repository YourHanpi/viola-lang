# -*- coding: utf-8 -*-
"""运行库（viola_libs的C源文件）的预编译与对象缓存。

这是"提前编译运行库、需要时直接链接"的唯一实现，供两处共用：
    - viola_libs/build.py：命令行入口（预编译到 viola_libs/build/ 缓存）；
    - violac/src/maker/build_driver.py：编译器的 build/run 子命令（链接时取这里的对象）。

缓存口径：缓存键 = 各运行库C源文件的内容哈希 + C编译器命令 + 编译flags
（另含一个缓存格式版本号，改布局时递增）。源文件或编译器/选项变了键就变；
命中时一个C编译进程都不起。缓存目录为 viola_libs/build/<键前16位>/，
对象文件名为源相对路径（"/"换成"_"）加".o"。

并发：对象与manifest都先写临时文件再改名发布，且同一键下已存在的对象其内容
必然与本次相同（内容是键的一部分），故多个进程同时构建同一键也不会读到半成品、
不会互相破坏（对比.ai_changes/0.1/205四.6一类"并发写同一批.o"的事故）。
"""
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Optional

# 运行库的15个C源文件（相对viola_libs目录）。与violac/whole_test/run_full_test.py
# 的RUNTIME_SOURCES是同一份清单——运行库增删C文件时两处都要改（跑板那份由测试
# 会话维护，本模块这份由构建工具链维护）。
RUNTIME_SOURCES: list[str] = [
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
    # 原生函数的异步包装（由build_tools/lib_tools/gen_async_wrappers.py生成，
    # 见.ai_changes/0.1/106；run_full_test.py的清单同）
    os.path.join("viola", "native_async.c"),
    os.path.join("viola", "os.c"),
    os.path.join("viola", "os", "path.c"),
    os.path.join("viola", "stat.c"),
]
# 与whole_test的GCC_FLAGS同一口径。Linux的getrandom原型由glibc特性宏控制；
# -include runtime.h会先处理系统头，故在命令行、强制头之前定义_GNU_SOURCE。
LINUX_RANDOM_SOURCE_FLAGS: list[str] = (
    ["-D_GNU_SOURCE"] if sys.platform.startswith("linux") else [])
BASE_CC_FLAGS: list[str] = [
    *LINUX_RANDOM_SOURCE_FLAGS, "-std=gnu99", "-Wall", "-Wextra", "-O2"]
# POSIX上数学库（libm）需要显式链接：生成的C用到remainder等函数，glibc把libm
# 单独成库（Windows的CRT内含），不加-lm时链接期报"undefined reference to
# `remainder'"（WSL实测，见.ai_changes/0.1/213二.15）。
LIBM_FLAGS: list[str] = [] if os.name == "nt" else ["-lm"]
# 链接运行库时需要的库参数（对象文件之外的部分）：Windows的hashmap C helper
# 使用BCryptGenRandom，故显式链接bcrypt；POSIX使用pthread_once与系统随机接口。
WINDOWS_CRYPTO_FLAGS: list[str] = ["-lbcrypt"] if os.name == "nt" else []
LINK_LIB_FLAGS: list[str] = ["-lpthread", *WINDOWS_CRYPTO_FLAGS, *LIBM_FLAGS]
# 缓存布局版本：改目录结构/对象命名/编译命令行口径时递增，使旧缓存自动作废
CACHE_FORMAT: int = 1
CACHE_DIR_NAME: str = "build"
KEY_LENGTH: int = 16
MANIFEST_NAME: str = "manifest.json"

# C编译器子进程输出的解码：C编译器诊断是UTF-8（见run_full_test.py的说明），
# 按locale(GBK)解码会把含CJK的报错变成乱码或抛UnicodeDecodeError
_SUBPROCESS_KWARGS: dict = {"text": True, "encoding": "utf-8", "errors": "replace"}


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


def default_cc_cmd() -> list[str]:
    """C编译器命令：环境变量VIOLA_CC优先（如"zig cc"），未设置/为空时用gcc。

    与whole_test跑板的CC_CMD同一口径；build/run的`--cc=`在调用处覆盖它
    （此时不经过本函数，见build_driver._parse_cc）。
    """
    command: list[str] = shlex.split(os.environ.get("VIOLA_CC", ""))
    return command or ["gcc"]


def compile_flags(cc_cmd: list[str]) -> list[str]:
    """运行库C文件的编译选项（与whole_test跑板同一口径）。"""
    return [*BASE_CC_FLAGS, *clang_bracket_depth_flags(cc_cmd)]


def cache_root(libs_dir: str) -> str:
    """缓存根目录：<libs_dir>/build（已在.gitignore中忽略）。"""
    return os.path.join(os.path.abspath(libs_dir), CACHE_DIR_NAME)


def use_utf8_streams() -> None:
    """把本进程stdout/stderr固定为UTF-8+errors="replace"（见.ai_changes/0.1/205五.13）。

    输出重定向到文件/管道时Python按locale(GBK)写，含CJK的消息在UTF-8工具里是乱码；
    与测试跑板（run_full_test.use_utf8_streams）同一做法。被替换过的流（如测试里的
    StringIO）跳过。
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def _object_name(src: str) -> str:
    """对象文件名：源相对路径把斜杠换成下划线再加".o"（如vio_a_runtime.c.o）。"""
    return src.replace("\\", "_").replace("/", "_") + ".o"


def _cache_key(libs_dir: str, cc_cmd: list[str], flags: list[str]) -> str:
    """缓存键：源内容哈希 + 编译器命令 + 编译flags + 缓存格式版本。"""
    digest = hashlib.sha256()
    digest.update(f"viola-runtime-objects-v{CACHE_FORMAT}\0".encode("utf-8"))
    digest.update("\0".join(cc_cmd).encode("utf-8"))
    digest.update(b"\0")
    digest.update("\0".join(flags).encode("utf-8"))
    for src in RUNTIME_SOURCES:
        digest.update(b"\0")
        digest.update(src.encode("utf-8"))
        digest.update(b"\0")
        with open(os.path.join(libs_dir, src), "rb") as source_file:
            for chunk in iter(lambda: source_file.read(1 << 20), b""):
                digest.update(chunk)
    return digest.hexdigest()[:KEY_LENGTH]


def _manifest_matches(directory: str, key: str) -> bool:
    """该缓存目录是否已完整构建：manifest齐全、键一致、全部对象都在且非空。"""
    try:
        with open(os.path.join(directory, MANIFEST_NAME), "r", encoding="utf-8") as manifest_file:
            manifest = json.load(manifest_file)
    except (OSError, ValueError):
        return False
    if not isinstance(manifest, dict):
        return False
    if manifest.get("format") != CACHE_FORMAT or manifest.get("key") != key:
        return False
    names = [_object_name(src) for src in RUNTIME_SOURCES]
    if manifest.get("objects") != names:
        return False
    for name in names:
        try:
            if os.path.getsize(os.path.join(directory, name)) <= 0:
                return False
        except OSError:
            return False
    return True


def _compile_one(libs_dir: str, src: str, cc_cmd: list[str], flags: list[str],
                 directory: str) -> Optional[str]:
    """编译单个运行库源文件（原子发布）；成功返回None，失败返回错误文本。

    已存在且非空的对象直接复用：同一缓存键下，对象的输入（源内容/编译器/选项）
    必然与本次相同，故内容一致——这也让并发构建同一键的进程互不干扰。
    """
    obj_path: str = os.path.join(directory, _object_name(src))
    try:
        if os.path.getsize(obj_path) > 0:
            return None
    except OSError:
        pass
    include_dir: str = os.path.join(libs_dir, "viola")
    temp_path: str = f"{obj_path}.tmp{os.getpid()}_{threading.get_ident()}"
    command: list[str] = [
        *cc_cmd, *flags, "-c",
        f"-I{include_dir}",
        f"-include{os.path.join(include_dir, 'runtime.h')}",
        "-o", temp_path,
        os.path.join(libs_dir, src),
    ]
    try:
        result = subprocess.run(command, capture_output=True, **_SUBPROCESS_KWARGS)
    except FileNotFoundError:
        return (f"找不到C编译器 {cc_cmd[0]!r}（可用环境变量VIOLA_CC指定别的C编译器，"
                f"如 VIOLA_CC=\"zig cc\"）")
    except OSError as error:
        return f"无法启动C编译器: {error}"
    if result.returncode != 0:
        try:
            os.remove(temp_path)
        except OSError:
            pass
        return (f"运行库编译失败: {src}\n命令: {shlex.join(command)}\n"
                f"{result.stderr[-4000:]}")
    # 原子发布。Windows下若另一进程正持有该对象文件（并发的同键构建在链接），
    # 覆盖会短暂失败：重试几次，仍失败则采用对方已发布的对象（输入相同、内容一致）
    for attempt in range(5):
        try:
            os.replace(temp_path, obj_path)
            return None
        except OSError as error:
            if attempt < 4:
                time.sleep(0.2)
    try:
        if os.path.getsize(obj_path) > 0:
            os.remove(temp_path)
            return None
    except OSError:
        pass
    return f"发布对象失败: {src}: {error}"


def ensure_runtime_objects(libs_dir: str, cc_cmd: Optional[list[str]] = None,
                           flags: Optional[list[str]] = None, *, force: bool = False,
                           jobs: Optional[int] = None,
                           progress: Optional[Callable[[str], None]] = None) -> list[str]:
    """确保运行库已编译为对象文件，返回对象路径列表（RUNTIME_SOURCES顺序）。

     :param libs_dir: viola_libs目录（含viola/runtime.c等15个源文件）。
    :param cc_cmd: C编译器命令；默认按VIOLA_CC/gcc取（见default_cc_cmd）。
    :param flags: 编译选项；默认按cc_cmd算（见compile_flags）。
    :param force: 忽略缓存强制重建（删掉该键的缓存目录后重编）。
    :param jobs: 并行编译的对象数；默认CPU核数与源文件数取小。
    :param progress: 进度消息回调（str->None）；默认打印到stderr。
    :return: 对象文件绝对路径列表。
    :raises RuntimeError: 源文件缺失或C编译失败（消息含编译器stderr尾部）。
    """
    libs_dir = os.path.abspath(libs_dir)
    cc_cmd = list(cc_cmd) if cc_cmd else default_cc_cmd()
    flags = list(flags) if flags is not None else compile_flags(cc_cmd)
    say: Callable[[str], None] = progress if progress is not None else (
        lambda message: print(message, file=sys.stderr))
    missing: list[str] = [src for src in RUNTIME_SOURCES
                          if not os.path.isfile(os.path.join(libs_dir, src))]
    if missing:
        raise RuntimeError(f"运行库源文件缺失（{libs_dir}）: {', '.join(missing)}")
    key: str = _cache_key(libs_dir, cc_cmd, flags)
    directory: str = os.path.join(cache_root(libs_dir), key)
    objects: list[str] = [os.path.join(directory, _object_name(src)) for src in RUNTIME_SOURCES]
    if force:
        shutil.rmtree(directory, ignore_errors=True)
    if _manifest_matches(directory, key):
        say(f"[运行库] 缓存命中 {key}（{len(RUNTIME_SOURCES)} 个对象），跳过C编译")
        return objects
    os.makedirs(directory, exist_ok=True)
    say(f"[运行库] 编译 {len(RUNTIME_SOURCES)} 个C源文件 -> {directory}")
    worker_count: int = jobs if jobs and jobs > 0 else min(os.cpu_count() or 1,
                                                          len(RUNTIME_SOURCES))
    errors: list[str] = []
    with ThreadPoolExecutor(max_workers=worker_count) as pool:
        for message in pool.map(
                lambda src: _compile_one(libs_dir, src, cc_cmd, flags, directory),
                RUNTIME_SOURCES):
            if message is not None:
                errors.append(message)
    if errors:
        # 同一失败（如编译器不存在）会按源文件数重复：去重后报，避免刷屏
        raise RuntimeError("\n".join(dict.fromkeys(errors)))
    manifest: dict = {
        "format": CACHE_FORMAT,
        "key": key,
        "cc": cc_cmd,
        "flags": flags,
        "objects": [_object_name(src) for src in RUNTIME_SOURCES],
    }
    manifest_path: str = os.path.join(directory, MANIFEST_NAME)
    temp_manifest: str = f"{manifest_path}.tmp{os.getpid()}"
    with open(temp_manifest, "w", encoding="utf-8") as manifest_file:
        json.dump(manifest, manifest_file, ensure_ascii=False, indent=2)
        manifest_file.write("\n")
    try:
        os.replace(temp_manifest, manifest_path)
    except OSError as error:
        # 覆盖被占住（并发的同键构建）时，对方写好的等价manifest即可用；
        # 确实还没有可用manifest才是错误
        if not _manifest_matches(directory, key):
            raise RuntimeError(f"发布运行库缓存manifest失败: {error}") from error
    try:
        os.remove(temp_manifest)
    except OSError:
        pass
    say(f"[运行库] 构建完成 {key}（{len(RUNTIME_SOURCES)} 个对象）")
    return objects


def link_args(libs_dir: str, cc_cmd: Optional[list[str]] = None,
              flags: Optional[list[str]] = None, *, force: bool = False,
              jobs: Optional[int] = None,
              progress: Optional[Callable[[str], None]] = None) -> list[str]:
    """返回链接所需的完整附加参数：运行库对象与平台所需的链接库。

    顺序即链接命令里的顺序（对象在前、库在后）；调用方另需自行加
    `-I<libs_dir>/viola`、`-I<生成C所在目录>`、`-include <libs_dir>/viola/runtime.h`。
    """
    objects: list[str] = ensure_runtime_objects(libs_dir, cc_cmd, flags, force=force,
                                                jobs=jobs, progress=progress)
    return [*objects, *LINK_LIB_FLAGS]


def _parse_jobs(value: str) -> Optional[int]:
    """解析--jobs的值；非法时打印错误并返回None。"""
    try:
        jobs: int = int(value)
    except ValueError:
        print(f"--jobs的值应为正整数: {value!r}", file=sys.stderr)
        return None
    if jobs <= 0:
        print(f"--jobs的值应为正整数: {value!r}", file=sys.stderr)
        return None
    return jobs


def main(argv: list[str], libs_dir: str) -> int:
    """viola_libs/build.py的命令行实现（用法见该脚本的docstring），返回退出码。

    :param argv: 命令行参数（不含脚本名）。
    :param libs_dir: 运行库根目录（build.py按自身位置给出）。
    """
    use_utf8_streams()
    clean: bool = False
    force: bool = False
    print_args: bool = False
    cc_value: Optional[str] = None
    jobs: Optional[int] = None
    for arg in argv:
        if arg == "--clean":
            clean = True
        elif arg == "--force":
            force = True
        elif arg in ("--print-link-args", "--print-args"):
            print_args = True
        elif arg.startswith("--cc="):
            cc_value = arg[len("--cc="):]
        elif arg.startswith("--jobs="):
            jobs = _parse_jobs(arg[len("--jobs="):])
            if jobs is None:
                return 2
        elif arg.startswith("-j="):
            jobs = _parse_jobs(arg[3:])
            if jobs is None:
                return 2
        else:
            print(f"未知参数: {arg}（用 -h 查看用法）", file=sys.stderr)
            return 2
    if clean:
        directory: str = cache_root(libs_dir)
        shutil.rmtree(directory, ignore_errors=True)
        print(f"[运行库] 已删除缓存目录: {directory}")
        return 0
    cc_cmd: Optional[list[str]] = None
    if cc_value is not None:
        parsed: list[str] = shlex.split(cc_value)
        if not parsed:
            print("--cc的值不能为空（例如 --cc=\"zig cc\"）", file=sys.stderr)
            return 2
        cc_cmd = parsed
    # --print-link-args时stdout只放参数（供命令替换/脚本消费），进度信息走stderr
    progress: Callable[[str], None] = ((lambda message: print(message, file=sys.stderr))
                                       if print_args else (lambda message: print(message, flush=True)))
    try:
        args: list[str] = link_args(libs_dir, cc_cmd, None, force=force, jobs=jobs,
                                    progress=progress)
    except RuntimeError as error:
        print(str(error), file=sys.stderr)
        return 1
    if print_args:
        for arg in args:
            print(arg)
    return 0
