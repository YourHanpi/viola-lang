"""第269轮 os.scandir/os.walk 的回归模板填充器（见.ai_changes/0.1/269）。

Usage:
    python newapi269os.py <project_id>

Generates: template_projects/newapi269os_<project_id>/newapi269os.vla

覆盖 scandir（name/path/类型谓词、空目录、FileNotFoundError、
NotADirectoryError、符号链接三种形态）与 walk（topdown/followlinks、
失败即抛口径）及两者的异步调用。8个变体只改变数值与文件名后缀。
"""

import os
import random
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "newapi269os", "newapi269os.vla")
    output_dir = os.path.join(project_root, "template_projects", f"newapi269os_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()

    rng = random.Random(int(project_id) * 104729 + 2690)
    a = rng.randint(1, 120)
    b = rng.randint(121, 240)
    pid = project_id
    substitutions = {
        "${PID}": pid,
        "${A}": str(a),
        "${B}": str(b),
        "${LABEL_SCANDIR_COUNT}": f"scandir entry count #{pid}",
        "${LABEL_SCANDIR_NAME_PATH}": f"scandir name and path #{pid}",
        "${LABEL_SCANDIR_FILE_KIND}": f"scandir file kind #{pid}",
        "${LABEL_SCANDIR_DIR_KIND}": f"scandir dir kind #{pid}",
        "${LABEL_SCANDIR_EMPTY}": f"scandir empty directory #{pid}",
        "${LABEL_SCANDIR_MISSING}": f"scandir missing FileNotFoundError #{pid}",
        "${LABEL_SCANDIR_EMPTY_PATH}": f"scandir empty path FileNotFoundError #{pid}",
        "${LABEL_SCANDIR_NOTDIR}": f"scandir file NotADirectoryError #{pid}",
        "${LABEL_LINK_FILE}": f"symlink to file kind #{pid}",
        "${LABEL_LINK_DIR}": f"symlink to dir kind #{pid}",
        "${LABEL_LINK_DANGLING}": f"dangling symlink kind #{pid}",
        "${LABEL_WALK_LENGTH}": f"walk topdown length #{pid}",
        "${LABEL_WALK_FIRST_ROOT}": f"walk first is root #{pid}",
        "${LABEL_WALK_ROOT_DIRCOUNT}": f"walk root dirnames count #{pid}",
        "${LABEL_WALK_ROOT_CONTENT}": f"walk root content #{pid}",
        "${LABEL_WALK_ROOT_LINKS}": f"walk root links content #{pid}",
        "${LABEL_WALK_LINK_NOT_FOLLOWED}": f"walk symlink dir not followed #{pid}",
        "${LABEL_WALK_SUB_CONTENT}": f"walk sub content #{pid}",
        "${LABEL_WALK_DEEP_EMPTY}": f"walk deep empty #{pid}",
        "${LABEL_WALK_FOLLOW_LENGTH}": f"walk followlinks length #{pid}",
        "${LABEL_WALK_FOLLOW_FIRST}": f"walk followlinks first is root #{pid}",
        "${LABEL_WALK_LINK_FOLLOWED}": f"walk symlink dir followed #{pid}",
        "${LABEL_WALK_BOTTOM_LENGTH}": f"walk bottom-up length #{pid}",
        "${LABEL_WALK_BOTTOM_LAST}": f"walk bottom-up last is root #{pid}",
        "${LABEL_WALK_BOTTOM_CONTENT}": f"walk bottom-up content #{pid}",
        "${LABEL_WALK_MISSING}": f"walk missing throws #{pid}",
        "${LABEL_ASYNC_SCANDIR}": f"async scandir #{pid}",
        "${LABEL_ASYNC_WALK}": f"async walk #{pid}",
        "${LABEL_ASYNC_ISDIR}": f"async is_dir #{pid}",
    }
    for key, value in substitutions.items():
        content = content.replace(key, value)
    if "${" in content:
        raise SystemExit(f"newapi269os: unsubstituted placeholder in generated source: "
                         f"{content[content.index('${'):][:60]}")
    output_path = os.path.join(output_dir, "newapi269os.vla")
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        f.write(content)
    print(output_path)


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python newapi269os.py <project_id>")
        return
    generate(sys.argv[1])


if __name__ == "__main__":
    main()
