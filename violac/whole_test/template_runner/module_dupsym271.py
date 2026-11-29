"""Cross-module name collision and forward-type-reference regression.

Generates four Viola modules: the same source-level class name exists under two
namespaces, one module also declares an overloaded top-level `toJson`, and another
declares a function whose signature precedes its class definition.
"""
import os
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_dir = os.path.join(project_root, "template", "module_dupsym271")
    output_dir = os.path.join(project_root, "template_projects", f"module_dupsym271_{project_id}")
    os.makedirs(output_dir, exist_ok=True)

    substitutions = {
        "${PID}": project_id,
        "${LEFT_VALUE}": str(100 + int(project_id)),
        "${RIGHT_VALUE}": str(200 + int(project_id)),
        "${LEFT_TEXT}": f"left-{project_id}",
        "${RIGHT_TEXT}": f"right-{project_id}",
    }
    for name in ("main.vla", "module_left.vla", "module_right.vla", "module_forward.vla"):
        with open(os.path.join(template_dir, name), "r", encoding="utf-8") as source:
            text = source.read()
        for key, value in substitutions.items():
            text = text.replace(key, value)
        if "${" in text:
            raise SystemExit(f"module_dupsym271: unresolved placeholder in {name}")
        with open(os.path.join(output_dir, name), "w", encoding="utf-8", newline="\n") as target:
            target.write(text)
    print(f"Generated: {output_dir}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python module_dupsym271.py <project_id>")
        sys.exit(1)
    generate(sys.argv[1])
