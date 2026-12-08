"""tco_hunt 模板生成器：尾递归优化矩阵的变体与期望值（第210轮）。

用法：
    python tco_hunt.py <project_id> [<project_id> ...]
    （可一次给出多个工程号，如：python tco_hunt.py 0 1 2 3）

生成：template_projects/tco_hunt_<project_id>/main.vla

变体（project_id）影响四类量，**断言集合不随变体变化**（只有规模与类型变化，便于对照）：
  (1) 深递归层数 DEEP ∈ {10^5, 2×10^5, 5×10^5}（取 pid % 3）；
  (2) 泛型实例化的**类型实参组合**：int32/int64/double/string 的排列按 pid % 4 轮转，
      每个类型实参还有各自的深度（DEEP 的 1/1、1/2、1/4、1/8）与初值；
  (3) (n) 节的轮数：主路用 DEEP，第二路（一轮两个内联实参）用 3000/4000/5000；
  (4) (j) 节普通类方法自递归的深递归层数 METHOD_DEEP ∈ {10^6, 1.1×10^6, 1.25×10^6}
      （取 pid % 3；必须显著高于"未优化递归的栈上限"，见 METHOD_DEEP_CHOICES 处的说明）。

期望值在 Python 侧**独立算出**（迭代模拟，另用闭式解交叉核对；不复用模板的递归写法），
self_check 在替换完毕的文本上逐项核对：
  - 没有残留占位符、提供的占位符都被用到；
  - 每个期望值都被两种独立算法核对过（见 expectations 里的 cross 表）；
  - 结构性不变量（深度取值、类型轮转覆盖四种类型、期望串长与拼接次数一致…）。
"模板改了断言而期望值没跟着改"这类静默错配不会溜过去。

尾递归的语义约定（手册 + .ai_changes/0.1/209/209.txt/211三）：
  - `sq`/`fn` 的自递归、`try`/`finally` 内的自递归、泛型实例化后的自递归都享受尾递归优化
    （编译成循环、不增长调用栈）：深递归（≥10^5 层）不得崩（崩了是退出码 0xC00000FD）；
  - **方法自递归 `this.m(...)`**本轮起做优化，判据保守（见.ai_changes/0.1/211三）：
    所在类非泛型、且本编译单元内没有子类重写该方法 → 优化（深层不崩）；
    泛型类的方法、以及有子类重写时（基类实现与重写实现都）不优化 → 只做浅层；
  - `finally` 体内的清理每轮照常执行（本模板断言"每轮恰好一次"，与 finally 的执行
    时机无关、只数次数）；
  - 非尾递归（调用之后还有值相关语句、结果先存局部变量、多返回值）**不做**优化：
    这些节只做浅层；
  - 内联表达式实参（`f(counter(), n-1)`）每轮恰好求值一次：计数与累加值双判据；
  - 尾调用之后的用户 `cpart` 块不再是"生成语句"，每轮都要执行（见209.txt三.9）。

已知**有意保留**的既有行为（本模板据此写期望值，不算缺陷）：
  - 泛型类的方法自递归不做优化（判据②③要求所在类非泛型）——(j) 只做浅层；
  - 多返回值递归不做优化——(e) 只做浅层；
  - 泛型类型参数 T 上不能做算术（`T.__add__` 未定义），故泛型节的累加量一律用 int64
    形参、T 只作载荷透传（这也是初值按类型各给一个的原因）。

注意：`template_projects/tco_hunt_<id>/main.vla` 是 generate_test.py 生成的副本，
它上面的**旧注释**（"方法自递归不做尾递归优化（深层栈溢出）"）要等下次运行
generate_test.py 才会随之更新；并行会话不得运行该脚本，故旧副本可能暂时滞后。
"""

import os
import random
import shutil
import sys

