# -*- coding: utf-8 -*-
"""负向测试运行器：编译negative_tests目录下的每个用例，断言编译以预期的方式失败。

每个用例文件以注释给出一行"// 期望报错：<消息片段>"（见各用例开头的说明），
本运行器据此检查编译输出中是否出现该片段。用例若**编译成功**即为失败——
负向用例记录的正是"应当被拒绝的写法"，编译器放行它属于回归。

用法：
    python run_negative_test.py [名称前缀]
    python run_negative_test.py --range <start> <end>
"""
import os
import re
import subprocess
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
NEGATIVE_DIR = os.path.join(BASE_DIR, "negative_tests")
COMPILER = os.path.join(BASE_DIR, "..", "src", "main.py")
VIOLA_LIBS = os.path.join(BASE_DIR, "..", "..", "viola_libs")
OUTPUT_ROOT = os.path.join(BASE_DIR, "test_compiled", "negative")
EXPECT_PATTERN = re.compile(r"//\s*期望报错：(.*)")
COMPILER_SRC_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "src"))
sys.path.insert(0, COMPILER_SRC_DIR)
from utils.compiler_fingerprint import (  # noqa: E402
    TEST_DEPENDENCY_FINGERPRINT_ENV, source_tree_fingerprint)


def expected_fragments(path: str) -> list[str]:
    """从用例源码中取出期望报错文本的若干片段（无该注释时返回空表，只断言编译失败）。

    注释里给出的是报错文本本身，其后可能跟括号补充说明；文本中的"..."表示取决于
    输入的省略部分（如函数名）。比对时按顺序查找各片段——报错可能在片段之后还有
    内容（如"is given twice"之后还有括号补充），故不要求整句相同。
    """
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            m = EXPECT_PATTERN.search(line)
            if m is not None:
                text: str = m.group(1).strip()
                for sep in ("（", "("):
                    if sep in text:
                        text = text.split(sep)[0]
                return [p.strip().rstrip(".") for p in text.split("...") if p.strip() != ""]
    return []


def matches_expected(fragments: list[str], output: str) -> bool:
    """按顺序在编译输出中查找各片段。"""
    position: int = 0
    for fragment in fragments:
        found: int = output.find(fragment, position)
        if found < 0:
            return False
        position = found + len(fragment)
    return True


def run_one(name: str) -> bool:
    src_path = os.path.join(NEGATIVE_DIR, name)
    package = os.path.splitext(name)[0]
    output_dir = os.path.join(OUTPUT_ROOT, package)
    env = dict(os.environ)
    env["VIOLA_HOME"] = VIOLA_LIBS + (";" if os.name == "nt" else ":") + env.get("VIOLA_HOME", "")
    library_roots = [item.strip() for item in
                     env["VIOLA_HOME"].split(";" if os.name == "nt" else ":") if item.strip()]
    # Each negative test is a forced cold compile in the same source directory. Freeze
    # the source-tree digest once in the parent instead of rehashing every negative .vla
    # file in every child process.
    env[TEST_DEPENDENCY_FINGERPRINT_ENV] = source_tree_fingerprint(
        [NEGATIVE_DIR, *library_roots])
    # 与上面的encoding="utf-8"配套：编译器（Python）默认按locale写管道，
    # 不强制UTF-8时中文报错文本会被UTF-8解码成乱码（见.ai_changes/0.1/205五.13）
    env["PYTHONIOENCODING"] = "utf-8"
    # 固定哈希种子（见.ai_changes/0.1/224二.12）：种子在解释器启动时决定，跑板进程内
    # 改os.environ对自身无效，只能这样传给编译器子进程；不固定时同一工程的两次
    # 编译可能生成不同的字节（敏感文件实测为refcount.vla.c），比对产物md5的
    # 用例因此不可复现
    env.setdefault("PYTHONHASHSEED", "0")
    if env["PYTHONHASHSEED"].strip().lower() == "random":
        env["PYTHONHASHSEED"] = "0"
    # 子进程输出固定按UTF-8解码：本机locale为GBK，而编译器的报错文本是UTF-8
    # （含源码行里的非BMP字符时子进程会发原始UTF-8字节），按locale解码会让读取
    # 线程抛UnicodeDecodeError、r.stderr变成None而崩溃（见.ai_changes/0.1/205五.13）
    try:
        r = subprocess.run(
            [sys.executable, COMPILER, "compile", NEGATIVE_DIR, f"-i={src_path}", f"-o={output_dir}",
             "-j=1", "--clear-cache", "--clear-output", "--clear-log"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900, env=env
        )
    except subprocess.TimeoutExpired:
        # 一个病态/过慢用例不应中止后续负向测试（与run_full_test的单工程超时口径一致）。
        print(f"FAIL(timeout) {package} (>900s)")
        return False
    output: str = r.stderr + r.stdout
    if r.returncode == 0 or "Critical error" not in output:
        print(f"FAIL {package}: 编译器未报错（负向用例应当被拒绝）")
        return False
    expected: list[str] = expected_fragments(src_path)
    if len(expected) > 0 and not matches_expected(expected, output):
        print(f"FAIL {package}: 报错内容与预期不符")
        print(f"    期望包含：{expected}")
        for line in output.split("\n"):
            if "rror" in line or "xception" in line:
                print(f"    实际：{line.strip()[:200]}")
                break
        return False
    print(f"PASS {package}")
    return True


def main() -> None:
    # 用例说明与报错文本都是中文：控制台默认编码（尤其Windows）无法输出它们
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    all_names: list[str] = sorted(
        f for f in os.listdir(NEGATIVE_DIR) if f.endswith(".vla"))
    if sys.argv[1:2] == ["--range"]:
        if len(sys.argv) != 4:
            print("Usage: python run_negative_test.py --range <start> <end>")
            sys.exit(2)
        try:
            start, end = int(sys.argv[2]), int(sys.argv[3])
        except ValueError:
            print("Range bounds must be integers")
            sys.exit(2)
        if start < 0 or end < start:
            print("Range must satisfy 0 <= start <= end")
            sys.exit(2)
        names: list[str] = all_names[start:end]
        print(f"Negative-test shard [{start}:{end}] of {len(all_names)}")
    else:
        if len(sys.argv) > 2:
            print("Usage: python run_negative_test.py [prefix] | --range <start> <end>")
            sys.exit(2)
        prefix: str = sys.argv[1] if len(sys.argv) == 2 else ""
        names = [name for name in all_names if name.startswith(prefix)]
    passed: int = 0
    failed: list[str] = []
    for name in names:
        if run_one(name):
            passed += 1
        else:
            failed.append(name)
    print(f"\nTOTAL: {len(names)} PASS: {passed} FAIL: {failed}")
    if len(failed) > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
