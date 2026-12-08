"""泛型体异步整元组转换的测试模板填充器（.ai_changes/0.1/257二.2）。

Usage:
    python generic_async.py <project_id>

Generates: template_projects/generic_async_<project_id>/generic_async.vla

见template/generic_async/generic_async.vla的文件头说明。变体只影响随机后缀与
对象id，断言集合不随变体变化；8个变体都应PASS。
"""

import os
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "generic_async", "generic_async.vla")
    output_dir = os.path.join(project_root, "template_projects", f"generic_async_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()
    content = content.replace("${PID}", project_id)
    with open(os.path.join(output_dir, "generic_async.vla"), "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python generic_async.py <project_id>")
        sys.exit(1)
    generate(sys.argv[1])
