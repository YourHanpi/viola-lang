"""Random filler for the slice_matrix test template（见.ai_changes/0.1/207.txt二.2与208）.

Usage:
    python slice_matrix.py <project_id> [<project_id> ...]
    （可一次给出多个工程号，如：python slice_matrix.py 0 1 2 3 4 5 6 7）

Generates: template_projects/slice_matrix_<project_id>/main.vla

本runner把模板里出现的**每一个**方括号切片表达式在真实CPython里求值
（values[表达式] / digits[表达式]，切片赋值还做一次列表拼接），把结果写进生成的
.vla作为期望值，因此断言检查的是具体的数值与字符串，不是"两边都算错也能通过"的
对称写法。

期望值有三重把关：
  (1) 逐表达式在CPython里求值（本文件的record/slice_of）；
  (2) 对**字面量**表达式，再用runner自己对规格1.2~1.6的独立实现（adjust_bounds、
      hit_indices）算出命中下标，与CPython的求值结果逐元素核对——即验证运行库要
      实现的归一化规则与CPython一致，而不只是"某次求值的恰好结果"；
  (3) self_check在替换**完毕**的文本上重新扫描：模板里出现的每个读切片表达式、
      每个切片赋值表达式都必须在核对过的集合里，且runner给的每个占位符模板里必须
      真的用到，否则直接报错退出——"模板改了表达式而期望值没跟着改"这类静默错配
      不会溜过去。

规格来源：scratch_projects/p208_slice_spec.md。**规格与CPython不一致处以CPython
为准**，本文件按CPython断言。规格表里有两行与CPython不符（报告里已列出）：
  a[-100::-1]  规格记 [9,8,...,0]，CPython给 []（下界-100仍<0 → 截到-1；省略的上界
               在负步长下也是-1 → start不大于stop → 空）
  a[100::-1]   规格记 [9]，CPython给 [9,8,...,0]（下界100 → 截到n-1=9；省略的上界
               -1表示"第一个元素之前" → 整个容器逆序）
两行恰好互相错位；规格正文1.4/1.5两条规则（本文件adjust_bounds照抄）给出的正是
CPython的结果，即正文对、表格错。

另一处与CPython的有意分歧（规格2.2明确要求，故按规格断言）：步长为1的切片赋值在
归一化后start>stop时报错并给出双写文本；CPython此时静默按空区间插入，不报错。

随机数种子固定为 project_id + 2080，同一project_id重复生成的结果一致。
"""

import os
import random
import re
import shutil
import sys

# 主容器长度：规格表的期望值以长度10的容器为例；长度10同时让10(=n)、100(>n)、
# -100(<-n)这些字面量边界都落在有意义的边界上
N = 10


def dump(values: list[int]) -> str:
    """渲染成与模板里dumpN相同的字面量形式，便于对整个切片结果做断言。"""
    return "[" + ",".join(str(v) for v in values) + "]"


def adjust_bounds(size: int, step: int, start: int | None, stop: int | None) -> tuple[int, int, int]:
    """按规格1.2~1.5（与CPython的PySlice_AdjustIndices同一套规则）归一化并算出个数。

    start/stop为None表示该边界被省略（对应切片对象的hasStart/hasEnd为0）。
    返回（归一化后的start、归一化后的stop、命中的元素个数）。
    """
    if start is None:
        norm_start = size - 1 if step < 0 else 0
    else:
        norm_start = start + size if start < 0 else start
        if norm_start < 0:
            norm_start = -1 if step < 0 else 0
        elif norm_start >= size:
            norm_start = size - 1 if step < 0 else size
    if stop is None:
        norm_stop = -1 if step < 0 else size
    else:
        norm_stop = stop + size if stop < 0 else stop
        if norm_stop < 0:
            norm_stop = -1 if step < 0 else 0
        elif norm_stop >= size:
            norm_stop = size - 1 if step < 0 else size
    if step > 0:
        count = (norm_stop - norm_start - 1) // step + 1 if norm_start < norm_stop else 0
    else:
        count = (norm_start - norm_stop - 1) // (-step) + 1 if norm_stop < norm_start else 0
    return norm_start, norm_stop, count


