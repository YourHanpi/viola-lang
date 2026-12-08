"""第269轮UnicodeError族的回归模板填充器（见.ai_changes/0.1/269二.9）。

Usage:
    python regress269exc.py <project_id>

Generates: template_projects/regress269exc_<project_id>/regress269exc.vla

覆盖：UnicodeError/UnicodeEncodeError/UnicodeDecodeError三个新异常类的类型名
（运行期虚表$name）、what()文本、$parent链捕获矩阵（catch (UnicodeError)接两个
子类、catch (ValueError)接全族、兄弟类/其它族接不住）、(as T)族内转换、以及
cpart经运行库raiseKind按类别抛出的native路径。8个变体只改变名字后缀与消息文本。
"""

import os
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "regress269exc", "regress269exc.vla")
    output_dir = os.path.join(project_root, "template_projects", f"regress269exc_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()

    pid = project_id
    substitutions = {
        "${PID}": pid,
        "${LEVELFN}": f"exc269Level{pid}",
        "${LEVELCHECK}": f"exc269LevelCheck{pid}",
        "${NEGATIVE}": f"exc269Negative{pid}",
        "${ERRBASE}": f"errBase{pid}",
        "${ERRENC}": f"errEnc{pid}",
        "${ERRDEC}": f"errDec{pid}",
        "${CAUGHT_A}": f"caughtA{pid}",
        "${CAUGHT_B}": f"caughtB{pid}",
        "${CAUGHT_C}": f"caughtC{pid}",
        "${CAUGHT_D}": f"caughtD{pid}",
        "${CAUGHT_E}": f"caughtE{pid}",
        "${CAST_OK}": f"castOk{pid}",
        "${CAST_BAD}": f"castBad{pid}",
        "${CAST_BASE}": f"castBase{pid}",
        "${CAST_BASE2}": f"castBase2{pid}",
        "${CAST_UP}": f"castUp{pid}",
        "${CAST_UP2}": f"castUp2{pid}",
        "${CAST_SIB}": f"castSib{pid}",
        "${NATIVE_A}": f"nativeA{pid}",
        "${NATIVE_B}": f"nativeB{pid}",
        "${NATIVE_C}": f"nativeC{pid}",
        "${MSG_BASE}": f"unicode error #{pid}",
        "${MSG_ENC}": f"'ascii' codec can't encode character '\\u4e2d' in position 3 #{pid}",
        "${MSG_DEC}": f"'utf-8' codec can't decode byte 0xff in position 5 #{pid}",
        "${MSG_VALUE}": f"plain value error #{pid}",
        "${MSG_NATIVE_DEC}": f"'utf-16' codec can't decode bytes: odd length #{pid}",
        "${MSG_NATIVE_ENC}": f"'latin-1' codec can't encode character '\\U0001f600' #{pid}",
        "${MSG_NATIVE_BASE}": f"unicode error from native #{pid}",
    }
    for key, value in substitutions.items():
        content = content.replace(key, value)
    if "${" in content:
        raise SystemExit(f"regress269exc: unsubstituted placeholder in generated source: "
                         f"{content[content.index('${'):][:60]}")
    output_path = os.path.join(output_dir, "regress269exc.vla")
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        f.write(content)
    print(output_path)


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python regress269exc.py <project_id>")
        return
    generate(sys.argv[1])


if __name__ == "__main__":
    main()
