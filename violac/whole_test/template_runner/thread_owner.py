"""wrapper/unsafe对象线程所有权的测试模板填充器（.ai_changes/0.1/258二·1）。

Usage:
    python thread_owner.py <project_id>

Generates: template_projects/thread_owner_<project_id>/thread_owner.vla

见template/thread_owner/thread_owner.vla的文件头说明。变体只影响随机后缀与数值，
断言集合不随变体变化；8个变体都应PASS。
"""

import os
import random
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "thread_owner", "thread_owner.vla")
    output_dir = os.path.join(project_root, "template_projects", f"thread_owner_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()
    random.seed(int(project_id) + 70258)
    values = {"A": random.randint(1, 50), "B": random.randint(1, 50),
              "C": random.randint(1, 50), "D": random.randint(1, 50)}
    content = content.replace("${PID}", str(project_id))
    for name, value in values.items():
        content = content.replace("${" + name + "}", str(value))
    with open(os.path.join(output_dir, "thread_owner.vla"), "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python thread_owner.py <project_id>")
        sys.exit(1)
    generate(sys.argv[1])
