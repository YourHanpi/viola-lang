# -*- coding: utf-8 -*-
"""把探针a5_isident导出的isidentifier接受表与词法层（编译器）逐码点对照。

背景（见.ai_changes/0.1/206一.6(b)）：运行库的string.isidentifier()原先只认ASCII，
与语言的标识符规则不一致。改动后它必须与词法层一致：首码元＝ASCII字母/下划线/
C99标识符字母表的BMP字母；续接码元另加ASCII数字0-9；非BMP码元（代理区）一律不可。

对照的两侧：
  运行库侧：探针a5_isident输出的两行十六进制位图（每个码点1位，4个码点=1个十六进制
            字符，低位在前）：IDMAP_FIRST＝该码元能否作首码元（单码元串的
            isidentifier）、IDMAP_CONT＝能否作续接码元（"a"+该码元的isidentifier）。
  编译器侧：violac/src/frontend/lexer.py的_is_identifier_start（首码元）与
            标识符状态机的续接转移 LETTER|DIGIT|"_"（见__identifier_states_list，
            其中DIGIT只对ASCII数字给出，见_get_char_token）。

用法：
    python scratch_runner.py scratch_projects/a5_isident --show > out.txt
    python build_tools/lib_tools/compare_isidentifier.py out.txt

退出码：差异为0时0，否则1。
"""
import io
import os
import re
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO_ROOT, "violac", "src"))

from frontend.lexer import _is_identifier_start  # noqa: E402

sys.path.insert(0, os.path.join(REPO_ROOT, "build_tools", "lib_tools"))
from gen_c99_ident_table import collect_lexer_ranges  # noqa: E402

BMP_SIZE = 0x10000
HEX_CHARS_PER_MAP = BMP_SIZE // 4


def parse_map(line: str, label: str) -> list[bool]:
    """把一行"标签 十六进制位图"解析为按码点索引的布尔列表。"""
    fields = line.split()
    if len(fields) != 2 or fields[0] != label:
        raise SystemExit(f"无法解析{label}行：{line[:60]!r}")
    text = fields[1].strip()
    if len(text) != HEX_CHARS_PER_MAP:
        raise SystemExit(f"{label}的位图长度应为{HEX_CHARS_PER_MAP}，实为{len(text)}")
    bits: list[bool] = []
    for ch in text:
        nibble = int(ch, 16)
        for i in range(4):
            bits.append(bool((nibble >> i) & 1))
    return bits


def lexer_sets() -> tuple[list[bool], list[bool]]:
    """词法层的两张接受表：首码元、续接码元。"""
    start: list[bool] = []
    cont: list[bool] = []
    for cp in range(BMP_SIZE):
        ch = chr(cp)
        is_start = _is_identifier_start(ch)
        start.append(is_start)
        # 状态机的续接转移是 LETTER|DIGIT|"_"：DIGIT只对ASCII数字给出
        cont.append(is_start or (ch.isascii() and ch.isdigit()))
    return start, cont


def table_sets() -> tuple[list[bool], list[bool]]:
    """由lexer.py的码点表（即string.c里那份表）直接算出两张表，用于交叉核对。"""
    ranges = collect_lexer_ranges()
    in_table = [False] * BMP_SIZE
    for lo, hi in ranges:
        for cp in range(lo, hi + 1):
            in_table[cp] = True
    start = [in_table[cp] or chr(cp) in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_"
             for cp in range(BMP_SIZE)]
    cont = [start[cp] or chr(cp) in "0123456789" for cp in range(BMP_SIZE)]
    return start, cont


def compare(name: str, actual: list[bool], expected: list[bool]) -> int:
    """逐码点对照，打印统计与差异，返回差异个数。"""
    diff_probe_only = [cp for cp in range(BMP_SIZE) if actual[cp] and not expected[cp]]
    diff_lexer_only = [cp for cp in range(BMP_SIZE) if expected[cp] and not actual[cp]]
    print(f"{name}：运行库接受{sum(actual)}个码点，词法层接受{sum(expected)}个码点，"
          f"差异{len(diff_probe_only) + len(diff_lexer_only)}个"
          f"（仅运行库有{len(diff_probe_only)}个，仅词法层有{len(diff_lexer_only)}个）")
    for label, diff in (("仅运行库有", diff_probe_only), ("仅词法层有", diff_lexer_only)):
        for cp in diff[:10]:
            print(f"    {label}：U+{cp:04X}")
        if len(diff) > 10:
            print(f"    {label}：另有{len(diff) - 10}个")
    return len(diff_probe_only) + len(diff_lexer_only)


def main() -> int:
    if len(sys.argv) < 2:
        raise SystemExit("用法：python compare_isidentifier.py <探针输出文件>")
    text = io.open(sys.argv[1], encoding="utf-8", errors="replace").read()
    first_line = re.search(r"^IDMAP_FIRST (.*)$", text, re.M)
    cont_line = re.search(r"^IDMAP_CONT (.*)$", text, re.M)
    if first_line is None or cont_line is None:
        raise SystemExit("输出里找不到IDMAP_FIRST/IDMAP_CONT两行（用--show运行探针）")
    probe_start = parse_map("IDMAP_FIRST " + first_line.group(1), "IDMAP_FIRST")
    probe_cont = parse_map("IDMAP_CONT " + cont_line.group(1), "IDMAP_CONT")

    lexer_start, lexer_cont = lexer_sets()
    table_start, table_cont = table_sets()

    print("对照（运行库 vs 词法层）：")
    bad = compare("首码元", probe_start, lexer_start)
    bad += compare("续接码元", probe_cont, lexer_cont)

    print("交叉核对（词法层谓词 vs 码点表直接展开）：")
    bad += compare("首码元", lexer_start, table_start)
    bad += compare("续接码元", lexer_cont, table_cont)

    # 非BMP（代理区以外的非BMP码点，以及BMP里的代理码元D800-DFFF）必须一律不可作标识符
    surrogates = [cp for cp in range(0xD800, 0xE000) if probe_start[cp] or probe_cont[cp]]
    print(f"代理码元D800-DFFF：运行库判定的接受个数为{len(surrogates)}（应为0）")
    bad += len(surrogates)

    if bad == 0:
        print("OK：isidentifier与词法层的接受集合逐码点一致（差异0）")
        return 0
    print(f"FAILED：共{bad}处不一致")
    return 1


if __name__ == "__main__":
    sys.exit(main())
