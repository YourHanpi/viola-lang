"""Random filler for the async wait-point placement template.

Usage:
    python async_wait_point.py <project_id>

Generates: template_projects/async_wait_point_<project_id>/async_wait_point.vla

见template/async_wait_point/async_wait_point.vla的文件头说明（.ai_changes/0.1/237：
等待点=变量的首次使用处，任务异常由包围该使用的try接住）。变体只影响两个随机
取值（成功任务的返回值与分支条件），断言集合不随变体变化；8个变体都应PASS。
"""

import os
import random
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "async_wait_point", "async_wait_point.vla")
    output_dir = os.path.join(project_root, "template_projects", f"async_wait_point_{project_id}")

    os.makedirs(output_dir, exist_ok=True)

    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()

    random.seed(int(project_id))

    # 成功任务的返回值：取正数，便于与"失败任务的默认值0"区分（sec2/sec10/sec11）
    value1 = random.randint(1, 9999)
    value2 = random.randint(1, 9999)
    content = content.replace("${V1}", str(value1))
    content = content.replace("${V2}", str(value2))
    # 唯一名不用加后缀：每个工程是独立编译的完整程序
    content = content.replace("${PID}", project_id)

    output_path = os.path.join(output_dir, "async_wait_point.vla")
    with open(output_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python async_wait_point.py <project_id>")
        sys.exit(1)
    generate(sys.argv[1])
