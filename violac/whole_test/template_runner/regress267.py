"""第267轮新语义与修复的回归模板填充器（见.ai_changes/0.1/267三）。

Usage:
    python regress267.py <project_id>

Generates: template_projects/regress267_<project_id>/regress267.vla

覆盖：`()`作数据变量（局部/模块级别名/类字段/静态字段/字面量与元组成员赋值）、
`()`值的toString、泛型数据槽（Box::<()>/Box::<void>、泛型函数T x; 的
()/void实例）、`()[]`数组、os.path.splitdrive（ntpath口径）、os.replace
（替换与缺失源异常）。写出的`void`作数据变量、无返回值调用作初值等反例在
negative_tests里。8个变体只改变数值、名字后缀与临时文件名。
"""

import os
import random
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "regress267", "regress267.vla")
    output_dir = os.path.join(project_root, "template_projects", f"regress267_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()

    rng = random.Random(int(project_id) * 104729 + 267)
    a = rng.randint(1, 90)
    b = rng.randint(91, 180)
    c = rng.randint(181, 300)
    pid = project_id
    substitutions = {
        "${PID}": pid,
        "${IS_WINDOWS}": "true" if os.name == "nt" else "false",
        "${NOVALUE}": f"r267Novalue{pid}",
        "${EMPTYALIAS}": f"R267EmptyAlias{pid}",
        "${GMOD}": f"r267Global{pid}",
        "${BOX}": f"R267Box{pid}",
        "${HOLDER}": f"R267Holder{pid}",
        "${STATICORDER}": f"R267StaticOrder{pid}",
        "${GENPROBE}": f"r267GenProbe{pid}",
        "${MAKEPROBE}": f"r267MakeProbe{pid}",
        "${BINDFN}": f"r267Bind{pid}",
        "${PICKER}": f"R267Picker{pid}",
        "${WRITEFILE}": f"r267WriteFile{pid}",
        "${READFILE}": f"r267ReadFile{pid}",
        "${TRYREPLACE}": f"r267TryReplace{pid}",
        "${A}": str(a),
        "${B}": str(b),
        "${C}": str(c),
        "${LABEL_LOCAL}": f"bare () local declaration #{pid}",
        "${LABEL_ELEM}": f"() from tuple element #{pid}",
        "${LABEL_TUPLE}": f"tuple with () renders () #{pid}",
        "${LABEL_GLOBAL}": f"module-level alias to () #{pid}",
        "${LABEL_FIELD}": f"() class field #{pid}",
        "${LABEL_FIELD_INT}": f"int field beside () field #{pid}",
        "${LABEL_STATIC}": f"static () field #{pid}",
        "${LABEL_STATIC_ORDER}": f"static initializer after ctor #{pid}",
        "${LABEL_STATIC_ORDER_CTOR}": f"ctor parameter beside static initializer #{pid}",
        "${LABEL_ARR}": f"()[] toString #{pid}",
        "${LABEL_ARR_LEN}": f"()[] length #{pid}",
        "${LABEL_BOX_EMPTY}": f"Box::<()> data slot #{pid}",
        "${LABEL_BOX_VOID}": f"Box::<void> data slot #{pid}",
        "${LABEL_BOX_VOID_VALUE}": f"Box::<void> value toString #{pid}",
        "${LABEL_GENPROBE}": f"generic T local with ()/void #{pid}",
        "${LABEL_AUTO_VOID_ELEM}": f"auto infers () from void-spelled element #{pid}",
        "${LABEL_AUTO_GENERIC_RET}": f"auto infers () from generic void return #{pid}",
        "${LABEL_EMPTY_NULL_EQ}": f"NULL () slot equals () literal #{pid}",
        "${LABEL_BIND_NAME}": f"bare C binding with equal first/last char #{pid}",
        "${LABEL_KW_OVERLOAD1}": f"method overload keyword-only arity #{pid}",
        "${LABEL_KW_OVERLOAD2}": f"method overload mixed positional+keyword #{pid}",
        "${LABEL_SD_DRIVE}": f"splitdrive drive letter #{pid}",
        "${LABEL_SD_UNC}": f"splitdrive UNC #{pid}",
        "${LABEL_SD_EXTUNC}": f"splitdrive extended UNC #{pid}",
        "${LABEL_SD_REL}": f"splitdrive relative #{pid}",
        "${LABEL_SD_EMPTY}": f"splitdrive empty #{pid}",
        "${LABEL_REPLACE}": f"os.replace replaces existing file #{pid}",
        "${LABEL_REPLACE_MISSING}": f"os.replace missing source throws #{pid}",
    }
    for key, value in substitutions.items():
        content = content.replace(key, value)
    if "${" in content:
        raise SystemExit(f"regress267: unsubstituted placeholder in generated source: "
                         f"{content[content.index('${'):][:60]}")
    output_path = os.path.join(output_dir, "regress267.vla")
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        f.write(content)
    print(output_path)


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python regress267.py <project_id>")
        return
    generate(sys.argv[1])


if __name__ == "__main__":
    main()
