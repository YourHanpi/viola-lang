"""Random filler for the strings_hunt test template（见.ai_changes/0.1/209）.

Usage:
    python strings_hunt.py <project_id> [<project_id> ...]
    （可一次给出多个工程号，如：python strings_hunt.py 0 1 2 3 4 5 6 7）

Generates: template_projects/strings_hunt_<project_id>/main.vla

字符串是**UTF-16码元数组**（手册"字符串"一节），故本runner把每个字符串先编成
码元序列（u16），再在这条码元序列上独立复算模板里的每一条断言：

  * 长度/下标/切片/反转：码元序列上的下标与切片（负步长与CPython一致）；
  * 查找与计数：码元序列上的朴素匹配（find/rfind/count，未命中给4294967295，
    空needle按CPython的 0/len/len+1）；
  * 分隔与合并：码元序列上的split/rsplit（含maxsplit与不重叠的从右匹配）、
    join（含空数组、空元素、空分隔符）；
  * 替换：码元序列上的非重叠替换（count省略=全部、0=不替换、过大=全部）；
  * 去空白/去字符集：码元序列上的两端裁剪；
  * 大小写与判断族：**只处理ASCII**的实现口径（非ASCII码元原样保留、
    空串除isascii/isprintable外一律false、非BMP的代理码元不算字母数字）；
  * 补齐：ljust/rjust/zfill（宽度按码元数、填充串只取首个码元、填充串为空时
    退回空格、zfill把正负号留在最前）；
  * 数值：int()/int(base)/float()、fromInt()/fromInt(base)/fromFloat() 的
    文本形式（base为0时退回十进制），以及各基本类型toString的文本。

ASCII数据另用CPython自身做一次交叉核对（split/rsplit/find/rfind/count/strip/
ljust等），即"实现口径"与"CPython口径"在ASCII上必须一致——不一致处按实测口径
断言并在模板标签里标[实测]（.ai_changes/0.1/209列了这些分歧）。

self_check在替换**完毕**的文本上重新检查：没有残留占位符、runner提供的每个
占位符模板里真的用到、每条断言都带了依据标签（[手册]/[string.h]/[CPython]/
[实测]），并数出断言条数。

随机数种子固定为 project_id + 2090，同一project_id重复生成的结果一致。
"""

import io
import os
import random
import re
import shutil
import sys

# ==================== 码元层工具 ====================

CJK = "中"          # 一个BMP非ASCII字符（一个码元）
EMOJI = "\U0001F600"    # 一个非BMP字符（两个码元：高代理+低代理）
ACCENT = "éÉ"  # Latin-1的e/E（大小写转换只处理ASCII，故原样保留）
POOL = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
LOWER = "abcdefghijklmnopqrstuvwxyz"
DIGITS = "0123456789"
WS_UNITS = {0x20, 0x09, 0x0A, 0x0D, 0x0B, 0x0C}
NOT_FOUND = 4294967295


def u16(text: str) -> list[int]:
    """字符串 -> UTF-16码元序列（BMP外的字符是两个码元）。"""
    data = text.encode("utf-16-le")
    return [data[i] | (data[i + 1] << 8) for i in range(0, len(data), 2)]


def s16(units) -> str:
    """UTF-16码元序列 -> 字符串（孤立代理用surrogatepass保住）。"""
    data = bytearray()
    for unit in units:
        data.append(unit & 0xFF)
        data.append((unit >> 8) & 0xFF)
    return bytes(data).decode("utf-16-le", "surrogatepass")


def du(units) -> str:
    """码元序列渲染成"[1,2,3]"（与模板的${DUMP_UNITS}一致）。"""
    return "[" + ",".join(str(unit) for unit in units) + "]"


def ds(text: str) -> str:
    """字符串按码元渲染（与模板的${DUMP_STR}一致）。"""
    return du(u16(text))


def da(items) -> str:
    """string[]渲染成"<个数:元素|元素>"（与模板的${DUMP_ARR}一致）。"""
    return "<" + str(len(items)) + ":" + "|".join(items) + ">"


def walk(text: str) -> str:
    """逐码元遍历的渲染（与模板的${WALK_FN}一致）。

    孤立代理不能再走一次utf-16编解码（Python会拒绝），故单个码元直接用数字渲染。
    """
    return "".join("[" + str(unit) + "]." for unit in u16(text))


def upper_units(units):
    return [unit - 32 if 0x61 <= unit <= 0x7A else unit for unit in units]


def lower_units(units):
    return [unit + 32 if 0x41 <= unit <= 0x5A else unit for unit in units]


def swap_units(units):
    result = []
    for unit in units:
        if 0x61 <= unit <= 0x7A:
            result.append(unit - 32)
        elif 0x41 <= unit <= 0x5A:
            result.append(unit + 32)
        else:
            result.append(unit)
    return result


def find_u(hay, needle, start=0):
    """码元序列上的最左匹配；空needle给start（与CPython的find同口径）。"""
    if not needle:
        return start
    for index in range(start, len(hay) - len(needle) + 1):
        if hay[index:index + len(needle)] == needle:
            return index
    return NOT_FOUND


def rfind_u(hay, needle):
    """码元序列上的最右匹配；空needle给len(hay)。"""
    if not needle:
        return len(hay)
    for index in range(len(hay) - len(needle), -1, -1):
        if hay[index:index + len(needle)] == needle:
            return index
    return NOT_FOUND


