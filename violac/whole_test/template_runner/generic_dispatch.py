"""泛型特化模板（278轮）的填充器。

Usage:
    python generic_dispatch.py <project_id>

Generates: template_projects/generic_dispatch_<project_id>/ with main.vla and
lib_dispatch.vla

覆盖：模板方法体/泛型自由函数体内的按名重载调用按类型实参特化
（Tagged::<int64>与Tagged::<string>各自绑定describe(int64)/describe(string)）、
hashmap自动哈希构造autoDict::<K, V>()/autoSet::<E>()（无需手动传入哈希函数，
string/int32/uint32键）、花括号字面量{k: v}/{e}/{}/空set、自定义键类型的
显式哈希器（函数名与短lambda两形）、275轮旧工厂与显式构造回归、模块级
protected成员的模块内正向使用（经lib的public包装）。
8个变体只改变数值与标签文本，断言集合不变。
"""

import os
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_dir = os.path.join(project_root, "template", "generic_dispatch")
    output_dir = os.path.join(project_root, "template_projects", f"generic_dispatch_{project_id}")

    os.makedirs(output_dir, exist_ok=True)

    pid = int(project_id)
    values = {
        "${PID}": project_id,
        "${TAGV}": str(1000 + pid),
        "${DICTV}": str(50 + pid),
    }

    for name in ("main.vla", "lib_dispatch.vla"):
        with open(os.path.join(template_dir, name), "r", encoding="utf-8") as f:
            content = f.read()
        for key, value in values.items():
            content = content.replace(key, value)
        with open(os.path.join(output_dir, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(content)

    print(f"Generated: {output_dir}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python generic_dispatch.py <project_id>")
        sys.exit(2)
    generate(sys.argv[1])
