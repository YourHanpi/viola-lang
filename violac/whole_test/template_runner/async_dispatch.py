"""Random filler for the async_dispatch test template (见.ai_changes/0.1/201-196.txt).

Usage:
    python async_dispatch.py <project_id>

Generates: template_projects/async_dispatch_<project_id>/async_dispatch.vla
"""

import os
import random
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "async_dispatch", "async_dispatch.vla")
    output_dir = os.path.join(project_root, "template_projects", f"async_dispatch_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()
    random.seed(int(project_id))
    a = random.randint(1, 99)
    b = random.randint(1, 99)
    c = random.randint(1, 99)
    d = random.randint(1, 99)
    # 越界下标取数组长度之后的位置（数组长度为3）
    content = content.replace("${PID}", str(project_id))
    content = content.replace("${A}", str(a))
    content = content.replace("${B}", str(b))
    content = content.replace("${C}", str(c))
    content = content.replace("${D}", str(d))
    content = content.replace("${BAD_INDEX}", str(3 + random.randint(1, 5)))
    # 串行化探针里方法体内的sleep毫秒数（见.ai_changes/0.1/244二.1）：要能让
    # "未退化时紧随其后的读取看不到结果"成立，取值远大于线程调度开销
    content = content.replace("${SERIAL_MS}", "120")
    with open(os.path.join(output_dir, "async_dispatch.vla"), "w", encoding="utf-8") as f:
        f.write(content)
    print(f"Generated: {os.path.join(output_dir, 'async_dispatch.vla')}")


if __name__ == "__main__":
    generate(sys.argv[1] if len(sys.argv) > 1 else "0")
