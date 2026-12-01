"""Generate the deterministic POSIX/GCC deep-directory os.walk project.

Usage:
    python os_walk_deep.py <project_id>

Generates:
    template_projects/os_walk_deep_<project_id>/main.vla

The generated program creates a 1,800-level chain, lowers its POSIX process stack
to 128 KiB, and checks topdown and bottom-up traversal plus ordering/link behavior.
This runner only writes its own project; it does not clean or regenerate the suite.
"""

import os
import sys


DEPTH = 1800
STACK_BYTES = 128 * 1024


def generate(project_id: str) -> str:
    if not project_id.isdecimal():
        raise SystemExit("os_walk_deep: project_id must contain only decimal digits")

    runner_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(runner_dir)
    template_path = os.path.join(project_root, "template", "os_walk_deep", "main.vla")
    output_dir = os.path.join(project_root, "template_projects", f"os_walk_deep_{project_id}")

    with open(template_path, "r", encoding="utf-8") as source:
        content = source.read()
    content = content.replace("${PID}", project_id)
    content = content.replace("${DEPTH}", str(DEPTH))
    content = content.replace("${STACK_BYTES}", str(STACK_BYTES))
    if "${" in content:
        raise SystemExit(
            "os_walk_deep: unsubstituted placeholder: "
            f"{content[content.index('${'):][:60]}")

    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, "main.vla")
    with open(output_path, "w", encoding="utf-8", newline="") as target:
        target.write(content)
    print(output_path)
    return output_path


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python os_walk_deep.py <project_id>")
    generate(sys.argv[1])


if __name__ == "__main__":
    main()
