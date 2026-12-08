"""第261轮探索修复的回归模板填充器（见.ai_changes/0.1/261五·D1..D5）。

Usage:
    python regress261.py <project_id>

Generates: template_projects/regress261_<project_id>/regress261.vla

覆盖：泛型体内调用函数值成员（D3）、泛型函数默认形参`T[] = []`（D4）、
接口多继承与经父接口分派（D5）、抽象类实现接口时把方法留给子类（D5）、
泛型实例的合法协变（D2的合法侧）。8个变体只改变数值与名字后缀。
反例（散落catch/finally、协变表示不同、接口漏实现）在negative_tests里。
"""

import os
import random
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "regress261", "regress261.vla")
    output_dir = os.path.join(project_root, "template_projects", f"regress261_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()

    rng = random.Random(int(project_id) * 104729 + 261)
    a, b, c = rng.sample(range(1, 40), 3)
    arg_in = rng.randint(1, 20)
    inc_by = rng.randint(1, 9)
    offset = rng.randint(0, 30)
    va, vb, vc = rng.sample(range(10, 90), 3)
    k = rng.randint(1, 6)
    side = rng.randint(2, 7)
    v = rng.randint(1, 50)
    default_offset = rng.randint(0, 20)
    pid = project_id
    substitutions = {
        "${PID}": pid,
        "${HOLDER}": f"R261Holder{pid}",
        "${INC}": f"r261Inc{pid}",
        "${USE_IT}": f"r261UseIt{pid}",
        "${WRAP}": f"R261Wrap{pid}",
        "${SUM_LEN}": f"r261SumLen{pid}",
        "${SUM_LEN2}": f"r261SumLen2{pid}",
        "${IA}": f"R261IA{pid}",
        "${IB}": f"R261IB{pid}",
        "${IC}": f"R261IC{pid}",
        "${IMPL}": f"R261Impl{pid}",
        "${ISHAPE}": f"R261IShape{pid}",
        "${SHAPE}": f"R261Shape{pid}",
        "${SQUARE}": f"R261Square{pid}",
        "${CBASE}": f"R261CBase{pid}",
        "${CCHILD}": f"R261CChild{pid}",
        "${GBOX}": f"R261GBox{pid}",
        "${INC_BY}": str(inc_by),
        "${ARG_IN}": str(arg_in),
        "${OFFSET}": str(offset),
        "${DEFAULT_OFFSET}": str(default_offset),
        "${A}": str(a),
        "${B}": str(b),
        "${C}": str(c),
        "${VA}": str(va),
        "${VB}": str(vb),
        "${VC}": str(vc),
        "${K}": str(k),
        "${SIDE}": str(side),
        "${V}": str(v),
        "${LABEL_USEIT}": f"fnval member in generic function #{pid}",
        "${LABEL_WRAP}": f"fnval member in generic class method #{pid}",
        "${LABEL_DEFAULT_EMPTY}": f"generic T[] default [] #{pid}",
        "${LABEL_DEFAULT_GIVEN}": f"generic T[] default overridden #{pid}",
        "${LABEL_DEFAULT_LITERAL}": f"generic T[] default literal #{pid}",
        "${LABEL_DEFAULT_STRING}": f"generic string[] default overridden #{pid}",
        "${LABEL_IFACE_C}": f"multi-extends own methods #{pid}",
        "${LABEL_IFACE_CB}": f"multi-extends inherited method via C #{pid}",
        "${LABEL_IFACE_B}": f"multi-extends dispatch via B #{pid}",
        "${LABEL_IFACE_A}": f"multi-extends dispatch via A #{pid}",
        "${LABEL_ABS_SCALED}": f"abstract class calls interface method #{pid}",
        "${LABEL_ABS_UP}": f"abstract class dispatch upward #{pid}",
        "${LABEL_ABS_IFACE}": f"abstract class via interface #{pid}",
        "${LABEL_COV_CLASS}": f"generic covariance class args #{pid}",
        "${LABEL_COV_ALIAS}": f"generic covariance alias args #{pid}",
    }
    for key, value in substitutions.items():
        content = content.replace(key, value)
    remaining = [line for line in content.split("\n") if "${" in line]
    if remaining:
        raise SystemExit(f"Unsubstituted placeholders in regress261 template: {remaining[:3]}")
    with open(os.path.join(output_dir, "regress261.vla"), "w", encoding="utf-8") as f:
        f.write(content)


if __name__ == "__main__":
    generate(sys.argv[1] if len(sys.argv) > 1 else "0")
