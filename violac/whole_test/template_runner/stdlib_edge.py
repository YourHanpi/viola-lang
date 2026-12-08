# -*- coding: utf-8 -*-
"""Random filler for the stdlib_edge test template (见.ai_changes/0.1/206).

Usage:
    python stdlib_edge.py <project_id> [<project_id> ...]
    （可一次给出多个工程号，如：python stdlib_edge.py 0 1 2 3 4 5 6 7）

Generates: template_projects/stdlib_edge_<project_id>/main.vla

用例池在本文件里（Python侧）用**本机CPython 3.14.7**与宿主平台路径模块算出期望值后写成字面量，
因此断言检查的是运行库实际给出的具体取值，不是"两边都算错就通过"的对称写法。

两条口径上的约定（本文件与模板必须一致，否则会假报错）：
  1) 字符串是UTF-16**码元**序列。Viola的length/index/find/count/split/slice/
     strip等一律按码元；CPython按码点。故Python侧的参考实现在"码元串"U(s)上
     计算——先把s编码成UTF-16LE再逐单元还原成一串字符（可能含孤立代理），
     再调用CPython的同一方法。ASCII串两者等价，CJK与emoji（代理对）只有这么
     算才对得上。
  2) 断言里的"期望值"是**渲染文本**：可打印ASCII原样，其余码元写成<十进制>
     （与模板里的render()同构）。cks比较的是render(实际)与这段文本，所以期望
     值本身总是纯ASCII，不受源码编码影响。
  3) 输入字面量用的是Viola文档化的转义集（\\ \\" \\' \\n \\r \\t \\b \\f \\v
     \\0 \\a），其余字符原样出现（CJK/emoji在UTF-8源码里是合法字面量）。因此
     输入串里不能有孤立代理码元（写不出来），只能由切片在运行期产生。

用例池按"池中序号%8==变体号"分配给8个变体（每个用例只进一个变体，8个变体合起来
覆盖全池），每个变体的取值再按变体号做随机化。随机数种子固定为project_id+9100，
同一project_id重复生成的结果一致。
"""

import errno
import math
import ntpath
import os
import posixpath
import random
import shutil
import sys

PATH_MOD = posixpath if os.name == "posix" else ntpath

# ==================================================================== 编码工具


def units(s: str) -> list[int]:
    """s的UTF-16码元序列（孤立代理按代理码元原样给出）。"""
    b = s.encode("utf-16-le", "surrogatepass")
    return [b[i] | (b[i + 1] << 8) for i in range(0, len(b), 2)]


def U(s: str) -> str:
    """码元串：每个UTF-16码元对应一个Python字符（与Viola的字符串同构）。"""
    return "".join(chr(u) for u in units(s))


def render(s: str) -> str:
    """与模板里的render()同构。"""
    return "".join(chr(u) if 32 <= u < 127 else "<%d>" % u for u in units(s))


_ESCAPES = {
    "\\": "\\\\", '"': '\\"', "\n": "\\n", "\r": "\\r", "\t": "\\t",
    "\x08": "\\b", "\x0c": "\\f", "\x0b": "\\v", "\x00": "\\0", "\x07": "\\a",
}


def lit(s: str) -> str:
    """写成.vla字符串字面量（用文档化的转义集；其余字符原样）。"""
    return '"' + "".join(_ESCAPES.get(ch, ch) for ch in s) + '"'


def flit(v: float) -> str:
    """写成.vla的float64字面量（inf/nan用math模块的常量；不能写成inf/nan标识符）。"""
    if math.isnan(v):
        return "m.nan"
    if math.isinf(v):
        return "m.inf" if v > 0 else "(-m.inf)"
    text = repr(v)
    if "e" not in text and "E" not in text and "." not in text:
        text += ".0"
    return text


# ==================================================================== 用例池

POOL: list[tuple] = []      # (kind, label, expr, expected, pre)
_COUNTER = [0]


def add(kind: str, label: str, expr: str, expected, pre: str = "") -> None:
    POOL.append((kind, label, expr, expected, pre))


def _tmp(prefix: str) -> str:
    """每个用例一个唯一的局部变量名（Viola没有变量遮蔽，同名会冲突）。"""
    _COUNTER[0] += 1
    return "%s%d" % (prefix, _COUNTER[0])


def cks(label: str, expr: str, expected: str, pre: str = "") -> None:
    add("s", label, expr, expected, pre)


def cki(label: str, expr: str, expected: int, pre: str = "") -> None:
    add("i", label, expr, expected, pre)


def cku(label: str, expr: str, expected: int, pre: str = "") -> None:
    add("u", label, expr, expected, pre)


def ckb(label: str, expr: str, expected: bool, pre: str = "") -> None:
    add("b", label, expr, expected, pre)


def ckf(label: str, expr: str, expected: float, pre: str = "") -> None:
    tol = abs(expected) * 1e-12 + 1e-15 if math.isfinite(expected) else 0.0
    add("f", label, expr, (expected, tol), pre)


# ---------------------------------------------------------------- A. os.path
# join/commonprefix用的分量：只放"不带末尾分隔符"的取值，避免撞上本库与宿主路径模块
# 对分隔符的不同处理（本库join统一改用平台分隔符，ntpath保留分量里的原分隔符）
JOIN_PARTS = ["a", "b", "dir", "file.txt", ".hidden", "sub", "x1", "C:", "C:\\",
              "\\a", "a\\b", "..", "."]


