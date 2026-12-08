# -*- coding: utf-8 -*-
"""平台口径核对工具（build_tools/lib_tools/check_platform_conformance.py）的单元测试。

背景（见.ai_changes/0.1/216二.8与215.txt五.3）：215轮的平台口径审计发现本库Windows平台
清单里"CPython在该平台上没有该接口"的**三条**判断是错的（lchmod/readlink/fchmod），
根因是这些判断当初按印象写、没有实测。该工具把"按印象写"这条路径自动化：在本机枚举
CPython的真实属性表（os与os.path里不以"_"开头的名字），与本库os.vla/os.path.vla声明的
名字**双向**对照，差异里"已写明的刻意偏离"（脚本内的DOCUMENTED表）只打印，其余打印FAIL
并以非0码退出。

本用例把该工具挂进单元测试（run_test.py按src/test_*.py自动发现），分两类：
  ① 正向：当前声明树在本机必须无"未写明的差异"（退出码0）；
  ② 反向：把"故意引入的可疑样本"写进临时目录里的声明副本（不动仓库文件），断言工具
     能报出该差异——两个方向各验一次（删掉一个CPython有、本库也有的名字；
     加一个本库有、CPython没有的名字）。

解释器不是3.14.x时工具按215.txt二.8的答复"只报告、不判定"，此时只断言输出文本里有
FAIL行、不断言退出码（WSL的python3是3.14.4，仍属3.14.x，故正常路径两侧都会跑）。
"""

import contextlib
import importlib.util
import io
import os
import shutil
import sys
import tempfile
import unittest

_HERE: str = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT: str = os.path.abspath(os.path.join(_HERE, "..", "..", ".."))
_TOOL_PATH: str = os.path.join(_REPO_ROOT, "build_tools", "lib_tools",
                               "check_platform_conformance.py")


def _load_tool():
    """按路径加载工具模块（每条用例重新加载：模块级的DECL_FILES会被临时改写）。"""
    spec = importlib.util.spec_from_file_location("check_platform_conformance", _TOOL_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PlatformConformanceTest(unittest.TestCase):
    """工具自身的正向/反向用例。"""

    def setUp(self) -> None:
        self.assertTrue(os.path.isfile(_TOOL_PATH), _TOOL_PATH)
        self.tool = _load_tool()
        self._saved_files: dict[str, str] = dict(self.tool.DECL_FILES)

    def tearDown(self) -> None:
        self.tool.DECL_FILES = self._saved_files

    def _run(self) -> "tuple[int, str]":
        """跑一遍工具，返回(退出码, 输出)。"""
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = self.tool.main([])
        return code, buffer.getvalue()

    def _with_mutated_copy(self, module: str, old: str, new: str) -> "tuple[int, str]":
        """把声明文件复制到临时目录、改一处、让工具只读副本，然后跑一遍工具。

        仓库里的声明文件**不**被改动（工具的DECL_FILES在tearDown里恢复）。
        """
        tmp = tempfile.mkdtemp(prefix="platconf_")
        try:
            mapping: dict[str, str] = {}
            for name, path in self._saved_files.items():
                target = os.path.join(tmp, os.path.basename(path))
                shutil.copyfile(path, target)
                mapping[name] = target
            with open(mapping[module], encoding="utf-8") as f:
                text = f.read()
            self.assertIn(old, text, f"用例前提：{module}里应有 {old!r}")
            with open(mapping[module], "w", encoding="utf-8") as f:
                f.write(text.replace(old, new, 1))
            self.tool.DECL_FILES = mapping
            return self._run()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    @unittest.skipUnless(sys.version_info[:2] == (3, 14),
                         "对照基准是CPython 3.14.x（见215.txt二.8的答复）")
    def test_current_tree_has_no_undocumented_diff(self) -> None:
        """正向：当前声明树在本机必须没有"未写明的差异"。"""
        code, text = self._run()
        self.assertEqual(code, 0, "工具报了未写明的差异：\n" + text)
        self.assertIn("PASS", text)

    def test_detects_name_that_cpython_has_and_library_lacks(self) -> None:
        """反向①：CPython有、本库没有（删掉isjunction的声明必须被报出）。"""
        code, text = self._with_mutated_copy(
            "os.path", "fn isjunction(string path) -> (bool result);",
            "fn isjunction_renamed_for_test(string path) -> (bool result);")
        self.assertIn("os.path.isjunction  [CPython有/本库没有]", text)
        self.assertIn("FAIL", text)
        if sys.version_info[:2] == self.tool.REFERENCE_VERSION:
            self.assertEqual(code, 1, text)

    def test_detects_name_that_library_has_and_cpython_lacks(self) -> None:
        """反向②：本库有、CPython没有（凭空加一个名字必须被报出）。"""
        code, text = self._with_mutated_copy(
            "os.path", "fn isjunction(string path) -> (bool result);",
            "fn isjunction(string path) -> (bool result);\n"
            "fn isjunction_for_test(string path) -> (bool result);")
        self.assertIn("os.path.isjunction_for_test  [本库有/CPython没有]", text)
        self.assertIn("FAIL", text)
        if sys.version_info[:2] == self.tool.REFERENCE_VERSION:
            self.assertEqual(code, 1, text)

    def test_tool_does_not_touch_the_declaration_files(self) -> None:
        """工具是只读的：跑一遍之后两个声明文件的mtime与内容不变。"""
        before: dict[str, "tuple[float, bytes]"] = {}
        for path in self._saved_files.values():
            with open(path, "rb") as f:
                before[path] = (os.path.getmtime(path), f.read())
        self._run()
        for path, (mtime, data) in before.items():
            with open(path, "rb") as f:
                self.assertEqual(f.read(), data, path)
            self.assertEqual(os.path.getmtime(path), mtime, path)


if __name__ == "__main__":
    unittest.main()
