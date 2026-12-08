"""Random filler for the edge case test template (见.ai_changes/0.1/200).

Usage:
    python edge_cases.py <project_id>

Generates: template_projects/edge_cases_<project_id>/edge_cases.vla
"""

import os
import random
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "edge_cases", "edge_cases.vla")
    output_dir = os.path.join(project_root, "template_projects", f"edge_cases_{project_id}")
    os.makedirs(output_dir, exist_ok=True)

    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()

    random.seed(int(project_id))
    # 标识符后缀取项目号（各工程互不冲突），数值取随机值：
    # 断言中使用的常量与之一致，随机值变化可覆盖不同的取值分支
    content = content.replace("${PID}", str(project_id))
    content = content.replace("${N}", str(random.randint(1, 99)))

    with open(os.path.join(output_dir, "edge_cases.vla"), "w", encoding="utf-8") as f:
        f.write(content)


if __name__ == "__main__":
    generate(sys.argv[1] if len(sys.argv) > 1 else "0")
