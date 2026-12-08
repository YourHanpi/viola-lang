"""Random filler for runtime_check test template.

Usage:
    python runtime_check.py <project_id>

Generates: template_projects/runtime_check_<project_id>/runtime_check.vla

见.ai_changes/0.1/214二.5：模板覆盖"对空对象调用方法"的运行期检查（同步/异步/接口/
继承/闭包/toString），名字与取值按project_id随机化，使各变体的类名与方法名不同
（报错文本里含类名与方法名，随机化可避免变体之间只差一个常量的假绿）。
"""

import os
import random
import sys


IFACE_NAMES = ["Measurable", "Countable", "Trackable", "Scalable", "Sortable", "Reportable"]
METHOD_NAMES = ["score", "level", "weight", "rank", "total", "index"]
BASE_NAMES = ["Sensor", "Widget", "Meter", "Gauge", "Probe", "Counter"]
DERIVED_NAMES = ["SmartSensor", "FastWidget", "TwinMeter", "NeoGauge", "DeepProbe"]


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_dir = os.path.join(project_root, "template", "runtime_check")
    output_dir = os.path.join(project_root, "template_projects", f"runtime_check_{project_id}")

    os.makedirs(output_dir, exist_ok=True)

    template_path = os.path.join(template_dir, "runtime_check.vla")
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()

    random.seed(int(project_id))

    iface = random.choice(IFACE_NAMES)
    method, text_method = random.sample(METHOD_NAMES, 2)
    base, derived = random.choice(BASE_NAMES), random.choice(DERIVED_NAMES)
    bump = f"bump{method.capitalize()}"
    value_a = random.randint(1, 40)
    value_b = random.randint(41, 90)
    delta = random.randint(1, 9)

    content = content.replace("${IFACE}", iface)
    content = content.replace("${IFACE_METHOD_U}", f"Iface{method.capitalize()}")
    content = content.replace("${IFACE_METHOD}", method)
    content = content.replace("${METHOD_U}", f"get{method.capitalize()}")
    content = content.replace("${METHOD}", f"get{method.capitalize()}")
    content = content.replace("${TEXT_METHOD_U}", f"describe{text_method.capitalize()}")
    content = content.replace("${TEXT_METHOD}", f"describe{text_method.capitalize()}")
    content = content.replace("${BUMP_U}", f"Bump{method.capitalize()}")
    content = content.replace("${BUMP}", bump)
    content = content.replace("${BASE}", base)
    content = content.replace("${DERIVED}", derived)
    content = content.replace("${VALUE_A}", str(value_a))
    content = content.replace("${VALUE_B}", str(value_b))
    content = content.replace("${DELTA}", str(delta))
    content = content.replace("${PID}", str(project_id))

    output_path = os.path.join(output_dir, "runtime_check.vla")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(content)

    print(f"Generated: {output_path}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python runtime_check.py <project_id>")
        sys.exit(1)
    generate(sys.argv[1])
