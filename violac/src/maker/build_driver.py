# -*- coding: utf-8 -*-
"""编译器build/run子命令：编译Viola->C，再与运行库一起链接为可执行文件（可选运行）。

用法：
    python violac/src/main.py build <项目目录或入口.vla> [-i=入口] [-o=输出目录]
                                    [-j=N] [--cc=命令] [--run]
    python violac/src/main.py run   <项目目录或入口.vla> [-i=入口] [-o=输出目录]
                                    [-j=N] [--cc=命令]

流程（与测试跑板 violac/whole_test/scratch_runner.py 同一口径）：
    1. violac compile：项目 -> C（清缓存/清输出/清日志的一次完整编译）；
    2. 运行库对象：由 maker.runtime_cache 提前编译并缓存（源文件或编译器/选项变了才重建，
       缓存目录viola_libs/build/，见viola_libs/build.py）；
    3. C编译器：生成的C + 运行库对象 + 平台链接库（POSIX为-lpthread/-lm；
       Windows hashmap随机key使用-lbcrypt）链接为<输出目录>/main（Windows为main.exe）；
       clang内核的C编译器另加
       -fbracket-depth=2048（见runtime_cache.clang_bracket_depth_flags）；
    4. run（或build --run）：运行可执行文件，并以它的退出码结束本进程。

说明：
    - VIOLA_HOME未设置时，main.py已把它指向仓库的viola_libs（见main.py的
      _default_viola_home）；本模块取VIOLA_HOME中第一个15个运行库源文件齐全的根
      定位C源文件，都不齐时退回仓库自带的viola_libs。
    - 入口未用-i给定时，取项目目录下的main.vla；没有main.vla且只有一个.vla文件时
      取该文件；有多个.vla文件时报错要求显式指定。
    - C编译器命令取自--cc=，未给出时按VIOLA_CC/gcc取（见runtime_cache.default_cc_cmd）。
"""
import os
import shlex
import subprocess
import sys
from typing import NoReturn

from maker.runtime_cache import (
    LINK_LIB_FLAGS,
    RUNTIME_SOURCES,
    compile_flags,
    default_cc_cmd,
    ensure_runtime_objects,
    use_utf8_streams,
)

# violac/src（本模块在violac/src/maker下；realpath使符号链接启动也定位正确）
_SRC_DIR: str = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
# 编译器入口：build/run通过子进程调用它完成Viola->C（与直接跑compile完全同一条路径）
_MAIN_PY: str = os.path.join(_SRC_DIR, "main.py")
# 仓库根目录（回退用的viola_libs在这里）
_REPO_ROOT: str = os.path.dirname(os.path.dirname(_SRC_DIR))

BUILD_HELP: str = """
Build commands (compile a Viola project to C, then link it with the runtime library):
    build                           Compile a project to C and link it to an executable.
    run                             Same as build, but run the executable afterwards.
        Options and arguments:
            <argument>              Project dir or entry .vla file (default: current dir).
            -i                      Entry .vla file. Default: <project>/main.vla, or the
                                    only .vla file in the project dir.
            -j                      Number of threads for the viola->C stage.
            -o                      Output dir for the generated C and the executable
                                    (default: <project>/viola-compiled).
            --cc                    C compiler command (default: $VIOLA_CC, then gcc);
                                    e.g. --cc="zig cc".
            --run                   (build only) Run the executable after a successful build.
    Both commands do a clean compile (workspace cache/output/log cleared). Runtime C files
    are precompiled and cached by viola_libs/build.py (see that script for --print-link-args
    and cache details).
"""


def _fail(message: str) -> NoReturn:
    """报错并以非零码结束（与编译器的Source file not found同一风格：直接写stderr）。"""
    print(message, file=sys.stderr)
    sys.exit(1)


def print_build_help() -> None:
    """打印build/run子命令的帮助（main.py在-h/help/无参数时追加打印）。"""
    print(BUILD_HELP)


def _fallback_libs_dir() -> str:
    """仓库自带的运行库目录（VIOLA_HOME不可用时的回退）。"""
    return os.path.join(_REPO_ROOT, "viola_libs")