def count_u(hay, needle):
    """不重叠计数；空needle给len(hay)+1（与CPython同口径）。"""
    if not needle:
        return len(hay) + 1
    total = 0
    index = 0
    while index <= len(hay) - len(needle):
        if hay[index:index + len(needle)] == needle:
            total += 1
            index += len(needle)
        else:
            index += 1
    return total


def split_positions(hay, sep, maxsplit, from_right):
    """分隔符的匹配位置（不重叠；from_right时从右往左找，最多maxsplit个）。"""
    positions = []
    size = len(sep)
    if from_right:
        index = len(hay) - size
        while index >= 0:
            if (maxsplit is None or len(positions) < maxsplit) and \
                    hay[index:index + size] == sep:
                positions.append(index)
                index -= size
            else:
                index -= 1
        positions.reverse()
    else:
        index = 0
        while index <= len(hay) - size:
            if (maxsplit is None or len(positions) < maxsplit) and \
                    hay[index:index + size] == sep:
                positions.append(index)
                index += size
            else:
                index += 1
    return positions


def split_u(hay, sep, maxsplit=None, from_right=False):
    """split/rsplit的口径（空分隔符由模板自己断言报错文本，这里不调用）。"""
    positions = split_positions(hay, sep, maxsplit, from_right)
    parts = []
    start = 0
    for position in positions:
        parts.append(hay[start:position])
        start = position + len(sep)
    parts.append(hay[start:])
    return parts


def replace_u(hay, old, new, count=None):
    """非重叠替换：count省略=全部、0=不替换、过大=全部（与实测口径一致）。"""
    if not old or count == 0:
        return list(hay)
    result = []
    index = 0
    done = 0
    while index <= len(hay) - len(old):
        if (count is None or done < count) and hay[index:index + len(old)] == old:
            result.extend(new)
            index += len(old)
            done += 1
        else:
            result.append(hay[index])
            index += 1
    result.extend(hay[index:])
    return result


def lstrip_u(units, charset=None):
    """去掉前导；charset为None时按ASCII空白（与isspace同一集合）。"""
    allowed = WS_UNITS if charset is None else set(charset)
    start = 0
    while start < len(units) and units[start] in allowed:
        start += 1
    return list(units[start:])


def rstrip_u(units, charset=None):
    """去掉后继；charset为None时按ASCII空白。"""
    allowed = WS_UNITS if charset is None else set(charset)
    end = len(units)
    while end > 0 and units[end - 1] in allowed:
        end -= 1
    return list(units[:end])


def strip_u(units, charset=None):
    """两端裁剪（=先lstrip再rstrip）。"""
    return rstrip_u(lstrip_u(units, charset), charset)


def ljust_u(units, width, fill):
    fill_unit = fill[0] if fill else 0x20
    return list(units) + [fill_unit] * max(0, width - len(units))


def rjust_u(units, width, fill):
    fill_unit = fill[0] if fill else 0x20
    return [fill_unit] * max(0, width - len(units)) + list(units)


def zfill_u(units, width):
    if len(units) >= width:
        return list(units)
    zeros = [0x30] * (width - len(units))
    if units and units[0] in (0x2B, 0x2D):     # 正负号留在最前
        return [units[0]] + zeros + list(units[1:])
    return zeros + list(units)


def is_alpha_u(units):
    return bool(units) and all(0x41 <= unit <= 0x5A or 0x61 <= unit <= 0x7A
                               for unit in units)


def is_digit_u(units):
    return bool(units) and all(0x30 <= unit <= 0x39 for unit in units)


def is_alnum_u(units):
    return bool(units) and all(0x30 <= unit <= 0x39 or 0x41 <= unit <= 0x5A
                               or 0x61 <= unit <= 0x7A for unit in units)


def is_space_u(units):
    return bool(units) and all(unit in WS_UNITS for unit in units)


def is_lower_u(units):
    has_lower = any(0x61 <= unit <= 0x7A for unit in units)
    has_upper = any(0x41 <= unit <= 0x5A for unit in units)
    return has_lower and not has_upper


def is_upper_u(units):
    has_lower = any(0x61 <= unit <= 0x7A for unit in units)
    has_upper = any(0x41 <= unit <= 0x5A for unit in units)
    return has_upper and not has_lower


def is_printable_u(units):
    """码元全在0x20..0x7E之外不算（0x7F与C0控制符不可打印；代理码元可打印）。"""
    return all(unit >= 0x20 and unit != 0x7F or unit >= 0x80 for unit in units)


