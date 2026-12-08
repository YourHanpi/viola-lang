# -*- coding: utf-8 -*-
"""异常分族的编译器侧登记（见.ai_changes/0.1/269二.9的答复"考虑引入UnicodeError"）。

symbol.py的_register_exception_subclass把运行库提供的异常类登记为编译器内置类；
本用例覆盖269轮新增的UnicodeError族的登记面：

  ① 继承链与CPython 3.14一致（与lang/exception.c里虚表的$parent一致）：
     UnicodeError -> ValueError -> Exception，
     UnicodeEncodeError/UnicodeDecodeError -> UnicodeError；
  ② 三个新类都在EXCEPTION_SUBCLASS_TYPE_NAMES里（_init_builtin_types据此登记，
     漏登记会让`catch (UnicodeError e)`报类型未找到）；
  ③ has_runtime_class_type_info认得出三个新类（它们的$$vtable由运行库提供，
     否则(as T)的运行期检查与函数值形参类型信息会退回"非值类型"常量）；
  ④ 并入父类成员的口径与既有子类一致：实例可读message、可调用what()
     （__new__/__del__由.vla声明登记，此处只看并入的基类成员）。
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src")))

from backend.symbol import (  # noqa: E402
    EXCEPTION_SUBCLASS_TYPE_NAMES, ExceptionTypeName, TypeErrorTypeName,
    UnicodeDecodeErrorTypeName, UnicodeEncodeErrorTypeName, UnicodeErrorTypeName,
    ValueErrorTypeName, has_runtime_class_type_info,
)


class ExceptionSubclassRegistrationTest(unittest.TestCase):
    """UnicodeError族在编译器侧的登记（269轮新增）。"""

    def test_parent_chain_matches_cpython(self) -> None:
        """继承链：UnicodeError->ValueError->Exception，两个子类挂在UnicodeError下。"""
        self.assertIs(UnicodeErrorTypeName.parent, ValueErrorTypeName)
        self.assertIs(ValueErrorTypeName.parent, ExceptionTypeName)
        self.assertIs(UnicodeEncodeErrorTypeName.parent, UnicodeErrorTypeName)
        self.assertIs(UnicodeDecodeErrorTypeName.parent, UnicodeErrorTypeName)

    def test_registered_in_subclass_list(self) -> None:
        """三个新类都在登记清单里，且都落在viola.lang.exception命名空间。"""
        names = [cls.name for cls in EXCEPTION_SUBCLASS_TYPE_NAMES]
        for cls in (UnicodeErrorTypeName, UnicodeEncodeErrorTypeName,
                    UnicodeDecodeErrorTypeName):
            self.assertIn(cls.name, names)
            self.assertEqual(".".join(n.name for n in cls.namespace),
                             "viola.lang.exception")
        # 既有成员不受新增影响（TypeError仍在、清单无重复）
        self.assertIn(TypeErrorTypeName.name, names)
        self.assertEqual(len(names), len(set(names)))

    def test_runtime_class_type_info(self) -> None:
        """三个新类的ClassTypeInfo按"由运行库提供"登记（(as T)可用）。"""
        for cls in (UnicodeErrorTypeName, UnicodeEncodeErrorTypeName,
                    UnicodeDecodeErrorTypeName):
            self.assertTrue(has_runtime_class_type_info(cls), cls.name)

    def test_inherited_members_are_merged(self) -> None:
        """并入父类成员：message字段与what()方法在三个新类上都可查。"""
        for cls in (UnicodeErrorTypeName, UnicodeEncodeErrorTypeName,
                    UnicodeDecodeErrorTypeName):
            self.assertIn("message", cls.properties)
            self.assertTrue(any(key[0] == "what" for key in cls.methods),
                            f"{cls.name}缺what()方法")
            # 并入的属性按"继承成员"记账（与_read_class_decl同一口径，
            # 见_register_exception_subclass）
            self.assertIn("message", cls._inherited_property_names)


if __name__ == "__main__":
    unittest.main()