def _has_all_sources(root: str) -> bool:
    """该根目录是否齐全地含有15个运行库C源文件。"""
    return all(os.path.isfile(os.path.join(root, src)) for src in RUNTIME_SOURCES)


def resolve_libs_dir() -> str:
    """定位运行库根目录。

    取VIOLA_HOME各项（Windows以';'、其它平台以':'分隔）中第一个源文件齐全的根；
    都不齐全时退回仓库自带的viola_libs（编译阶段需要与编译器用的同一份运行库
    头文件/源文件，VIOLA_HOME正是编译器找模块的根）。
    """
    home: str = os.environ.get("VIOLA_HOME", "")
    for root in home.split(";" if os.name == "nt" else ":"):
        root = root.strip()
        if root and _has_all_sources(root):
            return os.path.abspath(root)
    return _fallback_libs_dir()


def _resolve_entry(project_dir: str, given: str) -> str:
    """解析入口.vla文件路径（-i的值，或项目目录里的默认入口）。"""
    if given:
        # -i按cwd解析（与compile一致）；找不到时再试项目目录下（便于
        # `build 项目 -i=入口.vla`这类相对入口名的写法）
        if os.path.isfile(given):
            return os.path.abspath(given)
        candidate: str = os.path.join(project_dir, given)
        if os.path.isfile(candidate):
            return candidate
        _fail(f"Source file not found: {given}")
    default_entry: str = os.path.join(project_dir, "main.vla")
    if os.path.isfile(default_entry):
        return default_entry
    try:
        candidates: list[str] = sorted(name for name in os.listdir(project_dir)
                                       if name.endswith(".vla") and not name.startswith("__"))
    except OSError:
        candidates = []
    if len(candidates) == 1:
        return os.path.join(project_dir, candidates[0])
    if not candidates:
        _fail(f"项目目录下没有.vla源文件: {project_dir}")
    _fail(f"项目目录下有多个.vla文件，请用-i=指定入口: {', '.join(candidates)}")


def _collect_c_sources(output_dir: str) -> list[str]:
    """收集输出目录里全部生成的.c文件（__main__.c与各模块的.c）。"""
    sources: list[str] = []
    for root, _, files in os.walk(output_dir):
        for name in files:
            if name.endswith(".c"):
                sources.append(os.path.join(root, name))
    return sources


def _parse_cc(value: str) -> list[str]:
    """解析--cc=的值；未给出（或为裸--cc）时按VIOLA_CC/gcc取。"""
    if value in ("", "true"):
        if value == "true":
            _fail('--cc需要一个值，例如 --cc="zig cc"')
        return default_cc_cmd()
    command: list[str] = shlex.split(value)
    if not command:
        _fail('--cc的值不能为空，例如 --cc="zig cc"')
    return command


