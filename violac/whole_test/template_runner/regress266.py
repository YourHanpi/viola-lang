"""第266轮新语义与修复的回归模板填充器（见.ai_changes/0.1/266三）。

Usage:
    python regress266.py <project_id>

Generates: template_projects/regress266_<project_id>/regress266.vla

覆盖：unit/空元组值在容器toString里渲染成`()`（二.6）、`()[]`的裸声明与
空字面量赋值（二.3）、函数类型的unit形参可声明（二.2）、`((), int32)`与
`(unit, int32)`两种拼写渲染一致（第279轮起类型名由void改为unit）。
8个变体只改变数值与名字后缀。
反例（`void`不再是类型名、方法位置空字面量实参、嵌套空字面量树toString）在
negative_tests里。
"""

import os
import random
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "regress266", "regress266.vla")
    output_dir = os.path.join(project_root, "template_projects", f"regress266_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()

    rng = random.Random(int(project_id) * 104729 + 266)
    a = rng.randint(1, 90)
    b = rng.randint(91, 180)
    pid = project_id
    substitutions = {
        "${PID}": pid,
        "${NOVALUE}": f"r266Novalue{pid}",
        "${VOIDFN}": f"R266VoidFn{pid}",
        "${EMPTYFN}": f"R266EmptyFn{pid}",
        "${PROC}": f"r266Proc{pid}",
        "${PROCARR}": f"r266ProcArr{pid}",
        "${VOIDPROC}": f"r266VoidProc{pid}",
        "${VOIDBOX}": f"R266VoidBox{pid}",
        "${TAKEID}": f"r266TakeId{pid}",
        "${LABEL_CAST_EMPTY}": f"cast to ()[] from unit[] #{pid}",
        "${LABEL_GENERIC_EMPTY}": f"generic argument () instantiated #{pid}",
        "${LABEL_FIELD_TUPLE}": f"unit tuple field renders () #{pid}",
        "${LABEL_FIELD_VOID_ARR}": f"unit[] field renders () #{pid}",
        "${LABEL_FIELD_EMPTY_ARR}": f"()[] field renders [] #{pid}",
        "${A}": str(a),
        "${B}": str(b),
        "${LABEL_TUPLE_VOID}": f"unit tuple member renders () #{pid}",
        "${LABEL_TUPLE_EMPTY}": f"empty tuple member renders () #{pid}",
        "${LABEL_VOID_MEMBER_TOSTR}": f"unit tuple member toString # {pid}",
        "${LABEL_VOID_ARR_LEN}": f"unit[] length #{pid}",
        "${LABEL_VOID_ARR_STR}": f"unit[] toString renders () #{pid}",
        "${LABEL_EMPTY_ARR_LEN}": f"()[] bare declaration length #{pid}",
        "${LABEL_EMPTY_ARR_STR}": f"()[] toString #{pid}",
        "${LABEL_VOID_FNTYPE}": f"function type with unit parameter #{pid}",
        "${LABEL_DONE}": f"regress266 done #{pid}",
    }
    for key, value in substitutions.items():
        content = content.replace(key, value)
    if "${" in content:
        raise SystemExit(f"regress266: unsubstituted placeholder in generated source: "
                         f"{content[content.index('${'):][:60]}")
    output_path = os.path.join(output_dir, "regress266.vla")
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        f.write(content)
    print(output_path)


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python regress266.py <project_id>")
        return
    generate(sys.argv[1])


if __name__ == "__main__":
    main()
