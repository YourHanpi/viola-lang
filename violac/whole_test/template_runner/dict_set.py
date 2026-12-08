"""Generate the dict/set brace-literal regression project (round 275).

Usage:
    python dict_set.py <project_id>

Generates:
    template_projects/dict_set_<project_id>/main.vla

Covers 0.2 dict/set literals end to end: dict literals with string/int32/uint64
keys, expression values, trailing commas, duplicate-key overwrite, empty
dict/set literals, assignment-position literals, and mixing literals with
chained put/add. Values are randomized per project_id so two variants never
differ only by a constant.
"""

import os
import random
import sys


def generate(project_id: str) -> str:
    if not project_id.isdecimal():
        raise SystemExit("dict_set: project_id must contain only decimal digits")

    runner_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(runner_dir)
    template_path = os.path.join(project_root, "template", "dict_set", "main.vla")
    output_dir = os.path.join(project_root, "template_projects", f"dict_set_{project_id}")

    with open(template_path, "r", encoding="utf-8") as source:
        content = source.read()

    rng = random.Random(20260000 + int(project_id))
    a = rng.randint(10, 90)
    b = rng.randint(91, 180)
    d = rng.randint(1, 40)
    seed = rng.randint(1, 50)
    mul = rng.randint(2, 9)
    offset = rng.randint(1, 30)
    k1 = rng.randint(1, 99)
    k2 = k1 + rng.randint(1, 50)
    n1 = rng.randint(1, 999)
    n2 = n1 + rng.randint(1, 99)
    # uint64键取高位置位值（哈希自身位模式，trie按位分段路由必须能找回）
    u64 = rng.randint(1 << 62, (1 << 63) - 1)

    replacements = {
        "${MUL}": str(mul),
        "${OFFSET}": str(offset),
        "${A}": str(a),
        "${B}": str(b),
        "${D}": str(d),
        "${SEED}": str(seed),
        "${K1}": str(k1),
        "${K2}": str(k2),
        "${N1}": str(n1),
        "${N2}": str(n2),
        "${U64}": f"{u64}u64",
        "${PID}": project_id,
    }
    for key, value in replacements.items():
        content = content.replace(key, value)
    if "${" in content:
        raise SystemExit(
            f"dict_set: unsubstituted placeholder: "
            f"{content[content.index('${'):][:60]}")

    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, "main.vla")
    with open(output_path, "w", encoding="utf-8", newline="") as target:
        target.write(content)
    print(f"Generated: {output_path}")
    return output_path


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python dict_set.py <project_id>")
    generate(sys.argv[1])


if __name__ == "__main__":
    main()