def hit_indices(size: int, step: int, start: int | None, stop: int | None) -> list[int]:
    """切片命中的下标序列（规格1.6）：start、start+step、…，共count个。"""
    norm_start, _, count = adjust_bounds(size, step, start, stop)
    return [norm_start + index * step for index in range(count)]


def bound_of(spec: str, index: int) -> int | None:
    """取表达式第index段（0=下界、1=上界），省略的段为None。"""
    parts = spec.split(":")
    if index >= len(parts) or parts[index] == "":
        return None
    return int(parts[index])


def step_of(spec: str) -> int:
    """取表达式的步长段，省略时为1。"""
    parts = spec.split(":")
    return int(parts[2]) if len(parts) > 2 and parts[2] != "" else 1


def is_literal(spec: str) -> bool:
    """表达式是否只由整数字面量与冒号组成（决定能否用规格算法独立复算）。"""
    return re.fullmatch(r"-?\d*(:-?\d*)*", spec) is not None


def range_message(size: int, start: int, end: int) -> str:
    """规格2.2的拼接赋值范围报错文本（与运行库sliceErrorSigned的四种分支一致）。

    书写值与归一化值不同的一侧补"→归一化值"；两侧都不同时两侧都补；
    a[3:1]这类两侧都不变的只写书写值（与改动前的文本一致）。
    """
    norm_start, norm_end, _ = adjust_bounds(size, 1, start, end)
    if start != norm_start and end != norm_end:
        return (f"array slice range is invalid: start {start}→{norm_start} "
                f"> end {end}→{norm_end}")
    if start != norm_start:
        return f"array slice range is invalid: start {start}→{norm_start} > end {end}"
    if end != norm_end:
        return f"array slice range is invalid: start {start} > end {end}→{norm_end}"
    return f"array slice range is invalid: start {start} > end {end}"


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "slice_matrix", "slice_matrix.vla")
    output_dir = os.path.join(project_root, "template_projects", f"slice_matrix_{project_id}")
    os.makedirs(output_dir, exist_ok=True)

    random.seed(int(project_id) + 2080)
    pid = project_id

    def name(base: str) -> str:
        return f"{base}{pid}"

    # ===================== 1. 随机数据 =====================
    # 主数组：0~9的一个排列（互不相同，便于发现"取错下标"），并按同一次序构造等长的
    # "数字串"，于是数组与字符串的切片可以用同一组表达式逐元素对照
    values = random.sample(range(N), N)
    digits = "".join(str(v) for v in values)
    patch = random.sample(range(100, 1000), 3)      # 拼接赋值/个数不符用的补丁值
    wide = random.sample(range(1000, 2000), 10)     # 扩展切片赋值用的整批值
    one_val = random.randint(0, 9)                  # 长度1容器的唯一元素（也是一位数）
    five_values = random.sample(range(N), 5)        # 第12节：规格示例用的长度5容器

    # ===================== 2. 切片里的运行期变量 =====================
    # 名字都带project_id后缀，避免与模板里的其他标识符相撞
    var_names = {key: name(lower) for key, lower in (
        ("LO1", "lo1"), ("HI1", "hi1"), ("ST1", "st1"),
        ("LO2", "lo2"), ("HI2", "hi2"), ("ST2", "st2"),
        ("LO3", "lo3"), ("ST3", "st3"), ("ST4", "st4"),
        ("ZERO", "zero"), ("ONE", "one"), ("BIG", "big"),
        ("NEG_BIG", "negBig"), ("SZ_ZERO", "szZero"), ("SZ_N", "szN"),
    )}
    var_values = {
        var_names["LO1"]: -1, var_names["HI1"]: -4, var_names["ST1"]: -1,
        var_names["LO2"]: 1, var_names["HI2"]: 8, var_names["ST2"]: 2,
        var_names["LO3"]: -3, var_names["ST3"]: -2, var_names["ST4"]: -2,
        var_names["ZERO"]: 0, var_names["ONE"]: 1, var_names["BIG"]: 100,
        var_names["NEG_BIG"]: -100, var_names["SZ_ZERO"]: 0, var_names["SZ_N"]: N,
    }
    k_neg2, pos2, neg3 = -2, 2, -3    # 函数实参：a[k::-st]里两个量都是运行期值

    def slice_of(container, spec: str):
        """把表达式文本交给CPython求值：等价于Python源码里的 container[spec]。

        spec是方括号内的文本（冒号分隔的三段可省略，如'::-1'、'lo10:hi10:st10'），
        其中的标识符取自var_values（与生成的.vla里的变量同名同值）。
        """
        return eval(f"_v[{spec}]", {"_v": container, **var_values})

    substitution: dict[str, str] = {}
    read_exprs: set[str] = set()        # 已在CPython里求过值的读切片表达式
    assign_exprs: set[str] = set()      # 已在CPython里演算过的切片赋值表达式

    # ===================== 3. 读切片：逐表达式在CPython里求值 =====================
    # 键是模板里的期望值占位符名；值是方括号内的表达式文本（与模板逐字一致）
    array_read_cases: dict[str, str] = {
        # 第1节：步长省略（=1）的边界
        "ALL": ":", "1_3": "1:3", "HEAD": ":-1", "NEG3_NEG1": "-3:-1",
        "FROM2": "2:", "TO2": ":2", "3_1": "3:1", "2_100": "2:100",
        "100_": "100:", "100_100": "100:100", "NEG100": ":-100",
        "NEG100_2": "-100:2", "STEP2": "::2", "1__3": "1::3",
        "2_8_3": "2:8:3", "NEG4_NEG1_2": "-4:-1:2",
        # 第2节：负步长（含写出下界与省略下界的区别、两个方向上的越界截断）
        "REV": "::-1", "REV2": "::-2", "REV3": "::-3", "REV100": "::-100",
        "0_REV": "0::-1",
        "2_REV": "2::-1", "NEG1_REV": "-1::-1", "5_1_NEG1": "5:1:-1",
        "5_1_NEG2": "5:1:-2", "1_NEG1": ":1:-1", "5_NEG1": ":5:-1",
        "NEG1_NEG4_NEG1": "-1:-4:-1", "NEG3_NEG1_NEG1": "-3:-1:-1",
        "3_3_NEG1": "3:3:-1", "NEG2_NEG2_NEG1": "-2:-2:-1",
        "1_NEG100_NEG1": "1:-100:-1", "NEG100_REV": "-100::-1",
        "100_REV": "100::-1", "10_0_NEG1": "10:0:-1", "0_10_NEG1": "0:10:-1",
        "9_0_NEG3": "9:0:-3", "8_REV": "8::-1", "NEG1_NEG1": ":-1:-1",
    }
    # 第3节把其中一组表达式原样用在字符串上：字符串的期望值直接对Python字符串求值
    string_read_keys = [
        "ALL", "1_3", "HEAD", "3_1",
        "REV", "REV2", "REV3", "0_REV", "2_REV", "NEG1_REV", "5_1_NEG1",
        "5_1_NEG2", "1_NEG1", "5_NEG1", "NEG1_NEG4_NEG1", "NEG3_NEG1_NEG1",
        "3_3_NEG1", "1_NEG100_NEG1", "NEG100_REV", "100_REV", "10_0_NEG1",
        "0_10_NEG1", "9_0_NEG3", "8_REV", "NEG1_NEG1",
    ]
    # 第5节：下界/上界/步长都是运行期变量
    lo1, hi1, st1 = var_names["LO1"], var_names["HI1"], var_names["ST1"]
    lo2, hi2, st2 = var_names["LO2"], var_names["HI2"], var_names["ST2"]
    lo3, st3 = var_names["LO3"], var_names["ST3"]
    st4 = var_names["ST4"]
    zero, one, big = var_names["ZERO"], var_names["ONE"], var_names["BIG"]
    neg_big, sz_zero, sz_n = var_names["NEG_BIG"], var_names["SZ_ZERO"], var_names["SZ_N"]
    variable_read_cases: dict[str, str] = {
        "VAR1": f"{lo1}:{hi1}:{st1}",
        "VAR2": f"{lo2}:{hi2}:{st2}",
        "VAR_OMIT_LOWER": f"::{st4}",
        "VAR_ZERO_LOWER": f"{zero}::{st4}",
        "VAR_OMIT_UPPER": f":{hi1}:{st1}",
        "VAR_ONE_UPPER": f":{one}:-1",
        "VAR3": f"{lo3}::{st3}",
        "VAR_NEGBIG": f"{neg_big}:{one}:{st4}",
        "VAR_BIG": f"{big}::-1",
        "VAR_LEN": f"{sz_n}::-1",
        "VAR_LEN_MINUS3": f"{sz_n}-3::-1",
        "VAR_EXPR": f"{lo1}-1:{hi1}+1:{st1}",
    }
    # 第6节：slice值。省略下界的形式写在方括号外要留空格（词法层把相邻两个冒号读成
    # 一个SCOPE记号，只有方括号内才会被拆开，见global_parser._expand_scope_tokens），
    # 求值时去掉空格即为同一个表达式
    slice_value_cases: dict[str, str] = {
        "SV1": "1:5:2", "SV2": "-3:-1", "SV3": ":3", "SV4": "2:",
        "SV5": "::-1", "SV6": "2::-1", "SV7": f"{lo1}:{hi1}:{st1}",
        "SV8": "0:-1:-1", "SV9": "-100:2",
    }
    # 第7节：空容器与长度1的容器
    empty_read_cases: dict[str, str] = {
        "E_REV": "::-1", "E_0_REV": "0::-1", "E_NEG1_REV": "-1::-1",
        "E_STEP2": "::2", "E_1_3": "1:3",
    }
    one_read_cases: dict[str, str] = {
        "ONE_REV": "::-1", "ONE_0_REV": "0::-1", "ONE_1_REV": "1::-1",
        "ONE_5_REV": "5::-1", "ONE_0_0_REV": "0:0:-1", "ONE_STEP2": "::2",
    }
    # 第10节：步长为0的读切片必须报错（CPython同样报ValueError，只是文本不同）
    zero_step_read_cases: dict[str, object] = {
        "0:5:0": values,
        f"::{zero}": values,
        "::0": digits,
    }

    def record(container, spec: str, key: str) -> None:
        """求值并登记一个读切片的期望值，同时用规格算法复算一遍。"""
        expected = slice_of(container, spec)
        substitution[f"${{D_{key}}}"] = dump(expected) if isinstance(container, list) \
            else expected
        read_exprs.add(spec)
        if is_literal(spec):
            hits = hit_indices(len(container), step_of(spec), bound_of(spec, 0),
                               bound_of(spec, 1))
            assert [container[i] for i in hits] == list(expected), \
                f"{spec}: 规格算法（adjust_bounds/hit_indices）与CPython不一致"

    for key, spec in array_read_cases.items():
        record(values, spec, key)
        if key in string_read_keys:
            substitution[f"${{S_{key}}}"] = slice_of(digits, spec)
    for key, spec in variable_read_cases.items():
        expected = slice_of(values, spec)
        substitution[f"${{D_{key}}}"] = dump(expected)
        read_exprs.add(spec)
    # 第5节还有一条与VAR_ZERO_LOWER同期望值、但变量类型为size_t的形式：两者在
    # CPython里必须给出同一个结果，故共用${D_VAR_ZERO_LOWER}这一条期望值
    zero_size_expr = f"{sz_zero}::{st4}"
    assert slice_of(values, zero_size_expr) == slice_of(values, f"{zero}::{st4}"), \
        "size_t与int64的0下界必须得到同一个切片结果"
    read_exprs.add(zero_size_expr)
    for key, spec in slice_value_cases.items():
        if key == "SV7":
            substitution[f"${{D_{key}}}"] = dump(slice_of(values, spec))
            read_exprs.add(spec)
        else:
            record(values, spec, key)
    # 模板只用得到SV3/SV5/SV7的字符串形式
    for key in ("SV3", "SV5", "SV7"):
        substitution[f"${{S_{key}}}"] = slice_of(digits, slice_value_cases[key])
    for key, spec in empty_read_cases.items():
        record([], spec, key)
    for key, spec in one_read_cases.items():
        record([one_val], spec, key)
    substitution["${S_E_REV}"] = slice_of("", "::-1")
    substitution["${S_E_0_REV}"] = slice_of("", "0::-1")
    substitution["${S_ONE_REV}"] = slice_of(str(one_val), "::-1")
    substitution["${S_ONE_5_REV}"] = slice_of(str(one_val), "5::-1")
    for spec in ("::-1", "0::-1", "5::-1"):
        read_exprs.add(spec)

    # ===================== 4. 切片赋值（仅数组） =====================
    # 拼接路径（步长为1或省略）：与CPython的切片赋值同口径（长度可变）。
    # CPython在这里不报错而Viola报错的情形（归一化后start>stop）单独放在第10节。
    concat_cases: dict[str, tuple[str, list[int]]] = {
        "ASG_1_3": ("1:3", [patch[0], patch[1], patch[2]]),
        "ASG_2_": ("2:", []),
        "ASG_HEAD": (":-1", [patch[0], patch[1]]),
        "ASG_NEG3_NEG1": ("-3:-1", [patch[0]]),
        "ASG_ALL": (":", [patch[0]]),
        "ASG_NEG100_HEAD": ("-100:-1", []),
        "ASG_2_2": ("2:2", [patch[0], patch[1]]),
        "ASG_0_0": ("0:0", [patch[0]]),
        "ASG_INS_AT2": (f"2:-{N - 2}", [patch[0]]),
        "ASG_END_END": (f"{N}:{N}", [patch[0]]),
        "ASG_100_": ("100:", [patch[0]]),
        "ASG_NEG100_2": ("-100:2", [patch[0]]),
        "ASG_0_N": (f"0:{N}", [patch[0], patch[1], patch[2]]),
        "ASG_100_100": ("100:100", [patch[0]]),
    }
    for key, (spec, new_values) in concat_cases.items():
        result = list(values)
        exec(f"_t[{spec}] = _n", {"_t": result, "_n": new_values})
        substitution[f"${{D_{key}}}"] = dump(result)
        assign_exprs.add(spec)
    # 扩展切片赋值（步长不为1）：命中下标逐个替换、长度不变，新数组个数必须与命中
    # 下标个数严格相等（CPython的ValueError文本与运行库一致）
    extended_cases: dict[str, tuple[str, list[int]]] = {
        "X_1_5_2": ("1:5:2", [patch[0], patch[1]]),
        "X_STEP2": ("::2", wide[0:5]),
        "X_2_9_3": ("2:9:3", [patch[0], patch[1], patch[2]]),
        "X_8_2_NEG2": ("8:2:-2", [patch[0], patch[1], patch[2]]),
        "X_REV": ("::-1", wide),
        "X_REV3": ("::-3", wide[0:4]),
        "X_NEG1_2_NEG3": ("-1:2:-3", [patch[0], patch[1], patch[2]]),
        "X_9_0_NEG1": ("9:0:-1", wide[0:9]),
        "X_TRUNC_NEG2": ("100:-100:-2", wide[0:5]),
    }
    for key, (spec, new_values) in extended_cases.items():
        hits = hit_indices(N, step_of(spec), bound_of(spec, 0), bound_of(spec, 1))
        assert len(new_values) == len(hits), f"{key}: 个数与命中下标个数不符（{spec}）"
        result = list(values)
        exec(f"_t[{spec}] = _n", {"_t": result, "_n": new_values})
        substitution[f"${{D_{key}}}"] = dump(result)
        assign_exprs.add(spec)
    # 命中下标个数为0的三条（3:3:-1、1:5:-1、0:0:5）：只能给空数组，容器保持不变
    for spec in ("3:3:-1", "1:5:-1", "0:0:5"):
        assert hit_indices(N, step_of(spec), bound_of(spec, 0), bound_of(spec, 1)) == []
        assign_exprs.add(spec)
    substitution["${D_X_NO_HIT}"] = dump(values)

    # ===================== 5. 异常文本 =====================
    substitution["${MSG_STEP_ZERO}"] = "array slice step must not be 0"
    for key, spec, given in (
        ("MSG_SIZE_2_1", "1:5:2", 1),
        ("MSG_SIZE_2_3", "1:5:2", 3),
        ("MSG_SIZE_NEG3_1", "8:2:-2", 1),
        ("MSG_SIZE_0_1", "3:3:-1", 1),
    ):
        hits = len(hit_indices(N, step_of(spec), bound_of(spec, 0), bound_of(spec, 1)))
        # 文本与CPython的ValueError同序：先给出的个数、后命中的个数
        substitution[f"${{{key}}}"] = (
            f"attempt to assign sequence of size {given} to extended slice of size {hits}")
        assign_exprs.add(spec)
    assign_exprs.add("1:5:0")   # 步长为0的赋值（拼接路径报错）
    # 拼接路径的范围报错：文本双写书写值与归一化值（规格2.2）
    for key, (start, end) in (
        ("MSG_RANGE_NEG1_NEG3", (-1, -3)),
        ("MSG_RANGE_3_1", (3, 1)),
        ("MSG_RANGE_NEG1_0", (-1, 0)),
        ("MSG_RANGE_N2_NEG100", (N - 2, -100)),
        ("MSG_RANGE_100_1", (100, 1)),
    ):
        substitution[f"${{{key}}}"] = range_message(N, start, end)
    for spec in ("-1:-3", "3:1", "-1:0", f"{N - 2}:-100", "-1:-3:1", "100:1"):
        assign_exprs.add(spec)

    # ===================== 6. 标识符与其余占位符 =====================
    substitution.update({
        "${PID}": pid,

        "${CHECK_FN}": name("check"),
        "${DUMP_FN}": name("dump"),
        "${DUMP_FROM}": name("dumpFrom"),
        "${DUMP_STR_FN}": name("dumpStr"),
        "${DUMP_STR_FROM}": name("dumpStrFrom"),
        "${MK_ARR}": name("mkArr"),
        "${MK_STR}": name("mkStr"),
        "${REV_FN}": name("rev"),
        "${REV_FROM_FN}": name("revFrom"),
        "${REV_STEP_FN}": name("revStep"),
        "${REV_STR_FN}": name("revStr"),
        "${KEEPER}": name("Keeper"),

        "${ARR}": name("arr"),
        "${DIG}": name("dig"),
        "${EMPTY_ARR}": name("emptyArr"),
        "${EMPTY_STR}": name("emptyStr"),
        "${ONE_ARR}": name("oneArr"),
        "${ONE_STR}": name("oneStr"),
        "${HOLDER}": name("keeper"),
        "${EXC}": name("exc"),

        "${ARR_VALS}": ", ".join(str(v) for v in values),
        "${DIG_VAL}": digits,
        "${FIVE}": name("five"),
        "${FIVE_VALS}": ", ".join(str(v) for v in five_values),
        "${N}": str(N),
        "${N_MINUS_2}": str(N - 2),
        "${ONE_VAL}": str(one_val),
        "${NEG3}": str(neg3),
        "${K_NEG2}": str(k_neg2),
        "${POS2}": str(pos2),
        "${V0}": str(patch[0]),
        "${V1}": str(patch[1]),
        "${V2}": str(patch[2]),
    })
    for index, value in enumerate(wide):
        substitution[f"${{W{index}}}"] = str(value)
    # 第5节的变量：名字与初值
    for key, declared in (("LO1", -1), ("HI1", -4), ("ST1", -1), ("LO2", 1),
                          ("HI2", 8), ("ST2", 2), ("LO3", -3), ("ST3", -2),
                          ("ST4", -2)):
        substitution[f"${{{key}}}"] = var_names[key]
        substitution[f"${{{key}_V}}"] = str(declared)
    for key in ("ZERO", "ONE", "BIG", "NEG_BIG", "SZ_ZERO", "SZ_N"):
        substitution[f"${{{key}}}"] = var_names[key]
    for key in ("SV1", "SV2", "SV3", "SV4", "SV5", "SV6", "SV7", "SV8", "SV9"):
        substitution[f"${{{key}}}"] = name(key.lower())
    substitution["${SV10}"] = name("svZeroStep")
    for index in range(1, 15):
        substitution[f"${{A{index}}}"] = name(f"patched{index}")
    for index in range(0, 17):
        substitution[f"${{T{index}}}"] = name(f"try{index}")
    for index in range(1, 13):
        substitution[f"${{X{index}}}"] = name(f"extended{index}")

    # 第11节：函数实参下的切片（实参是运行期量，与字面量走同一条生成路径）。
    # 步长写成 str(-pos2)而不是f-string里的"-{-pos2}"：后者拼出"-2::--2"，
    # Python会把"--2"读成+2，期望值就悄悄变成了正步长的结果
    record(values, f"{neg3}::-1", "REV_FROM_NEG3")
    record(values, f"{k_neg2}::{str(-pos2)}", "REV_STEP")
    assert step_of(f"{k_neg2}::{str(-pos2)}") == -pos2, "第11节的步长必须是负的"

    # 第12节：规格2.2的两条报错示例以长度5的容器给出，归一化值随长度变化，
    # 故单独复现一遍；下面两条断言把本文件推出来的文本与规格里的示例逐字对上
    record(five_values, ":", "FIVE_ALL")
    record(five_values, "-100::-1", "FIVE_NEG100_REV")
    record(five_values, "100::-1", "FIVE_100_REV")
    substitution["${MSG_RANGE_FIVE_NEG1_NEG3}"] = range_message(5, -1, -3)
    substitution["${MSG_RANGE_FIVE_3_1}"] = range_message(5, 3, 1)
    assert substitution["${MSG_RANGE_FIVE_NEG1_NEG3}"] == \
        "array slice range is invalid: start -1→4 > end -3→2", "与规格2.2的示例不符"
    assert substitution["${MSG_RANGE_FIVE_3_1}"] == \
        "array slice range is invalid: start 3 > end 1", "与规格2.2的示例不符"

    # ===================== 7. 步长为0的读切片：CPython同样必须报错 =====================
    for spec, container in zero_step_read_cases.items():
        try:
            slice_of(container, spec)
        except ValueError as error:
            assert "step" in str(error), f"{spec}: CPython的报错文本里没有step：{error}"
        else:
            raise SystemExit(f"ERROR: CPython did not raise for {spec}")
        read_exprs.add(spec)

    # ===================== 8. 写文件与自检 =====================
    with open(template_path, "r", encoding="utf-8") as f:
        template_text = f.read()
    content = template_text
    for key, value in substitution.items():
        content = content.replace(key, value)
    self_check(content, template_text, substitution,
               (name("arr"), name("dig"), name("five")), read_exprs, assign_exprs)

    out_path = os.path.join(output_dir, "main.vla")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(content)

    # 模板目录里不应留下编译缓存（别让它跟着模板一起进入仓库快照）
    for leftover in ("__viola_cache__", "__log__"):
        shutil.rmtree(os.path.join(project_root, "template", "slice_matrix", leftover),
                      ignore_errors=True)

    print(f"Generated: {output_dir}/")


