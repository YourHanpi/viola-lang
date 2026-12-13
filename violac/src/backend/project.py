# -*- coding: utf-8 -*-
from .compiling_item import CompilingItem
from .definition import Definition, GlobalDef, FromImportDef, FnDef, ClassDef, ConstDef, SqDef, \
    Closure, module_async_wait_text, _walk_statements
from .statement import CStmt, Statement, TryStmt, CondStmt, renumber_marks, \
    DeclStmt, DIAGNOSTIC_SUPPRESSION_BEGIN_TEXT, DIAGNOSTIC_SUPPRESSION_END_TEXT
from .expression import Expression, CallOp, VariableRef, AttrOp, BracketsOp, method_value_of_var
from . import symbol
from .symbol import NamespaceName, TypeName, ArrayTypeName, TupleTypeName, ClassName, SymbolTable, StringTypeName, \
    VariableName, VariableStateTable, type_def_class_names, class_forward_decl_text, runtime_type_tag_expression, \
    FunctionTypeName
from utils import SourceInfo, CompilerException, InternalCompilerException, COMPILER_PARAMS, VIOLA_INIT
from utils.file_marks import get_cache_path, COMMAND_POSTFIX, IMPORTS_POSTFIX, SYMBOL_TABLE_POSTFIX
from utils.cache_io import read_lines_or_none
from utils.import_cache import read_import_cache
from utils.text_utils import iter_cpart_static_function_names

import os
from typing import Callable, Optional

# 生成代码段（.c与.h）顶部的诊断抑制块：抑制生成代码的固有噪声三类
# （-Wunused-parameter/-Wunused-label/-Wunused-variable，逐条理由见statement.py
# 的DIAGNOSTIC_SUPPRESSION_BEGIN_TEXT）。pragma文本由该常量给出（此处以及
# statement.py的CStmt._inner_text两处都要用，故放在statement.py由两边导入），
# 下面这段注释同时写进生成文件，向读生成代码的人说明抑制的边界。
# 每个生成单元的顶部开一块（BEGIN）；`.h`在末尾以END闭合——它会被`.c`包含
# （也可能被单独编译），只push不pop会让包含它的`.c`里cpart的pop还原成"抑制"，
# 用户手写的C就又被压掉了（见开发疑问记录12二.7）。
# cpart文本自身前后另有END/BEGIN一对（见CStmt._inner_text）：用户手写的C
# 按用户自己的编译选项诊断，抑制只覆盖生成代码段。
DIAGNOSTIC_SUPPRESSION_COMMENT_TEXT: str = "\n".join([
    "/* 以下三类告警是生成代码的固有噪声，由编译器的生成规则统一抑制",
    "   （见开发疑问记录206二.9(c)）：未用到的固定形参、没有跳转来源的异常/",
    "   清理标签、没有异常路径时未被读取的异常槽位。其余告警保持可见。",
    "   源码里`cpart`手写的C不受本块抑制（见开发疑问记录12二.7）：",
    "   本块只覆盖生成代码段。 */",
    "",
])


def _collect_class_type_names(t: TypeName, result: list[ClassName]) -> None:
    """递归收集类型中引用的类类型（与symbol._collect_class_types同构）。

    复合类型（数组/元组/函数值）里的类类型同样要计入：`T[]`的元素、元组成员与
    函数签名的形参/返回值都会被生成的C代码解引用（如释放时的`->$refCount`），
    都要完整的结构体布局（见开发疑问记录226二.8）。
    """
    if isinstance(t, ArrayTypeName):
        _collect_class_type_names(t.element_type, result)
    elif isinstance(t, TupleTypeName):
        for e in t.types:
            _collect_class_type_names(e, result)
    elif isinstance(t, ClassName):
        result.append(t)
    elif isinstance(t, FunctionTypeName):
        for e in t.args + t.returns:
            _collect_class_type_names(e, result)


# 生成单元中取消glibc给struct stat的时间戳定义的同名宏（见开发疑问记录226二.11）。
#
# glibc把st_atime/st_mtime/st_ctime定义成宏（展开到st_atim.tv_sec等），而viola侧
# wrapper class Stat（viola.os）的成员就叫这三个名字（其C结构体定义在运行库
# runtime.h里，先于任何用户include，故布局本身不受影响）。用户的cpart一旦
# `#include <sys/stat.h>`，此后**生成的代码**里`st.st_mtime`就被展开成
# `st.st_mtim.tv_sec`，C阶段报"'viola$os$Stat' has no member named 'st_mtim'"
# （WSL/gcc实测）。运行库viola_libs/viola/os.c早已在系统头文件之后#undef这三个宏
# （见那里的注释与开发疑问记录213二.15），生成的TU此处对齐。
#
# 放两处，缺一不可：
#   (a) 生成的头文件（含`import cpart <...>;`引入的系统头）之后、用户C之前：
#       这一份覆盖"系统头经本模块头文件进入本编译单元"的情形；
#   (b) 模块级`cpart { ... }`（其C代码插在文件作用域，见ConstDef.outer_text）之后、
#       各函数定义之前：宏是include时定义的，用户在模块级cpart里写的
#       `#include <sys/stat.h>`会把(a)那一份取消掉，故必须在它**之后**再来一次，
#       其后的生成代码（函数体里的成员读写）才不受宏影响。
# 函数体内cpart块里的include仍在两处之后，不在覆盖范围内（见开发疑问记录226的
# 已知残留：那需要按语句位置重发，属statement.py的范围）。
#
# #ifdef守卫与os.c一致：Windows的_stat64上这三个名字是真实成员、不是宏，守卫为假、
# 行为与改动前完全相同。
SYS_STAT_TIME_UNDEF_TEXT: str = "\n".join([
    "/* glibc将st_atime/st_mtime/st_ctime定义成宏，与本语言wrapper class Stat的",
    "   同名字段相撞（见开发疑问记录226二.11与运行库viola/os.c的同名处理）：",
    "   此处取消它们，使用户`#include <sys/stat.h>`后生成的成员读写仍按字段名展开。 */",
    "#ifdef st_atime",
    "#undef st_atime",
    "#endif",
    "#ifdef st_mtime",
    "#undef st_mtime",
    "#endif",
    "#ifdef st_ctime",
    "#undef st_ctime",
    "#endif",
    "",
])


def _iter_compiling_children(value: object) -> list[object]:
    """取属性值里的语句/表达式节点（见_iter_compiling_items）。"""
    if isinstance(value, (Statement, Expression)):
        return [value]
    if isinstance(value, (list, tuple)):
        result: list[object] = []
        for item in value:
            result.extend(_iter_compiling_children(item))
        return result
    if isinstance(value, dict):
        result = []
        for item in value.values():
            result.extend(_iter_compiling_children(item))
        return result
    return []


def _iter_compiling_items(root: object) -> list[Statement | CallOp]:
    """按对象属性遍历语句/表达式子树，收集其中的CallOp（开发疑问记录250二.8）。

    模块级async的"间接读取"要沿调用点下探到被调方函数/方法体。后端没有通用
    的表达式遍历器（各类表达式字段各异），故按__dict__逐字段下探：
      - 只递归Statement/Expression及其容器（list/tuple/dict），其余字段
        （符号表、变量状态表、编译期缓存等）不进入；
      - 跳过`_parent_item`：它指回父级语句/定义，跟随它会走到兄弟语句乃至
        整个模块；
      - 以id去重：表达式之间可能有共享节点（如返回值槽位引用），重复遍历
        没有意义，且父链形成的环必须在此截断。
    收集结果只用于"是否读取了某个变量"的保守判断，多收（如闭包体内的调用）
    只会让等待点更早，不改变语义。
    """
    result: list[Statement | CallOp] = []
    stack: list[object] = [root]
    seen: set[int] = set()
    while len(stack) > 0:
        item = stack.pop()
        if id(item) in seen:
            continue
        seen.add(id(item))
        if isinstance(item, CallOp):
            result.append(item)
        try:
            fields = vars(item)
        except TypeError:
            continue
        for key, value in fields.items():
            if key == "_parent_item":
                continue
            stack.extend(_iter_compiling_children(value))
    return result


