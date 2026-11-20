"""stdlib_matrix 模板生成器：标准库覆盖矩阵（补齐现有模板未覆盖的接口与边界）。

用法：
    python stdlib_matrix.py <project_id> [<project_id> ...]

生成：template_projects/stdlib_matrix_<project_id>/stdlib_matrix.vla

模板中的占位符（${...}）：
    ${PID}           变体编号（同时用于互不相同的临时文件名）
    ${WORD}          随机小写ascii词（字母+两位数字）
    ${WORD_UP}       ${WORD}的大写
    ${WORD_LEN}      ${WORD}的长度
    ${REPEAT}        2~4的重复次数
    ${WORD_REPEAT}   ${WORD}重复${REPEAT}次的结果
    ${NUM}           100~999的整数
    ${SQUARE}        ${NUM}的平方
    ${NEG}           -${NUM}
    ${PAD}           ${WORD_LEN}+2~4的填充宽度
    ${FT_IMPORTS}    仅变体6/7：viola.util.functools / control_flow 的import
    ${FT_CALL}       仅变体6/7：这两个模块的矩阵函数调用
    ${ES_IMPORTS}    仅变体5：第8节需要的import（viola.util.functools）
    ${ES_CALL}       仅变体5：专项断言（转义/removedirs/数组字面量）的调用

同样使用random.seed(project_id)，故同一编号每次生成的内容一致。
"""

import os
import random
import sys


# 变体6/7 打开 functools/control_flow 矩阵。
# 2026-09-21 起该两模块的泛型实例化已可用（此前任何引用都会编译失败：
# CompilerException: Generic argument is not instantiated.），故此处保持6/7；
# 仅 void 函数类型 (T)->() 仍不可用（见模板文件头"已知差异"11），
# 对应用例已在第7节以注释记录。
FT_VARIANTS = {"6", "7"}

# 变体5 打开第8节"专项断言"（escapeMatrix + removedirsMatrix +
# arrayLiteralMatrix），按手册/注释语义断言（"\\" 表示一个反斜杠、r前缀关闭转义、
# removedirs 先删叶目录、[t[0]+1] 只有一个元素）。
# 这些断言原是"已知差异8/9/10/12"的软断言（softCheck + check(false) 收尾，故当时
# 变体5 预期 FAIL）；缺陷修复后全部改用 check，变体5 与其它变体一样预期 PASS。
# 修复详情见模板文件头"已修复"一节。
ES_VARIANTS = {"5"}


def _values(project_id: str) -> dict:
    random.seed(int(project_id))
    word = random.choice([
        "viola", "matrix", "stdlib", "coverage", "checker", "alpha", "bravo", "delta",
    ]) + str(random.randint(10, 99))
    repeat = random.randint(2, 4)
    number = random.randint(100, 999)
    pad = len(word) + random.randint(2, 4)
    with_ft = str(project_id) in FT_VARIANTS
    return {
        "FT_IMPORTS": (
            "import viola.util.control_flow as cf;\nimport viola.util.functools as ft;"
            if with_ft
            else ""
        ),
        "FT_CALL": (
            "    controlFlowMatrix();\n    functoolsMatrix();"
            if with_ft
            else "    // controlFlowMatrix(); functoolsMatrix(); 被跳过（见文件头）"
        ),
        "ES_IMPORTS": (
            "import viola.util.functools as esft;"
            if str(project_id) in ES_VARIANTS
            else ""
        ),
        "ES_CALL": (
            "    escapeMatrix();\n    removedirsMatrix();\n    arrayLiteralMatrix();"
            if str(project_id) in ES_VARIANTS
            else "    // 第8节（专项断言：转义/raw前缀/removedirs/数组字面量）被跳过"
        ),
        "PID": str(project_id),
        "WORD": word,
        "WORD_UP": word.upper(),
        "WORD_LEN": str(len(word)),
        "REPEAT": str(repeat),
        "WORD_REPEAT": word * repeat,
        "NUM": str(number),
        "SQUARE": str(number * number),
        "NEG": str(-number),
        "PAD": str(pad),
    }


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "stdlib_matrix", "stdlib_matrix.vla")
    output_dir = os.path.join(project_root, "template_projects", f"stdlib_matrix_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()
    for key, value in _values(project_id).items():
        content = content.replace("${" + key + "}", value)
    if str(project_id) in FT_VARIANTS:
        # 去掉 "//@FT " 行首标记，打开 functools/control_flow 一节
        marker = "//@FT "
        content = "\n".join(
            line[len(marker):] if line.startswith(marker) else line
            for line in content.split("\n")
        )
    if str(project_id) in ES_VARIANTS:
        # 去掉 "//@ES " 行首标记，打开第8节（字符串转义/removedirs/数组字面量）
        marker = "//@ES "
        content = "\n".join(
            line[len(marker):] if line.startswith(marker) else line
            for line in content.split("\n")
        )
    output_path = os.path.join(output_dir, "stdlib_matrix.vla")
    with open(output_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)
    print(f"Generated: {output_path}")


if __name__ == "__main__":
    for arg in sys.argv[1:] or ["0"]:
        generate(arg)
