"""cpart_hunt 模板生成器：cpart（Viola源码里内嵌C代码）语义矩阵的变体与期望值。

用法：
    python cpart_hunt.py <project_id> [<project_id> ...]
    （可一次给出多个工程号，如：python cpart_hunt.py 0 1 2 3）

生成：template_projects/cpart_hunt_<project_id>/main.vla

断言集合不随变体变化（每节一个独立的小sq函数、自带断言、由main依次调用；
每变体34条断言 = A1 B1 C1 D1 E1 F1 G2 H2 I5 J4 K1 L5 M1 N3 O5），
变体（project_id）只影响：
  (1) 各节的规模：G/H两节的递归轮数（即"尾调用之后的cpart块"的执行轮数）、
      I节的累加次数与静态累加器初值、B节的循环上界、K节的缓冲区大小；
  (2) 各节的随机化常量（种子、增量、乘数、关键字名等）；
  (3) cpart里C代码的**类型拼写**：`int32_t`/`uint32_t`与`viola$lang$int32`/
      `viola$lang$uint32`两种写法在各变体里互为"主/辅"拼写（两者都是运行库
      typedef出来的同一类型，都必须能编过）。

期望值全部在Python侧按模板里的算式**独立重算**一遍后写进生成的.vla；生成时
self_check会核对"占位符都被替换、都被用到"以及"期望值与模板算式一致"。
"""
import os
import shutil
import sys

# M/N两节用的"名字撞C关键字"的局部变量名（都在编译器的C_KEYWORDS里，生成C时加`$c`
# 后缀）。每个变体取一个，逐个覆盖（M与N用同一个，故每个名字至少被一个变体覆盖）。
KEYWORD_LOCALS = ("register", "volatile", "extern", "typedef",
                  "inline", "restrict", "short", "signed")

# cpart里C代码的两种类型拼写（互为别名：runtime.h里`typedef int32_t viola$lang$int32;`）
TYPE_SPELLINGS = (("int32_t", "uint32_t"), ("viola$lang$int32", "viola$lang$uint32"))


def fnv1a_low_byte(data: bytes) -> int:
    """模板里 ch_hash_<tag> 的算式（FNV-1a 32位，取低8位）。"""
    h = 2166136261
    for b in data:
        h = ((h ^ b) * 16777619) & 0xFFFFFFFF
    return h & 0xFF


def fnv1a_bytes(count: int, value: int) -> bytes:
    """memset(fill)后缓冲区的字节内容（fill按unsigned char截断）。"""
    return bytes([value & 0xFF] * count)


def sum_loop_values(rounds: int, step: int, init: int) -> int:
    """secI_loop(rounds, step) 的返回值：第k次 secI_bump(step) 返回 init+k*step。

    调用顺序是"最外层先调"（secI_loop先bump、再递归），故返回的是
    init+step、init+2*step、…、init+rounds*step 之和。
    """
    return sum(init + k * step for k in range(1, rounds + 1))


