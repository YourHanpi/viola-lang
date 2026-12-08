"""Random filler for the stdlib_full test template (见.ai_changes/0.1/199).

Usage:
    python stdlib_full.py <project_id>

Generates: template_projects/stdlib_full_<project_id>/stdlib_full.vla
"""

import os
import random
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "stdlib_full", "stdlib_full.vla")
    output_dir = os.path.join(project_root, "template_projects", f"stdlib_full_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()
    random.seed(int(project_id))
    content = content.replace("${PID}", str(project_id))
    content = content.replace("${FACTOR}", str(random.randint(2, 9)))
    with open(os.path.join(output_dir, "stdlib_full.vla"), "w", encoding="utf-8") as f:
        f.write(content)
    print(f"Generated: {os.path.join(output_dir, 'stdlib_full.vla')}")


if __name__ == "__main__":
    generate(sys.argv[1] if len(sys.argv) > 1 else "0")