def run_build(args: list[str], kwargs: dict[str, str], *, run_after: bool) -> None:
    """执行build/run子命令（main.py的唯一调用点）。

    :param args: 子命令后的位置参数（args[0]为项目目录或入口.vla；缺省为当前目录）。
    :param kwargs: main.py解析出的关键字参数（i/o/j/cc/run）。
    :param run_after: run子命令（或build --run）时为True：链接后运行可执行文件。
    """
    # 输出重定向到文件/管道时消息按UTF-8写（本进程与下面的编译器子进程一致，
    # 见.ai_changes/0.1/205五.13）
    use_utf8_streams()
    run_after = run_after or kwargs.get("run", "") == "true"
    target: str = args[0] if args else "."
    if target == "true":
        _fail("build/run需要项目目录作为参数（用法见 violac help 的Build commands一节）")
    entry_given: str = kwargs.get("i", "")
    if entry_given == "true":
        _fail('`-i`需要一个值，例如 -i=hello_world.vla')
    if os.path.isfile(target) and target.endswith(".vla"):
        # 直接给入口文件：项目目录取其所在目录（-i仍可覆盖入口）
        project_dir: str = os.path.abspath(os.path.dirname(target))
        if not entry_given:
            entry_given = os.path.abspath(target)
    else:
        project_dir = os.path.abspath(target)
    if not os.path.isdir(project_dir):
        _fail(f"项目目录不存在: {project_dir}")
    entry: str = _resolve_entry(project_dir, entry_given)
    # -o未给出时的默认目录由这里算（_set_default对build/run不注入o，见main.py）
    output_dir: str = os.path.abspath(kwargs.get("o") or
                                      os.path.join(project_dir, "viola-compiled"))
    jobs: str = kwargs.get("j", "1")
    if not jobs.isdecimal():
        _fail(f"-j应为整数: {jobs!r}")
    cc_cmd: list[str] = _parse_cc(kwargs.get("cc", ""))
    flags: list[str] = compile_flags(cc_cmd)
    libs_dir: str = resolve_libs_dir()

    # 1. viola -> C（子进程跑compile，与用户直接调用是完全同一条路径；输出流直接
    #    接到本进程，编译错误原样可见）
    print(f"[build] 编译Viola->C: {entry} -> {output_dir}", flush=True)
    compile_command: list[str] = [
        sys.executable, _MAIN_PY, "compile", project_dir,
        f"-i={entry}", f"-o={output_dir}", f"-j={jobs}",
        "--clear-cache", "--clear-output", "--clear-log",
    ]
    env: dict = dict(os.environ)
    env.setdefault("VIOLA_HOME", libs_dir)   # 直接调用本模块（不经main.py）时也开箱即用
    env["PYTHONIOENCODING"] = "utf-8"        # 子进程输出与本进程的UTF-8流一致
    try:
        result = subprocess.run(compile_command, env=env)
    except OSError as error:
        _fail(f"无法启动编译器 {sys.executable}: {error}")
    if result.returncode != 0:
        print(f"violac编译失败（退出码{result.returncode}）", file=sys.stderr)
        sys.exit(result.returncode or 1)

    sources: list[str] = sorted(_collect_c_sources(output_dir))
    if not sources:
        _fail(f"编译成功但输出目录里没有生成的C文件: {output_dir}")

    # 2. 运行库对象（提前编译并缓存；源或C编译器/选项变化才会重建）
    try:
        runtime_objects: list[str] = ensure_runtime_objects(
            libs_dir, cc_cmd, flags, progress=lambda message: print(message, flush=True))
    except RuntimeError as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)

    # 3. C编译链接（-I<输出目录>：生成的头文件以"viola/io.vla.h"形式互相包含）
    executable: str = os.path.join(output_dir, "main.exe" if os.name == "nt" else "main")
    include_dir: str = os.path.join(libs_dir, "viola")
    link_command: list[str] = [
        *cc_cmd, *flags,
        f"-I{include_dir}",
        f"-I{output_dir}",
        f"-include{os.path.join(include_dir, 'runtime.h')}",
        "-o", executable,
        *sources, *runtime_objects, *LINK_LIB_FLAGS,
    ]
    print(f"[build] 链接: {len(sources)} 个生成的C文件 + {len(runtime_objects)} 个运行库对象"
          f" -> {executable}", flush=True)
    try:
        result = subprocess.run(link_command)
    except FileNotFoundError:
        _fail(f"找不到C编译器 {cc_cmd[0]!r}（用--cc=或环境变量VIOLA_CC指定，"
              f"如 VIOLA_CC=\"zig cc\"）")
    except OSError as error:
        _fail(f"无法启动C编译器: {error}")
    if result.returncode != 0:
        print(f"C编译/链接失败（退出码{result.returncode}）", file=sys.stderr)
        sys.exit(result.returncode or 1)
    print(f"构建成功: {executable}", flush=True)

    # 4. 可选运行（输出流直连；以程序退出码结束本进程）
    if not run_after:
        return
    print("=== 运行输出 ===", flush=True)
    result = subprocess.run([executable], cwd=output_dir)
    print(f"=== 退出码: {result.returncode} ===")
    sys.exit(result.returncode)
