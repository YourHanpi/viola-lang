# -*- coding: utf-8 -*-
import os
import shutil
import subprocess
import sys

from platform_marker import write_platform_marker


def generate_project(count: int) -> None:
    runner_dir = "template_runner"
    if os.path.exists("./template_projects"):
        shutil.rmtree("./template_projects")
    os.mkdir("./template_projects")
    # 固定生成器子进程的哈希种子（见.ai_changes/0.1/224二.12）：模板里若有取决于
    # set/dict迭代顺序的文本，两次生成出的源码工程就会不同。种子在解释器启动时
    # 决定，只能在派生处传下去。
    env = dict(os.environ)
    env.setdefault("PYTHONHASHSEED", "0")
    if env["PYTHONHASHSEED"].strip().lower() == "random":
        env["PYTHONHASHSEED"] = "0"
    failed: list[str] = []
    for name in sorted(os.listdir(runner_dir)):
        if not name.endswith(".py"):
            # __pycache__等目录不可执行（原先会被当成runner逐个报
            # "can't find '__main__' module"，8条噪声）
            continue
        for i in range(count):
            # 用sys.executable而不是字面量"python"：WSL只有python3命令，
            # 硬编码"python"会在WSL报FileNotFoundError（见.ai_changes/0.1/269五·269-D3）
            result = subprocess.run([sys.executable, os.path.join(runner_dir, name), str(i)], env=env)
            if result.returncode != 0:
                failed.append(f"{name}[{i}]")
    if failed:
        raise SystemExit(f"template generation failed: {failed}")
    # stdlib_hunt/stdlib_edge/regress267 and other runners can encode host-specific
    # expectations; run_full_test refuses stale output from another platform.
    write_platform_marker("./template_projects")


def main() -> None:
    if len(sys.argv) == 1:
        generate_project(8)
    elif len(sys.argv) == 2:
        generate_project(int(sys.argv[1]))
    else:
        print("Usage: python generate_test.py <count>")


if __name__ == "__main__":
    main()
