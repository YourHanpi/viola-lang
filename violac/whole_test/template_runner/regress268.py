"""第268轮新语义的回归模板填充器（见开发疑问记录268三与72.txt二）。

Usage:
    python regress268.py <project_id>

Generates: template_projects/regress268_<project_id>/regress268.vla

覆盖：`void`作`()`的别名（数据变量/字段/静态/别名/形参/有名返回项/方法/
闭包/函数类型/抽象分派）、没有返回值的调用写进能容纳空元组的数据槽
（声明/auto/赋值/静态属性初值/异步；泛型T只在特化为()时放行）、
表达式位置的既有口径、8.3短名覆盖。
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
        "${GENERICVOID}": f"r268GenericVoidSlot{pid}",
        "${VOIDALIAS}": f"R268VoidAlias{pid}",
        "${GMOD}": f"r268Global{pid}",
        "${FIELDS}": f"R268Fields{pid}",
        "${CHECKPARAM}": f"r268CheckParam{pid}",
        "${RETV}": f"r268RetVoid{pid}",
        "${RETE}": f"r268RetEmpty{pid}",
        "${PASSE}": f"r268PassEmpty{pid}",
        "${VOIDID}": f"r268VoidIdentity{pid}",
        "${METHODS}": f"R268Methods{pid}",
        "${ABS}": f"R268Abs{pid}",
        "${ABSIMPL}": f"R268AbsImpl{pid}",
        "${UPD}": f"R268Upd{pid}",
        "${STATICNOV}": f"R268StaticNov{pid}",
        "${MKDIR}": f"r268Mkdir{pid}",
        "${TRYRMDIR}": f"r268TryRmdir{pid}",
        "${A}": str(a),
        "${LABEL_VOID_PARAM}": f"void parameter #{pid}",
        "${LABEL_VOID_LOCAL}": f"void local variable #{pid}",
        "${LABEL_VOID_LOCAL_ASSIGN}": f"void local assigned once #{pid}",
        "${LABEL_VOID_ALIAS}": f"alias to void as data type #{pid}",
        "${LABEL_VOID_GLOBAL}": f"module-level void variable #{pid}",
        "${LABEL_VOID_FIELD}": f"void instance fields #{pid}",
        "${LABEL_VOID_STATIC}": f"void static fields #{pid}",
        "${LABEL_VOID_RET}": f"named void return item #{pid}",
        "${LABEL_EMPTY_RET}": f"named () return item #{pid}",
        "${LABEL_VOID_METHOD_PARAM_RET}": f"method void param and void return #{pid}",
        "${LABEL_EMPTY_METHOD_PARAM_RET}": f"method () param and () return #{pid}",
        "${LABEL_VOID_CLOSURE}": f"closure void param and void return #{pid}",
        "${LABEL_VOID_FUNCTION_TYPE}": f"function type with void parameter and () return #{pid}",
        "${LABEL_VOID_ABSTRACT_DISPATCH}": f"abstract named void return dispatch #{pid}",
        "${LABEL_VOID_CALL_DECL}": f"() x = nov() executes and stores NULL #{pid}",
        "${LABEL_VOID_CALL_AUTO}": f"auto infers () from nov() #{pid}",
        "${LABEL_VOID_CALL_ASSIGN}": f"() variable assigned from nov() #{pid}",
        "${LABEL_VOID_CALL_ASYNC_DECL}": f"async () declared from nov() #{pid}",
        "${LABEL_VOID_CALL_ASYNC_AUTO}": f"async auto declared from nov() #{pid}",
        "${LABEL_VOID_STATIC_CALL}": f"static () initializer from nov() #{pid}",
        "${LABEL_VOID_STATIC_CALL_VOID}": f"static void initializer from nov() #{pid}",
        "${LABEL_VOID_CALL_ARG}": f"nov() as generic argument #{pid}",
        "${LABEL_VOID_CALL_ARRAY_ELEM}": f"nov() as array literal element #{pid}",
        "${LABEL_VOID_CALL_TUPLE_ELEM}": f"nov() as tuple literal element #{pid}",
        "${LABEL_VOID_CALL_UPDATE}": f"nov() as object update member value #{pid}",
        "${LABEL_VOID_CALL_RECEIVER}": f"nov() as method receiver #{pid}",
        "${LABEL_VOID_CALL_EQUAL}": f"nov() == () is true #{pid}",
        "${LABEL_VOID_CALL_GENERIC_SLOT}": f"generic T slots accept nov() for T=() #{pid}",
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
