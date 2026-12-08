"""Random filler for the stdlib_deep test template.

Usage:
    python stdlib_deep.py <project_id>

Generates: template_projects/stdlib_deep_<project_id>/stdlib_deep.vla

模板覆盖 viola.math / viola.os / viola.os.path / viola.stat / viola.io /
viola.util.array / viola.util.functools / viola.threads 中 stdlib_full 与
regression 未覆盖的接口，所有断言都对着由本脚本算出的具体数值。
"""

import math
import os
import random
import sys


def _remainder(x: float, y: float) -> float:
    """IEEE 754 取余（舍入到最近的偶数），与 viola.math.remainder 的语义一致。"""
    quotient = x / y
    nearest = math.floor(quotient)
    rest = quotient - nearest
    if rest > 0.5:
        nearest += 1
    elif rest == 0.5:
        nearest += nearest % 2
    return x - nearest * y


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "stdlib_deep", "stdlib_deep.vla")
    output_dir = os.path.join(project_root, "template_projects", f"stdlib_deep_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()

    random.seed(int(project_id))

    # viola.math：整数、组合与距离
    gcd_a = random.randint(12, 90)
    gcd_b = random.randint(12, 90)
    n = random.randint(6, 12)
    k = random.randint(2, n - 2)
    fact_n = random.randint(4, 9)
    scale = random.randint(1, 9)
    sig_x = 3 * scale
    sig_y = 4 * scale

    # viola.math：三角函数与浮点分解
    degrees = random.choice([30, 45, 60, 90, 120, 180, 270])
    frexp_x = 1.5 * 2 ** random.randint(1, 10)
    frexp_mantissa, frexp_exponent = math.frexp(frexp_x)
    modf_integer = random.randint(1, 9)
    modf_fraction = random.choice([0.25, 0.5, 0.75])
    modf_x = modf_integer + modf_fraction
    remainder_x = random.randrange(5, 40, 2)

    # viola.io / viola.os
    text = "".join(random.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(random.randint(6, 14)))
    payload = [random.randint(0, 255) for _ in range(4)]

    # viola.util.array 与 viola.util.functools
    values = [random.randint(2, 40) for _ in range(4)]
    set_value = random.randint(200, 299)
    append_value = random.randint(100, 199)
    insert_value = random.randint(300, 399)

    replacements = {
        "${PID}": str(project_id),
        "${G1}": str(gcd_a),
        "${G2}": str(gcd_b),
        "${GCD}": str(math.gcd(gcd_a, gcd_b)),
        "${LCM}": str(math.lcm(gcd_a, gcd_b)),
        "${N}": str(n),
        "${K}": str(k),
        "${COMB}": str(math.comb(n, k)),
        "${PERM}": str(math.perm(n, k)),
        "${F}": str(fact_n),
        "${FACT}": str(math.factorial(fact_n)),
        "${DEG}": str(degrees),
        "${SX}": str(sig_x),
        "${SY}": str(sig_y),
        "${DIST}": str(5 * scale),
        "${FREXP_X}": repr(frexp_x),
        "${FREXP_MANTISSA}": repr(frexp_mantissa),
        "${FREXP_EXPONENT}": str(frexp_exponent),
        "${MODF_X}": repr(modf_x),
        "${MODF_FRAC}": repr(modf_fraction),
        "${MODF_INT}": repr(float(modf_integer)),
        "${REM_X}": repr(float(remainder_x)),
        "${REM}": repr(_remainder(remainder_x, 2.0)),
        "${TEXT}": text,
        "${TEXT_LEN}": str(len(text)),
        "${B0}": str(payload[0]),
        "${B1}": str(payload[1]),
        "${B2}": str(payload[2]),
        "${B3}": str(payload[3]),
        "${A0}": str(values[0]),
        "${A1}": str(values[1]),
        "${A2}": str(values[2]),
        "${A3}": str(values[3]),
        "${SET_V}": str(set_value),
        "${APPEND_V}": str(append_value),
        "${INSERT_V}": str(insert_value),
        "${ARR_SUM}": str(sum(values)),
        "${THREADS}": str(random.randint(1, 3)),
    }
    for key, value in replacements.items():
        content = content.replace(key, value)

    with open(os.path.join(output_dir, "stdlib_deep.vla"), "w", encoding="utf-8") as f:
        f.write(content)
    print(f"Generated: {os.path.join(output_dir, 'stdlib_deep.vla')}")


if __name__ == "__main__":
    generate(sys.argv[1] if len(sys.argv) > 1 else "0")
