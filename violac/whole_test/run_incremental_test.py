# -*- coding: utf-8 -*-
"""增量编译回归测试：对同一个工程连续编译两次，第二次不带--clear-cache。

增量编译（第一次编译后不清理缓存与产物，直接再编译一次）是日常开发的常规
路径：此时已是最新的模块被整块跳过，而__main__.c每次编译都要重新生成。
跳过模块若只是"不编译"，它本应登记的项就全部丢失——模块级初始化（静态属性、
虚函数表）不再执行、它发起的泛型实例化不再生成、它注册的复合类型不再有实现
（见.ai_changes/0.1/200二.7）。本运行器断言第二次编译：

    1. 编译成功，且helper.vla的模块记录成功重放后确实被跳过；
    2. __main__.c仍引入每个模块的头文件、仍调用每个模块的$__global__；
    3. 编译链接后程序运行成功，且输出与第一次编译完全相同。

第2项是链接与运行本身覆盖不到的：__main__.c丢掉某个模块的$__global__调用时，
C编译器只按隐式声明处理（gcc仅告警），程序照常链接，只是模块级初始化没跑。

与run_negative_test.py同样是独立运行器：增量编译要"连续两次编译同一工程、
第二次不清缓存"，而run_full_test.py对每个工程都带--clear-cache，无法表达。

用法：
    python run_incremental_test.py [-j=<线程数>] [--show]
"""
import os
import subprocess
import sys

# 链接方式与run_full_test.py一致：生成的C文件与运行库一起交给C编译器
from run_full_test import RUNTIME_SOURCES, GCC_FLAGS, CC_CMD, get_c_sources, LINK_LIB_FLAGS

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.join(BASE_DIR, "incremental_test_project")
OUTPUT_DIR = os.path.join(BASE_DIR, "test_compiled", "incremental", "incremental_test_project")
COMPILER = os.path.join(BASE_DIR, "..", "src", "main.py")
VIOLA_LIBS = os.path.join(BASE_DIR, "..", "..", "viola_libs")

EXE_NAME = "main.exe" if os.name == "nt" else "main"


def compile_once(clear_cache: bool, jobs: int) -> tuple[bool, str]:
    """编译测试工程一次，返回是否成功与编译输出（含日志）。

    第二次编译（clear_cache为False）不清缓存也不清产物目录：已是最新的模块
    因此被跳过（这正是本测试要走的路径）。
    """
    env = dict(os.environ)
    env["VIOLA_HOME"] = VIOLA_LIBS + (";" if os.name == "nt" else ":") + env.get("VIOLA_HOME", "")
    # 生成的产物受PYTHONHASHSEED影响（见.ai_changes/0.1/224二.12）：跑板统一固定，
    # 使同一工程两次编译逐字节一致；用户环境不需要设置
    env.setdefault("PYTHONHASHSEED", "0")
    if env["PYTHONHASHSEED"].strip().lower() == "random":
        env["PYTHONHASHSEED"] = "0"
    main_file = os.path.join(PROJECT_DIR, "main.vla")
    cmd = [sys.executable, COMPILER, "compile", PROJECT_DIR, f"-i={main_file}",
           f"-o={OUTPUT_DIR}", f"-j={jobs}", "--clear-log"]
    if clear_cache:
        cmd += ["--clear-cache", "--clear-output"]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800, env=env)
    output: str = (r.stderr or "") + (r.stdout or "")
    return r.returncode == 0 and "Critical error" not in output, output


def link_and_run() -> tuple[bool, str, str]:
    """把生成产物与运行库编译链接为可执行文件并运行，返回是否成功、输出、说明。

    以输出目录为工作目录运行：测试产生的相对路径文件落在输出目录内，
    不在仓库根目录留下test_output*.txt（与run_full_test.py一致）。
    """
    sources: list[str] = get_c_sources(OUTPUT_DIR)
    sources.extend(os.path.join(VIOLA_LIBS, s) for s in RUNTIME_SOURCES)
    exe = os.path.join(OUTPUT_DIR, EXE_NAME)
    r = subprocess.run(
        [*CC_CMD, *GCC_FLAGS, f"-I{os.path.join(VIOLA_LIBS, 'viola')}", f"-I{OUTPUT_DIR}",
         f"-include{os.path.join(VIOLA_LIBS, 'viola', 'runtime.h')}",
         "-o", exe, *sources, *LINK_LIB_FLAGS],
        capture_output=True, text=True, timeout=600
    )
    if r.returncode != 0:
        return False, "", f"C编译器链接失败：\n{r.stderr[-2000:]}"
    try:
        r = subprocess.run([exe], capture_output=True, text=True, timeout=60, cwd=OUTPUT_DIR)
    except subprocess.TimeoutExpired:
        return False, "", "程序运行超时"
    return r.returncode == 0, r.stdout, f"程序退出码{rc_text(r.returncode)}：\n{(r.stderr or r.stdout)[-2000:]}"