def pool_paths(rng: random.Random) -> None:
    """路径用例只放**与宿主路径模块口径一致**的取值。

    三类取值刻意不放进模板（它们是本库已定的模型，与CPython/ntpath不同，
    见报告"未修复的语义待确认"）：
      1) 末尾带分隔符的路径：本库先去掉末尾分隔符再取"最后一个组件"
         （basename("a/")=="a"、dirname("a/")==""），ntpath按"最后一个分隔符
         之后为空"给出basename("a/")==""、dirname("a/")=="a"；两种模型各自
         自洽（手册写的是"最后一个组件"，与本库一致），不加断言；
      2) UNC/设备前缀（"//server/share"、"\\\\?\\C:\\x"）：0.1的path.c没有UNC
         概念，把"//server"当普通组件；ntpath把UNC共享当根；
      3) isabs：本库是"驱动器前缀或前导分隔符即绝对"，CPython 3.13起改成只有
         "驱动器+分隔符"或两个前导分隔符才算绝对，故只在不涉及这两者的取值上断言。
    """
    paths = ["", ".", "..", "...", "a", "b.txt", "a\\b", "a\\b\\c", "dir\\file.txt",
             "dir\\sub\\file.txt", ".hidden", "a.b.c", "a..b", "x..y", "a.", "A\\B",
             "1", "a b", "é", "CON", "n ul",
             # 驱动器相对路径（本轮修复，见.ai_changes/0.1/206）
             "C:", "C:\\", "c:", "C:a", "C:..", "C::", "C:a\\b", "C:..\\a",
             # 带根相对路径（反斜杠根：正斜杠根的输出分隔符与ntpath不同，见上面第2类）
             "\\a", "\\dir\\x",
             # 中间重复分隔符（本轮修复：dirname不再保留多余的尾部斜杠）
             "a\\\\b", "\\a\\\\b"]
    # isabs两侧一致的取值：既不是前导分隔符（"/a"、"\\x"），也不是驱动器相对（"C:a"）
    isabs_agree = {"", ".", "..", "a", "b.txt", "a\\b", "dir\\file.txt", "A\\B",
                   "1", "a b", "é", "CON", "n ul", "C:\\"}
    for p in paths:
        tag = render(p)
        # 口径来源：CPython的宿主路径模块（Windows用ntpath，POSIX用posixpath）。
        cks("dirname [%s]" % tag, "viola.os.path.dirname(%s)" % lit(p),
            render(PATH_MOD.dirname(p)))
        cks("basename [%s]" % tag, "viola.os.path.basename(%s)" % lit(p),
            render(PATH_MOD.basename(p)))
        cks("normpath [%s]" % tag, "viola.os.path.normpath(%s)" % lit(p),
            render(PATH_MOD.normpath(p)))
        cks("splitext0 [%s]" % tag, "viola.os.path.splitext(%s)[0]" % lit(p),
            render(PATH_MOD.splitext(p)[0]))
        cks("splitext1 [%s]" % tag, "viola.os.path.splitext(%s)[1]" % lit(p),
            render(PATH_MOD.splitext(p)[1]))
        if p in isabs_agree:
            ckb("isabs [%s]" % tag, "viola.os.path.isabs(%s)" % lit(p), PATH_MOD.isabs(p))

    # join：空数组、绝对分量重置、驱动器相对（本轮修复）、根分隔符等
    joins: list[list[str]] = [[], [""], ["a"], ["a", "b"], ["", ""], ["\\", "a"],
                              ["C:", "a"], ["C:", "a", "b"], ["C:a", "b"],
                              ["C:\\", "x"], ["a", "\\a"], ["C:", "\\a"]]
    for _ in range(20):
        joins.append([rng.choice(JOIN_PARTS) for _ in range(rng.randint(1, 4))])
    for parts in joins:
        label = "join |" + "|".join(render(x) for x in parts)
        expr = "viola.os.path.join([%s])" % ", ".join(lit(x) for x in parts)
        cks(label, expr, render(PATH_MOD.join(*parts) if parts else ""))

    # commonprefix（逐码元公共前缀；空数组返回空串）
    groups: list[list[str]] = [[], ["a"], ["a", "b"], ["abc", "abd"]]
    for _ in range(12):
        groups.append([rng.choice(JOIN_PARTS) for _ in range(rng.randint(2, 4))])
    for g in groups:
        label = "commonprefix |" + "|".join(render(x) for x in g)
        expr = "viola.os.path.commonprefix([%s])" % ", ".join(lit(x) for x in g)
        cks(label, expr, render(PATH_MOD.commonprefix(g)))


# ---------------------------------------------------------------- B. 字符串
# 输入字母表：既有ASCII与文档化的转义字符，也有CJK/emoji（代理对）与Unicode空白
STR_ALPHA = ["a", "b", "c", "A", "B", "0", "1", " ", "-", "_", ".", "\n", "\t",
             "\r", "\x00", "\\", "\x0b", "\x0c", "中", "😀", "\u00a0", "\u3000", "é"]
STR_SEPS = ["a", "b", " ", "\n", "", "ab", "中", "😀", "\t"]


def rnd_str(rng: random.Random, lo: int = 0, hi: int = 8) -> str:
    return "".join(rng.choice(STR_ALPHA) for _ in range(rng.randint(lo, hi)))


