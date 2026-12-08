"""第268轮新增标准库API的回归模板填充器（见.ai_changes/0.1/268三、267.txt二.6）。

Usage:
    python newapi268.py <project_id>

Generates: template_projects/newapi268_<project_id>/newapi268.vla

覆盖 math（isclose/isqrt/exp2）、os（getpid/cpu_count/relpath/environ）、
string（removeprefix/removesuffix/encode/decode）、file（seek/tell/flush/close/
readline/readlines/writelines）与 io.open 的 encoding 参数，含异步调用。
8个变体只改变数值、名字后缀与临时文件名。
"""

import os
import random
import sys


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "newapi268", "newapi268.vla")
    output_dir = os.path.join(project_root, "template_projects", f"newapi268_{project_id}")
    os.makedirs(output_dir, exist_ok=True)
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()

    def _region(text: str, begin: str, end: str, keep: bool) -> str:
        """去掉标记行；keep=False时整段删除。"""
        b = text.index(begin)
        e = text.index(end) + len(end)
        body = text[b + len(begin):e - len(end)]
        if not keep:
            body = ""
        return text[:b] + body.lstrip("\n") + text[e:]

    # 哈希表/format的编译代价很高（见.ai_changes/0.1/268.txt五·O10）：完整覆盖
    # 只放在变体0，其余7个变体不导入/不测试，避免整套测试被拖垮。
    keep_hashmap = (project_id == "0")
    content = _region(content, "// @@HASHMAP_IMPORTS_BEGIN",
                      "// @@HASHMAP_IMPORTS_END", keep_hashmap)
    content = _region(content, "// @@HASHMAP_TESTS_BEGIN",
                      "// @@HASHMAP_TESTS_END", keep_hashmap)

    rng = random.Random(int(project_id) * 104729 + 2680)
    a = rng.randint(1, 120)
    b = rng.randint(121, 240)
    pid = project_id
    substitutions = {
        "${PID}": pid,
        "${A}": str(a),
        "${B}": str(b),
        "${REMOVE}": f"r268apiRemove{pid}",
        "${LABEL_ISCLOSE_DEFAULT}": f"isclose default tolerance #{pid}",
        "${LABEL_ISCLOSE_FALSE}": f"isclose false #{pid}",
        "${LABEL_ISCLOSE_ABS}": f"isclose absolute tolerance #{pid}",
        "${LABEL_ISCLOSE_NAN}": f"isclose NaN #{pid}",
        "${LABEL_ISCLOSE_INF}": f"isclose inf #{pid}",
        "${LABEL_ISQRT}": f"isqrt values #{pid}",
        "${LABEL_EXP2}": f"exp2 values #{pid}",
        "${LABEL_ISQRT_NEG}": f"isqrt negative ValueError #{pid}",
        "${LABEL_ISCLOSE_NEG}": f"isclose negative tolerance ValueError #{pid}",
        "${LABEL_ASYNC_ISQRT}": f"async isqrt #{pid}",
        "${LABEL_GETPID}": f"os.getpid #{pid}",
        "${LABEL_CPUCOUNT}": f"os.cpu_count #{pid}",
        "${LABEL_RELPATH_CHILD}": f"os.path.relpath child #{pid}",
        "${LABEL_RELPATH_PARENT}": f"os.path.relpath parent #{pid}",
        "${LABEL_RELPATH_SAME}": f"os.path.relpath same #{pid}",
        "${LABEL_RELPATH_EMPTY}": f"os.path.relpath empty ValueError #{pid}",
        "${LABEL_ENVIRON_HAS}": f"os.environ.has after set #{pid}",
        "${LABEL_ENVIRON_GET}": f"os.environ.get #{pid}",
        "${LABEL_ENVIRON_GETENV}": f"os.getEnv sees environ.set #{pid}",
        "${LABEL_ENVIRON_KEYS}": f"os.environ.keys #{pid}",
        "${LABEL_ENVIRON_UNSET}": f"os.environ.unset #{pid}",
        "${LABEL_ASYNC_GETPID}": f"async os.getpid #{pid}",
        "${LABEL_ASYNC_ENVIRON}": f"async os.environ.has #{pid}",
        "${LABEL_PREFIX}": f"string.removeprefix #{pid}",
        "${LABEL_PREFIX_MISS}": f"string.removeprefix non-match #{pid}",
        "${LABEL_SUFFIX}": f"string.removesuffix #{pid}",
        "${LABEL_SUFFIX_EMPTY}": f"string.removesuffix empty #{pid}",
        "${LABEL_ENCODE_LEN}": f"string.encode UTF-8 length #{pid}",
        "${LABEL_DECODE}": f"string.decode UTF-8 roundtrip #{pid}",
        "${LABEL_DECODE_LATIN1}": f"string.decode latin-1 #{pid}",
        "${LABEL_ENCODE_ASCII}": f"string.encode ascii #{pid}",
        "${LABEL_ENCODE_ASCII_BAD}": f"string.encode ascii invalid #{pid}",
        "${LABEL_DECODE_BAD_UTF8}": f"string.decode invalid UTF-8 #{pid}",
        "${LABEL_UNKNOWN_ENCODING}": f"string.encode unknown encoding #{pid}",
        "${LABEL_ASYNC_PREFIX}": f"async string.removeprefix #{pid}",
        "${LABEL_ASYNC_ENCODE}": f"async string.encode/decode #{pid}",
        "${LABEL_STREAM_TELL}": f"file.tell #{pid}",
        "${LABEL_STREAM_READLINE1}": f"file.readline first line #{pid}",
        "${LABEL_STREAM_READLINE2}": f"file.readline second line #{pid}",
        "${LABEL_STREAM_READLINE3}": f"file.readline tail #{pid}",
        "${LABEL_STREAM_READLINE_EOF}": f"file.readline EOF #{pid}",
        "${LABEL_STREAM_READLINES}": f"file.readlines #{pid}",
        "${LABEL_STREAM_WRITELINES}": f"file.writelines #{pid}",
        "${LABEL_STREAM_SEEK_END}": f"file.seek end #{pid}",
        "${LABEL_STREAM_BAD_WHENCE}": f"file.seek invalid whence #{pid}",
        "${LABEL_STREAM_CLOSED}": f"closed file operations #{pid}",
        "${LABEL_PIPE_SEEK}": f"pipe seek #{pid}",
        "${LABEL_ENCODING_LATIN1}": f"open latin-1 roundtrip #{pid}",
        "${LABEL_ENCODING_UTF16}": f"open utf-16-le roundtrip #{pid}",
        "${LABEL_OPEN_UNKNOWN_ENCODING}": f"open unknown encoding #{pid}",
        "${LABEL_OPEN_ASCII_BAD}": f"open ascii invalid write #{pid}",
        "${LABEL_BINARY_BYTES}": f"open binary bytes unaffected #{pid}",
        "${LABEL_HASHMAP_PUT}": f"hashmap put/replace/get/has #{pid}",
        "${LABEL_HASHMAP_IMMUTABLE}": f"hashmap functional immutability #{pid}",
        "${LABEL_HASHMAP_REMOVE}": f"hashmap remove #{pid}",
        "${LABEL_HASHMAP_ORIGINAL}": f"hashmap original unchanged after remove #{pid}",
        "${LABEL_HASHMAP_SET}": f"hashmap set add/dedup/has #{pid}",
        "${LABEL_FORMAT_NAMED}": f"format positional and named fields #{pid}",
        "${LABEL_FORMAT_ESCAPE}": f"format braces escape #{pid}",
        "${LABEL_FORMAT_INDEX}": f"format explicit indices #{pid}",
        "${LABEL_FORMAT_MISSING_KEY}": f"format missing key LookupError #{pid}",
        "${LABEL_HASHMAP_ASYNC}": f"async hashmap length #{pid}",
        "${LABEL_HASHMAP_ASYNC_STR}": f"async hashmap toString #{pid}",
    }
    for key, value in substitutions.items():
        content = content.replace(key, value)
    if "${" in content:
        raise SystemExit(f"newapi268: unsubstituted placeholder in generated source: "
                         f"{content[content.index('${'):][:60]}")
    output_path = os.path.join(output_dir, "newapi268.vla")
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        f.write(content)
    print(output_path)


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python newapi268.py <project_id>")
        return
    generate(sys.argv[1])


if __name__ == "__main__":
    main()
