# -*- coding: utf-8 -*-
"""运行库声明检查脚本的ClassTypeInfo布局检查（.ai_changes/0.1/254二.5的答复）。

背景：ClassTypeInfo的字段是顺序约定——runtime.h定义字段表，exception.c的12处
位置初始化与编译器definition.py给每个类生成的初始化模板都按位置书写。给结构体
末尾加字段时漏改任何一处，C编译器只会警告或补零，运行期才表现为虚表错位。检查
脚本新增的"检查内容5"逐个比对初始化项数与字段数；本用例覆盖：

  ① 正向：仓库当前状态必须一致（0处不一致，至少检查到exception.c的12处与
     definition.py的1处模板）；
  ② 反向：初始化项数不等时，切分函数必须给出实际项数（检查器据此报错）——
     用合成的7项初始化器验证，并确认括号/字符串/嵌套初始化器里的逗号不参与
     切分；
  ③ 编译器模板必须能被定位，且项数与runtime.h的字段数一致（重构生成代码时
     若改了模板形状，本用例会提醒同步检查脚本）。
"""

import importlib.util
import os
import unittest

_HERE: str = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT: str = os.path.abspath(os.path.join(_HERE, "..", "..", ".."))
_TOOL_PATH: str = os.path.join(_REPO_ROOT, "build_tools", "lib_tools",
                               "check_runtime_decls.py")
_CLASS_TYPE_INFO: str = "viola$dynamic$ClassTypeInfo"


def _load_tool():
    """按路径加载检查脚本（模块级常量是相对仓库根目录的路径）。"""
    spec = importlib.util.spec_from_file_location("check_runtime_decls_under_test", _TOOL_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ClassTypeInfoLayoutTest(unittest.TestCase):
    """检查脚本的ClassTypeInfo布局检查。"""

    def setUp(self) -> None:
        self.assertTrue(os.path.isfile(_TOOL_PATH), _TOOL_PATH)
        self.tool = _load_tool()
        self._saved_cwd: str = os.getcwd()
        # 检查脚本的常量（RUNTIME_DIR等）是相对仓库根目录的
        os.chdir(_REPO_ROOT)

    def tearDown(self) -> None:
        os.chdir(self._saved_cwd)

    def test_repository_layout_is_consistent(self) -> None:
        """仓库当前的字段表、运行库初始化器与编译器模板三者一致。"""
        problems, notes, checked, field_count = self.tool.check_class_type_info_layout()
        self.assertEqual(problems, [])
        self.assertEqual(field_count, len(
            self.tool.parse_runtime_structs(self.tool.RUNTIME_HEADER)[_CLASS_TYPE_INFO]))
        # exception.c的12处 + definition.py的1处模板
        self.assertGreaterEqual(checked, 13)
        self.assertTrue(any(name == "$clone" for name, _ in
                            self.tool.parse_runtime_structs(self.tool.RUNTIME_HEADER)[_CLASS_TYPE_INFO]),
                        "runtime.h的ClassTypeInfo应保留末尾的$clone字段")

    def test_compiler_template_item_count(self) -> None:
        """definition.py的每类位置初始化模板能被定位且项数与字段数一致。"""
        fields = self.tool.parse_runtime_structs(self.tool.RUNTIME_HEADER)[_CLASS_TYPE_INFO]
        items, note = self.tool.compiler_vtable_initializer_items()
        self.assertIsNotNone(items, note)
        self.assertEqual(len(items), len(fields))

    def test_mismatched_initializer_is_detected(self) -> None:
        """合成7项初始化器：切分结果必须是7项（检查器据此报字段数不一致）。"""
        text = (f"{_CLASS_TYPE_INFO} synthetic = "
                "{ NULL, NULL, 0, NULL, NULL, NULL, 0 };")
        initializers = self.tool.class_type_info_initializers(text)
        self.assertEqual(len(initializers), 1)
        self.assertEqual(len(initializers[0][2]), 7)

    def test_nested_commas_do_not_split_items(self) -> None:
        """括号、字符串、函数指针转换与嵌套初始化器里的逗号不参与切分。"""
        text = (f"{_CLASS_TYPE_INFO} synthetic = "
                '{ \"a,b\", (void (*)(int, int))f, {1, 2}, (int[]){3, 4}, NULL };')
        items = self.tool.class_type_info_initializers(text)[0][2]
        self.assertEqual(len(items), 5)

    def test_compiler_template_with_missing_item_would_mismatch(self) -> None:
        """编译器模板的项数与字段数不等时必须能被发现（构造7项模板文本）。"""
        fields = self.tool.parse_runtime_structs(self.tool.RUNTIME_HEADER)[_CLASS_TYPE_INFO]
        synthetic_template = "{NULL, NULL, {kind_text}, NULL, NULL, NULL, 0}"
        items = self.tool.split_initializer_items(synthetic_template)
        self.assertNotEqual(len(items), len(fields))


if __name__ == "__main__":
    unittest.main()
