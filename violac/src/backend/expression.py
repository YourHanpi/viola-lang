# -*- coding: utf-8 -*-
from .compiling_item import CompilingItem
from .symbol import (
    TypeName, GenericArgument, VariableName, SymbolTable, ArrayTypeName, ClassName, TupleTypeName,
    LocalVariableName, BaseTypeName, FunctionTypeName, AsyncFuncTypeName, BOOL, INT, UINT, INT8, INT16, UINT8, UINT16,
    INT32, UINT32, INT64, UINT64, FLOAT, FLOAT32, FLOAT64, DOUBLE, FLOAT128, LONG_DOUBLE,
    GlobalVariableName, FunctionName, MethodName, Modifier,
    LISTENER_T, LISTENER_INIT_FUNC, EXCEPTION_T, EmptyArrayTypeName, base_type_degrade, SliceTypeName, INT_TYPES,
    StringTypeName,
    AnyTypeName, AutoTypeName, SIZE_T, FUNCTION_T, FUNCTION_ASYNC_PTR_T, FUNCTION_SYNC_PTR_T, VOID_PTR,
    get_to_string_method, EnumName, release_text as refcount_release_text, STRING_T, retain_text,
    FUNCTION_DEL_FUNC,
    c_string_literal, source_file_literal,
    tuple_del_assign_text, function_arg_types_setting_text, runtime_type_tag_expression,
    type_is_fully_concrete, destructor_name, type_holds_object, mangle_c_keyword, mangle_bare_c_name,
    DeferredTypeName, array_empty_instance_name, type_is_borrowed,
    PointerTypeName,
)
from . import symbol as symbol_module
from utils import CompilerException, InternalCompilerException, SourceInfo

from abc import ABC, abstractmethod
from copy import copy
from typing import Callable, Optional
import math
import struct

CONVERTIBLE_TO_FUNC = "viola$lang$convertibleTo"
# 动态类型信息（虚函数表）类型：虚方法调用经对象的$$vtable按实际类型分派
TYPE_INFO_T: str = "viola$dynamic$ClassTypeInfo"
# 运行时类型标签类型：函数值的形参类型表argTypes的元素（见.ai_changes/0.1/197一.3）
TYPE_INFO_BASE_T: str = "viola$dynamic$TypeInfo"
# 判断实参类型是否可作为形参类型的实参（实现于runtime.c）
ARGUMENT_MATCHES_FUNC: str = "viola$lang$type$argumentMatches"
# 函数值调用的关键字名不在形参表中 / 实参类型与形参类型不符（实现于
# exception.c，见.ai_changes/0.1/197一.3）
KEYWORD_NAME_ERROR_FUNC: str = "viola$lang$exception$keywordNameError"
ARGUMENT_TYPE_ERROR_FUNC: str = "viola$lang$exception$argumentTypeError"
# 对空对象调用方法（见.ai_changes/0.1/214二.5）：接收者的值为NULL时，调用点先
# 上报本异常再执行调用（改前按NULL解引用崩溃，实测0xC0000005）。
# 抛出的异常按.ai_changes/0.1/215二.9的答复统一为语言层的
# viola.lang.exception.RuntimeException：该类由运行库模块viola/lang/exception.vla
# 定义（其构造函数由编译器生成，见203一.7），故调用点把它的构造函数地址一并传给
# 运行库（见runtime.h的viola$lang$exception$ExceptionCtor），运行库不直接引用
# 生成的符号；取不到该类时传NULL，运行库退回Exception基类。
NULL_RECEIVER_ERROR_FUNC: str = "viola$lang$exception$nullReceiverError"
# 空值解引用上报助手（见.ai_changes/0.1/237五·D2/D3a/D3b/D4）：与nullReceiverError
# 同一族（RuntimeException、调用点传入构造函数地址与调用点源位置），但报文由
# 调用点整句给出——元组成员读取、空对象字段读取、空对象更新式与空函数值调用
# 的形状各异，共用"报文由编译器拼好"的入口（实现见lang/exception.c的
# viola$lang$exception$nullValueError）。语句级异常同步按本名字识别（见
# symbol.non_call_report_sync_text）。
NULL_VALUE_ERROR_FUNC: str = "viola$lang$exception$nullValueError"
# 运行库侧的零值上报助手（见.ai_changes/0.1/238二.3）的名字只在symbol.py用到
# （语句级异常同步的识别，见non_call_report_sync_text）：编译器自己生成的上报
# 一律走nullValueError（带位置），运行库/生成的数组方法则在被调方体内调用
# viola$lang$exception$nullValueReport（见lang/exception.c）。
# 异常构造函数指针类型（runtime.h）
EXCEPTION_CTOR_T: str = "viola$lang$exception$ExceptionCtor"
# 整数幂（实现于runtime.c，见.ai_changes/0.1/215）：整数 `**` 按平方-乘在整数域求值，
# 原先一律走C的pow()（double），结果超过2^53后不再精确
INT_POW_FUNC: str = "viola$lang$intPow"


def runtime_exception_ctor_text(symbol_table: SymbolTable) -> str:
    """获取"运行期检查失败"异常类（viola.lang.exception.RuntimeException）的构造函数文本。

    见.ai_changes/0.1/203一.7与215二.9：该类型由运行库模块viola/lang/exception.vla
    以**普通Viola类**定义（不是编译器内置类型），构造函数与虚表都由编译器生成；
    空接收者检查抛出的异常因此要由生成的调用点给出其构造函数地址（运行库不引用
    生成的符号）。
    查找口径与statement.py的转换失败路径一致：按名从符号表取该类（import
    viola.lang.exception使其符号以限定名注册；每个编译单元由前端注入该隐式导入，
    见frontend/global_parser.py的IMPLICIT_IMPORT_MODULES，故正常情况下总能取到）。
    取不到时返回"NULL"，调用点退回运行库的Exception基类——环境里没有该模块时
    RuntimeException的C也不会被链接，引用它会让链接失败。
    """
    return named_exception_ctor_text(
        symbol_table, ("RuntimeException", "viola.lang.exception.RuntimeException"))


def named_exception_ctor_text(symbol_table: SymbolTable, class_names: tuple[str, ...]) -> str:
    """按名取某个异常类的构造函数文本（见runtime_exception_ctor_text）。

    .ai_changes/0.1/226二.2的零除异常（viola.lang.exception.ZeroDivisionError）复用本
    函数：异常类同样以普通Viola类定义、构造函数由编译器生成，呼叫点把它的地址
    交给运行库（取不到时给"NULL"，运行库退回Exception基类）。
    :param symbol_table: 符号表。
    :param class_names: 该类的候选名字（简名与限定名，按顺序取第一个命中的）。
    :return: 构造函数地址的C文本；取不到时为"NULL"。
    """
    cls: Optional[TypeName] = None
    for name in class_names:
        symbol = symbol_table.symbols.get((name, None))
        if isinstance(symbol, ClassName):
            cls = symbol
            break
    if not isinstance(cls, ClassName):
        return "NULL"
    ctor: Optional[MethodName] = None
    for (method_name, arg_types), method in cls.methods.items():
        if method_name != "__new__":
            continue
        if len(arg_types) == 1:
            ctor = method
            break
        if ctor is None:
            ctor = method
    if ctor is None:
        return "NULL"
    # 函数指针类型与原函数签名不同（出参是子类指针），显式转换以免C编译器
    # 报-incompatible-function-pointer-types
    return f"({EXCEPTION_CTOR_T}){ctor.name}"


def is_multi_return_call(value: Optional["Expression"]) -> bool:
    """判断表达式是否为一个**同步的**多返回值调用（被调方声明的返回值个数大于1）。

    与statement._is_multi_value_call同一判据：目标个数与返回值个数的关系要看
    被调方**声明**的返回值个数（见CallOp.declared_return_count），取不到类型
    （函数值间接调用）时给0、按"不是"处理。`*f()`的显式解包标记（UnpackExpr）
    剥掉后再判——它只表达"解包"的意图，不改变被调方返回几个值。

    本判据供"把多返回值调用的元组值写进单个元组类型目标"识别用
    （见.ai_changes/0.1/226二.1与_backend.statement._is_multi_return_value_assign）：
    这种调用出现在值位置时的值是由各返回值构造的元组（见CallOp._ensure_tuple_value）。
    异步调用不在此列：其返回元组按成员逐个写入，单目标的形状另需设计
    （见.ai_changes/0.1/226二.1的答复）。
    """
    while isinstance(value, UnpackExpr):
        value = getattr(value, "_to_unpack", None)
    return isinstance(value, CallOp) and value.declared_return_count > 1 \
        and not value._is_async


def is_void_call_expression(value: Optional["Expression"]) -> bool:
    """判断表达式是否是"没有返回值"的调用（void调用，见.ai_changes/0.1/267二.7）。

    `()`自第267轮起是合法的数据变量类型（`() x;`），其类型名自第279轮起是
    `unit`（此前写作void——本函数与相关内部标识符的"void"沿用C的"无返回值"
    含义，不再是源码类型名）。`unit`与`()`在C层是同一个零成员结构体，区别在
    **值**：`()`是真值（元组元素/成员、`()`字面量、类型为`()`的变量都可以整体
    赋值），被调方声明了零个返回值的调用（`fn f() -> ()`）则根本没有值可读
    ——它的返回类型同样是空元组，但生成的C不会写任何返回槽位。声明/赋值处
    （DeclStmt/AssignStmt）与静态属性初值（compiler_vm.__call_add_static_prop）
    都用本判据拒绝这种"没有值"的用法（`auto x = nov();`、`() x = nov();`、
    `public static () s = nov();`）。

    判据是被调方**声明**的返回值个数（CallOp.declared_return_count）：间接
    调用取不到类型时为0，按"不是void调用"处理（它的值来自函数类型的返回组，
    有槽位可读）。括号与解包标记对值是透明的；下标访问（ItemOp）继承自
    CallOp、但读的是容器元素（元组成员读取的声明返回值个数为0），不在此列。
    """
    while True:
        if isinstance(value, UnpackExpr):
            value = getattr(value, "_to_unpack", None)
        elif isinstance(value, BracketsOp):
            value = value.inner_expression
        else:
            break
    return isinstance(value, CallOp) and not isinstance(value, ItemOp) \
        and value.declared_return_count == 0


# 取某类型对某接口的槽位数组的运行库入口（见.ai_changes/0.1/170(c)）
INTERFACE_VFUNC_FUNC: str = "viola$lang$interfaceVfunc"
FUNC_CALL_T: str = "viola$threads$FuncCall"
FUNC_ENQUEUE_FUNC: str = "viola$threads$enqueue"
# "运行期串行化"判定用的两个运行库入口（见CallOp._uses_managed_enqueue与
# .ai_changes/0.1/245二.9）：前者问一个对象是不是wrapper/unsafe类的实例（读其
# 类型信息的$flags），后者在调用方线程上就地执行任务（不经过队列）
MANAGED_CHECK_FUNC: str = "viola$lang$isUnsafeManagedObject"
MANAGED_EXEC_FUNC: str = "viola$threads$executeInline"
# 读**函数值**的$managed标志的运行库入口（见CallOp._managed_function_check_indices
# 与.ai_changes/0.1/245二.9的补充）：函数值是wrapper类方法的绑定值时，调用它可能
# 触及wrapper对象——形如`async loopF(bv, N)`的调用点看不到wrapper对象，只有
# 跟随函数值走的这个标志能认出该形状；NULL返回假（见runtime.h的声明）
MANAGED_FUNCTION_CHECK_FUNC: str = "viola$lang$function$isManaged"
LISTENER_WAIT_FUNC: str = "viola$threads$waitListener"
# 丢弃"从未入队"的监听器（注销未被等待表上的登记并释放，见.ai_changes/0.1/235五.2）
DISCARD_LISTENER_FUNC: str = "viola$threads$discardListener"
# 尾递归函数的"循环回跳清理"标签后缀：尾递归调用先跳到该标签释放本轮声明的
# 对象，再跳回函数体开头，否则每轮迭代声明的对象都泄漏
# （见.ai_changes/0.1/196第4条c；标签由SqDef按同一规则生成）
TAIL_RECURSIVE_CLEANUP_SUFFIX: str = "$$tailRecursiveCleanup"

I_SIZE_MAX: str = "I_SIZE_MAX"

# declared_temporaries遍历表达式图时跳过的字段：父级引用（沿语句树向上走）
# 与几个"上下文"引用（源位置、符号表、变量状态表——它们不是表达式子树的一部分）。
# 这些字段的值都不是表达式，跳过可省下对它们的逐项类型判定
# （见declared_temporaries与.ai_changes/0.1/207五.10）。
_TEMPORARY_TRAVERSAL_SKIPPED_FIELDS: frozenset[str] = frozenset([
    "_parent_item", "_src_info", "_symbol_table", "_var_states",
])

# "该类是否为Expression"的缓存（见Expression._is_expression）：按类做一次
# isinstance即可，避免在图遍历里对每个字段值重复走ABC的__instancecheck__
_EXPRESSION_CLASS_CACHE: dict[type, bool] = {}

# 表达式替换（substitute）的记忆化（见.ai_changes/0.1/209）。
#
# 表达式图是DAG而不是树：同一个子表达式对象常被多个字段引用——最典型的是二元
# 运算符的魔术方法调用（BinaryMathOp._set_call_op）把左操作数既作为接收者
# （AttrOp的_caller）又作为调用的首个实参引用，于是"左深"的运算符链里每一层
# 都引用同一棵树两次。逐路径递归替换会把这个DAG展开成树，对象数按项数**指数**
# 增长：实测字符串拼接链8项得到127个调用对象、12项2047个、16项32767个
# （均为2^(n-1)-1，见探针scratch_projects/p209m_graph.py），20项约200万个
# （内存6~8GB）。此后任何一次表达式图遍历都变成指数级——收集临时量
# （declared_temporaries）、生成文本（front_text/head_text）等都被语句与块各
# 调用一次，一条20项链的编译时间因此超过7分钟（见.ai_changes/0.1/207五.10、209）。
#
# 修法是让替换按**记忆化**进行：同一次顶层替换里，每个源对象只替换一次，结果
# 按对象id登记，其余引用处复用同一结果——替换后的图与源图同构（同样大小的DAG），
# 不再是展开后的树。
#
# 记忆表以参数在替换的递归中传递（默认None表示顶层调用，此时新建一张表）；
# 表在一次顶层替换结束后即被丢弃，键是**源对象**的id——源图在整个替换期间由
# 调用方（语句的字段）持有，其成员不会被回收，故id不会被新建对象复用。
def _substitute_enter(memo: Optional[dict[int, "Expression"]],
                      node: "Expression") -> tuple[dict[int, "Expression"], Optional["Expression"]]:
    """进入一个表达式的替换（见.ai_changes/0.1/209）。

    :param memo: 记忆表；为None时表示顶层调用，此时新建一张。
    :param node: 待替换的表达式。
    :return: (记忆表, 该表达式已有的替换结果)；后者为None表示需要新建。
    """
    if memo is None:
        memo = {}
    return memo, memo.get(id(node))

# 无后缀整数字面量的提升范围（见IntegerLiteral._type_by_value与前端
# expression_parser._parse_int，.ai_changes/0.1/204五）。两处判据必须一致，
# 否则同一表达式在前端路径（源码里写出的字面量）与后端兜底路径（常量折叠、
# 枚举取值等合成出的字面量）下会得到不同的类型与取值。
_INT32_MAX: int = 0x7FFFFFFF
_INT32_MIN: int = -0x80000000
_INT64_MAX: int = 0x7FFFFFFFFFFFFFFF
_UINT64_MAX: int = 0xFFFFFFFFFFFFFFFF
_INT64_MIN: int = -0x8000000000000000


# ===== 常量折叠的按类型求值（见.ai_changes/0.1/205） =====
#
# 折叠路径（optimize）与运行期路径（生成的C代码）必须给出同一个值。此前折叠直接
# 用Python的运算符求值（//、%、**、<<…），两者语义并不相同：Python的整除向下取整
# 而C向零截断（-7/2折成-4而运行期得-3）、Python的取模符号随除数而C随被除数
# （-7%3折成2而运行期得-1）、Python的浮点除法是真除法而此前先用整数//算成整数
# （7.0/2.0折成3而运行期得3.5）、无符号溢出Python不回绕（4000000000u+4000000000u
# 折成8e9而C回绕到705032704）。下面按C的语义求值：先按通常算术转换定出运算类型，
# 再在该类型上运算并按位宽回绕（二补码/模2^N）；无法表示成字面量的结果（inf/NaN、
# 超出uint64范围的整数值）不折叠、交由运行期求值或报出编译错误。
# 折叠只针对字面量（Literal）操作数，故不涉及引用计数与副作用。

# 基本整型（含bool）的位宽与有无符号。按类型名索引：int与int32、size_t与uint64
# 等互为别名（TypeName按名称比较），uint（C的unsigned int）与uint32同名不同词。
_FOLD_INT_INFO: dict[BaseTypeName, tuple[int, bool]] = {
    BOOL: (8, False),
    INT8: (8, True), UINT8: (8, False),
    INT16: (16, True), UINT16: (16, False),
    INT32: (32, True), UINT32: (32, False), UINT: (32, False),
    INT64: (64, True), UINT64: (64, False),
}

# 整数字面量在生成的C里的类型后缀（见IntegerLiteral._c_literal_text）：字面量的C类型
# 必须与它的Viola类型一致，否则外层运算在C层按C自己的规则重新定型、按另一种类型求值，
# 折叠结果与运行期结果不再逐位一致（见.ai_changes/0.1/220）。
# 比int窄的类型不加后缀：C的整型提升会把它们提升为int，与折叠侧的_fold_promote同一
# 口径；字面量的值已在IntegerLiteral.__init__里按它自己的类型回绕（见该处说明与
# .ai_changes/0.1/221二.5），故不需要在文本上加截断用的强制转换——折叠侧产出的字面量
# 同样经过那里，两条路径取值一致。
# size_t与uint64按名称互等（TypeName按名称比较），故不需要单独的键。
_INT_C_SUFFIX: dict[BaseTypeName, str] = {
    BOOL: "", INT8: "", INT16: "", INT32: "",
    UINT8: "", UINT16: "",
    UINT32: "u", UINT: "u",
    INT64: "LL",
    UINT64: "ULL",
}

# 各整型对应的**同宽无符号**类型：有符号的`+ - *`与一元负号按它运算再转回，
# 使溢出回绕而非UB（见BinaryMathOp._wrapped_int_text与.ai_changes/0.1/221二.6）。
# size_t与uint64按名称互等，故不需要单独的键。
_FOLD_INT_UNSIGNED: dict[BaseTypeName, BaseTypeName] = {
    BOOL: UINT8, INT8: UINT8, INT16: UINT16, INT32: UINT32, INT64: UINT64,
    UINT: UINT, UINT8: UINT8, UINT16: UINT16, UINT32: UINT32, UINT64: UINT64,
}

# 整数`/`、`%`的运行库助手后缀（按运算类型，见.ai_changes/0.1/226二.2）：
# 生成的C是`viola$lang$intDiv<int32>(a, b, ctor, file, line, listener)`与
# `viola$lang$intMod<int32>`（实现在runtime.h的static inline函数里，零除时抛
# viola.lang.exception.ZeroDivisionError）。表的键覆盖INT_TYPES的全部整型
# （SIZE_T与INT分别是UINT64/INT32的别名，同一个对象，故不需要单独列出）；
# 取不到后缀时按原样生成中缀除法（保守回退，不新造一个不存在的函数名）。
_INT_DIV_FUNC_SUFFIX: dict[BaseTypeName, str] = {
    INT8: "int8", INT16: "int16", INT32: "int32", INT64: "int64",
    UINT8: "uint8", UINT16: "uint16", UINT32: "uint32", UINT64: "uint64",
}

# 零除异常类的候选名（viola.lang.exception.ZeroDivisionError，见.ai_changes/0.1/226二.2）
ZERO_DIVISION_ERROR_CLASS_NAMES: tuple[str, ...] = (
    "ZeroDivisionError", "viola.lang.exception.ZeroDivisionError")

# 浮点->整型转换的运行期检查（见.ai_changes/0.1/232三）。NaN时抛ValueError、
# 无穷/越界时抛OverflowError（均与CPython分族一致），两条文案与CPython逐字相同。
VALUE_ERROR_CLASS_NAMES: tuple[str, ...] = (
    "ValueError", "viola.lang.exception.ValueError")
OVERFLOW_ERROR_CLASS_NAMES: tuple[str, ...] = (
    "OverflowError", "viola.lang.exception.OverflowError")
FLOAT_INT_NAN_MESSAGE: str = "cannot convert float NaN to integer"
FLOAT_INT_INFINITY_MESSAGE: str = "cannot convert float infinity to integer"

# 浮点->整型运行库助手的后缀（按**目标**整型，见runtime.h的floatToInt*助手）：
# 键覆盖8个目标整型（int/int32、uint/uint32、size_t/uint64是同一对象，别名自动
# 命中）；取不到后缀时不做转换（按原样生成）。bool不在此列（C的浮点->_Bool是
# "非零即真"，无UB，不需要检查）。
_FLOAT_INT_CONVERT_SUFFIX: dict[BaseTypeName, str] = {
    INT8: "int8", INT16: "int16", INT32: "int32", INT64: "int64",
    UINT8: "uint8", UINT16: "uint16", UINT32: "uint32", UINT64: "uint64",
}

# 与runtime.h助手同一套边界（两侧都取开区间，边界值在double中精确可表示），
# 供折叠期的"可判定转换"检查用：!(lo < value < hi)即越界。判据取**转换结果
# 可表示**：向零截断后的值落在目标类型范围内才通过（int8的-128.5得-128、
# uint8的-0.5得0，都通过），与C的转换定义域（C11 6.3.1.4）一致。int64的
# 下界-(2^63)-2048是"比-2^63小的第一个double"，故value > 下界等价于
# value >= -2^63。
_FLOAT_INT_CONVERT_BOUNDS: dict[BaseTypeName, tuple[float, float]] = {
    INT8: (-129.0, 128.0),
    INT16: (-32769.0, 32768.0),
    INT32: (-2147483649.0, 2147483648.0),
    INT64: (-9223372036854775808.0 - 2048.0, 9223372036854775808.0),
    UINT8: (-1.0, 256.0),
    UINT16: (-1.0, 65536.0),
    UINT32: (-1.0, 4294967296.0),
    UINT64: (-1.0, 18446744073709551616.0),
}


def float_int_convert_target_suffix(source: TypeName, target: TypeName) -> Optional[str]:
    """判断是否为浮点->整型的转换；是则返回运行库助手的后缀（见.ai_changes/0.1/232三）。

    源类型须是基本浮点型（float/float32、double/float64、float128/long_double），
    目标须是8个整型之一。整型之间的转换（回绕）与浮点之间的转换都不在此列。
    """
    if _fold_float_rank(source) is None:
        return None
    if not isinstance(target, BaseTypeName):
        return None
    return _FLOAT_INT_CONVERT_SUFFIX.get(target)


def float_int_constant_error(value: float, target: BaseTypeName) -> Optional[str]:
    """折叠期判定"浮点常量->目标整型"是否失败；失败时给出带值/目标的消息（否则None）。

    与运行库助手同一口径（NaN/无穷/越界），供"能判定的按编译错误报出"用
    （见.ai_changes/0.1/232三）：NaN/inf给CPython的对应文案，越界给"值+目标类型"。
    """
    if math.isnan(value):
        return f"{FLOAT_INT_NAN_MESSAGE} (target type {target.self_name})."
    if math.isinf(value):
        return f"{FLOAT_INT_INFINITY_MESSAGE} (target type {target.self_name})."
    low, high = _FLOAT_INT_CONVERT_BOUNDS[target]
    if not (low < value < high):
        # 与运行库助手同一文案（见runtime.h的floatToInt*助手），值本身由报错
        # 处的源码行给出
        return f"float value out of range for {target.self_name}."
    return None


def const_float_value(expr: "Expression") -> Optional[float]:
    """求编译期可判定的浮点表达式的值（含写不成字面量的inf/NaN）。

    供折叠期的转换检查用（见float_int_constant_error）：优化把能写成字面量的
    浮点运算都折成了FloatLiteral，但**写不成字面量**的结果（除以0得inf/NaN、
    溢出到inf）会保持为复合表达式（见_fold_float_op），本函数把这类表达式的值
    也算出来，使`(as int32)nan`（nan=0.0/0.0的常量局部量）能在编译期报错。

    只处理值可判定的形状：浮点/整型/布尔字面量、括号、一元正负号、二元
    + - * / %（C的语义，除零得inf/NaN、fmod定义域错误得NaN）。long double
    （rank>2）返回None：Python的double表示不了80位扩展精度，据此判定会与
    运行期不一致（_fold_float_op同样不折叠该等级）。
    """
    rank: Optional[int] = _fold_float_rank(expr.return_type)
    if rank is None or rank > 2:
        return None
    if isinstance(expr, BracketsOp):
        return const_float_value(expr.inner_expression)
    if isinstance(expr, FloatLiteral):
        return _fold_round_float(float(expr.value), rank)
    if isinstance(expr, IntegerLiteral):
        return float(expr.value)
    if isinstance(expr, BoolLiteral):
        return 1.0 if expr.value else 0.0
    if isinstance(expr, (NegativeOp, PositiveOp)):
        inner: Optional[float] = const_float_value(expr._expr_list[0])
        if inner is None:
            return None
        return -inner if isinstance(expr, NegativeOp) else inner
    if isinstance(expr, BinaryMathOp) and expr._call_op is None:
        left: Optional[float] = const_float_value(expr._expr_list[0])
        right: Optional[float] = const_float_value(expr._expr_list[1])
        if left is None or right is None:
            return None
        op: Optional[str] = expr._op
        value: float
        if op == "+":
            value = left + right
        elif op == "-":
            value = left - right
        elif op == "*":
            value = left * right
        elif op == "/":
            if right == 0.0 or math.isnan(left) or math.isnan(right):
                # C的浮点除零：0/0与NaN得NaN，其余按符号得inf（不是错误）
                value = math.nan if (left == 0.0 or math.isnan(left) or math.isnan(right)) \
                    else math.copysign(math.inf, math.copysign(1.0, left) * math.copysign(1.0, right))
            else:
                value = left / right
        elif op == "%":
            # C的fmod：定义域错误（除数为0、被除数为inf）返回NaN
            value = math.nan if (right == 0.0 or math.isinf(left)) else math.fmod(left, right)
        else:
            return None
        if rank == 1 and not math.isnan(value) and abs(value) > _FOLD_FLOAT32_MAX:
            # float32的结果溢出为inf（C的类型语义；_fold_round_float对超范围值
            # 原样返回，因为它要的是"能否写成字面量"）
            value = math.copysign(math.inf, value)
        return _fold_round_float(value, rank)
    return None


def float_int_convert_text(value: "Expression", target: TypeName) -> Optional[str]:
    """获取把浮点值按目标整型转换的C文本（None表示不适用，调用方按原样渲染）。

    见.ai_changes/0.1/232三：浮点->整型（含隐式转换）在NaN/无穷/越界时须抛出与
    CPython一致的ValueError/OverflowError，故生成的C改走运行库助手
        viola$lang$floatToInt32((<值>), <ValueError的构造函数>,
                                <OverflowError的构造函数>, "<源文件>", 行号, listener)
    （实现见runtime.h；位置/构造函数由生成的调用点给出，与整数除法的助手同一
    做法）。**编译期可判定的常量转换不引入运行期调用**：
      - 值在范围内：按C的向零截断直接写成`(int32)(<值>)`（与改前文本相同）；
      - NaN/无穷/越界：按"能判定的按编译错误报出"抛出CompilerException。
    异常类的构造函数由named_exception_ctor_text给出（取不到时传NULL，运行库
    退回Exception基类；数值上仍与CPython分族一致——环境里没有该模块时那些类
    的C不会被链接）。
    """
    suffix: Optional[str] = float_int_convert_target_suffix(value.return_type, target)
    if suffix is None:
        return None
    if value.is_const:
        constant: Optional[float] = const_float_value(value)
        if constant is not None:
            error: Optional[str] = float_int_constant_error(constant, target)
            if error is not None:
                raise CompilerException(error, value.src_info)
            return f"({target.name})({value.text})"
    value_error: str = named_exception_ctor_text(value._symbol_table, VALUE_ERROR_CLASS_NAMES)
    overflow: str = named_exception_ctor_text(value._symbol_table, OVERFLOW_ERROR_CLASS_NAMES)
    return (f"viola$lang$floatToInt{suffix}(({value.text}), {value_error}, {overflow}, "
            f"{source_file_literal(value.src_info)}, {value.src_info.lineno}, listener)")


def float_int_convert_raw_text(source: TypeName, target: TypeName, value_text: str,
                               src_info: SourceInfo, symbol_table: SymbolTable) -> Optional[str]:
    """获取把一段**已在C层存在的**浮点值文本按目标整型转换的文本（不适用时None）。

    与float_int_convert_text同一口径（见.ai_changes/0.1/232三），供逐元素/逐成员的结构
    转换（数组对数组、元组对元组）用：那里的值没有对应的Expression（是
    `src->data[i]`、`src->$0`这样的文本），但同样是把浮点值写进整型槽位，NaN/无穷/
    越界时同样须抛出。这类元素值编译期不可判定，故一律走运行期助手。
    """
    suffix: Optional[str] = float_int_convert_target_suffix(source, target)
    if suffix is None:
        return None
    value_error: str = named_exception_ctor_text(symbol_table, VALUE_ERROR_CLASS_NAMES)
    overflow: str = named_exception_ctor_text(symbol_table, OVERFLOW_ERROR_CLASS_NAMES)
    return (f"viola$lang$floatToInt{suffix}(({value_text}), {value_error}, {overflow}, "
            f"{source_file_literal(src_info)}, {src_info.lineno}, listener)")


def convert_write_guard_names(cache: dict[int, tuple[str, str, str]], index: int,
                              symbol_table: SymbolTable) -> tuple[str, str, str]:
    """获取"转换成功才写回"守卫的三只局部量名（按成员下标缓存）。

    同一段取回/解包文本会随等待语句输出到多处（正常/退出/清理路径），名字必须
    每次渲染一致；调用方把名字放在表达式的字段里缓存（与CallOp的成员转换守卫
    同一惯例，见__init__）。三只名字分别是`$$exc`快照、listener快照与转换临时量。
    """
    names: Optional[tuple[str, str, str]] = cache.get(index)
    if names is None:
        names = ("$$_cvtExc$" + str(symbol_table.get_counter()),
                 "$$_cvtLexc$" + str(symbol_table.get_counter()),
                 "$$_cvt$" + str(symbol_table.get_counter()))
        cache[index] = names
    return names


def guarded_convert_write_lines(target_type: TypeName, target_text: str, converted: str,
                                extra_lines: list[str],
                                names: tuple[str, str, str]) -> list[str]:
    """生成"转换失败不写回退值"的成员写回代码（.ai_changes/0.1/250五的探索缺陷）。

    形状与statement.AssignStmt/CallOp._ret_convert_text的守卫一致：先转换进临时量，
    `$$exc`与listener槽位的双快照都未变才写入。extra_lines（元组成员置0等）只在
    成功写回时执行——失败时成员仍由源元组持有，由元组的析构归还。
    """
    exc_name, lexc_name, temp_name = names
    lines: list[str] = [
        f"{EXCEPTION_T} *{exc_name} = $$exc;",
        f"{EXCEPTION_T} *{lexc_name} = listener->exception;",
        f"{target_type.c_calling_name}{temp_name} = {converted};",
        f"if ($$exc == {exc_name} && listener->exception == {lexc_name}) {{",
        f"\t{target_text} = {temp_name};",
    ]
    for line in extra_lines:
        if line.strip() != "":
            lines.append("\t" + line)
    lines.append("}")
    return lines


def restore_convert_guard_text(convert_indices: list[int], index: int,
                               guard_name: str) -> tuple[list[str], list[str]]:
    """获取异步取回路径上成员转换短路的守卫前后缀（见233.txt二.1的答复"可以"）。

    与同步路径（CallOp._ret_convert_text、UnpackExpr.front_text）同一口径：
    被调方声明多个返回值、调用点按目标类型做浮点->整型转换时，第二个及以后的
    **带转换**成员以"转换序列开始时的异常缓存值未变"为守卫——第一条失败之后不再
    尝试后续转换，避免两次报告都发出、第二条按"后抛优先"抢成主异常、主消息不是
    第一条（见232.txt一.37/一.39：异步等待后的取回原先不短路，与同步不一致）。

    守卫文本按成员在序列中的位置给出：
    - 第一个转换成员：只需快照声明（本成员自身不带守卫，转换照常执行）；
    - 第二个及以后：`float_int_sync_exc_text`刷新缓存（本序列的唯一上报点是这些
      助手，带开关版本在关闭检查时整个消失）+ `if ($$exc == 快照)`包住本成员。

    用快照比较而不是"`$$exc`为空"：等待取回发生在展开路径/清理路径上时缓存本就
    非空（任务自身的异常或本语句早先的转换已在缓存里），那种情况下转换仍须执行。

    :param convert_indices: 本次取回里带转换的成员下标（升序，本函数只在下标数
        **不少于两个**时才有内容返回）。
    :param index: 本成员的下标。
    :param guard_name: 快照变量名（调用方统一建立，各成员共用）。
    :return: (前置行, 后置行)；不需要守卫时都是空表。
    """
    if len(convert_indices) < 2 or index not in convert_indices:
        return [], []
    if index == convert_indices[0]:
        return [f"{EXCEPTION_T} *{guard_name} = $$exc;"], []
    return [symbol_module.float_int_sync_exc_text(),
            f"if ($$exc == {guard_name}) {{"], ["}"]


# C语义下的**运算结果类型**：_fold_usual_arith给出的(位宽, 有无符号)与浮点等级
# 各自对应的Viola类型名（见BinaryMathOp._c_arith_type与.ai_changes/0.1/221二.4）。
# 取名与折叠侧_fold_int_literal/_fold_float_literal_text产出的字面量类型一致
# （32位为INT32、64位无符号为UINT64等）；这些名字与C类型一一对应，且按名称查
# _TO_STRING_HELPERS与别名（uint/int/float32/float64/long_double）落在同一行。
_FOLD_INT_TYPE: dict[tuple[int, bool], BaseTypeName] = {
    (32, True): INT32, (32, False): UINT32,
    (64, True): INT64, (64, False): UINT64,
}

_FOLD_FLOAT_TYPE: dict[int, BaseTypeName] = {1: FLOAT, 2: DOUBLE, 3: FLOAT128}

# 基本浮点型的转换等级：C的通常算术转换取等级高者（float < double < long double）
_FOLD_FLOAT_RANK: dict[BaseTypeName, int] = {
    FLOAT: 1, FLOAT32: 1,
    DOUBLE: 2, FLOAT64: 2,
    FLOAT128: 3, LONG_DOUBLE: 3,
}

# float（binary32）的最大有限值：超过它的值在C中为inf（无法写成字面量）
_FOLD_FLOAT32_MAX: float = 3.4028235677973366e+38


def _fold_int_info(t: TypeName) -> Optional[tuple[int, bool]]:
    """取基本整型的(位宽, 有无符号)；不是基本整型时返回None（该类型不折叠）。"""
    if not isinstance(t, BaseTypeName):
        return None
    return _FOLD_INT_INFO.get(t)


def _fold_float_rank(t: TypeName) -> Optional[int]:
    """取基本浮点型的转换等级；不是基本浮点型时返回None（该类型不折叠）。"""
    if not isinstance(t, BaseTypeName):
        return None
    return _FOLD_FLOAT_RANK.get(t)


def _fold_promote(info: tuple[int, bool]) -> tuple[int, bool]:
    """C的整型提升：比int窄的类型一律提升为int（见.ai_changes/0.1/205）。

    int能表示全部8/16位类型的值（无论有无符号），故提升目标恒为int32。
    """
    bits, signed = info
    return (32, True) if bits < 32 else info


def _fold_usual_arith(t1: TypeName, t2: TypeName) -> Optional[tuple]:
    """C的通常算术转换：给出两个操作数的公共运算类型（见.ai_changes/0.1/205）。

    浮点参与时取等级高者；均为整型时先各自提升，同符号取宽者，符号不同时有符号
    者更宽则取有符号（它能表示无符号者的全部值），否则取无符号。

    :param t1: 左操作数类型。
    :param t2: 右操作数类型。
    :return: ('f', 等级)或('i', 位宽, 有无符号)；任一类型不是基本数值类型
        （如ptr、枚举字面量、类对象）时返回None，表示不折叠、交由运行期。
    """
    rank1: Optional[int] = _fold_float_rank(t1)
    rank2: Optional[int] = _fold_float_rank(t2)
    if rank1 is not None or rank2 is not None:
        return "f", max(rank1 if rank1 is not None else 0, rank2 if rank2 is not None else 0)
    info1: Optional[tuple[int, bool]] = _fold_int_info(t1)
    info2: Optional[tuple[int, bool]] = _fold_int_info(t2)
    if info1 is None or info2 is None:
        return None
    bits1, signed1 = _fold_promote(info1)
    bits2, signed2 = _fold_promote(info2)
    if signed1 == signed2:
        return "i", max(bits1, bits2), signed1
    unsigned: tuple[int, bool] = (bits1, signed1) if not signed1 else (bits2, signed2)
    signed: tuple[int, bool] = (bits1, signed1) if signed1 else (bits2, signed2)
    if unsigned[0] >= signed[0]:
        return "i", unsigned[0], False
    return "i", signed[0], True


def _fold_operand(value: int | float, common: tuple) -> int | float:
    """把一个操作数按公共运算类型转换（取整或回绕），见.ai_changes/0.1/205。"""
    if common[0] == "f":
        return _fold_round_float(float(value), common[1])
    return _fold_int_value(int(value), (common[1], common[2]))


def _fold_own_value(expr: "Expression") -> Optional[int | float]:
    """按字面量的**自身类型**取它的值（见.ai_changes/0.1/221二.3）。

    C里每个操作数先按自己的类型取值、再做通常算术转换：`33554433.0f`在C里是
    float32的33554432.0f、`0.1f`是float32的0.10000000149011612。若直接按公共
    类型转换源字面量的Python值，就跳过了"按自身类型取整/舍入"这一步，折叠与
    运行期在"窄类型字面量与另一种类型混算"时不一致。

    :param expr: 操作数表达式。
    :return: 按自身类型转换后的值；不是数值字面量、类型不折叠、或该值在C里无法
        表示（如超出float范围的`1e40f`，C里是inf）时返回None（不折叠）。
    """
    value: Optional[int | float] = expr.value
    if not isinstance(value, (int, float)):
        return None
    rank: Optional[int] = _fold_float_rank(expr.return_type)
    if rank is not None:
        if rank <= 1 and abs(float(value)) > _FOLD_FLOAT32_MAX:
            # float（binary32）表示不了该值：C里这个字面量是inf，Python的double
            # 表示不了，不折叠
            return None
        return _fold_round_float(float(value), rank)
    info: Optional[tuple[int, bool]] = _fold_int_info(expr.return_type)
    if info is None:
        return None
    return _fold_int_value(int(value), info)


def _fold_int_value(value: int, info: tuple[int, bool]) -> int:
    """把整数按目标整型回绕：无符号按2^N取模，有符号取低位后解释为二补码。

    操作数、中间结果与最终结果都须经此转换：C的无符号运算按2^N取模、有符号溢出
    在目标平台上按二补码回绕，而Python的整数是任意精度（见.ai_changes/0.1/205）。
    """
    bits, signed = info
    masked: int = value & ((1 << bits) - 1)
    if signed and masked >= (1 << (bits - 1)):
        masked -= 1 << bits
    return masked


def _fold_round_float(value: float, rank: int) -> float:
    """按目标浮点类型舍入（float须按binary32舍入，见.ai_changes/0.1/205）。

    Python只有64位double，float32的运算结果若不显式舍入，折叠出的字面量与运行期
    赋给float变量的值可能不同。
    """
    if rank > 1:
        return value
    if math.isinf(value) or math.isnan(value) or abs(value) > _FOLD_FLOAT32_MAX:
        # 超出binary32范围或已是特殊值：C中为inf/NaN，无法写成字面量，
        # 由调用方按inf/NaN不再折叠
        return value
    try:
        return struct.unpack("f", struct.pack("f", value))[0]
    except (OverflowError, struct.error):
        return math.inf if value > 0 else -math.inf


def _fold_convert(value: int | float, t: TypeName) -> Optional[int | float]:
    """把折叠求出的值按类型t转换（等价于C的赋值转换）；t不折叠时返回None。

    用于把操作数先归一到它自己的类型（如移位运算里的左操作数）：源字面量的值
    总在其类型范围内，此转换是幂等的，仅作保险。
    """
    info: Optional[tuple[int, bool]] = _fold_int_info(t)
    if info is not None:
        return _fold_int_value(int(value), info)
    rank: Optional[int] = _fold_float_rank(t)
    if rank is None:
        return None
    return _fold_round_float(float(value), rank)


def _is_simple_div_operand(expr: "Expression") -> bool:
    """判断除法/取模的操作数是否为"求值不会上报异常"的简单形状。

    判据取**字面量或变量读取**（以及它们的一元运算，`-1`是NegativeOp套字面量、
    是最常见的除数写法；括号只表达结合方式，剥掉后再判）。属性读取（`obj.prop`
    背后可能是getter调用）、下标读取（其本身是CallOp）、函数调用等都不在此列：
    它们的求值可能上报异常，除数/被除数的承载临时量会停在初值0。

    本判据供"本次整数除法是否需要求值前异常快照"使用（见
    BinaryMathOp._div_needs_exc_guard与.ai_changes/0.1/226二.3）：原先的判据是
    "表达式图里出现了调用"，而属性读取与下标读取的调用节点在表达式里不一定
    可见，故按用户答复放宽为"不是字面量/变量读取就发守卫"。
    """
    while isinstance(expr, BracketsOp):
        expr = expr.inner_expression
    if isinstance(expr, (Literal, VariableRef)):
        return True
    if isinstance(expr, UnaryOperator):
        operands: list[Expression] = getattr(expr, "_expr_list", [])
        return len(operands) == 1 and _is_simple_div_operand(operands[0])
    return False


def _fold_trunc_div(a: int, b: int) -> int:
    """C的整数除法：向零截断（Python的//向下取整，负数上与C不同）。"""
    quotient: int = abs(a) // abs(b)
    return quotient if (a < 0) == (b < 0) else -quotient


def _fold_trunc_mod(a: int, b: int) -> int:
    """C的整数取模：结果符号随被除数（Python的%符号随除数），且满足a%b==a-a/b*b。"""
    return a - _fold_trunc_div(a, b) * b


def _int_pow_exact(base: int, exponent: int) -> int:
    """整数幂的精确值（见.ai_changes/0.1/215），与运行库的viola$lang$intPow同一口径。

    - 指数非负：Python整数的`**`在整数域精确求值（不经过double），故7**20这类
      结果不再丢失精度；
    - 指数为负：按整数截断的确定值——|base|>1给0、base为1给1、base为-1按指数
      奇偶给±1（运行库同）。
    超出int64/uint64的结果由调用方报"Integer constant expression out of range"。
    """
    if exponent < 0:
        if base == 1:
            return 1
        if base == -1:
            return 1 if exponent % 2 == 0 else -1
        return 0
    return base ** exponent


def _fold_int_literal(src_info: SourceInfo, symbol_table: SymbolTable, value: int,
                      info: tuple[int, bool]) -> "IntegerLiteral":
    """按目标整型构造折叠结果的字面量（见.ai_changes/0.1/205）。

    字面量须同时带上两个信息：Viola的类型（供后续折叠按同一类型继续求值）与C的
    类型（生成的C里该常量的类型必须与被折叠的表达式一致，否则外层运算在C层会按
    另一种类型求值）。故：

    - 32位有符号：无后缀文本（C的int），按值定类型必为int32（值已被回绕到该范围）；
    - 64位有符号：i64后缀，C文本自身超过int32范围即是long long；
    - 32位无符号：u后缀（C的unsigned int），类型记为UINT32。无符号量若与int32
      的同值文本混用，外层比较会由无符号比较退化为有符号比较（见.ai_changes/0.1/205）；
    - 64位无符号：ull后缀（C的unsigned long long），类型记为uint64。
    """
    bits, signed = info
    if signed:
        if bits <= 32:
            return IntegerLiteral(src_info, symbol_table, str(value))
        return IntegerLiteral(src_info, symbol_table, f"{value}i64", "INT_N")
    if bits <= 32:
        return IntegerLiteral(src_info, symbol_table, f"{value}u", "UINT32")
    return IntegerLiteral(src_info, symbol_table, f"{value}ull", "SIZE_T")


def _fold_float_literal_text(value: float, rank: int) -> str:
    """浮点折叠结果的字面量文本：按目标等级补f/l后缀（见FloatLiteral）。"""
    if rank <= 1:
        return f"{value!r}f"
    if rank == 2:
        return f"{value!r}"
    return f"{value!r}l"


def store_retain_text(target_text: str, target_var: VariableName) -> str:
    """生成把值存入槽位（变量、返回值槽位）后对目标对象的一次retain。

    目标槽位自此持有一个对象，故计一次数；该槽位释放时递减并归零才析构
    （见.ai_changes/0.1/190）。与statement.store_retain_text同义，但本模块不能
    反向引用statement（后者引用本模块），故在此重复定义；两者的判据须一致：
    不持有其值的类型（非对象类型与借用类型，见type_holds_object）不计数，
    unsafe变量由用户手动管理内存、同样不计数（见.ai_changes/0.1/191第4条）。
    判据与statement.store_retain_text及本模块其它"槽位是否持有其值"的判定
    统一：借用类型（cpart结构体，如SyncPtr）原先按type.is_object被当作持有者，
    元组路径因此生成`refcount_inc(&(x)->$refCount)`而编译不过
    （见.ai_changes/0.1/209一.2f与探针p209cA_t2_tuple）。本函数的赋值值一律是
    容器成员的读取（元组成员），不存在statement侧由值表达式转交所有权的情形，
    故无对应参数。返回含前导换行的文本（无动作时为空）。
    """
    if not type_holds_object(target_var.type) or target_var.is_unsafe_managed:
        return ""
    return "\n" + retain_text(target_text)


def _is_base_value_type(t: TypeName) -> bool:
    """判断类型是否按基本类型（值类型）处理。

    枚举（EnumName）在C层即其基于类型，运算符直接使用C运算符，
    与基本类型同样处理（见.ai_changes/0.1/160）。
    """
    return isinstance(t, (BaseTypeName, EnumName))


# 比较运算符（左操作数的C运算符拼写）：这些运算符的操作数类型必须"可比"，
# 不同枚举类型之间据此定向拒绝（见_check_enum_operands）
_COMPARISON_OPERATORS: tuple[str, ...] = ("==", "!=", "<", ">", "<=", ">=")


def _is_wrapper_or_unsafe_class(t: Optional[TypeName]) -> bool:
    """类型是否为wrapper类或unsafe类的实例类型（见.ai_changes/0.1/244二.1）。

    `is_source_wrapper`也在判据里（见.ai_changes/0.1/244五·28）：编译器内置类
    （`string`/`file`/异常族/`Function`）以`is_wrapper=False`构造，
    `wrapper class string {...}`这类声明只把名字绑到内置类上——只查is_wrapper
    会漏掉**全部内建wrapper类型**（手册与答复(b)的例子里`async read(f)`、
    `text.lower()`、`a < b`、`string.fromInt(v)`正是这些）。
    """
    return isinstance(t, ClassName) and \
        (t.is_wrapper or t.is_unsafe or t.is_source_wrapper)


def call_touches_wrapper_object(expr: Optional["Expression"]) -> bool:
    """判断表达式是否为"涉及wrapper/unsafe类对象的调用"（见.ai_changes/0.1/244二.1）。

    异步语句的表达式是**调用**（含方法调用、构造、函数值调用、下标/运算符的
    重载调用）时，按CallOp.touches_wrapper_object判定；非调用表达式一律为假
    ——`async`用在非调用表达式上本就按无操作接受（同步执行，见手册"并发"一节），
    不存在"放到工作线程上执行"的问题。

    运算符的魔术方法调用：`a < b`（string）这类表达式的as_async正是转成内部
    的CallOp（见BinaryMathOp.as_async/UnaryMathOp.as_async），故按`_call_op`
    取同一份判据；`1 + 2`这类无重载调用的运算符其_call_op为空，不受影响。
    解包表达式（UnpackExpr）按被解包的调用判定。
    """
    while isinstance(expr, UnpackExpr):
        expr = getattr(expr, "_to_unpack", None)
        if expr is None:
            return False
    call: Optional[CallOp] = expr if isinstance(expr, CallOp) \
        else getattr(expr, "_call_op", None)
    if call is None:
        return False
    return call.touches_wrapper_object


def _check_enum_operands(left: TypeName, right: TypeName, op: str,
                         symbol_table: SymbolTable, src_info: SourceInfo) -> None:
    """操作数里出现**两个不同枚举类型**时给出定向错误。

    见.ai_changes/0.1/244二.4的答复"可以"（比较）与245二.5的答复"可以拒绝"
    （算术/位运算/移位）：枚举在C层即其基于类型，`enum Color{Red=1}`与
    `enum Mood{Happy=1}`的`c == m`、`c + m`原先静默编过（按基于类型比较/相加），
    而"不同枚举不能互相赋值"是既有口径（见EnumName.convertible_to）——同一对
    类型在运算符与赋值上口径不一致。
    只拒绝**两侧都是枚举且枚举不同**的运算：枚举与整型（其基于类型）的运算照旧
    （CPython的IntEnum同样可与int比较、相加）；相同枚举的两个值不受影响
    （位标志的`Flags.A | Flags.B`是常见写法）。
    """
    if not (isinstance(left, EnumName) and isinstance(right, EnumName)):
        return
    if left.name == right.name:
        return
    left_name: str = symbol_module.display_type_name(left, symbol_table)
    right_name: str = symbol_module.display_type_name(right, symbol_table)
    if op in _COMPARISON_OPERATORS:
        raise CompilerException(
            f"Enum {left_name} and enum {right_name} can not be compared "
            f"with '{op}': they are different enum types (compare each with its own "
            f"members, or cast it to its based type first).", src_info)
    raise CompilerException(
        f"Enum {left_name} and enum {right_name} can not be used together with "
        f"'{op}': they are different enum types (cast one of them to its based "
        f"type first, or operate on each with its own members).", src_info)


def implicit_cast_prefix(source: TypeName, target: TypeName) -> str:
    """获取从源类型赋给目标类型所需的显式C转换（如"(Base *)"）。

    Viola允许子类对象赋给父类（含object）类型的变量、形参、返回值、元组成员与
    数组元素，但C层是各自的指针类型，直接赋值会报-Wincompatible-pointer-types
    （见.ai_changes/0.1/159）。子类对象的C结构体以父类的完整布局开头（由编译器按
    "先父类属性、后子类属性"生成），故显式转换在C层是安全的；动态类型检查
    （viola$lang$convertibleTo按虚表判断）与虚表的使用都不受转换影响。

    数组与元组不在转换之列：元素类型不同的数组不能按指针重解释（由逐元素转换
    生成新数组处理，见.ai_changes/0.1/158），元组的各成员在构造处已按成员类型转换。

    :param source: 赋值来源的类型。
    :param target: 目标类型。
    :return: 需要的显式C转换文本，无需转换时为空串。
    """
    if not isinstance(source, ClassName) or not isinstance(target, ClassName):
        return ""
    if isinstance(source, (ArrayTypeName, TupleTypeName)) or isinstance(target, (ArrayTypeName, TupleTypeName)):
        return ""
    if not source.is_object or not target.is_object:
        return ""
    if source.c_calling_name == target.c_calling_name:
        return ""
    return f"({target.c_calling_name})"


def implicit_cast_text(value: "Expression", target: TypeName) -> str:
    """获取表达式赋给目标类型时的C文本。

    类类型的向上转型补显式C转换（见上）；浮点->整型改走运行期检查助手
    （见float_int_convert_text与.ai_changes/0.1/232三），其余类型原样。
    """
    converted: Optional[str] = float_int_convert_text(value, target)
    if converted is not None:
        return converted
    return implicit_cast_prefix(value.return_type, target) + value.text


def implicit_cast_value_text(value: "Expression", target: TypeName, text: str) -> str:
    """按implicit_cast_text的口径转换一段**已在C层存在的**值文本。

    见.ai_changes/0.1/246二.1/二.2：实参的值先在书写位置物化进临时量，随后各写入点
    只引用该临时量的**文本**（不再持有原表达式）——`$i = <转换>(临时量)`。
    转换口径与implicit_cast_text逐条一致，只把"值的文本"由调用方给出：

    - 常量（is_const）不物化（见CallOp._materialize_arg_positions），仍走
      implicit_cast_text以保留编译期折叠与越界报错（见float_int_convert_text）；
    - 其余走float_int_convert_raw_text（浮点->整型的运行期检查助手，NaN/无穷/
      越界时抛值域异常）与implicit_cast_prefix（类类型的向上转型补指针转换）。
    """
    if value.is_const:
        return implicit_cast_text(value, target)
    converted: Optional[str] = float_int_convert_raw_text(
        value.return_type, target, text, value.src_info, value._symbol_table)
    if converted is not None:
        return converted
    return implicit_cast_prefix(value.return_type, target) + text


def render_sync_arg_texts(args: list["Expression"], declared_args: list[TypeName],
                          temp_for: Callable[[int, TypeName], VariableName],
                          extra_report_text: str = "",
                          materialized: Optional[dict[int, str]] = None) -> tuple[list[str], str]:
    """渲染同步调用的实参文本，并把含"非调用形式上报助手"的实参提升为临时量。

    见.ai_changes/0.1/236（235.txt二.1的答复"按异步侧同一口径统一"）：实参里的
    浮点->整型转换、整数除法/取模助手原先**内联在被守卫的调用表达式内部**求值
    ——`if ($$exc == $$exc_before) { f(floatToInt32(...)); }` 里的助手在守卫
    求值之后才执行，本次上报的异常对守卫不可见，被调方仍带着助手给出的失败值
    （NaN/越界->0、除零->0）执行完（实测`worker((as int32)anan(0.0))`打印
    "called x=0"）；对照形状`worker(boomInt())`（实参是抛异常的调用）本就被
    正确短路——普通嵌套调用会被提升为临时量并在其调用点做同步，`$$exc`因此
    刷新，守卫看到差异。

    修法：把这类实参在守卫**之前**求值到临时量，随后按助手名补一次异常同步
    （判据与异步调用点的入队前同步同源，见symbol.non_call_report_sync_text）：

        $$_arg$N = viola$lang$floatToInt32((值), ..., listener);
        <异常同步，仅浮点->整型时用带开关版本>
        if ($$exc == $$exc_before) { f($$_arg$N, ...); }

    只有渲染文本里真的出现助手名时才提升：普通实参（含嵌套调用、常规隐式
    转换）的产物逐字节不变。实参个数超出声明表时（由后续检查报出）不提升，
    保持原文本以免按错误类型建立临时量。

    **实参的子表达式前代码同样要同步**（探索会话的agFix236发现）：元组/数组
    字面量与更新式实参的转换助手由子表达式自己的front_text输出（
    `$$_tup->$1 = floatToInt32(...)`），那段文本在守卫**之前**、写在调用点
    收集的children_front_text里，不在实参文本里——只提升实参文本的话，守卫
    同样看不到它（实测`takeTup((1, (as int32)anan(0.0)))`仍执行被调方）。
    故调用方把这段已渲染文本经extra_report_text传入，本函数按**提升与子
    前代码的并集**给一次同步（同步排在提升之后，两者都在守卫之前）。

    调用方（CallOp.front_text、super构造初始化语句）各自提供临时量工厂：
    临时量名按实参下标取一次、跨多次渲染稳定（见CallOp._arg_hoist_temp）。

    **已物化的实参**（见.ai_changes/0.1/245二.4的答复"可以物化到临时量"）：关键字
    实参的值在调用方按**书写顺序**读进临时量（见CallOp._materialize_kwargs_text），
    其下标经materialized传入（下标 → 临时量名）。这些位置的实参文本取物化后的
    临时量名，不再在此重新渲染，也不再提升——物化赋值本身在守卫之前、其上报
    助手由调用方并进extra_report_text扫描（物化文本在那里）。

    :param args: 实参表达式表（已按形参顺序）。
    :param declared_args: 被调方形参类型表（与args按位置对齐）。
    :param temp_for: 按（实参下标, 形参类型）给出提升用临时量的工厂。
    :param extra_report_text: 实参子表达式已渲染的前代码（含助手时一并同步）。
    :param materialized: 已物化的实参（下标 → 临时量名，见上）。
    :return: (实参文本表, 提升文本)；提升文本为空串表示没有实参需要提升、
        也没有子前代码需要同步。
    """
    texts: list[str] = []
    hoists: list[str] = []
    for i, arg in enumerate(args):
        rendered: Optional[str] = materialized.get(i) if materialized is not None else None
        if rendered is not None:
            # 已在书写位置物化：文本即临时量名（见上）
            texts.append(rendered)
            continue
        if i < len(declared_args):
            rendered = implicit_cast_text(arg, declared_args[i])
            if symbol_module.non_call_report_sync_text(rendered) != "":
                temp: VariableName = temp_for(i, declared_args[i])
                hoists.append(f"{temp.type_name_pair_calling} = {rendered};")
                texts.append(temp.name)
                continue
        else:
            rendered = arg.text
        texts.append(rendered)
    hoist_text: str = "\n".join(hoists)
    scan: str = hoist_text + ("\n" + extra_report_text if extra_report_text != "" else "")
    sync: str = symbol_module.non_call_report_sync_text(scan)
    parts: list[str] = []
    if hoist_text != "":
        parts.append(hoist_text)
    if sync != "":
        parts.append(sync)
    return texts, "\n".join(parts)


def is_pointer_castable_class(t: TypeName) -> bool:
    """判断类型是否为可按目标类型补一次显式C转换的普通类类型（不含数组与元组）。

    普通类类型在C层都是指针，向上转换（子类赋给父类）只需一次指针转换，元素
    与成员的写入处据此补转换（见implicit_cast_text与.ai_changes/0.1/159）；数组与
    元组的元素类型/成员类型不同时不能按指针重解释（见.ai_changes/0.1/158、209）。
    """
    return isinstance(t, ClassName) and not isinstance(t, (ArrayTypeName, TupleTypeName)) and t.is_object


def needs_array_conversion(source: TypeName, target: TypeName) -> bool:
    """判断数组值赋给目标数组类型时是否需要逐元素转换（见.ai_changes/0.1/158）。

    元素类型相同（含int/int32这类同一类型的不同名字）时不需要；空数组字面量的
    元素类型由调用方推断，也不在此转换。

    :param source: 赋值来源的类型。
    :param target: 目标类型。
    :return: 是否需要逐元素转换。
    """
    if not isinstance(source, ArrayTypeName) or not isinstance(target, ArrayTypeName):
        return False
    if isinstance(source, EmptyArrayTypeName) or isinstance(target, EmptyArrayTypeName):
        return False
    return source.element_type != target.element_type


def _is_untyped_empty_array(value: "Expression") -> bool:
    """判断值是否为"元素类型未知的空数组字面量"（见.ai_changes/0.1/264五·D25）。

    顶层空字面量`[]`的类型是EmptyArrayTypeName；嵌套空字面量树（`[[]]`、
    `[[], []]`）的类型是元素为空字面量的数组。两者都没有可用来分配数据的
    元素类型，赋给非数组目标（`ptr`/`object`）时无法生成C，须给普通编译错误。
    """
    # 括号透明（语言各处的括号都只表达结合方式，见.ai_changes/0.1/264五·D34）：
    # `([])`、`(([]))`与`[]`同义
    value = _strip_brackets_operand(value)
    if not isinstance(value, ArrayRef):
        return False
    if isinstance(value.return_type, EmptyArrayTypeName):
        return True
    return value.is_empty_literal_tree() and not type_is_fully_concrete(value.return_type)


def _empty_tree_array_length(value: "Expression") -> Optional[int]:
    """空字面量树作为数组接收者时的长度（不是该形状时None，见.ai_changes/0.1/264五·D27）。

    `[]`的长度为0；`[[]]`、`[[], []]`等嵌套空字面量树的外层长度就是元素个数
    （元素本身是空数组，长度与未知的元素类型无关）。第264轮起`[].length()`折叠
    为0，嵌套空树同理折叠为已知长度；改前`[[]].length()`在方法解析处报
    `Element type not specified`。
    """
    # 括号透明：`([[], []]).length()`与该字面量本身同义（.ai_changes/0.1/264五·D34）
    value = _strip_brackets_operand(value)
    if not isinstance(value, ArrayRef):
        return None
    if isinstance(value.return_type, EmptyArrayTypeName):
        return 0
    if value.is_empty_literal_tree() and not type_is_fully_concrete(value.return_type):
        return len(value._values)
    return None


def needs_tuple_conversion(source: TypeName, target: TypeName) -> bool:
    """判断元组值赋给目标元组类型时是否需要逐成员转换（见.ai_changes/0.1/210二.3a）。

    成员类型一致（含int/int32这类同一类型的不同名字）时不需要；成员个数不同的
    元组之间不做转换（由调用方的类型检查报出）。

    :param source: 赋值来源的类型。
    :param target: 目标类型。
    :return: 是否需要逐成员转换。
    """
    if not isinstance(source, TupleTypeName) or not isinstance(target, TupleTypeName):
        return False
    if len(source.types) != len(target.types):
        return False
    return any(s != t for s, t in zip(source.types, target.types))


def convert_array_argument(value: "Expression", target: TypeName, symbol_table: SymbolTable) -> "Expression":
    """数组元素类型不同时，把值表达式包装为逐元素转换（见.ai_changes/0.1/158）。

    数组在C层是带元素类型的结构体指针（如int32$$array与int64$$array），元素类型
    不同的数组直接赋值/传参只是把同一块内存按目标元素类型重解释（更宽的元素类型
    会读到缓冲之外）。数据不可变，故按目标元素类型复制并转换出一个新数组
    （ArrayConvertExpr）。

    数组字面量不在此处理：其元素类型在解析结果确定后可直接按目标类型改写
    （见ArrayRef.set_inferred_element_type），无需复制。

    元组字面量同样按目标成员类型改写（见TupleRef.set_inferred_member_types）：
    元组在C层也是带成员类型的结构体指针，成员类型不同的元组字面量直接赋值/传参
    只是把同一块内存按目标成员类型重解释（如int32成员按int64读取），原先静默
    给出错值。本函数是"按目标类型适配值表达式"的统一入口（变量声明/赋值、实参
    适配都经此），故元组字面量的改写入口也放在这里（见.ai_changes/0.1/209）。

    **非字面量**的元组值（变量、调用结果等）不能改写（值已存在），成员类型不同时
    按成员逐个转换出新元组（见TupleConvertExpr与.ai_changes/0.1/210二.3a）：原先也是
    按目标成员类型重解释同一块内存，`(int32, int32) b = a;`（a为(int64, int64)）
    静默得到错值。

    :param value: 值表达式。
    :param target: 目标类型。
    :param symbol_table: 符号表。
    :return: 需要转换时返回转换表达式，否则返回原表达式。
    """
    source: TypeName = value.return_type
    # 括号透明：`([])`、`(([[1], []]))`与字面量本身同义（.ai_changes/0.1/264五·D34）。
    # 形状判断一律用剥掉括号的节点，推断结果写回同一个字面量对象（括号节点的
    # return_type 委托给内层，故外层文本随之使用新类型）。
    literal: Expression = _strip_brackets_operand(value)
    # 数组字面量按目标元素类型推断（见.ai_changes/0.1/264五·D25）。声明/赋值/实参
    # 各入口原先各自调用infer_array_literal_element_type，但**对象更新项**
    # （`c => { .n = []; }`）只经本函数适配，空字面量因此保持未知元素类型、
    # 渲染成不存在的C类型`viola$lang$empty$$array`（实测C阶段"use of undeclared
    # identifier"）。此处统一补上（幂等）；目标不是数组时（`ptr p; p = [];`、
    # `object o = [];`）空字面量没有可用元素类型，给出普通编译错误而不是生成
    # 坏C。
    if isinstance(literal, ArrayRef):
        if isinstance(target, ArrayTypeName):
            literal.set_inferred_element_type(target.element_type)
        elif _is_untyped_empty_array(literal) and not isinstance(target, ArrayTypeName):
            # 文案补充目标类型与可用写法（见.ai_changes/0.1/265二.8/二.10）：
            # `pick([])`（pick只有int32形参）、`ptr p; p = [];`原先只报内部口径的
            # "Element type not specified"，看不出是哪个目标拒收了空字面量，
            # 也不知道该写什么。保留原句作前缀（既有负向用例按片段匹配）。
            # 目标是自动推断（丢弃变量`_ = [];`的AutoTypeName）时用户并没有写
            # "auto"，点名目标只会显示内部写法，改为"此处没有元素类型"。
            if isinstance(target, AutoTypeName):
                raise CompilerException(symbol_module.EMPTY_ARRAY_NO_ELEMENT_TYPE_MESSAGE,
                                        literal.src_info)
            if isinstance(target, TupleTypeName) and len(target.types) == 0:
                # 267.txt二.8：`() x = [];`——空元组值没有成员，空数组字面量也
                # 没有元素类型；按建议补元素类型并不能修正"零成员元组不是数组"，
                # 直接给出定向文案（数组写法见例子）。
                raise CompilerException(
                    "Can not initialize a value of type () with the empty array literal: "
                    "a zero-member tuple has no elements (write an array type instead, "
                    "e.g. `()[] a = [];`).", literal.src_info)
            raise CompilerException(
                f"Element type not specified: the empty array literal can not be "
                f"converted to {symbol_module.display_type_name(target, symbol_table)} "
                f"(write the array type explicitly, e.g. `int32[] a = [];`).",
                literal.src_info)
    if isinstance(literal, TupleRef) and isinstance(target, TupleTypeName):
        # 成员类型与目标一致时不改写，生成代码与原先逐字节相同；但仍调用一次
        # 推断，把期望成员类型下推给嵌套的空数组字面量（见.ai_changes/0.1/264五·D18）
        if source == target:
            literal.set_inferred_member_types(target.types)
            return value
        if literal.set_inferred_member_types(target.types):
            return value
        # 改写失败（成员不能按目标成员类型改写，如成员自身是数组而元素类型不同）：
        # 落到下面的逐成员转换，由它给出明确的结果或报错
    if needs_tuple_conversion(source, target):
        # 成员类型不同的元组值按目标成员类型逐成员转换（见.ai_changes/0.1/210二.3a）。
        # 与数组同理：直接赋值/传参只是把同一块内存按目标成员类型重解释
        if not source.convertible_to(target, symbol_table.symbols):
            # 成员类型不可转换：保持原表达式，由调用方的类型检查报出
            return value
        return TupleConvertExpr(value.src_info, symbol_table, value, target)
    if not needs_array_conversion(source, target):
        return value
    if not source.convertible_to(target, symbol_table.symbols):
        # 元素类型不可转换：保持原表达式，由调用方的类型检查报出
        return value
    return ArrayConvertExpr(value.src_info, symbol_table, value, target)


def _is_direct_value_expression(value: "Expression") -> bool:
    """判断表达式是否为"文本本身即有效值、无需物化"的直接值（含括号包裹）。

    变量引用、字面量、数组/元组字面量等`ValueRef`的值文本独立于返回值目标；
    括号（`BracketsOp`）只改变文本的括号层级，求值语义是透明的，故括号包裹的
    直接值同样是直接值。只认`ValueRef`时，`(p) => { ... }`、`(a)`这类更新/转换
    的源会被当作"需要物化的表达式"：源临时量经`set_returns`建立，而括号内的
    变量引用的`set_returns`返回True却不产生任何写入——临时量保持NULL，更新式
    在空源上执行（`null receiver: cannot apply the object update form to a null P`，
    见.ai_changes/0.1/256五·D256-3）。
    """
    current: Expression = value
    while True:
        try:
            inner: Optional["Expression"] = getattr(current, "inner_expression", None)
        except (IndexError, CompilerException):
            # 未完成的括号（构造中途）不按直接值处理：调用方走原有物化路径，
            # 由既有检查报"Operator is not finished"
            return False
        if inner is None:
            return isinstance(current, ValueRef)
        current = inner


class Expression(CompilingItem, ABC):
    """表达式抽象基类。

    所有表达式节点（字面量、变量引用、运算符、函数调用等）的基类，
    定义了编译器生成 C 代码所需的核心接口。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        """初始化表达式。

        Args:
            src_info: 源代码位置信息，用于错误报告。
            symbol_table: 符号表。
        """
        super().__init__(src_info)
        self._returns: list[VariableName] = []
        self._symbol_table: SymbolTable = symbol_table

    @abstractmethod
    def as_async(self) -> "Expression":
        """将此表达式转换为异步版本。

        Returns:
            异步版本的表达式。
        """
        pass

    def set_discard_returns(self) -> None:
        """为丢弃返回值的异步调用建立返回值目标（见.ai_changes/0.1/138）。

        仅异步调用（CallOp）需要：其返回值由工作线程写入调用方分配的返回
        元组，没有返回值目标时入队的rets为NULL。其余表达式无此问题。
        丢弃目标所持有的对象无需单独的释放代码：它由返回元组持有，等待之后
        随返回元组的释放一并销毁（见.ai_changes/0.1/192）。
        """
        pass

    @property
    def deferred_release_text(self) -> Optional[str]:
        """获取异步调用在等待（waitListener）之后释放的编译器临时对象。

        仅异步调用（CallOp）有这类对象（实参元组、闭包实参元组与返回元组），
        其余表达式无此问题（见.ai_changes/0.1/192）。
        """
        return None

    @abstractmethod
    def as_inline(self, inline_mapping: dict[str, str]) -> "Expression":
        """将表达式内联化，用于函数内联展开。

        Args:
            inline_mapping: 变量名到新名称的映射，确保内联后变量名不冲突。

        Returns:
            内联化后的表达式。
        """
        pass

    @abstractmethod
    def check_tail_recursive(self, func_name: str) -> "Expression":
        """检查是否为尾递归调用，如果是则转换为 TailRecursiveCall。

        Args:
            func_name: 当前函数名称。

        Returns:
            如果是尾递归调用则返回 TailRecursiveCall，否则返回自身。
        """
        pass

    @property
    @abstractmethod
    def front_text(self) -> Optional[str]:
        """生成需要在调用之前放置的 C 代码文本。

        Returns:
            C 代码文本，如果没有则返回 None。
        """
        pass

    @property
    @abstractmethod
    def global_init_text(self) -> Optional[str]:
        """生成需要在全局初始化区域的 C 代码文本。

        Returns:
            全局初始化 C 代码文本，如果没有则返回 None。
        """
        pass

    @property
    @abstractmethod
    def head_text(self) -> Optional[str]:
        """生成需要在函数头部（变量声明区域）放置的 C 代码文本。

        Returns:
            头部声明 C 代码文本，如果没有则返回 None。
        """
        pass

    @property
    @abstractmethod
    def inline_mapping(self) -> dict[str, str]:
        """获取内联化过程中产生的变量名映射表。

        Returns:
            原始变量名到内联化后变量名的映射字典。
        """
        pass

    @abstractmethod
    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Expression":
        """用具体类型参数实例化泛型表达式。

        Args:
            type_args: 泛型参数到具体类型的映射。

        Returns:
            实例化后的表达式。
        """
        pass

    @property
    def is_const(self) -> bool:
        """判断表达式是否为编译时常量。

        Returns:
            是否为常量，默认为 False。
        """
        return False

    @property
    def listener_name(self) -> Optional[str]:
        """获取异步调用时监听器的变量名。

        Returns:
            监听器名称，默认为 None 表示非异步。
        """
        return None

    @property
    def has_async_wait(self) -> bool:
        """获取本表达式（含子表达式）是否在求值内部立即等待了异步任务。

        用于复合值（对象更新表达式）的写入守卫：内部任务失败时，整个赋值
        目标保持旧值（见.ai_changes/0.1/251二.3与statement的写入分支）。
        """
        return False

    def async_wait_lines(self, returns: Optional[list[VariableName]] = None) -> list[str]:
        """生成本表达式"入队后立即等待并取回返回值"的代码（见.ai_changes/0.1/142）。

        表达式的值被立即使用时（如更新表达式的源、数组元素类型转换的源）必须
        等待异步调用完成，不能推迟到所在块的末尾。

        :param returns: 返回值目标（其值由返回元组承载）；无返回值目标时不生成复制。
        :return: 需要输出的代码行（非异步表达式返回空列表）。
        """
        if self.listener_name is None:
            return []
        lines: list[str] = []
        if self.wait_text is not None:
            lines.append(self.wait_text)
        restores: list[str] = []
        if returns is not None:
            for var in returns:
                restore_text: Optional[str] = self.restore_text(var)
                if restore_text is not None:
                    restores.append(restore_text)
        if restores and self.restore_scope_needed:
            # 转换短路的快照声明随取回代码输出到多个等待点，各点同一C作用域，
            # 自带花括号成域（见restore_scope_needed）
            restores = ["{"] + restores + ["}"]
        # 返回值复制以"本次调用已执行"为条件：调用没执行（实参失败、未入队）
        # 时跳过；执行了则照常复制，任务失败也复制（含部分返回值，开发疑问
        # 记录253二.2回退了251的"整体不写"）。任务一个返回值都没写时源临时量
        # 保持初值NULL，后续的逐元素/逐成员转换各自带NULL守卫
        # （探针agExpl251A/p04/p06/p32）。
        if len(restores) > 0:
            executed_name: str = f"{self.listener_name}$$_executed"
            lines.append(f"if ({executed_name}) {{")
            lines.extend("\t" + line for line in restores)
            lines.append("}")
        # 实参元组/返回元组等临时对象的释放必须晚于取回，且不受任务成败影响
        # （见.ai_changes/0.1/192、251）：失败路径同样要归还
        deferred_release: Optional[str] = self.deferred_release_text
        if deferred_release is not None:
            lines.append(deferred_release)
        return lines

    @property
    def wait_text(self) -> Optional[str]:
        """获取异步调用的等待代码（非异步表达式为None）。"""
        return None

    # 异步取回路径上"成员转换短路"的快照变量名（见restore_convert_guard_text）：
    # 只在取回里有两个及以上带浮点->整型转换的成员时才建立，故默认为None
    _conv_exc_name: Optional[str] = None

    @property
    def restore_convert_indices(self) -> list[int]:
        """获取异步取回里带浮点->整型转换的成员下标（无则空表，见233.txt二.1）。

        与restore_text按目标变量逐个取回同一顺序：下标按目标声明顺序升序，
        守卫文本（restore_convert_guard_text）据此判定"第几个转换成员"。
        """
        return []

    def _restore_convert_guard(self, index: int) -> tuple[list[str], list[str]]:
        """获取本成员取回代码的转换短路守卫前后缀（不需要时都是空表）。"""
        indices: list[int] = self.restore_convert_indices
        if len(indices) < 2 or index not in indices:
            return [], []
        if self._conv_exc_name is None:
            self._conv_exc_name = "$$convExc$" + str(self._symbol_table.get_counter())
        return restore_convert_guard_text(indices, index, self._conv_exc_name)

    @property
    def restore_scope_needed(self) -> bool:
        """取回代码是否需要自带一层花括号（见233.txt二.1与.ai_changes/0.1/234）。

        异步等待的取回代码会输出到**多个等待点**（正常路径的等待、退出路径与
        清理路径的等待，见CallOp.restore_text），各点位于函数体的同一C作用域；
        成员转换短路的快照声明（`$$convExc$N`）随取回代码逐点输出，不带作用域
        会重复定义（C报redefinition）。需要守卫时由输出方用`{`/`}`把该监听器的
        取回整段包起（Statement.restore_listeners与async_wait_lines）。
        250起每个带转换的成员都声明"转换成功才写"的守卫局部量（见
        guarded_convert_write_lines），故**一个**转换成员也需要这层作用域。
        """
        return len(self.restore_convert_indices) > 0

    def restore_text(self, var: VariableName) -> Optional[str]:
        """生成等待之后把返回元组成员复制到目标变量的代码（非异步表达式为None）。"""
        return None

    @abstractmethod
    def optimize(self) -> "Expression":
        """对表达式进行优化（常量折叠等）。

        Returns:
            优化后的表达式。
        """
        pass

    @property
    @abstractmethod
    def outer_text(self) -> Optional[str]:
        """生成需要在函数外部（全局作用域）放置的 C 代码文本。

        Returns:
            外部 C 代码文本，如果没有则返回 None。
        """
        pass

    @property
    @abstractmethod
    def release_text(self) -> Optional[str]:
        """生成用于释放表达式所分配内存的 C 代码文本。

        处理引用计数检查和 free() 调用。

        Returns:
            释放内存的 C 代码文本，如果没有则返回 None。
        """
        pass

    @property
    @abstractmethod
    def return_type(self) -> TypeName:
        """获取表达式的返回类型。

        Returns:
            表达式的类型名称。
        """
        pass

    @property
    def _own_declared_temporaries(self) -> list[VariableName]:
        """获取本表达式自身（不含子表达式）经head_text声明的临时变量。"""
        return []

    # 本表达式自身在**实参位置**上"转交所有权"的临时变量（默认无，见
    # declared_temporaries与CallOp._own_arg_temporaries）。
    #
    # 与_own_declared_temporaries同为"本表达式自身（不含子表达式）"的登记，二者
    # 分开是因为**嵌套**的调用也要各自登记自己实参位置上的临时量：调用图的遍历
    # 在下面按节点取用本属性，故嵌套层的转交临时量（如dirname(join([...]))中
    # join的数组字面量实参）同样被收进所属语句的释放集合，原先只登记顶层调用的
    # 那一份（见.ai_changes/0.1/210二.4）。
    #
    # 按**类属性**给出默认空元组（而非property）：遍历要对表达式图的每个节点取
    # 一次，property会为每个节点多出一次函数调用，与_is_expression的按类缓存
    # 同一理由（见.ai_changes/0.1/207五.10）。
    _own_arg_temporaries: tuple[VariableName, ...] = ()

    @property
    def declared_temporaries(self) -> list[VariableName]:
        """获取该表达式及其子表达式经head_text声明的临时变量。

        供函数级统一释放使用（见.ai_changes/0.1/191）：这些变量若在声明之后再未
        被使用，不会出现在任何语句的used_variables中，也就不会进入"最后一次
        使用"的释放点，只分配不释放。

        除各节点自身声明的临时变量（_own_declared_temporaries）外，还收下各
        节点**实参位置**上转交所有权的临时变量（_own_arg_temporaries，见
        CallOp）：这些临时量不在used_variables中（见transfers_ownership），
        须由所属语句的临时变量释放归还，且**每一层调用**都要归还自己实参位置上
        的那一份——只在顶层调用归还时，嵌套调用（如dirname(join([...]))）的数组
        字面量实参每轮泄漏一份（见.ai_changes/0.1/210二.4）。

        遍历跳过_parent_item（父级引用会使遍历沿语句树向上走）与几个"上下文"
        字段（源位置、符号表、变量状态表：它们不是表达式子树的一部分，其中的
        表达式不属于本表达式的子表达式）。

        判类型走**按类缓存**的快速路径（见_is_expression）：Expression是ABC，
        直接对它做isinstance每次都要走__instancecheck__（约1微秒），而本方法
        要对整个表达式图的每个字段逐个判定，实测占了编译时间的大头——长表达式链
        （如20余项的字符串拼接）会把编译拖到分钟级（见.ai_changes/0.1/207五.10）。
        """
        is_expression = Expression._is_expression
        result: list[VariableName] = []
        seen: set[int] = {id(self)}
        stack: list[Expression] = [self]
        while stack:
            expr = stack.pop()
            result.extend(expr._own_declared_temporaries)
            result.extend(expr._own_arg_temporaries)
            for key, value in vars(expr).items():
                if key in _TEMPORARY_TRAVERSAL_SKIPPED_FIELDS:
                    continue
                if is_expression(value):
                    if id(value) not in seen:
                        seen.add(id(value))
                        stack.append(value)
                elif isinstance(value, (list, tuple)):
                    for item in value:
                        if is_expression(item) and id(item) not in seen:
                            seen.add(id(item))
                            stack.append(item)
                elif isinstance(value, dict):
                    for item in value.values():
                        if is_expression(item) and id(item) not in seen:
                            seen.add(id(item))
                            stack.append(item)
        return result

    @staticmethod
    def _is_expression(value: object) -> bool:
        """判断对象是否为表达式（按类缓存判定结果，见declared_temporaries）。

        第一次见到某个类时用一次isinstance（走ABC），此后按类查表返回，
        于是每个字段值只需一次字典查找——判定结果按**类**缓存，动态创建的子类
        也会在首次出现时被正确判定。
        :param value: 待判定的对象。
        :return: 是否为表达式。
        """
        cls: type = value.__class__
        cached: Optional[bool] = _EXPRESSION_CLASS_CACHE.get(cls)
        if cached is None:
            cached = isinstance(value, Expression)
            _EXPRESSION_CLASS_CACHE[cls] = cached
        return cached

    @property
    def transfers_ownership(self) -> bool:
        """获取该表达式的求值结果是否把所有权直接交给接收它的槽位。

        这类表达式自身的临时变量不出现在used_variables中（语句块据此决定在
        最后一次使用处释放的变量集合），故其临时变量不会被释放；接收它的槽位
        即成为唯一持有者。赋值处因此不再retain，否则只增不减而泄漏
        （见.ai_changes/0.1/190）。
        """
        return False

    @property
    def transferred_temp(self) -> Optional[VariableName]:
        """获取"转交所有权"值的承载临时变量（见transfers_ownership）。

        转交所有权的值不出现在used_variables中，其临时变量因而不会经"最后一次
        使用"被释放。本属性供**原生被调方的实参位置**把该临时变量登记进语句的
        临时变量释放（见CallOp.declared_temporaries）：原生被调方只借用实参、
        不接管所有权，调用方必须释放，否则每次调用泄漏一份（见.ai_changes/0.1/208）。
        """
        return None

    def set_returns(self, returns: list[VariableName]) -> bool:
        """设置表达式的返回值变量列表。

        Args:
            returns: 接收返回值的变量列表。

        Returns:
            是否成功设置，默认为 False。
        """
        return False

    @abstractmethod
    def substitute(self, expr: dict[VariableName, "Expression"],
                   memo: Optional[dict[int, "Expression"]] = None) -> "Expression":
        """用给定的表达式替换子表达式中的变量引用。

        替换按记忆化进行（见_substitute_enter与.ai_changes/0.1/209）：同一源对象
        只替换一次，替换后的图与源图同为DAG，不会因同一个子表达式被多处引用
        而被展开成指数大的树。

        Args:
            expr: 变量名到替换表达式的映射。
            memo: 本次顶层替换的记忆表；None表示顶层调用（由实现新建）。

        Returns:
            替换后的新表达式。
        """
        pass

    @property
    @abstractmethod
    def tail_recursive_mark(self) -> Optional[str]:
        """获取尾递归标记标签文本。

        用于生成 goto 跳转标签。

        Returns:
            尾递归标签文本，如果不是尾递归返回 None。
        """
        pass

    @property
    @abstractmethod
    def text(self) -> str:
        """获取表达式对应的 C 代码文本（使用位置的值）。"""
        pass

    @property
    @abstractmethod
    def used_variables(self) -> set[VariableName]:
        """获取此表达式使用的所有变量的集合。"""
        pass

    @abstractmethod
    def validate(self) -> None:
        """验证表达式的类型正确性和语义合法性。

        Raises:
            CompilerException: 验证失败时抛出。
        """
        pass


class CExpr(Expression):
    """自定义 C 代码表达式。

    允许直接嵌入原始 C 代码片段的表达式节点，编译器不对其做类型检查或语义处理。
    主要用于实现内建函数、运行时支持代码等需要直接操作底层 C 代码的场景。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table)
        self._text: list[str] = []
        self._inline_mapping: dict[str, str] = {}
        self._var: Optional[LocalVariableName] = None

    def add_text(self, text: str) -> None:
        """添加一行 C 代码文本到表达式中。

        Args:
            text: 要添加的 C 代码行。
        """
        self._text.append(text)

    def as_async(self) -> "Expression":
        return self

    def as_inline(self, inline_mapping: dict[str, str]) -> "Expression":
        self._inline_mapping = inline_mapping
        return self

    def check_tail_recursive(self, func_name: str) -> "Expression":
        return self

    @property
    def front_text(self) -> Optional[str]:
        return None

    @property
    def global_init_text(self) -> Optional[str]:
        return None

    @property
    def head_text(self) -> Optional[str]:
        return None

    @property
    def inline_mapping(self) -> dict[str, str]:
        return self._inline_mapping

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Expression":
        return self

    def optimize(self) -> "Expression":
        return self

    @property
    def outer_text(self) -> Optional[str]:
        return None

    @property
    def release_text(self) -> Optional[str]:
        return None

    @property
    def return_type(self) -> TypeName:
        return AnyTypeName(self._src_info)

    def substitute(self, expr: dict[VariableName, "Expression"],
                   memo: Optional[dict[int, "Expression"]] = None) -> "Expression":
        return self

    @property
    def tail_recursive_mark(self) -> Optional[str]:
        return None

    @property
    def text(self) -> str:
        return "\n".join(self._text)

    @property
    def used_variables(self) -> set[VariableName]:
        return set()

    def validate(self) -> None:
        pass


def explicit_unpack_required_error(to_unpack: Optional["Expression"],
                                   symbol_table: "SymbolTable",
                                   src_info: SourceInfo,
                                   tuple_typed_value: Optional["TypeName"] = None,
                                   ) -> Optional[CompilerException]:
    """值是一个元组值而无`*`标记时，构造"请补写`*`"的编译异常（否则返回None）。

    手册规定：把一个元组值的成员取出到目标时须写显式解包标记`*`（`*`后面是一个
    元组值：返回单个元组值的调用、元组字面量等，见manual_zh.md"函数的声明与定义"
    与"丢弃变量（_）"两节）。判据取**值的种类**——元组字面量（TupleRef）与按
    "一个元组类型的返回值"返回整个元组的调用（CallOp.is_single_tuple_result）；
    多返回值的调用按返回值个数与目标一一对应，不需要`*`（见手册的接收多个返回值
    一节）。**多目标赋值**（`a, b = t;`）里值若是其它来源的元组值（变量/成员/
    下标/条件表达式等），手册同样要求补`*`：调用方把该值的元组类型经
    tuple_typed_value 传入即可（单目标 `int x = t;` 的既有隐式口径不受影响，
    见.ai_changes/0.1/210二.3c）。

    多目标的情形由UnpackExpr.set_returns在设置解包目标时报出；**单目标**原先不
    经过解包表达式，成员被直接当作目标的值（`int x = (5,);`、`int x; x = (5,);`），
    生成的C是"把元组指针赋给非元组类型的目标"，C阶段才报incompatible pointer to
    integer（见219后续缺陷2）。故声明语句与赋值语句的类型检查也调用本函数。
    :param to_unpack: 赋值/声明的值表达式。
    :param symbol_table: 符号表（取类型名用于报错文本）。
    :param src_info: 源代码信息。
    :param tuple_typed_value: 多目标赋值时值的元组类型（变量等来源）；给定时即使
        to_unpack 不是字面量/单值元组调用也报错（见.ai_changes/0.1/247五·D5）。
    :return: 编译异常；值不是"元组值"时返回None。
    """
    if isinstance(to_unpack, TupleRef):
        source_type: Optional[TypeName] = to_unpack.return_type
    elif isinstance(to_unpack, CallOp) and to_unpack.is_single_tuple_result:
        source_type = to_unpack.return_type
    elif tuple_typed_value is not None:
        source_type = tuple_typed_value
    else:
        return None
    try:
        source_name: str = symbol_module.display_type_name(source_type, symbol_table)
    except CompilerException:
        source_name = "tuple"
    return CompilerException(
        f"Unpacking one value of tuple type {source_name} requires "
        f"the explicit unpack marker '*': write `= *<tuple value>` (see the manual section "
        f"about the unpack marker '*').", src_info)


def auto_tuple_literal_error(tuple_value: "Expression", symbol_table: "SymbolTable",
                             src_info: SourceInfo) -> CompilerException:
    """单个`auto`目标、值为**元组字面量**时，构造"写成显式元组类型"的编译异常。

    `auto tup = (1, "a");`推断不出用户要的是整个元组还是解包，改前落到
    explicit_unpack_required_error，建议改写为`= *<元组值>`——按建议改写成
    `auto tup = *(1, "a");`后，单目标准对着两个成员，报"尾部解包暂不支持"，
    建议与实际能力不符（见.ai_changes/0.1/240二.2）。现在直接把可用写法（显式
    写出元组类型，如`(int32, string) tup = (1, "a");`）作为文案给出，例中
    的类型名按值的实际类型生成。
    注：返回单个元组值的调用（`auto t = box();`）与多返回值调用一样属于
    "元组值"，按**整个元组类型**推断（见DeclStmt.finish的auto解析），不走本
    函数——本函数只用于字面量这一无法分辨意图的形状。
    :param tuple_value: 元组字面量表达式（TupleRef）。
    :param symbol_table: 符号表（取类型名用于报错文本）。
    :param src_info: 源代码信息。
    :return: 编译异常。
    """
    try:
        type_name: str = symbol_module.display_type_name(tuple_value.return_type, symbol_table)
    except CompilerException:
        type_name = "tuple"
    # 空元组字面量`()`：按"写出的类型 + `()`初值"给例子。原先固定写
    # `(1, "a")`，而`auto x = ();`的类型是`()`——按建议改写成
    # `() tup = (1, "a");`仍然编不过（见.ai_changes/0.1/267五·H4）。
    if isinstance(tuple_value.return_type, TupleTypeName) \
            and len(tuple_value.return_type.types) == 0:
        example: str = "`() tup = ();`"
    else:
        example = f"`{type_name} tup = (1, \"a\");`"
    return CompilerException(
        f"Can not infer the type of an 'auto' variable from a tuple literal: write "
        f"the explicit tuple type instead, e.g. {example}.",
        src_info)


def auto_empty_array_literal_error(src_info: SourceInfo) -> CompilerException:
    """单个`auto`目标、值为含未定型空字面量的数组字面量时，构造定向编译异常。

    `auto a = [];`、`auto b = [[1], []];`（内层`[]`没有目标类型可下推）原先在
    渲染阶段报内部的`Element type not specified`，既没说是auto的问题，也没给
    可用写法（见.ai_changes/0.1/264一·T11与265二.10的答复"可以"）。文案与
    auto_tuple_literal_error同一形状：给出显式类型的写法（见manual_zh.md
    "数组字面量"一节的空字面量推断规则）。
    :param src_info: 源代码信息。
    :return: 编译异常。
    """
    return CompilerException(
        f"Can not infer the type of an 'auto' variable from an empty array literal: "
        f"write the explicit array type instead, e.g. `int32[] a = [];`.", src_info)


def has_untyped_empty_array_literal(value: Optional["Expression"]) -> bool:
    """判断值（括号透明）是否是含未定型空字面量的数组字面量，见ArrayRef的同名方法。"""
    inner = _strip_brackets_operand(value)
    return isinstance(inner, ArrayRef) and inner.has_untyped_empty_literal()


def too_few_unpack_targets_error(returns_count: int, targets_count: int,
                                 src_info: SourceInfo) -> CompilerException:
    """构造尾部解包（目标数少于返回值数）暂不支持的编译异常。

    尾部解包需要显式标记（如double x, *(double, double) yz = ...;中的`*`），
    0.1版本暂不实现（见.ai_changes/0.1/147、150，以及第193条末尾"暂时禁用尾部解包，
    未来版本再支持"的答复）：同步调用的调用约定按返回值逐个传指针，无法物化出
    可供切片的整元组。错误信息给出该计划形式，便于了解将来的写法。
    声明语句与赋值语句的类型检查、以及UnpackExpr的兜底检查共用本函数，
    避免各自给出不一致的说法。文案按**值**的成员个数说（"the value has N member(s)"），
    不写"the function returns N value(s)"：本函数同样用于值不是调用的情形
    （`(int,) t = (5, 6);`的值是元组字面量，见219后续诊断改进）。
    :param returns_count: 值的成员个数（调用情形即被调函数的返回值个数）。
    :param targets_count: 给出的目标个数。
    :param src_info: 源代码信息。
    :return: 编译异常。
    """
    return CompilerException(
        f"Too few targets for unpacking: the value has {returns_count} member(s), "
        f"but only {targets_count} target(s) given (tail unpacking is disabled in this "
        f"version; the planned explicit form is a `*`-marked tuple target, "
        f"e.g. `double x, *(double, double) yz = ...;`).",
        src_info)


class UnpackExpr(Expression):
    """元组解包表达式。

    用于将元组类型的表达式解包为多个独立的返回值变量。
    例如：a, b = (1, 2) 中的解包操作。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, to_unpack: Optional[Expression] = None) -> None:
        super().__init__(src_info, symbol_table)
        self._to_unpack: Optional[Expression] = to_unpack
        # 显式解包标记（`*`）：解析器先建本表达式、再经SET_EXPR挂上被解包表达式
        # （见compiler_vm.py的UNPACK与SET_EXPR），故构造时to_unpack为None者即带
        # `*`的写法。语句自动套上的解包（声明/赋值语句按多目标套UnpackExpr、
        # ValueRef.set_returns）传入了被解包表达式，不是显式标记。
        # 手册要求把**一个**元组值的成员解包到多个目标时写`*`（见manual_zh.md
        # "函数的声明与定义"与"丢弃变量（_）"两节），无标记的这类写法是编译错误
        # （见_require_explicit_unpack与.ai_changes/0.1/210二.3c）
        self._explicit_unpack: bool = to_unpack is None
        self._var: Optional[LocalVariableName] = None
        self._returns: list[VariableName] = []
        self._inline_mapping: dict[str, str] = {}
        # 同步调用的直接解包（0.1）：被解包表达式为同步函数调用且返回值
        # 与目标变量一一对应时，由调用直接把结果写入目标变量，不物化元组。
        # 单目标整体赋值（`(T,) t = *f();`，含异步，见_is_whole_tuple_target）
        # 同样走本标记：整体元组直接写入目标变量，不逐成员解包
        self._delegate_call: bool = False
        # 被解包表达式按"一个元组类型的返回值"返回整个元组（如`*f()`，f声明
        # `-> ((int, int) t)`）：调用只有一个返回值槽（元组指针），解包须先把
        # 元组取回到_var再逐个读取成员（见set_returns与.ai_changes/0.1/202二.6(e)）
        self._whole_tuple_source: bool = False
        # 目标变量是否只借用成员而不持有：异步包装体中解包的形参/返回值局部变量
        # 由元组（或调用方）持有，包装体自身不释放它们，故不计数（见.ai_changes/0.1/192）
        self._borrow_members: bool = False
        # 成员转换序列的短路守卫：存放"转换序列开始前的异常缓存值"的局部变量名
        # （见front_text与232.txt二.4）；按需建立，故初值为None
        self._conv_exc_name: Optional[str] = None
        # "转换成功才写回"守卫的局部量名（成员下标 -> 三只名字，见
        # guarded_convert_write_lines）：同步front_text与异步restore_text共用；
        # 同一段文本多次渲染必须用同一批名字（同CallOp的成员转换守卫）。
        self._convert_guard_names: dict[int, tuple[str, str, str]] = {}
        # 套在内层解包外面的解包要**继承**"只借用"标记：所有权没变（元组仍由外层
        # 那一位持有），只是多解一层，借用的口径自然一样。异步包装体的形参/返回值
        # 解包（definition.py的_get_async_body已标只借用）会被
        # DeclStmt.set_vars_with_known_type按多目标声明**再套一层**（statement.py），
        # 不继承则标记丢失：包装体为每个成员retain却从不释放，接收者与实参每次
        # 调用各泄漏一份（h22 caseF，见.ai_changes/0.1/221新缺陷）。
        if isinstance(to_unpack, UnpackExpr) and to_unpack.borrow_members:
            self._borrow_members = True

    @property
    def _is_async_unpack(self) -> bool:
        """被解包的表达式是否为异步调用。

        异步调用的返回值由工作线程写入调用方分配的返回元组（见CallOp），
        把元组成员复制到目标变量的解包代码必须在等待之后执行：既不能在
        front_text中生成（那时任务尚未完成），也不能由调用自身生成
        （UnpackExpr.front_text会取被解包表达式的front_text，二者互相引用，
        见.ai_changes/0.1/140），故由restore_text在等待语句之后生成。
        """
        return self._to_unpack.listener_name is not None

    def as_async(self) -> "Expression":
        # 异步转换须传给被解包表达式（内层调用）：否则"async"的多返回值
        # 声明会按同步调用生成（见.ai_changes/0.1/140）
        new_expr: UnpackExpr = copy(self)
        new_expr._to_unpack = self._to_unpack.as_async()
        return new_expr

    def as_inline(self, inline_mapping: dict[str, str]) -> "Expression":
        new_expr = copy(self)
        new_expr._to_unpack = self._to_unpack.as_inline(inline_mapping)
        new_expr._inline_mapping = new_expr._to_unpack.inline_mapping
        for i, ret in enumerate(self._returns):
            new_expr._inline_mapping[ret.name] = self._symbol_table.get_counter()
            new_expr._returns[i].rename(new_expr._inline_mapping[ret.name])
        if new_expr._var is not None:
            new_expr._inline_mapping[new_expr._var.name] = self._symbol_table.get_counter()
            new_expr._var.rename(new_expr._inline_mapping[new_expr._var.name])
        return new_expr

    def check_tail_recursive(self, func_name: str) -> "Expression":
        return self

    @property
    def front_text(self) -> Optional[str]:
        if self._delegate_call:
            # 同步调用直接写入目标变量：调用自身的front_text即为全部代码
            return self._to_unpack.front_text
        if self._is_async_unpack:
            # 异步调用：解包代码在等待之后（restore_text），此处只有调用自身的代码
            return self._to_unpack.front_text
        to_unpack_front_text: Optional[str] = self._to_unpack.front_text
        if len(self._returns) == 0:
            return to_unpack_front_text
        if to_unpack_front_text is None:
            to_unpack_front_text = ""
        else:
            to_unpack_front_text += "\n"
        result: str = to_unpack_front_text + ("" if self._whole_tuple_source else
                                              f"{self._var.name} = {self._to_unpack.text};")
        # 返回数与元素数相同：逐一提取成员。
        # 元组持有其成员（见.ai_changes/0.1/192），故取到槽位后该槽位计一次数。
        # 先把每个成员的（提取行，是否带浮点->整型转换）算好，再决定短路守卫的写法。
        prepared: list[tuple[list[str], bool]] = []
        for i, ret in enumerate(self._returns):
            deref: str = "*" if ret.is_return else ""
            member_text: str = f"{self._var.name}->${i}"
            converted: Optional[str] = self._member_convert_text(i, ret, member_text)
            if converted is not None:
                # 转换失败不写回退值（.ai_changes/0.1/250二.5推广到全部目标；
                # 探针agExpl250B/p08/p09：原先第一个转换成员直接写、后续成员
                # 也只按短路守卫包住转换，失败时仍把回退值写进目标）。
                retain: str = self._member_retain_text(deref + ret.name, ret).lstrip("\n")
                extra: list[str] = retain.split("\n") if retain != "" else []
                names = convert_write_guard_names(
                    self._convert_guard_names, i, self._symbol_table)
                prepared.append((guarded_convert_write_lines(
                    ret.type, f"{deref}{ret.name}", converted, extra, names), True))
            else:
                prepared.append(([
                    f"{deref}{ret.name} = {member_text};",
                    self._member_retain_text(deref + ret.name, ret).lstrip("\n")
                ], False))
        member_lines: list[str] = []
        # 成员之间短路（见232.txt二.4的答复）：本语句末尾才有一次`$$exc`跳转，
        # 前面的成员转换若已上报，后面的转换仍会照常执行——第二次失败按"后抛
        # 优先"抢成主异常、第一条退到suppressed链上（两条都报、主消息不是第一条，
        # 见232.txt一.37）。故第二个及以后的**带转换**成员以"转换序列开始时的异常
        # 缓存值未变"为守卫：快照取在第一个转换之前，每次转换后补一次同步
        # （float_int_sync_exc_text——本段的唯一上报点就是这些助手，带开关版本在
        # 关闭浮点->整型检查时整个消失，见232.txt二.4）。
        # 用快照比较而不是"$$exc为空"：finally体在异常传播路径上执行时缓存本就
        # 非空，那种情况下本次解包的转换仍照常执行（与调用点的保护式守卫、
        # CallOp._ret_convert_text同一口径）。不带转换的成员不会上报，无需守卫。
        convert_count: int = sum(1 for _, is_convert in prepared if is_convert)
        guard_name: Optional[str] = None
        if convert_count >= 2:
            if self._conv_exc_name is None:
                self._conv_exc_name = "$$convExc$" + str(self._symbol_table.get_counter())
            guard_name = self._conv_exc_name
            member_lines.append(f"{EXCEPTION_T} *{guard_name} = $$exc;")
        seen_converts: int = 0
        for lines, is_convert in prepared:
            if is_convert and seen_converts > 0 and guard_name is not None:
                member_lines.append(symbol_module.float_int_sync_exc_text())
                member_lines.append(f"if ($$exc == {guard_name}) {{")
                member_lines.extend("\t" + line if line != "" else line for line in lines)
                member_lines.append("}")
            else:
                member_lines.extend(lines)
            if is_convert:
                seen_converts += 1
        if not self._whole_tuple_source and isinstance(self._to_unpack, ValueRef):
            # 同步解包的来源是一个**值**（`*n`里的元组变量/成员读取等）：零值
            # 元组（NULL）按"空元组"处理，逐个成员读取是空指针解引用（进程
            # panic，退出码3）。与下标的既有口径一致：读空元组的成员按下标越界
            # 报可捕获的IndexError（`n[0]`已如此），随后按标准同步把listener里
            # 的异常取回$$exc，语句末尾的跳转据此分发（见.ai_changes/0.1/256五·
            # AG256-D4）。
            raise_text: str = "viola$lang$exception$indexErrorSigned(0, 0, listener);"
            sync_text: str = symbol_module.sync_exc_text()
            return "\n".join([
                result,
                f"if ({self._var.name} != NULL) {{",
                *("\t" + line for line in member_lines),
                "} else {",
                "\t" + raise_text,
                *("\t" + line for line in sync_text.split("\n")),
                "}"])
        if self._whole_tuple_source:
            # 整元组来源（被调方按"一个元组类型的返回值"经返回槽交出整个元组，
            # 见_whole_tuple_source）：解包临时元组在成员全部取走之后归还。成员槽位
            # 各自持有一份（见_member_retain_text），元组自身那一份由本处递减；
            # 原先只取不还，每个这样的解包每轮泄漏一个元组、其成员的计数永不归零
            # （`int x = *one();`与`int a, int b = *two(1, 2);`1元/2元都命中，
            # 见.ai_changes/0.1/220二.3）。归还用free_text（"归零才析构"的release
            # 口径），与异步路径restore_text对解包临时变量的处理同形。
            member_lines.append(self._var.free_text)
            # 上面整段以解包临时变量为守卫：被调方可能在写入返回槽**之前**抛出
            # （throw语句或上报点），此时返回槽仍是NULL，不守卫会在`_var->$i`处
            # 空指针解引用（实测进程panic、退出码3）。异步路径的restore_text同样
            # 以返回元组指针为守卫（见.ai_changes/0.1/194）。
            return "\n".join([result, f"if ({self._var.name}) {{"] +
                             ["\t" + line for line in member_lines] + ["}"])
        result += "\n" + "\n".join(member_lines)
        return result

    def _member_retain_text(self, target_text: str, target_var: VariableName) -> str:
        """获取把元组成员取到槽位后的retain文本（成员非对象或只借用时为空）。"""
        if self._borrow_members:
            return ""
        return store_retain_text(target_text, target_var)

    def _member_source_type(self, index: int) -> Optional[TypeName]:
        """获取解包来源元组第index个成员的类型（取不到时None）。

        两条来源：解包源是**物化的元组临时变量**（`self._var`，同步解包与
        整元组来源）时取元组类型的对应元素；**异步调用直写**（返回元组按被调方
        声明的返回类型构造，见CallOp._async_ret_types）时取声明返回类型表的同
        下标项。取不到（间接调用、长度不符）时不做转换，按原样渲染。
        """
        if self._whole_tuple_source or not self._is_async_unpack:
            var_type: TypeName = self._var.type
            if isinstance(var_type, TupleTypeName) and index < len(var_type.types):
                return var_type.types[index]
            return None
        types: list[TypeName] = self._to_unpack._callee_return_types
        if len(types) == len(self._returns):
            return types[index]
        return None

    def _member_convert_text(self, index: int, var: VariableName,
                             member_text: str) -> Optional[str]:
        """按来源成员类型给解包写回生成带浮点->整型检查的赋值右侧（不适用时None）。

        解包写回原先按C隐式转换直接赋值（`目标 = 元组->$i;`）：被调方返回
        float64、目标是int时NaN/越界是UB（见.ai_changes/0.1/232三）。浮点->整型的
        成员一律改走运行库助手，见float_int_convert_raw_text。异步路径的这段
        文本随等待语句一起渲染，语句末尾的异常同步（见statement._exc_sync_text
        按助手名前缀匹配）据此接住助手上报的异常。
        """
        source_type: Optional[TypeName] = self._member_source_type(index)
        if source_type is None:
            return None
        return float_int_convert_raw_text(source_type, var.type, member_text,
                                          self._src_info, self._symbol_table)

    @property
    def global_init_text(self) -> Optional[str]:
        return self._to_unpack.global_init_text

    @property
    def head_text(self) -> Optional[str]:
        if self._delegate_call:
            return self._to_unpack.head_text
        if self._is_async_unpack:
            # 异步调用：目标变量的声明由外层语句输出，此处输出调用自身的临时
            # 变量声明
            if not self._whole_tuple_source:
                return self._to_unpack.head_text
            # 整元组解包（`async int a, int b = *f();`）：解包临时变量（整个元组的
            # 指针）也在此声明，等待之后由restore_text填入
            return "\n".join(filter(lambda text: text is not None, [
                self._to_unpack.head_text, self._var.declaration_text]))
        if len(self._returns) == 0:
            # 尚未设置解包目标：只声明被解包表达式自身的临时变量
            return self._to_unpack.head_text
        if self._whole_tuple_source:
            # 同步的整元组来源（`*f()`，见set_returns）：解包临时变量由本处声明，
            # **被解包调用自身的head_text也要一并输出**。外层语句只为TupleRef来源
            # 补"被解包表达式的头声明"（DeclStmt.head_text/value_head_text里
            # `to_unpack是TupleRef`那一支），调用来源原先漏掉：实参里的嵌套调用
            # 拿不到返回值目标（`_ensure_lazy_ret`由head_text触发），其`.text`退化为
            # "NULL"、front_text生成"丢弃结果"的调用——实测
            # `int32 c, int32 d = *pairv(inc(1), 5);`生成
            # `inc(1, listener); pairv(NULL, 5, &tmp, listener);`（C编译不过，
            # 见233轮探索缺陷）。
            return "\n".join(filter(lambda text: text is not None, [
                self._to_unpack.head_text, self._var.declaration_text]))
        # 已设置解包目标：只声明解包临时变量
        # （被解包表达式的临时变量已由外层语句的head声明）
        return self._var.declaration_text

    @property
    def inline_mapping(self) -> dict[str, str]:
        return self._inline_mapping

    @property
    def listener_name(self) -> Optional[str]:
        """被解包表达式为异步调用时，暴露其监听器名（供所在块登记等待）。"""
        return self._to_unpack.listener_name

    @property
    def has_async_wait(self) -> bool:
        return self._to_unpack.has_async_wait

    @property
    def restore_convert_indices(self) -> list[int]:
        """获取异步取回里带浮点->整型转换的成员下标（见233.txt二.1）。

        判据与restore_text里的转换判定同一句（_member_source_type给出成员来源
        类型，目标取解包目标变量）。整元组来源（_whole_tuple_source）的成员
        类型取解包临时元组的元素类型，与取回路径一致。
        """
        if not self._is_async_unpack:
            return []
        return [index for index, ret in enumerate(self._returns)
                if float_int_convert_target_suffix(self._member_source_type(index),
                                                   ret.type) is not None]

    def restore_text(self, var: VariableName) -> Optional[str]:
        """生成等待之后把返回元组的成员取到目标变量的代码。

        同步解包（front_text）在本表达式内完成全部复制，无此步骤；异步调用的
        返回值经调用方分配的返回元组传递，等待完成后才可取回（见.ai_changes/0.1/140）。

        与CallOp.restore_text同为"取走"语义（把成员置0，目标槽位接手元组持有的
        那次引用），使本段文本不依赖目标变量的类型：泛型函数体内的这段文本在
        实例化之前生成，彼时目标类型还是泛型参数（见.ai_changes/0.1/194）。

        取回代码以返回元组指针为守卫：同一段代码会随等待语句输出到多处（正常
        路径的等待、退出路径与清理路径的等待），其中退出路径与清理路径可能先后
        在同一次执行中到达（见.ai_changes/0.1/194）。返回元组在取回之后由
        deferred_release_text释放并置空，第二次取回会解引用已置空的指针。

        被调方返回**一个元组值**（`-> ((int, int) r)`，见_whole_tuple_source）时，
        返回元组只有一个槽（整个元组），取回分两步：先把该槽取到解包临时变量
        （只随第一个目标输出一次；槽位同时置0，返回元组不再持有它），再把本目标
        的成员从解包临时变量取出。解包临时变量随**最后一个目标**释放：成员都已取
        出，其析构只剩回收结构体（异步路径不用`store_retain_text`：与CallOp.
        restore_text同为"取走"语义，目标接手元组持有的那次引用）。
        """
        if self._delegate_call:
            # 单目标整体赋值（`async (T,) t = *f();`，见set_returns）：整个元组由
            # 目标变量接收，没有逐成员提取，取回代码与被解包的调用自身的一致
            return self._to_unpack.restore_text(var)
        if not self._is_async_unpack or var not in self._returns:
            return None
        index: int = self._returns.index(var)
        returns_text: str = self._to_unpack.text
        # 返回值槽位在C层是指向返回变量的指针（见VariableName.is_return）
        deref: str = "*" if var.is_return else ""
        if self._whole_tuple_source:
            lines: list[str] = []
            if index == 0:
                # 整个元组只从返回元组取一次（每个等待点各输出一次，重复执行时
                # 返回元组已置空/本临时变量已置空，下面的守卫使之为空操作）
                lines += [
                    f"if ({returns_text}) {{",
                    f"\t{self._var.name} = {returns_text}->$0;",
                    f"\t{returns_text}->$0 = 0;",
                    "}"
                ]
            member_text: str = f"{self._var.name}->${index}"
            prefix: list[str] = []
            suffix: list[str] = []
            converted: Optional[str] = self._member_convert_text(index, var, member_text)
            if converted is not None:
                # 成员之间短路（见233.txt二.1）：与同步front_text同一口径
                prefix, suffix = self._restore_convert_guard(index)
                # 转换失败不写回退值（250二.5；成员仍由解包临时变量持有，其析构
                # 在最后一个目标处执行时归还——故置0也只在成功写回时做）
                names = convert_write_guard_names(
                    self._convert_guard_names, index, self._symbol_table)
                guards = guarded_convert_write_lines(
                    var.type, f"{deref}{var.name}", converted,
                    [f"{self._var.name}->${index} = 0;"], names)
                lines += prefix + [f"if ({self._var.name}) {{"] + \
                    ["\t" + line for line in guards] + ["}"] + suffix
            else:
                lines += prefix + [
                    f"if ({self._var.name}) {{",
                    f"\t{deref}{var.name} = {member_text};",
                    # 成员置0：该成员不再由解包临时变量持有（其析构时不再递减）
                    f"\t{self._var.name}->${index} = 0;",
                    "}"
                ] + suffix
            if index == len(self._returns) - 1:
                lines.append(self._var.free_text)
            return "\n".join(lines)
        member_text = f"{returns_text}->${index}"
        prefix = []
        suffix = []
        converted = self._member_convert_text(index, var, member_text)
        if converted is not None:
            # 成员之间短路（见233.txt二.1）：与同步front_text同一口径
            prefix, suffix = self._restore_convert_guard(index)
            # 转换失败不写回退值（250二.5）：成员置0也只在成功写回时做，
            # 失败时成员仍由返回元组持有、随其析构归还。
            names = convert_write_guard_names(
                self._convert_guard_names, index, self._symbol_table)
            guards = guarded_convert_write_lines(
                var.type, f"{deref}{var.name}", converted,
                [f"{returns_text}->${index} = 0;"], names)
            return "\n".join(prefix + [f"if ({returns_text}) {{"] +
                             ["\t" + line for line in guards] + ["}"] + suffix)
        return "\n".join(prefix + [
            f"if ({returns_text}) {{",
            f"\t{deref}{var.name} = {member_text};",
            # 成员置0：该成员不再由元组持有（元组析构时不再递减，见上）
            f"\t{returns_text}->${index} = 0;",
            "}"
        ] + suffix)

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Expression":
        new_expr = copy(self)
        new_expr._to_unpack = self._to_unpack.instantiation(type_args)
        if self._var is not None:
            # noinspection PyTypeChecker
            new_expr._var = self._var.instantiation(self._var.name, type_args)
        new_expr._returns = list(map(lambda ret: ret.instantiation(ret.name, type_args), self._returns))
        return new_expr

    def optimize(self) -> "Expression":
        self._to_unpack = self._to_unpack.optimize()
        return self

    @property
    def outer_text(self) -> Optional[str]:
        return self._to_unpack.outer_text

    @property
    def deferred_release_text(self) -> Optional[str]:
        """获取异步解包在等待之后释放的编译期临时对象（实参元组与返回元组）。

        被解包的调用自行分配实参元组与返回元组（见CallOp.deferred_release_text），
        解包表达式原先不转发这段文本：`async int a, int b = *two(1, 2);` 与
        `async T a, T b = *pairT(1, 2);` 生成的C里，实参元组与返回元组只分配、
        从不释放（成员被取走、计数各自归零，但两个结构体本身无人 free），每执行
        一次泄漏两个元组结构体。释放必须晚于取回（restore_text要读返回元组的
        成员），restore_listeners把本段排在取回代码之后（见statement.py）。
        """
        if not self._is_async_unpack:
            return None
        return self._to_unpack.deferred_release_text

    @property
    def release_text(self) -> Optional[str]:
        if self._delegate_call:
            # 直接解包不产生临时元组，无需释放（异步调用的实参/返回元组由
            # deferred_release_text在等待之后释放）
            return None
        if self._is_async_unpack:
            # 解包不产生临时元组（返回元组由调用分配），由调用自身释放；
            # 尾部子元组临时变量与同步路径一致不做释放
            return self._to_unpack.release_text
        return refcount_release_text(
            self._var.name, f"free({self._var.name});\n{self._var.name} = NULL;")

    @property
    def return_type(self) -> TypeName:
        return self._to_unpack.return_type

    def set_expr(self, to_unpack: Expression) -> None:
        """设置要被解包的表达式。

        Args:
            to_unpack: 需要解包的表达式（必须是元组类型）。
        """
        self._to_unpack = to_unpack

    def set_borrow_members(self) -> None:
        """标记目标变量只借用元组成员（不持有），见_borrow_members。"""
        self._borrow_members = True

    @property
    def borrow_members(self) -> bool:
        """是否只借用元组成员（见_borrow_members）。

        只读：statement.py的DeclStmt.set_vars_with_known_type在多目标声明处会**再包一层**
        UnpackExpr，若不把该标记搬过去，异步包装体（definition.py的_get_async_body）
        为形参标好的"只借用"就丢了——包装体会为每个形参retain而退出时不释放，
        每次调用泄漏（见.ai_changes/0.1/221新缺陷，h22 caseF）。
        """
        return self._borrow_members

    def _require_explicit_unpack(self) -> None:
        """被解包的是**一个**元组值而无`*`标记时给出指向`*`的编译错误。

        判据与报错文本见explicit_unpack_required_error（声明语句与赋值语句的类型
        检查共用同一份，故契约写在那个函数上）。无标记的写法此前是**静默错值**或
        C编译错误：赋值语句`p, q = (5, 6);`构造出元组却没有任何成员写入目标
        （实测p=q=0，见.ai_changes/0.1/210二.3c），赋值语句`u, v = makePair(9, 10);`
        （makePair返回单个元组）则生成读未声明临时变量的C代码。
        """
        error: Optional[CompilerException] = explicit_unpack_required_error(
            self._to_unpack, self._symbol_table, self._src_info)
        if error is not None:
            raise error

    def set_returns(self, returns: list[VariableName]) -> bool:
        if self._returns == returns:
            # 幂等：已设置相同的解包目标，避免重复创建临时元组变量
            return True
        # noinspection PyTypeChecker
        expr_type: TupleTypeName = self._to_unpack.return_type
        if not isinstance(expr_type, TupleTypeName):
            return True
        if not self._explicit_unpack and len(returns) > 1:
            # 无`*`标记解包一个元组值：手册要求写`*`（见_require_explicit_unpack）
            self._require_explicit_unpack()
        if self._is_whole_tuple_target(returns, expr_type):
            # 单目标、且目标类型就是这个元组类型（`(T,) t = *f();`）：
            # 整体赋值，不逐成员解包。同步路径由DeclStmt.optimize退化为整体赋值
            # （见statement.py的optimize与.ai_changes/0.1/202二.6(e)），异步路径的
            # set_returns由restore_listeners在**任何**退化之前调用，原先落到下面的
            # 成员检查而报`Type mismatch: int32 can not convert to (int32).`
            # （同一写法同步通过、异步报错，见.ai_changes/0.1/220二.13）。
            # 下标/切片读取作来源（`(T,) t = *arr[i];`）原先落到同一处成员检查，
            # 报`Type mismatch: T can not convert to (T).`（见.ai_changes/0.1/221二.7）
            # 此处两边统一：整个元组的目标交给被调方——目标变量即返回元组的成员
            # （与不写`*`的`async (T,) t = f();`同一形状），等待之后由restore_text
            # 取回。`*`在这个形状上是冗余标记（手册的`*`用于"一个元组值解包到
            # 多个目标"，见manual"函数的声明与定义"），与同步同义：接受而不解包。
            self._returns = returns
            self._delegate_call = True
            self._to_unpack.set_returns(returns)
            return True
        if len(returns) > len(expr_type.types):
            raise CompilerException(
                f"Too many returns: {len(returns)} > {len(expr_type.types)}.",
                self._src_info
            )
        if len(returns) < len(expr_type.types):
            # 目标数少于返回值数（最后一个目标接收剩余元素）的尾部解包不受支持：
            # 声明语句与赋值语句的类型检查会先行报出同样的错误（见statement.py），
            # 此处为兜底（见.ai_changes/0.1/147；消息见too_few_unpack_targets_error）
            raise too_few_unpack_targets_error(
                len(expr_type.types), len(returns), self._src_info)
        for ret, expected_type in zip(returns[:-1], expr_type.types[:len(returns) - 1]):
            # 方向与语句级的同名检查一致（见statement.py的解包检查）：
            # "元组成员 -> 目标变量"可转换才允许。原先写成"目标 -> 成员"，
            # 把合法的向上转型（元组成员是子类、目标是父类）当成类型不符拒绝
            # （见.ai_changes/0.1/211五）
            if not expected_type.convertible_to(ret.type, self._symbol_table.symbols):
                raise CompilerException(
                    f"Type mismatch: "
                    f"{symbol_module.display_type_name(expected_type, self._symbol_table)} can not convert to "
                    f"{symbol_module.display_type_name(ret.type, self._symbol_table)}.",
                    self._src_info
                )
        last_expected_type = TupleTypeName(self._src_info, expr_type.types[-1:])
        if len(last_expected_type.types) == 1:
            last_expected_type = last_expected_type.types[0]
        if not last_expected_type.convertible_to(returns[-1].type, self._symbol_table.symbols):
            raise CompilerException(
                f"Type mismatch: "
                f"{symbol_module.display_type_name(last_expected_type, self._symbol_table)} can not convert to "
                f"{symbol_module.display_type_name(returns[-1].type, self._symbol_table)}.",
                self._src_info
            )
        self._returns = returns
        if isinstance(self._to_unpack, CallOp) and self._to_unpack.is_single_tuple_result:
            # 被调方按"一个元组类型的返回值"返回整个元组：它只有一个返回值槽
            # （元组指针），把各目标变量的地址传进去会多传实参（见.ai_changes/0.1/
            # 202二.6(e)）。故先取回整个元组到解包临时变量，再逐个读取成员。
            #
            # 异步调用同理（见219后续缺陷1）：返回元组只能按**声明返回类型**（一个
            # 元组）构造一个槽——原先此处要求"非异步"，异步的`*`解包于是把各目标
            # 变量当作返回槽位，调用方按目标类型（如int32,int32）分配返回元组、而
            # 被调$async包装按声明类型（一个元组指针）写入`returns->$0`：8字节指针
            # 写进两个4字节槽位，实测静默错值（`async int a, int b = *two(1, 2);`
            # 得a、b为垃圾值）。解包改由restore_text在等待之后完成。
            self._whole_tuple_source = True
            self._var = LocalVariableName(
                self._src_info, self._symbol_table.get_counter(), self._to_unpack.return_type)
            self._to_unpack.set_returns([self._var], unpack=False)
            return True
        # 同步函数调用的直接解包（0.1）：返回值个数与目标变量个数相同时，
        # 由调用把各返回值直接写入目标变量，无需物化临时元组。
        # （异步调用仍通过返回元组传递，见CallOp.front_text）
        if isinstance(self._to_unpack, CallOp) and not self._to_unpack._is_async and \
                len(expr_type.types) == len(returns):
            self._delegate_call = True
            self._to_unpack.set_returns(returns)
            return True
        if self._is_async_unpack:
            # 异步调用：调用方分配的返回元组即解包源，各目标变量就是它的成员
            # （被调函数的$async包装把返回值写回->$i），因此调用自身不物化解包
            # 临时元组（unpack=False），解包在等待之后由restore_text生成
            # （见.ai_changes/0.1/140）
            self._to_unpack.set_returns(returns, unpack=False)
            return True
        self._var = LocalVariableName(
            self._src_info,
            self._symbol_table.get_counter(),
            self._to_unpack.return_type
        )
        return True

    def _is_whole_tuple_target(self, returns: list[VariableName], expr_type: TupleTypeName) -> bool:
        """判断本次解包是否为"单目标即整个元组类型"的整体赋值（见set_returns）。

        目标恰好一个、其声明类型是元组类型、被解包值的类型可转换到它时，写不写`*`
        都是把整个元组写入该目标（手册的"元组值可以写入元组类型的目标"）。
        来源为调用、异步调用与下标/切片读取（含元组成员的读取）都一样：这些形式
        的值都是一个元组，`*`在它们身上都是冗余标记（见.ai_changes/0.1/221二.7）。
        """
        if len(returns) != 1 or not isinstance(returns[0].type, TupleTypeName):
            return False
        if not isinstance(self._to_unpack, CallOp):
            # 只有调用有"返回值目标"可交出（见CallOp.set_returns）。下标/切片
            # 读取（ItemOp）也是调用——类容器的`__getitem__`调用，或元组成员的
            # 直接读取（见ItemOp.set_returns）——值同样是"一个元组"，故一并接受
            # （见.ai_changes/0.1/221二.7：`(T,) t = *arr[i];`原先落到逐成员检查而报
            # `Type mismatch: T can not convert to (T).`）
            return False
        if self._to_unpack.declared_return_count > 1:
            # 被调方按多个返回值返回（`(int, int) t = pair2();`）：目标是"接收多个
            # 返回值的元组"，与同步一致按"目标个数少于返回值个数"报出
            # （见statement._is_multi_value_call与.ai_changes/0.1/216），不作整体赋值
            return False
        return expr_type.convertible_to(returns[0].type, self._symbol_table.symbols)

    def substitute(self, expr: dict[VariableName, "Expression"],
                   memo: Optional[dict[int, "Expression"]] = None) -> "Expression":
        memo, cached = _substitute_enter(memo, self)
        if cached is not None:
            return cached
        new_expr = copy(self)
        memo[id(self)] = new_expr
        new_expr._to_unpack = self._to_unpack.substitute(expr, memo)
        return new_expr

    @property
    def tail_recursive_mark(self) -> Optional[str]:
        return None

    @property
    def text(self) -> str:
        if self._var is None:
            return self._to_unpack.text
        return self._var.name

    @property
    def to_unpack(self) -> Expression:
        """获取要被解包的表达式。"""
        return self._to_unpack

    @property
    def used_variables(self) -> set[VariableName]:
        return self._to_unpack.used_variables

    def validate(self) -> None:
        self._to_unpack.validate()


class ValueRef(Expression, ABC):
    """值引用抽象基类。

    表示对某个值（变量、字面量等）的引用。继承自 Expression，
    为此类表达式提供了解包（unpack）支持，当返回值数量大于 1 时自动创建 UnpackExpr。
    不直接定义 as_async，由子类决定是否支持异步。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table)
        self._returns: Optional[list[VariableName]] = None
        self._unpack_expr: Optional[UnpackExpr] = None
        self._inline_mapping: dict[str, str] = {}

    def as_inline(self, inline_mapping: dict[str, str]) -> "Expression":
        new_expr = copy(self)
        # noinspection PyTypeChecker
        new_expr._unpack_expr = self.as_inline(self._unpack_expr.inline_mapping)
        new_expr._inline_mapping = new_expr._unpack_expr.inline_mapping
        return new_expr

    def check_tail_recursive(self, func_name: str) -> "Expression":
        return self

    @property
    def front_text(self) -> Optional[str]:
        if self._returns is not None and len(self._returns) > 1:
            return self._unpack_expr.front_text
        return None

    @property
    def head_text(self) -> Optional[str]:
        """多返回值解包时需要声明的临时变量。"""
        if self._returns is not None and len(self._returns) > 1 and self._unpack_expr is not None:
            return self._unpack_expr.head_text
        return None

    @property
    def inline_mapping(self) -> dict[str, str]:
        return self._inline_mapping

    @property
    def outer_text(self) -> Optional[str]:
        # 注意：不能委托给 self._unpack_expr.outer_text。
        # UnpackExpr.outer_text 会委托回 self._to_unpack.outer_text（即本对象的 outer_text），
        # 二者互相引用会形成无限递归。需要外部文本的子类（如 ArrayRef、TupleRef）会自行覆写本属性。
        return None

    def set_returns(self, returns: list[VariableName]) -> bool:
        self._returns = returns
        self._unpack_expr = UnpackExpr(self._src_info, self._symbol_table, self)
        self._unpack_expr.set_returns(returns)
        return True

    @property
    def tail_recursive_mark(self) -> Optional[str]:
        return None


class VariableRef(ValueRef):
    """变量引用表达式。

    表示对源代码中某个变量（局部变量、全局变量、函数名等）的引用。
    在优化阶段可以通过 bind_value 绑定编译时已知的值，从而进行常量传播优化。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, var: VariableName) -> None:
        super().__init__(src_info, symbol_table)
        self._var: VariableName = var
        self._value: Optional[Expression] = None
        # 函数引用（FunctionName）作为值使用时封装的Function结构体临时变量名
        self._wrap_name: Optional[str] = None
        if isinstance(var, GlobalVariableName):
            # 本模块读取了该模块级变量：它按本模块的变量使用，需要在文件作用域
            # 生成存储定义而非extern声明（见SymbolTable.needs_global_storage）
            symbol_table.mark_global_read(var.name)
            if symbol_table.is_module_init_read:
                # 模块初始化期（模块级语句自身的表达式、类静态属性的初值表达式）
                # 读取的模块级变量：登记给"先用后声明"检查（见SymbolTable.
                # check_module_global_order与.ai_changes/0.1/219二.1）。函数体/闭包体
                # 等处的读取的该标志为假，不登记。
                symbol_table.note_module_global_read(var, src_info)

    def as_async(self) -> "VariableRef":
        return self

    def as_inline(self, inline_mapping: dict[str, str]) -> "Expression":
        # noinspection PyTypeChecker
        new_expr: VariableRef = super().as_inline(inline_mapping)
        if isinstance(self._var, FunctionName):
            # 函数符号是全局的，无需内联重命名；
            # 内联副本生成独立的函数包装临时变量与包装入口
            new_expr._wrap_name = None
            return new_expr
        if self._var.name not in inline_mapping:
            if self._var.is_global:
                inline_mapping[self._var.name] = self._var.name
            else:
                inline_mapping[self._var.name] = self._symbol_table.get_counter()
        new_expr._var.rename(inline_mapping[self._var.name])
        return new_expr

    def bind_value(self, value: Expression) -> None:
        """绑定编译时已知的值，用于常量传播优化。

        Args:
            value: 编译时已知的常量表达式。
        """
        self._value = value

    @property
    def source_name(self) -> str:
        """获取本引用在源码里的名字（用户书写的写法）。

        块级作用域内的同名变量会被重命名成`名字$序号`（见BlockStmt.add_var_name），
        但那是C名（`name`），raw_name保留用户书写的写法——报错文本要的是后者
        （见.ai_changes/0.1/229二.1：函数值调用的TypeError文本用它充当被调名字）。
        """
        return self._var.raw_name

    @classmethod
    def from_function(cls, src_info: SourceInfo, name: str, arg_types: list[str],
                      kwarg_types: dict[str, str], symbol_table: SymbolTable) -> "VariableRef":
        """通过函数名和参数类型查找函数，创建对应的变量引用。

        根据函数名、位置参数类型列表和关键字参数类型字典，在符号表中查找匹配的函数。
        要求恰好匹配一个函数，零个或超过一个都会报错。

        Args:
            src_info: 源代码位置信息。
            name: 函数名称。
            arg_types: 位置参数的类型名列表。
            kwarg_types: 关键字参数名到类型名的映射。
            symbol_table: 符号表。

        Returns:
            匹配函数的 VariableRef 实例。

        Raises:
            CompilerException: 找不到函数或找到多个重载时抛出。
        """
        # 只认源码可见的候选（见symbol.SymbolTable.is_source_visible与.ai_changes/0.1/230二.3）
        func = symbol_table.find_functions(name, arg_types, kwarg_types, visible_only=True)
        if len(func) == 0:
            raise CompilerException(f"Function {name} not found.", src_info)
        if len(func) > 1:
            raise CompilerException(f"Function {name} overloads with same arguments.", src_info)
        return cls(src_info, symbol_table, func[0])

    @property
    def global_init_text(self) -> Optional[str]:
        return None

    def _ensure_function_wrap(self) -> str:
        """确保函数引用（FunctionName）作为值使用时已创建Function结构体临时变量。"""
        if self._wrap_name is None:
            self._wrap_name = self._symbol_table.get_counter()
        return self._wrap_name

    @property
    def head_text(self) -> Optional[str]:
        if isinstance(self._var, FunctionName):
            # 函数作为值使用时需要Function结构体临时变量
            return f"{FUNCTION_T} *{self._ensure_function_wrap()};"
        return None

    @property
    def front_text(self) -> Optional[str]:
        if not isinstance(self._var, FunctionName):
            return None
        # 静态函数作为值使用：封装为viola$lang$function$Function结构体。
        # 无捕获环境（capture=NULL），argNames为形参名数组。
        wrap: str = self._ensure_function_wrap()
        arg_names: list[str] = self._var.arg_names
        # 分配一律走运行库的viola$malloc/viola$mallocArray：分配失败时报错后崩溃，
        # 不再是不判NULL的空指针写（见.ai_changes/0.1/206）
        lines: list[str] = [
            f"{wrap} = ({FUNCTION_T} *)viola$malloc(sizeof({FUNCTION_T}));",
            f"{wrap}->$refCount = 1;",
            f"{wrap}->$parent = NULL;",
            # 所有对象类型的$$vtable都在同一位移（见.ai_changes/0.1/216二.9）：函数值指向
            # 本函数类型的FunctionTypeInfo，使"(as 某函数类型)某函数值"能在运行期判出
            f"{wrap}->$$vtable = (viola$lang$ptr)"
            f"{runtime_type_tag_expression(self._var.type, self._symbol_table)};",
            f"{wrap}->asyncPtr = ({FUNCTION_ASYNC_PTR_T} *){self._async_wrap_func_name()};",
            f"{wrap}->syncPtr = ({FUNCTION_SYNC_PTR_T} *){self._sync_wrap_func_name()};",
            f"{wrap}->$capture = NULL;",
            # 静态函数封装没有捕获环境，无释放入口（见runtime.h的Function结构体）
            f"{wrap}->$captureDel = NULL;",
            # 具名函数当值用：函数值本身不携带wrapper/unsafe类对象
            # （见_managed_function_check_indices）
            f"{wrap}->$managed = 0;",
            f"{wrap}->argNames = (viola$lang$string$$array *)viola$malloc(sizeof(viola$lang$string$$array));",
            f"{wrap}->argNames->$refCount = 1;",
            f"{wrap}->argNames->$parent = NULL;",
            f"{wrap}->argNames->$$vtable = (viola$lang$ptr)&viola$lang$string$$array$$tag;",
            f"{wrap}->argNames->size = {len(arg_names)};",
            f"{wrap}->argNames->data = (viola$lang$string **)viola$mallocArray("
            f"{len(arg_names) if len(arg_names) > 0 else 1}, sizeof(viola$lang$string *));",
        ]
        for i, n in enumerate(arg_names):
            # 与definition.py填充argNames表处同一理由：表与调用点的关键字名都写
            # 源码名（见.ai_changes/0.1/243五·6）
            lines.append(f"{wrap}->argNames->data[{i}] = "
                         f"viola$lang$string$fromCharString(\"{symbol_module.demangle_c_keyword(n)}\");")
        # 形参类型表：供函数值调用点对关键字实参做动态类型检查（见.ai_changes/0.1/
        # 197一.3；形参名与类型都只在运行期可知）
        lines.extend(function_arg_types_setting_text(
            wrap, self._var.type.args, self._symbol_table))
        return "\n".join(lines)

    def _sync_wrap_func_name(self) -> str:
        """获取本函数引用的同步包装入口（忽略捕获形参）C名称。"""
        return f"{self._ensure_function_wrap()}$$syncWrap"

    def _async_wrap_func_name(self) -> str:
        """获取本函数引用的异步包装入口（剥离参数元组末尾捕获元素）C名称。"""
        return f"{self._ensure_function_wrap()}$$asyncWrap"

    @property
    def outer_text(self) -> Optional[str]:
        if not isinstance(self._var, FunctionName):
            return None
        return "\n\n".join([self._sync_wrap_text(), self._async_wrap_text()])

    def _sync_wrap_text(self) -> str:
        """生成静态函数的同步包装入口定义（忽略末尾的捕获形参）。"""
        func_type: FunctionTypeName = self._var.type
        args: list[TypeName] = func_type.args
        rets: list[TypeName] = func_type.returns
        arg_decls: str = ", ".join(
            f"{t.c_calling_name} __arg{i}" for i, t in enumerate(args))
        ret_decls: str = ", ".join(
            f"{t.c_assigning_name} __ret{i}" for i, t in enumerate(rets))
        params: str = ", ".join(filter(lambda x: x != "", [arg_decls, ret_decls, LISTENER_T + " *listener",
                                                           "void *$$capture"]))
        call_args: str = ", ".join([f"__arg{i}" for i in range(len(args))] +
                                   [f"__ret{i}" for i in range(len(rets))] + ["listener"])
        return "\n".join([
            f"static void {self._sync_wrap_func_name()}({params}) {{",
            "\t(void)$$capture;",
            f"\t{self._var.name}({call_args});",
            "}"
        ])

    def _async_wrap_text(self) -> str:
        """生成静态函数的异步包装入口定义（参数元组末尾为捕获元素）。"""
        args: list[TypeName] = self._var.type.args
        rets: list[TypeName] = self._var.type.returns
        args_tuple_cap: TupleTypeName = TupleTypeName(self._src_info, args + [VOID_PTR])
        rets_tuple: TupleTypeName = TupleTypeName(self._src_info, rets)
        params: str = f"{args_tuple_cap.c_calling_name} params, {rets_tuple.c_calling_name} returns, " \
                      f"{LISTENER_T} *listener"
        if self._var.is_native:
            # 原生函数没有编译器生成的$async包装函数，直接调用同步实现
            call_args: str = ", ".join([f"params->${i}" for i in range(len(args))] +
                                       [f"&returns->${i}" for i in range(len(rets))] + ["listener"])
            return "\n".join([
                f"static void {self._async_wrap_func_name()}({params}) {{",
                f"\t{self._var.name}({call_args});",
                "}"
            ])
        bare_tuple: TupleTypeName = TupleTypeName(self._src_info, args)
        if len(args) > 0:
            build: str = "\n".join([f"\t{bare_tuple.c_alloc_name} __args;"] +
                                   [f"\t__args.${i} = params->${i};" for i in range(len(args))])
            arg_text: str = "&__args"
        else:
            build = ""
            arg_text = "NULL"
        return "\n".join([
            f"static void {self._async_wrap_func_name()}({params}) {{",
            build,
            f"\t{self._var.name}$async({arg_text}, returns, listener);",
            "}"
        ])

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Expression":
        new_expr: VariableRef = copy(self)
        new_expr._var = new_expr._var.instantiation(new_expr._var.name, type_args)
        # 每个实例化副本生成独立的函数包装临时变量与包装入口
        new_expr._wrap_name = None
        return new_expr

    def optimize(self) -> "Expression":
        if self._value is not None:
            self._value = self._value.optimize()
            if self._value.is_const:
                return self._value
            return self
        return self

    @property
    def _own_declared_temporaries(self) -> list[VariableName]:
        """具名函数作为值使用时封装出的Function结构体临时变量（见_ensure_function_wrap）。

        该包装体由head_text声明、front_text分配（引用计数为1）。**函数值的表达式
        不转交所有权**（transfers_ownership为False），使用它的槽位（声明语句、
        实参、成员写入、返回槽位）都会自行retain，故本临时变量持有的那一次计数
        须由所在语句的临时变量释放归还——原先不登记，其对象只增不减：每次把
        具名函数当值用（如`(int)->(int) f = doubler;`、`applyIt(doubler, 3)`、
        `map(a, doubler, false)`）泄漏一个Function结构体及其argNames数组
        （实测约280字节/次，见.ai_changes/0.1/208）。

        类型取函数类型（FunctionTypeName）：其释放走运行库的固定入口
        viola$lang$function$__del__（见destructor_name），与函数值变量的释放同一
        形态（包装体的成员$capture/argNames由该入口释放）。
        """
        if not isinstance(self._var, FunctionName) or self._wrap_name is None:
            return []
        return [LocalVariableName(self._src_info, self._wrap_name, self._var.type)]

    @property
    def release_text(self) -> Optional[str]:
        if isinstance(self._var, FunctionName):
            # 函数值包装临时变量（Function结构体）的释放：走运行库的析构入口，
            # 由它释放捕获环境、形参名数组与结构体自身（与_own_declared_temporaries
            # 交给语句的统一释放同一形态）
            wrap: str = self._ensure_function_wrap()
            return refcount_release_text(
                wrap, f"{destructor_name(self._var.type)}({wrap}, listener);\n{wrap} = NULL;")
        if isinstance(self._var.type, FunctionTypeName):
            # 持有函数值的变量由所在语句块的释放逻辑负责（走运行库的析构入口，
            # 见symbol.destructor_name），此处不重复释放
            return None
        if not type_holds_object(self.return_type):
            # 不持有其值的类型（借用类型与其它的非对象类型）从未被本路径retain，
            # 释放会递减不属于它的计数（见.ai_changes/0.1/209一.2f）
            return None
        return refcount_release_text(
            self._var.name, f"free({self._var.name});\n{self._var.name} = NULL;")

    @property
    def return_type(self) -> TypeName:
        return self._var.type

    def substitute(self, expr: dict[VariableName, "Expression"],
                   memo: Optional[dict[int, "Expression"]] = None) -> "Expression":
        if self._var in expr:
            return expr[self._var]
        return self

    @property
    def text(self) -> str:
        if isinstance(self._var, FunctionName):
            # 函数作为值使用时，值为封装的Function结构体临时变量
            return self._ensure_function_wrap()
        if self._var.is_return:
            # 返回值槽位在C层为指针形参，读取时解引用
            return f"(*{self._var.name})"
        return self._var.name

    @property
    def used_variables(self) -> set[VariableName]:
        return {self._var}

    def validate(self) -> None:
        pass

    @property
    def var(self) -> VariableName:
        """获取此变量引用指向的变量名对象。"""
        return self._var


# 变量当前持有"某方法的可调用值"的登记表（见.ai_changes/0.1/46二.9的答复"可以"）：
# 键为id(VariableName)，值为(变量对象, 方法, 是否已绑定接收者)。登记使编译期
# 能识别`s(c = c, x = 5)`里`s`是未绑定方法值（接收者没有源码名、只能位置传），
# 从而在编译期报出定向文案而不是留到运行期。登记对象随下一次赋值被改写：
# 目标被赋成别的东西时相应条目删除（见record_method_value_vars与
# clear_method_value_vars）。键用id而值里保留变量对象，避免对象被回收后
# id被复用而误判别人的登记。
_METHOD_VALUE_VARS: dict[int, tuple[VariableName, MethodName, bool]] = {}


def record_method_value_vars(var_list: list[VariableName], method: MethodName,
                             is_bound: bool) -> None:
    """登记一组变量"当前持有某方法的方法值"（见_METHOD_VALUE_VARS）。"""
    for var in var_list:
        _METHOD_VALUE_VARS[id(var)] = (var, method, is_bound)


def clear_method_value_vars(var_list: list[VariableName]) -> None:
    """删除一组变量的方法值登记（目标被赋成了别的值）。"""
    for var in var_list:
        _METHOD_VALUE_VARS.pop(id(var), None)


def method_value_of_var(var: VariableName) -> Optional[tuple[MethodName, bool]]:
    """获取变量当前登记的方法值（未登记时None，见_METHOD_VALUE_VARS）。"""
    entry: Optional[tuple[VariableName, MethodName, bool]] = _METHOD_VALUE_VARS.get(id(var))
    if entry is None or entry[0] is not var:
        return None
    return entry[1], entry[2]


def _null_legal_receiver_type(t: Optional[TypeName]) -> bool:
    """判断"接收者为空"对某类型是否为合法值（是则不生成空值检查）。

    判据与CallOp._null_receiver_type对方法调用接收者的判据一致（见开发疑问
    记录214二.5）：数组/元组/字符串的NULL就是合法空值（空数组/空元组/空串），
    wrapper/unsafe/cpart类的方法由各自的原生实现决定口径，basic类型没有NULL。
    其余（类与接口实例、slice）的NULL不是合法值，绑定方法值在**绑定处**报出
    可捕获异常（与字段读取同一口径，见AttrOp._null_checked_field_text）。
    """
    if not isinstance(t, ClassName) or not t.is_object:
        return True
    if isinstance(t, (ArrayTypeName, TupleTypeName)) or t is StringTypeName:
        return True
    if t.is_c_part:
        return True
    if t.is_wrapper or t.is_unsafe:
        # wrapper/unsafe**不**算"空是合法值"（见.ai_changes/0.1/244五·30）：方法值
        # 的包装入口原先对它们不守卫，NULL接收者的绑定静默成功、调用时按
        # `_this->成员`解引用崩溃（实测0xC0000005，探针agExpl244C/p33）。
        # 这里只影响**方法值**这条路径：直接调用的豁免在CallOp._null_receiver_type
        # 按"是否是原生绑定类"给（file/Stat的原生实现在245轮起自行判空、报各自的
        # 文本），方法值没有"被调方的C实现"可依赖——包装体是编译器生成的。
        return False
    return False


def _c_zero_value(t: TypeName) -> str:
    """获取类型t在C里的零值写法（对象/指针为NULL、其余为0）。

    供空接收者被跳过的包装入口给返回槽位写零值（见BoundMethodValue的两个
    包装入口）：两个分支的C类型必须一致，NULL自然落在指针类型上。类型尚未
    完全实例化或为借用类型（C函数指针等）时给0——那些情况下空接收者本就
    不会被检查（见_null_legal_receiver_type与_captures_receiver）。
    """
    if not type_is_fully_concrete(t) or type_is_borrowed(t):
        return "0"
    if isinstance(t, (ClassName, PointerTypeName, FunctionTypeName)):
        return "NULL"
    return "0"


class BoundMethodValue(Expression):
    """实例接收者上的方法取值（`c.sm`，见.ai_changes/0.1/46二.2(a)）。

    同一表达式按接收者的写法分两种（`is_bound`）：

    - 类名接收者（`C.sm`）：**未绑定**，接收者是函数类型的第一个形参——
      `(C, int32) -> (int32)`，调用写作`f(c, 1)`；静态方法没有接收者；
    - 实例接收者（`obj.sm`）：**绑定**，接收者被值捕获、不占形参位置——非静态
      方法`fn dynMethod(int32) -> (int32)`下`obj.dynMethod`的类型是
      `(int32) -> (int32)`，调用写作`f(1)`；静态方法在实例上取值与在类名上
      取值同形（不绑定，接收者不占位置）。

    两种形态都按接收者的**实际类型**动态分派（见下），这是它区别于"静态解析
    到具体实现"的地方。

    语义（见.ai_changes/0.1/46二.2(a)的口径）：

    - **动态分派**：调用按**接收者的实际类型**分派——虚方法取运行期虚表槽位、
      接口取接口条目槽位，`Base b = Derived(); auto f = b.m;` 的`f`调用到
      Derived::m，与直接写`b.m()`一致；
    - **持有接收者**：本值持有接收者的一个引用（绑定处retain、函数值析构时由
      $captureDel释放，与闭包捕获对象成员同一口径，见BlockStmt.
      _closure_capture_del_text），接收者因此不会在值存活期间被回收；
    - **关键字实参**按**绑定后**的形参表（不含接收者）匹配：包装体的argNames/
      argTypes就是绑定后的形参表；
    - **空接收者**：NULL对类/接口实例与slice不是合法值，绑定处即报可捕获异常
      （报文与字段读取同款"null receiver: cannot get 'C.sm' on a null C"，
      见_null_legal_receiver_type）；包装入口另有NULL守卫，使同一条语句里紧随
      绑定之后的调用不会带着空接收者解引用（上报后语句末尾的异常检查会跳走）。

    C层实现：一个由编译器生成的Function结构体临时变量（与具名函数当值用同一
    形状，见VariableRef的包装路径）。$capture指向接收者（不与闭包那样再包一层
    捕获结构体：捕获物就是接收者本身）；syncPtr/asyncPtr指向本对象生成的两个
    包装入口，它们分别按方法调用的两种调用约定把接收者补回首个形参位置。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable,
                 receiver: Expression, method: MethodName,
                 receiver_type: TypeName, is_bound: bool = True) -> None:
        super().__init__(src_info, symbol_table)
        self._receiver: Expression = receiver
        self._method: MethodName = method
        self._receiver_type: TypeName = receiver_type
        # 接收者是否被**绑定**（`c.sm`）：绑定时接收者被捕获进函数值、不占形参
        # 位置；未绑定时（`C.sm`）接收者是函数类型的第一个形参
        self._is_bound: bool = is_bound
        self._wrap_name: Optional[str] = None
        self._recv_temp: Optional[LocalVariableName] = None
        # 值自身的函数类型（绑定时是方法类型去掉接收者；未绑定时就是方法类型）
        self._bound_type: FunctionTypeName = self._make_bound_type()
        self._inline_mapping: dict[str, str] = {}

    @property
    def is_bound(self) -> bool:
        """获取本值是否绑定了接收者（`c.sm`为真，`C.sm`为假）。"""
        return self._is_bound

    def _make_bound_type(self) -> FunctionTypeName:
        """构造值的函数类型：绑定时去掉接收者，未绑定时就是方法自身的类型。

        与方法的函数类型同类（同步方法给出FunctionTypeName、异步方法给出
        AsyncFuncTypeName）：函数值的调用约定按类型区分（见CallOp._get_func_text
        与set_func的_call_struct分支），类型同类才能走同一条调用路径。
        """
        t: FunctionTypeName = self._method.type
        if not self._is_bound:
            return t
        args: list[TypeName] = list(t.args[1:])
        returns: list[TypeName] = list(t.returns)
        if isinstance(t, AsyncFuncTypeName):
            return AsyncFuncTypeName(self._src_info, args, returns, None)
        return FunctionTypeName(self._src_info, args, returns)

    def set_receiver(self, receiver: Expression) -> None:
        """替换接收者表达式（实例化副本接上自己的接收者，见AttrOp.instantiation）。"""
        self._receiver = receiver

    @property
    def method(self) -> MethodName:
        """获取被绑定的方法。"""
        return self._method

    @property
    def bound_type(self) -> FunctionTypeName:
        """获取绑定后的函数类型（接收者已从形参表去掉）。"""
        return self._bound_type

    @property
    def receiver_is_null_checked(self) -> bool:
        """获取绑定处是否对接收者做"非空"检查（见_null_legal_receiver_type）。

        只在**绑定**形态有"绑定处"：未绑定的接收者是调用时传入的实参，其空值
        由调用方负责（与直接写`C.sm(c, 1)`同一处境）。
        """
        if not self._is_bound:
            return False
        return not _null_legal_receiver_type(self._receiver_type)

    @property
    def _captures_receiver(self) -> bool:
        """获取绑定值是否持有接收者的一个引用（$capture的释放入口据此生成）。

        与变量释放同一判据（见VariableName.release_text与type_holds_object）：
        持有值的是"对象类"（引用计数管理、有析构入口）且不是unsafe/cpart类
        （其内存由用户或C侧管理，不参与引用计数）。数组/元组/字符串同样由
        引用计数管理、有运行库的析构入口，故同样持有。基本类型与借用类型
        （C函数指针等）没有引用计数成员，不持有、也不生成释放入口。类型尚未
        完全实例化时（泛型模板体）不生成——模板本身不出C代码，实例化副本会
        按具体类型重建这段文本（见instantiation）。

        未绑定的值不持有任何东西（没有捕获），故恒为假。
        """
        if not self._is_bound:
            return False
        t: TypeName = self._receiver_type
        if not type_is_fully_concrete(t) or not type_holds_object(t):
            return False
        # cpart类里**声明了__del__**的按引用计数对象处理（type_holds_object为真，
        # 与变量释放/成员持有同判据）：绑定方法值持有接收者的一份引用，否则
        # 接收者在绑定之后最后一次使用处就被释放，方法值还活着时再调用就是
        # UAF（见.ai_changes/0.1/256五·D256-2）。没有__del__的cpart类按借用处理，
        # type_holds_object已为假。unsafe类仍不参与引用计数。
        if isinstance(t, ClassName) and t.is_unsafe:
            return False
        return True

    def _ensure_function_wrap(self) -> str:
        if self._wrap_name is None:
            self._wrap_name = self._symbol_table.get_counter()
        return self._wrap_name

    def _ensure_receiver_temp(self) -> str:
        """获取承载接收者值的临时量名字（接收者文本只求值一次）。

        接收者表达式可能不是简单量（`make().sm`）：捕获赋值、retain与空值检查
        都要读它，逐处内联会把它求值多次（每次生成一个新对象，只留一份）。
        提升为临时量与调用点的实参提升同一手法（见render_sync_arg_texts）。
        """
        if self._recv_temp is None:
            self._recv_temp = LocalVariableName(
                self._src_info, "$_recv$" + str(self._symbol_table.get_counter()),
                self._receiver_type)
        return self._recv_temp.name

    def _capture_del_name(self) -> str:
        """获取捕获释放入口的C名（释放接收者的那一个引用）。"""
        return f"{self._ensure_function_wrap()}$capture$del"

    def _sync_wrap_name(self) -> str:
        return f"{self._ensure_function_wrap()}$$syncWrap"

    def _async_wrap_name(self) -> str:
        return f"{self._ensure_function_wrap()}$$asyncWrap"

    @property
    def _virtual_slot(self) -> Optional[int]:
        """获取本方法在接收者静态类型上的虚槽位（不按虚分派时None）。

        判据与CallOp._virtual_slot一致：方法参与虚分派、接收者静态类型是类
        （含接口）且确有该槽位。槽位取自**接收者的静态类型**——实际对象可能是
        派生类实例，虚表布局沿继承链保持一致，故槽位下标通用。
        """
        if not self._method.is_virtual:
            return None
        if not isinstance(self._receiver_type, ClassName):
            return None
        return self._receiver_type.virtual_slot_index(self._method.virtual_identity)

    def _virtual_slot_text(self, slot: int, member: str, recv_text: str = "$$recv") -> str:
        """获取按虚槽位分派的槽位文本（接口取接口条目、类取虚表条目）。

        与CallOp._callee_text同一写法（见.ai_changes/0.1/161、170(c)）：接收者的
        静态类型是接口时经interfaceVfunc取其接口条目中的槽位数组，是类时取
        对象的虚表条目。槽位下标取自接收者的**静态类型**，沿继承链通用。
        接收者表达式文本由调用方给出：绑定形态是捕获环境解出的`$$recv`，
        未绑定形态是首个形参`__arg0`。
        """
        if isinstance(self._receiver_type, ClassName) and self._receiver_type.is_interface:
            return (f"{INTERFACE_VFUNC_FUNC}({recv_text}->$$vtable, "
                    f"(void *)&{self._receiver_type.vtable_name})[{slot}].{member}")
        return f"(({TYPE_INFO_T} *)({recv_text})->$$vtable)->vfunc[{slot}].{member}"

    def _sync_callee_text(self, recv_text: str) -> str:
        """获取同步包装体里调用被绑定方法的被调文本（接收者补回首参）。

        **动态分派**：虚方法取接收者的运行期虚表（或接口条目）槽位——这正是
        方法取值区别于直接调用具体实现的地方（未绑定形态的接收者来自实参，
        绑定形态来自捕获环境）。同步调用按方法自身的签名转换槽位里的函数
        指针（与CallOp._callee_text同一判据）。
        """
        slot: Optional[int] = self._virtual_slot
        if slot is None:
            return self._method.name
        cast_text: str = self._method.type.call_ptr_cast_text
        return f"(*({cast_text})({self._virtual_slot_text(slot, '$sync', recv_text)}))"

    def _async_callee_text(self, recv_text: str) -> str:
        """获取异步包装体里调用被绑定方法的被调文本（参数元组整包传递）。

        虚方法的槽位里存的是**普通函数指针**（`void *`，见runtime.h的
        VFuncSlot）：调用点（CallOp的异步入队）只把它赋给调用结构体的函数
        成员、由工作线程按统一签名转调，故那边无需转换；本包装体要**直接
        调用**它，必须按被调方法自身的$async签名转换——方法的$async入口按
        **完整**形参表（含接收者）建参数元组，与闭包不同（无末尾捕获元素，
        见definition.py的_async_body）。非虚方法取方法自身的$async名称。
        """
        slot: Optional[int] = self._virtual_slot
        if slot is None:
            return f"{self._method.as_async().name}"
        t: FunctionTypeName = self._method.type
        args_tuple: str = TupleTypeName(self._src_info, list(t.args)).c_calling_name
        rets_tuple: str = TupleTypeName(self._src_info, list(t.returns)).c_calling_name
        cast_text: str = f"void (*)({args_tuple}, {rets_tuple}, {LISTENER_T} *)"
        return f"(*({cast_text})({self._virtual_slot_text(slot, '$async', recv_text)}))"

    @property
    def _bound_arg_names(self) -> list[str]:
        """获取值自身的形参名表（绑定形态下接收者已去掉）。

        非静态方法的形参表首项在MethodName里就是接收者（名为`_this`，见其
        构造函数）：绑定时接收者被捕获、不占形参位置，故从第二项起；未绑定与
        静态方法都按方法自身的形参表（前者接收者是第一个形参）。

        未绑定形态的**接收者那一格改写成源码写不出的名字**（`$this`，词法层
        拒绝`$`）：接收者没有源码形参名、只能按位置传（见.ai_changes/0.1/46二.9的
        答复）。直接写在调用点上的`g(_this = k, x = 1)`已由编译期检查拒绝
        （见CallOp._check_method_value_kwarg_names），但别名、函数类型形参等
        间接路径到不了那个检查——运行期的关键字匹配以本表为准，改写后所有
        路径一视同仁：按关键字传接收者一律被"unexpected keyword argument"
        拒绝（见.ai_changes/0.1/242五·D2）。
        """
        if not self._is_bound or self._method.is_static:
            names: list[str] = list(self._method.arg_names)
            if not self._method.is_static and len(names) > 0:
                names[0] = "$this"
            return names
        return list(self._method.arg_names[1:])

    @property
    def front_text(self) -> Optional[str]:
        """生成函数值的分配与捕获赋值代码（引用计数为1）。

        绑定形态下接收者表达式先求值到一个临时量（见_ensure_receiver_temp）：
        它的文本在本段代码里出现多处（空值检查、$capture赋值、retain），逐处
        内联会把非简单量的接收者（`make().sm`）求值多次。临时量的声明随本段
        文本一起输出（与调用点的实参提升同一手法，见render_sync_arg_texts——
        同一front_text可能被渲染到不同的C作用域，各处各有一份声明）。未绑定
        形态没有捕获（接收者是调用时的第一个实参），只分配结构体。
        """
        wrap: str = self._ensure_function_wrap()
        arg_names: list[str] = self._bound_arg_names
        lines: list[str] = []
        if self._is_bound:
            recv_temp: str = self._ensure_receiver_temp()
            lines.append(f"{self._recv_temp.type_name_pair_calling} = {self._receiver.text};")
        lines.extend([
            f"{wrap} = ({FUNCTION_T} *)viola$malloc(sizeof({FUNCTION_T}));",
            f"{wrap}->$refCount = 1;",
            f"{wrap}->$parent = NULL;",
            f"{wrap}->$$vtable = (viola$lang$ptr)"
            f"{runtime_type_tag_expression(self._bound_type, self._symbol_table)};",
            f"{wrap}->asyncPtr = ({FUNCTION_ASYNC_PTR_T} *){self._async_wrap_name()};",
            f"{wrap}->syncPtr = ({FUNCTION_SYNC_PTR_T} *){self._sync_wrap_name()};",
        ])
        if not self._is_bound:
            # 未绑定：没有捕获环境，故无释放入口（与静态函数封装同形，见
            # VariableRef的包装路径）
            lines.append(f"{wrap}->$capture = NULL;")
            lines.append(f"{wrap}->$captureDel = NULL;")
        elif self.receiver_is_null_checked:
            # 空接收者：与字段读取同一口径（见_null_legal_receiver_type与
            # AttrOp._null_checked_field_text）——绑定处即上报（报文与字段读取
            # 同款），捕获仍写NULL，包装入口的NULL守卫使随后（同一条语句内）
            # 的调用不会带着空接收者解引用
            message: str = (f"null receiver: cannot get "
                            f"'{symbol_module.display_type_name(self._receiver_type, self._symbol_table)}"
                            f".{self._method.bare_name}' on a null "
                            f"{symbol_module.display_type_name(self._receiver_type, self._symbol_table)}")
            lines.append(
                f"{wrap}->$capture = ({recv_temp} != NULL ? (void *){recv_temp} : "
                f"({NULL_VALUE_ERROR_FUNC}({runtime_exception_ctor_text(self._symbol_table)}, "
                f"{c_string_literal(message)}, {source_file_literal(self._src_info)}, "
                f"{self._src_info.lineno}, listener), NULL));")
            self._append_capture_del(lines, recv_temp, wrap)
        else:
            lines.append(f"{wrap}->$capture = (void *){recv_temp};")
            self._append_capture_del(lines, recv_temp, wrap)
        # 调用本值是否可能触及wrapper/unsafe类对象（见_managed_flag_text与
        # runtime.h的Function.$managed）：随值走，异步调用点据此串行化
        lines.append(f"{wrap}->$managed = {self._managed_flag_text};")
        lines.extend(self._arg_names_setting_text(wrap, arg_names))
        lines.extend(function_arg_types_setting_text(wrap, self._bound_type.args, self._symbol_table))
        return "\n".join(lines)

    @property
    def _managed_flag_text(self) -> str:
        """获取本函数值$managed标志的初始值文本（见.ai_changes/0.1/245二.9的补充）。

        调用这个方法值会不会触及wrapper/unsafe类对象，由**绑定处的接收者**决定：

        - 接收者的静态类型是wrapper/unsafe类（含编译器内置的wrapper类型，如
          string/file/异常族，见is_source_wrapper）——恒真，填常量1；
        - 静态类型是接口或带虚表的类——实现类是谁只有运行期知道，填
          `viola$lang$isUnsafeManagedObject(接收者)`（与实参判据同一入口同一读法，
          NULL返回假，空接收者已由绑定处的空值检查单独上报）；
        - 未绑定（`C.sm`）与静态方法：接收者是调用时传入的实参，不在本值里，
          填常量0（该形状由被调实参的判据覆盖，见_managed_function_check_indices）。

        接收者临时量在front_text开头已求值（见_ensure_receiver_temp）：文本里
        出现多处（空值检查、捕获赋值、retain）而只求值一次。
        """
        if not self._is_bound:
            return "0"
        t: TypeName = self._receiver_type
        if _is_wrapper_or_unsafe_class(t):
            return "1"
        if isinstance(t, ClassName) and not t.is_c_part \
                and (t.is_interface or t.has_vtable_property):
            return f"{MANAGED_CHECK_FUNC}((viola$lang$ptr){self._ensure_receiver_temp()})"
        return "0"

    def _append_capture_del(self, lines: list[str], recv_temp: str, wrap: str) -> None:
        """追加捕获环境与捕获释放入口的填写（见front_text与_captures_receiver）。"""
        if self._captures_receiver:
            # 绑定值持有接收者的一个引用（见_captures_receiver）：NULL在此已
            # 排除（空值检查写的是NULL，或该类型的NULL是合法空值——后者
            # retain_text自身带非空守卫，对NULL不计数）
            lines.append(retain_text(recv_temp))
            lines.append(f"{wrap}->$captureDel = (void (*)(void *, void *)){self._capture_del_name()};")
        else:
            # 不持有引用的类型（借用类型、基本类型、unsafe/cpart类）没有释放
            # 入口：$capture只是被调方补回首参用的裸值
            lines.append(f"{wrap}->$captureDel = NULL;")

    def _arg_names_setting_text(self, wrap: str, arg_names: list[str]) -> list[str]:
        """获取填写绑定后形参名表（argNames）的代码行（与VariableRef同一形状）。"""
        result: list[str] = [
            f"{wrap}->argNames = (viola$lang$string$$array *)viola$malloc(sizeof(viola$lang$string$$array));",
            f"{wrap}->argNames->$refCount = 1;",
            f"{wrap}->argNames->$parent = NULL;",
            f"{wrap}->argNames->$$vtable = (viola$lang$ptr)&viola$lang$string$$array$$tag;",
            f"{wrap}->argNames->size = {len(arg_names)};",
            f"{wrap}->argNames->data = (viola$lang$string **)viola$mallocArray("
            f"{len(arg_names) if len(arg_names) > 0 else 1}, sizeof(viola$lang$string *));",
        ]
        for i, n in enumerate(arg_names):
            # 与definition.py填充argNames表处同一理由：表与调用点的关键字名都写
            # 源码名（见.ai_changes/0.1/243五·6）。
            # 未绑定形态的接收者那格是`$this`（源码写不出的占位名，见_bound_arg_names），
            # demangle_c_keyword对它原样返回
            result.append(f"{wrap}->argNames->data[{i}] = "
                          f"viola$lang$string$fromCharString(\"{symbol_module.demangle_c_keyword(n)}\");")
        return result

    @property
    def global_init_text(self) -> Optional[str]:
        return None

    @property
    def head_text(self) -> Optional[str]:
        return f"{FUNCTION_T} *{self._ensure_function_wrap()};"

    @property
    def outer_text(self) -> Optional[str]:
        """生成两个包装入口与捕获释放入口的定义。

        同步入口按Function结构体syncPtr的调用约定（形参..., 返回值槽位...,
        listener, void *捕获环境）：末尾的捕获环境即接收者指针（见$capture）。
        异步入口按asyncPtr的调用约定（参数元组（含末尾捕获元素）*, 返回元组*,
        listener）：接收者从参数元组末尾的捕获元素读出，再补回被绑定方法
        参数元组的**首项**整包转交（被调方的$async按其声明形参表解包）。
        """
        return "\n\n".join(filter(lambda x: x is not None,
                                  [self._sync_wrap_text(), self._async_wrap_text(),
                                   self._capture_del_text()]))

    def _sync_wrap_text(self) -> str:
        t: FunctionTypeName = self._method.type
        # 形参表：绑定时接收者被捕获（不在形参里），未绑定时接收者是第一个形参
        # （静态方法两种形态都没有接收者）
        if self._is_bound:
            args: list[TypeName] = list(t.args[1:])
            recv_text: Optional[str] = "$$recv"
        else:
            args = list(t.args)
            recv_text = "__arg0" if not self._method.is_static and len(args) > 0 else None
        rets: list[TypeName] = list(t.returns)
        arg_decls: str = ", ".join(f"{a.c_calling_name} __arg{i}" for i, a in enumerate(args))
        ret_decls: str = ", ".join(f"{r.c_assigning_name} __ret{i}" for i, r in enumerate(rets))
        params: str = ", ".join(filter(lambda x: x != "", [
            arg_decls, ret_decls, LISTENER_T + " *listener", "void *$$capture"]))
        call_names: list[str] = []
        if recv_text is not None:
            call_names.append(self._receiver_call_text(recv_text))
            call_names.extend(f"__arg{i}" for i in range(0 if self._is_bound else 1, len(args)))
        else:
            call_names.extend(f"__arg{i}" for i in range(len(args)))
        call_args: str = ", ".join(
            call_names + [f"__ret{i}" for i in range(len(rets))] + ["listener"])
        lines: list[str] = [f"static void {self._sync_wrap_name()}({params}) {{"]
        if self._is_bound:
            # 接收者从捕获环境读出（见front_text的$capture赋值）
            recv_type_text: str = self._receiver_type.c_calling_name
            lines.append(f"\t{recv_type_text}$$recv = ({recv_type_text})$$capture;")
        guard: list[str] = []
        guard_var: Optional[str] = self._guard_receiver_var(
            "__arg0" if recv_text is not None else None)
        if guard_var is not None:
            # 空接收者（见front_text的空值检查与_guard_receiver_var的判据）：
            # 调用被跳过，与直接调用`c.sm(1)`时空接收者的处置一致。返回槽位
            # 先写各自的零值：跳过调用时它们不会被被调方写入，而调用方可能
            # 已按"读到一份值"继续（同一条语句里的异常要到语句末尾才分发）。
            # **每次调用都上报**（见.ai_changes/0.1/47二.6的答复"应当每次都上报"）：
            # 绑定处那次上报可以被用户catch住，此后本值的每次调用原先都静默
            # 返回零值——用户拿到的是"值还在、调用无声无息地给零"；现在与
            # 未绑定形态的守卫同一处置（同一文案、同一位置口径：位置取方法
            # 取值那处表达式，即接收者变空的那处）
            guard.append(f"\tif ({guard_var} == NULL) {{")
            guard.extend(f"\t\t*__ret{i} = {_c_zero_value(r)};" for i, r in enumerate(rets))
            guard.append("\t\t" + self._null_receiver_report_text())
            guard.append("\t\treturn;")
            guard.append("\t}")
        callee: str = self._sync_callee_text(recv_text) if recv_text is not None \
            else self._method.name
        lines.extend([*guard, f"\t{callee}({call_args});", "}"])
        return "\n".join(lines)

    def _async_wrap_text(self) -> str:
        t: FunctionTypeName = self._method.type
        if self._is_bound:
            args: list[TypeName] = list(t.args[1:])
        else:
            args = list(t.args)
        rets: list[TypeName] = list(t.returns)
        args_tuple_cap: TupleTypeName = TupleTypeName(self._src_info, args + [VOID_PTR])
        full_args: TupleTypeName = TupleTypeName(self._src_info, list(t.args))
        rets_tuple: TupleTypeName = TupleTypeName(self._src_info, rets)
        params: str = f"{args_tuple_cap.c_calling_name} params, {rets_tuple.c_calling_name} returns, " \
                      f"{LISTENER_T} *listener"
        # 被绑定方法的$async按**完整**形参表（含接收者）解包（见definition.py的
        # _async_body）：接收者由本包装体补回首项。绑定形态的接收者来自参数元组
        # 末尾的捕获元素（调用点写`元组->$n = 值->$capture`，见ClosureCallArgs.
        # front_text），未绑定形态的接收者就是参数元组的第0项（捕获元素为NULL）。
        build: list[str] = [f"\t{full_args.c_alloc_name} __args;"]
        lines: list[str] = [f"static void {self._async_wrap_name()}({params}) {{"]
        if self._is_bound:
            recv_type_text: str = self._receiver_type.c_calling_name
            lines.append(f"\t{recv_type_text}$$recv = ({recv_type_text})params->${len(args)};")
            build.append(f"\t__args.$0 = ({t.args[0].c_calling_name})$$recv;")
            for i in range(len(args)):
                build.append(f"\t__args.${i + 1} = params->${i};")
            recv_text: Optional[str] = "$$recv"
        else:
            recv_text = "__args.$0" if not self._method.is_static and len(args) > 0 else None
            for i in range(len(args)):
                # 接收者（第0项）按方法声明的接收者类型转换：参数元组里那一格的类型
                # 是接收者的**静态**类型，派生接口上取到基接口声明的方法时两者不同
                # （与同步包装体的_receiver_call_text同一理由，见.ai_changes/0.1/243五·2）
                value_text: str = self._receiver_call_text(f"params->${i}") if i == 0 \
                    else f"params->${i}"
                build.append(f"\t__args.${i} = {value_text};")
        guard: list[str] = []
        guard_var: Optional[str] = self._guard_receiver_var(
            "params->$0" if recv_text is not None else None)
        if guard_var is not None:
            # 异步侧跳过时返回元组按零值写出（与同步侧写返回槽位同一口径）：
            # 等待点会把这些槽位取给目标，零值可读、不会带出未初始化的值。
            # **每次调用都上报**（与同步侧同一处置，见_sync_wrap_text该处的说明）
            guard.append(f"\tif ({guard_var} == NULL) {{")
            guard.extend(f"\t\treturns->${i} = {_c_zero_value(r)};" for i, r in enumerate(rets))
            guard.append("\t\t" + self._null_receiver_report_text())
            guard.append("\t\treturn;")
            guard.append("\t}")
        callee: str = self._async_callee_text(recv_text) if recv_text is not None \
            else f"{self._method.as_async().name}"
        lines.extend([*guard, *build, f"\t{callee}(&__args, returns, listener);", "}"])
        return "\n".join(lines)

    def _receiver_call_text(self, recv_text: str) -> str:
        """获取传给被调方的接收者实参文本（按方法声明的接收者类型补显式C转换）。

        静态调用的C函数与虚表槽位里的函数指针都以**被调方法声明的**接收者类型
        （`method.type.args[0]`）为第一个形参，而本值持有的接收者静态类型可能比
        它更派生：接口继承下，在派生接口`J`上取到基接口`I`声明的`m`时捕获的是
        `J *`，签名要求的却是`I *`。不转换时gcc按`-Wincompatible-pointer-types`
        直接报错（clang/zig cc只给警告，故Windows上此前看不出来，WSL的gcc 15
        实测`incompatible pointer type`），异步包装体写`__args.$0`时早已做同一
        转换（见_async_wrap_text的build），同步包装体此前漏了（见.ai_changes/0.1/
        243五·2）。类继承不会踩到：类的继承方法在派生类上取到的是接收者类型已
        随派生类替换的那份MethodName（见symbol的成员表刷新），转换恒为恒等。
        """
        args: list[TypeName] = self._method.type.args
        if len(args) == 0:
            return recv_text
        return f"({args[0].c_calling_name}){recv_text}"

    def _guard_receiver_var(self, unbound_var: Optional[str]) -> Optional[str]:
        """获取包装入口里空接收者守卫要检查的变量名（不做守卫时None）。

        守卫条件是"接收者表达式的NULL对该类型**不合法**"（见
        _null_legal_receiver_type，与直接调用的判据同源）：

        - 绑定形态（`c.m`）：接收者从捕获环境读出（`$$recv`）——NULL只可能来自
          **绑定失败**（NULL对该类型合法时绑定不失败，如空串/空数组/空元组，
          捕获写的就是那个合法空值），故绑定形态用`$$recv`；
        - 未绑定形态（`C.m`）：接收者是调用时给的（同步侧`__arg0`、异步侧参数
          元组的第0项），NULL也可能来自调用方；无接收者的静态方法返回None。

        **NULL是合法空值的接收者不做守卫**：string/数组/元组的NULL就是空串/空
        数组/空元组（见_null_legal_receiver_type），直接调用`s.lower()`对NULL串
        照常按空串处理，经方法值调用也必须同一口径。改前该分支只按"是否有接收
        者变量"判断，于是`auto h = s.lower; h()`（绑定）生成了引用`__arg0`的守卫
        ——绑定包装体里没有这个形参，C阶段报`use of undeclared identifier
        '__arg0'`（实测：绑定的`string.lower`与`int32[].length`方法值都编不过）；
        未绑定形态虽能编过，但把NULL串报成了`null receiver`异常，与直接调用不一致
        （见.ai_changes/0.1/243五·1）。
        """
        if not self._is_bound and unbound_var is None:
            return None
        if _null_legal_receiver_type(self._receiver_type):
            return None
        return "$$recv" if self._is_bound else unbound_var

    def _null_receiver_report_text(self) -> str:
        """未绑定形态包装体里的空接收者上报文本（见_sync_wrap_text的守卫）。

        与调用点的空接收者检查（CallOp._wrap_null_receiver_check）同一助手、
        同一报文与同一位置口径：类名取接收者的显示名、方法名取裸方法名
        （`toString`特例与CallOp._null_receiver_method_name一致），位置取
        **方法取值那处表达式**——包装体是共享的，用户的"调用点"到不了这里。
        """
        if self._method.bare_name == "_objectToString" and self._method.cls is StringTypeName:
            method_name: str = "toString"
        else:
            method_name = self._method.bare_name
        return (f"{NULL_RECEIVER_ERROR_FUNC}({runtime_exception_ctor_text(self._symbol_table)}, "
                f"{c_string_literal(symbol_module.display_type_name(self._receiver_type, self._symbol_table))}, "
                f"{c_string_literal(method_name)}, "
                f"{source_file_literal(self._src_info)}, {self._src_info.lineno}, listener);")

    def _capture_del_text(self) -> Optional[str]:
        """获取捕获释放入口：释放接收者的那一个引用（引用计数归零则析构）。

        由viola$lang$function$__del__在函数值引用计数归零时调用（见runtime.c），
        与闭包捕获对象成员同一契约（见BlockStmt._closure_capture_del_text）。
        析构入口按接收者的**静态类型**取（见symbol.destructor_name）：接口类型
        的__del__自身按实际类型的虚表$del分派（编译器为接口生成的析构如此，
        见BlockStmt._release_variable释放接口变量时的同一个调用），故不需要
        在此另做虚分派。

        未绑定的值没有捕获（见_captures_receiver），没有本入口。
        """
        if not self._is_bound or not self._captures_receiver:
            # 不持有接收者引用的类型（借用/基本/unsafe/cpart无__del__）没有释放
            # 入口：此时$captureDel恒为NULL（见_append_capture_del），再生成这个
            # 死函数会引用不存在的析构名（cpart无__del__时C报
            # `call to undeclared function 'main$M$__del__$_0'`），见开发疑问
            # 记录256五·D256-2
            return None
        recv_type_text: str = self._receiver_type.c_calling_name
        release: str = refcount_release_text(
            "$$recv", f"{destructor_name(self._receiver_type)}($$recv, listener);")
        return "\n".join([
            f"static void {self._capture_del_name()}(void *$$capture, {LISTENER_T} *listener) {{",
            f"\t{recv_type_text}$$recv = ({recv_type_text})$$capture;",
            "\n".join("\t" + line for line in release.split("\n")),
            "}"
        ])

    def as_async(self) -> "Expression":
        return self

    def as_inline(self, inline_mapping: dict[str, str]) -> "Expression":
        new_expr: BoundMethodValue = copy(self)
        new_expr._receiver = self._receiver.as_inline(inline_mapping)
        new_expr._inline_mapping = dict(inline_mapping)
        # 内联副本生成独立的包装临时变量与包装入口
        new_expr._wrap_name = None
        new_expr._recv_temp = None
        return new_expr

    def check_tail_recursive(self, func_name: str) -> "Expression":
        return self

    @property
    def inline_mapping(self) -> dict[str, str]:
        return self._inline_mapping

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Expression":
        new_expr: BoundMethodValue = copy(self)
        new_expr._receiver = self._receiver.instantiation(type_args)
        new_expr._method = self._method.instantiation(type_args)
        new_expr._receiver_type = self._receiver_type.instantiation(type_args)
        # 每个实例化副本生成独立的包装临时变量与包装入口（与VariableRef同一
        # 理由：实例化后的类型名、槽位都不同）
        new_expr._wrap_name = None
        new_expr._recv_temp = None
        new_expr._bound_type = new_expr._make_bound_type()
        return new_expr

    def optimize(self) -> "Expression":
        self._receiver = self._receiver.optimize()
        return self

    @property
    def _own_declared_temporaries(self) -> list[VariableName]:
        """绑定值包装体的临时变量（Function结构体指针），由所在语句统一释放。

        与具名函数当值用（见VariableRef._own_declared_temporaries）同一口径：
        包装体由head_text声明、front_text分配（引用计数为1），使用它的槽位都会
        自行retain，故本临时变量持有的那一次计数须由所属语句的临时变量释放
        归还，否则每次绑定泄漏一个Function结构体（连同其argNames/argTypes数组
        与接收者的那一份引用）。
        """
        if self._wrap_name is None:
            return []
        return [LocalVariableName(self._src_info, self._wrap_name, self._bound_type)]

    @property
    def release_text(self) -> Optional[str]:
        if self._wrap_name is None:
            return None
        wrap: str = self._wrap_name
        return refcount_release_text(
            wrap, f"{destructor_name(self._bound_type)}({wrap}, listener);\n{wrap} = NULL;")

    @property
    def return_type(self) -> TypeName:
        return self._bound_type

    def substitute(self, expr: dict[VariableName, "Expression"],
                   memo: Optional[dict[int, "Expression"]] = None) -> "Expression":
        memo, cached = _substitute_enter(memo, self)
        if cached is not None:
            return cached
        result: BoundMethodValue = copy(self)
        memo[id(self)] = result
        result._receiver = result._receiver.substitute(expr, memo)
        return result

    @property
    def tail_recursive_mark(self) -> Optional[str]:
        return None

    @property
    def text(self) -> str:
        return self._ensure_function_wrap()

    @property
    def used_variables(self) -> set[VariableName]:
        # 绑定形态下接收者的求值读取其变量；包装体自身的临时变量不在此列（见
        # transfers_ownership为假时使用方的处理）。未绑定形态的接收者是类型
        # 引用（`C.sm`），不读取任何变量
        if not self._is_bound:
            return set()
        return self._receiver.used_variables

    def validate(self) -> None:
        if not self._is_bound:
            # 未绑定形态的接收者是类型引用（`C.sm`）：类型位置而不是值，
            # 其"类名不能当值"的校验不适用于此（见AttrOp.validate）
            return
        self._receiver.validate()


class DeferredOverloadRef(Expression):
    """实参位置上"重载名待定"的函数引用（见.ai_changes/0.1/45二.10）。

    `call(ov, 41)`的`ov`是重载名：它的解析不能按**外层调用已有的实参类型**
    进行——外层调用与`ov`无关，`ov`只是它的一项实参——而应按被调方`call`在该
    实参位置上的**声明形参类型**解析，与同步的`call(inc, 41)`（inc只有一个
    声明，走符号表的无类型默认键）同一口径。

    但前端命令流里**实参先于被调方**（MAKE EXPR CALL_OP、每个实参后跟
    CALL ADD_ARG、被调方引用、CALL SET_FUNC，见compiler_vm），解析`ov`时被调方
    尚未入栈，无从取得形参类型。故此处先建一个占位表达式，等被调方解析出来
    后在调用项上按声明形参的类型解出具体重载（见CallOp.resolve_arg_overloads
    与CallOp.set_func开头的解析）。

    未被解出时（形参不是函数类型、或各重载给出的形参类型互相矛盾、或选不出
    唯一相符者），任何取用都报出定向文案"重载名不能直接当值用"，与
    `auto f = ov;`同一形状（见.ai_changes/0.1/240二.3）。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable,
                 name: str, candidates: list[FunctionName]) -> None:
        super().__init__(src_info, symbol_table)
        self._name: str = name
        # 只看名字的同名重载集合（报定向文案时的候选表）
        self._candidates: list[FunctionName] = list(candidates)
        # 解出的具体重载引用；未解出时为None（见_value）
        self._resolved: Optional[VariableRef] = None

    def match_declared_type(self, declared: TypeName) -> Optional[FunctionName]:
        """按声明处写出的类型从同名重载中选出唯一相符的一个（不相符时None）。

        判据与`(int32) -> (int32) f = ov;`的声明解析逐条一致
        （见compiler_vm.__resolve_overload_by_function_type）：以声明的参数类型
        走一次常规重载解析（与调用点同一套规则、同一可见性过滤），再要求候选的
        形参个数与声明一致、能赋给声明的函数类型、自身不是未实例化的泛型。
        恰好一个才算成功。
        """
        if not isinstance(declared, FunctionTypeName) or not type_is_fully_concrete(declared):
            # 形参类型本身还不是具体类型（泛型模板体等）：解析推迟不了，报定向文案
            return None
        candidates: list[FunctionName] = self._symbol_table.find_functions(
            self._name, list(declared.args), {}, visible_only=True)
        matches: list[FunctionName] = list(filter(
            lambda f: len(f.type.args) == len(declared.args)
            and len(list(filter(lambda x: x != "", f.type.generic_args_str or []))) == 0
            and f.type.convertible_to(declared, self._symbol_table.symbols),
            candidates))
        return matches[0] if len(matches) == 1 else None

    def resolve_to(self, func: FunctionName) -> None:
        """把占位解析为具体重载（见match_declared_type与resolve_arg_overloads）。"""
        # 模块级访问修饰符检查（278轮补）：占位按被调方声明的形参类型解出具体
        # 重载，受protected/private限制的模块级函数同样不能经此路径跨模块取用
        # （与被调方位置的重载解析在compiler_vm里选中后立即检查同一口径，
        # 见compiler_vm.__make_variable_ref的overloaded_func分支）。
        self._symbol_table.check_module_access(func)
        self._resolved = VariableRef(self._src_info, self._symbol_table, func)

    def report_non_function_target(self, target: TypeName) -> None:
        """目标是具体类型却不是函数类型时报出定向文案（见.ai_changes/0.1/45二.11的探索发现）。

        `int32 x = ov;`这类写法里目标与函数无关、占位永远解不出，`_value()`的
        "写出显式函数类型"建议不可能满足（把x改成函数类型是另一件事，函数值
        本来就不能赋给int32）；此处直接说明目标不是函数类型。含泛型参数/auto的
        目标不走本路径（模板体里T可能实例化成函数类型，auto的目标类型由值决定，
        两者都由_value()的既有文案给出），见AssignStmt.resolve_deferred_value_overloads
        的判据。
        """
        candidates: str = ", ".join(
            f"{symbol_module.display_function_name(f, self._symbol_table)}"
            f"({', '.join(symbol_module.display_type_name(t, self._symbol_table) for t in f.type.args)})"
            for f in self._candidates)
        raise CompilerException(
            f"Function {self._name} has multiple overloads and can not be assigned to "
            f"{symbol_module.display_type_name(target, self._symbol_table)}: the declared "
            f"type is not a function type (candidates: {candidates}).",
            self._src_info)

    def report_unmatched_function_target(self, target: TypeName) -> None:
        """目标是具体函数类型、但没有任何重载与之相符时报出定向文案（见.ai_changes/0.1/45二.11的探索发现）。

        `(int64) -> (int32) f = ov;`（重载只有(int32)/(uint32)）里用户已经写出
        显式函数类型，_value()的"写出显式函数类型"建议无从满足——差的是类型
        相符性而不是写法；此处直接说明没有相符的重载。
        """
        candidates: str = ", ".join(
            f"{symbol_module.display_function_name(f, self._symbol_table)}"
            f"({', '.join(symbol_module.display_type_name(t, self._symbol_table) for t in f.type.args)})"
            for f in self._candidates)
        raise CompilerException(
            f"Function {self._name} has multiple overloads and can not be assigned to "
            f"{symbol_module.display_type_name(target, self._symbol_table)}: no overload "
            f"matches the declared type (candidates: {candidates}).",
            self._src_info)

    @property
    def resolved_function(self) -> Optional[FunctionName]:
        """已解出的具体重载（未解出时None）。"""
        if self._resolved is None:
            return None
        # noinspection PyTypeChecker
        return self._resolved.var

    def _value(self) -> VariableRef:
        """取解出的引用；未解出时报定向文案（任何取用点共用）。"""
        if self._resolved is None:
            candidates: str = ", ".join(
                f"{symbol_module.display_function_name(f, self._symbol_table)}"
                f"({', '.join(symbol_module.display_type_name(t, self._symbol_table) for t in f.type.args)})"
                for f in self._candidates)
            raise CompilerException(
                f"Function {self._name} has multiple overloads: it can not be used "
                f"as a value before choosing one (write the explicit function type "
                f"to choose, e.g. `(int32) -> (int32) f = {self._name};`; "
                f"candidates: {candidates}).",
                self._src_info)
        return self._resolved

    # ---- 以下均为委托给解出的VariableRef的表达式接口（不定义处理逻辑） ----

    def as_async(self) -> "Expression":
        return self._value().as_async()

    def set_discard_returns(self) -> None:
        self._value().set_discard_returns()

    @property
    def deferred_release_text(self) -> Optional[str]:
        return self._value().deferred_release_text

    def as_inline(self, inline_mapping: dict[str, str]) -> "Expression":
        return self._value().as_inline(inline_mapping)

    def check_tail_recursive(self, func_name: str) -> "Expression":
        return self._value().check_tail_recursive(func_name)

    @property
    def front_text(self) -> Optional[str]:
        return self._value().front_text

    @property
    def global_init_text(self) -> Optional[str]:
        return self._value().global_init_text

    @property
    def head_text(self) -> Optional[str]:
        return self._value().head_text

    @property
    def inline_mapping(self) -> dict[str, str]:
        return self._value().inline_mapping

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Expression":
        return self._value().instantiation(type_args)

    @property
    def is_const(self) -> bool:
        return self._value().is_const

    @property
    def listener_name(self) -> Optional[str]:
        return self._value().listener_name

    def async_wait_lines(self, returns: Optional[list[VariableName]] = None) -> list[str]:
        return self._value().async_wait_lines(returns)

    @property
    def wait_text(self) -> Optional[str]:
        return self._value().wait_text

    @property
    def restore_convert_indices(self) -> list[int]:
        return self._value().restore_convert_indices

    def _restore_convert_guard(self, index: int) -> tuple[list[str], list[str]]:
        return self._value()._restore_convert_guard(index)

    @property
    def restore_scope_needed(self) -> bool:
        return self._value().restore_scope_needed

    def restore_text(self, var: VariableName) -> Optional[str]:
        return self._value().restore_text(var)

    def optimize(self) -> "Expression":
        return self._value().optimize()

    @property
    def outer_text(self) -> Optional[str]:
        return self._value().outer_text

    @property
    def release_text(self) -> Optional[str]:
        return self._value().release_text

    @property
    def return_type(self) -> TypeName:
        return self._value().return_type

    def substitute(self, expr: dict[VariableName, "Expression"],
                   memo: Optional[dict[int, "Expression"]] = None) -> "Expression":
        return self._value().substitute(expr, memo)

    @property
    def tail_recursive_mark(self) -> Optional[str]:
        return self._value().tail_recursive_mark

    @property
    def text(self) -> str:
        return self._value().text

    @property
    def used_variables(self) -> set[VariableName]:
        return self._value().used_variables

    def validate(self) -> None:
        """校验解出的引用；尚未解出时不报错（等待后续解析点）。

        赋值位置的占位在**值先于目标**入栈的命令流里创建（`f = ov;`的`ov`，
        见.ai_changes/0.1/45二.11）：值的命令之后才随ADD_VAR_NAME到达目标的声明
        类型，而SET_VAR_VALUE的处理（statement.AssignStmt.set_var_value）会先
        做一次validate——此刻必然还没解出，不能在这里报错。未解出的占位无论
        如何都会在下一次"取用"时报出定向文案（任何取用都经_value，如finish
        读return_type、渲染text），不校验不会让它静默通过。
        """
        if self._resolved is not None:
            self._resolved.validate()

    @property
    def transfers_ownership(self) -> bool:
        return self._value().transfers_ownership

    @property
    def transferred_temp(self) -> Optional[VariableName]:
        return self._value().transferred_temp

    def set_returns(self, returns: Optional[list[VariableName]], unpack: bool = True) -> bool:
        """函数值不承载多返回值：与VariableRef同口径（基类实现返回False）。

        签名带unpack只为与CallOp等实现同形（调用点对返回值表达式统一传参）。
        """
        return False

    @property
    def _own_declared_temporaries(self) -> list[VariableName]:
        """不委托（保持默认空表）。

        解出的VariableRef作为普通字段保留在_resolved上，Expression.
        declared_temporaries的图遍历会走到它并收下它声明的临时量
        （函数值包装结构体，见VariableRef._own_declared_temporaries）；
        这里再委托一次会重复登记、重复释放。
        """
        return []


def _resolve_deferred_placeholder(placeholder: DeferredOverloadRef,
                                  hint_types: list[TypeName]) -> None:
    """按一组候选形参类型尝试解析一个重载名占位（见resolve_deferred_arg_overloads）。"""
    distinct: list[TypeName] = []
    for t in hint_types:
        if all(t.name != u.name for u in distinct):
            distinct.append(t)
    matches: list[FunctionName] = []
    for t in distinct:
        matched: Optional[FunctionName] = placeholder.match_declared_type(t)
        if matched is not None and all(matched.name != f.name for f in matches):
            matches.append(matched)
    if len(matches) == 1:
        placeholder.resolve_to(matches[0])


def _resolve_deferred_method_value(arg: "AttrOp", hint_types: list[TypeName]) -> None:
    """按一组候选形参类型尝试解析一个方法取值（见.ai_changes/0.1/46二.2(b)）。

    规则与_resolve_deferred_placeholder同款（去重后逐个尝试、恰好解出同一个
    候选才算成功），选定依据换作方法取值按声明类型的判据（见
    AttrOp.resolve_method_value_by_arg_types）。解不出时保持未定，由取用点
    报出候选表与"写出显式函数类型"的写法。
    """
    arg.resolve_method_value_by_arg_types(hint_types)


def resolve_deferred_arg_overloads(arg_list: list[Expression], kwarg_dict: dict[str, Expression],
                                   hint_types: Callable[[int, Optional[str]], list[TypeName]]) -> None:
    """按被调方声明形参的类型解析实参位置上的重载名占位（见.ai_changes/0.1/45二.10）。

    `hint_types(i, kwarg_name)`：被调方各个同名重载在第i个位置实参（kwarg_name
    为None）或该关键字实参（kwarg_name给出，已按C名改名）处**声明的形参类型**；
    调用方按被调方的形状给出（自由函数取函数的形参表，方法取各类中同名方法的
    形参表，见CallOp.resolve_arg_overloads与CallOp.set_func开头的解析）。

    解析规则：把各处给出的形参类型去重后逐个尝试（见
    DeferredOverloadRef.match_declared_type），恰好解出**同一个**重载才算成功；
    解不出（形参不是函数类型、各重载给出的类型互相矛盾、或选不出唯一相符者）
    就保持未解状态——取用时报出定向文案（见DeferredOverloadRef._value）。

    实参位置上的**方法取值**（`call(C.pick, c, 41)`，见.ai_changes/0.1/46二.2(b)）
    用同一套规则按形参类型选定重载（见AttrOp.resolve_method_value_by_arg_types）。
    """
    for i, arg in enumerate(arg_list):
        if isinstance(arg, DeferredOverloadRef):
            _resolve_deferred_placeholder(arg, hint_types(i, None))
        elif isinstance(arg, AttrOp):
            _resolve_deferred_method_value(arg, hint_types(i, None))
    for name, arg in kwarg_dict.items():
        if isinstance(arg, DeferredOverloadRef):
            _resolve_deferred_placeholder(arg, hint_types(-1, name))
        elif isinstance(arg, AttrOp):
            _resolve_deferred_method_value(arg, hint_types(-1, name))


class Literal(ValueRef, ABC):
    """字面量表达式抽象基类。

    表示编译时常量值（数字、字符串、布尔值等）。
    所有字面量都被视为常量（is_const 返回 True），在优化阶段可用于常量折叠。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, value: str, t: TypeName) -> None:
        super().__init__(src_info, symbol_table)
        self._value: str = value
        self._type: TypeName = t

    def as_async(self) -> "Literal":
        return self

    @property
    def global_init_text(self) -> Optional[str]:
        return None

    @property
    def head_text(self) -> Optional[str]:
        return None

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Expression":
        return self

    @property
    def is_const(self) -> bool:
        return True

    def optimize(self) -> "Expression":
        return self

    @property
    def release_text(self) -> Optional[str]:
        return None

    @property
    def return_type(self) -> TypeName:
        return self._type

    @property
    def overload_argument_type(self) -> TypeName:
        """获取本字面量在重载解析里用的类型对象（见.ai_changes/0.1/44二.5）。

        单实参调用时"形参类型恰好等于实参的字面量类型"即选中该重载；判定在
        symbol.SymbolTable里做（见_prefer_literal_single_argument），而字面量与
        同类型的变量给出的是**同一个类型单例**（INT32/DOUBLE等都是symbol的模块级
        对象），仅凭类型对象无从区分二者。故这里给出一个**等价的副本**并打上标记
        （副本按名称比较/哈希，与原类型在任何按名比较、按类型查表处等价，见
        TypeName.__eq__/__hash__），标记只被重载解析的单实参判定读取。非基本类型
        的字面量（字符串等）原样返回：判定按C算术口径做（见same_arithmetic_type），
        对它们本就不适用。
        """
        if not isinstance(self._type, BaseTypeName):
            return self._type
        marked: TypeName = copy(self._type)
        marked._is_literal_argument = True
        return marked

    def substitute(self, expr: dict[VariableName, "Expression"],
                   memo: Optional[dict[int, "Expression"]] = None) -> "Expression":
        return self

    @property
    def text(self) -> str:
        return self._value

    @property
    def used_variables(self) -> set[VariableName]:
        return set()

    @property
    def value(self) -> Optional[int | float]:
        """字面量对应的 Python 原生值（用于常量折叠优化）。

        Returns:
            Python int 或 float 值，如果不是数值类型则返回 None。
        """
        return None


class StringLiteral(Literal):
    """字符串字面量表达式。

    将源语言中的字符串字面量编译为 C 代码中的运行时字符串对象。
    支持转义字符处理，使用 UTF-16 编码（非BMP码点写成代理对，见_as_utf16_units）。
    码元数据放在静态区（块作用域static数组，见front_text），求值只分配结构体本身。
    """
    # 转义表：键为反斜杠之后的字符，值为该转义对应的实际字符。
    # 手册283~294行只举了`\n`与`\\`两例、未列完整转义表，此处的字符集沿用
    # 本类原有实现（见.ai_changes/0.1/204五）
    _ESCAPES: dict[str, str] = {
        "\\": "\\",
        "\"": "\"",
        "'": "'",
        "n": "\n",
        "r": "\r",
        "t": "\t",
        "b": "\b",
        "f": "\f",
        "v": "\v",
        "0": "\0",
        "a": "\a"
    }

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, value: str) -> None:
        # noinspection PyTypeChecker
        super().__init__(src_info, symbol_table, value, StringTypeName)
        self._var_name: str = self._symbol_table.get_counter()

    def as_inline(self, inline_mapping: dict[str, str]) -> "Expression":
        # noinspection PyTypeChecker
        new_expr: StringLiteral = super().as_inline(inline_mapping)
        inline_mapping[self._var_name] = self._symbol_table.get_counter()
        new_expr._var_name = inline_mapping[self._var_name]
        return new_expr

    @property
    def front_text(self) -> str:
        # 长度是UTF-16码元数（非BMP码点占2个），与运行库的length字段一致
        unicode_data: list[int] = self._as_utf16_units()
        length: int = len(unicode_data)
        if length == 0:
            # 空字符串没有数据：不声明静态数组，data为NULL（见.ai_changes/0.1/205）
            return f"{self._var_name} = {STRING_T}$fromStaticData(NULL, 0);"
        # 码元数据放静态区：数组声明为块作用域的static常量数组（内容编译期确定），
        # 每次求值只分配结构体本身，不再malloc/memcpy一份数据。原先把码元写成
        # memcpy(..., (uint16_t[]){...})的复合字面量，每次求值两次分配+一次拷贝，
        # 长字面量还会在函数体里内联展开整个复合字面量（见.ai_changes/0.1/205）。
        # 数组名由_var_name派生，与变量一样随内联/实例化获得唯一名字。
        # 用非const数组：运行库的data字段非const，const数组会触发
        # -Wdiscarded-qualifiers。
        #
        # 两句外面再套一对花括号：同一个表达式可能被同一作用域生成两次——可异步
        # 调用的实参要为同步调用与异步元组各求值一次，两次用的是同一个变量名
        # （见CallOp的异步路径）。原先重复求值只是再malloc一遍，而static数组在
        # 同一作用域重复声明就是C层的重定义（regression_0里表现为
        # error: redefinition of '$$_1730$data'），花括号把声明关进独立作用域，
        # 重复生成互不冲突（见.ai_changes/0.1/205）。
        data_name: str = f"{self._var_name}$data"
        units_text: str = ", ".join(map(lambda unit: str(unit), unicode_data))
        return "\n".join([
            "{",
            f"static viola$lang$uint16 {data_name}[{length}] = {{ {units_text} }};",
            f"{self._var_name} = {STRING_T}$fromStaticData({data_name}, {length});",
            "}"
        ])

    @property
    def head_text(self) -> Optional[str]:
        return LocalVariableName(self._src_info, self._var_name, self._type).declaration_text

    @property
    def _own_declared_temporaries(self) -> list[VariableName]:
        """承载字面量对象的变量（见head_text）同样要登记为临时变量。

        front_text把新分配的字符串对象写进_var_name、由它持有一份计数，而该变量
        不参与任何语句的used_variables，其归还只由所在块的释放语句完成——
        尾递归函数里那条释放语句排在`goto …$$tailRecursiveCleanup`（见
        TailRecursiveCall.front_text）之后，循环回跳路径根本走不到它，于是
        内联对象实参每轮泄漏一份（实测`r = loopObj(s + "a", n - 1);`循环10万轮
        净增4000000字节，pre-var形状因临时量是本地声明的局部变量而不泄漏，
        见.ai_changes/0.1/210第二条）。登记之后它进入declared_temporaries，
        与调用结果临时量（CallOp._own_declared_temporaries）走同一条既有路径：
        被SqDef._cleanup_variables收进cleanup_vars，进而进入尾递归函数的
        "循环回跳清理"变量表loop_cleanup_vars（见SqDef._source），回跳前
        统一释放。释放是幂等的（各释放点都会把变量置空，见_release_variable），
        与所在块的释放语句重复执行无害。
        """
        return [LocalVariableName(self._src_info, self._var_name, self._type)]

    @property
    def is_const(self) -> bool:
        return False

    @property
    def release_text(self) -> Optional[str]:
        # 调用string的析构函数而非直接free：字符串对象另有data缓冲区，
        # 直接free结构体会漏掉缓冲区（见.ai_changes/0.1/190）
        return refcount_release_text(
            self._var_name,
            f"{STRING_T}$__del__$_0({self._var_name}, listener);\n{self._var_name} = NULL;")

    @property
    def text(self) -> str:
        return self._var_name

    def validate(self) -> None:
        pass

    @property
    def used_variables(self) -> set[VariableName]:
        return {LocalVariableName(self._src_info, self._var_name, self._type)}

    @staticmethod
    def _utf16_units(text: str) -> list[int]:
        """将Python字符串转换为UTF-16码元序列（非BMP码点写成代理对）。

        与statement.py中调试标记文本的转换一致：运行库以UTF-16存储字符串
        （viola_libs/viola/lang/string.c的fromCharString/toCharString均按代理对
        转换，length字段为码元数），故字面量也必须按码元落盘。
        """
        encoded: bytes = text.encode("utf-16-le")
        return [int.from_bytes(encoded[i:i + 2], "little") for i in range(0, len(encoded), 2)]

    @staticmethod
    def _unescape(text: str) -> str:
        """单趟从左到右扫描，把字面量载荷里的转义还原为实际字符。

        每读到反斜杠就看它的下一个字符并查 _ESCAPES，每个字符只处理一次。
        原先按 _REPLACEMENTS 的顺序逐条 str.replace 且不做扫描：`"\\"→"\"`
        排在最前，其后的`\n`/`\b`/`\a`等规则又把刚生成的那个反斜杠连同后一个
        字符吃了一遍——"a\\b"于是得到 a、退格符(8)、b，Windows路径字面量
        "dir\\file"同样必坏，而手册283~294行说`\\`表示一个反斜杠
        （见.ai_changes/0.1/204五）。
        未识别的转义（含结尾孤立的反斜杠）原样保留：手册未列转义表，无从判定
        "未识别转义应报错"，保留原样与原有实现的取值最接近。

        Returns:
            还原转义后的字符串。
        """
        text_length: int = len(text)
        result: list[str] = []
        index: int = 0
        while index < text_length:
            char: str = text[index]
            escaped: str = text[index + 1] if index + 1 < text_length else ""
            if char == "\\" and escaped in StringLiteral._ESCAPES:
                result.append(StringLiteral._ESCAPES[escaped])
                index += 2
                continue
            result.append(char)
            index += 1
        return "".join(result)

    def _as_utf16_units(self) -> list[int]:
        """将字符串转换为UTF-16码元列表。

        先单趟扫描还原转义字符（每个字符只处理一次，见_unescape），再按UTF-16
        码元展开（非BMP码点占两个码元）。
        此前按码点（ord）逐一写入uint16_t，非BMP码点被静默截断：
        "😀"（U+1F600）写成(uint16_t[]){128512}，运行期得到0xF600；
        同时length按码点数计，与运行库的码元口径不一致（见.ai_changes/0.1/204五）。
        还原结果不回写self._value：front_text可能被多次取用，回写后再次还原
        会把"\\n"这类"反斜杠+字符"的结果又转义一遍。
        原先还要按 _STRING_CHUNK_SIZE 分块（适配C编译器的数组初始化限制），
        数据移入静态数组后一次写出整个初始化式即可，分块逻辑随之删除
        （见.ai_changes/0.1/205）。

        Returns:
            UTF-16码元列表，长度为编译期常量。
        """
        return self._utf16_units(self._unescape(self._value))


class BoolLiteral(Literal):
    """布尔字面量表达式。

    表示 true 或 false，编译为 C 代码中的 BOOL 类型值。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, value: str) -> None:
        # noinspection PyTypeChecker
        super().__init__(src_info, symbol_table, value, BOOL)

    def validate(self) -> None:
        pass

    @property
    def value(self) -> bool:
        return self._value == "true"


class IntegerLiteral(Literal):
    """整数字面量表达式。

    支持多种整数类型：INT32、UINT32、INT_N（有符号自定义位宽）、UINT_N（无符号自定义位宽）。
    位宽通过后缀语法指定，例如 42i8 表示 INT8，42u16 表示 UINT16。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, value: str, lexing_type: str = "INT32") -> None:
        match lexing_type:
            case "INT32":
                # 无后缀整数字面量按值定类型，与前端一致（见_type_by_value）
                t = IntegerLiteral._type_by_value(value, src_info)
            case "UINT32":
                t = UINT32
            case "SIZE_T":
                t = SIZE_T
            case "INT_N":
                if "i" in value:
                    bits_num: str = value.split("i")[1]
                else:
                    bits_num = value.split("I")[1]
                match bits_num:
                    case "":
                        # i 后缀不带位数时表示默认长度的整型
                        t = INT
                    case "8":
                        t = INT8
                    case "16":
                        t = INT16
                    case "32":
                        t = INT32
                    case "64":
                        t = INT64
                    case _:
                        raise CompilerException(
                            f"Invalid integer suffix: 'i{bits_num}' (the bit width must be "
                            f"8, 16, 32 or 64).", src_info)
                value = IntegerLiteral._strip_suffix(value)
            case "UINT_N":
                if "u" in value:
                    bits_num: str = value.split("u")[1]
                else:
                    bits_num = value.split("U")[1]
                match bits_num:
                    case "":
                        # u 后缀不带位数时表示默认长度的无符号整型
                        t = UINT
                    case "8":
                        t = UINT8
                    case "16":
                        t = UINT16
                    case "32":
                        t = UINT32
                    case "64":
                        t = UINT64
                    case _:
                        raise CompilerException(
                            f"Invalid integer suffix: 'u{bits_num}' (the bit width must be "
                            f"8, 16, 32 or 64).", src_info)
                value = IntegerLiteral._strip_suffix(value)
            case _:
                raise CompilerException(f"Invalid lexing type: {lexing_type}", src_info)
        value = IntegerLiteral._normalize(value)
        # 后缀只表达C中的类型：写出的值超出该类型范围时按**字面量自身的类型**回绕
        # （`200i8`就是-56，见.ai_changes/0.1/221二.5）。C里按该类型的常量转换即此
        # （值超出目标范围时按2^N取模，zig cc/clang如此）；原先不截断，同一字面量
        # 在`int64 x = 200i8;`里是200、在`int8 y = 200i8;`里是-56（按使用位置定值），
        # 且折叠侧以200参与运算、运行期以-56参与运算，两侧不再一致。
        info: Optional[tuple[int, bool]] = _fold_int_info(t)
        if info is not None:
            value = IntegerLiteral._truncate_text(value, info)
        super().__init__(src_info, symbol_table, value, t)
        # 生成的C里的文本（见_c_literal_text）。_value保持"去后缀"的Viola文本：
        # value属性/_parse_int/折叠的语义完全不变，只有输出的C文本带类型后缀。
        self._c_text: str = IntegerLiteral._c_literal_text(value, t)

    @staticmethod
    def _truncate_text(value: str, info: tuple[int, bool]) -> str:
        """把字面量文本的值按它自己的类型回绕（见.ai_changes/0.1/221二.5）。

        值本就在该类型范围内时文本原样保留（十六进制/八进制写法不被改成十进制）。
        非数值文本（切片默认值用的I_SIZE_MAX等宏名）原样返回。
        """
        try:
            int_value: int = IntegerLiteral._parse_int(value)
        except ValueError:
            return value
        truncated: int = _fold_int_value(int_value, info)
        return value if truncated == int_value else str(truncated)

    @staticmethod
    def _type_by_value(value: str, src_info: SourceInfo) -> TypeName:
        """按值决定无后缀整数字面量（词法类型INT32）的类型（见.ai_changes/0.1/204五）。

        与前端expression_parser._parse_int的“能容纳则提升”规则完全一致：
        值在int32范围内为INT32，超出但可容纳于int64为INT64，再超出到uint64为
        UINT64，超出uint64范围报编译错误（而非静默回绕）。

        取值路径有两条，判据相同因而等价：源码中写出的字面量由前端在解析期
        按值补上i64/u64后缀（快路径，见_parse_int），后端此处的分支只对不经
        前端的字面量——常量折叠（BinaryMathOp/UnaryMathOp.optimize）、枚举取值
        等合成出的字面量——作同样的判断（兜底路径）。两条路径都保证同一条
        不变式：_type为INT32的字面量，其值必定落在int32范围内（修复前折叠出的
        大字面量宣告为INT32而文本是宽值，该不变式不成立）。

        注意：本处定的是**字面量自身**的类型，使用位置看到的类型可能更早确定
        ——方法解析（如`.toString()`）在optimize之前完成，接收者若为常量表达式，
        解析到的仍是折叠前的类型（见.ai_changes/0.1/204五；探针u5_int_backend2
        记录了该现象）。

        常量折叠可能产生负值（一元负号，见NegOp），其C字面量形式与正值同样
        合法：低于INT32_MIN的负值按int64处理，否则仍为int32。
        """
        int_value: int = IntegerLiteral._parse_int(IntegerLiteral._normalize(value))
        if int_value > _UINT64_MAX:
            raise CompilerException(f"Integer literal out of range: {value}", src_info)
        if int_value > _INT64_MAX:
            return UINT64
        if int_value > _INT32_MAX or int_value < _INT32_MIN:
            return INT64
        return INT32

    @property
    def text(self) -> str:
        """生成的C里的字面量文本（带C类型后缀，见_c_literal_text）。"""
        return self._c_text

    @staticmethod
    def _c_literal_text(value: str, t: TypeName) -> str:
        """把规范化的整数字面量文本写成C里"值与类型都对得上"的形式。

        - 类型体现在C的类型后缀上（见_INT_C_SUFFIX）：int64→LL、uint64/size_t→ULL、
          uint32/uint→u；比int窄的类型不加后缀（C的整型提升为int，与折叠同一口径）；
        - 该类型的最小值不能写成"负号+绝对值"：内层字面量的绝对值超出该类型，C会把它
          提升成更宽的类型——`-2147483648`在C里的类型是long long（见.ai_changes/0.1/220），
          而`-9223372036854775808`的内层字面量直接越界、落在unsigned long long上。
          故两个下界改写成等价的常量表达式；
        - 非数值文本（切片默认值用的I_SIZE_MAX等宏名）原样输出。
        """
        suffix: str = _INT_C_SUFFIX.get(t, "")
        text: str = IntegerLiteral._strip_suffix(value)
        try:
            int_value: int = IntegerLiteral._parse_int(text)
        except ValueError:
            return value
        if suffix == "" and int_value == _INT32_MIN:
            return "(-2147483647 - 1)"
        if suffix == "LL" and int_value == _INT64_MIN:
            return "(-9223372036854775807LL - 1)"
        return f"{text}{suffix}"

    @staticmethod
    def _strip_suffix(value: str) -> str:
        """去除整数字面量的类型后缀（如 114514i64 -> 114514）。"""
        for i, ch in enumerate(value):
            if ch in "iuIU":
                return value[:i]
        return value

    @staticmethod
    def _normalize(value: str) -> str:
        """将整数字面量转换为 C99 兼容的形式（0o 前缀转为 0 前缀，0b 前缀转为十进制）。

        进制前缀的大小写同义：手册允许`0o`/`0O`、`0b`/`0B`、`0x`/`0X`，词法器
        对这些前缀字符同样大小写皆收（CHAR_O等由_get_char_token按char.upper()
        生成）。此前只认小写前缀，`0O123`这类写法原样进入C代码，由C编译器报
        "invalid octal constant"之类的错误（见.ai_changes/0.1/204五）。
        `0X`前缀本就是合法的C写法（_parse_int亦按十六进制解析），无需改写。
        """
        if value[:2].lower() == "0o":
            return "0" + value[2:]
        if value[:2].lower() == "0b":
            return str(int(value, 2))
        return value

    def validate(self) -> None:
        pass

    @property
    def value(self) -> int:
        return IntegerLiteral._parse_int(self._value)

    @staticmethod
    def _parse_int(value: str) -> int:
        """按进制前缀将规范化的整数字面量解析为 Python int（用于常量折叠）。

        常量折叠合成出的字面量带有C的类型后缀（如 `705032704u`、`5ull`、`5i64`，
        见.ai_changes/0.1/205）：后缀只表达C中的类型、不参与取值。十六进制数字与
        八进制数字都不含u/U/l/L，故先去掉结尾的这几个字符是安全的。
        """
        value = value.rstrip("uUlL")
        if value.startswith("0x") or value.startswith("0X"):
            return int(value, 16)
        if len(value) > 1 and value[0] == "0":
            # 前导0的八进制形式（C99兼容）
            return int(value, 8)
        return int(value, 10)


class FloatLiteral(Literal):
    """浮点数字面量表达式。

    以 'f' 结尾的为 FLOAT（单精度）、以 'l' 结尾的为 FLOAT128（长双精度，
    见runtime.h的`typedef long double viola$lang$float128`）、否则为 DOUBLE
    （双精度）。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, value: str) -> None:
        suffix: str = ""
        # 后缀大小写同义（词法器对F/L两种都作同一种状态转移）；原先只剥小写，
        # `1.5F`/`1e3L`的文本带着后缀进float()/C输出（大写F在常量折叠处报
        # `could not convert string to float`，见.ai_changes/0.1/254五·255.12）
        lower_value: str = value.lower()
        if lower_value.endswith("f"):
            t = FLOAT
            value, suffix = value[:-1], "f"
        elif lower_value.endswith("l"):
            # l 后缀表示128位浮点型，暂按长双精度处理
            t = FLOAT128
            value, suffix = value[:-1], "l"
        else:
            t = DOUBLE
        # noinspection PyTypeChecker
        super().__init__(src_info, symbol_table, value, t)
        # 生成的C里的文本：字面量的C类型必须与它的Viola类型一致，否则外层运算在C层
        # 按C自己的规则重新定型（`0.1f + 0.2f`按double求值），折叠结果与运行期结果
        # 不再逐位一致（见.ai_changes/0.1/221二.3）。`_value`保持"去后缀"的Viola文本，
        # 只有输出的C文本带类型后缀——与_fold_float_literal_text同一形态。
        self._c_text: str = f"{value}{suffix}"

    def validate(self) -> None:
        pass

    @property
    def text(self) -> str:
        """生成的C里的字面量文本（带C类型后缀，见本类__init__）。"""
        return self._c_text

    @property
    def value(self) -> float:
        return float(self._value)


class SliceRef(ValueRef):
    """切片表达式。

    表示 [start:end:step] 形式的切片操作，编译为运行时 SliceTypeName 对象。
    默认值为 start=0、end=I64_MAX、step=1。

    下界/上界"是否被写出"另有两个标记（_has_start/_has_end）：它们的默认值
    与显式写出的某个值在运行期可能完全同值，仅凭字段无法区分——end的默认值
    I_SIZE_MAX与显式写-1不可区分（s[:-1]去掉最后一个元素、s[2:]到末尾，
    见.ai_changes/0.1/205），start的默认值0与显式写0不可区分（a[::-1]整个容器
    逆序、a[0::-1]只取下标0，见.ai_changes/0.1/206一.5）。故把两个标记分别写入
    切片对象的hasStart/hasEnd字段，由运行期按字段判定（见viola_libs/viola/
    runtime.h的struct viola$lang$slice）。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table)
        self._is_finished: bool = False
        self._start: Expression = IntegerLiteral(src_info, symbol_table, "0")
        self._end: Expression = IntegerLiteral(src_info, symbol_table, I_SIZE_MAX, "SIZE_T")
        self._step: Expression = IntegerLiteral(src_info, symbol_table, "1")
        # 上界是否被写出：默认为否（[:a]、[::c]等省略形式不调用set_end），
        # 只有set_end被调用才置位。前端的_parse_slice对"写了上界"的形式
        # 一律发出CALL SET_END（见.ai_changes/0.1/205）
        self._has_end: bool = False
        # 下界是否被写出（见.ai_changes/0.1/206一.5与208）：同样只有set_start被
        # 调用才置位。前端的_parse_slice对"写了下界"的形式一律发出CALL
        # SET_START，故两者一致
        self._has_start: bool = False
        self._temp_var: LocalVariableName = LocalVariableName(src_info, self._symbol_table.get_counter(),
                                                              SliceTypeName)

    def as_async(self) -> "Expression":
        return self

    @property
    def front_text(self) -> Optional[str]:
        results: list[Optional[str]] = [
            self._start.front_text if self._start else None,
            self._end.front_text if self._end else None,
            self._step.front_text,
            f"{self._temp_var.name} = ({SliceTypeName.c_calling_name})viola$malloc(sizeof({SliceTypeName.c_alloc_name}));",
            # $refCount/$parent必须显式初始化：析构函数按其取值决定是否释放
            # （见release_text）。未初始化时析构会读到垃圾值，$refCount恰为0
            # 且$parent非空时会对野指针写入而崩溃（见.ai_changes/0.1/119）
            f"{self._temp_var.name}->$refCount = 1;",
            f"{self._temp_var.name}->$parent = NULL;",
            # 运行期类型信息（偏移16，见.ai_changes/0.1/216）：切片的实际类型即
            # viola.lang.slice，供(as X)与object值的运行期判别
            f"{self._temp_var.name}->$$vtable = (viola$lang$ptr)&viola$lang$type$slice$$tag;",
            f"{self._temp_var.name}->start = {self._start.text};",
            f"{self._temp_var.name}->end = {self._end.text};",
            f"{self._temp_var.name}->step = {self._step.text};",
            # hasEnd/hasStart必须显式写出：malloc出的切片对象内容未初始化，
            # "上界是否写出"若读到垃圾值，s[2:]会按显式上界（I_SIZE_MAX的二补码-1）
            # 处理而返回空切片（见.ai_changes/0.1/205）；"下界是否写出"若读到垃圾值，
            # a[::-1]会被当成a[0::-1]（只取一个元素，见.ai_changes/0.1/208）
            f"{self._temp_var.name}->hasEnd = {1 if self._has_end else 0};",
            f"{self._temp_var.name}->hasStart = {1 if self._has_start else 0};"
        ]
        return "\n".join(filter(lambda x: x is not None, results))

    @property
    def global_init_text(self) -> Optional[str]:
        expr: list[Optional[Expression]] = [
            self._start,
            self._end,
            self._step
        ]
        results: list[Optional[str]] = list(map(lambda x: x.global_init_text if x else None, expr))
        return "\n".join(filter(lambda x: x is not None, results))

    @property
    def head_text(self) -> Optional[str]:
        expr: list[Optional[Expression]] = [
            self._start,
            self._end,
            self._step
        ]
        results: list[Optional[str]] = list(map(lambda x: x.head_text if x else None, expr)) + [
            # 用declaration_text而非type_name_pair_calling：后者不含结尾分号，
            # 也不给对象类型加初值——切片临时量是引用计数对象，异常清理路径以
            # `if (var)`判断是否持有对象，声明缺初值时栈上垃圾值会被误判为有效
            # 对象而被释放（段错误/挂起，见.ai_changes/0.1/84与203二.6）
            self._temp_var.declaration_text]
        return "\n".join(filter(lambda x: x is not None, results))

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Expression":
        """实例化切片表达式的起止与步长。

        原先此处直接返回self：切片的三段表达式保留模板的语句对象，泛型函数体内
        的切片（如`accumulated[accumulated.length() - inputs.length():]`）因而
        输出占位类型的C名（如T$$array$length$_0），生成的C无法编译
        （见.ai_changes/0.1/200）。

        "上界/下界是否写出"（_has_end/_has_start）是普通标志字段，copy(self)会
        一并复制；substitute()与as_inline()同样经copy(self)，故各路径都保留
        这两个标记（见.ai_changes/0.1/205、208）。
        """
        new_expr: SliceRef = copy(self)
        new_expr._start = self._start.instantiation(type_args)
        new_expr._end = self._end.instantiation(type_args)
        new_expr._step = self._step.instantiation(type_args)
        return new_expr

    @property
    def is_const(self) -> bool:
        return False

    def optimize(self) -> "Expression":
        self._start = self._start.optimize()
        self._end = self._end.optimize()
        self._step = self._step.optimize()
        return self

    @property
    def release_text(self) -> Optional[str]:
        return refcount_release_text(
            self._temp_var.name, f"free({self._temp_var.name});")

    @property
    def return_type(self) -> TypeName:
        return SliceTypeName

    def set_end(self, end: Expression) -> None:
        """设置切片结束索引。

        调用本方法即表示用户写出了上界（置_has_end），运行期据此把end按有符号
        数解释（负值从末尾计数）；未调用时end保持默认的I_SIZE_MAX且hasEnd为0，
        运行期按容器长度处理（见.ai_changes/0.1/205）。

        Args:
            end: 结束索引表达式（必须为整数类型）。
        """
        self._check_bound_is_int(end, "end", self._symbol_table, end.src_info)
        self._end = end
        self._has_end = True

    def set_start(self, start: Expression) -> None:
        """设置切片起始索引。

        调用本方法即表示用户写出了下界（置_has_start），运行期据此把"下界是否
        写出"作为独立于取值的判定量：省略下界时按步长决定取值（负步长从末尾
        开始，即a[::-1]是整个容器逆序），这与显式写0（a[0::-1]只取下标0）在
        CPython里结果不同（见.ai_changes/0.1/206一.5与208）。

        Args:
            start: 起始索引表达式（必须为整数类型）。
        """
        self._check_bound_is_int(start, "start", self._symbol_table, start.src_info)
        self._start = start
        self._has_start = True

    def set_step(self, step: Expression) -> None:
        """设置切片步长。

        Args:
            step: 步长表达式（必须为整数类型）。
        """
        self._check_bound_is_int(step, "step", self._symbol_table, step.src_info)
        self._step = step

    def substitute(self, expr: dict[VariableName, "Expression"],
                   memo: Optional[dict[int, "Expression"]] = None) -> "Expression":
        memo, cached = _substitute_enter(memo, self)
        if cached is not None:
            return cached
        new_expr: SliceRef = copy(self)
        memo[id(self)] = new_expr
        new_expr._start = self._start.substitute(expr, memo)
        new_expr._end = self._end.substitute(expr, memo)
        new_expr._step = self._step.substitute(expr, memo)
        return new_expr

    @property
    def text(self) -> str:
        return self._temp_var.name

    @property
    def used_variables(self) -> set[VariableName]:
        result: set[VariableName] = {self._temp_var}
        for expr in [self._start, self._end, self._step]:
            if expr:
                result.update(expr.used_variables)
        return result

    @staticmethod
    def _check_bound_is_int(expr: Expression, what: str,
                            symbol_table: SymbolTable, src_info: SourceInfo) -> None:
        """校验切片的下界/上界/步长是整型（见.ai_changes/0.1/224五.12）。

        切片下标的类型原先只在validate里按INT_TYPES断言，不满足时抛
        InternalCompilerException——浮点/字符串下界（`a[0.5:2.0]`）因此以
        "内部错误，请上报"的形式把诊断漏给用户（实测）。改为正常报错：与
        下标位置同一口径（浮点会被截断、超范围是C的未定义行为；CPython对
        浮点切片边界同样抛TypeError）。
        :param expr: 下界/上界/步长表达式。
        :param what: 出错项的中文名（报错文本用英文说明位置）。
        :param symbol_table: 符号表（取类型的源码写法）。
        :param src_info: 报错位置。
        """
        bound_type: TypeName = expr.return_type
        if bound_type in INT_TYPES:
            return
        note: str = ""
        if isinstance(bound_type, BaseTypeName) and bound_type in _FOLD_FLOAT_RANK:
            note = (" (a floating point bound would be truncated, and an out-of-range one "
                    "is undefined in C)")
        raise CompilerException(
            f"The slice {what} must be an integer, but "
            f"{symbol_module.display_type_name(bound_type, symbol_table)} is given{note}.",
            src_info)

    def validate(self) -> None:
        self._check_bound_is_int(self._start, "start", self._symbol_table, self._start.src_info)
        self._check_bound_is_int(self._end, "end", self._symbol_table, self._end.src_info)
        self._check_bound_is_int(self._step, "step", self._symbol_table, self._step.src_info)
        self._start.validate()
        self._end.validate()
        self._step.validate()


def merged_array_element_type(left: TypeName, right: TypeName, src_info: SourceInfo) -> TypeName:
    """求两个"数组字面量元素类型"的公共类型（见ArrayRef.add_value与.ai_changes/0.1/216）。

    递归处理嵌套数组：两侧相同取它本身；两侧都是数组时下探一层再统一（结果仍是
    该层的数组类型）；两侧都是类时取`shared_parent`；其余情形（含统一不出来）
    退回`object`——与`[Cat(1), Dog(2)]`这类字面量统一为`object`同一口径
    （数组按元素类型协变，`Cat[]`与`Dog[]`的公共类型因此是`object[]`）。

    :param left: 已有元素类型。
    :param right: 新加入元素类型。
    :param src_info: 源代码信息（新建的数组类型用）。
    :return: 两者的公共类型。
    """
    # 空数组字面量的类型（EmptyArrayTypeName）没有元素类型：与任何数组求公共
    # 类型都应得到另一个（`[[1], []]`的外层元素类型是int32[]，`[[], []]`
    # 仍是空数组类型）。原先两个空字面量走到下面的递归分支，读element_type
    # 直接报"Element type not specified"（见.ai_changes/0.1/264二.3）。
    if isinstance(left, EmptyArrayTypeName) and isinstance(right, EmptyArrayTypeName):
        return left
    if isinstance(left, EmptyArrayTypeName):
        return right
    if isinstance(right, EmptyArrayTypeName):
        return left
    if left == right:
        return left
    if isinstance(left, ArrayTypeName) and isinstance(right, ArrayTypeName):
        return ArrayTypeName(
            src_info, merged_array_element_type(left.element_type, right.element_type, src_info))
    if isinstance(left, ClassName) and isinstance(right, ClassName):
        shared: Optional[ClassName] = left.shared_parent(right)
        if shared is not None:
            return shared
    return symbol_module.Object


class ArrayRef(ValueRef):
    """数组字面量表达式。

    表示 [v1, v2, ...] 形式的数组构造，编译为运行时数组对象。
    自动推导元素类型：类类型取公共父类，基本类型取降级类型。
    通过 add_value 逐步填充元素，最后调用 finish 完成构建。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table)
        self._is_finished: bool = False
        self._values: list[Expression] = []
        self._type: Optional[ArrayTypeName] = None
        self._element_type: Optional[TypeName] = None
        self._temp_var: Optional[LocalVariableName] = None

    def add_value(self, value: Expression) -> None:
        """向数组中添加一个元素表达式。

        自动更新元素类型：第一个元素确定初始类型，后续元素通过
        shared_parent（类类型）或 base_type_degrade（基本类型）统一类型。

        Args:
            value: 要添加的元素表达式。

        Raises:
            InternalCompilerException: 数组已完成构建后调用。
        """
        if self._is_finished:
            raise InternalCompilerException("ArrayRef is already finished", self._src_info)
        self._values.append(value)
        if self._element_type is None:
            self._element_type = value.return_type
        elif isinstance(self._element_type, ClassName):
            if not isinstance(value.return_type, ClassName):
                raise CompilerException(
                    f"Array literal elements of types "
                    f"{symbol_module.display_type_name(self._element_type, self._symbol_table)} and "
                    f"{symbol_module.display_type_name(value.return_type, self._symbol_table)} "
                    f"have no common parent class.", self._src_info)
            if self._element_type != value.return_type:
                if isinstance(self._element_type, ArrayTypeName) \
                        and isinstance(value.return_type, ArrayTypeName):
                    # 两个元素都是数组（嵌套数组字面量，如[[Cat(1)], [Dog(2)]]）：
                    # 按元素类型递归统一，统一不出来时退回object——与
                    # "[Cat(1), Dog(2)]"统一为object同一口径。原先只按
                    # shared_parent统一，而数组类型的$parent是None，于是内层元素
                    # 类型不同的嵌套字面量被报"have no common parent class"
                    # （见.ai_changes/0.1/216）
                    self._element_type = merged_array_element_type(
                        self._element_type, value.return_type, self._src_info)
                else:
                    shared: Optional[ClassName] = self._element_type.shared_parent(value.return_type)
                    if shared is None:
                        # None同时是"元素类型未知"的标记（空数组字面量），故不能直接
                        # 赋给_element_type，否则会被当作空数组
                        raise CompilerException(
                            f"Array literal elements of types "
                            f"{symbol_module.display_type_name(self._element_type, self._symbol_table)} and "
                            f"{symbol_module.display_type_name(value.return_type, self._symbol_table)} "
                            f"have no common parent class.", self._src_info)
                    self._element_type = shared
        elif isinstance(self._element_type, BaseTypeName):
            if not isinstance(value.return_type, BaseTypeName):
                # 基本类型与类/字符串/元组等元素的混合字面量（如`int[] a = [1, "x"];`）：
                # 与上面类类型分支同一口径，报用户级错误并给出两个元素类型名。
                # 原先抛InternalCompilerException（"请上报"），用户源码触发的错误
                # 报成内部错误（见.ai_changes/0.1/231五：`["x", 1]`顺序反过来的同一写法
                # 走的是类类型分支、报的就是本消息，两条路径必须一致）
                raise CompilerException(
                    f"Array literal elements of types "
                    f"{symbol_module.display_type_name(self._element_type, self._symbol_table)} and "
                    f"{symbol_module.display_type_name(value.return_type, self._symbol_table)} "
                    f"have no common parent class.", self._src_info)
            # noinspection PyTypeChecker
            self._element_type = base_type_degrade(self._element_type, value.return_type)
        else:
            # 其余复合元素类型（函数值、枚举等；元组/数组是ClassName的子类，
            # 走上面的类类型分支）：原先没有分支，后续元素的类型从不与首元素
            # 比较，签名不符的函数值被静默收下——数组类型按首元素推断，
            # 读出元素后按该签名强转调用，运行期以错误的实参形状崩溃
            # （`(int32,int32) -> (int32)[] fs = [hh, g];`，见.ai_changes/0.1/45
            # 二.9的探索发现m3d；方法取值让这一洞口极易触发，m3b）。
            # 判据与赋值处一致（值→元素类型的可转换性，见_check_assignable_type），
            # 文案取同一句"cannot be assigned to"，位置指向出错的那个元素。
            # 任一侧含泛型参数时跳过（与_check_assignable_type同一理由：模板体
            # 里`T[] a = [x, 1];`的T会按实参变成任意类型，此刻判定会误报；
            # 实例化副本上元素类型已具体化，真错误在那里检查）。
            if value.return_type != self._element_type \
                    and type_is_fully_concrete(value.return_type) \
                    and type_is_fully_concrete(self._element_type) \
                    and not value.return_type.convertible_to(
                        self._element_type, self._symbol_table.symbols):
                raise CompilerException(
                    f"{symbol_module.display_type_name(value.return_type, self._symbol_table)} "
                    f"cannot be assigned to "
                    f"{symbol_module.display_type_name(self._element_type, self._symbol_table)}.",
                    value.src_info)

    def as_async(self) -> "ValueRef":
        return self

    def as_inline(self, inline_mapping: dict[str, str]) -> "Expression":
        # noinspection PyTypeChecker
        new_expr: ArrayRef = super().as_inline(inline_mapping)
        for i, value in enumerate(self._values):
            new_expr._values[i] = value.as_inline(new_expr._inline_mapping)
            new_expr._inline_mapping.update(new_expr._values[i].inline_mapping)
        new_expr._inline_mapping[self._temp_var.name] = self._symbol_table.get_counter()
        new_expr._temp_var.rename(new_expr._inline_mapping[self._temp_var.name])
        return new_expr

    def finish(self) -> None:
        """完成数组构建，确定最终类型并分配临时变量。

        如果未添加任何元素，数组类型为 EmptyArrayTypeName；
        否则根据推断的 element_type 创建对应的 ArrayTypeName。

        Raises:
            InternalCompilerException: 数组已完成构建后重复调用。
        """
        if self._is_finished:
            raise InternalCompilerException("ArrayRef is already finished", self._src_info)
        if self._element_type is None:
            self._type = EmptyArrayTypeName(self._src_info)
        else:
            self._type = ArrayTypeName(self._src_info, self._element_type)
        var_name: str = self._symbol_table.get_counter()
        self._temp_var = LocalVariableName(self._src_info, var_name, self._type)
        self._is_finished = True

    @staticmethod
    def _is_castable_class(t: TypeName) -> bool:
        """判断类型是否为可做C指针转换的普通类类型（不含数组与元组）。"""
        return is_pointer_castable_class(t)

    def is_empty_literal_tree(self) -> bool:
        """判断本数组字面量是否是"空字面量树"（没有任何元素值，见.ai_changes/0.1/264二.3）。

        `[]`、`[[], []]`、`[[[]]]`都是：任何一层都没有非空字面量提供元素类型。
        这样的字面量没有元素需要分配，元素类型完全可以由上下文（声明/赋值/
        实参的目标数组类型）给出；嵌套位置原先停在EmptyArrayTypeName上，外层
        推断出int32[][]后内层仍未知，渲染时报"Element type not specified"。
        """
        for value in self._values:
            inner = _strip_brackets_operand(value)
            if not isinstance(inner, ArrayRef) or not inner.is_empty_literal_tree():
                return False
        return True

    def has_untyped_empty_literal(self) -> bool:
        """判断本数组字面量（含嵌套）里是否还有元素类型未知的空字面量。

        与is_empty_literal_tree不同，本方法对"部分元素为空"的字面量也为真：
        `[[1], []]`的外层元素类型能从`[1]`推成int32[]，但内层`[]`在**没有
        目标类型**时仍停在EmptyArrayTypeName上（有目标时由set_inferred_element_
        type下推，见.ai_changes/0.1/264二.3）。`auto a = [[1], []];`因此没有可用的
        类型，原先渲染阶段才报内部的`Element type not specified`；声明语句据此
        给出"写显式类型"的定向文案（见.ai_changes/0.1/265二.10）。
        """
        if isinstance(self._type, EmptyArrayTypeName):
            return True
        for value in self._values:
            inner = _strip_brackets_operand(value)
            if isinstance(inner, ArrayRef) and inner.has_untyped_empty_literal():
                return True
        return False

    def _can_infer_element_type(self, element_type: TypeName) -> tuple[bool, bool]:
        """判断本数组字面量能否按期望的元素类型改写（只读，不改动任何状态）。

        判据即set_inferred_element_type的判据，供调用方在**改动任何状态之前**判定：
        TupleRef._can_rewrite_member_types据此决定成员是数组字面量的元组能否整体改写
        （见.ai_changes/0.1/210二.3b）。若只在改写时调用set_inferred_element_type并看其
        返回值，判定与改动会混在一起：改写已部分生效又返回False时无法回退。

        :param element_type: 期望的元素类型。
        :return: (能否按期望元素类型改写, 是否须一并改写元素自身的成员类型)。
        """
        if not self._is_finished:
            return False, False
        rewrite_members: bool = False
        if isinstance(self._type, EmptyArrayTypeName):
            # 顶层空字面量：任意元素类型都可（既有口径）
            return True, False
        if self.is_empty_literal_tree():
            # 嵌套的空字面量树（[[], []]等）：它的元素都还是空数组，没有任何值
            # 需要按宽度分配。目标元素类型是数组时可整体改写；不是数组时（如
            # `object[] a = [[]];`）保持原判据，由调用方的类型检查报告
            # （见.ai_changes/0.1/264二.3）。
            return isinstance(element_type, ArrayTypeName), False
        if not isinstance(self._type, EmptyArrayTypeName):
            if self._element_type == element_type:
                return False, False
            # 非空：仅当元素类型为基本数据类型、为普通类类型（对象）、或元素
            # 是元组字面量（期望元素类型也是元组）时才按期望类型改写。数组等
            # 复合类型不能按元素类型改写（元素写入处只做指针转换，改写会使元素
            # 按错误的类型解释，见convert_array_argument）；类类型元素在C层都是
            # 指针，改写后元素的写入补显式C转换（见front_text与.ai_changes/0.1/159）
            source_elem: TypeName = self._element_type
            if isinstance(source_elem, BaseTypeName) and isinstance(element_type, BaseTypeName):
                pass
            elif self._is_castable_class(source_elem) and self._is_castable_class(element_type):
                pass
            elif isinstance(element_type, TupleTypeName) and \
                    all(isinstance(_strip_brackets_operand(value), TupleRef)
                        and _strip_brackets_operand(value).can_be_rewritten_to(element_type)
                        for value in self._values):
                # 元素类型是元组类型：各元素都是元组字面量且能按期望的元组类型
                # 改写时一并改写（元素写入处只是指针赋值，两侧元组类型的成员
                # 不同会静默按错误布局读写，见TupleRef.set_inferred_member_types）
                rewrite_members = True
            else:
                return False, False
            # 每个元素都能转换到期望的元素类型时才改用，否则保持原类型，
            # 由调用方的类型检查给出错误
            if not all(value.return_type.convertible_to(element_type, self._symbol_table.symbols)
                       for value in self._values):
                return False, False
        return True, rewrite_members

    def can_infer_element_type(self, element_type: TypeName) -> bool:
        """（只读）判断本数组字面量能否按期望的元素类型改写（见set_inferred_element_type）。"""
        return self._can_infer_element_type(element_type)[0]

    def _push_current_element_type_into_nested_literals(self) -> None:
        """把**当前**元素类型下推给嵌套的数组字面量（见.ai_changes/0.1/264五·D26）。

        与set_inferred_element_type里的"期望类型下推"不同，这里用于期望类型
        改写不了、外层将要走逐元素转换的情形：字面量自身必须先能渲染，嵌套的
        空字面量按当前（源侧）元素类型定型即可，转换由外层完成。只下推一层对
        数组类型的当前元素；元组等其它复合元素不在此处理。
        """
        current: Optional[TypeName] = self._element_type
        if not isinstance(current, ArrayTypeName) or isinstance(current, EmptyArrayTypeName):
            return
        inner: TypeName = current.raw_element_type
        for value in self._values:
            inner_value = _strip_brackets_operand(value)
            if isinstance(inner_value, ArrayRef):
                inner_value.set_inferred_element_type(inner)

    def set_inferred_element_type(self, element_type: TypeName) -> bool:
        """按调用方给出的期望元素类型推断数组字面量的元素类型。

        调用方（变量声明/赋值、函数调用等）已知目标数组类型时据此推断：
        - 空数组字面量（[]）的元素类型未知，直接改用期望的元素类型；
        - 非空数组字面量的元素类型由各元素表达式降级得到（如[1, 2, 3]为
          int32），与期望的元素类型不同时，若各元素都能转换到期望类型则一并
          改用：元素的写入由C语言按目标类型隐式转换完成（如int32字面量写入
          uint8数组）。原先不改用，赋值给元素类型不同的数组时只是把同一块
          内存按错误的元素宽度重解释（int32[]的数据按int64[]读取会越界读取
          堆内存，见.ai_changes/0.1/155）。
        - 元素类型是元组类型时，各元素若是元组字面量则按其成员类型一并改写
          （如`(int64, int64)[] a = [(1, 2), (3, 4)];`，见.ai_changes/0.1/209）。

        :param element_type: 期望的元素类型。
        :return: 是否改变了元素类型。
        """
        inferable, rewrite_members = self._can_infer_element_type(element_type)
        # 元素类型已与期望相同时_can_infer_element_type返回False（无需改写），
        # 但嵌套的空数组字面量仍可能等待推断（如`int32[][] a = [[1], []];`
        # 的外层元素类型本就是int32[]，见下）。故"同类型"与"不可改写"要分开。
        same_type: bool = not isinstance(self._type, EmptyArrayTypeName) \
            and self._element_type == element_type
        if not inferable and not same_type:
            # 目标元素类型改写不了（如int32[]字面量要当int64[]、uint8[]用）：
            # 外层由调用方按逐元素转换复制（convert_array_argument）。但字面量
            # 自身仍要能渲染——先把**当前**元素类型下推给嵌套的空字面量，
            # 使`int64[][] b = [[1], []];`里的`[]`成为int32[]（源侧可渲染），
            # 再逐元素转换到int64[]（见.ai_changes/0.1/264五·D26）。
            self._push_current_element_type_into_nested_literals()
            return False
        changed: bool = False
        if inferable and not same_type:
            self._element_type = element_type
            self._type = ArrayTypeName(self._src_info, element_type)
            self._temp_var = LocalVariableName(self._src_info, self._temp_var.name, self._type)
            if rewrite_members:
                # 元素是元组字面量：改写的只是元组自身的成员类型（见上；括号透明）
                for value in self._values:
                    inner_value = _strip_brackets_operand(value)
                    if isinstance(inner_value, TupleRef):
                        inner_value.set_inferred_member_types(element_type.types)
            changed = True
        # 把期望的元素类型继续下推给嵌套的数组字面量（见.ai_changes/0.1/264二.3）：
        # `int32[][] a = [[1], []];`的外层按元素类型int32[]确定后，内层`[]`
        # 仍停在EmptyArrayTypeName；`[[], []]`之类整棵空树同理。只下推到字面量
        # 元素——非字面量的数组表达式没有可改写的类型。下推是幂等的，且对
        # 无法改写的内层字面量（元素类型宽度不同等）set_inferred_element_type
        # 自行返回False，由后续类型检查/逐元素转换处理。
        if isinstance(element_type, ArrayTypeName) and not isinstance(element_type, EmptyArrayTypeName):
            inner_type: TypeName = element_type.raw_element_type
            for value in self._values:
                inner_value = _strip_brackets_operand(value)
                if isinstance(inner_value, ArrayRef):
                    inner_value.set_inferred_element_type(inner_type)
        return changed

    @property
    def front_text(self) -> Optional[str]:
        if not self._is_finished:
            raise CompilerException("ArrayRef is not finished", self._src_info)
        lines: list[str] = list(filter(lambda x: x is not None, map(lambda x: x.front_text, self._values)))
        lines.append(f"{self._temp_var.name} = ({self._type.c_calling_name})viola$malloc(sizeof({self._type.c_alloc_name}));")
        lines.append(f"{self._temp_var.name}->$parent = NULL;")
        lines.append(f"{self._temp_var.name}->$refCount = 1;")
        # 运行期类型信息（偏移16，见.ai_changes/0.1/216）：数组类型的ArrayTypeInfo
        # 常量（元素类型也由其给出），供(as X)、数组协变检查与运行期判别
        lines.append(f"{self._temp_var.name}->$$vtable = "
                     f"(viola$lang$ptr){runtime_type_tag_expression(self._type, self._symbol_table)};")
        if len(self._values) == 0:
            lines.append(f"{self._temp_var.name}->data = NULL;")
            lines.append(f"{self._temp_var.name}->size = 0;")
            return "\n".join(lines)
        # 元素数据区按"元素个数 × 元素大小"分配：走viola$mallocArray，由它判乘积
        # 溢出并在分配失败时报错后崩溃（见.ai_changes/0.1/206）
        lines.append(
            f"{self._temp_var.name}->data = ({self._type.element_type.c_assigning_name})viola$mallocArray({len(self._values)}, sizeof({self._type.element_type.c_calling_name}));"
        )
        lines.append(f"{self._temp_var.name}->size = {len(self._values)};")
        for i, value in enumerate(self._values):
            # 元素写入按元素类型转换：类类型元素为子类时补显式C转换
            # （见.ai_changes/0.1/159）
            element: str = f"{self._temp_var.name}->data[{i}]"
            lines.append(f"{element} = {implicit_cast_text(value, self._type.element_type)};")
            # 数组持有其元素：元素表达式自身的临时变量随后会被释放，故此处计一次数
            # （见.ai_changes/0.1/190）。借用类型的元素不持有（判据见type_holds_object
            # 与.ai_changes/0.1/209一.2f）
            if type_holds_object(self._type.element_type):
                lines.append(retain_text(element))
                # 元素表达式自身是构造者（元组/数组字面量）时，它移交所有权
                # （transfers_ownership，其临时变量不被语句块释放）：上面retain的是
                # 数组持有的那一份，构造者持有的那一份须在此归还，否则每构造一次泄漏
                # 一个元素对象——元素是元组字面量（`(P,)[] a = [(p,), (p,)];`，一元组
                # 是本轮新增写法）或嵌套数组字面量（`int32[][] a = [[1, 2], [3]];`）
                # 时实测元素计数为2、元素对象从不回收（见_constructed_member_release_text
                # 与.ai_changes/0.1/219）
                member_release: Optional[str] = _constructed_member_release_text(value)
                if member_release is not None:
                    lines.append(member_release)
        return "\n".join(lines)

    @property
    def global_init_text(self) -> Optional[str]:
        result = "\n".join(filter(lambda x: x is not None, map(lambda x: x.global_init_text, self._values)))
        return result if result != "" else None

    @property
    def head_text(self) -> Optional[str]:
        if not self._is_finished:
            raise CompilerException("ArrayRef is not finished", self._src_info)
        values_heads: str = chr(10).join(filter(lambda x: x is not None, map(lambda x: x.head_text, self._values)))
        result: str = self._temp_var.declaration_text
        return values_heads + chr(10) + result if values_heads != "" else result

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Expression":
        new_expr: ArrayRef = copy(self)
        new_expr._type = self._type.instantiation(type_args)
        new_expr._values = list(map(lambda x: x.instantiation(type_args), self._values))
        if new_expr._temp_var is not None:
            new_expr._temp_var = new_expr._temp_var.instantiation(new_expr._temp_var.name, type_args)
        return new_expr

    def optimize(self) -> "Expression":
        for i, v in enumerate(self._values):
            self._values[i] = v.optimize()
        return self

    @property
    def outer_text(self) -> Optional[str]:
        result = "\n\n".join(filter(lambda x: x is not None, map(lambda x: x.outer_text, self._values)))
        return result if result != "" else None

    @property
    def release_text(self) -> Optional[str]:
        return refcount_release_text(
            self._temp_var.name, f"free({self._temp_var.name});")

    @property
    def return_type(self) -> TypeName:
        if not self._is_finished:
            raise CompilerException("ArrayRef is not finished", self._src_info)
        return self._type

    def substitute(self, expr: dict[VariableName, "Expression"],
                   memo: Optional[dict[int, "Expression"]] = None) -> "Expression":
        memo, cached = _substitute_enter(memo, self)
        if cached is not None:
            return cached
        result: ArrayRef = copy(self)
        memo[id(self)] = result
        result._values = list(map(lambda x: x.substitute(expr, memo), self._values))
        return result

    @property
    def text(self) -> str:
        return self._temp_var.name

    @property
    def transfers_ownership(self) -> bool:
        """数组字面量的临时变量不被语句块释放：所有权归接收它的槽位。"""
        return True

    @property
    def transferred_temp(self) -> Optional[VariableName]:
        """数组字面量经head_text声明的临时变量（见transfers_ownership）。

        原生被调方（如数组方法concat/append、__setitem__）只借用实参，不接管
        所有权，故实参位置须由语句的临时变量释放回收它（见CallOp.declared_temporaries）。
        """
        return self._temp_var

    @property
    def used_variables(self) -> set[VariableName]:
        if not self._is_finished:
            raise CompilerException("ArrayRef is not finished", self._src_info)
        if len(self._values) == 0:
            return set()
        return set().union(*map(lambda x: x.used_variables, self._values))

    def validate(self) -> None:
        if not self._is_finished:
            raise InternalCompilerException("ArrayRef is not finished", self._src_info)
        exceptions_text: list[str] = []
        for value in self._values:
            try:
                value.validate()
            except CompilerException as e:
                exceptions_text.append(str(e))
        if len(exceptions_text) > 0:
            raise CompilerException("\n\n".join(exceptions_text), self._src_info)


class _RawValueRef(ValueRef):
    """把一段既有C文本按给定类型当作值使用的编译器内部表达式节点。

    只用于**容器元素/成员的递归转换**（见ArrayConvertExpr._ensure_element_converter
    与233轮缺陷修复）：把元素读取文本（如`src->data[i]`）交给与普通值同一套转换
    包装（convert_array_argument），使嵌套数组/元组的元素逐层递归转换，而不是按
    目标元素宽度重解释同一块内存。本节点不声明任何变量（head_text/front_text为空）、
    不参与内联重命名与实例化重命名（文本逐字保留）、不持有任何变量。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, text: str,
                 value_type: TypeName) -> None:
        super().__init__(src_info, symbol_table)
        self._text: str = text
        self._type: TypeName = value_type

    def as_async(self) -> "Expression":
        return self

    def as_inline(self, inline_mapping: dict[str, str]) -> "Expression":
        # 文本是既有C代码的片段（元素读取），内联/实例化都逐字保留：改名会让
        # 生成代码引用不存在的变量
        return self

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Expression":
        new_expr: _RawValueRef = copy(self)
        new_expr._type = self._type.instantiation(type_args)
        return new_expr

    def optimize(self) -> "Expression":
        return self

    def substitute(self, expr: dict[VariableName, "Expression"],
                   memo: Optional[dict[int, "Expression"]] = None) -> "Expression":
        return self

    @property
    def return_type(self) -> TypeName:
        return self._type

    @property
    def text(self) -> str:
        return self._text

    @property
    def used_variables(self) -> set[VariableName]:
        return set()

    @property
    def global_init_text(self) -> Optional[str]:
        return None

    @property
    def release_text(self) -> Optional[str]:
        return None

    def validate(self) -> None:
        pass


class ArrayConvertExpr(ValueRef):
    """数组元素类型转换表达式：把源数组按元素逐个转换为目标元素类型的新数组。

    用于元素类型不同的数组赋值/实参传递（见.ai_changes/0.1/158）。数组在C层是
    带元素类型的结构体指针（如int32$$array与int64$$array），直接赋值只是把同一
    块内存按目标元素类型重解释：更宽的元素类型会读到缓冲之外，更窄的会读到相邻
    元素拼成的值。数据不可变，故此处按目标元素类型分配新缓冲并逐元素写入，
    数值转换与类类型的向上转型分别由C的隐式转换与显式转换完成。

    源表达式的值不落在临时变量中时（如函数调用）先物化到源临时变量（与更新
    表达式对源的物化同理，见.ai_changes/0.1/137）；物化产生的源临时变量在转换后
    释放。目标数组与源数组各自持有复制过来的对象元素，故复制时逐个计数
    （见front_text）。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, value: Expression,
                 target_type: ArrayTypeName) -> None:
        """
        创建数组元素类型转换表达式。
        :param value: 源数组表达式。
        :param target_type: 目标数组类型（元素类型与源不同）。
        """
        super().__init__(src_info, symbol_table)
        self._value: Expression = value
        self._target_type: ArrayTypeName = target_type
        self._temp_name: str = symbol_table.get_counter()
        # 源临时变量的名称：源表达式的值需要物化时才建立（见_materialize_src）
        self._src_temp_name: Optional[str] = None
        self._src_returns: Optional[list[VariableName]] = None
        # 元素是复合类型（数组/元组）且与源元素类型不同时，建立递归的逐元素转换器
        # （见_ensure_element_converter与233轮缺陷修复）；按需建立，故初值为None
        self._element_converter: Optional[Expression] = None
        self._element_converter_built: bool = False

    @property
    def source(self) -> Expression:
        """
        获取源数组表达式（供调用方判断是否需要转换）。
        """
        return self._value

    def _ensure_element_converter(self) -> Optional[Expression]:
        """元素是复合类型（数组/元组）且类型不同时，建立递归的逐元素转换器。

        见233轮缺陷修复（.ai_changes/0.1/233）：元素写入原先只做"基本类型隐式转换/
        浮点→整型助手/类类型指针转换"，复合元素（嵌套数组、元组）两边类型不同时
        落到裸的指针赋值——目标元素槽按目标元素宽度解释源元素内存（`int32[][]`
        按`int64[][]`读会读到缓冲之外），本应逐元素转换。此处把元素读取文本
        （`src->data[i]`）按源元素类型包装成值，交给与普通值同一套转换
        （convert_array_argument）：嵌套数组得到递归的ArrayConvertExpr、元组得到
        TupleConvertExpr，逐层转换后写入。

        元素类型不可转换（`convertible_to`为假）时返回None，由调用方的类型检查报出；
        类型可转换但需要转换而递归也表达不了时按内部错误报出（静默按错误类型读写
        比报错更糟，与TupleConvertExpr对成员的既有口径一致）。

        :return: 子转换器（元素无需转换时为None）。
        """
        if self._element_converter_built:
            return self._element_converter
        self._element_converter_built = True
        source_elem: TypeName = self._value.return_type.element_type
        target_elem: TypeName = self._target_type.element_type
        composite: tuple[type, ...] = (ArrayTypeName, TupleTypeName)
        if not isinstance(source_elem, composite) or not isinstance(target_elem, composite):
            return None
        if not (needs_array_conversion(source_elem, target_elem)
                or needs_tuple_conversion(source_elem, target_elem)):
            return None
        if not source_elem.convertible_to(target_elem, self._symbol_table.symbols):
            # 元素类型不可转换：保持原样，由外层的赋值/实参类型检查给出错误
            return None
        src_text: str = self._src_value_text()
        loop_var: str = f"$$_i${self._temp_name}"
        raw: _RawValueRef = _RawValueRef(
            self._src_info, self._symbol_table, f"{src_text}->data[{loop_var}]", source_elem)
        converter: Expression = convert_array_argument(raw, target_elem, self._symbol_table)
        if converter is raw:
            raise CompilerException(
                f"Array element type conversion is not supported for array/tuple elements: "
                f"{symbol_module.display_type_name(source_elem, self._symbol_table)} (element) to "
                f"{symbol_module.display_type_name(target_elem, self._symbol_table)}.",
                self._src_info)
        self._element_converter = converter
        return converter

    def _materialize_src(self) -> Optional[list[VariableName]]:
        """把源表达式的值物化到源临时变量（与更新表达式同理）。

        直接值表达式（变量引用、字面量等ValueRef）的text本身即有效的值表达式，
        无需物化；函数调用等表达式的值经返回值目标写入。

        :return: 源临时变量的返回值列表；源表达式的值不经过源临时变量时为None。
        """
        if _is_direct_value_expression(self._value):
            return None
        if self._src_returns is None:
            self._src_temp_name = self._symbol_table.get_counter()
            # 以全局变量名引用：内联复制时不重命名，与head_text中的声明一致
            # （与更新表达式的源临时变量同理）
            self._src_returns = [GlobalVariableName(
                self._src_info, [], self._src_temp_name, self._value.return_type)]
        return self._src_returns if self._value.set_returns(self._src_returns) else None

    @property
    def listener_name(self) -> Optional[str]:
        """源表达式为异步调用时的监听器名（见CallOp.listener_name）。"""
        return self._value.listener_name

    @property
    def has_async_wait(self) -> bool:
        return self._value.has_async_wait

    def _src_value_text(self) -> str:
        """获取源数组的值文本（物化后的临时变量名，或源表达式自身的值文本）。"""
        returns: Optional[list[VariableName]] = self._materialize_src()
        return returns[0].name if returns is not None else self._value.text

    def as_async(self) -> "Expression":
        # 异步转换须传给源表达式：值为异步调用的源须在转换前等待
        # （见.ai_changes/0.1/142、158）
        new_expr: ArrayConvertExpr = copy(self)
        new_expr._value = self._value.as_async()
        return new_expr

    def as_inline(self, inline_mapping: dict[str, str]) -> "Expression":
        new_expr: ArrayConvertExpr = copy(self)
        new_expr._value = self._value.as_inline(inline_mapping)
        new_expr._inline_mapping.update(new_expr._value.inline_mapping)
        return new_expr

    @property
    def front_text(self) -> Optional[str]:
        source_type: TypeName = self._value.return_type
        src_text: str = self._src_value_text()
        elem: TypeName = self._target_type.element_type
        loop_var: str = f"$$_i${self._temp_name}"
        # 元素写入的转换：类类型元素由子类转为父类时补显式C转换；浮点元素写进
        # 整型槽位时走运行期检查助手（NaN/无穷/越界抛出，见float_int_convert_raw_text
        # 与.ai_changes/0.1/232三）；其余基本类型元素由C的隐式转换完成（见.ai_changes/0.1/159）
        converted: Optional[str] = float_int_convert_raw_text(
            source_type.element_type, elem, f"{src_text}->data[{loop_var}]",
            self._src_info, self._symbol_table)
        # 已含取值文本（转换助手把值作为实参）；未转换时按原写法补类类型的C转换
        elem_write_text: str = converted if converted is not None else \
            f"{implicit_cast_prefix(source_type.element_type, elem)}{src_text}->data[{loop_var}]"
        lines: list[str] = list(filter(lambda x: x is not None, [self._value.front_text]))
        # 源表达式为异步调用时，其值在此立即使用，故在转换之前等待并取回
        # （等待不能推迟到所在块的末尾，见.ai_changes/0.1/142）
        lines += self._value.async_wait_lines(self._src_returns)
        conversion_start: int = len(lines)
        lines.append(
            f"{self._temp_name} = ({self._target_type.c_calling_name})"
            f"viola$malloc(sizeof({self._target_type.c_alloc_name}));")
        lines.append(f"{self._temp_name}->$parent = NULL;")
        lines.append(f"{self._temp_name}->$refCount = 1;")
        # 运行期类型信息（偏移16，见.ai_changes/0.1/216）：目标数组类型的
        # ArrayTypeInfo常量（元素类型是转换后的目标元素类型）
        lines.append(f"{self._temp_name}->$$vtable = "
                     f"(viola$lang$ptr){runtime_type_tag_expression(self._target_type, self._symbol_table)};")
        lines.append(f"{self._temp_name}->size = {src_text}->size;")
        # 数据区的元素个数取自源数组的size（运行期值）：保持"0个元素不分配"的
        # 既有写法（data为NULL），非0时走viola$mallocArray判乘积溢出并在分配失败时
        # 报错后崩溃（见.ai_changes/0.1/206）
        lines.append(
            f"{self._temp_name}->data = {self._temp_name}->size == 0 ? NULL : "
            f"({elem.c_assigning_name})viola$mallocArray({self._temp_name}->size, sizeof({elem.c_calling_name}));")
        converter: Optional[Expression] = self._ensure_element_converter()
        # 元素转换失败即停止（见.ai_changes/0.1/234.txt与234轮的缺陷修复）：本循环的
        # 唯一上报点是浮点->整型助手（直接转换，或藏在复合元素的递归转换器里）。
        # 第一次失败之后不再转换剩余元素——否则n个元素全部失败时逐元素上报、
        # 逐条挂到同一条被抑制链上（报文约154字节/元素，且挂链要遍历已有的链，
        # 总代价超线性：实测3个元素2条suppressed、1000元素约15万字节、
        # 2万元素把程序拖到超时）。与成员转换短路同一口径：第一条失败之后不再
        # 尝试后续转换与写回。
        # 判据取"循环开始时listener上的异常值未变"（而不是"listener为空"）：
        # 进入循环时已有在途异常（析构体/展开路径上执行的语句）不影响本次转换
        # 照常执行，与成员转换的快照守卫同一口径。
        guard_name: Optional[str] = None
        if converted is not None or converter is not None:
            guard_name = "$$elemConv$" + str(self._symbol_table.get_counter())
            lines.append(f"{EXCEPTION_T} *{guard_name} = listener->exception;")
        if converter is None:
            loop_body: str = f"{self._temp_name}->data[{loop_var}] = {elem_write_text};"
            if guard_name is not None:
                loop_body += f" if (listener->exception != {guard_name}) {{ break; }}"
            lines.append(
                f"for (viola$lang$uint64 {loop_var} = 0; {loop_var} < {src_text}->size; {loop_var}++) "
                f"{{ {loop_body} }}")
        else:
            # 复合元素（嵌套数组/元组）：逐元素递归转换（见_ensure_element_converter
            # 与.ai_changes/0.1/233）。子转换器在循环体内为每个元素分配一个新对象
            # （引用计数1、所有权随写入交给元素槽位），故此处不再逐个retain——
            # 与下面"复制既有对象的指针"不同，元素是**新建**的，本处即其第一持有者。
            converter_front: Optional[str] = converter.front_text
            lines.append(
                f"for (viola$lang$uint64 {loop_var} = 0; {loop_var} < {src_text}->size; {loop_var}++) {{")
            if converter_front is not None and converter_front.strip() != "":
                lines.extend("\t" + line if line != "" else line
                             for line in converter_front.split("\n"))
            lines.append(f"\t{self._temp_name}->data[{loop_var}] = {converter.text};")
            if guard_name is not None:
                # 子转换器自己也有一次短路，但它随循环每轮重新取快照：本轮失败后
                # 外层若不跳出，下一轮会再转换一个元素、再上报一条。
                # 跳出前把未写入的元素槽位清零：元素是数组/元组（持有对象），
                # 目标数组的析构按元素逐个释放且有NULL守卫（见_array_elem_release_
                # loop_text），不清零则把未初始化的槽位当有效对象递减、调用析构
                # （实测p_arr_conv2：释放垃圾指针、0xC0000005）
                lines.append(f"\tif (listener->exception != {guard_name}) {{")
                lines.append(f"\t\tfor (viola$lang$uint64 $$_j${self._temp_name} = {loop_var} + 1; "
                             f"$$_j${self._temp_name} < {self._temp_name}->size; "
                             f"$$_j${self._temp_name}++) {{ "
                             f"{self._temp_name}->data[$$_j${self._temp_name}] = 0; }}")
                lines.append("\t\tbreak;")
                lines.append("\t}")
            lines.append("}")
        if converter is None and type_holds_object(elem):
            # 目标数组同样持有其对象元素：逐个计一次数。原先只复制指针而不计数，
            # 源数组（或物化出的源临时变量）释放时会把这些元素一并释放，目标数组
            # 留下悬空指针，随后被重复释放（实测堆损坏，见.ai_changes/0.1/197二.4(a)）。
            # 用VIOLA_ELEM_RETAIN（而非->$refCount）：元素类型在本编译单元可能只有
            # 前置声明，按成员名访问会报incomplete type（见.ai_changes/0.1/190）
            lines.append(
                f"for (viola$lang$uint64 {loop_var} = 0; {loop_var} < {self._temp_name}->size; "
                f"{loop_var}++) {{ VIOLA_ELEM_RETAIN({self._temp_name}->data[{loop_var}]); }}")
        if self._src_temp_name is not None:
            # 物化出的源临时变量：其对象已不再被引用，按编译器临时对象的既有方式
            # 释放（受引用计数保护，与其余临时对象一致）
            src_temp = LocalVariableName(self._src_info, self._src_temp_name, source_type)
            lines.append(f"if ({src_temp.name}) {{ {src_temp.free_text} }}")
        elif self._value.transfers_ownership:
            # 源是**转交所有权**的值（数组/元组字面量、嵌套转换器的结果）：它把新对象
            # 的那一份计数交给接收槽位，而本转换是**复制**（不接管），故字面量的临时
            # 数组仍由本处持有，须在此归还，否则每转换一个字面量泄漏一个容器
            # （见233轮缺陷修复；字面量的临时变量不经declared_temporaries登记、
            # 不进入语句的临时变量释放，只有实参位置由CallOp.transferred_temp登记）
            src_temp = LocalVariableName(self._src_info, self._value.text, source_type)
            lines.append(f"if ({src_temp.name}) {{ {src_temp.free_text} }}")
        if len(lines) > conversion_start:
            # 源为NULL时跳过转换、结果保持NULL（空数组的合法表示）：同步调用
            # 抛出且一个返回值都没写时，源槽位是NULL，原先直接解引用
            # `src->size` 崩溃（探针agExpl251A/p32）。异步任务失败时源临时量
            # 同样可能保持NULL（任务一个返回值都没写），这一守卫覆盖两种情形。
            body: list[str] = lines[conversion_start:]
            guarded: list[str] = [f"if ({src_text} != NULL) {{"] + \
                ["\t" + line.replace("\n", "\n\t") for line in body] + ["}"]
            if self._value.listener_name is not None:
                # 调用没执行（实参失败、未入队）时整个分配与逐元素转换跳过；
                # 执行了则照常转换（任务失败也转换部分返回值，见开发疑问
                # 记录253二.2）
                executed_name: str = f"{self._value.listener_name}$$_executed"
                guarded = [f"if ({executed_name}) {{"] + \
                    ["\t" + line.replace("\n", "\n\t") for line in guarded] + ["}"]
            lines = lines[:conversion_start] + guarded
        return "\n".join(lines)

    @property
    def global_init_text(self) -> Optional[str]:
        return self._value.global_init_text

    @property
    def head_text(self) -> Optional[str]:
        results: list[str] = []
        self._materialize_src()
        if self._value.head_text is not None:
            results.append(self._value.head_text)
        if self._src_temp_name is not None:
            results.append(LocalVariableName(
                self._src_info, self._src_temp_name, self._value.return_type).declaration_text)
        results.append(LocalVariableName(
            self._src_info, self._temp_name, self._target_type).declaration_text)
        # 复合元素的递归转换器：其临时变量的声明必须一并输出（在循环里被逐次赋值）
        converter: Optional[Expression] = self._ensure_element_converter()
        if converter is not None and converter.head_text is not None:
            results.append(converter.head_text)
        return "\n".join(results)

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Expression":
        new_expr: ArrayConvertExpr = copy(self)
        new_expr._value = self._value.instantiation(type_args)
        new_expr._target_type = self._target_type.instantiation(type_args)
        return new_expr

    def optimize(self) -> "Expression":
        self._value = self._value.optimize()
        return self

    @property
    def outer_text(self) -> Optional[str]:
        return self._value.outer_text

    @property
    def release_text(self) -> Optional[str]:
        # 转换结果的所有权随赋值交给目标变量，故此处不释放（与数组字面量一致）
        return None

    @property
    def return_type(self) -> TypeName:
        return self._target_type

    def substitute(self, expr: dict[VariableName, "Expression"],
                   memo: Optional[dict[int, "Expression"]] = None) -> "Expression":
        memo, cached = _substitute_enter(memo, self)
        if cached is not None:
            return cached
        result: ArrayConvertExpr = copy(self)
        memo[id(self)] = result
        result._value = self._value.substitute(expr, memo)
        return result

    @property
    def tail_recursive_mark(self) -> Optional[str]:
        return None

    @property
    def text(self) -> str:
        return self._temp_name

    @property
    def transfers_ownership(self) -> bool:
        """转换后的数组由接收它的槽位持有（release_text为None，见其定义）。"""
        return True

    @property
    def transferred_temp(self) -> Optional[VariableName]:
        """承载转换结果的临时变量（见transfers_ownership与CallOp._own_arg_temporaries）。

        转换结果的所有权随赋值交给接收槽位；但**实参位置**上被调方只借用形参
        （形参不转移所有权，函数级统一释放不覆盖形参，见CallOp._own_arg_temporaries
        的说明），故实参那一份计数须由所属语句的临时变量释放归还。原先没有本
        属性：元素类型不同的数组实参**每调用一次泄漏一个数组**——LSan实测
        `takeWide(narrow)`（int32[]实参、int64[]形参）退出码99、`takeNested([[1,2]])`
        同样（见.ai_changes/0.1/233）。
        """
        return LocalVariableName(self._src_info, self._temp_name, self._target_type)

    @property
    def used_variables(self) -> set[VariableName]:
        return self._value.used_variables

    def validate(self) -> None:
        self._value.validate()


class TupleConvertExpr(ValueRef):
    """元组成员类型转换表达式：把源元组按成员逐个转换为目标成员类型的新元组。

    用于成员类型不同的**非字面量**元组值的赋值/实参传递（见.ai_changes/0.1/210二.3a）。
    元组在C层是带成员类型的结构体指针（如...$int32$int32与...$int64$int64），成员
    类型不同的元组直接赋值/传参只是把同一块内存按目标成员类型重解释：更宽的成员
    类型会读到相邻成员拼成的值（如int64成员按int32成员所在的4字节位置起读8字节），
    更窄的会读到成员的高位。值与数组同样不可变，故此处按目标成员类型分配新元组并
    逐成员写入，语义上等同于把每个成员单独赋给目标元组对应成员的类型：数值的转换
    与类类型的向上转型分别由C的隐式转换与显式转换完成（与元组字面量的成员写入
    一致，见.ai_changes/0.1/159）。

    成员类型一致（含int/int32这类同一类型的不同名字）时不构造本表达式，生成代码与
    原先逐字节相同（见convert_array_argument与needs_tuple_conversion）。

    源表达式的值不落在临时变量中时（如函数调用）先物化到源临时变量（与更新表达式、
    ArrayConvertExpr同理，见.ai_changes/0.1/137）；物化产生的源临时变量在转换后释放。
    目标元组与源元组各自持有复制过来的对象成员，故成员写入后逐个计数（与元组字面量
    的成员写入同理，见.ai_changes/0.1/190、192）。

    成员自身是元组且成员类型不同时递归转换（子元组先分配并逐成员写入，再写入外层
    成员并按外层类型计数、释放子元组临时变量）。成员的重解释不能用上述两种转换
    完成时（如成员的数组元素类型不同——按目标元素宽度读写需要逐元素复制，见
    convert_array_argument的说明）显式报出：这类写法在没有逐成员转换位置的情况下
    静默按错误类型读写，比报错更糟（见.ai_changes/0.1/210二.3a的第四处同类缺陷）。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, value: Expression,
                 target_type: TupleTypeName) -> None:
        """
        创建元组成员类型转换表达式。
        :param value: 源元组表达式。
        :param target_type: 目标元组类型（成员类型与源不同）。
        """
        super().__init__(src_info, symbol_table)
        self._value: Expression = value
        self._target_type: TupleTypeName = target_type
        self._temp_name: str = symbol_table.get_counter()
        # 源临时变量的名称：源表达式的值需要物化时才建立（见_materialize_src）
        self._src_temp_name: Optional[str] = None
        self._src_returns: Optional[list[VariableName]] = None
        # 逐成员的转换计划：**按需生成**（见_ensure_plan）。泛型函数/类模板体里
        # 成员类型可能还是占位符（T），此时无法判定能否转换（`T`与目标成员
        # 类型不同时原先在构造期就报错——同步与异步形状都因此被拒，见开发
        # 疑问记录256五·AG256-D2）；计划推迟到实例化副本按具体类型重建
        # （见instantiation）。具体类型的表达式在首次取文本时生成，不支持
        # 的成员类型仍在此时报出。
        self._plan: Optional[list[tuple]] = None
        self._plan_built: bool = False
        # 计划里是否有成员走浮点->整型检查助手（会向listener上报）：有则成员转换
        # 之间短路、且目标元组（含子元组）按零初始化分配，见_emit_plan与_emit_alloc
        self._reports_conversion: bool = False
        self._ensure_plan()

    def _ensure_plan(self) -> None:
        """按当前（可能尚未实例化的）成员类型生成转换计划（见__init__）。

        类型里还有泛型占位符时**不生成、也不报错**：计划推迟到实例化副本
        （TupleConvertExpr.instantiation按具体类型重建）。模板渲染时若仍无计划，
        head_text/front_text只输出源表达式的部分（模板C不输出，见.ai_changes/0.1/
        256五·AG256-D2）。
        """
        if self._plan_built:
            return
        source_type: TypeName = self._value.return_type
        if not type_is_fully_concrete(source_type) or not type_is_fully_concrete(self._target_type):
            return
        self._plan = _build_tuple_convert_plan(
            self, self._temp_name, (), source_type, self._target_type)
        self._reports_conversion = _tuple_plan_reports_conversion(self._plan)
        self._plan_built = True

    @property
    def source(self) -> Expression:
        """获取源元组表达式（供调用方判断是否需要转换）。"""
        return self._value

    def _materialize_src(self) -> Optional[list[VariableName]]:
        """把源表达式的值物化到源临时变量（与更新表达式同理）。

        直接值表达式（变量引用、字面量等ValueRef）的text本身即有效的值表达式，
        无需物化；函数调用等表达式的值经返回值目标写入。

        :return: 源临时变量的返回值列表；源表达式的值不经过源临时变量时为None。
        """
        if isinstance(self._value, ValueRef):
            return None
        if is_multi_return_call(self._value):
            # 同步多返回值调用：本次调用的值是由N个返回槽位构造的元组
            # （见CallOp._ensure_tuple_value），调用约定要求N个返回指针。
            # 不能像单返回值调用那样把"一个源元组类型的临时变量"当作它的
            # 返回槽位——被调方会按第一个返回指针写入并越过其余返回值，
            # 生成的C只有4个实参（探针agExpl250B/p36e）。此处不做物化，
            # _src_value_text直接取调用自身的值文本（返回元组临时变量，
            # 由_ensure_lazy_ret在head_text中建立，所有权归调用方语句）。
            return None
        if self._src_returns is None:
            self._src_temp_name = self._symbol_table.get_counter()
            # 以全局变量名引用：内联复制时不重命名，与head_text中的声明一致
            # （与更新表达式的源临时变量同理）
            self._src_returns = [GlobalVariableName(
                self._src_info, [], self._src_temp_name, self._value.return_type)]
        return self._src_returns if self._value.set_returns(self._src_returns) else None

    @property
    def listener_name(self) -> Optional[str]:
        """源表达式为异步调用时的监听器名（见CallOp.listener_name）。"""
        return self._value.listener_name

    @property
    def has_async_wait(self) -> bool:
        return self._value.has_async_wait

    def _src_value_text(self) -> str:
        """获取源元组的值文本（物化后的临时变量名，或源表达式自身的值文本）。"""
        returns: Optional[list[VariableName]] = self._materialize_src()
        return returns[0].name if returns is not None else self._value.text

    def _nested_temps(self) -> list[tuple[str, TupleTypeName]]:
        """按计划顺序获取子元组的临时变量及其类型（供head_text声明）。"""
        results: list[tuple[str, TupleTypeName]] = []
        self._ensure_plan()
        if self._plan is None:
            return results

        def collect(plan: list[tuple]) -> None:
            for op in plan:
                if op[0] == "nested":
                    results.append((op[6], op[5]))
                    collect(op[7])

        collect(self._plan)
        return results

    def _emit_alloc(self, lines: list[str], name: str, type_name: TupleTypeName) -> None:
        """输出分配一个元组结构体并写引用计数、成员个数、析构函数的代码行。

        计划里有浮点->整型转换（self._reports_conversion）时用零初始化分配
        （viola$calloc）：成员转换在第一次失败之后短路（见_emit_plan），未写入的
        成员槽位保持0——目标元组的析构按成员类型逐个释放，未初始化的槽位会被
        当作有效对象递减并调用析构（与数组元素同一问题，见ArrayConvertExpr的
        元素短路）。无转换时保持viola$malloc（生成的C与原先逐字节相同）。
        """
        self._ensure_plan()
        alloc: str = f"viola$calloc(1, sizeof({type_name.c_alloc_name}))" \
            if self._reports_conversion else f"viola$malloc(sizeof({type_name.c_alloc_name}))"
        lines.append(f"{name} = ({type_name.c_calling_name}){alloc};")
        lines.append(f"{name}->$refCount = 1;")
        lines.append(f"{name}->$parent = NULL;")
        # 运行期类型信息（偏移16，见.ai_changes/0.1/216）：本元组类型的
        # TupleTypeInfo常量（含成员类型表），供(as X)与运行期判别
        lines.append(f"{name}->$$vtable = (viola$lang$ptr)"
                     f"{runtime_type_tag_expression(type_name, self._symbol_table)};")
        lines.append(f"{name}->size = {len(type_name.types)};")
        # 析构函数按成员类型单态化，由分配处写入$del（见.ai_changes/0.1/192）
        lines.append(tuple_del_assign_text(name, type_name))

    @staticmethod
    def _source_member_text(src_text: str, source_path: tuple[int, ...], index: int) -> str:
        """获取源元组中某成员的读取文本。

        :param src_text: 源元组的值文本（源表达式自身的值文本或物化出的源临时变量）。
        :param source_path: 从源值文本到成员所在元组的成员下标路径（顶层为()）。
        :param index: 成员在所在元组中的下标。
        :return: 成员的读取文本，如`src->$0->$1`。
        """
        base: str = src_text + "".join(f"->${i}" for i in source_path)
        return f"{base}->${index}"

    def _emit_plan(self, plan: list[tuple], src_text: str, lines: list[str],
                   guard: list[Optional[str]]) -> None:
        """按转换计划输出成员写入（子元组先分配、再写其成员、最后写入外层成员）。

        成员转换之间短路（与调用点、同步/异步解包的既有口径同一判据，见233.txt
        二.1与.ai_changes/0.1/234）：计划里第一个带浮点->整型转换的成员取listener
        异常快照，第二个及以后的转换以"快照未变"为守卫——第一条失败之后不再尝试
        后续转换（改前逐成员上报、第二条按"后抛优先"抢成主异常，主消息不是第一条）。
        判据取listener上的值而不是`$$exc`：本段文本里的唯一上报点是转换助手，
        它直接写listener。守卫是整条计划共用的（含子元组），由调用方传入一个
        单元素holder，快照按需建立。

        :param plan: 转换计划（见_build_tuple_convert_plan）。
        :param src_text: 源元组的值文本（顶层成员的读取起点；子计划同样从它读取，
            成员下标路径由计划项给出）。
        :param lines: 输出行。
        :param guard: 快照变量名的共享holder（`[None]`，首个转换成员处建立）。
        """
        for op in plan:
            if op[0] == "member":
                _, target_text, source_path, index, source_type, target_type = op
                source_text: str = self._source_member_text(src_text, source_path, index)
                # 浮点成员写进整型槽位时走运行期检查助手（NaN/无穷/越界抛出，
                # 见float_int_convert_raw_text与.ai_changes/0.1/232三）
                converted: Optional[str] = float_int_convert_raw_text(
                    source_type, target_type, source_text, self._src_info, self._symbol_table)
                if converted is None:
                    # 未转换时按原写法补类类型的C转换
                    lines.append(f"{target_text} = "
                                 f"{implicit_cast_prefix(source_type, target_type)}{source_text};")
                    if type_holds_object(target_type):
                        # 目标元组持有其对象成员：与元组字面量的成员写入同样计一次数
                        lines.append(retain_text(target_text))
                    continue
                if guard[0] is None:
                    guard[0] = "$$convExc$" + str(self._symbol_table.get_counter())
                    lines.append(f"{EXCEPTION_T} *{guard[0]} = listener->exception;")
                    lines.append(f"{target_text} = {converted};")
                    if type_holds_object(target_type):
                        lines.append(retain_text(target_text))
                else:
                    lines.append(f"if (listener->exception == {guard[0]}) {{")
                    lines.append(f"\t{target_text} = {converted};")
                    if type_holds_object(target_type):
                        lines.append("\t" + retain_text(target_text))
                    lines.append("}")
                continue
            _, target_text, source_path, index, source_type, target_type, temp_name, child = op
            self._emit_alloc(lines, temp_name, target_type)
            # 子计划的成员同样从源值文本读取（路径由计划项给出），写入子元组临时变量
            self._emit_plan(child, src_text, lines, guard)
            lines.append(f"{target_text} = {temp_name};")
            if type_holds_object(target_type):
                lines.append(retain_text(target_text))
            # 子元组临时变量的对象已由外层成员持有，按编译器临时对象的既有方式释放
            nested_var = LocalVariableName(self._src_info, temp_name, target_type)
            lines.append(f"if ({nested_var.name}) {{ {nested_var.free_text} }}")

    def as_async(self) -> "Expression":
        # 异步转换须传给源表达式：值为异步调用的源须在转换前等待
        # （见.ai_changes/0.1/142、158）
        new_expr: TupleConvertExpr = copy(self)
        new_expr._value = self._value.as_async()
        return new_expr

    def as_inline(self, inline_mapping: dict[str, str]) -> "Expression":
        new_expr: TupleConvertExpr = copy(self)
        new_expr._value = self._value.as_inline(inline_mapping)
        new_expr._inline_mapping.update(new_expr._value.inline_mapping)
        return new_expr

    @property
    def front_text(self) -> Optional[str]:
        self._ensure_plan()
        source_type: TypeName = self._value.return_type
        if self._plan is None:
            # 泛型占位符尚未实例化：模板C不输出；实例化副本上按具体类型重建
            # 计划后再渲染完整转换（见_ensure_plan与instantiation）
            return self._value.front_text
        src_text: str = self._src_value_text()
        lines: list[str] = list(filter(lambda x: x is not None, [self._value.front_text]))
        # 源表达式为异步调用时，其值在此立即使用，故在转换之前等待并取回
        # （等待不能推迟到所在块的末尾，见.ai_changes/0.1/142）
        lines += self._value.async_wait_lines(self._src_returns)
        conversion_start: int = len(lines)
        self._emit_alloc(lines, self._temp_name, self._target_type)
        # 源元组自身（物化出的临时变量或源表达式）在此之后不再使用，故成员转换
        # 读取的成员值须先写入目标元组（对象成员按目标元组计数）
        self._emit_plan(self._plan, src_text, lines, [None])
        if self._src_temp_name is not None:
            src_temp = LocalVariableName(self._src_info, self._src_temp_name, source_type)
            lines.append(f"if ({src_temp.name}) {{ {src_temp.free_text} }}")
        if len(lines) > conversion_start:
            # 源元组为NULL（同步调用抛出且未写返回值、或异步任务一个返回值
            # 都没写）时跳过分配与逐成员转换，结果保持NULL（与
            # ArrayConvertExpr的同一守卫；探针agExpl251A/p06/p32）
            body: list[str] = lines[conversion_start:]
            guarded: list[str] = [f"if ({src_text} != NULL) {{"] + \
                ["\t" + line.replace("\n", "\n\t") for line in body] + ["}"]
            if self._value.listener_name is not None:
                # 调用没执行（未入队）时转换跳过；执行了则照常转换
                # （任务失败也转换部分返回值，见.ai_changes/0.1/253二.2）
                executed_name: str = f"{self._value.listener_name}$$_executed"
                guarded = [f"if ({executed_name}) {{"] + \
                    ["\t" + line.replace("\n", "\n\t") for line in guarded] + ["}"]
            lines = lines[:conversion_start] + guarded
        return "\n".join(lines)

    @property
    def global_init_text(self) -> Optional[str]:
        return self._value.global_init_text

    @property
    def head_text(self) -> Optional[str]:
        results: list[str] = []
        self._materialize_src()
        if self._value.head_text is not None:
            results.append(self._value.head_text)
        if self._src_temp_name is not None:
            results.append(LocalVariableName(
                self._src_info, self._src_temp_name, self._value.return_type).declaration_text)
        results.append(LocalVariableName(
            self._src_info, self._temp_name, self._target_type).declaration_text)
        for temp_name, temp_type in self._nested_temps():
            results.append(LocalVariableName(
                self._src_info, temp_name, temp_type).declaration_text)
        return "\n".join(results)

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Expression":
        new_expr: TupleConvertExpr = copy(self)
        new_expr._value = self._value.instantiation(type_args)
        new_expr._target_type = new_expr._target_type.instantiation(type_args)
        # 转换计划按实例化后的具体成员类型重建：计划项里存着成员类型，原先原样
        # 拷贝模板的计划——泛型成员（T）在实例里仍是占位符，`type_holds_object(T)`
        # 为假使对象成员不计数（引用计数少一份、析构时提前释放），浮点->整型的
        # 判定也按模板时的类型给出；而模板上因成员类型是占位符直接报错的形状
        # （`T`与目标成员类型不同）在实例化后本可按具体类型判定（见开发疑问
        # 记录256五·AG256-D2）。重建失败时按具体类型名报出转换不支持。
        new_expr._plan = None
        new_expr._plan_built = False
        new_expr._reports_conversion = False
        new_expr._ensure_plan()
        return new_expr

    def optimize(self) -> "Expression":
        self._value = self._value.optimize()
        return self

    @property
    def outer_text(self) -> Optional[str]:
        return self._value.outer_text

    @property
    def release_text(self) -> Optional[str]:
        # 转换结果的所有权随赋值交给目标变量，故此处不释放（与元组字面量一致）
        return None

    @property
    def return_type(self) -> TypeName:
        return self._target_type

    def substitute(self, expr: dict[VariableName, "Expression"],
                   memo: Optional[dict[int, "Expression"]] = None) -> "Expression":
        memo, cached = _substitute_enter(memo, self)
        if cached is not None:
            return cached
        result: TupleConvertExpr = copy(self)
        memo[id(self)] = result
        result._value = self._value.substitute(expr, memo)
        return result

    @property
    def tail_recursive_mark(self) -> Optional[str]:
        return None

    @property
    def text(self) -> str:
        return self._temp_name

    @property
    def transfers_ownership(self) -> bool:
        """转换后的元组由接收它的槽位持有（release_text为None，见其定义）。"""
        return True

    @property
    def transferred_temp(self) -> Optional[VariableName]:
        """承载转换结果的临时变量（见transfers_ownership）。

        原生被调方只借用实参、不接管所有权，故实参位置须由语句的临时变量释放
        回收它（见CallOp._own_arg_temporaries与.ai_changes/0.1/208、210二.4）。
        """
        return LocalVariableName(self._src_info, self._temp_name, self._target_type)

    @property
    def used_variables(self) -> set[VariableName]:
        return self._value.used_variables

    def validate(self) -> None:
        self._value.validate()


def _build_tuple_convert_plan(owner: TupleConvertExpr, target_lvalue: str,
                              source_path: tuple[int, ...], source_type: TypeName,
                              target_type: TypeName) -> list[tuple]:
    """生成元组逐成员转换的计划（见TupleConvertExpr）。

    计划项为：
    - ("member", 目标成员左值, 源元组路径, 成员下标, 源成员类型, 目标成员类型)：直接
      写入的成员（类型相同、同为基本数据类型、或同为可按目标类型补一次显式C转换的
      类类型）；
    - ("nested", 目标成员左值, 源元组路径, 成员下标, 源子元组类型, 目标子元组类型,
      子元组临时变量名, 子计划)：成员自身是元组且需要转换，先按子计划写入子元组临时
      变量，再把该临时变量写入本成员。
    源元组的路径是"从源表达式的值文本出发的成员下标序列"（顶层为()），由_emit_plan
    在输出时与源值文本（变量引用时为变量本身，否则是物化出的源临时变量）拼成读取
    文本：嵌套子计划的成员路径在父路径后追加本成员下标，故子计划与顶层计划读取的
    都是同一份源值。

    不能用上述两种形式写入的成员在此报出（见TupleConvertExpr的说明）。

    :param owner: 转换表达式（取源位置信息与符号表）。
    :param target_lvalue: 目标元组的左值文本（转换结果临时变量或子元组临时变量）。
    :param source_path: 源元组的成员下标路径（顶层为()）。
    :param source_type: 源元组类型。
    :param target_type: 目标元组类型。
    :return: 转换计划。
    """
    plan: list[tuple] = []
    for i, (source_member, target_member) in enumerate(zip(source_type.types, target_type.types)):
        target_text: str = f"{target_lvalue}->${i}"
        if source_member == target_member or \
                (isinstance(source_member, BaseTypeName) and isinstance(target_member, BaseTypeName)) or \
                (is_pointer_castable_class(source_member) and is_pointer_castable_class(target_member)):
            plan.append(("member", target_text, source_path, i, source_member, target_member))
            continue
        if isinstance(source_member, TupleTypeName) and isinstance(target_member, TupleTypeName) and \
                needs_tuple_conversion(source_member, target_member):
            temp_name: str = owner._symbol_table.get_counter()
            child: list[tuple] = _build_tuple_convert_plan(
                owner, temp_name, source_path + (i,), source_member, target_member)
            plan.append(("nested", target_text, source_path, i, source_member, target_member,
                         temp_name, child))
            continue
        raise CompilerException(
            f"Tuple member {i} of type {symbol_module.display_type_name(source_member, owner._symbol_table)} "
            f"can not be converted to "
            f"{symbol_module.display_type_name(target_member, owner._symbol_table)}: "
            f"only basic types, class types (upcast) and nested "
            f"tuples are converted member by member. Convert the member explicitly first, or "
            f"unpack the tuple with the explicit unpack marker '*'.", owner._src_info)
    return plan


def _tuple_plan_reports_conversion(plan: list[tuple]) -> bool:
    """判断元组转换计划里是否有成员走浮点->整型检查助手（会向listener上报）。

    有则成员转换之间短路、且目标元组（含子元组）按零初始化分配（见
    TupleConvertExpr._emit_plan与_emit_alloc）。
    """
    for op in plan:
        if op[0] == "member":
            if float_int_convert_target_suffix(op[4], op[5]) is not None:
                return True
        elif _tuple_plan_reports_conversion(op[7]):
            return True
    return False


def _constructed_member_release_text(value: Expression) -> Optional[str]:
    """获取"自身构造对象并转交所有权"的成员表达式该归还的那一份计数文本。

    元组字面量（TupleRef）与数组字面量（ArrayRef）的值由各自的临时变量承载，
    且**转交所有权**（transfers_ownership）：临时变量不出现在used_variables中，
    语句块因而不释放它，所有权归接收它的槽位。接收槽位是另一个字面量的成员时，
    成员写入处会retain一份（元组持有其对象成员），构造者的那一份此后无人释放，
    每构造一次泄漏一个成员对象——成员是嵌套元组字面量或数组字面量时实测各泄漏
    48字节/次（见.ai_changes/0.1/210二.3的第四处同类缺陷的检查）。

    归还用变量自身的free_text（递减计数、归零则调用该类型的析构函数并把变量
    置空），与语句级释放同一形态；非对象（如unsafe指针）返回的文本为空串，
    此时不输出（返回None）。

    :param value: 成员表达式。
    :return: 归还计数与释放的C文本；不需要归还时为None。
    """
    # 括号透明：`(([]), 1)` 的数组字面量成员包在括号里时同样要归还构造者的
    # 那一份计数（见.ai_changes/0.1/264五·D37）
    value = _strip_brackets_operand(value)
    if not isinstance(value, (ArrayRef, TupleRef)):
        return None
    temp: Optional[VariableName] = value._temp_var
    if temp is None:
        return None
    return temp.free_text or None


class TupleRef(ValueRef):
    """元组字面量表达式。

    表示 (v1, v2, ...) 形式的元组构造，编译为运行时元组对象。
    支持索引和切片访问、左侧追加元素等操作。

    元组持有其对象成员（与数组持有其元素一致）：成员存入时计一次数，
    元组析构时逐个释放（见.ai_changes/0.1/190、192）。异步调用的实参/返回元组
    也由本表达式构造：前者使对象实参在任务期间保持有效，后者接收被调函数
    交出的返回值。
    """

    def __getitem__(self, item: slice | int) -> Expression:
        """通过索引或切片访问元组中的元素。

        Args:
            item: 整数索引（返回单个元素）或 slice 对象（返回子元组）。

        Returns:
            单个元素表达式或新的 TupleRef 子元组。
        """
        if isinstance(item, int):
            return self._values[item]
        result = TupleRef(self._src_info, self._symbol_table)
        for v in self._values[item]:
            result.add_value(v)
        result.finish()
        return result

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table)
        self._is_finished: bool = False
        self._values: list[Expression] = []
        self._type: Optional[TypeName] = None
        self._temp_var: Optional[VariableName] = None
        # 各成员**前代码**（副作用所在）的输出顺序，按成员下标给出（见开发疑问
        # 记录244二.2的异步调用形状）：异步调用的实参经本元组传递，成员位置必须
        # 按被调方声明的顺序（$async包装按$0/$1/...读），可调的只有前代码的输出
        # 顺序——关键字实参按书写顺序求值时由调用点设置本表。缺省（None）即按
        # 成员顺序输出。
        self._eval_order: Optional[list[int]] = None
        # 需**物化**的成员下标（关键字实参的值按书写顺序读进临时量，见
        # set_materialize_members与.ai_changes/0.1/245二.4）：值原先在填充时（成员
        # 顺序）读取，被后面实参的前代码改变时读到新值；置入本表后，该成员的
        # 填充改为读其前代码之后、**书写位置**上赋值好的临时量
        self._materialize_members: set[int] = set()
        # 物化用的临时量（成员下标 → 变量，见_materialize_temp）
        self._materialize_temps: dict[int, LocalVariableName] = {}

    def __len__(self) -> int:
        """返回元组中元素的数量。"""
        return len(self._values)

    def add_value(self, value: Expression) -> None:
        """向元组末尾添加一个元素表达式。

        Args:
            value: 要添加的元素表达式。

        Raises:
            InternalCompilerException: 元组已完成构建后调用。
        """
        if self._is_finished:
            raise InternalCompilerException("TupleRef is already finished", self._src_info)
        self._values.append(value)

    def set_eval_order(self, order: list[int]) -> None:
        """设置各成员前代码的输出顺序（按成员下标的排列，见_eval_order）。

        只在"需要按成员顺序之外的前代码顺序求值"时由调用点给出（当前唯一的
        调用点是异步调用的实参元组：关键字实参按书写顺序求值，见.ai_changes/0.1/
        244二.2）。给出前校验是同一组成员下标的一个排列，二次给出直接报内部
        错误（同一元组的求值顺序只会被设置一次）。
        """
        if self._eval_order is not None:
            raise InternalCompilerException("TupleRef eval order is already set", self._src_info)
        if sorted(order) != list(range(len(self._values))):
            raise InternalCompilerException("TupleRef eval order is not a permutation", self._src_info)
        self._eval_order = list(order)

    def refresh_eval_order(self, order: list[int]) -> None:
        """按当前成员表重设前代码的输出顺序（见CallOp.instantiation）。

        只在**已设置过**输出顺序的元组上生效（异步调用的实参元组）：泛型实例化
        副本上实参表可能增长（"接收者类型待定"的调用在实例化后才折入关键字实参，
        见CallOp._resolve_deferred_callee），模板上设的排列按成员下标给、长度
        已与当前成员表不符，必须重算。
        """
        if self._eval_order is None:
            return
        if sorted(order) != list(range(len(self._values))):
            raise InternalCompilerException("TupleRef eval order is not a permutation", self._src_info)
        self._eval_order = list(order)

    def set_materialize_members(self, indices: list[int]) -> None:
        """设置需物化的成员下标（关键字实参的值按书写顺序读取，见.ai_changes/0.1/245二.4）。

        由异步调用点在as_async时按_arg_list的实参下标给出（见CallOp.
        _materialized_kwarg_positions）；实例化副本上按当前实参表重设一次
        （见CallOp.instantiation）。
        """
        self._materialize_members = set(indices)

    def _materialize_temp(self, index: int, target: TypeName) -> LocalVariableName:
        """获取（或建立）某成员物化用的临时量（见set_materialize_members）。

        与CallOp._kwarg_materialize_temp同一手法：名字按成员下标取一次（同一
        元组的front_text可能渲染到不同的C作用域，各作用域里各有一份）；类型
        与当前成员类型不一致时重建（实例化副本上成员类型已换成具体类型）。
        """
        temp: Optional[LocalVariableName] = self._materialize_temps.get(index)
        if temp is None or temp.type != target:
            temp = LocalVariableName(
                self._src_info, "$_kwarg$" + str(self._symbol_table.get_counter()), target)
            self._materialize_temps[index] = temp
        return temp

    def append_left(self, value: Expression) -> None:
        """向元组开头插入一个元素表达式。

        Args:
            value: 要插入到最前面的元素表达式。
        """
        self._values.insert(0, value)

    def as_async(self) -> "ValueRef":
        return self

    def as_inline(self, inline_mapping: dict[str, str]) -> "Expression":
        # noinspection PyTypeChecker
        new_expr: TupleRef = super().as_inline(inline_mapping)
        for i, value in enumerate(self._values):
            new_expr._values[i] = value.as_inline(new_expr._inline_mapping)
            new_expr._inline_mapping.update(new_expr._values[i].inline_mapping)
        new_expr._eval_order = list(self._eval_order) if self._eval_order is not None else None
        new_expr._materialize_members = set(self._materialize_members)
        new_expr._materialize_temps = dict(self._materialize_temps)
        new_expr._inline_mapping[self._temp_var.name] = self._symbol_table.get_counter()
        new_expr._temp_var.rename(new_expr._inline_mapping[self._temp_var.name])
        return new_expr

    @property
    def expressions(self) -> list[Expression]:
        """获取元组中所有元素表达式的列表。"""
        return self._values

    def finish(self, types: Optional[list[TypeName]] = None) -> None:
        """完成元组构建，确定最终类型并分配临时变量。

        根据所有元素的返回类型创建 TupleTypeName，
        并从符号表获取唯一名称创建临时变量。

        :param types: 元组各成员的类型（与元素一一对应）。缺省时取各元素表达式的
            类型；异步调用的实参/返回元组传入被调函数声明的形参/返回类型，使元组
            布局与被调函数的$async包装一致（见.ai_changes/0.1/145/146）——两侧按各自
            类型读写元组成员，类型不一致时按错误类型读写（如把int实参当double读）。

        Raises:
            InternalCompilerException: 元组已完成构建后重复调用。
        """
        if self._is_finished:
            raise InternalCompilerException("TupleRef is already finished", self._src_info)
        self._is_finished = True
        value_types: list[TypeName] = list(map(lambda x: x.return_type, self._values))
        if types is not None:
            if len(types) != len(value_types):
                raise InternalCompilerException(
                    "Tuple member types do not match value count", self._src_info)
            value_types = list(types)
        self._type = TupleTypeName(self._src_info, value_types)
        var_name: str = self._symbol_table.get_counter()
        self._temp_var = LocalVariableName(self._src_info, var_name, self._type)

    def can_be_rewritten_to(self, target: TypeName) -> bool:
        """判断本元组字面量是否已具有目标类型、或能否按目标元组类型改写（只读）。

        调用方据以决定是否按目标类型改写（见set_inferred_member_types）；不能
        改写时保持原类型，由类型检查报错（与ArrayRef.set_inferred_element_type
        的"全都能转换才改写"一致）。
        """
        if not self._is_finished:
            return False
        if self._type == target:
            return True
        return isinstance(target, TupleTypeName) and self._can_rewrite_member_types(target.types)

    def _can_rewrite_member_types(self, member_types: list[TypeName]) -> bool:
        """判断成员类型能否按期望的成员类型改写（只读，不改动任何状态）。

        判据与ArrayRef.set_inferred_element_type一致：成员类型已与期望相同、同为
        基本数据类型、或同为普通类类型（对象）时可改写——成员的写入处会按成员
        类型补隐式转换或一次显式C转换（见front_text与.ai_changes/0.1/159）；成员是
        元组字面量、期望类型也是元组时递归判断（嵌套元组字面量整体改写，否则
        外层成员写入处只是指针赋值，两侧指针类型不同会静默按错误布局读写）；
        成员是数组字面量、期望类型也是数组时按"元素类型能否改写"判断（改写后
        成员的写入即按目标元素类型转换，如`(int64[], int64) r = ([1, 2], 3);`，
        见.ai_changes/0.1/210二.3b）。
        其余成员类型（非字面量的数组、非字面量的元组值等）不改写：写入处没有
        逐成员的转换位置（与convert_array_argument同一理由，见.ai_changes/0.1/158）。
        非字面量的元组值由convert_array_argument包装为逐成员转换（见
        TupleConvertExpr）；非字面量的数组成员没有对应的转换（按目标元素宽度
        读写需要逐元素复制），这类写法在TupleConvertExpr中显式报出。
        """
        if not self._is_finished or len(member_types) != len(self._values):
            return False
        for value, target in zip(self._values, member_types):
            source: TypeName = value.return_type
            if source == target:
                continue
            # 成员不能转换到期望类型时不改写，由调用方的类型检查给出错误
            if not source.convertible_to(target, self._symbol_table.symbols):
                return False
            if isinstance(source, BaseTypeName) and isinstance(target, BaseTypeName):
                continue
            if is_pointer_castable_class(source) and is_pointer_castable_class(target):
                continue
            inner_value = _strip_brackets_operand(value)
            if isinstance(inner_value, TupleRef) and inner_value.can_be_rewritten_to(target):
                continue
            if isinstance(inner_value, ArrayRef) and isinstance(target, ArrayTypeName) and \
                    inner_value.can_infer_element_type(target.element_type):
                # 成员是数组字面量、期望类型也是数组：按期望的元素类型一并改写
                # （见set_inferred_member_types与.ai_changes/0.1/210二.3b）
                continue
            return False
        return True

    def _push_down_member_types(self, member_types: list[TypeName]) -> None:
        """把期望的成员类型下推给成员里的字面量（见.ai_changes/0.1/264五·D18）。

        成员类型已与期望一致时整体不需要改写，但成员里的**嵌套空数组字面量**
        可能仍在等待推断：`(int32[][], int32[][]) t = ([[1], []], [[], [2]]);`
        的元组类型与目标完全一致，原先在set_inferred_member_types的同类型
        早退处直接返回，内层`[]`没被推断，渲染时报"Element type not specified"。
        这里对数组字面量成员调用set_inferred_element_type（它会把期望元素类型
        继续下推给嵌套空字面量，且是幂等的），对元组字面量成员递归下推。
        """
        for value, target in zip(self._values, member_types):
            inner_value = _strip_brackets_operand(value)
            if isinstance(inner_value, ArrayRef) and isinstance(target, ArrayTypeName) \
                    and not isinstance(target, EmptyArrayTypeName):
                inner_value.set_inferred_element_type(target.element_type)
            elif isinstance(inner_value, TupleRef) and isinstance(target, TupleTypeName):
                inner_value.set_inferred_member_types(target.types)

    def set_inferred_member_types(self, member_types: list[TypeName]) -> bool:
        """按调用方给出的期望成员类型改写元组字面量的成员类型（见.ai_changes/0.1/209）。

        调用方（变量声明/赋值、函数调用等）已知目标元组类型时据此改写：
        非空元组字面量的成员类型由各成员表达式降级得到（如(1, 2)为(int32, int32)），
        与期望的成员类型不同时，若各成员都能转换到期望的成员类型则一并改写：成员的
        写入由C语言按期望类型隐式转换完成（如int32字面量写入int64成员）。原先不改写，
        赋给成员类型不同的元组类型时只是把同一块内存按错误的成员类型重解释
        （如int32成员按int64读取，`(int64, int64) a = (1, 2);`静默得到错值）。
        成员类型一致时不改写任何东西，生成代码与原先逐字节相同。

        成员是元组字面量时递归改写（见_can_rewrite_member_types），使嵌套元组的
        成员类型也按目标改写。

        :param member_types: 期望的成员类型（与元素一一对应）。
        :return: 是否改变了成员类型。
        """
        if not self._is_finished:
            return False
        if len(member_types) != len(self._values):
            return False
        if list(self._type.types) == list(member_types):
            # 成员类型一致：不改写（避免无谓改动，生成代码保持不变）；但嵌套的
            # 空数组字面量成员仍要按目标推断（见_push_down_member_types与
            # .ai_changes/0.1/264五·D18）
            self._push_down_member_types(member_types)
            return False
        if not self._can_rewrite_member_types(member_types):
            return False
        self._type = TupleTypeName(self._src_info, list(member_types))
        self._temp_var = LocalVariableName(self._src_info, self._temp_var.name, self._type)
        for value, target in zip(self._values, member_types):
            inner_value = _strip_brackets_operand(value)
            if isinstance(inner_value, TupleRef) and isinstance(target, TupleTypeName):
                inner_value.set_inferred_member_types(target.types)
            elif isinstance(inner_value, ArrayRef) and isinstance(target, ArrayTypeName):
                # 成员是数组字面量：按期望的成员类型（数组类型）改写其元素类型
                # （元素类型不同时按目标元素宽度重新解释同一块内存会读到相邻成员
                # 拼成的值，见.ai_changes/0.1/210二.3b；括号透明）
                inner_value.set_inferred_element_type(target.element_type)
        return True

    def check_member_assignability(self, member_types: list[TypeName]) -> None:
        """按目标元组类型的成员类型逐个检查成员值的可赋值性（见.ai_changes/0.1/46二.7(e)）。

        元组字面量赋给元组类型目标的"整体赋值"路径（声明/赋值语句）在目标类型的
        成员个数与字面量一致时调用：成员签名不符的字面量（如`(C.smul, 3)`的
        `C.smul`是`(int32) -> (int32)`而目标成员是`(C, int32) -> (int32)`）原先
        落到解包分支、报"目标个数少于返回值个数"，用户看不出是**成员类型**不符；
        数组字面量的元素签名检查给的是"X cannot be assigned to Y."（见
        ArrayRef.add_value），此处取同一判据与同一文案，位置指向出错的成员。
        成员个数不同的字面量不在此检查（由解包分支的个数检查报出，见
        neg_one_tuple_arity）。

        判据用成员自身的convertible_to：与_is_whole_tuple_assign对整体类型判的
        TupleTypeName.convertible_to**逐成员完全同款**（元组类型可转换当且仅当
        各成员逐个可转换），故本检查报出时确有一个成员不能转换；含泛型参数的
        成员跳过（模板体上此刻判不准，实例化副本上由类型检查复查）。
        """
        if not self._is_finished or len(member_types) != len(self._values):
            return
        for value, target in zip(self._values, member_types):
            source: TypeName = value.return_type
            if not type_is_fully_concrete(source) or not type_is_fully_concrete(target):
                continue
            if source.convertible_to(target, self._symbol_table.symbols):
                continue
            raise CompilerException(
                f"{symbol_module.display_type_name(source, self._symbol_table)} "
                f"cannot be assigned to "
                f"{symbol_module.display_type_name(target, self._symbol_table)}.",
                value.src_info)

    @property
    def front_text(self) -> Optional[str]:
        if not self._is_finished:
            raise CompilerException("TupleRef is not finished", self._src_info)
        # 成员前代码的输出顺序：缺省按成员顺序；调用点给出_eval_order时按它输出
        # （关键字实参按书写顺序求值，见_eval_order与.ai_changes/0.1/244二.2）
        eval_indices: list[int] = self._eval_order if self._eval_order is not None \
            else list(range(len(self._values)))
        lines: list[str] = []
        for i in eval_indices:
            value: Expression = self._values[i]
            pre: Optional[str] = value.front_text
            if pre is not None and pre != "":
                lines.append(pre)
            if i in self._materialize_members:
                # 物化成员（关键字实参，见set_materialize_members与.ai_changes/0.1/
                # 245二.4）：值在其前代码之后、**书写位置**上读进临时量，
                # 填充时只读该临时量（见下）。按成员类型转换，故写进临时量的
                # 已是目标类型的值；转换助手在调用点守卫之前求值、由调用点的
                # 扫描同步异常（与同步路径的物化同一口径，见CallOp.front_text）
                target_type: TypeName = self._type.types[i] if i < len(self._type.types) \
                    else value.return_type
                temp: LocalVariableName = self._materialize_temp(i, target_type)
                lines.append(f"{temp.type_name_pair_calling} = "
                             f"{implicit_cast_text(value, target_type)};")
        lines.append(f"{self._temp_var.name} = ({self._type.c_calling_name})viola$malloc(sizeof({self._type.c_alloc_name}));")
        lines.append(f"{self._temp_var.name}->$refCount = 1;")
        lines.append(f"{self._temp_var.name}->$parent = NULL;")
        # 运行期类型信息（偏移16，见.ai_changes/0.1/216）：本元组类型的TupleTypeInfo
        lines.append(f"{self._temp_var.name}->$$vtable = (viola$lang$ptr)"
                     f"{runtime_type_tag_expression(self._type, self._symbol_table)};")
        lines.append(f"{self._temp_var.name}->size = {len(self._values)};")
        # 析构函数按元素类型单态化，由分配处写入$del（见.ai_changes/0.1/192）
        lines.append(tuple_del_assign_text(self._temp_var.name, self._type))
        member_types: list[TypeName] = list(self._type.types)
        for i, value in enumerate(self._values):
            # 成员写入按成员类型转换：子类实参赋给父类形参的元组成员时补显式C转换
            # （见.ai_changes/0.1/159）
            target: TypeName = member_types[i] if i < len(member_types) else value.return_type
            element: str = f"{self._temp_var.name}->${i}"
            if i in self._materialize_members:
                # 物化成员：值已在书写位置读进临时量（见上），填充只读它
                lines.append(f"{element} = {self._materialize_temp(i, target).name};")
            else:
                lines.append(f"{element} = {implicit_cast_text(value, target)};")
            if type_holds_object(target):
                # 元组持有其对象成员：成员表达式自身的槽位随后可能被释放（异步调用的
                # 对象实参还要在任务期间保持有效），故此处计一次数，元组析构时递减
                # （见.ai_changes/0.1/190、191、192）
                lines.append(retain_text(element))
                # 成员表达式自身是构造者（元组/数组字面量）时，它移交所有权
                # （transfers_ownership，其临时变量不被语句块释放）：上面retain的是
                # 元组持有的那一份，构造者持有的那一份须在此归还，否则每构造一次泄漏
                # 一个成员对象（见_constructed_member_release_text）
                member_release: Optional[str] = _constructed_member_release_text(value)
                if member_release is not None:
                    lines.append(member_release)
        return "\n".join(lines)

    @property
    def global_init_text(self) -> Optional[str]:
        result: str = "\n".join(filter(lambda x: x is not None, map(lambda x: x.global_init_text, self._values)))
        return result if result != "" else None

    @property
    def head_text(self) -> Optional[str]:
        if not self._is_finished:
            raise CompilerException("TupleRef is not finished", self._src_info)
        values_heads: str = chr(10).join(filter(lambda x: x is not None, map(lambda x: x.head_text, self._values)))
        result: str = self._temp_var.declaration_text
        return values_heads + chr(10) + result if values_heads != "" else result

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "TupleRef":
        new_expr: TupleRef = copy(self)
        new_expr._type = self._type.instantiation(type_args)
        new_expr._values = list(map(lambda x: x.instantiation(type_args), self._values))
        # 求值顺序表按**下标**记（copy已带上同一份列表，内容与成员顺序无关）
        new_expr._eval_order = list(self._eval_order) if self._eval_order is not None else None
        # 物化成员表同按下标记；临时量置空、按当前成员类型重建（模板上取的
        # 临时量类型是占位名，见_materialize_temp）
        new_expr._materialize_members = set(self._materialize_members)
        new_expr._materialize_temps = {}
        if new_expr._temp_var is not None:
            new_expr._temp_var = new_expr._temp_var.instantiation(new_expr._temp_var.name, type_args)
        return new_expr

    def optimize(self) -> "TupleRef":
        for i, v in enumerate(self._values):
            self._values[i] = v.optimize()
        return self

    @property
    def outer_text(self) -> Optional[str]:
        result = "\n\n".join(filter(lambda x: x is not None, map(lambda x: x.outer_text, self._values)))
        return result if result != "" else None

    @property
    def release_text(self) -> Optional[str]:
        """释放本元组（递减计数、归零则调用该元组类型的析构函数）。

        元组按其元素类型单态化（见.ai_changes/0.1/192）：析构函数逐个释放元组持有的
        对象成员后回收结构体，故此处只需按变量释放（与数组类型的变量一致）。
        """
        if not self._is_finished:
            return None
        return self._temp_var.free_text

    @property
    def return_type(self) -> TypeName:
        if not self._is_finished:
            raise CompilerException("TupleRef is not finished", self._src_info)
        return self._type

    def substitute(self, expr: dict[VariableName, "Expression"],
                   memo: Optional[dict[int, "Expression"]] = None) -> "TupleRef":
        memo, cached = _substitute_enter(memo, self)
        if cached is not None:
            # noinspection PyTypeChecker
            return cached
        result: TupleRef = copy(self)
        memo[id(self)] = result
        result._values = list(map(lambda x: x.substitute(expr, memo), self._values))
        # 物化成员表与临时量随副本各持一份（下标不变；临时量名与类型不变，
        # 直接复制即可）
        result._materialize_members = set(self._materialize_members)
        result._materialize_temps = dict(self._materialize_temps)
        return result

    @property
    def text(self) -> str:
        if not self._is_finished:
            raise CompilerException("TupleRef is not finished", self._src_info)
        return self._temp_var.name

    @property
    def transfers_ownership(self) -> bool:
        """元组字面量的临时变量不被语句块释放：所有权归接收它的槽位。"""
        return True

    @property
    def transferred_temp(self) -> Optional[VariableName]:
        """元组字面量经head_text声明的承载临时变量（见transfers_ownership）。

        与数组字面量（ArrayRef.transferred_temp）同理：本临时变量持有该元组的一份
        计数而不出现在used_variables中，实参位置须由语句的临时变量释放回收它。
        原先元组字面量没有本属性（登记点只有Expression基类、ArrayRef与
        TupleConvertExpr三处），尾递归回跳路径上承载临时量因而从不被释放：
        每轮泄漏一个元组（其对象成员随元组一起泄漏，成员是string时二次增长，
        见.ai_changes/0.1/211二/五.16的实证）。
        """
        if not self._is_finished:
            return None
        return self._temp_var

    @property
    def used_variables(self) -> set[VariableName]:
        if not self._is_finished:
            raise CompilerException("TupleRef is not finished", self._src_info)
        if len(self._values) == 0:
            return set()
        return set().union(*map(lambda x: x.used_variables, self._values))

    def validate(self) -> None:
        if not self._is_finished:
            raise InternalCompilerException("TupleRef is not finished", self._src_info)
        exceptions_text: list[str] = []
        for value in self._values:
            try:
                value.validate()
            except CompilerException as e:
                exceptions_text.append(str(e))
        if len(exceptions_text) > 0:
            raise CompilerException("\n\n".join(exceptions_text), self._src_info)


# TODO: 增加字典和集合的实现（推迟一个小版本）


def type_ref_as_value_error(expr: "TypeRef", symbol_table: SymbolTable,
                            src_info: SourceInfo) -> CompilerException:
    """构造"类型名被当作值使用"的用户级报错（见.ai_changes/0.1/35五.A）。

    类名/枚举名出现在值位置时（`Box b = Box;`、`take(Box)`、`r = Color;`等），
    生成器把类型名当表达式写进C（`b = main$Box;`、`if (main$Box){`），C编译器
    报`unexpected type name 'main$Box': expected expression`（枚举名更早一步，
    报`use of undeclared identifier 'main$Color'`）。类名只在**类型位置**才是
    有意义的写法，与其它类型名（`int x = int;`，见compiler_vm的TypeName分支）
    口径一致：用户源码触发的错误一律在编译期给出用户级报错，并说明可行的写法。

    调用方为类名/枚举名两种可作值的类型引用（见TypeRef.validate与
    ClassRef.validate）；报错位置取引用所在处。
    """
    name: str = symbol_module.display_type_name(expr.return_type, symbol_table)
    if isinstance(expr.return_type, EnumName):
        hint: str = f"an enum name is not an expression or a statement (to use an enum member " \
                    f"write '{name}.MEMBER')"
    else:
        hint = f"a class name is not an expression or a statement (to call its constructor write " \
               f"'{name}(...)'; to use a static member write '{name}.member')"
    return CompilerException(
        f"Type name '{name}' can not be used as a value: {hint}.", src_info)


class TypeRef(ValueRef):
    """类型引用表达式。

    表示对类型本身的引用（而非类型的值），用于泛型实例化等场景。
    例如：Array<Int> 中的 Int。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, type_symbol: TypeName) -> None:
        super().__init__(src_info, symbol_table)
        self._type: TypeName = type_symbol

    def as_async(self) -> "Expression":
        return self

    @classmethod
    def from_name(cls, src_info: SourceInfo, symbol_table: SymbolTable, type_name: str,
                  empty_subscript: bool = False) -> "TypeRef":
        """通过类型名从符号表中查找类型，创建 TypeRef。

        Args:
            src_info: 源代码位置信息。
            type_name: 类型名称字符串。
            symbol_table: 符号表。
            empty_subscript: 名称是否来自"值后面跟空下标再接成员"的写法
                （`arr[].m`，前端发EMPTY_SUBSCRIPT_TYPE_REF，见.ai_changes/0.1/
                245二.6）。这种写法里的空下标只能用在**类型名**上，名称不是
                类型时给出定向报文，而不是笼统的`TypeRef is not a type`。

        Returns:
            查找到类型的 TypeRef 实例。

        Raises:
            CompilerException: 名称在符号表中不是类型时抛出。
        """
        # noinspection PyTypeChecker
        t: TypeName = symbol_table[type_name, None]
        if not isinstance(t, TypeName):
            if empty_subscript:
                raise CompilerException(
                    f"'{type_name}' is not a type: an empty subscript '[]' can only be "
                    f"written on a type name ('T[].method' takes a method value from a "
                    f"type; to read a member of a value write 'value.member').", src_info)
            raise CompilerException("TypeRef is not a type", src_info)
        # 模块级访问修饰符检查（0.1起）
        symbol_table.check_module_access(t)
        return cls(src_info, symbol_table, t)

    @property
    def front_text(self) -> Optional[str]:
        return None

    @property
    def global_init_text(self) -> Optional[str]:
        return None

    @property
    def head_text(self) -> Optional[str]:
        return None

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Expression":
        new_expr: TypeRef = copy(self)
        new_expr._type = self._type.instantiation(type_args)
        return new_expr

    def optimize(self) -> "Expression":
        return self

    @property
    def release_text(self) -> Optional[str]:
        return None

    @property
    def return_type(self) -> TypeName:
        return self._type

    def substitute(self, expr: dict[VariableName, "Expression"],
                   memo: Optional[dict[int, "Expression"]] = None) -> "Expression":
        return self

    @property
    def text(self) -> str:
        return self._type.name

    @property
    def used_variables(self) -> set[VariableName]:
        return set()

    def validate(self) -> None:
        """类型引用作为值校验时，枚举名给出用户级报错（见.ai_changes/0.1/35五.A）。

        本类只在两种场合被建立：类型位置的各TYPE_REF命令（由声明/形参/类型实参
        等消费，从不作为值校验），以及名字解析处按EnumName建立的枚举名引用
        （见compiler_vm把EnumName解析为TypeRef）。后者出现在值位置时（`Color c
        = Color;`、`take(Color)`）生成的C把枚举名当标识符（`c = main$Color;`），
        C阶段报use of undeclared identifier。数组/元组/函数/auto类型的类型引用
        是TypeRef的子类（只出现在类型位置），故此处按枚举名限定：其余类型引用
        的校验保持原样。
        """
        if not isinstance(self._type, EnumName):
            return
        raise type_ref_as_value_error(self, self._symbol_table, self._src_info)


class ClassRef(TypeRef):
    """类类型引用表达式。

    通过类名从符号表查找 ClassName 类型，用于类构造函数调用（__new__）等场景。
    与 TypeRef 的区别在于它专门用于类类型，会在构造时验证名称必须是 ClassName。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, cls: ClassName) -> None:
        # noinspection PyTypeChecker
        if not isinstance(cls, ClassName):
            raise CompilerException(f"{cls.source_name} is not a ClassName", src_info)
        super().__init__(src_info, symbol_table, cls)

    def validate(self) -> None:
        """类引用作为值校验时给出用户级报错（见.ai_changes/0.1/35五.A）。

        类名在值位置出现（`Box b = Box;`、`take(Box)`、`return Box;`等）时，
        生成的C把类名（C层的typedef名）当表达式写（`b = main$Box;`），C阶段报
        `unexpected type name 'main$Box': expected expression`。

        类名的合法位置不以值的形式经过本方法：`Box.staticFn()`/`Box.staticProp`
        与构造调用`Box(...)`都由AttrOp.validate与CallOp.validate显式跳过类型引用
        接收者（见两处"类型引用作接收者"的说明），泛型类实例（`Box::<int>`）同样
        只作被调或被访问的接收者使用。
        """
        raise type_ref_as_value_error(self, self._symbol_table, self._src_info)


class ArrayTypeRef(TypeRef):
    """数组类型引用表达式。

    表示 Array<T> 形式的数组类型，初始为 EmptyArrayTypeName，
    通过 set_type 设置元素类型后变为对应的 ArrayTypeName。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, EmptyArrayTypeName(src_info))

    def set_type(self, type_ref: TypeRef) -> None:
        """设置数组的元素类型。

        Args:
            type_ref: 元素类型的 TypeRef 引用。
        """
        self._type = ArrayTypeName(self._src_info, type_ref.return_type)


class TupleTypeRef(TypeRef):
    """元组类型引用表达式。

    表示 (T1, T2, ...) 形式的元组类型，通过 add_type 逐步收集元素类型，
    最后调用 finish 构建最终的 TupleTypeName。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, TupleTypeName(src_info, []))
        self._types: list[TypeName] = []

    def add_type(self, type_ref: TypeRef) -> None:
        """向元组类型中添加一个元素类型。

        Args:
            type_ref: 元素类型的 TypeRef 引用。
        """
        self._types.append(type_ref.return_type)

    def finish(self) -> None:
        """完成元组类型构建，用收集到的所有元素类型创建最终的 TupleTypeName。"""
        self._type = TupleTypeName(self._src_info, self._types)

    @property
    def types(self) -> list[TypeName]:
        """获取元组类型中的所有元素类型。"""
        return self._type.types


class AutoTypeRef(TypeRef):
    """自动类型引用表达式。

    表示源语言中的 auto/自动类型推导标记，编译时由编译器根据上下文自动推断具体类型。
    对应 AutoTypeName。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, AutoTypeName(src_info))


class FunctionTypeRef(TypeRef):
    """函数类型引用表达式。

    对应 FunctionTypeName。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, FunctionTypeName(src_info, [], []))
        self._arg_types: list[TypeName] = []
        self._return_types: list[TypeName] = []

    def finish(self) -> None:
        """结束对函数类型引用的设置。"""
        self._type = FunctionTypeName(self._src_info, self._arg_types, self._return_types)

    def set_arg_types(self, arg_types: TupleTypeRef) -> None:
        """设置参数类型。"""
        self._arg_types = arg_types.types

    def set_return_types(self, return_types: TupleTypeRef) -> None:
        """设置返回值类型。"""
        self._return_types = return_types.types


class Operator(Expression, ABC):
    """运算符表达式抽象基类。

    管理一个表达式操作数列表（_expr_list），支持操作数的逐步设置和完成检查。
    派生出 BinaryOperator（二元运算符）和 UnaryOperator（一元运算符）。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, expr_num: int) -> None:
        super().__init__(src_info, symbol_table)
        self._expr_list: list[Optional[Expression]] = [None] * expr_num
        self._inline_mapping: dict[str, str] = {}

    def as_inline(self, inline_mapping: dict[str, str]) -> "Expression":
        new_expr: Operator = copy(self)
        for i, expr in enumerate(self._expr_list):
            new_expr._expr_list[i] = expr.as_inline(new_expr._inline_mapping)
            new_expr._inline_mapping.update(new_expr._expr_list[i].inline_mapping)
        return new_expr

    @property
    def head_text(self) -> Optional[str]:
        # 逐项收集不写map/filter的C层回调（见.ai_changes/0.1/214五）：回调会让每层表达式
        # 一直占着C栈帧，深表达式（如几百项的四则运算链）在写产物阶段就会以
        # "RecursionError: Stack overflow"崩在编译过程里；换成字节码循环后按
        # Python栈计数（上限见frontend/utils.py的required_recursion_limit）
        parts: list[str] = []
        for expr in self._expr_list:
            text: Optional[str] = expr.head_text
            if text is not None:
                parts.append(text)
        return "\n".join(parts)

    @property
    def inline_mapping(self) -> dict[str, str]:
        return self._inline_mapping

    @property
    def is_const(self) -> bool:
        for expr in self._expr_list:
            if not expr.is_const:
                return False
        return True

    @property
    def is_finished(self) -> bool:
        """检查运算符的所有操作数是否已设置完成。

        Returns:
            所有操作数均不为 None 时返回 True。
        """
        for expr in self._expr_list:
            if expr is None:
                return False
        return True

    def optimize(self) -> "Expression":
        for i, v in enumerate(self._expr_list):
            self._expr_list[i] = v.optimize()
        return self

    @property
    def outer_text(self) -> Optional[str]:
        parts: list[str] = []
        for expr in self._expr_list:
            text: Optional[str] = expr.outer_text
            if text is not None:
                parts.append(text)
        result: str = "\n\n".join(parts)
        return result if result != "" else None

    def substitute(self, expr: dict[VariableName, "Expression"],
                   memo: Optional[dict[int, "Expression"]] = None) -> "Expression":
        memo, cached = _substitute_enter(memo, self)
        if cached is not None:
            return cached
        result: Operator = copy(self)
        memo[id(self)] = result
        result._expr_list = [e.substitute(expr, memo) for e in self._expr_list]
        return result

    @property
    def used_variables(self) -> set[VariableName]:
        if not self.is_finished:
            raise InternalCompilerException("Operator is not finished", self._src_info)
        # 与head_text同理：不用map/filter的C层回调（见.ai_changes/0.1/214五）
        result: set[VariableName] = set()
        for expr in self._expr_list:
            result |= expr.used_variables
        return result

    @abstractmethod
    def validate(self) -> None:
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        for expr in self._expr_list:
            try:
                expr.validate()
            except CompilerException as e:
                # 只带出内层异常的**消息体**与**位置**，不再把它整条拼成文本
                # （见.ai_changes/0.1/222任务D）：str(e)里已经含渲染好的源码行/插入符块
                # （SourceInfo.traceback）与"CompilerException: "这一行，每层操作数
                # 的validate再包一次就按嵌套深度重复打印——`(~1.5).toString()`打印
                # 3块、左深链`(~1.5)+1+...+1`打印8块以上，而同一处错误本只该报一块。
                # 位置用**内层**的：报出的必须是真正出错的那个表达式的跨度（`~1.5`
                # 指向`~1.5`本身），与既有的一元运算符报错（`-c`报
                # `Method C.__neg__() is not defined.`时指向`-c`）同一口径；
                # 外层操作数的跨度（整条链）在这里没有信息量。
                # 消息体直接读异常对象的私有字段（_message/_src_info在
                # CompilerException.__init__里设置，见utils.compiler_exceptions）：
                # 本文件不拥有那个模块，故不新增公开访问器。
                raise CompilerException(e._message, e._src_info)

    def _set_expr(self, index: int, expr: Expression) -> None:
        """设置指定位置的操作数表达式。

        Args:
            index: 操作数位置索引。
            expr: 要设置的操作数表达式。

        Raises:
            InternalCompilerException: 该位置已有操作数时抛出。
        """
        if self._expr_list[index] is not None:
            raise InternalCompilerException("Expression is already set", self._src_info)
        self._expr_list[index] = expr


class BinaryOperator(Operator, ABC):
    """二元运算符抽象基类。

    固定有两个操作数（左和右），提供 set_expr_left / set_expr_right 方法设置操作数，
    以及 front_text 的默认实现。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, 2)

    @property
    def front_text(self) -> Optional[str]:
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        ret: str = self._expr_list[0].front_text if self._expr_list[0].front_text is not None else ""
        ret += self._expr_list[1].front_text if self._expr_list[1].front_text is not None else ""
        return ret if ret != "" else None

    def set_expr_left(self, expr: Expression) -> None:
        """设置二元运算符的左操作数。

        Args:
            expr: 左操作数表达式。
        """
        self._set_expr(0, expr)

    def set_expr_right(self, expr: Expression) -> None:
        """设置二元运算符的右操作数。

        Args:
            expr: 右操作数表达式。
        """
        self._set_expr(1, expr)


def _dedup_overridden_methods(methods: list[MethodName]) -> list[MethodName]:
    """在同名方法候选中去掉"同一条虚方法被继承下来的副本"（最派生者胜）。

    子类覆写父类方法后，方法表里会同时留下父类副本与子类自己的定义（两者
    键里的接收者不同，见ClassName的方法表与继承复制阶段的去重）；调用路径
    按实参类型精确匹配自然选中子类的那条，而"类名上的方法取值"（`Over.sm`，
    见AttrOp._method_value）没有实参可比，此前把同一条方法的两个副本报成
    "multiple overloads"——候选表里同一个签名出现两次，用户无从选择
    （见.ai_changes/0.1/45二.9的探索发现m10）。判据与继承复制时的去重逐条相同：
    名字相同（进入本函数前已同名）且**非接收者形参表相同**的两个候选是同一条
    虚方法，保留接收者最派生的那条；接收者互不派生（真重载、接口方法）时
    都保留，仍按候选多于一个报出歧义。静态方法没有接收者，同名同形参表的
    条目在方法表里本就是同一个键（后写者覆盖），不会走到这里。

    :param methods: 同名方法候选（取自类的方法表）。
    :return: 去重后的候选表（不改动入参）。
    """
    deduped: list[MethodName] = []
    for method in methods:
        shadowed: bool = False
        for existing in list(deduped):
            if method.is_static or existing.is_static:
                continue
            if method.type.args[1:] != existing.type.args[1:]:
                continue
            if symbol_module._class_receiver_derives_from(
                    method.type.args[0], existing.type.args[0]):
                deduped.remove(existing)
            elif symbol_module._class_receiver_derives_from(
                    existing.type.args[0], method.type.args[0]):
                shadowed = True
                break
        if not shadowed:
            deduped.append(method)
    return deduped


def _first_unexpanded_shell(t: TypeName) -> Optional[ClassName]:
    """找出类型里第一个"未展开的泛型实例壳"（见symbol.GenericTable.get_cls_instance）。

    静态成员的类型可以提到自嵌套泛型族更深一层的实例（如`static public
    Box::<Box::<Box::<Box::<Box::<T>>>>>[] deeps = [];`）：上限之内的层正常
    展开、C定义随之生成；超过上限的更深层只是壳（见MAX_SELF_NESTING_DEPTH），
    数组类型与静态存储都不会生成。此时读取该静态成员会生成对不存在符号的引用、
    在C阶段报一串use of undeclared identifier（见.ai_changes/0.1/242五）。此处按壳
    报出与"成员查找落在壳上"同一口径的定向错误（见
    symbol.UninstantiatedGenericInstanceException）：源码里显式写出该类型
    （例如声明一个它的变量）即可展开，读取随之可用（实测如此）。
    """
    if isinstance(t, ArrayTypeName):
        # 数组/元组/函数类型是ClassName的子类，必须先分流：否则下面的"类实例"
        # 分支会把数组本身的实参表（空）当成全部内容，元素里的壳永远查不到
        return _first_unexpanded_shell(t.element_type)
    if isinstance(t, TupleTypeName):
        for x in t.types:
            found: Optional[ClassName] = _first_unexpanded_shell(x)
            if found is not None:
                return found
        return None
    if isinstance(t, FunctionTypeName):
        for x in list(t.args) + list(t.returns):
            found = _first_unexpanded_shell(x)
            if found is not None:
                return found
        return None
    if isinstance(t, ClassName):
        if t.is_unexpanded_shell:
            return t
        for arg in t._generic_actual_args:
            found = _first_unexpanded_shell(arg)
            if found is not None:
                return found
        return None
    return None


def _strip_brackets_operand(operand: Optional["Expression"]) -> Optional["Expression"]:
    """剥掉操作数外层的括号节点（括号透明，见.ai_changes/0.1/263五·D16）。"""
    brackets_type = globals().get("BracketsOp")
    while brackets_type is not None and operand is not None and isinstance(operand, brackets_type):
        operand = operand.inner_expression
    return operand


def _empty_literal_tree_shape(operand: Optional["Expression"]) -> Optional[tuple]:
    """返回数组字面量的"空字面量树"形状；不是空字面量树时返回None。

    空字面量树（没有任何元素值）的形状即每层的元素个数：`[]`为`()`，
    `[[], []]`为`((), ())`，`[[[]]]`为`(((),),)`。用于两侧都是空字面量树时
    的值相等折叠：不同形状（长度/嵌套结构不同）的数组必然不相等，同形状必然
    相等（与CPython的`[] == [[], []]`为False、`[[], []] == [[], []]`为True
    一致）。括号节点透明（见.ai_changes/0.1/264五·D19）。
    """
    expr = _strip_brackets_operand(operand)
    if not isinstance(expr, ArrayRef):
        return None
    shapes: list[tuple] = []
    for value in expr._values:
        shape: Optional[tuple] = _empty_literal_tree_shape(value)
        if shape is None:
            return None
        shapes.append(shape)
    return tuple(shapes)


def _both_empty_literal_trees(operands: list[Optional["Expression"]]) -> bool:
    """判断两个操作数是否都是空字面量树（形状可以不同，见_empty_literal_tree_shape）。"""
    if len(operands) < 2:
        return False
    return _empty_literal_tree_shape(operands[0]) is not None \
        and _empty_literal_tree_shape(operands[1]) is not None


# 空数组字面量上"结果/形参依赖元素类型"的数组方法（见.ai_changes/0.1/264二.4）：
# length/toString/值相等之外的方法仍要求上下文给出元素类型，调用点保持既有
# 的"Element type not specified"报错。长度与toString另行折叠（见CallOp.optimize），
# 值相等由BinaryMathOp.optimize按两侧字面量折叠。
_EMPTY_ARRAY_ELEMENT_DEPENDENT_METHODS: frozenset[str] = frozenset({
    "append", "insert", "concat", "__getitem__", "__setitem__", "__del__"})


class AttrOp(Expression):
    """属性访问 / 方法调用运算符。

    表示 obj.attr 或 obj.method(...) 形式的操作。既可以访问属性（property），
    也可以查找并调用方法。属性名在内部以 "$" 前缀存储以区分属性和方法。
    如果父节点是 CallOp，会自动推断方法的参数类型信息。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table)
        self._attr: Optional[str] = None
        self._caller: Optional[Expression] = None
        self._is_static: bool = False
        self._arg_types: Optional[list[str]] = None
        self._kwarg_types: Optional[dict[str, str]] = None
        self._arg_type_objs: Optional[list[TypeName]] = None
        # 关键字实参的类型对象：与_kwarg_types（类型名）对应，供方法查找与报错
        # 文本使用源码形式（见.ai_changes/0.1/203二.5）
        self._kwarg_type_objs: Optional[dict[str, TypeName]] = None
        self._inline_mapping: dict[str, str] = {}
        # 泛型方法调用中尚未确定的类型实参：为(裸方法名, 类型实参)时，
        # 本表达式的目标方法要等实例化后按具体类型重新解析
        # （见SymbolTable.get_generic_method_instance与.ai_changes/0.1/210二.12）
        self._generic_method_info: Optional[tuple[str, tuple[TypeName, ...]]] = None
        # 方法取值（`C.sm`未绑定、`c.sm`绑定，见.ai_changes/0.1/45二.9与46二.2(a)）：
        # 解析出的函数值封装（两种接收者都是BoundMethodValue）与"已解析"标记
        # （解析结果含None，故标记与值分开记）
        self._method_value_expr: Optional[Expression] = None
        self._method_value_resolved: bool = False
        # 重载方法取值待按声明类型选定时的候选缓存（见.ai_changes/0.1/46二.2(b)）：
        # 为(接收者类型, 覆写去重后的候选表)，未处于待选定状态时为None
        self._method_value_deferred_to: Optional[tuple[ClassName, list[MethodName]]] = None

    def as_async(self) -> "Expression":
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        return self

    def as_inline(self, inline_mapping: dict[str, str]) -> "Expression":
        new_expr: AttrOp = copy(self)
        new_expr._caller = self._caller.as_inline(inline_mapping)
        new_expr._inline_mapping.update(self._caller.inline_mapping)
        return new_expr

    @property
    def attribute_name(self) -> Optional[str]:
        """获取本属性访问在源码里的名字（未解析时为None）。

        `_attr`按内部约定区分属性与方法（属性名前缀`$`、方法名不带），报错文本
        要的是用户书写的写法，故去掉该前缀（见.ai_changes/0.1/229二.1）。
        """
        if self._attr is None:
            return None
        for prefix in ("$", "."):
            if self._attr.startswith(prefix):
                return self._attr[len(prefix):]
        return self._attr

    def as_method(self) -> MethodName:
        """将当前属性访问表达式作为方法名返回。

        在符号表中查找调用者类型的对应方法。

        Returns:
            匹配的 MethodName。

        Raises:
            CompilerException: 参数类型未知时抛出。
        """
        # noinspection PyTypeChecker
        caller_type: ClassName = self._caller.return_type
        if self._arg_types is None:
            raise CompilerException("Unknown method types.", self._src_info)
        return self._symbol_table.find_method(
            self._src_info,
            caller_type.name,
            self._attr,
            self._arg_types,
            self._kwarg_types
        )

    def _method_candidates(self) -> Optional[tuple[ClassName, list[MethodName]]]:
        """获取本成员访问的"方法取值"候选（接收者类型, 候选方法表）；不适用时None。

        适用条件：本表达式已结束、不是某次调用的被调方（调用由CallOp分派）、
        接收者的类型是类、成员名不命中属性表（属性优先，静态属性也在此列）、
        且类上确有同名方法。候选按覆写链去重（见_dedup_overridden_methods）：
        `Over extends Base`覆写sm后表里同时有Base.sm与Over.sm，两者是同一条
        虚方法，此前被报成"multiple overloads"且候选重复。

        本方法只做"是不是方法取值"的判定、不做任何报错（重载未选定时的定向
        文案见_method_value_or_error）。
        """
        if not self.is_finished:
            return None
        if self._parent_item is None:
            # 尚未接入语法树的自由表达式（编译器合成的释放调用，见definition.
            # _member_release_texts与statement.BlockStmt._release_variable）不是
            # 方法取值：这些AttrOp在call_op.set_func读取返回类型时还无人认领
            # （set_func末尾才bind_parent），而按名查类会命中同类名的私有
            # `__del__`（如string），当作方法取值会误报访问权限。用户写下的
            # 成员访问一律挂在语句/表达式下（见compiler_vm._make的bind_parent），
            # 不受影响
            return None
        if isinstance(self._parent_item, CallOp) and self._parent_item.is_callee(self):
            return None
        caller_type: Optional[TypeName] = self._caller.return_type
        if not isinstance(caller_type, ClassName):
            return None
        if self._attr in caller_type.properties:
            return None
        methods: list[MethodName] = [method for (m_name, _), method in caller_type.methods.items()
                                     if m_name == self._attr]
        if len(methods) == 0:
            return None
        if len(methods) > 1:
            methods = _dedup_overridden_methods(methods)
        return caller_type, methods

    @property
    def method_value_is_deferred(self) -> bool:
        """获取本访问是否"是方法取值但重载尚未选定"（见resolve_method_value_by_declared_type）。"""
        return self._method_value_deferred_to is not None and not self._method_value_resolved

    def _method_value(self) -> Optional[Expression]:
        """解析方法取值（`C.sm`未绑定、`c.sm`绑定，见.ai_changes/0.1/45二.9、46二.2(a)）。

        成员名在接收者类上是**方法**、且本表达式不是某次调用的被调方时，值即该
        方法的函数值（BoundMethodValue：按Function结构体封装，与具名函数当值用
        同一形状）：

        - 接收者是**类名**（`C.sm`）：未绑定，接收者是函数类型的第一个形参
          （`(C, int32) -> (int32)`），调用写作`f(c, 1)`；静态方法没有接收者；
        - 接收者是**实例**（`c.sm`）：绑定，类型为方法类型去掉接收者
          （`(int32) -> (int32)`），调用写作`f(1)`；值持有接收者的一个引用；
        - 两者都按接收者的**实际类型**动态分派（见BoundMethodValue的说明）。

        重载方法（同名多个声明）在选定重载前没有值：本方法返回None并记下候选
        （见method_value_is_deferred），由目标类型已知的时机按声明类型选定
        （见resolve_method_value_by_declared_type）；一直选不出则由取用点报出
        候选表（见_method_value_or_error）。

        不适用时返回None（调用方按原先的路径处理）：属性的读取、方法调用的被调
        方、成员名不是方法等。

        方法存在但取不了值时（抽象方法没有实现、泛型未实例化、访问权限不足、
        重载选不出）报出定向文案——原先这些情形一律报"can not be used as an
        attribute: call it with parentheses"，用户看不出"当值用"错在哪里。
        """
        if self._method_value_resolved:
            return self._method_value_expr
        candidates: Optional[tuple[ClassName, list[MethodName]]] = self._method_candidates()
        if candidates is None:
            self._method_value_resolved = True
            return None
        caller_type, methods = candidates
        if len(methods) > 1:
            # 重载未选定：值待按声明类型选定（见resolve_method_value_by_declared_type）。
            # 不置"已解析"标记——选定之后本方法要能给出值
            self._method_value_deferred_to = (caller_type, methods)
            return None
        method: MethodName = methods[0]
        self._method_value_expr = self._build_method_value(method, caller_type)
        self._method_value_resolved = True
        return self._method_value_expr

    def _method_value_or_error(self) -> Optional[Expression]:
        """取方法值；重载未选定时报出候选（见.ai_changes/0.1/46二.2(b)）。

        值的取用点（text/front_text/return_type…）用本方法而不是_method_value：
        声明与赋值位置由语句在目标类型已知时选定（见statement.
        _resolve_deferred_value_overloads）、实参位置由被调方的形参类型选定
        （见resolve_deferred_arg_overloads）——都没解出就是**真的**歧义
        （`auto s = C.pick;`、`int32 x = C.pick;`），报出候选表与"写出显式
        函数类型"的写法（与具名重载名的同款文案，见DeferredOverloadRef._value）。
        """
        value: Optional[Expression] = self._method_value()
        if value is not None:
            return value
        if self.method_value_is_deferred:
            self._report_ambiguous_method_value()
        return None

    def _report_ambiguous_method_value(self) -> None:
        """报出"重载方法未选定不能当值用"（候选表与"Ambiguous method call"同一形状）。"""
        caller_type, methods = self._method_value_deferred_to
        caller_text: str = symbol_module.display_type_name(caller_type, self._symbol_table)
        candidates: str = ", ".join(
            f"{m.bare_name}({', '.join(symbol_module.display_type_name(t, self._symbol_table) for t in (m.type.args if m.is_static else m.type.args[1:]))})"
            for m in methods)
        raise CompilerException(
            f"Method {caller_text}.{self._attr} has multiple overloads: it can not be used "
            f"as a value before choosing one (write the explicit function type to choose, "
            f"e.g. in a declaration or an assignment to a function-typed target; "
            f"candidates: {candidates}).",
            self._src_info)

    def _is_bound_method(self, method: MethodName) -> bool:
        """获取候选方法在当前位置是否绑定接收者（实例接收者上的非静态方法）。"""
        return not method.is_static and not isinstance(self._caller, TypeRef)

    def _method_value_type(self, method: MethodName) -> TypeName:
        """获取候选方法作值时的类型（绑定值去掉接收者，见.ai_changes/0.1/46二.2(a)）。"""
        if not self._is_bound_method(method):
            return method.type
        t: FunctionTypeName = method.type
        args: list[TypeName] = list(t.args[1:])
        returns: list[TypeName] = list(t.returns)
        if isinstance(t, AsyncFuncTypeName):
            return AsyncFuncTypeName(self._src_info, args, returns, None)
        return FunctionTypeName(self._src_info, args, returns)

    def _method_value_slot(self, method: MethodName, caller_type: ClassName) -> Optional[int]:
        """获取方法作值时的动态分派槽位（不按虚分派或接收者类型上没有该槽位时None）。

        与BoundMethodValue._virtual_slot同一判据：方法参与虚分派且接收者的**静态
        类型**（含接口）上确有该槽位时，包装体按接收者的实际类型从槽位取实现。
        抽象方法据此判断"有没有实现可取"（见_build_method_value）：槽位存在就
        意味着任何实例（必是某个实现了它的具体类）都能给出实现。
        """
        if not method.is_virtual:
            return None
        return caller_type.virtual_slot_index(method.virtual_identity)

    def _build_method_value(self, method: MethodName, caller_type: ClassName) -> Expression:
        """建立方法取值表达式（见_method_value的说明）。"""
        caller_text: str = symbol_module.display_type_name(caller_type, self._symbol_table)
        is_bound: bool = self._is_bound_method(method)
        if method.is_abstract and self._method_value_slot(method, caller_type) is None:
            # 抽象方法（接口的抽象方法、抽象类里声明为abstract的方法）本身没有
            # 实现，但取值处按**接收者的实际类型**分派时取的是虚表/接口槽位里的
            # 实现——`i.m`（绑定）与`I.m`（未绑定）都走这条动态路径，实例必然是
            # 某个实现了它的具体类（见.ai_changes/0.1/47二.5的答复"尽可能支持"）。
            # 只有拿不到槽位时才真是"没有实现可取"（该类继承链上不存在该槽位，
            # 如接口方法在未实现它的静态类型上）：维持原拒绝。
            raise CompilerException(
                f"Abstract method {caller_text}.{self._attr} can not be used as a value: "
                f"it has no implementation.", self._src_info)
        if not type_is_fully_concrete(method.type):
            # 泛型方法（`fn sm::<T>`）或泛型类模板上的方法（`Box.sm`，类型里的T
            # 未确定）：函数值无从在未实例化的类型上生成
            raise CompilerException(
                f"Method {caller_text}.{self._attr} is generic: it can not be used as a value "
                f"before instantiation (instantiate the type first, e.g. through the class "
                f"instance, or wrap the call in a function).", self._src_info)
        self._check_modifier(method.modifier, caller_type)
        return BoundMethodValue(self._src_info, self._symbol_table, self._caller,
                                method, caller_type, is_bound)

    def match_method_value_by_declared_type(
            self, declared: Optional[TypeName]) -> Optional[tuple[MethodName, bool]]:
        """按声明的函数类型从候选重载中选出唯一相符的一个（不落定；选不出时None）。

        判据与具名重载名按声明类型选定同款（见DeferredOverloadRef.match_declared_type）：
        声明的类型必须是完全具体的函数类型，候选的**值类型**（实例接收者上是去掉
        接收者的绑定类型，见_method_value_type）须能赋给声明的类型。异步与同步按
        类型区分（AsyncFuncTypeName.convertible_to不比较这一项，故在此显式要求同类）。
        """
        if self._method_value_deferred_to is None:
            return None
        if not isinstance(declared, FunctionTypeName) or not type_is_fully_concrete(declared):
            return None
        _, methods = self._method_value_deferred_to
        matched: list[tuple[MethodName, bool]] = []
        for method in methods:
            value_type: TypeName = self._method_value_type(method)
            if isinstance(value_type, AsyncFuncTypeName) != isinstance(declared, AsyncFuncTypeName):
                continue
            if not value_type.convertible_to(declared, self._symbol_table.symbols):
                continue
            matched.append((method, self._is_bound_method(method)))
        return matched[0] if len(matched) == 1 else None

    def select_method_value(self, method: MethodName) -> None:
        """按已选定的候选方法落定方法取值（见match_method_value_by_declared_type）。"""
        assert self._method_value_deferred_to is not None
        caller_type, _ = self._method_value_deferred_to
        self._method_value_expr = self._build_method_value(method, caller_type)
        self._method_value_resolved = True

    def resolve_method_value_by_declared_type(self, declared: Optional[TypeName]) -> bool:
        """按声明类型选定重载方法取值（见.ai_changes/0.1/46二.2(b)）。

        声明/赋值位置的解析入口（见statement._resolve_deferred_value_overloads）：
        目标声明的类型即选择依据。返回是否已经有了值（单候选的方法取值本就已
        就绪；重载按声明的函数类型选出唯一相符者）。
        """
        candidates: Optional[tuple[ClassName, list[MethodName]]] = self._method_candidates()
        if candidates is None:
            return False
        if len(candidates[1]) == 1:
            return self._method_value() is not None
        if not self.method_value_is_deferred:
            # 候选尚未记下（值还没被别处取用过，如更新式的成员槽位）：先记下
            # 再按类型选定
            if self._method_value() is not None:
                return True
            if not self.method_value_is_deferred:
                return False
        matched: Optional[tuple[MethodName, bool]] = \
            self.match_method_value_by_declared_type(declared)
        if matched is not None:
            self.select_method_value(matched[0])
            return True
        return False

    def resolve_method_value_by_arg_types(self, hint_types: list[TypeName]) -> None:
        """按候选形参类型选定重载方法取值（实参位置，见.ai_changes/0.1/46二.2(b)）。

        与声明/赋值位置（见resolve_method_value_by_declared_type）同一判据，
        只是选择依据由**一个**目标类型换成被调方在第i个实参处声明的**一组**
        候选形参类型（各同名重载给出的类型，见resolve_deferred_arg_overloads）：
        去重后逐个尝试，恰好解出同一个候选才算成功；解出不同候选（如两处
        形参分别只要pick的一个重载）与全都解不出都保持未定，由取用点报出
        候选表——与具名重载名实参位置的规则一致。
        """
        candidates: Optional[tuple[ClassName, list[MethodName]]] = self._method_candidates()
        if candidates is None or len(candidates[1]) <= 1:
            return
        if self._method_value_expr is not None:
            return
        if not self.method_value_is_deferred:
            # 候选尚未记下（本次是第一个触碰值的时机）：先记下再选定
            if self._method_value() is not None:
                return
            if not self.method_value_is_deferred:
                return
        distinct: list[TypeName] = []
        for t in hint_types:
            if all(t.name != u.name for u in distinct):
                distinct.append(t)
        matches: list[tuple[MethodName, bool]] = []
        for t in distinct:
            matched: Optional[tuple[MethodName, bool]] = self.match_method_value_by_declared_type(t)
            if matched is not None and all(matched[0].name != m.name for m, _ in matches):
                matches.append(matched)
        if len(matches) == 1:
            self.select_method_value(matches[0][0])

    def resolved_method_value(self) -> Optional[tuple[MethodName, bool]]:
        """获取已解析的方法值与绑定形态（不是方法取值时None）。

        供语句在解析后登记"该变量当前持有方法值"（见record_method_value_vars
        与.ai_changes/0.1/46二.9的关键字实参检查）。
        """
        value: Optional[Expression] = self._method_value_expr
        if not isinstance(value, BoundMethodValue):
            return None
        return value.method, value.is_bound

    @property
    def attr(self) -> str:
        """获取属性名（内部以 "$" 前缀存储）。"""
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        return self._attr

    def bind_parent(self, parent_item: "CompilingItem") -> None:
        super().bind_parent(parent_item)
        self._set_expected_type()

    @property
    def caller(self) -> Expression:
        """获取调用者表达式（即 `obj.attr` 中的 `obj`）。"""
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        return self._caller

    def check_tail_recursive(self, func_name: str) -> "Expression":
        return self

    def find_method(self, arg_type_list: list[str], kwarg_type_dict: dict[str, str]) -> MethodName:
        """查找匹配的方法。"""
        caller_type = self._caller.return_type
        if not isinstance(caller_type, ClassName):
            raise CompilerException("Variable to get attribute is not a class type", self._src_info)
        name = self._attr
        # 空数组字面量上依赖元素类型的方法：保持既有的定向报错（见
        # _EMPTY_ARRAY_ELEMENT_DEPENDENT_METHODS与.ai_changes/0.1/264二.4）。
        # 放在方法查找之前：接收者转换已放行空数组（EmptyArrayTypeName.
        # convertible_to），这些方法的实参类型（元素类型占位"empty"）与任何
        # 实际实参都对不上，落到后面只会报出含内部名`_$$array`的"Method not
        # found"，看不出真正原因是元素类型未知。
        if isinstance(self._caller.return_type, EmptyArrayTypeName) \
                and name in _EMPTY_ARRAY_ELEMENT_DEPENDENT_METHODS:
            # 统一文案（见EMPTY_ARRAY_NO_ELEMENT_TYPE_MESSAGE与.ai_changes/0.1/266
            # 二.4）：位置取空字面量自身（接收者），不再是裸的内部口径。
            raise CompilerException(symbol_module.EMPTY_ARRAY_NO_ELEMENT_TYPE_MESSAGE,
                                    self._caller.return_type.src_info)
        args = [self._symbol_table.clean_namespace(t.replace("$", ".")) for t in arg_type_list]
        cls_methods = caller_type.methods
        if self._arg_type_objs is not None and len(self._arg_type_objs) == len(args):
            # 使用调用方提供的类型对象（组合类型如数组的C名称无法直接查表）
            static_arg_types = self._arg_type_objs
        else:
            static_arg_types = list(map(lambda tn: self._symbol_table[tn, None], args))
        # 先尝试静态方法（直接查找类的方法表，覆盖内置类、元组、数组等）。
        # 带**关键字实参**时不走这条快速路径（见267五·E3）：它只按位置实参的
        # **个数**匹配，`c.pick(1, y = 5)`会把"位置实参个数相符、但没有关键字
        # 形参y"的`pick(int32 x)`选出来，随后在关键字名校验处报
        # `Function pick has no argument named y.`——而带两个形参的
        # `pick(int32 x, int32 y)`明明存在（自由函数的同名重载正常，因为它没有
        # 这条快速路径）。关键字实参参与重载选择时交给下面的符号表find_methods
        # （它按名字与类型过滤关键字实参）。
        matches: list[MethodName] = []
        quick_candidates = cls_methods.items() if len(kwarg_type_dict) == 0 else []
        for (m_name, m_types), method in quick_candidates:
            if m_name != name or not method.is_static:
                continue
            if len(m_types) == len(static_arg_types):
                if all(static_arg_types[i].convertible_to(m_types[i], self._symbol_table.symbols) for i in range(len(m_types))):
                    matches.append(method)
        # 再尝试动态方法（首参为调用者自身）
        dynamic_arg_types = [caller_type] + static_arg_types
        for (m_name, m_types), method in quick_candidates:
            if m_name != name or method.is_static:
                continue
            if len(m_types) == len(dynamic_arg_types):
                if all(dynamic_arg_types[i].convertible_to(m_types[i], self._symbol_table.symbols) for i in range(len(m_types))):
                    matches.append(method)
        if len(matches) == 1:
            method = matches[0]
            self._check_modifier(method.modifier, caller_type)
            return method
        if len(matches) > 1:
            # 子类重写的方法优先于继承的抽象方法；自身定义的方法优先于继承的方法
            concrete = list(filter(lambda m: not m.is_abstract, matches))
            if len(concrete) == 1:
                self._check_modifier(concrete[0].modifier, caller_type)
                return concrete[0]
            if len(concrete) > 1:
                own = list(filter(lambda m: m.cls.name == caller_type.name, concrete))
                if len(own) == 1:
                    self._check_modifier(own[0].modifier, caller_type)
                    return own[0]
                # 重载方法优先按总参数个数精确匹配（调用者自身占一个形参位置；
                # 静态方法的形参表不含调用者，故按静态实参表比较个数，见.ai_changes/0.1/204五）
                exact = list(filter(
                    lambda m: len(m.type.args) == (len(static_arg_types) if m.is_static
                                                   else len(dynamic_arg_types)), concrete))
                if len(exact) == 1:
                    self._check_modifier(exact[0].modifier, caller_type)
                    return exact[0]
                # 再按形参类型精确匹配（见.ai_changes/0.1/204五）。请求**含接收者**
                # （dynamic_arg_types的首元素是调用者自身），故显式has_receiver=True
                # （见_exact_args_match与.ai_changes/0.1/238五）
                typed = SymbolTable._prefer_exact_types(exact, tuple(dynamic_arg_types),
                                                        has_receiver=True)
                if len(typed) == 1:
                    self._check_modifier(typed[0].modifier, caller_type)
                    return typed[0]
                raise CompilerException(
                    SymbolTable._ambiguous_method_message(
                        symbol_module.display_type_name(caller_type, self._symbol_table), self._attr,
                        tuple(static_arg_types), typed,
                        # 符号表必须传：不传则类型名退回限定名（`viola.lang.int32`、
                        # `main.P`），与同一条消息里的类名（短名）不一致
                        # （见.ai_changes/0.1/229五.3）
                        symbol_table=self._symbol_table),
                    self._src_info
                )
        # 符号表回退（跨模块方法等）
        kwarg_type_dict = {k: self._symbol_table.clean_namespace(v.replace("$", ".")) for k, v in kwarg_type_dict.items()}
        # 数组类型使用元素类型[]形式查找（C名称如viola$lang$int$$array无法按名称解析）
        dynamic_arg_type_list: list[str] = [SymbolTable._type_lookup_name(caller_type)] + args
        cls_lookup_name: str = SymbolTable._type_lookup_name(caller_type)
        # 实参的类型对象随类型名一并交给符号表：类型名是内部的写法（元组、数组的
        # 类型名按名查表会失败或报出含内部名称的错），而调用点本可以给出源码形式
        # （见.ai_changes/0.1/203二.5）
        static_arg_type_objs: Optional[list[TypeName]] = self._arg_type_objs \
            if (self._arg_type_objs is not None and len(self._arg_type_objs) == len(args)) else None
        dynamic_arg_type_objs: Optional[list[TypeName]] = \
            ([caller_type] + list(static_arg_type_objs)) if static_arg_type_objs is not None else None
        dynamic_methods: list[MethodName] = self._symbol_table.find_methods(
            cls_lookup_name, self._attr, dynamic_arg_type_list, kwarg_type_dict,
            dynamic_arg_type_objs, self._kwarg_type_objs, has_receiver=True
        )
        static_methods: list[MethodName] = self._symbol_table.find_methods(
            cls_lookup_name, self._attr, args, kwarg_type_dict, static_arg_type_objs,
            self._kwarg_type_objs, has_receiver=False
        )
        if len(dynamic_methods) == 1:
            self._check_modifier(dynamic_methods[0].modifier, caller_type)
            return dynamic_methods[0]
        if len(dynamic_methods) == 0 and len(static_methods) == 1:
            self._check_modifier(static_methods[0].modifier, caller_type)
            return static_methods[0]
        if len(dynamic_methods) > 1 or len(static_methods) > 1:
            # 类型名按用户视角的源码写法给出（见symbol.display_type_name与
            # .ai_changes/0.1/217二.9）：原先取source_name，内置类型因此显示成
            # viola.lang.int32、本模块的类显示成main.Holder，用户看不出这就是
            # 自己写的int32/Holder。本文件其余用户可见的类型名同样如此处理。
            # 候选表与同文件另一条歧义报错（_ambiguous_method_message）同款：
            # 只说"歧义"而不列候选，用户无从改写（见.ai_changes/0.1/243五·5，
            # 探针agExpl243B/x06a）
            ambiguous: list[MethodName] = dynamic_methods if len(dynamic_methods) > 1 \
                else static_methods
            raise CompilerException(
                SymbolTable._ambiguous_method_message(
                    symbol_module.display_type_name(caller_type, self._symbol_table), self._attr,
                    tuple(static_arg_type_objs) if static_arg_type_objs is not None
                    else tuple(self._arg_type_objs or []),
                    ambiguous, symbol_table=self._symbol_table),
                self._src_info
            )
        # 同名泛型方法存在却未给出类型实参：无法确定要实例化到哪个具体类型上，
        # 故按形参表的查找必然落空（泛型方法的模板不参与该匹配，见
        # SymbolTable.find_methods）。此处给出与泛型函数一致的提示
        # （见.ai_changes/0.1/210二.12）：文本按手册"泛型函数与泛型方法"一节
        # 统一为"is generic: explicit type arguments are required"一句
        # （见.ai_changes/0.1/204五）
        for template in caller_type.generic_methods:
            if template.bare_name == self._attr:
                raise CompilerException(
                    f"Method {self._attr} is generic: explicit type arguments are required "
                    f"(write {self._attr}::<T>(...)).", self._src_info)
        # 缺构造函数的专门文案（见.ai_changes/0.1/237二.3）：有实例成员、又没写
        # `__new__`的类不补默认构造函数（见手册"类"一节与symbol.class_has_
        # instance_members_without_constructor），构造调用原先只报
        # `Method not found: E.__new__()`——既没提"缺构造方法"、也没给可用写法。
        # 仅在断点恰是`__new__`、接收者是类（本方法开头已判）、该类有实例成员
        # 且完全没有`__new__`时给出；有`__new__`但实参不匹配等情形保持原报错。
        if self._attr == "__new__" and \
                symbol_module.class_has_instance_members_without_constructor(caller_type):
            class_text: str = symbol_module.display_type_name(caller_type, self._symbol_table)
            raise CompilerException(
                f"Class {class_text} has instance members but no constructor: "
                f"add 'public sq __new__() -> (this) {{...}}'", self._src_info)
        # 关键字名在任何同名重载的形参表里都不存在时给出定向文案（见.ai_changes/0.1/
        # 238五）：关键字名的检查原先只在**函数**调用点做（见_check_kwarg_names），
        # 方法调用写错关键字名会让所有候选被关键字过滤剔除、落到下面那句
        # `Method not found: C.scale(int32)`——报文里既没有那个关键字名，也看不出
        # 方法本身存在，用户以为是方法/重载不存在。文本与函数路径同一句式
        # （`Function scale has no argument named nope.`）；只在"同名方法确实存在、
        # 且没有一个声明该关键字名"时给出，实参类型不符等情形保持原报错。
        if len(kwarg_type_dict) > 0:
            candidates: list[MethodName] = [
                m for (n, _), m in caller_type.methods.items() if n == self._attr]
            for kwarg_name in kwarg_type_dict:
                if len(candidates) > 0 and all(kwarg_name not in m.arg_names for m in candidates):
                    raise CompilerException(
                        f"Method {symbol_module.display_type_name(caller_type, self._symbol_table)}."
                        f"{self._attr} has no argument named {kwarg_name}.",
                        self._src_info)
        # 关键字实参**类型**不符的定向文案（见.ai_changes/0.1/239/238.txt二.10的答复
        # "可以这么做"）：函数路径在解析成功后由validate逐参检查，给出
        # `Argument 2 (v) of scale: string cannot be converted to int32.`；方法侧
        # 的关键字类型过滤发生在**解析阶段**（find_methods把类型不符的候选整条
        # 剔除），调用点因此只剩`Method not found: C.scale(int32)`——看不出是哪个
        # 实参、什么类型不符。此处按候选重载逐个找"形参名能容纳全部关键字实参"
        # 的候选，报第一条转换失败（与函数路径同一句式、同一"实参->形参"判据）；
        # 没有这样的候选时保持原报错（方法确实不存在/位置实参不符）。
        # 参数序号按**源码书写的形参表**给出（非静态方法扣掉接收者_this，与
        # `C.scale(int32, int32)`的显示口径一致）。
        if len(self._kwarg_type_objs) > 0:
            for candidate in (m for (n, _), m in caller_type.methods.items() if n == self._attr):
                declared: dict[str, TypeName] = candidate.arg_types_dict
                if not all(k in declared for k in self._kwarg_type_objs):
                    continue
                param_names: list[str] = list(candidate.arg_names) if candidate.is_static \
                    else list(candidate.arg_names[1:])
                for kwarg_name, kwarg_type in self._kwarg_type_objs.items():
                    target: TypeName = declared[kwarg_name]
                    if not type_is_fully_concrete(target) or not type_is_fully_concrete(kwarg_type):
                        # 类型仍含泛型参数（模板体）：无从判定，留待实例化副本复查
                        continue
                    if not kwarg_type.convertible_to(target, self._symbol_table.symbols):
                        where: str = f"Argument {param_names.index(kwarg_name) + 1} ({kwarg_name})"
                        # 构造函数按用户书写的形式给出（`P(...)`，见.ai_changes/0.1/
                        # 237二.3的"缺构造函数"文案同一口径）：报内部名
                        # `P.__new__`会让用户对不上自己写的构造调用
                        callee_text: str = (
                            symbol_module.display_type_name(caller_type, self._symbol_table)
                            if candidate.bare_name == "__new__"
                            else symbol_module.display_function_name(candidate, self._symbol_table))
                        raise CompilerException(
                            f"{where} of {callee_text}: "
                            f"{symbol_module.display_type_name(kwarg_type, self._symbol_table)} "
                            f"cannot be converted to "
                            f"{symbol_module.display_type_name(target, self._symbol_table)}.",
                            self._src_info)
        # 方法位置实参是**没有元素类型的空数组字面量**（.ai_changes/0.1/266二.5）：
        # 方法本身存在、只是该实参的类型不符，但find_methods在实参转换处就把
        # 候选整条剔除了，调用点只剩`Method not found: P.take([])`——看不出
        # "空字面量需要一个元素类型"。自由函数同形给的是一句定向文案
        # （`Element type not specified: ... can not be converted to int32 ...`，
        # 见convert_array_argument）；这里按同样的"实参→形参"判据给同一句式。
        # 位置实参与关键字实参都要看（自由函数路径对两者都给这句文案）：候选
        # 必须存在、提供的实参个数与形参表一致（与find_methods的精确匹配同口径；
        # 带默认值的形状不在此列，保持原报错）。目标本身是数组时空字面量可转换
        # （能匹配就不会走到这里），跳过。
        if static_arg_type_objs is not None:
            kwarg_objs: dict[str, TypeName] = self._kwarg_type_objs or {}
            empty_positional: list[int] = [
                index for index, arg_type in enumerate(static_arg_type_objs)
                if isinstance(arg_type, EmptyArrayTypeName)]
            empty_kwargs: list[tuple[str, TypeName]] = [
                (key, arg_type) for key, arg_type in kwarg_objs.items()
                if isinstance(arg_type, EmptyArrayTypeName)]
            if len(empty_positional) > 0 or len(empty_kwargs) > 0:
                for (candidate_name, candidate_types), candidate in caller_type.methods.items():
                    if candidate_name != self._attr:
                        continue
                    # 实例方法的形参表首位是接收者（见MethodName.__init__）：
                    # 与调用点写出的实参对齐时扣掉
                    params: tuple[TypeName, ...] = candidate_types if candidate.is_static \
                        else candidate_types[1:]
                    source_names: list[str] = list(candidate.arg_names) if candidate.is_static \
                        else list(candidate.arg_names[1:])
                    if len(source_names) != len(params):
                        continue
                    provided: int = len(static_arg_type_objs) + len(kwarg_objs)
                    if provided > len(params):
                        continue
                    # 位置实参覆盖前若干个形参，关键字实参按名覆盖；两者重复指向
                    # 同一个形参的候选不在此报（由调用点的重复实参诊断负责）。
                    covered_indices: set[int] = set(range(len(static_arg_type_objs)))
                    duplicate_kwarg: bool = False
                    for key in kwarg_objs:
                        if key not in source_names:
                            duplicate_kwarg = True
                            break
                        index: int = source_names.index(key)
                        if index in covered_indices:
                            duplicate_kwarg = True
                            break
                        covered_indices.add(index)
                    if duplicate_kwarg:
                        continue
                    # 未覆盖的尾部形参必须都有默认值（带默认形参的方法同样能按
                    # 这个实参个数调用；见.ai_changes/0.1/266二.5与探针
                    # agAdv266/n_m_default）
                    if any(name not in candidate.default_params
                           for index, name in enumerate(source_names)
                           if index not in covered_indices):
                        continue
                    declared: dict[str, TypeName] = candidate.arg_types_dict
                    if not all(key in declared for key, _ in empty_kwargs):
                        continue
                    target_type: Optional[TypeName] = None
                    empty_source: Optional[TypeName] = None
                    if len(empty_positional) > 0:
                        target_type = params[empty_positional[0]]
                        empty_source = static_arg_type_objs[empty_positional[0]]
                    else:
                        target_type = declared[empty_kwargs[0][0]]
                        empty_source = empty_kwargs[0][1]
                    if target_type is None or empty_source is None \
                            or isinstance(target_type, ArrayTypeName) \
                            or not type_is_fully_concrete(target_type):
                        continue
                    raise CompilerException(
                        f"Element type not specified: the empty array literal can not be "
                        f"converted to "
                        f"{symbol_module.display_type_name(target_type, self._symbol_table)} "
                        f"(write the array type explicitly, e.g. `int32[] a = [];`).",
                        empty_source.src_info)
        raise CompilerException(
            f"Method not found: {symbol_module.display_type_name(caller_type, self._symbol_table)}.{self._attr}("
            f"{', '.join(self._arg_display_names(arg_type_list)
                         + self._kwarg_display_names(kwarg_type_dict))})",
            self._src_info
        )

    def _arg_display_names(self, arg_type_list: list[str]) -> list[str]:
        """获取实参类型在报错文本中的写法（源码形式，见.ai_changes/0.1/203二.5）。

        实参类型既可能是类型对象（调用方给出，见_arg_type_objs），也可能只有
        类型名字符串（来自前端命令，形如viola$lang$int32$$array）：前者按
        display_type_name给出源码形式；后者逐个按名解析出类型对象后再取源码形式
        （如viola$collections$Tuple$...解析为元组类型后给出"(int32, string)"），
        解析不了时退回把$还原为.的写法——至少不再出现编译器生成的分隔符。
        类型对象与类型名个数不符时不取用（两者应一一对应，见find_method）。
        """
        if self._arg_type_objs is not None and len(self._arg_type_objs) == len(arg_type_list):
            # 实参类型按用户视角的源码写法给出（见display_type_name）：元组成员原先
            # 按source_name给出，内置类型因此显示成viola.lang.int32
            # （见.ai_changes/0.1/217二.9）
            return [symbol_module.display_type_name(t, self._symbol_table)
                    for t in self._arg_type_objs]
        result: list[str] = []
        for name in arg_type_list:
            t: Optional[TypeName] = None
            try:
                t = self._symbol_table[name, None]
            except CompilerException:
                # 解析不了的名字（如空数组字面量尚未推断出元素的类型名）：
                # 退回把$还原为.的写法
                t = None
            result.append(symbol_module.display_type_name(t, self._symbol_table)
                          if isinstance(t, TypeName)
                          else self._symbol_table.clean_namespace(name))
        return result

    def _kwarg_display_names(self, kwarg_type_dict: dict[str, str]) -> list[str]:
        """获取关键字实参在报错文本中的写法（`nope = string`，见.ai_changes/0.1/44二.6）。

        调用带关键字实参、而方法名不存在时，原先的`Method not found: C.nosuch(int32)`
        只列位置实参，用户看不出"这次调用其实还写了关键字实参"；现在把关键字部分
        一并列出（用户草案的形状`C.nosuch(int32, nope = ...)`，类型按既有风格给出）。
        类型优先取自类型对象（源码形式，见_arg_display_names与display_type_name），
        只有类型名时按名解析、解析不了退回把$还原为.的写法。关键字名按调用点登记的
        写法给出（与既有"has no argument named"报错同一口径）。
        """
        names: list[str] = []
        for key, type_name in kwarg_type_dict.items():
            t: Optional[TypeName] = None
            if self._kwarg_type_objs is not None and key in self._kwarg_type_objs:
                t = self._kwarg_type_objs[key]
            else:
                try:
                    t = self._symbol_table[type_name, None]
                except CompilerException:
                    t = None
            type_text: str = symbol_module.display_type_name(t, self._symbol_table) \
                if isinstance(t, TypeName) else self._symbol_table.clean_namespace(type_name)
            names.append(f"{key} = {type_text}")
        return names

    def _check_modifier(self, modifier, caller_type: ClassName) -> None:
        """检查访问权限（public/protected/private，0.1起按模块语义）。

        public: 任何模块均可访问。
        protected: 只能被同一模块中的其他成员访问。
        private: 只能被自身（类自身）访问。
        """
        if modifier is None or modifier == Modifier.PUBLIC:
            return
        if isinstance(self._parent_item, CallOp) and getattr(self._parent_item, "_is_internal", False):
            # 编译器内部调用（自动释放等）不受访问权限限制
            return
        current_cls = self._symbol_table.current_cls
        if current_cls is not None and current_cls == caller_type:
            # 自身（类自身的代码访问自己的成员）
            return
        if modifier == Modifier.PRIVATE:
            # 报错文本用源码形式：泛型实例的raw_name是编译器生成的C名（如Pair__0），
            # 用户无法据其认出是哪个类（见.ai_changes/0.1/203二.5、217二.9）
            raise CompilerException(
                f"Can not access private member {self._attr} of "
                f"{symbol_module.display_type_name(caller_type, self._symbol_table)}.", self._src_info)
        # protected：仅同一模块可访问（模块以命名空间判定）。
        # 注意：不在任何类体内时（模块级函数/变量）同样按模块判定——
        # manual中"同一模块内的其他成员"包含模块级成员
        if list(caller_type.namespace) != self._symbol_table.namespace:
            raise CompilerException(
                f"Can not access protected member {self._attr} of "
                f"{symbol_module.display_type_name(caller_type, self._symbol_table)} "
                f"from another module.", self._src_info)

    def _join_text(self, *texts: Optional[str]) -> Optional[str]:
        """按行拼接各段文本（值为None或空的段落跳过；全空时None）。"""
        parts: list[str] = [t for t in texts if t is not None and t != ""]
        if len(parts) == 0:
            return None
        return "\n".join(parts)

    @property
    def front_text(self) -> Optional[str]:
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        method_value: Optional[Expression] = self._method_value_or_error()
        if method_value is not None:
            # 方法取值（`C.sm`/`c.sm`，见_method_value）：先输出接收者自身的
            # 前沿代码（绑定形态的接收者是被捕获的**值**，`make().sm`的调用
            # 就在这里求值——见BoundMethodValue.front_text），再是函数值封装
            # 的分配代码
            return self._join_text(self._caller.front_text, method_value.front_text)
        return self._caller.front_text

    @property
    def global_init_text(self) -> Optional[str]:
        method_value: Optional[Expression] = self._method_value_or_error()
        if method_value is not None:
            return self._join_text(self._caller.global_init_text, method_value.global_init_text)
        return self._caller.global_init_text

    @property
    def head_text(self) -> Optional[str]:
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        method_value: Optional[Expression] = self._method_value_or_error()
        if method_value is not None:
            # 函数值的包装临时变量声明（见_method_value）与接收者自身的声明
            return self._join_text(self._caller.head_text, method_value.head_text)
        return self._caller.head_text

    @property
    def inline_mapping(self) -> dict[str, str]:
        return self._inline_mapping

    def _recheck_deferred_member(self) -> None:
        """按实例化后的具体接收者类型复查成员名（见.ai_changes/0.1/223二.1）。

        模板上接收者类型待定时AttrOp.validate跳过（见其说明），这里补上：
        属性名不在具体类型的属性表里、也不是它的方法时，报与模板路径相同的
        错误。方法调用的接收者（`x.bump(1)`里的`.bump`）不走本方法——它的
        分派由CallOp按实参重做（见CallOp._resolve_deferred_callee）。
        """
        caller_type: Optional[TypeName] = self._caller.return_type
        if isinstance(caller_type, (DeferredTypeName, GenericArgument)):
            return
        if isinstance(self._parent_item, CallOp) and self._parent_item.is_callee(self):
            # 方法调用的接收者（`x.toString()`里的`.toString`）不是属性读取：
            # 它由CallOp重做分派时按实参检查
            return
        is_to_string: bool = self._attr == "toString" \
            and get_to_string_method(caller_type) is not None
        if isinstance(caller_type, EnumName):
            # 枚举项之外，`toString()`是合法的成员（解析到基于类型的转换，
            # 见.ai_changes/0.1/166/256五·D4）：泛型函数体里`T.toString()`以枚举
            # 实例化时原先在这里报"Unknown enum item"，而直接的
            # `Mode.Fast.toString()`可以编译
            if self._attr not in caller_type.properties and not is_to_string:
                raise CompilerException("Unknown enum item", self._src_info)
            return
        if not isinstance(caller_type, ClassName):
            # 基本类型上的成员访问：只有`toString()`（解析到string类的静态转换
            # 函数，见.ai_changes/0.1/166）是合法的
            if is_to_string:
                return
            raise CompilerException("Variable to get attribute is not a class type", self._src_info)
        if self._attr in caller_type.properties:
            return
        if caller_type.has_method(self._attr) or is_to_string:
            return
        raise CompilerException("Unknown attribute", self._src_info)

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Expression":
        new_expr: AttrOp = copy(self)
        deferred_template: bool = isinstance(self._caller.return_type, (DeferredTypeName, GenericArgument))
        new_expr._caller = self._caller.instantiation(type_args)
        if deferred_template:
            # 模板上接收者类型待定（见.ai_changes/0.1/223二.1）：实例化后按具体类型
            # 复查成员名（方法调用的接收者由CallOp重做分派时检查，这里只看
            # 属性名是否存在——见_recheck_deferred_member）
            new_expr._recheck_deferred_member()
        # _arg_types/_kwarg_types为类型名字符串列表：泛型参数名（如T/U）
        # 替换为具体类型名，供方法查找使用
        if new_expr._arg_types is not None:
            new_expr._arg_types = [
                next((t.name for ga, t in type_args.items() if name == ga.name), name)
                for name in new_expr._arg_types
            ]
        if new_expr._arg_type_objs is not None:
            new_expr._arg_type_objs = [t.instantiation(type_args) for t in new_expr._arg_type_objs]
        if new_expr._kwarg_types is not None:
            new_expr._kwarg_types = {
                k: next((t.name for ga, t in type_args.items() if name == ga.name), name)
                for k, name in new_expr._kwarg_types.items()
            }
        if new_expr._kwarg_type_objs is not None:
            new_expr._kwarg_type_objs = {
                k: t.instantiation(type_args) for k, t in new_expr._kwarg_type_objs.items()
            }
        if new_expr._generic_method_info is not None:
            # 泛型方法调用：接收者与类型实参至此才完全确定，按具体类型重新解析
            # （见SymbolTable.get_generic_method_instance）。接收者须先实例化：
            # 泛型类模板上的方法在实例化后位于该类的实例类上
            method_name, call_type_args = new_expr._generic_method_info
            concrete_args: tuple[TypeName, ...] = tuple(t.instantiation(type_args) for t in call_type_args)
            caller_type: Optional[TypeName] = new_expr._caller.return_type
            if isinstance(caller_type, ClassName):
                inst_method, _ = self._symbol_table.get_generic_method_instance(
                    caller_type, method_name, concrete_args)
                new_expr._attr = inst_method.self_name
        if new_expr._method_value_expr is not None:
            # 方法取值（`C.sm`/`c.sm`，见_method_value）：函数值封装同样实例化
            # （模板体内写出的实例类方法，如`Box::<T>.sm`之类；每个实例化副本
            # 生成独立的包装临时变量与包装入口）。绑定值的接收者要接到**实例化
            # 副本自己的**接收者表达式上（原对象持的是模板体里那一份）
            new_expr._method_value_expr = new_expr._method_value_expr.instantiation(type_args)
            if isinstance(new_expr._method_value_expr, BoundMethodValue):
                new_expr._method_value_expr.set_receiver(new_expr._caller)
        return new_expr

    @property
    def is_finished(self) -> bool:
        """检查属性名和调用者是否都已设置。"""
        return self._attr is not None and self._caller is not None

    def optimize(self) -> "Expression":
        self._caller = self._caller.optimize()
        return self

    @property
    def outer_text(self) -> Optional[str]:
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        method_value: Optional[Expression] = self._method_value_or_error()
        if method_value is not None:
            # 函数值的同步/异步包装入口定义（见_method_value）与接收者自身的
            # 函数体（接收者可能是带闭包的调用）
            return self._join_text(self._caller.outer_text, method_value.outer_text)
        return self._caller.outer_text

    @property
    def release_text(self) -> Optional[str]:
        method_value: Optional[Expression] = self._method_value_or_error()
        if method_value is not None:
            # 接收者自身的释放文本（如调用结果的临时量）与函数值包装体的释放
            return self._join_text(self._caller.release_text, method_value.release_text)
        return self._caller.release_text

    @property
    def return_type(self) -> Optional[TypeName]:
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        method_value: Optional[Expression] = self._method_value_or_error()
        if method_value is not None:
            # 方法取值（`C.sm`未绑定、`c.sm`绑定，见_method_value）：值的类型
            # 由取值表达式给出（未绑定时即方法自身的函数类型——非静态方法形参
            # 表首项是接收者`(C, int32) -> (int32)`；绑定时去掉接收者）
            return method_value.return_type
        caller_type: Optional[TypeName] = self._caller.return_type
        if isinstance(caller_type, (DeferredTypeName, GenericArgument)):
            # 接收者的类型待定（泛型体内的`x.field`、链式调用的`x.bump(1).field`，
            # 见.ai_changes/0.1/223二.1）：本成员访问的类型同样待定，实例化副本按
            # 具体类型重取（本对象的类型此时不参与任何检查——见validate的跳过）
            return DeferredTypeName(self._src_info)
        if not isinstance(caller_type, (ClassName, EnumName)):
            # 调用者不是类/枚举类型（基本类型等）：没有属性表，类型未知。
            # x.toString()这类按类型解析的调用由CallOp自行解析（见.ai_changes/0.1/166）
            return None
        if self._attr not in caller_type.properties:
            return None
        return caller_type.properties[self._attr].type

    def set_attr(self, attr: str) -> None:
        """设置属性名（内部自动添加 "$" 前缀以区分属性和方法）。

        Args:
            attr: 属性名（不含前缀）。
        """
        self._attr = attr

    def set_caller(self, caller: Expression) -> None:
        """设置调用者表达式。

        Args:
            caller: 调用者表达式（即 obj.attr 中的 obj）。
        """
        self._caller = caller

    def substitute(self, expr: dict[VariableName, "Expression"],
                   memo: Optional[dict[int, "Expression"]] = None) -> "Expression":
        memo, cached = _substitute_enter(memo, self)
        if cached is not None:
            return cached
        result = copy(self)
        memo[id(self)] = result
        result._caller = result._caller.substitute(expr, memo)
        if result._method_value_expr is not None:
            # 方法取值（见_method_value）：接收者可能被替换（内联、常量传播），
            # 封装体跟着重建——接收者在memo里与_caller取到同一份替换结果
            # （_caller先走substitute，故此处按同一memo取回）
            result._method_value_expr = result._method_value_expr.substitute(expr, memo)
        elif result._method_value_resolved:
            # 已判定"不是方法取值"：接收者替换后结论不变；此处按原样保留标记
            pass
        result._set_expected_type()
        return result

    @property
    def tail_recursive_mark(self) -> Optional[str]:
        return None

    @property
    def text(self) -> str:
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        method_value: Optional[Expression] = self._method_value_or_error()
        if method_value is not None:
            # 类名上的方法取值（`C.sm`）：值是封装的Function结构体临时变量
            return method_value.text
        # 方法调用形式（父节点为CallOp时由_set_expected_type设置参数类型；
        # 作为调用实参出现的AttrOp也可能被误绑定到外层CallOp，因此
        # 即使参数类型已设置，仍校验attr是否确为方法）
        caller_type: TypeName = self._caller.return_type
        if isinstance(caller_type, (ClassName, EnumName)) and \
                self._symbol_table.contains_method(caller_type.name, self._attr,
                                                   self._arg_types if self._arg_types is not None else [],
                                                   self._kwarg_types if self._kwarg_types is not None else {},
                                                   self._arg_type_objs, self._kwarg_type_objs):
            return f"{self._caller.text}${self._attr}"
        if isinstance(caller_type, ClassName) and self._attr in caller_type.properties and \
                caller_type.properties[self._attr].is_static:
            if caller_type.is_generic and not caller_type.is_generic_pseudo_instance \
                    and isinstance(self._caller, (TypeRef, ClassRef)):
                # 泛型**模板**名上的静态属性：模板本身没有C定义，静态存储按模板名
                # 只在有实例被实例化时输出（定义处还会用模板名），直接写GS.COUNT
                # 会把 `main$GS$COUNT` 漏到C阶段（use of undeclared identifier）。
                # 这里给出定向错误，要求写显式类型实参（见.ai_changes/0.1/247五·D11）。
                class_text: str = symbol_module.display_type_name(
                    caller_type, self._symbol_table)
                raise CompilerException(
                    f"Class {class_text} is generic: static member access requires explicit "
                    f"type arguments (write {class_text}::<T>.{self._attr}, for example "
                    f"{class_text}::<int32>.{self._attr}).", self._src_info)
            # 静态属性：通过类名直接引用（C标识符为类名$属性名）。
            # 名字取属性对象自己的C名，不由接收者的写法拼出：泛型实例（`G::<int>.s`）
            # 的接收者C名是实例名G__0，而静态属性按"全局唯一"的口径只有一份存储
            # （手册"static"一节），定义处输出的名字属于**模板**（main$G$s）——
            # 拼出来的G__0$s没有任何定义，C阶段报use of undeclared identifier
            # （见.ai_changes/0.1/219五）。非泛型类两者同形，行为不变。
            static_prop: VariableName = caller_type.properties[self._attr]
            # 类型的更深层是未展开的壳时（见_first_unexpanded_shell），该静态的C存储
            # 与数组类型都没生成：按壳报出定向错误，而不是把引用写到C里等C阶段报
            # use of undeclared identifier（见.ai_changes/0.1/242五）
            shell: Optional[ClassName] = _first_unexpanded_shell(static_prop.type)
            if shell is not None:
                raise symbol_module.UninstantiatedGenericInstanceException(
                    shell.source_name, self._src_info)
            return static_prop.name
        if isinstance(caller_type, EnumName) and self._attr in caller_type.properties:
            # 枚举成员：通过枚举名直接引用（C标识符为枚举名$成员名，见.ai_changes/0.1/160）
            return f"{self._caller.text}${self._attr}"
        # 实例成员访问：C字段名按成员名的改名形式书写（成员名与C关键字同名时
        # 加后缀，见.ai_changes/0.1/209）；结构体字段的定义处（definition.py）与
        # 成员赋值的目标处（statement.py）必须用同一写法，否则声明与访问不匹配
        if isinstance(caller_type, ClassName) and self._attr in caller_type.properties:
            field_text: str = f"{self._caller.text}->{caller_type.properties[self._attr].c_self_name}"
            # 空对象字段读取改为可捕获的异常（见.ai_changes/0.1/237五·D3a）
            return self._null_checked_field_text(field_text)
        return f"{self._caller.text}->{self._attr}"

    def _null_checked_field_text(self, field_text: str) -> str:
        """把实例字段读取包进"接收者非空"的运行期检查（见.ai_changes/0.1/237五·D3a）。

        类实例的空值是NULL（不是合法值），改前`b.x`在b为NULL时直接按NULL解引用
        崩溃（Windows实测0xC0000005/UBSan的"member access within null pointer"，
        与空接收者的方法调用同一处境，见_null_receiver_type的说明）。检查用条件
        表达式写出（字段读取是**表达式**、没有语句可承载守卫文本）：

            (接收者 != NULL ? 接收者->字段 : (上报, 零值))

        上报走统一的nullValueError助手（报文"null receiver: cannot get
        '类型.字段' on a null 类型"，与nullReceiverError的报文同一句式；
        末段给出类名是245二.8的答复"可以按前者统一"——与file族的
        "on a null file"（246二.5的答复"把file族统一为类名"，改前是
        "on a null file handle"）同为"点名什么为空"的写法，改前是泛指的
        "on a null object"；用"cannot get"而非"cannot read"是237.txt二.1的答复），
        按RuntimeException上报到listener，再由语句末尾的异常同步（见
        symbol.non_call_report_sync_text对本助手名的识别）送给catch或清理路径；
        读取结果给出确定零值（对象为NULL、基本类型为0），表达式求值在异常
        跳转之前仍有定义。链式读取（`b.in.v`）的外层检查针对内层读取的**结果**
        （NULL），故最终仍得到一条可捕获的异常（内层那条成为上下文链）。

        只对"接收者非空是语义要求"的类型检查（判据与_null_receiver_type一致）：
        数组/元组/字符串的NULL是合法空值（其入口按"NULL即空"实现），
        wrapper/unsafe/cpart类的方法与字段由各自的原生实现决定口径，都不在此
        加检查；slice的NULL不是合法空值，字段读与类实例同一处置（见下）。
        字段类型没有零值写法时（借用cpart结构体）退回原文本。
        """
        caller_type: TypeName = self._caller.return_type
        if not isinstance(caller_type, ClassName) or not caller_type.is_object:
            return field_text
        if isinstance(caller_type, (ArrayTypeName, TupleTypeName)) \
                or caller_type is StringTypeName:
            return field_text
        if caller_type is SliceTypeName:
            # 零值slice的字段读**上报可捕获异常、不进行求值**（见.ai_changes/0.1/
            # 238二.3的答复"应当抛异常"与239/238.txt二.2的答复"如果切片是NULL，
            # 则不应进行求值，而是直接报错"）：切片的null不是合法空值，故与类
            # 实例的字段读同一处置——改前`s.start`生成`s->start`直接解引用NULL
            # 崩溃（p17实测UBSan的"member access within null pointer of type
            # 'viola$lang$slice'"）。上报走编译器侧的nullValueError
            # （RuntimeException族、带源位置，与类实例的字段读同一入口）；
            # 分支值给字段C类型的零值（238轮曾给空切片单例的字段值，
            # 239轮按"不进行求值"改为常量0，单例随之删除——条件表达式的两个
            # 分支类型仍一致：slice的字段都是整型，`0`按隐式转换取字段的类型）。
            # 三元里只读一次接收者文本（物化后的简单量）。
            message: str = (f"null slice: cannot read '{self._attr}' "
                            f"on a null slice")
            return (f"({self._caller.text} != NULL ? {field_text} : "
                    f"({NULL_VALUE_ERROR_FUNC}({runtime_exception_ctor_text(self._symbol_table)}, "
                    f"{c_string_literal(message)}, "
                    f"{source_file_literal(self._src_info)}, {self._src_info.lineno}, listener), "
                    f"0))")
        if caller_type.is_c_part:
            # cpart类的字段读取不检查：结构体由C侧定义、没有统一的空值口径。
            # **原生绑定类不再豁免**（见.ai_changes/0.1/245五·51）：字段读取在生成的C
            # 里就是`x->字段`，没有任何"原生实现"可据以判空——244五·30已按此把
            # `Stat`/`StatVFS`（`.vla`里声明、方法原生但类不是内置类）的豁免去掉，
            # 本轮补掉**编译器内置类**（异常族：`wrapper class Exception`绑定内置类、
            # 其`message`是公开可读字段）——NULL异常上的`e.message`原先直接解引用，
            # 实测`thread panic: member access within null pointer of type
            # 'viola$lang$exception$Exception'`（探针agExpl245B/j2），现在与类实例
            # 同一口径报可捕获的`null receiver: cannot get 'Exception.message'
            # on a null Exception`。
            # string/slice/数组/元组/函数的字段读取在更上方已各自处置
            return field_text
        field_type: TypeName = caller_type.properties[self._attr].type
        if field_type.is_object or isinstance(field_type, (FunctionTypeName, PointerTypeName)):
            # 零值给出**字段的C类型**的NULL：条件表达式的两个分支类型必须一致，
            # 否则`(cond ? h->f : (上报, NULL))`的结果类型按C11 6.5.15 p6取
            # "void *"（NULL展开为((void*)0)），随后的`->成员`（函数值字段的
            # `->syncPtr`、链式读取`b.in.v`、经虚表的调用）在clang下报
            # "member reference base type 'void' is not a structure or union"
            # （见.ai_changes/0.1/237五·D3a）
            zero: str = f"({field_type.c_calling_name})NULL"
        elif type_is_fully_concrete(field_type) and not type_is_borrowed(field_type):
            zero = "0"
        else:
            return field_text
        caller_text: str = self._caller.text
        message: str = (f"null receiver: cannot get "
                        f"'{symbol_module.display_type_name(caller_type, self._symbol_table)}"
                        f".{self._attr}' on a null "
                        f"{symbol_module.display_type_name(caller_type, self._symbol_table)}")
        return (f"({caller_text} != NULL ? {field_text} : "
                f"({NULL_VALUE_ERROR_FUNC}({runtime_exception_ctor_text(self._symbol_table)}, "
                f"{c_string_literal(message)}, "
                f"{source_file_literal(self._src_info)}, {self._src_info.lineno}, listener), "
                f"{zero}))")

    @property
    def enum_item_reference(self) -> Optional[tuple[EnumName, str]]:
        """本表达式是枚举成员读取时返回(枚举类型, 成员名)，否则返回None。

        供枚举成员的静态初始化解析使用（见definition.EnumDef与.ai_changes/0.1/
        254五·255.6）：`enum A { X = Mood.SAD }`里X的初值表达式是读取另一个
        枚举成员的AttrOp，若目标成员本身是字面量，可把它写成C静态初始化器。
        """
        if not self.is_finished or self._caller is None or self._attr is None:
            return None
        caller_type: TypeName = self._caller.return_type
        if isinstance(caller_type, EnumName) and self._attr in caller_type.properties:
            return caller_type, self._attr
        return None

    @property
    def used_variables(self) -> set[VariableName]:
        method_value: Optional[Expression] = self._method_value_or_error()
        if method_value is not None:
            # 类名上的方法取值（`C.sm`）：读取的是被引用的函数本身（与具名函数
            # 当值用同一口径）
            return method_value.used_variables
        return self._caller.used_variables

    def validate(self) -> None:
        # 接收者（_caller）自身的校验：super().validate()是空实现（Expression.
        # validate为抽象空方法），接收者原先从未被校验——make("bad").x这类"调用
        # 结果取属性"中内层调用的实参无人检查，类型不符的实参一路生成到C
        # （见.ai_changes/0.1/207五.2）。方法调用的接收者由调用方CallOp校验（见其
        # validate），此处只覆盖属性读取
        #
        # 类型引用作接收者（`Box.staticProp`静态成员读取、`Color.RED`枚举成员）
        # 是类型位置而不是值：类名/枚举名本身的"不能当值"校验（见TypeRef.validate
        # 与ClassRef.validate）不适用于此
        if not isinstance(self._caller, TypeRef):
            self._caller.validate()
        elif isinstance(self._caller.return_type, ClassName) and \
                self._attr in self._caller.return_type.properties:
            static_prop = self._caller.return_type.properties[self._attr]
            if static_prop.is_static:
                # 泛型**模板**名上读静态属性（`GS.COUNT`）：模板没有C定义，静态
                # 存储只在有实例时按模板名输出；直接写会把 `main$GS$COUNT` 漏到
                # C阶段（见.ai_changes/0.1/247五·D11）。文本生成里也有同一检查
                # （覆盖被真正渲染的读取），这里覆盖值被丢弃、不渲染的形状。
                caller_cls = self._caller.return_type
                if caller_cls.is_generic and not caller_cls.is_generic_pseudo_instance:
                    class_text: str = symbol_module.display_type_name(
                        caller_cls, self._symbol_table)
                    raise CompilerException(
                        f"Class {class_text} is generic: static member access requires "
                        f"explicit type arguments (write {class_text}::<T>.{self._attr}, "
                        f"for example {class_text}::<int32>.{self._attr}).",
                        self._src_info)
            else:
                # 通过类名读实例成员（`Box.v`，v无static）时类名被当成了对象值：
                # 文本生成按实例成员访问拼出`main$Box->v`，C阶段报"unexpected type
                # name"（见.ai_changes/0.1/35五.7）。静态成员与枚举成员的读取不受影响
                raise type_ref_as_value_error(self._caller, self._symbol_table, self._src_info)
        super().validate()
        method_value: Optional[Expression] = self._method_value()
        if method_value is not None:
            # 方法取值（`C.sm`/`c.sm`，见_method_value）：方法的存在性、抽象/
            # 泛型/访问权限等已由取值逻辑检查，此处校验封装的函数值本身
            method_value.validate()
            return
        if self.method_value_is_deferred:
            # 重载待按声明类型选定（见.ai_changes/0.1/46二.2(b)）：取值本身合法，
            # 是否选定得了由取用点决定（本方法在SET_VAR_VALUE时调用，此时目标的
            # 声明类型还没入栈——见DeclStmt.set_var_value与ADD_VAR的先后）
            return
        caller_expr_type: Optional[TypeName] = self._caller.return_type
        if isinstance(caller_expr_type, (DeferredTypeName, GenericArgument)):
            # 接收者的类型待定（见.ai_changes/0.1/223二.1）：属性是否存在要等实例化
            # 副本按具体类型复查（见_recheck_deferred_member）——模板上报
            # "Variable to get attribute is not a class type"会让泛型体里的
            # `x.field` 一律编不过
            return
        if isinstance(caller_expr_type, EnumName):
            # 枚举成员访问（如Color.RED）。`toString()`按基于类型的转换解析，
            # 与_deferred_recheck同一口径（见.ai_changes/0.1/256五·D4）
            if self._attr not in caller_expr_type.properties and not (
                    self._attr == "toString"
                    and get_to_string_method(caller_expr_type) is not None):
                raise CompilerException("Unknown enum item", self._src_info)
            return
        if not isinstance(caller_expr_type, ClassName):
            raise CompilerException("Variable to get attribute is not a class type", self._src_info)
        # noinspection PyTypeChecker
        caller_type: ClassName = caller_expr_type
        if self._attr not in caller_type.properties and (
                caller_type.has_method(self._attr) or self._symbol_table.contains_method(
                    caller_type.name, self._attr,
                    # 属性读取（非调用）时这两个字段为None：contains_method按
                    # "查询用的类型不是类"同样要能查询（见其文档），传None会让
                    # find_methods迭代None而报TypeError——原先只有"未知属性"会走到
                    # 这里（已知属性在前面就被properties命中、短路掉了），于是
                    # 打错属性名（如h.vlaue）的用户拿到的是Python回溯而不是
                    # "Unknown attribute"（见.ai_changes/0.1/216）
                    self._arg_types if self._arg_types is not None else [],
                    self._kwarg_types if self._kwarg_types is not None else {},
                    self._arg_type_objs, self._kwarg_type_objs)):
            # 方法只能以调用形式出现（a.length()）。属性式调用（a.length）暂不
            # 支持：0.1的调用约定按返回值传指针槽位，方法引用没有可取的函数值
            # （原先在这里返回None，由调用方在未知类型上继续运算而报出内部错误，
            # 见.ai_changes/0.1/196第2条）
            raise CompilerException(
                f"Method {symbol_module.display_type_name(caller_type, self._symbol_table)}."
                f"{self._attr} can not be used as an attribute: "
                f"call it with parentheses, e.g. {self._attr}().", self._src_info)
        if self._attr not in caller_type.properties:
            raise CompilerException("Unknown attribute", self._src_info)
        # 访问权限检查（0.1起按模块语义）：public任何模块可访问，
        # protected仅同一模块可访问，private仅类自身可访问
        if self._attr in caller_type.properties:
            self._check_modifier(caller_type.properties[self._attr].modifier, caller_type)

    def _set_expected_type(self) -> None:
        """从父节点推断方法的参数类型信息。

        仅当本AttrOp确为父CallOp的被调表达式时，才从该调用的实际参数类型中
        提取arg_types与kwarg_types用于方法查找：作为调用实参出现的属性访问
        同样以CallOp为父节点，若一并绑定会把外层调用的实参类型写到实参
        AttrOp上，使方法查找按错误的参数类型进行（见.ai_changes/0.1/116）。
        """
        if isinstance(self._parent_item, CallOp) and self._parent_item.is_callee(self):
            # 父调用本身的实参类型可能**含None**（外层调用已经无法确定类型，
            # 例如把一个不存在的方法当函数值传参：`h(o.bump2)`）。此处的推断
            # 只为内层方法查找服务，无法推断时就保持"未绑定"（下游按空参数表
            # 处理，见_known_methods的说明）；原先对None取`.name`会抛Python
            # AttributeError，用户拿到的是内部回溯而不是"Unknown attribute"
            # （见.ai_changes/0.1/259五·F2）。
            parent_arg_types: list = list(self._parent_item.arg_types)
            parent_kwarg_types: dict = dict(self._parent_item.kwarg_types)
            kw_nodes: list = [
                v if isinstance(v, TypeName) else getattr(v, "return_type", None)
                for v in parent_kwarg_types.values()
            ]
            if any(x is None for x in parent_arg_types) \
                    or any(x is None for x in kw_nodes):
                return
            self._arg_types = [x.name for x in parent_arg_types]
            self._arg_type_objs = parent_arg_types
            self._kwarg_types = {k: v.name for k, v in parent_kwarg_types.items()}
            # 关键字实参的类型对象：CallOp.kwarg_types给出TypeName，而其它父节点
            # 的kwarg_types可能给出类型表达式（取其return_type），两者都要接受
            # （见.ai_changes/0.1/203二.5）
            self._kwarg_type_objs = dict(zip(parent_kwarg_types.keys(), kw_nodes))


class CallOp(Expression):
    """函数调用表达式。

    表示 func(args, kwargs) 形式的函数/方法调用。支持：
    - 同步和异步调用（as_async 转换）
    - 位置参数和关键字参数
    - 构造调用（ClassName(...) → __new__）
    - 可调用对象（obj(...) → __call__）
    - 动态/静态方法分发
    - 尾递归优化
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table)
        self._is_async: bool = False
        self._call_dynamic: bool = False
        self._listener_name: Optional[str] = None
        self._call_name: Optional[str] = None
        self._func_expr: Optional[Expression] = None
        self._func: Optional[FunctionName] = None
        # 解析到的方法声明：虚方法调用需要其身份以定位虚函数表槽位
        # （见.ai_changes/0.1/161）
        self._method: Optional[MethodName] = None
        self._resolved_name: Optional[str] = None
        self._resolved_async_name: Optional[str] = None
        self._lazy_ret_decl: Optional[str] = None
        self._is_internal: bool = False
        self._arg_list: list[Optional[Expression]] = []
        self._kwarg_dict: dict[str, Optional[Expression]] = {}
        # 关键字实参的**书写顺序**（键序列，见.ai_changes/0.1/244二.2）：
        # _kwarg_dict是普通字典，直接遍历是书写顺序，但set_func折入_arg_list时
        # 按**形参声明顺序**取用，两条顺序自此分道。实参前代码（副作用所在）
        # 按本表渲染，C实参表仍按声明顺序（见front_text）。
        self._kwarg_order: list[str] = []
        # 关键字实参在_arg_list里的下标（键 → 实参下标，见set_func折入处与
        # .ai_changes/0.1/245二.4）：关键字实参的值须在**书写位置**读进临时量
        # （物化），C实参表仍按声明顺序排列，靠本表把两条顺序对上
        # （见_materialized_kwarg_positions与_materialize_kwargs_text）。
        # 未折入_arg_list的关键字实参（函数值调用等）不在此表中，由各自的
        # 打包路径处理。
        self._kwarg_index: dict[str, int] = {}
        # 物化用的临时量（实参下标 → 变量，见_kwarg_materialize_temp）：与
        # _arg_hoist_temps同一手法，名字按实参下标取一次
        self._kwarg_temps: dict[int, LocalVariableName] = {}
        # 结构体调用实参物化用的临时量（表达式身份 → (表达式, 变量)，见
        # _struct_arg_temp与.ai_changes/0.1/246二.2）：存表达式自身使id在表存活
        # 期间不会被回收复用；本表随copy(self)与各副本共享（与_kwarg_temps
        # 同一惯例），名字按id取一次故各副本引用的临时量一致
        self._struct_arg_temps: dict[int, tuple[Expression, LocalVariableName]] = {}
        self._had_set_args_num: Optional[int] = 0
        self._args_tuple: Optional[TupleRef] = None
        self._returns_list: list[VariableName] = []
        self._returns_tuple: Optional[TupleRef] = None
        self._unpack_expr: Optional[UnpackExpr] = None
        self._call_struct: bool = False
        self._closure_args: Optional[ClosureCallArgs] = None
        self._inline_mapping: dict[str, str] = {}
        # 语句形式的异步调用（async f();）的丢弃用返回值目标的声明
        # （见set_discard_returns与.ai_changes/0.1/138）
        self._discard_ret_decls: list[str] = []
        # 丢弃用返回值目标自身（释放代码需要变量名与类型，见.ai_changes/0.1/141）
        self._discard_returns: list[LocalVariableName] = []
        # 返回值目标与被调函数返回类型不一致时的中转临时变量
        # （同步调用按目标变量地址接收返回值，目标类型窄于返回类型时越界写入，
        # 见.ai_changes/0.1/145）：与_returns_list一一对应，无需中转的为None
        self._ret_temps: list[Optional[LocalVariableName]] = []
        self._ret_temp_decls: list[str] = []
        # 调用无返回值目标时按需建立的临时变量（见_ensure_lazy_ret）：
        # 其对象只被该临时变量持有，需纳入函数级统一释放（见.ai_changes/0.1/191）
        self._lazy_ret_temp: Optional[LocalVariableName] = None
        # 多返回值调用出现在**值位置**时按声明的返回类型建立的返回槽位
        # （见_ensure_tuple_value与.ai_changes/0.1/225二.7）：调用的值即由这些槽位
        # 构造出的元组
        self._value_ret_slots: list[LocalVariableName] = []
        # 上述槽位的声明文本（由head_text输出，与丢弃槽位同一手法）
        self._value_ret_slot_decls: list[str] = []
        # 异步多返回值调用的**单目标整元组**目标（`async auto t = two();`，
        # 见.ai_changes/0.1/241二.8）与按声明返回类型建立的返回槽位
        self._async_tuple_target: Optional[VariableName] = None
        self._async_tuple_slots: Optional[list[LocalVariableName]] = None
        # 单目标整元组形状里"目标值的来源"是否是返回元组的**唯一成员**
        # （被调方只返回一个值、且该值本身是元组，`f() -> ((T, U) p)`；
        # 见.ai_changes/0.1/256二.2(a)）：此时目标值取 `返回元组->$0`，
        # 多返回值调用取整个返回元组
        self._async_tuple_source_is_member: bool = False
        # 等待点"逐成员转换"表达式的缓存（见_async_tuple_target_restore_text
        # 与.ai_changes/0.1/256二.2）：目标类型可能与被调方声明的返回类型不同
        # （`async (int32, int32) d = pairFirst(...)`，pairFirst返回double）。
        # 转换推迟到等待点，故按需建立并缓存（名字在多个等待点必须一致）。
        # 键为目标类型的C名；实例化/内联会换掉类型，副本重置为空
        self._async_tuple_convert: Optional[tuple[str, TupleConvertExpr]] = None
        # 整元组目标的转换守卫名（$$exc快照、槽位快照）：取回文本可能被多次
        # 生成（restore_listeners/restore_target_variables），名字必须一致
        self._async_tuple_conv_guard: Optional[tuple[str, str]] = None
        # 已据此建立中转变量的返回值目标列表（按对象身份判断是否需要重建）
        self._ret_temps_source: Optional[list[VariableName]] = None
        # 被调方的类型是泛型占位符（泛型函数体里的`g(x)`，g的类型是F）：
        # 模板上取不到returns，可调用性、实参校验与返回值处理都要等实例化之后
        # 重新判定（见_check_callable与_resolve_deferred_callee，.ai_changes/0.1/218二.1）
        self._deferred_generic_callee: bool = False
        # **接收者本身是类型参数**的成员调用（泛型体内的`x.toString()`、
        # `this.v.toString()`、`a[0].toString()`，见.ai_changes/0.1/223二.1）：
        # 方法查找与绑定同样要等实例化（_deferred_generic_callee是"被调方类型
        # 待定"，本条是"接收者类型待定"；两条路径都汇入_resolve_deferred_callee）
        self._deferred_generic_receiver: bool = False
        # **被调方是按名重载解析的自由函数、且实参类型含泛型参数**（278轮泛型
        # 特化）：模板体内的`hashOf(key)`（key的类型是T，hashOf有按类型的多个
        # 重载）在模板上既选不出唯一重载、也不能挑一条"占位地"绑定（每个实例
        # 的正确重载不同），记下被调方名字、把解析推迟到实例化副本上按**具体
        # 类型**重做（见_resolve_deferred_overload_call）。值为改写后的限定名
        # （与__make_variable_ref查表用的名字一致）；未推迟时为None
        self._deferred_overload_name: Optional[str] = None
        # 调用语句的异常保护：存放"实参求值前的异常缓存值"的局部变量名
        # （见front_text与.ai_changes/0.1/200二.5）；按需建立，故初值为None
        self._exc_before_name: Optional[str] = None
        # 实参求值前的**槽位**快照（与$$exc快照配套，见exc_before_text）：
        # 跨实参短路要区分"本语句先前的实参上报了异常"与"进入本语句时就有
        # 正在传播的异常"（清理路径上的生成析构/释放调用属于后者，必须照常执行）
        self._lexc_before_name: Optional[str] = None
        # 返回值转换序列的短路守卫：存放"转换序列开始前的异常缓存值"的局部变量名
        # （见_ret_convert_text与232.txt二.4）；按需建立，故初值为None
        self._conv_exc_name: Optional[str] = None
        # **成员目标**的浮点->整型转换守卫（见.ai_changes/0.1/249二.4与
        # _ret_convert_text）：返回值下标 → ($$exc快照名, 槽位快照名, 转换临时量名)。
        # 与_ret_temps同一生命周期：front_text可能被求值多次，名字须复用，
        # 否则同一段C里出现两份转换与写回（_ensure_ret_temps重建中转量时清空）
        self._member_conv_guard_names: dict[int, tuple[str, str, str]] = {}
        # 异步取回路径上"转换成功才写回"守卫的局部量名（成员下标 -> 三只名字，
        # 见guarded_convert_write_lines与restore_text）：与同步路径的
        # _member_conv_guard_names分开——_ensure_ret_temps会在异步调用上清空那张表，
        # 而restore_text的输出到多个等待点，名字必须稳定。
        self._restore_conv_guard_names: dict[int, tuple[str, str, str]] = {}
        # 同步调用实参里含"非调用形式上报助手"（浮点->整型转换、整数除法/取模）时
        # 提升出来的临时量（实参下标 → 变量，见_sync_arg_texts与.ai_changes/0.1/236）：
        # 助手在守卫**之前**求值并同步异常，守卫据此跳过被调方
        self._arg_hoist_temps: dict[int, LocalVariableName] = {}
        # 异步结构体调用（闭包/函数值）在**调用点**为在飞任务多记一次持有的
        # Function指针临时变量名（见_fn_hold_name与.ai_changes/0.1/224二.2）；按需建立
        self._fn_hold_name: Optional[str] = None

    def add_arg(self, expr: Expression, arg_name: Optional[str]) -> None:
        """添加一个调用参数。

        关键字参数必须放在位置参数之后——一旦出现关键字参数，
        后续不能再添加位置参数。

        Args:
            expr: 参数表达式。
            arg_name: 关键字参数名，None 表示位置参数。

        Raises:
            CompilerException: 在关键字参数之后尝试添加位置参数。
        """
        if arg_name is not None:
            self._had_set_args_num = None
            # 关键字实参的键与被调方形参表同名：形参名与C关键字同名时，形参表
            # 已按改名形式登记（见FunctionName与.ai_changes/0.1/209），故这里也要
            # 过同一套改名，否则按名匹配（含运行期Function.argNames）会找不到
            key: str = mangle_bare_c_name(arg_name)
            if key in self._kwarg_dict:
                # 同一个关键字名写两次：改前是字典覆盖（静默取后一个，见开发疑问
                # 记录228五.2的O2），CPython对字面重复的关键字是语法错误
                # （`f(a=1, a=2)`报SyntaxError），故按编译错误报出
                raise CompilerException(
                    f"Duplicate keyword argument: {arg_name}.", self._src_info)
            self._kwarg_dict[key] = expr
            self._kwarg_order.append(key)
        else:
            if self._had_set_args_num is None:
                raise CompilerException("Trying to set an argument without name after keyword arguments.",
                                        self._src_info)
            self._arg_list.append(expr)
            self._had_set_args_num += 1

    def resolve_arg_overloads(self, callee_name: str, symbol_table: SymbolTable) -> None:
        """按被调方（自由函数）声明的形参类型解析实参里的重载名占位。

        见DeferredOverloadRef与.ai_changes/0.1/45二.10：命令流里实参先于被调方
        入栈，实参位置的重载名（`call(ov, 41)`的`ov`）在被调方解析出来之前
        无法按形参类型解析。本方法在被调方引用入栈时调用（被调方**重载**时
        必须在此之前解出：被调方自身还要按实参类型走一次重载解析，见
        compiler_vm.__make_variable_ref的被调方位置分支）。
        """
        hints: list[FunctionName] = symbol_table.find_functions_by_name(callee_name)

        def hint_types(index: int, kwarg_name: Optional[str]) -> list[TypeName]:
            result: list[TypeName] = []
            for f in hints:
                t: Optional[TypeName] = None
                if kwarg_name is not None:
                    t = f.arg_types_dict.get(kwarg_name)
                elif 0 <= index < len(f.type.args):
                    t = f.type.args[index]
                if t is not None:
                    result.append(t)
            return result

        resolve_deferred_arg_overloads(self._arg_list, self._kwarg_dict, hint_types)

    def _resolve_deferred_arg_overloads_by_methods(self, cls: TypeName, name: str) -> None:
        """按接收者类中同名方法声明的形参类型解析实参里的重载名占位。

        与resolve_arg_overloads同一套规则，候选形参类型改从类的**同名方法**
        取（方法被调方`c.m(ov, 41)`不经compiler_vm的变量引用分支，只能在这里
        解析）。动态方法的形参表首项是接收者，实参位置要错开一项；本例中
        接收者尚未前置到实参表（见set_func的调用点），故按错开后的形参表对齐。
        候选方法取不到（如方法由父类/别模块提供、或类是未展开的泛型壳）时
        保持未解，由取用点报定向文案。
        """
        if not isinstance(cls, ClassName):
            return
        try:
            methods: list[tuple[str, tuple[TypeName, ...], MethodName]] = [
                (m_name, m_types, method) for (m_name, m_types), method in cls.methods.items()
                if m_name == name]
        except CompilerException:
            # 未展开的泛型壳取不到方法表（见ClassName._ensure_instantiated）：
            # 本解析只是"能不能顺手解出"，取不到就维持未解，后续方法查找
            # 会以原有方式报出壳的问题
            return

        def hint_types(index: int, kwarg_name: Optional[str]) -> list[TypeName]:
            result: list[TypeName] = []
            for _, m_types, method in methods:
                if kwarg_name is not None:
                    t = method.arg_types_dict.get(kwarg_name)
                    if t is not None:
                        result.append(t)
                    continue
                params: tuple[TypeName, ...] = m_types if method.is_static else m_types[1:]
                if 0 <= index < len(params):
                    result.append(params[index])
            return result

        resolve_deferred_arg_overloads(self._arg_list, self._kwarg_dict, hint_types)

    def _resolve_deferred_arg_overloads(self, callee_expr: Expression) -> None:
        """按已知的被调方形状解析实参里的重载名占位（见.ai_changes/0.1/45二.10）。

        覆盖两类被调方：**非重载的自由函数**（`call(ov, 41)`里`call`只有一个
        声明时被调方不走compiler_vm的重载分支，形参表在set_func里才够得着）
        与**方法/构造**（被调方是AttrOp/类引用，压根不经变量引用分支）。重载的
        自由函数被调方由其变量引用分支解析（见resolve_arg_overloads）。
        """
        if isinstance(callee_expr, VariableRef) and isinstance(callee_expr.var, FunctionName):
            func: FunctionName = callee_expr.var

            def hint_types(index: int, kwarg_name: Optional[str]) -> list[TypeName]:
                t: Optional[TypeName] = func.arg_types_dict.get(kwarg_name) if kwarg_name is not None \
                    else (func.type.args[index] if 0 <= index < len(func.type.args) else None)
                return [t] if t is not None else []

            resolve_deferred_arg_overloads(self._arg_list, self._kwarg_dict, hint_types)
        elif isinstance(callee_expr, AttrOp):
            self._resolve_deferred_arg_overloads_by_methods(callee_expr.caller.return_type, callee_expr.attr)
        elif isinstance(callee_expr, (ClassRef, TypeRef)) and isinstance(callee_expr.return_type, ClassName):
            self._resolve_deferred_arg_overloads_by_methods(callee_expr.return_type, "__new__")

    @property
    def arg_types(self) -> list[TypeName]:
        """获取位置参数的类型列表。

        字面量实参给出**带标记的类型对象**（见Literal.overload_argument_type
        与.ai_changes/0.1/44二.5）：方法调用的重载解析经AttrOp._set_expected_type
        取用本表（见.ai_changes/0.1/116），单实参字面量判定据此识别实参是字面量
        还是同类型的变量。标记只在类型对象的副本上、且只被重载解析的单实参
        判定读取；本表的其它取用方（如函数的按名解析，见compiler_vm）只读
        `.name`，不受影响。
        """
        return [arg.overload_argument_type if isinstance(arg, Literal) else arg.return_type
                for arg in self._arg_list]

    def _check_kwarg_names(self) -> None:
        """校验关键字实参的形参名（见.ai_changes/0.1/197一.6）。

        关键字实参在set_func中按形参名折入位置实参（见set_func），形参名不匹配
        者既不折入也不报错，原先被静默丢弃——如add(1, 2, bogus=3)中bogus从未被
        使用，调用按少一个实参进行。此处对已解析到具体函数的调用逐一检查：
        - 关键字名必须存在于被调函数的形参表中；
        - 该形参不得已由位置实参给出（否则同一形参被赋值两次，实参个数校验会
          得出令人误解的"缺少实参"）。
        形参名取不到的调用（闭包/函数值）不做静态检查：其形参名只在运行期由
        Function结构体的argNames给出（见ClosureCallArgs与.ai_changes/0.1/197一.6）。
        """
        if len(self._kwarg_dict) == 0 or not isinstance(self._func, FunctionName):
            return
        declared: list[str] = list(self._func.arg_names)
        positional_count: int = len(self._arg_list) - (1 if self._call_dynamic else 0)
        for name in self._kwarg_dict:
            # 报文里的名字按源码写法给出（见.ai_changes/0.1/221二.8）：形参名与
            # 关键字名在内部都按C名登记（见mangle_bare_c_name），直接打印会
            # 露出`pow$c`（见.ai_changes/0.1/243五·6）
            shown: str = symbol_module.demangle_c_keyword(name)
            if name not in declared:
                raise CompilerException(
                    f"Function {symbol_module.display_function_name(self._func, self._symbol_table)} "
                    f"has no argument named {shown}.",
                    self._src_info)
            if declared.index(name) < positional_count:
                raise CompilerException(
                    f"Argument {shown} of function "
                    f"{symbol_module.display_function_name(self._func, self._symbol_table)} is given twice "
                    f"(as a positional and as a keyword argument).", self._src_info)

    def _check_method_value_kwarg_names(self) -> None:
        """方法值调用的关键字实参检查：接收者只能位置传（见.ai_changes/0.1/46二.9）。

        `auto s = C.sm; s(c = c, x = 5)`原先落到运行期（Function.argNames里没有
        `c`，调用被`unexpected keyword argument`拒绝）；改前即无接收者的源码名
        可写——接收者在MethodName里的形参名是内部占位（`_this`），用户写不出。
        故按"方法值自身的关键字参数只能是方法除了接收者之外的形参名"在编译期
        拒绝：
        - 未绑定值（`C.sm`）：接收者是第一个**位置**实参，写不出名字；
        - 绑定值（`c.sm`）：接收者已被值持有，根本不是一个实参。
        两个形态的关键字候选表都取方法自身形参名列（绑定值与未绑定值同表：
        前者接收者不参与实参匹配，后者接收者只能按位置给）。

        只对**方法值变量**调用检查（见record_method_value_vars）：其余函数值
        （闭包、普通函数值）的形参名只在运行期由argNames给出，维持原口径
        （见_check_kwarg_names）。
        """
        if len(self._kwarg_dict) == 0 or not isinstance(self._func_expr, VariableRef):
            return
        recorded: Optional[tuple[MethodName, bool]] = method_value_of_var(self._func_expr.var)
        if recorded is None:
            return
        method, is_bound = recorded
        declared: list[str] = list(method.arg_names) if method.is_static \
            else list(method.arg_names[1:])
        display: str = (f"{symbol_module.display_type_name(method.cls, self._symbol_table)}"
                        f".{method.bare_name}")
        for name in self._kwarg_dict:
            if name in declared:
                continue
            if len(declared) == 0:
                names_text: str = "the method has no parameters that can be passed by keyword"
            else:
                names_text = (f"keyword arguments must name the method's own parameters "
                              f"({', '.join(symbol_module.demangle_c_keyword(n) for n in declared)})")
            shown: str = symbol_module.demangle_c_keyword(name)
            if is_bound:
                raise CompilerException(
                    f"Method value {display} has no argument named {shown}: a bound method "
                    f"value already holds its receiver, so {names_text}.", self._src_info)
            raise CompilerException(
                f"Method value {display} has no argument named {shown}: the receiver of an "
                f"unbound method value has no source name and can only be passed as the "
                f"first positional argument, so {names_text}.", self._src_info)

    @property
    def _convert_struct_args(self) -> Optional[list[TypeName]]:
        """函数值调用（_call_struct）的形参类型列表，类型不可得时为None。

        形参表取自函数值的类型标注（FunctionTypeName.args）；函数值没有接收者，
        与实参表一一对应。实参个数超出形参表时返回None（越界由_ensure_closure_args
        与后续检查报出），与直接调用在形参表为空时不转换的口径一致
        （见_callee_arg_types）。
        """
        if not self._call_struct:
            return None
        # noinspection PyTypeChecker
        func_type: TypeName = self._func_expr.return_type
        if not isinstance(func_type, FunctionTypeName) or len(func_type.args) == 0:
            return None
        return func_type.args if len(func_type.args) >= len(self._arg_list) else None

    @property
    def _callee_arg_types(self) -> list[TypeName]:
        """获取被调函数的形参类型列表（按实参顺序）。

        方法的类型列表以接收者为首个元素（与C实现以_this为首个形参一致，
        动态调用因此把接收者作为首个实参），故无需另行拼接。
        """
        declared: list[TypeName] = list(self._func.type.args) if isinstance(self._func, FunctionName) else []
        if len(declared) != len(self._arg_list):
            # 函数值调用（`g(x)`，g是`(int) -> (int)`这类函数类型的变量/成员）：
            # 被调方没有FunctionName，形参表取自被调表达式的函数类型标注
            # （见_convert_struct_args）。原先这类调用的实参**完全不校验**：
            # 类型不符的实参一路生成到C——C编译器报"incompatible pointer to integer
            # conversion"之类的错误，或者（实参是局部变量等不触发C诊断的形状）按
            # 错误类型读实参而崩溃（见.ai_changes/0.1/217五）
            struct_args: Optional[list[TypeName]] = self._convert_struct_args
            if struct_args is not None and len(struct_args) == len(self._arg_list):
                # 只在与实参个数一致时采用（形参多于实参的调用由运行期按
                # Function.argNames 匹配，此处维持原口径：不校验、异步实参元组
                # 仍按实参自身的类型构造）
                declared = struct_args
        return declared if len(declared) == len(self._arg_list) else []

    def _async_arg_types(self) -> Optional[list[TypeName]]:
        """获取异步调用实参元组的成员类型（与被调函数声明的形参一致）。

        实参元组原先按各实参表达式的类型构造，被调函数的$async包装按其形参
        类型解包：两侧类型不一致时（如以整型字面量调用double形参）按错误类型
        读取成员（见.ai_changes/0.1/145）。故按声明类型构造元组，实参在填充时由
        C隐式转换（与同步调用按形参类型传参一致）。
        """
        declared: list[TypeName] = self._callee_arg_types
        return declared if len(declared) > 0 else None

    def _async_ret_types(self) -> Optional[list[TypeName]]:
        """获取异步调用返回元组的成员类型（与被调函数声明的返回类型一致）。

        返回元组原先按各返回值目标的类型构造，被调函数的$async包装按其返回
        类型写入（如以int目标接收size_t返回值时按8字节写入4字节的成员，
        越界覆盖相邻成员）：故按声明类型构造元组，取回时由restore_text按C隐式
        转换赋给目标（见.ai_changes/0.1/145）。
        """
        declared: list[TypeName] = self._callee_return_types
        if 0 < len(declared) == len(self._returns_list):
            return declared
        return None

    def as_async(self) -> "Expression":
        # `[].length()`是编译期常量（第264轮起折叠为0）：按**同步**调用处理，
        # 不建立异步实参元组/监听器。异步路径会把接收者`[]`物化为元组成员并
        # 生成其析构调用，而空数组字面量的元素类型未知、取不到析构名
        # （实测"Element type not specified"）；折叠后该表达式就是字面量0，
        # 与`async uint64 n = 0;`同形（见.ai_changes/0.1/264五·D20）。
        if self._call_dynamic and self._method is not None \
                and self._method.bare_name == "length" \
                and len(self._arg_list) == 1 \
                and _empty_tree_array_length(self._arg_list[0]) is not None:
            return self
        result: CallOp = copy(self)
        result._is_async = True
        result._listener_name = self._symbol_table.get_counter()
        result._call_name = result._listener_name + "$$_call"
        result._args_tuple = TupleRef(self._src_info, self._symbol_table)
        for arg in self._arg_list:
            result._args_tuple.add_value(arg)
        result._args_tuple.finish(self._async_arg_types())
        # 关键字实参按**书写顺序**求值（见.ai_changes/0.1/244二.2）：元组成员的位置
        # 必须按声明顺序（被调方的$async包装按$0/$1/...读），故只把各实参前代码的
        # 输出顺序调成书写顺序——位置实参写在关键字实参之前，保持原下标；关键字
        # 实参按_kwarg_order取（折入_arg_list的是**声明顺序**，不能照它渲染）。
        # 改前异步直接调用（具名函数/方法/静态方法/构造函数/泛型函数/语句形式）
        # 一律按声明顺序求值，只有函数值调用的运行期按名匹配那条路径是书写顺序
        # （见探针agExpl244B/k3_async、k6_async2、k8_async_shapes）。
        result._args_tuple.set_eval_order(result._async_arg_eval_order())
        # 实参的值**物化**到临时量（见.ai_changes/0.1/245二.4、246二.1）：值的读取
        # 从元组填充时（成员/声明顺序）提前到该成员前代码之后的**书写位置**——
        # 成员位置不变，故$async包装仍按$0/$1/...读；与同步路径同一口径
        # （见_materialize_args_text与TupleRef.set_materialize_members）。
        result._args_tuple.set_materialize_members(result._materialize_arg_positions())
        result._returns_tuple = TupleRef(self._src_info, self._symbol_table)
        for ret in self._returns_list:
            # 元组成员须为表达式（返回元组按成员表达式的值文本填充）；
            # 返回值目标已设置时（如更新表达式的下标/切片调用在解析阶段
            # 已设置）此处以变量引用包装，与set_returns一致
            result._returns_tuple.add_value(VariableRef(self._src_info, self._symbol_table, ret))
        result._returns_tuple.finish(self._async_ret_types())
        return result

    def _async_arg_eval_order(self) -> list[int]:
        """异步实参元组的前代码输出顺序（按成员下标，见TupleRef.set_eval_order）。

        位置实参（含接收者，写在关键字实参之前）保持原位；折入_arg_list的关键字
        实参按下标按**书写顺序**排在其后；未被折入的实参（函数值调用等）没有
        元组位置、由各自的打包路径处理。与front_text的同步侧同一口径。
        """
        count: int = len(self._arg_list)
        folded_ids: set[int] = {id(v) for v in self._kwarg_dict.values()
                                if any(v is a for a in self._arg_list)}
        order: list[int] = [i for i, a in enumerate(self._arg_list) if id(a) not in folded_ids]
        placed: set[int] = set(order)
        for value in self._kwargs_in_write_order:
            for i, a in enumerate(self._arg_list):
                if a is value and i not in placed:
                    order.append(i)
                    placed.add(i)
                    break
        # 防御：其余实参（理论上只有位置实参，已在上方放入）按原顺序补在后面
        order.extend(i for i in range(count) if i not in placed)
        return order

    def set_discard_returns(self) -> None:
        """为语句形式的调用建立丢弃用的返回值目标（见.ai_changes/0.1/138、224二.3）。

        async f();作为语句时不产生赋值目标：调用方原先以rets=NULL入队，而
        被调函数的$async包装会把返回值写入returns->$i（工作线程中解引用
        NULL，进程崩溃）。有返回值的函数因此按返回值类型建立一组丢弃变量
        作为返回值目标——结果照常经返回元组取回后丢弃，与同步的表达式语句
        （f();）一致。

        **同步**的语句形式调用同样需要（见.ai_changes/0.1/224二.3）：返回多个值的
        函数作语句时（`two(1);`）原先落到_ensure_lazy_ret：为它造**一个**元组
        类型的临时变量、按一个返回槽位渲染，生成的C报`too few arguments to
        function call`。单返回值的同步调用仍走_ensure_lazy_ret（产物与原先
        逐字节相同），只有多返回值时才在此建立丢弃目标。

        丢弃变量不登记符号表（与赋值目标为_的丢弃变量一致），其声明由
        head_text输出；返回值对象由返回元组持有，等待之后随返回元组的释放
        一并销毁（见.ai_changes/0.1/141、192）。
        """
        if len(self._returns_list) > 0:
            # 已有返回值目标（赋值形式）：无需处理
            return
        ret_types: list[TypeName] = self._callee_return_types
        if len(ret_types) == 0:
            # 无返回值的函数：rets保持NULL（见.ai_changes/0.1/121）
            return
        if len(ret_types) == 1:
            # 同步单返回值：沿用_ensure_lazy_ret的惰性临时变量（产物与原先相同）；
            # 异步调用则必须在此建立丢弃目标（见本方法上文）
            if not self._is_async:
                return
        discards: list[LocalVariableName] = []
        for ret_type in ret_types:
            # 同步的丢弃槽位按编译器临时量的命名（`$$_N`，与_lazy_ret_temp同一取号
            # 来源）：嵌套块里的语句形式多返回值调用，其槽位的C声明必须能被提升到
            # 函数体作用域（见statement._is_hoistable_declaration的`$$`前缀判据），
            # 否则函数级统一释放与尾递归的循环回跳清理引用不到它（生成的C报
            # use of undeclared identifier）。异步的丢弃槽位不参与任何释放
            # （其对象由返回元组持有，见本方法上文），保持既有命名不变。
            discard_name: str = self._symbol_table.get_counter() if not self._is_async \
                else "$_discard$" + str(self._symbol_table.get_counter())
            discard: LocalVariableName = LocalVariableName(
                self._src_info, discard_name, ret_type)
            discards.append(discard)
            # 返回元组的成员先被$async包装读入其返回值局部变量，故显式给初值
            # （对象为NULL、其余为0），避免读未初始化的栈值
            zero: str = "NULL" if discard.is_object else "0"
            self._discard_ret_decls.append(f"{discard.type_name_pair_calling} = {zero};")
        # unpack=False：返回值目标为丢弃变量，无人读取其值，不需要解包
        self._discard_returns = discards
        self.set_returns(discards, unpack=False)

    @property
    def returns_list(self) -> list[VariableName]:
        """获取返回值目标列表（供等待之后按目标取回返回元组成员使用）。"""
        return self._returns_list

    @property
    def declared_return_count(self) -> int:
        """获取被调方**声明**的返回值个数（取不到时0）。

        与returns_list（本次调用的返回值目标，由赋值语句按目标个数设置）不同：
        本属性是函数签名里写出的返回值个数。整数元组解包的判定要看前者
        （见statement._is_whole_tuple_assign与.ai_changes/0.1/216）。
        间接调用（函数值）取不到类型时给0，判定按"不是多返回值调用"处理。
        """
        return len(self._callee_return_types)

    @property
    def _own_arg_temporaries(self) -> tuple[VariableName, ...]:
        """获取本调用**实参位置**上"转交所有权"的临时变量（见.ai_changes/0.1/208）。

        **原生的**被调方要并入"转交所有权的实参"的承载临时变量：转交所有权的
        实参（数组字面量等）不出现在used_variables中，其临时变量不会被块机制
        释放；而原生被调方（运行库与编译器生成的数组/字符串方法）只借用实参、
        不接管所有权，实参那一次计数因而只增不减（实测`a.concat([7, 8])`每轮
        泄漏40字节、`a => { [2:0:-1] = [7, 8]; }`同样）。

        非原生被调方（Viola源码定义的函数）**同样**要登记（见.ai_changes/0.1/212二.4
        的专项验证结论）：被调方只是**借用**形参（形参的C声明不转移所有权，
        函数级统一释放只覆盖本函数体声明的变量与返回值槽位，形参不在其中），
        尾递归被调方的入口retain与出口release针对的是**槽位自持的那一份**、两者
        成对、净额为零——实参自己那一份计数因此无人释放。原先按"被调方接管"跳过
        登记，实测（p212M_tup_percall：`calls(k, acc + tup((1,2), 1))`）**每次调用
        泄漏一个字面量**：200次净增13332字节、2000次净增96024字节（≈48字节/次，
        与调用次数成正比）；同样形状换成原生被调方（`a.concat([7,8])`）早已修复
        （见.ai_changes/0.1/208），尾递归回跳那条路径也已修复（见.ai_changes/0.1/211二.5），
        本次补上的是"非原生被调方的普通调用"这条剩下的路径。

        **函数值调用**（经Function结构体）同样要登记（见.ai_changes/0.1/213二.2的
        专项验证结论）：被调方在编译期不可知，但"形参不转移所有权"这一点与
        非原生被调方完全一致——闭包体与被调函数的形参槽位约定相同（形参只是
        借用，函数级统一释放只覆盖本函数体声明的变量与返回值槽位），故实参
        那一份计数同样无人释放。实测（p213M_fnvalue：`f((1, 2))`重复2000次）
        改前净增约48字节/次（元组）、约56字节/次（数组字面量）——与开发疑问
        记录212三.2修掉的普通调用同一形状；改后净增0字节，返回值仍正确。

        **异步**调用同样登记（第243轮修正，见.ai_changes/0.1/243五·12）：实参被打包进
        本次调用自己分配的实参元组（见as_async），元组**另持**一份对象计数
        （ClosureCallArgs.front_text对每个对象成员retain），故元组自身的释放不会
        归还承载临时量的那一份——改前此处以"由元组释放"为由整条跳过登记，字面量
        实参的承载临时量因此无人释放：`async int32 r = take((1, 2));`、经函数值/
        方法值的异步调用每次泄漏一个元组/数组（实测56~64字节/次，20000次净增
        1.12MB，见探针agExpl243A/mk17b）。登记后由语句的临时变量释放归还承载
        临时量那一份，元组的持有不受影响（释放点都在入队之后，任务期间靠元组
        自己的那份计数保活）。
        尾递归调用的同名重载早已如此登记（见TailRecursiveCallOp._own_arg_temporaries），
        本次只是让普通调用与它一致。

        Args表达式存放在_arg_list/_kwarg_dict（列表与字典，非Expression字段），
        基类的表达式图遍历到不了，故按本属性在**每一层调用**上各自登记（基类
        遍历对每个节点取用本属性，见declared_temporaries）：原先只在顶层调用
        登记一份，嵌套调用的实参临时量因此从不被释放——`dirname(join([...]))`
        的内层join的数组字面量实参每轮泄漏224字节（见.ai_changes/0.1/210二.4）。

        :return: 本调用实参位置上待由所属语句释放的临时变量。
        """
        return tuple(temp for temp in
                     (arg.transferred_temp for arg in self._arg_list + list(self._kwarg_dict.values()))
                     if temp is not None)

    def _is_native_callee(self) -> bool:
        """判断被调方是否为原生函数/方法（无Viola函数体）。

        判据是被调符号的is_native：运行库函数、运行库方法以及编译器生成的数组
        方法都是原生（其实现不接管实参所有权）。函数值调用（_call_struct，
        经运行库的Function结构体）在编译期无法判定目标，按非原生处理（不登记，
        实参由被调方按形参释放）。

        注意`_call_dynamic`不是"目标未知"的判据：它表示"调用带接收者"（非静态
        方法把接收者作为首个实参传入），数组方法、字符串方法都属于这一类。
        """
        if self._call_struct:
            return False
        if isinstance(self._func, (FunctionName, MethodName)):
            return self._func.is_native
        return False

    @property
    def _own_declared_temporaries(self) -> list[VariableName]:
        """无返回值目标的调用按需建立的临时变量（见_ensure_lazy_ret）。

        **同步**的多返回值调用按返回值类型建立的丢弃槽位（见set_discard_returns）
        同样登记：返回值由被调方经指针直接写入槽位、槽位自持一份计数，而槽位
        无人读取（不出现在任何语句的used_variables里），只能在函数级统一释放
        这一路径上归还（与_lazy_ret_temp同一条路径）。异步的丢弃槽位**不**登记：
        其对象由本次调用的返回元组持有，等待之后随返回元组的释放一并销毁，
        再释放一次会把仍在元组里的对象析构掉（见.ai_changes/0.1/138、141、192）。
        """
        result: list[VariableName] = []
        if self._lazy_ret_temp is not None:
            result.append(self._lazy_ret_temp)
        if not self._is_async:
            result.extend(self._discard_returns)
        if len(self._value_ret_slots) > 0:
            # 多返回值调用的返回槽位与其元组临时变量（见_ensure_tuple_value）：
            # 槽位自持一份、元组再持一份，两条都由本路径归还
            result.extend(self._value_ret_slots)
            tuple_temp: Optional[VariableName] = self._returns_tuple.transferred_temp
            if tuple_temp is not None:
                result.append(tuple_temp)
        return result

    @property
    def _callee_return_types(self) -> list[TypeName]:
        """获取被调函数的返回值类型列表（按返回值顺序）。"""
        if isinstance(self._func, FunctionName):
            return list(self._func.type.returns)
        if self._func_expr is not None:
            # noinspection PyTypeChecker
            func_type: TypeName = self._func_expr.return_type
            if isinstance(func_type, FunctionTypeName):
                return list(func_type.returns)
        return []

    def _ensure_ret_temps(self) -> None:
        """按需为返回值目标建立与被调函数返回类型一致的中转临时变量（见.ai_changes/0.1/145）。

        同步调用按"目标变量的地址"逐个传递返回值指针，被调函数按自身声明的返回
        类型写入：目标变量窄于返回类型时（如以int接收size_t）越界覆盖相邻变量，
        宽于时仅低字节被写入（高位保留原值）。两种写法在语言层面都允许——声明
        语句的类型检查允许基本类型间的隐式转换，故在C层按语言规则补齐：先用
        被调函数返回类型的临时变量接收，调用后再隐式转换赋给目标。

        异步调用的返回值经返回元组传递，元组成员按被调函数声明的返回类型构造
        （见_async_ret_types），取回时按C隐式转换赋给目标，故不需要中转。
        """
        if self._ret_temps_source is self._returns_list:
            # 已按当前返回值目标建立（head_text与front_text可能各求值一次）
            return
        self._ret_temps_source = self._returns_list
        self._ret_temps = []
        self._ret_temp_decls = []
        self._member_conv_guard_names = {}
        if self._is_async:
            return
        callee_types: list[TypeName] = self._callee_return_types
        if len(callee_types) != len(self._returns_list):
            # 返回类型与被调函数声明不符（如被调函数不可解析）：不做中转
            return
        for target, callee_type in zip(self._returns_list, callee_types):
            if target.type.c_assigning_name == callee_type.c_assigning_name:
                # C层类型一致（含size_t与uint64等同C名的别名）：直接以目标地址接收
                self._ret_temps.append(None)
                continue
            temp: LocalVariableName = LocalVariableName(
                self._src_info, "$_ret$" + str(self._symbol_table.get_counter()), callee_type)
            self._ret_temps.append(temp)
            # 显式给初值：被调函数上报异常时可能未写入全部返回值，
            # 转换赋值不应读取未初始化的栈值（与丢弃用返回值目标一致）
            zero: str = "NULL" if temp.is_object else "0"
            self._ret_temp_decls.append(f"{temp.type_name_pair_calling} = {zero};")

    def _ret_slot_text(self, index: int) -> str:
        """获取一个返回值目标在同步调用实参中的写法（经中转变量或直接取地址）。"""
        temp: Optional[LocalVariableName] = self._ret_temps[index] \
            if index < len(self._ret_temps) else None
        if temp is not None:
            return temp.as_ptr()
        target: VariableName = self._returns_list[index]
        return target.name if target.is_return else target.as_ptr()

    def _ret_convert_text(self) -> str:
        """获取把中转变量按隐式转换赋给返回值目标的代码（无中转时为空）。

        成员之间短路（见232.txt二.4的答复）：第二个及以后的**浮点->整型**转换以
        "转换序列开始以来的异常缓存值未变"为守卫。同一次调用的多个成员同时转换
        失败时（`int8 m, int32 n = two(0.0/0.0, 3.0e9);`），两次助手调用都排在
        本段里、语句末尾的跳转之前——第二个失败按"后抛优先"抢成主异常、第一条
        退到suppressed链上（见232.txt一.37）。守卫使第一条失败之后不再尝试后续
        转换：异常缓存与快照不同即说明本次序列里已有转换上报，本成员的助手调用
        与写回一并跳过（同步用带开关的float_int_sync_exc_text——本段的唯一上报点
        就是这些助手，见232.txt二.4"关闭开关即零开销"）。

        用快照比较而不是`$$exc == NULL`：finally体在异常传播路径上执行时$$exc
        本就非空，那种情况下本次调用的转换仍须照常执行（与调用自身的保护式守卫
        同一口径，见front_text的`_exc_before_name`）。
        """
        # 先把每个目标拆成（赋值文本，是否浮点->整型转换）两元组，再决定是否
        # 需要守卫——只有**两个及以上**转换成员时才产生快照与守卫代码。
        prepared: list[tuple[str, bool]] = []
        for index, target in enumerate(self._returns_list):
            temp: Optional[LocalVariableName] = self._ret_temps[index] \
                if index < len(self._ret_temps) else None
            if temp is None:
                continue
            # 返回值槽位在C层为指针形参，赋值需解引用（is_return）。
            # 中转变量为被调函数的返回类型：赋给父类类型的目标时补显式C转换
            # （见.ai_changes/0.1/159），浮点->整型时走运行期检查助手
            # （见float_int_convert_text与.ai_changes/0.1/232三；被调方返回float64、
            # 调用方以int接收的转换原先在此静默截断/UB）
            deref: str = "*" if target.is_return else ""
            converted: Optional[str] = float_int_convert_text(
                VariableRef(self._src_info, self._symbol_table, temp), target.type)
            is_convert: bool = converted is not None
            if converted is None:
                converted = implicit_cast_prefix(temp.type, target.type) + temp.name
            if is_convert:
                # 失败赋值不得写入转换回退值（.ai_changes/0.1/249二.4，250二.5/二.6）：
                # 返回值目标的转换写回发生在本段（AssignStmt的单目标分支看不到
                # CallOp右值，见statement._inner_text），原先`this.n = makeNan();`
                # （被调方返回float64、成员为int32）在助手上报ValueError之后照常
                # 写入回退值0、旧值丢失。250起按249.txt二.5的答复推广到全部目标：
                # 局部量/形参/返回值槽位/成员的转换失败都不写回退值。
                # 与statement.py同一写法：先转换进临时量，本段求值未新增异常
                # 才写入目标。快照比较而不是判空：清理路径进入本调用时$$exc与
                # 槽位本就持有正在传播的异常，判空会连正常写回一并跳过。
                # 名字按返回值下标缓存（见__init__）：front_text可能被求值多次。
                guard_names: Optional[tuple[str, str, str]] = \
                    self._member_conv_guard_names.get(index)
                if guard_names is None:
                    guard_names = (
                        "$$_cvtExc$" + str(self._symbol_table.get_counter()),
                        "$$_cvtLexc$" + str(self._symbol_table.get_counter()),
                        "$$_cvt$" + str(self._symbol_table.get_counter()))
                    self._member_conv_guard_names[index] = guard_names
                cvt_exc, cvt_lexc, cvt_name = guard_names
                # 守卫用**调用前**的快照（见exc_before_text；front_text先输出它们，
                # 本段在调用与调用后的同步之间渲染）：被调方抛出（哪怕一个返回
                # 值都没写）时槽位快照必然变化，写回因此被跳过、目标保留旧值
                # （探索缺陷agExpl250B/D5：原先快照取在转换开始时，被调方的零
                # 初始化中转量被当作成功转换写进目标）。清理路径上进入调用时
                # 槽位本就持有正在传播的异常：快照比较照常允许本次成功调用写回。
                # 若快照因某种渲染顺序尚不存在（防御），退回本段自取快照。
                if self._exc_before_name is not None and self._lexc_before_name is not None:
                    pre_exc: str = self._exc_before_name
                    pre_lexc: str = self._lexc_before_name
                    guard_prefix: list[str] = []
                else:
                    pre_exc, pre_lexc = cvt_exc, cvt_lexc
                    guard_prefix = [
                        f"{EXCEPTION_T} *{cvt_exc} = $$exc;",
                        f"{EXCEPTION_T} *{cvt_lexc} = listener->exception;",
                    ]
                prepared.append((
                    "\n".join(guard_prefix + [
                        f"{target.type.c_calling_name}{cvt_name} = {converted};",
                        f"if ($$exc == {pre_exc} && listener->exception == {pre_lexc}) {{",
                        f"\t{deref}{target.name} = {cvt_name};",
                        "}",
                    ]), is_convert))
            else:
                prepared.append((f"{deref}{target.name} = {converted};", is_convert))
        if sum(1 for _, is_convert in prepared if is_convert) < 2:
            return "\n".join(text for text, _ in prepared)
        if self._conv_exc_name is None:
            self._conv_exc_name = "$$convExc$" + str(self._symbol_table.get_counter())
        results: list[str] = [f"{EXCEPTION_T} *{self._conv_exc_name} = $$exc;"]
        seen_converts: int = 0
        for text, is_convert in prepared:
            if is_convert and seen_converts > 0:
                results.append(symbol_module.float_int_sync_exc_text())
                results.append(f"if ($$exc == {self._conv_exc_name}) {{")
                # 成员目标的守卫块是多行的（见上）：逐行缩进；单行文本与
                # 原先的"\t" + text逐字节相同，非成员目标的形状不变
                results.append("\n".join("\t" + line for line in text.split("\n")))
                results.append("}")
            else:
                results.append(text)
            if is_convert:
                seen_converts += 1
        return "\n".join(results)

    def as_inline(self, inline_mapping: dict[str, str]) -> "Expression":
        new_expr: CallOp = copy(self)
        new_expr._func_expr = new_expr._func_expr.as_inline(inline_mapping)
        new_expr._inline_mapping = inline_mapping
        for i, arg in enumerate(new_expr._arg_list):
            new_expr._arg_list[i] = arg.as_inline(new_expr._inline_mapping)
            new_expr._inline_mapping.update(new_expr._arg_list[i].inline_mapping)
        for k, arg in new_expr._kwarg_dict.items():
            new_expr._kwarg_dict[k] = arg.as_inline(new_expr._inline_mapping)
            new_expr._inline_mapping.update(new_expr._kwarg_dict[k].inline_mapping)
        # 整元组目标的延迟转换缓存引用了返回元组文本，内联后不能沿用
        # （见.ai_changes/0.1/256二.2）
        new_expr._async_tuple_convert = None
        new_expr._async_tuple_conv_guard = None
        if new_expr._func_expr is not self._func_expr:
            # 与substitute同理：被调方替换为副本后恢复"本调用 ↔ 被调方"互指
            # （见is_callee与_method_value）
            new_expr._func_expr.bind_parent(new_expr)
        return new_expr

    def check_tail_recursive(self, func_name: str) -> "CallOp":
        """把满足尾递归条件的自调用改写为跳回本函数开头的循环（见.ai_changes/0.1/209、211）。

        被调方由不带接收者表达式的 VariableRef 直接引用时（普通函数自递归），只要名字
        与本函数相同即可转换——**多返回值同样支持**（见.ai_changes/0.1/240）：循环回跳后
        本函数的返回槽位指针就是被调方写返回值的槽位指针（自调用按身份把本函数的返回
        槽位逐个传下去），末轮迭代写槽位与递归版本的逐层写同一批槽位等价；转换本身
        不需要在回跳前搬运返回值。多返回值的安全前提是"赋值目标恰为本函数的返回槽位、
        且顺序与声明一致"——这一判据需要语句的赋值目标表，由语句侧在转换后校验
        （见statement._tco_targets_transfer_return_values：目标不是返回槽位或顺序
        不符时不采用转换结果），本方法只负责"名字相同"的识别。方法调用（`this.acc(...)`）经set_func
        解析后_func同样是FunctionName，但其_func_expr是AttrOp：实例方法调用是**动态
        分派**（见_call_dynamic，接收者作为_arg_list[0]、经虚表调用），子类可以重写该
        方法；若把自调用改写成"跳回本函数开头"，就会绕过虚表分派、在子类实例上执行基类
        实现——语义错误。故方法自递归还要额外满足"运行时必然调用到本函数自身"的判据
        （见_method_self_call_targets_this_function，.ai_changes/0.1/211三：**方法所在类
        非泛型、且没有子类重写该方法**时才允许优化，判据取保守方向、无法判定即不优化），
        不满足时保持"普通递归调用"原样返回（深递归仍会栈溢出，属既有行为，
        见.ai_changes/0.1/210二.8）。判据取_func_expr而非_func，正是为了区分两类自调用；
        TailRecursiveCall.from_call_op中的内部不变量检查保留，作为真正的内部防线。
        """
        if isinstance(self._func, FunctionName) and func_name == self._func.name:
            if isinstance(self._func_expr, VariableRef):
                return TailRecursiveCall.from_call_op(self)
            if self._is_static_self_call():
                return TailRecursiveCall.from_call_op(self)
            if self._method_self_call_targets_this_function():
                method: Optional[MethodName] = self._method
                if method is not None and method.cls is not None:
                    # 记下"本趟为这个类的这个虚方法身份下发过优化"：之后才登记进来的
                    # 重写事实据此把相关模块标记为重编（见.ai_changes/0.1/212二.1；
                    # 身份取virtual_identity，见213二.9）
                    symbol_module.note_method_tail_recursive_applied(
                        method.cls.name, method.virtual_identity)
                return TailRecursiveCall.from_call_op(self)
        return self

    def _is_static_self_call(self) -> bool:
        """判断本调用是否为"静态方法对自身的静态调用"（见.ai_changes/0.1/212二.20）。

        静态方法（含`fn`方法与泛型静态方法的实例）不参与虚分派：调用点在编译期按
        静态类型（类名或对象变量的静态类型）解析到**唯一**的实现，子类重写不会改变
        这次调用落到哪个C函数（见MethodName.is_virtual；静态方法不占虚槽位）。故
        "跳回本函数开头"与普通递归调用等价，"有子类重写则不优化"的顾虑不适用。

        判据：被调方是静态方法（`_func.name`与本函数相同由check_tail_recursive保证——
        生成阶段静态方法按自身C名调用，重写者另有自己的方法名）。构造函数也是静态
        方法（见MethodName.is_virtual的说明），但它的返回值是`this`（首个形参为
        出参指针），不作为本判据覆盖的形状：构造函数自递归极不常见，且其"返回值
        赋值"语义与普通方法不同，宁可保守不优化。
        """
        method: Optional[MethodName] = self._method
        if method is None or not method.is_static or method.cls is None:
            return False
        return method.bare_name != "__new__" and method.bare_name != "__del__"

    def _method_self_call_targets_this_function(self) -> bool:
        """判断本调用是否为"运行时必然调用到本函数自身"的方法自递归（见.ai_changes/0.1/211三）。

        背景：方法自递归原先一律不优化（见.ai_changes/0.1/210二.8），因为实例方法经接收者
        的虚函数表分派，子类重写时"跳回本函数开头"会在子类实例上执行基类实现。本轮
        按.ai_changes/0.1/211三的答复放开：**只有在方法所在类非泛型、且没有子类重写该方法
        时才允许优化**；"没有重写"由编译器判定，判据先取保守方向——任何一项无法判定即
        返回False（不优化），宁可保留普通递归调用（其深层会栈溢出、属既有行为），也不
        改变语义。

        判定的前提（本会话实测，p211A_diag3.py）：VM执行命令流所用符号表来自前端的
        符号表缓存，**整模块的类（含本文件中后声明的类）在命令执行之前就已全部登记**，
        故检查时刻可以完整枚举本编译单元的类集合（探针p211A_tco_ii_override：检查
        main$A$acc$_0$_0的自调用时，后声明的main$B及其重写副本都已在表中）。

        各项条件（全部满足才允许优化）：
        ① 是带接收者的方法调用（_call_dynamic为真时接收者已作为_arg_list[0]，见set_func），
           且接收者表达式必须写在本方法体的this上（接收者是任意同类型对象的调用不优化：
           其分派同样可能落到重写实现上，无法就近判定）；
        ② 方法自身参与虚方法分派，且不是静态方法、原生方法、泛型方法（含泛型方法的
           实例与伪实例）——这些方法的C名在调用点静态解析、不占虚槽位，其"唯一实现"
           另有保证（见MethodName.is_virtual的说明），本判据不覆盖；
        ③ 所在类是非泛型的普通类（泛型类模板与泛型实例的方法名由实例化产生，见
           .ai_changes/0.1/102）、不是接口（接口无实现体）、且实例结构体含$$vtable（编译器
           内置的string等类型与运行库共用C结构体、不经$$vtable分派，见.ai_changes/0.1/170(a)）；
        ④ 接收者是本方法体的this形参：与形参表首名比对（_func.arg_names[0]，即_this——
           前端把this关键字解析为_this，且用户变量不允许叫_this，探针p211A_tco_shadow
           实测"Variable _this is already declared."），且其静态类型必须就是方法所在的
           类本身；
        ⑤ 本类确实为该虚方法身份登记了虚槽位（与既有_virtual_slot同一判据：槽位不存在
           时调用按静态名直接进行，不属本判据覆盖的情形）；
        ⑥ 本编译单元符号表内所有后代类（沿parent链判定）在该身份上都解析到本函数
           （即没有任何子类重写该方法；子类若不重写，继承副本的C名与基类一致——
           实测main$B的方法表里继承副本名为main$A$acc$_0$_0，见p211A_diag3.py）；
        ⑦ **别的模块**里的后代类也不重写它（见.ai_changes/0.1/212二.1）：重写者可能
           定义在另一个模块（乙导入甲，故编译甲时乙的类还不在符号表里），故按
           symbol的跨模块类登记表查询（那个表由各模块编译/跳过时登记，见
           symbol.class_method_overridden_elsewhere）。

        注：原判据还要求"本实现不是祖先类中同一身份的另一个实现"（自身是重写者时
        保守不优化，见p211A_report.md的残余问题）。该条已按.ai_changes/0.1/212二.2的
        答复放宽：接收者就是本方法体的this，进入本实现本身就说明运行时分派在此
        对象上落到本实现，自调用点上的再次分派会落到同一个槽位内容，故自身是
        重写者时优化同样安全。

        不缓存在本调用上：泛型实例化会在编译过程中新增类（如Box__1），缓存会漏看它们。
        """
        # ① 带接收者的调用，且接收者是一个表达式（AttrOp）——即写在某个对象上的调用
        if not self._call_dynamic or not isinstance(self._func_expr, AttrOp):
            return False
        method: Optional[MethodName] = self._method
        if method is None:
            return False
        # ② 必须经虚槽位分派
        if not method.is_virtual or method.is_native or method.is_generic \
                or method.is_pseudo_generic_method:
            return False
        cls: Optional[ClassName] = method.cls
        # ③ 非泛型的普通类
        if cls is None or cls.is_generic or cls.is_generic_instance \
                or cls.is_generic_pseudo_instance or cls.is_interface or not cls.has_vtable_property:
            return False
        # ④ 接收者必须是本方法体的this，且静态类型就是方法所在的类
        if len(self._arg_list) == 0 or len(self._func.arg_names) == 0:
            return False
        receiver: Expression = self._arg_list[0]
        if not isinstance(receiver, VariableRef) or receiver.var.name != self._func.arg_names[0]:
            return False
        receiver_type: Optional[TypeName] = receiver.return_type
        if not isinstance(receiver_type, ClassName) or receiver_type.name != cls.name:
            return False
        # ⑤ 该身份在本类有槽位
        if cls.virtual_slot_index(method.virtual_identity) is None:
            return False
        # ⑥ 本编译单元内的后代类都不重写它
        if self._method_identity_implemented_elsewhere(cls, method) is not None:
            return False
        # ⑦ 别的模块里的后代类也不重写它（跨模块判据，见.ai_changes/0.1/212二.1）。
        # 登记表里没有本类（本模块本次编译尚未登记）时同样返回None：那时"本类没有
        # 后代"这个结论本就没依据——但本模块的这次编译若真的下发了优化，结算
        # （symbol.finish_class_facts_pass）会因"本趟出现了新事实"而要求重跑一趟，
        # 那时判据看到的事实集才是完整的（见.ai_changes/0.1/212二.1）。
        # 身份按virtual_identity比对（裸名＋形参类型名元组）：同名不同形参的重载
        # 是两个身份，不会让彼此失去优化（见.ai_changes/0.1/213二.9）
        return symbol_module.class_method_overridden_elsewhere(
            cls.name, method.virtual_identity) is None

    def _method_identity_implemented_elsewhere(self, cls: ClassName,
                                               method: MethodName) -> Optional[str]:
        """在本编译单元的后代类中查找同一虚方法身份的其它实现（见.ai_changes/0.1/211三）。

        返回找到的第一个"不是本函数"的实现的C名（放弃优化的判据），全部指向本函数时
        返回None。身份的判据与虚槽位一致（见MethodName.virtual_identity），C名与
        self._func.name比对：继承副本的C名与基类实现相同（同一个C函数），故"重写"就等于
        "同一身份上出现了另一个C名"。

        本单元符号表里的类（含本文件后面声明的类、以及从导入模块带进来的类）：
        泛型实例化还会在编译过程中新增类，故**不缓存**枚举结果。
        祖先链方向不再查：本实现自身是重写者时也允许优化（见.ai_changes/0.1/212二.2，
        理由见_method_self_call_targets_this_function）；**别的模块**里的后代由
        跨模块判据负责（见同处判据⑦）。
        """
        identity: tuple[str, tuple[str, ...]] = method.virtual_identity
        our_name: str = self._func.name
        for other in self._classes_in_unit():
            if other.name == cls.name:
                continue
            parent: Optional[ClassName] = other.parent
            while parent is not None and parent.name != cls.name:
                parent = parent.parent
            if parent is None:
                # 不是本类的后代（含无关的类与父类方向）
                continue
            found: Optional[str] = self._identity_implementation_in(other, identity, our_name)
            if found is not None:
                return found
        return None

    @staticmethod
    def _identity_implementation_in(target: ClassName, identity: tuple[str, tuple[str, ...]],
                                    our_name: str) -> Optional[str]:
        """获取类target中"同一虚方法身份、但不是本函数"的实现的C名（没有则None）。

        任何同名不同C名的条目都放弃优化（包含抽象、静态等各类方法：宁可保守）。
        """
        for (_name, _types), candidate in target.methods.items():
            if candidate.name == our_name:
                # 本实现的副本（继承副本的C名与基类实现相同）：不是重写
                continue
            if candidate.virtual_identity == identity:
                return candidate.name
        return None

    def _classes_in_unit(self) -> list[ClassName]:
        """列出本编译单元符号表中登记的全部类（见.ai_changes/0.1/211三的判据⑥）。

        每一次判定都重新枚举：泛型实例化会在编译过程中新增类，缓存会漏看它们。
        """
        result: list[ClassName] = []
        for symbol in self._symbol_table.symbols.values():
            if isinstance(symbol, ClassName):
                result.append(symbol)
        return result

    @property
    def touches_wrapper_object(self) -> bool:
        """本次调用是否涉及wrapper/unsafe类的对象（见.ai_changes/0.1/244二.1）。

        涉及=以下任一成立：
        - 被调**方法的声明类**是wrapper/unsafe类（`c.bump(1)`、静态方法与构造
          `file(...)`、`string.fromInt(v)`）；
        - 接收者或任一实参的静态类型是wrapper/unsafe类的实例（`bump(c1, N)`、
          `read(f)`、`text.lower()`；接收者在动态调用里已并入_arg_list首位）。

        异步语句据此退化为同步（见statement._calls_unsafe_class_method）：
        这类调用可以读写该对象的非安全状态，与"async语句自己声明的unsafe变量"
        同一原因不能放到工作线程上执行。判据只看类型（调用图分析是0.2的事），
        故`async read(f)`这类只读调用也会同步执行——这正是答复(b)给出的代价。
        实参类型取不到时（未解的重载占位等）按"不涉及"处理：那种实参由既有
        检查报错，不在本判据里抢报。
        """
        if self._method is not None and _is_wrapper_or_unsafe_class(self._method.cls):
            return True
        # 变量里存着的**方法值**（`auto mv = w.probe; async int r = mv(5);`，
        # 见.ai_changes/0.1/244五·32）：调用经函数结构体走，_method为空、接收者
        # 也不在实参表里（绑定形态的接收者被值捕获），单看这次调用的类型认不出
        # 它落在wrapper类的方法上——实测该形状仍上工作线程、并发写unsafe成员
        # 丢失更新（探针agExpl244A/p03_lostupdate：4任务×2000得7033/6118）。
        # 登记表（record_method_value_vars）在方法值赋给变量时记下方法身份，
        # 此处按被调变量查它
        func_expr: Optional[Expression] = self._func_expr
        if isinstance(func_expr, VariableRef):
            entry: Optional[tuple[MethodName, bool]] = method_value_of_var(func_expr.var)
            if entry is not None and _is_wrapper_or_unsafe_class(entry[0].cls):
                return True
        args: list[Expression] = [a for a in [*self._arg_list, *self._kwarg_dict.values()]
                                  if a is not None]
        for arg in args:
            try:
                arg_type: Optional[TypeName] = arg.return_type
            except CompilerException:
                continue
            if _is_wrapper_or_unsafe_class(arg_type):
                return True
        return False

    @property
    def _managed_check_indices(self) -> list[int]:
        """获取需要"运行期串行化判定"的实参下标（见_uses_managed_enqueue）。

        判据：实参的**静态类型是接口**（`ClassName.is_interface`；cpart接口
        除外，那种类型没有类型信息与虚表，见runtime.h）。接口由谁实现只由
        运行期决定——实现类可能是源码里声明的wrapper/unsafe类，这是答复
        二.9点名的形状，也是五·33实测的形状（`I i = wi; async uint32 n =
        loopI(i, 2000);`：接口类型的实参传给自由函数，动态落到wrapper实现）。
        接收者（动态调用里已并入实参表首位）与位置/关键字实参一视同仁——
        静态判据对实参的覆盖范围正是"接收者或任一实参的静态类型是wrapper/
        unsafe类的实例"（见touches_wrapper_object），运行期判定按同一范围
        取"静态类型看不出、只好问运行期"的实参。

        静态判据已命中的实参不会走到这里（整个语句先退化为同步，见statement.
        _calls_unsafe_class_method）；编译器内置类（string/file/异常族）的静态
        类型已被is_source_wrapper命中，也不在此列。

        **具体类**的实参同样在列（本轮探索发现并补齐，见.ai_changes/0.1/245五）：
        静态类型是普通类、动态类型是wrapper派生类的形状（`class Base{...}` +
        `wrapper class WDerived extends Base{...}` + `Base b = w; async f(b);`）
        静态判据与"只查接口实参"的旧判据都看不到——实测4个任务各2000次递增得
        7108（丢更新，探针scratch_M245/main/p9_base_wrapper）。判据取"实例的
        C结构体含$$vtable"的类（has_vtable_property，接口一并算；编译器生成的
        类/接口都有该字段，运行库共用的内置类型没有、cpart类没有）；运行期
        isUnsafeManagedObject对**非**wrapper/unsafe类的实例返回假，行为不变。

        返回值是_arg_list下标，同时也是实参元组成员下标（$0/$1/...）：判定
        读元组成员，不重新求值实参表达式（有副作用的实参不会被多执行一次）。
        函数值调用（_call_struct）同样在列：其位置实参经闭包结构体**按位置**填入
        前部槽位（`$i = 位置实参[i]`，见ClosureCallArgs.front_text），下标与
        _arg_list一一对应；关键字实参保留在_kwarg_dict、由运行期按名匹配填槽
        （折进_arg_list只发生在具名函数/方法调用，见set_func），故本判据的下标
        只落在位置实参上。p16实测`fv(iw, 1)`（fv是具名函数值、iw静态类型是接口、
        动态落到wrapper实现）此前仍上工作线程并发写wrapper状态（main=0 worker=4）。
        槽位空值为NULL，运行期入口对NULL返回假（见runtime.c的
        isUnsafeManagedObject）。**函数值**实参走的判据另见
        _managed_function_check_indices。
        """
        indices: list[int] = []
        for index, arg in enumerate(self._arg_list):
            try:
                arg_type: Optional[TypeName] = arg.return_type
            except CompilerException:
                # 类型取不到（未解的重载占位等）：由既有检查报错，不抢报
                continue
            if isinstance(arg_type, ClassName) and not arg_type.is_c_part \
                    and (arg_type.is_interface or arg_type.has_vtable_property):
                if self._statically_unmanaged_class(arg_type):
                    # 编译期可判"恒不命中"的具体类：不生成运行期判定（见该方法）
                    continue
                indices.append(index)
        return indices

    @staticmethod
    def _statically_unmanaged_class(cls: ClassName) -> bool:
        """判断一个具体类的实例是否**恒不**按wrapper/unsafe类对象参与串行化。

        见.ai_changes/0.1/246二.7的答复"如果实现起来不难，可以现在做"：静态类型是
        **final**类时，运行期动态类型就是该类自身（编译器在类声明处拒绝继承它：
        `Class X is final and can not be inherited.`，见symbol读取父类的分支），
        而该类自身的祖先链上没有任何wrapper/unsafe类时其类型信息的$flags恒为0
        （见definition._is_unsafe_managed_class与runtime.h的
        VIOLA_CLASS_FLAG_UNSAFE_MANAGED），运行期判定必然返回假——该实参因此
        不必生成`isUnsafeManagedObject(...)`调用（改前每个这类实参每次async调用
        多一次判定）。

        非final的具体类可被wrapper/unsafe类继承（`class Base` + `wrapper class
        WDerived extends Base`，见.ai_changes/0.1/245五·33/F7的实测形状），动态类型
        要到运行期才知道，必须保留判定。**接口**同理（实现者可能是任意wrapper
        类），一律保留。

        更宽的"编译期常量折叠"（"整个项目里没有该类的wrapper/unsafe后代"）需要
        全项目的后代事实表——现有跨模块类登记表（_CLASS_PARENT）不记wrapper/
        unsafe标记，且渲染发生在各模块编译途中、后编译模块的类还不可见，做对
        需要扩展登记记录并接入"新事实到期即重编"的第二趟判据（见.ai_changes/0.1/
        246二.7的答复留待0.2）。本判据只认**编译期无条件成立**的形状。
        """
        if cls.is_interface:
            # 接口的实现类只由运行期决定（可能是任意wrapper/unsafe类），一律保留判定
            return False
        cursor: Optional[ClassName] = cls
        while cursor is not None:
            if cursor.is_wrapper or cursor.is_unsafe or cursor.is_source_wrapper:
                # 自身/祖先受管：静态判据（touches_wrapper_object）本应先命中、
                # 整个调用退化为同步；走到这里说明判据没命中，保守起见保留判定
                return False
            origin: Optional[ClassName] = cursor._generic_origin
            if origin is not None and (origin.is_wrapper or origin.is_unsafe):
                return False
            cursor = cursor.parent
        return cls.is_final

    @property
    def _managed_function_check_indices(self) -> list[int]:
        """获取"函数值实参"里需要运行期串行化判定的实参下标（见_uses_managed_enqueue）。

        判据：实参的静态类型是**函数类型**（FunctionTypeName，含异步函数类型
        为其派生类）。形如`auto bv = c.bump; async uint32 n = loopF(bv, 2000);`
        的调用——被调方loopF是具名函数、其形参是函数值：调用点看不到任何
        wrapper对象，静态判据（touches_wrapper_object）与实参类型判据
        （接口/具体类，见_managed_check_indices）都命中不了；而bv可能是绑定到
        wrapper类接收者上的方法值（每轮递归里loopF会同步调用它），此前4任务×
        2000递增丢失更新（探针p03_lostupdate的A，实测7014/7464/7185）。

        函数值的$managed标志在**绑定/创建处**写死并随值走（见runtime.h的
        Function结构体与BoundMethodValue._managed_flag_text）：具名函数封装与
        闭包恒假（普通闭包经形参传入保持真异步），绑定到wrapper/unsafe类接收者
        的方法值恒真，绑定到接口/具体类接收者的按运行期动态类型判定——正是
        "调用点看不出、只好问运行期"的同一手段，只不过问题对象是随值流动的。
        这里只按实参下标读元组成员（$0/$1/...），不重新求值实参表达式；NULL
        函数值由运行库入口返回假（空值在调用点另有检查）。
        """
        indices: list[int] = []
        for index, arg in enumerate(self._arg_list):
            try:
                arg_type: Optional[TypeName] = arg.return_type
            except CompilerException:
                continue
            if isinstance(arg_type, FunctionTypeName):
                indices.append(index)
        return indices

    @property
    def _managed_callee_check_text(self) -> Optional[str]:
        """获取"被调函数值的$managed标志"判定文本（结构体调用；不适用时None）。

        `async f(x)`里f是函数类型的变量/成员（_call_struct）时，调用点看不到
        任何wrapper对象——f可能正是某个wrapper类接收者上的方法值，而它是不是，
        只有读随值走的$managed才知道（见_managed_function_check_indices）。
        函数类型取不到（泛型占位等）时不生成判定，调用保持原行为。

        读的是被调表达式文本（与call->func的生成读同一表达式）：文本已被调用
        点多次读取（syncPtr/asyncPtr、$capture、argNames），此处再多读一次是
        同一实践；NULL由运行库入口返回假（空函数值的上报见_null_function_value_check）。
        """
        if not self._call_struct or self._func_expr is None:
            return None
        # noinspection PyTypeChecker
        if not isinstance(self._func_expr.return_type, FunctionTypeName):
            return None
        return (f"{MANAGED_FUNCTION_CHECK_FUNC}("
                f"({FUNCTION_T} *){self._func_expr.text})")

    def _managed_check_text(self, arg_text: str) -> str:
        """获取本次异步调用的"运行期串行化"命中判定文本（见_uses_managed_enqueue）。

        由三部分按||并成：对象实参判据（_managed_check_indices，两种调用都算）、
        函数值实参判据（_managed_function_check_indices，两种调用都算）、被调
        函数值判据（仅结构体调用，见_managed_callee_check_text）。两种调用的
        实参文本（普通实参元组/闭包实参元组）都把位置实参放在$0/$1/...前部槽位，
        下标与_arg_list一一对应（结构体调用见ClosureCallArgs.front_text）。

        :param arg_text: 实参/闭包实参元组的C文本（$0/$1/...读其成员）。
        """
        checks: list[str] = []
        if self._call_struct:
            callee_check: Optional[str] = self._managed_callee_check_text
            if callee_check is not None:
                checks.append(callee_check)
        checks.extend(
            f"{MANAGED_CHECK_FUNC}((viola$lang$ptr)({arg_text}->${index}))"
            for index in self._managed_check_indices)
        checks.extend(
            f"{MANAGED_FUNCTION_CHECK_FUNC}(({FUNCTION_T} *)({arg_text}->${index}))"
            for index in self._managed_function_check_indices)
        return " || ".join(checks)

    @property
    def _uses_managed_enqueue(self) -> bool:
        """本次异步调用是否改用"运行期判定的串行化"入队（见.ai_changes/0.1/245二.9）。

        判据：静态判据（touches_wrapper_object）未命中，但实参（含接收者）
        里有"运行期才知道会不会碰到wrapper/unsafe类对象"的候选——其动态类型
        只有运行期才判得出。候选有三类（见_managed_check_text）：

        - **接口/具体类**的实参（见_managed_check_indices）——普通调用与结构体
          调用的**位置**实参都算：`I i = wi; async uint32 n = loopI(i, 2000);`
          与`fv`是函数值时`async uint32 n = fv(iw, 2000);`的形状；
        - **函数值**的实参（见_managed_function_check_indices）：`auto bv =
          c.bump; async uint32 n = loopF(bv, 2000);`的形状——bv是不是wrapper
          类接收者上的方法值，只有随值走的$managed知道；
        - **结构体调用**的被调函数值（_call_struct，见_managed_callee_check_text）：
          `async f(x)`里f是函数类型的变量/成员时，读它自己的$managed。

        这类调用的入队生成为"先判后动"（见front_text的managed分支）：

            if (候选1命中 || 候选2命中 || ...) {
                    viola$threads$executeInline(call);   // 在调用方线程上就地执行
                    <立即等待>                            // 见_managed_inline_wait_text
            } else {
                    viola$threads$enqueue(call);          // 照常入队、真异步
            }

        命中时与静态判据命中（"退化为同步"）同一语义——本次调用涉及该对象的
        全部操作由同一线程执行（见manual_zh"unsafe与wrapper"）；就地执行后
        立即等待，把任务异常在本语句处上报（`try { r = ii.im(); } catch (...)`
        的时点与同步调用一致），且监听器/调用结构体当即释放，异常路径上不留
        悬挂的等待点。未命中时（接口的实现是普通类、函数值是具名函数/闭包）
        行为与原先完全一致。
        """
        if not self._is_async:
            return False
        if self._call_struct:
            # 结构体调用：候选是被调函数值自己的标志、接口/具体类的位置实参与
            # （位置）函数值实参的标志（槽位与_arg_list一一对应，见
            # _managed_check_text的说明）
            return self._managed_callee_check_text is not None \
                or len(self._managed_check_indices) > 0 \
                or len(self._managed_function_check_indices) > 0
        if self.touches_wrapper_object:
            return False
        return len(self._managed_check_indices) > 0 \
            or len(self._managed_function_check_indices) > 0

    @property
    def _managed_inline_wait_text(self) -> str:
        """获取"就地执行后立即等待"的C文本（见_uses_managed_enqueue）。

        与CallOp.wait_text同一形状，只多一步"把监听器变量置空"：监听器已由
        waitListener释放，front_text随后的`if (call == NULL) { discardListener(...) }`
        若照旧执行会对已释放的监听器再丢弃一次（discardListener不判"是否已入队"，
        会对同一指针二次free）。置空后该守卫与各等待点（都以调用结构体非NULL为
        守卫）一并跳过；实参/返回元组仍由各等待点既有的restores释放（那些文本
        以元组指针为守卫、位于调用结构体守卫之外，照常执行）。
        """
        return "\n".join([
            f"if ({self._call_name} != NULL) {{",
            "\t" + symbol_module.async_wait_exc_text(
                f"{LISTENER_WAIT_FUNC}({self._listener_name})",
                f"{self._listener_name}$$_executed").replace("\n", "\n\t"),
            f"\tfree({self._call_name});",
            f"\t{self._call_name} = NULL;",
            f"\t{self._listener_name} = NULL;",
            "}",
        ])

    @property
    def _kwargs_in_write_order(self) -> list[Expression]:
        """关键字实参按**书写顺序**排列的表达式列表（见.ai_changes/0.1/244二.2）。

        顺序取自_kwarg_order（add_arg按书写顺序追加）；字典本身在插入序下也是
        书写顺序，本表只是把它显式化（并防御"字典有而顺序表无"的重建路径——
        字典与顺序表在as_inline/instantiation/substitute里同键更新，正常不会发生）。
        """
        values: list[Expression] = []
        seen: set[str] = set()
        for key in self._kwarg_order:
            seen.add(key)
            value: Optional[Expression] = self._kwarg_dict.get(key)
            if value is not None:
                values.append(value)
        for key, value in self._kwarg_dict.items():
            if key not in seen and value is not None:
                values.append(value)
        return values

    @property
    def resolved_method(self) -> Optional[MethodName]:
        """解析到的方法声明（见.ai_changes/0.1/244二.1）。

        调用按方法分派（含静态方法与构造的`__new__`）时是`set_func`里落定的那条
        `MethodName`；自由函数调用、函数值/闭包调用与"接收者类型待定"的调用为None。
        异步语句据此判断"这次调用是否落在wrapper/unsafe类的方法上"（见
        statement._calls_unsafe_class_method）。
        """
        return self._method

    @property
    def wait_text(self) -> Optional[str]:
        """生成"入队后立即等待"的代码（见.ai_changes/0.1/142）。

        普通异步语句把等待推迟到变量的首次使用或块末尾，而对象更新表达式的
        各更新项相互依赖（后一项以前一项返回的新对象为接收者），必须在本调用
        之后立即等待并取回结果，故不能用前者的等待机制。
        """
        if not self._is_async or self._listener_name is None:
            return None
        # 与块的等待路径同一守卫（见.ai_changes/0.1/235二.3）：实参求值失败时任务
        # 未入队、调用结构体保持NULL，监听器已在前文就地释放——此处不再等待
        # （waitListener在listener->done为假时会死等）
        return "\n".join([
            f"if ({self._call_name} != NULL) {{",
            "\t" + symbol_module.async_wait_exc_text(
                f"{LISTENER_WAIT_FUNC}({self._listener_name})",
                f"{self._listener_name}$$_executed").replace("\n", "\n\t"),
            f"\tfree({self._call_name});",
            # 置空调用结构体，与块的等待路径写法一致
            f"\t{self._call_name} = NULL;",
            "}"
        ])

    @property
    def exc_before_text(self) -> str:
        """获取"记下实参求值前的异常缓存值"的局部变量声明（见front_text）。

        同步与异步调用都用：同步调用点据此跳过"实参求值已上报"的调用；异步
        调用点据此**跳过入队**（见.ai_changes/0.1/235二.3与front_text的异步分支）。
        写作"求值前快照"而不是"$$exc为空"：finally体在异常传播路径上执行时
        （其内调用是清理动作，必须照常执行）$$exc本就非空，以"为空"为条件会把
        清理调用一并跳过。
        """
        if self._exc_before_name is None:
            # 变量名按调用点唯一（同一块内的多个调用各自声明一个），
            # 与其它按需建立的临时变量一致（见_ensure_ret_temps）
            self._exc_before_name = "$$exc_before$" + str(self._symbol_table.get_counter())
            self._lexc_before_name = "$$lexc_before$" + str(self._symbol_table.get_counter())
        # 槽位快照与$$exc快照成对（.ai_changes/0.1/248二.12）：转换助手等"非调用
        # 形式上报点"只写listener->exception、不改$$exc；跨实参短路必须看到它。
        # 用**快照比较**而不是判空——清理路径上本语句进入时槽位本就持有正在
        # 传播的异常（编译器生成的析构/释放调用在那条路径上照常执行）。
        return (f"{EXCEPTION_T} *{self._exc_before_name} = $$exc;\n"
                f"{EXCEPTION_T} *{self._lexc_before_name} = listener->exception;")

    def _arg_hoist_temp(self, index: int, target: TypeName) -> LocalVariableName:
        """获取（或建立）一个实参提升临时量（见_sync_arg_texts）。

        名字按实参下标各取一次（与其它按需建立的临时变量一致，见
        _ensure_ret_temps）：同一调用的front_text可能被渲染到不同的C作用域
        （如正常路径与清理路径），名字一次取定、声明文本随各次渲染输出，
        对应的C作用域里各有一份，互不冲突。
        """
        temp: Optional[LocalVariableName] = self._arg_hoist_temps.get(index)
        if temp is None:
            temp = LocalVariableName(
                self._src_info, "$_arg$" + str(self._symbol_table.get_counter()), target)
            self._arg_hoist_temps[index] = temp
        return temp

    def _kwarg_materialize_temp(self, index: int, target: TypeName) -> LocalVariableName:
        """获取（或建立）一个关键字实参物化用的临时量（见_materialize_kwargs_text）。

        与_arg_hoist_temp同一手法：名字按实参下标取一次（同一调用的front_text
        可能被渲染到不同的C作用域，名字一次取定、声明文本随各次渲染输出，
        各作用域里各有一份）。**类型**与当前形参类型不一致时重建：泛型实例化
        副本上的形参已换成具体类型，模板上取的临时量类型是占位名，不能沿用
        （见.ai_changes/0.1/194、221的同类缺陷）。
        """
        temp: Optional[LocalVariableName] = self._kwarg_temps.get(index)
        if temp is None or temp.type != target:
            temp = LocalVariableName(
                self._src_info, "$_kwarg$" + str(self._symbol_table.get_counter()), target)
            self._kwarg_temps[index] = temp
        return temp

    def _materialize_arg_positions(self) -> list[int]:
        """获取需要"值物化"的实参下标，按**书写顺序**排列（见.ai_changes/0.1/246二.1）。

        物化=把实参的值读进临时量，读取时点即该实参的**书写位置**（前代码之后、
        调用守卫之前，见_materialize_args_text）。245轮只对**关键字**实参这样做
        （见_materialized_kwarg_positions）；本轮按245.txt二.1的答复"可以"推广到
        **全部实参**：C语言的实参求值顺序本就未定义，位置实参（无前代码的纯读）
        原先在C调用点按求值顺序读、落在其它实参前代码之后——`orderPair(c.n,
        b = c.bump())`得211，CPython按书写顺序先读c.n、得201（探针agKw245/p1）。

        顺序：位置实参按_arg_list顺序（位置实参一律写在关键字实参之前，见
        add_arg），随后是折入_arg_list的关键字实参、按_kwarg_order（书写顺序；
        它们在_arg_list里是**声明顺序**）。不物化的实参：常量（is_const——没有
        副作用、不会被别的实参改变，且物化会把编译期转换折叠推后到运行期，见
        implicit_cast_value_text）与类型引用（TypeRef/ClassRef，不是值）。

        返回值是_arg_list下标，同时也是异步实参元组的成员下标（$0/$1/...）。
        """
        kwarg_positions: list[int] = self._materialized_kwarg_positions()
        kwarg_set: set[int] = set(kwarg_positions)
        positions: list[int] = [i for i in range(len(self._arg_list)) if i not in kwarg_set]
        positions.extend(kwarg_positions)
        return [i for i in positions if self._materialized_arg(self._arg_list[i])]

    @staticmethod
    def _materialized_arg(arg: Optional[Expression]) -> bool:
        """判断一个实参是否要物化（见_materialize_arg_positions）。

        判据查不到时（未解的重载占位等）按"不物化"处理：那类实参由既有检查报错，
        本判据不抢报（与_managed_check_indices对return_type的处理同一口径）。
        """
        if arg is None:
            return False
        if isinstance(arg, TypeRef):
            return False
        try:
            return not arg.is_const
        except CompilerException:
            return False

    def _struct_materialize_args(self) -> list[Expression]:
        """获取结构体调用（函数值/闭包）里需要物化的实参，按**书写顺序**排列。

        见.ai_changes/0.1/246二.2与_materialize_struct_args_text：位置实参在前
        （_arg_list顺序，即书写顺序）、关键字实参按_kwarg_order。不物化的同
        _materialized_arg（常量与类型引用）。
        """
        args: list[Expression] = [a for a in self._arg_list if a is not None]
        args.extend(self._kwargs_in_write_order)
        return [a for a in args if self._materialized_arg(a)]

    def _struct_arg_temp(self, value: Expression) -> LocalVariableName:
        """获取（或建立）结构体调用实参物化用的临时量（见_materialize_struct_args_text）。

        与_kwarg_materialize_temp同一手法，但按**表达式身份**取名：结构体调用的
        关键字实参不在_arg_list里（没有实参下标），而按名打包的那条路径要到
        渲染期才按名匹配。名字一次取定使同一调用的front_text渲染到不同C作用域
        时各作用域各有一份；表里同时存**表达式自身**，使id在表存活期间不会被
        回收复用（同一个CallOp的副本共享本表，见__init__的说明）。
        临时量按值自身的类型声明（不转换）：打包点按槽位类型转换的口径不变
        （见ClosureCallArgs.front_text与implicit_cast_value_text）。
        """
        entry: Optional[tuple[Expression, LocalVariableName]] = self._struct_arg_temps.get(id(value))
        if entry is not None and entry[0] is value:
            return entry[1]
        temp: LocalVariableName = LocalVariableName(
            self._src_info, "$_sarg$" + str(self._symbol_table.get_counter()), value.return_type)
        self._struct_arg_temps[id(value)] = (value, temp)
        return temp

    def _materialize_struct_args_text(self, args: list[Expression]) -> tuple[str, dict[int, str]]:
        """把结构体调用的实参按书写顺序物化到临时量（见.ai_changes/0.1/246二.2）。

        函数值/闭包调用的实参原先由ClosureCallArgs在打包时读取：位置实参照槽位
        顺序读、关键字实参按打包循环的顺序读（两者的读取点都在**全部**实参前代码
        之后）。`fv(b = c.n, a = c.bump())`因此读到新值（CPython按书写顺序先读
        c.n）；245.txt二.2的答复"可以"——与同步直接调用同一口径：每个实参的值在
        其前代码之后读进临时量，打包只引用临时量。

        复刻_materialize_args_text的形状，但临时量按值的**自身类型**声明（按名
        匹配的关键字实参在编译期归不到某个槽位，槽位类型的转换仍在打包点做，
        见implicit_cast_value_text）；返回值是"表达式身份 → 临时量名"，由调用方
        经ClosureCallArgs.set_arg_texts交给打包。

        :param args: 待物化的实参（见_struct_materialize_args）。
        :return: (C文本, 表达式id → 临时量名)；args为空时("", {})。
        """
        if len(args) == 0:
            return "", {}
        # 编译器生成的清理/释放调用（CallOp._is_internal，见.ai_changes/0.1/249二.3）：
        # **关闭**跨实参短路，每个实参的前代码与取值都无条件执行。清理路径上
        # 同一个调用里的生成析构/释放实参彼此独立——前一个析构抛出不得阻止后一个
        # 实参求值、不得让后面的对象漏掉析构。用户调用（_is_internal为假）保持
        # 下面的逐段守卫。
        internal: bool = self._is_internal
        snapshot: str = ""
        listener_snapshot: str = ""
        lines: list[str] = []
        if not internal:
            # 跨实参短路（.ai_changes/0.1/248二.12）：与同步直接调用、异步打包同一口径。
            # 函数值调用的关键字实参在书写位置逐个求值，早先实参的求值/转换失败
            # （含转换助手、嵌套调用）必须阻止后续实参的前代码与取值。守卫比较
            # **进入本段时**的$$exc与槽位快照（不是判空）：清理路径上槽位本就持有
            # 正在传播的异常，判空会跳过生成代码的析构/释放调用。
            snapshot = "$$_satexc$" + str(self._symbol_table.get_counter())
            listener_snapshot = "$$_satlexc$" + str(self._symbol_table.get_counter())
            lines.extend([
                f"{EXCEPTION_T} *{snapshot} = $$exc;",
                f"{EXCEPTION_T} *{listener_snapshot} = listener->exception;",
            ])
        texts: dict[int, str] = {}
        for value in args:
            temp: LocalVariableName = self._struct_arg_temp(value)
            segment: list[str] = []
            pre: Optional[str] = value.front_text
            if pre is not None and pre != "":
                segment.append(pre)
            segment.append(f"{temp.name} = {value.text};")
            # 声明在守卫之外（打包/清理文本会在其后引用临时量），零初始化：
            # 段被跳过时读到的是空值而不是未初始化的指针
            lines.append(f"{temp.type.c_calling_name}{temp.name} = 0;")
            if internal:
                # .ai_changes/0.1/249二.3：生成调用的实参不设守卫，无条件求值
                lines.extend(segment)
            else:
                lines.append(
                    f"if ($$exc == {snapshot} && listener->exception == {listener_snapshot}) {{")
                lines.extend("\t" + line for line in "\n".join(segment).split("\n"))
                lines.append("}")
            texts[id(value)] = temp.name
        return "\n".join(lines), texts

    def _materialized_kwarg_positions(self) -> list[int]:
        """获取待物化的关键字实参在_arg_list里的下标，按**书写顺序**排列。

        顺序取自_kwarg_order（add_arg按书写顺序追加，见.ai_changes/0.1/244二.2）；
        下标来自set_func折入时的登记（_kwarg_index）。只含已折入_arg_list的
        关键字实参——函数值调用的关键字实参不在_arg_list里（由ClosureCallArgs
        按名打包），其前代码与值读取路径见该类。
        """
        result: list[int] = []
        keys: list[str] = list(self._kwarg_order)
        keys.extend(k for k in self._kwarg_dict if k not in keys)
        # 防御：_kwarg_index里仍有键不在上面两表（正常不会发生）
        keys.extend(k for k in self._kwarg_index if k not in keys)
        for key in keys:
            index: Optional[int] = self._kwarg_index.get(key)
            if index is not None and index < len(self._arg_list) and index not in result:
                result.append(index)
        return result

    def _materialize_args_text(self, declared_args: list[TypeName],
                               positions: list[int]) -> tuple[str, dict[int, str]]:
        """按书写顺序把实参的值物化到临时量（见.ai_changes/0.1/245二.4、246二.1）。

        245轮答复"可以物化到临时量"、246轮答复"可以"（推广到全部实参）：各实参
        的值读进临时量，读取时点即**书写位置**——前代码（副作用所在）按书写顺序
        渲染（见.ai_changes/0.1/244二.2），无前代码的值（成员读、变量读）原先落在C
        调用点按求值顺序/声明顺序读取，被后面实参的前代码改变时读到新值：
        `f(b = obj.count, a = obj.bump())`读到1（CPython按书写顺序先读count，读到0）、
        `orderPair(obj.count, b = obj.bump())`得211（CPython得201）。

        本方法产出每个待物化实参的"前代码 + 一次赋值"，按给定顺序（书写顺序，
        见_materialize_arg_positions）排列：

            <实参前代码（若有）>
            $_kwarg$N = <按形参类型转换后的值>;

        调用方把本段插在其余实参前代码之后、调用守卫**之前**（与实参提升同一
        位置，见render_sync_arg_texts）：转换助手（浮点->整型、整数除法/取模）
        与成员读的null检查都在守卫之前求值，异常同步由调用方并入扫描文本。
        临时量是**借来的别名**（不retain/release，见245二.4），所有权与释放点
        不变。

        :param declared_args: 被调方形参类型表（与_arg_list按位置对齐）。
        :param positions: 待物化的实参下标（按书写顺序，见_materialize_arg_positions）。
        :return: (C文本, 实参下标 → 临时量名)；positions为空时("", {})。
        """
        if len(positions) == 0:
            return "", {}
        # 编译器生成的清理/释放调用（CallOp._is_internal，见.ai_changes/0.1/249二.3）：
        # **关闭**跨实参短路，每个实参的前代码与取值都无条件执行。清理路径上
        # 同一个调用里的生成析构/释放实参彼此独立——前一个析构抛出不得阻止后一个
        # 实参求值、不得让后面的对象漏掉析构。用户调用（_is_internal为假）保持
        # 下面的逐段守卫（248二.12的口径不变）。
        internal: bool = self._is_internal
        snapshot: str = ""
        listener_snapshot: str = ""
        lines: list[str] = []
        if not internal:
            # 跨实参短路（.ai_changes/0.1/248二.12的答复"应当做"）：早先实参的求值
            # 失败（含转换助手/嵌套调用上报的异常）必须阻止后续实参的前代码与取值
            # ——CPython在arg1求值抛异常时arg2不求值，而原先各实参的"前代码+赋值"
            # 无条件顺序执行：`orderPair((as int32)nan, c.bump())`抛ValueError，
            # 但c.bump()已经执行（实测计数器为1）。每段前置一个守卫：
            # - `$$exc == 本段起点快照`：嵌套调用抛出时它调用点的sync_exc_text把
            #   $$exc改指新异常；
            # - `listener->exception == 本段起点槽位快照`：转换助手（浮点->整型、
            #   整数除零、空值）直接写槽位、不改$$exc。用**快照比较**而不是判空：
            #   清理路径（finally/语句释放/析构）上进入本语句时槽位本就持有正在
            #   传播的异常，判空会把这批编译器生成的析构/释放调用一并跳过（实测
            #   refcount/io 模板回归：对象未被析构、fd/FILE* 泄漏）。
            # 全部实参共享一个起点快照：任一实参失败后，其余实参一概不执行；被跳过
            # 的临时量保持未初始化，但调用本身也因同一异常被外层守卫跳过，不会读到。
            snapshot = "$$_matexc$" + str(self._symbol_table.get_counter())
            listener_snapshot = "$$_matlexc$" + str(self._symbol_table.get_counter())
            lines.extend([
                f"{EXCEPTION_T} *{snapshot} = $$exc;",
                f"{EXCEPTION_T} *{listener_snapshot} = listener->exception;",
            ])
        names: dict[int, str] = {}
        for index in positions:
            value: Expression = self._arg_list[index]
            target: TypeName = declared_args[index] if index < len(declared_args) else value.return_type
            temp: LocalVariableName = self._kwarg_materialize_temp(index, target)
            segment: list[str] = []
            pre: Optional[str] = value.front_text
            if pre is not None and pre != "":
                segment.append(pre)
            # 声明在守卫**之外**：临时量可能被语句的清理路径（析构调用等）
            # 在守卫之后引用，声明若留在if块内则不在作用域。零初始化：段被跳过
            # （更早的实参失败）时清理路径读到的是空值，而不是未初始化的指针。
            lines.append(f"{temp.type.c_calling_name}{temp.name} = 0;")
            segment.append(f"{temp.name} = {implicit_cast_text(value, target)};")
            if internal:
                # .ai_changes/0.1/249二.3：生成调用的实参不设守卫，无条件求值
                lines.extend(segment)
            else:
                lines.append(
                    f"if ($$exc == {snapshot} && listener->exception == {listener_snapshot}) {{")
                lines.extend("\t" + line for line in "\n".join(segment).split("\n"))
                lines.append("}")
            names[index] = temp.name
        return "\n".join(lines), names

    def materialize_super_call_args(self, declared_args: list[TypeName],
                                    ) -> tuple[str, list[str], str]:
        """为`super = 父类名(实参...)`生成实参求值文本（见.ai_changes/0.1/247五·D7）。

        super 构造初始化语句丢弃 CallOp 自身的调用（它只在本对象上执行父类构造
        体），因此不能直接取 front_text；但实参的求值口径必须与普通调用一致：
        各实参的值在**书写位置**读进临时量、C实参表仍按形参声明顺序排列（第246轮
        的全部实参物化）。原先 super 走 render_sync_arg_texts 且不带 materialized
        表，位置实参与无前代码的关键字实参都在调用点才读，`super = B(c.n,
        c.bump())`因此读到 bump 之后的值（CPython 先读 c.n）。

        本方法的"非物化实参前代码 + 物化段 + 提升/同步"三段与 CallOp.front_text
        的同步直接调用分支同源（见_materialize_args_text与_sync_arg_texts），只
        不生成被调方调用本身。返回：(实参求值文本, 按形参声明顺序的实参文本,
        求值段内上报助手的异常同步文本)。
        """
        positions: list[int] = self._materialize_arg_positions()
        materialized_indices: set[int] = set(positions)
        folded_values: list[Expression] = [
            v for v in self._kwarg_dict.values()
            if any(v is a for a in self._arg_list)]
        folded_ids: set[int] = {id(v) for v in folded_values}
        ordered_values: list[Expression] = [
            a for i, a in enumerate(self._arg_list)
            if a is not None and i not in materialized_indices and id(a) not in folded_ids]
        ordered_values += [
            v for v in self._kwargs_in_write_order
            if v is not None and id(v) not in folded_ids
            and not any(v is self._arg_list[i] for i in materialized_indices)]
        children_front_text: str = "\n".join(filter(
            lambda x: x is not None, map(lambda x: x.front_text, ordered_values)))
        materialize_text: str = ""
        materialized: dict[int, str] = {}
        if len(positions) > 0:
            materialize_text, materialized = self._materialize_args_text(
                declared_args, positions)
        arg_texts, arg_hoists = self._sync_arg_texts(
            declared_args,
            children_front_text + ("\n" + materialize_text if materialize_text != "" else ""),
            materialized)
        prelude_parts: list[str] = []
        if children_front_text != "":
            prelude_parts.append(children_front_text)
        if materialize_text != "":
            prelude_parts.append(materialize_text)
        return "\n".join(prelude_parts), arg_texts, arg_hoists

    def _sync_arg_texts(self, declared_args: list[TypeName],
                        extra_report_text: str = "",
                        materialized: Optional[dict[int, str]] = None) -> tuple[list[str], str]:
        """获取同步调用的实参文本（见render_sync_arg_texts与.ai_changes/0.1/236）。

        临时量工厂是本对象的_arg_hoist_temp：名字按实参下标取一次，同一调用的
        front_text渲染到不同C作用域时各自声明一份、互不冲突。extra_report_text
        是实参子表达式已渲染的前代码（元组/数组字面量等的转换助手在其中，
        见render_sync_arg_texts的说明）；materialized是已物化的关键字实参
        （下标 → 临时量名，见_materialize_kwargs_text）。
        """
        return render_sync_arg_texts(self._arg_list, declared_args,
                                     self._arg_hoist_temp, extra_report_text, materialized)

    @property
    def _receiver_in_arg_list(self) -> bool:
        """获取接收者是否已作为第一个实参列入_arg_list（见.ai_changes/0.1/209一.4(b)）。

        动态方法调用（见set_func）把接收者既作为_func_expr的caller、又作为
        _arg_list[0]引用同一对象（`a + b`这类魔术方法调用即如此）：_func_expr是
        以接收者为caller的AttrOp，其front_text/head_text/outer_text就是接收者的
        同名文本。渲染遍历原先无条件对_func_expr求值、再按"是否为已解析到具体
        函数的直接调用"丢弃结果（_func是FunctionName时结果一律丢弃，见各处原有
        的isinstance判断），而丢弃的结果仍被完整递归求值——每层都要把接收者子树
        渲染两遍，n项串联链的渲染次数为2的n次方（实测16项时每个渲染属性被调用
        65586次、占67秒中的30秒；20项的编译时间因此超过7分钟）。此时接收者的
        文本已由_arg_list[0]在同一次渲染里求过值（副作用已完成、结果相同），
        故可直接跳过。

        被调方不是具体函数时（函数值调用、构造调用等）_func_expr递归不到接收者，
        不能用_arg_list[0]代替，此时本属性为假、按原样求值。
        """
        return self._call_dynamic and len(self._arg_list) > 0 \
            and isinstance(self._func_expr, AttrOp) and self._arg_list[0] is self._func_expr.caller

    def _check_abstract_instantiation(self) -> None:
        """构造调用的目标不得是抽象类（见.ai_changes/0.1/247五·D2）。

        `super = 抽象父类(...)` 的父类构造初始化是合法的：那条语句只取实参的
        前置代码、从不渲染 CallOp 自身的调用文本（见statement.py的super分支），
        因而不经过本检查；实参里嵌套的抽象类构造仍会作为实参表达式被渲染并报出。
        """
        method: Optional[MethodName] = self._method
        if method is None or getattr(method, "bare_name", None) != "__new__":
            return
        cls: Optional[TypeName] = self.return_type
        if isinstance(cls, ClassName) and cls.is_abstract:
            raise CompilerException(
                f"Abstract class {symbol_module.display_type_name(cls, self._symbol_table)} "
                f"can not be instantiated.", self._src_info)

    @property
    def front_text(self) -> str:
        self._check_abstract_instantiation()
        self._ensure_ret_temps()
        # 函数值调用的实参个数按函数类型的形参个数校验（见该函数）
        self._check_function_value_arity()
        # 异步调用的实参由参数元组（_args_tuple）承载：元组的front_text会逐个输出
        # 实参的前代码，故这里不再重复收集_arg_list的前代码——否则同一实参在同一
        # 作用域被求值两次、其临时量被声明两次（.ai_changes/0.1/209一.2(a)）；
        # 替换记忆化后两次收集共用同一批表达式对象、临时量名字相同，第二次声明
        # 直接让生成的C报redefinition（原先只是多求值一次）。
        args_carried_by_tuple: bool = self._is_async and not self._call_struct \
            and len(self._arg_list) > 0
        # 待物化的实参下标（按书写顺序，见_materialize_arg_positions）。只对同步
        # 直接调用这样做：异步调用的实参由参数元组承载、其物化由TupleRef的物化
        # 成员完成（见as_async与TupleRef.set_materialize_members）；函数值调用
        # （结构体调用）里**经ClosureCallArgs打包**的那条路径由
        # _materialize_struct_args_text物化（按表达式身份记临时量），故此处跳过。
        # 打包路径的判据与渲染分支一致（见下与front_text的async/sync分支）：
        # 异步结构体调用一律打包（末尾附加捕获环境），同步的只在带关键字实参时
        # 打包（实参由运行期按名匹配填槽）；**不带关键字实参的同步结构体调用**
        # 走普通实参路径，与直接调用同一口径（见_materialize_args_text）。
        struct_packs_args: bool = self._call_struct \
            and (self._is_async or len(self._kwarg_dict) > 0)
        sync_materialize_positions: list[int] = [] if (args_carried_by_tuple or struct_packs_args) \
            else self._materialize_arg_positions()
        materialized_indices: set[int] = set(sync_materialize_positions)
        # 结构体调用的待物化实参（按书写顺序，见_materialize_struct_args_text）：
        # 前代码同样随物化段输出，下面的收集要排除（否则同一段前代码渲染两次）
        struct_materialized_args: list[Expression] = self._struct_materialize_args() \
            if struct_packs_args else []
        struct_materialized_ids: set[int] = {id(v) for v in struct_materialized_args}
        # 实参前代码的输出顺序=**书写顺序**（见.ai_changes/0.1/244二.2）：位置实参
        # 本就写在关键字实参之前（见add_arg），故保持_arg_list里的原顺序；关键字
        # 实参按_kwarg_order（书写顺序）取——_arg_list末尾折入的那几个是**声明
        # 顺序**，照_arg_list渲染会让`f(b = second(), a = first())`先求值first()
        # （CPython一律按书写顺序；本编译器另一条路径——函数值调用的运行期按名
        # 匹配——本来就是书写顺序，两条路径原先自相矛盾）。携带副作用的前代码
        # 都在各实参自己的front_text里，故前代码顺序即求值顺序；C实参表仍按
        # 声明顺序排列（被调方的形参表决定位置，不能重排）。
        if args_carried_by_tuple:
            children_front_text: str = ""
        else:
            # 关键字实参若已被并入实参表（_arg_list，同一个表达式对象）就不必
            # 出两次（见下）。**判据不能只对"实参由参数元组承载"（异步非结构体
            # 调用）生效**：具名函数/方法的关键字实参在set_func里被折进_arg_list、
            # 同时又保留在_kwarg_dict里（同一个表达式对象），同步调用原先两处都
            # 收集一遍——实参的前代码（含临时量声明与`$$exc_before`快照声明）在
            # 同一个C作用域输出两次，生成的C报redefinition（`f(x = anan(0.0))`、
            # `f(x = intcall())`等形状C编译不过，见.ai_changes/0.1/234五的缺陷；
            # 异步分支一直有无条件过滤，同步分支漏掉了条件之外的那一半）
            #
            # 物化的实参（见sync_materialize_positions与_materialize_args_text，
            # 245二.4的关键字实参推广到246二.1/二.2的全部实参）改由物化段处理：
            # 其前代码与赋值一起按书写顺序输出，这里不收集、否则下面物化段会把
            # 同一段前代码再渲染一次（临时量声明重复，生成的C报redefinition）
            folded_values: list[Expression] = [v for v in self._kwarg_dict.values()
                                               if any(v is a for a in self._arg_list)]
            folded_ids: set[int] = {id(v) for v in folded_values}
            ordered_values: list[Expression] = [
                a for i, a in enumerate(self._arg_list)
                if i not in materialized_indices and id(a) not in folded_ids
                and id(a) not in struct_materialized_ids]
            # 防御：未折入与未物化的关键字实参（理论上不达渲染）仍按书写顺序收集
            ordered_values += [
                v for v in self._kwargs_in_write_order
                if id(v) not in folded_ids and id(v) not in struct_materialized_ids
                and not any(v is self._arg_list[i] for i in materialized_indices)]
            children_front_text: str = "\n".join(
                filter(lambda x: x is not None,
                       map(lambda x: x.front_text, ordered_values)))
        # _receiver_in_arg_list时_func_expr的文本与_arg_list[0]完全相同，且后者
        # 已在上方求过值，不再重复渲染（见该属性与.ai_changes/0.1/209一.4(b)）
        if not self._receiver_in_arg_list and self._func_expr.front_text is not None \
                and not isinstance(self._func, FunctionName):
            # 已解析到具体函数的直接调用不将函数引用作为值求值
            children_front_text += "\n" + self._func_expr.front_text
        struct_arg_texts: dict[int, str] = {}
        if struct_packs_args:
            # 打包的函数值/闭包调用的实参先在**书写位置**物化到临时量（见开发
            # 疑问记录246二.2与_materialize_struct_args_text）：打包文本随后只
            # 引用临时量，实参的值因此按书写顺序读取（改前按打包顺序读——位置
            # 实参在前、关键字实参按声明顺序，全都在所有实参前代码之后）。前代码
            # 随物化段输出，children_front_text里已不再收集（见struct_materialized_ids）。
            struct_text, struct_arg_texts = self._materialize_struct_args_text(
                struct_materialized_args)
            if struct_text != "":
                children_front_text += "\n" + struct_text
        if self._closure_args is not None and self._closure_args.front_text is not None:
            # 只取元组自身的分配与填充：实参的前代码已由上方_arg_list/_kwarg_dict
            # 收集，ClosureCallArgs不再重复收集（见其front_text）
            if struct_packs_args:
                # 打包只引用物化后的临时量（见_materialize_struct_args_text）
                self._closure_args.set_arg_texts(struct_arg_texts)
            closure_front: str = self._closure_args.front_text
            # 函数值为空时不得执行打包（见.ai_changes/0.1/237五·D4）：打包读被调
            # 表达式的$capture（异步）与argNames（关键字实参），空值会在此处
            # 解引用崩溃。整段放进"函数值非空"守卫；同步关键字调用点的收尾
            # 守卫（`if ($$exc == NULL)`）与异步调用点的入队守卫（`$$exc ==
            # 求值前快照`）都会因此跳过真正的调用（见_null_function_value_check）
            fn_text: Optional[str] = self._null_function_value_text()
            if fn_text is not None:
                closure_front = self._null_function_value_check(fn_text, closure_front)
            children_front_text += "\n" + closure_front
        listener_text: list[str] = [
            f"{self._listener_name} = ({LISTENER_T} *)viola$malloc(sizeof({LISTENER_T}));",
            f"{LISTENER_INIT_FUNC}({self._listener_name}, listener->currentThreadId);"
        ]
        result: list[str] = []
        if self._is_async and self._listener_name is not None:
            # 每次执行本语句都把"调用已执行"标志清零（见.ai_changes/0.1/253
            # 二.2）：同一语句位于循环中时不能沿用上一轮的判定。等待文本在
            # 调用已执行时置1，返回值的复制以它为条件。
            # `(void)`读一次：没有返回值复制的异步调用（`async f();`）没有任何
            # 等待文本读取该标志，生成C在-Wall下会报unused-but-set-variable
            result.append(f"{self._listener_name}$$_executed = 0; "
                          f"(void){self._listener_name}$$_executed;")
        # 异常缓存的值须在实参求值之前记下：实参中的调用上报异常后（见下），
        # 本次调用据此跳过；异步调用不在此处执行调用体（见is_async分支）
        exc_before_text: str = self.exc_before_text
        if exc_before_text != "":
            result.append(exc_before_text)
        if children_front_text != "":
            result.append(children_front_text)
        if self._is_async:
            result.append("\n".join(listener_text))
            if self._call_struct:
                # 结构体调用（闭包/函数值）：实参元组末尾附加捕获环境
                arg_text = self._ensure_closure_args(True).text
                # 为在飞任务多记一次对函数值的持有（见.ai_changes/0.1/224二.2）：
                # 等待点再释放（见deferred_release_text），函数值连同其捕获环境
                # 因此活到任务完成
                fn_hold_retain: Optional[str] = self._fn_hold_retain_text
                if fn_hold_retain is not None:
                    result.append(fn_hold_retain)
            elif len(self._arg_list) + len(self._kwarg_dict.keys()) == 0:
                arg_text: str = "NULL"
            else:
                # 异步调用的实参通过参数元组传递给工作线程，
                # 元组必须在此处分配并填充（head_text只做声明）
                result.append(self._args_tuple.front_text)
                arg_text = self._args_tuple.text
            if len(self._returns_list) == 0:
                ret_text: str = "NULL"
            else:
                # 返回元组由调用方分配（工作线程把结果写回其成员），
                # waitListener之后由语句块将成员复制回目标变量
                result.append(self._returns_tuple.front_text)
                ret_text = self._returns_tuple.text
            # 虚方法的异步调用同样按对象的实际类型分派：接收者表达式即
            # 实参元组的首个成员（见.ai_changes/0.1/161）
            async_receiver_text: Optional[str] = None
            if not self._call_struct and self._call_dynamic and len(self._arg_list) > 0:
                async_receiver_text = self._arg_list[0].text
            # 实参求值（转换失败、实参表达式自身throw）上报异常时不得入队
            # （见.ai_changes/0.1/235二.3，234.txt的答复"请修复此问题"）：改前入队无
            # 条件执行，实参转换失败（NaN->int32）时任务仍带着未完成的实参运行
            # （实测任务体打印"x=0"），取回路径上的失败顶成主异常、实参的失败被
            # 降为suppressed。守卫与同步调用点同一写法（`$$exc == 求值前快照`）：
            # finally体的清理调用在异常传播路径上照常执行（快照未变即照常入队）。
            # 入队前的异常同步（见.ai_changes/0.1/235二.3）：实参求值里的"非调用形式
            # 上报点"（浮点->整型的转换助手、整数除法/取模助手）只把异常写进
            # listener，$$exc仍是旧值——不同步的话下面的守卫看不到它、任务照样
            # 带着未完成的实参入队（实测NaN->int32的实参转换失败时任务打印"x=0"）。
            # 判据与语句级同步同源（见symbol.non_call_report_sync_text）：只有
            # 浮点->整型助手时用带开关的版本，关闭检查时这段整个消失
            pre_guard_sync: str = symbol_module.non_call_report_sync_text("\n".join(result))
            if pre_guard_sync != "":
                result.append(pre_guard_sync)
            enqueue_lines: list[str] = [
                f"{self._call_name} = ({FUNC_CALL_T} *)viola$malloc(sizeof({FUNC_CALL_T}));",
                f"{self._call_name}->args = {arg_text};",
                f"{self._call_name}->rets = {ret_text};",
                f"{self._call_name}->func = {self._callee_text(True, async_receiver_text)};",
                f"{self._call_name}->listener = {self._listener_name};",
            ]
            enqueue_body: str = "\n".join("\t" + line for line in enqueue_lines)
            if self._uses_managed_enqueue:
                # 运行期判定的串行化（见_uses_managed_enqueue）：候选里任一个
                # 的动态类型落在wrapper/unsafe类上时，在**本线程**就地执行，随即
                # 立即等待——任务异常在本语句处上报（与静态判据"退化为同步"同
                # 一时点，见_managed_inline_wait_text），监听器与调用结构体当即
                # 释放，后续各等待点与"未入队则丢弃"守卫全部跳过。全部未命中时
                # 照常入队（真异步），行为与原先完全一致。
                # 判定读**实参元组成员**（$0/$1/...，与下标的非空检查同一份值）
                # 与**被调函数值**的$managed（结构体调用，见_managed_check_text）：
                # 实参表达式不重新求值，有副作用的实参不会被多执行一次；元组
                # 成员的C类型是各类指针，按viola$lang$ptr传给运行库。
                managed_check: str = self._managed_check_text(arg_text)
                enqueue_body += "\n" + "\n".join([
                    f"\tif ({managed_check}) {{",
                    f"\t\t{MANAGED_EXEC_FUNC}({self._call_name});",
                    "\n".join("\t\t" + line
                              for line in self._managed_inline_wait_text.split("\n")),
                    "\t} else {",
                    f"\t\t{FUNC_ENQUEUE_FUNC}({self._call_name});",
                    "\t}",
                ])
            else:
                enqueue_body += "\n\t" + f"{FUNC_ENQUEUE_FUNC}({self._call_name});"
            # 跨实参短路（.ai_changes/0.1/248二.12，异步打包路径）：前一个实参的
            # 调用抛出后sync_exc_text把异常留在listener槽位上（$$exc也可能已
            # 改指），后一个实参的调用守卫若只比较"调用前快照"，快照是在前一个
            # 实参之后才取的，比较恒真——`async V = pair(mayThrow(), bump());`
            # 的bump仍会执行。槽位非空即说明本语句求值已上报异常，后续实参
            # 一律不求值；正常路径槽位为空（catch/finally/析构入口都清空槽位）。
            guarded_enqueue: str = "\n".join([
                f"if ($$exc == {self._exc_before_name}"
                f" && listener->exception == {self._lexc_before_name}) {{",
                enqueue_body,
                f"}} else {{ {DISCARD_LISTENER_FUNC}({self._listener_name});"
                f" {self._listener_name} = NULL; }}",
            ])
            # 下标非空的运行期检查（见.ai_changes/0.1/239/238.txt二.3）：异步的实参
            # 由参数元组承载（成员下标与_arg_list一致），检查读元组成员——
            # 与虚方法分派取接收者是同一份值，不额外求值
            async_null_check: str = guarded_enqueue
            if not self._call_struct and arg_text != "NULL":
                async_null_check = self._wrap_null_index_check(
                    self._null_index_args(),
                    lambda i: f"{arg_text}->${i}",
                    async_null_check)
            # 接收者非空的运行期检查（见.ai_changes/0.1/214二.5）：异步调用的虚方法
            # 分派在**入队语句**里取接收者的虚表，故检查也要在入队之前。
            # 排在**下标检查外层**（见.ai_changes/0.1/240/239.txt二.7的答复"可以统一
            # 为后者"）：接收者与下标同时为零值时统一报接收者那条，与更新式的源
            # 守卫（在更新链之前）口径一致；下标单独为零值时内层检查照常上报
            async_null_check = self._wrap_null_receiver_check(
                async_receiver_text, async_null_check, refresh_exc=False)
            call = "\n".join([
                async_null_check,
                # 未入队（实参失败或接收者为空）：调用结构体保持NULL，监听器
                # 无人等待——就地释放并置空（等待点都以调用结构体非NULL为守卫，
                # 被等待过的监听器由waitListener释放，见.ai_changes/0.1/235二.3）
                f"if ({self._call_name} == NULL) {{ "
                f"{DISCARD_LISTENER_FUNC}({self._listener_name});"
                f" {self._listener_name} = NULL; }}",
                # 检查/实参上报的异常（或调用抛出的异常）按"后抛优先 + 上下文链"
                # 取回（见sync_exc_text）：异步调用点没有外层的那一行，不刷新的话
                # 本检查上报的异常对语句末尾的"有异常则跳转"不可见
                symbol_module.sync_exc_text(),
            ])
        else:
            receiver_text: Optional[str] = None
            # 实参提升文本（见_sync_arg_texts与.ai_changes/0.1/236）；不打字面量分派
            # 的那条子分支（结构体调用带关键字实参）走ClosureCallArgs的打包，
            # 其异常同步已由该分支自己的sync_exc_text覆盖，故保持空串
            arg_hoists: str = ""
            if self._call_struct and len(self._kwarg_dict) > 0:
                # 按参数名传参的结构体调用：实参打包进参数元组（运行时按argNames重排）
                closure_args: ClosureCallArgs = self._ensure_closure_args(False)
                args_str: str = ", ".join(
                    f"{closure_args.text}->${i}" for i in range(len(self._func_expr.return_type.args)))
                args_str += ", " if args_str != "" else ""
            else:
                # 实参按被调函数声明的形参类型转换：子类实参赋给父类形参时补显式C转换
                # （见.ai_changes/0.1/159）。形参类型不可得时（实参个数与声明不符）
                # 保持原文本，由后续检查报出
                declared_args: list[TypeName] = self._callee_arg_types
                # 实参的物化段（见.ai_changes/0.1/245二.4、246二.1与_materialize_args_text）：
                # 每个待物化实参的"前代码 + 读入临时量"按书写顺序排在这里，插在
                # 其余实参前代码之后、调用守卫之前（与实参提升同一位置）。
                # 物化文本并入extra_report_text：其中的转换助手/空接收者检查在
                # 守卫之前上报，扫描把它同步进$$exc，守卫据此跳过被调方
                materialize_text: str = ""
                materialized: dict[int, str] = {}
                if len(sync_materialize_positions) > 0:
                    materialize_text, materialized = self._materialize_args_text(
                        declared_args, sync_materialize_positions)
                    if materialize_text != "":
                        result.append(materialize_text)
                arg_texts, arg_hoists = self._sync_arg_texts(
                    declared_args,
                    children_front_text + ("\n" + materialize_text if materialize_text != "" else ""),
                    materialized)
                # 空数组的toString（见.ai_changes/0.1/237五·D8）：数组的null按空数组
                # 口径，而toString的默认转换（string的_objectToString）在实参为
                # NULL时打印"(object@0000000000000000)"（objectTypeName按NULL给出
                # "object"）——调用点把接收者归一为该类型的空数组单例，于是打印
                # 类型名（改前p04实测"(object@0)"）。判据：被调方经toString映射
                # 解析到string的_objectToString，且接收者的静态类型是具体数组
                # （空数组字面量的类型没有单例，排除）。在args_str建立之前改写：
                # 实参文本与虚分派用的receiver_text必须取自同一份文本。
                # 接收者文本是物化后的简单量（变量/临时量），三元里求值两次安全。
                # 异步调用不走本路径（实参经参数元组传递，工作线程里的运行库仍
                # 按NULL打印"(object@0)"，见回报中的已知未处理项）。
                receiver_type: Optional[TypeName] = self._arg_list[0].return_type \
                    if self._call_dynamic and len(self._arg_list) > 0 else None
                if isinstance(receiver_type, ArrayTypeName) \
                        and not isinstance(receiver_type, EmptyArrayTypeName) \
                        and self._method is not None and self._method.cls is StringTypeName \
                        and self._method.bare_name == "_objectToString" \
                        and len(arg_texts) > 0:
                    arg_texts[0] = (
                        f"({arg_texts[0]} != NULL ? {arg_texts[0]} : "
                        f"{array_empty_instance_name(receiver_type.c_alloc_name)})")
                args_str: str = ", ".join(arg_texts) + ", " if len(arg_texts) > 0 else ""
                if self._call_dynamic and len(arg_texts) > 0:
                    # 虚方法分派需要接收者表达式：与首个实参用同一文本，
                    # 避免接收者表达式被求值两次
                    receiver_text = arg_texts[0]
            rets_str: str = ", ".join(map(
                self._ret_slot_text, range(len(self._returns_list)))) + ", " if len(
                self._returns_list) > 0 else ""
            capture_arg: str = f", {self._func_expr.text}->$capture" if self._call_struct else ""
            call = self._callee_text(False, receiver_text) + f"({args_str}{rets_str}listener{capture_arg});"
            # 下标非空的运行期检查（见.ai_changes/0.1/239/238.txt二.3）：与接收者检查
            # 同一位次、同受外层守卫保护（调用被跳过时本检查也不执行）
            call = self._wrap_null_index_check(
                self._null_index_args(),
                lambda i: arg_texts[i] if i < len(arg_texts) else None,
                call)
            # 接收者非空的运行期检查（见.ai_changes/0.1/214二.5）：放在同一个守卫块内、
            # 取虚表/传_this之前——调用被"异常缓存与调用前相同"的守卫跳过时，
            # 本检查也不再执行（此时接收者为空是既有异常的结果，不该再报一条）。
            # 排在**下标检查外层**（见.ai_changes/0.1/240/239.txt二.7的答复"可以统一为
            # 后者"）：接收者与下标同时为零值时统一报接收者那条，与更新式的源
            # 守卫（在更新链之前）口径一致；下标单独为零值时内层检查照常上报
            call = self._wrap_null_receiver_check(receiver_text, call)
            # 函数值为空的运行期检查（见.ai_changes/0.1/237五·D4）：同步结构体调用的
            # 调用文本读`f->syncPtr`与`f->$capture`，空值在此处解引用崩溃。放在
            # 接收者检查的同一位次：同受外层守卫保护，跳过时不误报
            fn_text = self._null_function_value_text()
            if fn_text is not None:
                call = self._null_function_value_check(fn_text, call)
            if self._call_struct and len(self._kwarg_dict) > 0:
                # 关键字实参的运行期检查（关键字名不存在、实参类型与形参不符）在
                # 上方的打包代码中上报（见ClosureCallArgs._inner_text）：上报之后
                # 不能再执行调用——形参是函数值时按非函数指针调用会崩溃，形参是
                # 对象/数组时被调方会解引用空槽位（见.ai_changes/0.1/199二.8）。
                # 先取回上报的异常到$$exc（按"后抛优先 + 上下文链"合并，见
                # sync_exc_text），再以其为条件跳过调用；语句末尾的
                # `if ($$exc) goto <清理标签>;` 随后把异常交给catch或清理路径。
                #
                # 同步调用的实参元组与关键字名临时变量在此释放（见.ai_changes/0.1/
                # 229五.16）：异步调用由等待点的deferred_release_text释放，同步的
                # 原先没有对应路径——每次调用泄漏一个元组与每个关键字名一个堆字符
                # 串（WSL+LSan实测162B/次）。释放**不可**放进上面的守卫块内：元组与
                # 名字在守卫之前就已经分配并填充，调用被跳过时同样要归还。此时调用
                # 已完成，实参值由被调方取走（对象实参由被调方retain），元组的持有
                # 可以安全解除。
                release: Optional[str] = self._ensure_closure_args(False).release_text
                call = "\n".join(list(filter(lambda x: x is not None, [
                    symbol_module.sync_exc_text(),
                    "if ($$exc == NULL) {",
                    call,
                    "}",
                    release,
                ])))
            else:
                # 其余调用语句同样受保护（见.ai_changes/0.1/200二.5）：实参求值中的
                # 调用或运行期检查上报异常后，本次调用若照常执行，会带着未完成的
                # 实参进入被调方（解引用空对象/空槽位、按非函数指针调用都会崩溃）。
                # 条件写作"异常缓存与实参求值前相同"而不是"为空"：finally体在异常
                # 传播路径上执行（其内的调用是该体的清理动作，必须照常执行，如
                # 回归测试中finally体内的check调用），$$exc此时本就非空；以"为空"
                # 为条件会把清理调用一并跳过。语句末尾的`if ($$exc) goto <清理标签>;`
                # 随后把新异常交给catch或清理路径，未引入新异常时该行不动作。
                call = "\n".join([
                    # 槽位快照参与比较：跨实参短路（.ai_changes/0.1/248二.12）。
                    # 前一个实参的调用抛出后，其sync_exc_text把异常留在槽位上而
                    # 本调用的快照是在那之后取的，只比较$$exc会让后一个实参的
                    # 调用照常执行（`pair(mayThrow(), bump())`的bump被执行）。
                    # 比的是**进入本语句时**的槽位快照而非"为空"：清理路径上的
                    # 生成析构/释放调用进入时槽位本就持有正在传播的异常。
                    f"if ($$exc == {self._exc_before_name}"
                    f" && listener->exception == {self._lexc_before_name}) {{",
                    call,
                    "}"
                ])
            # 返回值类型与目标变量类型不一致时，先把中转变量按隐式转换赋给目标
            # （见_ensure_ret_temps）
            ret_convert: str = self._ret_convert_text()
            if ret_convert != "":
                call += "\n" + ret_convert
            # 同步调用后刷新本函数的异常缓存：被调函数抛出且未捕获的异常
            # 记录在其listener中，调用方需要通过$$exc感知（见.ai_changes/0.1/）。
            # 缓存为空时采纳槽位上的那条（清理路径中$$exc可能已持有异常，
            # 如异步调用经waitListener取回的异常，无条件赋值会将其丢弃）；
            # 槽位在本次调用期间被换成另一条时按"后抛优先 + 上下文链"合并
            # （见sync_exc_text与.ai_changes/0.1/216二.10）
            call += "\n" + symbol_module.sync_exc_text()
            # 实参提升（见_sync_arg_texts与.ai_changes/0.1/236）：含转换/除零助手的实参
            # 在守卫**之前**求值到临时量并同步异常，守卫据此跳过被调方。放在
            # result.append(call)之前——调用自身的守卫文本在call里，提升必须外置。
            if arg_hoists != "":
                result.append(arg_hoists)
        result.append(call)
        if len(self._value_ret_slots) > 0:
            # 多返回值调用在值位置：返回槽位已由调用填好，在此构造承载它们的
            # 元组（见_ensure_tuple_value与.ai_changes/0.1/225二.7）。调用因异常被
            # 跳过时槽位仍是建立时的零值，元组构造与释放照常安全（retain按
            # NULL跳过、元组析构释放空成员）
            tuple_front: Optional[str] = self._returns_tuple.front_text
            if tuple_front is not None:
                result.append(tuple_front)
        # 多返回值的异步调用不在此处解包：解包代码必须在等待之后生成
        # （见CallOp.restore_text与.ai_changes/0.1/140）
        return "\n".join(result)

    def _check_function_value_arity(self) -> None:
        """函数值调用（无关键字实参时）的实参个数必须与函数类型的形参个数一致。

        改前这里不校验：实参过多/过少的调用会生成参数个数不符的C调用，C编译器
        报`too many/too few arguments to function call`——用户拿到的是C层错误、
        没有源位置（实测`adder(1, 2, 3)`与`adder(1)`，见.ai_changes/0.1/228五.2）。
        函数值的类型标注（如`(int, int) -> (int)`）给出形参个数，而Function结构体
        只携带argNames/argTypes、**不携带默认形参表**，故"少传"没有可用的默认值：
        两种方向都只能是错误（带关键字实参的调用另有ClosureCallArgs的打包路径，
        "多传"在那里已由_ensure_closure_args拒绝；"少传"的语义见.ai_changes/0.1/228）。

        只对**函数值**调用检查（`_func`为None）：已解析到的具名函数/方法调用有
        默认形参表，"少传"由调用点补默认值（见_function_defaults），不是错误。
        被调表达式的类型尚未推断出来、或不是函数类型时不检查（维持原行为，
        由后续检查报出）。
        """
        if self._func is not None or len(self._kwarg_dict) > 0:
            return
        # noinspection PyTypeChecker
        func_type: TypeName = self._func_expr.return_type
        if not isinstance(func_type, FunctionTypeName):
            return
        declared_count: int = len(func_type.args)
        given: int = len(self._arg_list)
        if given != declared_count:
            raise CompilerException(
                f"The called function value expects {declared_count} argument(s), "
                f"but {given} given.", self._src_info)

    def _ensure_closure_args(self, with_capture: bool) -> ClosureCallArgs:
        """获取（或创建）结构体调用的实参元组打包表达式。

        实参元组按函数值的形参类型构造，故实参个数必须与形参个数一致：原先不校验，
        过多的位置实参会越界写入元组结构体（带上捕获环境时还会覆盖捕获槽位），
        破坏内存（见.ai_changes/0.1/197一.6）；过少则空槽位保持零值、调用静默按0执行
        （见.ai_changes/0.1/228五.2的O1）。函数值不携带默认形参表（Function结构体只有
        argNames/argTypes），"少传"没有可用的默认值，故两个方向都按编译错误报出
        （与_check_function_value_arity对无关键字实参的调用同一口径）。
        形参类型不可得（类型未推断出来）时不校验，由后续检查报出。
        """
        if self._closure_args is None:
            # noinspection PyTypeChecker
            func_type: FunctionTypeName = self._func_expr.return_type
            if isinstance(func_type, FunctionTypeName):
                declared_count: int = len(func_type.args)
                given: int = len(self._arg_list) + len(self._kwarg_dict)
                if given != declared_count:
                    raise CompilerException(
                        f"The called function value expects {declared_count} argument(s), "
                        f"but {given} given.", self._src_info)
            self._closure_args = ClosureCallArgs(
                self._src_info, self._symbol_table, self._func_expr, func_type.args,
                list(self._arg_list), list(self._kwarg_dict.items()), with_capture
            )
        else:
            # 元组在语句入块时就被建立（异步调用的释放文本要求如此，见
            # _release_closure_args），建立时实参尚未经优化与常量替换：元组的
            # 填充文本取自本对象持有的实参（见ClosureCallArgs.front_text），
            # 不同步会把优化前的表达式写进C（被折叠掉的临时变量、被替换掉的
            # 变量名），故此处同步为当前实参（与ClosureCallArgs.front_text的
            # "由调用方作唯一的收集处"一致）
            self._closure_args.set_args(
                list(self._arg_list), list(self._kwarg_dict.items()))
            # 被调表达式同样要同步（见.ai_changes/0.1/222新缺陷）：元组里保存的
            # _func_expr 也是"建立时的那一份"，而它同样会被后续的
            # optimize/常量替换换掉（BlockStmt.optimize → stmt.substitute →
            # CallOp.substitute：`fns[0](b)`的`fns[0]`被降级为
            # `$array$__getitem__`调用后换成新的ItemOp）。换掉之后新的被调
            # 表达式才会在_ensure_lazy_ret里拿到惰性返回临时量，旧的那一份没有
            # → 旧对象.text走占位分支返回"NULL"，捕获环境那行C写成
            # `元组->$n = NULL->$capture;`（`member reference base type 'void'`
            # 而无法编译）；关键字实参路径读的 argNames/argTypes 也在同一个
            # 对象上，一并跟着修好。同步的时机与实参一致：本函数由head_text
            # （异步结构体调用/带关键字实参的结构体调用）与front_text调用，
            # 而head_text必先于front_text渲染同一调用。
            self._closure_args.set_func_expr(self._func_expr)
        return self._closure_args

    @property
    def restore_convert_indices(self) -> list[int]:
        """获取异步取回里带浮点->整型转换的成员下标（见233.txt二.1）。

        判据与restore_text里的转换判定同一句：来源类型取被调方声明的返回类型表
        （返回元组按它构造，见_async_ret_types），目标取本次调用的返回值目标。
        间接调用（取不到声明类型表）不做转换、也不产生短路守卫。
        """
        if not self._is_async or self._returns_tuple is None:
            return []
        callee_types: list[TypeName] = self._callee_return_types
        if len(callee_types) != len(self._returns_list):
            return []
        return [index for index, target in enumerate(self._returns_list)
                if float_int_convert_target_suffix(callee_types[index], target.type) is not None]

    def restore_text(self, var: VariableName) -> Optional[str]:
        """生成把异步调用的返回值从返回元组取回到目标变量的代码。

        异步调用的返回值由工作线程写入调用方分配的返回元组（见front_text），
        等待（waitListener）完成后需要取回到语句的赋值目标；
        同步调用直接传递变量指针，无需此步骤。

        取回按"取走"语义：把成员复制到目标变量后把元组成员置空，目标槽位就此
        接手返回元组持有的那次引用（实参在C层是把新对象的所有权交给槽位，不在
        此处另行计数）。原先由store_retain_text按目标变量的类型决定是否计数，
        而本段文本在泛型函数体中会随等待语句在实例化之前生成：彼时目标变量的
        类型还是泛型参数（如U），"是否对象"无法判定，一律按非对象处理。于是
        泛型参数实例化为对象类型时（如map::<int, string>的异步路径）取回不计数，
        而返回元组的析构会递减其成员——对象在取回之后即被释放，随后的读取与
        存储（数组append的retain）作用在已释放的内存上，实测为堆破坏
        （0xC0000409/0xC0000374，见.ai_changes/0.1/194）。改为取走后，这一段文本
        不再依赖变量的类型，泛型实例化为对象或基本类型都成立。

        取回代码还以返回元组指针为守卫：同一段代码会随等待语句输出到多处（正常
        路径的等待、退出路径与清理路径的等待），其中退出路径与清理路径可能先后
        在同一次执行中到达——throw先执行退出路径的等待与取回，再跳到块的清理
        标签执行清理路径的等待与取回（见.ai_changes/0.1/194）。返回元组在取回之后
        由deferred_release_text释放并置空，第二次取回因此会解引用已置空的指针
        （实测为0xC0000005）。守卫使第二次取回为空操作。
        """
        if not self._is_async or self._returns_tuple is None:
            return None
        if self._async_tuple_target is not None and var.name == self._async_tuple_target.name:
            # 按C名比较而不是身份：泛型实例化副本上的目标变量与模板那份是不同
            # 对象（名字相同），身份比较会让实例的取回文本为None（见开发疑问
            # 记录256五·N）
            # 单目标整元组形状：整个返回元组取给目标（见_ensure_async_tuple_target）
            return self._async_tuple_target_restore_text(var)
        if var not in self._returns_list:
            return None
        index: int = self._returns_list.index(var)
        returns_text: str = self._returns_tuple.text
        # 被调方声明为float64、目标是整型的成员：写回原先按C隐式转换直接赋值
        # （NaN/越界是UB，见.ai_changes/0.1/232三），改走运行期检查助手。返回元组
        # 按被调方声明的返回类型构造（见_async_ret_types），故来源类型取声明表
        # 的同下标项。
        member_text: str = f"{returns_text}->${index}"
        callee_types: list[TypeName] = self._callee_return_types
        prefix: list[str] = []
        suffix: list[str] = []
        deref: str = "*" if var.is_return else ""
        if len(callee_types) == len(self._returns_list):
            converted: Optional[str] = float_int_convert_raw_text(
                callee_types[index], var.type, member_text, self._src_info, self._symbol_table)
            if converted is not None:
                # 成员之间短路（见233.txt二.1的答复"可以"）：与同步路径同一口径，
                # 第一个转换成员取快照、第二个及以后加守卫（守卫文本自带所需的作用域，
                # 见Expression.restore_scope_needed）
                prefix, suffix = self._restore_convert_guard(index)
                # 转换失败不写回退值（.ai_changes/0.1/250二.5推广到全部目标；
                # 探针agExpl250B/p11/p10/p21/p26：异步等待后的取回原先无条件
                # 把助手回退值赋给目标）。成员置0也只在成功写回时做，失败时
                # 成员仍由返回元组持有、随其析构归还。
                names = convert_write_guard_names(
                    self._restore_conv_guard_names, index, self._symbol_table)
                guards = guarded_convert_write_lines(
                    var.type, f"{deref}{var.name}", converted,
                    [f"{returns_text}->${index} = 0;"], names)
                return "\n".join(prefix + [f"if ({returns_text}) {{"] +
                                 ["\t" + line for line in guards] + ["}"] + suffix)
        # 返回值槽位在C层是指向返回变量的指针（见VariableName.is_return）
        target_text: str = f"{deref}{var.name}"
        # 无Viola函数体的被调方（原生/cpart）：其$async包装把同步实现的返回值
        # 直接写进返回元组成员（`returns->$i = result;`），不执行同步函数的
        # 槽位旧值归还（F3）。调用点预填在元组里的旧值那一份引用因此被覆盖
        # 丢失，而成功归还只归还目标自己的一份——每次调用净漏一份旧值引用
        # （探针scratch_M253/main/p30_native_async_leak：2000次
        # `async s = s.upper();` 的存活堆净增约100KB）。这里在写入前把目标
        # 当前值（与预填的是同一个对象）再归还一次补上。返回元组指针的守卫
        # 保证同一段文本只会执行一次（取回后元组被释放并置空）。
        drop_prefill: list[str] = []
        callee_has_body: bool = not self._is_native_callee() \
            and not getattr(getattr(self, "_func", None), "is_c_part_body", False)
        if not callee_has_body and type_holds_object(var.type) \
                and type_is_fully_concrete(var.type) \
                and not var.is_unsafe_managed and not var.is_discard:
            drop_prefill = refcount_release_text(
                target_text,
                f"{destructor_name(var.type)}({target_text}, listener);").split("\n")
        # 对象成员与目标**当前**值相同时的一份引用去重（.ai_changes/0.1/253二.2）：
        # 返回元组按目标初值预填并对对象成员retain一次（见_returns_tuple的
        # VariableRef成员）。任务失败且被调方没写该成员时，取回把同一指针写回
        # 目标，目标自己的那一份引用仍在——预填的retain成了无主的第二份，
        # 成功归还的判据（槽位已不再指向旧值）不成立、不会归还它（探针
        # scratch_M253/main/p24_unwritten_obj_ref：旧对象的析构计数为0，leak）。
        # 被调方写了**同一个对象**（别名返回）且任务失败时同理。
        #
        # 只在"成功归还不会执行"时去重：成功归还的条件是
        # `$$exc == NULL && listener->exception == 语句求值前的快照`。任务成功
        # 时第一项为真，成功归还会把旧值（含预填的那一份）归还，计数平；
        # 任务失败/求值期间新增异常时该项为假，成功归还跳过，预填的那一份
        # 必须在这里归还。故以`$$exc != NULL || listener->exception != NULL`
        # 为门（快照在正常路径上是NULL；清理路径上非NULL时成功归还同样跳过，
        # 去重同样需要）。计数此时至少为2（目标 + 预填），递减不会析构，
        # 指针随后写回目标仍然有效。
        dedup_release: list[str] = []
        if type_holds_object(var.type) and type_is_fully_concrete(var.type) \
                and not var.is_unsafe_managed and not var.is_discard:
            new_name: str = "$$_retNew" + str(self._symbol_table.get_counter())
            dedup_release = [
                f"\t{var.type.c_calling_name}{new_name} = {member_text};",
                f"\tif ({new_name} == {target_text}) {{",
                "\t\tif ($$exc != NULL || listener->exception != NULL) {",
                *("\t\t\t" + line for line in refcount_release_text(
                    new_name, f"{destructor_name(var.type)}({new_name}, listener);").split("\n")),
                "\t\t}",
                "\t}",
                f"\t{target_text} = {new_name};",
            ]
        return "\n".join(prefix + [
            f"if ({returns_text}) {{",
            # 原生/cpart被调方丢失的预填引用（见drop_prefill）
            *("\t" + line for line in drop_prefill),
            *(dedup_release if len(dedup_release) > 0 else
              [f"\t{target_text} = {member_text};"]),
            # 成员置0：该成员不再由元组持有（元组析构时不再递减，见上）；
            # 0对指针成员与基本类型成员都是合法初值
            f"\t{returns_text}->${index} = 0;",
            "}"
        ] + suffix)

    @property
    def _virtual_slot(self) -> Optional[int]:
        """获取本次调用的虚方法槽位下标（不按虚方法分派时为None）。

        接收者的静态类型（即方法解析所用的类型）必须确有该槽位：这样对象的
        虚函数表一定包含该槽位，而槽位中存放的可能是子类的重写实现
        （见.ai_changes/0.1/161）。静态类型不是类类型（如数组、字符串等内置类型
        的方法）或方法不参与分派时返回None，调用仍按静态类型直接进行。
        """
        if self._method is None or not self._method.is_virtual or len(self._arg_list) == 0:
            return None
        receiver_type: Optional[TypeName] = self._arg_list[0].return_type
        if not isinstance(receiver_type, ClassName):
            return None
        return receiver_type.virtual_slot_index(self._method.virtual_identity)

    def _null_receiver_type(self) -> Optional[ClassName]:
        """获取本次调用的"接收者非空"检查所针对的接收者类型（不检查时None）。

        见.ai_changes/0.1/214二.5：对空对象调用方法改前是NULL解引用、直接崩溃
        （Windows实测0xC0000005），而不是可捕获的异常。检查加在**带接收者的
        方法调用**上（_call_dynamic为真时接收者已作为_arg_list[0]），报出的
        异常可由catch接住。

        只检查"接收者在C层是指针、且NULL不是它的合法值"的类型：
        - 类与接口的实例：C层是指针，取虚表（或把接收者作为_this传给被调方）
          都对NULL解引用；
        - slice：237.txt二.3的答复"应当抛异常"、238.txt二.9的答复"应当抛异常"
          （零值slice的**方法调用**统一为可捕获异常，见.ai_changes/0.1/239）——
          与238二.3给字段读/下标定下的口径一致。改前slice在下面的排除名单里，
          `z.toString()`（z为NULL）因此按"NULL即合法空值"一族走
          `_objectToString(NULL)`打印`(object@0)`；
        - 排除内置值类型string/数组/元组：它们的NULL就是合法值（空串、
          空数组、空元组），运行库的入口按"NULL即空"实现（如数组方法先判
          `a != NULL ? a->size : 0`），加了检查会把合法空值误报成错误；
        - 排除包装类/unsafe类/cpart类：其方法是原生C实现，接收者的处理口径由
          该实现自己决定（如viola.io.file的原生实现自己判NULL并抛异常）；
        - 排除接收者是类型引用的情形（构造函数`C(...)`与静态调用）：那种调用
          没有接收者对象，对象由被调方分配并写入返回值槽位，_arg_list[0]只是
          类引用，不能当指针比较。
        """
        if not self._call_dynamic or len(self._arg_list) == 0:
            return None
        if isinstance(self._arg_list[0], TypeRef):
            return None
        receiver_type: Optional[TypeName] = self._arg_list[0].return_type
        if not isinstance(receiver_type, ClassName) or not receiver_type.is_object:
            return None
        if isinstance(receiver_type, (ArrayTypeName, TupleTypeName)) \
                or receiver_type is StringTypeName:
            return None
        if receiver_type.is_c_part or self._symbol_table.is_native_bound_class(receiver_type):
            # cpart类与**原生绑定类**：方法由运行库的原生实现判空（如
            # `viola.io.file`的read/write在244轮起报"null receiver: cannot call
            # 'file.read' on a null file"，见io/file.c；末段自246二.5起为类名）。
            # wrapper/unsafe
            # **不豁免**（见.ai_changes/0.1/244五·30）：源码里声明的wrapper类
            # （`Stat`/`StatVFS`/用户自己写的`wrapper class`）其方法体是生成的C，
            # NULL接收者直接`_this->成员`崩溃（实测0xC0000005，探针
            # agExpl244C/p22、p38）；`Stat.toString()`这类经默认转换（string上
            # 原生的_objectToString）的调用原先静默打印`(object@...0)`（p17）。
            # 豁免只按"类是内置类"给，不看方法本身的is_native——默认转换解析出的
            # 是string上的原生方法，接收者却是Stat。
            #
            # **例外：异常族的默认toString**（见.ai_changes/0.1/246二.8的答复"可以
            # 按照你的建议定口径"）：异常族的`what()`是原生实现、NULL的自判返回
            # 空串（口径照旧），但`toString()`解析到的是string上的默认转换
            # `_objectToString`——它按NULL打印`(object@0000000000000000)`，既不
            # 报错也不抛（探针agExpl245B/j3；与244五·30把Stat的同一形状改判为
            # 缺陷的口径不一致）。故对"接收者静态类型是异常族、被调是默认
            # toString"的形状照常生成非空检查：空异常实例的toString()报可捕获的
            # `null receiver: cannot call 'Exception.toString' on a null Exception`。
            if self._null_checked_default_to_string(receiver_type):
                return receiver_type
            return None
        return receiver_type

    def _null_checked_default_to_string(self, receiver_type: ClassName) -> bool:
        """判断本次调用是否为"异常族实例的默认toString"（见_null_receiver_type）。

        判据三条同时成立：接收者静态类型可转换为`viola.lang.exception.Exception`
        （与throw/catch的族判据同源，见ThrowStmt.set_expr与CatchStmt）、被调解析
        到的是string类上的默认转换`_objectToString`（用户在调用点写的是
        `toString`，见_null_receiver_method_name）、调用带接收者（调用方已保证）。
        """
        if self._method is None or self._method.bare_name != "_objectToString" \
                or self._method.cls is not StringTypeName:
            return False
        return receiver_type.convertible_to(
            symbol_module.ExceptionTypeName, self._symbol_table.symbols)

    def _null_subscript_index_text(self, index_type: Optional[TypeName]) -> Optional[str]:
        """获取下标实参需要"下标非空"检查时、报文里的类型写法（不检查时None）。

        见.ai_changes/0.1/239（238.txt二.3的答复"需要统一口径"）：下标的零值检查
        原先只有slice一族在**被调方体内**上报（数组/字符串的运行库入口），
        用户自定义的`__getitem__(T)`收到零值T时"由用户方法自己处置"——
        口径不一致。现在统一为：**作为下标使用的实参，其零值若该类型的NULL
        不是合法值，就在下标调用点上报可捕获异常并跳过调用**（与接收者检查
        同一手法、同一位置层级）。

        判据与_null_receiver_type对接收者的判据一致：
        - 类与接口的实例、slice、函数值：NULL不是合法值，检查；
        - 数组/元组/字符串：NULL就是合法空值（空数组/空元组/空串），不检查
          ——与"null即空"的既有口径一致（把空数组当索引会被类型检查拒绝）；
        - wrapper/unsafe/cpart类：零值口径由各自的原生实现决定，不检查；
        - 基本类型：没有NULL，不检查（`a[0]`不产生任何额外代码）。

        :param index_type: 下标实参的静态类型。
        :return: 报文里的类型写法（slice/Box::<int32>等；函数值为"function
            value"）；不需要检查时None。
        """
        if isinstance(index_type, FunctionTypeName):
            # 函数值的空值是NULL、不是合法值（见237五·D4的"函数值"一族）；
            # 报"function value"而不是`(int32) -> (int32)`的长写法
            return "function value"
        if not isinstance(index_type, ClassName) or not index_type.is_object:
            return None
        if isinstance(index_type, (ArrayTypeName, TupleTypeName)) \
                or index_type is StringTypeName:
            return None
        if index_type.is_wrapper or index_type.is_unsafe or index_type.is_c_part:
            return None
        return symbol_module.display_type_name(index_type, self._symbol_table)

    def _null_index_args(self) -> list[tuple[int, str]]:
        """获取本次调用里需要"下标非空"检查的实参（_arg_list下标, 类型写法）。

        只对下标/切片下标操作进行（方法名`__getitem__`/`__setitem__`，含以内置
        数组/字符串/泛型Array包装为接收者的调用）：`__getitem__`的全部实参都是
        下标，`__setitem__`的**第一个**实参是下标、其余是值（值上的零值不是
        本检查的范围，见_null_subscript_index_text与.ai_changes/0.1/239）。
        """
        if self._method is None:
            return []
        bare_name: str = self._method.bare_name
        if bare_name not in ("__getitem__", "__setitem__"):
            return []
        receiver_count: int = 1 if self._call_dynamic and len(self._arg_list) > 0 else 0
        candidates: list[Expression] = self._arg_list[receiver_count:]
        if bare_name == "__setitem__":
            candidates = candidates[:1]
        result: list[tuple[int, str]] = []
        for offset, arg in enumerate(candidates):
            text: Optional[str] = self._null_subscript_index_text(arg.return_type)
            if text is not None:
                result.append((receiver_count + offset, text))
        return result

    def _wrap_null_index_check(self, index_args: list[tuple[int, str]],
                               arg_text_of: Callable[[int], Optional[str]],
                               call_text: str) -> str:
        """把调用文本包进"下标非空"的运行期检查（不需要检查时原样返回）。

        见_null_index_args与.ai_changes/0.1/239。文本形如

            if (下标 != NULL) {
                    <调用>
            } else {
                    viola$lang$exception$nullValueReport(
                            listener, "null slice: cannot use a null slice as a subscript");
            }

        上报走运行库入口nullValueReport（RuntimeException族、不带源位置）：
        报文与slice一族在内置容器的被调方体内给出的一致
        （`null slice: cannot use a null slice as a subscript`——slice的类型
        写法恰好是"slice"），故同一形状在两个上报点得到的报文逐字相同；不带
        位置行与238二.3定案的下标口径一致（只有字段读带位置）。
        调用放在else里而不是检查之后紧接着写：上报后调用照常执行仍会带着零值
        下标进入被调方（与_wrap_null_receiver_check同一理由）。多个下标实参时
        逐个嵌套（先检查靠前的实参）。

        调用点在**接收者检查内层**调用本方法（先包调用、再包接收者，见CallOp的
        同步/异步两处）：接收者与下标同时为零值时由接收者检查先上报（见开发
        疑问记录240/239.txt二.7的答复"可以统一为后者"），本检查此时不执行；
        下标单独为零值（接收者正常）时本检查照常上报，239口径不变。

        :param index_args: _null_index_args的结果。
        :param arg_text_of: 按_arg_list下标取实参C文本（同步取实参文本表、
            异步取参数元组成员）；取不到时该实参不检查。
        :param call_text: 被检查的调用文本。
        """
        for index, type_text in reversed(index_args):
            arg_text: Optional[str] = arg_text_of(index)
            if arg_text is None:
                continue
            message: str = (f"null {type_text}: cannot use a null {type_text} "
                            f"as a subscript")
            call_text = "\n".join([
                f"if ({arg_text} != NULL) {{",
                call_text,
                "} else {",
                f"\t{symbol_module.NULL_VALUE_REPORT_FUNC}(listener, "
                f"{c_string_literal(message)});",
                "}"
            ])
        return call_text

    def _wrap_null_receiver_check(self, receiver_text: Optional[str], call_text: str,
                                  refresh_exc: bool = False) -> str:
        """把调用文本包进"接收者非空"的运行期检查（不需要检查时原样返回）。

        见.ai_changes/0.1/214二.5与_null_receiver_type。文本形如

            if (接收者 == NULL) {
                    viola$lang$exception$nullReceiverError(
                            (viola$lang$exception$ExceptionCtor)<RuntimeException的构造函数>,
                            "类名", "方法名", "源文件", 行号, listener);
            } else {
                    <调用>
            }

        抛出的异常类型按.ai_changes/0.1/215二.9的答复统一为语言层的
        viola.lang.exception.RuntimeException（与转换失败同族，见
        runtime_exception_ctor_text），故构造函数地址作为首个实参交给运行库；
        取不到该类时该实参为NULL，运行库退回Exception基类。
        末两个实参前是调用点的**源位置**（见.ai_changes/0.1/216二.6）：文件名的C字符串
        字面量与行号都是编译期常量，运行库把它们写进构造出的异常，空接收者检查
        抛出的异常因此与`throw`一样在what()末尾带"\n\tat <文件> line <行>"
        （改前这一族异常不带位置）。
        调用放在else里而不是检查之后紧接着写：检查上报异常后，若调用照常执行，
        仍会按NULL解引用崩溃（实测：检查确实报了异常，但紧接着的虚表调用把进程
        打崩，用户看到的仍是0xC0000005）。接收者文本与虚方法分派用的是同一个
        （同一表达式、同一临时量），故检查不会把接收者表达式多求值一次；上报后
        由语句末尾的"有异常则跳转"检查送往catch或清理路径，与同族上报
        （keywordNameError等）一致。整个处理仍旧嵌在调用原有的"异常缓存与调用前
        相同"守卫块内，调用被守卫跳过时本检查也随之跳过。

        :param refresh_exc: 是否在检查块之后刷新本函数的异常缓存（$$exc）。同步
            调用点由外层代码在调用之后统一刷新，故此处不必；**异步**调用点没有那
            一行（异步调用的异常由运行库在等待时取回），不刷新的话本检查上报的异常
            对语句末尾的"有异常则跳转"不可见——实测try块里下一条语句会照常执行，
            异常直到该块末尾的等待点才被取回（见.ai_changes/0.1/214五）。
        """
        receiver_type: Optional[ClassName] = self._null_receiver_type()
        if receiver_type is None or receiver_text is None:
            return call_text
        result: list[str] = [
            f"if ({receiver_text} == NULL) {{",
            f"\t{NULL_RECEIVER_ERROR_FUNC}({runtime_exception_ctor_text(self._symbol_table)}, "
            f"{c_string_literal(symbol_module.display_type_name(receiver_type, self._symbol_table))}, "
            f"{c_string_literal(self._null_receiver_method_name)}, "
            # 调用点的源位置（见.ai_changes/0.1/216二.6）：文件名取本表达式的src_info
            # （与既有上报点同源，即"用户写下这次调用的地方"），行号同理；
            # $file是静态C字符串字面量，运行库只存指针、不分配内存
            f"{source_file_literal(self._src_info)}, {self._src_info.lineno}, listener);",
            "} else {",
            call_text,
            "}"
        ]
        if refresh_exc:
            # 检查上报的异常（或调用抛出的异常）按"后抛优先 + 上下文链"取回
            # （见sync_exc_text）：异步调用点没有外层的那一行，不刷新的话本检查
            # 上报的异常对语句末尾的"有异常则跳转"不可见
            result.append(symbol_module.sync_exc_text())
        return "\n".join(result)

    def _null_function_value_text(self) -> Optional[str]:
        """获取本次调用需要"函数值非空"检查的文本（不需要检查时None）。

        见.ai_changes/0.1/237五·D4：函数值（闭包/函数类型变量与函数类型的成员）的
        空值是NULL。改前同步调用按`((类型转换)f->syncPtr)(...)`、异步调用在实参
        打包处按`元组->$n = f->$capture`（关键字实参另读`f->argNames`）直接解
        引用，空值调用一律崩溃（实测0xC0000005；异步形状崩溃在工作线程读捕获
        环境处）。判据：结构体调用（_call_struct）且被调表达式的静态类型是函数
        类型（FunctionTypeName，含AsyncFuncTypeName）——模板上的泛型占位符
        （GenericArgument/DeferredTypeName）不生成调用代码（实例化副本重做
        分派），不检查。被调表达式的文本会被调用文本读多次（syncPtr/asyncPtr、
        $capture、argNames），检查以它为条件恰好执行一次求值。

        :return: 函数值的C文本；不需要检查时为None。
        """
        if not self._call_struct or self._func_expr is None:
            return None
        if not isinstance(self._func_expr.return_type, FunctionTypeName):
            return None
        return self._func_expr.text

    def _null_function_value_check(self, func_text: str, call_text: str) -> str:
        """把调用（或异步实参打包）文本包进"函数值非空"的运行期检查。

        见.ai_changes/0.1/237五·D4：文本形如

            if (f != NULL) {
                    <调用>
            } else {
                    viola$lang$exception$nullValueError(...);
            }

        上报异常与nullReceiverError同一族（RuntimeException，构造函数地址由
        调用点传入，见215二.9），报文由本处整句给出："null function value:
        cannot call a null value of type '<函数类型>'"。同步调用点上报后由语句
        末尾的异常同步送往catch；异步调用点在实参打包处的上报经入队前的异常
        同步（见non_call_report_sync_text识别nullValueError）写入$$exc，入队
        守卫`$$exc == 求值前快照`据以跳过入队——空被调方不会带着未填充的实参
        进入任务，监听器由既有清理路径释放（见.ai_changes/0.1/235二.3同一手法）。
        调用放在else分支里而不是检查之后紧接着写：上报后调用照常执行仍会按
        NULL解引用崩溃（与_wrap_null_receiver_check同一理由）。

        :param func_text: 函数值的C文本（_null_function_value_text的返回值）。
        :param call_text: 被检查的调用/打包文本。
        """
        message: str = (f"null function value: cannot call a null value of type "
                        f"'{symbol_module.display_type_name(self._func_expr.return_type, self._symbol_table)}'")
        report: str = (
            f"{NULL_VALUE_ERROR_FUNC}({runtime_exception_ctor_text(self._symbol_table)}, "
            f"{c_string_literal(message)}, {source_file_literal(self._src_info)}, "
            f"{self._src_info.lineno}, listener);")
        return "\n".join([
            f"if ({func_text} != NULL) {{",
            call_text,
            "} else {",
            f"\t{report}",
            "}"
        ])

    def _interface_slot_text(self, receiver_text: str, slot: int) -> str:
        """获取接口类型的接收者上的虚方法槽位文本。

        接口不在类的继承链上，其槽位数组按"接口名"另行登记（见.ai_changes/0.1/
        170(c)），故经viola$lang$interfaceVfunc按接口的TypeInfo取出该类对应该
        接口的槽位数组，下标为接口自身方法表中的位置（同一个接口在所有实现类中
        下标一致）。
        """
        receiver_type: TypeName = self._arg_list[0].return_type
        return (f"{INTERFACE_VFUNC_FUNC}(({receiver_text})->$$vtable, "
                f"(void *)&{receiver_type.vtable_name})[{slot}]")

    def _callee_text(self, is_async: bool, receiver_text: Optional[str]) -> str:
        """获取被调方文本。

        虚方法经接收者对象的虚函数表槽位调用（同步取槽位的$sync、异步取
        $async）：接收者的静态类型是类时取其自身的vfunc，是接口时取其接口条目中
        的槽位数组；其余情况按静态解析的函数名调用。
        """
        if receiver_text is not None:
            slot: Optional[int] = self._virtual_slot
            if slot is not None:
                receiver_type: Optional[TypeName] = self._arg_list[0].return_type
                if isinstance(receiver_type, ClassName) and receiver_type.is_interface:
                    slot_text: str = self._interface_slot_text(receiver_text, slot)
                else:
                    slot_text = f"(({TYPE_INFO_T} *)({receiver_text})->$$vtable)->vfunc[{slot}]"
                if is_async:
                    # 异步调用的函数指针由工作线程按统一签名调用，无需类型转换
                    return f"{slot_text}.$async"
                # 同步调用按被调方法的签名转换虚拟槽位中的函数指针
                cast_text: str = self._func.type.call_ptr_cast_text
                return f"(*({cast_text})({slot_text}.$sync))"
        return self._get_func_text(is_async)

    def _get_func_text(self, is_async: bool) -> str:
        """获取被调用函数的C名称文本。

        - 已解析到具体函数（FunctionName）：异步调用使用其$async名称，
          同步调用直接使用名称（不附加$sync后缀）。
        - 闭包/函数类型变量（_call_struct）：通过Function结构体的
          syncPtr/asyncPtr成员调用，附加类型转换（同步含捕获形参）。
        """
        if isinstance(self._func, FunctionName):
            if is_async:
                return self._resolved_async_name if self._resolved_async_name is not None                     else self._func.as_async().name
            return self._resolved_name if self._resolved_name is not None else self._func.name
        if self._call_struct:
            # noinspection PyTypeChecker
            func_type: FunctionTypeName = self._func_expr.return_type
            if is_async:
                return f"(({func_type.async_ptr_cast_text}){self._func_expr.text}->asyncPtr)"
            return f"(({func_type.sync_ptr_cast_text}){self._func_expr.text}->syncPtr)"
        return self._func_expr.as_async().text if is_async else self._func_expr.text

    @property
    def global_init_text(self) -> Optional[str]:
        return None

    def _ensure_tuple_value(self, ret_types: list[TypeName]) -> None:
        """多返回值调用出现在**值位置**时，按声明的返回类型建立一组返回槽位，
        再以这些槽位为成员构造一个元组作为本次调用的值（见.ai_changes/0.1/225二.7）。

        调用约定要求N个返回槽位（见_ensure_lazy_ret），故调用的"值"在这里是
        一个由N个返回值构成的元组：`two(1).toString()`、`f(two(1))` 这类写法
        拿到的是(T1, T2, ...)元组，与**异步**多返回值调用（其值本就是返回元组，
        见CallOp.text）口径一致。上一轮（224二.3）对该形状直接报错，本轮按
        用户答复"多返回值子表达式应当视为返回元组"改为支持。

        所有权：槽位自持被调方交出的那一份，元组按成员类型再retain一份
        （见TupleRef.front_text），两者都登记进_own_declared_temporaries由
        所属语句/函数统一归还——净额是元组持有成员（与元组字面量的口径一致）。
        语句形式的调用仍走set_discard_returns（不构造元组，产物不变）。
        """
        slots: list[LocalVariableName] = []
        for ret_type in ret_types:
            slot: LocalVariableName = LocalVariableName(
                self._src_info, self._symbol_table.get_counter(), ret_type)
            slots.append(slot)
            # 被调方上报异常时可能未写入全部返回值，元组成员不应读到未初始化的
            # 栈值（与丢弃用返回值目标、中转变量一致）
            zero: str = "NULL" if slot.is_object else "0"
            self._value_ret_slot_decls.append(f"{slot.type_name_pair_calling} = {zero};")
        self._value_ret_slots = slots
        # unpack=False：成员由元组统一持有，不逐成员解包
        self.set_returns(slots, unpack=False)
        # 元组的声明随head_text输出；元组对象本身在front_text里、调用之后构造
        # （见front_text：成员须已由被调方写入槽位）
        self._lazy_ret_decl = self._returns_tuple.head_text

    def _ensure_lazy_ret(self) -> None:
        """当调用作为值嵌套使用（返回值目标未设置）时，创建临时返回值变量。

        被调函数返回**多个**值时按"返回元组"处理（见_ensure_tuple_value与开发
        疑问记录225二.7）：为它建立N个返回槽位，并用这些槽位构造元组作为调用的
        值。语句形式的调用由set_discard_returns建立丢弃目标，不走本路径。

        同步单返回值调用的产物与原先**逐字节相同**：单返回值的目标类型与
        原先一致（Returns[0]），新加的只是一个长度判断。
        """
        if len(self._returns_list) > 0 or self._is_async or self._lazy_ret_decl is not None:
            return
        if isinstance(self._func, FunctionName) and len(self._func.type.returns) > 0:
            if len(self._func.type.returns) > 1:
                self._ensure_tuple_value(list(self._func.type.returns))
                return
            ret_type: TypeName = self._func.type.returns[0]
            temp: LocalVariableName = LocalVariableName(
                self._src_info, self._symbol_table.get_counter(), ret_type)
            self.set_returns([temp])
            self._lazy_ret_decl = temp.declaration_text
            self._lazy_ret_temp = temp
            return
        if self._call_struct:
            # 函数值（Function结构体）调用同样需要返回值目标
            # noinspection PyTypeChecker
            func_type: TypeName = self._func_expr.return_type
            if isinstance(func_type, FunctionTypeName) and len(func_type.returns) > 0:
                if len(func_type.returns) > 1:
                    self._ensure_tuple_value(list(func_type.returns))
                    return
                ret_type = func_type.returns[0]
                temp = LocalVariableName(
                    self._src_info, self._symbol_table.get_counter(), ret_type)
                self.set_returns([temp])
                self._lazy_ret_decl = temp.declaration_text
                self._lazy_ret_temp = temp

    @property
    def head_text(self) -> Optional[str]:
        self._ensure_lazy_ret()
        # 中转变量须在返回值目标已设置后建立（见_ensure_ret_temps）
        self._ensure_ret_temps()
        # 函数值调用的实参个数按函数类型的形参个数校验（见该函数）
        self._check_function_value_arity()
        if self._is_async and self._has_return_values and self._returns_tuple.head_text is not None:
            # 返回元组仅由异步调用分配（同步调用的返回值通过指针传递），
            # 同步调用无需声明返回元组临时变量
            results: list[str] = [self._returns_tuple.head_text]
        else:
            results = []
        # 中转变量的声明（返回值类型与目标不一致的同步调用，见_ensure_ret_temps）
        # 与丢弃用返回值目标（语句形式的异步调用，见set_discard_returns，其声明
        # 不在符号表中，由本表达式输出且需先于返回元组的填充代码）
        results = self._ret_temp_decls + self._discard_ret_decls \
            + self._value_ret_slot_decls + results
        results.extend(filter(lambda x: x is not None, map(lambda x: x.head_text, self._arg_list)))
        # 具名实参若已被set_func并入_arg_list（同一个表达式对象）就只收集一次：
        # 两处都收集会把同一实参的头声明（临时量声明）在同一C作用域输出两次，
        # 生成的C报redefinition（见front_text同一处过滤与.ai_changes/0.1/234五）
        results.extend(filter(lambda x: x is not None, map(lambda x: x.head_text, [
            value for value in self._kwarg_dict.values()
            if not any(value is arg for arg in self._arg_list)])))
        # 判断顺序见front_text：直接调用的_func_expr.head_text一律丢弃，
        # 先求值会让接收者子树被渲染2的n次方次（见.ai_changes/0.1/209一.4(b)）
        # 接收者已在实参表内时不重复渲染（见_receiver_in_arg_list与
        # .ai_changes/0.1/209一.4(b)）
        if not self._receiver_in_arg_list and self._func_expr.head_text is not None \
                and not isinstance(self._func, FunctionName):
            results.append(self._func_expr.head_text)
        if self._lazy_ret_decl is not None:
            results.append(self._lazy_ret_decl)
        if self._args_tuple is not None and self._args_tuple.head_text is not None and self._has_args_tuple:
            # 异步调用时实参打包进参数元组的临时变量（结构体调用使用_closure_args）
            results.append(self._args_tuple.head_text)
        # 结构体调用的实参元组由_ensure_closure_args在front_text中按需创建，
        # 但变量声明必须先出现在head_text中；此处先确保其存在，只取声明
        # （实参自身的头代码已由_arg_list/_kwarg_dict收集，避免重复）。
        if self._is_async and self._call_struct:
            results.append(self._ensure_closure_args(True).head_decl)
            # 为在飞任务持有的函数值临时变量（见_fn_hold_decl_text与
            # .ai_changes/0.1/224二.2）：声明必须在这里输出，front_text的retain
            # 才能引用到它
            fn_hold_decl: Optional[str] = self._fn_hold_decl_text
            if fn_hold_decl is not None:
                results.append(fn_hold_decl)
        elif self._call_struct and len(self._kwarg_dict) > 0:
            results.append(self._ensure_closure_args(False).head_decl)
        elif self._closure_args is not None and self._closure_args.head_text is not None:
            results.append(self._closure_args.head_text)
        if self._is_async:
            # 置空初始化：块的清理路径上会连同$$_call判断"是否已入队、是否已被
            # 等待"，clang按CFG分析认为该判断可能为真（无法证明$$_call的初值
            # 未被改写），此时读未初始化的监听器指针是C层的未定义行为
            # （与该判断的另一半$$_call一致，见.ai_changes/0.1/133与206二.9(c)）
            results.append(f"{LISTENER_T} *{self._listener_name} = NULL;")
            # 置空初始化：块的异常清理路径上需要判断"本次调用是否已入队、是否
            # 已被等待"，而未初始化时该判断读到的是栈上的垃圾值
            # （见.ai_changes/0.1/133）
            results.append(f"{FUNC_CALL_T} *{self._call_name} = NULL;")
            # "调用已执行"标志（见.ai_changes/0.1/253二.2）：等待文本在调用
            # 已执行时置1（与任务成败无关）；返回值的复制以它为条件。
            # front_text每次执行时清零（同一语句可能位于循环中），声明须与
            # 监听器同处一个C作用域，清理路径/退出路径上的等待才能引用。
            results.append(f"viola$lang$int32 {self._listener_name}$$_executed = 0;")
        if len(results) == 0:
            return None
        return "\n".join(results)

    @property
    def inline_mapping(self) -> dict[str, str]:
        return self._inline_mapping

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "CallOp":
        new_expr: CallOp = copy(self)
        # 先实例化实参：方法重新绑定（_bind_method）依赖实参的具体类型，
        # 否则泛型参数名（如T/U）会残留到方法查找中
        new_expr._arg_list = list(map(lambda x: x.instantiation(type_args), self._arg_list))
        new_expr._kwarg_dict = {k: v.instantiation(type_args) for k, v in self._kwarg_dict.items()}
        new_expr._returns_list = list(map(lambda x: x.instantiation(x.name, type_args), self._returns_list))
        if new_expr._returns_tuple is not None:
            new_expr._returns_tuple = new_expr._returns_tuple.instantiation(type_args)
        # 实参元组同样要实例化：其类型按实参类型构造，泛型函数体内的异步调用
        # 会在实例化之前建立它（as_async时），不实例化则元组的C类型名残留占位
        # 类型（如Tuple$T$$array$viola$lang$uint64，见.ai_changes/0.1/194）
        if new_expr._args_tuple is not None:
            new_expr._args_tuple = new_expr._args_tuple.instantiation(type_args)
        if new_expr._closure_args is not None:
            new_expr._closure_args = new_expr._closure_args.instantiation(type_args)
        if new_expr._deferred_overload_name is not None:
            # 泛型特化（278轮）：模板上推迟的按名重载调用在实例化副本上按
            # **具体类型**重做解析（见_resolve_deferred_overload_call）。此刻
            # 实参已实例化成具体类型（类型实参本身是伪实例的模板不产生实例，
            # 见get_all_to_instantiate_symbols的过滤），恰好是普通调用点解析
            # 重载所需的形状。分支放在_func_expr块之前：此刻_func_expr是None，
            # 解析成功后由本分支自行填_func_expr/_func，不再走下面的
            # instantiation/_bind_method（VariableRef.instantiation对具体函数
            # 引用是多余的副本）。
            new_expr._resolve_deferred_overload_call()
        elif new_expr._func_expr is not None:
            if isinstance(new_expr._func_expr, VariableRef) and \
                    getattr(new_expr._func_expr, "generic_call_info", None) is not None:
                # 泛型函数体内的递归调用：按实例化后的具体类型参数重新解析
                base_func, call_type_args = new_expr._func_expr.generic_call_info
                concrete_args = tuple(t.instantiation(type_args) for t in call_type_args)
                inst_func = self._symbol_table.get_generic_func_instance(base_func, concrete_args)
                new_expr._func_expr = VariableRef(self._src_info, self._symbol_table, inst_func)
                new_expr._func = inst_func
            else:
                new_expr._func_expr = new_expr._func_expr.instantiation(type_args)
                if new_expr._deferred_generic_callee or new_expr._deferred_generic_receiver:
                    # 成员的类型是泛型占位符时的调用（`this.value(x)`，见
                    # _resolve_deferred_callee）：成员里存的是函数值而非方法，
                    # 此处不能走_bind_method（会报"Method not found"），
                    # 分派与绑定统一由下面重做。
                    # "接收者本身是类型参数"的调用（见.ai_changes/0.1/223二.1）同理：
                    # 此刻实参表里还有模板上按动态调用入列的接收者，_bind_method
                    # 会按错误的方法签名查找（实测`x.toString()`实例化成string后
                    # 报`Method not found: string.toString(string)`）
                    pass
                elif new_expr._call_struct:
                    # 函数值**成员**的调用（`h.op(5)`，见.ai_changes/0.1/261五·D3）：
                    # 被调方是成员里存着的函数值，不是方法，泛型实例化后不能走
                    # _bind_method（那里按方法名查找，报
                    # `Method not found: Holder.op(int32)`）。成员的表达式已随上面
                    # 的instantiation按实例化后的类型更新，实参检查随后统一重做
                    pass
                elif isinstance(new_expr._func_expr, AttrOp):
                    # 泛型实例化后调用者类型可能变化，重新绑定方法
                    # （如T$$array$length$_0 -> int$$array$length$_0）
                    new_expr._bind_method(new_expr._func_expr)
                elif isinstance(new_expr._func_expr, VariableRef) and isinstance(new_expr._func_expr.var, FunctionName):
                    # 同步被调用函数的类型（泛型实例化后返回类型可能变化）
                    new_expr._func = new_expr._func_expr.var
        if new_expr._deferred_generic_callee or new_expr._deferred_generic_receiver:
            new_expr._resolve_deferred_callee()
        if new_expr._args_tuple is not None and new_expr._is_async and not new_expr._call_struct:
            # 实参元组的前代码输出顺序与物化成员在模板上按**当时的实参表**建立
            # （见as_async）：本次实例化（或上面的重新分派）可能已折入关键字实参、
            # 实参表因此增长，按当前实参表重算一次（排列按成员下标给，长度必须
            # 与成员表一致，见TupleRef.refresh_eval_order）
            new_expr._args_tuple.refresh_eval_order(new_expr._async_arg_eval_order())
            new_expr._args_tuple.set_materialize_members(new_expr._materialize_arg_positions())
        # 实参类型按**实例化后**的形参类型重查一遍（见_check_arg_types）：模板上的
        # 检查对含泛型参数的类型一律放行（模板上无从判定），实例化副本此时已是具体
        # 类型，真正的类型错必须在此报出——如泛型函数体内的`inner::<T>("s")`，在
        # `outer::<int>`实例化后应报`string cannot be converted to int32.`。
        # 语句树只在模板上校验一次（实例只是它的副本），这里是唯一的时机
        # （见.ai_changes/0.1/222二.1）
        new_expr._check_arg_types()
        # 整元组单目标形状的目标与返回槽位按实例化后的类型重建（见开发疑问
        # 记录256五·N）：模板渲染时建立的槽位类型可能是泛型占位符，实例的
        # 声明文本必须用具体类型；目标变量按C名与语句的实例化目标对应
        if new_expr._async_tuple_target is not None:
            new_expr._async_tuple_target = new_expr._async_tuple_target.instantiation(
                new_expr._async_tuple_target.name, type_args)
            if new_expr._async_tuple_slots is not None:
                new_expr._async_tuple_slots = [
                    slot.instantiation(slot.name, type_args)
                    for slot in new_expr._async_tuple_slots]
                new_expr._value_ret_slot_decls = [
                    f"{slot.type_name_pair_calling} = "
                    f"{'NULL' if slot.is_object else '0'};"
                    for slot in new_expr._async_tuple_slots]
        # 整元组目标的延迟转换缓存按类型/文本建立：实例化换掉了类型与返回元组
        # 名，副本上的旧缓存不能沿用（见.ai_changes/0.1/256二.2）
        new_expr._async_tuple_convert = None
        new_expr._async_tuple_conv_guard = None
        return new_expr

    def _resolve_deferred_callee(self) -> None:
        """按实例化后的类型重新判定模板上被推迟的可调用性（见.ai_changes/0.1/218二.1）。

        泛型函数体里的`g(x)`（g的形参类型是泛型占位符F）在编译模板时无从判定：
        占位符取不到returns。实例化把F换成具体类型后（本对象是模板调用经
        instantiation得到的副本），在此重新走一遍set_func的分派——函数类型按
        函数值调用（经Function结构体）、类类型按__call__、其余由_check_callable
        报出，此时报错文本里已是具体类型名（如int32），而不是占位符名F。

        与_tail_recursive_after_instantiation同一套机制：模板上的判定一律按
        占位符得出、实例化后按实例名/实例类型重做一次。

        本条同时服务"接收者本身是类型参数"的成员调用（_deferred_generic_receiver，
        见.ai_changes/0.1/223二.1）：那类调用在模板上连方法都没查，_func_expr是
        尚未解析的AttrOp（其实参表首部还留着模板上按动态调用入列的接收者），
        于是同样落到下面的set_func分支、按实例化后的具体接收者类型重做分派。
        """
        self._deferred_generic_callee = False
        # 先记下"接收者待定"这件事：下面要用它决定是否摘掉实参表首部的接收者
        receiver_deferred: bool = self._deferred_generic_receiver
        self._deferred_generic_receiver = False
        # 模板上按"函数值调用"落下的状态要清掉再重判：set_func会按新类型重新
        # 填_func/_call_struct/_call_dynamic等（清空是必要的，set_func对
        # FunctionName与__call__两条路径各自只填自己那部分字段）
        self._func = None
        self._call_struct = False
        self._call_dynamic = False
        self._method = None
        self._resolved_name = None
        self._resolved_async_name = None
        callee_type: Optional[TypeName] = self._func_expr.return_type if self._func_expr is not None else None
        if not receiver_deferred and isinstance(callee_type, ClassName) \
                and not isinstance(callee_type, TupleTypeName):
            # 占位符实例化成了类类型：按可调用对象调用__call__（与set_func的同名
            # 分支同一写法）。此处不能交给set_func：它把"VariableRef + 类类型 +
            # 名字不在符号表中"判为**构造函数**调用（那是对泛型类实例名那类自动
            # 建立的引用的判据），而实例化发生在函数的定义域之外——形参名此时已
            # 不在符号表里，会被误判成构造（实测把Callable类型的形参当函数调用
            # 会生成`Callable(...)`，C编译器报指针赋给int）。一元组类型仍交给
            # set_func，由它给出"外层括号使其成了一元组"的可行写法提示
            attr_op: AttrOp = AttrOp(self._src_info, self._symbol_table)
            attr_op.set_caller(self._func_expr)
            attr_op.set_attr("__call__")
            self._func_expr = attr_op
            self._bind_method(attr_op)
            self._call_dynamic = True
            self._arg_list = [attr_op.caller] + self._arg_list
        else:
            if receiver_deferred and len(self._arg_list) > 0 \
                    and self._arg_list[0].return_type == self._func_expr.caller.return_type:
                # 模板上按动态调用把接收者入了列（见set_func的推迟分支），
                # set_func会重新入列，这里先摘掉，否则接收者计两次
                self._arg_list = self._arg_list[1:]
            self.set_func(self._func_expr)
        # 实参类型同样要按实例化后的形参类型重查一遍：模板上形参类型未知
        # （_convert_struct_args取不到），validate里的实参检查当时是空转的。
        # 语句树只在模板上校验一次（实例是它的副本），故此处是唯一的时机
        # （如`applyG::<(string) -> (string)>(shout, 0)`里`g(x)`把int32传给
        # string形参，模板上不报，此前会一路生成到C被C编译器拒绝）
        self.validate()

    def _deferred_overload_common_return_type(self) -> Optional[TypeName]:
        """模板期推迟的重载调用：全部同名候选的返回表一致时给出该返回类型。

        见return_type的推迟分支：hashOf这类"按键类型重载、返回类型统一"的
        派发函数，结果类型与最终选中哪一条重载无关，模板上可直接给出，
        auto返回槽/auto变量因此能照常推断（第279轮审计补，见.ai_changes/0.1/84）。
        返回表按**类型名**比较（`same_arithmetic_type`同一口径的精确比较）；
        任一候选的返回表不同（个数或类型）即返回None，由调用方给待定占位。
        """
        same_name: list[FunctionName] = self._symbol_table.find_functions_by_name(
            self._deferred_overload_name)
        if len(same_name) == 0:
            return None
        first: list[TypeName] = list(same_name[0].type.returns)
        for candidate in same_name[1:]:
            returns: list[TypeName] = list(candidate.type.returns)
            if len(returns) != len(first):
                return None
            if any(a.name != b.name for a, b in zip(returns, first)):
                return None
        if len(first) == 1:
            return first[0]
        return TupleTypeName(self._src_info, first)

    def _resolve_deferred_overload_call(self) -> None:
        """按实例化后的具体实参类型重做模板上推迟的按名重载解析（278轮泛型特化）。

        见_deferred_overload_name：泛型函数/方法体内的`hashOf(key)`（key的类型
        是T，hashOf按类型有多个重载）在模板上既选不出唯一重载、也不能"占位地"
        挑一条绑定——T对任何形参类型都按可转换放行（实测两个候选报Ambiguous
        call；只有一个候选时则更糟，所有实例都静默落到那一条上）。实例化把T
        换成具体类型后，此处按与调用点同一套规则重新解析（find_functions，
        只认本模块源码可见的候选，见visible_only），恰好一条才绑定——这正是
        _resolve_deferred_callee"模板上推迟、实例上重判"机制在重载分派上的对应物。

        解析失败按调用点既有文案报出（与compiler_vm.__make_variable_ref的重载
        分支逐字同形，见.ai_changes/0.1/229五.2/230一.33）：多个候选都能接受这组
        实参报Ambiguous call并列出命中的候选；一个都没有报No matching overload
        并列出全部同名重载（名字必然存在——模板上能记下它就说明查到过）。
        """
        name: str = self._deferred_overload_name
        self._deferred_overload_name = None
        funcs: list[FunctionName] = self._symbol_table.find_functions(
            name, self.arg_types, self.kwarg_types, visible_only=True)
        if len(funcs) == 1:
            func: FunctionName = funcs[0]
            self._func_expr = VariableRef(self._src_info, self._symbol_table, func)
            self._func = func
            return
        if len(funcs) > 1:
            # 与compiler_vm同口径：Ambiguous列出的是**命中**的候选
            matched: str = ", ".join(
                f"{symbol_module.display_function_name(f, self._symbol_table)}"
                f"({', '.join(symbol_module.display_type_name(t, self._symbol_table) for t in f.type.args)})"
                for f in funcs)
            raise CompilerException(
                f"Ambiguous call: {name}(...) (candidates: {matched})",
                self._src_info)
        same_name: list[FunctionName] = self._symbol_table.find_functions_by_name(name)
        candidates: str = ", ".join(
            f"{symbol_module.display_function_name(f, self._symbol_table)}"
            f"({', '.join(symbol_module.display_type_name(t, self._symbol_table) for t in f.type.args)})"
            for f in same_name)
        actual_args: str = ", ".join(
            [symbol_module.display_type_name(t, self._symbol_table) for t in self.arg_types]
            + [f"{kwarg_name} = {symbol_module.display_type_name(t, self._symbol_table)}"
               for kwarg_name, t in self.kwarg_types.items()])
        raise CompilerException(
            f"No matching overload: {name}({actual_args}) (candidates: {candidates})",
            self._src_info)

    @property
    def listener_name(self) -> Optional[str]:
        return self._listener_name if self._is_async else None

    @property
    def has_async_wait(self) -> bool:
        return self._is_async

    @property
    def kwarg_types(self) -> dict[str, TypeName]:
        """获取关键字参数的类型映射（参数名 → TypeName）。

        表达式的类型由return_type给出（原先写的是type_name，而Expression没有
        该属性）：带关键字实参的**方法**调用因而必然以
        `AttributeError: '...' object has no attribute 'type_name'` 失败
        （函数与函数值的调用不走这里，故此前未暴露，见.ai_changes/0.1/200）。

        字面量实参的标记与arg_types同一口径（见.ai_changes/0.1/44二.5）。
        """
        return {k: (v.overload_argument_type if isinstance(v, Literal) else v.return_type)
                for k, v in self._kwarg_dict.items()}

    def optimize(self) -> "Expression":
        # 指定方法的调用（_func_expr为AttrOp）其接收者同时出现在实参表内（见
        # _receiver_in_arg_list）：沿实参表与沿_func_expr各递归一次会让同一棵子树
        # 被优化两遍，链式表达式下按层翻倍（n项链是2^n次调用，lit30实测约18分钟）。
        # 故接收者只沿实参表优化一次，并把优化结果回写到调用者上（optimize可能返回
        # 新对象，如VariableRef、BinaryMathOp的常量折叠），随后跳过_func_expr的第二次
        # 递归——AttrOp.optimize本也只优化其调用者，跳过不损失任何优化（见开发疑问
        # 记录209一.4(b)）。
        receiver: Optional[Expression] = \
            self._func_expr._caller if isinstance(self._func_expr, AttrOp) else None
        receiver_optimized: bool = False
        for i, arg in enumerate(self._arg_list):
            self._arg_list[i] = arg.optimize()
            if receiver is not None and arg is receiver:
                self._func_expr._caller = self._arg_list[i]
                receiver_optimized = True
        for k, arg in self._kwarg_dict.items():
            self._kwarg_dict[k] = arg.optimize()
            if receiver is not None and arg is receiver:
                self._func_expr._caller = self._kwarg_dict[k]
                receiver_optimized = True
        if not receiver_optimized and self._func_expr is not None:
            # 泛型特化（278轮）：模板上推迟的按名重载调用此时还没有被调方表达式
            # （_deferred_overload_name已记录名字，见__init__），实例化副本重做
            # 解析后按普通调用走本方法。跳过被调方一侧的递归即可（实参已优化）；
            # 其余调用在set_func之后_optimize，_func_expr必已设置
            self._func_expr = self._func_expr.optimize()
        self._returns_tuple = self._returns_tuple.optimize() if self._returns_tuple is not None else None
        self._args_tuple = self._args_tuple.optimize() if self._args_tuple is not None else None
        # `[].toString()`折叠为字符串字面量`"[]"`（262.txt二.10的答复，开发疑问
        # 记录263）：空数组字面量推不出元素类型，走_objectToString的默认转换会
        # 生成对未定义C类型`empty$$array`的引用（改前报"Element type not
        # specified"）。空数组的toString结果为`[]`是确定的，直接折叠。
        # 异步调用不折叠：其监听器/等待文本已在解析期按调用建立，换成字面量会
        # 留下悬空的调用结构（本形状不在本轮范围内）。
        if not self._is_async and self._method is not None and self._call_dynamic \
                and len(self._arg_list) > 0 \
                and self._method.cls is StringTypeName \
                and self._method.bare_name == "_objectToString":
            receiver_type: Optional[TypeName] = self._arg_list[0].return_type
            if isinstance(receiver_type, EmptyArrayTypeName):
                return StringLiteral(self._src_info, self._symbol_table, "[]")
        # `[].length()`折叠为uint64字面量0（263.txt二.4的答复"[].length()应当
        # 折叠为0。其他类似"）：空数组的长度与元素类型无关，恒为0。其余数组方法
        # （append/insert/concat/__getitem__/__setitem__等）的形参或返回类型
        # 依赖元素类型，仍需上下文给出元素类型（见.ai_changes/0.1/264二.4）。
        # 异步调用本不应走到这里（as_async对同一形状按同步返回，见其说明）；
        # 若某条未预料的路径仍把它标成异步，保留原样而不是折叠——异步等待/
        # 取回文本已按调用建立，换成字面量会生成对不存在监听器的引用
        # （见.ai_changes/0.1/264五·D20）。
        if not self._is_async and self._method is not None and self._call_dynamic \
                and len(self._arg_list) == 1 and self._method.bare_name == "length":
            # 空字面量树的长度与元素类型无关：`[]`为0，`[[]]`/`[[], []]`为
            # 元素个数（见_empty_tree_array_length与.ai_changes/0.1/264五·D27）
            empty_length: Optional[int] = _empty_tree_array_length(self._arg_list[0])
            if empty_length is not None:
                return IntegerLiteral(self._src_info, self._symbol_table,
                                      f"{empty_length}ull", "SIZE_T")
        return self

    @property
    def outer_text(self) -> Optional[str]:
        # 接收者已在实参表内时其outer_text已由下方_arg_list求值（结果与副作用
        # 都已完成），不必再渲染一遍（见_receiver_in_arg_list与.ai_changes/0.1/209
        # 一.4(b)）。其余情形（函数值调用、函数名引用调用等）的求值仍不可省：
        # 被调表达式的outer_text可能带副作用（如VariableRef为函数名时生成同步/
        # 异步包装体、进而登记其参数元组类型），其结果虽可能被下方判断丢弃，
        # 副作用却决定了头文件中生成的元组结构体
        func_outer_text: Optional[str] = \
            None if self._receiver_in_arg_list else self._func_expr.outer_text
        if isinstance(self._func, FunctionName):
            # 已解析到具体函数的直接调用不将函数引用作为值求值
            func_outer_text = None
        args_outer_text: str = "\n\n".join(filter(lambda x: x is not None, map(lambda x: x.outer_text, self._arg_list)))
        # 关键字实参在set_func里已折进_arg_list、同时又保留在_kwarg_dict里（同一个
        # 表达式对象，见front_text里的同一说明）：两处都收集会把它的outer_text输出
        # 两遍——函数值实参的outer_text是同步/异步包装入口的**定义**，生成C因
        # `redefinition of '$$_N$$syncWrap'`编不过（实测`ft.map::<int32, int32>(
        # iterable = a, mapper = doubleIt, useAsync = false);`，见.ai_changes/0.1/239五的
        # r3_dupwrap_kw；位置实参的同一调用正常）。已在_arg_list里的不再收集；
        # 尚未填充的关键字实参（值为None）同时过滤掉（原先对None取outer_text会
        # 以AttributeError崩掉）。
        kwargs_outer_text: str = "\n\n".join(filter(lambda x: x is not None, (
            v.outer_text for v in self._kwarg_dict.values()
            if v is not None and not any(v is a for a in self._arg_list))))
        result: list[str] = list(filter(
            lambda x: x is not None,
            [func_outer_text, args_outer_text if args_outer_text != "" else None,
             kwargs_outer_text if kwargs_outer_text != "" else None]
        ))
        result_str: str = "\n\n".join(result)
        return result_str if result_str != "" else None

    @property
    def release_text(self) -> Optional[str]:
        """获取调用点（等待之前）释放的编译器临时对象。

        异步调用由工作线程使用的三个临时对象——实参元组、闭包实参元组与返回
        元组——都改在等待之后释放（见deferred_release_text）：本处代码位于
        waitListener之前，任务此时可能仍在读写它们，提前释放会使工作线程读到
        已释放的对象（实测为堆损坏）。
        """
        result: list[Optional[str]] = [
            # 实参元组仅在真正分配时释放：无实参的异步调用以args=NULL入队，
            # 其元组从未分配，对NULL解引用会崩溃（语句形式的表达式语句会输出
            # 本释放代码，见.ai_changes/0.1/138的附带发现）
            self._args_tuple.release_text
            if self._args_tuple is not None and self._has_args_tuple and not self._is_async else None,
            self._closure_args.release_text
            if self._closure_args is not None and not self._is_async else None,
            self._unpack_expr.release_text if self._unpack_expr is not None else None
        ]
        result_str: str = "\n".join(filter(lambda x: x is not None, result))
        return result_str if result_str != "" else None

    @property
    def deferred_release_text(self) -> Optional[str]:
        """获取异步调用在等待（waitListener）之后释放的编译器临时对象。

        实参元组（含其中的对象实参）、闭包实参元组与返回元组都由工作线程使用，
        其释放必须晚于等待：实参元组在任务期间保持对象实参有效，返回元组接收
        被调函数交出的返回值（见.ai_changes/0.1/191、192）。这些代码随等待语句输出
        （BlockStmt.add_stmt/finish的restores），而与取回代码同处一段时
        （async_wait_lines）必须排在取回之后——restore_text会读取返回元组的成员。

        结构体调用（闭包/函数值）还要在此释放调用点对函数值多记的那次持有
        （见_fn_hold_release_text与.ai_changes/0.1/224二.2）：捕获结构体由函数值
        析构释放，函数值活到等待点即保证工作线程读到的是有效内存。
        """
        if not self._is_async:
            return None
        closure_args: Optional[ClosureCallArgs] = self._release_closure_args()
        result: list[Optional[str]] = [
            # 实参元组仅在真正分配时释放（无实参的异步调用以args=NULL入队）
            self._args_tuple.release_text
            if self._args_tuple is not None and self._has_args_tuple else None,
            closure_args.release_text if closure_args is not None else None,
            # 返回元组仅由异步调用分配
            self._returns_tuple.release_text if self._has_return_values else None,
            # 为在飞任务持有的函数值（见_fn_hold_release_text与.ai_changes/0.1/224二.2）：
            # 等待之后任务不再读捕获结构体，此处释放调用点多记的那次持有。放在
            # 元组释放之后：捕获结构体由函数值析构释放，与元组的释放互不依赖，
            # 但排在最后使"元组仍持有$capture裸指针"这一事实不早于函数值消失
            self._fn_hold_release_text
        ]
        result_str: str = "\n".join(filter(lambda x: x is not None, result))
        return result_str if result_str != "" else None

    def _release_closure_args(self) -> Optional[ClosureCallArgs]:
        """获取异步结构体调用的实参元组，供释放文本使用（必要时提前建立）。

        结构体调用（闭包/函数值）的实参元组原先只在head_text/front_text里按需
        创建（见_ensure_closure_args），而释放文本在**语句入块时**就被读取
        （BlockStmt.add_stmt→DeclStmt.restore_listeners→本属性）：那时元组尚未
        创建，元组的释放文本为空——元组只分配、从不释放，其中已retain的对象
        实参永不析构，异步的map/filter每调用一次泄漏一个实参元组（WSL+LSan下
        每次调用泄漏56B+32B，见.ai_changes/0.1/221新缺陷）。故此处提前建立。
        建立时实参尚未经优化与常量替换，正文渲染时由_ensure_closure_args同步为
        当时的实参（见ClosureCallArgs.set_args）。
        函数值类型尚不可得（类型未推断出来，如错误路径）或非结构体调用时不
        建立：元组的形状无从确定，创建与报错仍由head_text/front_text负责。
        """
        if self._closure_args is None and self._is_async and self._call_struct \
                and self._func_expr is not None:
            # noinspection PyTypeChecker
            func_type: TypeName = self._func_expr.return_type
            if isinstance(func_type, FunctionTypeName):
                self._ensure_closure_args(True)
        return self._closure_args

    @property
    def _needs_fn_hold(self) -> bool:
        """获取本次调用是否要为在飞任务多记一次对闭包值的持有（见.ai_changes/0.1/224二.2）。

        只有"异步 + 结构体调用（闭包/函数值经Function结构体）"才有这份持有：
        工作线程执行闭包体时要经实参元组末尾的$capture读捕获结构体（见
        ClosureCallArgs.front_text），而捕获结构体由**函数值析构**释放
        （Function.$captureDel，见runtime.c的viola$lang$function$__del__）。
        调用点原先只把$capture裸指针拷进元组、不为在飞任务持有函数值本身：
        闭包变量按"最后一次使用"在**本条入队语句之后**就被释放（见
        BlockStmt._release_variable），而等待点在其后的语句里——入队与等待之间
        的那段窗口里工作线程读到已释放的捕获结构体（ASan报heap-use-after-free，
        小规模下表现为偶发的静默错值，见.ai_changes/0.1/223五H1/224二.2）。

        同步的结构体调用不需要（不存在在飞任务）；非结构体调用不涉及函数值。
        """
        return self._is_async and self._call_struct

    def _ensure_fn_hold_name(self) -> str:
        """获取（必要时建立）承载"为在飞任务持有的函数值"的临时变量名。

        名字按监听器名派生（监听器名已按调用点唯一，见as_async），含`$`故不与
        用户变量冲突；建立一次后固定不变——head_text的声明、front_text的retain
        与deferred_release_text的release三处必须引用同一个名字。
        """
        if self._fn_hold_name is None:
            # 名字不含类型信息，泛型实例化（instantiation）不需要重建
            self._fn_hold_name = f"{self._listener_name}$$_fn"
        return self._fn_hold_name

    @property
    def _fn_hold_decl_text(self) -> Optional[str]:
        """获取承载"为在飞任务持有的函数值"的临时变量的声明文本。

        声明与初始化必须在head_text输出（head_text必先于front_text渲染同一调用，
        见ClosureCallArgs.head_decl），否则front_text里的赋值会引用未声明的变量。
        初值NULL：块的清理路径以`if (变量)`判断是否已retain（未入队时不做任何事）。
        """
        if not self._needs_fn_hold:
            return None
        return f"{FUNCTION_T} *{self._ensure_fn_hold_name()} = NULL;"

    @property
    def _fn_hold_retain_text(self) -> Optional[str]:
        """获取调用点（入队之前）为在飞任务多记一次持有的C文本。

        **原先**：调用点只把闭包值的$capture裸指针拷进实参元组，不为在飞任务
        retain函数值——闭包变量在入队语句之后即按"最后一次使用"释放，函数值
        计数归零、其$captureDel随之释放捕获结构体，而等待点还在后面的语句里，
        工作线程于是读到已释放的捕获结构体。**现在**：先把被调表达式的值存进
        临时变量并对它retain一次，等待点再release一次，函数值（连同捕获结构体）
        因而活到等待点（见.ai_changes/0.1/224二.2，用户答复"按(a)执行"）。

        存进临时变量是必需的：被调表达式为普通过程时不能直接对表达式文本计数
        （同一文本会被读多次），等待点也要有稳定的名字可释放。
        """
        if not self._needs_fn_hold:
            return None
        name: str = self._ensure_fn_hold_name()
        return "\n".join([
            f"{name} = {self._func_expr.text};",
            # 捕获环境作为元组的末尾成员在children_front_text里已经拷出，
            # 此处retain的是函数值本身：capture由它间接保住
            retain_text(name),
        ])

    @property
    def _fn_hold_release_text(self) -> Optional[str]:
        """获取等待点释放"为在飞任务持有的函数值"的C文本（见.ai_changes/0.1/224二.2）。

        与_fn_hold_retain_text成对：等待（waitListener返回）之后任务已不再读写
        捕获结构体，此时递减计数、归零则调用函数值析构（其中释放捕获结构体与
        捕获的对象成员，见runtime.c）。置空使同段文本在清理路径上的再次输出
        为空操作（与实参元组/返回元组的释放同一写法，见deferred_release_text）。
        """
        if not self._needs_fn_hold:
            return None
        name: str = self._ensure_fn_hold_name()
        del_call: str = f"{FUNCTION_DEL_FUNC}({name}, listener);"
        return f"{refcount_release_text(name, del_call)} {name} = NULL;"

    @property
    def _has_args_tuple(self) -> bool:
        """实参是否经参数元组（_args_tuple）传递。

        无实参的调用以args=NULL入队（元组不分配）；结构体调用（闭包/函数值）
        的实参由ClosureCallArgs打包（其余临时变量），不使用_args_tuple。
        两种情形下_args_tuple的声明与释放都不能生成（前者元组未分配，
        后者其临时变量从未声明，见.ai_changes/0.1/138的附带发现）。
        """
        return not self._call_struct and len(self._arg_list) + len(self._kwarg_dict) > 0

    @property
    def _has_return_values(self) -> bool:
        """调用是否存在需要返回元组承载的返回值。

        无返回值（void）的异步调用在C层以rets为NULL入队，调用方既不分配
        返回元组，也不能对其做释放判断（否则对NULL解引用会崩溃，见开发
        疑问记录121）。同步调用的返回值经指针传递，不使用返回元组。
        """
        return len(self._returns_list) > 0

    @property
    def return_type(self) -> TypeName:
        if self._deferred_overload_name is not None:
            # 按名重载解析被推迟到实例化（278轮泛型特化，见__init__的
            # _deferred_overload_name）。模板上若能确定**所有同名候选的返回表
            # 完全一致**，结果类型与最终选中哪一条重载无关，直接给出该类型——
            # hashOf这类按键类型重载、返回类型统一的派发函数因此可以让
            # auto返回槽/auto变量在模板上照常推断（第279轮审计补）。各候选
            # 返回表不一致时给"待定类型"占位，下游按DeferredTypeName放行，
            # 实例化副本重做解析后不会再走到这里。
            common: Optional[TypeName] = self._deferred_overload_common_return_type()
            if common is not None:
                return common
            return DeferredTypeName(self._src_info)
        if self._deferred_generic_receiver:
            # 接收者本身是类型参数（见.ai_changes/0.1/223二.1）：方法尚未查找，
            # 结果类型要等实例化后才确定。模板上给"待定类型"占位——下游的
            # 赋值/实参检查按它一律放行（见DeferredTypeName），实例化副本
            # 已由_resolve_deferred_callee重做分派，不会再走到这里
            return DeferredTypeName(self._src_info)
        if isinstance(self._func, FunctionName):
            if len(self._func.type.returns) == 1:
                return self._func.type.returns[0]
            return TupleTypeName(self._src_info, self._func.type.returns)
        # 闭包/函数类型变量调用
        # noinspection PyTypeChecker
        func_type: TypeName = self._func_expr.return_type
        if not isinstance(func_type, FunctionTypeName):
            if self._deferred_generic_callee:
                # 占位符作被调方（见_check_callable与_resolve_deferred_callee）：
                # 模板上取不到returns，按占位符类型本身给出（实参/赋值的隐式转换
                # 对占位符一律放行，见GenericArgument.convertible_to）。实例化的
                # 副本已由_resolve_deferred_callee重判，不会再走到这里
                return func_type
            # 兜底：被调方不是函数值的调用本该在set_func里报错（见_check_callable），
            # 此处不再给出内部AttributeError（见.ai_changes/0.1/204五）
            raise CompilerException(
                f"The value of type "
                f"{symbol_module.display_type_name(func_type, self._symbol_table)} is not callable.",
                self._src_info)
        if len(func_type.returns) == 1:
            return func_type.returns[0]
        return TupleTypeName(self._src_info, func_type.returns)

    @property
    def declared_return_types(self) -> Optional[list[TypeName]]:
        """获取被调方声明的返回值类型列表（无法静态确定时为None）。

        与return_type的区别：return_type在"一个元组类型返回值"与"多个返回值"
        两种情况下都给出元组类型，而本属性保留声明本身的结构（元素个数与各项
        类型），供解包判断被调方究竟按几个返回值返回（见is_single_tuple_result）。
        """
        if isinstance(self._func, FunctionName):
            return list(self._func.type.returns)
        if self._func_expr is None:
            return None
        func_type: TypeName = self._func_expr.return_type
        if not isinstance(func_type, FunctionTypeName):
            return None
        return list(func_type.returns)

    @property
    def is_single_tuple_result(self) -> bool:
        """判断调用是否以"一个元组类型的返回值"返回整个元组。

        此时返回值槽是一个元组指针，解包必须先把元组取回再逐个读取成员，不能
        由调用直接写入多个目标变量（见UnpackExpr.set_returns的delegate分支与
        .ai_changes/0.1/202二.6(e)）。
        """
        returns: Optional[list[TypeName]] = self.declared_return_types
        return returns is not None and len(returns) == 1 and isinstance(returns[0], TupleTypeName)

    def is_callee(self, expr: Expression) -> bool:
        """判断给定表达式是否为本调用的被调表达式。

        被调表达式可能在实参之后才由set_func设置，故调用方需先登记
        _func_expr再调用AttrOp.bind_parent，使AttrOp能识别自身身份
        （见.ai_changes/0.1/116）。
        """
        return self._func_expr is expr

    def _bind_method(self, attr_op: "AttrOp") -> None:
        """根据调用参数解析方法并绑定其完整C名称。"""
        # 动态调用的首个实参是接收者自身（见set_func），不属于形参表；方法查找
        # 自行补上接收者（见AttrOp.find_method的动态分支），故此处必须扣除，
        # 否则接收者被计入两次而报"Method not found"。set_func中的首次绑定在
        # 接收者入列之前进行，扣除是空操作；泛型方法实例化后的重新绑定
        # （见CallOp.instantiation）则必须扣除（见.ai_changes/0.1/210二.12）
        receiver_count: int = 1 if self._call_dynamic and len(self._arg_list) > 0 else 0
        arg_list: list[Expression] = self._arg_list[receiver_count:]
        # 实参表达式自己可能没有解析出类型（如把一个不存在的属性/方法当函数值
        # 传参：`h(o.bump2)`）。原先后续对None取`.name`/`.convertible_to`会抛
        # Python AttributeError，用户拿到内部回溯；现在在**该实参的位置**上给出
        # 编译器诊断（根因通常由该表达式自己的检查给出，这里至少指出是哪个实参
        # 无法确定类型，见.ai_changes/0.1/259五·F2）。
        for arg_expr in arg_list:
            if arg_expr.return_type is None:
                raise CompilerException(
                    "Cannot determine the type of this argument.", arg_expr._src_info)
        # 使用实际的类型对象（泛型实例化后的数组等方法查找需要具体类型）。
        # 字面量实参用带标记的类型对象（见.ai_changes/0.1/44二.5与Literal.
        # overload_argument_type）：单实参重载解析据此把形参类型恰等于字面量类型的
        # 候选优先于其余候选（见find_methods）；变量/表达式实参不带标记，行为不变。
        attr_op._arg_type_objs = list(map(
            lambda x: x.overload_argument_type if isinstance(x, Literal) else x.return_type,
            arg_list))
        # 尚未填充的关键字实参（值为None）不登记类型对象，否则方法查找会拿到None
        attr_op._kwarg_type_objs = dict(map(
            lambda x: (x[0], x[1].overload_argument_type
                       if isinstance(x[1], Literal) else x[1].return_type),
            filter(lambda x: x[1] is not None, self._kwarg_dict.items())))
        # x.toString()在set_func中解析到string类上的静态转换函数（基本类型等
        # 没有方法表的类型，见.ai_changes/0.1/166）。泛型实例化后的重新绑定必须走
        # 同一条路径：否则按常规方法查找会报"Variable to get attribute is not
        # a class type"（实测泛型函数体内的局部变量调用toString，见开发疑问
        # 记录195）
        to_string_method: Optional[MethodName] = self._find_to_string_method(attr_op)
        if to_string_method is not None:
            method: MethodName = to_string_method
        else:
            # 实参表达式可能**没有返回类型**（它自己就解析失败了，如把一个不存在
            # 的方法当函数值传参：`h(o.bump2)`）——此时不能对None取`.name`，
            # 否则用户拿到Python AttributeError而不是编译器诊断。空名不会匹配
            # 任何形参类型，方法查找会给出正常的"找不到方法/属性"报错；真正
            # 的根因由该实参表达式自己的诊断给出（见.ai_changes/0.1/259五·F2）。
            method = attr_op.find_method(
                [(x.return_type.name if x.return_type is not None else "")
                 for x in arg_list],
                {k: v.return_type.name
                 for k, v in self._kwarg_dict.items()
                 if v is not None and v.return_type is not None}
            )
        self._func = method.as_function()
        self._method = method
        self._resolved_name = method.name
        self._resolved_async_name = method.as_async().name

    def _check_ctor_class(self, cls: ClassName) -> None:
        """检查构造调用绑定到的`__new__`是否由被构造的类自己声明（见.ai_changes/0.1/218追加）。

        类没有自己的`__new__`时（wrapper/unsafe类、含动态属性的类与抽象类不补默认
        构造函数，见global_parser的__needs_default_constructor），方法查找会沿继承链
        取到父类的`__new__`，而它的返回值是父类类型，于是在声明处报成
        "父类 cannot be assigned to 子类"——用户看不出真正原因（子类必须自己写
        `__new__`）。此处按绑定结果直接给出可据以改写的报错。
        """
        method: Optional[MethodName] = self._method
        owner: Optional[ClassName] = getattr(method, "cls", None)
        if method is None or owner is None or owner.name == cls.name:
            return
        class_text: str = symbol_module.display_type_name(cls, self._symbol_table)
        owner_text: str = symbol_module.display_type_name(owner, self._symbol_table)
        raise CompilerException(
            f"Class {class_text} can not be constructed: it has no constructor __new__ of its own, "
            f"and the inherited {owner_text}.__new__ returns {owner_text} instead of {class_text}. "
            f"wrapper/unsafe classes and classes with dynamic properties do not get a default "
            f"constructor, so {class_text} must define its own __new__.", self._src_info)

    def _find_to_string_method(self, attr_op: "AttrOp") -> Optional[MethodName]:
        """解析x.toString()到string类上的静态转换函数（见.ai_changes/0.1/166）。

        仅当无实参且调用者的类型有对应转换函数时生效（string自身也在映射表中）；
        自定义类由其自身的方法表解析，不在映射表中，因而返回None，
        由常规方法查找给出错误。

        动态调用（_call_dynamic）的第一个实参是接收者自身，不属于形参，
        故判断"无实参"时须扣除（见.ai_changes/0.1/195）。
        """
        receiver_count: int = 1 if self._call_dynamic else 0
        if attr_op.attr != "toString" or len(self._arg_list) > receiver_count or len(self._kwarg_dict) > 0:
            return None
        caller_type: Optional[TypeName] = attr_op.caller.return_type
        if caller_type is None:
            return None
        return get_to_string_method(caller_type)

    def _check_array_slice_call(self, attr_op: "AttrOp") -> None:
        """把内置数组的slice(start, end)调用改写为等效的切片下标（见.ai_changes/0.1/204五）。

        手册"数组的访问与操作"记有`T[] slice4 = var.slice(startIndex, endIndex);`
        并注明"相当于slice0"（即`var[startIndex:endIndex]`），但内置数组类型的方法
        表（见symbol._array_method_descs）中没有slice——按手册书写只会得到
        "Method not found: viola.lang.int32[].slice(...)"。

        改写按手册给出的等效关系进行：两个实参合成一个切片对象（SliceRef，步长取
        默认值1），属性名换成__getitem__，于是走与`var[start:end]`完全相同的路径
        （含end超出长度时的钳制与元素的引用计数，语义不必另写一遍）。类型上真的
        有slice方法时（如日后在方法表中补上）不改写，交由常规方法查找处理。
        """
        if attr_op.attr != "slice" or len(self._arg_list) != 2 or len(self._kwarg_dict) > 0:
            return
        caller_type: Optional[TypeName] = attr_op.caller.return_type
        if not isinstance(caller_type, ArrayTypeName):
            return
        if any(name == "slice" for name, _ in caller_type.methods):
            return
        start_expr: Optional[Expression] = self._arg_list[0]
        end_expr: Optional[Expression] = self._arg_list[1]
        if start_expr is None or end_expr is None:
            # 实参表达式尚未全部设置（如按关键字传入）：交给常规查找报错
            return
        slice_expr: SliceRef = SliceRef(self._src_info, self._symbol_table)
        slice_expr.set_start(start_expr)
        slice_expr.set_end(end_expr)
        self._arg_list = [slice_expr]
        attr_op.set_attr("__getitem__")

    def _check_callable(self, expr: Expression) -> None:
        """检查被调表达式是否为函数值，否则报出明确的"不可调用"错误。

        被调方只能是函数类型（含函数值变量、闭包、返回函数值的表达式）时，
        才会走到闭包调用（_call_struct）这条路径。被调方不是函数值时
        （如把整型变量当函数调用：`int f = 5; f(1);`，或函数名被同名局部
        变量遮蔽：`fn method(int x) -> (int r); int method = 5; method(1);`）
        原先仍按闭包调用继续，直到求返回类型时在元素类型上取returns属性，
        报出编译器内部的AttributeError（'BaseTypeName' object has no
        attribute 'returns'），用户既看不懂也拿不到出错位置
        （见.ai_changes/0.1/204五）。

        类类型（含数组、元组）在此之前已由__call__路径处理，故此处只须
        判定函数类型。

        泛型占位符（`fn applyG::<F>(F g, int x) { r = g(x); }`）放行：模板上
        取不到F的returns，可调用性要等实例化、占位符换成具体类型之后才能判定
        （见_callable_deferred与CallOp.instantiation，.ai_changes/0.1/218二.1）。
        """
        actual: Optional[TypeName] = expr.return_type
        if actual is None:
            # 取不到返回类型（方法引用及其加括号形式，见AttrOp.return_type）：
            # 先校验被调表达式本身，由它给出更贴切的报错（"方法不能作值"等）。
            # 原先无条件取source_name，报出内部AttributeError（`(a.m)(1)`，
            # 见.ai_changes/0.1/207五.2）
            expr.validate()
        if isinstance(actual, FunctionTypeName):
            return
        if isinstance(actual, GenericArgument):
            # 泛型占位符作被调方（`F g; g(x);`，见本方法说明）：模板编译时放行，
            # 由实例化后的重判给出结论（见_pending_callee）
            return
        if isinstance(actual, TupleTypeName) and len(actual.types) == 1 and \
                isinstance(actual.types[0], FunctionTypeName):
            # 函数类型外面多套了一层括号（`((int) -> (int)) g;`）：它被解析成
            # "只有一项的元组类型"，于是调用时报"不可调用"。这里给出可行写法
            # （见.ai_changes/0.1/217二.5/五）
            raise CompilerException(
                f"The value of type {symbol_module.display_type_name(actual, self._symbol_table)} "
                f"is not callable: the outer parentheses make it a one-element tuple type. "
                f"Write the function type without them: "
                f"{symbol_module.display_type_name(actual.types[0], self._symbol_table)}.",
                self._src_info)
        raise CompilerException(
            f"The value of type "
            f"{symbol_module.display_type_name(actual, self._symbol_table) if actual is not None else 'unknown'} "
            f"is not callable.",
            self._src_info)

    def _resolve_generic_function_overload(self, expr: VariableRef) -> VariableRef:
        """按调用实参解析同一类型参数个数下的泛型函数重载。

        GenericCall 在调用参数构造前完成；遇到同数量的泛型重载时，它把声明集合
        与显式类型实参暂存在VariableRef上。此处已能看到全部值实参，故先用各候选
        的实例化形参类型解析实参位置上的重载名，再复用SymbolTable.find_functions
        的普通重载规则，最后只实例化被选中的函数。
        """
        info: Optional[tuple[tuple[FunctionName, ...], tuple[TypeName, ...]]] = \
            getattr(expr, "generic_overload_info", None)
        if info is None:
            return expr
        candidates, type_args = info

        signatures: dict[str, FunctionTypeName] = {
            candidate.name: candidate.type.instantiation_func_t(list(type_args))
            for candidate in candidates
        }

        def hint_types(index: int, kwarg_name: Optional[str]) -> list[TypeName]:
            result: list[TypeName] = []
            for candidate in candidates:
                signature: FunctionTypeName = signatures[candidate.name]
                if kwarg_name is not None:
                    if kwarg_name in candidate.arg_names:
                        result.append(signature.args[candidate.arg_names.index(kwarg_name)])
                elif 0 <= index < len(signature.args):
                    result.append(signature.args[index])
            return result

        resolve_deferred_arg_overloads(self._arg_list, self._kwarg_dict, hint_types)
        name: str = symbol_module.strip_trailing_overload_suffix(candidates[0].raw_name)
        matches: list[FunctionName] = self._symbol_table.find_functions(
            name, self.arg_types, self.kwarg_types, visible_only=True,
            generic_type_args=type_args)
        if len(matches) != 1:
            candidate_text: str = ", ".join(
                f"{symbol_module.display_function_name(candidate, self._symbol_table)}"
                f"({', '.join(symbol_module.display_type_name(t, self._symbol_table)
                              for t in signatures[candidate.name].args)})"
                for candidate in candidates)
            if len(matches) > 1:
                raise CompilerException(
                    f"Ambiguous call: {symbol_module.display_function_name(candidates[0], self._symbol_table)}"
                    f"(...) (candidates: {candidate_text})",
                    self._src_info)
            actual_args: str = ", ".join(
                [symbol_module.display_type_name(t, self._symbol_table) for t in self.arg_types]
                + [f"{arg_name} = {symbol_module.display_type_name(t, self._symbol_table)}"
                   for arg_name, t in self.kwarg_types.items()])
            raise CompilerException(
                f"No matching overload: "
                f"{symbol_module.display_function_name(candidates[0], self._symbol_table)}"
                f"({actual_args}) (candidates: {candidate_text})",
                self._src_info)

        selected_name: str = matches[0].name
        selected: FunctionName = next(
            candidate for candidate in candidates if candidate.name == selected_name)
        # 模块级访问修饰符检查（278轮补）：泛型重载在此时才选出具体候选，
        # 受protected/private限制的模块级函数同样不能经此路径跨模块取用
        # （与被调方位置的重载解析同一口径，见compiler_vm.__make_variable_ref）。
        self._symbol_table.check_module_access(selected)
        instance: FunctionName = self._symbol_table.get_generic_func_instance(selected, type_args)
        result: VariableRef = VariableRef(self._src_info, self._symbol_table, instance)
        if any(isinstance(t, GenericArgument) for t in type_args):
            # 泛型函数体内的递归调用仍需在外层函数实例化时按具体类型重查。
            result.generic_call_info = (selected, type_args)
        return result

    def set_func(self, expr: Expression) -> None:

        """设置被调用的函数表达式，根据表达式类型自动处理分发逻辑。

        支持四种调用形式：
        - 类构造：ClassRef → 调用 __new__
        - 可调用对象：return_type 是 ClassName → 调用 __call__
        - 普通函数：VariableRef 直接引用函数
        - 方法调用：AttrOp → 动态/静态方法分发

        同时处理默认参数填充：将未提供的位置参数用默认值补全。

        Args:
            expr: 表示被调用函数的表达式。

        Raises:
            CompilerException: 缺少参数且无默认值时抛出。
        """
        if isinstance(expr, VariableRef) and \
                getattr(expr, "generic_overload_info", None) is not None:
            expr = self._resolve_generic_function_overload(expr)
        if isinstance(expr, VariableRef) and \
                getattr(expr, "deferred_overload_call_name", None) is not None:
            # 泛型特化（278轮）：被调方是按名重载解析的自由函数、且实参类型含
            # 泛型参数——模板上选不出（也不该选）具体重载，记下名字后就此返回：
            # _func/_func_expr保持None（return_type给DeferredTypeName占位），
            # 实参校验等由实例化副本在_resolve_deferred_overload_call里重做。
            # 参考同一形状的_deferred_generic_receiver：模板上只登记、不绑定。
            self._deferred_overload_name = getattr(expr, "deferred_overload_call_name")
            return
        if isinstance(expr, AttrOp):
            # AttrOp被调方的身份须在**任何return_type读取之前**登记：下面的分支
            # 选择（类构造/可调用对象/元组类型/普通函数/AttrOp）会先行读取
            # expr.return_type，而静态方法与构造的方法调用其被调方同样是AttrOp
            # （`string.fromInt(v)`、`Array::<T>.__new__(...)`）。未登记时AttrOp
            # 会按"方法当值用"判定（见_method_value与.ai_changes/0.1/45二.9），正常
            # 的方法调用因此被误报成"方法不能当值用"——分派的重做在AttrOp分支里，
            # 本处只登记身份。set_func的入参按定义就是被调方（见
            # compiler_vm.__call_set_func），登记不改变后续任何判定；AttrOp分支里
            # 的登记保持原样（同一对象重复赋值）
            self._func_expr = expr
        # 实参位置上的重载名占位（`call(ov, 41)`的`ov`，见DeferredOverloadRef）：
        # 此刻被调方表达式已入栈，按它的声明形参类型把能解的先解出来——必须
        # 在下面任何一次`arg_types`取用（bind_parent经_set_expected_type取实参
        # 类型、方法查找按实参类型选重载）之前完成，未解的占位取用会直接报
        # 定向文案（见.ai_changes/0.1/45二.10）
        self._resolve_deferred_arg_overloads(expr)
        if isinstance(expr, (ClassRef, TypeRef)) and isinstance(expr.return_type, ClassName):
            if expr.return_type.is_interface:
                # 接口不可实例化
                raise CompilerException(
                    f"Interface {symbol_module.display_type_name(expr.return_type, self._symbol_table)} "
                    f"can not be instantiated.", self._src_info)
            if expr.return_type.is_abstract and \
                    not any(m_name == "__new__" and getattr(m, "cls", None) is expr.return_type
                            for (m_name, _), m in expr.return_type.methods.items()):
                # 抽象类不可实例化（见.ai_changes/0.1/247五·D2）：没有可用的 __new__
                # 时在这里就报定向错误，不再落到误导性的
                # `Method not found: A.__new__()`。有自定义构造的抽象类不能在此
                # 直接报错——`super = 抽象父类(...)` 是合法的父类构造初始化，
                # 它走同一条表达式绑定路径；那种形状由调用渲染前的
                # CallOp._check_abstract_instantiation 报出（super 语句不渲染
                # 被调方调用本身，故不会误报）。
                raise CompilerException(
                    f"Abstract class {symbol_module.display_type_name(expr.return_type, self._symbol_table)} "
                    f"can not be instantiated.", self._src_info)
            attr_op = AttrOp(self._src_info, self._symbol_table)
            attr_op.set_caller(expr)
            attr_op.set_attr("__new__")
            # 合成AttrOp的被调方身份须在**任何后续读取之前**登记（见set_func开头的
            # 同一登记）：绑定后_method_value才认得出"这是调用的一部分"；否则
            # 渲染期AttrOp.outer_text会把合成AttrOp按"方法当值用"判定，泛型类模板
            # 上的构造（`Array::<T>(...)`）误报"__new__ is generic"（见45二.9）
            self._func_expr = attr_op
            attr_op.bind_parent(self)
            self._bind_method(attr_op)
            self._check_ctor_class(expr.return_type)
        elif isinstance(expr.return_type, ClassName) and isinstance(expr, VariableRef) \
                and (expr.var.name, None) not in self._symbol_table:
            # 自动创建的 VariableRef（如 Container_0::<int>），是构造函数调用
            if expr.return_type.is_interface:
                raise CompilerException(
                    f"Interface {symbol_module.display_type_name(expr.return_type, self._symbol_table)} "
                    f"can not be instantiated.", self._src_info)
            if expr.return_type.is_abstract and \
                    not any(m_name == "__new__" and getattr(m, "cls", None) is expr.return_type
                            for (m_name, _), m in expr.return_type.methods.items()):
                # 抽象类不可实例化（同上一分支的说明与.ai_changes/0.1/247五·D2）
                raise CompilerException(
                    f"Abstract class {symbol_module.display_type_name(expr.return_type, self._symbol_table)} "
                    f"can not be instantiated.", self._src_info)
            attr_op = AttrOp(self._src_info, self._symbol_table)
            attr_op.set_caller(expr)
            attr_op.set_attr("__new__")
            # 先登记被调方身份再绑定（同上一分支）
            self._func_expr = attr_op
            attr_op.bind_parent(self)
            self._bind_method(attr_op)
            self._check_ctor_class(expr.return_type)
        elif isinstance(expr.return_type, TupleTypeName) and len(expr.return_type.types) == 1 and \
                isinstance(expr.return_type.types[0], FunctionTypeName):
            # 函数类型外面多套了一层括号（`((int) -> (int)) g; g(1)`）：它按"只有
            # 一项的元组类型"解析，调用时本来会走到下面的`__call__`查找、报
            # `Method not found: ((int32) -> (int32)).__call__(int32)`——既看不出
            # 原因也看不出怎么办。这里直接给出可行写法（见.ai_changes/0.1/217二.5）
            raise CompilerException(
                f"The value of type {symbol_module.display_type_name(expr.return_type, self._symbol_table)} "
                f"is not callable: the outer parentheses make it a one-element tuple type. "
                f"Write the function type without them: "
                f"{symbol_module.display_type_name(expr.return_type.types[0], self._symbol_table)}.",
                self._src_info)
        elif isinstance(expr.return_type, ClassName):
            attr_op = AttrOp(self._src_info, self._symbol_table)
            attr_op.set_caller(expr)
            attr_op.set_attr("__call__")
            # 先登记被调方身份再绑定（同上两个构造分支）
            self._func_expr = attr_op
            attr_op.bind_parent(self)
            self._bind_method(attr_op)
            self._call_dynamic = True
            self._arg_list = [expr] + self._arg_list
        elif isinstance(expr, VariableRef):
            if isinstance(expr.var, FunctionName):
                if expr.var.type.is_generic:
                    # 泛型函数未给出类型实参：调用点解析到的是泛型模板本身，
                    # 模板的函数体无法按具体类型生成C代码（其返回类型可能是
                    # 泛型参数构成的数组、函数值等）。0.1不实现按实参类型推断
                    # 泛型实参，此处报出明确错误（见.ai_changes/0.1/196，原条目为
                    # 第195条新增疑问2）。文本按手册"泛型函数与泛型方法"一节
                    # 统一（见.ai_changes/0.1/204五；另一处同文本的报错在
                    # compiler_vm._make_variable_ref的泛型回退分支）
                    func_name: str = symbol_module.display_function_name(
                        expr.var, self._symbol_table)
                    raise CompilerException(
                        f"Function {func_name} is generic: explicit type arguments are required "
                        f"(write {func_name}::<T>(...)).", self._src_info)
                self._func = expr.var
            else:
                # 闭包或函数类型变量：通过结构体func成员调用
                self._check_callable(expr)
                self._call_struct = True
                self._deferred_generic_callee = isinstance(expr.return_type, GenericArgument)
            self._func_expr = expr
            if self._call_struct:
                # 方法值变量（`auto s = C.sm; s(...)`）的关键字检查（见开发疑问
                # 记录46二.9）：关键字只能是方法自身（除接收者外）的形参名
                self._check_method_value_kwarg_names()
        elif isinstance(expr, AttrOp):
            # 先登记被调表达式再绑定父节点：AttrOp只在“确为被调表达式”时
            # 才从本调用取实参类型（见.ai_changes/0.1/116）
            self._func_expr = expr
            # 内置数组的slice(start, end)按手册的等效写法改写为切片下标：须在
            # bind_parent之前做，AttrOp的实参类型正是在bind_parent中从本调用
            # 取到的（见_check_array_slice_call）
            self._check_array_slice_call(expr)
            if not type_is_fully_concrete(expr.caller.return_type) \
                    and (isinstance(expr.caller.return_type, (GenericArgument, DeferredTypeName))
                         or isinstance(expr.caller.return_type, TupleTypeName)):
                # **接收者类型含泛型参数**（见.ai_changes/0.1/223二.1与226二.4）：
                # 泛型函数/方法体内的`x.toString()`（x的类型是T）、
                # `this.v.toString()`（成员v的类型是T）、`a[0].toString()`
                # （a的类型是T[]，下标的类型是T）、`x.bump(1).fmt()`（链式调用，
                # 内层结果类型是待定占位），以及**成员含泛型参数的元组**
                # （226二.4新增）：`(T, T) t = (a, a); t.toString();`
                # 与`genTwo::<T>(a).toString()`，接收者类型是(T, T)而不是裸的T，
                # 而元组的toString由编译器按元素类型生成（见symbol.py的
                # _tuple_can_to_string）：模板上成员类型未定、没有这个方法，
                # 原先报`Method not found: (T, T).toString()`或泄漏内部类型名的
                # `Tuple.1.T.1.T is not a class`。模板上无从查找方法——
                # AttrOp.find_method要求接收者是类类型，裸占位符原先报
                # `Variable to get attribute is not a class type`。
                # 与"被调方类型是泛型占位符"（_deferred_generic_callee）同样处理：
                # 模板上只登记被调表达式，分派、绑定与实参校验都等实例化副本
                # 由_resolve_deferred_callee重做（此时接收者已是具体类型，
                # 走与普通调用完全相同的那条路径；模板本身不生成代码，
                # 未被实例化的模板不会留下未解析的调用）。
                #
                # 判据**不含**其它含泛型参数的组合类型：`T[]`上的方法
                # （`length()`、`concat()`等）与元素类型无关，数组类型自己就登记了
                # 这些方法，照常解析即可——一律推迟会让`T[]`接收者的调用在模板上
                # 拿不到返回类型（实测`accumulated.length() - inputs.length()`
                # 作为切片起点报"The slice start must be an integer, but unknown
                # is given."，见viola_libs/viola/util/functools.vla）。
                # 元组则相反：它的方法（toString）**按元素类型单态化**，
                # 模板上必然取不到，只能等实例化。
                # bind_parent仍要做：AttrOp的实参类型从本调用取（见116）
                expr.bind_parent(self)
                self._deferred_generic_receiver = True
                # 接收者仍按**动态调用**入列（与普通方法调用同形）：async调用在
                # 模板上就会据_arg_list建实参元组、据此生成$async包装体，实例化
                # 副本上再重做分派时把这一项摘掉（见_resolve_deferred_callee），
                # 否则模板上按"无接收者"建的元组与实例化后的实参表不一致
                self._arg_list = [expr.caller] + self._arg_list
                return
            expr.bind_parent(self)
            # 值到字符串的转换（见.ai_changes/0.1/166）：x.toString()在x不是类类型时
            # 解析到string类上的静态转换函数，接收者作为其唯一实参
            to_string_method: Optional[MethodName] = self._find_to_string_method(expr)
            if to_string_method is None and isinstance(expr.return_type, FunctionTypeName):
                # 成员里存放的函数值（如属性`(int) -> (int) f;`，见.ai_changes/0.1/
                # 207五.7）：与函数值局部变量等价，按Function结构体的syncPtr/
                # asyncPtr调用。原先一律去方法表里找同名方法，这类调用报
                # "Method not found"——而同一函数值赋给局部变量后调用、或写成
                # (h2.f)(9)（由BracketsOp走可调用对象路径）都能用。属性读取的
                # 访问权限检查由AttrOp.validate按属性本身给出
                self._call_struct = True
            elif to_string_method is None and isinstance(expr.return_type, GenericArgument):
                # 成员的**类型**是泛型占位符（泛型类的方法体里的`this.value(x)`，
                # 成员value的类型是T）：与形参是同一种"被调方类型待定"，同样
                # 推迟到实例化（见_callable_deferred与_resolve_deferred_callee）。
                # 原先直接去方法表里找方法，报
                # `Method not found: main.Box.value(viola.lang.int32)`
                self._call_struct = True
                self._deferred_generic_callee = True
            else:
                if to_string_method is not None:
                    method: MethodName = to_string_method
                else:
                    method = expr.find_method(
                        list(map(lambda x: x.return_type.name, self._arg_list)),
                        dict(map(lambda x: (x[0], x[1].return_type.name), self._kwarg_dict.items()))
                    )
                # 泛型**模板**名上直接调静态方法（`GS.sm(1)`，见.ai_changes/0.1/
                # 247五·D11的同类形状）：模板没有C定义，生成的调用会指向
                # `main$GS$sm$_0$_0`这种未声明符号，C阶段才报错；这里要求写
                # 显式类型实参。`GS::<T>.sm(...)`（伪实例）不受影响。
                if method.is_static and to_string_method is None \
                        and isinstance(expr.caller, (TypeRef, ClassRef)):
                    receiver_cls = getattr(method, "cls", None)
                    if isinstance(receiver_cls, ClassName) and receiver_cls.is_generic \
                            and not receiver_cls.is_generic_pseudo_instance:
                        receiver_text: str = symbol_module.display_type_name(
                            receiver_cls, self._symbol_table)
                        raise CompilerException(
                            f"Class {receiver_text} is generic: static method call requires "
                            f"explicit type arguments (write "
                            f"{receiver_text}::<T>.{expr.attribute_name}(...), for example "
                            f"{receiver_text}::<int32>.{expr.attribute_name}(...)).",
                            self._src_info)
                # noinspection PyUnresolvedReferences
                self._call_dynamic = not method.is_static or to_string_method is not None
                if self._call_dynamic and isinstance(expr.caller, TypeRef):
                    # **类型名上的方法值被直接调用**（`int32[].length(a)`、
                    # `Ints.ljust`这类别名写法同理，见.ai_changes/0.1/245二.10的
                    # 答复"应当支持"）：接收者位置上的"值"是类型名本身，不是
                    # 可求值的接收者——方法值在这里是**未绑定**形态，接收者由
                    # 调用方按位置传（与`auto f = int32[].length; f(a);`同一语义，
                    # 见AttrOp.resolve_method_value_by_declared_type的取值路径）。
                    # 故不把类型名并进实参表
                    # （改前并进去后生成的C把类型名当实参：
                    # `viola$lang$int32$$array$length$_0(viola$lang$int32$$array, a, ...)`，
                    # C阶段报`unexpected type name`，见.ai_changes/0.1/244五·29）。
                    # 接收者确实要有一个：实参表为空时下面的实参个数检查抓不到
                    # （它只查"过多"），故在此定向报出
                    if len(self._arg_list) == 0:
                        raise CompilerException(
                            f"Method value taken from type "
                            f"{symbol_module.display_type_name(expr.caller.return_type, self._symbol_table)}"
                            f" needs the receiver as its first argument (write "
                            f"'{symbol_module.display_type_name(expr.caller.return_type, self._symbol_table)}"
                            f".{expr.attribute_name}(<receiver>, ...)').", self._src_info)
                self._func = method.as_function()
                self._method = method
                self._resolved_name = method.name
                self._resolved_async_name = method.as_async().name
                self._func_expr = expr
                if self._call_dynamic and not isinstance(expr.caller, TypeRef):
                    self._arg_list = [expr.caller] + self._arg_list
        else:
            self._check_callable(expr)
            self._func_expr = expr
            self._call_struct = True
            self._deferred_generic_callee = isinstance(expr.return_type, GenericArgument)
            # 方法值调用的关键字检查（见.ai_changes/0.1/46二.9）：关键字只能是方法
            # 自身（除接收者外）的形参名，接收者写不出名字、只能位置传
            self._check_method_value_kwarg_names()
        if self._func is not None and isinstance(self._func, FunctionName):
            # 实参过多校验（见.ai_changes/0.1/99）：动态调用的第一个实参是接收者
            # （调用方对象），不属于形参列表，比较时需要排除
            receiver_count: int = 1 if self._call_dynamic else 0
            declared_count: int = len(self._func.arg_names) + receiver_count
            if len(self._arg_list) > declared_count:
                raise CompilerException(
                    f"Function {symbol_module.display_function_name(self._func, self._symbol_table)} "
                    f"expects at most {declared_count} argument(s), "
                    f"but {len(self._arg_list)} given.", self._src_info)
            self._check_kwarg_names()
            func_arg_names: list[str] = self._func.arg_names[len(self._arg_list):]
            for n in func_arg_names:
                if n in self._kwarg_dict:
                    # 折入的位置即该关键字实参声明位置上的实参下标（见_kwarg_index
                    # 与_materialize_kwargs_text）：值须在该关键字实参的**书写位置**
                    # 读进临时量，C实参表仍按本处的声明顺序排列
                    self._kwarg_index[n] = len(self._arg_list)
                    self._arg_list.append(self._kwarg_dict[n])
                else:
                    if n in self._func.default_params:
                        self._arg_list.append(VariableRef(self._src_info, self._symbol_table, self._func.default_params[n]))
                    else:
                        # 既未提供实参又没有默认值：若继续下去会生成实参个数
                        # 不足的C调用，只能由gcc报错（见.ai_changes/0.1/99）
                        raise CompilerException(
                            f"Missing argument {n} for function "
                            f"{symbol_module.display_function_name(self._func, self._symbol_table)}, "
                            f"and it has no default value.", self._src_info)
            # 数组字面量的元素类型按形参类型推断（空字面量的元素类型未知；
            # 非空字面量的元素类型与形参不同时按形参改写，避免按错误的元素
            # 宽度重解释同一块内存，见.ai_changes/0.1/155。元素类型不同又无法
            # 转换时set_inferred_element_type不改写，由后续类型检查报出）
            for i, arg in enumerate(self._arg_list):
                if i >= len(self._func.type.args):
                    break
                expected: TypeName = self._func.type.args[i]
                # 形参类型本身是空数组字面量（只有方法注册在EmptyArrayTypeName
                # 上时才会出现，如`[].length()`的接收者形参）：元素类型未知，
                # 不能按它推断实参，也不能做逐元素转换（见.ai_changes/0.1/264二.4）
                if isinstance(expected, ArrayTypeName) and \
                        (isinstance(expected, EmptyArrayTypeName)
                         or isinstance(expected.raw_element_type, EmptyArrayTypeName)):
                    continue
                # `[].toString()`的接收者：默认对象toString的形参是ptr，空字面量
                # 没有元素类型、本不该转换；该调用随后由CallOp.optimize折叠为
                # "[]"，接收者不会进入生成的C。这里跳过转换，既不报"Element
                # type not specified"，也不生成空数组类型（见.ai_changes/0.1/264
                # 五·D25的补充）。
                arg_literal: Expression = _strip_brackets_operand(arg)
                if i == 0 and self._call_dynamic and self._method is not None \
                        and self._method.bare_name == "_objectToString" \
                        and isinstance(arg_literal, ArrayRef) \
                        and _is_untyped_empty_array(arg_literal):
                    continue
                if isinstance(arg_literal, ArrayRef) and isinstance(expected, ArrayTypeName):
                    arg_literal.set_inferred_element_type(expected.element_type)
                    # 嵌套数组等**复合元素**的字面量不能按元素类型改写
                    # （见ArrayRef._can_infer_element_type）：落到下面的逐元素转换，
                    # 不能就此continue（原先元素类型不同的嵌套字面量实参直接按
                    # 目标元素宽度重解释，见233轮缺陷修复）
                    if not needs_array_conversion(arg_literal.return_type, expected):
                        continue
                # 元素类型不同的数组实参按形参的元素类型逐个转换（见.ai_changes/0.1/158）。
                # 动态调用的首个实参是接收者，与形参列表的首个元素（接收者）对齐
                self._arg_list[i] = convert_array_argument(arg, expected, self._symbol_table)
        elif self._call_struct and self._convert_struct_args is not None:
            # 函数值调用（经Function结构体）的形参类型在编译期同样**已知**
            # （函数值的类型标注给出），故与直接调用同一口径：数组/元组字面量实参
            # 按形参类型改写元素/成员类型，非字面量的值按目标类型逐元素/逐成员转换。
            # 原先这一步只对"已解析到FunctionName"的直接调用做，函数值调用的字面量
            # 实参保留自身推断出的类型（如`ft((5, 6))`的实参推成(int32,int32)），
            # 而被调方按形参类型(int64,int64)读取成员——实测得到垃圾值
            # （`ft((5, 6))`打印-9223358813860428140而非11，见.ai_changes/0.1/213五.2）。
            # 因形参按**位置**填入（关键字实参另有按名匹配的运行期路径），此处按
            # 下标逐个对齐即可（见_convert_struct_args的说明）。
            for i, arg in enumerate(self._arg_list):
                if i >= len(self._convert_struct_args):
                    break
                expected: TypeName = self._convert_struct_args[i]
                # 形参类型本身元素未知（空数组字面量）：不能推断/转换（同上）
                if isinstance(expected, ArrayTypeName) and \
                        (isinstance(expected, EmptyArrayTypeName)
                         or isinstance(expected.raw_element_type, EmptyArrayTypeName)):
                    continue
                arg_literal = _strip_brackets_operand(arg)
                if isinstance(arg_literal, ArrayRef) and isinstance(expected, ArrayTypeName):
                    arg_literal.set_inferred_element_type(expected.element_type)
                    # 复合元素的字面量改写不了（见上）：落到逐元素转换
                    if not needs_array_conversion(arg_literal.return_type, expected):
                        continue
                self._arg_list[i] = convert_array_argument(arg, expected, self._symbol_table)
        # 已收尾的元组不再收尾（TupleRef.finish二次调用是内部错误）：异步调用在
        # 模板上就已通过set_returns建好返回元组，而"接收者类型待定"的调用
        # （见.ai_changes/0.1/223二.1）在实例化副本上会再跑一遍set_func
        if self._args_tuple is not None and not self._args_tuple._is_finished:
            self._args_tuple.finish()
        if self._returns_tuple is not None and not self._returns_tuple._is_finished:
            self._returns_tuple.finish()

    def set_returns(self, returns: Optional[list[VariableName]], unpack: bool = True) -> bool:
        """设置异步调用的返回值目标（异步调用由调用方分配返回元组）。

        unpack=False用于不需要解包的返回值目标：丢弃用返回值目标
        （见set_discard_returns）的其值无人读取；异步调用的多返回值目标
        （见UnpackExpr.set_returns）由调用方的返回元组直接承载，解包在
        等待之后由restore_text完成（见.ai_changes/0.1/140）。
        """
        if returns is not None and len(returns) == 1 \
                and isinstance(returns[0].type, TupleTypeName) and self._is_async \
                and (len(self._callee_return_types) > 1 or self._is_single_tuple_return_to_convert(returns[0])):
            # 异步多返回值调用的**单目标**形状（`async auto t = two(1);`与显式写出的
            # `async (int32, int32) t = two(1);`）：按整元组目标处理（见
            # _ensure_async_tuple_target与.ai_changes/0.1/241二.8）。原先这个形状报
            # "Too few targets for unpacking"：它在finish阶段由解包分支报出，而
            # 异步语句的`as_async`在FINISH**之后**执行（前端命令顺序为
            # [..., CALL FINISH, CALL AS_ASYNC]，见frontend/global_parser.py的
            # _parse_stmt），finish时_is_async尚未置位、在那儿判不出来，故由这一步
            # （渲染期、标志已置位）补同一判据。
            return self._ensure_async_tuple_target(returns[0])
        if returns is not None and self._returns_list == returns:
            # 幂等：已设置相同的返回值目标，避免重复创建临时元组变量
            return True
        self._returns_list = returns
        self._returns_tuple = TupleRef(self._src_info, self._symbol_table)
        for ret in self._returns_list:
            self._returns_tuple.add_value(VariableRef(self._src_info, self._symbol_table, ret))
        # 异步调用的返回元组按被调函数声明的返回类型构造，与被调函数的$async
        # 包装一致（见_async_ret_types与.ai_changes/0.1/145）
        self._returns_tuple.finish(self._async_ret_types() if self._is_async else None)
        if len(returns) > 1 and unpack and not self._is_async:
            # 异步调用的解包经由返回元组在等待之后完成，不在此处创建解包表达式
            # （UnpackExpr.front_text会取本调用的front_text，二者互相引用，
            # 见.ai_changes/0.1/140）
            self._unpack_expr = UnpackExpr(self._src_info, self._symbol_table, self)
            self._unpack_expr.set_returns(returns)
        return True

    def _is_single_tuple_return_to_convert(self, target: VariableName) -> bool:
        """判断单目标整元组形状是否走"单返回值本身是元组、需逐成员转换"的路径。

        见.ai_changes/0.1/256二.2(a)：`f() -> ((double, double) p)`这类**只返回一个
        值、该值是元组**的调用，以更窄/更宽的元组目标接收时（
        `async (int32, int32) d = f();`）同样需要把转换推迟到等待点。目标类型
        与被调方声明类型一致时不走本路径（既有单返回值取回路径产物不变）。
        """
        if len(self._callee_return_types) != 1:
            return False
        declared: TypeName = self._callee_return_types[0]
        return isinstance(declared, TupleTypeName) \
            and needs_tuple_conversion(declared, target.type)

    def _ensure_async_tuple_target(self, target: VariableName) -> bool:
        """为异步调用"单目标整元组"形状建立返回元组（见.ai_changes/0.1/241二.8）。

        `async auto t = two();`（two返回两个值）、显式写出的
        `async (int32, string) t = two();`，以及只返回一个元组值的
        `f() -> ((double, double) p)` 配 `async (int32, int32) d = f();`
        （见.ai_changes/0.1/256二.2(a)）：目标是一个**元组变量**。同步版本已支持
        （见statement._is_multi_return_value_assign：调用按值构造元组、由调用点
        整体赋值给目标），异步侧沿用同一语义——异步调用的返回元组本就由调用方
        分配、被调方的$async包装按成员逐个写入，故这里把返回元组的成员改为
        **按声明返回类型建立的槽位**（与_ensure_tuple_value/set_discard_returns
        同一手法，槽位置零、无人读取其初值：成员会被工作线程覆盖），等待之后由
        restore_text把整个返回元组（或它在单返回值形状下的唯一成员）取给目标。

        目标类型可能与声明返回类型不同（`async (int32, int32) d =
        pairFirst(...)`，pairFirst返回double）：逐成员转换同样推迟到等待点，
        由restore_text完成（见_async_tuple_target_restore_text与.ai_changes/0.1/
        256二.2(a)）——改前转换表达式包着异步调用，转换在声明处立即等待，
        任务异常逃出了包围首次使用的try。

        改前该形状报"Too few targets for unpacking"（见.ai_changes/0.1/226二.1的
        答复"异步多返回值调用的单目标形状另行设计"）。

        :param target: 唯一的目标变量（其类型是元组类型）。
        :return: 恒为True（与set_returns的返回约定一致）。
        """
        if self._async_tuple_target is not None and self._async_tuple_slots is not None \
                and self._async_tuple_target.name == target.name:
            # 幂等：head_text与restore_listeners可能各调用一次set_returns。
            # 按C名比较而不是身份：泛型实例化副本上的目标变量与模板那份是不同
            # 对象（名字相同），身份比较会让实例重建返回元组、临时量名与模板
            # 渲染出的取回文本对不上（见.ai_changes/0.1/256五·N）
            return True
        slots: list[LocalVariableName] = []
        for ret_type in self._callee_return_types:
            slot: LocalVariableName = LocalVariableName(
                self._src_info, self._symbol_table.get_counter(), ret_type)
            slots.append(slot)
            # 返回元组的成员先被元组填充代码读入（`$$_ret->$i = $$_slot;`），
            # 故显式给初值（对象为NULL、其余为0），避免读未初始化的栈值；
            # 声明由head_text输出（_value_ret_slot_decls与丢弃槽位同一手法）。
            # 类型尚未实例化（泛型函数体里的`async (T, T) t = ...`）时跳过：
            # c_calling_name对泛型占位符报"Generic argument is not instantiated"，
            # 而模板渲染只用于收集类型；实例化副本会重建槽位与声明
            # （见CallOp.instantiation与.ai_changes/0.1/256五·N）
            if type_is_fully_concrete(ret_type):
                zero: str = "NULL" if slot.is_object else "0"
                self._value_ret_slot_decls.append(
                    f"{slot.type_name_pair_calling} = {zero};")
        self._async_tuple_target = target
        self._async_tuple_slots = slots
        # 单返回值本身是元组时，目标值取返回元组的唯一成员
        # （`f() -> ((T, U) p)`的返回元组是含一个元组成员的一元组）
        self._async_tuple_source_is_member = \
            len(self._callee_return_types) == 1 and \
            isinstance(self._callee_return_types[0], TupleTypeName)
        # 返回元组按这些槽位构造（unpack=False：成员不逐个解包，整体取给目标）
        self.set_returns(slots, unpack=False)
        return True

    def _make_tuple_convert(self, source_text: str, source_type: TypeName,
                            target_type: TupleTypeName) -> TupleConvertExpr:
        """建立一个按目标元组成员类型转换的表达式（见.ai_changes/0.1/256二.2）。

        源值以文本（返回元组本身或它的成员）给出：构造一个指向该文本的
        全局变量引用作为转换源，TupleConvertExpr的转换计划与分配代码与同步
        路径完全一致（浮点->整型检查助手、对象成员计数、子元组递归）。
        """
        source_var: GlobalVariableName = GlobalVariableName(
            self._src_info, [], source_text, source_type)
        return TupleConvertExpr(
            self._src_info, self._symbol_table,
            VariableRef(self._src_info, self._symbol_table, source_var), target_type)

    def _async_tuple_convert_expr(self) -> Optional[TupleConvertExpr]:
        """获取（或建立）整元组目标在等待点的逐成员转换表达式（可无）。

        源值：多返回值调用取整个返回元组；单返回值本身是元组时取它的唯一成员
        （见_async_tuple_source_is_member）。返回值类型与目标类型一致时返回None
        （取回按指针直接赋值，产物与原先逐字节相同）。
        """
        target: Optional[VariableName] = self._async_tuple_target
        returns: Optional[TupleRef] = self._returns_tuple
        if target is None or returns is None:
            return None
        if self._async_tuple_source_is_member:
            if len(self._callee_return_types) != 1:
                return None
            source_type: TypeName = self._callee_return_types[0]
            source_text: str = f"{returns.text}->$0"
        else:
            source_type = returns.return_type
            source_text = returns.text
        if not isinstance(source_type, TupleTypeName) or \
                not isinstance(target.type, TupleTypeName) or \
                not needs_tuple_conversion(source_type, target.type):
            return None
        if not type_is_fully_concrete(source_type) or not type_is_fully_concrete(target.type):
            # 泛型函数体模板上渲染时类型还是占位符：转换表达式的构造会因
            # 成员类型不可转换而报错；转换在实例化副本上重建（见
            # CallOp.instantiation与.ai_changes/0.1/256五·N）
            return None
        key: str = target.type.c_calling_name
        cached = self._async_tuple_convert
        if cached is not None and cached[0] == key:
            return cached[1]
        convert: TupleConvertExpr = self._make_tuple_convert(
            source_text, source_type, target.type)
        self._async_tuple_convert = (key, convert)
        return convert

    def _async_tuple_target_restore_text(self, target: VariableName) -> str:
        """生成单目标整元组形状在等待之后把返回元组取给目标的C文本。

        与成员逐个取回同一写法：以返回元组指针为守卫（多个等待点共用同一段
        文本，前一个点已把它置空，见CallOp.restore_text的说明），取给目标时
        计一次数、由deferred_release_text归还返回元组那一份（净额与同步路径
        的整体赋值一致）；目标槽位的旧值同时归还（同.ai_changes/0.1/235五.5）。

        目标类型与声明返回类型不同时（`async (int32, int32) d =
        pairFirst(...)`，pairFirst返回double），逐成员转换在这里、即**等待点**
        执行（见.ai_changes/0.1/256二.2(a)）：改前转换表达式包着异步调用，转换
        在声明处立即等待，任务异常逃出了包围首次使用的try。转换失败（浮点->
        整型检查助手上报）时不写回目标、转换临时元组就地归还；任务失败但转换
        没新增异常时照常取回部分返回值（与多目标/auto形状一致，见256二.2(b)）。

        单返回值本身是元组时（`f() -> ((double, double) p)`），目标值取返回
        元组的唯一成员；取回成功后该成员的持有转移给目标，故在此归还返回元组
        对该成员的那一份（成员置空，返回元组的析构不再归还它）。
        """
        returns_text: str = self._returns_tuple.text
        deref: str = "*" if target.is_return else ""
        name: str = deref + target.name
        convert: Optional[TupleConvertExpr] = self._async_tuple_convert_expr()
        lines: list[str] = [f"if ({returns_text}) {{"]
        if convert is None:
            # 目标旧值**不在这里归还**：赋值语句的success_listeners在等待点
            # 之后按"槽位已不再指向旧值"统一归还（见AssignStmt._old_slot_texts
            # 与.ai_changes/0.1/253；声明语句的目标是刚声明的零值，没有旧值）。
            # 原先此处也归还一次，两次归还使旧元组在第一次递减后即析构、
            # 第二次在已释放内存上再读引用计数（探针scratch_M256/probes/
            # tuple_refcount：预填整元组目标被异步整元组赋值替换时的UAF读取）
            # 目标类型可能与返回元组的类型不同（如以更宽的元组类型接收）：
            # 与DeclStmt/AssignStmt的整体赋值同一手法（见implicit_cast_text）
            cast: str = implicit_cast_prefix(self._returns_tuple.return_type, target.type)
            lines.append(f"\t{name} = {cast}{returns_text};")
            lines.append("\t" + retain_text(name))
            lines.append("}")
            return "\n".join(lines)
        # 逐成员转换（延迟到等待点，见上）
        if self._async_tuple_conv_guard is None:
            self._async_tuple_conv_guard = (
                "$$_tupCvtExc$" + str(self._symbol_table.get_counter()),
                "$$_tupCvtLexc$" + str(self._symbol_table.get_counter()))
        exc_name, lexc_name = self._async_tuple_conv_guard
        head_text: str = convert.head_text or ""
        for line in head_text.split("\n"):
            if line.strip() != "":
                lines.append("\t" + line)
        # 快照取在转换**之前**：任务自身的异常已在等待时取回、此时就在缓存里，
        # 判空会连"任务失败但转换成功"的照常写回一并跳过（256二.2(b)）。
        # 与快照比较则只拦转换自身新增的异常（浮点->整型失败不写回退值）。
        lines.append(f"\t{EXCEPTION_T} *{exc_name} = $$exc;")
        lines.append(f"\t{EXCEPTION_T} *{lexc_name} = listener->exception;")
        front_text: str = convert.front_text or ""
        for line in front_text.split("\n"):
            if line.strip() != "":
                lines.append("\t" + line)
        lines.append(f"\tif ($$exc == {exc_name} && listener->exception == {lexc_name}) {{")
        # 目标旧值同样交由success_listeners统一归还（见上，避免二次归还）
        # 转换结果是新分配的元组（引用计数1）且无其它持有者：目标直接接手，
        # 不再retain（与TupleConvertExpr.transfers_ownership同一口径）
        lines.append(f"\t\t{name} = {convert.text};")
        if self._async_tuple_source_is_member and len(self._callee_return_types) == 1:
            # 单返回值本身是元组：返回元组对其成员的那一份持有转移给目标
            source_var: LocalVariableName = LocalVariableName(
                self._src_info, f"{returns_text}->$0", self._callee_return_types[0])
            source_release: str = source_var.free_text
            if source_release.strip() != "":
                lines.extend("\t\t" + line for line in source_release.split("\n"))
        lines.append("\t} else {")
        convert_var: LocalVariableName = LocalVariableName(
            self._src_info, convert.text, target.type)
        convert_free: str = convert_var.free_text
        if convert_free.strip() != "":
            lines.append(f"\t\tif ({convert.text}) {{ {convert_free} }}")
        lines.append("\t}")
        lines.append("}")
        return "\n".join(lines)

    def substitute(self, expr: dict[VariableName, "Expression"],
                   memo: Optional[dict[int, "Expression"]] = None) -> "Expression":
        memo, cached = _substitute_enter(memo, self)
        if cached is not None:
            return cached
        result = copy(self)
        memo[id(self)] = result
        result._func_expr = result._func_expr.substitute(expr, memo)
        result._arg_list = list(map(lambda x: x.substitute(expr, memo), result._arg_list))
        result._kwarg_dict = dict(map(lambda x: (x[0], x[1].substitute(expr, memo)), result._kwarg_dict.items()))
        result._args_tuple = result._args_tuple.substitute(expr, memo) if result._args_tuple is not None else None
        result._returns_tuple = result._returns_tuple.substitute(expr, memo) if result._returns_tuple is not None else None
        # 整元组目标的延迟转换缓存引用了返回元组文本，替换后不能沿用
        # （见.ai_changes/0.1/256二.2）
        result._async_tuple_convert = None
        result._async_tuple_conv_guard = None
        if result._func_expr is not self._func_expr:
            # 被调方被替换为副本：副本沿用的_parent_item仍是**替换前的**调用，
            # "本调用 ↔ 本调用的被调方"的互指因此断裂——AttrOp按它判定被调方
            # 身份（见is_callee与_method_value），断裂后正常的方法调用会被误判
            # 成"方法当值用"，实参类型也不再从本调用取（见.ai_changes/0.1/116）。
            # 把副本重新绑到本副本调用上，恢复互指
            result._func_expr.bind_parent(result)
        return result

    @property
    def tail_recursive_mark(self) -> Optional[str]:
        return None

    @property
    def text(self) -> str:
        self._check_abstract_instantiation()
        return_types: TypeName = self.return_type
        if not isinstance(return_types, TupleTypeName):
            if len(self._returns_list) == 0:
                return "NULL"
            return self._returns_list[0].name
        if len(return_types.types) == 0:
            # 空元组返回类型有两种来源（见第267轮与.ai_changes/0.1/267五·H1）：
            #   ① 被调方声明了**零个**返回值（void调用）——没有值可读，给NULL；
            #   ② 被调方声明了**一个**返回值、其类型是`()`（如
            #      `fn make::<T>() -> (T r)`实例化成`make::<()>()`）——这是一个
            #      真实的返回槽，text要像其它单返回值调用一样给出槽位名。
            # 两者在类型上都表现为空元组（return_type把单个返回项直接摊平，
            # 见本类的return_type），只能按**声明的返回值个数**区分。改前一律
            # 给NULL：`make::<()>(()) == ()`因而恒为false（值为NULL、丢了返回槽
            # 里的值；探针agAdv267/l18_generic_empty_eq_literal）。
            if self.declared_return_count == 0:
                return "NULL"
            if not self._returns_list:
                # 值位置却没有承载槽位（理论上不出现）：保持原来的NULL
                return "NULL"
        if not self._is_async:
            # 同步调用的返回值经指针**直接写入返回值目标**（见front_text与
            # _ret_slot_text），不分配返回元组（返回元组只由异步调用分配，见
            # _returns_tuple的说明）：此时调用的值就是承载它的返回值目标本身。
            # 返回类型是元组时（如`f() -> ((int32, int32) r)`，单个返回值其类型
            # 为元组）原先返回返回元组的临时变量名，而该临时变量在同步调用下
            # 从不声明、也从不填充——调用作为子表达式时（如作实参
            # `pairSum32(makePair32())`）生成的C里出现未声明的`$$_N`
            # （见.ai_changes/0.1/211一；同一形状在生成C处表现为
            # `error: use of undeclared identifier '$$_N'`）。
            # 与上面的非元组分支取同一写法：目标变量即调用的值，返回值槽位在
            # C层为指针形参，读取时解引用（见VariableRef.text）。
            if len(self._returns_list) == 1:
                target: VariableName = self._returns_list[0]
                return f"(*{target.name})" if target.is_return else target.name
            # 多返回值调用出现在值位置：没有承载整体元组的变量（返回值目标由
            # 调用语句设置，此类调用在_lazy_ret处只有一个元组类型的目标），
            # 保持原文本，由其它检查报出而不是在此凭空造一个名字
            return self._returns_tuple.text
        if self._unpack_expr is None:
            # 丢弃用返回值目标（多返回值）：无人解包，返回元组自身即承载
            return self._returns_tuple.text
        return self._unpack_expr.text

    @property
    def used_variables(self) -> set[VariableName]:
        """获取本调用读取的变量（含关键字实参，见.ai_changes/0.1/199二.8）。

        关键字实参原先不计入：函数值调用的关键字实参所引用的变量因而被判定为
        "此后不再使用"，其释放语句被插到该调用之前——实参是被持有的对象时
        （如数组）调用读到的是已释放的内存（实测形参为int32[]、以关键字传数组
        时崩溃；基本类型的实参不释放，故此前未暴露）。
        """
        result = set.union(
            *map(lambda x: x.used_variables, self._arg_list),
            *map(lambda x: x[1].used_variables, self._kwarg_dict.items()),
            self._func_expr.used_variables if self._func_expr is not None else set()
        )
        return result

    @property
    def _null_receiver_method_name(self) -> str:
        """获取空接收者报文里的"方法名"（见_wrap_null_receiver_check）。

        nullReceiverError按`'%s.%s'`（类名.方法名）拼报文，而_callee_display_name
        给的是`<类的用户写法>.<裸方法名>`（如`Array::<int32>.length`、原生方法的
        `string._objectToString`）——直接传入会得到重复的类名（泛型实例上更是把
        整个替换后的类型写两遍，实测`cannot call
        'viola.util.array.Array::<int32>.viola.util.array.Array::<int32>.length'`，
        见.ai_changes/0.1/238五）。此处取**裸方法名**：已解析到方法时用其bare_name，
        否则取显示名的最后一段（手册记录的报文形如`Box.get`）。

        例外：`toString()`解析到的是string类上的默认转换函数`_objectToString`
        （见_find_to_string_method），用户在调用点写的是`toString`——按221二.8
        "内部名应当全部改为源码名"的口径，报文里写作`toString`（239轮随零值
        slice的方法调用一起暴露：`z.toString()`改前打印`(object@0)`、改后
        报`slice._objectToString`；同样适用于空对象，`Box.toString()`原先也报
        `Box._objectToString`）。
        """
        if self._method is not None:
            if self._method.bare_name == "_objectToString" and self._method.cls is StringTypeName:
                return "toString"
            return self._method.bare_name
        return self._callee_display_name.rsplit(".", 1)[-1]

    @property
    def _callee_display_name(self) -> str:
        """获取被调函数在错误信息中的名字（不可得时用占位说法）。

        名字按用户视角的源码写法给出（见symbol.display_function_name与开发疑问
        记录221二.8"内部名应当全部改为源码名"）：函数声明的raw_name带重载序号
        （如myFunc$_0），显式C名的原生函数（`= cpart sq "<C名>"`）的source_name
        更是C名（如`viola$io$print$print`，用户写的是`print`）；方法给出
        `<类的用户写法>.<裸方法名>`（如`Pair::<int>.repeat`）。
        """
        if isinstance(self._func, FunctionName):
            target: FunctionName = self._method if self._method is not None else self._func
            return symbol_module.display_function_name(target, self._symbol_table)
        return "the call"

    def validate(self) -> None:
        """校验调用的实参类型（见.ai_changes/0.1/196二.3）。

        调用点原先不校验实参类型：把整数传给string形参等写法会编译通过，在运行
        期把整数当作对象指针解引用（实测0xC0000005）。此处按被调函数的形参类型
        逐个检查实参，允许的隐式转换与赋值处一致（见TypeName.convertible_to）：
        基本数据类型之间同C语言的隐式转换、子类转父类、同源泛型实例之间协变
        （wrapper/unsafe泛型不变）。

        形参表与实参个数不符时不在此报错（由其他检查给出更明确的说法）；
        形参类型缺失（被调函数不可解析）时也不检查。

        实参自身的校验在本方法开头：调用作为别的调用/表达式的实参时（如
        id(f(s))中的f(s)），本方法此前只按被调函数的形参类型看待它（看的是
        它的返回类型），内层实参因而无人校验，类型不符的实参一路生成到C
        （见.ai_changes/0.1/207五.2）。

        被调表达式（_func_expr）的校验紧随其后：函数值调用（getFn()(1)）的
        被调表达式与实参一样带有子表达式，同样需要校验。方法调用时它是
        AttrOp，AttrOp.validate把"属性名是方法"一律当作属性式访问报错（该方法
        只用于非调用的属性访问），故改为校验它的接收者——实例调用的接收者已
        并入实参表（见set_func），静态方法经对象调用（如mk(1).s(2)）的没有，
        正是在此补上。
        """
        for arg in [*self._arg_list, *self._kwarg_dict.values()]:
            if arg is not None:
                arg.validate()
        if isinstance(self._func_expr, AttrOp):
            receiver: Expression = self._func_expr.caller
            # 类型引用作接收者（`Box(...)`的构造调用、`Box.staticFn()`）不校验：
            # 类名在那里是类型位置而不是值（见TypeRef.validate与ClassRef.validate）
            if not any(arg is receiver for arg in self._arg_list) and \
                    not isinstance(receiver, TypeRef):
                receiver.validate()
        elif self._func_expr is not None:
            self._func_expr.validate()
        self._check_arg_types()

    def _check_arg_types(self) -> None:
        """按被调函数的形参类型逐一检查实参的可转换性（见.ai_changes/0.1/196二.3）。

        被validate调用（模板上的检查）与instantiation调用（实例上的复查）：语句树
        只在模板上校验一次，实例只是它的副本，模板上无从判定的检查（类型仍含泛型
        参数）必须在实例化副本上重做一次（见.ai_changes/0.1/222二.1）。
        """
        declared: list[TypeName] = self._callee_arg_types
        if len(declared) == 0 or len(declared) != len(self._arg_list):
            return
        # 关键字实参已按形参名折入位置实参（见set_func），报错时给出形参名
        # 比位置序号更易定位（见.ai_changes/0.1/197一.6）
        arg_names: list[str] = list(self._func.arg_names) \
            if isinstance(self._func, FunctionName) and len(self._func.arg_names) == len(declared) else []
        for index, (arg, target) in enumerate(zip(self._arg_list, declared)):
            if arg is None:
                continue
            actual: Optional[TypeName] = arg.return_type
            if actual is None:
                continue
            if not type_is_fully_concrete(target) or not type_is_fully_concrete(actual):
                # 形参或实参的类型仍含泛型参数（模板体尚未实例化：泛型函数体内
                # `inner::<T>(0)`的形参类型是占位符T）：此时的可转换性无从判定——
                # "实参→形参"方向对任何具体实参都返回False（见BaseTypeName.
                # convertible_to与GenericArgument.convertible_to），原样检查会把
                # 正确的调用误报成`int32 cannot be converted to T.`。留待实例化后
                # 按具体类型重查（见instantiation，.ai_changes/0.1/222二.1）
                continue
            if not actual.convertible_to(target, self._symbol_table.symbols):
                where: str = f"Argument {index + 1}" if len(arg_names) == 0 else \
                    f"Argument {index + 1} ({arg_names[index]})"
                # 类型名按用户视角的源码写法给出（见symbol.display_type_name与
                # .ai_changes/0.1/217二.9）：原先取source_name，内置类型显示成
                # viola.lang.int32、函数类型显示成(viola.lang.string) -> (...)
                raise CompilerException(
                    f"{where} of {self._callee_display_name}: "
                    f"{symbol_module.display_type_name(actual, self._symbol_table)} cannot be converted to "
                    f"{symbol_module.display_type_name(target, self._symbol_table)}.",
                    self._src_info)


def function_value_display_name(func_expr: Expression) -> str:
    """获取函数值调用在TypeError文本里的被调名字（C字符串字面量；不可得时为"NULL"）。

    函数值的C结构体（viola$lang$function$Function）不携带被调函数的**名字**（只有
    argNames/argTypes），运行库因而给不出CPython那样的`f()`（CPython的被调方是
    真正的函数对象，自带__name__，见.ai_changes/0.1/229二.1的答复）。调用点能给出的是
    被调表达式的**源码写法**：函数值通常写作变量（`fa(v = 1)`）或属性读取
    （`this.fn(v = 1)`）。取不到名字的表达式（下标、调用结果等）返回"NULL"，
    运行库以占位说法给出`<function value>`。
    """
    if isinstance(func_expr, VariableRef):
        return c_string_literal(func_expr.source_name)
    if isinstance(func_expr, AttrOp):
        name: Optional[str] = func_expr.attribute_name
        return "NULL" if name is None else c_string_literal(name)
    return "NULL"


class ClosureCallArgs(Expression):
    """按参数名传参的函数调用实参打包（0.1起）。

    为Function结构体（闭包/函数值）调用打包参数元组：
    位置实参填入前部槽位，关键字实参在运行时按Function.argNames
    逐槽匹配填入对应槽位（线性查找，不依赖哈希表）。
    槽位初值为NULL（对象/指针）或0（值类型）；with_capture为True时
    把Function.capture作为元组末尾元素（async调用约定）。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, func_expr: Expression,
                 arg_types: list[TypeName], positional: list[Expression],
                 kwargs: list[tuple[str, Expression]], with_capture: bool) -> None:
        super().__init__(src_info, symbol_table)
        self._func_expr: Expression = func_expr
        self._positional: list[Expression] = positional
        self._kwargs: list[tuple[str, Expression]] = kwargs
        self._with_capture: bool = with_capture
        if with_capture:
            arg_types = arg_types + [VOID_PTR]
        self._type: TupleTypeName = TupleTypeName(src_info, arg_types)
        self._temp_var: LocalVariableName = LocalVariableName(src_info, symbol_table.get_counter(), self._type)
        # 每个关键字实参一个名称字符串临时变量（见front_text）。名字在**建立时**
        # 一次取定（不随渲染次数变化）：声明在head_decl、赋值在front_text、释放在
        # release_text，三处必须引用同一批名字；若按渲染现场取名（改前是在
        # front_text里当场声明），三处就对不上——而且front_text每次渲染都会
        # 取新名并追加到本列表，释放文本会引用到从未输出的名字（生成的C无法编译）。
        # 关键字实参的个数在建立后不变（set_args只换表达式、不增删），故此处
        # 一次取定是安全的。
        self._name_temps: list[str] = [symbol_table.get_counter() for _ in kwargs]
        # 实参值的C文本（表达式id → 文本）：由调用方在物化后登记
        # （见set_arg_texts与.ai_changes/0.1/246二.2）；空表即全部按原表达式渲染
        self._arg_texts: dict[int, str] = {}

    def as_async(self) -> "Expression":
        return self

    def set_args(self, positional: list[Expression],
                 kwargs: list[tuple[str, Expression]]) -> None:
        """把打包的实参同步为调用方当前的实参。

        元组建立得比正文渲染早时（见CallOp._release_closure_args），持有的实参
        还是优化与常量替换之前的表达式，由调用方在渲染时同步
        （见CallOp._ensure_closure_args）。
        """
        self._positional = positional
        self._kwargs = kwargs

    def set_func_expr(self, func_expr: Expression) -> None:
        """把被调表达式同步为调用方当前的被调表达式。

        与set_args同理：被调表达式也会在元组建立之后被换掉——优化期的常量替换
        （BlockStmt.optimize → stmt.substitute → CallOp.substitute，如`fns[0]`
        被降级成`$array$__getitem__`调用）会把CallOp._func_expr换成新对象，本
        对象持有的那一份仍是旧的。本对象的front_text用它渲染捕获环境
        （`元组->$n = <被调表达式>->$capture`）与关键字实参的argNames/argTypes，
        不同步则这两个地方读到旧对象（旧对象文本退化，见CallOp.text的占位分支，
        实测生成`NULL->$capture`而无法编译，见.ai_changes/0.1/222新缺陷）。
        """
        self._func_expr = func_expr

    def set_arg_texts(self, texts: dict[int, str]) -> None:
        """登记实参值的C文本（表达式身份 → 文本，见.ai_changes/0.1/246二.2）。

        调用方（CallOp.front_text）先把实参按书写顺序物化到临时量，再把
        "表达式id → 临时量名"交来；打包只引用临时量，实参的值因此按书写顺序
        读取，而不是打包循环的顺序。未登记的实参（常量等不物化者）按原表达式
        渲染（见_value_text）。
        """
        self._arg_texts = dict(texts)

    def _value_text(self, value: Expression) -> str:
        """获取一个实参值的C文本：已物化时是临时量名（见set_arg_texts）。"""
        return self._arg_texts.get(id(value), value.text)

    def as_inline(self, inline_mapping: dict[str, str]) -> "Expression":
        return self

    def check_tail_recursive(self, func_name: str) -> "Expression":
        return self

    @property
    def global_init_text(self) -> Optional[str]:
        return None

    @property
    def head_decl(self) -> str:
        """仅获取实参元组临时变量的声明（实参自身的头代码由调用方收集）。

        关键字名临时变量（见_name_temps）一并在此声明：它们在front_text里被赋值，
        与元组一样是**函数作用域**的临时量，故声明必须先于任何赋值出现；初值NULL
        使释放文本的输出与"是否真的走到过赋值"无关（见release_text）。
        """
        decls: list[str] = [self._temp_var.declaration_text]
        decls.extend(f"viola$lang$string *{name} = NULL;" for name in self._name_temps)
        return "\n".join(decls)

    @property
    def head_text(self) -> Optional[str]:
        # 实参自身的头代码不在此处收集：调用方（CallOp.head_text）已按_arg_list/
        # _kwarg_dict收集过（本对象的_positional/_kwargs即来自二者），两处都收集
        # 会重复声明实参中的临时变量（见front_text的同类说明）
        return self.head_decl

    @property
    def front_text(self) -> Optional[str]:
        # 实参自身的前代码同样不在此处收集：调用方（CallOp.front_text）已按
        # _arg_list/_kwarg_dict收集过。两处都收集会把同一段前代码输出两次——
        # head_text先于front_text被访问时会先建立本对象（见CallOp.head_text），
        # 此后front_text便不再为None（见CallOp.front_text）：实参中的调用被执行
        # 两次，调用保护（见.ai_changes/0.1/200二.5）下则是同一个$$exc_before变量
        # 重复声明，生成的C无法编译。调用方持有的实参还经过优化与常量替换，
        # 此处持有的可能已不是最新表达式，故由调用方作唯一的收集处。
        lines: list[str] = []
        lines.append(f"{self._temp_var.name} = ({self._type.c_calling_name})viola$malloc(sizeof({self._type.c_alloc_name}));")
        lines.append(f"{self._temp_var.name}->$refCount = 1;")
        lines.append(f"{self._temp_var.name}->$parent = NULL;")
        # 运行期类型信息（偏移16，见.ai_changes/0.1/216）：元组值指向本元组类型的
        # TupleTypeInfo单例
        lines.append(
            f"{self._temp_var.name}->$$vtable = (viola$lang$ptr)"
            f"{runtime_type_tag_expression(self._type, self._symbol_table)};")
        lines.append(f"{self._temp_var.name}->size = {len(self._type.types)};")
        # 析构函数按元素类型单态化，由分配处写入$del（见.ai_changes/0.1/192）
        lines.append(tuple_del_assign_text(self._temp_var.name, self._type))
        n_args: int = len(self._type.types) - (1 if self._with_capture else 0)
        # 槽位初值：对象/指针为NULL，值类型为0
        for i, t in enumerate(self._type.types):
            default: str = "NULL" if (t.is_object or isinstance(t, FunctionTypeName)) else "0"
            lines.append(f"{self._temp_var.name}->${i} = {default};")
        # 位置实参填入前部槽位。转换口径与普通调用的实参一致（见
        # implicit_cast_text）：浮点->整型的实参走运行期检查助手（见
        # float_int_convert_text与.ai_changes/0.1/232三），类/接口的向上转型补一次
        # 显式C转换（见.ai_changes/0.1/159）——函数值调用的形参类型由Function结构体
        # 的argTypes给出，元组槽位按形参类型声明，值直接写入而不转换在gcc下报
        # `-Wincompatible-pointer-types`（子类实参经异步函数值调用传给基类形参
        # 时必现，见.ai_changes/0.1/243五·3；同步调用点早已补转换，见
        # render_sync_arg_texts）
        for i, e in enumerate(self._positional):
            # 值文本取物化后的临时量（已物化时，见set_arg_texts与.ai_changes/0.1/
            # 246二.2）；未物化的常量仍按原表达式渲染（保留编译期转换折叠）
            lines.append(f"{self._temp_var.name}->${i} = "
                         f"{implicit_cast_value_text(e, self._type.types[i], self._value_text(e))};")
            if type_holds_object(self._type.types[i]):
                # 实参元组持有其对象成员（与元组字面量一致，见.ai_changes/0.1/192；
                # 借用类型的实参不持有，见type_holds_object与.ai_changes/0.1/209一.2f）
                lines.append(retain_text(f"{self._temp_var.name}->${i}"))
        # 捕获环境作为末尾元素
        if self._with_capture:
            lines.append(f"{self._temp_var.name}->${n_args} = {self._func_expr.text}->$capture;")
        # 被调名字（C字符串字面量或"NULL"）：两条TypeError文本以CPython的口径
        # 给出`f() ...`（见function_value_display_name与.ai_changes/0.1/229二.1）
        callee_name: str = function_value_display_name(self._func_expr)
        # 关键字实参：生成名称字符串临时变量，并逐槽匹配填入
        for k, (name, value) in enumerate(self._kwargs):
            # 元组持有其对象成员（见.ai_changes/0.1/192）：填槽处按条件表达式写出，
            # 其retain在下方逐槽补上（与位置实参一致）。
            # 名称临时变量在head_decl里声明（名字一次取定，见_name_temps），
            # 此处只赋值；它由release_text释放（改前只分配不释放，每个关键字名
            # 每次调用泄漏一个堆字符串，见.ai_changes/0.1/229五.16）。
            kname: str = self._name_temps[k]
            # 名称字符串写**源码名**（与argNames表同一口径，见.ai_changes/0.1/
            # 243五·6）：匹配与"unexpected keyword argument 'x'"的报文都用它
            shown_name: str = symbol_module.demangle_c_keyword(name)
            lines.append(f"{kname} = viola$lang$string$fromCharString(\"{shown_name}\");")
            # 与该实参的名字相符的槽位条件（多个槽位同名时全部为真，与位置实参
            # 一致地逐个填入）
            conds: list[str] = []
            for i in range(n_args):
                t: TypeName = self._type.types[i]
                cond: str = f"{i} < {self._func_expr.text}->argNames->size && " \
                            f"viola$lang$string$equals({self._func_expr.text}->argNames->data[{i}], {kname})"
                conds.append(cond)
                element: str = f"{self._temp_var.name}->${i}"
                # 形参类型与实参类型相容的条件（见下_kwarg_type_match_text）；
                # 不相容时不填槽、也不retain（把基本数据类型的值写进对象槽位后
                # 再retain会对非法地址计数），只报告一次类型错误
                matches: Optional[str] = self._kwarg_type_match_text(value, i)
                # 静态类型与形参类型已不相容的关键字实参（如string实参对int形参，
                # 见.ai_changes/0.1/46二.8）：运行期检查必不通过、槽位不会被读，但
                # `(int32)(<字符串指针>)`这样的文本会被C编译器报
                # -Wpointer-to-int-cast（实测zig cc默认开启；改前async_dispatch
                # 家族的"关键字实参类型不符"用例每处调用两槽两条告警）。此时改写
                # 目标类型的零值——与该槽位的初值相同，不引入新语义；实参自身的
                # 求值（调用方收集的前代码）与类型错误上报（下面的!matches分支）
                # 都不受影响
                mismatched: bool = type_is_fully_concrete(t) and \
                    type_is_fully_concrete(value.return_type) and \
                    not value.return_type.convertible_to(t, self._symbol_table.symbols)
                # 浮点->整型的实参在C转换之前先走运行期检查助手（见
                # float_int_convert_text与.ai_changes/0.1/232三；助手已返回目标类型，
                # 外面这层C转换是恒等的，保留它使其余类型的文本与原先逐字相同）
                converted: Optional[str] = None if mismatched else (
                    float_int_convert_text(value, t) if value.is_const
                    else float_int_convert_raw_text(value.return_type, t,
                                                    self._value_text(value),
                                                    value.src_info, value._symbol_table))
                value_text: str = _c_zero_value(t) if mismatched else (
                    f"({t.c_calling_name})({converted})" if converted is not None
                    else f"({t.c_calling_name})({self._value_text(value)})")
                if matches is None:
                    # 命中该名称的槽位才填入（与其后按同一条件retain，
                    # 使计数与填槽一致：元组析构时每个成员只递减一次）
                    lines.append(f"if ({cond}) {{ {element} = {value_text}; }}")
                    if type_holds_object(t):
                        # 实参元组持有其对象成员（见.ai_changes/0.1/192与
                        # type_holds_object）
                        lines.append(f"if ({cond}) {{ {retain_text(element)} }}")
                    continue
                lines.append(f"if ({cond} && {matches}) "
                             f"{{ {element} = {value_text}; }}")
                if type_holds_object(t):
                    lines.append(f"if ({cond} && {matches}) {{ {retain_text(element)} }}")
                # 文本对齐CPython的Argument Clinic口径（`f() argument 'x' must be
                # int, not str`，见.ai_changes/0.1/229二.1）：expected取形参的类型标签
                # （argTypes->data[i]，与上面的运行时检查同一来源）、actual取实参的
                # **静态**类型标签（运行库拿不到"这次实际传了什么"的类型信息，
                # 调用点据实参的静态类型生成常量表达式）。实参名就是关键字名：
                # 走到本分支的前提是cond成立，即该关键字名等于槽位形参名。
                actual_tag: str = runtime_type_tag_expression(value.return_type, self._symbol_table)
                lines.append(f"if ({cond} && !({matches})) {{ "
                             f"{ARGUMENT_TYPE_ERROR_FUNC}({callee_name}, "
                             f"\"{shown_name}\", {actual_tag}, "
                             f"({self._func_expr.text}->argTypes->data[{i}]), listener); }}")
            # 形参名只在运行期由argNames给出，名字不存在的关键字实参原先被静默
            # 丢弃（上面的条件全部不成立），此处报告为可捕获的异常
            # （见.ai_changes/0.1/197一.3）
            # 每个槽位条件自身含`&&`（越界判断与名字比较），与`||`混排时按C的
            # 优先级本来也是"先&&后||"，但混排会被clang报-Wlogical-op-parentheses
            # （"&& within ||"）；逐项加括号把既有的优先级写成显式文本，求值顺序
            # 与短路语义不变（见.ai_changes/0.1/206二.1）
            name_matched: str = " || ".join(f"({cond})" for cond in conds) if len(conds) > 0 else "0"
            lines.append(f"if (!({name_matched})) {{ "
                         f"{KEYWORD_NAME_ERROR_FUNC}({callee_name}, \"{shown_name}\", listener); }}")
        return "\n".join(lines)

    def _kwarg_type_match_text(self, value: Expression, index: int) -> Optional[str]:
        """获取"第index个形参与该关键字实参的类型相容"的C条件表达式。

        形参类型只在运行期可知（函数值的形参类型表argTypes，见.ai_changes/0.1/
        197一.3），故此处生成运行期检查：把实参静态类型的类型信息与形参的类型
        信息交给viola$lang$type$argumentMatches判断。实参或形参的类型无法在
        运行期表示（泛型参数等）时返回None，表示该位置不检查。
        """
        formal_tag: str = runtime_type_tag_expression(self._type.types[index], self._symbol_table)
        if formal_tag == "NULL":
            return None
        arg_tag: str = runtime_type_tag_expression(value.return_type, self._symbol_table)
        func: str = self._func_expr.text
        return (f"{func}->argTypes != NULL && {index} < {func}->argTypes->size && "
                f"{ARGUMENT_MATCHES_FUNC}(NULL, (const {TYPE_INFO_BASE_T} *){arg_tag}, "
                f"(const {TYPE_INFO_BASE_T} *){func}->argTypes->data[{index}])")

    @property
    def inline_mapping(self) -> dict[str, str]:
        return {}

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Expression":
        new_expr: ClosureCallArgs = copy(self)
        new_expr._type = self._type.instantiation(type_args)
        new_expr._positional = list(map(lambda x: x.instantiation(type_args), self._positional))
        new_expr._kwargs = [(n, v.instantiation(type_args)) for n, v in self._kwargs]
        # 临时变量同样要按实例化后的元组类型重建（名字不变）：元组可能在本对象
        # 实例化**之前**就建立（异步调用的释放文本在语句入块时就要取到元组，
        # 见CallOp._release_closure_args），不重建则声明与分配处残留占位类型名
        # （Tuple$U...，与_args_tuple同因，见.ai_changes/0.1/194与221新缺陷）。
        # 名字不变：释放文本、调用处的`$$_call->args = 元组`引用的都是这个名字
        # （见release_text与CallOp.front_text），实例化不改变它。
        new_expr._temp_var = self._temp_var.instantiation(self._temp_var.name, type_args)
        return new_expr

    def optimize(self) -> "Expression":
        self._positional = list(map(lambda x: x.optimize(), self._positional))
        self._kwargs = [(n, v.optimize()) for n, v in self._kwargs]
        return self

    @property
    def outer_text(self) -> Optional[str]:
        result = "\n\n".join(filter(lambda x: x is not None,
                                    [e.outer_text for e in self._positional] +
                                    [v.outer_text for _, v in self._kwargs]))
        return result if result != "" else None

    @property
    def release_text(self) -> Optional[str]:
        """释放实参元组与关键字名临时变量。

        元组按其元素类型单态化（见.ai_changes/0.1/192）：析构函数逐个释放元组持有的
        对象实参后回收结构体，故此处只需按变量释放。

        关键字名临时变量（见_name_temps）也要在此归还：它们由fromCharString分配
        （引用计数为1），原先只分配不释放——每个关键字实参每次调用泄漏一个堆
        字符串（WSL+LSan实测同步成功路径每次调用162B、异步失败路径402B/114B，
        见.ai_changes/0.1/229五.16）。同步调用点原先连实参元组也不释放（异步调用它
        在等待点由deferred_release_text释放），故调用点另需输出本文本，
        见CallOp.front_text的同步关键字调用分支。
        两处释放都自带`if (变量)`与置空，重复输出为空操作（见VariableName.free_text）。
        """
        parts: list[str] = [self._temp_var.free_text]
        # 按变量引用构造释放文本（与CatchStmt._except_release同一手法）而不是直接
        # 拼C名：泛型实例化后临时变量的类型与C名都会变，文本须在输出期按当时类型
        # 渲染（见.ai_changes/0.1/195）
        parts.extend(LocalVariableName(self._src_info, name, StringTypeName).free_text
                     for name in self._name_temps)
        result: str = "\n".join(filter(lambda x: x != "", parts))
        return result if result != "" else None

    @property
    def return_type(self) -> TypeName:
        return self._type

    def substitute(self, expr: dict[VariableName, "Expression"],
                   memo: Optional[dict[int, "Expression"]] = None) -> "Expression":
        return self

    @property
    def tail_recursive_mark(self) -> Optional[str]:
        return None

    @property
    def text(self) -> str:
        return self._temp_var.name

    @property
    def used_variables(self) -> set[VariableName]:
        return set().union(*map(lambda x: x.used_variables, self._positional),
                         *map(lambda x: x[1].used_variables, self._kwargs))

    def validate(self) -> None:
        pass


class TailRecursiveCall(CallOp):
    """尾递归调用表达式。

    将满足尾递归条件的函数调用转换为 goto 循环，避免栈溢出。

    转换语义（见versions_dev_plan_zh.md漏洞修复一节）：
        result = recursive(f(y), g(x));
    转换为（mark位于函数体开头）：
        T1 $new$0 = f(y); T2 $new$1 = g(x);   // 先按原顺序求值全部新参数
        x = $new$0; y = $new$1;               // 再统一赋值给形参
        goto mark;
    确保f(y)与g(x)的执行顺序不变，避免潜在的副作用混乱。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table)
        self._mark_name: Optional[str] = None
        self._decl: Optional[FunctionName] = None
        self._arg_temp_names: list[str] = []
        # 循环回跳的目标文本（见.ai_changes/0.1/209）：try体内的回跳必须先经过
        # finally体，故由语句侧在尾递归检测时改写（见set_tail_jump_text）。
        # None表示默认目标：函数级循环回跳清理标签
        self._tail_jump_text: Optional[str] = None
        # 回跳之前要输出的附加语句（见.ai_changes/0.1/221）：catch子句以尾递归调用
        # 结束时，捕获到的异常必须在这条goto之前归还，否则子句末尾那段释放被
        # 回跳跳过，每轮泄漏一个异常与其message。由语句侧在尾递归检测时设置
        # （见set_pre_jump_stmts与statement.CatchStmt.check_tail_recursive）。
        # 存**语句对象**而非文本：泛型实例化后变量类型与C名都会变，文本须在输出期
        # 按当时的类型渲染（与CatchStmt._except_exit_release同一口径）
        self._pre_jump_stmts: list = []

    @classmethod
    def from_call_op(cls, call_op: CallOp) -> "TailRecursiveCall":
        """从普通 CallOp 转换创建尾递归调用。

        会将参数和返回值信息从原始 CallOp 复制到新 TailRecursiveCall 实例。

        Args:
            call_op: 原始函数调用表达式。

        Returns:
            尾递归调用表达式实例。

        Raises:
            InternalCompilerException: 被调用者既不是VariableRef、也不是已解析到
                具体函数的方法调用（即无法取出本函数的形参表）时抛出。
        """
        result = cls(call_op._src_info, call_op._symbol_table)
        func_expr: Expression = call_op._func_expr
        if not isinstance(func_expr, VariableRef):
            # 方法自递归（见.ai_changes/0.1/211三）：被调方由AttrOp给出（`this.acc(...)`），
            # 接收者已作为首个实参在_arg_list里。回跳循环的形参表必须是被调函数自身的
            # 形参表（含接收者_this，由MethodName.as_function()给出的FunctionName承载，
            # 与C函数形参一一对应），故改用函数名本身作为被调引用，与普通函数自递归
            # 的写法完全一致。此处只做内部不变量检查：check_tail_recursive已保证
            # _func是FunctionName、且其名与本函数相同。
            if not isinstance(call_op._func, FunctionName):
                raise InternalCompilerException("Tail recursive call is not allowed on this expression",
                                                call_op._src_info)
            func_expr = VariableRef(call_op._src_info, call_op._symbol_table, call_op._func)
        # 先补齐实参再设置被调函数：set_func会按已有的实参个数校验形参
        # （缺少无默认值的实参时报错），顺序颠倒会被误判为缺少全部实参
        for arg in call_op._arg_list:
            result.add_arg(arg, None)
        result.set_func(func_expr)
        result.set_returns(call_op._returns_list)
        for name, kwarg in call_op._kwarg_dict.items():
            result.add_arg(kwarg, name)
        return result

    @property
    def head_text(self) -> Optional[str]:
        """获取新参数临时变量的声明。"""
        if self._decl is None:
            return None
        # 按形参顺序为每个参数准备一个临时变量（只生成一次名称）
        arg_types: list[TypeName] = self._decl.arg_types
        if len(self._arg_temp_names) == 0:
            self._arg_temp_names = [self._symbol_table.get_counter() for _ in arg_types]
        decls: list[str] = [
            f"{t.c_calling_name} {name};" for t, name in zip(arg_types, self._arg_temp_names)
        ]
        # 子表达式的头声明（具名实参已被折进_arg_list时只收集一次，见CallOp.head_text）
        children: list[Optional[str]] = [e.head_text for e in self._arg_list] + \
            [v.head_text for v in self._kwarg_dict.values()
             if not any(v is arg for arg in self._arg_list)]
        children_text: str = "\n".join(filter(lambda x: x is not None, children))
        return children_text + "\n" + "\n".join(decls) if children_text != "" else "\n".join(decls)

    @property
    def front_text(self) -> Optional[str]:
        if self._decl is None or len(self._arg_temp_names) == 0:
            return super().front_text
        # 子表达式求值
        children: str = "\n".join(filter(lambda x: x is not None,
                                         [e.front_text for e in self._arg_list] +
                                         [v.front_text for v in self._kwarg_dict.values()
                                          if not any(v is arg for arg in self._arg_list)]))
        lines: list[str] = [children] if children != "" else []
        # 第一步：按原顺序求值全部新参数到临时变量。赋值走与普通调用点同一套
        # 隐式转换（见implicit_cast_text）：类类型补显式C转换、**浮点->整型走
        # 运行期检查助手**。原先这里是裸C赋值，回跳实参里的浮点->整型转换不经
        # 检查（NaN被C的CVTTSD2SI静默变成目标类型下界、越界给未定义值），与
        # 232轮"所有隐式转换点都检查"的口径不符（见233轮探索缺陷·尾递归回跳）。
        # 助手把异常写进listener，由本语句末尾的异常同步（见statement.
        # _exc_sync_text）取进$$exc，回跳前的跳转检查据此进入清理路径。
        arg_types: list[TypeName] = self._decl.arg_types
        conversions: list[str] = []
        for i, arg in enumerate(self._arg_list):
            converted: str = implicit_cast_text(arg, arg_types[i]) \
                if i < len(arg_types) else arg.text
            conversions.append(converted)
            lines.append(f"{self._arg_temp_names[i]} = {converted};")
        for name, kwarg in self._kwarg_dict.items():
            if any(kwarg is arg for arg in self._arg_list):
                # 已按形参名折进_arg_list（见CallOp.set_func）：上面的循环已按
                # 形参顺序赋值过一次，此处重复赋值会让同一实参被求值两次
                continue
            idx: int = self._decl.arg_names.index(name)
            converted = implicit_cast_text(kwarg, arg_types[idx]) \
                if idx < len(arg_types) else kwarg.text
            conversions.append(converted)
            lines.append(f"{self._arg_temp_names[idx]} = {converted};")
        # 第二步：释放旧的对象形参并统一赋值。分三小步，顺序不可颠倒：
        #   ① 先让每个"持有值的对象形参"的临时量**自持一份**（+1）。实参可能只是
        #      借用：形参自身传下来（`acc`原样传回，见functools.filter的filterInner），
        #      或形参指向的对象其份额只被某个表达式临时量持有。若不自持就先释放旧
        #      槽位，旧槽位递减到0会把对象就地析构，而临时量仍指着它——紧接着
        #      "槽位=临时量"写下悬垂指针，其后的retain在已释放内存上做原子自增，
        #      堆被破坏（实测functools.filter崩溃rc=0xC0000374，堆损坏）。
        #   ② 再释放旧槽位。此时本轮引用到的所有对象都已被①保护，递减不会析构
        #      它们（自传递形参X：①的+1抵住②的-1）。
        #   ③ 最后把临时量的份额**转移**给槽位：赋值搬运持有，不再额外retain
        #      （本函数原有的一次retain与①等价，保留会每轮多计一份而泄漏）；临时量
        #      只置空，不释放（份额已经转移走了）。
        # 计数：自传递形参X=retain(+1)、释放旧槽位(-1)、转移(0)，净0；循环内新建
        # 对象=临时量自持(+1)、释放旧值(-1)，份额随赋值落到槽位，净0，随"循环
        # 回跳清理"放掉表达式临时量后槽位仍是唯一持有者（与改动前一致）。
        # "持有值"的判据与入口retain/出口release的形参集合严格一致，且与项目统一
        # 判据相同：借用类型（cpart结构体，如SyncPtr）与unsafe变量不参与引用计数，
        # 函数值（`(T)->(bool)`）参与（见.ai_changes/0.1/209一.2f）。
        # 注意**同一集合的三处必须同时成立**，缺一处即计数不平：
        #   ① 入口：定义处的prologue按该集合retain一次（SqDef._source的
        #      tail_object_params，形参槽位跨轮次自持一份、且必须在循环入口标签之前）；
        #   ② 出口：函数级统一释放按该集合release一次（同处cleanup_vars，
        #      经SqDef._cleanup_variables的`var.is_object`过滤）；
        #   ③ 回跳（本处）：每轮释放旧槽位、转移临时量的份额。
        # 改动前②用的是`var.is_object`（即type_holds_object）、①用的是
        # `arg.type.is_object`（把借用类型也算进来）：两者只对"借用类型形参"不同，
        # 而这种程序在①处就会生成`refcount_inc(&(sp)->$refCount)`而编译不过
        # （借用类型的C结构体没有该成员），故实际上到不了本处；此处按统一判据
        # `arg.is_object`取集合，与②一致（与改动前的**实际生成结果**也一致：
        # 旧代码对借用类型实参既不free——free_text自身返回空串——也不retain）。
        # 若日后要动①的判据，请一并核对这三处（建议definition.py:1313也改用
        # type_holds_object，本会话按约定只改expression.py故未动）。
        holding: list[bool] = [
            arg.is_object and not arg.is_return and not arg.is_unsafe_managed
            for arg in self._decl.args
        ]
        for i, holds in enumerate(holding):
            if holds:
                lines.append(retain_text(self._arg_temp_names[i]))
        for i, arg in enumerate(self._decl.args):
            if holding[i]:
                lines.append(arg.free_text)
            lines.append(f"{arg.name} = {self._arg_temp_names[i]};")
            if holding[i]:
                lines.append(f"{self._arg_temp_names[i]} = NULL;")
        # 第三步：先跳到循环回跳清理（释放本轮声明的对象），再由该处跳回函数体
        # 开头（返回值变量保持旧值，由下次循环赋值）。直接跳回开头会绕过函数级
        # 统一释放，使每轮迭代声明的对象全部泄漏（见.ai_changes/0.1/196第4条c）。
        # 回跳目标可被改写：try体内的回跳要先经过finally体（见.ai_changes/0.1/209）
        # 回跳之前的附加语句紧随其后：它们属于"回跳经过的清理"这一类（catch子句
        # 在回跳前归还捕获到的异常，见set_pre_jump_stmts），故必须位于goto之前、
        # 参数赋值之后（实参可能引用捕获变量，见.ai_changes/0.1/221）
        lines.extend(stmt.text for stmt in self._pre_jump_stmts)
        # 回跳以"本次实参求值没有抛出"为条件（见.ai_changes/0.1/230五.17）：无条件回跳会
        # 跳过语句层紧随本调用输出的异常检查（`if ($$exc) goto <catch或清理标签>;`），
        # 实参求值抛出的异常因而逃出try/catch——实测`try { r = spin(k-1,
        # acc + safeDivide(10, 0)); } catch (...)`的除零异常从catch子句上方逃逸。
        # 异常待处理时不回跳、直接落到那条检查上（没有异常时与原先逐字等价）
        jump: str = self._tail_jump_text if self._tail_jump_text is not None \
            else f"goto {self.tail_recursive_cleanup_mark};"
        # 回跳之前补一次异常同步（见233轮探索缺陷·尾递归回跳）：实参转换里可能出现
        # "非调用形式的上报点"——整数除法/取模与浮点->整型助手的运行库助手
        # （见statement.NON_CALL_RAISE_HELPER_NAMES），它们只把异常写进listener、
        # 语句末尾同步才刷新$$exc；而下面这条`$$exc == NULL`的判断在语句末尾之前
        # 求值，已上报的异常因此被当成"没有异常"照常回跳（实测NaN回跳实参被静默
        # 转成目标类型下界；补上检查助手后若不同步，回跳会带着listener里的异常继续
        # 循环、每轮重复上报，第二条挂成suppressed链）。判据与语句级同步同源：
        # 只有浮点->整型助手时用带开关的版本（关闭检查即整个消失、不增开销）。
        # 子表达式前代码同样要纳入判据（见.ai_changes/0.1/236与agFix236的发现）：
        # 元组/数组字面量实参里的转换助手由实参自己的front_text输出（不在
        # conversions的赋值文本里），不纳入的话回跳检查读到的$$exc仍是NULL、
        # 转换失败后照样回跳（同一缺陷在普通调用点的表现是"被调方仍执行"，
        # 这里表现为"带着listener里的异常继续循环"）。
        helper_texts: str = children + "\n" + "\n".join(conversions)
        # 判据与语句级同步共用（见non_call_report_sync_text）：只有浮点->整型
        # 助手时用带开关的版本（关闭检查即整个消失、不增开销）
        sync_text: str = symbol_module.non_call_report_sync_text(helper_texts)
        if sync_text != "":
            lines.append(sync_text)
        lines.append(f"if ($$exc == NULL) {{ {jump} }}")
        return "\n".join(lines)

    @property
    def _own_arg_temporaries(self) -> tuple[VariableName, ...]:
        """获取本调用**实参位置**上"转交所有权"的临时变量（见.ai_changes/0.1/208、210）。

        基类只对**原生被调方**登记它们（原生被调方只借用实参、不接管所有权，
        见CallOp._own_arg_temporaries）；非原生被调方（Viola源码定义的函数）由
        被调方接管持有，故不登记。尾递归调用是特例：它被编译成循环回跳，被调方
        接管的就是**本函数的形参槽位**，而承载临时量（数组/元组字面量的`$$_n`）
        那一份计数只出现在语句末尾的释放里——回跳的goto正好跳过那条语句，于是
        每轮泄漏一个字面量（实测尾递归+内联数组字面量实参
        `r = loopArr([n, n-1, n-2], n - 1);` 每轮净增约56字节、20000轮净增
        1123812字节；字符串字面量的同一形状见StringLiteral._own_declared_temporaries）。
        登记后该临时量进入语句的临时量释放清单，进而被提升并并入函数级/循环回跳
        清理（见SqDef._source的loop_cleanup_vars），在跳回函数开头之前释放。
        计数：转移后槽位持一份、承载临时量持一份，在此处放掉承载临时量那份，
        槽位仍是唯一持有者（与`$$_681`这类调用结果临时量的既有做法完全一致）。
        释放是幂等的（各释放点都会把变量置空，见_release_variable），故语句末尾
        那条（回跳路径到不了的）释放语句重复执行也无害。
        """
        return tuple(temp for temp in
                     (arg.transferred_temp for arg in self._arg_list + list(self._kwarg_dict.values()))
                     if temp is not None)

    def set_func(self, expr: VariableRef) -> None:
        if not isinstance(expr.var, FunctionName):
            raise InternalCompilerException("Tail recursive call is not allowed on this expression", self._src_info)
        super().set_func(expr)
        self._mark_name = expr.var.name + "$$tailRecursive"
        # noinspection PyTypeChecker
        self._decl = expr.var

    @property
    def tail_recursive_mark(self) -> Optional[str]:
        return self._mark_name + ":"

    @property
    def tail_recursive_cleanup_mark(self) -> str:
        """获取循环回跳清理的标签名（不带冒号）。

        尾递归调用先跳到这里释放本轮声明的对象，再跳回函数体开头的
        tail_recursive_mark（见.ai_changes/0.1/196第4条c）。标签由函数定义处
        （SqDef）以同一规则生成。
        """
        return self._mark_name + TAIL_RECURSIVE_CLEANUP_SUFFIX

    @property
    def tail_jump_text(self) -> Optional[str]:
        """获取循环回跳的目标文本（None表示默认的循环回跳清理标签，见.ai_changes/0.1/209）。"""
        return self._tail_jump_text

    def set_pre_jump_stmts(self, stmts: list) -> None:
        """设置循环回跳之前要输出的语句（见.ai_changes/0.1/221）。

        由语句侧在每次渲染本调用的front_text之前设置（见statement.AssignStmt的
        _inner_text等）：持有这些语句的语句对象可能是泛型模板的副本，其变量在
        实例化后才有具体的C名，故渲染期才据此取值。重复设置为替换（渲染可能发生
        多次）。
        """
        self._pre_jump_stmts = list(stmts)

    def set_tail_jump_text(self, text: Optional[str]) -> None:
        """改写循环回跳的目标文本（try体内的回跳要经过finally体，见.ai_changes/0.1/209）。

        由语句侧在尾递归检测时调用（见TryStmt._redirect_tail_jumps）：try体（含
        catch子句）内的回跳改为"置位该try的$$tail_in_flight标志并跳到该try的
        finally标记"，finally体执行完再据标志继续回跳。
        """
        self._tail_jump_text = text


class BinaryMathOp(BinaryOperator):
    """二元数学/逻辑运算符基类。

    处理运算符重载的核心逻辑：如果操作数类型定义了对应的魔术方法（如 __add__），
    则转换为 CallOp 调用；否则对基本类型直接生成 C 运算符代码。
    支持常量折叠优化（按目标类型语义求值，见_fold）。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, op: Optional[str], left_magic_method: Optional[str],
                 right_magic_method: Optional[str], default_return_type: Optional[TypeName]) -> None:
        super().__init__(src_info, symbol_table)
        self._op: Optional[str] = op
        self._left_magic_method: Optional[str] = left_magic_method
        self._right_magic_method: Optional[str] = right_magic_method
        self._default_return_type: Optional[TypeName] = default_return_type
        self._returns_list: list[VariableName] = []
        self._call_op: Optional[CallOp] = None
        # 操作数的类型里还有泛型占位符，魔术方法的解析推迟到实例化
        # （见_set_call_op与instantiation，.ai_changes/0.1/218二.1）
        self._deferred_magic: bool = False
        # 整数除法的"求值前异常快照"变量名（见_div_needs_exc_guard与
        # .ai_changes/0.1/225五.1的除零缺陷、226二.3的判据放宽）：操作数的求值可能
        # 抛异常时，快照之后新产生的异常使本次除法跳过（结果由清理路径丢弃）
        self._div_snapshot_name: Optional[str] = None

    def as_async(self) -> "Expression":
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        if self._call_op is not None:
            return self._call_op.as_async()
        return self

    def as_inline(self, inline_mapping: dict[str, str]) -> "Expression":
        if self._call_op is not None:
            return self._call_op.as_inline(inline_mapping)
        return super().as_inline(inline_mapping)

    def check_tail_recursive(self, func_name: str) -> "Expression":
        if self._call_op is not None:
            new_expr = copy(self)
            return new_expr._call_op.check_tail_recursive(func_name)
        return self

    @property
    def front_text(self) -> Optional[str]:
        if self._call_op is not None:
            # 魔术方法调用已包含操作数的构造代码，避免重复输出
            return self._call_op.front_text
        front: Optional[str] = super().front_text
        # 异常快照的赋值必须早于两侧操作数的front_text（见_div_needs_exc_guard）
        snapshot: Optional[str] = self._div_exc_snapshot_assign_text()
        return "\n".join([text for text in (snapshot, front) if text is not None])

    @property
    def global_init_text(self) -> Optional[str]:
        return self._call_op.global_init_text if self._call_op is not None else None

    @property
    def head_text(self) -> Optional[str]:
        if self._call_op is not None:
            # 魔术方法调用已包含操作数的头声明，避免重复输出
            return self._call_op.head_text
        head: Optional[str] = super().head_text
        snapshot_decl: Optional[str] = self._div_exc_snapshot_decl_text()
        return "\n".join([text for text in (head, snapshot_decl) if text is not None])

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "BinaryMathOp":
        new_expr = copy(self)
        if self._call_op is not None:
            new_expr._call_op = self._call_op.instantiation(type_args)
        new_expr._expr_list = list(map(lambda expr: expr.instantiation(type_args), self._expr_list))
        if new_expr._deferred_magic:
            # 模板上的操作数类型里有泛型占位符（如`f(x) + other(x)`，other的类型是
            # F），魔术方法的解析推迟到了这里：按实例化后的操作数类型重做一次
            # （见_set_call_op，.ai_changes/0.1/218二.1）
            new_expr._deferred_magic = False
            new_expr._call_op = None
            new_expr._set_call_op()
        return new_expr

    @property
    def is_const(self) -> bool:
        return self._call_op is None and super().is_const

    @property
    def listener_name(self) -> Optional[str]:
        return self._call_op.listener_name if self._call_op is not None else None

    def optimize(self) -> "Expression":
        optimized = super().optimize()
        if self._call_op is not None:
            return optimized._call_op.optimize()
        # 两侧都是空数组字面量树的`==`/`!=`（262.txt二.10的答复"考虑折叠为
        # true"，.ai_changes/0.1/263；嵌套空字面量树的形状比较见.ai_changes/0.1/264
        # 五·D19）：两侧都推断不出元素类型，但值相等语义只取决于形状——同形状
        # 必然相等、不同形状必然不等。折叠避免了生成对未定义C类型
        # `empty$$array`的引用（改前在validate报"element type ... can not be
        # inferred"）。
        if self._op in ("==", "!="):
            operands: list[Optional[Expression]] = list(optimized._expr_list[:2])
            if _both_empty_literal_trees(operands):
                left_shape: Optional[tuple] = _empty_literal_tree_shape(operands[0])
                right_shape: Optional[tuple] = _empty_literal_tree_shape(operands[1])
                equal: bool = left_shape == right_shape
                return BoolLiteral(self._src_info, self._symbol_table,
                                   "true" if equal == (self._op == "==") else "false")
        if all(isinstance(expr, Literal) and expr.value is not None for expr in optimized._expr_list):
            folded: Optional[Literal] = optimized._fold()
            if folded is not None:
                return folded
        return optimized

    def _fold(self) -> Optional[Literal]:
        """把两个字面量操作数按目标类型的C语义折叠（见.ai_changes/0.1/205）。

        调用前须保证两个操作数都是value非None的字面量。折叠按C的通常算术转换
        求出运算类型，在该类型上运算并回绕；结果与运行期（生成的C代码）一致。
        无法表示的结果返回None（不折叠，交由运行期求值）；语义上非法的运算
        （除零、负数移位、整型幂溢出、浮点参与位运算等）抛CompilerException。

        :return: 折叠出的字面量；不折叠时返回None。
        """
        left: Expression = self._expr_list[0]
        right: Expression = self._expr_list[1]
        left_value: int | float = left.value
        right_value: int | float = right.value
        if not isinstance(left_value, (int, float)) or not isinstance(right_value, (int, float)):
            # 非数值字面量（字符串等）：不折叠
            return None
        if self._op in ("&&", "||"):
            # 短路后的结果只取决于两个操作数的真值（两侧都是常量，短路与否同值）
            truth: bool = (bool(left_value) and bool(right_value)) if self._op == "&&" \
                else (bool(left_value) or bool(right_value))
            return BoolLiteral(self._src_info, self._symbol_table, "true" if truth else "false")
        if self._op in ("==", "!=", "<", ">", "<=", ">="):
            return self._fold_compare(str(self._op), left, right)
        if self._op in ("<<", ">>"):
            return self._fold_shift(str(self._op), left, right)
        common: Optional[tuple] = _fold_usual_arith(left.return_type, right.return_type)
        if common is None:
            # 非基本数值类型（ptr等）：不折叠
            return None
        if getattr(self, "_c_func", None) is not None:
            # 以C库函数生成的运算（目前是pow）：按double求值（见PowOp）
            is_float: bool = _fold_float_rank(left.return_type) is not None or \
                _fold_float_rank(right.return_type) is not None
            return self._fold_c_func_call(left, right, is_float)
        own_left: Optional[int | float] = _fold_own_value(left)
        own_right: Optional[int | float] = _fold_own_value(right)
        if own_left is None or own_right is None:
            # 操作数按自身类型取不到可表示的值（如超出float范围的`1e40f`）：不折叠
            return None
        if common[0] == "f":
            return self._fold_float_op(str(self._op), _fold_operand(own_left, common),
                                       _fold_operand(own_right, common), common[1])
        return self._fold_int_op(str(self._op), int(_fold_operand(own_left, common)),
                                 int(_fold_operand(own_right, common)), (common[1], common[2]))

    def _fold_compare(self, kind: str, left: Expression, right: Expression) -> Optional[Literal]:
        """比较运算符的折叠：按公共类型的值比较，结果是bool（见.ai_changes/0.1/205）。"""
        common: Optional[tuple] = _fold_usual_arith(left.return_type, right.return_type)
        if common is None:
            return None
        if common[0] == "f" and common[1] > 2:
            # long double（x86上为80位扩展精度）不能由Python的double表示：不折叠
            # （与_fold_float_op同一口径，见.ai_changes/0.1/221二.3）
            return None
        # 两侧都按公共类型转换后再比较：无符号一边的位宽不小于有符号一边时，
        # C把两侧都转为无符号（如 uint32的4e9 > int32的-1 为真）
        own_left: Optional[int | float] = _fold_own_value(left)
        own_right: Optional[int | float] = _fold_own_value(right)
        if own_left is None or own_right is None:
            return None
        a: int | float = _fold_operand(own_left, common)
        b: int | float = _fold_operand(own_right, common)
        match kind:
            case "==":
                truth: bool = a == b
            case "!=":
                truth = a != b
            case "<":
                truth = a < b
            case ">":
                truth = a > b
            case "<=":
                truth = a <= b
            case _:
                truth = a >= b
        return BoolLiteral(self._src_info, self._symbol_table, "true" if truth else "false")

    def _fold_shift(self, kind: str, left: Expression, right: Expression) -> Optional[Literal]:
        """移位运算的折叠（见.ai_changes/0.1/205、223二.2）。

        C中移位结果以提升后的左操作数类型为准（比int窄的类型提升为int）。原先
        负数移位量与不小于提升后位宽的移位量都在编译期报错；用户答复"按(a)改动"
        （无符号回绕口径）后，按与运行期**同一条规则**折叠：**移位量按提升后
        左操作数的位宽取模**（`count & (bits-1)`，负数按其补码低位、超宽值同理），
        左移在无符号域完成、结果按目标类型回绕（与`+ - *`一致，见_wrapped_shift_text）。
        """
        info: Optional[tuple[int, bool]] = _fold_int_info(left.return_type)
        if info is None:
            raise CompilerException(
                f"Operator {kind} requires an integer operand, but "
                f"{symbol_module.display_type_name(left.return_type, self._symbol_table)} is given.",
                self._src_info)
        info = _fold_promote(info)
        bits: int = info[0]
        count: int | float = right.value
        if not isinstance(count, int):
            raise CompilerException(
                f"Operator {kind} requires an integer shift count, but "
                f"{symbol_module.display_type_name(right.return_type, self._symbol_table)} is given.",
                self._src_info)
        # 移位量取模（Python的%对负数给出非负余数，正是按位宽的补码低位）
        count %= bits
        value: int = _fold_int_value(int(left.value), info)
        shifted: int = (value << count) if kind == "<<" else (value >> count)
        return _fold_int_literal(self._src_info, self._symbol_table,
                                 _fold_int_value(shifted, info), info)

    def _fold_int_op(self, kind: str, a: int, b: int, info: tuple[int, bool]) -> Optional[Literal]:
        """整型二元运算的折叠（向零截断的除法/取模、按位运算，见.ai_changes/0.1/205）。"""
        bits, signed = info
        if kind == "+":
            value: int = a + b
        elif kind == "-":
            value = a - b
        elif kind == "*":
            value = a * b
        elif kind == "/":
            if b == 0:
                # 除零在C中是未定义行为（整数除法会触发异常），编译期直接报错。
                # 原先折叠时由Python抛ZeroDivisionError而使编译器崩溃
                # （见.ai_changes/0.1/205）
                raise CompilerException(
                    f"Division by zero in constant expression: {a} / {b}.", self._src_info)
            if signed and a == -(1 << (bits - 1)) and b == -1:
                # 该类型"最小值/-1"的结果超出类型（C中是UB）。用户答复"按(a)改动"
                # 后按无符号回绕折叠：数学商 2^(N-1) 按二补码截断仍是该最小值
                # （见.ai_changes/0.1/223二.2与_wrapped_div_text；原先在此报错）
                value = a
            else:
                value = _fold_trunc_div(a, b)
        elif kind == "%":
            if b == 0:
                raise CompilerException(
                    f"Modulo by zero in constant expression: {a} % {b}.", self._src_info)
            value = _fold_trunc_mod(a, b)
        elif kind == "&":
            value = a & b
        elif kind == "|":
            value = a | b
        elif kind == "^":
            value = a ^ b
        else:
            return None
        return _fold_int_literal(self._src_info, self._symbol_table,
                                 _fold_int_value(value, info), info)

    def _fold_float_op(self, kind: str, a: float, b: float, rank: int) -> Optional[Literal]:
        """浮点二元运算的折叠（真除法、fmod取模，见.ai_changes/0.1/205）。"""
        if rank > 2:
            # long double（x86上为80位扩展精度）不能由Python的double表示，
            # 折叠会与运行期不一致：不折叠，交由运行期求值
            return None
        if kind == "+":
            value: float = a + b
        elif kind == "-":
            value = a - b
        elif kind == "*":
            value = a * b
        elif kind == "/":
            if b == 0.0:
                # C的浮点除零得到inf或NaN（不是错误）：写不成字面量，交由运行期
                return None
            value = a / b
        elif kind == "%":
            if b == 0.0:
                # C的fmod(x, 0)按定义域错误返回NaN：同上
                return None
            value = math.fmod(a, b)
        else:
            # 位运算/移位不接受浮点操作数：C里同样是编译错误，此处给出带位置的
            # 语言级错误（原先由Python抛TypeError使编译器崩溃，见.ai_changes/0.1/205）
            raise CompilerException(
                f"Operator {kind} is not defined for floating-point operands.", self._src_info)
        value = _fold_round_float(value, rank)
        if math.isinf(value) or math.isnan(value):
            # 溢出到inf/NaN：写不成字面量，交由运行期求值
            return None
        return FloatLiteral(self._src_info, self._symbol_table,
                            _fold_float_literal_text(value, rank))

    def _fold_c_func_call(self, left: Expression, right: Expression, is_float: bool) -> Optional[Literal]:
        """以C库函数生成的运算（pow）的折叠（见.ai_changes/0.1/205）。

        C的pow按double求值并返回double：操作数含浮点时结果即double（float128的
        操作数也会被函数原型转为double），故折叠按double进行；两侧都是整型时，
        结果按值定型（可能超出int32甚至int64，见下）。

        **整数幂不在double上求值**（见.ai_changes/0.1/215）：double只有53位尾数，
        7**20这类结果折叠出的值不再精确（原先得79792266297612000，正确值...201）；
        运行期已改走运行库的整数幂（viola$lang$intPow），折叠与它同一口径。
        """
        if not is_float:
            exact: int = _int_pow_exact(int(left.value), int(right.value))
            if exact > _UINT64_MAX or exact < _INT64_MIN:
                # 原先此处的字面量会被_type_by_value拒绝并抛出"Integer literal out of
                # range"（见.ai_changes/0.1/204五），信息不含表达式与位置（见.ai_changes/0.1/205）。
                # 精确值可能极大（如1000000**999999）：只报位数，不把整个十进制值写进消息。
                raise CompilerException(
                    f"Integer constant expression out of range: {left.text} ** {right.text} "
                    f"(the exact value needs {exact.bit_length()} bits; it does not fit in "
                    "int64/uint64).", self._src_info)
            # 与运行期同一口径（见PowOp.text）：运行库按uint64回绕后把结果收窄为表达式的
            # 静态类型（左操作数类型），故折叠也按该类型回绕——否则精确值比静态类型宽时
            # 折叠结果与运行期不一致（见.ai_changes/0.1/220）。窄类型还要再过一次整型提升：
            # 折叠出的字面量替换的是"静态类型为窄类型的子表达式"，而C里该子表达式在任何
            # 外层运算中都先提升为int，故字面量按提升后的类型（int）写，值与符号才都对。
            info: Optional[tuple[int, bool]] = _fold_int_info(self.return_type)
            if info is not None:
                return _fold_int_literal(self._src_info, self._symbol_table,
                                         _fold_int_value(exact, info), _fold_promote(info))
            return IntegerLiteral(self._src_info, self._symbol_table, str(exact))
        try:
            value: float = math.pow(float(left.value), float(right.value))
        except (OverflowError, ValueError):
            # Python在溢出与定义域错误（如0的负数次幂）时抛异常，而C的pow返回inf/NaN
            value = math.nan
        if math.isnan(value) or math.isinf(value):
            return None
        return FloatLiteral(self._src_info, self._symbol_table,
                            _fold_float_literal_text(value, 2))

    @property
    def release_text(self) -> Optional[str]:
        if self._call_op is not None:
            return self._call_op.release_text
        return None

    def _c_arith_type(self, left_type: TypeName) -> Optional[TypeName]:
        """按C语义求`a op b`的静态类型（见.ai_changes/0.1/221二.4）。

        原先静态类型恒为**左操作数类型**，与C的求值口径不同：C里`int8 + uint32`
        的运算类型是uint32（整型提升+通常算术转换），移位取**提升后的左操作数**。
        静态类型决定方法解析（`.toString()`走哪种渲染）、赋值检查与折叠出的字面量
        类型，静态类型偏窄会让这些地方与运行期/折叠结果不一致（如`(1i8 + 4294967295u32)`
        按int8渲染成-1，而值是4294967296）。

        求值口径与折叠侧_fold_usual_arith/_fold_promote完全一致；非基本数值类型
        （ptr、类、枚举等）返回None，由调用方维持原口径（取左操作数类型）。

        :param left_type: 左操作数的静态类型。由return_type求得后传入（见该处说明）：
            return_type是无缓存的递归属性，本函数与return_type各读一次左操作数的
            类型时，左深链每上升一层重算两遍左子树（见.ai_changes/0.1/222二.7）。
        :return: C语义下的结果类型；无法按C的算术转换定型时返回None。
        """
        right: Expression = self._expr_list[1]
        if right is None:
            return None
        right_type: TypeName = right.return_type
        # 枚举参与算术/位运算时按**基于类型**定型（.ai_changes/0.1/248的探索缺陷）：
        # 枚举在C层就是基于类型，`Color.RED + 100`的C类型是int32。改前
        # `_fold_usual_arith`对EnumName返回None、兜底取左操作数类型，于是
        # 枚举在左侧时结果仍是Color——`Color forged = Color.RED + 100;`能编过
        # （100不是Color），`f(Color.RED + 1)`选Color重载、`f(1 + Color.RED)`
        # 选int32重载，左右不对称。**两侧是同一个枚举**时保留枚举类型（手册
        # "相同枚举之间的运算不受影响"：位标志`Flags.A | Flags.B`的常见写法）。
        if isinstance(left_type, EnumName) and isinstance(right_type, EnumName) \
                and left_type.name == right_type.name:
            return left_type
        left_type = symbol_module.enum_normalized_type(left_type)
        right_type = symbol_module.enum_normalized_type(right_type)
        if self._op in ("<<", ">>"):
            # 移位：结果类型是**提升后的左操作数**（右操作数不参与定型，见_fold_shift）
            info: Optional[tuple[int, bool]] = _fold_int_info(left_type)
            if info is None:
                return None
            return _FOLD_INT_TYPE.get(_fold_promote(info))
        common: Optional[tuple] = _fold_usual_arith(left_type, right_type)
        if common is None:
            return None
        if common[0] == "f":
            if getattr(self, "_c_func", None) is not None:
                # 以C库函数生成的运算（pow）：C的pow按double求值并返回double，
                # 与折叠侧_fold_c_func_call的浮点分支同一口径（见.ai_changes/0.1/215）
                return DOUBLE
            left_rank: Optional[int] = _fold_float_rank(left_type)
            if left_rank == common[1]:
                # 左侧的写法在C里就是结果类型（float32/float64/long_double等别名）：
                # 保留它，避免同一C类型在静态类型上多出无谓的别名差异
                return left_type
            return _FOLD_FLOAT_TYPE.get(common[1])
        bits, signed = common[1], common[2]
        info = _fold_int_info(left_type)
        if info == (bits, signed) and bits >= 32:
            # 左操作数（提升后）**就是**运算类型：保留其写法（如`uint`/`int`等别名）。
            # 比int窄的类型不能保留：C里它们的运算类型是提升后的int，静态类型必须
            # 与之一致，否则`int8 + int8`仍会按int8渲染/定型
            return left_type
        return _FOLD_INT_TYPE.get((bits, signed))

    @property
    def return_type(self) -> TypeName:
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        if self._call_op is not None:
            return self._call_op.as_async().return_type
        if self._default_return_type is not None:
            return self._default_return_type
        # 左操作数的类型**只求一次**（见.ai_changes/0.1/222二.7）：return_type 是无缓存的递归
        # 属性，本属性原先与_c_arith_type各取一次左操作数的类型（那里有_fold_usual_arith
        # 的实参、_fold_float_rank、_fold_int_info三处，本属性末尾的兜底
        # `return self._expr_list[0].return_type`又是一处），于是每上升一层都把整棵左子树
        # 重算常数次：左深链（`a + b + c + ...`）的代价按 3^链长 增长——实测纯加法链
        # _c_arith_type 的调用次数 6项595 / 8项5451 / 10项49187 / 12项442843（每加2项×9），
        # 16项约146秒、24项（探针h13的acc）数十分钟不结束；非数值的左深链（ptr/类/枚举，
        # _c_arith_type走common is None分支、由下面的兜底定类型）原先也每层读两遍，
        # 按2^链长增长——实测探针p_ptrchain*（`p + 1 + 1 + ...`）16项8.3秒、20项33.2秒。
        # 同一时刻这几次调用的结果必然相同（期间不改动任何子树），求一次即可。
        left_type: TypeName = self._expr_list[0].return_type
        arithmetic: Optional[TypeName] = self._c_arith_type(left_type)
        if arithmetic is not None:
            return arithmetic
        # 无法按C的算术转换定型（非基本数值类型）：维持原口径，取左操作数类型。
        # 复用上面那一次读取的结果，不再重读（否则又是每层两遍）
        return left_type

    def set_expr_left(self, expr: Expression) -> None:
        super().set_expr_left(expr)
        if self._expr_list[1] is not None:
            self._set_call_op()

    def set_expr_right(self, expr: Expression) -> None:
        super().set_expr_right(expr)
        if self._expr_list[0] is not None:
            self._set_call_op()

    def set_returns(self, returns: list[VariableName]) -> bool:
        self._returns_list = returns
        if self._call_op is not None:
            self._call_op.set_returns(returns)
        return self._call_op is not None

    def substitute(self, expr: dict[VariableName, "Expression"],
                   memo: Optional[dict[int, "Expression"]] = None) -> "Expression":
        if self._call_op is not None:
            return self._call_op.substitute(expr, memo)
        result = super().substitute(expr, memo)
        return result

    @property
    def tail_recursive_mark(self) -> Optional[str]:
        return self._call_op.tail_recursive_mark if self._call_op is not None else None

    def _wrapped_int_text(self, left: str, right: str) -> Optional[str]:
        """整型`+ - *`的"按无符号运算再转回"形式（见.ai_changes/0.1/221二.6）。

        有符号溢出在C里是UB：本仓库的C档位带UBSan时（-O0）直接panic，不带时
        （-O2）实测给出-1之类的值而非回绕值——两种档位下都与常量折叠的结果
        不一致。语言语义要求按目标类型回绕，故这三个运算符生成
        `(T)((UT)a op (UT)b)`：无符号运算按2^N取模，转回有符号类型时按二补码
        （C里该转换是实现定义，zig cc/clang按回绕；C23起由标准规定为回绕）。

        无符号目标不改写（C的无符号运算本就没有UB）；浮点不适用（-O2下的浮点
        无此问题，且改写成无符号会改变语义）。浮点与无符号以外的运算符
        （`/ % << >> & | ^`）不在本轮范围内（`<<`/`>>`与`/`/`%`另有改写，
        见_wrapped_shift_text与_wrapped_div_text，.ai_changes/0.1/223二.2）。

        所用类型取自return_type：经二.4后它是**C的运算类型**（整型提升+通常算术
        转换），故narrow操作数也按提升后的宽度回绕——与折叠侧_fold_usual_arith
        同一口径（否则`int8 + int8`会按8位回绕，与折叠结果不一致）。

        :param left: 左操作数的C文本。
        :param right: 右操作数的C文本。
        :return: 改写后的C文本；本运算符/本类型不适用时返回None（按原样生成）。
        """
        if self._op not in ("+", "-", "*"):
            return None
        unsigned: Optional[BaseTypeName] = _FOLD_INT_UNSIGNED.get(self.return_type) \
            if isinstance(self.return_type, BaseTypeName) else None
        if unsigned is None or unsigned == self.return_type:
            # 不是整型，或本来就是无符号（C里无UB）
            return None
        return (f"({self.return_type.name})(({unsigned.name})({left}) "
                f"{self._op} ({unsigned.name})({right}))")

    def _wrapped_shift_text(self, left: str, right: str) -> Optional[str]:
        """移位`<<`/`>>`的"移位量按位宽取模"形式（见.ai_changes/0.1/223二.2）。

        C里移位量是负数、或不小于提升后左操作数的位宽时是UB（UBSan在-O0下
        panic；-O2下实测按硬件的取模行为给出值，与常量折叠的报错不一致），
        左移还要额外禁止"左操作数为负/结果溢出类型"。

        语言语义（用户答复"按(a)改动"）：**移位量按提升后左操作数的位宽取模**
        （即 `b & (W-1)`，与x86/JVM/.NET的移位指令一致），左移在无符号域完成、
        结果按目标类型回绕——与`+ - *`的溢出口径一致（折叠侧_fold_shift同一规则）。
        右移保留C的算术右移（负数右移在各实现上都是算术移位；语言按此定死）。

        :param left: 左操作数的C文本。
        :param right: 右操作数的C文本。
        :return: 改写后的C文本；非整型（如浮点移位，由别处报错）时返回None。
        """
        if self._op not in ("<<", ">>"):
            return None
        info: Optional[tuple[int, bool]] = _fold_int_info(self.return_type)
        if info is None:
            return None
        bits: int = info[0]
        unsigned: Optional[BaseTypeName] = _FOLD_INT_UNSIGNED.get(self.return_type) \
            if isinstance(self.return_type, BaseTypeName) else None
        if unsigned is None:
            return None
        count: str = f"(({unsigned.name})({right}) & {bits - 1})"
        if self._op == "<<":
            # 左移在无符号域完成：有符号左移的溢出也是UB，无符号左移按2^N取模
            return f"({self.return_type.name})(({unsigned.name})({left}) << {count})"
        return f"({self.return_type.name})(({left}) >> {count})"

    def _int_div_type(self) -> Optional[BaseTypeName]:
        """本次运算是否走运行库的整数除法/取模助手；是则返回运算的整型类型。

        整数`/`、`%`一律走助手（见.ai_changes/0.1/226二.2）：除数为0时抛可捕获的
        `viola.lang.exception.ZeroDivisionError`（改前C的整数除零是UB：x86上
        SIGFPE、stderr空、try/catch接不住），`MIN / -1`按目标类型回绕
        （`MIN % -1`得0，原先由生成的C三元式改写，见.ai_changes/0.1/223二.2）。
        浮点除零给inf/nan（C语义），类操作数走魔术方法调用（`_call_op`），
        两者都不在此列。类型不在_INT_DIV_FUNC_SUFFIX里时返回None（按原样生成）。
        """
        if self._op not in ("/", "%"):
            return None
        if not isinstance(self.return_type, BaseTypeName) or \
                self.return_type not in INT_TYPES:
            return None
        if self.return_type not in _INT_DIV_FUNC_SUFFIX:
            return None
        return self.return_type

    def _integer_div_call_text(self, left: str, right: str) -> Optional[str]:
        """获取整数`/`、`%`的运行库助手调用文本（见_int_div_type）。

        形如
            viola$lang$intDiv32((a), (b), <ZeroDivisionError的构造函数>,
                                "<源文件>", <行号>, listener)
        除数是**实参**，只求值一次（上一轮的"最小值/-1"改写把除数写两遍，不可
        重复求值的除数因此要另建临时变量物化，见.ai_changes/0.1/225二.6；改走助手后
        那次物化不再需要，MIN/-1的回绕也移进助手）。
        零除异常类的构造函数由生成的调用点给出（见named_exception_ctor_text）：
        运行库不引用生成的符号；取不到该类时传NULL，运行库退回Exception基类。
        源位置与空接收者检查同口径（见.ai_changes/0.1/216二.6）：file是静态C字符串
        字面量、line是编译期常量，运行库把它们写进构造出的异常。

        :param left: 被除数的C文本。
        :param right: 除数的C文本。
        :return: 助手调用文本；本运算符/本类型不适用时返回None（按原样生成）。
        """
        div_type: Optional[BaseTypeName] = self._int_div_type()
        if div_type is None:
            return None
        suffix: str = _INT_DIV_FUNC_SUFFIX[div_type]
        func: str = f"viola$lang${'intDiv' if self._op == '/' else 'intMod'}{suffix}"
        ctor: str = named_exception_ctor_text(self._symbol_table,
                                              ZERO_DIVISION_ERROR_CLASS_NAMES)
        return (f"{func}(({left}), ({right}), {ctor}, "
                f"{source_file_literal(self._src_info)}, {self._src_info.lineno}, listener)")

    def _div_needs_exc_guard(self) -> bool:
        """判断本次整数除法是否要按"求值前异常快照"跳过（见_div_exc_snapshot_*）。

        C的整数除零是UB（x86上SIGFPE；-O0带运行库的除零检查时panic）：被调方上报
        异常时它的返回槽位停在建立时的初值0（见_ensure_tuple_value与
        set_discard_returns的零初值），而语句末尾的`if ($$exc) goto ...`在这个
        除法**之后**——异常路径于是变成除零崩溃（实测 `m / boom(1)` 在-O2下
        STATUS_INTEGER_DIVIDE_BY_ZERO、-O0下运行库panic，见.ai_changes/0.1/225五.1）。
        除数为0时助手会抛零除异常：若这个0是"求值中上报异常、承载临时量停在初值"
        造成的，就会把真正的异常换成一条误报的零除，故两侧操作数**任一**不是
        字面量/变量读取（见_is_simple_div_operand）时发一个"求值前"的异常快照：
        快照之后新产生的异常使本次除法整个跳过（结果由清理路径丢弃），既不执行
        除法、也不误报零除。

        判据按用户答复放宽（见.ai_changes/0.1/226二.3）：上一轮是"除数表达式图里
        出现调用"，属性读取（背后可能是getter）与下标读取的调用节点不一定可见；
        代价是每次这样的除法多一个快照变量与一次赋值。被除数一侧同样纳入判据：
        被除数的求值上报异常、除数是变量且恰为0时，同样不该把真异常换成零除。
        """
        if self._int_div_type() is None or self._call_op is not None:
            return False
        if len(self._expr_list) < 2 or self._expr_list[1] is None \
                or self._expr_list[0] is None:
            return False
        return not (_is_simple_div_operand(self._expr_list[0])
                    and _is_simple_div_operand(self._expr_list[1]))

    def _ensure_div_exc_snapshot(self) -> None:
        """按需为本次整数除法建立"除数求值前"的异常快照变量（见_div_needs_exc_guard）。"""
        if self._div_snapshot_name is not None or not self._div_needs_exc_guard():
            return
        self._div_snapshot_name = "$$divsnap$" + self._symbol_table.get_counter()

    def _div_exc_snapshot_decl_text(self) -> Optional[str]:
        """获取异常快照变量的声明文本（随head_text输出）；不需要时为None。"""
        self._ensure_div_exc_snapshot()
        if self._div_snapshot_name is None:
            return None
        # 初值NULL：声明没被渲染（本表达式未走head_text/front_text）而文本被单独
        # 取用时，`快照 == $$exc`退化为"无异常"，除法照常执行（与原先一致）
        return f"{EXCEPTION_T} *{self._div_snapshot_name} = NULL;"

    def _div_exc_snapshot_assign_text(self) -> Optional[str]:
        """获取异常快照的赋值文本（随front_text输出、早于两侧操作数的front_text）。"""
        self._ensure_div_exc_snapshot()
        if self._div_snapshot_name is None:
            return None
        return f"{self._div_snapshot_name} = $$exc;"

    @property
    def text(self) -> str:
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        if self._call_op is not None:
            return self._call_op.text
        left_text: str = self._expr_list[0].text
        right_text: str = self._expr_list[1].text
        wrapped: Optional[str] = self._wrapped_int_text(left_text, right_text)
        if wrapped is None:
            wrapped = self._wrapped_shift_text(left_text, right_text)
        if wrapped is None:
            # 整数`/`、`%`：走运行库助手（零除抛可捕获异常、MIN/-1回绕，
            # 见_integer_div_call_text与.ai_changes/0.1/226二.2）
            wrapped = self._integer_div_call_text(left_text, right_text)
        value_text: str = wrapped if wrapped is not None else f"{left_text} {self._op} {right_text}"
        value_text = self._wrap_div_exc_guard(value_text)
        if len(self._returns_list) == 1:
            return f"{self._returns_list[0].name} = {value_text};"
        return value_text

    def _wrap_div_exc_guard(self, value_text: str) -> str:
        """按"除数求值前的异常快照"保护整数除法（见_div_needs_exc_guard）。

        快照之后新产生的异常说明操作数求值中上报了异常（除数槽位可能停在初值0）：
        此时不执行除法，表达式的值按0给出——它所在的语句随后由`if ($$exc) goto ...`
        跳到清理路径，这个值不会被使用。快照之前就已挂起的异常（finally体在展开
        路径上执行）不改变快照，除法照常执行（清理调用必须跑完，见.ai_changes/0.1/214）。
        """
        if self._div_snapshot_name is None:
            return value_text
        return f"($$exc == {self._div_snapshot_name} ? {value_text} : " \
               f"({self.return_type.name})0)"

    def _missing_magic_message(self, left_type: TypeName, right_type: TypeName) -> str:
        """构造"运算符两边的魔术方法都未定义"的报文。

        左右操作数类型相同时（数组/元组/同一个类的两个值），两半逐字相同——
        原先报`Method int32[].__eq__(int32[] other) and int32[].__eq__(int32[]
        other) are not defined.`，同一签名写了两遍。此时只报一次
        （`Method ... is not defined.`，见.ai_changes/0.1/260五·S2）。
        """
        left_display: str = symbol_module.display_type_name(left_type, self._symbol_table)
        right_display: str = symbol_module.display_type_name(right_type, self._symbol_table)
        left_sig: str = f"{left_display}.{self._left_magic_method}({right_display} other)"
        right_sig: str = f"{right_display}.{self._right_magic_method}({left_display} other)"
        if left_sig == right_sig:
            return f"Method {left_sig} is not defined."
        return f"Method {left_sig} and {right_sig} are not defined."

    def validate(self) -> None:
        super().validate()
        if self._deferred_magic:
            # 操作数类型里还有泛型占位符，判定推迟到实例化后（见_set_call_op）：
            # 此时报出的"魔术方法未定义"会指向占位符（如F），既看不懂也不确定。
            # 例外：空数组字面量不是泛型占位符，它的元素类型永远不会由实例化
            # 确定——`[] == []`原先在这里静默放行，生成的C按指针比较两个空数组
            # 字面量（恒为false）。单侧为空时的推断见_infer_empty_array_operands；
            # 两侧都空时，262.txt二.10的答复"考虑折叠为true"（.ai_changes/0.1/263）
            # 让它在optimize里折叠成布尔字面量，这里不再报错（生成代码不再引用
            # 没有元素类型的空数组）。其余形状仍无处推断，在此报出。
            if self._op in ("==", "!=") and _both_empty_literal_trees(list(self._expr_list[:2])):
                return
            for operand in self._expr_list[:2]:
                operand_type: Optional[TypeName] = operand.return_type
                if isinstance(operand_type, EmptyArrayTypeName) \
                        or _empty_literal_tree_shape(operand) is not None:
                    raise CompilerException(
                        "The element type of an empty array literal can not be inferred here: "
                        "give one side an explicit element type (for example compare against an "
                        "array variable of a known element type).", self._src_info)
            return
        expr_left: Expression = self._expr_list[0]
        expr_right: Expression = self._expr_list[1]
        if _is_base_value_type(expr_left.return_type) and _is_base_value_type(expr_right.return_type):
            return
        # noinspection PyUnresolvedReferences
        if (not (isinstance(expr_left.return_type,
                            ClassName) and expr_left.return_type.has_method(self._left_magic_method)) and not (
                isinstance(expr_right.return_type,
                           ClassName) and expr_right.return_type.has_method(self._right_magic_method))):
            raise CompilerException(
                self._missing_magic_message(expr_left.return_type, expr_right.return_type),
                self._src_info
            )
        if _is_base_value_type(expr_left.return_type) and _is_base_value_type(expr_right.return_type) and \
                self._op is None and getattr(self, "_c_func", None) is None:
            raise CompilerException("This operator is not defined for two base types", self._src_info)

    def _infer_empty_array_operands(self) -> None:
        """一侧是空数组字面量时，按另一侧的具体数组类型推断其元素类型。

        空数组字面量的元素类型只能由上下文推断，而运算本身原先不提供上下文：
        `a == []`（a为int32[]）与`[] == []`都让字面量停在EmptyArrayTypeName上，
        `_set_call_op`因`type_is_fully_concrete`为假把魔术方法判定推迟（推迟
        机制本是为泛型占位符准备的），生成的C对两个指针做比较——`[] == []`恒为
        false、`a == []`恒为true。现在单侧为空时按另一侧的元素类型推断（与
        赋值/实参的推断同一手法，见ArrayRef.set_inferred_element_type）；两侧
        都空时无处推断，由validate报错（见.ai_changes/0.1/261）。
        """
        expr_left: Optional[Expression] = self._expr_list[0]
        expr_right: Optional[Expression] = self._expr_list[1]
        if expr_left is None or expr_right is None:
            return
        for empty, other in ((expr_left, expr_right), (expr_right, expr_left)):
            # 括号透明：`([]) == a`、`a == ([[], []])`与不带括号同义
            # （.ai_changes/0.1/264五·D34）
            empty_literal: Expression = _strip_brackets_operand(empty)
            if not isinstance(empty_literal, ArrayRef):
                continue
            # 空字面量**树**（`[]`、`[[], []]`、`[[[]]]`）：元素类型尚未推断
            # 时按另一侧的具体数组类型推断（第264轮，见.ai_changes/0.1/264五·D19；
            # 改前只认顶层`[]`，`a == [[], []]`因内层元素类型未知而编不过）。
            # 已经具体化的字面量不再改写（按正常数组相等处理）。
            if _empty_literal_tree_shape(empty_literal) is None:
                continue
            if type_is_fully_concrete(empty_literal.return_type):
                continue
            other_type: Optional[TypeName] = other.return_type
            if isinstance(other_type, ArrayTypeName) \
                    and not isinstance(other_type, EmptyArrayTypeName) \
                    and type_is_fully_concrete(other_type):
                empty_literal.set_inferred_element_type(other_type.element_type)

    def _set_call_op(self) -> None:
        """尝试将二元运算符转换为魔术方法调用（运算符重载）。

        检查左右操作数类型是否定义了对应的魔术方法：
        - 基本类型之间：直接使用 C 运算符
        - 类类型定义了左侧魔术方法：转换为左侧操作数的 CallOp
        - 类类型定义了右侧魔术方法：转换为右侧操作数的 CallOp
        - 均不支持：抛出异常
        """
        self._infer_empty_array_operands()
        expr_left: Expression = self._expr_list[0]
        expr_right: Expression = self._expr_list[1]
        if not type_is_fully_concrete(expr_left.return_type) \
                or not type_is_fully_concrete(expr_right.return_type):
            # 操作数的类型里还有泛型占位符（泛型函数体里的`f(x) + other(x)`，
            # other的类型是F）：模板上既判不了魔术方法也判不了基本类型运算，
            # 解析推迟到实例化后（见instantiation，.ai_changes/0.1/218二.1）。
            # 判据与语句生成侧同一份（见symbol.type_is_fully_concrete）
            self._deferred_magic = True
            return
        for operand in (expr_left, expr_right):
            if operand.return_type is None:
                # 操作数类型取不到（畸形表达式，如成员访问里混入冒号的`x.fo:o()`）：
                # 由操作数自身给出真正的报错。原先无此判定，`type_is_fully_concrete(None)`
                # 返回True（见二.7的说明）后直接读`None.name`，用户拿到的是
                # `AttributeError: 'NoneType' object has no attribute 'name'`
                # （Python回溯、无位置，见.ai_changes/0.1/223五H6）
                operand.validate()
                raise CompilerException("This operator is not defined for this operand.",
                                        self._src_info)
        if (expr_left.return_type.name, None) not in self._symbol_table:
            raise CompilerException(
                f"Type {symbol_module.display_type_name(expr_left.return_type, self._symbol_table)} "
                f"is not defined", self._src_info)
        if (expr_right.return_type.name, None) not in self._symbol_table:
            raise CompilerException(
                f"Type {symbol_module.display_type_name(expr_right.return_type, self._symbol_table)} "
                f"is not defined", self._src_info)
        if _is_base_value_type(expr_left.return_type) and _is_base_value_type(expr_right.return_type):
            if self._op is None and getattr(self, "_c_func", None) is None:
                raise CompilerException("This operator is not defined for two base types.", self._src_info)
            # 不同枚举类型之间的运算定向拒绝（见_check_enum_operands与
            # .ai_changes/0.1/244二.4/245二.5）：放在基本类型分支**之内**——两个
            # 枚举都是"按基本类型处理"的类型，此处正是它们"静默按基于类型
            # 比较/相加"的入口
            _check_enum_operands(expr_left.return_type, expr_right.return_type, self._op,
                                 self._symbol_table, self._src_info)
            return
        if self._left_magic_method is None and self._right_magic_method is None:
            raise CompilerException("This operator is not defined for two class types.", self._src_info)
        # noinspection PyUnresolvedReferences
        if isinstance(expr_left.return_type, ClassName) and \
                expr_left.return_type.has_method(self._left_magic_method):
            self._call_op = CallOp(self._src_info, self._symbol_table)
            self._call_op.add_arg(expr_right, None)
            caller_op: AttrOp = AttrOp(self._src_info, self._symbol_table)
            caller_op.set_caller(expr_left)
            caller_op.set_attr(self._left_magic_method)
            self._call_op.set_func(caller_op)
            self._call_op.set_returns(self._returns_list)
            return
        # noinspection PyUnresolvedReferences
        if isinstance(expr_right.return_type, ClassName) and \
                expr_right.return_type.has_method(self._right_magic_method):
            self._call_op = CallOp(self._src_info, self._symbol_table)
            self._call_op.add_arg(expr_left, None)
            caller_op: AttrOp = AttrOp(self._src_info, self._symbol_table)
            caller_op.set_caller(expr_right)
            caller_op.set_attr(self._right_magic_method)
            self._call_op.set_func(caller_op)
            self._call_op.set_returns(self._returns_list)
            return
        raise CompilerException(
            self._missing_magic_message(expr_left.return_type, expr_right.return_type),
            self._src_info)


class AddOp(BinaryMathOp):
    """加法运算符 `+`，魔术方法 `__add__` / `__radd__`。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, "+", "__add__", "__radd__", None)


class SubOp(BinaryMathOp):
    """减法运算符 `-`，魔术方法 `__sub__` / `__rsub__`。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, "-", "__sub__", "__rsub__", None)


class MulOp(BinaryMathOp):
    """乘法运算符 `*`，魔术方法 `__mul__` / `__rmul__`。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, "*", "__mul__", "__rmul__", None)


class DivOp(BinaryMathOp):
    """除法运算符 `/`，魔术方法 `__div__` / `__rdiv__`。

    整型为C的除法（向零截断），浮点为真除法；两者都由折叠与运行期共同遵守
    （见.ai_changes/0.1/205）。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, "/", "__div__", "__rdiv__", None)


class ModOp(BinaryMathOp):
    """取模运算符 `%`，魔术方法 `__mod__` / `__rmod__`。

    整型为C的取模（向零截断：结果符号随被除数）；C没有浮点取模运算符，浮点
    操作数须生成 `fmod()` 调用。此前浮点也生成中缀 `a % b`，C编译器直接报
    "invalid operands to binary expression"（见.ai_changes/0.1/205）。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, "%", "__mod__", "__rmod__", None)

    @property
    def text(self) -> str:
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        if self._call_op is not None:
            return self._call_op.text
        if _fold_float_rank(self._expr_list[0].return_type) is not None or \
                _fold_float_rank(self._expr_list[1].return_type) is not None:
            # 浮点取模：C的fmod（math.h，runtime.h已包含）
            value_text: str = f"fmod({self._expr_list[0].text}, {self._expr_list[1].text})"
        else:
            left_text: str = self._expr_list[0].text
            right_text: str = self._expr_list[1].text
            # 本类覆写了text，整数取模须在此自行走运行库助手（零除抛可捕获异常、
            # MIN%-1得0；见_integer_div_call_text与.ai_changes/0.1/226二.2）：
            # 基类text的改写链只服务未覆写的运算符
            wrapped: Optional[str] = self._integer_div_call_text(left_text, right_text)
            value_text = wrapped if wrapped is not None else f"{left_text} % {right_text}"
            # 本类覆写了text：异常快照守卫也要在此自行套用（见_wrap_div_exc_guard
            # 与.ai_changes/0.1/225；浮点fmod除数为0只给nan，不需要）
            value_text = self._wrap_div_exc_guard(value_text)
        if len(self._returns_list) == 1:
            return f"{self._returns_list[0].name} = {value_text};"
        return value_text


class MatMulOp(BinaryMathOp):
    """矩阵乘法运算符 `@`，魔术方法 `__matmul__` / `__rmatmul__`（无 C 运算符，只能类重载）。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, None, "__matmul__", "__rmatmul__", None)


class PowOp(BinaryMathOp):
    """幂运算符 `**`，魔术方法 `__pow__` / `__rpow__`。

    浮点操作数编译为 C 的 pow() 函数调用而非中缀运算符；**两侧都是整数类型时
    改为运行库的整数幂**（viola$lang$intPow，见.ai_changes/0.1/215）：C的pow按double
    求值，结果超出2^53时不再精确——7**20 原先得到 79792266297612000（正确值
    ...201）。整数幂在整数域按平方-乘求值、按目标类型回绕，与 `*` 的溢出口径一致。
    """
    # 标记为以C库函数而非中缀运算符生成的二元运算
    _c_func: Optional[str] = "pow"

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, None, "__pow__", "__rpow__", None)

    @property
    def text(self) -> str:
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        if self._call_op is not None:
            return self._call_op.text
        left_text: str = self._expr_list[0].text
        right_text: str = self._expr_list[1].text
        if self._folds_as_integer():
            # 整数幂（见本类说明与.ai_changes/0.1/215）：实参统一转成int64传入，
            # 返回值收窄为表达式的静态类型（更窄的类型"先按64位回绕再截断"与
            # "按该宽度回绕"结果相同）
            call: str = (f"({self.return_type.c_calling_name})"
                         f"{INT_POW_FUNC}((viola$lang$int64)({left_text}), "
                         f"(viola$lang$int64)({right_text}))")
        else:
            call = f"pow({left_text}, {right_text})"
        if len(self._returns_list) == 1:
            return f"{self._returns_list[0].name} = {call};"
        return call

    def _folds_as_integer(self) -> bool:
        """本次幂运算是否按整数口径求值（见.ai_changes/0.1/215）。

        判据是**两侧操作数的静态类型都是整数类型**（与_fold_c_func_call里
        "任一侧是浮点则按double"同一口径）：整数幂与浮点幂的求值路径不同，
        故代码生成与常量折叠两处共用本判据。
        """
        return all(expr.return_type in INT_TYPES for expr in self._expr_list)


class LeftShiftOp(BinaryMathOp):
    """左移运算符 `<<`，魔术方法 `__lshift__` / `__rlshift__`。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, "<<", "__lshift__", "__rlshift__", None)


class RightShiftOp(BinaryMathOp):
    """右移运算符 `>>`，魔术方法 `__rshift__` / `__rrshift__`。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, ">>", "__rshift__", "__rrshift__", None)


class BitAndOp(BinaryMathOp):
    """按位与运算符 `&`，魔术方法 `__and__` / `__rand__`。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, "&", "__and__", "__rand__", None)


class BitOrOp(BinaryMathOp):
    """按位或运算符 `|`，魔术方法 `__or__` / `__ror__`。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, "|", "__or__", "__ror__", None)


class BitXorOp(BinaryMathOp):
    """按位异或运算符 `^`，魔术方法 `__xor__` / `__rxor__`。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, "^", "__xor__", "__rxor__", None)


class LogicalOp(BinaryMathOp):
    """逻辑运算符基类 `&&` / `||`：返回 BOOL，仅支持基本类型（无魔术方法）。

    短路求值（见.ai_changes/0.1/205）：原先BinaryOperator.front_text把两个操作数的
    构造代码直接串接，右侧总是被求值（`false && boom()` 也会调用boom()）。本类把
    右侧的求值放进条件块：先把左侧的真值存入本运算符的临时变量，仅在
    （||为真 / &&为假时短路）需要时才求值右侧。临时变量在head_text里声明、
    text即该变量名、used_variables含该变量、as_inline为它改名——与ConditionalOp
    同一套写法（那里已处理过"语句层的释放语句位于if块外"的问题）。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, op: str,
                 evaluate_right_when_true: bool) -> None:
        super().__init__(src_info, symbol_table, op, None, None, BOOL)
        # 右侧的求值条件：&& 在左侧为真时求值，|| 在左侧为假时求值
        self._evaluate_right_when_true: bool = evaluate_right_when_true
        self._temp_name: str = symbol_table.get_counter()

    def as_inline(self, inline_mapping: dict[str, str]) -> "Expression":
        # noinspection PyTypeChecker
        new_expr: LogicalOp = super().as_inline(inline_mapping)
        new_expr._inline_mapping[self._temp_name] = self._symbol_table.get_counter()
        new_expr._temp_name = new_expr._inline_mapping[self._temp_name]
        return new_expr

    @property
    def _has_async_operand(self) -> bool:
        """操作数中是否含async调用（含则保留整体求值，见front_text）。"""
        return any(expr.listener_name is not None for expr in self._expr_list)

    @property
    def front_text(self) -> Optional[str]:
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        if self._call_op is not None:
            return self._call_op.front_text
        if self._has_async_operand:
            # 含async调用的操作数：其监听器要由所在语句登记等待（见OpStmt.deferred_listeners），
            # 而嵌套在运算符里的调用本就不会被登记；把调用再挪进条件块只会让"有时求值、
            # 有时不求值"的等待行为更难预期，故此处保持整体求值（仍不短路，见.ai_changes/0.1/205）
            return super().front_text
        left: Expression = self._expr_list[0]
        right: Expression = self._expr_list[1]
        # 右侧的声明与左侧同在任何块之外（head_text），此处只输出求值代码：
        # 语句层为"最后一次使用"生成的释放语句位于本if块之外，声明若留在块内会超出作用域
        condition: str = self._temp_name if self._evaluate_right_when_true else f"!{self._temp_name}"
        result: list[Optional[str]] = [
            left.front_text,
            f"{self._temp_name} = {left.text};",
            f"if ({condition}) {{",
            _indent(right.front_text),
            f"\t{self._temp_name} = {right.text};",
            "}"
        ]
        return "\n".join(list(filter(lambda x: x is not None, result)))

    @property
    def head_text(self) -> Optional[str]:
        if self._call_op is not None:
            return self._call_op.head_text
        # 临时变量用declaration_text声明（含结尾分号与初值），且提升到语句块头部：
        # 与ConditionalOp同理（见该类的head_text说明）
        temp_decl: str = LocalVariableName(self._src_info, self._temp_name, BOOL).declaration_text
        return "\n".join(filter(lambda x: x is not None, [
            temp_decl,
            self._expr_list[0].head_text,
            self._expr_list[1].head_text
        ]))

    @property
    def text(self) -> str:
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        if self._call_op is not None:
            return self._call_op.text
        if self._has_async_operand:
            # 整体求值：值仍由两个操作数的中缀运算给出（C的&&/||结果为0或1）
            if len(self._returns_list) == 1:
                return f"{self._returns_list[0].name} = " \
                       f"{self._expr_list[0].text} {self._op} {self._expr_list[1].text};"
            return f"{self._expr_list[0].text} {self._op} {self._expr_list[1].text}"
        return self._temp_name

    @property
    def used_variables(self) -> set[VariableName]:
        return set.union(super().used_variables,
                         {LocalVariableName(self._src_info, self._temp_name, BOOL)})


class LogicalAndOp(LogicalOp):
    """逻辑与运算符 `&&`：左侧为假时右侧不求值（短路，见.ai_changes/0.1/205）。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, "&&", True)


class LogicalOrOp(LogicalOp):
    """逻辑或运算符 `||`：左侧为真时右侧不求值（短路，见.ai_changes/0.1/205）。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, "||", False)


class GreaterThanOp(BinaryMathOp):
    """大于运算符 `>`，魔术方法 `__gt__` / `__lt__`，返回 BOOL。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, ">", "__gt__", "__lt__", BOOL)


class LessThanOp(BinaryMathOp):
    """小于运算符 `<`，魔术方法 `__lt__` / `__gt__`，返回 BOOL。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, "<", "__lt__", "__gt__", BOOL)


class GreaterThanOrEqualOp(BinaryMathOp):
    """大于等于运算符 `>=`，魔术方法 `__ge__` / `__le__`，返回 BOOL。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, ">=", "__ge__", "__le__", BOOL)


class LessThanOrEqualOp(BinaryMathOp):
    """小于等于运算符 `<=`，魔术方法 `__le__` / `__ge__`，返回 BOOL。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, "<=", "__le__", "__ge__", BOOL)


class EqualOp(BinaryMathOp):
    """等于运算符 `==`，魔术方法 `__eq__`（两侧相同），返回 BOOL。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, "==", "__eq__", "__eq__", BOOL)


class NotEqualOp(BinaryMathOp):
    """不等于运算符 `!=`，魔术方法 `__ne__`（两侧相同），返回 BOOL。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, "!=", "__ne__", "__ne__", BOOL)


class ItemOp(CallOp):
    """下标访问运算符 `obj[index]`。

    将下标操作转换为 `__getitem__` 魔术方法调用。继承自 CallOp，
    通过 set_expr_left 设置被索引的容器对象并自动绑定 `__getitem__` 方法。

    容器为元组类型时不做调用，而是按编译期常量下标读取元组成员
    （`tupleVal[n]`，见_set_tuple_member与.ai_changes/0.1/200二.8）。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table)
        # 元组成员读取的状态（见_set_tuple_member）：容器表达式与下标。
        # 下标为-1表示尚未解析：命名的常量要到优化阶段才被替换为字面量，
        # 故解析推迟到首次使用（见_tuple_member_index）
        self._tuple_container: Optional[Expression] = None
        self._tuple_index: int = -1
        # 承载对象成员的临时变量：元组持有其对象成员，取出的对象须自行计数
        # （见_ensure_tuple_temp）；按需建立，故初值为None
        self._tuple_temp: Optional[LocalVariableName] = None
        # 读取结果要写入的槽位（元组成员的读取由本表达式直接写入目标，
        # 与同步调用一致，见set_returns）
        self._tuple_target: Optional[VariableName] = None

    @property
    def is_tuple_read(self) -> bool:
        """本表达式是否为元组成员读取（否则为`__getitem__`调用）。"""
        return self._tuple_container is not None

    def set_expr_left(self, expr: Expression) -> None:
        """设置被索引的容器对象。

        容器为元组时读取其成员，否则自动绑定 `__getitem__` 方法。

        Args:
            expr: 容器对象表达式（类类型且定义了 __getitem__，或元组类型）。

        Raises:
            CompilerException: 类型不是类类型或未定义 __getitem__ 时抛出。
        """
        if isinstance(expr.return_type, TupleTypeName):
            self._set_tuple_member(expr)
            return
        if not isinstance(expr.return_type, ClassName):
            raise CompilerException(
                f"Item operator can only be used with class types, but "
                f"{symbol_module.display_type_name(expr.return_type, self._symbol_table)} is given.",
                self._src_info
            )
        # noinspection PyTypeChecker
        expr_type: ClassName = expr.return_type
        get_item_methods: dict[tuple[str, tuple[TypeName, ...]], MethodName] = dict(filter(lambda x: x[0][0] == "__getitem__", expr_type.methods.items()))
        if len(get_item_methods) == 0:
            raise CompilerException(
                f"Method {symbol_module.display_type_name(expr.return_type, self._symbol_table)}."
                f"__getitem__({', '.join(self._display_arg_type_names())}) is not defined.",
                self._src_info
            )
        arg_tuple_type = TupleTypeName(self._src_info, [expr_type] + self.arg_types)
        for k, v in get_item_methods.items():
            if arg_tuple_type.convertible_to(TupleTypeName(self._src_info, list(k[1])), self._symbol_table.symbols):
                self._check_index_types(list(k[1]))
                new_expr: AttrOp = AttrOp(self._src_info, self._symbol_table)
                new_expr.set_caller(expr)
                new_expr.set_attr("__getitem__")
                super().set_func(new_expr)
                return
        raise CompilerException(
            f"Method {symbol_module.display_type_name(expr.return_type, self._symbol_table)}."
            f"__getitem__({', '.join(self._display_arg_type_names())}) is not defined.", self._src_info
        )

    def _check_index_types(self, param_types: list[TypeName]) -> None:
        """校验下标位置不做浮点→整型的隐式转换（见.ai_changes/0.1/224五.12）。

        `a[1.0]`/`a[-1.0]`这类下标：数组（以及任何以整型形参声明`__getitem__`
        的类）按语言的一般隐式转换规则接受浮点实参，C层执行浮点→整型转换——
        结果超出整型表示范围时是C的未定义行为（`--O0`实测为不可捕获的
        panic：`-1e0 is outside the range of representable values`），在范围内
        则**静默截断**（`a[1.9]`读`a[1]`、`a[2.9]`读`a[2]`）。

        CPython对浮点下标抛`TypeError`（"list indices must be integers or
        slices, not float"），故按"显然与预期不符"处理：下标位置不做浮点→
        整型隐式转换，被选中的`__getitem__`其对应形参是整型而下标类型是浮点
        时直接报编译错误。容器显式声明了浮点形参的重载（`__getitem__(double)`）
        不受影响；其它实参位置（赋值、传参）仍按既有的数值转换规则处理。
        :param param_types: 被选中的`__getitem__`的全部形参类型（含接收者）。
        """
        for index, (arg, param_type) in enumerate(zip(self.arg_types, param_types[1:])):
            if not isinstance(arg, BaseTypeName) or arg not in _FOLD_FLOAT_RANK:
                continue
            if not isinstance(param_type, BaseTypeName) or param_type not in INT_TYPES:
                continue
            src_info: SourceInfo = self._src_info
            if index < len(self._arg_list) and self._arg_list[index] is not None:
                src_info = self._arg_list[index].src_info
            raise CompilerException(
                f"The index must be an integer, but "
                f"{symbol_module.display_type_name(arg, self._symbol_table)} is given "
                f"(a floating point index would be truncated, and an out-of-range one is "
                f"undefined in C). Convert it explicitly first, e.g. with a cast.",
                src_info)

    def _display_arg_type_names(self) -> list[str]:
        """获取下标实参类型在报错文本里的写法（源码形式，见.ai_changes/0.1/217二.9）。

        原先直接取source_name，内置类型因此显示成viola.lang.int32
        （如`Method viola.lang.int32[].__getitem__(viola.lang.int32) is not defined.`）。
        """
        return [symbol_module.display_type_name(t, self._symbol_table) for t in self.arg_types]

    def _set_tuple_member(self, expr: Expression) -> None:
        """设置元组成员读取（`tupleVal[n]`，见.ai_changes/0.1/200二.8）。

        元组在C层是结构体指针，成员`$0`、`$1`...按各自的静态类型直接读取，
        无需`__getitem__`调用。下标因此必须是编译期常量：`(int, string)`这样
        的元组各成员类型不同、不能按同一种C类型取出，运行期下标也就无法确定
        成员的类型与偏移；越界同样是编译期错误（成员个数由类型确定）。
        """
        if len(self._arg_list) != 1:
            raise CompilerException(
                f"Reading a tuple member requires exactly 1 index, but {len(self._arg_list)} given.",
                self._src_info)
        self._tuple_container = expr
        if self._const_int_value(self._arg_list[0]) is not None:
            # 下标此处即可判定时立即校验（见_tuple_member_index）
            self._resolve_tuple_index()

    @staticmethod
    def _const_int_value(index_expr: Optional[Expression]) -> Optional[int]:
        """取下标表达式的编译期常量值（不是编译期常量时返回None）。

        负数下标在语法树上是一元负号运算（常量折叠要等到优化阶段），故一并
        识别`-字面量`：否则`t[-1]`会被报成"不是编译期常量"，而它本是常量、
        只是越界。
        """
        if isinstance(index_expr, IntegerLiteral):
            return index_expr.value
        if isinstance(index_expr, NegativeOp) and isinstance(index_expr._expr_list[0], IntegerLiteral):
            return -index_expr._expr_list[0].value
        return None

    def _resolve_tuple_index(self) -> int:
        """解析并校验元组成员的编译期常量下标（结果缓存，见_tuple_member_index）。"""
        if self._tuple_index < 0:
            index_expr: Optional[Expression] = self._arg_list[0]
            value: Optional[int] = self._const_int_value(index_expr)
            if value is None:
                raise CompilerException(
                    f"Tuple index must be a compile-time integer constant, "
                    f"but {symbol_module.display_type_name(index_expr.return_type, self._symbol_table)} "
                    f"is given.", self._src_info)
            member_count: int = len(self._tuple_member_types)
            if value < 0 or value >= member_count:
                raise CompilerException(
                    f"Tuple index {value} is out of range: the tuple has {member_count} members.",
                    self._src_info)
            self._tuple_index = value
        return self._tuple_index

    @property
    def _tuple_member_index(self) -> int:
        """获取元组成员的编译期常量下标。

        解析推迟到首次使用：命名的常量在优化阶段才被替换为字面量（见
        _const_int_value），解析阶段的校验若还没用到成员类型，这种写法仍可
        编译；用到成员类型的位置（如作为实参）则在此报错。
        """
        return self._resolve_tuple_index()

    @property
    def _tuple_member_types(self) -> list[TypeName]:
        """获取容器的元组成员类型列表。"""
        # noinspection PyTypeChecker
        member_types: list[TypeName] = self._tuple_container.return_type.types
        return member_types

    @property
    def _tuple_member_type(self) -> TypeName:
        """获取元组成员的静态类型（按编译期常量下标）。"""
        return self._tuple_member_types[self._tuple_member_index]

    def _tuple_member_zero_text(self) -> str:
        """获取元组成员读取失败时给出的确定零值（见_tuple_member_text）。

        与元组槽位的初值同一口径（见ClosureCallArgs.front_text）：对象/指针/
        函数值为NULL，其余为0。成员类型无法写出零值时（借用类cpart结构体等）
        返回空串，调用方退回不做守卫的原文本。
        """
        member_type: TypeName = self._tuple_member_type
        if member_type.is_object or isinstance(member_type, FunctionTypeName) \
                or isinstance(member_type, PointerTypeName):
            # 零值给出**成员的C类型**的NULL：条件表达式的两个分支类型必须一致，
            # 否则`(t != NULL ? t->$n : (上报, NULL))`的结果类型按C11 6.5.15 p6
            # 取"void *"（NULL展开为((void*)0)），随后的`->成员`（函数值成员的
            # `->syncPtr`、链式读取、经虚表的调用）在clang下报"member reference
            # base type 'void' is not a structure or union"（见.ai_changes/0.1/237五·D2）
            return f"({member_type.c_calling_name})NULL"
        if type_is_fully_concrete(member_type) and not type_is_borrowed(member_type):
            return "0"
        return ""

    @property
    def _tuple_member_text(self) -> str:
        """获取按位置直接读取元组成员的C文本（`t->$n`）。

        容器为空时改前直接按NULL解引用（见.ai_changes/0.1/237五·D2）：手册把元组
        的null与空元组同口径（"空串、空数组、空元组"），而生成C的零值就是
        NULL——`(int32, string) t = nullTup(); t[0]`因而在`t->$0`处崩溃
        （Windows实测0xC0000005/UBSan的"member access within null pointer"）。
        口径定夺为"判否抛可捕获异常"（与空接收者调用同一取向，见237.txt二.2的
        待答复项）：上报走统一的nullValueError助手，报文
        "null tuple: cannot read '(int32, string)[0]' on a null tuple"（点明
        null tuple，与nullReceiverError的报文同一句式），按RuntimeException
        上报到listener，再由语句末尾的异常同步（见
        symbol.non_call_report_sync_text对本助手名的识别）送给catch或清理路径；
        读取结果给出**确定零值**（对象/函数值为NULL、基本类型为0），使表达式
        求值在异常跳转之前仍有定义。上报在读取**值**的当下发生，一次读取最多
        报一条；静态类型保证非空元组的成员下标总是有效，故正常路径不付额外代价。
        """
        container_text: str = self._tuple_container.text
        plain: str = f"{container_text}->${self._tuple_member_index}"
        zero: str = self._tuple_member_zero_text()
        if zero == "":
            # 成员类型没有零值写法：保持原文本（该成员类型是借用cpart结构体等）
            return plain
        display: str = symbol_module.display_type_name(
            self._tuple_container.return_type, self._symbol_table)
        message: str = (f"null tuple: cannot read '{display}[{self._tuple_member_index}]' "
                        f"on a null tuple")
        return (f"({container_text} != NULL ? {plain} : "
                f"({NULL_VALUE_ERROR_FUNC}({runtime_exception_ctor_text(self._symbol_table)}, "
                f"{c_string_literal(message)}, "
                f"{source_file_literal(self._src_info)}, {self._src_info.lineno}, listener), "
                f"{zero}))")

    def _ensure_tuple_temp(self) -> Optional[LocalVariableName]:
        """按需建立承载对象成员的临时变量（成员不是对象时返回None）。

        元组持有其对象成员（与数组持有其元素一致，见.ai_changes/0.1/192）：成员被
        取出后元组仍会在析构时递减它的计数，故取出的对象须自行计一次数（与解包
        路径UnpackExpr._member_retain_text同理，见.ai_changes/0.1/190）；承载它的
        临时变量随所在语句的临时变量一并释放（见_own_declared_temporaries与
        Statement._temp_release_text）。

        在渲染期按成员类型建立：泛型函数体内的读取在实例化之前类型尚未确定，
        "是否为对象"无法判定（见.ai_changes/0.1/195）。
        """
        if self._tuple_temp is not None:
            return self._tuple_temp
        member_type: TypeName = self._tuple_member_type
        if not type_holds_object(member_type) or not type_is_fully_concrete(member_type):
            return None
        self._tuple_temp = LocalVariableName(
            self._src_info,
            self._symbol_table.get_counter(),
            member_type
        )
        return self._tuple_temp

    @staticmethod
    def _store_retain_line(target_text: str, target_var: VariableName) -> str:
        """获取"存入槽位后计一次数"的文本（非对象槽位为空串）。

        expression.store_retain_text的返回值以换行开头（供调用方直接拼接），
        此处的调用方按行拼接，故去掉前导换行。
        """
        return store_retain_text(target_text, target_var).strip()

    @property
    def front_text(self) -> str:
        if not self.is_tuple_read:
            return super().front_text
        lines: list[str] = []
        container_front_text: Optional[str] = self._tuple_container.front_text
        if container_front_text is not None and container_front_text.strip() != "":
            lines.append(container_front_text)
        temp: Optional[LocalVariableName] = self._ensure_tuple_temp()
        if temp is not None:
            # 取出成员并计一次数（见_ensure_tuple_temp）
            lines.append(f"{temp.name} = {self._tuple_member_text};")
            lines.append(self._store_retain_line(temp.name, temp))
        if self._tuple_target is not None:
            # 读取结果由本表达式直接写入目标槽位（与同步调用的返回值一致，
            # 见set_returns）
            target: VariableName = self._tuple_target
            target_text: str = ("*" if target.is_return else "") + target.name
            # 类类型的子类值赋给父类槽位时补显式C转换（见.ai_changes/0.1/159）
            lines.append(f"{target_text} = {implicit_cast_text(self, target.type)};")
            # 目标槽位自此持有该对象：计一次数（见.ai_changes/0.1/190）
            lines.append(self._store_retain_line(target_text, target))
        lines = list(filter(lambda line: line != "", lines))
        if len(lines) == 0:
            return ""
        return "\n".join(lines)

    @property
    def global_init_text(self) -> Optional[str]:
        if not self.is_tuple_read:
            return super().global_init_text
        # 成员读取自身不产生全局初始化代码，容器表达式可能有（如全局变量
        # 初始化式里的调用）
        return self._tuple_container.global_init_text

    @property
    def head_text(self) -> Optional[str]:
        if not self.is_tuple_read:
            return super().head_text
        results: list[str] = []
        container_head_text: Optional[str] = self._tuple_container.head_text
        if container_head_text is not None:
            results.append(container_head_text)
        temp: Optional[LocalVariableName] = self._ensure_tuple_temp()
        if temp is not None:
            results.append(temp.declaration_text)
        if len(results) == 0:
            return None
        return "\n".join(results)

    @property
    def inline_mapping(self) -> dict[str, str]:
        if not self.is_tuple_read:
            return super().inline_mapping
        return self._tuple_container.inline_mapping

    def as_async(self) -> "Expression":
        if not self.is_tuple_read:
            return super().as_async()
        raise CompilerException(
            "Tuple member reads can not be used as async calls.", self._src_info)

    def as_inline(self, inline_mapping: dict[str, str]) -> "Expression":
        if not self.is_tuple_read:
            return super().as_inline(inline_mapping)
        new_expr: ItemOp = copy(self)
        new_expr._tuple_container = self._tuple_container.as_inline(inline_mapping)
        new_expr._inline_mapping.update(new_expr._tuple_container.inline_mapping)
        new_expr._arg_list = list(map(
            lambda x: x.as_inline(inline_mapping) if x is not None else None, new_expr._arg_list))
        if new_expr._tuple_temp is not None:
            # 临时变量按内联的新名登记（与TupleRef.as_inline一致）
            new_expr._inline_mapping[new_expr._tuple_temp.name] = self._symbol_table.get_counter()
            new_expr._tuple_temp.rename(new_expr._inline_mapping[new_expr._tuple_temp.name])
        return new_expr

    def check_tail_recursive(self, func_name: str) -> "ItemOp":
        if not self.is_tuple_read:
            return super().check_tail_recursive(func_name)
        # 成员读取不是调用：容器中的调用（如f()[0]）的返回值随后要被读取，
        # 不参与尾递归优化（转换后不再产生返回值）
        return self

    def optimize(self) -> "Expression":
        if not self.is_tuple_read:
            return super().optimize()
        self._tuple_container = self._tuple_container.optimize()
        self._arg_list = list(map(lambda x: x.optimize() if x is not None else None, self._arg_list))
        return self

    @property
    def outer_text(self) -> Optional[str]:
        if not self.is_tuple_read:
            return super().outer_text
        # 容器表达式中的闭包定义等须上报到模块级
        return self._tuple_container.outer_text

    @property
    def release_text(self) -> Optional[str]:
        if not self.is_tuple_read:
            return super().release_text
        # 自身的临时变量由语句的临时变量释放统一处理（见_own_declared_temporaries），
        # 此处只释放容器表达式自身的临时变量，与AttrOp.release_text一致
        return self._tuple_container.release_text

    @property
    def return_type(self) -> TypeName:
        if not self.is_tuple_read:
            return super().return_type
        return self._tuple_member_type

    def set_discard_returns(self) -> None:
        if not self.is_tuple_read:
            super().set_discard_returns()

    def set_returns(self, returns: Optional[list[VariableName]], unpack: bool = True) -> bool:
        """设置元组成员读取的赋值目标。

        读取结果由本表达式直接写入目标槽位（与同步调用的返回值一致，
        见CallOp.set_returns）：单目标时记下目标，取值与计数由front_text输出。
        """
        if not self.is_tuple_read:
            return super().set_returns(returns, unpack)
        if returns is None or len(returns) != 1:
            # 读取结果只有一个值：多目标（尾部解包等）在此不受支持，
            # 由语句自身的类型检查报出更明确的错误
            return False
        self._tuple_target = returns[0]
        return True

    def substitute(self, expr: dict[VariableName, "Expression"],
                   memo: Optional[dict[int, "Expression"]] = None) -> "Expression":
        if not self.is_tuple_read:
            return super().substitute(expr, memo)
        memo, cached = _substitute_enter(memo, self)
        if cached is not None:
            return cached
        result: ItemOp = copy(self)
        memo[id(self)] = result
        result._tuple_container = self._tuple_container.substitute(expr, memo)
        result._arg_list = list(map(
            lambda x: x.substitute(expr, memo) if x is not None else None, result._arg_list))
        return result

    @property
    def text(self) -> str:
        if not self.is_tuple_read:
            return super().text
        temp: Optional[LocalVariableName] = self._ensure_tuple_temp()
        if temp is not None:
            return temp.name
        return self._tuple_member_text

    @property
    def used_variables(self) -> set[VariableName]:
        if not self.is_tuple_read:
            return super().used_variables
        # 下标是编译期常量，除容器外没有别的变量被读取
        return self._tuple_container.used_variables

    @property
    def _own_declared_temporaries(self) -> list[VariableName]:
        if not self.is_tuple_read:
            return super()._own_declared_temporaries
        # 承载对象成员的临时变量（见_ensure_tuple_temp）不在任何语句的
        # used_variables中，故登记为此处供语句的临时变量释放收集
        return [self._tuple_temp] if self._tuple_temp is not None else []

    def validate(self) -> None:
        if not self.is_tuple_read:
            return super().validate()
        self._tuple_container.validate()
        if self._const_int_value(self._arg_list[0]) is not None:
            # 下标此处即可判定时立即校验；否则推迟到首次使用
            # （见_tuple_member_index）
            self._resolve_tuple_index()

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "ItemOp":
        new_expr: ItemOp = copy(self)
        if new_expr._tuple_container is not None:
            # 元组成员读取：容器、临时变量与赋值目标同样实例化
            new_expr._tuple_container = self._tuple_container.instantiation(type_args)
            new_expr._arg_list = list(map(
                lambda x: x.instantiation(type_args) if x is not None else None, new_expr._arg_list))
            if new_expr._tuple_temp is not None:
                new_expr._tuple_temp = new_expr._tuple_temp.instantiation(
                    new_expr._tuple_temp.name, type_args)
            if new_expr._tuple_target is not None:
                new_expr._tuple_target = new_expr._tuple_target.instantiation(
                    new_expr._tuple_target.name, type_args)
            return new_expr
        new_expr._arg_list = list(map(lambda x: x.instantiation(type_args), new_expr._arg_list))
        new_expr._kwarg_dict = {k: v.instantiation(type_args) for k, v in new_expr._kwarg_dict.items()}
        new_expr._returns_list = list(map(lambda x: x.instantiation(x.name, type_args), new_expr._returns_list))
        if new_expr._returns_tuple is not None:
            new_expr._returns_tuple = new_expr._returns_tuple.instantiation(type_args)
        if new_expr._func_expr is not None:
            # 泛型实例化后调用者类型可能变化，重新绑定__getitem__方法
            caller: Optional[Expression] = new_expr._func_expr.caller
            if caller is not None:
                new_caller = caller.instantiation(type_args)
                new_expr._func_expr.set_caller(new_caller)
                # set_func已把调用者前置到参数列表首部，重新绑定时移除
                # （原调用者与首部实参类型一致且不是用户书写的下标实参）
                if len(new_expr._arg_list) > 0 and                         new_expr._arg_list[0].return_type == new_caller.return_type:
                    new_expr._arg_list = new_expr._arg_list[1:]
                ItemOp.set_expr_left(new_expr, new_caller)
        return new_expr


class UnaryOperator(Operator, ABC):
    """一元运算符抽象基类。

    固定有一个操作数，提供 set_expr 方法设置操作数。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, 1)

    def set_expr(self, expr: Expression) -> None:
        """设置一元运算符的操作数。

        Args:
            expr: 唯一的操作数表达式。
        """
        self._set_expr(0, expr)


class BracketsOp(UnaryOperator):
    """括号运算符 `(expr)`。

    仅用于改变运算优先级，不做任何额外操作，
    直接透传内部表达式的所有属性和行为。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table)

    def as_async(self) -> "Expression":
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        # 括号对异步是**透明**的：改前这里把括号自身也转成异步，于是
        # `async int32 p = (f());`的语句值是一个外层BracketsOp，其值文本是
        # 内层调用的值文本——异步调用没有值文本（得经返回元组取回），生成的C
        # 成了`p1 = (NULL);`，C阶段报`incompatible pointer to integer conversion`
        # 直接编译失败（见.ai_changes/0.1/244五·31，探针agExpl244A/p04b_paren）。
        # 直接返回内层表达式的异步转换结果：返回元组与取回代码都由它携带，
        # 括号在异步语句里没有需要保留的结合方式（它只影响值文本的括号层级）。
        return self._expr_list[0].as_async()

    @property
    def inner_expression(self) -> "Expression":
        """获取括号内的表达式（见.ai_changes/0.1/223）。

        括号在生成的C里是**必要的**（C的`&`/`|`/`^`优先级低于`==`，而本语言的
        源码写法依赖括号表达结合方式——生成的C文本由表达式树拼出，树里没有
        BracketsOp 就会少一层括号：`(st.st_mode & 0o111) == 0` 会写成
        `st->st_mode & 0111 == 0`，C按`st->st_mode & (0111 == 0)`解释）。故树里
        保留本节点；只在"按声明类型归一常量"这类**求值语义**的地方剥掉它
        （见statement._const_var_value）。
        """
        return self._expr_list[0]

    def check_tail_recursive(self, func_name: str) -> "Expression":
        new_expr = copy(self)
        new_expr._expr_list[0] = self._expr_list[0].check_tail_recursive(func_name)
        return new_expr

    @property
    def front_text(self) -> Optional[str]:
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        return self._expr_list[0].front_text

    @property
    def global_init_text(self) -> Optional[str]:
        return self._expr_list[0].global_init_text

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Expression":
        new_expr: BracketsOp = copy(self)
        new_expr._expr_list[0] = self._expr_list[0].instantiation(type_args)
        return new_expr

    @property
    def listener_name(self) -> Optional[str]:
        return self._expr_list[0].listener_name

    @property
    def release_text(self) -> Optional[str]:
        return None

    @property
    def transfers_ownership(self) -> bool:
        """括号透明：所有权转交与内层表达式一致（见.ai_changes/0.1/264五·D37）。

        数组字面量（ArrayRef）等把自己的临时变量所有权直接交给接收槽位；原先
        括号节点用的是基类默认False，`int32[][] b = ([[]]);`因而按"槽位retain、
        临时量由语句释放"处理，而字面量的临时量不在任何释放集合里——引用计数
        停在1，ASan/LSan 报每个带括号的数组字面量泄漏40字节（probe_fix3 实测
        484B/15个分配）。委托给内层后与不带括号的写法逐字节同口径。
        """
        return self._expr_list[0].transfers_ownership

    @property
    def transferred_temp(self) -> Optional[VariableName]:
        """括号透明：转交所有权的承载临时变量取内层表达式（同上）。"""
        return self._expr_list[0].transferred_temp

    @property
    def return_type(self) -> TypeName:
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        return self._expr_list[0].return_type

    def set_returns(self, returns: list[VariableName]) -> bool:
        return self._expr_list[0].set_returns(returns)

    @property
    def tail_recursive_mark(self) -> Optional[str]:
        return self._expr_list[0].tail_recursive_mark

    @property
    def text(self) -> str:
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        return f"({self._expr_list[0].text})"

    def validate(self) -> None:
        super().validate()


class UnaryMathOp(UnaryOperator):
    """一元数学/逻辑运算符基类。

    处理一元运算符重载：如果操作数类型定义了对应的魔术方法（如 __neg__），
    则转换为 CallOp 调用；否则对基本类型直接生成 C 运算符代码。
    支持常量折叠优化（按目标类型语义求值，见_fold）。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable, op: str,
                 magic_method: Optional[str]) -> None:
        super().__init__(src_info, symbol_table)
        self._op: str = op
        self._magic_method: Optional[str] = magic_method
        self._returns_list: list[VariableName] = []
        self._call_op: Optional[CallOp] = None

    def as_async(self) -> "Expression":
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        expr: Expression = self._expr_list[0]
        if expr.return_type not in self._symbol_table:
            raise CompilerException(
                f"Type {symbol_module.display_type_name(expr.return_type, self._symbol_table)} "
                f"is not defined", self._src_info)
        if isinstance(expr.return_type, ClassName):
            if self._magic_method is None:
                # `!`没有魔术方法：与set_call_op/validate共用同一文案
                # （见_undefined_operator_error，.ai_changes/0.1/222）
                raise self._undefined_operator_error(expr.return_type)
            # noinspection PyUnresolvedReferences
            if expr.return_type.has_method(self._magic_method):
                result = CallOp(self._src_info, self._symbol_table)
                caller_op: AttrOp = AttrOp(self._src_info, self._symbol_table)
                caller_op.set_caller(expr)
                caller_op.set_attr(self._magic_method)
                result.set_func(caller_op)
                result.set_returns(self._returns_list)
                return result.as_async()
        if isinstance(expr.return_type, BaseTypeName):
            return self
        raise self._undefined_operator_error(expr.return_type)

    def as_inline(self, inline_mapping: dict[str, str]) -> "Expression":
        if self._call_op is not None:
            return self._call_op.as_inline(inline_mapping)
        return super().as_inline(inline_mapping)

    def check_tail_recursive(self, func_name: str) -> "Expression":
        new_expr = copy(self)
        if self._call_op is not None:
            new_expr._call_op = self._call_op.check_tail_recursive(func_name)
        return new_expr

    @property
    def front_text(self) -> Optional[str]:
        """获取操作数自身的构造代码。

        原先此处只写`return super().front_text`，而Operator没有实现该属性、
        Expression.front_text是抽象方法（其空实现返回None），于是操作数的
        构造代码被整体丢弃：`!f(...)`（f为原生函数或普通函数）生成的C里
        只有被否定的槽位声明与`if (!槽位)`，调用从未出现、槽位读的是未初始化
        值（见.ai_changes/0.1/200）。与BinaryMathOp.front_text同理。
        """
        if self._call_op is not None:
            # 魔术方法调用已包含操作数的构造代码，避免重复输出
            return self._call_op.front_text
        return self._expr_list[0].front_text

    @property
    def global_init_text(self) -> Optional[str]:
        return self._call_op.global_init_text if self._call_op is not None else None

    @property
    def head_text(self) -> Optional[str]:
        result: Optional[str] = super().head_text
        if result is None:
            result = ""
        else:
            result += "\n"
        if self._call_op is not None:
            result += self._call_op.head_text
        return result if result != "" else None

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Expression":
        new_expr: UnaryMathOp = copy(self)
        new_expr._expr_list[0] = self._expr_list[0].instantiation(type_args)
        if self._call_op is not None:
            new_expr._call_op = self._call_op.instantiation(type_args)
        new_expr._returns_list = list(map(lambda x: x.instantiation(x.name, type_args), self._returns_list))
        return new_expr

    @property
    def is_const(self) -> bool:
        return self._call_op is None and super().is_const

    @property
    def listener_name(self) -> Optional[str]:
        return self._call_op.listener_name if self._call_op is not None else None

    def optimize(self) -> "Expression":
        optimized = super().optimize()
        if self._call_op is not None:
            return optimized._call_op.optimize()
        if isinstance(optimized._expr_list[0], Literal) and optimized._expr_list[0].value is not None:
            folded: Optional[Literal] = optimized._fold()
            if folded is not None:
                return folded
        return optimized

    def _fold(self) -> Optional[Literal]:
        """一元运算符的常量折叠（按目标类型语义，见.ai_changes/0.1/205）。

        与BinaryMathOp._fold同理：先在提升后的操作数类型上运算、再按位宽回绕
        （如 ~0u 得到uint32的4294967295，而不是int32的-1）；浮点的取反结果按
        目标等级的浮点表示舍入。不是数值字面量、或结果无法写成字面量时返回None。
        """
        operand: Expression = self._expr_list[0]
        value: int | float = operand.value
        if not isinstance(value, (int, float)):
            return None
        if self._op == "!":
            # C里`!`的结果恒为int的0/1（见.ai_changes/0.1/222二.2）：折叠结果须与静态
            # 类型（_c_arith_type给出的int32）一致，故不再折叠成BoolLiteral——否则
            # `(!true).toString()`按bool渲染成"false"，而C里是int的0
            return _fold_int_literal(self._src_info, self._symbol_table,
                                     0 if value else 1, (32, True))
        # 布尔字面量按整型折叠（见.ai_changes/0.1/222二.2）：C里bool参与一元算术先做
        # 整型提升，`-true`是int的-1、`~false`是int的-1，故不再单独折叠成
        # BoolLiteral——原先`int32 a = -true;`把true当字面量写出（BoolLiteral的C文本
        # 是true/false），得a==1而非C的-1。BoolLiteral落到FloatLiteral分支的旧问题
        # （生成的C出现`if (True)`、实参优化路径上float("False")抛ValueError，见开发
        # 疑问记录200）随之不存在：bool在_FOLD_INT_INFO里有(8, 无符号)一项，走下面的
        # 整型分支即可
        info: Optional[tuple[int, bool]] = _fold_int_info(operand.return_type)
        if info is not None:
            info = _fold_promote(info)
            int_value: int = _fold_int_value(int(value), info)
            if self._op == "+":
                result_value: int = int_value
            elif self._op == "-":
                result_value = -int_value
            elif self._op == "~":
                result_value = ~int_value
            else:
                return None
            return _fold_int_literal(self._src_info, self._symbol_table,
                                     _fold_int_value(result_value, info), info)
        rank: Optional[int] = _fold_float_rank(operand.return_type)
        if rank is None:
            return None
        if self._op == "~":
            # C不支持浮点的按位取反：给出语言级错误（原先由Python抛TypeError而崩溃）
            raise CompilerException(
                "Operator ~ is not defined for floating-point operands.", self._src_info)
        if rank > 2:
            # long double不能用Python的double表示：不折叠
            return None
        float_value: float = _fold_round_float(
            -float(value) if self._op == "-" else float(value), rank)
        if math.isinf(float_value) or math.isnan(float_value):
            return None
        return FloatLiteral(self._src_info, self._symbol_table,
                            _fold_float_literal_text(float_value, rank))

    @property
    def release_text(self) -> Optional[str]:
        if self._call_op is not None:
            return self._call_op.release_text
        return None

    def _c_arith_type(self, operand_type: TypeName) -> Optional[TypeName]:
        """按C语义求一元运算`op x`的静态类型（见.ai_changes/0.1/222二.2）。

        原先静态类型恒为**操作数类型**，与C的求值口径不同：C里一元`+`/`-`/`~`对
        整型操作数做**整型提升**（比int窄的类型，含bool，结果类型都是int）,`!`的
        结果恒为int的0/1。静态类型决定方法解析（`.toString()`走哪种渲染）、赋值
        检查与折叠出的字面量类型，静态类型偏窄/偏"非整"会让这些地方与运行期、
        与折叠结果不一致：`(-true).toString()`按bool渲染成"true"而C里是int的-1；
        `(-200u8).toString()`按uint渲染成4294967096而C里是int的-200。

        求值口径与折叠侧_fold的_fold_promote完全一致；浮点保持原样（C里一元运算
        不改浮点类型）；非基本数值类型（ptr、类、泛型占位符等）返回None，由调用方
        维持原口径（取操作数类型）。

        :param operand_type: 操作数的静态类型。由return_type求得后传入（见该处说明）：
            return_type是无缓存的递归属性，本函数与return_type各读一次操作数的类型时，
            非数值的嵌套（如`-(-(-p))`）每上升一层重算两遍（见.ai_changes/0.1/222二.7）。
        :return: C语义下的结果类型；无法按C的整型提升/浮点规则定型时返回None。
        """
        if self._op == "!":
            # 见上：C里`!`的结果恒为int的0/1，与操作数类型无关（不使用operand_type）
            return INT32
        info: Optional[tuple[int, bool]] = _fold_int_info(operand_type)
        if info is not None:
            bits, signed = _fold_promote(info)
            if (bits, signed) == info:
                # 已是提升后的宽度：C的运算类型就是它本身，保留其写法（uint/int/
                # size_t等别名与BinaryMathOp._c_arith_type同一口径）
                return operand_type
            # 整型提升：比int窄的类型（bool/int8/uint8/int16/uint16）一律为int32
            return _FOLD_INT_TYPE.get((bits, signed))
        if _fold_float_rank(operand_type) is not None:
            # 浮点的一元`+`/`-`在C里保持原类型（float32仍是float32）
            return operand_type
        return None

    @property
    def return_type(self) -> TypeName:
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        if self._call_op is not None:
            return self._call_op.return_type
        # 操作数的类型只求一次（见.ai_changes/0.1/222二.7与BinaryMathOp.return_type）：
        # 兜底路径（非基本数值类型，如ptr/类/泛型占位符）复用这一次读取的结果，
        # 否则非数值的嵌套（`-(-(-p))`）每上升一层读两遍，代价按2^链长增长
        operand_type: TypeName = self._expr_list[0].return_type
        arithmetic: Optional[TypeName] = self._c_arith_type(operand_type)
        if arithmetic is not None:
            return arithmetic
        return operand_type

    def _undefined_operator_error(self, operand_type: TypeName) -> CompilerException:
        """构造"操作数类型不支持本一元运算符"的报错（见.ai_changes/0.1/222）。

        `!`没有对应的魔术方法（LogicalNotOp的magic_method为None），原先按魔术
        方法名拼接会报出内部值：`Method C.None() is not defined.`——`None`不是
        用户写过的任何东西。改为与其他一元运算符报错同口径的明确文案（对照
        `Operator ~ is not defined for floating-point operands.`）；其余运算符
        仍报出可实现的魔术方法名（`Method C.__neg__() is not defined.`，对定义
        运算符重载有提示作用）。

        :param operand_type: 操作数的静态类型（基本类型在前置分支已返回）。
        :return: 要抛出的异常（由调用方raise，以沿用各自的位置信息）。
        """
        type_text: str = symbol_module.display_type_name(operand_type, self._symbol_table)
        if self._magic_method is None:
            return CompilerException(
                f"Operator {self._op} is not defined for {type_text} operands.", self._src_info)
        return CompilerException(
            f"Method {type_text}.{self._magic_method}() is not defined.", self._src_info)

    def set_call_op(self) -> None:
        """尝试将一元运算符转换为魔术方法调用（运算符重载）。

        检查操作数类型是否定义了对应的魔术方法：
        - 基本类型：直接使用 C 运算符，不做转换
        - 类类型定义了魔术方法：转换为 CallOp 调用
        - 类类型未定义魔术方法：抛出异常（措辞见_undefined_operator_error）
        """
        if self._expr_list[0].return_type is None:
            # 操作数的类型取不到（畸形表达式，如成员访问里混入冒号的`x.fo:o()`）：
            # 先校验操作数本身、由它给出真正的报错；原先直接把它当"未定义运算符"
            # 处理，拼类型名时以None调用display_type_name而抛AttributeError
            # （Python回溯、无位置，见.ai_changes/0.1/223五H6）
            self._expr_list[0].validate()
            raise CompilerException(
                f"Operator {self._op} is not defined for this operand.", self._src_info)
        if isinstance(self._expr_list[0].return_type, BaseTypeName):
            return
        # noinspection PyUnresolvedReferences
        if (isinstance(self._expr_list[0].return_type, ClassName)
                and self._expr_list[0].return_type.has_method(self._magic_method)):
            self._call_op = CallOp(self._src_info, self._symbol_table)
            caller_op: AttrOp = AttrOp(self._src_info, self._symbol_table)
            caller_op.set_caller(self._expr_list[0])
            caller_op.set_attr(self._magic_method)
            self._call_op.set_func(caller_op)
            self._call_op.set_returns(self._returns_list)
            return
        raise self._undefined_operator_error(self._expr_list[0].return_type)

    def set_expr(self, expr: Expression) -> None:
        super().set_expr(expr)
        self.set_call_op()

    def set_returns(self, returns: list[VariableName]) -> bool:
        self._returns_list = returns
        if self._call_op is not None:
            self._call_op.set_returns(returns)
        return self._call_op is not None

    def substitute(self, expr: dict[VariableName, "Expression"],
                   memo: Optional[dict[int, "Expression"]] = None) -> "Expression":
        if self._call_op is not None:
            return self._call_op.substitute(expr, memo)
        result = super().substitute(expr, memo)
        return result

    @property
    def tail_recursive_mark(self) -> Optional[str]:
        return self._call_op.tail_recursive_mark if self._call_op is not None else None

    def _wrapped_neg_text(self, operand_text: str) -> Optional[str]:
        """一元负号的"按无符号运算再转回"形式（见.ai_changes/0.1/221二.6）。

        与BinaryMathOp._wrapped_int_text同一理由：`-x`在x是该类型的最小值时
        溢出（C里是UB，-O0的UBSan直接panic），而折叠侧按提升后的类型回绕
        （`_fold`里的_fold_promote + _fold_int_value），两侧必须一致。

        整型的取负按**提升后**的类型（C的整型提升）运算：故用
        `(T)((UT)0 - (UT)x)`，T为提升后的类型、UT为它的同宽无符号类型。

        :param operand_text: 操作数的C文本。
        :return: 改写后的C文本；本运算符/本类型不适用时返回None（按原样生成）。
        """
        if self._op != "-":
            return None
        info: Optional[tuple[int, bool]] = _fold_int_info(self._expr_list[0].return_type)
        if info is None:
            return None
        bits, signed = _fold_promote(info)
        if not signed:
            # 无符号的取负在C里按2^N取模，本就没有UB
            return None
        target: BaseTypeName = INT32 if bits == 32 else INT64
        unsigned: BaseTypeName = _FOLD_INT_UNSIGNED[target]
        return (f"({target.name})(({unsigned.name})0 - ({unsigned.name})({operand_text}))")

    @property
    def text(self) -> str:
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        if self._call_op is not None:
            return self._call_op.text
        operand_text: str = self._expr_list[0].text
        wrapped: Optional[str] = self._wrapped_neg_text(operand_text)
        value_text: str = wrapped if wrapped is not None else f"{self._op}{operand_text}"
        if len(self._returns_list) == 1:
            return f"{self._returns_list[0].name} = {value_text};"
        return value_text

    def validate(self) -> None:
        super().validate()
        if self._op == "~" and _fold_float_rank(self._expr_list[0].return_type) is not None:
            # C不支持浮点的按位取反：原先只有操作数**值已知**（字面量或已知值的
            # 局部量）时才由折叠侧报出这条错误，形参等值未知的浮点操作数会一路
            # 生成`~f`交给C编译器，报"invalid argument type ... to unary
            # expression"（探针n04_bitnot_floatparam）。改为在validate里按静态
            # 类型统一报语言级错误，与折叠侧同一措辞（见.ai_changes/0.1/222二.2）
            raise CompilerException(
                "Operator ~ is not defined for floating-point operands.", self._src_info)
        # noinspection PyUnresolvedReferences
        if (isinstance(self._expr_list[0].return_type, ClassName)
                and not self._expr_list[0].return_type.has_method(self._magic_method)):
            raise self._undefined_operator_error(self._expr_list[0].return_type)


class PositiveOp(UnaryMathOp):
    """正号运算符 `+`，魔术方法 `__pos__`。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, "+", "__pos__")


class NegativeOp(UnaryMathOp):
    """负号运算符 `-`，魔术方法 `__neg__`。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, "-", "__neg__")


class BitNotOp(UnaryMathOp):
    """按位取反运算符 `~`，魔术方法 `__invert__`。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, "~", "__invert__")


class LogicalNotOp(UnaryMathOp):
    """逻辑非运算符 `!`，仅支持基本类型（无魔术方法）。"""

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, "!", None)


def _indent(text: Optional[str]) -> Optional[str]:
    """对多行文本每行添加一个制表符缩进，用于生成嵌套的 C 代码。

    Args:
        text: 需要缩进的文本，可为 None。

    Returns:
        缩进后的文本，如果输入为 None 或空字符串则返回 None。
    """
    if text is None:
        return None
    result = "\n".join(["\t" + line for line in text.split("\n")])
    return result if result != "" else None


class ConditionalOp(Operator):
    """三元条件运算符 `cond ? then : else`。

    编译为 C 的 if-else 语句块。自动推导两个分支的公共返回类型：
    基本类型取降级类型，类类型取公共父类。支持常量条件优化。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table, 3)
        self._temp_name: str = self._symbol_table.get_counter()
        self._type_name: Optional[TypeName] = None
        # 常量条件折叠后选中的分支（None表示未折叠，见optimize）
        self._folded: Optional[Expression] = None

    def as_async(self) -> "Expression":
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        return self

    def as_inline(self, inline_mapping: dict[str, str]) -> "Expression":
        # noinspection PyTypeChecker
        new_expr: ConditionalOp = super().as_inline(inline_mapping)
        new_expr._inline_mapping[self._temp_name] = self._symbol_table.get_counter()
        new_expr._temp_name = new_expr._inline_mapping[self._temp_name]
        return new_expr

    def check_tail_recursive(self, func_name: str) -> "Expression":
        new_expr = copy(self)
        new_expr._expr_list[1] = self._expr_list[1].check_tail_recursive(func_name)
        new_expr._expr_list[2] = self._expr_list[2].check_tail_recursive(func_name)
        return new_expr

    @property
    def front_text(self) -> Optional[str]:
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        if self._folded is not None:
            # 常量条件：只输出被选中的分支。本运算符的临时变量声明仍由head_text
            # 输出，故此处不能再声明一次
            return self._folded.front_text
        # 分支的局部变量声明不在此处输出（见head_text）：两个分支的C代码分别位于
        # if/else块内，若声明留在块内，语句层生成的释放语句会在块外引用它
        # 分支值写入结果临时变量后要对目标对象计一次数（见.ai_changes/0.1/209五）：
        # 消费方（返回值槽位、容器成员、另一个临时变量）一律按"存入即持有"处理、
        # 并在自己释放时递减，而本运算符原先只做裸赋值——三元求值把返回值多减了
        # 一次，对象在仍有引用时就被析构，随后对已释放内存的写使堆损坏
        # （探针p209s_tnI/tnH：返回string的函数里三元的一支是自递归调用时以
        # 0xC0000374终止）。判据与其它retain路径统一（见store_retain_text）
        temp_retain: str = store_retain_text(
            self._temp_name,
            LocalVariableName(self._src_info, self._temp_name, self._type_name))
        result: list[Optional[str]] = [
            self._expr_list[0].front_text,
            f"if ({self._expr_list[0].text}) {{",
            _indent(self._expr_list[1].front_text),
            f"\t{self._temp_name} = {self._expr_list[1].text};" + temp_retain,
            "} else {",
            _indent(self._expr_list[2].front_text),
            f"\t{self._temp_name} = {self._expr_list[2].text};" + temp_retain,
            "}"
        ]
        return "\n".join(list(filter(lambda x: x is not None, result)))

    @property
    def global_init_text(self) -> Optional[str]:
        result: str = "\n".join(filter(lambda x: x is not None, [
            self._expr_list[0].global_init_text,
            self._expr_list[1].global_init_text,
            self._expr_list[2].global_init_text
        ]))
        return result if result != "" else None

    @property
    def head_text(self) -> Optional[str]:
        # 本运算符与两个分支的临时变量都在语句层声明，不放在if/else块内：
        # 语句块为"最后一次使用"生成的释放语句位于块外，声明留在块内会超出作用域
        # （见.ai_changes/0.1/190）。
        # 用declaration_text而非type_name_pair_calling：后者不含结尾分号，
        # 与紧随其后的下一条声明连成 `T *x T2 y;` 而无法编译；且对象类型
        # 缺少`= NULL`初值时，异常路径上的清理代码会按`if (var)`把栈上的
        # 垃圾值当作有效对象
        temp_name_decl = LocalVariableName(self._src_info, self._temp_name, self._type_name).declaration_text
        return "\n".join(filter(lambda x: x is not None, [
            temp_name_decl,
            self._expr_list[0].head_text,
            self._expr_list[1].head_text,
            self._expr_list[2].head_text
        ]))

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Expression":
        new_expr = copy(self)
        new_expr._expr_list[0] = self._expr_list[0].instantiation(type_args)
        new_expr._expr_list[1] = self._expr_list[1].instantiation(type_args)
        new_expr._expr_list[2] = self._expr_list[2].instantiation(type_args)
        new_expr._type_name = self._type_name.instantiation(type_args)
        return new_expr

    @property
    def is_const(self) -> bool:
        if isinstance(self._expr_list[0], Literal) and self._expr_list[0].value is not None:
            if self._expr_list[0].value:
                return self._expr_list[1].is_const
            return self._expr_list[2].is_const
        return False

    def optimize(self) -> "Expression":
        optimized = super().optimize()
        if optimized._folded is not None:
            # 已折叠过（optimize可能被多次调用）：保持首次的结果
            return optimized
        if isinstance(optimized._expr_list[0], Literal) and optimized._expr_list[0].value is not None:
            # 常量条件折叠为被选中的分支。不返回该分支本身，而是记下它并由本运算符
            # 代为输出：语句块为"最后一次使用"生成的释放语句是按折叠前的表达式登记的
            # （finish先于optimize），直接替换会使本运算符与分支的临时变量失去声明，
            # 释放语句引用到未声明的变量而无法编译（见.ai_changes/0.1/190）
            optimized._folded = optimized._expr_list[1] if optimized._expr_list[0].value \
                else optimized._expr_list[2]
        return optimized

    @property
    def release_text(self) -> Optional[str]:
        return refcount_release_text(
            self._temp_name, f"free({self._temp_name});")
        return "\n".join(result)

    @property
    def return_type(self) -> TypeName:
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        return self._type_name

    def set_expr_cond(self, expr: "Expression") -> None:
        """设置条件表达式（即 cond ? then : else 中的 cond）。

        Args:
            expr: 条件表达式（必须是基本类型/布尔类型）。
        """
        self._expr_list[0] = expr

    def set_expr_else(self, expr: "Expression") -> None:
        """设置 else 分支表达式，并自动推导返回类型。

        Args:
            expr: else 分支的表达式。
        """
        self._expr_list[2] = expr
        self._type_name = self._get_return_type()

    def set_expr_then(self, expr: "Expression") -> None:
        """设置 then 分支表达式，并自动推导返回类型。

        Args:
            expr: then 分支的表达式。
        """
        self._expr_list[1] = expr
        self._type_name = self._get_return_type()

    @property
    def tail_recursive_mark(self) -> Optional[str]:
        result: list[Optional[str]] = list(filter(lambda x: x is not None, [self._expr_list[1].tail_recursive_mark,
                                                                            self._expr_list[2].tail_recursive_mark]))
        return result[0] if len(result) > 0 else None

    @property
    def text(self) -> str:
        if not self.is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        if self._folded is not None:
            # 常量条件折叠：值取自被选中的分支，本运算符的临时变量不再被赋值
            return self._folded.text
        return self._temp_name

    @property
    def used_variables(self) -> set[VariableName]:
        return set.union(
            self._expr_list[0].used_variables,
            self._expr_list[1].used_variables,
            self._expr_list[2].used_variables,
            {LocalVariableName(self._src_info, self._temp_name, self._type_name)}
        )

    def validate(self) -> None:
        super().validate()
        if not isinstance(self._expr_list[0].return_type, BaseTypeName):
            raise CompilerException(
                f"Type {symbol_module.display_type_name(self._expr_list[0].return_type, self._symbol_table)} "
                f"(expression: {self._expr_list[0].text}) "
                f"is not a base type.", self._src_info)
        if not self._expr_list[1].return_type.convertible_to(self._type_name, self._symbol_table.symbols):
            raise CompilerException(
                f"Type {symbol_module.display_type_name(self._expr_list[1].return_type, self._symbol_table)} "
                f"(expression: {self._expr_list[1].text}) "
                f"can not convert to "
                f"{symbol_module.display_type_name(self._type_name, self._symbol_table)}.", self._src_info)
        if not self._expr_list[2].return_type.convertible_to(self._type_name, self._symbol_table.symbols):
            raise CompilerException(
                f"Type {symbol_module.display_type_name(self._expr_list[2].return_type, self._symbol_table)} "
                f"(expression: {self._expr_list[2].text}) "
                f"can not convert to "
                f"{symbol_module.display_type_name(self._type_name, self._symbol_table)}.", self._src_info)

    def _get_return_type(self) -> Optional[TypeName]:
        """推导条件表达式的返回类型。

        基本类型之间取 base_type_degrade（降级到较大类型），
        类类型之间取 shared_parent（公共父类），
        混合类型无法推导则抛出异常。

        Returns:
            推导出的类型，如果任一分支还未设置则返回 None。
        """
        if self._expr_list[1] is None or self._expr_list[2] is None:
            return None
        if isinstance(self._expr_list[1].return_type, BaseTypeName) and \
                isinstance(self._expr_list[2].return_type, BaseTypeName):
            return base_type_degrade(self._expr_list[1].return_type, self._expr_list[2].return_type)
        if isinstance(self._expr_list[1].return_type, ClassName) and \
                isinstance(self._expr_list[2].return_type, ClassName):
            return self._expr_list[1].return_type.shared_parent(self._expr_list[2].return_type)
        raise CompilerException("The branches of conditional operator have not shared $parent type.", self._src_info)


class BraceRef(ValueRef):
    """字典/集合字面量表达式（0.2的`{...}`字面量，见versions_dev_plan_zh.md"语法"）。

    字面量本身是**语法糖**：期望类型已知的位置（变量声明、赋值目标、类静态
    属性初值）由statement.infer_brace_literal_type把它**整体替换**为
    "viola.util.hashmap工厂调用+链式put/add"的调用链表达式（见expand_brace_
    literal）；替换后本节点从表达式树上消失，类型检查与代码生成走既有调用链。
    键/值元素类型不做推断（与数组字面量的关键区别）：dict/set是库类，`{}`
    无法从元素推出完整类型，故期望类型未知（auto声明等）时本节点留存到类型
    检查，return_type/text按定向文案报错。未消解残留被遍历类方法（validate/
    optimize/used_variables等）触到时按子表达式传播，语义与替换后的调用链一致。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table)
        # None=空字面量（形态由期望类型消解）；True=字典形态；False=集合形态
        self._is_dict: Optional[bool] = None
        self._pairs: list[tuple[Expression, Expression]] = []
        self._items: list[Expression] = []
        self._is_finished: bool = False

    def add_pair(self, key: Expression, value: Expression) -> None:
        """登记一个键值对（命令CALL BRACE_ADD_PAIR：键先入栈、值后入栈）。"""
        if self._is_finished or self._is_dict is False or len(self._items) > 0:
            raise InternalCompilerException("BraceRef can not take a pair item", self._src_info)
        self._is_dict = True
        self._pairs.append((key, value))

    def add_item(self, item: Expression) -> None:
        """登记一个集合元素（命令CALL BRACE_ADD_ITEM）。"""
        if self._is_finished or self._is_dict is True or len(self._pairs) > 0:
            raise InternalCompilerException("BraceRef can not take a bare item", self._src_info)
        self._is_dict = False
        self._items.append(item)

    def finish(self) -> None:
        """完成构建（命令CALL FINISH）。"""
        if self._is_finished:
            raise InternalCompilerException("BraceRef is already finished", self._src_info)
        self._is_finished = True

    @property
    def is_dict_form(self) -> Optional[bool]:
        """字面量形态：None=空；True=字典（键:值对）；False=集合（裸元素）。"""
        return self._is_dict

    @property
    def pairs(self) -> list[tuple[Expression, Expression]]:
        """字典形态的键值对（按源码顺序）。"""
        return self._pairs

    @property
    def items(self) -> list[Expression]:
        """集合形态的元素（按源码顺序）。"""
        return self._items

    def _unresolved_error(self) -> CompilerException:
        return CompilerException(
            "A brace literal needs an explicit dict/set type to build against: write the "
            "type on the declaration (auto is not supported for brace literals).",
            self._src_info)

    @property
    def return_type(self) -> TypeName:
        raise self._unresolved_error()

    @property
    def text(self) -> str:
        raise self._unresolved_error()

    def as_async(self) -> "BraceRef":
        return self

    @property
    def global_init_text(self) -> Optional[str]:
        return None

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Expression":
        new_expr: BraceRef = copy(self)
        new_expr._pairs = [(key.instantiation(type_args), value.instantiation(type_args))
                           for key, value in self._pairs]
        new_expr._items = [item.instantiation(type_args) for item in self._items]
        return new_expr

    def optimize(self) -> "Expression":
        for index, (key, value) in enumerate(self._pairs):
            self._pairs[index] = (key.optimize(), value.optimize())
        for index, item in enumerate(self._items):
            self._items[index] = item.optimize()
        return self

    @property
    def release_text(self) -> Optional[str]:
        return None

    def substitute(self, exprs: dict[VariableName, "Expression"],
                   memo: Optional[dict[int, "Expression"]] = None) -> "Expression":
        if memo is None:
            memo = {}
        if id(self) in memo:
            return memo[id(self)]
        new_expr: BraceRef = copy(self)
        memo[id(self)] = new_expr
        new_expr._pairs = [(key.substitute(exprs, memo), value.substitute(exprs, memo))
                           for key, value in self._pairs]
        new_expr._items = [item.substitute(exprs, memo) for item in self._items]
        return new_expr

    @property
    def used_variables(self) -> set[VariableName]:
        result: set[VariableName] = set()
        for key, value in self._pairs:
            result |= key.used_variables | value.used_variables
        for item in self._items:
            result |= item.used_variables
        return result

    def validate(self) -> None:
        for key, value in self._pairs:
            key.validate()
            value.validate()
        for item in self._items:
            item.validate()


class UpdateExpr(Expression):
    """复制并更新表达式 `obj => { .prop = val, [idx] = val }`。

    不修改原有对象，而是先 malloc + memcpy 创建一个副本，
    再在副本上逐条应用指定的属性/元素修改，最终返回新对象。
    语法：`=>` 左侧为源对象，`{}` 内为一条或多条更新项。

    下标/切片更新项对应`__setitem__`调用，其返回值为新对象（函数式更新），
    故各更新项串接在同一个"当前对象"临时变量上：副本先生成，其后每一条
    下标/切片更新项以当前对象为接收者、把返回的新对象写回当前对象，
    属性更新项则直接修改当前对象（见.ai_changes/0.1/134）。
    """

    def __init__(self, src_info: SourceInfo, symbol_table: SymbolTable) -> None:
        super().__init__(src_info, symbol_table)
        self._is_finished: bool = False
        self._src_expr: Optional[Expression] = None
        self._expr_list: list[tuple[Optional[Expression], Expression]] = []
        self._expr_loc: list[SourceInfo] = []
        self._temp_name: str = self._symbol_table.get_counter()
        # 下标/切片更新项的返回值临时变量：先写入该变量，再串接回结果临时变量，
        # 避免同一个变量既作接收者又作返回目标（别名）
        self._work_name: str = self._symbol_table.get_counter()
        # 源表达式的值临时变量：函数调用等表达式作为值使用时其返回值不会落入
        # 临时变量（text为NULL），需先物化到该变量再复制（见.ai_changes/0.1/137）
        self._src_temp_name: str = self._symbol_table.get_counter()
        self._src_temp_returns: Optional[list[VariableName]] = None
        # 本表达式作为**另一个更新式的源**时的返回值目标（见set_returns与
        # front_text末尾的转移，.ai_changes/0.1/253二.10）：链式更新
        # `(p => {...}) => {...}`的内层更新原先不支持返回槽位，
        # _materialize_src因而失败、外层属性项的接收者退回内层表达式本身，
        # 内层更新按外层每个属性项各渲染一遍（副作用重复、中间副本泄漏）
        self._returns_list: Optional[list[VariableName]] = None
        # 更新链的异常快照（见front_text与.ai_changes/0.1/239五）：链上任意一项上报
        # 或抛出异常后，其余各项不再求值（与"NULL下标不进行求值"同一口径，同时
        # 避免后续项在陈旧/空游标上继续执行）。两个及以上更新项时才使用。
        self._chain_exc_name: str = self._symbol_table.get_counter()
        self._is_async: bool = False
        self._inline_mapping: dict[str, str] = {}

    def _materialize_src(self) -> Optional[list[VariableName]]:
        """把源表达式的值物化到源临时变量。

        源表达式作为值使用时其返回值不会自动落入临时变量（如函数调用，此时其
        text为NULL），直接作为memcpy的源会从NULL复制（见.ai_changes/0.1/137）。
        与声明语句一致：先以源临时变量作为该表达式的返回值目标，使求值代码
        把结果写入源临时变量。直接值表达式（变量引用、字面量、数组/元组字面量
        等ValueRef）的text本身即有效的值表达式，且不受返回值目标影响，无需物化。

        :return: 源临时变量的返回值列表；源表达式的值不经过源临时变量时为None。
        """
        if _is_direct_value_expression(self._src_expr):
            return None
        if self._src_temp_returns is None:
            # 以全局变量名引用：内联复制时不重命名，与head_text中的声明一致
            # （与_copy_ref同理）
            self._src_temp_returns = [GlobalVariableName(
                self._src_info, [], self._src_temp_name, self._src_expr.return_type)]
        return self._src_temp_returns if self._src_expr.set_returns(self._src_temp_returns) else None

    def _src_value_text(self) -> str:
        """获取源表达式的值文本（物化后的临时变量名，或源表达式自身的值文本）。"""
        returns: Optional[list[VariableName]] = self._materialize_src()
        return returns[0].name if returns is not None else self._src_expr.text

    def set_returns(self, returns: list[VariableName]) -> bool:
        """把更新式的结果交到返回目标（见_returns_list与.ai_changes/0.1/253二.10）。

        更新式严格返回一个值（源对象的副本），故只接受单目标；多目标（元组
        解包形状）返回False，由调用方按"不是返回槽位表达式"处理。成功后
        front_text末尾把最终结果临时量**另持一次**复制给目标（不转移所有权：
        结果临时量仍由语句级的临时量释放逻辑收回），保证两侧各有一份计数。
        """
        if returns is None or len(returns) != 1:
            return False
        self._returns_list = returns
        return True

    @property
    def has_async_wait(self) -> bool:
        """源或任一更新项内部立即等待了异步任务（见.ai_changes/0.1/251二.3）。"""
        if self._src_expr is not None and self._src_expr.has_async_wait:
            return True
        return any(expr is not None and expr.has_async_wait
                   for _, expr in self._expr_list)

    def _src_temp_release_lines(self) -> list[str]:
        """获取源对象"本表达式持有的那一份计数"的释放文本。

        源表达式是函数调用等非值表达式时，其返回值由_src_temp_name承载
        （见_materialize_src），该对象的一份计数由本表达式持有：复制（或空更新
        块的"沿用源对象并另持一次"）之后源本身已不再被本表达式需要，须在此归还
        （归零即析构）。与ArrayConvertExpr对同一情形的处置同款（见其front_text
        中`if (源临时量) { free_text }`一段）；改前更新表达式**没有**这段，
        `mk() => { .v = 3; }`每轮泄漏一个源对象（实测40字节/轮，见.ai_changes/0.1/
        243五·7）。

        源是**转交所有权的直接值**（数组/元组字面量、嵌套转换器的结果，判据与
        ArrayConvertExpr.front_text的elif分支同款，见233轮修复）时同样须归还：
        它把新对象的那一份计数交给本表达式，而复制只是借用——memcpy浅拷贝与源
        共享数据区，副本在首个下标/切片更新项处只被free（结构体），源的数据区
        此后不再被引用；空更新块的"沿用源+另持一次"路径下源计数为2，归还一次后
        结果持有剩余的一份。改前只有物化源被归还，字面量源不归还——
        `[1, 2, 3] => { [0] = 7; }`每次泄漏一个字面量容器（实测52字节：40字节
        结构体+12字节数据区，ASan/LSan探针runtime_test_project；二分定位其为
        ≤268轮就存在的前置缺陷，见.ai_changes/0.1/269.txt五·269-D4）。释放排在正文
        末尾（全部更新项之后），此时memcpy副本已被free、不再引用源的数据区，
        按计数释放（归零析构、连带释放数据区）是安全的。

        **判据必须与head_text的声明同一份**：_materialize_src在源表达式不支持
        返回槽位时（成员读取`this.data`这类）返回None，但_src_temp_returns已被
        建好——只按"_src_temp_returns不为None"判断会给出引用**未声明变量**的释放
        文本（实测`r = this.data => { [-1] = v };`在indexing_matrix族生成
        `use of undeclared identifier '$$_507'`而整条编不过），故此处照
        head_text的写法再问一次_materialize_src（幂等）。

        与空源守卫的关系：正文整体位于"源非空"守卫内，故本段只对非空源执行；
        `if (临时量)`再加一层防御（数组的NULL是合法空值，其守卫判据不同）。
        """
        if self._materialize_src() is not None:
            temp = LocalVariableName(self._src_info, self._src_temp_name,
                                     self._src_expr.return_type)
            return [f"if ({temp.name}) {{ {temp.free_text} }}"]
        if self._src_expr.transfers_ownership:
            # 转交所有权的直接值源（见docstring）：字面量的临时变量不经
            # declared_temporaries登记、不进入语句的临时变量释放，只有本处归还
            src_temp = LocalVariableName(self._src_info, self._src_expr.text,
                                         self._src_expr.return_type)
            return [f"if ({src_temp.name}) {{ {src_temp.free_text} }}"]
        return []

    def _attr_old_name(self, index: int) -> str:
        """获取第index个属性更新项的"旧值"暂存变量名（见front_text）。

        名字由结果临时变量名加项序号派生（如`$$_44$$_old0`），因而**稳定**：
        声明在head_text、赋值与归还在front_text，两处必须一致，按渲染现场现取
        名字会让两处对不上（同一表达式渲染两次也会给出两个不同的名字）。
        """
        return f"{self._temp_name}$$_old{index}"

    def _attr_update_type(self, attr_expr: Expression) -> TypeName:
        """获取属性更新项的成员类型。

        与front_text取attr_type的写法**逐字相同**：head_text要按同一判据声明
        "旧值"暂存变量，两处必须给出同一个答案（多一层防御性判断就会让一边声明、
        另一边不声明或反之）。属性表里查不到时同样抛错——那是解析期就该报出的
        错误路径，编译不会走到生成C。
        """
        return attr_expr.caller.return_type.properties[attr_expr.attr].type

    def _needs_attr_old_temp(self, attr_expr: Expression) -> bool:
        """判断某个属性更新项是否需要"旧值"暂存变量（见front_text）。

        判据与_copy_lines对成员的retain一致（见front_text）：类型计引用计数就
        需要——要在覆盖前把副本持有的那一份存下来并归还。
        """
        return type_holds_object(self._attr_update_type(attr_expr))

    @property
    def source(self) -> Optional[Expression]:
        """获取被复制更新的源表达式（`=>` 左侧），尚未设置时为None。"""
        return self._src_expr

    def _src_ref(self) -> Expression:
        """获取源表达式的值引用（物化后的临时变量，或源表达式自身）。"""
        returns: Optional[list[VariableName]] = self._materialize_src()
        if returns is None:
            return self._src_expr
        return VariableRef(self._src_info, self._symbol_table, returns[0])

    def _copy_ref(self) -> VariableRef:
        """获取指向副本临时变量的引用（下标/切片更新项的接收者）。

        该临时变量由编译器生成（非用户变量）：以全局变量名引用，使其在内联
        复制时不被重命名（重命名会与head_text中的声明不一致），且不会为其
        插入释放语句（其对象的生命周期由结果临时变量负责）。
        """
        return VariableRef(self._src_info, self._symbol_table,
                           GlobalVariableName(self._src_info, [], self._temp_name,
                                              self._src_expr.return_type))

    def _check_src_is_value(self, src_info: SourceInfo) -> None:
        """校验`=>`左侧是值而不是类型名（见.ai_changes/0.1/224二.5）。

        `类名 => { .成员 = 值; }`（如`Counter => { .total = 9; };`）左侧是
        TypeRef/ClassRef：类名不是值，源临时变量从未物化出对象，生成的C把类型名
        当表达式（`$$_17->total = main$Counter->total;`），C阶段报
        `unexpected type name ...: expected expression`。而这正是静态成员被拒
        （`Counter.total = 9;`）时错误信息**推荐**的改写（见.ai_changes/0.1/223五H7），
        用户照着改反而编不过。

        按.ai_changes/0.1/224二.5的答复，静态成员在本版本不可写，此形状直接报错并
        说明原因，不再推荐一个不成立的写法。
        :param src_info: 报错位置（更新项所在处）。
        """
        if not isinstance(self._src_expr, (ClassRef, TypeRef)):
            return
        cls_name: str = symbol_module.display_type_name(
            self._src_expr.return_type, self._symbol_table)
        raise CompilerException(
            f"The object update form needs a value on the left of \"=>\", but \"{cls_name}\" is "
            f"a class name (a class name is not a value). Static members are read-only in this "
            f"version: \"{cls_name}.member\" can be read but not assigned (write through an "
            f"instance member or a cpart block instead).", src_info)

    def add_item(self, index: list[Expression], value: Expression) -> None:
        """添加一项下标更新 `[idx] = value`。

        转换为 __setitem__ 方法调用。

        Args:
            index: 索引表达式列表。
            value: 新值表达式。

        Raises:
            CompilerException: 表达式已完成后调用，或源对象不是类类型。
        """
        if self._is_finished:
            raise CompilerException("Operator is finished", self._src_info)
        self._check_src_is_value(value.src_info)
        if not isinstance(self._src_expr.return_type, ClassName):
            raise CompilerException(
                f"Type {symbol_module.display_type_name(self._src_expr.return_type, self._symbol_table)} "
                f"(expression: {self._src_expr.text}) "
                f"is not a class.", self._src_info)
        attr_expr = AttrOp(self._src_info, self._symbol_table)
        # 接收者为副本临时变量（front_text中先生成副本，见该属性）
        attr_expr.set_caller(self._copy_ref())
        attr_expr.set_attr("__setitem__")
        call_op = CallOp(self._src_info, self._symbol_table)
        for i in index:
            call_op.add_arg(i, None)
        call_op.add_arg(value, None)
        call_op.set_func(attr_expr)
        # __setitem__返回新对象，先写入游标临时变量（front_text再串接回结果临时变量）
        call_op.set_returns([LocalVariableName(self._src_info, self._work_name, self._src_expr.return_type)])
        if self._is_async:
            call_op = call_op.as_async()
        self._expr_list.append((None, call_op))
        self._expr_loc.append(value.src_info)

    def add_property(self, property_name: str, expr: Expression) -> None:
        """添加一项属性更新 `.prop = value`。

        Args:
            property_name: 属性名。
            expr: 新值表达式。

        Raises:
            CompilerException: 表达式已完成、源对象不是类类型、或属性不存在。
        """
        if self._is_finished:
            raise CompilerException("Operator is finished", self._src_info)
        self._check_src_is_value(expr.src_info)
        if not isinstance(self._src_expr.return_type, ClassName):
            raise CompilerException(
                f"Type {symbol_module.display_type_name(self._src_expr.return_type, self._symbol_table)} "
                f"(expression: {self._src_expr.text}) "
                f"is not a class.", self._src_expr.src_info)
        # noinspection PyUnresolvedReferences
        if property_name not in self._src_expr.return_type.properties:
            raise CompilerException(
                f"Property {property_name} is not defined in class "
                f"{symbol_module.display_type_name(self._src_expr.return_type, self._symbol_table)}.",
                expr.src_info)
        # 只读成员不可更新（见.ai_changes/0.1/209二.4）：`viola.lang.slice` 的
        # start/end/step 在初始化（切片字面量）之后只读——改动它们而不改
        # hasStart/hasEnd（两个"是否写出"标志）会让切片的下界/上界判定与写出的
        # 边界不一致。只读标志由类型定义给出（见symbol.py的PropertyVariableName）
        prop = self._src_expr.return_type.properties.get(property_name)
        if prop is not None and getattr(prop, "is_read_only", False):
            raise CompilerException(
                f"Cannot assign to read-only member '{property_name}' of "
                f"{symbol_module.display_type_name(self._src_expr.return_type, self._symbol_table)}.",
                expr.src_info)
        if prop is not None:
            # 值是重载名占位（`.f = ov;`）时按成员的声明类型解出具体重载：
            # 更新式的成员槽位与声明/赋值语句同一口径（见.ai_changes/0.1/45
            # 二.11；AssignStmt.resolve_deferred_value_overloads）。解析必须在
            # _check_member_assignable读取值的类型之前进行，否则取用未解出的
            # 占位会报"重载名不能当值用"（见探索发现o9c_update）。
            deferred: Expression = expr
            while isinstance(deferred, BracketsOp):
                # 括号只改变书写结合方式：`.f = (ov);`与`.f = ov;`同一语义
                deferred = deferred.inner_expression
            if isinstance(deferred, DeferredOverloadRef):
                func: Optional[FunctionName] = deferred.match_declared_type(prop.type)
                if func is not None:
                    deferred.resolve_to(func)
            elif isinstance(deferred, AttrOp):
                # 方法是重载（`.f = C.pick;`）时同样按成员的声明类型选定
                # （见.ai_changes/0.1/46二.2(b)）：判据与声明/赋值语句一致，
                # 选不出则由_check_member_assignable之后的取用点报候选表
                deferred.resolve_method_value_by_declared_type(prop.type)
            self._check_member_assignable(expr, prop.type, expr.src_info)
            # 值的适配（与变量声明/赋值、实参同一入口，见convert_array_argument）：
            # 数组/元组值的元素（成员）类型与目标不同时按目标类型**逐元素转换**
            # 出新数组/新元组，元组字面量与数组字面量则按目标类型改写。改前这里
            # 直接把值按成员类型写进副本的成员槽位，元素类型不同时只是把同一块
            # 内存按目标宽度重解释——`h => { .d = [7, 8, 9]; }`（d为int64[]）
            # 静默得到错值（int32元素按int64读，实测sum=7683043908440707421，
            # 应为24，见.ai_changes/0.1/243五·7）。转换在类型检查**之后**做：
            # 检查要按用户写的那个值报错（转换后的类型恒等于目标类型，检查会失效）
            expr = convert_array_argument(expr, prop.type, self._symbol_table)
        attr_op = AttrOp(self._src_info, self._symbol_table)
        # 接收者为源表达式的值引用：源表达式已在front_text中物化到源临时变量，
        # 直接以源表达式为接收者会使其被求值两次（见.ai_changes/0.1/137）
        attr_op.set_caller(self._src_ref())
        attr_op.set_attr(property_name)
        self._expr_list.append((attr_op, expr))
        self._expr_loc.append(expr.src_info)

    def _check_member_assignable(self, value: Expression, member_type: TypeName,
                                 src_info: SourceInfo) -> None:
        """校验对象更新式里的属性项"值→成员"可赋值（见.ai_changes/0.1/224五的agHunt224实证）。

        更新式的属性项（`obj => { .成员 = 值; }`）是对**已有声明类型**的成员槽位写值，
        与声明语句/赋值语句同一件事，但原先完全不做可赋值性检查：
        `c => { .v = "s"; }`（int32成员←string）生成的C在C编译器阶段报
        `incompatible pointer to integer conversion`；
        `c => { .f = twoArgs; }`（函数类型成员←签名不符的函数值）静默接受，随后按
        **声明的签名**强转调用，运行期以垃圾listener解引用崩溃（实测
        `panic: member access within null pointer of type 'viola$threads$Listener'`）。
        判据与其它赋值处一致（type_is_fully_concrete + convertible_to、报错文案与
        display_type_name源码名）；数组/元组的逐元素转换不另做——转换在本形式里没有
        插入点，`convertible_to`放行的（如`int32[]`→`int64[]`）行为与改前一致。
        :param value: 更新项的值表达式。
        :param member_type: 成员的声明类型。
        :param src_info: 报错位置（更新项所在处）。
        """
        value_type: TypeName = value.return_type
        if not type_is_fully_concrete(value_type) or not type_is_fully_concrete(member_type):
            return
        if isinstance(value, TupleRef) and isinstance(member_type, TupleTypeName):
            # 成员槽位是元组类型、值是元组字面量：与声明/赋值语句同一口径，按成员
            # 逐个报出签名不符者（见.ai_changes/0.1/46二.7(e)；成员个数不同时不报，
            # 由下面的整体检查给出"整个值不能赋给目标"）
            value.check_member_assignability(member_type.types)
        if value_type.convertible_to(member_type, self._symbol_table.symbols):
            return
        raise CompilerException(
            f"{symbol_module.display_type_name(value_type, self._symbol_table)} cannot be assigned to "
            f"{symbol_module.display_type_name(member_type, self._symbol_table)}.", src_info)

    def as_async(self) -> "Expression":
        new_expr: UpdateExpr = copy(self)
        new_expr._is_async = True
        # 异步转换须传给内部表达式：源表达式与各更新项的下标/切片调用在解析
        # 阶段创建（add_item中的_is_async判断早于本方法），不转换则async语句
        # 会按同步执行（见.ai_changes/0.1/142）。
        # 更新项为内置数组类型的方法（__setitem__）时同样异步执行：其$async包装
        # 由编译器生成（见.ai_changes/0.1/146），不再需要保持同步
        new_expr._src_expr = self._src_expr.as_async()
        new_expr._expr_list = [
            (x[0], x[1].as_async() if x[0] is None else x[1])
            for x in self._expr_list
        ]
        return new_expr

    def _async_wait_lines(self, expr: Expression, returns: Optional[list[VariableName]]) -> list[str]:
        """生成异步表达式"入队后立即等待并取回返回值"的代码（见.ai_changes/0.1/142）。

        :param expr: 已异步化的调用表达式。
        :param returns: 返回值目标（其值由返回元组承载）；无返回值目标时不生成复制。
        :return: 需要输出的代码行（非异步表达式返回空列表）。
        """
        return expr.async_wait_lines(returns)

    def as_inline(self, inline_mapping: dict[str, str]) -> "Expression":
        # noinspection PyTypeChecker
        new_expr: UpdateExpr = super().as_inline(inline_mapping)
        for i, (expr1, expr2) in enumerate(self._expr_list):
            if expr1 is not None:
                expr1 = expr1.as_inline(new_expr._inline_mapping)
                new_expr._inline_mapping = expr1.inline_mapping
            expr2 = expr2.as_inline(new_expr._inline_mapping)
            new_expr._expr_list[i] = (expr1, expr2)
        new_expr._src_expr = self._src_expr.as_inline(inline_mapping)
        new_expr._inline_mapping = new_expr._src_expr.inline_mapping
        return new_expr

    def check_tail_recursive(self, func_name: str) -> "Expression":
        return self

    def finish(self) -> None:
        """标记更新项收集完毕，之后不能再添加新的更新项。"""
        self._is_finished = True

    @property
    def front_text(self) -> Optional[str]:
        if not self._is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        # 源表达式的值先求值（必要时物化到源临时变量）：函数调用等表达式作为值
        # 使用时其返回值不会落入临时变量，其text为NULL，不先求值会使memcpy
        # 从NULL复制（见.ai_changes/0.1/137）
        src_value_text: str = self._src_value_text()
        src_front_text: Optional[str] = self._src_expr.front_text
        lines0: list[str] = list(map(lambda x: x[0].front_text, filter(lambda x: x[0] is not None, self._expr_list)))
        # 副本先于各更新项生成：下标/切片更新项（__setitem__）以副本为接收者
        # （原先副本在更新项之后生成，会把刚写入的修改覆盖掉，见.ai_changes/0.1/134）
        new_src_lines: list[str] = self._copy_lines(src_value_text)
        # 源是临时量（函数调用等物化到_src_temp_name的表达式）时归还本表达式
        # 持有的那一份计数：副本已各自retain过成员（或空更新块另持了源对象
        # 一次），此后不再需要源本身。改前不归还——`mk() => { .v = 3; }`不论是
        # 声明形式还是语句形式，每轮泄漏一个源对象（实测40字节/轮×2000轮，
        # 见.ai_changes/0.1/243五·7）。释放排在正文末尾（在源非空守卫内，见下）
        src_temp_release: list[str] = self._src_temp_release_lines()
        # 每条更新项的求值代码与其作用代码必须相邻：下标/切片更新项的作用是把
        # __setitem__返回的新对象串接回结果临时变量，若把所有更新项的求值代码
        # 集中在前，后一项的接收者仍是未串接的旧对象，前一项的修改会丢失。
        # 副本与更新项一起构成"源非空"时才执行的正文（见下方D3b的守卫）
        body_lines: list[str] = list(new_src_lines)
        # 更新链的异常快照（见.ai_changes/0.1/239五与__init__的_chain_exc_name）：
        # 两个及以上更新项时在链开始前记下$$exc，第2项起逐项以"$$exc仍是快照值"
        # 为守卫。链上任意一项上报（NULL下标/被调方抛异常/实参求值失败）都会让
        # $$exc变化，其余各项因此不再求值——改前它们照常执行：游标已被前一项的
        # 调用跳过而未更新（NULL或陈旧值）时，下一项在空接收者上继续执行，
        # 多更新项的形状实测堆破坏（0xC0000374，见探针x19a/x19c/x24）。相对比较
        # （而不是"$$exc == NULL"）使catch体内$$exc已持有异常时链照常执行。
        chain_guard: Optional[str] = None
        if len(self._expr_list) > 1:
            body_lines.append(f"{self._chain_exc_name} = $$exc;")
            chain_guard = f"$$exc == {self._chain_exc_name}"
        # 副本是否已被新对象取代（见_copy_release_lines）
        copy_released: bool = False
        for index, x in enumerate(self._expr_list):
            item_lines: list[str] = []
            if x[0] is None and index > 0:
                # 后续下标/切片更新项：调用被守卫跳过（下标为零值等）时返回值槽位
                # 必须保持零值——本槽位在串接处被无条件采纳（self._temp_name = 槽位），
                # 不先置零的话**上一次**调用的结果会被再次采纳，而它刚在上一项末尾
                # 被释放，采纳后即悬空指针（实测多更新项+零值下标时堆破坏
                # 0xC0000374，见.ai_changes/0.1/239五的x19a/x19c）。置零放在调用
                # （front_text）之前，对成功的调用无影响（各被调方都会写返回值槽位）。
                # 首项不需置零：槽位声明处即为零值。
                item_lines.append(f"{self._work_name} = NULL;")
            if x[1].front_text is not None:
                item_lines.append(x[1].front_text)
            if x[0] is None:
                # 下标/切片更新项：异步调用须在串接之前等待并取回新对象
                item_lines += self._async_wait_lines(x[1], x[1].returns_list)
            if x[0] is not None:
                # 属性写入按属性类型转换：类类型接收子类值时补显式C转换
                # （见.ai_changes/0.1/159）
                attr_prop = x[0].caller.return_type.properties[x[0].attr]
                attr_type: TypeName = self._attr_update_type(x[0])
                # 字段名按成员名的改名形式书写（与结构体字段定义处一致；成员名与
                # C关键字同名时要加后缀，见.ai_changes/0.1/209）
                attr_target: str = f"{self._temp_name}->{getattr(attr_prop, 'c_self_name', x[0].attr)}"
                if self._needs_attr_old_temp(x[0]):
                    # 副本在_copy_lines里对每个对象成员retain过一次（"副本持有其
                    # 成员"），本次覆盖要把那一份计数归还——改前只写不归还，副本
                    # 一被释放就泄漏旧值（WSL+LSan与Windows+_heapwalk实测同步、
                    # 完全线性：字面量串48B/次、堆串的结构体与数据区一起漏，
                    # 见.ai_changes/0.1/229五.1）。归还后旧值仍由**源对象**持有
                    # （副本的那一份是额外的），故不会被提前释放。
                    # 旧值先存进临时量、赋值完成后再归还：值表达式可能读副本自己的
                    # 这个成员（如`.a = .a + "x"`），先归还会把（可能唯一的）持有者
                    # 递减到0；先存后还则求值阶段旧值仍在。旧值与新值是同一对象时
                    # （`.a = .a`）也成立：新值被retain一次、旧值被归还一次，净额
                    # 仍是一份。
                    # 判据与_copy_lines的retain完全一致（只看类型是否计引用计数，
                    # 不看unsafe）：两处必须成对，否则计数一增一不增仍会泄漏
                    old_name: str = self._attr_old_name(index)
                    item_lines.append(f"{old_name} = {attr_target};")
                    item_lines.append(f"{attr_target} = {implicit_cast_text(x[1], attr_type)};")
                    item_lines.append(refcount_release_text(
                        old_name, f"{destructor_name(attr_type)}({old_name}, listener);"))
                    item_lines.append(f"{old_name} = NULL;")
                else:
                    item_lines.append(f"{attr_target} = {implicit_cast_text(x[1], attr_type)};")
                # 对象成员须持有其值：与普通成员赋值（store_retain_text）同一约定，
                # 否则实参/字面量的临时槽位释放后成员悬空（见.ai_changes/0.1/196）。
                # unsafe成员不参与引用计数（即便是对象的成员，也无例外，见开发
                # 疑问记录196的答复）：其内存由用户保证清理。
                # **转交所有权的值不再retain**（数组/元组字面量、逐元素转换器的
                # 结果，见Expression.transfers_ownership）：那一份计数随赋值交给
                # 成员槽位，再retain一次就只增不减——成员释不掉的旧值因此留在堆上
                # （实测`t => { .data = [k, k+1, k+2]; }`每轮泄漏64字节，
                # 见.ai_changes/0.1/243五·7）。普通变量声明/赋值处的判据相同
                # （见DeclStmt/AssignStmt对transfers_ownership的处理）
                if type_holds_object(attr_type) and not attr_prop.is_unsafe \
                        and not x[1].transfers_ownership:
                    item_lines.append(retain_text(attr_target))
            else:
                # 串接之前回收当前值：本项返回的新对象即将写入结果临时变量，
                # 原值不再被任何槽位引用——第一项时它是副本（见_copy_release_lines），
                # 之后各项时它是前一项的结果对象（由本临时变量独自持有，按该类型
                # 变量的释放形态回收，见.ai_changes/0.1/208）
                if not copy_released:
                    item_lines += self._copy_release_lines()
                    copy_released = True
                else:
                    item_lines.append(LocalVariableName(
                        self._src_info, self._temp_name,
                        self._src_expr.return_type).free_text)
                item_lines.append(f"{self._temp_name} = {x[1].text};")
            if chain_guard is not None and index > 0:
                # 前一项上报/抛出后本项不再求值（见上面的chain_guard说明）：
                # 逐项包进"异常快照未变"的守卫。嵌套一层缩进即可，守卫失败时
                # 本项整体跳过，末尾的语句级异常检查把异常送往catch/清理路径。
                body_lines.append(f"if ({chain_guard}) {{")
                for item_line in item_lines:
                    body_lines.extend("\t" + part for part in item_line.split("\n"))
                body_lines.append("}")
            else:
                body_lines += item_lines
        # 源临时量的归还在全部更新项之后（各项的接收者是副本，不读源）
        body_lines += src_temp_release
        lines: list[str] = []
        if src_front_text is not None and src_front_text.strip() != "":
            lines.append(src_front_text)
        # 异步的源表达式：入队后立即等待并取回其返回值（各更新项与副本都依赖
        # 源对象的值，见.ai_changes/0.1/142）
        lines += self._async_wait_lines(self._src_expr, self._src_temp_returns)
        lines += list(filter(lambda x: x is not None, lines0))
        # 类实例的源为空时不再复制/写入，改报可捕获的异常（见.ai_changes/0.1/237
        # 五·D3b与_null_source_guard_report）：正文（副本与全部更新项）整体放进
        # "源非空"守卫，否则改前`空Box => { .x = 2; }`在副本的逐成员复制处按
        # NULL解引用崩溃（实测0xC0000005/UBSan）。空源的结果临时变量写NULL，
        # 表达式求值在异常跳转之前仍有定义。
        guard_report: Optional[str] = self._null_source_guard_report()
        if guard_report is None:
            lines += body_lines
        else:
            lines.append(f"if ({src_value_text} != NULL) {{")
            for body_line in body_lines:
                lines.extend("\t" + part for part in body_line.split("\n"))
            lines.append("} else {")
            lines.append(f"\t{guard_report};")
            lines.append(f"\t{self._temp_name} = NULL;")
            lines.append("}")
        # 返回目标（见set_returns）：结果临时量另持一次交出去，本表达式仍由
        # 语句级临时量释放逻辑归还自己那一份；空源守卫把结果置NULL时转移是
        # 空操作（retain_text对NULL不计数）
        if self._returns_list is not None:
            ret_name: str = self._returns_list[0].name
            lines.append(f"{ret_name} = {self._temp_name};")
            lines.append(retain_text(ret_name))
        return "\n".join(lines)

    def _null_source_guard_report(self) -> Optional[str]:
        """获取"更新式的源为空"的守卫上报文本（不需要守卫时None）。

        见.ai_changes/0.1/237五·D3b：类实例的空值是NULL（不是合法值），改前
        `空Box => { .x = 2; }`在副本的逐成员复制处按NULL解引用崩溃。数组的
        null是合法空值，不走本守卫——_copy_lines把空源归一为空数组单例
        （见array_empty_instance_name），更新项按空数组的既有语义执行。
        判据与_null_receiver_type同一口径：只对类实例（含接口）检查，排除
        wrapper/unsafe/cpart（其口径由各自的原生实现决定）与数组/元组/字符串
        （NULL是合法空值）。上报走nullValueError（RuntimeException族），
        由语句末尾的异常同步送往catch或清理路径。

        :return: 上报语句文本；不需要守卫时为None。
        """
        type_name: TypeName = self._src_expr.return_type
        if not isinstance(type_name, ClassName) \
                or isinstance(type_name, (ArrayTypeName, TupleTypeName)):
            return None
        if not type_name.has_vtable_property:
            return None
        if type_name.is_c_part:
            # cpart类豁免（结构体由C侧定义、没有统一的空值口径）。原生绑定类
            # **不再豁免**（见.ai_changes/0.1/245五·51与_null_checked_field_text的
            # 说明）：更新式先按成员逐项复制源对象，NULL源在复制处直接解引用
            # ——244五·30已按此去掉wrapper/unsafe的豁免（`Stat s2 = s =>
            # { .st_size = 7u64 };`在s为NULL时实测0xC0000005，探针agExpl244C/p21），
            # 本轮补掉内置类（`Exception e; ... e => { .message = "y" };`在NULL上
            # 原先按`nullEx->$$vtable`解引用，实测thread panic，探针agExpl245B/j4）
            return None
        message: str = (f"null receiver: cannot apply the object update form "
                        f"to a null "
                        f"{symbol_module.display_type_name(type_name, self._symbol_table)}")
        return (f"{NULL_VALUE_ERROR_FUNC}({runtime_exception_ctor_text(self._symbol_table)}, "
                f"{c_string_literal(message)}, "
                f"{source_file_literal(self._src_info)}, {self._src_info.lineno}, listener)")

    @staticmethod
    def _is_managed_object(type_name: TypeName) -> bool:
        """获取类型是否为"带引用计数的运行库对象"（数组、字符串等）。

        判据是类型结构体里有$refCount成员：这类对象的赋值/传参都按引用计数管理
        生存期（见.ai_changes/0.1/190），因此可以安全地"沿用源对象+另持一次计数"
        （见_copy_lines的空更新块说明）。编译器生成的结构体（有$$vtable字段）与
        cpart结构体（C侧定义、无计数）不在其列。
        :param type_name: 待判定的类型。
        :return: 是否为带引用计数的对象类型。
        """
        return isinstance(type_name, ClassName) and not type_name.has_vtable_property \
            and type_holds_object(type_name)

    def _copy_release_lines(self) -> list[str]:
        """获取副本被新对象取代时的回收语句（见.ai_changes/0.1/208）。

        下标/切片更新项（__setitem__）返回新对象并串接到结果临时变量，副本因而
        不再被任何槽位引用，须按其生成方式回收（见_copy_lines）：

        - 逐字节复制的副本（数组/字符串等运行库对象与cpart结构体）：数据区与源
          共享，副本只借用了它，故**只回收结构体本身**（free）。绝不能调用析构
          函数——数组/字符串的析构在$parent为空时会释放data（源的数据区），
          cpart结构体则没有析构函数；
        - 逐成员复制的类（有$$vtable）副本：成员指针是各自计数的自有引用，故按
          该类变量的释放形态回收（递减计数、归零则调用其析构函数，见
          VariableName.free_text）。

        原先副本从不回收：每次"下标/切片更新"泄漏一份结构体（实测int[]单下标
        更新84字节/轮，其中32字节即副本结构体）。
        """
        type_name: TypeName = self._src_expr.return_type
        if not isinstance(type_name, ClassName) or not type_name.has_vtable_property:
            return [f"free({self._temp_name});"]
        return [LocalVariableName(self._src_info, self._temp_name, type_name).free_text]

    @property
    def _own_declared_temporaries(self) -> list[VariableName]:
        """获取更新表达式经head_text声明的临时变量（结果临时变量）。

        该临时变量承载更新结果（空更新块时承载源对象并另持一次计数），使用它的
        槽位会自行retain（如`int[] t = a => {...};`的声明语句），故本变量持有的
        那一次计数须由所在语句的临时变量释放归还（见Statement._temp_release_text
        与ItemOp._own_declared_temporaries的同一手法）。

        原先不登记该变量，其对象因而**只增不减**：每次对象更新泄漏一份结果对象
        （实测int[]单下标更新除副本结构体外另泄漏约52字节/轮，长度越大泄漏越多，
        见.ai_changes/0.1/208）。下标/切片更新项的游标临时变量（_work_name）不在此
        登记：其中间结果在串接时已转交结果临时变量，登记会造成重复释放。
        """
        return [LocalVariableName(self._src_info, self._temp_name, self._src_expr.return_type)]

    @property
    def declared_temporaries(self) -> list[VariableName]:
        """获取更新表达式的全部临时变量（见.ai_changes/0.1/208）。

        在基类的表达式图遍历之外，还要并入**各更新项**声明的临时变量：更新项
        （下标/切片更新项是__setitem__调用、属性更新项是带接收者的属性表达式）
        存放在_expr_list里（元素为(属性目标, 表达式)二元组，是列表而非Expression
        字段），基类只沿Expression字段下探，其中的临时变量因而从未被释放——
        `a => { [2:0:-1] = [7, 8]; }`每轮泄漏一份补丁数组（32字节结构体+数据区），
        异步更新项分配的调用元组同样在列。

        重复登记不会发生：_expr_list里的表达式不在表达式图的其它字段中。
        """
        result: list[VariableName] = list(super().declared_temporaries)
        for x in self._expr_list:
            if x[0] is not None:
                result.extend(x[0].declared_temporaries)
            result.extend(x[1].declared_temporaries)
        return result

    def _copy_lines(self, src_value_text: str) -> list[str]:
        """获取复制源对象的C文本（对象更新运算符的副本）。

        类类型的源逐成员复制：memcpy整块会把源对象的引用计数与成员指针一并复制
        过来——副本的引用计数沿用源的值（从而在源仍被持有时提前归零），且成员
        与源共享而未被计数，两者的析构函数会重复释放同一成员（实测堆破坏，
        见.ai_changes/0.1/196）。

        数组类型保持memcpy：其副本只作为__setitem__的接收者（该调用按元素类型
        分配新数组并返回），副本自身不参与析构。判据是"编译器生成的结构体"——
        只有这类类型才有$$vtable字段（ArrayTypeName派生自ClassName，不能只按
        ClassName判断，否则数组副本的data/size不会被复制）。

        **例外：更新块为空时（`obj => {}`）上面那份memcpy副本会被当作结果返回**，
        而它对运行库类型是浅拷贝——$refCount与data一并复制，副本与源共享数据区、
        计数却各自为1，源被释放后副本的data悬空（实测堆破坏0xC0000374，见开发
        疑问记录207五.9）。本语言的数组/字符串等对象按"数据不可变"设计（修改一律
        返回新对象），故无更新项时直接沿用源对象、另持一次计数即可，与"复制一份"
        不可区分。
        """
        type_name: TypeName = self._src_expr.return_type
        if isinstance(type_name, ArrayTypeName) \
                and not isinstance(type_name, EmptyArrayTypeName):
            # 数组的null是合法空值（见.ai_changes/0.1/237五·D3b）：源为空时归一为
            # 空数组单例，下面的"沿用+另持一次"与memcpy路径都不再按NULL解引用
            # （改前`空数组 => { [0] = 5; }`在memcpy处崩溃、`空数组 => {}`把NULL
            # 当结果返回）。归一后空数组的更新按空数组的既有语义执行。
            src_value_text = (
                f"({src_value_text} != NULL ? {src_value_text} : "
                f"{array_empty_instance_name(type_name.c_alloc_name)})")
        if len(self._expr_list) == 0 and self._is_managed_object(type_name):
            return [
                f"{self._temp_name} = {src_value_text};",
                retain_text(self._temp_name),
            ]
        if not isinstance(type_name, ClassName) or not type_name.has_vtable_property:
            return [
                f"{self._temp_name} = ({type_name.c_calling_name})viola$malloc("
                f"sizeof({type_name.c_alloc_name}));",
                f"memcpy({self._temp_name}, {src_value_text}, sizeof({type_name.c_alloc_name}));"
            ]
        # 空更新块（`obj => {}`）：结果与源对象不可区分，优先仍按运行期类型克隆；
        # 克隆入口为NULL时（cpart类、运行库异常族等）**沿用源对象并另持一次
        # 计数**，不再按静态类型分配/复制——接口静态类型下源的实际类型可能是
        # cpart类，按接口大小复制会丢掉派生字段且越界读（.ai_changes/0.1/254
        # 五·255.5）。cpart类的结构体带$refCount前缀，retain对两者都有效。
        # 数组/元组走上面的分支（空数组单例/既有memcpy口径）。
        if len(self._expr_list) == 0 and \
                not isinstance(type_name, (ArrayTypeName, TupleTypeName)):
            return [
                f"{self._temp_name} = ({type_name.c_calling_name})"
                f"viola$lang$cloneObject({src_value_text});",
                f"if ({self._temp_name} == NULL) {{",
                f"\t{self._temp_name} = ({type_name.c_calling_name})({src_value_text});",
                "\t" + retain_text(self._temp_name),
                "}",
            ]
        # 编译器生成的类/接口：**按运行期动态类型克隆**（.ai_changes/0.1/253二.8
        # 的答复(b)）。静态类型是基类/接口时，源对象可能是派生类实例；原先按
        # 静态类型malloc并逐成员复制，却把源对象的动态vtable一并复制，派生类
        # 覆写的方法随即访问静态分配之外的成员（Windows实测0xC0000374）。
        # viola$lang$cloneObject按源对象$$vtable的$clone分派到实际类的实现
        # （见definition.ClassDef._clone_text），分配的是实际类的大小、复制的是
        # 全部字段。返回NULL（源对象类型不可在运行期表示、或运行库手写类型的
        # $clone为NULL，如异常族）时退回下面的静态复制：异常族子类不增加字段，
        # 静态复制是完整的，且保留动态vtable使虚方法照常分派。
        static_lines: list[str] = [
            f"{self._temp_name} = ({type_name.c_calling_name})viola$malloc(sizeof({type_name.c_alloc_name}));",
            f"{self._temp_name}->$refCount = 1;",
            f"{self._temp_name}->$parent = NULL;",
        ]
        for prop in type_name.ordered_properties:
            member: str = prop.self_name
            if prop.is_static or member in ("$refCount", "$parent"):
                # 静态属性不是结构体成员（原先会生成`copy->STATIC = ...`，C编译
                # 不过）；内部字段另行处理
                continue
            # 字段名按成员名的改名形式书写（与结构体字段定义处一致；成员名与
            # C关键字同名时要加后缀，见.ai_changes/0.1/209）。按名判断仍用self_name
            c_member: str = getattr(prop, "c_self_name", member)
            static_lines.append(f"{self._temp_name}->{c_member} = {src_value_text}->{c_member};")
            if type_holds_object(prop.type) and not prop.is_unsafe:
                # unsafe成员的内存由用户手动管理：析构不释放、这里也不retain
                # （与_member_release_texts同一口径，原先会多持一份形成泄漏）
                static_lines.append(retain_text(f"{self._temp_name}->{c_member}"))
        lines: list[str] = [
            f"{self._temp_name} = ({type_name.c_calling_name})"
            f"viola$lang$cloneObject({src_value_text});",
            f"if ({self._temp_name} == NULL) {{",
            *("\t" + line for line in static_lines),
            "}",
        ]
        return lines

    @property
    def global_init_text(self) -> Optional[str]:
        if not self._is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        lines0: list[str] = list(map(lambda x: x[0].global_init_text, filter(lambda x: x[0] is not None, self._expr_list)))
        lines1: list[str] = list(map(lambda x: x[1].global_init_text, filter(lambda x: x[1] is not None, self._expr_list)))
        return "\n".join(list(filter(lambda x: x is not None, lines0 + lines1)))

    @property
    def head_text(self) -> Optional[str]:
        results: list[str] = [
            LocalVariableName(self._src_info, self._temp_name, self._src_expr.return_type).declaration_text,
        ]
        # 源表达式的值临时变量：源表达式本身即可作为memcpy的源（如变量引用）时不声明，
        # 避免未使用变量（见front_text）
        src_returns: Optional[list[VariableName]] = self._materialize_src()
        if src_returns is not None:
            results.append(src_returns[0].declaration_text)
        if any(x[0] is None for x in self._expr_list):
            # 下标/切片更新项的返回值临时变量：没有这类更新项时不声明，避免未使用变量
            results.append(
                LocalVariableName(self._src_info, self._work_name, self._src_expr.return_type).declaration_text)
        if len(self._expr_list) > 1:
            # 更新链的异常快照（见front_text与.ai_changes/0.1/239五）：单个更新项时
            # 链上没有"后续项"，不声明以免未使用变量
            results.append(f"{EXCEPTION_T} *{self._chain_exc_name} = NULL;")
        for index, x in enumerate(self._expr_list):
            # 属性更新项的"旧值"暂存变量（见front_text）：覆盖副本成员前先把旧值
            # 存下来，赋值完成后再归还副本原先持有的那一份计数。判据与front_text
            # 完全一致（_needs_attr_old_temp），两处必须同时成立
            if x[0] is not None and self._needs_attr_old_temp(x[0]):
                results.append(LocalVariableName(
                    self._src_info, self._attr_old_name(index),
                    self._attr_update_type(x[0])).declaration_text)
        # 源表达式自身的临时变量声明：异步化的源表达式（函数调用）需要声明
        # 监听器/调用结构体/参数与返回元组等临时变量（同步源表达式无此类声明，
        # 见.ai_changes/0.1/142）；须在_materialize_src之后取，使其返回值目标已设置
        if self._src_expr.head_text is not None:
            results.append(self._src_expr.head_text)
        results.extend(
            filter(lambda x: x is not None,
                   map(lambda x: x[0].head_text if x[0] is not None else None, self._expr_list)))
        results.extend(filter(lambda x: x is not None, map(lambda x: x[1].head_text, self._expr_list)))
        return "\n".join(results)

    @property
    def inline_mapping(self) -> dict[str, str]:
        return self._inline_mapping

    def instantiation(self, type_args: dict[GenericArgument, TypeName]) -> "Expression":
        new_expr: UpdateExpr = copy(self)
        new_expr._src_expr = self._src_expr.instantiation(type_args)
        new_expr._expr_list = [
            (x[0].instantiation(type_args) if x[0] is not None else None, x[1].instantiation(type_args))
            for x in self._expr_list
        ]
        return new_expr

    @property
    def outer_text(self) -> Optional[str]:
        expr_list: list[Expression] = [self._src_expr] + list(
            filter(lambda x: x is not None, map(lambda x: x[0], self._expr_list))
        ) + list(
            map(lambda x: x[1], self._expr_list)
        )
        result_list: list[str] = list(filter(lambda x: x is not None, map(lambda x: x.outer_text, expr_list)))
        result: str = "\n\n".join(result_list)
        return result if result != "" else None

    def optimize(self) -> "Expression":
        for i, (expr1, expr2) in enumerate(self._expr_list):
            optimized1 = expr1.optimize() if expr1 is not None else None
            optimized2 = expr2.optimize()
            self._expr_list[i] = (optimized1, optimized2)
        return self

    @property
    def release_text(self) -> Optional[str]:
        """返回None：结果临时变量由所在语句的临时变量释放统一归还（见.ai_changes/0.1/208）。

        结果临时变量在_own_declared_temporaries中登记，语句的临时变量释放
        （见Statement._temp_release_text）会按该变量的类型释放它，正常路径与
        异常清理路径各一次、且数组/字符串走析构函数（释放数据区）。

        原先此处另行释放一次，且用的是`free(temp)`：
        - **重复释放**：登记的临时变量在语句末尾已被释放一次，此处再释放一次，
          引用计数被多减一次（语句形式的对象更新`obj => { ... };`实测堆破坏
          0xC0000374：副本先被销毁、结果对象被free后又走进其析构函数）；
        - **释放不完整**：`free`只回收结构体，数组/字符串的数据区、类对象的成员
          与元组成员都漏掉（对类对象而言还跳过了析构函数，见.ai_changes/0.1/142中
          原本想在本属性里补上的异步元组释放——那些由各更新项自己的
          declared_temporaries统一处理，见declared_temporaries）。
        """
        return None

    @property
    def return_type(self) -> TypeName:
        return self._src_expr.return_type

    def set_src_expr(self, src_expr: Expression) -> None:
        """设置被复制更新的源对象表达式（`=>` 左侧的 `obj`）。

        Args:
            src_expr: 源对象表达式（必须为对象类型）。

        Raises:
            CompilerException: 表达式已完成或源对象不是对象类型。
        """
        if self._is_finished:
            raise CompilerException("Operator is finished", self._src_info)
        if not src_expr.return_type.is_object:
            raise CompilerException(
                f"Type {symbol_module.display_type_name(src_expr.return_type, self._symbol_table)} "
                f"(expression: {src_expr.text}) "
                f"is not an object.", self._src_info)
        self._src_expr = src_expr

    def substitute(self, expr: dict[VariableName, "Expression"],
                   memo: Optional[dict[int, "Expression"]] = None) -> "Expression":
        memo, cached = _substitute_enter(memo, self)
        if cached is not None:
            return cached
        result = copy(self)
        memo[id(self)] = result
        result._src_expr = self._src_expr.substitute(expr, memo)
        result._expr_list = [
            (x[0].substitute(expr, memo) if x[0] is not None else None, x[1].substitute(expr, memo))
            for x in self._expr_list
        ]
        return result

    @property
    def tail_recursive_mark(self) -> Optional[str]:
        return None

    @property
    def text(self) -> str:
        if not self._is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        return self._temp_name

    @property
    def used_variables(self) -> set[VariableName]:
        # 源对象由副本生成（memcpy）读取，且下标/切片更新项已不再以源对象为
        # 接收者，故显式计入其使用的变量（否则其最后一次使用会被判早，
        # 释放语句可能插到本表达式之前）
        return set.union(
            self._src_expr.used_variables,
            *map(lambda x: x[0].used_variables, filter(lambda x: x[0] is not None, self._expr_list)),
            *map(lambda x: x[1].used_variables, self._expr_list),
            {LocalVariableName(self._src_info, self._temp_name, self._src_expr.return_type)}
        )

    def validate(self) -> None:
        if not self._is_finished:
            raise CompilerException("Operator is not finished", self._src_info)
        errors: list[str] = []
        try:
            self._src_expr.validate()
        except CompilerException as e:
            errors.append(str(e))
        for expr in self._expr_list:
            try:
                expr[1].validate()
            except CompilerException as e:
                errors.append(str(e))
            if expr[0] is not None:
                try:
                    expr[0].validate()
                except CompilerException as e:
                    errors.append(str(e))
        if len(errors) > 0:
            raise CompilerException("\n\n".join(errors), self._src_info)
