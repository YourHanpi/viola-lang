"""Generate the decorator regression project (round 281).

Usage:
    python decorator.py <project_id>

Generates:
    template_projects/decorator_<project_id>/main.vla

Covers the 0.2 decorator end to end: `@name` and `@name(args...)` (with a
keyword argument), stacking `@a @b f` applying inside out, the decorated fn
trimmed on demand before decoration, the decorated sq keeping every
statement, and recursion inside the decorated body dispatching to the
decorated name. Values are randomized per project_id.
"""

import os
import random
import sys


def generate(project_id: str) -> str:
    if not project_id.isdecimal():
        raise SystemExit("decorator: project_id must contain only decimal digits")

    runner_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(runner_dir)
    template_path = os.path.join(project_root, "template", "decorator", "main.vla")
    output_dir = os.path.join(project_root, "template_projects", f"decorator_{project_id}")

    with open(template_path, "r", encoding="utf-8") as source:
        content = source.read()

    rng = random.Random(30381000 + int(project_id))
    f1 = rng.randint(2, 6)
    a1 = rng.randint(1, 9)
    m1 = 1000003                              # 素数模数，链上不取模（见main.vla的说明）
    d1 = rng.randint(1, 40)
    big = rng.randint(11, 99)
    d2 = rng.randint(1, 40)
    step = rng.randint(2, 9)
    x1 = rng.randint(1, 30)
    x2 = rng.randint(1, 50)
    x3 = rng.randint(1, 50)
    n1 = rng.randint(3, 12)

    replacements = {
        "${F1}": str(f1),
        "${A1}": str(a1),
        "${M1}": str(m1),
        "${D1}": str(d1),
        "${BIG}": str(big),
        "${D2}": str(d2),
        "${STEP}": str(step),
        "${X1}": str(x1),
        "${X2}": str(x2),
        "${X3}": str(x3),
        "${N1}": str(n1),
        "${PID}": project_id,
    }
    for key, value in replacements.items():
        content = content.replace(key, value)

    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, "main.vla")
    with open(output_path, "w", encoding="utf-8", newline="\n") as output:
        output.write(content)
    return output_path


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python decorator.py <project_id>")
        sys.exit(1)
    print("Generated: " + generate(sys.argv[1]))
