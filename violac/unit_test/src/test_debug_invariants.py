# -*- coding: utf-8 -*-
"""调试期不变量检查（见.ai_changes/0.1/199二.3、二.9，仅用于调试，不参与生产流程）。

本测试把若干真实模板工程跑完整编译流程，然后**以反射遍历编译产物中的语句树与
表达式树**，检查两条不变量：

1. 表达式上报的used_variables必须包含其全部子表达式上报的变量
   （见.ai_changes/0.1/199二.3：关键字实参曾经不计入，实参对象因而在调用之前被释放）；
2. 语句上报的outer_text必须包含其子语句的outer_text
   （见.ai_changes/0.1/199二.9：分支体、finally体曾经不计入，其中声明的闭包因此
   从未输出定义，生成的C代码无法编译）。

这两条都是"遗漏子节点"类的缺陷：每新增一种语句/表达式，漏实现某个上报属性都
不会立刻出错，而是在特定写法下才以"生成了未定义的符号"或"对象提前释放"的形式
暴露。故此处以遍历代替逐条手工核对。

遍历跳过_parent_item：它是子节点指向父级的反向引用，跟随它会使遍历沿树向上走。
"""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "violac", "src")))

from controller.main_controller import MainController  # noqa: E402
from backend.expression import Expression, ClosureCallArgs  # noqa: E402
from backend.statement import Statement  # noqa: E402
from utils.compiler_exceptions import CompilerException, InternalCompilerException  # noqa: E402
from utils.logger import LOGGER_CONTROLLER  # noqa: E402

# 编译过程的日志与本测试无关：只保留错误及以上，避免淹没断言输出
LOGGER_CONTROLLER.config_log_level("error")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UNIT_TEST_DIR = os.path.dirname(BASE_DIR)
WHOLE_TEST_DIR = os.path.join(os.path.dirname(UNIT_TEST_DIR), "whole_test")
VIOLA_LIBS = os.path.join(os.path.dirname(os.path.dirname(UNIT_TEST_DIR)), "viola_libs")
TEST_DATA_DIR = os.path.join(UNIT_TEST_DIR, "test", "src")

# 用作输入的模板：不含${...}占位符，可直接编译
TEMPLATE_SOURCES: list[str] = [
    "keywords/keywords.vla",
    "strings_new/strings_new.vla",
    "functions_values/functions_values.vla",
    "tail_recursion/tail_recursion.vla",
    "stdlib_check/stdlib_check.vla",
    "grm_test/grm_test.vla",
    "os_path_test/os_path_test.vla",
    "os_test/os_test.vla",
    "stat_test/stat_test.vla",
]

# 本目录下的输入：集中放置会让语句外层文本含实际内容的写法（分支体内声明闭包等）
LOCAL_SOURCES: list[str] = [
    "invariants_branches.vla",
]


def _source_paths() -> list[tuple[str, str]]:
    """获取（输入文件路径, 用于报错定位的名字）列表。"""
    result: list[tuple[str, str]] = []
    for rel in TEMPLATE_SOURCES:
        result.append((os.path.join(WHOLE_TEST_DIR, "template", rel), rel))
    for name in LOCAL_SOURCES:
        result.append((os.path.join(TEST_DATA_DIR, name), name))
    result.extend(_sweep_sources())
    return result


