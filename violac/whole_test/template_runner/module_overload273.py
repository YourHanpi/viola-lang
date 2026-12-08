"""Cross-module overload resolution for aliased modules and composite types."""
import os
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_dir = os.path.join(project_root, "template", "module_overload273")
    output_dir = os.path.join(project_root, "template_projects", f"module_overload273_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    for name in ("main.vla", "module_left.vla", "module_right.vla"):
        with open(os.path.join(template_dir, name), "r", encoding="utf-8") as source:
            text = source.read().replace("${PID}", project_id)
        if "${" in text:
            raise SystemExit(f"module_overload273: unresolved placeholder in {name}")
        with open(os.path.join(output_dir, name), "w", encoding="utf-8", newline="\n") as target:
            target.write(text)
    print(f"Generated: {output_dir}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python module_overload273.py <project_id>")
        sys.exit(1)
    generate(sys.argv[1])
