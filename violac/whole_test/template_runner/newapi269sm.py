"""第269轮新增标准库API的回归模板填充器（268.txt二.7答复、见.ai_changes/0.1/269）。

Usage:
    python newapi269sm.py <project_id>

Generates: template_projects/newapi269sm_<project_id>/newapi269sm.vla

覆盖 string（capitalize/title/center/casefold/partition/rpartition）与
math（copysign/fsum/cbrt/expm1/nextafter/ulp），含边界用例与异步调用。
8个变体只改变数值与标签文本。
"""

import os
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "newapi269sm", "newapi269sm.vla")
    output_dir = os.path.join(project_root, "template_projects", f"newapi269sm_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()

    pid = project_id
    substitutions = {
        "${PID}": pid,
        "${LABEL_CAP}": f"capitalize basic #{pid}",
        "${LABEL_CAP_REST}": f"capitalize rest lowered #{pid}",
        "${LABEL_CAP_EMPTY}": f"capitalize empty #{pid}",
        "${LABEL_CAP_SINGLE}": f"capitalize single #{pid}",
        "${LABEL_CAP_DIGIT}": f"capitalize leading digit #{pid}",
        "${LABEL_CAP_NONASCII}": f"capitalize non-ASCII kept #{pid}",
        "${LABEL_TITLE_APOSTROPHE}": f"title apostrophe #{pid}",
        "${LABEL_TITLE_DIGIT}": f"title digits break words #{pid}",
        "${LABEL_TITLE_BASIC}": f"title basic #{pid}",
        "${LABEL_TITLE_EMPTY}": f"title empty #{pid}",
        "${LABEL_TITLE_BOUNDARY}": f"title boundaries #{pid}",
        "${LABEL_CASEFOLD}": f"casefold basic #{pid}",
        "${LABEL_CASEFOLD_MIX}": f"casefold mixed #{pid}",
        "${LABEL_CASEFOLD_EMPTY}": f"casefold empty #{pid}",
        "${LABEL_CASEFOLD_NONASCII}": f"casefold non-ASCII kept #{pid}",
        "${LABEL_CENTER_EVEN}": f"center even margin #{pid}",
        "${LABEL_CENTER_ODD}": f"center odd margin even length #{pid}",
        "${LABEL_CENTER_ODDLEN}": f"center odd margin odd length #{pid}",
        "${LABEL_CENTER_FILL}": f"center fillchar #{pid}",
        "${LABEL_CENTER_SHORT}": f"center short width #{pid}",
        "${LABEL_CENTER_EMPTY}": f"center empty string #{pid}",
        "${LABEL_CENTER_EMPTYFILL}": f"center empty fillchar #{pid}",
        "${LABEL_PART}": f"partition basic #{pid}",
        "${LABEL_PART_MISS}": f"partition not found #{pid}",
        "${LABEL_PART_EMPTY}": f"partition empty string #{pid}",
        "${LABEL_PART_FIRST}": f"partition sep first #{pid}",
        "${LABEL_PART_LAST}": f"partition sep last #{pid}",
        "${LABEL_PART_TWO}": f"partition first occurrence #{pid}",
        "${LABEL_PART_MULTI}": f"partition multi-char sep #{pid}",
        "${LABEL_RPART}": f"rpartition basic #{pid}",
        "${LABEL_RPART_MISS}": f"rpartition not found #{pid}",
        "${LABEL_PART_EMPTYSEP}": f"partition empty separator #{pid}",
        "${LABEL_RPART_EMPTYSEP}": f"rpartition empty separator #{pid}",
        "${LABEL_COPYSIGN}": f"copysign basic #{pid}",
        "${LABEL_COPYSIGN_NAN}": f"copysign nan #{pid}",
        "${LABEL_COPYSIGN_INF}": f"copysign inf and zero #{pid}",
        "${LABEL_COPYSIGN_ZEROSIGN}": f"copysign negative zero sign #{pid}",
        "${LABEL_FSUM_EMPTY}": f"fsum empty #{pid}",
        "${LABEL_FSUM_BASIC}": f"fsum basic #{pid}",
        "${LABEL_FSUM_EXACT}": f"fsum exact rounding #{pid}",
        "${LABEL_FSUM_NOOVERFLOW}": f"fsum order without overflow #{pid}",
        "${LABEL_FSUM_SMALL}": f"fsum 0.1+0.2 #{pid}",
        "${LABEL_FSUM_INF}": f"fsum infinities #{pid}",
        "${LABEL_FSUM_NAN}": f"fsum nan #{pid}",
        "${LABEL_FSUM_OVERFLOW}": f"fsum intermediate overflow to inf #{pid}",
        "${LABEL_FSUM_INFCONFLICT}": f"fsum inf conflict to nan #{pid}",
        "${LABEL_CBRT}": f"cbrt basic #{pid}",
        "${LABEL_CBRT_ZERO}": f"cbrt signed zero #{pid}",
        "${LABEL_CBRT_SPECIAL}": f"cbrt nan and inf #{pid}",
        "${LABEL_EXPM1_ZERO}": f"expm1 zero #{pid}",
        "${LABEL_EXPM1_SMALL}": f"expm1 small #{pid}",
        "${LABEL_EXPM1_SPECIAL}": f"expm1 special #{pid}",
        "${LABEL_EXPM1_OVERFLOW}": f"expm1 overflow to inf #{pid}",
        "${LABEL_NEXTAFTER_MIN}": f"nextafter min denormal #{pid}",
        "${LABEL_NEXTAFTER_DOWN}": f"nextafter downward #{pid}",
        "${LABEL_NEXTAFTER_OVERFLOW}": f"nextafter overflow to inf #{pid}",
        "${LABEL_NEXTAFTER_NEG_OVERFLOW}": f"nextafter negative overflow #{pid}",
        "${LABEL_NEXTAFTER_SPECIAL}": f"nextafter nan and inf #{pid}",
        "${LABEL_ULP_ZERO}": f"ulp zero #{pid}",
        "${LABEL_ULP_ONE}": f"ulp one #{pid}",
        "${LABEL_ULP_MAX}": f"ulp max #{pid}",
        "${LABEL_ULP_SUBNORMAL}": f"ulp subnormal #{pid}",
        "${LABEL_ULP_SPECIAL}": f"ulp nan and inf #{pid}",
        "${LABEL_ASYNC_CAP}": f"async capitalize #{pid}",
        "${LABEL_ASYNC_RPART}": f"async rpartition #{pid}",
        "${LABEL_ASYNC_FSUM}": f"async fsum #{pid}",
        "${LABEL_ASYNC_FSUM_EXACT}": f"async fsum exact #{pid}",
        "${LABEL_ASYNC_COPYSIGN}": f"async copysign #{pid}",
        "${LABEL_ASYNC_ULP}": f"async ulp #{pid}",
        "${LABEL_ASYNC_NEXTAFTER}": f"async nextafter #{pid}",
    }
    for key, value in substitutions.items():
        content = content.replace(key, value)
    if "${" in content:
        raise SystemExit(f"newapi269sm: unsubstituted placeholder in generated source: "
                         f"{content[content.index('${'):][:60]}")
    output_path = os.path.join(output_dir, "newapi269sm.vla")
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        f.write(content)
    print(output_path)


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python newapi269sm.py <project_id>")
        return
    generate(sys.argv[1])


if __name__ == "__main__":
    main()
