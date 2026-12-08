"""第269轮 file.truncate/fileno 与文本模式通用换行翻译的回归模板填充器
（见.ai_changes/0.1/269，268.txt二.7与二.8答复"可以"）。

Usage:
    python newapi269io.py <project_id>

Generates: template_projects/newapi269io_<project_id>/newapi269io.vla

覆盖 file.truncate（默认/缩小/扩展/负size/只读/关闭后）、file.fileno、
通用换行翻译（\r\n、孤立\r、混排、限长\r待决、readline(size)、二进制不受影响、
seek重置）与异步调用。8个变体只改变数值、名字后缀与临时文件名。
"""

import os
import random
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "newapi269io", "newapi269io.vla")
    output_dir = os.path.join(project_root, "template_projects", f"newapi269io_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()

    rng = random.Random(int(project_id) * 104729 + 2690)
    small = rng.randint(3, 6)
    big = rng.randint(8, 12)
    pid = project_id
    substitutions = {
        "${PID}": pid,
        "${SMALL}": str(small),
        "${BIG}": str(big),
        "${REMOVE}": f"r269ioRemove{pid}",
        "${LABEL_TRUNC_DEFAULT}": f"file.truncate default position #{pid}",
        "${LABEL_TRUNC_SHRINK}": f"file.truncate shrink #{pid}",
        "${LABEL_TRUNC_EXTEND}": f"file.truncate extend #{pid}",
        "${LABEL_TRUNC_ZEROS}": f"file.truncate extend zeros #{pid}",
        "${LABEL_TRUNC_NEG}": f"file.truncate negative OSError #{pid}",
        "${LABEL_TRUNC_CLOSED}": f"file.truncate closed ValueError #{pid}",
        "${LABEL_TRUNC_READONLY}": f"file.truncate readonly UnsupportedOperation #{pid}",
        "${LABEL_ASYNC_TRUNC}": f"async file.truncate #{pid}",
        "${LABEL_FILENO}": f"file.fileno #{pid}",
        "${LABEL_ASYNC_FILENO}": f"async file.fileno #{pid}",
        "${LABEL_FILENO_CLOSED}": f"file.fileno closed ValueError #{pid}",
        "${LABEL_NL_READ}": f"newline translate read #{pid}",
        "${LABEL_NL_READLINE1}": f"newline readline CRLF #{pid}",
        "${LABEL_NL_READLINE2}": f"newline readline lone CR #{pid}",
        "${LABEL_NL_READLINE3}": f"newline readline LF #{pid}",
        "${LABEL_NL_READLINE4}": f"newline readline tail CR #{pid}",
        "${LABEL_NL_READLINE_EOF}": f"newline readline EOF #{pid}",
        "${LABEL_NL_READLINES}": f"newline readlines #{pid}",
        "${LABEL_NL_BOUND1}": f"newline bounded read hold CR #{pid}",
        "${LABEL_NL_BOUND2}": f"newline bounded read merge CRLF #{pid}",
        "${LABEL_NL_BOUND3}": f"newline bounded read lone CR #{pid}",
        "${LABEL_NL_BOUND4}": f"newline bounded read tail #{pid}",
        "${LABEL_NL_BOUND5}": f"newline bounded read flush CR at EOF #{pid}",
        "${LABEL_NL_SIZE1}": f"newline readline(size) hold CR #{pid}",
        "${LABEL_NL_SIZE2}": f"newline readline(size) merge CRLF #{pid}",
        "${LABEL_NL_SIZE3}": f"newline readline(size) tail #{pid}",
        "${LABEL_NL_BINARY}": f"newline binary readBytes unaffected #{pid}",
        "${LABEL_NL_SEEK_BOUND}": f"newline bounded read before seek #{pid}",
        "${LABEL_NL_SEEK_RESET}": f"newline seek resets newline state #{pid}",
        "${LABEL_NL_EOF_CR}": f"newline EOF lone CR #{pid}",
        "${LABEL_NL_EOF_CRLF}": f"newline EOF CRLF #{pid}",
        "${LABEL_NL_MAC1}": f"newline lone CR first line #{pid}",
        "${LABEL_NL_MAC2}": f"newline lone CR second line #{pid}",
        "${LABEL_ASYNC_NL}": f"async newline translate read #{pid}",
    }
    for key, value in substitutions.items():
        content = content.replace(key, value)
    if "${" in content:
        raise SystemExit(f"newapi269io: unsubstituted placeholder in generated source: "
                         f"{content[content.index('${'):][:60]}")
    output_path = os.path.join(output_dir, "newapi269io.vla")
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        f.write(content)
    print(output_path)


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python newapi269io.py <project_id>")
        return
    generate(sys.argv[1])


if __name__ == "__main__":
    main()
