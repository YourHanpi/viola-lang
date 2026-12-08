"""catch 体以尾递归结束时异常归还（见.ai_changes/0.1/221二.16）测试模板填充器。

Usage:
    python tco_release.py <project_id>

Generates: template_projects/tco_release_<project_id>/tco_release.vla

覆盖（见 template/tco_release/tco_release.vla 的头部说明）：catch体内仅尾递归、
局部对象+尾递归、if分支、捕获变量作实参、同try带finally、嵌套try/finally、内层catch、
块+if、先读后递归、多个catch、两个返回值槽位、闭包捕获、数组字面量实参、泛型函数、泛型类方法；
另有回跳守卫专项（.ai_changes/0.1/230五.17）：try/finally与try/catch体内尾递归+实参求值
抛出，及两者的正常路径（见F14~F17/DIV名池）；断言按"异常构造数==析构数==预期数"
判定，守卫专项另按finally执行次数/基线计数/catch命中数逐项比对，轮数由project_id随机化。
"""

import os
import random
import sys


ERR_NAMES = ["Bloom", "Sprout", "Ember", "Frost", "Quartz", "Vellum"]
ERR2_NAMES = ["Glimmer", "Thistle", "Cinder", "Marrow", "Lattice", "Talon"]
OBJ_NAMES = ["Payload", "Capsule", "Bundle", "Vessel", "Crate", "Parcel"]
F1_NAMES = ["loopOnly", "tailOnly", "plainLoop", "simpleBack"]
F2_NAMES = ["loopWithLocal", "tailWithObj", "localThenBack", "objThenLoop"]
F3_NAMES = ["loopInBranch", "tailInIf", "branchBack", "condLoop"]
F4_NAMES = ["loopWithArg", "tailPassErr", "argThenBack", "carryLoop"]
F5_NAMES = ["loopWithFinally", "tailFinally", "finallyBack", "cleanLoop"]
F6_NAMES = ["loopNestedTry", "tailInnerTry", "nestedBack", "innerClean"]
F7_NAMES = ["loopInnerCatch", "tailInInner", "internalBack", "deepLoop"]
F8_NAMES = ["loopInBlock", "tailInBlock", "blockBack", "scopedLoop"]
F9_NAMES = ["loopAfterRead", "tailAfterWhat", "readThenBack", "peekThenLoop"]
F10_NAMES = ["loopTwoClauses", "tailBothClauses", "eitherBack", "dualLoop"]
F11_NAMES = ["loopTwoSlots", "tailTwoSlots", "bothSlotsBack", "dualSlotLoop"]
F12_NAMES = ["loopWithClosure", "tailAfterPeek", "closureThenBack", "captureLoop"]
F13_NAMES = ["loopArrayArg", "tailWithArray", "arrayThenBack", "literalLoop"]
G1_NAMES = ["genericLoop", "genericBack", "polyLoop", "templLoop"]
G2_NAMES = ["methodLoop", "memberBack", "walkLoop", "stepBack"]
# 回跳守卫专项（见.ai_changes/0.1/230五.17）：16=try/finally+实参抛出、17=同形状正常路径、
# 18=try/catch+实参抛出、19=同形状正常路径；DIV是实参抛出源
F14_NAMES = ["loopThrowFinally", "tailThrowFinally", "finallyThrowBack", "guardedFinallyLoop"]
F15_NAMES = ["loopPlainFinally", "tailPlainFinally", "finallyNormalBack", "plainFinallyLoop"]
F16_NAMES = ["loopThrowCatch", "tailThrowCatch", "catchThrowBack", "guardedCatchLoop"]
F17_NAMES = ["loopPlainCatch", "tailPlainCatch", "catchNormalBack", "plainCatchLoop"]
DIV_NAMES = ["safeDivide", "checkedDivide", "guardedDiv", "strictDiv"]
HOLDER_NAMES = ["Holder", "Keeper", "Carrier", "Vault"]
MSG_POOL = ["boom-a", "boom-b", "boom-c", "boom-d", "boom-e", "boom-f",
            "fail-a", "fail-b", "fail-c", "fail-d", "fail-e", "fail-f"]


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "tco_release", "tco_release.vla")
    output_dir = os.path.join(project_root, "template_projects", f"tco_release_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()

    random.seed(int(project_id) + 71)
    msgs = random.sample(MSG_POOL, 6)
    substr = {
        "${ERR_NAME}": random.choice(ERR_NAMES),
        "${ERR2_NAME}": random.choice(ERR2_NAMES),
        "${OBJ_NAME}": random.choice(OBJ_NAMES),
        "${F1}": random.choice(F1_NAMES),
        "${F2}": random.choice(F2_NAMES),
        "${F3}": random.choice(F3_NAMES),
        "${F4}": random.choice(F4_NAMES),
        "${F5}": random.choice(F5_NAMES),
        "${F6}": random.choice(F6_NAMES),
        "${F7}": random.choice(F7_NAMES),
        "${F8}": random.choice(F8_NAMES),
        "${F9}": random.choice(F9_NAMES),
        "${F10}": random.choice(F10_NAMES),
        "${F11}": random.choice(F11_NAMES),
        "${F12}": random.choice(F12_NAMES),
        "${F13}": random.choice(F13_NAMES),
        "${G1}": random.choice(G1_NAMES),
        "${G2}": random.choice(G2_NAMES),
        "${F14}": random.choice(F14_NAMES),
        "${F15}": random.choice(F15_NAMES),
        "${F16}": random.choice(F16_NAMES),
        "${F17}": random.choice(F17_NAMES),
        "${DIV}": random.choice(DIV_NAMES),
        "${HOLDER}": random.choice(HOLDER_NAMES),
        "${MSG_A}": msgs[0],
        "${MSG_B}": msgs[1],
        "${MSG_C}": msgs[2],
        "${MSG_D}": msgs[3],
        "${MSG_E}": msgs[4],
        "${MSG_F}": msgs[5],
        "${ID_A}": str(random.randint(10, 99)),
        "${ID_B}": str(random.randint(100, 999)),
        "${ROUNDS}": str(random.choice((60, 90, 120))),
    }
    for key, value in substr.items():
        content = content.replace(key, value)
    with open(os.path.join(output_dir, "tco_release.vla"), "w", encoding="utf-8") as f:
        f.write(content)


if __name__ == "__main__":
    generate(sys.argv[1] if len(sys.argv) > 1 else "0")
