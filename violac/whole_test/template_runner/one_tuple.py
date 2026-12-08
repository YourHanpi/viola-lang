"""一元组（`(val,)`/`(T,)`）与原生类方法异步调用的测试模板填充器。

Usage:
    python one_tuple.py <project_id>

Generates: template_projects/one_tuple_<project_id>/one_tuple.vla

覆盖（见 template/one_tuple/one_tuple.vla 的头部说明与.ai_changes/0.1/219）：
一元组的字面量/类型/声明/下标/实参/返回值/数组/嵌套/泛型实参/`*`解包/异步路径、
元素对象随元组释放（构造与析构计数相等）、泛型类静态属性的引用、
模块级构造泛型实例并调用其方法、string与file的原生方法异步调用。

名字按 project_id 加后缀（`${PID}`），使八个变体不是同一份源码的八次复制。
反例放在 negative_tests/neg_one_tuple_*.vla（由run_negative_test.py跑）。
"""

import os
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "one_tuple", "one_tuple.vla")
    output_dir = os.path.join(project_root, "template_projects", f"one_tuple_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()
    content = content.replace("${PID}", project_id)
    # 变体号位数（模板里断言字符串长度用，见.ai_changes/0.1/223：原先写死为4，
    # 只有一位数的变体号才对）
    content = content.replace("${PID_LEN}", str(len(project_id)))
    with open(os.path.join(output_dir, "one_tuple.vla"), "w", encoding="utf-8") as f:
        f.write(content)


if __name__ == "__main__":
    generate(sys.argv[1] if len(sys.argv) > 1 else "0")
