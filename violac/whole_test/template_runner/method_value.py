"""方法名作值模板生成器（第242轮，见.ai_changes/0.1/241三.2与242二.2）。

用法：
    python method_value.py <project_id>

生成：template_projects/method_value_<project_id>/method_value.vla

变体只影响数据（随机整数与打印标记），断言集合不随变体变化。
"""

import os
import random
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_dir = os.path.join(project_root, "template", "method_value")
    output_dir = os.path.join(project_root, "template_projects", f"method_value_{project_id}")

    os.makedirs(output_dir, exist_ok=True)

    template_path = os.path.join(template_dir, "method_value.vla")
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()

    random.seed(int(project_id) + 2420)

    base_v: int = random.randint(1, 100)
    derived_v: int = random.randint(1, 100)
    arg_a: int = random.randint(1, 50)
    # ARG_B与ARG_A不同，确保第5节的断言不会被"同一个值凑巧相等"掩盖
    arg_b: int = arg_a + random.randint(1, 20)
    pick_bias: int = random.randint(1, 9)

    content = content.replace("${BASE_V}", str(base_v))
    content = content.replace("${DERIVED_V}", str(derived_v))
    content = content.replace("${ARG_A}", str(arg_a))
    content = content.replace("${ARG_B}", str(arg_b))
    content = content.replace("${PICK_BIAS}", str(pick_bias))
    content = content.replace("${PRINT_TAG}", f"#{project_id}")

    output_path = os.path.join(output_dir, "method_value.vla")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(content)

    print(f"Generated: {output_path}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python method_value.py <project_id>")
        sys.exit(1)
    generate(sys.argv[1])
