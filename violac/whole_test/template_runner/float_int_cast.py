"""Random filler for the float -> integer conversion runtime check template.

Usage:
    python float_int_cast.py <project_id>

Generates: template_projects/float_int_cast_<project_id>/float_int_cast.vla

见template/float_int_cast/float_int_cast.vla的文件头说明。期望值分两类：
  - 范围内转换：本机 CPython 的 int(v)（向零截断）现算；
  - 异常：NaN/±inf 的两条 CPython 逐字文案、越界文本里的"out of range for <T>"；
    越界消息的**完整**措辞由运行库给出，模板只核对"类正确 + 含 out of range for T"。

取值范围：
  - 随机范围内值都取在目标类型的**安全区间**（远离边界），避免把"double 舍入到
    边界之外"这类与本特性无关的问题混进来；边界值（int32 的 max/min）单独用字面量;
  - 越界值都取在**明确越界**的量级（int32 取 ±3e9..1e15；int64 取 ±1e19..1e30）。

变体（project_id）只影响随机取值，断言集合不随变体变化；8 个变体都应 PASS。
"""

import os
import random
import sys

MSG_NAN = "cannot convert float NaN to integer"
MSG_INF = "cannot convert float infinity to integer"


def flt(value: float) -> str:
    """渲染成 Viola 浮点字面量（repr保证十进制往返一致；特殊值另有常量）。"""
    return repr(value)


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "float_int_cast", "float_int_cast.vla")
    output_dir = os.path.join(project_root, "template_projects", f"float_int_cast_{project_id}")

    random.seed(int(project_id))

    # 范围内随机值：安全区间（int32 的 ±2e9 之外留足余量，避免舍入擦到边界）
    rnd_in32 = random.uniform(-2000000.0, 2000000.0)
    rnd_in64 = random.uniform(-4.0e18, 4.0e18)      # 远小于 2^63-1≈9.22e18
    rnd_u64 = random.uniform(0.0, 1.8e19)           # 1.8e19 < 2^64≈1.8446744e19
    # 各路径用的小随机值
    rnd_a = random.uniform(-1000.0, 1000.0)
    rnd_b = random.uniform(-1000.0, 1000.0)
    rnd_c = random.uniform(-1000.0, 1000.0)
    rnd_e = random.uniform(-1000.0, 1000.0)
    rnd_m = random.uniform(-1000.0, 1000.0)
    rnd_u = random.uniform(-1000.0, 1000.0)
    rnd_v = random.uniform(-1000.0, 1000.0)
    # 明确越界的有限值
    oob32 = random.uniform(3.0e9, 1.0e15)
    oob32_neg = random.uniform(-1.0e15, -3.0e9)
    oob64 = random.uniform(1.0e19, 1.0e30)
    oob64_neg = random.uniform(-1.0e30, -1.0e19)
    oobu32 = random.uniform(4.5e9, 1.0e15)          # uint32 max ≈ 4.2949673e9
    oobu64 = random.uniform(2.0e19, 1.0e30)         # uint64 max ≈ 1.8446744e19

    # 自检：越界样本确实越界、范围内样本确实在范围内（用 CPython 现算核对）
    assert -2147483648 <= int(rnd_in32) <= 2147483647
    assert -2 ** 63 <= int(rnd_in64) <= 2 ** 63 - 1
    assert 0 <= int(rnd_u64) <= 2 ** 64 - 1
    assert not (-2147483648 <= int(oob32) <= 2147483647)
    assert not (-2147483648 <= int(oob32_neg) <= 2147483647)
    assert not (-2 ** 63 <= int(oob64) <= 2 ** 63 - 1)
    assert not (-2 ** 63 <= int(oob64_neg) <= 2 ** 63 - 1)
    assert not (0 <= int(oobu32) <= 2 ** 32 - 1)
    assert not (0 <= int(oobu64) <= 2 ** 64 - 1)
    assert int(1.8e19) == 18000000000000000000

    def iv(value: float) -> str:
        """范围内值按 CPython int() 的截断结果渲染（带符号十进制）。"""
        return str(int(value))

    replacements = {
        "PID": project_id,
        "MSG_NAN": MSG_NAN,
        "MSG_INF": MSG_INF,
        # 节12的任务体观察点：任务执行过则会创建该文件（跑板工作目录下）
        "SEC12_MARKER": f"fic_sec12_task_ran_{project_id}.txt",
        # 节14的被调方观察点：同步调用若执行了被调方则创建该文件
        "SEC14_MARKER": f"fic_sec14_callee_ran_{project_id}.txt",
        "PRINT_MESSAGE": f"float int cast test #{project_id} completed",
        # 范围内
        "RND_IN64": flt(rnd_in64),
        "RND_IN64_INT": iv(rnd_in64),
        "RND_IN32": flt(rnd_in32),
        "RND_IN32_INT": iv(rnd_in32),
        "RND_U64": flt(rnd_u64),
        "RND_U64_STR": str(int(rnd_u64)),
        # 其余路径的小随机值
        "RND_A": flt(rnd_a),
        "RND_A_INT": iv(rnd_a),
        "RND_B": flt(rnd_b),
        "RND_B_INT": iv(rnd_b),
        "RND_C": flt(rnd_c),
        "RND_C_INT": iv(rnd_c),
        "RND_E": flt(rnd_e),
        "RND_E_INT": iv(rnd_e),
        "RND_M": flt(rnd_m),
        "RND_M_INT": iv(rnd_m),
        "RND_U": flt(rnd_u),
        "RND_U_INT": iv(rnd_u),
        "RND_V": flt(rnd_v),
        "RND_V_INT": iv(rnd_v),
        # 越界
        "OOB32": flt(oob32),
        "OOB32_NEG": flt(oob32_neg),
        "OOB64": flt(oob64),
        "OOB64_NEG": flt(oob64_neg),
        "OOBU32": flt(oobu32),
        "OOBU64": flt(oobu64),
    }

    with open(template_path, "r", encoding="utf-8") as f:
        content = f.read()
    for name, value in replacements.items():
        content = content.replace(f"${{{name}}}", value)

    # 自检1：没有残留占位符（$在Viola里是词法错误）
    remaining = sorted({part.split("}")[0] for part in content.split("${")[1:]})
    if remaining:
        raise SystemExit(f"ERROR: unresolved placeholders: {remaining}")
    # 自检2：提供的占位符都被模板用到过
    with open(template_path, "r", encoding="utf-8") as f:
        template_text = f.read()
    unused = sorted(name for name in replacements if "${" + name + "}" not in template_text)
    if unused:
        raise SystemExit(f"ERROR: placeholders provided but never used: {unused}")

    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, "float_int_cast.vla")
    with open(output_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)
    print(f"Generated: {output_path}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python float_int_cast.py <project_id>")
        sys.exit(1)
    generate(sys.argv[1])
