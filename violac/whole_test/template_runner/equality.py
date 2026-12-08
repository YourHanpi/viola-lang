"""数组与元组值相等（`==`/`!=`）的测试模板填充器。

Usage:
    python equality.py <project_id>

Generates: template_projects/equality_<project_id>/equality.vla

覆盖见 template/equality/equality.vla 的头部说明与.ai_changes/0.1/261二.3。
8个变体只改变数值与名字后缀（检查项集合不变）；每个断言失败即 exit(1)。
反例放在 negative_tests/neg_array_eq_*.vla（由run_negative_test.py跑）。

约束（模板断言依赖）：
  · ${V2} 必须为偶数：子类元素的__eq__按"自身id为偶数"返回真，用于验证
    容器比较按左元素的实际类型虚分派；
  · ${V1}、${V2}、${V3}、${V4}、${OBJ_ID}、${THROW_ID} 两两不同。
"""

import os
import random
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "equality", "equality.vla")
    output_dir = os.path.join(project_root, "template_projects", f"equality_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()

    rng = random.Random(int(project_id) * 7919 + 261)
    values = rng.sample(range(1, 90), 6)
    v1, v2, v3, v4, obj_id, throw_id = values
    v2 = v2 + 1 if v2 % 2 != 0 else v2
    # 保证与其余值不同（加一后可能撞上别的值：撞上时换下一个偶数）
    if v2 in (v1, v3, v4, obj_id, throw_id):
        v2 = next(v for v in range(2, 200, 2)
                  if v not in (v1, v3, v4, obj_id, throw_id))
    pid = project_id
    substitutions = {
        "${PID}": pid,
        "${CLASS_NAME}": f"EqBox{pid}",
        "${BASE_NAME}": f"EqBase{pid}",
        "${DERIVED_NAME}": f"EqDerived{pid}",
        "${THROW_NAME}": f"EqThrow{pid}",
        "${LIAR_NAME}": f"EqLiar{pid}",
        "${NEONLY_NAME}": f"EqNeOnly{pid}",
        "${IFACE_NAME}": f"EqIface{pid}",
        "${IFACE_IMPL_NAME}": f"EqImpl{pid}",
        "${ENUM_NAME}": f"EqColor{pid}",
        "${GENERIC_NAME}": f"eqGen{pid}",
        "${MAYBE_STR}": f"eqMaybeStr{pid}",
        "${NAN_FN}": f"eqNan{pid}",
        "${MAYBE_OBJ}": f"eqMaybeObj{pid}",
        "${MAYBE_ARR}": f"eqMaybeArr{pid}",
        "${OBJ_SECTION}": f"eqObjSection{pid}",
        "${V1}": str(v1),
        "${V2}": str(v2),
        "${V3}": str(v3),
        "${V4}": str(v4),
        "${F2}": f"{rng.uniform(2.0, 9.0):.3f}",
        "${E1}": str(rng.randint(1, 20)),
        "${E2}": str(rng.randint(21, 40)),
        "${OBJ_ID}": str(obj_id),
        "${THROW_ID}": str(throw_id),
        "${STR_OK}": f"payload-{pid}",
        "${MSG_EQ}": f"eq boom {pid}",
        "${LABEL_INT_EQ}": f"int arrays equal #{pid}",
        "${LABEL_INT_ELEM}": f"int arrays element differs #{pid}",
        "${LABEL_INT_LEN}": f"int arrays length differs #{pid}",
        "${LABEL_INT_NE}": f"int arrays != #{pid}",
        "${LABEL_INT_NOTNE}": f"int arrays !!= #{pid}",
        "${LABEL_INT_LEN_NE}": f"int arrays length ! # {pid}",
        "${LABEL_I64}": f"int64 arrays #{pid}",
        "${LABEL_F64}": f"float64 arrays #{pid}",
        "${LABEL_NAN_SELF}": f"NaN array self identity #{pid}",
        "${LABEL_NAN_DISTINCT}": f"NaN distinct arrays unequal #{pid}",
        "${LABEL_NAN_TUPLE}": f"NaN tuple self identity #{pid}",
        "${LABEL_BOOL}": f"bool arrays #{pid}",
        "${LABEL_ENUM}": f"enum arrays #{pid}",
        "${LABEL_STR_EQ}": f"string arrays content #{pid}",
        "${LABEL_STR_NE}": f"string arrays differ #{pid}",
        "${LABEL_STR_NULL}": f"null string element #{pid}",
        "${LABEL_TSTR_NULL}": f"tuple null string member #{pid}",
        "${LABEL_NESTED}": f"nested arrays #{pid}",
        "${LABEL_TUPLE}": f"tuples #{pid}",
        "${LABEL_NTUPLE}": f"nested tuples #{pid}",
        "${LABEL_ONE}": f"one-tuples #{pid}",
        "${LABEL_TARR}": f"tuple element arrays #{pid}",
        "${LABEL_DEEP}": f"deep nesting #{pid}",
        "${LABEL_VIRT_BASE}": f"virtual eq static base #{pid}",
        "${LABEL_VIRT_DERIVED_LEFT}": f"virtual eq derived receiver #{pid}",
        "${LABEL_VIRT_ARRAY_LEFT}": f"virtual eq array left dispatch #{pid}",
        "${LABEL_VIRT_ARRAY_NOTNE}": f"virtual eq array != inverts #{pid}",
        "${LABEL_NULLARR}": f"null array is empty #{pid}",
        "${LABEL_EMPTY_LIT}": f"empty array literal vs empty #{pid}",
        "${LABEL_EMPTY_LIT_NE}": f"empty array literal vs non-empty #{pid}",
        "${LABEL_NULLARR_SELF}": f"null array self #{pid}",
        "${LABEL_NULLARR_NE}": f"null array != non-empty #{pid}",
        "${LABEL_GEN_EQ}": f"generic T[] eq #{pid}",
        "${LABEL_GEN_NE}": f"generic T[] ne #{pid}",
        "${LABEL_GEN_STR}": f"generic string arrays #{pid}",
        "${LABEL_ASYNC_EQ}": f"async __eq__ #{pid}",
        "${LABEL_ASYNC_NE}": f"async != #{pid}",
        "${LABEL_THROW_OK}": f"throw eq ok pair #{pid}",
        "${LABEL_THROW}": f"throw eq propagates #{pid}",
        "${LABEL_THROW_NE}": f"throw eq propagates ! # {pid}",
        "${LABEL_THROW_TUPLE}": f"throw eq propagates tuple #{pid}",
        "${LABEL_COUNT}": f"object counts balanced #{pid}",
        "${LABEL_OBJ_EQ}": f"wrapper arrays eq #{pid}",
        "${LABEL_OBJ_NE}": f"wrapper arrays ne #{pid}",
        "${LABEL_OBJ_NOT}": f"wrapper arrays not #{pid}",
        "${LABEL_OBJ_NOTNE}": f"wrapper arrays not-ne #{pid}",
        "${LABEL_TOBJ_EQ}": f"wrapper tuple arrays eq #{pid}",
        "${LABEL_TOBJ_NE}": f"wrapper tuple arrays ne #{pid}",
        "${LABEL_PAIR_EQ}": f"wrapper tuple eq #{pid}",
        "${LABEL_PAIR_NE}": f"wrapper tuple ne #{pid}",
        "${LABEL_NULLEQ}": f"null class elements eq #{pid}",
        "${LABEL_NULLNE}": f"null class elements ne #{pid}",
        "${LABEL_NE_DISPATCH_EQ}": f"!= calls __ne__ (eq true) #{pid}",
        "${LABEL_NE_DISPATCH_NE}": f"!= calls __ne__ (ne true) #{pid}",
        "${LABEL_NE_DISPATCH_SELF}": f"!= self identity short circuit #{pid}",
        "${LABEL_NE_TUPLE_EQ}": f"tuple != calls __ne__ (eq) #{pid}",
        "${LABEL_NE_TUPLE_NE}": f"tuple != calls __ne__ (ne) #{pid}",
        "${LABEL_IFACE_EQ}": f"interface element eq #{pid}",
        "${LABEL_IFACE_NE}": f"interface element ne #{pid}",
        "${LABEL_IFACE_NOT_EQ}": f"interface element not eq #{pid}",
        "${LABEL_IFACE_NOT_NE}": f"interface element not ne #{pid}",
        "${LABEL_IFACE_LEN}": f"interface element length differs #{pid}",
        "${LABEL_IFACE_TUPLE_EQ}": f"interface tuple element eq #{pid}",
        "${LABEL_IFACE_TUPLE_NE}": f"interface tuple element ne #{pid}",
        "${LABEL_NEONLY_ARRAY}": f"ne-only class array != #{pid}",
        "${LABEL_NEONLY_ARRAY_EQ}": f"ne-only class array equal #{pid}",
        "${LABEL_NEONLY_TUPLE}": f"ne-only class tuple != #{pid}",
        "${LABEL_NEONLY_TUPLE_EQ}": f"ne-only class tuple equal #{pid}",
    }
    for key, value in substitutions.items():
        content = content.replace(key, value)
    remaining = [line for line in content.split("\n") if "${" in line]
    if remaining:
        raise SystemExit(f"Unsubstituted placeholders in equality template: {remaining[:3]}")
    with open(os.path.join(output_dir, "equality.vla"), "w", encoding="utf-8") as f:
        f.write(content)


if __name__ == "__main__":
    generate(sys.argv[1] if len(sys.argv) > 1 else "0")