def build_substitution(project_id: str) -> tuple[dict, str, str]:
    """按变体号算出全部占位符的值，并独立重算每节的期望值。

    return: (替换表, 变体说明文本, 正文字符串)
    """
    pid = int(project_id)
    if pid < 0 or pid >= 8:
        raise SystemExit("ERROR: project id must be in 0..7 (got %s)" % project_id)

    tag = project_id
    sections = "A B C D E F G H I J K L M N O P"

    # ── A节：转义花括号的嵌套控制流 ──
    a_mul = 2 + pid % 3
    a_add = 5 + pid
    a_seed = 1 + pid
    a_even_add = 4 + pid
    a_big = 40 + 3 * pid
    a_big_sub = 7 + pid
    a_odd_mul = 2 + pid % 2
    a_v0 = a_seed * a_mul + a_add              # ch_seed(a_seed)
    a_w0 = a_v0 + a_v0                         # ch_a_twice(a_v0)
    if a_v0 % 2 == 0:
        a_v1 = a_v0 + a_even_add
    elif a_v0 > a_big:
        a_v1 = a_v0 - a_big_sub
    else:
        a_v1 = a_v0 * a_odd_mul
    a_w1 = a_w0 + a_v1
    a_expect = a_v1 * 2 + a_w1

    # ── B节：不转义花括号的嵌套控制流 ──
    b_seed = 2 + pid
    b_n = 6 + pid
    b_mod = 3 + pid % 3
    b_extra = 9 + pid
    b_v = b_seed * a_mul + a_add               # 同一个 ch_seed_<tag>
    b_acc = 0
    for i in range(1, b_n + 1):
        if i % b_mod == 0:
            b_acc += b_v * i
        else:
            b_acc -= i
    b_acc += b_extra
    b_expect = b_acc

    # ── C节：cpart改写常量初值的局部变量 ──
    c_init = 10 + pid
    c_add = 5 + pid
    c_bonus = 100 + 10 * pid
    c_probe = 7 + pid
    c_expect_flag = c_init + c_add + c_bonus   # probe == c_probe 恒真

    # ── D节：cpart只读的局部变量 ──
    d_base = 12 + 3 * pid
    d_mul = 2 + pid % 4
    d_add = 6 + pid
    d_expect = (d_base * d_mul + d_add) + 1    # seen + same(=1)

    # ── E节：嵌套块内声明的局部变量（唯一名 + #define映射）──
    e_inner_init = 4 + pid
    e_mul = 2 + pid % 3
    e_add = 3 + 2 * pid
    e_seed = 5 + pid
    e_out_mul = 3 + pid % 2
    e_inner = e_inner_init * e_mul + e_add
    e_deeper = (e_seed * a_mul + a_add) + e_inner
    e_expect = e_inner * e_out_mul + e_deeper

    # ── F节：只被cpart提到过的局部变量 ──
    f_init = 20 + pid
    f_add = 6 + pid
    f_expect = (f_init + f_add) * 2

    # ── G/H节：尾调用之后的用户cpart块（普通递归/带async分派）──
    g_rounds = 5 + pid
    g_expect = 2 * g_rounds
    h_rounds = 4 + pid
    h_expect = 2 * h_rounds

    # ── I节：模块级cpart的静态累加器（多个函数使用）──
    i_init = 1000 + 37 * pid
    i_rounds = 2 + pid % 3
    i_step = 3 + pid
    i_s2 = 11 + pid
    i_s3 = 5 + 2 * pid
    i_box_slot = 100 + pid
    i_sum_expect = sum_loop_values(i_rounds, i_step, i_init)
    i_b_expect = i_init + i_rounds * i_step + i_s2
    i_expect = i_b_expect + i_s3
    i_m_expect = i_expect + i_box_slot

    # ── J节：方法体里的cpart访问 `_this->成员` ──
    j_start = 10 + pid
    j_step1 = 3 + pid
    j_factor = 2 + pid % 3
    j_step2 = 7 + pid
    j_e1 = j_start + j_step1
    j_e2 = j_e1 * j_factor
    j_e3 = j_e2 + j_step2

    # ── K节：cpart里调用C标准库 ──
    k_n = 16 + 4 * pid
    k_fill = 3 + pid
    k_sum = k_n * k_fill + k_fill              # memset后的总和 + ptr[4]
    k_hash = fnv1a_low_byte(fnv1a_bytes(k_n, k_fill))
    k_expect = k_sum + k_hash

    # ── L节：fn函数体按返回值依赖裁剪语句 ──
    l_n = 5 + pid
    l_base = 0                                 # 计数器初值（模块级cpart里是0）
    l_drop_delta = 0                           # 未被依赖的调用语句被丢弃
    l_drop_result = l_n + 1
    l_keep_delta = 1                           # 被返回值依赖的调用语句保留
    l_keep_result = l_n + 0                    # ch_l_bump()返回0

    # ── M节：cpart里引用被重命名的变量 ──
    m_kw = KEYWORD_LOCALS[pid % len(KEYWORD_LOCALS)]
    m_seed = 3 + pid
    m_add = 4 + pid
    m_plain = 6 + pid
    m_mul = 2 + pid % 3
    m_kw_arg = 8 + pid
    m_extra = 2 + pid
    m_v = m_seed * a_mul + a_add
    m_expect = (m_v + m_add) + (m_plain * m_mul) + (m_kw_arg * 2 + m_extra)

    # ── N节：嵌套块内撞关键字的局部变量（cpart里写`名$c`）+ 内层遮蔽外层 ──
    #     与M节用同一个关键字名：函数体层与嵌套块内**同名**，故两层互相遮蔽，
    #     同一书写名`名$c`在不同块层解析到不同的C名（函数体层无映射、块内靠映射）
    n_kw = m_kw
    n_seed = 6 + pid
    n_plain = 11 + 2 * pid                     # 函数体层普通名（会被内层同名遮蔽）
    n_plain_shadow = 40 + 3 * pid              # 嵌套块内同名普通名（遮蔽外层）
    n_kw_init = 3 + 2 * pid                    # 嵌套块内关键字名的初值
    n_mul = 2 + pid % 4
    n_v = n_seed * a_mul + a_add               # 外层关键字名 = ch_seed(n_seed)
    n_a_expect = n_v * 2 + n_plain             # 第一个cpart：外层两个名字都按C名直接书写
    n_inner = n_kw_init * n_mul + n_plain_shadow   # 嵌套块内cpart：关键字名*乘数 + 普通名
    n_b_expect = n_inner
    n_cd_expect = n_v + n_plain                # 内层遮蔽未改动外层变量（外层值原样读回）

    # ── O节：try/catch/finally体内的常量初值局部量（只被同块cpart读写）+ 异常早退路径 ──
    #     三种体各一个常量初值局部量；catch体经"主动throw"进入；finally体两条路径都走。
    o_seed = 8 + 2 * pid
    o_mul = 2 + pid % 3
    o_add = 5 + pid
    o_try_init = 21 + 2 * pid
    o_catch_init = 30 + 3 * pid
    o_fin_init = 40 + 4 * pid
    o_msg = '"o-boom-%d"' % pid
    o_try_expect = o_try_init * o_mul + o_add      # cpart：t_local = t_local*Mul + Add
    o_catch_expect = o_catch_init + o_add          # cpart：c_local = c_local + Add
    o_fin_expect = o_fin_init + o_add              # cpart：f_local = f_local + Add
    o_late_expect = o_seed * a_mul + a_add         # ch_seed(o_seed)：抛点之后的cpart没执行
    o_runs_expect = 2                              # catch体1次 + finally体1次

    # ── cpart里C代码的类型拼写（变体间主/辅互换）──
    t_int, t_uint = TYPE_SPELLINGS[pid % 2]
    t_alt = TYPE_SPELLINGS[(pid + 1) % 2][0]

    substitution = {
        "PID": '"%s"' % project_id,      # 只出现在字符串拼接处
        "TAG": tag,                      # 出现在C标识符与字符串内部
        "SECTIONS": sections,

        "T_INT": t_int,
        "T_UINT": t_uint,
        "T_ALT": t_alt,

        "A_MUL": str(a_mul),
        "A_ADD": str(a_add),
        "A_SEED": str(a_seed),
        "A_EVEN_ADD": str(a_even_add),
        "A_BIG": str(a_big),
        "A_BIG_SUB": str(a_big_sub),
        "A_ODD_MUL": str(a_odd_mul),
        "A_EXPECT": str(a_expect),

        "B_SEED": str(b_seed),
        "B_N": str(b_n),
        "B_MOD": str(b_mod),
        "B_EXTRA": str(b_extra),
        "B_EXPECT": str(b_expect),

        "C_INIT": str(c_init),
        "C_ADD": str(c_add),
        "C_BONUS": str(c_bonus),
        "C_PROBE": str(c_probe),
        "C_EXPECT_FLAG": str(c_expect_flag),

        "D_BASE": str(d_base),
        "D_MUL": str(d_mul),
        "D_ADD": str(d_add),
        "D_EXPECT": str(d_expect),

        "E_INNER_INIT": str(e_inner_init),
        "E_MUL": str(e_mul),
        "E_ADD": str(e_add),
        "E_SEED": str(e_seed),
        "E_OUT_MUL": str(e_out_mul),
        "E_EXPECT": str(e_expect),

        "F_INIT": str(f_init),
        "F_ADD": str(f_add),
        "F_EXPECT": str(f_expect),

        "G_ROUNDS": str(g_rounds),
        "G_EXPECT": str(g_expect),
        "H_ROUNDS": str(h_rounds),
        "H_EXPECT": str(h_expect),

        "I_INIT": str(i_init),
        "I_ROUNDS": str(i_rounds),
        "I_STEP": str(i_step),
        "I_S2": str(i_s2),
        "I_S3": str(i_s3),
        "I_BOX_SLOT": str(i_box_slot),
        "I_EXPECT": str(i_expect),
        "I_SUM_EXPECT": str(i_sum_expect),
        "I_B_EXPECT": str(i_b_expect),
        "I_M_EXPECT": str(i_m_expect),

        "J_START": str(j_start),
        "J_STEP1": str(j_step1),
        "J_FACTOR": str(j_factor),
        "J_STEP2": str(j_step2),
        "J_E1": str(j_e1),
        "J_E2": str(j_e2),
        "J_E3": str(j_e3),

        "K_N": str(k_n),
        "K_FILL": str(k_fill),
        "K_EXPECT": str(k_expect),

        "L_N": str(l_n),
        "L_BASE": str(l_base),
        "L_DROP_DELTA": str(l_drop_delta),
        "L_DROP_RESULT": str(l_drop_result),
        "L_KEEP_DELTA": str(l_keep_delta),
        "L_KEEP_RESULT": str(l_keep_result),

        "M_KW": m_kw,
        "M_SEED": str(m_seed),
        "M_ADD": str(m_add),
        "M_PLAIN": str(m_plain),
        "M_MUL": str(m_mul),
        "M_KW_ARG": str(m_kw_arg),
        "M_EXTRA": str(m_extra),
        "M_EXPECT": str(m_expect),

        "N_KW": n_kw,
        "N_SEED": str(n_seed),
        "N_PLAIN": str(n_plain),
        "N_PLAIN_SHADOW": str(n_plain_shadow),
        "N_KW_INIT": str(n_kw_init),
        "N_MUL": str(n_mul),
        "N_A_EXPECT": str(n_a_expect),
        "N_B_EXPECT": str(n_b_expect),
        "N_CD_EXPECT": str(n_cd_expect),

        "O_SEED": str(o_seed),
        "O_MUL": str(o_mul),
        "O_ADD": str(o_add),
        "O_TRY_INIT": str(o_try_init),
        "O_CATCH_INIT": str(o_catch_init),
        "O_FIN_INIT": str(o_fin_init),
        "O_MSG": o_msg,
        "O_TRY_EXPECT": str(o_try_expect),
        "O_CATCH_EXPECT": str(o_catch_expect),
        "O_FIN_EXPECT": str(o_fin_expect),
        "O_LATE_EXPECT": str(o_late_expect),
        "O_RUNS_EXPECT": str(o_runs_expect),
    }
    summary = ("variant %s: ctype=%s/alt=%s keyword=%s/M,N rounds(G/H)=%d/%d "
               "I(init=%d rounds=%d step=%d) N(plain=%d shadow=%d kwinit=%d) "
               "O(try=%d catch=%d fin=%d mul=%d add=%d)"
               % (tag, t_int, t_alt, m_kw, g_rounds, h_rounds,
                  i_init, i_rounds, i_step, n_plain, n_plain_shadow, n_kw_init,
                  o_try_init, o_catch_init, o_fin_init, o_mul, o_add))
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
    """生成时的自检：期望值必须与写进.vla的常量逐项一致（防止改模板时忘改算式）。

    逐项核对"Python算出的期望值"确实出现在生成文本里对应节的chk调用附近。
    """
    checks = (
        ("A", "A_EXPECT"), ("B", "B_EXPECT"), ("C", "C_EXPECT_FLAG"),
        ("D", "D_EXPECT"), ("E", "E_EXPECT"), ("F", "F_EXPECT"),
        ("G", "G_EXPECT"), ("H", "H_EXPECT"), ("I", "I_EXPECT"),
        ("J", "J_E3"), ("K", "K_EXPECT"), ("M", "M_EXPECT"),
        ("N", "N_A_EXPECT"), ("N", "N_B_EXPECT"), ("N", "N_CD_EXPECT"),
        ("O", "O_TRY_EXPECT"), ("O", "O_CATCH_EXPECT"), ("O", "O_FIN_EXPECT"),
        ("O", "O_LATE_EXPECT"), ("O", "O_RUNS_EXPECT"),
    )
    for label, key in checks:
        value = substitution[key]
        if ("%s;" % value) not in content and ("%s)" % value) not in content:
            raise SystemExit("ERROR: %s expected value %s not found in generated text"
                             % (label, value))


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "cpart_hunt", "cpart_hunt.vla")
    output_dir = os.path.join(project_root, "template_projects", "cpart_hunt_%s" % project_id)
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
        shutil.rmtree(os.path.join(project_root, "template", "cpart_hunt", leftover),
                      ignore_errors=True)


if __name__ == "__main__":
    for argument in (sys.argv[1:] or ["0"]):
        generate(argument)