def _sweep_sources() -> list[tuple[str, str]]:
    """获取template_projects下每个模板的一个工程作为追加输入。

    这些工程由generate_test.py生成、不在版本库中（占用与编译耗时都不小），
    故只在设置VIOLA_INVARIANT_SWEEP=1时扫描：需要更大覆盖面时（如排查某类
    缺陷）手动开启，默认的单元测试保持只跑上面列出的输入。
    """
    root: str = os.path.join(WHOLE_TEST_DIR, "template_projects")
    if os.environ.get("VIOLA_INVARIANT_SWEEP", "") != "1" or not os.path.isdir(root):
        return []
    result: list[tuple[str, str]] = []
    seen_templates: set[str] = set()
    for project in sorted(os.listdir(root)):
        template: str = project.rsplit("_", 1)[0]
        if template in seen_templates:
            continue
        seen_templates.add(template)
        project_dir: str = os.path.join(root, project)
        entries: list[str] = sorted(
            f for f in os.listdir(project_dir) if f.endswith(".vla") and not f.startswith("__"))
        if len(entries) == 0:
            continue
        result.append((os.path.join(project_dir, entries[0]), f"{project}/{entries[0]}"))
    return result


def _children_with_key(node: object, expected_types: tuple[type, ...]) -> list[tuple[str, object]]:
    """取节点中直接引用的、类型属于expected_types的子节点及其属性名（跳过父级反向引用）。"""
    result: list[tuple[str, object]] = []
    for key, value in vars(node).items():
        if key == "_parent_item":
            continue
        if isinstance(value, expected_types):
            result.append((key, value))
        elif isinstance(value, (list, tuple)):
            result.extend((key, item) for item in value if isinstance(item, expected_types))
        elif isinstance(value, dict):
            result.extend((key, item) for item in value.values() if isinstance(item, expected_types))
    return result


def _children(node: object, expected_types: tuple[type, ...]) -> list:
    """取节点中直接引用的、类型属于expected_types的子节点。"""
    return [child for _, child in _children_with_key(node, expected_types)]


def _walk(root: object) -> list:
    """反射遍历root引用的全部语句与表达式节点（按对象身份去重）。

    语句与表达式要一起遍历：表达式位于语句之中，只按表达式遍历会在语句处中断
    （语句不是表达式），只按语句遍历则到不了表达式。二者都是CompilingItem，
    互相引用构成整棵树。
    """
    node_types = (Statement, Expression)
    result: list = []
    seen: set[int] = set()
    stack: list = [root]
    while stack:
        node = stack.pop()
        for child in _children(node, node_types):
            if id(child) in seen:
                continue
            seen.add(id(child))
            result.append(child)
            stack.append(child)
    return result


# 承载"输出目标"的子节点属性：其上的变量是调用的写入对象（返回值的落点），
# 不是读取对象，本就不应出现在used_variables中
_OUTPUT_LINKS: set[str] = {"_returns_tuple", "_returns", "_returns_list"}
# 内部辅助表达式：其文本由所属表达式一并输出，变量也由所属表达式上报，
# 自身不是独立求值的节点（如参数打包）
_INTERNAL_HELPERS: tuple[type, ...] = (ClosureCallArgs,)


def _expression_children(expr: Expression) -> list:
    """取表达式用于求值的子表达式（排除输出落点与内部辅助节点）。"""
    return [
        child for key, child in _children_with_key(expr, (Expression,))
        if key not in _OUTPUT_LINKS and not isinstance(child, _INTERNAL_HELPERS)
    ]


def _used_variables(expr: Expression, problems: list, where: str, seen: set[int]) -> None:
    """检查单个表达式的used_variables闭包性质，递归检查其子表达式。

    节点可能被多处引用（同一表达式对象出现在多个属性中），故按对象身份去重，
    否则会重复检查、甚至沿互相引用的节点无限递归。
    """
    if isinstance(expr, _INTERNAL_HELPERS) or id(expr) in seen:
        return
    seen.add(id(expr))
    try:
        own: set = set(expr.used_variables)
    except (CompilerException, InternalCompilerException):
        # 未完成的表达式没有该属性可言：其文本也从未被生成
        return
    for child in _expression_children(expr):
        try:
            child_used: set = set(child.used_variables)
        except (CompilerException, InternalCompilerException):
            continue
        missing: set = child_used - own
        if len(missing) > 0:
            problems.append(
                f"{where}: {type(expr).__name__}.used_variables 缺少子表达式 "
                f"{type(child).__name__} 上报的变量 "
                f"{sorted(getattr(v, 'name', str(v)) for v in missing)}")
        _used_variables(child, problems, where, seen)


