"""tco_xmod 模板生成器：**跨模块**方法自递归TCO判据的变体（见.ai_changes/0.1/212二.1、三）。

用法：
    python tco_xmod.py <project_id> [<project_id> ...]

生成：template_projects/tco_xmod_<project_id>/{base.vla,main.vla}

变体（project_id）影响两件事，**断言集合随之只增不减**（便于对照）：
  (1) 子类是否定义在**另一个模块**里：
        pid 偶数 → main.vla 不定义子类：A.acc 应当做尾递归优化，深递归 ${DEEP} 层不崩栈；
        pid 奇数 → main.vla 定义 B（重写 acc，每轮 +2）与 C（只继承、不重写）：
                   A.acc 按判据保守不优化（只做浅层；C 继承它，故 C 也只做浅层），
                   B.acc 自身是重写者、本轮起也做优化（.ai_changes/0.1/212二.2"放宽判据⑥"）：
                   ${DEEP} 层深递归不崩栈，且虚分派不被绕过。
  (2) 深递归层数 DEEP ∈ {10^6, 1.1×10^6, 1.25×10^6}（取 pid % 3，与tco_hunt同口径：
      必须显著高于"未优化递归的栈上限"）；浅层轮数 SHALLOW ∈ {1200, 1400, 1600}。

期望值在Python侧**独立算出**（迭代模拟，不复用模板的递归写法）。
"""
import os
import sys

DEEP_CHOICES = (1000000, 1100000, 1250000)
SHALLOW_CHOICES = (1200, 1400, 1600)
BASE_STEP_CHOICES = (1, 3, 5)
DERIVE_STEP = 2          # 重写实现在基类步长之外再加的固定增量
SEED_CHOICES = (7, 11, 13)
CLASS_C_SEED_CHOICES = (3, 5, 9)


def sim_sum(rounds: int, seed: int, step: int) -> int:
    """(a)：n 从 rounds 递减到 1，每轮 total += step；迭代模拟。"""
    total: int = seed
    n: int = rounds
    while n > 0:
        total += step
        n -= 1
    return total


def build(project_id: str) -> tuple[dict, str]:
    pid: int = int(project_id)
    deep: int = DEEP_CHOICES[pid % len(DEEP_CHOICES)]
    shallow: int = SHALLOW_CHOICES[pid % len(SHALLOW_CHOICES)]
    base_step: int = BASE_STEP_CHOICES[pid % len(BASE_STEP_CHOICES)]
    seed: int = SEED_CHOICES[pid % len(SEED_CHOICES)]
    c_seed: int = CLASS_C_SEED_CHOICES[pid % len(CLASS_C_SEED_CHOICES)]
    derive_step: int = base_step + DERIVE_STEP
    has_subclass: bool = (pid % 2) == 1

    sub: dict = {
        "DEEP": str(deep),
        "SHALLOW": str(shallow),
        "BASE_STEP": str(base_step),
    }
    if has_subclass:
        subclass_block = (
            "// 模块乙里的子类：B 重写 acc（每轮 +%d），C 只继承不重写\n"
            "class B extends A {\n"
            "    public sq __new__(int64 s) -> (this) {\n"
            "        super = A(s);\n"
            "    }\n"
            "\n"
            "    public sq acc(int64 n, int64 total) -> (int64 result) {\n"
            "        if (n <= 0) {\n"
            "            result = total;\n"
            "            return;\n"
            "        }\n"
            "        result = this.acc(n - 1, total + %d);\n"
            "    }\n"
            "}\n"
            "\n"
            "class C extends A {\n"
            "    public sq __new__(int64 s) -> (this) {\n"
            "        super = A(s);\n"
            "    }\n"
            "}\n"
            "\n" % (derive_step, derive_step))
        body = "".join([
            "    A a(%d);\n" % seed,
            "    checkEq(a.acc(%d, 0), %d, \"cross-module override present: A.acc is conservative (shallow, no TCO)\");\n"
            % (shallow, sim_sum(shallow, 0, base_step)),
            "    check(a.peek() == %d, \"base instance member intact\");\n" % seed,
            "    B b(%d);\n" % seed,
            "    checkEq(b.acc(%d, 0), %d, \"overriding implementation self-recursion, deep: %d rounds (relaxed criterion)\");\n"
            % (deep, sim_sum(deep, 0, derive_step), deep),
            "    check(b.peek() == %d, \"subclass instance member intact\");\n" % seed,
            "    A up = b;\n",
            "    checkEq(up.acc(%d, 0), %d, \"virtual dispatch is not bypassed (base reference, derived instance)\");\n"
            % (shallow, sim_sum(shallow, 0, derive_step)),
            "    C c(%d);\n" % c_seed,
            "    checkEq(c.acc(%d, 0), %d, \"inheriting subclass uses the base implementation (shallow)\");\n"
            % (shallow, sim_sum(shallow, 0, base_step)),
            "    check(c.peek() == %d, \"inheriting subclass instance member intact\");\n" % c_seed,
            "    print(\"completed\\n\");\n",
        ])
        sub["SUBCLASS_BLOCK"] = subclass_block
        sub["MAIN_BODY"] = body
    else:
        body = "".join([
            "    A a(%d);\n" % seed,
            "    checkEq(a.acc(%d, 0), %d, \"no subclass anywhere: A.acc is TCO'd, deep %d rounds\");\n"
            % (deep, sim_sum(deep, 0, base_step), deep),
            "    check(a.peek() == %d, \"instance member intact\");\n" % seed,
            "    print(\"completed\\n\");\n",
        ])
        sub["SUBCLASS_BLOCK"] = ""
        sub["MAIN_BODY"] = body
    note: str = ("subclass in another module" if has_subclass else "no subclass") + \
        " deep=%d shallow=%d base_step=%d seed=%d" % (deep, shallow, base_step, seed)
    return sub, note