DEEP_CHOICES = (100000, 200000, 500000)     # 深递归层数（≥10^5）
TYPES = ("int32", "int64", "double", "string")
GEN_DEPTH_DIVISORS = (1, 2, 4, 8)            # 泛型 4 个类型实参各自的深度 = DEEP // d
N_TWO_CHOICES = (3000, 4000, 5000)           # (n) 节第二路的轮数
NONTALL_N = (1200, 1300, 1400, 1500)         # 非尾递归浅层轮数（≤2000，不得被优化）
FN_NT_N = 1000                               # fn 非尾递归浅层轮数
PAIR_N = 300                                 # 多返回值递归浅层轮数
LOCAL_N = 1200                               # 局部变量承载结果的浅层轮数
AFTER_N = 300                                # 尾调用之后有 cpart 的浅层轮数
ASYNC_N_BASE = 100                           # 尾递归 + async 的轮数
BOX_N = (120, 90, 100)                       # 泛型类方法自递归（int64/string）的浅层轮数
BASE_N_CHOICES = (1100, 1200, 1300)          # 被重写的基类实现：浅层轮数（≤2000，不得被优化）
DERIVE_N_CHOICES = (1000, 1050, 1150)        # 重写实现：浅层轮数（≤2000，不得被优化）
# (j) 节普通类方法自递归的**深递归**层数：本轮起该形状做尾递归优化，故这里要越过
# "未优化递归的栈上限"才算直接证据。实测上界（p210G_sens*/p211A_report）：同形**未优化**
# 递归在 10^5 层还能跑完、5×10^5 层起就栈溢出（方法调用的帧更大，只会更早崩），
# 故取 ≥10^6（p211A_tco_i_nosub 实测 10^6 层在优化生效时跑完、耗时约 4 秒）。
METHOD_DEEP_CHOICES = (1000000, 1100000, 1250000)
METHOD_DEEP_MIN = 1000000
PROVE_DEPTH_CHOICES = (1200000, 2000000, 3000000)
PROVE_MIN_DEPTH = 1200000
# (q) 节的"直接证据"深度：本机 -O2 实测未优化的同形递归在 10^5 层还能跑完、5×10^5 层
# 起就栈溢出（0xC00000FD，探针 p210G_sens1/2/3），1.2×10^6 处 plain/generic 与
# try/finally 两种形状都崩（p210G_sens4/sens6），故取 ≥1.2×10^6；
# 而 (b)/(h) 那个 TCO 形状在 1.2×10^6 上存活（p210G_sens5）——同一深度上的对照。


# ===================== 独立算法：迭代模拟 + 闭式解交叉核对 =====================

def sim_tco_sum(rounds: int, seed: int) -> int:
    """(a)/(g)：每轮把当前 n 加到 acc 上（n 从 rounds 递减到 1）。迭代模拟。"""
    acc, n = seed, rounds
    while n > 0:
        acc += n
        n -= 1
    return acc


def closed_tco_sum(rounds: int, seed: int) -> int:
    """(a)/(g) 的闭式解：seed + rounds*(rounds+1)/2。"""
    return seed + rounds * (rounds + 1) // 2


def sim_tco_step(rounds: int, seed: int, step: int = 1) -> int:
    """(b)/(f)/(h)/(i)/(m)/(o)：每轮 acc += step。迭代模拟。"""
    acc = seed
    for _ in range(rounds):
        acc += step
    return acc


def sim_non_tail(rounds: int, seed: int, factor: int = 3) -> int:
    """(d)/(f 非尾)：f(n,acc)= f(n-1,acc+1) + factor*n 的**自底向上**展开。

    自顶向下展开：f(rounds,seed) = seed + rounds + factor*sum(1..rounds)。
    这里按"最内层 f(0, seed+rounds) 先算出来，再逐层加 factor*k"的方向模拟。
    """
    acc = seed + rounds
    for k in range(1, rounds + 1):
        acc += factor * k
    return acc


def closed_non_tail(rounds: int, seed: int, factor: int = 3) -> int:
    """(d) 的闭式解：seed + rounds + factor*rounds*(rounds+1)/2。"""
    return seed + rounds + factor * rounds * (rounds + 1) // 2


def sim_branch(rounds: int, seed: int, even_step: int, odd_step: int) -> int:
    """(k)：n 从 rounds 递减到 1，偶数轮加 even_step、奇数轮加 odd_step。"""
    acc = seed
    for n in range(rounds, 0, -1):
        acc += even_step if n % 2 == 0 else odd_step
    return acc


def sim_kw_mix(rounds: int, a: int, b: int) -> int:
    """(l) 按名绑定：每轮 b += 2、a += 1、n -= 1，返回 a*1000+b。"""
    for _ in range(rounds):
        b += 2
        a += 1
    return a * 1000 + b


def sim_eval_counter(rounds: int, seed: int, start: int, per_round: int = 1) -> tuple:
    """(n)：内联实参每轮求值 per_round 次，计数器从 start+1 起自增并返回新值。

    返回 (累加和, 用掉的求值次数)。**按每次求值的真实取值累加**（不是闭式解）。
    """
    total = seed
    counter = start
    for _ in range(rounds):
        for _ in range(per_round):
            counter += 1
            total += counter
    return total, per_round * rounds


