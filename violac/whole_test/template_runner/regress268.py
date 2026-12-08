"""第268轮新语义的回归模板填充器（见.ai_changes/0.1/268三与267.txt二）。

Usage:
    python regress268.py <project_id>

Generates: template_projects/regress268_<project_id>/regress268.vla

覆盖：`unit`作空元组类型`()`的名字（数据变量/字段/静态/别名/形参/有名返回项/
方法/闭包/函数类型/抽象分派；第279轮起由此前的void改名）、没有返回值的调用
写进能容纳空元组的数据槽（声明/auto/赋值/静态属性初值/异步；泛型T只在特化
为()时放行）、表达式位置的既有口径、8.3短名覆盖、以及第279轮新增的
"void成为普通标识符"（别名名/变量名）。
8个变体只改变数值、名字后缀与临时文件名。
"""

import os
import random
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "regress268", "regress268.vla")
    output_dir = os.path.join(project_root, "template_projects", f"regress268_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()

    rng = random.Random(int(project_id) * 104729 + 268)
    a = rng.randint(1, 120)
    pid = project_id
    substitutions = {
        "${PID}": pid,
        "${NOVALUE}": f"r268Novalue{pid}",
        "${GENERICUNIT}": f"r268GenericUnitSlot{pid}",
        "${UNITALIAS}": f"R268UnitAlias{pid}",
        "${GMOD}": f"r268Global{pid}",
        "${FIELDS}": f"R268Fields{pid}",
        "${CHECKPARAM}": f"r268CheckParam{pid}",
        "${RETV}": f"r268RetUnit{pid}",
        "${RETE}": f"r268RetEmpty{pid}",
        "${PASSE}": f"r268PassEmpty{pid}",
        "${UNITID}": f"r268UnitIdentity{pid}",
        "${METHODS}": f"R268Methods{pid}",
        "${ABS}": f"R268Abs{pid}",
        "${ABSIMPL}": f"R268AbsImpl{pid}",
        "${UPD}": f"R268Upd{pid}",
        "${STATICNOV}": f"R268StaticNov{pid}",
        "${MKDIR}": f"r268Mkdir{pid}",
        "${TRYRMDIR}": f"r268TryRmdir{pid}",
        "${A}": str(a),
        "${LABEL_UNIT_PARAM}": f"unit parameter #{pid}",
        "${LABEL_UNIT_LOCAL}": f"unit local variable #{pid}",
        "${LABEL_UNIT_LOCAL_ASSIGN}": f"unit local assigned once #{pid}",
        "${LABEL_UNIT_ALIAS}": f"alias to unit as data type #{pid}",
        "${LABEL_UNIT_GLOBAL}": f"module-level unit variable #{pid}",
        "${LABEL_UNIT_FIELD}": f"unit instance fields #{pid}",
        "${LABEL_UNIT_STATIC}": f"unit static fields #{pid}",
        "${LABEL_UNIT_RET}": f"named unit return item #{pid}",
        "${LABEL_EMPTY_RET}": f"named () return item #{pid}",
        "${LABEL_UNIT_METHOD_PARAM_RET}": f"method unit param and unit return #{pid}",
        "${LABEL_EMPTY_METHOD_PARAM_RET}": f"method () param and () return #{pid}",
        "${LABEL_UNIT_CLOSURE}": f"closure unit param and unit return #{pid}",
        "${LABEL_UNIT_FUNCTION_TYPE}": f"function type with unit parameter and () return #{pid}",
        "${LABEL_UNIT_ABSTRACT_DISPATCH}": f"abstract named unit return dispatch #{pid}",
        "${LABEL_UNIT_CALL_DECL}": f"() x = nov() executes and stores NULL #{pid}",
        "${LABEL_UNIT_CALL_AUTO}": f"auto infers () from nov() #{pid}",
        "${LABEL_UNIT_CALL_ASSIGN}": f"() variable assigned from nov() #{pid}",
        "${LABEL_UNIT_CALL_ASYNC_DECL}": f"async () declared from nov() #{pid}",
        "${LABEL_UNIT_CALL_ASYNC_AUTO}": f"async auto declared from nov() #{pid}",
        "${LABEL_UNIT_STATIC_CALL}": f"static () initializer from nov() #{pid}",
        "${LABEL_UNIT_STATIC_CALL_UNIT}": f"static unit initializer from nov() #{pid}",
        "${LABEL_UNIT_CALL_ARG}": f"nov() as generic argument #{pid}",
        "${LABEL_UNIT_CALL_ARRAY_ELEM}": f"nov() as array literal element #{pid}",
        "${LABEL_UNIT_CALL_TUPLE_ELEM}": f"nov() as tuple literal element #{pid}",
        "${LABEL_UNIT_CALL_UPDATE}": f"nov() as object update member value #{pid}",
        "${LABEL_UNIT_CALL_RECEIVER}": f"nov() as method receiver #{pid}",
        "${LABEL_UNIT_CALL_EQUAL}": f"nov() == () is true #{pid}",
        "${LABEL_UNIT_CALL_GENERIC_SLOT}": f"generic T slots accept nov() for T=() #{pid}",
        "${LABEL_VOID_ALIAS_NAME}": f"void usable as alias name #{pid}",
        "${LABEL_VOID_VAR_NAME}": f"void usable as variable name #{pid}",
        "${LABEL_SHORTNAME}": f"8.3 short name realpath #{pid}",
    }
    for key, value in substitutions.items():
        content = content.replace(key, value)
    if "${" in content:
        raise SystemExit(f"regress268: unsubstituted placeholder in generated source: "
                         f"{content[content.index('${'):][:60]}")
    output_path = os.path.join(output_dir, "regress268.vla")
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        f.write(content)
    print(output_path)


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python regress268.py <project_id>")
        return
    generate(sys.argv[1])


if __name__ == "__main__":
    main()