def is_identifier_u(units):
    """C99标识符：首码元是字母/下划线或非ASCII（代理码元除外），其余可带数字。"""
    if not units:
        return False
    for index, unit in enumerate(units):
        surrogate = 0xD800 <= unit <= 0xDFFF
        letter = 0x41 <= unit <= 0x5A or 0x61 <= unit <= 0x7A
        digit = 0x30 <= unit <= 0x39
        if surrogate:
            return False
        if index == 0:
            if not (letter or unit == 0x5F or unit >= 0x80):
                return False
        else:
            if not (letter or digit or unit == 0x5F or unit >= 0x80):
                return False
    return True


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "strings_hunt", "strings_hunt.vla")
    output_dir = os.path.join(project_root, "template_projects", f"strings_hunt_{project_id}")
    os.makedirs(output_dir, exist_ok=True)

    random.seed(int(project_id) + 2090)
    pid = project_id

    def name(base: str) -> str:
        return f"{base}{pid}"

    # ===================== 1. 随机数据 =====================
    n_a = random.randint(8, 14)
    a_letters = [random.choice(POOL) for _ in range(n_a)]
    if not any(char in DIGITS for char in a_letters):       # 保证isalpha()为false
        a_letters[0] = random.choice(DIGITS)
    if not any(char in LOWER for char in a_letters):        # 保证有可大写的小写字母
        a_letters[1] = random.choice(LOWER)
    main_str = "".join(a_letters)

    b_len = random.randint(1, 3)
    b_pos = random.randint(1, n_a - b_len - 1)
    needle = main_str[b_pos:b_pos + b_len]
    absent = "".join(random.sample([char for char in POOL if char not in main_str], 2))
    repl = "".join(random.choice(POOL) for _ in range(random.randint(1, 3)))
    token = lambda: "".join(random.choice(POOL) for _ in range(random.randint(1, 3)))

    m_pre = random.randint(0, 2)
    m_suf = random.randint(0, 2)
    mix_str = main_str[:m_pre] + CJK + EMOJI + main_str[n_a - m_suf:] if m_suf else \
        main_str[:m_pre] + CJK + EMOJI
    e_idx = m_pre                      # 中在MIX里的下标
    e_idx_hi = m_pre + 1               # 高代理
    e_idx_lo = m_pre + 2               # 低代理
    e_idx_end = m_pre + 3

    nul_str = main_str[0] + "\0" + main_str[1]
    sp_str = "  " + main_str + "  "
    xw_str = "xx" + main_str + "xx"
    col_str = token() + "," + token() + ",," + token() + ","
    two = token()
    q_char = random.choice([char for char in POOL if char not in two])
    mv_str = two + q_char + two + q_char + two
    word = "".join(random.choice(LOWER) for _ in range(random.randint(3, 6)))
    plain_digits = "".join(random.choice(DIGITS) for _ in range(random.randint(2, 5)))
    float_text = str(random.randint(1, 99)) + "." + random.choice(["5", "25", "75"])
    hex_value = random.randint(0x10, 0xFFFF)
    hex_text = format(hex_value, "x")
    bin_value = random.randint(2, 31)
    bin_text = format(bin_value, "b")

    idx1 = random.randint(1, n_a - 1)
    neg_idx = -random.randint(1, n_a - 1)
    neg_oor = -(n_a + 1)
    slc_a = random.randint(0, 2)
    slc_b = random.randint(slc_a + 1, n_a)
    w = n_a + 3
    k_repeat = 41 + 3 * int(project_id)
    n_long = n_a * k_repeat
    long_i = (k_repeat - 1) * n_a + 2
    long_lo, long_hi = long_i, long_i + 3
    mv_n = 5
    iv = random.randint(100, 99999)
    neg_iv = -iv
    i32_val = -random.randint(1000, 2000000000)
    neg_i64 = -9007199254740993
    u8_val, u16_val, u32_val = 200, 60000, 4000000000
    u64_val = 1234567890123456789
    f64_val = 12.75
    arg_val = 7

    prefix = main_str[:random.randint(1, 2)]
    suffix = main_str[-random.randint(1, 2):]
    strip_set = main_str[0] + ("" if main_str[-1] == main_str[0] else main_str[-1])

    # ===================== 2. 期望值（码元序列上复算） =====================
    a_u = u16(main_str)
    mix_u = u16(mix_str)
    nul_u = u16(nul_str)
    sp_u = u16(sp_str)
    xw_u = u16(xw_str)
    mv_u = u16(mv_str)
    hex_u = u16(hex_text)
    n_long_units = n_a * k_repeat

    long_u = a_u * k_repeat
    long_repl_u = replace_u(long_u, u16(needle), u16(repl), 1)
    long_up_u = upper_units(long_u)

    sub: dict[str, str] = {}
    sub.update({
        "${PID}": pid,

        "${CHECK_FN}": name("check"),
        "${FAIL_FN}": name("unreachable"),
        "${DUMP_UNITS_FROM}": name("dumpUnitsFrom"),
        "${DUMP_UNITS}": name("dumpUnits"),
        "${DUMP_STR}": name("dumpStr"),
        "${DUMP_ARR_FROM}": name("dumpArrFrom"),
        "${DUMP_ARR}": name("dumpArr"),
        "${WALK_FN}": name("walk"),
        "${REV_STR_FN}": name("revStr"),
        "${FIRST_FN}": name("first"),
        "${JOIN_FN}": name("joinAll"),
        "${NO_TS}": name("NoToStr"),
        "${MEMBER}": name("Holder"),

        "${A}": name("mainStr"),
        "${MIX}": name("mixStr"),
        "${NUL}": name("nulStr"),
        "${SP}": name("spStr"),
        "${XW}": name("xwStr"),
        "${COL}": name("colStr"),
        "${MV}": name("mvStr"),
        "${WORD}": name("word"),
        "${DIGITS}": name("digits"),
        "${FLOAT_STR}": name("floatText"),
        "${SPACE}": name("spaceStr"),
        "${TAB_STR}": name("tabStr"),
        "${LOWER_MIX}": name("lowerMix"),
        "${UPPER_WORD}": name("upperWord"),
        "${UPPER_MIX}": name("upperMix"),
        "${NL_STR}": name("nlStr"),
        "${ID_UNDERSCORE}": name("idUnderscore"),
        "${ID_SPACE}": name("idSpace"),
        "${ACCENT}": name("accent"),
        "${CJK}": name("cjk"),
        "${HEX_STR}": name("hexText"),
        "${HEX_PREFIX_STR}": name("hexPrefix"),
        "${HEX_OUT_STR}": name("hexUpper"),
        "${DEC_STR}": name("decText"),
        "${BIN_STR}": name("binText"),
        "${SP_NUM_STR}": name("spNum"),
        "${NEG_NUM_STR}": name("negNum"),
        "${FLT_STR}": name("fltText"),
        "${EXP_STR}": name("expText"),
        "${MIXED_NUM}": name("mixedNum"),
        "${I32}": name("i32Val"),
        "${NEG_I64}": name("negI64"),
        "${U8}": name("u8Val"),
        "${U16}": name("u16Val"),
        "${U32}": name("u32Val"),
        "${U64}": name("u64Val"),
        "${F64}": name("f64Val"),
        "${ARG}": name("argVal"),
        "${UNITS}": name("units"),
        "${PARTS}": name("parts"),
        "${LONG}": name("longStr"),
        "${HOLDER}": name("holder"),
        "${NO_TS_VAR}": name("plain"),
        "${EXC}": name("exc"),

        "${A_VAL}": main_str,
        "${MIX_VAL}": mix_str,
        "${NUL_VAL}": main_str[0] + chr(92) + "0" + main_str[1],
        "${SP_VAL}": sp_str,
        "${XW_VAL}": xw_str,
        "${COL_VAL}": col_str,
        "${MV_VAL}": mv_str,
        "${WORD_VAL}": word,
        "${DIGITS_VAL}": plain_digits,
        "${FLOAT_STR_VAL}": plain_digits + "." + plain_digits,
        "${SPACE_VAL}": " ",
        "${TAB_STR_VAL}": chr(92) + "t",
        "${LOWER_MIX_VAL}": word + plain_digits,
        "${UPPER_WORD_VAL}": word.upper(),
        "${UPPER_MIX_VAL}": word.upper() + plain_digits,
        "${NL_STR_VAL}": word[0] + chr(92) + "n" + word[1],
        "${ID_UNDERSCORE_VAL}": "_" + word + plain_digits,
        "${ID_SPACE_VAL}": word + " " + word,
        "${ACCENT_VAL}": ACCENT,
        "${CJK_VAL}": CJK,
        "${HEX_STR_VAL}": hex_text,
        "${HEX_PREFIX_STR_VAL}": "0x" + hex_text,
        "${HEX_OUT_STR_VAL}": hex_text.upper(),
        "${DEC_STR_VAL}": str(hex_value),
        "${BIN_STR_VAL}": bin_text,
        "${SP_NUM_STR_VAL}": " " + plain_digits,
        "${NEG_NUM_STR_VAL}": "-" + plain_digits,
        "${FLT_STR_VAL}": float_text,
        "${EXP_STR_VAL}": "1.25e1",
        "${MIXED_NUM_VAL}": plain_digits + "xyz",
        "${I32_VAL}": str(i32_val),
        "${NEG_I64_VAL}": str(neg_i64),
        "${U8_VAL}": str(u8_val),
        "${U16_VAL}": str(u16_val),
        "${U32_VAL}": str(u32_val),
        "${U64_VAL}": str(u64_val),
        "${F64_VAL}": str(f64_val),
        "${ARG_VAL}": str(arg_val),

        "${B_VAL}": needle,
        "${MISS_VAL}": absent,
        "${R_VAL}": repl,
        "${Q_VAL}": q_char,
        "${BANG}": "!",
        "${ZERO_ESC}": chr(92) + "0",
        "${M1}": token(),
        "${M2}": token(),
        "${PREFIX_VAL}": prefix,
        "${SUFFIX_VAL}": suffix,
        "${STRIP_SET_VAL}": strip_set,
        "${EMOJI}": EMOJI,

        "${N_A}": str(n_a),
        "${N_MIX}": str(len(mix_u)),
        "${N_NUL}": str(len(nul_u)),
        "${N_SP}": str(len(sp_u)),
        "${IDX1}": str(idx1),
        "${NEG_IDX}": str(neg_idx),
        "${NEG_OOR}": str(neg_oor),
        "${E_IDX}": str(e_idx),
        "${E_IDX_HI}": str(e_idx_hi),
        "${E_IDX_LO}": str(e_idx_lo),
        "${E_IDX_END}": str(e_idx_end),
        "${SLC_A}": str(slc_a),
        "${SLC_B}": str(slc_b),
        "${W}": str(w),
        "${N_A_MINUS_1}": str(n_a - 1),
        "${N_A_PLUS_1}": str(n_a + 1),
        "${K}": str(k_repeat),
        "${N_LONG}": str(n_long_units),
        "${LONG_I}": str(long_i),
        "${LONG_LO}": str(long_lo),
        "${LONG_HI}": str(long_hi),
        "${PARTS_LAST}": str(len(split_u(a_u, u16(needle))) - 1),
        "${N_PART0}": str(len(split_u(a_u, u16(needle))[0])),
        "${N_PART_LAST}": str(len(split_u(a_u, u16(needle))[-1])),
        "${MV_N}": str(mv_n),
        "${IV}": str(iv),
        "${NEG_IV}": str(neg_iv),
        "${I64_MIN}": "-9223372036854775807 - 1",
        "${I64_MAX}": "9223372036854775807",
        "${FLT_IV}": str(f64_val),
        "${FLT_BIG}": "1e20",
        "${CLASS_NAME}": "main." + name("NoToStr"),
        "${CLASS_MIN_LEN}": str(len("(main." + name("NoToStr") + "@") + 1),
    })
    for index in range(1, 6):
        sub[f"${{T{index}}}"] = name(f"try{index}")

    # 期望值：码元转储
    sub.update({
        "${U_A}": ds(main_str),
        "${U_MIX}": ds(mix_str),
        "${U_MIX_REV}": du(mix_u[::-1]),
        "${U_MIX_EMOJI}": du(mix_u[e_idx_hi:e_idx_end]),
        "${U_MIX_CJK}": du([mix_u[e_idx]]),
        "${U_MIX_CJK_EMOJI}": du(mix_u[e_idx:e_idx_end]),
        "${U_MIX_HI}": du([mix_u[e_idx_hi]]),
        "${U_MIX_LO}": du([mix_u[e_idx_lo]]),
        "${U_MIX_CJK0}": str(mix_u[e_idx]),
        "${U_MIX_HI0}": str(mix_u[e_idx_hi]),
        "${U_MIX_LO0}": str(mix_u[e_idx_lo]),
        "${U_UNITS_HEAD}": du(mix_u[0:2]),
        "${U_UNITS_PAIR}": du(mix_u[e_idx_hi:e_idx_end]),
        "${U_A_I}": du([a_u[idx1]]),
        "${U_A_NEG}": du([a_u[neg_idx]]),
        "${U_A_0}": du([a_u[0]]),
        "${U_TAIL2}": du(a_u[-2:]),
        "${U_TAIL3}": du(a_u[-3:]),
        "${U_SLICE}": du(a_u[slc_a:slc_b]),
        "${U_HEAD}": du(a_u[:slc_b]),
        "${U_FROM}": du(a_u[slc_a:]),
        "${U_REV}": du(a_u[::-1]),
        "${U_REV2}": du(a_u[::-2]),
        "${U_NEG100_2}": du(a_u[-100:2]),
        "${U_SP}": ds(s16(strip_u(sp_u, u16(absent)))),
        "${U_SP_STRIP}": ds(s16(strip_u(sp_u))),
        "${U_SP_L}": ds(s16(lstrip_u(sp_u))),
        "${U_SP_R}": ds(s16(rstrip_u(sp_u))),
        "${U_XW_S}": ds(s16(strip_u(xw_u, u16("x")))),
        "${U_XW_L}": ds(s16(lstrip_u(xw_u, u16("x")))),
        "${U_XW_R}": ds(s16(rstrip_u(xw_u, u16("x")))),
        "${U_A_STRIP_SET}": ds(s16(strip_u(a_u, u16(strip_set)))),
        "${U_A_UP}": ds(s16(upper_units(a_u))),
        "${U_A_LO}": ds(s16(lower_units(a_u))),
        "${U_A_SW}": ds(s16(swap_units(a_u))),
        "${U_MIX_UP}": ds(s16(upper_units(mix_u))),
        "${U_MIX_SW}": ds(s16(swap_units(mix_u))),
        "${U_ACCENT}": ds(ACCENT),
        "${U_CJK}": ds(CJK),
        "${U_NUL}": ds(nul_str),
        "${U_NUL_UP}": ds(s16(upper_units(nul_u))),
        "${U_NUL_REPL}": ds(s16(replace_u(nul_u, u16("\0"), u16(repl)))),
        "${U_NUL_HEAD}": du(nul_u[0:2]),
        "${U_A_BANG}": ds(main_str + "!"),
        "${U_A_X2}": ds(main_str * 2),
        "${U_A_X2_REV}": du((a_u * 2)[::-1]),
        "${U_A_PLUS_EMOJI}": ds(main_str + EMOJI),
        "${U_A_LJ}": ds(s16(ljust_u(a_u, w, u16("-")))),
        "${U_A_RJ}": ds(s16(rjust_u(a_u, w, u16("-")))),
        "${U_A_ZF}": ds(s16(zfill_u(a_u, w))),
        "${U_A_ONE_PAD}": ds(main_str + "-"),
        "${U_A_LJ_MULTI}": ds(s16(ljust_u(a_u, w, u16("ab")))),
        "${U_A_LJ_EMPTY}": ds(s16(ljust_u(a_u, w, u16("")))),
        "${U_EMPTY_LJ}": ds(s16(ljust_u([], w, u16("-")))),
        "${U_EMPTY_ZF}": ds(s16(zfill_u([], w))),
        "${U_ZF_NEG}": ds(s16(zfill_u(u16("-12"), w))),
        "${U_ZF_POS}": ds(s16(zfill_u(u16("+12"), w))),
        "${U_REPL_ALL}": ds(s16(replace_u(a_u, u16(needle), u16(repl)))),
        "${U_REPL_DEL}": ds(s16(replace_u(a_u, u16(needle), []))),
        "${U_MV}": ds(mv_str),
        "${U_MV_C1}": ds(s16(replace_u(mv_u, u16(q_char), u16(repl), 1))),
        "${U_MV_ALL}": ds(s16(replace_u(mv_u, u16(q_char), u16(repl), mv_n))),
        "${U_MIX_STRIP_CJK}": ds(s16(strip_u(mix_u, u16(CJK)))),
        "${U_MIX_REPL}": ds(s16(replace_u(mix_u, u16(EMOJI), u16(repl)))),
        "${U_PART0}": ds(s16(split_u(a_u, u16(needle))[0])),
        "${U_PART0_UP}": ds(s16(upper_units(split_u(a_u, u16(needle))[0]))),
        "${U_PART_LAST_0}": du([split_u(a_u, u16(needle))[-1][0]]),
        "${U_LONG_I}": du([long_u[long_i]]),
        "${U_LONG_SL}": du(long_u[long_lo:long_hi]),
        "${U_LONG_REPL1}": du(long_repl_u[:n_a]),
    })

    # 逐码元遍历的渲染
    sub["${W_A}"] = walk(main_str)
    sub["${W_MIX}"] = walk(mix_str)

    # 期望值：分隔/合并（元素都是ASCII，故直接写文本）
    parts_a = split_u(a_u, u16(needle))
    sub.update({
        "${S_SP1}": da([s16(part) for part in parts_a]),
        "${S_SP1_N}": str(len(parts_a)),
        "${S_SP1M1}": da([s16(part) for part in split_u(a_u, u16(needle), 1)]),
        "${S_SP_MISS}": da([main_str]),
        "${S_SP0}": da([main_str]),
        "${S_SP_COL}": da([s16(part) for part in split_u(u16(col_str), u16(","))]),
        "${S_SP_COL2}": da([s16(part) for part in split_u(u16(col_str), u16(","), 2)]),
        "${S_RSP_COL2}": da([s16(part) for part in split_u(u16(col_str), u16(","), 2, True)]),
        "${S_SP_MIX}": da([s16(part) for part in split_u(mix_u, u16(EMOJI))]),
        "${S_SP_ALL}": da(["", ""]),
        "${S_JOIN2}": ds(sub["${M1}"] + "-" + sub["${M2}"]),
        "${S_JOIN11}": ds("-"),
        "${S_JOIN_EMPTYSEP}": ds(sub["${M1}"] + sub["${M2}"]),
        "${S_JOIN_ONE}": ds(sub["${M1}"]),
        "${S_JOIN_RT}": ds(main_str),
        "${S_NUL_SPLIT}": da([s16(part) for part in split_u(nul_u, u16("\0"))]),
    })

    # 期望值：数字与文本形式
    sub.update({
        "${F_FIND}": str(find_u(a_u, u16(needle))),
        "${F_RFIND}": str(rfind_u(a_u, u16(needle))),
        "${F_INDEX}": str(find_u(a_u, u16(needle))),
        "${F_RINDEX}": str(rfind_u(a_u, u16(needle))),
        "${F_COUNT}": str(count_u(a_u, u16(needle))),
        "${F_COUNT_EMPTY}": str(len(a_u) + 1),
        "${F_RFIND_EMPTY}": str(len(a_u)),
        "${F_MIX_FIND}": str(find_u(mix_u, u16(EMOJI))),
        "${F_LONG_FIND}": str(find_u(long_u, u16(needle))),
        "${F_LONG_RFIND}": str(rfind_u(long_u, u16(needle))),
        "${F_LONG_COUNT}": str(count_u(long_u, u16(needle))),
        "${F_LONG_PARTS}": str(len(split_u(long_u, u16(needle)))),
        "${HEX_V}": str(hex_value),
        "${DEC_V}": str(hex_value),
        "${BIN_V}": str(bin_value),
        "${SP_NUM_V}": str(int(plain_digits)),
        "${NEG_NUM_V}": str(-int(plain_digits)),
        "${FLT_V}": str(float(float_text)),
        "${EXP_V}": "12.5",
        "${IV_S}": str(iv),
        "${IV_S16}": format(iv, "x"),
        "${IV_S2}": format(iv, "b"),
        "${IV_S0}": str(iv),
        "${NEG_IV_S}": str(neg_iv),
        "${NEG_IV_S16}": "-" + format(iv, "x"),
        "${I64_MIN_S}": str(-9223372036854775808),
        "${I64_MAX_S}": str(9223372036854775807),
        "${FLT_IV_S}": str(f64_val),
        "${FLT_BIG_S}": "1e+20",
        "${I32_S}": str(i32_val),
        "${NEG_I64_S}": str(neg_i64),
        "${U8_S}": str(u8_val),
        "${U16_S}": str(u16_val),
        "${U32_S}": str(u32_val),
        "${U64_S}": str(u64_val),
        "${F64_S}": str(f64_val),
    })

    # ===================== 3. 用CPython交叉核对ASCII口径 =====================
    cross_check(main_str, needle, repl, col_str, mul_str=mv_str, q_char=q_char,
                xw_str=xw_str, sp_str=sp_str, strip_set=strip_set, width=w,
                long_text=main_str * k_repeat,
                join_parts=[sub["${M1}"], sub["${M2}"]])

    # ===================== 4. 写文件与自检 =====================
    with io.open(template_path, "r", encoding="utf-8") as handle:
        template_text = handle.read()
    content = template_text
    for key, value in sub.items():
        content = content.replace(key, value)
    content = split_main_sections(content)

    out_path = os.path.join(output_dir, "main.vla")
    with io.open(out_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(content)
    checks = self_check(content, template_text, sub, name("check"), name("unreachable"))

    # 模板目录里不应留下编译缓存（别让它跟着模板一起进入仓库快照）
    for leftover in ("__viola_cache__", "__log__"):
        shutil.rmtree(os.path.join(project_root, "template", "strings_hunt", leftover),
                      ignore_errors=True)

    print(f"Generated: {output_dir}/  ({checks} assertions)")


def cross_check(main_str, needle, repl, col_str, mul_str, q_char, xw_str, sp_str,
                strip_set, width, long_text, join_parts) -> None:
    """用CPython对ASCII数据复算一遍：本文件的码元实现与CPython必须一致。

    这是"两套独立算法互相印证"——上面所有期望值都走码元序列，这里再走CPython的
    字符串方法；两者在ASCII数据上必须逐字节相同。实现与CPython的分歧不在这里
    放行，而是**根本不进这条通道**：那些断言（index/rindex未命中、空old的replace、
    空填充串的ljust、非ASCII的大小写与判断族）的期望值由码元模型直接给出，模板
    标签写[实测]。
    """
    unit_parts = lambda text, sep, maxsplit=None, right=False: \
        [s16(part) for part in split_u(u16(text), u16(sep), maxsplit, right)]
    assert main_str.split(needle) == unit_parts(main_str, needle), "split与CPython不一致"
    assert main_str.split(needle, 1) == unit_parts(main_str, needle, 1), "split(maxsplit)与CPython不一致"
    assert col_str.split(",") == unit_parts(col_str, ","), "split(空字段)与CPython不一致"
    assert col_str.split(",", 0) == unit_parts(col_str, ",", 0), "split(0)与CPython不一致"
    assert col_str.split(",", 2) == unit_parts(col_str, ",", 2), "split(maxsplit)与CPython不一致"
    assert col_str.rsplit(",", 2) == unit_parts(col_str, ",", 2, True), "rsplit(maxsplit)与CPython不一致"
    assert needle * 2 + needle == s16(u16(needle) * 3), "重复的needle自检"
    assert main_str.find(needle) == find_u(u16(main_str), u16(needle)), "find与CPython不一致"
    assert main_str.rfind(needle) == rfind_u(u16(main_str), u16(needle)), "rfind与CPython不一致"
    assert main_str.count(needle) == count_u(u16(main_str), u16(needle)), "count与CPython不一致"
    assert main_str.find("") == 0 and main_str.rfind("") == len(main_str), "空needle口径不一致"
    assert main_str.count("") == len(main_str) + 1, "空needle计数与CPython不一致"
    assert long_text.find(needle) == find_u(u16(long_text), u16(needle)), "长串find与CPython不一致"
    assert long_text.rfind(needle) == rfind_u(u16(long_text), u16(needle)), "长串rfind与CPython不一致"
    assert long_text.count(needle) == count_u(u16(long_text), u16(needle)), "长串count与CPython不一致"
    assert xw_str.strip("x") == s16(strip_u(u16(xw_str), u16("x"))), "strip(chars)与CPython不一致"
    assert xw_str.lstrip("x") == s16(lstrip_u(u16(xw_str), u16("x"))), "lstrip(chars)与CPython不一致"
    assert xw_str.rstrip("x") == s16(rstrip_u(u16(xw_str), u16("x"))), "rstrip(chars)与CPython不一致"
    assert sp_str.strip() == s16(strip_u(u16(sp_str))), "strip()与CPython不一致"
    assert sp_str.lstrip() == s16(lstrip_u(u16(sp_str))), "lstrip()与CPython不一致"
    assert sp_str.rstrip() == s16(rstrip_u(u16(sp_str))), "rstrip()与CPython不一致"
    assert "\t x \t".strip() == s16(strip_u(u16("\t x \t"))), "strip()去制表符与CPython不一致"
    assert main_str.strip(strip_set) == s16(strip_u(u16(main_str), u16(strip_set))), \
        "strip集合与CPython不一致"
    assert main_str.upper() == s16(upper_units(u16(main_str))), "upper与CPython不一致"
    assert main_str.lower() == s16(lower_units(u16(main_str))), "lower与CPython不一致"
    assert main_str.swapcase() == s16(swap_units(u16(main_str))), "swapcase与CPython不一致"
    assert main_str.ljust(width, "-") == s16(ljust_u(u16(main_str), width, u16("-"))), \
        "ljust与CPython不一致"
    assert main_str.rjust(width, "-") == s16(rjust_u(u16(main_str), width, u16("-"))), \
        "rjust与CPython不一致"
    assert main_str.zfill(width) == s16(zfill_u(u16(main_str), width)), "zfill与CPython不一致"
    assert "-12".zfill(width) == s16(zfill_u(u16("-12"), width)), "zfill符号与CPython不一致"
    assert "+12".zfill(width) == s16(zfill_u(u16("+12"), width)), "zfill正号与CPython不一致"
    assert "".zfill(width) == s16(zfill_u([], width)), "空串zfill与CPython不一致"
    assert "".ljust(width, "-") == s16(ljust_u([], width, u16("-"))), "空串ljust与CPython不一致"
    assert mul_str.replace(q_char, repl, 1) == s16(replace_u(u16(mul_str), u16(q_char),
                                                             u16(repl), 1)), \
        "replace(count=1)与CPython不一致"
    assert mul_str.replace(q_char, repl, 5) == s16(replace_u(u16(mul_str), u16(q_char),
                                                             u16(repl), 5)), \
        "replace(count过大)与CPython不一致"
    assert mul_str.replace(q_char, repl, 0) == s16(replace_u(u16(mul_str), u16(q_char),
                                                             u16(repl), 0)), \
        "replace(count=0)与CPython不一致"
    assert main_str.replace(needle, repl) == s16(replace_u(u16(main_str), u16(needle), u16(repl))), \
        "replace与CPython不一致"
    assert main_str.replace(needle, "") == s16(replace_u(u16(main_str), u16(needle), [])), \
        "replace(删除)与CPython不一致"
    assert "-".join(join_parts) == s16(u16(join_parts[0] + "-" + join_parts[1])), "join与CPython不一致"
    assert "-".join(["", ""]) == "-", "空元素join与CPython不一致"
    assert (main_str * 2)[::-1] == s16((u16(main_str) * 2)[::-1]), "repeat后反转与CPython不一致"
    assert s16(u16(long_text)) == long_text, "长串的码元往返不一致"


_SECTION_MARKER = re.compile(r"^\s*// =+ .* =+\s*$")


def split_main_sections(content: str) -> str:
    """把 main 的函数体按分节注释拆成多个小函数（见.ai_changes/0.1/209）。

    304 条断言全写在一个 main 里时，生成的 C 里 main 是**单个巨型函数**，
    zig cc（LLVM）在 -O2 下优化它的耗时是超线性的（同类模板 stdlib_hunt 实测
    单变体 >30 分钟，超过跑板的 C 编译超时）。拆成"每节一个函数"后每个函数都
    小得多、-O2 编译回到分钟级；断言、顺序与期望值都不变。

    本模板的 main 开头有一批只供读取的局部量（string/整型/浮点，共 38 行），
    各节都要用，故把这段"序言"复制到每个分节函数的开头（都是纯声明、无副作用；
    每节各自创建/释放一次这些字符串，代价可忽略）。
    """
    lines: list[str] = content.split("\n")
    start: int = -1
    for index, line in enumerate(lines):
        if line.startswith("sq main() -> () {"):
            start = index
            break
    if start < 0:
        return content
    end: int = -1
    for index in range(len(lines) - 1, start, -1):
        if lines[index].rstrip() == "}":
            end = index
            break
    if end < 0:
        return content
    body: list[str] = lines[start + 1:end]
    first_marker: int = len(body)
    for index, line in enumerate(body):
        if _SECTION_MARKER.match(line):
            first_marker = index
            break
    prologue: list[str] = [line for line in body[:first_marker] if line.strip() != ""]
    chunks: list[list[str]] = []
    current: list[str] = []
    for line in body[first_marker:]:
        if _SECTION_MARKER.match(line) and current:
            chunks.append(current)
            current = [line]
        else:
            current.append(line)
    chunks.append(current)
    functions: list[str] = []
    calls: list[str] = []
    for index, chunk in enumerate(chunks):
        while chunk and chunk[-1].strip() == "":
            chunk.pop()
        if not any(line.strip() for line in chunk):
            continue
        name: str = "huntSection%d" % index
        functions.append("sq %s() -> () {\n%s\n}" % (name, "\n".join(prologue + chunk)))
        calls.append("    %s();" % name)
    head: str = "\n".join(lines[:start])
    tail: str = "\n".join(lines[end + 1:])
    pieces: list[str] = [head, "\n\n".join(functions), "sq main() -> () {", "\n".join(calls), "}"]
    if tail.strip() != "":
        pieces.append(tail)
    return "\n".join(pieces)


def self_check(content: str, template_text: str, sub: dict, check_fn: str,
               fail_fn: str) -> int:
    """核对替换完毕的模板：无残留占位符、占位符都被用到、每条断言都有依据标签。"""
    remaining = sorted({part.split("}")[0] for part in content.split("${")[1:]})
    if remaining:
        raise SystemExit(f"ERROR: unresolved placeholders: {remaining}")

    unused = sorted(key for key in sub if key not in template_text)
    if unused:
        raise SystemExit(f"ERROR: placeholders provided but never used: {unused}")

    # 标签是断言的依据来源（见各断言的方括号后缀）：[223]是本仓.ai_changes/0.1/的编号，
    # 与"[实测]"同类（225轮补：模板里已有12条[223]断言，此前不在允许表内，
    # 生成器每次都先写好文件再以rc=1退出——文件本身可用，但调用方会误以为生成失败）
    tags = ("[手册]", "[string.h]", "[CPython]", "[实测]", "[string.c]", "[223]")
    problems = []
    checks = 0
    for match in re.finditer(r"(?m)^[ \t]*" + re.escape(check_fn) + r"\(", content):
        tail = content[match.end():]
        end = tail.index('");') + 1        # 连同收尾的引号一起取，标签才是完整串
        labels = re.findall(r'"([^"]*)"', tail[:end])
        label = labels[-1] if labels else ""
        checks += 1
        if not any(tag in label for tag in tags):
            problems.append(label)
    if problems:
        raise SystemExit("ERROR: assertions without an evidence tag: "
                         f"{sorted(set(problems))}")
    markers = len(re.findall(r"(?m)^[ \t]*" + re.escape(fail_fn) + r"\(", content))
    if checks < 100 or markers < 1:
        raise SystemExit(f"ERROR: {checks} assertions / {markers} unreachable-markers found, "
                         "the template lost its checks?")
    print(f"self-check: {checks} assertions ({markers} unreachable-markers), "
          "all placeholders used and tagged")
    return checks


if __name__ == "__main__":
    for argument in (sys.argv[1:] or ["0"]):
        generate(argument)
