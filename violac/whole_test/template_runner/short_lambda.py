"""Generate the short-lambda regression project (round 277).

Usage:
    python short_lambda.py <project_id>

Generates:
    template_projects/short_lambda_<project_id>/main.vla

Covers the 0.2 short lambda `(params) -> (exprs)` end to end: single and
multiple parameters, multiple returns, lambdas passed directly as call
arguments, outer-variable capture, return-list trailing commas, nested
lambdas and string parameters. Values are randomized per project_id so
two variants never differ only by a constant.
"""

import os
import random
import sys


def generate(project_id: str) -> str:
    if not project_id.isdecimal():
        raise SystemExit("short_lambda: project_id must contain only decimal digits")

    runner_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(runner_dir)
    template_path = os.path.join(project_root, "template", "short_lambda", "main.vla")
    output_dir = os.path.join(project_root, "template_projects", f"short_lambda_{project_id}")

    with open(template_path, "r", encoding="utf-8") as source:
        content = source.read()

    rng = random.Random(30370000 + int(project_id))
    off1 = rng.randint(1, 30)
    x1 = rng.randint(1, 50)
    mul = rng.randint(2, 9)
    a = rng.randint(1, 20)
    b = rng.randint(1, 30)
    n1 = rng.randint(40, 99)
    n2 = rng.randint(2, 9)
    off2 = rng.randint(1, 40)
    x2 = rng.randint(41, 90)
    base = rng.randint(100, 900)
    x3 = rng.randint(1, 60)
    sh = rng.randint(1, 4)
    pow2 = 1 << sh
    x4 = rng.randint(1, 40)
    addn = rng.randint(1, 50)
    x5 = rng.randint(1, 60)
    mul2 = rng.randint(2, 6)

    replacements = {
        "${OFF1}": str(off1),
        "${X1}": str(x1),
        "${MUL}": str(mul),
        "${A}": str(a),
        "${B}": str(b),
        "${N1}": str(n1),
        "${N2}": str(n2),
        "${OFF2}": str(off2),
        "${X2}": str(x2),
        "${BASE}": str(base),
        "${X3}": str(x3),
        "${SH}": str(sh),
        "${X4}": str(x4),
        "${POW2}": str(pow2),
        "${ADDN}": str(addn),
        "${X5}": str(x5),
        "${MUL2}": str(mul2),
        "${PID}": project_id,
    }
    for key, value in replacements.items():
        content = content.replace(key, value)
    if "${" in content:
        raise SystemExit(
            f"short_lambda: unsubstituted placeholder: "
            f"{content[content.index('${'):][:60]}")

    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, "main.vla")
    with open(output_path, "w", encoding="utf-8", newline="") as target:
        target.write(content)
    print(f"Generated: {output_path}")
    return output_path


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python short_lambda.py <project_id>")
    generate(sys.argv[1])


if __name__ == "__main__":
    main()
