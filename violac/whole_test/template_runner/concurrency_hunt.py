"""concurrency_hunt 模板生成器：并发/异步/资源管理矩阵的变体与期望值（见.ai_changes/0.1/209）。

用法：
    python concurrency_hunt.py <project_id> [<project_id> ...]
    （可一次给出多个工程号，如：python concurrency_hunt.py 0 1 2 3）

生成：template_projects/concurrency_hunt_<project_id>/main.vla

变体（project_id）影响三类量，断言集合不随变体变化：
  (1) churn 的**批大小**（5/10/25/50）与由此决定的轮数（1000/批），保证每个变体都覆盖
      PAIRS=1000 对增删；段长取轮数的1/4，用于"取中间快照、只对后三段断言上界"；
  (2) 各段落的规模参数（交替轮数、异步轮数、异常轮数、观察窗口）；
  (3) 随机载荷与随机标识符（请求号、任务实参、字符串实参、数组种子）。

期望值在 Python 侧独立算出后写进生成的 .vla（self_check 会把"模板要用的量"与
"本文件算出的量"逐项核对）：
  - 异常消息长度：boom(i) 的消息是 "boom "+str(i)，catch 里返回 2+len(消息)；
  - 嵌套异常：innerBoom(i) 的消息是 "inner "+str(i)，同样返回 2+len；
  - 整数累加：valueOf(i)=2i+1，i=0..N-1 的和为 N*N（本文件直接按等差数列求和，
    不复用模板里的累加写法）；
  - churn 的"计入上界的对数"= 3*段长*批大小（第1段含运行库惰性分配，不计入）；
  - 上界：在册堆字节 2500B/对（0.1 接受的语义 ≈1.6KB/对，只断言上界）、
    RSS 4096B/对、内联表达式实参缺陷 64B/轮（实测40B/轮，只断言上界）。
  - 句柄：churn 窗口净增 ≤2（实测0）、结束时 ≤ 起始基线+12（实测固定残差≤5，不随
    线程数与增删对数增长；阶梯抬到50线程时 ≈2句柄/活线程，收束后全部归还）。
  - 严格判据（.ai_changes/0.1/222二.3："↑可以这一轮做"）都跑**两个同形状同规模的连续
    窗口**，断言**两个窗口的在册堆净增都恰好为0**（零容差）。运行库唯一会落进窗口的
    一次性惰性分配是"新建工作线程的启动分配"（222轮定标：一颗1936B的块，随线程创建
    而出现、随线程退出而释放，实测恒有"块数==活线程数"，连同伴随小块共2160~2184B/
    线程）；它发生在新线程自己的启动过程里，与创建方异步（setThreadsNum返回时新线程
    可能还没被调度到，见.ai_changes/0.1/221一.34的1/99假失败）。模板因此在每个严格窗口
    取起点之前先跑一次"屏障预热"（warmStrictCheck：K=线程数-1个自旋任务同时在跑 =
    K个不同工作线程都已启动 = 它们的一次性分配都已落下），之后才取窗口起点；221轮
    曾把判据放宽成"两窗口合计 ≤6份×2240B"，代价是灵敏度下降，现已恢复零容差。
"""

import os
import random
import shutil
import sys

PAIRS = 1000                     # 每个变体都要覆盖的增删对数（≥1000）
BATCH_CHOICES = (5, 10, 25, 50)  # 都能整除 PAIRS，且轮数能被4整除（段长=轮数/4）
HEAP_PER_PAIR_MAX = 2500         # 在册堆字节/对的上界（实测≈1589B/对）
RSS_PER_PAIR_MAX = 4096          # 工作集/对的上界（实测≈1.6KB/对）
HEAP_PER_TEMP_ARG_MAX = 64       # 已知缺陷（内联表达式实参被求值两次）每轮净增上界：实测40B/轮
HANDLE_JITTER_MAX = 2            # churn 窗口的句柄净增上界（实测0：每线程的句柄在退役时释放）
HANDLE_RESIDUE_MAX = 12          # 结束时句柄相对起始基线的上界（实测≤5的固定残差，含抖动余量）
# 严格判据（.ai_changes/0.1/222二.3："↑可以这一轮做"）恢复零容差：两个窗口的在册堆净增
# 都必须恰好为0。窗口前由模板的"屏障预热"（warmStrictCheck）把运行库的一次性惰性
# 分配全部吃掉——唯一会落进窗口的是"新建工作线程的启动分配"（222轮定标：1936B/线程，
# 见文件头），它在模板里被预热到窗口起点之前。221轮曾用"两窗口合计 ≤6份×2240B=13440B"
# 吸收它，代价是灵敏度下降（30轮那段要≥224B/轮才抓得住），现已不再需要。
WORDS = ("viola", "concurrency", "worker", "listener", "async", "handle", "queue",
         "slots", "sched", "threads")


