"""tuple_args 模板生成器：**元组作值的传参/返回形状**矩阵的变体与期望值（见.ai_changes/0.1/211一）。

用法：
    python tuple_args.py <project_id> [<project_id> ...]
    （可一次给出多个工程号，如：python tuple_args.py 0 1 2 3）

生成：template_projects/tuple_args_<project_id>/main.vla

断言集合不随变体变化（每节一个独立的小sq函数、自带断言、由main依次调用；
每变体27条断言 = A6 B5 C3 D4 E3 F3 G3），变体（project_id）只影响各节的常量：
  种子、步长、乘数、字符串字面量、类成员的初值、以及(G)节的递归轮数。

期望值全部在Python侧按模板里的同一算式**独立重算**一遍后写进生成的.vla；生成时
self_check核对"占位符都被替换、都被用到"，cross_check用带上下文的锚点逐项核对
"Python算出的期望值确实出现在生成文本的对应位置"（防止改模板时忘改算式）。

覆盖（见模板头部注释）：
  A 元组作实参的六种形状（成员类型相同/不同 × 调用结果/变量/字面量，以及成员为类时的
    子类→父类向上转型）——本轮修复的缺陷形状族（同步元组返回值出现在值位置）；
  B 元组作返回值：单目标接收 + 显式`*`解包的四种写法；
  C/D/E/F 元组成员分别是 string / 数组 / 嵌套元组 / 类（含向上转型）；
  G 尾递归 + 元组实参（内联字面量、元组变量、成员是string三种），深递归那两例的轮数
    远超"未优化递归的栈上限"，返回值对账正确即说明该形状确实被编译成循环。
"""
import os
import shutil
import sys

# (G)节深递归的轮数：必须越过"未优化递归的栈上限"（实测同形未优化递归在10^5层还能跑完、
# 5×10^5层起就栈溢出，见 tco_hunt.py 的 METHOD_DEEP_CHOICES 与 p211A_report.md），
# 故取 ≥10^6。成员是string的那一路是每轮拼接（代价随轮数平方增长），只取几千轮。
G_ROUNDS_CHOICES = (1000000, 1100000, 1200000)
G_ROUNDS2_CHOICES = (1000000, 1050000, 1150000)
G_ROUNDS3_CHOICES = (3000, 3500, 4000)
G_ROUNDS_MIN = 1000000


def vl(value: str) -> str:
    """渲染成 Viola 字符串字面量。"""
    out = (value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
           .replace("\r", "\\r").replace("\t", "\\t"))
    return '"%s"' % out


