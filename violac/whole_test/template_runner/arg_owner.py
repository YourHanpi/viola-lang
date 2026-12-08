"""arg_owner 模板生成器：非原生被调方的"转交所有权实参"归还判据的变体（见.ai_changes/0.1/212二.4）。

用法：
    python arg_owner.py <project_id> [<project_id> ...]

生成：template_projects/arg_owner_<project_id>/arg_owner.vla

变体（project_id）影响三件事，断言集合不变：
  (1) 调用次数 N ∈ {1500, 2000, 2500}（净增判据与N无关：每次调用泄漏一~两个字面量时
      会线性增长到数十KB，远超过噪声上限；实测修复前 2000 次净增 96KB）；
  (2) 元组字面量的两个成员 T0/T1 与 T_ADD；
  (3) 期望值由 Python 侧按模板里的同一算式独立重算。

BOUND：存活堆字节数（tt_live）的"净增"判据。227轮把上限从4096放宽到16384——
**同一个二进制**反复运行，tuple阶段的净增在968/3884之间跳变、偶尔到5456（实测40次：
24次3884、10次968、其余6次散布在2916~5456），即CRT堆段在一次批量调用期间是否增长
（以及在何处增长）受堆布局/ASLR影响，噪声本身就有几KB，4096的旧上限落在噪声带里：
本轮整体测试里 arg_owner_3/arg_owner_7 因此在满载下偶发失败（各自单独重跑必过，
同一二进制40次里有3次>4096）。真正的"每次调用泄漏一~两个字面量"在N=1500~2500时是
72KB~120KB，与16384仍有4~7倍余量，钉子依然有效（见.ai_changes/0.1/227五）。
"""
import os
import sys

N_CHOICES = (1500, 2000, 2500)
T_CHOICES = ((2, 3), (5, 7), (11, 13))
ADD_CHOICES = (0, 1, 2)
BOUND = 16384
# 242轮查明族内偶发FAIL的**真正根因**（见.ai_changes/0.1/242五·测试基建）：模板第一
# 阶段（元组/数组字面量实参）的净增原先用`uint64`相减（`(h1 - h0) <= BOUND`），
# 而后几个阶段都按有符号取差（213五.4已修过一次同类）。当CRT堆在两次测量之间
# **回缩**（延迟释放/堆段回缩，实测净增本在数百字节~4KB间跳动），无符号相减下溢
# 成接近2^64的数、断言随即误报"no per-call leak"。改成有符号取差后本族连续
# 24/24通过（3轮×8变体），BOUND因此维持16384（真实泄漏72KB~120KB，余量4倍以上）。


def sim_tup(rounds: int, t0: int, t1: int, t_add: int) -> int:
    """tup 的迭代模拟：每轮把当前 n 的 (n, n+1) 作为参数，最后一轮加上 T_ADD。"""
    n: int = rounds
    while n > 0:
        if n - 1 <= 0:
            # 下一轮的实参是 (n, n+1)，其返回值 r = n + (n+1) + T_ADD
            return n + (n + 1) + t_add
        n -= 1
    return t0 + t1 + t_add


def sim_arr(rounds: int, t0: int, t1: int) -> int:
    """arr 的迭代模拟：底轮的实参是 (n, n+1, n+2)，返回三者之和。"""
    n: int = rounds
    while n > 0:
        if n - 1 <= 0:
            return n + (n + 1) + (n + 2)
        n -= 1
    return t0 + t1 + t0


def build(project_id: str) -> tuple[dict, str]:
    pid: int = int(project_id)
    n: int = N_CHOICES[pid % len(N_CHOICES)]
    t0, t1 = T_CHOICES[pid % len(T_CHOICES)]
    t_add: int = ADD_CHOICES[pid % len(ADD_CHOICES)]
    sub: dict = {
        "N": str(n),
        "T0": str(t0),
        "T1": str(t1),
        "T_ADD": str(t_add),
        "TUP_EXPECT": str(n * sim_tup(1, t0, t1, t_add)),
        "ARR_EXPECT": str(n * sim_arr(1, t0, t1)),
        # 函数值调用（见.ai_changes/0.1/213二.2）：每轮 f((T0, T1)) 得 T0+T1，
        # f([T0, T1, T0]) 得 2*T0+T1
        "FV_TUP_EXPECT": str(n * (t0 + t1)),
        "FV_ARR_EXPECT": str(n * (2 * t0 + t1)),
        # 关键字实参的函数值调用（见.ai_changes/0.1/229五.16）：f(left=T0, right=T1)
        "FV_KW_EXPECT": str(n * (t0 + t1)),
        # 对象更新式覆盖对象成员（见.ai_changes/0.1/229五.1）：更新后的text长36
        "UPD_EXPECT": str(n * 36),
        "BOUND": str(BOUND),
    }
    return sub, "N=%d t=(%d,%d) add=%d" % (n, t0, t1, t_add)


def generate(project_id: str) -> None:
    base_dir: str = os.path.dirname(os.path.abspath(__file__))
    project_root: str = os.path.dirname(base_dir)
    template_path: str = os.path.join(project_root, "template", "arg_owner", "arg_owner.vla")
    output_dir: str = os.path.join(project_root, "template_projects", "arg_owner_%s" % project_id)
    os.makedirs(output_dir, exist_ok=True)
    sub, note = build(project_id)
    text: str = open(template_path, encoding="utf-8").read()
    for key, value in sub.items():
        text = text.replace("${%s}" % key, value)
    if "${" in text:
        raise SystemExit("ERROR: unreplaced placeholder in generated text")
    for key in ("TUP_EXPECT", "ARR_EXPECT", "FV_TUP_EXPECT", "FV_ARR_EXPECT", "BOUND"):
        if sub[key] not in text:
            raise SystemExit("ERROR: substitution %s not used" % key)
    with open(os.path.join(output_dir, "arg_owner.vla"), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("arg_owner variant %s: %s" % (project_id, note))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python arg_owner.py <project_id> [<project_id> ...]")
        sys.exit(1)
    for arg in sys.argv[1:]:
        generate(arg)