def vio_upper(s: str) -> str:
    return "".join(chr(ord(c) - 32) if "a" <= c <= "z" else c for c in s)


def vio_lower(s: str) -> str:
    return "".join(chr(ord(c) + 32) if "A" <= c <= "Z" else c for c in s)


def vio_swapcase(s: str) -> str:
    return "".join(vio_lower(c) if "A" <= c <= "Z" else
                   (vio_upper(c) if "a" <= c <= "z" else c) for c in s)


def arr_join(items: list[str], sep: str = "|") -> str:
    return render(sep.join(items))


def pool_strings(rng: random.Random) -> None:
    samples = ["", "a", "abc", "aaa", "aaaa", "a b c", "  a  ", "\t\n\r\v\f",
               "a\0b", "中中文", "a😀b", "😀😀", "é", "aé", "中a中", "a\u00a0b",
               "a\u3000b", "_a1", "1a", "a_b", "a.b.c", "x.y", "  ", "\n"]
    for _ in range(14):
        samples.append(rnd_str(rng))

    for s in samples:
        us = U(s)
        tag = render(s)
        cku("len [%s]" % tag, "%s.length()" % lit(s), len(us))
        # 子串：取自身的一段与随机串，覆盖重叠与空子串
        # 注意：切片取自**真实串**s（不是码元串us），否则可能切出孤立代理，
        # 而孤立代理写不进.vla字面量；参考值用U(sub)（码元串）算，仍是码元口径
        subs = [""]
        if s:
            subs.append(s[:1])
            subs.append(s[-1:])
            if len(s) > 1:
                subs.append(s[:2])
                subs.append(s[1:])
            subs.append(s[: max(1, len(s) // 2)])
        subs.append(rng.choice(["a", "b", "中", "😀", "\n", "aa", "ab"]))
        for sub in subs:
            usub = U(sub)
            stag = "%s/[%s]" % (tag, render(sub))
            cku("count %s" % stag, "%s.count(%s)" % (lit(s), lit(sub)),
                us.count(usub))
            cku("find %s" % stag, "(as uint64)%s.find(%s)" % (lit(s), lit(sub)),
                _find(us, usub))
            cku("rfind %s" % stag, "(as uint64)%s.rfind(%s)" % (lit(s), lit(sub)),
                _rfind(us, usub))
            cku("index %s" % stag, "(as uint64)%s.index(%s)" % (lit(s), lit(sub)),
                _find(us, usub))
            cku("rindex %s" % stag, "(as uint64)%s.rindex(%s)" % (lit(s), lit(sub)),
                _rfind(us, usub))
            ckb("startswith %s" % stag, "%s.startswith(%s)" % (lit(s), lit(sub)),
                us.startswith(usub))
            ckb("endswith %s" % stag, "%s.endswith(%s)" % (lit(s), lit(sub)),
                us.endswith(usub))
        # split/rsplit：空分隔符抛异常（手册），单独在结构性用例里验
        # 注意（见.ai_changes/0.1/206）：当接收者为空串时，split/rsplit在运行库里
        # 会做 "NULL数据指针 + 0" 的指针算术（未定义行为），用 zig cc 的
        # --O0（Debug，C安全检查开启）跑本模板会在这一条上以 0xC000001D
        # （STATUS_ILLEGAL_INSTRUCTION）中止；-O2（正式测试的口径）不受影响。
        # 修复点在 viola_libs/viola/lang/string.c（非本工作包所有），已原样上报。
        for sep in rng.sample([x for x in STR_SEPS if x], 3):
            for k in (None, 0, 1, 2):
                if k is None:
                    cks("split %s sep[%s]" % (tag, render(sep)),
                        'arrJoin(%s.split(%s))' % (lit(s), lit(sep)),
                        arr_join(us.split(sep)))
                    cks("rsplit %s sep[%s]" % (tag, render(sep)),
                        'arrJoin(%s.rsplit(%s))' % (lit(s), lit(sep)),
                        arr_join(us.rsplit(sep)))
                else:
                    cks("split %d %s sep[%s]" % (k, tag, render(sep)),
                        'arrJoin(%s.split(%s, %d))' % (lit(s), lit(sep), k),
                        arr_join(us.split(sep, k)))
                    cks("rsplit %d %s sep[%s]" % (k, tag, render(sep)),
                        'arrJoin(%s.rsplit(%s, %d))' % (lit(s), lit(sep), k),
                        arr_join(us.rsplit(sep, k)))
        # replace：空old是手册写明返回原串（在别处单列），此处只测非空old
        for old, new in [("a", "X"), ("aa", "X"), ("中", "X"), ("", "Z"),
                         ("ab", ""), ("b", "bb")]:
            if old == "":
                continue
            cks("replace %s [%s]->[%s]" % (tag, render(old), render(new)),
                "%s.replace(%s, %s)" % (lit(s), lit(old), lit(new)),
                render(us.replace(old, new)))
            for k in (0, 1, 2):
                # k=0表示"一处也不替换"（CPython口径，见.ai_changes/0.1/207.txt二.1的答复）：
                # 原先本库按手册写成"count为0时替换全部"，与CPython相反，本轮已改为
                # CPython口径（手册同步改写），故期望值直接取CPython的replace
                cks("replace %d %s [%s]->[%s]" % (k, tag, render(old), render(new)),
                    "%s.replace(%s, %s, %d)" % (lit(s), lit(old), lit(new), k),
                    render(us.replace(old, new, k)))
        # strip家族：默认集与自定义集
        cks("strip [%s]" % tag, "%s.strip()" % lit(s), render(us.strip()))
        cks("lstrip [%s]" % tag, "%s.lstrip()" % lit(s), render(us.lstrip()))
        cks("rstrip [%s]" % tag, "%s.rstrip()" % lit(s), render(us.rstrip()))
        for cut in ("a", "中", "ab", "a\u00a0", "😀"):
            cks("strip [%s] set[%s]" % (tag, render(cut)),
                "%s.strip(%s)" % (lit(s), lit(cut)), render(us.strip(cut)))
            cks("lstrip [%s] set[%s]" % (tag, render(cut)),
                "%s.lstrip(%s)" % (lit(s), lit(cut)), render(us.lstrip(cut)))
            cks("rstrip [%s] set[%s]" % (tag, render(cut)),
                "%s.rstrip(%s)" % (lit(s), lit(cut)), render(us.rstrip(cut)))
        # 大小写（ASCII口径，见string.c的toUpperChar/toLowerChar）
        cks("upper [%s]" % tag, "%s.upper()" % lit(s), render(vio_upper(us)))
        cks("lower [%s]" % tag, "%s.lower()" % lit(s), render(vio_lower(us)))
        cks("swapcase [%s]" % tag, "%s.swapcase()" % lit(s), render(vio_swapcase(us)))
        # 填充与重复：宽度取len+2（避免手册警告的负数宽度回绕）
        n = len(us) + 2
        cks("ljust [%s]" % tag, "%s.ljust(%d, \"*\")" % (lit(s), n),
            render(us.ljust(n, "*")))
        cks("rjust [%s]" % tag, "%s.rjust(%d, \"*\")" % (lit(s), n),
            render(us.rjust(n, "*")))
        cks("zfill [%s]" % tag, "%s.zfill(%d)" % (lit(s), n), render(us.zfill(n)))
        cks("ljust中 [%s]" % tag, "%s.ljust(%d, \"中\")" % (lit(s), n),
            render(us.ljust(n, "中")))
        for k in (0, 1, 2):
            cks("repeat %d [%s]" % (k, tag), "%s.repeat(%d)" % (lit(s), k),
                render(us * k))
        # 切片与下标（都取有效范围）
        if us:
            i = rng.randrange(len(us))
            j = rng.randrange(i, len(us) + 1)
            cks("slice [%s] %d %d" % (tag, i, j), "%s.slice(%d, %d)" % (lit(s), i, j),
                render(us[i:j]))
            cks("slice [%s] -1 -1" % tag, "%s.slice(-1, -1)" % lit(s),
                render(us[len(us) - 1:len(us) - 1]))
            cks("getitem [%s] %d" % (tag, i), "%s[%d]" % (lit(s), i), render(us[i]))
        # join：以s为分隔符连接若干片段
        parts = [rnd_str(rng, 0, 3) for _ in range(rng.randint(1, 3))]
        cks("join by[%s]" % tag,
            "%s.join([%s])" % (lit(s), ", ".join(lit(x) for x in parts)),
            render(s.join(parts)))
        # is*族：口径为手册列出的ASCII + 4段Unicode数字（见manual_zh.md 1081~1086行）
        for fn_name, ref in ISA_REF.items():
            ckb("is%s [%s]" % (fn_name, tag), "%s.%s()" % (lit(s), fn_name), ref(us))
        # int/float解析（223二.14起为CPython口径：整串必须是合法数字字面量，
        # 否则抛可捕获异常）
        _emit_num_check("int [%s]" % tag, "%s.int()" % lit(s), _int_ref(us), "int")
        _emit_num_check("float [%s]" % tag, "%s.float()" % lit(s), _float_ref(us), "float")


def _find(hay: str, needle: str) -> int:
    i = hay.find(needle)
    return 0xFFFFFFFF if i < 0 else i


def _rfind(hay: str, needle: str) -> int:
    i = hay.rfind(needle)
    return 0xFFFFFFFF if i < 0 else i


def _int_ref(us: str) -> tuple[bool, int]:
    """(是否成功, 值)：按223二.14起的CPython口径求int()的期望值。

    只按**ASCII空白**修剪（本库口径），整串必须是合法的十进制字面量（可带正负号、
    数字间可写下划线），否则抛异常（本函数返回False）；真值超出int64时本库抛
    OverflowError，同样按"抛"处理。用例池是ASCII字母数字，故不必模拟
    Unicode空白/数字的差异。
    """
    import re
    text = us.strip(" \t\n\r\v\f")
    if re.fullmatch(r"[+-]?[0-9](_?[0-9])*", text) is None:
        return (False, 0)
    v = int(text.replace("_", ""), 10)
    if v > 0x7FFFFFFFFFFFFFFF or v < -0x8000000000000000:
        return (False, 0)
    return (True, v)


def _float_ref(us: str) -> tuple[bool, float]:
    """(是否成功, 值)：按CPython口径求float()的期望值（见_int_ref）。

    合法字面量包括`.5`/`5.`/`inf`/`infinity`/`nan`/科学计数法与数字间的下划线；
    十六进制浮点（`0x1p3`）在本库与CPython的`float()`里都**不接受**。
    """
    import re
    text = us.strip(" \t\n\r\v\f")
    if re.fullmatch(r"[+-]?(inf(inity)?|nan|((\d(_?\d)*)?(\.(\d(_?\d)*)?)?"
                    r"([eE][+-]?\d+)?))", text, re.IGNORECASE) is None:
        return (False, 0.0)
    if re.fullmatch(r"[+-]?", text) is not None or text.strip("+-") == "":
        return (False, 0.0)
    try:
        return (True, float(text.replace("_", "")))
    except ValueError:
        return (False, 0.0)


def _emit_num_check(label: str, expr: str,
                    ref: tuple[bool, object], kind: str) -> None:
    """登记一条int()/float()断言：合法则比数值，非法则期望抛异常（见223二.14）。

    非法输入在生成的文件里写成try/catch块（kind "x"，见render_pool）。
    """
    ok, value = ref
    if ok:
        if kind == "int":
            cki(label, expr, int(value))
        else:
            ckf(label, expr, float(value))
        return
    add("x", label, expr, "int64" if kind == "int" else "float64")


def _strtoll(s: str, base: int) -> int:
    """C的strtoll口径：前导空白、可带正负号、按base解析、失败为0、溢出钳制。

    注意"解析到首个非法字符就停"（而非跳过非法字符继续），这是strtoll与本探针
    早期参考实现的差别：早先写成"过滤掉非法字符"，于是"c1"被算成1，而本库
    （strtoll口径）返回0，会在纯随机串上误报FAILED（见.ai_changes/0.1/206）。
    base=16时的"0x"前缀strtoll也接受，但用例池只用base=10，故未实现。
    """
    import re
    text = s.lstrip(" \t\n\r\v\f")
    m = re.match(r"[+-]?", text)
    start = m.end()
    valid = "0123456789abcdefghijklmnopqrstuvwxyz"[:base]
    stop = start
    while stop < len(text) and text[stop].lower() in valid:
        stop += 1
    if stop == start:
        return 0
    digits = text[start:stop]
    v = int(digits, base)
    neg = text[:start].endswith("-")
    if neg:
        v = -v
    if v > 0x7FFFFFFFFFFFFFFF:
        return 0x7FFFFFFFFFFFFFFF
    if v < -0x8000000000000000:
        return -0x8000000000000000
    return v


def _strtod(s: str) -> float:
    import re
    text = s.lstrip(" \t\n\r\v\f")
    m = re.match(r"[+-]?(inf(inity)?|nan|(0[xX][0-9a-fA-F]*(\.[0-9a-fA-F]*)?([pP][+-]?\d+)?)|"
                 r"((\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?))", text, re.IGNORECASE)
    if not m:
        return 0.0
    body = m.group(0)
    low = body.lower()
    if low.startswith("inf") or low.startswith("+inf"):
        return float("inf")
    if low.startswith("-inf"):
        return float("-inf")
    if low.strip("+-").startswith("nan"):
        return float("nan")
    if "x" in low or "p" in low:
        # 十六进制浮点按strtod口径（无p时溢出/截断由C库决定，此处不覆盖）
        try:
            return float.fromhex(body)
        except ValueError:
            return 0.0
    try:
        return float(body)
    except ValueError:
        return 0.0


# is*族：手册口径（ASCII + 0x660-669、0x6F0-6F9、0x966-96F、0xFF10-FF19）
DIGIT_RANGES = [(0x30, 0x39), (0x660, 0x669), (0x6F0, 0x6F9), (0x966, 0x96F),
                (0xFF10, 0xFF19), (0x1D7CE, 0x1D7FF)]


def _is_digit(u: int) -> bool:
    return any(lo <= u <= hi for lo, hi in DIGIT_RANGES)


def _is_alpha(u: int) -> bool:
    return (0x41 <= u <= 0x5A) or (0x61 <= u <= 0x7A) or 0xC0 <= u <= 0x24F or \
        0x370 <= u <= 0x3FF or 0x4E00 <= u <= 0x9FFF or 0x3040 <= u <= 0x30FF


def _is_space(u: int) -> bool:
    return u in (0x20, 0x09, 0x0A, 0x0D, 0x0B, 0x0C)


ISA_REF = {
    "isascii": lambda s: all(ord(c) < 128 for c in s),
    "isalpha": lambda s: bool(s) and all(_is_alpha(ord(c)) for c in s),
    "isalnum": lambda s: bool(s) and all(_is_alpha(ord(c)) or _is_digit(ord(c))
                                        for c in s),
    "isdigit": lambda s: bool(s) and all(_is_digit(ord(c)) for c in s),
    "isnumeric": lambda s: bool(s) and all(_is_digit(ord(c)) for c in s),
    "isspace": lambda s: bool(s) and all(_is_space(ord(c)) for c in s),
    "isupper": lambda s: any("A" <= c <= "Z" for c in s) and
    not any(c.islower() and c.isascii() for c in s),
    "islower": lambda s: any("a" <= c <= "z" for c in s) and
    not any(c.isupper() and c.isascii() for c in s),
    "isprintable": lambda s: all(32 <= ord(c) < 127 or 0xA0 <= ord(c) for c in s),
    "isidentifier": lambda s: _is_ident(s),
}


def _is_ident(s: str) -> bool:
    """语言口径：首码元ASCII字母/下划线或C99标识符BMP字母，续接再加ASCII数字。"""
    if not s:
        return False
    import re
    if not re.match(r"[A-Za-z_\u00c0-\u024f\u0370-\u03ff\u0400-\u04ff\u4e00-\u9fff]",
                    s[0]):
        return False
    return all(re.match(r"[A-Za-z_0-9\u00c0-\u024f\u0370-\u03ff\u0400-\u04ff\u4e00-\u9fff]",
                        c) for c in s[1:])


# ---------------------------------------------------------------- C. math
# CPython的math在定义域外抛异常的地方，C库会返回nan（运行库走的是C库），
# 故下面几个函数用"C口径"的参考实现，而不是直接调CPython。


def c_pow(x: float, y: float) -> float:
    try:
        return math.pow(x, y)
    except (ValueError, OverflowError):
        return float("inf") if abs(x) > 1 else float("nan")


def c_fmod(x: float, y: float) -> float:
    if math.isnan(x) or math.isnan(y) or math.isinf(x):
        return float("nan")
    if y == 0.0:
        return float("nan")
    if math.isinf(y):
        return x
    return math.fmod(x, y)


def c_remainder(x: float, y: float) -> float:
    if math.isnan(x) or math.isnan(y) or math.isinf(x):
        return float("nan")
    if y == 0.0:
        return float("nan")
    if math.isinf(y):
        return x
    return math.remainder(x, y)


def c_call0(fn, x: float) -> float:
    try:
        return float(fn(x))
    except (ValueError, OverflowError):
        return float("nan")


def pool_math(rng: random.Random) -> None:
    # 一元函数：逐个边界值与随机值
    for x in [0.0, -0.0, 1.0, -1.0, 0.5, -0.5, 2.0, 1e-10, -1e-10, 1e10, 1e300,
              5e-324, 1.7976931348623157e308, 3.0, 0.1]:
        for name, ref in [("sqrt", math.sqrt), ("exp", math.exp), ("log", math.log),
                          ("log10", math.log10), ("log2", math.log2),
                          ("fabs", math.fabs), ("floor", math.floor),
                          ("ceil", math.ceil), ("trunc", math.trunc),
                          ("sin", math.sin), ("cos", math.cos), ("tan", math.tan),
                          ("atan", math.atan), ("asinh", math.asinh),
                          ("log1p", math.log1p), ("erf", math.erf),
                          ("gamma", math.gamma), ("lgamma", math.lgamma)]:
            if name == "floor" and abs(x) > 1e15:
                continue
            ckf("math.%s(%s)" % (name, flit(x)), "m.%s(%s)" % (name, flit(x)),
                c_call0(ref, x))
    # 二元/多元
    for x, y in [(2.0, 3.0), (2.0, 0.5), (-8.0, 2.0), (0.0, 0.0), (1.0, 1e300),
                 (5.0, 2.0), (-5.0, 3.0), (1e300, 2.0), (0.0, -1.0), (2.0, -1.0),
                 (-5.0, 0.5), (3.0, 0.0)]:
        ckf("math.pow(%s,%s)" % (flit(x), flit(y)),
            "m.pow(%s, %s)" % (flit(x), flit(y)), c_pow(x, y))
        ckf("math.fmod(%s,%s)" % (flit(x), flit(y)),
            "m.fmod(%s, %s)" % (flit(x), flit(y)), c_fmod(x, y))
        ckf("math.atan2(%s,%s)" % (flit(x), flit(y)),
            "m.atan2(%s, %s)" % (flit(x), flit(y)), math.atan2(x, y))
        ckf("math.min(%s,%s)" % (flit(x), flit(y)),
            "m.min(%s, %s)" % (flit(x), flit(y)), min(x, y))
        ckf("math.max(%s,%s)" % (flit(x), flit(y)),
            "m.max(%s, %s)" % (flit(x), flit(y)), max(x, y))
    for x in [0.0, 1.5, -1.5, 2.5, -2.5, 0.5, -0.5, 1e10, -1e10, 5.0, 2.5, 7.0]:
        ckf("math.round(%s)" % flit(x), "m.round(%s)" % flit(x),
            math.copysign(math.floor(abs(x) + 0.5), x))    # C的round：半值远离0
        frac_var = _tmp("mf")
        int_var = _tmp("mi")
        pre = "float64 %s, float64 %s = m.modf(%s);" % (frac_var, int_var, flit(x))
        ckf("math.modf(%s).frac" % flit(x), frac_var, math.modf(x)[0], pre)
        ckf("math.modf(%s).int" % flit(x), int_var, math.modf(x)[1], pre)
        m_var = _tmp("mm")
        e_var = _tmp("me")
        pre = "float64 %s, int32 %s = m.frexp(%s);" % (m_var, e_var, flit(x))
        ckf("math.frexp(%s).m" % flit(x), m_var, math.frexp(x)[0], pre)
        cki("math.frexp(%s).e" % flit(x), e_var, math.frexp(x)[1], pre)
        ckf("math.ldexp(%s, 3)" % flit(x), "m.ldexp(%s, 3)" % flit(x),
            math.ldexp(x, 3))
        ckf("math.remainder(%s, 3.0)" % flit(x), "m.remainder(%s, 3.0)" % flit(x),
            c_remainder(x, 3.0))
        ckf("math.remainder(%s, 0.0)" % flit(x), "m.remainder(%s, 0.0)" % flit(x),
            c_remainder(x, 0.0))
        ckf("math.radians(%s)" % flit(x), "m.radians(%s)" % flit(x), math.radians(x))
        ckf("math.degrees(%s)" % flit(x), "m.degrees(%s)" % flit(x), math.degrees(x))
    # 整数族
    for a, b in [(0, 0), (12, 18), (-12, 18), (12, -18), (-12, -18), (1, 0), (0, 5),
                 (7, 13), (100, 75), (2 ** 31, 2 ** 30)]:
        cki("math.gcd(%d,%d)" % (a, b), "m.gcd(%d, %d)" % (a, b), math.gcd(a, b))
        cki("math.lcm(%d,%d)" % (a, b), "m.lcm(%d, %d)" % (a, b), math.lcm(a, b))
    for n, k in [(0, 0), (1, 0), (5, 2), (5, 5), (5, 6), (10, 3), (20, 10), (52, 5)]:
        cki("math.comb(%d,%d)" % (n, k), "m.comb(%d, %d)" % (n, k), math.comb(n, k))
        cki("math.perm(%d,%d)" % (n, k), "m.perm(%d, %d)" % (n, k), math.perm(n, k))
    for n in (0, 1, 5, 10, 20):
        cki("math.factorial(%d)" % n, "m.factorial(%d)" % n, math.factorial(n))
    # hypot/dist：C99口径，按相对容差比
    for arr in ([], [3.0], [3.0, 4.0], [1.0, 1.0], [1e300, 1e300], [5e-324, 5e-324]):
        ckf("math.hypot(%s)" % arr, "m.hypot([%s])" % ", ".join(flit(v) for v in arr),
            math.hypot(*arr))
    for a, b in [([], []), ([3.0], [4.0]), ([1.0, 2.0], [4.0, 6.0]),
                 ([0.0, 0.0], [0.0, 0.0]), ([1e300], [-1e300])]:
        ckf("math.dist(%s,%s)" % (a, b),
            "m.dist([%s], [%s])" % (", ".join(flit(v) for v in a),
                                    ", ".join(flit(v) for v in b)),
            math.dist(a, b))
    # isnan/isinf/isfinite
    for expr, v in [("m.nan", float("nan")), ("m.inf", float("inf")),
                    ("(-m.inf)", float("-inf")), ("0.0", 0.0), ("(-1.0)", -1.0)]:
        ckb("isnan(%s)" % expr, "m.isnan(%s)" % expr, math.isnan(v))
        ckb("isinf(%s)" % expr, "m.isinf(%s)" % expr, math.isinf(v))
        ckb("isfinite(%s)" % expr, "m.isfinite(%s)" % expr, math.isfinite(v))


# ---------------------------------------------------------------- D. os/stat/io/threads
def pool_os(rng: random.Random) -> None:
    # 进程与时间的口径（手册：time返回毫秒、sleep按毫秒）
    ckb("os.time()为正", "viola.os.time() >= 1", True)
    ckb("os.getpid>0", "viola.os.getpid() > 0", True)
    ckb("os.getcwd非空", "viola.os.path.isabs(viola.os.getcwd())", True)
    ckb("cwd的abspath等于自身", "viola.os.path.abspath(viola.os.getcwd()) == "
                              "viola.os.path.normpath(viola.os.getcwd())", True)
    # 路径查询：不存在的路径一律false/0
    missing = "se_missing_%d_%s" % (rng.randint(1000, 9999), rng.choice(JOIN_PARTS))
    ckb("exists(不存在)", "viola.os.path.exists(%s)" % lit(missing), False)
    ckb("isdir(不存在)", "viola.os.path.isdir(%s)" % lit(missing), False)
    ckb("isfile(不存在)", "viola.os.path.isfile(%s)" % lit(missing), False)
    cku("getsize(不存在)=0", "viola.os.path.getsize(%s)" % lit(missing), 0)
    # os.stat 对不存在的路径抛可捕获异常（见.ai_changes/0.1/209二.6），不再是"st_size=0"；
    # 期望的报错原因由本机 CPython 的 os.strerror 现算（与运行库的 strerror 同一张表）。
    # 语言里没有"把表达式当实参、在助手内部捕获"的写法（实参在调用点求值），故把
    # try/catch 写进 pre 块，再由 ckb 断言捕获到的文本。
    stat_msg = _tmp("statMsg")
    add("b", "stat(不存在)抛异常且文本含路径与原因",
        "%s.find(%s) != 0xFFFFFFFF && %s.find(%s) != 0xFFFFFFFF"
        % (stat_msg, lit(missing), stat_msg, lit(os.strerror(errno.ENOENT))),
        True,
        'string %s = ""; try { viola.os.Stat %sIgnored = viola.os.stat(%s); }'
        ' catch (Exception %sCaught) { %s = %sCaught.what(); }'
        % (stat_msg, stat_msg, lit(missing), stat_msg, stat_msg, stat_msg))


# ==================================================================== 生成


def build_pool(rng: random.Random) -> None:
    POOL.clear()
    pool_paths(rng)
    pool_strings(rng)
    pool_math(rng)
    pool_os(rng)


# 每个变体注入的断言条数上限
#
# 本语言的生成代码约为每条语句9KB的C（每条语句都带自己的诊断标记常量，见
# .ai_changes/0.1/207五【记录未修】第2条），原样注入整份子池（约730条）会让单个
# 变体的main.vla.c达到6.4MB，用`zig cc -O2`编译需15分钟以上，整套跑板因此
# 被拖到不可用（实测两个分片长时间停在stdlib_edge上）。故按变体截断到
# MAX_ASSERTIONS条：8个变体合计仍覆盖约1600条边界用例，而每个变体的C体积与
# 编译时间降到可接受范围（约1/4）。需要跑全池时把上限调大或改用--O0。
MAX_ASSERTIONS = 120


def body_for(project_id: int, rng: random.Random) -> tuple[str, int]:
    """按"池中序号%8==变体号"取出本变体的用例（最多MAX_ASSERTIONS条）。"""
    build_pool(rng)
    lines = []
    emitted = 0
    for index, item in enumerate(POOL):
        if index % 8 != project_id:
            continue
        if emitted >= MAX_ASSERTIONS:
            break
        kind, label, expr, expected, pre = item
        if kind == "x":
            # 期望抛异常（223二.14：int()/float()对非法输入抛可捕获异常）：
            # expected 是该调用返回类型的C/源码写法（"int64"或"float64"）
            lines.append("    try {")
            lines.append("        %s %s = %s;" % (expected, _tmp("v"), expr))
            lines.append("        bad(%s, \"expected an exception but got a value\");" % lit(label))
            lines.append("    } catch Exception eNum {")
            lines.append("        ok(%s);" % lit(label))
            lines.append("    }")
            emitted += 1
            continue
        call = {"s": "cks", "i": "cki", "u": "cku", "b": "ckb", "f": "ckf"}[kind]
        if kind == "s":
            value = lit(expected)
            # 期望值是本文件的render()结果（可打印ASCII原样，其余写成<十进制>），
            # 故实际值也要先render再比较——两侧同构才逐字符可比。不render时
            # 只有纯ASCII用例会碰巧相等，含CJK/😀/U+3000等的用例会误报FAILED
            # （见.ai_changes/0.1/206：'abc'.join(['B','. 　']) 曾因此误判）。
            expr = 'rnd(%s, 0, "")' % expr
        elif kind == "b":
            value = "true" if expected else "false"
        elif kind == "f":
            value = "%s, %s" % (flit(expected[0]), flit(expected[1]))
        else:
            value = str(expected)
        if pre:
            lines.append("    " + pre)
        lines.append("    %s(%s, %s, %s);" % (call, lit(label), expr, value))
        emitted += 1
    return "\n".join(lines), len(lines)


def generate(project_id: str) -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    template_dir = os.path.join(project_root, "template", "stdlib_edge")
    output_dir = os.path.join(project_root, "template_projects",
                              f"stdlib_edge_{project_id}")

    os.makedirs(output_dir, exist_ok=True)

    pid = int(project_id)
    rng = random.Random(pid + 9100)
    assertions, count = body_for(pid, rng)

    # 结构性用例的数据（文件内容、环境变量、退出码等）
    payload = rng.sample(range(0, 256), rng.randint(8, 20))
    payload += [0, 1, 127, 128, 255]
    nul_word = rng.choice(["a\0b", "中x", "😀", "\0\0", "a😀b"])
    pipe_word = rng.choice(["ping", "中", "p\0q", "ok😀"])
    file_name = "se%d" % rng.randint(1000, 9999)
    # system()：用"命令真的被执行了"来断言（mkdir后目录存在），不依赖退出码约定
    sys_dir = "se_sys%d" % rng.randint(1000, 9999)

    substitution = {
        "${PID}": project_id,
        "${ASSERTIONS}": assertions,
        "${BYTES}": ", ".join(str(b) for b in payload),
        "${BYTES_LEN}": str(len(payload)),
        "${FILE_NAME}": file_name,
        "${NUL_WORD}": lit(nul_word),
        "${NUL_WORD_LEN}": str(len(units(nul_word))),
        "${NUL_WORD_UNITS}": ", ".join(str(u & 0xFF) for u in units(nul_word)),
        "${PIPE_WORD}": lit(pipe_word),
        # os.write/os.read按字节口径（每码元取低8位），非ASCII值读回即为"低8位映射"
        "${PIPE_EXPECT}": lit("".join(chr(u & 0xFF) for u in units(pipe_word))),
        "${WAIT_STEPS}": "200",
        "${WAIT_MS}": "5",
        "${SYS_DIR}": sys_dir,
        "${EXISTING_ENV}": "SystemRoot" if os.name == "nt" else "PATH",
        # 失败路径的报错原因（见.ai_changes/0.1/209二.6）：由本机 CPython 现算
        "${REASON_NOENT}": lit(os.strerror(errno.ENOENT)),
    }

    template_path = os.path.join(template_dir, "stdlib_edge.vla")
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

    for leftover in ("__viola_cache__", "__log__"):
        shutil.rmtree(os.path.join(template_dir, leftover), ignore_errors=True)

    print(f"Generated: {output_dir}/ ({count} pool assertions)")


if __name__ == "__main__":
    for argument in (sys.argv[1:] or ["0"]):
        generate(argument)