def build_substitution(project_id: str) -> tuple[dict, str, str]:
    """按变体号算出全部占位符的值，并独立重算每节的期望值。

    return: (替换表, 变体说明文本, 变体号)
    """
    pid = int(project_id)
    if pid < 0 or pid >= 8:
        raise SystemExit("ERROR: project id must be in 0..7 (got %s)" % project_id)
    tag = project_id

    # ── A节：元组作实参的六种形状 ──
    a_seed = 5 + 3 * pid
    a_step = 2 + pid % 3
    a_add = 3 + pid
    a_cls = 11 + 7 * pid                        # 子类实例的成员初值（int64）
    a1 = a_seed + a_step
    b1 = a_seed + a_add
    a2 = a_seed + 2 * a_step
    b2 = a_seed + 2 * a_add
    a3 = a_seed + 3 * a_step
    b3 = a_seed + 3 * a_add
    a4 = a_seed + 4 * a_step
    b4 = a_seed + 4 * a_add
    a5 = a_seed + 5 * a_step
    b5 = a_seed + 5 * a_add
    k6 = a_seed + 6 * a_step
    a_e1 = a1 + b1                              # 成员类型相同：直接把两个成员相加
    a_e2 = a2 + b2
    a_e3 = a3 + b3
    a_e4 = a4 + b4                              # int32成员→int64形参：逐成员转换、数值不变
    a_e5 = a5 + b5
    a_e6 = a_cls + k6                           # 子类成员向上转型后 getV() + int32成员

    # ── B节：元组作返回值（单目标 + `*`解包的四种写法） ──
    b_seed = 7 + 2 * pid
    b_step = 3 + pid % 4
    b_add = 4 + pid
    b_mul = 2 + pid % 3
    s1 = b_seed + b_step
    s2 = b_seed + 2 * b_step
    s3 = b_seed + 3 * b_step
    s4 = b_seed + 4 * b_step
    s5 = b_seed + 5 * b_step
    b_e1 = b_seed * b_mul + s1                  # 单目标：p1[0]*mul + p1[1]
    b_e2 = s2 * b_mul + (s2 + b_add)
    b_e3 = s3 * b_mul + (s3 + b_add)
    b_e4 = s4 * b_mul + (s4 + b_add)
    b_e5 = s5 * b_mul + (s5 + b_add)

    # ── C节：元组成员是 string ──
    c_seed = 9 + 2 * pid                        # int64成员（也是函数的入参）
    c_step = 5 + pid
    c_lit = "ta%d_%d" % (pid, pid * 3 + 1)
    c_tail = "-x%d" % (pid + 2)
    c_suffix = "!%d" % (pid * 5 + 1)
    c_n2 = c_seed + c_step
    c_n3 = c_seed + 2 * c_step
    c_e1 = len(c_lit) + c_seed                  # ta_strSum：成员长度 + int64成员
    c_e2 = len(c_lit + c_tail) + c_n2
    c_e3_lit = c_lit + c_suffix                 # 工厂函数在返回值里拼上后缀

    # ── D节：元组成员是数组 ──
    d_a = 1 + pid
    d_b = 2 + pid
    d_c = 3 + pid
    d_d = 4 + pid
    d_a2 = 5 + pid
    d_b2 = 6 + pid
    d_c2 = 7 + pid
    d_d2 = 8 + pid
    d_k = 9 + pid
    d_e1 = d_a + d_b + d_c + d_d
    d_e2 = d_a2 + d_b2 + d_c2 + d_d2

    # ── E节：元组成员是嵌套元组 ──
    e_a = 10 + pid
    e_b = 20 + pid
    e_c = 30 + pid
    e_a2 = 40 + pid
    e_b2 = 50 + pid
    e_c2 = 60 + pid
    e_lit = "nest%d" % (pid * 2 + 1)
    e_n = 7 + pid
    e_k = 8 + 2 * pid
    e_e1 = e_a + e_b + e_c                      # 嵌套成员逐成员转换、数值不变
    e_e2 = e_a2 + e_b2 + e_c2

    # ── F节：元组成员是类（含向上转型） ──
    f_seed = 13 + 2 * pid
    f_step = 4 + pid % 3
    f_cls = 1000 + 13 * pid
    f_cls2 = 2000 + 17 * pid
    f_cls3 = 3000 + 19 * pid
    k1 = f_seed + f_step
    k2 = f_seed + 2 * f_step
    k3 = f_seed + 3 * f_step
    f_e1 = f_cls + k1                           # 工厂返回的(子类,int32)向上转型后求和
    f_e2 = f_cls2 + k2                          # 按下标读成员并调其方法
    f_e3 = f_cls3 + k3                          # 字面量实参里现场构造子类

    # ── G节：尾递归 + 元组实参 ──
    g_rounds = G_ROUNDS_CHOICES[pid % len(G_ROUNDS_CHOICES)]
    g_rounds2 = G_ROUNDS2_CHOICES[pid % len(G_ROUNDS2_CHOICES)]
    g_rounds3 = G_ROUNDS3_CHOICES[pid % len(G_ROUNDS3_CHOICES)]
    g_a = 3 + pid
    g_b = 5 + 2 * pid
    g_mul = 2 + pid % 3
    g_da = 1 + pid % 2
    g_db = 2 + pid % 2
    g_a2 = 7 + pid
    g_b2 = 4 + pid
    g_da2 = 1 + pid % 3
    g_db2 = 1 + pid % 4
    g_lit = "g%d" % (pid + 1)
    g_n = 11 + pid
    g_tail = "c%d" % (pid + 1)
    # (1) 内联元组字面量实参：每轮 t=(t[0]+da, t[1]+db)，n减1
    g_e1 = (g_a + g_rounds * g_da) * g_mul + (g_b + g_rounds * g_db)
    # (2) 元组变量实参：每轮 t[0]+da2、t[1]+db2，返回 t[0]-t[1]
    g_e2 = (g_a2 + g_rounds2 * g_da2) - (g_b2 + g_rounds2 * g_db2)
    # (3) 成员是string：每轮成员拼上tail、int64成员+1，返回 长度+int64成员
    g_e3 = (len(g_lit) + g_rounds3 * len(g_tail)) + (g_n + g_rounds3)

    substitution = {
        "TAG": tag,
        "PID": '"%s"' % project_id,      # 只出现在字符串拼接处

        "A_SEED": str(a_seed),
        "A_STEP": str(a_step),
        "A_ADD": str(a_add),
        "A_CLS": str(a_cls),
        "A_E1": str(a_e1),
        "A_E2": str(a_e2),
        "A_E3": str(a_e3),
        "A_E4": str(a_e4),
        "A_E5": str(a_e5),
        "A_E6": str(a_e6),

        "B_SEED": str(b_seed),
        "B_STEP": str(b_step),
        "B_ADD": str(b_add),
        "B_MUL": str(b_mul),
        "B_E1": str(b_e1),
        "B_E2": str(b_e2),
        "B_E3": str(b_e3),
        "B_E4": str(b_e4),
        "B_E5": str(b_e5),

        "C_SEED": str(c_seed),
        "C_STEP": str(c_step),
        "C_LIT": vl(c_lit),
        "C_TAIL": vl(c_tail),
        "C_SUFFIX": vl(c_suffix),
        "C_E1": str(c_e1),
        "C_E2": str(c_e2),
        "C_E3_LIT": vl(c_e3_lit),
        "C_E3_N": str(c_n3),
        "C_E3_LEN": str(len(c_e3_lit)),

        "D_A": str(d_a),
        "D_B": str(d_b),
        "D_C": str(d_c),
        "D_D": str(d_d),
        "D_A2": str(d_a2),
        "D_B2": str(d_b2),
        "D_C2": str(d_c2),
        "D_D2": str(d_d2),
        "D_K": str(d_k),
        "D_E1": str(d_e1),
        "D_E2": str(d_e2),
        "D_E3_LEN": "0",
        "D_E3_OTHER": str(d_k),

        "E_A": str(e_a),
        "E_B": str(e_b),
        "E_C": str(e_c),
        "E_A2": str(e_a2),
        "E_B2": str(e_b2),
        "E_C2": str(e_c2),
        "E_LIT": vl(e_lit),
        "E_N": str(e_n),
        "E_K": str(e_k),
        "E_E1": str(e_e1),
        "E_E2": str(e_e2),
        "E_LEN": str(len(e_lit)),

        "F_SEED": str(f_seed),
        "F_STEP": str(f_step),
        "F_CLS": str(f_cls),
        "F_CLS2": str(f_cls2),
        "F_CLS3": str(f_cls3),
        "F_E1": str(f_e1),
        "F_E2": str(f_e2),
        "F_E3": str(f_e3),

        "G_ROUNDS": str(g_rounds),
        "G_ROUNDS2": str(g_rounds2),
        "G_ROUNDS3": str(g_rounds3),
        "G_A": str(g_a),
        "G_B": str(g_b),
        "G_MUL": str(g_mul),
        "G_DA": str(g_da),
        "G_DB": str(g_db),
        "G_A2": str(g_a2),
        "G_B2": str(g_b2),
        "G_DA2": str(g_da2),
        "G_DB2": str(g_db2),
        "G_LIT": vl(g_lit),
        "G_N": str(g_n),
        "G_TAIL": vl(g_tail),
        "G_E1": str(g_e1),
        "G_E2": str(g_e2),
        "G_E3": str(g_e3),
    }
    summary = ("variant %s: A(seed=%d step=%d add=%d cls=%d) B(seed=%d step=%d add=%d mul=%d) "
               "C(seed=%d step=%d lit=%s tail=%s) D(%d,%d,%d,%d) E(lit=%s n=%d k=%d) "
               "F(seed=%d step=%d cls=%d/%d/%d) G(rounds=%d/%d/%d a=%d b=%d mul=%d)"
               % (tag, a_seed, a_step, a_add, a_cls, b_seed, b_step, b_add, b_mul,
                  c_seed, c_step, c_lit, c_tail, d_a, d_b, d_c, d_d,
                  e_lit, e_n, e_k, f_seed, f_step, f_cls, f_cls2, f_cls3,
                  g_rounds, g_rounds2, g_rounds3, g_a, g_b, g_mul))
    return substitution, summary, tag


