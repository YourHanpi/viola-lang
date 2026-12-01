"""普通类自动JSON序列化模板填充器（JSON第二期）。

Usage:
    python json280class.py <project_id>

Generates: template_projects/json280class_<project_id>/main.vla
"""

import os
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "json280class", "json280class.vla")
    output_dir = os.path.join(project_root, "template_projects", f"json280class_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    with open(template_path, "r", encoding="utf-8") as source:
        content = source.read()

    replacements = {
        "${PID}": project_id,
        "${TYPE_NODE}": f"main.NodeJsonProbe{project_id}",
    }
    for marker, value in replacements.items():
        content = content.replace(marker, value)
    if "${" in content:
        raise SystemExit("json280class: unsubstituted template placeholder")

    output_path = os.path.join(output_dir, "main.vla")
    with open(output_path, "w", encoding="utf-8", newline="") as output:
        output.write(content)
    print(output_path)


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python json280class.py <project_id>")
        return
    generate(sys.argv[1])


if __name__ == "__main__":
    main()