def sum_odd(count: int) -> int:
    """valueOf(i)=2i+1（i=0..count-1）之和：按等差数列独立算出（=count^2）。"""
    return count * count


def boom_expect(value: int) -> int:
    """模板里 catch 分支的返回值：2 + len("boom " + str(value))。"""
    return 2 + len("boom " + str(value))


def inner_expect(value: int) -> int:
    """嵌套内层异常：2 + len("inner " + str(value))。"""
    return 2 + len("inner " + str(value))


def generate(project_id: str) -> None:
    if os.name != "nt":
        # This matrix measures Windows CRT heap/working-set/handle APIs directly.
        # There is no POSIX equivalent with the same accounting semantics.
        print(f"SKIP concurrency_hunt_{project_id}: Windows-only resource probes")
        return
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_path = os.path.join(project_root, "template", "concurrency_hunt",
                                 "concurrency_hunt.vla")
    output_dir = os.path.join(project_root, "template_projects",
                              f"concurrency_hunt_{project_id}")
    os.makedirs(output_dir, exist_ok=True)

    pid = int(project_id)
    random.seed(pid + 2090)

    # ===== 段落规模 =====
    batch = BATCH_CHOICES[pid % len(BATCH_CHOICES)]
    assert PAIRS % batch == 0, "批大小必须整除 PAIRS"
    rounds = PAIRS // batch
    assert rounds % 4 == 0, "轮数必须能被4整除（段长=轮数/4）"
    seg = rounds // 4
    measured_pairs = 3 * seg * batch          # 只有后三段计入堆/RSS上界
    inter_pairs = 40 + 5 * (pid % 5)          # 40..60
    async_rounds = 200 + 25 * (pid % 4)       # 200..275
    boom_rounds = 60 + 10 * (pid % 3)         # 60..80
    grm_boom_rounds = 20 + 5 * (pid % 4)      # 20..35（每轮会在stderr留一行报告）
    poll_limit_ms = 1000
    overlap_limit_ms = 1500 + 100 * (pid % 4)
    slow_ms = 300
    busy_ms = 250
    del_upper_ms = 2000
    observe_ms = 120 + 20 * (pid % 3)
    settle_ms = 60
    del_after_ms = 40
    temp_arg_rounds = 40 + 5 * (pid % 4)     # 40..55（内联实参缺陷的定标轮数）
    grm_poll_limit_ms = 2000

    # ===== 载荷与标识符 =====
    seed_who = random.randint(5, 40)
    seed_ovl = random.randint(2, 99)
    seed_a = random.randint(10, 90)
    seed_nest = random.randint(3, 40)
    seed_inner = random.randint(1, 9)                 # 单位数：消息长度固定
    seed_decl = random.randint(1, 9)
    seed_b1 = random.randint(1, 9)
    seed_b2 = random.randint(10, 99)
    seed_b3 = random.randint(100, 999)
    seed_q = random.randint(5, 50)
    seed_busy = random.randint(10, 80)
    arr_seed = random.randint(1, 50)
    str_arg = random.choice(WORDS)
    type_base = 500 + 7 * pid                          # 请求号都避开内建处理器的段
    t_seq1 = type_base
    t_seq2 = type_base + 1
    t_unreg = type_base + 2
    t_dup = type_base + 3
    t_boom = type_base + 4
    t_after = type_base + 5
    t_drain = type_base + 6
    assert len({t_seq1, t_seq2, t_unreg, t_dup, t_boom, t_after, t_drain}) == 7

    substitution = {
        # 模板里 ${PID} 只出现在字符串拼接处（"变体" + ${PID} + "…"），故带引号替换
        "${PID}": f'"{project_id}"',

        "${PAIRS}": str(PAIRS),
        "${BATCH}": str(batch),
        "${ROUNDS}": str(rounds),
        "${SEG}": str(seg),
        "${MEASURED_PAIRS}": str(measured_pairs),
        "${HEAP_PER_PAIR_MAX}": str(HEAP_PER_PAIR_MAX),
        "${RSS_PER_PAIR_MAX}": str(RSS_PER_PAIR_MAX),
        "${HANDLE_JITTER_MAX}": str(HANDLE_JITTER_MAX),
        "${HANDLE_RESIDUE_MAX}": str(HANDLE_RESIDUE_MAX),

        "${INTER_PAIRS}": str(inter_pairs),
        "${POLL_LIMIT_MS}": str(poll_limit_ms),
        "${OVERLAP_LIMIT_MS}": str(overlap_limit_ms),
        "${SLOW_MS}": str(slow_ms),
        "${BUSY_MS}": str(busy_ms),
        "${DEL_UPPER_MS}": str(del_upper_ms),
        "${OBSERVE_MS}": str(observe_ms),
        "${SETTLE_MS}": str(settle_ms),
        "${DEL_AFTER_MS}": str(del_after_ms),
        "${GRM_POLL_LIMIT_MS}": str(grm_poll_limit_ms),

        "${ASYNC_ROUNDS}": str(async_rounds),
        "${TEMP_ARG_ROUNDS}": str(temp_arg_rounds),
        "${HEAP_PER_TEMP_ARG_MAX}": str(HEAP_PER_TEMP_ARG_MAX),
        "${BOOM_ROUNDS}": str(boom_rounds),
        "${GRM_BOOM_ROUNDS}": str(grm_boom_rounds),
        "${SUM_EXPECT}": str(sum_odd(async_rounds)),

        "${SEED_WHO}": str(seed_who),
        "${SEED_OVL}": str(seed_ovl),
        "${SEED_A}": str(seed_a),
        "${SEED_NEST}": str(seed_nest),
        "${NEST_EXPECT}": str(seed_nest * 2 + 1 + 100),
        "${SEED_INNER}": str(seed_inner),
        "${INNER_EXPECT}": str(inner_expect(seed_inner)),
        "${SEED_DECL}": str(seed_decl),
        "${DECL_EXPECT}": str(boom_expect(seed_decl)),
        "${SEED_B1}": str(seed_b1),
        "${SEED_B2}": str(seed_b2),
        "${SEED_B3}": str(seed_b3),
        "${BOOM_LEN_1}": str(boom_expect(seed_b1)),
        "${BOOM_LEN_2}": str(boom_expect(seed_b2)),
        "${BOOM_LEN_3}": str(boom_expect(seed_b3)),
        "${SEED_Q}": str(seed_q),
        "${SEED_BUSY}": str(seed_busy),

        "${STR_ARG}": str_arg,
        "${GREET_STR}": f"hello {str_arg}",
        "${ARR_SEED}": str(arr_seed),
        "${ARR_LAST}": str(arr_seed + 2),

        "${T_SEQ1}": str(t_seq1),
        "${T_SEQ2}": str(t_seq2),
        "${T_UNREG}": str(t_unreg),
        "${T_DUP}": str(t_dup),
        "${T_BOOM}": str(t_boom),
        "${T_AFTER}": str(t_after),
        "${T_DRAIN}": str(t_drain),
    }

    with open(template_path, "r", encoding="utf-8") as f:
        template_text = f.read()
    content = template_text
    for key, value in substitution.items():
        content = content.replace(key, value)
    self_check(content, template_text, substitution)

    out_path = os.path.join(output_dir, "main.vla")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(content)

    # 模板目录里不应留下编译缓存（别让它跟着模板一起进入仓库快照）
    for leftover in ("__viola_cache__", "__log__"):
        shutil.rmtree(os.path.join(project_root, "template", "concurrency_hunt", leftover),
                      ignore_errors=True)

    print(f"Generated: {output_dir}/")
    print(f"  churn: {PAIRS} pairs (batch={batch} x {rounds} rounds, seg={seg}, "
          f"measured={measured_pairs})")
    print(f"  temp_arg_rounds={temp_arg_rounds} (bound {HEAP_PER_TEMP_ARG_MAX}B/round)")
    print(f"  handles: window <= +{HANDLE_JITTER_MAX}, final <= base+{HANDLE_RESIDUE_MAX}")
    print(f"  strict windows: net growth of each window must be exactly 0 "
          f"(onetime allocations are pre-warmed away by the barrier warmup)")
    print(f"  async_rounds={async_rounds} boom_rounds={boom_rounds} "
          f"grm_boom_rounds={grm_boom_rounds} inter_pairs={inter_pairs}")
    print(f"  request ids: seq1={t_seq1} seq2={t_seq2} unreg={t_unreg} dup={t_dup} "
          f"boom={t_boom} after={t_after} drain={t_drain}")


def self_check(content: str, template_text: str, substitution: dict) -> None:
    """核对替换完毕的模板：没有残留占位符，且每个提供的占位符都真的用到。"""
    remaining = sorted({part.split("}")[0] for part in content.split("${")[1:]})
    if remaining:
        raise SystemExit(f"ERROR: unresolved placeholders: {remaining}")
    unused = sorted(key for key in substitution if key not in template_text)
    if unused:
        raise SystemExit(f"ERROR: placeholders provided but never used: {unused}")


if __name__ == "__main__":
    for argument in (sys.argv[1:] or ["0"]):
        generate(argument)
