"""Random filler for the cross-module generics/enum template.

Usage:
    python xmodule.py <project_id>

Generates: template_projects/xmodule_<project_id>/ with main.vla, lib_items.vla,
lib_extras.vla（.ai_changes/0.1/248二.14：跨模块泛型模板继承与跨模块枚举项访问的
永久回归覆盖）。变体只改变数值，断言集合不变；8个变体都应PASS。
"""

import os
import random
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_dir = os.path.join(project_root, "template", "xmodule")
    output_dir = os.path.join(project_root, "template_projects", f"xmodule_{project_id}")

    os.makedirs(output_dir, exist_ok=True)

    random.seed(int(project_id))
    values = {
        "${GV}": str(random.randint(1, 999)),
        "${BV}": str(random.randint(1, 999)),
        "${EV}": str(random.randint(1, 999)),
        "${PID}": project_id,
    }

    for name in ("main.vla", "lib_items.vla", "lib_extras.vla"):
        with open(os.path.join(template_dir, name), "r", encoding="utf-8") as f:
            content = f.read()
        for key, value in values.items():
            content = content.replace(key, value)
        with open(os.path.join(output_dir, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(content)

    print(f"Generated: {output_dir}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python xmodule.py <project_id>")
        sys.exit(1)
    generate(sys.argv[1])
