"""Random filler for the types_deep test template.

Usage:
    python types_deep.py <project_id>

Generates: template_projects/types_deep_<project_id>/types_deep.vla

模板对泛型、数组、函数值、元组、类型别名、枚举与接口做带具体数值断言的
压力测试，所有期望值都由本脚本算出。
"""

import os
import random
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "types_deep", "types_deep.vla")
    output_dir = os.path.join(project_root, "template_projects", f"types_deep_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()

    random.seed(int(project_id))

    # 泛型与数组的取值：GV4 取偶数以便整数除法
    gv1 = random.randint(11, 40)
    gv2 = random.randint(41, 70)
    gv3 = random.randint(71, 99)
    gv4 = 2 * random.randint(50, 90)
    gv5 = random.randint(101, 199)
    mul = random.randint(2, 9)
    div = 2
    sum_scale = random.randint(2, 5)
    weight = random.randint(2, 5)

    # Pair2::split 的两个返回值与枚举取值
    split_low = random.randint(2, 20)
    split_high = random.randint(21, 40)
    enum_g = random.randint(3, 9)
    flags = random.sample([1, 2, 4, 8, 16], 3)

    tag = random.choice(["alpha", "bravo", "delta", "echo", "gamma", "omega"])
    tag2 = random.choice(["kilo", "lima", "mike", "nova", "papa", "zeta"])

    replacements = {
        "${PID}": str(project_id),
        "${GV1}": str(gv1),
        "${GV2}": str(gv2),
        "${GV3}": str(gv3),
        "${GV4}": str(gv4),
        "${GV5}": str(gv5),
        "${MUL}": str(mul),
        "${DIV}": str(div),
        "${SUM_SCALE}": str(sum_scale),
        "${WEIGHT}": str(weight),
        "${SPLIT_LOW}": str(split_low),
        "${SPLIT_HIGH}": str(split_high),
        "${ENUM_G}": str(enum_g),
        "${ENUM_B}": str(enum_g + 1),
        "${FLAG_A}": str(flags[0]),
        "${FLAG_B}": str(flags[1]),
        "${FLAG_C}": str(flags[2]),
        "${FLAG_SUM}": str(flags[0] + flags[2]),
        "${TAG}": tag,
        "${TAG2}": tag2,
    }
    for key, value in replacements.items():
        content = content.replace(key, value)

    with open(os.path.join(output_dir, "types_deep.vla"), "w", encoding="utf-8") as f:
        f.write(content)
    print(f"Generated: {os.path.join(output_dir, 'types_deep.vla')}")


if __name__ == "__main__":
    generate(sys.argv[1] if len(sys.argv) > 1 else "0")