def _squeeze(text: str) -> str:
    """去掉全部空白：外层文本的比对只关心"内容是否被包含"，不关心缩进与空行。"""
    return "".join(text.split())


def _outer_text(stmt: Statement, problems: list, where: str, seen: set[int]) -> None:
    """检查语句的outer_text包含其子语句的outer_text，递归检查子语句。"""
    if id(stmt) in seen:
        return
    seen.add(id(stmt))
    try:
        own = stmt.outer_text
    except (CompilerException, InternalCompilerException):
        return
    own_squeezed: str = _squeeze(own) if own is not None else ""
    for child in _children(stmt, (Statement,)):
        try:
            child_text = child.outer_text
        except (CompilerException, InternalCompilerException):
            child_text = None
        if child_text is not None:
            child_squeezed: str = _squeeze(child_text)
            # 只有空白的outer_text视为"没有外层文本"（拼接产生的空行不算内容）
            if child_squeezed != "" and child_squeezed not in own_squeezed:
                problems.append(
                    f"{where}: {type(stmt).__name__}.outer_text 不包含子语句 "
                    f"{type(child).__name__} 的outer_text")
        _outer_text(child, problems, where, seen)


class TestDebugInvariants(unittest.TestCase):
    """以真实工程为输入，遍历编译产物检查上报属性的完整性。"""

    @classmethod
    def setUpClass(cls) -> None:
        if "VIOLA_HOME" not in os.environ:
            os.environ["VIOLA_HOME"] = VIOLA_LIBS
        cls.problems: list[str] = []
        # 编译产物写入临时目录：本测试是被测编译器的一次普通调用，不应在仓库内
        # 留下工作区（缓存、生成代码等）
        cls.workspace_root: str = tempfile.mkdtemp(prefix="viola_invariants_")
        try:
            for src, rel in _source_paths():
                if not os.path.exists(src):
                    cls.problems.append(f"输入文件不存在：{src}")
                    continue
                cls._compile_one(src, rel)
        finally:
            shutil.rmtree(cls.workspace_root, ignore_errors=True)

    @classmethod
    def _compile_one(cls, src: str, rel: str) -> None:
        """在独立工作区中编译一个模板，并检查其全部语句与表达式。"""
        workspace = os.path.join(cls.workspace_root, os.path.splitext(os.path.basename(rel))[0])
        if os.path.exists(workspace):
            shutil.rmtree(workspace, ignore_errors=True)
        os.makedirs(workspace, exist_ok=True)
        entry = os.path.join(workspace, os.path.basename(rel))
        shutil.copyfile(src, entry)
        output = os.path.join(workspace, "out")
        controller = MainController(workspace, entry, output, 1, {})
        controller.run()
        source_files = controller._project._source_files
        for path, source_file in source_files.items():
            name = os.path.basename(path)
            for definition in list(source_file.definitions) + list(source_file._instances):
                for node in _walk(definition):
                    where = f"{rel}:{name}:{type(node).__name__}"
                    if isinstance(node, Statement):
                        _outer_text(node, cls.problems, where, set())
                    else:
                        _used_variables(node, cls.problems, where, set())

    def test_used_variables_includes_children(self) -> None:
        """二.3：表达式上报的used_variables必须包含子表达式上报的变量。"""
        violations = [p for p in self.problems if "used_variables" in p]
        self.assertEqual([], violations, "\n".join(violations[:40]))

    def test_outer_text_includes_children(self) -> None:
        """二.9：语句上报的outer_text必须包含子语句的outer_text。"""
        violations = [p for p in self.problems if "outer_text" in p]
        self.assertEqual([], violations, "\n".join(violations[:40]))


if __name__ == "__main__":
    unittest.main()