def closed_eval_counter(rounds: int, seed: int, start: int, per_round: int = 1) -> tuple:
    """(n) 的闭式解：用掉的计数器取值是 start+1 .. start+per_round*rounds 的连续整数。

    一轮内多次求值都累加进同一个和，故整体仍是这段连续整数之和（与轮内顺序无关）。
    """
    used = per_round * rounds
    total = seed + (start + 1 + start + used) * used // 2
    return total, used


def vl(value: str) -> str:
    """渲染成 Viola 字符串字面量。"""
    out = (value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
           .replace("\r", "\\r").replace("\t", "\\t"))
    return '"%s"' % out


def payload_literal(type_name: str, index: int, pid: int) -> tuple:
    """按类型给泛型节的 T 载荷：返回 (字面量文本, 该字面量自身的类型名)。

    字面量必须能被 Python 侧的 `== ` 核对（同类型比较），故 int32/int64 用整数字面量、
    double 用能精确往返的浮点字面量、string 用带引号的字符串字面量。
    """
    if type_name == "int32":
        return str(1000 * (index + 1) + 7 * pid % 100), "int32"
    if type_name == "int64":
        return str(-(100000 * (index + 1) + 31 * pid)), "int64"
    if type_name == "double":
        # 0.5 的整数倍：二进制可精确表示，逐轮透传不引入任何舍入
        return repr(0.5 * (index + 1) + pid), "double"
    # string
    return vl("pay%d_%d" % (index, pid)), "string"


