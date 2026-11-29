"""Composite imported type signatures must retain their defining module namespace."""
import os
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_dir = os.path.join(project_root, "template", "module_importtype272")
    output_dir = os.path.join(project_root, "template_projects", f"module_importtype272_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    substitutions = {
        "${PID}": project_id,
        "${LEFT_VALUE}": str(271 + int(project_id)),
        "${RIGHT_VALUE}": str(370 + int(project_id)),
    }
    for name in ("main.vla", "module_left.vla", "module_right.vla"):
        with open(os.path.join(template_dir, name), "r", encoding="utf-8") as source:
            text = source.read()
        for key, value in substitutions.items():
            text = text.replace(key, value)
        if "${" in text:
            raise SystemExit(f"module_importtype272: unresolved placeholder in {name}")
        with open(os.path.join(output_dir, name), "w", encoding="utf-8", newline="\n") as target:
            target.write(text)
    print(f"Generated: {output_dir}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python module_importtype272.py <project_id>")
        sys.exit(1)
    generate(sys.argv[1])