class SourceFile(CompilingItem):
    """源文件对象，管理一个源文件的所有定义、实例化和代码生成。"""

    def __init__(self, source_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable,
                 src_path: str, dst_path: str, namespace: list[NamespaceName]) -> None:
        """
        初始化源文件对象。
        :param source_info: 源代码信息。
        :param symbol_table: 符号表。
        :param var_states: 变量状态表。
        :param src_path: 源文件路径。
        :param dst_path: 输出文件路径（不含扩展名）。
        :param namespace: 命名空间路径。
        """
        super().__init__(source_info)
        self._src_path = src_path
        self._dst_code_path = dst_path + ".c"
        self._dst_header_path = dst_path + ".h"
        self._definitions: list[Definition] = []
        self._instances: list[Definition] = []
        self._global_stmt: list[CStmt] = []
        # 模块初始化CStmt -> 生成它的定义（见add_def与
        # _insert_module_async_waits）：模块级async变量的"首次使用处等待"要按
        # 源码顺序把等待插到真正使用它的那段初始化文本之前（开发疑问记录249
        # 二.1）；除ConstDef语句外，类静态属性/默认值（ClassDef）与函数默认
        # 参数（SqDef）的初始化文本同样可能在模块初始化期读取async变量（五·D2/D3）。
        self._global_stmt_defs: dict[int, list[Definition]] = {}
        # 首次使用处已经等待过的监听器（见_insert_module_async_waits）：
        # 模块末尾的兜底等待不再重复等待它们（开发疑问记录249二.1/二.7）。
        self._module_waited_listeners: set[str] = set()
        # 模块级async变量表（变量C名 -> (监听器, 等待后返回值复制文本)）：
        # 泛型实例的延迟初始化文本在Project不动点迭代里追加到模块初始化末尾
        # （refresh_generic_instances的add_extra_body_text），它们读取模块级
        # async变量时等待要插到那段文本之前（开发疑问记录250二.1）。
        self._module_async_listeners: dict[str, tuple[str, list[str], list[str], list[str]]] = {}
        # 本模块定义的函数/方法（C名 -> 定义）与按裸方法名分组的表：模块级
        # 语句的"间接读取"分析用（开发疑问记录250二.8）。
        self._callable_defs_by_name: dict[str, list[Definition]] = {}
        self._methods_by_bare_name: dict[str, list[Definition]] = {}
        # 定义 -> (模块初始化期读取的变量集合, 是否存在无法解析的被调方)：
        # _transitive_reads的缓存，避免不动点迭代与多条语句重复遍历同一函数体。
        self._transitive_reads_cache: dict[int, tuple[set[VariableName], bool]] = {}
        # 调用登记表是否已建好（见_ensure_call_registry）
        self._call_registry_ready: bool = False
        # 类关系判定缓存（(子类C名, 基类C名) -> 是否相同/派生/实现，见
        # _class_is_or_derives）。方法调用的裸名候选按类关系过滤，避免把
        # 无关类的同名方法算成本次调用的读取（开发疑问记录250五的p27/p28）。
        self._class_relation_cache: dict[tuple[str, str], bool] = {}
        self._namespace: list[NamespaceName] = namespace
        self._is_finished: bool = False
        self._symbol_table: SymbolTable = symbol_table
        self._var_states: VariableStateTable = var_states
        # 已实例化的(泛型定义, 类型实参)缓存（refresh_generic_instances的不动点迭代去重）。
        # 键使用类型实参的名称元组而非对象身份：类型查找可能重建等价类型对象
        # （如数组类型按C名重建），按身份比较会导致缓存永不命中
        self._refreshed_instances: set[tuple[int, tuple[str, ...]]] = set()

    def add_def(self, definition: Definition) -> None:
        """向源文件中添加一个定义。"""
        self._definitions.append(definition)
        # 收集定义的全局初始化文本（虚函数表、静态属性、常量等），
        # 供finish生成模块的__global__函数
        if definition.global_init_text is not None and definition.global_init_text != "":
            # 去重：优化后的语句可能重复产生相同的全局初始化文本（如调试标记）
            for stmt in self._global_stmt:
                if stmt.text == definition.global_init_text:
                    # 复用已有的CStmt时仍记下对应关系：等待要插在这条语句之前
                    # （见_insert_module_async_waits）
                    self._global_stmt_defs.setdefault(id(stmt), []).append(definition)
                    break
            else:
                global_stmt = CStmt(VIOLA_INIT, self._symbol_table, self._var_states)
                # 编译器生成的全局初始化语句（见statement._GENERATED_STMT_TYPES
                # 与开发疑问记录209）
                global_stmt._is_generated = True
                global_stmt.add_text(definition.global_init_text)
                self._global_stmt.append(global_stmt)
                self._global_stmt_defs.setdefault(id(global_stmt), []).append(definition)

    @property
    def definitions(self) -> list[Definition]:
        """获取源文件的所有定义。"""
        return self._definitions

    def finish(self) -> None:
        """完成源文件，生成全局初始化函数并进行泛型实例化。"""
        # 泛型实例化必须先生成，以便实例的全局初始化文本进入__global__函数，
        # 且泛型定义自身的初始化文本被移除
        self._initialize_all_symbols()
        # 模块级async变量的监听器表（见refresh_generic_instances的延迟初始化
        # 文本等待，开发疑问记录250二.1）与调用登记表（间接读取分析，
        # 250二.8）要在等待插入之前建好
        self._collect_module_async_listeners()
        self._ensure_call_registry()
        # 模块级初始化期不得调用"本模块声明在本处之后"的函数（见方法说明与
        # 开发疑问记录252二.5）：间接调用在这里判，直接调用在调用点判
        self._check_module_forward_calls()
        # 模块级async变量的等待点放在它**首次被使用的模块级语句之前**
        # （开发疑问记录249二.1：52二.1的"初始化最后"改为"首次使用处"）。
        # 必须在把_global_stmt交给GlobalDef之前插入等待语句：块会按语句顺序
        # 生成"上一条失败就跳到清理"的分发，等待因而在失败时自动被跳过。
        self._insert_module_async_waits()
        global_sq: GlobalDef = GlobalDef(self._src_info, self._symbol_table, self._var_states, self._namespace)
        for stmt in self._global_stmt:
            global_sq.add_stmt(stmt)
        # 模块级语句的临时变量声明提到函数体开头（开发疑问记录248的探索缺陷F1）：
        # 见ConstDef.global_init_head_text。声明先于全部语句输出，异常分发
        # （`if ($$exc) goto 语句末`)不会再跳过它们；末尾的模块级async等待点
        # 因而总能读到已初始化（NULL）的监听器/调用结构体/返回元组。
        for definition in self._definitions:
            if not isinstance(definition, ConstDef):
                continue
            head_text: Optional[str] = definition.global_init_head_text
            if head_text is not None and head_text.strip() != "":
                # 按行去重：异步调用的head_text会把实参的临时量声明输出两遍
                # （CallOp.head_text既收集_arg_list各实参的head_text，又输出
                # 实参元组的head_text，而元组的head_text同样含各成员的声明，
                # 见expression.CallOp.head_text与TupleRef.head_text）。函数体内
                # 由TempHoistContext按声明去重；模块级语句不经过那套提升，
                # 原先把声明随语句文本输出、两遍发生在不同位置也未在同一作用域
                # 内重复；本轮把声明集中提升到函数开头后必须在此去重，否则
                # `async string S = "ab" + "cd";`生成的C报redefinition
                # （探索agTest248/d1_min_strconcat）。
                unique_lines: list[str] = list(dict.fromkeys(head_text.split("\n")))
                global_sq.add_front_body_text("\n".join(unique_lines))
        # 没有被任何模块级语句使用（或语句形式的异步调用没有返回值目标）的
        # 监听器仍在模块初始化末尾兜底等待：函数/其它模块读到的是已取回的值。
        # 首次使用处已经等待过的监听器不再重复等待（开发疑问记录249二.1）。
        # 等待文本整体以"模块初始化尚未失败"为条件（249二.7）：前面的模块级
        # 语句抛出后`$$exc`非空，此时不再等待——任务异常由进程退出的
        # "未等待任务"兜底报告，不与正在传播的初始化异常合并。
        listener_restores: list[tuple[str, list[str], list[str], list[str]]] = []
        waited_listeners: set[str] = set(self._module_waited_listeners)
        for definition in self._definitions:
            if not isinstance(definition, ConstDef):
                continue
            define_stmt: Optional[object] = definition.define_stmt
            listeners = dict(define_stmt.restore_listeners)
            releases = dict(define_stmt.release_listeners)
            successes = dict(define_stmt.success_listeners)
            for listener in dict.fromkeys(
                    list(list(define_stmt.new_listeners.values())) + list(define_stmt.deferred_listeners)):
                if listener in waited_listeners:
                    continue
                waited_listeners.add(listener)
                listener_restores.append((
                    listener, listeners.get(listener, []), releases.get(listener, []),
                    successes.get(listener, [])))
        if len(listener_restores) > 0:
            global_sq.add_tail_body_text(
                module_async_wait_text(listener_restores, guard_with_exc=True))
        global_sq.finish()
        self._definitions.insert(0, global_sq)
        self.optimize()
        self._is_finished = True

    def _collect_module_async_listeners(self) -> None:
        """收集模块级async变量 -> 监听器/返回值复制文本（开发疑问记录250二.1）。

        泛型实例的延迟初始化文本在Project不动点迭代里才产生并追加到模块初始化
        末尾，那时已经没有"语句之间"可插等待（见refresh_generic_instances），
        故先在此记下变量与监听器的对应关系，供那段文本自行前置等待。
        """
        self._module_async_listeners = {}
        for definition in self._definitions:
            if not isinstance(definition, ConstDef):
                continue
            define_stmt: Optional[Statement] = definition.define_stmt
            if define_stmt is None:
                continue
            restore_listeners: dict[str, list[str]] = dict(define_stmt.restore_listeners)
            release_listeners: dict[str, list[str]] = dict(define_stmt.release_listeners)
            success_listeners: dict[str, list[str]] = dict(define_stmt.success_listeners)
            for var, listener in define_stmt.new_listeners.items():
                self._module_async_listeners[var.name] = (
                    listener, restore_listeners.get(listener, []),
                    release_listeners.get(listener, []),
                    success_listeners.get(listener, []))

    def _ensure_call_registry(self) -> None:
        """建立本模块函数/方法的查找表（间接读取分析用，开发疑问记录250二.8）。"""
        if self._call_registry_ready:
            return
        self._call_registry_ready = True
        for definition in self._definitions + self._instances:
            if isinstance(definition, ClassDef):
                for method in definition._methods.values():
                    self._register_callable(method)
                for method in definition._generic_method_defs.values():
                    self._register_callable(method)
            elif isinstance(definition, SqDef):
                self._register_callable(definition)

    def _register_callable(self, definition: Definition) -> None:
        """把一个函数/方法定义登记进查找表（见_ensure_call_registry）。"""
        decl = getattr(definition, "_decl", None)
        name = getattr(decl, "name", None)
        if isinstance(name, str) and name != "":
            bucket: list[Definition] = self._callable_defs_by_name.setdefault(name, [])
            if definition not in bucket:
                bucket.append(definition)
        method_decl = getattr(definition, "_method_decl", None)
        if method_decl is not None:
            bare: str = method_decl.bare_name
            bucket = self._methods_by_bare_name.setdefault(bare, [])
            if definition not in bucket:
                bucket.append(definition)

    def _module_closure_variables(self) -> dict[str, list[SqDef]]:
        """收集本模块的"模块级闭包变量"→ 闭包定义（开发疑问记录253二.1(b)）。

        识别模块级变量初始化为闭包字面量的形状：`auto F = sq() -> (...) {...};`
        （DeclStmt + Closure）。前端目前只允许`auto F = sq...`这一种闭包字面量
        写法（见global_parser._parse_closure_stmt），且模块级变量**只允许赋值
        一次**，故不存在"先声明、后赋闭包"或"闭包变量被改写成非闭包值"的模块级
        形状；这里的实现按语句的value_expression/new_variables_ordered统一处理，
        AssignStmt形状只是防御性的（简单数据流取并集：某名字在本模块出现过闭包
        字面量就按闭包检查，见开发疑问记录253二.1(b)的保守方向）。
        返回值按变量的C名（GlobalVariableName.name）索引：调用点的VariableRef
        解析到同一符号；函数体内同名局部量的C名带唯一序号，不会误命中。
        """
        result: dict[str, list[SqDef]] = {}
        for definition in self._definitions:
            if not isinstance(definition, ConstDef):
                continue
            define_stmt: Optional[Statement] = definition.define_stmt
            if define_stmt is None:
                continue
            value: Optional[object] = getattr(define_stmt, "value_expression", None)
            if not isinstance(value, Closure):
                continue
            sq_def: Optional[object] = getattr(value, "_sq_def", None)
            if not isinstance(sq_def, SqDef) or not getattr(sq_def, "is_anonymous_closure", False):
                continue
            for var in getattr(define_stmt, "new_variables_ordered", []):
                if not isinstance(var, VariableName):
                    continue
                bucket: list[SqDef] = result.setdefault(var.name, [])
                if all(item is not sq_def for item in bucket):
                    bucket.append(sq_def)
        # 简单数据流的别名传播（57.txt二.1(b)"需简单的数据流分析"）：
        # `auto G = F;`（模块级变量以另一个模块级闭包变量初始化）后 `G();`
        # 同样能确定被调闭包。模块级变量只允许赋值一次，故按定义顺序做一遍
        # 定点迭代即可；更远的形状（作为实参传给本模块函数再由形参调用、
        # 经导入函数回调）仍无法静态解析，维持"无法解析的被调方不检"。
        changed: bool = True
        while changed:
            changed = False
            for definition in self._definitions:
                if not isinstance(definition, ConstDef):
                    continue
                define_stmt = definition.define_stmt
                if define_stmt is None:
                    continue
                value = getattr(define_stmt, "value_expression", None)
                if not isinstance(value, VariableRef):
                    continue
                source_var: Optional[object] = getattr(value, "var", None)
                if not isinstance(source_var, VariableName):
                    continue
                source_closures: Optional[list[SqDef]] = result.get(source_var.name)
                if source_closures is None:
                    continue
                for var in getattr(define_stmt, "new_variables_ordered", []):
                    if not isinstance(var, VariableName):
                        continue
                    bucket = result.setdefault(var.name, [])
                    for closure_def in source_closures:
                        if all(item is not closure_def for item in bucket):
                            bucket.append(closure_def)
                            changed = True
        return result

    @staticmethod
    def _class_declaration_src_info(cls: Optional[ClassName]) -> Optional[SourceInfo]:
        """取类声明处的源码位置（泛型实例取模板，见ClassName._generic_origin）。

        类来源于别的文件或找不到位置时返回None，调用方保守跳过。
        """
        if cls is None:
            return None
        origin: Optional[ClassName] = getattr(cls, "_generic_origin", None)
        if isinstance(origin, ClassName):
            cls = origin
        if getattr(cls, "is_foreign", False):
            # 导入模块声明的类：初始化由导入模块完成；其src_info指向本模块的
            # 共享SourceInfo，行号不可信（开发疑问记录258五·258.6）
            return None
        return getattr(cls, "src_info", None)

    @staticmethod
    def _call_callee_variable(call: CallOp) -> Optional[VariableName]:
        """取被调表达式是变量引用时的那个变量（闭包/函数值调用）。

        这类调用的`_call_targets`返回unknown；模块级闭包变量据此沿闭包体下探
        （见_check_module_forward_calls）。方法/具名函数调用的被调表达式是
        AttrOp/具名VariableRef，不走本路径。
        """
        func_expr: Optional[Expression] = getattr(call, "_func_expr", None)
        if not isinstance(func_expr, VariableRef):
            return None
        var: Optional[object] = getattr(func_expr, "var", None)
        return var if isinstance(var, VariableName) else None

    @staticmethod
    def _forward_env_signature(env: dict[str, list[SqDef]]) -> tuple:
        """取绑定环境的签名（用于"同一被调方在不同闭包实参下各走一遍"的去重）。"""
        return tuple(sorted(
            (name, tuple(id(item) for item in defs)) for name, defs in env.items()
            if len(defs) > 0))

    @staticmethod
    def _add_closure_binding(bindings: dict[str, list[SqDef]], name: str,
                             closure_def: SqDef) -> bool:
        """把闭包定义登记到绑定表中（同一名字同一闭包只登记一次），返回是否新增。"""
        bucket: list[SqDef] = bindings.setdefault(name, [])
        if any(item is closure_def for item in bucket):
            return False
        bucket.append(closure_def)
        return True

    def _collect_closure_bindings(self, root: object) -> dict[str, list[SqDef]]:
        """收集一段语句子树里"变量名 -> 闭包定义"的绑定（开发疑问记录253二.3）。

        覆盖此前未检查的形状：模块级嵌套块（`if (true) { auto F = ...; }`）与
        被调函数体里的闭包声明——它们不在`_module_closure_variables`的模块级
        ConstDef顶层扫描里。规则与模块级那份相同：变量由闭包字面量初始化，或
        以另一个已确定的闭包变量初始化（简单别名传播，定点迭代）。
        """
        if not isinstance(root, Statement):
            return {}
        declarations: list[tuple[str, list[VariableName]]] = []
        bindings: dict[str, list[SqDef]] = {}
        for stmt in _walk_statements(root):
            value: Optional[object] = getattr(stmt, "value_expression", None)
            variables: list[VariableName] = [
                var for var in getattr(stmt, "new_variables_ordered", [])
                if isinstance(var, VariableName)]
            if isinstance(value, Closure):
                sq_def: Optional[object] = getattr(value, "_sq_def", None)
                if isinstance(sq_def, SqDef) and getattr(sq_def, "is_anonymous_closure", False):
                    for var in variables:
                        self._add_closure_binding(bindings, var.name, sq_def)
                continue
            if isinstance(value, VariableRef):
                source_var: Optional[object] = getattr(value, "var", None)
                if isinstance(source_var, VariableName):
                    declarations.append((source_var.name, variables))
                    # 具名函数值（`(int32)->(int32) FP = late;`）：变量直接绑定到
                    # 函数的定义。函数值调用没有`_func`（_call_struct），原先整条
                    # 形状不检；绑定后由_resolved_callable_targets按具名函数处理
                    # （行号判据与直接调用相同，见开发疑问记录253二.3）
                    if isinstance(source_var, symbol.FunctionName):
                        for target in self._callable_defs_by_name.get(source_var.name, []):
                            if isinstance(target, SqDef):
                                for var in variables:
                                    self._add_closure_binding(bindings, var.name, target)
        changed: bool = True
        while changed:
            changed = False
            for source_name, variables in declarations:
                source_closures: Optional[list[SqDef]] = bindings.get(source_name)
                if source_closures is None:
                    continue
                for var in variables:
                    for closure_def in source_closures:
                        if self._add_closure_binding(bindings, var.name, closure_def):
                            changed = True
        return bindings

    def _callable_values_of(self, expr: Optional[object],
                            env: dict[str, list[SqDef]]) -> list[SqDef]:
        """解析一个表达式可能持有的本模块闭包/具名函数定义（用于实参绑定）。

        与_check_module_forward_calls的未知被调方解析同一口径，但只收SqDef
        （环境表的值为SqDef）：闭包字面量、变量（环境/模块级闭包表/具名函数）、
        括号包裹。方法值不在此列（其调用另经_call_targets/方法表解析）。
        """
        if expr is None:
            return []
        result: list[SqDef] = []

        def add(defs: list[SqDef]) -> None:
            for item in defs:
                if isinstance(item, SqDef) and all(item is not x for x in result):
                    result.append(item)

        def resolve(item: object) -> None:
            if isinstance(item, BracketsOp):
                resolve(getattr(item, "inner_expression", None))
                return
            if isinstance(item, Closure):
                sq_def = getattr(item, "_sq_def", None)
                if isinstance(sq_def, SqDef) and all(sq_def is not x for x in result):
                    result.append(sq_def)
                return
            if isinstance(item, VariableRef):
                var = getattr(item, "var", None)
                if not isinstance(var, VariableName):
                    return
                add(env.get(var.name, []))
                add(list(self._callable_defs_by_name.get(var.name, [])))
                closure_list = self._module_closure_variables_cache.get(var.name, [])
                add(closure_list)
                return
        resolve(expr)
        return result

    def _resolved_callable_targets(self, call: CallOp,
                                   env: dict[str, list[SqDef]]) -> list[tuple[SqDef, Optional[object]]]:
        """解析函数值/方法值调用可能落到的本模块定义（开发疑问记录253二.3）。

        返回(定义, 静态解析到的方法或None)。覆盖：
          - 闭包字面量（含括号包裹的立即调用）；
          - 变量：形参/局部绑定（环境表）、模块级闭包变量、具名函数值；
          - 方法值变量与经AttrOp取到的方法值（resolved_method_value）。
        数组/元组元素、对象成员里存的值仍无法静态解析（见开发疑问记录253
        二.3的记录）。
        """
        func_expr: Optional[object] = getattr(call, "_func_expr", None)
        result: list[tuple[SqDef, Optional[object]]] = []

        def add_def(item: SqDef, method: Optional[object]) -> None:
            if all(not (item is x[0] and x[1] is method) for x in result):
                result.append((item, method))

        def add_method(method: object) -> None:
            # 与_call_targets的方法解析同一口径：精确方法名 + 裸名并集（虚分派）
            for target in self._callable_defs_by_name.get(getattr(method, "name", None), []):
                if isinstance(target, SqDef):
                    add_def(target, method)
            for target in self._methods_by_bare_name.get(getattr(method, "bare_name", None), []):
                if not isinstance(target, SqDef):
                    continue
                target_decl = getattr(target, "_method_decl", None)
                if target_decl is None:
                    continue
                if self._class_is_or_derives(target_decl.cls, getattr(method, "cls", None)):
                    add_def(target, method)

        def resolve(item: object) -> None:
            if item is None:
                return
            if isinstance(item, BracketsOp):
                resolve(getattr(item, "inner_expression", None))
                return
            if isinstance(item, Closure):
                sq_def = getattr(item, "_sq_def", None)
                if isinstance(sq_def, SqDef):
                    add_def(sq_def, None)
                return
            if isinstance(item, VariableRef):
                var = getattr(item, "var", None)
                if not isinstance(var, VariableName):
                    return
                for closure_def in env.get(var.name, []):
                    add_def(closure_def, None)
                for closure_def in self._module_closure_variables_cache.get(var.name, []):
                    add_def(closure_def, None)
                for target in self._callable_defs_by_name.get(var.name, []):
                    if isinstance(target, SqDef):
                        add_def(target, None)
                method_value: Optional[tuple[object, bool]] = method_value_of_var(var)
                if method_value is not None:
                    add_method(method_value[0])
                return
            if isinstance(item, AttrOp):
                method_value = item.resolved_method_value()
                if method_value is not None:
                    add_method(method_value[0])
                return
        resolve(func_expr)
        return result

    def _bind_forward_env(self, call: CallOp, target: SqDef,
                          env: dict[str, list[SqDef]]) -> dict[str, list[SqDef]]:
        """把一次调用的函数值实参绑定到被调方的形参上（只含形参绑定）。

        返回值**只含**本次调用绑定的形参（调用方据此叠加到闭包/具名函数各自
        的基础环境上，见body_env_for）：只对自由函数/静态函数/闭包
        （`_method_decl`为None）按位置绑定——`SqDef._args`与`call._arg_list`
        一一对应（方法的`_args[0]`是接收者，而函数值调用的实参不含接收者，
        故方法不绑定；其体内仍收集局部闭包）。
        """
        if getattr(target, "_method_decl", None) is not None:
            return {}
        bindings: dict[str, list[SqDef]] = {}
        args: list[Optional[Expression]] = list(getattr(call, "_arg_list", []))
        params: list[VariableName] = list(getattr(target, "_args", []))
        for param, arg in zip(params, args):
            values: list[SqDef] = self._callable_values_of(arg, env)
            if len(values) > 0:
                bindings[param.name] = values
        return bindings

    def _check_forward_named_target(self, target: SqDef, line: int,
                                    root_info: SourceInfo, src_path: str) -> None:
        """具名函数值调用的前向判据（与直接调用同一文案与行号口径）。"""
        if getattr(target, "is_anonymous_closure", False):
            return
        if getattr(target, "_method_decl", None) is not None:
            return
        try:
            same_file: bool = os.path.abspath(target.src_info.path) == src_path
        except (TypeError, ValueError):
            same_file = False
        if not same_file or target.src_info.lineno <= line:
            return
        name: str = symbol.display_function_name(
            getattr(target, "_decl", None), self._symbol_table) \
            if getattr(target, "_decl", None) is not None else target.name
        raise CompilerException(
            f"Module-level initialization at line {line} calls "
            f"function {name}, which is declared later (line "
            f"{target.src_info.lineno}): the call runs before the "
            f"declaration, so the function's default parameter "
            f"values and any module-level variables it reads are "
            f"not initialized yet. Move the call after the "
            f"declaration or call it from a function body.",
            root_info)

    def _check_forward_member_class(self, method_decl: object, line: int,
                                    root_info: SourceInfo) -> None:
        """构造/静态方法的"类声明行号"判据（开发疑问记录253二.1(a)的答复）。

        模块级初始化事件（行号line）调用本模块声明在本处之后的类的构造
        （`__new__`）或静态方法时拒绝；实例方法不在此列（调用方已按
        MethodName.is_static过滤）。类来自别的文件时跳过（该类在导入模块的
        初始化里已就绪）；找不到类声明位置时保守跳过。
        """
        cls: Optional[ClassName] = getattr(method_decl, "cls", None)
        info: Optional[SourceInfo] = self._class_declaration_src_info(cls)
        if info is None:
            return
        try:
            same_file: bool = os.path.abspath(info.path) == os.path.abspath(self._src_path)
        except (TypeError, ValueError):
            same_file = False
        if not same_file:
            return
        if info.lineno <= line:
            return
        cls_name: str = symbol.display_type_name(cls, self._symbol_table)
        if getattr(method_decl, "bare_name", "") == "__new__":
            raise CompilerException(
                f"Module-level initialization at line {line} calls the constructor "
                f"of class {cls_name}, which is declared later (line {info.lineno}): "
                f"the class and its static members are not initialized yet. Move the "
                f"call after the class declaration or call it from a function body.",
                root_info)
        method_name: str = symbol.display_function_name(method_decl, self._symbol_table)
        raise CompilerException(
            f"Module-level initialization at line {line} calls static method "
            f"{method_name}, whose class is declared later (line {info.lineno}): "
            f"the class and its static members are not initialized yet. Move the "
            f"call after the class declaration or call it from a function body.",
            root_info)

    def _check_module_forward_calls(self) -> None:
        """拒绝模块级初始化期对"本模块声明在本处之后"的函数/类成员的调用。

        开发疑问记录252二.5（自由函数）与二.1(a)(b)（用户答复"可以按(a)(b)进行"）：
        模块级语句（以及类静态初值、函数默认形参初值）在`__global__`里按源码
        顺序求值，而函数的默认形参初始化文本插在**声明所在位置**（250口径）：
        模块级语句调用声明在本处之后的函数时，被调方读到默认参数存储的零值
        （55二.10的场景）。同一时序也适用于类：类的静态成员（虚函数表、静态
        属性）与构造/静态方法的默认值在类声明位置求值，之前调用该类的构造
        或静态方法读到的同样是零值。

        检查沿本模块的调用图下探（与模块级async的间接读取同一套_call_targets，
        见_transitive_reads）：
          - 自由函数按**声明行号**判（原有判据）；
          - 方法目标：构造（`__new__`）与静态方法按**所属类的声明行号**判
            （二.1(a)）；实例方法不判（对象只能在类声明之后构造，既有口径），
            但所有方法的方法体继续下探；
          - 函数值/闭包调用：`_call_targets`返回unknown时，若被调表达式是
            **本模块模块级闭包变量**（`auto F = sq(){...}; F();`），沿闭包体
            继续下探，行号用当前模块级语句的行号（二.1(b)）；无法静态解析的
            其余函数值/回调调用保持跳过。

        直接调用另在compiler_vm.__check_module_forward_call（自由函数）与
        __check_module_forward_member_call（构造/静态方法）里、调用点处报出
        （位置更贴切）；本方法覆盖间接调用与闭包体下探。
        """
        roots: list[tuple[object, SourceInfo]] = []
        for definition in self._definitions:
            if isinstance(definition, ConstDef):
                define_stmt: Optional[Statement] = definition.define_stmt
                if define_stmt is not None:
                    roots.append((define_stmt, define_stmt.src_info or definition.src_info))
            elif isinstance(definition, ClassDef):
                # 类静态属性的初值在类声明位置求值
                for expression in definition.module_init_expressions:
                    roots.append((expression, definition.src_info))
            elif isinstance(definition, SqDef) and \
                    getattr(definition, "_method_decl", None) is None:
                # 函数默认形参的初值在函数声明位置求值（方法默认值的时序另计，
                # 见开发疑问记录252二.5的记录）
                for expression in definition.module_init_expressions:
                    roots.append((expression, definition.src_info))
        closure_variables: dict[str, list[SqDef]] = self._module_closure_variables()
        # 模块级**语句之间**的绑定：闭包变量与具名函数值都可能在一个模块级语句
        # 里初始化、在另一个语句里调用（`FP = late;`与`V = FP(4);`是两条
        # ConstDef）。_collect_closure_bindings按语句子树收集，这里把全部模块级
        # 语句的绑定合并进模块级表（嵌套块里的局部名同样并入：保守方向，只会
        # 让本模块更多的前向调用被拒绝，不会漏检已知形状）
        for definition in self._definitions:
            if not isinstance(definition, ConstDef):
                continue
            module_stmt: Optional[Statement] = definition.define_stmt
            if module_stmt is None:
                continue
            for name, defs in self._collect_closure_bindings(module_stmt).items():
                for closure_def in defs:
                    self._add_closure_binding(closure_variables, name, closure_def)
        # 供_callable_values_of/_resolved_callable_targets取模块级闭包表（见上）
        self._module_closure_variables_cache = closure_variables
        src_path: str = os.path.abspath(self._src_path)

        def body_env_for(call: CallOp, target: SqDef,
                         caller_env: dict[str, list[SqDef]]) -> dict[str, list[SqDef]]:
            """被调方体的绑定环境（含体内局部闭包声明）。

            闭包字面量捕获外层局部量（含外层形参绑定的闭包），故继承调用方
            环境；具名函数/方法不捕获调用方局部量，只继承模块级闭包表。
            """
            if getattr(target, "is_anonymous_closure", False):
                # 闭包捕获外层局部量（含外层形参绑定的闭包）
                new_env: dict[str, list[SqDef]] = dict(caller_env)
            else:
                # 具名函数/方法不捕获调用方局部量：基础环境只有模块级闭包表
                new_env = dict(closure_variables)
            for name, defs in self._bind_forward_env(call, target, caller_env).items():
                new_env[name] = defs
            body: Optional[object] = getattr(target, "_body", None)
            if body is not None:
                for name, defs in self._collect_closure_bindings(body).items():
                    for closure_def in defs:
                        self._add_closure_binding(new_env, name, closure_def)
            return new_env

        def push_body(pending_list: list[tuple[object, dict[str, list[SqDef]]]],
                      target: SqDef, call: CallOp,
                      caller_env: dict[str, list[SqDef]]) -> None:
            body = getattr(target, "_body", None)
            if body is None:
                return
            env_for_body: dict[str, list[SqDef]] = body_env_for(call, target, caller_env)
            for item in _iter_compiling_items(body):
                pending_list.append((item, env_for_body))

        for root, root_info in roots:
            line: int = root_info.lineno
            visited: set[tuple] = set()
            root_env: dict[str, list[SqDef]] = dict(closure_variables)
            # 模块级嵌套块（`if (true) { auto F = ...; }`）里的闭包声明
            for name, defs in self._collect_closure_bindings(root).items():
                for closure_def in defs:
                    self._add_closure_binding(root_env, name, closure_def)
            pending: list[tuple[object, dict[str, list[SqDef]]]] = [
                (item, root_env) for item in _iter_compiling_items(root)]
            while len(pending) > 0:
                call, env = pending.pop()
                targets, unknown = self._call_targets(call)
                if unknown:
                    # 函数值/闭包/方法值调用：按环境与绑定表解析可能的被调方
                    # （开发疑问记录253二.3的扩展：闭包作为实参传给本模块函数
                    # 再由形参调用、方法值、嵌套块里的闭包声明、具名函数值）
                    for callee_def, resolved_method in self._resolved_callable_targets(call, env):
                        key: tuple = (id(callee_def), self._forward_env_signature(env))
                        if key in visited:
                            continue
                        visited.add(key)
                        method_decl: Optional[object] = getattr(callee_def, "_method_decl", None)
                        if method_decl is not None:
                            if getattr(method_decl, "is_static", False) \
                                    and resolved_method is not None \
                                    and (method_decl is resolved_method
                                         or getattr(method_decl, "name", None)
                                         == getattr(resolved_method, "name", object())):
                                self._check_forward_member_class(method_decl, line, root_info)
                            push_body(pending, callee_def, call, env)
                            continue
                        self._check_forward_named_target(callee_def, line, root_info, src_path)
                        push_body(pending, callee_def, call, env)
                for target in targets:
                    key = (id(target), self._forward_env_signature(env))
                    if key in visited:
                        continue
                    visited.add(key)
                    if not isinstance(target, SqDef):
                        continue
                    method_decl = getattr(target, "_method_decl", None)
                    if method_decl is not None:
                        # 方法：构造/静态方法按类声明行号判（二.1(a)），实例
                        # 方法不判（默认值的物化位置与类声明相关）；但**方法体
                        # 内**的调用同样在模块初始化期执行，全部继续下探
                        # （探针agExpl252A/f08_method_indirect_later：模块级
                        # `int32 V = c.m();`里m调用更晚声明的函数，读到默认值0）
                        #
                        # 只判**静态解析到的那一个**方法：_call_targets的方法
                        # 目标是"裸名并集"（按类关系过滤，服务于虚分派近似），
                        # 对静态方法/构造而言分派不是虚的——同名的派生类方法
                        # 不会被调用。按并集逐个判类行号会把"基类在前、派生类
                        # 在后且同名"的合法程序误判为前向调用
                        # （探针agFwd253/e04、e12）。call._method为None（未解析）
                        # 时保守跳过，与"无法静态解析的被调方不检"同一口径。
                        resolved_method: Optional[object] = getattr(call, "_method", None)
                        if getattr(method_decl, "is_static", False) \
                                and resolved_method is not None \
                                and (method_decl is resolved_method
                                     or getattr(method_decl, "name", None)
                                     == getattr(resolved_method, "name", object())):
                            self._check_forward_member_class(method_decl, line, root_info)
                        push_body(pending, target, call, env)
                        continue
                    self._check_forward_named_target(target, line, root_info, src_path)
                    push_body(pending, target, call, env)

    def _class_is_or_derives(self, cls: Optional[ClassName], base: Optional[ClassName]) -> bool:
        """判断cls是否就是base、派生自base或实现了base（接口）。

        方法调用的裸名候选据此过滤：原先把所有同名方法（含完全无关的类）都算作
        可能被调方，一条无关方法里读async变量会让调用点提前等待、乃至把失败任务
        的异常吞进一个本不使用该变量的try（探针agExpl250B的p27/p28；见开发疑问
        记录250五）。派生/实现关系仍按"最派生者胜"保留，虚分派覆盖本模块子类的
        覆写实现。
        """
        if cls is None or base is None:
            return False
        key: tuple[str, str] = (cls.name, base.name)
        cached: Optional[bool] = self._class_relation_cache.get(key)
        if cached is not None:
            return cached
        result: bool = False
        if cls.name == base.name:
            result = True
        elif any(interface.name == base.name for interface in cls.all_interfaces):
            result = True
        else:
            seen: set[str] = {cls.name}
            parent: Optional[ClassName] = cls.parent
            while parent is not None and parent.name not in seen:
                if parent.name == base.name or \
                        any(interface.name == base.name for interface in parent.all_interfaces):
                    result = True
                    break
                seen.add(parent.name)
                parent = parent.parent
        self._class_relation_cache[key] = result
        return result

    def _symbol_in_this_module(self, sym: object) -> bool:
        """判断符号的命名空间是否就是本模块（见_call_targets的保守判定）。"""
        namespace = getattr(sym, "namespace", None)
        if namespace is None:
            return False
        return [n.name for n in namespace] == [n.name for n in self._namespace]

    def _call_targets(self, call: CallOp) -> tuple[list[Definition], bool]:
        """解析调用点可能落到的本模块定义，并给出"被调方未知"标记。

        - 具名函数/方法按C名与裸方法名查表；方法额外按裸名并集（虚分派可能落到
          本模块子类的覆写实现上，多收只会让等待更早，语义不变）；
        - 函数值/闭包调用没有静态被调方：标记未知，调用方据此保守等待全部；
        - 查到定义 → 精确下探；
        - 查不到但符号属于本模块（模板未实例化、名字拼接差异等）→ 标记未知；
        - 查不到且属于导入模块/native（读不到本模块模块级变量）→ 忽略。
        """
        targets: list[Definition] = []
        method = call._method
        func = call._func
        owners: list[object] = []
        if method is not None:
            owners.append(method)
            for target in self._callable_defs_by_name.get(method.name, []):
                if target not in targets:
                    targets.append(target)
            for target in self._methods_by_bare_name.get(method.bare_name, []):
                if target in targets:
                    continue
                target_decl = getattr(target, "_method_decl", None)
                if target_decl is None:
                    continue
                # 只保留与静态接收者类相同/派生/实现关系的类：无关类的同名方法
                # 不应算作本次调用的读取（p27/p28；见_class_is_or_derives）
                if self._class_is_or_derives(target_decl.cls, method.cls):
                    targets.append(target)
        if func is not None:
            owners.append(func)
            for target in self._callable_defs_by_name.get(func.name, []):
                if target not in targets:
                    targets.append(target)
        if len(targets) > 0:
            return targets, False
        if len(owners) == 0:
            return [], True
        for owner in owners:
            if self._symbol_in_this_module(owner):
                return [], True
        return [], False

    def _transitive_reads(self, definition: Definition) -> tuple[set[VariableName], bool]:
        """计算定义在模块初始化期（含被调方内部）读取的变量集合。

        直接读取取module_init_used_variables（类静态属性/默认参数）与SqDef的
        used_variables（函数体读取的模块级变量）；再沿两处表达式/语句里的调用点
        下探（开发疑问记录250二.8："应当包含间接读取"，把模块想象成函数体）。
        返回值第二项为"存在无法解析的被调方"，调用方据此对该语句保守地等待
        全部待等待变量（函数值/闭包调用的目标运行期才确定）。
        """
        cached = self._transitive_reads_cache.get(id(definition))
        if cached is not None:
            return cached
        reads: set[VariableName] = set()
        unknown: bool = False
        visited: set[tuple[int, bool]] = set()
        # is_root区分"本定义自己的模块初始化文本"与"被调方"：根定义只求值其
        # module_init表达式（静态属性/默认形参），函数体要等到被调用才执行；
        # 被调方（根语句/根表达式里的调用点下探到）才把函数体读取计入。
        stack: list[tuple[Definition, bool]] = [(definition, True)]
        while len(stack) > 0:
            current, is_root = stack.pop()
            visit_key: tuple[int, bool] = (id(current), is_root)
            if visit_key in visited:
                continue
            visited.add(visit_key)
            roots: list[object] = []
            if isinstance(current, ConstDef):
                define_stmt: Optional[Statement] = current.define_stmt
                if define_stmt is not None:
                    roots.append(define_stmt)
            else:
                reads |= current.module_init_used_variables
                if isinstance(current, SqDef) and not is_root:
                    reads |= current.used_variables
                    body = getattr(current, "_body", None)
                    if body is not None:
                        roots.append(body)
                roots.extend(current.module_init_expressions)
            for root in roots:
                for call in _iter_compiling_items(root):
                    targets, call_unknown = self._call_targets(call)
                    if call_unknown:
                        unknown = True
                    for target in targets:
                        stack.append((target, False))
        result = (reads, unknown)
        self._transitive_reads_cache[id(definition)] = result
        return result

    def _statement_transitive_reads(self, root: object) -> tuple[set[VariableName], bool]:
        """计算一段语句子树（try体/子句）在模块初始化期读取的变量集合。

        与_transitive_reads同一套调用图下探，只是根是任意语句/表达式而非定义：
        直接读取由调用方用used_variables另行判断，这里只负责"被调方内部读取"；
        返回值第二项为"该段含无法解析的被调方"（保守地在段起点等待全部变量）。
        """
        reads: set[VariableName] = set()
        unknown: bool = False
        visited: set[int] = set()
        pending_defs: list[Definition] = []

        def scan(node: object) -> None:
            nonlocal unknown
            for call in _iter_compiling_items(node):
                targets, call_unknown = self._call_targets(call)
                if call_unknown:
                    unknown = True
                pending_defs.extend(targets)

        scan(root)
        while len(pending_defs) > 0:
            current = pending_defs.pop()
            if id(current) in visited:
                continue
            visited.add(id(current))
            reads |= current.module_init_used_variables
            node_roots: list[object] = []
            if isinstance(current, ConstDef):
                define_stmt: Optional[Statement] = current.define_stmt
                if define_stmt is not None:
                    node_roots.append(define_stmt)
            elif isinstance(current, SqDef):
                reads |= current.used_variables
                body = getattr(current, "_body", None)
                if body is not None:
                    node_roots.append(body)
                node_roots.extend(current.module_init_expressions)
            for node_root in node_roots:
                scan(node_root)
        return reads, unknown

    def _place_try_indirect_waits(self, try_stmt: TryStmt, var: VariableName,
                                  make_wait: Callable[[], Statement]) -> bool:
        """把间接读取的等待放进try各段的首个可能使用之前（54.txt二.2+二.8）。

        模块级语句调用函数、函数体内部读取模块级async变量时，语句树里没有
        "使用该变量的语句"可供place_listener_wait定位。逐段按源码顺序扫描
        子语句：第一条**间接读取**该变量（或含无法解析的被调方）的子语句之前
        插入等待；遇到**直接使用**该变量的子语句则停止（定位由
        place_listener_wait负责，它插在该子语句内的首次使用处）。这样等待点
        仍在该try体/子句内、且不早于先于它的`throw`等语句，与该段直接使用时
        的"首次使用处"时序一致。

        :return: 是否插入了至少一条等待。
        """
        segments: list[object] = [try_stmt._try_stmt]
        for except_stmt in try_stmt._except_stmt:
            if except_stmt._stmt is not None:
                segments.append(except_stmt._stmt)
        if try_stmt._finally_stmt is not None and try_stmt._finally_stmt._stmt is not None:
            segments.append(try_stmt._finally_stmt._stmt)
        placed: bool = False
        for segment in segments:
            statements = getattr(segment, "_stmt", None)
            if statements is None:
                continue
            for index, child in enumerate(list(statements)):
                if getattr(child, "_is_generated", False):
                    continue
                if var in child.used_variables:
                    # 直接使用：place_listener_wait已在段内首次使用处放置
                    break
                reads, unknown = self._statement_transitive_reads(child)
                if not unknown and var not in reads:
                    continue
                if isinstance(child, TryStmt):
                    # 内层try自己承载这次间接读取：把等待放进它的对应段，
                    # 使内层try的catch接住任务异常（与直接使用时"最内层try捕获"
                    # 同一口径；p33_nested_try_indirect）
                    if self._place_try_indirect_waits(child, var, make_wait):
                        placed = True
                        break
                segment.insert_wait_before(index, make_wait)
                placed = True
                break
        return placed

    def _late_instance_wait_text(self, inst: Definition) -> str:
        """为泛型实例的延迟初始化文本生成前置等待（开发疑问记录250二.1）。

        这段文本在Project不动点迭代里追加到模块初始化末尾（extra body），此时
        已无"模块级语句之间"可插等待；实例的静态属性/默认值若读取模块级async
        变量，等待须紧挨在文本之前。按声明顺序输出，整体以"模块初始化尚未失败"
        为条件（与末尾兜底等待同一口径，249二.7）。已经等待过的监听器（首次
        使用处或先前实例的延迟文本）不再重复等待。
        """
        if len(self._module_async_listeners) == 0:
            return ""
        reads, unknown = self._transitive_reads(inst)
        reads |= inst.module_init_used_variables
        read_names: set[str] = {v.name for v in reads}
        if unknown:
            # 无法解析的被调方可能读取任一尚未等待的模块级async变量
            read_names |= set(self._module_async_listeners.keys())
        entries: list[tuple[str, list[str], list[str], list[str]]] = []
        for name, (listener, restores, releases, successes) in self._module_async_listeners.items():
            if name not in read_names:
                continue
            if listener in self._module_waited_listeners:
                continue
            self._module_waited_listeners.add(listener)
            entries.append((listener, restores, releases, successes))
        if len(entries) == 0:
            return ""
        return module_async_wait_text(entries, guard_with_exc=True)

    def _module_wait_stmt(self, listener: str, restores: list[str],
                          releases: list[str], successes: list[str]) -> CStmt:
        """为模块级语句内部（try体/子句）生成一条等待语句（开发疑问记录250二.2）。"""
        wait_stmt = CStmt(VIOLA_INIT, self._symbol_table, self._var_states)
        wait_stmt._is_generated = True
        wait_stmt.set_text(module_async_wait_text([(listener, restores, releases, successes)]))
        return wait_stmt

    def _insert_module_async_waits(self) -> None:
        """把模块级async变量的等待插到它的首次使用语句之前（开发疑问记录249二.1）。

        52二.1原先把全部模块级监听器的等待放在模块初始化的最后，因而同一模块
        中"async声明之后、初始化末尾之前"的模块级语句读到的是0。用户答复改为
        "首次使用处等待"：与函数体内的口径一致，等待发生在**使用该变量的第一条
        模块级语句执行之前**。250轮按答复补两处：
          - 模块级语句本身是try时，等待用TryStmt.place_listener_wait放进它首次
            使用所在的try体/catch/finally体（54.txt二.2："可以"），取回的任务
            异常因而能被该try捕获；语句内的if/elif/else分支同样下探
            （56.txt二.1："可以"），各分支体在首次使用处等待；放进条件性区域
            时不消费待等待表，其后的语句各自再等待（守卫使重复等待为空操作），
            模块末尾的兜底等待照旧；
          - "使用"包含被调方内部的间接读取（54.txt二.8）：按本模块函数/方法
            的调用图求传递闭包；函数值/闭包调用等无法解析的被调方保守地等待
            全部待等待变量。

        遍历_global_stmt（已包含泛型实例的初始化语句；它们的插入位置不影响
        ConstDef之间的相对顺序），维护"已声明、尚未等待"的变量表：
          - 先按声明顺序为"本语句读取的待等待变量"生成等待语句，插在本语句前；
            同一监听器（多返回值声明）只等一次，等待时一并复制全部返回值；
          - 再把本语句新建的监听器登记进待等待表（声明语句自身不算使用）。
        等待文本与模块末尾的兜底等待共用module_async_wait_text。
        """
        if len(self._module_async_listeners) == 0:
            # 本模块没有模块级async声明：没有待等待对象，既不必做调用图分析，
            # 也没有等待可插（try体/块内的async声明由块自身的机制处理）
            self._module_waited_listeners = set()
            return
        pending: dict[VariableName, tuple[str, list[str], list[str], list[str]]] = {}
        waited: set[str] = set()
        result: list[CStmt] = []
        for stmt in self._global_stmt:
            definitions: list[Definition] = self._global_stmt_defs.get(id(stmt), [])
            if len(definitions) > 0:
                used_variables: set[VariableName] = set()
                unknown_callee: bool = False
                for definition in definitions:
                    # 类静态属性/默认值、函数默认参数的初始化文本也在模块初始化
                    # 期求值（开发疑问记录249五·D2/D3）：它们的读取同样要先等待。
                    # 250起一并计入被调方内部的间接读取（54.txt二.8）。
                    used_variables |= definition.module_init_used_variables
                    reads, unknown = self._transitive_reads(definition)
                    used_variables |= reads
                    unknown_callee = unknown_callee or unknown
                restore_listeners: dict[str, list[str]] = {}
                release_listeners: dict[str, list[str]] = {}
                success_listeners: dict[str, list[str]] = {}
                new_listeners: dict[VariableName, str] = {}
                for definition in definitions:
                    if not isinstance(definition, ConstDef):
                        continue
                    define_stmt: Optional[Statement] = definition.define_stmt
                    if define_stmt is None:
                        continue
                    used_variables |= set(define_stmt.used_variables)
                    restore_listeners.update(dict(define_stmt.restore_listeners))
                    release_listeners.update(dict(define_stmt.release_listeners))
                    success_listeners.update(dict(define_stmt.success_listeners))
                    for var, listener in define_stmt.new_listeners.items():
                        new_listeners[var] = listener
                if unknown_callee and len(pending) > 0:
                    # 无法解析的被调方可能读取任一已声明的模块级async变量：
                    # 保守地全部等待（等待点仍然先于该语句，语义不变）
                    used_variables |= set(pending.keys())
                # 本语句自己能否承载等待：单条模块级语句内的try/if等（见下方
                # place_listener_wait）。原先只认顶层try，if里的try仍把等待放在
                # 整条if之前，内层catch捕不到任务异常（56.txt二.1的答复"可以改"；
                # 函数体同步下探，见statement.IfStmt.place_listener_wait）
                # 只有"体内含语句块"的语句能承载等待（try及其子句、if分支）；
                # 普通语句的等待由下方兜底放在它之前，且**不重渲染**它的文本
                # （global_init_text每次调用都重新渲染语句，普通声明重渲染会
                # 再走一遍按需物化，没必要）
                placement_definition: Optional[ConstDef] = None
                if len(definitions) == 1 and isinstance(definitions[0], ConstDef) \
                        and isinstance(definitions[0].define_stmt, (TryStmt, CondStmt)):
                    placement_definition = definitions[0]
                placement_touched: bool = False
                emitted_listeners: list[str] = []
                consumed_listeners: list[str] = []
                # 按pending的插入顺序遍历（而不是遍历used_variables集合）：生成的
                # 等待语句顺序必须与源码中变量的声明顺序一致，集合的迭代顺序会
                # 随对象哈希（地址）变化（与开发疑问记录117同一理由）
                for var, (listener, restores, releases, successes) in pending.items():
                    if var not in used_variables or listener in emitted_listeners:
                        continue
                    if placement_definition is not None:
                        # 放进本语句内首次使用所在的try体/子句（54.txt二.2），
                        # 或if/elif/else各分支体内（56.txt二.1）：任务异常因而
                        # 由包围该使用的try捕获，与函数体内的首次使用定位一致
                        define_stmt: Statement = placement_definition.define_stmt
                        make_wait = lambda l=listener, r=restores, rl=releases, \
                            sc=successes: self._module_wait_stmt(l, r, rl, sc)
                        placement_touched = True
                        placed: bool = define_stmt.place_listener_wait(var, make_wait)
                        # 间接读取（语句树里没有直接使用语句）在其所在段的起点等待
                        indirect_placed: bool = False
                        if isinstance(define_stmt, TryStmt):
                            indirect_placed = self._place_try_indirect_waits(
                                define_stmt, var, make_wait)
                        if placed or indirect_placed:
                            # 条件性区域可能不执行：不消费，后续语句各自再等待
                            emitted_listeners.append(listener)
                            continue
                    emitted_listeners.append(listener)
                    consumed_listeners.append(listener)
                    result.append(self._generated_global_stmt(
                        module_async_wait_text([(listener, restores, releases, successes)])))
                    waited.add(listener)
                if placement_touched:
                    # 等待语句已插进语句的AST：该语句的C文本按新树重渲染
                    # （ConstDef.global_init_text渲染define_stmt.text）。
                    # 放进条件性区域时不消费pending，其后的语句与兜底等待照旧。
                    stmt.set_text(placement_definition.global_init_text)
                if len(consumed_listeners) > 0:
                    for var in [v for v, (l, _, _, _) in pending.items() if l in consumed_listeners]:
                        del pending[var]
                for var, listener in new_listeners.items():
                    pending[var] = (listener, restore_listeners.get(listener, []),
                                    release_listeners.get(listener, []),
                                    success_listeners.get(listener, []))
            result.append(stmt)
        self._global_stmt = result
        self._module_waited_listeners = waited

    def get_main_func(self) -> Definition:
        """获取源文件中的主函数定义。"""
        results = list(filter(lambda x: x.is_main, self._definitions))
        if len(results) == 1:
            return results[0]
        elif len(results) == 0:
            raise InternalCompilerException(f"SourceFile {self._src_path} has no main function", self._src_info)
        else:
            raise InternalCompilerException(f"SourceFile {self._src_path} has more than one main function", self._src_info)

    def optimize(self) -> "SourceFile":
        """优化源文件中的所有定义和实例。"""
        for i, d in enumerate(self._definitions):
            self._definitions[i] = d.optimize()
        for i, d in enumerate(self._instances):
            self._instances[i] = d.optimize()
        return self

    @property
    def src_path(self) -> str:
        """获取源文件路径。"""
        return self._src_path

    @property
    def symbol_table(self) -> SymbolTable:
        """获取本模块编译时所用的符号表（含它自己定义的类与导入来的类）。"""
        return self._symbol_table

    def write(self) -> None:
        """将源文件写入磁盘，生成 .c 和 .h 文件。"""
        if not self._is_finished:
            raise InternalCompilerException(f"SourceFile {self._src_path} is not finished", self._src_info)
        instance_sources: list[str] = [x.source for x in self._instances]
        # 收集定义文本须用字节码循环而非map/filter：经C层的回调在整条递归下降
        # 路径上一直占着C栈帧，每层语句块消耗数kB，上千层即耗尽CPython的C栈预算
        # 而抛RecursionError（见开发疑问记录213）
        outer_texts: list[str] = []
        for definition in self._definitions + self._instances:
            text: Optional[str] = definition.outer_text
            if text is not None:
                outer_texts.append(text)
        sources: list[str] = instance_sources + [x.source for x in self._definitions]
        # 绑定到"本模块模块级cpart块里以 static 定义的C函数"的Viola函数（见
        # 开发疑问记录247五·D9）：头文件不再输出它的同步原型。C里"先非static
        # 声明、后static定义"是链接属性冲突（error: static declaration ...
        # follows non-static declaration）；static定义本身在文件作用域、先于
        # 各函数定义出现（见上方 code_text 的 outer_texts），本模块调用点无需
        # 原型。$async原型照旧（与本模块的同步static定义不冲突）。跨模块使用
        # static函数本身不可链接：导入方会按缺少原型报C错误（限制保持）。
        static_bound_names: set[str] = set()
        for text in outer_texts:
            # 手写扫描等价于原先的re（\bstatic\b[^;{}]*?\b(标识符)\s*\(，见
            # text_utils.iter_cpart_static_function_names的等价性说明）
            for name in iter_cpart_static_function_names(text):
                static_bound_names.add(name)
        if len(static_bound_names) > 0:
            for definition in self._definitions + self._instances:
                if not getattr(definition, "_is_native", False):
                    continue
                decl = getattr(definition, "_decl", None)
                if getattr(decl, "name", None) in static_bound_names:
                    try:
                        definition._suppress_sync_header_decl = True
                    except AttributeError:
                        pass
        # 按被引用的类型补齐本模块各类的导入条件：必须在取header文本之前完成
        # （见_apply_nested_type_guards与开发疑问记录226二.8）
        self._apply_nested_type_guards()
        headers: list[str] = [x.header for x in self._definitions + self._instances]
        # 元组与数组类型的结构体定义（带include guard，确定性文本，可安全地出现在所有模块头文件中）
        # 数组在前：元组成员可能引用数组类型
        own_classes: set[str] = {
            d.decl.name for d in self._definitions + self._instances if isinstance(d, ClassDef)
        }
        forward_decls: list[str] = [
            line for name in sorted(own_classes | type_def_class_names())
            for line in class_forward_decl_text(name)
        ]
        # 依赖顺序：数组 -> 同步函数指针 -> 元组（成员可能引用同步函数指针） -> 异步函数指针（引用元组）。
        # 顺序由type_def_texts()统一保证确定且被引用者在前（见开发疑问记录117）
        type_defs: list[str] = forward_decls + SymbolTable.type_def_texts()
        if not os.path.exists(os.path.dirname(self._dst_code_path)):
            os.makedirs(os.path.dirname(self._dst_code_path), exist_ok=True)
        # 实例的代码在本模块生成、而它的类型实参是别的模块的类时，那个类的完整
        # 定义（结构体定义与其方法声明）在它自己模块的头文件里，而本模块与那个
        # 模块之间没有import关系（循环import是编译错误）：按"该模块被import *"
        # 补上#include（见开发疑问记录216缺陷4）。类的完整定义与其方法声明都在
        # 该头文件的import条件之内（见ClassDef.header_no_wrap），故一并定义
        # $__all__宏；只写进.c——类与元组/数组的成员都是指针，头文件里只需前向
        # 声明，故头文件之间的包含关系不因此改变
        extra_includes: str = "".join(map(
            lambda ns: f"#define _VIOLA_IMPORT_{'$'.join(ns)}$__all__ 1\n"
                       f"#include \"{'/'.join(ns)}.vla.h\"\n",
            self._symbol_table.instance_type_arg_module_namespaces()))
        code_text: str = DIAGNOSTIC_SUPPRESSION_COMMENT_TEXT + DIAGNOSTIC_SUPPRESSION_BEGIN_TEXT \
            + f"#define _VIOLA_IMPORT_{'$'.join(map(lambda x: x.name, self._namespace))}$__all__ 1\n" \
            + f"#include \"{os.path.basename(self._dst_header_path)}\"\n" \
            + extra_includes + "\n" \
            + SYS_STAT_TIME_UNDEF_TEXT \
            + "\n".join(outer_texts) + "\n" \
            + SYS_STAT_TIME_UNDEF_TEXT \
            + "\n\n".join(sources)
        with open(self._dst_code_path, "w", encoding=COMPILER_PARAMS["encoding"]) as f:
            # 调试标记的占位名按本编译单元统一重编号（见开发疑问记录123）
            # 结尾补换行：C99要求源文件以换行结束（-pedantic下缺结尾换行报
            # -Wnewline-eof）
            f.write(renumber_marks(code_text) + "\n")
        with open(self._dst_header_path, "w", encoding=COMPILER_PARAMS["encoding"]) as f:
            # 头文件同样加抑制块：它被.c包含，也可能被单独编译诊断。
            # 末尾以END闭合：包含它的.c里，cpart的pop必须pop到命令行给的状态
            # （而不是本头文件留下的"抑制"），见DIAGNOSTIC_SUPPRESSION_BEGIN_TEXT
            f.write(DIAGNOSTIC_SUPPRESSION_COMMENT_TEXT + DIAGNOSTIC_SUPPRESSION_BEGIN_TEXT
                    + "\n\n".join(type_defs + headers) + "\n" + DIAGNOSTIC_SUPPRESSION_END_TEXT + "\n")

    def _apply_nested_type_guards(self) -> None:
        """按"被引用的类型"给本模块各类补导入条件（见开发疑问记录226二.8）。

        问题：本模块的类X用它自己的另一个类D作成员（或方法签名中的类型）时，
        D的结构体定义与X的在同一个头文件里、但按**各自的**按名导入宏分别守卫。
        别的模块只写`from X所在模块 import X`时只定义了X的导入宏，D的块被宏屏蔽
        ——只拿到前置声明，`x.d.field`在C阶段报"incomplete definition of type
        'D'"（原先要额外写一行`import <模块名>;`才编得过）。

        修法：把"引用者X被按名导入"这一条件也挂到D的守卫上（见ClassDef.header的
        extra_guard_conditions与import_guard_name）。引用关系取**同一模块内**的类
        即可覆盖全部形状：
          - 跨模块的引用无需处理——引用者X所在模块必须import D（前端要求），
            而那个import语句生成的宏（`#define _VIOLA_IMPORT_<D的模块>$D 1`
            ＋`#include`）就在X所在模块的头文件里，任何让X的定义可见的编译单元
            都已把它定义好，D的定义随之可见；
          - 同一模块内的引用没有这样的import语句，正是本方法要补的缺口。
        关系取**传递闭包**：`from m import A`时，A的成员类型B的成员类型C的布局
        也可能被访问到（`a.b.c.field`），故C的守卫要挂上A的导入宏。

        引用集合按"类的全部成员（含继承来的）与方法签名的形参/返回值"取：这几种
        类型都会被生成的C代码解引用——成员访问要看布局，形参/返回值/临时量的
        释放与持有要读写`->$refCount`（见_collect_class_type_names）。

        只把条件挂到按导入宏守卫的类上（见ClassDef.uses_import_guard）：原生绑定类
        与泛型实例类的头文件块无条件输出，export类直接暴露，都不需要也不能补。
        同理，**本模块没有**引用者的类不会被挂上任何条件，其产物与原先逐字节一致。
        """
        own: dict[str, ClassDef] = {}
        for definition in self._definitions + self._instances:
            if isinstance(definition, ClassDef) and definition.uses_import_guard:
                own[definition.decl.name] = definition
        if len(own) == 0:
            return
        # 本模块内的引用边：引用者C名 -> 被引用的本模块类C名
        refs: dict[str, set[str]] = {}
        for name, class_def in own.items():
            found: list[ClassName] = []
            for prop in class_def.decl.ordered_properties:
                _collect_class_type_names(prop.type, found)
            for method in class_def.decl.methods.values():
                _collect_class_type_names(method.type, found)
            refs[name] = {c.name for c in found if c.name != name and c.name in own}
        # 传递闭包（迭代式，避免深继承链上的递归）：引用可达的类都要随引用者一起输出
        reach: dict[str, set[str]] = {}
        for name in own:
            seen: set[str] = set()
            pending: list[str] = list(refs[name])
            while pending:
                current: str = pending.pop()
                if current in seen:
                    continue
                seen.add(current)
                pending.extend(refs[current])
            reach[name] = seen
        conditions: dict[str, set[str]] = {name: set() for name in own}
        for referrer in sorted(own):
            for referenced in reach[referrer]:
                if referenced == referrer:
                    # 经其它类绕回来的自引用（如A的成员是B、B的成员是A）：条件
                    # 是"A的导入宏"，与守卫的第一项重复，不必再列
                    continue
                conditions[referenced].add(own[referrer].import_guard_name)
        for name, class_def in own.items():
            # 排序使同一输入的产物确定（集合的迭代顺序取决于哈希）
            class_def.set_extra_guard_conditions(sorted(conditions[name]))

    def refresh_generic_instances(self) -> bool:
        """合并其他模块发起的泛型实例化请求，补充实例。

        返回本轮是否新增了实例。实例化过程中可能产生新的实例化请求
        （泛型函数体调用其他泛型函数），因此调用方需迭代至不动点。
        已实例化的(泛型定义, 类型实参)对缓存于_refreshed_instances，
        避免不动点迭代的每一轮都重建全部已知实例（实例化包含完整的
        深拷贝与代码生成，代价较高）。
        """
        if not hasattr(self, "_generic_defs"):
            return False
        # 用实例的C函数名去重（SqDef无decl属性，取内部_decl）
        def inst_name(inst: Definition) -> str:
            if hasattr(inst, "decl") and getattr(inst, "decl", None) is not None:
                return inst.decl.name
            return getattr(getattr(inst, "_decl", None), "name", "")
        known: set[str] = {inst_name(inst) for inst in self._instances}
        changed: bool = False
        for g in self._generic_defs:
            decl = getattr(g, "_decl", None) if getattr(g, "_decl", None) is not None else getattr(g, "decl", None)
            type_args_list: list[tuple[TypeName, ...]] = self._symbol_table.get_all_to_instantiate_symbols(
                self._src_info, decl)
            for t in type_args_list:
                cache_key = (id(g), tuple(x.name for x in t))
                if cache_key in self._refreshed_instances:
                    continue
                self._refreshed_instances.add(cache_key)
                if hasattr(g, "instantiation_full"):
                    inst = g.instantiation_full(t)
                else:
                    # 泛型类（ClassDef）：instantiation(t)按类型实参实例化
                    inst = g.instantiation(t)
                name: str = inst_name(inst)
                if name != "" and name in known:
                    continue
                self._instances.append(inst)
                if name != "":
                    known.add(name)
                changed = True
                # 新实例的函数/方法同样登记进调用表：本模块模块级语句可能已经
                # 调用它们，间接读取分析要能解析到（开发疑问记录250二.8）
                if isinstance(inst, ClassDef):
                    for method in inst._methods.values():
                        self._register_callable(method)
                elif isinstance(inst, SqDef):
                    self._register_callable(inst)
                inst_init: Optional[str] = inst.global_init_text
                if inst_init:
                    # 延迟初始化文本读取模块级async变量时，等待要前置到这段文本
                    # 之前（开发疑问记录250二.1：这些文本在finish之后才产生，
                    # 没有"语句之间"可插；以模块初始化尚未失败为条件，与末尾
                    # 兜底等待同一口径——249二.7）
                    late_wait: str = self._late_instance_wait_text(inst)
                    inst_stmt = CStmt(VIOLA_INIT, self._symbol_table, self._var_states)
                    # 编译器生成的全局初始化语句（见开发疑问记录209）
                    inst_stmt._is_generated = True
                    inst_stmt.add_text(inst_init)
                    self._global_stmt.append(inst_stmt)
                    # __global__在finish时已生成，此处追加的实例初始化文本必须
                    # 同时补进它：实例的C定义（含$$vtable/$$vfunc）生成在定义它的
                    # 模块里，而初始化入口只有__global__一处，不补就永远不执行，
                    # 该实例的虚函数表保持全NULL，调用其方法时按$vfunc分派会解引用
                    # 空指针（实测runtime_test_project在跨模块泛型实例上崩溃，
                    # 见开发疑问记录197一.5）
                    global_def: Optional[GlobalDef] = next(
                        (d for d in self._definitions if isinstance(d, GlobalDef)), None)
                    if global_def is not None:
                        # 类的$$vtable初始化必须插到函数体开头（模块级语句可以直接
                        # 构造该实例并调用其方法，而按$vfunc分派要求虚函数表已就绪，
                        # 见开发疑问记录219五与add_front_body_text）；静态属性与
                        # 函数默认值的初始化仍在末尾
                        vtable_init: str = getattr(inst, "vtable_init_text", "")
                        statics_init: str = getattr(inst, "statics_init_text", "")
                        if vtable_init != "":
                            global_def.add_front_body_text(vtable_init)
                        if statics_init != "":
                            if late_wait != "":
                                # 等待只前置到静态属性/默认值初始化，不包进
                                # vtable初始化（它不读模块级变量，且先于模块级
                                # 语句执行，等待放那里会过早阻塞）
                                global_def.add_extra_body_text(late_wait + "\n" + statics_init)
                            else:
                                global_def.add_extra_body_text(statics_init)
                        if vtable_init == "" and statics_init == "":
                            # 非类实例（泛型函数等）：整段文本按原样追加
                            global_def.add_extra_body_text(
                                inst_init if late_wait == "" else late_wait + "\n" + inst_init)
        return changed

    def _initialize_all_symbols(self) -> None:
        """初始化所有泛型符号的实例化。"""
        generics: list[Definition] = list(filter(lambda x: x.is_generic, self._definitions))
        self._generic_defs = generics
        self._definitions = list(filter(lambda x: not x.is_generic, self._definitions))
        for g in generics:
            # 泛型定义自身的全局初始化文本（虚函数表与静态属性）移除：其C定义不会
            # 生成，实例的全局初始化文本在实例化时重新收集。移除的**位置**要记住：
            # 实例的初始化文本插回该处（见下），使泛型类的静态属性与虚函数表在
            # 源码顺序上求值——与普通类一致（普通类的初始化文本由add_def加在类
            # 声明处）。若整段追加在末尾，模块级语句读泛型实例的静态属性会读到
            # 零值（`Holder::<int>.kind`在模块级给0，见开发疑问记录219五）。
            g_init: Optional[str] = g.global_init_text
            index: int = -1
            if g_init:
                # 收集子语句文本须用字节码循环而非map/filter：经C层的回调在递归
                # 下降路径上占着C栈帧（见开发疑问记录213）
                remaining_stmts: list[Statement] = []
                for i, global_stmt in enumerate(self._global_stmt):
                    if global_stmt._inner_text != g_init:
                        remaining_stmts.append(global_stmt)
                    elif index < 0:
                        index = len(remaining_stmts)
                self._global_stmt = remaining_stmts
            inst_stmts: list[CStmt] = []
            for inst in g.instantiation_full_all():
                self._instances.append(inst)
                inst_init: Optional[str] = inst.global_init_text
                if inst_init:
                    if getattr(inst, "vtable_init_text", None) is not None:
                        # 类的实例（虚函数表+静态属性）：插回模板声明处
                        inst_stmt: CStmt = self._generated_global_stmt(inst_init)
                        inst_stmts.append(inst_stmt)
                    else:
                        # 泛型函数的实例（默认值参数的初始化）：同样插回模板声明处
                        # （250起；原先追加在模块初始化末尾）。非泛型函数的默认值
                        # 初始化文本就在其声明位置（add_def），泛型实例放在末尾使
                        # "声明之后、初始化末尾之前"的模块级调用读到0（控制探针
                        # agExpl250A/p25：同步模块变量同样读到0）——对齐声明位置的
                        # 口径，与普通函数一致。声明之前的模块级调用仍读到0
                        # （与普通函数同一限制，见55.txt）。
                        inst_stmt = self._generated_global_stmt(inst_init)
                        inst_stmts.append(inst_stmt)
                    # 实例的初始化文本在模块初始化期求值，其静态属性/默认值可能
                    # 读取模块级async变量：登记定义，使_insert_module_async_waits
                    # 把等待插到这段文本之前（开发疑问记录250二.1；改前这些
                    # 生成的CStmt不在映射表里，读到的仍是0）。
                    self._global_stmt_defs.setdefault(id(inst_stmt), []).append(inst)
            if len(inst_stmts) > 0:
                if index < 0:
                    # 模板的初始化文本不在本列表里（如模板来自别的模块）：
                    # 插到最前，保证虚函数表在任何使用之前就绪
                    index = 0
                self._global_stmt[index:index] = inst_stmts

    def _generated_global_stmt(self, text: str) -> CStmt:
        """把编译器生成的全局初始化文本包成一条语句（见开发疑问记录209）。"""
        stmt = CStmt(VIOLA_INIT, self._symbol_table, self._var_states)
        stmt._is_generated = True
        stmt.add_text(text)
        return stmt


