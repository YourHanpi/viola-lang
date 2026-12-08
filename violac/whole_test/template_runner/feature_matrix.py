"""Random filler for the feature_matrix test template.

Usage:
    python feature_matrix.py <project_id>

Generates: template_projects/feature_matrix_<project_id>/ with main.vla and the
helper module <module>.vla.  Each variant randomizes identifiers, numbers and
strings and recomputes every expected value here, so the assertions of main.vla
always check concrete values produced by the compiler/runtime.
"""

import os
import random
import sys


# 随机的辅助模块名：首字母排在'main'之后，保证挑入口文件时先取到main.vla
MODULE_NAMES = ["shapes", "models", "payloads", "records", "snippets", "toolkits"]
CLASS_NAMES = ["Node", "Branch", "Leaf", "Trunk", "Twig", "Stem", "Root", "Bloom"]
INTERFACE_NAMES = ["Speaker", "Talker", "Caller", "Voicer"]
GENERIC_NAMES = ["Holder", "Bucket", "Crate", "Tray", "Shelf"]
SIMPLE_GENERIC_NAMES = ["Cell", "Slot", "Box", "Case"]
RAW_NAMES = ["RawCounter", "RawMeter", "RawGauge", "RawTally"]
CFG_NAMES = ["Cfg", "Setup", "Config"]
HOST_NAMES = ["AdderHost", "OffsetHost", "ShiftHost"]
LOCAL_EXC_NAMES = ["LocalError", "LocalFault", "LocalIssue"]
EXC_NAMES = ["HelperError", "HelperFault", "HelperBoom"]


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_dir = os.path.join(project_root, "template", "feature_matrix")
    output_dir = os.path.join(project_root, "template_projects", f"feature_matrix_{project_id}")

    os.makedirs(output_dir, exist_ok=True)

    random.seed(int(project_id) + 1000)
    pid = project_id
    # 每个变体的自定义标识符都带pid后缀：不同变体互不干扰，也不与库名冲突
    def name(base: str) -> str:
        return f"{base}{pid}"

    module = random.choice(MODULE_NAMES)
    class_a, class_b, class_c = random.sample(CLASS_NAMES, 3)
    speaker = random.choice(INTERFACE_NAMES)
    gen_one = random.choice(GENERIC_NAMES)
    gen_local = random.choice(SIMPLE_GENERIC_NAMES)
    raw = random.choice(RAW_NAMES)
    cfg = random.choice(CFG_NAMES)
    host = random.choice(HOST_NAMES)
    local_exc = random.choice(LOCAL_EXC_NAMES)
    exc = random.choice(EXC_NAMES)

    tag = f"tag{pid}"
    numbers = random.sample(range(1, 30), 4)
    s0, s1, s2, s3 = numbers
    w0, w1, w2 = random.sample(range(1, 40), 3)
    cube = random.sample(range(1, 60), 8)

    base_const = random.randint(10, 50)
    box_value = random.randint(20, 90)
    static_factor = random.randint(2, 9)
    stamp_in = random.randint(3, 20)
    raw_start = random.randint(5, 40)
    raw_step_1 = random.randint(1, 15)
    raw_step_2 = random.randint(1, 15)
    adder_base = random.randint(50, 120)
    adder_arg = random.randint(1, 20)
    static_const = random.randint(30, 80)
    static_arg = random.randint(1, 25)
    branch_factor = random.randint(2, 6)
    branch_in = random.randint(2, 12)
    tup_a, tup_b = random.sample(range(1, 99), 2)
    nameless_value = random.randint(100, 200)
    paren_value = random.randint(200, 300)
    even_n = random.randrange(2, 40, 2)
    odd_n = random.randrange(1, 40, 2)
    depth_n = 1000
    sum_n = random.randint(20, 60)
    cfg_w, cfg_h = random.randint(2, 9), random.randint(2, 9)
    cfg_new_w = cfg_w + random.randint(10, 30)
    patch_1, patch_2 = random.sample(range(60, 99), 2)
    mod_state_value = random.randint(10, 60)
    mod_state_delta = random.randint(1, 20)

    attr_code = random.randint(1, 9)
    order_code = random.randint(10, 19)
    inner_code = random.randint(20, 29)
    outer_code = random.randint(30, 39)
    attr_msg = f"attr{pid}"
    cross_msg = f"cross{pid}"
    order_msg = f"order{pid}"
    inner_msg = f"inner{pid}"
    outer_msg = f"outer{pid}"
    finally_msg = f"finally{pid}"
    local_throw_msg = f"local{pid}"

    # UTF-8：字符计数、切片、查找、计数、替换、比较都按字符（码点）计算
    utf8_text = f"中abc{pid}文"
    utf8_needle = "文"
    utf8_count_needle = "中"
    utf8_replacement = "ZY"
    utf8_first = "中"
    utf8_length = len(utf8_text)                     # 按字符数
    utf8_found = utf8_text.index(utf8_needle)        # 按字符下标
    utf8_counted = utf8_text.count(utf8_count_needle)
    utf8_replaced_len = len(utf8_text.replace(utf8_needle, utf8_replacement))
    utf8_expect = (utf8_length + utf8_found + utf8_counted
                   + (1 if utf8_first == utf8_text[0] else 0)
                   + (1 if utf8_replaced_len == len(utf8_text) + len(utf8_replacement) - 1 else 0)
                   + 1)

    substitution = {
        "${PID}": pid,
        "${MODULE}": module,
        "${CLASS_A}": name(class_a),
        "${CLASS_B}": name(class_b),
        "${CLASS_C}": name(class_c),
        "${SPEAKER}": name(speaker),
        "${GEN_ONE}": name(gen_one),
        "${GEN_LOCAL}": name(gen_local),
        "${RAW}": name(raw),
        "${CFG}": name(cfg),
        "${ADDER_HOST}": name(host),
        "${LOCAL_EXC}": name(local_exc),
        "${EXC_NAME}": name(exc),
        "${DEL_LOG}": f"feature_matrix_{pid}_del.log",

        "${SUM_FN}": name("sum"),
        "${SUM_HELPER}": name("sumHelper"),
        "${APPLY_FN}": name("applyTo"),
        "${THROW_FN}": name("boom"),
        "${MOD_INIT_FN}": name("initOrder"),
        "${MOD_MSG_FN}": name("initMessage"),
        "${MOD_VALUE_FN}": name("moduleValue"),
        "${MOD_INIT_ORDER}": name("moduleInitOrder"),
        "${MOD_INIT_MSG}": name("moduleInitMessage"),
        "${MOD_STATE}": name("moduleState"),
        "${MAKE_PAIR}": name("makePair"),
        "${PAIR_SUM}": name("pairSum"),
        "${SPLIT_FN}": name("splitPair"),
        "${IS_EVEN}": name("isEven"),
        "${IS_ODD}": name("isOdd"),
        "${DEPTH}": name("depth"),
        "${SUM_TO}": name("sumTo"),
        "${THREE_DIM}": name("threeDim"),
        "${SLICE_EDGES}": name("sliceEdges"),
        "${WIDEN}": name("widen"),
        "${UTF8}": name("utf8Stats"),
        "${STATIC_ADD}": name("staticAdd"),
        "${BRANCH_CLOSURE}": name("branchClosure"),
        "${RAW_ROUND}": name("rawRound"),
        "${ATTR_CASE}": name("attrCase"),
        "${LOCAL_THROW_FN}": name("localBoom"),
        "${CROSS_EXC_CASE}": name("crossExact"),
        "${CROSS_BASE_CASE}": name("crossBase"),
        "${CAST_EXC_CASE}": name("castAsException"),
        "${CAST_RUNTIME_CASE}": name("castAsRuntime"),
        "${ORDER_SUB_FIRST}": name("orderSubFirst"),
        "${ORDER_BASE_FIRST}": name("orderBaseFirst"),
        "${RETHROW_CASE}": name("rethrowCase"),
        "${NAMELESS_CATCH}": name("namelessCatch"),
        "${PAREN_CATCH}": name("parenCatch"),
        "${FINALLY_RETURN_INNER}": name("finallyReturnInner"),
        "${FINALLY_RETURN_CASE}": name("finallyReturnCase"),
        "${NESTED_FINALLY_CASE}": name("nestedFinallyCase"),
        "${ASYNC_EXC_CASE}": name("asyncExcCase"),

        "${TAG}": tag,
        "${TAG_LEN}": str(len(tag)),
        "${S0}": str(s0),
        "${S1}": str(s1),
        "${S2}": str(s2),
        "${S3}": str(s3),
        "${W0}": str(w0),
        "${W1}": str(w1),
        "${W2}": str(w2),
        "${CUBE_11}": str(cube[0]),
        "${CUBE_12}": str(cube[1]),
        "${CUBE_21}": str(cube[2]),
        "${CUBE_22}": str(cube[3]),
        "${CUBE_31}": str(cube[4]),
        "${CUBE_32}": str(cube[5]),
        "${CUBE_41}": str(cube[6]),
        "${CUBE_42}": str(cube[7]),
        "${BASE_CONST}": str(base_const),
        "${BOX_VALUE}": str(box_value),
        "${STATIC_FACTOR}": str(static_factor),
        "${STAMP_IN}": str(stamp_in),
        "${STAMP_OUT}": str(stamp_in * static_factor),
        "${RAW_START}": str(raw_start),
        "${RAW_STEP_1}": str(raw_step_1),
        "${RAW_STEP_2}": str(raw_step_2),
        "${RAW_TOTAL}": str(raw_start + raw_step_1 + raw_step_2),
        "${ADDER_BASE}": str(adder_base),
        "${ADDER_ARG}": str(adder_arg),
        "${STATIC_CONST}": str(static_const),
        "${STATIC_ARG}": str(static_arg),
        "${BRANCH_FACTOR}": str(branch_factor),
        "${BRANCH_IN}": str(branch_in),
        "${TUP_A}": str(tup_a),
        "${TUP_B}": str(tup_b),
        "${NAMELESS_VALUE}": str(nameless_value),
        "${PAREN_VALUE}": str(paren_value),
        "${EVEN_N}": str(even_n),
        "${ODD_N}": str(odd_n),
        "${DEPTH_N}": str(depth_n),
        "${SUM_N}": str(sum_n),
        "${SUM_EXPECT}": str(sum_n * (sum_n + 1) // 2),
        "${CFG_W}": str(cfg_w),
        "${CFG_H}": str(cfg_h),
        "${CFG_NEW_W}": str(cfg_new_w),
        "${PATCH_1}": str(patch_1),
        "${PATCH_2}": str(patch_2),
        "${MOD_STATE_VALUE}": str(mod_state_value),
        "${MOD_STATE_DELTA}": str(mod_state_delta),
        "${ATTR_MSG}": attr_msg,
        "${ATTR_CODE}": str(attr_code),
        "${CROSS_MSG}": cross_msg,
        "${ORDER_MSG}": order_msg,
        "${ORDER_CODE}": str(order_code),
        "${INNER_MSG}": inner_msg,
        "${INNER_CODE}": str(inner_code),
        "${OUTER_MSG}": outer_msg,
        "${OUTER_CODE}": str(outer_code),
        "${FINALLY_MSG}": finally_msg,
        "${LOCAL_THROW_MSG}": local_throw_msg,
        "${UTF8_TEXT}": utf8_text,
        "${UTF8_NEEDLE}": utf8_needle,
        "${UTF8_COUNT_NEEDLE}": utf8_count_needle,
        "${UTF8_REPLACEMENT}": utf8_replacement,
        "${UTF8_FIRST}": utf8_first,
        "${UTF8_REPLACED_LEN}": str(utf8_replaced_len),
        "${UTF8_EXPECT}": str(utf8_expect),
    }

    remaining = set()
    for name_in, name_out in (("main.vla", "main.vla"), ("mod.vla", f"{module}.vla")):
        with open(os.path.join(template_dir, name_in), "r", encoding="utf-8") as f:
            content = f.read()
        for key, value in substitution.items():
            content = content.replace(key, value)
        remaining |= set(part.split("}")[0] + "}" for part in content.split("${")[1:])
        with open(os.path.join(output_dir, name_out), "w", encoding="utf-8") as f:
            f.write(content)

    if remaining:
        print(f"WARNING: unresolved placeholders: {sorted(remaining)}")
    print(f"Generated: {output_dir}/")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python feature_matrix.py <project_id>")
        sys.exit(1)
    for argument in sys.argv[1:]:
        generate(argument)
