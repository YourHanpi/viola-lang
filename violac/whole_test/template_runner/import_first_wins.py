"""Random filler for the import precedence / deferred wildcard ambiguity template.

Usage:
    python import_first_wins.py <project_id>

Generates: template_projects/import_first_wins_<project_id>/ with main.vla,
lib_a.vla and lib_b.vla. 见 template/import_first_wins/main.vla 的文件头说明
（.ai_changes/0.1/249二.2/二.12：任何导入都先导入者优先；两个通配导入的同名符号
只在真正使用裸名时才是编译错误，限定名与本地声明均可正常使用）。
变体只影响各函数的返回值，断言集合不随变体变化；8个变体都应PASS。
"""

import os
import random
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_dir = os.path.join(project_root, "template", "import_first_wins")
    output_dir = os.path.join(project_root, "template_projects", f"import_first_wins_{project_id}")

    os.makedirs(output_dir, exist_ok=True)
    random.seed(int(project_id))

    # 同一组名字在 lib_a 与 lib_b 中取不同的值：先导入者胜出/限定名选择都可按值区分
    values = {
        "A_F1": random.randint(1, 99),
        "B_F1": 0,
        "A_SHARED": random.randint(100, 199),
        "B_SHARED": 0,
        "A_ONLY": random.randint(200, 299),
        "B_ONLY": 0,
        "A_SHADOW": 0,
        "A_TAG": random.randint(300, 399),
        "B_TAG": 0,
        "A_VALUE": random.randint(400, 499),
        "B_VALUE": 0,
        "LOCAL_FN": random.randint(500, 599),
        "LOCAL_TAG": random.randint(600, 699),
        "PID": project_id,
    }
    # 用互不相同的随机值填满 B 侧与本地值，保证任一断言只能由正确来源满足
    used = set(values[k] for k in values if k != "PID")
    for key in ("B_F1", "B_SHARED", "B_ONLY", "A_SHADOW", "B_TAG", "B_VALUE"):
        while True:
            value = random.randint(1000, 9999)
            if value not in used:
                used.add(value)
                values[key] = value
                break

    for name in ("main.vla", "lib_a.vla", "lib_b.vla"):
        with open(os.path.join(template_dir, name), "r", encoding="utf-8") as f:
            content = f.read()
        for key, value in values.items():
            content = content.replace("${" + key + "}", str(value))
        with open(os.path.join(output_dir, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(content)

    print(f"Generated: {output_dir}/")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python import_first_wins.py <project_id>")
        sys.exit(1)
    generate(sys.argv[1])
