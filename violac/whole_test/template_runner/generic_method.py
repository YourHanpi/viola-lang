"""Random filler for generic_method test template (见.ai_changes/0.1/210二.12).

Usage:
    python generic_method.py <project_id>

Generates: template_projects/generic_method_<project_id>/ with generic_method.vla
and the defining module <module>.vla holding the classes with generic methods.
"""

import os
import random
import sys


# 随机的定义模块名：首字母都排在'g'之后，保证整体测试挑入口文件时先取到
# generic_method.vla（见run_full_test.test_one与scratch_runner._suite）
MODULE_NAMES = ["shapes", "models", "widgets", "records", "payloads", "snippets",
                "toolkits", "vectors"]
CLASS_NAMES_ONE = ["Holder", "Bucket", "Crate", "Tray", "Shelf", "Stack"]
CLASS_NAMES_TWO = ["Pair", "Duo", "Match", "Bundle", "Couple"]
METHOD_TYPE_PARAMS = ["U", "M", "W"]
CLASS_TYPE_PARAMS = ["A", "B", "C", "D", "E", "K", "V"]


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_dir = os.path.join(project_root, "template", "generic_method")
    output_dir = os.path.join(project_root, "template_projects", f"generic_method_{project_id}")

    os.makedirs(output_dir, exist_ok=True)

    random.seed(int(project_id))
    pid = project_id
    module = random.choice(MODULE_NAMES)
    class_one, class_two = random.choice(CLASS_NAMES_ONE), random.choice(CLASS_NAMES_TWO)
    # 方法自身的泛型参数名不得与所属类的泛型参数名相同，否则二者会被当成同一个
    # 泛型参数（见GenericArgument按名称相等）
    method_param = random.choice(METHOD_TYPE_PARAMS)
    class_param_a, class_param_b = random.sample(CLASS_TYPE_PARAMS, 2)

    mark = random.randint(1, 50)
    times = random.randint(1, 9)
    times_two = random.randint(10, 40)
    extra = random.randint(1, 50)
    numbers = random.sample(range(1, 99), 6)

    substitution = {
        "${MODULE}": module,
        "${CLASS_ONE}": class_one,
        "${CLASS_TWO}": class_two,
        "${TA}": method_param,
        "${TB}": class_param_a,
        "${TC}": class_param_b,
        "${MARK}": str(mark),
        "${DEF_TIMES}": str(times),
        "${TIMES_2}": str(times_two),
        "${EXTRA}": str(extra),
        "${EXTRA_TOTAL}": str(extra + mark),
        "${NUMBER_1}": str(numbers[0]),
        "${NUMBER_2}": str(numbers[1]),
        "${NUMBER_3}": str(numbers[2]),
        "${NUMBER_4}": str(numbers[3]),
        "${NUMBER_5}": str(numbers[4]),
        "${NUMBER_6}": str(numbers[5]),
        "${TEXT_1}": f"text_{pid}_1",
        "${TEXT_2}": f"text_{pid}_2",
        "${TEXT_3}": f"text_{pid}_3",
        "${TEXT_4}": f"text_{pid}_4",
        "${TEXT_5}": f"text_{pid}_5",
        "${TEXT_6}": f"text_{pid}_6",
        "${TEXT_7}": f"text_{pid}_7",
        "${TEXT_8}": f"text_{pid}_8",
        "${PID}": pid,
    }

    for name in ("generic_method.vla", "shapes.vla"):
        with open(os.path.join(template_dir, name), "r", encoding="utf-8") as f:
            content = f.read()
        for key, value in substitution.items():
            content = content.replace(key, value)
        # 定义模块的文件名由随机的模块名决定（见main中from...import *引入的那个名字）
        output_name = name if name == "generic_method.vla" else f"{module}.vla"
        with open(os.path.join(output_dir, output_name), "w", encoding="utf-8") as f:
            f.write(content)

    print(f"Generated: {output_dir}/")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python generic_method.py <project_id>")
        sys.exit(1)
    generate(sys.argv[1])
