"""模块可见性（源码可见性）测试模板填充器。

Usage:
    python visibility.py <project_id>

Generates: template_projects/visibility_<project_id>/ 下 main.vla、mid.vla、dep.vla

覆盖（见 template/visibility/*.vla 的头部说明与.ai_changes/0.1/230二.3）：
   - 传递依赖不可见：入口模块只导入mid，不导入dep；dep的函数/类虽然随mid的
     符号表复制进来，但不参与入口模块的裸名解析（反例见.ai_changes/0.1/230五的记录与
     scratch_M230/main/t4_transitive，本模板只做正例）；
   - 保留类名按显式导入保留：入口模块未显式导入viola.lang.exception，故可以
     定义与内置异常族同名的`class TypeError`，本模块内该名字指本类。

名字按project_id加后缀（`${PID}`），使八个变体不是同一份源码的八次复制。
"""

import os
import random
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_dir = os.path.join(project_root, "template", "visibility")
    output_dir = os.path.join(project_root, "template_projects", f"visibility_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    random.seed(int(project_id))

    dep_add: str = str(random.randint(1, 50))
    main_content: str = _read(template_dir, "main.vla")
    main_content = main_content.replace("${PID}", project_id)
    main_content = main_content.replace("${MID_ARG}", str(random.randint(1, 20)))
    main_content = main_content.replace("${BOX_ARG}", str(random.randint(100, 200)))
    main_content = main_content.replace("${CODE_ARG}", str(random.randint(1, 9)))
    # DEP_ADD与dep.vla里的取值必须一致（main据此算出期望值）
    main_content = main_content.replace("${DEP_ADD}", dep_add)
    _write(output_dir, "main.vla", main_content)

    mid_content: str = _read(template_dir, "mid.vla").replace("${PID}", project_id)
    _write(output_dir, "mid.vla", mid_content)

    dep_content: str = _read(template_dir, "dep.vla").replace("${PID}", project_id)
    dep_content = dep_content.replace("${DEP_ADD}", dep_add)
    _write(output_dir, "dep.vla", dep_content)

    print(f"Generated: {output_dir}/")


def _read(template_dir: str, name: str) -> str:
    """读取模板文件。"""
    with open(os.path.join(template_dir, name), "r", encoding="utf-8") as f:
        return f.read()


def _write(output_dir: str, name: str, content: str) -> None:
    """写出生成的项目文件。"""
    with open(os.path.join(output_dir, name), "w", encoding="utf-8", newline="") as f:
        f.write(content)


if __name__ == "__main__":
    generate(sys.argv[1] if len(sys.argv) > 1 else "0")