def self_check(content: str, template_text: str, substitution: dict,
               receivers: tuple[str, ...],
               read_exprs: set[str], assign_exprs: set[str]) -> None:
    """核对替换完毕的模板：出现的每个切片表达式都在CPython里核对过。

    四件事：(1)没有残留占位符；(2)runner提供的每个占位符模板里真的用到；
    (3)每个读切片表达式在核对过的集合里；(4)每个切片赋值表达式也在核对过的集合里。
    方括号内的空格（": :-1"的写法）在比对前去掉，两侧做同样的处理。
    """
    remaining = sorted({part.split("}")[0] for part in content.split("${")[1:]})
    if remaining:
        raise SystemExit(f"ERROR: unresolved placeholders: {remaining}")

    unused = sorted(key for key in substitution if key not in template_text)
    if unused:
        raise SystemExit(f"ERROR: placeholders provided but never used: {unused}")

    valid_reads = {expr.replace(" ", "") for expr in read_exprs}
    valid_assigns = {expr.replace(" ", "") for expr in assign_exprs}
    problems: list[str] = []
    read_count = 0
    assign_count = 0
    for receiver in receivers:
        for match in re.finditer(re.escape(receiver) + r"\[([^\[\]]*)\]", content):
            inner = match.group(1).replace(" ", "")
            if ":" not in inner:
                continue          # 单个下标或切片值变量，由SV*的期望值覆盖
            read_count += 1
            if inner not in valid_reads:
                problems.append(f"{receiver}[{inner}]")
    for match in re.finditer(r"=>\s*\{\s*\[([^\[\]]*)\]", content):
        inner = match.group(1).replace(" ", "")
        if ":" not in inner:
            continue
        assign_count += 1
        if inner not in valid_assigns:
            problems.append(f"arr[{inner}] = ...")
    if problems:
        raise SystemExit("ERROR: expressions not verified against CPython: "
                         f"{sorted(set(problems))}")
    print(f"self-check: {read_count} read slice expressions, "
          f"{assign_count} slice assignments verified")


if __name__ == "__main__":
    for argument in (sys.argv[1:] or ["0"]):
        generate(argument)
