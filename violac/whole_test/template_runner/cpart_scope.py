"""Random filler for cpart scope name-mapping test template.

Usage:
    python cpart_scope.py <project_id>

Generates: template_projects/cpart_scope_<project_id>/cpart_scope.vla

各占位符由随机值填充，并据此在Python侧算出**期望值**写入模板：程序运行时逐项
比对（不符即exit(1)），这样"cpart块按源码名读写的确实是同一个变量"由运行结果
而非执行路径证明。
"""

import os
import random
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_dir = os.path.join(project_root, "template", "cpart_scope")
    output_dir = os.path.join(project_root, "template_projects", f"cpart_scope_{project_id}")

    os.makedirs(output_dir, exist_ok=True)

    template_path = os.path.join(template_dir, "cpart_scope.vla")
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()

    random.seed(int(project_id))

    base_value = random.randint(1, 20)
    helper_offset = random.randint(1, 10)
    seed_a = random.randint(1, 50)
    body_factor = random.randint(2, 5)
    seed_b = random.randint(50, 100)
    seed_c = random.randint(1, 30)
    seed_d = random.randint(1, 30)
    seed_e = random.randint(1, 30)
    seed_f = random.randint(1, 30)
    shadow_add = 100
    seed_g = random.randint(50, 90)
    branch_sub = random.randint(1, 40)
    seed_h = random.randint(1, 30)
    # 外部C按C名读取实例字段（value$f/free$f，见.ai_changes/0.1/254二.1）
    ext_value = random.randint(1, 999)
    ext_free = random.randint(0, 999)
    ext_double = random.randint(0, 999)
    ext_null = random.randint(0, 999)
    nested_free = random.randint(1, 500)
    nested_register = random.randint(1, 500)
    ext_set_value = random.randint(-999, 999)

    # 期望值：与模板中C代码的运算一一对应
    expect_body = (seed_a + helper_offset) * body_factor
    expect_nested = seed_b + expect_body
    expect_shared_1 = seed_c * 2 + 1
    expect_shared_2 = seed_d * 3 + 2
    expect_shadowed_inner = seed_f + shadow_add
    expect_shadowed_outer = seed_e
    expect_branch = seed_g - branch_sub
    expect_total = expect_body + base_value
    expect_ext_field = ext_value * 1000000 + ext_free * 1000 + ext_double

    replacements = {
        "BASE_VALUE": str(base_value),
        "HELPER_OFFSET": str(helper_offset),
        "SEED_A": str(seed_a),
        "BODY_FACTOR": str(body_factor),
        "SEED_B": str(seed_b),
        "SEED_C": str(seed_c),
        "SEED_D": str(seed_d),
        "SEED_E": str(seed_e),
        "SEED_F": str(seed_f),
        "SHADOW_ADD": str(shadow_add),
        "SEED_G": str(seed_g),
        "BRANCH_SUB": str(branch_sub),
        "SEED_H": str(seed_h),
        # export cpart sq（见.ai_changes/0.1/225二.4）：函数名与系数按project_id随机化
        "EXPORT_NAME": f"cp_scope_exported{project_id}",
        "EXPORT_FACTOR": str(random.randint(2, 6)),
        "EXPECT_BODY": str(expect_body),
        "EXPECT_NESTED": str(expect_nested),
        "EXPECT_SHARED_1": str(expect_shared_1),
        "EXPECT_SHARED_2": str(expect_shared_2),
        "EXPECT_SHADOWED_INNER": str(expect_shadowed_inner),
        "EXPECT_SHADOWED_OUTER": str(expect_shadowed_outer),
        "EXPECT_BRANCH": str(expect_branch),
        "EXPECT_TOTAL": str(expect_total),
        "EXT_VALUE": str(ext_value),
        "EXT_FREE": str(ext_free),
        "EXT_DOUBLE": str(ext_double),
        "EXT_NULL": str(ext_null),
        "EXPECT_EXT_FIELD": str(expect_ext_field),
        "NESTED_FREE": str(nested_free),
        "NESTED_REGISTER": str(nested_register),
        "EXT_SET_VALUE": str(ext_set_value),
        "PRINT_MESSAGE": f"C part scope test #{project_id} completed",
    }
    for name, value in replacements.items():
        content = content.replace(f"${{{name}}}", value)

    assert "${" not in content, "模板中仍有未替换的占位符"

    output_path = os.path.join(output_dir, "cpart_scope.vla")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(content)

    print(f"Generated: {output_path}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python cpart_scope.py <project_id>")
        sys.exit(1)
    generate(sys.argv[1])
