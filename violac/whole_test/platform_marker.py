# -*- coding: utf-8 -*-
"""Platform marker for generated, host-specific whole-test projects."""
import json
import os
import sys

MARKER_NAME: str = ".viola_platform.json"


def current_platform() -> dict[str, str]:
    """Return host fields that can change generated test expectations.

    The stdlib_hunt fixtures also assert getuid/getgid and generate those expected
    values from the account that runs the generator. OS identity alone is therefore
    insufficient on POSIX, where a generated fixture may be reused by a different UID.
    """
    result: dict[str, str] = {"os_name": os.name, "sys_platform": sys.platform}
    if os.name == "posix":
        result["uid"] = str(os.getuid())
        result["gid"] = str(os.getgid())
    return result


def write_platform_marker(projects_dir: str) -> str:
    """Write the host platform beside freshly generated projects."""
    os.makedirs(projects_dir, exist_ok=True)
    path: str = os.path.join(projects_dir, MARKER_NAME)
    with open(path, "w", encoding="utf-8", newline="\n") as marker:
        json.dump(current_platform(), marker, sort_keys=True)
        marker.write("\n")
    return path


def validate_platform_marker(projects_dir: str) -> tuple[bool, str]:
    """Reject missing or cross-platform generated projects before running tests."""
    path: str = os.path.join(projects_dir, MARKER_NAME)
    try:
        with open(path, "r", encoding="utf-8") as marker:
            generated = json.load(marker)
    except (OSError, UnicodeError, ValueError):
        return False, (f"platform marker is missing or invalid at {path}; "
                       "run generate_test.py on this host before run_full_test.py")
    expected = current_platform()
    if generated != expected:
        return False, (f"generated projects target {generated}, current host is {expected}; "
                       "run generate_test.py on this host before run_full_test.py")
    return True, ""


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python platform_marker.py <template_projects_dir>")
        raise SystemExit(2)
    print(write_platform_marker(sys.argv[1]))
