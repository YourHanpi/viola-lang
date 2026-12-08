# -*- coding: utf-8 -*-
from .compiling_item import CompilingItem
from .expression import UnpackExpr, VariableRef, Expression, CallOp, AttrOp, ClassRef, TypeRef, \
    TAIL_RECURSIVE_CLEANUP_SUFFIX, _substitute_enter, float_int_convert_text, \
    ArrayRef, convert_array_argument, IntegerLiteral, runtime_exception_ctor_text, \
    NULL_VALUE_ERROR_FUNC, BracketsOp, ConditionalOp, DeferredOverloadRef
from .statement import Statement, BlockStmt, DeclStmt, AssignStmt, FnBlockStmt, CStmt, TryStmt, CatchStmt, OpStmt, \
    FinallyStmt, CondStmt, IfStmt, _CondKw, \
    ReturnStmt, STACK_B_POP_FUNC, STACK_B_PUSH_FUNC, CleanupBlock, THIS_OBJ_NAME, SUPER_NEW_SUFFIX, \
    MEMBER_THIS_NAME, FUNCTION_CLEANUP_LABEL, TempHoistContext, FunctionScopeNames, CastOp, \
    retain_text, _c_part_texts_in_block, _mentioned_in_c_part, _written_in_c_part, _is_generated_stmt, \
    suppress_body_jump_marks, statement_may_throw, _resolve_deferred_value_overloads, \
    STACK_A_SIZE_FUNC, STACK_A_POP_FUNC, TAIL_DEPTH_VAR, FRAME_DEPTH_VAR, _contains_c_identifier, \
    LISTENER_WAIT_FUNC
from .symbol import FunctionName, VariableName, LocalVariableName, VariableState, TupleTypeName, NamespaceName, \
    ClassName, MethodName, FUNCTION_T, FUNCTION_ASYNC_PTR_T, FUNCTION_SYNC_PTR_T, TypeName, EXCEPTION_T_NAME, \
    ArrayTypeName, AutoTypeName, DeferredTypeName, \
    RAISE_EXC_FUNC, \
    EnumName, GlobalVariableName, GenericArgument, GenericMethodMarker, \
    StringTypeName, PropertyVariableName, SymbolTable, VariableStateTable, FunctionTypeName, Object, LISTENER_T, \
    Modifier, \
    VIOLA_IO, VOID_PTR, release_text, class_type_def_guard_prefix, class_type_def_suffix, \
    function_arg_types_setting_text, destructor_name, strip_trailing_overload_suffix, label_text, \
    runtime_type_tag_expression, sync_exc_text, type_holds_object, mangle_c_keyword, mangle_bare_c_name, \
    OWNER_THREAD_FIELD_NAME, is_owner_tracked_class, may_have_tracked_dynamic_type, \
    source_file_literal, c_string_literal, display_type_name, C_LIBRARY_FUNCTION_NAMES
from . import symbol as symbol_module
from utils import CompilerException, SourceInfo, InternalCompilerException
from utils.text_utils import sanitize_c_identifier

from abc import ABC, abstractmethod
from copy import copy, deepcopy
import functools
import os
from typing import Optional


def _template_instantiation(f):
    """把SqDef的实例化入口包进"模板代码实例化"作用域（见symbol.template_instantiation_scope）。

    作用域内的类型解析不把"未展开的泛型实例壳"就地补齐（见.ai_changes/0.1/240五/D1）：
    模板代码里的类型引用只是提及，补齐会让更深一层的方法体再要求再深一层。
    """

    @functools.wraps(f)
    def wrapper(*args, **kwargs):
        with symbol_module.template_instantiation_scope():
            return f(*args, **kwargs)

    return wrapper

TYPE_INFO_T: str = "viola$dynamic$ClassTypeInfo"
# 取"当前线程身份令牌"的运行库入口（见.ai_changes/0.1/258二·1的答复与
# threads.h的viola$threads$currentThreadToken）：wrapper/unsafe类实例在构造时
# 把令牌写进$ownerThread，方法入口比较它与当前线程的令牌（见
# symbol.is_owner_tracked_class与SqDef._ownership_guard_text）。
THREAD_TOKEN_FUNC: str = "viola$threads$currentThreadToken"
# 类型信息基类型：ClassTypeInfo的公共前缀（见runtime.h）。
# $parent与接口条目的$interface字段在运行库中的声明类型是基类型指针，
# 而取地址得到的是ClassTypeInfo指针，故生成侧补显式转换（与runtime.c的做法一致，
# 见.ai_changes/0.1/205六）
BASE_TYPE_INFO_T: str = "viola$dynamic$TypeInfo"
# 接口条目类型（见runtime.h与.ai_changes/0.1/170(c)）
INTERFACE_ENTRY_T: str = "viola$dynamic$InterfaceEntry"
# 虚方法槽位类型（同步实现与异步包装各一个函数指针，见.ai_changes/0.1/161）
VFUNC_SLOT_T: str = "viola$dynamic$VFuncSlot"
# 引用计数字段与其原子类型：结构体布局中的$refCount以系统原子变量表示
# （见runtime.h"原子引用计数"与versions_dev_plan_zh.md"漏洞修复"）
REFCOUNT_FIELD_NAME: str = "$refCount"
REFCOUNT_T: str = "viola$lang$atomic_uint32"
# 递减引用计数并返回递减后的值（一次原子操作，见runtime.h）
REFCOUNT_DEC_FUNC: str = "viola$lang$refcount_dec"


def _wrapper_layout_asserts(cls: ClassName, properties: list) -> list[str]:
    """为wrapper类生成结构体布局的编译期断言（见.ai_changes/0.1/197二.6）。

    wrapper类的结构体定义有两份——运行库头文件runtime.h与编译器生成的头文件
    （见.ai_changes/0.1/113），二者靠同一个include guard二选一：谁先被包含就以谁
    为准。字段不同步（如运行库改了字段而.vla声明未同步）时不会有任何报错，
    而是按错误的偏移读写。下面按.vla声明逐字段断言"该成员存在且C类型与声明
    一致"，并断言相邻字段的声明顺序与C结构体一致，使不同步在编译期即失败。

    仅对wrapper类生成：其余类的结构体定义由编译器自己产出，断言恒真。
    这些断言是调试设施（见.ai_changes/0.1/197二.6），不想要时可以删除本函数调用。
    """
    if not cls.is_wrapper:
        return []
    fields: list[tuple[str, str]] = []
    for prop in properties:
        if prop.is_static:
            continue
        # $refCount在C结构体中是原子类型（见runtime.h"原子引用计数"）；断言里的
        # 字段名要与结构体定义一致，用c_self_name（见.ai_changes/0.1/209二.7）
        field_type: str = REFCOUNT_T if prop.self_name == REFCOUNT_FIELD_NAME else \
            prop.type.c_calling_name
        fields.append((prop.c_self_name, field_type))
    if len(fields) == 0:
        return []
    guard: str = f"_VIOLA_LAYOUT_CHECK_{cls.name}"
    result: list[str] = [
        f"#ifndef {guard}",
        f"#define {guard}",
    ]
    message_c_name: str = cls.name.replace('"', "")
    for index, (name, field_type) in enumerate(fields):
        result.append(c99_static_assert(
            f"viola$layout$check$field$type${message_c_name}${index}",
            f"sizeof((({cls.name} *)0)->{name}) == sizeof({field_type})"))
    for index, ((first, _), (second, _)) in enumerate(zip(fields, fields[1:])):
        result.append(c99_static_assert(
            f"viola$layout$check$field$order${message_c_name}${index}",
            f"offsetof({cls.name}, {first}) < offsetof({cls.name}, {second})"))
    result.append("#endif")
    return result


def rename_define_text(self_name: str, name: str) -> str:
    """生成"源码名 -> C名"的宏映射文本（恒在前面补一条`#undef`）。

    这类映射是C层的名字对应：`cpart`里按源码名书写的标识符由它在预处理阶段
    替换为带模块/类前缀的C名。同一个名字在一个编译单元里出现多条映射是正常的
    ——不同类可以有同名方法（各模块的`__del__$_0`、`__new__$_0$_0`）、不同模块
    可以有同名函数（`__global__`）、同名类或同名常量，后出现者覆盖前者。不加
    `#undef`时gcc/clang对"重定义成不同值的同名宏"报-Wmacro-redefined；被覆盖的
    也可能是系统头文件里的宏（如stdio.h的`STDIN_FILENO`与`popen`、math.h的
    `isnan`：Viola把它们映射到运行库里的同名绑定）。

    这里用`#undef`显式表达"此处就是重新定义"，而不是改变谁覆盖谁：`#undef`
    紧跟`#define`，两者之间没有其它代码，覆盖关系与原先完全一致；对未定义过的
    名字`#undef`是空操作，也不产生诊断。生成代码的可见行为不变，只是不再用
    "重定义告警"来表达一件有意为之的事（见.ai_changes/0.1/206二.9(c)）。

    类静态属性（`self_name_with_class`，形如`HasArea0.KIND0`）的映射名带点号，
    无法作C宏名：`#define A.B C`按预处理规则是"定义A为`.B C`"，把上一条
    `#define A C_A`的类名映射覆盖成坏值（任何cpart再用`A`都编译不过），
    并额外触发gcc/clang的-Wextra-tokens与-Wc99-extensions（"#undef后有多余
    记号"、"宏名后缺空白"）。这类映射本就表达不了"C层没有点号成员写法"的意图：
    cpart按`A.B`书写时，C里需要A是类型/对象名、B是独立宏，两条映射各管一半。
    故对非法宏名（只可能是带点号的这一类，全库共9条）直接不发映射：既不
    #undef也不#define，其余映射（含类名映射本身）保持原样，生成代码的可见
    行为不变（见.ai_changes/0.1/206二.9(c)）。

    **C关键字名不发映射**（第279轮）：`#define void main$void`会把C关键字
    `void`本身改写成标识符，头文件里**其后**的`void f(...)`声明全部损坏
    （实测`unknown type name 'main$void'`）。这类源名不可能有宏映射，cpart
    里引用该符号时直接写C名（如`main$void`）——与其它"宏无法两全"的场合同一
    口径（见.ai_changes/0.1/279）。
    """
    if self_name in symbol_module.C_KEYWORDS:
        return ""
    if not is_valid_macro_name(self_name):
        return ""
    return f"#undef {self_name}\n#define {self_name} {name}"


def is_valid_macro_name(text: str) -> bool:
    """判断文本是否为合法的C宏名：`[A-Za-z_$][A-Za-z0-9_$]*`。

    `$`是GCC/clang的扩展字符（生成代码的C名大量使用），故允许。手写扫描而不是
    正则：自举（用Viola自身重写编译器）时正则较难实现，用户要求编译器源码不使用
    `re`模块（见.ai_changes/0.1/229一.31）。
    """
    if text == "":
        return False
    for index, char in enumerate(text):
        if ("a" <= char <= "z") or ("A" <= char <= "Z") or char == "_" or char == "$":
            continue
        if index > 0 and "0" <= char <= "9":
            continue
        return False
    return True


def c99_static_assert(name: str, condition: str) -> str:
    """生成C99可移植的编译期断言：条件为假时声明负长度的数组类型，编译失败。

    C11的_Static_assert在C99下只是编译器的扩展（-std=c99 -pedantic即告警），
    故改用C99的写法（见.ai_changes/0.1/199二.6）。条件为假时编译器报"数组长度为
    负"，断言名（由调用方拼入被检查的内容）即出现在该报错中。
    """
    return f"typedef char {sanitize_c_identifier(name)}[({condition}) ? 1 : -1];"


# 函数入口处记下的A栈（回溯标记栈）深度与退出时的归还（见.ai_changes/0.1/207五.2）：
# 语句的调试标记在"执行前压栈、执行后弹栈"，但语句因异常而跳转时弹栈被跳过，
# 只有紧邻跳转目标的那一条被补齐（见Statement.text与块清理路径的补弹）。异常若
# 在本函数内被catch捕获（或经传播槽位跳出本函数），此后就不再经过任何补弹点：
# 每次"抛出→捕获"都在A栈上留下若干标记，长循环持续增长（探针实测每次2个、
# catch体内return的路径每次7个）。归还放在函数退出处（正常返回与异常跳转都
# 经过），采用与尾递归循环回跳清理同一手法：入口记下深度，退出时弹回该深度
# ——本函数各语句遗留的标记正好位于该深度之上，调用者与更外层的标记在其下，
# 不被触碰。
def frame_depth_record_text() -> str:
    """获取函数入口处"记下A栈深度"的语句文本。

    尾递归函数的循环回跳会重新执行head_text之后的语句，重新记下的值仍是入口
    深度（循环回跳清理已把深度弹回循环入口的TAIL_DEPTH_VAR，两者相等），
    故不影响。
    """
    return f"\tviola$lang$uint32 {FRAME_DEPTH_VAR} = {STACK_A_SIZE_FUNC}(listener->currentThreadId);"


def frame_depth_restore_text() -> str:
    """获取函数退出处"把A栈弹回入口深度"的语句文本。

    正常返回路径上各语句的弹栈已经配对，此处是空操作；异常路径上补齐被跳过的
    弹栈。放在函数退出处（$$cleanup标签之后或统一释放之后）使两条路径都经过。
    """
    return f"\twhile ({STACK_A_SIZE_FUNC}(listener->currentThreadId) > {FRAME_DEPTH_VAR})" \
           f" {{ {STACK_A_POP_FUNC}(listener->currentThreadId); }}"


def _indent_lines(text: str, level: int) -> str:
    """把多行文本整体缩进level级（每级一个制表符）。

    供以文本拼装的函数体使用（析构函数的入口函数，见DestructorDef._entry_source）：
    这些文本经语句机制渲染时由Statement._indent_text缩进，手写时不经过那一层。
    """
    return "\n".join("\t" * level + line for line in text.split("\n"))


class Definition(CompilingItem, ABC):
    """编译定义基类，表示源代码中的一个定义（函数、类、常量等）。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        """
        初始化定义对象。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        """
        super().__init__(src_info)
        self._symbol_table: SymbolTable = symbol_table

    @property
    @abstractmethod
    def global_init_text(self) -> Optional[str]:
        """获取全局初始化代码文本。"""
        pass

    @property
    @abstractmethod
    def header(self) -> str:
        """获取头文件声明文本。"""
        pass

    @property
    def module_init_used_variables(self) -> set[VariableName]:
        """获取本定义的模块初始化文本在求值时读取的变量。

        模块级async的首次使用等待（.ai_changes/0.1/249二.1）要插到**任何**在模块
        初始化期读取该变量的初始化文本之前：类静态属性、方法/函数默认参数
        （它们由本类的global_init_text在源码位置求值）都算。默认无此类求值。
        """
        return set()

    @property
    def module_init_expressions(self) -> list[Expression]:
        """获取本定义在模块初始化期求值的表达式（.ai_changes/0.1/250二.8）。

        模块级async的"间接读取"分析（SourceFile._transitive_reads）要沿这些
        表达式的调用点下探：静态属性初值、默认形参值里调用的函数/方法体读取
        模块级async变量时，等待同样要先于这段初始化文本。默认无此类表达式。
        """
        return []

    def instantiation_full_all(self) -> list["Definition"]:
        """获取此定义的所有泛型实例化结果。"""
        raise InternalCompilerException("Not implemented", self._src_info)

    @property
    @abstractmethod
    def is_finished(self) -> bool:
        """获取定义是否已完成。"""
        pass

    @property
    def is_generic(self) -> bool:
        """获取当前定义是否为泛型定义。"""
        return False

    @property
    def is_main(self) -> bool:
        """获取当前定义是否为主函数。"""
        return False

    @property
    def is_global_init(self) -> bool:
        """获取当前定义是否为模块的全局初始化函数（__global__，见GlobalDef）。

        全局初始化函数与普通sq共用函数体拼装（见SqDef._source），其差异只有
        "无返回值槽位、无尾递归、无异步包装体"以及"模块级变量不在本函数退出处
        释放"（见.ai_changes/0.1/199二.5）。
        """
        return False

    @abstractmethod
    def optimize(self) -> "Definition":
        """优化当前定义。"""
        pass

    @property
    @abstractmethod
    def outer_text(self) -> Optional[str]:
        """获取外层代码文本（如全局变量声明）。"""
        pass

    @property
    @abstractmethod
    def source(self) -> str:
        """获取源代码文本。"""
        pass

    @property
    def src_info(self) -> SourceInfo:
        return self._src_info


class ConstDef(Definition):
    """常量定义，封装了一个常量声明语句。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, namespace: list[NamespaceName]) -> None:
        """
        初始化常量定义。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param namespace: 命名空间路径。
        """
        super().__init__(src_info, symbol_table)
        self._define_stmt: Optional[Statement] = None
        self._namespace: list[NamespaceName] = namespace
        self._module_name: str = "$".join(map(lambda x: x.name, self._namespace))

    @property
    def global_init_head_text(self) -> Optional[str]:
        """获取模块级语句的临时变量声明文本（由__global__函数体开头统一输出）。

        这些声明原先随语句的初始化文本一起输出（见.ai_changes/0.1/202二.8）。模块级
        语句的异常分发是`if ($$exc) goto <语句末标签>;`——前一条语句抛出时，后续
        语句**连同其头部的C声明与置空初始化**一起被跳过；而模块级async的等待点
        渲染在函数体末尾（add_tail_body_text），要读监听器/调用结构体/返回元组
        这些局部量。声明被跳过时那些量是栈上的垃圾值：等待会解引用野指针
        （实测0xC0000005）或在未入队的监听器上死等（.ai_changes/0.1/248的探索缺陷
        F1）。故把头部声明提升到函数体开头（SourceFile.finish经add_front_body_text
        输出，位于全部模块级语句之前、异常分发之前），声明无条件执行、按NULL
        初始化；语句本身只保留求值与赋值。
        """
        if isinstance(self._define_stmt, CStmt):
            return None
        # 模块级的非声明语句（如`print("x");`）没有声明语句的value_head_text
        # （见.ai_changes/0.1/202二.8）：其临时变量声明由语句自身的head_text给出
        head_text: Optional[str] = getattr(self._define_stmt, "value_head_text", None)
        if head_text is None:
            head_text = self._define_stmt.head_text
        return head_text

    @property
    def global_init_text(self) -> str:
        """获取常量的全局初始化代码文本。

        模块级变量的存储定义写在文件作用域（见outer_text），
        此处只保留初值表达式所需的赋值语句（临时变量声明单独提升到函数体
        开头，见global_init_head_text），否则局部声明会遮蔽文件作用域的全局
        定义（见.ai_changes/0.1/167）。
        模块级`cpart { ... }`语句（C代码片段）全部插入文件作用域（见outer_text），
        没有任何初始化语句需要放进__global__。
        """
        if isinstance(self._define_stmt, CStmt):
            return ""
        # 先取一次头部声明：其计算会调用语句的_prepare_value_returns，
        # 为调用建立返回槽位等（语句文本依赖这些准备）。声明本身由
        # global_init_head_text提升到函数体开头，这里只求副作用。
        _ = self.global_init_head_text
        result: list[str] = list(filter(lambda x: x is not None, [
            self._define_stmt.global_init_text,
            self._define_stmt.text
        ]))
        return "\n".join(result)

    @property
    def define_stmt(self) -> Optional[Statement]:
        """获取常量定义封装的语句（None表示尚未SET_STMT；见SourceFile.finish的
        模块级async等待收集）。"""
        return self._define_stmt

    @property
    def is_finished(self) -> bool:
        """获取常量定义是否已完成。"""
        return self._define_stmt is not None

    def finish(self) -> None:
        """完成常量定义的构建（语句已在set_stmt时完整构建）。

        模块级语句在`finish`时就做一次常量折叠：`global_init_text`由
        `Definition.add_def`在定义完成**之后**立刻读取（早于`Project.optimize`），
        而折叠可能改变表达式的文本形态（如`[] == []`/`[].toString()`折叠为
        字面量，见.ai_changes/0.1/263）。不先折叠，渲染空数组字面量会去取不存在的
        元素类型而报`Element type not specified`。`Project.optimize`随后仍会
        再优化一次（二次折叠是幂等的）。
        """
        if self._define_stmt is None:
            raise InternalCompilerException("ConstDef has not been set with a statement.", self._src_info)
        self._define_stmt = self._define_stmt.optimize()

    @property
    def header(self) -> str:
        """获取常量在头文件中的声明文本。"""
        results: list[str] = list(map(lambda x: "\n".join([
            f"#if _VIOLA_IMPORT_{self._module_name}${x.self_name} || _VIOLA_IMPORT_{self._module_name}$__all__ || _VIOLA_IMPORT_{self._module_name}$__module__",
            f"#ifndef _VIOLA_H_{self._module_name}${x.self_name}",
            f"#define _VIOLA_H_{self._module_name}${x.self_name}",
            f"extern {x.type_name_pair_calling};",
            f"#if _VIOLA_IMPORT_{self._module_name}${x.self_name} || _VIOLA_IMPORT_{self._module_name}$__all__",
            rename_define_text(x.self_name, x.name),
            "#endif",
            "#endif",
            "#endif"
        ]), self._define_stmt.new_variables_ordered))
        return "\n\n".join(results)

    def optimize(self) -> "Definition":
        """优化常量定义。"""
        self._define_stmt = self._define_stmt.optimize()
        return self

    @property
    def outer_text(self) -> Optional[str]:
        """获取常量的外层代码文本（含模块级变量的文件作用域存储定义）。

        带初值的模块级变量在文件作用域给出存储定义：头文件中生成的是extern声明，
        若定义只写在__global__函数体内，则它只是该函数的局部变量，文件作用域上
        没有定义，链接时报undefined reference（见.ai_changes/0.1/167）。

        无初值的模块级声明生成的是C的暂定定义，与运行库中的定义按C的共同符号
        合并规则合并（如viola.os的STDIN/STDOUT_FILENO与O_*常量、viola.stat的
        S_*常量：存储与初值由运行库提供）。gcc 10起默认-fno-common、暂定定义不再
        合并，故构建命令需带-fcommon，见.ai_changes/0.1/167。
        """
        # 无初值且本模块从未赋值的模块级变量只是"声明"：其存储由其他翻译单元
        # 提供（典型情形是运行库的C实现，如viola.os的STDIN_FILENO与O_*常量、
        # viola.stat的S_*常量），生成extern声明即可，不与那份定义冲突；
        # 其余情形（有初值，或本模块给它赋过值）由本模块提供存储，生成定义
        # （见.ai_changes/0.1/168）
        # 模块级的非声明语句（如`print("x");`）没有初值、也不声明任何模块级
        # 变量：存储定义部分为空（见.ai_changes/0.1/202二.8）
        has_initial_value: bool = getattr(self._define_stmt, "has_initial_value", False)
        global_vars: list[VariableName] = [
            var for var in getattr(self._define_stmt, "new_variables_ordered", []) if var.is_global
        ] if isinstance(self._define_stmt, DeclStmt) else []
        storage_text: str = "\n".join(
            var.definition_text
            if (has_initial_value or self._symbol_table.needs_global_storage(var.name))
            else f"extern {var.type_name_pair_calling};"
            for var in global_vars)
        # 模块级`cpart { ... }`语句：C代码片段整体插入文件作用域
        # （没有模块级变量，storage_text为空，见CStmt.file_scope_text）
        stmt_outer_text: Optional[str] = self._define_stmt.file_scope_text \
            if isinstance(self._define_stmt, CStmt) else self._define_stmt.outer_text
        results: list[str] = list(filter(
            lambda x: x is not None and x.strip() != "", [storage_text, stmt_outer_text]))
        if len(results) == 0:
            return None
        return "\n".join(results)

    def set_stmt(self, stmt: Statement) -> None:
        """设置常量定义中的语句。

        模块级的`try`语句：紧随其后的catch/finally子句由后续的SET_STMT命令
        送到此处，按函数体内语句块的聚合方式附加到已设置的try语句上
        （见BlockStmt.add_stmt与_validate_try_catch_mode；模块级语句不经过
        语句块，故在此重复该判定，见.ai_changes/0.1/202二.8）。
        """
        if isinstance(stmt, CondStmt) and stmt.cond_kw != _CondKw.IF:
            if not isinstance(self._define_stmt, IfStmt):
                raise CompilerException(
                    "Elif statement and else statement should be after an if statement or elif statement.",
                    stmt.src_info)
            self._define_stmt.add_branch(stmt)
            return
        if isinstance(stmt, (CatchStmt, FinallyStmt)):
            if not isinstance(self._define_stmt, TryStmt):
                raise CompilerException(
                    "Except statement and finally statement should be after a try statement.",
                    stmt.src_info)
            if isinstance(stmt, CatchStmt):
                self._define_stmt.add_except_stmt(stmt)
            else:
                self._define_stmt.set_finally_stmt(stmt)
            return
        self._define_stmt = stmt
        self._define_stmt.set_as_const_def()
        if not isinstance(stmt, DeclStmt):
            # 模块级的非声明语句（模块级语句，见.ai_changes/0.1/202二.8）不属于任何
            # 语句块，没有块的清理标签可跳转，故移除调试标记与异常跳转
            # （与GlobalDef.add_stmt对CStmt的处理一致）
            stmt.remove_mark()
            stmt.remove_jump_mark()

    @property
    def source(self) -> str:
        """获取常量的源代码文本。"""
        rename_defines: str = "\n".join([
            rename_define_text(x.self_name, x.name)
            for x in getattr(self._define_stmt, "new_variables_ordered", [])
        ])
        return rename_defines


class SqDef(Definition):
    """函数定义，表示一个可执行的函数（含参数和函数体）。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable,
                 namespace: list[NamespaceName], name: str, arg_types: list[str],
                 decl: Optional[FunctionName] = None) -> None:
        """
        初始化函数定义。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param var_states: 变量状态表。
        :param namespace: 命名空间路径。
        :param name: 函数名。
        :param arg_types: 参数类型列表。
        :param decl: 可选的函数声明。匿名函数（闭包）没有符号表条目，
            由调用方直接提供声明，跳过符号表查找。
        """
        super().__init__(src_info, symbol_table)
        arg_types_decl: list[TypeName] = []
        # 泛型函数/泛型类方法的泛型参数：在解析参数类型前注册（如T[]需要T可用）
        generic_names: list[str] = []
        name_decl = None
        if decl is None:
            try:
                name_decl = symbol_table[name, None]
            except CompilerException:
                name_decl = None
            if name_decl is None:
                # 重载函数没有按名称的查找键：先找**形参类型与本次声明一致**的
                # 同名泛型声明。只按"第一个泛型重载"取会在多个泛型重载的
                # 泛型参数名不同时取错声明——第二个声明 `fn h::<B>(B x)` 会按
                # 第一个声明的[A]登记泛型参数，B随后报`Name B is not defined`
                # （探针agExpl251B/g08_overload_generic_names）。
                # 匹配按形参类型的末段名（命令流里的类型写法）对应比较；
                # 复合类型写法（数组/元组/泛型实参）不做猜测，留到下面的兜底。
                def _declared_args(candidate: FunctionName | MethodName) -> list[TypeName]:
                    """取候选声明的形参表（方法去掉接收者）。

                    方法的声明类型以接收者（类名）开头，而定义侧命令流里的
                    arg_types**不含**接收者；不剥掉时逐位置比较恒因长度不符而
                    失败，于是重载泛型方法的第二个声明会按第一个声明的泛型参数
                    名登记，报`Name V is not defined.`（见.ai_changes/0.1/256五·D1）。
                    """
                    declared: list[TypeName] = list(candidate.type.args)
                    if isinstance(candidate, MethodName) and not candidate.is_static:
                        declared = declared[1:]
                    return declared

                def _matches_arg_names(candidate: FunctionName | MethodName) -> bool:
                    declared_args: list[TypeName] = _declared_args(candidate)
                    if len(declared_args) != len(arg_types):
                        return False
                    for declared_type, written in zip(declared_args, arg_types):
                        if any(mark in written for mark in ("[", "::<", "(", ")", ",")):
                            return False
                        declared_name: str = getattr(declared_type, "raw_name", declared_type.name)
                        if declared_name.rsplit(".", 1)[-1] != written.rsplit(".", 1)[-1]:
                            return False
                    return True

                candidates: list[FunctionName | MethodName] = [
                    v for (k_name, _), v in symbol_table.symbols.items()
                    if k_name == name and isinstance(v, (FunctionName, MethodName))]
                for v in candidates:
                    if _matches_arg_names(v) and \
                            len(list(filter(lambda x: x != "", v.type.generic_args_str or []))) > 0:
                        name_decl = v
                        break
                if name_decl is None:
                    # 兜底：取第一个真正声明了泛型参数的同名声明。非泛型函数的
                    # 该字段是空串（"".split(" ")即[""]，generic_args_str非None），
                    # 若不加这一限制，泛型方法的自身泛型参数会因普通重载排在前面
                    # 而取不到，其形参表的U随后报"Name U is not defined"。
                    # 复合类型写法（`T[]`等）上一步不做猜测，这里优先取形参个数
                    # 与本次定义一致的候选，避免多泛型重载时取错声明
                    generic_candidates: list[FunctionName | MethodName] = [
                        v for v in candidates
                        if len(list(filter(lambda x: x != "",
                                           v.type.generic_args_str or []))) > 0]
                    for v in generic_candidates:
                        if len(_declared_args(v)) == len(arg_types):
                            name_decl = v
                            break
                    if name_decl is None and len(generic_candidates) > 0:
                        name_decl = generic_candidates[0]
        if name_decl is not None and isinstance(name_decl, (FunctionName, MethodName)) and \
                name_decl.type.generic_args_str is not None:
            generic_names = list(filter(lambda x: x != "", name_decl.type.generic_args_str))
        elif decl is None and "." in name:
            try:
                cls_decl = symbol_table[name.split(".")[0], None]
                if isinstance(cls_decl, ClassName) and cls_decl.is_generic:
                    generic_names = list(map(lambda g: g.name, cls_decl.generic_args))
            except CompilerException:
                pass
        registered_args: list[GenericArgument] = []
        # 泛型参数登记会遮蔽同名的既有类型（如类的泛型参数把`int32`当参数名）：
        # 记下原绑定，注销时恢复而不是删除（见SymbolTable._restore_name_binding）。
        # 原先remove按名字删除全部作用域里的条目，基类型会因此从符号表中消失。
        previous_arg_bindings: dict[str, Optional[tuple[int, object]]] = {}
        for generic_name in generic_names:
            arg_obj = GenericArgument(src_info, generic_name)
            previous_arg_bindings.setdefault(
                arg_obj.name, symbol_table._find_name_binding(arg_obj.name))
            symbol_table.add(arg_obj, arg_obj.name, None)
            registered_args.append(arg_obj)
        try:
            for arg_type in arg_types:
                try:
                    # 符号表查找支持复合类型名（如T[]、函数类型）的类型名解析器回退
                    arg_type = self._symbol_table[arg_type, None]
                except CompilerException:
                    raise CompilerException(f"Name {arg_type} is not defined.", src_info)
                if not isinstance(arg_type, TypeName):
                    raise CompilerException(f"Argument {arg_type} is not a type.", src_info)
                # 第268轮起空元组可以作形参类型（267.txt二.2）：`unit`与`()`
                # 都是普通的值类型（第279轮起类型名是unit），闭包与具名函数
                # 同一口径。
                arg_types_decl.append(arg_type)
            if decl is None:
                # 泛型参数的注册须覆盖到此处：按（名称, 形参类型）查找方法声明时
                # 同样要解析形参类型名，若泛型参数已注销则报"Type U not found"
                # （带自身泛型参数的方法因而完全不可用，见.ai_changes/0.1/199二.8）
                # 但方法所属类名可能与一个方法泛型参数同名。形参类型已解析成
                # GenericArgument对象，不再需要该临时名字绑定；查`Node.method`时先
                # 恢复类Node绑定，避免类键被刚注册的GenericArgument遮蔽（探针
                # module_importtype272.generic_method_shadow）。
                method_owner: str = name.rsplit(".", 1)[0].rsplit(".", 1)[-1] \
                    if "." in name else ""
                restored_for_lookup: list[GenericArgument] = []
                if method_owner != "":
                    for arg_obj in registered_args:
                        if arg_obj.name != method_owner:
                            continue
                        self._symbol_table._restore_name_binding(
                            arg_obj.name, previous_arg_bindings.get(arg_obj.name))
                        restored_for_lookup.append(arg_obj)
                try:
                    decl = self._symbol_table[name, tuple(arg_types_decl)]
                finally:
                    for arg_obj in restored_for_lookup:
                        self._symbol_table.add(arg_obj, arg_obj.name, None)
        finally:
            for arg_obj in registered_args:
                symbol_table._restore_name_binding(
                    arg_obj.name, previous_arg_bindings.get(arg_obj.name))
        self._method_decl: Optional[MethodName] = decl if isinstance(decl, MethodName) else None
        if not isinstance(decl, FunctionName | MethodName):
            raise CompilerException(f"Name {name} is not a function.", src_info)
        self._self_name: str = decl.self_name
        self._decl = decl if isinstance(decl, FunctionName) else decl.as_function()
        # 第268轮起空元组可以作有名返回项类型（267.txt二.2）：单个返回项的
        # 空元组是真实的返回槽，`-> ()`仍是"没有返回值"的独立写法。
        self._is_native: bool = self._decl.is_native
        # 本模块的文件作用域`cpart { ... }`里若以 static 定义了本绑定函数的C名，
        # 头文件不再为它输出同步原型（见.ai_changes/0.1/247五·D9 与
        # SourceFile.write里的探测）：C里"先声明非 static、后定义 static"是
        # 链接属性冲突（error: static declaration ... follows non-static
        # declaration）；static 定义本身已在本模块的 .c 里、且先于各函数定义
        # （模块级cpart文本插在文件作用域、函数定义之前），调用点无需原型。
        self._suppress_sync_header_decl: bool = False
        self._var_states: VariableStateTable = var_states
        self._outer_variables: dict[VariableName, VariableState] = var_states.state
        self._args: list[LocalVariableName] = list(
            map(lambda n, t: LocalVariableName(src_info, n, t), self._decl.arg_names, self._decl.arg_types)
        )
        self._rets: list[LocalVariableName] = []
        for ret_name, ret_type in zip(self._decl.ret_names, self._decl.ret_types):
            ret: LocalVariableName = LocalVariableName(src_info, ret_name, ret_type)
            # 返回值槽位在C层为指针形参，赋值与读取时解引用
            ret.is_return = True
            self._rets.append(ret)
        self._check_duplicate_parameter_names()
        for arg in self._args:
            symbol_table.add(arg, arg.name, None)
            # 参数与返回值注册到变量状态表，使函数体语句块的外层变量快照
            # 包含它们（fn的依赖排序与块内释放逻辑依赖该快照）
            var_states[arg] = VariableState.ASSIGNED
        for ret in self._rets:
            symbol_table.add(ret, ret.name, None)
            var_states[ret] = VariableState.DECLARED
        self._outer_variables.update(dict(map(lambda x: (x, VariableState.ASSIGNED), self._args)))
        self._body: BlockStmt = BlockStmt(src_info, self._symbol_table, var_states)
        # 本函数的局部变量名登记表：函数体作用域与代码块作用域之间不得有同名
        # 局部变量（见FunctionScopeNames与.ai_changes/0.1/199二.7）
        self._body.set_function_scope_names(FunctionScopeNames())
        # finish之后再收集到的函数体代码文本（见add_extra_body_text）
        self._extra_body_texts: list[str] = []
        # 渲染在函数体**最末尾**的文本（在_extra_body_texts之后）：模块级
        # async变量的等待点（见add_tail_body_text与.ai_changes/0.1/248二.1）
        self._tail_body_texts: list[str] = []
        # 同上，但渲染在函数体**开头**（第一条语句之前）：目前只用于跨模块泛型
        # 实例的$$vtable初始化——它必须先于模块级语句执行（见add_extra_body_text）
        self._front_body_texts: list[str] = []
        self._namespace: list[NamespaceName] = namespace
        module_name: str = "$".join(map(lambda x: x.name, self._namespace))
        self._import_name: str = module_name + "$" + name
        self._import_all: str = module_name + "$__all__"
        self._import_module: str = module_name + "$__module__"
        # 泛型函数实例的导入宏名（模板的源码名，见_import_condition）：非实例为None
        self._template_import_name: Optional[str] = None
        self._is_finished: bool = False
        self._is_from_generic: bool = False
        self._is_main: bool = name == "main"
        self._is_closure: bool = False
        self._async_body = None
        self._default_params: dict[str, Expression] = {}
        # noinspection PyTypeChecker
        generic_args: list[GenericArgument] = self._decl.type.generic_args if self._decl.type.generic_args is not None else []
        for arg in generic_args:
            self._symbol_table.add(arg, arg.name, None)

    def _check_duplicate_parameter_names(self) -> None:
        """检查形参表与返回列表里的名字是否有重复（见.ai_changes/0.1/210二.2）。

        形参在C层是普通形参、返回值槽位在C层是指针形参，两者同名会生成
        `redefinition of parameter`，C编译器直接拒绝；形参之间同名（`int a, int a`）
        同理。用户答复（.ai_changes/0.1/210二.2）是"局部变量与返回变量重名一律按
        重复声明同一变量报错"，形参是与局部变量同一回事，故在此拒绝，不再让它
        走到生成阶段（改前这两种写法都生成不出可编译的C）。

        `_`（丢弃变量）可以重复声明，不参与检查。
        """
        seen: dict[str, LocalVariableName] = {}
        for var in [*self._args, *self._rets]:
            if var.name == "_":
                continue
            other: Optional[LocalVariableName] = seen.get(var.name)
            if other is None:
                seen[var.name] = var
                continue
            message: str = (f"Variable {symbol_module.demangle_c_keyword(var.raw_name)} "
                             f"is already declared.")
            if other.is_return != var.is_return:
                message += " The name is used by both the parameter list and the" \
                           " return list of this function: rename either the parameter or the" \
                           " return slot."
            elif var.is_return:
                message += " The return list declares the name twice."
            else:
                message += " The parameter list declares the name twice."
            raise CompilerException(message, var.src_info)

    def add_stmt(self, stmt: Statement) -> None:
        """向函数体中添加语句。"""
        self._body.add_stmt(stmt)

    @property
    def function_scope_names(self) -> Optional[FunctionScopeNames]:
        """获取本函数的局部变量名登记表（见FunctionScopeNames）。"""
        return self._body.function_scope_names

    def _loop_listener_wait_texts(self, visible_names: set[str]) -> list[str]:
        """获取尾递归函数的"循环回跳清理"要执行的监听器等待文本。

        :param visible_names: 循环回跳清理处可见的变量C名（见TempHoistContext），
            供各块判断"返回值复制"能否输出。

        等待位于函数体内各代码块中创建的全部监听器（含嵌套块），按监听器名
        排序使输出确定（见.ai_changes/0.1/117）。尚未等待过的监听器才真正等待，
        判断在文本内部（调用结构体是否为NULL），故此处无需区分是否已等待。
        """
        texts: dict[str, str] = {}
        for stmt in _walk_statements(self._body):
            for listener, text in stmt.loop_listener_wait_texts(visible_names).items():
                texts.setdefault(listener, text)
        return [texts[listener] for listener in sorted(texts.keys())]

    @property
    def closure_struct_setting_code(self) -> str:
        """获取闭包结构体设置代码。"""
        return self._body.closure_struct_setting_code

    @property
    def capture_del_name(self) -> str:
        """获取闭包捕获结构体析构函数的C名（见BlockStmt.capture_del_name）。"""
        return self._body.capture_del_name

    def finish(self) -> None:
        """完成函数定义，生成异步函数体。"""
        if self._is_finished:
            raise CompilerException("Function is already finished.", self._src_info)
        if not self._is_native and \
                list(self._default_params.keys()) != list(self._decl.default_params.keys()):
            raise InternalCompilerException("Some default parameters has not been set.", self._src_info)
        self._check_return_stmts()
        self._check_unassigned_reads()
        self._check_member_assignments()
        # 闭包auto返回槽的回填（第276轮，见.ai_changes/0.1/81）：体内首次赋值已把
        # auto槽位推断为具体类型（见AssignStmt.finish），签名里的auto在此替换为
        # 推断结果，使闭包值类型、C签名与异步包装一致。筛选按**签名侧**
        # （decl.ret_types）的AutoTypeName：槽位自身的type已随赋值被resolve改写，
        # 按它筛会漏掉。必须在_get_async_body之前：异步包装的返回槽解包按签名
        # 类型做赋值检查（见_get_async_body的ret_unpack_stmt），签名里残留的
        # auto会触发代理报错。未赋值的auto槽在此报出（体内显式return的检查已由
        # _check_return_stmts先行，隐式路径本就要求槽位被赋值，故到这里的auto
        # 只剩"未在体内赋值"与"赋了auto类型表达式"两种，文案一并指向赋值）。
        auto_rets: list[tuple[int, LocalVariableName]] = [
            (index, ret) for index, ret in enumerate(self._rets)
            if isinstance(self._decl.ret_types[index], AutoTypeName)]
        if len(auto_rets) > 0:
            resolved_rets: list[TypeName] = list(self._decl.ret_types)
            for index, ret in auto_rets:
                if isinstance(ret.type, AutoTypeName):
                    raise CompilerException(
                        "An auto return slot of a closure can not be resolved to a type: "
                        "assign it a value of a concrete type in the closure body.",
                        ret.src_info)
                if isinstance(ret.type, DeferredTypeName):
                    # 槽位推断到"待定类型"（来自模板上推迟的重载调用，且各候选
                    # 返回表不一致，见CallOp.return_type的推迟分支）：无法在模板
                    # 上生成C签名。给出可行的写法（第279轮审计，.ai_changes/0.1/84）。
                    raise CompilerException(
                        "The auto return slot of this closure can not be resolved at template "
                        "time: its value comes from an overloaded call whose candidates return "
                        "different types, so the result type depends on which overload the "
                        "instantiation selects. Write the closure's return type explicitly "
                        "(e.g. 'sq(...) -> (uint64 r) {...}') or assign a value whose type does "
                        "not depend on the overload choice.",
                        ret.src_info)
                resolved_rets[index] = ret.type
            self._decl.replace_return_types(resolved_rets)
        self._var_states.add_scope()
        if self._is_native or (self._method_decl is not None and self._method_decl.cls is not None and (
                self._method_decl.cls.is_generic or self._method_decl.is_generic)):
            # 原生函数的实现由运行库提供，不生成同步函数体与异步包装体；
            # 泛型类的方法与泛型方法：泛型参数未实例化，异步包装体推迟到实例化
            # 时构建（泛型方法见.ai_changes/0.1/210二.12）
            self._async_body = None
        else:
            self._async_body = self._get_async_body()
        self._var_states.pop_scope()
        if not self._is_native and not self.is_global_init:
            # 尾递归优化（0.1起）：尾递归调用转换为goto循环。
            # 多返回值（len(self._rets) > 1）同样在此检测（见.ai_changes/0.1/240）：
            # 判据落在语句侧——赋值目标须恰为本函数的返回槽位、且顺序与声明一致
            # （见statement._tco_targets_transfer_return_values），否则语句的
            # check_tail_recursive不采用转换结果，这里照旧按普通递归渲染。
            if isinstance(self._body, FnBlockStmt):
                # fn的按需执行体经依赖排序后渲染，"尾调用是顺序执行体里最后一条
                # 语句"的判据不适用：排序之前无从得知实际渲染顺序（本方法执行时
                # 函数体的语句尚未排序，_stmt仍为空），故此处只登记，由
                # FnBlockStmt在排序之后按实际渲染顺序检测并转换（见.ai_changes/0.1/209）
                self._body.enable_tail_recursive(self._decl.name)
            elif len(getattr(self._body, "_stmt", [])) > 0:
                self._body = self._body.check_tail_recursive(self._decl.name)
        self._body.indent()
        self._body.finish()
        # 给同一模块后续编译的fn调用点记录一个保守的本趟异常效果结论。它只附着在
        # 当前内存中的声明对象上，不进入模块符号/导入缓存：导入函数、前向定义、
        # 泛型实例及虚方法仍由statement._call_may_throw按“未知即可能抛出”处理。
        # cpart sq的函数体是不透明C代码，不能证明它不会写listener->exception。
        self._decl._viola_may_throw = (
            True if self._decl.is_native or self._decl.is_c_part_body
            else statement_may_throw(self._body))
        self._check_implicit_return()
        self._is_finished = True

    def _check_implicit_return(self) -> None:
        """检查函数体末尾的隐式返回处返回值槽位是否已赋值（见_check_return_stmts）。

        在函数体**完成之后**运行（见finish）：这份检查依赖两样只有那时才定下的
        东西——
          · `self._body.drop_out`：由BlockStmt.finish算出（`_drops_out =
            any(语句.drop_out)`），_check_return_stmts运行时它还是False，
            `sq erupt() -> (int r) { throw ...; }`这类函数会被误报；
          · fn函数（按需执行体）的语句：由FnBlockStmt.finish按依赖排序物化
            （见SqDef.finish的尾递归说明），此前`_stmt`为空、无从判定。
        故本检查独立于_check_return_stmts（后者仍在原处只查显式return与unsafe，
        其报错先后不变）。

        判据与return处相同：返回值槽位在体内任何语句上被标为已赋值即算已赋值
        （路径不敏感：某个分支没走到不报）。取状态时"已赋值优先"而不按遍历顺序
        覆盖：函数体的语句在finish里被反转（BlockStmt.finish）、fn体还经过依赖
        排序，遍历顺序与源码顺序无关，按顺序覆盖会让判据随排序漂移。
        """
        if self._is_native or len(self._rets) == 0 or isinstance(self, ConstructorDef):
            # 原生声明（`fn what() -> (string result);`、`sq print(...) = cpart
            # sq "...";`）的实现由运行库提供、返回值由C侧填写；构造函数沿用既有
            # 豁免（其返回值槽位由调用方传入，见_check_return_stmts）
            return
        if self._method_decl is not None and self._method_decl.is_abstract:
            # 抽象方法（接口里的无体方法`fn area() -> (double result);`与抽象类里的
            # `public abstract fn area() -> (double result);`）在声明处没有函数体
            # （.ai_changes/0.1/220三的补丁）：其实现由实现类提供，声明处不存在隐式
            # 返回。这类声明前端会同时记下"native"与"abstract"，而符号表按
            # "abstract优先于native"定is_native（见symbol的_read_method_decl），
            # 上面那条原生豁免拦不住它们，故按抽象方法单独豁免。
            # 判据用**声明形态**（抽象方法）而非"函数体为空"：函数体为空的
            # `sq f() -> (int r) { }`正是本检查要报的形状——空体的语句块在
            # finish里同样会补出清理用的结构性语句（CStmt等），语句数并不为0，
            # 故"体为空"既不足以识别无体声明，也会漏报真正的空体函数。
            return
        if self._body is None or self._body.drop_out:
            # 函数体在所有路径上都会退出（末尾是return/throw等）：隐式返回不可达
            return
        states: dict[VariableName, VariableState] = {}
        for stmt in _walk_statements(self._body):
            for var, state in (stmt.variables_states or {}).items():
                if state in (VariableState.ASSIGNED, VariableState.ASYNC_ASSIGNED) \
                        or var not in states:
                    states[var] = state
        # cpart函数体（`cpart sq ch_seed_0(int32 x) -> (int32 result) { *result = x * 2 + 5; }`）
        # 整段是用户手写的C：返回槽位由那段C自己写入（`*result = ...;`），编译器
        # 的赋值状态看不见它。判据与_check_unassigned_reads放过cpart里写过的变量
        # 相同（见_mentioned_in_c_part）：体里提到过该返回槽位名即视为已赋值，不再
        # 判其状态。普通函数体里的`cpart { *r = 5; }`同样按此放过——那段C确实写了
        # 槽位，编译器只能以"提到过"为判据（见.ai_changes/0.1/220；同一判据在
        # _check_unassigned_reads里的同款保守取舍见.ai_changes/0.1/213二.3）。
        c_part_texts: list[str] = self._c_part_texts()
        # `cpart sq`的函数体（符号表条目里的`cbody`标记，见FunctionName.is_c_part_body）：
        # 整段是用户手写的C、**没有编译器生成的写回**，返回槽位只能由那段C写入，
        # 故判据比"提到过"强一档——必须**写到**（`*r = ...;`，见_written_in_c_part与
        # .ai_changes/0.1/232二.2）。否则调用点（按"被调方不归还"处理，见
        # AssignStmt._value_returns_slot_to_callee）会在调用后归还槽位**旧值**，
        # 而槽位此刻仍指向那个旧值，归还后悬空（后续读取或析构二次释放）。
        # 普通函数体（含体内的`cpart { ... }`块）仍按"提到过"放过：那里的返回槽位
        # 由编译器在返回路径上从局部变量写回，cpart只读到名字不会造成上述悬空。
        is_c_part_body: bool = bool(getattr(self._decl, "is_c_part_body", False))
        for ret in self._rets:
            if is_c_part_body:
                if _written_in_c_part(ret, c_part_texts):
                    continue
                ret_name: str = symbol_module.demangle_c_keyword(ret.raw_name)
                raise CompilerException(
                    f"Return value {ret_name} is not written by the C body of this 'cpart sq' function: "
                    f"the body must assign the return slot (write '*{ret_name} = <value>;'; the parameter "
                    f"{ret_name} is a pointer to the slot).", self._src_info)
            if _mentioned_in_c_part(ret, c_part_texts):
                continue
            state = states.get(ret, VariableState.UNDECLARED)
            if state in (VariableState.UNDECLARED, VariableState.DECLARED):
                raise CompilerException(
                    f"Return value {symbol_module.demangle_c_keyword(ret.raw_name)} is not assigned "
                    f"when returning.", self._src_info)

    def _check_member_assignments(self) -> None:
        """检查构造函数之外的函数体对对象成员的赋值（见.ai_changes/0.1/199二.9、224二.4）。

        `this.成员 = 值;`的C目标是`_thisObj->成员`，而`_thisObj`只存在于构造
        函数中（其余函数的接收者是`_this`）：在方法体、析构函数或闭包体中生成
        的目标引用未声明的标识符，编出的C无法编译（原先不报错）。非unsafe成员
        的赋值因而只允许出现在构造函数中；unsafe成员允许在方法与析构函数中
        赋值（其内存由用户管理，见.ai_changes/0.1/202二.1），此时目标的接收者改写
        为`_this`。构造函数体不检查：其语句还会被父类构造初始化函数再渲染一次，
        两处都以构造函数的接收者书写。

        **fn函数的函数体要单独走一遍**（见.ai_changes/0.1/224二.4）：fn体按"只保留
        返回值计算所需的语句"排序（FnBlockStmt），`this.成员 = 值;`这类语句在
        排序阶段被整条丢弃、连一条警告都没有——同一条语句写在sq方法里是编译错误，
        在fn方法里却静默消失（五H4）。fn体的语句在finish之前存放在_stmt_set里
        （_stmt是排序之后才物化的），上面的_walk_statements看不到它们，故此处
        按同一判据补查：与sq同口径报错（unsafe成员的赋值仍放行）。
        """
        if isinstance(self, ConstructorDef):
            return
        for stmt in _walk_statements_with_pending(self._body):
            if isinstance(stmt, AssignStmt):
                stmt.set_member_receiver(MEMBER_THIS_NAME)
                stmt.check_member_assignment()

    def _check_unassigned_reads(self) -> None:
        """检查函数体内"读取了从未被赋值的局部变量"（见.ai_changes/0.1/213二.3）。

        背景：`C c;`（声明一个类对象变量、没有构造）之后调用它的方法会按NULL解
        引用崩溃（Windows实测rc=0xC0000005）；`int32 x; print(x.toString());`则
        编过并打印0。手册把未初始化对象写成`null`，故这两种都是"用了未赋值的
        变量"，此前没有任何检查。

        **判据取保守方向**：只报"在本函数体内**从未被赋值过**的局部变量被读取"
        ——即只报静态上必然未赋值的读。这样与语句的处理/渲染顺序无关（`fn`函数体
        的语句按依赖排序渲染、源码顺序不一定等于执行顺序），不会因分支、循环或
        排序误报：
          · `int32 x; print(x.toString());` 报错（x从未赋值）；
          · `C c; c.seventy();` 报错（c从未构造）；
          · `int32 x; if (c) { x = 1; } else { x = 2; } use(x);` **不报**（x被赋值
            过；"某个分支实际没走到"这一层流敏感分析不做）。

        读集合取各语句的`used_variables`（其并集是真实的读集合的超集，多报只会
        让判据更保守）；写集合取各语句`variables_states`里状态为已赋值（含异步
        赋值）的变量。被`cpart`文本提到过的变量一律不报：`cpart`是用户手写的C，
        可以在C层面赋值（见.ai_changes/0.1/210二.5的同一取舍）；全局变量与丢弃变量
        也不报（全局的赋值可能落在别的模块的初始化体里，本函数体看不到）。
        """
        if self._is_native or self._body is None:
            return
        reads: set[VariableName] = set()
        declared: set[VariableName] = set()
        assigned: set[VariableName] = set()
        # 报错位置取**读取处**（与重复赋值指向本次赋值处同一口径，见.ai_changes/0.1/
        # 211五/213二.3）：容器语句（if/try等）的used_variables含体内语句的读，
        # 故优先取最内层的叶子语句（先到者优先），没有叶子时退回容器语句
        any_read_sites: dict[VariableName, SourceInfo] = {}
        leaf_read_sites: dict[VariableName, SourceInfo] = {}

        def walk(stmt: Statement) -> None:
            children: list[Statement] = []
            for attr_name in ("_stmt", "_try_stmt", "_except_stmt", "_finally_stmt", "_branches"):
                child = getattr(stmt, attr_name, None)
                if isinstance(child, list):
                    children += [c for c in child if type(c) in Statement._stmt_types]
                elif type(child) in Statement._stmt_types:
                    children.append(child)
            if not _is_generated_stmt(stmt):
                # 编译器为块结构生成的语句（变量释放、mark、尾递归回跳等）不算
                # "源码读取"：`Processor obj1_0;`这种"声明了但没有构造"的对象变量
                # 会被块末的释放语句引用（递减计数），那是编译器自己的动作、不是
                # 用户读取（否则每个"只声明不用"的对象变量都误报，见.ai_changes/0.1/
                # 213五.3）。
                used: set[VariableName] = stmt.used_variables
                reads.update(used)
                for var in used:
                    any_read_sites.setdefault(var, stmt.src_info)
                    if len(children) == 0:
                        leaf_read_sites.setdefault(var, stmt.src_info)
                declared.update(stmt.declared_variables)
                for var, state in (stmt.variables_states or {}).items():
                    if state in (VariableState.ASSIGNED, VariableState.ASYNC_ASSIGNED):
                        assigned.add(var)
            for child in children:
                walk(child)

        for stmt in self._body._stmt:
            walk(stmt)
        candidates: list[VariableName] = sorted(
            filter(lambda var: not var.is_discard and not var.is_global,
                   (reads & declared) - assigned),
            key=lambda var: var.name)
        if len(candidates) == 0:
            return
        c_part_texts: list[str] = _c_part_texts_in_block(self._body)
        for var in candidates:
            if _mentioned_in_c_part(var, c_part_texts):
                # cpart可以写C层面的赋值，编译器看不见（与常量折叠同一取舍）
                continue
            raise CompilerException(
                f"Variable {symbol_module.demangle_c_keyword(var.raw_name)} is used before it is assigned (it is declared at "
                f"{var.src_info.path} line {var.src_info.lineno} and is never assigned "
                f"in this function).",
                leaf_read_sites.get(var, any_read_sites.get(var, var.src_info)))

    def _check_return_stmts(self) -> None:
        """检查每个return语句处所有返回值变量是否均已赋值（0.1要求），
        并检查返回值不得为unsafe变量。

        返回值槽位未赋值的**隐式返回**（函数体走完、没有return语句）由
        _check_implicit_return在函数体完成之后另行检查：此时调用方读到的是槽位里
        的0/NULL——int32槽位静默返回0，对象/字符串槽位按NULL解引用崩溃（见开发
        疑问记录220三）。"""
        if len(self._rets) == 0:
            return
        # unsafe变量不得被返回（0.1要求）：unsafe成员、unsafe类实例
        # 与指针（Pointer类型天然unsafe）均不可作为返回值。
        # 例外：构造函数返回的this即新建的实例本身——unsafe类的对象必须
        # 经由构造函数创建，否则unsafe类无法实例化（与计划的类前缀语义冲突）
        if isinstance(self, ConstructorDef):
            return
        for ret in self._rets:
            is_unsafe_var: bool = getattr(ret, "is_unsafe", False) or \
                getattr(ret.type, "is_unsafe", False)
            if is_unsafe_var:
                raise CompilerException(
                    f"unsafe variable {symbol_module.demangle_c_keyword(ret.raw_name)} can not be returned.",
                    self._src_info)
        states: dict[VariableName, VariableState] = {}

        def check_ret_states(src_info: SourceInfo) -> None:
            """按当前累积的赋值状态判定各返回值槽位是否已赋值（return处；函数体末尾见_check_implicit_return）。"""
            for ret in self._rets:
                state: VariableState = states.get(ret, VariableState.UNDECLARED)
                if state in (VariableState.UNDECLARED, VariableState.DECLARED):
                    raise CompilerException(
                        f"Return value {symbol_module.demangle_c_keyword(ret.raw_name)} "
                        f"is not assigned when returning.", src_info)

        def walk(stmt: Statement) -> None:
            if isinstance(stmt, ReturnStmt):
                check_ret_states(stmt.src_info)
                return
            states.update(stmt.variables_states)
            for attr_name in ("_stmt", "_try_stmt", "_except_stmt", "_finally_stmt", "_branches"):
                children = getattr(stmt, attr_name, None)
                if children is None:
                    continue
                if isinstance(children, list):
                    for child in children:
                        if type(child) in Statement._stmt_types:
                            walk(child)
                elif type(children) in Statement._stmt_types:
                    walk(children)

        for stmt in self._body._stmt:
            walk(stmt)

    @property
    def global_init_text(self) -> Optional[str]:
        """获取函数的全局初始化代码文本。"""
        if self._async_body is None:
            # 原生函数或泛型类方法：不生成异步包装体的初始化文本
            results = list(filter(lambda x: x is not None, [self._body.global_init_text]))
        else:
            results = list(filter(lambda x: x is not None, [self._body.global_init_text, self._async_body.global_init_text]))
        # 默认参数的初始化赋值（原生函数的默认值由运行库定义）
        default_init: str = "" if self._is_native else self._get_default_params_init()
        if default_init.strip() != "":
            results.append(default_init)
        return "\n".join(results)

    @property
    def header(self) -> str:
        """获取函数在头文件中的声明文本。"""
        if self._is_from_generic:
            return "// GENERIC FUNCTION"
        if self._decl.export:
            # export声明的符号可被链接：直接在头文件中暴露
            return self.header_no_wrap
        result: list[str] = [
            f"#if {self._import_condition} || _VIOLA_IMPORT_{self._import_all} || _VIOLA_IMPORT_{self._import_module}",
            # 守卫按声明的C名（含重载序号与泛型实例序号）而非导入名给出：
            # 同一模块内重载的多个函数其导入名相同（都是"模块$源码名"），
            # 守卫同名时第二个及以后的重载其声明被宏屏蔽——其它模块调用
            # 非首个重载时只有隐式声明（clang/C99报"call to undeclared
            # function"，见.ai_changes/0.1/200）。导入条件（上面的_VIOLA_IMPORT_*）
            # 仍按导入名给出，它对应导入方定义的宏。
            f"#ifndef _VIOLA_H_{self._decl.name}",
            f"#define _VIOLA_H_{self._decl.name}",
            self.header_no_wrap,
            f"#if {self._import_condition} || _VIOLA_IMPORT_{self._import_all}",
            rename_define_text(self._decl.self_name, self._decl.name),
            rename_define_text(self._decl.as_async().self_name, self._decl.as_async().name),
            "#endif",
            "#endif",
            "#endif"
        ]
        return "\n".join(result)

    @property
    def _import_condition(self) -> str:
        """获取本声明的导入条件（头文件中#if的第一个条件项）。

        泛型函数的实例除实例名外还要接受模板的源码名：导入方按源码名定义导入宏
        （from X import forEach → _VIOLA_IMPORT_X$forEach），而实例名带有重载序号
        与实例序号（forEach$_1$_0），只按实例名给条件会使实例的声明在导入方被宏
        屏蔽——跨模块调用泛型函数时调用点只有隐式声明（clang/C99报"call to
        undeclared function"，此前仅同模块调用正常，见.ai_changes/0.1/204五）。
        守卫（_VIOLA_H_*）仍按实例的C名给出，各实例互不屏蔽（见.ai_changes/0.1/196二.4）。
        """
        if self._template_import_name is None:
            return f"_VIOLA_IMPORT_{self._import_name}"
        return f"_VIOLA_IMPORT_{self._import_name} || _VIOLA_IMPORT_{self._template_import_name}"

    @property
    def header_no_wrap(self) -> str:
        """获取函数在头文件中未经包装的声明文本（不含条件编译）。"""
        self._decl: FunctionName
        # 异步包装函数的声明：原生函数的$async实现由运行库提供
        # （见build_tools/lib_tools/gen_async_wrappers.py与.ai_changes/0.1/106）
        # AsyncFuncName.as_declare()自带结尾分号（其声明含返回元组），
        # 再补一个会生成"…);;"（-pedantic下报-Wextra-semi）
        text: list[str] = []
        if not self._suppress_sync_header_decl:
            # 绑定的C实现在本模块的cpart块里以 static 定义时不出同步原型（见上
            # 与.ai_changes/0.1/247五·D9）；$async包装体的原型保留（其实现由运行库
            # 或用户另行提供，与同步 static 定义不冲突）
            text.append(self._decl.as_declare() + ";")
        text.append(self._decl.as_async().as_declare())
        # 默认参数全局变量的外部声明（其他模块调用默认参数时引用）
        text += [f"extern {v.type_name_pair_calling};" for v in self._decl.default_params.values()]
        return "\n".join(text)

    def _overload_index_in_template(self, inherited_parent: bool = False) -> int:
        """获取本方法在模板类中的重载序号（同名方法中的第几个，从0开始）。

        与ClassName.add_method递增_method_overload_times的顺序一致：按模板类
        方法表的插入顺序统计同名方法。实例化类的同名方法序号与之相同
        （见ClassName.instantiation_full），故实例化时用同一序号取名
        （见.ai_changes/0.1/170(b)）。

        inherited_parent为真时（父类是泛型类，其方法改为直接引用父类实例的实现、
        不按子类取名，见ClassName.instantiation_full）：模板方法表中继承自父类的
        副本不占用子类的重载序号，统计时须排除。原先一律统计，使子类重写的方法
        在定义处取到比调用点大1的序号（如定义处为TwiceBox__0$describe$_0$_0$_1，
        调用点与虚函数表用TwiceBox__0$describe$_0$_0$_0），链接时报未定义符号
        （见.ai_changes/0.1/197）。
        """
        template_cls: ClassName = self._method_decl.cls
        bare_name: str = self._method_decl.bare_name
        index: int = 0
        for (_, _), method in template_cls.methods.items():
            if method.name == self._method_decl.name:
                break
            if method.bare_name != bare_name:
                continue
            if inherited_parent and method.cls is not template_cls:
                # 继承自泛型父类的方法：其C名属于父类实例（见上）
                continue
            index += 1
        return index

    @_template_instantiation
    def instantiation(self, cls_decl: ClassName, type_args: dict[GenericArgument, TypeName]) -> "SqDef":
        """将函数作为类方法进行泛型实例化。"""
        new_sq = deepcopy(self)
        # 默认值表达式里"按需分配"的临时量按实例重新取名（见.ai_changes/0.1/247五·D3）
        new_sq._isolate_default_value_temporaries()
        type_args_tuple: tuple[TypeName, ...] = tuple(map(lambda x: type_args[x], cls_decl.generic_args))
        inst_cls = self._symbol_table.get_generic_cls_instance(cls_decl, type_args_tuple)
        # set_cls的序号必须是该方法在模板类中的真实重载序号：原先恒传0，使同名重载
        # 方法（如Array::<T>的切片版__getitem__）的实例化函数名与调用点的名字不一致
        # （调用点按实例化类的真实序号取名），链接时报未定义符号（见.ai_changes/0.1/170(b)）
        # 父类被实例化（泛型父类）时继承来的方法不按子类取名，序号统计须与之一致
        inherited_parent: bool = inst_cls.parent is not cls_decl.parent
        new_sq._method_decl = self._method_decl.set_cls(
            inst_cls, self._overload_index_in_template(inherited_parent))
        # 将原类到实例化类的映射也加入 type_args，使 this 的类型被替换
        type_args_with_cls = dict(type_args)
        type_args_with_cls[GenericArgument(self._src_info, cls_decl.name)] = inst_cls
        new_sq._decl = self._method_decl.as_function().instantiation(
            new_sq._method_decl.as_function().name, type_args_with_cls
        )
        try:
            new_sq._body = new_sq._body.instantiation(type_args_with_cls)
            # 默认值表达式同样按实例类型实例化：否则其中的`Box::<T>`在渲染时
            # 以伪实参另建一个未生成的实例（见_instantiate_default_value_expressions
            # 与.ai_changes/0.1/265五·D46）。与函数体同在try内：默认值需要"未展开的
            # 泛型实例壳"成员时，同样按本实例方法摘除（见except分支）。
            new_sq._instantiate_default_value_expressions(type_args_with_cls)
            # 参数与返回值变量的类型同样需要实例化（供清理代码等使用）；
            # 类方法路径原先遗漏，导致方法体内引用泛型类自身实例的返回值在清理代码中
            # 仍使用伪实例名（如Box__0$__del__$_0），链接失败（见.ai_changes/0.1/102）
            new_sq._args = [a.instantiation(a.name, type_args_with_cls) for a in new_sq._args]
            new_sq._rets = [r.instantiation(r.name, type_args_with_cls) for r in new_sq._rets]
            new_sq._body._new_variables = [v.instantiation(v.name, type_args_with_cls)
                                           for v in new_sq._body._new_variables]
            # 以文本形式生成的、依赖类成员类型的代码需按实例化的类重建（析构函数的
            # 成员释放代码，见.ai_changes/0.1/111）
            new_sq.rebuild_for_class(inst_cls)
            new_sq._tail_recursive_after_instantiation()
            # 异步包装体在finish时以原泛型参数类型构建，实例化后需用具体类型重建
            new_sq._async_body = new_sq._get_async_body()
        except symbol_module.UninstantiatedGenericInstanceException as exc:
            # 方法体/形参/返回值需要"未展开的泛型实例壳"的成员：把本实例方法的C名
            # 记在异常上，调用方（ClassDef.instantiation）据此把该方法从实例类的
            # 方法表中摘除（虚函数表槽位随之变NULL，见其丢弃分支）
            exc.instance_c_name = new_sq._method_decl.name
            raise
        return new_sq

    def _tail_recursive_after_instantiation(self) -> None:
        """泛型实例化后按实例名重新做一次fn尾递归检测（见.ai_changes/0.1/209）。

        泛型函数模板体内的自递归调用解析到的是伪实例（C名带$pseudo后缀），与
        模板自身的C名不一致，故模板finish时的检测（SqDef.finish里登记）一律
        不成立；实例化后的函数体里该调用已换成与实例同名的函数名，此处再登记
        一次即可转换（fn体已排序，登记时立即检测，见FnBlockStmt.
        enable_tail_recursive）。sq函数体按同一判据就地重做一次检测（见本方法
        后半段与.ai_changes/0.1/210二.8）：模板上的检测因伪实例名不成立，实例化后
        的自调用已换成与实例同名的函数名，此时SqDef.finish里那套判据才成立。
        """
        if self._is_native or self.is_global_init:
            return
        if isinstance(self._body, FnBlockStmt):
            self._body.enable_tail_recursive(self._decl.name)
            return
        if self._body.tail_recursive_mark is not None:
            # 已经转换过（同一实例被重复实例化时可能走到这里）：转换不可重入
            # （见FnBlockStmt._check_tail_recursive的同名守卫）
            return
        # 泛型sq：判据与SqDef.finish里的非泛型路径完全一致（末尾的实质语句是
        # 自调用）。此处不再调用indent/finish——实例的函数体是模板函数体的副本，
        # 模板上二者已经执行过；渲染（含函数级统一释放、循环回跳清理与临时量
        # 提升）在SqDef._source里按本函数体当时的语句表重新计算，故就地换掉
        # 那一条语句即可（与fn路径的后置转换同理）。
        new_body: BlockStmt = self._body.check_tail_recursive(self._decl.name)
        if new_body.tail_recursive_mark is not None:
            self._body = new_body

    def instantiation_full(self, type_args: tuple[TypeName, ...]) -> "SqDef":
        """使用元组形式的类型参数进行泛型实例化。"""
        type_args_dict: dict[GenericArgument, TypeName] = dict(zip(self._decl.type.generic_args, type_args))
        return self.instantiation_full_by_dict(type_args_dict)

    def rebuild_for_class(self, cls: ClassName) -> None:
        """按实例化后的类重建以文本形式生成的代码。

        默认无操作：只有代码文本中直接内嵌了类成员类型名称的定义需要重建
        （析构函数的成员释放代码，见.ai_changes/0.1/111）。
        """

    def instantiation_full_all(self) -> list["SqDef"]:
        """获取函数的所有泛型实例化结果。"""
        type_args_list: list[tuple[TypeName, ...]] = self._symbol_table.get_all_to_instantiate_symbols(
            self._src_info, self._decl)
        instances = list(map(lambda t: self.instantiation_full(t), type_args_list))
        return instances

    def _refresh_import_name(self, template_import_name: Optional[str] = None) -> None:
        """按当前（可能已实例化的）函数名重算头文件守卫与导入宏名。

        泛型函数的各实例是同一模板的副本，若仍按模板名生成守卫，同一模块内的
        多个实例会共用同名守卫（`#ifndef _VIOLA_H_<模块>$<模板名>`），第二个
        及以后的实例其声明被宏屏蔽——调用点因而只有隐式声明（gcc仅告警，
        clang/C99报错；见.ai_changes/0.1/196二.4）。实例名含实例序号，按它生成即可
        区分。

        template_import_name: 泛型函数实例的模板导入宏名。导入方按模板的源码名
            定义导入宏（from X import forEach → _VIOLA_IMPORT_X$forEach），而实例
            名带重载序号与实例序号（forEach$_1$_0），故实例的声明还要接受模板名
            的导入条件（见_import_condition与.ai_changes/0.1/204五）；非泛型函数的
            实例（闭包等）不涉及跨模块按名导入，为None。
        """
        module_name: str = "$".join(map(lambda x: x.name, self._namespace))
        self._import_name = f"{module_name}${self._decl.self_name}"
        self._template_import_name = template_import_name

    @_template_instantiation
    def instantiation_full_by_dict(self, type_args: dict[GenericArgument, TypeName]) -> "SqDef":
        """使用字典形式的类型参数进行泛型实例化。"""
        if not self._decl.type.is_generic:
            raise CompilerException("Function is not generic.", self._src_info)
        new_sq = deepcopy(self)
        # 默认值表达式里"按需分配"的临时量按实例重新取名（见.ai_changes/0.1/247五·D3）
        new_sq._isolate_default_value_temporaries()
        # 模板的导入宏名要在替换_decl之前取：实例名含序号，而导入方按模板的源码名
        # 定义导入宏（见_refresh_import_name）
        template_import_name: str = f"{'$'.join(map(lambda x: x.name, self._namespace))}$" \
                                    f"{strip_trailing_overload_suffix(self._decl.self_name)}"
        new_sq._decl = new_sq._decl.instantiation(
            self._symbol_table.get_generic_func_instance(new_sq._decl, tuple(type_args.values())).self_name,
            type_args
        )
        # 默认值表达式同样按实例类型实例化（见_instantiate_default_value_expressions
        # 与.ai_changes/0.1/265五·D46）
        new_sq._instantiate_default_value_expressions(type_args)
        new_sq._refresh_import_name(template_import_name)
        # 参数与返回值变量的类型同样需要实例化（供清理代码等使用）
        new_sq._args = [a.instantiation(a.name, type_args) for a in new_sq._args]
        new_sq._rets = [r.instantiation(r.name, type_args) for r in new_sq._rets]
        new_sq._body = new_sq._body.instantiation(type_args)
        # 语句块的新变量列表同样需要实例化（供清理代码使用）
        new_sq._body._new_variables = [v.instantiation(v.name, type_args)
                                       for v in new_sq._body._new_variables]
        new_sq._tail_recursive_after_instantiation()
        # 异步包装体在finish时以原泛型参数类型构建，实例化后需用具体类型重建
        new_sq._async_body = new_sq._get_async_body()
        return new_sq

    @_template_instantiation
    def instantiation_generic_method(self, method_decl: MethodName, template_cls: ClassName,
                                     type_args: dict[GenericArgument, TypeName]) -> "SqDef":
        """将泛型方法实例化为具体方法（带自身泛型参数的方法，见.ai_changes/0.1/210二.12）。

        method_decl: 实例化后的方法声明（C名与类型已由ClassName.get_generic_method
            按实例序号确定，其cls为实例化后的所属类）；
        template_cls: 方法所属的模板类（this的类型按它替换为实例化后的类）；
        type_args: 从类型形参到类型实参的字典（含所属类的泛型参数与方法的泛型参数）。
        """
        new_sq: SqDef = deepcopy(self)
        # 默认值表达式里"按需分配"的临时量按实例重新取名（见.ai_changes/0.1/247五·D3）
        new_sq._isolate_default_value_temporaries()
        new_sq._method_decl = method_decl
        new_sq._decl = method_decl.as_function()
        # this的类型同样要替换：泛型类实例上的方法其接收者为实例类
        # （模板类→实例类的映射与SqDef.instantiation同理）
        type_args_with_cls: dict[GenericArgument, TypeName] = dict(type_args)
        type_args_with_cls[GenericArgument(self._src_info, template_cls.name)] = method_decl.cls
        new_sq._args = [a.instantiation(a.name, type_args_with_cls) for a in new_sq._args]
        new_sq._rets = [r.instantiation(r.name, type_args_with_cls) for r in new_sq._rets]
        new_sq._body = new_sq._body.instantiation(type_args_with_cls)
        # 默认值表达式同样按实例类型实例化（见_instantiate_default_value_expressions
        # 与.ai_changes/0.1/265五·D46）
        new_sq._instantiate_default_value_expressions(type_args_with_cls)
        # 语句块的新变量列表同样需要实例化（供清理代码使用）
        new_sq._body._new_variables = [v.instantiation(v.name, type_args_with_cls)
                                       for v in new_sq._body._new_variables]
        # 以文本形式生成的、依赖类成员类型的代码需按实例化的类重建（与SqDef.
        # instantiation一致：泛型方法不会是析构函数，此处通常为空操作）
        new_sq.rebuild_for_class(method_decl.cls)
        new_sq._tail_recursive_after_instantiation()
        # 头文件守卫与导入宏名按实例名重算：同一模板的多个实例不得共用名为模板名的守卫
        new_sq._refresh_import_name()
        # 异步包装体在finish时以原泛型参数类型构建（泛型方法推迟构建），
        # 实例化后需用具体类型重建
        new_sq._async_body = new_sq._get_async_body()
        return new_sq

    @_template_instantiation
    def instantiation_with_outer_args(self, type_args: dict[GenericArgument, TypeName]) -> "SqDef":
        """按外层泛型函数的类型实参实例化本定义（本定义自身不是泛型函数）。

        泛型函数体内的闭包属于此类：它没有自己的类型参数，但其参数、返回值与
        函数体中可以出现外层函数的泛型参数（如`auto f = sq(T[] x) -> (T[] r)
        {...};`，见.ai_changes/0.1/193第4条的排查测试）。实例化外层函数时同样要按
        实参替换这些类型，否则闭包体内的T会以占位类型进入生成的C代码。原先
        此处直接走instantiation_full_by_dict而报"Function is not generic."，
        泛型函数体内的闭包一律无法编译。

        C名按外层实参取名（实例序号不在此分配：本定义不在泛型函数的实例表内，
        无法使用其序号），使外层函数的每个实例各自拥有该闭包的独立实现；外层
        实参仍含泛型参数时（伪实例，其代码不输出）加"$pseudo"后缀。
        """
        new_sq: SqDef = deepcopy(self)
        # 默认值表达式里"按需分配"的临时量按实例重新取名（见.ai_changes/0.1/247五·D3）
        new_sq._isolate_default_value_temporaries()
        new_sq._decl = new_sq._decl.instantiation(self._closure_instance_name(type_args), type_args)
        # 默认值表达式同样按外层实参实例化（见_instantiate_default_value_expressions
        # 与.ai_changes/0.1/265五·D46）
        new_sq._instantiate_default_value_expressions(type_args)
        new_sq._refresh_import_name()
        # 参数与返回值变量的类型同样需要实例化（供清理代码等使用）
        new_sq._args = [a.instantiation(a.name, type_args) for a in new_sq._args]
        new_sq._rets = [r.instantiation(r.name, type_args) for r in new_sq._rets]
        new_sq._body = new_sq._body.instantiation(type_args)
        # 语句块的新变量列表同样需要实例化（供清理代码使用）
        new_sq._body._new_variables = [v.instantiation(v.name, type_args)
                                       for v in new_sq._body._new_variables]
        new_sq._tail_recursive_after_instantiation()
        # 异步包装体在finish时以原泛型参数类型构建，实例化后需用具体类型重建
        new_sq._async_body = new_sq._get_async_body()
        return new_sq

    def _closure_instance_name(self, type_args: dict[GenericArgument, TypeName]) -> str:
        """获取（自身非泛型的）嵌套闭包按外层实参取名的C名。

        名字由闭包自身的C名加外层实参的类型名构成：同一闭包在外层函数的各实例
        中必须各有独立的C函数，而闭包的C名（模块内计数器）在实例化时不改变。
        外层实参仍含泛型参数（伪实例）时不加类型名后缀——伪实例的代码不输出，
        且其类型名还不是合法C标识符。
        """
        concrete: list[TypeName] = [t for t in type_args.values()
                                    if not isinstance(t, GenericArgument)]
        if len(concrete) != len(type_args):
            return f"{self._decl.self_name}$pseudo"
        return f"{self._decl.self_name}$" + "$".join(
            sanitize_c_identifier(t.name) for t in concrete)

    @property
    def is_finished(self) -> bool:
        """获取函数定义是否已完成。"""
        return self._is_finished

    @property
    def is_generic(self) -> bool:
        """获取函数是否为泛型函数。"""
        return self._decl.type.is_generic

    @property
    def is_generic_method(self) -> bool:
        """获取本定义是否为泛型方法（方法自身声明了泛型参数）。

        SqDef.is_generic对泛型类的所有方法都为真（其类型带有该类的泛型参数），
        故不能用它判断泛型方法（见.ai_changes/0.1/102）。泛型方法按方法自身的类型
        实参实例化，在所属类的定义中不直接输出（见ClassDef._generic_method_defs）。
        """
        return self._method_decl is not None and self._method_decl.is_generic

    @property
    def is_main(self) -> bool:
        """获取函数是否为主函数。"""
        return self._is_main

    @property
    def is_method(self) -> bool:
        """获取函数是否为类方法。"""
        return self._decl.is_method

    @property
    def name(self) -> str:
        """获取函数名。"""
        return self._decl.name

    def _cleanup_variables(self, body_text: Optional[str] = None) -> list[VariableName]:
        """获取函数退出时统一释放的变量（见.ai_changes/0.1/191第1条）。

        除new_variables_ordered（本块内首次赋值的块外变量）外，还包含本函数体
        各语句直接声明的对象变量、以及它们经head_text声明的临时变量：这些变量
        若在声明之后再未被使用，不会出现在任何语句的used_variables中，因而不会
        进入"最后一次使用"的释放点，只分配不释放。

        范围内只取本块直接声明的变量（body_statements会沿不引入C作用域的嵌套块
        展开，从而越过函数体的包装块，见.ai_changes/0.1/196）：它们的C声明位于函数体
        自己的C块内，在本块末尾的清理标签处仍在作用域内；引入C作用域的嵌套块内
        声明的变量由该块自行释放，不在此列（见.ai_changes/0.1/115）。返回值槽位不在
        此列——其所有权随返回值交给调用方；unsafe变量由用户手动管理内存，同样
        排除。

        :param body_text: 本函数体的C文本。临时变量的收集据此过滤：同一源码调用
            可能在表达式树中存在多个等价的对象（如toString的转换调用与原文的
            属性访问调用并存），只有被真正渲染到函数体中的那个其声明才会出现在
            body_text里；未渲染者的临时变量在清理处引用会生成未声明的变量
            （见.ai_changes/0.1/196）。
        """
        result: list[VariableName] = list(self._body.new_variables_ordered)
        seen: set[VariableName] = set(result)
        body_statements = getattr(self._body, "body_statements", [])

        for stmt in body_statements:
            candidates: list[VariableName] = []
            if isinstance(stmt, (DeclStmt, AssignStmt)):
                # 只有这两类语句的declared_variables是"本语句直接声明"的变量：
                # 复合语句（如try）的declared_variables会递归并入嵌套块内声明的
                # 变量（如catch的异常变量），那些变量的C声明在嵌套C块内，在函数
                # 级清理处引用会超出作用域
                candidates.extend(stmt.declared_variables)
            value: Optional[Expression] = stmt.value_expression
            if value is not None:
                candidates.extend(value.declared_temporaries)
            for var in candidates:
                if var in seen:
                    continue
                seen.add(var)
                if not var.is_object or var.is_return or var.is_unsafe_managed:
                    continue
                if body_text is not None and not _contains_c_identifier(body_text, var.name):
                    # 该变量的声明不在本函数体中（未被渲染的等价表达式对象）；
                    # 按完整标识符判断，子串判断会把`$$_N`误认为已在`$$_NN`中出现
                    # （见.ai_changes/0.1/204五）
                    continue
                result.append(var)
        return result

    def optimize(self) -> "SqDef":
        """优化函数定义。"""
        self._body = self._body.optimize(self._c_part_texts())
        return self

    def _c_part_texts(self) -> list[str]:
        """收集本函数体内用户`cpart`块的原始文本（见.ai_changes/0.1/210二.5）。

        常量折叠会把"只在cpart文本里被读写"的局部变量整个消解掉（声明与赋值
        都不输出），而cpart是用户手写的C文本、编译器插不进任何替代，被消解的
        变量在C层没有声明，cpart引用它时C编译报`use of undeclared identifier`。
        故折叠前先收集全部用户cpart文本（见BlockStmt.optimize与
        _mentioned_in_c_part）；没有任何cpart时返回空表，折叠行为逐字节不变。
        """
        texts: list[str] = []
        for stmt in _walk_statements(self._body):
            if isinstance(stmt, CStmt):
                text: Optional[str] = stmt.c_part_text
                if text is not None:
                    texts.append(text)
        return texts

    @property
    def outer_text(self) -> Optional[str]:
        """获取函数的外层代码文本。"""
        async_outer: Optional[str] = self._async_body.outer_text if self._async_body is not None else None
        # 原生函数的默认参数全局变量由运行库定义，不生成声明
        default_decl: str = "" if self._is_native else self._get_default_params_decl()
        # 跨线程调用的"代为执行"适配函数（见_delegation_support_text与259三.1）：
        # 文件作用域，必须先于函数定义（函数入口里的守卫要取它的地址）
        delegation_support: str = self._delegation_support_text()
        results = list(filter(lambda x: x is not None and x != "",
                              [self._body.outer_text, async_outer, default_decl,
                               delegation_support]))
        if len(results) == 0:
            return ""
        # 这些是文件作用域的静态包装/适配函数：同样含隐式`listener`形参，函数值/
        # 闭包的捕获释放还按裸名调用`free($$p)`。模块里有同名类/模块级变量/导入名
        # 时，文件作用域的改名宏会把两者改写掉（捕获释放被改成对整型变量的调用，
        # 实测`int32 free` + 绑定方法值/闭包，见.ai_changes/0.1/260五·A2的续例）。
        # 与函数定义同一保护（见_macro_guarded_source）：隐式形参与库函数名
        # 无条件列入，用户形参/局部量在这里不出现，列入也不影响输出。
        return self._macro_guarded_source("\n".join(results))

    @property
    def self_name(self) -> str:
        """获取函数在 Viola 中的别名。"""
        return self._self_name

    def set_as_closure(self, name: str) -> None:
        """将函数设置为闭包，绑定捕获结构体。"""
        self._is_closure = True
        self._body.set_as_closure(name, self._args, self._rets)
        if self._async_body is not None:
            # 异步包装体在finish时先于闭包标记生成，需要按闭包约定
            # （捕获环境作为参数元组末尾元素）重建
            self._async_body = self._get_async_body()

    def set_default_param(self, param_name: str, default_value: Expression) -> None:
        # 形参名是C关键字时，名字在声明一侧已按C名登记（`long` -> `long$c`，见
        # FunctionName.set_default_params与symbol.mangle_c_keyword）：声明的形参表
        # （_arg_names）、默认形参表（default_params的键）都是C名，本函数的调用点
        # 给出的却是**源码名**（见global_parser的SET_DEFAULT_PARAM命令）。故先过
        # 同一改名再查表，否则`fn g(int long = 5)`会误报"Parameter 'long' is not
        # a default parameter."（内部错误，见.ai_changes/0.1/220转来的agPseudo报告）。
        # 报错文本仍用源码名：改名是C层的事，不该出现在给用户的消息里。
        source_name: str = param_name
        param_name = mangle_bare_c_name(param_name)
        if param_name not in self._decl.default_params:
            raise InternalCompilerException(
                f"Parameter '{source_name}' is not a default parameter.", self._src_info)
        if param_name in self._default_params:
            raise CompilerException(
                f"Default parameter '{source_name}' has already been set.", self._src_info)
        # 默认值里的"重载名占位"（`fn f(int32 x, (int32) -> (uint64) g = h)`的h）
        # 按形参的**声明类型**解析（第279轮审计补）：默认值的命令流里只有值、
        # 没有"赋值目标"，占位原先无人解析，随后的 used_variables 检查/渲染
        # 就按"重载名不能当值用"报错（.ai_changes/0.1/83二.7的收口）。声明侧存储
        # 变量的类型就是形参声明类型；泛型函数的默认值在模板上解不出，由
        # _instantiate_default_value_expressions在实例化后按具体类型再解。
        # 必须放在下面任何一处取用默认值之前（DeferredOverloadRef的接口一律
        # 委托给解出的引用，未解出即抛）。
        declared_storage: VariableName = self._decl.default_params[param_name]
        _resolve_deferred_value_overloads(default_value, [declared_storage])
        # 泛型函数的默认值类型含类型参数时（`(T) -> (uint64) g = h`），上面的
        # 模板期解析解不出（声明类型还不是具体类型，见45二.11的同一口径）：
        # 占位保持未解出，等_instantiate_default_value_expressions在实例化后
        # 按具体类型解析。此刻占位没有任何变量可登记/检查（它只是一个函数名），
        # 跳过下面的 used_variables/模块级读取检查（未解出的占位取用即报错，
        # 见DeferredOverloadRef._value）。
        deferred_unresolved: bool = isinstance(default_value, DeferredOverloadRef) \
            and default_value.resolved_function is None
        # 默认值的求值位置是模块的初始化文本（见_get_default_params_init，经
        # global_init_text渲染进模块的__global__），即函数入口之前、形参绑定之前，
        # 那里形参在C里也没有名字可用：引用同一形参表里的形参会生成引用未声明
        # 标识符的C代码；若模块里恰好有同名全局变量，则那个引用会静默改读全局
        # 变量（实测 f(5)=504 而非按 a=5 求值的506），两种结果都不是语言语义
        # （见.ai_changes/0.1/205）。故编译期拒绝，而不把默认值求值推迟到函数入口：
        # 后者要让调用约定同时承载"按位传入默认值"与"入口处求值"两种形态（实参与
        # 形参的对应、默认值之间的求值顺序、默认值引用自身等都要另行规定）。
        # 只按形参名匹配：形参对象是LocalVariableName且名即源码名，模块级全局变量
        # 的C名带模块前缀（如main$a），非同形参时不受影响，读全局的默认值仍合法。
        arg_names: set[str] = {arg.name for arg in self._args}
        used_variables: set[VariableName] = set() if deferred_unresolved \
            else default_value.used_variables
        for var in used_variables:
            if isinstance(var, LocalVariableName) and var.name in arg_names:
                raise CompilerException(
                    f"Default value of parameter '{source_name}' must not reference parameter "
                    f"'{symbol_module.demangle_c_keyword(var.raw_name)}' in the same parameter list: "
                    f"default values are evaluated "
                    f"before the function body is entered, where parameters are not bound yet.",
                    default_value.src_info)
        # 默认值里的**模块级变量读取**同样参与"模块级变量先用后声明"检查
        # （见.ai_changes/0.1/221二.14）：默认值的求值位置是模块初始化文本
        # （见_get_default_params_init，经global_init_text渲染进模块的__global__），
        # 与模块级语句一样按源码顺序求值，读到声明在后的模块级变量时读到的还是
        # 零值——实测`class Helper { fn c(int x = a) ... }`（a声明在类之后）
        # 得到的是10（零值）而不是310。该检查原本按符号表的is_module_init_read
        # 标志登记读取（见expression.VariableRef），而默认值表达式在函数定义的
        # 栈顶构建、标志不置位，故此处按同一口径主动登记：读取的事件序号取当前
        # 时刻（即本声明的源码位置），与声明事件按序号先后比较，报错文本与
        # 模块级语句的同一句（见check_module_global_order）。
        # 只登记模块级变量：形参是LocalVariableName、类型/类/函数名不是
        # GlobalVariableName，导入模块的变量不在本模块的声明表里（见
        # note_module_global_read），三者都天然不受影响。
        for var in used_variables:
            self._symbol_table.note_module_global_read(var, default_value.src_info)
        self._default_params[param_name] = default_value

    @property
    def source(self) -> str:
        """获取函数的源代码文本。"""
        rename_define: str = rename_define_text(self._decl.self_name, self._decl.name)
        return "\n".join([self._source(True), rename_define])

    @property
    def type(self) -> FunctionTypeName:
        """获取函数的返回类型。"""
        return self._decl.type

    @property
    def used_variables(self) -> set[VariableName]:
        """获取函数中使用的非参数外部变量集合。

        含闭包捕获的外层变量（_body.used_variables并入_used_outer_variables）：
        捕获变量由闭包体读取，必须计入本定义的读取集合，否则外层函数体的依赖
        排序（FnBlockStmt._sort_stmt）会把捕获变量的声明语句当作"结果无人使用"
        而丢弃，生成的C代码引用未声明的变量（见.ai_changes/0.1/194末尾第2条）。
        """
        return self._body.used_variables - set(self._args)

    @property
    def module_init_used_variables(self) -> set[VariableName]:
        """获取默认形参值在模块初始化期读取的变量（.ai_changes/0.1/249二.1）。

        默认值由_get_default_params_init渲染进模块的`__global__`（源码位置），
        它在求值时读取的模块级变量（例如模块级async变量）必须先等到值就绪；
        SourceFile._insert_module_async_waits据本属性在本函数的初始化文本之前
        插等待。
        """
        result: set[VariableName] = set()
        for value in self._default_params.values():
            result |= value.used_variables
        return result

    @property
    def module_init_expressions(self) -> list[Expression]:
        """获取默认形参值表达式（.ai_changes/0.1/250二.8的间接读取分析）。"""
        return list(self._default_params.values())

    def _instantiate_default_value_expressions(
            self, type_args: dict[GenericArgument, TypeName]) -> None:
        """按实例的具体类型实例化默认值表达式本身（见.ai_changes/0.1/265五·D46）。

        泛型定义的默认值表达式`Box::<T>()`在模板上引用类型形参T；各实例化路径
        原先只实例化了`_decl`（含默认形参**存储**的类型）、形参/返回值与函数体，
        **没有**实例化默认值表达式。于是实例的默认值存储在渲染时仍按模板的
        `Box::<T>`解析，`get_generic_cls_instance`以伪类型实参创建了另一个
        从未生成的实例（C名与存储类型的实例不同号），生成的C引用未声明符号
        （`Box__1$__new__...`/`use of undeclared identifier`，探针agA/df5与
        vt13a；T=void与T=int32同形）。默认值表达式与函数体走同一条实例化路径
        （CallOp.instantiation会重新绑定被调方与实参类型），实例号由此与
        存储类型一致。
        """
        if len(self._default_params) == 0:
            return
        resolved: dict[str, Expression] = {}
        for k, v in self._default_params.items():
            # 默认值里的"重载名占位"在模板上解不出时（形参类型含泛型参数，
            # 如`fn f::<T>(T x, (T) -> (uint64) g = h)`），此处按**实例化后**
            # 的形参声明类型再解一次（第279轮审计补；与set_default_param的
            # 模板期解析同一机制，见.ai_changes/0.1/84）。
            declared_storage: VariableName = self._decl.default_params[k]
            _resolve_deferred_value_overloads(v, [declared_storage])
            resolved[k] = v.instantiation(type_args)
        self._default_params = resolved

    def _isolate_default_value_temporaries(self) -> None:
        """泛型实例化后清空默认值表达式里按需分配的临时量缓存（见.ai_changes/0.1/
        247五·D3 与 _reset_default_expression_lazy_names）。

        必须在实例化副本上、首次渲染之前调用：这样每个实例渲染默认值外层定义
        （函数值包装体等）时各取一套新名字；`_get_default_params_init` 的花括号
        作用域负责另一类构造期固定名字的隔离。
        """
        if len(self._default_params) == 0:
            return
        seen: set[int] = set()
        for value in self._default_params.values():
            _reset_default_expression_lazy_names(value, seen)

    def _get_default_params_decl(self) -> str:
        # noinspection PyTypeChecker
        return "\n".join(
            [v.outer_text for v in self._default_params.values() if v.outer_text is not None] +
            [v.type_name_pair_calling + ";" for v in self._decl.default_params.values()]
        )

    def _get_default_params_init(self) -> str:
        """获取函数的默认参数初始化文本。

        每个形参的初始化整段包在一对花括号里（见.ai_changes/0.1/247五·D3）：泛型
        实例化是 deepcopy 模板定义，默认值表达式里的临时量C名（StringLiteral/
        数组/元组字面量在构造时、含调用的默认值在首次渲染时从符号表计数器取的
        字符串）随副本原样保留；同一模块的两个实例把各自的初始化都渲染进同一个
        `__global__` 时，`$$_N` 声明出现两次、C 阶段报 redefinition（改前
        p18_generic_default_dup / v3-v7 均编不过）。花括号给每个形参、每个实例
        一份独立的C作用域，同名临时量互相遮蔽；默认值存储的赋值仍在块内完成，
        临时量的所有权/释放口径不变（这些初始化文本不登记按变量释放）。
        """
        if self._decl.type.is_generic:
            # 泛型**模板**的默认值不渲染（.ai_changes/0.1/261五·D4）：模板定义在
            # 模块完成时被剥离，其默认值存储不生成，各实例按实例化后的形参类型
            # 各自渲染。原先模板也渲染一次，默认值里的空数组字面量按模板形参
            # `T[]` 推断，随后请求`T$$array`的析构函数——编译器以
            # "Array type T$$array is not fully instantiated"的内部错误中止
            # （`fn f::<T>(T x, T[] ys = [])`）。
            return ""
        results: list[str] = []
        for k in self._decl.default_params:
            target: VariableName = self._decl.default_params[k]
            default_value: Expression = self._default_params[k]
            # 默认值的类型适配（见.ai_changes/0.1/247五·D3附带缺陷）：数组/元组字面量
            # 按形参的**声明类型**改写元素/成员，非字面量的数组/元组值按目标类型
            # 逐元素/逐成员转换——与普通调用点的CallOp同一口径。改前只做浮点→整型
            # 助手，`fn g::<T>(T x, uint8[] data = [1, 2])`的默认值把int32[]字面量
            # 直接赋给uint8[]的存储：zig cc只警告、gcc 14+报
            # incompatible-pointer-types；即便编过，元素也按错误的宽度解释。
            if isinstance(default_value, ArrayRef) \
                    and isinstance(target.type, ArrayTypeName):
                default_value.set_inferred_element_type(target.type.element_type)
            default_value = convert_array_argument(default_value, target.type, self._symbol_table)
            # 默认值同样在add_def时就渲染（早于Project.optimize）：先折叠一次，
            # 使`[] == []`/`[].toString()`等形状按字面量输出（见ConstDef.finish
            # 与.ai_changes/0.1/263）。折叠结果是新对象，写回默认参数表
            optimized_default: Expression = default_value.optimize()
            if optimized_default is not default_value:
                self._default_params[k] = optimized_default
                default_value = optimized_default
            pieces: list[str] = []
            global_init_text = default_value.global_init_text
            if global_init_text is not None:
                pieces.append(global_init_text)
            head_text = default_value.head_text
            if head_text is not None:
                pieces.append(head_text)
            front_text = default_value.front_text
            if front_text is not None:
                pieces.append(front_text)
            # 默认值的物化是模块全局初始化里的一次赋值（`$$default$<形参> = <值>`）：
            # 目标变量的类型是形参的**声明类型**，而被调方（或表达式）给出的是
            # float64等来源类型。被调方返回float64、形参声明为int时，原先按C隐式
            # 转换直接赋值——NaN/越界是UB（-O0下zig直接panic，见.ai_changes/0.1/232三）。
            # 故与其它注入点同一处理：浮点->整型走运行期检查助手（常量可判定时
            # float_int_convert_text按编译错误报出），语句末尾的异常同步由
            # CStmt._exc_sync_text按助手名前缀补出。
            converted: Optional[str] = float_int_convert_text(default_value, target.type)
            if converted is None:
                converted = default_value.text
            pieces.append(f"{target.name} = {converted};")
            results.append("{\n" + "\n".join(pieces) + "\n}")
        return "\n".join(results)

    def add_tail_body_text(self, text: str) -> None:
        """向函数体**最末尾**追加一段代码文本（在add_extra_body_text之后）。

        模块初始化函数用它放置模块级async变量的等待点：等待必须在模块级语句
        全部执行之后（.ai_changes/0.1/248二.1的答复"定义在该模块初始化的最后"），
        而_extra_body_texts在Project的不动点迭代里还会继续追加（跨模块泛型实例
        的静态属性/默认值初始化），故两者分开存放、本表最后渲染。
        """
        if text != "" and text not in self._tail_body_texts:
            self._tail_body_texts.append(text)

    def add_extra_body_text(self, text: str) -> None:
        """向同步函数体末尾追加一段代码文本（见.ai_changes/0.1/197二.9的同类问题）。

        模块的__global__在SourceFile.finish时即已生成并冻结，而跨模块泛型实例的
        初始化文本要到Project级的不动点迭代（refresh_generic_instances）才产生：
        实例的C定义（含$$vtable/$$vfunc）生成在定义它的模块里，初始化入口却只有
        __global__一处，不追加就永远不执行——该实例的虚函数表保持全NULL，调用其
        方法时按$vfunc分派会解引用空指针（实测runtime_test_project崩溃）。
        追加的文本渲染在函数体的最后一条语句之后、右花括号之前。
        """
        if text not in self._extra_body_texts:
            self._extra_body_texts.append(text)

    def add_front_body_text(self, text: str) -> None:
        """向模块初始化函数体的**开头**插入一段代码文本（见add_extra_body_text）。

        与add_extra_body_text同一来源、同一理由，但两者的求值位置不同：跨模块泛型
        实例的$$vtable初始化必须**先于**模块级语句执行——模块级语句可以直接构造
        该实例并调用其方法（`Box::<int> box(4); int v = box.get();`写在模块级），
        按$vfunc分派会读到尚未初始化的（全NULL的）虚函数表而崩溃（实测
        `applying zero offset to null pointer`，见.ai_changes/0.1/219五）。
        类静态属性与函数默认值的初始化文本仍留在末尾（add_extra_body_text）：
        它们读到的是模块级变量**定值之后**的值，挪到开头会改变求值结果。

        第二处用途是析构体链函数：把"进入时正在传播的异常先取到局部变量"放在体
        之前（见DestructorDef.finish）——它读$$exc（序言已从槽位取入）并清空
        槽位与$$exc，使体的行为与普通函数体一致（见DestructorDef.
        _exception_guard_prelude_text）。该函数体不带尾递归，故与尾递归的
        head_text不冲突（DestructorDef.finish对尾递归的析构体退回216的做法）。
        """
        if text not in self._front_body_texts:
            self._front_body_texts.append(text)

    def _setup_temp_hoist(self) -> TempHoistContext:
        """为本次函数体渲染建立"嵌套块内临时变量提升"的共享状态。

        状态分发给函数体内除函数体块自身以外的各语句（见TempHoistContext）：
        嵌套块渲染时据此把临时变量的声明交给函数体作用域输出。每次渲染都新建
        并在渲染结束后清除：同一批语句会被另一个函数（父类构造初始化函数）
        再渲染一次，残留的状态会让声明落到错误的函数里（见.ai_changes/0.1/197）。

        尾递归函数的提升是为了让"循环回跳清理"能释放嵌套块内声明的对象
        （goto跳过了这些块的末尾，见.ai_changes/0.1/197二.4）；普通函数同样需要
        分发：块内临时变量的声明原本就地输出在函数体中间，其前面的语句一旦发生
        异常跳转（`if ($$exc) goto $$N;`），跳转就跃过这些声明与初值，而函数
        退出处的统一释放仍引用它们，读到未初始化的栈值（clang的
        -Wsometimes-uninitialized据此告警，见.ai_changes/0.1/209）。两种情形都由
        嵌套块把声明交给函数头输出（见BlockStmt._inner_text）。
        """
        hoist: TempHoistContext = TempHoistContext()
        if self.is_global_init:
            # 模块的全局初始化函数不输出提升声明（见_source的is_global_init
            # 分支），分发了也没有输出位置，块内声明因而会整个消失，故照旧不分发
            return hoist
        hoist.visible_names |= self._function_scope_declared_names()
        for stmt in _walk_statements(self._body):
            if stmt is not self._body:
                stmt._temp_hoist = hoist
        return hoist

    def _function_scope_declared_names(self) -> set[str]:
        """获取函数体作用域直接声明的变量的C名（供循环回跳清理判断可见性）。

        函数体直接声明的变量其C声明位于循环入口标签之前，在函数末尾的循环
        回跳清理处仍可见，故监听器"返回值复制"的目标变量若是其中之一，复制
        可以直接输出。嵌套块（源码`{}`块、if/try各分支体）内声明的变量不在
        其中：提升的声明由各嵌套块自行登记（见BlockStmt._inner_text与
        TempHoistContext.visible_names）。
        """
        names: set[str] = set()
        pending: list[Statement] = list(self._body.body_statements)
        while len(pending) > 0:
            stmt: Statement = pending.pop()
            if isinstance(stmt, BlockStmt):
                # 不引入C作用域的块只是语句容器（函数体自身的包装块等）：
                # 其中的声明仍属函数体作用域
                if not stmt.introduces_c_scope:
                    pending.extend(stmt.body_statements)
                continue
            if isinstance(stmt, (DeclStmt, AssignStmt)):
                names |= {var.name for var in stmt.declared_variables}
        return names

    def _clear_temp_hoist(self) -> None:
        """清除本次渲染期间分发的提升状态（见_setup_temp_hoist）。"""
        for stmt in _walk_statements(self._body):
            stmt._temp_hoist = None

    def _ownership_target_class(self) -> Optional[ClassName]:
        """获取本定义需要做"线程所有权"处理的接收者类（不适用时None）。

        判据与第258轮相同（见symbol.is_owner_tracked_class与
        may_have_tracked_dynamic_type）：实例方法的接收者自身是受管类，或是
        "动态类型可能是受管子类"的普通类。构造函数与析构函数不在本方法的范围
        （前者定义所有权；后者由DestructorDef自己的入口委托处理，见259三.2）。
        """
        self._decl: FunctionName
        decl: FunctionName = self._decl
        if not decl.is_method or len(decl.arg_names) == 0 or decl.arg_names[0] != "_this":
            return None
        if isinstance(self, (ConstructorDef, DestructorDef)):
            return None
        if self._is_native:
            return None
        # 未实例化的泛型模板不生成C代码，也就不需要适配函数（实例化后的定义
        # 类型已是具体的，is_generic为假）
        if self.is_generic:
            return None
        receiver_type: TypeName = decl.type.args[0] if len(decl.type.args) > 0 else Object
        if not isinstance(receiver_type, ClassName):
            return None
        if not is_owner_tracked_class(receiver_type) \
                and not may_have_tracked_dynamic_type(receiver_type):
            return None
        return receiver_type

    def _delegation_names(self) -> tuple[str, str]:
        """获取本方法的"代为执行"适配函数与实参结构体的C名（见259三.1）。

        以函数的完整C名为前缀：重载与泛型实例各有独立的C名，彼此不会相撞；
        两者都是static（只在本文本单元使用）。
        """
        return f"{self._decl.name}$$_delegThunk", f"{self._decl.name}$$_delegArgs"

    def _delegation_field_specs(self) -> list[tuple[str, str]]:
        """获取实参结构体的字段表：[(字段C名, 对应的形参/返回槽位名), ...]。

        字段名用**位置名**`$$_aN`/`$$_rN`，不用形参名：结构体定义位于
        文件作用域（SqDef.outer_text），而模块头文件里的改名宏
        （`#define M main$M`，M是模块级类/全局）在文件作用域是生效的——
        用形参名作字段会被宏改写，而函数体内（宏保护区内）的同名标识符指向
        形参，两边对不上（`no member named 'M'`，见.ai_changes/0.1/259五·2）。
        位置名含`$`，用户标识符与改名宏都不可能与之相同。
        """
        decl: FunctionName = self._decl
        specs: list[tuple[str, str]] = []
        for i, name in enumerate(decl.arg_names):
            specs.append((f"$$_a{i}", name))
        for i, name in enumerate(decl.ret_names):
            specs.append((f"$$_r{i}", name))
        return specs

    def _delegation_support_text(self) -> str:
        """获取方法入口"代为执行"所需的文件作用域辅助文本（不适用时空串）。

        跨线程调用不再拒绝，而是把整个调用转交给所有者线程（.ai_changes
        63二·1的答复(c)与259三.1）：方法入口在**调用方线程**上把形参（含返回
        槽位指针）复制进一个栈上的实参结构体，再经viola$threads$delegateCall
        提交给所有者线程并阻塞等待。适配函数（本函数生成的thunk）在所有者线程
        上把结构体解回形参、调用同一个同步函数——此时所有权守卫自然通过。

        为什么参数用结构体传递：队列项只带一个void*上下文，而同步函数的形参
        是静态类型的；thunk是唯一知道形参表的地方。结构体在委托方的C栈上，
        委托方阻塞到执行完成才返回，故两者生命周期严格覆盖执行期（不需要
        堆分配或引用计数）。字段名用位置名（见_delegation_field_specs）。
        """
        receiver_type: Optional[ClassName] = self._ownership_target_class()
        if receiver_type is None:
            return ""
        decl: FunctionName = self._decl
        thunk_name, struct_name = self._delegation_names()
        fields: list[str] = [
            f"{t.c_calling_name} $$_a{i};"
            for i, t in enumerate(decl.type.args)
        ] + [
            f"{t.c_assigning_name} $$_r{i};"
            for i, t in enumerate(decl.type.returns)
        ]
        call_args: str = ", ".join(
            [f"$$_p->{field}" for field, _ in self._delegation_field_specs()]
            + ["$$_listener"])
        return "\n".join([
            f"typedef struct {struct_name} {{",
            *[f"\t{f}" for f in fields],
            f"}} {struct_name};",
            f"static void {thunk_name}(void *$$_delegArgs, void *$$_delegRets, "
            f"viola$threads$Listener *$$_listener) {{",
            f"\t{struct_name} *$$_p = ({struct_name} *)$$_delegArgs;",
            "\t(void)$$_delegRets;",
            f"\t{decl.name}({call_args});",
            "}"
        ])

    def _ownership_guard_text(self) -> str:
        """获取wrapper/unsafe类方法入口的"线程所有权"处理文本（不适用时空串）。

        依据.ai_changes/0.1/258二·1与63二·1的答复（对象绑定到创建它的线程、方法
        必须由该线程完成）：实例方法在**入口**比较对象记录的创建线程令牌
        （$ownerThread，由构造函数写入）与当前线程的令牌。不同则**把整个调用
        委托给所有者线程执行并阻塞等待**（actor式代为执行，见259三.1）——
        语义仍是"由创建它的线程完成"，只是"完成"包含了代做。

        范围与位置：
          - 只对**实例方法**生成（见_ownership_target_class）：构造函数定义
            所有权、析构函数由DestructorDef的入口委托处理，两者都不在这里。
          - 处理放在函数体最前（head_text之前）：此时尚未retain任何形参、
            未压A栈，返回不需要任何清理。被委托方在所有者线程上执行的是
            **同一个同步函数**（经thunk），故返回槽位与异常语义与普通同步
            调用一致。
          - 接收者为空时跳过（空接收者由调用点自己的检查上报）。
          - 静态类型自身受管时直接读$ownerThread；定义在普通类上的方法问对象
            的动态类型（viola$lang$objectOwnerToken，见258五·258.2）。
          - 所有者不可用（未知令牌0、已退役线程）的兜底：令牌0就地执行
            （"未知线程"不构成所有者）；已退役线程由运行库上报可捕获的
            RuntimeException（"owning thread has exited"），被调方不执行。

        已记录的口径边界：字段的直接读写（`w.n`）不是方法调用，不做处理；
        布局由运行库固定的类型（string/file/异常族/Stat等）不跟踪（见
        symbol.is_owner_tracked_class）。
        """
        receiver_type: Optional[ClassName] = self._ownership_target_class()
        if receiver_type is None:
            return ""
        decl: FunctionName = self._decl
        thunk_name, struct_name = self._delegation_names()
        receiver: str = decl.arg_names[0]
        method_name: str = decl.name[len(receiver_type.name) + 1:] \
            if decl.name.startswith(receiver_type.name + "$") else decl.name
        method_name = strip_trailing_overload_suffix(method_name)
        what: str = f"{display_type_name(receiver_type, self._symbol_table)}.{method_name}"
        owner_expr: str = (f"({receiver} != NULL ? {receiver}->{OWNER_THREAD_FIELD_NAME} : 0)"
                           if is_owner_tracked_class(receiver_type)
                           else f"viola$lang$objectOwnerToken({receiver})")
        fill_lines: list[str] = [
            f"\t\t$$_p.{field} = {name};"
            for field, name in self._delegation_field_specs()
        ]
        return "\n".join([
            "{",
            f"\tviola$lang$uint64 $$_ownerToken = {owner_expr};",
            "\tif ($$_ownerToken != 0 && $$_ownerToken != "
            f"{THREAD_TOKEN_FUNC}()) {{",
            f"\t\t{struct_name} $$_p;",
            *fill_lines,
            f"\t\tviola$threads$delegateCall($$_ownerToken, {thunk_name}, &$$_p, NULL, "
            f"listener, {c_string_literal(what)}, {source_file_literal(self._src_info)}, "
            f"{self._src_info.lineno});",
            "\t\treturn;",
            "\t}",
            "}"
        ])

    def _source(self, is_native_func: bool, name_override: Optional[str] = None) -> str:
        """生成函数的 C 源代码文本。

        GlobalDef（模块的全局初始化函数）与普通sq共用本方法：二者的差异只有
        "无返回值槽位、无尾递归、无异步包装体"，以及"模块级变量不在本函数退出处
        释放"（见is_global_init）。原先GlobalDef自行拼装函数体，同一个改动要在
        两处各做一次（见.ai_changes/0.1/199二.5）。

        :param name_override: 非None时以该名字渲染本函数（形参表不变）。析构函数
            用它把"体"渲染进`$__del__super`链，见DestructorDef。
        """
        self._decl: FunctionName
        if self._is_native:
            # 原生函数：实现由运行库提供，不生成函数体
            return f"// native function {self._decl.raw_name}"
        is_global_init: bool = self.is_global_init
        if name_override is not None:
            # 以别名渲染同一份函数体：析构函数把体渲染进`$__del__super`链
            # （见DestructorDef），链与入口共用同一份体，只是函数名不同
            define_name = self._decl.as_define_name().replace(self._decl.name, name_override, 1)
        elif is_native_func:
            define_name: str = self._decl.as_define_name()
        else:
            define_name: str = self._decl.as_define_name_raw()
        if self._is_closure:
            # 闭包函数额外接收捕获结构体指针形参；
            # 异步包装函数的捕获环境作为参数元组的末尾元素传入
            # （与Function结构体的asyncPtr调用约定一致）
            define_name = define_name[:-1] + ", void *$$capture)"
        # 嵌套块（源码`{}`块、if/try各分支体）内声明的调用结果临时变量，其C声明
        # 位于该嵌套C块内：函数末尾的统一释放引用不到它们，尾递归函数的循环回跳
        # 又跳过了这些块的末尾，故每轮迭代泄漏一次（见.ai_changes/0.1/196第4条c）。
        # 渲染函数体前把提升状态分发给体内各语句，由嵌套块交出声明文本与被释放的
        # 变量（见TempHoistContext与.ai_changes/0.1/197一.3）
        hoist: TempHoistContext = self._setup_temp_hoist()
        try:
            # 函数体文本先生成，函数级统一释放据其过滤临时变量（见_cleanup_variables）
            body_text: str = self._body.text
        finally:
            # 提升状态只对本次渲染有效：同一批语句还会被父类构造初始化函数
            # （super_init_source）再渲染一次，残留的状态会让那次渲染的声明
            # 落到本次的文本里（见.ai_changes/0.1/197）
            self._clear_temp_hoist()
        hoisted_head_text: str = "\n".join(hoist.head_texts)
        rendered_text: str = body_text if hoisted_head_text == "" else hoisted_head_text + "\n" + body_text
        cleanup_vars: list[VariableName] = self._cleanup_variables(rendered_text)
        # 被提升的临时变量并入"循环回跳清理"的变量表（仅尾递归函数用到）：
        # 提升是为了让循环回跳能释放它们（见TempHoistContext）。不并入函数退出处的
        # 统一释放——它们的释放点仍在各自块内，函数退出处再加一份会改变既有代码的
        # 释放时机（实测在异常路径上会重复释放已交给listener的对象，
        # 见.ai_changes/0.1/197一.3）。
        loop_cleanup_vars: list[VariableName] = list(cleanup_vars)
        for var in hoist.variables:
            # 与_cleanup_variables同样按已渲染的文本过滤：未被渲染的等价表达式
            # 对象其变量没有C声明，在此引用会生成未声明的标识符。判据同样是
            # "完整标识符出现"（见.ai_changes/0.1/204五）
            if var in loop_cleanup_vars or not _contains_c_identifier(rendered_text, var.name):
                continue
            loop_cleanup_vars.append(var)
        # 尾递归函数：对象形参槽位自持一份（见.ai_changes/0.1/204五）。
        # 形参本是借用的（调用点不retain、被调方不释放），但尾递归把调用变成了
        # 循环回跳，而回跳处要"释放槽位旧份额、retain新份额"（见
        # TailRecursiveCall.front_text）：槽位必须始终持有一份，否则回跳处的
        # 释放减的是调用方那一份——形参在回跳后被析构，后续轮次读到已释放对象
        # （实测数组长度变成天文数字，见np2_rec_diag）。入口处在此retain一份
        # （调用方的一份不受影响），退出处在统一释放（cleanup_vars）里release，
        # 两者成对。形参份额不并入循环回跳清理：那份份额要跨轮次一直持有。
        tail_object_params: list[VariableName] = []
        if self._body.tail_recursive_mark is not None:
            tail_object_params = [
                arg for arg in self._decl.args
                if arg.type.is_object and not arg.is_return and not arg.is_unsafe_managed
            ]
            cleanup_vars = cleanup_vars + tail_object_params
        # 尾递归函数的循环入口标签：标签与空语句的拼写由label_text统一给出
        # （见其说明与.ai_changes/0.1/206二.9(c)）
        head_text: str = self._body.head_text or ""
        if self._body.tail_recursive_mark is not None:
            # 循环入口标签与"记下A栈深度"的语句。记深度是为了补上被跳过的弹栈：
            # 循环回跳越过若干语句的弹栈，每轮迭代因此在A栈（回溯标记栈）上多
            # 留下若干标记，长循环持续增长（实测每轮3个，100万轮后由3涨到
            # 3000008，见.ai_changes/0.1/203）；循环回跳清理据此弹回入口深度。
            # 记深度位于循环入口标签之后，每轮迭代都会重新执行；由于清理已把
            # 深度恢复为记下的值，重新记下的值与上一轮相同
            depth_stmt: str = (f"\n\tviola$lang$uint32 {TAIL_DEPTH_VAR} = "
                               f"{STACK_A_SIZE_FUNC}(listener->currentThreadId);")
            # 入口retain须在循环入口标签之前：标签之后每轮迭代都会重新执行
            # （循环回跳跳到标签处），重复retain会使计数每轮增长
            prologue_text: str = '\n'.join(
                f"\t{retain_text(param.name)}" for param in tail_object_params)
            head_text = (head_text + '\n' if head_text != "" else "") + prologue_text
            head_text = (head_text + "\n\r" if head_text != "" else "") + \
                label_text(self._body.tail_recursive_mark[:-1]) + depth_stmt
        if is_global_init:
            # 模块的全局初始化函数：无返回值槽位、无尾递归，模块级变量的存储
            # 属于模块（见_constants与.ai_changes/0.1/167），不在本函数退出处释放。
            # 函数体只有C语句，头文本与提升声明恒为空，故空项直接跳过
            # （与改动前的输出一致）
            # 宏保护与普通sq同一口径（见_macro_guarded_source）：模块头文件里
            # 本模块的类/模块级变量会发出`#define Foo main$Foo`，.c文件包含头
            # 文件后这些宏对紧随其后的`__global__`定义同样生效——模块级变量
            # 恰叫`listener`时，隐式形参`Listener *listener`被改写成
            # `main$listener`（与同名全局量类型冲突，C报"assigning to
            # 'Listener *' from 'int'"，见.ai_changes/0.1/260五·A2的续例）。
            # 本函数没有用户形参/局部量（候选表为空），保护表来自隐式形参。
            return self._macro_guarded_source("\n".join([
                define_name + " {",
                f"\t{EXCEPTION_T_NAME} *$$exc = listener->exception;",
                frame_depth_record_text(),
                # 必须先于模块级语句执行的初始化（跨模块泛型实例的$$vtable初始化，
                # 见add_front_body_text）
                *self._front_body_texts,
                *filter(lambda x: x != "", [head_text, hoisted_head_text, body_text]),
                label_text(FUNCTION_CLEANUP_LABEL),
                frame_depth_restore_text(),
                # finish之后再收集到的初始化代码（跨模块泛型实例的静态属性与函数
                # 默认值初始化，见add_extra_body_text）
                *self._extra_body_texts,
                # 模块级async变量的等待点（见add_tail_body_text）
                *self._tail_body_texts,
                "}"
            ]))
        sync_text: list[str] = [
            define_name + " {",
            # 线程所有权检查（见_ownership_guard_text）：位于head_text之前，
            # 早退时没有任何需要归还的持有（形参都是借用、A栈未压）
            *filter(lambda x: x != "", [self._ownership_guard_text()]),
            head_text,
            f"\t{EXCEPTION_T_NAME} *$$exc = listener->exception;",
            frame_depth_record_text(),
            # 必须先于函数体执行的文本（见add_front_body_text）：目前只有析构体的
            # "进入时在飞异常先取走、跑完再合并回来"（见DestructorDef.finish）。
            # 它位于$$exc的初始化之后，故自行清空$$exc与槽位
            *self._front_body_texts,
            # 提升的声明输出在函数体开头（跟随标签之后）：声明须先于使用；
            # 每次迭代重新进入函数体时按初值重建（各释放点都会把变量置空，
            # 故与上一轮遗留的值一致，不影响正确性）
            hoisted_head_text,
            body_text,
        ]
        if self._body.tail_recursive_mark is not None:
            # 尾递归函数：函数体每轮由尾递归调用跳回开头，故除函数退出处的
            # 统一释放外，还需一份"循环回跳清理"——尾递归调用先跳到该处释放
            # 本轮声明的对象，再由该处跳回函数体开头；直接跳回开头会让每轮
            # 迭代声明的对象全部泄漏，而return语句跳转的$$cleanup位于其后，
            # 不会经过这里（见.ai_changes/0.1/196第4条c）
            sync_text += [
                f"\tgoto {FUNCTION_CLEANUP_LABEL};",
                label_text(self._body.tail_recursive_mark[:-1] + TAIL_RECURSIVE_CLEANUP_SUFFIX),
                # 本函数尚未等待的监听器在此等待：循环回跳跳过了其后的等待语句，
                # 异步任务的监听器与调用结构体每轮会泄漏一次（见.ai_changes/0.1/
                # 199二.1）。等待须位于释放之前——异步任务可能仍在使用本轮的
                # 局部对象
                *self._loop_listener_wait_texts(hoist.visible_names),
                CleanupBlock(self._src_info, self._symbol_table, self._var_states,
                             loop_cleanup_vars, jump_label=None).text,
                # 把A栈（回溯标记栈）弹回循环入口的深度：本轮迭代中被跳过的
                # 弹栈在此补齐（见TAIL_DEPTH_VAR与.ai_changes/0.1/203）
                f"\twhile ({STACK_A_SIZE_FUNC}(listener->currentThreadId) > {TAIL_DEPTH_VAR})"
                f" {{ {STACK_A_POP_FUNC}(listener->currentThreadId); }}",
                # 回跳之前再查一次在飞异常：本段（监听器等待与返回值取回、局部量
                # 释放）里的转换失败或析构上报若被忽略，回跳会照常执行下一轮的
                # 第一条语句（乃至重新入队一个任务），异常要到下一轮某条语句末尾
                # 才被取出——实测"取回转换失败"与"析构在回跳清理里抛出"两种形状
                # 都因此多跑一轮、同一条错误报两次（主+suppressed，见.ai_changes/0.1/
                # 234五）。跳到函数级清理标签与正常退出同路（等待/释放都有守卫，
                # 重复执行为空操作）
                f"\tif ($$exc) goto {FUNCTION_CLEANUP_LABEL};",
                f"\tgoto {self._body.tail_recursive_mark[:-1]};",
            ]
        sync_text += [
            CleanupBlock(self._src_info, self._symbol_table, self._var_states, cleanup_vars).text,
            # finish之后再收集到的代码（见add_extra_body_text）
            *self._extra_body_texts,
            # 本函数退出前的A栈归还：位于统一释放之后（释放语句本身不带标记，
            # 见BlockStmt的清理路径）
            frame_depth_restore_text(),
            "}"
        ]
        if name_override is not None:
            # 别名渲染（析构函数的`$__del__super`链）：不输出异步包装体——它只有
            # 一个，由入口函数那一次渲染输出（其调用的是入口的名字）。
            # 宏保护由调用方（DestructorDef.source）对整段文本统一施加：
            # 这里自行保护会在链文本末尾恢复宏，后续的入口/异步包装体又暴露在
            # 宏下（异步包装体里的同名局部量同样会被改写）。
            return "\n".join(sync_text)
        text = [*sync_text, "", self.async_source()]
        return self._macro_guarded_source("\n".join(text))

    def _macro_protected_names(self) -> list[tuple[str, str]]:
        """获取本函数的C文本需要按重命名宏保护的名字（.ai_changes/0.1/253二.4）。

        形参、返回值槽位与函数体内声明的局部量在C里用**裸源码名**（嵌套块的
        唯一名与C关键字改名含`$`，不会与宏同名）。导入的类/模块级常量与本模块
        自己的类/模块级变量会在本编译单元里发出`#define Foo helper$Foo`这类
        映射宏（cpart按裸名引用它们，见rename_define_text）；同名形参/局部量
        因而被宏改写，进而遮蔽函数体内对`helper$Foo`类型的引用（C报"must use
        'struct' tag..."）。

        用户答复（252.txt二.4）"将`$`视为特殊字符处理"：源码标识符不允许`$`
        （词法已拒绝），故宏名恒为无`$`的裸名；这里找出与宏同名的、C名恰好
        等于源码名的局部量，在函数文本外`#undef`它们、文本后按目标C名恢复。

        :return: (宏名, 目标C名) 列表，按宏名排序使生成结果稳定。
        """
        candidates: list[VariableName] = [*self._args, *self._rets]
        body = getattr(self, "_body", None)
        if body is not None:
            candidates.extend(body.declared_variables)
        this_var = getattr(self, "_this_var", None)
        if isinstance(this_var, VariableName):
            candidates.append(this_var)
        result: list[tuple[str, str]] = []
        seen: set[str] = set()
        for var in candidates:
            raw: str = var.raw_name
            if raw == "" or "$" in raw or raw in seen:
                continue
            if var.name != raw:
                # C名已改名（C关键字`名$c`、嵌套块唯一名`名$序号`）：宏只替换
                # 与宏名逐字相同的记号，改名后的C名不再受影响
                continue
            target: Optional[str] = self._symbol_table.c_macro_target(raw)
            if target is None:
                continue
            if self._symbol_table.has_instance_property_name(raw):
                # 该名字是某个类的实例成员：结构体定义与访问点必须同一宏状态，
                # 这里不能#undef（见has_instance_property_name与253五·回归）
                continue
            seen.add(raw)
            result.append((raw, target))
        # 隐式形参`listener`（见FunctionName.as_define_name）不在_args/_rets里，
        # 由签名固定拼出：模块里有同名的类/模块级变量/导入名时，文件作用域的
        # `#define listener <C名>`（见_rename_define_text）会把函数定义里的隐式
        # 形参也改名——`main$kw$_0(int32 listener$c, ..., Listener *listener)`
        # 的最后一个形参被写成`main$listener`，C阶段报"assigning to 'Listener *'
        # from 'int'"（实测模块级`int32 listener` + 默认形参listener，见开发疑问
        # 记录260五·A2的续例）。故如同名宏存在，也把它列入保护（`#undef`后
        # 隐式形参保持裸名；cpart块自己的成员映射另行定义，不受影响）。
        # 生成的C按裸名调用的库函数（C_LIBRARY_FUNCTION_NAMES）同理：模块级
        # 变量恰叫`free`时，文件作用域的`#define free main$free`会把**生成的
        # 清理/复制代码**里的`free($$N)`改写成对用户的整型变量取调用（C报
        # "called object type 'int' is not a function"，实测`int32 free` + wrapper
        # 局部量，见.ai_changes/0.1/260五·A2的续例）；`pow`/`fmod`/`memcpy`/`memset`
        # 分别用于浮点运算、对象副本与数组构造。用户变量的C名已带`$c`、不受宏
        # 影响（见mangle_bare_c_name），但**生成代码的裸调用**受，故这几个名字
        # 不能靠上面的候选循环，须无条件列出。
        # 运行库手写布局的固定C名字段才需要跳过（见has_instance_property_name），
        # 用户字段的C名带`$f`、与宏状态无关。
        for implicit in ("listener", *sorted(C_LIBRARY_FUNCTION_NAMES)):
            if implicit in seen or self._symbol_table.has_instance_property_name(implicit):
                continue
            target: Optional[str] = self._symbol_table.c_macro_target(implicit)
            if target is not None:
                seen.add(implicit)
                result.append((implicit, target))
        return sorted(result)

    def _macro_guarded_source(self, text: str) -> str:
        """给函数定义文本加上重命名宏的`#undef/#define`保护（见_macro_protected_names）。"""
        names: list[tuple[str, str]] = self._macro_protected_names()
        if len(names) == 0:
            return text
        # 函数定义之外恢复宏：它们供其后的cpart按裸名引用导入名（不恢复会让
        # 第一次出现同名形参的函数之后的cpart失去映射）。`#undef`对未定义的
        # 名字是空操作，恢复的宏值取自本模块的宏表，与头文件里的定义一致。
        before: str = "\n".join(f"#undef {name}" for name, _ in names)
        after: str = "\n".join(f"#undef {name}\n#define {name} {target}"
                               for name, target in names)
        return "\n".join([before, text, after])

    def async_source(self) -> str:
        """获取异步包装函数的源代码文本（不含同步函数）。

        独立成方法供析构函数使用：析构的入口函数不是本SqDef渲染的（体渲染进
        `$__del__super`链，见DestructorDef），异步包装体仍按方法名调用入口。
        """
        return "\n".join([
            self._async_define_name() + " {",
            f"\t{EXCEPTION_T_NAME} *$$exc = listener->exception;",
            frame_depth_record_text(),
            # 异步任务开始执行时压入B栈（记录发起线程与目标线程），
            # 结束时退栈；退栈放在$$cleanup标签之后，使正常返回与异常
            # 跳转两条路径都恰好退栈一次（见.ai_changes/0.1/87）
            f"\t{STACK_B_PUSH_FUNC}(listener->currentThreadId);",
            self._async_body.text,
            label_text(FUNCTION_CLEANUP_LABEL),
            # 本函数退出前的A栈归还：位于$$cleanup标签之后，正常返回与异常
            # 跳转两条路径都执行一次（与B栈的退栈同理）
            frame_depth_restore_text(),
            f"\t{STACK_B_POP_FUNC}(listener->currentThreadId);",
            "}"
        ])

    def _async_define_name(self) -> str:
        """获取异步包装函数的定义名（闭包额外接收捕获结构体指针形参）。"""
        if self.is_global_init:
            return ""
        if self._is_closure:
            closure_args_tuple: TupleTypeName = TupleTypeName(self._src_info, self._decl.arg_types + [VOID_PTR])
            closure_rets_tuple: TupleTypeName = TupleTypeName(self._src_info, self._decl.ret_types)
            # 元组形参用含$的内部名：用户形参可能就叫params/returns
            # （见AsyncFuncName._tuple_define_name与.ai_changes/0.1/260五·A3）
            return f"void {self._decl.name}$async({closure_args_tuple.c_calling_name} $$params, " \
                   f"{closure_rets_tuple.c_calling_name} $$returns, {LISTENER_T} *listener)"
        return self._decl.as_async().as_define_name()

    def _get_async_body(self) -> TryStmt:
        """生成异步函数体，包含参数解包、同步函数调用和异常处理。

        闭包的异步包装函数按Function结构体的asyncPtr调用约定生成：
        捕获环境作为参数元组的末尾元素传入。
        """
        if self._is_closure:
            async_arg_types: list[TypeName] = self._decl.arg_types + [VOID_PTR]
            async_arg_names: list[str] = self._decl.arg_names + ["$$capture"]
        else:
            async_arg_types = self._decl.arg_types
            async_arg_names = self._decl.arg_names
        arg_tuple_name: TupleTypeName = TupleTypeName(self._src_info, async_arg_types)
        ret_tuple_name: TupleTypeName = TupleTypeName(self._src_info, self._decl.ret_types)
        # 元组形参用含$的内部名，避免遮蔽用户形参（见.ai_changes/0.1/260五·A3）
        arg_unpack_expr: UnpackExpr = UnpackExpr(self._src_info, self._symbol_table,
                                                 VariableRef(self._src_info, self._symbol_table, LocalVariableName(
                                                     self._src_info, "$$params", arg_tuple_name
                                                 )))
        # 实参元组由调用方持有（等待之后才释放），本包装体只借用其成员：
        # 取用时不计数、退出时也不释放。计数会使包装体多持有一份而永不释放
        # （包装体不生成任何释放语句），对象因此从不回收（见.ai_changes/0.1/193）
        arg_unpack_expr.set_borrow_members()
        arg_unpack_stmt: DeclStmt = DeclStmt(self._src_info, self._symbol_table, self._var_states, self._namespace)
        arg_unpack_stmt.set_var_value(arg_unpack_expr)
        arg_unpack_stmt.set_vars_with_known_type(async_arg_names, async_arg_types,
                                                 [False] * len(async_arg_names))
        arg_unpack_stmt.finish()
        arg_unpack_stmt.indent()
        ret_unpack_expr: UnpackExpr = UnpackExpr(self._src_info, self._symbol_table,
                                                 VariableRef(self._src_info, self._symbol_table, LocalVariableName(
                                                     self._src_info, "$$returns", ret_tuple_name
                                                 )))
        # 返回元组同样由调用方持有：被调函数的返回值写入本地变量后交回元组
        # （ret_write_back_text），本包装体不持有也不释放（见上）
        ret_unpack_expr.set_borrow_members()
        ret_unpack_stmt: DeclStmt = DeclStmt(self._src_info, self._symbol_table, self._var_states, self._namespace)
        ret_unpack_stmt.set_var_value(ret_unpack_expr)
        ret_unpack_stmt.set_vars_with_known_type(self._decl.ret_names, self._decl.ret_types,
                                                 [False] * len(self._decl.ret_names))
        ret_unpack_stmt.finish()
        ret_unpack_stmt.indent()
        sync_call_args_text: str = ", ".join(self._decl.arg_names)
        sync_call_rets_text: str = ", ".join(map(lambda x: f"&{x}", self._decl.ret_names))
        if sync_call_args_text != "" and sync_call_rets_text != "":
            sync_call_params_text: str = f"{sync_call_args_text}, {sync_call_rets_text}"
        else:
            sync_call_params_text: str = sync_call_args_text + sync_call_rets_text
        if sync_call_params_text != "":
            sync_call_params_text: str = f"{sync_call_params_text}, listener"
        else:
            sync_call_params_text: str = "listener"
        if self._is_closure:
            # 闭包函数需要传递捕获结构体指针
            sync_call_params_text += ", $$capture"
        # 同步调用后刷新本包装体的异常缓存：被调函数抛出且未捕获的异常
        # 记录在其listener中，需要刷新才能被下方的catch感知，进而记入
        # 本任务的listener供调用方取回（见.ai_changes/0.1/84）。合并口径与同步
        # 调用点一致（见symbol.sync_exc_text与.ai_changes/0.1/216二.10）
        sync_call_text: str = f"\t{self._decl.name}({sync_call_params_text});\n" \
                              + symbol_module.sync_exc_text("\t")
        # 将返回值写回返回元组，供调用方在waitListener之后取回
        # （返回值元组的成员与_decl.ret_names一一对应）
        ret_write_back_text: list[str] = [
            f"\t$$returns->${i} = {ret_name};"
            for i, ret_name in enumerate(self._decl.ret_names)
        ]
        try_stmt: TryStmt = TryStmt(self._src_info, self._symbol_table, self._var_states)
        try_inner: CStmt = CStmt(self._src_info, self._symbol_table, self._var_states)
        # 编译器生成的语句（见statement._GENERATED_STMT_TYPES与.ai_changes/0.1/209）：
        # 按CStmt类型一律跳过已取消，生成语句须自行置位
        try_inner._is_generated = True
        # 解包语句的临时变量（params/returns元组指针）声明在head_text中，需一并输出。
        # 注意：text的求值会触发set_returns，因此必须先求值text再求值head_text，
        # 但输出时声明必须位于使用之前
        arg_unpack_text: str = arg_unpack_stmt.text
        ret_unpack_text: str = ret_unpack_stmt.text
        try_inner.set_text("\n".join(list(filter(lambda x: x is not None and x.strip() != "", [
            arg_unpack_stmt.head_text,
            ret_unpack_stmt.head_text,
            arg_unpack_text,
            ret_unpack_text,
            sync_call_text,
            *ret_write_back_text
        ]))))
        try_stmt.set_stmt(try_inner)
        catch_stmt: CatchStmt = CatchStmt(self._src_info, self._symbol_table, self._var_states)
        # noinspection PyTypeChecker
        # 生成的catch变量类型取编译器内置的异常类对象，不按名查表：函数体里
        # 可能有同名形参/局部量（如`fn g(int32 Exception)`），按C名
        # `viola$lang$exception$Exception`查表会被clean_namespace归一为`Exception`
        # 而命中同名的局部变量，报`LocalVariableName has no attribute
        # convertible_to`的内部错误（探针scratch_M253/main/p27_native_class_param）
        catch_var: VariableName = LocalVariableName(self._src_info, "exc",
                                                    symbol_module.ExceptionTypeName)
        catch_stmt.set_except_decl(catch_var)
        catch_inner: BlockStmt = BlockStmt(self._src_info, self._symbol_table, self._var_states)
        # 原先在此处perror(exc.what())向stderr报告，再把异常交回等待方；等待方
        # 取回后交给catch块，被catch者因而被报告两次（见.ai_changes/0.1/197一.4）。
        # "异常被处理"指最终被catch块捕获，故不预先打印：未被任何catch块捕获的
        # 异常由程序入口（__main__.c）在取回后报告。
        catch_inner_assign: CStmt = CStmt(self._src_info, self._symbol_table, self._var_states)
        # 编译器生成的语句（见.ai_changes/0.1/209）
        catch_inner_assign._is_generated = True
        # 交给等待方的那一次持有：捕获（CatchStmt）把$$exc持有的那一次计数转给了
        # exc，收尾释放归还的正是它；此处把异常重新发布到listener->exception供
        # waitListener取回，是另一次持有，故先retain——否则收尾释放会把仍在
        # listener->exception上的对象析构掉，等待方取回悬垂指针（见.ai_changes/0.1/206一）。
        catch_inner_assign.set_text(retain_text("exc") + "\nlistener->exception = exc;")
        catch_inner.add_stmt(catch_inner_assign)
        catch_inner.finish()
        catch_stmt.set_stmt(catch_inner)
        try_stmt.add_except_stmt(catch_stmt)
        try_stmt.remove_mark()
        return try_stmt


def _walk_statements(root: Statement):
    """遍历语句及其嵌套语句（含各类复合语句持有的子语句）。

    供泛型类实例化后按实际类刷新语句状态使用（见ConstructorDef.rebuild_for_class）：
    语句树的嵌套方式随语句种类而异（块、条件分支、try的各段等），此处按语句对象
    持有的字段递归，不依赖具体语句类型。
    """
    stack: list[Statement] = [root]
    seen: set[int] = set()
    while stack:
        stmt: Statement = stack.pop()
        if id(stmt) in seen:
            continue
        seen.add(id(stmt))
        yield stmt
        for value in vars(stmt).values():
            if type(value) in Statement._stmt_types:
                stack.append(value)
            elif isinstance(value, list):
                stack.extend(x for x in value if type(x) in Statement._stmt_types)


def _walk_statements_with_pending(root: Statement):
    """遍历语句及其嵌套语句，并深入**任何容器字段**里装着的语句。

    与_walk_statements同一做法，区别是递归时连instance字段里装着的
    set/frozenset/tuple/dict也一并展开：fn函数体（FnBlockStmt）把排序**前**的
    原始语句放在_stmt_set（一个set）里，排序后丢弃的语句只在那里还找得到
    （见_check_member_assignments与.ai_changes/0.1/224二.4）。
    """
    stack: list[Statement] = [root]
    seen: set[int] = set()
    while stack:
        stmt: Statement = stack.pop()
        if id(stmt) in seen:
            continue
        seen.add(id(stmt))
        yield stmt
        for value in vars(stmt).values():
            if type(value) in Statement._stmt_types:
                stack.append(value)
            elif isinstance(value, (list, tuple, set, frozenset)):
                stack.extend(x for x in value if type(x) in Statement._stmt_types)
            elif isinstance(value, dict):
                stack.extend(x for x in value.values() if type(x) in Statement._stmt_types)


def _static_prop_has_c_definition(prop: VariableName) -> bool:
    """判断静态属性是否生成C存储、extern与初始化代码（见.ai_changes/0.1/242二.7(c)）。

    类型不是"完全具体"（**递归**判据，见symbol.type_is_fully_concrete_deep）的
    静态属性不生成：自嵌套泛型族更深层的实例（"未展开的泛型实例壳"，见
    GenericTable.get_cls_instance）没有C定义，其数组类型也不注册
    （见register_array_type）——存储的类型名在C里不存在，数组方法的实现还会取
    壳的析构函数名（同样不存在），无从生成。这类类型不是用户写出来的，而是
    模板体内的类型引用经实参替换的产物：用户显式写出的类型都会被就地补齐
    （见GenericTable.fill_instance_on_demand）。
    三个输出点——头文件的extern、外层存储定义与全局初始化——必须用**同一判据**，
    否则声明与定义、定义与初始化互相矛盾（C层报未定义标识符或类型不存在）。
    """
    return symbol_module.type_is_fully_concrete_deep(prop.type)


def _member_release_texts(this_name: str, cls: ClassName, src_info: SourceInfo,
                          symbol_table: SymbolTable, indent: str) -> list[str]:
    """生成"释放类实例各非unsafe对象成员"的C语句文本。

    析构函数（DestructorDef._member_free_text）与构造函数失败清理
    （ConstructorDef._failure_cleanup_text）共用本函数，使**"哪些成员被释放"
    只有一处口径**：构造失败清理必须释放析构函数会释放的那一批成员，多一个
    会双重释放，少一个会泄漏（见.ai_changes/0.1/220一.19的答复）。

    :param this_name: 指向实例的C表达式（析构函数为`_this`，构造失败清理为`_thisObj`）。
    :param indent: 每条语句的基础缩进（析构入口为两个制表符，构造失败清理为一个）。

    释放实例属性（含继承自父类的，见ordered_properties）：静态属性是模块级
    全局变量，不是结构体成员。析构经$$vtable按对象的实际类型分派（虚析构），
    每个对象只会执行最派生类的析构函数一次，故此处释放整条继承链上的成员
    不会重复释放（见.ai_changes/0.1/170(a)）。
    unsafe成员不参与引用计数：其内存由用户手动管理（手册"unsafe与wrapper"），
    故既不retain也不release（见.ai_changes/0.1/191第4条）。
    """
    properties_to_free: list[VariableName] = list(
        filter(lambda y: y.is_object and not y.is_static and not y.is_unsafe
               # 不产生C定义的泛型类型做成员时没有析构实现（见symbol.
               # GenericTable.get_cls_instance与.ai_changes/0.1/240五/D1）：包括
               # "未展开的泛型实例壳"（自嵌套泛型族的更深层实例），以及伪实例
               # （Box::<T>）与实参含伪实例的实例（模板成员`Box::<Box::<T>>`
               # 在模板类自己的析构里就是这种类型，见type_is_fully_concrete_deep）。
               # 这种成员不可能有值（壳没有构造/方法，模板类的字段保持calloc后
               # 的NULL；具体实例里该成员的类型已换成具体实例），跳过其释放代码，
               # 避免为不存在的__del__生成调用
               and not (isinstance(y.type, symbol_module.ClassName)
                        and (y.type.is_unexpanded_shell
                             or not symbol_module.type_is_fully_concrete_deep(y.type))),
               cls.ordered_properties))
    free_texts: list[str] = []
    for x in properties_to_free:
        # 类结构体的成员名为属性的c_self_name（与结构体字段定义一致，成员名
        # 与C关键字同名时加了后缀，见.ai_changes/0.1/209二.7），访问时需要通过
        # 实例指针
        prop_var: LocalVariableName = LocalVariableName(
            src_info, f"{this_name}->{x.c_self_name}", x.type
        )
        # 成员的静态类型可能是成员对象实际类型的基类：释放时调用静态类型的
        # 析构函数，由其按对象的$$vtable转交实际类型的析构函数（虚析构，
        # 见.ai_changes/0.1/170(a)），故此处无需分派
        attr_op: AttrOp = AttrOp(src_info, symbol_table)
        attr_op.set_attr("__del__")
        attr_op.set_caller(VariableRef(src_info, symbol_table, prop_var))
        call_op: CallOp = CallOp(src_info, symbol_table)
        call_op._is_internal = True
        if isinstance(x.type, (FunctionTypeName, TupleTypeName)):
            # 函数值成员与元组成员都没有__del__方法：函数值的C层表示是Function
            # 结构体指针，元组的C层表示是按元素类型单态化的结构体（其方法表里
            # 只有编译器生成的析构，见_get_tuple_del_method）。按`成员.__del__()`
            # 构造调用会在方法解析处失败：函数值报"Variable to get attribute is
            # not a class type"（见.ai_changes/0.1/200），元组报"Method not found:
            # (…).__del__()"（元组类型的C名含点号与元素类型名，无法作为类名解析，
            # 见.ai_changes/0.1/204五）。释放统一走destructor_name给出的固定入口：
            # 函数值经运行库释放，元组经viola$collections$Tuple$__del__转交其
            # $del成员指向的、按元素类型单态化的析构函数——与元组局部变量的
            # 释放同一做法（见statement.py的DeferredReleaseStmt）
            call_op.set_returns([])
            free_call_text = [f"{indent}\t\t{destructor_name(x.type)}({prop_var.name}, listener);"]
        else:
            call_op.set_func(attr_op)
            call_op.set_returns([])
            free_call_text = call_op.front_text.split("\n")
            free_call_text = list(map(lambda y: f"{indent}\t\t" + y, free_call_text))
        free_text_item: str = "\n".join([
            f"{indent}if ({this_name}->{x.c_self_name}) {{",
            # 递减与"是否归零"的判断合并为一次原子操作：分两步时两个线程
            # 可能各自递减后都读到0，从而重复释放（见versions_dev_plan_zh.md"漏洞修复"）
            f"{indent}\tif ({REFCOUNT_DEC_FUNC}(&{this_name}->{x.c_self_name}->$refCount) == 0) {{",
            "\n".join(free_call_text),
            f"{indent}\t}}"
            f"{indent}}}"
        ])
        free_texts.append(free_text_item)
    return free_texts


class ConstructorDef(SqDef):
    """构造函数定义，用于初始化类的实例。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable,
                 namespace: list[NamespaceName], cls_name: str, arg_types: list[str],
                 is_default: bool = False) -> None:
        """
        初始化构造函数定义，自动分配对象内存。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param var_states: 变量状态表。
        :param namespace: 命名空间路径。
        :param cls_name: 类名。
        :param arg_types: 参数类型列表。
        :param is_default: 本构造函数是否为编译器为"无自定义__new__且无动态属性"
            的类补的默认构造函数（见.ai_changes/0.1/196二.3）：此时若无动态属性的
            父类的构造函数可以无实参调用，则隐式调用它以触发其副作用
            （见.ai_changes/0.1/197二.3(b)）。
        """
        super().__init__(src_info, symbol_table, var_states, namespace, f"{cls_name}.__new__", arg_types)
        self._is_default_ctor: bool = is_default
        cls = self._symbol_table[cls_name, None]
        if not isinstance(cls, ClassName):
            raise CompilerException(f"Name {cls_name} is not a class.", src_info)
        if len(self._decl.ret_names) != 1:
            raise CompilerException("Constructor must return exactly one value.", self._src_info)
        if self._decl.ret_types[0] != cls:
            raise CompilerException("Constructor must return a value of the same type as the class.", self._src_info)
        this_name: str = THIS_OBJ_NAME
        this_type: ClassName = cls
        self._this_var: LocalVariableName = LocalVariableName(self._src_info, this_name, this_type)
        # 父类构造初始化函数（$__new__super）需要排除以下编译器生成语句
        self._alloc_stmt: Optional[CStmt] = None
        self._vtable_stmt: Optional[CStmt] = None
        self._write_back_stmt: Optional[CStmt] = None
        # 本构造函数是否已自动插入了父类构造调用（见_auto_super_call）
        self._has_auto_super: bool = False
        # 构造失败清理的文本（见_failure_cleanup_text与_refresh_failure_cleanup）：
        # 先登记后由_refresh_failure_cleanup追加到函数体末尾，泛型实例化时按
        # 实例化的类整体重建
        self._failure_cleanup: str = ""
        if not self._is_native:
            # 原生构造函数（声明文件中声明的内置类构造）由运行库实现，
            # 不生成分配与vtable初始化代码
            this_alloc_stmt: CStmt = CStmt(src_info, self._symbol_table, self._var_states)
            # 编译器生成的语句（见.ai_changes/0.1/209）
            this_alloc_stmt._is_generated = True
            # 使用viola$calloc清零：未被构造函数赋值的成员（尤其是继承自父类、
            # 子类__new__未设置的成员，如Exception.message）保持NULL/0，
            # 避免后续读取未初始化内存（见.ai_changes/0.1/84/91）。
            # 分配失败时报错后崩溃（见.ai_changes/0.1/206）：原先直接调用C的calloc
            # 且不判NULL，失败时下一个成员写入就是空指针写
            this_alloc_stmt.set_text(
                f"{cls.c_calling_name} {self._this_var.name} = "
                f"({cls.c_calling_name})viola$calloc(1, sizeof({cls.c_alloc_name}));")
            self.add_stmt(this_alloc_stmt)
            self._alloc_stmt = this_alloc_stmt
            # 初始化实例的TypeInfo指针，供异常捕获与动态类型转换使用
            this_vtable_stmt: CStmt = CStmt(src_info, self._symbol_table, self._var_states)
            # 编译器生成的语句（见.ai_changes/0.1/209）
            this_vtable_stmt._is_generated = True
            # wrapper/unsafe类实例记录创建线程的令牌（见.ai_changes/0.1/258二·1
            # 的答复与symbol.is_owner_tracked_class）：对象由创建它的线程持有，
            # 方法入口据此拒绝跨线程调用（见SqDef._ownership_guard_text）。
            # 只写在**入口构造函数**（本语句不进入super_init_source，见那里的
            # 过滤），`super = 父类(...)`的初始化不重置所有权。
            owner_line: str = f"\n{self._this_var.name}->{OWNER_THREAD_FIELD_NAME} = " \
                              f"{THREAD_TOKEN_FUNC}();" if is_owner_tracked_class(cls) else ""
            this_vtable_stmt.set_text(
                f"{self._this_var.name}->$refCount = 1;\n"
                f"{self._this_var.name}->$parent = NULL;\n"
                f"{self._this_var.name}->$$vtable = (void *)&{cls.name}$$vtable;"
                f"{owner_line}")
            self.add_stmt(this_vtable_stmt)
            self._vtable_stmt = this_vtable_stmt
            # 用户写的构造函数：父类的构造函数由编译器生成时可以自动调用它
            # （见.ai_changes/0.1/202一.3）。语句紧跟在vtable初始化之后、用户体
            # 之前，使父类成员先于用户体被初始化
            if not self._is_default_ctor:
                self._has_auto_super = self._auto_super_call()

    def _parent_ctor(self) -> Optional[MethodName]:
        """获取父类的构造函数声明（无父类或无构造函数时返回None）。"""
        cls: ClassName = self._decl.type.returns[0]
        parent: Optional[ClassName] = cls.parent
        if parent is None:
            return None
        return next((m for (n, _), m in parent.methods.items() if n == "__new__"), None)

    def _auto_super_call(self) -> bool:
        """尝试为父类构造由编译器生成的父类自动插入父类构造调用。

        依据.ai_changes/0.1/202一.3的答复：用户写的构造函数在"能自动调用时自动
        调用，但要求父类的构造函数必须由编译器生成"；父类的构造函数由用户
        自行定义时仍要求显式书写`super = 父类名(...);`（见_check_super_call）。

        自动调用复用默认构造函数的隐式调用规则（见_implicit_super_call_text）：
        父类无动态属性、其构造的形参全部有默认值（或不带形参）时才能以
        无实参形式调用。无法自动调用时返回False，由_check_super_call报错。
        """
        parent_ctor: Optional[MethodName] = self._parent_ctor()
        if parent_ctor is None or not getattr(parent_ctor, "is_default_ctor", False):
            return False
        super_call_text: Optional[str] = self._implicit_super_call_text()
        if super_call_text is None:
            return False
        super_call_stmt: CStmt = CStmt(self._src_info, self._symbol_table, self._var_states)
        # 编译器生成的语句（见.ai_changes/0.1/209）
        super_call_stmt._is_generated = True
        super_call_stmt.set_text(super_call_text)
        self.add_stmt(super_call_stmt)
        return True

    def _implicit_super_call_text(self, allow_dynamic_properties: bool = False) -> Optional[str]:
        """获取默认构造函数隐式调用父类构造的语句文本（无需调用时返回None）。

        编译器补的默认构造函数原先只分配对象并初始化成员：父类成员由calloc
        清零，父类构造函数若有副作用则不会执行（见.ai_changes/0.1/196二.3(b)）。

        allow_dynamic_properties 区分两个调用方（见.ai_changes/0.1/247五·D6）：
        - 用户自己写的构造函数经 _auto_super_call 自动插入：按手册"类继承"，
          仅当父类构造由编译器补出、且父类没有动态属性、形参全部有默认值时才
          自动调用，故此处保持缺省 False；
        - **编译器为子类补的默认构造函数**：手册（函数调用一节）承诺"父类构造
          的形参全部有默认值时……隐式调用该父类构造（实参取父类的默认值）——
          与父类构造没有形参时一致"，没有"父类无动态属性"的限制；父类成员正是
          由父类构造写入的，跳过会让它们停在 calloc 的零值。故该路径传 True。

        以下情形不调用（此时以无实参调用父类构造得不到与显式super调用
        相同的效果）：
        - 父类是object（没有构造函数）；
        - （仅 allow_dynamic_properties 为假时）父类声明了动态属性；
        - 父类的构造函数有形参而其中有的没有默认值（有默认值的形参取用其
          $default$<形参名>全局变量，见下）。
        """
        cls: ClassName = self._decl.type.returns[0]
        parent: Optional[ClassName] = cls.parent
        if parent is None or parent.name == "object":
            return None
        if parent.is_generic or (parent.is_generic_instance and parent.is_generic_pseudo_instance):
            # 泛型父类的构造只有在C名已经确定时才能生成调用：
            # - 泛型类的模板本身（未写明类型实参的父类）：不产生任何C定义，
            #   其构造的C名由实例化产生；
            # - 泛型类的伪实例（类型实参仍为泛型参数，如`class A::<T> extends
            #   Box::<T>`）：伪实例同样不产生C定义，其C名要等所属类实例化后
            #   才确定（见ClassName.is_generic_pseudo_instance），此处生成的
            #   文本会引用不存在的符号。
            # 泛型类的**具体实例**（如`class IntBox extends Box::<int>`，其
            # 类型实参已全部具体化）的C名与成员类型都已确定，与普通父类同等
            # 处理（见.ai_changes/0.1/203二.1）。父类是泛型类的模板时子类自身也
            # 必然是模板或非法声明，故此处不必再看cls.is_generic
            return None
        # 编译器内部字段（$refCount/$parent/$$vtable等）以$开头，用户标识符不含$，
        # 故按名称前缀即可区分"动态属性"与内部字段
        dynamic_props: list[str] = [
            name for name, prop in parent.properties.items()
            if not prop.is_static and not name.startswith("$")
        ]
        if len(dynamic_props) > 0 and not allow_dynamic_properties:
            return None
        ctor: Optional[MethodName] = next(
            (m for (n, _), m in parent.methods.items() if n == "__new__"), None)
        if ctor is None:
            return None
        if len(ctor.arg_names) > 0:
            # 有形参的父类构造：仅当其形参全部有默认值时才能隐式调用，实参取用
            # 父类的 $default$<形参名> 全局变量（其extern声明由父类生成在头文件中，
            # 见ClassDef.header_no_wrap，故跨模块也可用，见.ai_changes/0.1/199一.3）
            if any(name not in ctor.default_params for name in ctor.arg_names):
                return None
            args_text: str = ", ".join(map(
                lambda name: ctor.default_params[name].name, ctor.arg_names)) + ", "
        else:
            args_text = ""
        super_new_name: str = ctor.name.replace("$__new__", SUPER_NEW_SUFFIX, 1)
        # 调用点取回异常（见symbol.sync_exc_text）：父类构造失败时本构造必须
        # 立刻感知——否则后续语句照常执行、末尾的写回也照常发生，未构造完成的
        # 对象被交给调用方，其析构函数在这个半成品上运行（见.ai_changes/0.1/220一.19）。
        # 用户显式书写的`super = 父类名(...);`由语句侧生成同样的取回（见
        # statement.py的AssignStmt，其内容不在本文件）
        return "\n".join([
            f"{super_new_name}({args_text}({parent.c_calling_name}){self._this_var.name}, listener);",
            sync_exc_text()
        ])

    @property
    def default_param_decl_names(self) -> list[str]:
        """获取本构造函数"带默认值的形参"的全局变量声明（`<类型> <名称>`）。

        供类定义在头文件中生成它们的extern声明（见ClassDef.header_no_wrap）：
        其他模块的子类的默认构造函数隐式调用本构造时要取用这些全局变量
        （见_implicit_super_call_text与.ai_changes/0.1/199一.3）。
        """
        return [self._decl.default_params[name].type_name_pair_calling
                for name in self._decl.arg_names if name in self._decl.default_params]

    def _check_super_call(self) -> None:
        """检查用户编写的构造函数是否调用了父类的构造函数。

        手册"类继承"一节规定"在子类的构造方法中，必须调用父类的构造方法"，
        但此前只有编译器补的默认构造函数会（在父类构造可无实参调用时）隐式调用
        父类构造（见_implicit_super_call_text）：用户自己写的构造函数不调用父类
        构造时既不报错也不提示，父类构造的副作用被静默跳过——父类成员不被初始化
        （如继承Exception的子类不调用基类构造时，what()只能给出空消息，
        见viola_libs/viola/lang/exception.c），父类构造中登记的监听器也不会执行
        （见.ai_changes/0.1/199一.3的答复"应当报错"）。

        是否要求调用以"父类声明了构造函数"为准（父类的方法表中有__new__，含编译器
        补的默认构造函数）：父类没有构造函数（如抽象类、object）时无需调用。
        调用可以写在构造函数体的任意位置（含分支内），只要出现即视为已调用。
        """
        cls: ClassName = self._decl.type.returns[0]
        parent: Optional[ClassName] = cls.parent
        if parent is None or parent.name == "object":
            return
        has_ctor: bool = any(name == "__new__" for name, _ in parent.methods)
        if not has_ctor:
            return
        for stmt in _walk_statements(self._body):
            if isinstance(stmt, AssignStmt) and stmt.is_super_call:
                return
        raise CompilerException(
            f"Constructor of {symbol_module.display_type_name(cls, self._symbol_table)} must "
            f"call the parent class constructor: add "
            f"'super = {symbol_module.display_type_name(parent, self._symbol_table)}(...);'.",
            self._src_info)

    def finish(self) -> None:
        """完成构造函数，将局部this写回输出参数。

        写回之后登记"构造失败清理"（见_failure_cleanup_text）：构造函数退出时
        若对象还没有交给调用方且仍有异常在传播，则释放已初始化的成员并回收
        半成品对象（见.ai_changes/0.1/220一.19）。
        """
        if not self._is_native:
            if self._is_default_ctor:
                # 隐式调用父类构造：位于写回之前，父类构造失败时this不被写回。
                # 编译器补的默认构造不受"父类无动态属性"限制（见.ai_changes/0.1/247五·D6）
                super_call_text: Optional[str] = self._implicit_super_call_text(
                    allow_dynamic_properties=True)
                if super_call_text is not None:
                    super_call_stmt: CStmt = CStmt(self._src_info, self._symbol_table, self._var_states)
                    # 编译器生成的语句（见.ai_changes/0.1/209）
                    super_call_stmt._is_generated = True
                    super_call_stmt.set_text(super_call_text)
                    self.add_stmt(super_call_stmt)
            elif not self._has_auto_super:
                # 用户自己写的构造函数：父类构造已自动调用时无需再调用
                # （见_auto_super_call），否则必须显式调用（见_check_super_call）
                self._check_super_call()
            write_back_stmt: CStmt = CStmt(self._src_info, self._symbol_table, self._var_states)
            # 编译器生成的语句（见.ai_changes/0.1/209）
            write_back_stmt._is_generated = True
            write_back_stmt.set_text(self._write_back_text())
            self.add_stmt(write_back_stmt)
            self._write_back_stmt = write_back_stmt
            self._refresh_failure_cleanup()
        super().finish()

    def _write_back_text(self) -> str:
        """生成写回语句的文本：把新对象交给调用方的槽位，并归还槽位旧值。

        两件事：

        1. **仅在没有异常在传播时写回**（`$$exc`与listener槽位都为空）。
           原先无条件写回，于是"构造中途失败但异常只落在listener槽位上"的形状
           （父类构造初始化函数`$__new__super`失败、而调用点还没来得及取回——
           用户显式书写的`super = 父类名(...);`正是这种形状，见statement.py的
           AssignStmt）会把**未构造完成的对象**交给调用方：调用方按失败的语义
           继续处理，而那个半成品的析构函数随后在它身上运行（父类成员已被
           初始化一半，且析构函数不是"构造成功的对象"该有的处理）。不写回时
           调用方的槽位保持原样，半成品由_failure_cleanup_text回收。

           "有没有写回"由槽位是否指向本函数新分配的对象判断（`(*_this)`与
           `_thisObj`比较），**不另设局部标志**：语句可能被它之前的
           `if ($$exc) goto $$_N;`整条跳过（含同一文本里的声明），而`$$_N:`标签
           位于函数末尾的统一释放之前，被跳过的局部量会以不确定值被后续代码
           读到（实测首版用`int $$_ctorDone = 0;`标志：`$$_ctorDone`未初始化即被
           构造失败清理读，同一个探针里部分类释放、部分类泄漏）。

        2. **归还槽位旧值**（F3口径，见.ai_changes/0.1/220一.18/二.1）：调用方的
           槽位可能已经持有值——最常见的是构造函数体里的成员赋值
           `this.p = P(i);`：成员槽位就是`*_this`，第二次赋值会覆盖前一个对象。
           写回语句原先直接覆盖，被覆盖的对象每一轮泄漏一个（实测
           `scratch_M220/F3/f5_member`：100轮news=200 dels=100）。写法与赋值
           语句的F3实现（statement.py的AssignStmt._old_slot_texts）一致：写槽
           前把旧值借到C局部量（只借指针、不动计数），写槽后归还（归零才析构）。
           判据取F3两条中的后一条"槽位已不再指向旧值"：本次写回成功就是这种
           情形（新对象刚分配、不可能等于旧值），而"本次没写回"时槽位仍持有
           旧值、不能归还——槽位仍持有它、调用方的catch体可能还要读。这也避免
           了F3第一条判据（`$$exc == NULL`）在"写回因listener上有异常被跳过"
           时的误判：那时`$$exc`为空但槽位没被覆盖，归还它会让调用方手里留下
           悬垂指针。
           旧值判据与赋值语句相同：槽位所存值的类型持有对象、且不由用户手动
           管理（unsafe类的实例不参与引用计数，见手册"unsafe与wrapper"）。

        `_alloc_stmt`为None（原生构造）时本函数不会被调用；cpart类走同一文本
        （其成员释放由用户以cpart实现，见_failure_cleanup_text）。
        """
        cls: ClassName = self._decl.type.returns[0]
        releases_old: bool = type_holds_object(cls) and not cls.is_unsafe
        old_name: str = ""
        lines: list[str] = []
        if releases_old:
            # 名字用与其它临时量同一套计数器（get_counter已含`$$_`前缀）；类型是
            # 槽位所存值的类型（c_calling_name本身已含`*`，见statement.py的
            # AssignStmt._old_slot_texts，此处不再加一层）
            old_name = f"$$_old{self._symbol_table.get_counter()}"
            lines.append(f"{cls.c_calling_name}{old_name} = (*_this);")
        lines += [
            "if ($$exc == NULL && listener->exception == NULL) {",
            f"\t*_this = {self._this_var.name};",
            "}"
        ]
        if releases_old:
            release_body: str = release_text(
                old_name, f"{destructor_name(cls)}({old_name}, listener);")
            release_body = "\n".join("\t" + line for line in release_body.split("\n"))
            lines += [
                f"if ((*_this) != {old_name}) {{",
                release_body,
                f"\t{old_name} = NULL;",
                "}"
            ]
        return "\n".join(lines)

    def _failure_cleanup_text(self, cls: ClassName) -> str:
        """生成"构造失败时回收半成品对象"的C文本（无必要时返回空串）。

        对象由本构造分配（viola$calloc，见__init__），失败时从未交给调用方
        （见_write_back_text），除了本函数的局部量`_thisObj`没有任何持有者，
        故在这里释放它已初始化的成员并回收对象本身——原先两者都泄漏：实测
        `scratch_M220/agCtor/a1_basic`每轮泄漏200轮×（成员字符串+对象成员+
        对象本身）。

        释放**哪些**成员由_member_release_texts给出（与析构函数同一判据，见
        .ai_changes/0.1/220一.19的答复）：多释放一个会双重释放，少释放一个会泄漏。
        用户的__del__体**不执行**（C++口径：构造未完成的对象不跑它自己的析构），
        故这里不调用析构入口、只做"释放成员+回收对象"这一段。

        回收对象同样按引用计数（递减后归零才free）：计数值恒为1（分配处计1），
        但万一被cpart之类的用户代码另行持有，也不会被本处释放成悬垂指针；此时
        成员一并保留（对象整体留给那个持有者）。

        "对象是否已交给调用方"由槽位是否指向本对象判断（`(*_this) != _thisObj`
        即没写回，见_write_back_text；不另设局部标志及其理由见那里）。

        类为cpart类时不生成：其成员释放与对象回收由用户以cpart实现（与
        DestructorDef对cpart类的处理同一口径，见__init__）。

        渲染位置是函数体末尾的add_extra_body_text：它位于函数级统一释放
        （CleanupBlock）之后，正常返回与异常跳转两条路径都会走到，且不受
        语句尾`if ($$exc) goto ...;`的跳过影响（见SqDef._source）。
        """
        if cls.is_c_part:
            return ""
        free_texts: list[str] = _member_release_texts(
            self._this_var.name, cls, self._src_info, self._symbol_table, "\t")
        release_obj: str = release_text(
            self._this_var.name,
            "\n".join([*free_texts, f"free({self._this_var.name});"]))
        return "\n".join([
            f"if ((*_this) != {self._this_var.name} && "
            f"($$exc != NULL || listener->exception != NULL)) {{",
            *["\t" + line for line in release_obj.split("\n")],
            f"\t{self._this_var.name} = NULL;",
            "}"
        ])

    def _refresh_failure_cleanup(self) -> None:
        """按当前（可能已实例化的）类重建构造失败清理文本（见_failure_cleanup_text）。

        与DestructorDef._set_chain_tail_texts同一做法：文本渲染在函数体末尾的
        add_extra_body_text里，其内容内嵌成员类型名（泛型实例化后才是具体类型，
        见.ai_changes/0.1/111），故按"移旧加新"重建。
        """
        if self._failure_cleanup != "":
            self._extra_body_texts = [t for t in self._extra_body_texts
                                      if t != self._failure_cleanup]
        self._failure_cleanup = self._failure_cleanup_text(self._decl.type.returns[0])
        if self._failure_cleanup != "":
            self._extra_body_texts.append(self._failure_cleanup)

    def add_stmt(self, stmt: Statement) -> None:
        """向构造函数体中添加语句，检查不能直接操作 this 对象。"""
        if self._this_var in stmt.input_variables:
            raise CompilerException("Statements in constructor should be static.", stmt._src_info)
        if self._this_var in stmt.new_variables:
            raise CompilerException("The object to be created can not be assigned directly.", stmt._src_info)
        super().add_stmt(stmt)

    def rebuild_for_class(self, cls: ClassName) -> None:
        """按实例化后的类更新构造语句中的_this_cls（泛型类实例化时调用）。

        `super = 父类名(...)`语句按语句所属的类解析父类构造；语句在解析期以
        **泛型类模板**为所属类，而模板的父类是"类型实参仍为泛型参数"的伪实例，
        其构造函数的C名与实例化后的父类不同（实测：子类实例调用
        `Box0__1$__new__super...`，而实例化后的父类定义为`Box0__0$__new__...`，
        链接报未定义的函数，见.ai_changes/0.1/197）。实例化后按实际类更新，
        使父类构造解析到实例化后的父类。

        以文本形式生成的两段代码同样内嵌类信息，按实例化后的类重建：
        - 写回语句（槽位旧值的C局部量声明用实例类的C名，模板上是伪实例名）；
        - 构造失败清理（成员类型名，见_refresh_failure_cleanup与.ai_changes/0.1/111）。
        """
        super().rebuild_for_class(cls)
        for stmt in _walk_statements(self._body):
            if getattr(stmt, "_this_cls", None) is not None:
                stmt._this_cls = cls
        if self._write_back_stmt is not None:
            self._write_back_stmt.set_text(self._write_back_text())
        self._refresh_failure_cleanup()

    @property
    def this_var(self) -> LocalVariableName:
        """获取构造函数中表示当前实例的 this 变量。"""
        return self._this_var

    @property
    def super_init_name(self) -> str:
        """获取父类构造初始化函数（$__new__super）的C名称。"""
        return self._decl.name.replace("$__new__", SUPER_NEW_SUFFIX, 1)

    @property
    def super_init_declare(self) -> Optional[str]:
        """获取父类构造初始化函数的C声明。"""
        if self._is_native or self._alloc_stmt is None:
            return None
        # 头文件里的原型不写形参名（与FunctionName.as_declare同一理由，
        # 见.ai_changes/0.1/253二.4）：同名导入类的映射宏会把形参名改写为C类型名，
        # 遮蔽同一原型/函数体内对该类型的引用
        return f"void {self.super_init_name}({self._super_init_params_text(False)});"

    def _super_init_params_text(self, with_names: bool = True) -> str:
        """获取父类构造初始化函数的形参表：本类构造实参 + 待初始化的对象 + listener。

        :param with_names: 为假时只为头文件原型输出类型（C允许省略形参名）。
        """
        # 类型取自构造函数的返回类型（即本类）：泛型类的构造函数体内
        # _this_var的类型仍是泛型模板，实例化后需用实例类名
        cls: ClassName = self._decl.type.returns[0]
        if with_names:
            args_text: str = ", ".join(map(
                lambda t, x: f"{t.c_calling_name} {x}", self._decl.type.args, self._decl.arg_names))
            this_text: str = f"{cls.c_calling_name}{self._this_var.name}"
        else:
            args_text = ", ".join(map(lambda t: t.c_calling_name, self._decl.type.args))
            this_text = cls.c_calling_name
        return ", ".join(filter(lambda x: x != "", [
            args_text, this_text, f"{LISTENER_T} *listener"]))

    @property
    def super_init_source(self) -> Optional[str]:
        """获取父类构造初始化函数的C源代码。

        供子类以`super = 父类名(...)`调用：与__new__的区别是不分配对象、
        不设置vtable、不写回_this，直接在调用方已分配并已设置子类vtable的
        对象上执行本类构造体，从而初始化父类成员（见.ai_changes/0.1/107）。
        """
        if self._is_native or self._alloc_stmt is None:
            return None
        body_stmts: list[Statement] = list(filter(
            lambda stmt: stmt is not self._alloc_stmt and stmt is not self._vtable_stmt and
            stmt is not self._write_back_stmt, self._body._stmt))
        # 函数级统一释放同样按"本函数体实际渲染出的文本"过滤（见_cleanup_variables）：
        # 本函数体是构造体的子集（去掉分配/vtable/写回三条语句），其它语句的临时
        # 变量（如函数值包装体、调用结果临时变量）的声明不在本函数体里，不加过滤
        # 会为它们生成引用未声明标识符的释放代码（见.ai_changes/0.1/208）
        # body_stmts是本函数体实际输出的语句（下面按它们渲染）；_body是BlockStmt、
        # 其head_text恒为None，此前这里拼上`self._body.head_text or ""`是死代码
        # （见.ai_changes/0.1/235与234.txt二.4）：体语句的头声明由各语句自己输出，
        # 若哪天_body._stmt直接持有语句、其头声明会被静默丢弃——那时代码读取的
        # 语句对象就是body_stmts里的同一批，头声明同样由stmt.text输出，仍然成立
        super_body_text: str = "\n".join(
            filter(lambda line: line != "",
                   list(map(lambda stmt: stmt.text, body_stmts))))
        cleanup: str = CleanupBlock(self._src_info, self._symbol_table, self._var_states,
                                    self._cleanup_variables(super_body_text)).text
        # _body.head_text同样是死代码（_body是BlockStmt、其head_text恒为None，
        # 见上）：体语句的头声明由包裹它们的嵌套块自己输出。
        # 形参/局部量与构造函数体相同，同样要加宏保护（.ai_changes/0.1/253二.4）
        return self._macro_guarded_source("\n".join(filter(lambda line: line != "", [
            f"void {self.super_init_name}({self._super_init_params_text()}) {{",
            f"\t{EXCEPTION_T_NAME} *$$exc = listener->exception;",
            frame_depth_record_text(),
            "\n".join(map(lambda stmt: stmt.text, body_stmts)),
            cleanup,
            # 与其它函数体同一处理：退出前把本函数遗留的A栈标记弹回入口深度
            # （见frame_depth_restore_text与.ai_changes/0.1/207五.2）
            frame_depth_restore_text(),
            "}"
        ])))

    def instantiation(self, cls_decl: ClassName, type_args: dict[GenericArgument, TypeName]) -> "ConstructorDef":
        """实例化构造函数：重建分配语句与vtable初始化语句（使用实例类的C名称）。"""
        new_def = super().instantiation(cls_decl, type_args)
        inst_cls: TypeName = new_def._decl.type.returns[0]
        this_alloc_stmt = CStmt(new_def._src_info, new_def._symbol_table, new_def._var_states)
        # 编译器生成的语句（见.ai_changes/0.1/209）
        this_alloc_stmt._is_generated = True
        # 常量实参的泛型类实例走这里（不经过__new__的分配语句）：同样走运行库的
        # 分配函数，分配失败时报错后崩溃（见.ai_changes/0.1/206）。清零与不实例化的
        # 路径一致（viola$calloc）：构造失败清理（见_failure_cleanup_text）要读
        # 半成品对象的成员槽位，未赋值的成员必须是NULL，否则会按野指针递减与
        # 解引用（见.ai_changes/0.1/220一.19）
        this_alloc_stmt.set_text(
            f"{inst_cls.c_calling_name} {new_def._this_var.name} = "
            f"({inst_cls.c_calling_name})viola$calloc(1, sizeof({inst_cls.c_alloc_name}));")
        this_vtable_stmt = CStmt(new_def._src_info, new_def._symbol_table, new_def._var_states)
        # 编译器生成的语句（见.ai_changes/0.1/209）
        this_vtable_stmt._is_generated = True
        # 创建线程令牌随实例类重建（见.ai_changes/0.1/258二·1与is_owner_tracked_class）
        owner_line: str = f"\n{new_def._this_var.name}->{OWNER_THREAD_FIELD_NAME} = " \
                          f"{THREAD_TOKEN_FUNC}();" if is_owner_tracked_class(inst_cls) else ""
        this_vtable_stmt.set_text(
            f"{new_def._this_var.name}->$refCount = 1;\n"
            f"{new_def._this_var.name}->$parent = NULL;\n"
            f"{new_def._this_var.name}->$$vtable = (void *)&{inst_cls.name}$$vtable;"
            f"{owner_line}")
        new_def._body._stmt[0] = this_alloc_stmt
        new_def._body._stmt[1] = this_vtable_stmt
        # 同步更新父类构造初始化函数的排除引用（其体由_body语句生成）
        new_def._alloc_stmt = this_alloc_stmt
        new_def._vtable_stmt = this_vtable_stmt
        return new_def


class DestructorDef(SqDef):
    """析构函数定义，用于释放类的实例资源。

    每个类的析构由**两个**C函数承担（C++口径，见.ai_changes/0.1/218二.5）：

    - `$__del__super`链：只含本类的体（用户书写的`__del__`体、或未书写时的空体），
      末尾转交父类的链（与构造侧的`$__new__super`同一套机制）。入口按继承链逐级
      调用它，于是"最派生的体在前、各基类的体在后"各执行**恰好一次**——与释放点
      用的是哪一级的静态类型无关。
    - 入口（方法名本身，即`<类名>$__del__$_0`，$$vtable的$del槽位与各释放点调用的
      名字）：虚分派转发（对象的实际类型不是本类时转交其入口并返回，此时本类的体
      不执行，避免"以基类类型释放"重复跑基类体）+ 调用本类的链 + 释放非unsafe成员
      并回收对象。

    体在链函数里渲染（SqDef的渲染机制，见_source的name_override），入口只是文本。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable,
                 namespace: list[NamespaceName], cls_name: str) -> None:
        """
        初始化析构函数定义，生成释放对象属性的清理代码。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param var_states: 变量状态表。
        :param namespace: 命名空间路径。
        :param cls_name: 类名。
        """
        super().__init__(src_info, symbol_table, var_states, namespace, f"{cls_name}.__del__", [])
        cls = self._symbol_table[cls_name, None]
        if not isinstance(cls, ClassName):
            raise CompilerException(f"Name {cls_name} is not a class.", src_info)
        self._cls: ClassName = cls
        self._this_var: LocalVariableName = LocalVariableName(self._src_info, self._decl.arg_names[0],
                                                              self._decl.arg_types[0])
        self._chain_name: str = self._destructor_super_name(self._decl.name)
        # 链函数末尾的两段文本（见_set_chain_tail_texts）：父类链转交、异常合并。
        # 前者恒有（无父类链时为空串），后者只在"体异常由本类自己管"时才有
        self._chain_parent_text: str = ""
        self._chain_merge_text: str = ""
        self._uses_exception_guard: bool = False
        # 入口函数的体（"虚分派转发+调用$__del__super链+释放非unsafe成员+回收对象"）。
        # 本类的**体**不在这里：它由SqDef的渲染机制输出到链函数里（见source），
        # 入口只是"转发→跑整条链→回收"。wrapper/unsafe类的用户体在其后陆续加入
        # （不影响本文本），故构造时即可确定
        self._entry_text: str = ""
        if cls.is_c_part or self._is_native:
            # cpart类的析构由用户以cpart实现；原生声明的__del__（如运行库的
            # viola.io.file、viola.lang.string，以`;`给出、C侧实现）其成员释放与
            # 对象回收由运行库负责，编译器再生成同名函数会与运行库的实现重名
            # （wrapper类的__del__经ClassName.add_method命名为
            # 类名$__del__$_0，与运行库的C函数同名，见.ai_changes/0.1/216二.11(d)）
            return
        self._entry_text = self._entry_body_text(cls)

    @staticmethod
    def _destructor_super_name(entry_name: str) -> str:
        """由析构入口/方法的C名得到`$__del__super`链的C名。

        与构造侧的`$__new__super`同一套命名（见ConstructorDef.super_init_name）：
        把`$__del__`换成`$__del__super`，保留泛型实例等的重载序号后缀
        （如`Box__1$__del__$_0$_0` → `Box__1$__del__super$_0$_0`）。
        """
        return entry_name.replace("$__del__", "$__del__super", 1)

    @property
    def chain_name(self) -> str:
        """获取本类`$__del__super`链函数的C名（不含实参与分号）。"""
        return self._chain_name

    def _entry_body_text(self, cls: ClassName) -> str:
        """生成入口函数的体：转发前缀 + 自持一份计数 + 链调用 + 成员释放与对象回收。

        入口在体运行期间**自持一份计数**（见.ai_changes/0.1/220四）：析构入口被调用时
        对象的计数已经是0（正是"减到0"才调用的它），体内任何"临时增删一对计数"的
        操作在减回0时都会再次触发本入口。尾递归的方法在入口处自持其对象形参、并在
        退出处归还（见SqDef._source的tail_object_params）正是这样一对：析构体调用
        它就会无限递归到栈溢出（实测rc=3221225725，见探针f17_taildtor2）。自持一份
        后，体内任何增删对都不会把计数打到0，析构不会重入。

        归还（见_release_own_hold_text）位于成员释放之前且是**裸的**递减：归零也不
        分派析构（对象马上要free），故"计数归零才释放"的既有判据（_member_free_text
        的`$refCount == 0`）在归还后读到的值与自持之前相同。

        自持位于**转发前缀之后**：对象的实际类型不是本类时，前缀转交实际类型的入口
        并返回，本类的体不执行也就不需要自持（对方的入口自己会自持）。
        """
        return "".join([
            self._forward_text(cls),
            retain_text(self._this_var.name) + "\n",
            self._chain_call_text(),
            self._member_free_text(cls)
        ])

    def _release_own_hold_text(self) -> str:
        """生成本入口归还"自持的那一份计数"的语句文本（见_entry_body_text）。

        用**裸的**递减：此处归还的是入口自持的份额，归零是常态（最后一个持有者释放
        对象时入口被调用），若照release_text在归零时执行释放语句，就会把本入口自己
        再调一遍（无限递归）。对象是否回收由紧随其后的`$refCount == 0`判据决定。
        """
        return f"if ({self._this_var.name}) {{ " \
               f"{REFCOUNT_DEC_FUNC}(&({self._this_var.name})->$refCount); }}"

    def _chain_call_text(self) -> str:
        """生成"调用本类链"的语句文本（入口函数里用；链在链函数里由体自身转交）。"""
        return f"{self._chain_name}({self._this_var.name}, listener);\n"

    def _parent_chain_call_text(self) -> str:
        """生成"转交父类`$__del__super`链"的语句文本（无父类链时为空串）。

        父类为运行库的原生类（含object）或cpart类时没有链可转交——其清理由
        运行库负责（原生`__del__`由C实现，见viola.lang.exception.Exception）；
        父类若没有析构方法（接口等）同样无链可转交。
        """
        cls: ClassName = self._cls
        parent: Optional[ClassName] = cls.parent
        if parent is None or parent == Object or parent.is_c_part:
            return ""
        del_method = next((m for (n, _), m in parent.methods.items() if n == "__del__"), None)
        if del_method is None or del_method.is_native or del_method.is_abstract:
            # 原生声明（`;`，C侧实现）与抽象声明都没有编译器生成的链
            return ""
        parent_chain: str = self._destructor_super_name(del_method.name)
        if parent_chain == self._chain_name:
            # 名字里没有`$__del__`可替换时`_destructor_super_name`原样返回：此时
            # 转交会调回自己（无限递归），宁可不转交（两侧体都不执行比栈溢出好）
            return ""
        # 链函数的形参是**父类**的指针，传本类的`_this`须显式转换（与构造侧的
        # `$__new__super`调用同一写法，见_implicit_super_call_text）：C不允许
        # 在不相容的指针类型之间隐式转换，gcc 14起按错误报出
        # （`passing argument 1 of ... from incompatible pointer type`）
        return f"{parent_chain}(({parent.c_calling_name}){self._this_var.name}, listener);"

    @property
    def source(self) -> str:
        """获取析构函数的源代码文本（链函数 + 入口函数 + 异步包装体）。"""
        rename_define: str = rename_define_text(self._decl.self_name, self._decl.name)
        if self._entry_text == "":
            # cpart类与原生声明：无编译器生成的实现（见__init__）
            return "\n".join([self._source(True), rename_define])
        # 链函数、入口函数与异步包装体一起加宏保护（见_macro_guarded_source）：
        # 三者都含同一批形参/局部量名，且链文本不能中途恢复宏（见_async_source）
        return self._macro_guarded_source("\n\n".join([
            # 链函数：本类的体（渲染机制与普通sq一致，只是换成链的C名）
            self._source(True, name_override=self._chain_name),
            # 入口实现：纯文本（转发、链调用、成员释放与回收）
            self._entry_impl_source(),
            # 入口：所有权检查/委托 + 转交实现（见_entry_impl_name）
            self._entry_source(),
            self.async_source(),
            rename_define
        ]))

    def _destructor_delegation_class(self) -> Optional[ClassName]:
        """获取需要把析构体委托给所有者线程的类（不适用时None）。

        判据与方法的守卫相同（见SqDef._ownership_target_class的开头两段）：
        受管类自身，或动态类型可能是受管子类的普通类。析构入口按**动态类型**
        取令牌（viola$lang$objectOwnerToken）：基类静态类型释放派生实例时，
        入口本来就要先虚分派，令牌也应按对象的实际类型取。
        """
        if self._entry_text == "" or self._is_native:
            return None
        cls: ClassName = self._cls
        if isinstance(cls, ClassName) and (is_owner_tracked_class(cls)
                                          or may_have_tracked_dynamic_type(cls)):
            return cls
        return None

    def _entry_impl_name(self) -> str:
        """获取析构入口"去检查实现"的C名（见_destructor_delegation_support_text）。

        入口被拆成两层：公开的`<类名>$__del__$_0`（所有权检查 + 委托）与本文本
        单元内static的`...$$_impl`（转发前缀+链调用+成员释放+回收）。委托适配
        函数调用**实现**而不是入口：所有者不可用时"就地执行"不会再走一遍检查，
        否则`delegateDestructor`的兜底会递归到栈溢出（实测0xC00000FD）。
        """
        return f"{self._decl.name}$$_impl"

    def _destructor_delegation_support_text(self) -> str:
        """获取析构入口"代为执行"所需的文件作用域辅助文本（见259三.2）。

        与方法的适配函数同形：把对象指针转回本类的静态类型后调用入口的**实现**
        （见_entry_impl_name）。析构体因而在所有者线程上完整执行（体里的
        this.xxx()调用自然通过所有权守卫），其它线程的释放点阻塞等待——这就是
        答复(iii)"释放点一律回到所有者线程执行"的落实。
        """
        cls: Optional[ClassName] = self._destructor_delegation_class()
        if cls is None:
            return ""
        thunk_name: str = f"{self._decl.name}$$_delegThunk"
        return "\n".join([
            f"static void {self._entry_impl_name()}({cls.c_calling_name}, "
            f"viola$threads$Listener *);",
            f"static void {thunk_name}(void *$$_delegArgs, void *$$_delegRets, "
            f"viola$threads$Listener *$$_listener) {{",
            "\t(void)$$_delegRets;",
            f"\t{self._entry_impl_name()}(({cls.c_calling_name})$$_delegArgs, $$_listener);",
            "}"
        ])

    @property
    def outer_text(self) -> Optional[str]:
        """获取析构函数的外层代码文本（链体的外层文本 + 入口的委托适配函数）。"""
        base: Optional[str] = super().outer_text
        delegation_support: str = self._destructor_delegation_support_text()
        parts: list[str] = [x for x in (base, delegation_support) if x is not None and x != ""]
        return "\n".join(parts) if len(parts) > 0 else None

    def _entry_delegation_guard_text(self) -> str:
        """获取析构入口最前面的"回到所有者线程执行"检查文本（见259三.2）。"""
        cls: Optional[ClassName] = self._destructor_delegation_class()
        if cls is None:
            return ""
        this_name: str = self._this_var.name
        thunk_name: str = f"{self._decl.name}$$_delegThunk"
        what: str = f"{display_type_name(cls, self._symbol_table)}.__del__"
        return "\n".join([
            "{",
            f"\tviola$lang$uint64 $$_ownerToken = viola$lang$objectOwnerToken({this_name});",
            "\tif ($$_ownerToken != 0 && $$_ownerToken != "
            f"{THREAD_TOKEN_FUNC}()) {{",
            f"\t\tviola$threads$delegateDestructor($$_ownerToken, {thunk_name}, "
            f"{this_name}, listener, {c_string_literal(what)}, "
            f"{source_file_literal(self._src_info)}, {self._src_info.lineno});",
            "\t\treturn;",
            "\t}",
            "}"
        ])

    def _entry_source(self) -> str:
        """获取入口函数的源代码文本（形参表与链相同）。

        入口拆成两层（见_entry_impl_name）：公开入口只做"回到所有者线程执行"的
        检查/委托，然后把调用转交给同文件内的实现函数；实现函数是原先的入口体
        （转发前缀+链调用+成员释放+回收）。这样委托适配函数可以在所有者不可用
        时就地调用实现而不重入检查。
        """
        return "\n".join([
            self._decl.as_define_name() + " {",
            *filter(lambda x: x != "", [self._entry_delegation_guard_text()]),
            f"\t{self._entry_impl_name()}({self._this_var.name}, listener);",
            "}"
        ])

    def _entry_impl_source(self) -> str:
        """获取析构入口实现函数的源代码文本（见_entry_impl_name）。

        成员释放的文本里可能有"释放点合并异常"的代码（见symbol.sync_exc_text），
        故与其它函数一样声明`$$exc`并给出$$cleanup标签。
        """
        cls: ClassName = self._cls
        return "\n".join([
            f"static void {self._entry_impl_name()}({cls.c_calling_name} "
            f"{self._this_var.name}, {LISTENER_T} *listener) {{",
            f"\t{EXCEPTION_T_NAME} *$$exc = listener->exception;",
            frame_depth_record_text(),
            _indent_lines(self._entry_text, 1),
            label_text(FUNCTION_CLEANUP_LABEL),
            frame_depth_restore_text(),
            "}"
        ])

    @property
    def header_no_wrap(self) -> str:
        """获取本函数在头文件中的声明（含链函数的声明，供子类转交）。"""
        result: str = super().header_no_wrap
        if self._entry_text == "":
            return result
        entry_declare: str = self._decl.as_declare()
        if not entry_declare.startswith("void " + self._decl.name):
            # 泛型模板等：as_declare给的是注释占位（"// GENERIC FUNCTION ..."），
            # 没有可替换的名字，也就没有要声明的链（模板不生成C代码）
            return result
        chain_declare: str = entry_declare.replace(
            "void " + self._decl.name, "void " + self._chain_name, 1) + ";"
        return "\n".join([result, chain_declare])

    def finish(self) -> None:
        """完成析构函数定义。

        wrapper类与unsafe类的体在"CALL FINISH"之前填好。链函数的末尾接上"转交
        父类链"的调用（见_set_chain_tail_texts；用户未书写__del__时体为空，链函数
        只含该转交调用，见.ai_changes/0.1/216二.11(a)(b)(c)）。
        """
        super().finish()
        if self._entry_text == "":
            # cpart类与原生声明：没有编译器生成的实现，不产生任何文本
            return
        # 析构体要同时满足两件事（219）：
        #  (a) **进入体时**正在传播的异常不截断体（216二.12：展开路径上体必须跑完，
        #      wrapper/unsafe的成员释放与对象回收都在体之后的尾部）；
        #  (b) **体自身**（含体内调用）抛出的异常与普通函数一样在调用点截断后续
        #      语句，并成为主异常（219六：原先体照常跑完，后续语句继续执行并把
        #      失败调用的零值当作结果用）。
        # 两者由"进入时把槽位里的在飞异常取到局部变量、跑完再合并回来"区分：
        # 体运行在"无在飞异常"的状态下，(b)由各语句尾原有的跳转（`if ($$exc)
        # goto ...;`，由块finish设置——故必须在super().finish()之后才定下）实现；
        # (a)由"体开始时$$exc为NULL"实现（见_exception_guard_prelude_text）。
        # 异步包装体（_async_body）不动：它是"解参数元组→调用同步实现→复制返回值"
        # 的跳板，其语句标记是跳板自身的控制流（同步调用失败后不再复制返回值），
        # 与"析构体跑完"无关；析构体本身由同步实现执行，那里已处理。
        self._uses_exception_guard = self._body.tail_recursive_mark is None
        if not self._uses_exception_guard:
            # 尾递归的析构体（体末尾自调用）：链函数的循环回跳会重新执行
            # prelude，局部变量会重复声明，故退回216的"移除体的全部跳转"——
            # 此时(b)不成立（体照常跑完），是已知的旧口径
            suppress_body_jump_marks(self._body)
        else:
            self.add_front_body_text(self._exception_guard_prelude_text())
        self._set_chain_tail_texts()

    def _set_chain_tail_texts(self) -> None:
        """重建链函数末尾的两段文本（见finish）：转交父类链、异常合并。

        两者都渲染在**函数级清理之后**（add_extra_body_text），故正常返回、
        `return`跳转（跳到函数的清理标签）与异常跳转三条路径都恰好执行一次。
        "转交父类链"是**析构必达**的尾部：体抛出异常时也要执行——父类的体与
        （经父类体转交的）更上层父类的体不能因为子类的体抛出而跳过。原先它是体
        里的最后一条语句（体抛出时其前一条语句尾的`if ($$exc) goto <清理>;`会
        跳过它，见.ai_changes/0.1/219六的探针x1b_parent），故移到清理路径之外。

        合并文本排在父类链之后：父类链自己（或未捕获的）异常同样按"后抛优先"
        合并（见_exception_guard_merge_text）。

        泛型类实例化时父类的真实C名才确定（见rebuild_for_class），故两段文本可
        重建：旧的两段先从列表移出，新的按同一顺序追加（顺序即渲染顺序）。
        """
        if self._chain_parent_text != "":
            self._extra_body_texts = [t for t in self._extra_body_texts
                                      if t != self._chain_parent_text]
        if self._chain_merge_text != "":
            self._extra_body_texts = [t for t in self._extra_body_texts
                                      if t != self._chain_merge_text]
        self._chain_parent_text = self._parent_chain_call_text()
        self._chain_merge_text = self._exception_guard_merge_text() \
            if self._uses_exception_guard else ""
        if self._chain_parent_text != "":
            self._extra_body_texts.append(self._chain_parent_text)
        if self._chain_merge_text != "":
            self._extra_body_texts.append(self._chain_merge_text)

    def _exception_guard_prelude_text(self) -> str:
        """生成析构体"进入时把在飞异常取走"的文本（见finish）。

        读`$$exc`（链函数的序言已把槽位里的在飞异常取入该缓存）存到局部变量，
        再把缓存与槽位清空：体于是运行在"没有在飞异常"的状态下——语句尾的
        `if ($$exc) goto <清理>;`只在体自己抛出时才触发（见Statement.text），
        体不会因为"进入时就在传播的那条"而只跑第一条语句（216二.12）。

        取走槽位里的那一份引用即由本函数持有（不增计数）：合并时原样放回槽位，
        或经运行库raise转交给上下文链（见_exception_guard_merge_text）。
        """
        return "\n".join([
            f"\t{EXCEPTION_T_NAME} *$$_dtorEntryExc = $$exc;",
            "\t$$exc = NULL;",
            "\tlistener->exception = NULL;"
        ])

    def _exception_guard_merge_text(self) -> str:
        """生成析构体"把进入时那条合并回来"的文本（见finish与prelude）。

        位于函数级清理之后（add_extra_body_text），故正常返回、`return`跳转与
        异常跳转三条路径都恰好执行一次。

        体内（含父类链）抛出的异常成为**主异常**，进入析构时正在传播的那条退到
        `what()`的上下文链上——与"后抛优先 + 上下文链"的既有口径一致（见开发
        疑问记录215二.3/216二.10）。合并走运行库的raise（手动suppress+release
        的写法在实测中会双重释放，见symbol.sync_exc_text的说明）：槽位先改回
        指向进入时那条（不改变任何计数），再以体内那条为主异常上报。

        体未抛出（槽位仍为空）时把进入时那条原样放回槽位，继续按原样传播。
        体内重抛的正是进入时那条（同一对象）时不挂链（挂上会成自环，运行库的
        raise对"previous == exc"同样不挂），只把槽位保持为该对象。
        """
        return "\n".join([
            "\tif (listener->exception != NULL && listener->exception != $$_dtorEntryExc) {",
            f"\t\t{EXCEPTION_T_NAME} *$$_dtorBodyExc = listener->exception;",
            "\t\tlistener->exception = $$_dtorEntryExc;",
            f"\t\t{RAISE_EXC_FUNC}(listener, $$_dtorBodyExc);",
            "\t\t$$exc = listener->exception;",
            "\t} else {",
            "\t\t$$exc = $$_dtorEntryExc;",
            "\t\tlistener->exception = $$_dtorEntryExc;",
            "\t}",
        ])

    def _forward_text(self, cls: ClassName) -> str:
        """生成虚析构的转发前缀：对象的实际类型不是本类时转交其析构函数。

        以基类类型持有派生类对象时（如`Base b = Derived();`），释放代码按变量的
        静态类型调用Base的析构函数；本前缀据对象的$$vtable判断其实际类型，不同则
        经虚析构入口$del转交实际类型的析构函数，使派生类的成员也被释放。
        实际类型的析构函数（$$vtable即本类的TypeInfo）不会再次转发，故每个对象
        只会执行最派生类的析构函数一次（见.ai_changes/0.1/170(a)）。

        $$vtable为NULL的对象（运行库的原生类等未参与虚分派者）沿用本类析构。
        """
        cls: ClassName
        if not cls.has_vtable_property:
            # 结构体中没有$$vtable字段（如编译器内置的string类型），无法分派
            return ""
        del_slot: str = f"(({TYPE_INFO_T} *){self._this_var.name}->$$vtable)"
        return "\n".join([
            f"if ({self._this_var.name}->$$vtable != NULL",
            f"\t\t&& {self._this_var.name}->$$vtable != (void *)&{cls.name}$$vtable",
            f"\t\t&& {del_slot}->$del != NULL) {{",
            f"\t((void (*)(void *, {LISTENER_T} *)){del_slot}->$del)({self._this_var.name}, listener);",
            "\treturn;",
            "}",
            ""
        ])

    def _member_free_text(self, cls: ClassName) -> str:
        """生成释放类实例成员属性的代码文本。

        泛型类的方法体在实例化后由SqDef.instantiation重建，但本段代码是
        在构造时以文本形式生成的，成员类型中的泛型参数不会随之替换
        （如Array::<T>的成员T$$array会残留为T$$array，见.ai_changes/0.1/111），
        故实例化时以实例化后的类重新生成本文本（rebuild_for_class）。

        "哪些成员被释放"的判据在_member_release_texts里（与构造失败清理共用，
        见.ai_changes/0.1/220一.19）。
        """
        free_texts: list[str] = _member_release_texts(
            self._this_var.name, cls, self._src_info, self._symbol_table, "\t\t")
        free_text: list[str] = [
            # 先归还入口自持的那一份计数（裸递减，见_entry_body_text）：归零也不分派
            # 析构，紧随其后的判据据此决定是否回收对象
            self._release_own_hold_text(),
            f"if ({self._this_var.name}->$refCount == 0) {{",
            f"\tif ({self._this_var.name}->$parent) {{",
            f"\t\t((viola$lang$uint32 *){self._this_var.name}->$parent)[0]--;",
            "\t} else {",
            *free_texts,
            *self._suppressed_chain_release_texts(cls),
            f"\t\tfree({self._this_var.name});",
            f"\t\t{self._this_var.name} = NULL;",
            "\t}"
            "}"
        ]
        return "\n".join(free_text)

    def _suppressed_chain_release_texts(self, cls: ClassName) -> list[str]:
        """获取释放"被抑制的异常链"的语句文本（仅异常子类，见.ai_changes/0.1/229五.7）。

        只有继承自运行时异常基类`Exception`的类才有这条链（`$suppressedNext`由
        运行库的异常构造与`suppress`/`raise`/`raiseWithContext`写入，且链上的异常
        由链持有一份计数）。**运行库自己的**析构（`exceptionDelete`）已经释放它，
        而**编译器生成的**异常子类析构走的是本段代码——改前只释放`message`就
        `free`，挂在用户异常子类上的上下文连同其message一起泄漏（WSL+LSan实测
        72B/次；本轮catch体内throw的上下文链使这条路径变得常见，见
        .ai_changes/0.1/229一.34/五.7）。
        非异常类返回空列表。对象的C类型是子类而函数按基类指针取（布局镜像，
        见.ai_changes/0.1/228），故补一个显式C转换——gcc 14+对隐式赋值是错误。
        """
        parent: Optional[ClassName] = cls.parent
        seen: set[int] = set()
        while parent is not None and id(parent) not in seen:
            if parent is symbol_module.ExceptionTypeName:
                # listener一并传入：链上用户异常子类的析构要经它转交实际类型
                # （成员释放与用户__del__），改前只传对象、NULL路径跳过转发
                # （.ai_changes/0.1/247五·1）
                return [f"\t\t{symbol_module.RELEASE_SUPPRESSED_CHAIN_FUNC}("
                        f"({symbol_module.EXCEPTION_T} *){self._this_var.name}, listener);"]
            seen.add(id(parent))
            parent = parent.parent
        return []

    def rebuild_for_class(self, cls: ClassName) -> None:
        """按实例化后的类重建成员释放代码（泛型类实例化时调用）。"""
        if self._entry_text == "":
            return
        self._cls = cls
        # 链的C名随实例化的方法名（带重载序号）而变，入口文本里的链调用一并重建
        self._chain_name: str = self._destructor_super_name(self._decl.name)
        self._entry_text = self._entry_body_text(cls)
        # "转交父类链"的文本按实例化后的父类重写：模板上算出的文本引用的是父类
        # **伪实例**的C名（如实测的`GBase__0$__del__super$_0$_0$_0((GBase__0 *)_this,
        # listener)`——伪实例不生成C代码，该名字与类型都不存在），实例化后父类的
        # 真实C名才确定（与构造侧的`$__new__super`同一问题，见ConstructorDef.
        # rebuild_for_class）。该文本渲染在链函数的末尾（见_set_chain_tail_texts），
        # 不在语句树里，故按"移旧加新"重建
        self._set_chain_tail_texts()


class FnDef(SqDef):
    """函数定义（fn），使用 FnBlockStmt 作为函数体支持声明排序。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable,
                 namespace: list[NamespaceName], name: str, arg_types: list[str],
                 decl: Optional[FunctionName] = None) -> None:
        """
        初始化函数定义。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param var_states: 变量状态表。
        :param namespace: 命名空间路径。
        :param name: 函数名。
        :param arg_types: 参数类型列表。
        :param decl: 可选的函数声明（匿名闭包）。
        """
        super().__init__(src_info, symbol_table, var_states, namespace, name, arg_types, decl)
        self._body: FnBlockStmt = FnBlockStmt(self._src_info, self._symbol_table, var_states)
        # 见SqDef.__init__：函数体的局部变量名登记表随函数体块替换而重建
        self._body.set_function_scope_names(FunctionScopeNames())


class CPartSqDef(SqDef):
    """C 语言兼容的函数定义（与 extern "C" 配合使用）。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable,
                 namespace: list[NamespaceName], name: str, arg_types: list[str]) -> None:
        super().__init__(src_info, symbol_table, var_states, namespace, name, arg_types)

    def add_stmt(self, stmt: CStmt) -> None:
        """向函数体中添加 C 语句。"""
        self._body.add_stmt(stmt)

    def finish(self) -> None:
        super().finish()
        self._body.remove_mark()
        self._body.remove_jump_mark()

    @property
    def source(self) -> str:
        """获取 C 兼容函数的源代码文本（含 extern "C" 包装）。"""
        rename_define: str = rename_define_text(self._decl.self_name, self._decl.name)
        return "\n".join([
            "#ifdef __cplusplus",
            "extern \"C\" {",
            "#endif",
            self._source(False),
            rename_define,
            "#ifdef __cplusplus",
            "}",
            "#endif"
        ])


class CppSqDef(CPartSqDef):
    """C++ 兼容的函数定义（不含 extern "C" 包装）。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable,
                 namespace: list[NamespaceName], name: str, arg_types: list[str]) -> None:
        super().__init__(src_info, symbol_table, var_states, namespace, name, arg_types)

    def add_stmt(self, stmt: CStmt) -> None:
        """向函数体中添加 C 语句。"""
        self._body.add_stmt(stmt)

    @property
    def source(self) -> str:
        """获取 C++ 兼容函数的源代码文本。"""
        rename_define: str = rename_define_text(self._decl.self_name, self._decl.name)
        return "\n".join([
            self._source(True),
            rename_define
        ])


def module_async_wait_text(listener_restores: list[tuple[str, list[str], list[str], list[str]]],
                           guard_with_exc: bool = False) -> str:
    """生成"等待模块级async任务"的C文本（.ai_changes/0.1/248二.1、249二.1/二.7）。

    模块级`async int64 V = slow(5);`原先只入队、没有任何等待点：模块初始化函数
    （__global__）返回后V仍是0，任务异常也无人取回。248轮为它定义等待点；249轮
    按用户答复把等待点从"初始化最后"改为"首次使用处"（见SourceFile.
    _insert_module_async_waits，等待插在使用该变量的模块级语句之前），本函数
    同时供首次使用处与模块末尾兜底两处使用（后者只等没有被任何语句用到的
    监听器）。

    形状与函数体内块的末尾等待（statement.BlockStmt.finish）一致：
    - `if (listener$$_call != NULL)`：实参求值失败时任务未入队、结构体保持
      NULL，等待须跳过（waitListener对未完成的监听器会死等）；
    - `async_wait_exc_text`：取回任务异常并合并槽位上已有的异常（后抛优先 +
      上下文链）；取回的异常留在本函数的$$exc与listener上，模块初始化返回后
      由入口的"未捕获异常"路径报告（与其他模块初始化期异常同一出口）；
    - 释放调用结构体并置空：同一监听器只等待一次；
    - 返回值复制（restores）：把返回元组的成员写回模块变量。

    guard_with_exc（249二.7）：模块末尾的兜底等待以`$$exc == NULL`为条件——
    初始化已经失败时跳过等待，任务异常留给进程退出的"未等待任务"兜底报告，
    不再与正在传播的初始化异常合并（用户答复"初始化失败就跳过等待"）。
    首次使用处的等待不传该参数：它位于模块级语句之间，前面语句失败时块生成
    的异常分发（`if ($$exc) goto $$cleanup;`）已经跳过它。

    返回值复制以"本次调用已执行"（等待文本执行到即置1，记进监听器命名的
    `$$_executed`标志）为条件：调用没执行（实参求值失败、未入队，等待文本
    不执行、标志保持0）时模块变量保留旧值；执行了则照常复制，任务失败也
    复制其返回元组里已有的值（含部分返回值），与同步调用抛出后槽位保留
    被调方已写值的口径一致（.ai_changes/0.1/253二.2回退了251的"整体不写"，
    值是否可信由任务异常照常传播保证）。元组释放（releases）不受影响，始终
    执行。等待前后槽位上本就持有异常的情形不影响该判据（标志只看调用是否
    执行）。
    """
    parts: list[str] = []
    for listener, restores, releases, successes in listener_restores:
        executed_name: str = f"{listener}$$_executed"
        restore_guard: list[str] = []
        if len(restores) > 0 or len(successes) > 0:
            restore_guard = [f"\tif ({executed_name}) {{"] + \
                            ["\t\t" + line for line in restores + successes] + ["\t}"]
        parts.append("\n".join([
            f"if ({listener}$$_call != NULL) {{",
            "\t" + symbol_module.async_wait_exc_text(
                f"{LISTENER_WAIT_FUNC}({listener})", executed_name).replace("\n", "\n\t"),
            f"\tfree({listener}$$_call);",
            f"\t{listener}$$_call = NULL;",
            "}",
            # 复制放在守卫之外（标志为真才写）：托管调用的就地等待
            # （_managed_inline_wait_text）已把调用结构体置空并置位标志，
            # 此处必须仍能执行复制。
            *restore_guard] + releases))
    text: str = "\n".join(parts)
    if guard_with_exc and text != "":
        return "\n".join([
            "if ($$exc == NULL) {",
            "\t" + text.replace("\n", "\n\t"),
            "}"
        ])
    return text


class GlobalDef(CPartSqDef):
    """全局初始化函数定义，用于模块的全局初始化代码。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable, namespace: list[NamespaceName]) -> None:
        """
        初始化全局函数定义。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param var_states: 变量状态表。
        :param namespace: 命名空间路径。
        """
        super().__init__(src_info, symbol_table, var_states, namespace, "__global__", [])

    @property
    def is_global_init(self) -> bool:
        """见Definition.is_global_init：模块的全局初始化函数恒为本定义。"""
        return True

    def add_stmt(self, stmt: CStmt) -> None:
        """向全局初始化函数中添加语句，移除其调试标记与异常跳转。"""
        stmt.remove_mark()
        stmt.remove_jump_mark()
        super().add_stmt(stmt)

    def finish(self) -> None:
        super().finish()
        self._body.remove_mark()

    @property
    def header_no_wrap(self) -> str:
        """获取全局函数未经包装的头文件声明。"""
        return self._decl.as_declare() + ";"

    @property
    def header(self) -> str:
        """获取全局函数在头文件中的声明文本。"""
        result: list[str] = [
            f"#if _VIOLA_IMPORT_{self._import_name} || _VIOLA_IMPORT_{self._import_all} || _VIOLA_IMPORT_{self._import_module}",
            f"#ifndef _VIOLA_H_{self._import_name}",
            f"#define _VIOLA_H_{self._import_name}",
            self.header_no_wrap,
            f"#if _VIOLA_IMPORT_{self._import_name} || _VIOLA_IMPORT_{self._import_all}",
            rename_define_text(self._decl.self_name, self._decl.name),
            "#endif",
            "#endif",
            "#endif"
        ]
        return "\n".join(result)

    @property
    def source(self) -> str:
        """获取全局函数的源代码文本（函数体拼装与普通sq共用，见SqDef._source）。"""
        rename_define: str = rename_define_text(self._decl.self_name, self._decl.name)
        return "\n".join([self._source(True), rename_define])


def _method_signature_types(method: MethodName) -> list[TypeName]:
    """获取方法签名里的类型（形参不含接收者，其后为返回类型）。

    接收者在基类与子类中分别是各自的类类型，不属于签名身份（见
    MethodName.virtual_arg_types），故一并排除。
    """
    args: list[TypeName] = list(method.type.args) if method.is_static else list(method.type.args[1:])
    return args + list(method.type.returns)


def _reset_default_expression_lazy_names(expr: Optional[Expression], seen: set[int]) -> None:
    """清空默认值表达式里"按需分配"的临时量缓存（见.ai_changes/0.1/247五·D3）。

    StringLiteral/数组/元组字面量的临时量名是构造期从计数器取的固定字符串，
    由 _get_default_params_init 的分花括号作用域按实例隔离；而**函数名/方法名
    当值用**的包装体名字（`_wrap_name`）与绑定接收者临时量（`_recv_temp`）是
    **首次渲染时**才从计数器取的，deepcopy 只复制已取到的字符串——同一模块的
    两个泛型实例把各自的默认值外层定义（`static void $$_N$$syncWrap(...)`）
    都输出到文件作用域时重名，C 报 redefinition（v8_fnvalue_default 实测）。
    这里把这类"按需分配"的缓存清空，各实例渲染时各取一个新名字。
    只沿表达式属性递归：默认值表达式与函数体/其它声明不共享子表达式对象。
    """
    if expr is None or id(expr) in seen:
        return
    seen.add(id(expr))
    if hasattr(expr, "_wrap_name"):
        expr._wrap_name = None
    if hasattr(expr, "_recv_temp"):
        expr._recv_temp = None
    for value in vars(expr).values():
        if isinstance(value, Expression):
            _reset_default_expression_lazy_names(value, seen)
        elif isinstance(value, (list, tuple)):
            for item in value:
                if isinstance(item, Expression):
                    _reset_default_expression_lazy_names(item, seen)
        elif isinstance(value, dict):
            for item in value.values():
                if isinstance(item, Expression):
                    _reset_default_expression_lazy_names(item, seen)


def _method_signature_text(method: MethodName, symbol_table: SymbolTable) -> str:
    """按源码写法给出方法签名（形参不含接收者），如`(string) -> (int32)`。"""
    args: list[TypeName] = list(method.type.args) if method.is_static else list(method.type.args[1:])
    args_text: str = ", ".join(symbol_module.display_type_name(t, symbol_table) for t in args)
    returns_text: str = ", ".join(
        symbol_module.display_type_name(t, symbol_table) for t in method.type.returns)
    return f"({args_text}) -> ({returns_text})"


def _return_types_compatible(impl: MethodName, declared: MethodName,
                             symbol_table: SymbolTable) -> bool:
    """判断实现方法（接口实现或虚方法重写）的返回类型能否充当声明的返回类型。

    调用点按**声明处**（接口或父类）的签名取返回值（返回槽位、结构体布局都按
    声明的类型给出），实现方法的返回类型因此必须与声明一致；否则写入的布局与
    读出的布局不同（如实现返回int32而声明string：调用点把整数当对象指针解引用，
    实测0xC0000005，见.ai_changes/0.1/35五.B）。

    唯一允许的差异是"实现返回子类/实现接口的类"（对象在C层都是指针，
    与赋值处的子类转父类同一判据，见TypeName.convertible_to）——原先这种写法
    可用（实测正常），不能在加检查时把它一并拒绝。
    """
    impl_returns: tuple[TypeName, ...] = tuple(impl.type.returns)
    declared_returns: tuple[TypeName, ...] = tuple(declared.type.returns)
    if len(impl_returns) != len(declared_returns):
        return False
    for impl_type, declared_type in zip(impl_returns, declared_returns):
        if impl_type.name == declared_type.name:
            continue
        if isinstance(impl_type, ClassName) and isinstance(declared_type, ClassName) and \
                impl_type.convertible_to(declared_type, symbol_table.symbols):
            continue
        return False
    return True


def _method_declared_in(method: MethodName, cls: ClassName) -> bool:
    """判断方法是否直接声明在cls上（而不是继承时并入的方法表副本）。

    继承时父类方法会按原样并入子类的方法表（见symbol._read_class_decl），
    副本的cls仍指向父类；而泛型实例化的方法其cls仍指向模板类（见开发疑问
    记录102），不能只看cls，故按C名称前缀辅助判断——与
    ClassName.virtual_slot_impl判"本类实现"的口径一致。
    """
    return method.cls is cls or method.name.startswith(cls.name + "$")


def _chain_virtual_method(class_name: Optional[ClassName],
                          identity: tuple[str, tuple[str, ...]]) -> Optional[MethodName]:
    """沿父类链查找占同一虚方法槽位（方法名+不含接收者的形参类型名）的方法声明。

    只返回虚方法（虚表槽位由虚方法填充）；返回第一个命中的声明（子类优先，
    抽象声明也算——它同样在槽位表中占位）。查不到返回None（不是重写）。
    """
    seen: set[str] = set()
    current: Optional[ClassName] = class_name
    while current is not None and current.name not in seen:
        seen.add(current.name)
        for (method_name, _), method in current.methods.items():
            if method_name == identity[0] and method.is_virtual and \
                    method.virtual_arg_types == identity[1]:
                return method
        current = current.parent
    return None


class JsonClassMethodDef(SqDef):
    """C桥接体由类字段元数据生成的JSON方法。

    这些函数仍走SqDef的listener、异常槽位、栈标记与异步包装约定；只有逐字段访问
    部分是由编译器按ClassName.ordered_properties展开的C文本。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable,
                 owner: ClassName, method: MethodName) -> None:
        states: VariableStateTable = VariableStateTable()
        super().__init__(src_info, symbol_table, states, owner.namespace, method.name, [], method)
        self._json_owner: ClassName = owner
        self._json_role: str = getattr(method, "is_auto_json_method", "")
        self._json_counter: int = 0
        stmt: CStmt = CStmt(src_info, symbol_table, states)
        stmt.set_text(self._method_body())
        self._body.add_stmt(stmt)
        self.finish()

    def _check_implicit_return(self) -> None:
        # C桥接体直接写入返回槽；CStmt不会把这次写入暴露给变量状态分析。
        return

    def _json_value_type(self) -> ClassName:
        found: Optional[ClassName] = next(
            (item for item in self._symbol_table.symbols.values()
             if isinstance(item, ClassName)
             and item.raw_name == "viola.util.json.JsonValue"),
            None)
        if found is None:
            raise InternalCompilerException(
                "JsonValue is not imported for generated JSON method.", self._src_info)
        return found

    def _json_max_depth_name(self) -> str:
        prop = self._json_value_type().properties.get("MAX_SERIALIZE_DEPTH")
        if prop is None:
            raise InternalCompilerException(
                "JsonValue.MAX_SERIALIZE_DEPTH is not imported for generated JSON method.",
                self._src_info)
        return prop.name

    def _json_class(self, raw_name: str) -> Optional[ClassName]:
        return next((item for item in self._symbol_table.symbols.values()
                     if isinstance(item, ClassName) and item.raw_name == raw_name), None)

    def _json_function(self, name: str) -> FunctionName:
        qualified: str = "viola.util.json." + name
        found: Optional[FunctionName] = next(
            (item for item in self._symbol_table.symbols.values()
             if isinstance(item, FunctionName)
             and item.source_qualified_name == qualified),
            None)
        if found is None:
            raise InternalCompilerException(
                f"JSON helper {qualified} is not imported for generated JSON method.",
                self._src_info)
        return found

    @staticmethod
    def _json_method(cls: ClassName, bare_name: str, is_static: bool,
                     arg_count: int) -> Optional[MethodName]:
        return next((method for method in cls.methods.values()
                     if method.bare_name == bare_name
                     and method.is_static == is_static
                     and len(method.type.args if is_static else method.type.args[1:]) == arg_count),
                    None)

    @staticmethod
    def _call(name: str, args: list[str], result: Optional[str] = None) -> str:
        params: list[str] = list(args)
        if result is not None:
            params.append("&" + result)
        params.append("listener")
        return f"{name}({', '.join(params)});"

    @staticmethod
    def _release(pointer: str, value_type: TypeName, indent: str = "") -> list[str]:
        if not symbol_module.type_holds_object(value_type):
            return []
        delete_name: str = symbol_module.destructor_name(value_type)
        return [
            f"{indent}if ({pointer} != NULL) {{",
            f"{indent}\t{delete_name}({pointer}, listener);",
            f"{indent}\t{pointer} = NULL;",
            f"{indent}}}",
        ]

    def _raise_value_error(self, message: str, indent: str = "") -> list[str]:
        return [
            f'{indent}viola$util$json$raiseValueError((viola$lang$ptr){c_string_literal(message)}, listener);',
            f"{indent}if (listener->exception != NULL) {{",
            f"{indent}\t$$exc = listener->exception;",
            f"{indent}\tgoto $$jsonError;",
            f"{indent}}}",
        ]

    def _method_body(self) -> str:
        if self._json_role == "toJsonValue":
            return self._to_json_value_body()
        if self._json_role == "$serialize":
            return self._serialize_body()
        if self._json_role == "fromJsonValue":
            return self._from_json_value_body()
        if self._json_role == "$deserialize":
            return self._deserialize_body()
        raise InternalCompilerException(
            f"Unknown generated JSON method role {self._json_role}.", self._src_info)

    def _to_json_value_body(self) -> str:
        hidden: Optional[MethodName] = self._json_method(
            self._json_owner, "$serialize", True, 2)
        if hidden is None:
            # 接口只声明虚入口；它没有可展开的实例字段。
            return ""
        result: str = self._decl.ret_names[0]
        depth: str = self._decl.arg_names[1]
        return "\n".join([
            f"*{result} = NULL;",
            f"{hidden.name}(_this, {depth}, {result}, listener);",
            "if (listener->exception != NULL) { $$exc = listener->exception; }",
        ])

    def _from_json_value_body(self) -> str:
        owner: ClassName = self._json_owner
        value_arg: str = self._decl.arg_names[0]
        result_name: str = self._decl.ret_names[0]
        if len(self._decl.type.args) == 1:
            recursive: Optional[MethodName] = self._json_method(
                owner, "fromJsonValue", True, 2)
            if recursive is None:
                raise InternalCompilerException(
                    f"Generated fromJsonValue(depth) is missing for {owner.source_name}.",
                    self._src_info)
            return "\n".join([
                f"*{result_name} = NULL;",
                f"{recursive.name}({value_arg}, 0u, {result_name}, listener);",
                "if (listener->exception != NULL) { $$exc = listener->exception; }",
            ])
        # 带depth的入口在当前编译单元可见的具体$type集合中分派。
        depth_arg: str = self._decl.arg_names[1]
        return self._dispatch_body(owner, value_arg, depth_arg, result_name)

    def _dispatch_body(self, target: ClassName, value_arg: str,
                       depth_arg: str, result_name: str) -> str:
        get_type: FunctionName = self._json_function("getSerializedTypeName")
        type_name: str = "$$_json_type_name"
        matched: str = "$$_json_type_matched"
        candidates: list[ClassName] = self._json_deserialize_candidates(target)
        lines: list[str] = [
            f"*{result_name} = NULL;",
            f"{symbol_module.StringTypeName.c_calling_name}{type_name} = NULL;",
            f"viola$lang$bool {matched} = 0;",
            "if ($$exc != NULL) goto $$cleanup;",
            f"{self._call(get_type.name, [value_arg], type_name)}",
            "if (listener->exception != NULL) { $$exc = listener->exception; goto $$jsonError; }",
        ]
        for index, candidate in enumerate(candidates):
            hidden: Optional[MethodName] = self._json_method(candidate, "$deserialize", True, 2)
            if hidden is None:
                continue
            tag_name: str = f"$$_json_tag_{index}"
            sub_result: str = f"$$_json_subresult_{index}"
            lines += [
                "{",
                f"\tviola$lang$string *{tag_name} = "
                f"viola$lang$string$fromCharString({c_string_literal(candidate.source_name)});",
                f"\tviola$lang$bool $$_json_tag_match_{index} = "
                f"viola$lang$string$equals({type_name}, {tag_name});",
                f"\tviola$lang$string$__del__$_0({tag_name}, listener);",
                f"\tif ($$_json_tag_match_{index}) {{",
                f"\t\t{candidate.c_calling_name}{sub_result} = NULL;",
                f"\t\t{hidden.name}({value_arg}, {depth_arg}, &{sub_result}, listener);",
                "\t\tif (listener->exception != NULL) {",
                "\t\t\t$$exc = listener->exception;",
                f"\t\t\tif ({sub_result} != NULL) "
                f"{symbol_module.destructor_name(candidate)}({sub_result}, listener);",
                "\t\t\tgoto $$jsonError;",
                "\t\t}",
                f"\t\t*{result_name} = ({target.c_calling_name}){sub_result};",
                f"\t\t{sub_result} = NULL;",
                f"\t\t{matched} = 1;",
                "\t}",
                "}",
            ]
        lines += [
            f"if (!{matched} && listener->exception == NULL) {{",
            '\tviola$util$json$raiseValueError((viola$lang$ptr)"json: unknown or unavailable $type", listener);',
            "\t$$exc = listener->exception;",
            "}",
            "if (listener->exception != NULL) goto $$jsonError;",
            f"viola$lang$string$__del__$_0({type_name}, listener);",
            f"{type_name} = NULL;",
            "goto $$jsonDone;",
            "$$jsonError:",
            f"if ({type_name} != NULL) viola$lang$string$__del__$_0({type_name}, listener);",
            f"{type_name} = NULL;",
            "\tgoto $$cleanup;",
            "$$jsonDone:",
            "\t;",
        ]
        return "\n".join(lines)

    def _json_deserialize_candidates(self, target: ClassName) -> list[ClassName]:
        candidates: list[ClassName] = []
        seen: set[str] = set()
        for item in self._symbol_table.symbols.values():
            if not isinstance(item, ClassName) or item.name in seen:
                continue
            seen.add(item.name)
            if item.is_generic or item.is_abstract or item.is_interface \
                    or item.is_c_part or item.is_wrapper or item.is_unsafe:
                continue
            if item.is_foreign and not self._symbol_table.is_source_visible(item):
                continue
            if item.convertible_to(target, self._symbol_table.symbols) \
                    and self._json_method(item, "$deserialize", True, 2) is not None:
                candidates.append(item)
        return sorted(candidates, key=lambda cls: cls.source_name)

    def _serialize_body(self) -> str:
        """生成带$type的JsonObject；私有实例字段和继承字段均参与。"""
        owner: ClassName = self._json_owner
        json_value: ClassName = self._json_value_type()
        json_object: Optional[ClassName] = self._json_class("viola.util.json.JsonObject")
        if json_object is None:
            raise InternalCompilerException("JsonObject is not imported for generated JSON method.",
                                            self._src_info)
        json_array_values: ArrayTypeName = ArrayTypeName(self._src_info, json_value)
        json_array_keys: ArrayTypeName = ArrayTypeName(
            self._src_info, symbol_module.StringTypeName)
        object_ctor: Optional[MethodName] = self._json_method(json_object, "__new__", True, 2)
        if object_ctor is None:
            raise InternalCompilerException("JsonObject constructor is not available.", self._src_info)
        props: list[PropertyVariableName] = [
            prop for prop in owner.ordered_properties
            if not prop.is_static and not prop.self_name.startswith("$")
        ]
        self._json_counter = 0
        keys_name: str = "$$_json_keys"
        values_name: str = "$$_json_values"
        object_name: str = "$$_json_object"
        type_text_name: str = "$$_json_type_text"
        type_value_name: str = "$$_json_type_value"
        value_names: list[str] = [f"$$_json_value_{i}" for i in range(len(props))]
        count: int = len(props) + 1
        lines: list[str] = [
            f"{json_array_keys.c_calling_name}{keys_name} = NULL;",
            f"{json_array_values.c_calling_name}{values_name} = NULL;",
            f"{json_object.c_calling_name}{object_name} = NULL;",
            f"{symbol_module.StringTypeName.c_calling_name}{type_text_name} = NULL;",
            f"{json_value.c_calling_name}{type_value_name} = NULL;",
            *[f"{json_value.c_calling_name}{value_name} = NULL;" for value_name in value_names],
            "*result = NULL;",
            "if ($$exc != NULL) goto $$cleanup;",
            f"if (depth > {self._json_max_depth_name()}) {{",
            '\tviola$util$json$raiseValueError((viola$lang$ptr)"json: serialization nesting exceeds 200", listener);',
            "\t$$exc = listener->exception;",
            "\tgoto $$cleanup;",
            "}",
            f"{keys_name} = ({json_array_keys.c_calling_name})viola$calloc(1, sizeof({json_array_keys.c_alloc_name}));",
            f"{values_name} = ({json_array_values.c_calling_name})viola$calloc(1, sizeof({json_array_values.c_alloc_name}));",
            f"{keys_name}->$refCount = 1;",
            f"{keys_name}->$parent = NULL;",
            f"{keys_name}->$$vtable = (viola$lang$ptr){runtime_type_tag_expression(json_array_keys, self._symbol_table)};",
            f"{keys_name}->size = {count};",
            f"{keys_name}->data = (viola$lang$string **)viola$calloc({count}, sizeof(viola$lang$string *));",
            f"{values_name}->$refCount = 1;",
            f"{values_name}->$parent = NULL;",
            f"{values_name}->$$vtable = (viola$lang$ptr){runtime_type_tag_expression(json_array_values, self._symbol_table)};",
            f"{values_name}->size = {count};",
            f"{values_name}->data = ({json_value.c_assigning_name})viola$calloc({count}, sizeof({json_value.c_calling_name}));",
            f"{keys_name}->data[0] = viola$lang$string$fromCharString(\"$type\");",
            f"{type_text_name} = viola$lang$string$fromCharString({c_string_literal(owner.source_name)});",
            self._call(self._json_function("wrapString").name, [type_text_name], type_value_name),
            "if (listener->exception != NULL) { $$exc = listener->exception; goto $$jsonError; }",
            f"{values_name}->data[0] = {type_value_name};",
            f"{type_value_name} = NULL;",
            f"viola$lang$string$__del__$_0({type_text_name}, listener);",
            f"{type_text_name} = NULL;",
        ]
        for index, prop in enumerate(props):
            value_name: str = value_names[index]
            lines.append(
                f"{keys_name}->data[{index + 1}] = "
                f"viola$lang$string$fromCharString({c_string_literal(prop.self_name)});")
            lines.extend(self._emit_encode(
                prop.type, f"value->{prop.c_self_name}", value_name, "depth", 0, []))
            lines += [
                f"if (listener->exception != NULL) {{ $$exc = listener->exception; goto $$jsonError; }}",
                f"{values_name}->data[{index + 1}] = {value_name};",
                f"{value_name} = NULL;",
            ]
        lines += [
            f"{object_ctor.name}({keys_name}, {values_name}, &{object_name}, listener);",
            "if (listener->exception != NULL) { $$exc = listener->exception; goto $$jsonError; }",
            f"{symbol_module.destructor_name(json_array_keys)}({keys_name}, listener);",
            f"{keys_name} = NULL;",
            f"{symbol_module.destructor_name(json_array_values)}({values_name}, listener);",
            f"{values_name} = NULL;",
            f"*result = (viola$util$json$JsonValue *){object_name};",
            f"{object_name} = NULL;",
            "goto $$jsonDone;",
            "$$jsonError:",
        ]
        for value_name in value_names:
            lines.extend(self._release(value_name, json_value, "\t"))
        lines.extend(self._release(type_value_name, json_value, "\t"))
        lines.extend(self._release(type_text_name, symbol_module.StringTypeName, "\t"))
        lines.extend(self._release(object_name, json_object, "\t"))
        lines.extend(self._release(keys_name, json_array_keys, "\t"))
        lines.extend(self._release(values_name, json_array_values, "\t"))
        lines += ["\tgoto $$cleanup;", "$$jsonDone:", "\t;"]
        return "\n".join(lines)

    def _emit_encode(self, value_type: TypeName, expression_text: str, out_name: str,
                     depth_text: str, indent_level: int,
                     parent_cleanup: list[str]) -> list[str]:
        """按静态类型装箱；复合类通过toJsonValue的虚槽分派。"""
        indent: str = "\t" * indent_level
        json_value: ClassName = self._json_value_type()
        raw_type: TypeName = value_type.based_type if isinstance(value_type, EnumName) else value_type
        if isinstance(raw_type, symbol_module.BaseTypeName):
            base_name: str = raw_type.self_name
            helper: Optional[str] = None
            arg_text: str = expression_text
            if base_name == "ptr":
                return self._emit_unsupported(
                    "json: ptr field cannot be serialized", indent_level, parent_cleanup)
            if base_name == "bool":
                helper = "wrapBool"
            elif base_name in ("int8", "int16", "int32", "int64", "int"):
                helper = "wrapInt64"
                arg_text = f"(viola$lang$int64)({expression_text})"
            elif base_name in ("uint8", "uint16", "uint32", "uint64", "uint"):
                helper = "wrapUInt64"
                arg_text = f"(viola$lang$uint64)({expression_text})"
            elif base_name in ("float32", "float64", "float", "double"):
                helper = "wrapFloat64"
                arg_text = f"(viola$lang$float64)({expression_text})"
            if helper is None:
                return self._emit_unsupported(
                    f"json: unsupported field type {raw_type.source_name}", indent_level,
                    parent_cleanup)
            fn: FunctionName = self._json_function(helper)
            return [
                f"{indent}{self._call(fn.name, [arg_text], out_name)}",
                *self._emit_error_check(indent_level, parent_cleanup),
            ]
        if raw_type is symbol_module.StringTypeName:
            wrap_null: FunctionName = self._json_function("wrapNull")
            wrap_string: FunctionName = self._json_function("wrapString")
            return [
                f"{indent}if ({expression_text} == NULL) {{",
                f"{indent}\t{self._call(wrap_null.name, [], out_name)}",
                f"{indent}}} else {{",
                f"{indent}\t{self._call(wrap_string.name, [expression_text], out_name)}",
                f"{indent}}}",
                *self._emit_error_check(indent_level, parent_cleanup),
            ]
        if isinstance(raw_type, ArrayTypeName):
            return self._emit_encode_array(raw_type, expression_text, out_name, depth_text,
                                           indent_level, parent_cleanup)
        if isinstance(raw_type, ClassName):
            if raw_type.convertible_to(json_value, self._symbol_table.symbols):
                wrap_null: FunctionName = self._json_function("wrapNull")
                return [
                    f"{indent}if ({expression_text} == NULL) {{",
                    f"{indent}\t{self._call(wrap_null.name, [], out_name)}",
                    f"{indent}}} else {{",
                    f"{indent}\t{out_name} = (viola$util$json$JsonValue *){expression_text};",
                    f"{indent}\t{symbol_module.retain_text(out_name)}",
                    f"{indent}}}",
                ]
            method: Optional[MethodName] = self._json_method(raw_type, "toJsonValue", False, 1)
            slot: Optional[int] = raw_type.virtual_slot_index(method.virtual_identity) \
                if method is not None else None
            if method is None or slot is None:
                return self._emit_unsupported(
                    f"json: type {raw_type.source_name} has no generated serializer",
                    indent_level, parent_cleanup)
            if raw_type.is_interface:
                slot_text: str = (
                    f"viola$lang$interfaceVfunc(({expression_text})->$$vtable, "
                    f"(void *)&{raw_type.vtable_name})[{slot}].$sync")
            else:
                slot_text = (
                    f"(({TYPE_INFO_T} *)({expression_text})->$$vtable)"
                    f"->vfunc[{slot}].$sync")
            call_text: str = (
                f"(*({method.type.call_ptr_cast_text})({slot_text}))"
                f"({expression_text}, ({depth_text}) + 1u, &{out_name}, listener);")
            return [
                f"{indent}if ({expression_text} == NULL) {{",
                f"{indent}\t{self._call(self._json_function('wrapNull').name, [], out_name)}",
                f"{indent}}} else {{",
                f"{indent}\t{call_text}",
                f"{indent}}}",
                *self._emit_error_check(indent_level, parent_cleanup),
            ]
        return self._emit_unsupported(
            f"json: unsupported field type {raw_type.source_name}", indent_level,
            parent_cleanup)

    def _emit_error_check(self, indent_level: int, cleanup: list[str]) -> list[str]:
        indent: str = "\t" * indent_level
        return [
            f"{indent}if (listener->exception != NULL) {{",
            f"{indent}\t$$exc = listener->exception;",
            *[indent + "\t" + line for line in cleanup],
            f"{indent}\tgoto $$jsonError;",
            f"{indent}}}",
        ]

    def _emit_unsupported(self, message: str, indent_level: int,
                          cleanup: list[str]) -> list[str]:
        indent: str = "\t" * indent_level
        return [
            f'{indent}viola$util$json$raiseValueError((viola$lang$ptr){c_string_literal(message)}, listener);',
            *self._emit_error_check(indent_level, cleanup),
        ]

    def _emit_encode_array(self, array_type: ArrayTypeName, source: str, out_name: str,
                           depth_text: str, indent_level: int,
                           parent_cleanup: list[str]) -> list[str]:
        """递归构造JsonArray；各层的局部数组在错误跳转前先释放。"""
        indent: str = "\t" * indent_level
        json_value: ClassName = self._json_value_type()
        json_array_cls: Optional[ClassName] = self._json_class("viola.util.json.JsonArray")
        if json_array_cls is None:
            return self._emit_unsupported("json: JsonArray is unavailable", indent_level,
                                          parent_cleanup)
        values_type: ArrayTypeName = ArrayTypeName(self._src_info, json_value)
        ctor: Optional[MethodName] = self._json_method(json_array_cls, "__new__", True, 1)
        if ctor is None:
            return self._emit_unsupported("json: JsonArray constructor is unavailable",
                                          indent_level, parent_cleanup)
        n: int = self._json_counter
        self._json_counter += 1
        values: str = f"$$_json_arr_values_{n}"
        json_array: str = f"$$_json_arr_{n}"
        index: str = f"$$_json_index_{n}"
        item: str = f"$$_json_item_{n}"
        array_cleanup: list[str] = [
            f"if ({values} != NULL) {{ {symbol_module.destructor_name(values_type)}({values}, listener); {values} = NULL; }}"
        ]
        lines: list[str] = [
            f"{indent}if ({source} == NULL) {{",
            f"{indent}\t{self._call(self._json_function('wrapNull').name, [], out_name)}",
            f"{indent}}} else {{",
            f"{indent}\tif (({depth_text}) + 1u > {self._json_max_depth_name()}) {{",
            f"{indent}\t\tviola$util$json$raiseValueError((viola$lang$ptr)"
            f"\"json: serialization nesting exceeds {200}\", listener);",
            f"{indent}\t\t$$exc = listener->exception;",
            *[indent + "\t\t" + line for line in parent_cleanup],
            f"{indent}\t\tgoto $$jsonError;",
            f"{indent}\t}}",
            f"{indent}\t{values_type.c_calling_name}{values} = "
            f"({values_type.c_calling_name})viola$calloc(1, sizeof({values_type.c_alloc_name}));",
            f"{indent}\t{values}->$refCount = 1;",
            f"{indent}\t{values}->$parent = NULL;",
            f"{indent}\t{values}->$$vtable = (viola$lang$ptr){runtime_type_tag_expression(values_type, self._symbol_table)};",
            f"{indent}\t{values}->size = {source}->size;",
            f"{indent}\t{values}->data = {source}->size == 0 ? NULL : "
            f"({json_value.c_assigning_name})viola$calloc({source}->size, sizeof({json_value.c_calling_name}));",
            f"{indent}\t{json_array_cls.c_calling_name}{json_array} = NULL;",
            f"{indent}\tfor (viola$lang$uint64 {index} = 0; {index} < {source}->size; ++{index}) {{",
            f"{indent}\t\t{json_value.c_calling_name}{item} = NULL;",
        ]
        item_cleanup = [
            f"if ({item} != NULL) {{ {symbol_module.destructor_name(json_value)}({item}, listener); {item} = NULL; }}",
            *array_cleanup,
            *parent_cleanup,
        ]
        lines.extend(self._emit_encode(
            array_type.raw_element_type, f"{source}->data[{index}]", item,
            f"{depth_text} + 1u", indent_level + 2, item_cleanup))
        lines += [
            f"{indent}\t\t{values}->data[{index}] = {item};",
            f"{indent}\t\t{item} = NULL;",
            f"{indent}\t}}",
            f"{indent}\t{ctor.name}({values}, &{json_array}, listener);",
            f"{indent}\tif (listener->exception != NULL) {{",
            f"{indent}\t\t$$exc = listener->exception;",
            f"{indent}\t\tif ({json_array} != NULL) {symbol_module.destructor_name(json_array_cls)}({json_array}, listener);",
            f"{indent}\t\tif ({values} != NULL) {symbol_module.destructor_name(values_type)}({values}, listener);",
            *[indent + "\t\t" + line for line in parent_cleanup],
            f"{indent}\t\tgoto $$jsonError;",
            f"{indent}\t}}",
            f"{indent}\t{symbol_module.destructor_name(values_type)}({values}, listener);",
            f"{indent}\t{values} = NULL;",
            f"{indent}\t{out_name} = (viola$util$json$JsonValue *){json_array};",
            f"{indent}}}",
            *self._emit_error_check(indent_level, parent_cleanup),
        ]
        return lines

    def _deserialize_body(self) -> str:
        """按$type严格解析字段，并仅通过匹配的构造器重建对象。"""
        owner: ClassName = self._json_owner
        json_value: ClassName = self._json_value_type()
        json_object: Optional[ClassName] = self._json_class("viola.util.json.JsonObject")
        if json_object is None:
            raise InternalCompilerException("JsonObject is not imported for generated JSON method.",
                                            self._src_info)
        props: list[PropertyVariableName] = [
            prop for prop in owner.ordered_properties
            if not prop.is_static and not prop.self_name.startswith("$")
        ]
        ctor: Optional[MethodName] = self._json_matching_constructor(owner, props)
        value_arg: str = self._decl.arg_names[0]
        depth_arg: str = self._decl.arg_names[1]
        result_name: str = self._decl.ret_names[0]
        object_name: str = "$$_json_object"
        expected_name: str = "$$_json_expected_type"
        field_json_names: list[str] = [f"$$_json_field_{i}" for i in range(len(props))]
        field_value_names: list[str] = [f"$$_json_value_{i}" for i in range(len(props))]
        field_names: list[str] = [f"$$_json_key_{i}" for i in range(len(props))]
        lines: list[str] = [
            f"*{result_name} = NULL;",
            f"{json_object.c_calling_name}{object_name} = NULL;",
            f"{symbol_module.StringTypeName.c_calling_name}{expected_name} = NULL;",
        ]
        for index, prop in enumerate(props):
            initial: str = "NULL" if symbol_module.type_holds_object(prop.type) else "0"
            lines += [
                f"{json_value.c_calling_name}{field_json_names[index]} = NULL;",
                f"{prop.type.c_calling_name}{field_value_names[index]} = {initial};",
                f"{symbol_module.StringTypeName.c_calling_name}{field_names[index]} = NULL;",
            ]
        lines += [
            "if ($$exc != NULL) goto $$cleanup;",
            f"if (depth > {self._json_max_depth_name()}) {{",
            '\tviola$util$json$raiseValueError((viola$lang$ptr)"json: deserialization nesting exceeds 200", listener);',
            "\t$$exc = listener->exception;",
            "\tgoto $$cleanup;",
            "}",
            f"{expected_name} = viola$lang$string$fromCharString({c_string_literal(owner.source_name)});",
            self._call(
                self._json_function("validateSerializedObject").name,
                [value_arg, expected_name, str(len(props))], object_name),
            "if (listener->exception != NULL) { $$exc = listener->exception; goto $$jsonError; }",
        ]
        for index, prop in enumerate(props):
            lines += [
                f"{field_names[index]} = viola$lang$string$fromCharString({c_string_literal(prop.self_name)});",
                self._call(
                    self._json_function("getSerializedField").name,
                    [object_name, field_names[index]], field_json_names[index]),
                "if (listener->exception != NULL) { $$exc = listener->exception; goto $$jsonError; }",
            ]
            lines.extend(self._emit_decode(
                prop.type, field_json_names[index], field_value_names[index],
                depth_arg, 0))
            lines.append("if (listener->exception != NULL) { $$exc = listener->exception; goto $$jsonError; }")
        if ctor is None:
            lines.extend(self._raise_value_error(
                f"json: class {owner.source_name} has no constructor matching its serialized fields"))
        else:
            prop_by_arg: dict[str, PropertyVariableName] = {
                mangle_bare_c_name(prop.self_name): prop for prop in props
            }
            ctor_args: list[str] = []
            for arg in ctor.arg_names:
                prop: PropertyVariableName = prop_by_arg[arg]
                ctor_args.append(field_value_names[props.index(prop)])
            lines.append(f"{ctor.name}({', '.join(ctor_args + [result_name, 'listener'])});")
            lines.append("if (listener->exception != NULL) { $$exc = listener->exception; goto $$jsonError; }")
        lines += [
            f"if ({object_name} != NULL) {symbol_module.destructor_name(json_object)}({object_name}, listener);",
            f"{object_name} = NULL;",
            f"if ({expected_name} != NULL) viola$lang$string$__del__$_0({expected_name}, listener);",
            f"{expected_name} = NULL;",
        ]
        for index, prop in enumerate(props):
            lines += [
                f"if ({field_names[index]} != NULL) viola$lang$string$__del__$_0({field_names[index]}, listener);",
                f"{field_names[index]} = NULL;",
            ]
            lines.extend(self._release(field_json_names[index], json_value))
            lines.extend(self._release(field_value_names[index], prop.type))
        lines += [
            "goto $$jsonDone;",
            "$$jsonError:",
            f"if ({object_name} != NULL) {symbol_module.destructor_name(json_object)}({object_name}, listener);",
            f"{object_name} = NULL;",
            f"if ({expected_name} != NULL) viola$lang$string$__del__$_0({expected_name}, listener);",
            f"{expected_name} = NULL;",
        ]
        for index, prop in enumerate(props):
            lines += [
                f"if ({field_names[index]} != NULL) viola$lang$string$__del__$_0({field_names[index]}, listener);",
                f"{field_names[index]} = NULL;",
            ]
            lines.extend(self._release(field_json_names[index], json_value))
            lines.extend(self._release(field_value_names[index], prop.type))
        lines += ["\tgoto $$cleanup;", "$$jsonDone:", "\t;"]
        return "\n".join(lines)

    def _json_matching_constructor(self, owner: ClassName,
                                   props: list[PropertyVariableName]) -> Optional[MethodName]:
        by_name: dict[str, PropertyVariableName] = {
            mangle_bare_c_name(prop.self_name): prop for prop in props}
        matches: list[MethodName] = []
        for method in owner.methods.values():
            if method.bare_name != "__new__" or method.cls.name != owner.name or not method.is_static:
                continue
            if len(method.arg_names) != len(props):
                continue
            if all(name in by_name and by_name[name].type == arg_type
                   for name, arg_type in zip(method.arg_names, method.type.args)):
                matches.append(method)
        return matches[0] if len(matches) == 1 else None

    def _emit_decode(self, value_type: TypeName, json_expr: str, out_name: str,
                     depth_text: str, indent_level: int) -> list[str]:
        indent: str = "\t" * indent_level
        raw_type: TypeName = value_type.based_type if isinstance(value_type, EnumName) else value_type
        if isinstance(raw_type, symbol_module.BaseTypeName):
            name: str = raw_type.self_name
            helper: Optional[str] = None
            if name == "bool":
                helper = "readBool"
            elif name in ("int8", "int16", "int32", "int64", "int"):
                helper = {"int": "readInt32"}.get(name, "read" + name.capitalize())
            elif name in ("uint8", "uint16", "uint32", "uint64", "uint"):
                helper = {"uint": "readUInt32"}.get(name, "read" + name.capitalize())
            elif name in ("float32", "float64", "float", "double"):
                helper = "readFloat32" if name in ("float32", "float") else "readFloat64"
            if name == "ptr" or helper is None:
                return self._emit_unsupported(
                    f"json: unsupported field type {raw_type.source_name}", indent_level, [])
            return [f"{indent}{self._call(self._json_function(helper).name, [json_expr], out_name)}"]
        if raw_type is symbol_module.StringTypeName:
            null_name: str = f"$$_json_isnull_{self._json_counter}"
            self._json_counter += 1
            return [
                f"{indent}viola$lang$bool {null_name} = 0;",
                f"{indent}{self._call(self._json_function('isJsonNull').name, [json_expr], null_name)}",
                f"{indent}if (listener->exception != NULL) {{ $$exc = listener->exception; goto $$jsonError; }}",
                f"{indent}if ({null_name}) {{ {out_name} = NULL; }} else {{",
                f"{indent}\t{self._call(self._json_function('readString').name, [json_expr], out_name)}",
                f"{indent}}}",
            ]
        if isinstance(raw_type, ArrayTypeName):
            return self._emit_decode_array(raw_type, json_expr, out_name, depth_text, indent_level)
        if isinstance(raw_type, ClassName):
            if raw_type == self._json_value_type():
                return [f"{indent}{out_name} = ({raw_type.c_calling_name}){json_expr};",
                        f"{indent}{symbol_module.retain_text(out_name)}"]
            null_name = f"$$_json_isnull_{self._json_counter}"
            self._json_counter += 1
            method = self._json_method(raw_type, "fromJsonValue", True, 2)
            if method is None:
                return self._emit_unsupported(
                    f"json: type {raw_type.source_name} has no generated deserializer",
                    indent_level, [])
            return [
                f"{indent}viola$lang$bool {null_name} = 0;",
                f"{indent}{self._call(self._json_function('isJsonNull').name, [json_expr], null_name)}",
                f"{indent}if (listener->exception != NULL) {{ $$exc = listener->exception; goto $$jsonError; }}",
                f"{indent}if ({null_name}) {{",
                f"{indent}\t{out_name} = NULL;",
                f"{indent}}} else {{",
                f"{indent}\t{self._call(method.name, [json_expr, f'({depth_text}) + 1u'], out_name)}",
                f"{indent}}}",
            ]
        return self._emit_unsupported(
            f"json: unsupported field type {raw_type.source_name}", indent_level, [])

    def _emit_decode_array(self, array_type: ArrayTypeName, json_expr: str, out_name: str,
                           depth_text: str, indent_level: int) -> list[str]:
        indent: str = "\t" * indent_level
        value_array_type: ArrayTypeName = ArrayTypeName(
            self._src_info, self._json_value_type())
        n: int = self._json_counter
        self._json_counter += 1
        source: str = f"$$_json_source_{n}"
        index: str = f"$$_json_index_{n}"
        item: str = f"$$_json_item_{n}"
        decoded: str = f"$$_json_decoded_{n}"
        is_null: str = f"$$_json_array_null_{n}"
        lines: list[str] = [
            f"{indent}viola$lang$bool {is_null} = 0;",
            f"{indent}{self._call(self._json_function('isJsonNull').name, [json_expr], is_null)}",
            f"{indent}if (listener->exception != NULL) {{ $$exc = listener->exception; goto $$jsonError; }}",
            f"{indent}if ({is_null}) {{",
            f"{indent}\t{out_name} = NULL;",
            f"{indent}}} else {{",
            f"{indent}\tif (({depth_text}) + 1u > {self._json_max_depth_name()}) {{",
            f"{indent}\t\tviola$util$json$raiseValueError((viola$lang$ptr)"
            f"\"json: deserialization nesting exceeds {200}\", listener);",
            f"{indent}\t\t$$exc = listener->exception;",
            f"{indent}\t\tgoto $$jsonError;",
            f"{indent}\t}}",
            f"{indent}\t{value_array_type.c_calling_name}{source} = NULL;",
            f"{indent}\t{self._call(self._json_function('requireJsonArray').name, [json_expr], source)}",
            f"{indent}\tif (listener->exception != NULL) {{ $$exc = listener->exception; goto $$jsonError; }}",
            f"{indent}\t{out_name} = ({array_type.c_calling_name})viola$calloc(1, sizeof({array_type.c_alloc_name}));",
            f"{indent}\t{out_name}->$refCount = 1;",
            f"{indent}\t{out_name}->$parent = NULL;",
            f"{indent}\t{out_name}->$$vtable = (viola$lang$ptr){runtime_type_tag_expression(array_type, self._symbol_table)};",
            f"{indent}\t{out_name}->size = {source}->size;",
            f"{indent}\t{out_name}->data = {source}->size == 0 ? NULL : "
            f"({array_type.element_type.c_assigning_name})viola$calloc({source}->size, sizeof({array_type.element_type.c_calling_name}));",
            f"{indent}\tfor (viola$lang$uint64 {index} = 0; {index} < {source}->size; ++{index}) {{",
            f"{indent}\t\t{self._json_value_type().c_calling_name}{item} = {source}->data[{index}];",
            f"{indent}\t\t{symbol_module.retain_text(item)}",
            f"{indent}\t\t{array_type.element_type.c_calling_name}{decoded} = "
            f"{'NULL' if symbol_module.type_holds_object(array_type.element_type) else '0'};",
        ]
        lines.extend(self._emit_decode(
            array_type.raw_element_type, item, decoded, f"{depth_text} + 1u",
            indent_level + 2))
        lines += [
            f"{indent}\t\tif (listener->exception != NULL) {{",
            f"{indent}\t\t\t$$exc = listener->exception;",
            *[indent + "\t\t\t" + line for line in self._release(decoded, array_type.element_type)],
            *[indent + "\t\t\t" + line for line in self._release(item, self._json_value_type())],
            f"{indent}\t\t\tif ({out_name} != NULL) {symbol_module.destructor_name(array_type)}({out_name}, listener);",
            f"{indent}\t\t\t{out_name} = NULL;",
            f"{indent}\t\t\tif ({source} != NULL) {symbol_module.destructor_name(value_array_type)}({source}, listener);",
            f"{indent}\t\t\t{source} = NULL;",
            f"{indent}\t\t\tgoto $$jsonError;",
            f"{indent}\t\t}}",
            f"{indent}\t\t{out_name}->data[{index}] = {decoded};",
            f"{indent}\t\t{decoded} = {'NULL' if symbol_module.type_holds_object(array_type.element_type) else '0'};",
            *[f"{indent}\t\t{line}" for line in self._release(item, self._json_value_type())],
            f"{indent}\t}}",
            f"{indent}\tif ({source} != NULL) {symbol_module.destructor_name(value_array_type)}({source}, listener);",
            f"{indent}\t{source} = NULL;",
            f"{indent}}}",
        ]
        return lines


class ClassDef(Definition):
    """类定义，管理类的虚函数表、方法和静态属性。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, namespace: list[NamespaceName], name: str,
                 var_states: VariableStateTable) -> None:
        """
        初始化类定义。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param namespace: 命名空间路径。
        :param name: 类名。
        :param var_states: 变量状态表。
        """
        super().__init__(src_info, symbol_table)
        self._self_name: str = name
        self._namespace: list[NamespaceName] = namespace
        # noinspection PyTypeChecker
        self._decl: ClassName = self._symbol_table[name, None]
        if not isinstance(self._decl, ClassName):
            raise CompilerException(f"{name} is not a class.", src_info)
        self._is_native: bool = self._symbol_table.is_native_class(name)
        self._global_vars: dict[VariableName, VariableState] = var_states.state
        self._this_var: VariableName = LocalVariableName(self._src_info, "_this", self._decl)
        self._methods: dict[str, SqDef] = {}
        # 泛型方法（方法自身声明了泛型参数）的模板：按方法自身名登记。这类方法
        # 按方法自身的类型实参实例化，不在本类的定义中输出——其各实例是独立的
        # 函数（见_instantiate_generic_method），故与_methods分开存放
        # （见.ai_changes/0.1/210二.12）
        self._generic_method_defs: dict[str, SqDef] = {}
        self._static_properties: dict[PropertyVariableName, Expression] = {}
        module_name: str = "$".join(map(lambda x: x.name, self._namespace))
        self._import_name: str = module_name + "$" + name
        self._import_all: str = module_name + "$__all__"
        self._import_module: str = module_name + "$__module__"
        # wrapper类与unsafe类不再要求用户实现__del__：未书写时由编译器生成
        # （见下方"为每个类自动生成默认析构函数"与.ai_changes/0.1/216二.11(c)）。
        # 用户书写的__del__照常保留，编译器把"释放非unsafe成员+回收对象"的尾部
        # 追加在其体之后（见DestructorDef.finish）；书写的__del__是原生声明
        # （`;`，如运行库的viola.io.file、viola.lang.string）时尾部由其C实现
        # 负责，编译器不再生成（见DestructorDef.__init__）。
        # 本类是否已有自己的__del__（用户书写的或`;`声明的原生方法；编译器自动
        # 注册的析构用export标记，见_read_class_decl）：自己的才会出现，父类的
        # __del__不在方法表里（析构经$$vtable按实际类型分派，每个类只需管自己）
        has_own_del: bool = any(
            m_name == "__del__" and not m.is_auto_generated_destructor
            for (m_name, _), m in self._decl.methods.items())
        # 接口实现的签名检查与虚方法重写的返回类型检查（见.ai_changes/0.1/35五.B）；
        # 抽象类方法槽位是否被具体类实现（见.ai_changes/0.1/247五·D1）
        if not self._decl.is_interface:
            self._check_interface_implementations()
            self._check_virtual_overrides()
            self._check_abstract_implementations()
        # 为每个类自动生成默认析构函数（释放成员并回收对象）。
        # c语言部分（cpart类）除外，其析构由用户通过cpart实现；
        # 原生绑定类的类型结构体与析构均由运行库提供，不生成任何C代码；
        # wrapper类与unsafe类：用户书写了__del__时由该定义（尾部由
        # DestructorDef.finish追加在其体之后），未书写时生成"只含成员释放与回收"
        # 的实现——否则引用计数归零时无处释放成员、无处回收对象（见.ai_changes/0.1/216
        # 二.11(c)）。**析构方法本身**（名字与符号表登记）由符号表读取处统一补出
        # （见symbol._read_class_decl：普通类与未写__del__的wrapper/unsafe类），
        # 此处只生成C实现
        if self._is_native or self._decl.is_c_part:
            pass
        elif (self._decl.is_wrapper or self._decl.is_unsafe) and has_own_del:
            pass
        else:
            destructor = DestructorDef(self._src_info, self._symbol_table, var_states, self._namespace, name)
            destructor.finish()
            self.add_method(destructor)
        # 符号表读入阶段已按"类所在模块显式import viola.util.json"登记自动方法。
        # 此处生成对应的C桥接体；继承来的方法只声明、不在子类重复定义，接口抽象
        # 方法也只保留签名（实现类自己的生成方法填充其虚槽）。
        for method in list(self._decl.methods.values()):
            if not getattr(method, "is_auto_json_method", False) \
                    or method.cls.name != self._decl.name or method.is_abstract:
                continue
            self.add_method(JsonClassMethodDef(
                self._src_info, self._symbol_table, self._decl, method))
        self._vtable_name: str = self._decl.vtable_name
        # 内置类（如string）的parent为None，与object同样没有父虚函数表
        self._parent_vtable_name: str = f"{self._decl.parent.name}$$vtable" \
            if self._decl.parent is not None and self._decl.parent != Object else "NULL"
        self._is_finished: bool = False
        self._is_from_generic: bool = False
        # "被引用类型补齐定义"的附加导入条件（见header与
        # set_extra_guard_conditions，.ai_changes/0.1/226二.8）：本模块内的类若把它
        # 作为成员类型/方法签名类型，那个类被按名导入时本类的结构体定义也要一起输出
        self._extra_guard_conditions: list[str] = []
        # noinspection PyTypeChecker
        generic_args: list[GenericArgument] = self._decl.generic_args if self._decl.generic_args is not None else []
        for arg in generic_args:
            self._symbol_table.add(arg, arg.name, None)

    def _check_abstract_implementations(self) -> None:
        """具体类必须实现继承链上的全部抽象方法（见.ai_changes/0.1/247五·D1）。

        与 _check_interface_implementations 同一口径：抽象方法占一个虚方法槽位
        （ClassName.virtual_slots），具体类未实现时该槽位在生成的 `$$vfunc` 里是
        NULL，经该槽位调用即空函数指针崩溃（实测 Windows 0xC0000005，try/catch
        接不住）。接口的方法不在类的槽位表里，仍由 impl 的检查负责；抽象类自己
        跳过、留给具体后代；原生绑定类的槽位由运行库提供、cpart 类由用户的 C
        结构体决定，一并跳过。

        槽位身份是（方法名，不含接收者的形参类型名）；`virtual_slot_impl` 会
        在"本类声明的实现 → 父类实现"里找，找不到即未实现。报错点名**声明该
        抽象方法**的祖先类（方法对象上的 cls），与本类自身的虚表位置无关。
        """
        decl: ClassName = self._decl
        if decl.is_abstract or decl.is_interface or self._is_native or decl.is_c_part:
            return
        slots: list[tuple[str, tuple[str, ...]]] = decl.virtual_slots
        for index, identity in enumerate(slots):
            if decl.virtual_slot_impl(index) is not None:
                continue
            owner: Optional[ClassName] = None
            current: Optional[ClassName] = decl
            seen: set[int] = set()
            while isinstance(current, ClassName) and id(current) not in seen:
                seen.add(id(current))
                for (m_name, _), method in current.methods.items():
                    if not method.is_abstract or m_name != identity[0]:
                        continue
                    if method.virtual_arg_types != identity[1]:
                        continue
                    if m_name in ("__new__", "__del__", "__new__super", "__del__super"):
                        continue
                    method_cls = getattr(method, "cls", None)
                    owner = method_cls if isinstance(method_cls, ClassName) else current
                    break
                if owner is not None:
                    break
                current = current.parent
            class_text: str = symbol_module.display_type_name(decl, self._symbol_table)
            owner_text: str = symbol_module.display_type_name(owner, self._symbol_table) \
                if owner is not None else "a base class"
            raise CompilerException(
                f"Class {class_text} does not implement the abstract method "
                f"{owner_text}.{identity[0]}().", self._src_info)

    def _check_interface_implementations(self) -> None:
        """校验本类对接口方法的实现：方法要占接口的虚方法槽位，且返回类型一致。

        见.ai_changes/0.1/35五.B。原先只看"有没有同名且非抽象的方法"：实现方法返回
        int32而接口声明string（或返回类型换成任何布局不同的类型）静默通过——
        经接口调用时调用点按**接口**的签名取结果（返回槽位、结构体布局都按接口
        声明给出），实现却按自己的类型写入，实测运行期崩溃（0xC0000005）。

        本类**自己的**方法表中没有接口声明的方法时（直接`impl`该接口的类），
        先报原有的"does not implement"；本类声明了同名方法但形参表与接口不同时，
        报"parameter types must match"（实现落在别的槽位上，接口槽位为空NULL）。

        继承自祖先类的接口（见ClassName.all_interfaces）：本类没有声明同名方法
        时实现由祖先提供，签名已在祖先类的这一检查中查过，此处跳过；本类声明的
        同名方法若形参表与接口一致，就是在重写该接口方法，其返回类型按上面的
        规则查；形参表不同则是重载（不是重写，接口槽位仍由祖先的实现填充，实测
        可用），此处不报。

        签名里还有泛型占位符时（泛型类的模板上，如`fn box(T v)`）：具体类型要等
        实例化之后才知道（形参可能恰好实例化为接口声明的类型），此处跳过。
        """
        name: str = self._self_name
        # 具体类必须为它（或其祖先）实现的**全部**接口方法提供实现——接口继承
        # 来的父接口同样在内（见.ai_changes/0.1/261五·D5）：原先只有"直接impl的
        # 接口"才报，`class Impl impl C`（`interface C extends A, B`）漏写`b()`
        # 被静默接受，经`B`调用时运行库按"C可转换为B"选中C的槽位数组、执行了
        # 别的下标（实测`B b = c; b.b()`打印了`a()`的值）。抽象类可以把这些
        # 方法留给具体的子类——子类的检查会覆盖（此时继承来的抽象声明不算实现，
        # 候选表按`not is_abstract`过滤，见下）。
        require: bool = not self._decl.is_abstract
        for interface in self._decl.all_interfaces:
            interface_name: str = symbol_module.display_type_name(interface, self._symbol_table)
            for (m_name, _), m in interface.methods.items():
                if not m.is_abstract or m_name in ("__del__", "__new__") or m.is_static:
                    # 接口的静态方法没有虚槽位、由接口名直接调用（其体由接口自身
                    # 声明，见symbol._read_method_decl对无体静态抽象方法的定向
                    # 报错"写函数体"），实现类不需要（也无法）填这个槽位。
                    # 原先按 is_abstract 一并要求实现类提供同名方法（见开发疑问
                    # 记录247五·D12的静态体检查）。
                    continue
                candidates: list[MethodName] = [
                    own_m for (own_name, _), own_m in self._decl.methods.items()
                    if own_name == m_name and not own_m.is_abstract
                ]
                if len(candidates) == 0:
                    if require:
                        raise CompilerException(
                            f"Class {name} does not implement the abstract method "
                            f"{interface_name}.{m_name}().", self._src_info)
                    continue
                if not all(symbol_module.type_is_fully_concrete(t)
                           for impl in candidates
                           for t in _method_signature_types(impl) + _method_signature_types(m)):
                    continue
                # 虚方法槽位身份为（方法名, 不含接收者的形参类型名）：形参类型
                # 不同则实现落在另一个槽位上。方法表里可能有祖先的副本（继承时
                # 并入），本类自己声明的才是本类对该槽位的实现（见
                # ClassName.virtual_slot_impl的"本类实现优先"），故先在本类声明的
                # 方法里找身份匹配者
                own: list[MethodName] = [
                    impl for impl in candidates if _method_declared_in(impl, self._decl)]
                matching: Optional[MethodName] = next(
                    (impl for impl in own
                     if impl.virtual_arg_types == m.virtual_arg_types), None)
                if matching is None:
                    if any(impl.virtual_arg_types == m.virtual_arg_types for impl in candidates):
                        # 本类没有重写接口方法，槽位由祖先的实现填充；
                        # 该实现的签名已在祖先类的这一检查中查过
                        continue
                    if require:
                        shown: MethodName = own[0] if len(own) > 0 else candidates[0]
                        raise CompilerException(
                            f"Class {name} does not implement "
                            f"{interface_name}.{m_name}() with the interface's parameter types: "
                            f"the interface declares "
                            f"{_method_signature_text(m, self._symbol_table)} but the class "
                            f"implements "
                            f"{_method_signature_text(shown, self._symbol_table)}. "
                            f"Calls through the interface dispatch by method name and parameter "
                            f"types, so this implementation does not fill the interface's slot "
                            f"(calling it through the interface crashes); the parameter types must "
                            f"match the interface's exactly.", self._src_info)
                    continue
                if require and not _return_types_compatible(matching, m, self._symbol_table):
                    raise CompilerException(
                        f"Class {name} implements {interface_name}.{m_name}() with a different "
                        f"return type: the interface declares "
                        f"{_method_signature_text(m, self._symbol_table)} but the class "
                        f"implements "
                        f"{_method_signature_text(matching, self._symbol_table)}. Calls "
                        f"through the interface use the interface's signature, so the caller "
                        f"would read the result as the interface's return type (crash at run "
                        f"time); the return type must match the interface's.", self._src_info)

    def _check_virtual_overrides(self) -> None:
        """校验重写父类虚方法的返回类型（见.ai_changes/0.1/35五.B）。

        虚方法槽位身份为（方法名, 不含接收者的形参类型名）：子类中身份相同的
        方法**填充的是父类的那一个槽位**，而按父类（静态类型）书写的调用点用的是
        父类的签名（返回槽位、结构体布局按父类声明给出）。子类重写却换了布局不同
        的返回类型时（`fn f() -> (string r)`被重写为`fn f() -> (int32 r)`），
        父类类型的调用点按string读一个int32槽位，实测运行期崩溃（0xC0000005）。

        形参表不同则身份不同（是重载而不是重写，占的是另一个槽位，父类槽位仍由
        父类的实现填充，实测可用），故不检查形参。接口方法的重写由
        _check_interface_implementations 按接口声明检查（本类可能没有直接`impl`
        该接口，接口经祖先继承而来），两者判据相同（见_return_types_compatible）。

        抽象方法（父类只声明未实现）同样在槽位表中占位，故也对照其声明检查。
        泛型占位符（签名未完全实例化）与原生方法（不在编译期虚表中占位）跳过，
        非重写的新方法没有可对照的父声明，同样跳过。
        """
        name: str = self._self_name
        for (own_name, _), own_m in self._decl.methods.items():
            if not own_m.is_virtual or own_m.is_abstract:
                continue
            identity: tuple[str, tuple[str, ...]] = (own_name, own_m.virtual_arg_types)
            base: Optional[MethodName] = _chain_virtual_method(self._decl.parent, identity)
            if base is None:
                continue
            if not all(symbol_module.type_is_fully_concrete(t)
                       for t in _method_signature_types(own_m) + _method_signature_types(base)):
                continue
            if not _return_types_compatible(own_m, base, self._symbol_table):
                raise CompilerException(
                    f"Class {name} overrides "
                    f"{symbol_module.display_type_name(base.cls, self._symbol_table)}.{own_name}() "
                    f"with a different return type: the base class declares "
                    f"{_method_signature_text(base, self._symbol_table)} but the override "
                    f"implements {_method_signature_text(own_m, self._symbol_table)}. A call "
                    f"through the base type uses the base class's signature (the override fills "
                    f"the same virtual slot), so the caller would read the result as the base "
                    f"class's return type (crash at run time); the return type must match the "
                    f"base class's.", self._src_info)

    def add_method(self, method: SqDef) -> None:
        """向类中添加方法定义。"""
        self._decl: ClassName
        if method.is_generic_method:
            # 泛型方法：模板按"裸方法名+自身泛型参数个数"登记（与实例化请求中的
            # 标记同名，见GenericMethodMarker.method_key_of），不在类的定义中
            # 输出（见_generic_method_defs与.ai_changes/0.1/210二.12）
            key: str = GenericMethodMarker.method_key_of(
                method._method_decl.bare_name, len(method._method_decl.own_generic_args))
            if key in self._generic_method_defs:
                raise CompilerException(f"{method.self_name} is already defined.", method._src_info)
            self._generic_method_defs[key] = method
            return
        if method.self_name in self._methods:
            raise CompilerException(f"{method.self_name} is already defined.", method._src_info)
        self._methods[method.self_name] = method

    def add_static_prop(self, name: str, value: Expression) -> None:
        """向类中添加静态属性的初始值。"""
        if name not in self._decl.properties:
            raise CompilerException(f"{name} is not a property of {self._self_name}.", value.src_info)
        if self._decl.properties[name] in self._static_properties:
            raise CompilerException(f"{name} is already defined.", value.src_info)
        self._static_properties[self._decl.properties[name]] = value

    @property
    def decl(self) -> ClassName:
        """获取类的类型声明。"""
        return self._decl

    def finish(self) -> None:
        """完成类定义。"""
        if self._is_finished:
            raise InternalCompilerException("ClassDef is already finished", self._src_info)
        self._is_finished = True

    @property
    def import_guard_name(self) -> str:
        """获取本类"按名导入"时由导入方定义的导入宏名（见header的守卫）。

        与FromImportDef按`from X import Y`生成的宏同名（`_VIOLA_IMPORT_<模块>$<类名>`，
        见FromImportDef.header）：本模块内被引用的类型据此把自己挂到引用者的
        导入条件下（见set_extra_guard_conditions与project.SourceFile.write）。
        """
        return f"_VIOLA_IMPORT_{self._import_name}"

    @property
    def uses_import_guard(self) -> bool:
        """判断本类的头文件块是否按导入宏条件输出（见header）。

        只有普通类（非原生绑定、非泛型实例、非export）的头文件块带导入守卫；
        其余几类的块无条件输出，因而无需（也无法）为它们补导入条件。
        """
        return not self._is_native and not self._is_from_generic and not self._decl.export

    def set_extra_guard_conditions(self, conditions: list[str]) -> None:
        """设置本类头文件块的附加导入条件（见header与.ai_changes/0.1/226二.8）。

        条件由SourceFile.write按本模块的类引用关系算出（见project.py的
        _apply_nested_type_guards）：形如`_VIOLA_IMPORT_<模块>$<引用者>`。
        按**设置**而非追加给出，使同一次编译里write被调用多次（见
        main_controller的两趟编译）时结果不变。
        """
        self._extra_guard_conditions = list(conditions)

    @property
    def vtable_init_text(self) -> str:
        """获取类的虚函数表初始化代码文本（不含静态属性与方法的全局初始化）。

        单列出来是因为它的求值位置有硬要求：泛型实例的$$vtable必须在**任何**使用
        该实例的代码之前初始化（模块级语句可以直接构造实例并调用其方法），故跨模块
        实例的这段文本由Project按"插入模块初始化函数开头"补齐（见
        add_front_body_text）；静态属性与方法的全局初始化文本仍留在末尾。
        """
        if self._is_native:
            # 原生绑定类：虚函数表与静态属性由运行库定义
            return ""
        # 虚方法槽位数组：由virtual_slot_impl按槽位给出同步实现与异步包装，
        # 子类重写的方法占用父类的同一槽位，从而实现按对象实际类型的分派
        # （见.ai_changes/0.1/161）
        vfunc_text: str = self._vfunc_array_name if self._vfunc_array_text != "" else "NULL"
        vfunc_assign: list[str] = []
        # 虚析构入口（见.ai_changes/0.1/170(a)）
        delete_entry_text: list[str] = self._delete_entry_text
        if self._parent_vtable_name == "NULL" or \
                (self._decl.parent is not None and self._decl.parent.is_generic):
            # 泛型基类的TypeInfo全局变量不会生成，其运行时父指针置空
            parent_vtable_ref: str = "NULL"
        else:
            # 父虚函数表是ClassTypeInfo，而$parent字段的声明类型是TypeInfo基类型，
            # 故取地址后转换（见.ai_changes/0.1/205六）
            parent_vtable_ref = f"({BASE_TYPE_INFO_T} *)&{self._parent_vtable_name}"
        result: list[str] = [
            f"{self._vtable_name}.$parent = {parent_vtable_ref};",
            f"{self._vtable_name}.vfunc = {vfunc_text};",
            *vfunc_assign,
            *delete_entry_text,
            # 类名：未定义toString的类由其默认转换返回（见.ai_changes/0.1/175(b)）
            f"{self._vtable_name}.$name = \"{self._decl.raw_name}\";",
            # 接口实现表：接口类型的接收者据此分派（见.ai_changes/0.1/170(c)）
            f"{self._vtable_name}.$interfaces = "
            f"{self._interface_table_name if self._interface_table_text != '' else 'NULL'};",
            # 动态克隆入口（见_clone_text与.ai_changes/0.1/253二.8）：运行库手写
            # 布局的类（异常族）保持NULL，调用方退回按静态类型复制
            f"{self._vtable_name}.$clone = "
            f"{(f'(void *)&{self._clone_func_name}') if self._clone_supported else 'NULL'};",
        ]
        return "\n".join(result)

    @property
    def _clone_supported(self) -> bool:
        """本类是否生成运行期动态克隆实现（见_clone_text）。

        接口没有实例，cpart类的结构体由用户C定义（可能没有$$vtable字段），
        两者都不生成；原生绑定类不经过本属性（outer_text为None）。
        """
        return not self._decl.is_interface and not self._decl.is_c_part

    @property
    def _clone_func_name(self) -> str:
        """本类克隆实现的C名（文件内static，只经$$vtable的$clone指针调用）。"""
        return f"{self._decl.name}$$clone"

    @property
    def _clone_text(self) -> str:
        """获取本类"按实际类分配并逐成员复制"的C实现（.ai_changes/0.1/253二.8(b)）。

        对象更新式`obj => { ... }`的源对象静态类型可能是基类/接口：原先按静态
        类型`malloc(sizeof(基类))`并逐成员复制，却把源对象的**动态vtable**一并
        复制过去——随后经vtable调用派生类的覆写方法时访问派生类成员，落在分配
        块之外（Windows实测0xC0000374，探针agExpl253B/p15c_plain_base、
        p15b_slice_update、p15a_iface_update）。用户答复按(b)"按运行期动态类型
        复制"修复：每个非cpart类生成一个克隆入口写进ClassTypeInfo的$clone，
        更新点经viola$lang$cloneObject按源对象的$$vtable分派到**实际类**的实现。

        克隆语义与原来的静态副本一致：浅复制（对象成员retain一次），
        $refCount=1、$parent=NULL、$$vtable指向本类。unsafe成员不retain
        （析构也不释放它们，见_member_release_texts的同一口径）；静态属性不是
        结构体成员（原先的静态副本会生成`copy->STATIC = ...`，C编译不过）。
        """
        if not self._clone_supported:
            return ""
        cls_name: str = self._decl.name
        lines: list[str] = [
            f"static void *{self._clone_func_name}(void *source) {{",
            f"\t{cls_name} *src = ({cls_name} *)source;",
            f"\t{cls_name} *copy = ({cls_name} *)viola$calloc(1, sizeof({cls_name}));",
            "\tcopy->$refCount = 1;",
            "\tcopy->$parent = NULL;",
            f"\tcopy->$$vtable = (viola$lang$ptr)&{self._vtable_name};",
        ]
        for prop in self._decl.ordered_properties:
            name: str = prop.self_name
            if prop.is_static or name in ("$refCount", "$parent", "$$vtable"):
                continue
            c_name: str = prop.c_self_name
            lines.append(f"\tcopy->{c_name} = src->{c_name};")
            if type_holds_object(prop.type) and not prop.is_unsafe:
                lines.append("\t" + symbol_module.retain_text(f"copy->{c_name}"))
        lines.append("\treturn copy;")
        lines.append("}")
        return "\n".join(lines)

    @property
    def statics_init_text(self) -> str:
        """获取类的静态属性与方法默认值的全局初始化代码文本（见vtable_init_text）。"""
        if self._is_native:
            return ""
        methods_global_text: list[str] = list(
            filter(lambda x: x is not None, map(lambda x: x.global_init_text, self._methods.values()))
        )
        static_props_global_text: list[str] = []
        for prop, value in self._static_properties.items():
            if not _static_prop_has_c_definition(prop):
                continue
            # 静态属性初值在add_def时就要渲染（早于Project.optimize）：先折叠
            # 一次，使`[] == []`/`[].toString()`等形状按字面量输出（见
            # ConstDef.finish与.ai_changes/0.1/263）。折叠结果是新对象，写回表内
            # 供后续（如ClassDef.optimize）复用
            optimized: Expression = value.optimize()
            if optimized is not value:
                self._static_properties[prop] = optimized
                value = optimized
            for text in [
                value.global_init_text,
                value.head_text,
                value.front_text,
                f"{prop.name} = {value.text};"
            ]:
                if text is not None:
                    static_props_global_text.append(text)
        if len(static_props_global_text) == 0:
            return "\n".join(methods_global_text)
        # 一个实例的静态属性初始化各自一个**语句块**：初始化文本会被追加进模块的
        # __global__（同一个C函数），而同一泛型模板的各实例初值是同一表达式对象的
        # 多份拷贝，其临时变量同名（如`viola$lang$empty$$array *$$_1`）——不划分
        # 作用域时同一函数里重复声明同名局部变量，C层报redefinition
        # （见.ai_changes/0.1/242二.7(c)）
        return "\n".join([
            "{", *static_props_global_text, "}", *methods_global_text
        ])

    @property
    def global_init_text(self) -> str:
        """获取类的全局初始化代码文本（虚函数表和静态属性）。"""
        return "\n".join(filter(lambda x: x != "", [self.vtable_init_text, self.statics_init_text]))

    @property
    def module_init_used_variables(self) -> set[VariableName]:
        """获取类初始化文本（静态属性、方法默认值）在模块初始化期读取的变量。

        这些文本由本类的global_init_text在源码位置求值（见statics_init_text），
        模块级async的首次使用等待据此插到它们之前（.ai_changes/0.1/249二.1/五·D2）。
        """
        result: set[VariableName] = set()
        for value in self._static_properties.values():
            result |= value.used_variables
        for method in self._methods.values():
            result |= method.module_init_used_variables
        return result

    @property
    def module_init_expressions(self) -> list[Expression]:
        """获取静态属性初值与方法默认值的表达式（.ai_changes/0.1/250二.8）。

        这些表达式在模块初始化期求值；其中调用的函数/方法体读取模块级async
        变量时，等待要先于这段初始化文本（与module_init_used_variables的
        直接读取同一口径，间接读取经调用点传递）。
        """
        result: list[Expression] = list(self._static_properties.values())
        for method in self._methods.values():
            result.extend(method.module_init_expressions)
        return result

    @property
    def _destructor_name(self) -> Optional[str]:
        """获取本类析构函数的C名称（无则返回None）。"""
        del_method = next(
            (m for (n, _), m in self._decl.methods.items() if n == "__del__"), None)
        return del_method.name if del_method is not None else None

    @property
    def _delete_entry_text(self) -> list[str]:
        """获取虚函数表中析构入口的初始化文本（见.ai_changes/0.1/170(a)）。

        以基类类型持有派生类对象时，释放代码经此按对象的实际类型调用析构函数；
        泛型类模板本身不生成C代码，故不设置（泛型实例不参与虚分派）。
        """
        if self._decl.is_generic:
            return []
        del_name: Optional[str] = self._destructor_name
        if del_name is None:
            return []
        return [f"{self._vtable_name}.$del = (void *)&{del_name};"]

    @property
    def header(self) -> str:
        """获取类在头文件中的声明文本。"""
        self._decl: ClassName
        if self._is_native:
            # 原生绑定类：结构体定义由运行库头文件提供，仅输出方法声明
            return "\n".join(list(map(lambda x: x.header_no_wrap, self._methods.values())))
        if self._is_from_generic:
            # 泛型实例化类：直接输出结构体定义与方法声明（其C类型名由实例化产生，
            # 无需导入守卫）
            return self.header_no_wrap
        if self._decl.export:
            # export声明的类可被链接：直接在头文件中暴露
            return self.header_no_wrap
        method_headers_list: list[str] = list(map(lambda x: x.header_no_wrap, self._methods.values()))
        # 附加导入条件：本模块内把它用作成员/方法签名类型的类被按名导入时，本类
        # 也要输出（见extra_guard_conditions与.ai_changes/0.1/226二.8）。只加在**外层**
        # 守卫上：内层（重命名宏）仍按真正的按名导入给出
        extra_condition: str = "".join(f" || {c}" for c in self._extra_guard_conditions)
        result: list[str] = [
            f"#if _VIOLA_IMPORT_{self._import_name} || _VIOLA_IMPORT_{self._import_all} || _VIOLA_IMPORT_{self._import_module}"
            f"{extra_condition}",
            f"#ifndef _VIOLA_H_{self._import_name}",
            f"#define _VIOLA_H_{self._import_name}",
            self.header_no_wrap,
            f"#if _VIOLA_IMPORT_{self._import_name} || _VIOLA_IMPORT_{self._import_all}",
            rename_define_text(self._decl.self_name, self._decl.name),
            *[rename_define_text(prop.self_name_with_class, prop.name)
              for prop in self._static_properties
              if _static_prop_has_c_definition(prop)],
            "#endif",
            "\n".join(method_headers_list),
            "#endif",
            "#endif"
        ]
        return "\n".join(result)

    @property
    def header_no_wrap(self) -> str:
        """获取类未经包装的头文件声明（结构体定义与方法声明）。"""
        self._decl: ClassName
        if self._is_native:
            # 原生绑定类：结构体定义由运行库头文件提供，仅输出方法声明
            return "\n".join(list(map(lambda x: x.header_no_wrap, self._methods.values())))
        class_info_text: str = f"extern {TYPE_INFO_T} {self._vtable_name};"
        # noinspection PyUnresolvedReferences
        properties_text: str = "\n".join(
            map(
                # 字段名用c_self_name：成员名与C关键字同名时（如`public int64 double;`）
                # 直接写self_name编不出合法C（见.ai_changes/0.1/209二.7）；命中引用计数
                # 字段的判断仍按源码名（$refCount不带$以外的字符，c_self_name与之相同）
                lambda x: f"\t{REFCOUNT_T if x.self_name == REFCOUNT_FIELD_NAME else x.type.c_calling_name}"
                          f" {x.c_self_name};",
                filter(lambda x: not x.is_static, self._decl.ordered_properties)
            )
        )
        # 结构体定义带include guard：wrapper类（如viola.os的Stat/StatVFS、
        # viola.io的file）的“正式”定义位于运行库头文件（runtime.h）中，
        # 供运行库翻译单元与生成代码共用；本TU已包含runtime.h时跳过此处定义，
        # 避免重复定义（见.ai_changes/0.1/113）
        # 结构体定义与前置于其前的前置声明分开（见class_type_def_guard_prefix）：
        # C99不允许重复typedef，而本类类型在各模块头文件中已多次前置声明
        # （见.ai_changes/0.1/197一.7）
        struct_def: list[str] = [
            class_info_text,
            *class_type_def_guard_prefix(self._decl.name),
            properties_text,
            *class_type_def_suffix(),
            *_wrapper_layout_asserts(self._decl, self._decl.ordered_properties)
        ]
        static_props_text: str = "\n".join(
            map(
                lambda x: f"extern {x.type_name_pair_calling};",
                filter(lambda x: x.is_static and _static_prop_has_c_definition(x),
                       self._decl.properties.values())
            )
        )
        # 抽象类原先额外输出一个按抽象方法生成的虚函数表结构体typedef
        # （<类名>$$vfunc），该typedef从未被任何地方使用，且其名称与
        # 虚方法槽位数组（见_vfunc_array_text）冲突，故不再输出（见.ai_changes/0.1/161）
        result_def: list[str] = struct_def
        result_def.append(static_props_text)
        methods_def: list[str] = list(map(lambda x: x.header_no_wrap, self._methods.values()))
        # 父类构造初始化函数声明：供其他模块的子类调用（super = 本类名(...)）
        methods_def.extend(filter(lambda x: x is not None, map(
            lambda m: m.super_init_declare if isinstance(m, ConstructorDef) else None,
            self._methods.values())))
        # 本类各构造函数"带默认值的形参"的全局变量声明：其存储定义在定义本类的
        # 模块中（见SqDef.outer_text），其他模块的子类的默认构造函数隐式调用
        # 本类构造时要取用它们（见ConstructorDef._implicit_super_call_text与
        # .ai_changes/0.1/199一.3），故在头文件中给出extern声明。带include guard的
        # 代码可以出现在所有模块的头文件中，故用固定名称的保护宏
        default_param_decls: list[str] = []
        for method in self._methods.values():
            if not isinstance(method, ConstructorDef):
                continue
            for param in method.default_param_decl_names:
                if param in default_param_decls:
                    continue
                default_param_decls.append(param)
        if len(default_param_decls) > 0:
            methods_def.append("\n".join([
                f"#ifndef _VIOLA_H_{self._decl.name}$__new_defaults",
                f"#define _VIOLA_H_{self._decl.name}$__new_defaults",
                *map(lambda x: f"extern {x};", default_param_decls),
                "#endif"
            ]))
        return "\n".join([*result_def, "\n", *methods_def])

    def instantiation(self, type_args: list[TypeName]) -> "Definition":
        """将类作为泛型类进行实例化（或按泛型方法的实例化请求生成方法实例）。

        类型实参的首个元素为GenericMethodMarker时，本请求是"泛型方法的实例化"
        （泛型方法没有独立的模块级定义可供驱动，其请求登记在所属类的请求通道上，
        见GenericMethodMarker与.ai_changes/0.1/210二.12），返回的是方法的实例；
        否则按泛型类实例化，返回类的实例。
        """
        if len(type_args) > 0 and isinstance(type_args[0], GenericMethodMarker):
            return self._instantiate_generic_method(type_args[0], tuple(type_args[1:]))
        if not self._decl.is_generic:
            raise CompilerException("ClassDef.instantiation called on non-generic class", self._src_info)
        new_cls = deepcopy(self)
        new_cls._decl = self._symbol_table.get_generic_cls_instance(new_cls._decl, tuple(type_args))
        # 虚函数表名随实例化的类名变化，需重新计算
        new_cls._vtable_name = new_cls._decl.vtable_name
        new_cls._parent_vtable_name = f"{new_cls._decl.parent.name}$$vtable" \
            if new_cls._decl.parent != Object else "NULL"
        type_args_dict: dict[GenericArgument, TypeName] = dict(zip(self._decl.generic_args, type_args))
        # 方法体需要"未展开的泛型实例壳"的成员时（自嵌套泛型族的更深一层，见
        # symbol.GenericTable.get_cls_instance与.ai_changes/0.1/240五/D1），该方法在本
        # 实例上不生成实现：更深层的实例不会展开（否则编译不终止），其成员表按
        # UninstantiatedGenericInstanceException报出。该实例未被使用到的方法因而
        # 无需该层的C定义；用户代码真的调用它时，对壳的成员查找会给出明确报错，
        # 而不是编译挂起或生成缺定义的调用。虚方法同样跳过（其实例类的方法表条目
        # 一并摘除，虚槽位按NULL填，见下）；构造/析构不能跳过（对象生命周期要求
        # 必须有实现），保持原样上抛。
        new_methods: dict[str, SqDef] = {}
        for method in self._methods.values():
            try:
                new_methods[method.self_name] = method.instantiation(self._decl, type_args_dict)
            except symbol_module.UninstantiatedGenericInstanceException as exc:
                method_decl = getattr(method, "_method_decl", None)
                if method_decl is not None and method_decl.bare_name in (
                        "__del__", "__new__", "__new__super"):
                    # 构造/析构必须有实现（对象生命周期要求，见上方说明）：不丢弃，
                    # 按原样上抛
                    raise
                # 本方法从实例类的方法表中摘除：其C定义不生成，条目若保留，虚函数表
                # 仍会引用未定义的符号（链接失败），调用点也会生成对不存在函数的调用。
                # 摘除后虚槽位按NULL填入（见ClassName.virtual_slot_impl：本类方法表里
                # 找不到实现、父类槽位身份不同即返回None），调用点按"方法不存在"报出
                dropped_name: Optional[str] = getattr(exc, "instance_c_name", None)
                if dropped_name is not None:
                    for key in [k for k, m in new_cls._decl._methods.items()
                                if m.name == dropped_name]:
                        del new_cls._decl._methods[key]
                symbol_module.Logger("Symbol").warning(
                    f"Method {method.self_name} of generic instance "
                    f"{new_cls._decl.source_name} was skipped: its body needs a deeper "
                    f"level of a self-nesting generic family, which is not expanded."
                )
        new_cls._methods = new_methods
        # 静态属性的初值同样随类型实参替换，并改挂到**实例自己的**属性对象上
        # （实例的属性表由instantiation_full重建，见.ai_changes/0.1/242二.7(c)）：
        # 初值里按声明类型推断出的类型（空数组字面量的元素类型）与临时变量都随之
        # 换成实例的具体类型。原先初值沿用的是模板的表达式对象、也不做替换，
        # 实例的存储类型已按实参换成Box__N$$array而初值仍按模板的类型生成
        new_static_props: dict[symbol_module.PropertyVariableName, Expression] = {}
        for prop, value in self._static_properties.items():
            inst_prop: Optional[VariableName] = new_cls._decl.properties.get(prop.self_name)
            new_static_props[inst_prop if inst_prop is not None else prop] = \
                value.instantiation(type_args_dict)
        new_cls._static_properties = new_static_props
        # 泛型方法本身不实例化（其类型中的方法泛型参数未替换），各实例按
        # _instantiate_generic_method单独生成
        new_cls._generic_method_defs = {}
        new_cls._is_from_generic = True
        return new_cls

    def _instantiate_generic_method(self, marker: GenericMethodMarker,
                                    args: tuple[TypeName, ...]) -> "SqDef":
        """按泛型方法的实例化请求生成方法实例（见.ai_changes/0.1/210二.12）。

        marker: 请求中的方法标记（给出模板类与模板方法的自身名）；
        args: 类型实参，"所在类的实参 + 方法自身的实参"（所在类不是泛型类时前者为空）。
        """
        if marker.cls_name != self._decl.name:
            raise InternalCompilerException(
                f"Generic method marker {marker.name} does not belong to class {self._decl.name}.",
                self._src_info)
        template_sq: Optional[SqDef] = self._generic_method_defs.get(marker.method_key)
        if template_sq is None:
            raise InternalCompilerException(
                f"Generic method {marker.method_key} not found in class {self._decl.name}.",
                self._src_info)
        decl_generic_args: list[GenericArgument] = self._decl.generic_args if self._decl.is_generic else []
        # noinspection PyTypeChecker
        class_args: tuple[TypeName, ...] = tuple(args[:len(decl_generic_args)])
        method_args: tuple[TypeName, ...] = tuple(args[len(decl_generic_args):])
        if len(method_args) != marker.method_arg_count:
            raise InternalCompilerException(
                f"Wrong type argument count in request {marker.name}.", self._src_info)
        if not self._decl.is_generic:
            addressing_cls: ClassName = self._decl
        else:
            # 泛型类的方法：实例化后的方法位于该类的实例类上
            # （其C名、接收者类型与实例类相关）
            addressing_cls = self._symbol_table.get_generic_cls_instance(self._decl, class_args)
        addressing_method: Optional[MethodName] = addressing_cls.find_generic_method(
            marker.method_bare_name, len(method_args))
        if addressing_method is None:
            raise InternalCompilerException(
                f"Generic method {marker.name} not found in class {addressing_cls.name}.",
                self._src_info)
        inst_method: MethodName = addressing_cls.get_generic_method(addressing_method, method_args)
        # 模板方法的类型参数为"类的泛型参数+方法的泛型参数"（见MethodName.__init__），
        # 与请求中的实参顺序一致
        template_names: list[str] = template_sq.type.generic_args_str or []
        type_args_dict: dict[GenericArgument, TypeName] = dict(zip(
            map(lambda n: GenericArgument(self._src_info, n), template_names),
            (*class_args, *method_args)
        ))
        return template_sq.instantiation_generic_method(inst_method, self._decl, type_args_dict)

    def instantiation_full_all(self) -> list["Definition"]:
        """获取类的所有泛型实例化结果。"""
        type_args_list: list[tuple[TypeName, ...]] = self._symbol_table.get_all_to_instantiate_symbols(
            self._src_info, self._decl)
        instances: list[Definition] = list(map(lambda t: self.instantiation(t), type_args_list))
        if not self._decl.is_generic:
            # 非泛型类本身没有"实例"，但含泛型方法的类也要由本定义发出：
            # 其C定义（结构体、虚函数表、普通方法）必须照常输出，
            # 故把它自己列在首位（见.ai_changes/0.1/210二.12）
            return [self, *instances]
        return instances

    @property
    def is_finished(self) -> bool:
        """获取类定义是否已完成。"""
        return self._is_finished

    @property
    def is_generic(self) -> bool:
        """获取类是否为泛型类（含"自身非泛型但声明了泛型方法"的类）。

        含泛型方法的类同样要进入泛型定义表（project.SourceFile._initialize_
        all_symbols按is_generic筛选）：泛型方法没有独立的模块级定义，其各实例
        由所属类的实例化请求驱动生成（见_instantiate_generic_method与开发疑问
        记录210二.12）。非泛型类在instantiation_full_all中原样列出，其C定义
        照常输出。
        """
        return self._decl.is_generic or len(self._generic_method_defs) > 0

    def optimize(self) -> "ClassDef":
        """优化类定义及其所有方法。"""
        for k, v in self._methods.items():
            self._methods[k] = v.optimize()
        return self

    @property
    def _is_unsafe_managed_class(self) -> bool:
        """获取本类的实例是否按"wrapper/unsafe类对象"参与async串行化（见.ai_changes/0.1/245二.9）。

        判据与静态判据（expression._is_wrapper_or_unsafe_class）同一口径：类自身
        以`wrapper`/`unsafe`声明、或绑定到编译器内置的wrapper类（is_source_wrapper，
        含string/file/异常族/Function）；**祖先命中同样算**——wrapper/unsafe类允许
        派生子类，子类的内存管理与祖先同为手动管理，动态类型落到子类时也要串行化。
        泛型实例不复制声明上的wrapper/unsafe标记，故再按模板（_generic_origin）判一次
        （is_source_wrapper自身已含该回退）。结果写进类型信息常量的$flags
        （VIOLA_CLASS_FLAG_UNSAFE_MANAGED，见runtime.h），供运行期判定
        （viola$lang$isUnsafeManagedObject，见backend/expression.py的
        _uses_managed_enqueue）。
        """
        cls: Optional[ClassName] = self._decl
        while cls is not None:
            if cls.is_wrapper or cls.is_unsafe or cls.is_source_wrapper:
                return True
            origin: Optional[ClassName] = cls._generic_origin
            if origin is not None and (origin.is_wrapper or origin.is_unsafe):
                return True
            cls = cls.parent
        return False

    def _is_inherited_static_prop(self, prop: VariableName) -> bool:
        """判断静态属性是否继承自父类/父接口（D3：存储定义只能由声明它的类生成）。

        符号表在读完类体后会把父类的属性对象并入本类成员表（供`Derived.S`这类
        继承成员查找，见symbol.SymbolTable._read_class_decl，并登记到
        ClassName.inherited_property_names）。若本类的C外层文本也按成员表逐个
        生成静态存储定义，派生类所在模块就会替基类再定义一份
        `基类命名空间$基类$S`：同模块内多个tentative definition会合并，跨模块则
        两个目标文件各有一份定义，链接报duplicate symbol（inh1/4/6/8、接口继承
        ifinh）。故只对**本类自己声明的**静态属性生成存储定义（同名遮蔽由子类
        重新声明，不属于继承集合，仍归本类）。头文件的extern不受影响。
        """
        return prop.self_name in self._decl.inherited_property_names

    @property
    def outer_text(self) -> Optional[str]:
        """获取类的外层代码文本（虚函数表定义、方法和静态属性的外层声明）。"""
        if self._is_native:
            # 原生绑定类：虚函数表等全局定义由运行库提供
            return None
        # 类的类型信息（ClassTypeInfo）全局变量定义：$kind与$flags在定义处给出，
        # 其余字段在__global__中初始化（$parent、vfunc、$del、$name、$interfaces，
        # 字段顺序见runtime.h与.ai_changes/0.1/199二.3）。$flags在定义处给出是因为
        # 它是编译期常量（见_is_unsafe_managed_class），且只写一次避免
        # -Wmissing-field-initializers（见.ai_changes/0.1/245二.9）
        kind_text: str = "VIOLA_TYPE_KIND_INTERFACE" if self._decl.is_interface else "VIOLA_TYPE_KIND_CLASS"
        flags_text: str = "VIOLA_CLASS_FLAG_UNSAFE_MANAGED" \
            if self._is_unsafe_managed_class else "0"
        if is_owner_tracked_class(self._decl):
            # $flags高位编码$ownerThread字段的偏移/8（见runtime.h的
            # VIOLA_CLASS_FLAG_OWNER_OFFSET_SHIFT与.ai_changes/0.1/258五·258.2）：
            # 定义在普通基类上的方法入口据此在运行期判断动态类型是否受管并
            # 找到该字段。offsetof是编译期常量（C99的整数常量表达式，gcc/
            # clang/zig cc均支持用于静态初始化）。
            offset_bits: str = (f"(((viola$lang$uint32)(offsetof({self._decl.c_alloc_name}, "
                                f"{OWNER_THREAD_FIELD_NAME}) / 8)) "
                                f"<< VIOLA_CLASS_FLAG_OWNER_OFFSET_SHIFT)")
            flags_text = f"(VIOLA_CLASS_FLAG_UNSAFE_MANAGED | {offset_bits})"
        # $clone（末尾字段）在__global__里指向本类的克隆实现（见_clone_text）
        vtable_def: str = f"{TYPE_INFO_T} {self._vtable_name} = " \
                         f"{{NULL, NULL, {kind_text}, NULL, NULL, NULL, {flags_text}, NULL}};"
        # 虚方法槽位数组：必须在__global__之前定义（__global__中取其地址）
        vfunc_def: str = self._vfunc_array_text
        interface_def: str = self._interface_table_text
        static_props_def: str = "\n".join(map(
            lambda x: f"{x.type.c_calling_name} {x.name};",
            filter(lambda x: x.is_static and _static_prop_has_c_definition(x)
                   and not self._is_inherited_static_prop(x),
                   self._decl.properties.values())
        ))
        methods_result = "\n".join(filter(lambda x: x is not None, map(lambda x: x.outer_text, self._methods.values())))
        props_result = "\n".join(filter(lambda x: x is not None, map(
            lambda x: x.outer_text,
            (value for prop, value in self._static_properties.items()
             if _static_prop_has_c_definition(prop)))))
        result: str = "\n".join([vtable_def, self._clone_text, vfunc_def, interface_def,
                                 static_props_def, methods_result, props_result])
        return result if result != "" else None

    def _interface_slot_array_name(self, interface: ClassName) -> str:
        """获取本类对某接口的槽位数组C名称。"""
        return f"{self._decl.name}$$iface${interface.name}"

    @property
    def _interface_table_name(self) -> str:
        """获取本类接口条目表的C名称。"""
        return f"{self._decl.name}$$ifaceTable"

    @property
    def _interface_table_text(self) -> str:
        """获取本类对各个接口的槽位数组与接口条目表的定义文本。

        接口不在继承链上（一个类可实现多个接口），故接口的实现单独成表：
        每个接口一个槽位数组（下标由接口自身的方法顺序决定，因而同一个接口在
        所有实现类中下标一致），再由接口条目表把"接口 -> 槽位数组"列出。
        接口类型的接收者据此分派（见.ai_changes/0.1/170(c)）。
        原生类与泛型类模板不生成（泛型实例不参与虚分派）。
        """
        if self._is_native or self._decl.is_generic:
            return ""
        interfaces: list[ClassName] = [i for i in self._decl.all_interfaces if not i.is_generic]
        if len(interfaces) == 0:
            return ""
        texts: list[str] = []
        entries: list[str] = []
        for interface in interfaces:
            slots: list[tuple[str, tuple[str, ...]]] = interface.virtual_slots
            impls = self._decl.interface_slots(interface)
            if len(slots) == 0:
                # $interface字段的声明类型是TypeInfo基类型，故取地址后转换
                # （见.ai_changes/0.1/205六）
                entries.append(f"\t{{({BASE_TYPE_INFO_T} *)&{interface.vtable_name}, NULL}}")
                continue
            slot_lines: list[str] = []
            for impl in impls:
                if impl is None:
                    slot_lines.append("\t{NULL, NULL}")
                    continue
                slot_lines.append(f"\t{{(void *)&{impl.name}, (void *)&{impl.name}$async}}")
            texts.append("\n".join([
                f"static {VFUNC_SLOT_T} {self._interface_slot_array_name(interface)}[] = {{",
                ",\n".join(slot_lines),
                "};"
            ]))
            entries.append(
                f"\t{{({BASE_TYPE_INFO_T} *)&{interface.vtable_name}, "
                f"{self._interface_slot_array_name(interface)}}}")
        if len(entries) == 0:
            return ""
        texts.append("\n".join([
            f"static const {INTERFACE_ENTRY_T} {self._interface_table_name}[] = {{",
            ",\n".join(entries) + ",",
            "\t{NULL, NULL}",
            "};"
        ]))
        return "\n".join(texts)

    @property
    def _vfunc_array_name(self) -> str:
        """获取虚方法槽位数组的C名称。"""
        return f"{self._decl.name}$$vfunc"

    @property
    def _vfunc_array_text(self) -> str:
        """获取虚方法槽位数组的定义文本（文件作用域，见.ai_changes/0.1/161）。

        槽位下标与父类一致，因此子类的数组可直接引用父类的实现（未重写时）
        或自身的重写实现；抽象方法没有实现，对应槽位为NULL，由实现它的子类
        填入。
        """
        if self._is_native or self._decl.is_generic:
            # 原生类的实现由运行库提供；泛型类模板本身不生成C代码
            # （泛型实例不参与虚方法分派，见ClassName.is_generic_instance）
            return ""
        slots: list[tuple[str, tuple[str, ...]]] = self._decl.virtual_slots
        if len(slots) == 0:
            return ""
        entries: list[str] = []
        for index in range(len(slots)):
            impl = self._decl.virtual_slot_impl(index)
            if impl is None:
                entries.append("\t{NULL, NULL}")
                continue
            entries.append(f"\t{{(void *)&{impl.name}, (void *)&{impl.name}$async}}")
        return "\n".join([
            f"static {VFUNC_SLOT_T} {self._vfunc_array_name}[] = {{",
            ",\n".join(entries),
            "};"
        ])

    @property
    def source(self) -> str:
        """获取类的源代码文本。"""
        if self._is_native:
            # 原生绑定类：实现由运行库提供，不生成任何C代码
            return f"// native class {self._decl.raw_name}"
        methods_def: list[str] = list(map(lambda x: x.source, self._methods.values()))
        # 父类构造初始化函数：供子类以super = 本类名(...)在已分配对象上初始化本类成员
        methods_def.extend(filter(lambda x: x is not None, map(
            lambda m: m.super_init_source if isinstance(m, ConstructorDef) else None,
            self._methods.values())))
        rename_define: str = rename_define_text(self._decl.self_name, self._decl.name)
        return "\n\n".join(methods_def + [rename_define])

class CPartImportDef(Definition):
    """C 语言头文件导入定义，生成 extern "C" 包装的 #include 指令。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, include_path: str) -> None:
        """
        初始化 C 部分导入定义。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param include_path: 头文件路径。
        """
        super().__init__(src_info, symbol_table)
        if include_path.strip() == "":
            # 前端已拒绝`import cpart ;`（见.ai_changes/0.1/265五·D42）；这里兜底
            # 缓存/其它来源产生的空载荷，避免生成`#include `或Python回溯。
            raise CompilerException(
                "Expected a C include after 'import cpart' (write the header name as "
                "it appears in '#include', e.g. <stdio.h> or \"local.h\").", src_info)
        self._include_path: str = include_path

    @property
    def global_init_text(self) -> Optional[str]:
        return None

    @property
    def header(self) -> str:
        return "\n".join([
            "#ifdef __cplusplus",
            "extern \"C\" {",
            "#endif",
            f"#include {self._include_path}",
            "#ifdef __cplusplus",
            "}",
            "#endif"
        ])

    @property
    def is_finished(self) -> bool:
        return True

    def optimize(self) -> "Definition":
        return self

    @property
    def outer_text(self) -> Optional[str]:
        return None

    @property
    def source(self) -> str:
        return f"// #include {self._include_path}"


class FromImportDef(Definition):
    """from ... import ... 导入定义，生成条件编译的 #include 指令。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, root_path: str, module_path: str,
                 def_name: list[str], implicit: bool = False) -> None:
        """
        初始化 from...import 导入定义。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param root_path: 项目根路径。
        :param module_path: 模块路径（用户书写的形式，点号分隔）。
        :param def_name: 导入的符号名列表。
        :param implicit: 是否是编译器注入的导入（见.ai_changes/0.1/230二.3）：
            隐式导入不登记源码可见性——用户没有要求看见那个模块的名字。
        """
        super().__init__(src_info, symbol_table)
        self._root_path: str = root_path
        self._module_path: str = module_path
        if len(def_name) == 1 and def_name[0] == "*":
            def_name = ["__all__"]
        self._def_name: list[str] = def_name
        self._module_abs: Optional[str] = None
        self._get_include_path()
        self._namespace = self._get_namespace()
        # 源码可见性（见symbol.SymbolTable.mark_source_imported_namespace）：
        # 登记"本模块直接导入了这个模块"，其符号因而对源码可见（传递依赖不登记）。
        # 登记的是**用户书写的模块路径**（点号形式）——符号表里导入条目的
        # 命名空间正是按这个写法限定出来的，两者必须逐字一致；隐式导入
        # （implicit）另记，不构成内置异常族类名的保留判据
        symbol_table.mark_source_imported_namespace(module_path, implicit)
        if not implicit:
            # 显式 `from 模块 import 名字`：记下名字与模块，供使用点报
            # "该模块没有这个符号"（见.ai_changes/0.1/247五·D12）。通配/模块导入
            # 不登记具体名字。
            for def_name in self._def_name:
                if def_name in ("__all__", "__module__", "*"):
                    continue
                symbol_table.note_from_import_name(module_path, def_name)

    @property
    def imported_src_path(self) -> Optional[str]:
        """获取被导入模块的源文件路径（无扩展名部分的绝对路径+.vla）。"""
        if self._module_abs is None:
            return None
        return self._module_abs + ".vla"

    @property
    def global_init_text(self) -> Optional[str]:
        return None

    @property
    def header(self) -> str:
        include_path: str = self._module_path.replace(os.sep, "/")
        result: list[str] = [
            *[f"#define _VIOLA_IMPORT_{self._namespace}${def_name} 1" for def_name in self._def_name],
            f"#include \"{include_path}.vla.h\""
        ]
        return "\n".join(result)

    @property
    def is_finished(self) -> bool:
        return True

    def optimize(self) -> "Definition":
        return self

    @property
    def outer_text(self) -> Optional[str]:
        return None

    @property
    def source(self) -> str:
        return f"// from {self._module_path} import {', '.join(self._def_name)}"

    def _get_include_path(self) -> None:
        """解析模块路径为相对于源文件的 #include 路径。"""
        # 处理相对导入（以点开头，如.from_import的相对模块）
        rel_dots: int = 0
        while self._module_path.startswith("."):
            self._module_path = self._module_path[1:]
            rel_dots += 1
        module_rel: str = self._module_path.replace(".", os.sep)
        # 在项目根与VIOLA_HOME根中寻找模块
        roots: list[str] = [self._root_path]
        if "VIOLA_HOME" in os.environ:
            roots += [r for r in os.environ["VIOLA_HOME"].split(";" if os.name == "nt" else ":") if r.strip() != ""]
        module_abs: Optional[str] = None
        module_root: Optional[str] = None
        if rel_dots > 0:
            base: str = os.path.dirname(self._src_info.path)
            for _ in range(rel_dots - 1):
                base = os.path.dirname(base)
            candidate: str = os.path.join(base, module_rel)
            if os.path.exists(candidate + ".vla"):
                module_abs = candidate
                module_root = self._root_path
        if module_abs is None:
            for root in roots:
                candidate = os.path.join(root, module_rel)
                if os.path.exists(candidate + ".vla"):
                    module_abs = candidate
                    module_root = root
                    break
        if module_abs is None:
            raise CompilerException(f"{self._module_path} is not a valid module path.", self._src_info)
        self._module_abs = os.path.abspath(module_abs)
        if module_root is not None and os.path.abspath(module_root) != os.path.abspath(self._root_path):
            # 运行库模块：输出到输出目录下相对VIOLA_HOME的路径，include使用该相对路径
            self._module_path = os.path.relpath(module_abs, module_root)
        else:
            # 项目内模块：输出目录镜像项目布局，include相对于当前源文件目录
            self._module_path = os.path.relpath(module_abs, os.path.dirname(self._src_info.path))

    def _get_namespace(self) -> str:
        """获取模块路径对应的命名空间字符串。"""
        abs_path: str = os.path.abspath(os.path.join(self._root_path, self._module_path))
        rel_path_about_root: str = os.path.relpath(abs_path, self._root_path)
        return rel_path_about_root.replace(os.sep, "$")


class Closure(Expression):
    """闭包表达式，封装一个函数定义及其捕获的外部变量。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        """
        初始化闭包表达式。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        """
        super().__init__(src_info, symbol_table)
        self._var_name: str = self._symbol_table.get_counter()
        self._sq_def: Optional[SqDef] = None
        self._inline_mapping: dict[str, str] = {}

    def as_async(self) -> "Expression":
        """闭包作为异步表达式使用。"""
        return self

    def as_inline(self, inline_mapping: dict[str, str]) -> "Expression":
        """将闭包中的变量名映射为内联变量。"""
        new_expr = copy(self)
        new_expr._inline_mapping = inline_mapping
        new_expr._inline_mapping[self._var_name] = self._symbol_table.get_counter()
        new_expr._var_name = new_expr.inline_mapping[self._var_name]
        return new_expr

    def check_tail_recursive(self, func_name: str) -> "Expression":
        """闭包不参与尾递归优化。"""
        return self

    @property
    def front_text(self) -> Optional[str]:
        """获取闭包的前置代码（分配Function结构体）。

        0.1起闭包结构体更名为viola.lang.function.Function（原Closure），
        包含asyncPtr/syncPtr/capture/argNames四个成员。
        """
        arg_names: list[str] = self._sq_def._decl.arg_names
        # 分配一律走运行库的viola$malloc/viola$mallocArray：分配失败时报错后崩溃，
        # 不再是不判NULL的空指针写（见.ai_changes/0.1/206）
        arg_names_setting: list[str] = [
            f"{self._var_name}->argNames = "
            f"(viola$lang$string$$array *)viola$malloc(sizeof(viola$lang$string$$array));",
            f"{self._var_name}->argNames->$refCount = 1;",
            f"{self._var_name}->argNames->$parent = NULL;",
            # 运行期类型信息（偏移16，见.ai_changes/0.1/216）：argNames是string[]，
            # 指向运行库提供的viola$lang$string$$array$$tag（常量定义在runtime.c）
            f"{self._var_name}->argNames->$$vtable = "
            f"(viola$lang$ptr)&viola$lang$string$$array$$tag;",
            f"{self._var_name}->argNames->size = {len(arg_names)};",
            f"{self._var_name}->argNames->data = (viola$lang$string **)viola$mallocArray("
            f"{len(arg_names) if len(arg_names) > 0 else 1}, sizeof(viola$lang$string *));",
        ]
        for i, n in enumerate(arg_names):
            # 表里写**源码名**（demangle_c_keyword的还原）：关键字实参的运行期
            # 匹配与"unexpected keyword argument 'x'"的报文都用这张表/调用点给的
            # 同一个字符串，两边一起按源码名写才既匹配得上、又不在报文里露出
            # `pow$c`这样的内部改名（见.ai_changes/0.1/243五·6，探针agExpl243B/err08）
            arg_names_setting.append(
                f"{self._var_name}->argNames->data[{i}] = "
                f"viola$lang$string$fromCharString(\"{symbol_module.demangle_c_keyword(n)}\");")
        # 形参类型表：与argNames平行、等长（见.ai_changes/0.1/197一.3）
        arg_names_setting.extend(function_arg_types_setting_text(
            self._var_name, self._sq_def._decl.arg_types, self._symbol_table))
        result: list[str] = [
            self._sq_def.closure_struct_setting_code,
            f"{self._var_name} = ({FUNCTION_T} *)viola$malloc(sizeof({FUNCTION_T}));",
            f"{self._var_name}->$refCount = 1;",
            f"{self._var_name}->$parent = NULL;",
            # 所有对象类型的$$vtable都在同一位移（见.ai_changes/0.1/216二.9）：闭包指向
            # 本闭包类型的FunctionTypeInfo，使"(as 某函数类型)闭包值"能在运行期判出
            f"{self._var_name}->$$vtable = (viola$lang$ptr)"
            f"{runtime_type_tag_expression(self._sq_def.type, self._symbol_table)};",
            f"{self._var_name}->asyncPtr = ({FUNCTION_ASYNC_PTR_T} *){self._sq_def.name}$async;",
            f"{self._var_name}->syncPtr = ({FUNCTION_SYNC_PTR_T} *){self._sq_def.name};",
            f"{self._var_name}->$capture = {self._var_name}$$capture;",
            # 捕获环境的释放入口（引用计数归零时由Function的析构调用）
            f"{self._var_name}->$captureDel = "
            f"(void (*)(void *, void *)){self._sq_def.capture_del_name};",
            # 闭包值本身不携带wrapper/unsafe类对象（捕获的是普通变量/接收者，
            # 通过它调用的方法由被调方的判据各自覆盖——见
            # CallOp._managed_function_check_indices）；恒假使"普通闭包经形参
            # 传入的调用"保持真异步（见.ai_changes/0.1/245二.9的补充）
            f"{self._var_name}->$managed = 0;",
            *arg_names_setting
        ]
        return "\n".join(result)

    @property
    def global_init_text(self) -> Optional[str]:
        """获取闭包的全局初始化代码。"""
        return self._sq_def.global_init_text

    @property
    def head_text(self) -> Optional[str]:
        """获取闭包的头代码（声明Function结构体变量）。"""
        return f"{FUNCTION_T} *{self._var_name};"

    @property
    def inline_mapping(self) -> dict[str, str]:
        """获取内联变量映射。"""
        return self._inline_mapping

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Expression":
        """泛型实例化闭包内部的函数定义。

        闭包自身是泛型函数时按泛型实例化；否则（泛型函数体内的闭包，其参数/返回
        值中可能出现外层函数的泛型参数）按外层实参实例化，见
        SqDef.instantiation_with_outer_args。
        """
        new_expr: Closure = copy(self)
        if self._sq_def._decl.type.is_generic:
            new_expr._sq_def = self._sq_def.instantiation_full_by_dict(type_args)
        else:
            new_expr._sq_def = self._sq_def.instantiation_with_outer_args(type_args)
        # 捕获结构体的定义与转换文本以捕获变量的类型生成，须按实例化后的类型重建
        # （见BlockStmt.rebuild_for_instantiation）
        new_expr._sq_def._body.rebuild_for_instantiation(type_args)
        # 闭包的C名（捕获结构体`<名>$Capture`、捕获变量`<名>$$capture`、析构函数
        # `<名>$capture$del$<类型>`）按实例重新取号（见.ai_changes/0.1/223）。
        # 原先只对析构函数名加了捕获变量的类型后缀，结构体名与捕获变量名沿用了
        # **模板**的号：同一泛型函数按两个不同类型实参实例化时，两份捕获结构体
        # 同名而成员类型不同（实测`redefinition of '$$_3$Capture'`，C编译器报错）；
        # 两处定义成员类型相同时（不同实参但捕获变量类型相同）仍会撞名。
        # 取新号使整组名字按实例唯一，模板的名字只留在模板上（模板不生成C）。
        new_expr._var_name = new_expr._symbol_table.get_counter()
        # 只在**语句块**上按新名重建（SqDef.set_as_closure还会重建异步包装体，
        # 那会再次登记包装体的符号而报"Variable exc is already assigned"；
        # 包装体按形参接收`$$capture`，不引用捕获结构体的名字，无需重建）
        new_expr._sq_def._body.set_as_closure(
            new_expr._var_name, new_expr._sq_def._args, new_expr._sq_def._rets)
        return new_expr

    def optimize(self) -> "Expression":
        """优化闭包内部的函数定义。"""
        self._sq_def = self._sq_def.optimize()
        return self

    @property
    def outer_text(self) -> str:
        """获取闭包的外层代码（函数定义的源代码与外层代码）。"""
        outer: Optional[str] = self._sq_def.outer_text
        source: str = self._sq_def.source
        if outer is not None and outer.strip() != "":
            return outer + "\n\n" + source
        return source

    @property
    def transfers_ownership(self) -> bool:
        """闭包表达式的临时变量（Function结构体）不被语句块释放。

        创建它的槽位即成为唯一持有者：赋值处不再retain（否则只增不减而泄漏），
        语句块在槽位的最后一次使用处释放（见.ai_changes/0.1/195）。
        """
        return True

    @property
    def release_text(self) -> Optional[str]:
        """获取闭包的释放代码：所有权交给接收它的槽位（见transfers_ownership）。"""
        return None

    @property
    def return_type(self) -> TypeName:
        """获取闭包的返回类型。"""
        return self._sq_def.type

    def set_definition(self, sq_def: "SqDef") -> None:
        """设置闭包内部的函数定义。"""
        sq_def.set_as_closure(self._var_name)
        self._sq_def = sq_def

    def substitute(self, expr: dict[VariableName, "Expression"],
                   memo: Optional[dict[int, "Expression"]] = None) -> "Expression":
        """闭包不参与常量替换（见_substitute_enter与.ai_changes/0.1/209）。

        记忆表照常登记自身：闭包是替换的叶子，登记后同一源对象再次进入时直接
        命中，结果与本次相同。
        """
        memo, cached = _substitute_enter(memo, self)
        if cached is not None:
            return cached
        memo[id(self)] = self
        return self

    @property
    def tail_recursive_mark(self) -> Optional[str]:
        """闭包不产生尾递归标记。"""
        return None

    @property
    def text(self) -> str:
        """获取闭包的文本表示（变量名）。"""
        return self._var_name

    @property
    def used_variables(self) -> set[VariableName]:
        """获取闭包中使用的外部变量集合。"""
        return self._sq_def.used_variables

    def validate(self) -> None:
        """验证闭包是否已完成。"""
        if not self._sq_def.is_finished:
            raise CompilerException("Closure is not finished.", self._sq_def.src_info)


def _declared_type_args(func: FunctionName) -> int:
    """统计函数声明所声明的类型参数个数（非泛型函数为0）。

    泛型函数可以重载（如forEach::<T>与forEach::<T,U>以类型参数个数区分），
    调用点据实参个数选择匹配的声明（见GenericCall.finish与.ai_changes/0.1/204五）。
    非泛型函数的generic_args_str可能为空表或含空串的列表（见SqDef.__init__），
    故按非空项计数。
    """
    return len(list(filter(lambda x: x != "", func.type.generic_args_str or [])))


class GenericCall(CompilingItem):
    """泛型调用，根据泛型表达式和类型参数实例化出具体的表达式。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        """
        初始化泛型调用。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        """
        super().__init__(src_info)
        self._symbol_table = symbol_table
        self._generic_symbol: Optional[Expression] = None
        self._type_args: list[TypeName] = []
        self._instance: Optional[Expression] = None
        self._is_finished: bool = False

    def add_type_arg(self, t: TypeRef) -> None:
        """添加一个类型参数。"""
        self._type_args.append(t.return_type)

    def finish(self) -> None:
        """完成泛型调用，根据泛型表达式和类型参数生成具体的表达式。"""
        if self._generic_symbol is None:
            raise InternalCompilerException("The generic type is not specified", self._src_info)
        if len(self._type_args) == 0:
            raise CompilerException("Type arguments should not be empty", self._src_info)
        if isinstance(self._generic_symbol, VariableRef):
            func = self._generic_symbol.var
            if not isinstance(func, FunctionName):
                # 名按用户视角给出（见.ai_changes/0.1/221二.8）：`{func}`取的是NamedSymbol的
                # __str__（即raw_name），带重载序号、显式C名的原生函数还带`$`
                raise CompilerException(
                    f"{symbol_module.display_function_name(func, self._symbol_table)} is not a "
                    f"function.", self._src_info)
            # 先按源码名和显式类型实参数量收集泛型重载。若同一数量下仍有多个
            # 声明，值实参的类型（可能是数组、元组、函数类型或泛型实例）才是
            # 最终区分条件；把候选交给后续CallOp按普通重载规则选择，不能按
            # 符号表顺序静默实例化第一条。
            raw_name: str = strip_trailing_overload_suffix(func.raw_name)
            generic_candidates: list[FunctionName] = [
                candidate for candidate in self._symbol_table.find_functions_by_name(raw_name)
                if isinstance(candidate, FunctionName)
                and strip_trailing_overload_suffix(candidate.raw_name) == raw_name
                and _declared_type_args(candidate) == len(self._type_args)
            ]
            if len(generic_candidates) > 1:
                # GenericCall is finished before the call arguments are attached to
                # CallOp. Preserve the declarations and type arguments on a temporary
                # reference so CallOp can resolve this overload set once it has both.
                deferred: VariableRef = VariableRef(
                    self._src_info, self._symbol_table, generic_candidates[0])
                deferred.generic_overload_info = (
                    tuple(generic_candidates), tuple(self._type_args))
                self._instance = deferred
                self._is_finished = True
                return
            if len(generic_candidates) == 1:
                func = generic_candidates[0]
            base_func: FunctionName = func
            func = self._symbol_table.get_generic_func_instance(func, tuple(self._type_args))
            inst_ref = VariableRef(self._src_info, self._symbol_table, func)
            if any(isinstance(t, GenericArgument) for t in self._type_args):
                # 泛型函数体内的递归调用（如forEachEach::<T>）：类型参数仍是泛型参数，
                # 记录原泛型函数与类型参数，实例化时按具体类型重新解析
                inst_ref.generic_call_info = (base_func, tuple(self._type_args))
            self._instance = inst_ref
        elif isinstance(self._generic_symbol, AttrOp):
            # 泛型方法调用：接收者的类型（含所属类的类型实参）与`::<...>`给出的
            # 方法类型实参共同决定目标方法。此处不能走as_method()——它要求
            # AttrOp带有实参类型（_arg_types），而泛型调用的AttrOp在`::<...>`
            # 之前就已完成，参数类型要等CallOp绑定后才可用
            # （见.ai_changes/0.1/210二.12）
            caller_type: Optional[TypeName] = self._generic_symbol.caller.return_type
            if not isinstance(caller_type, ClassName):
                raise CompilerException("Variable to get attribute is not a class type", self._src_info)
            method: MethodName
            deferred_info: Optional[tuple[str, tuple[TypeName, ...]]]
            method, deferred_info = self._symbol_table.get_generic_method_instance(
                caller_type, self._generic_symbol.attr, tuple(self._type_args))
            self._instance: AttrOp = AttrOp(self._src_info, self._symbol_table)
            self._instance.set_caller(self._generic_symbol.caller)
            self._instance.set_attr(method.self_name)
            if deferred_info is not None:
                # 类型实参尚含泛型参数（泛型函数/泛型类的方法体内调用泛型方法）：
                # 记录裸方法名与类型实参，实例化时按具体类型重新解析
                # （见AttrOp.generic_method_info）
                self._instance._generic_method_info = deferred_info
        elif isinstance(self._generic_symbol, TypeRef):
            cls = self._generic_symbol.return_type
            # noinspection PyTypeChecker
            if isinstance(cls, ClassName):
                cls = self._symbol_table.get_generic_cls_instance(cls, tuple(self._type_args))
                self._instance = ClassRef(self._src_info, self._symbol_table, cls)
            else:
                raise CompilerException(
                    f"{symbol_module.display_type_name(cls, self._symbol_table)} is not a class.",
                    self._src_info)
        else:
            raise CompilerException(f"{self._generic_symbol} is not a function or method or class.", self._src_info)
        self._is_finished = True

    @property
    def instance(self) -> Expression:
        """获取泛型调用实例化后的表达式。"""
        if not self._is_finished:
            raise InternalCompilerException("GenericCall is not finished.", self._src_info)
        # noinspection PyTypeChecker
        return self._instance

    def optimize(self) -> CompilingItem:
        """空优化，泛型调用本身不包含可变内容。"""
        return self

    def set_generic_expr(self, expr: Expression) -> None:
        """设置泛型表达式（函数、方法或类）。"""
        self._generic_symbol = expr


def _enum_constant_text_of(expr: Expression, seen: set[tuple[int, str]]) -> Optional[str]:
    """尝试把枚举成员的初值表达式写成C静态初始化文本（见.ai_changes/0.1/254五·255.6）。

    只接受两类：整数字面量本身；读取另一个**可静态初始化**的枚举成员
    （`enum A { X = Mood.SAD }`且SAD是字面量）。其余表达式（函数调用、一般
    算术等）返回None，仍按原路径在__global__里赋值。不在这里做算术求值：
    C的静态初始化器允许常量表达式，但表达式文本可能引用全局变量（不是
    常量表达式），保守地只处理上面两类。
    """
    # 括号透明：`A = (3)`与`A = 3`同义（见.ai_changes/0.1/264五·D36）
    while isinstance(expr, BracketsOp):
        expr = expr.inner_expression
    if isinstance(expr, IntegerLiteral):
        return expr.text
    if isinstance(expr, AttrOp):
        reference = expr.enum_item_reference
        if reference is not None:
            enum_type, item = reference
            return _resolve_enum_constant(enum_type, item, seen)
    if isinstance(expr, ConditionalOp):
        # 常量条件的三元表达式经optimize折到所选分支（`_folded`）：折叠结果
        # 仍是可静态初始化的表达式时照常给出静态初值（否则前向读者读到零）
        folded: Optional[Expression] = getattr(expr, "_folded", None)
        if folded is not None:
            return _enum_constant_text_of(folded, seen)
        return None
    if isinstance(expr, CastOp):
        # 整数基本类型之间的静态转换（`(as int32)Color.RED`、`(as int32)3`）：
        # C的静态初始化器允许对常量做算术转换，文本即`(<类型>)(<值>)`
        # （见.ai_changes/0.1/264五·D36）。浮点→整型走运行期检查助手，动态
        # 转换有运行期检查，均不在此列。
        target: Optional[symbol_module.TypeName] = expr.return_type
        if not getattr(expr, "_is_dynamic_cast", False) \
                and target in symbol_module.INT_TYPES:
            inner_text: Optional[str] = _enum_constant_text_of(expr._expr, seen)
            if inner_text is not None:
                return f"({expr._cast_type_name}){inner_text}"
    return None


def _resolve_enum_constant(enum_type: EnumName, item: str,
                           seen: set[tuple[int, str]]) -> Optional[str]:
    """解析枚举成员可用的C静态初始化文本；不可静态初始化时返回None。

    结果按成员缓存在EnumName上（含None），跨枚举引用按seen防环。
    """
    if enum_type.has_constant_text(item):
        return enum_type.constant_text(item)
    key: tuple[int, str] = (id(enum_type), item)
    if key in seen:
        return None
    expr: Optional[object] = enum_type.constant_expression(item)
    text: Optional[str] = None
    if isinstance(expr, Expression):
        text = _enum_constant_text_of(expr, seen | {key})
    enum_type.set_constant_text(item, text)
    return text


class EnumDef(Definition):
    """枚举定义，包含一组具名的常量值。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, namespace: list[NamespaceName], name: str) -> None:
        """
        初始化枚举定义。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param namespace: 命名空间路径。
        :param name: 枚举名。
        """
        super().__init__(src_info, symbol_table)
        self._namespace: list[NamespaceName] = namespace
        self._name: str = name
        self._decl = self._symbol_table[name, None]
        if not isinstance(self._decl, EnumName):
            raise CompilerException(f"{name} is not an enum.", src_info)
        self._based_type: TypeName = self._decl.based_type
        self._enum: list[tuple[GlobalVariableName, Expression]] = []
        module_name: str = "$".join(map(lambda x: x.name, self._namespace))
        # 模块名留作头文件导入判据的`$__module__`一项（见header与.ai_changes/0.1/
        # 247五·D3附带的"跨模块枚举项经import模块访问"缺陷）
        self._module_name: str = module_name
        self._import_name: str = module_name + "$" + name
        self._import_all: str = module_name + "$__all__"
        self._is_finished: bool = False

    def add_enum(self, name: str, expr: Expression) -> None:
        """添加枚举值，包含名称和初始值表达式。

        成员按“枚举类型的属性”登记（C名称为<模块>$<枚举>$<成员>），
        使用处（如Color.RED）由AttrOp按静态属性的方式解析（见.ai_changes/0.1/160）。
        """
        if any(existing.self_name == name for existing, _ in self._enum):
            # 同一枚举里重复的项名（`enum E { A, A }`）：EnumName.add_property 对
            # "同名同C名"的重复登记是幂等的（符号表读取与ADD_ENUM两条路径本就会
            # 各登记一次，见.ai_changes/0.1/236五·D2），故真正的源码重复要在这里
            # 按"重复声明即错误"拒绝（见.ai_changes/0.1/247五·D12）。
            raise CompilerException(
                f"Enum item {name} already exists.", self._src_info)
        if not expr.return_type.convertible_to(self._based_type, self._symbol_table.symbols):
            raise CompilerException(
                f"{symbol_module.display_type_name(expr.return_type, self._symbol_table)} is not "
                f"convertible to "
                f"{symbol_module.display_type_name(self._based_type, self._symbol_table)}.",
                self._src_info)
        var: GlobalVariableName = GlobalVariableName(self._src_info, self._decl.as_namespace(), name, self._decl)
        self._decl.add_property(var)
        self._enum.append((var, expr))
        # 初值表达式留给静态初始化解析（见_resolve_enum_constant与
        # EnumDef.outer_text/global_init_text）：字面量成员不再在__global__里
        # 赋值，避免模块级初值/默认形参/静态属性/其它枚举成员在声明位置之前
        # 读到零值（.ai_changes/0.1/254五·255.6）
        self._decl.set_constant_expression(name, expr)

    def finish(self) -> None:
        """完成枚举定义。

        与ConstDef.finish同理（见.ai_changes/0.1/264五·D29）：`global_init_text`由
        Definition.add_def在定义完成之后立刻读取（早于Project.optimize），而
        折叠会改变表达式的文本形态——`enum E { B = ([] == [] ? 3 : 4); }`、
        `enum E { C = (as int32)[].length() + 5; }`里的空数组字面量若不先折叠，
        枚举初值的静态初始化文本会引用未定义的空数组C类型。这里先优化一次
        （Project.optimize随后仍会再优化一次，幂等）。
        """
        if self._is_finished:
            raise CompilerException("Enum is already finished.", self._src_info)
        self._is_finished = True
        self.optimize()

    @property
    def global_init_text(self) -> str:
        """获取枚举的全局初始化代码文本。

        成员的存储定义在文件作用域（见outer_text），此处只做赋值。
        能写成C静态初始化器的成员（字面量与字面量成员的引用）已在outer_text
        给出初值，这里不再赋值——静态初始化在任何__global__代码之前完成，
        模块级初值/静态属性/默认形参/其它枚举成员都按源码语义读到值
        （见.ai_changes/0.1/254五·255.6）；其余成员仍按源码顺序在此赋值。

        读取前先折叠一次（见.ai_changes/0.1/264五·D29）：`Definition.add_def`在
        定义完成时立刻读取本属性（早于Project.optimize），枚举没有FINISH命令、
        finish里的优化不会执行；`enum E { B = ([] == [] ? 3 : 4); }`的空数组
        字面量若不先折叠，初值文本会引用未定义的空数组C类型。
        """
        self.optimize()
        head_text: list[str] = []
        front_text: list[str] = []
        result: list[str] = []
        expr_global_text: list[str] = []
        for var, expr in self._enum:
            if _resolve_enum_constant(self._decl, var.self_name, set()) is not None:
                continue
            # 取值表达式按**值**渲染：内含的调用要拿到返回值目标（见
            # CallOp._ensure_lazy_ret，由head_text触发）。原先只读front_text/
            # text，函数调用被当成语句输出、返回值得不到接收，`A = f()`生成的C
            # 是`f(...); A = NULL;`（成员恒为零值；见.ai_changes/0.1/257五·D3）。
            # head_text（惰性返回临时量的声明）须先于front_text输出
            if expr.head_text is not None:
                head_text.append(expr.head_text)
            if expr.front_text is not None:
                front_text.append(expr.front_text)
            if expr.global_init_text is not None:
                expr_global_text.append(expr.global_init_text)
            result.append(f"{var.name} = {expr.text};")
        return "\n".join(head_text + front_text + expr_global_text + result)

    @property
    def header(self) -> str:
        """获取枚举在头文件中的声明文本。"""
        self._decl: EnumName
        # `import 模块;`后写`模块.枚举名.成员`同样要看到成员声明：与类/模块级常量
        # 的头文件判据一致，补上`$__module__`一项（见.ai_changes/0.1/247五·D3附带缺陷：
        # 改前`import lib; lib.Color.GREEN`生成的C引用未声明的lib$Color$GREEN）。
        result: list[str] = [
            f"#if _VIOLA_IMPORT_{self._import_name} || _VIOLA_IMPORT_{self._import_all} "
            f"|| _VIOLA_IMPORT_{self._module_name}$__module__",
            f"#ifndef _VIOLA_H_{self._import_name}",
            f"#define _VIOLA_H_{self._import_name}",
            self.header_no_wrap,
            "#endif",
            "#endif"
        ]
        return "\n".join(result)

    @property
    def header_no_wrap(self) -> str:
        """获取枚举未经包装的头文件声明。"""
        result: list[str] = list(map(lambda x: f"extern {x[0].type_name_pair_calling};", self._enum))
        return "\n".join(result)

    @property
    def is_finished(self) -> bool:
        """获取枚举定义是否已完成。"""
        return self._is_finished

    def optimize(self) -> "Definition":
        """优化枚举中的所有值表达式。"""
        for i, (name, value) in enumerate(self._enum):
            optimized: Expression = value.optimize()
            self._enum[i] = (name, optimized)
            # 常量折叠可能把`1 + 1`变成整数字面量：更新表达式并清空静态初始化
            # 文本缓存，使outer_text按优化后的形状判断（见.ai_changes/0.1/254
            # 五·255.6）
            self._decl.set_constant_expression(name.self_name, optimized)
        self._decl.clear_constant_texts()
        return self

    @property
    def outer_text(self) -> Optional[str]:
        """获取枚举的外层代码文本（含各成员的文件作用域存储定义）。

        与模块级变量同理：成员的存储必须在文件作用域给出，否则头文件的extern
        声明找不到定义（见.ai_changes/0.1/167、160）。可静态初始化的成员把初值
        直接写在存储定义上（见.ai_changes/0.1/254五·255.6）：C的静态初始化在任何
        __global__代码之前完成，声明在后的枚举项因而不会在模块级初值/静态属性/
        默认形参/其它枚举成员里被读成零值。
        """
        storage_lines: list[str] = []
        for var, _ in self._enum:
            constant_text: Optional[str] = _resolve_enum_constant(
                self._decl, var.self_name, set())
            if constant_text is not None:
                storage_lines.append(
                    f"{var.type_name_pair_calling} = {constant_text};")
            else:
                storage_lines.append(var.definition_text)
        storage_text: str = "\n".join(storage_lines)
        expr_outer_text: str = "\n".join(
            filter(lambda x: x is not None, map(lambda x: x[1].outer_text, self._enum)))
        result: str = "\n".join(filter(lambda x: x.strip() != "", [storage_text, expr_outer_text]))
        return result if result != "" else None

    @property
    def source(self) -> str:
        """获取枚举的源代码文本。"""
        return f"// ENUM: {self._name}"
