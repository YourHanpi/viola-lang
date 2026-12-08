"""Random filler for exceptions test template.

Usage:
    python exceptions.py <project_id>

Generates: template_projects/exceptions_<project_id>/exceptions.vla
"""

import os
import random
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_dir = os.path.join(project_root, "template", "exceptions")
    output_dir = os.path.join(project_root, "template_projects", f"exceptions_{project_id}")

    os.makedirs(output_dir, exist_ok=True)

    template_path = os.path.join(template_dir, "exceptions.vla")
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()

    random.seed(int(project_id))
    pid = project_id

    content = content.replace("${EXCEPTION_CLASS}", f"MathException_{pid}")
    content = content.replace("${EXC_PROP}", "message")

    content = content.replace("${DIVIDE_FUNC}", f"safeDivide_{pid}")
    content = content.replace("${DIV_BY_ZERO_MSG}", "Division by zero is not allowed")
    content = content.replace("${SAFE_FUNC}", f"square_{pid}")

    content = content.replace("${RESULT_VAR}", f"result_{pid}")

    # Safe division - b != 0
    content = content.replace("${NUM_A}", str(random.randint(10, 100)))
    content = content.replace("${NUM_B}", str(random.randint(2, 10)))
    # Division by zero
    content = content.replace("${NUM_C}", str(random.randint(1, 50)))

    content = content.replace("${CATCH_MSG_1}", "Caught exception in first try:")
    content = content.replace("${CATCH_MSG_2}", "Caught division by zero:")
    content = content.replace("${CATCH_MSG_3}", "This should not be caught")
    content = content.replace("${FINALLY_MSG}", "Finally block executed")

    content = content.replace("${NESTED_A}", str(random.randint(1, 10)))
    content = content.replace("${NESTED_B}", "0")
    content = content.replace("${INNER_CATCH_MSG}", "Inner catch - rethrowing")
    content = content.replace("${OUTER_CATCH_MSG}", "Outer catch - received rethrow")

    content = content.replace("${SAFE_VAL}", str(random.randint(1, 20)))
    content = content.replace("${PRINT_MESSAGE}", f"Exceptions test #{pid} completed")

    # (6)节：运行库异常分族（见.ai_changes/0.1/227）——名字按project_id随机化
    content = content.replace("${FAM_LEVEL_FUNC}", f"famLevel_{pid}")
    content = content.replace("${FAM_CHECK_FUNC}", f"famCheck_{pid}")
    content = content.replace("${FAM_OPEN_FUNC}", f"famOpen_{pid}")
    content = content.replace("${FAM_INDEX_FUNC}", f"famIndex_{pid}")
    content = content.replace("${FAM_MATH_FUNC}", f"famMath_{pid}")
    content = content.replace("${FAM_ARRAY}", f"famArr_{pid}")
    content = content.replace("${FAM_VALUE}", f"famVal_{pid}")
    content = content.replace("${FAM_FLOAT}", f"famFloat_{pid}")
    content = content.replace("${FAM_BASE}", f"famBase_{pid}")
    content = content.replace("${FAM_WRONG}", f"famWrong_{pid}")
    content = content.replace("${FAM_OK}", f"famOk_{pid}")
    content = content.replace("${FAM_OK2}", f"famOk2_{pid}")
    # 不存在的文件：用project_id保证每个变体查的都是不同的路径
    content = content.replace("${FAM_MISSING_PATH}", f"exc227_missing_{pid}.txt")
    # 目录：用当前目录（两个平台上open(<目录>)都会失败）
    content = content.replace("${FAM_DIR_PATH}", ".")
    fam_a0 = random.randint(1, 50)
    content = content.replace("${FAM_A0}", str(fam_a0))
    content = content.replace("${FAM_A1}", str(random.randint(51, 99)))
    content = content.replace("${FAM_A2}", str(random.randint(100, 200)))
    content = content.replace("${FAM_BAD_INDEX}", str(random.randint(3, 9)))
    # 域错误的实参：gamma在0与负整数上抛ValueError（CPython：math domain error）
    content = content.replace("${FAM_DOMAIN_ARG}", random.choice(["0.0", "-1.0", "-2.0"]))
    # 抛出的叶子类：OSError家族里不依赖平台/文件系统的两个
    content = content.replace("${FAM_LEAF}", random.choice(["IsADirectoryError", "NotADirectoryError"]))
    content = content.replace("${FAM_MSG}", f"fam-msg-{pid}")
    content = content.replace("${FAM_MSG2}", f"fam-msg2-{pid}")

    # (7)节：LookupError与TypeError（见.ai_changes/0.1/228）
    content = content.replace("${FAM_LOOKUP_FUNC}", f"famLookup_{pid}")
    content = content.replace("${FAM_LOOKUP_VAR}", f"famLookupVar_{pid}")
    content = content.replace("${FAM_ARRAY3}", f"famArr3_{pid}")
    content = content.replace("${FAM_VALUE3}", f"famVal3_{pid}")
    content = content.replace("${FAM_BASE2}", f"famBase2_{pid}")
    content = content.replace("${FAM_OK3}", f"famOk3_{pid}")
    content = content.replace("${FAM_OK4}", f"famOk4_{pid}")
    content = content.replace("${FAM_OK5}", f"famOk5_{pid}")
    content = content.replace("${FAM_MSG3}", f"fam-msg3-{pid}")
    content = content.replace("${FAM_MSG4}", f"fam-msg4-{pid}")

    # (8)节：catch体内throw的上下文链（见.ai_changes/0.1/229一.34）
    for suffix, value in (
        ("FAM_CTX_A", f"famCtxA_{pid}"), ("FAM_CTX_B", f"famCtxB_{pid}"),
        ("FAM_CTX_C", f"famCtxC_{pid}"),
        ("FAM_E_A", f"famEa_{pid}"), ("FAM_E_B", f"famEb_{pid}"),
        ("FAM_E_C", f"famEc_{pid}"), ("FAM_E_D", f"famEd_{pid}"),
        ("FAM_E_E", f"famEe_{pid}"),
        ("FAM_T_A", f"famTa_{pid}"), ("FAM_T_B", f"famTb_{pid}"),
        ("FAM_T_C", f"famTc_{pid}"), ("FAM_T_D", f"famTd_{pid}"),
        ("FAM_T_E", f"famTe_{pid}"),
        ("FAM_OK_RETHROW", f"famOkRethrow_{pid}"),
        ("FAM_MSG5", f"fam-msg5-{pid}"), ("FAM_MSG6", f"fam-msg6-{pid}"),
        ("FAM_MSG7", f"fam-msg7-{pid}"), ("FAM_MSG8", f"fam-msg8-{pid}"),
        ("FAM_MSG9", f"fam-msg9-{pid}"), ("FAM_MSG10", f"fam-msg10-{pid}"),
        ("FAM_MSG11", f"fam-msg11-{pid}"),
        ("FAM_MSG12", f"fam-msg12-{pid}"), ("FAM_MSG13", f"fam-msg13-{pid}"),
        ("FAM_CTX_D", f"famCtxD_{pid}"),
    ):
        content = content.replace("${" + suffix + "}", value)

    output_path = os.path.join(output_dir, "exceptions.vla")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(content)

    print(f"Generated: {output_path}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python exceptions.py <project_id>")
        sys.exit(1)
    generate(sys.argv[1])