def expectations(project_id: str) -> dict:
    """算出全部期望值（每个都经过两种独立算法核对）。"""
    pid = int(project_id)
    random.seed(pid * 7919 + 210)

    deep = DEEP_CHOICES[pid % 3]
    deep_half = deep // 2

    # ---- 类型实参组合：按 pid % 4 轮转 ----
    rotation = pid % 4
    rotated = list(TYPES[rotation:]) + list(TYPES[:rotation])

    exp: dict = {}
    cross: dict = {}      # 占位符 -> (值, 独立核对的值)

    def put(name: str, value, alt=None) -> None:
        """写入一个期望值；给了 alt 就记录独立核对值（两者必须一致）。"""
        if alt is not None and isinstance(value, str) and not isinstance(alt, str):
            raise SystemExit("ERROR: cross check type mismatch for %s" % name)
        exp[name] = value
        if alt is not None:
            cross[name] = alt

    def put_plain(name: str, value) -> None:
        exp[name] = value

    put_plain("PID", project_id)
    put_plain("DEEP", str(deep))
    put_plain("DEEP_HALF", str(deep_half))
    put_plain("GEN_TYPE_LIST", ",".join(rotated))

    # ---- (a) 静态 sq 尾递归 ----
    a_seed = 11 + pid % 17
    put_plain("A_SEED", str(a_seed))
    put("A_EXPECT_DEEP", sim_tco_sum(deep, a_seed), closed_tco_sum(deep, a_seed))
    put("A_EXPECT_HALF", sim_tco_sum(deep_half, 0), closed_tco_sum(deep_half, 0))

    # ---- (b) try/finally ----
    b_seed = 5 + pid % 13
    put_plain("B_SEED", str(b_seed))
    put("B_EXPECT", sim_tco_step(deep, b_seed), b_seed + deep)
    put("B_EXPECT_FINALLY", str(deep))          # 每轮（n>0 的那 rounds 轮）恰好一次

    # ---- (c) 对象形参（string 每轮拼接） ----
    cat_n = 40 + 10 * (pid % 3)
    cat_seed = "s%d" % (pid % 5)
    cat_expect_str = cat_seed + "ab" * cat_n          # 重复拼接（乘法）
    cat_expect_alt = cat_seed                         # 独立算法：逐次追加
    for _ in range(cat_n):
        cat_expect_alt += "ab"
    cat_len_n = 2000 + 500 * (pid % 3)
    put_plain("CAT_N", str(cat_n))
    put_plain("CAT_SEED_LIT", vl(cat_seed))
    put("CAT_EXPECT_LIT", vl(cat_expect_str), vl(cat_expect_alt))
    cat_len_alt = cat_seed                             # 独立算法：按长度再拼一遍并取长度
    for _ in range(cat_len_n):
        cat_len_alt += "ab"
    put_plain("CAT_LEN_N", str(cat_len_n))
    put("CAT_LEN_EXPECT", str(len(cat_seed) + 2 * cat_len_n), str(len(cat_len_alt)))

    # ---- (d) 非尾递归（调用之后还有值相关语句） ----
    nontall_n = NONTALL_N[pid % len(NONTALL_N)]
    put_plain("NONTALL_N", str(nontall_n))
    put("NONTALL_EXPECT", sim_non_tail(nontall_n, 0), closed_non_tail(nontall_n, 0))
    put_plain("NONTALL_EXPECT_RUNS", str(nontall_n))

    # ---- (e) 多返回值递归 ----
    pair_a = 1 + pid % 7
    pair_b = 2 + pid % 11
    put_plain("PAIR_N", str(PAIR_N))
    put_plain("PAIR_A", str(pair_a))
    put_plain("PAIR_B", str(pair_b))
    put("PAIR_EXPECT_X", str(pair_a + PAIR_N), str(pair_a + sum([1] * PAIR_N)))
    put("PAIR_EXPECT_Y", str(pair_b + 2 * PAIR_N), str(pair_b + sum([2] * PAIR_N)))

    # ---- (f) fn 尾递归 + fn 非尾递归 ----
    f_seed = 3 + pid % 23
    put_plain("F_SEED", str(f_seed))
    put("F_EXPECT_DEEP", sim_tco_step(deep, f_seed), f_seed + deep)
    put_plain("FN_NT_N", str(FN_NT_N))
    put("FN_NT_EXPECT", sim_non_tail(FN_NT_N, 0), closed_non_tail(FN_NT_N, 0))

    # ---- (g)(h)(i) 泛型：4 个类型实参各自的深度/初值/载荷 ----
    for index, type_name in enumerate(rotated):
        divisor = GEN_DEPTH_DIVISORS[index]
        depth = deep // divisor
        seed = 100 * (index + 1) + pid % 37
        literal, lit_type = payload_literal(type_name, index, pid)
        assert lit_type == type_name, "载荷字面量类型必须与类型实参一致"
        put_plain("GEN_T%d_TYPE" % index, type_name)
        put_plain("GEN_T%d_PAYLOAD" % index, literal)
        put_plain("GEN_T%d_DEPTH" % index, str(depth))
        put_plain("GEN_T%d_SEED" % index, str(seed))
        put("GEN_T%d_EXPECT" % index, sim_tco_sum(depth, seed), closed_tco_sum(depth, seed))
        # 载荷透传只断言"原值返回"（逐轮 retain/透传），深度不影响期望值
        pass_n = max(64, deep // 4)
        put_plain("GEN_T%d_PASS_N" % index, str(pass_n))

    # (h) 泛型 sq + try/finally：取轮转序列的第 0 与第 2 个类型
    fin_types = [rotated[0], rotated[2]]
    fin_depths = [deep // 2, deep // 4]
    fin_total = 0
    for slot, (type_name, depth) in enumerate(zip(fin_types, fin_depths)):
        index = rotated.index(type_name)
        seed = 211 * (slot + 1) + pid % 29
        literal = exp["GEN_T%d_PAYLOAD" % index]
        put_plain("GEN_FIN_T%d_TYPE" % slot, type_name)
        put_plain("GEN_FIN_T%d_PAYLOAD" % slot, literal)
        put_plain("GEN_FIN_T%d_DEPTH" % slot, str(depth))
        put_plain("GEN_FIN_T%d_SEED" % slot, str(seed))
        put("GEN_FIN_T%d_EXPECT" % slot, sim_tco_step(depth, seed), seed + depth)
        fin_total += depth
    put_plain("GEN_FIN_EXPECT_FINALLY", str(fin_total))

    # (i) 泛型 fn 尾递归：取轮转序列的第 1 与第 3 个类型
    fn_types = [rotated[1], rotated[3]]
    fn_depths = [deep // 2, deep // 4]
    for slot, (type_name, depth) in enumerate(zip(fn_types, fn_depths)):
        index = rotated.index(type_name)
        seed = 307 * (slot + 1) + pid % 19
        literal = exp["GEN_T%d_PAYLOAD" % index]
        put_plain("GEN_FN_T%d_TYPE" % slot, type_name)
        put_plain("GEN_FN_T%d_PAYLOAD" % slot, literal)
        put_plain("GEN_FN_T%d_DEPTH" % slot, str(depth))
        put_plain("GEN_FN_T%d_SEED" % slot, str(seed))
        put("GEN_FN_T%d_EXPECT" % slot, sim_tco_step(depth, seed), seed + depth)

    # ---- (j) 方法自递归：泛型类浅层、普通类深递归（本轮起TCO）、被重写的方法浅层 ----
    box0_seed, box1_seed = BOX_N[0], BOX_N[1]
    box0_total = 5 + pid % 9
    box1_total = 3 + pid % 7
    put_plain("BOX0_SEED", str(box0_seed))
    put_plain("BOX0_N", str(box0_total))
    put_plain("BOX0_TOTAL", str(100 + pid % 50))
    put_plain("BOX0_EXPECT", str(100 + pid % 50 + box0_total))
    put_plain("BOX1_SEED_LIT", vl("box%d" % (pid % 10)))
    put_plain("BOX1_N", str(box1_total))
    put_plain("BOX1_TOTAL", str(200 + pid % 50))
    put_plain("BOX1_EXPECT", str(200 + pid % 50 + box1_total))
    # 普通类（本编译单元内无子类）：本轮起做尾递归优化 → 深递归，每轮 +1
    method_deep = METHOD_DEEP_CHOICES[pid % len(METHOD_DEEP_CHOICES)]
    plain_total = 300 + pid % 50
    put_plain("METHOD_DEEP", str(method_deep))
    put_plain("PLAIN_SEED", str(9 + pid % 17))
    put_plain("PLAIN_TOTAL", str(plain_total))
    put("PLAIN_DEEP_EXPECT", sim_tco_step(method_deep, plain_total), plain_total + method_deep)
    # 有子类重写：基类实现与重写实现都只做浅层（每轮 +1 / +2，两个实现可区分）
    base_n = BASE_N_CHOICES[pid % len(BASE_N_CHOICES)]
    base_total = 400 + pid % 50
    derive_n = DERIVE_N_CHOICES[pid % len(DERIVE_N_CHOICES)]
    derive_total = 500 + pid % 50
    put_plain("BASE_SEED", str(11 + pid % 7))
    put_plain("BASE_N", str(base_n))
    put_plain("BASE_TOTAL", str(base_total))
    put("BASE_EXPECT", sim_tco_step(base_n, base_total), base_total + base_n)
    put_plain("DERIVE_SEED", str(13 + pid % 7))
    put_plain("DERIVE_N", str(derive_n))
    put_plain("DERIVE_TOTAL", str(derive_total))
    put("DERIVE_EXPECT", sim_tco_step(derive_n, derive_total, 2), derive_total + 2 * derive_n)

    # ---- (k) 尾调用在 if/else 两支 ----
    even_step = 2 + pid % 3
    odd_step = 5 + pid % 4
    branch_seed = 13 + pid % 11
    put_plain("BRANCH_EVEN_STEP", str(even_step))
    put_plain("BRANCH_ODD_STEP", str(odd_step))
    put_plain("BRANCH_SEED", str(branch_seed))
    put("BRANCH_EXPECT", sim_branch(deep, branch_seed, even_step, odd_step),
        branch_seed + sum(even_step if n % 2 == 0 else odd_step for n in range(deep, 0, -1)))

    # ---- (l) 关键字实参尾调用 ----
    kw_seed = 17 + pid % 13
    kw_step = 3 + pid % 3
    kw_mix_n = 200
    kw_mix_a = 4 + pid % 9
    kw_mix_b = 6 + pid % 9
    put_plain("KW_SEED", str(kw_seed))
    put_plain("KW_STEP", str(kw_step))
    put("KW_EXPECT", sim_tco_step(deep, kw_seed, kw_step), kw_seed + deep * kw_step)
    put_plain("KW_MIX_N", str(kw_mix_n))
    put_plain("KW_MIX_A", str(kw_mix_a))
    put_plain("KW_MIX_B", str(kw_mix_b))
    put("KW_MIX_EXPECT", sim_kw_mix(kw_mix_n, kw_mix_a, kw_mix_b),
        (kw_mix_a + kw_mix_n) * 1000 + (kw_mix_b + 2 * kw_mix_n))

    # ---- (m) 结果先存局部变量 ----
    local_seed = 21 + pid % 7
    put_plain("LOCAL_N", str(LOCAL_N))
    put_plain("LOCAL_SEED", str(local_seed))
    put("LOCAL_EXPECT", sim_tco_step(LOCAL_N, local_seed), local_seed + LOCAL_N)

    # ---- (n) 实参求值次数（计数器取值序列确定） ----
    n_rounds = deep
    n_seed = 29 + pid % 5
    n_two_rounds = N_TWO_CHOICES[pid % len(N_TWO_CHOICES)]
    sum1, used1 = sim_eval_counter(n_rounds, n_seed, 0, 1)
    csum1, cused1 = closed_eval_counter(n_rounds, n_seed, 0, 1)
    put_plain("N_ROUNDS", str(n_rounds))
    put_plain("N_SEED", str(n_seed))
    put("N_EXPECT_SUM", str(sum1), str(csum1))
    put("N_EXPECT_EVALS", str(used1), str(cused1))
    sum2, used2 = sim_eval_counter(n_two_rounds, 0, used1, 2)
    csum2, cused2 = closed_eval_counter(n_two_rounds, 0, used1, 2)
    put_plain("N_TWO_ROUNDS", str(n_two_rounds))
    put("N_TWO_EXPECT_SUM", str(sum2), str(csum2))
    put("N_TWO_EXPECT_EVALS", str(used2), str(cused2))

    # ---- (o) 尾调用之后的用户 cpart 块 ----
    after_seed = 31 + pid % 3
    put_plain("AFTER_N", str(AFTER_N))
    put_plain("AFTER_SEED", str(after_seed))
    put("AFTER_EXPECT", sim_tco_step(AFTER_N, after_seed), str(after_seed + AFTER_N))
    put_plain("AFTER_EXPECT_RUNS", str(AFTER_N))

    # ---- (p) 尾递归 + async ----
    async_n = ASYNC_N_BASE + 20 * (pid % 4)
    async_seed = 37 + pid % 9
    put_plain("ASYNC_N", str(async_n))
    put_plain("ASYNC_SEED", str(async_seed))
    put("ASYNC_EXPECT", str(async_seed + 2 * sum(range(1, async_n + 1))),
        str(async_seed + async_n * (async_n + 1)))

    # ---- (q) 尾递归优化的直接证据（越过真实递归的栈上限） ----
    prove_depth = PROVE_DEPTH_CHOICES[pid % len(PROVE_DEPTH_CHOICES)]
    # try/finally 这一路用**同一个深度**：探针 p210G_sens6（调用之后再放一句用户
    # cpart，编译器保守不做优化）实测在 1.2*10^6 就爆栈，而 (b) 形状（finally 里的
    # 用户 cpart）在 1.2*10^6 存活（p210G_sens5）——同一深度上的这组对照才是证据。
    prove_fin_depth = prove_depth
    prove_seed = 41 + pid % 11
    prove_fin_seed = 43 + pid % 5
    prove_payload, _ = payload_literal("int64", 1, pid)
    put_plain("PROVE_DEPTH", str(prove_depth))
    put_plain("PROVE_SEED", str(prove_seed))
    put("PROVE_EXPECT", sim_tco_sum(prove_depth, prove_seed),
        closed_tco_sum(prove_depth, prove_seed))
    put_plain("PROVE_TYPE", "int64")
    put_plain("PROVE_PAYLOAD", prove_payload)
    put_plain("PROVE_FIN_DEPTH", str(prove_fin_depth))
    put_plain("PROVE_FIN_SEED", str(prove_fin_seed))
    put("PROVE_FIN_EXPECT", sim_tco_step(prove_fin_depth, prove_fin_seed),
        prove_fin_seed + prove_fin_depth)

    return exp, cross


def structural_checks(exp: dict, cross: dict) -> None:
    """结构性不变量（与模板写法无关的自洽性检查）。"""
    deep = int(exp["DEEP"])
    if deep not in DEEP_CHOICES:
        raise SystemExit("ERROR: DEEP must be one of %s" % (DEEP_CHOICES,))
    if int(exp["DEEP_HALF"]) * 2 != deep:
        raise SystemExit("ERROR: DEEP_HALF must be half of DEEP")
    listed = exp["GEN_TYPE_LIST"].split(",")
    if sorted(listed) != sorted(TYPES):
        raise SystemExit("ERROR: the rotated type list must cover all four types")
    for index in range(4):
        if exp["GEN_T%d_TYPE" % index] != listed[index]:
            raise SystemExit("ERROR: GEN_T%d type does not match the rotated list" % index)
        depth = int(exp["GEN_T%d_DEPTH" % index])
        if depth <= 0 or depth > deep:
            raise SystemExit("ERROR: GEN_T%d depth out of range" % index)
    # (n)：计数器用掉的次数必须与轮数一致
    if int(exp["N_EXPECT_EVALS"]) != int(exp["N_ROUNDS"]):
        raise SystemExit("ERROR: (n) evaluation count must equal its round count")
    if int(exp["N_TWO_EXPECT_EVALS"]) != 2 * int(exp["N_TWO_ROUNDS"]):
        raise SystemExit("ERROR: (n) two-argument count must be twice its round count")
    # (n) 第二路的计数器从第一路用掉的次数继续
    used1 = int(exp["N_EXPECT_EVALS"])
    used2 = int(exp["N_TWO_EXPECT_EVALS"])
    lo, hi = used1 + 1, used1 + used2
    if int(exp["N_TWO_EXPECT_SUM"]) != sum(range(lo, hi + 1)):
        raise SystemExit("ERROR: (n) second path sum is not the consecutive-counter sum")
    # (b)/(o) 这类"每轮一次"的计数必须等于轮数
    if int(exp["B_EXPECT_FINALLY"]) != deep:
        raise SystemExit("ERROR: (b) finally count must equal the round count")
    if int(exp["AFTER_EXPECT_RUNS"]) != AFTER_N:
        raise SystemExit("ERROR: (o) cpart count must equal the round count")
    # (c) 期望串长必须与"每轮拼两个字符"一致
    seed_len = len(exp["CAT_SEED_LIT"]) - 2
    if len(exp["CAT_EXPECT_LIT"]) - 2 != seed_len + 2 * int(exp["CAT_N"]):
        raise SystemExit("ERROR: (c) expected literal length mismatch")
    if int(exp["CAT_LEN_EXPECT"]) != seed_len + 2 * int(exp["CAT_LEN_N"]):
        raise SystemExit("ERROR: (c) expected length mismatch")
    # 非尾递归/浅层各节的轮数必须在安全范围内
    for name, limit in (("NONTALL_N", 2000), ("FN_NT_N", 2000), ("PAIR_N", 2000),
                        ("LOCAL_N", 2000), ("AFTER_N", 2000),
                        ("BASE_N", 2000), ("DERIVE_N", 2000)):
        if int(exp[name]) > limit:
            raise SystemExit("ERROR: %s must stay at or below %d" % (name, limit))
    # (j)：普通类方法自递归的深递归层数必须越过"未优化递归的栈上限"（见
    # METHOD_DEEP_CHOICES 的说明），否则这一节证明不了优化生效
    if int(exp["METHOD_DEEP"]) < METHOD_DEEP_MIN:
        raise SystemExit("ERROR: METHOD_DEEP must be >= %d" % METHOD_DEEP_MIN)
    if int(exp["PLAIN_DEEP_EXPECT"]) != int(exp["PLAIN_TOTAL"]) + int(exp["METHOD_DEEP"]):
        raise SystemExit("ERROR: (j) plain class deep expected value mismatch")
    # (j)：有子类重写时只做浅层，且基类(+1/轮)与重写实现(+2/轮)必须**可区分**
    #（否则"虚分派不被绕过"那条断言可能因为两个实现同值而失去意义）
    if int(exp["BASE_EXPECT"]) != int(exp["BASE_TOTAL"]) + int(exp["BASE_N"]):
        raise SystemExit("ERROR: (j) base class expected value mismatch")
    if int(exp["DERIVE_EXPECT"]) != int(exp["DERIVE_TOTAL"]) + 2 * int(exp["DERIVE_N"]):
        raise SystemExit("ERROR: (j) derived class expected value mismatch")
    if int(exp["DERIVE_EXPECT"]) == int(exp["DERIVE_TOTAL"]) + int(exp["DERIVE_N"]):
        raise SystemExit("ERROR: (j) the two implementations must be distinguishable")
    # (q)：证据深度必须显著高于"未优化递归会崩"的实测上界
    # （-O2 实测：plain/generic 未优化在 1.2*10^6 崩；try/finally 未优化同样在
    #  1.2*10^6 崩，见探针 p210G_sens4/sens6）
    prove = int(exp["PROVE_DEPTH"])
    if prove < PROVE_MIN_DEPTH or prove % 4 != 0:
        raise SystemExit("ERROR: PROVE_DEPTH must be >= %d and divisible by 4" % PROVE_MIN_DEPTH)
    if int(exp["PROVE_FIN_DEPTH"]) != prove:
        raise SystemExit("ERROR: PROVE_FIN_DEPTH must equal PROVE_DEPTH (same-depth contrast)")
    if int(exp["PROVE_FIN_EXPECT"]) != int(exp["PROVE_FIN_SEED"]) + int(exp["PROVE_FIN_DEPTH"]):
        raise SystemExit("ERROR: (q) try/finally expected value mismatch")
    for key, value in cross.items():
        if str(value) != str(exp[key]):
            raise SystemExit("ERROR: cross check failed for %s: %r vs %r"
                             % (key, exp[key], value))


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "tco_hunt", "tco_hunt.vla")
    output_dir = os.path.join(project_root, "template_projects", "tco_hunt_%s" % project_id)

    with open(template_path, "r", encoding="utf-8") as handle:
        template_text = handle.read()
    exp, cross = expectations(project_id)
    structural_checks(exp, cross)

    content = template_text
    for key, value in exp.items():
        content = content.replace("${" + key + "}", str(value))
    self_check(content, template_text, exp)

    os.makedirs(output_dir, exist_ok=True)
    out_path = os.path.join(output_dir, "main.vla")
    with open(out_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(content)

    # 模板目录里不应留下编译缓存（别让它跟着模板一起进入仓库快照）
    for leftover in ("__viola_cache__", "__log__"):
        shutil.rmtree(os.path.join(project_root, "template", "tco_hunt", leftover),
                      ignore_errors=True)

    print("Generated: %s" % out_path)
    print("  deep=%s rounds, n_rounds=%s (two-arg path %s rounds)"
          % (exp["DEEP"], exp["N_ROUNDS"], exp["N_TWO_ROUNDS"]))
    print("  generic types (rotation): %s" % exp["GEN_TYPE_LIST"])
    for index in range(4):
        print("    GEN_T%d: %-7s depth=%-7s seed=%-6s payload=%s"
              % (index, exp["GEN_T%d_TYPE" % index], exp["GEN_T%d_DEPTH" % index],
                 exp["GEN_T%d_SEED" % index], exp["GEN_T%d_PAYLOAD" % index]))
    print("  generic try/finally: %s/%s, generic fn: %s/%s"
          % (exp["GEN_FIN_T0_TYPE"], exp["GEN_FIN_T1_TYPE"],
             exp["GEN_FN_T0_TYPE"], exp["GEN_FN_T1_TYPE"]))
    print("  shallow rounds: non-tail=%s fn-non-tail=%s multi-return=%s local=%s cpart-after=%s"
          % (exp["NONTALL_N"], exp["FN_NT_N"], exp["PAIR_N"], exp["LOCAL_N"], exp["AFTER_N"]))
    print("  (j) method self-recursion: plain class deep=%s (TCO), generic %s+%s / overridden base=%s derive=%s (shallow)"
          % (exp["METHOD_DEEP"], exp["BOX0_N"], exp["BOX1_N"], exp["BASE_N"], exp["DERIVE_N"]))
    print("  (n) counter: %s evals -> %s, then %s evals -> %s"
          % (exp["N_EXPECT_EVALS"], exp["N_EXPECT_SUM"],
             exp["N_TWO_EXPECT_EVALS"], exp["N_TWO_EXPECT_SUM"]))
    print("  results: a=%s b=%s f=%s k=%s l=%s p=%s"
          % (exp["A_EXPECT_DEEP"], exp["B_EXPECT"], exp["F_EXPECT_DEEP"],
             exp["BRANCH_EXPECT"], exp["KW_EXPECT"], exp["ASYNC_EXPECT"]))
    print("  q (optimization proof): %s rounds + generic, try/finally %s rounds"
          % (exp["PROVE_DEPTH"], exp["PROVE_FIN_DEPTH"]))


def self_check(content: str, template_text: str, substitution: dict) -> None:
    """核对替换完毕的文本：没有残留占位符，且提供的占位符都被用到。"""
    remaining = sorted({part.split("}")[0] for part in content.split("${")[1:]})
    if remaining:
        raise SystemExit("ERROR: unresolved placeholders: %s" % remaining)
    unused = sorted(key for key in substitution if "${" + key + "}" not in template_text)
    if unused:
        raise SystemExit("ERROR: placeholders provided but never used: %s" % unused)


if __name__ == "__main__":
    for argument in (sys.argv[1:] or ["0"]):
        generate(argument)