def self_check(content: str, template_text: str, substitution: dict) -> None:
    """核对替换完毕的文本：没有残留占位符，且提供的占位符都被用到。"""
    remaining = sorted({part.split("}")[0] for part in content.split("${")[1:]})
    if remaining:
        raise SystemExit("ERROR: unresolved placeholders: %s" % remaining)
    unused = sorted(key for key in substitution if "${" + key + "}" not in template_text)
    if unused:
        raise SystemExit("ERROR: placeholders provided but never used: %s" % unused)


def cross_check(content: str, substitution: dict) -> None:
    """生成时的自检：期望值必须出现在生成文本的**对应锚点**上。

    锚点带上下文（形如`int32 want3 = <值>;`），既核对"Python算出的值与模板算式
    一致"，也核对它落在正确的那一节（防止改模板时把期望值挪到别的want上）。
    """
    checks = (
        ("A1", "A_E1", "int32 want1 = %s;"),
        ("A2", "A_E2", "int32 want2 = %s;"),
        ("A3", "A_E3", "int32 want3 = %s;"),
        ("A4", "A_E4", "int32 want4 = %s;"),
        ("A5", "A_E5", "int32 want5 = %s;"),
        ("A6", "A_E6", "int32 want6 = %s;"),
        ("B1", "B_E1", "int32 want1 = %s;"),
        ("B2", "B_E2", "int32 want2 = %s;"),
        ("B3", "B_E3", "int32 want3 = %s;"),
        ("B4", "B_E4", "int32 want4 = %s;"),
        ("B5", "B_E5", "int32 want5 = %s;"),
        ("C1", "C_E1", "int64 want1 = %s;"),
        ("C2", "C_E2", "int64 want2 = %s;"),
        ("C3", "C_E3_LIT", "u3[0] == %s"),
        ("C3n", "C_E3_N", "u3[1] == %s"),
        ("D1", "D_E1", "int64 want1 = %s;"),
        ("D2", "D_E2", "int64 want2 = %s;"),
        ("D3", "D_E3_LEN", "empty[0].length(), %s,"),
        ("D4", "D_E3_OTHER", "int32 want3 = %s;"),
        ("E1", "E_E1", "int64 want1 = %s;"),
        ("E2", "E_E2", "int64 want2 = %s;"),
        ("E3", "E_LIT", "nest3[0][0] == %s"),
        ("F1", "F_E1", "int64 want1 = %s;"),
        ("F2", "F_E2", "int64 want2 = %s;"),
        ("F3", "F_E3", "int64 want3 = %s;"),
        ("G1", "G_E1", "int64 want1 = %s;"),
        ("G2", "G_E2", "int64 want2 = %s;"),
        ("G3", "G_E3", "int64 want3 = %s;"),
    )
    for label, key, anchor in checks:
        pattern = anchor % substitution[key]
        if pattern not in content:
            raise SystemExit("ERROR: %s expected anchor %r not found in generated text"
                             % (label, pattern))
    # (G)节深递归的轮数必须越过未优化递归的栈上限（否则"跑得完"证明不了优化生效）
    for key in ("G_ROUNDS", "G_ROUNDS2"):
        if int(substitution[key]) < G_ROUNDS_MIN:
            raise SystemExit("ERROR: %s must be >= %d" % (key, G_ROUNDS_MIN))


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "tuple_args", "tuple_args.vla")
    output_dir = os.path.join(project_root, "template_projects", "tuple_args_%s" % project_id)
    os.makedirs(output_dir, exist_ok=True)

    substitution, summary, _tag = build_substitution(project_id)
    with open(template_path, "r", encoding="utf-8") as f:
        template_text = f.read()
    content = template_text
    for key, value in substitution.items():
        content = content.replace("${" + key + "}", value)
    self_check(content, template_text, substitution)
    cross_check(content, substitution)

    out_path = os.path.join(output_dir, "main.vla")
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)
    print("Generated: %s  [%s]" % (out_path, summary))

    # 模板目录里不应留下编译缓存（别让它跟着模板一起进入仓库快照）
    for leftover in ("__viola_cache__", "__log__"):
        shutil.rmtree(os.path.join(project_root, "template", "tuple_args", leftover),
                      ignore_errors=True)


if __name__ == "__main__":
    for argument in (sys.argv[1:] or ["0"]):
        generate(argument)