def self_check(text: str, sub: dict) -> None:
    """核对占位符都被替换、模板骨架都被用到。

    注：SHALLOW 只出现在"有子类"那一支的断言里，无子类变体用不到它，
    故不逐项要求"每个值都出现"，只查占位符已清空与骨架已用上。
    """
    if "${" in text:
        raise SystemExit("ERROR: unreplaced placeholder in generated text")
    for key in ("SUBCLASS_BLOCK", "MAIN_BODY"):
        if sub[key] != "" and sub[key] not in text:
            raise SystemExit("ERROR: substitution %s not used" % key)


def cross_check(text: str, sub: dict, pid: int) -> None:
    """用带上下文的锚点核对关键期望值确实出现在生成文本的对应位置。"""
    deep = int(sub["DEEP"])
    shallow = int(sub["SHALLOW"])
    base_step = int(sub["BASE_STEP"])
    has_subclass: bool = (pid % 2) == 1
    if not has_subclass:
        # 无子类那一支：A.acc 深递归（正是"跨模块没有重写时仍然优化"的断言）
        if ("a.acc(%d, 0), %d" % (deep, sim_sum(deep, 0, base_step))) not in text:
            raise SystemExit("ERROR: no-subclass deep expectation mismatch (pid %d)" % pid)
        return
    # 有子类那一支：A.acc 只做浅层、B.acc 做深层（放宽判据⑥后的重写实现）
    if "a.acc(%d, 0), %d" % (shallow, sim_sum(shallow, 0, base_step)) not in text:
        raise SystemExit("ERROR: shallow base expectation mismatch (pid %d)" % pid)
    if "b.acc(%d, 0), %d" % (deep, sim_sum(deep, 0, base_step + DERIVE_STEP)) not in text:
        raise SystemExit("ERROR: deep override expectation mismatch (pid %d)" % pid)


def generate(project_id: str) -> None:
    base_dir: str = os.path.dirname(os.path.abspath(__file__))
    project_root: str = os.path.dirname(base_dir)
    template_dir: str = os.path.join(project_root, "template", "tco_xmod")
    output_dir: str = os.path.join(project_root, "template_projects", "tco_xmod_%s" % project_id)
    os.makedirs(output_dir, exist_ok=True)
    sub, note = build(project_id)

    base_src: str = open(os.path.join(template_dir, "base.vla"), encoding="utf-8").read()
    for key in ("BASE_STEP",):
        base_src = base_src.replace("${%s}" % key, sub[key])
    if "${" in base_src:
        raise SystemExit("ERROR: unreplaced placeholder in base.vla")

    main_src: str = open(os.path.join(template_dir, "main.vla"), encoding="utf-8").read()
    for key, value in sub.items():
        main_src = main_src.replace("${%s}" % key, value)
    self_check(main_src, sub)
    cross_check(main_src, sub, int(project_id))

    with open(os.path.join(output_dir, "base.vla"), "w", encoding="utf-8", newline="\n") as f:
        f.write(base_src)
    with open(os.path.join(output_dir, "main.vla"), "w", encoding="utf-8", newline="\n") as f:
        f.write(main_src)
    print("tco_xmod variant %s: %s" % (project_id, note))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python tco_xmod.py <project_id> [<project_id> ...]")
        sys.exit(1)
    for arg in sys.argv[1:]:
        generate(arg)
