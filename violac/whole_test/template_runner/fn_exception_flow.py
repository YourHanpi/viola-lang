"""Generate the deterministic T68 fn/exception-flow regression project.

Usage:
    python fn_exception_flow.py <project_id>
"""
import os
import sys


def generate(project_id: str) -> None:
    if not project_id.isdecimal():
        raise SystemExit(f"project_id must be a non-negative integer: {project_id}")

    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(
        project_root, "template", "fn_exception_flow", "fn_exception_flow.vla")
    output_dir = os.path.join(
        project_root, "template_projects", f"fn_exception_flow_{project_id}")
    os.makedirs(output_dir, exist_ok=True)

    with open(template_path, "r", encoding="utf-8") as source:
        content = source.read().replace("${PID}", project_id)
    output_path = os.path.join(output_dir, "main.vla")
    with open(output_path, "w", encoding="utf-8") as output:
        output.write(content)

    print(f"Generated: {output_path}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python fn_exception_flow.py <project_id>")
    generate(sys.argv[1])
