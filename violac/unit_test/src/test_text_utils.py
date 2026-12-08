# -*- coding: utf-8 -*-
"""text_utils.iter_cpart_static_function_names的手写扫描等价性回归。

该函数等价于原先的re.finditer(
r"\\bstatic\\b[^;{}]*?\\b([A-Za-z_$][A-Za-z0-9_$]*)\\s*\\(", text)（见
.ai_changes/0.1/247五·D9与0.1漏洞修复的"移除re模块调用"项；实现与替换见
text_utils.py的docstring）。本测试的期望值按原正则语义手写；改前曾以
穷举短串与随机fuzz对照过两者输出完全一致。
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(
    os.path.dirname(__file__), "..", "..", "..", "violac", "src")))

from utils.text_utils import iter_cpart_static_function_names  # noqa: E402


class TestIterCpartStaticFunctionNames(unittest.TestCase):
    def _collect(self, text: str) -> list[str]:
        return list(iter_cpart_static_function_names(text))

    def test_typical_cpart_definitions(self):
        """常见的static C函数定义形态（含真实模板文本）。"""
        self.assertEqual(self._collect("static int foo("), ["foo"])
        self.assertEqual(
            self._collect("static void eq_reset(void) { eq_news = 0; }"),
            ["eq_reset"])
        self.assertEqual(
            self._collect(
                "static void r268IsWindows(viola$lang$bool *result) {"),
            ["r268IsWindows"])
        # cpart模板里的转义花括号：名字在左括号前已取到，'\{'不影响
        self.assertEqual(
            self._collect("    static int cp_scope_helper(int x) \\{\n"
                           "        return x + 3;\n    \\}\n"
                           "    static int cp_scope_base = 5;"),
            ["cp_scope_helper"])
        self.assertEqual(self._collect("static \t int\n foo (x)"), ["foo"])

    def test_word_boundary_semantics(self):
        """re的\\b以ASCII字母数字下划线为单词字符，'$'不是。"""
        # '$'不是单词字符："static$"的词尾\\b成立，函数名可以从'$'开始
        self.assertEqual(self._collect("static$foo("), ["$foo"])
        # '$'后的"static"仍是独立单词
        self.assertEqual(self._collect("x$static foo("), ["foo"])
        # 标识符中段的'$'归入函数名
        self.assertEqual(self._collect("static int x$y("), ["x$y"])
        # 失败的标识符按整词推进："x$y"后不是左括号，取后面的"foo"
        self.assertEqual(self._collect("static int x$y foo("), ["foo"])
        # 非独立词的"static"
        self.assertEqual(self._collect("staticstatic int foo("), [])
        self.assertEqual(self._collect("int static_(void)"), [])
        self.assertEqual(self._collect("staticfoo static bar("), ["bar"])

    def test_lazy_scan_stops_at_braces_and_semicolons(self):
        """[^;{}]*?不跨过';''{''}'：声明头之外的匹配起点无效。"""
        self.assertEqual(self._collect("static x; static int bar("), ["bar"])
        self.assertEqual(self._collect("static struct S { int x; } make("), [])
        self.assertEqual(self._collect("static int a[3];"), [])
        self.assertEqual(self._collect("static int"), [])

    def test_non_overlapping_matches(self):
        """一次匹配消费到左括号，下一次查找从左括号之后继续。"""
        self.assertEqual(
            self._collect("static int f(); static int g("), ["f", "g"])
        self.assertEqual(
            self._collect("static int foo(static int bar("), ["foo", "bar"])
        # 第二个"static"紧随其后时被当作函数名（与原正则一致）
        self.assertEqual(self._collect("static static("), ["static"])

    def test_no_match_shapes(self):
        """数字不是标识符起点；文本末尾/空文本/裸左括号均无匹配。"""
        self.assertEqual(self._collect("static int 0x1f(void)"), [])
        self.assertEqual(self._collect("static int\n$f("), ["f"])
        self.assertEqual(self._collect("static$_0 fn("), ["fn"])
        self.assertEqual(self._collect("static"), [])
        self.assertEqual(self._collect("static("), [])
        self.assertEqual(self._collect(""), [])
        self.assertEqual(self._collect("thestaticword static int f("), ["f"])
        # 函数体内的"static"变量声明也会被尝试，但到';'未见函数名而放弃
        self.assertEqual(
            self._collect("static void f(void) { static int counter = 0; }"),
            ["f"])


if __name__ == "__main__":
    unittest.main()
