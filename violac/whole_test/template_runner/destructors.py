"""Random filler for destructors test template.

Usage:
    python destructors.py <project_id>

Generates: template_projects/destructors_<project_id>/destructors.vla

见.ai_changes/0.1/216二.10/11/12：模板覆盖析构/栈展开语义（析构体在展开路径上完整执行、
析构里抛出的异常成为主异常且旧的退到suppressed链、wrapper/unsafe的成员释放与对象回收
由编译器生成的尾部完成、原生__del__不重名），类名/方法名/消息文本/步数/轮数按
project_id随机化，避免变体之间只差一个常量的假绿。

本runner只是生成器（generate_test.py会以0..7调用它）：模板工程自身必须能编译，
故`del(super)`被拒绝这一反例放在negative_tests/neg_del_super.vla（由
run_negative_test.py跑），本模板的注释里指向它。
"""

import os
import random
import sys


WRAP_NAMES = ["Bundle", "Wallet", "Packet", "Crate", "Capsule", "Vessel"]
TICK_NAMES = ["Tick", "Beacon", "Ledger", "Signal", "Marker", "Sentry"]
UPART_NAMES = ["RawPart", "BarePart", "FlatPart", "PlainPart", "BluntPart"]
BARE_NAMES = ["NakedBundle", "BareCrate", "PlainVessel", "OpenWallet", "RawPacket"]
UNSAFE_NAMES = ["RawCounter", "BareCounter", "FlatCounter", "BluntCounter"]
THROWER_NAMES = ["Grenade", "Mine", "Fuse", "Sparker", "Blast"]
STOP_NAMES = ["armed", "ready", "live", "primed"]
BOOM_NAMES = ["explode", "burst", "blast", "erupt"]
TOUCH_NAMES = ["peek", "probe", "observe", "inspect"]
MERGE_NAMES = ["mergeOutcome", "unwindOutcome", "dtorOutcome", "chainOutcome"]
ROUND_NORM_NAMES = ["walkNormal", "loopNormal", "spinNormal", "runNormal"]
ROUND_UNWIND_NAMES = ["walkUnwind", "loopUnwind", "spinUnwind", "runUnwind"]
ROUND_BARE_NAMES = ["walkBare", "loopBare", "spinBare", "runBare"]
# 子类一族（二.2）：wrapper/unsafe 的基类与子类、同作用域兄弟对象的析构必达（二.10）
WBASE_NAMES = ["CoreShell", "BaseWrap", "RootCapsule", "BaseVessel"]
WSUB_NAMES = ["DerivedShell", "SubWrap", "LeafCapsule", "SubVessel"]
UBASE_NAMES = ["RawBase", "BareRoot", "FlatBase", "PlainRoot"]
USUB_NAMES = ["RawLeaf", "BareSub", "FlatLeaf", "PlainSub"]
SIB_BOOM_NAMES = ["SibBoom", "TwinBlast", "PairFuse", "MateSparker"]
SIB_QUIET_NAMES = ["SibQuiet", "TwinCalm", "PairHush", "MateStill"]
SIB_PROBE_NAMES = ["siblingOutcome", "pairOutcome", "twinOutcome", "mateOutcome"]
SIB_MSG_POOL = ["sibling-throw", "twin-boom", "pair-thrown", "mate-primary"]
NAME_POOL = ["alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel"]
OLD_MSG_POOL = ["old-primary", "first-thrown", "earlier-message", "primary-first"]
DTOR_MSG_POOL = ["dtor-wins", "destructor-throw", "later-thrown", "dtor-primary"]
PAYLOAD_POOL = ["payload-1", "payload-2", "payload-3", "payload-4"]
STEP_CHOICES = (2, 3, 4)
N_CHOICES = (300, 400, 500)
TAG_CHOICES = (3, 5, 7, 9)
BOUND = 4096
WARM = 10


def build(project_id: str) -> dict:
    pid: int = int(project_id)
    random.seed(pid)
    steps: int = STEP_CHOICES[pid % len(STEP_CHOICES)]
    n: int = N_CHOICES[pid % len(N_CHOICES)]
    tag: int = TAG_CHOICES[pid % len(TAG_CHOICES)]
    step_lines: str = "\n".join(
        "        cpart { dt_steps = dt_steps + 1; }" for _ in range(steps))
    return {
        "WRAP": random.choice(WRAP_NAMES),
        "TICK": random.choice(TICK_NAMES),
        "UPART": random.choice(UPART_NAMES),
        "BARE": random.choice(BARE_NAMES),
        "UNSAFE": random.choice(UNSAFE_NAMES),
        "THROWER": random.choice(THROWER_NAMES),
        "STOP": random.choice(STOP_NAMES),
        "BOOM": random.choice(BOOM_NAMES),
        "TOUCH": random.choice(TOUCH_NAMES),
        "MERGE_PROBE": random.choice(MERGE_NAMES),
        "ROUND_NORM": random.choice(ROUND_NORM_NAMES),
        "ROUND_UNWIND": random.choice(ROUND_UNWIND_NAMES),
        "ROUND_BARE": random.choice(ROUND_BARE_NAMES),
        "WBASE": random.choice(WBASE_NAMES),
        "WSUB": random.choice(WSUB_NAMES),
        "UBASE": random.choice(UBASE_NAMES),
        "USUB": random.choice(USUB_NAMES),
        "SIB_BOOM": random.choice(SIB_BOOM_NAMES),
        "SIB_QUIET": random.choice(SIB_QUIET_NAMES),
        "SIB_PROBE": random.choice(SIB_PROBE_NAMES),
        "SIB_MSG": random.choice(SIB_MSG_POOL),
        "NAME_A": random.choice(NAME_POOL),
        "NAME_B": random.choice(NAME_POOL),
        "NAME_C": random.choice(NAME_POOL),
        "OLD_MSG": random.choice(OLD_MSG_POOL),
        "DTOR_MSG": random.choice(DTOR_MSG_POOL),
        "PAYLOAD": random.choice(PAYLOAD_POOL),
        "STEP_LINES": step_lines,
        "STEPS": str(steps),
        "N": str(n),
        "WARM": str(WARM),
        "BOUND": str(BOUND),
        "TAG": str(tag),
        "LOG_FILE": f"destructors_{pid}_log.txt",
        "PID": str(pid),
    }


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_dir = os.path.join(project_root, "template", "destructors")
    output_dir = os.path.join(project_root, "template_projects", f"destructors_{project_id}")

    os.makedirs(output_dir, exist_ok=True)

    template_path = os.path.join(template_dir, "destructors.vla")
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()

    for key, value in build(project_id).items():
        content = content.replace("${" + key + "}", value)

    output_path = os.path.join(output_dir, "destructors.vla")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(content)

    print(f"Generated: {output_path}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python destructors.py <project_id>")
        sys.exit(1)
    generate(sys.argv[1])
