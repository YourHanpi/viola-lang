"""Random filler for the indexing_matrix test template (见.ai_changes/0.1/205).

Usage:
    python indexing_matrix.py <project_id> [<project_id> ...]
    （可一次给出多个工程号，如：python indexing_matrix.py 0 1 2 3 4 5 6 7）

Generates: template_projects/indexing_matrix_<project_id>/main.vla

每个变体随机化标识符、数组内容、字符串内容与切片边界的取值，并把**期望值在这里
（Python侧）算出来**写进生成的.vla，因此断言检查的是编译器/运行库实际给出的具体
数值与字符串——不是"两边都算错就通过"的对称写法。随机数种子固定为
project_id + 5000，同一project_id重复生成的结果一致。
"""

import os
import random
import shutil
import sys


def dump(values: list[int]) -> str:
    """渲染成与模板里 dumpN 相同的字面量形式，便于对整个切片结果做断言。"""
    return "[" + ",".join(str(v) for v in values) + "]"


def negative_step_hits(count: int) -> list[int]:
    """负步长扩展切片赋值 a[count-1:1:-2] 命中的下标序列（与CPython同一算法）。

    用于算出"给出的新数组个数"与期望结果：命中下标为 count-1、count-3、…直到
    大于1为止（CPython的 a[count-1:1:-2] 的取值下标）。
    """
    return list(range(count - 1, 1, -2))


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_dir = os.path.join(project_root, "template", "indexing_matrix")
    output_dir = os.path.join(project_root, "template_projects", f"indexing_matrix_{project_id}")

    os.makedirs(output_dir, exist_ok=True)

    random.seed(int(project_id) + 5000)
    pid = project_id

    def name(base: str) -> str:
        return f"{base}{pid}"

    # ---- 随机数据 ----
    # 主数组：长度5~9、元素为互不相同的个位数，同时作为"等长数字串"的构造依据，
    # 从而使数组与字符串的切片可以用同一组边界逐元素对照（见第6节断言）
    count = random.randint(5, 9)
    values = random.sample(range(1, 10), count)
    digits = "".join(str(v) for v in values)

    # 二维数组：3x3，取值与主数组不同区段，避免断言之间互相掩盖
    flat = random.sample(range(10, 100), 9)
    row0, row1, row2 = flat[0:3], flat[3:6], flat[6:9]

    # 补丁值/插入值/单索引赋值值：各自独立的区段
    patch = random.sample(range(100, 1000), 3)
    ins = random.randint(2000, 2999)
    set_value = random.randint(3000, 3999)
    triple = random.sample(range(1, 50), 3)

    n = count
    neg_n = -n

    # ---- 负步长（见.ai_changes/0.1/208）的期望值：一律由CPython算出 ----
    # 扩展切片赋值 a[n-1:1:-2] 的命中下标序列与新值（个数必须与命中个数相等，
    # 否则按CPython的ValueError文案报错）
    neg_hits = negative_step_hits(n)
    assert len(neg_hits) >= 2, neg_hits          # 命中个数为1时"个数不符"的用例不成立
    neg_patch = random.sample(range(4100, 4999), len(neg_hits))
    neg_patched = list(values)
    neg_patched[n - 1:1:-2] = neg_patch          # CPython的扩展切片赋值

    substitution = {
        "${PID}": pid,

        "${CHECK_FN}": name("check"),
        "${DUMP_FN}": name("dump"),
        "${DUMP_FROM}": name("dumpFrom"),
        "${ARREQ_FN}": name("arrEq"),
        "${ARREQ_FROM}": name("arrEqFrom"),
        "${MK_ARR}": name("mkArr"),
        "${MK_STR}": name("mkStr"),
        "${MK_ROWS}": name("mkRows"),
        "${KEEPER}": name("Keeper"),
        "${BOX}": name("Box"),
        "${GEN_TAIL}": name("genTail"),
        "${GEN_DROP}": name("genDrop"),
        "${ASYNC_TAIL}": name("asyncTail"),

        "${ARR}": name("arr"),
        "${DIG}": name("dig"),
        "${ROWS}": name("rows"),
        "${ROWS_PATCH}": name("rowsPatch"),
        "${HOLDER_VAR}": name("keeper"),
        "${RAW}": name("raw"),
        "${WRAP}": name("wrap"),
        "${BOX_VAR}": name("box"),
        "${BOX_STR}": name("boxStr"),
        "${TUPLE}": name("pair"),
        "${TUPLE3}": name("triple"),
        "${PATCH_TAIL}": name("pTail"),
        "${PATCH_MID}": name("pMid"),
        "${PATCH_ALL}": name("pAll"),
        "${PATCH_FROM1}": name("pFrom1"),
        "${PATCH_HEAD}": name("pHead"),
        "${PATCH_TRUNC}": name("pTrunc"),
        "${PATCH_KEEP}": name("pKeep"),
        "${PATCH_GROW}": name("pGrow"),
        "${PATCH_ONE}": name("pOne"),
        "${PATCH_INS}": name("pIns"),
        "${PATCH_STEP}": name("pStep"),
        "${PATCH_NEG_VALS}": ", ".join(str(v) for v in neg_patch),
        "${BAD_VAR1}": name("badA"),
        "${BAD_VAR2}": name("badB"),
        "${BAD_VAR3}": name("badC"),
        "${BAD_VAR4}": name("badD"),
        "${NEG_STEP_VAR1}": name("negStepA"),
        "${NEG_STEP_VAR2}": name("negStepB"),
        "${NEG_STEP_VAR3}": name("negStepS"),
        "${NEG_STEP_VAR4}": name("negStepP"),
        "${OOB_VAR1}": name("oobA"),
        "${OOB_VAR2}": name("oobB"),
        "${OOB_VAR3}": name("oobC"),
        "${ASYNC_ARR}": name("asyncArr"),
        "${ASYNC_STR}": name("asyncStr"),

        "${ARR_VALS}": ", ".join(str(v) for v in values),
        "${DIG_VAL}": digits,
        "${N}": str(n),
        "${NEG_N}": str(neg_n),
        "${N_PLUS_1}": str(n + 1),
        "${N_MINUS_1}": str(n - 1),
        "${N_MINUS_2}": str(n - 2),
        "${NEG_OOB}": str(-(n + 1)),
        "${IDX_POS}": "1",
        "${VAL_AT_POS}": str(values[1]),
        "${FIRST}": str(values[0]),
        "${SECOND_LAST}": str(values[-2]),
        "${THIRD_LAST}": str(values[-3]),
        "${LAST}": str(values[-1]),
        "${M0}": ", ".join(str(v) for v in row0),
        "${M1}": ", ".join(str(v) for v in row1),
        "${M2}": ", ".join(str(v) for v in row2),
        "${M_LAST_LAST}": str(row2[-1]),
        "${M_LAST_2ND}": str(row2[-2]),
        "${M_MID_FIRST}": str(row1[0]),
        "${T0}": str(triple[0]),
        "${T1}": str(triple[1]),
        "${T2}": str(triple[2]),
        "${T_SUM}": str(sum(triple)),
        "${P0}": str(patch[0]),
        "${P1}": str(patch[1]),
        "${P2}": str(patch[2]),
        "${INS}": str(ins),
        "${SET}": str(set_value),

        "${D_ALL}": dump(values),
        "${D_FROM1}": dump(values[1:]),
        "${D_HEAD}": dump(values[:-1]),
        "${D_TAIL1}": dump(values[-1:]),
        "${D_TAIL2}": dump(values[-2:]),
        "${D_MID}": dump(values[-3:-1]),
        "${D_HEAD2}": dump(values[:2]),
        "${D_TAIL_FROM2}": dump(values[2:]),
        "${D_STEP1}": dump(values[:4:2]),
        "${D_STEP2}": dump(values[1:5:3]),
        "${D_STEP3}": dump(values[-4:-1:2]),
        "${D_STEP_OMIT2}": dump(values[::2]),
        # 负步长（见.ai_changes/0.1/208）：省略下界/写出下界0、写出的负下界、
        # 变量形式的边界与步长，期望值都取自CPython
        "${D_REV}": dump(values[::-1]),
        "${D_REV_FROM_0}": dump(values[0::-1]),
        "${D_REV_TO_1}": dump(values[:1:-1]),
        "${D_REV_STEP2}": dump(values[n - 1:1:-2]),
        "${D_REV_FROM_NEG3}": dump(values[-3::-1]),
        "${D_REV_STEP2_ALL}": dump(values[::-2]),
        "${D_REV_FROM_VAR_NEG3}": dump(values[-3::-1]),
        "${S_REV}": digits[::-1],
        "${S_REV_STEP2}": digits[::-2],
        "${D_PATCH_NEGSTEP}": dump(neg_patched),
        "${D_STEP_1_3}": dump(values[1::3]),
        "${D_TMP_SLICE_13}": dump(values[1:3]),
        "${D_INS_FRONT}": dump([ins] + values),
        # insert(-1,...)：负数从末尾计数，即插在末元素之前（见.ai_changes/0.1/206一.4(a)）
        "${D_INS_BEFORE_LAST}": dump(values[:-1] + [ins] + values[-1:]),
        "${D_INS_AT2}": dump(values[:2] + [ins] + values[2:]),
        "${D_INS_END}": dump(values + [ins]),
        "${D_CONCAT}": dump(values + values),
        "${D_SET_LAST}": dump(values[:-1] + [set_value]),
        "${D_PATCH_TAIL2}": dump(values[:-2] + [patch[0], patch[1]]),
        "${D_PATCH_MID}": dump(values[:-3] + [patch[0], patch[1]] + values[-1:]),
        "${D_PATCH_ALL}": dump([patch[0], patch[1]]),
        "${D_PATCH_FROM1}": dump(values[:1] + [patch[0], patch[1]]),
        "${D_PATCH_HEAD}": dump([patch[0]]),
        "${D_PATCH_TRUNC}": dump(values[:2]),
        "${D_PATCH_KEEP}": dump(values[-1:]),
        "${D_PATCH_GROW}": dump(values[:1] + [patch[0], patch[1], patch[2]] + values[3:]),
        "${D_PATCH_INS}": dump(values[:2] + [patch[0]] + values[2:]),
        # 扩展切片赋值（步长不为1）：按CPython口径逐位置替换，[1:5:2]命中下标1与3
        # （见.ai_changes/0.1/207五.11）
        "${D_PATCH_STEP}": dump(values[:1] + [patch[0], values[2], patch[1]] + values[4:]),
        "${D_M_LAST_ROW}": dump(row2),
        "${D_M_MID_ROW}": dump(row1),
        "${D_M_FIRST_ROW}": dump(row0),
        "${D_M_LAST_ROW_TAIL2}": dump(row2[-2:]),
        "${D_M_LAST_ROW_HEAD}": dump(row2[:-1]),
        "${D_M_PATCH}": dump(row1[-2:]),

        "${S_FIRST}": digits[0],
        "${S_LAST}": digits[-1],
        "${S_HEAD}": digits[:-1],
        "${S_HEAD2}": digits[:2],
        "${S_TAIL_FROM2}": digits[2:],
        "${S_MID}": digits[-3:-1],

        # 运行期异常文本：越界的下标按用户书写的原始（有符号）值报出
        # （内部访问仍用归一化后的下标；见.ai_changes/0.1/206一.4(b)）
        "${MSG_NEG_OOB}": f"array index out of range: {-(n + 1)} (size: {n})",
        "${MSG_NEG_OOB2}": f"array index out of range: -100 (size: {n})",
        "${MSG_POS_OOB}": f"array index out of range: {n} (size: {n})",
        # 切片赋值的范围报错给出书写的起止值（见.ai_changes/0.1/206一.4(b)），并在
        # 归一化值与书写值不同时双写（见.ai_changes/0.1/208二.4）：a[3:1]两个值都
        # 未越界故与归一化后相同（不带箭头），a[2:-100]的end归一化后是0（原先
        # 只报截断后的0、看不出书写了什么）
        "${MSG_SLICE_31}": "array slice range is invalid: start 3 > end 1",
        "${MSG_SLICE_2NEG}": "array slice range is invalid: start 2 > end -100→0",
        # 扩展切片赋值的长度不符（文案与CPython的ValueError一致，见.ai_changes/0.1/207五.11）
        "${MSG_SLICE_SIZE}":
            "attempt to assign sequence of size 1 to extended slice of size 2",
        # 负步长的扩展切片赋值：命中个数由CPython算出，给出的个数若不符即报同一条文案
        # （见.ai_changes/0.1/208）
        "${MSG_SLICE_SIZE_NEG}":
            f"attempt to assign sequence of size 1 to extended slice of size {len(neg_hits)}",

        # async 内：a[-1] + a[-2:].length() + s[:-1].length() + s[-3:-1].length()
        "${ASYNC_EXPECT}": str(values[-1] + 2 + (n - 1) + 2),
    }

    template_path = os.path.join(template_dir, "indexing_matrix.vla")
    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()
    for key, value in substitution.items():
        content = content.replace(key, value)
    remaining = sorted(set(part.split("}")[0] + "}" for part in content.split("${")[1:]))
    out_path = os.path.join(output_dir, "main.vla")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(content)
    if remaining:
        print(f"WARNING: unresolved placeholders: {remaining}")

    # 模板目录里不应留下编译缓存（本目录被.gitignore覆盖，但别让它跟着模板一起
    # 进入仓库快照：见.ai_changes/0.1/205）
    for leftover in ("__viola_cache__", "__log__"):
        shutil.rmtree(os.path.join(template_dir, leftover), ignore_errors=True)

    print(f"Generated: {output_dir}/")


if __name__ == "__main__":
    for argument in (sys.argv[1:] or ["0"]):
        generate(argument)
