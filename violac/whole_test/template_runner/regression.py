"""Random filler for the regression test template (见.ai_changes/0.1/196).

Usage:
    python regression.py <project_id> [<project_id> ...]
    （可一次给出多个工程号，如：python regression.py 0 1 2 3 4 5 6 7）

Generates: template_projects/regression_<project_id>/*.vla
           （模板目录下的全部.vla：regression.vla 以及它import的辅助模块）
"""

import glob
import os
import random
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_dir = os.path.join(project_root, "template", "regression")
    output_dir = os.path.join(project_root, "template_projects", f"regression_{project_id}")
    os.makedirs(output_dir, exist_ok=True)

    random.seed(int(project_id))
    # PID作为标识符后缀与字符串内容的一部分，直接用其原文
    replacements = {
        "${PID}": str(project_id),
        "${W}": str(random.randint(1, 99)),
        "${H}": str(random.randint(100, 999)),
    }
    # 入口文件regression.vla的字典序在辅助模块之前，scratch_runner按目录内
    # 第一个.vla作为入口（见.ai_changes/0.1/203二.6）
    for template_path in sorted(glob.glob(os.path.join(template_dir, "*.vla"))):
        with open(template_path, "r", encoding="utf-8") as f:
            content = f.read()
        for key, value in replacements.items():
            content = content.replace(key, value)
        out_path = os.path.join(output_dir, os.path.basename(template_path))
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(content)


if __name__ == "__main__":
    # 支持一次生成多个工程（此前只取第一个参数，`regression.py 0 1 2 ...`只会
    # 生成regression_0，其余工程仍用旧模板，见.ai_changes/0.1/203二.6）
    for project_id in (sys.argv[1:] or ["0"]):
        generate(project_id)