class ImportDef(FromImportDef):
    """模块导入定义，封装 import 语句。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, root_path: str, module_path: str,
                 implicit: bool = False, visibility: Optional[str] = None) -> None:
        """
        初始化 import 导入定义。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param root_path: 项目根路径。
        :param module_path: 模块路径。
        :param implicit: 是否是编译器注入的隐式导入（见FromImportDef与
            开发疑问记录230二.3）：隐式导入不登记源码可见性。
        :param visibility: 导入可见性（"public"/"protected"，0.2见283轮；None=
            默认public。protected声明"该导入对本模块之外不可见"）。
        """
        super().__init__(src_info, symbol_table, root_path, module_path, ["__module__"], implicit,
                         visibility)

    @property
    def outer_text(self) -> Optional[str]:
        """导入定义没有外层代码文本。"""
        return None

    @property
    def source(self) -> str:
        """获取 import 语句的源代码文本。"""
        return f"// import {self._module_path}"


class _MainFile:
    """主入口文件，生成 C 语言的 main 函数。"""

    def __init__(self, src_info: SourceInfo, output_path: str) -> None:
        """
        初始化主入口文件。
        :param src_info: 源代码信息。
        :param output_path: 输出目录路径。
        """
        self._src_info: SourceInfo = src_info
        self._dst_path: str = os.path.join(output_path, "__main__.c")
        self._global_calls: list[str] = []
        # 以$__all__引入的模块头文件（见add_global_call）
        self._module_includes: list[str] = []
        # 模块间的导入依赖（键/值都是`$`连接的模块名），由Project收集后经
        # set_module_dependencies传入；用于按依赖拓扑序生成$__global__调用
        self._module_deps: dict[str, list[str]] = {}
        self._entry_call: str = ""
        self._entry_module: str = ""
        self._entry_include: str = ""
        self._text: str = ""

    def add_global_call(self, namespace: list[NamespaceName]) -> None:
        """添加一个全局初始化函数的调用。"""
        module_name: str = "$".join(list(map(lambda x: x.name, namespace)))
        call_name: str = module_name + "$__global__(listener);"
        if call_name in self._global_calls:
            # 同一模块可能既被登记为跳过（跳过判断在取文件锁之前做出）又被实际
            # 编译（另一线程在等待期间完成了编译）：此时不得重复调用全局初始化
            return
        self._global_calls.append(call_name)
        # 本文件为各模块生成元组/数组的实现并调用各模块的$__global__，需要这些
        # 模块头文件中的完整声明：入口模块的头文件只按其自身的导入形式引入其他
        # 模块（如from...import只定义单个符号的导入宏），其中的类与$__global__
        # 声明可能未输出，调用成为隐式声明（gcc仅告警，clang/C99报错）
        self._module_includes.append(".".join(map(lambda x: x.name, namespace)))

    def set_module_dependencies(self, dependencies: dict[str, list[str]]) -> None:
        """登记模块间的导入依赖（键/值都是`$`连接的模块名，见Project收集处）。

        $__global__的调用顺序必须满足"被导入模块先初始化"：原先按名称排序生成
        调用，等于按模块名字典序初始化，模块级代码可能读到依赖模块尚未初始化的
        全局变量（静默零值），或经尚未填入的虚函数表分派而崩溃（空指针）。
        依赖由Project从各模块的命令流/导入缓存/定义表收集后传入，见
        Project._collect_module_dependencies。值是**按import书写顺序**排列的
        依赖表（去重、保留首次出现），供深度优先遍历确定同级模块的顺序
        （开发疑问记录248二.2的答复"可以"）。
        """
        self._module_deps = dependencies

    def _ordered_global_calls(self) -> list[str]:
        """按CPython的导入语义返回$__global__调用顺序（开发疑问记录248二.2）。

        口径：CPython的import是"按import语句顺序深度优先、被导入者先完成
        初始化"——先执行入口的第一条import，其依赖闭包全部初始化完才继续下一条。
        对应的展平顺序即"依赖在前、同级按import语句顺序"的后序DFS：
        `main: import a; import b;`（a又import c）得到 c, a, b, main。

        原先按依赖图的Kahn拓扑排序、同层按**模块名**排序：互不依赖的同级模块
        的初始化顺序与import语句无关（`import b; import a;`仍先初始化a），
        两份源码只是调换import顺序就得到不同的初始化副作用次序。现按依赖表
        的书写顺序做DFS后序，同一模块内按import语句出现顺序访问。依赖表来自
        命令流（保留书写顺序）与导入表的兜底，不含任何按集合迭代的顺序，
        故-j取任何值产物都一致。

        依赖成环时正常已由循环导入检查先行报错；这里用in-progress集合兜底
        （不丢调用、不无限循环）。入口模块的模块级语句在CPython语义里最后执行
        （全部导入完成之后），故置于末尾；未从入口可达的模块按名称补充在
        入口之前。
        """
        suffix: str = "$__global__(listener);"
        call_by_module: dict[str, str] = {}
        for call in self._global_calls:
            if call.endswith(suffix):
                call_by_module[call[:-len(suffix)]] = call
            else:
                call_by_module[call] = call
        deps: dict[str, list[str]] = {}
        for module_name in call_by_module:
            # 依赖里未登记（未编译/未跳过）的模块不参与排序：它们不会出现在
            # __main__.c的调用表中
            deps[module_name] = [dependency for dependency in self._module_deps.get(module_name, [])
                                 if dependency in call_by_module and dependency != module_name]
        order: list[str] = []
        visited: set[str] = set()
        visiting: set[str] = set()

        def visit(module_name: str) -> None:
            if module_name in visited or module_name in visiting:
                return
            visiting.add(module_name)
            for dependency in deps.get(module_name, []):
                visit(dependency)
            visiting.discard(module_name)
            visited.add(module_name)
            order.append(module_name)

        if self._entry_module in call_by_module:
            visit(self._entry_module)
        for module_name in sorted(call_by_module):
            visit(module_name)
        if self._entry_module in order:
            order.remove(self._entry_module)
            order.append(self._entry_module)
        return [call_by_module[module_name] for module_name in order]

    def finish(self) -> None:
        """完成主入口文件的生成，组装 argv 处理、运行库定义和 main 函数体。"""
        if self._entry_call == "":
            raise InternalCompilerException("Entry point is not set", self._src_info)
        # noinspection PyTypeChecker
        argv_array_type: TypeName = ArrayTypeName(self._src_info, StringTypeName)
        argv_setting_text: list[str] = [
            f"{argv_array_type.c_calling_name} argvArray = ({argv_array_type.c_calling_name})viola$malloc(sizeof({argv_array_type.c_alloc_name}));",
            "argvArray->$refCount = 1;",
            "argvArray->$parent = NULL;",
            # 偏移16的运行期类型信息（见开发疑问记录216）：本数组是string[]
            # （运行库自建的数组类型，常量定义在runtime.c）
            f"argvArray->$$vtable = (viola$lang$ptr)"
            f"{runtime_type_tag_expression(argv_array_type, None)};",
            "argvArray->size = argc;",
            "argvArray->data = (viola$lang$string **)viola$mallocArray(argc > 0 ? argc : 1, sizeof(viola$lang$string *));",
            "for (int i = 0; i < argc; i++) {",
            f"\targvArray->data[i] = {argv_array_type.c_alloc_name}$decode(argv[i], "
            f"\"{COMPILER_PARAMS['runtime-argvEncoding']}\");",
            "}"
        ]
        # 运行库类型定义与数组方法实现（元组/数组按类型生成，仅此一个编译单元）
        # 类型定义可能引用各模块的类，先生成这些类的前置声明
        fwd_decls: list[str] = [
            line for name in sorted(type_def_class_names())
            for line in class_forward_decl_text(name)
        ]
        runtime_defs: list[str] = fwd_decls + SymbolTable.type_def_texts() + \
            SymbolTable.tuple_type_impl_texts() + SymbolTable.array_type_impl_texts() + \
            SymbolTable.type_tag_impl_texts()
        main_body: list[str] = [
            # 向"无读者的管道/已断开的套接字"写入时，POSIX默认发SIGPIPE、进程被直接
            # 杀死（默认动作），Windows没有该信号（写调用以EPIPE失败）。本语言的
            # 写入失败语义是"抛可捕获的语言异常"（见开发疑问记录212二.17与213），
            # 故启动时忽略SIGPIPE，让写调用按错误返回、交给运行库上报。Windows上
            # 没有SIGPIPE，`#ifdef`跳过（见开发疑问记录213五.6：WSL上io模板
            # 实测rc=-13=SIGPIPE，忽略后与Windows同形）。
            "#ifdef SIGPIPE",
            "signal(SIGPIPE, SIG_IGN);",
            "#endif",
            "viola$threads$Listener *listener = (viola$threads$Listener *)viola$malloc(sizeof(viola$threads$Listener));",
            "viola$threads$initListener(listener, 0);",
            *argv_setting_text,
            # 全局初始化调用按导入依赖的拓扑序生成（同层按名称排序）：被导入模块
            # 先初始化，入口模块最后；依赖图与登记顺序无关，故main函数体不随
            # 并行编译的调度变化（见开发疑问记录117与_ordered_global_calls）。
            # 每个调用都带"槽位为空"守卫（开发疑问记录248的探索缺陷：模块初始化
            # 期未捕获的异常原先不阻止后续模块初始化与入口main执行——main在
            # 零值全局变量上照常运行，CPython则导入失败即中止）。被catch捕获的
            # 模块级异常在catch入口已清空槽位，不会误跳过。
            *(f"if (listener->exception == NULL) {{ {call} }}"
              for call in self._ordered_global_calls()),
            f"if (listener->exception == NULL) {{ {self._entry_call} }}",
            # 取回入口函数未捕获的异常并报告：异步任务抛出的异常由等待方取回后
            # 交给catch块，被catch捕获者不再报告（"异常被处理"指最终被catch块
            # 捕获，见开发疑问记录197一.4）；未被捕获者此前无人报告（原先只有
            # 异步包装体往stderr打印，且已被catch者也照样打印，同一异常被报告
            # 两次）。
            # 入口用waitListenerKeep：**不释放**listener，下面的reportUncaught还要
            # 拿它做异常析构的虚分派（见开发疑问记录261五·D261-1：原先入口用
            # waitListener，它返回前已free掉listener，报告路径上的what()/析构体
            # 实际在已释放的块上读写——ASan每次未捕获异常退出都报heap-use-after-free，
            # 自第235轮起预存在）。报告完成后由freeListener释放。
            "viola$lang$exception$Exception *$$uncaught = viola$threads$waitListenerKeep(listener);",
            # 退出码：顶层未捕获异常使进程以1（C的EXIT_FAILURE，见stdlib.h的惯例）
            # 退出，其余为0（见开发疑问记录197二.8）
            "int $$exitCode = 0;",
            "if ($$uncaught != NULL) {",
            # 报告与释放都交给运行库的报告点（声明见threads.h）：它把消息写成
            # 一行"viola: <消息>"到stderr，并释放交出的那份持有（含what()给返回
            # 槽位新记的那一份，见lang/exception.c）。原先这里是自己拼的：
            # perror既无前缀也无换行——多条未捕获异常的消息挤在同一行上，也与
            # 运行库其它诊断的`viola: `前缀不一致；同一形态现在由
            # reportPendingExceptions的兜底路径共用（见开发疑问记录220二.7）。
            # 报告后$$uncaught已被释放，故置NULL（避免后续路径再碰它）。
            "\tviola$threads$reportUncaught($$uncaught, listener);",
            "\t$$uncaught = NULL;",
            "\t$$exitCode = 1;",
            "}",
            # 从未被等待的监听器中的任务异常在此报告（兜底，见开发疑问记录197二.9）
            "viola$threads$reportPendingExceptions();",
            # 入口监听器的释放：waitListenerKeep把它留到了报告路径完成之后
            # （见开发疑问记录261五·D261-1）。waitListenerKeep已注销登记，
            # 这里只free；此后的清理（argv数组释放）沿用listener=NULL。
            "viola$threads$freeListener(listener);",
            # 释放入口帧自建的argv数组（见开发疑问记录223二.11）：它与其data数组、
            # 每个元素的解码字符串都是入口在C堆上建的（见上面的argv_setting_text），
            # 原先到进程结束都不释放——正常退出每进程固定泄漏2条/48B、未捕获异常
            # 退出4条/184B（WSL+LSan实测，见开发疑问记录222一.33），每进程固定量、
            # 非增长型，但让"没有任何异步调用的helloworld"在ASan/LSan下也报泄漏。
            # 释放走数组自己的析构入口（与生成代码释放局部数组变量同一路径）：
            # 它按引用计数决定是否真的释放，元素按引用计数归还——用户代码若另持有
            # 该数组或某个argv字符串（引用计数>1），这里只是归还入口自己那一份持有，
            # 不会提前释放别人的。listener传NULL：入口监听器已由上面的
            # freeListener释放，而数组析构只把它转发给元素的析构入口
            # （string的析构不使用listener）。
            # 放在reportPendingExceptions之后、"return"之前：报告兜底可能执行用户
            # 析构体，其中若访问argv（持有引用）也不会被这次释放影响。
            "if (viola$lang$refcount_dec(&argvArray->$refCount) == 0) {",
            # 函数名用c_alloc_name（数组结构体名，如 viola$lang$string$$array）：
            # c_calling_name带结尾的` *`，那是变量的书写类型、不能拼函数名
            f"\t{argv_array_type.c_alloc_name}$__del__$_0(argvArray, NULL);",
            "}",
            "return $$exitCode;"
        ]
        # 各模块头文件以$__all__引入（按名称排序，使输出与调度无关）：
        # 本文件为各模块生成元组/数组的实现并调用各模块的$__global__，需要这些
        # 模块头文件中的完整声明（入口模块的头文件只按其自身的导入形式引入其他
        # 模块，其中的类与$__global__声明可能未输出，调用会变成隐式声明）
        module_includes_text: str = "\n".join(
            f"#define _VIOLA_IMPORT_{name.replace('.', '$')}$__all__ 1\n"
            f"#include \"{name.replace('.', '/')}.vla.h\""
            for name in sorted(set(self._module_includes)))
        # 系统头文件（各模块头文件里的`import cpart <...>;`）之后、生成代码之前
        # 取消struct stat时间戳的同名宏（见SYS_STAT_TIME_UNDEF_TEXT）：本文件不含
        # 用户cpart文本，故只需一份
        text = module_includes_text + "\n\n" + SYS_STAT_TIME_UNDEF_TEXT + \
            "\n".join(runtime_defs) + \
            "\n\nint main(int argc, char **argv) {\n" + \
            "\n".join(list(map(lambda x: f"\t{x}", main_body))) + "\n}"
        # 抑制块置于文件最前：本文件同样只含生成代码（各模块的元组/数组实现、
        # 各模块$__global__的调用、main函数体），抑制的三类噪声与其它生成单元
        # 相同（见DIAGNOSTIC_SUPPRESSION_BEGIN_TEXT）。本文件不含cpart文本，
        # 故无需END闭合
        self._text = DIAGNOSTIC_SUPPRESSION_COMMENT_TEXT + DIAGNOSTIC_SUPPRESSION_BEGIN_TEXT \
            + f"{self._entry_include}\n\n{text}"

    def set_entry(self, namespace: list[NamespaceName]) -> None:
        """设置程序入口点（main 函数调用）。"""
        entry = "$".join(list(map(lambda x: x.name, namespace)))
        call_name: str = entry + "$main$_0(listener);"
        self._entry_call = call_name
        # 入口模块的$__global__须排在全部被导入模块之后（见_ordered_global_calls）
        self._entry_module = entry
        # __main__.c还会调用各模块的$__global__（含入口模块自身），故除入口函数外
        # 还要按$__module__引入该模块的头文件：否则入口模块的$__global__声明不会
        # 输出，调用成为隐式声明（gcc仅告警，clang/C99视为错误，见开发疑问记录197）
        self._entry_include = f"#define _VIOLA_IMPORT_{entry}$main 1\n" \
                              f"#define _VIOLA_IMPORT_{entry}$__module__ 1\n" \
                              f"#include \"{entry}.vla.h\""

    def write(self) -> None:
        """将主入口文件写入磁盘。"""
        if self._text == "":
            raise InternalCompilerException("Main file is not finished", self._src_info)
        with open(self._dst_path, "w", encoding=COMPILER_PARAMS["encoding"]) as f:
            # 主入口也是一个编译单元，同样按本单元重编号调试标记（见开发疑问记录123）；
            # 结尾补换行（C99要求，见SourceFile.write）
            f.write(renumber_marks(self._text) + "\n")


class Project:
    """项目对象，管理源文件集合、编译输出和主入口文件。"""

    def __init__(self, root_path: str, entry_path: str, output_path: str) -> None:
        """
        初始化项目。
        :param root_path: 项目根路径。
        :param entry_path: 入口文件路径。
        :param output_path: 输出目录路径。
        """
        self._root_path: str = os.path.abspath(root_path)
        self._output_path: str = os.path.abspath(output_path)
        self._source_files: dict[str, SourceFile] = {}
        # 本趟登记的全部模块源文件（编译的与被跳过的）：既用于按依赖拓扑序生成
        # $__global__调用，也用于把导入缓存中的限定名解析回模块命名空间
        self._module_src_paths: list[str] = []
        self._module_path_keys: set[str] = set()
        self._module_dependencies: Optional[dict[str, set[str]]] = None
        self._src_info: SourceInfo = VIOLA_INIT
        self._entry_path: str = os.path.abspath(entry_path)
        self._entry_namespace: list[NamespaceName] = self._get_namespace(entry_path)
        self._main_file: _MainFile = _MainFile(self._src_info, output_path)
        self._main_file.set_entry(self._entry_namespace)
        # 生成产物的写出开关：两趟编译的第一趟（发现趟）只登记泛型实例化请求与
        # 复合类型、据此定出实例C名序号，不写出.c/.h（见开发疑问记录200一.2）
        self._write_outputs: bool = True

    def set_write_outputs(self, enabled: bool) -> None:
        """设置本次运行是否写出生成产物（不写出时仍完成全部编译与登记）。"""
        self._write_outputs = enabled

    @property
    def write_outputs_enabled(self) -> bool:
        """获取本次运行是否写出生成产物。"""
        return self._write_outputs

    def add_source_file(self, source_file: SourceFile) -> None:
        """添加一个源文件到项目中。

        同一个源文件可能被多个导入方触发重复编译（并发任务竞争），
        重复添加时直接忽略。
        """
        if source_file.src_path in self._source_files:
            return
        self._source_files[source_file.src_path] = source_file
        self._register_module_src_path(source_file.src_path)
        self._main_file.add_global_call(self._get_namespace(source_file.src_path))

    def add_skipped_module(self, src_path: str) -> None:
        """登记一个被跳过的模块（目标头文件已是最新而未重新编译）。

        跳过的模块同样要进入主入口文件的全局初始化调用与头文件引入：__main__.c
        每次编译都重新生成，若只登记真正编译过的模块，它便不再包含被跳过模块的
        头文件与$__global__调用，模块级初始化（静态属性、虚函数表）不会执行
        （实测第二次不带--clear-cache的编译即如此，见开发疑问记录200二.7）。
        被跳过的模块同样要登记进依赖图：它的导入关系从缓存中的命令流/导入表
        恢复（见_collect_module_dependencies），否则依赖拓扑序会在增量编译时
        退化。
        """
        self._register_module_src_path(src_path)
        self._main_file.add_global_call(self._get_namespace(src_path))

    def _check_entry_function(self) -> None:
        """校验入口模块的main（见开发疑问记录223二.15）：入口必须是`sq main() -> ()`。

        入口调用由set_entry拼成`<入口命名空间>$main$_0(listener)`，而`fn`的函数体
        只保留返回值计算所需的语句——`fn main()`的体会被整条丢空，程序编译链接运行、
        退出码0、什么都不做（原先只有一条UnreachableWarning）。此处与"入口调用只传
        listener"一起校验：带形参/返回槽的入口同样只会在C编译器处报参数个数不符。

        判据取**入口模块**的定义（前端按文件独立解析、不知道哪个文件是入口，只能按
        "任何模块里的模块级fn main"近似，会误伤库里恰好叫main的辅助函数）。被跳过的
        模块不进_source_files（见add_skipped_module），增量编译命中解析缓存时本检查
        不跑；缓存版本已随本轮递增，实际会重建。

        入口缺失同样要拒绝（269-D5，见开发疑问记录74.txt五）：入口文件里一个main
        都没有时，顶层语句被编进模块初始化（__global__），而__main__.c仍照常拼出
        `<入口命名空间>$main$_0(listener)`——该函数不存在，原先直到C编译才报
        implicit declaration/undefined reference。改前本检查直接放行。
        """
        entry_file: Optional[SourceFile] = self._source_files.get(self._entry_path)
        if entry_file is None:
            return
        found_main: bool = False
        for item in entry_file.definitions:
            if not item.is_main:
                continue
            found_main = True
            if isinstance(item, FnDef):
                raise CompilerException(
                    "The function main must be a \"sq\" function, not \"fn\": main is the program "
                    "entry point, and an \"fn\" body keeps only the statements needed for its "
                    "return value, so a program whose entry is \"fn main()\" would do nothing at "
                    "all. Write \"sq main() -> () {\" instead.", item.src_info)
            entry_type: FunctionTypeName = item.type
            if len(entry_type.args) > 0 or len(entry_type.returns) > 0:
                raise CompilerException(
                    "The entry point main must take no parameters and have no return values "
                    "(write \"sq main() -> () {\").", item.src_info)
        if not found_main:
            # 282.txt三.6的裁定"可以"：main被装饰（`@dec fn/sq main`）时入口是
            # "函数值变量"而非函数，装饰后的名字没有is_main定义——本检查的
            # 既有报文只说"main未定义"，看不出真实原因。入口文件里恰好有一条
            # 声明名字为main的模块级变量时（装饰降露的形态），给出定向报文
            # （非入口模块里恰好叫main的辅助变量不受影响：判据只看入口文件）。
            # 模块级变量的raw_name带本模块命名空间前缀（如"main.main"），判名取
            # 最后一段
            for item in entry_file.definitions:
                stmt = getattr(item, "define_stmt", None)
                if not isinstance(stmt, DeclStmt):
                    continue
                if any(var.raw_name.rsplit(".", 1)[-1] == "main"
                       for var in stmt.variables_states):
                    raise CompilerException(
                        "The entry point main is a function value variable, not a function: "
                        "a decorated main (\"@... main\") is a module-level variable of "
                        "function type, so the generated entry call would reference a "
                        "function that does not exist. Remove the decorator and write "
                        "\"sq main() -> () { ... }\".", stmt.src_info)
                if isinstance(item, ConstDef) and \
                        isinstance(item.define_stmt, DeclStmt) and \
                        any(var.raw_name == "main" for var in item.define_stmt.variables_states):
                    raise CompilerException(
                        "The entry point main is a function value variable, not a function: "
                        "a decorated main (\"@... main\") is a module-level variable of "
                        "function type, so the generated entry call would reference a "
                        "function that does not exist. Remove the decorator and write "
                        "\"sq main() -> () { ... }\".", item.define_stmt.src_info)
            raise CompilerException(
                "The entry point main is not defined: the entry file has no "
                "\"sq main() -> ()\", so the generated entry call would reference a "
                "function that does not exist (write \"sq main() -> () { ... }\" and "
                "put the statements to run inside it).", entry_file.src_info)

    def finish(self) -> None:
        """完成项目构建，完成主入口文件的生成。"""
        # 入口函数的形状校验（见开发疑问记录223二.15）：入口必须是`sq main() -> ()`
        self._check_entry_function()
        # 按源文件路径排序遍历：字典的插入顺序取决于并行编译的线程交错，
        # 而泛型实例的C名序号按“谁先请求谁先编号”分配，遍历顺序不同会使
        # 同一实例得到不同的C名，进而使生成产物随调度变化（见开发疑问记录117）
        source_files: list[SourceFile] = [self._source_files[k] for k in sorted(self._source_files)]
        # 全部模块编译完成后，合并各模块发起的泛型实例化请求并重写输出。
        # 实例化可能产生新的实例化请求（泛型函数体调用其他泛型函数，
        # 请求注册可能晚于被调泛型的快照），迭代至不动点后再统一写出。
        for _ in range(64):
            changed: bool = False
            for source_file in source_files:
                # 刷新期间登记的复合类型归属被刷新的模块：实例化会在本模块的
                # 上下文里构造类型（如字段T[]在实例化后成为int[]），这些类型
                # 由本模块的注册记录负责恢复（见开发疑问记录200二.7）
                symbol.begin_module_registration(self._cache_path_of(source_file.src_path))
                try:
                    if source_file.refresh_generic_instances():
                        changed = True
                finally:
                    symbol.end_module_registration()
            if not changed:
                break
        # 登记本趟各模块定义的类与它们自己声明的虚方法（跨模块"方法被重写"判据用，
        # 见开发疑问记录212二.1）：必须在泛型实例化成形之后、写出之前——注册记录里
        # 的类登记行（K|/O|）由下面的flush_module_record取出，故本循环在前
        for source_file in source_files:
            symbol.register_class_facts(self._cache_path_of(source_file.src_path),
                                        self._get_namespace(source_file.src_path),
                                        source_file.symbol_table)
        for source_file in source_files:
            if self._write_outputs:
                source_file.write()
                # 模块的注册记录与产物一同写出（见开发疑问记录200二.7）
                symbol.flush_module_record(self._cache_path_of(source_file.src_path), source_file.src_path)
        # 结算：本趟新出现的事实可能让某些模块的本次产物失效，把它们标记为必须
        # 重编译并报告需要第二趟（见开发疑问记录212二.1）
        symbol.finish_class_facts_pass()
        # 按导入依赖拓扑序生成$__global__调用（见_MainFile._ordered_global_calls）：
        # 依赖要从每个模块（含被跳过的模块）的缓存命令流/导入表与定义表恢复
        self._main_file.set_module_dependencies(self._collect_module_dependencies())
        self._main_file.finish()

    def _cache_path_of(self, src_path: str) -> str:
        """获取源文件的缓存路径（不含后缀），供登记归属与注册记录使用。"""
        return get_cache_path(self._root_path, src_path)

    def _register_module_src_path(self, src_path: str) -> None:
        """登记本趟要初始化的模块源文件（编译的与被跳过的，按绝对路径去重）。

        登记内容与编译调度无关：模块集合由导入闭包决定，顺序只用于
        _collect_module_dependencies的遍历，产物顺序由依赖拓扑排序决定。
        """
        absolute: str = os.path.abspath(src_path)
        key: str = os.path.normcase(absolute)
        if key in self._module_path_keys:
            return
        self._module_path_keys.add(key)
        self._module_src_paths.append(absolute)
        # 新模块可能在finish之后才登记（并发竞争下的"跳过又被编译"路径）：
        # 让已收集的依赖图失效，下次finish重新收集
        self._module_dependencies = None

    @staticmethod
    def _module_namespace_pair(names: list[NamespaceName]) -> tuple[str, str]:
        """返回（点分命名空间，`$`连接命名空间）。"""
        return ".".join([name.name for name in names]), "$".join([name.name for name in names])

    @staticmethod
    def _resolve_dot_module(module_path: str, importer_dot: str,
                            known_dots: set[str]) -> Optional[str]:
        """把命令流/导入表里写下的模块路径解析为已登记模块的点分命名空间。

        - 完整模块路径（`import viola.io;`、`from a.b import *;`）直接命中；
        - 以点开头的相对导入按导入方所在目录上溯（与FromImportDef的口径一致）；
        - 其余按"模块.符号"逐级截短（.vlaimports的值是限定名，如`b.BASE`）。
        解析不到时返回None（未登记的模块不参与初始化顺序）。
        """
        path: str = module_path.strip()
        if path == "":
            return None
        if path in known_dots:
            return path
        leading: int = len(path) - len(path.lstrip("."))
        rest: str = path.lstrip(".")
        if leading > 0 and rest != "":
            importer_parts: list[str] = importer_dot.split(".")
            keep: int = len(importer_parts) - leading
            if keep >= 0:
                candidate: str = ".".join(importer_parts[:keep] + [rest])
                if candidate in known_dots:
                    return candidate
        parts: list[str] = path.split(".")
        while len(parts) > 1:
            parts.pop()
            candidate = ".".join(parts)
            if candidate in known_dots:
                return candidate
        return None

    def _collect_module_dependencies(self) -> dict[str, list[str]]:
        """收集各模块的导入依赖（`$`连接的模块名 -> 依赖模块名列表）。

        $__global__必须"被导入模块先初始化"（CPython的import语义）；依赖从三处
        合并，全部只依赖磁盘上已有的缓存/定义，不改变编译调度：
        1. 缓存命令流（.vlacmd）里的`MAKE DEF IMPORT/FROM_IMPORT`：编译过的与
           被跳过的模块都有，且包含编译器注入的隐式导入（异常族/函数值）；
        2. 导入表（.vlaimports）的限定名：按已登记模块命名空间逐级截短匹配
           （`import b;`即使未引用任何b符号，命令流仍给出依赖；导入表是兜底，
           也覆盖缓存命令流不可读的极端情况）；
        3. 本趟编译的SourceFile定义表里的导入定义：命令流与导入表都不可读时
           的兜底。
        列表按**import语句的书写顺序**排列、去重且保留首次出现（开发疑问记录
        248二.2）：同级模块的初始化顺序取它，不再按模块名排序。命令流本身即
        源码顺序；导入表/定义表只在命令流不可读时提供顺序。
        依赖图只保留本趟登记的模块：未登记的模块不会出现在__main__.c调用表里。
        """
        if self._module_dependencies is not None:
            return self._module_dependencies
        dot_by_key: dict[str, str] = {}
        dollar_by_key: dict[str, str] = {}
        dollar_by_dot: dict[str, str] = {}
        for src_path in self._module_src_paths:
            dot, dollar = self._module_namespace_pair(self._get_namespace(src_path))
            key: str = os.path.normcase(os.path.abspath(src_path))
            dot_by_key[key] = dot
            dollar_by_key[key] = dollar
            dollar_by_dot[dot] = dollar
        known_dots: set[str] = set(dollar_by_dot)
        source_by_key: dict[str, SourceFile] = {}
        for src_path, source_file in self._source_files.items():
            source_by_key[os.path.normcase(os.path.abspath(src_path))] = source_file
        result: dict[str, list[str]] = {}
        for src_path in self._module_src_paths:
            key: str = os.path.normcase(os.path.abspath(src_path))
            self_name: str = dollar_by_key[key]
            self_dot: str = dot_by_key[key]
            dependencies: list[str] = []

            def add_dependency(name: str) -> None:
                """按首次出现顺序登记依赖（见本方法docstring）。"""
                if name != self_name and name not in dependencies:
                    dependencies.append(name)

            cache_base: str = self._cache_path_of(src_path)
            command_lines: Optional[list[str]] = read_lines_or_none(
                cache_base + COMMAND_POSTFIX, COMPILER_PARAMS["encoding"])
            if command_lines is not None:
                for line in command_lines:
                    stripped: str = line.lstrip(" \t")
                    if not stripped.startswith("MAKE DEF "):
                        continue
                    parts: list[str] = stripped.split()
                    if len(parts) < 4 or parts[2] not in ("IMPORT", "FROM_IMPORT"):
                        continue
                    dependency_dot: Optional[str] = self._resolve_dot_module(
                        parts[3], self_dot, known_dots)
                    if dependency_dot is not None:
                        add_dependency(dollar_by_dot[dependency_dot])
            import_map: Optional[dict[str, str]] = read_import_cache(
                cache_base + IMPORTS_POSTFIX, cache_base + SYMBOL_TABLE_POSTFIX)
            if import_map is not None:
                for value in import_map.values():
                    dependency_dot = self._resolve_dot_module(value, self_dot, known_dots)
                    if dependency_dot is not None:
                        add_dependency(dollar_by_dot[dependency_dot])
            source_file: Optional[SourceFile] = source_by_key.get(key)
            if source_file is not None:
                for item in source_file.definitions:
                    if not isinstance(item, FromImportDef):
                        continue
                    imported_src_path: Optional[str] = item.imported_src_path
                    if imported_src_path is None:
                        continue
                    imported_key: str = os.path.normcase(os.path.abspath(imported_src_path))
                    imported_name: Optional[str] = dollar_by_key.get(imported_key)
                    if imported_name is not None and imported_name != self_name:
                        add_dependency(imported_name)
            result[self_name] = dependencies
        self._module_dependencies = result
        return result

    @property
    def output_path(self) -> str:
        """获取项目输出路径。"""
        return self._output_path

    @property
    def root_path(self) -> str:
        """获取项目根路径。"""
        return self._root_path

    def write(self) -> None:
        """将所有生成的文件写入磁盘。"""
        self._main_file.write()

    def _get_namespace(self, src_path: str) -> list[NamespaceName]:
        """根据源文件路径获取对应的命名空间列表。"""
        rel: str = os.path.relpath(src_path[:-4], self._root_path)
        if rel.startswith(".."):
            # 工作区之外的模块（如运行库viola_libs）：相对VIOLA_HOME计算命名空间
            if "VIOLA_HOME" in os.environ:
                for lib_root in os.environ["VIOLA_HOME"].split(";" if os.name == "nt" else ":"):
                    lib_root = lib_root.strip()
                    if lib_root == "":
                        continue
                    try:
                        rel_in_lib: str = os.path.relpath(src_path[:-4], lib_root)
                    except ValueError:
                        continue
                    if not rel_in_lib.startswith(".."):
                        rel = rel_in_lib
                        break
        return list(map(lambda x: NamespaceName(x), rel.split(os.sep)))
