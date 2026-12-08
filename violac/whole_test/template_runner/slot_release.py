"""返回槽位旧值释放（F3）测试模板填充器（见.ai_changes/0.1/220一.18）。

Usage:
    python slot_release.py <project_id>

Generates: template_projects/slot_release_<project_id>/slot_release.vla

覆盖（见 template/slot_release/slot_release.vla 的头部说明）：try/catch二次写、
catch里先读旧值再写、try/finally二次写、被调方写槽后抛（转发槽）、多目标解包二次写、
以及只写一次的对照；断言按"构造数==析构数==预期数"判定，轮数由project_id随机化。
"""

import os
import random
import sys


CLASS_NAMES = ["Payload", "Capsule", "Bundle", "Vessel", "Crate", "Parcel"]
REWRITE_NAMES = ["rewriteSlot", "rewriteCase", "slotRewrite", "retakeSlot"]
READWRITE_NAMES = ["readThenWrite", "peekThenStore", "readSlotWrite", "keepThenWrite"]
FINALLY_NAMES = ["finallyRewrite", "finalRetake", "tailRewrite", "lastRewrite"]
INNER_NAMES = ["writeThenThrow", "storeThenBoom", "putThenThrow", "fillAndThrow"]
FORWARD_NAMES = ["forwardSlot", "passSlot", "relaySlot", "handOffSlot"]
PAIR_NAMES = ["makePair", "buildPair", "twoSlots", "pairOf"]
UNPACK_NAMES = ["unpackTwice", "starTwice", "unpackRewrite", "starRewrite"]
ONCE_NAMES = ["writeOnce", "singleWrite", "onlyWrite", "plainWrite"]
SELF_NAMES = ["selfRewrite", "keepSlot", "writeBack", "sameValue"]
MSG_POOL = ["boom-a", "boom-b", "boom-c", "boom-d", "boom-e",
            "fail-a", "fail-b", "fail-c", "fail-d", "fail-e"]


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "slot_release", "slot_release.vla")
    output_dir = os.path.join(project_root, "template_projects", f"slot_release_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()

    random.seed(int(project_id))
    pid = project_id
    cls_name = random.choice(CLASS_NAMES)
    msgs = random.sample(MSG_POOL, 5)
    substr = {
        "${CLASS_NAME}": cls_name,
        "${SELF_NAME}": random.choice(SELF_NAMES),
        "${REWRITE_NAME}": random.choice(REWRITE_NAMES),
        "${READWRITE_NAME}": random.choice(READWRITE_NAMES),
        "${FINALLY_NAME}": random.choice(FINALLY_NAMES),
        "${INNER_NAME}": random.choice(INNER_NAMES),
        "${FORWARD_NAME}": random.choice(FORWARD_NAMES),
        "${PAIR_NAME}": random.choice(PAIR_NAMES),
        "${UNPACK_NAME}": random.choice(UNPACK_NAMES),
        "${ONCE_NAME}": random.choice(ONCE_NAMES),
        "${LOOP_REWRITE}": "loopRewrite" + pid,
        "${LOOP_READWRITE}": "loopReadWrite" + pid,
        "${LOOP_FINALLY}": "loopFinally" + pid,
        "${LOOP_FORWARD}": "loopForward" + pid,
        "${LOOP_UNPACK}": "loopUnpack" + pid,
        "${LOOP_SELF}": "loopSelf" + pid,
        "${LOOP_ONCE}": "loopOnce" + pid,
        "${MSG_A}": msgs[0],
        "${MSG_B}": msgs[1],
        "${MSG_C}": msgs[2],
        "${MSG_D}": msgs[3],
        "${MSG_E}": msgs[4],
        "${FIRST_ID}": str(random.randint(100, 199)),
        "${SECOND_ID}": str(random.randint(300, 399)),
        "${BASE_ID}": str(random.randint(500, 599)),
        "${INNER_ID}": str(random.randint(700, 799)),
        "${ONCE_ID}": str(random.randint(900, 999)),
        "${OFFSET}": str(random.randint(2, 9)),
        "${ROUNDS}": str(random.choice((120, 150, 180))),
        "${LABEL_REWRITE}": "rewrite" + pid,
        "${LABEL_READWRITE}": "readWrite" + pid,
        "${LABEL_FINALLY}": "finally" + pid,
        "${LABEL_FORWARD}": "forward" + pid,
        "${LABEL_UNPACK}": "unpack" + pid,
        "${LABEL_SELF}": "self" + pid,
        "${LABEL_ONCE}": "once" + pid,
    }
    for key, value in substr.items():
        content = content.replace(key, value)
    with open(os.path.join(output_dir, "slot_release.vla"), "w", encoding="utf-8") as f:
        f.write(content)


if __name__ == "__main__":
    generate(sys.argv[1] if len(sys.argv) > 1 else "0")
