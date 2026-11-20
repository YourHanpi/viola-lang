"""Random filler for the kw_args test template.

Usage:
    python kw_args.py <project_id>

Generates: template_projects/kw_args_<project_id>/ with main.vla and helpers.vla
"""

import os
import random
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_dir = os.path.join(project_root, "template", "kw_args")
    output_dir = os.path.join(project_root, "template_projects", f"kw_args_{project_id}")

    os.makedirs(output_dir, exist_ok=True)
    random.seed(int(project_id))
    a = random.randint(2, 20)
    b = random.randint(21, 60)
    mul = random.randint(2, 9)
    w = random.randint(10, 99)
    h = random.randint(100, 999)
    tag = random.choice(["alpha", "bravo", "delta", "echo", "gamma", "omega"])
    replacements = {
        "${PID}": str(project_id),
        "${A}": str(a),
        "${B}": str(b),
        "${MUL}": str(mul),
        "${W}": str(w),
        "${H}": str(h),
        "${TAG}": tag,
        "${EXPECT_SUM}": f"two:{a + b}",
    }
    for name in ("main.vla", "helpers.vla"):
        with open(os.path.join(template_dir, name), "r", encoding="utf-8") as f:
            content = f.read()
        for key, value in replacements.items():
            content = content.replace(key, value)
        with open(os.path.join(output_dir, name), "w", encoding="utf-8") as f:
            f.write(content)
    print(f"Generated: {output_dir}")


if __name__ == "__main__":
    generate(sys.argv[1] if len(sys.argv) > 1 else "0")