def rc_text(returncode: int) -> str:
    """把退出码写成断言消息里的文本。"""
    return f"为{returncode}（非零）" if returncode != 0 else "为0"


def main_calls_module(module_name: str) -> bool:
    """主入口文件是否调用该模块的全局初始化函数。"""
    with open(os.path.join(OUTPUT_DIR, "__main__.c"), "r", encoding="utf-8") as f:
        text = f.read()
    return f"{module_name}$__global__(listener);" in text


def main_includes_module(module_name: str, header: str) -> bool:
    """主入口文件是否引入该模块的头文件。"""
    with open(os.path.join(OUTPUT_DIR, "__main__.c"), "r", encoding="utf-8") as f:
        text = f.read()
    return f'#include "{header}"' in text


def generated_modules() -> list[tuple[str, str]]:
    """列出产物目录中的模块，返回（模块名，头文件相对路径）表。

    模块名是模块的C名（路径分隔符换成$，如viola/os.vla.h对应viola$os），
    主入口文件按它调用$__global__、按相对路径引入头文件。
    """
    modules: list[tuple[str, str]] = []
    for root, _, files in os.walk(OUTPUT_DIR):
        for name in sorted(files):
            if not name.endswith(".vla.h"):
                continue
            relpath: str = os.path.relpath(os.path.join(root, name), OUTPUT_DIR).replace(os.sep, "/")
            modules.append((relpath[:-len(".vla.h")].replace("/", "$"), relpath))
    return sorted(modules)


def main() -> None:
    jobs: int = 4
    show: bool = False
    for arg in sys.argv[1:]:
        if arg.startswith("-j="):
            jobs = int(arg[len("-j="):])
        elif arg == "--show":
            show = True
    # 1. 第一次编译：清缓存与产物，全部模块真正编译
    ok, output = compile_once(clear_cache=True, jobs=jobs)
    if show:
        print(output[-4000:])
    if not ok:
        print("FAIL(compile1) 第一次编译失败")
        print(output[-4000:])
        sys.exit(1)
    ok, stdout1, message = link_and_run()
    if not ok:
        print("FAIL(run1) 第一次编译的产物无法运行")
        print(message)
        sys.exit(1)
    # 2. 第二次编译：不清缓存，已是最新的模块被跳过
    ok, output = compile_once(clear_cache=False, jobs=jobs)
    if show:
        print(output[-4000:])
    if not ok:
        print("FAIL(compile2) 第二次编译失败")
        print(output[-4000:])
        sys.exit(1)
    modules: list[tuple[str, str]] = generated_modules()
    skipped: list[str] = [line.strip() for line in output.split("\n") if "Skipped: " in line]
    if len(skipped) == 0:
        print("FAIL(compile2) 第二次编译没有跳过任何模块（增量路径未被走到）")
        print(output[-4000:])
        sys.exit(1)
    # helper.vla owns the module-level initializer and cross-module generic/tuple
    # registrations under test. A skip message from some unrelated runtime module is
    # insufficient evidence that this workspace module took the incremental path.
    helper_path = os.path.normcase(os.path.abspath(os.path.join(PROJECT_DIR, "helper.vla")))

    def logged_source_paths(marker: str) -> set[str]:
        return {
            os.path.normcase(os.path.abspath(line.split(marker, 1)[1].strip()))
            for line in output.splitlines() if marker in line
        }

    if helper_path not in logged_source_paths("Skipped: "):
        print("FAIL(compile2) helper.vla没有成功跳过（或模块记录重放失败后重新编译）")
        print(output[-4000:])
        sys.exit(1)
    if helper_path in logged_source_paths("Successfully compiled: "):
        print("FAIL(compile2) helper.vla同时出现成功跳过和重新编译")
        print(output[-4000:])
        sys.exit(1)
    # 3. 被跳过的模块也要留在主入口文件里：否则模块级初始化不执行
    for module, header in modules:
        if not main_calls_module(module):
            print(f"FAIL(compile2) __main__.c未调用被跳过模块的全局初始化：{module}$__global__")
            sys.exit(1)
        if not main_includes_module(module, header):
            print(f"FAIL(compile2) __main__.c未引入被跳过模块的头文件：{header}")
            sys.exit(1)
    # 4. 第二次编译的产物同样要能链接、运行，且行为与第一次一致
    ok, stdout2, message = link_and_run()
    if not ok:
        print("FAIL(run2) 第二次编译的产物无法运行")
        print(message)
        sys.exit(1)
    if stdout1 != stdout2:
        print("FAIL(run2) 第二次编译的产物输出与第一次不同")
        print(f"    第一次：{stdout1!r}")
        print(f"    第二次：{stdout2!r}")
        sys.exit(1)
    print(f"PASS 增量编译：跳过{len(skipped)}个模块，产物运行输出与第一次相同")
    print(stdout2.strip())


if __name__ == "__main__":
    main()
