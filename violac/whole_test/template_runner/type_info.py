"""Random filler for the type_info test template (见.ai_changes/0.1/7一.4、二.6).

Usage:
    python type_info.py <project_id>

Generates: template_projects/type_info_<project_id>/type_info.vla
"""

import os
import random
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "type_info", "type_info.vla")
    output_dir = os.path.join(project_root, "template_projects", f"type_info_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()
    random.seed(int(project_id))
    content = content.replace("${PID}", str(project_id))
    # 类的unsafe成员名与断言的实参取自同一随机值：不同工程生成不同的取值
    value_a = random.randint(1, 100)
    value_b = random.randint(101, 200)
    content = content.replace("${VALUE_A}", str(value_a))
    content = content.replace("${VALUE_B}", str(value_b))
    with open(os.path.join(output_dir, "type_info.vla"), "w", encoding="utf-8") as f:
        f.write(content)
    print(f"Generated: {os.path.join(output_dir, 'type_info.vla')}")


if __name__ == "__main__":
    generate(sys.argv[1] if len(sys.argv) > 1 else "0")
