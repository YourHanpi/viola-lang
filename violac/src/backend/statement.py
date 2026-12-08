# -*- coding: utf-8 -*-
from . import symbol as symbol_module
from .compiling_item import CompilingItem
from .expression import Expression, VariableRef, AttrOp, CallOp, DeferredOverloadRef, UnpackExpr, CONVERTIBLE_TO_FUNC, TypeRef, ClassRef, \
    StringLiteral, TupleRef, CExpr, ArrayRef, TupleConvertExpr, convert_array_argument, needs_array_conversion, \
    needs_tuple_conversion, BraceRef, \
    too_few_unpack_targets_error, explicit_unpack_required_error, auto_tuple_literal_error, \
    auto_empty_array_literal_error, has_untyped_empty_array_literal, \
    implicit_cast_prefix, implicit_cast_text, \
    float_int_convert_text, const_float_value, float_int_constant_error, Operator, \
    render_sync_arg_texts, \
    BoolLiteral, IntegerLiteral, FloatLiteral, \
    DivOp, ModOp, \
    _fold_int_info, _fold_int_value, _fold_int_literal, _fold_promote, \
    _fold_float_rank, _fold_round_float, _fold_float_literal_text, \
    TailRecursiveCall, _substitute_enter, BracketsOp, is_multi_return_call, \
    is_void_call_expression, \
    record_method_value_vars, clear_method_value_vars, call_touches_wrapper_object
from .symbol import (
    VariableName,
    NamedSymbol,
    TypeName,
    VariableState,
    NamespaceName,
    VariableStateTable,
    LocalVariableName,
    GlobalVariableName,
    PropertyVariableName,
    TupleTypeName,
    FunctionTypeName,
    FunctionName,
    MethodName,
    EXCEPTION_T,
    ClassName,
    GenericArgument,
    SymbolTable,
    ExceptionTypeName,
    AutoTypeName,
    ArrayTypeName,
    EmptyArrayTypeName,
    retain_text,
    release_text,
    destructor_name,
    mangle_c_keyword, mangle_bare_c_name,
    is_function_struct_type,
    LISTENER_T,
    FUNCTION_DEL_FUNC,
    type_is_fully_concrete,
    type_is_borrowed,
    runtime_type_tag_expression,
    REFCOUNT_DEC_FUNC,
    BOOL,
    label_text,
    source_file_literal,
    async_wait_exc_text,
    RAISE_WITH_CONTEXT_EXC_FUNC
)
from utils import CompilerException, unreachable_warning, SourceInfo, InternalCompilerException, SUPER_ASSIGN_MARKER, \
    COMPILER_PARAMS

from abc import ABC, abstractmethod
from copy import copy
from enum import Enum
from typing import Callable, Iterator, Optional
import math
import threading

from utils.text_utils import renumber_marks as _renumber_marks
from utils.text_utils import sanitize_c_identifier

LISTENER_WAIT_FUNC = "viola$threads$waitListener"
# 函数级清理标签（CleanupBlock与各生成器共用的固定名称）：return语句跳到此处，
# 使函数级统一释放对带return的函数同样生效（见.ai_changes/0.1/196）
FUNCTION_CLEANUP_LABEL: str = "$$cleanup"
# 把"与正在传播的异常同时出现"的异常挂到其被抑制异常链上（实现于
# viola_libs/viola/lang/exception.c，见.ai_changes/0.1/196）。定义在symbol.py
# （依赖方向的最底层）：调用点的保护式同步（见sync_exc_text）也要用它
SUPPRESS_EXC_FUNC: str = symbol_module.SUPPRESS_EXC_FUNC
# 构造函数体中代表待构造对象的局部变量名（见ConstructorDef），
# 父类构造调用（super = 父类名(...)）需要在该对象上初始化父类成员
THIS_OBJ_NAME: str = "_thisObj"
# 构造函数中成员赋值目标（`this.X = ...`）的C名前缀：接收者是THIS_OBJ_NAME。
# 该C名只在构造函数中可用，其它函数（方法体、析构函数）的接收者是MEMBER_THIS_NAME，
# 故AssignStmt按所属函数的种类选择接收者（见set_member_receiver）；非unsafe成员
# 的赋值只允许出现在构造函数中（见AssignStmt.check_member_assignment）
MEMBER_TARGET_PREFIX: str = THIS_OBJ_NAME + "->"
# 方法体与析构函数中接收者的C名（见.ai_changes/0.1/202二.1：unsafe成员允许在方法中
# 重新赋值，其赋值目标需要写为`_this->成员`）
MEMBER_THIS_NAME: str = "_this"
# __new__到父类构造初始化函数（$__new__super）的名称映射
SUPER_NEW_SUFFIX: str = "$__new__super"
MARK_T: str = "viola$threads$Mark"
STACK_A_T: str = "viola$threads$StackA"
STACK_B_T: str = "viola$threads$StackB"
STACK_A_PUSH_FUNC: str = "viola$threads$pushStackA"
STACK_A_POP_FUNC: str = "viola$threads$popStackA"
# A栈（回溯标记栈）的当前深度：尾递归循环的循环回跳清理据此把被跳过的弹栈补齐
# （见.ai_changes/0.1/203）
STACK_A_SIZE_FUNC: str = "viola$threads$stackASize"
# 尾递归循环入口处记下的A栈深度变量名（函数内的局部变量，见SqDef._source）
TAIL_DEPTH_VAR: str = "$$_tailStackDepth"
# 函数入口处记下的A栈深度变量名（函数内的局部变量，见SqDef._source）：函数退出
# （含异常退出）时据此把本次调用遗留的标记如数弹出（见.ai_changes/0.1/207五.2）
FRAME_DEPTH_VAR: str = "$$_frameStackDepth"
STACK_B_PUSH_FUNC: str = "viola$threads$pushStackB"
STACK_B_POP_FUNC: str = "viola$threads$popStackB"
THREAD_INFO_T: str = "viola$threads$ThreadInfo"

# 渲染期的"正在处理的异常"栈（见.ai_changes/0.1/229一.34）：CatchStmt._inner_text在渲染
# 子句体之前把catch变量的C名压栈，ThrowStmt渲染时读栈顶——catch体内抛出的新异常据此
# 把被处理的那条挂成上下文链（raiseWithContext），与CPython"处理中抛出新异常时旧异常
# 进__context__"同一形状。嵌套catch自然取到最内层（渲染是嵌套的同步调用）。
# 用threading.local而不是模块级列表：不同模块的编译是不同任务、可能并发渲染，
# 共享一个列表会让压栈与弹栈互相串扰（A压、B压、A弹会弹掉B的那一项）。
_HANDLED_EXCEPTION_LOCAL: threading.local = threading.local()


def handled_exception() -> Optional[tuple[str, TypeName]]:
    """获取当前渲染位置"正在处理的异常"的C名与静态类型；不在任何catch体内时为None。

    无值即"没有正在处理的异常"，throw照旧只装填主异常（见ThrowStmt._inner_text）。
    类型要一并给出：catch变量可能是异常**子类**（`catch (LookupError e)`），
    而`raiseWithContext`的context形参按基类`Exception *`声明，传子类指针在
    gcc 14+下是**错误**（-Wincompatible-pointer-types，clang只告警），
    调用点要按它补显式C转换（见.ai_changes/0.1/229三.1）。
    """
    stack = getattr(_HANDLED_EXCEPTION_LOCAL, "stack", None)
    return stack[-1] if stack else None


def push_handled_exception(name: str, exception_type: TypeName) -> None:
    """把catch变量的C名与静态类型压入渲染期上下文栈（匹配的弹栈见pop_handled_exception）。"""
    stack = getattr(_HANDLED_EXCEPTION_LOCAL, "stack", None)
    if stack is None:
        stack = []
        _HANDLED_EXCEPTION_LOCAL.stack = stack
    stack.append((name, exception_type))


def pop_handled_exception() -> None:
    """弹出渲染期上下文栈的栈顶（与push_handled_exception配对）。"""
    _HANDLED_EXCEPTION_LOCAL.stack.pop()


def store_retain_text(target_text: str, target_var: VariableName, value: Expression) -> str:
    """生成把值存入槽位（变量、成员、返回值槽位）后对目标对象的一次retain。

    目标槽位自此持有一个对象，故计一次数；该槽位释放时递减并归零才析构
    （见.ai_changes/0.1/190）。非对象类型不计数；值表达式把新对象的所有权直接
    交给槽位时（其临时变量不会被释放）也不计数，否则只增不减而泄漏；
    unsafe变量由用户手动管理内存，同样不计数（见.ai_changes/0.1/191第4条）。
    cpart类（C结构体，如viola.lang.function的SyncPtr/AsyncPtr）由C侧定义、不带
    编译器约定的引用计数，其变量按借用处理（见type_is_borrowed与.ai_changes/0.1/
    203二.6），故与非对象类型同样不计数。返回含结尾换行的文本。
    """
    if not target_var.is_object or value.transfers_ownership or target_var.is_unsafe_managed:
        return ""
    return retain_text(target_text) + "\n"


def infer_array_literal_element_type(value: Optional[Expression], target: TypeName) -> None:
    """已知目标类型时，按目标数组类型的元素类型构造数组字面量（见.ai_changes/0.1/155）。

    数组字面量的元素类型默认由元素表达式推断（如[1, 2, 3]为int32），元素类型
    与目标数组不同时不做转换，只是把同一块内存按目标元素类型重解释
    （int32[]的数据按int64[]读取会越界读取堆内存）。此处按目标元素类型改写
    字面量，元素的写入交由C语言按目标类型隐式转换。

    更新表达式（`[1, 2, 3] => { [0] = 9 }`）的结果数组与源数组的元素类型相同，
    但更新项的下标赋值在解析时已按源数组的类型解析为__setitem__调用（其返回
    临时变量的类型也已确定），事后改写字面量的元素类型会使该调用与接收者类型
    不一致（生成的C代码报指针类型警告，结果也不可靠），故不向内层推断；该形式
    的元素类型不一致问题见.ai_changes/0.1/158。
    """
    # 括号透明：`([])`、`(([[1], []]))`与字面量本身同义（.ai_changes/0.1/264五·D34）
    while isinstance(value, BracketsOp):
        value = value.inner_expression
    if isinstance(value, ArrayRef) and isinstance(target, ArrayTypeName):
        value.set_inferred_element_type(target.element_type)


# 字典/集合字面量有默认哈希的键类型（viola.util.hashmap，278轮泛型特化）：
# 这些键类型的hashOf重载已由hashmap模块提供，autoDict/autoSet工厂的哈希闭包
# 按K的具体类型在实例化期绑定到对应重载，字面量不需要按键类型挑选工厂（275轮
# 的_BRACE_KEY_FACTORIES映射随之退役）。不在集内的键类型没有默认哈希：类类型
# 等键需要Hashable约束与泛型虚分派（0.2计划项、.ai_changes/0.1/79二.7的承接项），
# 字面量对其报错并提示显式传入哈希器构造（autoDict/autoSet是自由函数、不被
# 调用就不会实例化，显式构造的实例因此不受影响）。窄整数与浮点键暂不在默认集。
_BRACE_DEFAULT_HASH_KEYS: frozenset = frozenset({
    "viola$lang$string",
    "viola$lang$int32",
    "viola$lang$int64",
    "viola$lang$uint32",
    "viola$lang$uint64",
    "viola$lang$bool",
})

# viola.util.hashmap自动哈希工厂在符号表里的键前缀（源码层点路径名，见.vlasymtab）。
_BRACE_HASHMAP_FACTORY_PREFIX: str = "viola.util.hashmap."


def infer_brace_literal_type(value: Optional[Expression], target: TypeName) -> Optional[Expression]:
    """已知期望类型时把字典/集合字面量替换为自动构造+链式put/add（0.2字面量）。

    与infer_array_literal_element_type（原地改写字面量的元素类型）不同，
    字典/集合字面量是**整体替换**：返回替换后的调用链表达式；value不是花括号
    字面量、或target不是viola.util.hashmap的dict/set实例化类时返回None，调用方
    保持原值（不是dict/set目标的字面量随后由BraceRef.return_type报定向错误）。
    括号透明（`({})`与`{}`同义，与数组下推同一口径）。
    """
    while isinstance(value, BracketsOp):
        value = value.inner_expression
    if not isinstance(value, BraceRef):
        return None
    return expand_brace_literal(value, target)


def expand_brace_literal(ref: BraceRef, target: TypeName) -> Expression:
    """把花括号字面量展开为viola.util.hashmap自动哈希工厂+链式put/add（0.2）。

    展开规则（versions_dev_plan_zh.md 0.2"运行库"；278轮起走泛型特化）：工厂
    调用是autoDict::<K, V>()/autoSet::<E>()（见hashmap.vla），哈希按K的类型在
    实例化期派发到hashOf的重载——字面量因此不再需要按键类型挑选工厂（275轮
    的_BRACE_KEY_FACTORIES映射随之退役）。按键类型白名单（_BRACE_DEFAULT_HASH_
    KEYS）预检：白名单外的键没有默认哈希，autoDict/autoSet的哈希闭包在实例化
    期才会报错、报错位置落在库内，预检在字面量处提前给出可操作的提示。空
    字面量`{}`同样过白名单（空表虽不计算哈希，但autoDict/autoSet的哈希闭包
    随工厂调用一起实例化，键类型必须可派发）；模板体内的字面量（期望类型的
    实参仍含泛型参数）暂不支持：伪实例没有对应的工厂实例，定向报出。
    put/add每步返回新对象（函数式容器），链尾即字面量的值。
    """
    is_dict_target: bool
    if not isinstance(target, ClassName) or target._generic_origin is None:
        raise CompilerException(
            "A brace literal requires a viola.util.hashmap dict/set type to build against, "
            f"but {symbol_module.display_type_name(target, ref._symbol_table)} is not one.",
            ref._src_info)
    origin_name: str = target._generic_origin.name
    actual_args: tuple[TypeName, ...] = tuple(target._generic_actual_args)
    if origin_name == "viola$util$hashmap$dict" and len(actual_args) == 2:
        is_dict_target = True
    elif origin_name == "viola$util$hashmap$set" and len(actual_args) == 1:
        is_dict_target = False
    else:
        raise CompilerException(
            "A brace literal requires a viola.util.hashmap dict/set type to build against, "
            f"but {symbol_module.display_type_name(target, ref._symbol_table)} is not one.",
            ref._src_info)
    if ref.is_dict_form is True and not is_dict_target:
        raise CompilerException(
            "A dict-form brace literal `{key: value}` requires a dict expected type.",
            ref._src_info)
    if ref.is_dict_form is False and is_dict_target:
        raise CompilerException(
            "A set-form brace literal requires a set expected type: dict items are "
            "written as `{key: value}` pairs.", ref._src_info)
    if not symbol_module.type_args_are_fully_concrete(actual_args):
        raise CompilerException(
            "A brace literal is not supported inside a generic body: the expected type "
            f"{symbol_module.display_type_name(target, ref._symbol_table)} still has generic "
            "type arguments. Build the container from the instantiated types instead "
            "(pass it in as a parameter, or construct it after instantiation).",
            ref._src_info)
    key_type: TypeName = actual_args[0]
    if key_type.name not in _BRACE_DEFAULT_HASH_KEYS:
        # 空字面量同样过白名单：autoDict/autoSet的哈希闭包随工厂调用一起
        # 实例化，键类型必须能派发到hashOf的重载（见expand_brace_literal的说明）
        raise CompilerException(
            "A dict/set literal has no default hash for key type "
            f"{symbol_module.display_type_name(key_type, ref._symbol_table)}: construct the "
            "container explicitly with dict::<K, V>(hasher)/set::<E>(hasher) and pass a "
            "custom hasher.", ref._src_info)
    factory_name: str = "autoDict" if is_dict_target else "autoSet"
    factory_symbol: Optional[NamedSymbol] = ref._symbol_table.symbols.get(
        (_BRACE_HASHMAP_FACTORY_PREFIX + factory_name, None))
    if not isinstance(factory_symbol, FunctionName):
        raise CompilerException(
            f"hashmap factory {factory_name} is not available: import viola.util.hashmap "
            "before using a dict/set literal.", ref._src_info)
    factory_func: FunctionName = factory_symbol
    # 工厂是泛型工厂::<K, V>（dict）或::<E>（set）：按期望类型的实参实例化后调用
    factory_func = ref._symbol_table.get_generic_func_instance(
        factory_func, actual_args)
    src_info: SourceInfo = ref._src_info
    table: SymbolTable = ref._symbol_table
    factory_call: CallOp = CallOp(src_info, table)
    factory_call.set_func(VariableRef(src_info, table, factory_func))
    current: Expression = factory_call
    if is_dict_target:
        for key_expr, value_expr in ref.pairs:
            attr: AttrOp = AttrOp(src_info, table)
            attr.set_caller(current)
            attr.set_attr("put")
            call: CallOp = CallOp(src_info, table)
            # 实参先入表、被调方后设置：set_func按已有实参解析方法重载
            # （与前端命令流的顺序一致；先设函数则按"无实参的形参表"找
            # 方法，见CallOp.set_func与.ai_changes/0.1/217二.5的__new__先例）
            call.add_arg(key_expr, None)
            call.add_arg(value_expr, None)
            call.set_func(attr)
            current = call
    else:
        for item_expr in ref.items:
            attr = AttrOp(src_info, table)
            attr.set_caller(current)
            attr.set_attr("add")
            call = CallOp(src_info, table)
            call.add_arg(item_expr, None)
            call.set_func(attr)
            current = call
    return current


def convert_array_value(value: Optional[Expression], target: TypeName,
                        symbol_table: SymbolTable) -> Optional[Expression]:
    """数组字面量与数组转换的处理入口（见.ai_changes/0.1/155、158）。

    数组字面量：按目标元素类型改写（无需复制，见infer_array_literal_element_type）。
    其余数组表达式：元素类型不同时包装为逐元素转换（见convert_array_argument）。

    字面量**改写失败**时（元素是数组等复合类型，见ArrayRef._can_infer_element_type）
    同样落到逐元素转换：原先直接返回字面量，`int64[][] a = [[1, 2]];`这类嵌套字面量
    于是把同一块内存按目标元素宽度重解释（a[0][0]读到两个int32拼成的int64、第二个
    元素读到缓冲之外，见233轮缺陷修复）。基本类型/类类型/元组字面量的改写仍然生效，
    生成代码不变。
    """
    if value is None:
        return value
    if isinstance(value, BracketsOp) and isinstance(value.inner_expression, ArrayRef):
        # 括号包着的数组字面量：括号只表达结合方式，适配按内层进行
        # （括号内的字面量没有优先级问题，改写后可直接返回；.ai_changes/0.1/264
        # 五·D34）
        return convert_array_value(value.inner_expression, target, symbol_table)
    if isinstance(value, ArrayRef):
        if not isinstance(target, ArrayTypeName):
            # 目标不是数组（ptr/object 等）：仍交给convert_array_argument——
            # 非空数组按既有口径原样返回；元素类型未知的空字面量在这里报普通
            # 编译错误而不是生成未定义的空数组C类型（见.ai_changes/0.1/264五·D25；
            # 原先needs_array_conversion对非数组目标恒为假，此处直接短路返回）。
            return convert_array_argument(value, target, symbol_table)
        if not needs_array_conversion(value.return_type, target):
            return value
        return convert_array_argument(value, target, symbol_table)
    return convert_array_argument(value, target, symbol_table)


def _bracketed_const_value(value: Expression) -> Expression:
    """把作为常量替换登记的复合表达式包一层括号（见.ai_changes/0.1/232三）。

    登记进常量表的复合表达式（如0.0/0.0——结果是NaN、写不成字面量，故保持为
    表达式，见_fold_float_op）会被VariableRef.substitute**直接文本替换**到使用
    位置：C的优先级使`(as int64)0.0/0.0`只把转换作用在0.0上（整体语义错误，
    实测该表达式求值触发UB），`float64 h = 1.0 / nan;`同样得到inf而不是NaN。
    括号节点在生成的C里补出括号（BracketsOp.text），替换因此保序。
    只有运算符文本是"复合表达式"（字面量、变量、调用、下标、成员等都是
    primary/postfix形状，无需括号）；已经是括号的不重复包。
    """
    if isinstance(value, Operator) and not isinstance(value, BracketsOp):
        bracketed: BracketsOp = BracketsOp(value.src_info, value._symbol_table)
        bracketed.set_expr(value)
        return bracketed
    return value


def _const_var_value(symbol_table: SymbolTable, var: VariableName,
                     value: Expression) -> Expression:
    """把要登记进常量表的折叠值按目标变量的声明类型归一（见.ai_changes/0.1/205）。

    折叠出的是**表达式自身**的值（如uint8+uint8按C的整型提升得int 300），而赋给
    窄类型变量时C会按声明类型做转换（uint8变量实际持有44）。若直接把折叠值登记为
    "该变量持有的常量"，本块内后续对该变量的读取会被替换成300：与运行期取值、
    与"该值直接写成字面量"都不一致，程序静默给出错值。故登记前按声明类型归一：

    - 整型：按位宽回绕（无符号取模2^N，有符号取二补码，即_fold_int_value），
      与折叠路径、与C的赋值转换一致；字面量自身记的类型取**整型提升后**的类型
      ——变量在C的表达式里先做整型提升（uint8变量按int参与运算），若按声明类型
      记成无符号，`h - 70000`这类外层运算会由有符号算退化为无符号算；
    - bool：C的赋值转换是"非零即真"（不是回绕），故登记为true/false；
    - 浮点：按目标等级的精度舍入并保持浮点（整型表达式赋给float时不能登记成整型，
      否则后续`f / 2`会按整数除法折叠成1而运行期是1.5）；
    - 其它类型（auto、枚举、类对象、元组……）与非数值字面量不转换，原样登记。

    :param symbol_table: 符号表。
    :param var: 被赋值/声明的目标变量。
    :param value: 折叠出的常量表达式。
    :return: 按声明类型归一后的常量表达式。
    """
    # 括号只表达结合方式（在生成的C里由BracketsOp.text补出括号，见其说明）：
    # 登记常量前先剥掉，否则下面的"字面量"判定认不出括号里的字面量
    while isinstance(value, BracketsOp):
        value = value.inner_expression
    t: TypeName = var.type
    info: Optional[tuple[int, bool]] = _fold_int_info(t)
    if info is not None and t != BOOL and _fold_float_rank(value.return_type) is not None:
        # 浮点常量转整型（含值本身是**复合**浮点常量的情形）：先按运行期口径检查
        # ——NaN/无穷/越界是编译错误（"能判定的按编译错误报出"，见.ai_changes/0.1/
        # 232三）；值可判定且范围内时按C的向零截断折叠成整数字面量（与改前
        # 字面量路径的行为一致，只是不再要求值必须是字面量）；值不可判定
        # （long double等）时保持原表达式，交给运行期检查助手。
        # 改前对字面量直接`int(value.value)`回绕：`int32 x = 1e300;`被静默折叠成
        # 回绕后的值，NaN还会使int()抛OverflowError而崩在编译过程里。
        constant: Optional[float] = const_float_value(value)
        if constant is not None:
            error: Optional[str] = float_int_constant_error(constant, t)
            if error is not None:
                raise CompilerException(error, value.src_info)
            return _fold_int_literal(var.src_info, symbol_table,
                                     _fold_int_value(int(constant), info), _fold_promote(info))
        return _bracketed_const_value(value)
    if not isinstance(value, (IntegerLiteral, FloatLiteral, BoolLiteral)):
        # 元组解包为元组类型的目标登记的是"一组字面量"（见DeclStmt.optimize），
        # 字符串等其它字面量无需归一；复合表达式包一层括号后登记
        # （见_bracketed_const_value与.ai_changes/0.1/232三）
        return _bracketed_const_value(value)
    if info is not None:
        if t == BOOL:
            return BoolLiteral(var.src_info, symbol_table,
                               "true" if value.value != 0 else "false")
        return _fold_int_literal(var.src_info, symbol_table,
                                 _fold_int_value(int(value.value), info), _fold_promote(info))
    rank: Optional[int] = _fold_float_rank(t)
    if rank is None or rank > 2:
        # 非浮点类型；或long double（x86上为80位扩展精度，Python的double表示不了，
        # 与expression的折叠一致不再改写，见_fold_float_op）
        return value
    float_value: float = _fold_round_float(float(value.value), rank)
    if math.isinf(float_value) or math.isnan(float_value):
        # 超出binary32/binary64范围：写不成字面量，保持原值（同_fold_float_op）
        return value
    return FloatLiteral(var.src_info, symbol_table, _fold_float_literal_text(float_value, rank))


def _is_multi_return_value_assign(vars_: list[VariableName],
                                  value: Optional["Expression"]) -> bool:
    """判断本次赋值是否为"把多返回值调用的元组值写进单个元组类型的目标"。

    目标恰好一个、其声明类型是元组类型、值是**同步的**多返回值调用时为真
    （见is_multi_return_call）。这是.ai_changes/0.1/226二.1新增支持的形状：

        (int32, int32) t = two(1);
        t = two(1);
        fn f() -> ((int32, int32) t) { t = two(1); }

    此前这三种写法报"目标个数少于返回值个数"（手册要求目标个数与返回值个数相同，
    见.ai_changes/0.1/216）。按用户答复改为支持：目标是**一个元组变量**、而调用的值
    是一个元组（多返回值调用在值位置的值，见CallOp._ensure_tuple_value），两者
    类型相符即按**整体赋值**处理（与`(int32,int32) t = *f();`对单个元组返回值的
    目标一致）。

    与"多目标解包"（`int a, int b = two(1);`）的区别在于**调用点是否把目标当作
    返回槽位**：解包把各目标的地址交给被调方直接写入（被调方按N个返回指针写），
    本形状只有一个目标（一个元组指针），不能当返回槽位用——调用因此按值构造元组，
    再由调用点把元组赋值给目标（见DeclStmt/AssignStmt._inner_text）。异步调用
    不在此列（其返回元组按成员逐个写入，单目标的形状另需设计）。
    """
    return len(vars_) == 1 and isinstance(vars_[0].type, TupleTypeName) \
        and is_multi_return_call(value)


# 运行库中"非调用形式的上报点"的助手名前缀（整数除法/取模见expression.
# BinaryMathOp._integer_div_call_text与.ai_changes/0.1/226二.2；浮点->整型转换见
# float_int_convert_text与.ai_changes/0.1/232三）：表达式里出现它们时，渲染出的语句
# 要补一次异常同步（见Statement._exc_sync_text）——这些助手在表达式求值中把异常
# 写进listener，语句末尾的`if ($$exc) goto` 看不到它。前缀判据足够精确：这些名字
# 只在运行库助手里出现（C名与用户标识符都会带`viola$lang$`前缀，且用户不能定义
# 该命名空间下的符号）。浮点->整型助手的后缀是目标类型名（floatToIntint8等），
# 故按`viola$lang$floatToInt`前缀整体匹配。

# 助手名前缀与"按已渲染文本给出同步文本"的判据在symbol.py（语句级同步与
# 异步调用点的入队前同步共用，见non_call_report_sync_text与.ai_changes/0.1/235）：
# 语句级只在浮点->整型助手出现时用带开关的同步、整数除法/取模则必须无条件。
FLOAT_INT_HELPER_PREFIX: str = symbol_module.FLOAT_INT_HELPER_PREFIX
INT_DIV_HELPER_PREFIXES: tuple[str, ...] = symbol_module.INT_DIV_HELPER_PREFIXES

NON_CALL_RAISE_HELPER_NAMES: tuple[str, ...] = symbol_module.NON_CALL_RAISE_HELPER_NAMES


def _is_async_multi_return_call(value: Optional["Expression"]) -> bool:
    """判断表达式是否为一个**异步的**多返回值调用（见.ai_changes/0.1/226二.1）。

    异步多返回值调用的返回元组按成员逐个写入，单目标的形状（`async (A, B) t = f();`）
    要另设计——用户答复"同步可做，异步需另设计"，故这一类仍按原样交给解包分支报
    "目标个数少于返回值个数"（见_is_whole_tuple_assign的调用处）。
    """
    while isinstance(value, UnpackExpr):
        value = getattr(value, "_to_unpack", None)
    return isinstance(value, CallOp) and value.declared_return_count > 1 and value._is_async


def _closure_readonly_message(var: VariableName) -> str:
    """闭包写外层局部量的报错文本（"捕获量只读"，见.ai_changes/0.1/252二.7）。

    三处共用（AssignStmt的重复赋值、set_as_closure的只声明未赋值、
    set_assigned冲突的转换），文本必须一致；"未定义"的形状另有一条闭包
    专用文本（见AssignStmt.add_var_name），两者按用户答复区分。
    """
    return (f"Variable {var.raw_name} is captured by a closure and cannot be "
            f"assigned inside it: captured variables are read-only (it is "
            f"declared at {var.src_info.path} line {var.src_info.lineno} "
            f"col {var.src_info.start_col}).")


def _closure_owns_binding(item: Optional[CompilingItem], var: VariableName) -> bool:
    """变量是否是最近一层匿名闭包**自己**的绑定（形参/返回槽/体内局部量）。

    `_outer_variables`是块创建时的整表快照，包含闭包自己的形参与体内局部量：
    "写已赋值变量"的报错若只看它，会把闭包重写自己的形参误报成"捕获量只读"
    （探针agExpl252A/c03_closure_own_slots；见.ai_changes/0.1/252五·A3）。外层
    函数的局部量/返回槽不在本闭包的形参、返回槽与体内声明之中，仍按捕获量
    只读处理；嵌套闭包写外层闭包的捕获量同样如此。
    """
    current: Optional[CompilingItem] = item
    count: int = 0
    while current is not None and count < 1024:
        if getattr(current, "_is_closure", False) or getattr(current, "is_anonymous_closure", False):
            if var in getattr(current, "_args", []):
                return True
            if var in getattr(current, "_rets", []):
                return True
            return False
        # 沿父级链经过的块都在闭包体内部：直接声明的变量属于本闭包。
        # 用块自己的_own_declared_variables而不是SqDef._body的declared_variables：
        # 解析期间SqDef._body可能还不是正在构建的那个块（探针c32实测
        # declared_variables为空），而链上的块就是当前正在添加语句的块。
        if var in getattr(current, "_own_declared_variables", ()):
            return True
        current = current.parent_item
        count += 1
    return False


def _inside_anonymous_closure(item: Optional[CompilingItem]) -> bool:
    """判断语句是否位于某个闭包体内（沿父级链向上）。

    闭包体构建完成时由BlockStmt.set_as_closure置位`_is_closure`；解析期间
    （set_as_closure尚未调用）由compiler_vm在创建匿名函数定义时置位
    `is_anonymous_closure`。两处都看，供赋值目标的诊断选择措辞（见
    AssignStmt.add_var_name与.ai_changes/0.1/251二.7）。
    """
    count: int = 0
    while item is not None and count < 1024:
        if getattr(item, "_is_closure", False) or getattr(item, "is_anonymous_closure", False):
            return True
        item = item.parent_item
        count += 1
    return False


def _calls_unsafe_class_method(value: Optional["Expression"]) -> bool:
    """判断异步语句的表达式是否为"涉及wrapper/unsafe类对象的调用"。

    这类调用（`async c.bump(1);`、`async read(f);`、`text.lower()`等）会把非安全
    状态的读写带到工作线程上执行，与"async语句自己声明的unsafe变量"同一原因，
    该语句退化为同步执行（见.ai_changes/0.1/244二.1的答复(b)：手册"unsafe与wrapper"
    一节承诺的"涉及对unsafe变量的写操作的语句会被强制串行化"）。判据只看类型、
    不看方法体是否真的写：调用图分析是0.2的事（答复(c)），故`async read(f)`这类
    只读调用也会同步执行——答复(b)已把这一代价写明。判据见
    expression.call_touches_wrapper_object。
    """
    return call_touches_wrapper_object(value)


def _unsafe_member_write_target(stmt: "Statement") -> Optional["VariableName"]:
    """获取语句里"写入受unsafe管理的成员"的赋值目标（没有时None）。

    判据看该语句**新增的变量**里是否有"成员且受unsafe管理"的目标
    （`this.成员 = 值;`的成员符号带is_member与is_unsafe/is_unsafe_managed，
    见AssignStmt.add_var_name与symbol.VariableName.is_unsafe_managed）。
    复合语句（`if`的包装块等）按其内部语句的new_variables一并命中，
    条件性的unsafe成员写入同样在此列。

    这类语句在fn函数体里是**副作用**：不产生局部变量、成员读取又不产生依赖边，
    于是既不是依赖排序的根、也不会被任何依赖拉进来——原先整条被静默丢弃
    （见.ai_changes/0.1/244五·26，实测`fn next()`里的`this.seq = this.seq + 1;`
    被丢掉、`r = this.seq`恒读到初值0）。244轮曾把它按根保留，本轮的答复
    （245二.2"fn不应当允许对unsafe成员赋值"）改为**编译期定向报错**：
    fn体的语句可以被依赖排序重排或丢弃，unsafe成员的写入在这种执行模型下
    无法给出确定的执行次数与时点，要写入就写成`sq`方法（按顺序执行）。
    """
    for var in stmt.new_variables:
        if getattr(var, "is_member", False) and (
                getattr(var, "is_unsafe_managed", False)
                or getattr(var, "_is_unsafe_class_member", False)):
            return var
    return None


def _unsafe_member_write_report(stmt: "Statement") -> None:
    """对fn体里"写入unsafe成员"的语句报出定向错误（见_unsafe_member_write_target）。"""
    target: Optional["VariableName"] = _unsafe_member_write_target(stmt)
    if target is None:
        return
    # 目标名是C层写法（`_this->seq`，见AssignStmt.add_var_name），报错给出成员名。
    # C名可能带`$c`/`$f`后缀：优先取登记下来的源码名（见add_var_name的
    # _member_source_name），没有时按C名末段
    member_name: str = getattr(target, "_member_source_name", None) \
        or target.name.rsplit("->", 1)[-1]
    member_kind: str = "unsafe member" \
        if getattr(target, "is_unsafe_managed", False) else "member of an unsafe class"
    raise CompilerException(
        f"fn functions can not assign to the {member_kind} '{member_name}': "
        f"fn bodies may drop or reorder statements, so a write would not have a "
        f"defined execution point (write it in an 'sq' method instead).",
        stmt.src_info)


def _is_empty_op_stmt(stmt: "Statement") -> bool:
    """判断语句是否为"什么都不做"的空操作语句。

    两种来源：(a) 源码里单独一个`;`（见global_parser._parse_decl_assign_op_stmt
    里"记号缓冲区为空"的分支）；(b) 编译器补出的空操作语句（原先闭包声明语句
    不消费自己的`;`，语句分派于是在下一轮把它读成空语句）。两类语句的表达式都是
    尚未设置过内容的CExpr，生成的C文本为空——fn函数体的依赖排序丢弃它不产生
    任何代价，故不给"语句被丢弃"的告警（见.ai_changes/0.1/217二.7）。
    """
    if not isinstance(stmt, OpStmt):
        return False
    expr: Optional[Expression] = stmt.value_expression
    return isinstance(expr, CExpr) and expr.text == ""


def _tuple_assign_error(target_type: TypeName, member_type: TypeName, index: int,
                        value_type: TypeName, targets: list[VariableName],
                        symbol_table: SymbolTable,
                        src_info: SourceInfo) -> CompilerException:
    """构造"元组成员不能赋给目标"的编译异常（声明语句与赋值语句共用）。

    目标本身是**元组类型**且目标恰好一个时（`(int, int) t = (5,);`：值是成员个数
    不同的元组），按"值（整个元组）不能赋值给目标"报出——原先按第index个成员报
    `int32 (param 0) cannot be assigned to (int32, int32)`：用户看不到值的真实类型，
    "param 0"用在赋值上也读不通（见219后续诊断改进）。多目标解包（`int a, int b = ...`）
    仍按成员逐个报出，"param i"在那里是有意义的。
    :param target_type: 第index个目标的声明类型。
    :param member_type: 元组第index个成员的类型。
    :param index: 成员下标。
    :param value_type: 整个值的类型（元组类型）。
    :param targets: 全部目标变量。
    :param symbol_table: 符号表（取类型的源码写法）。
    :param src_info: 源代码信息。
    :return: 编译异常。
    """
    if len(targets) == 1 and isinstance(target_type, TupleTypeName):
        return CompilerException(
            f"{symbol_module.display_type_name(value_type, symbol_table)} cannot be assigned to "
            f"{symbol_module.display_type_name(target_type, symbol_table)}.", src_info)
    return CompilerException(
        f"{symbol_module.display_type_name(member_type, symbol_table)} (param {index}) "
        f"cannot be assigned to "
        f"{symbol_module.display_type_name(target_type, symbol_table)}.", src_info)


def _check_assignable_type(value_type: TypeName, target_type: TypeName,
                           targets: list[VariableName], symbol_table: SymbolTable,
                           src_info: SourceInfo, member_index: Optional[int] = None,
                           whole_value_type: Optional[TypeName] = None) -> None:
    """检查值的类型能否赋给目标类型（声明语句与赋值语句共用）。

    任一侧类型含泛型参数（见type_is_fully_concrete）时**跳过**：模板上的T会按实参
    变成任意类型，此刻无从判定可转换性，照旧检查会把`T y = 0;`、`T a, int b =
    inner::<T>(x);`、`f = cbInt;`（f的类型是`(T)->(int)`）这类合法代码误报成
    `int32 cannot be assigned to T.`；实例化副本上再按具体类型检查一次
    （见_recheck_assignable_types），既不阻断合法代码，也不让真错误漏到C编译器
    （见.ai_changes/0.1/222二.1）。

    类型名按用户视角的源码写法给出（display_type_name）：原先直接取source_name，
    内置类型因此显示成viola.lang.object、本模块的类显示成main.Named，用户看不出
    这就是自己写的object/Named（见.ai_changes/0.1/217二.9）
    :param value_type: 值的类型（解包时是元组成员类型）。
    :param target_type: 目标变量的声明类型。
    :param targets: 全部目标变量（按_is_whole_tuple_assign的判据选报错文案）。
    :param symbol_table: 符号表（取类型的源码写法）。
    :param src_info: 源代码信息。
    :param member_index: 元组成员下标（非解包时为None）。
    :param whole_value_type: 整个值的类型（非解包时为None）。
    """
    if not isinstance(value_type, TypeName) or not isinstance(target_type, TypeName):
        # 防御（D1）：调用方可能误把变量符号（LocalVariableName等）当类型传入
        # （导入名遮蔽查找出错的历史路径）。此时无从判定可转换性，按"放行"处理，
        # 让后续诊断/正常路径各自负责——绝不能在这里抛Python AttributeError
        # （原先value_type.convertible_to即崩溃）。
        return
    if not type_is_fully_concrete(value_type) or not type_is_fully_concrete(target_type):
        return
    if value_type.convertible_to(target_type, symbol_table.symbols):
        return
    if member_index is None:
        raise CompilerException(
            f"{symbol_module.display_type_name(value_type, symbol_table)} cannot be assigned to "
            f"{symbol_module.display_type_name(target_type, symbol_table)}.", src_info)
    raise _tuple_assign_error(target_type, value_type, member_index, whole_value_type,
                              targets, symbol_table, src_info)


def _is_checked_assign_target(var: VariableName) -> bool:
    """判断赋值语句的目标是否纳入可赋值性检查（见.ai_changes/0.1/223二.10、224二.1）。

    赋值语句原先只检查函数类型的槽位（见.ai_changes/0.1/220五）：函数值写进函数类型的
    槽位时校验签名，其余目标的可赋值性在语言里是放行的。而**函数返回值槽位**
    （`fn f() -> (int32 r) { r = "s"; }`）与**构造期成员**（`this.v = "s";`）
    同样是"把值写进一个已声明类型的槽位"：类型上不可能成立的赋值（如string→int32）
    在这两类槽位上会一路漏到C编译器（`incompatible pointer to integer conversion`），
    与声明语句（DeclStmt.finish）报同样错误的行为不一致。按.ai_changes/0.1/223二.10
    的答复，这两类目标先按**与声明语句同一口径**纳入。

    按.ai_changes/0.1/224二.1的答复，**普通局部变量**（先声明、后首次赋值的
    `int32 x; string s = "a"; x = s;`）同样纳入：它与声明语句的单目标检查是同一件
    事（目标已有声明类型、值是任意表达式），声明处报错而赋值处放行没有任何理由，
    原先的洞口只在这一形状上可见——"声明带初值后再赋"的写法本来就被"变量只赋值
    一次"的规则拦住（见变量状态表），故真实的宽松路径只有`先声明、后首次赋值`。

    本判据因此对**所有目标**为真（唯一的例外由调用方处理：auto类型的丢弃变量
    没有可判定的声明类型，见AssignStmt.finish的名字判断）。检查本身仍只拦
    "类型上不可能成立"的赋值（同一_check_assignable_type、同一文案与位置、同一
    display_type_name源码名），不引入声明处没有的严格性；类型含泛型参数时由
    _check_assignable_type自行跳过、实例化副本上复查（见_recheck_assignable_types）。
    :param var: 赋值目标变量。
    :return: 该目标是否纳入可赋值性检查。
    """
    return True


def _recheck_assignable_types(vars_: list[VariableName], value: Optional["Expression"],
                              symbol_table: SymbolTable, src_info: SourceInfo,
                              assign_stmt_targets: bool = False) -> None:
    """实例化副本上按具体类型复查初值-目标的可转换性（见_check_assignable_type）。

    模板体只在模板上finish一次，实例化副本是copy、不会再finish：模板上因类型含
    泛型参数而跳过的检查必须在这里补做，否则`string s = inner::<T>(x);`实例化成
    int32→string这类真错误会漏到C编译器（见.ai_changes/0.1/222二.1）。分支结构与
    两处finish一致——个数不符（Too many/Too few targets）由finish在模板上报出，
    此处不重查，保证同一错误只报一次。
    :param vars_: 全部目标变量（实例化后）。
    :param value: 初值表达式（实例化后；无初值时为None）。
    :param symbol_table: 符号表。
    :param src_info: 源代码信息。
    :param assign_stmt_targets: 只检查赋值语句纳入检查的那些目标（见
        _is_checked_assign_target）——原先只检查函数类型的槽位（其余目标的类型检查
        在语言里是放行的，见.ai_changes/0.1/220五），按.ai_changes/0.1/223二.10把返回槽位
        与成员槽位也纳入；此处必须用同一判据，否则模板上跳过的检查在实例化副本上
        仍然漏掉。
    """
    if value is None or len(vars_) == 0:
        return
    expr_type: TypeName = value.return_type
    whole_tuple: bool = _is_whole_tuple_assign(vars_, expr_type, symbol_table, value)
    if isinstance(expr_type, TupleTypeName) and not whole_tuple:
        if len(vars_) == 1 and isinstance(vars_[0].type, TupleTypeName) and \
                len(vars_[0].type.types) == len(expr_type.types):
            # 整体赋值在模板上因含泛型参数被推迟、实例化后按具体类型不可转换：
            # 按"整个元组不能赋给目标元组"报出（与同步声明的口径一致；
            # 见.ai_changes/0.1/257五·D2）。模板上这一形状不曾进入解包分支
            # （_is_whole_tuple_assign对含泛型的同元数元组返回真）
            _check_assignable_type(expr_type, vars_[0].type, vars_, symbol_table, src_info)
            return
        if len(vars_) != len(expr_type.types):
            return
        for i, (var, member_type) in enumerate(zip(vars_, expr_type.types)):
            _check_assignable_type(member_type, var.type, vars_, symbol_table, src_info,
                                   i, expr_type)
        return
    if len(vars_) != 1 or vars_[0].type.name == "auto":
        return
    if assign_stmt_targets and not _is_checked_assign_target(vars_[0]):
        return
    _check_assignable_type(expr_type, vars_[0].type, vars_, symbol_table, src_info)


def _empty_tuple_accepts_void_call(vars_: list[VariableName]) -> bool:
    """判断声明/赋值的目标能否容纳"没有返回值的调用"（见267.txt二.1答复(c)）。

    (c)的口径：数据槽也允许没有返回值的调用——把调用当语句执行、槽位写NULL
    （`() x = nov();`合法）。只有**单个目标**、且目标类型能表示空元组时成立：
    显式写出的`()`/`unit`（第279轮起空元组类型名是unit）、auto（按值推断为
    `()`，`auto x = nov();`），或尚待
    泛型特化判定的类型参数。泛型参数先在模板期放行，并在实例化后再次检查：
    仅当实参类型最终是`()`时成立；非空类型仍报错（见.ai_changes/0.1/271五·D1）。
    `int32 x = nov();`与多目标形状仍拒绝（空元组值写不进非空元组槽、
    也不能被解包成多个目标）。
    """
    if len(vars_) != 1:
        return False
    t: TypeName = vars_[0].type
    return isinstance(t, (AutoTypeName, GenericArgument)) or \
        (isinstance(t, TupleTypeName) and len(t.types) == 0)


def _empty_tuple_to_array_error(src_info: SourceInfo) -> CompilerException:
    """`()[] xs = ();`的定向诊断（267.txt二.8）。

    空元组值不是数组：写`*`解包也不能把`()`变成数组，通用文案
    "requires the explicit unpack marker '*'"按建议改写仍编不过。数组字面量
    `[]`（或`[()]`）才是该类型可用的初值。
    """
    return CompilerException(
        "Can not initialize an array with the empty tuple value (): an empty tuple "
        "is not an array (write an array literal instead, e.g. `()[] xs = [];`).",
        src_info)


def _is_whole_tuple_assign(vars_: list[VariableName], expr_type: TypeName,
                           symbol_table: SymbolTable,
                           value: Optional["Expression"] = None) -> bool:
    """判断本次赋值是否把整个元组值写入单个元组类型的目标。

    仅当目标恰好一个、其声明类型是元组类型且值的类型可转换到该类型时为真：
    此时不做解包，按整体赋值处理（见.ai_changes/0.1/202二.6(e)）。目标多于一个
    （或目标是别的类型）时仍走解包/普通赋值路径。

    值为**多返回值调用**时同样按整体赋值处理（见.ai_changes/0.1/226二.1）：目标是一个
    元组变量、调用的值是一个元组（多返回值调用在值位置的值，见CallOp._ensure_tuple_value），
    两者类型相符即整体赋值。上一轮（225）此处把这种调用排除在外、交给解包分支报
    "目标个数少于返回值个数"（见.ai_changes/0.1/216：那种写法被当成"用一个元组目标接收
    多个返回值"）；按用户答复"可以支持"改为接受，但**调用点不能把目标当返回槽位**
    （目标只有一个、是被调方要按N个返回指针写的元组指针），故这条路径上的调用按值
    构造元组、由调用点赋值（见_is_multi_return_value_assign与DeclStmt/AssignStmt）。
    """
    if len(vars_) != 1 or not isinstance(vars_[0].type, TupleTypeName):
        return False
    if _is_async_multi_return_call(value):
        # 异步多返回值调用的单目标形状另行设计（见_is_async_multi_return_call）：
        # 保持原行为，交给解包分支报"目标个数少于返回值个数"
        return False
    if expr_type.convertible_to(vars_[0].type, symbol_table.symbols):
        return True
    # 类型含泛型占位符时模板上无从判定可转换性（同_check_assignable_type）：
    # 两侧都是同元数的元组即按整体赋值处理，实例化副本上按具体类型复查
    # （见_recheck_assignable_types）。否则`async (T, int32) d =
    # pairIntDouble(...)`（T实例化为int32时合法、string时非法）在模板上就被
    # 当成解包、报"目标个数少于返回值个数"（见.ai_changes/0.1/257五·D2）
    return isinstance(expr_type, TupleTypeName) \
        and len(expr_type.types) == len(vars_[0].type.types) \
        and (not type_is_fully_concrete(expr_type) or not type_is_fully_concrete(vars_[0].type))


def _convert_instantiated_whole_tuple(value: Optional["Expression"],
                                      vars_: list[VariableName],
                                      symbol_table: SymbolTable) -> Optional["Expression"]:
    """在实例化副本上为整元组赋值补逐成员转换（见.ai_changes/0.1/257五·D2）。

    模板上含泛型占位符的整元组赋值（`(T,int32) d = pairIntDouble(...)`）无从
    判定可转换性，`finish`里的`convert_array_value`因而没有包上TupleConvertExpr；
    实例化后类型具体，这里按同样的入口补包（同步值）。异步调用不在此列：它的
    逐成员转换由等待点文本按实例重建（见_defer_async_tuple_conversion与
    ListenerWaitStmt）。
    """
    if value is None or len(vars_) != 1 or not isinstance(vars_[0].type, TupleTypeName):
        return value
    if getattr(value, "_is_async", False):
        return value
    try:
        source: TypeName = value.return_type
    except CompilerException:
        return value
    if not isinstance(source, TupleTypeName) or not needs_tuple_conversion(source, vars_[0].type):
        return value
    if not _is_whole_tuple_assign(vars_, source, symbol_table, value):
        return value
    return convert_array_argument(value, vars_[0].type, symbol_table)


def _defer_async_tuple_conversion(value: Optional["Expression"],
                                  vars_: list[VariableName]) -> Optional["Expression"]:
    """把"异步调用的整元组结果 + 逐成员转换"的包装拆掉（见.ai_changes/0.1/256二.2）。

    `async (int32, int32) d = pairFirst(9.0, 0.0);`（pairFirst返回double）在
    finish阶段按目标类型把调用包成TupleConvertExpr（同步路径的逐成员转换）。
    该表达式的front_text在求值时立即等待异步任务——于是等待点落在**声明处**，
    任务异常逃出了包围首次使用的try；预先有值的整元组目标在任务失败时也丢掉
    任务已写入的成员（转换写回被"本语句求值未新增异常"的守卫跳过）。

    按255.txt二.2"尽快修"的答复：异步调用的转换一律推迟到等待点（由
    CallOp._async_tuple_target_restore_text完成），故这里把值换回被调用的
    CallOp本身。调用方（DeclStmt/AssignStmt.as_async）在as_async之后调用本函数
    ——此时FINISH已完成、包装已建立；之后set_returns按整元组目标重新建立返回
    元组，等待点由块按"首次使用"落位。

    只拆"值为异步调用、且调用返回元组"的包装：同步调用的转换仍在原处。
    单返回值本身是元组的调用（`f() -> ((T, U) p)`）同样适用。
    """
    if not isinstance(value, TupleConvertExpr) or len(vars_) != 1:
        return value
    source: Optional["Expression"] = value.source
    if not isinstance(source, CallOp) or not getattr(source, "_is_async", False):
        return value
    if not isinstance(vars_[0].type, TupleTypeName):
        return value
    try:
        source_type: TypeName = source.return_type
    except CompilerException:
        return value
    if not isinstance(source_type, TupleTypeName) or \
            len(source_type.types) != len(vars_[0].type.types):
        return value
    # 源/目标元组类型仍含泛型占位符（泛型函数/类模板体里调用）时同样拆掉：
    # 等待语句的文本自257轮起在实例化时按实例类型重建（见ListenerWaitStmt与
    # .ai_changes/0.1/257二.2），逐成员转换在实例的等待点生成。改前这里保留急切
    # 转换，转换与等待一起落在声明处，任务异常逃出了包围首次使用的try（用户
    # 答复"尽快修"）。
    return source


class FunctionScopeNames:
    """同一函数内"函数体作用域"与"代码块作用域"的局部变量名登记（见.ai_changes/0.1/199二.7）。

    函数体直接声明的局部变量，与其内部代码块（源码`{}`块、if/try各分支体）中
    声明的同名变量互不相干：后者遮蔽前者，C层也各有唯一名（块内声明的变量一律
    改名为`<源码名>$<序号>`，见DeclStmt.add_var），符号表与赋值状态表按块级作用域
    登记并在块结束时弹出。原先两者同名时报"Variable ... is already declared in
    the function body scope"，要求用户改名；按.ai_changes/0.1/202一.6的答复改为
    **自动改名**——块内变量的唯一名即自动改名，用户无需再改名。

    登记表由函数定义创建、由函数体内的全部声明语句共享（见DeclStmt.add_var），
    故检查与声明的先后顺序无关。函数外（模块级）的声明不登记。
    兄弟块、嵌套块之间仍可各自声明同名变量（见.ai_changes/0.1/197三.1）。
    """

    def __init__(self) -> None:
        # 变量源码名 -> 该声明的源位置（供调试与将来恢复同名报错时定位另一处声明）
        self._function_level: dict[str, SourceInfo] = {}
        self._nested: dict[str, SourceInfo] = {}

    def declare(self, var_name: str, src_info: SourceInfo, in_nested_scope: bool) -> None:
        """登记一处局部变量声明。

        同名声明不再报错：块内声明由调用方自动改名为唯一名（见DeclStmt.add_var），
        两类作用域中的同名变量因此可以共存。
        """
        if var_name == "_":
            # 丢弃变量可以在同一作用域内被多次声明
            return
        target: dict[str, SourceInfo] = self._nested if in_nested_scope else self._function_level
        target.setdefault(var_name, src_info)


def find_function_scope_names(item: Optional[CompilingItem]) -> Optional[FunctionScopeNames]:
    """沿父级链向上查找item所属函数的作用域登记表（见FunctionScopeNames）。

    声明语句位于函数体内的代码块中，其所属函数是父级链上最近的函数定义
    （其函数体块持有登记表）。不在函数内（模块级）时返回None。
    """
    count: int = 0
    while item is not None and count < 1024:
        names: Optional[FunctionScopeNames] = getattr(item, "function_scope_names", None)
        if names is not None:
            return names
        item = item.parent_item
        count += 1
    return None


# “调试构建”开关：为真时给生成的C里的调试标记（$$_MARK_*）补上源码行
# （见.ai_changes/0.1/223二.5(b)）。默认关闭——开启会改变**全部**产物的字节
# （每条语句一个标记，补源行会显著增大生成的C），而套件里大量用例比对生成的C，
# 故只在调试构建下生效。由CLI的`compile --debug-marks`设置（见set_debug_marks）。
_DEBUG_MARKS: bool = False


def set_debug_marks(enabled: bool) -> None:
    """设置“调试构建”开关（见.ai_changes/0.1/223二.5(b)）。

    开关是模块级状态：编译在同一进程的多个工作线程上进行，开关在编译开始前
    由CLI设置一次（见报告里的接线补丁：main_controller按kwargs调用本函数）。
    :param enabled: 为真表示本次编译是调试构建（调试标记带源码行）。
    """
    global _DEBUG_MARKS
    _DEBUG_MARKS = enabled


def is_debug_marks() -> bool:
    """获取“调试构建”开关（见.ai_changes/0.1/223二.5(b)）。"""
    return _DEBUG_MARKS


def _fill_src_text_from_file(src_info: SourceInfo) -> None:
    """按需从源文件补上src_info所指那一行的源文本（与既有两处补齐同口径）。

    见compiler_vm._fill_src_text（后端诊断）与global_parser._fill_src_text（前端
    诊断）：同一COMPILER_PARAMS["encoding"]、同一“行号1基”口径；已有源文本或
    源文件打不开（如单元测试用`<test>`这样的假路径）时维持原样。
    :param src_info: 源代码信息（就地设置源文本）。
    """
    line_number: int = src_info.lineno
    if line_number < 1:
        return
    try:
        with open(src_info.path, "r", encoding=COMPILER_PARAMS["encoding"]) as file:
            lines: list[str] = file.read().split("\n")
    except OSError:
        return
    if line_number <= len(lines):
        src_info.set_text(lines[line_number - 1])


def _mark_src_text(src_info: SourceInfo) -> str:
    """取调试标记文本的“源码行+插入符行”部分（见.ai_changes/0.1/223二.5(b)）。

    默认构建下与原先完全一致，直接取src_info.traceback_no_location：后端的
    SourceInfo只有位置、没有源文本（见compiler_vm._fill_src_text的说明），
    于是标记文本的第一行是空行。
    调试构建（`compile --debug-marks`）下按需从源文件读回该行，使第一行就是
    该语句对应的源码行——与诊断的补齐同一口径（同上）。只读、不改传入的
    src_info（在副本上补文本）：调试构建不该让同一处的诊断文本发生变化。
    读文件只在调试构建下发生：正常编译零开销、产物逐字节不变。
    :param src_info: 语句的源代码信息。
    :return: 标记文本的“源码行+插入符行”部分。
    """
    if not _DEBUG_MARKS or src_info.src_text != "":
        return src_info.traceback_no_location
    filled: SourceInfo = src_info.copy()
    _fill_src_text_from_file(filled)
    return filled.traceback_no_location


class _Mark:
    """调试标记，用于在生成的代码中插入源代码位置信息。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        """
        初始化调试标记。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        """
        self._text_text: str = _mark_src_text(src_info) + "\tat "
        self._lineno: int = src_info.lineno
        # 编号由符号表（即模块）分配：全局计数器会随并行编译的线程交错
        # 使同一工程的连续编译产出不同文本（见.ai_changes/0.1/117）
        self._mark_name: str = symbol_table.get_mark_counter()
        self._is_const_def: bool = False

    @classmethod
    def _utf16_units(cls, text: str) -> list[int]:
        """将Python字符串转换为UTF-16码元序列（含代理对）。"""
        encoded: bytes = text.encode("utf-16-le")
        return [int.from_bytes(encoded[i:i + 2], "little") for i in range(0, len(encoded), 2)]

    @property
    def text_var_name(self) -> str:
        """获取标记文本的静态字符串变量名。"""
        return f"{self._mark_name}$text"

    @property
    def mark_declare(self) -> str:
        """获取标记的声明代码（静态结构体与静态文本字符串）。

        path/line为编译期常量，文本以UTF-16码元的静态数组内联展开：
        不分配堆内存、不占用编译器的临时变量计数器，也不参与变量的
        引用计数清理（见.ai_changes/0.1/87）。
        """
        units: list[int] = self._utf16_units(self._text_text)
        units_text: str = ", ".join(map(str, units)) if units else "0"
        data_name: str = f"{self._mark_name}$data"
        # 块作用域的静态初始化式必须是常量：码元数组单独声明为静态数组，
        # 其地址才是常量（复合字面量在块作用域为自动存储，不能这样用）
        return "\n".join([
            f"static viola$lang$uint16 {data_name}[] = {{{units_text}}};",
            # 按位置初始化viola$lang$string（字段顺序见runtime.h）：第3项是
            # 偏移16处的$$vtable（0.1起所有对象类型都有该字段，见.ai_changes/0.1/
            # 216；漏写会让后面的length/data整体前移一位），末尾的0是
            # $dataStatic字段（字面量数据在静态区，析构不释放它；
            # 见.ai_changes/0.1/205）
            f"static viola$lang$string {self.text_var_name} = "
            f"{{1, NULL, (viola$lang$ptr)&viola$lang$type$string$$tag, "
            f"{len(units)}, {data_name}, 0}};",
            f"static {MARK_T} {self._mark_name} = {{$$_PATH, {self._lineno}, &{self.text_var_name}}};",
        ])

    @property
    def mark_init(self) -> str:
        """标记无需运行时初始化（声明处已完整初始化）。"""
        return ""

    @property
    def mark_init_head(self) -> str:
        """标记无需头代码。"""
        return ""

    @property
    def mark_insert(self) -> str:
        """获取插入标记到栈中的代码。"""
        if self._is_const_def:
            return f"{STACK_A_PUSH_FUNC}(0, &{self._mark_name});"
        return f"{STACK_A_PUSH_FUNC}(listener->currentThreadId, &{self._mark_name});"

    @property
    def mark_pop(self) -> str:
        """获取从栈中弹出标记的代码。"""
        if self._is_const_def:
            return f"{STACK_A_POP_FUNC}(0);"
        return f"{STACK_A_POP_FUNC}(listener->currentThreadId);"

    def set_as_const_def(self) -> None:
        """将当前标记设置为常量定义标记。"""
        self._is_const_def = True


def renumber_marks(text: str) -> str:
    """
    将生成代码中的调试标记占位名按出现顺序重编号为 $$_MARK_0..$$_MARK_N。

    标记的占位名含符号表序号（见symbol.get_mark_counter），从而在进程内唯一；
    但标记是生成代码中的文件级静态变量，一个编译单元（.c）内只需互不相同，
    故写出时按编译单元统一重编号：编号只取决于标记在该文件中的出现顺序，
    与并行编译的线程交错无关（见.ai_changes/0.1/117、123）。
    实现见utils.text_utils（不使用re模块，见versions_dev_plan_zh.md"漏洞修复"）。
    :param text: 编译单元的代码文本。
    :return: 重编号后的文本。
    """
    return _renumber_marks(text)


class TempHoistContext:
    """函数级"嵌套块内临时变量提升"的共享状态（见.ai_changes/0.1/197一.3）。

    引入C作用域的嵌套块（源码`{}`块、if/try各分支体）内声明的"调用结果临时
    变量"其C声明位于该嵌套C块内，函数末尾的统一释放引用不到它们，只能由该块
    自身在其末尾释放。尾递归函数的循环回跳（goto）跳过了这些块的末尾，故这类
    临时变量在每一轮迭代泄漏一次（见.ai_changes/0.1/196第4条c）。

    解决办法是把这类声明提升到函数体作用域：渲染函数体时由SqDef建立本对象并
    分发给函数体内的各语句（函数体块自身除外），嵌套块渲染时把自己的临时变量
    声明交给head_texts、把被释放的临时变量交给variables，SqDef再把head_texts
    输出到函数体开头、把variables并入函数级统一释放的变量表。

    生命周期因此延长到本轮迭代结束（该块的释放语句仍照常尽早释放并置空，
    函数级释放与循环回跳清理对已置空的变量是空操作）。

    监听器等待时"复制返回值"的目标变量同样按此提升（见visible_names），
    否则嵌套块内的异步调用在循环回跳处无法复制返回值（见.ai_changes/0.1/199一.6）。
    """

    def __init__(self) -> None:
        # 嵌套块内声明的临时变量的C声明文本（输出到函数体开头）
        self.head_texts: list[str] = []
        # 上述临时变量中需要释放的对象变量（并入函数级统一释放）
        self.variables: list["VariableName"] = []
        # 在循环回跳清理处可见（即可被其引用）的变量C名：函数体作用域直接声明
        # 的变量、以及各嵌套块提升的声明。提升声明会登记到这里，供块的
        # loop_listener_wait_texts判断"返回值复制"引用目标变量是否安全
        self.visible_names: set[str] = set()


class Statement(CompilingItem, ABC):
    """语句基类，所有语句类型的抽象基类。"""

    # 全部语句类的集合（见__init_subclass__）：语句树行走（_walk_statements等）
    # 对每个字段值都要判定"是否为语句"，而ABC的isinstance每次都要走
    # __instancecheck__（实测0.441微秒/次，普通isinstance的4.75倍）——大工程单次
    # 编译的这类判定有数百万次（funcs2000实测473万次、占约10%墙钟），而其中93%的
    # 判定结果是"否"（None/bool/list/dict/str等）。按类集合判定与之严格等价
    # （Statement有抽象方法、不可能有实例；全代码库没有Statement子类定义在本文件
    # 之外，也没有abc.register调用），代价降到0.093微秒/次（见.ai_changes/0.1/225二.2c）。
    _stmt_types: set[type] = set()

    def __init_subclass__(cls, **kwargs) -> None:
        """登记每个语句子类（见_stmt_types）。"""
        super().__init_subclass__(**kwargs)
        Statement._stmt_types.add(cls)

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable,
                 single_stmt: bool = True, with_mark: bool = True) -> None:
        """
        初始化语句对象。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param var_states: 变量状态表。
        :param single_stmt: 是否为单条语句（默认为 True）。
        """
        super().__init__(src_info)
        self._indent: int = 0
        self._is_async: bool = False
        self._inline_mapping: dict[str, str] = {}
        # traceback调试标记：语句执行前压入A栈、执行后弹出；异常时停留在
        # 栈上，供调试输出还原调用路径（见.ai_changes/0.1/87）。
        # 标记对象在模块全局初始化阶段创建，语句内只做压栈/退栈。
        self._mark: Optional[_Mark] = _Mark(src_info, symbol_table) if with_mark else None
        self._jump_mark: Optional[str] = "$$cleanup" if single_stmt else None
        self._tail_recursive_mark: Optional[str] = None
        # 本语句自身就是尾递归回跳所在（值表达式是转换后的尾递归调用）时，要在
        # 回跳之前输出的附加语句（见insert_tail_recursive_stmt与.ai_changes/0.1/221）：
        # 目前只有catch子句用它归还捕获到的异常。每次插入都新建列表——copy只复制
        # 引用，就地追加会让泛型实例与模板共用同一个列表
        self._tco_pre_jump_stmts: list[Statement] = []
        self._is_const_def: bool = False
        # 本语句渲染出的"调用结果临时变量释放文本"的收集处：由所属块在渲染时
        # 设置（见BlockStmt._inner_text），供该块的清理路径复用（见Statement.text）
        self._temp_release_buffer: Optional[list[str]] = None
        # 函数级"嵌套块内临时变量提升"的共享状态：由SqDef在渲染函数体前分发给
        # 体内各语句（函数体块自身除外），嵌套块据此把临时变量的声明提升到函数体
        # 作用域（见TempHoistContext与.ai_changes/0.1/197一.3）
        self._temp_hoist: Optional[TempHoistContext] = None
        # 本语句是否为编译器为块结构生成的语句（释放语句等，非源码语句）：
        # 由块的finish在加入语句列表前置位，供尾递归检测从块末向前跳过它们
        # （见_is_generated_stmt）
        self._is_generated: bool = False
        self._symbol_table: SymbolTable = symbol_table
        self._var_states: VariableStateTable = var_states

    @abstractmethod
    def as_async(self) -> "Statement":
        """将语句转换为异步版本。"""
        new_stmt = copy(self)
        new_stmt._is_async = True
        return new_stmt

    @abstractmethod
    def as_inline(self, inline_mapping: dict[str, str]) -> "Statement":
        """将语句转换为内联版本。"""
        pass

    @abstractmethod
    def check_tail_recursive(self, func_name: str) -> "Statement":
        """检查并处理尾递归优化。"""
        pass

    @property
    def drop_out(self) -> bool:
        """获取该语句是否会导致函数退出。"""
        return False

    @property
    @abstractmethod
    def global_init_text(self) -> str:
        """获取全局初始化代码文本。"""
        return ""

    @property
    @abstractmethod
    def head_text(self) -> Optional[str]:
        """获取语句的头代码（变量声明等）。"""
        pass

    @property
    def value_expression(self) -> Optional[Expression]:
        """获取本语句携带的值表达式（无则为None）。

        供函数级统一释放收集语句经head_text声明的临时变量（见.ai_changes/0.1/191）。
        """
        return None

    def indent(self) -> None:
        """增加语句的缩进级别。"""
        self._indent += 1

    @property
    def inline_mapping(self) -> dict[str, str]:
        """获取内联变量映射。"""
        return self._inline_mapping

    @property
    @abstractmethod
    def input_variables(self) -> set[VariableName]:
        """获取语句作为输入使用的变量集合。"""
        pass

    @property
    def used_variables(self) -> set[VariableName]:
        """获取语句读取的所有变量（含本块/本语句内声明并赋值的变量）。

        与input_variables的区别：input_variables表示“需要由外部提供的变量”，
        语句块会减去自身的内部变量与外层已赋值的变量，用于依赖排序；而判断
        “某变量的最后一次使用”必须用本属性，否则这些变量会被误判为不再使用
        而提前释放（见.ai_changes/0.1/115）。
        """
        return self.input_variables

    @property
    def declared_variables(self) -> set[VariableName]:
        """获取本语句（含嵌套语句）声明的变量。

        释放语句只能在变量可见的作用域内插入：读取集合（used_variables）减去
        本属性，即“本语句从外层使用的变量”，其声明位于本语句之外
        （见.ai_changes/0.1/115）。
        """
        return set()

    def loop_listener_wait_texts(self, visible_names: set[str]) -> dict[str, str]:
        """获取本语句创建的监听器的"循环回跳"等待文本（监听器名 -> 文本）。

        :param visible_names: 循环回跳清理处可见的变量C名（见TempHoistContext），
            供判断"返回值复制"的目标变量是否能被引用。

        默认无（只有块创建监听器）；见BlockStmt.loop_listener_wait_texts。
        """
        return {}

    def place_listener_wait(self, var: "VariableName",
                            make_wait: Callable[[], "Statement"]) -> bool:
        """把"等待某个异步变量"的等待语句放到本语句内该变量的首次使用处。

        等待点=变量的首次使用处（见手册"并发"一节与.ai_changes/0.1/237）：等待语句
        须放在首次使用**所在**的try体/catch子句/finally体内，使等待取回的任务
        异常能被包围该使用的try捕获——原先一律提到"所在块中触发语句之前"
        （见BlockStmt.add_stmt），只包住使用、没包住声明的try因而捕不到等待点抛出的
        异常（见.ai_changes/0.1/237二.4的答复"按手册口径修"）。

        本方法返回True表示本语句内部对var的**全部**使用都已被放置的等待支配
        （不一定"就近"，但一定先于一切使用）；返回False表示本语句无法承载，
        调用方应在**本语句之前**放置等待（那同样满足"等待点先于一切使用"，
        只是等待点落在本语句的保护区之外）。

        默认无法承载（普通语句的等待由调用方放在它之前）。只有"体内含语句块"的
        语句可以下探：块（见BlockStmt）、try及其各子句（见TryStmt/CatchStmt/
        FinallyStmt）。if/elif/else**不下探**：等待放在整条分支语句之前才是无条件的，
        放分支体内会在另一条分支被执行时不发生（与既有行为"等待在首次使用所在的
        那条语句之前无条件执行"一致）。

        :param var: 待等待的异步变量。
        :param make_wait: 等待语句的工厂，每次调用新建一条语句对象（同一等待可能
            放置到多处——多条路径各自需要，各自的对象才能各自持有调试标记与跳转标记）。
        """
        return False

    @abstractmethod
    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Statement":
        """对语句进行泛型实例化。"""
        pass

    @abstractmethod
    def insert_finally_stmt(self, finally_stmt: "Statement") -> None:
        """插入 finally 语句以进行资源清理。"""
        pass

    def insert_return_stmt(self, return_stmt: "Statement") -> None:
        """把语句插入到本语句（含嵌套语句）中每条return语句的退出路径之前。

        与insert_finally_stmt（插到所有提前退出语句之前）的区别是只考虑return：
        return是主动退出，throw要交给catch子句处理，故不能走同一条路径
        （见TryStmt.set_finally_stmt与.ai_changes/0.1/205）。
        默认无动作：不包含return的语句（如finally体自身）无需传播。
        """
        pass

    def insert_tail_recursive_stmt(self, stmt: "Statement") -> None:
        """把语句插入到本语句（含嵌套语句）中每条尾递归回跳之前（见.ai_changes/0.1/221）。

        与insert_return_stmt同理：尾递归回跳是第三种"离开语句作用域的主动退出"
        （前两种是return与throw），回跳同样跳过其后的清理代码。调用点是catch
        子句——它以尾递归调用结束时，子句末尾那段归还捕获异常的代码位于回跳的
        goto之后而不可达，每轮泄漏一个异常对象与其message（实测某个catch体
        3种形状×50轮全部50/0，见.ai_changes/0.1/220一.35与221二.16）。

        实际插入由"值表达式是转换后的尾递归调用"的语句完成（见
        DeclStmt/AssignStmt/OpStmt的同名方法）：回跳的goto由该值表达式输出，
        插入点就在它内部。默认无动作：体内没有语句的语句无需传播。
        """
        pass

    def _register_tco_pre_jump_stmt(self, stmt: "Statement") -> None:
        """本语句自身是尾递归回跳所在时登记"回跳之前要输出的语句"。

        判据取_tail_recursive_mark：它由check_tail_recursive在值表达式转换为
        尾递归调用时置位，同一趟里catch子句随即插入释放（见
        CatchStmt.check_tail_recursive），故此处必定已经置位。
        """
        if self._tail_recursive_mark is None:
            return
        # 新建列表而非就地追加：copy只复制引用（见__init__的说明）
        self._tco_pre_jump_stmts = [*self._tco_pre_jump_stmts, stmt]

    def _push_tco_pre_jump_stmts(self) -> None:
        """把回跳前的附加语句交给值表达式输出（见insert_tail_recursive_stmt）。

        在**渲染期**设置而非插入期：持有这些语句的语句对象可能是泛型模板的副本
        （见instantiation），其变量到实例化后才有具体的C名；渲染时值表达式已是
        实例自己的对象，据其取出的C名与实例的声明一致。与head_text按需调用
        set_returns同一口径。
        """
        value: Optional[Expression] = self.value_expression
        if value is None or len(self._tco_pre_jump_stmts) == 0:
            return
        setter = getattr(value, "set_pre_jump_stmts", None)
        if setter is not None:
            setter(self._tco_pre_jump_stmts)

    @property
    @abstractmethod
    def is_finished(self) -> bool:
        """获取语句是否已完成。"""
        pass

    @property
    @abstractmethod
    def new_listeners(self) -> dict[VariableName, str]:
        """获取语句创建的新监听器映射。"""
        pass

    @property
    def restore_listeners(self) -> dict[str, list[str]]:
        """获取语句创建的监听器对应的返回值复制代码（监听器名 -> 代码行）。

        异步调用的返回值由工作线程写入调用方分配的返回元组，
        在waitListener之后需要把元组成员复制回赋值目标（见CallOp.restore_text）。
        """
        return {}

    @property
    def release_listeners(self) -> dict[str, list[str]]:
        """获取语句创建的监听器对应的"等待之后释放"代码（监听器名 -> 代码行）。

        异步调用的实参元组/闭包实参/返回元组在等待之后释放（见
        CallOp.deferred_release_text）。这些释放与restore_listeners的返回值
        复制分开返回（.ai_changes/0.1/251二.3）：复制只在"调用已执行"时进行
        （见.ai_changes/0.1/253二.2），而元组只要分配了就必须照常释放——否则
        实参失败/未入队的路径每轮泄漏一个返回元组。
        """
        return {}

    def _async_wait_snapshot_names(self) -> tuple[str, str]:
        """获取"值表达式内部立即等待了异步任务"用的异常快照变量名。

        复合值（对象更新表达式等）内部含异步调用时，写入目标必须只在"求值
        期间没有新增异常"时进行（任务失败/更新项失败时目标保留旧值）。名字
        按语句缓存：语句文本可能渲染多次，快照声明与守卫必须同名（见
        AssignStmt/DeclStmt的写入分支）。
        """
        names: Optional[tuple[str, str]] = getattr(self, "_async_snapshot_names", None)
        if names is None:
            names = ("$$_awExc" + str(self._symbol_table.get_counter()),
                     "$$_awLexc" + str(self._symbol_table.get_counter()))
            self._async_snapshot_names = names
        return names

    def _async_wait_snapshot_text(self) -> str:
        """获取异常快照的声明文本（写在值表达式前代码之前）。"""
        exc_name, lexc_name = self._async_wait_snapshot_names()
        return f"{EXCEPTION_T} *{exc_name} = $$exc;\n" \
               f"{EXCEPTION_T} *{lexc_name} = listener->exception;"

    def _async_wait_guard_text(self) -> str:
        """获取"求值期间未新增异常"的C条件文本（见_async_wait_snapshot_names）。"""
        exc_name, lexc_name = self._async_wait_snapshot_names()
        return f"$$exc == {exc_name} && listener->exception == {lexc_name}"

    @property
    def success_listeners(self) -> dict[str, list[str]]:
        """获取"调用已执行时在等待点执行"的附加代码（监听器名 -> 代码行）。

        目前只有异步赋值的**目标旧值归还**（见AssignStmt._old_slot_texts）：
        旧值原先在语句执行处（入队之前）无条件归还，而调用可能根本没执行
        （实参求值失败、未入队），等待点之后目标保留旧值——归还发生在"赋值
        是否发生"确定之前，失败路径上目标仍指向旧值却少了一次引用计数
        （catch里读取时是已释放内存）。异步赋值的旧值归还因此推迟到等待点；
        是否真的归还再由_old_slot_texts的槽位比较（槽位是否已不再指向旧值）
        决定——调用执行了但写入被转换守卫跳过时同样不归还。
        .ai_changes/0.1/253二.2起任务失败不再"整体不写"，因此这里**不**以任务
        成败为条件，只以"调用已执行"为条件。
        """
        return {}

    @property
    def restore_target_variables(self) -> list[VariableName]:
        """获取"返回值复制"（见restore_listeners）写入的目标变量。

        这些变量的声明须提升到函数体作用域，尾递归函数的循环回跳清理才能
        输出这些复制（见TempHoistContext与.ai_changes/0.1/199一.6）。

        默认无（只有声明语句与赋值语句有赋值目标）。
        """
        return []

    @property
    def deferred_listeners(self) -> list[str]:
        """获取本语句创建、且在所在块结束时等待的监听器名。

        语句形式的异步调用（async f();，无赋值目标）没有可据以确定等待位置的
        变量，其结果也无处可取，故登记为"块结束时等待"：否则任务入队后无人等待，
        函数可能在任务执行前结束（见.ai_changes/0.1/122）。
        """
        return []

    @property
    @abstractmethod
    def new_variables(self) -> set[VariableName]:
        """获取语句创建的新变量集合。"""
        pass

    @property
    def new_variables_ordered(self) -> list[VariableName]:
        """按声明顺序获取语句新声明的变量（生成确定性输出，见.ai_changes/0.1/115）。"""
        return list(self.new_variables)

    @abstractmethod
    def optimize(self, c_part_texts: Optional[list[str]] = None) -> "Statement":
        """优化语句。

        c_part_texts: 所属函数体内全部用户`cpart`文本（见BlockStmt.optimize）。
        只有"体内含语句块"的语句（BlockStmt/CondStmt/CatchStmt/FinallyStmt/
        TryStmt）需要它：常量折叠据此保留被cpart提到过的变量（见.ai_changes/0.1/
        211五）。其余语句忽略该参数。
        """
        pass

    @property
    @abstractmethod
    def outer_text(self) -> Optional[str]:
        """获取语句的外层代码文本（标记声明随语句自身输出，见text）。"""
        return None

    def remove_jump_mark(self) -> None:
        """移除跳转标记。"""
        self._jump_mark = None

    def remove_mark(self) -> None:
        """移除调试标记。"""
        self._mark = None

    def set_as_const_def(self) -> None:
        """将当前语句标记为常量定义。"""
        self._is_const_def = True
        if self._mark is not None:
            self._mark.set_as_const_def()

    def set_jump_mark(self, jump_mark: str) -> None:
        """设置语句的跳转目标标记。"""
        self._jump_mark = jump_mark

    @property
    def src_info(self) -> SourceInfo:
        """获取源代码信息。"""
        return self._src_info

    def substitute(self, const_vars: dict[VariableName, Expression]) -> "Statement":
        """用常量值替换语句中的变量引用。"""
        return self

    @property
    def tail_recursive_mark(self) -> Optional[str]:
        """获取尾递归优化标记。"""
        return self._tail_recursive_mark

    @property
    def text(self) -> str:
        """获取语句的完整 C 代码文本（含异常跳转检查和缩进）。"""
        # _inner_text只求值一次：它可能按需建立临时变量（见CallOp._ensure_lazy_ret），
        # 重复求值会建立额外的、渲染不出来的变量
        inner: str = self._inner_text
        temp_release: str = self._temp_release_text(inner)
        # 表达式里出现"非调用形式的上报点"（整数除法/取模的运行库助手）时要补一次
        # 异常同步（见_exc_sync_text与.ai_changes/0.1/226）
        exc_sync: str = self._exc_sync_text(inner)
        if self._mark is None:
            body: str = inner + temp_release + exc_sync
            if self._jump_mark is not None and body.strip() != "":
                return self._indent_text(body + "\n" + f"if ($$exc) goto {self._jump_mark};")
            return self._indent_text(body)
        result: list[str] = [
            # 标记在语句所在作用域内声明（静态结构体，异常跳转越过它是合法的）
            self._mark.mark_declare,
            self._mark.mark_init,
            self._mark.mark_insert,
            inner,
            temp_release,
            exc_sync,
            f"if ($$exc) goto {self._jump_mark};" if self._jump_mark is not None else "// jump passed",
            self._mark.mark_pop
        ]
        return self._indent_text("\n".join(result))

    def _exc_sync_text(self, inner: str) -> str:
        """语句的表达式里出现"非调用形式的上报点"时，补一次`$$exc`同步。

        生成的语句靠末尾的`if ($$exc) goto ...`分发异常，而`$$exc`是函数入口从
        listener取来的**缓存**：只有调用点（见CallOp.front_text末尾的sync_exc_text）
        与显式的同步语句才会刷新它。整数除零（见.ai_changes/0.1/226二.2）是第一处
        **在表达式求值中上报、且不是调用**的路径——运行库助手在除法当下就把异常写进
        `listener`，而语句里的`$$exc`仍是NULL，末尾的分支因此不跳转、异常被一路
        带到程序入口（实测：`try { int x = 100 / zero32(v); } catch (Exception e)`
        完全接不住，而把同一句放进被调函数里就能接住）。浮点->整型的转换助手
        （见.ai_changes/0.1/232三）是第二处：不补同步时，失败语句之后、同一try块内的
        语句仍会执行，异常到块末才浮出（实测对象更新式`h => { .n = <浮点> }`）。
        故渲染出的文本里出现这些助手名时，在跳转检查之前补一次标准的同步
        （与调用点同一份，见symbol.sync_exc_text：新异常为主、旧异常挂成上下文链）。

        浮点->整型的同步再用`#if VIOLA_FLOAT_INT_CONVERT_CHECK`包一层（见232.txt
        二.4的答复）：该开关关闭时助手退化为纯C转换、从不上报，同步是纯粹的
        浪费（一次listener读），包住后关闭开关的编译产物里这段整个消失（真·零
        开销）。整数除法/取模的助手不受该开关控制，语句里同时有它们时同步必须
        无条件保留（它们仍会上报）；判据因此按"出现了哪一类助手"分开。

        :param inner: 本语句已渲染的文本。
        :return: 同步文本（不需要时为空串）。
        """
        return symbol_module.non_call_report_sync_text(inner)

    @property
    def temp_release_skipped(self) -> bool:
        """获取本语句是否不参与"调用结果临时变量的释放"（默认参与）。

        只有块内语句需要释放（见SqDef._cleanup_variables覆盖的范围之外），
        但多释放一份是无害的（守卫使重复执行为空操作），故默认参与。
        """
        return False

    @property
    def _temp_release_variables(self) -> list[VariableName]:
        """获取本语句负责释放的临时变量（默认取携带值表达式的全部临时变量）。

        携带值表达式（value_expression）及其子表达式求值期间建立的临时变量
        都由本语句的常规释放归还（见_temp_release_text）。语句把其中某个临时
        变量承载的对象所有权转给别处槽位时，那个临时变量不能再释放，由子类
        据此收窄（见ThrowStmt）。
        """
        value: Optional[Expression] = self.value_expression
        return [] if value is None else list(value.declared_temporaries)

    def _release_text_for(self, variables: list[VariableName], inner: str) -> str:
        """按给定的变量集合生成释放文本（见_temp_release_text）。

        与_temp_release_text同一实现，只是变量集合由调用方给出：条件语句的条件
        表达式没有value_expression（见CondStmt._cond_release_text），需要按条件
        自己的临时变量集合生成同一份释放文本。
        :param variables: 待释放的编译器临时变量。
        :param inner: 本语句已渲染的文本（用于"该变量确实被渲染过"的判定）。
        :return: 释放文本（无内容时为空串）。
        """
        if self.temp_release_skipped:
            return ""
        lines: list[str] = []
        for var in sorted(variables, key=lambda v: v.name):
            if not _contains_c_identifier(inner, var.name):
                continue
            if not (var.is_object or not type_is_fully_concrete(var.type)) or \
                    var.is_unsafe_managed or var.is_return or var.is_discard:
                # 非对象类型无释放动作（类型尚未实例化时不能判定，见开发疑问
                # 记录195）；unsafe变量由用户手动管理内存；返回值槽位在C层是
                # 指针形参、其对象随返回值交给调用方；丢弃变量由语句自身处理
                continue
            free_text: str = var.free_text
            if free_text != "":
                lines.append(free_text)
                if self._temp_hoist is not None:
                    # 该临时变量的声明可能被提升到函数体作用域（见
                    # TempHoistContext）：登记该变量，使尾递归函数的循环回跳清理
                    # 也能释放它。重复登记由使用处去重
                    self._temp_hoist.variables.append(var)
        if len(lines) == 0:
            return ""
        result: str = "\n" + "\n".join(lines)
        if self._temp_release_buffer is not None:
            # 交给所属块的清理路径复用（同一次渲染内，见BlockStmt._inner_text）
            self._temp_release_buffer.append(result)
        return result

    def _temp_release_text(self, inner: str) -> str:
        """获取本语句的调用结果临时变量的释放文本（见.ai_changes/0.1/196第4条b）。

        调用结果临时变量（如`int r = sinkTicker(makeTicker());`中承载makeTicker
        结果的变量）由表达式在生成head_text时按需建立（见CallOp._ensure_lazy_ret），
        且不在本语句的used_variables中（见CallOp.used_variables），因而块的
        "最后一次使用"与"声明后从未被读取"两段逻辑都处理不到它们；而这些变量的
        C声明位于本块内，位于引入C作用域的块（源码中的{}块、if/try/catch/finally
        的分支体）内的这类变量函数级统一释放又引用不到，这些对象原先只分配不释放。

        释放文本在渲染期计算：只有真正被渲染出来的变量才输出释放代码——同一源码
        调用可能在表达式树中存在多个等价的对象，未被渲染者其C声明不存在（与
        SqDef._cleanup_variables按body_text过滤同理）。判据是本语句已渲染的文本
        中出现该变量名，且必须是"完整标识符"的出现（见_contains_c_identifier）：
        `$$_N`是`$$_NN`等名字的前缀，按子串判断会把未渲染的变量当成已渲染，
        为其生成引用未声明变量的释放代码（见.ai_changes/0.1/204五）。本属性在
        text中于_inner_text之后求值一次，不重复渲染。

        释放语句放在异常跳转检查之前：本语句的调用失败时也释放已取得的对象。

        要释放的变量集合取自_temp_release_variables（默认为携带值表达式的全部
        临时变量；语句把某个临时变量承载的对象所有权转给别处槽位时可收窄，
        见ThrowStmt与.ai_changes/0.1/207五.1）。
        """
        return self._release_text_for(self._temp_release_variables, inner)

    def update_const_vars(self, const_vars: dict[VariableName, Expression]) -> dict[VariableName, Expression]:
        """更新语句中的常量变量映射。"""
        return const_vars

    @staticmethod
    def _foldable_target(var: VariableName, foldable: Optional[set[VariableName]]) -> bool:
        """判断对某变量的声明/赋值是否允许做常量折叠（见.ai_changes/0.1/204五）。

        常量折叠由"登记常量"与"删除语句"两件事组成，二者必须同时成立或同时不成立：
        - 只登记不删除：本块后续对该变量的读取会被替换成这个常量，而中间的调用
          （普通函数调用、async入队、其它翻译单元的函数、其它线程）可能修改它，
          程序因而静默给出错值（模块级变量、对象成员都属于这一类：它们的存储或
          读取不经由本块的常量表）；
        - 只删除不登记：本块之外的读取（闭包体、外层块的后续语句）会引用被删掉的
          声明/赋值（见.ai_changes/0.1/104/167/193/195）。
        因此在既有的 foldable 集合（本块内定义、块外不可见的变量，见
        BlockStmt.optimize）之上，这里再排除两类永远不该折叠的变量：
        - 模块级变量：其存储对整个程序可见，本块的一次赋值之后可能被任何调用修改；
        - 对象成员（this.X）：对象可能在本块之外被读取，成员也可被方法修改
          （见.ai_changes/0.1/193中构造函数里`this.value = 7;`被删除的实测）。

        注：`foldable`为None表示调用方不做限制（该路径下常量表不跨块使用，如
        ConstDef.optimize对模块级语句的优化）；此时仍按上述两类排除。

        :param var: 声明/赋值的目标变量。
        :param foldable: 允许折叠的变量集合（本块内定义的变量）；None表示不限制。
        :return: 是否允许折叠。
        """
        if var.is_global or var.is_member:
            return False
        return foldable is None or var in foldable

    @property
    @abstractmethod
    def variables_states(self) -> dict[VariableName, VariableState]:
        """获取语句修改变量的状态映射。"""
        pass

    def _indent_text(self, text: Optional[str]) -> str:
        """为每行代码添加缩进前缀。"""
        if text is None:
            return ""
        lines: list[str] = text.split("\n")
        lines = list(map(lambda line: "\t" * self._indent + line, lines))
        return "\n".join(lines)

    @property
    @abstractmethod
    def _inner_text(self) -> str:
        """获取语句的内部文本（不含标记和缩进）。"""
        pass

    def resolve_deferred_value_overloads(self) -> None:
        """按语句目标的声明类型解析值里的"重载名占位"（默认无操作）。

        仅赋值语句有值先于目标入栈的命令流（见AssignStmt的同名方法），
        其余语句无需处理。
        """
        pass


class _StmtList(Statement):
    """语句列表容器，用于优化时合并多条语句。"""

    def __getitem__(self, item: int) -> Statement:
        """获取指定索引处的语句。"""
        return self._stmts[item]

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable, stmts: list[Statement],
                 const_vars: Optional[dict[VariableName, Expression]] = None) -> None:
        """
        初始化语句列表容器。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param var_states: 变量状态表。
        :param stmts: 语句列表。
        :param const_vars: 被替换语句产生的常量变量映射（如常量声明语句被移除时）。
        """
        super().__init__(src_info, symbol_table, var_states)
        self._stmts: list[Statement] = stmts
        self._extra_const_vars: dict[VariableName, Expression] = const_vars if const_vars is not None else {}

    def as_async(self) -> "Statement":
        raise InternalCompilerException("Not implemented", self._src_info)

    def as_inline(self, inline_mapping: dict[str, str]) -> "Statement":
        raise InternalCompilerException("Not implemented", self._src_info)

    def check_tail_recursive(self, func_name: str) -> "Statement":
        raise InternalCompilerException("Not implemented", self._src_info)

    @property
    def global_init_text(self) -> str:
        # 子语句文本的收集必须是字节码循环（for/推导式）而非map/filter：经C层
        # 的回调在整条递归下降路径上一直占着C栈帧，每层语句块消耗数kB，上千层
        # 即耗尽CPython的C栈预算而抛RecursionError（见.ai_changes/0.1/213）
        parts: list[str] = []
        for stmt in self._stmts:
            text: Optional[str] = stmt.global_init_text
            if text is not None:
                parts.append(text)
        return "\n".join(parts)

    @property
    def head_text(self) -> Optional[str]:
        parts: list[str] = []
        for stmt in self._stmts:
            text: Optional[str] = stmt.head_text
            if text is not None:
                parts.append(text)
        return "\n".join(parts)

    @property
    def input_variables(self) -> set[VariableName]:
        raise InternalCompilerException("Not implemented", self._src_info)

    @property
    def used_variables(self) -> set[VariableName]:
        result: set[VariableName] = set()
        for stmt in self._stmts:
            result |= stmt.used_variables
        return result

    @property
    def declared_variables(self) -> set[VariableName]:
        result: set[VariableName] = set()
        for stmt in self._stmts:
            result |= stmt.declared_variables
        return result

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Statement":
        raise InternalCompilerException("Not implemented", self._src_info)

    def insert_finally_stmt(self, finally_stmt: "Statement") -> None:
        raise InternalCompilerException("Not implemented", self._src_info)

    def insert_tail_recursive_stmt(self, stmt: "Statement") -> None:
        # 与insert_finally_stmt一致：本容器只在优化阶段存在，尾递归检测发生在此之前
        raise InternalCompilerException("Not implemented", self._src_info)

    @property
    def is_finished(self) -> bool:
        return True

    @property
    def new_listeners(self) -> dict[VariableName, str]:
        raise InternalCompilerException("Not implemented", self._src_info)

    @property
    def new_variables(self) -> set[VariableName]:
        raise InternalCompilerException("Not implemented", self._src_info)

    @property
    def new_variables_ordered(self) -> list[VariableName]:
        result: list[VariableName] = []
        for stmt in self._stmts:
            result.extend(stmt.new_variables_ordered)
        return result

    def optimize(self) -> "Statement":
        raise InternalCompilerException("Not implemented", self._src_info)

    @property
    def outer_text(self) -> Optional[str]:
        parts: list[str] = []
        for stmt in self._stmts:
            text: Optional[str] = stmt.outer_text
            if text is not None:
                parts.append(text)
        return "\n".join(parts)

    @property
    def stmts(self) -> list[Statement]:
        """获取内部的语句列表。"""
        return self._stmts

    @property
    def text(self) -> str:
        parts: list[str] = []
        for stmt in self._stmts:
            parts.append(stmt.text)
        return "\n".join(parts)

    @property
    def variables_states(self) -> dict[VariableName, VariableState]:
        raise InternalCompilerException("Not implemented", self._src_info)

    def update_const_vars(self, const_vars: dict[VariableName, Expression]) -> dict[VariableName, Expression]:
        """更新所有子语句的常量变量映射（含被替换语句产生的映射）。"""
        const_vars.update(self._extra_const_vars)
        for stmt in self._stmts:
            const_vars = stmt.update_const_vars(const_vars)
        return const_vars

    @property
    def _inner_text(self) -> str:
        raise InternalCompilerException("Not implemented", self._src_info)


def _resolve_deferred_value_overloads(var_value: Optional[Expression],
                                      var_list: list[VariableName]) -> None:
    """按目标的声明类型解析值里的"重载名占位"与"方法取值"（赋值语句与声明语句共用）。

    见.ai_changes/0.1/45二.11与AssignStmt.resolve_deferred_value_overloads：值的
    表达式命令先于目标名入栈，解析`ov`时目标的声明类型还取不到，故值先建成
    占位；目标入栈后（赋值语句在ADD_VAR_NAME、声明语句在ADD_VAR）即可按目标的
    声明类型解析。解不出且目标都是**具体类型**时，_value()的"写出显式函数类型"
    建议不可满足（用户要么没写函数类型、要么写的类型没得选），按两种形状直接
    报出定向文案：
    - 目标无一是函数类型（`int32 x = ov;`）：报"目标不是函数类型"；
    - 目标是函数类型但没有任何重载与之相符（`(int64) -> (int32) f = ov;`，
      重载只有(int32)/(uint32)）：报"没有重载相符"。
    含泛型参数或为auto的目标不走本路径：模板体里T可能实例化成函数类型，auto的
    目标类型由值决定——两者的既有文案可操作。

    方法取值（`(int32) -> (int32) p = C.pick;`，见.ai_changes/0.1/46二.2(b)）与
    占位同一处境、同一解析时机：此处一并按目标声明类型选定重载，并把"该目标
    当前持有方法值"登记到Method-value登记表（见expression.record_method_value_vars
    与46二.9的关键字实参检查）；目标被赋成别的值时登记删除。
    """
    value: Optional[Expression] = var_value
    while isinstance(value, BracketsOp):
        # 括号只改变书写结合方式：`f = (ov);`与`f = ov;`同一语义
        value = value.inner_expression
    if isinstance(value, AttrOp):
        # 方法取值：按各目标的声明类型选定重载（不适用时不落定，由取用点报出）
        for var in var_list:
            if value.resolve_method_value_by_declared_type(var.type):
                break
        selected: Optional[tuple] = value.resolved_method_value()
        if selected is not None:
            record_method_value_vars(var_list, selected[0], selected[1])
        else:
            clear_method_value_vars(var_list)
        return
    # 值不是方法取值（占位、普通表达式等）：目标不再持有方法值
    clear_method_value_vars(var_list)
    if not isinstance(value, DeferredOverloadRef):
        return
    for var in var_list:
        func: Optional[symbol_module.FunctionName] = value.match_declared_type(var.type)
        if func is not None:
            value.resolve_to(func)
            return
    if len(var_list) > 0 and all(
            type_is_fully_concrete(var.type) for var in var_list):
        if all(not isinstance(var.type, (FunctionTypeName, AutoTypeName))
               for var in var_list):
            value.report_non_function_target(var_list[0].type)
        elif all(isinstance(var.type, FunctionTypeName) for var in var_list):
            value.report_unmatched_function_target(var_list[0].type)


class DeclStmt(Statement):
    """变量声明语句。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable,
                 namespace: list[NamespaceName], in_nested_scope: bool = False,
                 function_scope_names: Optional[FunctionScopeNames] = None) -> None:
        """
        初始化变量声明语句。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param var_states: 变量状态表。
        :param namespace: 命名空间路径。
        :param in_nested_scope: 本声明是否位于函数体内的嵌套块中（见add_var）。
        :param function_scope_names: 所属函数的局部变量名登记表（见FunctionScopeNames）；
            不在函数内（模块级）时为None。
        """
        super().__init__(src_info, symbol_table, var_states)
        self._var_value: Optional[Expression] = None
        self._var: list[VariableName] = []
        self._namespace: list[NamespaceName] = namespace
        self._is_finished: bool = False
        self._const_vars: dict[VariableName, Expression] = {}
        self._in_nested_scope: bool = in_nested_scope
        self._function_scope_names: Optional[FunctionScopeNames] = function_scope_names
        # 本声明是否为编译器生成的解包语句（set_vars_with_known_type，见该方法）：
        # 其变量不是源码里的数据声明（异步实参/返回值按被调方签名解包，T=void
        # 的泛型实例会解包出空元组），另行处理
        self._compiler_generated_decl: bool = False
        # 初值是"没有返回值的调用"、而目标能容纳空元组（`() x = nov();`）：
        # 调用按语句执行（不设返回值目标），目标写入NULL（267.txt二.1答复(c)）
        self._void_call_to_slot: bool = False

    def add_var(self, var_name: str, var_type_ref: TypeRef, is_global: bool) -> None:
        """添加一个变量声明。

        嵌套块内声明的局部变量在C层改为唯一名（`<源码名>$<序号>`）。原因有二：
        其一，源码`{}`块声明的变量其C声明由本块输出，而本块的`do { ... }
        while(0)`只是块内第一条语句（声明在它之前），兄弟块的同名声明因而落在
        同一个C作用域上而重定义；其二，块内的"最后一次使用/声明后从未读取"的
        释放逻辑按变量的C名生成释放语句，函数体作用域上的提升（见
        TempHoistContext）若遇到同名声明也会冲突。此外赋值状态表与符号表按
        名称判等，兄弟块中的同名声明会被误判为"已经声明/已经赋值"而报错。
        唯一名使"块内可见"的作用域语义得以成立（见.ai_changes/0.1/197二.3）。

        改名发生在登记状态表与符号表之前：两处都以变量对象为键，改名后各处
        引用到的是同一个对象，C名因此处处一致，而符号表仍按源码名查找
        （与丢弃变量的改名同理，见is_discard）。

        唯一名接在**C名**之后（即`<C名>$<序号>`）而不是源码名之后：名字撞C关键字
        时LocalVariableName已把C名改成`<源码名>$c`（见mangle_c_keyword与开发疑问
        记录209二.7、210H五.1），故结果是`register$c$$$_3`。这样"撞C关键字的局部
        变量在cpart里一律写带`$c`的C名"这一条规则同时覆盖函数体直接声明与嵌套块
        内声明两种位置（见CStmt.c_part_name_mapping）；非关键字名的C名就是源码名，
        唯一名与改前逐字节相同（见.ai_changes/0.1/211二.3）。
        """
        declared_type: TypeName = var_type_ref.return_type
        # 第268轮起空元组（`()`与写出的`unit`；第279轮前写作void）是普通的
        # 数据变量类型；"没有返回值"的调用由finish按
        # 被调方声明的返回值个数单独处理（见is_void_call_expression与267.txt二.1
        # 答复(c)）。
        if not is_global:
            if self._function_scope_names is not None:
                # 函数体作用域与代码块作用域之间不得有同名局部变量（见
                # FunctionScopeNames与.ai_changes/0.1/199二.7）
                self._function_scope_names.declare(var_name, self._src_info, self._in_nested_scope)
            var = LocalVariableName(self._src_info, var_name, declared_type)
            if self._in_nested_scope and var_name != "_":
                var.rename(f"{var.name}${self._symbol_table.get_counter()}")
        else:
            var = GlobalVariableName(self._src_info, self._namespace, var_name, declared_type)
        self._var.append(var)
        if var_name != "_":
            # 丢弃变量不登记到符号表中，允许在同一作用域内多次声明
            self._var_states.set_declared([var], self._src_info)
            self._symbol_table.add(var, var_name, None)
        else:
            # 丢弃变量的C名称需要唯一，避免同一作用域内多次声明冲突
            var.rename("$_discard$" + str(self._symbol_table.get_counter()))
            # 标记为丢弃变量：其值无人读取，不参与释放逻辑（见VariableName.is_discard）
            var._is_discard = True

    def resolve_deferred_value_overloads(self) -> None:
        """按声明目标的类型解析初始值里的"重载名占位"（见.ai_changes/0.1/45二.11）。

        声明处写出的**函数类型**由前端提前登记、在初始值处即解析（SET_DECL_FUNC_TYPE，
        见compiler_vm.__make_variable_ref），走不到这里；其余声明（`int32 x = ov;`）
        此刻目标已入栈（ADD_VAR，见compiler_vm.__call_add_var），与赋值语句同一
        口径解析或报出定向文案（见模块级_resolve_deferred_value_overloads）。
        """
        _resolve_deferred_value_overloads(self._var_value, self._var)

    def as_async(self) -> "Statement":
        for var in self._var:
            if var.is_unsafe_managed:
                # 对unsafe变量的写操作强制串行化（0.1要求）：
                # 该语句退化为同步执行，不做异步转换。
                # 判据用is_unsafe_managed而不是原先只看`is_unsafe`属性：
                # 成员赋值的目标（`this.unsafe成员 = 值;`）是LocalVariableName，
                # 其标记是`_is_unsafe`（见.ai_changes/0.1/244五·27）
                return self
        if _calls_unsafe_class_method(self._var_value):
            # 被调方法的声明类是wrapper/unsafe类（`async c.bump(1);`）：该调用
            # 可以写`this`的unsafe成员，同一原因退化为同步（见
            # _calls_unsafe_class_method与.ai_changes/0.1/244二.1的答复(b)）
            return self
        new_stmt = super().as_async()
        if self._var_value is not None:
            new_stmt._var_value = self._var_value.as_async()
            # 异步调用的逐成员转换推迟到等待点（见_defer_async_tuple_conversion
            # 与.ai_changes/0.1/256二.2(a)）
            new_stmt._var_value = _defer_async_tuple_conversion(
                new_stmt._var_value, new_stmt._var)
            self._var_states.set_async_assigned(self._var, self._src_info)
        return new_stmt

    def as_inline(self, inline_mapping: dict[str, str]) -> "Statement":
        new_stmt = copy(self)
        # 复合值等待快照的变量名按语句缓存；内联副本的目标变量已改名，副本
        # 必须取新名字（同一作用域里内联两次时同名会重定义）
        new_stmt._async_snapshot_names = None
        if self._var_value is not None:
            new_stmt._var_value = self._var_value.as_inline(inline_mapping)
            new_stmt._inline_mapping.update(new_stmt._var_value.inline_mapping)
        for i, var in enumerate(self._var):
            new_stmt._inline_mapping[var.name] = self._symbol_table.get_counter()
            new_stmt._var[i].rename(new_stmt.inline_mapping[var.name])
        return new_stmt

    def check_tail_recursive(self, func_name: str) -> "Statement":
        if isinstance(self._var_value, CallOp):
            new_stmt = copy(self)
            new_stmt._var_value = self._var_value.check_tail_recursive(func_name)
            if not _tco_targets_transfer_return_values(new_stmt._var_value, new_stmt._var):
                # 多返回值自调用：目标不是（或未按声明顺序对应）本函数的返回槽位
                # ——回跳会丢掉本次调用的返回值，不采用转换结果、保持普通递归
                # （见.ai_changes/0.1/240）
                return self
            new_stmt._tail_recursive_mark = new_stmt._var_value.tail_recursive_mark
            return new_stmt
        return self

    @property
    def global_init_text(self) -> str:
        result = super().global_init_text
        return result + "\n" + self._var_value.global_init_text if \
            self._var_value is not None and self._var_value.global_init_text is not None else result

    def finish(self) -> None:
        """完成变量声明，进行类型检查和收包处理。"""
        self._is_finished = True
        # 声明即初始化：把此处仍为“已声明”的变量登记为“已赋值”，
        # 使嵌套块内对已初始化变量的赋值能被重复赋值检查拒绝。
        # 前端命令顺序为SET_VAR_VALUE先于ADD_VAR，set_var_value被调用时
        # _var尚为空，无法在那里登记（见.ai_changes/0.1/104）
        if self._var_value is not None:
            to_assign: list[VariableName] = list(filter(
                lambda var: var.raw_name != "_" and var in self._var_states and
                self._var_states[var] == VariableState.DECLARED, self._var))
            if self._is_async:
                self._var_states.set_async_assigned(to_assign, self._src_info)
            else:
                self._var_states.set_assigned(to_assign, self._src_info)
        if self._var_value is None:
            return
        # 字典/集合字面量按声明类型展开为工厂+链式put/add（0.2字面量）：
        # 替换须在下面的return_type读取与类型检查之前完成，类型检查面对的
        # 是展开后的调用链表达式。多目标解包没有dict/set目标，不做下推
        # （字面量随后按普通类型检查报错）。
        if len(self._var) == 1:
            expanded_brace: Optional[Expression] = \
                infer_brace_literal_type(self._var_value, self._var[0].type)
            if expanded_brace is not None:
                self._var_value = expanded_brace
        expr_type = self._var_value.return_type
        if isinstance(expr_type, TupleTypeName) and len(expr_type.types) == 0 \
                and is_void_call_expression(self._var_value):
            # 267.txt二.1答复(c)：数据槽也允许没有返回值的调用——把调用当语句
            # 执行、槽位写NULL（`() x = nov();`合法）。只有**单目标且目标能容纳
            # 空元组**（显式`()`/`unit`，或auto按值推断为`()`）才走这条路径；
            # `int32 x = nov();`与多目标解包仍拒绝。
            if not _empty_tuple_accepts_void_call(self._var):
                raise CompilerException(
                    "Can not initialize a variable with a call that returns no values (unit): "
                    "the call has no value to store (write the call as a statement instead, "
                    "or declare the variable with type '()').",
                    self._src_info)
            # 目标能容纳空元组：调用按语句执行（不设返回值目标），槽位写NULL
            self._void_call_to_slot = True
        if isinstance(expr_type, TupleTypeName) and len(expr_type.types) == 0 \
                and len(self._var) == 1 and isinstance(self._var[0].type, ArrayTypeName):
            # 267.txt二.8：`()[] xs = ();`——空元组值不是数组，补`*`也不能修正。
            raise _empty_tuple_to_array_error(self._src_info)
        var_names_num: int = len(self._var)
        if var_names_num > 1 and self._var_value is not None and not isinstance(self._var_value, UnpackExpr):
            # 显式解包标记（`*f()`）已经是UnpackExpr：不再套一层（见.ai_changes/0.1/202二.6(e)）
            self._var_value = UnpackExpr(self._src_info, self._symbol_table, self._var_value)
        for i, var in enumerate(self._var):
            if var.type.name == "auto":
                if self._var_value is None:
                    raise CompilerException("Can not infer variable type.", self._src_info)
                expr_type = self._var_value.return_type
                if isinstance(expr_type, TupleTypeName):
                    if var_names_num == 1 and not isinstance(self._var_value, UnpackExpr):
                        # 单个auto目标、值为元组：目标是**整个元组**（`auto t = two();`
                        # 等价于`(int32, string) t = two();`，见.ai_changes/0.1/240二.2）。
                        # 改前按位置取第0个成员（t推断为int32），随后个数检查报
                        # "Too few targets for unpacking"，而显式写出元组类型可用。
                        # 元组字面量例外：`auto tup = (1, "a");`分辨不出用户要整个
                        # 元组还是解包，给出"写成显式元组类型"的定向文案（见
                        # auto_tuple_literal_error）；带`*`的显式解包（UnpackExpr）
                        # 也不在此列，仍由下面的个数检查报出
                        if isinstance(self._var_value, TupleRef):
                            raise auto_tuple_literal_error(
                                self._var_value, self._symbol_table, self._src_info)
                        self._var[i].resolve_auto_type(expr_type)
                    elif i < len(expr_type.types):
                        # 目标与返回值按位置一一对应（`auto a, auto b = two();`
                        # 与已声明类型的多目标同一口径，见.ai_changes/0.1/239二.11：
                        # 改前末个auto目标恒按"剩余返回值构成的元组"推断——
                        # 最后一个目标数恰好等于返回值个数时得到`(T,)`而不是T，
                        # 解包检查随即报`T (param N) cannot be assigned to (T).`）
                        self._var[i].resolve_auto_type(expr_type.types[i])
                    else:
                        # 目标多于返回值：末个auto目标按"剩余返回值构成的元组"推断
                        # （随后由个数检查报"Too many variables for unpacking"）
                        self._var[i].resolve_auto_type(
                            TupleTypeName(self._src_info, expr_type.types[i:]))
                else:
                    if var_names_num > 1:
                        raise CompilerException("Too many variables for unpacking.", self._src_info)
                    if has_untyped_empty_array_literal(self._var_value):
                        # 空数组字面量作auto的初值：没有目标类型可下推，元素类型
                        # 无法确定（见.ai_changes/0.1/265二.10与
                        # auto_empty_array_literal_error）
                        raise auto_empty_array_literal_error(self._src_info)
                    self._var[i].resolve_auto_type(expr_type)
            else:
                if not isinstance(var.type, (FunctionTypeName, TupleTypeName, GenericArgument)) and \
                        (var.type.name, None) not in self._symbol_table:
                    # 函数类型与元组类型为匿名组合类型，无需注册为符号；
                    # 泛型参数在实例化时替换为具体类型
                    raise CompilerException(
                        f"{symbol_module.display_type_name(var.type, self._symbol_table)} is not defined.",
                        self._src_info)
        if self._void_call_to_slot:
            # 空元组/void调用按语句执行、目标置NULL；它不是有0个成员的元组值，
            # 不应再进入正常解包与赋值转换路径。GenericArgument在实例化时复核。
            return
        # auto 推断出的空元组**不再**按"void作数据变量类型"复查（第267轮，
        # 见.ai_changes/0.1/267二.7）：那一条判据的判据是**书写来源**（写出的void
        # 才拒绝，`()`可以），而auto没有书写类型——它推断的是**值**的类型。
        # `auto x = nov();`这类"没有值可存"的形状由finish开头按值判据
        # （is_void_call_expression）拦下；其余空元组值（元组成员`t[0]`、
        # `()`字面量、三目、泛型返回槽`make::<void>()`）都是真正的值槽，
        # 与`() x = ...`同一口径（改前按推断出的类型标记复查，`auto x =
        # t[0]`在t的成员写作void时被误拒，而写作`()`时通过——同一形状因
        # 书写而异，见探针p42/p43/p47）。
        # 编译器生成的解包声明（异步实参/返回值）同样不在此列：泛型实例T=void时
        # 其形参/返回槽就是空元组，那是"作为泛型参数"的合法用法
        # （见set_vars_with_known_type与70二.2的答复）。
        # 单目标且目标类型就是这个元组类型：整体赋值（把元组值写入元组类型的
        # 目标），而不是按返回值解包。原先这种写法一律走解包分支，目标个数（1）
        # 少于"返回值个数"（元素个数）而报"目标个数少于返回值个数"
        # （见.ai_changes/0.1/202二.6(e)与manual"返回值位置支持元组类型"）。
        # 判定放在auto解析**之后**：`auto t = two();`的目标类型此时才成为元组
        # 类型，整体赋值路径据此生效（见.ai_changes/0.1/240二.2）
        whole_tuple: bool = _is_whole_tuple_assign(self._var, expr_type, self._symbol_table,
                                                   self._var_value)
        if isinstance(expr_type, TupleTypeName) and not whole_tuple:
            if len(self._var) == 1 and not isinstance(self._var[0].type, TupleTypeName) and \
                    not isinstance(self._var_value, UnpackExpr):
                # 单目标且目标不是元组类型、值是一个元组值而无`*`标记
                # （`int x = (5,);`）：原先不经过解包表达式，成员被直接当作目标的值，
                # 生成的C是"把元组指针赋给基本类型"。目标本身是元组类型时（个数不符）
                # 由下面的个数/类型检查报出，不在此列
                # （见219后续缺陷2与explicit_unpack_required_error）
                unpack_error = explicit_unpack_required_error(
                    self._var_value, self._symbol_table, self._src_info)
                if unpack_error is not None:
                    raise unpack_error
            if len(self._var) == 1 and isinstance(self._var[0].type, TupleTypeName) and \
                    len(self._var[0].type.types) == len(expr_type.types) and \
                    not isinstance(self._var_value, UnpackExpr):
                # 单目标、目标是元组类型、成员个数与值一致：这是"整体赋值"的一次
                # 尝试（能整体赋值时已由_is_whole_tuple_assign走整体路径）。
                # 元组字面量按成员逐个报出签名不符的成员（见.ai_changes/0.1/46二.7(e)
                # 与TupleRef.check_member_assignability）；其余值按整体类型报出。
                # 原先一律落到下面的个数检查、报"目标个数少于返回值个数"，用户
                # 看不出是成员类型不符（见neg_one_tuple_arity：个数不同仍按原样报）。
                # 解包表达式（`r = (x,)`这类已按目标解开的形状，见one_tuple模板）
                # 不在此列：它的return_type是**按目标**给出的类型元组（第i个成员
                # 就是第i个目标的类型），不是值的整体类型，拿它与目标元组类型比
                # 整体可转换性会误报（`((int32)) cannot be assigned to (int32).`）；
                # 其成员类型由下面的逐个解包检查负责。
                if isinstance(self._var_value, TupleRef):
                    self._var_value.check_member_assignability(self._var[0].type.types)
                _check_assignable_type(expr_type, self._var[0].type, self._var,
                                       self._symbol_table, self._src_info)
            if len(self._var) > len(expr_type.types):
                raise CompilerException("Too many variables for unpacking.", self._src_info)
            elif len(self._var) == len(expr_type.types):
                type_list: list[TypeName] = list(map(lambda var: var.type, self._var))
                for i, (t0, t1) in enumerate(zip(type_list, expr_type.types)):
                    # 类型含泛型参数时本检查推迟到实例化之后（见_check_assignable_type）
                    _check_assignable_type(t1, t0, self._var, self._symbol_table,
                                           self._src_info, i, expr_type)
                    if needs_array_conversion(t1, t0):
                        # 解包处的数组元素类型不同：各目标由元组成员直接写入，没有
                        # 插入转换的位置，按错误元素类型解释同一块内存会读到缓冲之外，
                        # 故显式报出（见.ai_changes/0.1/158）
                        raise CompilerException(
                            f"Array element type conversion is not supported when unpacking a tuple: "
                            f"{symbol_module.display_type_name(t1, self._symbol_table)} (param {i}) to "
                            f"{symbol_module.display_type_name(t0, self._symbol_table)}.", self._src_info)
            else:
                # 目标数少于返回值数即尾部解包：暂不支持（见.ai_changes/0.1/147、150）。
                # 原先此处要求最后一个目标的类型为"剩余返回值构成的元组"，而元组
                # 类型的局部变量无法声明，故该形式一律报出"元组不能赋给…"的间接
                # 错误；现直接给出尾部解包不受支持的说明与计划中的显式标记形式
                raise too_few_unpack_targets_error(
                    len(expr_type.types), len(self._var), self._src_info)
        else:
            if len(self._var) == 0:
                # 赋值号左边没有任何目标（`= x;`、`= 1;`，见.ai_changes/0.1/223五H5）：
                # 前端把它当作"没有名字的声明"放行，原先在这里读self._var[0]
                # 抛IndexError（Python回溯、无位置、无[ERROR]行）
                raise CompilerException(
                    'Assignment requires a variable name on the left of "=".', self._src_info)
            if len(self._var) > 1:
                raise CompilerException("Too many variables for unpacking.", self._src_info)
            # 数组字面量按声明类型的元素类型构造（推断可能改变字面量类型，
            # 须在类型检查之前进行，见.ai_changes/0.1/155）
            infer_array_literal_element_type(self._var_value, self._var[0].type)
            # 元素类型不同的数组值按目标元素类型逐个转换（见.ai_changes/0.1/158）；
            # 同样须在类型检查之前进行，使转换后的类型参与检查
            self._var_value = convert_array_value(self._var_value, self._var[0].type, self._symbol_table)
            expr_type = self._var_value.return_type
            if self._var[0].type.name != "auto":
                # 报错文案与类型含泛型参数时的推迟见_check_assignable_type
                _check_assignable_type(expr_type, self._var[0].type, self._var,
                                       self._symbol_table, self._src_info)

    def _prepare_value_returns(self) -> None:
        """在获取head_text之前设置返回值目标（与_inner_text一致）。"""
        if self._var_value is not None and len(self._var) > 0 and \
                isinstance(self._var_value, (CallOp, UnpackExpr)) and \
                not _is_multi_return_value_assign(self._var, self._var_value) and \
                not self._void_call_to_slot:
            # 与_inner_text一致：先设置返回值目标，
            # 使head_text包含调用/解包产生的临时变量声明。
            # 多返回值调用的元组值目标（见_is_multi_return_value_assign）不设置：
            # 那种形状下调用按值构造元组（head_text含返回槽位与元组的声明，
            # 由_ensure_lazy_ret建立），目标不是返回槽位。
            # 没有返回值的调用（`() x = nov();`）同样不设置：被调方没有返回槽位，
            # 设置目标会让调用多传一个不存在的实参（267.txt二.1答复(c)）
            self._var_value.set_returns(self._var)

    @property
    def value_head_text(self) -> str:
        """获取初值表达式所需的临时变量声明文本（不含各变量自身的声明）。

        模块级（全局）变量的声明已移到文件作用域（见.ai_changes/0.1/167），
        __global__中只保留这部分临时变量声明与赋值语句。
        """
        self._prepare_value_returns()
        results: str = ""
        if self._var_value is not None and self._var_value.head_text is not None:
            results += "\n" + self._var_value.head_text
        if isinstance(self._var_value, UnpackExpr):
            # 元组解包：解包链的head_text不包含被解包元组的临时变量声明，补上
            to_unpack = getattr(self._var_value, "_to_unpack", None)
            while isinstance(to_unpack, UnpackExpr):
                to_unpack = getattr(to_unpack, "_to_unpack", None)
            if isinstance(to_unpack, TupleRef) and to_unpack.head_text is not None:
                results += "\n" + to_unpack.head_text
        if results.strip() == "":
            return ""
        return self._indent_text(results)

    @property
    def head_text(self) -> Optional[str]:
        self._prepare_value_returns()
        results = "\n".join(map(
            lambda var: var.declaration_text if not isinstance(var.type, GenericArgument) else "",
            self._var
        ))
        results = "\n".join(filter(lambda x: x.strip() != "", results.split("\n")))
        if self._var_value is not None and self._var_value.head_text is not None:
            results += "\n" + self._var_value.head_text
        if isinstance(self._var_value, UnpackExpr):
            # 元组解包：解包链的head_text不包含被解包元组的临时变量声明，补上
            to_unpack = getattr(self._var_value, "_to_unpack", None)
            while isinstance(to_unpack, UnpackExpr):
                to_unpack = getattr(to_unpack, "_to_unpack", None)
            if isinstance(to_unpack, TupleRef) and to_unpack.head_text is not None:
                results += "\n" + to_unpack.head_text
        return self._indent_text(results)

    @property
    def input_variables(self) -> set[VariableName]:
        return self._var_value.used_variables if self._var_value is not None else set()

    @property
    def declared_variables(self) -> set[VariableName]:
        return set(self._var)

    def insert_finally_stmt(self, finally_stmt: "Statement") -> None:
        pass

    def insert_tail_recursive_stmt(self, stmt: "Statement") -> None:
        # 声明语句可以是尾递归回跳所在（`int t = f(n-1);`，见.ai_changes/0.1/221）
        self._register_tco_pre_jump_stmt(stmt)

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Statement":
        new_stmt = copy(self)
        # 无初值的声明（`int64 v;`）没有_var_value：必须判空，否则泛型体内的
        # 每一条这类声明都会以AttributeError: 'NoneType' object has no attribute
        # 'instantiation'崩掉编译器（见.ai_changes/0.1/216）
        new_stmt._var_value = self._var_value.instantiation(type_args) \
            if self._var_value is not None else None
        new_stmt._var = list(map(lambda var: var.instantiation(var.name, type_args), self._var))
        # 回跳前的附加语句同样实例化：它们持有catch变量（泛型实例的C名与模板不同），
        # 不实例化会把模板的变量名输出到实例里（见.ai_changes/0.1/221）
        new_stmt._tco_pre_jump_stmts = [
            s.instantiation(type_args) for s in self._tco_pre_jump_stmts]
        # 同步值的整元组赋值：模板上因含泛型参数没有包上的逐成员转换在此补上
        # （见.ai_changes/0.1/257五·D2与_convert_instantiated_whole_tuple）
        new_stmt._var_value = _convert_instantiated_whole_tuple(
            new_stmt._var_value, new_stmt._var, new_stmt._symbol_table)
        if new_stmt._void_call_to_slot and not _empty_tuple_accepts_void_call(new_stmt._var):
            # 模板期的GenericArgument只能延迟判定；特化为非空类型时，空元组/
            # void调用没有可写入的值，必须在这里拒绝（.ai_changes/0.1/271五·D1）。
            raise CompilerException(
                "Can not initialize a variable with a call that returns no values (unit): "
                "the call has no value to store (write the call as a statement instead, "
                "or declare the variable with type '()').",
                new_stmt._src_info)
        # 模板上因类型含泛型参数而跳过的初值类型检查在此按具体类型补做
        # （见.ai_changes/0.1/222二.1与_recheck_assignable_types）
        if not new_stmt._void_call_to_slot:
            _recheck_assignable_types(new_stmt._var, new_stmt._var_value,
                                      new_stmt._symbol_table, new_stmt._src_info)
        return new_stmt

    @property
    def is_finished(self) -> bool:
        return self._is_finished

    @property
    def new_listeners(self) -> dict[VariableName, str]:
        if self._var_value is not None and self._var_value.listener_name is not None:
            return dict(map(lambda var: (var, self._var_value.listener_name), self._var))
        return {}

    @property
    def restore_listeners(self) -> dict[str, list[str]]:
        if self._var_value is None or self._var_value.listener_name is None:
            return {}
        if isinstance(self._var_value, (CallOp, UnpackExpr)) and len(self._var) > 0 \
                and not self._void_call_to_slot:
            # 与head_text/_inner_text一致：先设置返回值目标，
            # 使restore_text能按目标变量定位返回元组中的下标。
            # 没有返回值的调用（`() x = nov();`）不设置返回值目标
            self._var_value.set_returns(self._var)
        restores: list[str] = list(filter(
            lambda x: x is not None, map(lambda var: self._var_value.restore_text(var), self._var)))
        if len(restores) == 0:
            return {}
        if self._var_value.restore_scope_needed:
            # 成员转换短路的快照声明随取回代码输出到多个等待点（正常/退出/清理），
            # 各点同一C作用域，整段自带花括号成域（见Expression.restore_scope_needed
            # 与233.txt二.1）
            restores = ["{"] + restores + ["}"]
        return {self._var_value.listener_name: restores}

    @property
    def release_listeners(self) -> dict[str, list[str]]:
        """异步调用的实参/返回元组在等待之后的释放（与返回值复制分开，见
        Statement.release_listeners与.ai_changes/0.1/251二.3）。"""
        if self._var_value is None or self._var_value.listener_name is None:
            return {}
        # 异步调用的实参元组/返回元组在等待之后释放（见.ai_changes/0.1/192）
        deferred_release: Optional[str] = self._var_value.deferred_release_text
        if deferred_release is None or deferred_release.strip() == "":
            return {}
        return {self._var_value.listener_name: [deferred_release]}

    @property
    def restore_target_variables(self) -> list[VariableName]:
        """获取"返回值复制"（见restore_listeners）写入的目标变量。

        与restore_listeners一致：先设置返回值目标，再逐个判定是否有取回代码
        （返回值目标的类型尚未实例化时取回文本为空，见.ai_changes/0.1/194）。
        这些变量的声明须提升到函数体作用域，尾递归函数的循环回跳清理才能
        输出这些复制（见TempHoistContext与.ai_changes/0.1/199一.6）。
        """
        if self._var_value is None or self._var_value.listener_name is None:
            return []
        if isinstance(self._var_value, (CallOp, UnpackExpr)) and len(self._var) > 0 \
                and not self._void_call_to_slot:
            self._var_value.set_returns(self._var)
        return list(filter(
            lambda var: self._var_value.restore_text(var) is not None, self._var))

    @property
    def new_variables(self) -> set[VariableName]:
        return set(self._var)

    @property
    def new_variables_ordered(self) -> list[VariableName]:
        """按声明顺序获取本语句新增的变量（见.ai_changes/0.1/115）。"""
        return list(self._var)

    @property
    def value_expression(self) -> Optional[Expression]:
        """获取本语句携带的值表达式（无则为None，供函数级清理收集变量用）。"""
        return self._var_value

    def optimize(self, foldable: Optional[set[VariableName]] = None) -> "Statement":
        """
        :param foldable: 允许被常量折叠移除声明语句的变量集合（本块内定义的变量）。
        为None时不做限制。
        """
        if self._var_value is not None:
            self._var_value = self._var_value.optimize()
            if self._var_value.is_const and len(self._var) == 1 and not self._is_const_def:
                if not self._foldable_target(self._var[0], foldable):
                    # 本块外可见的变量（模块级变量、对象成员、被闭包捕获者、外层变量）
                    # 既不删除声明语句（见.ai_changes/0.1/195），也不登记常量：
                    # 登记会使本块后续对该变量的读取被替换成这个常量，而中间的调用
                    # 可能修改它，程序静默给出错值（见.ai_changes/0.1/204五）
                    return self
                self._const_vars[self._var[0]] = _const_var_value(
                    self._symbol_table, self._var[0], self._var_value)
                return _StmtList(self._src_info, self._symbol_table, self._var_states, [], self._const_vars)
        if isinstance(self._var_value, UnpackExpr):
            to_unpack = self._var_value.to_unpack
            if len(self._var) == 1 and \
                    to_unpack.return_type.convertible_to(self._var[0].type, self._symbol_table.symbols):
                # 单目标**整体赋值**（`(int, int) x = *f();`：目标类型就是这个元组
                # 类型）：退化为整体赋值，不生成逐成员解包。目标不是元组类型时
                # （`int a = *one();`：把一个一元组的唯一成员解包到目标）必须保留
                # 解包表达式——type check（见DeclStmt的finish）已按"成员个数与
                # 目标个数相同"接受该写法，此处若照样退化，渲染出的是"把元组指针
                # 赋给基本类型"的C代码（C阶段报incompatible pointer to integer）
                result = DeclStmt(self._src_info, self._symbol_table, self._var_states, self._namespace)
                result.set_var_value(to_unpack)
                result._add_var_object(self._var[0])
                # 同上：类型已在原语句的finish中校验
                result._is_finished = True
                return result
            if isinstance(to_unpack, TupleRef) and not self._is_const_def:
                # 逐目标按需建立解包声明语句：被常量折叠的目标不占用语句，故不能
                # 预先按"目标数"或"目标数 - 元组元素数"分配——前者会留下未被使用、
                # 也从未finish的语句（渲染时报"Declaration is not finished."），
                # 后者在元素数等于目标数时得到空表，写入末一个目标时以IndexError
                # 失败（如`int x, string _ = *(1, "s");`，见.ai_changes/0.1/202二.6(e)）
                results: list[DeclStmt] = []

                def _new_result() -> DeclStmt:
                    """建立一个解包声明语句并加入结果列表。

                    新语句的目标类型与值的类型在原语句的finish中已校验过，
                    故直接标记为已完成（渲染前不再走一遍finish）。
                    """
                    new_result: DeclStmt = DeclStmt(
                        self._src_info, self._symbol_table, self._var_states, self._namespace)
                    new_result._is_finished = True
                    results.append(new_result)
                    return new_result

                expr_count: int = 0
                for i, var in enumerate(self._var[:-1]):
                    var_tuple_length: int = -1
                    if isinstance(self._var[i].type, TupleTypeName):
                        var_tuple_length = len(self._var[i].type.types)
                    if to_unpack[i].is_const and not self._is_const_def \
                            and self._foldable_target(self._var[i], foldable):
                        if var_tuple_length == -1:
                            self._const_vars[self._var[i]] = _const_var_value(
                                self._symbol_table, self._var[i], to_unpack[expr_count])
                            expr_count += 1
                        else:
                            self._const_vars[self._var[i]] = to_unpack[expr_count:expr_count + var_tuple_length]
                            expr_count += var_tuple_length
                        continue
                    result = _new_result()
                    if var_tuple_length == -1:
                        result.set_var_value(to_unpack[expr_count])
                        expr_count += 1
                    else:
                        result.set_var_value(to_unpack[expr_count + var_tuple_length])
                        expr_count += var_tuple_length
                    result._add_var_object(self._var[i])
                if len(self._var) == len(to_unpack) and to_unpack[-1].is_const \
                        and not self._is_const_def \
                        and self._foldable_target(self._var[-1], foldable):
                    self._const_vars[self._var[-1]] = _const_var_value(
                        self._symbol_table, self._var[-1], to_unpack[-1])
                else:
                    result = _new_result()
                    result.set_var_value(to_unpack[-1] if len(self._var) == len(to_unpack)
                                         else to_unpack[len(self._var):])
                    result._add_var_object(self._var[-1])
                return _StmtList(self._src_info, self._symbol_table, self._var_states, results, self._const_vars)
        return self

    @property
    def outer_text(self) -> Optional[str]:
        if not self._is_finished:
            raise CompilerException("Declaration is not finished.", self._src_info)
        if self._var_value is not None:
            return "\n".join(filter(lambda x: x is not None, [super().outer_text, self._var_value.outer_text]))
        return super().outer_text

    @property
    def has_initial_value(self) -> bool:
        """获取这一声明是否带有初值表达式。"""
        return self._var_value is not None

    def set_var_value(self, var_value: Expression) -> None:
        """设置变量的初始值表达式。"""
        var_value.validate()
        self._var_value = var_value
        self._var_states.set_assigned(self._var, self._src_info)

    def set_vars_with_known_type(self, var_name_list: list[str], var_type_name_list: list[TypeName],
                                 is_global_list: list[bool]):
        """使用已知类型设置声明的变量列表。"""
        if not len(var_name_list) == len(var_type_name_list) or not len(var_type_name_list) == len(is_global_list):
            raise CompilerException("Invalid variable declaration.", self._src_info)
        self._compiler_generated_decl = True
        var_names_num: int = len(var_name_list)
        if var_names_num > 1 and self._var_value is not None:
            self._var_value = UnpackExpr(self._src_info, self._symbol_table, self._var_value)
        for i, (var_name, var_type, is_global) in enumerate(zip(var_name_list, var_type_name_list, is_global_list)):
            if is_global:
                self._var.append(GlobalVariableName(self._src_info, self._namespace, var_name, var_type))
            else:
                self._var.append(LocalVariableName(self._src_info, var_name, var_type))

    def substitute(self, const_vars: dict[VariableName, Expression]) -> "Statement":
        if self._var_value is not None:
            self._var_value = self._var_value.substitute(const_vars)
        return self

    def update_const_vars(self, const_vars: dict[VariableName, Expression]) -> dict[VariableName, Expression]:
        const_vars.update(self._const_vars)
        return const_vars

    @property
    def variables_states(self) -> dict[VariableName, VariableState]:
        if self._var_value is not None:
            if not self._is_async:
                state = VariableState.ASSIGNED
            else:
                state = VariableState.ASYNC_ASSIGNED
        else:
            state = VariableState.DECLARED
        return dict(map(lambda var: (var, state), self._var))

    @property
    def var_types(self) -> TypeName:
        """获取声明的变量类型。"""
        if not self._is_finished:
            raise InternalCompilerException("Statement is not finished.", self._src_info)
        if len(self._var) > 1:
            return TupleTypeName(self._src_info, list(map(lambda var: var.type, self._var)))
        return self._var[0].type

    def _add_var_object(self, var: VariableName) -> None:
        """添加变量对象到内部列表。"""
        self._var.append(var)

    @property
    def _inner_text(self) -> str:
        self._push_tco_pre_jump_stmts()
        if len(self._var) == 0:
            return ""
        if self._var_value is not None:
            if len(self._var) == 1:
                # 单变量声明：构造值表达式后直接赋值（函数调用已通过返回指针形参直接写入）
                #
                # 多返回值调用的元组值目标（见_is_multi_return_value_assign）例外：
                # 目标不是返回槽位（目标只有一个元组指针，而被调方按N个返回指针写），
                # 调用按值构造元组、此处按普通值赋给目标（含retain）
                multi_return_value: bool = _is_multi_return_value_assign(self._var, self._var_value)
                if isinstance(self._var_value, (CallOp, UnpackExpr)) and not multi_return_value \
                        and not self._void_call_to_slot:
                    self._var_value.set_returns(self._var)
                # 复合值内部的立即等待失败时，声明目标保留初值（见AssignStmt）
                composite_async: bool = self._var_value.listener_name is None \
                    and self._var_value.has_async_wait
                async_guard: Optional[str] = self._async_wait_guard_text() \
                    if composite_async else None
                if self._var_value.front_text is not None:
                    front_text: str = self._var_value.front_text + "\n"
                else:
                    front_text = ""
                if composite_async:
                    front_text = self._async_wait_snapshot_text() + "\n" + front_text
                if not isinstance(self._var_value, (CallOp, UnpackExpr)) or multi_return_value \
                        or self._void_call_to_slot:
                    # 没有返回值的调用也走这里：调用已在front_text里按语句执行，
                    # 此处把NULL写进目标槽位（267.txt二.1答复(c)）
                    deref: str = "*" if self._var[0].is_return else ""
                    # 类类型的子类值赋给父类变量时补显式C转换（见.ai_changes/0.1/159）
                    write_lines: list[str] = [
                        f"{deref}{self._var[0].name} = "
                        f"{implicit_cast_text(self._var_value, self._var[0].type)};"]
                    # 目标槽位自此持有该对象：计一次数（见.ai_changes/0.1/190）。
                    # 值来自返回指针形参的调用时（CallOp/UnpackExpr路径）由被调方负责
                    retain: str = store_retain_text(
                        deref + self._var[0].name, self._var[0], self._var_value)
                    if retain != "":
                        write_lines.extend(retain.rstrip("\n").split("\n"))
                    value_listener: Optional[str] = self._var_value.listener_name
                    write_cond: Optional[str] = f"{value_listener}$$_executed" \
                        if value_listener is not None else async_guard
                    if write_cond is not None:
                        # 转换表达式内部等待了异步任务：调用未执行（实参求值
                        # 失败、未入队）时目标保留初值（见.ai_changes/0.1/253
                        # 二.2：任务失败不再整体不写，已执行则照常写入，含
                        # 部分返回值）；转换临时对象在跳过分支归还
                        guarded_write: str = f"if ({write_cond}) {{\n" + \
                                             "\n".join("\t" + line for line in write_lines) + "\n}"
                        transferred: Optional[VariableName] = self._var_value.transferred_temp
                        if transferred is not None and transferred.free_text != "":
                            guarded_write += " else {\n" + \
                                             "\n".join("\t" + line
                                                       for line in transferred.free_text.split("\n")) + "\n}"
                        front_text += guarded_write + "\n"
                    else:
                        front_text += "\n".join(write_lines) + "\n"
            else:
                self._var_value.set_returns(self._var)
                # 头声明统一由语句块（或异步包装）的head_text输出，避免重复声明
                if self._var_value.front_text is not None:
                    front_text: str = self._var_value.front_text + "\n"
                else:
                    front_text = ""
        else:
            front_text = ""
        return front_text


class AssignStmt(Statement):
    """赋值语句。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable, this_cls: Optional[ClassName] = None) -> None:
        """
        初始化赋值语句。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param var_states: 变量状态表。
        :param this_cls: 当前类的类名（可选）。
        """
        super().__init__(src_info, symbol_table, var_states)
        self._var: list[VariableName] = []
        self._var_value: Optional[Expression] = None
        self._is_async: bool = False
        self._is_finished: bool = False
        self._var_types: Optional[TypeName] = None
        self._const_vars: dict[VariableName, Expression] = {}
        self._this_cls: Optional[ClassName] = this_cls
        self._is_super: bool = False
        # 本语句赋值的对象成员的源码名（`this.X = ...`中的X）：非unsafe成员只有
        # 构造函数才能生成这样的赋值目标（见check_member_assignment与开发疑问
        # 记录199二.9、202二.1）；_member_props与之一一对应，用于判断成员是否unsafe
        self._member_names: list[str] = []
        self._member_props: list[VariableName] = []
        # 与_member_names一一对应的赋值目标变量（set_member_receiver按接收者改名）
        self._member_vars: list[VariableName] = []
        # 成员赋值目标的接收者C名：构造函数为THIS_OBJ_NAME，方法/析构函数为
        # MEMBER_THIS_NAME（由所属定义在finish时经set_member_receiver设置）
        self._member_receiver: str = THIS_OBJ_NAME
        # 丢弃变量（赋值目标为_）：不登记符号表，其声明由本语句自行生成
        self._discard_vars: set[VariableName] = set()
        # 无返回值调用的赋值（如 async _ = voidFn();）：不声明变量、不做赋值
        self._is_void_assign: bool = False
        # 没有返回值的调用赋给能容纳空元组的单个目标（`() x; x = nov();`）：
        # 调用按语句执行（不设返回值目标），目标写入NULL（267.txt二.1答复(c)）
        self._void_call_to_slot: bool = False
        # 父类构造初始化语句（super = P(...);）的实参提升临时量
        # （实参下标 → 临时量，见render_sync_arg_texts与.ai_changes/0.1/236）
        self._super_arg_temps: dict[int, VariableName] = {}
        # 上述语句的异常快照变量名（见_super_exc_before）；按需建立
        self._super_exc_before_name: Optional[str] = None
        # 旧值保存/归还文本的缓存（槽位文本 + 类型 -> 一对文本）：异步赋值的
        # 归还文本要登记到success_listeners（在渲染之前由块收集），而渲染时
        # 又需要与保存文本同名的变量——两次生成必须得到同一对名字
        # （见_old_slot_texts与success_listeners）。
        self._old_slot_cache: dict[str, tuple[str, str, str]] = {}

    def _super_exc_before(self) -> str:
        """获取父类构造初始化语句的异常快照变量名（见_super_arg_temp同一处）。

        名字按语句取一次（语句文本可能渲染到不同C作用域，各作用域各声明一份）。
        """
        if self._super_exc_before_name is None:
            self._super_exc_before_name = "$$sexc_before$" + str(self._symbol_table.get_counter())
        return self._super_exc_before_name

    def _super_arg_temp(self, index: int, target: TypeName) -> VariableName:
        """获取（或建立）一个父类构造实参的提升临时量（见render_sync_arg_texts）。

        名字按实参下标各取一次：父类构造初始化语句的文本可能被渲染到不同的C
        作用域（正常路径/展开路径），声明随各次渲染输出，对应作用域各一份。
        """
        temp: Optional[VariableName] = self._super_arg_temps.get(index)
        if temp is None:
            temp = LocalVariableName(
                self._src_info, "$_sarg$" + str(self._symbol_table.get_counter()), target)
            self._super_arg_temps[index] = temp
        return temp

    def add_var_name(self, var_name: str) -> None:
        """添加赋值目标变量名。"""
        if var_name == "_":
            # 丢弃变量（0.1要求）：允许在同一作用域内多次赋值，不登记到符号表，
            # 类型在finish时按表达式类型推断（与声明语句中的丢弃变量一致）
            discard_var = LocalVariableName(
                self._src_info,
                "$_discard$" + str(self._symbol_table.get_counter()),
                AutoTypeName(self._src_info)
            )
            discard_var._is_discard = True
            self._var.append(discard_var)
            self._discard_vars.add(discard_var)
            return
        if var_name == SUPER_ASSIGN_MARKER:
            # 父类构造初始化语句（super = 父类名(...);）的赋值目标：
            # 由前端在解析该语句时产生，用户代码无法构造出该名称
            # （原先使用this.super，已按.ai_changes/0.1/114移除该形式）
            self._is_super = True
            return
        if self._this_cls is not None and var_name.startswith("this."):
            var_name = var_name[len("this."):]
            if var_name not in self._this_cls.properties:
                raise CompilerException(
                    f"{var_name} is not a property of "
                    f"{symbol_module.display_type_name(self._this_cls, self._symbol_table)}.",
                    self._src_info)
            property_symbol = self._this_cls.properties[var_name]
            var_name_type = property_symbol.type
            self._member_names.append(var_name)
            self._member_props.append(property_symbol)
            # 赋值目标的成员名用c_self_name：成员名与C关键字同名时结构体字段带
            # 后缀（见PropertyVariableName.c_self_name与.ai_changes/0.1/209二.7），
            # 直接写源码名会生成`obj->double`这样的非法C；按名查成员仍用源码名
            symbol = LocalVariableName(
                self._src_info, f"{self._member_receiver}->{property_symbol.c_self_name}", var_name_type)
            self._member_vars.append(symbol)
            # 成员自身的unsafe标记需随目标变量带下去：引用计数要按它决定是否
            # retain/release（见.ai_changes/0.1/191）
            symbol._is_unsafe = property_symbol.is_unsafe
            # 诊断用的源码名：C名可能带`$c`/`$f`后缀（关键字改写与字段名后缀，
            # 见PropertyVariableName.c_self_name）；报错文本给用户书写的名字
            symbol._member_source_name = property_symbol.self_name
            # 对象成员的赋值目标：不参与常量折叠（见VariableName.is_member）
            symbol._is_member = True
            # unsafe类的普通成员：存储由用户手动管理（类本身是unsafe类）。只用于
            # fn体的写入限制（见_unsafe_member_write_target），**不**并入
            # is_unsafe_managed：普通对象成员照旧参与引用计数、按普通规则归还旧值
            # （.ai_changes/0.1/248二.3）。
            if self._this_cls is not None and self._this_cls.is_unsafe:
                symbol._is_unsafe_class_member = True
        else:
            try:
                symbol = self._symbol_table[var_name, None]
            except CompilerException:
                if _inside_anonymous_closure(self._parent_item) \
                        and "." not in var_name and "$" not in var_name:
                    # 闭包体写"声明在闭包定义之后的局部量"（探针agExpl250B/c04）：
                    # 该名字此时查不到，原先报`Type x not found`（后端按类型名兜底
                    # 解析），与真实原因无关。用户答复（250.txt二.7）"可以改诊断
                    # 文本"：闭包只能读捕获变量、不能写外层函数的局部量，赋值目标
                    # 必须是在闭包定义之前已声明的变量。
                    raise CompilerException(
                        f"Variable {var_name} is not defined: a closure can only assign "
                        f"variables declared before it is defined. Variables of the "
                        f"enclosing function are captured read-only (declare {var_name} "
                        f"before the closure if you did not mean to assign it).",
                        self._src_info)
                raise
        if not isinstance(symbol, VariableName):
            raise CompilerException(f"{var_name} is not a variable.", self._src_info)
        self._var.append(symbol)
        try:
            self._var_states.set_assigned([symbol], self._src_info)
        except CompilerException:
            # 闭包写外层**已赋值**的局部量：var_states.set_assigned在此处先于
            # 块级检查报出"重复赋值"（见.ai_changes/0.1/252二.7）。外层局部量只读，
            # 按闭包专用文案报出；本闭包自己的形参/返回值槽位与体内局部量仍在
            # 当前作用域，不触发本分支（全局变量可写，同样排除）。
            if _inside_anonymous_closure(self._parent_item) \
                    and not symbol.is_global \
                    and not _closure_owns_binding(self._parent_item, symbol):
                raise CompilerException(_closure_readonly_message(symbol), self._src_info)
            raise
        if isinstance(symbol, GlobalVariableName):
            # 模块级变量被本模块赋值：本模块需在文件作用域提供其存储
            # （否则按"存储由其他翻译单元提供"生成extern声明，
            #   见SymbolTable.needs_global_storage与.ai_changes/0.1/168）
            self._symbol_table.mark_global_assigned(symbol.name)

    def resolve_deferred_value_overloads(self) -> None:
        """按赋值目标的声明类型解析值里的"重载名占位"（见.ai_changes/0.1/45二.11）。

        `(int32) -> (int32) f; f = ov;`：值的表达式命令先于目标名入栈
        （见compiler_vm.__make_variable_ref与global_parser._parse_assign_stmt），
        解析`ov`时目标的声明类型还取不到，不能像声明处（前端发SET_DECL_FUNC_TYPE，
        见__call_set_decl_func_type）那样立即选出重载，故值先建成占位；目标入栈后
        （本方法由CALL ADD_VAR_NAME的处理调用）即可按目标的声明类型解析。赋值与
        声明（`(int32) -> (int32) f = ov;`）因此同一口径。

        解析不出（目标不是函数类型、或有多个重载都相符）时保持未解，由语句的
        类型检查报出既有定向文案（见DeferredOverloadRef._value）；目标是**具体
        类型且一个函数类型都没有**时（`int32 x = ov;`）占位永远不会解出，既有
        文案的"写出显式函数类型"建议在这里不可满足，直接按DeferredOverloadRef.
        report_non_function_target报出目标类型不对（见.ai_changes/0.1/45二.11的探索
        发现o10_wrongtype）。目标含泛型参数或为auto时维持未解（模板体里T可能
        实例化成函数类型，auto的目标类型由值决定——`auto f = ov;`仍由_value()
        给出"写出显式函数类型"的可操作建议）。
        """
        _resolve_deferred_value_overloads(self._var_value, self._var)

    def as_async(self) -> "Statement":
        for var in self._var:
            if var.is_unsafe_managed:
                # 对unsafe变量的写操作强制串行化（0.1要求）：
                # 该语句退化为同步执行，不做异步转换（判据见DeclStmt.as_async
                # 与.ai_changes/0.1/244五·27：成员目标的标记是`_is_unsafe`）
                return self
        if _calls_unsafe_class_method(self._var_value):
            # 被调方法的声明类是wrapper/unsafe类（与声明语句同一判据，见
            # _calls_unsafe_class_method与.ai_changes/0.1/244二.1的答复(b)）
            return self
        new_stmt = super().as_async()
        new_stmt._var_value = self._var_value.as_async()
        # 异步调用的逐成员转换推迟到等待点（见_defer_async_tuple_conversion
        # 与.ai_changes/0.1/256二.2(a)/(b)）
        new_stmt._var_value = _defer_async_tuple_conversion(
            new_stmt._var_value, new_stmt._var)
        new_stmt._is_async = True
        return new_stmt

    def as_inline(self, inline_mapping: dict[str, str]) -> "Statement":
        new_stmt = copy(self)
        # 复合值等待快照的变量名按语句缓存；内联副本的目标变量已改名，副本
        # 必须取新名字（同一作用域里内联两次时同名会重定义）
        new_stmt._async_snapshot_names = None
        new_stmt._var_value = self._var_value.as_inline(inline_mapping)
        new_stmt._inline_mapping.update(new_stmt._var_value.inline_mapping)
        for i, var in enumerate(self._var):
            new_stmt._inline_mapping[var.name] = self._symbol_table.get_counter() if not var.is_global else var.name
            new_stmt._var[i].rename(new_stmt._inline_mapping[var.name])
        return new_stmt

    def check_tail_recursive(self, func_name: str) -> "Statement":
        if isinstance(self._var_value, CallOp):
            new_stmt = copy(self)
            new_stmt._var_value = self._var_value.check_tail_recursive(func_name)
            if not _tco_targets_transfer_return_values(new_stmt._var_value, new_stmt._var):
                # 多返回值自调用：目标不是（或未按声明顺序对应）本函数的返回槽位
                # ——回跳会丢掉本次调用的返回值，不采用转换结果、保持普通递归
                # （见.ai_changes/0.1/240）
                return self
            new_stmt._tail_recursive_mark = new_stmt._var_value.tail_recursive_mark
            return new_stmt
        return self

    @property
    def global_init_text(self) -> Optional[str]:
        result = super().global_init_text
        return result + "\n" + self._var_value.global_init_text if self._var_value.global_init_text is not None else result

    def finish(self) -> None:
        """完成赋值语句，进行类型检查和收包处理。"""
        if len(self._var) == 1:
            # 字典/集合字面量按赋值目标类型展开（0.2，与声明处同一口径）
            expanded_brace: Optional[Expression] = \
                infer_brace_literal_type(self._var_value, self._var[0].type)
            if expanded_brace is not None:
                self._var_value = expanded_brace
            # 数组字面量按赋值目标的元素类型构造（见.ai_changes/0.1/155）
            infer_array_literal_element_type(self._var_value, self._var[0].type)
            # 元素类型不同的数组值按目标元素类型逐个转换（见.ai_changes/0.1/158）
            self._var_value = convert_array_value(self._var_value, self._var[0].type, self._symbol_table)
        expr_type = self._var_value.return_type
        if isinstance(expr_type, TupleTypeName) and len(expr_type.types) == 0:
            # 空元组即无返回值（void）调用：仅允许赋给丢弃变量，此时不声明
            # 变量、不做赋值（调用本身即为副作用，见.ai_changes/0.1/121）
            if all(var in self._discard_vars for var in self._var):
                self._is_void_assign = True
                self._is_finished = True
                return
            if is_void_call_expression(self._var_value):
                # 267.txt二.1答复(c)：单目标且目标类型是空元组时允许——把调用
                # 当语句执行、槽位写NULL；非空类型或多目标仍拒绝。
                if not _empty_tuple_accepts_void_call(self._var):
                    raise CompilerException(
                        "Can not assign a call that returns no values (unit) to a variable: "
                        "the call has no value to store (write the call as a statement instead, "
                        "or assign it to a variable of type '()').",
                        self._src_info)
                # 目标能容纳空元组：调用按语句执行（不设返回值目标），槽位写NULL
                self._void_call_to_slot = True
            elif len(self._var) == 1 and isinstance(self._var[0].type, ArrayTypeName):
                # 267.txt二.8：`()[] xs; xs = ();`——与声明处的定向文案同形。
                raise _empty_tuple_to_array_error(self._src_info)
            # 其余空元组值是真正的`()`值（元组元素/成员、`()`字面量、类型为
            # `()`的变量等）：第267轮起`()`是合法的数据变量类型，按整体赋值
            # 处理（见.ai_changes/0.1/267二.7与is_void_call_expression）
        if self._void_call_to_slot:
            # 无返回值调用不是可解包的空元组值；后续普通元组解包检查会误报
            # "Too many variables for unpacking"，目标改写与调用文本由该标记处理。
            self._is_finished = True
            return
        self._infer_discard_types(expr_type)
        # 单目标且目标类型就是这个元组类型：整体赋值（见_is_whole_tuple_assign）
        whole_tuple: bool = _is_whole_tuple_assign(self._var, expr_type, self._symbol_table,
                                                   self._var_value)
        if isinstance(expr_type, TupleTypeName) and not whole_tuple:
            # 多目标赋值里，值若不是"按返回值个数一一对应"的多返回值调用，就必须
            # 写显式解包标记`*`（手册"多目标赋值必须写*"）。原先这里只认元组字面量
            # 与单值元组返回调用：元组**变量**`a, b = t;`既不报错也不写目标，静默
            # 读到零值（见.ai_changes/0.1/247五·D5）。变量/成员/下标/条件表达式等来源
            # 经 tuple_typed_value 走 explicit_unpack_required_error 的同一文案。
            multi_value_source: bool = is_multi_return_call(self._var_value) or (
                isinstance(self._var_value, CallOp) and self._var_value._is_async
                and self._var_value.declared_return_count > 1)
            if len(self._var) > 1 and not isinstance(self._var_value, UnpackExpr) \
                    and not multi_value_source:
                unpack_error = explicit_unpack_required_error(
                    self._var_value, self._symbol_table, self._src_info, expr_type)
                if unpack_error is not None:
                    raise unpack_error
            if len(self._var) == 1 and not isinstance(self._var[0].type, TupleTypeName) and \
                    not isinstance(self._var_value, UnpackExpr):
                # 单目标且目标不是元组类型、值是一个元组值而无`*`标记
                # （`int x; x = (5,);`）：与声明语句同一检查
                # （见219后续缺陷2与explicit_unpack_required_error）
                unpack_error = explicit_unpack_required_error(
                    self._var_value, self._symbol_table, self._src_info)
                if unpack_error is not None:
                    raise unpack_error
            if len(self._var) == 1 and isinstance(self._var[0].type, TupleTypeName) and \
                    len(self._var[0].type.types) == len(expr_type.types) and \
                    not isinstance(self._var_value, UnpackExpr):
                # 单目标、目标是元组类型、成员个数与值一致：这是"整体赋值"的一次
                # 尝试（能整体赋值时已由_is_whole_tuple_assign走整体路径）。
                # 元组字面量按成员逐个报出签名不符的成员（见.ai_changes/0.1/46二.7(e)
                # 与TupleRef.check_member_assignability）；其余值按整体类型报出。
                # 原先一律落到下面的个数检查、报"目标个数少于返回值个数"，用户
                # 看不出是成员类型不符（见neg_one_tuple_arity：个数不同仍按原样报）。
                # 解包表达式（`r = (x,)`这类已按目标解开的形状，见one_tuple模板）
                # 不在此列：它的return_type是**按目标**给出的类型元组（第i个成员
                # 就是第i个目标的类型），不是值的整体类型，拿它与目标元组类型比
                # 整体可转换性会误报（`((int32)) cannot be assigned to (int32).`）；
                # 其成员类型由下面的逐个解包检查负责。
                if isinstance(self._var_value, TupleRef):
                    self._var_value.check_member_assignability(self._var[0].type.types)
                _check_assignable_type(expr_type, self._var[0].type, self._var,
                                       self._symbol_table, self._src_info)
            if len(self._var) > len(expr_type.types):
                raise CompilerException("Too many variables to unpacking.", self._src_info)
            elif len(self._var) == len(expr_type.types):
                type_list: list[TypeName] = list(map(lambda var: var.type, self._var))
                for i, (t0, t1) in enumerate(zip(type_list, expr_type.types)):
                    # 类型含泛型参数时本检查推迟到实例化之后（见_check_assignable_type）
                    _check_assignable_type(t1, t0, self._var, self._symbol_table,
                                           self._src_info, i, expr_type)
                    if needs_array_conversion(t1, t0):
                        # 解包处的数组元素类型不同：各目标由元组成员直接写入，没有
                        # 插入转换的位置，按错误元素类型解释同一块内存会读到缓冲之外，
                        # 故显式报出（见.ai_changes/0.1/158）
                        raise CompilerException(
                            f"Array element type conversion is not supported when unpacking a tuple: "
                            f"{symbol_module.display_type_name(t1, self._symbol_table)} (param {i}) to "
                            f"{symbol_module.display_type_name(t0, self._symbol_table)}.", self._src_info)
            else:
                # 目标数少于返回值数即尾部解包：暂不支持（见.ai_changes/0.1/147、150）。
                # 与声明语句同样直接报出，不再间接地以"元组不能赋给…"拒绝
                raise too_few_unpack_targets_error(
                    len(expr_type.types), len(self._var), self._src_info)
        elif len(self._var) == 1 and self._var[0].type.name == "auto" and \
                isinstance(self._var[0], LocalVariableName) and getattr(self._var[0], "is_return", False):
            # 闭包auto返回槽的首次赋值（第276轮，见.ai_changes/0.1/81）：按表达式类型
            # 推断槽位类型（与auto声明语句同一推断方式）；SqDef.finish随后把推断
            # 结果回填进闭包签名。非返回槽的auto目标不存在（裸auto声明被拒），
            # 故不影响其它赋值路径；重复赋值由"已赋值"检查拦截，类型检查随后照常。
            # 返回槽不是普通auto局部量（裸auto声明被拒），不会与声明语句的
            # auto推断路径冲突。
            self._var[0].resolve_auto_type(expr_type)
        elif len(self._var) == 1 and self._var[0].type.name != "auto" and \
                _is_checked_assign_target(self._var[0]):
            # 函数值写进函数类型的槽位（返回槽位、成员槽位）时校验签名（同
            # DeclStmt.finish的单目标检查）：声明处本就有该检查，赋值处原先没有，
            # 形参个数或返回类型不符的函数值被静默接受——生成的C按目标签名调用
            # 一个签名不同的函数，实测崩溃（见.ai_changes/0.1/220五）。类型名按
            # 源码写法给出（display_type_name，与声明处同一文案）；签名含泛型参数
            # （`(T) -> (int)`的槽位）时推迟到实例化之后（见_check_assignable_type）
            #
            # 返回槽位与构造期成员同样纳入本检查（见_is_checked_assign_target与
            # .ai_changes/0.1/223二.10）：`r = "s";`（r是int32返回槽位）、
            # `this.v = "s";`（v是int32成员）原先被静默接受，生成的C在C编译器
            # 阶段报`incompatible pointer to integer conversion`
            _check_assignable_type(expr_type, self._var[0].type, self._var,
                                   self._symbol_table, self._src_info)
        self._is_finished = True

    def _infer_discard_types(self, expr_type: TypeName) -> None:
        """按表达式类型推断丢弃变量（赋值目标为_）的类型。

        丢弃变量不登记到符号表，其C声明由本语句生成（见head_text），
        类型必须在此处确定以便生成声明与赋值代码。
        """
        if len(self._discard_vars) == 0:
            return
        for i, var in enumerate(self._var):
            if var not in self._discard_vars or not isinstance(var.type, AutoTypeName):
                continue
            if isinstance(expr_type, TupleTypeName):
                if len(self._var) == 1:
                    # 单个丢弃目标（`_ = two();`）：目标是整个元组值（与改前
                    # 一致——改前"末个目标取剩余元组"在此情形恰好给出整个元组）
                    var.resolve_auto_type(expr_type)
                elif i < len(expr_type.types):
                    # 目标与返回值按位置一一对应（`x, _ = two();`的`_`取第1个
                    # 成员）。改前末个丢弃目标恒按"剩余返回值构成的元组"推断
                    # （`(int32,)`），目标个数恰好等于返回值个数的`x, _ = two();`
                    # 随即报`int32 (param 1) cannot be assigned to (int32).`——
                    # 与239二.11修好的多目标auto同一口径（见.ai_changes/0.1/240二.2）
                    var.resolve_auto_type(expr_type.types[i])
                else:
                    var.resolve_auto_type(TupleTypeName(self._src_info, expr_type.types[i:]))
            else:
                var.resolve_auto_type(expr_type)

    @property
    def discard_variables(self) -> set[VariableName]:
        """获取本语句的丢弃变量（赋值目标为`_`，C名形如`$_discard$<n>`）。"""
        return self._discard_vars

    @property
    def head_text(self) -> Optional[str]:
        if not self._is_void_assign and not self._void_call_to_slot \
                and isinstance(self._var_value, (CallOp, UnpackExpr)) and len(self._var) > 0 \
                and not _is_multi_return_value_assign(self._var, self._var_value):
            # 与_inner_text一致：先设置返回值目标，
            # 使head_text包含调用/解包产生的临时变量声明。
            # 无返回值调用不能设置返回值目标：否则会为其分配并不存在的返回元组
            # （见.ai_changes/0.1/121）；
            # 多返回值调用的元组值目标也不设置（见_is_multi_return_value_assign）
            self._var_value.set_returns(self._var)
        prefix: str = "\n".join(
            var.declaration_text for var in self._var if var in self._discard_vars
        ) if not self._is_void_assign else ""
        result: Optional[str] = self._var_value.head_text if self._var_value is not None else None
        if prefix != "":
            result = prefix if result is None else prefix + "\n" + result
        if isinstance(self._var_value, UnpackExpr):
            # 元组解包：解包链的head_text不包含被解包元组的临时变量声明，补上
            to_unpack = getattr(self._var_value, "_to_unpack", None)
            while isinstance(to_unpack, UnpackExpr):
                to_unpack = getattr(to_unpack, "_to_unpack", None)
            if isinstance(to_unpack, TupleRef) and to_unpack.head_text is not None:
                result = (result + "\n" + to_unpack.head_text) if result is not None else to_unpack.head_text
        if result is None:
            return None
        return self._indent_text(result)

    @property
    def input_variables(self) -> set[VariableName]:
        return self._var_value.used_variables

    def insert_finally_stmt(self, finally_stmt: "Statement") -> None:
        pass

    def insert_tail_recursive_stmt(self, stmt: "Statement") -> None:
        # 赋值语句可以是尾递归回跳所在（`r = f(n-1);`，见.ai_changes/0.1/221）
        self._register_tco_pre_jump_stmt(stmt)

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Statement":
        new_stmt = copy(self)
        new_stmt._var_value = self._var_value.instantiation(type_args)
        new_stmt._var = list(map(lambda var: var.instantiation(var.name, type_args), self._var))
        if self._var_types is not None:
            new_stmt._var_types = self._var_types.instantiation(type_args)
        # 回跳前的附加语句同样实例化（见DeclStmt.instantiation的说明）
        new_stmt._tco_pre_jump_stmts = [
            s.instantiation(type_args) for s in self._tco_pre_jump_stmts]
        if new_stmt._void_call_to_slot and not _empty_tuple_accepts_void_call(new_stmt._var):
            # 与DeclStmt.instantiation同一口径：泛型目标在模板期暂缓，特化后若不是
            # 空元组，则不能把无返回值调用当成一个值写进去（.ai_changes/0.1/271五·D1）。
            raise CompilerException(
                "Can not assign a call that returns no values (unit) to a variable: "
                "the call has no value to store (write the call as a statement instead, "
                "or assign it to a variable of type '()').",
                new_stmt._src_info)
        # 同步值的整元组赋值：模板上因含泛型参数没有包上的逐成员转换在此补上
        # （见.ai_changes/0.1/257五·D2与_convert_instantiated_whole_tuple）
        if not new_stmt._is_void_assign:
            new_stmt._var_value = _convert_instantiated_whole_tuple(
                new_stmt._var_value, new_stmt._var, new_stmt._symbol_table)
        # 模板上因类型含泛型参数而跳过的类型检查在此按具体类型补做；赋值语句只检查
        # 纳入检查的那些目标（函数类型的槽位、返回槽位、成员槽位，见
        # _is_checked_assign_target与.ai_changes/0.1/222二.1、220五、223二.10与
        # _recheck_assignable_types）
        if not new_stmt._is_void_assign and not new_stmt._void_call_to_slot:
            _recheck_assignable_types(new_stmt._var, new_stmt._var_value,
                                      new_stmt._symbol_table, new_stmt._src_info,
                                      assign_stmt_targets=True)
        return new_stmt

    @property
    def is_finished(self) -> bool:
        return self._is_finished

    @property
    def new_listeners(self) -> dict[VariableName, str]:
        if self._var_value is not None and self._var_value.listener_name is not None:
            return dict(map(lambda var: (var, self._var_value.listener_name), self._var))
        return {}

    def set_member_receiver(self, receiver: str) -> None:
        """设置成员赋值目标的接收者C名（见.ai_changes/0.1/202二.1）。

        成员赋值目标在add_var_name中按接收者生成（构造函数为`_thisObj`、方法
        与析构函数为`_this`），而语句是在解析期构造的、彼时还不知道所属的函数
        种类，故由所属定义在finish时统一设置（见SqDef._check_member_assignments）。
        """
        self._member_receiver = receiver
        if receiver + "->" == MEMBER_TARGET_PREFIX:
            return
        # 赋值目标的C名在add_var_name中按构造函数生成，此处按实际接收者改名。
        # 成员名与C关键字同名时结构体字段带后缀（见PropertyVariableName.c_self_name
        # 与.ai_changes/0.1/209二.7），故按成员的C名重建，与结构体定义、成员访问一致
        for var, prop, name in zip(self._member_vars, self._member_props, self._member_names):
            c_name: str = prop.c_self_name if isinstance(prop, PropertyVariableName) else name
            var.rename(f"{receiver}->{c_name}")

    def check_member_assignment(self) -> None:
        """检查本语句的成员赋值是否合法（见.ai_changes/0.1/199二.9、202二.1）。

        非unsafe成员的赋值目标在C层是`_thisObj->成员`，而`_thisObj`只存在于
        构造函数中：原先在方法体、析构函数或闭包体中同样生成它，编出的C代码
        引用未声明的标识符（`use of undeclared identifier '_thisObj'`），编译期
        不报错而在C编译器处才失败。故非unsafe成员赋值只允许出现在构造函数中，
        由调用方（见SqDef._check_member_assignments）在构造函数之外的函数里报错。

        unsafe成员（含unsafe类的成员）允许在方法与析构函数中重新赋值：其内存由
        用户手动管理，语言不保证其不可变（见手册"unsafe与wrapper"）。
        """
        if len(self._member_names) == 0:
            return
        if self._this_cls is not None and self._this_cls.is_unsafe:
            # unsafe类的普通成员同样允许在方法与析构函数中重新赋值
            # （.ai_changes/0.1/248二.3的答复"请对齐实现"）：unsafe类的实例不参与
            # 引用计数、内存由用户手动管理，其成员与显式`unsafe`成员同属
            # "用户自行管理"的存储。写入的旧值仍按普通成员赋值规则归还
            # （见_old_slot_texts：unsafe标记的成员才跳过引用计数）。
            return
        if all(getattr(prop, "is_unsafe_managed", False) for prop in self._member_props):
            return
        # 只报出不允许赋值的成员（unsafe成员的赋值是合法的）
        members: str = ", ".join(
            f"this.{name}" for name, prop in zip(self._member_names, self._member_props)
            if not getattr(prop, "is_unsafe_managed", False))
        # 成员赋值目标按解析本语句时所在的类生成，故此类名恒可用。
        # 类名按用户视角的源码写法给出（见.ai_changes/0.1/221二.8）：raw_name是C名
        # （泛型实例形如`Pair__0`、其它模块的类带命名空间前缀），用户在源码里写的
        # 是`Pair::<int>`/`Named`
        cls_name: str = symbol_module.display_type_name(self._this_cls, self._symbol_table)
        raise CompilerException(
            f"Member assignment is only allowed in the constructor: {members} can not be "
            f"assigned in {cls_name} outside its constructor (only unsafe members can be "
            f"assigned in a method; otherwise write the member back from a cpart block "
            f"with _this).",
            self._src_info)

    @property
    def is_super_call(self) -> bool:
        """判断本语句是否为父类构造函数调用（`super = 父类名(...);`）。

        供构造函数检查"是否调用了父类构造"用（见ConstructorDef.finish与
        .ai_changes/0.1/199一.3）。
        """
        return self._is_super

    @property
    def restore_listeners(self) -> dict[str, list[str]]:
        if self._var_value is None or self._var_value.listener_name is None:
            return {}
        if not self._is_void_assign and not self._void_call_to_slot \
                and isinstance(self._var_value, (CallOp, UnpackExpr)) and len(self._var) > 0 \
                and not _is_multi_return_value_assign(self._var, self._var_value):
            # 与head_text/_inner_text一致：先设置返回值目标，
            # 使restore_text能按目标变量定位返回元组中的下标。
            # 无返回值调用不设置返回值目标（见.ai_changes/0.1/121）
            self._var_value.set_returns(self._var)
        restores: list[str] = list(filter(
            lambda x: x is not None, map(lambda var: self._var_value.restore_text(var), self._var)))
        if len(restores) == 0:
            return {}
        if self._var_value.restore_scope_needed:
            # 成员转换短路的快照声明随取回代码输出到多个等待点（正常/退出/清理），
            # 各点同一C作用域，整段自带花括号成域（见Expression.restore_scope_needed
            # 与233.txt二.1）
            restores = ["{"] + restores + ["}"]
        return {self._var_value.listener_name: restores}

    @property
    def release_listeners(self) -> dict[str, list[str]]:
        """异步调用的实参/返回元组在等待之后的释放（与返回值复制分开，见
        Statement.release_listeners与.ai_changes/0.1/251二.3）。"""
        if self._var_value is None or self._var_value.listener_name is None:
            return {}
        # 异步调用的实参元组/返回元组在等待之后释放（见.ai_changes/0.1/192）
        deferred_release: Optional[str] = self._var_value.deferred_release_text
        if deferred_release is None or deferred_release.strip() == "":
            return {}
        return {self._var_value.listener_name: [deferred_release]}

    @property
    def success_listeners(self) -> dict[str, list[str]]:
        """异步赋值的目标旧值归还（推迟到等待点、调用已执行时执行，见
        Statement.success_listeners与_listener_wait_text）。

        与_inner_text的旧值处理同一判据：单目标时"被调方不归还槽位"才生成
        （异步调用点为假）；多目标时解包交给被调方写的不生成（异步解包为真）。
        非对象目标/unsafe成员/丢弃变量由_old_slot_texts返回空串，自然跳过。
        实际是否归还由_old_slot_texts的槽位比较决定（调用执行了但写入被
        转换守卫跳过时不归还）。
        """
        if self._var_value is None:
            return {}
        listener: Optional[str] = self._var_value.listener_name
        if listener is None:
            return {}
        if len(self._var) == 1:
            if self._value_returns_slot_to_callee(self._var_value) \
                    and not _is_multi_return_value_assign(self._var, self._var_value):
                return {}
            targets: list[VariableName] = [self._var[0]]
        else:
            if self._value_returns_slot_to_callee(self._var_value):
                return {}
            targets = list(self._var)
        lines: list[str] = []
        for var in targets:
            unused_decl, unused_save, release = self._old_slot_texts(var)
            if release.strip() != "":
                lines.append(release)
        return {listener: lines} if len(lines) > 0 else {}

    @property
    def restore_target_variables(self) -> list[VariableName]:
        """获取"返回值复制"（见restore_listeners）写入的目标变量。

        与restore_listeners一致：先设置返回值目标（无返回值调用不设置），
        再逐个判定是否有取回代码。这些变量的声明须提升到函数体作用域，尾递归
        函数的循环回跳清理才能输出这些复制（见TempHoistContext与.ai_changes/0.1/
        199一.6）。
        """
        if self._var_value is None or self._var_value.listener_name is None:
            return []
        if not self._is_void_assign and not self._void_call_to_slot \
                and isinstance(self._var_value, (CallOp, UnpackExpr)) and len(self._var) > 0 \
                and not _is_multi_return_value_assign(self._var, self._var_value):
            self._var_value.set_returns(self._var)
        return list(filter(
            lambda var: self._var_value.restore_text(var) is not None, self._var))

    @property
    def new_variables(self) -> set[VariableName]:
        # 无返回值调用的赋值不产生变量（丢弃变量既不声明也不赋值）
        return set() if self._is_void_assign else set(self._var)

    @property
    def new_variables_ordered(self) -> list[VariableName]:
        """按声明顺序获取本语句新增的变量（见.ai_changes/0.1/115）。"""
        return [] if self._is_void_assign else list(self._var)

    @property
    def value_expression(self) -> Optional[Expression]:
        """获取本语句携带的值表达式（供函数级清理收集变量用）。"""
        return self._var_value

    def optimize(self, foldable: Optional[set[VariableName]] = None) -> "Statement":
        """
        :param foldable: 允许被常量折叠移除赋值语句的变量集合（本块内定义的变量）。
        为None时不做限制。
        """
        if self._var_value is not None:
            self._var_value = self._var_value.optimize()
            # 返回值变量不参与常量折叠：返回槽位在C层是指针形参，
            # 折叠会删除赋值语句，使函数返回未初始化/旧值。
            # 本块外定义的变量同样只登记常量、不删除语句：常量表随块结束丢弃，
            # 删除语句会静默丢失本块对该变量的赋值（见.ai_changes/0.1/104）
            if self._var_value.is_const and len(self._var) == 1 and not self._var[0].is_return:
                if not self._foldable_target(self._var[0], foldable):
                    # 本块外可见的变量（模块级变量、对象成员、被闭包捕获者、外层变量）
                    # 既不删除赋值语句（见.ai_changes/0.1/104），也不登记常量：登记会使
                    # 本块后续对该变量的读取被替换成这个常量，而中间的调用可能修改它
                    # （见.ai_changes/0.1/204五）
                    return self
                self._const_vars[self._var[0]] = _const_var_value(
                    self._symbol_table, self._var[0], self._var_value)
                return _StmtList(self._src_info, self._symbol_table, self._var_states, [], self._const_vars)
        if isinstance(self._var_value, UnpackExpr):
            to_unpack = self._var_value.to_unpack
            if len(self._var) == 1:
                result = AssignStmt(self._src_info, self._symbol_table, self._var_states)
                result.set_var_value(to_unpack)
                result._add_var_object(self._var[0])
                return result
            if isinstance(to_unpack, TupleRef):
                # 逐目标决定是否折叠：只有"本块内定义的变量"才既登记常量、又折叠掉该
                # 目标的赋值；本块外可见的变量（模块级变量、对象成员、被闭包捕获者、
                # 外层变量）必须保留赋值语句（见.ai_changes/0.1/204五与104/167/193/195）
                results: list[AssignStmt] = []

                def _new_result(var: VariableName, value: Expression) -> None:
                    """为"不折叠的目标"建立一条赋值语句（每个目标各一条）。

                    新语句的目标类型与值的类型在原语句的finish中已校验过，
                    故直接标记为已完成（渲染前不再走一遍finish，与DeclStmt的
                    解包分支同理）。

                    每个目标各建一个语句对象：原实现用`[语句] * n`预分配，n个元素
                    实为同一个对象，多个非折叠目标会写入同一条语句（后一个目标的
                    值覆盖前一个、目标变量全部并入同一条语句），元组元素非常多
                    （目标数等于元素数）时预分配的条数还会算成0而在`results[-1]`
                    处越界（`q, s = *(21, k);` 实测IndexError，见.ai_changes/0.1/204五）
                    """
                    result: AssignStmt = AssignStmt(
                        self._src_info, self._symbol_table, self._var_states)
                    result._is_finished = True
                    result.set_var_value(value)
                    result._add_var_object(var)
                    results.append(result)

                for i in range(len(self._var) - 1):
                    if to_unpack[i].is_const and self._foldable_target(self._var[i], foldable):
                        self._const_vars[self._var[i]] = _const_var_value(
                            self._symbol_table, self._var[i], to_unpack[i])
                    else:
                        _new_result(self._var[i], to_unpack[i])
                if len(self._var) == len(to_unpack) and to_unpack[-1].is_const \
                        and self._foldable_target(self._var[-1], foldable):
                    self._const_vars[self._var[-1]] = _const_var_value(
                        self._symbol_table, self._var[-1], to_unpack[-1])
                else:
                    _new_result(self._var[-1], to_unpack[-1] if len(self._var) == len(to_unpack)
                                else to_unpack[len(self._var):])
                return _StmtList(self._src_info, self._symbol_table, self._var_states, results, self._const_vars)
        return self

    @property
    def outer_text(self) -> Optional[str]:
        if not self._is_finished:
            raise CompilerException("AssignStmt is not finished.", self._src_info)
        result = "\n".join(filter(lambda x: x is not None, [super().outer_text, self._var_value.outer_text]))
        if result == "":
            return None
        return result

    def set_var_value(self, var_value: Expression) -> None:
        """设置赋值表达式的值。"""
        var_value.validate()
        self._var_value = var_value

    def substitute(self, const_vars: dict[VariableName, Expression]) -> "Statement":
        self._var_value = self._var_value.substitute(const_vars)
        return self

    def update_const_vars(self, const_vars: dict[VariableName, Expression]) -> dict[VariableName, Expression]:
        const_vars.update(self._const_vars)
        return const_vars

    @property
    def variables_states(self) -> dict[VariableName, VariableState]:
        if not self._is_async:
            state = VariableState.ASSIGNED
        else:
            state = VariableState.ASYNC_ASSIGNED
        return dict(map(lambda var: (var, state), self._var))

    def _add_var_object(self, var: VariableName) -> None:
        """添加赋值目标变量对象到内部列表。"""
        self._var.append(var)

    def _value_returns_slot_to_callee(self, value: Expression) -> bool:
        """判断值表达式（调用/解包）是否把目标槽位交给被调方去写、并由被调方归还旧值。

        有Viola函数体的被调方（普通函数、方法、构造函数、闭包）由它自己的赋值语句
        归还槽位旧值（见`_old_slot_texts`在**被调方**体内的那次渲染），调用点因此
        不能再归还——否则同一个旧值被归还两次：被调方先递减到0并析构，调用点随后
        在已释放的内存上再递减（实测glibc报`malloc(): unaligned tcache chunk
        detected`、ASan报`heap-use-after-free`，见.ai_changes/0.1/220五）。

        原生函数（`is_native`，含运行库的`string`方法、数组方法等）没有Viola函数体，
        不会归还，故调用点照旧归还（`r = e.what()`这类形状的旧值就靠它）。
        构造函数有编译器生成的写回、同样自己归还（见`_write_back_text`）。

        判据用`CallOp._is_native_callee()`（与"实参所有权是否转交"同一判据，见
        .ai_changes/0.1/210二.4）：被调方是原生函数/方法时为真。
        **cpart函数**（Viola里声明、C写体，见.ai_changes/0.1/231二.6）：既非原生也不
        生成归还代码，原先按本方法判为"被调方归还"而两边都不归还——`r = cpartFn()`
        或`(a, b) = cpartFn()`二次写槽位时旧值净漏一份（实测2000轮`this.s =
        cpartFn()`的成员槽位场景存活堆净增约260KB）。故按"被调方不归还"处理
        （符号表条目里的`cbody`标记，见FunctionName.is_c_part_body）。
        """
        if isinstance(value, UnpackExpr):
            # 解包把目标槽位直接交给被调方写（生成的C是`f(..., a, b, listener)`），
            # 由被调方体内的赋值语句归还；被调方是原生/cpart函数时它不归还，
            # 调用点须逐个目标归还（见下方_inner_text的多变量分支）。
            # 异步解包照旧返回True：写入发生在等待点之后，调用点在此处还借不到旧值
            inner: Optional[Expression] = getattr(value, "_to_unpack", None)
            if isinstance(inner, CallOp) and not getattr(inner, "_is_async", False):
                return self._value_returns_slot_to_callee(inner)
            return True
        if isinstance(value, CallOp):
            if getattr(value, "_is_async", False):
                # 异步调用点的槽位由**等待代码**（编译器生成的语句）写入，被调方的
                # 归还代码作用在返回元组上而不是这个槽位，故调用点照旧归还
                return False
            if value._is_native_callee():
                return False
            # cpart函数（函数体是C代码，符号条目里的`cbody`标记，见
            # FunctionName.is_c_part_body与.ai_changes/0.1/231二.6）
            if getattr(getattr(value, "_func", None), "is_c_part_body", False):
                return False
            return True
        return False

    def _old_slot_texts(self, var: VariableName) -> tuple[str, str, str]:
        """F3：写出目标槽位**旧值**的"声明/保存/释放"三段文本（.ai_changes/0.1/220一.18、
        34五.11）。

        返回 (声明文本, 保存文本, 释放文本)；该槽位不持有对象时三段都是空串。
        声明与保存分开是为了让异步赋值的保存临时量能提升到函数体作用域
        （见.ai_changes/0.1/253五：尾递归回跳清理处的释放文本在嵌套块之外，
        声明留在块内会引用未声明的标识符）。声明带`= NULL`初值：语句被更早的
        异常跳过时，循环回跳清理里的释放读到的是空指针（空操作）。

        编译器原先假设"一个返回槽每次调用只被写一次"，故写入时从不归还槽位已有的
        那一次计数：try/catch、try/finally的二次写、被调方写槽后抛等形状下，旧值
        既不会被调用方取走、也不被槽位释放，每轮泄漏一个值对象（实测try体写槽A、
        finally写槽B时长度11的字符串对象200轮1→203）。

        **对象成员槽位同样适用**（见.ai_changes/0.1/34五.11）：`this.X = 值;`的目标
        `_thisObj->X`在构造函数里可能**已经被写过**——父类构造（`super = ...`）
        或本构造体内的前一条语句写的是同一个槽位（基类字段在子类结构体里就是同一
        个槽，见.ai_changes/0.1/227二.1）。原先每写一次就retain一次而从不归还旧值，
        父类构造写过的那个值随析构只归还一次，净剩一次计数而泄漏（WSL+LSan实测
        每个抛出的用户异常漏48B的string结构体）。平凡情形（新对象、槽位是calloc
        的NULL，或本语句是槽位的首次写入）旧值为NULL，保存与释放都是空操作，故本
        改动对它们只多一次读与一次判空。unsafe成员与unsafe类的成员不参与引用
        计数（内存由用户管理，见.ai_changes/0.1/191第4条），与非对象成员一同跳过。

        写法是"先借到C局部量、写入成功后再归还"：
        - 保存文本写在值表达式求值**之前**：`$$_oldN = (*r);`/`$$_oldN = _thisObj->X;`
          ——只借指针，不动计数；此时槽位仍持有该对象，故值表达式（如`r = r + "-x"`、
          `concatenate`把`(*r)`当实参、`this.X = this.X`）照旧能读到它；
        - 释放文本写在写入**之后**：槽位已改指新值，旧值的那一次计数由本语句归还
          （归零则析构）。写成"先释放再写入"会让读旧值的值表达式读到已释放对象，
          也会让"新值与旧值是同一对象"的赋值把仅剩的那一次计数减到0后又在已释放
          对象上retain。
        释放的两条判据（择一成立即释放）：
        - `$$exc == NULL`：本次求值成功、槽位确实被新值覆盖（此判据也覆盖"C的赋值
          仍在执行、但新值与旧值是同一对象"的别名情形：新值的那一次retain已计，
          旧值这一份必须归还）；
        - 槽位已不再指向旧值：被调方写了槽又抛（`g(true, r, listener)`的转发槽），
          此时旧值确实被覆盖，但`$$exc`非空。
        两者都不成立（求值抛异常且槽位未被写）时不释放：槽位仍持有旧值，catch体
        可能还要读它（返回槽位），或由对象析构/构造失败清理归还它（成员槽位）
        ——这正是219轮F2方案（catch入口一律归还）引入崩溃的原因。
        """
        if var.is_unsafe_managed or var.is_discard or not var.is_object \
                or not type_is_fully_concrete(var.type):
            return "", "", ""
        # 适用面是**全部对象槽位**（返回槽位、成员槽位、局部量、全局量与形参，
        # 见.ai_changes/0.1/235五.5）：改前只覆盖返回槽位与成员槽位，局部量按
        # "只写一次"假定跳过——但"已赋值"检查对try/catch/finally分支是路径不
        # 敏感的（CatchStmt/FinallyStmt的赋值根本不进入外层块的赋值状态跟踪，
        # 见BlockStmt.add_stmt对两者的提前return），局部量确实会被写第二次：
        # `try{...}catch(Exception e){ s = <值A>; } finally { s = <值B>; }`里
        # 第二次写入覆盖槽位时值A无人归还（ASan/LSan实测Direct leak 48B，分配栈
        # viola$lang$string$fromStaticData/string$__add__，见235.txt一.42）。
        # 首次写入时槽位是零初始化（NULL），两段都是空操作。
        # unsafe变量由用户管理内存、丢弃变量`_`的值由被调方/返回元组处理、
        # 非对象类型不计数、类型未完全实例化时无法拼写析构名——这些照旧跳过。
        # 返回槽位在C层是"指向槽位的指针"形参（`T *r`），槽位文本要解引用一次；
        # 对象成员槽位本身就是那个字段（`_thisObj->X`/`_this->X`）
        slot: str = f"(*{var.name})" if var.is_return else var.name
        # 同一槽位的重复求值返回同一对文本：success_listeners在渲染之前收集
        # 归还文本，渲染时又要求保存/归还使用同名变量（见_old_slot_cache）。
        cache_key: str = slot + "\x00" + var.type.c_calling_name
        cached: Optional[tuple[str, str, str]] = self._old_slot_cache.get(cache_key)
        if cached is not None:
            return cached
        # 名字用与其它临时量同一套计数器（get_counter已含`$$_`前缀）
        old_name: str = f"$$_old{self._symbol_table.get_counter()}"
        # 求值前的槽位异常快照：转换/空值助手直接写listener，而`$$exc`要到语句
        # 末尾才同步。只看`$$exc == NULL`会把"上报了但尚未同步"当成写入成功，
        # 在写入被守卫跳过（见_inner_text的失败转换守卫）时仍归还旧值，目标随即
        # 悬空（探针agExpl250B/p31/p33的数组目标读到已释放内存，见250五）。
        lexc_name: str = f"$$_lexc{self._symbol_table.get_counter()}"
        # 只借用指针：C局部量的类型是**槽位所存值**的类型（`<类型> *`，
        # 即c_calling_name；c_assigning_name是"指向槽位的指针"，多一层`*`）
        save_decl_text: str = \
            f"{var.type.c_calling_name}{old_name} = NULL;\n" \
            f"{EXCEPTION_T} *{lexc_name} = NULL;\n"
        save_text: str = \
            f"{old_name} = {slot};\n" \
            f"{lexc_name} = listener->exception;\n"
        release_body: str = release_text(
            old_name, f"{destructor_name(var.type)}({old_name}, listener);")
        release_body = "\n".join("\t" + line for line in release_body.split("\n"))
        release_text_after: str = \
            f"if (($$exc == NULL && listener->exception == {lexc_name}) || " \
            f"{slot} != {old_name}) {{\n{release_body}\n" \
            f"\t{old_name} = NULL;\n" + "}\n"
        self._old_slot_cache[cache_key] = (save_decl_text, save_text, release_text_after)
        return save_decl_text, save_text, release_text_after

    def _hoist_old_slot_decls(self, decls: list[str]) -> str:
        """把旧值保存临时量的声明提升到函数体作用域（见_old_slot_texts）。

        异步赋值的旧值**归还**文本登记到success_listeners，随等待点输出——
        等待点可能在任务语句所在的嵌套块之外（块末尾等待、尾递归函数的循环
        回跳清理），声明留在块内会引用未声明或未初始化的标识符
        （.ai_changes/0.1/253五；探针scratch_M253/main/p30_native_async_leak）。
        提升用既有的TempHoistContext（与嵌套块临时变量同一机制），声明输出
        到函数体开头、每轮尾递归迭代重新初始化为NULL。

        :param decls: 声明文本（可能为空串）。
        :return: 说明文本未提升时原样返回（模块级语句没有函数体可提升，
            声明随语句就地输出）；已提升时返回空串。
        """
        if len(decls) == 0 or all(text == "" for text in decls):
            return "".join(decls)
        hoist: Optional[TempHoistContext] = self._temp_hoist
        if hoist is None:
            return "".join(decls)
        for decl in decls:
            for line in decl.split("\n"):
                if line == "" or line in hoist.head_texts:
                    continue
                hoist.head_texts.append(line)
        return ""

    @property
    def _inner_text(self) -> str:
        self._push_tco_pre_jump_stmts()
        if self._is_void_assign:
            # 无返回值调用：只生成调用本身，不做赋值、也不设置返回值目标
            # （设置返回值目标会为其分配并不存在的返回元组，见.ai_changes/0.1/121）
            return "\n".join(filter(
                lambda x: x is not None, [self._var_value.front_text, self._var_value.release_text]))
        if self._is_super:
            if self._var_value is None or self._this_cls is None or self._this_cls.parent is None:
                raise CompilerException("this.super requires a parent class constructor call.", self._src_info)
            parent = self._this_cls.parent
            if not isinstance(self._var_value, CallOp):
                raise CompilerException("this.super requires a constructor call.", self._src_info)
            # 使用父类实际注册的__new__方法的C名称，并改写为父类构造初始化函数：
            # 子类对象已由本构造函数分配，super只在其上初始化父类成员（.ai_changes/0.1/107）
            parent_new_name = None
            for (m_name, _), m in parent.methods.items():
                if m_name == "__new__" and m.cls.name == parent.name:
                    parent_new_name = m.name
                    break
            if parent_new_name is None:
                raise CompilerException("Parent class has no constructor.", self._src_info)
            super_new_name: str = parent_new_name.replace("$__new__", SUPER_NEW_SUFFIX, 1)
            # 实参按父类构造声明的形参类型转换（与普通调用点同一口径，见
            # implicit_cast_text）：原先只取实参自身的文本，`super = Base(<float>)`
            # （形参int32）退化为裸C赋值/LIBCALL——NaN是UB、越界是未定义值，
            # 既不抛可捕获异常也不走浮点->整型的运行期检查（见.ai_changes/0.1/234五的
            # 缺陷：zig cc在-O0下对含这种转换的生成C直接panic）。子类实参赋给
            # 父类形参的显式C转换同样由此补上。
            # 转换助手（浮点->整型、整数除法/取模）内联在调用文本里会在**调用
            # 之后**才由sync_text取回，父类构造体仍带着失败值执行——与普通调用点
            # 同一处理：含助手的实参在调用前提升为临时量并同步异常，父类构造被
            # 跳过（见render_sync_arg_texts与.ai_changes/0.1/236）。
            # 实参自身的求值代码必须在此输出：本语句不走常规赋值路径，实参中
            # 作为值使用的调用（如 super = P(a, sqrt(x)); 的sqrt）其返回值先落入
            # 临时变量，若只取实参的text，临时变量只被声明而从未赋值，
            # 父类构造收到的是未初始化的实参（见.ai_changes/0.1/196）
            #
            # 但只能取**实参自身的求值**：CallOp.front_text里还含有被调方
            # （父类构造函数）的调用本身，它把这个"新建的父类对象"写进一个临时
            # 变量，超级语句若整段取用，就等于真的构造了一个父类对象、并由语句
            # 末尾的释放代码随即析构它——父类构造体因此执行两次、父类的__del__
            # 对这个临时对象也执行一次（实测100个对象→构造体200次、父类析构100次，
            # 见.ai_changes/0.1/217五）。super语句的语义只是"在本对象上执行父类的
            # 构造方法体"（手册"类继承"），故那个调用必须丢弃。
            # 实参求值本身与普通同步调用同一口径：各实参的值在**书写位置**物化到
            # 临时量（位置实参与关键字实参都按书写顺序，见.ai_changes/0.1/246二.1与
            # 247五·D7），C实参表仍按父类形参声明顺序排列；含转换助手的实参在
            # 调用前提升并同步（见render_sync_arg_texts与.ai_changes/0.1/236）。
            declared_args: list[TypeName] = self._var_value._callee_arg_types
            arg_prelude_text, arg_texts, arg_hoists = \
                self._var_value.materialize_super_call_args(declared_args)
            args: str = ", ".join(arg_texts)
            if args != "":
                args += ", "
            call_text: str = f"{super_new_name}({args}({parent.c_calling_name}){THIS_OBJ_NAME}, listener);"
            # 调用点的保护式同步（见symbol.sync_exc_text）：父类构造中途抛出时
            # 本函数的异常缓存要在此取回，子类构造体随后的语句（成员赋值与写回）
            # 才会被跳过。原先这一支没有取回——父类构造失败后子类照常往下跑，
            # 给一个半成品对象继续写成员、并把未构造完成的它写回给调用方
            # （实测`super = Base(true)`的父类抛出后，子类的`this.d = 2;`仍执行，
            # 见.ai_changes/0.1/220五）。其它调用点（普通调用、自动super调用）都带取回
            sync_text: str = symbol_module.sync_exc_text()
            # 实参求值上报（含转换助手的提升，见上）后父类构造不得执行——与普通
            # 调用点同一写法：实参求值前记下异常快照，以"快照未变"为条件执行
            # （见.ai_changes/0.1/236）。原先无条件执行：`super = Base(boomInt())`
            # 的父类构造仍带着委托失败/未赋值的实参运行（实测NaN转换失败时
            # 父类构造体照常打印"base ctor x=0"）。用快照比较而不是`$$exc为空`：
            # 构造函数体内的try/finally分支上本语句照常执行（与普通调用点同一
            # 理由，见CallOp.exc_before_text）。
            parts: list[str] = []
            exc_before: Optional[str] = None
            if len(self._var_value._arg_list) + len(self._var_value._kwarg_dict) > 0:
                exc_before = self._super_exc_before()
                parts.append(f"{EXCEPTION_T} *{exc_before} = $$exc;")
            if arg_prelude_text != "":
                parts.append(arg_prelude_text)
            if arg_hoists != "":
                parts.append(arg_hoists)
            if exc_before is not None:
                parts.append("\n".join([
                    f"if ($$exc == {exc_before}) {{",
                    "\t" + call_text.replace("\n", "\n\t"),
                    "}"]))
            else:
                parts.append(call_text)
            parts.append(sync_text)
            return "\n".join(parts)
        if self._var_value is None:
            return ""
        if len(self._var) == 1:
            # 单变量赋值：构造值表达式后直接赋值
            # （函数调用已通过返回指针形参直接写入）
            #
            # 多返回值调用的元组值目标（见_is_multi_return_value_assign）例外：
            # 调用不把目标当返回槽位，而是按值构造元组、此处赋给目标（含retain）；
            # 槽位旧值由调用点归还（值不是由被调方写入槽位的）
            multi_return_value: bool = _is_multi_return_value_assign(self._var, self._var_value)
            if isinstance(self._var_value, (CallOp, UnpackExpr)) and not multi_return_value \
                    and not self._void_call_to_slot:
                self._var_value.set_returns(self._var)
            # F3：槽位旧值在写入成功后归还（见_old_slot_texts）。
            # 被调方自己有Viola函数体时（会自己归还）调用点不再归还，避免归还两次。
            # 没有返回值的调用不写槽位（调用点写NULL），故旧值仍由调用点归还。
            if self._value_returns_slot_to_callee(self._var_value) \
                    and not multi_return_value and not self._void_call_to_slot:
                save_decl_text, save_old_text, release_old_text = "", "", ""
            else:
                save_decl_text, save_old_text, release_old_text = self._old_slot_texts(self._var[0])
            if self._var_value.listener_name is not None:
                # 异步赋值：旧值归还要等任务结果（见success_listeners）——
                # 入队处无条件归还会在任务失败时让目标悬空（sec30偶发UAF）。
                # 保存文本仍在求值之前输出；归还文本改由等待点执行。
                # 保存临时量的声明提升到函数体作用域：归还（释放）文本会随
                # 循环回跳清理/块末尾等待输出到本语句所在的嵌套块之外
                # （.ai_changes/0.1/253五：尾递归回跳清理处引用未声明的标识符）。
                save_decl_text = self._hoist_old_slot_decls([save_decl_text])
                release_old_text = ""
            save_old_text = save_decl_text + save_old_text
            # 复合值（对象更新表达式等）内部立即等待异步任务时，写入以"求值期间
            # 没新增异常"为条件：任务失败/更新项失败时目标保留旧值
            # （.ai_changes/0.1/251二.3；探针agExpl251A/p17/p31）
            composite_async: bool = self._var_value.listener_name is None \
                and self._var_value.has_async_wait
            async_guard: Optional[str] = self._async_wait_guard_text() \
                if composite_async else None
            if self._var_value.front_text is not None:
                front_text: str = self._var_value.front_text + "\n"
            else:
                front_text = ""
            if composite_async:
                front_text = self._async_wait_snapshot_text() + "\n" + front_text
            if not isinstance(self._var_value, (CallOp, UnpackExpr)) or multi_return_value \
                    or self._void_call_to_slot:
                # 没有返回值的调用也走这里：调用已在front_text里按语句执行，
                # 此处把NULL写进目标槽位（267.txt二.1答复(c)）
                deref: str = "*" if self._var[0].is_return else ""
                target_type: TypeName = self._var[0].type
                # 类类型的子类值赋给父类变量时补显式C转换（见.ai_changes/0.1/159）；
                # 浮点->整型的隐式转换同样在右值文本里生成运行期检查助手
                converted_text: str = implicit_cast_text(self._var_value, target_type)
                # 失败赋值不得写入转换回退值（.ai_changes/0.1/249二.4、250二.5/二.6）：
                # 浮点->整型的运行期检查助手在NaN/无穷/越界时返回0并上报异常，
                # 整数除法/取模助手在除零/溢出时同样返回回退值；原先这些回退值
                # 直接成为赋值右值——`this.n = (as int32)makeNan();`抛ValueError
                # 之后成员被写成0，旧值5丢失（探针C12）。改为"先转换进临时量、
                # 本语句求值未新增异常才写入"：
                # - 判据看**右值渲染文本**里的助手前缀（与语句级异常同步同一判据，
                #   见symbol.non_call_report_sync_text）：显式转换`(as int32)x`由
                #   CastOp.text生成助手、其return_type已是int32，在赋值层按
                #   float_int_convert_text(value, target)判定会漏掉这条探针；
                #   隐式转换则由implicit_cast_text直接给出助手文本；
                # - 快照比较而不是判空：清理路径（finally/析构）进入本语句时$$exc
                #   与槽位本就持有正在传播的异常，判空会把普通赋值一并跳过；
                # - 写入被跳过时槽位仍指向旧值，_old_slot_texts的归还条件
                #   `$$exc == NULL || slot != old`不成立（新值未写入），旧值保留。
                # 250起按249.txt二.5/二.6的答复推广到**全部目标**：局部量/形参/
                # 模块级变量/返回值槽位/成员目标的失败赋值都不再写回退值。
                # 丢弃变量（`_ = ...`）的值无人读取，仍走普通赋值（少一段守卫）。
                # 转换助手的判据同时看**本语句求值的前代码**：数组/元组的逐元素/
                # 逐成员转换（ArrayConvertExpr/TupleConvertExpr）把助手放在
                # front_text的循环/成员写入里，converted_text只是承载临时量的
                # 赋值。这些转换失败时临时对象只构造了一部分，原先把整块/整个
                # 元组无条件写进目标（数组的未写入元素甚至是未初始化的堆内存，
                # 探针agExpl250B/p30/p31；见.ai_changes/0.1/250五）。
                failed_convert_report: bool = \
                    symbol_module.FLOAT_INT_HELPER_PREFIX in converted_text \
                    or any(name in converted_text for name in symbol_module.INT_DIV_HELPER_PREFIXES) \
                    or symbol_module.FLOAT_INT_HELPER_PREFIX in front_text \
                    or any(name in front_text for name in symbol_module.INT_DIV_HELPER_PREFIXES)
                # 值表达式内部等待了异步任务时（转换表达式包着异步调用），
                # 写入以"本次调用已执行"为条件：调用没执行（实参失败、未入队）
                # 时目标保留旧值；执行了则照常写入转换结果，即使是任务失败后
                # 的部分返回值（.ai_changes/0.1/253二.2回退了251的"整体不写"，
                # 与同步调用失败后保留被调方已写值的口径一致）。
                value_listener: Optional[str] = self._var_value.listener_name
                async_ok: Optional[str] = None if value_listener is None \
                    else f"{value_listener}$$_executed"
                if failed_convert_report and not self._var[0].is_discard:
                    cvt_exc: str = "$$_cvtExc" + str(self._symbol_table.get_counter())
                    cvt_lexc: str = "$$_cvtLexc" + str(self._symbol_table.get_counter())
                    cvt_name: str = "$$_cvt" + str(self._symbol_table.get_counter())
                    write_lines: list[str] = [f"{deref}{self._var[0].name} = {cvt_name};"]
                    retain: str = store_retain_text(
                        deref + self._var[0].name, self._var[0], self._var_value)
                    if retain != "":
                        write_lines.extend(retain.rstrip("\n").split("\n"))
                    guarded_lines: list[str] = [
                        f"{EXCEPTION_T} *{cvt_exc} = $$exc;",
                        f"{EXCEPTION_T} *{cvt_lexc} = listener->exception;",
                    ]
                    if front_text != "":
                        guarded_lines.append(front_text.rstrip("\n"))
                    guarded_lines.append(f"{target_type.c_calling_name}{cvt_name} = {converted_text};")
                    guard_cond: str = f"$$exc == {cvt_exc} && listener->exception == {cvt_lexc}"
                    if async_ok is not None:
                        guard_cond += f" && {async_ok}"
                    guarded_lines.append(f"if ({guard_cond}) {{")
                    guarded_lines.extend("\t" + line for line in write_lines)
                    # 写入被跳过时，转换构造出的临时对象没有交给目标：按编译器
                    # 临时对象的既有方式归还（数组/元组转换的临时量，见
                    # transfers_ownership/transferred_temp）。不归还则每次失败
                    # 赋值泄漏一个数组/元组结构体。
                    transferred: Optional[VariableName] = self._var_value.transferred_temp
                    if transferred is not None and transferred.free_text != "":
                        guarded_lines.append("} else {")
                        guarded_lines.extend("\t" + line for line in transferred.free_text.split("\n"))
                    guarded_lines.append("}")
                    front_text = "\n".join(guarded_lines) + "\n"
                else:
                    write_lines: list[str] = [f"{deref}{self._var[0].name} = {converted_text};"]
                    # 目标槽位自此持有该对象：计一次数（见.ai_changes/0.1/190）
                    retain: str = store_retain_text(
                        deref + self._var[0].name, self._var[0], self._var_value)
                    if retain != "":
                        write_lines.extend(retain.rstrip("\n").split("\n"))
                    write_cond: Optional[str] = async_ok if async_ok is not None else async_guard
                    if write_cond is not None:
                        # 调用没执行（实参失败、未入队；253二.2）或求值期间
                        # 新增异常时写入跳过（目标保留旧值）；转换临时对象
                        # （数组/元组转换）没有交给目标，须在跳过分支归还
                        guarded_write: str = f"if ({write_cond}) {{\n" + \
                                             "\n".join("\t" + line for line in write_lines) + "\n}"
                        transferred: Optional[VariableName] = self._var_value.transferred_temp
                        if transferred is not None and transferred.free_text != "":
                            guarded_write += " else {\n" + \
                                             "\n".join("\t" + line
                                                       for line in transferred.free_text.split("\n")) + "\n}"
                        front_text += guarded_write + "\n"
                    else:
                        front_text += "\n".join(write_lines) + "\n"
            return save_old_text + front_text + release_old_text + self._discard_release_text()
        # 多变量赋值（元组解包）
        self._var_value.set_returns(self._var)
        # 被调方不归还槽位旧值的形状（原生/cpart函数，见_value_returns_slot_to_callee）：
        # 解包把每个目标槽位直接交给被调方写，故调用点在此逐个归还——借出写在调用
        # 之前、归还写在写入成功之后（与单变量分支的F3同一套写法，见_old_slot_texts
        # 与.ai_changes/0.1/231二.6）。局部变量不参与（两段都是空串）
        if self._value_returns_slot_to_callee(self._var_value):
            save_decl_texts, save_old_texts, release_old_texts = "", "", ""
        else:
            old_slot_texts: list[tuple[str, str, str]] = [self._old_slot_texts(var) for var in self._var]
            decl_texts: list[str] = [pair[0] for pair in old_slot_texts]
            save_old_texts = "".join(pair[1] for pair in old_slot_texts)
            release_old_texts = "".join(pair[2] for pair in old_slot_texts)
            save_decl_texts = "".join(decl_texts)
            if self._var_value.listener_name is not None:
                # 异步赋值：归还推迟到等待点、调用已执行时（见success_listeners）；
                # 保存临时量的声明提升到函数体作用域（见单变量分支与253五）
                save_decl_texts = self._hoist_old_slot_decls(decl_texts)
        if self._var_value.listener_name is not None:
            release_old_texts = ""
        if self._var_value.front_text is not None:
            return save_decl_texts + save_old_texts + self._var_value.front_text + "\n" \
                   + release_old_texts + self._discard_release_text()
        return ""

    def _discard_release_text(self) -> str:
        """获取**赋值形式**的丢弃变量（`_ = 值;`）在写入之后立即归还其值的文本。

        丢弃变量名叫`_`、无人可读，其值在写入之后就没有任何持有者需要它，故
        在此立即归还（归零即析构）。声明形式（`Blob _ = Blob(1);`）的丢弃变量
        早已由块级"声明后从未被读取"的释放处理，赋値形式原先**两处都不管**：
        `_ = Blob(k);`生成的对象只分配不释放，尾递归/普通函数里每轮泄漏一个
        （实测96字节/轮，析构体也从不执行，见.ai_changes/0.1/243五·9）。

        每个赋值语句的丢弃变量各有唯一的C名（见add_var_name），故不存在"旧值"
        需要先归还：本语句是它唯一一次写入。值类型不是对象（基本类型）、类型
        尚未完全实例化（auto未推断出）或由用户手动管理内存（unsafe）时无释放
        动作。释放排在赋值之后，写入失败（值表达式上报异常、槽位仍为零值）时
        释放是空操作。
        """
        lines: list[str] = []
        for var in self._var:
            if not var.is_discard or not var.is_object \
                    or not type_is_fully_concrete(var.type) or var.is_unsafe_managed:
                continue
            fee: str = var.free_text
            if fee == "":
                continue
            lines.append(fee)
        if len(lines) == 0:
            return ""
        return "\n" + "\n".join(lines) + "\n"


class OpStmt(Statement):
    """操作语句（表达式语句）。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable) -> None:
        """
        初始化操作语句。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param var_states: 变量状态表。
        """
        super().__init__(src_info, symbol_table, var_states)
        self._expr: Expression = CExpr(src_info, symbol_table)

    def as_async(self) -> "Statement":
        if _calls_unsafe_class_method(self._expr):
            # 语句形式的调用（`async c.bump(1);`）：被调方法的声明类是
            # wrapper/unsafe类时退化为同步（见_calls_unsafe_class_method与
            # .ai_changes/0.1/244二.1的答复(b)）
            return self
        new_stmt = super().as_async()
        new_stmt._expr = self._expr.as_async()
        # 语句形式的异步调用没有赋值目标：被调函数有返回值时按返回值类型
        # 建立丢弃目标，使调用方分配返回元组（见.ai_changes/0.1/138）
        new_stmt._expr.set_discard_returns()
        return new_stmt

    def as_inline(self, inline_mapping: dict[str, str]) -> "Statement":
        new_stmt = copy(self)
        new_stmt._expr = self._expr.as_inline(inline_mapping)
        new_stmt._inline_mapping.update(new_stmt._expr.inline_mapping)
        return new_stmt

    def check_tail_recursive(self, func_name: str) -> "Statement":
        if isinstance(self._expr, CallOp):
            new_stmt = copy(self)
            new_stmt._expr = self._expr.check_tail_recursive(func_name)
            if not _tco_targets_transfer_return_values(new_stmt._expr, []):
                # 多返回值自调用作语句：丢弃的调用没有返回值目标，回跳后末轮结果
                # 留给调用方、与递归版本不同，不转换（见.ai_changes/0.1/240）
                return self
            new_stmt._tail_recursive_mark = new_stmt._expr.tail_recursive_mark
            return new_stmt
        return self

    @property
    def global_init_text(self) -> str:
        result = super().global_init_text
        return result + "\n" + self._expr.global_init_text if self._expr.global_init_text is not None else result

    @property
    def head_text(self) -> Optional[str]:
        self._prepare_discard_returns()
        return self._indent_text(self._expr.head_text) if self._expr.head_text is not None else None

    def _prepare_discard_returns(self) -> None:
        """为语句形式的同步多返回值调用建立丢弃用返回值目标（见.ai_changes/0.1/224二.3）。

        `two(1);`（two返回两个值）这类语句没有赋值目标：原先落到调用表达式的
        惰性返回值临时变量（_ensure_lazy_ret为多返回值造的**一个**元组临时变量），
        按一个返回槽位渲染、生成的C报`too few arguments to function call`。
        与异步的语句形式调用（见CallOp.set_discard_returns）同口径：按声明的
        返回值类型逐个建立丢弃变量。单返回值与无返回值的调用不受影响
        （set_discard_returns内部按个数与同步标志分流），既有产物逐字节不变。
        """
        self._expr.set_discard_returns()

    @property
    def value_expression(self) -> Optional[Expression]:
        """获取本语句携带的值表达式（供函数级清理收集变量用）。"""
        return self._expr

    @property
    def input_variables(self) -> set[VariableName]:
        return self._expr.used_variables

    def insert_finally_stmt(self, finally_stmt: "Statement") -> None:
        pass

    def insert_tail_recursive_stmt(self, stmt: "Statement") -> None:
        # 表达式语句可以是尾递归回跳所在（`f(n-1);` 作为返回值槽位无目标的写法，
        # 见.ai_changes/0.1/221）
        self._register_tco_pre_jump_stmt(stmt)

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Statement":
        new_stmt = copy(self)
        new_stmt._expr = self._expr.instantiation(type_args)
        # 回跳前的附加语句同样实例化（见DeclStmt.instantiation的说明）
        new_stmt._tco_pre_jump_stmts = [
            s.instantiation(type_args) for s in self._tco_pre_jump_stmts]
        return new_stmt

    @property
    def is_finished(self) -> bool:
        return True

    @property
    def new_listeners(self) -> dict[VariableName, str]:
        return {}

    @property
    def deferred_listeners(self) -> list[str]:
        """语句形式的异步调用：登记为在所在块结束时等待其完成。

        async f();作为语句时不产生赋值目标，监听器无处登记（原先
        new_listeners返回空），入队的任务因而无人等待，函数可能在任务
        执行前结束（见.ai_changes/0.1/122）。
        """
        listener: Optional[str] = self._expr.listener_name
        return [listener] if listener is not None else []

    @property
    def restore_listeners(self) -> dict[str, list[str]]:
        """语句形式的异步调用没有返回值目标，没有需要复制的成员。"""
        return {}

    @property
    def release_listeners(self) -> dict[str, list[str]]:
        """释放异步调用由工作线程使用的临时对象。

        语句形式的异步调用没有返回值目标，其返回值对象由返回元组持有
        （见.ai_changes/0.1/192）；实参元组与返回元组的释放同样必须在任务结束后
        （见CallOp.deferred_release_text），故随waitListener之后一并输出。
        归入release_listeners而不是restore_listeners：后者只在"调用已执行"
        时执行（.ai_changes/0.1/253二.2），而元组只要分配了就必须释放，与调用
        是否入队、任务成败都无关——原先放在restore_listeners里，未入队/失败
        的语句形式调用每次都泄漏实参/返回元组
        （探针agExpl251A/p03、p23、p27、p33）。
        """
        listener: Optional[str] = self._expr.listener_name
        if listener is None:
            return {}
        deferred_release: Optional[str] = self._expr.deferred_release_text
        if deferred_release is None or deferred_release.strip() == "":
            return {}
        return {listener: [deferred_release]}

    @property
    def new_variables(self) -> set[VariableName]:
        return set()

    def optimize(self) -> "Statement":
        self._expr = self._expr.optimize()
        return self

    @property
    def outer_text(self) -> Optional[str]:
        if self._expr is None:
            raise CompilerException("OpStmt is not finished.", self._src_info)
        self._prepare_discard_returns()
        result = "\n".join(filter(lambda x: x is not None, [super().outer_text, self._expr.outer_text]))
        if result == "":
            return None
        return result

    def set_expr(self, expr: Expression) -> None:
        """设置操作语句的表达式。"""
        expr.validate()
        self._expr = expr

    def substitute(self, const_vars: dict[VariableName, Expression]) -> "Statement":
        self._expr = self._expr.substitute(const_vars)
        return self

    @property
    def variables_states(self) -> dict[VariableName, VariableState]:
        return {}

    @property
    def _inner_text(self) -> str:
        self._push_tco_pre_jump_stmts()
        self._prepare_discard_returns()
        results = list(filter(lambda x: x is not None, [self._expr.front_text, self._expr.release_text]))
        return "\n".join(results)


class ReturnStmt(Statement):
    """返回语句。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable) -> None:
        """
        初始化返回语句。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param var_states: 变量状态表。
        """
        super().__init__(src_info, symbol_table, var_states)
        self._finally_stmt_list: list[Statement] = []
        # 包含本语句的try（带finally子句）插入的"把控制流交给该try的finally体"的
        # 语句（见TryStmt.set_finally_stmt）。与_finally_stmt_list分开保存：
        # 那些清理语句由所属语句块在finally子句解析完成之后才插入，若与本表同列，
        # 本表末尾的goto会使其全部不可达（见.ai_changes/0.1/205）。
        self._return_path_stmt_list: list[Statement] = []

    def as_async(self) -> "Statement":
        return super().as_async()

    def as_inline(self, inline_mapping: dict[str, str]) -> "Statement":
        new_stmt = copy(self)
        new_stmt._inline_mapping = inline_mapping
        for i, finally_stmt in enumerate(self._finally_stmt_list):
            self._finally_stmt_list[i] = finally_stmt.as_inline(new_stmt.inline_mapping)
            new_stmt.inline_mapping.update(new_stmt._finally_stmt_list[i].inline_mapping)
        for i, return_path_stmt in enumerate(self._return_path_stmt_list):
            self._return_path_stmt_list[i] = return_path_stmt.as_inline(new_stmt.inline_mapping)
            new_stmt.inline_mapping.update(new_stmt._return_path_stmt_list[i].inline_mapping)
        return new_stmt

    def check_tail_recursive(self, func_name: str) -> "Statement":
        return self

    @property
    def drop_out(self) -> bool:
        return True

    @property
    def global_init_text(self) -> str:
        return super().global_init_text

    @property
    def head_text(self) -> Optional[str]:
        return None

    @property
    def input_variables(self) -> set[VariableName]:
        return set()

    def insert_finally_stmt(self, finally_stmt: "Statement") -> None:
        self._finally_stmt_list.append(finally_stmt)

    def insert_return_stmt(self, return_stmt: "Statement") -> None:
        self._return_path_stmt_list.append(return_stmt)

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Statement":
        new_stmt = copy(self)
        # 收集子语句须用字节码循环而非map/filter：经C层的回调在递归下降路径上占着C栈帧（见.ai_changes/0.1/213）
        new_stmt._finally_stmt_list = [
            finally_stmt.instantiation(type_args) for finally_stmt in self._finally_stmt_list]
        new_stmt._return_path_stmt_list = [
            return_path_stmt.instantiation(type_args) for return_path_stmt in self._return_path_stmt_list]
        return new_stmt

    @property
    def is_finished(self) -> bool:
        return True

    @property
    def new_listeners(self) -> dict[VariableName, str]:
        return {}

    @property
    def new_variables(self) -> set[VariableName]:
        return set()

    def optimize(self) -> "Statement":
        self._finally_stmt_list = [finally_stmt.optimize() for finally_stmt in self._finally_stmt_list]
        self._return_path_stmt_list = [stmt.optimize() for stmt in self._return_path_stmt_list]
        return self

    @property
    def outer_text(self) -> Optional[str]:
        return None

    @property
    def variables_states(self) -> dict[VariableName, VariableState]:
        return {}

    @property
    def _inner_text(self) -> str:
        # 收集子语句文本须用字节码循环而非map/filter：经C层的回调在递归下降路径上占着C栈帧（见.ai_changes/0.1/213）
        finally_statements: list[Statement] = self._finally_stmt_list
        if len(self._return_path_stmt_list) > 0:
            # return位于带finally的try里：退出路径的等待不能抢在finally体之前
            # （见.ai_changes/0.1/254五·255.7）。finally体里的首次使用处有自己的
            # 等待点（237口径）；提前等待会把任务异常先取进$$exc、把异步变量
            # 写成零值，finally里随后读到的只是0，且首用处的等待因调用已取回
            # 而变成空操作——任务异常与finally后续语句的先后关系被颠倒。
            # 与ThrowStmt对_is_exit_wait的剔除同一口径（见.ai_changes/0.1/247五·2）。
            finally_statements = [
                stmt for stmt in self._finally_stmt_list
                if not getattr(stmt, "_is_exit_wait", False)]
        finally_text: str = "\n".join(finally_stmt.text for finally_stmt in finally_statements)
        if finally_text != "":
            finally_text += "\n"
        # 所属try的finally体（见TryStmt.set_finally_stmt）：位于上面那些清理语句
        # 之后、末尾的goto之前——那些清理语句的插入时机晚于本表，放在末尾的goto
        # 之后会不可达（见.ai_changes/0.1/205）。
        return_path_text: str = "\n".join(stmt.text for stmt in self._return_path_stmt_list)
        if return_path_text != "":
            return_path_text += "\n"
        # 跳到函数级清理标签而不是用C的return：函数级统一释放（CleanupBlock）就
        # 输出在该标签处，用C的return会跳过它——只由函数级清理释放的变量（如作为
        # 实参的调用结果临时变量）在带return的函数中不被释放（见.ai_changes/0.1/196）。
        # 返回值经指针形参写入，与C的return等价。
        return finally_text + return_path_text + f"goto {FUNCTION_CLEANUP_LABEL};"


class ThrowStmt(Statement):
    """抛出异常语句。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable) -> None:
        """
        初始化抛出异常语句。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param var_states: 变量状态表。
        """
        super().__init__(src_info, symbol_table, var_states)
        self._to_throw_expr: Optional[Expression] = None
        self._finally_stmt_list: list[Statement] = []
        # "抛出零值异常"兜底上报文本里的C名（数据数组/静态字符串/异常槽位，
        # 见_null_throw_report_text）：只在首次渲染时按符号表计数器取一次
        self._null_throw_names: Optional[tuple[str, str, str]] = None

    def as_async(self) -> "Statement":
        return super().as_async()

    def as_inline(self, inline_mapping: dict[str, str]) -> "Statement":
        new_stmt = copy(self)
        new_stmt._to_throw_expr = self._to_throw_expr.as_inline(inline_mapping)
        new_stmt._inline_mapping.update(new_stmt._to_throw_expr.inline_mapping)
        for i, finally_stmt in enumerate(self._finally_stmt_list):
            self._finally_stmt_list[i] = finally_stmt.as_inline(new_stmt.inline_mapping)
            new_stmt.inline_mapping.update(new_stmt._finally_stmt_list[i].inline_mapping)
        return new_stmt

    def check_tail_recursive(self, func_name: str) -> "Statement":
        return self

    @property
    def drop_out(self) -> bool:
        return True

    @property
    def global_init_text(self) -> str:
        result = super().global_init_text
        return result + "\n" + self._to_throw_expr.global_init_text if self._to_throw_expr.global_init_text is not None else result

    @property
    def head_text(self) -> Optional[str]:
        return self._indent_text(self._to_throw_expr.head_text)

    @property
    def input_variables(self) -> set[VariableName]:
        result: set[VariableName] = set(self._to_throw_expr.used_variables)
        for finally_stmt in self._finally_stmt_list:
            result |= finally_stmt.input_variables
        return result

    @property
    def used_variables(self) -> set[VariableName]:
        result: set[VariableName] = set(self._to_throw_expr.used_variables)
        for finally_stmt in self._finally_stmt_list:
            result |= finally_stmt.used_variables
        return result

    @property
    def declared_variables(self) -> set[VariableName]:
        result: set[VariableName] = set()
        for finally_stmt in self._finally_stmt_list:
            result |= finally_stmt.declared_variables
        return result

    def insert_finally_stmt(self, finally_stmt: "Statement") -> None:
        """把清理语句插到throw之前；finally的"暂存异常归还"与退出路径的等待除外。

        其余清理语句（退出路径上的释放、catch上下文的挂接）照常插在throw之前；
        但**退出路径的等待**不能走这条路（见.ai_changes/0.1/247五·2）：throw的异常
        先经同一try的catch/finally分发，子句里的首次使用处应当执行自己的等待点
        （237口径）；等待若提前到throw之前，任务异常会在throw之前被取出并发布到
        $$exc（随后被用户异常suppress成上下文），异步变量也在catch使用之前就被
        赋值/消费，catch里读到的只是零值——实测`async a=boom(); try { throw
        Exception("sync"); } catch { int32 v = a; }`编译为"先等待、再抛"，
        catch打印v=0。任务异常未在任何等待点抛出的路径（如未捕获的throw一路
        离开函数）仍由块末尾/进程退出的兜底报告负责（238口径，异常不丢弃）。
        但finally暂存异常的归还语句（见FinallyStmt.set_stmt）不能走这条路：
        它会把进入finally时暂存的异常写回$$exc（"暂存槽位还在手上"的分支），而
        被抛表达式的求值就在本语句之后——用户异常类的构造入口见$$exc非空即按
        "异常在飞"短路，构造出的新异常既不初始化也不写出结果槽位，ThrowStmt
        因而读不到被抛对象：新异常被丢弃、对象泄漏（实测
        `try { throw RuntimeException("orig"); } finally { throw RuntimeException("ff"); }`
        只报orig）。体经throw退出时体末的合并已把暂存者挂到本次抛出者上
        （见FinallyStmt._inner_text），故这里直接丢弃该语句即可。
        """
        if getattr(finally_stmt, "_is_park_restore", False):
            return
        if getattr(finally_stmt, "_is_exit_wait", False):
            # 退出路径的等待不放在throw之前（见上面docstring与.ai_changes/0.1/247五·2）
            return
        self._finally_stmt_list.append(finally_stmt)

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "ThrowStmt":
        new_stmt = copy(self)
        new_stmt._to_throw_expr = self._to_throw_expr.instantiation(type_args)
        new_stmt._finally_stmt_list = [
            finally_stmt.instantiation(type_args) for finally_stmt in self._finally_stmt_list]
        return new_stmt

    @property
    def is_finished(self) -> bool:
        return self._to_throw_expr is not None

    @property
    def new_listeners(self) -> dict[VariableName, str]:
        result: dict[VariableName, str] = {}
        for finally_stmt in self._finally_stmt_list:
            result.update(finally_stmt.new_listeners)
        return result

    @property
    def new_variables(self) -> set[VariableName]:
        result: set[VariableName] = set()
        for finally_stmt in self._finally_stmt_list:
            result |= finally_stmt.new_variables
        return result

    def optimize(self) -> "Statement":
        # 抛出表达式同样要优化（见.ai_changes/0.1/264五·D28）：原先只优化finally体，
        # `throw ValueError([] == [] ? "x" : "y");`里的空数组折叠从不执行，
        # 渲染出未定义的空数组C类型（C阶段use of undeclared identifier）；
        # `[].length()`等新折叠同样受影响。
        throw_expr: Optional[Expression] = getattr(self, "_to_throw_expr", None)
        if throw_expr is not None:
            self._to_throw_expr = throw_expr.optimize()
        self._finally_stmt_list = [finally_stmt.optimize() for finally_stmt in self._finally_stmt_list]
        return self

    @property
    def value_expression(self) -> Optional[Expression]:
        """抛出的异常表达式不参与"携带值表达式"的收集（恒为None）。

        抛出表达式求值期间建立的临时量（如`throw Exception("m" + i.toString())`中
        承载toString结果与拼接结果的变量）由本语句自己的_temp_release_variables
        释放（见.ai_changes/0.1/207五.1）。此处若把它当作携带值表达式交给基类，两条
        "按表达式收集临时变量"的既有路径都会收下它：
        - Statement._temp_release_text（本语句末尾的释放，正是本次要补的那条）；
        - SqDef._cleanup_variables（函数退出处的统一释放）。后者会连**结果承载
          变量**一起收下——它的那一次计数已经转给传播槽位，函数退出处再释放一次
          就把正在传播的异常析构掉（实测`throw Exception(x)`位于函数体直接作用域
          时，调用方读到已释放的异常，随后在堆上出现0xC0000374堆损坏）。
        故保持改动前的None，只由_temp_release_variables精确给出该释放的变量集合。
        """
        return None

    @property
    def _temp_release_variables(self) -> list[VariableName]:
        """获取本语句释放的临时量：抛出表达式的临时量去掉结果承载者。

        结果承载者（顶层表达式自身声明的临时量，即CallOp的_lazy_ret_temp）就是
        $$thrown所取的变量：它的那一次计数已经随`listener->exception = $$thrown`
        归传播槽位所有，再释放会提前析构正在传播的异常（见_inner_text中"抛出的
        对象由正在传播的异常槽位持有"的说明）。其余临时量（实参位置上的调用结果、
        拼接结果等）与普通语句一样必须归还，否则每次抛出都泄漏一批对象
        （见.ai_changes/0.1/207五.1）。

        顶层表达式自身不带这类临时量时不释放任何临时量：此时传播槽位并未接走
        谁的计数（`throw e`、`throw err.member`等借用形态另按retain取得自己的一份），
        释放子表达式留下的临时量可能把仍在传播的对象一起析构掉；这类形态的临时量
        数量也远少于所有权转移的形态（结果本身就是一次调用），维持原状。

        结果承载者除按需建立的_lazy_ret_temp外，还有**显式给出**的返回值目标
        （见CallOp.set_returns）——编译器生成的"转换失败"异常即是这种形态（见
        CastOp.__make_throw_stmt）：那个目标变量就是$$thrown所取者，其计数同样
        已转给传播槽位，必须一并计入kept。不并的话_own_declared_temporaries为空
        （承载者不是_lazy_ret_temp）、下面的短路会让整条释放路径失效，抛出表达式
        里其余临时量每抛一次泄漏一份：实测转换失败路径每次抛出泄漏一个
        viola$lang$string结构体（消息字面量，2000轮净增80000字节，
        见.ai_changes/0.1/215）。
        """
        if self._to_throw_expr is None:
            return []
        kept: set[str] = {var.name for var in self._to_throw_expr._own_declared_temporaries}
        # 返回类型不是CallOp的抛出表达式没有该属性（借用形态，见上）：按无显式目标处理
        kept |= {var.name for var in getattr(self._to_throw_expr, "returns_list", [])}
        if len(kept) == 0:
            return []
        return [var for var in self._to_throw_expr.declared_temporaries if var.name not in kept]

    @property
    def outer_text(self) -> Optional[str]:
        if self._to_throw_expr is None:
            raise CompilerException("ThrowStmt is not finished.", self._src_info)
        result = "\n".join(filter(lambda x: x is not None, [super().outer_text, self._to_throw_expr.outer_text]))
        if result == "":
            return None
        return result

    def set_expr(self, expr: Expression) -> None:
        """设置抛出的异常表达式。"""
        expr.validate()
        # noinspection PyTypeChecker
        if not expr.return_type.convertible_to(ExceptionTypeName, self._symbol_table.symbols):
            raise CompilerException(
                f"Type {symbol_module.display_type_name(expr.return_type, self._symbol_table)} "
                f"cannot be thrown.", self._src_info)
        self._to_throw_expr = expr

    def substitute(self, const_vars: dict[VariableName, Expression]) -> "Statement":
        self._to_throw_expr = self._to_throw_expr.substitute(const_vars)
        self._finally_stmt_list = [
            finally_stmt.substitute(const_vars) for finally_stmt in self._finally_stmt_list]
        return self

    @property
    def variables_states(self) -> dict[VariableName, VariableState]:
        return {}

    def _null_throw_report_text(self) -> list[str]:
        """抛出表达式的值为NULL且求值未上报异常时的兜底上报（见.ai_changes/0.1/237五·D7）。

        零值异常对象（未赋值的异常变量/成员等）参与`throw`时，`$$thrown`为NULL而
        `listener->exception`也是NULL（求值本身没抛出）：原先直接
        `listener->exception = $$thrown;`把异常槽位置空——这条throw被**静默吞掉**、
        后续语句照常执行（实测探针p13）。手册"任何被引发的异常都不会被丢弃"，故按
        CPython的`raise None`口径上报`TypeError`（文本与CPython逐字一致：
        `exceptions must derive from BaseException`）。

        直接用运行库符号（`viola$lang$exception$TypeError$__new__$_0`在runtime.h
        声明、由运行库给出），不依赖用户是否`import viola.lang.exception`；消息用
        **静态**字符串（数据在静态区、不分配不释放，析构对它的递减永远不会归零），
        故这段不含任何释放路径。
        """
        names: Optional[tuple[str, str, str]] = self._null_throw_names
        if names is None:
            counter: str = self._symbol_table.get_counter()
            names = (f"$$_{counter}$data", f"$$_{counter}$text", f"$$_{counter}$exc")
            self._null_throw_names = names
        data_name, text_name, exc_name = names
        message: str = "exceptions must derive from BaseException"
        units: list[int] = _Mark._utf16_units(message)
        return [
            "\tif ($$thrown == NULL && listener->exception == NULL) {",
            f"\t\tstatic viola$lang$uint16 {data_name}[] = {{{', '.join(map(str, units))}}};",
            f"\t\tstatic viola$lang$string {text_name} = "
            f"{{1, NULL, (viola$lang$ptr)&viola$lang$type$string$$tag, {len(units)}, "
            f"{data_name}, 1}};",
            f"\t\t{EXCEPTION_T} *{exc_name} = NULL;",
            f"\t\tviola$lang$exception$TypeError$__new__$_0(&{text_name}, "
            f"(viola$lang$exception$TypeError **)&{exc_name}, listener);",
            f"\t\tif ({exc_name} != NULL) {{",
            f"\t\t\t{exc_name}->$file = {source_file_literal(self._src_info)};",
            f"\t\t\t{exc_name}->$line = {self._src_info.lineno};",
            "\t\t}",
            # 改写$$thrown（而不是直接写listener->exception）：本段之后的publish
            # 会以$$thrown为准发布（见_inner_text），直接写槽位会被它覆盖为NULL
            f"\t\t$$thrown = {exc_name};",
            "\t}",
        ]

    @property
    def _inner_text(self) -> str:
        # 收集子语句文本须用字节码循环而非map/filter：经C层的回调在递归下降路径上占着C栈帧（见.ai_changes/0.1/213）
        finally_text: str = "\n".join(finally_stmt.text for finally_stmt in self._finally_stmt_list)
        if finally_text != "":
            finally_text += "\n"
        # 退出路径上的等待（finally_text）会先取回任务异常并写入listener->exception：
        # 直接覆盖会使该异常既不被报告也不被释放。已有异常在传播时把本次抛出的
        # 异常挂到其被抑制异常链上，两者都会由what()一并报告
        # （见.ai_changes/0.1/196二.6）。
        #
        # 主异常的选取（见.ai_changes/0.1/197一.2）：throw语句显式抛出的异常为主，
        # 已在传播的异常挂到它的被抑制异常链上。已传播者多来自更早的语句取回的
        # 异步任务异常，而"用户明确抛出的那个"才是阅读时直觉上的主异常
        # （如`async fail(); throw Exception("primary");`应以primary为主）。
        # 本次抛出表达式的求值自身失败时（$$thrown为NULL）保持已传播者不变：
        # 此时没有"本次抛出的异常"，把空指针挂上链会丢失原有异常。
        #
        # 抛出的对象在语言层面一律按基类Exception使用（$$thrown与
        # listener->exception都是基类类型的槽位，见EXCEPTION_T），而表达式的静态
        # 类型可以是任何异常子类（如viola.lang.exception.RuntimeException）：
        # 子类指针赋给基类指针在C层是安全的（子类结构体以父类的完整布局开头），
        # 但C编译器对隐式赋值报-Wincompatible-pointer-types，故按源类型与基类
        # 类型补一个显式C转换（与expression.py的implicit_cast_prefix同一做法，
        # 见.ai_changes/0.1/205一.3(a)）。源类型已是基类时空串，文本不变。
        throw_cast: str = implicit_cast_prefix(self._to_throw_expr.return_type, ExceptionTypeName)
        # 抛出的对象由"正在传播的异常"槽位（$$exc与listener->exception）持有。
        # 表达式自带语句级临时变量承载结果时（`throw Exception("...")`、`throw f()`，
        # 临时变量由CallOp按需建立，见_ensure_lazy_ret），那个临时变量不被释放、
        # 它承载的那一次计数直接转给传播槽位（与赋值的所有权转移同理，见开发疑问
        # 记录190）；而变量、成员读取等只是借用了别处槽位已持有的对象（catch体内
        # `throw e`重抛、`throw this.err`），传播槽位须另持一份，故先retain——
        # 否则catch处理器的收尾释放（catch变量归还它那一次计数，见CatchStmt）会把
        # 仍在传播的对象析构掉，$$exc/listener->exception成为悬垂指针，外层的
        # 异常检查读$$exc->$$vtable时即崩（见.ai_changes/0.1/206一）。
        #
        # 借来的对象先绑到$$thrown上再retain：retain要取$refCount的地址，而抛出
        # 表达式的C文本不一定是可寻址的左值（函数调用、条件表达式等）。
        thrown_decl: str = f"{EXCEPTION_T} *$$thrown = {throw_cast}{self._to_throw_expr.text};"
        transfer: bool = len(self._to_throw_expr.declared_temporaries) > 0
        thrown_retain: list[str] = [] if transfer else retain_text("$$thrown").split("\n")
        # 已被挂到链上的那个异常（改写$$exc之前的旧值）：suppress为链表计了一次数
        # （链表持有，由主异常的析构负责释放），而传播槽位随即改指新异常、不再
        # 持有旧值，旧值原先的那一次计数要在此归还——不归还的话这次计数永远留着，
        # 被抑制的异常连同它的message随链一起泄漏（见.ai_changes/0.1/206一）。
        # 归还放在retain之后：抛出的表达式与正在传播者是同一对象时（重抛正在传播
        # 的那个异常），retain为传播槽位补的那一次计数正好被这里的归还抵掉，
        # 对象仍由传播槽位持有，不会提前析构。
        suppressed_release: str = release_text(
            "$$exc", f"{destructor_name(ExceptionTypeName)}($$exc, listener);")
        # 抛出位置（见.ai_changes/0.1/216二.6）：$file/$line在编译期已知（本语句的
        # src_info——用户`throw`、以及CastOp.__make_throw_stmt生成的"转换失败"抛出
        # 都走本语句，故两者的位置口径一致），此处把它写进**本次抛出的那个**异常。
        # 只写一次：$line已非0（该异常已被抛出过一次，本次是catch体内的重抛）时
        # 保留原位置不覆盖——重抛点上给出的是"处理该异常的位置"，追溯错误来源要的
        # 是**首次**抛出点（catch体内`throw e`照旧报e原本的位置）；运行库上报点抛出
        # 的异常没有位置（$line == 0），重抛时正好补上重抛点的位置。
        # $file是静态C字符串字面量（见symbol.source_file_literal），不分配内存、
        # 不参与引用计数（见runtime.h该字段的说明）。
        # 被抑制的那条（$$exc）不动：它保留自己的位置，好让"主异常 + suppressed链"
        # 各自报出各自的位置。
        location_write: str = "\n".join([
            f"if ($$thrown->$line == 0) {{",
            f"\t$$thrown->$file = {source_file_literal(self._src_info)};",
            f"\t$$thrown->$line = {self._src_info.lineno};",
            "}"
        ])
        # 本语句位于catch体内时（渲染期上下文栈给出catch变量的C名，见其说明与
        # .ai_changes/0.1/229一.34）：正在处理的异常虽然已被子句前导清出传播槽位
        # （$$exc与listener->exception都置空，这是必须的——否则体内第一条语句就会
        # 把它当成本次调用抛出的异常），但它仍是"处理中"的那条，本次抛出的新异常
        # 要把它挂成上下文链。故这里改走raiseWithContext（借来的上下文，由它按需
        # 计数），与CPython"catch体内抛出新异常时旧异常进__context__"同一形状。
        # 不在catch体内时保持原样（直接装填槽位）。
        # $$thrown为NULL（抛出表达式的求值自身失败）时与改前一致：槽位置空。
        handled: Optional[tuple[str, TypeName]] = handled_exception()
        if handled is None:
            publish: list[str] = ["\tlistener->exception = $$thrown;"]
        else:
            # catch变量可能是异常子类，而context形参按基类声明：补显式C转换
            # （与CatchStmt._inner_text的catch_cast同一手法；gcc 14+对隐式赋值
            # 是错误、clang只告警，WSL实测拦下过，见.ai_changes/0.1/229三.1）
            handled_cast: str = implicit_cast_prefix(handled[1], ExceptionTypeName)
            publish = [
                "\tif ($$thrown != NULL) {",
                f"\t\t{RAISE_WITH_CONTEXT_EXC_FUNC}(listener, $$thrown, {handled_cast}{handled[0]});",
                "\t} else {",
                "\t\tlistener->exception = $$thrown;",
                "\t}"
            ]
        result: list[str] = list(filter(lambda x: x is not None, [
            self._to_throw_expr.front_text,
            "if ($$exc != NULL) {",
            f"\t{thrown_decl}",
            "\tif ($$thrown != NULL) {",
            *map(lambda line: "\t\t" + line, location_write.split("\n")),
            f"\t\t{SUPPRESS_EXC_FUNC}($$thrown, $$exc);",
            *map(lambda line: "\t\t" + line, thrown_retain),
            *map(lambda line: "\t\t" + line, suppressed_release.split("\n")),
            "\t\t$$exc = $$thrown;",
            "\t\tlistener->exception = $$exc;",
            "\t}",
            "} else {",
            f"\t{thrown_decl}",
            "\tif ($$thrown != NULL) {",
            *map(lambda line: "\t\t" + line, location_write.split("\n")),
            "\t}",
            *map(lambda line: "\t" + line, thrown_retain),
            # 值为NULL且求值未上报异常（零值异常对象）时先兜底上报TypeError，
            # 否则下面的publish会把异常槽位置空、throw被静默吞掉（见D7）
            *self._null_throw_report_text(),
            *publish,
            # 同步更新本函数的异常缓存，使后续语句的异常检查生效
            "\t$$exc = listener->exception;",
            "}"
        ]))
        return finally_text + "\n".join(result)


def _c_part_texts_in_block(block: "Statement") -> list[str]:
    """收集该语句（含嵌套语句）里的全部用户`cpart`文本（见.ai_changes/0.1/212二.5）。

    递归方式与definition._walk_statements一致：按语句对象持有的字段下探，
    不依赖具体语句类型（definition侧的同一遍历因为它需要BlockStmt.optimize
    的入口而留在那里，此处是给BlockStmt.finish收集捕获量用的轻量版本）。
    """
    texts: list[str] = []
    seen: set[int] = set()
    stack: list[Statement] = [block]
    while stack:
        stmt: Statement = stack.pop()
        if id(stmt) in seen:
            continue
        seen.add(id(stmt))
        if isinstance(stmt, CStmt):
            text: Optional[str] = stmt.c_part_text
            if text is not None:
                texts.append(text)
        for value in vars(stmt).values():
            if type(value) in Statement._stmt_types:
                stack.append(value)
            elif isinstance(value, list):
                stack.extend(x for x in value if type(x) in Statement._stmt_types)
    return texts


def _mentioned_in_c_part(var: VariableName, c_part_texts: list[str]) -> bool:
    """判断局部变量是否被任一用户`cpart`文本提到过（见.ai_changes/0.1/210二.5）。

    提到过就不参与常量折叠（见BlockStmt.optimize）：被折叠的变量其声明与赋值都
    不输出，而cpart是用户手写的C文本、编译器插不进任何替代，C编译只好报
    `use of undeclared identifier`。

    判据按**完整标识符**出现在文本里。前两个候选取自用户**书写**的名字（与
    CStmt.c_part_name_mapping的左侧同源）：撞C关键字的名字写`名$c`（见
    mangle_c_keyword），其余写源码名；再查C名本身（嵌套块内声明的变量其C名
    是唯一名，见DeclStmt.add_var）——两者不同时映射表会把书写的名字替成C名
    （见.ai_changes/0.1/199一.4），相同则是"直接书写即可"的情形。多查不会误伤：
    只是让折叠更保守（见.ai_changes/0.1/210二.5）。

    :param var: 待判断的局部变量。
    :param c_part_texts: 所属函数体内全部用户cpart文本（见SqDef._c_part_texts）。
    :return: 文本里提到过该变量时为True。
    """
    for text in c_part_texts:
        if _contains_c_identifier(text, mangle_bare_c_name(var.raw_name)):
            return True
        if _contains_c_identifier(text, var.name):
            return True
        if var.raw_name != var.name and _contains_c_identifier(text, var.raw_name):
            return True
    return False


# C的赋值运算符（长在前：先试`<<=`再试`=`，见_is_c_part_slot_write）
_C_ASSIGN_OPERATORS: tuple[str, ...] = (
    "<<=", ">>=", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", "=")


def _written_in_c_part(var: VariableName, c_part_texts: list[str]) -> bool:
    """判断局部变量是否被任一用户`cpart`文本**写入**过（见.ai_changes/0.1/232二.2）。

    与_mentioned_in_c_part（"提到过"）的区别见_is_c_part_slot_write：返回值
    槽位在`cpart sq`里是**指针形参**（`T *r`），体里只有`*r = ...;`这样的
    赋值才把结果写进槽位；仅仅提到（读取、取地址、`(void)r;`）不写。

    这项检查是`cpart sq`函数必需的前提：这种函数的调用点按"被调方不归还
    槽位旧值"处理（符号表条目的`cbody`标记，见FunctionName.is_c_part_body与
    .ai_changes/0.1/231二.6），调用点在调用后按`$$exc == NULL`归还**旧值**——
    体若没写槽位，槽位此刻仍指向那个旧值，归还之后槽位悬空（后续读取或析构
    二次释放）。空体与"提前return而未写槽位"这两种形状原先能编过，正是靠
    这项检查在编译期拒绝（前者本就被"提到过"判据拦下，见.ai_changes/0.1/231）。

    :param var: 待判断的局部变量（返回值槽位）。
    :param c_part_texts: 所属函数体内全部用户cpart文本（见SqDef._c_part_texts）。
    :return: 文本里写入过该变量时为True。
    """
    for text in c_part_texts:
        if _is_c_part_slot_write(text, mangle_bare_c_name(var.raw_name)):
            return True
        if _is_c_part_slot_write(text, var.name):
            return True
        if var.raw_name != var.name and _is_c_part_slot_write(text, var.raw_name):
            return True
    return False


def _is_c_part_slot_write(text: str, name: str) -> bool:
    """判断C文本里是否存在对槽位指针name的一次写入（见_written_in_c_part）。

    接受的写法：`*name = ...`、`(*name) = ...`与复合赋值（`*name += ...`）。
    `**name = ...`不算（写的是槽位所指对象的内容，不是槽位本身）；右边的
    `==`是相等比较、不算赋值；`name[0] = ...`这类下标写法与"把槽位指针传给
    别的C函数写入"（`helper(name)`）同样不算——这两形状不再能编过，须改写成
    `*name = ...`（见.ai_changes/0.1/232二.2的答复"体必须写返回槽位"）。
    """
    index: int = text.find(name)
    while index >= 0:
        before: str = text[index - 1] if index > 0 else ""
        after_index: int = index + len(name)
        after: str = text[after_index] if after_index < len(text) else ""
        if not _is_c_identifier_part(before) and not _is_c_identifier_part(after):
            if _is_slot_assign_at(text, index, after_index):
                return True
        index = text.find(name, index + 1)
    return False


def _is_slot_assign_at(text: str, start: int, end: int) -> bool:
    """判断文本中位于[start, end)的标识符是否处于"槽位赋值"的上下文（见_is_c_part_slot_write）。

    左边：跳过空白与一层配对的括号后必须是`*`，且`*`之前不能再有`*`
    （`**name`写的是所指对象的内容）；右边：跳过空白与配对的`)`后必须是
    赋值运算符（`==`除外）。
    """
    whitespace: str = " \t\r\n"
    left: int = start - 1
    while left >= 0 and text[left] in whitespace:
        left -= 1
    paren_closed: bool = False
    if left >= 0 and text[left] == ")":
        paren_closed = True
        left -= 1
        while left >= 0 and text[left] in whitespace:
            left -= 1
    if left < 0 or text[left] != "*":
        return False
    if left - 1 >= 0 and text[left - 1] == "*":
        return False
    right: int = end
    while right < len(text) and text[right] in whitespace:
        right += 1
    if paren_closed and right < len(text) and text[right] == ")":
        right += 1
        while right < len(text) and text[right] in whitespace:
            right += 1
    for op in _C_ASSIGN_OPERATORS:
        if text.startswith(op, right):
            return not (op == "=" and text.startswith("==", right))
    return False


def _optimize_child(stmt: "Statement", c_part_texts: Optional[list[str]]) -> "Statement":
    """优化一条子语句，并把用户的cpart文本传给"体内含块"的子语句。

    只有 BlockStmt/CondStmt/CatchStmt/FinallyStmt/TryStmt 接受该参数（见
    Statement.optimize）：cpart块除了直接位于某个块里，还可能位于分支体或
    try/catch/finally体内，不逐层传下去就会漏掉常量折叠的守卫（见开发疑问
    记录211五：`try { int32 local = 42; cpart { ... } }`里local的声明被折叠
    删除、cpart引用到未声明的标识符）。
    :param stmt: 待优化的子语句（可为None：try语句的finally体是可选的）。
    :param c_part_texts: 所属函数体内全部用户cpart文本（可为空）。
    :return: 优化后的子语句（stmt为None时仍为None）。
    """
    if stmt is None:
        return None
    if isinstance(stmt, (BlockStmt, CondStmt, CatchStmt, FinallyStmt, TryStmt)):
        return stmt.optimize(c_part_texts)
    return stmt.optimize()


def _is_c_identifier(name: str) -> bool:
    """判断名称能否作为C层的标识符（宏名或宏体）。

    允许`$`：本项目的命名方案以`$`作分隔符（见.ai_changes/0.1/199二.13），
    被改名的局部变量其C名形如`<源码名>$<序号>`。非ASCII字符一律不合法
    （`str.isalpha`对中文等返回真，故逐字符判isascii）。
    """
    if name == "":
        return False
    if not (name[0].isascii() and (name[0].isalpha() or name[0] in "_$")):
        return False
    return all(map(_is_c_identifier_part, name[1:]))


def _is_c_identifier_part(char: str) -> bool:
    """判断单个字符能否作为C标识符的组成部分。

    空串（文本边界，调用方以此表示"没有相邻字符"）不是组成部分，
    故视为边界。
    """
    if char == "":
        return False
    return char.isascii() and (char.isalnum() or char in "_$")


def _contains_c_identifier(text: str, name: str) -> bool:
    """判断文本中是否出现完整的标识符name（前后相邻字符不构成标识符的一部分）。

    不能退化为子串判断（`name in text`）：调用结果临时变量的C名形如`$$_N`
    （见SymbolTable.get_counter），而`$$_N`常是`$$_NN`、`$$exc_before$$$_Nx`
    等其它名字的前缀，子串判断会把根本未被渲染的变量误判为"已渲染"，于是为
    不存在的C变量生成释放语句（见.ai_changes/0.1/204五）。同一块内被改名过的
    局部变量也可能出现同样的前缀关系（见.ai_changes/0.1/199二.13）。
    """
    if name == "":
        return False
    index: int = text.find(name)
    while index >= 0:
        before: str = text[index - 1] if index > 0 else ""
        after_index: int = index + len(name)
        after: str = text[after_index] if after_index < len(text) else ""
        if not _is_c_identifier_part(before) and not _is_c_identifier_part(after):
            return True
        index = text.find(name, index + 1)
    return False


def _c_identifiers(text: str) -> set[str]:
    """获取C文本里出现过的全部标识符（跳过字符串/字符字面量与注释）。

    cpart块的"源码名 -> C名"改名宏挂起名单按本集合与宏名求交：只挂起块里
    真正写到的名字（用户答复"请不要改写cpart中的代码"，见.ai_changes/0.1/
    262二.2），避免为每个cpart块列出整张符号表的宏（生成的C会随块数×符号数
    膨胀）。
    """
    result: set[str] = set()
    index: int = 0
    length: int = len(text)
    while index < length:
        char: str = text[index]
        if char in "\"'":
            quote: str = char
            index += 1
            while index < length:
                if text[index] == "\\":
                    index += 2
                    continue
                if text[index] == quote:
                    index += 1
                    break
                index += 1
            continue
        if char == "/" and index + 1 < length:
            if text[index + 1] == "/":
                end: int = text.find("\n", index + 2)
                index = length if end < 0 else end
                continue
            if text[index + 1] == "*":
                end = text.find("*/", index + 2)
                index = length if end < 0 else end + 2
                continue
        if char.isascii() and (char.isalpha() or char == "_"):
            start: int = index
            while index < length and _is_c_identifier_part(text[index]):
                index += 1
            result.add(text[start:index])
            continue
        index += 1
    return result


def _c_identifier_usage(text: str, name: str) -> tuple[int, int, list[Optional[str]]]:
    """统计标识符name在C文本里作为成员名与裸名出现的次数，并给出成员访问的接收者。

    返回值：(成员次数, 裸名次数, 成员访问的接收者标识符列表)。"成员名"指紧跟
    `->`或`.`之后（中间允许空白与注释）的标识符，其余为裸名。字符串/字符字面量
    与注释里的文本不计。cpart的字段宏只能安全地用于**只作成员名**的标识符：若
    同一个名字也以裸名出现（局部量、导入类型名、库函数等），`#define`会把那处
    一起改写（见.ai_changes/0.1/254五·255.1~255.4）。

    接收者只取**简单标识符**（`b->x`、`_this->x`）：`(*r)->x`、`f()->x`、
    `arr[i]->x`等表达式里的成员访问记为None（未知），调用方据此保守处理
    ——字段宏按接收者的静态类型发出，未知接收者不猜（见.ai_changes/0.1/256五·D256-1：
    全局字段表曾把cpart类/C结构体的`c->x`也改写成`c->x$f`，而它们的成员
    按源码名命名）。
    """
    member: int = 0
    bare: int = 0
    receivers: list[Optional[str]] = []
    member_next: bool = False
    last_ident: Optional[str] = None
    index: int = 0
    length: int = len(text)
    while index < length:
        char: str = text[index]
        if char in "\"'":
            quote: str = char
            index += 1
            while index < length:
                if text[index] == "\\":
                    index += 2
                    continue
                if text[index] == quote:
                    index += 1
                    break
                index += 1
            member_next = False
            last_ident = None
            continue
        if char == "/" and index + 1 < length:
            if text[index + 1] == "/":
                end: int = text.find("\n", index + 2)
                index = length if end < 0 else end
                continue
            if text[index + 1] == "*":
                end = text.find("*/", index + 2)
                index = length if end < 0 else end + 2
                # 注释等价于空白：不打断`-> /*...*/ Foo`的成员关系
                continue
        if char == "-" and index + 1 < length and text[index + 1] == ">":
            index += 2
            member_next = True
            continue
        if char == ".":
            index += 1
            member_next = True
            continue
        if _is_c_identifier_part(char):
            start: int = index
            while index < length and _is_c_identifier_part(text[index]):
                index += 1
            ident: str = text[start:index]
            if ident == name:
                if member_next:
                    member += 1
                    receivers.append(last_ident)
                else:
                    bare += 1
            last_ident = ident
            member_next = False
            continue
        if not char.isspace():
            member_next = False
            # 表达式/分隔符打断"简单标识符接收者"：`(*r)->x`的接收者不是`r`
            last_ident = None
        index += 1
    return member, bare, receivers


def _statements_before(block: "BlockStmt", child: Optional[Statement]) -> list[Statement]:
    """获取块中位于child之前的语句（child为None或不在块中时取该块的全部语句）。

    供CStmt收集"cpart块处仍在作用域内"的声明使用：只有位于cpart之前的声明
    才可见。cpart自身在构建期（finish）尚未加入所属块，故最内层块的child
    取None——该块此刻已有的语句全都位于cpart之前。
    """
    stmts: Optional[list[Statement]] = getattr(block, "_stmt", None)
    if not isinstance(stmts, list):
        return []
    if child is None:
        return list(stmts)
    for index, stmt in enumerate(stmts):
        if stmt is child:
            return stmts[:index]
    # child不在本块中（语句的副本，如内联转换后的语句）：取全部
    return list(stmts)


# 生成代码段的诊断抑制块（见.ai_changes/0.1/206二.9(c)与12二.7）。抑制的只有生成
# 代码的固有噪声三类：
#   -Wunused-parameter：每个生成的函数都要按调用约定接收固定形参
#     （listener、返回值槽位如returns/结果指针、参数元组params、实例方法的
#     _this），函数体不用到其中某个是常态（如无返回值的异步包装不用returns）；
#   -Wunused-label：异常跳转与清理标签在简单函数里没有跳转来源
#     （函数体里没有会失败的调用，因而没有`if ($$exc) goto`）；
#   -Wunused-variable：异常槽位`$$exc`（以及异常保护用的`$$exc_before$$$N`）
#     在没有异常路径可走的函数里不会被读取。
# 这三类都不构成"生成代码写错了"的信号：它们的代码由生成规则统一给出，
# 与函数体是否用到无关。其余类别的告警（未初始化、指针转整数、类型不兼容等）
# 是真信号，一律保持可见；手工编写的运行库C文件（viola_libs/**/*.c）不加此块。
# 用GCC拼写：clang（zig cc即clang）同时接受GCC拼写，gcc本身是原生支持；
# 其它编译器（不定义__GNUC__/__clang__，如MSVC）不支持该pragma，整块跳过。
#
# BEGIN用在每个生成编译单元的顶部（见project.py的SourceFile.write与MainFile）
# 以及每处cpart文本的末尾；END用在每处cpart文本的开头与`.h`抑制块的结尾：
# cpart里的C是**用户手写**的，按.ai_changes/0.1/12二.7的答复"只在生成代码段抑制"，
# 故cpart文本以END（回到命令行给的诊断状态，用户的-Werror照常生效）与BEGIN
# （把生成代码段重新抑制）包起来。两个标记总是成对出现，pragma状态因而始终平衡：
# 每个pop都配到一个push（生成单元顶部那个push是第一个来源，`.h`的抑制块也以
# END闭合）——若`.h`只push不pop，它被`.c`包含后cpart的pop就会还原成"抑制"而失效。
DIAGNOSTIC_SUPPRESSION_BEGIN_TEXT: str = "\n".join([
    "#if defined(__GNUC__) || defined(__clang__)",
    "#pragma GCC diagnostic push",
    "#pragma GCC diagnostic ignored \"-Wunused-parameter\"",
    "#pragma GCC diagnostic ignored \"-Wunused-label\"",
    "#pragma GCC diagnostic ignored \"-Wunused-variable\"",
    "#endif",
    "",
])

DIAGNOSTIC_SUPPRESSION_END_TEXT: str = "\n".join([
    "#if defined(__GNUC__) || defined(__clang__)",
    "#pragma GCC diagnostic pop",
    "#endif",
    "",
])


class CStmt(Statement):
    """原生 C 代码语句，用于直接嵌入 C 代码片段。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable) -> None:
        """
        初始化原生 C 代码语句。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param var_states: 变量状态表。
        """
        super().__init__(src_info, symbol_table, var_states)
        self._text: Optional[str] = None
        # 本语句是否为源码里的`cpart`（用户手写的C，见finish与is_c_part）
        self._is_c_part: bool = False
        # 本语句处按源码名可引用的局部变量（见finish）：收集顺序为
        # 内层块在前、外层块在后，同名以内层为准（见c_part_name_mapping）
        self._scope_vars: list[VariableName] = []
        # 其中属于**本函数自身**的形参/返回值槽位（见_collect_scope_vars）：
        # 它们要参与名字映射，但不是"被闭包捕获的外层变量"（used_variables
        # 据此排除，否则闭包体cpart里写`*x`会把返回值槽位当成捕获量、生成
        # 与形参同名的捕获局部量，C报redefinition of 'x'）
        self._function_slot_vars: set[VariableName] = set()

    def add_text(self, text: str) -> None:
        """追加 C 代码文本。"""
        if self._text is None:
            self._text = text
        else:
            self._text += "\n" + text

    @property
    def c_part_text(self) -> Optional[str]:
        """获取用户书写的`cpart`原始文本（非cpart语句返回None，见.ai_changes/0.1/210二.5）。

        供常量折叠判断"某个局部变量是否被cpart提到过"使用（见
        _mentioned_in_c_part与BlockStmt.optimize）。
        """
        return self._text if self._is_c_part else None

    def finish(self) -> None:
        """完成 C 代码语句的构建，并登记所在作用域的"源码名 -> C名"映射。

        函数体内的`cpart { ... }`块中，C代码按**源码名**引用Viola局部变量；
        而嵌套块内声明的局部变量其C名是唯一名（`<源码名>$<序号>`，见
        DeclStmt.add_var），按源码名书写会引用到未声明的标识符——这正是此前
        只允许cpart出现在函数体之外的原因（见.ai_changes/0.1/199一.4、200一.5）。

        登记必须在构建期进行：符号表与变量状态表的块作用域在解析结束时已被
        弹出，只有此时各语句块还持有自己已解析的声明语句。收集到的变量由
        _inner_text生成为`#define`（预处理阶段完成替换，无运行时开销）。

        本方法同时把本语句标记为`cpart`（见is_c_part）：源码里的cpart文本
        以FINISH结束构建（见前端_parse_c_part_stmt与_parse_c_part_sq：cpart
        文本之后必定紧跟`CALL FINISH`，模块级cpart包进常量定义时同样是内层
        先FINISH再SET_STMT）。据此可把"用户手写的C"与后端自己生成的C语句
        （异常清理、等待、释放、分配等，它们由后端直接构造、不走FINISH）
        区分开——前者不受文件顶部的诊断抑制块覆盖，后者仍受覆盖。
        """
        self._is_c_part = True
        self._scope_vars = self._collect_scope_vars()

    @property
    def is_c_part(self) -> bool:
        """获取本语句的文本是否来自源码里的`cpart`（用户手写的C，见finish）。

        真表示_inner_text把本语句的文本按"用户代码"输出：文本前后各放一个
        诊断抑制标记（见DIAGNOSTIC_SUPPRESSION_BEGIN_TEXT与.ai_changes/0.1/
        12二.7），使其按**用户自己的编译选项**（含-Werror）诊断；假表示本
        语句是生成代码段的一部分，仍由文件顶部的抑制块覆盖。
        """
        return self._is_c_part

    def _collect_scope_vars(self) -> list[VariableName]:
        """沿父级链收集本语句处可见的局部变量，内层声明在前。

        父级链上的语句块依次是cpart所在的块、其外层块……直到函数体块；
        遇到第一条非语句的父级（即所属函数定义或模块级定义）即停止——
        函数之外的模块级变量不由本机制映射（它们是全局变量、C名本就确定）。
        """
        result: list[VariableName] = []
        child: Optional[Statement] = None
        item: Optional[CompilingItem] = self._parent_item
        depth: int = 0
        while isinstance(item, Statement) and depth < 1024:
            if isinstance(item, BlockStmt):
                for stmt in _statements_before(item, child):
                    if isinstance(stmt, DeclStmt):
                        result.extend(stmt.new_variables_ordered)
            child = item
            item = item.parent_item
            depth += 1
        # 函数形参与返回值槽位同样是cpart里可按源码名引用的裸名（C层是形参）：
        # 它们不在任何DeclStmt里，原先不登记——第254轮字段名映射`Foo -> Foo$f`
        # 因此可能把一个名为Foo的形参改写成不存在的字段名（探针macroNameCpart
        # 报use of undeclared identifier）。放在最后：同名以内层局部量为准。
        args: Optional[object] = getattr(item, "_args", None)
        if isinstance(args, list):
            rets: Optional[object] = getattr(item, "_rets", None)
            if isinstance(rets, list):
                result.extend(rets)
                self._function_slot_vars.update(rets)
            result.extend(args)
            self._function_slot_vars.update(args)
        return result

    def _cpart_receiver_types(self) -> dict[str, TypeName]:
        """获取cpart文本里"简单标识符接收者 -> 其静态类型"的表（见.ai_changes/0.1/256五·D256-1）。

        覆盖三类可静态确定类型的接收者：
        - 本处的局部变量与形参（按cpart里的书写名索引）；
        - 模块级变量（符号表里的全局变量）；
        - 方法体内的`_this`（所属方法的声明类，见SqDef._method_decl）。

        其余接收者（C代码里自己声明的变量、外部C结构体、表达式）不在表中：
        它们指向的类型编译器无从得知，字段宏不能按全局并集乱发。
        """
        result: dict[str, TypeName] = {}
        for var in self._scope_vars:
            written: str = mangle_c_keyword(var.raw_name)
            if _is_c_identifier(written):
                result.setdefault(written, var.type)
        try:
            # 模块级变量的`raw_name`带命名空间（`main.g`），而cpart里写的是源码
            # 末段（生成C在文件作用域给出`#define g main$g`把两者接起来），
            # 故按最后一个`.`之后的名称登记。本模块的全局优先于导入模块的同名
            # 全局（setdefault的先后顺序）：两遍扫描，第一遍只收本模块。
            module_ns: str = ".".join(
                n.name for n in getattr(self._symbol_table, "namespace", []))
            globals_list: list[symbol_module.VariableName] = []
            for sym in self._symbol_table.symbols.values():
                if isinstance(sym, symbol_module.GlobalVariableName) \
                        and not isinstance(sym, symbol_module.FunctionName) \
                        and sym.is_global and not sym.is_return:
                    globals_list.append(sym)
            for own_only in (True, False):
                for sym in globals_list:
                    if own_only and module_ns != "" \
                            and not sym.raw_name.startswith(module_ns + "."):
                        continue
                    written = mangle_c_keyword(sym.raw_name.rsplit(".", 1)[-1])
                    if _is_c_identifier(written):
                        result.setdefault(written, sym.type)
        except Exception:
            pass
        item: Optional[CompilingItem] = self._parent_item
        depth: int = 0
        while isinstance(item, Statement) and depth < 1024:
            item = item.parent_item
            depth += 1
        method_decl = getattr(item, "_method_decl", None)
        cls: Optional[TypeName] = getattr(method_decl, "cls", None)
        if isinstance(cls, ClassName):
            # 方法/析构函数体里的接收者是`_this`，构造函数（`__new__`）里是
            # `_thisObj`（见手册"C语言兼容"）；两者都登记为所属类的类型，
            # 具体哪一个在C文本里出现由用户代码决定
            result.setdefault("_this", cls)
            result.setdefault("_thisObj", cls)
        return result

    @staticmethod
    def _field_macro_receiver_kind(receiver: Optional[str],
                                   receiver_types: dict[str, TypeName]) -> Optional[bool]:
        """判断一个成员访问的接收者是否持有"编译器生成布局"的字段。

        True：接收者的静态类型是编译器生成布局的类（字段C名带`$f`，宏适用）；
        False：类型已知但不是这种类（cpart类、C结构体、接口、内置借用类型等，
        字段按源码名命名，**不能**发宏）；
        None：接收者类型未知（表达式、C里声明的变量等），不猜。
        """
        if receiver is None:
            return None
        receiver_type: Optional[TypeName] = receiver_types.get(receiver)
        if receiver_type is None:
            return None
        if isinstance(receiver_type, ClassName) and not receiver_type.is_c_part \
                and not receiver_type.is_interface \
                and not type_is_borrowed(receiver_type):
            return True
        return False

    @property
    def c_part_name_mapping(self) -> list[tuple[str, str]]:
        """获取本语句的"cpart里书写的名字 -> C名"映射（按名字排序，见finish）。

        只有确实需要映射的变量才出现在表中，规则如下：
        - 丢弃变量（`_`）不映射：其C名是`$_discard$<序号>`，值无人读取；
        - cpart里书写的名字与C名相同的变量不映射：`#define x x`不替换任何
          记号，凭空给这段C代码引入一个宏名只会带来误用（如`#ifdef`）的
          余地。函数体直接声明的局部变量、形参与返回值槽位都属于此类——
          它们本就以`名$c`（撞C关键字时）或源码名为C名，在cpart块中直接
          书写即可；
        - 宏名或宏体不是合法C标识符的不映射（这样的`#define`非法）。

        左侧是**用户在cpart里书写的名字**，与函数体层局部变量同一条规则：
        撞C关键字的名字写`名$c`（见mangle_c_keyword与.ai_changes/0.1/209二.7），
        其余写源码名。故嵌套块内声明且撞关键字的变量同样可写（如
        `#define register$c register$c$$$_3`，唯一名见DeclStmt.add_var）；
        改名前这一条叠加形态既无映射、唯一名也不带`$c`，cpart里无从书写
        （见.ai_changes/0.1/210H五.1与211二.3的答复"选择①"）。
        """
        mapping: dict[str, str] = {}
        # 已被局部量/形参占用的书写名（含"C名与源码名相同、无需映射"的那些）：
        # 字段映射不得改写它们（见下）
        occupied: set[str] = set()
        for var in self._scope_vars:
            if var.is_discard:
                continue
            # 左侧是"用户在cpart里书写的名字"，故用**只按C关键字**的改写（mangle_c_keyword）：
            # 撞C关键字的名字无法`#define`（`#define long x`不是合法预处理），约定写`名$c`；
            # 其余变量按源码名书写。与库函数同名的变量（`free`→C名`free$c`，见
            # mangle_bare_c_name与.ai_changes/0.1/224五.11）**必须给出映射**——用户在cpart里写
            # `free`，没有`#define free free$c`时C会把`free`解析成库函数、静默调用它。
            # 原先此处直接比较**C名**，`free`这一类（源码名与C名不同、又不是关键字）
            # 因两边相等被跳过而不给映射（见.ai_changes/0.1/224五的agHunt224实证）。
            source_name: str = mangle_c_keyword(var.raw_name)
            if not _is_c_identifier(source_name):
                continue
            # 内层绑定**优先于接口字段的映射**（见下）：即使局部量的C名与源码名
            # 相同（无需映射），这个名字也已被局部量占用，不能再被字段映射改写成
            # `Foo$f`——否则cpart里写`Foo`（局部量/形参）会被宏改成不存在的成员名
            # （探针macroNameCpart：形参Counter被字段映射改写为Counter$f，
            # C报use of undeclared identifier）
            occupied.add(source_name)
            if source_name in mapping or source_name == var.name:
                # 同名以内层声明为准（内层在前），已登记的不再覆盖
                continue
            if not _is_c_identifier(var.name):
                continue
            mapping[source_name] = var.name
        # 实例字段的映射（.ai_changes/0.1/253二.1的答复(a)）：编译器生成布局的类，
        # 字段C名带`$f`后缀（`Foo` -> `Foo$f`），cpart里按源码名写的
        # `_this->Foo` 靠块内的`#define Foo Foo$f`衔接。这里只对**确实以成员
        # 形式出现**（`->Foo`/`.Foo`）的字段发宏：字段表是整张符号表（含导入
        # 类）的并集，全量发出会把与类无关的cpart块也改掉——字段名`free`会让
        # 同模块另一个cpart里的库函数`free(p)`变成`free$f(p)`、字段名`NULL`
        # 会让`#undef NULL`波及其后整份生成C（见.ai_changes/0.1/254五·255.1/
        # 255.2）。成员名与裸名同时出现时宏无法两全（局部量/导入类型名/库函数
        # 与字段同名），报定向错误并给出C名写法（.ai_changes/0.1/254五·255.3/
        # 255.4）。运行库手写布局的字段保持原名、不出现在表中
        # （见SymbolTable.c_part_field_mapping）。
        try:
            field_mapping: dict[str, str] = self._symbol_table.c_part_field_mapping()
        except Exception:
            # 字段表查询失败不应让cpart无法生成：退回"没有字段映射"的旧口径
            field_mapping = {}
        text: str = self._text if self._text is not None else ""
        receiver_types: dict[str, TypeName] = self._cpart_receiver_types()
        for source_name, c_name in field_mapping.items():
            if not _is_c_identifier(source_name) or not _is_c_identifier(c_name):
                continue
            member_count, bare_count, receivers = _c_identifier_usage(text, source_name)
            if member_count == 0:
                # 本块没按成员名用到该字段：不发宏
                continue
            # 按接收者的静态类型决定是否发宏（见.ai_changes/0.1/256五·D256-1）：
            # 字段表是整张符号表的并集，名字相同的字段可能属于cpart类/C结构体
            # （成员按源码名命名，发宏会把`c->x`改写成不存在的`c->x$f`）。
            # 所有成员访问的接收者都必须静态确定为"编译器生成布局的类"才发宏；
            # 任一接收者确定不是这种类时不发（该访问按源码名本来就正确）；
            # 同时存在两种确定接收者时宏无法两全，报定向错误让管理类的访问写
            # `$f`。接收者类型未知（表达式等）时同样不发，宁可在C阶段要求用户
            # 写`$f`，也不改写外部C结构体。
            kinds: list[Optional[bool]] = [
                self._field_macro_receiver_kind(receiver, receiver_types)
                for receiver in receivers]
            if any(kind is False for kind in kinds):
                if any(kind is True for kind in kinds):
                    raise CompilerException(
                        f"The cpart block uses member '{source_name}' on both a "
                        f"compiler-generated class (whose field C name is '{c_name}') "
                        f"and another type (whose member keeps the source name). "
                        f"'#define {source_name} {c_name}' can not serve both: write "
                        f"the compiler-generated class access as '{c_name}' (for "
                        f"example '_this->{c_name}') and keep the other access as "
                        f"'{source_name}'.", self._src_info)
                continue
            if not all(kind is True for kind in kinds):
                # 接收者类型未知：不发宏（见上）
                continue
            local_c_name: Optional[str] = mapping.get(source_name)
            if bare_count > 0 or (source_name in occupied and local_c_name != c_name):
                # 同名标识符既作成员又作裸名，或已被局部量/形参占用（映射表里
                # 没有它时宏会把`_this->Foo`留给C报"无此成员"）：`#define`只能
                # 二者取一。让用户把成员访问写成C名`Foo$f`（此时不再需要宏），
                # 裸名保持自己的写法。
                raise CompilerException(
                    f"The cpart block uses '{source_name}' both as a member name "
                    f"(after '->' or '.') and as another identifier. The member's C "
                    f"name is '{c_name}': write the member access as '{c_name}' "
                    f"(for example '_this->{c_name}') and keep the other occurrence "
                    f"as it is.", self._src_info)
            if source_name in mapping:
                # 局部量映射已登记（内层绑定优先）：成员访问同样会被它改写，
                # 上面的occupied检查已在C名不同时报错；同名同C名时无需另加
                continue
            mapping[source_name] = c_name
        return [(name, mapping[name]) for name in sorted(mapping.keys())]

    @property
    def file_scope_text(self) -> str:
        """获取应插入文件作用域的C代码文本（模块级`cpart { ... }`语句，见ConstDef.outer_text）。

        函数体内的cpart块按语句所在位置内联输出（见_inner_text）；模块级的cpart块
        没有"所在函数"，其中书写的是本模块的C声明与定义（与`import cpart`的差别
        只在于就是地内联书写），故插入到文件作用域而不是某个函数体内。
        """
        return self._inner_text

    @property
    def has_initial_value(self) -> bool:
        """C语句没有初值（模块级cpart块经常量定义成为文件作用域的C代码，见file_scope_text）。"""
        return False

    @property
    def value_head_text(self) -> str:
        """C语句没有初值表达式的临时变量声明（见has_initial_value）。"""
        return ""

    def as_async(self) -> "Statement":
        return super().as_async()

    def as_inline(self, inline_mapping: dict[str, str]) -> "Statement":
        new_expr = copy(self)
        new_expr._inline_mapping = inline_mapping
        return new_expr

    def check_tail_recursive(self, func_name: str) -> "Statement":
        return self

    @property
    def global_init_text(self) -> str:
        return super().global_init_text

    @property
    def head_text(self) -> Optional[str]:
        return None

    @property
    def input_variables(self) -> set[VariableName]:
        return set()

    @property
    def used_variables(self) -> set[VariableName]:
        """获取本语句读取的变量：`cpart`文本**提到过**的局部变量也算被读取。

        用户手写的C文本会按名引用局部变量（见c_part_name_mapping），但
        `input_variables`为空（本语句不参与依赖排序），`used_variables`原先因而继承
        空集合。后果：块内"最后一次使用"的判定看不见`cpart`，释放语句被插到`cpart`
        **之前**——托管类型（如`string`）的局部量会在`cpart`里被读到已释放并置NULL的
        指针，运行期崩溃（实测`{ string s = "abc"; cpart { n = s->length; } }`报
        `member access within null pointer`）；"声明后从未被读取"那一支还会在声明处
        立即释放（见.ai_changes/0.1/211五）。

        提到过即算一次使用：与常量折叠的守卫（_mentioned_in_c_part）同一判据。
        宁可保守（多算一次使用只会让释放晚一点，不会漏释放）。
        """
        if self._text is None or len(self._scope_vars) == 0:
            return set()
        # 本函数自身的形参/返回值槽位不算"读取了外层变量"：它们是本函数的
        # 形参（C层名字确定），计入会让闭包捕获分析把返回值槽位当成捕获量
        # （见_function_slot_vars与cpart_hunt的P节）
        return {var for var in self._scope_vars
                if var not in self._function_slot_vars
                and _mentioned_in_c_part(var, [self._text])}

    def insert_finally_stmt(self, finally_stmt: "Statement") -> None:
        pass

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Statement":
        return self

    @property
    def is_finished(self) -> bool:
        return self._text is not None

    @property
    def new_listeners(self) -> dict[VariableName, str]:
        return {}

    @property
    def new_variables(self) -> set[VariableName]:
        return set()

    def optimize(self) -> "Statement":
        return self

    @property
    def outer_text(self) -> Optional[str]:
        return super().outer_text

    def set_text(self, text: str) -> None:
        """设置 C 代码文本。"""
        self._text = text

    @property
    def variables_states(self) -> dict[VariableName, VariableState]:
        return {}

    @property
    def _inner_text(self) -> str:
        text: str = self._text if self._text is not None else ""
        if not self._is_c_part or text.strip() == "":
            # 生成代码段的C语句（后端自己生成的清理/等待/释放等），或文本为空的
            # cpart块：不加pragma，文件顶部的抑制块照常覆盖（空块没有文本，
            # 放一对标记只是噪声）
            return text
        # cpart里的C是用户手写的：按.ai_changes/0.1/12二.7的答复"只在生成代码段抑制"，
        # 文本前先pop回用户自己的诊断状态（含-Werror，用户手写的C照常按自己的
        # 编译选项诊断），文本后push+ignored把生成代码段重新抑制。
        # 前后两个标记成对出现，不影响其外其余部分的pragma状态（见
        # DIAGNOSTIC_SUPPRESSION_BEGIN_TEXT）
        parts: list[str] = [
            "/* cpart块：以下为用户手写的C，按用户自己的编译选项诊断 */",
            DIAGNOSTIC_SUPPRESSION_END_TEXT,
        ]
        # 文件作用域的**全部**改名宏在cpart块内挂起：用户答复"请不要改写
        # cpart中的代码"（.ai_changes/0.1/262二.2）与"请全部挂起"（262.txt二.1，
        # .ai_changes/0.1/263）。块内写`exit`就应当是C的exit，而不是
        # `from viola.os import exit`导入的那个（C阶段"参数不足"）；本模块
        # 自己的类/模块级变量同样不再按裸名改写——要引用本模块的C名，请在
        # cpart里写完整的、带`$`的名字（`main$TOTAL`、`main$Foo`）。
        # push/undef在前、pop在后，块结束后宏状态原样恢复；局部变量的名字
        # 映射（下面）在其后定义，同名时以局部量优先（push/undef/define的
        # 顺序保证）。
        mentioned: set[str] = _c_identifiers(text)
        module_macros: list[str] = [
            name for name in self._symbol_table.c_macro_names() if name in mentioned]
        for name in module_macros:
            parts.append(f'#pragma push_macro("{name}")')
            parts.append(f"#undef {name}")
        mapping: list[tuple[str, str]] = self.c_part_name_mapping
        if len(mapping) > 0:
            # 名字映射以`#define`给出（预处理阶段替换，无运行时开销），
            # 块末用`#pragma pop_macro`恢复原状态：映射只在本段C代码内有效，
            # 且不会把手写C之前已有的宏（如标准头里的`NULL`）永久`#undef`掉——
            # 字段名恰为`NULL`时，改前的`#undef NULL`会让其后整份生成C编不过
            # （见.ai_changes/0.1/254五·255.1）。先push/`#undef`再define，避免
            # "redefined"告警；pop对原先未定义的宏同样有效。
            # 文案与手册"C语言兼容"一节一致：cpart里一律按**书写名**引用局部变量，
            # 撞C关键字的名字写`名$c`（见mangle_c_keyword与.ai_changes/0.1/211二.3
            # 的答复"选择①"）；映射表左侧正是书写名，故`#define`后cpart里写什么
            # 就替换什么。原先只写"按源码名引用"，关键字名的写法变了之后不准确
            # （见.ai_changes/0.1/212二.7）
            parts.append("/* cpart块：Viola局部变量的名字映射（cpart里按书写名引用："
                         "撞C关键字的名字写`名$c`，见手册\"C语言兼容\"） */")
            for name, c_name in mapping:
                parts.append(f'#pragma push_macro("{name}")')
                parts.append(f"#undef {name}")
                parts.append(f"#define {name} {c_name}")
        parts.append(text)
        for name, _ in reversed(mapping):
            parts.append(f'#pragma pop_macro("{name}")')
        for name in reversed(module_macros):
            parts.append(f'#pragma pop_macro("{name}")')
        parts.append(DIAGNOSTIC_SUPPRESSION_BEGIN_TEXT)
        return "\n".join(parts)


class _WaitOwnerRef:
    """等待语句的所属块反向引用（见ListenerWaitStmt）。

    不能把BlockStmt直接存成语句字段：调试期不变量（unit_test的
    test_debug_invariants）按"语句字段引用的Statement都是子节点"遍历，
    反向引用会被当成子节点、要求父语句的outer_text包含整块文本。与
    _parent_item同一性质的反向引用放在这个非Statement的容器里，遍历时
    自然跳过（.ai_changes/0.1/257二.2的等待文本重渲染）。
    """

    __slots__ = ("block",)

    def __init__(self, block: "BlockStmt") -> None:
        self.block: "BlockStmt" = block


class ListenerWaitStmt(CStmt):
    """异步等待语句，文本按所属块**当前**的监听器表重建（见.ai_changes/0.1/257二.2）。

    泛型函数/泛型方法体在模板上只会完成一次构建：等待语句的C文本（返回值复制、
    等待之后的释放、以及整元组目标在等待点的逐成员转换）按模板上的类型生成，
    而实例化副本的返回元组与目标类型要到实例化后才具体。CStmt.instantiation
    原先返回自身、文本原样保留，实例只能沿用模板文本——逐成员转换因而无法在
    等待点建立，源/目标含泛型占位符的异步整元组转换被迫退回声明处的急切转换
    （256.txt二.2"尽快修"：任务异常逃出了包围首次使用的try）。

    本类记录所属块、监听器名与文本种类（normal=首次使用处/块末的正常等待，
    cleanup=清理路径与退出路径的等待），实例化时由BlockStmt.instantiation在
    重建监听器表之后调用refresh_text按实例类型重算文本。

    实例化返回自身（与CStmt一致）：泛型实例化先deepcopy整个定义，同一实例的
    语句树共享同一批等待对象；owner在实例化时改指实例块。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable,
                 var_states: VariableStateTable) -> None:
        super().__init__(src_info, symbol_table, var_states)
        # 所属语句块的反向引用（等待文本由它生成）。用容器包一层，不直接
        # 引用Statement（见_WaitOwnerRef）
        self._wait_owner_ref: Optional[_WaitOwnerRef] = None
        # 监听器名
        self._wait_listener: str = ""
        # 文本种类：normal（首次使用处/块末）或cleanup（清理/退出路径）
        self._wait_kind: str = "normal"

    @property
    def _wait_owner(self) -> Optional["BlockStmt"]:
        """获取所属语句块（见_WaitOwnerRef）。"""
        ref: Optional[_WaitOwnerRef] = self._wait_owner_ref
        return ref.block if ref is not None else None

    @_wait_owner.setter
    def _wait_owner(self, block: "BlockStmt") -> None:
        if self._wait_owner_ref is None:
            self._wait_owner_ref = _WaitOwnerRef(block)
        else:
            self._wait_owner_ref.block = block

    def refresh_text(self) -> None:
        """按所属块当前的监听器表重建文本（见类说明）。"""
        owner: Optional["BlockStmt"] = self._wait_owner
        if owner is None or self._wait_listener == "":
            return
        if self._wait_kind == "cleanup":
            self.set_text(owner._cleanup_wait_text_for(self._wait_listener))
        else:
            self.set_text(owner._listener_wait_text(self._wait_listener))

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Statement":
        return self

    def as_async(self) -> "Statement":
        # 编译器生成的等待语句没有"异步版本"可言：文本已按监听器生成。
        # 返回自身而不是副本，使块副本（as_async/as_inline）里的等待对象
        # 仍是所属块_wait_stmts里的那些，泛型实例化得以按实例重建文本
        # （见.ai_changes/0.1/257二.2）
        return self

    def as_inline(self, inline_mapping: dict[str, str]) -> "Statement":
        return self

    def check_tail_recursive(self, func_name: str) -> "Statement":
        return self


class DeferredReleaseStmt(Statement):
    """类型尚未确定的变量的释放语句（见.ai_changes/0.1/195）。

    泛型函数体内声明的变量，其类型可能是泛型参数：解析期无法判定"是否对象"，
    也无法拼写`->$refCount`与析构函数名（前者对基本类型非法）。本语句把判定与
    文本一并推迟到输出期：实例化时变量的类型被替换为具体类型（见instantiation），
    _inner_text据其实际类型渲染（复用VariableName.free_text，非对象类型为空串）；
    仍未实例化的伪实例（其代码不输出）同样不渲染。

    释放语句的守卫与递减计数都包含在free_text中，故本语句代替了普通释放路径的
    四条语句（守卫、释放、守卫结束、置空）。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable,
                 var: VariableName) -> None:
        """
        初始化延迟释放语句。
        :param var: 待释放的变量（其类型在实例化后成为具体类型）。
        """
        super().__init__(src_info, symbol_table, var_states)
        self._var: VariableName = var

    def as_async(self) -> "Statement":
        return super().as_async()

    def as_inline(self, inline_mapping: dict[str, str]) -> "Statement":
        return copy(self)

    def check_tail_recursive(self, func_name: str) -> "Statement":
        return self

    @property
    def global_init_text(self) -> str:
        return ""

    @property
    def head_text(self) -> Optional[str]:
        return None

    @property
    def input_variables(self) -> set[VariableName]:
        return set()

    @property
    def used_variables(self) -> set[VariableName]:
        return set()

    def insert_finally_stmt(self, finally_stmt: "Statement") -> None:
        pass

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Statement":
        new_stmt = copy(self)
        new_stmt._var = self._var.instantiation(self._var.name, type_args)
        return new_stmt

    @property
    def is_finished(self) -> bool:
        return True

    @property
    def new_listeners(self) -> dict[VariableName, str]:
        return {}

    @property
    def new_variables(self) -> set[VariableName]:
        return set()

    def optimize(self) -> "Statement":
        return self

    @property
    def outer_text(self) -> Optional[str]:
        return None

    @property
    def variables_states(self) -> dict[VariableName, VariableState]:
        return {}

    @property
    def _inner_text(self) -> str:
        if not type_is_fully_concrete(self._var.type):
            # 仍是泛型参数（伪实例，其代码不输出）：没有可渲染的释放代码
            return ""
        return self._var.free_text


class CleanupTempReleaseStmt(Statement):
    """块的清理路径上复用"调用结果临时变量释放"的语句（见.ai_changes/0.1/196第4条b）。

    语句抛出的异常会让其后各语句的清理路径（`goto $$N`）跳过它们的正常路径，
    故块末尾的清理路径也要释放本块各语句渲染出的临时变量。释放文本由本块的各
    语句渲染时收集（见Statement.text与BlockStmt._inner_text），此处原样输出；
    两次输出的是同一批释放语句，守卫使重复执行为空操作。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable) -> None:
        super().__init__(src_info, symbol_table, var_states)

    def as_async(self) -> "Statement":
        return copy(self)

    def as_inline(self, inline_mapping: dict[str, str]) -> "Statement":
        return copy(self)

    def check_tail_recursive(self, func_name: str) -> "Statement":
        return self

    @property
    def global_init_text(self) -> str:
        return ""

    @property
    def head_text(self) -> Optional[str]:
        return None

    @property
    def input_variables(self) -> set[VariableName]:
        return set()

    @property
    def used_variables(self) -> set[VariableName]:
        return set()

    def insert_finally_stmt(self, finally_stmt: "Statement") -> None:
        pass

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Statement":
        return copy(self)

    @property
    def is_finished(self) -> bool:
        return True

    @property
    def new_listeners(self) -> dict[VariableName, str]:
        return {}

    @property
    def new_variables(self) -> set[VariableName]:
        return set()

    def optimize(self) -> "Statement":
        return self

    @property
    def outer_text(self) -> Optional[str]:
        return None

    @property
    def variables_states(self) -> dict[VariableName, VariableState]:
        return {}

    @property
    def temp_release_skipped(self) -> bool:
        return True

    @property
    def _inner_text(self) -> str:
        # 缓冲区由所属块在本块渲染开始时按语句依次填充（见BlockStmt._inner_text），
        # 本语句位于块末，此处已收齐各语句的释放文本
        if self._temp_release_buffer is None:
            return ""
        return "\n".join(self._temp_release_buffer)


class _CondKw(Enum):
    """条件关键字枚举，表示 if、elif 和 else。"""
    IF = "if"
    ELIF = "else if"
    ELSE = "else"


class CondStmt(Statement):
    """条件语句基类，表示 if、elif 或 else 分支。"""

    def __init__(self, kw: _CondKw, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable) -> None:
        """
        初始化条件语句。
        :param kw: 条件关键字。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param var_states: 变量状态表。
        """
        super().__init__(src_info, symbol_table, var_states)
        self._cond_expr: Optional[Expression] = None
        self._stmt: Optional[Statement] = None
        self._cond_kw: _CondKw = kw
        # 条件求值后的两个编译器临时量（见needs_cond_guard与.ai_changes/0.1/226二.5）：
        # 条件值（bool）与"求值前异常快照"（Exception *）。名字在head_text里
        # 按需建立（head_text先于text渲染，声明必须先于使用输出）。
        self._cond_value_name: Optional[str] = None
        self._cond_snapshot_name: Optional[str] = None

    def as_async(self) -> "Statement":
        new_stmt = super().as_async()
        if self._cond_expr is not None:
            new_stmt._cond_expr = self._cond_expr.as_async()
        new_stmt._stmt = self._stmt.as_async()
        return new_stmt

    def as_inline(self, inline_mapping: dict[str, str]) -> "Statement":
        new_stmt = copy(self)
        if self._cond_expr is not None:
            new_stmt._cond_expr = self._cond_expr.as_inline(inline_mapping)
            new_stmt._inline_mapping.update(new_stmt._cond_expr.inline_mapping)
        new_stmt._stmt = self._stmt.as_inline(new_stmt.inline_mapping)
        new_stmt._inline_mapping.update(new_stmt._stmt.inline_mapping)
        return new_stmt

    def check_tail_recursive(self, func_name: str) -> "Statement":
        new_stmt = copy(self)
        new_stmt._stmt = self._stmt.check_tail_recursive(func_name)
        # 分支体末尾的尾递归调用须把标记传给本分支：IfStmt据此取各分支的标记
        # （原先不传，if/elif/else分支内的尾递归调用因而从不被优化——尾递归
        # 最常见的写法正是把调用放在分支里，见.ai_changes/0.1/197一.3）
        new_stmt._tail_recursive_mark = new_stmt._stmt.tail_recursive_mark
        return new_stmt

    @property
    def cond_kw(self) -> _CondKw:
        """获取条件关键字（if、elif 或 else）。"""
        return self._cond_kw

    @property
    def global_init_text(self) -> str:
        # else分支无条件表达式；防御_stmt未设置的情况
        parts: list[Optional[str]] = [super().global_init_text]
        if self._cond_expr is not None:
            parts.append(self._cond_expr.global_init_text)
        if self._stmt is not None:
            parts.append(self._stmt.global_init_text)
        result = "\n".join(filter(lambda x: x is not None, parts))
        return result

    @property
    def head_text(self) -> Optional[str]:
        # else分支无条件表达式
        if self._cond_expr is None:
            return None
        # 条件先渲染（条件自己的head_text会把嵌套调用的.text物化，见开发疑问
        # 记录235与234.txt二.4）：此前needs_cond_guard在条件head_text之前
        # **推测性**渲染front_text，那次渲染里嵌套调用的.text尚为"NULL"
        # （_ensure_lazy_ret由head_text触发）；那段文本当时只用于按助手名前缀
        # 判断是否需要异常同步、结果被丢弃，故无害，但属38一.40的同一形状。
        # 现在判定改为"显式收集"：先渲染条件head_text，needs_cond_guard再按
        # 已登记的临时量判定，不再有"渲染结果无人使用"的中间态。
        cond_head: Optional[str] = self._cond_expr.head_text
        # 条件求值后的守卫（见needs_cond_guard与.ai_changes/0.1/226二.5）：条件值
        # （bool，0初值即false）与"求值前异常快照"（NULL初值）两个临时量的声明。
        # 初值都是常量，块结构会把它们随其它`$$`临时量一起提升到函数体作用域
        # （见BlockStmt._inner_text），异常跳转不会跃过带初值的声明。
        if self.needs_cond_guard:
            value_name, snapshot_name = self._ensure_cond_names()
            parts: list[str] = [
                f"{BOOL.c_calling_name}{value_name} = 0;",
                f"{EXCEPTION_T} *{snapshot_name} = NULL;",
            ]
            if cond_head is not None:
                parts.append(cond_head)
            return self._indent_text("\n".join(parts))
        return self._indent_text(cond_head)

    def _ensure_cond_names(self) -> tuple[str, str]:
        """按需建立本分支条件的"条件值"与"求值前异常快照"临时变量的名字。

        见needs_cond_guard与.ai_changes/0.1/226二.5。名字用符号表的计数器（`$$`前缀：
        与其它编译器临时量同一命名，块据此把声明提升到函数体作用域，见
        TempHoistContext与symbol.is_compiler_temp_name）。
        """
        if self._cond_value_name is None:
            self._cond_value_name = "$$cond$" + self._symbol_table.get_counter()
        if self._cond_snapshot_name is None:
            self._cond_snapshot_name = "$$condsnap$" + self._symbol_table.get_counter()
        return self._cond_value_name, self._cond_snapshot_name

    @property
    def needs_cond_guard(self) -> bool:
        """本分支条件是否需要在"求值之后、进入分支之前"释放临时量并检查异常。

        见.ai_changes/0.1/226二.5（用户答复"可以按照你的方案修"）：条件里建立的
        编译器临时量（多返回值调用的元组、调用结果对象、toString的结果串……）
        由表达式在自己的head_text里声明，而IfStmt/CondStmt没有value_expression，
        这些临时量既不随语句末尾的释放归还、也不在函数级统一释放的覆盖范围内
        （它们的C声明位于引入C作用域的块内），于是每轮循环泄漏一份（实测
        `if (two(i)[0] == i)`每轮泄漏一个元组结构体48字节、
        `if (mk(i).startsWith("v"))`每轮泄漏一个对象，见225.txt五.10）。

        判据：条件表达式确实建立了临时量，或带有前置语句（前置语句正是建立
        临时量的那些语句）。条件里没有临时量（也即没有调用）时保持原来的
        平铺写法，产物逐字节不变。

        判定按"显式收集"给出（见.ai_changes/0.1/235与234.txt二.4）：调用方
        （head_text）先渲染条件的head_text、再取本属性，此时declared_temporaries
        的登记已完整。front_text的渲染排在那之后，嵌套调用的.text已物化——
        不再有"在head_text之前推测性渲染front_text、结果丢弃"的中间态。
        """
        if self._cond_expr is None:
            return False
        return len(self._cond_expr.declared_temporaries) > 0 \
            or self._cond_expr.front_text is not None

    def cond_release_text(self, rendered: str) -> str:
        """获取条件求值之后的临时量释放文本（见needs_cond_guard）。

        必须在**条件求值之后、进入分支之前**输出：分支体里的return/throw会让
        语句末尾的释放（见_temp_release_text）整条被跳过，而条件已把对象分配
        出来了。释放的变量集合取条件自己的declared_temporaries——若取
        _temp_release_variables（IfStmt会并上各分支的），每个分支都会重复
        释放一遍其它分支的临时量（虽由NULL守卫兜住，但产物无谓地膨胀）。

        :param rendered: 本分支条件已渲染的文本（判"该临时量确实被渲染过"用）。
        :return: 释放文本（不需要时为空串）。
        """
        return self._release_text_for(
            [] if self._cond_expr is None else list(self._cond_expr.declared_temporaries),
            rendered)

    @property
    def _temp_release_variables(self) -> list[VariableName]:
        """条件语句携带的临时变量（见Statement._temp_release_variables）。

        IfStmt/CondStmt没有value_expression，条件表达式的临时变量原先不在
        任何释放集合里（见needs_cond_guard）；此处并上条件的临时变量，使语句
        末尾的释放（Statement.text）也覆盖它们——它管的是条件求值成功、分支体
        正常走完的那条路径（分支体里跳出的路径由cond_release_text负责）。
        """
        result: list[VariableName] = []
        if self._cond_expr is not None:
            result.extend(self._cond_expr.declared_temporaries)
        return result

    def place_listener_wait(self, var: VariableName,
                            make_wait: Callable[[], Statement]) -> bool:
        """把等待放进本分支体内var的首次使用处（见.ai_changes/0.1/252二.1）。

        条件表达式自己使用var时**不下探**：条件先于分支体求值，放进体内会在
        条件求值之后才等待。其余情况交给分支体（块）决定；分支体不使用var时
        视为已覆盖（没有需要支配的使用）。

        这是if/elif/else下探的公共部分（IfStmt对全部条件另行把关，见
        IfStmt.place_listener_wait）。
        """
        if self._cond_expr is not None and var in self._cond_expr.used_variables:
            return False
        if self._stmt is None:
            return False
        if var not in self._stmt.used_variables:
            return True
        return self._stmt.place_listener_wait(var, make_wait)

    @property
    def input_variables(self) -> set[VariableName]:
        """本分支（条件表达式与分支体）需要的、由本语句之外提供的变量。

        分支体（self._stmt）的输入变量一并计入：IfStmt一直是这么算if分支体的，
        elif/else分支体原先只算条件表达式（else连条件都没有，恒为空集），
        于是分支体内读取的外层变量在IfStmt的input_variables中整体缺失
        （见.ai_changes/0.1/204五）。
        """
        result: set[VariableName] = set() if self._cond_expr is None else self._cond_expr.used_variables
        if self._stmt is not None:
            result |= self._stmt.input_variables
        return result

    @property
    def used_variables(self) -> set[VariableName]:
        """本分支（条件表达式与分支体）读取的全部变量。

        与input_variables同理须含分支体：外层块判断"某变量的最后一次使用"、
        fn函数体按依赖排序找变量的生产者都用本属性，漏掉分支体的读取会把
        仍被分支使用的变量判为不再使用，从而在其使用之前生成释放语句
        （见.ai_changes/0.1/115、203二.6）。
        """
        result: set[VariableName] = set() if self._cond_expr is None else self._cond_expr.used_variables
        if self._stmt is not None:
            result |= self._stmt.used_variables
        return result

    @property
    def declared_variables(self) -> set[VariableName]:
        """本分支分支体内声明的变量（见.ai_changes/0.1/204五）。

        与input_variables/used_variables配套：外层据"读取集合减去声明集合"
        判断哪些读取来自外层，漏掉分支体声明的变量会把本语句内部的变量
        当成外层变量。
        """
        return self._stmt.declared_variables if self._stmt is not None else set()

    def insert_finally_stmt(self, finally_stmt: "Statement") -> None:
        self._stmt.insert_finally_stmt(finally_stmt)

    def insert_return_stmt(self, return_stmt: "Statement") -> None:
        self._stmt.insert_return_stmt(return_stmt)

    def insert_tail_recursive_stmt(self, stmt: "Statement") -> None:
        self._stmt.insert_tail_recursive_stmt(stmt)

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Statement":
        new_stmt = copy(self)
        if self._cond_expr is not None:
            new_stmt._cond_expr = self._cond_expr.instantiation(type_args)
        if self._stmt is not None:
            new_stmt._stmt = self._stmt.instantiation(type_args)
        return new_stmt

    @property
    def is_finished(self) -> bool:
        return (self._cond_expr is not None or self._cond_kw == _CondKw.ELSE) and self._stmt is not None

    @property
    def new_listeners(self) -> dict[VariableName, str]:
        return self._stmt.new_listeners

    @property
    def new_variables(self) -> set[VariableName]:
        return self._stmt.new_variables

    def optimize(self, c_part_texts: Optional[list[str]] = None) -> "Statement":
        if self._cond_expr is not None:
            self._cond_expr = self._cond_expr.optimize()
        if self._stmt is not None:
            # 分支体同样要拿到用户的cpart文本：常量折叠据此保留被cpart提到的
            # 变量（否则分支体内的cpart会引用到未声明的标识符，见.ai_changes/0.1/211五）
            self._stmt = _optimize_child(self._stmt, c_part_texts)
        return self

    @property
    def outer_text(self) -> Optional[str]:
        """获取条件语句的外层代码文本（条件表达式与分支体）。

        分支体（`self._stmt`）原先未计入：分支体内声明的闭包，其函数定义与捕获
        结构体的定义（见BlockStmt.outer_text）因而不会输出到模块级，生成的C代码
        只引用未定义的结构体与函数（见.ai_changes/0.1/199二.8）。
        """
        # else分支无条件表达式
        texts: list[Optional[str]] = [] if self._cond_expr is None \
            else [self._cond_expr.outer_text]
        if self._stmt is not None:
            texts.append(self._stmt.outer_text)
        result: str = "\n".join(filter(lambda x: x is not None, texts))
        if result.strip() == "":
            return None
        return result

    def set_expr_cond(self, expr: Expression) -> None:
        """设置条件表达式。"""
        expr.validate()
        self._cond_expr = expr

    def set_stmt(self, stmt: Statement) -> None:
        """设置条件分支内的语句。"""
        stmt.indent()
        self._stmt = stmt

    def substitute(self, const_vars: dict[VariableName, Expression]) -> "Statement":
        if self._cond_expr is not None:
            self._cond_expr = self._cond_expr.substitute(const_vars)
        self._stmt = self._stmt.substitute(const_vars)
        return self

    @property
    def variables_states(self) -> dict[VariableName, VariableState]:
        return self._stmt.variables_states

    @property
    def cond_front_text(self) -> str:
        """获取本分支条件表达式的前置语句文本（else分支无表达式，恒为空串）。

        前置语句是条件求值所需、又无法内联进条件文本的语句（实参求值、临时量
        分配等，见CallOp.front_text）。
        """
        if self._cond_expr is None:
            return ""
        front: Optional[str] = self._cond_expr.front_text
        return front + "\n" if front is not None else ""

    @property
    def needs_nested_else(self) -> bool:
        """本分支是否只能写成嵌套的`else { 前置语句 if (cond) {...} }`。

        条件表达式带前置语句时不能写成`else if (cond)`：前置语句只能放在关键字
        之前，于是插在上一个分支的`}`与`else`之间——C里这个`else`因此绑到前置
        语句末尾的`if ($$exc == NULL) { $$exc = listener->exception; }`上，异常
        缓存为空（即正常路径）时该if取真分支，本分支及其后的全部分支被整体跳过，
        条件成立也不执行分支体；而前置语句在上一个分支命中时照样执行
        （见.ai_changes/0.1/204五）。
        """
        return self._cond_kw == _CondKw.ELIF and self.cond_front_text != ""

    @property
    def _body_text(self) -> str:
        """获取分支体的文本（含嵌套语句的提升声明），不含外层花括号。"""
        head_text: Optional[str] = self._stmt.head_text
        if head_text is not None:
            head_text += "\n"
        else:
            head_text = ""
        return head_text + self._stmt.text

    @property
    def _inner_text(self) -> str:
        return self.cond_chain_text([])

    def cond_chain_text(self, remaining: list["CondStmt"]) -> str:
        """获取本分支及其后续分支渲染为条件链后的文本。

        平铺写法（`if`/`else if`/`else`）在每一条分支的条件都不需要前置语句时
        可用；一旦某个elif需要嵌套写法（见needs_nested_else），它无法再作为
        平铺链的一环，其后的分支也不再有可挂靠的`else if`——只能一并嵌套进
        该分支的内层`if`的else部分，否则C里会出现两个连续的`else`
        （见.ai_changes/0.1/204五）。
        :param remaining: 源码顺序上位于本分支之后的全部分支（末位可能是else）。
        """
        # 本分支的文本先于后续分支求值：渲染会按需建立临时变量与计数
        # （见CallOp._ensure_lazy_ret），保持源码顺序可让同一源码在任何情况下
        # 生成同一份输出（见.ai_changes/0.1/115）
        body: str = self._body_text
        rest: str = "" if len(remaining) == 0 \
            else "\n" + remaining[0].cond_chain_text(remaining[1:])
        if self._cond_kw == _CondKw.ELSE:
            return "else{\n" + body + "\n}" + rest
        if self.needs_cond_guard:
            # 条件里建立了编译器临时量（见needs_cond_guard与.ai_changes/0.1/226二.5）：
            # 条件值先算进临时量，随即释放条件建立的临时量、再按条件值分支——
            # 释放必须在这个位置：语句末尾的释放会被分支体里的return/throw跳过，
            # 而临时量在条件求值时就已分配。快照（条件求值前的$$exc）只为区分
            # "本次条件求值上报了异常"与"进入本语句前就有异常在传播"（finally体
            # 在展开路径上执行，那时分支照常按条件值走）：前者整条链跳过，后者
            # 保持原行为。
            value_name, snapshot_name = self._ensure_cond_names()
            cond_text: str = self._cond_expr.text
            rendered: str = self.cond_front_text + f"{value_name} = {cond_text};"
            # 条件里可能有"非调用形式的上报点"（整数除零，见_exc_sync_text）：
            # 同步必须在**求值之后、比较快照之前**，否则`$$exc`仍是NULL、
            # 下面那句"求值中上报了异常则跳过"看不出来
            prefix: str = f"{snapshot_name} = $$exc;\n" + rendered \
                + self._exc_sync_text(rendered) + self.cond_release_text(rendered)
            if self._jump_mark is not None:
                prefix += f"\nif ($$exc != {snapshot_name}) goto {self._jump_mark};"
            if self._cond_kw == _CondKw.IF:
                # 链首：整段可以平铺在当前位置（后随的else/else if挂在它的`}`之后）
                return prefix + "\n" + f"if ({value_name})" + "{\n" + body + "\n}" + rest
            # elif：前缀必须落在`else`之内（否则C里两个连续的`else`，见
            # needs_nested_else），内层是`if`而非`else if`
            inner: str = prefix + "\n" + f"if ({value_name})" + "{\n" + body + "\n}" + rest
            nested: str = "\n".join("\t" + line for line in inner.split("\n"))
            return "else {\n" + nested + "\n}"
        if not self.needs_nested_else:
            # 链首的`if`（前置语句可直接放在它之前）与无前置语句的`else if`
            stmt_begin: str = f"{self._cond_kw.value} ({self._cond_expr.text})"
            return self.cond_front_text + stmt_begin + "{\n" + body + "\n}" + rest
        # 嵌套写法：内层是`if`而非`else if`（`else`已由外层承担），后续分支
        # 随之进入这一层（rest的缩进随之下调一级）
        inner: str = f"if ({self._cond_expr.text})" + "{\n" + body + "\n}" + rest
        nested: str = "\n".join("\t" + line for line in (self.cond_front_text + inner).split("\n"))
        return "else {\n" + nested + "\n}"


class ElifStmt(CondStmt):
    """Elif 分支语句。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable) -> None:
        """
        初始化 elif 分支语句。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param var_states: 变量状态表。
        """
        super().__init__(_CondKw.ELIF, src_info, symbol_table, var_states)


class ElseStmt(CondStmt):
    """Else 分支语句。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable) -> None:
        """
        初始化 else 分支语句。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param var_states: 变量状态表。
        """
        super().__init__(_CondKw.ELSE, src_info, symbol_table, var_states)

    def set_cond_expr(self, expr: Expression) -> None:
        """重写父类方法，else 分支不能有条件表达式。"""
        raise CompilerException("ElseStmt can't have a condition.", self._src_info)


class IfStmt(CondStmt):
    """If 条件分支语句，可包含多条 elif 和 else 分支。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable) -> None:
        """
        初始化 if 语句。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param var_states: 变量状态表。
        """
        super().__init__(_CondKw.IF, src_info, symbol_table, var_states)
        self._branches: list[CondStmt] = []

    def add_branch(self, branch: CondStmt) -> None:
        """添加 elif 或 else 分支。"""
        self._branches.append(branch)

    def as_async(self) -> "Statement":
        new_stmt = super().as_async()
        # 收集子语句须用字节码循环而非map/filter：经C层的回调在递归下降路径上占着C栈帧（见.ai_changes/0.1/213）
        new_stmt._branches = [b.as_async() for b in self._branches]
        return new_stmt

    def as_inline(self, inline_mapping: dict[str, str]) -> "Statement":
        new_stmt = super().as_inline(inline_mapping)
        new_stmt._branches = [b.as_inline(new_stmt.inline_mapping) for b in self._branches]
        return new_stmt

    def check_tail_recursive(self, func_name: str) -> "Statement":
        new_stmt = copy(self)
        new_stmt._stmt = self._stmt.check_tail_recursive(func_name)
        for i, branch in enumerate(self._branches):
            # noinspection PyTypeChecker
            new_branch: CondStmt = branch.check_tail_recursive(func_name)
            # 原先此处把if分支体整体insert_finally_stmt到各分支的退出语句之前
            # （`new_branch.insert_finally_stmt(new_stmt._stmt)`）：分支体被当作
            # "清理语句"内联进兄弟分支内每条return的退出路径，其调试标记与块清理
            # 标签随之内联，而分支体自身还会在正常位置输出一次，生成的C代码因而
            # 出现"redefinition of label '$$N'"；且内联发生在每个if/else语句上，
            # 与是否真的存在尾递归无关。实测最小例
            # `sq p(int k) -> (int r) { if (k > 0) { r = 1; } else { r = 2; return; } }`
            # 编译失败（C编译器报重复标签）。该内联对尾递归模板生成的C代码无任何
            # 影响（去掉前后逐字节相同），故直接取消（见.ai_changes/0.1/205）。
            new_stmt._branches[i] = new_branch
        # 标记取自转换后的语句：check_tail_recursive返回的是副本，原对象上
        # 没有标记（原先这里读self._stmt，if分支内的尾递归调用因而从不被优化，
        # 却仍生成了跳转，链接时报未定义的标签，见.ai_changes/0.1/197一.3）
        marks: list[Optional[str]] = list(map(lambda x: x.tail_recursive_mark, new_stmt._branches)) + \
            [new_stmt._stmt.tail_recursive_mark]
        mark: list[str] = list(filter(lambda x: x is not None, marks))
        new_stmt._tail_recursive_mark = mark[0] if len(mark) > 0 else None
        return new_stmt

    @property
    def global_init_text(self) -> str:
        parts: list[Optional[str]] = [super().global_init_text]
        # 收集子语句文本须用字节码循环而非map/filter或生成器表达式：经C层的回调
        # 在递归下降路径上占着C栈帧（见.ai_changes/0.1/213）
        for branch in self._branches:
            parts.append(branch.global_init_text)
        return "\n".join(filter(lambda x: x is not None and x.strip() != "", parts))

    @property
    def head_text(self) -> Optional[str]:
        parts: list[Optional[str]] = [super().head_text]
        for branch in self._branches:
            parts.append(branch.head_text)
        result = "\n".join(filter(lambda x: x is not None and x.strip() != "", parts))
        return result if result.strip() != "" else None

    def insert_finally_stmt(self, finally_stmt: "Statement") -> None:
        super().insert_finally_stmt(finally_stmt)
        for branch in self._branches:
            branch.insert_finally_stmt(finally_stmt)

    def insert_return_stmt(self, return_stmt: "Statement") -> None:
        super().insert_return_stmt(return_stmt)
        for branch in self._branches:
            branch.insert_return_stmt(return_stmt)

    def insert_tail_recursive_stmt(self, stmt: "Statement") -> None:
        super().insert_tail_recursive_stmt(stmt)
        for branch in self._branches:
            branch.insert_tail_recursive_stmt(stmt)

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Statement":
        new_stmt = super().instantiation(type_args)
        new_stmt._branches = [b.instantiation(type_args) for b in self._branches]
        return new_stmt

    @property
    def new_listeners(self) -> dict[VariableName, str]:
        result: dict[VariableName, str] = dict(self._stmt.new_listeners)
        for branch in self._branches:
            result.update(branch.new_listeners)
        return result

    @property
    def new_variables(self) -> set[VariableName]:
        result: set[VariableName] = set(self._stmt.new_variables)
        for branch in self._branches:
            result |= branch.new_variables
        return result

    def optimize(self, c_part_texts: Optional[list[str]] = None) -> "Statement":
        super().optimize(c_part_texts)
        for i, branch in enumerate(self._branches):
            # 各分支（elif/else）体同样要拿到cpart文本（见.ai_changes/0.1/211五）
            self._branches[i] = _optimize_child(branch, c_part_texts)
        return self

    @property
    def outer_text(self) -> Optional[str]:
        parts: list[Optional[str]] = [super().outer_text]
        for branch in self._branches:
            parts.append(branch.outer_text)
        result = "\n".join(filter(lambda x: x is not None and x.strip() != "", parts))
        return result if result.strip() != "" else None

    def substitute(self, const_vars: dict[VariableName, Expression]) -> "Statement":
        super().substitute(const_vars)
        for i, branch in enumerate(self._branches):
            self._branches[i] = branch.substitute(const_vars)
        return self

    @property
    def variables_states(self) -> dict[VariableName, VariableState]:
        result: dict[VariableName, VariableState] = dict(self._stmt.variables_states)
        for branch in self._branches:
            result.update(branch.variables_states)
        return result

    @property
    def input_variables(self) -> set[VariableName]:
        result: set[VariableName] = set(self._cond_expr.used_variables) | set(self._stmt.input_variables)
        for branch in self._branches:
            result |= branch.input_variables
        return result

    def place_listener_wait(self, var: VariableName,
                            make_wait: Callable[[], Statement]) -> bool:
        """把等待放进各分支体内var的首次使用处（见.ai_changes/0.1/252二.1）。

        原先把if/elif/else视为普通语句、"等待放在整条分支语句之前"（无条件
        执行）：分支体里的try因而**捕不到**等待取回的任务异常——等待在try
        之外先抛了（探针agExpl251A/p16_module_try_in_if；函数体内同样如此，
        探针p01_fn_try_in_if）。用户答复（251-196.txt二.1）"可以改"，改为按分支
        下探：每条使用var的分支体各自在首次使用处等待，未被执行的分支不需要
        等待，其监听器留给后续语句/块末尾兜底（守卫使重复等待为空操作）。

        任一**条件表达式**使用var时仍返回False（等待放在整条语句之前）：
        所有条件都先于各自的分支体求值，只有放在语句之前才能支配全部条件；
        同理，elif/else的条件在更早的分支未命中时才求值，放进某个分支体也
        支配不到它们。
        """
        if self._cond_expr is not None and var in self._cond_expr.used_variables:
            return False
        for branch in self._branches:
            if branch._cond_expr is not None and var in branch._cond_expr.used_variables:
                return False
        placed: bool = False
        # 先if体，再各elif/else体：等待语句的先后顺序与源码一致
        bodies: list[Statement] = [self._stmt] + [branch._stmt for branch in self._branches]
        for body in bodies:
            if body is None:
                continue
            if var not in body.used_variables:
                continue
            if not body.place_listener_wait(var, make_wait):
                # 体内有使用但放不进去（如未完成的块）：退回"语句之前"
                return False
            placed = True
        return placed

    @property
    def used_variables(self) -> set[VariableName]:
        result: set[VariableName] = set(self._cond_expr.used_variables) | set(self._stmt.used_variables)
        for branch in self._branches:
            result |= branch.used_variables
        return result

    @property
    def declared_variables(self) -> set[VariableName]:
        result: set[VariableName] = set(self._stmt.declared_variables)
        for branch in self._branches:
            result |= branch.declared_variables
        return result

    @property
    def _inner_text(self) -> str:
        """渲染if及其全部elif/else分支。

        第一个需要嵌套写法的分支（见CondStmt.needs_nested_else）起，本分支与其
        后全部分支一并交给cond_chain_text改写（见.ai_changes/0.1/204五）。
        """
        result: str = super()._inner_text
        branches: list[CondStmt] = list(self._branches)
        index: int = len(branches)
        for i in range(len(branches)):
            if branches[i].needs_nested_else:
                index = i
                break
        for branch in branches[:index]:
            result += "\n" + branch._inner_text
        if index < len(branches):
            result += "\n" + branches[index].cond_chain_text(branches[index + 1:])
        return result


class CatchStmt(Statement):
    """异常捕获语句（catch 块）。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable) -> None:
        """
        初始化异常捕获语句。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param var_states: 变量状态表。
        """
        super().__init__(src_info, symbol_table, var_states)
        self._except_decl: Optional[VariableName] = None
        self._stmt: Optional[Statement] = None
        self._success_jump_to: str = ""
        self._jump_mark = ""

    def as_async(self) -> "Statement":
        new_stmt = super().as_async()
        new_stmt._stmt = self._stmt.as_async()
        return new_stmt

    def as_inline(self, inline_mapping: dict[str, str]) -> "Statement":
        new_stmt = copy(self)
        new_stmt._stmt = self._stmt.as_inline(new_stmt.inline_mapping)
        new_stmt._inline_mapping.update(new_stmt._stmt.inline_mapping)
        return new_stmt

    def check_tail_recursive(self, func_name: str) -> "Statement":
        new_stmt = copy(self)
        new_stmt._stmt = self._stmt.check_tail_recursive(func_name)
        new_stmt._tail_recursive_mark = new_stmt._stmt.tail_recursive_mark
        if new_stmt._tail_recursive_mark is not None:
            # 体内存在尾递归回跳：把捕获变量的归还插到每条回跳之前
            # （见_insert_except_release_before_tail_jump与.ai_changes/0.1/221）。
            # 不带`*`标记的状态：本方法每次返回新的语句树（_stmt是新的副本），
            # 反复检测最多插入重复的归还，而归还自带`if (e && ...)`与`e = NULL;`
            # 守卫，重复执行为空操作
            new_stmt._insert_except_release_before_tail_jump()
        return new_stmt

    @property
    def global_init_text(self) -> str:
        result = super().global_init_text
        return result + "\n" + self._stmt.global_init_text

    @property
    def head_text(self) -> Optional[str]:
        # 用declaration_text而非type_name_pair_calling：后者是"调用形参"的写法，
        # 既没有结尾分号也没有对象类型的`= NULL`初值（异常变量是对象类型）。
        # 本属性目前无消费者（异常变量的声明由_inner_text中的赋值行承担，
        # 见.ai_changes/0.1/204五），保留一致的写法以免日后接线时重蹈覆辙
        return self._indent_text(self._except_decl.declaration_text)

    @property
    def input_variables(self) -> set[VariableName]:
        return self._stmt.input_variables

    @property
    def used_variables(self) -> set[VariableName]:
        return self._stmt.used_variables

    @property
    def declared_variables(self) -> set[VariableName]:
        """catch子句声明的异常变量与catch体内的变量（其作用域限于catch体）。"""
        return self._stmt.declared_variables | {self._except_decl}

    def place_listener_wait(self, var: VariableName,
                            make_wait: Callable[[], Statement]) -> bool:
        """把等待放进catch体内var的首次使用处（见.ai_changes/0.1/237）。

        子句体是一条独立的执行路径（try体抛出后才进入）：此处放等待使得"首次
        使用在catch里"的形状同样先等待后使用，且等待点就在子句内。
        """
        return self._stmt.place_listener_wait(var, make_wait)

    def insert_finally_stmt(self, finally_stmt: "Statement") -> None:
        self._stmt.insert_finally_stmt(finally_stmt)

    def insert_return_stmt(self, return_stmt: "Statement") -> None:
        self._stmt.insert_return_stmt(return_stmt)

    def insert_tail_recursive_stmt(self, stmt: "Statement") -> None:
        self._stmt.insert_tail_recursive_stmt(stmt)

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "CatchStmt":
        new_stmt = copy(self)
        new_stmt._stmt = self._stmt.instantiation(type_args)
        new_stmt._except_decl = self._except_decl.instantiation(self._except_decl.name, type_args)
        return new_stmt

    @property
    def is_finished(self) -> bool:
        return self._stmt is not None and self._except_decl is not None

    @property
    def new_listeners(self) -> dict[VariableName, str]:
        return self._stmt.new_listeners

    @property
    def new_variables(self) -> set[VariableName]:
        return self._stmt.new_variables | {self._except_decl}

    def optimize(self, c_part_texts: Optional[list[str]] = None) -> "Statement":
        # catch同上：把cpart文本传给体内块（见.ai_changes/0.1/211五）
        self._stmt = _optimize_child(self._stmt, c_part_texts)
        return self

    @property
    def outer_text(self) -> Optional[str]:
        result = "\n".join(filter(lambda x: x is not None, [super().outer_text, self._stmt.outer_text]))
        if result == "":
            return None
        return result

    def remove_mark(self) -> None:
        super().remove_mark()
        self._stmt.remove_mark()

    def set_except_decl(self, except_decl: VariableName) -> None:
        """设置异常捕获变量声明。

        catch子句的类型必须是异常族——判据与`throw`同一句
        `convertible_to(ExceptionTypeName)`（见ThrowStmt.set_expr与.ai_changes/0.1/
        232二.1的答复"应当拒绝"）。非异常类（普通用户类、基本数据类型等）写进
        catch子句时该子句**永不匹配**：运行期的动态检查按类型信息判定，异常对象
        与这种类型不同族，子句是死代码；然而catch变量照常声明、子句体照常生成，
        用户以为接住了异常却什么也没接住。原先这种写法照常编过（见.ai_changes/0.1/
        231五.4），现在在编译期报出。
        """
        if not except_decl.type.convertible_to(ExceptionTypeName, self._symbol_table.symbols):
            raise CompilerException(
                f"Type {symbol_module.display_type_name(except_decl.type, self._symbol_table)} "
                f"cannot be caught: only viola.lang.exception.Exception and its subclasses can be a "
                f"catch type (to catch every exception write `catch {{ ... }}`).", self._src_info)
        self._except_decl = except_decl
        self._symbol_table.add(except_decl, except_decl.name, None)
        self._var_states.set_assigned([except_decl], self._src_info)

    def set_stmt(self, stmt: Statement) -> None:
        """设置 catch 块内的语句。"""
        stmt.indent()
        self._stmt = stmt
        # 捕获变量在体内各return之前也要归还其计数（见_except_exit_release）
        self._except_exit_release()

    @property
    def _except_release_text(self) -> str:
        """获取捕获变量槽位的释放文本（先递减、归零才析构）。

        抛出的表达式把承载该对象的那一次计数交给了传播槽位（$$exc与
        listener->exception，见ThrowStmt），子句开头的赋值又原样把它移到catch
        变量上（不retain），故本子句收尾时要归还这一次计数——与其它对象的释放
        同一写法：先递减、归零才析构（见.ai_changes/0.1/190）。原先直接调__del__而
        不递减，而析构函数体都在`if (_this->$refCount == 0)`之内，守卫恒不成立：
        被捕获的异常连同它的message永不析构，每执行一轮抛出→捕获就泄漏一个异常
        （见.ai_changes/0.1/206一）。

        析构函数按子句声明的类型取（destructor_name按类型实际注册的析构方法取名，
        见.ai_changes/0.1/102）；子句类型可以是基类而对象是子类实例（如
        catch (Exception e)接住RuntimeException），子类结构体以父类布局开头、
        实例的$parent恒为NULL，故基类析构足以释放整个对象。
        """
        return release_text(
            self._except_decl.name,
            f"{destructor_name(self._except_decl.type)}({self._except_decl.name}, listener);")

    def _handled_context_attach_text(self) -> str:
        """获取"把正在处理的异常挂成新异常的上下文"的语句文本（见.ai_changes/0.1/234）。

        catch体内**以非throw方式**上报的异常（体内局部量的析构、运行库失败上报等）
        原先整条丢掉"正在处理的异常"：那些上报点直接写listener/`$$exc`，而把本条
        挂成上下文链的机制（HandledException栈→raiseWithContext）只为`throw`语句
        实现（见.ai_changes/0.1/229一.34）。手册的口径是"catch体内出现新异常时把正在
        处理的异常挂成它的上下文链"（与CPython的`__context__`同形），故子句内离开
        体时（走到子句尾部、或体内return/尾递归回跳）补一次挂接。

        文本形如`if ($$exc != NULL && $$exc != <catch变量>) { raiseWithContext(listener, $$exc, <变量>); }`：
        - `$$exc`为空表示体内没有新异常（正常走到末尾），不挂；
        - `$$exc`与catch变量是同一对象（体内`throw e;`重抛）时不挂，避免自环；
        - 链为被挂的对象计一次数，catch变量自己那一份仍由子句末尾/退出路径的
          归还负责（两处互不重叠，与throw路径的借用口径一致）。
        挂接走`raiseWithContext`（内部是attachContext）而不是`suppress`：后者会把
        被挂异常自己的`$suppressedNext`置空、**截断它自己的上下文链**（嵌套catch
        里被处理的那条本身带着更外层的链，只挂它一条会让更外层那条的文本丢失、
        且它已计入链的那一份引用再无人释放——实测见五.8）；attachContext把
        "context连同它自己的链"整体接到尾部，与throw路径同一形状。
        """
        # noinspection PyTypeChecker
        var: VariableName = self._except_decl
        cast: str = implicit_cast_prefix(self._except_decl.type, ExceptionTypeName)
        return (f"if ($$exc != NULL && $$exc != {cast}{var.name}) "
                f"{{ {RAISE_WITH_CONTEXT_EXC_FUNC}(listener, $$exc, {cast}{var.name}); }}")

    def _except_exit_release(self) -> None:
        """把catch变量的释放插到catch体内各return语句之前。

        子句末尾的释放（见_inner_text）在体内throw时仍会执行：throw的尾部跳转
        （`if ($$exc) goto $$N;`）以子句内的清理标签为目标，该标签就位于那段释放
        之前，异常路径因而同样归还计数；但体内的return跳到函数级清理标签，直接
        离开本子句的C作用域，子句末尾那段代码不可达，捕获到的异常因而只增不减
        （见.ai_changes/0.1/206一）。故与块对其变量在退出路径上的处理一致
        （见BlockStmt.finish的退出路径释放），把同一释放插到体内各return之前。

        只插return、不插throw（用insert_return_stmt而非insert_finally_stmt）：
        throw路径已由子句末尾的释放负责，重复插入会对同一对象递减两次，把仍在
        传播的异常提前析构；且throw语句对借来的对象（`throw e`，见ThrowStmt）先
        retain后发布，插入在它之前的释放会先把它析构掉，随后的retain落在已释放的
        内存上（见.ai_changes/0.1/206一）。除return外，体内其余退出方式（throw与
        正常走到子句末尾）都经过子句末尾的释放，两条路径互斥，守卫使重复执行为
        空操作。

        释放按变量引用构造（与BlockStmt._release_variable同一写法）而不是直接拼
        文本：泛型实例化后变量的类型与C名都会变，文本须在输出期按当时的类型渲染
        （见.ai_changes/0.1/195）。
        """
        if self._except_decl is None or self._stmt is None:
            return
        for stmt in self._except_release_stmts():
            self._stmt.insert_return_stmt(stmt)

    def _insert_except_release_before_tail_jump(self) -> None:
        """把catch变量的释放插到catch体内各尾递归回跳之前（见.ai_changes/0.1/221）。

        子句末尾那段释放对回跳不可达：回跳是`goto <函数级循环回跳清理标签>`，
        直接从子句的C作用域离开，故以尾递归调用结束的子句每轮泄漏一个异常对象
        与其message——本会话复现了3种形状（体末尾只有回跳、体末尾回跳前有局部
        对象、异步）各50轮全部"Exc new/del=50/0"（见.ai_changes/0.1/220一.35）。

        插入点由值表达式自身给出：回跳的goto在尾递归调用的front_text末尾输出，
        故释放必须挂在那个调用上（见TailRecursiveCall.set_pre_jump_stmts与
        Statement.insert_tail_recursive_stmt）。这一步在尾递归检测时执行——
        与_except_exit_release（在set_stmt时插return）不同，回跳在彼时尚未转换、
        无从判断体内有没有回跳。
        """
        if self._except_decl is None or self._stmt is None:
            return
        for stmt in self._except_release_stmts():
            self._stmt.insert_tail_recursive_stmt(stmt)

    def _except_release_stmts(self) -> list[Statement]:
        """构造"归还捕获变量"的语句序列（见_except_release_text的计数说明）。

        两处插入（各return之前、各尾递归回跳之前）共用同一构造：各自新建一批
        语句对象，互不共享（同一批语句被插入两处会让其中一处的渲染状态影响另一处）。
        """
        # noinspection PyTypeChecker
        var: VariableName = self._except_decl
        # 退出路径（return/尾递归回跳）上也要先把"正在处理的异常"挂成体内新异常的
        # 上下文（与子句尾部的挂接同一份文本，见_handled_context_attach_text）：
        # 这两条路径直接离开子句，走不到子句尾部那段
        attach_stmt: CStmt = CStmt(self._src_info, self._symbol_table, self._var_states)
        attach_stmt.add_text(self._handled_context_attach_text())
        attach_stmt.remove_jump_mark()
        attach_stmt.remove_mark()
        attach_stmt._is_generated = True
        # 递减与判断合并在同一个条件里（见BlockStmt._release_variable的说明）
        guard_stmt: CStmt = CStmt(self._src_info, self._symbol_table, self._var_states)
        guard_stmt.add_text(f"if ({var.name} && {REFCOUNT_DEC_FUNC}(&{var.name}->$refCount) == 0) {{")
        release_stmt: OpStmt = OpStmt(self._src_info, self._symbol_table, self._var_states)
        call_op: CallOp = CallOp(self._src_info, self._symbol_table)
        call_op._is_internal = True
        attr_op: AttrOp = AttrOp(self._src_info, self._symbol_table)
        attr_op.set_attr("__del__")
        attr_op.set_caller(VariableRef(self._src_info, self._symbol_table, var))
        call_op.set_func(attr_op)
        release_stmt.set_expr(call_op)
        release_stmt.indent()
        end_guard_stmt: CStmt = CStmt(self._src_info, self._symbol_table, self._var_states)
        end_guard_stmt.add_text("}")
        null_stmt: CStmt = CStmt(self._src_info, self._symbol_table, self._var_states)
        null_stmt.add_text(f"\t{var.name} = NULL;")
        result: list[Statement] = [attach_stmt, guard_stmt, release_stmt, end_guard_stmt, null_stmt]
        for stmt in result:
            # return路径上不再跳转（异常清理路径上的释放同样如此）；也不带调试标记：
            # 同一释放被插到体内每条return语句，带标记会重复输出标记声明
            stmt.remove_mark()
            stmt.remove_jump_mark()
            stmt._is_generated = True
        return result

    def set_success_jump_to(self, jump_to: str) -> None:
        """设置异常处理成功后的跳转目标标签。"""
        self._success_jump_to = jump_to

    def substitute(self, const_vars: dict[VariableName, Expression]) -> "Statement":
        self._stmt = self._stmt.substitute(const_vars)
        return self

    @property
    def variables_states(self) -> dict[VariableName, VariableState]:
        """获取语句修改变量的状态映射。

        除体内语句的修改外，还包含**捕获变量自身的赋值**：catch参数的赋值由运行时
        在进入子句时完成（见set_except_decl），编译器不在C层写它，故它不出现在任何
        体内语句的variables_states里——"读取了从未赋值的变量"检查（见.ai_changes/0.1/
        213二.3）据此把它当成已赋值，否则`catch (Exception e) { ... e.what() ... }`
        一律被误报（见.ai_changes/0.1/213五.1）。
        """
        result: dict[VariableName, VariableState] = \
            dict(self._stmt.variables_states) if self._stmt is not None else {}
        if self._except_decl is not None:
            result[self._except_decl] = VariableState.ASSIGNED
        return result

    @property
    def _inner_text(self) -> str:
        except_vtable_name: str = self._except_decl.type.name + "$$vtable"
        # 待处理异常（$$exc）按基类Exception持有，而本子句可以把对象接到任意异常
        # 子类的变量上（如catch (RuntimeException e)）：子类指针由基类指针显式
        # 转换而来在C层是安全的（上面的检查已确认对象确实是该子类，且子类结构体
        # 以父类的完整布局开头），但对基类指针的隐式赋值C编译器报
        # -Wincompatible-pointer-types，故补一个显式C转换
        # （见.ai_changes/0.1/205一.3(a)）。子句类型就是基类时空串，文本不变。
        catch_cast: str = implicit_cast_prefix(ExceptionTypeName, self._except_decl.type)
        # 子句收尾归还catch变量持有的那一次计数（见_except_release_text）。
        # 本语句文本嵌在上面的if体内，释放文本整体缩进一级
        except_release: str = "\n".join(
            "\t" + line for line in self._except_release_text.split("\n"))
        # 体内的语句在"正在处理的异常=本子句的catch变量"这一渲染期上下文里渲染
        # （见handled_exception_name与.ai_changes/0.1/229一.34）：体内throw抛出的新异常
        # 据此把本条挂成上下文链。压栈/弹栈必须成对（渲染中途出错时同样要弹），
        # 且只包住体的渲染——释放文本、成功跳转等不涉及该上下文。
        push_handled_exception(self._except_decl.name, self._except_decl.type)
        try:
            body_text: str = self._stmt.text
        finally:
            pop_handled_exception()
        result: list[Optional[str]] = [
            # fast path：抛出对象的实际类型恰好是本子句的类型时直接命中，省掉一次
            # convertibleTo调用（后者要沿$parent链与接口表查找，见.ai_changes/0.1/202一.7）
            f"if ((void *)$$exc->$$vtable == (void *)&{except_vtable_name} || "
            f"{CONVERTIBLE_TO_FUNC}($$exc->$$vtable, &{except_vtable_name})) {{",
            self._stmt.head_text,
            f"\t{self._except_decl.type_name_pair_calling} = {catch_cast}$$exc;",
            # 捕获成功后清除待处理异常：否则catch块内后续语句的异常检查会
            # 立即跳转到清理标签，catch块无法继续执行
            "\t$$exc = NULL;",
            "\tlistener->exception = NULL;",
            body_text,
            # 体内以非throw方式上报了异常时，把正在处理的异常挂成它的上下文（见
            # _handled_context_attach_text）；正常走到末尾（$$exc为空）时不动作
            f"\t{self._handled_context_attach_text()}",
            except_release,
            f"\t{self._except_decl.name} = NULL;",
            f"\tgoto {self._success_jump_to};",
            "}"
        ]
        return "\n".join(list(filter(lambda x: x is not None, result)))


class FinallyStmt(Statement):
    """Finally 语句（资源清理块）。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable) -> None:
        """
        初始化 finally 语句。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param var_states: 变量状态表。
        """
        super().__init__(src_info, symbol_table, var_states)
        self._stmt: Optional[Statement] = None
        # 进入finally体时"正在传播的异常"的暂存变量C名（见_inner_text）：
        # 体的语句末尾都带"有异常则跳转到清理标签"的检查（见Statement.text），
        # 不暂存并清空的话，异常路径上体只执行到第一条语句的检查为止
        self._park_name: str = "$$exc_parked$" + self._symbol_table.get_counter()

    def as_async(self) -> "Statement":
        new_stmt = super().as_async()
        new_stmt._stmt = self._stmt.as_async()
        return new_stmt

    def as_inline(self, inline_mapping: dict[str, str]) -> "Statement":
        new_stmt = copy(self)
        new_stmt._stmt = self._stmt.as_inline(new_stmt.inline_mapping)
        new_stmt._inline_mapping.update(new_stmt._stmt.inline_mapping)
        return new_stmt

    def check_tail_recursive(self, func_name: str) -> "Statement":
        return self

    @property
    def global_init_text(self) -> Optional[str]:
        return self._stmt.global_init_text

    @property
    def head_text(self) -> Optional[str]:
        return None

    @property
    def input_variables(self) -> set[VariableName]:
        return self._stmt.input_variables

    @property
    def used_variables(self) -> set[VariableName]:
        return self._stmt.used_variables

    @property
    def declared_variables(self) -> set[VariableName]:
        return self._stmt.declared_variables

    def place_listener_wait(self, var: VariableName,
                            make_wait: Callable[[], Statement]) -> bool:
        """把等待放进finally体内var的首次使用处（见.ai_changes/0.1/237）。"""
        return self._stmt.place_listener_wait(var, make_wait)

    def insert_finally_stmt(self, finally_stmt: "Statement") -> None:
        """把语句插到finally体内各退出语句（return/throw）之前。

        原先是空操作：finally体内的**提前return**因而不经过"退出路径上的等待"
        ——入队的异步任务在函数退出时无人等待，任务异常要到进程退出的兜底
        报告才出现（实测探针k4，见.ai_changes/0.1/237五.3）。finally体内的
        return是离开函数的退出路径，与try体/catch子句里的return同一处理。
        """
        if self._stmt is not None:
            self._stmt.insert_finally_stmt(finally_stmt)

    def insert_return_stmt(self, return_stmt: "Statement") -> None:
        """把语句插到finally体内各return语句之前。

        本try自身插给try体/catch子句的"跳到本finally体"不经过finally体
        （见TryStmt.set_finally_stmt），故不会自我循环；但finally体内的return
        是离开函数的退出路径，外层try（带finally）的清理必须照常执行
        （见.ai_changes/0.1/205）。
        """
        self._stmt.insert_return_stmt(return_stmt)

    def insert_tail_recursive_stmt(self, stmt: "Statement") -> None:
        # finally体里的尾递归回跳同样是"离开子句作用域"的退出路径：外层catch的
        # 归还必须插在它之前（见.ai_changes/0.1/221）
        self._stmt.insert_tail_recursive_stmt(stmt)

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Statement":
        new_stmt = copy(self)
        new_stmt._stmt = self._stmt.instantiation(type_args)
        return new_stmt

    @property
    def is_finished(self) -> bool:
        return self._stmt is not None

    @property
    def new_listeners(self) -> dict[VariableName, str]:
        return self._stmt.new_listeners

    @property
    def new_variables(self) -> set[VariableName]:
        return self._stmt.new_variables

    def optimize(self, c_part_texts: Optional[list[str]] = None) -> "Statement":
        # finally体同上：把cpart文本传给体内块（见.ai_changes/0.1/211五）
        self._stmt = _optimize_child(self._stmt, c_part_texts)
        return self

    @property
    def outer_text(self) -> Optional[str]:
        result = "\n".join(filter(lambda x: x is not None, [super().outer_text, self._stmt.outer_text]))
        if result == "":
            return None
        return result

    def remove_mark(self) -> None:
        super().remove_mark()
        self._stmt.remove_mark()

    def set_stmt(self, stmt: Statement) -> None:
        """设置 finally 块内的语句。

        同时把"交回暂存的异常"插入体内各退出语句之前（见_inner_text）：体内的
        return直接离开函数，改写了$$exc的话进入finally时正在传播的异常就被丢弃
        了——该异常尚未被catch处理，按"任何被引发的异常都不会被丢弃"的规则应当
        继续传播（见手册"异常处理"）。
        与块的退出路径等待/释放同一机制插入（见BlockStmt.finish），故本语句
        位于它们之后、紧邻退出语句。

        唯独throw语句不接收本语句（见ThrowStmt.insert_finally_stmt）：体经
        throw退出时体末的合并（见_inner_text）已把暂存者挂到本次抛出者上，
        而在throw之前取回暂存者会让被抛表达式里的就地构造看到"异常在飞"。
        """
        stmt.indent()
        self._stmt = stmt
        restore_stmt: CStmt = CStmt(self._src_info, self._symbol_table, self._var_states)
        restore_stmt.set_text("\n".join([
            f"if ({self._park_name} != NULL) {{",
            f"\tif ($$exc == NULL) {{ $$exc = {self._park_name}; listener->exception = $$exc; }}",
            # 退出前又出现了别的异常（如嵌套结构的清理路径取回了任务异常）时
            # 不丢弃暂存者，而是按"同时出现的多个异常都会被报告"挂到它的
            # 被抑制异常链上（见_inner_text的合并规则）；suppress为链上计了
            # 一次数、暂存槽位不再持有它，故归还暂存槽位那一次计数——不归还
            # 的话这次计数永远留着（见.ai_changes/0.1/206一）
            f"\telse {{",
            f"\t\t{SUPPRESS_EXC_FUNC}($$exc, {self._park_name});",
            *map(lambda line: "\t\t" + line, self._parked_release_text.split("\n")),
            f"\t}}",
            # 交出即置空：暂存槽位在两条分支里都不再持有那次计数，收尾的合并
            # （见_inner_text）据此判断暂存者是否还在手上——不置空的话，交出
            # 之后又来一次合并会把同一个对象再释放一次（对象可能已被链的析构
            # 释放，见.ai_changes/0.1/206一）
            f"\t{self._park_name} = NULL;",
            "}"]))
        # 退出路径上不再跳转，与块的退出路径等待/释放一致
        restore_stmt.remove_jump_mark()
        restore_stmt.remove_mark()
        # 编译器生成的语句（见_GENERATED_STMT_TYPES）：不置位会被尾递归检测
        # 当作一条源码语句，其前的自递归调用不再被识别为尾调用（见.ai_changes/0.1/209）
        restore_stmt._is_generated = True
        # 标记为finally的"暂存异常归还"（见ThrowStmt.insert_finally_stmt）：
        # throw语句对它要改走体末的合并，不接收本语句
        restore_stmt._is_park_restore = True
        stmt.insert_finally_stmt(restore_stmt)

    def substitute(self, const_vars: dict[VariableName, Expression]) -> "FinallyStmt":
        self._stmt = self._stmt.substitute(const_vars)
        return self

    @property
    def variables_states(self) -> dict[VariableName, VariableState]:
        return self._stmt.variables_states

    @property
    def _inner_text(self) -> str:
        """渲染finally体：先把"正在传播的异常"暂存起来、清空后执行体，再交回/合并。

        finally体在异常传播路径上执行：体的标签由TryStmt输出，进入时$$exc即正在
        传播的异常。体的语句末尾都带`if ($$exc) goto <清理标签>;`（见Statement.text），
        若不在进入时把该异常暂存并清空，体内的第一条语句执行完就跳转到体的清理
        路径，其余语句全部被跳过——即异常路径上finally体只执行第一条语句。
        这与catch子句的同类处理一致（见CatchStmt._inner_text：捕获成功后清空
        待处理异常）。listener->exception一并清空：体内语句的"取回缓存的异常"
        会把该字段的值重新写回$$exc，暂存因而失去作用。

        体的执行结果按"同时出现的多个异常都会被报告"的规则合并（见手册"异常
        处理"）：体内又出现异常时它为主异常、暂存的异常挂到其被抑制异常链上
        （与throw语句在异常传播路径上的处理一致）；体内没有新异常时交回暂存者，
        由本语句末尾的异常检查继续向外传播。
        """
        result: list[str] = [
            "{",
            f"\t{EXCEPTION_T} *{self._park_name} = $$exc;",
            "\t$$exc = NULL;",
            "\tlistener->exception = NULL;",
            "\tdo {",
            self._stmt.text,
            "\t} while (0);",
            "\tif ($$exc != NULL) {",
            # 暂存者的那一次计数在挂链后要归还：suppress为链上的额外异常计了一次数
            # （链表持有，由主异常的析构负责释放），暂存槽位不再持有它——不归还的话
            # 这次计数永远留着，被抑制的异常连同它的message随链一起泄漏
            # （见.ai_changes/0.1/206一）。主异常恰是暂存者自身时suppress直接返回、
            # 链表并没有多出一次计数，故此时不归还（对象仍是正在传播的主异常，
            # 由接住它的catch归还）。退出路径上已交出的暂存者被置空
            # （见set_stmt的restore_stmt），故此处处理的只是仍在手上的那种。
            f"\t\tif ({self._park_name} != NULL && $$exc != {self._park_name}) {{",
            f"\t\t\t{SUPPRESS_EXC_FUNC}($$exc, {self._park_name});",
            *map(lambda line: "\t\t\t" + line, self._parked_release_text.split("\n")),
            "\t\t}",
            "\t\tlistener->exception = $$exc;",
            "\t} else {",
            f"\t\t$$exc = {self._park_name};",
            "\t\tif ($$exc != NULL) { listener->exception = $$exc; }",
            "\t}",
            "}"
        ]
        return "\n".join(result)

    @property
    def _parked_release_text(self) -> str:
        """获取暂存槽位（_park_name）的释放文本（先递减、归零才析构）。

        暂存槽位按基类Exception持有（与$$exc同一类型），故析构走基类入口；
        实例的$parent恒为NULL、子类结构体以父类布局开头，基类析构足以释放
        子类实例（与CatchStmt._except_release_text同一理由）。
        """
        return release_text(
            self._park_name,
            f"{destructor_name(ExceptionTypeName)}({self._park_name}, listener);")


class TryStmt(Statement):
    """Try 异常处理语句，包含 try、catch 和 finally 块。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable) -> None:
        """
        初始化 try 语句。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param var_states: 变量状态表。
        """
        super().__init__(src_info, symbol_table, var_states)
        self._try_stmt: Optional[Statement] = None
        self._except_stmt: list[CatchStmt] = []
        self._finally_stmt: Optional[FinallyStmt] = None
        self._exc_mark_name: str = self._symbol_table.get_counter()
        self._finally_mark_name: str = self._symbol_table.get_counter()
        self._is_finished: bool = False
        # "有return正在离开本try"的标志（见set_finally_stmt）：return会以goto离开
        # try体，绕过位于do-while之外的finally体，故return先置位该标志并跳到
        # finally体，finally体执行完再据标志决定是否退出函数
        self._ret_in_flight_name: str = "$$ret_in_flight$" + self._symbol_table.get_counter()
        # 外层try（带finally）插进来的"跳到外层finally体"的语句：本try的finally体
        # 执行完之后，若有return正在离开，则接着执行它们（见insert_return_stmt）
        self._return_continuation_list: list[Statement] = []
        # "有循环回跳正在经过本try的finally体"的标志（见check_tail_recursive）：
        # 体内（含catch子句）的循环回跳要经过finally体，故回跳先置位该标志并跳到
        # 本try的finally标记，finally体执行完再据标志继续回跳（见.ai_changes/0.1/209）
        self._tail_in_flight_name: str = "$$tail_in_flight$" + self._symbol_table.get_counter()
        # 本标志是否真的被用到（决定是否声明它，见_inner_text）
        self._tail_in_flight_used: bool = False
        # 本try的finally体执行完、回跳仍在途时接着执行的文本。None表示自行跳到
        # 函数级循环回跳清理标签（_tail_cleanup_jump_text）；外层带finally的try会
        # 把它改成外层的回跳入口，使回跳逐层向外经过每层finally体
        self._tail_continuation_text: Optional[str] = None
        # 本try的结束后回跳要跳去的函数级循环回跳清理标签文本（由体内的调用取到）
        self._tail_cleanup_jump_text: Optional[str] = None

    def add_except_stmt(self, except_stmt: CatchStmt) -> None:
        """添加一个 catch 异常捕获子句。

        不设置跳转标记：catch子句末尾的`if ($$exc) goto <标记>;`（见Statement.text）
        只在"本子句的类型不匹配"时执行，此时应当顺序尝试后面的catch子句，而跳转
        标记统一指向finally标签会越过其余子句（实测`catch A e {} catch B e {}`
        中B子句永远不被尝试，异常直接从函数抛出，见.ai_changes/0.1/199二.8）。
        匹配成功的子句在其末尾无条件`goto`成功标签（见CatchStmt._inner_text），
        其块内的异常路径同样以该`goto`结束，故不依赖跳转标记。
        """
        except_stmt.indent()
        except_stmt.indent()
        except_stmt.set_success_jump_to(self._finally_mark_name)
        except_stmt.remove_jump_mark()
        self._except_stmt.append(except_stmt)

    def as_async(self) -> "Statement":
        # noinspection PyTypeChecker
        new_stmt: TryStmt = super().as_async()
        new_stmt._try_stmt = self._try_stmt.as_async()
        return new_stmt

    def as_inline(self, inline_mapping: dict[str, str]) -> "Statement":
        new_stmt = copy(self)
        new_stmt._try_stmt = self._try_stmt.as_inline(new_stmt.inline_mapping)
        new_stmt._inline_mapping.update(new_stmt._try_stmt.inline_mapping)
        for i, except_stmt in enumerate(new_stmt._except_stmt):
            # noinspection PyTypeChecker
            new_stmt._except_stmt[i] = except_stmt.as_inline(new_stmt.inline_mapping)
            new_stmt._inline_mapping.update(except_stmt.inline_mapping)
        if new_stmt._finally_stmt is not None:
            # noinspection PyTypeChecker
            new_stmt._finally_stmt = new_stmt._finally_stmt.as_inline(new_stmt.inline_mapping)
            new_stmt._inline_mapping.update(new_stmt._finally_stmt.inline_mapping)
        return new_stmt

    def check_tail_recursive(self, func_name: str) -> "Statement":
        """检查并处理尾递归优化（try体与catch子句一并参与，见.ai_changes/0.1/205、209）。

        try体原先不参与（见.ai_changes/0.1/205）：体内调用点被转换后，标记只从
        catch子句里取，函数体拿不到标记、不生成循环回跳所需的
        `<函数>$$tailRecursive$$tailRecursiveCleanup`标签，生成的C代码含
        "use of undeclared label"。现在标记先取try体（有转换时）再取catch子句
        （见下），标签随之正确生成。

        体内转换后回跳不能直接跳到函数级清理标签——那会跳过finally体（finally
        体位于do-while之外，只有正常路径与异常路径经过它）。带finally的try因而
        把回跳改为"置位本try的$$tail_in_flight标志并跳到本try的finally标记"
        （见_redirect_tail_jumps）：finally体执行完后据标志继续回跳，逐层向外
        经过每层finally体，最后跳到函数级循环回跳清理标签。

        表达式侧尚未支持改写回跳目标时（见_tail_jump_redirect_available）不进入
        带finally的try体：回跳会跳过finally体，宁可不优化。
        """
        new_stmt = copy(self)
        mark: Optional[str] = None
        if new_stmt._finally_stmt is None or _tail_jump_redirect_available():
            new_stmt._try_stmt = self._try_stmt.check_tail_recursive(func_name)
            mark = new_stmt._try_stmt.tail_recursive_mark
        for i, except_stmt in enumerate(new_stmt._except_stmt):
            # noinspection PyTypeChecker
            new_stmt._except_stmt[i] = except_stmt.check_tail_recursive(func_name)
            if mark is None:
                mark = new_stmt._except_stmt[i].tail_recursive_mark
        new_stmt._tail_recursive_mark = mark
        if mark is not None and new_stmt._finally_stmt is not None:
            new_stmt._redirect_tail_jumps()
        return new_stmt

    @property
    def tail_jump_text(self) -> str:
        """获取"置位本try的回跳标志并跳到本try的finally标记"的文本（见.ai_changes/0.1/209）。"""
        return f"{self._tail_in_flight_name} = 1; goto {self._finally_mark_name};"

    def _redirect_tail_jumps(self) -> None:
        """把本try体内（含catch子句）已转换的回跳改为经过本try的finally体。

        只有尚未被内层try改写的调用才改写（内层try先于本try检测，它才是离调用
        最近的finally；本try只是它外面的那一层，见_chain_tail_continuation）。
        内层try的回跳续体同样串到本try的回跳入口上，使回跳逐层向外依次经过每层
        finally体。
        """
        calls: list[TailRecursiveCall] = []
        tries: list[TryStmt] = []
        _collect_tail_recursive_nodes(self._try_stmt, calls, tries)
        for except_stmt in self._except_stmt:
            _collect_tail_recursive_nodes(except_stmt, calls, tries)
        if len(calls) == 0 and len(tries) == 0:
            return
        for call in calls:
            if call.tail_jump_text is None:
                call.set_tail_jump_text(self.tail_jump_text)
        for inner in tries:
            # 内层try的finally体之后接着跳到本try的回跳入口（再经过本try的finally体）
            inner._tail_continuation_text = self.tail_jump_text
        # 本try的续体默认跳函数级循环回跳清理标签；没有直接调用时从内层try取该标签
        # （标签文本由转换出的调用持有，内层try检测得更早，必定已有）
        for call in calls:
            self._tail_cleanup_jump_text = f"goto {call.tail_recursive_cleanup_mark};"
            break
        if self._tail_cleanup_jump_text is None:
            for inner in tries:
                self._tail_cleanup_jump_text = inner._tail_cleanup_jump_text
                break
        self._tail_in_flight_used = True

    @property
    def global_init_text(self) -> Optional[str]:
        result: str = self._try_stmt.global_init_text
        return result if result is not None and result.strip() != "" else None

    @property
    def head_text(self) -> Optional[str]:
        return None

    @property
    def input_variables(self) -> set[VariableName]:
        """try/catch/finally各段作为**输入**读取的变量。

        finally体原先未计入（见.ai_changes/0.1/237）：只在finally里使用的变量因而
        在所属块的输入集合中整体缺失——fn函数体的依赖排序会把它当作无用语句
        丢弃（该排序按输入/输出找根语句），异步等待的首次使用定位也看不到它
        （见TryStmt.place_listener_wait）。used_variables一直含finally（见该
        属性的说明），两者口径此处对齐。
        """
        result: set[VariableName] = set(self._try_stmt.input_variables)
        for except_stmt in self._except_stmt:
            result |= except_stmt.input_variables
        if self._finally_stmt is not None:
            result |= self._finally_stmt.input_variables
        return result

    @property
    def used_variables(self) -> set[VariableName]:
        """try/catch/finally各分支读取的全部变量。

        释放语句的定位按本属性判断最后一次使用：try块内的调用以及finally块
        读取的变量同样算作使用（原先只统计input_variables，块内已赋值的变量
        被减去，导致释放语句被插到仍在使用该变量的语句之前，
        见.ai_changes/0.1/115）。
        """
        result: set[VariableName] = set(self._try_stmt.used_variables)
        for except_stmt in self._except_stmt:
            result |= except_stmt.used_variables
        if self._finally_stmt is not None:
            result |= self._finally_stmt.used_variables
        return result

    @property
    def declared_variables(self) -> set[VariableName]:
        result: set[VariableName] = set(self._try_stmt.declared_variables)
        for except_stmt in self._except_stmt:
            result |= except_stmt.declared_variables
        if self._finally_stmt is not None:
            result |= self._finally_stmt.declared_variables
        return result

    def insert_finally_stmt(self, finally_stmt: "Statement") -> None:
        """把语句插到try体、各catch子句与finally体内每条退出语句之前。

        finally体原先未转发（见.ai_changes/0.1/237五.3）：finally体内的提前
        return收不到"退出路径上的等待"，任务异常要到进程退出的兜底报告才出现。
        """
        self._try_stmt.insert_finally_stmt(finally_stmt)
        for exc in self._except_stmt:
            exc.insert_finally_stmt(finally_stmt)
        if self._finally_stmt is not None:
            self._finally_stmt.insert_finally_stmt(finally_stmt)

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Statement":
        new_stmt = copy(self)
        new_stmt._try_stmt = self._try_stmt.instantiation(type_args)
        new_stmt._except_stmt = [
            except_stmt.instantiation(type_args) for except_stmt in self._except_stmt]
        # finally体原先**没有**参与实例化：泛型函数体里finally内声明的局部量
        # 保留着占位类型T，声明文本按占位符生成时被跳过（`declaration_text`对
        # 未完全实例化的类型给不出声明），生成的C里只剩赋值、C阶段报
        # `use of undeclared identifier 'x$$$_14'`；体内的类型渲染（异步整元组
        # 目标、返回值槽位等）还会直接报`Generic argument is not instantiated.`
        # （见.ai_changes/0.1/256五·AG256-D3）。
        if new_stmt._finally_stmt is not None:
            new_stmt._finally_stmt = new_stmt._finally_stmt.instantiation(type_args)
        return new_stmt

    @property
    def is_finished(self) -> bool:
        return len(self._except_stmt) > 0

    @property
    def new_listeners(self) -> dict[VariableName, str]:
        return {}

    @property
    def new_variables(self) -> set[VariableName]:
        """try体、各catch子句与finally体引入的变量（见.ai_changes/0.1/237）。

        finally体原先未计入（与input_variables同一处修正）：只在finally体里给
        返回值槽位赋值的try在fn函数体里因而不被当作根语句，整条try（含其子句）
        被依赖排序丢弃。
        """
        result: set[VariableName] = set(self._try_stmt.new_variables)
        for except_stmt in self._except_stmt:
            result |= except_stmt.new_variables
        if self._finally_stmt is not None:
            result |= self._finally_stmt.new_variables
        return result

    def optimize(self, c_part_texts: Optional[list[str]] = None) -> "Statement":
        # 体内块（try体、各catch子句、finally体）要拿到同一批cpart文本：cpart可能在
        # 其中一个体内，其提到的变量声明也在该体内——不传下去就会被常量折叠删掉、
        # cpart引用到未声明的标识符（见.ai_changes/0.1/211五）
        self._try_stmt = _optimize_child(self._try_stmt, c_part_texts)
        self._except_stmt = [_optimize_child(except_stmt, c_part_texts) for except_stmt in self._except_stmt]
        # finally体同样参与优化（见.ai_changes/0.1/212二.19）：原先只对try体与各catch
        # 子句调用，finally体从不折叠（同一句放try体被折叠、放finally体保留）。
        # 折叠的守卫（cpart文本、托管类型的释放定位）与之一起生效：finally体里
        # cpart引用到的常量初值局部量同样不能被连声明删掉（见.ai_changes/0.1/211三.7）
        self._finally_stmt = _optimize_child(self._finally_stmt, c_part_texts)
        return self

    @property
    def outer_text(self) -> Optional[str]:
        """获取try语句的外层代码文本（try体、各catch子句与finally体）。

        finally体原先未计入：其中声明的闭包的定义同样不会输出到模块级
        （见CondStmt.outer_text与.ai_changes/0.1/199二.8）。
        """
        texts: list[Optional[str]] = [
            super().outer_text,
            self._try_stmt.outer_text,
        ]
        # 收集子语句文本须用字节码循环而非map/filter：经C层的回调在递归下降路径上占着C栈帧（见.ai_changes/0.1/213）
        for except_stmt in self._except_stmt:
            texts.append(except_stmt.outer_text)
        if self._finally_stmt is not None:
            texts.append(self._finally_stmt.outer_text)
        return "\n".join(filter(lambda x: x is not None, texts))

    def place_listener_wait(self, var: VariableName,
                            make_wait: Callable[[], Statement]) -> bool:
        """把等待放进本try内var首次使用所在的那一段（见.ai_changes/0.1/237）。

        三段（try体、各catch子句、finally体）各自是独立的执行路径：任一段
        使用了var、且该路径到达使用前没经过别的段的等待时，这一段自己要先
        等待。多段各自放置的等待由"调用结构体非NULL"守卫，先执行的那次做完
        之后其余是空操作（与清理路径/退出路径上的重复等待同一机制）。
        """
        placed: bool = False
        if var in self._try_stmt.used_variables:
            if not self._try_stmt.place_listener_wait(var, make_wait):
                return False
            placed = True
        for except_stmt in self._except_stmt:
            if var in except_stmt.used_variables:
                if not except_stmt.place_listener_wait(var, make_wait):
                    return False
                placed = True
        if self._finally_stmt is not None and var in self._finally_stmt.used_variables:
            if not self._finally_stmt.place_listener_wait(var, make_wait):
                return False
            placed = True
        return placed

    def remove_mark(self) -> None:
        super().remove_mark()
        self._try_stmt.remove_mark()
        for except_stmt in self._except_stmt:
            except_stmt.remove_mark()
        if self._finally_stmt is not None:
            self._finally_stmt.remove_mark()

    def set_finally_stmt(self, finally_stmt: "Statement") -> None:
        """设置 finally 块语句。

        同时把"置返回标志并跳到finally体"插到try体与各catch子句内的每一条
        return语句之前：return原先直接goto函数级清理标签（见ReturnStmt），
        finally体位于do-while之外，只在正常路径（try体末尾的goto）与异常路径
        （各语句末尾的异常检查）上执行，因而带finally的try中return会**跳过
        finally体**——与手册"finally体总是完整执行"不符（见.ai_changes/0.1/205）。
        """
        if not isinstance(finally_stmt, FinallyStmt):
            raise CompilerException("The statement should to be a finally statement.", self._src_info)
        self._finally_stmt = finally_stmt
        self._apply_finally_jump_mark()
        ret_flag_stmt: CStmt = CStmt(self._src_info, self._symbol_table, self._var_states)
        ret_flag_stmt.set_text("\n".join([
            f"{self._ret_in_flight_name} = 1;",
            f"goto {self._finally_mark_name};"]))
        # 与其他插入的清理语句一致：退出路径上不再跳转（否则finally体执行完又被
        # 异常检查带走），也不带调试标记（同一语句插入到多处会重复输出标记声明）
        ret_flag_stmt.remove_jump_mark()
        ret_flag_stmt.remove_mark()
        # 编译器生成的语句（见_GENERATED_STMT_TYPES）：不置位会被尾递归检测
        # 当作一条源码语句（见.ai_changes/0.1/209）
        ret_flag_stmt._is_generated = True
        self._try_stmt.insert_return_stmt(ret_flag_stmt)
        for except_stmt in self._except_stmt:
            except_stmt.insert_return_stmt(ret_flag_stmt)

    def insert_return_stmt(self, return_stmt: "Statement") -> None:
        """登记"本try内（含嵌套try）的return在离开时还要执行的语句"。

        本try带finally时：本try的return由set_finally_stmt插入的语句先跳进
        finally体（那里的do-while与goto不会经过本语句），再经下面登记的延续
        语句离开，故不再向下传播——嵌套的return已由本try自己的插入覆盖。
        不带finally时：本try没有finally体可执行，return照旧直接离开函数，
        故继续向下传播，使外层的finally体得以执行。

        无论有无finally，finally体内自身的return都不经过上面这条"先跳进
        finally体"的路径（它本来就在finally体内），必须另行把延续插到那条
        return之前，否则内层finally中的return会直接从函数退出，跳过外层
        finally（见.ai_changes/0.1/205）。
        """
        if self._finally_stmt is not None:
            self._return_continuation_list.append(return_stmt)
            self._finally_stmt.insert_return_stmt(return_stmt)
            return
        self._try_stmt.insert_return_stmt(return_stmt)
        for except_stmt in self._except_stmt:
            except_stmt.insert_return_stmt(return_stmt)

    def insert_tail_recursive_stmt(self, stmt: "Statement") -> None:
        """登记"本try内（含嵌套try）的尾递归回跳之前还要执行的语句"。

        与insert_return_stmt不同，这里不需要区分有无finally：回跳的"经过
        finally体"由_redirect_tail_jumps改写的回跳目标完成，附加语句总是紧贴在
        那条（改写后的）goto之前输出，故一律向下传播到try体、各catch子句与
        finally体自身（见.ai_changes/0.1/221）。
        """
        self._try_stmt.insert_tail_recursive_stmt(stmt)
        for except_stmt in self._except_stmt:
            except_stmt.insert_tail_recursive_stmt(stmt)
        if self._finally_stmt is not None:
            self._finally_stmt.insert_tail_recursive_stmt(stmt)

    def set_jump_mark(self, jump_mark: str) -> None:
        """设置跳转标记，并同步到finally子句。

        finally子句在异常传播路径上执行，其末尾的`if ($$exc) goto <标记>;`
        （见Statement.text）应当跳到本try语句该去的地方：本语句的标记由所属
        语句块设置（块内语句的标记指向块的清理路径，块内try的标记又指向其
        所属try的异常分发标签）。不传播时finally子句沿用默认标记（函数级
        清理），内层try中未被捕获的异常会直接从函数退出，跳过了外层try的
        catch子句（实测`try { try {...} catch B b {...} finally {...} }
        catch A a {...}`中A子句不被尝试，见.ai_changes/0.1/199二.8）。
        """
        super().set_jump_mark(jump_mark)
        self._apply_finally_jump_mark()

    def remove_jump_mark(self) -> None:
        """移除跳转标记（finally子句的标记一并移除）。"""
        super().remove_jump_mark()
        if self._finally_stmt is not None:
            self._finally_stmt.remove_jump_mark()

    def _apply_finally_jump_mark(self) -> None:
        """把本语句当前的跳转标记同步给finally子句（无标记时移除）。"""
        if self._finally_stmt is None:
            return
        if self._jump_mark is None:
            self._finally_stmt.remove_jump_mark()
        else:
            self._finally_stmt.set_jump_mark(self._jump_mark)

    def set_stmt(self, stmt: Statement) -> None:
        """设置 try 块内的语句。"""
        stmt.indent()
        self._try_stmt = stmt
        self._try_stmt.set_jump_mark(self._exc_mark_name)

    def substitute(self, const_vars: dict[VariableName, Expression]) -> "Statement":
        self._try_stmt = self._try_stmt.substitute(const_vars)
        self._except_stmt = [except_stmt.substitute(const_vars) for except_stmt in self._except_stmt]
        self._finally_stmt = self._finally_stmt.substitute(const_vars) if self._finally_stmt is not None else None
        return self

    @property
    def variables_states(self) -> dict[VariableName, VariableState]:
        result = self._try_stmt.variables_states
        for except_stmt in self._except_stmt:
            result.update(except_stmt.variables_states)
        return result

    @property
    def _inner_text(self) -> str:
        finally_text: list[str] = [
            *map(lambda x: "\t" + x, self._finally_stmt.text.split("\n"))
        ] if self._finally_stmt is not None else []
        if self._finally_stmt is None:
            texts: list[Optional[str]] = [
                "do {",
                self._try_stmt.text,
                f"goto {self._finally_mark_name};",
                "} while (0);",
                label_text(self._exc_mark_name),
            ]
            # 收集子语句文本须用字节码循环而非map/filter：经C层的回调在递归下降路径上占着C栈帧（见.ai_changes/0.1/213）
            for except_stmt in self._except_stmt:
                texts.append(except_stmt.text)
            texts.append(label_text(self._finally_mark_name))
            return "\n".join(list(filter(lambda x: x is not None, texts)))
        # 带finally的try：return经finally体之后据标志继续离开（见set_finally_stmt）
        continuation_text: list[str] = []
        # 收集子语句文本须用字节码循环而非map/filter：经C层的回调在递归下降路径上占着C栈帧（见.ai_changes/0.1/213）
        for stmt in self._return_continuation_list:
            continuation_text.append(stmt.text)
        if len(continuation_text) == 0:
            # 没有外层try的延续时直接退出函数。有延续时其末尾必定是goto
            # （见set_finally_stmt），再补一个会不可达
            continuation_text.append(f"goto {FUNCTION_CLEANUP_LABEL};")
        # 尾递归回跳（见check_tail_recursive）：标志与return标志一样声明在do-while
        # 之外（回跳从do-while内跳到finally标记，标志须在其作用域内），且随try语句
        # 每次执行重新置0（回跳跳到函数级清理标签、再由该处跳回函数体开头，故下一轮
        # 执行到本语句时标志已归零，不会把上一轮的在途回跳带给下一轮）
        tail_recursive_text: list[str] = []
        if self._tail_in_flight_used:
            tail_recursive_text.extend([
                f"if ({self._tail_in_flight_name}) {{",
                "\t" + (self._tail_continuation_text
                        if self._tail_continuation_text is not None
                        else self._tail_cleanup_jump_text),
                "}",
            ])
        texts: list[Optional[str]] = [
            f"int {self._tail_in_flight_name} = 0;" if self._tail_in_flight_used else None,
            f"int {self._ret_in_flight_name} = 0;",
            "do {",
            self._try_stmt.text,
            f"goto {self._finally_mark_name};",
            "} while (0);",
            label_text(self._exc_mark_name),
        ]
        # 收集子语句文本须用字节码循环而非map/filter：经C层的回调在递归下降路径上占着C栈帧（见.ai_changes/0.1/213）
        for except_stmt in self._except_stmt:
            texts.append(except_stmt.text)
        texts.append(label_text(self._finally_mark_name))
        texts.extend(finally_text)
        texts.append(f"if ({self._ret_in_flight_name}) {{")
        for line in continuation_text:
            texts.append("\t" + line)
        texts.append("}")
        texts.extend(tail_recursive_text)
        return "\n".join(list(filter(lambda x: x is not None, texts)))


class TypeDefStmt(Statement):
    """类型定义语句（typedef）。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable, dst_type_name: str) -> None:
        """
        初始化类型定义语句。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param var_states: 变量状态表。
        :param dst_type_name: 目标类型名称。
        """
        super().__init__(src_info, symbol_table, var_states)
        # noinspection PyTypeChecker
        self._src_type_decl: Optional[TypeName] = None
        self._dst_type_name: str = dst_type_name

    def as_async(self) -> "Statement":
        return self

    def as_inline(self, inline_mapping: dict[str, str]) -> "Statement":
        return self

    def check_tail_recursive(self, func_name: str) -> "Statement":
        return self

    @property
    def global_init_text(self) -> str:
        return super().global_init_text

    @property
    def head_text(self) -> Optional[str]:
        return None

    @property
    def input_variables(self) -> set[VariableName]:
        return set()

    def insert_finally_stmt(self, finally_stmt: "Statement") -> None:
        pass

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Statement":
        if self._src_type_decl is None:
            raise CompilerException("TypeDefStmt must have a type.", self._src_info)
        result = copy(self)
        result._src_type_decl = self._src_type_decl.instantiation(type_args)
        return result

    @property
    def is_finished(self) -> bool:
        return self._src_type_decl is not None

    @property
    def new_listeners(self) -> dict[VariableName, str]:
        return {}

    @property
    def new_variables(self) -> set[VariableName]:
        return set()

    def optimize(self) -> "Statement":
        return self

    @property
    def outer_text(self) -> Optional[str]:
        return None

    def set_type(self, t: TypeRef) -> None:
        """设置要定义的源类型。"""
        self._src_type_decl = t.return_type
        self._symbol_table.add(t.return_type, self._dst_type_name, None)

    @property
    def variables_states(self) -> dict[VariableName, VariableState]:
        return {}

    @property
    def _inner_text(self) -> str:
        if self._src_type_decl is None:
            raise CompilerException("TypeDefStmt must have a type.", self._src_info)
        # 别名的C名加$alias后缀：别名在编译期已解析为被别名的类型，
        # 该typedef只是占位文本，加后缀可避免与头文件中的#定义重名
        # （如用户以string为别名，见.ai_changes/0.1/163）
        # 占位文本按定义不会被生成的代码引用（用户真的写了别名，经编译期解析
        # 后也只有被别名的类型出现在C代码里），而函数体内的typedef只要没被
        # 引用，clang/gcc就报-Wunused-local-typedef：用户正常使用别名反而被
        # 报"定义了没用"（见.ai_changes/0.1/206二.9(c)）。加unused属性如实标注
        # 该typedef不参与引用，不改变别名的任何语义；非GNU系编译器走#else原样。
        typedef_text: str = f"typedef {self._src_type_decl.name} {self._dst_type_name}$alias;"
        return "\n".join([
            "#if defined(__GNUC__) || defined(__clang__)",
            f"typedef {self._src_type_decl.name} {self._dst_type_name}$alias "
            f"__attribute__((unused));",
            "#else",
            typedef_text,
            "#endif",
        ])


class _ProcessingMode(Enum):
    """语句块处理模式枚举，表示普通、条件分支或异常处理模式。"""
    NORMAL = 0
    CONDITIONAL = 1
    TRY_CATCH = 2


class CleanupBlock(CStmt):

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable,
                 to_released_vars: list[VariableName],
                 jump_label: Optional[str] = label_text(FUNCTION_CLEANUP_LABEL)) -> None:
        """
        :param to_released_vars: 要释放的变量。
        :param jump_label: 本块的跳转标签；None表示只输出释放语句、不输出标签
            （尾递归函数的循环回跳清理用，见.ai_changes/0.1/196第4条c）。
            标签后跟一个空语句：C99要求标签后必须跟一条语句，无待释放变量时
            标签后直接是函数结尾的`}`（标签位于复合语句末尾是C23的扩展，
            clang在-std=gnu99下报-Wc23-extensions）
        """
        super().__init__(src_info, symbol_table, var_states)
        self._to_released_vars: list[VariableName] = to_released_vars
        if jump_label is not None:
            self.add_text(jump_label)
        for v in self._to_released_vars:
            if v.is_return:
                # 返回值槽位在C层为指针形参（如string**），不是本函数的局部对象：
                # 按局部对象释放会把形参指针本身当作对象（获取其$refCount/$parent，
                # gcc按类型不符报warning，且可能free/递减到非法地址，见开发疑问
                # 记录144），其对象的所有权也随返回值交给调用方
                continue
            release: str = v.free_text
            if release == "":
                # unsafe变量（由用户手动管理内存）不生成释放代码
                continue
            self.add_text(f"if ({v.name}) {{ {release} }}")

    @property
    def text(self) -> str:
        return self._inner_text


def _declared_name(declaration_line: str) -> str:
    """从一条C声明文本中取出被声明的变量名（无法识别时返回空串）。

    供"嵌套块内声明的临时变量的提升"判定用（见TempHoistContext）：声明形如
    `viola$lang$string *$$_38 = NULL;`，取等号（无等号时取结尾分号）之前、
    去掉指针/引用符号后的最后一个词。
    """
    text: str = declaration_line.strip()
    head: str = text.split("=", 1)[0].strip().rstrip(";").strip()
    if head == "" or "(" in head:
        return ""
    return head.split()[-1].lstrip("*&").strip()


def _is_hoistable_declaration(declaration_line: str, hoistable_names: set[str]) -> bool:
    """判断一条C声明是否为可提升到函数体作用域的声明。

    可提升的只有函数级/循环回跳处仍须引用的变量：
      - 编译器生成的调用结果临时变量（名字形如`$$_38`，由SymbolTable.get_counter
        生成），其释放文本由所属语句自身输出，函数级统一释放引用不到它们；
      - 本块释放过的对象变量（见_release_variables）；
      - 本块监听器等待时"复制返回值"的目标变量（见_restore_target_vars）：
        复制由循环回跳清理输出，目标变量必须在函数体作用域可见
        （见.ai_changes/0.1/199一.6）。

    源码中声明的块内变量其C名已被改为唯一名（见DeclStmt.add_var），提升不会
    与兄弟块的同名声明冲突；其余变量没有释放语句、也不被循环回跳清理引用，
    无需提升（提升只会扩大生成的C代码的变化面）。

    提升是为尾递归函数的循环回跳清理服务的（见TempHoistContext）。
    """
    name: str = _declared_name(declaration_line)
    if name == "":
        return False
    # 编译器临时量按symbol.COMPILER_TEMP_PREFIX判定（见.ai_changes/0.1/225二.10）：
    # 前缀与get_counter的取名必须一致，改一处要同时改另一处
    return symbol_module.is_compiler_temp_name(name) or name in hoistable_names


def _split_hoistable_declarations(lines: list[str], hoistable_names: set[str]) -> tuple[list[str], list[str]]:
    """把声明文本分为可提升与须留在本块的两部分（见_is_hoistable_declaration）。"""
    hoisted: list[str] = []
    local: list[str] = []
    for line in lines:
        (hoisted if _is_hoistable_declaration(line, hoistable_names) else local).append(line)
    return hoisted, local


def _ensure_initialized_declarations(lines: list[str], variables: dict[str, VariableName]) -> list[str]:
    """把块内收集到的声明文本补成带初值的规范写法（见.ai_changes/0.1/204五）。

    表达式的head_text由各表达式自行拼写声明文本，其中一部分按"调用形参"的写法
    拼（`type_name_pair_calling + ";"`，如SliceRef与CatchStmt的异常变量），该写法
    既没有对象类型的`= NULL`初值也没有结尾分号。这些变量随后的释放由块按
    `if (var)` 守卫生成（见_release_variable）：声明不带初值时，异常路径上尚未
    赋值的变量会带着栈上的垃圾值进入释放，守卫把垃圾值当作有效对象并按引用计数
    解引用，进程崩溃（实测0xC0000005；若后续语句的函数值/元组临时变量也解引用
    到同一片垃圾内存，进程表现为静默挂起）。

    改写只针对"能查到变量、且该行恰好是它的调用形参写法"的声明行：查不到变量
    或写法与预期不符的行一律保持原样（不做文本猜测，避免误改普通语句）。非对象
    类型无需初值，其declaration_text与原文本一致，改写是空操作。

    类型尚未实例化的变量（泛型实参，见type_is_fully_concrete）跳过：其类型文本
    （c_calling_name）求值会抛"泛型实参未实例化"（见.ai_changes/0.1/195），而这种
    变量的声明由实例化后的渲染承担，本处不做判断。
    """
    result: list[str] = []
    for line in lines:
        name: str = _declared_name(line)
        var: Optional[VariableName] = variables.get(name)
        if var is None or not type_is_fully_concrete(var.type):
            result.append(line)
            continue
        if line.strip() != var.type_name_pair_calling + ";":
            result.append(line)
            continue
        leading: str = line[:len(line) - len(line.lstrip())]
        result.append(leading + var.declaration_text)
    return result


def _is_constant_initializer_declaration(declaration_line: str) -> bool:
    """判断一条C声明行的初值能否在函数头求值（无初值视为可以）。

    供"声明提升到函数头"判定用（见BlockStmt._inner_text）：提升会使命名的初值
    提前求值，初值引用别的变量时语义随之改变——典型是异常保护用的
    `$$exc_before$$$_5 = $$exc;`，其值必须就地捕获（提前到函数头保存的是入口处
    的旧值），故这类声明不提升（见.ai_changes/0.1/209）。
    """
    text: str = declaration_line.strip().rstrip(";").strip()
    if "=" not in text:
        return True
    init: str = text.split("=", 1)[1].strip()
    if init == "NULL":
        return True
    if init[:1] in "+-":
        init = init[1:].strip()
    # 数值字面量（含小数与十六进制）：首字符为数字
    return init[:1].isdigit()


def _with_defined_initializer(declaration_line: str,
                              variables: dict[str, VariableName]) -> str:
    """把提升到函数头的声明补成带初值的规范写法（见.ai_changes/0.1/209）。

    普通函数同样会提升块内声明的临时变量（见_setup_temp_hoist）：其声明不再
    位于"给变量赋值"的语句之前，而是位于函数头，异常跳转因而可能在变量被赋值
    前就到达函数退出处的统一释放。声明不带初值时，释放按`if (var)`守卫判断
    变量是否持有对象（见_release_variable），读到的是栈上垃圾值——垃圾值非零
    时按有效对象解引用并崩溃，C层则是读未初始化栈值的未定义行为
    （clang的-Wsometimes-uninitialized据此告警，见.ai_changes/0.1/206二.9(c)）。

    规范写法即VariableName.declaration_text（对象指针给NULL、标量与指针给0，
    与_ensure_initialized_declarations一致）。此处不要求拼写完全一致：head_text
    的拼写各行其是（如标量类型名后带一个空格，`type_name_pair_calling`只有
    一个空格，_ensure_initialized_declarations的等值判定因此漏掉了标量），
    按变量名查到变量即按规范写法改写；查不到变量的行保持原样（不做文本猜测）。
    """
    if "=" in declaration_line:
        return declaration_line
    var: Optional[VariableName] = variables.get(_declared_name(declaration_line))
    if var is None or not type_is_fully_concrete(var.type):
        return declaration_line
    leading: str = declaration_line[:len(declaration_line) - len(declaration_line.lstrip())]
    return leading + var.declaration_text


def suppress_body_jump_marks(root: Statement) -> None:
    """移除某函数体内各语句尾的异常跳转（析构体专用，见.ai_changes/0.1/216二.12）。

    析构体的序言把正在传播的异常读进`$$exc`（见SqDef的序言生成），而语句尾的
    `if ($$exc) goto <清理标签>;`（见Statement.text与BlockStmt.finish设置标记的
    处所）会使整个析构体在**展开路径上只执行第一条语句**：剩下的用户语句与
    编译器生成的尾部（成员释放、对象回收）都被跳过（实测e14_dtor_body：正常
    路径打印三条，展开路径只打印第一条，wrapper/unsafe对象因而在展开路径上
    泄漏，见.ai_changes/0.1/216五.5）。析构体的语义按"体总是完整执行"（与CPython的
    `__del__`在展开中照常执行一致）：在飞异常不再截断体，体跑完后由**调用点**
    的守卫继续传播——调用点自身仍照常受守卫检查（见symbol.sync_exc_text），
    故异常不会因此丢失，只是析构体先跑完。

    try语句的try体除外：那个体（TryStmt.set_stmt设置的对象）自身带着"交给catch
    分派"的标记（见TryStmt._exc_mark_name），置空会使try体内发生的异常不再被
    catch捕获。体**内**各语句的标记照常移除：它们的标记指向try体块的清理路径，
    移除后异常由该块自身的守卫（体跑完、越过块的清理路径之后）交到catch，
    try/catch与finally的语义不变，只是体也跑完了。

    析构体自身的清理标签与临时量释放不受影响：前者由块的清理路径（不依赖语句
    标记）输出，后者是语句文本的一部分（见Statement._temp_release_text）。
    """
    keep: set[int] = set()
    for stmt in _walk_statements(root):
        if isinstance(stmt, TryStmt) and stmt._try_stmt is not None:
            keep.add(id(stmt._try_stmt))
    for stmt in _walk_statements(root):
        if id(stmt) not in keep:
            stmt.remove_jump_mark()


def _walk_statements(root: Statement) -> Iterator[Statement]:
    """遍历语句及其嵌套语句（含各类复合语句持有的子语句）。

    与definition._walk_statements同一做法（那份供泛型实例化刷新语句状态用），
    此处供suppress_body_jump_marks使用：语句树的嵌套方式随语句种类而异（块、
    条件分支、try的各段等），按语句对象持有的字段递归，不依赖具体语句类型。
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


# 编译器为块结构生成的语句类型（非源码语句）：尾递归检测从块末尾向前找
# "最后一条源语句"时须跳过它们。这些语句由BlockStmt.finish追加在块末：
# CleanupTempReleaseStmt是清理路径上复用调用结果临时变量释放的语句，
# DeferredReleaseStmt是泛型体延迟释放。
# 原先只跳过CStmt，块末的CleanupTempReleaseStmt（见.ai_changes/0.1/196第4条b）
# 使检测在此中断，尾递归优化因而从不生效（见.ai_changes/0.1/197一.3）。
# CStmt不再按类型一律跳过：源码里的`cpart { ... }`块同样是CStmt
# （见compiler_vm.py的C指令），一律跳过会把用户语句当成结构性代码，其前的
# 自递归调用被误判为尾调用、用户语句成为死代码（见.ai_changes/0.1/209）。
# 编译器生成的CStmt因此逐个置_is_generated（见_release_variable、BlockStmt.
# finish等构造点），按类型跳过只保留与源码无关的上述两类。
_GENERATED_STMT_TYPES: tuple[type, ...] = (DeferredReleaseStmt, CleanupTempReleaseStmt)


def _is_generated_stmt(stmt: Statement) -> bool:
    """判断一条语句是否为编译器为块结构生成的语句（非源码语句）。

    除_GENERATED_STMT_TYPES列出的类型外，还有按普通语句类型构造的生成语句：
    变量释放语句（见_release_variable）由CStmt/OpStmt拼成，它们位于其所属源
    语句之后，若不跳过，尾递归检测会停在块末的释放语句上而看不到真正的最后
    一条源语句（实测`result = f(x);`后接释放语句时尾递归从不生效）。
    判别以_is_generated为准（见_GENERATED_STMT_TYPES的说明）：按普通语句类型
    构造的生成语句由构造点自行置位，源码语句（`cpart { ... }`）不置位。
    """
    return isinstance(stmt, _GENERATED_STMT_TYPES) or stmt._is_generated


def _fn_tail_call_owners(stmt: Optional[Statement], func_name: str) -> Optional[list[Statement]]:
    """列出语句stmt里"按渲染顺序位于最后"的自递归调用所在的语句（只读）。

    fn体的尾递归判据（见.ai_changes/0.1/209）：fn体的语句按依赖排序后渲染
    （FnBlockStmt._sort_stmt），不能照搬sq的"顺序体里尾调用是最后一条"。
    正确判据是**按实际渲染顺序，该尾调用之后不再有任何本函数必须执行的语句**：
    本函数沿"最后一条实质语句"逐层向内查找（跳过编译器生成的语句与return，
    与BlockStmt.check_tail_recursive的查找方式一致），走到自调用语句时说明其
    后（含各层所在块的块末、以及该语句所在分支之外的兄弟语句）不会再执行任何
    语句，可以转换成循环回跳；先走到别的语句则说明其后仍有语句要执行——那些
    语句要么依赖该调用的结果、要么给出别的返回值——故不优化（保持现状）。
    if/elif/else的各分支体末尾都处于"最后执行"的位置上，故一并列出：这些分支
    都会被check_tail_recursive转换，须逐个检查（见_fn_tail_call_target_is_return）。

    :param stmt: 待检查的语句（可以为None，表示空分支体）。
    :param func_name: 本函数的C名。
    :return: 尾调用所在语句的列表（空列表表示"这里没有尾调用"）；None表示无法
        判定（遇到本函数未列出的语句类型，如try/finally），调用方放弃优化。
    """
    if stmt is None:
        return []
    if _is_generated_stmt(stmt) or isinstance(stmt, (ReturnStmt, ThrowStmt, FinallyStmt)):
        # 这些语句不参与尾递归转换（见各语句的check_tail_recursive实现）：
        # 走到它们说明"最后的位置"由它们占着，没有可转换的尾调用
        return []
    if isinstance(stmt, CondStmt):
        # 各分支末尾都处在"最后执行"的位置上，故一并检查（有一条分支无法判定
        # 就整体放弃，见下）
        owners: Optional[list[Statement]] = _fn_tail_call_owners(stmt._stmt, func_name)
        if owners is None:
            return None
        for branch in getattr(stmt, "_branches", []):
            branch_owners: Optional[list[Statement]] = _fn_tail_call_owners(branch._stmt, func_name)
            if branch_owners is None:
                return None
            owners += branch_owners
        return owners
    if isinstance(stmt, BlockStmt):
        for inner in reversed(stmt.body_statements):
            if _is_generated_stmt(inner) or isinstance(inner, ReturnStmt):
                continue
            return _fn_tail_call_owners(inner, func_name)
        return []
    if isinstance(stmt, (AssignStmt, DeclStmt, OpStmt)):
        value: Optional[Expression] = stmt.value_expression
        if value is None or not isinstance(value, CallOp):
            return []
        # 自调用的判定复用CallOp.check_tail_recursive：它是纯函数（只返回新对象，
        # 不修改任何对象），故可以在此先行判定
        return [stmt] if isinstance(value.check_tail_recursive(func_name), TailRecursiveCall) else []
    return None


def _tco_targets_transfer_return_values(value: Expression, targets: list[VariableName]) -> bool:
    """判断转换后的自调用是否把返回值原样转给本函数的返回槽位（见.ai_changes/0.1/240）。

    多返回值尾递归的循环回跳不搬运返回值：本函数的返回槽位在C层是指针形参，
    自调用按身份把同一批指针逐个传给被调方（见_ret_slot_text），回跳后函数自身
    的槽位指针就是被调方写返回值的槽位指针，末轮迭代写槽位与递归版本逐层写同一
    批槽位等价。该等价只在"赋值目标恰为本函数的返回槽位、且顺序与声明一致"时
    成立——目标若是局部变量、成员、丢弃变量，或顺序不符（`b, a = two(...)`在
    递归版本里会按深度奇偶交替交换槽位，循环无法复现），回跳就丢掉了本次调用的
    返回值，故不采用转换结果、保持普通递归。

    单返回值（含0个）沿用既有判据、不在此收紧（恒返回True，转换与否由调用方
    原来的形状判据决定）。
    """
    func = getattr(value, "_func", None)
    returns = getattr(getattr(func, "type", None), "returns", None)
    if returns is None:
        # 取不到被调方签名（理论上转换不会发生）：保守不采用
        return False
    if len(returns) <= 1:
        return True
    if len(targets) != len(returns):
        return False
    names = getattr(func, "ret_names", None)
    if names is None:
        return False
    return all(var.is_return for var in targets) and \
        [var.name for var in targets] == list(names)


def _fn_tail_call_target_is_return(stmt: Statement) -> bool:
    """判断尾调用所在语句的返回值目标是否为本函数的返回槽位（见.ai_changes/0.1/209）。

    fn的返回值在C层是指针形参，被调方把结果写入调用点给出的槽位；改成循环回跳
    后，由循环自身把结果写入同一槽位，两者语义一致。目标若是局部变量、全局
    变量或丢弃变量，回跳后那个槽位再无人写入（递归调用则会写入），与递归调用的
    语义不同，故不优化。

    多返回值（见.ai_changes/0.1/240）：判据与单返回同构，但须逐个槽位对齐——目标
    恰为本函数的返回槽位、且顺序与声明一致（见_tco_targets_transfer_return_values）。
    """
    if not isinstance(stmt, AssignStmt):
        # OpStmt没有返回值目标；DeclStmt的目标是局部变量（其值无人读取时才可能
        # 排在末尾，此时优化没有意义），一律不优化
        return False
    value: Optional[Expression] = stmt._var_value
    returns = getattr(getattr(getattr(value, "_func", None), "type", None), "returns", None)
    if returns is None:
        return False
    if len(returns) <= 1:
        return len(stmt._var) == 1 and stmt._var[0].is_return
    return _tco_targets_transfer_return_values(value, stmt._var)


def _tail_jump_redirect_available() -> bool:
    """判断表达式侧是否支持改写循环回跳的目标（见.ai_changes/0.1/209）。

    try体内的回跳要改为"先经过finally体"（见TryStmt.check_tail_recursive），
    改写落在转换出的TailRecursiveCall上（TailRecursiveCall.set_tail_jump_text，
    与前端/表达式解析器一并由会话cA落地）。补丁未落地时本函数返回False，try体
    内的调用一律照旧不转换——回跳会跳过finally体，宁可不优化。
    """
    return hasattr(TailRecursiveCall, "set_tail_jump_text")


def _collect_tail_recursive_nodes(stmt: Optional[Statement],
                                  calls: list[TailRecursiveCall],
                                  tries: list["TryStmt"]) -> None:
    """收集语句子树里已转换的尾递归调用与尚未串接的内层try（只读，见.ai_changes/0.1/209）。

    只沿"语句→子语句"的结构逐层查找（转换只发生在块末的实质语句链上，容器类型
    是有限的几种）：calls收集改写回跳目标的对象（转换时新建的TailRecursiveCall
    挂在语句副本的取值表达式上，渲染用的就是这些对象），tries收集内层带finally
    的try（其回跳续体还要串到外层的finally体上，见TryStmt._chain_tail_continuation）。

    :param stmt: 待查找的语句（None或本函数未列出的类型都视为没有）。
    :param calls: 输出参数，收集到的尾递归调用。
    :param tries: 输出参数，收集到的内层try。
    """
    if stmt is None:
        return
    if isinstance(stmt, (AssignStmt, DeclStmt, OpStmt)):
        value: Optional[Expression] = stmt.value_expression
        if isinstance(value, TailRecursiveCall):
            calls.append(value)
        return
    if isinstance(stmt, TryStmt):
        _collect_tail_recursive_nodes(stmt._try_stmt, calls, tries)
        for except_stmt in stmt._except_stmt:
            _collect_tail_recursive_nodes(except_stmt, calls, tries)
        if stmt._tail_in_flight_used and stmt._tail_continuation_text is None:
            tries.append(stmt)
        return
    if isinstance(stmt, CatchStmt):
        _collect_tail_recursive_nodes(stmt._stmt, calls, tries)
        return
    if isinstance(stmt, CondStmt):
        _collect_tail_recursive_nodes(stmt._stmt, calls, tries)
        for branch in getattr(stmt, "_branches", []):
            _collect_tail_recursive_nodes(branch, calls, tries)
        return
    if isinstance(stmt, BlockStmt):
        for inner in stmt._stmt:
            _collect_tail_recursive_nodes(inner, calls, tries)
        return


class BlockStmt(Statement):
    """语句块，包含多条子语句。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable,
                 introduces_c_scope: bool = False, declarations_nested: bool = False) -> None:
        """
        初始化语句块。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param var_states: 变量状态表。
        :param introduces_c_scope: 本块是否在C层输出`do { ... } while(0);`（即
            引入C作用域）。块内声明的变量在块外不可见，函数级统一释放不得展开
            此类块（见.ai_changes/0.1/196）。
        :param declarations_nested: 本块的花括号是否由所属语句（if/try/catch/
            finally）输出。与introduces_c_scope一样，块内声明的变量在块外不可见
            （见.ai_changes/0.1/197二.3）。
        """
        super().__init__(src_info, symbol_table, var_states, single_stmt=False)
        self._stmt: list[Statement] = []
        self._introduces_c_scope: bool = introduces_c_scope
        # 块内声明的变量在块外不可见：两种情形都使变量的赋值状态不向外层传播
        # （否则兄弟块中的同名声明会被外层判为"已经声明/已经赋值"，而C层的
        # 嵌套作用域本来就允许各自使用同一名字）
        self._declarations_nested: bool = declarations_nested or introduces_c_scope
        self._release_stmt_list: list[Statement] = []
        # 本块生成过释放代码的变量（见_release_variable）：块内的临时变量声明
        # 被提升到函数体作用域时（见TempHoistContext），据此把它们并入函数级
        # 统一释放——释放文本此时已按变量生成，无法从声明文本反推
        self._released_vars: list[VariableName] = []
        # 本块创建的监听器在等待时"复制返回值"（见_listener_restores）所写入的
        # 目标变量：其声明须提升到函数体作用域，循环回跳清理才能输出这些复制
        # （见TempHoistContext与.ai_changes/0.1/199一.6）
        self._restore_target_vars: list[VariableName] = []
        self._is_async: bool = False
        self._is_finished: bool = False
        self._outer_variables: dict[VariableName, VariableState] = var_states.state.copy()
        self._inner_variables: dict[VariableName, VariableState] = {}
        self._listeners: dict[VariableName, str] = {}
        # 无等待触发变量的监听器（语句形式的异步调用），按登记顺序在本块
        # 结束时等待（见Statement.deferred_listeners与.ai_changes/0.1/122）
        self._deferred_listeners: list[str] = []
        # 监听器名 -> 异步返回值复制回目标变量的代码（waitListener之后执行）
        self._listener_restores: dict[str, list[str]] = {}
        # 监听器名 -> 等待之后的元组释放代码（与返回值复制分开，见
        # Statement.release_listeners与.ai_changes/0.1/251二.3）：复制只在调用
        # 已执行时进行（253二.2），而元组只要分配了就必须照常释放
        self._listener_releases: dict[str, list[str]] = {}
        # 监听器名 -> "调用已执行时"执行的附加代码（目标旧值归还，见
        # Statement.success_listeners）：推迟到等待点，由释放文本内部的
        # "槽位是否已不再指向旧值"决定实际是否归还（写入被跳过时目标仍
        # 持有旧值，不能归还，否则UAF）
        self._listener_success_restores: dict[str, list[str]] = {}
        # 本块创建的全部监听器名（按创建顺序）：块的清理路径（$$N）与退出路径
        # （return/throw）上需要逐一等待尚未等待过的监听器，故不能只记剩余的
        # _listeners（它随首次使用而被移除，见.ai_changes/0.1/136）
        self._block_listeners: list[str] = []
        # 本块创建的全部等待语句（见ListenerWaitStmt）：泛型实例化时按实例化
        # 后的监听器表重建它们的文本（见.ai_changes/0.1/257二.2）
        self._wait_stmts: list[ListenerWaitStmt] = []
        # try语句加入本块时登记、待其catch/finally子句全部挂上后再落位的等待
        # （见_place_pending_listener_waits与_finalize_deferred_listener_waits）
        self._deferred_listener_waits: list[tuple[VariableName, Statement]] = []
        self._input_variables: set[VariableName] = set()
        self._new_variables: list[VariableName] = []
        # 本块内对"外层已声明、尚未赋值"的非全局变量的首次写入（变量，赋值位置）。
        # 闭包体内的这类写入是对另一个函数局部变量的直接写入：捕获量只读，
        # set_as_closure据此报编译错误（.ai_changes/0.1/250的【可能存在的新问题】）。
        # 普通嵌套块里的同类写入是合法的（外层变量由本块首次赋值），只记录不报。
        self._outer_declared_writes: list[tuple[VariableName, SourceInfo]] = []
        # 本块**直接子语句**声明的变量（DeclStmt的变量表）：闭包写入检查用它
        # 排除"本闭包自己的局部量"。不能用_inner_variables——外层变量在嵌套块里
        # 的首次赋值也会被登记到那里（见set_as_closure）。
        self._own_declared_variables: set[VariableName] = set()
        self._used_outer_variables: list[VariableName] = []
        self._is_closure: bool = False
        self._closure_struct_setting_code: str = ""
        self._closure_struct_def: str = ""
        # 闭包的C名与其捕获结构体的转换语句（见set_as_closure）：捕获变量的
        # 类型可能是外层泛型函数的泛型参数，实例化后需按具体类型重新生成文本
        self._closure_name: str = ""
        self._closure_init_stmt: Optional[CStmt] = None
        self._processing_mode: _ProcessingMode = _ProcessingMode.NORMAL
        self._drops_out: bool = False
        self._cleanup_mark_name: str = self._symbol_table.get_counter()
        self._after_cleanup_mark_name: str = self._cleanup_mark_name + "_after"
        # 函数体块持有的局部变量名登记表（见FunctionScopeNames）：仅函数体块
        # （由函数定义创建）持有，其余块为None
        self._function_scope_names: Optional[FunctionScopeNames] = None

    @property
    def function_scope_names(self) -> Optional[FunctionScopeNames]:
        """获取本块持有的局部变量名登记表（非函数体块返回None）。"""
        return self._function_scope_names

    def set_function_scope_names(self, names: FunctionScopeNames) -> None:
        """把本块标记为函数体并持有该函数的局部变量名登记表。"""
        self._function_scope_names = names

    @property
    def drop_out(self) -> bool:
        """获取语句块是否在所有路径上都会导致函数退出。"""
        return self._drops_out

    def add_stmt(self, stmt: Statement) -> None:
        """向语句块中添加一条子语句。"""
        if not stmt.is_finished:
            if not isinstance(stmt, TryStmt):
                raise CompilerException("Statement is not finished.", stmt.src_info)
        # 上一条try/if语句若已组装完成（其后到来的不再是它的子句/分支），
        # 先把挂在它上面的异步等待落位（见_finalize_deferred_listener_waits）。
        # catch/finally子句与elif/else分支本身不触发落位：try/if可能还有后续
        # 子句或分支未到（elif/else在_validate_conditional_mode里登记与落位）
        is_conditional_branch: bool = isinstance(stmt, CondStmt) and stmt.cond_kw != _CondKw.IF
        if not isinstance(stmt, (CatchStmt, FinallyStmt)) and not is_conditional_branch:
            self._finalize_deferred_listener_waits()
        if isinstance(stmt, CondStmt) and stmt.cond_kw == _CondKw.IF:
            self._processing_mode = _ProcessingMode.CONDITIONAL
        elif isinstance(stmt, TryStmt):
            self._processing_mode = _ProcessingMode.TRY_CATCH
        elif isinstance(stmt, CondStmt) and stmt.cond_kw != _CondKw.IF:
            self._validate_conditional_mode(stmt)
            # elif/else分支互斥，不能像首个if分支那样推进本块的线性变量状态，
            # 但分支体的读写要并入本块的排序视角（见_merge_exclusive_branch_variables
            # 与.ai_changes/0.1/264五·D21）
            self._merge_exclusive_branch_variables(stmt)
            return
        elif isinstance(stmt, CatchStmt) or isinstance(stmt, FinallyStmt):
            self._validate_try_catch_mode(stmt)
            # 子句（catch/finally）读取的变量此前没计入本块：TryStmt加入本块时
            # 子句尚未挂上，`self._input_variables |= stmt.input_variables`只含
            # try体。不补的话，只在子句里读取的变量在本块（作为外层语句的输入
            # 来源）整体缺失——异步等待的首次使用定位看不到它、fn函数体的依赖
            # 排序会把它当作不使用的语句（见.ai_changes/0.1/237）。补法与普通语句
            # 完全一致（加入后按块内变量与外层已赋值变量相减）。
            self._input_variables |= stmt.input_variables
            self._input_variables -= self._inner_variables.keys()
            self._input_variables -= set(
                k for k, v in self._outer_variables.items() if v == VariableState.ASSIGNED)
            # 子句体里的使用此前也看不到（TryStmt加入时子句尚未挂上）：此刻补登记，
            # 待try组装完成后统一落位（见_finalize_deferred_listener_waits）。
            # 登记后var仍留在待等待表中，try体里的使用由同一次落位一并放置。
            if len(self._listeners) > 0 and isinstance(self._stmt[-1], TryStmt):
                for var in list(self._listeners.keys()):
                    if var in stmt.input_variables:
                        self._register_deferred_listener_wait(var, self._stmt[-1])
            if isinstance(stmt, FinallyStmt):
                # finally是try的最后一个子句：try至此组装完成，落位其等待
                self._finalize_deferred_listener_waits()
            return
        if isinstance(stmt, CondStmt) and stmt._stmt is not None and stmt._stmt.drop_out:
            # 提前退出（return/throw）的分支：其赋值只发生在提前退出路径上，
            # 不参与外层的线性赋值状态（return模式）
            var_states: dict[VariableName, VariableState] = {}
        else:
            var_states: dict[VariableName, VariableState] = stmt.variables_states
        for k, v in var_states.items():
            if k.name == "_":
                # 丢弃变量可以在同一作用域内被多次声明和赋值
                continue
            if k in self._inner_variables:
                current_state = self._inner_variables[k]
                if current_state == VariableState.DECLARED and v == VariableState.DECLARED:
                    raise CompilerException(f"Variable {k.raw_name} is already declared.", stmt.src_info)
                if current_state == VariableState.DECLARED and v > VariableState.DECLARED:
                    self._inner_variables[k] = v
                if current_state > VariableState.DECLARED:
                    raise CompilerException(f"Variable {k.raw_name} is already assigned.", stmt.src_info)
            elif k in self._outer_variables:
                current_state = self._outer_variables[k]
                if v == VariableState.DECLARED:
                    raise CompilerException(f"Variable {k.raw_name} is already declared.", stmt.src_info)
                if current_state == VariableState.DECLARED and v > VariableState.DECLARED:
                    self._inner_variables[k] = v
                    if not k.is_global:
                        # 模块级（全局）变量在本块内首次赋值：不在块退出时释放。
                        # 其存储与生命周期属于模块（在文件作用域定义、由__global__
                        # 初始化），在函数退出时释放会使后续使用读到已释放的对象
                        # （见.ai_changes/0.1/167）
                        self._new_variables.append(k)
                        # 闭包体写外层函数的局部量（见set_as_closure）：
                        # 闭包即使还没被识别（set_as_closure在体构建完成后才调用），
                        # 也先把"外层声明、本块首次赋值"的点记下来
                        self._outer_declared_writes.append((k, stmt.src_info))
                if current_state > VariableState.DECLARED:
                    if _inside_anonymous_closure(self._parent_item) and not k.is_global:
                        # 闭包体写"已初始化的外层局部量"：正确拒绝，但文案应是
                        # 闭包专用的"捕获量只读"（见.ai_changes/0.1/252二.7），而不是
                        # 对照外层作用域的"重复赋值"。与set_as_closure对"只声明
                        # 未赋值"的捕获量同一口径、同一句式。
                        raise CompilerException(_closure_readonly_message(k), stmt.src_info)
                    raise CompilerException(f"Variable {k.raw_name} is already assigned.", stmt.src_info)
            else:
                self._inner_variables[k] = v
        # 待等待的监听器按登记顺序（即异步调用的书写顺序）遍历：input_variables
        # 是集合，直接遍历会因对象哈希（地址）差异使生成代码中的等待语句顺序
        # 随进程变化（见.ai_changes/0.1/117）
        self._place_pending_listener_waits(stmt)
        self._listeners.update(stmt.new_listeners)
        self._deferred_listeners += stmt.deferred_listeners
        # 记录本块创建的全部监听器（语句形式的异步调用没有返回值目标，只登记在
        # _deferred_listeners中）：清理路径与退出路径需要按此顺序等待尚未等待过的
        # 监听器（见.ai_changes/0.1/133、136）
        for listener in dict.fromkeys(list(stmt.new_listeners.values()) + stmt.deferred_listeners):
            if listener not in self._block_listeners:
                self._block_listeners.append(listener)
        self._listener_restores.update(stmt.restore_listeners)
        self._listener_releases.update(stmt.release_listeners)
        self._listener_success_restores.update(stmt.success_listeners)
        # 等待时的"返回值复制"会写入这些目标变量（见_listener_restores）：登记
        # 它们，使本块渲染时把它们（若在本块内声明）提升到函数体作用域，循环
        # 回跳清理才能输出这些复制。嵌套块把其内部语句的目标变量一并中继上来：
        # 目标变量的声明可能在本块而不是创建监听器的那一块（见.ai_changes/0.1/
        # 199一.6）
        for var in stmt.restore_target_variables:
            if var not in self._restore_target_vars:
                self._restore_target_vars.append(var)
        # 嵌套块里对"外层声明、尚未赋值"的局部量的写入要中继上来：闭包体自己
        # 只记录直接子语句的写入，`{ x = 5; }`写在嵌套块里时，记录落在那个块上，
        # set_as_closure看不到（见.ai_changes/0.1/250的闭包写入检查）。
        # 子语句自己声明的变量（嵌套块/包裹块）：写它们是该块内的合法赋值，
        # 不再向外层传播（否则闭包写入检查会把闭包自己的局部量当外层变量）。
        child_own: set[VariableName] = getattr(stmt, "_own_declared_variables", set())
        for entry in getattr(stmt, "_outer_declared_writes", ()):
            if entry[0] in child_own:
                continue
            if entry not in self._outer_declared_writes:
                self._outer_declared_writes.append(entry)
        if isinstance(stmt, DeclStmt):
            # 直接子语句的声明（嵌套块里的声明由那个块自己记账，不并入）
            self._own_declared_variables |= stmt.declared_variables
        self._stmt.append(stmt)
        self._input_variables |= stmt.input_variables
        # 仅减去块内已产生（inner）与外部已赋值（ASSIGNED）的变量；
        # 外部已声明但尚未赋值的变量保留在输入集合中，使fn函数体的
        # 依赖排序（_sort_stmt）能找到其在本块兄弟语句中的生产者，
        # 否则声明语句会被当作无用语句丢弃
        self._input_variables -= self._inner_variables.keys()
        self._input_variables -= set(
            k for k, v in self._outer_variables.items() if v == VariableState.ASSIGNED)

    def _merge_exclusive_branch_variables(self, stmt: Statement) -> None:
        """把elif/else分支的读写并入本块的排序视角（见.ai_changes/0.1/264五·D21）。

        elif/else与if分支互斥，不能像首个if分支那样推进本块的线性变量状态
        （add_stmt对首个if分支走的是普通路径）；但本块作为fn体依赖排序的
        一条语句时，根判据（FnBlockStmt._sort_new_variables读new_variables）
        与依赖排序（used_variables读input_variables）必须看到分支体的读写。
        原先分支体在_validate_conditional_mode之后直接return：嵌套形状
        `if(c){r=false;} else { if(c){...} else {r=true;} }`的外层else体作为
        一个包装块没有new_variables，不是依赖排序的根，整条被丢弃——fn静默
        返回错值（实测miniFn(false)得false、应为true）。只登记"外层已声明、
        尚未赋值"的变量（与if分支写入_new_variables的判据一致）；分支体内
        声明的局部变量属于分支自己的块，不并入。
        """
        self._input_variables |= stmt.input_variables
        self._input_variables -= self._inner_variables.keys()
        self._input_variables -= set(
            k for k, v in self._outer_variables.items() if v == VariableState.ASSIGNED)
        for k, v in stmt.variables_states.items():
            if k.name == "_" or k.is_global:
                continue
            if k in self._outer_variables \
                    and self._outer_variables[k] == VariableState.DECLARED \
                    and v > VariableState.DECLARED \
                    and k not in self._new_variables:
                self._new_variables.append(k)

    def _normal_wait_text(self, listener_name: str, restores: list[str], releases: list[str],
                          success_texts: list[str]) -> str:
        """生成"等待某个监听器"的C文本（含返回值复制）。

        正常路径（首次使用处）、清理路径与退出路径三处的等待共用同一形状，
        只在跳转标记、是否取回异常与所取的表上不同（见add_stmt与finish）。
        参数显式给出返回值复制/释放/旧值归还文本：finish在生成清理文本时已把
        这些表从self上弹出（见BlockStmt.finish），实例化重建时则直接取当前表。
        """
        # "本次调用已执行"（已入队/已就地执行）记进按监听器命名的标志：返回值
        # 复制只在该标志为真时执行。与任务成败无关（.ai_changes/0.1/253二.2：
        # 任务失败也照常取回，含部分返回值，值是否可信由异常传播保证）；
        # 只有调用**没执行**（实参求值失败、未入队）时跳过，此时目标保留
        # 旧值，与同步调用点"实参失败则被调方不写"一致。标志由CallOp.head_text
        # 声明、front_text每次执行时清零；托管调用的就地等待
        # （_managed_inline_wait_text）也会按同一名字置位。
        executed_name: str = f"{listener_name}$$_executed"
        lines: list[str] = [
            # 只在调用结构体仍存在时等待（与清理路径/退出路径同一守卫，
            # 见.ai_changes/0.1/235二.3）：实参求值失败时任务未入队、结构体
            # 保持NULL，等待须跳过——waitListener在listener->done为假时
            # 会死等，而监听器已由调用点就地释放
            f"if ({listener_name}$$_call != NULL) {{",
            # 等待异步任务完成并取回其未捕获的异常，供本函数感知；
            # 取回的任务异常与throw语句一样发布到本函数的listener：
            # 本函数若不捕获而退出，调用方据此感知（同步被调函数抛出时
            # 由其throw语句发布，见.ai_changes/0.1/139）。同时采纳槽位上
            # 已有的异常（调用点的实参检查可能先上报了一条），见
            # async_wait_exc_text与.ai_changes/0.1/228五.5。
            "\t" + async_wait_exc_text(
                f"{LISTENER_WAIT_FUNC}({listener_name})", executed_name).replace("\n", "\n\t"),
            f"\tfree({listener_name}$$_call);",
            # 置空调用结构体：块的清理路径与退出路径据此判断该监听器是否
            # 已被等待（取回的异常会使本语句跳到清理标签，不置空则清理
            # 路径会对已释放的监听器再次等待，见.ai_changes/0.1/136）
            f"\t{listener_name}$$_call = NULL;",
            "}"
        ]
        # 调用已执行时还要归还目标的旧值（见success_listeners）：必须在写入之后
        # 执行（归还条件看"槽位已不再指向旧值"）
        if len(restores) > 0 or len(success_texts) > 0:
            lines.append(f"if ({executed_name}) {{")
            lines.extend("\t" + line for line in restores + success_texts)
            lines.append("}")
        # 元组释放不受调用是否执行/任务成败影响：未入队与失败路径同样要归还
        lines.extend(releases)
        return "\n".join(lines)

    def _listener_wait_text(self, listener_name: str) -> str:
        """生成"等待某个监听器"的C文本（取本块当前的监听器表）。

        restores在此不消费（get而非pop）：首次使用处的这次等待可能被更早
        的异常跳转绕过——块内语句末尾的`if ($$exc) goto $$N;`直接进入块
        的清理路径，那时清理路径上的等待是该监听器唯一一次等待，它同样
        要执行这些restores（见finish里的补取）。否则异步调用的返回值元组
        只在正常路径上释放，异常路径上每轮泄漏一个（元组结构体40字节，
        见.ai_changes/0.1/206一）。restores自带守卫、末尾把元组置空，两处都
        执行是空操作（与清理路径/退出路径共用同一文本的既有做法一致）。
        """
        return self._normal_wait_text(
            listener_name,
            self._listener_restores.get(listener_name, []),
            self._listener_releases.get(listener_name, []),
            self._listener_success_restores.get(listener_name, []))

    def _cleanup_wait_text(self, listener_name: str, restores: list[str], releases: list[str],
                           success_texts: list[str]) -> str:
        """生成清理路径/退出路径上的等待文本（见BlockStmt.finish）。"""
        # 取回的任务异常若被挂到被抑制异常链上，本语句持有的那一次计数要归还
        # （先递减、归零才析构；见.ai_changes/0.1/206一）
        waited_release_text: str = release_text(
            "$$waited_exc", f"{destructor_name(ExceptionTypeName)}($$waited_exc, listener);")
        wait_body: list[str] = [
            # 只等待尚未等待过的监听器：正常路径的等待会把调用结构体置空，
            # 不做判断会重复waitListener并重复free结构体
            f"if ({listener_name}$$_call != NULL) {{",
            # 任务自身的异常不能顶掉正在传播的异常（否则本块的异常会被
            # 吞掉、catch不再执行），只在无待传播异常时采用——与同步调用
            # 之后刷新异常缓存的写法一致
            f"\t{EXCEPTION_T} *$$waited_exc = {LISTENER_WAIT_FUNC}({listener_name});",
            f"\tfree({listener_name}$$_call);",
            f"\t{listener_name}$$_call = NULL;",
            # 取回的任务异常同样发布到本函数的listener，使其在
            # "本函数未捕获而退出"时被调用方感知（见.ai_changes/0.1/139）。
            # 已有异常正在传播时不丢弃任务异常，而是把它挂到该异常的被抑制
            # 异常链上（见.ai_changes/0.1/196）：丢弃会使它既不被报告、也不被
            # 释放（异常对象的内存泄漏）
            "\tif ($$waited_exc != NULL) {",
            "\t\tif ($$exc == NULL) { $$exc = $$waited_exc; listener->exception = $$exc; }",
            "\t\telse {",
            # 取回的任务异常挂到正在传播者的被抑制异常链上（见上）：suppress
            # 为链表计了一次数，而本语句不再持有取回的那一次计数，故归还之
            # ——不归还的话这次计数永远留着，被抑制的任务异常连同它的message
            # 随链一起泄漏（见.ai_changes/0.1/206一）。两者恰是同一对象时suppress
            # 直接返回、链表并没有多出一次计数，故此时不归还。
            f"\t\t\tif ($$exc != $$waited_exc) {{",
            f"\t\t\t\t{SUPPRESS_EXC_FUNC}($$exc, $$waited_exc);",
            *map(lambda line: "\t\t\t\t" + line, waited_release_text.split("\n")),
            "\t\t\t}",
            "\t\t}",
            "\t}",
            # 调用已执行标志（见_listener_wait_text）：取回照常进行，
            # 与任务成败无关（.ai_changes/0.1/253二.2）
            f"\t{listener_name}$$_executed = 1;",
            "}"]
        restore_guard: list[str] = []
        if len(restores) > 0 or len(success_texts) > 0:
            restore_guard = [f"if ({listener_name}$$_executed) {{"] + \
                            ["\t" + line for line in restores + success_texts] + ["}"]
        return "\n".join(wait_body + restore_guard + releases)

    def _cleanup_wait_text_for(self, listener_name: str) -> str:
        """按本块当前的监听器表生成清理等待文本（实例化重渲染用）。"""
        return self._cleanup_wait_text(
            listener_name,
            self._listener_restores.get(listener_name, []),
            self._listener_releases.get(listener_name, []),
            self._listener_success_restores.get(listener_name, []))

    def _listener_wait_factory(self, listener_name: str,
                               src_info: SourceInfo) -> Callable[[], Statement]:
        """获取"新建一条等待语句"的工厂（同一监听器的等待可能放在多处路径上）。"""
        if listener_name not in self._listeners.values() and \
                listener_name not in self._deferred_listeners and \
                listener_name not in self._block_listeners:
            # 理论上不会发生：等待只针对本块登记过的监听器
            raise InternalCompilerException(f"Listener {listener_name} is not registered in this block.", src_info)

        def make_wait() -> Statement:
            # 等待语句记录所属块与监听器名：泛型实例化时按实例类型重算文本
            # （见ListenerWaitStmt与.ai_changes/0.1/257二.2）
            wait_stmt = ListenerWaitStmt(src_info, self._symbol_table, self._var_states)
            # 编译器为异步等待生成的语句（见_GENERATED_STMT_TYPES）
            wait_stmt._is_generated = True
            wait_stmt._wait_owner = self
            wait_stmt._wait_listener = listener_name
            wait_stmt._wait_kind = "normal"
            wait_stmt.set_text(self._listener_wait_text(listener_name))
            self._wait_stmts.append(wait_stmt)
            return wait_stmt

        return make_wait

    def _assign_waited_listener(self, var: VariableName, consume: bool = True) -> None:
        """把某变量（及其同监听器的其余变量）标记为已赋值；consume为真时移出待等待表。

        同一监听器可能对应多个变量（多返回值的异步调用，见.ai_changes/0.1/140）：
        其全部返回值在同一次等待后一并就绪，故这些变量同时转为已赋值，避免对
        同一监听器重复waitListener（重复等待等于对已回收的任务再次等待）。

        consume=False用于"等待只放进了条件性区域"（try体/子句/嵌套块）的情形
        （见.ai_changes/0.1/237五.1）：该区域可能不执行、或在执行到等待之前被异常
        跳转绕过，因而**不支配**其后同类语句里的使用——变量必须留在待等待表中，
        使那些使用各自再放置等待（守卫使重复等待为空操作）、块末尾的等待也照常
        兜底。状态登记（已赋值）仍照做：赋值检查是路径不敏感的（与try/catch各
        分支的既有口径一致），且它同时驱动输入集合的减法。
        """
        listener_name: Optional[str] = self._listeners.get(var)
        if listener_name is None:
            return
        waited_variables: list[VariableName] = [
            v for v, name in self._listeners.items() if name == listener_name]
        for waited_var in waited_variables:
            if waited_var in self._outer_variables:
                self._outer_variables[waited_var] = VariableState.ASSIGNED
            else:
                self._inner_variables[waited_var] = VariableState.ASSIGNED
            if consume:
                del self._listeners[waited_var]

    def _place_pending_listener_waits(self, stmt: Statement) -> None:
        """把待等待的异步变量放到本条语句内它的首次使用处（见.ai_changes/0.1/237）。

        等待点=首次使用处：能放进语句内部（try体/子句、嵌套块）就放进去，
        使等待取回的任务异常能被包围该使用的try捕获；放不进去则退回"在本条
        语句之前"（同样先于一切使用）。TryStmt在此只登记、推迟落位：它加入
        本块时其catch/finally子句尚未挂上（见_validate_try_catch_mode），
        要等组装完成才能看到全部使用处（见_finalize_deferred_listener_waits）。
        """
        if len(self._listeners) == 0:
            return
        if isinstance(stmt, (TryStmt, IfStmt)):
            # 此刻只看得到try体/if体；catch/finally子句与elif/else分支要等
            # 组装完成后才知道（见add_stmt的子句分支与_validate_conditional_mode
            # 对"仅子句/分支使用"的登记）。IfStmt同样推迟：elif/else只在后续
            # add_stmt里挂上，加入时按input_variables快照落位会漏掉它们
            # （探针agExpl252A/b17_fn_elif_success、b18、m13）。
            for var in list(self._listeners.keys()):
                if var in stmt.input_variables:
                    self._register_deferred_listener_wait(var, stmt)
            return
        for var in list(self._listeners.keys()):
            if var not in self._listeners:
                # 同一监听器的其余变量已在上一次等待中一并就绪并移除（见
                # _assign_waited_listener），遍历的是一开始取得的快照，故此处需跳过
                continue
            if var not in stmt.input_variables:
                continue
            make_wait = self._listener_wait_factory(self._listeners[var], stmt.src_info)
            if stmt.place_listener_wait(var, make_wait):
                # 放进了语句内部的条件性区域：不消费（见_assign_waited_listener）
                self._assign_waited_listener(var, consume=False)
                continue
            # 本语句无法承载：等待放在它之前（无条件执行、支配其后的全部语句；
            # finish会统一设置跳转标记），据此消费该监听器的等待
            self._stmt.append(make_wait())
            self._assign_waited_listener(var)

    def _register_deferred_listener_wait(self, var: VariableName, stmt: Statement) -> None:
        """登记"某语句（try/if）组装完成后要落位"的等待（去重，见_finalize_deferred_listener_waits）。"""
        entry: tuple[VariableName, Statement] = (var, stmt)
        if entry not in self._deferred_listener_waits:
            self._deferred_listener_waits.append(entry)

    def _finalize_deferred_listener_waits(self) -> None:
        """把挂在try/if语句上的等待落位（子句/分支已全部挂上后调用）。"""
        if len(self._deferred_listener_waits) == 0:
            return
        deferred: list[tuple[VariableName, Statement]] = self._deferred_listener_waits
        self._deferred_listener_waits = []
        for var, try_stmt in deferred:
            if var not in self._listeners:
                # 已被更早的处理消费（登记与落位之间只会有本try的子句加入，
                # 正常路径下不会发生；防御性跳过）
                continue
            if var not in try_stmt.used_variables:
                # 本try最终不使用该变量：不放置，留给其后的语句或块末尾
                continue
            make_wait = self._listener_wait_factory(self._listeners[var], try_stmt.src_info)
            if try_stmt.place_listener_wait(var, make_wait):
                # 放进try的某一段（条件性区域，见_assign_waited_listener）：不消费，
                # 其后的使用各自再放置、
                # 块末尾的等待照常兜底；状态登记照做
                self._assign_waited_listener(var, consume=False)
                continue
            # try内部无法承载（理论上不会：其体内确有使用）：退回try之前
            self._stmt.insert(self._stmt.index(try_stmt), make_wait())
            self._assign_waited_listener(var)

    def insert_wait_before(self, index: int, make_wait: Callable[[], Statement]) -> None:
        """在块内第index条语句之前插入一条等待语句（.ai_changes/0.1/250二.8）。

        模块级try的间接读取（模块级语句调用的函数体读取async变量）在语句树里
        没有可直接定位的"使用语句"（使用发生在被调方内部），故在**第一个可能
        间接读取该变量的子语句之前**插入等待：等待点仍在包围这些调用的try体/
        子句内，任务异常能被正确的try捕获；先于它的直接`throw`等语句仍先执行
        （保持"首次使用处"的时序）。

        跳转标记取本块的清理标签（与本块finish时给语句设置的标记一致）：取回的
        异常进入本块的清理路径，再由它交给所属try的catch分发。
        """
        wait_stmt = make_wait()
        wait_stmt.set_jump_mark(self._cleanup_mark_name)
        self._stmt.insert(index, wait_stmt)

    def insert_wait_at_start(self, make_wait: Callable[[], Statement]) -> None:
        """在块内第一条语句之前插入一条等待语句（见insert_wait_before）。"""
        self.insert_wait_before(0, make_wait)

    def place_listener_wait(self, var: VariableName,
                            make_wait: Callable[[], Statement]) -> bool:
        """把等待放到本块内var的首次使用处（见Statement.place_listener_wait）。

        只沿**已组装完成**的子语句下探（块与try；if/elif/else视为普通语句，
        等待放在整条分支语句之前，保持"无条件执行"这一既有口径）。等待放进
        某条子语句内部后，其后的兄弟语句仍未被支配，故继续向后扫描；一旦在
        本块层放置（于某条语句之前），其后的一切语句都被支配，扫描即止。
        """
        if not self._is_finished:
            # 未完成的块（解析中的函数体）不作为承载者：块内语句的跳转标记与
            # 释放定位都还没定下来（见finish）
            return False
        placed: bool = False
        for index, stmt in enumerate(list(self._stmt)):
            if stmt._is_generated:
                # 编译器生成的语句（释放/等待/标签）不是源码使用处
                continue
            if var not in stmt.input_variables:
                continue
            placed = True
            if stmt.place_listener_wait(var, make_wait):
                # 等待已放进该语句的相应区域内部：继续找其后的使用
                continue
            wait_stmt = make_wait()
            # 块内语句的跳转标记由finish统一设为本的清理标签（见finish）；本块
            # 已finish，插入的语句须自行按同一标记分发异常——否则异常会直接
            # 跳到函数级清理，越过本块（乃至其所处try的catch）
            wait_stmt.set_jump_mark(self._cleanup_mark_name)
            self._stmt.insert(index, wait_stmt)
            break
        return placed

    def as_async(self) -> "Statement":
        new_stmt = super().as_async()
        new_stmt._stmt = [stmt.as_async() for stmt in self._stmt]
        new_stmt._is_async = True
        return new_stmt

    def as_inline(self, inline_mapping: dict[str, str]) -> "Statement":
        new_stmt = copy(self)
        for i, stmt in enumerate(self._stmt):
            new_stmt._stmt[i] = stmt.as_inline(inline_mapping)
            new_stmt._inline_mapping.update(new_stmt._stmt[i].inline_mapping)
        return new_stmt

    def check_tail_recursive(self, func_name: str) -> "Statement":
        new_stmt = copy(self)
        # 标记/跳转标签C语句属于结构性代码，从后向前找最后一条实质语句。
        # 末尾的`return;`同样跳过：返回变量的赋值就是其前一条语句，return自身
        # 不改变尾位置（`result = f(x); return;`中f(x)仍是尾调用），不跳过会使
        # 该写法下的尾递归从不被识别（见.ai_changes/0.1/197二.2）
        for i in range(len(self._stmt) - 1, -1, -1):
            if _is_generated_stmt(self._stmt[i]) or isinstance(self._stmt[i], ReturnStmt):
                continue
            new_stmt._stmt[i] = self._stmt[i].check_tail_recursive(func_name)
            new_stmt._tail_recursive_mark = new_stmt._stmt[i].tail_recursive_mark
            break
        return new_stmt

    @property
    def closure_struct_setting_code(self) -> str:
        """获取闭包结构体设置代码。"""
        return self._closure_struct_setting_code

    def _release_variable(self, var: VariableName, src_info: SourceInfo,
                          new_stmt_list: list[Statement], register_cleanup: bool = True) -> None:
        """生成释放一个对象变量的语句，追加到块的语句列表（见finish）。

        释放=递减引用计数，归零才调用析构（见.ai_changes/0.1/190）。递减与判断合并在
        同一个条件里：分两步时另一线程可能在同一对象上并发释放，两次都读到0而
        重复析构（见.ai_changes/0.1/178）。同一变量的释放代码会输出到多处（正常路径
        的释放点与块的异常清理路径），各处的守卫使重复执行为空操作。

        :param new_stmt_list: 正在按反序拼接的语句列表（末尾整体反转，故此处
            按"先出现者后追加"的顺序追加，反转后为 守卫 → 释放 → 守卫结束 → 置空）
        :param register_cleanup: 是否把同一释放登记到块的异常清理路径
            （_release_stmt_list）。退出路径（return/throw）上的释放按同一变量
            另行调用本方法生成一套独立的语句，此时不再重复登记清理路径。
        """
        if var not in self._released_vars:
            self._released_vars.append(var)
        # 释放点析构上报的异常"在本条语句末尾取出"（见.ai_changes/0.1/235二.1，
        # 234.txt的答复"可以改为本条语句末尾取出"）：紧随正常路径的释放序列之后
        # 检查一次在飞异常，有则跳到本块的清理标签。改前析构的异常要到块末尾
        # （或下一条语句自己的检查）才被取出，紧随其后的那一条语句仍被完整执行、
        # 其副作用会发生（实测`Boom b = Boom(); r = ...;`里赋值照常完成）。
        # 异常清理路径的副本（_release_stmt_list）不动：那里本就在异常路径上。
        # 退出路径（register_cleanup=False，return/throw 之前）也不加：那条
        # 释放序列之后紧跟退出语句，语义与块清理由退出语句自身承担。
        release_exc_guard: Optional[CStmt] = None
        if register_cleanup:
            release_exc_guard = CStmt(src_info, self._symbol_table, self._var_states)
            release_exc_guard.remove_jump_mark()
            release_exc_guard.remove_mark()
            release_exc_guard.add_text(f"\tif ($$exc) goto {self._cleanup_mark_name};")
            # 编译器生成的结构性语句（见_GENERATED_STMT_TYPES）
            release_exc_guard._is_generated = True
        # 裸析构调用路径（泛型延迟释放/函数值/元组）需要在释放与守卫之间补一次
        # **调用点异常同步**：这三条路径的析构在生成的C里是直接调用，只把异常
        # 写进listener，而守卫读$$exc——不同步则守卫恒看不到析构上报的异常，
        # "本条语句末尾取出"在这些形状上退化为空操作、后续语句照常执行
        # （探针a4b_generic/a7_tuple/a8_fval实测，见.ai_changes/0.1/235五.3）。
        # 普通对象走OpStmt+CallOp，其front_text末尾自带sync_exc_text，不需要补。
        release_sync_needed: bool = False
        if not type_is_fully_concrete(var.type):
            # 类型尚未实例化（泛型函数体内的泛型参数类型）：此处无法判定"是否
            # 对象"、也无法拼写->$refCount与析构函数名（前者对基本类型非法），
            # 故生成一条在输出期按实例化后的类型渲染的释放语句
            # （见.ai_changes/0.1/195）
            deferred_stmt = DeferredReleaseStmt(src_info, self._symbol_table, self._var_states, var)
            deferred_stmt.remove_jump_mark()
            deferred_stmt.remove_mark()
            if release_exc_guard is not None:
                # 列表末尾整体反转（见finish），先追加者后出现：守卫在释放之后。
                # 裸析构调用（延迟释放/函数值/元组）不带调用点的异常同步，须在
                # 守卫之前补一次（见下方release_sync_stmt的说明），故追加序为
                # 守卫 → 同步 → 释放，反转后为 释放 → 同步 → 守卫
                new_stmt_list.append(release_exc_guard)
                sync_stmt = CStmt(src_info, self._symbol_table, self._var_states)
                sync_stmt.remove_jump_mark()
                sync_stmt.remove_mark()
                sync_stmt.add_text(symbol_module.sync_exc_text("\t"))
                sync_stmt._is_generated = True
                new_stmt_list.append(sync_stmt)
            new_stmt_list.append(deferred_stmt)
            if register_cleanup:
                # 异常清理路径上的同一释放：与正常路径的语句分开创建
                cleanup_stmt = DeferredReleaseStmt(src_info, self._symbol_table, self._var_states, var)
                cleanup_stmt.remove_jump_mark()
                cleanup_stmt.remove_mark()
                self._release_stmt_list.append(cleanup_stmt)
            return
        if isinstance(var.type, FunctionTypeName) or is_function_struct_type(var.type):
            # 函数值（Function结构体）的释放走运行库的固定入口：函数类型没有
            # 方法表，按__del__方法解析会报"Variable to get attribute is not
            # a class type"（见.ai_changes/0.1/195）。用Function（viola.lang.function）
            # 声明的变量其C表示同样是Function结构体指针，若走__del__方法解析会报
            # "Method not found: viola.lang.function.Function.__del__()"
            # （见.ai_changes/0.1/204五）
            release_stmt = CStmt(src_info, self._symbol_table, self._var_states)
            release_stmt.add_text(f"\t{FUNCTION_DEL_FUNC}({var.name}, listener);")
            release_sync_needed = True
        elif isinstance(var.type, TupleTypeName):
            # 元组类型同样没有方法表：按__del__方法解析会落到"Type <元组C名>
            # not found"的回退分支（元组类型的局部变量此前无法声明，故未暴露，
            # 见.ai_changes/0.1/202二.6(e)）。释放走运行库的固定转发函数，由元组的
            # $del成员转交按元素类型单态化的析构函数（见runtime.h）
            release_stmt = CStmt(src_info, self._symbol_table, self._var_states)
            release_stmt.add_text(f"\t{destructor_name(var.type)}({var.name}, listener);")
            release_sync_needed = True
        else:
            release_stmt = OpStmt(src_info, self._symbol_table, self._var_states)
            call_op = CallOp(src_info, self._symbol_table)
            call_op._is_internal = True
            attr_op = AttrOp(src_info, self._symbol_table)
            attr_op.set_attr("__del__")
            attr_op.set_caller(VariableRef(src_info, self._symbol_table, var))
            call_op.set_func(attr_op)
            release_stmt.set_expr(call_op)
            release_stmt.indent()
        # 释放代码位于块的异常清理路径中：异常时不应跳出本块
        # （否则try块的catch分发标签不可达），而是继续执行清理
        release_stmt.remove_jump_mark()
        null_stmt = CStmt(src_info, self._symbol_table, self._var_states)
        null_stmt.remove_jump_mark()
        null_stmt.remove_mark()
        # 文本中一律使用变量的C名（var.name）：改写过的变量（内联重命名、
        # 丢弃变量等）其源码名与C名不同，按源码名输出会引用到未声明的变量
        null_stmt.add_text(f"\t{var.name} = NULL;")
        release_guard: str = f"if ({var.name} && {REFCOUNT_DEC_FUNC}(&{var.name}->$refCount) == 0) {{"
        begin_guard_stmt = CStmt(src_info, self._symbol_table, self._var_states)
        begin_guard_stmt.remove_jump_mark()
        begin_guard_stmt.remove_mark()
        begin_guard_stmt.add_text(release_guard)
        end_guard_stmt = CStmt(src_info, self._symbol_table, self._var_states)
        end_guard_stmt.remove_jump_mark()
        end_guard_stmt.remove_mark()
        end_guard_stmt.add_text("}")
        for stmt in (null_stmt, end_guard_stmt, release_stmt, begin_guard_stmt):
            stmt._is_generated = True
        if release_exc_guard is not None:
            # 列表末尾整体反转（见finish），先追加者后出现：守卫在释放之后。
            # 裸析构调用路径先补一次异常同步，追加序为 守卫 → 同步 → 其余
            # （反转后 释放 → 置空 → 同步 → 守卫）
            new_stmt_list.append(release_exc_guard)
            if release_sync_needed:
                sync_stmt = CStmt(src_info, self._symbol_table, self._var_states)
                sync_stmt.remove_jump_mark()
                sync_stmt.remove_mark()
                sync_stmt.add_text(symbol_module.sync_exc_text("\t"))
                sync_stmt._is_generated = True
                new_stmt_list.append(sync_stmt)
        new_stmt_list.append(null_stmt)
        new_stmt_list.append(end_guard_stmt)
        new_stmt_list.append(release_stmt)
        new_stmt_list.append(begin_guard_stmt)
        if not register_cleanup:
            return
        # 异常清理路径上的同一释放：与正常路径的语句分开创建（同一语句对象
        # 在块内出现两次时，其调试标记与跳转标记的维护会互相影响）。
        # 置空语句位于守卫之外，与正常路径的形态一致：置空若在守卫之内，
        # 引用计数未归零时变量仍指向该对象，函数退出处的统一释放会再递减一次
        # （把已不在本函数持有中的对象也释放掉，见.ai_changes/0.1/197二.10）
        check_null_stmt = CStmt(src_info, self._symbol_table, self._var_states)
        check_null_stmt.add_text(release_guard)
        check_null_stmt.remove_jump_mark()
        check_null_stmt.remove_mark()
        end_check_null_stmt = CStmt(src_info, self._symbol_table, self._var_states)
        end_check_null_stmt.remove_jump_mark()
        end_check_null_stmt.remove_mark()
        end_check_null_stmt.add_text("}")
        cleanup_null_stmt = CStmt(src_info, self._symbol_table, self._var_states)
        cleanup_null_stmt.remove_jump_mark()
        cleanup_null_stmt.remove_mark()
        cleanup_null_stmt.add_text(f"\t{var.name} = NULL;")
        for stmt in (check_null_stmt, end_check_null_stmt, cleanup_null_stmt):
            stmt._is_generated = True
        self._release_stmt_list.append(check_null_stmt)
        self._release_stmt_list.append(release_stmt)
        self._release_stmt_list.append(end_check_null_stmt)
        self._release_stmt_list.append(cleanup_null_stmt)

    def finish(self) -> None:
        """完成语句块的设置，进行变量清理和代码生成。"""
        # 块末的try语句：其等待一直推迟着（其后没有语句来触发落位），此处补齐
        self._finalize_deferred_listener_waits()
        # 块中任何会导致退出的语句（如return）都意味着其后代码不可达
        self._drops_out = any(map(lambda s: s.drop_out, self._stmt))
        self._stmt.reverse()
        # 用户`cpart`文本提到过的外层变量也算本块读取了它（见.ai_changes/0.1/212二.5）：
        # 闭包体内的cpart按**源码名**引用外层变量，而CStmt.used_variables只认得它
        # 能看到的局部变量（`_collect_scope_vars`沿语句父级链走，止于所属函数定义，
        # 故外层函数的变量不在其中）——不物化捕获成员时，生成的C里那个名字没有
        # 声明，C编译报`use of undeclared identifier`。物化之后闭包体里就有同名
        # 局部量（`<名> = $$capture-><名>`），cpart照常书写即可。
        # 本循环只补"现有收集漏掉的"（已收集的变量在上面那条分支里就已加入）：
        # 非闭包块里由外部块看到的cpart引用（`_scope_vars`能走到）已经在表里了。
        c_part_texts_in_block: list[str] = _c_part_texts_in_block(self)
        if len(c_part_texts_in_block) > 0:
            for var in sorted(self._outer_variables, key=lambda v: v.name):
                if var.is_global or var.is_discard or var.is_return or var.is_member \
                        or var in self._used_outer_variables:
                    # 返回值槽位与成员不是"被捕获的外层局部量"：闭包体的cpart本来
                    # 就能读写自己的返回值槽位（见手册"cpart sq"一节）与成员，
                    # 把它们当捕获量会在外层函数里引用一个不存在的名字
                    continue
                if _mentioned_in_c_part(var, c_part_texts_in_block):
                    self._used_outer_variables.append(var)
        used_variables: set[VariableName] = set()
        # 本块内（含嵌套语句）被读取的全部变量：用于识别"声明后从未被读取"
        # 的变量（见下）
        all_used_variables: set[VariableName] = set()
        for stmt in self._stmt:
            all_used_variables |= stmt.used_variables
        # 异步声明且从未被读取的变量（见下），其在等待之后释放
        unused_async_releases: list[VariableName] = []
        new_stmt_list: list[Statement] = []
        for stmt in self._stmt:
            # 判断“最后一次使用”必须用used_variables（input_variables已减去
            # 块内定义/已赋值的变量，会把仍在使用该变量的语句误判为不使用，
            # 使释放语句插到使用之前）；再减去本语句自身声明的变量，因为那些
            # 变量的作用域在本语句之内，其释放由声明处所在的块负责
            # （见.ai_changes/0.1/115）。
            # 迭代顺序按变量名排序，使生成的释放代码与哈希种子无关
            stmt_used_variables: set[VariableName] = \
                stmt.used_variables - stmt.declared_variables
            for var in sorted(stmt_used_variables, key=lambda v: v.name):
                if var not in used_variables and var not in self._outer_variables and not var.is_global:
                    used_variables.add(var)
                    # 变量已在本块内完成最后一次使用并释放，不再向外层传播
                    self._input_variables.discard(var)
                    # unsafe变量由用户手动管理内存，不参与引用计数（见.ai_changes/0.1/191）
                    # 类型尚未实例化时也要生成释放语句：泛型函数体内的变量其
                    # "是否对象"须待实例化后才能判定（见.ai_changes/0.1/195）
                    if (var.is_object or not type_is_fully_concrete(var.type)) and not var.is_unsafe_managed:
                        self._release_variable(var, stmt.src_info, new_stmt_list)
                elif var in self._outer_variables and var not in self._used_outer_variables and not var.is_global:
                    self._used_outer_variables.append(var)
            # 声明后从未被读取的变量：没有任何语句能触发其"最后一次使用"，
            # 其释放语句因而从不生成（见.ai_changes/0.1/192）。此类变量在其声明
            # 语句之后立即释放——尽早释放已分配但未使用的对象。
            # 只处理声明语句本身：复合语句（if/while/try/嵌套块）的
            # declared_variables会递归并入嵌套语句内声明的变量，那些变量的
            # C声明在嵌套C块内，在此处引用会超出作用域（见.ai_changes/0.1/115）；
            # 它们的释放由该嵌套块自身的本段逻辑生成。
            if isinstance(stmt, DeclStmt):
                for var in sorted(stmt.declared_variables, key=lambda v: v.name):
                    if var.is_discard:
                        # 丢弃变量（`_`）：其C名与源码名不同（`$_discard$<n>`）、
                        # 由语句自身声明，其值由返回元组或被调方处理，不在此释放
                        continue
                    if var in all_used_variables or var not in self._inner_variables:
                        # 被读取过（由上面的"最后一次使用"处理），或并非本块
                        # 声明的变量
                        continue
                    if not (var.is_object or not type_is_fully_concrete(var.type)) or \
                            var.is_unsafe_managed or var.is_return:
                        # 非对象类型无释放动作（类型未实例化时不能判定，见
                        # .ai_changes/0.1/195）；unsafe变量由用户手动管理内存；
                        # 返回值槽位在C层是指针形参，其对象随返回值交给调用方
                        continue
                    if var in stmt.new_listeners:
                        # 异步声明的变量在等待之后才有值，此处释放会与其后的
                        # 赋值错位（释放时变量仍为NULL，赋值后再无人释放）
                        unused_async_releases.append(var)
                        continue
                    self._release_variable(var, stmt.src_info, new_stmt_list)
            stmt.set_jump_mark(self._cleanup_mark_name)
            new_stmt_list.append(stmt)
        new_stmt_list.reverse()
        self._stmt = new_stmt_list
        # 调用结果临时变量的释放由各语句自身在其文本末尾输出（见Statement.text与
        # _temp_release_text）：这些变量的C声明位于本块内，而块的"最后一次使用"
        # 与"声明后从未被读取"两段逻辑都收集不到它们（见CallOp.used_variables），
        # 函数级统一释放又只沿不引入C作用域的块展开、取不到引入C作用域的块内声明
        # 的变量，这些对象原先只分配不释放（见.ai_changes/0.1/196第4条b）。
        # 异常跳转（`goto $$N`）会跳过其后各语句的正常路径，故块末尾的清理路径
        # 还要复用同一批释放文本：本语句位于块末，渲染时各语句已把自己的释放文本
        # 填入缓冲区（见BlockStmt._inner_text与CleanupTempReleaseStmt）。
        # 函数体块同样如此，与函数级统一释放重复——各处的守卫使重复执行为空操作。
        # 本块创建的全部监听器（含已在首次使用处等待过的，见.ai_changes/0.1/136）：
        # 清理路径与退出路径上的等待都按此顺序生成。按监听器名去重——同一监听器
        # 被等待两次会重复waitListener并重复free其调用结构体
        # （as_async/as_inline的块副本与本体共享_listeners/_deferred_listeners）
        block_listeners: list[str] = list(dict.fromkeys(self._block_listeners))
        # 调用已执行时的附加文本（目标旧值归还）在finish时按**当前**语句状态
        # 重建：泛型模板体在实例化之后类型才具体，add_stmt时无法生成归还文本
        # （见BlockStmt.instantiation）；成员接收者也可能在finish前改名。
        refreshed_success: dict[str, list[str]] = {}
        for stmt in self._stmt:
            refreshed_success.update(stmt.success_listeners)
        self._listener_success_restores = refreshed_success
        # 清理路径/退出路径上的等待文本：只在调用结构体仍存在时才等待
        # （正常路径已等待过的监听器其结构体已置空、监听器已释放）。正常路径的
        # 等待自235轮起用同一守卫（见.ai_changes/0.1/235二.3：实参求值失败时调用
        # 未入队，结构体为NULL，等待须同样跳过）
        cleanup_wait_texts: dict[str, str] = {}
        # 同一等待但不含返回值复制：尾递归函数的循环回跳清理使用
        # （见loop_listener_wait_texts）
        no_restore_wait_texts: dict[str, str] = {}
        # 正常路径的等待消费掉的restores：清理路径/退出路径上的等待需要补上
        # 同样的复制（两者互斥，同一处只执行一次）
        restores_of: dict[str, list[str]] = {}
        releases_of: dict[str, list[str]] = {}
        success_of: dict[str, list[str]] = {}
        for listener in dict.fromkeys(list(self._listeners.values()) + self._deferred_listeners):
            wait_stmt = ListenerWaitStmt(self.src_info, self._symbol_table, self._var_states)
            # 编译器为异步等待生成的语句（见_GENERATED_STMT_TYPES）
            wait_stmt._is_generated = True
            restores: list[str] = self._listener_restores.pop(listener, [])
            releases: list[str] = self._listener_releases.pop(listener, [])
            success_texts: list[str] = self._listener_success_restores.pop(listener, [])
            restores_of[listener] = restores
            releases_of[listener] = releases
            success_of[listener] = success_texts
            wait_stmt._wait_owner = self
            wait_stmt._wait_listener = listener
            wait_stmt._wait_kind = "normal"
            wait_stmt.set_text(self._normal_wait_text(listener, restores, releases, success_texts))
            # 等待语句在finish中追加，未经过上面统一设置跳转标记的循环；
            # 若不设置，取回异常后会跳到函数级$$cleanup，绕过本块所属try的
            # catch分发标签（见.ai_changes/0.1/84）
            wait_stmt.set_jump_mark(self._cleanup_mark_name)
            self._wait_stmts.append(wait_stmt)
            self._stmt.append(wait_stmt)
        # 已在首次使用处等待过的监听器（其变量已从_listeners移除、故不在上面的
        # 循环里）：其restores还要用于清理路径与退出路径——首次使用处的等待可能
        # 被更早的异常跳转绕过（块内语句末尾的`if ($$exc) goto $$N;`直接进入块的
        # 清理路径），那时清理路径上的等待是该监听器唯一一次等待，缺了restores
        # 则异步调用的返回值元组在异常路径上永不释放，每轮泄漏一个（元组结构体
        # 40字节，见.ai_changes/0.1/206一）。首用处的等待未消费restores
        # （见add_stmt），故此处仍取得到。
        for listener in block_listeners:
            if listener not in restores_of:
                restores_of[listener] = self._listener_restores.pop(listener, [])
            if listener not in releases_of:
                releases_of[listener] = self._listener_releases.pop(listener, [])
            if listener not in success_of:
                success_of[listener] = self._listener_success_restores.pop(listener, [])
        for listener in block_listeners:
            # 已在首次使用处等待过的监听器其restores已被该处的等待消费
            # （见BlockStmt.add_stmt），故此处取不到（为空）
            restores: list[str] = restores_of.get(listener, [])
            releases: list[str] = releases_of.get(listener, [])
            success_texts: list[str] = success_of.get(listener, [])
            cleanup_wait_texts[listener] = self._cleanup_wait_text(
                listener, restores, releases, success_texts)
            # 不含返回值复制的同一等待：尾递归函数的循环回跳清理使用（见
            # BlockStmt.loop_listener_wait_texts）
            no_restore_wait_texts[listener] = self._cleanup_wait_text(
                listener, [], [], [])
        # 块内的return/throw会直接退出函数，绕过块末尾的等待语句（return是C的
        # return，既不经过块末尾的等待，也不经过本块的清理路径），故把同一等待
        # 插到块内各退出语句之前，否则入队的任务可能无人等待
        # （见.ai_changes/0.1/130）；按变量等待的监听器同样如此——它在变量的首次
        # 使用处等待，若退出语句早于该处，等待被绕过（见.ai_changes/0.1/136）
        for listener in block_listeners:
            exit_wait_stmt = ListenerWaitStmt(self.src_info, self._symbol_table, self._var_states)
            # 编译器为异步等待生成的语句（见_GENERATED_STMT_TYPES）
            exit_wait_stmt._is_generated = True
            # 标记为"退出路径的等待"：ThrowStmt不接受它（见其insert_finally_stmt
            # 与.ai_changes/0.1/247五·2）——throw的异常会先经catch/finally分发，
            # 子句里的首次使用处该有自己的等待点；把等待提前到throw之前会消费掉
            # 变量与任务异常（catch里读到0、任务异常被suppress成用户异常的上下文）
            exit_wait_stmt._is_exit_wait = True
            exit_wait_stmt._wait_owner = self
            exit_wait_stmt._wait_listener = listener
            exit_wait_stmt._wait_kind = "cleanup"
            exit_wait_stmt.set_text(cleanup_wait_texts[listener])
            # 等待后直接执行退出语句自身：不取回异常、不跳转（退出路径上函数级
            # 清理代码同样不执行，与既有的按变量等待行为一致）
            exit_wait_stmt.remove_jump_mark()
            # 同一等待被插入块内每条退出语句，带调试标记会重复输出标记声明
            exit_wait_stmt.remove_mark()
            self._wait_stmts.append(exit_wait_stmt)
            self.insert_finally_stmt(exit_wait_stmt)
        # 退出路径上的等待之后，还要释放"异步声明且从未被读取"的变量：其值由
        # 退出路径的等待写入，而退出路径原先只执行等待与返回值复制，这些对象在
        # 该路径上从不释放（见.ai_changes/0.1/193第2条的答复）。释放语句按与等待
        # 相同的顺序插入：早于等待则变量尚未有值（守卫为空操作），晚于退出语句
        # 则不会执行。变量声明由块提升到C块开头（见_inner_text），故声明位置
        # 晚于退出语句时也能引用（彼时变量为NULL，守卫为空操作）。
        if len(unused_async_releases) > 0:
            exit_release_list: list[Statement] = []
            for var in unused_async_releases:
                self._release_variable(var, self.src_info, exit_release_list,
                                       register_cleanup=False)
            exit_release_list.reverse()
            for release_stmt in exit_release_list:
                # 同一释放被插入块内每条退出语句：带调试标记会重复输出标记声明
                # （与退出路径上的等待一致）。跳转标记同样移除：退出路径上不再
                # 跳转，与正常路径、清理路径上的同一释放一致。
                release_stmt.remove_mark()
                release_stmt.remove_jump_mark()
                self.insert_finally_stmt(release_stmt)
        # 异步声明且从未被读取的变量（见finish的说明）：其值由上面的等待写入，
        # 故释放语句位于这些等待之后（异常路径上的同一释放已登记在
        # _release_stmt_list中，位于清理路径的等待之后）
        if len(unused_async_releases) > 0:
            late_release_list: list[Statement] = []
            for var in unused_async_releases:
                self._release_variable(var, self.src_info, late_release_list)
            late_release_list.reverse()
            self._stmt.extend(late_release_list)
        cleanup_mark = CStmt(self.src_info, self._symbol_table, self._var_states)
        # 编译器生成的结构性语句（清理标签，见_GENERATED_STMT_TYPES）
        cleanup_mark._is_generated = True
        cleanup_mark.remove_jump_mark()
        cleanup_mark.add_text(f"goto {self._after_cleanup_mark_name};")
        cleanup_mark.add_text(label_text(self._cleanup_mark_name))
        self._stmt.append(cleanup_mark)
        # 清理标签之后的等待：块内语句末尾的`if ($$exc) goto $$N;`与被调函数抛出
        # 的异常都跳到这里，绕过块末尾的等待语句，入队的任务在这条路径上原先无人
        # 等待（见.ai_changes/0.1/133）；按变量等待的监听器在其首次使用前发生异常
        # 跳转时同样被绕过，故一并补上（见.ai_changes/0.1/136）。等待须位于释放语句
        # 之前——异步任务可能仍在使用这些局部对象
        for listener in block_listeners:
            cleanup_wait_stmt = ListenerWaitStmt(self.src_info, self._symbol_table, self._var_states)
            # 编译器为异步等待生成的语句（见_GENERATED_STMT_TYPES）
            cleanup_wait_stmt._is_generated = True
            cleanup_wait_stmt._wait_owner = self
            cleanup_wait_stmt._wait_listener = listener
            cleanup_wait_stmt._wait_kind = "cleanup"
            cleanup_wait_stmt.set_text(cleanup_wait_texts[listener])
            # 已在异常路径上：等待自身不再跳转（否则取回异常后又跳回$$N），
            # 也不带调试标记（与退出路径上的等待一致）
            cleanup_wait_stmt.remove_jump_mark()
            cleanup_wait_stmt.remove_mark()
            self._wait_stmts.append(cleanup_wait_stmt)
            self._stmt.append(cleanup_wait_stmt)
        # 调用结果临时变量的清理路径释放：位于块末，复用各语句渲染出的释放文本
        # （见CleanupTempReleaseStmt）。放在其余清理语句之后：这些变量由其所属
        # 语句的调用取得，与块的其它局部变量无关，顺序不影响正确性。
        cleanup_temp_release: CleanupTempReleaseStmt = CleanupTempReleaseStmt(
            self._src_info, self._symbol_table, self._var_states)
        cleanup_temp_release.remove_mark()
        cleanup_temp_release.remove_jump_mark()
        self._stmt.append(cleanup_temp_release)
        self._stmt += self._release_stmt_list
        after_cleanup_mark = CStmt(self.src_info, self._symbol_table, self._var_states)
        # 编译器生成的结构性语句（清理后标签，见_GENERATED_STMT_TYPES）
        after_cleanup_mark._is_generated = True
        after_cleanup_mark.remove_jump_mark()
        after_cleanup_mark.add_text(label_text(self._after_cleanup_mark_name))
        self._stmt.append(after_cleanup_mark)
        # 尾递归函数的循环回跳清理需要等待本函数尚未等待的监听器
        # （见loop_listener_wait_texts）：文本已在上方按监听器生成，此处留存
        self._cleanup_wait_texts = cleanup_wait_texts
        self._no_restore_wait_texts = no_restore_wait_texts
        self._is_finished = True

    @property
    def restore_target_variables(self) -> list[VariableName]:
        """获取本块（含嵌套块）的语句"复制返回值"所写入的目标变量。

        由add_stmt逐条收集并中继嵌套块的结果（见.ai_changes/0.1/199一.6）：
        外层块据此把"在本块内声明"的这些变量提升到函数体作用域，使内层块的
        监听器在循环回跳清理处也能输出返回值复制。
        """
        return self._restore_target_vars

    def loop_listener_wait_texts(self, visible_names: set[str]) -> dict[str, str]:
        """获取本块创建的监听器的"循环回跳"等待文本（监听器名 -> 文本）。

        :param visible_names: 循环回跳清理处可见的变量C名（见TempHoistContext）。

        尾递归函数的尾递归调用跳转到函数级的循环回跳清理，跳过了其后的语句，
        位于该路径之后的等待语句（块末尾的等待）因而从不执行，监听器与调用
        结构体每轮泄漏一次（见.ai_changes/0.1/199二.1）。循环回跳清理据本方法
        补上这些等待：文本与块的清理路径相同（仍按调用结构体是否为NULL判断
        是否已等待过），故已在其他路径上等待过的监听器不会重复等待。

        本块位于函数体内的嵌套块中时（见_declarations_nested），返回值复制
        只在其目标变量于循环回跳清理处可见时才输出：复制的目标变量若声明在
        嵌套C块内，引用它会生成未声明的标识符。这类变量的声明已由本块渲染时
        提升到函数体作用域（见_restore_target_vars与_inner_text），故"目标
        变量都在visible_names中"即表示复制可以安全输出。提升不成立时只等待、
        不复制返回值：目标变量在下一轮迭代中会被重新赋值，丢弃复制不影响
        正确性（见.ai_changes/0.1/199一.6）。
        """
        with_restores: bool = not self._declarations_nested or all(
            var.name in visible_names for var in self._restore_target_vars)
        texts: dict[str, str] = self._cleanup_wait_texts if with_restores \
            else self._no_restore_wait_texts
        result: dict[str, str] = {}
        for listener in dict.fromkeys(self._block_listeners):
            text: str = texts.get(listener, self._no_restore_wait_texts.get(listener, ""))
            if text != "":
                result[listener] = text
        return result

    @property
    def global_init_text(self) -> str:
        result: str = super().global_init_text
        # 收集子语句文本须用字节码循环而非map/filter：经C层的回调在递归下降路径上占着C栈帧（见.ai_changes/0.1/213）
        stmts_text_list: list[str] = []
        for stmt in self._stmt:
            text: Optional[str] = stmt.global_init_text
            if text is not None and text.strip() != "":
                stmts_text_list.append(text)
        stmts_text: str = "\n".join(stmts_text_list)
        return result + "\n" + stmts_text if stmts_text != "" else result

    @property
    def head_text(self) -> Optional[str]:
        return None

    @property
    def value_expression(self) -> Optional[Expression]:
        """获取本语句携带的值表达式（无则为None）。"""
        return None

    @property
    def body_statements(self) -> list[Statement]:
        """获取本块直接包含的语句（展开常量折叠产生的_StmtList与不引入C作用域的嵌套块）。

        用于函数级统一释放时收集"本函数体直接声明的变量"：这些变量的C声明位于
        本块自己的C块内，故在本块末尾的清理标签处仍在作用域内；嵌套块内声明的
        变量不在其中（其声明在嵌套C块内，见.ai_changes/0.1/115）。

        函数体块本身不引入C作用域，但函数体语句总被包在一个由_parse_block_stmt
        产生的嵌套BlockStmt中（见.ai_changes/0.1/195），故须沿"不引入C作用域"的块
        逐层展开，否则函数级统一释放永远收集不到任何变量、从不生效
        （见.ai_changes/0.1/196）。引入C作用域的块（`do { ... } while(0);`，即源码中
        以花括号书写的块语句）不展开：其中声明的变量在函数末尾不可见。
        """
        result: list[Statement] = []
        for stmt in self._stmt:
            if isinstance(stmt, _StmtList):
                result.extend(stmt.stmts)
            elif isinstance(stmt, BlockStmt) and not stmt.introduces_c_scope:
                result.extend(stmt.body_statements)
            else:
                result.append(stmt)
        return result

    @property
    def introduces_c_scope(self) -> bool:
        """获取本块是否引入C作用域（在C层输出`do { ... } while(0);`）。

        引入C作用域的块内声明的变量在块外不可见，函数级统一释放不得引用
        （见.ai_changes/0.1/196）。
        """
        return self._introduces_c_scope

    @property
    def input_variables(self) -> set[VariableName]:
        return self._input_variables

    @property
    def used_variables(self) -> set[VariableName]:
        """本块从外层读取的变量（供外层块定位“变量的最后一次使用”）。

        不含本块内声明的变量：那些变量由本块自身的释放逻辑处理。
        _input_variables只统计“尚未由外层赋值”的变量，故需并入
        _used_outer_variables（本块内读取到的外层变量）。
        注意不可递归合并嵌套语句的读取集合：嵌套块内声明的变量（含表达式
        临时变量）由嵌套块自行释放，向外层传播会使外层在其作用域之外
        生成释放语句（见.ai_changes/0.1/115）。
        """
        return self._input_variables | set(self._used_outer_variables)

    @property
    def declared_variables(self) -> set[VariableName]:
        result: set[VariableName] = set()
        for stmt in self._stmt:
            result |= stmt.declared_variables
        return result

    def insert_finally_stmt(self, finally_stmt: "Statement") -> None:
        for stmt in self._stmt:
            stmt.insert_finally_stmt(finally_stmt)

    def insert_return_stmt(self, return_stmt: "Statement") -> None:
        for stmt in self._stmt:
            stmt.insert_return_stmt(return_stmt)

    def insert_tail_recursive_stmt(self, stmt: "Statement") -> None:
        for child in self._stmt:
            child.insert_tail_recursive_stmt(stmt)

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "BlockStmt":
        new_stmt = copy(self)
        new_stmt._stmt = [stmt.instantiation(type_args) for stmt in self._stmt]
        # 调用已执行时的附加文本按实例化后的语句重建：模板上目标类型是泛型参数，
        # 旧值归还文本（析构名/引用计数）无法生成（见Statement.success_listeners）
        new_stmt._listener_success_restores = {}
        for stmt in new_stmt._stmt:
            new_stmt._listener_success_restores.update(stmt.success_listeners)
        # 等待点的"返回值复制"与"等待之后释放"文本同样按实例化后的语句重建
        # （见.ai_changes/0.1/256五·N）：模板上渲染一次时建立的文本引用了模板那份
        # 异步调用的返回元组临时量名（如$$_179）；实例化副本上的set_returns会按
        # 实例的返回值目标重建返回元组（新名字$$_272），而copy只复制引用使实例
        # 沿用模板文本——生成的C里取回/释放引用未声明的标识符。整元组单目标与
        # 其余异步形状（多返回值、单返回值）都经这条路径，故一并重建
        new_stmt._listener_restores = {}
        new_stmt._listener_releases = {}
        for stmt in new_stmt._stmt:
            new_stmt._listener_restores.update(stmt.restore_listeners)
            new_stmt._listener_releases.update(stmt.release_listeners)
        # 清理路径的语句同样实例化：与_stmt共享（copy只复制引用）会使模板与本实例
        # 共用同一批语句对象，一方渲染时改写其状态会波及另一方
        new_stmt._release_stmt_list = [stmt.instantiation(type_args) for stmt in self._release_stmt_list]
        # 本块的变量表同样实例化，且不与模板共用列表：模板体在finish时已按泛型参数
        # 类型生成过变量对象（如T[]局部量的延迟释放，见.ai_changes/0.1/195），而这两个
        # 列表是渲染期累积的状态（见_release_variable），copy只复制引用会让模板的
        # 泛型类型变量留在实例的同名变量表里；提升与释放逻辑按变量对象核对
        # （见_inner_text的提升分支），模板变量因此会进入实例的生成代码，渲染释放
        # 文本时按尚未实例化的类型报内部错误（见.ai_changes/0.1/209）
        new_stmt._released_vars = [var.instantiation(var.name, type_args)
                                   for var in self._released_vars]
        new_stmt._restore_target_vars = [var.instantiation(var.name, type_args)
                                         for var in self._restore_target_vars]
        # 等待语句的文本按实例化后的监听器表重建（见ListenerWaitStmt与开发
        # 疑问记录257二.2）：模板上生成的文本按占位类型/模板临时量名渲染，
        # 源或目标元组类型含泛型参数的逐成员转换在模板上无从建立，实例只能
        # 沿用"直接赋值"的旧文本（值会按错误的布局重解释）。本块的
        # _wait_stmts记录它创建的全部等待对象（含插进嵌套块与退出路径的），
        # 实例化后这些对象即实例语句树里的那些（ListenerWaitStmt.instantiation
        # 返回自身），把它们的归属改为本实例并重算文本。
        new_stmt._wait_stmts = list(self._wait_stmts)
        for wait_stmt in new_stmt._wait_stmts:
            wait_stmt._wait_owner = new_stmt
        # 清理路径/循环回跳的文本字典同样按实例化后的表重建：文本在模板
        # finish时生成，引用了模板的返回元组临时量名与占位类型
        new_stmt._cleanup_wait_texts = {}
        new_stmt._no_restore_wait_texts = {}
        for listener in dict.fromkeys(new_stmt._block_listeners):
            new_stmt._cleanup_wait_texts[listener] = new_stmt._cleanup_wait_text(
                listener,
                new_stmt._listener_restores.get(listener, []),
                new_stmt._listener_releases.get(listener, []),
                new_stmt._listener_success_restores.get(listener, []))
            new_stmt._no_restore_wait_texts[listener] = new_stmt._cleanup_wait_text(
                listener, [], [], [])
        for wait_stmt in new_stmt._wait_stmts:
            wait_stmt.refresh_text()
        return new_stmt

    def substitute(self, const_vars: dict[VariableName, Expression]) -> "Statement":
        for i, stmt in enumerate(self._stmt):
            self._stmt[i] = stmt.substitute(const_vars)
        return self

    @property
    def is_finished(self) -> bool:
        return self._is_finished

    @property
    def new_listeners(self) -> dict[VariableName, str]:
        return {}

    @property
    def new_variables(self) -> set[VariableName]:
        return set(self._new_variables)

    @property
    def new_variables_ordered(self) -> list[VariableName]:
        """按声明顺序获取本块新增的变量。

        用于生成函数级清理代码（释放顺序不确定会使同一源码在不同编译进程下
        生成不同的输出，见.ai_changes/0.1/115）。
        """
        return list(self._new_variables)

    def optimize(self, c_part_texts: Optional[list[str]] = None) -> "BlockStmt":
        const_vars: dict[VariableName, Expression] = {}
        # 只有本块内定义的变量才允许折叠掉赋值语句：常量表随本块结束而丢弃，
        # 折叠本块外变量的赋值会使其被静默丢弃（见.ai_changes/0.1/104）。
        # 模块级（全局）变量同样不允许折叠：其赋值是对模块存储的写入，
        # 折叠掉语句会使全局变量保持未初始化（见.ai_changes/0.1/167）。
        # 对象成员（this.X = ...）同样不允许：对象可能在本块之外被读取，
        # 折叠掉赋值语句会使成员保持未初始化（见.ai_changes/0.1/193。
        # 实测构造函数中的`this.value = 7;`被删除，构造出的对象成员为0）
        # 被闭包捕获的变量同样不允许折叠：闭包体是独立语句块，其读取不经由本块
        # 的常量表，折叠掉声明/赋值会使闭包体引用未声明的变量（见.ai_changes/0.1/195）
        # 被用户cpart文本提到过的变量同样不允许：cpart是用户手写的C文本，编译器
        # 插不进任何替代，折叠掉声明会使cpart引用到未声明的标识符
        # （见.ai_changes/0.1/210二.5与_mentioned_in_c_part）
        texts: list[str] = c_part_texts if c_part_texts is not None else []
        foldable: set[VariableName] = set(
            filter(lambda var: var not in self._outer_variables and not var.is_global and not var.is_member
                               and not self._symbol_table.is_captured(var)
                               and not _mentioned_in_c_part(var, texts),
                   self._inner_variables))
        for i, stmt in enumerate(self._stmt):
            stmt = stmt.substitute(const_vars)
            if isinstance(stmt, (AssignStmt, DeclStmt)):
                # 限定可折叠变量的集合：本块外可见的变量（外层变量、模块级变量、
                # 对象成员、被闭包捕获者）不删除赋值/声明语句
                stmt = stmt.optimize(foldable)
            elif isinstance(stmt, (BlockStmt, CondStmt, CatchStmt, FinallyStmt, TryStmt)):
                # 嵌套块与"体内含块"的语句要拿到同一批cpart文本：cpart块可能位于
                # 别的块、分支体或try/catch/finally体里（见.ai_changes/0.1/211五）
                stmt = stmt.optimize(texts)
            else:
                stmt = stmt.optimize()
            const_vars = stmt.update_const_vars(const_vars)
            self._stmt[i] = stmt
        return self

    @property
    def outer_text(self) -> Optional[str]:
        # 收集子语句文本须用字节码循环而非map/filter：经C层的回调在递归下降路径上占着C栈帧（见.ai_changes/0.1/213）
        texts: list[str] = []
        for stmt in self._stmt:
            text: Optional[str] = stmt.outer_text
            if text is not None:
                texts.append(text)
        result: str = "\n\n".join(texts)
        if self._is_closure and self._closure_struct_def != "":
            # 捕获结构体定义输出到模块级，供外层函数与闭包体共同使用
            result = self._closure_struct_def + "\n\n" + result if result != "" else self._closure_struct_def
        return result if result != "" else None

    def remove_mark(self) -> None:
        super().remove_mark()
        for stmt in self._stmt:
            stmt.remove_mark()

    def set_as_closure(self, closure_name: str, args: list[VariableName],
                       rets: Optional[list[VariableName]] = None) -> None:
        """将当前语句块设置为闭包，生成捕获结构体代码。

        体构建完成时才调用（Closure.set_definition）：此时可以检查体内是否写了
        外层函数的局部变量——捕获量只读（见手册"cpart里的返回槽与闭包捕获量"），
        一个函数不应直接写另一个函数的局部变量。已赋值的捕获量由变量状态表
        在构建时按"重复赋值"报出；外层**只声明、尚未赋值**的变量（闭包定义在
        其初始化之前）原先记录在_outer_declared_writes里、这里报出，而不是把
        一个裸C名写进闭包体、直到C阶段才报`use of undeclared identifier`
        （.ai_changes/0.1/250的【可能存在的新问题】）。

        args/rets是本闭包自己的形参与返回值槽位（C层都是本函数的形参），
        写在它们上面的"外层声明"记录属于本函数，不算写别人的局部变量。
        """
        own: set[VariableName] = set(args)
        if rets is not None:
            own |= set(rets)
        for var, src_info in self._outer_declared_writes:
            # 外层全局变量可写（模块级存储不属于某个函数的局部量）；本闭包
            # 自己的形参/返回值槽位与体内声明的局部量同样可写。
            if var.is_global or var in own or var in self._own_declared_variables:
                continue
            raise CompilerException(_closure_readonly_message(var), src_info)
        self._is_closure = True
        self._closure_name = closure_name
        self._used_outer_variables = [v for v in self._used_outer_variables if v not in args]
        # 被捕获的外层变量不参与外层块的常量折叠：闭包体是独立语句块，对捕获
        # 变量的读取不经由外层块的常量表，折叠掉其声明/赋值语句会使闭包体引用
        # 未声明的变量（见.ai_changes/0.1/195）
        for var in self._used_outer_variables:
            self._symbol_table.mark_captured(var)
        self._rebuild_closure_texts()
        if self._closure_init_stmt is None:
            self._closure_init_stmt = CStmt(self._src_info, self._symbol_table, self._var_states)
            # 编译器为闭包捕获结构体生成的初始化语句（见_GENERATED_STMT_TYPES）
            self._closure_init_stmt._is_generated = True
            self._stmt.insert(0, self._closure_init_stmt)
        self._closure_init_stmt.set_text(self._closure_convert_text)

    def _rebuild_closure_texts(self) -> None:
        """按捕获变量的当前类型重新生成捕获结构体的定义与成员赋值文本。

        捕获变量的类型可能是外层泛型函数的泛型参数（如`auto f = sq() -> (T[] r)
        { r = local; };`捕获T[]型的local）：结构体定义与闭包体内的成员转换都要
        用到这些类型的C名，而set_as_closure在解析期调用（彼时类型还是占位符），
        故实例化时按具体类型重新生成（BlockStmt.rebuild_for_instantiation，
        见.ai_changes/0.1/194）。
        """
        struct_name: str = f"struct {self._closure_name}$Capture"
        # 类型仍是泛型参数的捕获变量跳过：它的C类型名此时不可得（GenericArgument的
        # c_calling_name抛"Generic argument is not instantiated."），而模板体并不
        # 生成C；实例化会先把_used_outer_variables的类型换成具体类型，再重建本段
        # 文本（见rebuild_for_instantiation），故那时成员齐全、与下面的分配/释放
        # 文本自洽（见.ai_changes/0.1/221二.2）
        used_outer_variables_decl: list[str] = list(
            map(lambda x: f"\t{x.type_name_pair_calling};",
                filter(lambda x: type_is_fully_concrete(x.type), self._used_outer_variables)))
        # 捕获结构体的定义输出到模块级（外层函数分配捕获结构体时同样需要它），
        # 闭包体内仅做成员转换；捕获结构体的析构函数与其定义一同输出
        self._closure_struct_def = "\n".join([
            f"{struct_name} {{",
            "\n".join(used_outer_variables_decl),
            "};",
            self._closure_capture_del_text
        ])
        # 分配走运行库的viola$malloc：分配失败时报错后崩溃（见.ai_changes/0.1/206），
        # 不再是"不判NULL、随后按空指针写成员"
        struct_alloc: str = \
            f"{struct_name} *{self._closure_name}$$capture = ({struct_name} *)viola$malloc(sizeof({struct_name}));"
        # 捕获对象成员时retain：捕获结构体自此持有一个引用，闭包因而比被捕获的
        # 局部变量活得更久时不致访问已释放的对象（对象随闭包的释放而释放，
        # 见_closure_capture_del_text；原实现不计数，见.ai_changes/0.1/195）
        used_outer_variables_set: list[str] = []
        for x in self._used_outer_variables:
            used_outer_variables_set.append(f"{self._closure_name}$$capture->{x.name} = {x.name};")
            if x.is_object and not x.is_unsafe_managed:
                used_outer_variables_set.append(retain_text(
                    f"{self._closure_name}$$capture->{x.name}"))
        self._closure_struct_setting_code = struct_alloc + "\n" + "\n".join(used_outer_variables_set)

    @property
    def capture_del_name(self) -> str:
        """获取捕获结构体析构函数的C名。

        名字含各捕获变量的类型名：本闭包的捕获结构体按捕获变量的类型生成，
        泛型函数体内实例化后各实例的类型不同（见rebuild_for_instantiation），
        名字必须随之不同，否则同一模块中的多个实例会定义同名函数。
        无捕获变量时不需要类型后缀（各实例的捕获结构体形状相同）。
        """
        suffix: str = "$".join(sanitize_c_identifier(v.type.name) for v in self._used_outer_variables)
        return f"{self._closure_name}$capture$del" + (f"${suffix}" if suffix != "" else "")

    @property
    def _closure_capture_del_text(self) -> str:
        """获取捕获结构体的析构函数文本。

        Function结构体的$captureDel指向本函数：引用计数归零时由
        viola$lang$function$__del__调用，释放捕获的对象成员并free捕获结构体
        自身（原实现只free Function结构体，二者都不释放，见.ai_changes/0.1/195）。
        成员类型可能是泛型参数，故本文本在实例化时随捕获结构体一同重建
        （见rebuild_for_instantiation）。
        """
        del_name: str = self.capture_del_name
        member_releases: list[str] = []
        for x in self._used_outer_variables:
            if not x.is_object or x.is_unsafe_managed:
                continue
            if not type_is_fully_concrete(x.type):
                # 捕获变量的类型仍是泛型参数（如T[]）：析构函数名含元素类型名，
                # 此刻拼不出来。实例化时本段文本会随捕获结构体一同重建
                # （见rebuild_for_instantiation），届时类型已是具体类型
                continue
            member_releases.append("\n".join([
                f"\tif ($$p->{x.name} && {REFCOUNT_DEC_FUNC}(&$$p->{x.name}->$refCount) == 0) {{",
                f"\t\t{destructor_name(x.type)}($$p->{x.name}, listener);",
                "\t}"
            ]))
        return "\n".join([
            f"static void {del_name}(void *$$capture, {LISTENER_T} *listener) {{",
            f"\tstruct {self._closure_name}$Capture *$$p = (struct {self._closure_name}$Capture *)$$capture;",
            "\tif ($$p == NULL) { return; }",
            *member_releases,
            "\tfree($$p);",
            "}"
        ])

    @property
    def _closure_convert_text(self) -> str:
        """获取闭包体内把捕获结构体成员转换到局部变量的文本。"""
        struct_name: str = f"struct {self._closure_name}$Capture"
        # 与_closure_struct_def同一过滤（见其说明）：类型仍是泛型参数的成员此时
        # 不在结构体里，转换文本必须一并跳过，否则生成的C引用不存在的成员
        used_outer_variables_convert: list[str] = list(
            map(lambda x: f"{x.type_name_pair_calling} = $$captureStructPtr->{x.name};",
                filter(lambda x: type_is_fully_concrete(x.type), self._used_outer_variables)))
        return "\n".join([
            f"{struct_name} *$$captureStructPtr = ({struct_name} *)$$capture;",
            "\n".join(used_outer_variables_convert)
        ])

    def rebuild_for_instantiation(self, type_args: dict[GenericArgument, TypeName]) -> None:
        """按实例化后的类型重建捕获结构体的文本（见_rebuild_closure_texts）。

        捕获变量的类型对象要一并实例化：_used_outer_variables原先只被浅拷贝到
        实例化副本，其类型仍是占位类型。
        """
        if not self._is_closure:
            return
        self._used_outer_variables = [v.instantiation(v.name, type_args)
                                      for v in self._used_outer_variables]
        self._rebuild_closure_texts()
        if self._closure_init_stmt is None:
            return
        # 初始化语句各实例一份：CStmt.instantiation返回自身（共享同一对象），
        # 沿用共享对象会使后一个实例的文本覆盖前一个实例（捕获变量的类型不同）
        new_init = CStmt(self._src_info, self._symbol_table, self._var_states)
        # 编译器为闭包捕获结构体生成的初始化语句（见_GENERATED_STMT_TYPES）
        new_init._is_generated = True
        new_init.set_text(self._closure_convert_text)
        for i, stmt in enumerate(self._stmt):
            if stmt is self._closure_init_stmt:
                self._stmt[i] = new_init
                break
        self._closure_init_stmt = new_init

    def set_as_const_def(self) -> None:
        self._is_const_def = True
        for stmt in self._stmt:
            stmt.set_as_const_def()

    @property
    def variables_states(self) -> dict[VariableName, VariableState]:
        result: dict[VariableName, VariableState] = {}
        for stmt in self._stmt:
            result.update(stmt.variables_states)
        if self._declarations_nested:
            # 本块声明对外层不可见：其赋值状态不得并入外层（见_declarations_nested）。
            # 模块级（全局）变量除外——其存储属于模块，本块的声明只是引用它
            for var in self.declared_variables:
                if not var.is_global:
                    result.pop(var, None)
        return result

    @property
    def _declaration_variables(self) -> dict[str, VariableName]:
        """获取本块收集到的声明文本可能涉及的变量（C名 -> 变量）。

        供_ensure_initialized_declarations把声明补成带初值的规范写法。来源取本块
        直接掌握的变量（本块释放过的变量、监听器返回值复制的目标变量）、各语句
        声明或新建的变量、各语句的调用结果临时变量，以及交给本块的提升状态；
        遗漏只会使个别声明保持原样（不做文本猜测），不会误改。
        """
        result: dict[str, VariableName] = {}
        for var in self._released_vars:
            result[var.name] = var
        for var in self._restore_target_vars:
            result.setdefault(var.name, var)
        if self._temp_hoist is not None:
            for var in self._temp_hoist.variables:
                result.setdefault(var.name, var)
        for stmt in self._stmt:
            # 按new_variables_ordered取而非new_variables：优化期合并语句的容器
            # （_StmtList）不实现后者，直接取会抛出编译器内部错误（见.ai_changes/0.1/115）
            for var in stmt.new_variables_ordered:
                result.setdefault(var.name, var)
            for var in stmt.declared_variables:
                result.setdefault(var.name, var)
            value: Optional[Expression] = stmt.value_expression
            if value is not None:
                for var in value.declared_temporaries:
                    result.setdefault(var.name, var)
        return result

    @property
    def _inner_text(self) -> str:
        head_texts: list[str] = []
        for stmt in self._stmt:
            text: Optional[str] = stmt.head_text
            if text is not None and text != "":
                head_texts.append(text)
        # 去重：嵌套表达式可能重复输出相同的临时变量声明
        seen: set[str] = set()
        deduped: list[str] = []
        for head in head_texts:
            for line in head.split("\n"):
                stripped = line.strip()
                if stripped == "" or stripped in seen:
                    continue
                seen.add(stripped)
                deduped.append(line)
        # 声明一律补上初值：本块的释放逻辑按`if (var)`判断变量是否持有对象
        # （见_release_variable），声明不带初值时异常路径会解引用垃圾值
        # （见_ensure_initialized_declarations与.ai_changes/0.1/204五）
        deduped = _ensure_initialized_declarations(deduped, self._declaration_variables)
        if self._temp_hoist is not None and self._declarations_nested:
            # 本块是引入C作用域的嵌套块：块内临时变量的C声明在此处输出的话，
            # 函数末尾的统一释放引用不到它们，尾递归函数的循环回跳又会跳过本块
            # 末尾的释放（见TempHoistContext与.ai_changes/0.1/197一.3）。故把声明
            # 交给函数体作用域输出，本块不再声明（两处都声明会让内层遮蔽外层，
            # 内层释放置空的是内层变量，外层留下悬空指针）。
            # 本块监听器"返回值复制"的目标变量同样要提升：复制由循环回跳清理
            # 输出，目标变量须在函数体作用域可见（见.ai_changes/0.1/199一.6）
            hoist_names: set[str] = {var.name for var in self._released_vars}
            hoist_names |= {var.name for var in self._restore_target_vars}
            hoisted, local = _split_hoistable_declarations(deduped, hoist_names)
            hoisted_names: set[str] = set(map(_declared_name, hoisted))
            self._temp_hoist.head_texts.extend(hoisted)
            # 提升的声明在循环回跳清理处可见（见loop_listener_wait_texts）
            self._temp_hoist.visible_names |= hoisted_names
            deduped = local
            for var in self._released_vars:
                # 声明被提升的变量同时并入函数级统一释放：其释放文本已按变量生成
                # （见_release_variable），无法从声明文本反推
                if var.name in hoisted_names and var not in self._temp_hoist.variables:
                    self._temp_hoist.variables.append(var)
        elif self._temp_hoist is not None:
            # 本块既不引入C作用域也不承担嵌套声明（函数体容器块、编译器生成的
            # 语句包裹块）：块内临时变量的声明就地输出在函数体中间，其前面的
            # 语句一旦发生异常跳转（`if ($$exc) goto $$N;`，N是本块或其后某块的
            # 清理标签），跳转就跃过这些声明与初值，而函数退出处的统一释放仍
            # 引用它们——读到未初始化的栈值是C层未定义行为（clang的
            # -Wsometimes-uninitialized据此告警，见.ai_changes/0.1/209）。
            # 故把`$$`前缀的临时量提升到函数头：那里的初值先于一切跳转执行
            # （见SqDef._source的hoisted_head_text）。本块声明的用户变量不提升：
            # 它们与本块同处一个C作用域、函数级清理本就引用得到（见
            # body_statements的展开），提升只会扩大生成代码的变化面。
            # 初值非恒定的声明同样不提升（见_is_constant_initializer_declaration）
            declaration_variables: dict[str, VariableName] = self._declaration_variables
            hoisted: list[str] = []
            local: list[str] = []
            for line in deduped:
                if _declared_name(line).startswith("$$") \
                        and _is_constant_initializer_declaration(line):
                    hoisted.append(_with_defined_initializer(line, declaration_variables))
                else:
                    local.append(line)
            self._temp_hoist.head_texts.extend(hoisted)
            # 提升的声明在循环回跳清理处可见（见loop_listener_wait_texts）
            self._temp_hoist.visible_names |= set(map(_declared_name, hoisted))
            deduped = local
        # 各语句渲染时把"调用结果临时变量的释放文本"填入本次渲染共享的缓冲区，
        # 块末的清理路径语句据此复用同一批释放（见Statement.text与
        # CleanupTempReleaseStmt）。缓冲区每次渲染重建：内容只反映本次渲染
        # 输出的变量集合。
        buffer: list[str] = []
        stmts_text: list[str] = []
        for stmt in self._stmt:
            stmt._temp_release_buffer = buffer
            stmts_text.append(stmt.text)
        return "\n".join(deduped + list(filter(lambda x: x != "", stmts_text)))

    def _validate_conditional_mode(self, stmt: Statement) -> None:
        if self._processing_mode != _ProcessingMode.CONDITIONAL:
            raise CompilerException(
                "Elif statement and else statement should be after an if statement.", stmt.src_info
            )
        if isinstance(stmt, CondStmt) and stmt.cond_kw == _CondKw.ELSE:
            self._processing_mode = _ProcessingMode.NORMAL
        elif not isinstance(stmt, CondStmt):
            self._processing_mode = _ProcessingMode.NORMAL
            return
        # noinspection PyTypeChecker
        if_stmt: IfStmt = self._stmt[-1]
        if_stmt.add_branch(stmt)
        # 分支体读取的变量补进本块的输入集合（与try子句同一口径）：IfStmt加入
        # 本块时elif/else分支尚未挂上，那时`_input_variables |= stmt.input_variables`
        # 只含if体与条件；漏掉分支体的读取会使外层（fn依赖排序、try体的
        # used_variables、模块级等待定位）看不到这些使用（见.ai_changes/0.1/252五·A1，
        # 探针agExpl252A/b17_fn_elif_success、m13_mod_try_if_else）
        self._input_variables |= stmt.input_variables
        self._input_variables -= self._inner_variables.keys()
        self._input_variables -= set(
            k for k, v in self._outer_variables.items() if v == VariableState.ASSIGNED)
        # 分支里的异步变量使用同样推迟到if链组装完成后再落位（见
        # _place_pending_listener_waits对IfStmt的推迟登记）
        if len(self._listeners) > 0:
            for var in list(self._listeners.keys()):
                if var in stmt.input_variables:
                    self._register_deferred_listener_wait(var, if_stmt)
        if stmt.cond_kw == _CondKw.ELSE:
            # else是if链的最后一条分支：至此组装完成，落位挂起的等待
            self._finalize_deferred_listener_waits()

    def _validate_try_catch_mode(self, stmt: Statement) -> None:
        # 子句只能依附到**紧邻的**TryStmt上（.ai_changes/0.1/261五·D1）：原先只看
        # `_processing_mode == TRY_CATCH`就取`self._stmt[-1]`，而普通语句不会把
        # 该模式复位——`try{}catch{}`之后的`print(...)`留在TRY_CATCH模式里，其后的
        # 散落`catch`/`finally`把OpStmt当成TryStmt，以AttributeError（Python回溯）
        # 崩在编译器里。现在按"最后一条语句确实是TryStmt"判定，散落子句得到与
        # 开头位置相同的定向报错。
        try_stmt: Optional[Statement] = self._stmt[-1] if len(self._stmt) > 0 else None
        if self._processing_mode != _ProcessingMode.TRY_CATCH or not isinstance(try_stmt, TryStmt):
            raise CompilerException(
                "Except statement and finally statement should be after a try statement.", stmt.src_info
            )
        if isinstance(stmt, CatchStmt):
            try_stmt.add_except_stmt(stmt)
        elif isinstance(stmt, FinallyStmt):
            try_stmt.set_finally_stmt(stmt)
            self._processing_mode = _ProcessingMode.NORMAL
        else:
            self._processing_mode = _ProcessingMode.NORMAL


def _call_may_throw(call: CallOp) -> bool:
    """保守判断一个同步调用是否可能把语言异常写入当前listener。

    FunctionName的公开签名目前不区分fn/sq，也没有throws注解。definition.SqDef
    在完成本模块的函数体后会给其声明对象附上仅供本趟编译使用的
    ``_viola_may_throw`` 结论；未知（导入函数、前向定义、函数值、虚方法、泛型
    实例等）一律按可能抛出处理，避免因为缺少类型效果信息而吞异常。

    这是对异常传播的保守近似，不是throws类型系统：cpart任意写listener的行为、
    以及尚未枚举到的非调用形式运行期上报不由本判据完整分析。
    """
    if getattr(call, "_is_async", False):
        # async任务的异常在等待点传播；异步调用本身只入队。实参中的同步调用仍由
        # 下方的表达式遍历单独检查，等待点继续使用既有listener等待逻辑。
        return False
    method: Optional[MethodName] = getattr(call, "_method", None)
    if method is not None:
        # 非静态接收者的空值检查本身可抛异常；虚方法的实际类还可能重写本方法。
        if not method.is_static or method.is_virtual:
            return True
    target: Optional[FunctionName] = getattr(call, "_func", None)
    if target is None:
        # 闭包/函数值/可调用对象及尚未解析的callee都没有可证明的本地函数体。
        return True
    if target.is_native or target.is_c_part_body:
        return True
    return getattr(target, "_viola_may_throw", None) is not False


def statement_may_throw(root: Statement) -> bool:
    """判断语句树中是否含可能传播异常的同步调用或显式throw。

    遍历只跟随Statement/Expression及它们的容器，不跟随parent、符号表或变量状态
    表：这些反向引用会形成整棵编译单元的环，也不是表达式求值路径的一部分。
    FnBlockStmt的原始语句集合同样会被遍历，使按需排序前的异常效果不会漏掉。
    """
    pending: list[object] = [root]
    seen: set[int] = set()
    while pending:
        item: object = pending.pop()
        if id(item) in seen:
            continue
        seen.add(id(item))
        if isinstance(item, ThrowStmt):
            return True
        if isinstance(item, ListenerWaitStmt):
            # Retained async calls publish task failures at their wait point, not enqueue.
            return True
        if isinstance(item, CastOp):
            # CastOp may emit a runtime type/float-to-int check and a generated throw.
            return True
        if isinstance(item, AttrOp):
            # Instance-field reads include a generated null-value check for nullable
            # object receivers; conservatively retain the containing statement.
            return True
        if isinstance(item, (DivOp, ModOp)):
            # Only integer / and % use the checked runtime helper; float division keeps
            # the existing inf/nan behavior. Operator-overload calls are checked below.
            int_div_type = getattr(item, "_int_div_type", None)
            if callable(int_div_type) and int_div_type() is not None:
                return True
        if isinstance(item, CallOp) and _call_may_throw(item):
            return True
        if isinstance(item, (Statement, Expression)):
            for attr_name, value in vars(item).items():
                if attr_name in ("_parent_item", "_symbol_table", "_var_states"):
                    continue
                if isinstance(value, (Statement, Expression)):
                    pending.append(value)
                elif isinstance(value, dict):
                    pending.extend(
                        child for child in value.values()
                        if isinstance(child, (Statement, Expression)))
                elif isinstance(value, (list, tuple, set, frozenset)):
                    pending.extend(
                        child for child in value
                        if isinstance(child, (Statement, Expression)))
        elif isinstance(item, dict):
            pending.extend(
                child for child in item.values()
                if isinstance(child, (Statement, Expression)))
        elif isinstance(item, (list, tuple, set, frozenset)):
            pending.extend(
                child for child in item
                if isinstance(child, (Statement, Expression)))
    return False


def _inside_fn_finally(block: "FnBlockStmt") -> bool:
    """判断fn的当前块是否属于finally体，且未跨入嵌套函数/闭包定义。

    finally是清理路径，而不是一般的“按需计算”分支：所属try一旦被依赖图保留，
    finally中的每条语句都必须参与执行。沿编译项父链向上找FinallyStmt；遇到另一
    个函数定义的函数体边界就停止，避免把finally里定义的闭包体误当成清理代码。
    """
    current: Optional[CompilingItem] = block.parent_item
    seen: set[int] = set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, FinallyStmt):
            return True
        # 函数定义（包括闭包）的_body是一个独立作用域，不能穿过它继承外层finally。
        if isinstance(getattr(current, "_body", None), BlockStmt):
            return False
        current = current.parent_item
    return False


class FnBlockStmt(BlockStmt):
    """函数体语句块，支持变量依赖排序和条件语句缓冲。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable,
                 introduces_c_scope: bool = False, declarations_nested: bool = False) -> None:
        """
        初始化函数体语句块。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param var_states: 变量状态表。
        :param introduces_c_scope: 见BlockStmt的同名参数。
        :param declarations_nested: 见BlockStmt的同名参数。
        """
        super().__init__(src_info, symbol_table, var_states, introduces_c_scope, declarations_nested)
        self._stmt_set: set[Statement] = set()
        self._variable_dependencies: dict[VariableName, Statement] = {}
        # 变量名 -> 首次引入该变量的语句（即声明语句）。声明与赋值在fn函数体里是
        # 两条语句（`uint32 t2;`与`t2 = k + 1;`）：C层的声明由前者输出（后者按
        # 变量状态表已是"已声明"，只输出赋值），而_variable_dependencies登记的是
        # **最后**一条引入该变量的语句（后者），故依赖排序只排入赋值、声明整条
        # 消失，生成的C引用未声明的标识符（见.ai_changes/0.1/207五.1）
        self._variable_declarations: dict[VariableName, Statement] = {}
        # 源顺序的变量状态检查（见_check_source_variable_states）：fn体的语句在
        # finish里按依赖排序后只保留返回值依赖与可能异常效果所需的那一批，被丢弃的语句
        # 不再经过BlockStmt的状态检查——同一条语句在sq里报"Variable v is
        # already assigned."，在fn里却连警告都没有，且依赖表每个变量只记最后
        # 一条写入，最早那条if整条被丢掉、运行期静默得到零值（探针
        # agExpl253C/s08b_fnshape）。故在收集阶段（add_stmt）按源顺序另做一遍
        # 与BlockStmt相同的检查，状态表独立于排序用的_inner_variables。
        self._source_check_inner: dict[VariableName, VariableState] = {}
        self._cond_stmt_buffer: list[Statement] = []
        # try语句 -> 其catch/finally子句（按加入顺序，见add_stmt）：依赖排序要
        # 把这些子句紧跟各自的try输出（见_sort_stmt与.ai_changes/0.1/237五）
        self._try_clauses: dict[Statement, list[Statement]] = {}
        # 最近加入、尚未收齐子句的try语句（非try/子句的语句到达时清空）
        self._pending_try_stmt: Optional[Statement] = None
        # 本函数体的尾递归检测要用的本函数C名（见enable_tail_recursive）。
        # 为None表示不检测（非fn函数体、多返回值、原生函数等）
        self._tail_recursive_func: Optional[str] = None

    def add_stmt(self, stmt: Statement) -> None:
        """向函数体中添加一条语句，处理条件分支缓冲和变量依赖。"""
        if isinstance(stmt, ReturnStmt):
            # fn函数按需执行，求出所有返回值后自动退出，不允许return
            raise CompilerException("fn functions can not use the return statement.", stmt.src_info)
        if isinstance(stmt, ThrowStmt):
            # fn函数按需执行，不允许抛出异常（throw会被依赖排序丢弃，见.ai_changes/0.1/105）
            raise CompilerException("fn functions can not use the throw statement.", stmt.src_info)
        # fn函数体里不允许写unsafe成员（见.ai_changes/0.1/245二.2的答复"fn不应当
        # 允许对unsafe成员赋值"与_unsafe_member_write_target）：这类写入在按需
        # 执行的fn体里没有确定的执行时点（244轮它甚至被整条丢弃），要写入就写成
        # sq方法。复合语句（if/try体等）在此按各自的FnBlockStmt单独检查，
        # 报错位置落在写入那一句上
        _unsafe_member_write_report(stmt)
        if isinstance(stmt, CondStmt):
            if stmt.cond_kw in (_CondKw.ELIF, _CondKw.ELSE):
                if len(self._cond_stmt_buffer) == 0:
                    raise CompilerException(
                        "Elif statement and else statement should be after an if statement or elif statement.",
                        stmt.src_info)
                last_stmt = self._cond_stmt_buffer[-1]
                if not isinstance(last_stmt, CondStmt):
                    raise CompilerException(
                        "Elif statement and else statement should be after an if statement or elif statement.",
                        stmt.src_info)
                if last_stmt.cond_kw == _CondKw.ELSE:
                    raise CompilerException(
                        "Elif statement and else statement should be after an if statement or elif statement.",
                        stmt.src_info)
                self._cond_stmt_buffer.append(stmt)
            else:
                if len(self._cond_stmt_buffer) > 0:
                    # 包装块的位置取**首条分支**的位置：分支在之后的非if语句到达时
                    # 才被包装，沿用触发语句的位置会把块级诊断（源顺序变量状态检查，
                    # 见_check_source_variable_states）指到下一句上
                    new_stmt = BlockStmt(self._cond_stmt_buffer[0].src_info,
                                         self._symbol_table, self._var_states)
                    for buffer_stmt in self._cond_stmt_buffer:
                        new_stmt.add_stmt(buffer_stmt)
                    new_stmt.finish()
                    self._cond_stmt_buffer.clear()
                    self.add_stmt(new_stmt)
                self._cond_stmt_buffer.append(stmt)
            return
        if len(self._cond_stmt_buffer) > 0:
            new_stmt = BlockStmt(self._cond_stmt_buffer[0].src_info, self._symbol_table, self._var_states)
            for buffer_stmt in self._cond_stmt_buffer:
                new_stmt.add_stmt(buffer_stmt)
            new_stmt.finish()
            self._cond_stmt_buffer.clear()
            self.add_stmt(new_stmt)
        if isinstance(stmt, CStmt) and not self.introduces_c_scope:
            # cpart块原先在此与普通语句一样被丢弃（只给出一条"没有返回值"的
            # 警告）：fn函数体按依赖排序、只输出返回值计算所需的语句，裸C代码
            # 没有可据以排序的输入/输出变量，也没有确定的执行次数，故给出明确
            # 的报错而不是静默丢弃（原先的警告文本描述的是另一回事）。
            #
            # 例外：源码里的裸块语句`{ ... }`由前端输出为`do { ... } while(0);`
            # 的两段CStmt文本（见global_parser._parse_block_stmt的new_scope路径），
            # 它们加在**引入C作用域的块**（introduces_c_scope为真）上；而fn函数体内
            # 的块同样由FnBlockStmt承载（见compiler_vm.__make_stmt_block），故这两段
            # 文本会到达这里，被误判为"fn函数体里的cpart"而使fn函数体内的裸块
            # 无法使用（块内声明的局部变量因此无法参与返回值，见.ai_changes/0.1/204五）。
            # 用"所在块是否引入C作用域"区分：真正的cpart语句挂在函数体块（或分支体）
            # 上，它们都不引入C作用域。
            raise CompilerException(
                "The cpart statement can not be used in an fn function. Try to use \"sq\" for instead.",
                stmt.src_info)
        if isinstance(stmt, OpStmt | ReturnStmt):
            if _is_empty_op_stmt(stmt):
                # 空语句（源码里单独一个`;`，以及编译器为某些声明补出的空操作
                # 语句）：它没有任何副作用，丢弃它不产生任何代价，故不给告警。
                # 这条判据原先只按语句类别判断，于是闭包声明语句（`auto f = sq(...)
                # {...};`）后面跟着的那条空操作语句也报"调用及其副作用被丢弃"，
                # 用户看到的是指向自己那行闭包代码的**误报**（见.ai_changes/0.1/217二.7）
                return
            if not (_inside_fn_finally(self) or statement_may_throw(stmt)):
                # 文本按"用户会看到什么后果"改写（见.ai_changes/0.1/214五）：原先的
                # "will be depreciated ... Try to use \"sq\" for instead"既用词有误
                # （depreciated≠丢弃），也没说清代价——语句被整条丢掉，其中的调用
                # 及其**副作用**都不会发生（本轮实测：fn函数体里"调用闭包并把结果
                # 丢掉"的语句整条消失，闭包体根本没被执行）。
                unreachable_warning(
                    "A call whose return value is not used is dropped in an fn function: fn bodies"
                    " output only the statements needed for their return values, so the call and its"
                    " side effects do not happen. Use \"sq\" if the call has side effects.",
                    stmt.src_info
                )
                return
            # fn依赖裁剪不能把异常流一并裁掉：一个返回值未使用的sq调用仍可能把异常
            # 传播到本函数的调用者，或触发同一try的catch/finally。最终是否保留由
            # _sort_stmt按异常依赖决定；finally体则是清理作用域，一旦其所属try被保留，
            # 体内语句都必须执行。
        # try的catch/finally子句随try一起排序（见_sort_stmt）：此处按加入顺序
        # 记录从属关系——子句在源码上紧跟其try（前端逐条发出），故最近一条尚未
        # 收齐子句的try就是它们的归属（见.ai_changes/0.1/237五）
        if isinstance(stmt, TryStmt):
            self._pending_try_stmt = stmt
        elif isinstance(stmt, (CatchStmt, FinallyStmt)):
            if self._pending_try_stmt is not None:
                self._try_clauses.setdefault(self._pending_try_stmt, []).append(stmt)
            if isinstance(stmt, FinallyStmt):
                # finally是try的最后一个子句
                self._pending_try_stmt = None
        else:
            self._pending_try_stmt = None
        self._check_source_variable_states(stmt)
        self._stmt_set.add(stmt)
        self._variable_dependencies.update(map(lambda var: (var, stmt), stmt.new_variables))
        for var in stmt.new_variables:
            # 首次引入该变量的语句即其声明语句（赋值语句的C文本不含声明，见
            # __init__里的说明），故用setdefault保留最先出现的那条
            self._variable_declarations.setdefault(var, stmt)

    def _check_source_variable_states(self, stmt: Statement) -> None:
        """按**源顺序**检查语句引入的变量状态（见.ai_changes/0.1/253二.12的答复）。

        与BlockStmt.add_stmt的检查同一判据、同一报错文本（声明/声明->"already
        declared"、赋值/赋值->"already assigned"），只是状态表独立
        （_source_check_inner）：fn体的语句之后还要在finish里按依赖排序经
        super().add_stmt重新加入一次，共用_inner_variables会把同一条语句判两次。

        为什么要另做一份：依赖排序只保留"返回值计算所需"的语句，_stmt_set里
        被丢弃的语句（每个变量只记**最后**一条写入）从不经过BlockStmt的检查，
        于是`double v; if(a){v=1;} if(b){v=2;}`在sq里报错、在fn里静默取零值
        （探针agExpl253C/s08b_fnshape）。检查放在add_stmt（收集阶段）而不是
        finish，是因为排序前才看得到全部源语句。

        catch/finally子句按BlockStmt的同一口径跳过：它们依附于try，不作为
        独立语句参与外层变量状态（见BlockStmt.add_stmt的_validate_try_catch_mode
        分支）。提前退出的条件分支（drop_out）同样跳过（return模式）。
        """
        if isinstance(stmt, (CatchStmt, FinallyStmt)):
            return
        if isinstance(stmt, CondStmt) and stmt._stmt is not None and stmt._stmt.drop_out:
            return
        inner: dict[VariableName, VariableState] = self._source_check_inner
        for k, v in stmt.variables_states.items():
            if k.name == "_":
                continue
            if k in inner:
                current_state: VariableState = inner[k]
                if current_state == VariableState.DECLARED and v == VariableState.DECLARED:
                    raise CompilerException(f"Variable {k.raw_name} is already declared.", stmt.src_info)
                if current_state == VariableState.DECLARED and v > VariableState.DECLARED:
                    inner[k] = v
                if current_state > VariableState.DECLARED:
                    raise CompilerException(f"Variable {k.raw_name} is already assigned.", stmt.src_info)
            elif k in self._outer_variables:
                outer_state: VariableState = self._outer_variables[k]
                if v == VariableState.DECLARED:
                    raise CompilerException(f"Variable {k.raw_name} is already declared.", stmt.src_info)
                if outer_state == VariableState.DECLARED and v > VariableState.DECLARED:
                    inner[k] = v
                if outer_state > VariableState.DECLARED:
                    raise CompilerException(f"Variable {k.raw_name} is already assigned.", stmt.src_info)
            else:
                inner[k] = v

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Statement":
        """实例化函数体，并按实例化后的语句重建排序用的两张表。

        _stmt_set与_variable_dependencies在构建期（add_stmt）登记的是**模板的**
        语句对象；基类的实例化只替换_stmt（与_release_stmt_list），不同步重建
        这两张表时_sort_stmt仍按模板的语句排序、输出的也是模板语句的文本——
        泛型函数体内对数组/类方法的调用因而残留占位类型的C名（如
        T$$array$length$_0，生成的C无法编译，见.ai_changes/0.1/200）。
        （sq函数的函数体是普通BlockStmt，不依赖这两张表，故不受影响。）
        """
        # noinspection PyTypeChecker
        result: "FnBlockStmt" = super().instantiation(type_args)
        result._stmt_set = set(result._stmt)
        result._variable_dependencies = {
            var: stmt for stmt in result._stmt for var in stmt.new_variables
        }
        # _variable_declarations与_variable_dependencies一样必须按实例化后的语句
        # 重建（登记的是语句对象，见本方法的说明）；声明取**最先**出现的那条，
        # 故不能用字典推导（它保留最后一条）
        result._variable_declarations = {}
        for stmt in result._stmt:
            for var in stmt.new_variables:
                result._variable_declarations.setdefault(var, stmt)
        return result

    def enable_tail_recursive(self, func_name: str) -> None:
        """登记本函数体要做尾递归检测（fn函数，见.ai_changes/0.1/209）。

        fn体的语句按依赖排序后渲染（见_sort_stmt），"尾调用是顺序执行体里最后
        一条语句"的判据不适用：排序后的实际渲染顺序只有本类知道，故不像sq那样
        在SqDef.finish里直接转换，而是在本类的finish里（排序之后）检测并转换
        （见_check_tail_recursive）。

        语句已排序时（泛型实例化后的再次登记，见SqDef._tail_recursive_after_
        instantiation）同时立即检测一次：模板体内的自递归调用解析到的是伪实例
        （C名带$pseudo后缀），与模板自身的C名不一致，模板上的检测一律不成立；
        实例化后的调用已按实参换成与实例同名的函数名，此时检测才能转换
        （见.ai_changes/0.1/209）。
        :param func_name: 本函数的C名。
        """
        self._tail_recursive_func = func_name
        self._check_tail_recursive()

    def _check_tail_recursive(self) -> None:
        """按排序后的实际渲染顺序检测并转换尾递归调用（见.ai_changes/0.1/209）。

        本方法与BlockStmt.check_tail_recursive的查找方式一致（从后向前跳过编译器
        生成的语句与return，只取最后一条实质语句），但判据是fn体的：

        **按实际渲染顺序，该自递归调用之后不再有任何本函数必须执行的语句。**

        即：从最后一条实质语句向内查找，走到自递归调用语句时，说明沿这条链各层
        所在块的块末、以及该调用所在分支之外的兄弟语句都不会再执行（依赖排序把
        它们排在调用之前，或它们本就与该调用无关）；此时把调用转成循环回跳不改变
        语义（调用的结果写回返回槽位，与本函数自身写回返回槽位一致，见
        _fn_tail_call_target_is_return）。先走到别的语句则说明其后仍有语句要执行
        ——那些语句要么依赖该调用的结果、要么给出别的返回值——故不优化，保持
        "按需执行"的现状；遇到无法判定的语句类型（如try/finally）同样不优化。

        检测一律在转换之前完成：check_tail_recursive会就地改写语句（见
        BlockStmt.check_tail_recursive），转换后再检测无法回退。
        """
        func_name: Optional[str] = self._tail_recursive_func
        if func_name is None or len(self._stmt) == 0:
            return
        if self._tail_recursive_mark is not None:
            # 已经转换过（泛型实例化后重复登记时可能走到这里）：转换不可重入
            return
        for i in range(len(self._stmt) - 1, -1, -1):
            if _is_generated_stmt(self._stmt[i]) or isinstance(self._stmt[i], ReturnStmt):
                continue
            owners: Optional[list[Statement]] = _fn_tail_call_owners(self._stmt[i], func_name)
            if owners is None or len(owners) == 0 or not all(map(_fn_tail_call_target_is_return, owners)):
                return
            self._stmt[i] = self._stmt[i].check_tail_recursive(func_name)
            self._tail_recursive_mark = self._stmt[i].tail_recursive_mark
            return

    def finish(self) -> None:
        """完成函数体的设置，进行语句排序和条件分支处理。"""
        if len(self._cond_stmt_buffer) > 0:
            new_stmt = BlockStmt(self._cond_stmt_buffer[0].src_info, self._symbol_table, self._var_states)
            for buffer_stmt in self._cond_stmt_buffer:
                new_stmt.add_stmt(buffer_stmt)
            new_stmt.finish()
            self._cond_stmt_buffer.clear()
            self.add_stmt(new_stmt)
        new_stmt_list: list[Statement] = self._sort_stmt()
        for stmt in new_stmt_list:
            super().add_stmt(stmt)
        # 尾递归检测在排序之后、块结构生成（super().finish）之前：与SqDef.finish
        # 里sq函数的检测时机一致（转换须先于本轮生成的等待/释放语句）
        self._check_tail_recursive()
        super().finish()

    def _sort_new_variables(self, stmt: Statement) -> set[VariableName]:
        """排序视角下语句引入的变量：try语句并入其catch/finally子句（见_sort_stmt）。

        try的子句在依赖排序时尚未依附到try上（依附发生在排序之后的加入遍历里，
        见BlockStmt._validate_try_catch_mode），故TryStmt.new_variables这时只含
        try体。只在子句里给返回值槽位赋值的try（如`try {...} catch {...} r = ...`）
        因而不会被认成根语句、整条try被丢弃（见.ai_changes/0.1/237五）。
        """
        result: set[VariableName] = set(stmt.new_variables)
        if isinstance(stmt, TryStmt):
            for clause in self._try_clauses.get(stmt, []):
                result |= clause.new_variables
        return result

    def _sort_stmt(self) -> list[Statement]:
        """按依赖顺序排列语句（fn按需执行，异常效果也是可观察依赖）。

        根语句为给返回值（外层变量表中状态为DECLARED的变量）赋值的语句，以及
        可能抛异常的语句；每个根语句读取的变量的定义语句递归地排在其前面。

        递归按used_variables（读取集合）而非input_variables（需要外部提供的
        变量）：input_variables要减去"外层已赋值的变量"，而条件语句的包装块
        （FnBlockStmt.add_stmt把if/elif/else捆成一个BlockStmt）正是在外层变量
        状态已是ASSIGNED之后建立的，块内读取的变量因此被整体减去——典型写法
        `string s = ...; if (s == ...) { r = 1; }` 中的s虽被条件读取，包装块的
        input_variables里却没有它，声明语句因而从不被排序输出，生成的C引用
        未声明的标识符（见.ai_changes/0.1/204五）。used_variables不含这层减法，
        依赖的生产者恰好是"本块内给该变量赋值/声明的语句"。
        """
        roots: list[Statement] = []
        keep_finally_body: bool = _inside_fn_finally(self)
        for stmt in self._stmt_set:
            if isinstance(stmt, (CatchStmt, FinallyStmt)):
                # catch/finally子句不是独立语句：它们依附于各自的try，随try
                # 一起输出（见下），不单独作为根
                continue
            new_vars: set[VariableName] = self._sort_new_variables(stmt)
            to_return_vars = list(filter(
                lambda v: v in self._outer_variables and self._outer_variables[v] == VariableState.DECLARED,
                new_vars))
            # 写入unsafe成员的语句在fn体里一律拒绝（见_unsafe_member_write_report
            # 与.ai_changes/0.1/245二.2）：本处是兜底——正常路径已在
            # FnBlockStmt.add_stmt报出同一错误（报错位置相同）
            _unsafe_member_write_report(stmt)
            # 异常是fn依赖图中的可观察结果：可能抛异常的调用必须保留，即便其
            # 返回值没有流入本函数的返回槽位。对try子句也检查从属catch/finally，
            # 因为它们在本阶段尚未挂入TryStmt对象（见_try_clauses）。
            has_exception_effect: bool = statement_may_throw(stmt)
            if isinstance(stmt, TryStmt):
                has_exception_effect = has_exception_effect or any(
                    statement_may_throw(clause) for clause in self._try_clauses.get(stmt, []))
            if keep_finally_body or len(to_return_vars) > 0 or has_exception_effect:
                roots.append(stmt)
        # 按源代码位置排序，保证输出确定
        roots.sort(key=lambda s: s.src_info.location_tuple)
        result: list[Statement] = []
        visited: set[Statement] = set()

        def visit_dependencies(stmt: Statement) -> None:
            """把stmt读取的变量的生产者（声明/赋值语句）先排入result（见walk）。"""
            for var in sorted(stmt.used_variables, key=lambda v: v.name):
                if var in self._outer_variables:
                    # 形参与返回值槽位由函数签名声明（C层是形参/局部槽位），
                    # 本块内对它们的赋值不参与依赖排序（既有语义）
                    continue
                decl: Optional[Statement] = self._declaration_of(var)
                if decl is not None:
                    walk(decl)
                dep: Optional[Statement] = self._variable_dependencies.get(var)
                if dep is not None:
                    walk(dep)

        def walk(stmt: Statement) -> None:
            if stmt in visited:
                return
            visited.add(stmt)
            visit_dependencies(stmt)
            # try的catch/finally子句紧跟try之后输出（见add_stmt的_try_clauses）：
            # 子句在加入时由块依附到try上（见BlockStmt._validate_try_catch_mode），
            # 排到别处会让try与子句之间插入其它语句——catch到达时self._stmt[-1]
            # 不是那个try，块在_validate_try_catch_mode里取错对象并以
            # "'DeclStmt' object has no attribute 'add_except_stmt'"崩掉
            # （见.ai_changes/0.1/237五）。子句体读取的变量的生产者**先于try**排入
            # （此时子句尚未依附到try上，TryStmt.used_variables看不到它们）：
            # 排在try与子句之间同样会拆散这一对（实测`int32 acc = ...; try { ... }
            # finally { ... acc ... }`里acc的声明落在try与finally之间）；
            # 排在try之前则满足"声明先于一切使用"。
            clauses: list[Statement] = self._try_clauses.get(stmt, [])
            for clause in clauses:
                if clause in visited:
                    continue
                visited.add(clause)
                visit_dependencies(clause)
            result.append(stmt)
            result.extend(clauses)

        for stmt in roots:
            walk(stmt)
        # 声明语句必须排在"首次涉及该变量"的语句之前：依赖排序可能先经其它
        # 路径排入赋值语句（`t2, a2 = f(...)`一次给两个变量赋值，而a2的声明
        # 只由`a = a2`这条根语句经used_variables引出），此时声明被排到赋值之后，
        # 语句重新加入本块时状态表判为"已经赋值"而报错（见.ai_changes/0.1/207五.1）。
        # 故最后做一趟插入：按最终顺序遍历，遇到尚未排入的(纯)声明就插到当前
        # 语句之前。
        final: list[Statement] = []
        placed: set[Statement] = set()

        def ensure(var: VariableName) -> None:
            decl: Optional[Statement] = self._declaration_of(var)
            if decl is None or decl in placed:
                return
            for dep_var in sorted(decl.used_variables, key=lambda v: v.name):
                ensure(dep_var)
            if decl not in placed:
                final.append(decl)
                placed.add(decl)

        for stmt in result:
            if stmt in placed:
                continue
            for var in sorted(stmt.new_variables | stmt.used_variables, key=lambda v: v.name):
                ensure(var)
            if stmt not in placed:
                final.append(stmt)
                placed.add(stmt)
        return final

    def _declaration_of(self, var: VariableName) -> Optional[Statement]:
        """获取变量var的"纯声明"语句（没有则返回None）。

        只认裸声明（`uint32 t2;`这样的DeclStmt且不带初始值）：带初始值的声明
        语句本身就是给变量赋值的一条语句，依赖排序已按"最后一次赋值"排入它、
        不需要额外补入——补入会连带执行初始值的求值（可能有副作用），而它的
        C文本同时也是变量的声明。
        :param var: 变量名。
        :return: 声明语句或None。
        """
        if var in self._outer_variables:
            return None
        decl: Optional[Statement] = self._variable_declarations.get(var)
        if isinstance(decl, DeclStmt) and decl.value_expression is None:
            return decl
        return None


def array_covariance_chain(elem: TypeName) -> Optional[list[TypeName]]:
    """获取数组元素类型沿"元素是数组"下探到最内层的类型链（不允许协变时返回None）。

    数组的C结构体（$refCount/$parent/data/size）中没有类型信息字段，元素的真实
    类型在运行期只能按其最内层的对象（含$$vtable的类实例）判别，故嵌套数组要
    下探到最内层元素——链中最后一项即运行期检查所用的类，前面的项是沿途的数组
    类型（由它们给出下一层的data与size）。

    按.ai_changes/0.1/203一.12的答复，只有"数组成员不是unsafe或者cpart class"才允许
    协变：unsafe成员（ptr，C层是裸指针）与cpart类（C结构体由C侧定义、可能根本没有
    类型信息）之外，包装类（释放由用户手写）同样在运行期无从判别，故返回None。

    0.1起数组实例本身也有$$vtable（指向本数组类型的ArrayTypeInfo，见.ai_changes/0.1/
    216），故"目标元素是可判别的类、源元素不是"这一情形（本函数对源元素返回None
    而对目标元素不返回None）改按数组自身的类型信息做一次运行期检查（见
    CastOp.__check_array_cast）；目标元素也不可判别时仍是编译期错误（转换永远
    不可能成功，见CastOp.__raise_array_elem_mismatch）。
    """
    chain: list[TypeName] = []
    current: TypeName = elem
    while isinstance(current, ArrayTypeName):
        chain.append(current)
        current = current.raw_element_type
    if not isinstance(current, ClassName) or not current.has_vtable_property:
        return None
    if current.is_unsafe or current.is_c_part or current.is_wrapper or not current.is_object:
        return None
    chain.append(current)
    return chain


def cast_type_is_discriminable(type_name: TypeName) -> bool:
    """判断该类型能否参与动态转换（转换在运行期按其$$vtable/类型信息判别）。

    动态转换的运行期检查读的是**对象实例**偏移16处的$$vtable（见
    CastOp.__dynamic_cast_front_text），并把它与目标类型的类型信息常量一起交给
    viola$lang$convertibleTo判别。0.1起**所有对象类型**的实例结构体都有该字段
    （类实例、string/slice/object、数组、元组、函数值与运行库手写的对象，见
    .ai_changes/0.1/216），故判别条件不再是"实例含$$vtable的类"，而是"两侧都能在
    运行期表示"：

      - 编译器生成的类（见ClassName.has_vtable_property）：其ClassTypeInfo
        （<类名>$$vtable）；
      - string/slice/object：运行库提供的类型信息常量（它们没有ClassTypeInfo，
        不参与虚分派，但有确定的运行期类型身份）；
      - 数组/元组/函数类型：编译器按类型生成的TypeInfo常量（每种类型一个全局
        单例；运行库自建的四种数组由运行库提供，见symbol.py的
        _TYPE_TAG_RUNTIME_ARRAY_NAMES）；
      - 其余一律不可判别，在编译期报错：cpart类（结构体由C侧定义，可能根本没有
        该字段）、Pointer::<T>（C层是裸指针）、有声明但无字段的wrapper类
        （如viola.io.file、_Request：其结构体由C侧创建、$$vtable恒为NULL）、
        泛型参数与伪实例（类型未定，取不到类型信息常量）、空数组字面量
        （元素类型未知）、以及尚未完全实例化的复合类型。

    不可判别的类型若放行，检查会把实例内存按别的布局解释：目标类型没有该字段时
    C编译器报"no member named '$$vtable' in 'struct ...'"（用户拿到的是一堆C
    诊断），源类型没有该字段时更糟——读到的别的字段被当作虚表指针传入
    convertibleTo，进程直接崩溃（实测Windows下0xC0000005，见.ai_changes/0.1/215）。
    """
    if isinstance(type_name, EmptyArrayTypeName):
        # 空数组字面量：元素类型尚待推断，转换处会先推断（见__check_array_cast）
        return False
    if isinstance(type_name, (ArrayTypeName, TupleTypeName, FunctionTypeName)):
        # 复合类型：类型信息常量由编译器按类型生成（数组在运行库自建的那四种
        # 上由运行库提供）。类型里还有未实例化的泛型参数时取不到常量（
        # runtime_type_tag_expression返回NULL），此时不可判别
        return type_is_fully_concrete(type_name)
    if not isinstance(type_name, ClassName):
        return False
    if type_name.is_c_part:
        return False
    if type_name.is_interface:
        # 接口同样可判别（见.ai_changes/0.1/236五的D3）：接口实例的C布局与类一样
        # （对象指针，偏移16处是$$vtable，指向**实际类**的ClassTypeInfo），
        # 运行库的viola$lang$convertibleTo与interfaceVfunc都沿$interfaces表
        # 支持接口目标（"目标为类/接口时沿$parent链并查接口表"，见手册"类型
        # 转换"）。原先在此排除接口，接口之间的向下转换（`Tagged t = (as Tagged)
        # 接口值;`）与接口转实现类（`Impl b = (as Impl) 接口值;`）都报
        # "no runtime type information"，与手册不符。
        return type_is_fully_concrete(type_name) and type_name.has_vtable_property
    if type_name.name in symbol_module._NO_VTABLE_CLASS_TAG_NAMES:
        # string/slice/object：运行库提供的类型信息常量（见runtime.h）
        return True
    if not type_is_fully_concrete(type_name):
        # 泛型类模板与其伪实例（如Box::<T>）：$vtable符号未实例化，取不到常量
        return False
    return type_name.has_vtable_property


class CastOp(Expression):
    """类型转换表达式（包括静态转换和动态转换）。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var_states: VariableStateTable) -> None:
        """
        初始化类型转换表达式。
        :param src_info: 源代码信息。
        :param symbol_table: 符号表。
        :param var_states: 变量状态表。
        """
        super().__init__(src_info, symbol_table)
        self._type_name: Optional[TypeName] = None
        self._expr: Optional[Expression] = None
        self._is_dynamic_cast: bool = False
        self._temp_var_name: Optional[str] = None
        self._throw_stmt: Optional[ThrowStmt] = None
        # 抛出"转换失败"异常时接收构造函数返回值的临时变量（基类Exception类型，
        # 见__make_throw_stmt）与其声明文本（随head_text输出）
        self._throw_temp: Optional[LocalVariableName] = None
        self._throw_temp_decl: Optional[str] = None
        self._var_states: VariableStateTable = var_states
        # 临时变量在C文本中的类型（数组转换取源数组的类型：检查按源元素的C结构体
        # 逐层取data/size，取目标类型会让data的元素类型对不上，见__build_array_cast_check）
        self._temp_var_c_type: Optional[str] = None
        # 运行期检查所需的其它变量声明（数组转换的下标、内层容器、$$ok标志）
        self._check_var_decls: list[str] = []
        # 数组转换的运行期检查文本（数组不可像对象那样用一句convertibleTo判断，见
        # __check_array_cast；为None时按__dynamic_cast_front_text的两种情况处理）
        self._array_check_text: Optional[str] = None

    def as_async(self) -> "Expression":
        self._expr = self._expr.as_async()
        return self

    def as_inline(self, inline_mapping: dict[str, str]) -> "Expression":
        result = CastOp(self._src_info, self._symbol_table, self._var_states)
        result._type_name = self._type_name
        result.set_expr(self._expr.as_inline(inline_mapping))
        return result

    def check_tail_recursive(self, func_name: str) -> "Expression":
        new_expr = copy(self)
        new_expr._expr = self._expr.check_tail_recursive(func_name)
        return new_expr

    @property
    def front_text(self) -> Optional[str]:
        expr_front_text = self._expr.front_text
        if expr_front_text is None:
            expr_front_text = ""
        else:
            expr_front_text += "\n"
        if self._is_dynamic_cast:
            expr_front_text += self.__dynamic_cast_front_text
        return expr_front_text if expr_front_text != "" else None

    @property
    def global_init_text(self) -> str:
        # super().global_init_text与被调语句的global_init_text都可能是None
        # （如模块级类型转换的表达式的临时变量声明）：按需拼接
        parts: list[str] = [
            super().global_init_text,
            self._throw_stmt.global_init_text if self._throw_stmt is not None else None,
            self._expr.global_init_text
        ]
        return "\n".join(filter(lambda x: x is not None, parts))

    @property
    def head_text(self) -> Optional[str]:
        if self._is_dynamic_cast:
            # 临时变量的类型：类转换取目标类（转换后的值按目标类型使用），数组转换
            # 取源数组（逐层取data/size与源元素的C类型一致，见_build_array_cast_check）
            temp_var_type: str = self._temp_var_c_type if self._temp_var_c_type is not None \
                else self._type_name.c_calling_name
            result: list[str] = [self._throw_stmt.head_text, self._throw_temp_decl,
                                 self._expr.head_text,
                                 f"{temp_var_type}{self._temp_var_name};", *self._check_var_decls]
        else:
            result = [self._expr.head_text]
        result_str: str = "\n".join(filter(lambda x: x is not None, result))
        return result_str if result_str != "" else None

    @property
    def inline_mapping(self) -> dict[str, str]:
        return self._expr.inline_mapping

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Expression":
        new_expr = copy(self)
        new_expr._expr = self._expr.instantiation(type_args)
        new_expr._type_name = self._type_name.instantiation(type_args)
        # 抛出"转换失败"异常的语句只有**动态转换**（向下转换）才建立（见
        # __make_throw_stmt），静态转换恒为None：必须判空，否则泛型体内的每条
        # 静态转换（`(as int64)g`）都会以AttributeError崩掉编译器
        # （见.ai_changes/0.1/216）
        new_expr._throw_stmt = self._throw_stmt.instantiation(type_args) \
            if self._throw_stmt is not None else None
        return new_expr

    def optimize(self) -> "Expression":
        self._expr = self._expr.optimize()
        return self

    @property
    def outer_text(self) -> Optional[str]:
        return self._expr.outer_text

    @property
    def release_text(self) -> Optional[str]:
        return self._expr.release_text

    @property
    def transfers_ownership(self) -> bool:
        """静态转换对所有权透明（见.ai_changes/0.1/264五·D37）。

        `(as int32[][]) ([[1], []])` 这类静态数组转换只是指针转换、不复制对象：
        内层数组字面量转交的所有权应继续交给接收槽位。原先CastOp用基类默认
        False，槽位按"retain + 临时量由语句释放"处理，而字面量的临时量不在
        任何释放集合里——ASan/LSan 报每个被静态转换包住的数组/元组字面量泄漏
        一个对象（probe_fix3 实测 d/e 各40字节）。动态转换（向下转换）会做
        运行期检查并复制/返回新值，不在此列。
        """
        return not self._is_dynamic_cast and self._expr.transfers_ownership

    @property
    def transferred_temp(self) -> Optional[VariableName]:
        """静态转换转交所有权的承载临时变量取内层表达式（同上）。"""
        if self._is_dynamic_cast:
            return None
        return self._expr.transferred_temp

    @property
    def return_type(self) -> TypeName:
        return self._type_name

    def set_expr(self, expr: Expression) -> None:
        """设置要转换的表达式。"""
        self._expr = expr
        if self._type_name is not None:
            self._is_dynamic_cast = self.__check_dynamic_cast()

    def set_type(self, type_name: TypeRef) -> None:
        """设置转换的目标类型。"""
        self._type_name = type_name.return_type
        if self._expr is not None:
            self._is_dynamic_cast = self.__check_dynamic_cast()

    def substitute(self, expr: dict[VariableName, "Expression"],
                   memo: Optional[dict[int, "Expression"]] = None) -> "Expression":
        # 替换按记忆化进行（见_substitute_enter与.ai_changes/0.1/209）：本类的替换
        # 就地改写自身（与Operator等复制出结果的类不同），因此记忆表登记的就是
        # self本身，重复进入同一源对象时直接返回它，不再重复改写
        memo, cached = _substitute_enter(memo, self)
        if cached is not None:
            return cached
        memo[id(self)] = self
        self._expr = self._expr.substitute(expr, memo)
        return self

    @property
    def tail_recursive_mark(self) -> Optional[str]:
        return self._expr.tail_recursive_mark

    @property
    def text(self) -> str:
        if self._is_dynamic_cast:
            return f"({self._cast_type_name}){self._temp_var_name}"
        # 浮点->整型的显式转换走运行期检查助手（见.ai_changes/0.1/232三）：文本形如
        # viola$lang$floatToInt32((<值>), <ValueError的构造函数>,
        #                         <OverflowError的构造函数>, "<源文件>", 行号, listener)
        # 值在范围内且编译期可判定时按原样写`(int32)(<值>)`（不引入运行期调用），
        # NaN/无穷/越界则在此按编译错误报出。非浮点->整型的转换（如整型之间的
        # 回绕、类类型的静态转换）保持原文本不变。
        converted: Optional[str] = float_int_convert_text(self._expr, self._type_name)
        if converted is not None:
            return converted
        return f"({self._cast_type_name}){self._expr.text}"

    @property
    def _cast_type_name(self) -> str:
        """获取强制转换在C文本中的目标类型名。

        类类型（含数组，其C层表示是指针）取c_calling_name给出指针形式
        （如main$Cat *）：name只给出结构体名，直接写`(main$Cat)c2`会让C编译器
        把结构体名当作强制转换的目标类型而报"used type ... where arithmetic or
        pointer type is required"。其余类型（基本数据类型等）沿用原写法。
        """
        if isinstance(self._type_name, ClassName):
            return self._type_name.c_calling_name
        return self._type_name.name

    @property
    def used_variables(self) -> set[VariableName]:
        return self._expr.used_variables

    def validate(self) -> None:
        self._expr.validate()

    def __check_dynamic_cast(self) -> bool:
        """检查是否需要进行动态类型转换。

        转换的目标类型不是静态可转换的（即父类转子类这样的向下转换）时，
        生成运行期检查所需的抛出语句（见__dynamic_cast_front_text）。

        抛出的是运行库新增的viola.lang.exception.RuntimeException（专门的"转换失败"
        异常，见.ai_changes/0.1/203一.7的答复"可以这么做"）：原先这里写的是
        "RuntimeException"，而运行库中并没有这个类型，任何向下转换都在编译期以
        "Type RuntimeException not found"失败（见.ai_changes/0.1/202二.10）；上一轮
        改用运行库的Exception基类后，调用方无法把"转换失败"与其它运行期错误分开，
        故本轮在运行库中新增该类型（见__make_throw_stmt）。
        数组类型的转换另按数组成员的协变规则处理（见__check_array_cast）。
        实参须在set_func之前加入：set_func按已加入的实参解析被调方法的形参表，
        先设函数再加实参时解析到的是"__new__()"（无实参的形参表）而报"Method not
        found"。
        """
        source_type: TypeName = self._expr.return_type
        self._temp_var_c_type = None
        self._check_var_decls = []
        self._array_check_text = None
        if isinstance(source_type, ArrayTypeName) and isinstance(self._type_name, ArrayTypeName):
            # 数组字面量按目标元素类型推断（含嵌套的空字面量）：`(as int32[][])
            # [[1], []]`的`[]`原先停在EmptyArrayTypeName，渲染出未定义的C类型
            # （见.ai_changes/0.1/264五·D33）。推断后重新取类型再做协变/不变检查。
            infer_array_literal_element_type(self._expr, self._type_name)
            source_type = self._expr.return_type
            return self.__check_array_cast(source_type)
        result = not source_type.convertible_to(self._type_name, self._symbol_table.symbols)
        if result:
            if isinstance(self._type_name, ArrayTypeName):
                # 目标为数组而源不是数组：原先的拒绝理由是"数组的C结构体中没有
                # 类型信息字段，无法像对象那样按$$vtable做运行期检查"（见开发疑问
                # 记录203一.12），0.1起数组实例也有$$vtable（见.ai_changes/0.1/216），
                # 该理由不再成立——但本语言里这种转换**不可能成功**，故仍在编译期
                # 拒绝（见.ai_changes/0.1/216）：数组值只可赋给数组类型与ptr，赋给
                # object/形参类型的object形参都会被拒（`object o = catArray;`与
                # `fn f(object o)`都不接受数组实参），而ptr的转换在源侧就被
                # __check_cast_type_info拒（ptr没有运行期类型信息），故没有任何
                # 非数组类型的值能装着数组。原先不报这一句时会生成`tmp->$$vtable`
                # （数组结构体没有该成员）而拖到C编译器阶段才报错
                raise CompilerException(
                    f"Cannot cast {symbol_module.display_type_name(source_type, self._symbol_table)} to "
                    f"{symbol_module.display_type_name(self._type_name, self._symbol_table)}: "
                    "only an array can be converted to an array type", self._src_info)
            self.__check_cast_type_info(source_type)
            self._temp_var_name = self._symbol_table.get_counter()
            self.__make_throw_stmt(
                f"Cannot cast {symbol_module.display_type_name(source_type, self._symbol_table)} to "
                f"{symbol_module.display_type_name(self._type_name, self._symbol_table)}")
        return result

    def __check_cast_type_info(self, source_type: TypeName) -> None:
        """校核动态转换两侧的类型在运行期能否判别（见.ai_changes/0.1/215）。

        两侧都必须是"实例结构体含$$vtable的类"（见cast_type_is_discriminable）：
        否则生成的运行期检查读不到真正的类型信息——目标类型无$$vtable时，检查读的是
        实例内存里别的字段，且C编译器先报"no member named '$$vtable' in 'struct
        viola$lang$string'"（用户拿到的是一堆C诊断而不是一句语言层的错误）；源类型
        无$$vtable时C能编译通过，但检查把实例内存按目标类的布局解释、读到的字段被
        当作虚表指针解引用，进程以0xC0000005崩溃（实测
        `string s = "abc"; object o = s; Exception e = (as Exception)o;`，
        见.ai_changes/0.1/215）。
        这类转换在运行期本就无从判别（与"数组成员类型不可判别时必须保持不变"同一
        理由，见array_covariance_chain与负向用例neg_cast_array_elem_string），
        故在编译期报错：与其生成读越界内存的代码，不如让用户改掉转换的目标类型。
        """
        for side, type_name in (("target", self._type_name), ("source", source_type)):
            if not cast_type_is_discriminable(type_name):
                raise CompilerException(
                    f"Cannot cast {symbol_module.display_type_name(source_type, self._symbol_table)} to "
                    f"{symbol_module.display_type_name(self._type_name, self._symbol_table)}: "
                    f"the {side} type has no runtime type information, "
                    "so the conversion cannot be checked at run time", self._src_info)

    def __runtime_exception_class(self) -> ClassName:
        """获取"转换失败"异常类（viola.lang.exception.RuntimeException，见.ai_changes/0.1/203一.7）。

        该类型由viola_libs/viola/lang/exception.vla定义（继承Exception的普通Viola
        类，不是编译器内置类型），故按名从符号表取用：import viola.lang.exception
        使其符号以限定名注册（与catch子句书写该类名时用的是同一个符号）。
        未导入该模块时给出提示导入的编译期错误——该模块本就要显式导入才能解析异常
        类的构造函数（构造转换失败异常也需要它）。
        """
        for name in ("RuntimeException", "viola.lang.exception.RuntimeException"):
            symbol = self._symbol_table.symbols.get((name, None))
            if isinstance(symbol, ClassName):
                return symbol
        raise CompilerException(
            "Type viola.lang.exception.RuntimeException not found: "
            "import viola.lang.exception to use a type conversion.", self._src_info)

    def __make_throw_stmt(self, message: str) -> None:
        """生成抛出"转换失败"异常（viola.lang.exception.RuntimeException）的语句。

        见.ai_changes/0.1/203一.7：该异常由运行库提供（声明见viola/lang/exception.vla，
        实现见viola/lang/exception.c），继承自Exception，故catch
        (viola.lang.exception.Exception e)同样能捕获它（catch按$parent链判断子类型）。
        """
        self._throw_stmt = ThrowStmt(self._src_info, self._symbol_table, self._var_states)
        to_throw_expr = CallOp(self._src_info, self._symbol_table)
        to_throw_expr.add_arg(StringLiteral(self._src_info, self._symbol_table, message), None)
        to_throw_expr.set_func(ClassRef(self._src_info, self._symbol_table,
                                        self.__runtime_exception_class()))
        # 返回值目标显式给出：无返回值目标时CallOp.text给出"NULL"（抛出的异常因而
        # 被丢弃、listener->exception被置空），且C层少传一个接收返回值的出参
        # （报参数个数不符）；不依赖"取head_text时按需建立"（见CallOp._ensure_lazy_ret），
        # 因为数组转换路径的检查文本在转换检查时就生成并内嵌本语句的文本
        # （见__build_array_cast_check），早于head_text的取用。
        # 目标类型取异常的基类Exception（而不是构造函数声明的RuntimeException）：
        # 抛出的对象在语言层面按基类使用——throw语句的$$thrown与
        # listener->exception都是基类类型的槽位（见EXCEPTION_T）——按子类接收
        # 再赋给基类槽位时，C编译器对子类指针赋给基类指针报
        # -Wincompatible-pointer-types（虽然子类结构体以父类布局开头、赋值是
        # 安全的）。目标类型与返回类型不同时，CallOp按被调函数的返回类型建立
        # 中转变量并补显式C转换（见_ensure_ret_temps与implicit_cast_prefix，
        # .ai_changes/0.1/159）。
        self._throw_temp = LocalVariableName(self._src_info, self._symbol_table.get_counter(),
                                             ExceptionTypeName)
        to_throw_expr.set_returns([self._throw_temp])
        self._throw_temp_decl = self._throw_temp.declaration_text
        self._throw_stmt.set_expr(to_throw_expr)
        self._throw_stmt.indent()
        # 不设跳转标记：本抛出语句内嵌在表达式的文本中，不像语句列表里的语句
        # 那样由所属块统一设置跳转标记（默认的$$cleanup会让异常越过外层的
        # try，catch子句因而捕获不到）。只置$$exc与listener->exception，
        # 由所在语句末尾的"有异常则跳转"检查送往正确的catch分发标签
        # （见.ai_changes/0.1/202二.10）
        self._throw_stmt.remove_jump_mark()

    def __check_array_cast(self, source: ArrayTypeName) -> bool:
        """检查数组类型的转换（见.ai_changes/0.1/203一.12）。

        答复："如果数组成员不是unsafe或者cpart class，则允许协变；否则必须不变"：
        - 元素类型相同（保持不变）：C层是同一个数组结构体，直接静态转换；
        - 元素类型不同，但两侧的元素（嵌套数组则下探到最内层元素，见
          array_covariance_chain）都是能在运行期判别类型的普通类：允许协变。
          向上转换（如Cat[]到Animal[]）每个元素本就属于目标类型，静态给出；
          向下转换（如Animal[]到Cat[]）逐个元素按$$vtable判断，不能转换时抛出
          "转换失败"异常（见__build_array_cast_check）；
        - 目标元素是可判别的类、源元素不是：0.1起**数组实例自身**有类型信息
          （$$vtable指向本数组类型的ArrayTypeInfo，见.ai_changes/0.1/216），故按
          数组自身的类型信息做一次运行期检查（见__build_array_vtable_check）：
          数组的实际类型与目标数组类型不符时（如`(as Cat[])stringArray`）抛出
          可捕获的"转换失败"异常，而不是给出编译期错误（见.ai_changes/0.1/216对反例
          `(as Cat[])stringArray`的要求）。元素类型不同的数组值总是**复制**出来的
          （见expression.needs_array_conversion），故本路径在当前的复制语义下
          只会判否；真正的"可能成功"发生在源不是数组的时候（如`object o =
          catArray; Cat[] c = (as Cat[])o;`，见__check_dynamic_cast），那条路径
          读的正是数组实例自身的$$vtable；
        - 其余情况一律"必须不变"、在编译期报错：目标元素不是可判别的类
          （string/object等与运行库共用C结构体的类型、基本数据类型、cpart类、
          unsafe类、包装类、Pointer等——数组转换成它们**永远不可能成功**，
          如string[]到object[]、int64[]到int32[]），以及两侧嵌套层数不一致
          （元素根本对不上，如Cat[][]到Cat[]）。编译期报错比"运行期必抛"对
          用户更友好，也保住了.ai_changes/0.1/203一.12的"必须不变"口径。
        """
        try:
            source_elem: TypeName = source.element_type
            target_elem: TypeName = self._type_name.element_type
        except CompilerException:
            # 空数组字面量（[]）的元素类型尚待推断（见EmptyArrayTypeName.element_type）：
            # 没有元素，转换不需要运行期检查，按静态转换处理。此处先按转换的目标
            # 元素类型推断字面量的元素类型（与变量声明/赋值处一致，见
            # infer_array_literal_element_type）：不推断时字面量按"元素类型未知"
            # 分配（C层是viola$lang$empty$$array），该类型没有定义，生成的C
            # 在C编译器阶段报"use of undeclared identifier"
            infer_array_literal_element_type(self._expr, self._type_name)
            return False
        if source_elem.name == target_elem.name:
            # 元素类型相同（不变）：静态转换
            return False
        source_chain: Optional[list[TypeName]] = array_covariance_chain(source_elem)
        target_chain: Optional[list[TypeName]] = array_covariance_chain(target_elem)
        check_by_element: bool = False
        if source_chain is not None and target_chain is not None:
            if len(source_chain) != len(target_chain):
                self.__raise_array_elem_mismatch(source)
            if source.convertible_to(self._type_name, self._symbol_table.symbols):
                # 向上转换（如Cat[]到Animal[]）：每个元素本就属于目标元素类型，
                # 无需检查（见.ai_changes/0.1/203一.12的"允许协变"）
                return False
            check_by_element = True
        elif target_chain is None:
            # 目标元素在运行期不可判别：转换永远不可能成功（源数组不可能是目标
            # 类型的视图），按203一.12的"必须不变"在编译期报错。**不因"元素可
            # 赋值"放行**：string[]可赋给object[]是元素的赋值关系，数组本身可变，
            # 放行会让Cat存进实际是string的数组（负向用例neg_cast_array_elem_string）
            self.__raise_array_elem_mismatch(source)
        # 到此处：目标元素是可判别的类，源元素不是（见本方法说明）。按数组自身
        # 的类型信息做运行期检查（见__build_array_vtable_check）
        self.__check_cast_type_info(source)
        self._temp_var_name = self._symbol_table.get_counter()
        self.__make_throw_stmt(
            f"Cannot cast {symbol_module.display_type_name(source, self._symbol_table)} to "
            f"{symbol_module.display_type_name(self._type_name, self._symbol_table)}")
        if check_by_element:
            self.__build_array_cast_check(source, source_chain, target_chain)
        else:
            self.__build_array_vtable_check(source)
        return True

    def __raise_array_elem_mismatch(self, source: ArrayTypeName) -> None:
        """报"数组转换必须保持不变"的编译期错误（见__check_array_cast）。

        .ai_changes/0.1/203一.12："如果数组成员不是unsafe或者cpart class，则允许
        协变；否则必须不变"。数组转换只在"目标元素是可判别的类"时才可能成功，
        其余情形（目标元素不可判别、嵌套层数不一致）都属"必须不变"。
        """
        raise CompilerException(
            f"Cannot cast {symbol_module.display_type_name(source, self._symbol_table)} to "
            f"{symbol_module.display_type_name(self._type_name, self._symbol_table)}: "
            "the array element types must be identical unless they are classes whose "
            "runtime type is known", self._src_info)

    def __build_array_vtable_check(self, source: ArrayTypeName) -> None:
        """生成按数组自身类型信息的运行期检查文本（见__check_array_cast）。

        读源数组偏移16处的$$vtable（指向本数组类型的ArrayTypeInfo，0.1起所有
        数组实例都有，见.ai_changes/0.1/216），与目标数组类型的类型信息常量一起
        交给viola$lang$convertibleTo：数组对数组按元素类型递归比较，元素是
        类/接口时按$parent链判断，故"同为数组且元素可转换"才通过；元素的真实
        类型与目标元素类型不符时判否，抛出"转换失败"异常。实际的源数组对象只
        有在"源表达式的静态类型就是它自己的类型"时才与目标对得上（元素类型不同
        的数组值总是复制，见__check_array_cast的说明），故本路径在当前的复制
        语义下只会判否。

        临时变量按**目标**数组类型声明（转换成功后按目标类型使用），赋值处补
        一次显式C转换（数组的指针类型名不同，C编译器对不加转换的赋值会报
        -Wincompatible-pointer-types）。只在检查通过后才把值当目标类型使用，
        检查本身只读$$vtable，与指针的静态类型无关。

        检查失败时把临时变量置空（见__cast_check_fail_text）：抛出语句只置
        $$exc与listener->exception并**继续执行**（见__make_throw_stmt），后面
        的赋值（`目标变量 = (目标类型)临时变量;`）照旧发生——转换失败时临时变量
        里装的是"实际类型与目标不符"的数组，按目标类型释放它会调用错误元素类型
        的析构函数（实测`Cat[][] rows; (as Cat[])rows`在展开路径上按Cat[]释放，
        把每个元素（Cat[]）当Cat析构：进程0xC0000005崩溃，见.ai_changes/0.1/216）。
        """
        self._temp_var_c_type = self._type_name.c_calling_name
        tag: str = runtime_type_tag_expression(self._type_name, self._symbol_table)
        # 源为NULL（零值数组，手册"数组NULL即空数组"）时判否：原先直接读
        # 源->$$vtable，空数组（零值变量/零值成员）解引用NULL、进程级崩溃
        # （见.ai_changes/0.1/237五·D5b）。判否路径与"类型不符"相同：抛异常并把
        # 临时变量置空；空数组按目标类型转换本就不成立（与运行期检查失败同一
        # 结果），故不额外放行
        self._array_check_text = (
            f"{self._temp_var_name} = ({self._type_name.c_calling_name}){self._expr.text};\n"
            f"if ({self._temp_var_name} == NULL || "
            f"!{CONVERTIBLE_TO_FUNC}({self._temp_var_name}->$$vtable, {tag})) {{\n"
            + self.__cast_check_fail_text() + "\n"
            "}"
        )

    def __cast_check_fail_text(self) -> str:
        """获取动态转换检查失败时的处理文本（抛出，并把临时变量置空）。

        抛出语句只置$$exc与listener->exception、不跳转（见__make_throw_stmt），
        所在语句尾的"有异常则跳转"检查才把控制流送往catch分发标签；跳转前，
        语句余下的部分（把临时变量当目标类型的赋值、按目标类型的引用计数增减）
        照旧执行。临时变量置空使这些部分对NULL做检查（赋NULL、refcount_inc不
        执行、释放跳过），失败的对象既不会被按错误的类型释放，也不会泄漏。
        """
        return "\t" + self._throw_stmt.text + f"\n\t{self._temp_var_name} = NULL;"

    def __build_array_cast_check(self, source: ArrayTypeName, source_chain: list[TypeName],
                                 target_chain: list[TypeName]) -> None:
        """生成数组向下转换的逐元素运行期检查文本（见__check_array_cast）。

        临时变量取源数组的类型：检查逐层按`->data`/`->size`读取，容器与元素的C
        类型都取自源类型链，取目标类型会使data的元素类型对不上（同一个数组结构体
        按不同元素类型解释，gcc报不兼容的指针类型）。

        元素为NULL时跳过：数组元素允许为NULL，而NULL传给convertibleTo会解引用空
        指针（对象的向下转换不检查NULL，见.ai_changes/0.1/203一.12的遗留）。
        检查结果记在$$ok中、循环末尾统一抛出：抛出语句只置$$exc与
        listener->exception并继续执行（见__make_throw_stmt），故各层循环以$$ok
        为条件提前退出，只在末尾抛一次。
        """
        depth: int = len(source_chain) - 1
        target_leaf: ClassName = target_chain[-1]
        self._temp_var_c_type = source.c_calling_name
        ok_var: str = self._symbol_table.get_counter()
        index_vars: list[str] = [self._symbol_table.get_counter() for _ in range(depth + 1)]
        # 第1层及以下的内层容器（第0层容器就是临时变量）
        inner_vars: list[str] = [self._symbol_table.get_counter() for _ in range(depth)]
        self._check_var_decls = [f"viola$lang$bool {ok_var};"]
        self._check_var_decls += [f"viola$lang$uint64 {name};" for name in index_vars]
        # 第k层容器（k>=1）持有的是源元素链上第k-1项的元素，故其C类型为该项的调用名
        self._check_var_decls += [f"{source_chain[k - 1].c_calling_name}{inner_vars[k - 1]};"
                                  for k in range(1, depth + 1)]
        lines: list[str] = [
            f"{self._temp_var_name} = {self._expr.text};",
            # 源为NULL（零值数组，手册"数组NULL即空数组"）时直接判否：原先进入
            # 逐层循环、在`容器->size`处解引用NULL，进程级崩溃（见.ai_changes/0.1/
            # 237五·D5a）。置ok为假后循环整体短路，末尾统一抛"转换失败"并把
            # 临时变量置空（与元素不符同一条路径）。
            f"{ok_var} = true;",
            f"if ({self._temp_var_name} == NULL) {{ {ok_var} = false; }}",
        ]
        indent: str = ""
        for level in range(depth + 1):
            container: str = self._temp_var_name if level == 0 else inner_vars[level - 1]
            lines.append(f"{indent}for ({index_vars[level]} = 0; {ok_var} && "
                         f"{index_vars[level]} < {container}->size; {index_vars[level]}++) {{")
            indent += "\t"
            if level < depth:
                lines.append(f"{indent}{inner_vars[level]} = "
                             f"{container}->data[{index_vars[level]}];")
                lines.append(f"{indent}if ({inner_vars[level]} == NULL) {{ continue; }}")
            else:
                item: str = f"{container}->data[{index_vars[level]}]"
                lines.append(f"{indent}if ({item} != NULL && !{CONVERTIBLE_TO_FUNC}("
                             f"{item}->$$vtable, &{target_leaf.vtable_name})) "
                             f"{{ {ok_var} = false; }}")
        for level in range(depth, -1, -1):
            lines.append("\t" * level + "}")
        lines.append(f"if (!{ok_var}) {{")
        # 逐元素检查失败时与按数组类型信息的检查同样把临时变量置空（见
        # __build_array_vtable_check）：源数组里没有可判别为目标元素类型的元素，
        # 按目标类型释放它会调用错误元素类型的析构函数
        lines.append(self.__cast_check_fail_text())
        lines.append("}")
        self._array_check_text = "\n".join(lines)

    @property
    def __dynamic_cast_front_text(self) -> str:
        """获取动态类型转换的前置代码。

        运行期检查**总是**生成（见.ai_changes/0.1/202二.10的答复"父类转子类可以使用
        运行期检查，其余不需要"）：转换的目标类型不是静态可转换的（即父类转子类
        这样的向下转换）时，按对象的实际类型（$$vtable）判断能否转换，不能则抛出
        可被catch捕获的RuntimeException（见.ai_changes/0.1/203一.7）。原先这段检查被
        `#ifdef $__VIOLA_debug_type_dynamicCheck`包住，而该宏从未被定义，检查从不
        生效——把父类对象转成不相关的子类后按子类成员访问，读到的是越界内存。
        数值类型之间的转换、向上转换（子类转父类）仍按C的隐式转换，不做检查。
        数组类型的目标不能按$$vtable判断（数组结构体没有该字段），检查文本由
        __build_array_cast_check给出（见.ai_changes/0.1/203一.12）。

        临时变量按转换的目标类型声明（见head_text），而赋值来源是源类型（向下转换
        即父类指针）：直接赋值C编译器报-Wincompatible-pointer-types，故补一个到
        目标类型的显式C转换（见.ai_changes/0.1/205一.3(a)）。转换后该变量只在检查
        之后使用（检查通过时对象确实是目标类型，转换是安全的），检查本身只读
        $$vtable，与指针的静态类型无关。两侧的C类型名相同时为空串。

        运行期比较的目标常量取runtime_type_tag_expression给出的类型信息表达式
        （0.1起目标可以是string/slice/object、数组、元组与函数类型，它们没有
        <类型名>$$vtable这样的ClassTypeInfo，见.ai_changes/0.1/216）；普通类得到的
        仍是&<类名>$$vtable，与改动前一致。

        检查失败时把临时变量置空（见__cast_check_fail_text）：抛出语句只置
        $$exc并继续执行，语句余下的"把临时变量当目标类型使用"照旧发生——转换
        失败时它装的是实际类型与目标不符的对象，按目标类型释放会调用错误类型
        的析构函数（如`string s = (as string)cat;`按string的__del__释放Cat，
        释放的是读到的一半字段当data指针）。置空后这些部分对NULL做检查：失败
        的对象既不被按错误类型释放，源对象也不会被提前释放，catch之后仍可用。
        """
        if self._array_check_text is not None:
            return self._array_check_text
        # 实例结构体没有$$vtable的类型不能做动态转换（见cast_type_is_discriminable与
        # __check_cast_type_info，.ai_changes/0.1/215）；正常路径上__check_dynamic_cast
        # 已先行报错，这里兜住其余建立动态转换的路径（如as_inline复制出的表达式）。
        if not self._type_name.is_object or not self._expr.return_type.is_object \
                or not cast_type_is_discriminable(self._type_name) \
                or not cast_type_is_discriminable(self._expr.return_type):
            raise CompilerException("Dynamic cast is not allowed on this expression", self._src_info)
        cast_prefix: str = implicit_cast_prefix(self._expr.return_type, self._type_name)
        if cast_prefix == "" and \
                self._expr.return_type.c_calling_name != self._type_name.c_calling_name:
            # 数组/元组/函数类型：implicit_cast_prefix不覆盖它们（元素类型不同时
            # 不能按指针重解释，见其说明），但动态转换的临时变量只被读取$$vtable、
            # 检查通过后才按目标类型使用，故此处补一次显式C转换避免
            # -Wincompatible-pointer-types（见__build_array_vtable_check）
            cast_prefix = f"({self._type_name.c_calling_name})"
        result: list[str] = [
            f"{self._temp_var_name} = {cast_prefix}{self._expr.text};",
            # NULL源先判否（见.ai_changes/0.1/236五的D3）：手工口径是"任一侧为NULL
            # 一律判否（抛异常、不崩溃）"，而原先直接读`源->$$vtable`——空对象
            # （类或接口变量的零值）做动态转换时解引用NULL，实测进程直接崩溃
            # （zig cc的UBSan panic: member access within null pointer）。
            # 判否后的路径与"类型不符"相同：置空临时量并抛RuntimeException。
            f"if ({self._temp_var_name} == NULL || "
            f"!{CONVERTIBLE_TO_FUNC}({self._temp_var_name}->$$vtable, "
            f"{runtime_type_tag_expression(self._type_name, self._symbol_table)})) {{",
            *self.__cast_check_fail_text().split("\n"),
            "}"
        ]
        return "\n".join(result)
