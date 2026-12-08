"""值位置多返回值调用（元组值）测试模板填充器（见.ai_changes/0.1/225二.7）。

Usage:
    python tuple_value.py <project_id>

Generates: template_projects/tuple_value_<project_id>/tuple_value.vla

覆盖（见 template/tuple_value/tuple_value.vla 的头部说明）：整型元组值作实参/作
接收者/下标读取、嵌套元组成员访问、对象成员元组的四条消费路径的"构造数==析构数"、
被调方写返回值后抛异常、尾递归回跳里的元组值。函数名、类名、常量与轮数由
project_id 随机化。
"""

import os
import random
import sys


CLASS_NAMES = ["Payload", "Capsule", "Bundle", "Vessel", "Crate", "Parcel"]
PAIR_NAMES = ["makePair", "buildPair", "twoOf", "pairOf"]
PAIR_SUM_NAMES = ["pairSum", "sumPair", "addPair", "pairTotal"]
NESTED_NAMES = ["makeNested", "buildNested", "nestedOf", "nestPair"]
OBJS_NAMES = ["makeObjs", "buildObjs", "twoObjs", "objsOf"]
OBJ_SUM_NAMES = ["objSum", "sumObjs", "addObjs", "objTotal"]
THROW_NAMES = ["makeThenThrow", "writeThenBoom", "fillAndThrow", "buildThenFail"]
MSG_POOL = ["tv-boom-a", "tv-boom-b", "tv-boom-c", "tv-boom-d",
            "tv-fail-a", "tv-fail-b", "tv-fail-c", "tv-fail-d"]


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "tuple_value", "tuple_value.vla")
    output_dir = os.path.join(project_root, "template_projects", f"tuple_value_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()

    random.seed(int(project_id))
    pid = project_id
    obj_id = random.randint(10, 90)
    nested_offset = random.randint(2, 9)
    replacements = {
        "${CLASS_NAME}": random.choice(CLASS_NAMES),
        "${PAIR_NAME}": random.choice(PAIR_NAMES),
        "${PAIR_SUM}": random.choice(PAIR_SUM_NAMES),
        "${NESTED_NAME}": random.choice(NESTED_NAMES),
        "${OBJS_NAME}": random.choice(OBJS_NAMES),
        "${OBJ_SUM}": random.choice(OBJ_SUM_NAMES),
        "${THROW_NAME}": random.choice(THROW_NAMES),
        "${LOOP_NAME}": "loopObjs" + pid,
        "${LOOP_PAIR}": "loopPair" + pid,
        "${MSG_A}": random.choice(MSG_POOL),
        "${BASE_A}": str(random.randint(1, 40)),
        "${BASE_B}": str(random.randint(41, 90)),
        "${OBJ_ID}": str(obj_id),
        "${NESTED_OFFSET}": str(nested_offset),
        "${ROUNDS}": str(random.choice((60, 80, 100))),
        "${LABEL_ARG}": "tupleValueArgument" + pid,
        "${LABEL_TOSTRING}": "tupleValueToString" + pid,
        "${LABEL_INDEX}": "tupleValueIndex" + pid,
        "${LABEL_STABLE}": "tupleValueStable" + pid,
        "${LABEL_NESTED}": "nestedTupleMembers" + pid,
        "${LABEL_OBJARG}": "objTupleArgument" + pid,
        "${LABEL_OBJSTR}": "objTupleReceiver" + pid,
        "${LABEL_DISCARD}": "objTupleDiscard" + pid,
        "${LABEL_UNPACK}": "objTupleUnpack" + pid,
        "${LABEL_LOOP}": "objTupleLoop" + pid,
        "${LABEL_LOOP_VALUE}": "objTupleLoopValue" + pid,
        "${LABEL_LOOP_PAIR}": "intTupleLoopValue" + pid,
        "${LABEL_THROW}": "objTupleThrow" + pid,
        "${LABEL_THROW_SKIPPED}": "objTupleThrowSkipped" + pid,
        "${LABEL_TARGET_DECL}": "tupleTargetDecl" + pid,
        "${LABEL_TARGET_STAR}": "tupleTargetStar" + pid,
        "${LABEL_TARGET_SLOT}": "tupleTargetSlot" + pid,
        "${LABEL_TARGET_ASSIGN}": "tupleTargetAssign" + pid,
        "${LABEL_TARGET_OBJ}": "tupleTargetObj" + pid,
        "${LABEL_NESTED_CALL}": "tupleNestedCallArg" + pid,
        "${PAIR_SLOT}": "pairSlot" + pid,
        "${PRINT_MESSAGE}": f"Tuple value test #{pid} completed",
    }
    for key, value in replacements.items():
        content = content.replace(key, value)

    output_path = os.path.join(output_dir, "tuple_value.vla")
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        f.write(content)

    print(f"Generated: {output_path}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python tuple_value.py <project_id>")
        sys.exit(1)
    generate(sys.argv[1])
