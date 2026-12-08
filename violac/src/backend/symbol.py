# -*- coding: utf-8 -*-

from utils import CompilerException, InternalCompilerException, SourceInfo, VIOLA_INIT, COMPILER_PARAMS
from utils.fsm import FSM, StateNode, Token
from utils.file_marks import MODULE_RECORD_POSTFIX, SYMBOL_TABLE_POSTFIX, IMPORTS_POSTFIX
# 缓存文件的写出走容错版本（见.ai_changes/0.1/211五.16）：缓存是可选产物，写不出
# （如缓存目录刚被并发进程的--clear-cache清空）不能中断编译，读侧会按未命中重建
from utils.cache_io import write_text_atomic_resilient
from utils.import_cache import read_import_cache
from utils.compiler_fingerprint import fingerprint_line, dependency_fingerprint_line

from abc import ABC, abstractmethod
from contextlib import contextmanager
from copy import copy, deepcopy
from enum import Enum
import heapq
import os
import threading
from typing import Optional, Callable, Iterator

from utils.logger import Logger
from utils.text_utils import sanitize_c_identifier, strip_trailing_overload_suffix, find_placeholder

# 函数值结构体（0.1起原Closure更名为Function，见versions_dev_plan_zh.md）
FUNCTION_T: str = "viola$lang$function$Function"
# 兼容旧名称（部分生成代码仍引用Closure结构体时使用的别名）
CLOSURE_T: str = FUNCTION_T
FUNCTION_SYNC_PTR_T: str = "viola$lang$function$SyncPtr"
FUNCTION_ASYNC_PTR_T: str = "viola$lang$function$AsyncPtr"
LISTENER_T: str = "viola$threads$Listener"
LISTENER_INIT_FUNC: str = "viola$threads$initListener"
EXCEPTION_T: str = "viola$lang$exception$Exception"
EXCEPTION_T_NAME: str = "viola$lang$exception$Exception"
# 把"与正在传播的异常同时出现"的异常挂到其被抑制链上（实现于
# viola_libs/viola/lang/exception.c，见.ai_changes/0.1/196）。定义在本模块（依赖方向
# 的最底层）供各生成点共用，statement.py的SUPPRESS_EXC_FUNC同此值
SUPPRESS_EXC_FUNC: str = "viola$lang$exception$suppress"
# 运行期上报的统一入口（"后抛优先 + 上下文链"，见.ai_changes/0.1/215二.3）：
# 调用点取回被调方重写进listener的异常时经它合并（见sync_exc_text）
RAISE_EXC_FUNC: str = "viola$lang$exception$raise"
# 带借来的上下文的同款上报（见.ai_changes/0.1/229一.34）：catch体内抛出的新异常以此把
# "正在处理的异常"（catch变量）挂成上下文链；实参context是借来的（由本函数按需计数）
RAISE_WITH_CONTEXT_EXC_FUNC: str = "viola$lang$exception$raiseWithContext"
# 释放被抑制的异常链（见.ai_changes/0.1/229五.7）：编译器为**异常子类**生成的析构在
# free对象之前必须调用它，否则链上的异常连同其message一起泄漏
RELEASE_SUPPRESSED_CHAIN_FUNC: str = "viola$lang$exception$releaseSuppressedChain"
TUPLE_T: str = "viola$collections$Tuple"
# 元组结构体的析构函数指针成员（位于size之后、元素成员之前）：由分配处写入该
# 元组类型按元素类型单态化的析构函数，释放时代码只调用TUPLE_T$__del__转发
# （见destructor_name与.ai_changes/0.1/192）
TUPLE_DEL_FIELD_T: str = f"void (*$del)(void *_this, {LISTENER_T} *listener);"
# 字符串类型（供expression.py的字符串释放等使用；因模块依赖方向
# ——expression引用symbol——无法反向引用，故在此声明）
STRING_T: str = "viola$lang$string"
# 异步任务的B栈（每层未完成的异步调用一项，见.ai_changes/0.1/87）
STACK_B_PUSH_FUNC: str = "viola$threads$pushStackB"
STACK_B_POP_FUNC: str = "viola$threads$popStackB"

# 引用计数（原子操作，定义见runtime.h"原子引用计数"）。0.1的模型：
# 每个持有对象指针的槽位（局部变量、临时变量、类成员、返回值槽位）都算一次持有，
# 分配处计数为1（由接收它的槽位持有）；把既有对象存入槽位时retain（计数递增），
# 槽位不再持有时release（计数递减，归零则调用析构/释放）。
# 与definition.py的同名常量一致，因模块依赖方向（definition引用symbol）在此重复声明。
REFCOUNT_INC_FUNC: str = "viola$lang$refcount_inc"
REFCOUNT_DEC_FUNC: str = "viola$lang$refcount_dec"
# 函数值（Function结构体）的析构入口（定义见viola/runtime.c）
FUNCTION_DEL_FUNC: str = "viola$lang$function$__del__"


def retain_text(var_text: str) -> str:
    """生成把var_text所指对象多记一个持有者的C文本（retain）。

    var_text为对象指针表达式（可能为NULL）：为空时不计数。
    """
    return f"if ({var_text}) {{ {REFCOUNT_INC_FUNC}(&({var_text})->$refCount); }}"


def type_args_text(count: int) -> str:
    """获取类型实参个数在报错文本中的说法（1个用单数，其余用复数）。"""
    return "type argument" if count == 1 else "type arguments"


# 编译器临时量的名字前缀（见.ai_changes/0.1/224二.3、225二.10）：
# `SymbolTable.get_counter()`按它取号（`$$_<n>`），而**"哪些C声明可以被提升到
# 函数体作用域"按同一前缀判定**（见statement._is_hoistable_declaration）——
# 函数级统一释放与尾递归的循环回跳清理要引用这些临时量，声明留在引入C作用域的
# 嵌套块里就会生成"use of undeclared identifier"。因此：
#   · 需要被提升的临时量必须用get_counter()取名（或按本前缀拼名）；
#   · 改本前缀或改那条判据时，**两处必须同时改**（set_discard_returns与
#     CallOp._ensure_tuple_value的返回槽位、_ensure_divisor_temp与
#     _ensure_div_exc_snapshot都依赖这个约定）。
COMPILER_TEMP_PREFIX: str = "$$"


def is_compiler_temp_name(name: str) -> bool:
    """判断C标识符名是否为编译器临时量（见COMPILER_TEMP_PREFIX）。"""
    return name.startswith(COMPILER_TEMP_PREFIX)


# 两个通配导入导出同名符号时，前端在导入表（.vlaimports）里写入的保留条目
# （见frontend/global_parser._AMBIGUOUS_IMPORT_PREFIX）。键为`$ambiguous$裸名`，
# 值为`来源1|来源2`（命名空间里的`.`编码为`$`，避免被_read_imported_namespaces
# 当作模块命名空间解析）。歧义推迟到**名字解析**才报（.ai_changes/0.1/249二.12）：
# 前端保持裸名不改写，后端查不到内层绑定（形参/局部量/本地声明）时据此报错。
_AMBIGUOUS_IMPORT_PREFIX: str = "$ambiguous$"
_AMBIGUOUS_NAMESPACE_SEPARATOR: str = "|"
_AMBIGUOUS_NAMESPACE_DOT: str = "$"


def _ambiguous_bare_base_name(name: str) -> str:
    """取类型写法里的**裸基名**（`QBox::<int32>`→QBox、`Foo[]`→Foo）。

    歧义判定只登记裸的模块级符号名；泛型实参与数组后缀属于使用写法，
    去掉后才能命中`$ambiguous$裸名`（见.ai_changes/0.1/249五·B3）。
    """
    for marker in ("::<", "["):
        index: int = name.find(marker)
        if index > 0:
            return name[:index]
    return name


def _read_ambiguous_imports(imports: dict[str, str]) -> dict[str, tuple[str, str]]:
    """读取已通过完整性校验的导入映射里的"通配导入歧义"保留条目。"""
    result: dict[str, tuple[str, str]] = {}
    for key, value in imports.items():
        if not key.startswith(_AMBIGUOUS_IMPORT_PREFIX):
            continue
        bare: str = key[len(_AMBIGUOUS_IMPORT_PREFIX):]
        first, separator, second = value.partition(_AMBIGUOUS_NAMESPACE_SEPARATOR)
        if separator == "":
            second = first
        decode = lambda namespace: namespace.replace(_AMBIGUOUS_NAMESPACE_DOT, ".")
        if bare != "":
            result[bare] = (decode(first), decode(second))
    return result


def _read_import_names(imports: dict[str, str]) -> dict[str, str]:
    """从已校验的导入表读取"裸名/别名 -> 限定名"映射（.ai_changes/0.1/253二.5）。

    导入表数据行`<裸名或别名>=<限定名>`（如`Bar=helper.Foo`）。`from 模块 import *`
    与`from 模块 import 名字`的裸名经前端在**类型位置**改写为限定名，泛型参数表
    这类声明位置则原样进命令流；后端`__real_type_getter`按裸名唯一匹配只认
    符号自身的`self_name`，别名（`as Bar`）与被导入枚举因而解析不到
    （`class G::<Bar>`/`class G::<Color>`被当作"新类型参数名"接受）。这里给出
    导入表原样映射，供该处补一次按限定名的解析。

    通配歧义的保留条目（`$ambiguous$...`）不是可解析的名字，跳过；前端在
    序列化前按"先导入者胜"合并同名键。
    """
    result: dict[str, str] = {}
    for name, qualified in imports.items():
        if name == "" or qualified == "" or name.startswith(_AMBIGUOUS_IMPORT_PREFIX):
            continue
        if "." in name or "$" in name:
            # 限定名/内部C名的条目：裸名解析用不到（且可能是别的模块的条目）
            continue
        result.setdefault(name, qualified)
    return result


def _read_imported_namespaces(imports: dict[str, str]) -> set[str]:
    """从已校验的导入表提取本模块**直接导入**的模块命名空间集合。

    导入表（.vlaimports）由前端与符号表同一次写出：每条数据行`<裸名>=<限定名>`，
    值的末段是成员名、其余是所属模块的命名空间（如`print=viola.io.print`
    →`viola.io`）。前端只为**本模块直接写出**的导入（import/from...import，
    含编译器注入的隐式导入）登记成员——被导入模块自己导入的模块（传递依赖）
    不在其中，故这里得到的正是"直接导入"集合（见.ai_changes/0.1/230二.3）。

    用途：读条目发生在命令流执行之前（导入定义尚未构造），本模块自己的声明
    会引用被导入模块的类型，读条目期据此解析（见SymbolTable.read_from）。

    导入表由SymbolTable.read_from在调用本函数前校验；文件缺失或与符号表不属同
    一代时按缓存未命中处理，不能把缺失映射降级为空集。
    """
    namespaces: set[str] = set()
    for qualified in imports.values():
        if "." not in qualified:
            continue
        namespaces.add(qualified.rsplit(".", 1)[0])
    return namespaces


def type_args_count_message(kind: str, name: str, expected: int, given: int) -> str:
    """获取“类型实参个数与声明不符”的报错文本（见.ai_changes/0.1/203一.10）。

    kind: 符号的种类名（function/class/method/function type）；
    name: 符号在源码中的名称；
    expected: 声明处给出的类型参数个数；given: 使用处给出的类型实参个数。
    三项信息缺一不可：原先的文本只重复“个数不符”，既没有指明是哪个符号，
    也没有给出两个个数（见.ai_changes/0.1/202一.10、203一.13）。声明中不含类型
    参数时（expected为0）另行给出“不是泛型”的说法——此时用户多半是把类型
    实参写在了非泛型符号上。
    """
    if expected == 0:
        return f"{kind} {name} is not generic, but {given} {type_args_text(given)} given."
    return f"{kind} {name} expects {expected} {type_args_text(expected)}, " \
           f"but {given} {type_args_text(given)} given."


def type_args_count_message_any(kind: str, name: str, expected: list[int], given: int) -> str:
    """获取“类型实参个数与声明不符”的报错文本，允许多个声明（见.ai_changes/0.1/203一.10）。

    expected: 同名各声明所声明的类型参数个数（升序去重；空表表示没有泛型声明）。
    重载的泛型函数/泛型方法按类型实参个数区分（如f::<A>与f::<A,B>），给出的
    个数与任何一个声明都不符时，把可能的个数全部列出，用户才知该给几个
    （原先只报“未找到”，见.ai_changes/0.1/203一.13）。
    """
    if len(expected) <= 1:
        return type_args_count_message(kind, name, expected[0] if expected else 0, given)
    return f"{kind} {name} expects {' or '.join(map(str, expected))} " \
           f"{type_args_text(expected[-1])}, but {given} {type_args_text(given)} given."


def is_function_struct_type(var_type: TypeName) -> bool:
    """判断类型是否为函数值结构体类型（viola.lang.function.Function）。

    手册"函数值"一节中Function是函数值的结构体类型（原Closure），用户可以用它
    声明变量；该类型在C层就是函数值的表示（Function结构体指针），与函数类型的
    C表示相同，故释放等按对象处理的路径与函数类型一致（见.ai_changes/0.1/204五）。
    """
    return isinstance(var_type, ClassName) and var_type.name == FUNCTION_T


def type_is_borrowed(var_type: TypeName) -> bool:
    """判断类型是否按借用处理（对象变量不retain、不释放）。

    cpart类的C结构体由C侧定义（如运行库的不透明函数指针类型
    viola.lang.function.SyncPtr/AsyncPtr），编译器不知道它是否带引用计数，
    故其变量只借用值：retain（`refcount_inc(&(x)->$refCount)`）与释放
    （按__del__方法解析）都会引用不存在的成员/方法，
    `SyncPtr sp = f.syncPtr;`因而无法编译（见.ai_changes/0.1/204五）。
    用户为cpart类给出了__del__时按其约定释放（见fix3_cpart_del探针）。
    """
    return isinstance(var_type, ClassName) and var_type.is_c_part and \
        not var_type.has_method("__del__")


def type_holds_object(var_type: TypeName) -> bool:
    """判断该类型的槽位（变量、成员、元素）是否按对象持有其值。

    持有的槽位才计一次数（retain），并在槽位释放时递减、归零则析构
    （见.ai_changes/0.1/190）。判据与VariableName.is_object完全一致（后者即对本
    函数的转发）：借用类型（cpart结构体，见type_is_borrowed）不参与引用计数，
    与非对象类型同样不持有；类类型（含数组、元组、字符串等编译器生成的结构体）
    与函数值类型持有（见.ai_changes/0.1/195、204五）。

    按类型判定的各retain/释放路径原先直接用type.is_object，把借用类型也算作
    持有者：SyncPtr在C层是`typedef void (*SyncPtr)(void)`（无$refCount成员），
    却因此生成`refcount_inc(&(x)->$refCount)`而编译不过——元组字面量的成员、
    元组成员的读取、元组的析构皆是如此（见.ai_changes/0.1/209一.2f与探针
    p209cA_t2_tuple）。故凡"槽位是否持有其值"的判定一律走本函数。
    """
    if type_is_borrowed(var_type):
        return False
    return (isinstance(var_type, ClassName) and var_type.is_object) or \
        isinstance(var_type, FunctionTypeName)


# "空数组字面量没有元素类型"的统一文案（见.ai_changes/0.1/265五·D40与266二.4）：
# 声明/赋值/实参的目标不是数组时给出（带目标类型的变体在expression.py里另拼），
# 嵌套空树在渲染阶段（destructor_name）与空字面量的方法查找（expression.py的
# CallOp）也用它——三处都保留"Element type not specified"作前缀，既有负向用例
# 按片段匹配不受影响。
EMPTY_ARRAY_NO_ELEMENT_TYPE_MESSAGE: str = (
    "Element type not specified: the empty array literal has no element type here "
    "(write the array type explicitly, e.g. `int32[] a = [];`).")


def destructor_name(var_type: TypeName) -> str:
    """获取释放该类型对象所用析构函数的C名（不含实参与结尾分号）。

    泛型实例化的类其析构方法名带额外的重载序号（如Box__1$__del__$_0$_0），
    按类型实际注册的析构方法取名，避免与定义不一致（见.ai_changes/0.1/102）。
    """
    if isinstance(var_type, TupleTypeName):
        # 元组一律经运行库的固定名字转发到具体类型的析构函数（该函数由元组的
        # $del成员指出，见TupleTypeName.c_typedef_text）：按元素类型单态化的
        # 析构函数名含元素类型名，而释放代码的文本可能在泛型函数体中提前渲染
        # （彼时类型还是占位符，如Tuple$U，见.ai_changes/0.1/192）
        return f"{TUPLE_T}$__del__"
    if isinstance(var_type, ArrayTypeName):
        # 空数组字面量（`[]`）尚无元素类型（由上下文推断），取不到析构函数名。
        # 此前这条路径直落下面的"未完全实例化"内部错误（`[].toString()`实测
        # 报ICE，见.ai_changes/0.1/236五的D4），而同一形状的`[].length()`在方法
        # 解析处就按"Element type not specified"报出——此处与
        # EmptyArrayTypeName.element_type同一口径，避免把用户源码错误报成
        # 编译器内部错误。
        if isinstance(var_type, EmptyArrayTypeName):
            # 文案与声明/赋值/实参处的定向文案统一（见EMPTY_ARRAY_NO_ELEMENT_TYPE_
            # MESSAGE与.ai_changes/0.1/266二.4）：`[[]].toString()`等嵌套空树在渲染
            # 临时量的释放文本时才走到这里，原先只报裸的内部口径，看不出"空
            # 字面量没有元素类型"与写法。
            raise CompilerException(EMPTY_ARRAY_NO_ELEMENT_TYPE_MESSAGE, var_type.src_info)
        # 数组的C名称使用$$array形式。名字中直接含元素类型名，故只在元素类型
        # 已完全实例化时可用：泛型函数体中若在实例化之前渲染这段文本，名字里
        # 会残留占位类型（如T$$array$__del__$_0，见.ai_changes/0.1/193第4条）。
        # 现有代码路径都在实例化之后渲染（释放语句经AttrOp按类型解析、函数级
        # 清理在_source中生成），此处显式校验，使将来新增的提前渲染路径直接
        # 报出内部错误而不是生成引用不存在函数名的C代码。
        if not _type_is_fully_concrete(var_type):
            raise InternalCompilerException(
                f"Array type {var_type.name} is not fully instantiated: the release code "
                f"must be rendered after instantiation.", var_type.src_info)
        return f"{var_type.c_alloc_name}$__del__$_0"
    if isinstance(var_type, FunctionTypeName) or is_function_struct_type(var_type):
        # 函数值（闭包与作为值使用的函数）在C层是Function结构体指针，其释放由
        # 运行库的固定入口完成（释放捕获环境、形参名数组与结构体自身，
        # 见runtime.h与.ai_changes/0.1/195）。类型写成Function（viola.lang.function）
        # 的变量与函数类型的变量C表示相同，故同样走该入口（见.ai_changes/0.1/204五）
        return FUNCTION_DEL_FUNC
    if isinstance(var_type, ClassName):
        del_method = next(
            (m for (n, _), m in var_type.methods.items() if n == "__del__"), None)
        if del_method is not None:
            return del_method.name
    return f"{var_type.name}$__del__$_0"


def tuple_del_name(tuple_c_name: str) -> str:
    """获取元组类型按元素类型单态化的析构函数的C名（由分配处写入元组的$del）。"""
    return f"{tuple_c_name}$__del__$_0"


def tuple_del_decl_text(tuple_c_name: str) -> str:
    """获取元组类型析构函数的声明文本（与元组结构体一同输出到模块头文件）。

    首形参为void *：所有元组析构共用同一函数指针类型，分配处写入$del时无需
    强制转换（见TupleTypeName.c_typedef_text）。
    """
    return f"void {tuple_del_name(tuple_c_name)}(void *_this, " \
           f"{LISTENER_T} *listener);"


def tuple_del_assign_text(tuple_text: str, tuple_type: TypeName) -> str:
    """获取把元组的$del指向其具体类型析构函数的赋值文本（在元组分配处输出）。"""
    return f"{tuple_text}->$del = {tuple_del_name(tuple_type.c_alloc_name)};"


def release_text(var_text: str, free_stmts: str) -> str:
    """生成"递减计数、归零则执行free_stmts"的C文本（release）。

    free_stmts为计数归零后要执行的释放语句（析构调用或free），可为多行。
    var_text为NULL时不做任何事。
    """
    body: str = "\n".join("\t\t" + line for line in free_stmts.split("\n"))
    return "\n".join([
        f"if ({var_text}) {{",
        f"\tif ({REFCOUNT_DEC_FUNC}(&({var_text})->$refCount) == 0) {{",
        body,
        "\t}",
        "}"
    ])


def sync_exc_text(indent: str = "") -> str:
    """获取调用点取回异常的C文本（"后抛优先 + 上下文链"的合并，见.ai_changes/0.1/216二.10）。

    每个调用点在调用之后都要让本函数的异常缓存（`$$exc`）与listener的槽位一致：
    - 缓存为空：采纳槽位上的异常（原先的保护式同步，被调方抛出且未捕获时由此
      让调用方感知）；
    - 缓存与槽位都非空且**不是同一对象**：被调方（或实参求值中的上报点）在本次
      调用期间重写了槽位——按"后抛优先"把槽位上那条作为主异常，本函数缓存里
      那条（正在传播的）挂到它的被抑制链上作为上下文，缓存改指新的主异常。
      原先这里只在缓存为空时才采纳，于是重写进槽位的新异常被静默忽略：调用方
      继续传播旧异常，槽位上那条（如析构里抛出的异常）随后被catch子句的
      `listener->exception = NULL;` 抹掉，异常对象与它的message无人释放
      （见.ai_changes/0.1/215五.5条第1条）。
    - 其余情形（槽位为空，或与缓存是同一对象）：保持缓存不变。

    合并走运行库的`raise`（"后抛优先 + 上下文链"的统一入口）而不是
    `suppress`+手动释放：先把槽位改回指向本函数缓存里那条（**不改变任何计数**，
    只是让槽位重新持有它——见下），再以槽位上那条为`previous`上报新的主异常。
    `raise`把槽位原先持有的那一份引用**转交**给链（不再额外计数），正是这里
    需要的口径：旧异常仍由链持有，调用方不再持有它。
    若旧异常**已在**新异常的链上（被调方的throw语句已经把它挂上去、并把槽位
    原先那一份引用还给了链，见statement.py的ThrowStmt），`raise`内"已在链上
    则不重复挂接"的防御检查使本次合并不动作、计数不变。
    这正是不能写成`suppress(槽位, 缓存)`再"释放缓存那一份"的原因：那种写法在
    后一种情形下会把仍在链上的旧异常递减到0并析构（实测e10_dtor_leak在展开路径
    上以0xC0000005崩溃），因为槽位改指新异常之后缓存里那个名字要么就是槽位原先
    那一份引用、要么就是链持有的那一份，两者都不该由调用点释放。

    :param indent: 每行前的前缀（生成的代码所处的缩进）。
    """
    lines: list[str] = [
        "if ($$exc == NULL) { $$exc = listener->exception; }",
        "else if (listener->exception != NULL && listener->exception != $$exc) {",
        # 槽位改回指向本函数的缓存（计数不变：本函数的缓存要么持有槽位原先
        # 那一份引用，要么是链持有那一份的别名，两者都不该在此增减）
        f"\t{EXCEPTION_T} *$$_syncExc = listener->exception;",
        "\tlistener->exception = $$exc;",
        # 上报：新抛出的那条成为主异常，缓存里那条（连同它自己的链）退到
        # 上下文链上；槽位原先持有的引用随槽位改指而转交给链
        f"\t{RAISE_EXC_FUNC}(listener, $$_syncExc);",
        "\t$$exc = listener->exception;",
        "}"
    ]
    return "\n".join(f"{indent}{line}" if line != "" else line for line in lines)


def float_int_sync_exc_text(indent: str = "") -> str:
    """获取"仅因浮点->整型助手才需要"的异常同步文本（见232.txt二.4的答复）。

    与sync_exc_text同一份同步，但用`#if VIOLA_FLOAT_INT_CONVERT_CHECK`包住：
    以-DVIOLA_FLOAT_INT_CONVERT_CHECK=0编译时，浮点->整型助手退化为纯C转换、
    从不上报，该同步是纯粹的浪费（每次一条listener读，见232.txt一.39），包住后
    关闭开关的产物里这段整个消失（真·零开销）。

    **只在同步的唯一来源就是浮点->整型助手时可用**：整数除法/取模的助手不受该
    开关控制，语句里同时出现它们时必须用无条件的sync_exc_text（见statement.
    _exc_sync_text）——否则关闭开关会把整数除零的上报也一并丢掉。

    判据的落点有两处：(a)语句级同步（statement._exc_sync_text）；(b)同步解包
    在成员之间短路时补的那次同步（expression.UnpackExpr.front_text）——那里的
    唯一上报点就是成员的浮点->整型转换，故同样适用。

    **文本以换行开头、以换行结尾**：本段会被直接拼在别的文本之后（CondStmt的
    prefix把同步接在条件赋值表达式同一行的末尾），而预处理指令只允许出现在行首
    （前面可以有空白）；结尾不补换行则紧跟其后的代码会被`#endif`那一行吞掉
    （"extra tokens at end of #endif directive"）。不带换行开头会让`#if`落在
    表达式行尾，C编译报`expected expression`（233轮探针p4_cond_conv实测）。

    :param indent: 每行前的前缀（与sync_exc_text同一语义）。
    """
    return "\n" + "\n".join(["#if VIOLA_FLOAT_INT_CONVERT_CHECK",
                             sync_exc_text(indent),
                             "#endif"]) + "\n"


# 运行库中"非调用形式的上报点"的助手名前缀（整数除法/取模见expression.
# BinaryMathOp._integer_div_call_text与.ai_changes/0.1/226二.2；浮点->整型转换见
# float_int_convert_text与.ai_changes/0.1/232三）：表达式里出现它们时，渲染出的语句
# 或调用点要补一次异常同步（见non_call_report_sync_text）——这些助手在表达式
# 求值中把异常写进listener，而`$$exc`还是旧值，语句末尾的`if ($$exc) goto`与
# 调用点的"求值前快照"比较都看不到它。前缀判据足够精确：这些名字只在运行库
# 助手里出现（C名与用户标识符都会带`viola$lang$`前缀，且用户不能定义该命名空间
# 下的符号）。浮点->整型助手的后缀是目标类型名（floatToIntint8等），故按
# `viola$lang$floatToInt`前缀整体匹配。

# 只在浮点->整型检查**开启**时会上报的助手前缀。文本里只有这一类助手时，
# 异常同步用`#if VIOLA_FLOAT_INT_CONVERT_CHECK`包住（见float_int_sync_exc_text）：
# 以-DVIOLA_FLOAT_INT_CONVERT_CHECK=0编译时助手退化为纯C转换、从不上报，同步随之
# 整个消失——否则仍要读一次listener（"真·零开销"，见232.txt二.4的答复）。
# 整数除法/取模的助手不受该开关控制，文本里同时有它们时同步必须无条件保留。
FLOAT_INT_HELPER_PREFIX: str = "viola$lang$floatToInt"
INT_DIV_HELPER_PREFIXES: tuple[str, ...] = ("viola$lang$intDiv", "viola$lang$intMod")

NON_CALL_RAISE_HELPER_NAMES: tuple[str, ...] = (
    "viola$lang$intDiv", "viola$lang$intMod", FLOAT_INT_HELPER_PREFIX)

# 空值解引用上报助手（见.ai_changes/0.1/237五·D2/D3a/D3b/D4）：元组成员读取、
# 空对象字段读取、空对象更新式、空函数值调用在生成的表达式里直接上报
# （"非调用形式"，与整数除零同一处境），故其名字出现时语句级同步必须补上
# （无条件：本助手不受任何编译开关控制）。
NULL_VALUE_ERROR_FUNC: str = "viola$lang$exception$nullValueError"

# 运行库侧的零值上报助手（见.ai_changes/0.1/238二.3）：切片字段读在生成的表达式里
# 直接调用（"非调用形式"），故其名字出现时语句级同步同样必须补上。数组/字符串的
# 切片下标则是在**被调方体内**上报（不在调用点的渲染文本里），同步由调用点既有
# 的"调用后同步"覆盖（见CallOp的sync_exc_text）。
NULL_VALUE_REPORT_FUNC: str = "viola$lang$exception$nullValueReport"


def non_call_report_sync_text(rendered: str) -> str:
    """按已渲染文本里出现的"非调用形式上报助手"给出应有的异常同步文本。

    语句级同步（见statement.Statement._exc_sync_text）与异步调用点的入队前
    同步（见expression.CallOp.front_text，.ai_changes/0.1/235二.3）共用本判据：
    整数除法/取模与空值解引用助手（见NULL_VALUE_ERROR_FUNC）出现时用无条件
    同步，只有浮点->整型助手时用带开关的同步（见float_int_sync_exc_text），
    都没有时为空串。

    :param rendered: 已渲染的代码文本（助手名在其中出现即需要同步）。
    """
    if any(name in rendered for name in INT_DIV_HELPER_PREFIXES) \
            or NULL_VALUE_ERROR_FUNC in rendered \
            or NULL_VALUE_REPORT_FUNC in rendered:
        return sync_exc_text()
    if FLOAT_INT_HELPER_PREFIX in rendered:
        return float_int_sync_exc_text()
    return ""


def async_wait_exc_text(wait_expr: str, executed_name: Optional[str] = None) -> str:
    """获取"等待异步任务并取回异常"的C文本（含与槽位上已有异常的合并）。

    异步调用的等待点为三条路径共用（首次使用处的等待、块末尾/延迟等待、
    对象更新表达式的立即等待），改前各处都写作两行：

        `$$exc = <等待>;`
        `if ($$exc != NULL) { listener->exception = $$exc; }`

    它只把**任务**的异常发布到槽位，却没有采纳槽位上**已有的**异常：异步调用点的
    实参检查（未知名/类型不符，见.ai_changes/0.1/197一.3与228）在入队之前就把异常写进
    `listener->exception`，而`$$exc`仍是NULL——生成的语句靠`if ($$exc) goto ...`
    分发异常，于是这条异常既不被本函数感知、也不更新`$$exc`，try/catch接不到它，
    一路带到调用方（实测：`async int v = adder(left = 1, nope = 2); int x = v;`
    在try内，catch (TypeError)接不到；同步同形状能接住。见.ai_changes/0.1/228五.5）。
    任务异常与槽位异常**同时存在**时，改前那句还会把槽位上那条直接覆盖掉
    （异常对象与其message无人释放、也不进上下文链）。

    现在与同步调用点的合并（见sync_exc_text）同一口径——"后抛优先 + 上下文链"，
    只是角色对调：本处`$$exc`是等待取回的那条（**后**抛的，任务在调用期间执行），
    槽位上那条（实参检查，**先**抛的）退到它的上下文链上：
    - 任务没有异常：采纳槽位上的异常（若也没有则保持NULL）；
    - 两者都有且不是同一对象：以任务异常为主异常上报（运行库的raise把槽位那条
      挂成上下文；槽位原先持有的引用随槽位改指转交给链，不额外计数）；
    - 其余（槽位为空、或与任务异常同一对象）：直接把任务异常发布到槽位。

    与sync_exc_text一样，调用点不自行释放任何一份引用（理由见那里与
    .ai_changes/0.1/215五.5第1条）。

    :param wait_expr: 等待调用文本（如`viola$threads$waitListener($$_18)`）。
    :param executed_name: 可选。给出时把"本次调用已执行"（已入队或已就地执行）
        记进该变量——恒置1。调用方以它为返回值取回的守卫：调用**没有执行**
        （实参求值失败、未入队，调用结构体保持NULL，本文本因此不执行）时取回
        跳过、目标保留旧值，与同步调用点"实参失败则被调方不执行、目标不写"
        一致；调用执行了则不论任务成功与否都取回（任务的返回值可能只写了一
        部分，与同步调用抛出后槽位保留被调方已写值的口径一致）。
        .ai_changes/0.1/253二.2：用户答复"初始化失败应当抛出异常，若抛出则相关
        的值理论上不可读"，据此**回退**了251轮"任务失败整体不写、目标保留
        旧值"的语义——任务失败时仍把返回元组里已有的值取回目标（同步调用的
        既有语义），值是否可信由异常传播保证。调用方须保证本文本位于一个C
        语句块内（临时变量`$$_taskExc`只在该块内可见）。
    """
    if executed_name is None:
        lines: list[str] = [
            f"$$exc = {wait_expr};",
            "if ($$exc == NULL) { $$exc = listener->exception; }",
            "else if (listener->exception != NULL && listener->exception != $$exc) {",
            # 上报：任务异常成为主异常，槽位上那条退到上下文链上
            f"\t{RAISE_EXC_FUNC}(listener, $$exc);",
            "\t$$exc = listener->exception;",
            "} else { listener->exception = $$exc; }",
        ]
        return "\n".join(lines)
    lines = [
        f"{EXCEPTION_T} *$$_taskExc = {wait_expr};",
        "$$exc = $$_taskExc;",
        "if ($$exc == NULL) { $$exc = listener->exception; }",
        "else if (listener->exception != NULL && listener->exception != $$exc) {",
        # 上报：任务异常成为主异常，槽位上那条退到上下文链上
        f"\t{RAISE_EXC_FUNC}(listener, $$exc);",
        "\t$$exc = listener->exception;",
        "} else { listener->exception = $$exc; }",
        # 与任务成败无关：本文本只在调用结构体存在（调用已执行）时执行，
        # 取回因此照常进行（见上executed_name的说明）
        f"{executed_name} = 1;",
    ]
    return "\n".join(lines)


def label_text(name: str) -> str:
    """获取一条生成标签的C文本（参数为不含冒号的标签名，恒补一个空语句）。

    C99（-std=gnu99）要求标签后必须跟一条语句：标签后直接跟声明是C23的扩展
    （clang报-Wc23-extensions），标签位于复合语句末尾同样如此。生成标签后面跟
    什么由被跳转到的代码决定——异常/清理标签后面既可能是声明（提升的临时变量、
    调试标记的静态数组），也可能是块尾的`}`——故统一补一个空语句，使各种情形下
    都是C99合法文本；空语句不生成任何代码，也不改变控制流
    （见.ai_changes/0.1/206二.9(c)）。
    """
    return f"{name}: ;"


def _split_type_list_text(text: str) -> list[str]:
    """按**顶层**逗号切分类型列表（父类/接口/impl列表）。

    类头部的父类型文本形如`父类, 接口1, 接口2`，原先把整段按`,`切开。泛型实参
    与元组类型内部也有逗号：`class D extends Pair2::<int32, string>`会被切成
    `Pair2::<int32`与`string>`，报`Class can not be extended: Pair2::<int32 is
    not a class.`（探索agTest248/q6_two_param_base）；`extends Box::<(int32, int32)>`
    同样被切坏。此处只认`::<...>`（尖括号深度）与元组/函数类型括号之外的逗号。
    """
    parts: list[str] = []
    angle_depth: int = 0
    paren_depth: int = 0
    start: int = 0
    i: int = 0
    length: int = len(text)
    while i < length:
        if text.startswith("::<", i):
            angle_depth += 1
            i += 3
            continue
        char: str = text[i]
        if char == ">" and angle_depth > 0:
            angle_depth -= 1
        elif char == "(":
            paren_depth += 1
        elif char == ")" and paren_depth > 0:
            paren_depth -= 1
        elif char == "," and angle_depth == 0 and paren_depth == 0:
            parts.append(text[start:i])
            start = i + 1
        i += 1
    parts.append(text[start:])
    return [part.strip() for part in parts if part.strip() != ""]


def _keep_qualified_namespace(namespace: list["NamespaceName"], symbol_table: "SymbolTable") -> bool:
    """判断某命名空间在报错文本里是否要保留限定名前缀。

    判据（display_type_name与display_function_name共用，只有这一份规则）：
    - 语言内置（`viola.lang`，语言内置的基本类型与object/string等）只留末段；
    - 与当前符号表相同的命名空间（本模块的符号）只留末段；
    - 其余（其它模块的符号，如`viola.io.print`）保留限定名——那正是用户在
      源码里写出的形式。
    """
    names: list[str] = [n.name for n in namespace]
    current_namespace: list[str] = [n.name for n in symbol_table.namespace]
    return not (names == ["viola", "lang"] or names == current_namespace)


def display_type_name(type_name: "TypeName", symbol_table: "SymbolTable") -> str:
    """获取报错文本里的类型名（用户视角的源码写法，见.ai_changes/0.1/217二.9）。

    `TypeName.source_name`给出的是符号自身的限定名：语言内置类型因此显示成
    `viola.lang.int32`、`viola.lang.object`，当前模块里的类显示成`main.Named`，
    而用户在源码里写的是`int32`/`object`/`Named`。数组、元组与函数类型递归处理，
    使`Named[]`、`(int32) -> (int32)`这类复合类型里的类名一并按用户写法给出。

    规则：
    - 类的命名空间恰好是`viola.lang`（语言内置的基本类型与object/string等）：
      只留末段；`viola.lang.exception`等子命名空间保持原样（源码里就是要写出
      路径的，如catch子句的`viola.lang.exception.Exception`）；
    - 类的命名空间与当前符号表相同：去掉这段前缀（本模块的类）；
    - 其余（其它模块的类、指针等）：按source_name原样给出——跨模块的限定名
      正是用户在源码里写出的形式。
    - C算术口径的数值别名（double/float/long_double）归一为源码的标准写法
      （float64/float32/float128，见NUMERIC_TYPE_ALIASES与.ai_changes/0.1/45二.12）：
      双精度字面量、cpart处声明的double其类型都是DOUBLE（与float64是两个对象），
      报错文本里却显示内部C名`double`，与同一消息里的候选表（声明处写float64）
      自相矛盾，如`Ambiguous method call: C.pick2(double, int32) (candidates:
      pick2(float64, int32), ...)`。归一后同一类型在诊断里只有一种写法。
    """
    if not isinstance(type_name, TypeName):
        # 防御（D1）：调用方可能误把变量符号（LocalVariableName/VariableName等）
        # 当类型传入（例如导入名遮蔽查找出错时的那条路径）。诊断文本的生成绝不
        # 能抛出Python AttributeError（原先落到末尾读source_name即崩溃）：这里按
        # 符号的源码名兜底，保证任何形状都只产生可读文本。
        raw_name: Optional[str] = getattr(type_name, "raw_name", None)
        if raw_name is not None:
            return raw_name
        source_name: str = getattr(type_name, "source_name", None) or getattr(type_name, "name", "")
        return source_name if source_name != "" else repr(type_name)
    if isinstance(type_name, BaseTypeName):
        # 按C名归一（见docstring）：只对C算术口径的数值别名生效（double/float/
        # long_double），其余基本类型（int32等）自身不是别名键，原样落到下面
        canonical: Optional[str] = NUMERIC_TYPE_ALIASES.get(type_name.self_name)
        if canonical is not None:
            return canonical
    if isinstance(type_name, EmptyArrayTypeName):
        # 空数组字面量的类型：元素类型尚未推断（内部元素类型名是占位的
        # `empty`），诊断里原先按ArrayTypeName的通用路径拼成`empty[]`，用户
        # 看到的是编译器内部写法。源码里这种值的写法就是`[]`（见.ai_changes/0.1/
        # 265二.8，263/264轮的`No matching overload: pick(empty[])`）。
        # 嵌套空字面量树（`[[]]`的类型是ArrayTypeName(EmptyArrayTypeName)）
        # 因此显示为`[][]`。
        return "[]"
    if isinstance(type_name, ArrayTypeName):
        return display_type_name(type_name.raw_element_type, symbol_table) + "[]"
    if isinstance(type_name, TupleTypeName):
        return "(" + ", ".join(display_type_name(t, symbol_table) for t in type_name.types) + ")"
    if isinstance(type_name, FunctionTypeName):
        return "(" + ", ".join(display_type_name(a, symbol_table) for a in type_name.args) + \
               ") -> (" + ", ".join(display_type_name(r, symbol_table) for r in type_name.returns) + ")"
    if isinstance(type_name, PointerTypeName):
        # 指针类型（unsafe Pointer::<T>）：源码里写出的形式是`Pointer::<T>`
        return f"Pointer::<{display_type_name(type_name.element_type, symbol_table)}>"
    if isinstance(type_name, ClassName) and type_name.is_generic_instance and \
            type_name._generic_origin is not None:
        # 泛型实例：按"来源泛型类的写法::<实参的写法>"给出（实参里同样可能有
        # 内置类型或本模块的类，故逐个递归）
        args: str = ", ".join(display_type_name(a, symbol_table)
                              for a in type_name._generic_actual_args)
        return f"{display_type_name(type_name._generic_origin, symbol_table)}::<{args}>"
    # 以C名为名的内置类（命名空间为空的少数几个，如全局资源管理器的请求类型）：
    # raw_name是用户认不出的C名，按登记在案的源码写法给出（见set_display_alias
    # 与.ai_changes/0.1/223二.17）
    alias: Optional[str] = getattr(type_name, "display_alias", None)
    if alias is not None:
        return alias
    # 带命名空间的类型（类、接口、枚举、类型别名与基本类型）：语言内置的
    # object/string/int32等与当前模块里的类都按"源码里写出的名字"给出；
    # 其余（其它模块的类）保留限定名。注意判据取self_name而非name——后者是
    # C名（如viola$lang$int32，见NamedSymbol的说明）。是否留限定名的判定与
    # display_function_name共用（见_keep_qualified_namespace）
    namespace: list[NamespaceName] = getattr(type_name, "namespace", [])
    self_name: str = getattr(type_name, "self_name", "")
    if self_name != "" and len(namespace) > 0 and not _keep_qualified_namespace(namespace, symbol_table):
        return self_name
    return type_name.source_name


def display_function_name(name: "NamedSymbol", symbol_table: "SymbolTable") -> str:
    """获取报错文本里的函数/方法名（源码形式，可带命名空间，见.ai_changes/0.1/221二.8）。

    原先各处直接取`FunctionName.source_name`，对`= cpart sq "<C名>"`的原生声明
    会显示成内部C名（如viola$io$print$print）：这类声明在符号表里以C名充当自身名。
    现在按声明处记录的源码名给出，且命名空间按与display_type_name相同的判据
    取舍（本模块的函数只留末段、跨模块保留限定名）。

    - 方法：`<类的用户写法>.<裸方法名>`（如`repeat`、`string.toString`、
      `Pair::<int>.repeat`）；
    - 函数：声明处的限定名去掉末尾重载序号（本模块`twoType`、跨模块`viola.io.print`）；
    - 命名空间恰为viola.lang或与当前符号表相同 → 只留末段；其余保留限定名；
    - 其余符号（变量、别名等）按既有口径兜底（见SymbolTable._symbol_display_name）。
    """
    if isinstance(name, MethodName):
        # 类名按用户写法给出（泛型实例显示成Pair::<int>），方法名去掉重载序号
        # （如repeat$_0）
        return f"{display_type_name(name.cls, symbol_table)}.{name.bare_name}"
    if isinstance(name, FunctionName):
        qualified: str = name.source_qualified_name
        if _keep_qualified_namespace(name.source_namespace, symbol_table):
            return qualified
        return qualified.rsplit(".", 1)[-1]
    return SymbolTable._symbol_display_name(name)


class SymbolType(Enum):
    """
    本类用于标记符号的类型。成员分别是：
    - 变量：1
    - 函数：2
    - 方法：3
    - 基本数据类型：4
    - 类：5
    - 枚举：6
    - 命名空间：7
    - 泛型符号：8
    - 泛型参数：9
    """
    VARIABLE = 1
    FUNCTION = 2
    METHOD = 3
    BASE_TYPE = 4
    CLASS = 5
    ENUM = 6
    NAMESPACE = 7
    GENERIC = 8
    GENERIC_ARG = 9


# 用户标识符与C关键字同名（如局部变量`int64 long = 0;`）时，C名改用的后缀
# （见.ai_changes/0.1/209二.7）。只有"裸名"会与C关键字相撞：带命名空间的符号
# （模块级变量/函数/类、枚举值与枚举成员、类成员）在C里一律以`$`连接，形如
# `main$unsigned`、`main$Kind$switch`，不可能与C关键字相同；函数体作用域里的
# 局部变量与函数的形参/返回值槽位则是裸名，必须改名。
C_KEYWORD_SUFFIX: str = "$c"

# 实例字段C名的"布局不由编译器生成"后缀（见PropertyVariableName.c_self_name与
# .ai_changes/0.1/253二.1）：布局由编译器生成的类，字段C名为`<源码名>$f`，使导入名的
# 映射宏（宏名来自不含`$`的源码标识符）永远改写不到字段访问。下列类的结构体由
# 运行库手写头文件定义、运行库C按**源码名**访问字段（layout assert也比对原名），
# 故字段保持原名：runtime.h里的Stat/StatVFS（其余手写布局类都是编译器内置类型，
# 在构造处直接mark_fixed_field_layout）。
_RUNTIME_FIXED_LAYOUT_CLASS_NAMES: frozenset[str] = frozenset({
    "viola$os$Stat", "viola$os$StatVFS",
})
FIELD_C_NAME_SUFFIX: str = "$f"

# C99/C11保留字 + C23新增（bool/true/false/alignas/alignof/static_assert/
# thread_local/typeof/typeof_unqual）+ 常见实现扩展（asm/inline/restrict）：
# 生成代码里出现这些名字作标识符即无法编译
C_KEYWORDS: frozenset[str] = frozenset({
    "auto", "break", "case", "char", "const", "continue", "default", "do", "double",
    "else", "enum", "extern", "float", "for", "goto", "if", "inline", "int", "long",
    "register", "restrict", "return", "short", "signed", "sizeof", "static", "struct",
    "switch", "typedef", "union", "unsigned", "void", "volatile", "while",
    "_Alignas", "_Alignof", "_Atomic", "_Bool", "_Complex", "_Generic", "_Imaginary",
    "_Noreturn", "_Static_assert", "_Thread_local",
    "alignas", "alignof", "bool", "false", "static_assert", "thread_local", "true",
    "typeof", "typeof_unqual", "asm",
})

# 生成的C代码按**裸名**调用的C标准库函数（见各处生成的C文本：free见
# runtime/expression/statement的释放代码、memcpy见对象更新形式的副本、
# memset见数组的构造函数、pow/fmod见浮点的`**`与`%`）。它们不是C关键字，
# 但同样会遮蔽：用户的**裸名**符号（函数体的局部变量、形参、返回值槽位、
# 关键字实参名）与它们同名时，同一次函数调用里生成的`free($$_N);`被C读作
# "调用变量free"，报`called object type ... is not a function`
# （`auto free = sq(int x) -> (int r) {...};` + `free(1)`，见.ai_changes/0.1/224五.11）。
# 类成员（`obj->free`）与带命名空间的符号（`main$free`）不在此列：它们不是裸名、
# 不会遮蔽任何东西，故成员名仍只按C关键字改名（见PropertyVariableName.c_self_name）。
C_LIBRARY_FUNCTION_NAMES: frozenset[str] = frozenset({
    "free", "memcpy", "memset", "pow", "fmod",
})

# 编译器生成代码里**函数体作用域**的固定裸C名：每个生成的C函数都有一个隐式
# 形参`viola$threads$Listener *listener`（见FunctionName.as_define_name），
# 函数体内的栈操作/异常/等待代码一律按裸名`listener`引用它。用户的形参、局部量、
# 返回值槽位或关键字实参同名时会遮蔽它：`viola$threads$pushStackA(listener->
# currentThreadId, ...)`被C读作对用户变量的成员访问，合法程序编不过
# （实测`sq f(int32 listener)`：报告"member reference type 'int' is not a
# pointer"，见.ai_changes/0.1/64一·新259.9与260五·A1）。故与C关键字/库函数名同等
# 处理：裸名一律改名（成员名`obj->listener`不受影响，它不是裸名）。
# 异步包装函数的元组形参（原`params`/`returns`）改用含`$`的内部名（见
# AsyncFuncName._tuple_define_name与.ai_changes/0.1/260五·A3），用户形参可以叫
# `params`/`returns`，无需进入本集合。
C_INTERNAL_PARAMETER_NAMES: frozenset[str] = frozenset({"listener"})

# 函数体作用域里必须改名的裸C名全集（见mangle_bare_c_name）
C_RESERVED_BARE_NAMES: frozenset[str] = C_KEYWORDS | C_LIBRARY_FUNCTION_NAMES | C_INTERNAL_PARAMETER_NAMES


def mangle_bare_c_name(c_name: str) -> str:
    """把函数体作用域里的**裸C名**改成不与生成代码冲突的标识符（追加C_KEYWORD_SUFFIX）。

    判据是C关键字与"生成的C按裸名调用的C标准库函数名"的并集
    （C_RESERVED_BARE_NAMES，见.ai_changes/0.1/224五.11）：局部变量/形参/返回值
    槽位/关键字实参名在C里都是裸名，与`free`这类库函数同名时会把生成代码里
    同名的库函数调用遮蔽，编出的C无法编译。

    成员（`obj->名`）、带命名空间的符号（`main$名`）不是裸名、不会遮蔽，故
    仍走mangle_c_keyword（只按C关键字改名）：原生类的成员名由手写C声明，
    多改一次反而会与运行库的结构体定义对不上。
    """
    return c_name + C_KEYWORD_SUFFIX if c_name in C_RESERVED_BARE_NAMES else c_name


def mangle_c_keyword(c_name: str) -> str:
    """把一个C名里的C关键字裸名改成合法标识符（追加C_KEYWORD_SUFFIX）。

    c_name: 待检查的C名（可能带`$`与`.`，如`main$Kind$switch`）。
    return: 不含`$`与`.`、且恰为C关键字的名称返回改名后的形式，其余原样返回。

    改名的判据用整串比较：带`$`/`.`的名字（命名空间限定的符号、编译器生成的
    内部名）不可能等于C关键字，故不会被误改；改写是幂等的（`$c`后缀使结果
    不再等于任何关键字），同一符号重复经过本函数结果不变。
    符号表按用户书写的名字登记/查找（见NamedSymbol.__init__的说明），
    `_name`只是C名，故改名不改变查找行为（见.ai_changes/0.1/209二.7）。
    """
    return c_name + C_KEYWORD_SUFFIX if c_name in C_KEYWORDS else c_name


def demangle_c_keyword(c_name: str) -> str:
    """把mangle_c_keyword改过的C名还原成用户书写的名字（见.ai_changes/0.1/221二.8）。

    报错文本里的变量名原先直接取变量对象的C名：与C关键字同名的形参/返回值槽位
    因此显示成`long$c`（见C_KEYWORDS与.ai_changes/0.1/209二.7）。本函数是其逆：
    `$`不是语言标识符字符，故"以$c结尾且去掉后缀恰为C关键字"的判据无歧义且幂等。
    """
    if c_name.endswith(C_KEYWORD_SUFFIX) and c_name[:-len(C_KEYWORD_SUFFIX)] in C_RESERVED_BARE_NAMES:
        return c_name[:-len(C_KEYWORD_SUFFIX)]
    return c_name


# 用户`cpart`文本里**定义**的C函数名 -> 定义它的源文件路径集合（见.ai_changes/0.1/211二.6）。
# `cpart`（含`cpart sq`的函数体）里定义的C函数只能在cpart文本里调用（手册"cpart"与
# "cpart sq"两节）；用户从Viola表达式里直接调用时，名字查找必然失败、报
# "Type <名> not found"——判定本身没错，但消息指向不明（像在说类型没定义）。本表只
# 用于把这条报错换成指向性提示，不参与任何接受/拒绝判定。
_C_PART_FUNCTIONS: dict[str, set[str]] = {}
_C_PART_FUNCTIONS_LOCK: threading.Lock = threading.Lock()

def _is_c_identifier_start(char: str) -> bool:
    """判断字符能否作为C标识符的首字符（字母或下划线）。"""
    return ("a" <= char <= "z") or ("A" <= char <= "Z") or char == "_"


def _is_c_identifier_char(char: str) -> bool:
    """判断字符能否作为C标识符的后续字符（字母、数字、下划线或`$`）。

    `$`是GCC/clang的扩展字符，生成代码的C名大量使用（见is_valid_macro_name）。
    """
    return _is_c_identifier_start(char) or ("0" <= char <= "9") or char == "$"


def _c_part_line_function_name(line: str) -> Optional[str]:
    """从cpart文本的**一行**里取出它定义的C函数名；识别不到时返回None。

    判据（与原正则等价，见.ai_changes/0.1/211二.6）：行首（允许缩进）先有一个
    "返回类型"记号（字母或下划线开头），其后至少一个空白/`*`分隔，再是一个
    "函数名"，函数名之后（可跟空白）紧跟`(`。于是：
    - 行首的C调用语句（`foo(1);`）不匹配——返回类型与函数名之间没有分隔；
    - 行首的`if (`/`while (`这类控制流不匹配——`(`处读不出函数名；
    - `#define`行以`#`开头，同样不匹配。
    返回类型写在上一行（跨行签名）的定义识别不到——此时退化为原有的
    "Type <名> not found"，不影响正确性。

    手写扫描而不是正则：自举（用Viola自身重写编译器）时正则较难实现，用户要求
    编译器源码不使用`re`模块（见.ai_changes/0.1/229一.31）。
    """
    length: int = len(line)
    position: int = 0
    while position < length and (line[position] == " " or line[position] == "\t"):
        position += 1
    if position >= length or not _is_c_identifier_start(line[position]):
        return None
    # 返回类型记号
    position += 1
    while position < length and _is_c_identifier_char(line[position]):
        position += 1
    while True:
        # 至少一个空白/`*`：把"函数名必须与前面的记号分开"写进循环条件
        separated: bool = False
        while position < length and (line[position] == " " or line[position] == "\t"
                                     or line[position] == "*"):
            separated = True
            position += 1
        if not separated or position >= length or not _is_c_identifier_start(line[position]):
            return None
        start: int = position
        position += 1
        while position < length and _is_c_identifier_char(line[position]):
            position += 1
        name: str = line[start:position]
        # 函数名之后（可跟空白）紧跟`(`即命中；否则本记号是一个修饰词或类型词
        # （`static`、`unsigned`、`int`…），继续往后找
        lookahead: int = position
        while lookahead < length and (line[lookahead] == " " or line[lookahead] == "\t"):
            lookahead += 1
        if lookahead < length and line[lookahead] == "(":
            return name


def register_c_part_c_functions(text: str, src_path: str) -> None:
    """登记一段用户`cpart`文本里定义的C函数名（见.ai_changes/0.1/211二.6）。

    :param text: 用户书写的cpart原文。
    :param src_path: 该cpart所在的源文件路径（报错文本里展示）。
    """
    names: set[str] = set()
    for line in text.split("\n"):
        name: Optional[str] = _c_part_line_function_name(line)
        if name is not None and name not in C_KEYWORDS:
            names.add(name)
    if len(names) == 0:
        return
    with _C_PART_FUNCTIONS_LOCK:
        for name in names:
            _C_PART_FUNCTIONS.setdefault(name, set()).add(src_path)


def c_part_c_function_paths(name: str) -> set[str]:
    """查询某名字是否为某个`cpart`块里定义的C函数；是则返回定义所在源文件路径集合。

    名字带命名空间限定（`$`或`.`连接）时按末段查询（用户书写的是末段名）。
    :param name: 用户书写的名字。
    :return: 定义所在源文件路径集合；不是cpart里的C函数时返回空集合。
    """
    with _C_PART_FUNCTIONS_LOCK:
        paths: Optional[set[str]] = _C_PART_FUNCTIONS.get(name)
        if paths is None and ("$" in name or "." in name):
            # 取限定名的末段（`[$.]`分隔）：手写扫描而不是re.split（见开发疑问
            # 记录229一.31，编译器源码不使用`re`模块）
            separator: int = max(name.rfind("$"), name.rfind("."))
            paths = _C_PART_FUNCTIONS.get(name[separator + 1:])
        return set() if paths is None else set(paths)


def c_part_call_hint(name: str, src_path: str) -> str:
    """名字查找失败时的cpart指向性提示后缀。

    只在**引用处所在源文件**里定义过该名字时才给提示：`cpart`里的C函数与它的
    定义处在同一个C编译单元（同一个模块的源文件），别的模块里定义的同名C函数
    与本处的查找失败无关，此时仍按原样报查找失败（"Type <名> not found"或
    表达式位置的"Name <名> is not defined"）。
    （本函数供符号表与compiler_vm共用：后者按表达式的口径报名字未定义，
    见.ai_changes/0.1/218二.4a。）
    :param name: 用户书写的名字。
    :param src_path: 引用处的源文件路径（SymbolTable._src_info.path）。
    :return: 提示后缀；不给提示时返回空串。
    """
    if src_path == "" or src_path not in c_part_c_function_paths(name):
        return ""
    return (f": it is a C function defined in a cpart block ({src_path}) and can only be called from "
            f"within cpart code (to call it from Viola code, declare it with 'cpart sq' instead; "
            f"see the manual section about cpart)")


class Symbol(ABC):
    """
    符号类，用于标记一切名称，如标识符、命名空间等。
    """

    def __eq__(self, other: "Symbol") -> bool:
        """
        判断两个符号是否一致。
        """
        return self._name == other._name

    def __hash__(self) -> int:
        """
        获取符号的哈希值。
        """
        # deepcopy 期间 _name 可能尚未设置，回退到 id
        try:
            return hash(self._name)
        except AttributeError:
            return id(self)

    def __init__(self, name: str, kw_type: SymbolType) -> None:
        """
        初始化符号。
        name是符号名称，kw_type是符号类型。
        """
        self._name: str = name
        self._kw_type: SymbolType = kw_type

    def __str__(self) -> str:
        return self._name

    @property
    def kw_type(self) -> SymbolType:
        """
        获取符号类型。
        """
        return self._kw_type

    @property
    def name(self) -> str:
        """
        获取符号名称。
        """
        return self._name

    def rename(self, name: str) -> None:
        """
        重命名符号。
        """
        self._name = name


class Identifier(Symbol):
    """
    标识符类。标识符用于标记变量名、函数名、类名等等。
    """

    def __init__(self, name: str, kw_type: SymbolType) -> None:
        """
        创建标识符。
        """
        super().__init__(name, kw_type)


class NamespaceName(Identifier):
    """
    命名空间名称类。
    """

    def __init__(self, name: str) -> None:
        """
        创建命名空间。
        """
        super().__init__(name, SymbolType.NAMESPACE)


VIOLA_LANG: list[NamespaceName] = [NamespaceName("viola"), NamespaceName("lang")]
VIOLA_LANG_EXCEPTION: list[NamespaceName] = [NamespaceName("viola"), NamespaceName("lang"), NamespaceName("exception")]
VIOLA_LANG_FUNCTION: list[NamespaceName] = [NamespaceName("viola"), NamespaceName("lang"), NamespaceName("function")]
VIOLA_LANG_GRM: list[NamespaceName] = [NamespaceName("viola"), NamespaceName("lang"), NamespaceName("global_resource_manager")]
VIOLA_COLLECTIONS: list[NamespaceName] = [NamespaceName("viola"), NamespaceName("collections")]
VIOLA_IO: list[NamespaceName] = [NamespaceName("viola"), NamespaceName("io")]


class NamedSymbol(Symbol):
    """
    带命名空间的符号。
    """

    def __init__(self, src_info: SourceInfo, namespace: list[NamespaceName], name: str, kw_type: SymbolType) -> None:
        """
        创建带命名空间的符号。
        src_info: 源代码信息，用于在出错时定位源代码。
        namespace: 命名空间。
        name: 符号的名称。
        kw_type: 符号类型。

        C名（_name）与符号表身份键在带命名空间时即`$`连接的用户名。它同时是
        生成的C代码里的标识符，故与C关键字同名的**裸名**必须改名（见
        mangle_c_keyword）：如`int64 long = 0;`原先生成的`viola$lang$int64 long`
        无法编译（见.ai_changes/0.1/209二.7）。改名只落在C名上：查找键仍由调用方
        按用户书写的名字给出（局部变量由statement以源码名登记，见SqDef/BlockStmt），
        形参/返回值则以本对象的name登记，故按名查找处同样接受改名后的形式
        （见SymbolTable._lookup_symbol与__contains__的回退）。

        改名不在此处做：本类还用来构造**语言内部**的裸名符号（如AutoTypeName的
        `auto`、泛型参数），它们的name同时是符号表查找键与类型判据，被改写会破坏
        查找——实测在NamedSymbol里统一改名会让`auto x = ...`报`auto is not defined`
        （statement.py按`(var.type.name, None) in symbol_table`判类型是否已注册）。
        故裸名改名落在真正生成C标识符的两处：局部变量（见LocalVariableName）与
        函数的形参/返回值槽位（见FunctionName的_arg_names/_ret_names）。
        """
        super().__init__("$".join(list(map(lambda n: n.name, namespace)) + [name]), kw_type)
        self._namespace: list[NamespaceName] = namespace
        self._self_name: str = name
        self._src_info: SourceInfo = copy(src_info)
        self._raw_name: str = ".".join(list(map(lambda n: n.name, namespace)) + [name])

    def __str__(self) -> str:
        return self._raw_name

    def as_namespace(self) -> list[NamespaceName]:
        """
        将符号转换为命名空间。
        """
        return self._namespace + [NamespaceName(self._self_name)]

    @property
    def namespace(self) -> list[NamespaceName]:
        """
        获取符号的命名空间。
        """
        return self._namespace

    @property
    def raw_name(self) -> str:
        """
        获取编译前的名称。
        """
        return self._raw_name

    @property
    def src_info(self) -> SourceInfo:
        """
        获取源代码信息。
        """
        return self._src_info


class TypeName(NamedSymbol, ABC):
    """
    类型名称。
    """

    def __init__(self, src_info: SourceInfo, namespace: list[NamespaceName], name: str, kw_type: SymbolType) -> None:
        """
        创建类型。
        src_info: 源代码信息，用于在出错时定位源代码。
        namespace: 命名空间。
        name: 符号的名称。
        kw_type: 符号类型，SymbolType.BASE_TYPE或SymbolType.CLASS。
        """
        super().__init__(src_info, namespace, name, kw_type)
        self._self_name: str = name

    # 是否按身份比较（泛型参数为True：不同泛型函数的同名类型参数
    # 如两个T不是同一类型，其余类型按名称比较实现语义去重）
    _IDENTITY_EQUALS: bool = False

    def __eq__(self, other: object) -> bool:
        """类型按名称比较（语义等价）。泛型参数（GenericArgument）保持身份比较。"""
        if isinstance(other, TypeName) and \
                not self._IDENTITY_EQUALS and not other._IDENTITY_EQUALS:
            return self.name == other.name
        return self is other

    def __hash__(self) -> int:
        if self._IDENTITY_EQUALS:
            return id(self)
        return hash(self.name)

    def __deepcopy__(self, memo: dict) -> "TypeName":
        """类型在深拷贝中共享（视为不可变）：深拷贝返回自身。

        类型之间相互引用（ClassName->methods->FunctionTypeName->args、
        ArrayTypeName->element等）形成巨大的连通图；若随定义深拷贝
        逐实例复制，泛型实例化的深拷贝会退化为对整张类型图的重复
        遍历（实测14亿次调用）。类型的实例化一律通过instantiation
        创建新对象，不原地修改，共享是安全的。
        """
        memo[id(self)] = self
        return self

    @property
    def source_name(self) -> str:
        """获取类型在报错文本中显示的名称（源码形式的书写，如int32[]）。

        与raw_name的区别：raw_name兼作符号表的键与C名称的来源，复合类型的
        raw_name可能是内部C名（如数组的viola$lang$int32$$array），而报错文本
        应当与用户书写的类型一致（见.ai_changes/0.1/7二.6）。默认与raw_name一致。
        """
        return self.raw_name

    @property
    @abstractmethod
    def c_alloc_name(self) -> str:
        """
        获取这一类型（如果是类类型）指向的元素的数据类型。
        """
        pass

    @property
    @abstractmethod
    def c_assigning_name(self) -> str:
        """
        获取赋值时的类型名称，一般是self.c_calling_name + "*"。
        """
        pass

    @property
    @abstractmethod
    def c_calling_name(self) -> str:
        """
        获取调用时的类型名称。如果是类类型，则是指针类型；否则不是。
        """
        pass

    @abstractmethod
    def convertible_to(self, target: "TypeName",
                       symbol_dict: dict[tuple[str, Optional[tuple["TypeName", ...]]], NamedSymbol]) -> bool:
        """
        检查此类型是否可转换为目标类型。
        target: 目标类型。
        symbol_dict: 符号表（self._symbol_table.symbols）。
        """
        pass

    def instantiation(self, real_types: dict["GenericArgument", "TypeName"]) -> "TypeName":
        return self

    @property
    @abstractmethod
    def is_generic(self) -> bool:
        """
        获取该类型是否为泛型类型。
        """
        pass

    @property
    def is_object(self) -> bool:
        """
        获取该类型是否为类类型。
        """
        return False

    @property
    def self_name(self) -> str:
        """
        获取无命名空间的名称。
        """
        return self._self_name

    @property
    @abstractmethod
    def short_name(self) -> str:
        """
        获取名称的缩写。
        """
        pass

    @property
    @abstractmethod
    def used_types(self) -> set["TypeName"]:
        pass


class AnyTypeName(TypeName):
    """
    任意数据类型。仅用于CExpr。
    """

    def __init__(self, src_info: SourceInfo) -> None:
        super().__init__(src_info, VIOLA_LANG, "any", SymbolType.BASE_TYPE)

    @property
    def c_alloc_name(self) -> str:
        raise CompilerException("Can't allocate any type.", self._src_info)

    @property
    def c_assigning_name(self) -> str:
        raise CompilerException("Can't assign any type.", self._src_info)

    @property
    def c_calling_name(self) -> str:
        raise CompilerException("Can't call any type.", self._src_info)

    def convertible_to(self, target: "TypeName",
                       symbol_dict: dict[tuple[str, Optional[tuple["TypeName", ...]]], NamedSymbol]) -> bool:
        return True

    @property
    def is_generic(self) -> bool:
        return False

    @property
    def short_name(self) -> str:
        return "any"

    @property
    def used_types(self) -> set["TypeName"]:
        return set()


class BaseTypeName(TypeName):
    """
    基本数据类型。
    """

    def __init__(self, name: str, short_name: str) -> None:
        """
        创建基本数据类型。
        name: 类型名称。
        short_name: 类型名称的缩写。
        """
        super().__init__(SourceInfo(""), VIOLA_LANG, name, SymbolType.BASE_TYPE)
        self._short_name: str = short_name

    @property
    def c_alloc_name(self) -> str:
        raise CompilerException("Can't allocate base type.", self._src_info)

    @property
    def c_assigning_name(self) -> str:
        return f"{self.name} *"

    @property
    def c_calling_name(self) -> str:
        return f"{self.name} "

    def convertible_to(self, target: "TypeName",
                       symbol_dict: dict[tuple[str, Optional[tuple[TypeName, ...]]], NamedSymbol]) -> bool:
        if self == VOID_PTR or target == VOID_PTR:
            # ptr（C层的void *）形参只接收对象与指针：手册"函数"一节的"ptr形参
            # 可以接收任何对象"与"类型信息"一节的"ptr形参接受一切非基本数据类型
            # 的实参"两处都排除了基本数据类型。原先只判目标是否基本数据类型，
            # 基本类型因而也能传给ptr（如f(42)传进ptr p），生成的C在C编译器
            # 阶段报-Wint-conversion（见.ai_changes/0.1/207五.5）。ptr自身仍可传
            # 给它自己（unsafe代码里常见），故只拦掉其它基本类型
            #
            # 反向同理：ptr实参也不能传给基本类型形参（如int32 k = f(p)）——
            # 手册"类型转换"一节只允许数值类型之间与（子）父类之间按C的隐式
            # 转换处理，C的void *转整型本就是约束违背，生成的C报
            # -Wint-conversion（见p207c1_d2b探针）
            return self == VOID_PTR and target == VOID_PTR
        return isinstance(target, BaseTypeName)

    @property
    def is_generic(self) -> bool:
        return False

    @property
    def short_name(self) -> str:
        return self._short_name

    @property
    def used_types(self) -> set["TypeName"]:
        return {self}


BOOL: BaseTypeName = BaseTypeName("bool", "b")

INT32: BaseTypeName = BaseTypeName("int32", "i32")
# int是int32的别名：两者为同一个TypeName对象，完全等价（见.ai_changes/0.1/151）。
# 因此生成的C类型名为viola$lang$int32，int不再有自己的C类型
# （原先的viola$lang$int仍保留在runtime.h中，供手写C代码使用）。
INT: BaseTypeName = INT32
INT8: BaseTypeName = BaseTypeName("int8", "i8")
INT16: BaseTypeName = BaseTypeName("int16", "i16")
INT64: BaseTypeName = BaseTypeName("int64", "i64")

UINT8: BaseTypeName = BaseTypeName("uint8", "u8")
UINT16: BaseTypeName = BaseTypeName("uint16", "u16")
UINT32: BaseTypeName = BaseTypeName("uint32", "u32")
UINT64: BaseTypeName = BaseTypeName("uint64", "u64")
SIZE_T: BaseTypeName = UINT64
# uint与uint32是同一个类型（.ai_changes/0.1/248二.6的答复"应当视为同一类型"）：
# 两者都是C的uint32_t（runtime.h里viola$lang$uint与viola$lang$uint32都typedef
# uint32_t），原先按两个不同的BaseTypeName登记，重载表里`f(uint)`与`f(uint32)`
# 能并存成两个"同C类型"的声明，`f(1u)`对二者的调用报Ambiguous（字面量类型是
# UINT，精确匹配按名字比较只认其中一个写法）。现在与int/int32同一口径：UINT就是
# UINT32对象，`uint`作为第二个查找名注册（见_register_builtin_types），源码两种
# 写法完全等价；生成的C类型名统一为viola$lang$uint32（ABI相同，runtime.h保留
# viola$lang$uint供手写C代码使用）。
UINT: BaseTypeName = UINT32

FLOAT: BaseTypeName = BaseTypeName("float", "f")
FLOAT32: BaseTypeName = BaseTypeName("float32", "f32")
FLOAT64: BaseTypeName = BaseTypeName("float64", "f64")
FLOAT128: BaseTypeName = BaseTypeName("float128", "f128")
# double不再是源码里可解析的名字（它作为float64的别名注册，见_register_builtin_types
# 与.ai_changes/0.1/45二.12）；DOUBLE对象本身仍保留：双精度字面量（`1.5`）的类型、常量
# 折叠的运算类型（_FOLD_FLOAT_TYPE/_ARITH_FLOAT_RANK）与cpart侧的类型判定都用它。
DOUBLE: BaseTypeName = BaseTypeName("double", "d")
LONG_DOUBLE: BaseTypeName = BaseTypeName("long_double", "ld")

# 同一个C类型的两个Viola写法（见.ai_changes/0.1/226.txt）：`float`与`float32`、
# `long_double`与`float128`各自是**不同的BaseTypeName对象**（C typedef名也不同，
# runtime.h里 typedef long double viola$lang$long_double 与 viola$lang$float128 都指向
# long double），但按C的算术口径它们是同一个类型。double的双精度字面量（其类型是
# DOUBLE）同样与float64是同一算术类型——字面量的类型不经过符号表查找，无法靠注册
# 别名归一（`double`这个**写法**本身已是float64的别名，见_register_builtin_types）。
# 重载解析的"精确匹配"按名字比较时，以双精度字面量调用声明为float64的形参会一个精确
# 匹配都选不出来——min/max那10个重载于是全部靠"可转换"入列，最终报
# `Name viola.math.min is not defined`。
# 键为归一化后的C名。
NUMERIC_TYPE_ALIASES: dict[str, str] = {
    "double": "float64",
    "float": "float32",
    "long_double": "float128",
}


def same_arithmetic_type(left: "TypeName", right: "TypeName") -> bool:
    """判断两个类型在C的算术口径上是否是同一个（见NUMERIC_TYPE_ALIASES）。

    只对**基本类型**做别名归一（double/float64等）；类、元组、数组等仍按对象判等。
    :param left: 第一个类型。
    :param right: 第二个类型。
    :return: 是否同一个算术类型。
    """
    if left == right:
        return True
    if not isinstance(left, BaseTypeName) or not isinstance(right, BaseTypeName):
        return False
    return NUMERIC_TYPE_ALIASES.get(left.self_name, left.self_name)         == NUMERIC_TYPE_ALIASES.get(right.self_name, right.self_name)


# C的通常算术转换里各基本数值类型的(位宽, 有无符号)与浮点等级（见.ai_changes/0.1/227）。
# 口径与expression.py的_FOLD_INT_INFO/_FOLD_FLOAT_RANK/_fold_promote/_fold_usual_arith
# （常量折叠侧）完全一致：同一个表达式的"重载选中的形参"与"折叠出的字面量类型/运行期
# 运算类型"必须给出同一个运算类型，两处口径分叉会让同一份源码在两条路径上给出不同的
# 类型。expression导入symbol（反向导入会成环），故这里另立两张小表——**改动其中一处
# 必须同步另一处**。
# SIZE_T与UINT64、INT与INT32各自是同一个对象（别名），不需要单独的键。uint虽然与
# uint32是同一个C类型（runtime.h里都typedef uint32_t），但按名称是两个不同的
# BaseTypeName，与NUMERIC_TYPE_ALIASES只列浮点别名同一口径：本表只用来算共同类型，
# 不参与"两个类型名是否同一个C类型"的判定（那是same_arithmetic_type的事）。
_ARITH_INT_INFO: dict[BaseTypeName, tuple[int, bool]] = {
    BOOL: (8, False),
    INT8: (8, True), UINT8: (8, False),
    INT16: (16, True), UINT16: (16, False),
    INT32: (32, True), UINT32: (32, False), UINT: (32, False),
    INT64: (64, True), UINT64: (64, False),
}

_ARITH_FLOAT_RANK: dict[BaseTypeName, int] = {
    FLOAT: 1, FLOAT32: 1,
    DOUBLE: 2, FLOAT64: 2,
    FLOAT128: 3, LONG_DOUBLE: 3,
}

# (位宽, 有无符号)与浮点等级各自对应的类型名：与expression.py的_FOLD_INT_TYPE/
# _FOLD_FLOAT_TYPE取同一组名字（32位为INT32、64位无符号为UINT64、浮点为FLOAT/
# DOUBLE/FLOAT128），故两侧算出的运算类型逐名相同（写法上的别名差异由
# same_arithmetic_type归一）。
_ARITH_INT_TYPE: dict[tuple[int, bool], BaseTypeName] = {
    (32, True): INT32, (32, False): UINT32,
    (64, True): INT64, (64, False): UINT64,
}

_ARITH_FLOAT_TYPE: dict[int, BaseTypeName] = {1: FLOAT, 2: DOUBLE, 3: FLOAT128}


def _promoted_int_info(t: TypeName) -> Optional[tuple[int, bool]]:
    """取整型按C的整型提升后的(位宽, 有无符号)（见.ai_changes/0.1/227）。

    C的整型提升：比int窄的类型（8/16位，无论有无符号）一律提升为int——int能表示
    它们的全部值，故提升目标恒为32位有符号（与expression._fold_promote同一口径）。
    :param t: 待判定的类型。
    :return: 提升后的(位宽, 有无符号)；不是基本整型时返回None。
    """
    if not isinstance(t, BaseTypeName):
        return None
    info: Optional[tuple[int, bool]] = _ARITH_INT_INFO.get(t)
    if info is None:
        return None
    return (32, True) if info[0] < 32 else info


def _usual_arithmetic_pair(left: TypeName, right: TypeName) -> Optional[TypeName]:
    """求两个基本数值类型的公共运算类型（C的通常算术转换，见.ai_changes/0.1/227）。

    浮点参与时取等级高者（float < double < long double，整型一律让位于浮点）；
    均为整型时先各自做整型提升，同符号取宽者，符号不同时无符号者更宽（或同宽，
    同秩时无符号胜出）则取无符号——有符号者更宽时它一定能表示无符号者的全部值
    （定宽类型下成立），故取有符号。
    :param left: 第一个类型。
    :param right: 第二个类型。
    :return: 共同类型；任一类型不是基本数值类型（ptr、类、枚举、动态度量类型等）
        时返回None，表示不适用本规则。
    """
    left_float: Optional[int] = _ARITH_FLOAT_RANK.get(left) if isinstance(left, BaseTypeName) else None
    right_float: Optional[int] = _ARITH_FLOAT_RANK.get(right) if isinstance(right, BaseTypeName) else None
    if left_float is not None or right_float is not None:
        return _ARITH_FLOAT_TYPE[max(left_float or 0, right_float or 0)]
    left_info: Optional[tuple[int, bool]] = _promoted_int_info(left)
    right_info: Optional[tuple[int, bool]] = _promoted_int_info(right)
    if left_info is None or right_info is None:
        return None
    if left_info[1] == right_info[1]:
        return _ARITH_INT_TYPE[(max(left_info[0], right_info[0]), left_info[1])]
    unsigned: tuple[int, bool] = left_info if not left_info[1] else right_info
    signed: tuple[int, bool] = left_info if left_info[1] else right_info
    if unsigned[0] >= signed[0]:
        return _ARITH_INT_TYPE[(unsigned[0], False)]
    return _ARITH_INT_TYPE[(signed[0], True)]


def arithmetic_common_type(types: list[TypeName] | tuple[TypeName, ...]) -> Optional[TypeName]:
    """把一串算术类型按C的通常算术转换折算成一个共同类型（见.ai_changes/0.1/227）。

    调用点的实参全是算术类型（整数族/浮点族，含double/float64这类别名写法）时给出
    它们的共同类型，供重载解析在"没有精确匹配"时按它挑选形参表逐参数与之相同的重载：
    `min(1.5f, 2.0)`→double（即float64那个重载）、`min(1, 2.0)`→double、
    `min(uint32 x, int32 y)`→uint32（同秩时无符号胜出，C的口径）。
    C的通常算术转换本是二元的，多个实参按同一规则从左到右折。
    :param types: 实参类型表。
    :return: 共同类型；表里少于两个元素、或任一类型不是基本数值类型时返回None
        （单个实参没有"两个操作数相遇"的转换，且单实参调用已被精确匹配覆盖——
        写法别名由same_arithmetic_type归一）。
    """
    if len(types) < 2:
        return None
    common: TypeName = types[0]
    for t in types[1:]:
        folded: Optional[TypeName] = _usual_arithmetic_pair(common, t)
        if folded is None:
            return None
        common = folded
    return common


VOID_PTR: BaseTypeName = BaseTypeName("ptr", "p")

INT_TYPES: set[BaseTypeName] = {INT, INT8, INT16, INT32, INT64, UINT, UINT8, UINT16, UINT32, UINT64, SIZE_T}

__SHORT_TYPE_CONVERT_CHAIN: list[BaseTypeName] = [INT32, INT64, FLOAT64, FLOAT128]

__BASE_TYPE_CONVERT_CHAIN_BEGINNING: dict[BaseTypeName, int] = {
    BOOL: 0,
    INT: 0,
    INT8: 0,
    INT16: 0,
    INT32: 0,
    INT64: 1,
    UINT: 0,
    UINT8: 0,
    UINT16: 0,
    UINT32: 0,
    UINT64: 1,
    SIZE_T: 1,
    FLOAT: 2,
    FLOAT32: 2,
    FLOAT64: 2,
    FLOAT128: 3,
    DOUBLE: 2,
    LONG_DOUBLE: 3,
    VOID_PTR: 1
}


def base_type_degrade(t1: BaseTypeName, t2: BaseTypeName) -> BaseTypeName:
    """
    对基本数据类型进行退化，并获取退化后的类型。
    t1、t2: 需要退化的类型，将会寻找它们的退化链上的公共类型。
    return: 退化后的类型。
    """
    if t1 == t2:
        return t1
    t1_convert_chain_beginning: int = __BASE_TYPE_CONVERT_CHAIN_BEGINNING[t1]
    t2_convert_chain_beginning: int = __BASE_TYPE_CONVERT_CHAIN_BEGINNING[t2]
    target_type_index: int = max(t1_convert_chain_beginning, t2_convert_chain_beginning)
    return __SHORT_TYPE_CONVERT_CHAIN[target_type_index]


class GenericArgument(TypeName):
    """
    泛型参数类型。

    与TypeName一致按名称比较：类型替换表（real_types）以泛型参数
    为键，同一泛型函数的参数在替换表内外以名称匹配。
    """

    def __init__(self, src_info: SourceInfo, name: str) -> None:
        """
        创建泛型参数类型。
        src_info: 源代码信息。
        name: 参数名。
        """
        super().__init__(src_info, [], name, SymbolType.GENERIC_ARG)

    @property
    def c_alloc_name(self) -> str:
        raise CompilerException("Can't allocate generic argument.", self._src_info)

    @property
    def c_assigning_name(self) -> str:
        raise CompilerException("Generic argument is not instantiated.", self._src_info)

    @property
    def c_calling_name(self) -> str:
        raise CompilerException("Generic argument is not instantiated.", self._src_info)

    def convertible_to(self, target: "TypeName",
                       symbol_dict: dict[tuple[str, Optional[tuple[TypeName, ...]]], NamedSymbol]) -> bool:
        # raise CompilerException("Generic argument is not instantiated.", self._src_info)
        return True

    def instantiation(self, real_types: dict["GenericArgument", TypeName]) -> TypeName:
        # 替换表中未登记的泛型参数按"以自身替换"处理，与
        # PlaceholderSubstitutionDict.__missing__的既有约定一致。
        # 缓存重读时，类模板的方法签名文本（如`Box::<Box::<T>>`）会在实例化过程中
        # 被再次解析：ClassName.instantiation的"本类自身实例"自检会替换目标实例
        # 的类型实参，而那些实参可能是**另一个方法**自身的泛型参数（如repack的
        # `Box::<U>`里的U），不在本次替换表内。原先直接`real_types[self]`以
        # KeyError失败，被compiler_vm当成"符号表缓存不可读"（见.ai_changes/0.1/240
        # 五/D3）。未替换的泛型参数若真的进入代码生成，由c_calling_name等给出
        # "Generic argument is not instantiated."，不会静默生成错误代码。
        if self in real_types:
            return real_types[self]
        return self

    @property
    def is_generic(self) -> bool:
        return True

    @property
    def short_name(self) -> str:
        raise CompilerException("Generic argument is not instantiated.", self._src_info)

    def used_types(self) -> set["TypeName"]:
        return {self}


class DeferredTypeName(TypeName):
    """待定类型占位（见.ai_changes/0.1/223二.1）。

    泛型函数/方法体内，**接收者本身是类型参数**的成员访问与调用
    （`fn f::<T>(T x)` 里的 `x.toString()`、`this.v.toString()`、`a[0].toString()`）
    在模板上无从解析：方法要按实例化后的具体类型查找、绑定的C名与返回类型都要
    等那时才有定论。调用点在模板上以本类型给出"调用的结果类型"，使下游的实参
    检查、赋值检查与运算都能继续——本类型对任何目标都可转换（convertible_to
    恒为真）、不算完全实例化（见_type_is_fully_concrete），与GenericArgument
    在模板上的作用相同。

    与GenericArgument的区别：
    - 按**名称**比较（GenericArgument按身份），故相等的占位类型可以互换；
    - 不登记进符号表，也不作为类型替换表的键；
    - instantiation恒返回自身（"实例化下稳定"）：模板上建立的本对象可能被
      实例化路径复制/遍历，必须以原样穿过，而GenericArgument未登记时会KeyError。
    实例化副本由CallOp._resolve_deferred_callee重做分派，届时本占位不再出现
    （若某条路径漏了重做，C名相关的属性会抛出"未实例化"的编译错误而不是
    生成错误的C代码）。
    """

    # 占位名：写成用户构造不出的形式（与language_marks的标记同一口径）
    NAME: str = "$deferred$"

    def __init__(self, src_info: SourceInfo) -> None:
        super().__init__(src_info, [], DeferredTypeName.NAME, SymbolType.BASE_TYPE)

    @property
    def c_alloc_name(self) -> str:
        raise CompilerException("The type of the expression is not determined yet.", self._src_info)

    @property
    def c_assigning_name(self) -> str:
        raise CompilerException("The type of the expression is not determined yet.", self._src_info)

    @property
    def c_calling_name(self) -> str:
        raise CompilerException("The type of the expression is not determined yet.", self._src_info)

    def convertible_to(self, target: "TypeName",
                       symbol_dict: dict[tuple[str, Optional[tuple[TypeName, ...]]], NamedSymbol]) -> bool:
        # 模板上无从判定：与GenericArgument同样一律放行，实例化副本会重查
        return True

    def instantiation(self, real_types: dict["GenericArgument", TypeName]) -> TypeName:
        return self

    @property
    def is_generic(self) -> bool:
        return True

    @property
    def short_name(self) -> str:
        return DeferredTypeName.NAME

    @property
    def source_name(self) -> str:
        """报错文本里的写法。

        正常路径上本类型不会出现在用户可见的诊断里（实例化副本已重做分派），
        兜底给出"未知"的说法而不是内部占位名。
        """
        return "unknown"

    def used_types(self) -> set["TypeName"]:
        return set()


class PlaceholderSubstitutionDict(dict):
    """未登记的类型参数按"以自身替换"处理的类型替换表。

    泛型方法的模板在泛型类实例上的副本属于此类场景：类的类型实参此时已确定
    （如T→int），方法自身的类型实参则要等调用点给出（如`x.convertTo::<string>`，
    见.ai_changes/0.1/210二.12），故替换表里只登记类的类型实参；方法自身的泛型参数
    被查到时原样返回，留待实例生成时替换（见MethodName.instantiation_full）。

    这样做同时使FunctionTypeName.instantiation的泛型参数过滤保持正确：被登记的
    只有类的类型实参，方法的泛型参数因而留在新类型的泛型参数表中。
    """

    def __missing__(self, key: GenericArgument) -> TypeName:
        return key


class GenericMethodMarker(TypeName):
    """泛型方法实例化请求中的方法标记（带自身泛型参数的方法，见.ai_changes/0.1/210二.12）。

    泛型方法的实例与泛型类的实例一样，只能生成在定义该方法所属类的模块里，而
    模块级的实例化驱动只按"类的实例化请求"收集（Project.finish的不动点迭代对
    每个泛型定义取其名下登记的请求，见.ai_changes/0.1/111）：泛型方法没有独立的
    模块级定义可供驱动，故其请求登记在所属类的请求通道上，形如
    "（标记, 所在类的类型实参..., 方法自身的类型实参...）"（所在类不是泛型类时
    类的实参为空）。标记的名称形如"模板类C名@m@裸方法名@a@自身泛型参数个数"，
    定义方据此找到模板方法，再按请求中的实参实例化出目标方法。

    标记只出现在实例化请求的元组里，不进入任何真实的类型位置：C类型名相关的
    成员不会被调用，实现它们只为满足TypeName的接口。比较按名称进行（与
    TypeName一致），使请求在集合中按内容去重。
    """

    # 标记名称中分隔类与方法的串（源码标识符不含"@"，不会与方法自身名混淆）
    SEPARATOR: str = "@m@"
    # 标记名称中分隔方法名与其自身泛型参数个数的串
    ARG_COUNT_SEPARATOR: str = "@a@"
    # 注册记录中的类型描述前缀（见type_descriptor，解析见resolve_type_name）
    DESCRIPTOR_PREFIX: str = "@method:"

    def __init__(self, src_info: SourceInfo, name: str) -> None:
        """
        创建方法标记。
        src_info: 源代码信息。
        name: 标记名称，形如"模板类C名@m@裸方法名@a@自身泛型参数个数"。
        """
        super().__init__(src_info, [], name, SymbolType.CLASS)
        if GenericMethodMarker.SEPARATOR not in name:
            raise InternalCompilerException(f"Invalid generic method marker: {name}", src_info)

    @classmethod
    def create(cls, src_info: SourceInfo, cls_name: str, method_key: str) -> "GenericMethodMarker":
        """按模板类与模板方法的键（见method_key_of）创建标记。"""
        return cls(src_info, f"{cls_name}{GenericMethodMarker.SEPARATOR}{method_key}")

    @staticmethod
    def method_key_of(bare_name: str, arg_count: int) -> str:
        """获取标识模板方法的键：裸方法名与自身泛型参数个数。

        不用含重载序号的自身名：同一方法在符号表与类的方法表中各有一份
        （序号由set_cls追加而不同，见.ai_changes/0.1/210二.12），
        而裸方法名与泛型参数个数在两侧一致。
        """
        return f"{bare_name}{GenericMethodMarker.ARG_COUNT_SEPARATOR}{arg_count}"

    @property
    def cls_name(self) -> str:
        """获取请求所指的类（模板类）的C名。"""
        return self.name.split(GenericMethodMarker.SEPARATOR, 1)[0]

    @property
    def method_key(self) -> str:
        """获取标记中标识模板方法的键（见method_key_of）。"""
        return self.name.split(GenericMethodMarker.SEPARATOR, 1)[1]

    @property
    def method_bare_name(self) -> str:
        """获取模板方法的裸方法名（不含重载序号与类名）。"""
        return self.method_key.split(GenericMethodMarker.ARG_COUNT_SEPARATOR, 1)[0]

    @property
    def method_arg_count(self) -> int:
        """获取模板方法自身声明的泛型参数个数。"""
        return int(self.method_key.split(GenericMethodMarker.ARG_COUNT_SEPARATOR, 1)[1])

    @property
    def c_alloc_name(self) -> str:
        raise InternalCompilerException("Generic method marker is not a real type.", self._src_info)

    @property
    def c_assigning_name(self) -> str:
        raise InternalCompilerException("Generic method marker is not a real type.", self._src_info)

    @property
    def c_calling_name(self) -> str:
        raise InternalCompilerException("Generic method marker is not a real type.", self._src_info)

    def convertible_to(self, target: "TypeName",
                       symbol_dict: dict[tuple[str, Optional[tuple[TypeName, ...]]], NamedSymbol]) -> bool:
        return False

    @property
    def is_generic(self) -> bool:
        return False

    @property
    def short_name(self) -> str:
        raise InternalCompilerException("Generic method marker is not a real type.", self._src_info)

    @property
    def used_types(self) -> set["TypeName"]:
        return {self}


class VariableName(NamedSymbol):
    """
    变量名。
    """

    def __init__(self, src_info: SourceInfo, namespace: list[NamespaceName], name: str, t: TypeName) -> None:
        """
        创建变量名。
        src_info: 源代码信息。
        namespace: 命名空间。
        name: 变量的名称。
        t: 变量的类型。
        """
        super().__init__(src_info, namespace, name, SymbolType.VARIABLE)
        self._type: TypeName = t
        self._is_global: bool = False
        self._namespace: list[NamespaceName] = namespace
        self._self_name: str = name
        # 函数返回值槽位：C层为指向返回变量的指针形参，
        # 赋值与读取时需要解引用
        self._is_return: bool = False

    @property
    def is_return(self) -> bool:
        """
        获取该变量是否为函数返回值槽位（C层为指针形参）。
        """
        return self._is_return

    @is_return.setter
    def is_return(self, value: bool) -> None:
        """
        设置该变量是否为函数返回值槽位。
        """
        self._is_return = value

    def as_ptr(self) -> str:
        """
        获取指向这一变量的指针。
        """
        return f"&{self.name}"

    @property
    def is_unsafe(self) -> bool:
        """该变量是否携带unsafe标记（unsafe成员，或成员赋值目标带下来的标记）。

        基础实现是**属性本身**（见.ai_changes/0.1/245二.3的答复"可以"）：原先
        `is_unsafe`只定义在PropertyVariableName上，其余变量查它只能靠
        `getattr(self, "is_unsafe", False)`这种鸭子类型写法；而成员赋值的
        目标是LocalVariableName，其标记由AssignStmt.add_var_name从成员的
        PropertyVariableName**拷成`_is_unsafe`属性**带下来（见.ai_changes/0.1/
        191的修复与244五·27）——那个标记存在`_is_unsafe`上，不是`is_unsafe`。
        故本属性同时反映两处：`is_unsafe`（子类给出的属性）与`_is_unsafe`
        （赋值目标带下来的属性）。以实例属性形式存储的`_is_unsafe`优先取、
        类的属性其次（PropertyVariableName定义的是属性、不是实例字段）。
        """
        explicit: bool = getattr(self, "_is_unsafe", False)
        if explicit:
            return True
        # PropertyVariableName（与GlobalVariableName）把标记存成`_is_unsafe`
        # 并另给is_unsafe属性；其余子类没有自己的实现、取到的是本属性。
        # 按MRO从最派生的类往下找第一个is_unsafe属性实现（子类若再派生，
        # 也能取到其基类上的那份），找到本类（VariableName）即停——避免递归
        for klass in type(self).__mro__:
            if klass is VariableName:
                break
            own = klass.__dict__.get("is_unsafe")
            if isinstance(own, property):
                return bool(own.fget(self))
        return False

    @property
    def is_unsafe_managed(self) -> bool:
        """该变量是否由用户手动管理内存（unsafe成员，或其类型为unsafe的类）。

        unsafe变量不参与引用计数：既不retain也不release，其内存由用户在
        wrapper类的__del__中手动清理（手册"unsafe与wrapper"，
        见.ai_changes/0.1/191第4条）。

        标记经is_unsafe查询（见该属性与.ai_changes/0.1/244五·27、245二.3）：
        成员赋值的目标是LocalVariableName，其unsafe标记由AssignStmt.add_var_name
        从成员的PropertyVariableName**拷成`_is_unsafe`属性**带下来（191的修复），
        原先只查`is_unsafe`（属性只定义在PropertyVariableName上）使成员目标的
        标记从未被看到（赋值目标一律按"托管"处理），依赖该判据的路径（引用计数、
        fn体依赖排序、async串行化判据）对`this.unsafe成员 = 值;`因此全部失效。
        """
        return self.is_unsafe or (isinstance(self._type, ClassName) and self._type.is_unsafe)

    @property
    def is_member(self) -> bool:
        """该变量是否表示对象成员（`this.X = ...`形式的赋值目标，C名为`_thisObj->X`）。

        成员赋值不参与常量折叠：本块内对该成员的读取虽可由常量表替代，但对象
        可能在本块之外被读取（如构造函数把对象交给调用方、对象存入成员或数组），
        折叠掉赋值语句会使这些读取得到未初始化的值（见.ai_changes/0.1/193）。
        """
        return getattr(self, "_is_member", False)

    @property
    def is_discard(self) -> bool:
        """该变量是否为丢弃变量（赋值目标为`_`，C名形如`$_discard$<n>`）。

        丢弃变量的C名与源码名不同（源码名为`_`），其值无人读取、由返回元组或
        被调方处理，故既不参与常量折叠也不参与释放逻辑。
        """
        return getattr(self, "_is_discard", False)

    @property
    def free_text(self) -> str:
        """
        获取这一变量的释放文本。

        释放=递减引用计数，归零才真正析构（见.ai_changes/0.1/190）。变量持有一个对象
        即计一次数（分配处计1，赋值/传参写入返回值槽位时retain），故此处递减与
        持有成对；递减后不为0说明仍有其他槽位持有，由最后释放者负责析构。
        """
        if not self.is_object or self.is_unsafe_managed:
            # unsafe变量由用户手动管理内存，不参与引用计数（见.ai_changes/0.1/191）
            return ""
        del_call: str = f"{destructor_name(self._type)}({self.name}, listener);"
        return f"{release_text(self.name, del_call)} {self.name} = NULL;"

    def instantiation(self, new_name: str, t: dict["GenericArgument", TypeName]) -> "VariableName":
        """
        实例化这一变量（如果是泛型参数类型的话）。
        new_name: 新变量名。
        t: 泛型参数的实例化字典。
        """
        new_variable: VariableName = copy(self)
        new_variable._type = new_variable._type.instantiation(t)
        return new_variable

    @property
    def declaration_text(self) -> str:
        """获取将该变量作为局部变量声明的代码文本。

        对象类型的局部变量初始化为NULL：块的清理代码以`if (var)`判断变量
        是否持有对象，若声明处不给初值，异常路径上尚未赋值的变量会保留栈上
        的垃圾值，清理时被误判为有效对象而崩溃（见.ai_changes/0.1/84）。

        非对象类型同样给一个零初值（指针给NULL，其余给0）：生成的代码会在
        变量被定值之前读取它们——被调函数上报异常时没有写入的返回值槽位、
        异步调用构造返回元组时填入的"旧值"（等待后其值才被复制回来，
        见.ai_changes/0.1/199一.6）、以及异常跳转路径上的读取。读未初始化的
        栈值是C层的未定义行为（clang的-Wsometimes-uninitialized据此告警，
        见.ai_changes/0.1/206二.9(c)）。

        **cpart类**（C结构体，按借用处理、不参与引用计数，见is_object）的变量
        在C层同样是**指针**（`<C名> *`），故按指针给NULL初值（第256轮起，见
        .ai_changes/0.1/256二.6的答复"请修复"）：改前落入最后一条"裸声明"分支，
        `Cp c = maybeCp(false);`（被调方没有写返回槽）里的c保留栈上垃圾值，
        随后的更新式/成员读按垃圾指针解引用（实测c12探针0xC0000005）。其余
        类型名仍是**值类型**（泛型占位符等），没有单记号的零初值写法，保持裸声明。
        """
        if self.is_object or isinstance(self._type, (PointerTypeName, ClassName)):
            return f"{self.type_name_pair_calling} = NULL;"
        if type_is_fully_concrete(self._type) and not type_is_borrowed(self._type):
            return f"{self.type_name_pair_calling} = 0;"
        return f"{self.type_name_pair_calling};"

    @property
    def definition_text(self) -> str:
        """获取将该变量定义在文件作用域（模块级全局变量）的代码文本。

        不带初值：文件作用域的静态存储本就零初始化，故无需declaration_text中
        对象类型的"= NULL"。存储确实由本模块提供的模块级变量（有初值，或本模块
        给它赋过值）使用本形式；其余（无初值且本模块从未赋值）只是声明，其存储
        由其他翻译单元提供（典型情形是运行库的C实现），生成extern声明而非定义，
        以免与那份定义重复（见.ai_changes/0.1/168）。
        """
        return f"{self.type_name_pair_calling};"

    @property
    def is_global(self) -> bool:
        """
        获取这一变量是否为全局变量。
        """
        return self._is_global

    @property
    def is_object(self) -> bool:
        """
        获取这一变量是否为对象。

        函数值（闭包、作为值使用的函数）在C层是Function结构体指针、带引用计数，
        按对象管理其生存期（见.ai_changes/0.1/195）。

        cpart类（C结构体）的变量不是对象：结构体由C侧定义、其引用计数约定编译器
        无从得知，故按**借用**处理（见type_is_borrowed）。若按对象处理，
        `SyncPtr sp = f.syncPtr;`会生成`refcount_inc(&(sp)->$refCount)`（编译不过）
        与`SyncPtr.__del__()`的释放调用（方法不存在），见.ai_changes/0.1/204五。
        其余判据不变。

        判定本身只在type_holds_object里写一次：变量的槽位与元组成员、数组元素、
        实参元组槽位等"槽位是否持有其值"的判定必须同一判据，否则同一类型的值在
        一处计了数、另一处不计，计数不平（见.ai_changes/0.1/209一.2f）。
        """
        return type_holds_object(self._type)

    @property
    def raw_name(self) -> str:
        """
        获取变量编译前的名称。
        """
        return f"{'.'.join(map(lambda n: n.name, self._namespace))}.{self._self_name}" if len(
            self._namespace) > 0 else self._self_name

    @property
    def self_name(self) -> str:
        """
        获取不带命名空间的变量名。
        """
        return self._self_name

    @property
    def type(self) -> TypeName:
        """
        获取变量的数据类型。
        """
        return self._type

    def resolve_auto_type(self, real_type: TypeName) -> None:
        """写入自动推断出的类型（声明为auto的变量，见.ai_changes/0.1/194）。

        auto变量（闭包声明`auto f = sq(...) -> (...) {...};`）的类型对象是
        AutoTypeName：推断出真实类型后整体替换该对象，而不是只记录在
        AutoTypeName内部。类型的使用处会按真实类型做isinstance判断（如函数
        类型）、读取其专有属性（args/returns/c_*_cast_text），也会据类型判定
        变量是否为对象——这些在以AutoTypeName为变量类型时全部失配（实测经
        auto变量调用闭包时，CallOp.return_type读取FunctionTypeName的returns
        属性而抛AttributeError，编译过程中断）。

        非auto声明的变量不在此列：其类型已是具体类型，调用方（statement.py的
        声明语句与丢弃变量推断）只在本方法适用的场合调用。
        """
        if self._type.name != "auto":
            raise InternalCompilerException(
                f"Variable {self.raw_name} is not declared with auto type.", self._src_info)
        self._type = real_type

    @property
    def type_name(self) -> str:
        """
        获取变量的数据类型名称。
        """
        return self._type.name

    @property
    def type_name_pair_assigning(self) -> str:
        """
        获取变量在赋值时的声明。
        """
        return f"{self._type.c_assigning_name}{self.name}"

    @property
    def type_name_pair_calling(self) -> str:
        """
        获取变量在调用时的声明。
        """
        return f"{self._type.c_calling_name}{self.name}"


class GlobalVariableName(VariableName):
    """
    全局变量名。
    """

    def __init__(self, src_info: SourceInfo, namespace: list[NamespaceName], name: str, t: TypeName) -> None:
        """
        创建变量名。
        src_info: 源代码信息。
        namespace: 命名空间。
        name: 变量的名称。
        t: 变量的类型。
        """
        super().__init__(src_info, namespace, name, t)
        self._is_global: bool = True
        # 模块级访问修饰符（0.1起，默认public）
        self._modifier: Modifier = Modifier.PUBLIC

    @property
    def modifier(self) -> Modifier:
        """
        获取该全局变量的模块级访问修饰符。
        """
        return self._modifier

    @modifier.setter
    def modifier(self, value: Modifier) -> None:
        """
        设置该全局变量的模块级访问修饰符。
        """
        self._modifier = value


class PseudoDefaultParamName(GlobalVariableName):
    """泛型函数**伪实例**的默认形参在模板体内的占位名（见.ai_changes/0.1/24一.23/二.11）。

    泛型模板体内以泛型实参调用带默认形参的泛型函数（`inner::<T>(x)`）时，调用点
    解析到的是**伪实例**（类型实参仍含泛型参数，代码不生成），其默认值存储无从
    指出：模板自身的定义在模块完成时被剥离（见Project._initialize_all_symbols），
    故模板声明处的`$default$`全局变量根本不生成，引用它会得到未定义的C符号；
    而调用点该取哪个实例的默认值要等到实例化（类型实参换成具体类型）才确定。

    故此处登记一个**待定**的占位名：调用点的实参表在实例化时逐项instantiation
    （见CallOp.instantiation），本类在该时机按类型实参解析出具体实例，交出其
    默认形参的全局变量（`<模块>$<实例名>$default$<形参名>`，见set_default_params），
    使实例化后的代码引用的是**该实例**自己的默认值存储——与直接写
    `inner::<int>(x)`省略实参的调用点取同一份存储、同一时刻求值（模块初始化文本，
    见FuncDef._get_default_params_init），故各实例的默认值互不干扰。

    类型实参仍含泛型参数时（外层仍是伪实例，其代码同样不生成）原样保留，不解析。
    """

    def __init__(self, src_info: SourceInfo, namespace: list[NamespaceName], name: str, t: TypeName,
                 template: "FunctionName", template_args: tuple[TypeName, ...], param_name: str,
                 symbol_table: "SymbolTable") -> None:
        """
        创建伪实例的默认形参占位名。
        template: 泛型函数模板的声明（实例化时据它查实例）；
        template_args: 伪实例创建时给出的类型实参（可能仍含泛型参数）；
        param_name: 形参在默认形参表里的键（C名，见FunctionName.set_default_params）；
        symbol_table: 创建该伪实例的符号表（实例化时用它查具体实例）。
        """
        super().__init__(src_info, namespace, name, t)
        self._template: "FunctionName" = template
        self._template_args: tuple[TypeName, ...] = template_args
        self._param_name: str = param_name
        self._symbol_table: "SymbolTable" = symbol_table

    def instantiation(self, new_name: str, t: dict["GenericArgument", TypeName]) -> "VariableName":
        """实例化时把占位换成该实例的默认形参存储（见类文档）。"""
        concrete: tuple[TypeName, ...] = tuple(a.instantiation(t) for a in self._template_args)
        if all(not isinstance(a, GenericArgument) for a in concrete):
            instance: "FunctionName" = self._symbol_table.get_generic_func_instance(self._template, concrete)
            param: Optional[VariableName] = instance.default_params.get(self._param_name)
            if param is not None:
                return param
        # 类型实参仍含泛型参数：本定义（外层模板）的代码不生成，占位名不会进入C
        return super().instantiation(new_name, t)


class PseudoMethodDefaultParamName(GlobalVariableName):
    """泛型**方法**伪实例的默认形参在模板体内的占位名（见.ai_changes/0.1/220二.1，本轮落实）。

    与PseudoDefaultParamName（泛型函数，见.ai_changes/0.1/24一.23/二.11与220三.8）同构，
    只是解析目标换成"泛型方法的实例"：泛型类/泛型方法的方法体内以泛型实参调用带默认
    形参的泛型方法并省略实参时（`this.repeat::<M>(v)`），调用点解析到的是伪实例，
    原先MethodName.instantiation_pseudo把**模板自己的**默认形参对象原样拷进伪实例，
    生成的C因而不带实例序号（`Pair__0$repeat$_0$_0$_0$_0(_this, v,
    repeat$_0$$default$times, ...)`，而实际定义的存储是`repeat$_0$_0$_0$_0$$default$times`）
    ——C阶段`use of undeclared identifier`（实测探针scratch_M220/agPseudo/p03_pseudomethod）。

    故此处登记**待定**占位名，在实例化时（见CallOp.instantiation，本类的instantiation
    被逐项调用）按调用点的接收者类型与方法的类型实参解析出具体实例，交出**该实例自己**
    的默认形参存储——与直接写`this.repeat::<int>(v)`省略实参的调用点取同一份存储、
    同一时刻求值，故各实例的默认值互不干扰。

    解析走与调用点**同一条**路径（SymbolTable.get_generic_method_instance），故实例名、
    实例请求的登记与AttrOp重新解析出的目标方法完全一致（见AttrOp.generic_method_info）。
    类型实参仍含泛型参数时（外层仍是伪实例，其代码同样不生成）原样保留，不解析。
    """

    def __init__(self, src_info: SourceInfo, namespace: list[NamespaceName], name: str, t: TypeName,
                 caller: "ClassName", method_name: str, method_args: tuple[TypeName, ...],
                 param_name: str, symbol_table: "SymbolTable") -> None:
        """
        创建伪实例的默认形参占位名。
        caller: 调用点的接收者类型（伪实例创建时的类，可能是泛型类模板或类型实参
            仍含泛型参数的泛型实例类）；
        method_name: 被调泛型方法的裸方法名（不含重载序号与类名）；
        method_args: 伪实例创建时给出的**方法自身**的类型实参（可能仍含泛型参数）；
        param_name: 形参在默认形参表里的键（C名，见FunctionName.set_default_params）；
        symbol_table: 创建该伪实例的符号表（实例化时用它查具体实例）。
        """
        super().__init__(src_info, namespace, name, t)
        self._caller: "ClassName" = caller
        self._method_name: str = method_name
        self._method_args: tuple[TypeName, ...] = method_args
        self._param_name: str = param_name
        self._symbol_table: "SymbolTable" = symbol_table

    def instantiation(self, new_name: str, t: dict["GenericArgument", TypeName]) -> "VariableName":
        """实例化时把占位换成该实例的默认形参存储（见类文档）。"""
        concrete: tuple[TypeName, ...] = tuple(a.instantiation(t) for a in self._method_args)
        caller: TypeName = self._caller.instantiation(t)
        if isinstance(caller, ClassName) and all(not isinstance(a, GenericArgument) for a in concrete):
            # 接收者已具体（泛型类模板按本次替换得到实例类；泛型实例类得到同一实例类）
            instance, _ = self._symbol_table.get_generic_method_instance(caller, self._method_name, concrete)
            if not instance.is_pseudo_generic_method:
                param: Optional[VariableName] = instance.default_params.get(self._param_name)
                if param is not None:
                    return param
        # 类型实参仍含泛型参数：本定义（外层模板）的代码不生成，占位名不会进入C
        return super().instantiation(new_name, t)


class Modifier(Enum):
    """
    访问权限（0.1起按模块语义解释）。
    public: 任何其他模块都可以访问。
    protected: 只能被同一模块中的其他成员访问。
    private: 只能被自身（类成员为类自身，模块成员为模块自身）访问。
    无访问修饰符的默认情况为public。
    """
    PUBLIC = 0
    PROTECTED = 1
    PRIVATE = 2


class PropertyVariableName(VariableName):
    """
    属性变量名。
    """

    def __init__(self, src_info: SourceInfo, namespace: list[NamespaceName], name: str, t: TypeName, modifier: Modifier,
                 is_static: bool) -> None:
        """
        创建属性变量名。
        src_info: 源代码信息。
        namespace: 命名空间。
        name: 变量的名称。
        t: 变量的类型。
        modifier: 访问权限。
        is_static: 是否为静态。
        """
        super().__init__(src_info, namespace, name, t)
        self._modifier: Modifier = modifier
        self._is_static: bool = is_static
        self._is_unsafe: bool = False
        # 只读成员（初始化之后不可赋值，见.ai_changes/0.1/209二.4）：
        # 由add_property的is_read_only置位，读取不受影响
        self._is_read_only: bool = False
        # 字段C名保持源码名（不加`$f`后缀）：由ClassName.add_property按所属类
        # 的布局来源置位（见c_self_name与.ai_changes/0.1/253二.1）
        self._c_name_fixed: bool = False

    @property
    def is_static(self) -> bool:
        """
        获取该属性是否为静态属性。
        """
        return self._is_static

    @property
    def is_read_only(self) -> bool:
        """
        获取该属性是否为只读成员（初始化之后不可赋值）。

        只读成员是**编译器预定义的原生类**（如viola.lang.slice的start/end/step）
        的字段：用户只能经字面量构造这类值，逐个字段赋值会与其"是否写出"的标志
        （slice的hasStart/hasEnd）不一致（见.ai_changes/0.1/209二.4）。用户自己声明的
        成员不置该标志（仍可在构造函数中赋值）。
        """
        return self._is_read_only

    @property
    def modifier(self) -> Modifier:
        """
        获取该属性的访问权限级别。
        """
        return self._modifier

    @property
    def is_unsafe(self) -> bool:
        """
        获取该属性是否为非安全成员（允许重新赋值）。
        """
        return self._is_unsafe

    @property
    def self_name_with_class(self) -> str:
        return self._namespace[-1].name + "." + self._self_name

    @property
    def c_self_name(self) -> str:
        """
        获取该成员在C代码中使用的裸名（结构体字段名、`->`访问与赋值目标的写法）。

        成员名取自用户书写的self_name，不带命名空间前缀，因此成员名与C关键字同名时
        （如`public int64 double;`）编出的C结构体字段与`obj->double`无法编译，需按
        同一规则加后缀（见.ai_changes/0.1/209）。生成C文本的五处应改用本属性——
        结构体字段定义（definition.py）、`->`成员访问（expression.py的AttrOp.text）、
        构造函数里的成员赋值目标（statement.py）、方法与析构里的成员赋值目标
        （statement.py的set_member_receiver）、对象更新形式与副本的成员读写
        （expression.py，按prop.self_name/attr枚举成员的循环）；诊断文本与按名
        查找仍用self_name。

        **布局由编译器生成的类：字段C名一律带`$f`后缀**（.ai_changes/0.1/253二.1的
        答复(a)）。字段名原先就是源码名，而`from 模块 import *`会为被导入的类名
        发出`#define Foo helper$Foo`；当另一个模块的类有同名字段`Foo`时，生成
        代码里的`h->Foo`被宏改写成`h->helper$Foo`，C报
        `no member named 'helper$Foo' in 'struct mid$Holder'`（探针
        p17_field_macro2）。`$f`后缀含`$`，而导入名映射宏的宏名来自源码标识符
        （不允许`$`），两者永不匹配；后缀由源码名确定性生成、跨模块一致。
        cpart里的`_this->Foo`由cpart块的字段名映射（#define Foo Foo$f，见
        statement.CStmt.c_part_name_mapping）衔接。

        以下三类保持原C名（`_c_name_fixed`，布局不是编译器生成的或运行库按
        源码名访问）：
          - 编译器内置/原生绑定类的字段（string的length、slice的start/end/step、
            Function的asyncPtr、Exception的message等，runtime.h/exception.c等
            手写C按原名访问）；
          - 运行库手写结构体的wrapper类（viola.os.Stat/StatVFS，runtime.h与os.c
            按原名访问，layout assert也比对原名）；
          - cpart类（C结构体由用户头文件定义，字段名是用户的C名）。
        以`$`开头的内部字段（$refCount/$parent/$$vtable）本就含`$`，不加后缀。
        """
        mangled: str = mangle_c_keyword(self._self_name)
        if self._is_static or self._c_name_fixed or self._self_name.startswith("$"):
            return mangled
        return mangled + FIELD_C_NAME_SUFFIX


class LocalVariableName(VariableName):
    """
    临时变量名。
    """

    def __init__(self, src_info: SourceInfo, name: str, t: TypeName) -> None:
        """
        创建变量名。
        src_info: 源代码信息。
        name: 变量的名称。
        t: 变量的类型。

        函数体作用域里的局部变量在C里是**裸名**（无命名空间前缀），故与C关键字
        同名时必须改名（见mangle_c_keyword与.ai_changes/0.1/209二.7）：`int64 long = 0;`
        原先生成的`viola$lang$int64 long = 0;`无法编译。编译器生成的名字（临时变量
        的`$$_28`、成员赋值目标的`_thisObj->成员`等）都含`$`或`.`，不会被误改；
        代码块作用域内的同名变量随后由statement按`名字$序号`重命名（见SqDef/
        BlockStmt.add_var_name），带`$`的名字同样不受影响。
        """
        super().__init__(src_info, [], name, t)
        # 局部变量/编译器生成的临时变量在C里都是裸名：C关键字与生成的C按裸名
        # 调用的库函数名（free/memcpy/…）都要改名（见mangle_bare_c_name与
        # .ai_changes/0.1/224五.11）
        self._name = mangle_bare_c_name(self._name)


# 泛型类型实例化解析中"正在解析"的(类型对象, 替换表)集合（见ClassName.instantiation
# 的重入守卫与.ai_changes/0.1/237五·D9）：成员签名里嵌套的自引用会让解析在自检处
# 递归回同一次解析，无守卫时无限递归。编译在同一进程的多个工作线程上进行，故
# 按线程各持一份（不同线程各自解析、互不影响）。
_INSTANTIATION_LOCAL = threading.local()


def _instantiation_in_progress() -> set:
    """获取本线程的"正在解析"集合（见ClassName.instantiation）。"""
    result = getattr(_INSTANTIATION_LOCAL, "keys", None)
    if result is None:
        result = set()
        _INSTANTIATION_LOCAL.keys = result
    return result


def _instance_fill_stack() -> list:
    """获取本线程"正在填充成员"的泛型实例栈（见GenericTable.get_cls_instance）。

    栈元素是(泛型定义C名, 实例C名)；实例化成员时入栈，成员填充结束后出栈。
    自嵌套泛型族（`class Box::<T>`的成员返回`Box::<Box::<T>>`）的实例化会
    一层层产生更深的新实例（Box::<int32> → Box::<Box::<int32>> → …），
    每一层都由上一层的成员填充发起：栈上同族实例的条数即该递归链当前的深度，
    与类型结构上的嵌套层数共同受MAX_SELF_NESTING_DEPTH约束，超过上限的更深
    一层起只登记"未展开壳"，编译才不会无限展开（见.ai_changes/0.1/45二.1的答复
    与240五/D1、D3）。
    """
    result = getattr(_INSTANTIATION_LOCAL, "fill_stack", None)
    if result is None:
        result = []
        _INSTANTIATION_LOCAL.fill_stack = result
    return result


# 自嵌套泛型族（`class Box::<T>`的成员签名写`Box::<Box::<T>>`）的自动展开深度
# 上限（见.ai_changes/0.1/45二.1的答复"引入递归深度上限"与240五/D1）。
# 实例化这样的族时，每一层的成员填充都会请求更深一层的新实例
# （Box::<int32> → Box::<Box::<int32>> → …）：模板体内提及的更深层实例最多
# 自动展开到本层数，**超过上限**的更深层只登记"未展开壳"（类型可写；模板体内
# 需要该层的方法体被丢弃并告警；源码里显式写出该层时经fill_instance_on_demand
# 按需补齐成员，不受上限影响）。取值只需小到不显著拖慢编译：4相对"只展开
# 第一层"的差别是模板体内多自动展开几层。
#
# 取值可用环境变量VIOLA_MAX_SELF_NESTING_DEPTH配置（见.ai_changes/0.1/46二.1的答复
# "考虑允许配置"）：只接受正整数，配置错误（非整数/零/负数）按默认值处理并给出
# 一条WARNING，不中断编译——配置错误不该让本来正确的程序编不过。上限只影响
# "模板体内自动展开到第几层"，源码里显式写出的类型始终按需补齐，故调大它只
# 增加编译期的工作量、调小它只让更多层需要显式写出，两者的产物都确定
# （同一设置下两次全量编译的C逐字节一致）。
MAX_SELF_NESTING_DEPTH_DEFAULT: int = 4
MAX_SELF_NESTING_DEPTH_ENV_VAR: str = "VIOLA_MAX_SELF_NESTING_DEPTH"


def _parse_self_nesting_depth(raw: Optional[str]) -> Optional[int]:
    """解析自嵌套展开深度上限的配置文本（见max_self_nesting_depth）。

    只接受十进制正整数（允许前后空白）；未设置/空串/非十进制整数/非正数都
    返回None，由调用方按默认值处理。
    """
    if raw is None:
        return None
    text: str = raw.strip()
    if text == "":
        return None
    try:
        value: int = int(text, 10)
    except ValueError:
        return None
    return value if value > 0 else None


# 进程启动时读入的深度上限（见max_self_nesting_depth）：一个编译进程内配置固定，
# 同一工程的产物不受"何时第一次用到"的影响。配置错误的信息在此暂存，等第一次
# 用到深度上限时再经Logger报出（模块导入期日志器尚未就绪，见Logger.log）。
_SELF_NESTING_DEPTH_ENV_RAW: Optional[str] = os.environ.get(MAX_SELF_NESTING_DEPTH_ENV_VAR)
_SELF_NESTING_DEPTH: Optional[int] = _parse_self_nesting_depth(_SELF_NESTING_DEPTH_ENV_RAW)
MAX_SELF_NESTING_DEPTH: int = \
    _SELF_NESTING_DEPTH if _SELF_NESTING_DEPTH is not None else MAX_SELF_NESTING_DEPTH_DEFAULT
# 尚未报出的配置错误信息（None表示配置正确或从未用到，见max_self_nesting_depth）
_SELF_NESTING_DEPTH_WARNING: Optional[str] = None
if _SELF_NESTING_DEPTH_ENV_RAW is not None and _SELF_NESTING_DEPTH_ENV_RAW.strip() != "" \
        and _SELF_NESTING_DEPTH is None:
    _SELF_NESTING_DEPTH_WARNING = (
        f"Environment variable {MAX_SELF_NESTING_DEPTH_ENV_VAR}="
        f"{_SELF_NESTING_DEPTH_ENV_RAW!r} is not a positive integer; "
        f"using the default {MAX_SELF_NESTING_DEPTH_DEFAULT}."
    )


def max_self_nesting_depth() -> int:
    """获取自嵌套泛型自动展开的深度上限（见MAX_SELF_NESTING_DEPTH）。

    默认MAX_SELF_NESTING_DEPTH_DEFAULT，可用环境变量
    VIOLA_MAX_SELF_NESTING_DEPTH覆盖（见.ai_changes/0.1/46二.1的答复"考虑允许
    配置"）。环境变量在进程启动时读入一次（import本模块时），非法取值按默认值
    处理：首次调用时经Logger给出一条WARNING说明变量名与取值，之后不再重复；
    编译本身照常进行（见上方_parse_self_nesting_depth的判据）。
    """
    global _SELF_NESTING_DEPTH_WARNING
    if _SELF_NESTING_DEPTH_WARNING is not None:
        message: str = _SELF_NESTING_DEPTH_WARNING
        _SELF_NESTING_DEPTH_WARNING = None
        try:
            Logger("Symbol").warning(message)
        except InternalCompilerException:
            # 日志文件尚未打开（配置错误在第一次用到深度上限时才能报出，可能早于
            # 日志器就绪，见Logger.log先打印后写文件）：消息已打印到控制台，日志
            # 文件那条略过，编译照常进行
            pass
    return MAX_SELF_NESTING_DEPTH


def _self_nesting_depth(class_name: "ClassName", t: tuple[TypeName, ...]) -> int:
    """实例相对同族模板的自嵌套层数（见_is_self_nesting_instance）。

    `Box::<int32>`为1，`Box::<Box::<int32>>`为2；同族实例可以出现在别的
    组合类型里（数组元素、元组成员、函数形参/返回、其它泛型的实参），
    逐层递归计入（见_same_family_nesting_depth）。
    """
    depth: int = 1
    for x in t:
        depth = max(depth, 1 + _same_family_nesting_depth(class_name, x))
    return depth


def _same_family_nesting_depth(class_name: "ClassName", t: TypeName) -> int:
    """单个类型里同族实例的最大嵌套层数（不含同族实例时为0）。

    供_self_nesting_depth使用：同族实例按其类型实参递归计数（`Box::<T>`与
    `Box::<Box::<int32>>`这类实例、含伪实例的实例同样适用）；组合类型
    （数组/元组/函数类型）递归其成员；别的泛型实例（如
    `Pair::<Box::<int32>, string>`）也递归其类型实参——同族实例可以嵌在
    其它泛型里再被请求，不数进去会让深度上限对这类形状失效；其余类型计0。
    """
    if isinstance(t, ArrayTypeName):
        return _same_family_nesting_depth(class_name, t.element_type)
    if isinstance(t, FunctionTypeName):
        return max([_same_family_nesting_depth(class_name, x)
                    for x in t.args + t.returns] + [0])
    if isinstance(t, TupleTypeName):
        return max([_same_family_nesting_depth(class_name, x) for x in t.types] + [0])
    if isinstance(t, ClassName):
        if t._generic_origin is not None and t._generic_origin.name == class_name.name:
            return _self_nesting_depth(class_name, t._generic_actual_args)
        return max([_same_family_nesting_depth(class_name, x)
                    for x in t._generic_actual_args] + [0])
    return 0


def _template_instantiation_depth() -> int:
    """获取本线程"正在实例化模板代码"的嵌套深度（见template_instantiation_scope）。"""
    return getattr(_INSTANTIATION_LOCAL, "template_depth", 0)


@contextmanager
def template_instantiation_scope() -> Iterator[None]:
    """本线程进入/退出一层"模板代码的实例化"（SqDef的各个实例化入口，见definition）。

    作用域内由实例化代码解析出的类型引用（方法体、形参/返回值、闭包体等按类型
    实参替换后重新解析出的类型）**不得**把"未展开的泛型实例壳"就地补齐（见
    GenericTable.fill_instance_on_demand）：壳的成员填充只由**源码里显式写出**
    的类型触发——那是用户表达"这一层要被展开"的唯一途径；模板代码里提及更深层
    的类型只走到自嵌套深度上限为止（见MAX_SELF_NESTING_DEPTH与
    GenericTable._is_self_nesting_instance），上限之内正常自动化，超过上限的
    那一层起是壳、就地补齐会让壳进入生成列表并从其方法体再要求更深一层，
    编译无从终止（见.ai_changes/0.1/240五/D1与45二.1）。
    壳停留在壳状态时，其成员查找以UninstantiatedGenericInstanceException报出，
    由ClassDef.instantiation跳过相关方法（见definition.ClassDef.instantiation）。
    """
    depth: int = _template_instantiation_depth()
    _INSTANTIATION_LOCAL.template_depth = depth + 1
    try:
        yield
    finally:
        _INSTANTIATION_LOCAL.template_depth = depth


def _class_receiver_derives_from(derived: TypeName, base: TypeName) -> bool:
    """derived是否为base本身或其派生类（沿父类链；见.ai_changes/0.1/240五/D6）。

    只用于方法表继承时的"最派生者胜"去重：接收者类型都是类或其泛型实例，
    比较按类同一性（TypeName按名比较）与父类链；泛型实例的父类链在
    ClassName.instantiation里按实例重建，故实例之间的继承关系同样成立。
    """
    current: Optional[TypeName] = derived
    while isinstance(current, ClassName):
        if current == base:
            return True
        current = current.parent
    return False


def type_representation_compatible(source: "TypeName", target: "TypeName") -> bool:
    """判断两个类型在C层的**表示**是否相同（泛型实例协变的前提，见.ai_changes/0.1/261五·D2）。

    泛型实例之间的协变（`Box::<int32>`赋给`Box::<int64>`）只是把同一个对象按
    目标实例的结构体读取，既不复制也不逐成员转换，故两边的类型实参必须在C层
    逐位同构；否则目标实例按错误的布局读成员（实测`Box::<int32>`按
    `Box::<int64>`读到4294967291、`Box::<int32[]>`按`Box::<int64[]>`越界读
    堆内存）。判据：
      - 同名类型：相同；
      - 基本类型/枚举：C类型名相同（`int`与`int32`是同一对象；枚举与它的
        基于类型在C层同型）；
      - 普通类（含字符串、不同模板的实例之间）：C层都是指针，按目标类型访问
        共享前缀，转换合法性已由convertible_to判定，故视为相同；
      - 同一模板的两个实例：逐实参递归（内层实例按自己的布局被访问）；
      - 数组/元组/函数值：递归成分/签名（元素宽度不同则布局不同）；
      - 泛型参数、`any`、`DeferredTypeName`等：不可判定，按不相同处理。
    """
    if isinstance(source, GenericArgument) or isinstance(target, GenericArgument):
        return False
    if isinstance(source, AnyTypeName) or isinstance(target, AnyTypeName):
        return False
    if source.name == target.name:
        return True
    if isinstance(source, (BaseTypeName, EnumName)) or isinstance(target, (BaseTypeName, EnumName)):
        return source.c_calling_name == target.c_calling_name
    if isinstance(source, PointerTypeName) or isinstance(target, PointerTypeName):
        # Pointer::<T>在C层是void *（与元素类型无关）
        return isinstance(source, PointerTypeName) and isinstance(target, PointerTypeName)
    if isinstance(source, FunctionTypeName) or isinstance(target, FunctionTypeName):
        # 函数值的C类型名由完整签名构成：同名即同一签名
        return isinstance(source, FunctionTypeName) and isinstance(target, FunctionTypeName) \
            and source.name == target.name
    if isinstance(source, TupleTypeName) or isinstance(target, TupleTypeName):
        if not isinstance(source, TupleTypeName) or not isinstance(target, TupleTypeName):
            return False
        return len(source.types) == len(target.types) and all(
            type_representation_compatible(a, b) for a, b in zip(source.types, target.types))
    if isinstance(source, ArrayTypeName) or isinstance(target, ArrayTypeName):
        if not isinstance(source, ArrayTypeName) or not isinstance(target, ArrayTypeName):
            return False
        return type_representation_compatible(source.raw_element_type, target.raw_element_type)
    if isinstance(source, ClassName) and isinstance(target, ClassName):
        source_origin: Optional["ClassName"] = getattr(source, "_generic_origin", None)
        target_origin: Optional["ClassName"] = getattr(target, "_generic_origin", None)
        if source_origin is not None and source_origin is target_origin:
            source_args: list[TypeName] = getattr(source, "_generic_actual_args", [])
            target_args: list[TypeName] = getattr(target, "_generic_actual_args", [])
            return len(source_args) == len(target_args) and all(
                type_representation_compatible(a, b) for a, b in zip(source_args, target_args))
        return True
    return False


class ClassName(TypeName):
    """
    类名称。
    """

    def __init__(self, src_info: SourceInfo, namespace: list[NamespaceName], name: str, parent: Optional["ClassName"],
                 is_abstract: bool, is_c_part: bool, generic_args: Optional[list[str]] = None,
                 is_final: bool = False, is_wrapper: bool = False, is_unsafe: bool = False,
                 is_interface: bool = False) -> None:
        """
        创建类。
        src_info: 源代码信息。
        namespace: 命名空间。
        name: 类的名称。
        parent: 父类，如果为object则写None。
        is_abstract: 是否为抽象类。
        is_c_part: 是否为C结构体。
        generic_args: 泛型参数。
        is_final: 是否为最终类（不可继承）。
        is_wrapper: 是否为包装类（需要用户实现__del__）。
        is_unsafe: 是否所有对象均为非安全对象。
        is_interface: 是否为接口。
        """
        super().__init__(src_info, namespace, name, SymbolType.CLASS)
        self._parent: Optional["ClassName"] = parent
        self._children: list[str] = []
        self._properties: dict[str, PropertyVariableName] = {}
        # 从父类/父接口复制进来、并非本类声明的属性名（见_read_class_decl与
        # 本轮D3）：类成员表并入父类属性只是为了让`Derived.S`这类
        # 继承成员可查；静态成员的C存储只能由**声明它的类**生成，派生类所在
        # 模块只应生成extern。跨模块继承带static的类/接口原先在派生类模块也
        # 生成一份tentative definition，链接报duplicate symbol。
        self._inherited_property_names: set[str] = set()
        self._methods: dict[tuple[str, tuple[TypeName, ...]], MethodName] = {}
        self._generic_methods: dict[MethodName, dict[tuple[TypeName, ...], MethodName]] = {}
        self._method_overload_times: dict[str, int] = {}
        self._is_abstract: bool = is_abstract
        self._is_c_part: bool = is_c_part
        self._generic_args: Optional[list[str]] = generic_args
        self._generic_real_types: list[TypeName] = []
        self._is_final: bool = is_final
        self._is_wrapper: bool = is_wrapper
        self._is_unsafe: bool = is_unsafe
        # 该类是否**在源码里以`wrapper class`声明**（见is_source_wrapper与
        # .ai_changes/0.1/244五·28）：普通声明下与is_wrapper一致；编译器内置类
        # （string/file/异常族等，以is_wrapper=False构造）由"同名声明绑定到
        # 内置类"的分支补记（见_read_class_decl），使"是否涉及wrapper类对象"
        # 的判据（async串行化）也认得出它们
        self._is_source_wrapper: bool = is_wrapper
        self._is_interface: bool = is_interface
        self._interfaces: list["ClassName"] = []
        self._export: bool = False
        # 模块级访问修饰符（0.1起，默认public）
        self._modifier: Modifier = Modifier.PUBLIC
        # 泛型实例的来源信息：用于在泛型类的成员签名中出现"本类/其他泛型类
        # 以泛型参数实例化"的类型（如Array<T>中的Array::<T>）时，在所属泛型类
        # 实例化后替换为具体实例（见.ai_changes/0.1/102）
        self._generic_origin: Optional["ClassName"] = None
        self._generic_actual_args: tuple[TypeName, ...] = ()
        self._generic_table: Optional["GenericTable"] = None
        # 报错文本里的源码写法（见set_display_alias与display_type_name，223二.17）
        self._display_alias: Optional[str] = None
        # 本实例是否只登记了类型、未填充成员（"未展开的泛型实例壳"，见
        # GenericTable.get_cls_instance与fill_instance_on_demand，.ai_changes/0.1/240五/D1）
        self._is_unexpanded_shell: bool = False
        # 本类的实例字段C名是否保持源码名（不加`$f`后缀，见PropertyVariableName.
        # c_self_name与.ai_changes/0.1/253二.1）：编译器内置类、原生绑定类、运行库
        # 手写结构体的wrapper类（Stat/StatVFS）与cpart类由mark_fixed_field_layout
        # 置位；其余（含用户wrapper类与泛型实例）的字段名一律带`$f`
        self._fixed_field_layout: bool = False
        # 本类是否由**别的模块**声明（读入的是导入模块的CLASS条目，见
        # _read_class_decl与_is_foreign）。模块级前向调用检查用它区分"本模块
        # 之后才声明的类"与"导入模块的类"：后者的初始化由导入模块的
        # `__global__`先完成，且其src_info指向读入方的源文件（共享的
        # SourceInfo会被后续条目覆盖行号），按行号比较会误报
        # （.ai_changes/0.1/258五·258.6）。
        self._is_foreign: bool = False

    @property
    def has_fixed_field_layout(self) -> bool:
        """本类实例字段的C名是否保持源码名（见_fixed_field_layout）。"""
        return self._fixed_field_layout

    @property
    def is_foreign(self) -> bool:
        """本类是否由别的模块声明（见_is_foreign与.ai_changes/0.1/258五·258.6）。"""
        return self._is_foreign

    def mark_foreign(self) -> None:
        """记下"本类由别的模块声明"（只由_read_class_decl在读取导入条目时调用）。"""
        self._is_foreign = True

    def mark_fixed_field_layout(self) -> None:
        """记下"本类字段的C名不由编译器决定"（只由内部类型构造处/读取类声明处调用）。"""
        self._fixed_field_layout = True

    @property
    def modifier(self) -> Modifier:
        """
        获取该类的模块级访问修饰符。
        """
        return self._modifier

    @modifier.setter
    def modifier(self, value: Modifier) -> None:
        """
        设置该类的模块级访问修饰符。
        """
        self._modifier = value

    @property
    def display_alias(self) -> Optional[str]:
        """获取报错文本里使用的源码写法（未登记时为None，见set_display_alias）。"""
        return self._display_alias

    def set_display_alias(self, text: str) -> None:
        """登记报错文本里使用的源码写法（见.ai_changes/0.1/223二.17）。

        少数内置类直接以**C名**为名、命名空间为空（如全局资源管理器的请求类型
        `viola$lang$global_resource_manager$Request`，其源码写法是
        `viola.lang.global_resource_manager._Request`）。`source_name`按其raw_name
        给出C名，用户无法据其认出是哪个类型。绑定它的`wrapper class`声明
        （见_read_class_decl）知道源码写法，登记在此由display_type_name优先采用。
        """
        self._display_alias = text

    @property
    def source_name(self) -> str:
        """获取类在报错文本中显示的名称（泛型实例按源码形式给出）。

        泛型实例的raw_name是编译器生成的C名（形如Pair__0），用户无法据其认出
        是哪个类。实例记有其来源泛型类与类型实参（见mark_generic_instance），
        据此给出源码形式（如Pair::<viola.lang.int32, viola.lang.string>），
        与其它复合类型一致（见.ai_changes/0.1/202二.7、203二.5）。
        """
        if self._generic_origin is not None:
            return f"{self._generic_origin.source_name}::<" \
                   f"{', '.join(t.source_name for t in self._generic_actual_args)}>"
        return self.raw_name

    def drop_shadowed_interface_method_copies(self) -> None:
        """去掉被本类/本接口自己的声明遮蔽的接口抽象方法副本（见.ai_changes/0.1/261五·D5）。

        `_read_class_decl` 把 impl/extends 的接口的抽象方法并入方法表（抽象类里
        `this.area()`要能解析）；类体随后解析，本类自己声明的同名同形方法以
        **本类接收者**再登记一条。两条的虚方法身份相同，调用点会报
        `Ambiguous method call`——此处按以下口径只留一条：
          - 组内有**非接口**声明（本类或祖先的实现/声明）时，保留它、去掉接口副本；
          - 组内都是接口声明时（接口多继承后重声明），保留最派生的那个接口的声明
            （其余接口都在它的all_interfaces里）。
        分组按**裸方法名**（`MethodName.bare_name`）+ 不含接收者的形参类型：
        方法表的键是各方法自己的C名（带所在类的C前缀），接口副本与实现者的C名
        不同，按C名分组会把"同名同形"的两条分到两组、一条也去不掉（cpart_scope
        模板的`impl_obj.cp_scope_get`因此报"multiple overloads"；见.ai_changes/0.1/
        261五·D5的续修）。
        """
        groups: dict[tuple[str, tuple[str, ...]], list[tuple[tuple[str, tuple[TypeName, ...]],
                                                             "MethodName"]]] = {}
        for key, method in self._methods.items():
            groups.setdefault((method.bare_name, key[1][1:]), []).append((key, method))
        for items in groups.values():
            if len(items) < 2:
                continue
            owners: list[tuple[tuple[str, tuple[TypeName, ...]], "MethodName", Optional["ClassName"]]] = \
                [(key, method, getattr(method, "cls", None)) for key, method in items]
            non_interface: list[tuple[tuple[str, tuple[TypeName, ...]], "MethodName"]] = [
                (key, method) for key, method, owner in owners
                if not (isinstance(owner, ClassName) and owner.is_interface)]
            if len(non_interface) >= 1:
                if len(non_interface) > 1:
                    # 同一身份的多条非接口声明（父子类副本）由父类方法的
                    # "最派生者胜"去重负责，此处不动作
                    continue
                keep: tuple[str, tuple[TypeName, ...]] = non_interface[0][0]
                for key, _method, owner in owners:
                    if key != keep and isinstance(owner, ClassName) and owner.is_interface:
                        del self._methods[key]
                continue
            # 都是接口声明：保留最派生的那个接口的声明（其余接口都在它的
            # all_interfaces里）；互不派生的两个无关接口无法判定，保留两条，
            # 调用点仍不唯一时如实报歧义
            interface_owners: list[tuple[tuple[str, tuple[TypeName, ...]],
                                          "MethodName", ClassName]] = [
                (key, method, owner) for key, method, owner in owners
                if isinstance(owner, ClassName) and owner.is_interface]
            if len(interface_owners) < 2:
                continue
            keep_key: Optional[tuple[str, tuple[TypeName, ...]]] = None
            keep_owner: Optional[ClassName] = None
            for key, _method, owner in interface_owners:
                more_derived: bool = any(
                    other_owner.name != owner.name
                    and any(i.name == owner.name for i in other_owner.all_interfaces)
                    for _k, _m, other_owner in interface_owners)
                if not more_derived:
                    keep_key, keep_owner = key, owner
                    break
            if keep_key is None or keep_owner is None:
                continue
            for key, _method, owner in interface_owners:
                if key != keep_key and any(i.name == owner.name for i in keep_owner.all_interfaces):
                    self._methods.pop(key, None)

    def add_method(self, name: str, method: "MethodName") -> None:
        """
        添加方法声明。
        name: 方法的名称。
        method: 方法的声明。
        """
        if name not in self._method_overload_times:
            self._method_overload_times[name] = 0
        method = method.set_cls(self, self._method_overload_times[name])
        if method.is_generic:
            # 泛型方法：以空元组登记（调用点按方法名+自身泛型参数个数查找，见
            # find_generic_method），并记下模板身份——模板方法自身即模板；泛型类
            # 实例上由模板实例化来的方法沿用模板类方法上的身份
            # （见MethodName.instantiation/set_cls）
            if method._generic_template is None:
                method._generic_template = method
            self._generic_methods[method] = {}
            self._methods[name, ()] = method
        else:
            self._methods[name, tuple(method.type.args)] = method
        self._method_overload_times[name] += 1

    def add_property(self, src_info: SourceInfo, name: str, type_name: TypeName, modifier: Modifier,
                     is_static: bool, is_unsafe: bool = False, is_read_only: bool = False) -> None:
        """
        添加属性。
        src_info: 源代码信息。
        name: 属性的名称。
        type_name: 属性的类型。
        modifier: 属性的访问权限。
        is_static: 是否为静态属性。
        is_unsafe: 是否为unsafe成员（允许在方法中重新赋值）。
        is_read_only: 是否为只读成员（初始化之后不可赋值，读取不受影响；
                      见PropertyVariableName.is_read_only与.ai_changes/0.1/209二.4）。
        """
        if name in self._properties:
            raise CompilerException(f"Property {name} already exists.", self._src_info)
        prop: PropertyVariableName = PropertyVariableName(src_info, self.as_namespace(), name, type_name, modifier,
                                                          is_static)
        prop._is_unsafe = is_unsafe
        prop._is_read_only = is_read_only
        # 字段名是否保持源码名（见PropertyVariableName.c_self_name）：布局由
        # 运行库/用户C定义（内置类、原生绑定、Stat/StatVFS、cpart类）时保持
        prop._c_name_fixed = self._fixed_field_layout
        self._properties[name] = prop

    def add_property_object(self, name: str, prop: PropertyVariableName):
        """
        添加属性对象。
        name: 属性的名称。
        prop: 属性对象。
        """
        if name in self._properties:
            raise CompilerException(f"Property {name} already exists.", self._src_info)
        self._properties[name] = prop

    @property
    def c_alloc_name(self) -> str:
        return self.name

    @property
    def c_assigning_name(self) -> str:
        return f"{self.name} **"

    @property
    def c_calling_name(self) -> str:
        return f"{self.name} *"

    def convertible_to(self, target: "TypeName",
                       symbol_dict: dict[tuple[str, Optional[tuple[TypeName, ...]]], NamedSymbol]) -> bool:
        if target == VOID_PTR:
            # ptr（C层为void *）：任何对象指针都可以隐式转换过去（与C一致）。
            # 未定义toString的类的默认转换（_objectToString）即以ptr为形参
            return True
        if isinstance(target, ClassName):
            if target.name == self.name or target.self_name == "object":
                return True
            # 泛型实例之间的协变：同一泛型类的两个实例，类型实参逐个**可转换且
            # C表示相同**时才可以（`Box::<Derived>`→`Box::<Base>`）。赋值只是把
            # 同一个对象按目标实例的结构体读取，不复制也不转换成员：实参的C表示
            # 不同（`Box::<int32>`→`Box::<int64>`、`Box::<int32[]>`→
            # `Box::<int64[]>`、`Box::<(int32,int32)>`→`Box::<(int64,int64)>`）
            # 时目标实例按错误的布局读源对象的成员——实测读到4294967291、
            # 数组元素越界读堆内存（见.ai_changes/0.1/261五·D2）。原先只判
            # `convertible_to`（int32可隐式转换为int64），生成的C是一次裸指针
            # 转换。wrapper类与unsafe类的实例不变——它们由用户手动管理内存，
            # 实参不同则布局与释放方式都不同（见.ai_changes/0.1/196二.3）
            if self.is_generic_instance and target.is_generic_instance and \
                    self._generic_origin is not None and self._generic_origin is target._generic_origin \
                    and not self._generic_origin.is_wrapper and not self._generic_origin.is_unsafe and \
                    len(self._generic_actual_args) == len(target._generic_actual_args) and \
                    all(a.convertible_to(b, symbol_dict) and type_representation_compatible(a, b)
                        for a, b in zip(self._generic_actual_args, target._generic_actual_args)):
                return True
            self_parent: Optional["ClassName"] = self._parent
            while self_parent is not None:
                if self_parent == target:
                    return True
                self_parent = self_parent.parent
            if target.is_interface:
                # 接口实现的检查：本类（含祖先类）实现该接口即可赋值
                # （接口不在父类链上，见.ai_changes/0.1/170(c)）
                return any(interface.name == target.name for interface in self.all_interfaces)
            return False
        return False

    def instantiation(self, real_types: dict["GenericArgument", TypeName]) -> TypeName:
        # 检查是否有从原类到实例化类的映射（泛型实例化时添加）
        key = GenericArgument(self._src_info, self.name)
        if key in real_types:
            return real_types[key]
        if self._generic_origin is not None and self._generic_table is not None:
            # 同一次解析里又回到本类型（同一替换表、同一类型对象）：这是成员签名
            # 中嵌套自引用（如`Array::<T>`的签名在本类实例化为
            # `Array::<Array::<int32>>`时，"目标类的类型实参经本次替换后是否与本次
            # 实参逐个相等"的自检会递归回本次解析）——无此守卫会无限递归、撞上
            # 编译器的C栈兜底并按"程序嵌套过深"误报（实测
            # `viola.util.array.Array::<viola.util.array.Array::<int32>>`崩在
            # ClassName.instantiation的自检里，见.ai_changes/0.1/237五·D9）。
            # 重入时直接返回self：本次解析的最终结果由外层给出，自检随后按
            # "逐个相等"取用外层目标类，与外层结果一致。
            reentry_key: tuple[int, int] = (id(self), id(real_types))
            in_progress: set = _instantiation_in_progress()
            if reentry_key in in_progress:
                return self
            in_progress.add(reentry_key)
            try:
                # 泛型实例（可能是类型实参仍为泛型参数的伪实例）：
                # 先替换类型实参，再解析为具体实例
                new_args: tuple[TypeName, ...] = tuple(
                    arg.instantiation(real_types) for arg in self._generic_actual_args)
                if any(isinstance(arg, GenericArgument) for arg in new_args):
                    # 类型实参尚未完全确定：保持伪实例，待所属泛型类实例化后再替换
                    return self
                origin_key = GenericArgument(self._src_info, self._generic_origin.name)
                if origin_key in real_types:
                    # 本类自身的实例（如Array<T>内签名中的Array::<T>）：直接取本次
                    # 实例化的目标类，避免重入实例化。
                    # 但只有当目标类的类型实参经本次替换后与new_args**逐个相等**时
                    # 才能这样取：泛型**方法**自身的类型参数出现在嵌套的泛型类型里时
                    # （`fn take::<U>(Box::<U> b)`），递归下降会把方法级U当参数替换
                    # 掉，而real_types里Box的实参是**类级**的——此时目标类不是本类型
                    # 表达式的实例，必须按new_args重新实例化。原先无条件取目标类会把
                    # 实参错绑成类的实参：`Box::<U>`（U=string）被绑成Box::<int32>，
                    # 生成的C里指针类型不符、C编译器报incompatible pointer types
                    # （见.ai_changes/0.1/216）
                    target: TypeName = real_types[origin_key]
                    if isinstance(target, ClassName) and tuple(
                            arg.instantiation(real_types)
                            for arg in target._generic_actual_args) == new_args:
                        return target
                # 具体类型实参：**注册实例化请求**（见.ai_changes/0.1/253二.9的答复）。
                # 本方法是泛型体实例化时替换类型引用的路径（VariableName/
                # FunctionTypeName/TypeRef的instantiation都经这里），原先只调用
                # GenericTable.get_cls_instance 建出调用方本地的实例对象，从不
                # 登记请求——定义模块（如helper）的 refresh_generic_instances
                # 因而不知道`Box::<int32>`需要生成，helper 的输出里没有
                # Box__1 的结构体/方法，调用方却按冻结的序号表写出
                # `Box__1 *`，直到C阶段报未定义类型/函数（探针
                # agExpl253B/p13b_genfn、p13c_qual、p13f_genclass）。与泛型
                # **函数**的处理同一口径（SqDef.instantiation_full_by_dict在
                # 刷新期调用get_generic_func_instance登记请求，不动点迭代据此
                # 在写阶段之前把实例补进定义模块）。
                if type_args_are_fully_concrete(new_args):
                    with _GENERIC_REGISTRY_LOCK:
                        _GENERIC_CLS_INSTANCE_REQUESTS.setdefault(
                            self._generic_origin.name, set()).add(new_args)
                    _record_instance_request(self._generic_origin.name, new_args, True)
                return self._generic_table.get_cls_instance(self._generic_origin, new_args)
            finally:
                in_progress.discard(reentry_key)
        return self

    def mark_generic_instance(self, origin: "ClassName", actual_args: tuple[TypeName, ...],
                              generic_table: "GenericTable") -> None:
        """标记为泛型实例，记录其来源泛型类与类型实参。

        用于成员签名中引用泛型类（含本类）自身实例的类型替换，
        以及尚未实例化的伪实例（类型实参仍为泛型参数）的后续解析。
        """
        self._generic_origin = origin
        self._generic_actual_args = actual_args
        self._generic_table = generic_table

    @property
    def generic_args(self) -> Optional[list[GenericArgument]]:
        """
        获取泛型参数列表。如果无此列表，则返回None。
        """
        return list(map(lambda n: GenericArgument(self._src_info, n),
                        self._generic_args)) if self._generic_args is not None else None

    @property
    def generic_args_str(self) -> Optional[list[str]]:
        """
        获取泛型参数名称列表。如果无此列表，则返回None。
        """
        return self._generic_args

    @property
    def generic_methods(self) -> dict["MethodName", dict[tuple[TypeName, ...], "MethodName"]]:
        """
        获取所有泛型方法。
        """
        return self._generic_methods

    def get_generic_method(self, method: "MethodName", types: tuple[TypeName, ...]) -> "MethodName":
        """获取（必要时创建）一个泛型方法在本类上的实例。

        method: 本类上的泛型方法（泛型类实例上的方法亦可，其_generic_template
            指向模板类上的声明）；
        types: 方法自身泛型参数的类型实参。
        return: 实例化后的泛型方法（其类型与C名均已确定）。
        """
        key: Optional[MethodName] = method if method in self._generic_methods else next(
            # 传入的是同一模板的其他副本（如模板类上的声明）：按模板身份归位
            (k for k in self._generic_methods
             if method._generic_template is not None and k._generic_template is method._generic_template),
            None)
        if key is None:
            raise CompilerException(f"Method {method.name} is not generic.", method._src_info)
        if types not in self._generic_methods[key]:
            # C名中的序号取自全局实例序号表（与泛型函数/泛型类同一套编号）：
            # 调用方模块与定义方模块各自实例化同一方法，名字必须一致，
            # 否则链接时报未定义符号（见.ai_changes/0.1/210二.12）
            inst_name: str = f"{key.self_name}$_{_generic_instance_index(
                key.name, tuple(x.name for x in types))}"
            inst: MethodName = key.instantiation_full(inst_name, list(types))
            self._generic_methods[key][types] = inst
            # 实例同时按自身名登记进方法表：调用点按实例名查找（见
            # GenericCall.finish与AttrOp.find_method），与同名的普通重载互不干扰
            self._methods[inst.self_name, tuple(inst.type.args)] = inst
        return self._generic_methods[key][types]

    def find_generic_method(self, name: str, generic_arg_count: int) -> Optional["MethodName"]:
        """按方法名与自身泛型参数个数查找本类上的泛型方法（模板）。

        name: 不含重载序号与类名的裸方法名（如convertTo）；
        generic_arg_count: 方法自身声明的泛型参数个数（调用点由`::<...>`给出）。
        return: 模板方法，没有匹配时返回None。
        """
        matches: list[MethodName] = [
            method for method in self._generic_methods.keys()
            if method.bare_name == name and len(method._own_generic_args) == generic_arg_count]
        # 本类自己声明的模板优先于从父类复制的模板（见.ai_changes/0.1/256五·D2）：
        # 派生类重写一个与父类同名、同类型参数个数的泛型方法时，调用应落到派生
        # 类的声明上
        for method in matches:
            if method.cls is self or method.cls.name == self.name:
                return method
        return matches[0] if len(matches) > 0 else None

    def generic_method_arg_counts(self, name: str) -> list[int]:
        """获取本类上名为name的泛型方法各自声明的类型参数个数（升序）。

        按方法名与个数查找泛型方法却未找到时（见find_generic_method），据此给出
        声明处的个数，供报错文本指出"应给几个"（见.ai_changes/0.1/203一.13）。
        同名泛型方法可以有多个不同的个数（重载），故返回的是列表。
        """
        return sorted({len(m._own_generic_args) for m in self._generic_methods.keys()
                       if m.bare_name == name})

    def get_pseudo_generic_method(self, method: "MethodName",
                                  types: tuple[TypeName, ...],
                                  symbol_table: "SymbolTable") -> "MethodName":
        """获取（必要时创建）一个类型实参仍含泛型参数的泛型方法"伪实例"。

        泛型类/泛型方法的方法体内调用泛型方法时（如`x.convertTo::<T2>(y)`），
        类型实参尚未确定，此处先给出一个占位实例供函数体编译期绑定；实例化时
        由调用点按具体类型重新解析（见AttrOp.generic_method_info）。其C名不参与
        输出（伪实例的函数体不生成），加$pseudo后缀以区别于真实实例。

        symbol_table: 调用点的符号表，交给伪实例的默认形参占位（见
            PseudoMethodDefaultParamName），实例化时据它查具体实例。
        """
        key: Optional[MethodName] = method if method in self._generic_methods else next(
            (k for k in self._generic_methods
             if method._generic_template is not None and k._generic_template is method._generic_template),
            None)
        if key is None:
            raise CompilerException(f"Method {method.name} is not generic.", method._src_info)
        if types not in self._generic_methods[key]:
            # 伪实例按instantiation_pseudo生成：本次只给出方法自身的实参，类型中
            # 其余泛型参数（模板类的泛型参数、嵌套泛型实参）以自身占位
            inst: MethodName = key.instantiation_pseudo(f"{key.self_name}$pseudo", list(types))
            self._set_pseudo_default_params(key, types, inst, symbol_table)
            self._generic_methods[key][types] = inst
            self._methods[inst.self_name, tuple(inst.type.args)] = inst
        return self._generic_methods[key][types]

    def _set_pseudo_default_params(self, template: MethodName, types: tuple[TypeName, ...],
                                   result: MethodName, symbol_table: "SymbolTable") -> None:
        """给伪实例登记"待定"的默认形参（见PseudoMethodDefaultParamName）。

        键与类型都按set_default_params的同一规则给出（形参名取模板默认形参表的键，
        类型取本实例形参表里对应位置）：调用点据此把省略的实参填成占位引用，
        实例化时占位再换成具体实例的默认值存储。与函数族同一口径
        （见GenericTable._set_pseudo_default_params）。
        """
        for param_name, param in template._function_name._default_params.items():
            result._function_name._default_params[param_name] = PseudoMethodDefaultParamName(
                param.src_info, result.as_namespace(), "$default$" + param_name,
                result.type.args[result.arg_names.index(param_name)],
                self, template.bare_name, types, param_name, symbol_table)

    def get_generic_method_by_name(self, name: str, types: tuple[TypeName, ...]) -> "MethodName":
        """
        按名称获取一个泛型方法。
        name: 泛型方法名称。
        types: 类型参数。
        return: 实例化后的泛型方法。
        """
        return self.get_generic_method(self._methods[name, ()], types)

    def has_method(self, name: str) -> bool:
        """
        检查是否存在方法。
        name: 需要检查的方法名称。
        """
        return name in map(lambda x: x[0], self._methods.keys())

    def instantiation_full(self, new_name: str, args: list[TypeName],
                           on_shell: Optional[Callable[["ClassName"], None]] = None,
                           defer_members: bool = False,
                           result: Optional["ClassName"] = None) -> "ClassName":
        """
        完全实例化，也就是将所有泛型参数都替换为实际类型。
        new_name: 新的类名。
        args: 泛型参数的实参。
        on_shell: 可选的壳回调；在成员填充前以新实例调用，
            使调用方可以先登记该实例（打破成员签名中的自引用递归，
            见.ai_changes/0.1/102）。
        defer_members: 为真时只登记类型、不填充成员（"未展开的泛型实例壳"，
            见GenericTable.get_cls_instance与.ai_changes/0.1/240五/D1）。
        result: 可选的既有实例对象，成员填充进它而非新建（用于把未展开的壳
            就地补齐，见GenericTable.fill_instance_on_demand）。
        """
        if self.name == "viola$lang$Pointer":
            # 内置指针类型：实例化为原始指针
            if len(args) != 1:
                # 原先直接取args[0]：类型实参为空时以IndexError失败，多于一个时
                # 静默丢弃其余实参（`Pointer::<uint8, int32>`编译通过，见开发疑问
                # 记录203一.13"检查是否有个数不符的路径根本不报错"）
                raise CompilerException(
                    type_args_count_message("Class", self.source_name, 1, len(args)), self._src_info)
            return PointerTypeName(self._src_info, args[0])
        if self._generic_args is None:
            raise CompilerException("Class is not generic.", self._src_info)
        if len(args) != len(self._generic_args):
            raise CompilerException(
                type_args_count_message("Class", self.source_name, len(self._generic_args), len(args)),
                self._src_info)
        generic_dict: dict[GenericArgument, TypeName] = dict(
            zip(map(lambda n: GenericArgument(self._src_info, n), self._generic_args), args)
        )
        # 泛型父类按同一实参实例化：父类是（类型实参含泛型参数的）伪实例时，
        # 其instantiation据real_types得到具体实例（见.ai_changes/0.1/196一.3(a)）
        parent: Optional[ClassName] = self._parent
        if parent is not None:
            instantiated_parent: TypeName = parent.instantiation(generic_dict)
            if not isinstance(instantiated_parent, ClassName):
                raise CompilerException(f"$parent of {self.source_name} is not a class.", self._src_info)
            parent = instantiated_parent
            # 跨模块泛型模板继承（.ai_changes/0.1/248二.13）：父类是别的模块的泛型类
            # 实例时，实例的定义只能由**定义该泛型类的模块**生成（本模块的泛型
            # 定义表里没有它，见get_generic_cls_instance的说明）。此处的父类来自
            # 模板的泛型替换（`class GX::<T> extends lib.GB::<T>`在GX::<int32>
            # 实例化时得到GB::<int32>），不经过SymbolTable.get_generic_cls_instance，
            # 原先没有任何地方登记实例化请求——定义方不生成GB__N的结构体/方法/
            # $__new__super，派生模块的头文件只有前置声明，C阶段报
            # `incomplete definition of type 'GB__1'`与未声明函数。
            # 在这里按父类实例的真实来源与实参登记请求；同一模块内的实例由本模块
            # 自己的泛型定义表实例化（重复请求无害，定义方合并时去重）。
            if isinstance(parent, ClassName) and parent._generic_origin is not None \
                    and type_args_are_fully_concrete(parent._generic_actual_args):
                request_name: str = parent._generic_origin.name
                with _GENERIC_REGISTRY_LOCK:
                    _GENERIC_CLS_INSTANCE_REQUESTS.setdefault(request_name, set()).add(
                        parent._generic_actual_args)
                _record_instance_request(request_name, parent._generic_actual_args, True)
        if result is None:
            result = ClassName(self._src_info, [], new_name, parent,
                               self._is_abstract, False, None,
                               is_interface=self._is_interface)
            # 泛型**接口**的实例同样是接口：接口的`is_interface`原先没有随实例化
            # 保留，`class C impl IF::<int32>`因而报`IF::<int32> is not an
            # interface.`（见.ai_changes/0.1/249二.11）。接口只允许静态属性，
            # is_c_part等其他标记与接口无关，仍按原样不复制。
        else:
            # 就地补齐既有的壳（见fill_instance_on_demand）：父类是本次解析的
            # 结果（与壳登记时同一次计算，参数相同故结果相同）
            result._parent = parent
            result.clear_unexpanded_shell()
        # 将原类自身加入替换字典，使方法中 this 的类型指向新的实例化类
        generic_dict[GenericArgument(self._src_info, self.name)] = result
        if on_shell is not None:
            on_shell(result)
        if defer_members:
            # 自嵌套泛型族的更深一层：只登记类型（有确定C名），成员填充推迟到
            # 显式写出该类型时（否则每一层的方法签名都会要求再深一层，编译不终止）。
            # 壳不生成C定义，故注册表要记住它的C名供前置声明（见type_def_class_names）
            return result
        self._copy_members_into(result, new_name, generic_dict, parent)
        return result

    def _copy_members_into(self, result: "ClassName", new_name: str,
                           generic_dict: dict[GenericArgument, TypeName],
                           parent: Optional["ClassName"], only_missing: bool = False) -> None:
        """把本模板的属性/方法/接口按替换表写入result（见instantiation_full）。

        only_missing为真时跳过result里已有的成员：伪实例（`Box::<T>`）可能在类体
        尚未读完时创建（如属性的类型写成`Box::<T>[]`，其类型串先于其后的成员被
        解析），成员表因而只是**当时的快照**，之后按名取用该类型的方法时报
        `Method not found: Box::<T>.seed()`（见.ai_changes/0.1/242二.7(c)）。
        GenericTable.get_cls_instance发现快照不全时用本参数就地补齐：对象身份不变，
        此前取得的引用（成员类型、符号表按名登记的条目）一并生效。
        判断"已有"按**名字**给出：快照按成员声明顺序整批拷入，某个名字要么其
        全部重载都在、要么一个都不在（补齐时逐个重载比较需要在实例化之后，
        白白多做一次实例化；名字级判断对快照而言等价）
        """
        present_method_names: set[str] = {key[0] for key in result._methods} \
            if only_missing else set()
        for name, prop in self._properties.items():
            if only_missing and name in result._properties:
                continue
            # $refCount与$parent同样需要出现在实例的结构体布局中
            new_prop: VariableName = prop.instantiation("", generic_dict)
            if new_prop.is_static and new_prop.type.c_calling_name != prop.type.c_calling_name:
                # 类型随类型实参变化的静态属性**按实例各有一份存储**：静态属性按
                # "全局唯一"只有一份C存储、名字取模板的名字（手册static一节与
                # .ai_changes/0.1/219五），但同一份存储无法既是Box::<int32>[]又是
                # Box::<string>[]——每个实例都按自己的类型发出同名存储的定义与
                # extern时，C层报conflicting types（见.ai_changes/0.1/242二.7(c)）。
                # 这类静态属性因此按实例改名（C名取"实例名$属性名"，与实例方法的
                # 命名同一形状），读写两侧都经属性对象自己的name（见expression.
                # AttrOp的静态属性分支），定义与使用仍然一致；类型与实参无关的
                # 静态属性（如static int32 count）名字不变，口径与219轮一致
                new_prop.rename(f"{result.name}${prop.self_name}")
            result.add_property_object(name, new_prop)
            if name in self._inherited_property_names:
                # 模板里继承自父类的属性：实例同样不能生成其存储定义（D3）
                result._inherited_property_names.add(name)
        for (name, arg_key), method in self._methods.items():
            if only_missing and name in present_method_names:
                # 补齐伪实例时：该名字的方法（含全部重载）此前已按同一替换表拷入
                continue
            if method.cls is not self and parent is not self._parent:
                # 继承自泛型父类的方法：其C名由父类实例生成，按实例化后的父类
                # 取同一方法；按子类名重命名会得到与定义不符的名称
                # （见.ai_changes/0.1/196一.3(a)）。此处只按方法名匹配：继承来的副本
                # 其形参类型是父类模板的（如T），而实例化后的父类中已是具体类型
                # （如int），按下标/类型元组匹配不上
                inherited: Optional[MethodName] = next(
                    (m for (n, _), m in parent.methods.items() if n == name), None)
                if inherited is not None:
                    # 直接写入方法表：add_method会把方法重命名为本类的名字
                    # （set_cls），而继承来的方法其实现与C名都属于父类
                    result._methods[name, tuple(inherited.type.args)] = inherited
                    if inherited.is_generic:
                        # 继承来的**泛型**方法模板同样要在实例类上可见，否则
                        # `Derived::<T>`接收者上调用它报"is not generic"
                        # （见.ai_changes/0.1/256五·D2）。模板与父类实例共用实例
                        # 缓存：泛型方法实例的C名由模板类与类型实参决定
                        # 取**父类实例上**的模板对象：instantiation为副本保留了
                        # _generic_template的指向（仍指模板类的声明），以它为键
                        # 会把父类模板（类型参数还是T、U）搬进实例，生成实例时
                        # 报"expects 2 type arguments, but 1 given"
                        template_key: MethodName = next(
                            (k for k in parent._generic_methods
                             if k is inherited or (
                                 inherited._generic_template is not None
                                 and k._generic_template is inherited._generic_template)),
                            inherited)
                        parent_cache: dict[tuple[TypeName, ...], MethodName] = \
                            parent._generic_methods.get(template_key, {})
                        result._generic_methods[template_key] = parent_cache
                    continue
            if method.is_pseudo_generic_method:
                # 泛型方法的伪实例（模板体内调用点的占位，见get_pseudo_generic_method）：
                # 其类型中还有未替换的泛型参数，无法按本类的实参替换，也不为实例所见
                # （实例体内的同一调用点由AttrOp按具体类型重新解析为真实实例）
                continue
            if method.is_generic:
                # 泛型方法：此处只替换类的类型实参，方法自身的泛型参数以占位形式
                # 保留（其类型实参要等调用点给出，见.ai_changes/0.1/210二.12）。实例
                # 类上仍要留下该模板：调用点按方法名+自身泛型参数个数在其上查找
                # 模板并生成实例（见find_generic_method与get_generic_method）
                result.add_method(name, method.instantiation(
                    f"{new_name}${method.name}", PlaceholderSubstitutionDict(generic_dict)))
                continue
            result.add_method(name, method.instantiation(f"{new_name}${method.name}", generic_dict))
        # 实现的接口同样要随实例化保留：接口类型的接收者按实例的接口表分派
        # （见.ai_changes/0.1/196一.2/一.3(d)）。模板的接口列表原先完全丢弃，
        # 泛型实例因而无法赋给接口类型的变量
        result._interfaces = [
            interface.instantiation(generic_dict) for interface in self._interfaces
        ]
        return result

    @property
    def is_final(self) -> bool:
        """
        获取该类是否为最终类（不可继承）。
        """
        return self._is_final

    @property
    def is_wrapper(self) -> bool:
        """
        获取该类是否为包装类（需要用户实现__del__）。
        """
        return self._is_wrapper

    @property
    def is_source_wrapper(self) -> bool:
        """该类是否在**源码里以`wrapper class`声明**（见.ai_changes/0.1/244五·28）。

        与`is_wrapper`的差别只在"绑定到编译器内置类"的那条分支上：内置类
        （`string`/`file`/异常族/`Function`等）以`is_wrapper=False`构造，
        `wrapper class string {...}`这样的声明走"同名声明绑定到内置类、
        实现由运行库提供"的分支（见_read_class_decl），声明上的`wrapper`
        原先不写到内置类身上——于是按`is_wrapper`判定"是否涉及wrapper类
        对象"的路径（async语句的串行化判据）**一个内建类型都认不出**。
        本标记由那条分支补记；泛型实例查其模板（与_is_generic_origin同一
        口径，见convertible_to的用法）。
        """
        if self._generic_origin is not None:
            return self._generic_origin.is_source_wrapper
        return self._is_source_wrapper

    def mark_source_wrapper(self) -> None:
        """记下"该类按wrapper类参与async串行化"。

        调用处：_read_class_decl的绑定分支（`wrapper class X`声明绑定到编译器
        内置类时），以及内置StringTypeName的构造处（内置string在所有模块都
        可用、语义上始终是wrapper类；只有lang.vla被读入时绑定分支才执行，
        典型程序没有`import viola.lang`，前端使用的全局对象因此一直不是
        source wrapper，见.ai_changes/0.1/253二.11）。
        """
        self._is_source_wrapper = True

    @property
    def is_unsafe(self) -> bool:
        """
        获取该类的对象是否全部为非安全对象。
        """
        return self._is_unsafe

    @property
    def is_interface(self) -> bool:
        """
        获取该类是否为接口（不可实例化，方法均为抽象方法）。
        """
        return self._is_interface

    @property
    def export(self) -> bool:
        """
        获取该类是否导出为库。
        """
        return self._export

    @property
    def interfaces(self) -> list["ClassName"]:
        """
        获取该类实现的接口列表。
        """
        return self._interfaces

    @property
    def all_interfaces(self) -> list["ClassName"]:
        """获取该类（含其祖先类）实现的全部接口，以及这些接口自身继承的接口。

        接口只由声明它的类以`impl`/`extends`列出，不随继承自动复制到子类的
        _interfaces中，故此处沿父类链与接口自身的父链/接口表求并集：
        - 声明接口变量的赋值检查（convertible_to）需要它；
        - 该类为虚方法分派生成的"接口->槽位数组"表（见ClassDef）需要为
          继承自父类的接口同样提供条目。
        以访问集合防止接口之间循环继承时无限递归。
        """
        result: list["ClassName"] = []
        visited: set[str] = set()
        self._collect_interfaces(result, visited)
        return result

    def _collect_interfaces(self, result: list["ClassName"], visited: set[str]) -> None:
        """把本类、祖先类与各接口所继承的接口依次加入result（去重，见all_interfaces）。"""
        visited.add(self.name)
        # 接口的父链也是接口（接口的extends列表中首个为父接口，见_read_class_decl）
        if self._parent is not None and self._parent.is_interface \
                and self._parent.name not in visited:
            visited.add(self._parent.name)
            result.append(self._parent)
            self._parent._collect_interfaces(result, visited)
        for interface in self._interfaces:
            if interface.name in visited:
                continue
            visited.add(interface.name)
            result.append(interface)
            interface._collect_interfaces(result, visited)
        # 类的父类是类：沿父链收集祖先类实现的接口
        if self._parent is not None and not self._parent.is_interface \
                and self._parent.name not in visited:
            visited.add(self._parent.name)
            self._parent._collect_interfaces(result, visited)

    @property
    def is_abstract(self) -> bool:
        """
        获取该类是否为抽象类。
        """
        return self._is_abstract

    @property
    def is_c_part(self) -> bool:
        """
        获取该类是否为C结构体。
        """
        return self._is_c_part

    @property
    def is_generic(self) -> bool:
        return self._generic_args is not None and len(self._generic_args) > 0

    @property
    def is_object(self) -> bool:
        return True

    @property
    def is_unexpanded_shell(self) -> bool:
        """获取本类是否为"未展开的泛型实例壳"（只登记类型、未填充成员）。

        自嵌套泛型族（`class Box::<T>`的成员返回`Box::<Box::<T>>`）的更深层
        实例只作为类型存在（可作为成员类型/签名类型），成员填充被推迟到显式
        写出该类型时（见GenericTable.get_cls_instance与fill_instance_on_demand，
        .ai_changes/0.1/240五/D1）。壳没有方法/属性，读取其成员表会报
        UninstantiatedGenericInstanceException。
        """
        return self._is_unexpanded_shell

    def mark_unexpanded_shell(self) -> None:
        """标记为"未展开的泛型实例壳"（见is_unexpanded_shell）。"""
        self._is_unexpanded_shell = True

    def clear_unexpanded_shell(self) -> None:
        """清除"未展开的泛型实例壳"标记（成员填充开始时调用）。"""
        self._is_unexpanded_shell = False

    def _ensure_instantiated(self) -> None:
        """成员访问前的检查：未展开的壳没有成员表，按未实例化报出。

        壳只是"更深一层实例的类型"，它的C定义不会被生成（见
        GenericTable.get_all_to_instantiate_symbols的过滤与definition.
        ClassDef.instantiation对相关方法的跳过）。用户代码直接对壳取值调用
        方法（如`b.lift().unwrap()`中`lift`的返回类型恰好是壳）时，这里给出
        明确的报错，而不是退化成"Method not found"或生成缺定义的C调用。
        """
        if self._is_unexpanded_shell:
            raise UninstantiatedGenericInstanceException(self.source_name, self._src_info)

    @property
    def methods(self) -> dict[tuple[str, tuple[TypeName, ...]], "MethodName"]:
        """
        获取所有方法。
        """
        self._ensure_instantiated()
        return self._methods

    @property
    def parent(self) -> Optional[ClassName]:
        """
        获取父类名称。
        """
        return self._parent

    @property
    def properties(self) -> dict[str, PropertyVariableName]:
        """
        获取所有属性。
        """
        self._ensure_instantiated()
        return self._properties

    @property
    def inherited_property_names(self) -> set[str]:
        """获取从父类/父接口复制进来、并非本类声明的属性名（见D3）。

        静态成员存储的定义只能由声明它的类生成：派生类模块据此只生成extern
        （头文件已给出），不重复生成定义。
        """
        self._ensure_instantiated()
        # getattr兜底：旧缓存/旧对象路径没有该字段时按"没有继承属性"处理，
        # 绝不因诊断/生成期的一次读取失败而中断编译
        return getattr(self, "_inherited_property_names", set())

    @property
    def ordered_properties(self) -> list[PropertyVariableName]:
        """获取按C结构体布局排序的属性列表（父类属性在前）。

        子类实例在C层必须与其父类具有相同的字段前缀布局，否则以父类类型
        （如Exception、或泛型父类）操作子类对象时会按父类的字段偏移读写，
        得到错误的字段（异常捕获时的$$vtable读取即依赖该布局）。
        同名属性（属性遮蔽）保留父类中的位置，类型以子类的声明为准。
        继承链一直到object（$refCount、$parent位于最前）：运行库以
        viola$lang$object*操作对象（以及运行库为wrapper类提供结构体定义）
        时依赖该布局，见.ai_changes/0.1/113。
        """
        ordered: dict[str, PropertyVariableName] = {}
        if self._parent is not None:
            for prop in self._parent.ordered_properties:
                ordered[prop.self_name] = prop
        for name, prop in self._properties.items():
            ordered[name] = prop
        return list(ordered.values())

    @property
    def is_generic_instance(self) -> bool:
        """获取本类是否为泛型类实例化得到的类（如Array::<int>的Array__1）。

        泛型实例的方法其C名称由实例化过程产生，同一方法在符号表中可能同时存在
        实例化前后的多个名字（见.ai_changes/0.1/102），按名称引用其实现不可靠。
        """
        return self._generic_origin is not None

    @property
    def is_generic_pseudo_instance(self) -> bool:
        """获取本类是否为"类型实参仍含泛型参数"的伪实例（如Box::<T>）。

        伪实例只出现在模板解析期间，用来表示"随所属泛型类一同实例化的父类/接口"
        （见.ai_changes/0.1/196一.3(a)）：它不产生任何C定义，也不应出现在生成的代码
        中（其C名可能与另一个具体实例重名而指向错误的类型，见.ai_changes/0.1/197
        二.8）。类型实参全部具体化之后，伪实例经TypeName.instantiation解析为
        具体实例。
        """
        return self._generic_origin is not None and \
            any(isinstance(arg, GenericArgument) for arg in self._generic_actual_args)

    @property
    def has_vtable_property(self) -> bool:
        """获取本类的实例结构体是否含$$vtable字段。

        编译器生成的类（含异常类）都有该字段（由_read_class_decl添加，
        见symbol.py中"实例中保存其类型的TypeInfo指针"）；编译器内置的
        string等类型与运行库共用C结构体，其布局中没有该字段，故不能经
        $$vtable分派（见.ai_changes/0.1/170(a)）。
        """
        return "$$vtable" in self._properties

    @property
    def virtual_slots(self) -> list[tuple[str, tuple[str, ...]]]:
        """获取虚方法槽位表（父类槽位在前，其后为本类新增的槽位）。

        槽位身份为（方法名，不含接收者的形参类型名元组）：子类重写的方法与
        父类方法身份相同，占用同一槽位。因此派生类的槽位表以父类的槽位表为
        前缀，二者的同一下标指向同一虚方法（见.ai_changes/0.1/161）。

        不缓存结果：泛型实例化先登记空壳、再填充成员（见.ai_changes/0.1/102），
        缓存会在成员填充之前形成错误（偏少）的槽位表。

        泛型实例同样参与虚方法分派，按对象的实际类型（而非书写表达式时的静态
        类型）取虚方法表（见.ai_changes/0.1/197一.2、二.4(b)的答复）。实例化时会
        实例化父类并保留接口列表，故其实例结构体、TypeInfo与其$parent链都已
        就绪（见.ai_changes/0.1/196一.2/一.3(d)）。
        """
        slots: list[tuple[str, tuple[str, ...]]] = []
        if self._parent is not None:
            slots.extend(self._parent.virtual_slots)
        for (name, _), method in self._methods.items():
            if not method.is_virtual:
                continue
            identity: tuple[str, tuple[str, ...]] = (name, method.virtual_arg_types)
            if identity not in slots:
                slots.append(identity)
        return slots

    def virtual_slot_index(self, identity: tuple[str, tuple[str, ...]]) -> Optional[int]:
        """获取虚方法身份对应的槽位下标（不参与虚方法分派时为None）。"""
        slots: list[tuple[str, tuple[str, ...]]] = self.virtual_slots
        if identity not in slots:
            return None
        return slots.index(identity)

    def virtual_slot_impl(self, index: int) -> Optional["MethodName"]:
        """获取本类中实现指定槽位的方法（本类与父类都未实现时为None）。

        本类的实现优先；否则取父类同一下标的实现（继承链上父类的槽位表
        是本类槽位表的前缀）。抽象方法没有实现，返回None——该槽位在虚函数
        表中为NULL，由实现它的子类填入。

        "本类的实现"按方法的C名称判断是否属于本类：泛型实例化的方法其cls仍指向
        泛型类模板（见.ai_changes/0.1/102），不能按cls判断；而继承自父类的副本其
        C名称以父类开头，故按名称前缀区分。
        """
        identity: tuple[str, tuple[str, ...]] = self.virtual_slots[index]
        own_prefix: str = self.name + "$"
        # noinspection PyUnresolvedReferences
        for (name, _), method in self._methods.items():
            if not method.is_virtual or method.is_abstract:
                continue
            if method.cls is not self and not method.name.startswith(own_prefix):
                continue
            if (name, method.virtual_arg_types) == identity:
                return method
        if self._parent is not None and not self._parent.is_generic:
            parent_slots: list[tuple[str, tuple[str, ...]]] = self._parent.virtual_slots
            if index < len(parent_slots) and parent_slots[index] == identity:
                return self._parent.virtual_slot_impl(index)
        return None

    def method_implementation(self, identity: tuple[str, tuple[str, ...]]) -> Optional["MethodName"]:
        """按虚方法身份获取本类（含祖先类）的实现（无则返回None）。

        与virtual_slot_impl的区别是按下标查找，本方法按身份查找：
        接口的槽位表由接口自身的方法顺序决定，与实现类的槽位表无关，
        故实现类需要按身份找到自己对该方法的实现（见.ai_changes/0.1/170(c)）。
        """
        own_prefix: str = self.name + "$"
        # noinspection PyUnresolvedReferences
        for (name, _), method in self._methods.items():
            if not method.is_virtual or method.is_abstract:
                continue
            if method.cls is not self and not method.name.startswith(own_prefix):
                continue
            if (name, method.virtual_arg_types) == identity:
                return method
        if self._parent is not None:
            return self._parent.method_implementation(identity)
        return None

    def interface_slots(self, interface: "ClassName") -> list[Optional["MethodName"]]:
        """获取本类对某接口各槽位的实现列表（未实现的位置为None）。

        下标与接口自身的virtual_slots一致，故同一个接口在所有实现类中的
        下标相同，接口类型的接收者据此分派（见.ai_changes/0.1/170(c)）。
        """
        return [self.method_implementation(identity) for identity in interface.virtual_slots]

    def shared_parent(
            self,
            other: TypeName
    ) -> Optional["ClassName"]:
        """
        获取公共父类（继承链上最近的公共祖先），没有则返回None。

        原先两处循环都追加固定的self.parent/other.parent而不是继承链的下一项：
        父类不为None时（即类有父类）循环永不结束，追加到内存耗尽
        （MemoryError，见.ai_changes/0.1/156——混合基类对象与子类对象的数组字面量
        即会触发）。
        """
        if not isinstance(other, ClassName):
            return None
        self_parents: list[Optional[ClassName]] = [self]
        while self_parents[-1] is not None:
            self_parents.append(self_parents[-1].parent)
        self_parents.pop()
        other_parents: list[Optional[ClassName]] = [other]
        while other_parents[-1] is not None:
            other_parents.append(other_parents[-1].parent)
        other_parents.pop()
        common: list[ClassName] = list(filter(lambda x: x in other_parents, self_parents))
        return common[0] if len(common) > 0 else None

    @property
    def short_name(self) -> str:
        return "obj"

    @property
    def used_types(self) -> set["TypeName"]:
        return {self}

    @property
    def vtable_name(self) -> str:
        """
        获取类表中对应的变量名。
        """
        return f"{self.name}$$vtable"


def class_has_instance_members_without_constructor(cls: ClassName) -> bool:
    """判断类是否"有实例成员、却完全没有构造函数"（见.ai_changes/0.1/237二.3）。

    供构造调用点（expression.AttrOp.find_method的末尾）在`__new__`查找落空时给出
    专门文案：手册"类"一节的规矩是"包含动态属性的类必须添加构造方法"——这类类
    不补默认构造函数（见global_parser.__needs_default_constructor），写`E e = E();`
    原先只报`Method not found: E.__new__()`，用户看不出真实原因、也看不到写法。

    判据（两条都成立才为真）：
    - **有实例成员**：存在非静态、且不是编译器内部字段（名字以$开头的
      $refCount/$parent/$$vtable等）的属性——与definition.py判定"父类是否有
      动态属性"的口径一致；
    - **完全没有`__new__`**：方法表里没有任何`__new__`方法。方法表含继承来的
      方法（父类方法在_read_class_decl里并入了本类方法表），故子类没写但父类
      写了`__new__`时本判据为假、沿用原报错（父类构造返回父类类型的形状由
      expression._check_ctor_class给出专门报错）；有__new__但实参不匹配时同理
      为假，保持"Method not found"原报错。
    """
    if any(method.bare_name == "__new__" for method in cls.methods.values()):
        return False
    return any(not prop.is_static and not name.startswith("$")
               for name, prop in cls.properties.items())


# 元组类型定义注册表：C类型名 -> 元组类型对象（typedef文本在输出头文件时惰性生成，
# 避免泛型参数未实例化时过早求值c_typedef_text）
_TUPLE_TYPE_DEFS: dict[str, "TupleTypeName"] = {}
# 函数类型定义注册表：C类型名 -> 函数类型对象（函数指针typedef，惰性生成）
_FUNCTION_TYPE_DEFS: dict[str, "FunctionTypeName"] = {}
# 数组类型定义注册表：C类型名 -> 数组类型对象（生成typedef与各方法的C实现；
# 数组类型对象本身也要参与生成——方法的形参/返回值类型由_array_method_descs
# 给出TypeName对象，见.ai_changes/0.1/153）
_ARRAY_TYPE_DEFS: dict[str, ArrayTypeName] = {}

# 上述三个类型定义注册表在并行编译的多个线程间共享：编译线程在生成表达式时
# 注册新类型，而任一模块写出（SourceFile.write -> type_def_texts）都要遍历
# 全部注册表。遍历中另一线程登记新类型会抛"dictionary changed size during
# iteration"，使编译偶发失败（实测module_alias_0）。登记与遍历都在本锁内进行。
_TYPE_DEF_REGISTRY_LOCK: threading.Lock = threading.Lock()

# "未展开的泛型实例壳"（自嵌套泛型族的更深层实例，见GenericTable.get_cls_instance）
# 的C名集合：这些实例不生成结构体定义，但可能被别的类的成员类型/签名引用
# （如`public Box::<Box::<T>> inner;`的字段类型），故与元组/函数/数组类型定义
# 一样在每个模块的头文件里前置声明（typedef），见type_def_class_names。
_UNEXPANDED_SHELL_NAMES: set[str] = set()


class UninstantiatedGenericInstanceException(CompilerException):
    """成员查找落在一个"未展开的泛型实例壳"上（见GenericTable.get_cls_instance）。

    自嵌套泛型族（`class Box::<T>`的成员返回`Box::<Box::<T>>`）的更深层实例
    不会被展开（否则编译不终止），它们只是类型（可作为成员类型、签名类型），
    没有方法和属性。泛型实例的方法体实例化（definition.ClassDef.instantiation）
    捕获本异常并跳过"函数体需要该实例"的方法：未被使用到的深层层级因而
    不需要C定义。用户代码若对这类类型取值调用方法，则以本异常报出，提示
    显式写出该类型来实例化它。
    """

    def __init__(self, type_name: str, src_info: SourceInfo) -> None:
        super().__init__(
            f"Type {type_name} is not instantiated: it is a deeper level of a self-nesting "
            f"generic family. Write the type explicitly (for example declare a variable of "
            f"it) to instantiate it.", src_info)
        # 抛出时手里只有类声明的位置（见ClassName._ensure_instantiated），而用户
        # 需要看到的是"哪一处表达式用了这个未展开的成员"：命令流的执行方在异常
        # 越过命令边界时补上消费位置（见attach_consumer_position），此处先记下
        # 声明位置备查。
        self._decl_src_info: SourceInfo = src_info

    def attach_consumer_position(self, consumer: Optional[SourceInfo]) -> None:
        """把报错位置改到"消费该未展开成员的位置"（见.ai_changes/0.1/46二.1的答复
        "把位置精确到调用点"）。

        壳的成员查找（见ClassName._ensure_instantiated）只知道自己这个类型的
        声明位置，报在类声明上（如`class Box::<T> {`那行）——用户看不出是
        程序里哪一处需要了未展开的成员。命令流的执行方（见backend.compiler_vm.
        CompilerVM._call）知道当前命令的来源位置（访问该成员的表达式所在），
        在异常越过命令边界时调用本方法补上。

        consumer为None或没有可用的位置（行号不大于0，如编译器合成的类型解析）
        时保持原样：宁可按类声明报出，也不报一个空位置。位置按**副本**保存：
        命令流的SourceInfo对象是复用的可变对象，继续被执行会覆盖位置。
        """
        if consumer is None or consumer.lineno <= 0:
            return
        self._src_info = consumer.copy()

# 泛型函数实例化请求的全局注册表（按函数的C名 -> 类型参数元组集合）。
# 实例化请求发生在调用方模块，而泛型函数的定义位于其所在模块，
# 定义方实例化时需合并其他模块发起的请求。
_GENERIC_FUNC_INSTANCE_REQUESTS: dict[str, set[tuple[TypeName, ...]]] = {}

# 泛型类实例化请求的全局注册表（按类的C名 -> 类型参数元组集合）。
# 与泛型函数同理：调用方模块只能提出请求，实例的定义必须由定义该泛型类的
# 模块生成（见.ai_changes/0.1/111）。
_GENERIC_CLS_INSTANCE_REQUESTS: dict[str, set[tuple[TypeName, ...]]] = {}

# 泛型实例的C名序号注册表（泛型符号C名 -> {(类型实参C名, ...): 序号}）。
# 实例的C名形如Array__0、lib$identity$_0，序号原先取决于“该模块内第几个
# 被实例化”，因此调用方模块与定义方模块会各自按自己的顺序编号，得到
# 不同的C名（实测跨模块泛型函数会因此调用到错误的实例，见.ai_changes/0.1/111）。
# 改用进程内共享的注册表按（泛型符号C名, 类型实参）分配序号，使所有模块
# 对同一实例得到相同的C名。
_GENERIC_INSTANCE_INDEXES: dict[str, dict[tuple[str, ...], int]] = {}
# 本次编译中新分配序号（尚未冻结）的实例：泛型符号C名 -> 类型实参名元组集合。
# 序号表按"谁先请求谁先编号"分配时，序号取决于请求顺序（即哪个模块、哪个线程
# 先跑到调用点），同一实例在不同次编译中会得到不同的C名，调试时符号名不稳定
# （见.ai_changes/0.1/200一.2）。两趟编译在第一趟（发现趟）末尾把这些新出现的
# 实例按类型实参名排序后重新编号，故需把它们与已冻结的序号区分开。
_GENERIC_INSTANCE_INDEXES_PENDING: dict[str, set[tuple[str, ...]]] = {}
# 序号表是否已冻结：冻结后新出现的实参只能按最大序号之后追加（并告警），
# 不再重排已有序号——被跳过的模块的.c/.h沿用旧序号，重排会使新旧编译单元
# 对同一实例使用不同的C名。注意与_GENERIC_INDEXES_AVAILABLE的区别：从缓存
# 读入的表是"可用但未冻结"，第一趟照常把本次新出现的实参记为待冻结。
_GENERIC_INDEXES_FROZEN: bool = False
# 序号表是否已可用（已从缓存读入或已在本进程冻结）：不可用时不得跳过任何
# 模块（见generic_indexes_loaded）。
_GENERIC_INDEXES_AVAILABLE: bool = False
# 泛型注册表（上述请求表与序号表）在并行编译的多个线程间共享，需互斥访问：
# 1) 两个线程同时登记不同的类型实参时会读到相同的len()，使不同实例取得
#    同一序号（C名冲突）；
# 2) 一个线程遍历请求集合（合并请求、排序）时另一个线程可能正在登记新请求，
#    遍历中集合被修改会抛RuntimeError，使编译偶发失败。
_GENERIC_REGISTRY_LOCK: threading.Lock = threading.Lock()

# 符号表在调试标记占位名中的区分序号。
# 标记名中的编号按符号表（即按模块）分配，以保证生成产物与编译线程的调度
# 无关（见.ai_changes/0.1/117）；但一个编译单元中可能混入由其他符号表生成的
# 标记（例如泛型实例以调用方的符号表生成、却写入了定义方的文件），两个
# 符号表的编号会重名。故占位名中加入符号表序号使其在进程内唯一，写出时
# 再按编译单元统一重编号（见.ai_changes/0.1/123）。
_MARK_TABLE_INDEXES_LOCK: threading.Lock = threading.Lock()
_MARK_TABLE_INDEXES: int = 0


def _next_mark_table_index() -> int:
    """分配一个进程内唯一的符号表序号（用于调试标记占位名）。"""
    global _MARK_TABLE_INDEXES
    with _MARK_TABLE_INDEXES_LOCK:
        result: int = _MARK_TABLE_INDEXES
        _MARK_TABLE_INDEXES += 1
        return result


def _generic_instance_index(symbol_c_name: str, arg_names: tuple[str, ...]) -> int:
    """获取泛型实例的C名序号（同一进程内对同一实例始终返回同一序号）。

    序号表未冻结时，新实参按当前表长（即"谁先请求谁先编号"）临时编号，并记入
    待冻结集合；第一趟结束时由freeze_generic_instance_indexes按实参名排序
    重排（见.ai_changes/0.1/200一.2）。已冻结时（第二趟及之后的编译不应再出现
    新实参）按最大序号之后追加并告警：此时序号已由缓存中的序号表固定，
    重排会使已写出的模块与被跳过的模块对同一实例使用不同的C名。
    """
    with _GENERIC_REGISTRY_LOCK:
        index_table: dict[tuple[str, ...], int] = _GENERIC_INSTANCE_INDEXES.setdefault(symbol_c_name, {})
        if arg_names not in index_table:
            if _GENERIC_INDEXES_FROZEN:
                index_table[arg_names] = max(index_table.values(), default=-1) + 1
                _warn_unfrozen_instance(symbol_c_name, arg_names, index_table[arg_names])
            else:
                index_table[arg_names] = len(index_table)
                _GENERIC_INSTANCE_INDEXES_PENDING.setdefault(symbol_c_name, set()).add(arg_names)
        return index_table[arg_names]


def _warn_unfrozen_instance(symbol_c_name: str, arg_names: tuple[str, ...], index: int) -> None:
    """告警：序号表冻结后仍出现了未登记过的实例。

    这说明第一趟（发现趟）没能收集到全部实例化请求：该实例的序号取决于它
    在一趟之内被请求的先后（并行编译下即线程交错），同一工程的连续编译可能
    产出不同的C名（见.ai_changes/0.1/200一.2）。
    """
    Logger("Symbol").warning(
        f"Generic instance {symbol_c_name}__{index} ({', '.join(arg_names)}) was not discovered "
        f"in the discovery pass; its C name may vary between compilations.")


def save_generic_instance_indexes(path: str) -> None:
    """把泛型实例序号表写入缓存文件。

    序号表必须持久化：模块被跳过时其.c/.h沿用上一次编译写下的序号，而重编译的
    模块会重新分配序号，两次编译必须对同一实例给出同一序号（增量编译的产物
    才能链接，见.ai_changes/0.1/200一.2）。表按名称排序写出，内容与线程交错无关。
    :param path: 缓存文件路径。
    """
    with _GENERIC_REGISTRY_LOCK:
        lines: list[str] = []
        for symbol_c_name in sorted(_GENERIC_INSTANCE_INDEXES):
            index_table: dict[tuple[str, ...], int] = _GENERIC_INSTANCE_INDEXES[symbol_c_name]
            for arg_names in sorted(index_table):
                lines.append("|".join([symbol_c_name, *arg_names, str(index_table[arg_names])]))
    write_text_atomic_resilient(path, "\n".join(lines) + ("\n" if len(lines) > 0 else ""))


def load_generic_instance_indexes(path: str) -> bool:
    """读取缓存中的泛型实例序号表，读到时返回True。

    表不存在（首次编译、--clear-cache或缓存版本不符清空缓存）时返回False：
    本次编译按冷启动处理，全部模块重新编译，序号表按实例集合排序后重建
    （模块被跳过时其产物沿用旧序号，故没有序号表时不得跳过任何模块）。
    :param path: 缓存文件路径。
    """
    global _GENERIC_INDEXES_AVAILABLE, _GENERIC_INDEXES_FROZEN
    try:
        with open(path, "r", encoding=COMPILER_PARAMS["encoding"]) as file:
            text: str = file.read()
    except OSError:
        return False
    loaded: dict[str, dict[tuple[str, ...], int]] = {}
    for line in text.split("\n"):
        if line.strip() == "":
            continue
        items: list[str] = line.split("|")
        if len(items) < 2:
            # 损坏的条目：整表作废（本次按冷启动重新编号，见上）
            return False
        try:
            index: int = int(items[-1])
        except ValueError:
            return False
        if index < 0:
            return False
        loaded.setdefault(items[0], {})[tuple(items[1:-1])] = index
    with _GENERIC_REGISTRY_LOCK:
        _GENERIC_INSTANCE_INDEXES.clear()
        _GENERIC_INSTANCE_INDEXES.update(loaded)
        _GENERIC_INSTANCE_INDEXES_PENDING.clear()
        _GENERIC_INDEXES_AVAILABLE = True
        # 读入的序号视作已冻结者（不可重排），但本次编译在第一趟仍会登记
        # 新出现的实参，故本进程的冻结标记留待第一趟结束时再置位
        _GENERIC_INDEXES_FROZEN = False
    return True


def freeze_generic_instance_indexes() -> int:
    """冻结序号表：把本次新出现的实例按类型实参名排序后编号（两趟编译的第一步）。

    序号原先按"谁先请求谁先编号"分配，请求顺序取决于模块与线程的调度，于是
    同一实例在不同次编译中得到不同的C名（见.ai_changes/0.1/200一.2）。第一趟
    （发现趟）跑完整条流水线但只登记、不写出产物，故此处已得到本次编译的
    全部实例；对每个泛型符号，已冻结的序号保持不变（被跳过的模块的产物按旧
    序号链接），新出现的实参按名称排序后从最大序号之后依次分配。名称排序只
    取决于集合本身，与请求顺序、线程交错无关。
    :return: 本次被（重新）编号的新实例个数。
    """
    global _GENERIC_INDEXES_AVAILABLE, _GENERIC_INDEXES_FROZEN
    count: int = 0
    with _GENERIC_REGISTRY_LOCK:
        for symbol_c_name, pending in _GENERIC_INSTANCE_INDEXES_PENDING.items():
            index_table: dict[tuple[str, ...], int] = _GENERIC_INSTANCE_INDEXES.setdefault(symbol_c_name, {})
            base: int = max((index for key, index in index_table.items() if key not in pending), default=-1) + 1
            for rank, arg_names in enumerate(sorted(pending)):
                index_table[arg_names] = base + rank
                count += 1
        _GENERIC_INSTANCE_INDEXES_PENDING.clear()
        _GENERIC_INDEXES_AVAILABLE = True
        _GENERIC_INDEXES_FROZEN = True
    return count


def generic_indexes_loaded() -> bool:
    """序号表是否已可用（已冻结或已从缓存读入）。

    不可用时不得跳过任何模块：跳过的模块沿用其产物中写下的旧序号，而序号表
    要等全部模块登记完毕才能定出（见.ai_changes/0.1/200一.2）。
    """
    return _GENERIC_INDEXES_AVAILABLE


def reset_generic_registries() -> None:
    """重置进程内的泛型注册表，供两趟编译的第二趟开始前调用。

    两趟跑的是同一份输入，第二趟必须从空白状态重新登记：第一趟（发现趟）的
    请求与序号是临时的，且其登记的类型对象可能按临时序号算出了C名，留给第二趟
    会使这些陈旧名称进入生成代码（见.ai_changes/0.1/200一.2）。序号表本身保留
    （第一趟已冻结），故第二趟分配的序号与写出产物中的序号一致。

    清空后恢复导入期登记的类型定义（见_PREDEFINED_TYPE_DEFS）：那些对象只在
    Python导入时构造一次，第二趟不会重新构造它们，不恢复就会丢掉它们的结构体
    定义与方法实现（见.ai_changes/0.1/205）。
    """
    with _GENERIC_REGISTRY_LOCK:
        _GENERIC_FUNC_INSTANCE_REQUESTS.clear()
        _GENERIC_CLS_INSTANCE_REQUESTS.clear()
    with _TYPE_DEF_REGISTRY_LOCK:
        _TUPLE_TYPE_DEFS.clear()
        _FUNCTION_TYPE_DEFS.clear()
        _ARRAY_TYPE_DEFS.clear()
        _TUPLE_TYPE_DEFS.update(_PREDEFINED_TYPE_DEFS[_TYPEDEF_CATEGORY_TUPLE])
        _FUNCTION_TYPE_DEFS.update(_PREDEFINED_TYPE_DEFS[_TYPEDEF_CATEGORY_FUNC_SYNC])
        _FUNCTION_TYPE_DEFS.update(_PREDEFINED_TYPE_DEFS[_TYPEDEF_CATEGORY_FUNC_ASYNC])
        _ARRAY_TYPE_DEFS.update(_PREDEFINED_TYPE_DEFS[_TYPEDEF_CATEGORY_ARRAY])

    _TUPLE_DEL_METHODS.clear()
    # 元组toString的方法按元组C名缓存（见_get_tuple_to_string_method）：与
    # __del__同一理由——类型注册表已清空，旧方法对象指向上一轮的类型
    _TUPLE_TO_STRING_METHODS.clear()
    with _MODULE_RECORDS_LOCK:
        _MODULE_RECORDS.clear()
        _INVALID_MODULE_RECORD_REQUESTS.clear()


# ---- 模块注册记录（见.ai_changes/0.1/200二.7）----

# 正在编译的模块（线程局部，值为该模块的缓存路径）：登记到全局注册表的复合类型
# 与泛型实例化请求归属于该模块，供其注册记录写出（见_ModuleRegistrations）。
_OWNER_LOCAL: threading.local = threading.local()

# 编译是否已经开始（首个模块开始编译时置位，见begin_module_registration）：
# 用于区分"导入期登记的复合类型"与"编译期登记的复合类型"
# （见_record_predefined_type_def）
_COMPILATION_STARTED: bool = False

# 各模块本次编译登记的内容（模块缓存路径 -> 登记项）。模块编译结束时并入其注册
# 记录文件；被跳过的模块没有这部分内容，改为重放记录文件中的旧内容。
_MODULE_RECORDS_LOCK: threading.Lock = threading.Lock()
_MODULE_RECORDS: dict[str, "_ModuleRegistrations"] = {}

# 渲染类型定义文本中的嵌套层数（见type_def_texts、_record_type_registration）：
# 它>0表示"当前正在按C名重建并渲染复合类型的定义文本"
_RENDERING_TYPE_DEFS: int = 0

# 已被某个模块的注册记录登记过的复合类型键（本进程内，见_record_type_registration）：
# 渲染期按C名重建成员类型是**重复登记**，不再记在"此刻正在写产物的模块"名下
_RECORDED_TYPE_KEYS: set[tuple[int, str]] = set()

# 在本进程中不能跳过的模块（缓存路径集合）：重放注册记录失败时记入。
# 不能跳过的模块必须真正编译一次——它不编译就不会重新登记，它要恢复的登记
# 也就无处可来（见replay_module_record）。
_UNSKIPPABLE_MODULES: set[str] = set()

# Structurally valid F|/C| rows that failed symbol-table validation. A module is
# recompiled after such a failure; its invalid old rows must not be merged back by
# flush_module_record, or every later incremental build would reject them again.
_INVALID_MODULE_RECORD_REQUESTS: dict[str, set[tuple[str, tuple[str, ...]]]] = {}


class _ModuleRegistrations:
    """一个模块在本次编译中登记到全局注册表的内容（写出为注册记录文件）。

    模块被跳过时（目标头文件已是最新）不会重新编译，它的登记便不再发生：
    定义方模块看不到它发起的实例化请求、__main__.c也不再生成它用到的元组/
    数组实现或惰性元组方法（实测第二次不带--clear-cache的编译后，__main__.c
    不再包含各模块的头文件与$__global__调用）。故按模块记下登记项，跳过时据
    记录重放（见.ai_changes/0.1/200二.7）。
    """

    def __init__(self) -> None:
        # 登记的复合类型：类型定义类别（_TYPEDEF_CATEGORY_*） -> 注册表键
        self.types: set[tuple[int, str]] = set()
        # 登记的泛型实例化请求：泛型符号C名 -> 具体类型实参元组集合。
        # 泛型函数与泛型类的请求分别登记到两个全局请求表，故分开存放
        self.func_requests: dict[str, set[tuple[TypeName, ...]]] = {}
        self.cls_requests: dict[str, set[tuple[TypeName, ...]]] = {}
        # 元组的惰性编译器内建方法请求（toString/==/!=）：这些方法的实现由全局
        # 缓存驱动，并非泛型实例化请求；模块被跳过时须按记录重新创建方法。
        self.tuple_method_requests: set[tuple[str, str]] = set()


def begin_module_registration(cache_path: str) -> None:
    """标记当前线程正在编译的模块（其后登记的注册表项归属该模块）。"""
    global _COMPILATION_STARTED
    # 首个模块一开始编译，导入期即告结束（见_record_predefined_type_def）
    _COMPILATION_STARTED = True
    _OWNER_LOCAL.owner = cache_path


def end_module_registration() -> None:
    """结束当前线程的模块编译（此后登记的注册表项不再归属任何模块）。"""
    _OWNER_LOCAL.owner = None


def _current_module_owner() -> Optional[str]:
    """获取当前线程正在编译的模块的缓存路径（不在模块编译中时为None）。"""
    return getattr(_OWNER_LOCAL, "owner", None)


def _record_type_registration(category: int, key: str) -> None:
    """记录一次复合类型的登记，归属当前线程正在编译的模块。

    **渲染期按C名重建成员类型**触发的登记不再重复记（见_RENDERING_TYPE_DEFS与
    .ai_changes/0.1/212五）：生成类型定义文本时（SourceFile.write在模块编译期被调用，
    见CompilerVM.get），渲染`c_typedef_text`会按C名重建成员类型（如元组成员
    `(main$B)`），这些类型早已由"真正构造它的那个模块"登记过；再记在"此刻正在
    写产物的模块"名下，会让那条记录带上本模块符号表里解析不了的类型——下次编译
    重放该记录时按不了，模块被误判为不可跳过而重编（实测：HEAD上generics_0的
    增量构建即如此：warm构建重编5个模块、10条"Cannot restore"告警）。
    """
    owner: Optional[str] = _current_module_owner()
    if owner is None:
        return
    if _RENDERING_TYPE_DEFS > 0 and (category, key) in _RECORDED_TYPE_KEYS:
        # 已有模块登记过它（本进程内）：渲染期重建出的重复登记，不记
        return
    with _MODULE_RECORDS_LOCK:
        _MODULE_RECORDS.setdefault(owner, _ModuleRegistrations()).types.add((category, key))
        _RECORDED_TYPE_KEYS.add((category, key))


def _record_instance_request(symbol_c_name: str, t: tuple[TypeName, ...], is_class: bool) -> None:
    """记录一次泛型实例化请求，归属当前线程正在编译的模块。"""
    owner: Optional[str] = _current_module_owner()
    if owner is None:
        return
    with _MODULE_RECORDS_LOCK:
        records: _ModuleRegistrations = _MODULE_RECORDS.setdefault(owner, _ModuleRegistrations())
        requests = records.cls_requests if is_class else records.func_requests
        requests.setdefault(symbol_c_name, set()).add(t)


def _record_tuple_method_request(tuple_type: "TupleTypeName", method_kind: str) -> None:
    """记录本模块对元组惰性内建方法的请求，供增量跳过时恢复。"""
    owner: Optional[str] = _current_module_owner()
    if owner is None:
        return
    descriptor: str = type_descriptor(tuple_type)
    with _MODULE_RECORDS_LOCK:
        _MODULE_RECORDS.setdefault(owner, _ModuleRegistrations()) \
            .tuple_method_requests.add((method_kind, descriptor))


def type_descriptor(t: TypeName) -> str:
    """把类型对象转写为可在符号表中重新解析的类型字符串（注册记录用）。

    基本类型与类类型用其C名（如viola$lang$int32）：符号表按C名可解析
    （见SymbolTable.clean_namespace）。元组/数组/函数类型用源形式递归写出，
    因为它们的C名不可逆——元组的C名是元素C名带长度前缀的拼接（见
    TupleTypeName.c_name_of_names），数组的C名带$$array后缀，都不是类型分析器
    能重新解析的形式（见.ai_changes/0.1/200二.7）。
    泛型类实例的C名（如viola$util$array$Array__1）同样不可解析，改写成
    "来源泛型类::<类型实参>"的源形式。
    """
    if isinstance(t, ArrayTypeName):
        return f"{type_descriptor(t.element_type)}[]"
    if isinstance(t, TupleTypeName):
        return "(" + ", ".join(type_descriptor(x) for x in t.types) + ")"
    if isinstance(t, FunctionTypeName):
        args: str = ", ".join(type_descriptor(x) for x in t.args)
        returns: str = ", ".join(type_descriptor(x) for x in t.returns)
        return f"({args}) -> ({returns})"
    if isinstance(t, GenericMethodMarker):
        # 泛型方法的实例化请求标记（见GenericMethodMarker）：名称本身已是
        # "类C名@m@方法自身名"的内部形式，加前缀即可原样还原
        return f"{GenericMethodMarker.DESCRIPTOR_PREFIX}{t.name}"
    origin = getattr(t, "_generic_origin", None)
    if origin is not None:
        args_text: str = ", ".join(type_descriptor(x) for x in t._generic_actual_args)
        return f"{origin.name}::<{args_text}>"
    return t.name


def _descriptors_of(registrations: "_ModuleRegistrations") -> \
        tuple[set[str], dict[str, set[tuple[str, ...]]], set[tuple[str, str]]]:
    """把本模块的登记项转换为可写出的类型字符串（先取快照再转换，避免长期持锁）。"""
    with _MODULE_RECORDS_LOCK:
        types: set[tuple[int, str]] = set(registrations.types)
        func_requests: dict[str, set[tuple[TypeName, ...]]] = \
            {name: set(items) for name, items in registrations.func_requests.items()}
        cls_requests: dict[str, set[tuple[TypeName, ...]]] = \
            {name: set(items) for name, items in registrations.cls_requests.items()}
        tuple_method_requests: set[tuple[str, str]] = set(registrations.tuple_method_requests)
    type_descriptors: set[str] = set()
    with _TYPE_DEF_REGISTRY_LOCK:
        tuple_defs: dict[str, TupleTypeName] = dict(_TUPLE_TYPE_DEFS)
        function_defs: dict[str, FunctionTypeName] = dict(_FUNCTION_TYPE_DEFS)
        array_defs: dict[str, ArrayTypeName] = dict(_ARRAY_TYPE_DEFS)
    for category, key in types:
        found: Optional[TypeName] = None
        if category == _TYPEDEF_CATEGORY_ARRAY:
            found = array_defs.get(key)
        elif category == _TYPEDEF_CATEGORY_TUPLE:
            found = tuple_defs.get(key)
        else:
            found = function_defs.get(key)
        if found is not None:
            type_descriptors.add(type_descriptor(found))
    request_descriptors: dict[str, set[tuple[str, ...]]] = {}
    for prefix, requests in (("F", func_requests), ("C", cls_requests)):
        for name, items in requests.items():
            request_descriptors[f"{prefix}|{name}"] = \
                {tuple(type_descriptor(x) for x in t) for t in items}
    return type_descriptors, request_descriptors, tuple_method_requests


def flush_module_record(cache_path: str, src_path: str) -> None:
    """把该模块本次登记的项并入其注册记录文件（模块编译结束时调用）。

    与文件中的旧记录合并（而不是覆盖）：同一条登记可能因并发（同一类型先被
    另一个模块构造）而记在别的模块名下，若本模块重编译后不再产生这条登记，
    覆盖写会让它彻底消失，而别的模块被跳过时正是靠它恢复登记的。记录按名称
    排序写出，内容与线程交错无关。

    记录末尾另写出写这份产物的**编译器指纹**（"V|<指纹>"行，见
    utils.compiler_fingerprint与.ai_changes/0.1/211五.17(A)）：跳过判定（见
    CompilerVM._check_skip）据它判断产物是否由当前编译器写下，不一致即不跳过。
    本函数只写出，读侧（record_fingerprint）忽略未知行；模块记录解析T|/F|/C|
    泛型登记与Q|元组惰性方法请求。
    :param cache_path: 模块的缓存路径（不含后缀）。
    :param src_path: 模块的源文件路径（记录在文件首行，重放时校验）。
    """
    with _MODULE_RECORDS_LOCK:
        registrations: Optional[_ModuleRegistrations] = _MODULE_RECORDS.pop(cache_path, None)
    if registrations is None:
        # 本模块没有登记任何项：仍要写出（空）记录，否则它永远无法被跳过
        # （见CompilerVM._check_skip：没有记录就必须重新编译一次）
        registrations = _ModuleRegistrations()
    types, requests, tuple_method_requests = _descriptors_of(registrations)
    # 重编模块时尽量保留旧记录中可独立校验的有效条目；坏行不会重新写回。
    # 跳过路径使用严格模式，任何结构损坏都必须回退到重编。
    old = _read_module_record(cache_path + MODULE_RECORD_POSTFIX, src_path, tolerate_malformed=True)
    with _MODULE_RECORDS_LOCK:
        invalid_old_requests: set[tuple[str, tuple[str, ...]]] = \
            _INVALID_MODULE_RECORD_REQUESTS.pop(cache_path, set())
    if old is not None:
        old_types, old_requests, _old_facts, old_tuple_method_requests = old
        types |= old_types
        for name, items in old_requests.items():
            requests.setdefault(name, set()).update(
                item for item in items if (name, item) not in invalid_old_requests)
        tuple_method_requests |= old_tuple_method_requests
    lines: list[str] = [os.path.abspath(src_path), "---"]
    lines += [f"T|{text}" for text in sorted(types)]
    for name in sorted(requests):
        lines += [f"{name}|{'|'.join(item)}" for item in sorted(requests[name])]
    lines += [f"Q|{method_kind}|{descriptor}"
              for method_kind, descriptor in sorted(tuple_method_requests)]
    # 本模块的类登记（见.ai_changes/0.1/212二.1）：整份覆盖（不并入旧记录，理由见
    # _read_module_record）。本模块没有被登记过类时写出空集，于是旧的类登记随本次
    # 写出一起消失——这才与"类登记是模块自身源代码的函数"一致
    lines += class_facts_record_lines(cache_path)
    dependency_line: Optional[str] = dependency_fingerprint_line(cache_path)
    if dependency_line is not None:
        lines += [dependency_line]
    # 写下写这份产物的编译器指纹（见utils.compiler_fingerprint与上文的说明）
    lines += [fingerprint_line()]
    write_text_atomic_resilient(cache_path + MODULE_RECORD_POSTFIX, "\n".join(lines) + "\n")


def _read_module_record(record_path: str, src_path: str, *,
                        tolerate_malformed: bool = False) -> \
        Optional[tuple[set[str], dict[str, set[tuple[str, ...]]], list[str],
                       set[tuple[str, str]]]]:
    """读取注册记录，返回类型、泛型请求、类登记及元组方法请求；无效时返回None。

    记录与源文件的对应关系以首行的源文件路径校验：路径不符（模块被移动或记录
    被别的文件覆盖）时按无记录处理，调用方将重新编译该模块。第二行是分隔行
    "---"：缺少它说明文件不是本格式的记录（如残留的旧格式文件），同样按无记录
    处理。记录的格式与语义变更时应递增缓存版本（见file_marks.CACHE_VERSION），
    使旧记录随缓存目录一并清空。
    """
    try:
        with open(record_path, "r", encoding=COMPILER_PARAMS["encoding"]) as file:
            text: str = file.read()
    except OSError:
        return None
    lines: list[str] = text.split("\n")
    if len(lines) < 2 or lines[0].strip() == "" or lines[1].strip() != "---" or \
            os.path.abspath(lines[0].strip()) != os.path.abspath(src_path):
        return None
    types: set[str] = set()
    requests: dict[str, set[tuple[str, ...]]] = {}
    class_facts: list[str] = []
    tuple_method_requests: set[tuple[str, str]] = set()
    def malformed_line() -> bool:
        """坏记录在跳过时拒绝整份记录；重编时仅丢弃坏行、保留其余有效登记。"""
        return not tolerate_malformed

    for line in lines[2:]:
        if line == "":
            continue
        if line.startswith("T|"):
            descriptor: str = line[2:]
            if descriptor.strip() == "":
                if malformed_line():
                    return None
                continue
            types.add(descriptor)
        elif line.startswith(("K|", "O|")):
            # 类的继承与方法声明（见.ai_changes/0.1/212二.1）：与T|/F|/C|不同，这些行
            # **不并入旧记录**（类的登记是模块自身源代码的函数，合并会让被删掉的类
            # 一直留在表里），故读侧单独返回、写出时整份覆盖
            items: list[str] = line.split("|")
            valid: bool = False
            if items[0] == "K":
                valid = len(items) == 3 and items[1] != ""
            elif items[0] == "O" and len(items) == 3 and items[1] != "" and items[2] != "":
                identity: list[str] = items[2].split("%")
                valid = identity[0].strip() != "" and all(part.strip() != "" for part in identity[1:])
            if not valid:
                if malformed_line():
                    return None
                continue
            class_facts.append(line)
        elif line.startswith(("F|", "C|")):
            items: list[str] = line.split("|")
            # 键形如"F|泛型符号C名"，其后的各项为一个具体实例的类型实参
            if len(items) < 3 or items[1] == "" or any(item == "" for item in items[2:]):
                if malformed_line():
                    return None
                continue
            requests.setdefault(items[0] + "|" + items[1], set()).add(tuple(items[2:]))
        elif line.startswith("Q|"):
            items = line.split("|")
            if len(items) != 3 or items[1] not in ("tostring", "eq", "ne") or \
                    items[2].strip() == "":
                if malformed_line():
                    return None
                continue
            tuple_method_requests.add((items[1], items[2]))
        elif line.startswith(("D|", "V|")):
            # 依赖摘要与编译器指纹由各自的判据读取；两者必须有非空载荷。
            if line.split("|", 1)[1].strip() == "":
                if malformed_line():
                    return None
        elif not tolerate_malformed and line.split("|", 1)[0] in {
                "T", "F", "C", "Q", "K", "O", "D", "V"}:
            # 已知记录族缺少分隔符时按坏记录处理。真正未知的标签仍由其它版本
            # 的写入方扩展；本读侧只消费自己认识的行（D|/V|由其它判据读取）。
            return None
    return types, requests, class_facts, tuple_method_requests


def _generic_request_target_error(symbol_table: "SymbolTable", prefix: str, name: str,
                                  type_args: tuple[TypeName, ...]) -> Optional[str]:
    """Validate an F|/C| target and its declared type-argument count."""
    if prefix == "F":
        functions: dict[int, FunctionName] = {
            id(item): item for item in symbol_table.symbols.values()
            if isinstance(item, FunctionName) and not item.is_method and item.name == name
        }
        if len(functions) == 0:
            return f"function target {name} is not in the symbol table"
        expected: set[int] = {
            len(item.type.generic_args_str)
            for item in functions.values()
            if item.type.generic_args_str is not None and len(item.type.generic_args_str) > 0
        }
        if len(expected) == 0:
            return f"function target {name} is not generic"
        if any(isinstance(item, GenericMethodMarker) for item in type_args):
            return f"function target {name} has a method marker as a type argument"
        if len(type_args) not in expected:
            return f"function target {name} expects {sorted(expected)} type argument count(s), " \
                   f"not {len(type_args)}"
        return None

    classes: dict[int, ClassName] = {
        id(item): item for item in symbol_table.symbols.values()
        if isinstance(item, ClassName) and item.name == name
    }
    if len(classes) == 0:
        return f"class target {name} is not in the symbol table"

    method_markers: list[int] = [
        index for index, item in enumerate(type_args) if isinstance(item, GenericMethodMarker)
    ]
    if len(method_markers) > 0:
        if method_markers != [0]:
            return f"class target {name} has a misplaced generic-method marker"
        marker: GenericMethodMarker = type_args[0]
        try:
            marker_class: str = marker.cls_name
            method_name: str = marker.method_bare_name
            method_arg_count: int = marker.method_arg_count
        except (IndexError, ValueError):
            return f"class target {name} has an invalid generic-method marker"
        if marker_class != name:
            return f"generic-method marker names {marker_class}, not class {name}"
        for cls in classes.values():
            class_arg_count: int = len(cls.generic_args_str or [])
            if len(type_args) != 1 + class_arg_count + method_arg_count:
                continue
            if cls.find_generic_method(method_name, method_arg_count) is not None:
                return None
        return f"class target {name} does not declare the requested generic method " \
               f"{method_name}::<{method_arg_count}> with the recorded argument count"

    if any(isinstance(item, GenericMethodMarker) for item in type_args):
        return f"class target {name} has a misplaced generic-method marker"
    for cls in classes.values():
        declared: Optional[list[str]] = cls.generic_args_str
        if cls.is_generic and declared is not None and len(type_args) == len(declared):
            return None
    declared_counts: list[int] = sorted({
        len(cls.generic_args_str or []) for cls in classes.values() if cls.is_generic
    })
    if len(declared_counts) == 0:
        return f"class target {name} is not generic"
    return f"class target {name} expects {declared_counts} type argument count(s), " \
           f"not {len(type_args)}"


def _remember_invalid_module_record_request(cache_path: str, key: str,
                                           type_args: tuple[str, ...]) -> None:
    """Exclude a rejected old F|/C| row from the subsequent record merge."""
    with _MODULE_RECORDS_LOCK:
        _INVALID_MODULE_RECORD_REQUESTS.setdefault(cache_path, set()).add((key, type_args))


def replay_module_record(record_path: str, src_path: str, symbol_table_path: str) -> bool:
    """把模块的注册记录重放到全局注册表（被跳过的模块据此恢复其登记）。

    重新解析记录中的类型字符串：复合类型的构造器会自行登记（register_tuple_type
    等），泛型实例化请求则登记回请求表，于是本模块不重新编译也与重新编译一样
    对外可见。类型字符串在记录所属模块的符号表中按**编译器内部解析**——记录正是
    该模块编译时写下的，可能含有语言隐式生成的类型（如sq异常处理使用的Exception），
    或传递导入模块的私有类型；这些名字在源码级不一定对当前模块可见，但记录本身是
    编译器生成的内部事实，不应因此被判为无法重放。
    :param record_path: 注册记录文件路径。
    :param src_path: 记录所属的源文件路径（用于校验记录归属）。
    :param symbol_table_path: 该模块的符号表缓存文件路径（记录非空时才读取）。
    :return: 关键条目（泛型实例化请求）都重放成功时返回True；记录不属于该模块、
             或有解析不了的请求时返回False，调用方应改为重新编译该模块
             （不重新编译就恢复不了它登记的内容）。
    """
    record = _read_module_record(record_path, src_path)
    if record is None:
        return False
    types, requests, class_facts, tuple_method_requests = record
    module_cache_path: str = record_path[:-len(MODULE_RECORD_POSTFIX)] \
        if record_path.endswith(MODULE_RECORD_POSTFIX) else record_path
    if len(types) == 0 and len(requests) == 0 and len(tuple_method_requests) == 0:
        # 无登记内容的模块（多数模块如此）：不必读符号表
        if len(class_facts) > 0:
            replay_class_facts_lines(module_cache_path, class_facts)
        return True
    symtab: SymbolTable = SymbolTable.read_from(symbol_table_path)
    success: bool = True
    resolved_types: dict[str, TypeName] = {}
    resolved_tuple_methods: list[tuple[str, TupleTypeName]] = []
    resolved_generic_requests: list[tuple[str, str, tuple[TypeName, ...]]] = []
    with symtab.internal_resolution():
        for text in sorted(types):
            resolved_type: Optional[TypeName] = symtab.resolve_type_name(text)
            if resolved_type is None:
                # 本模块解析不了的复合类型：写出产物时要为取名重建类型对象
                # （见CompilerVM.get），重建出来的可能是别的模块的类型，本模块的符号表
                # 里没有它。原先按"它由拥有它的那个模块的记录负责恢复"跳过并只记
                # debug日志——实测这条不变式并不成立（见.ai_changes/0.1/211五）：
                # 记录写入时能解析、重放时失效的类型会让该模块（及其引用者）的实例化
                # 产物缺失，而模块仍被判为可跳过（确定性复现：同一输入的全量构建与
                # 跳过构建，__main__.c行数17367 vs 14676，30个`__N$`符号只在全量构建里）。
                # 现在解析不了即不再视为可跳过：本模块必须真正重编译一次。
                Logger("Symbol").warning(
                    f"Cannot restore registered type {text} of {src_path} (not in its symbol table): "
                    f"the module will be recompiled.")
                success = False
            else:
                resolved_types[text] = resolved_type
        for method_kind, descriptor in sorted(tuple_method_requests):
            tuple_type: Optional[TypeName] = resolved_types.get(descriptor)
            if tuple_type is None:
                tuple_type = symtab.resolve_type_name(descriptor)
            if not isinstance(tuple_type, TupleTypeName):
                Logger("Symbol").warning(
                    f"Cannot restore tuple {method_kind} method ({descriptor}) of {src_path} "
                    f"from its module record.")
                success = False
                continue
            if method_kind == "tostring":
                can_restore: bool = _tuple_can_to_string(tuple_type)
            else:
                can_restore = _tuple_can_eq(tuple_type) if method_kind == "eq" else _tuple_can_ne(tuple_type)
            if not can_restore:
                Logger("Symbol").warning(
                    f"Cannot restore tuple {method_kind} method ({descriptor}) of {src_path}: "
                    "the tuple does not support that method.")
                success = False
                continue
            resolved_tuple_methods.append((method_kind, tuple_type))
        for key, items in sorted(requests.items()):
            prefix, _, name = key.partition("|")
            for item in sorted(items):
                resolved: list[TypeName] = []
                for text in item:
                    try:
                        t: Optional[TypeName] = symtab.resolve_type_name(text)
                    except (CompilerException, IndexError, ValueError):
                        # The descriptor belongs to cache metadata, not user source: a
                        # malformed marker/type makes this row unusable and triggers a
                        # module rebuild rather than surfacing as a compiler error.
                        t = None
                    if t is None:
                        Logger("Symbol").warning(
                            f"Cannot restore generic instance {name} ({', '.join(item)}) of {src_path} "
                            f"from its module record.")
                        success = False
                        break
                    resolved.append(t)
                if len(resolved) != len(item):
                    _remember_invalid_module_record_request(module_cache_path, key, item)
                    continue
                resolved_args: tuple[TypeName, ...] = tuple(resolved)
                target_error: Optional[str] = _generic_request_target_error(
                    symtab, prefix, name, resolved_args)
                if target_error is not None:
                    Logger("Symbol").warning(
                        f"Cannot restore generic instance {name} ({', '.join(item)}) of {src_path}: "
                        f"{target_error}; the module will be recompiled.")
                    success = False
                    _remember_invalid_module_record_request(module_cache_path, key, item)
                    continue
                resolved_generic_requests.append((prefix, name, resolved_args))
    if not success:
        # 不把部分重放的类事实、元组方法或泛型请求泄漏给本趟剩余编译；该模块
        # 将重新编译，下一次再用完整记录走跳过路径。
        mark_module_unskippable(module_cache_path)
        return False
    for method_kind, tuple_type in resolved_tuple_methods:
        if method_kind == "tostring":
            _get_tuple_to_string_method(tuple_type, record_request=False)
        else:
            suffix: str = TUPLE_EQ_SUFFIX if method_kind == "eq" else TUPLE_NE_SUFFIX
            _get_tuple_equality_method(tuple_type, suffix, record_request=False)
    with _GENERIC_REGISTRY_LOCK:
        for prefix, name, resolved in resolved_generic_requests:
            if prefix == "F":
                _GENERIC_FUNC_INSTANCE_REQUESTS.setdefault(name, set()).add(resolved)
            else:
                _GENERIC_CLS_INSTANCE_REQUESTS.setdefault(name, set()).add(resolved)
    # 类登记只有在本记录的类型和实例化请求都已恢复后才提交，避免坏记录里的旧
    # 继承关系误导跨模块TCO判据。
    if len(class_facts) > 0:
        replay_class_facts_lines(module_cache_path, class_facts)
    return True


def mark_module_unskippable(cache_path: str) -> None:
    """标记该模块在本进程中不得跳过（其登记无法从记录恢复时必须真正编译一次）。"""
    with _MODULE_RECORDS_LOCK:
        _UNSKIPPABLE_MODULES.add(cache_path)


def mark_module_must_recompile(cache_path: str) -> None:
    """标记该模块本次编译必须重新编译（跨模块重写让它的产物/结论失效，见.ai_changes/0.1/212二.1）。

    与mark_module_unskippable的区别在**生存期**：后者是"本进程内不再跳过"（用于
    "记录恢复不了、再跳过就会循环"的场合），本标记只在**本次编译运行**内有效
    （见reset_class_facts）：第二趟要重编它，而下次编译按正常的跳过判据走
    （那时它的产物已经是按完整事实集生成的）。
    """
    with _CLASS_FACTS_LOCK:
        _TCO_RECOMPILE_REQUIRED.add(os.path.abspath(cache_path))


def is_module_skippable(cache_path: str) -> bool:
    """该模块当前是否允许跳过（其登记能从记录恢复、且序号表已就绪）。"""
    with _MODULE_RECORDS_LOCK:
        if cache_path in _UNSKIPPABLE_MODULES:
            return False
    with _CLASS_FACTS_LOCK:
        if os.path.abspath(cache_path) in _TCO_RECOMPILE_REQUIRED:
            return False
    return _GENERIC_INDEXES_AVAILABLE


# ─────────────────────────────────────────────────────────────────────────────
# 跨模块的"类继承与自身方法声明"登记表：方法自递归尾递归优化（TCO）判据用
# （见.ai_changes/0.1/212二.1、三）。
#
# 背景：方法自递归的TCO要求"没有子类重写该方法"，而重写者可能定义在**另一个
# 模块**里（基类在模块甲、重写子类在模块乙——乙导入甲，故甲先编译：编译甲时
# 乙的类还不在符号表里，见.ai_changes/0.1/211一.7）。故按模块登记"类 -> 父类"与
# "类 -> 自己声明的虚方法身份（裸名＋形参类型名元组，见MethodName.virtual_identity；
# 按身份而非裸名匹配，使同名不同形参的重载互不干扰，见.ai_changes/0.1/213二.9）"，
# 让判据能按**全项目**的类继承关系查询。登记内容
# 随产物一同写进模块注册记录（K|/O|行，见flush_module_record），模块被跳过时
# 重放（见replay_module_record），于是被跳过的模块也参与判据。
#
# 进程内的表是**单调累积**的（只增不减）：一趟编译结束时（Project.finish）把本趟
# 各模块的登记并进来，再统一结算（见finish_class_facts_pass）。结算做的判断：
#   · 本趟**真正编译**的模块里出现了"新事实"（与本进程此前对该模块的登记不同：
#     首次编译、源文件改动后重编译、缓存被清空都算），且该事实命中"某个类的
#     虚方法被后代类重写"时：被重写方法的所属模块这次可能是按旧事实产出的
#     （编译顺序上它可能早于重写者，也可能这次根本没编译、直接沿用上次产物），
#     故标记它不可跳过（跳过判定不放行），并要求本次编译再跑一趟（见
#     tail_recursive_second_pass_needed）：第二趟里它重新编译，判据看到的事实
#     集才是完整的，最终产物与"直接全量编译"一致。
#   · 被跳过模块**重放**得到的事实不触发上面的标记：它的源代码没变，那条事实在
#     它上次产出时就已存在（那次已经标记过），故重放只用于判据查询。
# 于是判据的结论与模块的编译顺序、与线程调度都无关（见.ai_changes/0.1/212三）。
#
# MainController.run在一趟编译开始处清空本表（一次运行 = 一个工程的一次编译）。
_CLASS_FACTS_LOCK: threading.Lock = threading.Lock()

# 类C名 -> 父类C名
_CLASS_PARENT: dict[str, str] = {}
# 类C名 -> 该类**自己声明**的虚方法**身份**集合（继承来的副本不算，见class_facts_of）。
# 身份＝方法裸名＋不含接收者的形参类型名元组（见MethodName.virtual_identity）：
# 按身份匹配后，同名不同形参的重载不再互相干扰（原先只按裸名匹配，会让"基类
# acc(int32)与子类acc(string)"这类无关重载也让基类方法失去优化，见开发疑问
# 记录213二.9）
_CLASS_DECLARED_METHODS: dict[str, set[tuple[str, tuple[str, ...]]]] = {}
# 类C名 -> 定义它的模块的缓存路径（合成类如泛型实例可能没有条目）
_CLASS_OWNER_MODULE: dict[str, str] = {}
# 模块缓存路径 -> 该模块的登记项（(类名, 父类名, 自身声明的虚方法身份集合)）
_CLASS_FACTS_BY_MODULE: dict[str, list[tuple[str, Optional[str], set[tuple[str, tuple[str, ...]]]]]] = {}
# 本趟已下发过"方法自递归TCO"的（类C名, 方法身份）：判据的结论依赖下发时的事实集，
# 若之后才登记进来"该类的方法被某个后代重写"的事实，这些结论就要重做
# （见_note_override_hits）
_TCO_APPLIED_METHODS: set[tuple[str, tuple[str, tuple[str, ...]]]] = set()
# 待标记"本趟必须重编"的模块缓存路径（一趟结束时统一标记）
_TCO_PENDING_UNSKIPPABLE: set[str] = set()
# 本次编译里必须重新编译的模块（见mark_module_must_recompile；随运行结束而失效）
_TCO_RECOMPILE_REQUIRED: set[str] = set()
# 本次编译是否需要第二趟（见tail_recursive_second_pass_needed）
_TCO_SECOND_PASS_NEEDED: bool = False


def reset_class_facts() -> None:
    """清空跨模块类登记表（一次编译运行的开始处调用，见.ai_changes/0.1/212二.1）。"""
    global _TCO_SECOND_PASS_NEEDED
    with _CLASS_FACTS_LOCK:
        _CLASS_PARENT.clear()
        _CLASS_DECLARED_METHODS.clear()
        _CLASS_OWNER_MODULE.clear()
        _CLASS_FACTS_BY_MODULE.clear()
        _TCO_APPLIED_METHODS.clear()
        _TCO_PENDING_UNSKIPPABLE.clear()
        _TCO_RECOMPILE_REQUIRED.clear()
        _TCO_SECOND_PASS_NEEDED = False
        # 渲染期重复登记的判据（见_record_type_registration）按"一次编译运行"生效：
        # 两趟之间不清——第一趟登记的键在第二趟的模块编译期间同样算"已登记过"
        pass


def class_facts_of(namespace: list[NamespaceName],
                   symbol_table: SymbolTable) -> list[tuple[str, Optional[str], set[tuple[str, tuple[str, ...]]]]]:
    """取出本模块自己定义的类的登记项（类C名, 父类C名, 自身声明的虚方法身份）。

    只取**本模块定义的**类：`ClassName.namespace`给出的就是定义它的模块的命名
    空间（从别的模块导入来的类，其命名空间是那个模块的）。泛型实例等合成类的
    命名空间为空，按其来源泛型类的命名空间归属本模块。

    方法只取"自己声明的**虚**方法"：继承来的副本在子类的methods里也有条目，但其
    `cls`是定义它的父类（C名也属于父类），故按`m.cls`是否为该类判定。非虚方法
    （析构、静态、原生等）与判据无关（见MethodName.is_virtual），不收进表里——
    否则"每个类都声明__del__、其祖先object也声明__del__"会让"跨模块命中"遍地都是。
    方法按**身份**（裸名＋形参类型名元组，见MethodName.virtual_identity）登记，
    与虚槽位的判据一致：同名不同形参的重载是两个不同的身份，互不影响
    （见.ai_changes/0.1/213二.9）。
    """
    own_ns: str = "$".join(x.name for x in namespace)
    result: list[tuple[str, Optional[str], set[tuple[str, tuple[str, ...]]]]] = []
    for sym in symbol_table.symbols.values():
        if not isinstance(sym, ClassName) or sym.name.endswith("$$vtable"):
            # 虚函数表占位符不是类
            continue
        if sym.is_unexpanded_shell:
            # 未展开的泛型实例壳（自嵌套泛型族的更深层实例，见
            # GenericTable.get_cls_instance）没有成员表，也没有自己声明的虚方法：
            # 它不生成C定义、不参与虚方法重写判据，直接跳过（读members会报
            # UninstantiatedGenericInstanceException）。
            continue
        cls_ns: str = "$".join(x.name for x in sym.namespace)
        if cls_ns != own_ns:
            if cls_ns != "" or not sym.is_generic_instance:
                continue
            origin: Optional[ClassName] = getattr(sym, "_generic_origin", None)
            if origin is None or "$".join(x.name for x in origin.namespace) != own_ns:
                continue
        parent: Optional[str] = sym.parent.name if sym.parent is not None else None
        declared: set[tuple[str, tuple[str, ...]]] = set()
        for method in sym.methods.values():
            if method.is_virtual and method.cls is not None and method.cls.name == sym.name:
                declared.add(method.virtual_identity)
        result.append((sym.name, parent, declared))
    return result


def register_class_facts(cache_path: str, namespace: list[NamespaceName], symbol_table: SymbolTable) -> None:
    """登记一个**本趟真正编译过**的模块的类事实（其产物写出之前调用）。

    :param cache_path: 模块的缓存路径（不含后缀）。
    :param namespace: 模块的命名空间。
    :param symbol_table: 编译该模块时所用的符号表（含它自己定义的类）。
    """
    facts: list[tuple[str, Optional[str], set[str]]] = class_facts_of(namespace, symbol_table)
    with _CLASS_FACTS_LOCK:
        _merge_class_facts(cache_path, facts)
        _note_override_hits(cache_path, facts)


def _merge_class_facts(cache_path: str,
                       facts: list[tuple[str, Optional[str], set[tuple[str, tuple[str, ...]]]]]) -> None:
    """把一份类事实并入全局表（调用时须持有_CLASS_FACTS_LOCK）。

    被本次登记替换掉的旧项（类被删除、方法被删除）不从这里摘除：摘除要按"各模块
    登记项之和"整表重建，而留下来的旧项只会让判据更保守（少优化一次），不会让
    判据放过一个真的重写，故按"只增不减"处理（见.ai_changes/0.1/212的说明）。
    """
    for cls_name, parent, declared in facts:
        if parent is not None:
            _CLASS_PARENT.setdefault(cls_name, parent)
        _CLASS_DECLARED_METHODS.setdefault(cls_name, set()).update(declared)
        _CLASS_OWNER_MODULE.setdefault(cls_name, os.path.abspath(cache_path))
    _CLASS_FACTS_BY_MODULE[os.path.abspath(cache_path)] = list(facts)


def _note_override_hits(cache_path: str,
                        facts: list[tuple[str, Optional[str], set[tuple[str, tuple[str, ...]]]]]) -> None:
    """登记事实之后，把"已被本趟某次方法TCO跨过、现在才露面的重写"记下来（持锁调用）。

    "下发的TCO结论"与"重写事实"谁先到都可能，故两个方向都要查（对本次登记带来的
    每条"类D自己声明了虚方法身份i"）：
      ① D的**祖先**A也声明i（D重写了A）：若(A, i)本趟已下发过TCO，那条结论是在
         看不到D（或看不到"它会被重写"）的情况下做出的；
      ② (D, i)本趟已下发过TCO，而全项目里有D的**后代**E也声明i（E重写了D）：
         那条结论是在看不到E的情况下做出的。
    命中即把"被重写者（其方法被TCO过的那个类）的所属模块"标记为本次编译必须重编
    （见finish_class_facts_pass），并要求再跑一趟（见tail_recursive_second_pass_needed）
    ——第二趟里它重新编译，判据看到的事实集才是完整的，结论与"直接全量编译"一致。

    按**身份**（裸名＋形参类型名元组）匹配，与虚槽位判据一致：同名不同形参的重载
    互不干扰（见.ai_changes/0.1/213二.9）。

    这样判定与"事实什么时候登记进来"无关：事实早于结论到达时，结论本身就按完整
    事实做出；晚于结论到达时，这里把那条结论改掉（见.ai_changes/0.1/212二.1）。
    """
    global _TCO_SECOND_PASS_NEEDED
    compiling: str = os.path.abspath(cache_path)
    for cls_name, _parent, declared in facts:
        for identity in declared:
            for ancestor in _ancestors_declaring(cls_name, identity):
                if (ancestor, identity) not in _TCO_APPLIED_METHODS:
                    continue
                owner: Optional[str] = _CLASS_OWNER_MODULE.get(ancestor)
                if owner is not None and owner != compiling:
                    _TCO_PENDING_UNSKIPPABLE.add(owner)
                    _TCO_SECOND_PASS_NEEDED = True
            if (cls_name, identity) not in _TCO_APPLIED_METHODS:
                continue
            if _overriding_descendant(cls_name, identity) is None:
                continue
            _TCO_PENDING_UNSKIPPABLE.add(_CLASS_OWNER_MODULE.get(cls_name, compiling))
            _TCO_SECOND_PASS_NEEDED = True


def note_method_tail_recursive_applied(cls_name: str, identity: tuple[str, tuple[str, ...]]) -> None:
    """记下"本趟为这个类的这个虚方法身份下发过方法自递归TCO"（见.ai_changes/0.1/212二.1）。

    判据（CallOp._method_self_call_targets_this_function）在下发优化时调用。它让
    "下发的结论依赖当时的事实集"这件事可被事后核对：之后登记进来的重写事实会据此
    把相关模块标记为重编（见_note_override_hits）。身份取MethodName.virtual_identity。
    """
    with _CLASS_FACTS_LOCK:
        _TCO_APPLIED_METHODS.add((cls_name, identity))


def class_method_overridden_elsewhere(cls_name: str,
                                      identity: tuple[str, tuple[str, ...]]) -> Optional[str]:
    """查询全项目里是否有cls_name的后代类自己声明了同一虚方法身份的实现。

    返回第一个这样的后代类的C名（方法自递归TCO的判据据此放弃优化），没有则None。
    身份＝裸名＋不含接收者的形参类型名元组（见MethodName.virtual_identity）：同名
    不同形参的重载是两个身份，不会让彼此失去优化（原先只按裸名匹配，见开发疑问
    记录212二.1与213二.9）。
    """
    with _CLASS_FACTS_LOCK:
        return _overriding_descendant(cls_name, identity)


def _overriding_descendant(cls_name: str, identity: tuple[str, tuple[str, ...]]) -> Optional[str]:
    """在全局表里查找cls_name的后代类中自己声明了identity者（调用时须持锁）。"""
    for other, declared in _CLASS_DECLARED_METHODS.items():
        if other == cls_name or identity not in declared:
            continue
        seen: set[str] = {other}
        current: Optional[str] = _CLASS_PARENT.get(other)
        while current is not None and current not in seen:
            if current == cls_name:
                return other
            seen.add(current)
            current = _CLASS_PARENT.get(current)
    return None


def _ancestors_declaring(cls_name: str, identity: tuple[str, tuple[str, ...]]) -> list[str]:
    """列出cls_name的祖先链里自己声明了虚方法身份identity的类（不含自身）。

    调用时须持有_CLASS_FACTS_LOCK。链条按父类名走（不认识的名字即止），
    用seen集合防成环。
    """
    result: list[str] = []
    seen: set[str] = {cls_name}
    current: Optional[str] = _CLASS_PARENT.get(cls_name)
    while current is not None and current not in seen:
        seen.add(current)
        if identity in _CLASS_DECLARED_METHODS.get(current, set()):
            result.append(current)
        current = _CLASS_PARENT.get(current)
    return result


def finish_class_facts_pass() -> None:
    """一趟编译结束时结算类登记表（见.ai_changes/0.1/212二.1、三）。

    "本趟必须重编"与"需要第二趟"在登记事实时就地判定（见_note_override_hits）；
    此处只把待标记的模块落到本轮的"必须重编"集合里，并清空本趟的"已下发TCO"记录：
    第二趟是重新下发的，其结论按当时的完整事实集做出，记录同样只对本趟有效。
    """
    with _CLASS_FACTS_LOCK:
        pending: list[str] = sorted(_TCO_PENDING_UNSKIPPABLE)
        _TCO_PENDING_UNSKIPPABLE.clear()
        _TCO_APPLIED_METHODS.clear()
    for path in pending:
        mark_module_must_recompile(path)


def tail_recursive_second_pass_needed() -> bool:
    """本次编译是否需要第二趟（见.ai_changes/0.1/212二.1）。"""
    with _CLASS_FACTS_LOCK:
        return _TCO_SECOND_PASS_NEEDED


def class_facts_record_lines(cache_path: str) -> list[str]:
    """获取该模块登记项的写出行（K|类|父类 与 O|类|裸名%类型1%类型2，注册记录用）。

    虚方法身份按`%`分隔书写（裸名在首段，其后各段是形参类型名）：C名与裸名里都
    不会出现`%`，故可无条件切分（见.ai_changes/0.1/213二.9）。
    """
    with _CLASS_FACTS_LOCK:
        facts: Optional[list[tuple[str, Optional[str], set[tuple[str, tuple[str, ...]]]]]] = \
            _CLASS_FACTS_BY_MODULE.get(os.path.abspath(cache_path))
    if facts is None:
        return []
    lines: list[str] = []
    for cls_name, parent, declared in sorted(facts):
        lines.append(f"K|{cls_name}|{parent if parent is not None else ''}")
        for identity in sorted(declared):
            method_name, arg_types = identity
            lines.append(f"O|{cls_name}|" + "%".join((method_name, *arg_types)))
    return lines


def replay_class_facts_lines(cache_path: str, lines: list[str]) -> None:
    """重放注册记录里的类登记行（被跳过的模块据此参与判据，见.ai_changes/0.1/212二.1）。"""
    facts: dict[str, tuple[Optional[str], set[tuple[str, tuple[str, ...]]]]] = {}
    for line in lines:
        parts: list[str] = line.split("|")
        if len(parts) < 3:
            continue
        if parts[0] == "K":
            facts.setdefault(parts[1], (parts[2] if parts[2] != "" else None, set()))
        elif parts[0] == "O":
            entry: tuple[Optional[str], set[tuple[str, tuple[str, ...]]]] = \
                facts.setdefault(parts[1], (None, set()))
            identity_parts: list[str] = parts[2].split("%")
            entry[1].add((identity_parts[0], tuple(identity_parts[1:])))
    with _CLASS_FACTS_LOCK:
        merged: list[tuple[str, Optional[str], set[tuple[str, tuple[str, ...]]]]] = \
            [(name, parent, declared) for name, (parent, declared) in sorted(facts.items())]
        _merge_class_facts(cache_path, merged)
        # 重放的事实同样要核对"本趟是否已经据此下发过TCO"：被跳过的模块的重放
        # 可能晚于某个模块的编译，而那个模块的判据当时还看不到这条事实
        # （见_note_override_hits与.ai_changes/0.1/212二.1）
        _note_override_hits(cache_path, merged)
# 基本数据类型的运行时类型标签（定义于viola_libs/viola/runtime.c，声明见
# runtime.h"运行时类型标签"）：C类型名 -> 标签常量的C名。函数值的形参类型表
# argTypes用它描述"基本数据类型的形参"（见.ai_changes/0.1/197一.3）。
_BASIC_TYPE_TAG_NAMES: dict[str, str] = {
    "viola$lang$bool": "viola$lang$type$bool$$tag",
    "viola$lang$int8": "viola$lang$type$int8$$tag",
    "viola$lang$int16": "viola$lang$type$int16$$tag",
    "viola$lang$int32": "viola$lang$type$int32$$tag",
    "viola$lang$int64": "viola$lang$type$int64$$tag",
    "viola$lang$uint8": "viola$lang$type$uint8$$tag",
    "viola$lang$uint16": "viola$lang$type$uint16$$tag",
    "viola$lang$uint32": "viola$lang$type$uint32$$tag",
    "viola$lang$uint64": "viola$lang$type$uint64$$tag",
    "viola$lang$float32": "viola$lang$type$float32$$tag",
    "viola$lang$float64": "viola$lang$type$float64$$tag",
    "viola$lang$float128": "viola$lang$type$float128$$tag",
    "viola$lang$ptr": "viola$lang$type$ptr$$tag",
}
# 没有ClassTypeInfo（不参与虚分派、也就没有$$vtable符号）的运行库类型：
# C类型名 -> 运行库提供的类型信息常量的C名（见runtime.h"类型信息"）。
# 它们的值在C层是带成员的结构体（不是基本数据类型的裸数据），故种类为
# "非值类型"（见.ai_changes/0.1/199二.2）。
_NO_VTABLE_CLASS_TAG_NAMES: dict[str, str] = {
    "viola$lang$object": "viola$lang$type$object$$tag",
    "viola$lang$string": "viola$lang$type$string$$tag",
    "viola$lang$slice": "viola$lang$type$slice$$tag",
}
# 类型信息结构体与种类的C名（与runtime.h一致）
TYPE_INFO_BASE_T: str = "viola$dynamic$TypeInfo"
TYPE_INFO_KIND_PREFIX: str = "VIOLA_TYPE_KIND_"


def type_tag_c_name(t: TypeName) -> Optional[str]:
    """获取类型t的类型信息常量的C名称（无对应常量时返回None）。

    复合类型（数组/元组/函数类型）的类型信息由编译器生成：每种类型一个全局
    单例（定义在唯一的编译单元__main__.c中，见type_tag_impl_texts），
    供函数值的形参类型表argTypes使用（见.ai_changes/0.1/199二.2）。
    """
    if isinstance(t, ArrayTypeName):
        return sanitize_c_identifier(t.c_alloc_name) + "$$tag"
    if isinstance(t, (TupleTypeName, FunctionTypeName)):
        return sanitize_c_identifier(t.name) + "$$tag"
    return None


def array_empty_instance_name(arr_name: str) -> str:
    """获取数组类型的"空数组单例"变量名（见.ai_changes/0.1/237五·D1）。

    每种数组类型生成一个静态的空数组对象（size为0、data为NULL、引用计数为1），
    名字与类型信息常量（type_tag_c_name）同源：`<C名>$$empty`。定义在唯一的
    编译单元__main__.c（见array_type_impl_texts），各模块头文件里是对应的
    extern声明（见_array_type_decl_text）。

    用途：手册把数组的null与空数组同口径（"数组的null同样按空数组口径"），
    而生成C的零值就是NULL——数组方法收到的_this为NULL时归一到本单例，
    调用方把null数组交给toString的默认转换（_objectToString）时同样归一到
    本单例，使类型名而非"(object@0)"被打印出来（见.ai_changes/0.1/237五·D8）。
    :param arr_name: 数组的C名（c_alloc_name）。
    :return: 单例变量的C名。
    """
    return sanitize_c_identifier(arr_name) + "$$empty"


def runtime_type_tag_expression(t: TypeName, symbol_table: Optional["SymbolTable"]) -> str:
    """获取表示类型t的类型信息表达式（无法表示时返回"NULL"）。

    供函数值的形参类型表argTypes使用（见.ai_changes/0.1/197一.3、199二.2、
    7一.4）：基本数据类型与ptr指向运行库提供的常量；类与接口指向其
    ClassTypeInfo（$$vtable，全局唯一）；数组/元组/函数类型指向编译器生成的
    类型信息常量（见type_tag_c_name）；运行库自带的无虚分派类型
    （string/slice/object）指向运行库提供的常量；wrapper类与unsafe类各自
    有自己的ClassTypeInfo（与普通类一样由定义该类的模块输出，见
    ClassDef.outer_text），故同样指向其$$vtable；cpart类按约定直接视为C结构体、
    运行库的绑定类（其声明只提供原生方法，结构体由C侧定义）都没有这种常量，
    与"已知但无法在运行期分辨"的类型一同指向"非值类型"常量；泛型参数等无法
    在运行期表示者为NULL（调用点对该形参不做动态类型检查）。
    """
    if isinstance(t, ClassName):
        if isinstance(t, PointerTypeName):
            # 指针类型：C层是裸指针，用ptr的类型信息描述
            return "((void *)&viola$lang$type$ptr$$tag)"
        no_vtable_tag: Optional[str] = _NO_VTABLE_CLASS_TAG_NAMES.get(t.name)
        if no_vtable_tag is not None:
            return f"((void *)&{no_vtable_tag})"
        if not _type_is_fully_concrete_deep(t):
            # 泛型类模板与其伪实例（如Box::<T>），以及实参含伪实例的实例
            # （如Box::<Box::<T>>，同样不产生C定义，见_type_is_fully_concrete_deep）：
            # 不能取其类型信息
            return "NULL"
        # 数组与元组类型的C表示也是类（见ArrayTypeName/TupleTypeName），
        # 其类型信息是编译器生成的常量，须先于下面的"非值类型"判定
        composite_tag: Optional[str] = type_tag_c_name(t)
        if composite_tag is not None:
            return f"((void *)&{composite_tag})"
        if t.is_c_part or not t.has_vtable_property \
                or (symbol_table is not None and symbol_table.is_native_class(t.self_name)
                    and not has_runtime_class_type_info(t)):
            # 已知但不是基本数据类型、又没有ClassTypeInfo（结构体不含$$vtable，
            # 不参与虚分派）：用"非值类型"类型信息，使"形参是基本数据类型而实参
            # 是这类值"能被判出。cpart类按约定直接视为C结构体（不生成类型信息
            # 常量），运行库的绑定类（其声明只提供原生方法，结构体由C侧定义）
            # 的$$vtable字段即由是否含该属性判定。
            # Exception与其子类是例外（见.ai_changes/0.1/227二.1）：它们的
            # ClassTypeInfo由运行库提供（viola/lang/exception.c），与编译器生成的
            # 普通类同一形状，故按下面一条给出真实类型信息——否则
            # `(as ValueError)e`这类向下转换会与"非值类型"常量比较而恒失败
            return "((void *)&viola$lang$type$other$$tag)"
        # wrapper类与unsafe类也有自己的ClassTypeInfo（与普通类一样由定义该类的
        # 模块输出其定义、在__global__中初始化$parent），故返回它：这样"形参是
        # 某个wrapper类/unsafe类"与"实参是另一个非值类型（如string、数组）"这类
        # 不符才能在运行期判出（见.ai_changes/0.1/7一.4）
        return f"((void *)&{t.name}$$vtable)"
    if not type_is_fully_concrete(t):
        # 泛型参数等：类型未确定，不做检查
        return "NULL"
    composite_tag: Optional[str] = type_tag_c_name(t)
    if composite_tag is not None:
        return f"((void *)&{composite_tag})"
    tag_name: Optional[str] = _BASIC_TYPE_TAG_NAMES.get(t.name)
    return f"((void *)&{tag_name})" if tag_name is not None else "NULL"


def _type_tag_member_expression(t: TypeName) -> str:
    """获取成员类型数组中"指向类型t的类型信息"的C表达式。"""
    return f"({TYPE_INFO_BASE_T} *){runtime_type_tag_expression(t, None)}"


def _type_tag_member_array_text(name: str, suffix: str, members: list[TypeName]) -> str:
    """获取成员类型数组（静态数组）的C定义文本；无成员时返回空串。"""
    if len(members) == 0:
        return ""
    elements: str = ", ".join(map(_type_tag_member_expression, members))
    return f"static {TYPE_INFO_BASE_T} *{name}${suffix}[] = {{{elements}}};"


def _type_tag_member_array_ref(name: str, suffix: str, members: list[TypeName]) -> str:
    """获取成员类型数组的引用文本（无成员时为NULL）。"""
    return f"{name}${suffix}" if len(members) > 0 else "NULL"


def _type_tag_head_text(name: str, display_name: str, kind: str) -> str:
    """获取类型信息常量的公共前缀文本（$parent、$name、$kind三个字段）。

    $name承载类型的显示名称（source_name，源码形式的书写），供运行期报错使用
    （见.ai_changes/0.1/7二.6）；$parent在__global__中初始化。
    """
    return f"NULL, {c_string_literal(display_name)}, {TYPE_INFO_KIND_PREFIX}{kind}"


def _array_type_tag_text(t: "ArrayTypeName") -> str:
    """获取数组类型的类型信息常量的定义文本（每种类型一个全局单例）。"""
    name: str = type_tag_c_name(t)
    return f"const {_TYPE_TAG_STRUCT_NAMES[_TYPEDEF_CATEGORY_ARRAY]} {name} = {{\n" \
           f"\t{_type_tag_head_text(name, t.source_name, 'ARRAY')},\n" \
           f"\t{_type_tag_member_expression(t.element_type)}}};"


def _tuple_type_tag_text(t: "TupleTypeName") -> str:
    """获取元组类型的类型信息常量的定义文本（每种类型一个全局单例）。"""
    name: str = type_tag_c_name(t)
    symbol_table: "SymbolTable" = _type_tag_symbol_table(t)
    array_text: str = _type_tag_member_array_text(name, "members", t.types)
    return "\n".join(filter(lambda x: x != "", [
        array_text,
        f"const {_TYPE_TAG_STRUCT_NAMES[_TYPEDEF_CATEGORY_TUPLE]} {name} = {{",
        f"\t{_type_tag_head_text(name, t.source_name, 'TUPLE')},",
        f"\t{t.types.__len__()}, {_type_tag_member_array_ref(name, 'members', t.types)}}};",
    ]))


def _function_type_tag_text(t: "FunctionTypeName") -> str:
    """获取函数类型的类型信息常量的定义文本（每种类型一个全局单例）。"""
    name: str = type_tag_c_name(t)
    symbol_table: "SymbolTable" = _type_tag_symbol_table(t)
    args_text: str = _type_tag_member_array_text(name, "args", t.args)
    returns_text: str = _type_tag_member_array_text(name, "returns", t.returns)
    return "\n".join(filter(lambda x: x != "", [
        args_text,
        returns_text,
        f"const {_TYPE_TAG_STRUCT_NAMES[_TYPEDEF_CATEGORY_FUNC_SYNC]} {name} = {{",
        f"\t{_type_tag_head_text(name, t.source_name, 'FUNCTION')},",
        f"\t{t.args.__len__()}, {_type_tag_member_array_ref(name, 'args', t.args)},",
        f"\t{t.returns.__len__()}, {_type_tag_member_array_ref(name, 'returns', t.returns)}}};",
    ]))


def _type_tag_symbol_table(t: TypeName) -> "SymbolTable":
    """获取类型的成员类型在生成类型信息时所用的符号表。

    复合类型的成员可能是类：类的类型信息取其ClassTypeInfo（$$vtable），
    与符号表内容无关；此处只为满足runtime_type_tag_expression的接口。
    """
    return SymbolTable(t.src_info)


def c_string_literal(text: str) -> str:
    """把文本转换为C字符串字面量（转义反斜杠、双引号与控制字符）。"""
    escaped: list[str] = []
    for c in text:
        if c == "\\":
            escaped.append("\\\\")
        elif c == '"':
            escaped.append('\\"')
        elif c == "\n":
            escaped.append("\\n")
        elif ord(c) < 0x20 or ord(c) == 0x7F:
            # 泛型实例的C名可能含控制字符与$（$保留：它在C标识符中是合法字符）
            escaped.append("".join(map(lambda x: "\\%03o" % ord(x), c)))
        else:
            escaped.append(c)
    return '"' + "".join(escaped) + '"'


def source_file_literal(src_info: SourceInfo) -> str:
    """获取源文件路径的C字符串字面量（异常的"抛出位置"用，见.ai_changes/0.1/216二.6）。

    异常的$file要指向**静态C字符串**：每处写入（ThrowStmt的抛出点、空接收者检查的
    上报点）都用同一个字面量，因此每次抛出都不分配内存，异常的析构也不释放它
    （见runtime.h的该字段说明）。同一编译单元内相同的路径字面量由C编译器合并为
    一份，故文本上的重复不增大只读数据。路径中的反斜杠等由c_string_literal转义
    （Windows下SourceInfo里存的是绝对路径）。

    路径取SourceInfo里的源文件名（绝对路径），不做相对化——它就是报错时用户
    看到的位置文本，绝对路径与既有的编译期诊断（traceback的"at file ... line ...
    col ..."）口径一致。
    """
    return c_string_literal(src_info.path)


def function_arg_types_setting_text(target: str, arg_types: list[TypeName],
                                    symbol_table: "SymbolTable") -> list[str]:
    """获取填写函数值形参类型表（argTypes）的代码行（见.ai_changes/0.1/197一.3）。

    与argNames平行、等长：第i项是第i个形参的类型信息（见
    runtime_type_tag_expression），调用点据此对关键字实参做动态类型检查。
    整表在函数值构造时分配，由viola$lang$function$__del__释放（见runtime.c）。
    """
    count: int = len(arg_types)
    result: list[str] = [
        f"{target}->argTypes = (viola$lang$ptr$$array *)viola$malloc(sizeof(viola$lang$ptr$$array));",
        f"{target}->argTypes->$refCount = 1;",
        f"{target}->argTypes->$parent = NULL;",
        # 运行期类型信息（偏移16，见.ai_changes/0.1/216）：ptr[]（运行库自建的
        # 数组类型之一，常量定义在runtime.c）
        f"{target}->argTypes->$$vtable = (viola$lang$ptr)&viola$lang$ptr$$array$$tag;",
        f"{target}->argTypes->size = {count};",
        f"{target}->argTypes->data = (viola$lang$ptr *)viola$mallocArray("
        f"{count if count > 0 else 1}, sizeof(viola$lang$ptr));",
    ]
    for i, t in enumerate(arg_types):
        result.append(f"{target}->argTypes->data[{i}] = "
                      f"(viola$lang$ptr){runtime_type_tag_expression(t, symbol_table)};")
    return result


def type_is_fully_concrete(t: TypeName) -> bool:
    """判断类型是否完全实例化（见_type_is_fully_concrete）。

    供语句生成使用：类型含泛型参数时"是否对象"的判定与释放文本都要推迟到
    实例化之后（见.ai_changes/0.1/195）。
    """
    return _type_is_fully_concrete(t)


def _type_is_fully_concrete(t: TypeName) -> bool:
    """判断类型是否完全实例化（不含泛型参数、空数组或数组方法类占位类型）。

    `DeferredTypeName`（接收者为类型参数的调用结果，见.ai_changes/0.1/223二.1）不算：
    它的真实类型要等实例化后才确定，一切按类型判定的检查与代码生成都必须跳过
    （这是二.7"只在推迟机制的占位类型上规避"的落点——不改变None在
    type_is_fully_concrete下的行为）。注意None仍返回True（与本函数历史口径一致），
    调用点取None时自行判空。
    """
    if isinstance(t, (GenericArgument, DeferredTypeName)):
        return False
    if isinstance(t, ArrayTypeName):
        return not isinstance(t, EmptyArrayTypeName) and _type_is_fully_concrete(t.element_type)
    if isinstance(t, FunctionTypeName):
        return all(_type_is_fully_concrete(x) for x in t.args + t.returns)
    if isinstance(t, TupleTypeName):
        return all(_type_is_fully_concrete(x) for x in t.types)
    if isinstance(t, ClassName):
        # 伪实例（类型实参仍含泛型参数，如Box::<T>）不算完全实例化：它不产生
        # C定义，其C名可能与另一个具体实例重名，故不得进入生成的代码
        # （见.ai_changes/0.1/197二.8）
        return not t.is_generic and not t.is_generic_pseudo_instance \
            and not getattr(t, "_is_array_method_cls", False)
    if isinstance(t, BaseTypeName) and t.name == "viola$lang$empty":
        # 空数组字面量的占位元素类型
        return False
    return True


def type_is_fully_concrete_deep(t: TypeName) -> bool:
    """判断类型是否完全实例化（**递归**判据，见_type_is_fully_concrete_deep）。

    供"该类型是否有C定义/析构函数"的判定使用：伪实例（Box::<T>）、实参含
    伪实例的实例（Box::<Box::<T>>）与"未展开的泛型实例壳"（自嵌套泛型族的
    更深层实例）都不产生C定义（见.ai_changes/0.1/240五/D1）。
    """
    return _type_is_fully_concrete_deep(t)


def type_args_are_fully_concrete(t: tuple[TypeName, ...]) -> bool:
    """判断实例的类型实参是否全部完全实例化（**递归**判据，见_type_is_fully_concrete_deep）。

    实例的类型实参可以本身是别的实例（Box::<Box::<T>>）：只按"直接实参里有没有
    GenericArgument"判定会把实参本身是**伪实例**（Box::<T>）的实例误当作具体实例
    （见_type_is_fully_concrete_deep）。实例化请求的登记与生成的枚举都用它过滤
    （见SymbolTable.get_generic_cls_instance、GenericTable.get_all_to_instantiate_symbols）。
    """
    return all(_type_is_fully_concrete_deep(x) for x in t)


def type_contains_template_placeholder(t: Optional[TypeName]) -> bool:
    """判断类型是否含有**模板期占位**（278轮泛型特化的推迟判据）。

    与_type_is_fully_concrete_*族的差别：**空数组占位不算**——空数组字面量的
    元素类型由目标形参在调用点就地给出（没有实例化参与），按它推迟重载解析
    会把`f(x, [])`这类普通调用也推迟（普通函数没有实例化步骤，推迟的调用
    永远不会重解析；实测os.walk的walkIterate调用因此被误推迟，双目标解包在
    模板上取不到declared_return_types而报"Too many variables for unpacking"）。
    判据：裸泛型参数、待定类型（接收者待定的调用结果，见223二.1）、未推断的
    auto（276轮）、伪实例（Box::<T>，240五/D1）、未展开的泛型实例壳与数组方法
    类占位，以及上述各类嵌在数组/元组/函数类型/泛型实例的类型实参里的情形。
    """
    if t is None:
        return False
    if isinstance(t, (GenericArgument, DeferredTypeName, AutoTypeName)):
        return True
    if isinstance(t, EmptyArrayTypeName):
        return False
    if isinstance(t, ArrayTypeName):
        return type_contains_template_placeholder(t.element_type)
    if isinstance(t, FunctionTypeName):
        return any(type_contains_template_placeholder(x) for x in t.args + t.returns)
    if isinstance(t, TupleTypeName):
        return any(type_contains_template_placeholder(x) for x in t.types)
    if isinstance(t, ClassName):
        if t.is_generic or t.is_generic_pseudo_instance \
                or getattr(t, "_is_array_method_cls", False) \
                or getattr(t, "is_unexpanded_shell", False):
            return True
        for arg in tuple(t._generic_actual_args or ()):
            if type_contains_template_placeholder(arg):
                return True
    return False


def _type_is_fully_concrete_deep(t: TypeName) -> bool:
    """_type_is_fully_concrete的**递归**版本：类实例的类型实参也要递归判定。

    _type_is_fully_concrete对类分支只看它自身是不是泛型/伪实例/数组方法类占位，
    不递归其实参：`Box::<Box::<T>>`的直接实参是伪实例`Box::<T>`（ClassName而非
    GenericArgument），于是被误判为完全实例化。伪实例不产生C定义、其成员与
    方法体里的T无从替换：被当作具体实例生成会以
    "Method not found: Box::<Box::<T>>.__new__(Box::<Box::<T>>)"失败（见开发
    疑问记录240五/D1），登记为实例化请求还会让它经请求通道进入生成列表。
    元组/数组/函数类型（它们是ClassName的子类）同样递归其成员/元素类型：
    `(Box::<Box::<T>>)`这类元组只由方法签名侧面产生，不能因浅判定而登记出
    引用不存在C定义的产物（见register_tuple_type、runtime_type_tag_expression）。
    类分支里"未展开的泛型实例壳"（Box::<Box::<int32>>这类更深层实例，见
    get_cls_instance）也判为未完全实例化：壳的实参虽全具体，但它永不展开、
    没有C定义，见该分支的注释。
    """
    # 下面的分支是"浅判据 AND 递归判据"的**单趟**合并（不再先调用
    # _type_is_fully_concrete）：浅判据对数组/函数/元组会把自己的元素/成员再
    # 递归判一遍，配合本函数的递归就是每层把后缀重走一次，深度N的类型整体
    # O(N²)。深度60的嵌套数组原先编译约23s、深度120约118s（见.ai_changes/0.1/
    # 247五·2）；合并后每层只走一次，同时保持与"浅判据 AND 递归判据"逐例等价
    # （分支顺序与原浅判据一致：类/元组/数组/函数类型互为子类，顺序不可换）。
    if isinstance(t, (GenericArgument, DeferredTypeName)):
        return False
    if isinstance(t, AutoTypeName):
        # 未推断的auto（闭包auto返回槽在函数体完成前的签名占位，见开发疑问
        # 记录81）：不注册、不报错——回填后以具体类型重建并注册；代理属性
        # （is_generic等）在未推断时报"Can not infer type."，这里先于它们
        # 拦下，避免构建期的签名对象触发代理报错
        return False
    if isinstance(t, ArrayTypeName):
        return not isinstance(t, EmptyArrayTypeName) \
            and _type_is_fully_concrete_deep(t.element_type)
    if isinstance(t, FunctionTypeName):
        return all(_type_is_fully_concrete_deep(x) for x in t.args + t.returns)
    if isinstance(t, TupleTypeName):
        return all(_type_is_fully_concrete_deep(x) for x in t.types)
    if isinstance(t, ClassName):
        if t.is_generic or t.is_generic_pseudo_instance \
                or getattr(t, "_is_array_method_cls", False):
            return False
        # "未展开的泛型实例壳"（自嵌套泛型族的更深层，见get_cls_instance）：实参
        # 虽全为具体类型，但壳永不展开、不产生C定义（无结构体、无$$vtable）。
        # 以壳为形参/返回/成员/元素类型的函数类型、元组、数组同样不能登记，其
        # 类型信息常量会引用不存在的Box__N$$vtable（实测第二次编译时
        # viola$lang$function$S$Box__4$$R$$$_E$$tag 引用Box__4$$vtable，C编译
        # 报"use of undeclared identifier"，见.ai_changes/0.1/240五/D1）。
        if getattr(t, "is_unexpanded_shell", False):
            return False
        return all(_type_is_fully_concrete_deep(a)
                   for a in getattr(t, "_generic_actual_args", ()))
    if isinstance(t, BaseTypeName) and t.name == "viola$lang$empty":
        # 空数组字面量的占位元素类型（原浅判据的最后一条，合并时不能漏）
        return False
    return True


def register_tuple_type(t: "TupleTypeName") -> None:
    """注册元组类型，使编译器在模块头文件中生成其结构体定义。

    含未实例化类型（泛型参数或泛型类）的占位元组不注册：
    实例化后会以具体类型重新创建并注册。
    判据是**递归**的（见_type_is_fully_concrete_deep）：元素本身是"实参含伪
    实例"的实例（如Box::<Box::<T>>）时，该实例不产生C定义，元组的结构体/
    $__del__/类型信息同样不能登记，否则生成的C引用不存在的析构函数与$$vtable
    （见.ai_changes/0.1/240五/D1）。
    """
    if not all(_type_is_fully_concrete_deep(e) for e in t.types):
        # 含未实例化类型的占位元组不注册
        return
    with _TYPE_DEF_REGISTRY_LOCK:
        _TUPLE_TYPE_DEFS[t.name] = t
    # 登记项记在登记它的模块名下：该模块被跳过时要据其注册记录恢复本登记
    _record_type_registration(_TYPEDEF_CATEGORY_TUPLE, t.name)
    _record_predefined_type_def(_TYPEDEF_CATEGORY_TUPLE, t.name, t)


def register_function_type(t: "FunctionTypeName") -> None:
    """注册函数类型，使编译器在模块头文件中生成其函数指针typedef。

    含未实例化类型（泛型参数、泛型类或元素为泛型参数的数组）的占位函数类型不注册。
    判据是**递归**的（见_type_is_fully_concrete_deep）：形参/返回类型是"实参
    含伪实例"的实例（如Box::<Box::<T>>）时，函数指针typedef与类型信息常量同样
    不能登记，否则生成的C引用不存在的$$vtable（见.ai_changes/0.1/240五/D1）。
    """
    if not all(_type_is_fully_concrete_deep(e) for e in t.args + t.returns):
        # 含未实例化类型的占位函数类型不注册
        return
    with _TYPE_DEF_REGISTRY_LOCK:
        _FUNCTION_TYPE_DEFS[t.name] = t
    # 登记项记在登记它的模块名下（见_record_type_registration）
    _record_type_registration(
        _TYPEDEF_CATEGORY_FUNC_ASYNC if t._IS_ASYNC else _TYPEDEF_CATEGORY_FUNC_SYNC, t.name)
    _record_predefined_type_def(
        _TYPEDEF_CATEGORY_FUNC_ASYNC if t._IS_ASYNC else _TYPEDEF_CATEGORY_FUNC_SYNC, t.name, t)


def register_array_type(t: "ArrayTypeName") -> None:
    """注册数组类型，使编译器生成其结构体定义与方法实现。

    含未实例化类型的占位数组不注册（与元组、函数类型一致，见register_tuple_type、
    register_function_type）：泛型函数或泛型类模板里的T[]、T[][]等类型不是具体
    类型，其结构体与方法实现都无法渲染（元素为其自身的数组还要取元素的析构
    函数名，那时还没有）。实例化后会以具体元素类型重新创建并注册。原先只判
    "元素直接是泛型参数"，T[][]这类元素本身是占位数组的类型仍会注册，进而在
    生成数组方法的实现（__del__的释放循环要取元素的析构函数名）时报"Array type
    T$$array is not fully instantiated"（见.ai_changes/0.1/202二.6(a)）。
    判据是**递归**的（见_type_is_fully_concrete_deep）：元素本身是"实参含伪
    实例"的实例（如Box::<Box::<T>>）时同样不注册（见.ai_changes/0.1/240五/D1）。
    """
    if isinstance(t, EmptyArrayTypeName):
        # 空数组字面量的元素类型由调用上下文推断，不注册
        return
    if not _type_is_fully_concrete_deep(t):
        # 含未实例化类型（泛型参数等）的占位数组在实例化后以具体元素类型重新注册
        return
    with _TYPE_DEF_REGISTRY_LOCK:
        _ARRAY_TYPE_DEFS[t.c_alloc_name] = t
    # 登记项记在登记它的模块名下（见_record_type_registration）
    _record_type_registration(_TYPEDEF_CATEGORY_ARRAY, t.c_alloc_name)
    _record_predefined_type_def(_TYPEDEF_CATEGORY_ARRAY, t.c_alloc_name, t)


# 运行库已给出typedef的类名（函数指针的不透明类型，见runtime.h）：
# 这些类型不生成`typedef struct X X;`（见class_forward_decl_text）
_RUNTIME_TYPEDEF_CLASS_NAMES: frozenset[str] = frozenset({FUNCTION_SYNC_PTR_T, FUNCTION_ASYNC_PTR_T})


def class_forward_guard_name(class_c_name: str) -> str:
    """获取类类型前置声明的include guard宏名。"""
    return "_VIOLA_FWD_T_" + class_c_name


def class_struct_guard_name(class_c_name: str) -> str:
    """获取类类型结构体定义的include guard宏名。"""
    return "_VIOLA_CLASS_T_" + class_c_name


def class_forward_decl_text(class_c_name: str) -> list[str]:
    """获取类类型的前置声明文本（`typedef struct X X;`）。

    C99不允许在同一作用域内重复typedef（clang在-std=gnu99下报
    -Wtypedef-redefinition），而同一个类类型会在运行库头文件、各模块头文件与
    __main__.c中反复前置声明，故每处typedef都要带include guard
    （见.ai_changes/0.1/197一.7）。守卫的取用见class_type_def_guard_prefix。
    """
    if class_c_name in _RUNTIME_TYPEDEF_CLASS_NAMES:
        # SyncPtr/AsyncPtr在运行库中是不透明的函数指针typedef
        # （`typedef void (*viola$lang$function$SyncPtr)(void);`，见runtime.h），
        # 而`import viola.lang.function;`会读到其wrapper class声明并为之生成
        # `typedef struct X X;`，与运行库的typedef冲突：只要导入该模块，clang就报
        # "typedef redefinition with different types"。运行库头文件由编译命令
        # 的-include强制包含，此处不再前置声明，直接使用运行库的typedef
        # （见.ai_changes/0.1/204五）。
        return []
    guard: str = class_forward_guard_name(class_c_name)
    return [
        f"#ifndef {guard}",
        f"#define {guard}",
        f"typedef struct {class_c_name} {class_c_name};",
        "#endif"
    ]


def class_type_def_guard_prefix(class_c_name: str) -> list[str]:
    """获取类结构体定义前的前置声明与守卫文本（其后紧跟结构体定义）。

    前置声明与结构体定义分开：前置声明给出`typedef struct X X;`，结构体定义只写
    `struct X { ... };`（不再typedef）。这样两处都只typedef一次，且当前置声明
    先出现于本编译单元时结构体定义仍会输出——若两处共用一个宏，先出现的前置
    声明会把后面的结构体定义整段屏蔽掉，引用该类型的代码报"incomplete
    definition"（见.ai_changes/0.1/197一.7）。

    同时在此处定义_FWD_守卫：其后出现的前置声明被跳过。
    """
    fwd_guard: str = class_forward_guard_name(class_c_name)
    struct_guard: str = class_struct_guard_name(class_c_name)
    return [
        f"#ifndef {fwd_guard}",
        f"#define {fwd_guard}",
        f"typedef struct {class_c_name} {class_c_name};",
        "#endif",
        f"#ifndef {struct_guard}",
        f"#define {struct_guard}",
        f"struct {class_c_name} {{",
    ]


def class_type_def_suffix() -> list[str]:
    """获取类结构体定义的收尾文本（与class_type_def_guard_prefix配对）。"""
    return ["};", "#endif"]


def _collect_class_names(t: TypeName, result: set[str]) -> None:
    """递归收集类型中引用的类类型C名称（用于生成头文件前置声明）。"""
    if isinstance(t, ArrayTypeName):
        # 数组类型的结构体定义自带include guard，无需前置声明
        _collect_class_names(t.element_type, result)
    elif isinstance(t, TupleTypeName):
        # 元组同理（元组的C名称不是类的名称，其结构体定义也随type_def_texts
        # 输出到每份头文件中）：若在此为元组名生成`typedef struct X X;`，它会与
        # 元组自己的匿名结构体typedef冲突——C99禁止同一作用域内重复typedef不同的
        # 类型，clang报"typedef redefinition"，且保留先出现的（不完整的）typedef，
        # 于是使用元组成员的代码报"incomplete definition"（见.ai_changes/0.1/7二.10）
        for e in t.types:
            _collect_class_names(e, result)
    elif isinstance(t, ClassName):
        if t.name.startswith(TUPLE_T + "$"):
            # 名字是元组C名的哑ClassName（如_get_tuple_del_method原先按元组C名
            # 构造的"方法所在类"）同样不能前置声明：元组的结构体定义是**匿名**
            # 结构体的typedef（见c_typedef_text），而前置声明写的是
            # `typedef struct X X;`（具名tag），两者在C里是不同的类型，同一作用
            # 域内出现即"typedef redefinition"，且clang保留先出现的（不完整的）
            # typedef，用该元组作成员的类型随之报"incomplete definition"
            # （见.ai_changes/0.1/7二.10）。按名字判据而非isinstance：这类哑ClassName
            # 与真正的元组类型同用一个C名，行为必须一致
            return
        result.add(t.name)
    elif isinstance(t, FunctionTypeName):
        for e in t.args + t.returns:
            _collect_class_names(e, result)


def _collect_class_types(t: TypeName, result: list["ClassName"]) -> None:
    """递归收集类型中引用的类类型对象（与_collect_class_names同构，保留对象）。

    泛型实参的登记需要类类型对象本身（按名登记会丢掉对象身份，见
    SymbolTable._register_instance_type_classes）：复合类型（数组/元组/函数值）
    中的类类型同样要计入，因为实例化后的签名为它们生成的C声明也出现在定义模块。
    """
    if isinstance(t, ArrayTypeName):
        _collect_class_types(t.element_type, result)
    elif isinstance(t, TupleTypeName):
        for e in t.types:
            _collect_class_types(e, result)
    elif isinstance(t, ClassName):
        result.append(t)
    elif isinstance(t, FunctionTypeName):
        for e in t.args + t.returns:
            _collect_class_types(e, result)


# 类型定义在头文件中的类别优先级（仅用于同层排序）：
# 数组 -> 同步函数指针 -> 元组 -> 异步函数指针
_TYPEDEF_CATEGORY_ARRAY: int = 0
_TYPEDEF_CATEGORY_FUNC_SYNC: int = 1
_TYPEDEF_CATEGORY_TUPLE: int = 2
_TYPEDEF_CATEGORY_FUNC_ASYNC: int = 3

# 导入期登记的复合类型定义（见.ai_changes/0.1/205）：类别（_TYPEDEF_CATEGORY_*）
# -> {C类型名: 类型对象}。
#
# Python导入时构造的类型对象（native方法的形参与返回值、运行库属性等，如
# StringTypeName.unicode的返回值uint16[]、FunctionTypeClsName.argTypes的ptr[]）
# 在进程内只构造一次。两趟编译的第二趟开始前会清空三个类型定义注册表
# （见reset_generic_registries），而第二趟不会重新构造这些对象——只有源码中
# 出现的类型（变量声明、字面量、形参/返回值声明等）才会构造出新的类型对象
# ——于是"只以临时量形式出现"的类型在第二趟里丢失了结构体定义与方法实现：
# uint16[]的__getitem__/__del__因而不生成，要到C编译期才报"call to undeclared
# function"（最小复现见scratch_projects/v5_uchain7）。故这些对象在登记时另存
# 一份，重置时据此恢复回注册表。
# 只记"编译尚未开始"时的登记：编译开始后（generic_indexes_loaded为真）登记的
# 类型由本次编译产生，第二趟会重新构造它们；把第一趟的对象（C名里可能已带上
# 临时序号，见reset_generic_registries）带到第二趟反而是错的。
_PREDEFINED_TYPE_DEFS: dict[int, dict[str, TypeName]] = {
    _TYPEDEF_CATEGORY_ARRAY: {},
    _TYPEDEF_CATEGORY_TUPLE: {},
    _TYPEDEF_CATEGORY_FUNC_SYNC: {},
    _TYPEDEF_CATEGORY_FUNC_ASYNC: {},
}


def _record_predefined_type_def(category: int, name: str, t: TypeName) -> None:
    """记下编译开始前（导入期）登记的复合类型，供第二趟重置后恢复。

    判据是"编译是否已经开始"（_COMPILATION_STARTED，由begin_module_registration
    首次置位）而**不是**generic_indexes_loaded()：序号表要等全部模块登记完毕才
    可用，故两趟编译的第一趟里该判据同样为假，按它记录就会把第一趟编译产生的
    类型（其C名里带着第一趟分配的泛型实例序号，如`...$Tuple$Box__0...`）也记成
    "导入期类型"；第二趟重置后恢复它们会引用第二趟并未生成的实例（如
    `Box__0$$vtable`未声明），生成的C无法编译（见.ai_changes/0.1/205）。
    导入期的登记发生在任何模块开始编译之前（符号表初始化对运行库接口的绑定），
    而第一趟的登记要么在第二趟重新发生，要么由模块注册记录重放（见200二.7），
    都不需要在这里留存。

    :param category: 类型定义类别（_TYPEDEF_CATEGORY_*）。
    :param name: 注册表键（类型的C名）。
    :param t: 类型对象。
    """
    if _COMPILATION_STARTED:
        # 编译已开始（第一趟或第二趟）：本次登记由本次编译产生，第二趟自会重新登记
        # 或由模块注册记录重放（见.ai_changes/0.1/200二.7），不留作"导入期类型"
        return
    with _TYPE_DEF_REGISTRY_LOCK:
        _PREDEFINED_TYPE_DEFS[category][name] = t

# 复合类型的类型信息结构体的C名（见runtime.h"类型信息（TypeInfo）与类型标签"）
_TYPE_TAG_STRUCT_NAMES: dict[int, str] = {
    _TYPEDEF_CATEGORY_ARRAY: "viola$lang$type$ArrayTypeInfo",
    _TYPEDEF_CATEGORY_TUPLE: "viola$lang$type$TupleTypeInfo",
    _TYPEDEF_CATEGORY_FUNC_SYNC: "viola$lang$type$FunctionTypeInfo",
    _TYPEDEF_CATEGORY_FUNC_ASYNC: "viola$lang$type$FunctionTypeInfo",
}

_TYPE_DEF_ORDER_LOGGER: Logger = Logger("Type Def Order")

# 运行库自建的数组类型（注册表键即其C名，见ArrayTypeName.c_alloc_name）：
# 它们的结构体（runtime.h/lang/string.h）、类型信息常量（runtime.c）与全部
# 创建点都在运行库内部，故编译器不为它们生成类型信息常量的定义，只输出extern
# 声明（见type_tag_impl_texts与.ai_changes/0.1/216）。名字须与运行库中的定义一致
# （viola$lang$<元素名>$$array$$tag）。
_TYPE_TAG_RUNTIME_ARRAY_NAMES: frozenset[str] = frozenset({
    "viola$lang$string$$array",
    "viola$lang$ptr$$array",
    "viola$lang$uint8$$array",
    "viola$lang$uint16$$array",
})


def _referenced_type_def_names(t: TypeName) -> set[str]:
    """获取类型t的C声明所直接引用的其他类型定义名。

    类类型的结构体由各模块头文件提供（调用方已按type_def_class_names()生成
    前置声明），同步函数类型的C表示为Function结构体指针，二者都不属于本文件
    的类型定义注册表，因此返回空集。
    """
    if isinstance(t, ArrayTypeName):
        # 元素的C声明形如"<元素名>$$array *"，元素为数组时引用其typedef
        return {t.c_alloc_name}
    if isinstance(t, TupleTypeName):
        return {t.name}
    if isinstance(t, AsyncFuncTypeName):
        return {t.name}
    return set()


def _type_def_dependencies(category: int, name: str) -> set[str]:
    """获取某个已注册类型定义所直接引用的其他类型定义名。"""
    result: set[str] = set()
    if category == _TYPEDEF_CATEGORY_ARRAY:
        # 数组结构体的元素字段形如"<元素类型> data;"
        return _referenced_type_def_names(_ARRAY_TYPE_DEFS[name].element_type)
    if category == _TYPEDEF_CATEGORY_TUPLE:
        for e in _TUPLE_TYPE_DEFS[name].types:
            result |= _referenced_type_def_names(e)
        return result
    func: FunctionTypeName = _FUNCTION_TYPE_DEFS[name]
    if category == _TYPEDEF_CATEGORY_FUNC_SYNC:
        # 同步函数指针的参数与返回类型直接出现在其typedef中
        for e in func.args + func.returns:
            result |= _referenced_type_def_names(e)
        return result
    # 异步函数指针的参数为参数元组与返回元组
    return {TupleTypeName.c_name_of(func.args), TupleTypeName.c_name_of(func.returns)}


def ordered_type_def_keys() -> list[tuple[int, str]]:
    """按“先定义后引用”的确定性顺序获取全部类型定义（类别序号, 名称）。

    各注册表的插入顺序取决于并行编译的线程交错（见.ai_changes/0.1/117），直接
    遍历会使生成的头文件随线程调度而变。这里对类型定义做拓扑排序：被引用的
    定义先于引用者输出；同层按类别优先级（数组 -> 同步函数指针 -> 元组 ->
    异步函数指针）再按名称排序，因而输出与线程调度无关。
    """
    # 在锁内取注册表快照：其他编译线程可能正在登记新类型，直接遍历会抛
    # "dictionary changed size during iteration"（见_TYPE_DEF_REGISTRY_LOCK）
    with _TYPE_DEF_REGISTRY_LOCK:
        function_defs: dict[str, FunctionTypeName] = dict(_FUNCTION_TYPE_DEFS)
        tuple_defs: dict[str, TupleTypeName] = dict(_TUPLE_TYPE_DEFS)
        array_defs: dict[str, ArrayTypeName] = dict(_ARRAY_TYPE_DEFS)
    keys: set[tuple[int, str]] = set()
    for name, t in function_defs.items():
        keys.add((_TYPEDEF_CATEGORY_FUNC_ASYNC if t._IS_ASYNC else _TYPEDEF_CATEGORY_FUNC_SYNC, name))
    keys |= {(_TYPEDEF_CATEGORY_TUPLE, name) for name in tuple_defs}
    keys |= {(_TYPEDEF_CATEGORY_ARRAY, name) for name in array_defs}
    # 类型定义的名称在各类别间前缀不同，不会重复；仍以（类别, 名称）为键以确保唯一
    name_to_key: dict[str, tuple[int, str]] = {key[1]: key for key in keys}
    deps: dict[tuple[int, str], set[tuple[int, str]]] = {}
    for key in keys:
        # 引用自身（如异步函数指针的参数元组为其自身）不构成依赖
        deps[key] = {name_to_key[n] for n in _type_def_dependencies(*key)
                     if n in name_to_key} - {key}
    dependents: dict[tuple[int, str], set[tuple[int, str]]] = {k: set() for k in keys}
    for key, key_deps in deps.items():
        for d in key_deps:
            dependents[d].add(key)
    remaining: dict[tuple[int, str], int] = {k: len(deps[k]) for k in keys}
    # 就绪队列按（类别, 名称）排序，使同层输出确定
    ready: list[tuple[int, str]] = [k for k in keys if remaining[k] == 0]
    heapq.heapify(ready)
    pushed: set[tuple[int, str]] = set(ready)
    result: list[tuple[int, str]] = []
    while len(ready) > 0:
        key = heapq.heappop(ready)
        result.append(key)
        for nxt in sorted(dependents[key]):
            remaining[nxt] -= 1
            if remaining[nxt] == 0 and nxt not in pushed:
                pushed.add(nxt)
                heapq.heappush(ready, nxt)
    if len(result) < len(keys):
        # 互为前提的类型定义在C层无法表示（如函数类型以自身为参数）。此时
        # 按（类别, 名称）追加剩余项，保证输出仍然确定，便于复现问题。
        rest: list[tuple[int, str]] = sorted(keys - set(result))
        _TYPE_DEF_ORDER_LOGGER.warning(
            f"Circular reference among type definitions, emitting {len(rest)} item(s) "
            f"in name order: {', '.join(map(lambda k: k[1], rest))[:200]}"
        )
        result.extend(rest)
    return result


def type_def_class_names() -> set[str]:
    """获取全局注册的类型定义（元组/函数指针/数组）所引用的类类型C名称。

    每个模块的头文件都会输出这些类型定义（带include guard），
    它们可能引用其他模块定义的类，因此需要在每个头文件中
    生成这些类的前置声明（typedef struct X X;）。
    """
    result: set[str] = set()
    # 在锁内取快照：其他编译线程可能正在登记新类型（见_TYPE_DEF_REGISTRY_LOCK）
    with _TYPE_DEF_REGISTRY_LOCK:
        tuple_defs: list[TupleTypeName] = list(_TUPLE_TYPE_DEFS.values())
        function_defs: list[FunctionTypeName] = list(_FUNCTION_TYPE_DEFS.values())
        array_defs: list[ArrayTypeName] = list(_ARRAY_TYPE_DEFS.values())
        # "未展开的泛型实例壳"：不生成结构体定义，但可能被别的类作为成员类型/
        # 签名类型引用（如`public Box::<Box::<T>> inner;`），同元组/函数/数组
        # 一样只需前置声明（见_UNEXPANDED_SHELL_NAMES）
        result.update(_UNEXPANDED_SHELL_NAMES)
    for t in tuple_defs:
        for e in t.types:
            _collect_class_names(e, result)
    for t in function_defs:
        for e in t.args + t.returns:
            _collect_class_names(e, result)
    for arr_type in array_defs:
        _collect_class_names(arr_type.element_type, result)
    return result


class ArrayMethodDesc:
    """内置数组类型的一个方法的描述（方法注册、同步声明、同步实现与$async包装
    的唯一来源，见.ai_changes/0.1/148、153）。

    args/rets的元素为二元组(TypeName对象, 形参/返回值名)：
    - TypeName对象：既用于构造方法的FunctionTypeName（供调用解析），
      也用于生成C文本（c_calling_name）与异步实参/返回元组的成员类型名
      （TypeName.name，见expression.py的CallOp._async_arg_types/_async_ret_types）。
    表中只引用已存在的TypeName对象（SIZE_T、SliceTypeName、INT64、元素类型与
    数组类型自身），不构造新的类型对象，故在输出阶段求值也不会注册新类型、
    影响已生成的类型定义顺序（见.ai_changes/0.1/117）。

    body为同步实现的C语句模板（不含函数首行与结尾的"}"）；与元素类型相关的
    文本写作占位符，由SymbolTable._array_method_body_text替换（表因此同时是同步
    声明的来源：声明与实现的首行由同一个_array_sync_signature_text生成）。
    新增方法时只需在此表添加一项。
    """

    def __init__(self, suffix: str, args: Optional[list[tuple[TypeName, str]]] = None,
                 rets: Optional[list[tuple[TypeName, str]]] = None,
                 body: Optional[list[str]] = None,
                 modifier: Modifier = Modifier.PUBLIC) -> None:
        self.suffix: str = suffix
        self.args: list[tuple[TypeName, str]] = args if args is not None else []
        self.rets: list[tuple[TypeName, str]] = rets if rets is not None else []
        self.body: list[str] = body if body is not None else []
        self.modifier: Modifier = modifier

    @property
    def name(self) -> str:
        """获取方法名（不含重载序号，如__getitem__；序号在suffix中）。"""
        return self.suffix.split("$_")[0]


def _array_slice_index_text(index_expr: str) -> str:
    """获取"第index_expr个命中下标"的C表达式（切片读与扩展切片赋值共用）。

    命中下标序列为 start、start+step、…（step为负时递减），第j个下标即
    start + j*|step|（正步长）或 start - j*|step|（负步长）。
    j*stride不超过"命中区间的跨度"，而该跨度小于容器长度（见sliceCount的算法），
    故乘积与加减都不会回绕；结果是非负下标，直接转uint64。
    依赖的局部量（_array_slice_bounds_text给出）：start、stride、forward。
    :param index_expr: 下标序号（uint64变量名，通常为j）。
    :return: 下标的C表达式。
    """
    return (f"(viola$lang$uint64)(forward ? start + (viola$lang$int64)({index_expr} * stride) "
            f": start - (viola$lang$int64)({index_expr} * stride))")


def _array_slice_offset_text(index_var: str) -> str:
    """获取"下标相对start沿步长方向的偏移量"的C定义（扩展切片赋值用）。

    正步长取 index - start、负步长取 start - index，命中下标恰为偏移量为
    |step|整数倍且落在[0, sliceCount*|step|)内的下标（见_array_slice_target_expr）。
    :param index_var: 下标变量名（uint64，通常为i）。
    :return: 定义局部量offset的C语句。
    """
    return (f"viola$lang$int64 offset = forward ? (viola$lang$int64){index_var} - start "
            f": start - (viola$lang$int64){index_var};")


def _array_slice_target_expr() -> str:
    """获取"当前offset是否被扩展切片赋值命中"的C表达式。

    命中判据：offset >= 0 且 offset < sliceCount*stride 且 offset能被stride整除。
    stride在此路径上恒大于0（步长为0已在前面上报并返回），故取模安全；
    sliceCount为0时（如a[3:1:2] = []）无任何命中下标。
    :return: 判据的C表达式。
    """
    return ("offset >= 0 && (viola$lang$uint64)offset < sliceCount * stride "
            "&& (viola$lang$uint64)offset % stride == 0")


def _array_method_descs(arr_type: "ArrayTypeName") -> list[ArrayMethodDesc]:
    """获取内置数组类型的方法表（方法注册、同步声明、同步实现与$async包装的
    唯一来源，见.ai_changes/0.1/148、153）。

    接收者（_this）不在表中：它总是形参元组的第一个成员，类型即数组类型自身。
    方法的先后顺序即$this$_{重载序号}的序号来源：ArrayTypeName构造时按本表的
    顺序注册方法，故两者不会错配，不可随意调换本表的顺序。
    定义在模块级而非SymbolTable中：ArrayTypeName的构造（模块导入期间即会发生，
    如StringTypeName的data属性为uint16[]）要调用本表，此时SymbolTable尚未定义。
    """
    elem: TypeName = arr_type.raw_element_type
    return [
        ArrayMethodDesc(
            "__getitem__$_0", [(SIZE_T, "item")],
            [(elem, "element")],
            body=[
                # 形参类型保持SIZE_T：-1到SIZE_T的隐式转换被前端接受（实测），
                # 改形参类型会影响调用解析，故在实体开头按有符号数还原
                # （见.ai_changes/0.1/205）
                "@normalize_index_get@",
                "@check_index_get@",
                "\t*element = _this->data[idx];",
                # 取出的元素交给调用方的槽位持有：该槽位释放时会递减，
                # 故此处先计一次数（见.ai_changes/0.1/190）
                "@elem_retain@(*element);",
            ]),
        ArrayMethodDesc(
            "__getitem__$_1", [(SliceTypeName, "s")],
            [(arr_type, "subarray")],
            body=[
                # 边界按"是否写出"与步长取向归一化，并算出命中下标的个数
                # （负值从末尾计数、越界按边界截断），与字符串__getitem__(slice)
                # 同一套口径（见.ai_changes/0.1/205、206一.5、208）
                "@normalize_slice_bounds@",
                # 结果对象先分配：步长为0的上报路径上也要给出确定值（空切片），
                # 因为调用方的表达式求值可能有后续语句先于异常跳转执行
                # （越界下标检查同理给出确定的元素值，见.ai_changes/0.1/124）
                "\t@new_result@",
                "@check_slice_step_zero@",
                "\tnewResult->size = sliceCount;",
                "\tnewResult->data = sliceCount == 0 ? NULL : "
                "(@elem_assigning@)viola$mallocArray(sliceCount, @elem_size@);",
                # 以j < sliceCount约束写入个数，下标由_array_slice_index_text算出
                # （正步长递增、负步长递减）：步长极大时按 i += step 递推会回绕
                # （如step为2^64-1、start为2时回绕到1），仅靠i < stop会越界写
                # （与字符串__getitem__(slice)的循环同一形状，见.ai_changes/0.1/206一.5）
                "\tfor (viola$lang$uint64 j = 0; j < sliceCount; j++) { "
                "viola$lang$uint64 index = " + _array_slice_index_text("j") + "; "
                "newResult->data[j] = _this->data[index]; @elem_retain@(newResult->data[j]); }",
                "\t*subarray = newResult;",
            ]),
        ArrayMethodDesc(
            "concat$_0", [(arr_type, "other")],
            [(arr_type, "result")],
            body=[
                # 另一个数组形参同样按"null即空数组"归一（见.ai_changes/0.1/237
                # 五·D1）：改前`a.concat(空数组变量)`读到NULL的other->size而崩溃
                "\tother = other == NULL ? @empty_self@ : other;",
                "\t@new_result@",
                "\tnewResult->size = _this->size + other->size;",
                "\tnewResult->data = newResult->size == 0 ? NULL : "
                "(@elem_assigning@)viola$mallocArray(newResult->size, @elem_size@);",
                "\tfor (viola$lang$uint64 i = 0; i < _this->size; i++) "
                "{ newResult->data[i] = _this->data[i]; @elem_retain@(newResult->data[i]); }",
                "\tfor (viola$lang$uint64 i = 0; i < other->size; i++) "
                "{ newResult->data[_this->size + i] = other->data[i]; "
                "@elem_retain@(newResult->data[_this->size + i]); }",
                "\t*result = newResult;",
            ]),
        ArrayMethodDesc(
            "append$_0", [(elem, "newElement")],
            [(arr_type, "newArray")],
            body=[
                "\t@new_result@",
                "\tnewResult->size = _this->size + 1;",
                "\tnewResult->data = (@elem_assigning@)viola$mallocArray(newResult->size, @elem_size@);",
                "\tfor (viola$lang$uint64 i = 0; i < _this->size; i++) "
                "{ newResult->data[i] = _this->data[i]; @elem_retain@(newResult->data[i]); }",
                "\tnewResult->data[_this->size] = newElement;",
                "\t@elem_retain@(newElement);",
                "\t*newArray = newResult;",
            ]),
        ArrayMethodDesc(
            "insert$_0", [(INT64, "location"), (elem, "newElement")],
            [(arr_type, "newArray")],
            body=[
                # 负位置从末尾计数（Python的list.insert语义）：先按有符号数还原并
                # 加长度，再与正数一样截断到[0, 长度]。原先负数一律按0截断，
                # 与"负数从末尾计数"的既有负索引语义不统一（见.ai_changes/0.1/206一.4(a)）
                "\tviola$lang$int64 signedLoc = location < 0 "
                "? location + (viola$lang$int64)_this->size : location;",
                "\tif (signedLoc < 0) { signedLoc = 0; };",
                "\tviola$lang$uint64 loc = (viola$lang$uint64)signedLoc;",
                "\tloc = loc > _this->size ? _this->size : loc;",
                "\t@new_result@",
                "\tnewResult->size = _this->size + 1;",
                "\tnewResult->data = (@elem_assigning@)viola$mallocArray(newResult->size, @elem_size@);",
                "\tfor (viola$lang$uint64 i = 0; i < loc; i++) "
                "{ newResult->data[i] = _this->data[i]; @elem_retain@(newResult->data[i]); }",
                "\tnewResult->data[loc] = newElement;",
                "\t@elem_retain@(newElement);",
                "\tfor (viola$lang$uint64 i = loc; i < _this->size; i++) "
                "{ newResult->data[i + 1] = _this->data[i]; @elem_retain@(newResult->data[i + 1]); }",
                "\t*newArray = newResult;",
            ]),
        ArrayMethodDesc(
            "length$_0", [],
            [(SIZE_T, "result")],
            body=[
                "\t*result = _this->size;",
            ]),
        ArrayMethodDesc(
            "__setitem__$_0", [(SIZE_T, "index"), (elem, "newElement")],
            [(arr_type, "newArray")],
            # 下标归一化与越界检查置于分配之前，越界时不分配新数组
            body=[
                "@normalize_index_set@",
                "@check_index_set@",
                "\t@new_result@",
                "\tnewResult->size = _this->size;",
                "\tnewResult->data = newResult->size == 0 ? NULL : "
                "(@elem_assigning@)viola$mallocArray(newResult->size, @elem_size@);",
                # 下标处的旧元素随即被newElement取代，故该位置不计数（避免只增不减）。
                # idx为有符号（归一化后的下标），与循环变量比较时显式转uint64，
                # 避免-Wsign-compare（此时idx已非负，由越界检查保证）
                "\tfor (viola$lang$uint64 i = 0; i < _this->size; i++) "
                "{ newResult->data[i] = _this->data[i]; "
                "if (i != (viola$lang$uint64)idx) { @elem_retain@(newResult->data[i]); } }",
                "\tnewResult->data[idx] = newElement;",
                "\t@elem_retain@(newElement);",
                "\t*newArray = newResult;",
            ]),
        ArrayMethodDesc(
            "__setitem__$_1", [(SliceTypeName, "s"), (arr_type, "newSubarray")],
            [(arr_type, "newArray")],
            body=[
                # 新数组形参按"null即空数组"归一（见.ai_changes/0.1/237五·D1与
                # concat$_0的同一处理）：改前读到NULL的newSubarray->size而崩溃
                "\tnewSubarray = newSubarray == NULL ? @empty_self@ : newSubarray;",
                # 与__getitem__(slice)同一套归一化（下界/上界是否写出 + 步长取向）；
                # 步长为1的拼接路径上start > stop仍报sliceError（不改为静默，
                # 见.ai_changes/0.1/205；上报无条件，见@check_slice_range@）
                "@normalize_slice_bounds@",
                # 步长为0上报（无条件）：元素个数会除以0；本方法原先完全不看步长、
                # 静默按1处理（见.ai_changes/0.1/207五.11）
                "@check_slice_step_zero_set@",
                # 步长不为1：**扩展切片赋值**——按CPython口径逐位置替换（正负步长
                # 均可，负步长在.ai_changes/0.1/208起支持），要求新数组的个数与命中
                # 下标个数严格相等。原先本方法完全不看步长，一律按步长1的"拼接"
                # 处理，a[0:4:2] = [7,8]因而等价于a[0:4] = [7,8]（静默错值，且
                # 个数不等于目标下标个数时还会越界写，见.ai_changes/0.1/207五.11）。
                # 本分支置于范围检查之前：a[4:0:-1]与a[3:1:2]在CPython里都合法
                # （命中0个下标，要求给出空数组），报"范围反了"会误导
                "\tif (step != 1) {",
                "@check_slice_assign_size@",
                "\t\t@new_result@",
                "\t\tnewResult->size = _this->size;",
                "\t\tnewResult->data = newResult->size == 0 ? NULL : "
                "(@elem_assigning@)viola$mallocArray(newResult->size, @elem_size@);",
                # 逐个复制元素；被新数组覆盖的位置不计数（旧元素随即被取代，与
                # __setitem__$_0对被取代元素同一处理，避免只增不减）
                "\t\tfor (viola$lang$uint64 i = 0; i < _this->size; i++) {",
                "\t\t\t" + _array_slice_offset_text("i"),
                "\t\t\tnewResult->data[i] = _this->data[i];",
                "\t\t\tif (!(" + _array_slice_target_expr() + ")) "
                "{ @elem_retain@(newResult->data[i]); }",
                "\t\t}",
                "\t\tfor (viola$lang$uint64 j = 0; j < sliceCount; j++) {",
                "\t\t\tviola$lang$uint64 index = " + _array_slice_index_text("j") + ";",
                "\t\t\tnewResult->data[index] = newSubarray->data[j];",
                "\t\t\t@elem_retain@(newResult->data[index]);",
                "\t\t}",
                "\t\t*newArray = newResult;",
                "\t\treturn;",
                "\t}",
                "@check_slice_range@",
                "\t@new_result@",
                # 拼接路径：start/stop已归一化到[0, 长度]且start <= stop
                # （范围检查在上一行），故可安全转为无符号数
                "\tviola$lang$uint64 headCount = (viola$lang$uint64)start;",
                "\tviola$lang$uint64 tailStart = (viola$lang$uint64)stop;",
                "\tnewResult->size = _this->size - (tailStart - headCount) + newSubarray->size;",
                "\tnewResult->data = newResult->size == 0 ? NULL : "
                "(@elem_assigning@)viola$mallocArray(newResult->size, @elem_size@);",
                "\tviola$lang$uint64 j = 0;",
                "\tfor (viola$lang$uint64 i = 0; i < headCount; i++) "
                "{ newResult->data[j] = _this->data[i]; @elem_retain@(newResult->data[j]); j++; }",
                "\tfor (viola$lang$uint64 i = 0; i < newSubarray->size; i++) "
                "{ newResult->data[j] = newSubarray->data[i]; @elem_retain@(newResult->data[j]); j++; }",
                "\tfor (viola$lang$uint64 i = tailStart; i < _this->size; i++) "
                "{ newResult->data[j] = _this->data[i]; @elem_retain@(newResult->data[j]); j++; }",
                "\t*newArray = newResult;",
            ]),
        # 值相等（== / !=，见.ai_changes/0.1/261二.3的答复"如果可能，考虑尽快加入"）：
        # 实体由_array_equality_body_lines按元素类型生成（元素类型的比较方式不同），
        # 故body留空。表中的两项对**所有**数组类型都登记（重载序号稳定），
        # 元素类型不可比较时由ArrayTypeName.has_method/methods与
        # _array_emitted_descs过滤掉：调用点因此报"Method ... is not defined"，
        # 声明/实现也不生成（见type_supports_equality）。
        ArrayMethodDesc(
            "__eq__$_0", [(arr_type, "other")],
            [(BOOL, "result")],
            body=[]),
        ArrayMethodDesc(
            "__ne__$_0", [(arr_type, "other")],
            [(BOOL, "result")],
            body=[]),
        # 数组的toString（.ai_changes/0.1/262二.3的答复"可以"）：形态仿CPython的
        # list repr——`[1, 2, 3]`、空数组`[]`；元素按"在该元素上写toString()
        # 会得到什么"渲染（基本类型/字符串/枚举/类/嵌套数组/元组同元组的成员
        # 渲染口径，见_elem_to_string_lines）。实体由_array_to_string_body_lines
        # 按元素类型生成，故body留空。元素不可渲染时（函数值、ptr等）本项由
        # ArrayTypeName.has_method/methods与_array_emitted_descs过滤掉，调用点
        # 退回类的默认转换（`(类型名@地址)`，与原行为一致）。
        ArrayMethodDesc(
            "toString$_0", [],
            [(StringTypeName, "result")],
            body=[]),
        ArrayMethodDesc(
            "__del__$_0",
            body=[
                # 调用方已递减至0（见.ai_changes/0.1/190），此处逐个释放元素后回收数组
                "\tif (_this->$refCount == 0) {",
                "\t\tif (_this->$parent) { ((viola$lang$uint32 *)_this->$parent)[0]--; }",
                "\t\telse {",
                "@elem_release_loop@",
                "\t\t\tfree(_this->data); _this->data = NULL;",
                "\t\t\tfree(_this); _this = NULL;",
                "\t\t}",
                "\t}",
            ],
            modifier=Modifier.PRIVATE),
    ]


# 数组方法表中"按元素类型生成实体"的项（见_array_method_descs与
# _array_equality_body_lines）：这些项不参与占位符替换，实体由专门函数生成。
ARRAY_EQUALITY_SUFFIXES: tuple[str, ...] = ("__eq__$_0", "__ne__$_0")

# 数组toString（实体由_array_to_string_body_lines按元素类型生成，见.ai_changes/0.1/
# 262二.3）。
ARRAY_TO_STRING_SUFFIX: str = "toString$_0"


def array_equality_supported(arr_type: "ArrayTypeName",
                             suffix: str = "__eq__$_0") -> bool:
    """判断数组类型是否提供值相等比较（`==`/`!=`，见.ai_changes/0.1/261二.3）。

    判据是元素类型能否按对应方向比较（type_supports_equality /
    type_supports_inequality）：数组的值相等就是逐个元素按"元素自己的==语义"
    比较（基本类型按C比较、字符串按内容、嵌套数组/元组递归、类调用其
    `__eq__`；接口元素按接口声明的`__eq__`经接口槽位虚分派，见.ai_changes/0.1/
    262二.1）。

    `!=`与`==`的可用性分开判定（.ai_changes/0.1/262二.6的答复"改为逐元素
    __ne__"）：元素提供`__ne__`时用`__ne__`，只提供`__eq__`时按它的取反
    （与CPython的object.__ne__同一口径）。
    """
    if isinstance(arr_type, EmptyArrayTypeName):
        # 空数组字面量的元素类型尚未推断，不能据它生成比较实体
        return False
    elem: TypeName = arr_type.raw_element_type
    if suffix == "__ne__$_0":
        return type_supports_inequality(elem)
    return type_supports_equality(elem)


def array_to_string_supported(arr_type: "ArrayTypeName") -> bool:
    """判断数组类型是否生成按元素的toString（见.ai_changes/0.1/262二.3）。

    元素全部可渲染时提供（type_supports_to_string）。不可渲染的数组（元素是
    函数值、ptr等）退回类的默认转换（`(类型名@地址)`），保持原行为。
    """
    if isinstance(arr_type, EmptyArrayTypeName):
        return False
    return type_supports_to_string(arr_type.raw_element_type)


def _array_emitted_descs(arr_type: "ArrayTypeName") -> list[ArrayMethodDesc]:
    """获取需要生成声明与实现的方法表项（元素不可比较/不可渲染时不含对应项）。

    注册的方法表（_array_method_descs）对每个数组类型都含这些项（重载序号
    稳定、_check_method_names按全部注册项校验），但元素类型不支持相应语义时
    数组类型不提供它们：调用点在has_method/methods处就被挡住，声明与实现也
    不必生成（见array_equality_supported与array_to_string_supported）。
    """
    descs: list[ArrayMethodDesc] = _array_method_descs(arr_type)
    result: list[ArrayMethodDesc] = []
    for desc in descs:
        if desc.suffix in ARRAY_EQUALITY_SUFFIXES \
                and not array_equality_supported(arr_type, desc.suffix):
            continue
        if desc.suffix == ARRAY_TO_STRING_SUFFIX \
                and not array_to_string_supported(arr_type):
            continue
        result.append(desc)
    return result


def _elem_equality_lines(a_text: str, b_text: str, elem_type: TypeName,
                         mismatch: list[str], indent: str, temp_name: str,
                         kind: str = "eq") -> list[str]:
    """获取比较两个同类元素是否**相等**的C语句行（数组/元组的值相等共用）。

    a_text/b_text是取值表达式（如`_this->data[i]`/`other->data[i]`，或元组
    成员的`_this->$0`/`other->$0`）；不相等时执行mismatch中的语句（由调用方
    给出"把结果写1或0并返回"）。调用方须声明异常快照`$$exc`（listener->exception
    的初值）：比较中若产生了新异常，写0并提前返回（异常路径上调用方不读
    结果，但返回前不留半途的比较状态）。
    kind为"eq"时用元素的`__eq__`语义（.ai_changes/0.1/261二.3）；为"ne"时用
    元素的`__ne__`语义（.ai_changes/0.1/262二.6的答复"改为逐元素__ne__"）：
    元素提供了可用的`__ne__`就调用它，只有`__eq__`时按它的取反（与CPython的
    object.__ne__同一口径）。
    元素的比较方式按元素类型选择：
      - 基本类型/枚举：C的==（ne时取反）；
      - 字符串：运行库的viola$lang$string$equals（按内容比较、NULL按空串）；
      - 嵌套数组/元组：它自己的__eq__/__ne__（与源码里`a == b`同一语义）；
      - 类：它自己的__eq__/__ne__（虚方法经$$vtable分派）；两边为NULL时按
        同一性比较，一侧为NULL时视为不等——类方法的空接收者检查会上报异常，
        故不能把NULL直接传进去；
      - 接口：接口声明的`__eq__`/`__ne__`经viola$lang$interfaceVfunc按接口的
        TypeInfo取槽位分派（.ai_changes/0.1/262二.1的答复"可以"）：元素的值就是
        实现对象，$$vtable在偏移16，与普通接口方法调用同一机制。
    """
    def block(lines: list[str], extra: str = "") -> list[str]:
        return [f"{indent}{extra}{line}" for line in lines]

    def error_action(extra: str) -> list[str]:
        # 比较中产生了新异常：按"不确定"写0并返回（结果在异常路径上不被读取）
        return [f"{indent}{extra}*result = 0;", f"{indent}{extra}return;"]

    def call_block(call_line: str, inverted: bool, extra: str = "") -> list[str]:
        """调用元素的__eq__/__ne__；inverted表示方法结果为"不相等"（__ne__）。"""
        mismatch_line: str = f"if ({temp_name}) {{" if inverted else f"if (!{temp_name}) {{"
        return [f"{indent}{extra}{{",
                f"{indent}{extra}\tviola$lang$bool {temp_name} = 0;",
                f"{indent}{extra}\t{call_line}",
                f"{indent}{extra}\tif (listener->exception != $$exc) {{",
                *error_action(extra + "\t\t"),
                f"{indent}{extra}\t}}",
                f"{indent}{extra}\t{mismatch_line}",
                *block(mismatch, extra + "\t\t"),
                f"{indent}{extra}\t}}",
                f"{indent}{extra}}}"]

    want_ne: bool = kind == "ne"
    if isinstance(elem_type, (BaseTypeName, EnumName)):
        op: str = "!=" if want_ne else "=="
        if want_ne:
            # __ne__语义：不相等时mismatch（mismatch写1）
            return [f"{indent}if ({a_text} {op} {b_text}) {{",
                    *block(mismatch, "\t"),
                    f"{indent}}}"]
        return [f"{indent}if (!({a_text} == {b_text})) {{",
                *block(mismatch, "\t"),
                f"{indent}}}"]
    if elem_type is globals().get("StringTypeName"):
        if want_ne:
            return [f"{indent}if (!viola$lang$string$equals({a_text}, {b_text})) {{",
                    *block(mismatch, "\t"),
                    f"{indent}}}"]
        return [f"{indent}if (!viola$lang$string$equals({a_text}, {b_text})) {{",
                *block(mismatch, "\t"),
                f"{indent}}}"]
    if isinstance(elem_type, TupleTypeName):
        method: Optional["MethodName"] = _get_tuple_ne_method(elem_type) if want_ne \
            else _get_tuple_eq_method(elem_type)
        if method is None:
            raise InternalCompilerException(
                f"Tuple type {elem_type.name} has no {kind} method.", elem_type.src_info)
        return call_block(f"{method.name}({a_text}, {b_text}, &{temp_name}, listener);",
                          want_ne)
    if isinstance(elem_type, ArrayTypeName):
        suffix: str = "__ne__$_0" if want_ne else "__eq__$_0"
        return call_block(
            f"{elem_type.c_alloc_name}${suffix}({a_text}, {b_text}, &{temp_name}, listener);",
            want_ne)
    if isinstance(elem_type, ClassName) and elem_type.is_interface:
        method, inverted = _interface_equality_call(elem_type, kind)
        if method is None:
            raise InternalCompilerException(
                f"Interface {elem_type.name} has no usable {kind} method.", elem_type.src_info)
        slot: Optional[int] = elem_type.virtual_slot_index(method.virtual_identity)
        if slot is None:
            raise InternalCompilerException(
                f"Method {method.name} of interface {elem_type.name} has no virtual slot.",
                elem_type.src_info)
        declared_args: list[TypeName] = method.type.args
        a_cast: str = declared_args[0].c_calling_name if len(declared_args) > 0 else ""
        b_cast: str = declared_args[1].c_calling_name if len(declared_args) > 1 else ""
        cast: str = method.type.call_ptr_cast_text
        slot_text: str = (f"{INTERFACE_VFUNC_FUNC}(({a_text})->$$vtable, "
                          f"(void *)&{elem_type.vtable_name})[{slot}].$sync")
        call_line: str = (f"(*({cast})({slot_text}))"
                          f"(({a_cast}){a_text}, ({b_cast}){b_text}, "
                          f"&{temp_name}, listener);")
        return [f"{indent}if ({a_text} == NULL || {b_text} == NULL) {{",
                f"{indent}\tif ({a_text} != {b_text}) {{",
                *block(mismatch, "\t\t"),
                f"{indent}\t}}",
                f"{indent}}}",
                f"{indent}else {{",
                *call_block(call_line, inverted, "\t"),
                f"{indent}}}"]
    if isinstance(elem_type, ClassName):
        method, inverted = _class_equality_call(elem_type, kind)
        if method is None:
            raise InternalCompilerException(
                f"Class {elem_type.name} has no usable {kind} method.", elem_type.src_info)
        # 实参按方法声明的形参类型显式转换：继承来的__eq__/__ne__其接收者/形参
        # 可能是父类（final类里元素静态类型是子类、方法的形参类型是父类，C的
        # 指针类型不兼容——clang只警告，gcc 14+按错误处理，见.ai_changes/0.1/261）
        declared_args = method.type.args
        a_cast = declared_args[0].c_calling_name if len(declared_args) > 0 else ""
        b_cast = declared_args[1].c_calling_name if len(declared_args) > 1 else ""
        cast_a: str = f"({a_cast}){a_text}"
        cast_b: str = f"({b_cast}){b_text}"
        call_line = f"{method.name}({cast_a}, {cast_b}, &{temp_name}, listener);"
        if method.is_virtual and elem_type.has_vtable_property:
            slot = elem_type.virtual_slot_index(method.virtual_identity)
            if slot is not None:
                # 虚方法经接收者的$$vtable取槽位（与_tuple_elem_to_string_lines
                # 的同一手法）：元素的实际类型可能是子类
                cast = method.type.call_ptr_cast_text
                call_line = f"(*({cast})((({CLASS_TYPE_INFO_T} *)({a_text})->$$vtable)" \
                            f"->vfunc[{slot}].$sync))({cast_a}, {cast_b}, &{temp_name}, listener);"
        return [f"{indent}if ({a_text} == NULL || {b_text} == NULL) {{",
                f"{indent}\tif ({a_text} != {b_text}) {{",
                *block(mismatch, "\t\t"),
                f"{indent}\t}}",
                f"{indent}}}",
                f"{indent}else {{",
                *call_block(call_line, inverted, "\t"),
                f"{indent}}}"]
    raise InternalCompilerException(
        f"Type {elem_type.name} can not be compared for equality.", elem_type.src_info)


def _class_equality_call(cls: "ClassName",
                         kind: str) -> tuple[Optional["MethodName"], bool]:
    """获取类元素按kind（"eq"/"ne"）比较时调用的方法与"结果是否为不等"。

    kind=="ne"时优先类自己的`__ne__`（.ai_changes/0.1/262二.6的答复）；没有可用
    的`__ne__`时退回`__eq__`并将结果取反（inverted=True，与CPython的
    object.__ne__同一口径）。两者都没有时返回(None, False)。
    """
    if kind == "ne":
        method: Optional["MethodName"] = _class_equality_method(cls, "__ne__")
        if method is not None:
            return method, True
    method = _class_equality_method(cls, "__eq__")
    return method, False


def _interface_equality_call(interface: "ClassName",
                             kind: str) -> tuple[Optional["MethodName"], bool]:
    """获取接口元素按kind比较时经接口槽位调用的方法与"结果是否为不等"。

    与_class_equality_call同一口径：`__ne__`优先、否则`__eq__`取反。
    """
    if kind == "ne":
        method: Optional["MethodName"] = _interface_equality_method(interface, "__ne__")
        if method is not None:
            return method, True
    method = _interface_equality_method(interface, "__eq__")
    return method, False


def type_supports_equality(t: TypeName) -> bool:
    """判断类型t的值能否用`==`比较（数组/元组值相等的前提，见.ai_changes/0.1/261）。

    可比较的类型：
      - 基本类型与枚举（C运算符比较）；
      - 字符串（按内容比较，运行库viola$lang$string$equals）；
      - 元素可比较的数组、成员均可比较的元组（递归）；
      - 定义了可调用`__eq__`的类（实例方法、恰一个bool返回值、public、
        非泛型方法，见_class_equality_method）；
      - 声明了可调用`__eq__`的接口（经接口槽位虚分派，见.ai_changes/0.1/
        262二.1的答复"可以"）。
    不可比较的类型：泛型参数/未展开的泛型实例壳（具体类型未知）、函数值、
    `any`、没有可用`__eq__`的类（含cpart类）、指针类型`Pointer`等。
    """
    if isinstance(t, (BaseTypeName, EnumName)):
        return True
    # StringTypeName是**单例对象**（不是类）：用同一性判断。取globals是因为
    # 本函数可能在StringTypeName定义之前被内置类型的构造间接调用
    if t is globals().get("StringTypeName"):
        return True
    if isinstance(t, EmptyArrayTypeName):
        return False
    if isinstance(t, ArrayTypeName):
        return type_supports_equality(t.raw_element_type)
    if isinstance(t, TupleTypeName):
        return _tuple_can_eq(t)
    if isinstance(t, GenericArgument):
        return False
    if isinstance(t, ClassName):
        if t.is_unexpanded_shell:
            return False
        if t.is_interface:
            return _interface_equality_method(t, "__eq__") is not None
        return _class_equality_method(t, "__eq__") is not None
    return False


def type_supports_inequality(t: TypeName) -> bool:
    """判断类型t的值能否用`!=`比较（数组/元组的`__ne__`的前提）。

    与type_supports_equality分开判定（.ai_changes/0.1/262二.6）：元素提供可用的
    `__ne__`时用它，否则退回`__eq__`的取反，故"有`__eq__`"或"有`__ne__`"
    其一即可。容器据此决定是否生成`__ne__`。
    """
    if isinstance(t, (BaseTypeName, EnumName)):
        return True
    if t is globals().get("StringTypeName"):
        return True
    if isinstance(t, EmptyArrayTypeName):
        return False
    if isinstance(t, ArrayTypeName):
        return type_supports_inequality(t.raw_element_type)
    if isinstance(t, TupleTypeName):
        return _tuple_can_ne(t)
    if isinstance(t, GenericArgument):
        return False
    if isinstance(t, ClassName):
        if t.is_unexpanded_shell:
            return False
        if t.is_interface:
            return _interface_equality_method(t, "__ne__") is not None \
                or _interface_equality_method(t, "__eq__") is not None
        return _class_equality_method(t, "__ne__") is not None \
            or _class_equality_method(t, "__eq__") is not None
    return False


def type_supports_to_string(t: TypeName) -> bool:
    """判断类型t的值能否按元素渲染成字符串（数组toString的前提）。

    与元组成员的渲染口径同一份（见_elem_to_string_lines）：基本类型/字符串/
    枚举/类/接口/嵌套数组/嵌套元组可渲染；函数值、ptr、cpart类、泛型参数与
    未展开的泛型实例壳不可渲染。
    """
    if isinstance(t, GenericArgument):
        return False
    if isinstance(t, (BaseTypeName, EnumName)):
        # ptr等没有toString转换助手的基类型不可渲染（见_TO_STRING_HELPERS）
        return get_to_string_method(t) is not None
    if t is globals().get("StringTypeName"):
        return True
    if isinstance(t, EmptyArrayTypeName):
        return False
    if isinstance(t, ArrayTypeName):
        return array_to_string_supported(t)
    if isinstance(t, TupleTypeName):
        return _tuple_can_to_string(t)
    if isinstance(t, ClassName):
        if t.is_unexpanded_shell:
            return False
        if t.is_interface:
            return _object_to_string_method() is not None
        return _elem_to_string_lines("$$x", t) is not None
    return False


def _class_equality_method(cls: "ClassName",
                           method_name: str = "__eq__") -> Optional["MethodName"]:
    """获取类上可用于"值相等"的`__eq__`/`__ne__`方法（没有或不唯一时返回None）。

    判据（与调用点`a == b`/`a != b`能成功解析的口径一致）：
      - 非静态、非泛型方法（泛型方法要显式类型实参，无法在生成的C里直接调用）；
      - 形参表恰为(接收者, 另一值)，接收者形参接受本类（继承来的方法其接收者
        是父类）、另一值形参也接受本类的值（`a == b`两边的类型相同）；
      - 恰有一个bool返回值；
      - public（生成的比较实体在__main__.c中，没有"类自身/同模块"的语境，
        故protected/private的方法不参与——见261-196.txt的说明）。
    有多个候选（重载）时视为不可判定，返回None（调用点报"方法未定义"，
    用户可显式调用具体重载）。
    """
    try:
        methods: dict[tuple[str, tuple[TypeName, ...]], "MethodName"] = cls.methods
    except (CompilerException, UninstantiatedGenericInstanceException):
        return None
    candidates: list["MethodName"] = []
    for (name, arg_types), method in methods.items():
        if name != method_name or method.is_static:
            continue
        if len(arg_types) != 2:
            continue
        if len(method.own_generic_args) > 0:
            continue
        if arg_types[0] != cls and not cls.convertible_to(arg_types[0], {}):
            continue
        if not cls.convertible_to(arg_types[1], {}):
            continue
        returns: list[TypeName] = method.type.returns
        if len(returns) != 1 or returns[0].name != BOOL.name:
            continue
        if method.modifier != Modifier.PUBLIC:
            continue
        candidates.append(method)
    if len(candidates) == 0:
        return None
    # 同一虚方法只算一个候选（.ai_changes/0.1/262五·D5）：子类的方法表里既有
    # 继承来的`__eq__(Base)`副本、又有重写的`__eq__(Base)`（接收者是子类），
    # 两者按虚方法身份是**同一个**方法。不去重时"精确形参==本类"选不出、
    # `object`兜底也不唯一，数组/元组会把子类元素判成不可比较（探针
    # agComp262/d01_derived_array_eq、d04_derived_object_eq）。同组内优先
    # 接收者恰为本类的那个（即子类的重写），否则取继承来的副本。
    grouped: dict[tuple[str, tuple[str, ...]], list["MethodName"]] = {}
    for candidate in candidates:
        grouped.setdefault(candidate.virtual_identity, []).append(candidate)
    unique_candidates: list["MethodName"] = []
    for group in grouped.values():
        own: list["MethodName"] = [
            m for m in group if len(m.type.args) > 0 and m.type.args[0] == cls]
        unique_candidates.append(own[0] if len(own) > 0 else group[0])
    candidates = unique_candidates
    if len(candidates) == 1:
        return candidates[0]
    # 重载：优先"另一个值的类型恰为本类"的那个（与源码`a == b`按精确类型
    # 选定重载的口径一致），其次是`object`形参的那个；仍不唯一则不可判定
    exact: list["MethodName"] = [
        m for m in candidates
        if len(m.type.args) == 2 and m.type.args[1] == cls]
    if len(exact) == 1:
        return exact[0]
    object_type = globals().get("Object")
    if object_type is not None:
        loose: list["MethodName"] = [
            m for m in candidates
            if len(m.type.args) == 2 and m.type.args[1] is object_type]
        if len(loose) == 1:
            return loose[0]
    return None


def _interface_equality_method(interface: "ClassName",
                               method_name: str) -> Optional["MethodName"]:
    """获取接口上可用于值比较的`__eq__`/`__ne__`方法（没有或不唯一时None）。

    判据与_class_equality_method同一套，另加两条：方法必须参与虚分派
    （is_virtual）且在接口的槽位表里有下标——生成的比较实体经接口的TypeInfo
    取槽位数组、按接口自身的方法顺序分派（见.ai_changes/0.1/262二.1）。
    """
    try:
        methods: dict[tuple[str, tuple[TypeName, ...]], "MethodName"] = interface.methods
    except (CompilerException, UninstantiatedGenericInstanceException):
        return None
    candidates: list["MethodName"] = []
    for (name, arg_types), method in methods.items():
        if name != method_name or method.is_static:
            continue
        if len(arg_types) != 2:
            continue
        if len(method.own_generic_args) > 0:
            continue
        if arg_types[0] != interface and not interface.convertible_to(arg_types[0], {}):
            continue
        if not interface.convertible_to(arg_types[1], {}):
            continue
        returns: list[TypeName] = method.type.returns
        if len(returns) != 1 or returns[0].name != BOOL.name:
            continue
        if method.modifier != Modifier.PUBLIC:
            continue
        if not method.is_virtual:
            continue
        if interface.virtual_slot_index(method.virtual_identity) is None:
            continue
        candidates.append(method)
    if len(candidates) == 0:
        return None
    # 同一虚方法只算一个候选（接口多继承/菱形时同一方法可能经多条父链复制
    # 进来，按虚方法身份是同一个；见_class_equality_method的同款去重）
    grouped: dict[tuple[str, tuple[str, ...]], list["MethodName"]] = {}
    for candidate in candidates:
        grouped.setdefault(candidate.virtual_identity, []).append(candidate)
    unique_candidates: list["MethodName"] = []
    for group in grouped.values():
        own: list["MethodName"] = [
            m for m in group if len(m.type.args) > 0 and m.type.args[0] == interface]
        unique_candidates.append(own[0] if len(own) > 0 else group[0])
    candidates = unique_candidates
    if len(candidates) == 1:
        return candidates[0]
    exact: list["MethodName"] = [
        m for m in candidates
        if len(m.type.args) == 2 and m.type.args[1] == interface]
    if len(exact) == 1:
        return exact[0]
    object_type = globals().get("Object")
    if object_type is not None:
        loose: list["MethodName"] = [
            m for m in candidates
            if len(m.type.args) == 2 and m.type.args[1] is object_type]
        if len(loose) == 1:
            return loose[0]
    return None


def _interface_to_string_method(interface: "ClassName") -> Optional["MethodName"]:
    """获取接口上可用于容器按元素渲染的`toString`方法（没有时None）。

    判据与类的`_to_string_method_of`同一套（public、非静态、恰一个string返回
    值），另加两条：方法必须参与虚分派且在接口的槽位表里有下标——生成的渲染
    实体经接口的TypeInfo取槽位数组（与接口元素相等同一机制，见.ai_changes/0.1/
    262二.1/263）。接口里写成`fn toString() -> (string result);`即可。
    重载/多继承复制按虚方法身份去重（同`_interface_equality_method`）。
    """
    try:
        methods: dict[tuple[str, tuple[TypeName, ...]], "MethodName"] = interface.methods
    except (CompilerException, UninstantiatedGenericInstanceException):
        return None
    candidates: list["MethodName"] = []
    for (name, arg_types), method in methods.items():
        if name != "toString" or method.is_static:
            continue
        if len(arg_types) != 1:
            continue
        if len(method.own_generic_args) > 0:
            continue
        if arg_types[0] != interface and not interface.convertible_to(arg_types[0], {}):
            continue
        returns: list[TypeName] = method.type.returns
        if len(returns) != 1 or returns[0] is not globals().get("StringTypeName"):
            continue
        if method.modifier != Modifier.PUBLIC:
            continue
        if not method.is_virtual:
            continue
        if interface.virtual_slot_index(method.virtual_identity) is None:
            continue
        candidates.append(method)
    if len(candidates) == 0:
        return None
    grouped: dict[tuple[str, tuple[str, ...]], list["MethodName"]] = {}
    for candidate in candidates:
        grouped.setdefault(candidate.virtual_identity, []).append(candidate)
    unique_candidates: list["MethodName"] = []
    for group in grouped.values():
        own: list["MethodName"] = [
            m for m in group if len(m.type.args) > 0 and m.type.args[0] == interface]
        unique_candidates.append(own[0] if len(own) > 0 else group[0])
    if len(unique_candidates) == 1:
        return unique_candidates[0]
    return None


def _tuple_can_eq(tuple_type: "TupleTypeName") -> bool:
    """判断元组类型能否做值相等比较（每个成员都可比较，见type_supports_equality）。"""
    for member in tuple_type.types:
        if not type_supports_equality(member):
            return False
    return True


def _tuple_can_ne(tuple_type: "TupleTypeName") -> bool:
    """判断元组类型能否做`!=`比较（每个成员都有不等语义，见type_supports_inequality）。"""
    for member in tuple_type.types:
        if not type_supports_inequality(member):
            return False
    return True


class ArrayTypeName(ClassName):
    """
    数组类型名称。
    """

    def __init__(self, src_info: SourceInfo, element_type: TypeName) -> None:
        """
        创建数组类型。
        src_info: 源代码信息。
        element_type: 元素类型。
        """
        super().__init__(src_info, [], element_type.name + "$$array", None, False, False)
        self._element_type: TypeName = element_type
        # 方法的C名称基于c_alloc_name（如viola$lang$string$$array），
        # 因为带[]的名称不是合法C标识符。方法实现由编译器按元素类型生成。
        c_cls: ClassName = ClassName(src_info, [], self.c_alloc_name, None, False, False)
        c_cls._is_array_method_cls = True
        # 方法注册（调用解析所用）由方法表生成：形参/返回值的类型取自表中给出的
        # TypeName对象，重载序号由注册顺序决定（见.ai_changes/0.1/153）。原先这里与
        # 同步声明/实现各自维护一份方法列表，新增方法时两处易错配。
        for desc in _array_method_descs(self):
            self.add_method(desc.name, MethodName(
                src_info, c_cls, desc.name, FunctionTypeName(
                    src_info, [t for t, _ in desc.args], [t for t, _ in desc.rets]
                ), False, False, [n for _, n in desc.args], [n for _, n in desc.rets],
                desc.modifier, True, True
            ))
        register_array_type(self)
        self._check_method_names()

    def has_method(self, name: str) -> bool:
        """检查是否存在方法。

        `__eq__`/`__ne__`/`toString`只在元素类型支持相应语义时存在
        （见array_equality_supported与array_to_string_supported）：元素不
        支持时调用点据此报"Method ... is not defined"（toString退回类的默认
        转换），而不是生成无法编译的C（见.ai_changes/0.1/261二.3、262二.3/二.6）。
        """
        if name == "__eq__" and not array_equality_supported(self, "__eq__$_0"):
            return False
        if name == "__ne__" and not array_equality_supported(self, "__ne__$_0"):
            return False
        if name == "toString" and not array_to_string_supported(self):
            return False
        return super().has_method(name)

    @property
    def methods(self) -> dict[tuple[str, tuple[TypeName, ...]], "MethodName"]:
        """获取方法表（元素类型不支持相应语义时不含对应项，见has_method）。"""
        registered: dict[tuple[str, tuple[TypeName, ...]], "MethodName"] = super().methods
        eq_supported: bool = array_equality_supported(self, "__eq__$_0")
        ne_supported: bool = array_equality_supported(self, "__ne__$_0")
        to_string_supported: bool = array_to_string_supported(self)
        if eq_supported and ne_supported and to_string_supported:
            return registered
        # 只有"元素类型不支持某项"这一情形才复制一份并去掉对应项（方法查找在
        # 每次数组方法调用/运算符解析时都会读本属性，常见路径不复制）
        result: dict[tuple[str, tuple[TypeName, ...]], "MethodName"] = dict(registered)
        if not eq_supported:
            result.pop(("__eq__", (self, self)), None)
        if not ne_supported:
            result.pop(("__ne__", (self, self)), None)
        if not to_string_supported:
            result.pop(("toString", (self,)), None)
        return result

    def _check_method_names(self) -> None:
        """校验方法表给出的C名后缀（含重载序号）与注册结果一致。

        方法注册、同步声明、同步实现与$async包装都由方法表生成（见.ai_changes/0.1/
        148、153），但注册的C名中的重载序号由*注册顺序*决定，而声明/实现/包装
        的C名直接取自表中的suffix：若表中同一方法名的两项与序号不符（如把
        __getitem__$_0与$_1互换位置），生成代码与调用解析会按不同的函数名互相
        调用（要到gcc阶段才报出）。此处显式报出该情况。

        元素类型尚无法给出C名时（泛型参数如T[]、any等）跳过：此时表中同样无
        可比之名。
        """
        try:
            descs: list[ArrayMethodDesc] = _array_method_descs(self)
        except CompilerException:
            return
        # 用**全部**注册的方法（_methods）而不是methods属性：后者会把元素类型
        # 不可比较的__eq__/__ne__过滤掉，与完整的方法表对不上（见has_method）
        methods: list["MethodName"] = list(self._methods.values())
        if len(methods) != len(descs):
            raise InternalCompilerException(
                f"Array type {self.c_alloc_name} registers {len(methods)} method(s), "
                f"but the method table has {len(descs)}.", self._src_info)
        for method, desc in zip(methods, descs):
            expected_name: str = f"{self.c_alloc_name}${desc.suffix}"
            if method.name != expected_name:
                raise InternalCompilerException(
                    f"Array type {self.c_alloc_name} registers method {method.name}, "
                    f"but the method table expects {expected_name}.", self._src_info)

    @property
    def c_alloc_name(self) -> str:
        return f"{self._element_type.name}$$array"

    @property
    def c_assigning_name(self) -> str:
        return f"{self._element_type.name}$$array **"

    @property
    def c_calling_name(self) -> str:
        return f"{self._element_type.name}$$array *"

    def convertible_to(self, target: "TypeName",
                       symbol_dict: dict[tuple[str, Optional[tuple[TypeName, ...]]], NamedSymbol]) -> bool:
        if target.name == "object":
            return True
        if target == VOID_PTR:
            # ptr（C层的void *）形参接受一切非基本数据类型的实参（对象、数组、
            # 元组、函数值等），与ClassName.convertible_to同一规则：数组的默认
            # toString（viola$lang$string$_objectToString$_0的形参就是ptr）与
            # 用户写的ptr形参都要求这一条。原先本重写漏了它，`int[].toString()`
            # 与"数组传给ptr形参"被拒（见.ai_changes/0.1/216）
            return True
        if not isinstance(target, ArrayTypeName):
            return False
        return self._element_type.convertible_to(target.element_type, symbol_dict)

    @property
    def element_type(self) -> TypeName:
        """
        获取元素类型。
        """
        return self._element_type

    @property
    def source_name(self) -> str:
        """获取数组类型在报错文本中显示的名称（如int32[]、T[][]）。

        数组的raw_name是内部C名（元素C名 + $$array，因为带[]的名称不是合法C
        标识符），用于生成C代码；报错文本要用源码形式，故按"元素名称 + []"
        递归给出（见.ai_changes/0.1/7二.6）。元素用raw_element_type：空数组字面量
        的element_type会报错（元素类型尚待推断）。
        """
        return self.raw_element_type.source_name + "[]"

    @property
    def raw_element_type(self) -> TypeName:
        """获取元素类型，不校验其是否已知。

        EmptyArrayTypeName（空数组字面量）的element_type属性会报错（元素类型
        尚待推断），而方法表与方法注册在推断之前就要构建（空数组字面量在推断
        出元素类型前也要能解析其方法，见.ai_changes/0.1/153）。
        """
        return self._element_type

    def instantiation(self, real_types: dict["GenericArgument", "TypeName"]) -> "TypeName":
        return ArrayTypeName(self._src_info, self.element_type.instantiation(real_types))

    @property
    def used_types(self) -> set["TypeName"]:
        return {self._element_type}


class EmptyArrayTypeName(ArrayTypeName):
    """
    空列表类型。
    """

    def __init__(self, src_info: SourceInfo) -> None:
        super().__init__(src_info, BaseTypeName("empty", "_"))

    def convertible_to(self, target: "TypeName",
                       symbol_dict: dict[tuple[str, Optional[tuple[TypeName, ...]]], NamedSymbol]) -> bool:
        # 目标也是数组时直接可转换：空字面量的元素类型未知，但"空数组可赋给
        # 任意元素类型的数组"是既定口径（见.ai_changes/0.1/155/264二.3）。必须先
        # 判这一条再调super()——ArrayTypeName.convertible_to对数组目标要读两侧
        # 的element_type，而本类（以及元素为空字面量的数组，如[[], []]的类型）
        # 的element_type会报"Element type not specified"；原先super()先执行，
        # `[].length()`在方法查找的实参转换处就按该错误失败，永远走不到折叠
        # （见.ai_changes/0.1/264二.4）。
        if isinstance(target, ArrayTypeName):
            return True
        return super().convertible_to(target, symbol_dict)

    @property
    def element_type(self) -> TypeName:
        raise CompilerException("Element type not specified", self._src_info)

    def instantiation(self, real_types: dict["GenericArgument", "TypeName"]) -> "TypeName":
        return self

    @property
    def used_types(self) -> set["TypeName"]:
        return set()


class TypeAliasName(TypeName):
    """类型别名（using 别名 = 类型;，见.ai_changes/0.1/157）。

    别名在符号表中是独立条目：以别名自身的限定名注册，并保存被别名类型的名称
    （target_name），因此可以查询"这个别名指向哪个类型"，便于调试（见
    SymbolTable.type_aliases）。

    类型名的查找一律解析到被别名的类型（SymbolTable._resolve_alias），因此别名
    在编译期完全透明：类型检查、方法查找与生成的C代码都按被别名的类型进行，
    别名自身不生成任何C代码。解析结果缓存于_resolved（同一别名对象可能被反复
    查找），各类型接口委托给它，使得即便别名未被解析也不会静默地按错误类型处理。
    """

    def __init__(self, src_info: SourceInfo, namespace: list[NamespaceName], name: str, target_name: str,
                 modifier: Modifier = Modifier.PUBLIC) -> None:
        """
        创建类型别名。
        src_info: 源代码信息。
        namespace: 命名空间。
        name: 别名的名称。
        target_name: 被别名类型的名称（限定名）。
        modifier: 模块级访问修饰符。
        """
        super().__init__(src_info, namespace, name, SymbolType.CLASS)
        self._target_name: str = target_name
        self._resolved: Optional[TypeName] = None
        self._is_resolving: bool = False
        self._modifier: Modifier = modifier

    @property
    def modifier(self) -> Modifier:
        """
        获取该别名的模块级访问修饰符。
        """
        return self._modifier

    @modifier.setter
    def modifier(self, value: Modifier) -> None:
        """
        设置该别名的模块级访问修饰符。
        """
        self._modifier = value

    @property
    def target_name(self) -> str:
        """
        获取被别名类型的名称（解析前的记载，供调试查询）。
        """
        return self._target_name

    @property
    def resolved(self) -> Optional["TypeName"]:
        """
        获取已解析的被别名类型（尚未解析时为None）。
        """
        return self._resolved

    @property
    def is_resolving(self) -> bool:
        """
        获取本别名是否正在解析中（用于检出循环别名）。
        """
        return self._is_resolving

    def set_resolving(self) -> None:
        """
        标记本别名开始解析（由SymbolTable在查找时调用）。
        """
        self._is_resolving = True

    def set_resolved(self, target: "TypeName") -> None:
        """
        记录解析结果（由SymbolTable在查找时调用）。
        """
        self._resolved = target
        self._is_resolving = False

    @property
    def _target(self) -> "TypeName":
        """
        获取被别名的类型，未解析时报错。
        """
        if self._resolved is None:
            raise InternalCompilerException(f"Type alias {self.raw_name} is not resolved.", self._src_info)
        return self._resolved

    @property
    def c_alloc_name(self) -> str:
        return self._target.c_alloc_name

    @property
    def c_assigning_name(self) -> str:
        return self._target.c_assigning_name

    @property
    def c_calling_name(self) -> str:
        return self._target.c_calling_name

    def convertible_to(self, target: "TypeName",
                       symbol_dict: dict[tuple[str, Optional[tuple[TypeName, ...]]], NamedSymbol]) -> bool:
        return self._target.convertible_to(target, symbol_dict)

    def instantiation(self, real_types: dict["GenericArgument", "TypeName"]) -> "TypeName":
        return self._target.instantiation(real_types)

    @property
    def is_generic(self) -> bool:
        return self._target.is_generic

    @property
    def is_object(self) -> bool:
        return self._target.is_object

    @property
    def short_name(self) -> str:
        return self._target.short_name

    @property
    def used_types(self) -> set["TypeName"]:
        return self._target.used_types


class PointerTypeName(ClassName):
    """
    指针类型名称（unsafe Pointer::<T>）。

    C语言层表示为原始指针 void *，由用户手动管理内存。
    """

    def __init__(self, src_info: SourceInfo, element_type: TypeName) -> None:
        super().__init__(src_info, VIOLA_LANG, "Pointer", None, False, False)
        self._element_type: TypeName = element_type
        self._is_unsafe = True
        # 名称按元素类型参数化，保持符号唯一性
        self.rename(f"viola$lang$Pointer${element_type.name}")

    @property
    def c_alloc_name(self) -> str:
        return "void *"

    @property
    def c_assigning_name(self) -> str:
        return "void **"

    @property
    def c_calling_name(self) -> str:
        return "void *"

    @property
    def element_type(self) -> TypeName:
        """
        获取指针指向的元素类型。
        """
        return self._element_type

    @property
    def source_name(self) -> str:
        """获取指针类型在报错文本中显示的名称（如viola.lang.Pointer::<uint8>）。

        raw_name是"命名空间+类名"（viola.lang.Pointer），不含元素类型——元素的
        类型实参只体现在C名（见__init__的rename）与element_type里，报错时两侧
        便都显示viola.lang.Pointer，用户看不出差别（见.ai_changes/0.1/205）。故按
        源码形式给出：Pointer::<元素>，与泛型类实例的source_name一致
        （见ClassName.source_name）。
        """
        return f"{self.raw_name}::<{self._element_type.source_name}>"

    @property
    def is_object(self) -> bool:
        # 指针由用户手动管理内存，不参与自动释放
        return False

    def convertible_to(self, target: "TypeName",
                       symbol_dict: dict[tuple[str, Optional[tuple[TypeName, ...]]], NamedSymbol]) -> bool:
        if isinstance(target, PointerTypeName):
            return True
        return False

    def instantiation(self, real_types: dict["GenericArgument", "TypeName"]) -> "TypeName":
        return PointerTypeName(self._src_info, self._element_type.instantiation(real_types))

    @property
    def used_types(self) -> set["TypeName"]:
        # 指针类型的组成类型是其指向的元素类型
        return {self._element_type}


class TupleTypeName(ClassName):
    """
    元组类型名称。

    C语言层的表示为按元素类型生成唯一名称的结构体（$为合法C标识符字符）：
        typedef struct {
            viola$lang$atomic_uint32 $refCount;
            viola$lang$ptr $parent;
            viola$lang$ptr $$vtable;
            viola$lang$uint64 size;
            <元素0的c_calling_type> $0;
            ...
        } viola$collections$Tuple$<元素0长度>$<元素0名>$<元素1长度>$<元素1名>$...;
    （成员写作"长度$成员C名"，使拼接可逆，见c_name_of_names。）
    结构体定义由编译器在模块头文件中生成（带include guard）。
    成员名为$0、$1……（下标从0开始），类类型元素的成员类型为T *，
    基本类型元素的成员类型为T。
    """

    @staticmethod
    def c_name_of_names(component_names: list[str]) -> str:
        """按成员的C名拼出元组类型的C名（成员的写法是"长度$成员C名"）。

        TUPLE_T + "$" + 各成员的"长度$成员C名"直接相接，即每个成员写成
        `len(成员C名)$成员C名`。加长度前缀是为了使拼接**可逆**：元组名原先只是
        成员C名的直接拼接（TUPLE_T + "$" + "$".join(成员名)），而数组名是
        "元素C名 + $$array"（见ArrayTypeName.c_alloc_name），于是"一元组的数组"
        ((int32,)[])与"以数组为唯一成员的元组"((int32[]))拼出同一个C名
        viola$collections$Tuple$viola$lang$int32$$array——同一程序里两者同时出现
        即C层的typedef重定义、$__del__声明冲突与$$tag常量重定义（不同的
        TupleTypeInfo/ArrayTypeInfo）；(string,)[]单独写也躲不掉，因为
        viola$lang$string$$array是运行库内建注册的数组类型，其方法的$async实参
        元组必然存在（见.ai_changes/0.1/219）。
        长度不同即可区分（成员数为0时仍是TUPLE_T + "$"，即void的元组），
        逐成员解析也唯一：读到$为止的数字即该成员的长度，其后恰取那么多字符。
        数组名保持不变（运行库手写代码runtime.h/string.c/math.c里有数组名）。
        """
        parts: list[str] = []
        for name in component_names:
            # 逐项取名不写生成器表达式/map的C层回调：本函数也会被深层嵌套类型
            # 沿路调用（见c_name_of的说明与.ai_changes/0.1/214五）
            parts.append(f"{len(name)}${name}")
        return TUPLE_T + "$" + "$".join(parts)

    @staticmethod
    def c_name_of(types: list[TypeName]) -> str:
        """获取元组类型的C名称（不构造对象，因而不产生注册等副作用）。"""
        # 逐项取名不写map的C层回调（见.ai_changes/0.1/214五）：嵌套元组类型（如
        # 500层的(1,(2,(3,...)))）在写产物阶段沿类型下降，回调会让每层一直占着
        # C栈帧，实测在约1000层以"RecursionError: Stack overflow"崩在编译器里。
        names: list[str] = []
        for type_name in types:
            names.append(type_name.name)
        return TupleTypeName.c_name_of_names(names)

    def __init__(self, src_info: SourceInfo, types: list[TypeName],
                 written_unit: bool = False) -> None:
        """创建元组类型名称。

        written_unit：本类型是否由**源码里写出的`unit`**解析得到（`unit x;`、
        `using V = unit; V x;`、`(unit) -> ()`里的unit部件）。第279轮起
        `unit`是空元组类型`()`的名字（此前写作`void`）：`unit`与`()`在
        **全部位置**都可互换：数据变量、形参、有名返回项、类字段、
        泛型实参都接受两种写法。书写来源标记保留下来只作诊断/内省用途，
        不参与相等比较（TypeName按C名比较）与生成的C代码，也没有任何
        语义判据按它拒绝。
        """
        c_name: str = TupleTypeName.c_name_of(types)
        super().__init__(src_info, [], c_name, None, False, False)
        self._type_args: list[TypeName] = types
        self._written_unit: bool = written_unit
        # 注册到符号表，以便在头文件中生成结构体定义
        register_tuple_type(self)

    @property
    def written_unit(self) -> bool:
        """本空元组类型是否由源码里写出的`unit`解析得到（见__init__）。"""
        return self._written_unit

    @property
    def c_alloc_name(self) -> str:
        return self.name

    @property
    def c_assigning_name(self) -> str:
        return f"{self.name} **"

    @property
    def c_calling_name(self) -> str:
        return f"{self.name} *"

    @property
    def c_typedef_text(self) -> str:
        """获取元组结构体的typedef文本（用于生成到模块头文件中）。

        第n个元素的字段名为$n：类类型为T *$n，基本类型为T $n。
        $del（析构函数指针，位于成员之前）由分配处写入本类型按元素类型单态化的
        析构函数；释放元组的代码只调用运行库的固定名字转发（见destructor_name），
        故释放代码的文本不含元素类型名（见.ai_changes/0.1/192）。析构函数的声明
        一并输出（实现位于__main__.c），供分配处与运行库之外的调用方使用。

        toString（**已被请求过**的元组才有，见_tuple_to_string_method_if_any）的
        同步声明与$async包装的声明、实参/返回元组结构体放在include guard**之外**
        （与数组的做法一致，见_array_type_decl_text的说明）：guard内是结构体定义
        本身，guard外是调用方需要的声明——声明重复出现不影响语义，而放在guard内时，
        同一个元组类型的typedef先由别处（如TupleRef的按需注册）输出过之后，
        调用点就看不到toString的声明了。

        此处**只读缓存不创建**方法：本属性会对每个登记过的元组求值，用
        _get_tuple_to_string_method会自我增殖（见_tuple_to_string_method_if_any）。
        """
        members: str = "\n".join(list(map(
            lambda i, t: f"\t{t.c_calling_name} ${i};", range(len(self._type_args)), self._type_args
        )))
        if members != "":
            members += "\n"
        results: list[str] = [
            f"#ifndef _VIOLA_TUPLE_T_{self.name}",
            f"#define _VIOLA_TUPLE_T_{self.name}",
            "typedef struct {",
            "\tviola$lang$atomic_uint32 $refCount;",
            "\tviola$lang$ptr $parent;",
            # 运行期类型信息（偏移16）：由分配处写入本元组类型的TupleTypeInfo
            # 常量，供(as X)动态转换与object值的运行期判别（见.ai_changes/0.1/216）
            "\tviola$lang$ptr $$vtable;",
            "\tviola$lang$uint64 size;",
            f"\t{TUPLE_DEL_FIELD_T}",
            members,
            f"}} {self.name};",
            tuple_del_decl_text(self.name),
            "#endif"
        ]
        if _tuple_to_string_method_if_any(self) is not None:
            results.extend(SymbolTable._tuple_to_string_decl_texts(self))
        for equality_suffix in (TUPLE_EQ_SUFFIX, TUPLE_NE_SUFFIX):
            if _tuple_equality_method_cached(self, equality_suffix) is not None:
                results.extend(SymbolTable._tuple_equality_decl_texts(self, equality_suffix))
        return "\n".join(results)

    def convertible_to(self, target: "TypeName",
                       symbol_dict: dict[tuple[str, Optional[tuple[TypeName, ...]]], NamedSymbol]) -> bool:
        if isinstance(target, TupleTypeName):
            if len(self.types) != len(target.types):
                return False
            return all(list(map(lambda t, u: t.convertible_to(u, symbol_dict), self._type_args, target.types)))
        if isinstance(target, ClassName) and target.self_name == "object":
            # 0.1起：所有元组均为object类的子类
            return True
        return False

    def has_method(self, name: str) -> bool:
        """元组的析构方法由编译器按元素类型生成（单态化，见.ai_changes/0.1/192）。

        toString（见_get_tuple_to_string_method）同为由编译器生成的方法：
        可渲染的元组才有它，故属性式访问（`t.toString`，漏写括号）能给出
        "方法必须以调用形式出现"的报错而不是"未知属性"。
        """
        if name == "__del__":
            return True
        if name == "toString" and _get_tuple_to_string_method(self) is not None:
            return True
        if name == "__eq__":
            # 值相等（见.ai_changes/0.1/261二.3）：成员都可比较时才有
            return _tuple_can_eq(self)
        if name == "__ne__":
            # 不等（.ai_changes/0.1/262二.6）：与`==`分开判定——成员只有`__ne__`
            # 时元组仍有`!=`（见type_supports_inequality）
            return _tuple_can_ne(self)
        return super().has_method(name)

    def instantiation(self, real_types: dict["GenericArgument", "TypeName"]) -> "TypeName":
        return TupleTypeName(self._src_info, list(map(lambda t: t.instantiation(real_types), self.types)))

    @property
    def methods(self) -> dict[tuple[str, tuple[TypeName, ...]], "MethodName"]:
        """获取方法表。元组的__del__方法为按元素类型生成的析构（单态化）。

        toString同为编译器生成（见_get_tuple_to_string_method）：**可渲染**的元组
        才有它（键写`("toString", (self,))`——接收者占一个形参位置，见开发疑问
        记录195），不可渲染者没有，调用点便报出明确的方法不存在错误。
        """
        result: dict[tuple[str, tuple[TypeName, ...]], MethodName] = dict(self._methods)
        if "__del__" not in map(lambda x: x[0], result.keys()):
            result[("__del__", ())] = _get_tuple_del_method(self)
        if "toString" not in map(lambda x: x[0], result.keys()):
            to_string_method: Optional[MethodName] = _get_tuple_to_string_method(self)
            if to_string_method is not None:
                result[("toString", (self,))] = to_string_method
        # 值相等/不等（见.ai_changes/0.1/261二.3、262二.6）：接收者占形参表首位，
        # 另一值的类型与本元组相同（键与MethodName登记的形状一致）。
        # 两者独立判定：成员只有`__ne__`时元组有`!=`而没有`==`
        for suffix, key_name, supported in (
                (TUPLE_EQ_SUFFIX, "__eq__", _tuple_can_eq(self)),
                (TUPLE_NE_SUFFIX, "__ne__", _tuple_can_ne(self))):
            if not supported:
                continue
            if key_name in map(lambda x: x[0], result.keys()):
                continue
            equality_method: Optional[MethodName] = _get_tuple_equality_method(self, suffix)
            if equality_method is not None:
                result[(key_name, (self, self))] = equality_method
        return result

    @property
    def type_names(self) -> list[str]:
        """
        元组中所有类型的名称。
        """
        return list(map(lambda t: t.name, self.types))

    @property
    def source_name(self) -> str:
        """获取元组类型在报错文本中显示的名称（如(int32, int32)）。

        元组的raw_name是内部C名（viola$collections$Tuple$<成员长度>$<成员名>...），报错文本
        按成员递归改用源码形式（见.ai_changes/0.1/7二.6）。

        逐项取名不写生成器表达式（见.ai_changes/0.1/214五）：嵌套元组类型的这一路
        沿成员递归，实测深达约1000层时以"RecursionError: Stack overflow"崩在
        编译器里（且类型注解语法不经count_nesting，用户拿不到带源位置的诊断）。
        """
        names: list[str] = []
        for type_name in self.types:
            names.append(type_name.source_name)
        return f"({', '.join(names)})"

    @property
    def types(self) -> list[TypeName]:
        """
        元组中的所有类型。
        """
        return self._type_args

    @property
    def used_types(self) -> set["TypeName"]:
        if len(self._type_args) == 0:
            # 无类型实参的元组类型（即unit，见_TypeNameParser.parse）：
            # set.union()不接受空参数表（原先此处抛TypeError: unbound method
            # set.union() needs an argument，用户写`unit;`即可触发——拒绝该写法
            # 的检查在别处，先取used_types的路径（如语句的变量收集）就会崩，
            # 见.ai_changes/0.1/210五）
            return set()
        return set.union(*list(map(lambda t: t.used_types, self._type_args)))


class AutoTypeName(TypeName):
    """
    自动推断类型名称。
    """

    def __init__(self, src_info: SourceInfo) -> None:
        """
        创建自动推断类型名称。
        src_info: 源代码信息。
        """
        super().__init__(src_info, [], "auto", SymbolType.BASE_TYPE)
        self._real_type: Optional[TypeName] = None

    @property
    def c_alloc_name(self) -> str:
        if self._real_type is None:
            raise self._unresolved_error("c_alloc_name")
        return self._real_type.c_alloc_name

    @property
    def c_assigning_name(self) -> str:
        if self._real_type is None:
            raise self._unresolved_error("c_assigning_name")
        return self._real_type.c_assigning_name

    @property
    def c_calling_name(self) -> str:
        if self._real_type is None:
            raise self._unresolved_error("c_calling_name")
        return self._real_type.c_calling_name

    def convertible_to(self, target: "TypeName",
                       symbol_dict: dict[tuple[str, Optional[tuple["TypeName", ...]]], NamedSymbol]) -> bool:
        if self._real_type is None:
            raise self._unresolved_error("convertible_to")
        return self._real_type.convertible_to(target, symbol_dict)

    def instantiation(self, real_types: dict["GenericArgument", "TypeName"]) -> "TypeName":
        if self._real_type is None:
            raise self._unresolved_error("instantiation")
        return self._real_type.instantiation(real_types)

    @property
    def is_generic(self) -> bool:
        if self._real_type is None:
            raise self._unresolved_error("is_generic")
        return self._real_type.is_generic

    @property
    def is_object(self) -> bool:
        if self._real_type is None:
            raise self._unresolved_error("is_object")
        return self._real_type.is_object

    def _unresolved_error(self, property_name: str) -> CompilerException:
        """代理属性在真实类型未推断时的统一报错（见各property的代理说明）。"""
        return CompilerException(
            f"Can not infer type (auto is not resolved, property '{property_name}').",
            self._src_info)

    def set_real_type(self, real_type: TypeName) -> None:
        self._real_type = real_type

    @property
    def short_name(self) -> str:
        if self._real_type is None:
            raise self._unresolved_error("short_name")
        return self._real_type.short_name

    @property
    def used_types(self) -> set["TypeName"]:
        if self._real_type is None:
            raise self._unresolved_error("used_types")
        return self._real_type.used_types


class FunctionTypeName(TypeName):
    """
    函数类型名称。

    C语言层的表示为按签名生成的唯一函数指针typedef（符合C语法）：
        typedef void (*viola$lang$function$S$<参数类型们>$$R$<返回类型们>)(
            <参数0的c_calling_type>, ..., <返回0的c_assigning_type>, ..., listener);
    返回值在C层通过“传入期望赋值的变量的指针，然后解引用赋值”实现，
    因此返回类型使用c_assigning_type（指向返回变量的指针类型）。
    typedef由编译器在模块头文件中生成（带include guard）。
    """

    _IS_ASYNC: bool = False
    # 函数类型C名的结束标记（见_make_c_name）：把函数类型名与"以函数类型为元素
    # 的数组名"区分开，避免两类不同的类型拼出同一个C名
    _C_NAME_END: str = "$$_E"

    def __init__(self, src_info: SourceInfo, args: list[TypeName], returns: list[TypeName],
                 generic_args: Optional[list[str]] = None) -> None:
        """
        创建函数类型名称。
        src_info: 源代码信息。
        args: 参数类型。
        returns: 返回类型。
        generic_args: 泛型参数。
        """
        super().__init__(src_info, [], self._make_c_name(args, returns), SymbolType.FUNCTION)
        self._args: list[TypeName] = args
        self._returns: list[TypeName] = returns
        self._args_tuple: TupleTypeName = TupleTypeName(SourceInfo(""), args)
        self._returns_tuple: TupleTypeName = TupleTypeName(SourceInfo(""), returns)
        self._generic_args: Optional[list[str]] = generic_args
        if isinstance(self._generic_args, list):
            self._generic_args = list(filter(lambda x: x != "", self._generic_args))
        register_function_type(self)

    @staticmethod
    def _c_safe_type_name(t: TypeName) -> str:
        """将类型名转换为合法的C标识符片段。"""
        return sanitize_c_identifier(t.name)

    @classmethod
    def _make_c_name(cls, args: list[TypeName], returns: list[TypeName]) -> str:
        """生成唯一的C类型名（按参数与返回类型签名）。

        末尾的`$$_E`是函数类型名的结束标记：名字由各成分类型名直接拼接而成，
        没有它时"数组的元素是函数类型"与"函数类型的返回值是数组类型"会拼出
        同一个名字（如IntFn[]与(int32)->(int32[])都得到
        viola$lang$function$S$viola$lang$int32$$R$viola$lang$int32$$array），
        表现为C的typedef重定义与类型信息常量重定义（见.ai_changes/0.1/200）。
        结束标记使两类名字分别以`$$array`与`$$_E`收尾，不再相互混淆。
        标记中的`_E`不是数字，故不会被strip_trailing_overload_suffix当作
        重载序号去掉。
        """
        if cls._IS_ASYNC:
            # 异步函数指针的参数为参数元组与返回元组
            prefix: str = "viola$lang$function$A$"
            args_part: str = TupleTypeName(VIOLA_INIT, args).c_alloc_name
            rets_part: str = TupleTypeName(VIOLA_INIT, returns).c_alloc_name
        else:
            prefix = "viola$lang$function$S$"
            args_part = "$".join(map(FunctionTypeName._c_safe_type_name, args))
            rets_part = "$".join(map(FunctionTypeName._c_safe_type_name, returns))
        return prefix + args_part + "$$R$" + rets_part + cls._C_NAME_END

    @property
    def args(self) -> list[TypeName]:
        """
        获取参数类型。
        """
        return self._args

    @property
    def arg_names(self) -> list[str]:
        """
        获取参数类型的名称。
        """
        return list(map(lambda t: t.raw_name, self._args))

    @property
    def c_typedef_text(self) -> str:
        """获取函数指针typedef文本（用于生成到模块头文件中）。"""
        if len(self._args) == 0:
            args_text = ""
        else:
            args_text = ", ".join(map(lambda t: t.c_calling_name, self._args))
        if len(self._returns) == 0:
            returns_text = ""
        else:
            returns_text = ", ".join(map(lambda t: t.c_assigning_name, self._returns))
        params: str = ", ".join(filter(lambda x: x != "", [args_text, returns_text, LISTENER_T + " *"]))
        return "\n".join([
            f"#ifndef _VIOLA_FUNC_T_{self.name}",
            f"#define _VIOLA_FUNC_T_{self.name}",
            f"typedef void (*{self.name})({params});",
            "#endif"
        ])

    def as_header(self, func_name: str) -> str:
        """
        转换为头文件中的声明。
        """
        if len(self._args) == 0:
            args_text = ""
        else:
            args_text = ", ".join(map(lambda t: t.c_calling_name, self._args))
        if len(self._returns) == 0:
            returns_text = ""
        else:
            returns_text = ", ".join(map(lambda t: t.c_assigning_name, self._returns))
        return f"void {func_name}({', '.join(filter(lambda x: x != "", [args_text, returns_text, LISTENER_T + ' *']))})"

    @property
    def c_alloc_name(self) -> str:
        raise CompilerException("Can't allocate function type.", self._src_info)

    @property
    def c_assigning_name(self) -> str:
        # 函数类型的值以Function结构体表示；返回值槽为指向Function的指针
        return f"{FUNCTION_T} **"

    @property
    def c_calling_name(self) -> str:
        # 函数类型的值（参数、变量）在C层为Function结构体指针
        return f"{FUNCTION_T} *"

    def c_calling_name_with_var(self, var_name: str) -> str:
        """
        函数类型变量声明。
        """
        return f"{FUNCTION_T} *{var_name}"

    @property
    def call_ptr_cast_text(self) -> str:
        """获取按本签名直接调用普通函数时使用的函数指针类型转换文本。

        形如：void (*)(参数c_calling_name..., 返回c_assigning_name..., Listener *)
        与sync_ptr_cast_text的区别是不含末尾的捕获环境形参：虚方法槽位中存放的
        是普通函数（见.ai_changes/0.1/161）。
        """
        if len(self._args) == 0:
            args_text: str = ""
        else:
            args_text = ", ".join(map(lambda t: t.c_calling_name, self._args))
        if len(self._returns) == 0:
            returns_text: str = ""
        else:
            returns_text = ", ".join(map(lambda t: t.c_assigning_name, self._returns))
        params: str = ", ".join(filter(lambda x: x != "", [args_text, returns_text, LISTENER_T + " *"]))
        return f"void (*)({params})"

    @property
    def sync_ptr_cast_text(self) -> str:
        """通过Function结构体syncPtr调用时使用的函数指针类型转换文本。

        形如：void (*)(参数c_calling_name..., 返回c_assigning_name..., Listener *, void *)
        末尾的void *为捕获环境参数（无捕获的静态函数包装入口会忽略它）。
        """
        if len(self._args) == 0:
            args_text: str = ""
        else:
            args_text = ", ".join(map(lambda t: t.c_calling_name, self._args))
        if len(self._returns) == 0:
            returns_text: str = ""
        else:
            returns_text = ", ".join(map(lambda t: t.c_assigning_name, self._returns))
        params: str = ", ".join(filter(lambda x: x != "", [args_text, returns_text, LISTENER_T + " *", "void *"]))
        return f"void (*)({params})"

    @property
    def async_ptr_cast_text(self) -> str:
        """通过Function结构体asyncPtr调用时使用的函数指针类型转换文本。

        形如：void (*)(参数元组（含末尾捕获元素）*, 返回元组*, Listener *)
        """
        args_tuple_name: str = TupleTypeName(self._src_info, self._args + [VOID_PTR]).c_calling_name
        returns_tuple_name: str = TupleTypeName(self._src_info, self._returns).c_calling_name
        return f"void (*)({args_tuple_name}, {returns_tuple_name}, {LISTENER_T} *)"

    def convertible_to(self, target: "TypeName",
                       symbol_dict: dict[tuple[str, Optional[tuple[TypeName, ...]]], NamedSymbol]) -> bool:
        if isinstance(target, FunctionTypeName):
            return (self._args_tuple.convertible_to(target._args_tuple, symbol_dict) and
                    self._returns_tuple.convertible_to(target._returns_tuple, symbol_dict))
        if isinstance(target, ClassName) and target.name == FunctionTypeClsName.name:
            # Function（viola.lang.function.Function）是函数值的通用类型：
            # 手册"函数值"一节规定，所有函数作为值使用时都被封装为该结构体，
            # 故任何函数类型都可以赋给它，C层表示完全相同（Function结构体指针，
            # 见c_calling_name，见.ai_changes/0.1/204五）。反向不成立：Function
            # 变量没有到具体函数类型的转换，按函数类型调用它需要先转换（暂未实现）。
            return True
        return False

    @property
    def generic_args(self) -> Optional[list[GenericArgument]]:
        """
        获取泛型参数。
        """
        return list(map(lambda t: GenericArgument(self._src_info, t),
                        self._generic_args)) if self._generic_args is not None else None

    @property
    def generic_args_str(self) -> Optional[list[str]]:
        """
        获取泛型参数的名称。
        """
        return self._generic_args

    def instantiation(self, real_types: dict["GenericArgument", "TypeName"]) -> "FunctionTypeName":
        # 始终创建新类型，替换所有参数和返回值中的泛型参数
        new_args = list(map(lambda t: t.instantiation(real_types), self._args))
        new_returns = list(map(lambda t: t.instantiation(real_types), self._returns))
        if new_args == self._args and new_returns == self._returns:
            # 形参/返回类型里没有出现被替换的泛型参数时，参数本身不变，但**类型
            # 参数表**仍要去掉已替换的项：泛型类的**静态**泛型方法只用到方法
            # 自身的参数（`static fn make::<U>(U x) -> (U r)`），类参数T不在签名
            # 里，原先这里直接返回self，实例模板的类型参数表仍是[T, U]——生成
            # 实例时按"U一个实参"调用报`expects 2 type arguments, but 1 given`
            # （见.ai_changes/0.1/256五·D3）。非静态方法因接收者随类替换而走到下面
            # 的新建分支，故只有静态方法命中。
            if self._generic_args is None:
                return self
            real_type_names: list[str] = list(map(lambda t: t.name, real_types))
            remaining: list[str] = list(
                filter(lambda t: t not in real_type_names, self._generic_args))
            if remaining == self._generic_args:
                return self
            result = FunctionTypeName(self._src_info, new_args, new_returns)
            result._generic_args = remaining
            return result
        result = FunctionTypeName(self._src_info, new_args, new_returns)
        if self._generic_args is not None:
            real_type_names: list[str] = list(map(lambda t: t.name, real_types))
            result._generic_args = list(filter(lambda t: t not in real_type_names, self._generic_args))
        return result

    def instantiation_func_t(self, real_types: list[TypeName]) -> "FunctionTypeName":
        """
        完全实例化。
        real_types: 类型实参。
        """
        if self._generic_args is None:
            raise CompilerException("This function type is not generic.", self._src_info)
        if len(real_types) != len(self._generic_args):
            # 正常路径上调用点（GenericCall与SymbolTable.get_generic_func_instance）
            # 已按函数名报出同样的错误；此处是兜底，报错文本保持一致
            # （见.ai_changes/0.1/203一.10）
            raise CompilerException(
                type_args_count_message("Function type", self.source_name,
                                        len(self._generic_args), len(real_types)),
                self._src_info)
        generic_dict = dict(zip(map(lambda t: GenericArgument(self._src_info, t), self._generic_args), real_types))
        return FunctionTypeName(
            self._src_info,
            list(map(lambda t: t.instantiation(generic_dict), self._args)),
            list(map(lambda t: t.instantiation(generic_dict), self._returns))
        )

    @property
    def is_object(self) -> bool:
        """函数值按对象管理生存期：C层为带引用计数的Function结构体指针。

        作为值使用的函数（静态函数与闭包）都封装为该结构体，释放由运行库的
        固定入口完成（见.ai_changes/0.1/195）。函数类型的形参仍是借用的：实参由
        调用方持有、被调方不释放（形参不在函数体内声明的变量之列）。
        """
        return True

    @property
    def is_generic(self) -> bool:
        return self._generic_args is not None and len(self._generic_args) > 0

    @property
    def raw_name(self) -> str:
        return f"({', '.join(map(lambda t: t.raw_name, self._args))}) -> ({', '.join(map(lambda t: t.raw_name, self._returns))})"

    @property
    def source_name(self) -> str:
        """获取函数类型在报错文本中显示的名称（如(int32) -> (int32)）。

        raw_name已是源码形式（见上），但其中的成员按各自的raw_name给出，
        成员是数组等复合类型时会显示内部C名，故此处按成员的source_name递归
        给出（见.ai_changes/0.1/7二.6）。
        """
        return f"({', '.join(t.source_name for t in self._args)}) -> " \
               f"({', '.join(t.source_name for t in self._returns)})"

    @property
    def returns(self) -> list[TypeName]:
        """
        获取返回类型列表。
        """
        return self._returns

    @property
    def short_name(self) -> str:
        return "obj"

    @property
    def used_types(self) -> set["TypeName"]:
        return self._args_tuple.used_types | self._returns_tuple.used_types


class AsyncFuncTypeName(FunctionTypeName):
    """
    异步函数类型。

    C语言层的表示为按签名生成的唯一函数指针typedef，
    参数为参数元组与返回元组（与编译器生成的异步包装函数一致）。
    """

    _IS_ASYNC: bool = True

    def __init__(self, src_info: SourceInfo, args: list[TypeName], returns: list[TypeName],
                 generic_args: Optional[list[str]]) -> None:
        """
        创建异步函数类型名称。
        src_info: 源代码信息。
        args: 参数类型。
        returns: 返回类型。
        generic_args: 泛型参数。
        """
        super().__init__(src_info, args, returns, generic_args)

    @property
    def _tuple_c_names(self) -> tuple[str, str]:
        """获取参数元组与返回元组的C类型名称。"""
        return (
            TupleTypeName(self._src_info, self._args).c_calling_name,
            TupleTypeName(self._src_info, self._returns).c_calling_name
        )

    @property
    def c_typedef_text(self) -> str:
        """获取异步函数指针typedef文本（参数为参数元组与返回元组）。"""
        args_tuple_name, returns_tuple_name = self._tuple_c_names
        params: str = ", ".join(filter(lambda x: x != "", [args_tuple_name, returns_tuple_name, LISTENER_T + " *"]))
        return "\n".join([
            f"#ifndef _VIOLA_FUNC_T_{self.name}",
            f"#define _VIOLA_FUNC_T_{self.name}",
            f"typedef void (*{self.name})({params});",
            "#endif"
        ])

    def as_header(self, func_name: str) -> str:
        args_tuple_name, returns_tuple_name = self._tuple_c_names
        return f"void {func_name}({args_tuple_name}, {returns_tuple_name}, {LISTENER_T} *)"

    @property
    def c_assigning_name(self) -> str:
        return f"{self.name} *"

    @property
    def c_calling_name(self) -> str:
        return f"{self.name} "

    def c_calling_name_with_var(self, var_name: str) -> str:
        return f"{self.name} {var_name}"

    @classmethod
    def from_function_type_name(cls, function_type_name: FunctionTypeName) -> "AsyncFuncTypeName":
        """
        从同步函数类型创建异步函数类型。
        """
        return cls(function_type_name._src_info, function_type_name.args, function_type_name.returns,
                   function_type_name.generic_args_str)


class ClosureTypeName(FunctionTypeName):
    """
    闭包类型名称。
    """

    def __init__(self, src_info: SourceInfo, args: list[TypeName], returns: list[TypeName]) -> None:
        """
        创建闭包类型名称。
        src_info: 源代码信息。
        args: 参数类型。
        returns: 返回类型。
        """
        super().__init__(src_info, args, returns)

    @property
    def c_alloc_name(self) -> str:
        return f"{CLOSURE_T} "

    @property
    def c_assigning_name(self) -> str:
        return f"{CLOSURE_T} **"

    @property
    def c_calling_name(self) -> str:
        return f"{CLOSURE_T} *"

    def c_calling_name_with_var(self, var_name: str) -> str:
        return f"{CLOSURE_T} *{var_name}"

    @property
    def is_object(self) -> bool:
        return True


class EnumName(TypeName):
    """
    枚举名称。
    """

    def __init__(self, src_info: SourceInfo, namespace: list[NamespaceName], name: str, based_type: TypeName) -> None:
        """
        创建枚举名称。
        src_info: 源代码信息。
        namespace: 命名空间。
        name: 枚举类型名称。
        based_type: 枚举类型所基于的类型。
        """
        super().__init__(src_info, namespace, name, SymbolType.ENUM)
        self._based_type: TypeName = based_type
        # 枚举成员（如Color.RED）：按名称登记的全局变量，
        # 供AttrOp以静态属性的方式解析（见.ai_changes/0.1/160）
        self._properties: dict[str, VariableName] = {}
        # 成员的初值表达式与其"可直接写进C静态初始化器"的文本
        # （见definition.EnumDef与.ai_changes/0.1/254五·255.6）：字面量成员按
        # C静态初始化输出，模块初始化期的任何读取（模块级初值、静态属性初值、
        # 默认形参、其它枚举成员初值）都在任何__global__代码之前就见到值，
        # 不再受"赋值在源码位置才执行"的顺序影响。表达式按成员名存放，
        # 文本缓存为None表示"已解析但不可静态初始化"。
        self._constant_expressions: dict[str, object] = {}
        self._constant_texts: dict[str, Optional[str]] = {}

    @property
    def based_type(self) -> TypeName:
        """
        获取该枚举类型所基于的类型。
        """
        return self._based_type

    def add_property(self, prop: VariableName) -> None:
        """登记一个枚举成员。

        幂等（见.ai_changes/0.1/236五的D2）：定义模块里同一成员会被登记两次——
        符号表条目（_read_enum_decl，登记的C名供导入方使用）与ADD_ENUM命令
        （EnumDef.add_enum，生成成员的初始化代码），两条路径构造的C名相同
        （`<模块>$<枚举>$<成员>`），此处按同名同C名幂等返回；同名但C名不同
        （真正的重名定义）仍照常报错。
        """
        existing: Optional[VariableName] = self._properties.get(prop.self_name)
        if existing is not None:
            if existing.name == prop.name:
                return
            raise CompilerException(f"Enum item {prop.self_name} already exists.", prop.src_info)
        self._properties[prop.self_name] = prop

    @property
    def properties(self) -> dict[str, VariableName]:
        """获取枚举成员表（成员名 -> 成员变量名）。"""
        return self._properties

    def set_constant_expression(self, item: str, expr: object) -> None:
        """登记枚举成员的初值表达式（供静态初始化文本解析，见definition.EnumDef）。"""
        self._constant_expressions[item] = expr

    def constant_expression(self, item: str) -> Optional[object]:
        """获取枚举成员的初值表达式；不是本枚举定义的成员时返回None。"""
        return self._constant_expressions.get(item)

    def has_constant_text(self, item: str) -> bool:
        """判断该成员的静态初始化文本是否已解析过（含解析为不可静态初始化）。"""
        return item in self._constant_texts

    def constant_text(self, item: str) -> Optional[str]:
        """获取成员的静态初始化文本（None表示不可静态初始化）。"""
        return self._constant_texts.get(item)

    def set_constant_text(self, item: str, text: Optional[str]) -> None:
        """缓存成员的静态初始化文本（None表示已确认不可静态初始化）。"""
        self._constant_texts[item] = text

    def clear_constant_texts(self) -> None:
        """清空静态初始化文本缓存（表达式优化后调用，见EnumDef.optimize）。"""
        self._constant_texts.clear()

    @property
    def c_alloc_name(self) -> str:
        return self._based_type.c_alloc_name

    @property
    def c_assigning_name(self) -> str:
        return self._based_type.c_assigning_name

    @property
    def c_calling_name(self) -> str:
        return self._based_type.c_calling_name

    def convertible_to(self, target: "TypeName",
                       symbol_dict: dict[tuple[str, Optional[tuple[TypeName, ...]]], NamedSymbol]) -> bool:
        if isinstance(target, EnumName):
            # 枚举之间按名称判断：基于类型相同的不同枚举是不同类型
            return self.name == target.name
        return self._based_type.convertible_to(target, symbol_dict)

    @property
    def is_generic(self) -> bool:
        return False

    @property
    def short_name(self) -> str:
        return self._based_type.short_name

    @property
    def used_types(self) -> set["TypeName"]:
        return {self._based_type}


def enum_normalized_type(t: TypeName) -> TypeName:
    """取类型在"重载排序视角"下的写法：枚举类型剥到其基于类型（见.ai_changes/0.1/237二.5）。

    枚举类型的值在C层即其基于类型（见手册"枚举"），故枚举实参按基于类型参与
    重载排序：基于int32的枚举实参在`pick(int32)`/`pick(int64)`两个候选之间
    应选中前者，而按原判据（枚举类型名≠int32）一个精确匹配都选不出、只能报
    `Ambiguous call`。

    只用于**重载排序的精确匹配判据**（find_functions的第二层精确匹配与
    _prefer_exact_types的第二层），**不**并入same_arithmetic_type：后者还服务于
    算术运算的类型检查（见.ai_changes/0.1/227），"枚举与整型是否同一个算术类型"
    不该因本规则而改变。非枚举类型原样返回；枚举的基于类型允许层层书写
    （见_read_enum_decl），故循环剥到非枚举为止——基于类型不同的两个枚举
    因而仍互不相等。
    """
    while isinstance(t, EnumName):
        t = t.based_type
    return t


# 函数值（闭包）声明的名称前缀：函数值的sq表达式由符号表匿名计数器命名
# （见compiler_vm.__make_anonymous_decl与SymbolTable.get_counter），
# 用户标识符中不含'$'，故带该前缀的函数声明只可能是函数值。
FUNCTION_VALUE_NAME_PREFIX: str = "$$_"


class FunctionValueDefaultParams(dict):
    """函数值（闭包）的默认形参表。

    函数值的sq表达式不登记默认形参名（默认形参名的登记点在具名函数的声明处），
    故该表恒为空（见.ai_changes/0.1/205）。成员测试是"这一形参是否登记了默认值"的
    查询：函数值一旦被查询，就说明源码里给函数值的形参写了默认值。函数值按它
    自己的函数类型调用（C层是对函数指针的直接调用，实参个数由该函数类型固定，
    少传实参生成的C代码编译不过），没有"省略实参就取默认值"的余地，默认值永远
    不会被求值——故在此报明确的编译期错误，而不是把它当作无默认值的形参放行
    （放行的结果是实参个数不匹配的C代码），也不是落到原先的
    InternalCompilerException（见.ai_changes/0.1/205第2项）。
    """

    def __init__(self, src_info: SourceInfo) -> None:
        """
        创建函数值的默认形参表。
        src_info: 源代码信息。
        """
        super().__init__()
        self._src_info: SourceInfo = src_info

    def __contains__(self, param_name: object) -> bool:
        raise CompilerException(
            f"Default value of parameter '{param_name}' is not supported for function values: "
            f"a function value is called with exactly the parameters of its function type, "
            f"so a default value would never be used.",
            self._src_info)


class FunctionName(GlobalVariableName):
    """
    函数名称。
    """

    def __init__(self, src_info: SourceInfo, namespace: list[NamespaceName], name: str, t: FunctionTypeName,
                 arg_names: list[str], ret_names: list[str], export: bool, is_method: bool = False,
                 is_native: bool = False, source_namespace: Optional[list[NamespaceName]] = None,
                 source_self_name: str = "", is_c_part_body: bool = False) -> None:
        """
        创建函数名称。
        src_info: 源代码信息。
        namespace: 命名空间。
        name: 函数名。
        t: 函数类型。
        arg_names: 参数名称。
        ret_names: 返回值名称。
        export: 是否导出。
        is_method: 是否为方法。
        is_native: 是否为运行库提供的原生函数（编译器不生成其实现，调用时附加$sync后缀）。
        is_c_part_body: 函数体是否为C代码（`cpart sq`，见.ai_changes/0.1/231二.6）。
            这类函数**既不**由被调方归还槽位旧值（编译器不生成它的归还代码），
            **也不**像原生函数那样由运行期约定接管，故调用点必须自己归还
            （见statement.AssignStmt._value_returns_slot_to_callee）。
        source_namespace: 声明处的命名空间（见source_qualified_name）；缺省时按namespace。
        source_self_name: 声明处的自身名（见source_qualified_name）；缺省时按raw_name。

        形参名与返回值名同样是生成的C代码里的标识符（形参与返回值为C函数
        形参表里的名字，见as_define_name/as_declare），故与C关键字同名时改名
        （见mangle_c_keyword与.ai_changes/0.1/209二.7）。改名后列表即"C名表"：
        形参符号、函数体的参数解包、异步包装对同步函数的调用文本都由它派生，
        故各处一致；用户书写的关键字实参名以同一改名规则与之对齐（见
        SymbolTable.find_functions/find_methods）。
        """
        super().__init__(src_info, namespace, name, t)
        if len(arg_names) != len(t.args):
            raise CompilerException("Invalid number of arguments.", self._src_info)
        self._arg_names: list[str] = [mangle_bare_c_name(n) for n in arg_names]
        self._ret_names: list[str] = [mangle_bare_c_name(n) for n in ret_names]
        self._export: bool = export
        self._default_params: dict[str, GlobalVariableName] = {}
        self._arg_types: dict[str, TypeName] = {k: v for k, v in zip(self._arg_names, t.args)}
        self._kw_type = SymbolType.FUNCTION
        self._is_method = is_method
        self._is_native: bool = is_native
        # 函数体是C代码（`cpart sq`，见.ai_changes/0.1/231二.6与is_c_part_body）
        self._is_c_part_body: bool = is_c_part_body
        # 声明处的源码名（见source_qualified_name）：显式C名的原生声明（`= cpart sq
        # "<C名>"`）用C名充当name，用户书写的声明名会丢失，报错文本里因而出现
        # viola$io$print$print这样的C名；声明处记下这两个值供诊断还原
        # （见.ai_changes/0.1/221二.8）。其余声明不记（按raw_name还原即可）
        self._source_namespace: Optional[list[NamespaceName]] = source_namespace
        self._source_self_name: str = source_self_name
        # 模块级访问修饰符（0.1起，默认public）
        self._modifier: Modifier = Modifier.PUBLIC

    def replace_return_types(self, ret_types: list[TypeName]) -> None:
        """以推断后的返回类型重建函数类型（闭包auto返回槽的回填，见.ai_changes/0.1/81）。

        仅用于匿名闭包的auto返回（第276轮）：函数体完成、auto返回槽已按体内
        首次赋值的表达式类型推断为具体类型后，把签名里的auto替换为推断结果，
        使闭包值类型（FunctionTypeName）与生成的C签名一致。形参表不变。
        """
        self._type = FunctionTypeName(self._src_info, list(self._type.args), list(ret_types))

    @property
    def modifier(self) -> Modifier:
        """
        获取该函数的模块级访问修饰符。
        """
        return self._modifier

    @modifier.setter
    def modifier(self, value: Modifier) -> None:
        """
        设置该函数的模块级访问修饰符。
        """
        self._modifier = value

    @property
    def arg_names(self) -> list[str]:
        """
        获取参数名称。
        """
        return self._arg_names

    @property
    def arg_types(self) -> list[TypeName]:
        """
        获取参数类型。
        """
        return self.type.args

    @property
    def arg_types_dict(self) -> dict[str, TypeName]:
        """
        获取从参数名称到参数类型的字典。
        """
        return self._arg_types

    @property
    def args(self) -> list[LocalVariableName]:
        """
        获取参数列表。
        """
        return list(map(lambda t, x: LocalVariableName(self._src_info, x, t), self.type.args, self._arg_names))

    def as_async(self) -> "FunctionName":
        """
        转换为异步函数。
        """
        return AsyncFuncName.from_function_name(self)

    def as_declare(self) -> str:
        """转换为声明（原型**不写形参名**，见.ai_changes/0.1/253二.4）。

        头文件里的原型原先带形参名。`from 模块 import *`后，被导入类的头文件会
        发出`#define Foo helper$Foo`这类"源码名 -> C名"的映射宏（供cpart按裸名
        引用导入名），原型里的同名形参`Foo`因而被宏改写为`helper$Foo`：单个原型
        尚可（形参名在原型作用域内），但同一原型里**后面的**`helper$Foo`类型引用
        会被这个形参名遮蔽（C报`must use 'struct' tag to refer to type
        'helper$Foo'`）；函数定义处更糟——形参名进入函数作用域，整个函数体的类型
        引用都失效（探针agExpl252B/m02/m03/m05/s20）。C允许函数原型省略形参名，
        且形参名对调用约定没有意义，故这里一律省略：生成的头文件不再受这些宏
        影响。C关键字改名（`long$c`）与宏的关系不受影响——本方法仍输出类型。
        """
        # 若类型参数含未实例化的泛型，返回注释占位
        for t in self.type.args:
            if isinstance(t, GenericArgument):
                return f"// GENERIC FUNCTION {self._name}"
        for t in self.type.returns:
            if isinstance(t, GenericArgument):
                return f"// GENERIC FUNCTION {self._name}"
        args_text = ", ".join(map(lambda t: t.c_calling_name, self.type.args))
        returns_text = ", ".join(map(lambda t: t.c_assigning_name, self.type.returns))
        return f"void {self.name}({', '.join(filter(lambda x: x != '', [args_text, returns_text, LISTENER_T + ' *listener']))})"

    def as_define_name(self) -> str:
        """
        转换为定义时的名称。
        定义与声明保持一致：参数为c_calling_name类型、返回值为c_assigning_name
        类型（输出指针）的形参，最后是listener。形参名与函数体内的引用一致。
        """
        args_text: str = ", ".join(list(map(
            lambda t, x: f"{t.c_calling_name} {x}", self.type.args, self._arg_names)))
        rets_text: str = ", ".join(list(map(
            lambda t, x: f"{t.c_assigning_name} {x}", self.type.returns, self._ret_names)))
        params: list[str] = list(filter(lambda x: x != "", [args_text, rets_text, f"{LISTENER_T} *listener"]))
        return "void " + self._name + "(" + ", ".join(params) + ")"

    def as_define_name_raw(self) -> str:
        """
        转换为定义时的名称（与as_define_name相同，保留以兼容cpart函数）。
        """
        return self.as_define_name()

    def as_method(self, cls: ClassName) -> "MethodName":
        """
        转换为方法。
        """
        # noinspection PyUnresolvedReferences
        return cls.methods[self._name, tuple(self._type.args)]

    def as_sync(self) -> "FunctionName":
        """
        转换为同步函数。
        """
        # 声明处的源码名一并带过去（见source_qualified_name）：同步化会改name
        # （加$sync后缀），不带过去会让报错文本退回内部名（见.ai_changes/0.1/221二.8）。
        # is_method/is_native仍按本方法的既有口径不传（维持原行为）
        return FunctionName(self._src_info, self._namespace, self._self_name + "$sync", self.type, self._arg_names,
                            self._ret_names, self._export,
                            source_namespace=self._source_namespace,
                            source_self_name=self._source_self_name)

    def as_tuple(self) -> GlobalVariableName:
        """
        转换为同步函数和异步函数组成的元组。
        """
        t = TupleTypeName(self._src_info, [self.type, self.type])
        name: str = f"{self._self_name}$tuple"
        return GlobalVariableName(self._src_info, self._namespace, name, t)

    def as_type_name_pair(self) -> str:
        """
        转换为变量声明。
        """
        self._type: FunctionTypeName
        # noinspection PyUnresolvedReferences
        return self._type.c_calling_name_with_var(self._name)

    @property
    def default_params(self) -> dict[str, GlobalVariableName]:
        """
        获取参数默认值。

        函数值的声明（名称由符号表匿名计数器给出，见FUNCTION_VALUE_NAME_PREFIX）
        不登记默认形参名，返回的查询表为空且其成员测试直接报错（见
        FunctionValueDefaultParams，见.ai_changes/0.1/205第2项）：函数值的形参不支持
        默认值，这一判定放在查询表上，使函数值作为"省略实参不取默认值"的场合
        （无默认值的函数值）不受影响。
        """
        if self._self_name.startswith(FUNCTION_VALUE_NAME_PREFIX):
            return FunctionValueDefaultParams(self._src_info)
        return self._default_params

    @property
    def export(self) -> bool:
        """
        获取该函数是否导出。
        """
        return self._export

    def instantiation(self, new_name: str, t: dict["GenericArgument", TypeName]) -> "FunctionName":
        new_type: FunctionTypeName = self.type.instantiation(t)
        # 声明处的源码名透传（见source_qualified_name）：实例化会改name（加实例序号），
        # 不带过去会让实例的诊断文本退回内部名（见.ai_changes/0.1/221二.8）
        # "是方法"与"实现由运行库/C给出"的标记随之保留（第258轮补齐）：原先
        # 新构造的FunctionName一律按普通函数处理，泛型类实例上的方法因此丢掉
        # is_method——模块级前向调用检查把它当成普通函数（可能误报），方法入口
        # 的线程所有权检查同样认不出它是实例方法（泛型wrapper实例的方法因而
        # 没有所有权守卫，探针probe_owner2实测）。
        result: FunctionName = FunctionName(self._src_info, self._namespace,
                                            self._unqualified_name(new_name),
                                            new_type, self._arg_names, self._ret_names, self._export,
                                            is_method=self._is_method, is_native=self._is_native,
                                            source_namespace=self._source_namespace,
                                            source_self_name=self._source_self_name,
                                            is_c_part_body=self._is_c_part_body)
        self._rebuild_default_params_for_instance(result)
        return result

    def _rebuild_default_params_for_instance(self, result: "FunctionName") -> None:
        """把本函数（模板）的默认形参按实例重建到result上（见.ai_changes/0.1/219二.1的相机修正）。

        泛型函数的实例是**独立的函数**：默认值也是每个实例自己的全局变量。
        原先实例化只重建了形参表与类型，`_default_params`留空，于是调用点按
        实例名查不到默认值，`gfun::<int>(3)`这样省略默认实参的调用报
        "Missing argument <名> for function <函数>, and it has no default value."
        （见scratch_M219/x1_iso2）。与MethodName.instantiation_full同一口径
        （那里的注释："带默认值的形参按实例重建"），只是函数名本身已含实例序号，
        重建出的C名（`<模块>$<实例名>$default$<形参名>`）天然按实例区分，
        故不再改名，跨模块也保持唯一（头文件里的extern按这个C名给出）。

        只在实例的类型**已完全具体**时重建：伪实例（类型实参仍含泛型参数，
        如泛型函数体内对同类泛型函数的调用）不生成C代码，重建会让调用点
        引用一个永不生成的全局变量。

        **方法同样处理**（见.ai_changes/0.1/222任务D2）：泛型类实例上的非泛型方法，
        其默认值也要按实例重建——定义侧的声明（SqDef.instantiation里经
        `_method_decl.as_function().instantiation(实例方法名)`得到）正是走本方法，
        原先按`self._is_method`直接返回，实例的默认形参表因而为空：调用点按
        "省略的形参必须带默认值"把方法筛掉（见find_methods，`box.defd()`报
        Method not found），定义侧也不生成存储。C名按本方法（result）自己的名字
        给出（`<方法C名>$default$<形参>`），而调用点一侧由MethodName.set_cls把
        重建出的默认形参改成同一口径，两处名称由此一致。泛型**方法**的实例仍由
        MethodName.instantiation_full按实例名改名（那里的口径是`<实例自身名>$$default$<形参>`），
        它在自己的步骤里对同一批形参再set_default_params并rename，最终名不与本
        方法冲突；模板用例generic_method（`box.repeat::<string>("text")`省略times
        取默认值5）覆盖该路径。

        只在实例的类型**已完全具体**时重建：伪实例（类型实参仍含泛型参数）不生成
        C代码，重建会让调用点或定义引用一个永不生成的全局变量。
        """
        if len(self._default_params) == 0 or not type_is_fully_concrete(result.type):
            return
        result.set_default_params(list(self._default_params.keys()))

    def _unqualified_name(self, new_name: str) -> str:
        """把可能是完整C名的名称还原为自身名（不含命名空间前缀）。

        本方法的new_name参数按"自身名"解释（命名空间由符号自身的_namespace补全），
        而调用方常直接传入.name——完整C名。此类调用会使命名空间被重复拼接
        （main$inc$_0 -> main$main$inc$_0、viola$util$functools$map$_0$_0 ->
        viola$util$functools$viola$util$functools$map$_0$_0）：泛型函数体内引用
        本模块函数、以及经由模块别名调用泛型函数时，调用点的C名与定义处不一致，
        链接时报未定义符号（见.ai_changes/0.1/195）。此处对已带本符号命名空间
        前缀的名称做还原，使传入完整名与传入自身名等价。
        """
        prefix: str = "$".join(n.name for n in self._namespace)
        if prefix != "" and new_name.startswith(prefix + "$"):
            return new_name[len(prefix) + 1:]
        return new_name

    def instantiation_full(self, new_name: str, real_types: list[TypeName]) -> "FunctionName":
        """
        完全实例化这一函数声明。
        new_name: 函数的新名称。
        real_types: 类型实参。
        """
        new_type: FunctionTypeName = self.type.instantiation_func_t(real_types)
        # 声明处的源码名透传（同instantiation，见source_qualified_name与.ai_changes/0.1/221二.8）
        result: FunctionName = FunctionName(self._src_info, self._namespace, new_name,
                                            new_type, self._arg_names, self._ret_names, self._export,
                                            is_method=self._is_method, is_native=self._is_native,
                                            source_namespace=self._source_namespace,
                                            source_self_name=self._source_self_name,
                                            is_c_part_body=self._is_c_part_body)
        # 默认形参随实例重建（与instantiation同一口径，见_rebuild_default_params_for_instance）
        self._rebuild_default_params_for_instance(result)
        return result

    @property
    def is_method(self) -> bool:
        """
        获取该函数是否为方法。
        """
        return self._is_method

    @property
    def is_native(self) -> bool:
        """
        获取该函数是否为运行库提供的原生函数。
        """
        return self._is_native

    @property
    def is_c_part_body(self) -> bool:
        """函数体是否为C代码（`cpart sq`，见.ai_changes/0.1/231二.6）。

        这类函数的槽位由用户书写的C代码写入，**没有**编译器生成的旧值归还代码，
        故调用点按"被调方不归还"处理（与原生函数同侧，见is_native）。
        """
        return self._is_c_part_body

    @property
    def ret_names(self) -> list[str]:
        """
        获取该函数返回值的名称。
        """
        return self._ret_names

    @property
    def ret_types(self) -> list[TypeName]:
        """
        获取该函数返回值的类型。
        """
        return self.type.returns

    def set_default_params(self, default_param_names: list[str]) -> None:
        """
        将一部分参数设置为带有默认值的参数。

        名称以同样的改名规则对齐_arg_names（形参名是C关键字时_arg_names已改名，
        见.ai_changes/0.1/209二.7），使"按名找默认值"的查找与形参表保持一致。
        """
        default_param_names: list[str] = list(filter(lambda x: x.strip() != "", default_param_names))
        default_param_names = [mangle_bare_c_name(n) for n in default_param_names]
        not_in_args: list[str] = list(filter(lambda n: n not in self._arg_names, default_param_names))
        if len(not_in_args) != 0:
            raise CompilerException(f"{', '.join(not_in_args)} not in arguments.", self._src_info)
        for name in default_param_names:
            # noinspection PyUnresolvedReferences
            var_type: TypeName = self._type.args[self._arg_names.index(name)]
            self._default_params[name] = GlobalVariableName(self._src_info, self.as_namespace(), "$default$" + name,
                                                            var_type)

    @property
    def source_namespace(self) -> list[NamespaceName]:
        """获取声明处的命名空间（见source_qualified_name）。

        显式C名的原生声明（`= cpart sq "<C名>"`）在符号表里以空命名空间+C名构造
        （C名须与运行库的.c文件路径一致，见_read_func_decl），故声明处的命名空间
        要单独记录；其余声明与符号自身的命名空间一致。
        """
        if self._source_namespace is not None and self._source_self_name != "":
            return self._source_namespace
        return self._namespace

    @property
    def source_qualified_name(self) -> str:
        """获取声明处的限定源码名（带命名空间、不带重载序号），如viola.io.print。

        与source_name的区别：source_name是"报错文本里显示的名称"（可能按当前
        符号表去掉命名空间前缀，见display_function_name），本属性给出带命名空间的
        完整源码名，供显示层按同一判据决定是否保留前缀。

        有声明名记录（见_read_func_decl的显式C名分支）时用它拼；否则按raw_name
        还原——函数的raw_name是带命名空间的限定名，末尾的重载/实例序号由
        strip_trailing_overload_suffix去掉（见.ai_changes/0.1/221二.8）。
        """
        if self._source_self_name != "":
            namespace: list[NamespaceName] = self._source_namespace if self._source_namespace is not None \
                else self._namespace
            names: list[str] = [n.name for n in namespace]
            return ".".join([*names, self._source_self_name]) if len(names) > 0 else self._source_self_name
        return strip_trailing_overload_suffix(self.raw_name)

    @property
    def source_name(self) -> str:
        """获取函数在报错文本中显示的名称（去掉名称末尾的重载序号）。

        函数声明的名称一律带重载序号（如twoType$_0，见_read_func_decl），
        泛型实例还带实例序号（如twoType$_0$_1）。序号是编译器内部用于区分
        重载与实例的，用户书写的名称中没有它（见.ai_changes/0.1/203一.10）。
        显式C名的原生声明还以C名充当name（如viola$io$print$print），声明处
        记录的源码名在此优先（见source_qualified_name与.ai_changes/0.1/221二.8）。
        """
        return strip_trailing_overload_suffix(self.source_qualified_name)

    @property
    def type(self) -> FunctionTypeName:
        self._type: FunctionTypeName
        # noinspection PyTypeChecker
        return self._type


class AsyncFuncName(FunctionName):
    """
    异步函数名。
    """

    def __init__(self, src_info: SourceInfo, namespace: list[NamespaceName], name: str, t: AsyncFuncTypeName,
                 arg_names: list[str], ret_names: list[str], export: bool, is_method: bool = False,
                 is_native: bool = False, source_namespace: Optional[list[NamespaceName]] = None,
                 source_self_name: str = "") -> None:
        """
        创建函数名称。
        src_info: 源代码信息。
        namespace: 命名空间。
        name: 函数名。
        t: 函数类型。
        arg_names: 参数名称。
        ret_names: 返回值名称。
        export: 是否导出。
        source_namespace: 声明处的命名空间（见FunctionName.source_qualified_name）。
        source_self_name: 声明处的自身名（见FunctionName.source_qualified_name）。
        """
        super().__init__(src_info, namespace, name, t, arg_names, ret_names, export, is_method, is_native,
                         source_namespace, source_self_name)

    def as_define_name(self) -> str:
        return self._tuple_define_name()

    def as_define_name_raw(self) -> str:
        return self._tuple_define_name()

    def as_declare(self) -> str:
        return self._tuple_define_name() + ";"

    def _tuple_define_name(self) -> str:
        """生成异步函数以元组为形参的定义（或声明）名称。

        元组形参用含`$`的内部名`$$params`/`$$returns`：包装体把**用户形参**解包
        成同名局部量，用户形参叫`params`/`returns`时会遮蔽原先的固定名，解包读到
        自己的标量而不是元组（实测`sq f(int32 params, int32 returns)`生成的C报
        "member reference type 'int' is not a pointer"，见.ai_changes/0.1/260五·A3）。
        `$`不是语言标识符字符，用户名字不可能与之相同。调用约定按位置，名字只
        影响C文本，故改名为兼容改动。
        """
        args_tuple: TupleTypeName = TupleTypeName(self._src_info, self.type.args)
        returns_tuple: TupleTypeName = TupleTypeName(self._src_info, self.type.returns)
        return f"void {self._name}({args_tuple.c_calling_name} $$params, {returns_tuple.c_calling_name} $$returns, " \
               f"{LISTENER_T} *listener)"

    @classmethod
    def from_function_name(cls, function_name: FunctionName) -> "AsyncFuncName":
        """
        从同步函数名创建。
        """
        # 注意：FunctionName.name已是含命名空间的全名，若直接当裸名传入会
        # 导致命名空间被重复拼接（viola$math$viola$math$dist$async）。
        # 此处按命名空间前缀剥离出裸名；self_name不能使用：方法经
        # MethodName.as_function()重命名后，self_name仍是重命名前的短名。
        namespace_prefix: str = "$".join(map(lambda n: n.name, function_name._namespace))
        full_name: str = function_name.name
        if namespace_prefix == "":
            local_name: str = full_name
        elif full_name.startswith(namespace_prefix + "$"):
            local_name = full_name[len(namespace_prefix) + 1:]
        else:
            local_name = full_name
        return cls(function_name._src_info, function_name._namespace, local_name + "$async",
                   AsyncFuncTypeName.from_function_type_name(function_name.type), function_name._arg_names,
                   function_name._ret_names, function_name._export, function_name._is_method,
                   function_name._is_native, function_name._source_namespace,
                   function_name._source_self_name)


class MethodName(PropertyVariableName):
    """
    方法名称。
    """

    def __init__(self, src_info: SourceInfo, cls: ClassName, name: str, t: FunctionTypeName, is_abstract: bool,
                 is_static: bool, arg_names: list[str], ret_names: list[str], modifier: Modifier, export: bool,
                 is_native: bool = False, is_final: bool = False,
                 own_generic_args: Optional[list[str]] = None,
                 is_c_part_body: bool = False) -> None:
        """
        创建方法名称。
        src_info: 源代码信息。
        cls: 方法所在的类。
        namespace: 命名空间。
        name: 方法名。
        t: 方法类型。
        is_abstract: 是否为抽象方法。
        is_static: 是否为静态方法。
        arg_names: 参数名称。
        ret_names: 返回值名称。
        modifier: 访问权限。
        export: 是否导出。
        is_native: 是否为运行库提供的原生方法。
        own_generic_args: 方法自身声明的泛型参数（不含所在泛型类的泛型参数）；
            缺省时按函数类型中的泛型参数推断。
        is_c_part_body: 方法体是否为C代码（`cpart sq`，见FunctionName.is_c_part_body）。
        """
        cls_generic_args: list[str] = cls.generic_args_str if cls.generic_args_str is not None else []
        t_generic_args: list[str] = t.generic_args_str if t.generic_args_str is not None else []
        # 方法自身声明的泛型参数：泛型类中的所有方法都会携带类的泛型参数，
        # 若以函数类型中的泛型参数判定，会把它们误当作泛型方法
        # （导致方法按空实参表登记而无法按参数类型查找，见.ai_changes/0.1/102）
        self._own_generic_args: list[str] = list(own_generic_args) if own_generic_args is not None \
            else list(t_generic_args)
        # 本方法是否为编译器补的默认构造函数（见SymbolTable._read_method_decl）：
        # 子类中用户自己写的构造函数对这样的父类构造可以自动调用
        # （见ConstructorDef._auto_super_call与.ai_changes/0.1/202一.3）
        self.is_default_ctor: bool = False
        # 本方法是否为编译器补出的析构（普通类一律补，wrapper/unsafe类未写
        # __del__时也补，见SymbolTable._read_class_decl与.ai_changes/0.1/218五）：
        # ClassDef据此区分"用户书写的__del__"与"编译器补出的"——只有前者才不
        # 生成编译器实现
        self.is_auto_generated_destructor: bool = False
        def _merge_generic_args(c_args: list[str], t_args: list[str]) -> list[str]:
            """把类的泛型参数并入方法类型的泛型参数表（不重复计入）。

            `set_cls`对**静态方法**直接复用已有的类型（见该处"static分支"），
            而那个类型在上一次构造时已经并入了类的泛型参数；再次并入会得到
            "类参数 + 类参数 + 自身参数"（2C+U）。静态泛型方法的调用点只给
            自身参数，于是报"expects 3 type arguments, but 1 given"——类泛型
            参数被数了两遍（见.ai_changes/0.1/256五·D3）。类型参数表以类参数为
            前缀时视为已并入，原样保留。
            """
            if len(c_args) > 0 and t_args[:len(c_args)] == c_args:
                return list(t_args)
            return c_args + t_args

        is_static = is_static or name == "__new__" or name.startswith("__new__$")
        if not is_static:
            arg_types: list[TypeName] = [cls] + t.args
            t = FunctionTypeName(src_info, arg_types, t.returns,
                                 _merge_generic_args(cls_generic_args, t_generic_args))
            arg_names: list[str] = ["_this"] + arg_names
        elif len(cls_generic_args) > 0:
            # 泛型类的**静态方法**（含被强制为静态的`__new__`）的形参/返回类型同样
            # 可能引用类的泛型参数（`Box::<T>`的`public sq __new__(T v)`），类泛型
            # 参数须与非静态分支一样并入函数类型。原先静态方法保留的是**方法自身**
            # 的泛型参数（`__new__`恒为空表），于是方法定义处按该类型解析形参名时
            # 看不到`T`——泛型类里**构造函数写在其它成员之后**时报`Name T is not
            # defined.`（写在最前时定义处的类泛型参数查找走SqDef的另一个分支而侥幸
            # 可用，与成员顺序本应无关，见.ai_changes/0.1/238五）。
            t = FunctionTypeName(src_info, t.args, t.returns,
                                 _merge_generic_args(cls_generic_args, t_generic_args))
        function_name: FunctionName = FunctionName(src_info, [], name, t, arg_names,
                                                   ret_names, export, True, is_native,
                                                   is_c_part_body=is_c_part_body)
        super().__init__(src_info, cls.as_namespace(), function_name.name, t, modifier, is_static)
        self._cls: ClassName = cls
        self._is_abstract: bool = is_abstract
        self._modifier: Modifier = modifier
        self._method_name: str = name
        self._is_final: bool = is_final
        self._function_name: FunctionName = function_name
        self._function_name._kw_type = SymbolType.METHOD
        self._kw_type = SymbolType.METHOD
        # 本方法作为泛型方法时的模板（自身即模板，或泛型类实例上由模板实例化的
        # 方法指向模板）：调用点据此把实例方法还原到模板方法（见
        # SymbolTable.get_generic_method_instance）；非泛型方法为None
        self._generic_template: Optional["MethodName"] = None
        # 本方法是否为泛型方法的"伪实例"（类型实参未确定的占位，见
        # MethodName.instantiation_pseudo）：伪实例不参与所属类的实例化
        self._is_pseudo_generic_method: bool = False
        # 默认形参是否已按所在的泛型类实例重建（见MethodName.instantiation与
        # set_cls，.ai_changes/0.1/222任务D2）：为真时set_cls要按实例方法的最终C名
        # 改写它们的存储名，使调用点与定义侧引用同一份实例存储
        self._default_params_rebuilt: bool = False

    def as_async(self) -> "MethodName":
        """
        转换为异步方法。
        """
        self._type: FunctionTypeName
        # noinspection PyTypeChecker
        result: MethodName = MethodName(self._src_info, self._cls, self._self_name + "$async",
                                        AsyncFuncTypeName.from_function_type_name(self._type), self._is_abstract,
                                        self._is_static, self._function_name.arg_names,
                                        self._function_name.ret_names, self._modifier,
                                        self._function_name.export, own_generic_args=self._own_generic_args)
        # 带默认值的形参随方法名一起保留：本方法新建了MethodName（其内部是新的
        # FunctionName），不复制会使异步方法名上取不到默认值
        # （与set_cls同理，见.ai_changes/0.1/200二.4）
        result._function_name._default_params = dict(self._function_name._default_params)
        return result

    def as_function(self) -> FunctionName:
        """
        转换为函数名（使用包含类命名空间的完整C名称）。
        """
        self._function_name.rename(self.name)
        return self._function_name

    @property
    def as_method_type_name_pair(self) -> str:
        """
        转换为变量声明。
        """
        return self._function_name.type.c_calling_name_with_var(self._name)

    def as_sync(self) -> "MethodName":
        """
        转换为同步方法。
        """
        # noinspection PyTypeChecker
        return MethodName(self._cls, self._self_name + "$sync", self.type, self._is_abstract, self._is_static,
                          self._function_name.arg_names, self._function_name.ret_names, self._modifier,
                          self._function_name.export, self._src_info)

    def as_tuple(self) -> GlobalVariableName:
        """
        转换为同步方法和异步方法组成的元组。
        """
        t = TupleTypeName(self._src_info, [self.type, self.type])
        name: str = f"{self._self_name}$tuple"
        return GlobalVariableName(self._src_info, self._cls.as_namespace(), name, t)

    @property
    def cls(self) -> ClassName:
        """
        获取方法所在的类。
        """
        return self._cls

    @property
    def default_params(self) -> dict[str, Optional[GlobalVariableName]]:
        """
        获取方法的默认参数。
        """
        return self._function_name.default_params

    @property
    def arg_names(self) -> list[str]:
        """
        获取方法的参数名称。
        """
        return self._function_name.arg_names

    @property
    def arg_types_dict(self) -> dict[str, TypeName]:
        """
        获取从参数名称到参数类型的字典。
        """
        return self._function_name.arg_types_dict

    @property
    def kw_type(self) -> SymbolType:
        return SymbolType.METHOD

    def instantiation(self, new_name: str, t: dict["GenericArgument", TypeName]) -> "MethodName":
        """
        创建实例化方法名称。
        new_name: 实例化后的方法名。
        t: 从类型形参到类型实参的字典。
        """
        result: MethodName = copy(self)
        result._function_name = self._function_name.instantiation(new_name, t)
        if self.is_generic:
            # 泛型方法：带默认值的形参要随模板一起传下去（与set_cls同理）。泛型类
            # 实例上的模板还要在生成实例时按新形参类型重建默认值（见
            # MethodName.instantiation_full），此处保留形参名即可
            result._function_name._default_params = dict(self._function_name._default_params)
        elif len(result._function_name._default_params) != 0:
            # 非泛型方法、所属类为泛型类：默认形参已由FunctionName.instantiation按
            # 本实例的类型重建（见_rebuild_default_params_for_instance），但那里的
            # C名取的是本方法实例化**中途**的名字；登记标记，由set_cls在算出实例
            # 方法的最终C名后改写，使调用点与定义侧引用同一份实例存储
            # （见.ai_changes/0.1/222任务D2）
            result._default_params_rebuilt = True
        result._type = result._function_name.type
        result.rename(result._function_name.name)
        return result

    def instantiation_pseudo(self, new_name: str, types: list[TypeName]) -> "MethodName":
        """实例化出泛型方法的"伪实例"（类型实参尚未完全确定的占位方法）。

        与instantiation_full的区别在于：本方法只替换方法自身的泛型参数，类型中其余
        泛型参数（所在模板类的泛型参数、乃至形参类型里嵌套的其他泛型实参）以自身
        占位（见PlaceholderSubstitutionDict）。模板路径下的调用点属于此类（如
        `Box::<T>`的方法体内调用本类的泛型方法，见get_pseudo_generic_method）：
        此时若按名称严格查表，形如`Box::<T>`的形参类型会因T不在替换表中而抛
        KeyError。伪实例的代码不输出，其类型仅供函数体编译期做检查。

        new_name: 实例化后的方法自身名（调用点据此在方法表中绑定）。
        types: 方法自身泛型参数的类型实参。
        """
        own_args: list[str] = list(self._own_generic_args)
        if len(own_args) != len(types):
            raise CompilerException(
                type_args_count_message(
                    "Method", f"{display_type_name(self._cls, self._symbol_table)}.{self.bare_name}",
                                        len(own_args), len(types)),
                self._src_info)
        substitution: PlaceholderSubstitutionDict = PlaceholderSubstitutionDict(dict(zip(
            map(lambda n: GenericArgument(self._src_info, n), own_args), types)))
        result: MethodName = copy(self)
        result._function_name = self._function_name.instantiation(new_name, substitution)
        # 函数声明要按方法登记（与instantiation_full同理）
        result._function_name._kw_type = SymbolType.METHOD
        result._function_name._is_method = True
        result._type = result._function_name.type
        # 带默认值的形参不在此拷贝：原先原样拷模板的默认形参对象，生成的C因而不带
        # 实例序号（`repeat$_0$$default$times`）、引用未定义的符号。改由调用方按
        # **待定占位**登记（见_set_pseudo_default_params与PseudoMethodDefaultParamName，
        # .ai_changes/0.1/220二.1），实例化时再换成该实例自己的存储
        result._function_name._default_params = {}
        result._self_name = new_name
        result._name = f"{self._cls.name}${new_name}"
        result._method_name = new_name
        # 伪实例不再是模板（自身的泛型参数已替换），但模板身份要记下：实例化时
        # 调用点据此把调用重新解析到真实实例（见AttrOp._generic_method_info）
        result._own_generic_args = []
        result._generic_template = self
        result._is_pseudo_generic_method = True
        return result

    def instantiation_full(self, new_name: str, t: list[TypeName]) -> "MethodName":
        """完全实例化该方法（带自身泛型参数的方法的实例，见.ai_changes/0.1/210二.12）。

        new_name: 实例化后的方法自身名（含实例序号，不含类的C名）。
        t: 方法自身泛型参数的类型实参（类的泛型参数已在其所属类的实例化时替换）。
        """
        result: MethodName = copy(self)
        result._function_name = self._function_name.instantiation_full(new_name, t)
        # 函数声明要按方法登记：MethodName.as_function()交出的就是它（instantiation_full
        # 新建的FunctionName默认为普通函数，kw_type随之为FUNCTION）
        result._function_name._kw_type = SymbolType.METHOD
        result._function_name._is_method = True
        # 带默认值的形参按实例重建：其全局变量名取自函数名，沿用模板的名字会使
        # 各实例共用同一份存储（实例的形参类型还可能不同，同一模块内会重定义）
        result._function_name.set_default_params(list(self._function_name.default_params.keys()))
        for param in result._function_name.default_params.values():
            param.rename(f"{new_name}${param.self_name}")
        # 自身名与C名都要按实例名重写：原先只改了C名（rename），自身名仍是模板的，
        # 而调用点按自身名查找方法与拼异步名（见MethodName.as_async）
        result._self_name = new_name
        result._name = f"{self._cls.name}${new_name}"
        result._method_name = new_name
        # 实例自身不再有泛型参数（其类型已无泛型参数），并记下模板身份：调用点与
        # 定义方据此识别"这是哪个泛型方法的实例"（见_generic_template）
        result._own_generic_args = []
        result._generic_template = self
        return result

    @property
    def is_abstract(self) -> bool:
        """
        获取该方法是否为抽象方法。
        """
        return self._is_abstract

    @property
    def is_native(self) -> bool:
        """
        获取该方法是否为运行库提供的原生方法。
        """
        return self._function_name.is_native

    @property
    def is_c_part_body(self) -> bool:
        """方法体是否为C代码（`cpart sq`，见FunctionName.is_c_part_body）。"""
        return self._function_name.is_c_part_body

    @property
    def is_final(self) -> bool:
        """
        获取该方法是否为最终方法（不可重写）。
        """
        return self._is_final

    @property
    def export(self) -> bool:
        """
        获取该方法是否导出（编译器自动生成的方法标记为True）。
        """
        return self._function_name.export

    @property
    def is_generic(self) -> bool:
        """
        获取该方法是否为泛型方法（自身声明了泛型参数）。

        注意：泛型类的方法类型中同样带有该类的泛型参数，但那不表示方法
        自身是泛型方法（见.ai_changes/0.1/102）。
        """
        return len(self._own_generic_args) > 0

    @property
    def own_generic_args(self) -> list[str]:
        """获取方法自身声明的泛型参数名（不含所在泛型类的泛型参数，见is_generic）。"""
        return list(self._own_generic_args)

    @property
    def is_pseudo_generic_method(self) -> bool:
        """获取该方法是否为泛型方法的伪实例（类型实参尚未确定，见instantiation_pseudo）。

        伪实例只是模板体内调用点的占位，其代码不输出；类的实例化要跳过它
        （见ClassName.instantiation_full）。
        """
        return self._is_pseudo_generic_method

    @property
    def method_name(self) -> str:
        """
        获取方法名。
        """
        return self._method_name

    @property
    def bare_name(self) -> str:
        """获取不含重载序号的方法名（如speak）。

        重载序号可能出现两次（声明时的前置序号与set_cls追加的序号），
        故需去掉末尾连续的序号。
        """
        return strip_trailing_overload_suffix(self._method_name)

    @property
    def virtual_arg_types(self) -> tuple[str, ...]:
        """获取虚方法身份中的形参类型名元组（不含接收者）。

        接收者在C层是首个形参，但它在基类与子类中分别是各自的类类型，
        故不能参与身份判定。
        """
        self._type: FunctionTypeName
        args: list[TypeName] = self._type.args if self._is_static else self._type.args[1:]
        return tuple(map(lambda t: t.name, args))

    @property
    def virtual_identity(self) -> tuple[str, tuple[str, ...]]:
        """获取虚方法身份（方法名 + 不含接收者的形参类型名）。

        子类重写的方法与父类方法身份相同，因而占用同一虚方法槽位
        （见.ai_changes/0.1/161）。
        """
        return self.bare_name, self.virtual_arg_types

    @property
    def is_virtual(self) -> bool:
        """获取该方法是否参与虚方法分派。

        以下方法不参与（保持按静态类型直接调用）：
        - 静态方法（含构造函数，其调用处的对象类型已由类型名确定）；
        - 析构函数：释放代码由编译器按静态类型生成，虚分派会与引用计数
          路径相互影响；
        - 原生方法：实现由运行库提供，不进入编译器生成的虚函数表；
        - 泛型方法：实现按实例化产生，C名称需在实例化后确定。
        见.ai_changes/0.1/161。
        """
        if self._is_static or self.is_native or self.is_generic:
            return False
        if self._generic_template is not None:
            # 泛型方法的实例：占不占槽位取决于实例化时机，若参与则槽位布局会
            # 随实例化顺序（乃至编译趟数）变化，跨模块的子类便无法对齐
            return False
        bare_name: str = self.bare_name
        return bare_name not in ("__new__", "__del__", "__new__super", "__del__super")

    def rebuild(self, func: FunctionName) -> "MethodName":
        """
        用另一个函数声明重建方法。
        """
        return MethodName(self._src_info, self._cls, self._self_name, func.type, self._is_abstract, self._is_static,
                          func.arg_names, func.ret_names, self._modifier, func.export,
                          own_generic_args=self._own_generic_args,
                          is_c_part_body=self._function_name.is_c_part_body)

    def set_cls(self, cls: ClassName, overloaded_times: int) -> "MethodName":
        """
        设置方法所在的类。
        """
        self._type: FunctionTypeName
        # noinspection PyTypeChecker
        result: MethodName = MethodName(
            self._src_info, cls, f"{self._self_name}$_{overloaded_times}",
            self._type if self._is_static else FunctionTypeName(
                self._src_info,
                self._type.args if self._is_static else self._type.args[1:], self._type.returns,
                # 方法自身的泛型参数随类型一起保留：MethodName.__init__按"类的泛型参数
                # +类型的泛型参数"重建类型，此处若丢掉，泛型方法的类型便只剩类的
                # 泛型参数（自身的U消失），实例化时无从替换（见.ai_changes/0.1/210二.12）
                self._own_generic_args
            ),
            self._is_abstract, self._is_static,
            self._function_name.arg_names if self._is_static else self._function_name.arg_names[1:],
            self._function_name.ret_names, self._modifier, self._function_name.export,
            self._function_name.is_native,
            self._is_final,
            own_generic_args=self._own_generic_args,
            # "体是C代码"随方法名一起保留（见.ai_changes/0.1/231二.6）：`cpart sq`方法
            # 经本方法重建后若不带走该标记，调用点会误判"由被调方归还旧值"
            is_c_part_body=self._function_name.is_c_part_body)
        # 带默认值的形参随方法名一起保留：本方法新建了MethodName（其内部是新的
        # FunctionName），不复制会使带默认值的方法在后续查找中取不到默认值
        # （运行时按形参名查找失败并报"Parameter 'x' is not a default parameter"，
        # 实测"方法的默认参数"因此完全不可用，见.ai_changes/0.1/199一.3）
        result._function_name._default_params = dict(self._function_name._default_params)
        # 泛型类实例上按实例重建的默认形参：C名要带**实例方法的最终C名**
        # （见.ai_changes/0.1/222任务D2）。定义侧按同一名字重建（FunctionName.
        # _rebuild_default_params_for_instance，其名字即本方法as_function().name），
        # 两处引用同一份存储；各实例、各重载的C名互不相同，互不冲突。
        result._default_params_rebuilt = self._default_params_rebuilt
        # 默认形参的**存储名**统一按"最终方法C名 + `$default$形参名`"给出
        # （见.ai_changes/0.1/245五·F1）。本方法新建了MethodName、其内部是新的
        # FunctionName（构造时命名空间为空，见MethodName.__init__），默认形参的
        # GlobalVariableName因而只带**方法自身名**（如`m$_0$$default$v`）——不同
        # 模块/不同类的同名方法于是共用同一个C全局符号：同模块里后声明的类覆盖
        # 先声明的类（省略实参的调用读到别的类的默认值，实测两个类各写
        # `m(v = 7)`/`m(v = 9)`时都读到9），跨模块则链接报duplicate symbol。
        # 按**最终C名**（含模块与类，如`main$CA$m$_0`）限定后各方法各一份存储。
        # 泛型类实例的默认形参（_default_params_rebuilt，见222任务D2）走的正是
        # 同一公式，本改动把原先只在该分支生效的改名推广到全部方法，结果与
        # 该分支原先一致；原生方法（显式C名）的最终名就是运行库约定的
        # `viola$io$file$open`，改名结果与原先逐字相同（运行库C代码按该约定
        # 引用这些存储，故不能只按"结果是否变化"判断，见symbol.py中
        # "显式C名"分支的说明）。
        for param in result._function_name.default_params.values():
            param.rename(f"{result.name}${param.self_name}")
        # 模板身份随之保留：泛型类实例上的方法经MethodName.instantiation（复制）与
        # add_method（本方法）两次重建后，仍要能指向模板类上的方法
        result._generic_template = self._generic_template
        # "是否为编译器补的默认构造函数"同样随方法名一起保留：本方法新建了
        # MethodName，不复制会使该标记在注册后丢失（子类的用户构造函数因而
        # 不会自动调用父类构造，仍报"must call the parent class constructor"，
        # 见.ai_changes/0.1/202一.3）
        result.is_default_ctor = self.is_default_ctor
        # "是否为编译器补出的析构"同样随方法名一起保留（理由同上，见.ai_changes/0.1/218五）
        result.is_auto_generated_destructor = self.is_auto_generated_destructor
        return result

    def set_default_params(self, default_param_names: list[str]) -> None:
        """
        设置具有默认值的参数。
        """
        self._function_name.set_default_params(default_param_names)

    @property
    def type(self) -> FunctionTypeName:
        return self._function_name.type


Object: ClassName = ClassName(VIOLA_INIT, VIOLA_LANG, "object", None, False, False)
# 内置类的字段C名由runtime.h固定（见PropertyVariableName.c_self_name）
Object.mark_fixed_field_layout()
object_destructor: MethodName = MethodName(
    VIOLA_INIT,
    Object,
    "__del__",
    FunctionTypeName(
        VIOLA_INIT,
        [],
        [],
        []
    ),
    False,
    False,
    [],
    [],
    Modifier.PUBLIC,
    True
)

# 元组类型各自的析构方法（按C类型名缓存，惰性创建，避免与类型定义的循环依赖）
_TUPLE_DEL_METHODS: dict[str, MethodName] = {}


def _get_tuple_del_method(tuple_type: "TupleTypeName") -> MethodName:
    """获取（必要时创建）某个元组类型的析构方法。

    元组按元素类型单态化（见.ai_changes/0.1/192）：方法所在类以元组的C类型名为名，
    故C名称为`<元组C名>$__del__$_0`，实现由编译器按元素类型生成。
    所在类**就是元组类型自身**（而非按元组C名另造一个哑ClassName）：MethodName
    会把所在类顶到形参表首位（见MethodName.__init__），哑ClassName在那里会拼出
    一个"成员是哑类"的实参元组类型并注册——该元组的成员写出来是元组C名，
    `_collect_class_names`便为它生成`typedef struct X X;`，与元组自己的匿名结构体
    typedef冲突（见.ai_changes/0.1/220）。用元组类型自身则成员类型是真正的元组，
    按"A是元组成员、B是元组"递归，不再落进类名里；C名不变（两者同名同命名空间）。
    """
    cached: Optional[MethodName] = _TUPLE_DEL_METHODS.get(tuple_type.name)
    if cached is not None:
        return cached
    src_info: SourceInfo = tuple_type.src_info
    # 方法名以__del__$_0给出（重载序号由注册顺序决定，此处只有这一个析构）
    method: MethodName = MethodName(
        src_info, tuple_type, "__del__$_0", FunctionTypeName(src_info, [], []), False,
        False, [], [], Modifier.PRIVATE, True, True
    )
    _TUPLE_DEL_METHODS[tuple_type.name] = method
    return method


# 元组类型各自的toString方法（按C类型名缓存，惰性创建，避免与类型定义的循环依赖）
_TUPLE_TO_STRING_METHODS: dict[str, MethodName] = {}

# 元组toString的C名后缀（声明、同步实现与$async包装共用；重载序号恒为0：
# 元组类型上只有编译器注入的这一个toString）
TUPLE_TO_STRING_SUFFIX: str = "$toString$_0"

# 类的运行期类型信息结构体名（虚分派槽位取自它的vfunc数组，与expression.py的
# _callee_text同一文本；本模块不引用definition/expression，故在此重写一份）
CLASS_TYPE_INFO_T: str = "viola$dynamic$ClassTypeInfo"

# 接口槽位的运行库查找入口（与expression.py的INTERFACE_VFUNC_FUNC同一文本）：
# 接口元素的值相等经它按接口的TypeInfo取槽位数组（见.ai_changes/0.1/262二.1）。
INTERFACE_VFUNC_FUNC: str = "viola$lang$interfaceVfunc"

# 元组toString拼接用的两个C助手（随第一个toString实现一起输出到__main__.c）
_TUPLE_APPEND_STRING_FUNC: str = f"{TUPLE_T}$$appendString"
_TUPLE_APPEND_LITERAL_FUNC: str = f"{TUPLE_T}$$appendLiteral"

# 数组toString的片段拼接助手（见_array_join_helper_text）：逐元素渲染的片段
# 收齐后按总长**一次分配**、一次复制（262.txt二.2的答复"考虑改为一次性分配"，
# .ai_changes/0.1/263）。原先是逐次字符串相加，代价随元素数成平方。
ARRAY_JOIN_FUNC: str = f"{TUPLE_T}$$arrayJoin"


def tuple_to_string_name(tuple_c_name: str) -> str:
    """获取元组toString同步实现的C名。"""
    return f"{tuple_c_name}{TUPLE_TO_STRING_SUFFIX}"


def tuple_to_string_async_name(tuple_c_name: str) -> str:
    """获取元组toString的$async包装C名（与MethodName.as_async同形）。"""
    return f"{tuple_to_string_name(tuple_c_name)}$async"


def _object_to_string_method() -> Optional[MethodName]:
    """获取"未定义toString的类"的默认转换方法（`(类型名@地址)`）。

    与get_to_string_method里那条分支取同一个方法（见.ai_changes/0.1/175(b)）。
    """
    return StringTypeName.methods.get(("_objectToString", (VOID_PTR,)))


def _to_string_method_of(var_type: "TypeName") -> Optional[MethodName]:
    """获取类型自身方法表里**可当字符串用**的toString（没有时返回None）。

    判据与AttrOp.find_method的动态分支一致（接收者自身占一个形参位置，见
    .ai_changes/0.1/195）：类的`fn toString() -> (string result);`按本函数找到
    （继承来的副本也在子类的方法表里，其C名为父类的实现），元组由编译器注入的
    同名方法同样在此找到（见_get_tuple_to_string_method）。
    另要求**恰有一个string返回值**且为public（.ai_changes/0.1/262五·D3）：容器
    （数组/元组）的按元素渲染把结果当`string *`接收，写成非string返回值的
    `toString` 会让生成的C按不匹配的签名调用（clang只告警、运行期把整数写进
    指针槽位）；private/protected的toString也不参与（生成的渲染实体在
    `__main__.c`，与类元素的`__eq__`可见性判据一致）。不满足时退回类的默认
    转换（`(类型名@地址)`）。
    """
    # 基本类型等没有方法表（BaseTypeName）：它们由_TO_STRING_HELPERS承接口径，
    # 走到这里即表示"该类型没有自带的toString"
    methods: Optional[dict] = getattr(var_type, "methods", None)
    if methods is None:
        return None
    for (name, arg_types), method in methods.items():
        if name != "toString" or method.is_static or len(arg_types) != 1:
            continue
        returns: list[TypeName] = method.type.returns
        if len(returns) != 1 or returns[0] != StringTypeName:
            continue
        if method.modifier != Modifier.PUBLIC:
            continue
        return method
    return None


def _is_empty_tuple_type(t: "TypeName") -> bool:
    """判断类型是否为void/空元组（0成员元组，见.ai_changes/0.1/266二.6）。"""
    return isinstance(t, TupleTypeName) and len(t.types) == 0


def _elem_to_string_lines(elem_text: str, elem_type: "TypeName") -> Optional[list[str]]:
    """获取把表达式elem_text按elem_type渲染成字符串的C语句（不可渲染时None）。

    渲染口径是"在这个值上写elem.toString()会得到什么"（见.ai_changes/0.1/166、
    175(b)）；元组成员与数组元素共用本函数（见_tuple_elem_to_string_lines与
    _array_to_string_body_lines）：
      · 基本类型、字符串、枚举（按基于类型）与未定义toString的类：走string类上的
        静态转换函数（_TO_STRING_HELPERS与_objectToString）；
      · 类：走它自己的toString（`fn toString`参与虚分派，故按接收者的$$vtable
        取槽位，文本与expression.py的_callee_text同形）；
      · 嵌套元组：走它自己的toString（同由编译器按元素类型生成）；
      · 嵌套数组：走编译器为数组生成的toString（`[1, 2, 3]`形态，见开发疑问
        记录262二.3）；
      · 接口：值即实现对象（$$vtable在偏移16），统一走默认转换，**不**按接口里
        声明的toString虚分派（接口槽位要经viola$lang$interfaceVfunc按接口的
        TypeInfo取，成本与风险都高于收益，且本轮需求未要求）；
      · 指针（ptr）、函数值、cpart类、泛型参数：不可渲染——它们既不持有可用的
        类型信息，取默认转换也会落到无意义的内部C名上。整个元组/数组随之没有
        按元素的toString，调用点报出明确的方法不存在错误（见_tuple_can_to_string）
        或退回默认转换（数组，见array_to_string_supported）。
    """
    if isinstance(elem_type, GenericArgument):
        # 模板解析期的泛型参数：具体类型未知，C名无从确定（见_tuple_can_to_string）
        return None
    pointer_type = globals().get("PointerTypeName")
    if pointer_type is not None and isinstance(elem_type, pointer_type):
        # `Pointer::<T>`在C层是裸指针（void *）：默认转换会把它当对象读$$vtable
        # （偏移16），读到的是任意内存。手册"指针不可渲染"一族
        return None
    if _is_empty_tuple_type(elem_type):
        # void/空元组值在容器里渲染成`()`（.ai_changes/0.1/266二.6的答复"考虑输出
        # 为`()`"）：`(void, int32)` 的成员与 `void[]` 的元素都是零成员元组，
        # 原先落到"NULL→null"的短路、输出`(null, 7)`/`[null]`。空元组没有内容，
        # 不论其槽位是不是NULL都按`()`给出；调用点对它**不加**空值短路（否则
        # 仍会渲染成`null`，见_tuple_to_string_impl_text与_array_to_string_body_
        # lines的同一豁免）。
        return [f'\t$$e = {STRING_T}$fromCharString("()");']
    string_type = globals().get("StringTypeName")
    if elem_type is string_type:
        # 字符串元素加引号（262.txt二.4的答复"考虑加入引号"，.ai_changes/0.1/263）：
        # 单引号包裹并转义，NULL按空串渲染成`''`（262.txt二.9的答复"可以"）。
        # 助手自己归一NULL，故调用点对它**不加**空值短路（否则NULL元素会渲染
        # 成`null`、丢掉引号）
        return [f"\t{STRING_T}$_quotedToString$_0({elem_text}, &$$e, listener);"]
    if isinstance(elem_type, ClassName) and elem_type.is_interface:
        # 接口声明了可用的toString时经接口槽位虚分派（262.txt二.3的答复
        # "可以"，.ai_changes/0.1/263）；没有声明时退回类的默认转换
        method: Optional[MethodName] = _interface_to_string_method(elem_type)
        if method is not None:
            slot: Optional[int] = elem_type.virtual_slot_index(method.virtual_identity)
            if slot is None:
                return None
            declared_args: list[TypeName] = method.type.args
            recv_cast: str = declared_args[0].c_calling_name if len(declared_args) > 0 else ""
            cast: str = method.type.call_ptr_cast_text
            slot_text: str = (f"{INTERFACE_VFUNC_FUNC}(({elem_text})->$$vtable, "
                              f"(void *)&{elem_type.vtable_name})[{slot}].$sync")
            cast_elem: str = f"({recv_cast}){elem_text}" if recv_cast != "" else elem_text
            return [f"\t(*({cast})({slot_text}))({cast_elem}, &$$e, listener);"]
        default: Optional[MethodName] = _object_to_string_method()
        if default is None:
            return None
        return [f"\t{default.name}({elem_text}, &$$e, listener);"]
    helper: Optional[MethodName] = get_to_string_method(elem_type)
    if helper is not None:
        # 基本类型/字符串/枚举/未定义toString的类：形参类型按表中登记的写法，
        # 较窄的整型、浮点型按C的隐式转换传入（见.ai_changes/0.1/166）
        return [f"\t{helper.name}({elem_text}, &$$e, listener);"]
    if isinstance(elem_type, TupleTypeName):
        # 嵌套元组走它自己的toString。用_get_tuple_to_string_method直接取，
        # 不读elem_type.methods：那个属性会顺带惰性造出该元组的__del__方法
        # （其所在类顶到形参表首位会登记一个实参元组类型，见_get_tuple_del_method），
        # 仅因"要看一眼有没有toString"就产生这类登记是不必要的副作用
        method: Optional[MethodName] = _get_tuple_to_string_method(elem_type)
        if method is None:
            return None
        return [f"\t{method.name}({elem_text}, &$$e, listener);"]
    if isinstance(elem_type, ArrayTypeName):
        if not array_to_string_supported(elem_type):
            return None
        return [f"\t{elem_type.c_alloc_name}$toString$_0({elem_text}, &$$e, listener);"]
    method: Optional[MethodName] = _to_string_method_of(elem_type)
    if isinstance(elem_type, ClassName) and not elem_type.is_generic and not elem_type.is_c_part:
        if method is None:
            default = _object_to_string_method()
            if default is None:
                return None
            return [f"\t{default.name}({elem_text}, &$$e, listener);"]
        # 接收者按方法**声明的**接收者类型显式转换（.ai_changes/0.1/262五·D9，
        # 探针agRt262/r18c_array_only）：元素静态类型是子类、toString继承自
        # 基类时，C的指针类型不兼容——clang只告警，gcc 14+按错误处理（与
        # 261轮类元素__eq__补实参转换同一形状）。
        declared_args: list[TypeName] = method.type.args
        recv_cast: str = declared_args[0].c_calling_name if len(declared_args) > 0 else ""
        cast_elem: str = f"({recv_cast}){elem_text}" if recv_cast != "" else elem_text
        if method.is_virtual and elem_type.has_vtable_property:
            slot: Optional[int] = elem_type.virtual_slot_index(method.virtual_identity)
            if slot is not None:
                # 虚方法经接收者的$$vtable取槽位（与调用点同一文本，
                # 见expression.py的_callee_text）：元素的实际类型可能是子类
                cast: str = method.type.call_ptr_cast_text
                return [f"\t(*({cast})((({CLASS_TYPE_INFO_T} *)({elem_text})->$$vtable)"
                        f"->vfunc[{slot}].$sync))({cast_elem}, &$$e, listener);"]
        return [f"\t{method.name}({cast_elem}, &$$e, listener);"]
    return None


def _tuple_elem_to_string_lines(index: int, elem_type: "TypeName") -> Optional[list[str]]:
    """获取把元组第index个成员渲染成字符串的C语句（见_elem_to_string_lines）。"""
    return _elem_to_string_lines(f"_this->${index}", elem_type)


def _tuple_can_to_string(tuple_type: "TupleTypeName") -> bool:
    """判断元组类型能否生成toString（每个成员都可渲染，见_elem_to_string_lines）。

    不可渲染的成员使整个元组没有toString：调用点因此报出"Method not found:
    (ptr, int32).toString()"这类明确错误，编译期不静默（见.ai_changes/0.1/220）。
    """
    for index, elem_type in enumerate(tuple_type.types):
        if _tuple_elem_to_string_lines(index, elem_type) is None:
            return False
    return True


def _tuple_to_string_method_if_any(tuple_type: "TupleTypeName") -> Optional[MethodName]:
    """获取某个元组类型**已被请求过**的toString方法（不创建，没有则None）。

    只查缓存、不触发创建：发射阶段（c_typedef_text / type_def_texts）必须用它，
    不能用_get_tuple_to_string_method——后者会给"任何被登记过的元组"造出方法，
    而**造方法本身又会登记该方法的实参元组**（形参表首位是接收者，见MethodName与
    FunctionTypeName的_args_tuple），于是"发射某个元组→注册一个新元组→发射这个
    新元组→再注册一个"会自我增殖：实测t11_null（43行源码）因此生成约8级
    `Tuple$63$Tuple$63$…` 嵌套链、9739个方法、__main__.c 9万余行（源码本身只用
    到3个元组类型）。发射阶段只读缓存后链即断：真正被用户代码调用的元组，其方法
    早在编译期就由has_method/methods创建好了（见TupleTypeName.has_method）。
    """
    return _TUPLE_TO_STRING_METHODS.get(tuple_type.name)


def _get_tuple_to_string_method(tuple_type: "TupleTypeName", *,
                                record_request: bool = True) -> Optional[MethodName]:
    """获取（必要时创建）某个元组类型的toString方法（不可渲染时为None）。

    与__del__同样按元素类型单态化（见_get_tuple_del_method）：实现由编译器生成
    （见SymbolTable.tuple_type_impl_texts），故is_native=True——于是该方法不参与
    虚方法分派（见MethodName.is_virtual），调用点按静态名调用
    `<元组C名>$toString$_0`。
    与__del__不同，方法所在类**就是元组类型自身**、键写
    `("toString", (self,))`：调用点经AttrOp.find_method的动态分支查找，该分支要求
    接收者（即调用者的类型）可转换为登记的首个形参类型，用哑的ClassName会让
    TupleTypeName.convertible_to返回False而查不到（见.ai_changes/0.1/220）。
    Modifier.PUBLIC使调用点的可见性检查通过。
    """
    if not _tuple_can_to_string(tuple_type):
        return None
    if record_request:
        _record_tuple_method_request(tuple_type, "tostring")
    cached: Optional[MethodName] = _TUPLE_TO_STRING_METHODS.get(tuple_type.name)
    if cached is not None:
        return cached
    src_info: SourceInfo = tuple_type.src_info
    method: MethodName = MethodName(
        src_info, tuple_type, "toString$_0",
        FunctionTypeName(src_info, [], [StringTypeName]), False, False, [], ["result"],
        Modifier.PUBLIC, True, True
    )
    _TUPLE_TO_STRING_METHODS[tuple_type.name] = method
    return method


# 元组类型各自的值相等方法（__eq__/__ne__，按C类型名缓存、惰性创建；
# 见.ai_changes/0.1/261二.3）。与toString同样按元素类型单态化，实现由编译器生成
# （SymbolTable.tuple_type_impl_texts）。只对**每个成员都可比较**的元组创建
# （见_tuple_can_eq）：成员不可比较的元组没有这两个方法，调用点报
# "Method (ptr, int32).__eq__(...) is not defined."。
_TUPLE_EQ_METHODS: dict[str, MethodName] = {}
_TUPLE_NE_METHODS: dict[str, MethodName] = {}

# 元组值相等方法的C名后缀（声明、同步实现与$async包装共用；重载序号恒为0）
TUPLE_EQ_SUFFIX: str = "$__eq__$_0"
TUPLE_NE_SUFFIX: str = "$__ne__$_0"


def tuple_eq_name(tuple_c_name: str) -> str:
    """获取元组__eq__同步实现的C名。"""
    return f"{tuple_c_name}{TUPLE_EQ_SUFFIX}"


def tuple_ne_name(tuple_c_name: str) -> str:
    """获取元组__ne__同步实现的C名。"""
    return f"{tuple_c_name}{TUPLE_NE_SUFFIX}"


def tuple_eq_async_name(tuple_c_name: str, suffix: str = TUPLE_EQ_SUFFIX) -> str:
    """获取元组值相等方法的$async包装C名（与MethodName.as_async同形）。"""
    return f"{tuple_c_name}{suffix}$async"


def _tuple_equality_method_cached(tuple_type: "TupleTypeName",
                                  suffix: str) -> Optional[MethodName]:
    """获取某个元组类型**已被请求过**的值相等方法（不创建，没有则None）。

    只查缓存、不触发创建：发射阶段（c_typedef_text / type_def_texts）必须用
    它，理由与_tuple_to_string_method_if_any相同——发射阶段创建方法会连带
    登记新的实参元组，产生自我增殖的嵌套链。
    """
    cache: dict[str, MethodName] = _TUPLE_EQ_METHODS if suffix == TUPLE_EQ_SUFFIX \
        else _TUPLE_NE_METHODS
    return cache.get(tuple_type.name)


def _get_tuple_equality_method(tuple_type: "TupleTypeName",
                               suffix: str, *,
                               record_request: bool = True) -> Optional[MethodName]:
    """获取（必要时创建）某个元组类型的__eq__或__ne__方法（不可比较时为None）。

    与toString同样按元素类型单态化（见_get_tuple_to_string_method）：
    is_native=True（实现由编译器生成），方法所在类就是元组类型自身，
    键写`("<方法名>", (self, self))`（接收者+另一值，见MethodName会把所在类
    顶到形参表首位），调用点经AttrOp.find_method的动态分支找到它。
    """
    if suffix == TUPLE_NE_SUFFIX:
        if not _tuple_can_ne(tuple_type):
            return None
    elif not _tuple_can_eq(tuple_type):
        return None
    if record_request:
        _record_tuple_method_request(
            tuple_type, "eq" if suffix == TUPLE_EQ_SUFFIX else "ne")
    cache: dict[str, MethodName] = _TUPLE_EQ_METHODS if suffix == TUPLE_EQ_SUFFIX \
        else _TUPLE_NE_METHODS
    cached: Optional[MethodName] = cache.get(tuple_type.name)
    if cached is not None:
        return cached
    src_info: SourceInfo = tuple_type.src_info
    bare_name: str = "__eq__" if suffix == TUPLE_EQ_SUFFIX else "__ne__"
    method: MethodName = MethodName(
        src_info, tuple_type, f"{bare_name}$_0",
        FunctionTypeName(src_info, [tuple_type], [BOOL]), False,
        False, ["other"], ["result"], Modifier.PUBLIC, True, True
    )
    cache[tuple_type.name] = method
    return method


def _get_tuple_eq_method(tuple_type: "TupleTypeName") -> Optional[MethodName]:
    """获取（必要时创建）元组类型的__eq__方法（成员不可比较时为None）。"""
    return _get_tuple_equality_method(tuple_type, TUPLE_EQ_SUFFIX)


def _get_tuple_ne_method(tuple_type: "TupleTypeName") -> Optional[MethodName]:
    """获取（必要时创建）元组类型的__ne__方法（成员不可比较时为None）。"""
    return _get_tuple_equality_method(tuple_type, TUPLE_NE_SUFFIX)


Object.add_property(VIOLA_INIT, "$refCount", UINT32, Modifier.PRIVATE, False)
Object.add_property(VIOLA_INIT, "$parent", VOID_PTR, Modifier.PRIVATE, False)
Object.add_method("__del__", object_destructor)

# wrapper/unsafe类实例的"创建线程令牌"字段（见.ai_changes/0.1/258二·1的答复：
# "将wrapper对象绑定到创建它的线程上，所有该对象的方法必须由该线程完成，即
# 该对象由创建它的线程持有"）。
#   - 编译器为**可跟踪的**wrapper/unsafe类（及其源码子类）生成的C结构体在
#     $$vtable之后插入本字段；构造函数（__new__，含泛型实例的构造）在分配后
#     写入viola$threads$currentThreadToken()。字段名以$开头，用户标识符不可能
#     与之同名。
#   - 方法入口（SqDef._ownership_guard_text）比较它与"当前线程的令牌"，不同则
#     把整个调用**委托给所有者线程**执行并阻塞等待（第259轮起，.ai_changes
#     63二·1的答复(c)）；所有者已退役时按RuntimeException上报可捕获异常、不执行
#     方法体。线程号会被复用，令牌不会，故不能用线程号。
#   - **不可跟踪**的类：cpart类（结构体由用户C给出）、布局由运行库固定的类
#     （string/file/异常族/Stat等，见has_fixed_field_layout——运行库按自己的
#     结构体分配对象，多一个字段会越界）及其后代（如RuntimeException，运行库
#     可能按基类大小分配却挂上子类虚表）。这些类型的跨线程使用不在本口径内，
#     运行时串行化判据（isUnsafeManagedObject）照旧覆盖它们。
#   - __new__不做入口检查（它定义所有权）；__del__的入口做"回到所有者线程执行"
#     的委托（第259轮起，63二·2的答复(iii)）：所有者已退役时就地执行。
OWNER_THREAD_FIELD_NAME: str = "$ownerThread"


def is_owner_tracked_class(cls: "ClassName") -> bool:
    """判断类的实例是否带"创建线程"字段、方法入口是否做所有权检查。

    判据（见OWNER_THREAD_FIELD_NAME）：
      - 结构体由编译器生成：有$$vtable字段、不是cpart类、布局不受运行库固定；
      - 自身或某个**源码**祖先以`wrapper`/`unsafe`声明（is_source_wrapper /
        is_unsafe；编译器内置类的wrapper声明标记也算，但它们都因布局固定被排除）；
      - 祖先链上（除根object的公共前缀外）不得出现布局固定的类：那些类的
        对象由运行库按自己的结构体分配，子类字段之外的读写会越界
        （RuntimeException等异常类因此不跟踪——异常对象本就跨线程传播）。
    泛型实例按其模板判定（is_source_wrapper已按模板给出，固定的布局也查模板）。
    """
    if cls.is_c_part or cls.has_fixed_field_layout or not cls.has_vtable_property:
        return False
    origin: Optional["ClassName"] = cls._generic_origin
    if origin is not None and (origin.is_c_part or origin.has_fixed_field_layout):
        return False
    found: bool = False
    cursor: Optional["ClassName"] = cls
    while cursor is not None and cursor.parent is not None:
        # 根（object）的固定布局是所有类共有的三字段前缀，不算"运行库自有布局"
        if cursor.has_fixed_field_layout:
            return False
        # is_source_wrapper对泛型实例已按模板给出；is_unsafe没有这一委托，
        # 故泛型unsafe实例要再看模板（否则`unsafe class U::<T>`的实例
        # 会被漏判成"非受管"）
        local: "ClassName" = cursor._generic_origin or cursor
        if cursor.is_source_wrapper or cursor.is_unsafe \
                or local.is_source_wrapper or local.is_unsafe:
            found = True
        cursor = cursor.parent
    # 循环在parent为None的**根类**处停下，根自身没被检查：object的固定布局是
    # 所有类共有的三字段前缀（不算运行库自有布局），但**别的根**（运行库的
    # Exception/Stat等内置类，parent为None）必须查——否则`class E extends
    # Exception`会被当成受管类，多出$ownerThread字段与守卫/适配函数，与"异常族
    # 不跟踪"的边界不符（见.ai_changes/0.1/259五·5）。
    if cursor is not None and cursor is not Object and cursor.has_fixed_field_layout:
        return False
    return found


def may_have_tracked_dynamic_type(cls: "ClassName") -> bool:
    """判断类的实例方法入口是否要按**动态类型**检查线程所有权（见is_owner_tracked_class）。

    定义在**普通基类**上的方法（如`class P { sq inc() {...} }` +
    `wrapper class W extends P`）自己的静态接收者没有`$ownerThread`字段，但
    运行期的对象可能是受管的wrapper/unsafe实例（W）——方法入口于是改问对象的
    类型信息（见runtime.h的viola$lang$objectOwnerToken），跨线程时照样拒绝
    （.ai_changes/0.1/258五·258.2）。

    判据：结构体由编译器生成、不是接口、布局不固定（含祖先链上的非根固定类——
    受管子类因此不可能存在）、**非final**（final类不可被继承，动态类型就是
    自身；自身不受管时无需检查）。自身或祖先受管的类走上一条**静态**检查，
    不在此列。抽象类要算：它的方法会被具体子类继承，子类可能是受管类。
    """
    if cls.is_c_part or not cls.has_vtable_property or cls.is_interface:
        return False
    if cls.has_fixed_field_layout or cls.is_final:
        return False
    origin: Optional["ClassName"] = cls._generic_origin
    if origin is not None and (origin.is_c_part or origin.has_fixed_field_layout):
        return False
    cursor: Optional["ClassName"] = cls
    while cursor is not None and cursor.parent is not None:
        if cursor.has_fixed_field_layout:
            return False
        local: "ClassName" = cursor._generic_origin or cursor
        if cursor.is_source_wrapper or cursor.is_unsafe \
                or local.is_source_wrapper or local.is_unsafe:
            # 静态类型自身受管：由_ownership_guard_text的静态分支处理
            return False
        cursor = cursor.parent
    # 根类自身的固定布局同样要看（object除外，见is_owner_tracked_class的说明）：
    # 以Exception/Stat等为根的类不允许受管子类存在，也不参与动态检查
    if cursor is not None and cursor is not Object and cursor.has_fixed_field_layout:
        return False
    return True

# 切片类型名称
# start/end/step为**只读**成员（见.ai_changes/0.1/209二.4）：区间值只能经`:`字面量
# 构造，"下界/上界是否被写出"由字面量当时的形态决定（运行库的hasStart/hasEnd），
# 逐个字段赋值不会更新这两个标志，结果与用户的直觉不符（如把1:3的step改成负步长
# 后，下界仍是"写出的1"）；且hasStart/hasEnd根本不是可访问的属性（只有cpart能写）。
# 读取不受影响。
SliceTypeName = ClassName(VIOLA_INIT, VIOLA_LANG, "slice", None, False, False)
# 内置类的字段C名由runtime.h固定（见PropertyVariableName.c_self_name）
SliceTypeName.mark_fixed_field_layout()
SliceTypeName.add_property(VIOLA_INIT, "start", SIZE_T, Modifier.PUBLIC, False, False, True)
SliceTypeName.add_property(VIOLA_INIT, "end", SIZE_T, Modifier.PUBLIC, False, False, True)
SliceTypeName.add_property(VIOLA_INIT, "step", SIZE_T, Modifier.PUBLIC, False, False, True)

# 字符串类型名称
StringTypeName = ClassName(VIOLA_INIT, VIOLA_LANG, "string", None, False, False)
# string是手册列明的wrapper类（"async string s = text.lower();"、字符串比较、
# string.fromInt等按串行化口径就地同步执行，见手册"并发"）：编译器内置类型以
# is_wrapper=False构造，原先只在`wrapper class string {...}`声明绑定到**该模块
# 读到的那个ClassName实例**时补记标记（symbol._read_class_decl），前端各处
# 使用的本全局对象因而一直不是source wrapper——touches_wrapper_object对
# 字符串接收者/实参恒判否，这些调用仍入队为真异步、异常在首次使用的等待点
# 才抛出（探针agExpl253C/s10*；.ai_changes/0.1/253二.11的答复"按(a)修复"）。
# 内置string在所有模块都可用、语义上始终是wrapper类，故在构造处直接标记。
StringTypeName.mark_source_wrapper()
# 内置类的字段C名由runtime.h固定（见PropertyVariableName.c_self_name）
StringTypeName.mark_fixed_field_layout()
StringTypeName.add_property(VIOLA_INIT, "length", SIZE_T, Modifier.PUBLIC, False)
# 注意：string的`data`**不再**作为属性暴露（见.ai_changes/0.1/209五）。
# runtime.h的struct viola$lang$string里data是裸指针`viola$lang$uint16 *`，其指向的
# 缓冲区前面**没有**数组头（$refCount/size/data/$del），而原先这里把它登记为
# `uint16[]`类型的属性：`s.data.length()`按数组布局解析裸指针，读到的是相邻堆数据
# （实测"aB3d"得2097268），`uint16[] d = s.data; d[0]`则访问违例（rc=0xC0000005）。
# 需要字节访问时用`s.unicode()`（副本）或viola.io/os的字节接口；手册从未把`data`
# 列为API，故直接移除该属性（改后`s.data`是"Property data is not defined"的编译期错误）。
# 注意（.ai_changes/0.1/第38条）：内置构造函数的注册已移除，
# 构造函数在viola/language.vla等声明文件中声明（如string的__new__）。
StringTypeName.add_method(
    "__del__", MethodName(
        VIOLA_INIT, StringTypeName, "__del__", FunctionTypeName(VIOLA_INIT, [], []), False,
        False, [], [], Modifier.PRIVATE, True, True
    )
)


def _add_native_method(
        cls: ClassName, name: str, arg_types: list[TypeName], ret_types: list[TypeName],
        arg_names: list[str], ret_names: list[str], modifier: Modifier = Modifier.PUBLIC,
        is_static: bool = False
) -> None:
    """向内置类注册一个原生方法（实现由运行库提供）。"""
    cls.add_method(name, MethodName(
        VIOLA_INIT, cls, name, FunctionTypeName(VIOLA_INIT, arg_types, ret_types), False,
        is_static, arg_names, ret_names, modifier, True, True
    ))


# 字符串方法（0.1运行库，实现于viola_libs/viola/lang/string.c）。
# 注册顺序决定C名称中的重载序号（$_0、$_1等）。
_add_native_method(StringTypeName, "__add__", [StringTypeName], [StringTypeName], ["s"], ["result"])
_add_native_method(StringTypeName, "__eq__", [StringTypeName], [BOOL], ["s"], ["result"])
# 比较运算符（按码点比较，与CPython一致；实现见viola_libs/viola/lang/string.c）
# （见.ai_changes/0.1/218一.18：CPython按码点比较，本库的string是UTF-16，故实现里
# 解码代理对后比较，避免"非BMP字符与U+E000..U+FFFF之间"的次序与之相反）
_add_native_method(StringTypeName, "__ge__", [StringTypeName], [BOOL], ["s"], ["result"])
_add_native_method(StringTypeName, "__gt__", [StringTypeName], [BOOL], ["s"], ["result"])
_add_native_method(StringTypeName, "__getitem__", [INT64], [StringTypeName], ["index"], ["ch"])
_add_native_method(StringTypeName, "__getitem__", [SliceTypeName], [StringTypeName], ["s"], ["result"])
_add_native_method(StringTypeName, "__le__", [StringTypeName], [BOOL], ["s"], ["result"])
_add_native_method(StringTypeName, "__lt__", [StringTypeName], [BOOL], ["s"], ["result"])
_add_native_method(StringTypeName, "__mul__", [UINT64], [StringTypeName], ["times"], ["result"])
_add_native_method(StringTypeName, "__ne__", [StringTypeName], [BOOL], ["s"], ["result"])
_add_native_method(StringTypeName, "__rmul__", [UINT64], [StringTypeName], ["times"], ["result"])
_add_native_method(StringTypeName, "concat", [StringTypeName], [StringTypeName], ["s"], ["result"])
_add_native_method(StringTypeName, "endswith", [StringTypeName], [BOOL], ["s"], ["result"])
_add_native_method(StringTypeName, "endsWith", [StringTypeName], [BOOL], ["s"], ["result"])
_add_native_method(StringTypeName, "isascii", [], [BOOL], [], ["result"])
_add_native_method(StringTypeName, "join", [ArrayTypeName(VIOLA_INIT, StringTypeName)], [StringTypeName],
                   ["s"], ["result"])
_add_native_method(StringTypeName, "length", [], [SIZE_T], [], ["result"])
_add_native_method(StringTypeName, "lower", [], [StringTypeName], [], ["result"])
_add_native_method(StringTypeName, "replace", [StringTypeName, StringTypeName], [StringTypeName],
                   ["old", "new"], ["result"])
_add_native_method(StringTypeName, "repeat", [UINT64], [StringTypeName], ["times"], ["result"])
_add_native_method(StringTypeName, "rsplit", [StringTypeName], [ArrayTypeName(VIOLA_INIT, StringTypeName)],
                   ["s"], ["results"])
_add_native_method(StringTypeName, "rsplit", [StringTypeName, UINT64], [ArrayTypeName(VIOLA_INIT, StringTypeName)],
                   ["s", "maxsplit"], ["results"])
_add_native_method(StringTypeName, "slice", [INT64, INT64], [StringTypeName], ["start", "end"], ["result"])
_add_native_method(StringTypeName, "split", [StringTypeName], [ArrayTypeName(VIOLA_INIT, StringTypeName)],
                   ["s"], ["results"])
_add_native_method(StringTypeName, "split", [StringTypeName, UINT64], [ArrayTypeName(VIOLA_INIT, StringTypeName)],
                   ["s", "maxsplit"], ["results"])
_add_native_method(StringTypeName, "startswith", [StringTypeName], [BOOL], ["s"], ["result"])
_add_native_method(StringTypeName, "startsWith", [StringTypeName], [BOOL], ["s"], ["result"])
_add_native_method(StringTypeName, "unicode", [], [ArrayTypeName(VIOLA_INIT, UINT16)], [], ["result"])
_add_native_method(StringTypeName, "upper", [], [StringTypeName], [], ["result"])
# 0.1新增方法（实现于viola_libs/viola/lang/string.c，注册顺序决定重载序号）
_add_native_method(StringTypeName, "count", [StringTypeName], [UINT32], ["sub"], ["result"])
_add_native_method(StringTypeName, "find", [StringTypeName], [UINT32], ["sub"], ["result"])
_add_native_method(StringTypeName, "rfind", [StringTypeName], [UINT32], ["sub"], ["result"])
_add_native_method(StringTypeName, "index", [StringTypeName], [UINT32], ["sub"], ["result"])
_add_native_method(StringTypeName, "rindex", [StringTypeName], [UINT32], ["sub"], ["result"])
_add_native_method(StringTypeName, "float", [], [FLOAT64], [], ["result"])
_add_native_method(StringTypeName, "int", [], [INT64], [], ["result"])
_add_native_method(StringTypeName, "int", [UINT8], [INT64], ["base"], ["result"])
_add_native_method(StringTypeName, "fromInt", [INT64], [StringTypeName], ["value"], ["result"], is_static=True)
_add_native_method(StringTypeName, "fromInt", [INT64, UINT8], [StringTypeName], ["value", "base"], ["result"], is_static=True)
_add_native_method(StringTypeName, "fromFloat", [FLOAT64], [StringTypeName], ["value"], ["result"], is_static=True)
_add_native_method(StringTypeName, "isalnum", [], [BOOL], [], ["result"])
_add_native_method(StringTypeName, "isalpha", [], [BOOL], [], ["result"])
_add_native_method(StringTypeName, "isdecimal", [], [BOOL], [], ["result"])
_add_native_method(StringTypeName, "isdigit", [], [BOOL], [], ["result"])
_add_native_method(StringTypeName, "isidentifier", [], [BOOL], [], ["result"])
_add_native_method(StringTypeName, "islower", [], [BOOL], [], ["result"])
_add_native_method(StringTypeName, "isnumeric", [], [BOOL], [], ["result"])
_add_native_method(StringTypeName, "isprintable", [], [BOOL], [], ["result"])
_add_native_method(StringTypeName, "isspace", [], [BOOL], [], ["result"])
_add_native_method(StringTypeName, "isupper", [], [BOOL], [], ["result"])
_add_native_method(StringTypeName, "ljust", [UINT32, StringTypeName], [StringTypeName],
                   ["length", "fillChar"], ["result"])
_add_native_method(StringTypeName, "lstrip", [], [StringTypeName], [], ["result"])
_add_native_method(StringTypeName, "lstrip", [StringTypeName], [StringTypeName], ["toRemove"], ["result"])
_add_native_method(StringTypeName, "rjust", [UINT32, StringTypeName], [StringTypeName],
                   ["length", "fillChar"], ["result"])
_add_native_method(StringTypeName, "rstrip", [], [StringTypeName], [], ["result"])
_add_native_method(StringTypeName, "rstrip", [StringTypeName], [StringTypeName], ["toRemove"], ["result"])
_add_native_method(StringTypeName, "strip", [], [StringTypeName], [], ["result"])
_add_native_method(StringTypeName, "strip", [StringTypeName], [StringTypeName], ["toRemove"], ["result"])
_add_native_method(StringTypeName, "swapcase", [], [StringTypeName], [], ["result"])
_add_native_method(StringTypeName, "zfill", [UINT32], [StringTypeName], ["length"], ["result"])
_add_native_method(StringTypeName, "replace", [StringTypeName, StringTypeName, UINT32], [StringTypeName],
                   ["oldSub", "newSub", "count"], ["result"])

# 值到字符串的转换（见.ai_changes/0.1/166）：基本类型不是类、没有方法表，
# 故x.toString()按x的静态类型解析到这里的静态转换函数（_TO_STRING_HELPERS）。
# 注册顺序决定C名称中的重载序号，故新增项应追加在末尾。
_add_native_method(StringTypeName, "_int32ToString", [INT32], [StringTypeName], ["value"], ["result"], is_static=True)
_add_native_method(StringTypeName, "_int64ToString", [INT64], [StringTypeName], ["value"], ["result"], is_static=True)
_add_native_method(StringTypeName, "_uint32ToString", [UINT32], [StringTypeName], ["value"], ["result"], is_static=True)
_add_native_method(StringTypeName, "_uint64ToString", [UINT64], [StringTypeName], ["value"], ["result"], is_static=True)
_add_native_method(StringTypeName, "_float64ToString", [FLOAT64], [StringTypeName], ["value"], ["result"], is_static=True)
_add_native_method(StringTypeName, "_boolToString", [BOOL], [StringTypeName], ["value"], ["result"], is_static=True)
_add_native_method(StringTypeName, "_stringToString", [StringTypeName], [StringTypeName], ["value"], ["result"],
                   is_static=True)
# 未定义toString的类的默认转换：返回"<类名>"（见.ai_changes/0.1/175(b)）
_add_native_method(StringTypeName, "_objectToString", [VOID_PTR], [StringTypeName], ["value"], ["result"],
                   is_static=True)
# 前后缀移除与字节编解码（与CPython同名方法对齐；实现于viola_libs/viola/lang/string.c）。
# lang.vla里的声明次序必须与此处一致：新的方法首次出现，重载序号按此顺序编号
# （encode()是$_0、encode(encoding)是$_1；decode同理）。
_add_native_method(StringTypeName, "removeprefix", [StringTypeName], [StringTypeName],
                   ["prefix"], ["result"])
_add_native_method(StringTypeName, "removesuffix", [StringTypeName], [StringTypeName],
                   ["suffix"], ["result"])
_add_native_method(StringTypeName, "encode", [], [ArrayTypeName(VIOLA_INIT, UINT8)], [], ["result"])
_add_native_method(StringTypeName, "encode", [StringTypeName], [ArrayTypeName(VIOLA_INIT, UINT8)],
                   ["encoding"], ["result"])
_add_native_method(StringTypeName, "decode", [ArrayTypeName(VIOLA_INIT, UINT8)], [StringTypeName],
                   ["data"], ["result"], is_static=True)
_add_native_method(StringTypeName, "decode", [ArrayTypeName(VIOLA_INIT, UINT8), StringTypeName],
                   [StringTypeName], ["data", "encoding"], ["result"], is_static=True)
# 第269轮新增（CPython对齐，见.ai_changes/0.1/269与lang.vla的同名声明；lang.vla里的
# 声明次序必须与此处一致）：capitalize/title/casefold只映射ASCII字母；
# center的两个重载（无fillChar与带fillChar）；partition/rpartition返回三个
# string（before/middle/after）。
_add_native_method(StringTypeName, "capitalize", [], [StringTypeName], [], ["result"])
_add_native_method(StringTypeName, "title", [], [StringTypeName], [], ["result"])
_add_native_method(StringTypeName, "center", [UINT32], [StringTypeName], ["width"], ["result"])
_add_native_method(StringTypeName, "center", [UINT32, StringTypeName], [StringTypeName],
                   ["width", "fillChar"], ["result"])
_add_native_method(StringTypeName, "casefold", [], [StringTypeName], [], ["result"])
_add_native_method(StringTypeName, "partition", [StringTypeName],
                   [StringTypeName, StringTypeName, StringTypeName],
                   ["sep"], ["before", "middle", "after"])
_add_native_method(StringTypeName, "rpartition", [StringTypeName],
                   [StringTypeName, StringTypeName, StringTypeName],
                   ["sep"], ["before", "middle", "after"])


# 内置类（当前只有string）的原生方法$async声明与所需元组结构体的文本（见开发疑问
# 记录218二.4）。这些类没有模块头文件（其方法在这里以_add_native_method内置注册、
# 不产生ClassDef，故MethodName不会经SqDef.header_no_wrap输出声明）：其**同步**
# 原型由运行库头文件提供（lang/string.h，随runtime.h被编译命令强包含），而$async
# 原型既不在运行库头文件里、也不在编译器生成的模块头里，用户代码里的异步调用点
# 便看不到声明（C阶段报use of undeclared identifier '<C名>$async'）；调用方若不
# import viola.lang，lang.vla.h（那里有这些声明）也不会生成。
# 处理办法与数组类型相同（见_array_async_decl_text/_array_async_tuple_defs_text）：
# 生成"所需元组结构体 + $async声明"的文本，由type_def_texts()随类型定义输出到
# **每个**模块头文件——与元组/数组typedef一样"所有模块头都带一份"，因而不依赖
# 哪个模块先编译（并行编译时线程交错不影响输出，见.ai_changes/0.1/117）。
# 声明文本手写而不经MethodName.as_async()：函数类型有登记副作用
# （FunctionTypeName.__init__会register_function_type并构造两个TupleTypeName），
# 那会把内置类的全部async函数指针typedef灌进各模块头。
_BUILTIN_NATIVE_ASYNC_TEXTS_CACHE: Optional[list[str]] = None


def _builtin_native_async_texts_impl() -> list[str]:
    """（实现，见builtin_native_async_decl_texts的说明）按快照拼出文本。"""
    tuple_defs: dict[str, str] = {}
    decls: list[str] = []
    for method in _BUILTIN_NATIVE_METHODS_SNAPSHOT:
        # 实例方法的实参已含接收者（见MethodName.__init__把cls插在首位）
        args: list[TypeName] = method.type.args
        rets: list[TypeName] = method.type.returns
        args_name: str = TupleTypeName.c_name_of(args)
        rets_name: str = TupleTypeName.c_name_of(rets)
        if args_name not in tuple_defs:
            tuple_defs[args_name] = SymbolTable._tuple_typedef_text(
                args_name, [t.c_calling_name for t in args])
        if rets_name not in tuple_defs:
            tuple_defs[rets_name] = SymbolTable._tuple_typedef_text(
                rets_name, [t.c_calling_name for t in rets])
        decls.append(f"void {method.name}$async({args_name} * params, "
                     f"{rets_name} * returns, {LISTENER_T} *listener);")
    result: list[str] = [tuple_defs[name] for name in sorted(tuple_defs)]
    result.append("/* 内置类的原生方法$async声明（实现由运行库提供，见.ai_changes/0.1/218二.4） */")
    result.extend(decls)
    return result


def builtin_native_async_decl_texts() -> list[str]:
    """获取内置类原生方法的$async声明与所需元组结构体的文本（见.ai_changes/0.1/218二.4）。

    元组结构体按C名去重后按名排序、声明按方法C名排序，故输出确定。文本的内容
    只取决于导入时固定的方法快照（见_BUILTIN_NATIVE_METHODS_SNAPSHOT）：若改为
    取"此刻的方法表"，import过viola.lang的模块会让string的方法表多出.vla里登记的
    方法（如__new__），同一工程两次编译可能得到不同的头文件（并行编译的模块
    写作时机不定）。首次拼出后缓存（拼文本要用SymbolTable，而它在本模块后段才
    定义，故不能在本函数定义处就求值）。
    """
    global _BUILTIN_NATIVE_ASYNC_TEXTS_CACHE
    if _BUILTIN_NATIVE_ASYNC_TEXTS_CACHE is None:
        _BUILTIN_NATIVE_ASYNC_TEXTS_CACHE = _builtin_native_async_texts_impl()
    return _BUILTIN_NATIVE_ASYNC_TEXTS_CACHE


# 内置类原生方法的**导入时快照**：此刻任何.vla都还没读，string（StringTypeName）
# 的方法表里只有上面这些内置注册；按C名排序使文本与注册顺序的调整无关
_BUILTIN_NATIVE_METHODS_SNAPSHOT: list[MethodName] = sorted(
    [m for m in StringTypeName.methods.values() if m.is_native], key=lambda m: m.name)


# x.toString()的类型映射：基本类型名 -> (string类上的静态转换函数名, 该函数的形参类型)。
# 较窄的整型/浮点型按C的隐式转换传给更宽的形参（见.ai_changes/0.1/166）。
_TO_STRING_HELPERS: dict[str, tuple[str, TypeName]] = {
    INT8.name: ("_int32ToString", INT32),
    INT16.name: ("_int32ToString", INT32),
    INT32.name: ("_int32ToString", INT32),
    INT64.name: ("_int64ToString", INT64),
    UINT.name: ("_uint32ToString", UINT32),
    UINT8.name: ("_uint32ToString", UINT32),
    UINT16.name: ("_uint32ToString", UINT32),
    UINT32.name: ("_uint32ToString", UINT32),
    UINT64.name: ("_uint64ToString", UINT64),
    FLOAT.name: ("_float64ToString", FLOAT64),
    FLOAT32.name: ("_float64ToString", FLOAT64),
    FLOAT64.name: ("_float64ToString", FLOAT64),
    LONG_DOUBLE.name: ("_float64ToString", FLOAT64),
    DOUBLE.name: ("_float64ToString", FLOAT64),
    FLOAT128.name: ("_float64ToString", FLOAT64),
    BOOL.name: ("_boolToString", BOOL),
    StringTypeName.name: ("_stringToString", StringTypeName),
}


def get_to_string_method(caller_type: TypeName) -> Optional[MethodName]:
    """获取把caller_type类型的值转换为字符串的静态方法（无则返回None）。

    见.ai_changes/0.1/166：基本类型不是类、没有方法表，x.toString()由编译器按
    x的静态类型解析到string类上的静态转换函数。

    见.ai_changes/0.1/175(b)：类类型的toString约定——类自身（含继承）定义了
    `fn toString() -> (string result);`时由其方法表解析（此处返回None），
    否则用默认转换返回类名。

    枚举类型的值在C层即其基于类型（见参考手册"枚举"），故按基于类型选择转换
    函数：原先按类型名查表，枚举名不在表中且不是类，`.toString()`因此报出
    "Variable to get attribute is not a class type"（见.ai_changes/0.1/200）。

    元组类型的toString由编译器注入其方法表（见_get_tuple_to_string_method），
    故此处直接返回None交常规方法查找：可渲染的元组命中注入的方法，不可渲染的
    元组（含ptr/函数值等成员）报出明确的方法不存在错误。不加这一句，不可渲染的
    元组会落到下面的默认转换分支（元组是指针吗？不是），照样报出
    "Argument 1 (value) of _objectToString: (ptr, int32) cannot be converted to
    ptr."——用户看不出真正原因（见.ai_changes/0.1/220）。
    """
    if isinstance(caller_type, TupleTypeName):
        return None
    if isinstance(caller_type, EnumName):
        return get_to_string_method(caller_type.based_type)
    helper: Optional[tuple[str, TypeName]] = _TO_STRING_HELPERS.get(caller_type.name)
    if helper is not None:
        return StringTypeName.methods.get((helper[0], (helper[1],)))
    if isinstance(caller_type, ArrayTypeName):
        # 数组的toString同理（.ai_changes/0.1/262二.3）：元素可渲染时由编译器注入的
        # toString提供`[1, 2, 3]`形态（返回None交常规方法查找）；元素不可渲染时
        # 退回类的默认转换，与原行为一致。空数组字面量没有具体元素类型，保持
        # 默认转换（与改前一致）。
        if not isinstance(caller_type, EmptyArrayTypeName) \
                and array_to_string_supported(caller_type):
            return None
        return StringTypeName.methods.get(("_objectToString", (VOID_PTR,)))
    if isinstance(caller_type, ClassName) and not caller_type.is_generic \
            and not caller_type.is_c_part:
        # 继承了toString的类由常规方法查找解析（含继承来的方法）
        if any(name == "toString" for (name, _) in caller_type.methods):
            return None
        return StringTypeName.methods.get(("_objectToString", (VOID_PTR,)))
    return None

# 函数值类型（viola.lang.function，0.1起，见versions_dev_plan_zh.md）。
# 所有函数（无论静态还是动态）作为值使用时均封装为
# viola$lang$function$Function结构体（见viola_libs/viola/runtime.h）。
# SyncPtr/AsyncPtr为不透明函数指针类型（cpart类，不生成结构体）。
SyncPtrTypeName: ClassName = ClassName(VIOLA_INIT, VIOLA_LANG_FUNCTION, "SyncPtr", None, False, True)
AsyncPtrTypeName: ClassName = ClassName(VIOLA_INIT, VIOLA_LANG_FUNCTION, "AsyncPtr", None, False, True)
FunctionTypeClsName: ClassName = ClassName(VIOLA_INIT, VIOLA_LANG_FUNCTION, "Function", None, False, False)
# 内置类的字段C名由runtime.h固定（见PropertyVariableName.c_self_name）
FunctionTypeClsName.mark_fixed_field_layout()
FunctionTypeClsName.add_property(VIOLA_INIT, "asyncPtr", AsyncPtrTypeName, Modifier.PUBLIC, False)
FunctionTypeClsName.add_property(VIOLA_INIT, "syncPtr", SyncPtrTypeName, Modifier.PUBLIC, False)
FunctionTypeClsName.add_property(VIOLA_INIT, "$capture", VOID_PTR, Modifier.PUBLIC, False)
FunctionTypeClsName.add_property(VIOLA_INIT, "argNames", ArrayTypeName(VIOLA_INIT, StringTypeName),
                                Modifier.PUBLIC, False)
# 形参类型表：与argNames平行、等长，元素为运行期类型标签（基本数据类型/ptr）
# 或类的TypeInfo；元素为NULL表示该位置不做动态类型检查（见runtime.h的
# Function结构体与.ai_changes/0.1/197一.3）
FunctionTypeClsName.add_property(VIOLA_INIT, "argTypes", ArrayTypeName(VIOLA_INIT, VOID_PTR),
                                Modifier.PUBLIC, False)

# 全局资源管理器请求类型（viola.lang.global_resource_manager._Request，0.1起）。
# C结构体为viola$lang$global_resource_manager$Request（第一个成员为请求类型编码）。
RequestTypeClsName: ClassName = ClassName(VIOLA_INIT, [], "viola$lang$global_resource_manager$Request",
                                          None, False, True)
# 内置类的字段C名由global_resource_manager.h固定（见PropertyVariableName.c_self_name）
RequestTypeClsName.mark_fixed_field_layout()
RequestTypeClsName.add_property(VIOLA_INIT, "type", UINT32, Modifier.PUBLIC, False)

SliceTypeName.add_method(
    "__del__", MethodName(
        VIOLA_INIT, SliceTypeName, "__del__", FunctionTypeName(VIOLA_INIT, [], []), False,
        False, [], [], Modifier.PRIVATE, True, True
    )
)

ExceptionTypeName = ClassName(VIOLA_INIT, VIOLA_LANG_EXCEPTION, "Exception", None, False, False)
# 内置类的字段C名由runtime.h/exception.c固定（见PropertyVariableName.c_self_name）
ExceptionTypeName.mark_fixed_field_layout()
# 与运行库viola$lang$exception$Exception结构体一致的字段
ExceptionTypeName.add_property(VIOLA_INIT, "$refCount", UINT32, Modifier.PRIVATE, False)
ExceptionTypeName.add_property(VIOLA_INIT, "$parent", VOID_PTR, Modifier.PRIVATE, False)
ExceptionTypeName.add_property(VIOLA_INIT, "$$vtable", VOID_PTR, Modifier.PUBLIC, False)
ExceptionTypeName.add_property(VIOLA_INIT, "message", StringTypeName, Modifier.PUBLIC, False)
# 被抑制的异常链表（见.ai_changes/0.1/196）：必须与运行库viola$lang$exception$Exception
# 的字段一一对应，否则派生类的C结构体会在这些字段的偏移处安放自己的成员，
# 运行库写$suppressed/$suppressedNext时会越过分配长度（堆破坏）
ExceptionTypeName.add_property(VIOLA_INIT, "$suppressed", VOID_PTR, Modifier.PRIVATE, False)
ExceptionTypeName.add_property(VIOLA_INIT, "$suppressedNext", VOID_PTR, Modifier.PRIVATE, False)
# 抛出位置（见.ai_changes/0.1/216二.6）：与运行库runtime.h同序同类型（$file是
# 静态C字符串的指针，用VOID_PTR表示——C侧是const char *，两者大小与对齐一致，
# 与$suppressed的写法相同；$line是viola$lang$uint32，0表示"无位置信息"）。
# 字段必须置于末尾：既是既有字段偏移不变的要求，也避免派生类（RuntimeException）
# 的成员错位。
ExceptionTypeName.add_property(VIOLA_INIT, "$file", VOID_PTR, Modifier.PRIVATE, False)
ExceptionTypeName.add_property(VIOLA_INIT, "$line", UINT32, Modifier.PRIVATE, False)
# 注意（.ai_changes/0.1/第38条）：内置构造函数的注册已移除，
# 构造函数在viola/lang/exception.vla声明文件中声明。
_exception_what = MethodName(
    VIOLA_INIT,
    ExceptionTypeName,
    "what",
    FunctionTypeName(
        VIOLA_INIT, [], [StringTypeName]
    ),
    False,
    False,
    [],
    ["result"],
    Modifier.PUBLIC,
    True,
    True
)
ExceptionTypeName.add_method(
    "what",
    _exception_what
)
ExceptionTypeName.add_method(
    "__del__", MethodName(
        VIOLA_INIT, ExceptionTypeName, "__del__", FunctionTypeName(VIOLA_INIT, [], []), False,
        False, [], [], Modifier.PRIVATE, True, True
    )
)


def _register_exception_subclass(
        self_name: str, parent: ClassName = ExceptionTypeName) -> ClassName:
    """创建并返回一个异常子类的内置类条目（见.ai_changes/0.1/227二.1、228二.1）。

    这些类（ValueError、OSError家族、LookupError/IndexError、TypeError）与Exception
    同族：C结构体、$$vtable、构造函数与析构函数都由运行库提供
    （viola_libs/viola/runtime.h与viola/lang/exception.c），子类不增加字段，
    结构体与Exception逐字段相同。parent给出继承链上的父类（默认Exception；
    IndexError的父类是LookupError，见.ai_changes/0.1/228二.1）：它决定编译器侧的
    继承关系（可赋值性、shared_parent、catch的编译期检查等）与C侧虚表的$parent
    （后者由运行库写在lang/exception.c里，两处必须一致）。
    这里把它们登记成编译器内置类，viola/lang/exception.vla里的wrapper声明据此
    绑定到本条目（与Exception同一写法，见_read_class_decl的绑定分支）。
    登记时并入parent的属性与方法（属性即C结构体的字段），使这些类的实例
    同样可以读message、调用what()；构造函数与析构函数由.vla声明、
    运行库实现（_read_method_decl按声明登记）。
    """
    cls: ClassName = ClassName(VIOLA_INIT, VIOLA_LANG_EXCEPTION, self_name,
                               parent, False, False)
    for prop_name, prop in parent.properties.items():
        if prop_name not in cls.properties:
            cls.add_property_object(prop_name, prop)
            # 与_read_class_decl同口径：这些成员的存储不属于本类（D3）
            cls._inherited_property_names.add(prop_name)
    for key, method in parent.methods.items():
        # 析构函数不并入：每个类有自己的析构入口（运行库按类提供，
        # 使catch (子类 e)的收尾释放直接调用本类的入口），由.vla的声明登记
        if key[0] == "__del__" or key in cls._methods:
            continue
        cls._methods[key] = method
    return cls


ValueErrorTypeName: ClassName = _register_exception_subclass("ValueError")
OSErrorTypeName: ClassName = _register_exception_subclass("OSError")
FileNotFoundErrorTypeName: ClassName = _register_exception_subclass("FileNotFoundError")
FileExistsErrorTypeName: ClassName = _register_exception_subclass("FileExistsError")
PermissionErrorTypeName: ClassName = _register_exception_subclass("PermissionError")
IsADirectoryErrorTypeName: ClassName = _register_exception_subclass("IsADirectoryError")
NotADirectoryErrorTypeName: ClassName = _register_exception_subclass("NotADirectoryError")
UnsupportedOperationTypeName: ClassName = _register_exception_subclass("UnsupportedOperation")
# LookupError与IndexError（见.ai_changes/0.1/228二.1的答复）：CPython的继承链是
# IndexError -> LookupError -> Exception，故IndexError的编译器侧父类是LookupError
# （与lang/exception.c里两个虚表的$parent一致）
LookupErrorTypeName: ClassName = _register_exception_subclass("LookupError")
IndexErrorTypeName: ClassName = _register_exception_subclass("IndexError", LookupErrorTypeName)
# TypeError（见.ai_changes/0.1/228二.1的答复）：函数值调用的实参类型不符/关键字名
# 不在形参表（运行库的argumentTypeError/keywordNameError按本类抛出）
TypeErrorTypeName: ClassName = _register_exception_subclass("TypeError")
# UnicodeError族（见.ai_changes/0.1/269二.9的答复"考虑引入UnicodeError"）：继承链对齐
# CPython 3.14——UnicodeError的父类是ValueError，UnicodeEncodeError/UnicodeDecodeError
# 的父类是UnicodeError（与lang/exception.c里三个虚表的$parent一致），故
# catch (ValueError e)接得住本族全部三个类、catch (UnicodeError e)接得住两个子类。
UnicodeErrorTypeName: ClassName = _register_exception_subclass("UnicodeError", ValueErrorTypeName)
UnicodeEncodeErrorTypeName: ClassName = _register_exception_subclass(
    "UnicodeEncodeError", UnicodeErrorTypeName)
UnicodeDecodeErrorTypeName: ClassName = _register_exception_subclass(
    "UnicodeDecodeError", UnicodeErrorTypeName)
# 全部异常子类：_init_builtin_types据此登记，别处按需遍历（如"能否被继承"的判据）
EXCEPTION_SUBCLASS_TYPE_NAMES: list[ClassName] = [
    ValueErrorTypeName, OSErrorTypeName, FileNotFoundErrorTypeName, FileExistsErrorTypeName,
    PermissionErrorTypeName, IsADirectoryErrorTypeName, NotADirectoryErrorTypeName,
    UnsupportedOperationTypeName, LookupErrorTypeName, IndexErrorTypeName, TypeErrorTypeName,
    UnicodeErrorTypeName, UnicodeEncodeErrorTypeName, UnicodeDecodeErrorTypeName,
]
# ClassTypeInfo由运行库提供的类（见.ai_changes/0.1/227二.1）：Exception与其子类。
# 它们的$$vtable定义在viola/lang/exception.c，与编译器为普通类生成的那个同一
# 形状，故可以参与动态转换的运行期检查（(as ValueError)e）、也可以作为函数值的
# 形参类型信息（见runtime_type_tag_expression）；其余绑定类（string/slice/object/
# file/_Request）没有ClassTypeInfo，运行期分辨不出，一律用"非值类型"常量。
_RUNTIME_CLASS_TYPE_INFO_NAMES: set[str] = {
    ExceptionTypeName.name,
    *(cls.name for cls in EXCEPTION_SUBCLASS_TYPE_NAMES),
}


def has_runtime_class_type_info(t: ClassName) -> bool:
    """判断该类的ClassTypeInfo是否由运行库提供（见_RUNTIME_CLASS_TYPE_INFO_NAMES）。"""
    return t.name in _RUNTIME_CLASS_TYPE_INFO_NAMES
# 内置泛型指针类型（unsafe Pointer::<T>），C层表示为void *
PointerGenericClassName: ClassName = ClassName(VIOLA_INIT, VIOLA_LANG, "Pointer", None, False, False, ["T"])

_perror = FunctionName(
    VIOLA_INIT,
    VIOLA_IO,
    "perror",
    FunctionTypeName(VIOLA_INIT, [StringTypeName], []),
    ["text"],
    [],
    True,
    False,
    True
)
_print = FunctionName(
    VIOLA_INIT, VIOLA_IO, "print", FunctionTypeName(VIOLA_INIT, [StringTypeName], []),
    ["text"], [], True, False, True
)
_input = FunctionName(
    VIOLA_INIT, VIOLA_IO, "input", FunctionTypeName(VIOLA_INIT, [], [StringTypeName]),
    [], ["result"], True, False, True
)

# 文件类型与文件操作（0.1运行库，实现于viola_libs/viola/io/file.c）
FileTypeName = ClassName(VIOLA_INIT, VIOLA_IO, "file", None, False, False)
# 内置类的字段C名由runtime.h固定（见PropertyVariableName.c_self_name）
FileTypeName.mark_fixed_field_layout()
FileTypeName.add_method(
    "__del__", MethodName(
        VIOLA_INIT, FileTypeName, "__del__", FunctionTypeName(VIOLA_INIT, [], []), False,
        False, [], [], Modifier.PRIVATE, True, True
    )
)
_open = FunctionName(
    VIOLA_INIT, VIOLA_IO, "open",
    FunctionTypeName(VIOLA_INIT, [StringTypeName, StringTypeName, StringTypeName], [FileTypeName]),
    ["path", "mode", "encoding"], ["f"], True, False, True
)
# open的默认参数：mode = "r"，encoding = "utf-8"。
# 原生函数的默认参数全局变量由运行库viola_libs/viola/io/file.c定义
_open.set_default_params(["mode", "encoding"])
_read = FunctionName(
    VIOLA_INIT, VIOLA_IO, "read",
    FunctionTypeName(VIOLA_INIT, [FileTypeName], [StringTypeName]),
    ["f"], ["result"], True, False, True
)
_read_bytes = FunctionName(
    VIOLA_INIT, VIOLA_IO, "readBytes",
    FunctionTypeName(VIOLA_INIT, [FileTypeName], [ArrayTypeName(VIOLA_INIT, UINT8)]),
    ["f"], ["result"], True, False, True
)
_write = FunctionName(
    VIOLA_INIT, VIOLA_IO, "write",
    FunctionTypeName(VIOLA_INIT, [FileTypeName, StringTypeName], []),
    ["f", "content"], [], True, False, True
)
_write_bytes = FunctionName(
    VIOLA_INIT, VIOLA_IO, "writeBytes",
    FunctionTypeName(VIOLA_INIT, [FileTypeName, ArrayTypeName(VIOLA_INIT, UINT8)], []),
    ["f", "content"], [], True, False, True
)


class GenericTable:
    """
    泛型符号表。
    """

    def __deepcopy__(self, memo: dict) -> "GenericTable":
        """泛型表在实例化期间共享：深拷贝返回自身。

        泛型实例化通过deepcopy复制定义（SqDef.instantiation_full_by_dict），
        复制体的表达式仍引用本表；若本表被一并复制，实例化期间注册的
        实例会落在各私有副本上、跨副本无法查重，导致重复实例化与
        内存无界增长。
        """
        memo[id(self)] = self
        return self

    def __contains__(self, item: tuple[FunctionName | ClassName, Optional[tuple[TypeName, ...]]]) -> bool:
        """
        检查一个实例化后的泛型对象是否存在于表中。
        item: 需要检查的实例化后的泛型对象。
        """
        key, types = item
        if key.kw_type == SymbolType.FUNCTION:
            if key in self._function_instances:
                return types in self._function_instances[key] or types is None
            return False
        if key.kw_type == SymbolType.CLASS:
            return key in self._class_instances and (types in self._class_instances[key] or types is None)
        raise InternalCompilerException("Unexpected item type.", self._source_info)

    def __getitem__(self, key: FunctionName | ClassName, types: tuple[TypeName, ...]) -> FunctionName | ClassName:
        """
        获取一个泛型对象。
        key: 泛型对象的声明。
        types: 类型实参。
        """
        if key.kw_type == SymbolType.FUNCTION:
            return self._function_instances[key][types]
        if key.kw_type == SymbolType.CLASS:
            return self._class_instances[key][types]
        raise InternalCompilerException("Unexpected item type.", self._source_info)

    def __init__(self, src_info: SourceInfo, namespace: list[NamespaceName]) -> None:
        """
        创建泛型符号表。
        """
        self._namespace: list[NamespaceName] = namespace
        self._function_instances: dict[FunctionName, dict[tuple[TypeName, ...], FunctionName]] = {}
        self._class_instances: dict[ClassName, dict[tuple[TypeName, ...], ClassName]] = {}
        self._source_info: SourceInfo = src_info
        # 所属符号表：新实例随创建登记到它（见add_cls_instance的说明）。
        # 由SymbolTable.__init__创建本表后回填；单独构造的泛型表（如测试）为None
        self._symbol_table: Optional["SymbolTable"] = None

    def add_cls_def(self, class_name: ClassName) -> None:
        """
        添加一个未实例化的泛型类。
        """
        if class_name in self._class_instances:
            raise InternalCompilerException("Class already exists.", self._source_info)
        self._class_instances[class_name] = {}

    def _instance_index(self, symbol: "ClassName | FunctionName", t: tuple[TypeName, ...]) -> int:
        """获取实例C名中的序号。

        一律按全局注册表编号（跨模块一致，见_GENERIC_INSTANCE_INDEXES）。
        含泛型参数的伪实例（如Box::<T>）原先按本表的登记数量编号，与具体实例
        的编号互相独立，两者可能得到相同的序号而重名（同一模块中既有伪实例又有
        具体实例时，二者得到的C名可能相同或错位，见.ai_changes/0.1/197二.8）。
        伪实例的类型实参名（如"T"）与具体类型的C名不同，键不同即序号不同，
        故共用同一套编号即可避免重名。
        """
        # 键用**稳定描述符**而非类型实参的C名（.ai_changes/0.1/248的探索缺陷F5）：
        # 嵌套的泛型实例实参，其C名内含实例序号，而序号在发现趟末尾按名称排序
        # 重新分配——`Box::<Box::<int32>>`的外层键在发现趟是`Box__0`、第二趟
        # 内层已改名为`Box__1`，同一实例因此以两个键各占一个序号，第二趟报
        # "was not discovered in the discovery pass"并可能使C名随编译变化。
        # type_descriptor把实例递归写成"来源::<实参描述符>"，两趟一致。
        return _generic_instance_index(symbol.name, tuple(type_descriptor(x) for x in t))

    def add_cls_instance(self, class_name: ClassName, t: tuple[TypeName, ...],
                         defer_members: bool = False) -> None:
        """
        添加一个已实例化的泛型类。

        defer_members: 为真时只登记类型、不填充成员（"未展开的泛型实例壳"，
            见get_cls_instance与.ai_changes/0.1/240五/D1）。
        """
        if class_name not in self._class_instances:
            raise InternalCompilerException("Class does not exist.", self._source_info)
        if t in self._class_instances[class_name]:
            raise InternalCompilerException("Class already exists.", self._source_info)
        # A generic instance must retain its defining module in the C identifier.
        # Using only self_name made `left.Box::<Node>` and `right.Box::<Node>` both
        # become `Box__0`, causing conflicting struct/function declarations at link
        # time. Keep the historical `Class__N` suffix for compatibility, but base it
        # on the fully qualified C name. If that still collides with a user symbol
        # such as a non-generic `Box__0`, fall back to a `$`-only compiler marker
        # (which source identifiers cannot contain).
        instance_index: int = self._instance_index(class_name, t)
        new_name: str = f"{class_name.name}__{instance_index}"
        symbol_table: Optional[SymbolTable] = self._symbol_table
        name_collision = next(
            (item for item in symbol_table.symbols.values()
             if getattr(item, "name", None) == new_name),
            None) if symbol_table is not None else None
        same_generic_instance: bool = False
        if isinstance(name_collision, ClassName):
            collision_origin: Optional[ClassName] = name_collision._generic_origin
            same_generic_instance = collision_origin is not None \
                and collision_origin.name == class_name.name \
                and tuple(type_descriptor(item)
                          for item in name_collision._generic_actual_args) \
                == tuple(type_descriptor(item) for item in t)
        # A caller module may already have the foreign ClassName mirror for this exact
        # generic instance in its symbol table. The defining module must still emit the
        # instance under that same canonical C name; treating the mirror as a user-name
        # collision renames the definition but leaves callers referring to the old name.
        if name_collision is not None and not same_generic_instance:
            new_name = f"{class_name.name}$$_G{instance_index}"

        def register_shell(shell: ClassName) -> None:
            # 先登记实例再填充成员：成员签名中对本实例的引用
            # （如Array<T>方法签名中的Array::<T>）可解析到同一对象
            shell.mark_generic_instance(class_name, t, self)
            # "早期快照"实例：模板的类体尚未读入（还没有$$vtable）时创建的实例。
            # 预扫描趟解析父类（`class X extends Box::<int32>`）以及类体解析途中
            # 的类型引用都会产生这种实例，其成员表只是**当时的快照**，类体读完后
            # 需要就地补齐（见_refresh_pseudo_instance_members）。类体读完后正常
            # 创建的实例**不再**按"成员数比模板少"刷新——方法表可能被有意摘除
            # （自嵌套泛型族里方法体需要更深层壳的方法，见ClassDef.instantiation），
            # 按数量补齐会把摘除的方法重新加回去，虚函数表引用没有定义的符号。
            shell._is_early_snapshot = not class_name.has_vtable_property
            # 成员表正在由 instantiation_full 填充：期间对同一实例的
            # get_cls_instance 若触发"补齐早期快照"（_refresh_pseudo_instance_members），
            # 会与正在进行的拷贝并发写同一个属性表——拷贝的迭代在"检查是否已存在"
            # 与"add_property_object"之间又执行了成员类型的实例化，那次实例化
            # 回到本实例的刷新并先把属性加进去，外层随后再加就报
            # `Property deeps already exists.`（自嵌套泛型族实测）。施工期间
            # 一律不刷新，填充由正在进行的 instantiation_full 完成。
            shell._members_under_construction = True
            self._class_instances[class_name][t] = shell
            if defer_members:
                shell.mark_unexpanded_shell()
                with _TYPE_DEF_REGISTRY_LOCK:
                    _UNEXPANDED_SHELL_NAMES.add(shell.name)
            # 实例随创建一并登记到所属符号表：成员填充期间隐式产生的实例
            # （如Pair::<int32,string>的方法签名里写出的Pair::<string,int32>）
            # 不经SymbolTable.get_generic_cls_instance，而实例化后的方法体
            # 在**本表**中做成员声明检查（statement.DeclStmt按类名查符号表），
            # 不登记时报"Pair::<string, int32> is not defined."（见开发疑问
            # 记录240五/D2）。显式请求的实例随后仍会由get_generic_cls_instance
            # 登记（那里的add_to_root会命中已有条目而跳过）。
            if symbol_table is not None and (shell.self_name, None) not in symbol_table.symbols:
                symbol_table.add_to_root(shell, shell.self_name, None)
                symbol_table._register_instance_type_classes(t)

        stack = _instance_fill_stack()
        stack.append((class_name.name, new_name))
        try:
            result = class_name.instantiation_full(new_name, list(t), register_shell, defer_members)
        finally:
            stack.pop()
            registered = self._class_instances[class_name].get(t)
            if registered is not None:
                registered._members_under_construction = False
        if t not in self._class_instances[class_name]:
            # 未触发壳回调（如内置指针类型的实例化返回指针类型而非类）
            self._class_instances[class_name][t] = result

    def add_func_def(self, function_name: FunctionName) -> None:
        """添加一个未实例化的泛型函数。

        两个**不同的**声明占用同一个C名时（符号表的键是符号的C名，见Symbol.__eq__）
        给出用户级诊断（见.ai_changes/0.1/226二.7）：典型是
        `sq f() -> (T r) = cpart sq "<某模块内C名>";`按C名绑定一个**已由import
        引入**的符号（`import lib;` + `= cpart sq "lib$f$_0";`）——那种写法在模板
        层面与库里的既有实现撞名，原先抛InternalCompilerException
        （"Function already exists."，用户拿到的是"内部错误，请上报"）。按用户
        答复改为可理解的冲突诊断：报出C名与已占用它的那个声明的源码名。
        （想要"给已有实现起别名"的用户应当用`auto f = ...;`，见答复。）
        同名（同一个声明的重复读取）仍按内部错误处理：那是符号表复读的缺陷。
        """
        if function_name in self._function_instances:
            for declared in self._function_instances.keys():
                if declared != function_name:
                    continue
                # "同一声明被读了两遍"的判据取**源码名**（见.ai_changes/0.1/230五.16）：
                # `= cpart sq "<C名>"`的声明在符号表里以C名充当自身名（见
                # display_function_name的说明），两个不同的此类声明按raw_name
                # 比较会相等，于是落到下面的内部错误——而它们正是本条要报的
                # "两个声明共用一个C名"（实测：helper.vla里first/second都绑到
                # viola$collections$Tuple$boom时报"内部错误，请上报"）
                if declared.source_qualified_name == function_name.source_qualified_name:
                    break
                raise CompilerException(
                    f"The C name '{function_name.name}' is already used by "
                    f"'{declared.source_qualified_name}'. Two declarations can not "
                    f"share one C name: rename the function, or give the existing implementation "
                    f"another name with an assignment (`auto f = <the existing function>;`).",
                    self._source_info)
            raise InternalCompilerException("Function already exists.", self._source_info)
        self._function_instances[function_name] = {}

    def func_arg_counts(self, function_name: FunctionName) -> list[int]:
        """获取同名各泛型函数声明所声明的类型参数个数（升序去重，见.ai_changes/0.1/203一.10）。

        function_name: 调用点解析到的函数声明。
        泛型函数可以重载（如f::<A>与f::<A,B>，以类型参数个数区分），调用点给出的
        类型实参个数与调用点解析到的那个声明不符时，报错文本要把同名声明的各个
        个数都列出（只报解析到的那一个，用户可能恰好按另一个重载书写而仍然困惑）。
        """
        raw_name: str = strip_trailing_overload_suffix(function_name.raw_name)
        counts: set[int] = set()
        for decl in self._function_instances.keys():
            if decl.type.generic_args_str is not None \
                    and strip_trailing_overload_suffix(decl.raw_name) == raw_name:
                counts.add(len(decl.type.generic_args_str))
        return sorted(counts)

    def add_func_instance(self, function_name: FunctionName, t: tuple[TypeName, ...]) -> None:
        """
        添加一个已实例化的泛型函数。
        """
        if function_name in self._function_instances:
            if t in self._function_instances[function_name]:
                raise InternalCompilerException("Function already exists.", self._source_info)
            self._function_instances[function_name][t] = function_name.instantiation_full(
                f"{function_name.self_name}$_{self._instance_index(function_name, t)}", list(t)
            )
        else:
            raise InternalCompilerException("Function does not exist.", self._source_info)

    def get_all_to_instantiate_symbols(self, src_info: SourceInfo,
                                       symbol: ClassName | FunctionName) -> list[tuple[TypeName, ...]]:
        """
        获取一个符号的所有实例化对象。
        """
        if isinstance(symbol, ClassName):
            instances = self._class_instances
        elif isinstance(symbol, FunctionName):
            instances = self._function_instances
        else:
            raise InternalCompilerException("Unexpected type of symbol.", src_info)
        result: list[tuple[TypeName, ...]] = []
        if symbol in instances:
            for t, inst in instances[symbol].items():
                # 泛型函数体内的递归调用（类型参数仍为泛型参数）不产生具体实例；
                # 实参本身是伪实例的（如Box::<Box::<T>>）同样不算具体实例
                # （见type_args_are_fully_concrete）
                if type_args_are_fully_concrete(t):
                    # "未展开的泛型实例壳"不生成C定义（其类型只出现在成员签名/
                    # 成员类型里，见get_cls_instance）：显式写出该类型时壳会被
                    # 就地补齐（fill_instance_on_demand），届时才参与生成
                    if isinstance(inst, ClassName) and inst.is_unexpanded_shell:
                        continue
                    result.append(t)
        # 在锁内取请求集合的副本：本函数可能在编译线程中被调用（模块完成时
        # 实例化其泛型定义），而其他线程可能正在登记新请求
        with _GENERIC_REGISTRY_LOCK:
            if isinstance(symbol, FunctionName):
                requests = set(_GENERIC_FUNC_INSTANCE_REQUESTS.get(symbol.name, set()))
            else:
                requests = set(_GENERIC_CLS_INSTANCE_REQUESTS.get(symbol.name, set()))
        # 合并其他模块发起的实例化请求（实例化发生在调用方模块）。
        # 请求存放在set中，迭代顺序依赖类型名的哈希（随PYTHONHASHSEED变化），
        # 故按类型名排序后再合并，使实例的生成顺序确定（见.ai_changes/0.1/115）
        for t in sorted(requests, key=lambda x: tuple(y.name for y in x)):
            if type_args_are_fully_concrete(t) and t not in result:
                # 本地已登记为"未展开的泛型实例壳"的不生成（自嵌套族的更深层，
                # 见get_cls_instance）：请求可能来自本模块注册记录的重放（旧
                # 缓存里登记过壳的请求），而请求的存在并不表示该类型被显式写出
                # （显式写出会把壳补齐、壳标志消失，见fill_instance_on_demand）；
                # 不拦住会让壳与全量生成的实例并存，且每轮编译多展开一层，
                # 同一工程的产物不再稳定（见.ai_changes/0.1/240五/D1）
                existing = instances.get(symbol, {}).get(t)
                if isinstance(existing, ClassName) and existing.is_unexpanded_shell:
                    continue
                result.append(t)
        return result

    def _is_self_nesting_instance(self, class_name: ClassName, t: tuple[TypeName, ...]) -> bool:
        """判断新建实例是否超过自嵌套展开的深度上限（见get_cls_instance）。

        自嵌套泛型族（`class Box::<T>`的成员签名写`Box::<Box::<T>>`）的实例化
        会一层层产生更深的新实例（Box::<int32> → Box::<Box::<int32>> → …），
        每一层都由上一层的成员填充发起。模板体内提及的更深层实例最多自动展开
        MAX_SELF_NESTING_DEPTH层：**未超过上限**的正常填充成员，超过上限的
        那一层起只登记"未展开的壳"（类型可解析、有确定C名，成员不填充），
        否则每一层的方法签名都会要求再深一层实例，编译不终止（见.ai_changes/0.1/
        45二.1的答复"引入递归深度上限"与240五/D1）。

        深度取两个口径的较大者：
        - 类型结构上的自嵌套层数（_self_nesting_depth）：`Box::<int32>`为1，
          `Box::<Box::<int32>>`为2，依此类推；
        - 本线程同族实例的**填充递归链**深度＋1：模板体内的请求由替换而来，
          类型形状千变万化（甚至可能结构上层数不增长），递归链本身到第几层
          就按第几层计——两口径合取使终止性不依赖类型形状。
        """
        depth: int = _self_nesting_depth(class_name, t)
        same_family_fills: int = sum(1 for template_name, _ in _instance_fill_stack()
                                     if template_name == class_name.name)
        return max(depth, same_family_fills + 1) > max_self_nesting_depth()

    def fill_instance_on_demand(self, class_name: ClassName, t: tuple[TypeName, ...]) -> ClassName:
        """把"未展开的泛型实例壳"就地补齐（见get_cls_instance）。

        显式写出该类型时（符号表级实例解析、ClassDef生成等入口都经
        SymbolTable.get_generic_cls_instance）调用：壳对象本身被补齐成员，
        此前取得的引用（成员类型、方法签名里的返回类型等）因共享同一对象/同一
        成员表字典而一并生效。非壳实例原样返回。
        """
        if class_name not in self._class_instances or t not in self._class_instances[class_name]:
            return self.get_cls_instance(class_name, t)
        shell = self._class_instances[class_name][t]
        if not isinstance(shell, ClassName) or not shell.is_unexpanded_shell:
            return shell
        template = shell._generic_origin
        if template is None:
            raise InternalCompilerException("Unexpanded instance has no generic origin.",
                                            self._source_info)
        shell.clear_unexpanded_shell()
        # 壳的C名保留在_UNEXPANDED_SHELL_NAMES里（不因补齐而移除）：前置声明
        # 带include guard、与结构体定义并存无害，而其它模块的头文件可能已经
        # 或仍将引用该C名（见type_def_class_names），移除会使各自的分析依赖
        # "补齐发生在写出之前"，徒增时序耦合
        stack = _instance_fill_stack()
        stack.append((class_name.name, shell.name))
        try:
            template.instantiation_full(shell.name, list(t), result=shell)
        except BaseException:
            # 填充失败（编译器缺陷或用户程序错误）：恢复壳标记，使后续报错
            # 仍按"未实例化"口径给出，而不是留下一个半填充的实例
            shell.mark_unexpanded_shell()
            raise
        finally:
            stack.pop()
        return shell

    def _refresh_pseudo_instance_members(self, class_name: ClassName, t: tuple[TypeName, ...],
                                         result: ClassName) -> None:
        """把早期快照实例补成"类体读完后创建"的完整副本（见.ai_changes/0.1/242二.7(c)）。

        伪实例（`Box::<T>`，类型实参含泛型参数）在模板解析期间就可能被创建：
        属性的类型写成`Box::<T>[]`时，其类型串早于其后的成员被解析，实例按
        **当时的**成员表创建并缓存；类体的其余成员（如`Box::<T>.seed()`里的
        `seed`）不会补进去，之后按名取用该类型的方法报
        `Method not found: Box::<T>.seed()`。此处发现成员表比模板小就地补齐：
        对象身份不变（符号表按名登记的条目、已解析成员类型里的引用都指向它）。

        **具体实参的实例同样可能被提前创建**（.ai_changes/0.1/248）：符号表读入前的
        预扫描趟（_pre_register_class_items）会解析每个类的父类，`class X extends
        Box::<int32>`在Box的类体尚未读入时就把`Box__0`按**空成员表**建好并缓存；
        正式趟复用预扫描的类对象（父类用 pre_cls.parent），该实例于是永远没有
        成员——`has_vtable_property`为假，继承检查把它误判成native绑定类
        （`Class IntBox can not extend the native class Box::<int32>`），即便
        绕过该检查，生成的子类也不会有父类的字段/方法。故刷新判据不再限于伪实例；
        有意不填充的壳（自嵌套深度上限，见fill_instance_on_demand）仍不在此列。
        """
        if getattr(result, "is_unexpanded_shell", False):
            return
        if getattr(result, "_members_under_construction", False):
            # 成员的首次填充正在进行（见add_cls_instance）：此时补齐会与那次
            # 拷贝写同一个属性表（重复属性/半成品快照）
            return
        if not result.is_generic_pseudo_instance and not class_name.has_vtable_property:
            # 具体实例的刷新只在模板**读完之后**做（$$vtable是类体读完后才添加的
            # 字段）：类体解析途中创建的具体实例若在此补齐，_copy_members_into
            # 会实例化深层的成员类型（自嵌套泛型族），而那次实例化又会回到
            # get_cls_instance 触发刷新，递归下降直至耗尽C栈（实测
            # neg_static_deep_shell_read 报"too deeply nested"）。类体读完之前的
            # 刷新没有意义：模板成员本来就不全，正式趟复用预扫描类对象之后由
            # _read_class_decl 的 pre_cls 分支补一次（那时模板已完整）。
            return
        if len(result._methods) >= len(class_name._methods) \
                and len(result._properties) >= len(class_name._properties):
            return
        template: Optional[ClassName] = result._generic_origin
        if template is None or template is not class_name \
                or len(template._generic_args or []) != len(t):
            return
        if not result.is_generic_pseudo_instance:
            # 具体实例只补早期快照（见add_cls_instance里的_is_early_snapshot），
            # 且只补一次：_copy_members_into 会实例化成员的复合类型，自嵌套泛型族
            # 的成员类型实例化又会回到 get_cls_instance——若每次都重新检查/补齐，
            # 同一个实例会在递归里被反复拷贝（每层还要求更深一层的实例），直至
            # 耗尽C栈。标记在拷贝**之前**置位，使拷贝过程中的重入直接返回；
            # 补齐工作由正在进行的这次拷贝完成。
            if not getattr(result, "_is_early_snapshot", False) \
                    or getattr(result, "_early_snapshot_refreshed", False):
                return
            result._early_snapshot_refreshed = True
        generic_dict: dict[GenericArgument, TypeName] = dict(
            zip(map(lambda n: GenericArgument(self._source_info, n), template._generic_args), t))
        # 与instantiation_full同一口径：类名替换为本实例，this的类型指向它
        generic_dict[GenericArgument(self._source_info, template.name)] = result
        template._copy_members_into(result, result.name, generic_dict, result._parent,
                                    only_missing=True)

    def get_cls_instance(self, class_name: ClassName, t: tuple[TypeName, ...]) -> ClassName:
        """
        获取一个实例化的泛型类，如果不存在则创建一个。
        """
        if class_name in self._class_instances:
            if t in self._class_instances[class_name]:
                result: ClassName = self._class_instances[class_name][t]
                self._refresh_pseudo_instance_members(class_name, t, result)
                return result
            self.add_cls_instance(class_name, t, self._is_self_nesting_instance(class_name, t))
            result = copy(self._class_instances[class_name][t])
            if result.is_generic:
                del self._class_instances[class_name][t]
            return result
        # 报错文本用源码形式：泛型实例的raw_name是编译器生成的C名（如Pair__0），
        # 用户无法据其认出是哪个类（见.ai_changes/0.1/203二.5）
        raise CompilerException(
            f"Class {display_type_name(class_name, self)} does not exist.", self._source_info)

    def _set_pseudo_default_params(self, template: FunctionName, t: tuple[TypeName, ...],
                                   result: FunctionName, symbol_table: "SymbolTable") -> None:
        """给伪实例登记"待定"的默认形参（见PseudoDefaultParamName与get_func_instance）。

        键与类型都按set_default_params的同一规则给出（形参名取模板默认形参表的键，
        类型取本实例形参表里对应位置）：调用点据此把省略的实参填成占位引用，
        实例化时占位再换成具体实例的默认值存储。
        """
        for param_name, param in template._default_params.items():
            result._default_params[param_name] = PseudoDefaultParamName(
                param.src_info, result.as_namespace(), "$default$" + param_name,
                result.type.args[result.arg_names.index(param_name)],
                template, t, param_name, symbol_table)

    def get_func_instance(self, function_name: FunctionName, t: tuple[TypeName, ...],
                          symbol_table: "SymbolTable") -> FunctionName:
        """
        获取一个实例化的泛型函数，如果不存在则创建一个。
        """
        if function_name in self._function_instances:
            if t in self._function_instances[function_name]:
                return self._function_instances[function_name][t]
            if any(isinstance(x, GenericArgument) for x in t):
                # 泛型参数实参：伪实例，不注册（不占用重载序号）
                result: FunctionName = function_name.instantiation_full(
                    f"{function_name.self_name}$pseudo", list(t))
                # 带默认值的形参登记为**待定**占位（见PseudoDefaultParamName）：
                # 模板自身的默认值存储不生成（模板定义在模块完成时被剥离），
                # 实例化时按具体类型改指该实例自己的存储
                self._set_pseudo_default_params(function_name, t, result, symbol_table)
                return result
            self.add_func_instance(function_name, t)
            result = copy(self._function_instances[function_name][t])
            if result.type.is_generic:
                del self._function_instances[function_name][t]
            return result
        raise CompilerException("Function does not exist.", self._source_info)


class _TypeNameLexer(FSM):

    def __init__(self) -> None:
        super().__init__()

    def lex(self, src_info: SourceInfo, type_string: str) -> list[Token]:
        text = type_string
        self.reset()
        tokens: list[Token] = []
        char_buf: list[str] = []
        current_loc: int = 0
        text_length: int = len(text)
        while current_loc < text_length:
            char: str = text[current_loc]
            token: Token = self._get_char_token(char)
            next_state = self.transfer(token)
            char_buf.append(char)
            if next_state is None:
                if self._current.output is None:
                    raise CompilerException(f"Unexpected character {char}", copy(src_info))
                tokens.append(Token("".join(char_buf[:-1]), [self._current.output], 0))
                char_buf.clear()
                current_loc -= 1
                self.reset()
                self.transfer(token)
            else:
                self._current = next_state
            current_loc += 1
        tokens.append(Token("".join(char_buf), [self._current.output], 0))
        return tokens

    @staticmethod
    def _get_char_token(char: str) -> Token:
        type_list: list[str] = []
        if char.isdigit():
            type_list.append("DIGIT")
        if char.isalpha() or char == "_" or char == "$":
            type_list.append("LETTER")
        type_list.append(char)
        return Token(char, type_list)

    def _set_states_list(self) -> StateNode:
        first: StateNode = StateNode()
        first.add_transfer(" ", first)
        first = _TypeNameLexer.__identifier_states_list(first)
        first = _TypeNameLexer.__punctuation_states_list(first)
        return first

    @staticmethod
    def __identifier_states_list(first: StateNode) -> StateNode:
        identifier_state: StateNode = StateNode()
        first.add_transfer("LETTER", identifier_state)
        first.add_transfer("_", identifier_state)
        identifier_state.add_transfer("DIGIT", identifier_state)
        identifier_state.add_transfer("LETTER", identifier_state)
        identifier_state.add_transfer("_", identifier_state)
        identifier_state.set_output("IDENTIFIER")
        return first

    @staticmethod
    def __punctuation_states_list(first: StateNode) -> StateNode:
        sub: StateNode = StateNode()
        arrow: StateNode = StateNode()
        l_square_bracket: StateNode = StateNode()
        array_symbol: StateNode = StateNode()
        l_bracket: StateNode = StateNode()
        r_bracket: StateNode = StateNode()
        colon: StateNode = StateNode()
        double_colon: StateNode = StateNode()
        generic_start: StateNode = StateNode()
        r_angle_bracket: StateNode = StateNode()
        comma: StateNode = StateNode()
        first.add_transfer("-", sub)
        first.add_transfer("[", l_square_bracket)
        first.add_transfer("(", l_bracket)
        first.add_transfer(")", r_bracket)
        first.add_transfer(":", colon)
        first.add_transfer(",", comma)
        colon.add_transfer(":", double_colon)
        double_colon.add_transfer("<", generic_start)
        first.add_transfer(">", r_angle_bracket)
        sub.add_transfer(">", arrow)
        l_square_bracket.add_transfer("]", array_symbol)
        arrow.set_output("->")
        array_symbol.set_output("[]")
        l_bracket.set_output("(")
        r_bracket.set_output(")")
        generic_start.set_output("::<")
        r_angle_bracket.set_output(">")
        comma.set_output(",")
        return first


class _TypeNameParser:
    """
    类型分析器，通过类型字符串得到具体类型。语法规则如下：
    type_name: IDENTIFIER
        | IDENTIFIER "<" type_name_list ">"
        | tuple_type_name
        | function_type_name
        | array_type_name
        ;
    function_type_name: tuple_type_name "->" tuple_type_name
        ;
    tuple_type_name: "(" type_name_list ")"
        ;
    array_type_name: type_name "[]"
        ;
    type_name_list: type_name
        | type_name "," type_name_list
        |
        ;
    消除左递归之后，type_name可以化为：
    type_name: IDENTIFIER type_name_2
        | IDENTIFIER "<" type_name_list ">" type_name_2
        | tuple_type_name type_name_2
        | function_type_name type_name_2
        ;
    type_name_2: "[]" type_name_2
        |
        ;
    """

    def __init__(self, real_type_getter: Callable[[str], Optional[TypeName]],
                 generic_table: GenericTable,
                 cls_instance_getter: Optional[Callable[[ClassName, tuple[TypeName, ...]], ClassName]] = None) -> None:
        self._tokens: list[Token] = []
        self._current: int = -1
        self._tokens_num: int = 0
        self._src_info: SourceInfo = VIOLA_INIT
        self._real_type_getter: Callable[[str], Optional[TypeName]] = real_type_getter
        self._generic_table: GenericTable = generic_table
        # 泛型类实例的获取方式：默认直接取实例表；符号表传入其get_generic_cls_instance
        # （额外登记跨模块实例化请求，见.ai_changes/0.1/111）
        self._cls_instance_getter: Callable[[ClassName, tuple[TypeName, ...]], ClassName] = \
            cls_instance_getter if cls_instance_getter is not None else generic_table.get_cls_instance
        self._lexer: _TypeNameLexer = _TypeNameLexer()

    def parse(self, src_info: SourceInfo, type_str: str) -> Optional[TypeName]:
        if type_str.strip() == "unit":
            # unit是空元组类型`()`的名字（第279轮起；此前叫void并被当作C风格
            # 别名）。`()`是该类型**唯一的实例**（零成员元组字面量），类型名
            # 与其字面量因此分开：unit x; 声明unit类型变量，`() x = ();`同义。
            # written_unit只记录书写来源，见TupleTypeName.__init__。
            return TupleTypeName(src_info, [], written_unit=True)
        self._src_info = src_info
        self._current: int = -1
        self._tokens = self._lexer.lex(src_info, type_str) + [Token("", ["_EOF"], src_info)]
        self._tokens_num = len(self._tokens)
        result = self._parse_type_name()
        self._tokens.clear()
        return result

    def _back(self) -> None:
        self._current -= 1
        while self._current >= 0 and self._tokens[self._current].type == "_BLANK":
            self._current -= 1

    def _match_type(self, token_type: str) -> bool:
        return token_type in self._tokens[self._current].type

    def _next(self) -> None:
        self._current += 1
        while self._current < self._tokens_num and self._match_type("_BLANK"):
            self._current += 1

    def _parse_function_type_name(self) -> Optional[FunctionTypeName | TupleTypeName]:
        args = self._parse_tuple_type_name()
        if args is None:
            return None
        self._next()
        if self._match_type("->"):
            rets = self._parse_tuple_type_name()
            if rets is None:
                return None
            return FunctionTypeName(self._src_info, args.types, rets.types)
        self._back()
        return args

    def _parse_tuple_type_name(self) -> Optional[TupleTypeName]:
        self._next()
        if not self._match_type("("):
            raise CompilerException(f"Unexpected token: {self._tokens[self._current]}", self._src_info)
        children_types: Optional[list[TypeName]] = self._parse_type_list(")")
        if children_types is None:
            return None
        return TupleTypeName(self._src_info, children_types)

    def _parse_type_list(self, end_symbol: str) -> Optional[list[TypeName]]:
        self._next()
        children_types: list[TypeName] = []
        expect_comma: bool = False
        while True:
            if self._current >= self._tokens_num:
                raise CompilerException("Unexpected end of type", self._src_info)
            elif self._match_type(end_symbol):
                break
            elif self._match_type(",") and expect_comma:
                self._next()
                expect_comma = False
            elif not self._match_type(",") and not expect_comma:
                self._back()
                child = self._parse_type_name()
                if child is None:
                    return None
                children_types.append(child)
                expect_comma = True
                # 前进到子类型之后（逗号或结束符号）
                self._next()
            else:
                return None
        return children_types

    def _parse_type_name(self) -> Optional[TypeName]:
        if self._real_type_getter is None:
            raise CompilerException("real_type_getter not set", self._src_info)
        self._next()
        if self._match_type("IDENTIFIER"):
            if self._tokens[self._current].text == "unit":
                # `unit`作为**组成部件**出现的类型名（`Pointer::<unit>`、
                # `Box::<unit>`、`(unit, int32)`）：parse()只对整串恰为`unit`的
                # 类型做了特判，部件里的`unit`也必须按空元组构造（第279轮改名前
                # 此处的特判叫void；若走符号表查找会报`Type Pointer::<unit> not
                # found`，与`Pointer::<()>`可用自相矛盾）。书写来源记为unit。
                result = TupleTypeName(self._src_info, [], written_unit=True)
            else:
                result = self._real_type_getter(self._tokens[self._current].text)
            if result is None:
                return None
        elif self._match_type("("):
            self._back()
            result = self._parse_function_type_name()
            if result is None:
                return None
        else:
            return None
        # 数组后缀（[]）与泛型参数（::<...>）可以依次出现
        while self._current < self._tokens_num - 1:
            self._next()
            if self._match_type("[]"):
                result = ArrayTypeName(self._src_info, result)
            elif self._match_type("::<"):
                if not isinstance(result, ClassName):
                    return None
                type_args: Optional[list[TypeName]] = self._parse_type_list(">")
                if type_args is None:
                    return None
                result = self._cls_instance_getter(result, tuple(type_args))
            else:
                self._back()
                break
        return result


class _SymbolsView:
    """符号表的只读映射视图（见.ai_changes/0.1/225二.2(a)）。

    SymbolTable.symbols原先每次读取都把全部作用域合并成一个新dict：合并代价是
    整表大小O(n)，而一次编译里这样的读取有数万次（实测funcs2000：59443次读取、
    平均3350个条目、累计2.27s，占墙钟12.5%），且份额随n增长（n=100时0.8%、
    n=400时2.2%）——是编译期开销里O(n²)的一项。调用方绝大多数只是拿它当"符号
    字典"做按名查找，或原样往下传（convertible_to的symbol_dict参数自始至终只被
    传递、从不读取），根本不需要整表。

    本视图把两种用途分开：
    - 按名查（`in`/`[]`/`get`）直接自后向前逐层查作用域。后加入的作用域覆盖
      先前的，故自后向前遇到的第一个命中就是合并后的值，与合并语义等价；代价是
      O(作用域层数)（通常个位数）而不是O(表大小)。
    - 确实需要整表的操作（keys/values/items/迭代/len/相等/copy）才合并，且合并
      结果缓存下来，在任一处写点失效（见SymbolTable._invalidate_symbols_view与
      各写点）。这些操作在整次编译里很少（实测不足读数的1%），缓存后总代价可忽略。

    按名查**不**走缓存：写点与读点遍布整个后端，任何一处漏了失效都会静默改变
    语义；而逐层查直接读现役作用域，构造上就正确，不需要写点配合。

    视图对象每张表只有一个（SymbolTable.__init__里创建），symbols属性因此退化为
    读一个字段。视图是只读的：原先读到的是当次合并出的新dict，改动它也影响不到
    符号表，故这里不提供任何写方法。
    """

    __slots__ = ("_table",)

    def __init__(self, table: "SymbolTable") -> None:
        """创建一个视图。
        :param table: 被查看的符号表（视图不持有表以外的任何状态）。
        """
        self._table = table

    def __contains__(self, key: tuple[str, Optional[tuple[TypeName, ...]]]) -> bool:
        """判断符号是否存在（等价于合并后dict的成员判定，见类文档）。"""
        for scope in reversed(self._table._symbols):
            if key in scope:
                return True
        return False

    def __getitem__(self, key: tuple[str, Optional[tuple[TypeName, ...]]]) -> NamedSymbol:
        """取符号（内层作用域优先，等价于合并后dict的下标访问）。"""
        for scope in reversed(self._table._symbols):
            symbol: Optional[NamedSymbol] = scope.get(key)
            if symbol is not None:
                return symbol
        raise KeyError(key)

    def get(self, key: tuple[str, Optional[tuple[TypeName, ...]]],
            default: Optional[NamedSymbol] = None) -> Optional[NamedSymbol]:
        """取符号，缺失时返回default（见__getitem__）。"""
        for scope in reversed(self._table._symbols):
            symbol: Optional[NamedSymbol] = scope.get(key)
            if symbol is not None:
                return symbol
        return default

    def __iter__(self):
        """按键迭代（合并后的键集合）。"""
        return iter(self._table._merged_symbols())

    def __len__(self) -> int:
        """表内符号条目数（合并后的条目数）。"""
        return len(self._table._merged_symbols())

    def keys(self):
        """全部键（合并后的键视图）。"""
        return self._table._merged_symbols().keys()

    def values(self):
        """全部符号（合并后的值视图）。"""
        return self._table._merged_symbols().values()

    def items(self):
        """全部键值对（合并后的条目视图）。"""
        return self._table._merged_symbols().items()

    def copy(self) -> dict[tuple[str, Optional[tuple[TypeName, ...]]], NamedSymbol]:
        """当次合并出的普通dict（与原先"symbols属性返回的就是dict"保持接口一致）。

        与合并视图同义：返回值是快照，之后改动符号表不影响它。
        """
        return dict(self._table._merged_symbols())

    def __eq__(self, other: object) -> bool:
        """与普通dict（及本视图）按合并后的条目比较（原先返回dict时的行为）。"""
        if isinstance(other, _SymbolsView):
            return self._table._merged_symbols() == other._table._merged_symbols()
        if isinstance(other, dict):
            return self._table._merged_symbols() == other
        return NotImplemented

    def __ne__(self, other: object) -> bool:
        """见__eq__。"""
        result = self.__eq__(other)
        if result is NotImplemented:
            return result
        return not result

    # 与dict一致：定义了相等性，故不可哈希（原先返回的dict同样不可哈希）
    __hash__ = None

    def __repr__(self) -> str:
        """调试用表示：只报作用域层数，不触发整表合并。"""
        return f"_SymbolsView({len(self._table._symbols)} scopes)"


class SymbolTable:
    """
    符号表。
    """

    def __deepcopy__(self, memo: dict) -> "SymbolTable":
        """符号表在实例化期间共享：深拷贝返回自身。

        泛型实例化通过deepcopy复制定义，复制体的表达式仍引用本表；
        若本表被一并复制（每个实例一份），随实例数增长将导致内存
        爆炸与跨副本的重复注册。
        """
        memo[id(self)] = self
        return self

    _NAMESPACES_WITHOUT_IMPORT: tuple[list[NamespaceName], ...] = (
        VIOLA_LANG_EXCEPTION,
        VIOLA_LANG,
        VIOLA_IO,
        VIOLA_COLLECTIONS
    )
    # 源码可见性（见.ai_changes/0.1/230二.3的答复）：
    # 符号表里的条目有三类来源——本模块自己的声明、**本模块源码显式import**的
    # 模块的条目、以及编译器带进来的（隐式导入，或"A导入B、B导入C"时随A的符号表
    # 一并复制进来的传递依赖）。只有前两类"用户要求看见"，第三类只在编译器内部
    # 解析（读符号表条目、类型/签名解析）时可见：用户源码里写不出它们
    # （qualified写法由前端的"Module X is not imported"拦下，裸名曾经的
    # 末段唯一匹配回退是本轮堵上的漏洞）。
    #
    # "类型基础设施"命名空间：这些命名空间里的**类型名**不因未导入而隐藏——
    # 数组/元组/基础类型是语言自身的语法（`Array::<int>`、`(T, T)`、`int32`），
    # 用户无从预知要先import。viola.lang.exception**有意不在其中**：异常族的类名
    # 与普通导入符号同口径，须显式导入才可见（用户因而可以定义同名类，
    # 见.ai_changes/0.1/230一.31）。
    _TYPE_INFRASTRUCTURE_NAMESPACES: frozenset = frozenset({"viola.lang", "viola.collections"})
    # 异常族所在的命名空间（编译器内置的Exception与各子类）：
    _EXCEPTION_NAMESPACE: str = "viola.lang.exception"
    # 类型别名解析的最大链长（见_resolve_alias）：别名可以指向别名，
    # 超过此长度即判定为循环定义
    _MAX_ALIAS_DEPTH: int = 32
    # viola.math绑定：一元与二元浮点函数（名称，参数类型，返回类型）
    _MATH_BINDINGS: list[tuple[str, list[TypeName], list[TypeName]]] = [
                                                                           (name, [FLOAT64], [FLOAT64]) for name in [
            "sqrt", "sin", "cos", "tan", "asin", "acos", "atan", "sinh", "cosh", "tanh",
            "exp", "log", "log10", "log2", "fabs", "floor", "ceil", "round", "trunc"
        ]
                                                                       ] + [
                                                                           (name, [FLOAT64, FLOAT64], [FLOAT64]) for
                                                                           name in [
            "pow", "atan2", "fmod", "fmin", "fmax"
        ]
                                                                       ] + [
                                                                           ("pi", [], [FLOAT64]),
                                                                           ("e", [], [FLOAT64])
                                                                       ]
    # viola.os绑定
    _OS_BINDINGS: list[tuple[str, list[TypeName], list[TypeName]]] = [
        ("sleep", [UINT64], []),
        ("exit", [INT32], []),
        ("getEnv", [StringTypeName], [StringTypeName]),
        ("time", [], [UINT64]),
        ("system", [StringTypeName], [INT32])
    ]
    # viola.threads的Viola接口
    _THREADS_BINDINGS: list[tuple[str, list[TypeName], list[TypeName]]] = [
        ("addThread", [UINT32], []),
        ("delThread", [UINT32], []),
        ("getThreadsNum", [], [UINT32]),
        ("setThreadsNum", [UINT32], [])
    ]

    @property
    def current_cls(self) -> Optional[ClassName]:
        """
        获取当前正在编译的类（用于访问权限检查）。
        """
        return self._current_cls

    @current_cls.setter
    def current_cls(self, cls: Optional[ClassName]) -> None:
        self._current_cls = cls

    def is_native_class(self, cls_name: str) -> bool:
        """
        判断类是否为原生绑定类（wrapper声明绑定到编译器内置类，实现由运行库提供）。
        :param cls_name: 类名。
        :return: 是否为原生绑定类。

        本模块用自己的同名类顶掉了内置的异常族类名时（见.ai_changes/0.1/230一.31），
        该名字在本模块**不再指内置类**：用户类的C实现要照常生成，故此处按名
        查询返回False（按对象身份的查询见is_native_bound_class）。
        """
        if cls_name in self._shadowed_exception_names:
            return False
        return cls_name in self._native_class_names

    def is_native_bound_class(self, cls: "ClassName") -> bool:
        """判断类型对象是否为原生绑定类（wrapper声明绑定到编译器内置类）。

        登记在_native_class_names里的是.vla声明处写出的名字（如"file"、"string"），
        与ClassName的self_name一致；name（C名，如viola$io$file）与raw_name（限定名）
        一并作后备判定，以免带命名空间书写的声明（如`wrapper class viola.io.file`）
        漏判（见.ai_changes/0.1/219二.2）。
        """
        return (self.is_native_class(cls.self_name) or self.is_native_class(cls.name)
                or self.is_native_class(cls.raw_name))

    @staticmethod
    def _prefer_exact_arity(methods: list["MethodName"], types: tuple[TypeName, ...]) -> list["MethodName"]:
        """
        在重载方法中优先保留参数个数与实参完全一致的方法（前缀匹配仅在
        无法精确匹配时使用，用于支持带默认值参数的调用）。
        """
        exact = list(filter(
            lambda m: (len(m.type.args) - (0 if m.is_static else 1)) == len(types), methods))
        return exact if len(exact) > 0 else methods

    @staticmethod
    def _exact_args_match(method: "MethodName", types: tuple[TypeName, ...],
                          normalize_enums: bool = False,
                          has_receiver: Optional[bool] = None) -> bool:
        """判断请求的类型表是否与方法的形参表逐一相同（见_prefer_exact_types）。

        非静态方法的形参表以类为第一个形参（见MethodName.__init__），而请求可能
        带接收者（find_methods的调用形式把类名放在实参之前）也可能不带
        （_lookup_symbol的形式只有实参），故逐个名字比较时允许请求多出一个
        首元素（即接收者）。
        normalize_enums: True时把两边的枚举类型剥到基于类型再比名字（见
            enum_normalized_type与.ai_changes/0.1/237二.5）；默认False保持逐名比较，
            供_prefer_exact_types的第二层使用。
        has_receiver: 请求是否带接收者。None保持既有行为（两个窗口都试，未显式
            传参的调用点行为逐字不变）；True只试"去掉接收者"的窗口；False只试
            "请求即形参表"的窗口。见.ai_changes/0.1/238五的静态方法重载缺陷：
            静态方法的**定义处**查找（`_lookup_symbol`的第二段，请求不带接收者）
            原先被错位窗口误判——`pick(int32, int32)`对请求`(int64, int32)`在
            错位窗口下"逐名相同"（比较的是请求的第二个元素与形参表的第一个），
            于是同名的两个重载都算精确匹配，整个类因`Ambiguous method call`编不过。
        """
        declared: list[TypeName] = list(
            method.type.args if method.is_static else method.type.args[1:])

        def type_key(t: TypeName) -> str:
            return enum_normalized_type(t).name if normalize_enums else t.name

        if has_receiver is None:
            offsets: tuple[int, ...] = (0, 1)
        else:
            offsets = (1,) if has_receiver else (0,)

        for offset in offsets:
            args: list[TypeName] = list(types[offset:])
            # 实参个数已由可转换判定筛选为不多于形参个数（余下的形参靠默认值补齐），
            # 故这里只比较请求覆盖到的那一段（形参表的前缀）
            if len(args) > len(declared):
                continue
            # 空的比较窗口只与"没有形参"的方法相同：请求的类型表去掉接收者后为空
            # 时，任何方法都会因"空表逐一相同"被判为精确匹配（如只给一个实参的
            # int/double 构造调用，offset为1的窗口为空，两个候选都留下而报歧义，
            # 见.ai_changes/0.1/204五）
            if len(args) == 0 and len(declared) > 0:
                continue
            if all(type_key(args[i]) == type_key(declared[i]) for i in range(len(args))):
                return True
        return False

    @staticmethod
    def _exact_kwargs_match(method: "MethodName", kwargs_types: dict[str, TypeName],
                            normalize_enums: bool = False) -> bool:
        """判断关键字实参是否与形参表逐一精确相同（见_prefer_exact_types）。

        与_exact_args_match同一口径：按名字相等比较（normalize_enums为True时把
        枚举剥到基于类型再比）。关键字实参按名对应形参，不存在"接收者多一个
        首元素"的问题；没有关键字实参时恒为True（位置实参的比较由调用方做）。
        形参表中没有该关键字名的候选返回False（它已被find_methods的关键字过滤
        剔除，此处只是双保险）。
        """
        if len(kwargs_types) == 0:
            return True
        arg_types_dict: dict[str, TypeName] = method.arg_types_dict

        def type_key(t: TypeName) -> str:
            return enum_normalized_type(t).name if normalize_enums else t.name

        return all(
            name in arg_types_dict and type_key(arg_types_dict[name]) == type_key(kwargs_types[name])
            for name in kwargs_types)

    @staticmethod
    def _prefer_exact_types(methods: list["MethodName"], types: tuple[TypeName, ...],
                            kwargs_types: Optional[dict[str, TypeName]] = None,
                            has_receiver: Optional[bool] = None) -> list["MethodName"]:
        """在重载方法中优先保留形参类型与实参类型完全一致的方法（见.ai_changes/0.1/204五）。

        methods: 已按实参的隐式转换（见TypeName.convertible_to）筛选出的候选重载；
        types: 请求中的类型表；
        kwargs_types: 请求中的关键字实参类型（可选，见.ai_changes/0.1/238一.46）；
        has_receiver: 请求是否带接收者（见_exact_args_match；None时维持既有行为）。

        基本数据类型之间彼此都可转换（见BaseTypeName.convertible_to），故按实参
        逐一的转换判定会同时命中多个重载：int32实参同时匹配method(int)与
        method(double)，于是按形参表筛选后的候选多于一个，连只声明、从不调用的
        类都会在按声明形参表查找方法声明时被报成"歧义"而整个类不可用
        （见.ai_changes/0.1/204五）。此处要求逐名相同（与find_functions的精确匹配
        一致），精确匹配的重载优先于需要转换的重载；仍无法区分时返回全部候选，
        由调用方报出歧义（此时确属用户写法有歧义）。

        关键字实参与位置实参一同参与精确匹配（见.ai_changes/0.1/238一.46、239/238.txt
        二.7）：改前本层只看位置实参，`p.pick(v = 3)`在pick(int32)/pick(int64)
        两个重载下因"两个都不是位置精确匹配"而直接报Ambiguous method call。
        现在位置与关键字**成对**参与，偏好按层给出（与find_functions的
        "精确->枚举归一->其余"同构，见238.txt二.7的答复"与CPython行为更接近"：
        每个实参（位置的、关键字的）都按它绑定的形参比对，位置实参不比关键字
        实参优先）：

        1. 位置与关键字都精确匹配（逐名相同）的候选；
        2. 都没有时，把枚举实参/枚举形参剥到基于类型再比一次（见237二.5）；
        3. 再没有时退回"只用位置实参精确匹配"的候选（保持238前的既有行为：
           `m(3, b = 5i32)`这类"位置精确、关键字需要隐式转换"的调用仍选中
           形参逐位置相同的那个重载，不因关键字不精确而改变）；位置层也为空
           时返回全部候选，由调用方报歧义。

        第1层与第2层成对比较（而不是238的"位置层先选出、关键字层只在能收窄时
        才收窄"）修掉了枚举关键字实参的回归：`pk.pickValue(v = Signal.Eta)`在
        两个基于类型不同的重载下，位置层对两个候选都成立（关键字调用没有位置
        实参、位置部分不构成约束），238的保守回退把两个都留下而报歧义；现在
        第2层用关键字实参的枚举归一收窄到int32重载。

        每一层返回多于一个候选时再过"单实参字面量"判定（见_narrow_single_literal
        与.ai_changes/0.1/44二.5）：上面各层按类型**名**比较（double与float64是两个
        名字），双精度字面量`1.5`对声明为float64的形参因而一个精确匹配都选不出来，
        两个重载全留下报歧义；字面量实参的类型对象带标记（见expression.Literal.
        overload_argument_type），本判定按C算术口径（same_arithmetic_type）把形参
        恰等于字面量类型的唯一候选选出。变量/表达式实参不带标记，逐字维持原行为。

        关键字调用可以完全没有位置实参（types里只有接收者），此时
        _exact_args_match的"空比较窗口只与没有形参的方法相同"规则会把所有重载
        判否，故该情形下位置部分不构成约束（positional_trivial）。
        """
        kwargs: dict[str, TypeName] = {} if kwargs_types is None else kwargs_types
        # "没有位置实参"时位置部分不构成约束（见docstring）：请求去掉接收者后为空，
        # 位置层不该把所有候选都判否、让关键字层独自无法区分同名同型的关键字
        # （如static重载pick(int32 v)/pick(int64 v)被`P.pick(v = 3)`调用）。
        # has_receiver为None时（未显式传参的调用点）沿用"长度<=1"的旧判据
        positional_limit: int = 0 if has_receiver is False else 1
        positional_trivial: bool = len(kwargs) > 0 and len(types) <= positional_limit

        def positional_match(method: "MethodName", normalize_enums: bool) -> bool:
            return positional_trivial \
                or SymbolTable._exact_args_match(method, types, normalize_enums, has_receiver)

        def kwargs_match(method: "MethodName", normalize_enums: bool) -> bool:
            return len(kwargs) == 0 \
                or SymbolTable._exact_kwargs_match(method, kwargs, normalize_enums)

        def both_exact(normalize_enums: bool) -> list["MethodName"]:
            return list(filter(
                lambda m: positional_match(m, normalize_enums)
                and kwargs_match(m, normalize_enums),
                methods))

        both: list["MethodName"] = both_exact(False)
        if len(both) > 0:
            return SymbolTable._narrow_single_literal(both, types, kwargs, has_receiver)
        both = both_exact(True)
        if len(both) > 0:
            return SymbolTable._narrow_single_literal(both, types, kwargs, has_receiver)
        exact: list["MethodName"] = list(
            filter(lambda m: positional_match(m, False), methods))
        if len(exact) > 0:
            return SymbolTable._narrow_single_literal(exact, types, kwargs, has_receiver)
        enum_exact: list["MethodName"] = list(
            filter(lambda m: positional_match(m, True), methods))
        if len(enum_exact) > 0:
            return SymbolTable._narrow_single_literal(enum_exact, types, kwargs, has_receiver)
        return SymbolTable._narrow_single_literal(methods, types, kwargs, has_receiver)

    @staticmethod
    def _narrow_single_literal(methods: list["MethodName"], types: tuple[TypeName, ...],
                               kwargs: dict[str, TypeName], has_receiver: Optional[bool]) \
            -> list["MethodName"]:
        """在候选多于一个时应用"单实参字面量"判定（见.ai_changes/0.1/44二.5）。

        _prefer_exact_types的每一层（位置/关键字精确、枚举归一、回退全部）在返回
        多于一个候选时都过这里：实参总数恰好为1、且该实参是字面量时，形参类型恰
        等于字面量类型（C算术口径，见same_arithmetic_type）的**唯一**候选被选出。
        候选本来就只有一个、或没有/多于一个形参恰等的候选时，原样返回——本判定
        只在原本会报歧义的结果上收敛，不改变任何唯一候选的调用。
        """
        if len(methods) <= 1:
            return methods
        literal: Optional[MethodName] = SymbolTable._prefer_literal_single_argument(
            methods, types, kwargs, has_receiver)
        return [literal] if literal is not None else methods

    @staticmethod
    def _ambiguous_method_message(cls_name: str, attr_name: str, types: tuple[TypeName, ...],
                                  candidates: list["MethodName"],
                                  symbol_table: Optional["SymbolTable"] = None,
                                  cls: Optional["ClassName"] = None) -> str:
        """获取重载无法区分时的报错文本（见.ai_changes/0.1/204五）。

        列出各个候选重载的形参表：只说"歧义"而不给出候选时，用户无法看出究竟
        是哪几个重载冲突，也无从按候选改写成可区分的形式。
        类型名按用户视角的源码写法给出（见display_type_name与.ai_changes/0.1/218二.3）；
        未给出符号表时退回限定名（仅用于无从取符号表的调用点）。
        """
        def type_text(t: TypeName) -> str:
            if symbol_table is None:
                return t.source_name
            return display_type_name(t, symbol_table)

        def candidate_text(method: "MethodName") -> str:
            declared: list[TypeName] = list(
                method.type.args if method.is_static else method.type.args[1:])
            return f"{method.bare_name}({', '.join(type_text(t) for t in declared)})"

        cls_text: str = cls_name if cls is None else type_text(cls)
        return f"Ambiguous method call: {cls_text}.{attr_name}(" \
               f"{', '.join(type_text(t) for t in types)}) " \
               f"(candidates: {', '.join(candidate_text(m) for m in candidates)})"

    @staticmethod
    def _type_lookup_name(t: TypeName) -> str:
        """
        获取类型在符号表中可解析的名称（数组类型使用元素类型+[]，
        因为数组的C名称形如viola$lang$string$$array无法按名称解析）。
        """
        if isinstance(t, ArrayTypeName):
            return SymbolTable._type_lookup_name(t.element_type) + "[]"
        return t.raw_name

    def _registered_composite_type(self, name: str) -> Optional[TypeName]:
        """按名称在复合类型（元组/数组/函数类型）注册表里查回类型对象，查不到返回None。

        元组类型的raw_name就是它的C名（见TupleTypeName.__init__），而按名解析
        类型的入口_type_lookup_name对元组给出的正是该raw_name，于是按名查找这类
        类型必然落空，报错里还把整串C名暴露给用户——"Type Tuple.viola.lang.
        function.S.viola.lang.int32..R.viola.lang.int32.._E not found"。那串名字是
        clean_namespace把`$`换成`.`、又去掉一层命名空间前缀后的中间产物，用户既
        看不懂、也无从据此改写成合法类型名（见.ai_changes/0.1/218二.2：形参写成
        ((int) -> (int))[]时，元素类型是"函数类型的单元组"，报的正是这个错）。
        此处按**精确**匹配查回三个注册表：候选键只有原样、把`.`还原为`$`、以及补回
        被clean_namespace去掉的命名空间前缀这几种写法，不做末段名猜测或模糊匹配。
        以`[]`结尾的名字是数组类型的按名查找形式（元素名+[]，见_type_lookup_name），
        逐层剥掉后缀后按元素类型重建数组。
        """
        candidate: str = name
        array_depth: int = 0
        while candidate.endswith("[]"):
            candidate = candidate[:-2]
            array_depth += 1
        if array_depth > 0:
            element: Optional[TypeName] = self._registered_composite_type(candidate)
            if element is None:
                return None
            result: TypeName = element
            for _ in range(array_depth):
                result = ArrayTypeName(self._src_info, result)
            return result
        candidates: list[str] = [candidate]
        if "." in candidate:
            # clean_namespace把C名里的`$`换成了`.`，还原回C名写法
            candidates.append(candidate.replace(".", "$"))
        for base in list(candidates):
            # clean_namespace会去掉一层命名空间前缀（如viola.collections.），
            # 补回该前缀后才是注册表里的键
            for namespace in self._namespace_without_import:
                candidates.append(namespace.replace(".", "$") + base)
        with _TYPE_DEF_REGISTRY_LOCK:
            for key in candidates:
                found: Optional[TypeName] = _TUPLE_TYPE_DEFS.get(key)
                if found is None:
                    found = _FUNCTION_TYPE_DEFS.get(key)
                if found is None:
                    found = _ARRAY_TYPE_DEFS.get(key)
                if found is not None:
                    return found
        return None

    @classmethod
    def type_def_texts(cls) -> list[str]:
        """按确定性顺序获取全部类型定义文本（结构体定义与函数指针typedef）。

        本方法在**模块编译期间**也会被调用（SourceFile.write经CompilerVM.get），
        此时"当前正在编译的模块"是所有权的归属者：渲染时按C名重建成员类型会触发
        登记（见_record_type_registration），那是重复登记，故把整段渲染标出来。
        """
        global _RENDERING_TYPE_DEFS
        _RENDERING_TYPE_DEFS += 1
        try:
            return cls._type_def_texts_inner()
        finally:
            _RENDERING_TYPE_DEFS -= 1

    @classmethod
    def _type_def_texts_inner(cls) -> list[str]:
        """按确定性顺序获取全部类型定义文本（结构体定义与函数指针typedef）。

        顺序由ordered_type_def_keys()给出：被引用的定义先于引用者输出，同层
        按类别（数组 -> 同步函数指针 -> 元组 -> 异步函数指针）与名称排序。
        各注册表的插入顺序取决于并行编译的线程交错，不能直接遍历（见开发
        疑问记录117）。

        每种复合类型的类型信息常量（见type_tag_impl_texts）的extern声明随其
        结构体定义一并输出。

        末尾追加内置类（string）原生方法的$async声明与所需元组结构体
        （见builtin_native_async_decl_texts与.ai_changes/0.1/218二.4）：这些声明
        不属于任何模块（内置类没有ClassDef），必须随类型定义输出到每个模块头，
        否则用户代码里的异步调用点看不到它们（C阶段报use of undeclared
        identifier）。放在最后是因为它们引用的元组结构体在前面的循环里输出。
        """
        texts: list[str] = []
        for category, name in ordered_type_def_keys():
            if category == _TYPEDEF_CATEGORY_ARRAY:
                type_def_text, tag_name = cls._array_type_decl_text(_ARRAY_TYPE_DEFS[name]), \
                    type_tag_c_name(_ARRAY_TYPE_DEFS[name])
            elif category == _TYPEDEF_CATEGORY_TUPLE:
                type_def_text, tag_name = _TUPLE_TYPE_DEFS[name].c_typedef_text, \
                    type_tag_c_name(_TUPLE_TYPE_DEFS[name])
            else:
                type_def_text, tag_name = _FUNCTION_TYPE_DEFS[name].c_typedef_text, \
                    type_tag_c_name(_FUNCTION_TYPE_DEFS[name])
            texts.append(type_def_text)
            if tag_name is not None:
                texts.append(f"extern const {_TYPE_TAG_STRUCT_NAMES[category]} {tag_name};")
        texts.extend(builtin_native_async_decl_texts())
        return texts

    @classmethod
    def type_tag_impl_texts(cls) -> list[str]:
        """按确定性顺序获取全部复合类型的类型信息常量的定义文本。

        与type_def_texts同样按ordered_type_def_keys()的顺序输出：被引用的
        类型信息先于引用者定义（元组/函数类型的成员类型数组要取它们的地址）。
        这些常量只在唯一编译单元__main__.c中定义一次（与元组/数组的实现同理），
        各模块头文件中是对应的extern声明（见type_def_texts），
        供函数值的形参类型表argTypes引用（见.ai_changes/0.1/199二.2）。
        """
        texts: list[str] = []
        for category, name in ordered_type_def_keys():
            if category == _TYPEDEF_CATEGORY_ARRAY:
                if name in _TYPE_TAG_RUNTIME_ARRAY_NAMES:
                    # 运行库自建的四种数组类型：常量定义在运行库（runtime.c），
                    # 编译器只输出extern声明（见type_def_texts），不在此定义
                    # （见.ai_changes/0.1/216）
                    continue
                texts.append(_array_type_tag_text(_ARRAY_TYPE_DEFS[name]))
            elif category == _TYPEDEF_CATEGORY_TUPLE:
                texts.append(_tuple_type_tag_text(_TUPLE_TYPE_DEFS[name]))
            else:
                texts.append(_function_type_tag_text(_FUNCTION_TYPE_DEFS[name]))
        return texts


    @staticmethod
    def _array_method_substitutions(arr_name: str) -> dict[str, str]:
        """获取数组方法体模板中占位符的替换文本（见ArrayMethodDesc.body）。

        替换文本与元素类型无关的部分在此给出；元素类型相关的占位符见
        _array_method_body_text的两个参数。模板中出现的每个占位符都必须在此
        有对应项，否则_array_method_body_text报错（避免新增方法时漏替换）。
        """
        return {
            # 下标归一化：形参（__getitem__的item / __setitem__的index，类型SIZE_T）
            # 按有符号数还原，负值从末尾计数。负数在SIZE_T里是其二补码，按int64
            # 解释即可还原，故不必改形参类型（改形参类型会影响调用解析）。
            # 归一化后在__getitem__/__setitem__实体中一律以下标变量idx访问data。
            # 归一化后仍为负（负向越界）由随后的越界检查报IndexError
            # （见.ai_changes/0.1/205）
            "@normalize_index_get@": SymbolTable._array_index_normalization_text("item"),
            "@normalize_index_set@": SymbolTable._array_index_normalization_text("index"),
            # 切片边界归一化（@normalize_slice_bounds@）不在此给出：零值切片
            # 的提前返回路径要写返回值槽位，槽位名（__getitem__的subarray /
            # __setitem__的newArray）与方法相关，故在_array_method_body_text
            # 里按desc逐个替换（见_array_slice_bounds_text的说明）。
            # 检查代码：越界/非法范围时上报异常并提前返回，不写出结果
            # （调用方的表达式求值可能有后续语句先于异常跳转执行）。
            # 第二个实参是下标形参名（即用户书写的下标），报错文本用它
            # （见.ai_changes/0.1/206一.4(b)）：与_array_method_descs中
            # __getitem__$_0/__setitem__$_0的形参名一致
            "@check_index_get@": SymbolTable._array_bounds_check_text(
                "idx", "item", ["memset(element, 0, sizeof(*element));"]),
            # 越界时返回槽位写NULL、**不**把接收者交回去（见.ai_changes/0.1/225）：
            # `=>`更新表达式里的接收者是一个"只借用数据区"的副本，调用方随后会
            # free那个副本再把返回槽位赋给它自己——交回`_this`等于把刚被free的
            # 指针又写回去，调用方下一次retain/release就是use-after-free（实测
            # `a => { [99] = 1; }`在glibc下报`malloc(): unaligned tcache chunk
            # detected`、ASan报heap-use-after-free）。返回槽位为NULL对调用方天然
            # 安全：释放处有`if (x)`守卫，异常挂起时该结果也不会被观察。
            "@check_index_set@": SymbolTable._array_bounds_check_text(
                "idx", "index", ["*newArray = NULL;"]),
            # 步长为0（读切片）：无条件上报，给出确定的空切片（调用方的表达式
            # 求值可能有后续语句先于异常跳转执行）。见
            # _array_slice_zero_step_check_text
            "@check_slice_step_zero@": SymbolTable._array_slice_zero_step_check_text(
                ["newResult->size = 0;", "newResult->data = NULL;", "*subarray = newResult;"]),
            # 步长为0（切片赋值）：与读路径同一道理（元素个数会除以0；赋值路径原先
            # 完全不看步长、静默按1处理，见.ai_changes/0.1/207五.11）。报错后返回槽位
            # 写NULL（不交回接收者，理由同@check_index_set@，见.ai_changes/0.1/225）
            "@check_slice_step_zero_set@": SymbolTable._array_slice_zero_step_check_text(
                ["*newArray = NULL;"]),
            # 扩展切片赋值（步长不为1，正负均可）的新数组个数与命中下标个数不符：
            # 无条件上报（语言级语义，与VIOLA_ARRAY_BOUNDS_CHECK无关），报错后返回
            # 槽位写NULL（不交回接收者，理由同@check_index_set@，见.ai_changes/0.1/225）
            "@check_slice_assign_size@": "\n".join([
                "\t\tif (newSubarray->size != sliceCount) {",
                "\t\t\tviola$lang$exception$sliceAssignSizeError(sliceCount, "
                "newSubarray->size, listener);",
                "\t\t\t*newArray = NULL;",
                "\t\t\treturn;",
                "\t\t}",
            ]),
            "@check_slice_range@": SymbolTable._array_slice_range_check_text(),
            # 结果数组的分配（各方法在此之后填充data与size）。运行期类型信息
            # （偏移16，见.ai_changes/0.1/216）：指向本数组类型的TypeInfo单例；运行库
            # 自建的四种数组类型其常量定义在runtime.c
            "@new_result@": f"{arr_name} *newResult = ({arr_name} *)viola$malloc(sizeof({arr_name})); "
                            f"newResult->$refCount = 1; newResult->$parent = NULL; "
                            f"newResult->$$vtable = (viola$lang$ptr)"
                            f"&{sanitize_c_identifier(arr_name)}$$tag;",
            # 本数组类型的空数组单例（见array_empty_instance_name与.ai_changes/0.1/
            # 237五·D1）：方法体开头的_this归一化与数组形参的归一化引用它
            "@empty_self@": array_empty_instance_name(arr_name),
        }

    @staticmethod
    def _array_elem_release_loop_text(elem: TypeName) -> str:
        """获取数组析构中逐个释放元素的循环文本（元素不持有值时为空）。

        数组持有其元素（元素存入时retain，见各方法体中的@elem_retain@），
        故析构时逐个递减并调用元素自身的析构函数。元素类型可能是类、元组或
        另一个数组（见.ai_changes/0.1/190）；借用类型（cpart结构体）的元素不持有
        其值，与非对象类型同样不释放，判据统一见type_holds_object
        （见.ai_changes/0.1/209一.2f）。

        计数按"$refCount位于对象首字段"直接取址，而不按成员名访问：数组方法的
        实现生成在__main__.c中，彼时元素类型通常只有前向声明。
        未展开的泛型实例壳（自嵌套泛型族的更深层实例）没有C定义、也不可能有值
        （见_tuple_elem_release_text的说明），同样不生成释放代码。
        """
        if isinstance(elem, ClassName) and elem.is_unexpanded_shell:
            return ""
        if not type_holds_object(elem):
            return ""
        return "\n".join([
            "\tfor (viola$lang$uint64 i = 0; i < _this->size; i++) {",
            "\t\tif (_this->data[i] && viola$lang$refcount_dec("
            "(viola$lang$atomic_uint32 *)(void *)_this->data[i]) == 0) {",
            f"\t\t\t{destructor_name(elem)}(_this->data[i], listener);",
            "\t\t}",
            "\t}",
        ])

    @staticmethod
    def _array_equality_body_lines(arr_name: str, elem: TypeName,
                                   desc: ArrayMethodDesc) -> list[str]:
        """获取数组`__eq__`/`__ne__`的C实体语句行（见.ai_changes/0.1/261二.3）。

        `__eq__`：先按"NULL即空数组"归一化两边，长度不同即不等，否则逐个元素
        用_elem_equality_lines比较（不等的处理是写0并返回），全等写1。
        `__ne__`：逐元素用元素的`__ne__`语义比较（.ai_changes/0.1/262二.6的答复
        "改为逐元素__ne__"）——长度不同即不等，任一元素不等即返回1，全等写0；
        同一对象（同一指针）直接写0（与CPython的list同一性短路一致，NaN元素
        的自比较因此仍为"不不等"）。
        返回槽位在每一条路径上都被写入（元素比较产生异常时也写0）：调用方的
        表达式求值可能有后续语句先于异常跳转执行（与数组其他方法的提前返回
        路径同一约定）。
        """
        empty: str = array_empty_instance_name(arr_name)
        if desc.suffix == "__ne__$_0":
            mismatch: list[str] = ["*result = 1;", "return;"]
            lines: list[str] = [
                f"\t_this = _this == NULL ? {empty} : _this;",
                f"\tother = other == NULL ? {empty} : other;",
                "\tif (_this == other) { *result = 0; return; }",
                f"\t{EXCEPTION_T} *$$exc = listener->exception;",
                "\tif (_this->size != other->size) { *result = 1; return; }",
                "\tfor (viola$lang$uint64 i = 0; i < _this->size; i++) {",
            ]
            lines.extend(_elem_equality_lines("_this->data[i]", "other->data[i]", elem,
                                              mismatch, "\t\t", "$$ne0", "ne"))
            lines.append("\t}")
            lines.append("\t*result = 0;")
            return lines
        mismatch = ["*result = 0;", "return;"]
        lines = [
            f"\t_this = _this == NULL ? {empty} : _this;",
            f"\tother = other == NULL ? {empty} : other;",
            # 同一个数组（同一指针）直接相等：数组不可变，自比较必然相等。
            # 这也与CPython的list比较一致（逐元素比较前有同一性短路：
            # `a = [nan]; a == a`为真）；不短路时NaN元素会让自比较为假。
            "\tif (_this == other) { *result = 1; return; }",
            f"\t{EXCEPTION_T} *$$exc = listener->exception;",
            "\tif (_this->size != other->size) { *result = 0; return; }",
            "\tfor (viola$lang$uint64 i = 0; i < _this->size; i++) {",
        ]
        lines.extend(_elem_equality_lines("_this->data[i]", "other->data[i]", elem,
                                          mismatch, "\t\t", "$$eq0", "eq"))
        lines.append("\t}")
        lines.append("\t*result = 1;")
        return lines

    @staticmethod
    def _array_to_string_body_lines(arr_name: str, elem: TypeName,
                                    desc: ArrayMethodDesc) -> list[str]:
        """获取数组`toString`的C实体语句行（见.ai_changes/0.1/262二.3、263）。

        形态仿CPython的list repr：`[1, 2, 3]`、空数组`[]`。NULL接收者按"null即
        空数组"归一，故打印`[]`。每个元素按_elem_to_string_lines渲染（基本类型/
        字符串/枚举/类/接口/嵌套数组/元组），两端加方括号、元素间`", "`。

        拼接改为**一次性分配**（262.txt二.2的答复，.ai_changes/0.1/263）：先逐个
        渲染元素并把元素串收进片段表（长度未知，按_this->size分配），再由
        _array_join_helper_text按总长分配一个缓冲区、一次复制出结果。原先是
        逐次`string.__add__`，每个元素都把整个累加器复制一遍，代价随元素数成
        平方（2000元素约0.2s、10000元素约3.2s）。
        元素渲染可能上报异常：按元组toString的同一手法（sync_exc_text + 早退
        到清理标签），异常路径上释放已渲染的元素串与片段表、返回槽位写NULL。
        片段表归拼接助手所有（连同其中的元素串的引用），成功路径不再释放。
        """
        empty: str = array_empty_instance_name(arr_name)
        string_type = globals().get("StringTypeName")
        lines: list[str] = [
            f"\t_this = _this == NULL ? {empty} : _this;",
            f"\t{EXCEPTION_T} *$$exc = listener->exception;",
            f"\t{STRING_T} *$$e = NULL;",
            f"\t{STRING_T} **$$parts = _this->size > 0 ? ({STRING_T} **)"
            f"viola$calloc(_this->size, sizeof({STRING_T} *)) : NULL;",
            "\tfor (viola$lang$uint64 i = 0; i < _this->size; i++) {",
        ]
        elem_lines: Optional[list[str]] = _elem_to_string_lines("_this->data[i]", elem)
        if elem_lines is None:
            # 防御：不可渲染的数组不会走到这里（见array_to_string_supported）
            raise InternalCompilerException(
                f"Element type {elem.name} of array {arr_name} can not be rendered.",
                SourceInfo(""))
        if "*" in elem.c_calling_name and not isinstance(elem, ArrayTypeName) \
                and not _is_empty_tuple_type(elem) \
                and elem is not string_type:
            # 空元素是合法值（元组/类/接口）：渲染成"null"，不调用其
            # toString（空接收者检查会上报异常；与元组成员的同一处理）。
            # 数组元素除外：NULL数组按空数组口径，交给它自己的toString输出
            # `[]`（见.ai_changes/0.1/262五·D6）。字符串元素同样除外：加引号的
            # 助手自己归一NULL、渲染成`''`（262.txt二.9的答复，见.ai_changes/0.1/263）
            elem_lines = [
                "\t\tif (_this->data[i] == NULL) { $$e = NULL; }",
                "\t\telse {",
                *["\t" + line for line in elem_lines],
                "\t\t}"
            ]
        else:
            elem_lines = ["\t" + line for line in elem_lines]
        lines.extend(elem_lines)
        lines.append(sync_exc_text("\t\t"))
        lines.append("\t\tif ($$exc != NULL) { goto $$_err; }")
        lines.append("\t\t$$parts[i] = $$e;")
        lines.append("\t\t$$e = NULL;")
        lines.append("\t}")
        lines.append(f"\t{ARRAY_JOIN_FUNC}($$parts, _this->size, result, listener);")
        lines.append("\treturn;")
        lines.append(label_text("$$_err"))
        lines.extend(SymbolTable._tuple_release_lines("$$e"))
        # 片段表按值全零初始化（viola$calloc）：未渲染到的槽位是NULL，释放是
        # 空操作。已渲染的元素串各持有一个引用，在此全部归还
        lines.append("\tif ($$parts != NULL) {")
        lines.append("\t\tfor (viola$lang$uint64 $$j = 0; $$j < _this->size; $$j++) {")
        for line in SymbolTable._tuple_release_lines("$$parts[$$j]"):
            lines.append("\t" + line)
        lines.append("\t\t}")
        lines.append("\t\tfree($$parts);")
        lines.append("\t}")
        lines.append("\t*result = NULL;")
        return lines

    @staticmethod
    def _array_method_body_text(arr_name: str, elem: TypeName, desc: ArrayMethodDesc) -> list[str]:
        """获取数组方法体的C语句行（替换模板中的占位符）。

        元素类型相关的占位符在此替换：@elem_assigning@为元素的赋值形式
        （c_assigning_name，用于内存分配的转换与data的写回）、@elem_size@为
        sizeof(元素类型)。替换后若仍留有占位符（表中写错名字）则报错，避免
        生成无法编译的C代码。
        """
        if desc.suffix in ARRAY_EQUALITY_SUFFIXES:
            return SymbolTable._array_equality_body_lines(arr_name, elem, desc)
        if desc.suffix == ARRAY_TO_STRING_SUFFIX:
            return SymbolTable._array_to_string_body_lines(arr_name, elem, desc)
        substitutions: dict[str, str] = SymbolTable._array_method_substitutions(arr_name)
        # 切片边界归一化：s->hasStart/s->hasEnd为"下界/上界是否被写出"
        # （见.ai_changes/0.1/205、206一.5、208）。省略的边界按步长取向、写出的
        # 边界按有符号数解释（负值从末尾计数）后截断，不报错；随后算出命中
        # 下标的个数（sliceCount）与步长绝对值（stride）、方向（forward）。
        # 零值切片（NULL）上报后立即返回、不进行求值（见.ai_changes/0.1/239，
        # 238.txt二.2的答复），提前返回路径按本方法的返回值槽位名写NULL
        # （与@check_index_set@同一手法：NULL对调用方天然安全）。
        result_slot: str = "subarray" if desc.suffix.startswith("__getitem__") else "newArray"
        substitutions["@normalize_slice_bounds@"] = SymbolTable._array_slice_bounds_text(result_slot)
        elem_call: str = elem.c_calling_name
        substitutions["@elem_assigning@"] = elem.c_assigning_name
        substitutions["@elem_size@"] = f"sizeof({elem_call.strip()})"
        # 元素的所有权：元素存入容器时计一次数（不持有值的类型——基本类型与借用
        # 类型——用空操作版本），容器析构时递减并调用元素自身的析构函数（见开发
        # 疑问记录190、209一.2f）
        if type_holds_object(elem):
            substitutions["@elem_retain@"] = "VIOLA_ELEM_RETAIN"
        else:
            substitutions["@elem_retain@"] = "VIOLA_ELEM_RETAIN_NOOP"
        substitutions["@elem_release_loop@"] = SymbolTable._array_elem_release_loop_text(elem)
        lines: list[str] = []
        # 空值归一化（见.ai_changes/0.1/237五·D1）：手册把数组的null与空数组同口径
        # （"数组的null同样按空数组口径"），而生成C的数组零值就是NULL——局部量/
        # 成员/返回槽未赋值、只走一条分支的函数没写返回槽，得到的都是NULL。
        # 改前每个方法都直接解引用_this（`_this->size`、`_this->data`），null数组
        # 上的length()/z[i]/切片/concat/append/insert/forEach都按NULL解引用崩溃
        # （实测0xC0000005）。归一化后这些形状按空数组执行：length()得0、切片得
        # 空数组、concat/append/insert把空数组当参与方，与"NULL即空"的既有口径
        # （string/slice的运行库入口）一致。析构函数不归一化：调用方只在计数归零
        # 时调用它，收到NULL直接返回即可（对空数组单例本身调用析构无意义）。
        if desc.suffix == "__del__$_0":
            lines.append("\tif (_this == NULL) { return; }")
        else:
            lines.append(f"\t_this = _this == NULL ? {array_empty_instance_name(arr_name)} : _this;")
        for template in desc.body:
            text: str = template
            for token, value in substitutions.items():
                text = text.replace(token, value)
            remaining: str = find_placeholder(text)
            if remaining != "":
                raise InternalCompilerException(
                    f"Unknown placeholder {remaining} in the body of array method {desc.suffix}.",
                    SourceInfo(""))
            lines.append(text)
        return lines

    @staticmethod
    def _array_param_text(c_type: str, name: str, is_return_slot: bool = False) -> str:
        """拼接数组方法形参的类型与名字。

        基本类型的c_calling_name带尾随空格（如"viola$lang$int "）、类类型以"*"
        结尾（如"viola$lang$string *"），故不能一律插入空格：类型以标识符字符
        结尾时补空格（避免类型与形参名粘连成同一个标识符），否则直接相接。
        返回值槽位在其后附加"*"（声明返回类型的指针形式，见
        _array_sync_signature_text），总是跟着空格。
        """
        if is_return_slot:
            return f"{c_type}* {name}"
        if c_type != "" and (c_type[-1].isalnum() or c_type[-1] in "_$"):
            return f"{c_type} {name}"
        return f"{c_type}{name}"

    @staticmethod
    def _array_sync_signature_text(arr_name: str, desc: ArrayMethodDesc, terminator: str) -> str:
        """获取数组方法同步声明/实现的首行文本（两者的形参表一致，仅结尾不同）。

        接收者为第一个形参；返回值以指针形参接收，其C类型为声明返回类型的
        指针形式（c_calling_name加"*"，对基本类型与类类型均即c_assigning_name）。
        """
        params: list[str] = [f"{arr_name} *_this"]
        params += [SymbolTable._array_param_text(t.c_calling_name, name) for t, name in desc.args]
        params += [SymbolTable._array_param_text(t.c_calling_name, name, True) for t, name in desc.rets]
        params.append(f"{LISTENER_T} *listener")
        return f"void {arr_name}${desc.suffix}({', '.join(params)}){terminator}"

    @staticmethod
    def _array_sync_decl_text(arr_name: str, desc: ArrayMethodDesc) -> str:
        """获取数组方法同步声明的文本（与同步实现同源，见.ai_changes/0.1/148）。"""
        return SymbolTable._array_sync_signature_text(arr_name, desc, ";")

    @staticmethod
    def _tuple_type_name(type_names: list[str]) -> str:
        """获取元组结构体的C名称（与编译器按成员类型名生成的元组一致）。

        命名规则集中在TupleTypeName.c_name_of_names（成员写作"长度$成员C名"，
        见.ai_changes/0.1/219），此处不再各自拼一遍。
        """
        return TupleTypeName.c_name_of_names(type_names)

    @staticmethod
    def _array_type_decl_text(arr_type: "ArrayTypeName") -> str:
        """获取数组类型的结构体定义与方法声明文本。

        方法声明由方法表生成（见_array_sync_decl_text），与同步实现、$async包装
        及方法注册同源，不再各自维护一份文本（见.ai_changes/0.1/148、153）。

        方法声明与$async声明都置于结构体定义之外（见.ai_changes/0.1/154）：string[]、
        uint8[]等数组类型的结构体由运行库头文件runtime.h定义（同名include guard），
        其guard在包含本文件的编译单元中已定义，guard内的声明会被整块跳过，模块内
        调用其数组方法（如viola$lang$string$$array$length$_0）便没有原型（gcc隐式
        声明警告）。结构体本身不能重复定义，故只把声明移出guard；声明所需的
        结构体由runtime.h或紧随其前的guard块给出。
        """
        arr_name: str = arr_type.c_alloc_name
        elem: TypeName = arr_type.element_type
        elem_asg: str = elem.c_assigning_name
        descs: list[ArrayMethodDesc] = _array_emitted_descs(arr_type)
        return "\n".join([
            f"#ifndef _VIOLA_ARRAY_T_{arr_name}",
            f"#define _VIOLA_ARRAY_T_{arr_name}",
            "typedef struct {",
            "\tviola$lang$atomic_uint32 $refCount;",
            "\tviola$lang$ptr $parent;",
            # 运行期类型信息（偏移16）：由分配处写入本数组类型的ArrayTypeInfo
            # 常量，供(as X)动态转换、数组协变检查与object值的运行期判别使用
            # （见.ai_changes/0.1/216）。布局须与runtime.h的四种运行库数组结构体、
            # gen_async_wrappers.py的gen_array_def一致
            "\tviola$lang$ptr $$vtable;",
            f"\t{elem_asg} data;",
            "\tviola$lang$uint64 size;",
            f"}} {arr_name};",
            "#endif",
            # 空数组单例的extern声明（见array_empty_instance_name与.ai_changes/0.1/
            # 237五·D1）：定义在__main__.c（见array_type_impl_texts），各模块的
            # 调用点（toString的接收者归一化等）引用它，故随方法声明一同输出。
            # 置于结构体guard之外：运行库自建的数组类型（string[]等）其结构体由
            # runtime.h给出、guard已定义，声明仍须出现在每个模块头里
            f"extern {arr_name} *{array_empty_instance_name(arr_name)};",
            *map(lambda desc: SymbolTable._array_sync_decl_text(arr_name, desc), descs),
            # $async包装所需的实参/返回元组结构体与$async声明（见.ai_changes/0.1/146）。
            # 元组结构体自带include guard，函数声明重复出现不影响语义。
            "\n\n".join(map(lambda desc: SymbolTable._array_async_tuple_defs_text(arr_name, desc),
                            descs)),
            "\n".join(map(lambda desc: SymbolTable._array_async_decl_text(arr_name, desc), descs))
        ])

    @staticmethod
    def _array_async_tuple_defs_text(arr_name: str, desc: ArrayMethodDesc) -> str:
        """获取一个数组方法的$async实参/返回元组的结构体定义文本（见.ai_changes/0.1/146）。

        元组结构体随方法声明一同输出到模块头文件（带include guard，与
        type_def_texts生成的同名定义不冲突）：异步调用的实参/返回元组按被调
        方法声明的类型构造，这些元组类型未必由编译器按需注册。
        """
        return "\n".join([
            SymbolTable._tuple_typedef_text(
                SymbolTable._tuple_type_name([arr_name] + [t.name for t, _ in desc.args]),
                [f"{arr_name} *"] + [t.c_calling_name for t, _ in desc.args]),
            SymbolTable._tuple_typedef_text(
                SymbolTable._tuple_type_name([t.name for t, _ in desc.rets]),
                [t.c_calling_name for t, _ in desc.rets])
        ])

    @staticmethod
    def _array_async_decl_text(arr_name: str, desc: ArrayMethodDesc) -> str:
        """获取一个数组方法的$async声明文本（见.ai_changes/0.1/146）。"""
        args_tuple: str = SymbolTable._tuple_type_name([arr_name] + [t.name for t, _ in desc.args])
        rets_tuple: str = SymbolTable._tuple_type_name([t.name for t, _ in desc.rets])
        return f"void {arr_name}${desc.suffix}$async({args_tuple} * params, " \
               f"{rets_tuple} * returns, viola$threads$Listener *listener);"

    @staticmethod
    def _array_check_text(condition: str, report: str,
                          extra: Optional[list[str]] = None) -> str:
        """
        获取数组下标越界检查的C代码（__getitem__$_0/__setitem__$_0共用；
        非法切片范围原先也走本函数，现已改为无条件上报，见
        _array_slice_range_check_text）。

        检查由运行库的VIOLA_ARRAY_BOUNDS_CHECK宏控制，默认开启，条件成立时
        上报异常（可被catch捕获）；以-DVIOLA_ARRAY_BOUNDS_CHECK=0编译可关闭
        （见.ai_changes/0.1/124）。

        条件成立时提前返回，不写出结果：调用方的表达式求值可能有后续语句先于
        异常跳转执行，故extra给出把结果置于确定值的语句（该值在异常路径上
        被丢弃，但不应是未初始化的值）。
        :param condition: 触发检查的C条件表达式。
        :param report: 条件成立时上报异常的C语句。
        :param extra: 条件成立时在返回前执行的语句列表。
        :return: 检查代码文本。
        """
        lines: list[str] = [
            "#if VIOLA_ARRAY_BOUNDS_CHECK",
            f"\tif ({condition}) {{",
            f"\t\t{report}",
        ]
        lines += [f"\t\t{line}" for line in (extra if extra is not None else [])]
        lines += ["\t\treturn;", "\t}", "#endif"]
        return "\n".join(lines)

    @staticmethod
    def _array_slice_zero_step_check_text(extra: Optional[list[str]] = None) -> str:
        """
        获取切片步长为0的上报C代码（__getitem__$_1/__setitem__$_1共用）。

        步长为0时元素个数计算会除以0（整数除零是UB，x86上触发SIGFPE），
        遍历循环也永不结束（见.ai_changes/0.1/135）。步长为0是语言级语义错误，
        故本检查不由VIOLA_ARRAY_BOUNDS_CHECK控制——与_array_check_text不同：
        原先读切片路径的这条检查受其控制，关闭检查时除零与死循环都会出现。

        依赖的局部量（_array_slice_bounds_text给出）：step（按二补码int64解释的
        步长，为0时即0）。
        :param extra: 上报后在返回前执行的语句列表（把结果置于确定值）。
        :return: 检查代码文本。
        """
        lines: list[str] = [
            "\tif (step == 0) {",
            "\t\tviola$lang$exception$sliceStepError((viola$lang$uint64)step, listener);",
        ]
        lines += [f"\t\t{line}" for line in (extra if extra is not None else [])]
        lines += ["\t\treturn;", "\t}"]
        return "\n".join(lines)

    @staticmethod
    def _array_index_normalization_text(param_name: str) -> str:
        """
        获取数组下标归一化的C代码（__getitem__$_0/__setitem__$_0的实体开头）。

        下标的形参类型是SIZE_T，负索引即其二补码：按int64解释即可还原，负值
        从末尾计数（与字符串__getitem__($_0)一致，见.ai_changes/0.1/205）。形参
        类型保持SIZE_T：-1到SIZE_T的隐式转换被前端接受（实测），改形参类型会
        影响调用解析（见.ai_changes/0.1/205）。归一化后仍为负（负向越界）由随后的
        越界检查报IndexError。归一化的结果命名为idx，实体中一律以idx访问data。
        :param param_name: 下标形参的名字（__getitem__为item，__setitem__为index）。
        :return: 归一化代码文本。
        """
        return "\n".join([
            f"\tviola$lang$int64 idx = (viola$lang$int64){param_name};",
            "\tif (idx < 0) { idx += (viola$lang$int64)_this->size; };",
        ])

    @staticmethod
    def _array_slice_bounds_text(result_slot: str) -> str:
        """
        获取数组切片边界归一化的C代码（__getitem__$_1/__setitem__$_1的实体开头）。

        :param result_slot: 返回值槽位的变量名（__getitem__的subarray /
            __setitem__的newArray）。零值切片（NULL）的提前返回路径用它把槽位
            写为NULL（见下）。

        与CPython的切片语义（PySlice_Unpack + PySlice_AdjustIndices）完全一致：

        1. 步长以SIZE_T存放，负值即其二补码，按int64解释即可还原（与下标归一化
           同一口径）；`step == 0`留给上报路径，本段不计算个数（除零是UB）。
        2. 省略的边界按步长取向：省略下界时正步长取0、负步长取容器末下标
           （size-1）；省略上界时正步长取size、负步长取-1（"第一个元素之前"）。
        3. 写出的边界按有符号数解释：负值先加size，仍为负时截到"步长方向的起点"
           （负步长取-1、正步长取0）；不小于size时截到"步长方向的终点"
           （负步长取size-1、正步长取size）。越界一律按边界截断、不报错。
        4. 命中下标的个数：正步长 `start < stop ? (stop-start-1)/step + 1 : 0`；
           负步长 `stop < start ? (start-stop-1)/(-step) + 1 : 0`。

        下界/上界"是否被写出"由切片对象的hasStart/hasEnd字段给出
        （viola_libs/viola/runtime.h的struct viola$lang$slice，由编译器SliceRef
        写入）：省略上界与显式写-1在运行期完全同值（a[:-1]曾被当成整个数组，
        见.ai_changes/0.1/205），省略下界与显式写0在运行期完全同值（a[::-1]曾被当成
        a[0::-1]，见.ai_changes/0.1/206一.5与208），故都必须由字段判定。

        结果命名为start/stop（int64）、stride（=|step|）、sliceCount（命中个数）、
        forward（步长为正），供实体中后续的检查、@check_slice_range@与循环使用。

        空值切片**上报可捕获异常后立即返回、不进行求值**（见.ai_changes/0.1/239，
        238.txt二.2的答复"如果切片是NULL，则不应进行求值，而是直接报错"）：生成C
        的零值就是NULL——slice变量未赋值或函数在一条分支上没写返回槽时，`a[z]`
        的z是NULL。改前本段直接读`s->step`，按NULL解引用崩溃（实测数组侧
        rc=0xC0000005、字符串侧SIGILL）；238轮先上报、再归一到空切片继续算出
        确定值，本轮按答复改为"上报后直接返回"：NULL切片不是合法值，没有可继续
        的语义，也不应该产生任何结果对象（结果槽位写NULL，调用方的守卫与析构都
        按零值处理）。上报走viola$lang$exception$nullValueReport（RuntimeException
        族，与编译器侧那些零值检查同族），由语句末尾的同步路径（或异步的等待点）
        送给catch或清理路径。
        :return: 归一化代码文本。
        """
        return "\n".join([
            "\tif (s == NULL) {",
            "\t\tviola$lang$exception$nullValueReport(listener, "
            "\"null slice: cannot use a null slice as a subscript\");",
            f"\t\t*{result_slot} = NULL;",
            "\t\treturn;",
            "\t}",
            "\tviola$lang$int64 step = (viola$lang$int64)s->step;",
            "\tviola$lang$int64 size = (viola$lang$int64)_this->size;",
            "\tviola$lang$int64 start = s->hasStart ? (viola$lang$int64)s->start "
            ": (step < 0 ? size - 1 : 0);",
            "\tviola$lang$int64 stop = s->hasEnd ? (viola$lang$int64)s->end "
            ": (step < 0 ? -1 : size);",
            "\tif (s->hasStart) {",
            "\t\tif (start < 0) { start += size; if (start < 0) { start = step < 0 ? -1 : 0; } }",
            "\t\telse if (start >= size) { start = step < 0 ? size - 1 : size; }",
            "\t}",
            "\tif (s->hasEnd) {",
            "\t\tif (stop < 0) { stop += size; if (stop < 0) { stop = step < 0 ? -1 : 0; } }",
            "\t\telse if (stop >= size) { stop = step < 0 ? size - 1 : size; }",
            "\t}",
            "\tviola$lang$uint64 stride = 0;",
            "\tviola$lang$uint64 sliceCount = 0;",
            "\tint forward = step > 0 ? 1 : 0;",
            "\tif (forward) {",
            "\t\tstride = (viola$lang$uint64)step;",
            "\t\tsliceCount = start < stop "
            "? (viola$lang$uint64)(stop - start - 1) / stride + 1 : 0;",
            "\t}",
            "\telse if (step < 0) {",
            # |step|按"先加一、再取负、再补一"计算：step为INT64_MIN时直接取负会溢出
            "\t\tstride = (viola$lang$uint64)(-(step + 1)) + 1;",
            "\t\tsliceCount = stop < start "
            "? (viola$lang$uint64)(start - stop - 1) / stride + 1 : 0;",
            "\t}",
        ])

    @staticmethod
    def _array_bounds_check_text(index_var: str, raw_index_var: str,
                                 extra: Optional[list[str]] = None) -> str:
        """
        获取数组下标越界检查的C代码。

        数组的__getitem__/__setitem__原先直接读写data[index]，越界时静默读取
        相邻堆内存（见.ai_changes/0.1/124）。越界时上报IndexError。

        下标先经_array_index_normalization_text归一化（负值从末尾计数），
        故此处同时检查归一化后仍为负的情形（负向越界）：原先只判"不小于长度"，
        负值被当作天文数字的无符号数而报出（见.ai_changes/0.1/205）。
        内部访问用归一化下标，报错文本则给出用户书写的原始（有符号）下标
        （见.ai_changes/0.1/206一.4(b)）：原先报归一化后的无符号值，a[-6]在
        长度为5的数组上报出18446744073709551615。原始下标即归一化前的形参
        值，按int64解释（与归一化同一口径）。
        :param index_var: 归一化后的下标变量名（idx）。
        :param raw_index_var: 下标形参的名字（__getitem__$_0为item，
                              __setitem__$_0为index），其值为用户书写的下标。
        :param extra: 越界时在返回前执行的语句列表。
        :return: 检查代码文本。
        """
        return SymbolTable._array_check_text(
            f"{index_var} < 0 || (viola$lang$uint64){index_var} >= _this->size",
            f"viola$lang$exception$indexErrorSigned((viola$lang$int64){raw_index_var}, "
            f"_this->size, listener);",
            extra)

    @staticmethod
    def _array_slice_range_check_text() -> str:
        """
        获取数组切片赋值（__setitem__$_1）的范围检查C代码。

        切片赋值原先以_this->size - (end - start) + newSubarray->size计算新长度，
        其中end被截断到size而start未做上界截断；start > end时（如a[3:1] = [...]）
        end - start按uint64下溢为极大值，随后的malloc通常失败并解引用空指针
        （见.ai_changes/0.1/129）。范围非法时上报viola$lang$exception$sliceErrorSigned。

        本检查**无条件执行**（不再由VIOLA_ARRAY_BOUNDS_CHECK控制，见开发疑问
        记录209）：关闭该宏时原先静默按"把[stop, start)这段重复一遍"计算——
        长度算式 `size - (stop - start) + 新数组长度` 里的下溢被随后的加法抵消，
        结果长度恰好等于各循环实际写出的元素个数，于是既不报错也不越界，
        只是结果与用户的意图无关（a[3:1] = [9] 在长度5的数组上得到
        [10,20,30,9,20,30,40,50]）。与步长为0的上报（见
        _array_slice_zero_step_check_text）同一手法：非法范围是语言级语义错误，
        与"是否检查下标越界"无关。

        本检查在_array_slice_bounds_text（把start/stop按有符号数归一化并截断）之后
        执行，故start > stop只可能是"写出来的范围本身反了"（如a[3:1] = [...]），
        仍报错、不改为静默（见.ai_changes/0.1/205）。

        报错文本给出用户书写的原始起止值与归一化后的值（见.ai_changes/0.1/206一.4(b)
        与208二.4）：a[-1:-3]原先报"start 4 > end 2"（只有归一化值）、改动后报
        "start -1→4 > end -3→2"（双写）；书写值与归一化值相同时只写书写值，
        故a[3:1]仍报"start 3 > end 1"。未写出的那一侧传归一化值（两者相等，
        不出现箭头）。

        越界时把接收者交给返回槽位，与__setitem__$_0同样须先retain（返回槽位
        持有其值，调用方会释放它，不计数即越权递减接收者的计数，见开发疑问
        记录205）。
        :return: 检查代码文本。
        """
        return "\n".join([
            "\tif (start > stop) {",
            "\t\tviola$lang$exception$sliceErrorSigned("
            "s->hasStart ? (viola$lang$int64)s->start : start, "
            "s->hasEnd ? (viola$lang$int64)s->end : stop, "
            "start, stop, listener);",
            "\t\t*newArray = NULL;",
            "\t\treturn;",
            "\t}",
        ])

    @classmethod
    def _array_async_impl_texts(cls, arr_type: "ArrayTypeName") -> list[str]:
        """获取一个数组类型全部方法的$async实现文本（见.ai_changes/0.1/146）。

        包装体与编译器为有函数体的函数生成的$async包装等价（声明式原生函数的
        包装见build_tools/lib_tools/gen_async_wrappers.py）：解包实参元组
        （接收者为$0）→ 调用同步实现 → 把返回值写回返回元组；同步实现上报的
        异常经Exception$what()/perror报告后交回调用线程。
        实参/返回元组按被调方法声明的形参/返回类型构造（见CallOp的
        _async_arg_types/_async_ret_types），故包装体按声明类型解包/写回即可。

        元组结构体的typedef在此一并输出（带与编译器一致的include guard，
        与头文件中的同名定义不冲突）：本方法在类型定义文本生成之后调用，
        此时再注册元组类型来不及输出到（已生成的）头文件。
        """
        results: list[str] = []
        arr_name: str = arr_type.c_alloc_name
        for desc in _array_emitted_descs(arr_type):
            args_desc: list[tuple[str, str]] = [("_this", f"{arr_name} *")] + \
                [(name, t.c_calling_name) for t, name in desc.args]
            rets_desc: list[tuple[str, str]] = [(name, t.c_calling_name) for t, name in desc.rets]
            args_tuple: str = cls._tuple_type_name([arr_name] + [t.name for t, _ in desc.args])
            rets_tuple: str = cls._tuple_type_name([t.name for t, _ in desc.rets])
            results.append(cls._tuple_typedef_text(
                args_tuple, [c_type for _, c_type in args_desc]))
            results.append(cls._tuple_typedef_text(
                rets_tuple, [c_type for _, c_type in rets_desc]))
            indent: str = "\t\t"
            lines: list[str] = [
                f"void {arr_name}${desc.suffix}$async({args_tuple} * params, "
                f"{rets_tuple} * returns, viola$threads$Listener *listener) {{",
                f"\t{EXCEPTION_T} *$$exc = listener->exception;",
                # 异步任务开始执行时压入B栈，结束时退栈（与编译器生成的包装体一致，
                # 见.ai_changes/0.1/87）
                f"\t{STACK_B_PUSH_FUNC}(listener->currentThreadId);",
                "\tdo {",
            ]
            # 无实参/无返回值时不使用对应的元组，显式标记以避免-Wunused-parameter
            if len(desc.args) == 0:
                lines.append(f"{indent}(void)params;")
            if len(desc.rets) == 0:
                lines.append(f"{indent}(void)returns;")
            # 形参/返回值的局部变量：对象的初值为NULL，其余为0
            for name, c_type in args_desc + rets_desc:
                zero: str = "NULL" if "*" in c_type else "0"
                lines.append(f"{indent}{c_type}{name} = {zero};")
            for i, (name, _) in enumerate(args_desc):
                lines.append(f"{indent}{name} = params->${i};")
            lines.append(f"{indent}if ($$exc) goto $$_async_err;")
            call_args: list[str] = [name for name, _ in args_desc] + \
                [f"&{name}" for name, _ in rets_desc] + ["listener"]
            lines.append(f"{indent}{arr_name}${desc.suffix}({', '.join(call_args)});")
            # 同步实现可能通过listener上报异常：按"后抛优先 + 上下文链"取回
            # （见sync_exc_text）
            lines.append(sync_exc_text(indent))
            for i, (name, _) in enumerate(rets_desc):
                lines.append(f"{indent}returns->${i} = {name};")
            lines.append(f"{indent}if ($$exc) goto $$_async_err;")
            lines.append(f"{indent}goto $$_async_done;")
            lines.append("\t} while (0);")
            lines.extend([
                label_text("$$_async_err"),
                # 不在此处向stderr报告：异常留在listener->exception上，由等待方
                # 取回并交给catch块。"异常被处理"指最终被catch块捕获，故预先打印
                # 会使已被catch的异常被报告两次（见.ai_changes/0.1/197一.4）；
                # 未被任何catch块捕获者由程序入口（__main__.c）报告。
                label_text("$$_async_done"),
                # 正常路径与异常路径在此汇合，B栈在两条路径上都恰好退栈一次
                # （与编译器为有函数体的定义生成的包装体一致，见SqDef._source）。
                # 原先此处另有一行`if ($$exc) { goto $$_async_cleanup; }`：该标签
                # 就在本行之前，异常在传播时它退化成原地死循环，执行异步数组方法
                # 的任务永不返回，等待它的线程（主线程）永久挂起
                # （实测：async越界赋值挂住runtime_test_project，见.ai_changes/0.1/197）
                label_text("$$_async_cleanup"),
                f"\t{STACK_B_POP_FUNC}(listener->currentThreadId);",
                "}"
            ])
            results.append("\n".join(lines))
        return results

    @staticmethod
    def _tuple_typedef_text(name: str, member_c_types: list[str]) -> str:
        """获取元组结构体的typedef文本（不构造元组对象，避免注册新类型）。

        与TupleTypeName.c_typedef_text一致（含include guard与析构函数声明），
        保证两处生成的文本同名时互相兼容。
        """
        members: str = "\n".join(
            f"\t{c_type} ${i};" for i, c_type in enumerate(member_c_types))
        if members != "":
            members += "\n"
        return "\n".join([
            f"#ifndef _VIOLA_TUPLE_T_{name}",
            f"#define _VIOLA_TUPLE_T_{name}",
            "typedef struct {",
            "\tviola$lang$atomic_uint32 $refCount;",
            "\tviola$lang$ptr $parent;",
            # $$vtable（偏移16）：与TupleTypeName.c_typedef_text、
            # 运行库的viola$collections$Tuple、gen_async_wrappers.py的
            # gen_tuple_def四处必须一致（见.ai_changes/0.1/216）
            "\tviola$lang$ptr $$vtable;",
            "\tviola$lang$uint64 size;",
            f"\t{TUPLE_DEL_FIELD_T}",
            members,
            f"}} {name};",
            tuple_del_decl_text(name),
            "#endif"
        ])

    @staticmethod
    def _tuple_elem_release_text(tuple_name: str, index: int, member: TypeName) -> str:
        """获取元组析构中释放一个成员槽位的C文本（成员不持有值时为空）。

        元组持有其元素（元素存入时retain，见TupleRef.front_text），析构时逐个
        递减并调用元素自身的析构函数（与数组同一做法，见.ai_changes/0.1/190、192）。
        借用类型（cpart结构体，如SyncPtr）的成员不持有其值，与非对象类型同样
        不释放：否则释放会调用不存在的析构函数、而retain会引用不存在的成员，
        生成的C编译不过（见type_holds_object与.ai_changes/0.1/209一.2f）。
        计数按"$refCount位于对象首字段（偏移0）"直接取址，不按成员名访问：
        元素类型可能是只有前向声明的类。
        """
        if isinstance(member, ClassName) and member.is_unexpanded_shell:
            # 未展开的泛型实例壳（自嵌套泛型族的更深层实例）没有C定义，也不
            # 可能有值（值只能存在于显式写出该类型的实例里，而显式写出会把
            # 壳就地升级为完整实例，见fill_instance_on_demand）：出现在元组
            # 元素位置上只是"方法的签名类型"这一侧面产物（FunctionTypeName
            # 的返回元组按返回类型构造类型，见D1），不可能被分配/析构，因而不
            # 生成释放代码（读其members会报UninstantiatedGenericInstanceException）。
            return ""
        if not type_holds_object(member):
            return ""
        member_text: str = f"_this->${index}"
        return "\n".join([
            f"\t\t\tif ({member_text} && {REFCOUNT_DEC_FUNC}("
            f"(viola$lang$atomic_uint32 *)(void *)({member_text})) == 0) {{",
            f"\t\t\t\t{destructor_name(member)}({member_text}, listener);",
            "\t\t\t}",
        ])

    @classmethod
    def tuple_type_impl_texts(cls) -> list[str]:
        """获取所有已注册元组类型的析构函数与toString的实现文本（生成到唯一编译单元__main__.c中）。

        元组按元素类型单态化（见.ai_changes/0.1/192）：每个元组类型有自己的析构函数，
        逐个释放其持有的对象成员后回收结构体；可渲染的元组另有一个toString
        （见_get_tuple_to_string_method），把各成员按"成员自己的toString语义"
        渲染成`(元素1, 元素2, ...)`（见.ai_changes/0.1/220）。
        按类型名排序，避免输出随并行编译的线程交错变化（见.ai_changes/0.1/117）。
        """
        results: list[str] = []
        # 只输出**确实被请求过**toString的元组（见_tuple_to_string_methods）：
        # 此处不再"逐个元组问一句能不能渲染"——那样会在输出阶段为程序中每个
        # 可渲染的元组都造一个toString方法，连带登记其$async实参元组；而输出
        # 阶段已在头文件生成之后，这些新类型的结构体声明无处可去，同一元组还可能
        # 被反复包一层（每输出一次就多一层实参元组，形如`(((int32)))`的C名）
        with _TYPE_DEF_REGISTRY_LOCK:
            # 在锁内取快照并按类型名排序：其他编译线程可能正在登记新类型
            # （见_TYPE_DEF_REGISTRY_LOCK）
            snapshot: dict[str, TupleTypeName] = dict(_TUPLE_TYPE_DEFS)
            registered: list[TupleTypeName] = [snapshot[k] for k in sorted(snapshot.keys())]
        # 数组的toString（.ai_changes/0.1/262二.3）按元素类型生成实体，其中对元组
        # 元素直接调用元组的toString：数组实现晚于本函数输出，元组方法要在此
        # 之前创建好（与下面的值相等同一理由）
        cls._ensure_array_element_tuple_to_string()
        to_string_tuples: list[TupleTypeName] = [
            method.cls for method in cls._tuple_to_string_methods()]
        # 值相等（见.ai_changes/0.1/261二.3）：先为"作为数组元素出现的元组"补出
        # 方法——数组的__eq__实现按元素类型生成，其中对元组元素直接调用元组的
        # __eq__，而数组实现晚于本函数输出；等到那时再创建方法就没有实现可输出了
        cls._ensure_array_element_tuple_equality()
        equality_methods: list[tuple[TupleTypeName, str]] = cls._tuple_equality_methods()
        # 拼接助手：元组的（见_tuple_append_helpers_text）只在有元组toString时
        # 输出；数组的（见_array_join_helper_text）只在有数组toString时输出。
        # 263起两者分开：数组改用一次分配，不再引用元组的逐次拼接助手
        # （否则只用到数组时生成一个未使用的static函数，C编译器报未使用告警）
        if len(to_string_tuples) > 0:
            results.append(cls._tuple_append_helpers_text())
        if cls._array_to_string_needed():
            results.append(cls._array_join_helper_text())
        # 先出声明与$async的实参/返回元组结构体：本函数在头文件生成之后才运行，
        # 此间新登记的（嵌套）元组类型已来不及写进头文件（与数组同一处境，
        # 见_array_async_impl_texts），而同步实现里对嵌套元组toString的调用、
        # $async包装的签名都要靠这些声明
        for tuple_type in to_string_tuples:
            results.append("\n".join(cls._tuple_to_string_decl_texts(tuple_type)))
        for tuple_type, equality_suffix in equality_methods:
            results.append("\n".join(
                cls._tuple_equality_decl_texts(tuple_type, equality_suffix)))
        for tuple_type in registered:
            name: str = tuple_type.name
            members: list[str] = list(filter(
                lambda x: x != "",
                (cls._tuple_elem_release_text(name, i, t)
                 for i, t in enumerate(tuple_type.types))))
            results.append("\n".join([
                # 首形参为void *：元组的$del成员与运行库的转发函数共用同一
                # 函数指针类型，分配处写入时无需强制转换（见tuple_del_decl_text）
                f"void {tuple_del_name(name)}(void *$$this, {LISTENER_T} *listener) {{",
                f"\t{name} *_this = ({name} *)$$this;",
                # 调用方已递减至0（见.ai_changes/0.1/190），此处释放成员后回收元组
                "\tif (_this == NULL) { return; }",
                "\tif (_this->$refCount == 0) {",
                "\t\tif (_this->$parent) { ((viola$lang$uint32 *)_this->$parent)[0]--; }",
                "\t\telse {",
                *members,
                "\t\t\tfree(_this); _this = NULL;",
                "\t\t}",
                "\t}",
                "}"]))
        for tuple_type in to_string_tuples:
            results.append(cls._tuple_to_string_impl_text(tuple_type))
        for tuple_type, equality_suffix in equality_methods:
            results.append(cls._tuple_equality_impl_text(tuple_type, equality_suffix))
        # 各元组toString的$async包装置于全部同步实现之后，使其调用的同步函数
        # 已在本单元内定义（与数组同一理由，见array_type_impl_texts）
        for tuple_type in to_string_tuples:
            results.append(cls._tuple_to_string_async_impl_text(tuple_type))
        for tuple_type, equality_suffix in equality_methods:
            results.append(cls._tuple_equality_async_impl_text(tuple_type, equality_suffix))
        return results

    @classmethod
    def _tuple_to_string_methods(cls) -> list[MethodName]:
        """获取需要生成实现的元组toString方法（含被嵌套元组间接用到的）。

        一个元组的实现会调用其**成员元组**的toString（见_tuple_elem_to_string_lines），
        故先让这些成员的方法也被创建（成员的方法同由_get_tuple_to_string_method
        惰性创建）；方法在遍历成员时才可能新增，故反复扫描直到不再新增。
        按元组C名排序，避免输出随线程交错变化（见.ai_changes/0.1/117）。
        """
        methods: list[MethodName] = []
        while True:
            for method in methods:
                tuple_type: TupleTypeName = method.cls
                for index, elem_type in enumerate(tuple_type.types):
                    # 只求值不求用：目的是让成员元组的方法被创建出来
                    _tuple_elem_to_string_lines(index, elem_type)
            known: set[str] = set(map(lambda m: m.cls.name, methods))
            new_methods: list[MethodName] = [
                m for name, m in _TUPLE_TO_STRING_METHODS.items() if name not in known]
            if len(new_methods) == 0:
                return sorted(methods, key=lambda m: m.cls.name)
            methods.extend(new_methods)

    @staticmethod
    def _tuple_to_string_decl_texts(tuple_type: TupleTypeName) -> list[str]:
        """获取一个元组toString的声明、$async声明与其实参/返回元组的结构体定义。

        这些声明置于include guard**之外**（调用方见c_typedef_text的说明），
        并同时用在头文件与__main__.c中：实参/返回元组按被调方法声明的
        形参/返回类型构造（接收者为其首个成员，见CallOp._async_arg_types），
        元组类型未必由编译器按需注册，故与声明一并输出（带include guard，
        与type_def_texts的同名定义兼容）。
        """
        args_tuple: str = SymbolTable._tuple_type_name([tuple_type.name])
        rets_tuple: str = SymbolTable._tuple_type_name([STRING_T])
        return [
            f"void {tuple_to_string_name(tuple_type.name)}({tuple_type.name} *_this, "
            f"{STRING_T} **result, {LISTENER_T} *listener);",
            SymbolTable._tuple_typedef_text(args_tuple, [tuple_type.c_calling_name]),
            SymbolTable._tuple_typedef_text(rets_tuple, [f"{STRING_T} *"]),
            f"void {tuple_to_string_async_name(tuple_type.name)}({args_tuple} * params, "
            f"{rets_tuple} * returns, {LISTENER_T} *listener);"
        ]

    @staticmethod
    def _tuple_equality_decl_texts(tuple_type: TupleTypeName, suffix: str) -> list[str]:
        """获取一个元组值相等方法的声明、$async声明与实参/返回元组的结构体定义。

        与_tuple_to_string_decl_texts同一形状（置于include guard之外，实参/返回
        元组按声明类型构造并一并输出）：这些方法可能由数组的__eq__实现或嵌套
        元组的实现间接用到，调用点所在编译单元未必见过它们的声明。
        """
        name: str = tuple_type.name
        func: str = f"{name}{suffix}"
        args_tuple: str = SymbolTable._tuple_type_name([name, name])
        rets_tuple: str = SymbolTable._tuple_type_name([BOOL.name])
        return [
            f"void {func}({name} *_this, {name} *other, "
            f"{BOOL.c_calling_name}*result, {LISTENER_T} *listener);",
            SymbolTable._tuple_typedef_text(
                args_tuple, [tuple_type.c_calling_name, tuple_type.c_calling_name]),
            SymbolTable._tuple_typedef_text(rets_tuple, [BOOL.c_calling_name]),
            f"void {func}$async({args_tuple} * params, "
            f"{rets_tuple} * returns, {LISTENER_T} *listener);"
        ]

    @classmethod
    def _ensure_tuple_equality_for_type(cls, t: TypeName) -> None:
        """为类型t中出现的元组补出值相等方法（递归，供数组__eq__实现使用）。

        数组的__eq__实现按元素类型生成、直接调用元素的__eq__：元素是元组或
        其成员是元组时，那些方法必须在实现输出之前就已创建（见
        _ensure_array_element_tuple_equality）。只沿**组件类型**递归（元组的
        成员、数组的元素），不沿新建的实参元组递归，故不会自我增殖。
        """
        if isinstance(t, TupleTypeName):
            # `==`与`!=`的可用性分开判定（.ai_changes/0.1/262二.6）
            if _tuple_can_eq(t):
                _get_tuple_eq_method(t)
            if _tuple_can_ne(t):
                _get_tuple_ne_method(t)
            if not (_tuple_can_eq(t) or _tuple_can_ne(t)):
                return
            for member in t.types:
                cls._ensure_tuple_equality_for_type(member)
        elif isinstance(t, ArrayTypeName) and not isinstance(t, EmptyArrayTypeName):
            cls._ensure_tuple_equality_for_type(t.raw_element_type)

    @classmethod
    def _ensure_array_element_tuple_equality(cls) -> None:
        """为所有可比较数组类型的元素（及其组件）补出元组值相等方法。"""
        with _TYPE_DEF_REGISTRY_LOCK:
            arrays: list[ArrayTypeName] = list(_ARRAY_TYPE_DEFS.values())
        for arr_type in arrays:
            if array_equality_supported(arr_type, "__eq__$_0") \
                    or array_equality_supported(arr_type, "__ne__$_0"):
                cls._ensure_tuple_equality_for_type(arr_type.raw_element_type)

    @classmethod
    def _ensure_tuple_to_string_for_type(cls, t: TypeName) -> None:
        """为类型t中出现的元组补出toString方法（递归，供数组toString实现使用）。

        数组的toString按元素类型生成、直接调用元素的toString：元素是元组或
        其成员是元组时，那些方法必须在实现输出之前就已创建（见
        _ensure_array_element_tuple_to_string）。只沿**组件类型**递归（元组的
        成员、数组的元素），不沿新建的实参元组递归，故不会自我增殖。
        """
        if isinstance(t, TupleTypeName):
            if not _tuple_can_to_string(t):
                return
            _get_tuple_to_string_method(t)
            for member in t.types:
                cls._ensure_tuple_to_string_for_type(member)
        elif isinstance(t, ArrayTypeName) and not isinstance(t, EmptyArrayTypeName):
            cls._ensure_tuple_to_string_for_type(t.raw_element_type)

    @classmethod
    def _ensure_array_element_tuple_to_string(cls) -> None:
        """为所有可渲染数组类型的元素（及其组件）补出元组toString方法。"""
        for arr_type in cls._registered_array_types():
            if array_to_string_supported(arr_type):
                cls._ensure_tuple_to_string_for_type(arr_type.raw_element_type)

    @staticmethod
    def _registered_array_types() -> list[ArrayTypeName]:
        """获取已注册数组类型的快照（按类型名排序，输出顺序稳定）。"""
        with _TYPE_DEF_REGISTRY_LOCK:
            snapshot: dict[str, ArrayTypeName] = dict(_ARRAY_TYPE_DEFS)
        return [snapshot[k] for k in sorted(snapshot.keys())]

    @classmethod
    def _array_to_string_needed(cls) -> bool:
        """判断是否有数组类型需要按元素的toString（决定是否输出拼接助手）。"""
        return any(array_to_string_supported(a) for a in cls._registered_array_types())

    @classmethod
    def _tuple_equality_methods(cls) -> list[tuple[TupleTypeName, str]]:
        """获取需要生成实现的元组值相等方法（含被嵌套元组间接用到的）。

        与_tuple_to_string_methods同一手法：一个元组的比较会调用其**成员元组**
        的__eq__，故先让这些成员的方法也被创建，反复扫描直到不再新增。
        只遍历已创建的方法（不遍历全部登记过的元组），避免输出阶段为程序中
        每个可比较元组都造一个方法（见_tuple_to_string_method_if_any的说明）。
        按元组C名与方法后缀排序，避免输出随线程交错变化（见.ai_changes/0.1/117）。
        """
        methods: list[tuple[MethodName, str]] = []
        while True:
            for method, _suffix in methods:
                tuple_type: TupleTypeName = method.cls
                for member in tuple_type.types:
                    cls._ensure_tuple_equality_for_type(member)
            known: set[tuple[str, str]] = {(m.cls.name, s) for m, s in methods}
            new_methods: list[tuple[MethodName, str]] = [
                (m, TUPLE_EQ_SUFFIX) for name, m in _TUPLE_EQ_METHODS.items()
                if (name, TUPLE_EQ_SUFFIX) not in known]
            new_methods += [
                (m, TUPLE_NE_SUFFIX) for name, m in _TUPLE_NE_METHODS.items()
                if (name, TUPLE_NE_SUFFIX) not in known]
            if len(new_methods) == 0:
                # 对外给出(元组类型, 后缀)对：调用方按元组类型取C名与成员
                return sorted(((m.cls, s) for m, s in methods),
                              key=lambda x: (x[0].name, x[1]))
            methods.extend(new_methods)

    @classmethod
    def _tuple_equality_impl_text(cls, tuple_type: TupleTypeName, suffix: str) -> str:
        """获取一个元组值相等/不等方法的同步实现文本。

        __eq__：两边为NULL时按同一性比较（都空为真），否则逐个成员用
        _elem_equality_lines比较，全等写1。
        __ne__：逐成员用成员的`__ne__`语义比较（.ai_changes/0.1/262二.6的答复
        "改为逐元素__ne__"）：都空或同一个元组写0，任一成员不等写1。
        """
        name: str = tuple_type.name
        func: str = f"{name}{suffix}"
        want_ne: bool = suffix == TUPLE_NE_SUFFIX
        mismatch: list[str] = ["*result = 1;", "return;"] if want_ne \
            else ["*result = 0;", "return;"]
        lines: list[str] = [
            f"void {func}({name} *_this, {name} *other, "
            f"{BOOL.c_calling_name}*result, {LISTENER_T} *listener) {{",
            f"\t{EXCEPTION_T} *$$exc = listener->exception;",
        ]
        if len(tuple_type.types) == 0:
            # 零成员元组只有**一个**值：`()`。NULL槽位与`()`字面量都是这个值
            # （与容器渲染同一口径：`t[0].toString()`对NULL槽位也给`"()"`，
            # 见266二.6）。改前沿用了非空元组的"一边NULL即不相等"判据，
            # `(void,int32) t=(nov(),7); t[0] == ()`因而为false——同一个空元组
            # 值与NULL槽位被当成不同（.ai_changes/0.1/267五·H1的相邻形状）。
            # 空元组没有成员可比较、也没有"缺失"可言，故恒相等（__ne__恒false）。
            lines.append("\t(void)_this; (void)other; (void)listener; (void)$$exc;")
            lines.append("\t*result = " + ("0" if want_ne else "1") + ";")
            lines.append("}")
            return "\n".join(lines)
        lines.append(
            "\tif (_this == NULL || other == NULL) { *result = _this == other ? "
            + ("0" if want_ne else "1") + " : " + ("1" if want_ne else "0") + "; return; }")
        lines.append(
            # 同一个元组直接相等/不不等（元组不可变，自比较必然相等；与CPython
            # 的同一性短路一致，NaN成员也因此不会让自比较为假）
            "\tif (_this == other) { *result = " + ("0" if want_ne else "1") + "; return; }")
        for index, member in enumerate(tuple_type.types):
            lines.append(f"\t/* 成员 ${index}：{member.source_name} */")
            lines.extend(_elem_equality_lines(f"_this->${index}", f"other->${index}", member,
                                              mismatch, "\t", f"$$e{index}",
                                              "ne" if want_ne else "eq"))
        lines.append("\t*result = " + ("0" if want_ne else "1") + ";")
        lines.append("}")
        return "\n".join(lines)

    @classmethod
    def _tuple_equality_async_impl_text(cls, tuple_type: TupleTypeName, suffix: str) -> str:
        """获取一个元组值相等方法的$async包装文本（形状仿_tuple_to_string_async_impl_text）。

        解包实参元组（接收者为$0、另一值为$1）→ 调用同步实现 → 把返回值写回
        返回元组；同步实现上报的异常经sync_exc_text取回后留在listener上。
        """
        name: str = tuple_type.name
        func: str = f"{name}{suffix}"
        args_tuple: str = cls._tuple_type_name([name, name])
        rets_tuple: str = cls._tuple_type_name([BOOL.name])
        indent: str = "\t\t"
        return "\n".join([
            f"void {func}$async({args_tuple} * params, "
            f"{rets_tuple} * returns, {LISTENER_T} *listener) {{",
            f"\t{EXCEPTION_T} *$$exc = listener->exception;",
            f"\t{STACK_B_PUSH_FUNC}(listener->currentThreadId);",
            "\tdo {",
            f"{indent}{name} *_this = NULL;",
            f"{indent}{name} *other = NULL;",
            f"{indent}{BOOL.c_calling_name}result = 0;",
            f"{indent}_this = params->$0;",
            f"{indent}other = params->$1;",
            f"{indent}if ($$exc) goto $$_async_err;",
            f"{indent}{func}(_this, other, &result, listener);",
            sync_exc_text(indent),
            f"{indent}returns->$0 = result;",
            f"{indent}if ($$exc) goto $$_async_err;",
            f"{indent}goto $$_async_done;",
            "\t} while (0);",
            label_text("$$_async_err"),
            label_text("$$_async_done"),
            label_text("$$_async_cleanup"),
            f"\t{STACK_B_POP_FUNC}(listener->currentThreadId);",
            "}"
        ])

    @staticmethod
    def _tuple_release_lines(var_text: str) -> list[str]:
        """获取释放一个字符串临时量的C语句行（返回槽位与临时量同一约定）。

        与编译器为字符串局部量生成的释放文本逐字一致（见expression.py的
        release_text调用点）：先递减，归零才调用字符串析构（字符串另有data
        缓冲区，直接free结构体会漏掉它，见.ai_changes/0.1/190）。
        """
        return ["\t" + line for line in release_text(
            var_text, f"{STRING_T}$__del__$_0({var_text}, listener);\n{var_text} = NULL;"
        ).split("\n")]

    @classmethod
    def _tuple_append_helpers_text(cls) -> str:
        """获取元组toString拼接用的两个C助手函数的文本。

        助手把"追加一个元素串"与"追加一个字面量"的引用计数动作集中在一处：
        累加器为NULL时取该串为初值（引用随之移交），否则拼接出新的串、释放旧
        累加器与传入的元素串（`__add__`生成新串、不持有实参，见string.c）。
        元素串为NULL时按"null"处理：NULL元素、`_stringToString(NULL)`返回NULL、
        用户类的toString返回NULL三种情形都由这一条兜住，否则随后的拼接会解引用
        NULL（`string.c`的__add__不判空）。
        """
        return "\n".join([
            "/* 元组toString的拼接助手：把一个字符串追加到累加器上（编译器生成，见symbol.py） */",
            f"static void {_TUPLE_APPEND_STRING_FUNC}({STRING_T} **$$acc, {STRING_T} *$$e,",
            f"                                                  {LISTENER_T} *listener) {{",
            f"\t{STRING_T} *$$old = NULL;",
            f"\t{STRING_T} *$$next = NULL;",
            f'\tif ($$e == NULL) {{ $$e = {STRING_T}$fromCharString("null"); }}',
            "\tif (*$$acc == NULL) { *$$acc = $$e; return; }",
            "\t$$old = *$$acc;",
            f"\t{STRING_T}$__add__$_0($$old, $$e, &$$next, listener);",
            *SymbolTable._tuple_release_lines("$$old"),
            *SymbolTable._tuple_release_lines("$$e"),
            "\t*$$acc = $$next;",
            "}",
            "",
            f"static void {_TUPLE_APPEND_LITERAL_FUNC}({STRING_T} **$$acc, const char *lit,",
            f"                                                   {LISTENER_T} *listener) {{",
            f"\t{_TUPLE_APPEND_STRING_FUNC}($$acc, {STRING_T}$fromCharString(lit), listener);",
            "}"
        ])

    @classmethod
    def _array_join_helper_text(cls) -> str:
        """获取数组toString的片段拼接助手（见.ai_changes/0.1/263，262.txt二.2）。

        先按片段总长**一次分配**缓冲区，再复制：`[` + 片段 + `, ` + ... + `]`。
        代价与元素数线性（原先逐次字符串相加，是平方）。NULL片段渲染成
        `null`：调用点对非字符串的NULL元素（元组/类/接口）写$$e=NULL，与
        262轮"空值元素渲染成null"的既有输出一致；字符串元素走加引号的助手，
        永不产生NULL片段（NULL输入渲染为`''`）。片段串与片段表归本助手所有，
        复制完成后逐个归还元素串引用并回收片段表。
        """
        null_text: str = "null"
        return "\n".join([
            "/* 数组toString的片段拼接助手（编译器生成，见symbol.py）：按总长一次分配，见.ai_changes/0.1/263 */",
            f"static void {ARRAY_JOIN_FUNC}({STRING_T} **$$parts, viola$lang$uint64 $$count,",
            f"                                     {STRING_T} **$$result, {LISTENER_T} *listener) {{",
            "\tviola$lang$uint64 $$total = 2 + ($$count > 0 ? 2 * ($$count - 1) : 0);",
            "\tfor (viola$lang$uint64 $$i = 0; $$i < $$count; $$i++) {",
            "\t\tif ($$parts[$$i] != NULL) { $$total += $$parts[$$i]->length; }",
            f"\t\telse {{ $$total += {len(null_text)}; }}",
            "\t}",
            # 分配走OOM助手（见.ai_changes/0.1/207五.2）
            "\tviola$lang$uint16 *$$buf = (viola$lang$uint16 *)"
            "viola$mallocArray($$total, sizeof(viola$lang$uint16));",
            "\tviola$lang$uint64 $$pos = 0;",
            "\t$$buf[$$pos++] = '[';",
            "\tfor (viola$lang$uint64 $$i = 0; $$i < $$count; $$i++) {",
            f"\t\t{STRING_T} *$$p = $$parts[$$i];",
            "\t\tif ($$i > 0) { $$buf[$$pos++] = ','; $$buf[$$pos++] = ' '; }",
            "\t\tif ($$p != NULL && $$p->length > 0) {",
            "\t\t\tmemcpy($$buf + $$pos, $$p->data, sizeof(viola$lang$uint16) * $$p->length);",
            "\t\t\t$$pos += $$p->length;",
            "\t\t} else if ($$p == NULL) {",
            "\t\t\t$$buf[$$pos++] = 'n'; $$buf[$$pos++] = 'u';",
            "\t\t\t$$buf[$$pos++] = 'l'; $$buf[$$pos++] = 'l';",
            "\t\t}",
            "\t}",
            "\t$$buf[$$pos++] = ']';",
            # 片段串与片段表归本助手所有：复制完成后逐个归还元素串引用并回收片段表
            "\tfor (viola$lang$uint64 $$i = 0; $$i < $$count; $$i++) {",
            *["\t\t" + line for line in cls._tuple_release_lines("$$parts[$$i]")],
            "\t}",
            "\tfree($$parts);",
            f"\t*$$result = {STRING_T}$fromOwnedData($$buf, $$total);",
            "}"
        ])

    @classmethod
    def _tuple_to_string_impl_text(cls, tuple_type: TupleTypeName) -> str:
        """获取一个元组类型toString的同步实现文本。

        形状：`(` + 元素0 + `, ` + 元素1 + ... + `)`（1元组收尾补一个逗号，
        即`(5,)`——与源码里一元组的写法一致，并与1元组的**类型**写法`(int32)`
        区分开；0元组为`()`，见.ai_changes/0.1/220）。
        接收者为NULL时输出`null`：string/数组/元组的空值是合法值（见手册
        "对象的空值"一节），元组的调用点没有编译器插入的空接收者检查
        （见expression.py对(ArrayTypeName, TupleTypeName)的豁免），故由本实现
        自己兜底。
        元素是**借用**：`_this->$i`直接交给元素自己的toString，不retain、不release；
        元素渲染出的串与累加器各持有1个引用，用完立即释放（见_tuple_release_lines），
        收尾把最后1个引用交给返回槽位（与_int32ToString"返回槽持有一个引用"同约定）。
        """
        name: str = tuple_type.name
        types: list[TypeName] = list(tuple_type.types)
        lines: list[str] = [
            f"void {tuple_to_string_name(name)}({name} *_this, {STRING_T} **result, "
            f"{LISTENER_T} *listener) {{",
            f"\t{EXCEPTION_T} *$$exc = listener->exception;",
            f"\t{STRING_T} *$$acc = NULL;",
            f"\t{STRING_T} *$$e = NULL;",
            "\tif (_this == NULL) {",
            # 空元组（void）的唯一值就是`()`：它的槽位即使是NULL也按`()`给出，
            # 与容器内的渲染口径一致（见.ai_changes/0.1/266二.6；成员/元素访问
            # `t[0].toString()`同此）。非空元组的NULL接收者仍输出`null`。
            f'\t\t*result = {STRING_T}$fromCharString("()");' if len(types) == 0 else
            f'\t\t*result = {STRING_T}$fromCharString("null");',
            "\t\treturn;",
            "\t}",
            f'\t{_TUPLE_APPEND_LITERAL_FUNC}(&$$acc, "(", listener);',
        ]
        for index, elem_type in enumerate(types):
            if index > 0:
                lines.append(f'\t{_TUPLE_APPEND_LITERAL_FUNC}(&$$acc, ", ", listener);')
            lines.append(f"\t/* 元素 ${index}：{elem_type.source_name} */")
            elem_lines: Optional[list[str]] = _tuple_elem_to_string_lines(index, elem_type)
            if elem_lines is None:
                # 防御：不可渲染的元组不会走到这里（见_tuple_can_to_string）
                raise InternalCompilerException(
                    f"Element {index} of tuple {name} can not be rendered to a string.",
                    tuple_type.src_info)
            if "*" in elem_type.c_calling_name \
                    and not isinstance(elem_type, ArrayTypeName) \
                    and not _is_empty_tuple_type(elem_type) \
                    and elem_type is not globals().get("StringTypeName"):
                # 对象成员可以是空值（字符串/元组/类，见手册"对象的空值"一节）：
                # 空值不调用它自己的toString——运行库对空接收者的方法调用会上报
                # "null receiver: cannot call ..."（见lang/exception.c），而元组成员
                # 的空值是合法值，渲染成"null"即可（见_tuple_append_helpers_text）。
                # **数组除外**：NULL数组按空数组口径（手册"数组与元组的值相等"
                # 一节），它自己的toString把NULL归一为空数组单例、输出`[]`，
                # 故照常调用（探针agComp262/s12_null_nested_arrays、s13，
                # 见.ai_changes/0.1/262五·D6）。**字符串除外**：加引号的助手自己
                # 归一NULL、渲染成`''`（262.txt二.9的答复，见.ai_changes/0.1/263）。
                elem_lines = [
                    f"\tif (_this->${index} == NULL) {{ $$e = NULL; }}",
                    "\telse {",
                    *["\t" + line for line in elem_lines],
                    "\t}"
                ]
            lines.extend(elem_lines)
            # 元素的toString可能上报异常（用户类的toString里可以throw）：按调用点
            # 同一手法取回异常并早退，此时不写返回槽位（调用方在异常路径不读它）
            lines.append(sync_exc_text("\t"))
            lines.append("\tif ($$exc != NULL) { goto $$_err; }")
            lines.append(f"\t{_TUPLE_APPEND_STRING_FUNC}(&$$acc, $$e, listener);")
            # 元素串的引用已随追加移交或释放（见_tuple_append_helpers_text）
            lines.append("\t$$e = NULL;")
        # 1元组收尾补一个逗号（`(5,)`），与源码里一元组的写法一致、且与1元组的
        # **类型**写法`(int32)`区分（见.ai_changes/0.1/220）
        tail: str = ",)" if len(types) == 1 else ")"
        lines.append(f'\t{_TUPLE_APPEND_LITERAL_FUNC}(&$$acc, "{tail}", listener);')
        lines.extend([
            # 成功路径：累加器上的唯一引用直接交给返回槽位（与_int32ToString
            # "返回槽持有一个引用"同约定），元素串此时必为NULL（每个元素用过即置空）
            "\t*result = $$acc;",
            "\treturn;",
            # 异常路径：累加器与元素串各持有1个引用，在此释放后不写返回槽位
            # （调用方在异常路径不读返回槽位，见sync_exc_text的调用点约定）
            label_text("$$_err"),
            *cls._tuple_release_lines("$$acc"),
            *cls._tuple_release_lines("$$e"),
            "\t*result = NULL;",
            "}"
        ])
        return "\n".join(lines)

    @classmethod
    def _tuple_to_string_async_impl_text(cls, tuple_type: TupleTypeName) -> str:
        """获取一个元组类型toString的$async包装文本（形状仿_array_async_impl_texts）。

        解包实参元组（接收者为$0）→ 调用同步实现 → 把返回值写回返回元组；同步
        实现上报的异常经sync_exc_text取回后留在listener上，由等待方交给catch块
        （不在此处报告，与编译器生成的包装体一致）。实参/返回元组按被调方法声明的
        类型构造（接收者+形参、返回类型，见CallOp._async_arg_types/_async_ret_types），
        故包装体按其声明解包/写回即可。
        """
        name: str = tuple_type.name
        args_tuple: str = cls._tuple_type_name([name])
        rets_tuple: str = cls._tuple_type_name([STRING_T])
        indent: str = "\t\t"
        return "\n".join([
            f"void {tuple_to_string_async_name(name)}({args_tuple} * params, "
            f"{rets_tuple} * returns, {LISTENER_T} *listener) {{",
            f"\t{EXCEPTION_T} *$$exc = listener->exception;",
            # 异步任务开始执行时压入B栈，结束时退栈（与编译器生成的包装体一致）
            f"\t{STACK_B_PUSH_FUNC}(listener->currentThreadId);",
            "\tdo {",
            f"{indent}{name} *_this = NULL;",
            f"{indent}{STRING_T} *result = NULL;",
            f"{indent}_this = params->$0;",
            f"{indent}if ($$exc) goto $$_async_err;",
            f"{indent}{tuple_to_string_name(name)}(_this, &result, listener);",
            sync_exc_text(indent),
            f"{indent}returns->$0 = result;",
            f"{indent}if ($$exc) goto $$_async_err;",
            f"{indent}goto $$_async_done;",
            "\t} while (0);",
            label_text("$$_async_err"),
            label_text("$$_async_done"),
            label_text("$$_async_cleanup"),
            f"\t{STACK_B_POP_FUNC}(listener->currentThreadId);",
            "}"
        ])

    @classmethod
    def array_type_impl_texts(cls) -> list[str]:
        """获取所有已注册数组类型方法的C实现文本（生成到唯一编译单元__main__.c中）。

        同步实现由方法表生成（与同步声明、$async包装同源，见.ai_changes/0.1/148），
        含各方法的同步实现与$async包装（后者见.ai_changes/0.1/146）。
        按类型名排序，避免输出随并行编译的线程交错变化（见.ai_changes/0.1/117）。
        """
        results: list[str] = []
        with _TYPE_DEF_REGISTRY_LOCK:
            # 在锁内取快照并按类型名排序（见_TYPE_DEF_REGISTRY_LOCK）
            array_snapshot: dict[str, ArrayTypeName] = dict(_ARRAY_TYPE_DEFS)
            registered: list[ArrayTypeName] = [array_snapshot[k] for k in sorted(array_snapshot.keys())]
        for arr_type in registered:
            arr_name: str = arr_type.c_alloc_name
            # 空数组单例的定义（见array_empty_instance_name与.ai_changes/0.1/237
            # 五·D1）：$parent指向静态计数、析构只递减它而不free静态对象
            # （与string的空串单例同一机制，见lang/string.c的说明）；
            # $$vtable指向本类型的类型信息常量（定义在本文件后段或runtime.c，
            # 此处已可取其地址）；data为NULL、size为0，正常路径不读data。
            # 定义在方法实现之前：方法体开头的_this归一化引用它。
            empty_name: str = array_empty_instance_name(arr_name)
            results.append("\n".join([
                f"static viola$lang$uint32 {empty_name}Holder = 1;",
                f"static {arr_name} {empty_name}Object = {{1, (viola$lang$ptr)&{empty_name}Holder, "
                f"(viola$lang$ptr)&{sanitize_c_identifier(arr_name)}$$tag, NULL, 0}};",
                f"{arr_name} *{empty_name} = &{empty_name}Object;",
            ]))
            for desc in _array_emitted_descs(arr_type):
                results.append("\n".join(
                    [cls._array_sync_signature_text(arr_name, desc, " {")]
                    + cls._array_method_body_text(arr_name, arr_type.element_type, desc)
                    + ["}"]))
        # 各方法的$async包装（见.ai_changes/0.1/146）置于全部同步实现之后，
        # 使其调用的同步函数已在本单元内定义：即使某数组类型的方法声明未出现在
        # 模块头文件中，也能靠先行的定义避免隐式声明警告
        for arr_type in registered:
            results.extend(cls._array_async_impl_texts(arr_type))
        return results

    def __contains__(self, item: tuple[NamedSymbol | str, Optional[tuple[TypeName, ...]]]) -> bool:
        """
        判断一个符号是否存在于表中。
        """
        if isinstance(item[0], TypeName):
            # 组合类型（元组、数组、函数等）检查其成员类型是否都已定义
            for t in item[0].used_types:
                if (t.name, None) in self.symbols or (self.clean_namespace(t.name), None) in self.symbols:
                    continue
                if isinstance(t, (TupleTypeName, ArrayTypeName, FunctionTypeName, ClassName)):
                    if not self.__contains__((t, None)):
                        return False
                    continue
                return False
            return True
        if isinstance(item[0], NamedSymbol):
            if item[0].name.startswith(self._namespace_name + "$"):
                return (item[0].name[len(self._namespace_name):], item[1]) in self.symbols
            return item[0] in self.symbols.values()
        original_name: str = item[0] if isinstance(item[0], str) else item[0].name
        if original_name.startswith(TUPLE_T + "$") or original_name.endswith("$$array"):
            # 组合类型（元组/数组）由编译器按需生成结构体定义
            return True
        if original_name.startswith("viola$lang$Pointer$") or original_name.startswith("Pointer$"):
            # 指针类型
            return True
        item = self.clean_namespace(original_name), item[1]
        mangled: str = mangle_bare_c_name(item[0])
        if mangled != item[0]:
            # 同_lookup_symbol：名字是C关键字、生成的C按裸名调用的库函数名或隐式
            # 形参名时取改名后的形式（形参/返回值以改名后的C名登记，且须遮蔽
            # 外层同名绑定，见.ai_changes/0.1/209二.7、224五.11与260五·A2）。
            # 例外：语句的局部变量以源码名登记且位于更深的作用域时，源码名绑定
            # 胜出（否则会被外层的C名绑定顶掉）。
            mangled_depth: int = self._binding_scope_index((mangled, item[1]))
            if mangled_depth >= 0:
                raw_depth: int = self._binding_scope_index(item)
                if mangled_depth >= raw_depth:
                    item = (mangled, item[1])
        if item not in self.symbols and (original_name, item[1]) in self.symbols:
            # 命名空间清理后的名称未命中，但原始限定名存在（import导入的符号）
            item = (original_name, item[1])
        if item not in self.symbols:
            functions: list[tuple[str, Optional[tuple[TypeName, ...]]]] = [k for k in self.symbols.keys() if
                                                                           k[0] == item[0]]
            if isinstance(item[0], str) and item[1] is None:
                if len(functions) > 0:
                    return True
                item2 = item[0].replace(".", "$")
                result = self._type_name_parser.parse(self._src_info, item2)
                if result is None:
                    return False
                for t in result.used_types:
                    # 泛型实例可用其完整C名（含定义模块前缀）作为符号表键；
                    # clean_namespace会剥掉该前缀，导致“contains为假、getitem仍
                    # 能解析”的不一致。表达式位置的`Stack::<int32>(...)`因此曾
                    # 被误建成名为类型文本的局部变量，生成`Stack::<int32>`非法C
                    # 表达式（见T69跨模块/泛型构造回归）。先按解析结果的精确C名
                    # 查询，再兼容原有的命名空间清理回退。
                    if (t.name, None) not in self.symbols \
                            and (self.clean_namespace(t.name), None) not in self.symbols:
                        return False
                return True
            for f in functions:
                if f[1] is None or len(item[1]) > len(f[1]):
                    continue
                contains: bool = True
                for i, t0 in enumerate(item[1]):
                    if t0 != f[1][i]:
                        contains = False
                        break
                if contains:
                    return True
            return False
        return item in self.symbols

    def __delitem__(self, key: tuple[str, Optional[tuple[TypeName, ...]]]) -> None:
        for i, sym in enumerate(self._symbols):
            if key in sym:
                del self._symbols[i][key]
                self._invalidate_symbols_view()
                break

    def __getitem__(self, items: tuple[str, Optional[tuple[TypeName, ...]]]) -> NamedSymbol:
        """
        获取一个符号（类型别名会解析为被别名的类型，见_resolve_alias）。
        item: 符号名称。
        types: 符号的参数类型列表（如果不是函数则为None）。

        结果对**源码不可见**时（见is_source_visible）报"名字未定义 + 该导入哪个
        模块"——按名查表是命令流（用户写的代码）解析类型/名字的公共入口，
        C名（含`$`）与编译器内部解析区间（见internal_resolution）除外。
        """
        return self._get_symbol(items)

    def lookup_rewritten(self, name: str, shadow_name: str) -> NamedSymbol:
        """按**前端改写出的**导入限定名查找符号，允许内层同名绑定遮蔽。

        name是改写后的限定名（如`viola.math.e`），shadow_name是用户书写的
        裸名（如`e`，见utils.name_marks）。用户显式书写的限定名走__getitem__，
        不做遮蔽：内层同名绑定不得劫持它（.ai_changes/0.1/252二.4）。

        其余处理与__getitem__一致（歧义裸名、别名解析、源码可见性）。
        """
        return self._get_symbol((name, None), shadow_name)

    def _get_symbol(self, items: tuple[str, Optional[tuple[TypeName, ...]]],
                    shadow_name: Optional[str] = None) -> NamedSymbol:
        """按名查表并按__getitem__的口径做后处理（见__getitem__/lookup_rewritten）。"""
        try:
            symbol_item: NamedSymbol = self._lookup_symbol(items, shadow_name)
        except CompilerException:
            # 裸名在符号表里完全查不到（没有内层绑定可遮蔽）：若它正是两个
            # 通配导入导出的同名符号，报"名字歧义"而不是"名字未定义"
            # （见_raise_ambiguous_bare_name）
            self._raise_ambiguous_bare_name(items[0])
            raise
        # 裸名查到了符号：只有解析到**导入来源本身**才算歧义使用；解析到
        # 形参/局部量等内层绑定时照常使用（见_raise_ambiguous_bare_name）
        self._raise_ambiguous_bare_name(items[0], symbol_item)
        result: NamedSymbol = self._resolve_alias(symbol_item)
        self._check_source_visibility(items[0], result)
        return result

    def ambiguous_bare_name_error(self, name: str) -> Optional[CompilerException]:
        """裸名有通配歧义且没有本地绑定时返回对应的编译错误（否则None）。

        供compiler_vm的"名字未定义"兜底路径使用：那里会捕获符号查找失败并
        改写为`Name ... is not defined`，需要先问一次"这是不是通配歧义"
        （见_raise_ambiguous_bare_name与.ai_changes/0.1/249二.12）。
        """
        if self._internal_resolution_depth > 0 or "$" in name or "." in name:
            return None
        # 泛型实参/数组后缀只是使用写法：用裸基名命中歧义登记（五·B3）
        name = _ambiguous_bare_base_name(name)
        sources: Optional[tuple[str, str]] = self._ambiguous_imports.get(name)
        if sources is None:
            return None
        # 内层绑定（形参/局部量）或本地声明能解析到名字：不是在使用导入符号
        if self.get_ignoring_visibility(name) is not None:
            return None
        first, second = sources
        return CompilerException(
            f"The name '{name}' is ambiguous: it is exported by both "
            f"'{first}' and '{second}' via 'from ... import *'. "
            f"Use a qualified name (module.{name}) to choose one.", self._src_info)

    def _raise_ambiguous_bare_name(self, name: str,
                                   symbol_item: Optional[NamedSymbol] = None) -> None:
        """裸名由两个通配导入导出、且解析到导入符号时报告名字歧义。

        歧义不在导入处报告（.ai_changes/0.1/249二.12）：前端对歧义裸名**不做
        限定名改写**、保持裸名，由这里按实际解析结果判定：
          - 查不到任何符号 -> 报歧义（没有内层绑定）；
          - 查到内层绑定（形参/局部量/本地声明） -> 正常使用，不报；
          - 查到的是某个歧义来源模块导出的符号 -> 报歧义。
        用户显式书写的限定名（lib1.Foo/lib2.Foo）带点，不经过本判据。
        编译器内部解析（读条目、重放登记记录等）不报告。
        """
        if self._internal_resolution_depth > 0:
            return
        if "$" in name or "." in name:
            return
        # 泛型实参/数组后缀只是使用写法：用裸基名命中歧义登记（五·B3）
        name = _ambiguous_bare_base_name(name)
        sources: Optional[tuple[str, str]] = self._ambiguous_imports.get(name)
        if sources is None:
            return
        if symbol_item is not None:
            resolved_name: str = symbol_item.name
            if not any(resolved_name == source + "." + name for source in sources):
                return
        first, second = sources
        raise CompilerException(
            f"The name '{name}' is ambiguous: it is exported by both "
            f"'{first}' and '{second}' via 'from ... import *'. "
            f"Use a qualified name (module.{name}) to choose one.", self._src_info)

    def c_macro_target(self, name: str) -> Optional[str]:
        """获取本编译单元里名为name的"源码名 -> C名"重命名宏的目标C名。

        没有这样的宏时返回None。名称由生成C的`rename_define_text`发出：
          - 导入的类与模块级常量/变量：`_import_names`的裸名键（含as别名的
            原名）；值的末段是符号自身名；
          - **导入的函数**：被导入模块的头文件对无重载序号的函数名发出裸名宏
            （`#define min viola$math$min`），重载函数同样如此（`min$_1`等
            带`$`的宏名不与源码标识符相同，不登记）。形参/局部量恰与导入函数
            同名时同样要被整体宏保护（见.ai_changes/0.1/262五·D1）；
          - 本模块自己的类与模块级变量：定义处之后在.c里发出（`#define TOTAL
            main$TOTAL`）；
          - `__global__`（模块初始化函数）。
        本模块自己书写的函数的宏名带重载序号（`compute$_0`）、类静态属性的
        宏名带点号（不发出），都不会与源码标识符相同（源码标识符不允许`$`，
        见词法），故不在表中。

        用途：函数定义（含cpart）外面按此表`#undef`这些名字，使同名形参/局部量
        不被宏改写；定义后再按目标C名恢复（见definition.SqDef的
        _macro_guarded_source与.ai_changes/0.1/253二.4）。
        """
        if self._c_macro_map is None:
            mapping: dict[str, str] = {}
            # 函数符号按（限定名, 裸源码名）索引：重载函数在符号表里按实参类型
            # 分条登记、没有`(名, None)`这一条（`viola.math.min`有10个重载），
            # 直接按`(限定名, None)`取会全部落空（探针agRt262/r04c2_sqrt）。
            # 被导入模块的头文件对**无重载序号**的self_name发出裸名宏
            # （`#define min viola$math$min`），故只登记self_name不含`$`的那些。
            function_macros: dict[str, dict[str, str]] = {}
            for (sym_name, sym_types), sym_item in self.symbols.items():
                if not isinstance(sym_item, FunctionName):
                    continue
                fn_bare: str = sym_item.self_name
                if fn_bare == "" or "$" in fn_bare or "." in fn_bare:
                    continue
                if sym_item.name == fn_bare:
                    continue
                if not isinstance(sym_name, str):
                    continue
                function_macros.setdefault(sym_name, {}).setdefault(fn_bare, sym_item.name)
            # 导入符号：按导入表给出的**限定名**取符号（不按裸名末段猜，避免
            # 同名但并未被导入的传递依赖符号被错认），宏名是用户书写的裸名/别名
            # 与被导入符号自身的名字（as别名：宏名是原名，`#define Foo ...`）
            for key, qualified in self._import_names.items():
                symbol_item = self.symbols.get((qualified, None))
                # FunctionName是GlobalVariableName的子类：**导入的函数**同样要收
                # （被导入模块的头文件对无重载序号的函数名发出`#define sqrt
                # viola$math$sqrt`）。漏掉时，形参/局部量恰与导入函数同名的函数
                # 不会被整体宏保护，而cpart块内又挂起了该宏——两侧不一致、C阶段
                # 报错（见.ai_changes/0.1/262五·D1）。
                if isinstance(symbol_item, FunctionName) or isinstance(
                        symbol_item, (ClassName, GlobalVariableName)):
                    bare: str = symbol_item.self_name
                    if bare != "" and "$" not in bare and "." not in bare:
                        mapping.setdefault(key, symbol_item.name)
                        mapping.setdefault(bare, symbol_item.name)
                # 重载函数（含`min`这类原生重载）没有`(名, None)`条目：
                # 按限定名把每个重载的裸self_name宏并进来（见function_macros）
                for fn_bare, fn_target in function_macros.get(qualified, {}).items():
                    mapping.setdefault(fn_bare, fn_target)
            own_ns: tuple[str, ...] = tuple(n.name for n in self._namespace)
            own_name: str = "$".join(own_ns)
            # 本模块自己的类/模块级变量：定义处之后在.c里发出同名宏。
            # 泛型实例类没有重命名宏（其实例头文件"无需导入守卫"，见
            # ClassDef.header），不登记：否则一个同名的局部量会让定义之后凭空
            # 多出一条宏。
            for symbol_item in self.symbols.values():
                if not isinstance(symbol_item, (ClassName, GlobalVariableName)) \
                        or isinstance(symbol_item, FunctionName):
                    continue
                if isinstance(symbol_item, ClassName) \
                        and getattr(symbol_item, "_generic_origin", None) is not None:
                    continue
                bare = symbol_item.self_name
                if "$" in bare or "." in bare:
                    continue
                symbol_ns: tuple[str, ...] = tuple(n.name for n in symbol_item.namespace)
                if symbol_ns == own_ns:
                    mapping.setdefault(bare, symbol_item.name)
            if own_name != "":
                mapping.setdefault("__global__", own_name + "$__global__")
            self._c_macro_map = mapping
        return self._c_macro_map.get(name)

    def c_macro_names(self) -> list[str]:
        """获取本编译单元里**全部**"源码名 -> C名"重命名宏的名字。

        用户答复"请不要改写cpart中的代码"（.ai_changes/0.1/262二.2）与
        "请全部挂起"（262.txt二.1，.ai_changes/0.1/263）的落点：cpart块内的C是
        用户手写的，块内按源码名写出的标识符不得被文件作用域的改名宏改写。
        CStmt._inner_text据此在块前push/undef、块后pop（见该处）。

        名单就是`c_macro_target`的映射键（只取不含`$`/`.`的合法C标识符）：
          - 导入名的裸名/别名，以及导入的类、模块级变量与函数——被导入模块的
            头文件在导入条件打开时发出这些宏（`#define exit viola$os$exit`）。
            **传递依赖**不在映射表中：它们的宏在本编译单元里没有打开，列进来
            只会在cpart里无谓地`#undef`同名的系统宏（如经由某个模块间接出现
            的`min`与<windows.h>的min宏）；
          - **本模块自己的类与模块级变量**（`#define TOTAL main$TOTAL`）。
            262.txt二.1的答复"请全部挂起"把原先保留的这一类也纳入：cpart里要
            引用本模块的C名，请写完整的、带`$`的名字（`main$TOTAL`）；
          - `__global__`（模块初始化函数）。
        本模块自己的函数在生成C里的宏名带重载序号（`f$_0`），不是源码标识符
        （源码标识符不允许`$`），故不在表中、也无须挂起。
        """
        if self._c_macro_names_cache is not None:
            return self._c_macro_names_cache
        # 先按名取一次，确保映射表已建立
        self.c_macro_target("")

        def valid(name: str) -> bool:
            return (name != "" and _is_c_identifier_start(name[0])
                    and all(_is_c_identifier_start(c) or c.isdigit() for c in name[1:]))

        result: set[str] = set()
        for name in (self._c_macro_map or {}).keys():
            if valid(name):
                result.add(name)
        self._c_macro_names_cache = sorted(result)
        return self._c_macro_names_cache

    def has_instance_property_name(self, name: str) -> bool:
        """判断本符号表里是否有类的**实例成员**叫name（含导入类/泛型实例）。

        用途：函数定义外的宏保护（见definition.SqDef._macro_protected_names）
        不能`#undef`这样的名字——生成C里该成员的**结构体定义**与**访问点**
        必须处于同一宏状态：若结构体定义处导入名宏把成员`Foo`改写为
        `helper$Foo`，函数里`_this->Foo`在被`#undef Foo`的函数中不展开，
        于是与结构体成员名不一致（C报`no member named 'Foo' in 'struct ...'`；
        探针agExpl253A/c02_field_same_name、c02b_ctor_param_field、c06_const_field）。
        跳过保护退回改动前的口径（宏在函数内一致展开），代价是该函数里同名
        形参/局部量回到"被宏改写"的旧行为——仅在这个少见的复合形状下。

        静态属性（C名带类前缀）与`$`开头的内置属性不在其中。

        **只在字段C名保持源码名时**才登记（.ai_changes/0.1/253二.1的答复(a)）：
        编译器生成布局的类，其字段C名已改为`<源码名>$f`，导入名映射宏（宏名
        不含`$`）改写到它；结构体定义与访问点都写`Foo$f`，与宏状态无关，
        不再需要跳过保护。仍保持原名的只有运行库手写布局的字段（如Exception的
        message、Stat的st_size），它们依旧需要这条豁免。
        """
        if self._instance_property_names is None:
            names: set[str] = set()
            for symbol_item in self.symbols.values():
                if not isinstance(symbol_item, ClassName):
                    continue
                try:
                    properties = symbol_item.properties
                except Exception:
                    # 未展开的泛型实例壳没有成员表（见is_unexpanded_shell）
                    continue
                for prop in properties.values():
                    if getattr(prop, "is_static", False):
                        continue
                    if not getattr(prop, "_c_name_fixed", False):
                        continue
                    names.add(prop.self_name)
            self._instance_property_names = names
        return name in self._instance_property_names

    def c_part_field_mapping(self) -> dict[str, str]:
        """获取cpart块里"字段源码名 -> 字段C名"的宏映射（.ai_changes/0.1/253二.1）。

        实例字段的C名在编译器生成布局的类上带`$f`后缀（见
        PropertyVariableName.c_self_name），而cpart块是用户手写的C、按源码名写
        `_this->Foo`。这里给出需要映射的那些名字，由CStmt在块内发出
        `#define Foo Foo$f`、块末`#undef`（见CStmt.c_part_name_mapping）。

        只登记"源码名与C名不同"的实例字段：运行库手写布局的字段（Exception的
        message、Stat的st_size等）保持原名，无需（也不能）映射；`$`开头的内部
        字段不可能由源码书写。同名以内层局部量优先（调用方用setdefault合并），
        不同类的同名字段因`$f`后缀由源码名确定性生成而映射到同一个C名。
        """
        if self._c_part_field_map is None:
            mapping: dict[str, str] = {}
            for symbol_item in self.symbols.values():
                if not isinstance(symbol_item, ClassName):
                    continue
                try:
                    properties = symbol_item.properties
                except Exception:
                    # 未展开的泛型实例壳没有成员表（见is_unexpanded_shell）
                    continue
                for prop in properties.values():
                    if getattr(prop, "is_static", False):
                        continue
                    source_name: str = prop.self_name
                    if source_name.startswith("$") or not source_name.isidentifier():
                        continue
                    # 用户在cpart里书写的名字与局部量同一规则：撞C关键字的写
                    # `名$c`（`#define double ...`不是合法的预处理）
                    macro_name: str = mangle_c_keyword(source_name)
                    c_name: str = prop.c_self_name
                    if c_name == macro_name:
                        continue
                    mapping.setdefault(macro_name, c_name)
            self._c_part_field_map = mapping
        return self._c_part_field_map

    def get_ignoring_visibility(self, name: str,
                                types: Optional[tuple[TypeName, ...]] = None,
                                shadow_name: Optional[str] = None) -> Optional[NamedSymbol]:
        """按名查找但不做源码可见性过滤，查不到时返回None（见__getitem__）。

        供调用方自行判定可见性（如compiler_vm要区分"名字不存在"与"名字存在但
        对源码不可见"并给出不同报错）与编译器内部解析使用。shadow_name的
        含义见_lookup_symbol（前端改写名）。
        """
        try:
            return self._resolve_alias(self._lookup_symbol((name, types), shadow_name))
        except CompilerException:
            return None

    def _check_source_visibility(self, queried_name: str, symbol_item: NamedSymbol) -> None:
        """按名查表后的源码可见性检查（见__getitem__与.ai_changes/0.1/230二.3）。

        :param queried_name: 查询用的名字（源码形式或内部C名）。
        :param symbol_item: 查到的符号。
        """
        if "$" in queried_name:
            # C名（编译器生成的写法）：调用方是编译器自己，不是用户书写的名字
            return
        if self.is_source_visible(symbol_item):
            return
        # 类型名与值名分别用"Type/Name ... not found"（与表内原有的两条报错同形）
        kind: str = "Type" if isinstance(symbol_item, TypeName) else "Name"
        raise CompilerException(
            f"{kind} {queried_name} not found: {self.invisible_name_hint(symbol_item)}.",
            self._src_info)

    def _shadowing_binding(self, item: str, shadow_name: str) -> Optional[NamedSymbol]:
        """获取遮蔽"前端改写出的限定名"的内层作用域绑定。

        item: 前端改写后的限定名（如viola.math.e，见.ai_changes/0.1/204五）。
        shadow_name: 用户书写的裸名（如`e`）。遮蔽判定用它而不是item的末段：
        改写结果未必以用户写的名字结尾（`from X import y as z;`的改写结果
        末段是y，用户写的是z）。
        return: 遮蔽该名称的内层绑定，没有时返回None。

        `from ... import *` / `from ... import` 引入的符号由前端在表达式解析时
        改写为限定名（如`e`改写为`viola.math.e`，见global_parser._get_import_prefix），
        而前端并不跟踪局部变量，改写时无从得知该名字是否已被内层作用域重新
        绑定（实测catch变量`e`被math模块导出的自然常数`e`顶掉，catch体内
        `e.what()`报出与真实原因无关的"Variable to get attribute is not a class
        type"）。故"内层绑定优先于导入的符号"须在符号表查找时补上：内层绑定
        （catch变量、局部变量、形参、for变量、泛型参数等）所在的作用域比限定名
        自身更深时由内层绑定胜出；作用域退出后绑定随之弹出，遮蔽自然恢复。

        只有**前端改写出的**名字才做本检查（lookup_rewritten）：用户显式书写的
        限定名（`helper.Foo`、`viola.math.e`）不被内层同名绑定劫持
        （.ai_changes/0.1/252二.4，探针agExpl251B/g05b/g10/g11）。
        """
        if shadow_name == item or shadow_name == "":
            return None
        bare: str = shadow_name
        # 限定名自身所在的作用域与内层绑定的作用域：以更深的一层为准
        outer: int = -1
        inner: int = -1
        for i, scope in enumerate(self._symbols):
            if (item, None) in scope:
                outer = i
            binding = scope.get((bare, None))
            if isinstance(binding, (VariableName, GenericArgument)):
                inner = i
        if inner > outer:
            return self._symbols[inner][bare, None]
        return None

    def _binding_scope_index(self, key: tuple[str, Optional[tuple[TypeName, ...]]]) -> int:
        """获取键所在的最深作用域下标；不在任何作用域时返回-1。

        用于"源码名绑定 vs 改名后的C名绑定"的遮蔽判定（见_lookup_symbol与
        __contains__）：作用域自后向前查，返回的下标越大表示绑定越内层，
        与_SymbolsView的"内层优先"合并语义一致。
        """
        for i in range(len(self._symbols) - 1, -1, -1):
            if key in self._symbols[i]:
                return i
        return -1

    def _lookup_symbol(self, items: tuple[str, Optional[tuple[TypeName, ...]]],
                       shadow_name: Optional[str] = None) -> NamedSymbol:
        """
        按名称查找一个符号（不解析类型别名）。
        item: 符号名称。
        types: 符号的参数类型列表（如果不是函数则为None）。
        shadow_name: 前端改写名对应的用户裸名（见lookup_rewritten）；给出时
            才允许内层绑定遮蔽限定名（见_shadowing_binding）。
        """
        item: str = items[0]
        types: Optional[tuple[TypeName, ...]] = items[1]
        orig_item: str = item
        item = self.clean_namespace(item)
        mangled: str = mangle_bare_c_name(item)
        if mangled != item:
            # 用户写的名字是C关键字（如形参`float`、局部变量`long`）、生成的C按裸名
            # 调用的库函数名（`free`/`pow`等）或隐式形参名（`listener`），见
            # mangle_bare_c_name。这类符号在C侧已改名，而登记侧有两处口径：
            #   - 形参/返回值槽位/default存储由definition以**C名**登记
            #     （`listener$c`）；
            #   - 语句里的局部变量由statement以**源码名**登记（`listener`），
            #     变量对象的C名才是`listener$c`（见DeclStmt的登记处）。
            # 原先只要C名键在任意作用域命中就取它，于是内层的源码名绑定会被
            # **外层**同C名绑定顶掉：`sq kw(int32 listener = 3)`的default存储
            # 登记为`listener$c`（根作用域），另一函数的局部`int32 listener`
            # 登记为`listener`（内层），查找局部时前者先命中，报"declared in
            # module main.kw$_0"（`free`同样中招，见.ai_changes/0.1/260五·A2）。
            # 按作用域深度取更深的那个：C名绑定严格更深（或同层）才取C名，
            # 源码名绑定更深时保持源码名。作用域深度用来比较合并视图的遮蔽关系
            # （见_SymbolsView的"内层优先"），与_merged_symbols的合并顺序一致。
            mangled_depth: int = self._binding_scope_index((mangled, types))
            if mangled_depth >= 0:
                raw_depth: int = self._binding_scope_index((item, types))
                take_mangled: bool = mangled_depth > raw_depth
                if mangled_depth == raw_depth:
                    # 同层：优先**源码可见**的绑定。`default`形参的存储是根作用域
                    # 里的内部全局量（`main.kw$_0.$default$listener$c`），与
                    # 用户写的模块级变量`listener`同层；若无条件取C名，函数体里
                    # 读模块级变量会命中那个不可见的内部存储，报"declared in
                    # module main.kw$_0"（.ai_changes/0.1/260五·A2的续例）。
                    binding: Optional[NamedSymbol] = self._symbols[mangled_depth].get((mangled, types))
                    take_mangled = binding is not None and self.is_source_visible(binding)
                if take_mangled:
                    # 判据必须与definition/symbol两处**登记侧**的改名函数一致：
                    # 原先这里只认C关键字，`free`形参登记成`free$c`而查找用
                    # `free`，合法程序因此报`Name free is not defined.`（见
                    # .ai_changes/0.1/224五的agHunt224实证）
                    item = mangled
        if (item, types) not in self.symbols and (orig_item, types) in self.symbols:
            # 命名空间清理后的名称未命中，但原始限定名存在（import导入的
            # viola.*等内置命名空间模块的符号以限定名注册）
            item = orig_item
        if "." in item and types is not None:
            names = item.rsplit(".", 1)
            attr_name = names[1]
            cls_name = names[0]
            arg_type_names: list[str] = [SymbolTable._type_lookup_name(t) for t in types]
            try:
                result = self.find_methods(cls_name, attr_name, [cls_name] + arg_type_names, {},
                                           has_receiver=True)
            except CompilerException:
                # 类型名是编译器生成的内部写法时（如元组的viola$collections$Tuple$
                # ...按名查符号表会失败并报出含内部名称的"Type ... not found"），
                # 改用类型对象再查一次：调用点本就持有它们（见.ai_changes/0.1/203二.5）
                cls_type = self[cls_name, None]
                if not isinstance(cls_type, TypeName):
                    raise
                result = self.find_methods(cls_name, attr_name, [cls_name] + arg_type_names, {},
                                           [cls_type] + list(types), has_receiver=True)
            if len(result) == 1:
                return result[0]
            elif len(result) > 1:
                # 重载方法优先按参数个数精确匹配（如rsplit(string)与rsplit(string, uint64)），
                # 再按形参类型精确匹配（见.ai_changes/0.1/204五）。精确匹配比较的是
                # 请求types（**不含接收者**，接收者只在上面的查找里补上），故
                # has_receiver=False（见_exact_args_match与.ai_changes/0.1/238五）
                result = SymbolTable._prefer_exact_arity(result, types)
                if len(result) == 1:
                    return result[0]
                result = SymbolTable._prefer_exact_types(result, types, has_receiver=False)
                if len(result) == 1:
                    return result[0]
                # 子类重写的方法优先于继承的抽象方法；自身定义的方法优先于继承的方法
                concrete = list(filter(lambda m: not m.is_abstract, result))
                if len(concrete) == 1:
                    return concrete[0]
                if len(concrete) > 1:
                    own = list(filter(lambda m: m.cls.name == self[cls_name, None].name, concrete))
                    if len(own) == 1:
                        return own[0]
                # 本类自己声明的方法优先于继承或从接口并入的**抽象**副本（见开发
                # 疑问记录261五·D5）：抽象类对接口方法的再声明（`abstract fn
                # area()`）与接口副本同名同参数，按名查找方法声明时两者都命中
                own_any = list(filter(lambda m: m.cls.name == self[cls_name, None].name, result))
                if len(own_any) == 1:
                    return own_any[0]
                raise CompilerException(
                    SymbolTable._ambiguous_method_message(
                        cls_name, attr_name, types, result, self, self[cls_name, None]),
                    self._src_info)
            # 不含接收者的查找：构造函数在类的方法表中不带接收者（见
            # ClassName.add_method的形参表），按（类名, 构造）查找声明时
            # 多出的接收者会使它匹配不上（见.ai_changes/0.1/204五）
            second_args: list[str] = [SymbolTable._type_lookup_name(t) for t in types]
            try:
                result = self.find_methods(cls_name, attr_name, second_args, {},
                                           has_receiver=False)
            except CompilerException:
                # 上一段的try只是"按含接收者的形参表"查找时失败或未命中，此处的
                # 按名查找同样可能因类型名是编译器生成的内部写法而失败（如元组的
                # 形参：构造函数形参为元组时，构造函数的声明查找一律失败并报出
                # "Type Tuple.viola.lang.int32.viola.lang.int32 not found"，
                # 见.ai_changes/0.1/204五）。改用类型对象再查一次（与上文同理）
                cls_type = self[cls_name, None]
                if not isinstance(cls_type, TypeName):
                    raise
                result = self.find_methods(cls_name, attr_name, second_args, {}, list(types),
                                           has_receiver=False)
            if len(result) == 1:
                return result[0]
            elif len(result) > 1:
                # 重载方法优先按参数个数精确匹配，再按形参类型精确匹配
                result = SymbolTable._prefer_exact_arity(result, types)
                if len(result) == 1:
                    return result[0]
                result = SymbolTable._prefer_exact_types(result, types, has_receiver=False)
                if len(result) == 1:
                    return result[0]
                concrete = list(filter(lambda m: not m.is_abstract, result))
                if len(concrete) == 1:
                    return concrete[0]
                if len(concrete) > 1:
                    own = list(filter(lambda m: m.cls.name == self[cls_name, None].name, concrete))
                    if len(own) == 1:
                        return own[0]
                raise CompilerException(
                    SymbolTable._ambiguous_method_message(
                        cls_name, attr_name, types, result, self, self[cls_name, None]),
                    self._src_info)
        if types is None and "." in item and shadow_name is not None:
            # 内层作用域的绑定（catch变量、局部变量、形参、for变量、泛型参数等）
            # 遮蔽被导入的同名符号（见_shadowing_binding）。只对前端改写出的
            # 名字生效：显式限定名不被劫持（.ai_changes/0.1/252二.4）
            shadowed: Optional[NamedSymbol] = self._shadowing_binding(item, shadow_name)
            if shadowed is not None:
                return shadowed
        # item = item.replace(".", "$")
        if (item, types) not in self.symbols:
            if types is None and (item, None) in self.symbols:
                return self.symbols[item, None]
            if types is None:
                functions = [v for k, v in self.symbols.items() if k[0] == item]
                if len(functions) == 1:
                    return functions[0]
                # 未限定的函数名：import引入的模块成员按限定名注册（如shapes.Pair2），
                # 裸名在此一个键都匹配不上（前端只为from...import改写名字）。与
                # "未限定的类名"（见__real_type_getter）同理，按末段唯一匹配补上：
                # 只有唯一命中才采用，同名函数来自多个模块时仍按未解析处理（交由
                # 报错或重载解析，不静默选一个）。函数值/闭包的类型在符号表中没有
                # 条目，故此处只认具名函数。见.ai_changes/0.1/204五
                suffix_functions: dict[int, FunctionName] = {
                    id(value): value for key, value in self.symbols.items()
                    if isinstance(value, FunctionName) and key[0].rsplit(".", 1)[-1] == item
                }
                if len(suffix_functions) == 1:
                    return next(iter(suffix_functions.values()))
                item2 = item.replace(".", "$")
                if "$$array" in item2:
                    # 数组类型C名（如viola$lang$int$$array）：按元素类型重建。
                    # 元素名优先按限定名解析（如viola.os.Stat），
                    # 失败时按末段裸名解析（如内置类型int）
                    element_name = item2.split("$$array", 1)[0]
                    if element_name != "":
                        try:
                            element = self[self.clean_namespace(element_name.replace("$", ".")), None]
                        except CompilerException:
                            element = self[element_name.split("$")[-1], None]
                        return ArrayTypeName(self._src_info, element)
                if (item2, None) in self.symbols:
                    return self.symbols[item2, None]
                if item2.startswith("viola$lang$Pointer$") or item2.startswith("Pointer$"):
                    # 指针类型：按指向的元素类型重建
                    element_name = item2.split("Pointer$", 1)[1]
                    element = self[element_name, None]
                    if isinstance(element, TypeName):
                        return PointerTypeName(self._src_info, element)
                result = self._type_name_parser.parse(self._src_info, item2)
                if result is not None and isinstance(result, ClassName) and (result.self_name,
                                                                             None) not in self.symbols:
                    self.add_to_root(result, result.self_name, None)
                if result is None:
                    # 编译器生成的复合类型（元组等）的C名也会走到这里：按名解析这类
                    # 类型必然落空（见_registered_composite_type），先从注册表里查回
                    # 类型对象，避免把内部C名当作"类型名"报给用户（见.ai_changes/0.1/218二.2）
                    registered: Optional[TypeName] = self._registered_composite_type(item)
                    if registered is not None:
                        return registered
                    # 名字存在但对源码不可见（别模块的传递依赖、或未显式导入的
                    # 异常族类名，见is_source_visible）：补一句"它来自哪个模块、
                    # 该导入什么"（见invisible_name_hint）
                    invisible: Optional[NamedSymbol] = self.take_invisible_type_hit()
                    if invisible is not None:
                        raise CompilerException(
                            f"Type {item} not found: {self.invisible_name_hint(invisible)}.",
                            self._src_info)
                    raise CompilerException(
                        f"Type {item} not found{c_part_call_hint(item, self._src_info.path)}",
                        self._src_info)
                return result
            raise CompilerException(f"Symbol {item} not found{c_part_call_hint(item, self._src_info.path)}",
                                    self._src_info)
        return self.symbols[item, types]

    def __init__(self, src_path: str = "", workspace: str = "") -> None:
        """
        创建全局符号表。
        path: 源代码路径。
        workspace: 根目录。
        """
        self._symbols: list[dict[tuple[str, Optional[tuple[TypeName, ...]]], NamedSymbol]] = [{}]
        # symbols属性的视图（见_SymbolsView与.ai_changes/0.1/225二.2(a)）：每张表只建一次
        self._symbols_view: _SymbolsView = _SymbolsView(self)
        # _SymbolsView做整表操作（keys/values/items等）时的合并结果缓存：
        # 任一写点调用_invalidate_symbols_view即置空（无写点时null值恒有效）
        self._merged_symbols_cache: \
            Optional[dict[tuple[str, Optional[tuple[TypeName, ...]]], NamedSymbol]] = None
        self._func_overload_times: dict[str, int] = {}
        # 原生绑定类：wrapper类声明绑定到编译器内置类（实现由运行库提供，不生成C代码）
        self._native_class_names: set[str] = set()
        # 类型别名条目（别名键 -> 别名对象）：别名在_symbols中另有独立条目，
        # 这里另行保留，供调试时查询"别名指向哪个类型"（见type_aliases）
        self._type_aliases: dict[str, TypeAliasName] = {}
        # 本模块定义的、待解析校验的别名（见read_from与_read_type_alias_decl）
        self._pending_aliases: list[TypeAliasName] = []
        # 预扫描趟提前登记的本模块/导入模块类（条目类名 -> 类对象，见
        # _pre_register_class_items）：正式趟读到该条目时取出并复用同一个对象
        self._pre_registered_classes: dict[str, ClassName] = {}
        # 预扫描趟提前登记的枚举（枚举名书写形式 -> 枚举对象，见
        # _pre_register_class_items与.ai_changes/0.1/253二.2）：类声明的"具体类型
        # 实参"判据要求与声明位置无关——`class G::<Color>; enum Color {...}`
        # 原先因枚举到正式趟才登记而被当作新类型参数接受，而同样后置的类被
        # 预扫描登记、会被拒绝（探针p20/p21）
        self._pre_registered_enums: dict[str, EnumName] = {}
        self._current_cls: Optional[ClassName] = None
        # 被本编译单元赋值/读取过的模块级变量（按限定后的C名称记录）。
        # 模块级变量的存储由定义它的模块提供：无初值且本模块既未赋值也未读取时，
        # 它只是"声明"（存储由运行库的C实现等其他翻译单元提供，如viola.os的
        # STDIN_FILENO与O_*常量），文件作用域上生成extern声明而非定义，从而
        # 无需依赖C的共同符号合并（见.ai_changes/0.1/168）。
        # 键为变量的限定C名称（含模块前缀），故跨模块也不会混淆。
        self._assigned_globals: set[str] = set()
        self._read_globals: set[str] = set()
        # "模块级变量先用后声明"检查（见check_module_global_order与.ai_changes/0.1/219二.1）：
        # 声明一个模块级变量、和在模块初始化期读取一个模块级变量，各占一个"求值事件"，
        # 事件序号按编译（即源码）顺序递增。见note_module_global_decl/note_module_global_read。
        self._module_event: int = 0
        # 模块级变量的C名 -> 其声明所在的事件序号
        self._module_global_decl_events: dict[str, int] = {}
        # 模块初始化期读取模块级变量的事件：(变量C名, 源码名, 事件序号, 读取处)
        self._module_global_reads: list[tuple[str, str, int, SourceInfo]] = []
        # 当前是否正在构建"模块初始化期求值"的表达式（模块级语句自身的表达式，
        # 或类静态属性的初值表达式）：由compiler_vm按命令栈上的最内层定义项置位
        # （见CompilerVM.__make_variable_ref_with_module_init_check）。
        # 函数体/闭包体/泛型模板体/形参默认值/枚举成员初值在模块初始化期之外求值，
        # 或按"函数体"处理，故那里的读取不登记。
        self._is_module_init_read: bool = False
        # 被闭包捕获的变量名（见mark_captured）：不参与常量折叠
        self._captured_variables: set[str] = set()
        # 报错用的路径须保留.vla后缀：SourceInfo沿用去后缀的路径时，报错里的文件名
        # 缺后缀（如"...\main"），凡按该路径回读源码的功能（如fn丢弃语句的汇总、
        # 显示语句原文）也都取不到内容（见.ai_changes/0.1/207五.8）。命名空间仍按去
        # 后缀的路径推导（模块a/main.vla的命名空间是a.main）
        src_info_path: str = src_path
        if not src_path == "" and not workspace == "":
            # 元数据中的路径为缓存路径（含__viola_cache__与..段），
            # 还原为真实的源文件路径
            src_path = os.path.normpath(src_path)
            workspace = os.path.normpath(workspace)
            src_info_path = src_path
            src_path = os.path.splitext(src_path)[0]
            rel: str = os.path.relpath(src_path, workspace)
            if rel.startswith(".."):
                # 模块位于工作区之外（如运行库viola_libs）：相对VIOLA_HOME计算命名空间
                if "VIOLA_HOME" in os.environ:
                    for lib_root in os.environ["VIOLA_HOME"].split(";" if os.name == "nt" else ":"):
                        lib_root = lib_root.strip()
                        if lib_root == "":
                            continue
                        try:
                            rel_in_lib: str = os.path.relpath(src_path, lib_root)
                        except ValueError:
                            continue
                        if not rel_in_lib.startswith(".."):
                            rel = rel_in_lib
                            break
            if rel == "":
                # 元数据还原后无法推导：尝试相对VIOLA_HOME
                if "VIOLA_HOME" in os.environ:
                    for lib_root in os.environ["VIOLA_HOME"].split(";" if os.name == "nt" else ":"):
                        lib_root = lib_root.strip()
                        if lib_root == "":
                            continue
                        try:
                            rel_in_lib: str = os.path.relpath(src_path, lib_root)
                        except ValueError:
                            continue
                        if not rel_in_lib.startswith(".."):
                            rel = rel_in_lib
                            break
            dir_list: list[str] = rel.replace("-", "_").split(os.sep)
        else:
            dir_list = []
        self._namespace: list[NamespaceName] = list(map(lambda x: NamespaceName(x), dir_list))
        self._namespace_name: str = ".".join(map(lambda x: x.name, self._namespace))
        self._counter: int = 0
        # 调试标记的计数器单独计数（编号按符号表，即按模块，使生成产物与
        # 编译线程的调度无关，见.ai_changes/0.1/117）；表序号用于让不同符号表
        # 生成的占位名互不相同，写出时再按编译单元统一重编号（见.ai_changes/0.1/123）
        self._mark_counter: int = 0
        self._mark_table_index: int = _next_mark_table_index()
        self._class_info_list_name: str = "$".join(map(lambda x: x.name, self._namespace)) + "$classInfoList"
        self._src_info: SourceInfo = SourceInfo(src_info_path)
        self._generic_table: GenericTable = GenericTable(self._src_info, self._namespace)
        # 回填所属符号表：实例随创建登记到它（见GenericTable.add_cls_instance）
        self._generic_table._symbol_table = self
        self._namespace_without_import: tuple[str, ...] = \
            tuple([*map(lambda x: ".".join(y.name for y in x) + ".", SymbolTable._NAMESPACES_WITHOUT_IMPORT),
                   self._namespace_name + "."])
        # 类型实参中的类所属的**外部**模块的命名空间（见_record_instance_type_arg_module）：
        # 实例的代码在本模块生成，其中对该类的成员访问需要它的完整定义，而完整定义
        # （结构体定义与其方法声明）只在它自己模块的头文件里；本模块与那个模块之间
        # 没有import关系（循环import是编译错误，见manual"模块"），故写出.c时按命名
        # 空间补上#include（见project.SourceFile.write）
        self._instance_type_arg_module_ns: set[tuple[str, ...]] = set()
        # 源码可见性（见is_source_visible与.ai_changes/0.1/230二.3）：
        # 本模块**直接导入**过的模块命名空间（点分形式）——含编译器注入的隐式
        # 导入。传递依赖（被导入模块自己导入的模块）不在此列，它们的名字
        # 对源码隐藏（见mark_source_imported_namespace）
        self._visible_imported_namespaces: set[str] = set()
        # 通配导入歧义（裸名 -> (来源1, 来源2)，来源已解码为点分命名空间）：
        # 见_read_ambiguous_imports与_raise_ambiguous_bare_name。歧义只在
        # **名字解析**时报告，且内层绑定（形参/局部量/本地声明）优先。
        self._ambiguous_imports: dict[str, tuple[str, str]] = {}
        # 导入表的"裸名/别名 -> 限定名"映射（见_read_import_names）：
        # __real_type_getter用于解析as别名与被导入枚举这类不经前端类型改写的
        # 声明位置名字（.ai_changes/0.1/253二.5）
        self._import_names: dict[str, str] = {}
        # 本编译单元里"源码名 -> C名"重命名宏的映射（惰性建立，见c_macro_target）：
        # 导入类和模块级常量/变量、本模块自己的类与模块级变量都会在头文件或.c里
        # 发出`#define Foo helper$Foo`，函数定义里的同名形参/局部量会被改写
        # （.ai_changes/0.1/253二.4）。值为宏的目标C名；缓存为None表示尚未建立。
        self._c_macro_map: Optional[dict[str, str]] = None
        # cpart块挂起用的"导入名 -> C名"宏名表（惰性建立，见c_macro_names）：
        # 渲染期每个cpart块都要取一次，按符号表整表扫描会很贵（块数×符号数）
        self._c_macro_names_cache: Optional[list[str]] = None
        # 本符号表里类的实例成员名集合（惰性建立，见has_instance_property_name）：
        # 宏保护遇到这些名字时跳过（结构体定义与访问点必须同一宏状态）
        self._instance_property_names: Optional[set[str]] = None
        # cpart块的"字段源码名 -> 字段C名"映射（惰性建立，见c_part_field_mapping）
        self._c_part_field_map: Optional[dict[str, str]] = None
        # 本模块**源码显式**导入过的模块命名空间：内置异常族类名的保留判据
        # （隐式导入不在此列，见is_reserved_builtin_exception）
        self._source_imported_namespaces: set[str] = set()
        # `from 模块 import 名字`里显式写出的名字 -> 模块路径（见
        # note_from_import_name/from_import_name_hint）：名字用点报"未定义"时
        # 据此给出"该模块没有这个符号"的定向报错（见.ai_changes/0.1/247五·D12）
        self._from_import_name_modules: dict[str, str] = {}
        # 编译器内置绑定（_init_builtin_types登记）的符号id：这些名字由语言
        # 基础设施提供，不受"未导入即隐藏"的约束；异常族例外（见is_source_visible）
        self._builtin_symbol_ids: set[int] = set()
        # >0表示正在做编译器内部的名称解析（读符号表条目、重放登记记录等）：
        # 那份代码不是用户写的，不做源码可见性过滤
        self._internal_resolution_depth: int = 0
        # 最近一次类型名查找因"对源码不可见"而未解析时命中的符号（见
        # __real_type_getter）：报错文本据此补一句"它来自哪个模块"，
        # 取用后由调用方清除（invisible_type_hit）
        self._invisible_type_hit: Optional[NamedSymbol] = None
        # 本模块自己的声明**顶掉**了编译器内置的异常族类名
        # （键 -> (被顶掉的符号, 声明处, 声明的种类名)）：延迟到"本模块显式导入
        # viola.lang.exception"的那一刻再报重名错（导入语句必在声明之前，见
        # mark_source_imported_namespace）。种类名用于报错文本（class/enum/
        # using/fn/变量声明共用这一套判据，见.ai_changes/0.1/231二.3）
        self._shadowed_exception_names: dict[str, tuple[NamedSymbol, SourceInfo, str]] = {}
        # 本模块自己的**声明**引用了内置异常族类名（符号id -> (源码名, 声明处)）：
        # 异常族类名须显式导入viola.lang.exception才可用（见is_source_visible与
        # .ai_changes/0.1/231二.1），而读条目发生在命令流之前——此刻还不知道本模块
        # 是否显式导入过它。故声明期的引用先记账，命令流执行完毕时统一判定
        # （见check_exception_name_imports）：显式导入过即清账，否则报"未导入"
        self._pending_exception_name_uses: dict[int, tuple[str, SourceInfo]] = {}
        # >0表示正在做"按名查表但不算源码引用"的区间（见compiler_name_probe）：
        # 声明重名探测、读条目时解析条目自己的主体都在此区间内
        self._compiler_name_probe_depth: int = 0
        # 正在读的条目是否是本模块自己的声明（见read_from与_item_is_foreign）
        self._reading_own_entry: bool = False
        self._init_builtin_types()

        def __real_type_getter(name: str) -> Optional[TypeName]:
            name = name.strip()
            # 上次查找的"不可见命中"不带到本次：本次若失败，报错文本据此补提示
            # （见_lookup_symbol的失败分支与invisible_name_hint）
            self._invisible_type_hit = None
            if (name, None) in self.symbols:
                # 类型别名同样在符号表中，解析为被别名的类型（见.ai_changes/0.1/157）
                resolved = self._resolve_alias(self.symbols[name, None])
                if isinstance(resolved, TypeName) and self.is_source_visible(self.symbols[name, None]):
                    return resolved
                if isinstance(resolved, TypeName):
                    # 名字存在但对源码不可见（传递依赖/未导入模块的类型）：不解析。
                    # 记下命中的符号，供用户可见的报错补一句"来自哪个模块"
                    # （见_source_invisible_type_hint）
                    self._invisible_type_hit = self.symbols[name, None]
                    return None
            cleaned_name: str = self.clean_namespace(name)
            if (cleaned_name, None) in self.symbols:
                resolved = self._resolve_alias(self.symbols[cleaned_name, None])
                if isinstance(resolved, TypeName) and self.is_source_visible(self.symbols[cleaned_name, None]):
                    return resolved
                if isinstance(resolved, TypeName):
                    self._invisible_type_hit = self.symbols[cleaned_name, None]
                    return None
            # from...import的as别名（`from helper import Foo as Bar;`）与被导入
            # 枚举：前端在导入表里登记"别名/裸名 -> 限定名"，但声明位置的泛型
            # 参数表不经类型改写，按裸名唯一匹配（下一步）只认符号自身的
            # self_name，解析不到它们（.ai_changes/0.1/253二.5）。先按导入表给出的
            # 限定名查一次：只接受源码可见的类型名（导入表只含本模块直接导入）。
            qualified_name: Optional[str] = self._import_names.get(name)
            if qualified_name is not None and qualified_name != name \
                    and name not in self._ambiguous_imports:
                # 歧义裸名（两个通配导入导出同名符号）不在此解析：保留给
                # _lookup_symbol失败路径的_raise_ambiguous_bare_name报出
                # （导入表只记先导入者，静默取它会吞掉歧义诊断，见
                # negative_tests/neg_wildcard_import_ambiguous）
                imported = self.symbols.get((qualified_name, None))
                if isinstance(imported, NamedSymbol):
                    resolved_imported: NamedSymbol = self._resolve_alias(imported)
                    if isinstance(resolved_imported, TypeName) and self.is_source_visible(imported):
                        return resolved_imported
            # 未限定的类名（如导入后使用的Array）：按自身名唯一匹配已注册的类。
            # 导入的符号按限定名注册（如viola.util.array.Array），仅当匹配唯一时
            # 才解析，避免歧义（见.ai_changes/0.1/102）。匹配限定在"源码可见"的
            # 条目上（见is_source_visible）：别的模块的传递依赖不参与裸名解析。
            # 枚举与类同样是类型名（`class G::<Color>`的具体枚举实参同样要拒绝，
            # 见.ai_changes/0.1/253二.5）
            matches: list[NamedSymbol] = [v for v in self.symbols.values()
                                          if isinstance(v, (ClassName, EnumName, TypeAliasName))
                                          and v.self_name == name
                                          and self.is_source_visible(v)]
            resolved_matches: list[TypeName] = []
            for match in matches:
                resolved_match: NamedSymbol = self._resolve_alias(match)
                if isinstance(resolved_match, TypeName):
                    resolved_matches.append(resolved_match)
            if len(resolved_matches) == 1:
                return resolved_matches[0]
            return None

        self._type_name_parser: _TypeNameParser = _TypeNameParser(
            __real_type_getter, self._generic_table, self.get_generic_cls_instance)

    def _init_builtin_types(self) -> None:
        """登记编译器内置类型绑定，并记录这些绑定的符号id（见is_source_visible）。

        记录放在注册之后：本方法在__init__里、任何别的条目登记之前调用，
        故此刻_symbols[0]里的全部条目正是内置绑定。
        """
        self._register_builtin_types()
        for key, symbol in self._symbols[0].items():
            if key[1] is None:
                self._builtin_symbol_ids.add(id(symbol))

    def note_from_import_name(self, module_path: str, name: str) -> None:
        """登记`from 模块 import 名字`里显式写出的名字（见from_import_name_hint）。

        只记源码显式导入、非通配的名字（通配与非显式导入不登记）。同名只保留
        第一次的来源：同一名字从两个模块各导入一次本就应当报重复声明，用点报错
        时给出先登记的那个模块即可。
        """
        if name not in self._from_import_name_modules:
            self._from_import_name_modules[name] = module_path

    def from_import_name_hint(self, name: str) -> Optional[str]:
        """获取"这个名字来自哪条 from ... import"的模块路径（没有时None）。

        供表达式位置"Name X is not defined"的报错补一句"该模块没有这个符号"
        （见.ai_changes/0.1/247五·D12：from-import 的未知名字此前在 import 行被
        静默接受，直到使用点才报一条看不出与导入有关的"Name ... is not defined"）。
        """
        return self._from_import_name_modules.get(name)

    def mark_source_imported_namespace(self, namespace: str, implicit: bool = False) -> None:
        """登记"本模块导入了一个模块的命名空间"（见is_source_visible）。

        登记的是**直接导入**（import/from...import，含编译器注入的隐式导入，
        见frontend/global_parser.IMPLICIT_IMPORT_MODULES）：它的名字对源码可见。
        被导入模块**自己**导入的模块（传递依赖）不在这里登记——那些名字只是
        随符号表复制进来的，用户没有要求看见它们（见.ai_changes/0.1/230二.3：
        模块导入a、a调用b时，b不应对本模块可见）。

        显式导入（implicit=False）另行登记：它是**内置异常族类名保留**的判据
        （见is_reserved_builtin_exception）——隐式导入只是编译器实现语言语法
        （如(as T)转换、catch子句）的手段，不构成"用户要看见这些名字"的意思表示。

        本方法在import/from...import定义**构造时**调用（即命令流执行到该导入
        之时，必在模块的所有声明之后——符号表条目是编译一开始就读完的，
        见read_from），故顺带在这里补一条延迟检查：若本模块先前顶掉了内置异常族
        的类名（见shadowed_exception_names），而这里显式导入了viola.lang.exception
        ——那个类名此时才被保留，重名错误在此报出（与导入前报出等价：
        导入语句必在声明之前）。

        :param namespace: 模块路径对应的点分命名空间（如viola.lang.exception）。
        :param implicit: 是否是编译器注入的隐式导入。
        """
        if namespace:
            self._visible_imported_namespaces.add(namespace)
        if implicit:
            return
        if namespace:
            self._source_imported_namespaces.add(namespace)
        if namespace == self._EXCEPTION_NAMESPACE:
            self._raise_shadowed_exception_errors(self._src_info.copy())
            # 显式导入到位的模块：声明期记下的"引用了异常族类名"到此结清
            # （见check_exception_name_imports与.ai_changes/0.1/231二.1）
            self._pending_exception_name_uses.clear()

    def _raise_shadowed_exception_errors(self, fallback: Optional[SourceInfo] = None) -> None:
        """报出"本模块的声明与已导入的异常族内置类重名"（见mark_source_imported_namespace）。

        :param fallback: 记录的位置不可用时的替代位置（见下面lineno==0的分支）。
        """
        for name, (builtin, src_info, declared_kind) in self._shadowed_exception_names.items():
            if fallback is not None and src_info.lineno == 0:
                # 变量的符号表条目不带位置（见_read_global_var_decl）：此刻报出会
                # 指到源文件开头（实测"line 0 col 0"、正文为空行）。退回"检测到
                # 冲突的位置"——本模块显式导入viola.lang.exception的那条导入语句，
                # 用户据此能找到该导入与该声明的关系
                src_info = fallback
            raise CompilerException(
                SymbolTable._name_taken_message(declared_kind, name, builtin), src_info)

    def note_shadowed_exception_name(self, name: str, builtin: NamedSymbol,
                                     declared_kind: str = "Class") -> None:
        """记下"本模块自己的声明顶掉了内置异常族类名"（见mark_source_imported_namespace）。

        仅在读取**本模块自己的**条目时记录（别的模块的条目由wrapper绑定分支处理）。
        :param declared_kind: 顶掉它的那个声明的种类名（报错文本用，见.ai_changes/0.1/231二.3）。
        """
        if not self._reading_own_entry:
            return
        if isinstance(builtin, ClassName) and id(builtin) in self._builtin_symbol_ids:
            self._shadowed_exception_names.setdefault(
                name, (builtin, self._src_info.copy(), declared_kind))

    def _check_shadowing_builtin_exception_name(self, key_name: str, declared_kind: str) -> None:
        """函数/变量声明与内置异常族类名同键时的判定（见.ai_changes/0.1/231二.3）。

        与类/枚举/类型别名同一套判据（见_read_class_decl）：显式导入过
        viola.lang.exception时该名字保留（在导入处报重名错），否则本模块的
        声明顶掉它。函数与变量的键与内置类名共用同一个键空间（符号表按键查找，
        裸名类的条目键就是裸名），不判就会静默覆盖内置类名（`fn TypeError`
        改前实测把TypeError变成了函数，`catch (TypeError e)`于是报"不是异常"）。
        """
        existing: Optional[NamedSymbol] = self.symbols.get((key_name, None))
        if isinstance(existing, ClassName) and self.is_builtin_exception_name(existing):
            if self.is_reserved_builtin_exception(existing):
                raise CompilerException(
                    SymbolTable._name_taken_message(declared_kind, key_name, existing), self._src_info)
            self.note_shadowed_exception_name(key_name, existing, declared_kind)

    @staticmethod
    def _symbol_namespace(symbol: NamedSymbol) -> str:
        """获取符号所在模块的命名空间（点分形式）；没有命名空间时返回空串。

        成员（方法/属性）的命名空间是"类所属模块 + 类名"（如
        viola.lang.exception.Exception），模块归属要看**所在类**的命名空间。
        """
        owner = getattr(symbol, "cls", None)
        namespace = getattr(owner if owner is not None else symbol, "namespace", None)
        if not namespace:
            return ""
        return ".".join(part.name for part in namespace)

    def is_builtin_exception_name(self, symbol_item: NamedSymbol) -> bool:
        """判断符号是否是编译器内置的异常族类名（Exception与各子类）。"""
        return (id(symbol_item) in self._builtin_symbol_ids
                and self._symbol_namespace(symbol_item) == self._EXCEPTION_NAMESPACE)

    def is_reserved_builtin_exception(self, symbol_item: NamedSymbol) -> bool:
        """判断一个内置异常族类名在本模块是否**保留**（用户不得占用同名类）。

        保留的判据是"本模块源码**显式**导入了viola.lang.exception"（见.ai_changes/0.1/
        230一.31的答复）：显式导入之后，那个类名是用户明确要用的东西，重名按
        原口径报错；未显式导入时它只是随隐式导入进来的编译器设施，用户可以用
        自己的同名类顶掉它（见is_source_visible与note_shadowed_exception_name）。
        """
        return (self.is_builtin_exception_name(symbol_item)
                and self._EXCEPTION_NAMESPACE in self._source_imported_namespaces)

    def is_source_visible(self, symbol: NamedSymbol, ignore_internal: bool = False) -> bool:
        """判断一个符号是否对本模块**源码**可见（见.ai_changes/0.1/230二.3的答复）。

        "可见"指：用户在本模块源码里写下这个名字（裸名或限定名）时能解析到它。

        规则：
        - 编译器内部解析（读符号表条目、重放登记记录，见internal_resolution）
          不受本判断约束——那份"代码"不是用户写的（ignore_internal=True可
          强制按用户视角判断，供声明重名检查使用）；
        - 没有命名空间的绑定（局部变量、形参、临时符号）恒可见；
        - 符号的命名空间就是本模块自身、或本模块**直接导入**过的模块 → 可见
          （见mark_source_imported_namespace：用户写下的import与编译器注入的
          隐式导入都算直接导入）；
        - 编译器内置绑定（_init_builtin_types登记）→ 可见；但**异常族类名**
          （Exception与各子类）例外：须本模块显式导入viola.lang.exception才
          可见（见.ai_changes/0.1/231二.1），未显式导入时它只是随隐式导入进来的
          编译器设施，用户写不出这个名字（读条目期先记账，见
          check_exception_name_imports）；
        - 类型基础设施命名空间（见_TYPE_INFRASTRUCTURE_NAMESPACES）的类型名
          → 可见（数组/元组/基础类型是语言语法）；
        - 其余（别的模块的符号，而本模块没有直接导入那个模块）→ **不可见**：
          它们是随被导入模块的符号表复制进来的传递依赖，用户没有要求看见它们。
        """
        if not ignore_internal and self._internal_resolution_depth > 0:
            return True
        namespace: str = self._symbol_namespace(symbol)
        if namespace == "" or namespace == self._namespace_name:
            # 本模块自己的绑定（局部变量、形参、本模块的声明）：恒可见。必须排在
            # "内置异常族"之前——运行库模块viola/lang/exception.vla自己的声明
            # （如class RuntimeException extends Exception）正属于这一类
            return True
        if id(symbol) in self._builtin_symbol_ids:
            if self.is_builtin_exception_name(symbol) and not self.is_exception_namespace_imported():
                # 异常族类名须显式导入viola.lang.exception才可用（见.ai_changes/0.1/
                # 231二.1）。读条目期（命令流尚未执行、导入定义还没构造）判不了
                # 本模块是否显式导入过它：先记下这次引用并放行，模块命令流结束时
                # 统一判定（见check_exception_name_imports）
                if self._reading_own_entry:
                    self._note_pending_exception_name_use(symbol)
                    return True
                return False
            # 其余编译器内置绑定：由语言基础设施提供，对源码可见。
            # 异常族类名的**保留**另有判据，见is_reserved_builtin_exception
            return True
        if namespace in self._visible_imported_namespaces:
            return True
        return namespace in self._TYPE_INFRASTRUCTURE_NAMESPACES

    def is_exception_namespace_imported(self) -> bool:
        """本模块源码是否**显式**导入过viola.lang.exception（见is_source_visible）。

        隐式导入不算（见mark_source_imported_namespace）：它只是编译器实现语言
        语法的手段，不构成"用户要看见异常族类名"的意思表示
        （见.ai_changes/0.1/231二.1）。
        """
        return self._EXCEPTION_NAMESPACE in self._source_imported_namespaces

    def _note_pending_exception_name_use(self, symbol: NamedSymbol) -> None:
        """记下"本模块自己的声明引用了内置异常族类名"（见is_source_visible）。

        只记第一次出现（报错指向最靠前的那个声明即可）；位置取快照
        （self._src_info是共享对象、随命令流改写，见note_shadowed_exception_name）。
        """
        if self._compiler_name_probe_depth > 0:
            # 编译器内部的按名查表（见compiler_name_probe）：那不是在用这个名字
            return
        if self.is_exception_namespace_imported():
            return
        self._pending_exception_name_uses.setdefault(
            id(symbol), (symbol.self_name, self._src_info.copy()))

    def check_exception_name_imports(self) -> None:
        """命令流执行完毕后的"异常族类名须显式导入"检查（见is_source_visible）。

        声明期的引用（_pending_exception_name_uses）到此刻才有定论：模块显式
        导入过viola.lang.exception即清账，否则报出第一条引用——读条目发生在
        命令流之前，那时导入定义还没构造，故本检查不能在读取处就地报出
        （见.ai_changes/0.1/231二.1）。由compiler_vm在命令流执行完毕后调用。
        """
        if len(self._pending_exception_name_uses) == 0:
            return
        if self.is_exception_namespace_imported():
            self._pending_exception_name_uses.clear()
            return
        # 本模块**顶掉**了那个内置类名的（class/enum/using/fn/变量，见
        # note_shadowed_exception_name）：这个名字此后指用户的声明，声明期对它的
        # 引用（最典型的是`class TypeError`自己成员的接收者类型，读类体时本类还
        # 没登记进符号表，按名查到的正是内置类）不是"要用内置异常类"，不报
        pending: list[tuple[str, SourceInfo]] = [
            use for use in self._pending_exception_name_uses.values()
            if use[0] not in self._shadowed_exception_names]
        if len(pending) == 0:
            return
        name, src_info = pending[0]
        raise CompilerException(
            f"Type {name} not found: it is declared in module {self._EXCEPTION_NAMESPACE}, "
            f"which is not imported (add `import {self._EXCEPTION_NAMESPACE};` to use it).",
            src_info)

    def take_invisible_type_hit(self) -> Optional[NamedSymbol]:
        """取走"最近一次因不可见而未解析的类型名"并清空（见__real_type_getter）。"""
        hit: Optional[NamedSymbol] = self._invisible_type_hit
        self._invisible_type_hit = None
        return hit

    def invisible_name_hint(self, symbol: NamedSymbol) -> str:
        """为"名字存在但源码不可见"生成提示语（附在报错文本之后）。

        与前端"Module <名> is not imported: add `import <名>;` ..."同一口径，
        让用户知道该导入哪个模块。
        """
        namespace: str = self._symbol_namespace(symbol)
        if namespace == "":
            return "it is not visible here"
        return (f"it is declared in module {namespace}, which is not imported "
                f"(add `import {namespace};` to use it)")

    @contextmanager
    def compiler_name_probe(self) -> Iterator[None]:
        """进入"按名查表但**不算源码引用**"的区间。

        两种用途：
        - 声明重名探测（_read_class_decl/_read_enum_decl）：查表只为判断"这个名字
          是不是已被占用"，不是对该名字的使用；
        - 读条目时解析条目自己的**主体**（_read_method_decl的`cls = self[cls_name]`，
          以及_read_class_decl的类名）：那是编译器在还原"这条条目属于哪个符号"，
          同样不是源码级引用。

        两类命中的内置异常族类名都不记"声明引用了异常族类名"的账（见is_source_visible
        与_pending_exception_name_uses），否则会被check_exception_name_imports误报：
        前者是`class TypeError { }`这种"顶掉未保留的内置类名"的合法写法（实测
        t2_userclass探针），后者是**别的模块内联进来的条目**——本模块命名空间是
        被导入模块的前缀时（如`viola.lang`里的`viola.lang.exception.*`条目，
        `_item_is_foreign`按前缀判定把它们当成了本模块自己的条目），
        解析这些条目的类名会按名命中内置异常类而本模块并未导入它（实测
        stdlib_edge全族8个变体改前全部报"Type Exception not found"）。
        """
        self._compiler_name_probe_depth += 1
        try:
            yield
        finally:
            self._compiler_name_probe_depth -= 1

    @contextmanager
    def internal_resolution(self) -> Iterator[None]:
        """进入"编译器内部名称解析"区间（见is_source_visible）。

        读符号表条目、重放模块登记记录等由编译器发起的解析都在此区间内进行：
        它们要解析的正是"用户没导入、但被导入模块的签名引用到"的名字，
        故不受源码可见性约束。
        """
        self._internal_resolution_depth += 1
        try:
            yield
        finally:
            self._internal_resolution_depth -= 1

    def _register_builtin_types(self) -> None:
        builtin_types = [
            BOOL,
            # INT/UINT不在列表中：它们与INT32/UINT32是同一个对象，名称"int"/"uint"
            # 在下方单独注册（见.ai_changes/0.1/248二.6）
            INT8, INT16, INT32, INT64,
            UINT8, UINT16, UINT32, UINT64,
            SIZE_T,
            FLOAT, FLOAT32, FLOAT64, FLOAT128,
            LONG_DOUBLE,
            VOID_PTR,
        ]
        for t in builtin_types:
            self.add(t, t.self_name, None)
        # size_t与uint64、int与int32、double与float64分别是同一个类型：以别名
        # （第二个查找名）注册，使源码中的这些名字都解析到同一个TypeName对象
        # （见.ai_changes/0.1/151、45二.12）。double原先按独立类型DOUBLE注册：两种
        # 写法本可混用（按C算术口径同一类型，见same_arithmetic_type），而诊断
        # 里同一类型显示出`double`/`float64`两种写法、重载表里`double`与`float64`
        # 还能并存成两个同C类型的声明。改为别名后`double`与`float64`在源码里
        # 完全等价（与`int`/`int32`同口径）；DOUBLE对象本身仍用于双精度字面量与
        # 常量折叠（见其定义处的说明）
        self.add(SIZE_T, "size_t", None)
        self.add(INT, "int", None)
        # uint与uint32是同一个类型（.ai_changes/0.1/248二.6）
        self.add(UINT, "uint", None)
        self.add(FLOAT64, "double", None)
        self.add(PointerGenericClassName, PointerGenericClassName.self_name, None)
        self._generic_table.add_cls_def(PointerGenericClassName)
        self.add(Object, Object.self_name, None)
        self.add(StringTypeName, StringTypeName.self_name, None)
        self.add(SliceTypeName, SliceTypeName.self_name, None)
        self.add(ExceptionTypeName, ExceptionTypeName.self_name, None)
        # 异常子类（见.ai_changes/0.1/227二.1与_register_exception_subclass）：
        # 与Exception一样按裸名与限定名登记，使`catch (ValueError e)`、`throw
        # OSError("...")`、`from viola.lang.exception import IsADirectoryError`
        # 三条路径都能解析；类型信息常量、结构体与实现由运行库提供
        for exception_cls in EXCEPTION_SUBCLASS_TYPE_NAMES:
            self.add(exception_cls, exception_cls.self_name, None)
            self.add(exception_cls, exception_cls.raw_name, None)
        # 函数值类型（viola.lang.function，0.1起）
        self.add(FunctionTypeClsName, FunctionTypeClsName.self_name, None)
        self.add(FunctionTypeClsName, "viola.lang.function.Function", None)
        self.add(SyncPtrTypeName, SyncPtrTypeName.self_name, None)
        self.add(SyncPtrTypeName, "viola.lang.function.SyncPtr", None)
        self.add(AsyncPtrTypeName, AsyncPtrTypeName.self_name, None)
        self.add(AsyncPtrTypeName, "viola.lang.function.AsyncPtr", None)
        # 声明检查（statement.py的VariableStatement.finish）按var.type.name查表，
        # 而ClassName.name是C名（viola$lang$function$Function），SymbolTable.
        # __contains__经clean_namespace把"$"换成"."、再剥去无需import的命名空间
        # 前缀（viola.lang.包含于_NAMESPACES_WITHOUT_IMPORT），故C名最终查的键是
        # "function.Function"。只注册自名与限定名时`SyncPtr sp;`这类声明会误报
        # "viola.lang.function.SyncPtr is not defined."（见.ai_changes/0.1/204五）。
        self.add(FunctionTypeClsName, "function.Function", None)
        self.add(SyncPtrTypeName, "function.SyncPtr", None)
        self.add(AsyncPtrTypeName, "function.AsyncPtr", None)
        # 全局资源管理器请求类型（Viola名_Request，C名为viola$lang$global_resource_manager$Request）
        self.add(RequestTypeClsName, "_Request", None)
        self.add(RequestTypeClsName, "viola.lang.global_resource_manager._Request", None)
        self.add(RequestTypeClsName, RequestTypeClsName.name, None)
        # 文件类型（viola.io.file）作为内置类保留：viola/io.vla中的wrapper class
        # 依赖此绑定复用运行库的viola$io$file结构体（见.ai_changes/0.1/第37条）。
        self.add(FileTypeName, FileTypeName.self_name, None)
        # 注意（.ai_changes/0.1/第40条）：仅保留viola.lang（及上述基础设施）的内置绑定，
        # viola.io/math/os/threads的函数绑定已移除，需通过
        # `import viola.xxx;` / `from viola.xxx import *;`显式导入（见各自的.vla声明文件）。

    def add(self, symbol: NamedSymbol, name: str, types: Optional[list[TypeName]]) -> None:
        """
        添加一个符号。
        symbol: 需要添加的符号。
        name: 查找符号时使用的名称。
        types: 符号的参数类型列表（如果不是函数则为None）。
        """
        if types is not None:
            if (name, tuple(types)) in self.symbols:
                raise CompilerException(f"Symbol {name} already exists.", self._src_info)
        if symbol.kw_type != SymbolType.FUNCTION and symbol.kw_type != SymbolType.METHOD and types is not None:
            raise InternalCompilerException("Symbol must not have types.", self._src_info)
        self._symbols[-1][name, tuple(types) if types is not None else None] = symbol
        self._invalidate_symbols_view()

    def mark_global_assigned(self, name: str) -> None:
        """记录本编译单元给某个模块级变量赋过值（见_assigned_globals）。"""
        self._assigned_globals.add(name)

    def mark_global_read(self, name: str) -> None:
        """记录本编译单元读取过某个模块级变量（见_read_globals）。"""
        self._read_globals.add(name)

    @property
    def is_module_init_read(self) -> bool:
        """当前正在构建的表达式是否在**模块初始化期**求值（见check_module_global_order）。"""
        return self._is_module_init_read

    def set_module_init_read(self, value: bool) -> None:
        """置位/复位"当前表达式在模块初始化期求值"（由compiler_vm按命令栈判定）。

        由调用方保存并恢复先前的值（本方法可重入）。
        """
        self._is_module_init_read = value

    def _next_module_event(self) -> int:
        """取下一个模块初始化求值事件的序号（见check_module_global_order）。"""
        self._module_event += 1
        return self._module_event

    def note_module_global_decl(self, variables: list[VariableName]) -> None:
        """登记一条模块级语句声明的模块级变量（见check_module_global_order）。

        在一次模块初始化求值（模块级语句）的**末尾**调用：此时该语句自身的
        表达式已全部构建完毕，故"本语句声明的变量"对"本语句表达式里的读取"
        而言一律算"声明在后"——`int a = a;`读取的正是本语句声明、尚未定值的
        那个a（CPython对读未绑定的模块级名字同样报NameError），故一并报出。

        只登记模块级变量：函数名（FunctionName也是GlobalVariableName）与类的
        静态属性（PropertyVariableName）不是模块级变量，不参与本检查。
        """
        event: int = self._next_module_event()
        for var in variables:
            if isinstance(var, GlobalVariableName) and not isinstance(var, FunctionName):
                # 同一声明的多个变量共用一个事件：它们之间互不算"声明在后"；
                # 重复声明（如`int a; ... int a = 1;`）保留最早的事件，使"在首次
                # 声明之后的读取"不被误报
                self._module_global_decl_events.setdefault(var.name, event)

    def note_module_global_read(self, var: VariableName, src_info: SourceInfo) -> None:
        """登记模块初始化期对某个模块级变量的读取（见check_module_global_order）。

        由expression.VariableRef在"模块初始化期求值"标志置位时调用；读取处
        （src_info）随事件一起留存，报错位置即指向使用处的那个记号。
        """
        if not isinstance(var, GlobalVariableName) or isinstance(var, FunctionName):
            return
        # 位置取**快照**：编译器的SourceInfo对象是全局共享、随命令流不断改写的
        # （SET_INFO），本检查在命令流执行完毕后才判定，直接存引用会指到最后一处
        # 位置（实测报错指到函数体里同名变量的读取处）
        self._module_global_reads.append(
            (var.name, var.self_name, self._next_module_event(), src_info.copy()))

    def check_module_global_order(self) -> None:
        """检查"模块级变量先用后声明"，发现问题时抛编译错误（见.ai_changes/0.1/218一.15/五.6）。

        模块级语句与类静态属性的初值表达式在模块初始化时**按源码顺序**求值：读到
        "声明在本处之后"的模块级变量时，读到的还是零值（数值0/null/空串），
        而CPython对读未绑定的模块名报NameError——这是必须消掉的静默错误。

        判定按求值事件的先后（见note_module_global_decl/note_module_global_read）：
        声明的变量其事件晚于读取的事件即报错（遍历按事件顺序，报最先出现的那处）。
        只登记**本模块**声明的模块级变量，故导入模块的模块级变量（extern，如
        viola.os的STDIN_FILENO与O_*常量）永不参与判定；函数体/闭包体/泛型模板体/
        形参默认值/枚举成员初值里的读取不登记（见_is_module_init_read）。
        """
        for name, self_name, event, src_info in self._module_global_reads:
            decl_event: Optional[int] = self._module_global_decl_events.get(name)
            if decl_event is not None and decl_event > event:
                # 报错文本用源码里的名字，不用限定C名（见.ai_changes/0.1/219二.1）
                raise CompilerException(
                    f"Module-level variable {self_name} is used before its declaration.", src_info)

    def mark_captured(self, var: VariableName) -> None:
        """记录该变量被某个闭包捕获（见.ai_changes/0.1/195）。

        被捕获的变量不参与常量折叠：闭包体是独立语句块，对捕获变量的读取不经由
        外层块的常量表，折叠掉其声明/赋值语句会使闭包体引用未声明的变量。
        按名称记录：同一编译单元内不同函数的同名局部变量会一并被排除（只损失
        一次折叠机会，不影响正确性），而VariableName按名称比较、按名称哈希，
        按对象记录反而可能因闭包体内外的对象不是同一个而漏掉。
        """
        self._captured_variables.add(var.name)

    def is_captured(self, var: VariableName) -> bool:
        """判断该变量是否被闭包捕获（见mark_captured）。"""
        return var.name in self._captured_variables

    def needs_global_storage(self, name: str) -> bool:
        """判断本模块是否要为某个模块级变量提供存储（否则只生成extern声明）。

        有初值（由调用方另行判断）、被本模块赋值、或被本模块读取时都需要存储：
        读取意味着该模块确实把它当作本模块的变量使用，生成定义（零初始化）
        与改动前的行为一致；只有"既无初值、又从未在本模块出现"的变量才是
        纯粹的声明（其存储由其他翻译单元提供，见_assigned_globals的说明）。
        """
        return name in self._assigned_globals or name in self._read_globals

    def add_to_root(self, symbol: NamedSymbol, name: str, types: Optional[list[TypeName]]) -> None:
        """
        添加一个符号到最底层作用域。
        symbol: 需要添加的符号。
        name: 查找符号时使用的名称。
        types: 符号的参数类型列表（如果不是函数则为None）。
        """
        if types is not None:
            if (name, tuple(types)) in self.symbols:
                raise CompilerException(f"Symbol {name} already exists.", self._src_info)
        if symbol.kw_type != SymbolType.FUNCTION and symbol.kw_type != SymbolType.METHOD and types is not None:
            raise InternalCompilerException("Symbol must not have types.", self._src_info)
        self._symbols[0][name, tuple(types) if types is not None else None] = symbol
        self._invalidate_symbols_view()

    def add_scope(self) -> None:
        """
        添加一个作用域。
        """
        self._symbols.append({})
        self._invalidate_symbols_view()

    def clean_namespace(self, name: str) -> str:
        item = name.replace("$", ".")
        for namespace in self._namespace_without_import:
            if item.startswith(namespace):
                item = item[len(namespace):]
                return item
        return item

    def check_module_access(self, symbol: NamedSymbol) -> None:
        """检查模块级访问修饰符（0.1起）。

        public放行；protected与private的模块级成员只能被其所在模块
        （含自身）访问，跨模块访问报编译时错误。
        模块以符号的命名空间与当前符号表的命名空间是否一致来判定
        （导入符号以限定名注册，命名空间即其来源模块）。

        编译器内部解析（读符号表条目/重放登记记录，见internal_resolution）
        不作此检查：被导入模块的 public 函数签名可以引用它自己的私有别名，
        导入方从未写出该名字（探针 p1；见.ai_changes/0.1/263五·D14）。
        """
        if self._internal_resolution_depth > 0:
            return
        modifier: Modifier = getattr(symbol, "modifier", None)
        if modifier is None or modifier == Modifier.PUBLIC:
            return
        symbol_ns: list[NamespaceName] = getattr(symbol, "namespace", None)
        if symbol_ns is not None and list(symbol_ns) == self._namespace:
            return
        raise CompilerException(
            f"Can not access {'private' if modifier == Modifier.PRIVATE else 'protected'} "
            f"member {SymbolTable._symbol_display_name(symbol)} from another module.", self._src_info)

    @staticmethod
    def _symbol_display_name(symbol: "NamedSymbol") -> str:
        """获取符号在报错文本中显示的名称（源码形式，见.ai_changes/0.1/203二.5）。

        类与函数用source_name：泛型实例的C名（如Pair__0）与名称末尾的重载序号
        （如myFunc$_0）都是编译器生成的，用户书写的名称中没有它们；其余符号
        （变量、别名等）没有源码形式的名称，按raw_name给出。
        """
        if isinstance(symbol, (ClassName, FunctionName)):
            return symbol.source_name
        if isinstance(symbol, MethodName):
            # 方法按`<类的源码名>.<裸方法名>`给出（见.ai_changes/0.1/221二.8）：裸名去掉了
            # 重载序号（`toString$_0$_1` → `toString`），类的源码名在泛型实例上是
            # `Pair::<int>` 而不是C名`Pair__0`（与display_function_name的方法分支同形）
            return f"{symbol.cls.source_name}.{symbol.bare_name}"
        return symbol.raw_name

    def display_variable_name(self, variable: "VariableName") -> str:
        """获取报错文本里的变量名（源码写法，见.ai_changes/0.1/230五.16）。

        模块级变量的`raw_name`是`<模块命名空间>.<自身名>`（如`main.dup`），
        而用户写的是裸名；本模块的变量去掉这段前缀，其余（跨模块变量）按
        `raw_name`保留限定名——与display_type_name/display_function_name的
        "本模块只留末段"同一口径。
        """
        raw: str = variable.raw_name
        prefix: str = self._namespace_name + "."
        if self._namespace_name != "" and raw.startswith(prefix):
            return raw[len(prefix):]
        return raw

    def clear_temporaries(self) -> None:
        """
        清除临时符号。
        """
        self._symbols.pop()
        self._invalidate_symbols_view()

    def contains_method(self, cls_name: str, name: str, args: list[str], kwargs: dict[str, str],
                        arg_type_objs: Optional[list[TypeName]] = None,
                        kwarg_type_objs: Optional[dict[str, TypeName]] = None) -> bool:
        """
        检查方法是否存在。
        cls_name: 方法所在的类型。
        name: 方法的名称。
        args: 方法的参数类型名称列表。
        kwargs: 方法的关键字参数类型字典。
        arg_type_objs/kwarg_type_objs: 实参的类型对象（可选，见find_methods）。

        查询用的类型不是类（基本类型、枚举等，见.ai_changes/0.1/160）或未定义时
        返回False，而不是抛出异常：本方法用于判断“是否按方法调用渲染”，
        此类类型没有方法表，按属性路径渲染即可。
        """
        cleaned_name: str = self.clean_namespace(cls_name)
        lookup_name: str = cleaned_name if (cleaned_name, None) in self.symbols else cls_name
        if (lookup_name, None) not in self.symbols:
            return False
        if not isinstance(self[lookup_name, None], ClassName):
            return False
        return len(self.find_methods(cls_name, name, args, kwargs,
                                     arg_type_objs, kwarg_type_objs)) > 0

    def find_function(self, src_info: SourceInfo, name: str, args: list[str] | list[TypeName],
                      kwargs: dict[str, str | TypeName]) -> FunctionName:
        """
        搜索一个函数，如果找到多个则会报错。
        src_info: 源代码信息。
        name: 函数名。
        args: 参数类型名称列表（或类型对象列表）。
        kwargs: 关键字参数类型名称列表（或类型对象字典）。
        """
        results = self.find_functions(name, args, kwargs)
        if len(results) > 1:
            raise CompilerException("Ambiguous function symbol", src_info)
        if len(results) == 0:
            raise CompilerException("Function not found", src_info)
        return results[0]

    def find_functions(self, name: str, args: list[str] | list[TypeName], kwargs: dict[str, str | TypeName],
                       find_method: bool = False, visible_only: bool = False,
                       generic_type_args: Optional[tuple[TypeName, ...]] = None) -> (
            list[FunctionName] | list[MethodName]
    ):
        """
        搜索符合条件的所有函数和方法。
        src_info: 源代码信息。
        name: 函数名。
        args: 参数类型名称列表（或类型对象列表）。
        kwargs: 关键字参数类型名称列表（或类型对象字典）。
        find_method: 如果为True，则只搜索方法，否则只搜索普通函数。
        visible_only: 只返回"对本模块源码可见"的候选（见is_source_visible）。
            **用户书写的调用**一律True：别的模块的传递依赖（本模块没有显式
            import那个模块）不参与解析——否则`import amod;`后可以直接按裸名
            调用amod内部导入的bmod的函数（见.ai_changes/0.1/230二.3的答复）。
            编译器内部的按名解析传False（读符号表条目等）。
        generic_type_args: 非None时按显式给出的泛型类型实参实例化每个同名泛型
            函数签名，再用普通重载规则依据值实参选函数。
        """
        # noinspection PyTypeChecker
        orig_name: str = name
        name = self.clean_namespace(name)
        # 未限定的函数名：import 引入的模块成员按限定名注册（如shapes.applyTo），
        # 而`import shapes;`后前端只给出裸名（只有from...import才会被改写），
        # 于是裸名一个键都匹配不上（类名有"按自身名唯一匹配"的回退，函数没有）。
        # 此处按末段唯一匹配补上限定名：匹配唯一才采用，多个模块导出同名函数时
        # 仍按未解析处理（交由重载解析或报错，不静默选一个）。
        # 本地变量/形参对函数的遮蔽不会走到这里：调用点先以裸名直接查表
        # （见compiler_vm.__make_variable_ref），命中即返回。
        if "." not in name:
            qualified_names: set[str] = {
                key[0] for key, value in self.symbols.items()
                if isinstance(value, FunctionName) and key[0].rsplit(".", 1)[-1] == name
                and (not visible_only or self.is_source_visible(value))
            }
            if len(qualified_names) == 1:
                name = qualified_names.pop()
        # 位置实参的类型既可能是类型对象（调用方按表达式求得，见CallOp.arg_types），
        # 也可能是类型名字符串（前端命令直接给出）：与下面的关键字分支同理，
        # 原先一律按名字查找，传类型对象时在clean_namespace里以
        # "'TypeName' object has no attribute 'replace'"失败；而函数类型的值
        # （函数值/闭包）在任何作用域都没有符号表条目，按名字查找只会报出与真实
        # 原因无关的"Type function.S..._E not found"（见.ai_changes/0.1/204五）
        args_declaration: list[TypeName] = [
            arg if isinstance(arg, TypeName) else self[arg, None] for arg in args
        ]
        # 关键字实参的类型既可能是类型对象（调用方按表达式求得，见
        # CallOp.kwarg_types），也可能是类型名字符串（前端命令直接给出）：
        # 原先一律按名字查找，传类型对象时在clean_namespace里以
        # "'TypeName' object has no attribute 'replace'"失败——按关键字传参的
        # **函数**调用因而完全不可用（见.ai_changes/0.1/202二.5）
        # 关键字名与形参名同样改名对齐（见mangle_c_keyword与find_methods里的说明）：
        # 形参名为C关键字时arg_names/arg_types_dict/default_params按改名后的C名
        # 登记，用户书写的关键字实参名按名匹配时须与之对齐（见.ai_changes/0.1/209二.7）
        kwargs = {mangle_bare_c_name(k): v for k, v in kwargs.items()}
        kwargs_declaration: dict[str, TypeName] = {
            k: (v if isinstance(v, TypeName) else self[v, None]) for k, v in kwargs.items()
        }
        args_length: int = len(args_declaration)
        args_tuple: tuple[TypeName, ...] = tuple(args_declaration)
        if generic_type_args is None:
            symbol_items = self.symbols.items()
        else:
            # Generic overloads are compared only after their explicitly supplied type
            # arguments have substituted the signature. Use temporary declarations so
            # parallel compiler work never observes a partially rewritten symbol.
            symbol_items: list[tuple[tuple, FunctionName]] = []
            seen_generic_functions: set[str] = set()
            for (key_name, key_types), function in self.symbols.items():
                if not isinstance(function, FunctionName) or key_types is None:
                    continue
                declared_args: list[str] = [
                    item for item in (function.type.generic_args_str or []) if item != ""
                ]
                if len(declared_args) != len(generic_type_args) or function.name in seen_generic_functions:
                    continue
                seen_generic_functions.add(function.name)
                concrete_type: FunctionTypeName = function.type.instantiation_func_t(
                    list(generic_type_args))
                instantiated: FunctionName = copy(function)
                instantiated._type = concrete_type
                instantiated._arg_types = dict(zip(instantiated.arg_names, concrete_type.args))
                # Include the C name in the key: alpha-renamed declarations with
                # equivalent instantiated signatures must remain distinct candidates.
                symbol_items.append(
                    ((key_name, tuple(concrete_type.args), function.name), instantiated))
        # `types`为None的键（无重载的函数在符号表中另有这样一个键，见add_symbol）
        # 不是重载签名，不能参与匹配：末段补限定名后它可能恰好命中，
        # 而对它取len/下标会以"object of type 'NoneType' has no len()"崩溃
        # （见.ai_changes/0.1/204五）
        matches: dict[tuple, FunctionName | MethodName] = dict(
            filter(
                lambda x: x[0][1] is not None \
                          and (x[0][0] == name or x[0][0] == orig_name or x[1].name == name) \
                          and len(x[0][1]) >= args_length and all(
                    map(lambda i: args_tuple[i].convertible_to(x[0][1][i], self.symbols), range(args_length))
                ),
                symbol_items
            )
        )
        matches = dict(filter(lambda x: all(y in x[1].arg_names for y in kwargs.keys()), matches.items()))
        # 关键字实参的类型转换判定与位置实参**同一方向**（实参->形参，见.ai_changes/0.1/
        # 239/238.txt二.7的答复"考虑统一为与CPython行为更接近的形式"）：改前本处是
        # "形参->实参"（与位置实参相反），于是`fn takeIt(Animal)`/`fn takeIt(int32)`
        # 下`takeIt(a = 狗实例)`被整条判否（Animal不能转成Dog）——同一实参按位置传
        # 可以、按关键字传就"找不到重载"，与CPython"关键字实参与位置实参绑定同一形参、
        # 类型口径一致"的行为不符。原先为枚举加的"基于类型一并放行"旁路（237二.5）
        # 随之删除：枚举转其基于类型在实参->形参方向本就为真（见EnumName.convertible_to），
        # 而它原先还会**多放行**"基于类型相同的两个不同枚举"（语言把它们当不同类型）。
        matches = dict(filter(
            lambda x: all(kwargs_declaration[y].convertible_to(x[1].arg_types_dict[y], self.symbols)
                          for y in kwargs_declaration.keys()),
            matches.items()
        ))
        # 实参个数校验：未被实参（位置或关键字）覆盖的形参必须带有默认值，
        # 否则生成的C调用会因实参个数不足而由gcc报错（见.ai_changes/0.1/99）
        matches = dict(filter(
            lambda x: all(
                name in kwargs or name in x[1].default_params
                for i, name in enumerate(x[1].arg_names) if i >= args_length
            ),
            matches.items()
        ))
        matches = dict(
            filter(
                lambda x: x[1].kw_type == (SymbolType.METHOD if find_method else SymbolType.FUNCTION),
                matches.items()
            )
        )
        if visible_only:
            # 按名匹配上的重载还须"对源码可见"（见is_source_visible）：按C名或
            # 末段匹配命中的别模块传递依赖在此被剔除（见.ai_changes/0.1/230二.3）
            matches = dict(filter(lambda x: self.is_source_visible(x[1]), matches.items()))
        matches = dict(map(
            lambda x: (x[0][0], x[1]) if not x[1].kw_type == SymbolType.FUNCTION else x, matches.items()
        ))
        # 被实参**覆盖**的形参个数：位置实参 + 关键字实参（各占一个形参位置）。
        # 原先下面两处判据只数位置实参，关键字调用（args_length为0或少于形参个数）
        # 永远进不了"数量精确匹配"、也进不了精确匹配——`pick(c = 5)`在
        # pick(int32)/pick(int64)两个重载下即使实参类型与其中一个逐名相同也报
        # `Ambiguous call: pick(...)`（见.ai_changes/0.1/238五的DEFECT 2；与
        # find_methods的关键字参与精确匹配（238一.46）同一修正）。同一关键字名
        # 重复给出由前端拒绝，故这个和不会重复计数。
        covered_length: int = args_length + len(kwargs_declaration)
        # 参数数量精确匹配优先：形参个数与被实参覆盖的个数相同的重载，优先于依靠
        # 默认参数接收该调用的重载（如log(x)同时匹配log(x)与log(x, base)时
        # 应选择单参数重载；与find_methods的重载解析规则一致）
        arity_matches = dict(filter(lambda x: len(x[0][1]) == covered_length, matches.items()))
        if len(arity_matches) > 0:
            matches = arity_matches
        # 精确匹配优先：参数数量相同且每个参数类型名称完全一致时，优先选择精确匹配的重载
        exact_matches = dict(filter(
            lambda x: len(x[0][1]) == covered_length and all(
                same_arithmetic_type(args_tuple[i], x[0][1][i]) for i in range(args_length)
            ) and all(
                same_arithmetic_type(x[1].arg_types_dict[y], kwargs_declaration[y])
                for y in kwargs_declaration.keys()
            ),
            matches.items()
        ))
        if len(exact_matches) > 0:
            return list(exact_matches.values())
        # 枚举实参按基于类型参与精确匹配（见.ai_changes/0.1/237二.5）：枚举在C层就是
        # 其基于类型（见手册"枚举"），故基于int32的枚举实参对`pick(int32)`算精确
        # 匹配、对`pick(int64)`不算，从而在两候选中选中前者。放在原名精确匹配
        # **之后**：形参就是该枚举自身的重载仍由上一层优先命中，非枚举实参的
        # 行为逐字不变（归一函数对非枚举类型原样返回）。
        enum_exact_matches = dict(filter(
            lambda x: len(x[0][1]) == covered_length and all(
                same_arithmetic_type(enum_normalized_type(args_tuple[i]),
                                     enum_normalized_type(x[0][1][i]))
                for i in range(args_length)
            ) and all(
                same_arithmetic_type(enum_normalized_type(x[1].arg_types_dict[y]),
                                     enum_normalized_type(kwargs_declaration[y]))
                for y in kwargs_declaration.keys()
            ),
            matches.items()
        ))
        if len(enum_exact_matches) > 0:
            return list(enum_exact_matches.values())
        # 单实参字面量（见.ai_changes/0.1/44二.5的答复"可以"）：实参总数恰好为1、且该
        # 实参是字面量时，形参类型"恰好等于"该字面量类型的候选优先——判据按C的算术
        # 口径比较（double与float64这类写法别名归一，见same_arithmetic_type；用户
        # 视角的"1.5→float64"即此义）。字面量的判定靠调用点在类型对象上打的标记
        # （见expression.Literal.overload_argument_type：字面量与同类型的变量共用
        # 同一个类型单例，仅凭类型对象无从区分）；变量/表达式实参没有标记，行为不变。
        # 与_promote_numeric_overload（要求至少两个实参才折算）按实参个数互斥，
        # 两者都只在原本歧义/找不到时把调用收敛到唯一候选。
        literal_match: Optional[FunctionName | MethodName] = SymbolTable._prefer_literal_single_argument(
            list(matches.values()), args_tuple, kwargs_declaration, False)
        if literal_match is not None:
            return [literal_match]
        # 数值提升（见.ai_changes/0.1/227）：精确匹配一个都没有时，若实参全是算术类型，
        # 按C的通常算术转换把它们折算成共同类型T，再选出形参表逐参数都等于T的那个
        # 重载（恰好一个才选，否则维持原行为）。这是**最后一层兜底**：精确匹配为空
        # 意味着本次调用按既有规则必然报"歧义"或"找不到"，故本规则只把这类原本编
        # 不过的调用救回来，不改变任何既有精确匹配/单候选调用的结果（候选唯一时它
        # 要么仍选那一个、要么返回None）。例：math.min的10个重载下，
        # min(1.5f, 2.0)选中float64重载、min(1, int64 x)选中int64重载、
        # min(uint32 x, int32 y)按C的口径（同秩时无符号胜出）选中uint32重载。
        promoted: Optional[FunctionName | MethodName] = SymbolTable._promote_numeric_overload(
            args_tuple, kwargs_declaration, matches)
        if promoted is not None:
            return [promoted]
        return list(matches.values())

    def find_functions_by_name(self, name: str, find_method: bool = False) \
            -> list[FunctionName] | list[MethodName]:
        """按名字找出全部同名函数/方法（不按实参过滤，见.ai_changes/0.1/230一.33）。

        `find_functions`把"这个名字根本不存在"与"名字存在、但没有任何重载接受
        这组实参"都归为0个候选；调用点（如compiler_vm的重载解析）要区分两者：
        前者报`Name <名> is not defined`（名字确实不存在），后者应报出与
        "多候选"同款的候选表。故需要这个"只看名字"的查找。

        名称匹配与限定名回退与find_functions逐字一致：裸名先按"末段唯一"补成
        限定名（只有from...import才会把裸名改写为限定名），随后按键名或符号
        自身名匹配；`types`为None的键（无重载函数另有的一个键）同样排除。

        :param name: 用户书写的函数名（裸名或限定名）。
        :param find_method: True时找方法、否则找函数（与find_functions同义）。
        """
        orig_name: str = name
        name = self.clean_namespace(name)
        if "." not in name:
            qualified_names: set[str] = {
                key[0] for key, value in self.symbols.items()
                if isinstance(value, FunctionName) and key[0].rsplit(".", 1)[-1] == name
                and self.is_source_visible(value)
            }
            if len(qualified_names) == 1:
                name = qualified_names.pop()
        matches: dict[tuple[str, tuple[TypeName, ...] | None], FunctionName | MethodName] = dict(
            filter(
                lambda x: x[0][1] is not None
                          and (x[0][0] == name or x[0][0] == orig_name or x[1].name == name)
                          and x[1].kw_type == (SymbolType.METHOD if find_method else SymbolType.FUNCTION)
                          # 本方法只服务用户可见的报错文本（"0个候选"时列出同名重载）：
                          # 不可见的条目不算同名（见is_source_visible）
                          and self.is_source_visible(x[1]),
                self.symbols.items()
            )
        )
        # 同一个重载可能同时命中多个键（如带类型的键与符号自身名），按符号去重；
        # 去重后保持符号表视图的顺序（候选表按声明顺序给出即可）
        unique: dict[int, FunctionName | MethodName] = {}
        for value in matches.values():
            unique.setdefault(id(value), value)
        return list(unique.values())

    @staticmethod
    def _promote_numeric_overload(
            args: tuple[TypeName, ...], kwargs: dict[str, TypeName],
            matches: dict[tuple, FunctionName | MethodName]
    ) -> Optional[FunctionName | MethodName]:
        """没有精确匹配时，按数值提升挑选候选重载（见.ai_changes/0.1/227）。

        args: 位置实参的类型表。
        kwargs: 关键字实参的类型表。
        matches: 已经过可转换/实参个数/参数数量精确匹配等筛选的候选重载（键为
            (名称, 形参类型表)，与find_functions里exact_matches的取值方式一致）。
        :return: 恰好一个"形参表逐参数都等于实参折算出的共同类型"的重载；否则None
            （由调用方维持原行为）。

        判据是"形参表**逐参数**都等于T"（含靠默认参数补齐的那些形参，见.ai_changes/0.1/
        227）：形参表比实参多时（余下的靠默认值）多出来的形参同样要与T相等，故
        `f(double,double,string tag="")`这样的候选不会因前两个形参等于T被选中。
        保守边界（每一条都指向"维持原行为"，不会换出另一个候选）：
        - 单实参不折算（见arithmetic_common_type），故实参少于两个时返回None；
        - 候选不是恰好一个时返回None（两个同类型重载、或没有一个候选的形参表全等于
          T时都维持原行为）。

        **关键字实参与位置实参一并参与折算**（见.ai_changes/0.1/239二.7的答复"与CPython
        行为更接近"）：关键字实参按名绑定到形参，但其**值**与位置实参同源，共同类型
        对两者同样有意义；判据"形参表逐参数都等于T"与绑定顺序无关（共同类型是C的
        通常算术转换，与次序无关），故两类实参一视同仁。原先带关键字实参的调用直接
        返回None（"关键字实参各自的转换由既有规则判定"），于是`math.max(x = 1.5,
        y = 2)`报歧义、而`math.max(1.5, 2)`正常选中float64重载（见.ai_changes/0.1/239五
        的r1_kwmixed_math与n04a）。
        """
        values: tuple[TypeName, ...] = tuple(args) + tuple(kwargs.values())
        common_type: Optional[TypeName] = arithmetic_common_type(values)
        if common_type is None:
            return None
        candidates: list[FunctionName | MethodName] = [
            value for key, value in matches.items()
            # 键的第二项在find_method=True的路径上会被改写成字符串（见find_functions
            # 里那处map）：该路径当前没有调用者，此处把它排除掉，不在新代码里引出
            # 对字符串取下标的问题
            if isinstance(key[1], tuple)
            and all(same_arithmetic_type(t, common_type) for t in key[1])
        ]
        if len(candidates) != 1:
            return None
        return candidates[0]

    @staticmethod
    def _single_literal_argument(
            types: tuple[TypeName, ...], kwargs: dict[str, TypeName],
            receiver_count: int) -> Optional[tuple[TypeName, int, Optional[str]]]:
        """识别"实参总数恰好为1、且它是字面量"的调用（见.ai_changes/0.1/44二.5）。

        字面量实参的唯一判据是类型对象上的标记（见expression.Literal.
        overload_argument_type）：字面量与同类型的变量共用同一个类型单例
        （INT32/DOUBLE等都是本模块的模块级对象），仅凭类型对象无从区分二者。
        :param types: 请求的位置实参类型表（可能以接收者开头）。
        :param kwargs: 请求的关键字实参类型表。
        :param receiver_count: types首部的接收者个数（1或0）。
        :return: (字面量类型, 位置实参下标, 关键字名)；位置实参的关键字名为None，
            关键字实参的位置下标为-1；不是该形状时返回None（由调用方维持原行为）。
        """
        literal_positions: list[int] = [
            i for i, t in enumerate(types)
            if getattr(t, "_is_literal_argument", False)]
        literal_kwargs: list[str] = [
            k for k, t in kwargs.items()
            if getattr(t, "_is_literal_argument", False)]
        if len(literal_positions) + len(literal_kwargs) != 1:
            return None
        # 实参总数（不含接收者）恰好为1：位置1个或关键字1个
        if len(types) - receiver_count + len(kwargs) != 1:
            return None
        if len(literal_positions) == 1:
            index: int = literal_positions[0]
            return (types[index], index, None)
        name: str = literal_kwargs[0]
        return (kwargs[name], -1, name)

    @staticmethod
    def _prefer_literal_single_argument(
            candidates: list[FunctionName | MethodName], types: tuple[TypeName, ...],
            kwargs: dict[str, TypeName], has_receiver: Optional[bool]
    ) -> Optional[FunctionName | MethodName]:
        """单实参字面量的"形参类型即字面量类型"优先（见.ai_changes/0.1/44二.5）。

        实参总数恰好为1、且该实参是字面量时，选出"对应形参的类型恰好等于该字面量
        类型"的候选：判据按C的算术口径（见same_arithmetic_type），故`1.5`
        （内部类型double）对形参float64成立、`1.5f`（float）对形参float32成立。
        恰好一个这样的候选才生效；没有或有两个及以上时返回None（维持原有的歧义/
        找不到行为）。本方法只被"原本歧义或找不到"的兜底层调用，不会改变任何
        唯一候选的调用结果。
        :param candidates: 已按可转换等条件筛选出的候选（可能多于一个）。
        :param types/kwargs: 请求的实参类型表。
        :param has_receiver: types首部是否含接收者（与find_methods同义；None按不含
            接收者处理——接收者由调用点给出、从不带字面量标记）。
        """
        receiver_count: int = 1 if has_receiver is True else 0
        single: Optional[tuple[TypeName, int, Optional[str]]] = \
            SymbolTable._single_literal_argument(types, kwargs, receiver_count)
        if single is None:
            return None
        literal_type, index, kw_name = single
        matched: list[FunctionName | MethodName] = []
        for value in candidates:
            if kw_name is not None:
                param: Optional[TypeName] = value.arg_types_dict.get(kw_name)
            else:
                # 形参表与_exact_args_match同一扣法（形参表不含接收者；静态方法
                # 本就不含），请求带接收者（has_receiver=True）时实参下标整体
                # 右移一位——静态方法与动态方法在同一份"含接收者"的请求下都对齐
                if isinstance(value, MethodName) and not value.is_static:
                    declared: list[TypeName] = list(value.type.args[1:])
                else:
                    declared = list(value.type.args)
                offset: int = 1 if has_receiver is True else 0
                pos: int = index - offset
                param: Optional[TypeName] = declared[pos] if 0 <= pos < len(declared) else None
            if param is not None and same_arithmetic_type(param, literal_type):
                matched.append(value)
        return matched[0] if len(matched) == 1 else None

    def find_method(self, src_info: SourceInfo, cls_name: str, name: str, args: Optional[list[str]],
                    kwargs: Optional[dict[str, str]],
                    arg_type_objs: Optional[list[TypeName]] = None,
                    kwarg_type_objs: Optional[dict[str, TypeName]] = None) -> MethodName:
        """
        搜索一个方法，如果找到多个则会报错。
        src_info: 源代码信息。
        cls_name: 方法所在的类名。
        name: 方法名。
        args: 参数类型名称列表。
        kwargs: 关键字参数类型名称列表。
        arg_type_objs/kwarg_type_objs: 实参的类型对象（可选，见find_methods）。
        """
        if args is None:
            args = []
        if kwargs is None:
            kwargs = {}
        results = self.find_methods(cls_name, name, args, kwargs, arg_type_objs, kwarg_type_objs)
        if len(results) > 1:
            raise CompilerException("Ambiguous method symbol", src_info)
        if len(results) == 0:
            raise CompilerException("Function not found", src_info)
        return results[0]

    @staticmethod
    def _find_generic_method_template(cls: "ClassName", name: str,
                                      arg_types: list[TypeName]) -> Optional[MethodName]:
        """查找"请求即其定义处形参表"的泛型方法模板（见.ai_changes/0.1/210二.12）。

        cls: 方法所属的类；
        name: 裸方法名（不含重载序号）；
        arg_types: 请求中的形参类型（方法定义的查找为"接收者+声明形参表"，
            静态方法的查找可能不带接收者）；
        return: 匹配的模板方法，没有时返回None。

        泛型方法的模板在类的方法表中以空元组登记，既不参与按参数个数的筛选，
        其形参表中的泛型参数又是可转换为任何类型的（见GenericArgument.
        convertible_to），按形参表的查找因而会命中同名的普通重载——如
        `fn wrap::<U>(U x)`与`fn wrap(string x)`并存时，前者的定义会被解析成
        后者（见.ai_changes/0.1/210二.12）。模板定义处的请求是它的声明形参表，
        形参表中的泛型参数是方法自身的泛型参数，据此与普通重载区分：要求请求
        与声明形参表逐名相同，且其中至少一处是方法自身的泛型参数。
        """
        for (m_name, _), method in cls.methods.items():
            if m_name != name or not method.is_generic:
                continue
            declared: list[TypeName] = method.type.args
            if len(arg_types) not in (len(declared), len(declared) + 1) or len(declared) == 0:
                continue
            # 静态方法没有接收者，而方法定义的查找一律带上类名，故两种对齐都要接受
            requested: list[TypeName] = arg_types[len(arg_types) - len(declared):]
            own_names: set[str] = set(method.own_generic_args)
            if not all(declared[i].name == requested[i].name and
                       (declared[i].name not in own_names or isinstance(requested[i], GenericArgument))
                       for i in range(len(declared))):
                continue
            if any(declared[i].name in own_names for i in range(len(declared))):
                return method
        return None

    def find_methods(self, cls_name: str, name: str, args: list[str], kwargs: dict[str, str],
                     arg_type_objs: Optional[list[TypeName]] = None,
                     kwarg_type_objs: Optional[dict[str, TypeName]] = None,
                     has_receiver: Optional[bool] = None) -> list[MethodName]:
        """
        搜索符合条件的所有方法。
        cls_name: 方法所在的类型名。
        name: 函数名。
        args: 参数类型名称列表。
        kwargs: 关键字参数类型名称列表。
        arg_type_objs/kwarg_type_objs: 实参的类型对象（可选）：调用点已持有类型对象
            时（见AttrOp._arg_type_objs）直接使用，不再按类型名查符号表。类型名是
            前端命令给出的内部写法（如元组的viola$collections$Tuple$viola$lang$int32$
            viola$lang$string、数组的viola$lang$int32$$array），按名查表会报出
            "Type Tuple.viola.lang.int32.viola.lang.string not found"这样含内部
            名称的报错，而调用点本可以给出源码形式（见.ai_changes/0.1/203二.5）。
        has_receiver: 请求的args是否以接收者开头（见_exact_args_match与开发疑问
            记录238五的静态重载缺陷）。调用点知道自己的实参表形状，应显式给出；
            None时维持既有的"两个窗口都试"行为。
        """
        orig_cls_name: str = cls_name
        cls_name = self.clean_namespace(cls_name)
        if (cls_name, None) not in self.symbols and (orig_cls_name, None) in self.symbols:
            cls_name = orig_cls_name
        cls = self[cls_name, None]
        # 含$的名字是编译器生成的名称（如泛型方法实例的自身名tagged$_0$_0$_0），
        # 它们就是类的方法表中的键（见ClassName.get_generic_method），
        # 不能经clean_namespace把$替换为.，否则会被破坏成"tagged._0._0._0"而失配
        name = name if "$" in name else self.clean_namespace(name)
        # 含$$的名字是编译器生成的组合类型C名（如数组viola$lang$int$$array），
        # 不能经clean_namespace把$替换为.，否则会被破坏成"int..array"
        args = list(map(lambda x: x if "$$" in x else self.clean_namespace(x), args))
        # 关键字实参：kwargs.items()的元素是(key, value)元组，map只传一个参数，
        # 故lambda不能写成两个形参（原先写作lambda k, v: ...，任何带关键字实参的
        # 方法调用都会以TypeError: missing 1 required positional argument失败，
        # 见.ai_changes/0.1/200）
        kwargs = {mangle_bare_c_name(k): (v if "$$" in v else self.clean_namespace(v))
                  for k, v in kwargs.items()}
        # 关键字名与形参名同样改名对齐：形参名是C关键字时arg_names/arg_types_dict/
        # default_params都按改名后的C名登记（见mangle_c_keyword与.ai_changes/0.1/209二.7），
        # 用户书写的关键字实参名按名匹配时须与之对齐
        if not isinstance(cls, ClassName):
            raise CompilerException(f"{cls_name} is not a class", self._src_info)

        def lookup_type(type_name: str) -> TypeName:
            """解析方法查找用的类型名。

            泛型类的方法查找可能使用该类的泛型参数名（如Array::<T>的T）；
            此时泛型参数不在符号表中（类声明结束后已被移除），
            按泛型参数构造类型名即可。泛型类的实例上同理：成员签名中的
            泛型参数名按实例来源的泛型类（模板）的参数名解析（.ai_changes/0.1/102）。
            """
            try:
                return self[type_name, None]
            except CompilerException:
                generic_names: Optional[list[str]] = cls.generic_args_str
                if generic_names is None and cls._generic_origin is not None:
                    # 实例化的泛型类：退回到模板的泛型参数名
                    generic_names = cls._generic_origin.generic_args_str
                if generic_names is not None and type_name in generic_names:
                    return GenericArgument(self._src_info, type_name)
                raise

        # 调用点给出类型对象时直接取用（按类型名查表会因内部名称而失败或报出
        # 含内部名称的错误，见本方法的docstring）；只在其与类型名一一对应时取用
        use_objs: bool = arg_type_objs is not None and len(arg_type_objs) == len(args)
        arg_types: list[TypeName] = list(arg_type_objs) if use_objs else list(map(lookup_type, args))
        kwargs_types: dict[str, TypeName] = dict(map(
            lambda x: (x, kwarg_type_objs[x] if kwarg_type_objs is not None and x in kwarg_type_objs
                       else lookup_type(kwargs[x])),
            kwargs.keys()))
        # 泛型方法的模板（方法自身声明了泛型参数，在类的方法表中以空元组登记，
        # 见ClassName.add_method）不参与按形参表的匹配：其形参表中的泛型参数可
        # 转换为任何类型（见GenericArgument.convertible_to），而模板又匹配不上
        # 参数个数，请求因而会落到同名的普通重载上（见.ai_changes/0.1/210二.12）。
        # 模板定义处的查找请求恰是它的声明形参表（见SqDef.__init__），故先按它匹配
        template: Optional[MethodName] = SymbolTable._find_generic_method_template(cls, name, arg_types)
        if template is not None:
            return [template]
        methods = dict(filter(lambda x: x[0][0] == name, cls.methods.items()))
        methods = dict(filter(lambda x: len(x[0][1]) >= len(arg_types), methods.items()))
        methods = dict(filter(lambda x: all(map(lambda i: arg_types[i].convertible_to(x[0][1][i], self.symbols),
                                                range(len(arg_types)))), methods.items()))
        # 关键字实参的名字必须出现在该重载的形参表中，且其类型可转换。
        # 原先直接取arg_types_dict[y]：形参表中没有该名字时以KeyError失败
        # （如同名构造函数的另一个重载没有该形参，见.ai_changes/0.1/202二.5），
        # 而不是把该重载过滤掉
        # 关键字实参的类型转换判定与位置实参同一方向（实参->形参，见.ai_changes/0.1/
        # 239/238.txt二.7：与find_functions上方的同一修正；原先的"形参->实参"方向
        # 会把"子类实参按关键字传给基类形参"整条判否——同一实参按位置传可以、
        # 按关键字传报"Method not found"，实测`h.take(a = 狗实例)`，见探针
        # scratch_M239/main/kwdir）。原先为枚举加的"基于类型一并放行"旁路（237二.5）
        # 随之删除：枚举转其基于类型在实参->形参方向本就为真。
        methods = dict(filter(
            lambda x: all(
                y in x[1].arg_types_dict and
                kwargs_types[y].convertible_to(x[1].arg_types_dict[y], self.symbols)
                for y in kwargs_types.keys()
            ),
            methods.items()))
        # 实参个数校验：未被实参（位置或关键字）覆盖的形参必须带有默认值，
        # 否则生成的C调用会因实参个数不足而由gcc报错（见.ai_changes/0.1/99）
        methods = dict(filter(
            lambda x: all(
                name in kwargs or name in x[1].default_params
                for i, name in enumerate(x[1].arg_names) if i >= len(arg_types)
            ),
            methods.items()
        ))
        # 同签名的覆写条目按"接收者最派生者胜"收窄（见.ai_changes/0.1/243五·4）：
        # 派生类的表里同时有它自己定义的与从父类复制来的同身份方法（见240五/D6），
        # 位置实参的精确匹配恰好只认前者，关键字路径（positional_trivial，见
        # _prefer_exact_types）却可能让两者并列而报Ambiguous method call。
        methods = SymbolTable._prefer_most_derived_receiver(list(methods.values()))
        # 参数数量精确匹配优先（与find_functions的arity_matches同一规则，见
        # .ai_changes/0.1/267五·E3）：形参个数恰等于"位置实参+关键字实参"覆盖的
        # 个数的重载，优先于依靠默认参数接收该调用的重载。`pick(int32 x)`与
        # `pick(int32 x, int32 y = 2)`下`c.pick(x = 3)`两个候选都成立，
        # 改前报`Ambiguous method call`，而自由函数的同形调用选单参数重载。
        # 接收者在实例方法的声明类型里占一个形参位置，arg_types（动态窗口）
        # 与kwargs_types的个数和恰与声明个数同口径。
        covered_length: int = len(arg_types) + len(kwargs_types)
        arity_exact: list[MethodName] = [
            m for m in methods if len(m.type.args) == covered_length]
        if len(arity_exact) > 0:
            methods = arity_exact
        # 形参类型精确匹配优先：基本数据类型之间彼此都可转换，按转换判定会同时
        # 命中多个重载（int32实参同时匹配method(int)与method(double)），故精确
        # 匹配的重载优先于需要转换的重载（与find_functions的重载解析规则一致，
        # 见.ai_changes/0.1/204五）。关键字实参一并参与精确匹配（见.ai_changes/0.1/
        # 238一.46：改前只看位置实参，`p.pick(v = 3)`在int32/int64两个重载下
        # 报Ambiguous method call）
        # 形参类型精确匹配优先（含"单实参字面量"层，见_prefer_exact_types与
        # .ai_changes/0.1/44二.5）
        return list(SymbolTable._prefer_exact_types(
            methods, tuple(arg_types), kwargs_types, has_receiver))

    @staticmethod
    def _prefer_most_derived_receiver(methods: list["MethodName"]) -> list["MethodName"]:
        """同一虚方法身份的多个条目里只保留定义在**最派生**类上的那个。

        派生类的继承合并把父类那份同签名方法一并留在表里（见.ai_changes/0.1/240五/D6
        与ClassName的方法表合并处）：`Derived.mm(int32)`覆写`Base.mm(int32)`时，
        Derived的表里有两条。位置实参的精确匹配按"接收者类型逐名相同"只会认前者，
        但**关键字调用**（没有位置实参、positional_trivial为真）会让两条并列，
        `d.mm(v = v)`因而报`Ambiguous method call: Derived.mm`——同一个调用写成
        位置形式却正常（见.ai_changes/0.1/243五·4，探针x06a）。

        判据与合并处的去重一致：`virtual_identity`（方法名＋不含接收者的形参类型）
        相同才算同一身份；两条候选的定义类之间存在派生关系时，保留定义在更派生
        类上的那条（"自身定义优先于继承"的同一口径，见手册"多态"一节）。静态方法
        用同一条判据（比较的是定义类）——静态方法不参与虚分派，但"派生类自己定义
        的同名方法优先于继承来的"同样成立。
        """
        if len(methods) <= 1:
            return methods

        def shadowed(method: "MethodName") -> bool:
            return any(other is not method
                       and other.virtual_identity == method.virtual_identity
                       and _class_receiver_derives_from(other.cls, method.cls)
                       for other in methods)

        kept: list["MethodName"] = list(filter(lambda m: not shadowed(m), methods))
        return kept if len(kept) > 0 else methods

    def get_all_to_instantiate_symbols(self, src_info: SourceInfo,
                                       symbol: ClassName | FunctionName) -> list[tuple[TypeName, ...]]:
        """
        获取符号的所有实例化对象。
        """
        result: list[tuple[TypeName, ...]] = self._generic_table.get_all_to_instantiate_symbols(
            src_info, symbol)
        # 本符号表即将为这些实例生成定义：类型实参中的类类型须登记进来
        # （见_register_instance_type_classes）。
        for t in result:
            self._register_instance_type_classes(t)
        return result

    def get_counter(self) -> str:
        """获取匿名符号计数（编译器临时量的名字，见COMPILER_TEMP_PREFIX）。

        取出的名字形如`$$_38`，按前缀即可被判定为"可提升到函数体作用域的临时量"
        （见statement._is_hoistable_declaration与is_compiler_temp_name）：调用结果
        临时量、多返回值调用的返回槽位与元组、除数物化/异常快照等都由它取名。
        """
        result: str = f"{COMPILER_TEMP_PREFIX}_{self._counter}"
        self._counter += 1
        return result

    def get_mark_counter(self) -> str:
        """
        获取调试标记的占位名（按符号表独立编号）。

        若改用进程内的全局计数器，编号会随并行编译的线程交错变化，使同一
        工程的连续编译产出不同文本（见.ai_changes/0.1/117），故编号按符号表
        （即按模块）分配；再冠以符号表序号，使不同符号表在同一编译单元中
        也不会重名（泛型实例可能以调用方的符号表生成、却写入定义方的文件，
        见.ai_changes/0.1/123）。该名称只是占位名，写出时会按编译单元统一
        重编号为 $$_MARK_0..$$_MARK_N（见statement.renumber_marks）。
        """
        result: str = f"$$_MARK_{self._mark_table_index}_{self._mark_counter}"
        self._mark_counter += 1
        return result

    def resolve_type_name(self, type_str: str) -> Optional[TypeName]:
        """按类型字符串解析类型，解析不了时返回None。

        与源码中写出的类型同一条解析路径（_TypeNameParser）：基本类型与类类型
        按其名（C名亦可，见clean_namespace），元组/数组/函数类型用源形式，
        泛型类实例用"来源泛型类::<类型实参>"（见type_descriptor）。模块的注册
        记录据此重放（见.ai_changes/0.1/200二.7）。
        """
        if type_str.startswith(GenericMethodMarker.DESCRIPTOR_PREFIX):
            # 泛型方法的实例化请求标记（见GenericMethodMarker）：名称是内部的
            # 组合形式，类型分析器解析不了，按前缀还原即可
            return GenericMethodMarker(
                self._src_info, type_str[len(GenericMethodMarker.DESCRIPTOR_PREFIX):])
        try:
            return self._type_name_parser.parse(self._src_info, type_str)
        except CompilerException:
            return None

    def _check_type_args_count(self, kind: str, name: str, declared_counts: list[int],
                               given: int) -> None:
        """校验类型实参的个数与声明处的类型参数个数一致（见.ai_changes/0.1/203一.10）。

        kind: 符号的种类名（Class/Function等）；name: 符号在源码中的名称；
        declared_counts: 各同名声明所声明的类型参数个数（空表表示非泛型）；
        given: 使用处给出的类型实参个数。
        实例化的入口都可能被直接调用（泛型类的实例、泛型函数的实例由调用点解析），
        若在入口处不校验，后面的实例化表会按给出的实参依次配对：多给的实参被静默
        丢弃（如Pointer::<uint8, int32>按uint8取用），少给的则抛IndexError——
        原先只有个别路径报“个数不符”，其余路径根本不报错（见.ai_changes/0.1/203一.10）。
        报错位置用符号表当前的位置信息（即调用点），符号自身的行号在跨模块读入时
        已丢失。
        """
        if given in declared_counts:
            return
        raise CompilerException(
            type_args_count_message_any(kind, name, declared_counts, given), self._src_info)

    def _register_instance_type_classes(self, types: tuple[TypeName, ...]) -> None:
        """把类型实参中出现的类类型登记到本符号表（见.ai_changes/0.1/204五、216）。

        类型实参可以本身是别的泛型类的实例（如Box::<Box::<int>>）：内层实例的
        类型对象由解析该类型的符号表创建并登记（见get_generic_cls_instance），
        而实例的定义生成在定义泛型类的模块中——其实例化后的成员签名与成员变量
        （如Box::<T>的__new__形参v、成员value）引用内层实例的类型。定义模块的
        符号表中没有它时，成员声明会以
        "shapes.Box::<viola.lang.int32> is not defined."失败：跨模块的嵌套实例
        因而无法编译（同一模块内实例化时，内层实例恰好在同一张符号表中解析过，
        故此前只在跨模块时暴露）。

        类型实参也可以直接是**调用方模块**定义的类（如main中定义的Holder经
        `viola.util.array.Array::<Holder>`传入）：实例由定义该泛型类的模块生成
        （见.ai_changes/0.1/111、manual"泛型类"），调用方的类却只登记在调用方的
        符号表中，定义方生成实例的成员声明（如Array::<T>的`T[] data;`）与
        异步包装体的返回值解包语句同样会以
        "main.Holder is not defined."失败。故调用方提出的实例化请求被定义方
        合并时（见get_all_to_instantiate_symbols），把其实参中的类类型登记进
        定义方的符号表：实例的定义只在本模块生成，这就是它需要的类型环境。

        实例化在本符号表解析即表明本模块的生成代码会引用这些类型（解析方为
        调用点模块时同理），故随实例一并登记。指针类型（Pointer::<T>）的C表示
        是原始指针、元组与数组的结构体由编译器按需输出，都不需要登记
        （见SymbolTable.__contains__）。
        """
        classes: list[ClassName] = []
        for t in types:
            _collect_class_types(t, classes)
        for cls in classes:
            if isinstance(cls, (PointerTypeName, TupleTypeName, ArrayTypeName)):
                continue
            key_name: str = self._instance_type_class_key_name(cls)
            if (key_name, None) in self.symbols or (cls.name, None) in self.symbols:
                continue
            self.add_to_root(cls, key_name, None)
            # 该类的完整定义在它自己模块的头文件里，而本模块与那个模块之间没有
            # import关系：登记下那个模块，写出.c时补上#include（见.ai_changes/0.1/216）
            self._record_instance_type_arg_module(cls)

    def _record_instance_type_arg_module(self, cls: ClassName) -> None:
        """登记本模块的.c需要其头文件的外部模块（见_register_instance_type_classes）。

        只登记**别的模块**定义的类：本模块定义的类其定义就在自己的头文件里；
        无需import的命名空间（viola.lang、viola.collections等，其类型由运行库
        头文件提供）同样不需要。命名空间路径即模块在输出目录中的相对路径
        （见SymbolTable.__init__的namespace推导，与FromImportDef对运行库模块
        生成的#include同形），写出时据此生成#include。

        泛型实例（编译器生成的类）的命名空间为空：它的结构体与实现由**定义该
        泛型类的模块**生成，该模块由实例的来源模板给出（见GenericTable.
        get_cls_instance）。嵌套实例（如Array::<Box::<Holder>>里内层的
        Box::<Holder>）因而同样能定位到Box所在模块。
        """
        target: ClassName = cls
        if len(target.namespace) == 0:
            origin: Optional[ClassName] = getattr(target, "_generic_origin", None)
            if origin is None:
                return
            target = origin
        ns: tuple[str, ...] = tuple(map(lambda x: x.name, target.namespace))
        if len(ns) == 0:
            return
        if target.raw_name.startswith(self._namespace_without_import):
            # 本模块的类，或无需import的命名空间下的类
            return
        self._instance_type_arg_module_ns.add(ns)

    def instance_type_arg_module_namespaces(self) -> list[tuple[str, ...]]:
        """本模块的.c需要额外引入的其他模块的命名空间（排序，见_record_instance_type_arg_module）。

        路径按命名空间给出（如"main"→"main.vla.h"），与FromImportDef生成的
        #include同形：相对输出目录解析（C编译带-I<输出目录>）。
        """
        return sorted(self._instance_type_arg_module_ns)

    def _instance_type_class_key_name(self, cls: ClassName) -> str:
        """获取类型实参中的类类型在本符号表中的登记名。

        与_read_class_decl登记类时取的键规则一致：本模块定义的类（及无需import
        的命名空间下的类）按裸名登记，其他模块的类按其限定名（raw_name，点号
        形式）登记。__contains__按C名查表时经clean_namespace剥去本模块（及
        无需import的命名空间）的前缀（见SymbolTable.__contains__），命中的正是
        这里的两种键之一：调用方的类（如main$Holder）在定义方（如viola.util.array）
        表中查的键是"main.Holder"，而同一模块内的类（如main$Holder在main表中）
        查的键是剥去前缀后的裸名。
        """
        return cls.self_name if cls.raw_name.startswith(self._namespace_without_import) \
            else cls.raw_name

    def get_generic_cls_instance(self, class_name: ClassName, t: tuple[TypeName, ...]) -> ClassName:
        """
        获取泛型类的实例化对象。
        """
        declared: list[str] = class_name.generic_args_str
        # 类名按用户视角的源码写法给出（见display_type_name与.ai_changes/0.1/230五.16）：
        # 原先取source_name，本模块的类因此显示成`main.Pair`
        self._check_type_args_count("Class", display_type_name(class_name, self),
                                    [len(declared)] if declared is not None else [], len(t))
        cls = self._generic_table.get_cls_instance(class_name, t)
        # 显式写出该类型（源码类型解析、实例的定义生成都经本入口）：此前因
        # 自嵌套而只登记了类型的壳在此就地补齐成员（见.ai_changes/0.1/240五/D1）。
        # 模板代码的实例化过程（见template_instantiation_scope）不补齐：那里的
        # 类型引用只是提及该类型，补齐会让更深一层的方法体再要求再深一层，
        # 编译层层展开不终止；壳就此保持壳状态，其成员查找按未实例化报出
        if _template_instantiation_depth() == 0:
            cls = self._generic_table.fill_instance_on_demand(class_name, t)
        if type_args_are_fully_concrete(t) \
                and not getattr(cls, "is_unexpanded_shell", False):
            # 具体类型实参且**不是壳**才注册实例化请求（含"实参本身不能是
            # 伪实例"，如Box::<Box::<T>>，见type_args_are_fully_concrete）：
            # 实例的定义只能在定义该泛型类的模块中生成（本模块的泛型定义表中
            # 没有它），由Project.finish的不动点迭代把请求交给定义方
            # （见.ai_changes/0.1/111）。壳（自嵌套泛型族的更深层，见get_cls_instance）
            # 是有意不展开的：注册请求会让不动点迭代把它当具体实例生成出C
            # 定义，而该层的方法签名又要求更深一层，注册记录随缓存跨轮存活，
            # 每次编译都比上次多展开一层，同一工程的产物不再稳定
            # （见.ai_changes/0.1/240五/D1的产物一致性要求）。壳被显式写出而补齐
            # （上面的fill_instance_on_demand）之后不再是壳，请求在此正常登记。
            with _GENERIC_REGISTRY_LOCK:
                _GENERIC_CLS_INSTANCE_REQUESTS.setdefault(class_name.name, set()).add(t)
            # 请求同样记在本模块名下：本模块被跳过时要据其注册记录重新提出请求
            # （见.ai_changes/0.1/200二.7）
            _record_instance_request(class_name.name, t, True)
        if (cls.self_name, None) not in self.symbols:
            self.add_to_root(cls, cls.self_name, None)
        # 类型实参中本身的类类型（如Box::<Box::<int>>的内层实例）随实例一并
        # 登记（见_register_instance_type_classes）
        self._register_instance_type_classes(t)
        # 泛型方法不在泛型函数表内登记：其C名由ClassName.get_generic_method按
        # 实例序号给出（见.ai_changes/0.1/210二.12）。原先此处遍历实例类的方法并把
        # 泛型方法登记为泛型函数，但泛型方法按类实例化，与泛型函数的实例表无关；
        # 且MethodName.kw_type为METHOD，登记前按表查找会直接抛内部异常
        return cls

    def get_generic_func_instance(self, func_name: FunctionName, t: tuple[TypeName, ...]) -> FunctionName:
        """
        获取泛型函数的实例化对象。
        """
        self._check_type_args_count("Function", func_name.source_name,
                                    self._generic_table.func_arg_counts(func_name), len(t))
        if type_args_are_fully_concrete(t):
            # 仅具体类型实参注册为实例化请求；泛型参数实参（泛型函数体内的
            # 递归调用）为伪实例，不产生定义；实参本身是伪实例的
            # （如Box::<Box::<T>>）同样不产生定义
            # （见type_args_are_fully_concrete）
            with _GENERIC_REGISTRY_LOCK:
                _GENERIC_FUNC_INSTANCE_REQUESTS.setdefault(func_name.name, set()).add(t)
            # 请求同样记在本模块名下（见.ai_changes/0.1/200二.7）
            _record_instance_request(func_name.name, t, False)
        # 类型实参中本身的类类型随实例一并登记（与get_generic_cls_instance同理，
        # 见_register_instance_type_classes）
        self._register_instance_type_classes(t)
        # 符号表一并交给泛型表：伪实例的"待定"默认形参在实例化时要按它查具体实例
        # （见PseudoDefaultParamName）
        return self._generic_table.get_func_instance(func_name, t, self)

    def get_generic_method_instance(self, caller: ClassName, method_name: str,
                                    t: tuple[TypeName, ...],
                                    ) -> tuple[MethodName, Optional[tuple[str, tuple[TypeName, ...]]]]:
        """解析一次泛型方法调用（`obj.method::<T1, ...>(...)`）。

        caller: 调用点的接收者类型；
        method_name: 方法名（可含重载序号）；
        t: `::<...>`中给出的类型实参。
        return: (目标方法, 延迟解析信息)。类型已完全确定时返回的是具体实例
            （C名含实例序号，序号取自全局实例序号表，定义方模块据此生成同一函数），
            同时把实例化请求交给定义该类的模块，延迟解析信息为None；类型尚含泛型
            参数时返回伪实例，延迟解析信息为(裸方法名, 类型实参)，调用点据此在
            实例化时按具体类型重新解析（见AttrOp.generic_method_info）。
        """
        caller: ClassName
        if caller.is_generic_instance:
            # 泛型类实例上的方法：类的方法表已是模板实例化后的副本，
            # 方法自身的泛型参数仍在（见MethodName.instantiation）
            class_args: tuple[TypeName, ...] = tuple(caller._generic_actual_args)
        elif caller.is_generic:
            # 泛型类模板（如泛型类的方法体内调用本类的方法）：类的泛型参数
            # 尚未确定
            class_args = tuple(caller.generic_args)
        else:
            class_args = ()
        bare_name: str = strip_trailing_overload_suffix(method_name)
        template: Optional[MethodName] = caller.find_generic_method(bare_name, len(t))
        if template is None:
            # 同名泛型方法存在但声明的类型参数个数与本次给出的不同：给出同名声明的
            # 各个个数（原先只报“未找到”，用户无从知道该给几个，见.ai_changes/0.1/203一.13）
            raise CompilerException(
                type_args_count_message_any(
                    "Method", f"{display_type_name(caller, self)}.{bare_name}",
                                            caller.generic_method_arg_counts(bare_name), len(t)),
                self._src_info)
        if template.is_abstract and not template.is_static:
            # 通过**接口/抽象类**的静态类型调用泛型方法：泛型方法没有虚表槽位，
            # 按静态类型直接调用声明所在类——而该声明没有函数体，实例化出来的
            # 是一个空体（返回值保持零值：字符串空串、数值0、对象NULL）。改前
            # 静默给出零值（探针agExpl267/iface_gen：接口与抽象类两种接收者上
            # 三种具体类型实参全部零值，实现从未执行；见.ai_changes/0.1/267五·E2）。
            # 与"泛型方法仍按变量的静态类型调用"的口径一致，这里在调用点报错：
            # 要么经具体类类型调用，要么给抽象声明写函数体。
            # **静态**方法不在本判据内：接口/抽象类的静态方法按规则必须有函数体
            # （静态抽象方法在声明处就被拒绝），静态分派调用的是真实实现。
            caller_text: str = display_type_name(caller, self)
            raise CompilerException(
                f"Method {caller_text}.{bare_name} is abstract and generic: a generic "
                f"method is called by the static type of its receiver, and the static "
                f"type {caller_text} has no implementation to call (call it through a "
                f"concrete class type, or give the abstract method a body).",
                self._src_info)
        if any(isinstance(x, GenericArgument) for x in (*class_args, *t)):
            # 符号表一并交给伪实例的默认形参占位（见PseudoMethodDefaultParamName）：
            # 实例化时要按它查具体实例
            return caller.get_pseudo_generic_method(template, t, self), (template.bare_name, t)
        inst: MethodName = caller.get_generic_method(template, t)
        # 具体实例的定义生成在定义该类的模块中：请求经泛型类请求通道交给定义方
        # （见ClassDef.instantiation对GenericMethodMarker的分派）。类型实参为
        # "类的实参+方法的实参"，标记自身的名称给出模板（模板类与模板方法）
        template_method: MethodName = template._generic_template
        marker: GenericMethodMarker = GenericMethodMarker.create(
            self._src_info, template_method.cls.name,
            GenericMethodMarker.method_key_of(template_method.bare_name,
                                              len(template_method.own_generic_args)))
        request: tuple[TypeName, ...] = (marker, *class_args, *t)
        with _GENERIC_REGISTRY_LOCK:
            _GENERIC_CLS_INSTANCE_REQUESTS.setdefault(template_method.cls.name, set()).add(request)
        # 请求同样记在本模块名下：本模块被跳过时要据其注册记录重新提出请求
        # （见.ai_changes/0.1/200二.7）
        _record_instance_request(template_method.cls.name, request, True)
        return inst, None

    @property
    def namespace(self) -> list[NamespaceName]:
        """
        获取符号表的命名空间。
        """
        return self._namespace

    @classmethod
    def read_from(cls, path: str) -> "SymbolTable":
        """
        读取符号表文件，并创建符号表。符号表文件格式如下：
        ```
        <源文件路径>
        <工作目录>
        ---
        <符号1>
        ---
        <符号2>
        ---
        <......>
        ```
        path: 符号表文件的路径。
        """
        with open(path, "r", encoding=COMPILER_PARAMS["encoding"]) as f:
            symbol_table_text: str = f.read()
        data: list[str] = symbol_table_text.split("---")[:-1]
        metadata: list[str] = data[0].split("\n")
        self = cls(metadata[0], metadata[1])
        cache_path: str = path[:-len(SYMBOL_TABLE_POSTFIX)] \
            if path.endswith(SYMBOL_TABLE_POSTFIX) else path
        imports_path: str = cache_path + IMPORTS_POSTFIX
        imports: Optional[dict[str, str]] = read_import_cache(
            imports_path, path, symbol_table_text)
        if imports is None:
            # 缺少/截断/与符号表不属同一代的导入缓存会让声明按错误的可见命名空间
            # 重放；调用方按缓存未命中重新解析（见utils.import_cache）。
            raise FileNotFoundError(imports_path)
        # 读条目发生在命令流执行之前，此刻导入定义还没构造——而**本模块自己的**
        # 声明（父类、形参、字段的类型）会引用被导入模块的类型（如
        # `from base import A;` 之后的 `class B extends A`）。导入表由前端与
        # 符号表同一次写出（.vlaimports，键为裸名、值为限定名），这里据此先把
        # "直接导入过的命名空间"登记上，使那些声明照常解析
        # （见.ai_changes/0.1/230二.3；文件不完整时按缓存未命中处理）
        self._visible_imported_namespaces |= _read_imported_namespaces(imports)
        # 导入表的裸名/别名映射（见_read_import_names与.ai_changes/0.1/253二.5）
        self._import_names.update(_read_import_names(imports))
        # 通配导入歧义（见_read_ambiguous_imports）：字面量阶段只记录，真正以
        # 裸名解析且查不到内层绑定时才报（.ai_changes/0.1/249二.12）
        self._ambiguous_imports.update(_read_ambiguous_imports(imports))
        # 预扫描趟：先把本模块与导入符号表中的类对象建好并登记，再读条目（见
        # _pre_register_class_items与.ai_changes/0.1/46二.7(a)）。条目按源码顺序读入，
        # 而成员类型/方法签名可以引用**本模块或导入模块之后才声明**的类，没有
        # 这一趟就报"Type X not found"。别名条目早有同类处理（见下面的
        # _pending_aliases），那里只能事后补解析；类的成员类型必须在建有属性的
        # 当时就是同一个类对象，故改为提前登记。
        self._pre_register_class_items(data[1:])
        # 读条目期间的名称解析属于编译器内部（见internal_resolution）：条目里
        # 的签名会引用"本模块没导入、但被导入模块引用到"的类型（传递依赖），
        # 那些名字对源码不可见，编译器自己必须解析得动
        for item in data[1:]:
            if not item.strip():
                continue
            foreign: bool = self._item_is_foreign(item)
            self._reading_own_entry = not foreign
            try:
                if foreign:
                    # 别的模块的条目（经import或传递依赖复制进来）：其签名会引用
                    # "本模块没导入、但那个模块自己用得到"的类型，按内部解析处理
                    with self.internal_resolution():
                        self._read_item(item)
                else:
                    # 本模块自己的声明：条目的类型名按用户视角解析（见is_source_visible），
                    # 未导入模块的类型名照旧解析不到
                    self._read_item(item)
            finally:
                self._reading_own_entry = False
        # 接口抽象方法副本的去重还要覆盖"本类没有声明任何方法"的情形（见
        # drop_shadowed_interface_method_copies与.ai_changes/0.1/261五·D5）：
        # _read_method_decl里每次登记后都会去重，但方法条目一个都没有的类
        # （`class Sub extends Base impl I {}`，实现由祖先提供）不会触发——
        # 继承来的实现与接口副本并存时，`obj.method`取值会报
        # "multiple overloads"。此处对全部类对象再跑一次（幂等）。
        seen_classes: set[int] = set()
        for scope in self._symbols:
            for symbol in scope.values():
                if not isinstance(symbol, ClassName) or len(symbol.interfaces) == 0:
                    continue
                if id(symbol) in seen_classes:
                    continue
                seen_classes.add(id(symbol))
                symbol.drop_shadowed_interface_method_copies()
        # 全部条目读入后补出编译器生成的析构方法（见_register_auto_destructors）
        self._register_auto_destructors()
        # JSON是显式选择的标准库能力：导入viola.util.json的模块中，普通类会在
        # 后端生成$serialize/$deserialize及源码可调用的toJsonValue/fromJsonValue。
        # 放在所有CLASS/METHOD条目之后，确保字段、继承关系和用户构造器签名均完整。
        self._register_auto_json_methods()
        # 全部条目读入后解析本模块的类型别名：指向本模块之后才定义的类型的别名
        # 同样可以解析，指向未知类型的别名在此报出（见.ai_changes/0.1/157）
        for alias in self._pending_aliases:
            # 报错位置指向别名声明处：待解析的别名在全部条目读完后才校验，
            # 此刻_src_info停在别处（实测会报line 0 col 0，见.ai_changes/0.1/
            # 263五·D14）
            self._src_info = alias.src_info.copy()
            self._resolve_alias(alias)
        self._pending_aliases.clear()
        self.add(FunctionName(
            self._src_info,
            self.namespace,
            "__global__",
            FunctionTypeName(self._src_info, [], []),
            [],
            [],
            False
        ), "__global__", [])
        return self

    def _register_auto_json_methods(self) -> None:
        """为显式启用JSON的普通类登记编译器生成的方法。

        CLASS条目先给字段，METHOD条目随后才给构造器/用户方法；故在整张符号表
        读完后补签名。导入方也按同一判据补出方法声明，使调用点可见。定义方的
        ClassDef据这些标记输出实现。JSON模块本身不参与自序列化。

        wrapper/unsafe/cpart类与泛型类模板不自动生成：前者涉及手动资源管理，
        后者的字段签名尚未具体化。
        """
        if "viola.util.json" not in self._visible_imported_namespaces:
            return
        if self._namespace_name == "viola.util.json":
            return
        json_value: Optional[ClassName] = next(
            (value for value in self.symbols.values()
             if isinstance(value, ClassName)
             and value.raw_name == "viola.util.json.JsonValue"),
            None)
        if json_value is None:
            return

        classes: list[ClassName] = []
        seen_classes: set[int] = set()
        for value in self.symbols.values():
            if not isinstance(value, ClassName) or id(value) in seen_classes:
                continue
            seen_classes.add(id(value))
            # 不能仅因调用方import JSON就改写传递/外部类的符号表：其定义模块未必
            # 生成了对应C实现。自动实现只由声明类的模块启用；外部类的JSON能力须由
            # 其定义模块显式import viola.util.json。
            if value.is_foreign or tuple(value.namespace) != tuple(self._namespace):
                continue
            if value.is_generic or value.is_c_part or value.is_wrapper or value.is_unsafe:
                continue
            if value.namespace and ".".join(part.name for part in value.namespace) == "viola.util.json":
                continue
            if value.self_name == "object" or not value.has_vtable_property:
                continue
            classes.append(value)

        def has_own_signature(cls: ClassName, name: str, is_static: bool,
                              args: list[TypeName]) -> bool:
            return any(
                method.bare_name == name and method.cls.name == cls.name
                and method.is_static == is_static
                and tuple(method.type.args if is_static else method.type.args[1:]) == tuple(args)
                for method in cls.methods.values())

        def add_method(cls: ClassName, name: str, args: list[TypeName],
                       returns: list[TypeName], arg_names: list[str], ret_names: list[str],
                       is_static: bool, is_abstract: bool = False) -> None:
            method = MethodName(
                self._src_info, cls, name,
                FunctionTypeName(self._src_info, args, returns),
                is_abstract, is_static, arg_names, ret_names,
                Modifier.PRIVATE if name.startswith("$") else Modifier.PUBLIC,
                True)
            cls.add_method(name, method)
            method_key_args: tuple[TypeName, ...] = tuple(args) if is_static else (cls, *args)
            registered: MethodName = cls.methods[(name, method_key_args)]
            registered.is_auto_json_method = name
            key = f"{self.clean_namespace(cls.raw_name)}.{name}"
            # 符号表键与_read_method_decl一致：实例方法显式参数不含接收者。
            self.add(registered, key, args)

        for cls in classes:
            if not has_own_signature(cls, "toJsonValue", False, [UINT32]):
                add_method(cls, "toJsonValue", [UINT32], [json_value], ["depth"], ["result"],
                           is_static=False, is_abstract=cls.is_interface)
            if not has_own_signature(cls, "fromJsonValue", True, [json_value]):
                add_method(cls, "fromJsonValue", [json_value], [cls], ["value"], ["result"],
                           is_static=True)
            if not has_own_signature(cls, "fromJsonValue", True, [json_value, UINT32]):
                add_method(cls, "fromJsonValue", [json_value, UINT32], [cls],
                           ["value", "depth"], ["result"], is_static=True)
            if cls.is_interface:
                continue
            if not has_own_signature(cls, "$serialize", True, [cls, UINT32]):
                add_method(cls, "$serialize", [cls, UINT32], [json_value],
                           ["value", "depth"], ["result"], is_static=True)
            if not cls.is_abstract \
                    and not has_own_signature(cls, "$deserialize", True, [json_value, UINT32]):
                add_method(cls, "$deserialize", [json_value, UINT32], [cls],
                           ["value", "depth"], ["result"], is_static=True)

    def _register_auto_destructors(self) -> None:
        """为**未声明`__del__`的wrapper/unsafe类**补出`__del__`方法（读完条目后调用）。

        wrapper类与unsafe类的析构216起同样由编译器生成（见.ai_changes/0.1/216
        二.11(c)），但它们**可以**声明`__del__`（普通类不能，见_read_method_decl），
        而类的方法条目排在CLASS条目之后——读CLASS条目时看不到本类声明的`__del__`，
        在那里补会给"声明了`__del__`的类"也补一个、C名序号错位（实测
        `viola.os.Stat`的`__del__`由`$_0`变成`$_1`、链接失败）。故只在此处（全部
        条目读入后）补。

        补进**符号表**是必须的：只在ClassDef里补（不登记符号表）时，**跨模块**使用
        这类类会报`Method not found: <模块>.<类>.__del__()`（导入方读到的是本表，
        里面没有它），继承链也会在该级断开、其上各基类的体都不执行
        （见.ai_changes/0.1/218五）。
        """
        for (key_name, types), sym in list(self.symbols.items()):
            if types is not None or not isinstance(sym, ClassName) or sym.name.endswith("$$vtable"):
                # 类的虚函数表也以伪类登记（见_read_class_decl），它不是可实例化的
                # 类型：给它补__del__会让它的"方法类型"（以它为接收者）被当成普通
                # 函数类型输出typedef，与`extern ... $$vtable;`的变量声明冲突
                # （实测报"redefinition as different kind of symbol"）
                continue
            cls: ClassName = sym
            if not (cls.is_wrapper or cls.is_unsafe):
                # 普通类与内置类已在_read_class_decl里注册（见那里的说明）
                continue
            if any(m_name == "__del__" for m_name, _ in cls.methods.keys()):
                # 声明了自己的__del__（含`;`的原生声明）：不补
                continue
            del_method = MethodName(
                self._src_info, cls, "__del__", FunctionTypeName(self._src_info, [], []),
                False, False, [], [], Modifier.PUBLIC, True
            )
            del_method.is_auto_generated_destructor = True
            cls.add_method("__del__", del_method)
            self.add(del_method, key_name + ".__del__", [cls])
            # 本趟之前已建好的泛型实例也要有它：.vlasymtab由前端写出，前端不知道
            # 编译器补出的析构，实例的成员表是"当时模板方法表"的快照。典型形状：
            # 库模块声明`wrapper class Box::<T>`，使用方模块先读到库里某个函数的
            # 签名`-> (Box::<int32> r)`（成员表复制发生在此，模板已读完但析构
            # 尚未补出），之后在该模块里释放一个`Box::<int32>`局部量就报
            # `Method not found: lib.Box::<int32>.__del__()`（HEAD实测可复现，
            # 见.ai_changes/0.1/258五）。用**注册后**的方法补（add_method经set_cls
            # 重建、自身名已带重载序号`__del__$_0`）：实例方法的C名由"自身名+
            # 追加序号"拼出（如`Box__0$__del__$_0$_0`），用注册前的原始对象会
            # 少一层序号，与定义模块生成的析构名不符（链接/声明找不到）。
            registered_del: Optional[MethodName] = next(
                (m for (n, _), m in cls.methods.items() if n == "__del__"), None)
            if registered_del is not None:
                self._add_auto_destructor_to_instances(cls, registered_del)

    def _add_auto_destructor_to_instances(self, cls: ClassName, del_method: "MethodName") -> None:
        """把编译器补出的`__del__`补到早于本趟建好的泛型实例上（见_register_auto_destructors）。"""
        instances: dict[tuple[TypeName, ...], ClassName] = \
            self._generic_table._class_instances.get(cls, {})
        for type_args, instance in instances.items():
            if any(name == "__del__" for name, _ in instance._methods.keys()):
                continue
            generic_dict: dict[GenericArgument, TypeName] = {
                GenericArgument(self._src_info, name): arg
                for name, arg in zip(cls._generic_args or [], type_args)}
            instance.add_method("__del__", del_method.instantiation(
                f"{instance.name}${del_method.name}", generic_dict))

    def remove(self, name: str) -> None:
        """
        删除符号。
        """
        for i, sym in enumerate(self._symbols):
            self._symbols[i] = dict(filter(lambda x: x[0][0] != name, sym.items()))
        self._invalidate_symbols_view()

    def set_src_info(self, src_info: SourceInfo) -> None:
        """
        设置源代码信息。
        """
        self._src_info = src_info.copy()

    @property
    def symbols(self) -> dict[tuple[str, tuple[TypeName, ...] | None], NamedSymbol]:
        """
        获取符号字典（只读视图，见_SymbolsView与.ai_changes/0.1/225二.2(a)）。

        原先这里每次读取都把全部作用域合并成一个新dict（O(表大小)），而读取有
        数万次、份额随表增长，是编译期O(n²)的一项；现改为返回一个常驻视图：
        按名查逐层查作用域，需要整表的操作才合并并按写点失效缓存。
        """
        return self._symbols_view

    def _merged_symbols(self) -> dict[tuple[str, tuple[TypeName, ...] | None], NamedSymbol]:
        """合并全部作用域为一个dict（后加入的作用域覆盖先前的），带缓存。

        只有_SymbolsView的整表操作会用到；任一写点都会调用
        _invalidate_symbols_view使缓存失效，故缓存内容恒与现役作用域一致。
        """
        result: Optional[dict[tuple[str, tuple[TypeName, ...] | None], NamedSymbol]] = \
            self._merged_symbols_cache
        if result is None:
            result = {}
            for scope in self._symbols:
                result.update(scope)
            self._merged_symbols_cache = result
        return result

    def _invalidate_symbols_view(self) -> None:
        """使_SymbolsView的整表合并缓存失效（符号表的每一处写点都要调用）。

        写点共六处：__delitem__、add、add_to_root、add_scope、clear_temporaries、
        remove。按名查不经过该缓存，故只有keys/values/items等整表操作受影响。
        cpart字段映射缓存同样失效：泛型实例等新类可能在渲染期才登记，若沿用
        早先建立的表，实例体内的cpart按源码名写`_this->Foo`会缺`Foo$f`映射。
        """
        self._merged_symbols_cache = None
        self._c_part_field_map = None

    def _item_is_foreign(self, item: str) -> bool:
        """判断一条符号表条目是否属于**别的模块**（见read_from的可见性处理）。

        条目的第一行是种类，第二行（这里取`item_args[0]`）的首个记号是符号名：
        本模块自己的条目用裸名或"<本模块命名空间>."前缀书写，别的模块的条目一定是
        带点号的限定名。C名（含`$`、无点号）与未限定名都按本模块处理。

        判据取"最后一个点之前的部分**恰好**是本模块的命名空间"，而不是
        "以本模块命名空间开头"（见.ai_changes/0.1/231五）：本模块的命名空间是另一个
        模块的前缀时（如`viola.lang`与`viola.lang.exception`、`viola.os`与
        `viola.os.path`），后者会把**被导入模块内联进来的条目**（如
        `viola.lang.exception.ValueError`）误判成本模块自己的声明——那些条目的
        类型名（返回类型里的`ValueError`等）于是按用户视角解析而命中"未显式导入
        viola.lang.exception即不可见"的内置类，实测`stdlib_edge`全族8个变体都报
        `Type Exception not found: ...`。
        """
        lines: list[str] = [line for line in item.split("\n") if line.strip() != ""]
        if len(lines) < 2:
            return False
        head: str = lines[1].strip()
        name: str = head.split(" ")[0].split("%")[0]
        if "." not in name:
            return False
        return name.rsplit(".", 1)[0] != self._namespace_name

    def _read_item(self, item: str) -> None:
        """
        读取一个符号。每个符号的记载格式如下：
        ```
        <符号类型> <开始行>:<开始列>:<结束行>:<结束列>
        <符号信息>
        ```
        item: 符号的文本。
        """
        item_args: list[str] = item.split("\n")[1:]
        item_type_parts = item_args[0].split(" ")
        item_type: str = item_type_parts[0]
        if len(item_type_parts) > 1 and ":" in item_type_parts[1]:
            loc_str: list[str] = item_type_parts[1].split(":")
            loc_tuple: tuple[int, int, int, int] = int(loc_str[0]), int(loc_str[1]), int(loc_str[2]), int(loc_str[3])
            self._src_info.set_loc(*loc_tuple)
        item_args = item_args[1:]
        while len(item_args) < 5:
            item_args.append("")
        match item_type:
            case "BASE":
                self._read_base_type_def(item_args)
            case "FUNC" | "FUNCTION":
                self._read_func_decl(item_args)
            case "CLASS":
                self._read_class_decl(item_args)
            case "VAR":
                self._read_global_var_decl(item_args)
            case "METHOD":
                self._read_method_decl(item_args)
            case "ENUM":
                self._read_enum_decl(item_args)
            case "TYPE_ALIAS":
                self._read_type_alias_decl(item_args)

    @staticmethod
    def _split_qualified_name(name: str) -> tuple[list[NamespaceName], str]:
        """
        拆分点号限定的符号名，返回其命名空间与自身名。
        name: 点号限定的符号名。
        """
        parts: list[str] = name.split(".")
        return [NamespaceName(p) for p in parts[:-1]], parts[-1]

    @staticmethod
    def _symbol_kind_text(symbol: "NamedSymbol") -> str:
        """获取符号在报错文本中的种类名（用于"名字已被占用"的报错）。

        接口、类与枚举是同一等级的标识符，同名者不能共存于一个模块
        （见.ai_changes/0.1/202二.9）。原先一律报"Class X already exists."，
        后来者若是接口或枚举，用户无法从报错看出占用了名字的到底是什么。
        """
        if isinstance(symbol, EnumName):
            return "enum"
        if isinstance(symbol, TypeAliasName):
            return "type alias"
        if isinstance(symbol, ClassName):
            return "interface" if symbol.is_interface else "class"
        if isinstance(symbol, FunctionName):
            return "function"
        if isinstance(symbol, VariableName):
            return "variable"
        return type(symbol).__name__

    @staticmethod
    def _name_taken_message(declared_kind: str, name: str, existing: "NamedSymbol") -> str:
        """拼接"标识符重名"的报错文本（见_symbol_kind_text）。"""
        kind: str = SymbolTable._symbol_kind_text(existing)
        article: str = "an" if kind[:1] in "aeiou" else "a"
        return (f"{declared_kind} {name} can not be declared: the name is already used "
                f"by {article} {kind}.")

    def _read_base_type_def(self, item: list[str]) -> None:
        """
        读取基本数据类型。记载格式如下：
        ```
        <类型名称> <类型缩写>
        ```
        """
        item = item[0].split(" ")
        t = BaseTypeName(item[0], item[1])
        if (t, None) in self:
            raise CompilerException(f"Type {t.name} already exists.", self._src_info)
        self.add(t, item[0], None)

    @staticmethod
    def _is_valid_c_name(name: str) -> bool:
        """检查是否为合法的显式C名（C标识符，允许$作为命名空间分隔符）。"""
        if name == "":
            return False
        return all(char.isalnum() or char == "_" or char == "$" for char in name) and \
            not name[0].isdigit()

    @staticmethod
    def _canonical_generic_signature(
            arg_types: list[TypeName], generic_names: list[str]) -> tuple:
        """将泛型形参按声明位置规范化，用于检测仅参数名不同的重复重载。

        `fn f::<T>(T)`与`fn f::<U>(U)`具有相同的多态签名；若直接比较TypeName，
        两个GenericArgument因名字不同而看似不同，后续每次调用却会选出歧义。将每
        个声明的泛型名字映射到同一位置编号后再比较类型结构。这里不调用
        TypeName.instantiation：嵌套的泛型类实例化会登记全局实例请求，而这个检查
        只是判断声明重名，不应改变编译期全局状态。
        """
        generic_positions: dict[str, int] = {
            name: index for index, name in enumerate(generic_names)}

        def describe(t: TypeName) -> tuple:
            if isinstance(t, GenericArgument):
                return ("generic", generic_positions.get(t.name, -1), t.name
                        if t.name not in generic_positions else "")
            if isinstance(t, ArrayTypeName):
                return ("array", describe(t.element_type))
            if isinstance(t, TupleTypeName):
                return ("tuple", tuple(describe(member) for member in t.types))
            if isinstance(t, PointerTypeName):
                return ("pointer", describe(t.element_type))
            if isinstance(t, FunctionTypeName):
                return ("function", tuple(describe(arg) for arg in t.args),
                        tuple(describe(ret) for ret in t.returns))
            if isinstance(t, ClassName) and t.is_generic_instance:
                origin: Optional[ClassName] = t._generic_origin
                return ("generic-class", origin.name if origin is not None else t.name,
                        tuple(describe(arg) for arg in t._generic_actual_args))
            return (type(t).__name__, t.name)

        return tuple(describe(arg) for arg in arg_types)

    def _read_func_decl(self, item: list[str]) -> None:
        """
        读取函数。记载格式如下：
        ```
        <函数名> [\"export\"]
        <泛型参数列表>
        <参数1类型>%<参数1名称>%<参数2类型>%<参数2名称>%<......>
        <返回1类型>%<返回1名称>%<返回2类型>%<返回2名称>%<......>
        <有默认值的参数1名称> <有默认值的参数2名称> <......>
        ```
        """
        item_name: str = item[0].split(" ")[0]
        name_parts: list[str] = item[0].split(" ")[1:]
        export: bool = "export" in name_parts
        is_native: bool = "native" in name_parts
        # 函数体是C代码（`cpart sq`，前端记的`cbody`标记，见.ai_changes/0.1/231二.6）：
        # 这样的函数没有编译器生成的旧值归还代码，调用点必须自己归还槽位旧值
        is_c_part_body: bool = "cbody" in name_parts
        # 显式C名（cname "..."）：声明可脱离.vla命名空间指定C名称，
        # 使C名与实现所在的.c文件路径一致（见.ai_changes/0.1/103）
        explicit_c_name: str = item[5] if len(item) > 5 else ""
        if not self._is_valid_c_name(explicit_c_name):
            explicit_c_name = ""
        if "%" in item[1]:
            generic_args: list[str] = []
            item_args: list[str] = item[1].split("%")
            item_returns: list[str] = item[2].split("%") if len(item) > 2 else []
            item_default_args: list[str] = item[3].split(" ") if len(item) > 3 else []
        else:
            generic_args: list[str] = item[1].split(" ")
            item_args: list[str] = item[2].split("%") if len(item) > 2 else []
            item_returns: list[str] = item[3].split("%") if len(item) > 3 else []
            item_default_args: list[str] = item[4].split(" ") if len(item) > 4 else []
        # 泛型参数在解析参数/返回类型期间临时注册为符号。注销时恢复登记前的
        # 同名绑定（见_restore_name_binding）：参数名与既有类型同名时原先会被
        # 永久删除（如把`int32`写进泛型参数表）。
        generic_arg_objs: list[GenericArgument] = [GenericArgument(self._src_info, g) for g in generic_args if g != ""]
        previous_fn_bindings: dict[str, Optional[tuple[int, NamedSymbol]]] = {}
        for arg in generic_arg_objs:
            previous_fn_bindings.setdefault(arg.name, self._find_name_binding(arg.name))
            self.add(arg, arg.name, None)
        existing_native: Optional[FunctionName] = None
        try:
            # noinspection PyTypeChecker
            args = list(map(lambda arg: self[arg, None], item_args[::2])) if len(item_args) > 1 else []
            if any(map(lambda arg: not isinstance(arg, TypeName), args)):
                raise CompilerException("Function arguments must be types.", self._src_info)
            # 第268轮起空元组可以作形参类型（第279轮起类型名是`unit`，此前
            # 写作`void`；见267.txt二.2的答复"可以放开"）：声明与调用按普通值
            # 类型处理。
            existing = self.symbols.get((item_name, tuple(args)))
            if existing is not None:
                if is_native and isinstance(existing, FunctionName) and existing.is_native:
                    # 原生声明与编译器内置绑定一致时复用内置声明（保持运行库C名称）
                    existing_native = existing
                else:
                    raise CompilerException(f"Function {item_name} already exists.", self._src_info)
            elif len(generic_arg_objs) > 0:
                generic_names: list[str] = [item.name for item in generic_arg_objs]
                normalized_args: tuple = SymbolTable._canonical_generic_signature(
                    args, generic_names)
                for (key_name, _key_types), candidate in self.symbols.items():
                    if key_name != item_name or not isinstance(candidate, FunctionName):
                        continue
                    candidate_generic_names: list[str] = [
                        item for item in (candidate.type.generic_args_str or []) if item != ""
                    ]
                    if len(candidate_generic_names) != len(generic_names):
                        continue
                    if SymbolTable._canonical_generic_signature(
                            list(candidate.type.args), candidate_generic_names) == normalized_args:
                        raise CompilerException(
                            f"Function {item_name} already exists.", self._src_info)
            elif not is_native and (item_name, tuple(args)) in self:
                # 非原生定义不允许与其他符号（含命名空间清理后的模糊匹配）冲突
                raise CompilerException(f"Function {item_name} already exists.", self._src_info)
            args: list[TypeName]
            # noinspection PyTypeChecker
            returns: list[TypeName] = list(map(lambda ret: self[ret, None], item_returns[::2])) if len(
                item_returns) > 1 else []
            if any(map(lambda ret: not isinstance(ret, TypeName), returns)):
                raise CompilerException("Function returns must be types.", self._src_info)
            # 第268轮起空元组返回项（写出的`unit`或`()`）是普通的有名返回槽
            # （第279轮起类型名是`unit`）；"没有返回值"仍只能写成独立的
            # `-> ()`/`-> (unit)`。
        finally:
            for arg in generic_arg_objs:
                self._restore_name_binding(
                    arg.name, previous_fn_bindings.get(arg.name))
        if existing_native is not None:
            if list(existing_native.type.returns) != returns:
                raise CompilerException(
                    f"Native function {item_name} does not match the builtin binding.", self._src_info)
            existing_native.modifier = self.__get_modifier(name_parts)
            return
        func_type = FunctionTypeName(self._src_info, args, returns, generic_args)
        if item_name not in self._func_overload_times:
            self._func_overload_times[item_name] = 0
        func_namespace, func_self_name = SymbolTable._split_qualified_name(item_name)
        # 声明处的源码名（见FunctionName.source_qualified_name）：显式C名的声明
        # 下面要用C名覆盖func_self_name，报错文本里因而会显示C名而不是用户书写的
        # 名字（如viola$io$print$print），故先记下此刻的二者（见.ai_changes/0.1/221二.8）
        source_namespace: list[NamespaceName] = func_namespace
        source_self_name: str = func_self_name
        if explicit_c_name != "":
            if not is_native:
                raise CompilerException(
                    f"cname is only allowed on native function declarations ({item_name}).", self._src_info)
            # 裸名声明（本模块内，如io.vla里的`sq print(...)`）此刻命名空间还是空的
            # （补成self._namespace的分支在下面，走不到），按未限定名补上
            if len(source_namespace) == 0:
                source_namespace = self._namespace
            # 显式C名：以空命名空间构造，使C名与默认参数全局变量名
            # 均直接使用该名称（如viola$io$file$open$$default$mode）
            func_namespace = []
            func_self_name = explicit_c_name
        elif len(func_namespace) == 0:
            # 未限定的函数名使用本模块的命名空间
            func_namespace = self._namespace
        if is_native:
            # 原生函数通常不使用重载序号（C名称与运行库一致，如viola$math$sqrt）；
            # 同名重载的原生函数（如log(x)与log(x, base)）使用$_N后缀区分
            # （运行库以相同后缀提供实现，如viola$math$log$_1）
            if self._func_overload_times[item_name] > 0:
                func_self_name = f"{func_self_name}$_{self._func_overload_times[item_name]}"
            func = FunctionName(self._src_info, func_namespace, func_self_name, func_type,
                                item_args[1::2] if len(item_args) > 1 else [],
                                item_returns[1::2] if len(item_returns) > 1 else [], export, False, True,
                                source_namespace, source_self_name,
                                is_c_part_body=is_c_part_body)
        else:
            func = FunctionName(self._src_info, func_namespace,
                                f"{func_self_name}$_{self._func_overload_times[item_name]}", func_type,
                                item_args[1::2] if len(item_args) > 1 else [],
                                item_returns[1::2] if len(item_returns) > 1 else [], export,
                                source_namespace=source_namespace, source_self_name=source_self_name,
                                is_c_part_body=is_c_part_body)
        self._func_overload_times[item_name] += 1
        if self._func_overload_times[item_name] == 1:
            # 函数与内置异常族类名共用键空间（`fn TypeError`的键就是裸名
            # TypeError）：与类/枚举/别名同一套"保留或顶掉"判据
            # （见_check_shadowing_builtin_exception_name与.ai_changes/0.1/231二.3）
            self._check_shadowing_builtin_exception_name(item_name, "Function")
            self.add(func, item_name, None)
        elif self._func_overload_times[item_name] == 2:
            del self[item_name, None]
        func.modifier = self.__get_modifier(name_parts)
        func.set_default_params(item_default_args)
        for k, v in func.default_params.items():
            if v is not None:
                self.add(v, k, None)
        self.add(func, item_name, args)
        if len(generic_args) > 0:
            # 泛型函数注册到泛型表，供泛型调用实例化
            self._generic_table.add_func_def(func)

    def _read_global_var_decl(self, item: list[str]) -> None:
        """
        读取全局变量。记载格式如下（每条声明一行）：
        <变量类型>%<变量名> [public | protected | private]

        一条`VAR`条目可以有多行声明（`int32 a, int32 b;` 每个名字一行，见
        global_parser._parse_const_def）。原先只读 item[0]，第二个及以后的
        名字因此不进符号表——同模块可用（命令流会声明它们），跨模块导入/按
        限定名访问报`Name ... is not defined`（探针 p10/p11，见.ai_changes/0.1/
        263五·D15）。这里逐行登记全部非空声明。
        """
        for entry in item:
            if entry.strip() == "":
                continue
            self._read_one_global_var(entry)

    def _read_one_global_var(self, entry: str) -> None:
        """登记一条模块级变量声明（见_read_global_var_decl）。"""
        parts: list[str] = entry.split("%")
        if len(parts) < 2:
            raise CompilerException(
                f"Invalid global variable declaration entry: {entry.strip()}", self._src_info)
        name_parts: list[str] = parts[1].split(" ")
        item_name: str = name_parts[0]
        item_type: str = parts[0]
        var_namespace, var_self_name = SymbolTable._split_qualified_name(item_name)
        if len(var_namespace) == 0:
            # 未限定的变量名使用本模块的命名空间
            var_namespace = self._namespace
        # noinspection PyTypeChecker
        var_type: TypeName = self[item_type, None]
        # 空元组类型可以作模块级变量类型（第279轮起类型名是`unit`，此前写作
        # `void`；见267.txt二.2）。
        var = GlobalVariableName(self._src_info, var_namespace, var_self_name, var_type)
        if len(name_parts) > 1:
            var.modifier = self.__get_modifier(name_parts[1:])
        # 模块级变量与内置异常族类名共用键空间：与类/函数同一套判据
        # （见_check_shadowing_builtin_exception_name与.ai_changes/0.1/231二.3）
        self._check_shadowing_builtin_exception_name(item_name, "Variable")
        self.add(var, item_name, None)

    def _read_type_alias_decl(self, item: list[str]) -> None:
        """
        读取类型别名（using 别名 = 类型;，见.ai_changes/0.1/157）。记载格式如下：
        <别名>%<被别名的类型> [public | protected | private]

        别名以独立条目注册（可在符号表中查到它，并由type_aliases查询其定义），
        但类型名的查找会解析到被别名的类型（见_resolve_alias），因此别名不需要
        被别名的类型在本条目读入时已经注册：解析在查找时按名称进行，故
        using MyClass = Later; 这样"先别名后定义"的写法同样可用。
        """
        if item[0].strip() == "":
            raise CompilerException("Type alias entry is empty.", self._src_info)
        name_parts: list[str] = item[0].split(" ")
        alias_parts: list[str] = name_parts[0].split("%")
        item_name: str = alias_parts[0]
        if len(alias_parts) < 2 or alias_parts[1] == "":
            raise CompilerException(f"Type alias {item_name} has no target type.", self._src_info)
        alias_namespace, alias_self_name = SymbolTable._split_qualified_name(item_name)
        if len(alias_namespace) == 0:
            # 未限定的别名使用本模块的命名空间
            alias_namespace = self._namespace
        alias = TypeAliasName(self._src_info, alias_namespace, alias_self_name, alias_parts[1],
                              self.__get_modifier(name_parts[1:]))
        alias_key_name: str = alias.self_name if alias.raw_name.startswith(self._namespace_without_import) \
            else alias.raw_name
        if (alias_key_name, None) in self.symbols:
            # 同一模块同时以import与from...import导入时，符号表中会出现同一别名的
            # 重复条目（与类同样）：指向同一类型时忽略，指向不同类型才是冲突
            existing = self.symbols[alias_key_name, None]
            if isinstance(existing, TypeAliasName) and existing.target_name == alias.target_name:
                return
            # 与类的同名判定同口径（见.ai_changes/0.1/230一.31）：本模块未显式导入
            # viola.lang.exception时，内置异常族类名不保留，用户的同名别名顶掉它
            if self.is_builtin_exception_name(existing) and not self.is_reserved_builtin_exception(existing):
                self.note_shadowed_exception_name(alias_key_name, existing, "Type alias")
            else:
                raise CompilerException(
                    f"Type alias {display_type_name(alias, self)} already exists.", self._src_info)
        self.add(alias, alias_key_name, None)
        self._type_aliases[alias_key_name] = alias
        if alias_key_name == alias.self_name:
            # 本模块定义的别名：模块的条目读完后统一解析校验（见read_from），
            # 使指向本模块之后才定义的类型的别名同样可用，"指向未知类型"的别名
            # 则即便从未使用也报出（导入的别名不校验：其目标未必随导入条目一同
            # 加载，与类一样只在真正使用时报“找不到类型”）
            self._pending_aliases.append(alias)

    @property
    def type_aliases(self) -> dict[str, str]:
        """
        获取本符号表中的类型别名（别名 -> 被别名的类型），供调试查询其定义。
        """
        return dict(map(lambda kv: (kv[1].raw_name, kv[1].target_name), self._type_aliases.items()))

    def _check_alias_access(self, alias: "TypeAliasName",
                            referrer_ns: tuple[str, ...]) -> None:
        """检查引用方模块是否有权引用类型别名alias（见_resolve_alias）。

        与check_module_access同一口径，但"当前模块"取引用方（链上某个别名的
        定义模块），而不是本符号表的模块；编译器内部解析（internal_resolution）
        不做检查。
        """
        if self._internal_resolution_depth > 0:
            return
        modifier: Optional[Modifier] = getattr(alias, "modifier", None)
        if modifier is None or modifier == Modifier.PUBLIC:
            return
        alias_ns: tuple[str, ...] = tuple(n.name for n in alias.namespace)
        if alias_ns == referrer_ns:
            return
        raise CompilerException(
            f"Can not access {'private' if modifier == Modifier.PRIVATE else 'protected'} "
            f"member {SymbolTable._symbol_display_name(alias)} from another module.", self._src_info)

    def _resolve_alias(self, symbol: NamedSymbol) -> NamedSymbol:
        """
        把类型别名解析为被别名的类型（见.ai_changes/0.1/157）。

        别名在符号表中是独立条目，但类型名的查找一律返回被别名的类型，使别名
        在编译期完全透明（类型检查、方法查找与生成的C代码都按被别名的类型进行）。
        别名可以指向另一个别名（using A = B;），故沿链解析；解析结果缓存在别名
        对象上。链上的别名在此记录，同一别名再次出现即为循环定义（如
        using A = B; using B = A;），报出而不进入无限解析。
        """
        seen: set[int] = set()
        # 模块级可见性（第263轮起别名可带 public/protected/private）：别名在
        # 查找处被解析为目标的类型，若不检查，私有的别名会被跨模块照常使用
        # （探针 probe_alias_vis）。链上的每个别名按其**引用方**的模块判定：
        # 第一个别名由当前模块引用；之后每个目标别名由链上前一个别名所在的模块
        # 引用——`private using Inner = int32; public using Outer = Inner;` 同在
        # 一个模块里，Outer 的引用方就是该模块，内部引用自然放行（探针
        # probe_alias_chain）；而 `mid.vla` 里写 `inner.Secret` 的引用方是 mid，
        # 私有的 inner.Secret 被拒（探针 p5）。编译器内部解析（读别的模块的
        # 符号表条目，见internal_resolution）不做此检查（探针 p1）
        referrer_ns: tuple[str, ...] = tuple(n.name for n in self._namespace)
        while isinstance(symbol, TypeAliasName):
            self._check_alias_access(symbol, referrer_ns)
            referrer_ns = tuple(n.name for n in symbol.namespace)
            # 报错文本里的别名按源码写法给出（见display_type_name与.ai_changes/0.1/
            # 230五.16）：原先取raw_name，本模块的别名因此显示成`main.A`
            if id(symbol) in seen:
                raise CompilerException(
                    f"Type alias {display_type_name(symbol, self)} is defined in a cycle.", self._src_info)
            seen.add(id(symbol))
            if symbol.resolved is not None:
                symbol = symbol.resolved
                continue
            # 解析自身的目标类型时再次进入本别名（如using A = A[];）：判定为循环
            if symbol.is_resolving or len(seen) > SymbolTable._MAX_ALIAS_DEPTH:
                raise CompilerException(
                    f"Type alias {display_type_name(symbol, self)} is defined in a cycle.", self._src_info)
            symbol.set_resolving()
            try:
                target: NamedSymbol = self._lookup_symbol((symbol.target_name, None))
            except CompilerException as target_error:
                if "is defined in a cycle" in str(getattr(target_error, "message", "")):
                    # 目标名的解析**在链上**撞到循环（如`using A = A[];`：解析A[]
                    # 要再解析A，而A正在解析中）：按循环报出，而不是"未知类型"
                    # （见.ai_changes/0.1/230五.16）。判据取本方法自己产生的循环
                    # 文本——循环只可能由上面两处抛出
                    raise
                # 目标名是两个通配导入的歧义裸名时，报名字歧义而不是
                # "别名指向未知类型"（见.ai_changes/0.1/249五·B3）
                ambiguous: Optional[CompilerException] = \
                    self.ambiguous_bare_name_error(symbol.target_name)
                if ambiguous is not None:
                    raise ambiguous
                raise CompilerException(
                    f"Type alias {display_type_name(symbol, self)} refers to unknown type "
                    f"{symbol.target_name}.", self._src_info)
            symbol.set_resolved(target)
            symbol = target
        return symbol

    def _read_method_decl(self, item: list[str]) -> None:
        """
        读取方法。记载格式如下：
        <类名> <方法名> [\"abstract\"] [\"static\"] [\"export\"] [\"public\" | \"protected\" | \"private\"]
        <泛型参数列表>
        <参数1类型>%<参数1名称>%<参数2类型>%<参数2名称>%<......>
        <返回1类型>%<返回1名称>%<返回2类型>%<返回2名称>%<......>
        <有默认值的参数1名称> <有默认值的参数2名称> <......>
        """
        item_name: list[str] = item[0].split(" ")
        generic_args: list[str] = item[1].split(" ")
        cls_name: str = item_name[0]
        method_name: str = item_name[1]
        if (cls_name, None) not in self:
            raise CompilerException(f"Class {cls_name} not found.", self._src_info)
        # 解析条目自己的主体（这条方法属于哪个类）不是源码级引用（见compiler_name_probe）
        with self.compiler_name_probe():
            cls = self[cls_name, None]
        if not isinstance(cls, ClassName):
            raise CompilerException(f"{cls_name} is not a class.", self._src_info)
        if method_name == "__del__" and not (cls.is_wrapper or cls.is_unsafe) and not cls.is_c_part \
                and not self.is_native_class(cls_name)                 and not self.is_native_class(cls_name.rsplit(".", 1)[-1]):
            # 析构方法由编译器按成员自动生成：用户重写会与该生成的方法重名，
            # 且生成的析构已负责释放全部普通成员，用户重写会使对象不能正确
            # 释放。只有wrapper类（需用户释放内部unsafe资源并用del(super)
            # 释放普通成员）、unsafe类与原生绑定类（实现由运行库提供）才允许
            # 用户实现（见.ai_changes/0.1/196，原条目为第182条答复）
            raise CompilerException(
                f"Class {display_type_name(cls, self)} can not define __del__: it is generated by the compiler. "
                f"Only wrapper and unsafe classes may define __del__.", self._src_info)
        # noinspection PyTypeChecker
        generic_arg_obj_cls: list[GenericArgument] = cls.generic_args if cls.generic_args is not None else []
        # 泛型参数临时登记的恢复表（见_restore_name_binding）：参数名可能与既有
        # 类型同名（如把`int32`写进泛型参数表），读完后必须恢复原绑定而不是删除，
        # 否则基类型从本模块的符号表中永久消失（后续条目解析`int32`报not found）
        previous_generic_bindings: dict[str, Optional[tuple[int, NamedSymbol]]] = {}

        def _restore_method_generic_args() -> None:
            for arg in generic_arg_obj_cls:
                self._restore_name_binding(arg.name, previous_generic_bindings.get(arg.name))
            for arg in own_generic_objs:
                self._restore_name_binding(arg.name, previous_generic_bindings.get(arg.name))

        for arg in generic_arg_obj_cls:
            previous_generic_bindings.setdefault(arg.name, self._find_name_binding(arg.name))
            self.add(arg, arg.name, None)
        # 方法自身的泛型参数（如`public fn map::<U>(U x)`）同样在本方法的参数/返回
        # 类型解析期间临时注册：原先只注册了类的泛型参数，带自身泛型参数的方法
        # 无法解析其形参类型并报"Type U not found"（见.ai_changes/0.1/199二.8）
        own_generic_objs: list[GenericArgument] = [
            GenericArgument(self._src_info, g) for g in generic_args if g != ""
        ]
        # 构造函数与析构函数不支持泛型：二者由编译器自动调用（对象构造、隐式super
        # 调用、成员释放），调用点无法给出类型实参；且其实现按类的C名直接取名
        # （见.ai_changes/0.1/210二.12）
        bare_method_name: str = strip_trailing_overload_suffix(method_name.rsplit(".", 1)[-1])
        if len(own_generic_objs) > 0 and bare_method_name in (
                "__new__", "__new__super", "__del__", "__del__super"):
            raise CompilerException(
                f"{bare_method_name} of class {display_type_name(cls, self)} can not be a generic method.", self._src_info)
        for arg in own_generic_objs:
            previous_generic_bindings.setdefault(arg.name, self._find_name_binding(arg.name))
            self.add(arg, arg.name, None)
        is_abstract: bool = "abstract" in item_name[2:] or cls.is_interface
        # 接口/抽象类的无体方法按抽象方法处理（abstract优先于native）
        is_native: bool = "native" in item_name[2:] and not is_abstract
        is_static: bool = "static" in item_name[2:] or method_name.endswith(".__new__") or method_name == "__new__"
        if "bodyless" in item_name[2:]:
            # 无体声明（`public fn f() -> (int32 r);`，见.ai_changes/0.1/243五·10）：
            # 只有两种情况成立——wrapper类的原生方法（实现由运行库提供）与抽象
            # 方法（接口方法、抽象类里`abstract fn`声明的）。其余写法改前被静默
            # 接受：普通类里无体的`fn`进入符号表后按原生方法处理，调用/取值到它
            # 时生成的C引用不存在的符号，直到**链接阶段**才报`undefined symbol`
            # （探针mk28d1/mk28d2/mk27a实测）；接口里无体的`static fn`更糟——静态
            # 方法没有虚槽位、编译器为它生成空体，经接口名调用**静默返回零值**
            # （探针mk23d，见五·11）。两处都在声明处报出。
            if not cls.is_wrapper and not cls.is_c_part and not is_abstract \
                    and not self.is_native_class(cls_name):
                raise CompilerException(
                    f"Method {display_type_name(cls, self)}.{method_name} has no body: a method "
                    f"declaration without a body is only allowed in a wrapper class (the runtime "
                    f"provides the implementation) or as an abstract method (declare the class "
                    f"abstract and write 'public abstract fn ...', or declare it in an interface).",
                    self._src_info)
            if is_abstract and is_static:
                raise CompilerException(
                    f"Static method {display_type_name(cls, self)}.{method_name} has no body: a "
                    f"static method is not dispatched dynamically, so an interface or abstract "
                    f"class can not leave it without an implementation (write the method body, or "
                    f"make it a non-static abstract method).", self._src_info)
        export: bool = "export" in item_name[2:]
        is_final: bool = "final" in item_name[2:]
        # 父类的final方法不可重写
        if cls.parent is not None and cls.parent != Object:
            for (p_name, _), p_method in cls.parent.methods.items():
                if p_name == method_name and p_method.is_final:
                    raise CompilerException(
                        f"Method {display_type_name(cls, self)}.{method_name} can not override final method.",
                        self._src_info)
        item_args: list[str] = item[2].split("%")
        item_returns: list[str] = item[3].split("%")
        item_default_args: list[str] = item[4].split(" ")
        # noinspection PyTypeChecker
        args = list(map(lambda arg: self[arg, None], item_args[::2])) if len(item_args) > 1 else []
        if any(map(lambda arg: not isinstance(arg, TypeName), args)):
            raise CompilerException("Function arguments must be types.", self._src_info)
        # 第268轮起空元组可以作形参与有名返回项（267.txt二.2的答复）。
        # noinspection PyTypeChecker
        returns = list(map(lambda ret: self[ret, None], item_returns[::2])) if len(item_returns) > 1 else []
        if any(map(lambda ret: not isinstance(ret, TypeName), returns)):
            raise CompilerException("Function returns must be types.", self._src_info)
        # 第268轮起空元组返回项是普通的有名返回槽。
        args: list[TypeName]
        returns: list[TypeName]
        func_type = FunctionTypeName(self._src_info, args, returns, generic_args)
        modifier = self.__get_modifier(item_name[2:])
        if is_native:
            # 原生方法与类上已有的同名原生方法一致时复用（保持其C名称中的重载序号，
            # 如viola$lang$string$length$_0）
            # 复用仅限**本类自己**的原生方法：`cls.methods`里还并入了从父类继承
            # 来的方法（见_read_class_decl），子类声明一个与父类同签名、同静态性的
            # 原生方法时（如`wrapper class ValueError extends Exception`声明
            # `__new__(string)`，父类Exception的原生`__new__(string)`已在表中）
            # 会命中那张表：声明被丢弃、方法表里留下的仍是父类的那一条，于是本类
            # 构造函数的返回类型解析成**父类**（报"Constructor must return a value
            # of the same type as the class."），C名也不再是本类的
            # （见.ai_changes/0.1/227五.1）。`existing.cls`与`cls`是同一个C名即视为
            # 本类自己的方法：同一模块经多个导入路径重复读入时，符号表里会有多个
            # 代表同一类的ClassName对象，此时仍应复用（这正是本分支的原意）。
            lookup_args: tuple[TypeName, ...] = tuple([cls] + args) if not is_static else tuple(args)
            if (method_name, lookup_args) in cls.methods:
                existing = cls.methods[method_name, lookup_args]
                if existing.is_native and existing.cls.name == cls.name:
                    key: str = f"{self.clean_namespace(cls.raw_name)}.{method_name}"
                    if (key, tuple(args)) not in self.symbols:
                        self.add(existing, key, args)
                    _restore_method_generic_args()
                    return
        if f"{cls.name}.{method_name}" not in self._func_overload_times:
            self._func_overload_times[f"{cls.name}.{method_name}"] = 0
        symbol_key: str = f"{self.clean_namespace(cls.raw_name)}.{method_name}"
        if (symbol_key, tuple(args)) in self.symbols:
            existing = self.symbols[symbol_key, tuple(args)]
            if isinstance(existing, MethodName) and existing.cls.name == cls.name and \
                    [t.name for t in existing.type.args] == [t.name for t in args] and \
                    [t.name for t in existing.type.returns] == [t.name for t in returns]:
                # 相同的方法经多个导入路径重复注册（如多个模块都导入了同一模块），跳过
                _restore_method_generic_args()
                return
            raise CompilerException(f"Symbol {symbol_key} already exists.", self._src_info)
        # 原生方法（运行库提供实现）的C名称必须与运行库一致，重载序号由
        # ClassName.add_method（set_cls）统一追加一次；若此处再追加一次会得到
        # 双重后缀（如__new__$_0$_0），与运行库的__new__$_0不符导致链接失败。
        # 非原生方法沿用原有的“前置序号”命名（与set_cls的序号共同构成名称）。
        method_self_name: str = method_name if is_native else \
            f"{method_name}$_{self._func_overload_times[f'{cls.name}.{method_name}']}"
        method = MethodName(
            self._src_info, cls, method_self_name,
            func_type, is_abstract, is_static, item_args[1::2] if len(item_args) > 1 else [],
            item_returns[1::2] if len(item_returns) > 1 else [], modifier, export, is_native, is_final,
            # 方法体是C代码（`cpart sq`，前端记的`cbody`标记，见.ai_changes/0.1/231二.6）
            is_c_part_body="cbody" in item_name[2:]
        )
        # "default"标记编译器补的默认构造函数（前端在符号类型表中写出，见
        # global_parser的默认构造分支）：子类的用户构造函数对这样的父类可以
        # 自动调用其构造（见_auto_super_call与.ai_changes/0.1/202一.3）
        method.is_default_ctor = "default" in item_name[2:]
        self._func_overload_times[f"{cls.name}.{method_name}"] += 1
        method.set_default_params(item_default_args)
        import sys as _s
        for k, v in method.default_params.items():
            if v is not None:
                self.add(v, k, None)
        self.add(method, symbol_key, args)
        cls.add_method(method_name, method)
        # 方法条目在CLASS条目之后才逐个读入（_read_class_decl的类体循环只处理
        # 属性；见_read_item的METHOD分派）：接口抽象方法的副本与实现者自己的
        # 声明在此刻才同时出现在方法表里，故去重放在每次登记之后
        # （见drop_shadowed_interface_method_copies与.ai_changes/0.1/261五·D5）。
        cls.drop_shadowed_interface_method_copies()
        _restore_method_generic_args()

    def _pre_register_class_items(self, items: list[str]) -> None:
        """预扫描趟：为本模块及导入表中的类条目提前建好类对象并登记（见read_from）。

        条目按源码顺序读入，而一个类的成员类型与方法签名可以引用"本模块之后才
        声明"的类（`class B { public A partner; }`与`class A {...}`，链表/树这类
        互相引用的形状），此时那个类还没登记，`_read_class_decl`按类型名解析会报
        `Type A not found`（见.ai_changes/0.1/46二.7(a)）。本方法在正式读条目之前把
        每个类条目按同一份文本走一遍"头部"（见_read_class_decl的pre_pass分支：
        解析父类/泛型参数/修饰符、建类对象、登记名字），正式趟读到该条目时复用
        这个对象（同一个类对象：此前按成员类型引用过它的属性/签名都指向它）。

        只做"提前登记"，不改任何判定：
        - 导入模块的类保留foreign标记，并在内部解析区间预登记；源级可见性仍由
          正式读取与_visible_imported_namespaces控制；
        - 名字已被占用的条目照常交给正式趟按原有路径报错/遮蔽（本趟的调用抛异常
          即放弃登记，见下）；
        - 父类/接口在本趟还解析不了的条目（如父类是之后才声明的类）放弃预登记：
          正式趟仍按原路径报错，本轮不解决"父类后置声明"；
        - 预登记不读类体，也不生成任何C。
        """
        for item in items:
            if not item.strip():
                continue
            item_args: list[str] = item.split("\n")[1:]
            item_type_parts = item_args[0].split(" ")
            if item_type_parts[0] not in ("CLASS", "ENUM"):
                continue
            foreign: bool = self._item_is_foreign(item)
            if foreign and item_type_parts[0] == "ENUM":
                # 导入枚举的前向声明不属于T67类签名路径；维持枚举原有的正式读取顺序。
                continue
            if len(item_type_parts) > 1 and ":" in item_type_parts[1]:
                # 与_read_item同一处位置登记（报错位置指向类声明，见_set_info的口径）
                loc_str: list[str] = item_type_parts[1].split(":")
                self._src_info.set_loc(int(loc_str[0]), int(loc_str[1]),
                                       int(loc_str[2]), int(loc_str[3]))
            item_args = item_args[1:]
            while len(item_args) < 5:
                item_args.append("")
            if item_type_parts[0] == "ENUM":
                # 枚举也预登记（见_pre_registered_enums）：枚举头的名字部分与
                # 类同样取`%`之前；成员行随条目一起交给_read_enum_decl
                enum_name: str = item_args[0].split(" ")[0].split("%")[0]
                reading_own_entry: bool = self._reading_own_entry
                self._reading_own_entry = True
                try:
                    self._read_enum_decl(item_args, pre_pass=True)
                except CompilerException:
                    # 基类型/重名等在本趟判定不了（或本就该由正式趟报）：放弃
                    # 预登记，正式趟按原有路径处理
                    self._pre_registered_enums.pop(enum_name, None)
                finally:
                    self._reading_own_entry = reading_own_entry
                continue
            cls_name: str = item_args[0].split(" ")[0].split("%")[0]
            reading_own_entry: bool = self._reading_own_entry
            self._reading_own_entry = not foreign
            arg_names: list[str] = [x for x in item_args[1].split(" ") if x != ""]
            # 泛型参数登记会遮蔽同名既有类型：记下原绑定，失败时恢复而不是删除
            # （见_read_class_decl与_restore_name_binding）
            previous_bindings: dict[str, Optional[tuple[int, NamedSymbol]]] = {
                arg_name: self._find_name_binding(arg_name) for arg_name in arg_names}
            try:
                # 只读头部：类体与尾部（父类方法表继承、虚函数表、析构）留给正式趟。
                # foreign类的头部类型引用按编译器内部解析处理，与其正式条目读取同口径。
                if foreign:
                    with self.internal_resolution():
                        self._read_class_decl(item_args, pre_pass=True)
                else:
                    self._read_class_decl(item_args, pre_pass=True)
            except CompilerException:
                # 头部在"提前的"表状态下解析不了（父类/接口是按源码顺序出现的
                # 别的类、名字已被占用等）：放弃预登记，正式趟按原有路径处理。
                # 失败点可能在泛型参数已登记之后（见_read_class_decl），此处补清理
                self._pre_registered_classes.pop(cls_name, None)
                for arg_name in arg_names:
                    self._restore_name_binding(arg_name, previous_bindings.get(arg_name))
            finally:
                self._reading_own_entry = reading_own_entry

    def _read_class_decl(self, item: list[str], pre_pass: bool = False) -> None:
        """
        读取类。记载格式如下：
        <类名>%<父类名> [\"abstract\"] [\"cpart\"] [\"export\"] [\"final\"] [\"unsafe\"] [\"wrapper\"]
        <泛型参数列表>
        <开始行>:<开始列>:<结束行>:<结束列> <属性1类型>%<属性1名称> [\"static\"] [\"public\" | \"protected\" | \"private\"]
        <开始行>:<开始列>:<结束行>:<结束列> <属性2类型>%<属性2名称> [\"static\"] [\"public\" | \"protected\" | \"private\"]
        <......>
        END CLASS
        """
        cls_name: str = item[0].split(" ")[0].split("%")[0]
        # 预扫描趟登记的本类对象（见_pre_register_class_items）先取出：下面的重名
        # 判定据此看到与预扫描之前相同的表状态，判定结果与原先一致
        pre_cls: Optional[ClassName] = None if pre_pass \
            else self._pre_registered_classes.pop(cls_name, None)
        # 重名判定只对"用户可见"的原有条目生效（见is_source_visible）：编译器内置的
        # 异常族类名在本模块未显式导入viola.lang.exception时对源码不可见，用户因此
        # 可以定义同名类（见.ai_changes/0.1/230一.31）；这里强制按用户视角判断
        # （ignore_internal）——本方法在"读符号表条目"的内部区间内运行
        with self.compiler_name_probe():
            existing_cls: Optional[NamedSymbol] = self[cls_name, None] if (cls_name, None) in self else None
        if existing_cls is pre_cls:
            # 预扫描趟登记的就是本类（见_pre_register_class_items）：不是重名。
            # 重名判定据此看到与预扫描之前相同的表状态，判定结果与原先一致
            existing_cls = None
        if existing_cls is not None:
            if "wrapper" in item[0].split(" ")[1:] and isinstance(existing_cls, ClassName):
                # wrapper类声明与编译器内置类同名：绑定到内置类，实现由运行库提供。
                # 类体中的属性与父类信息以内置类为准，故跳过类体解析。
                # 三个名字都登记：声明处写出的名字（如`file`）与内置类的self_name
                # 通常相同，但内置类若直接以C名为名（如_Request对应的
                # viola$lang$global_resource_manager$Request，其self_name即C名，
                # namespace为空），只登记声明处的名字会让按self_name查原生性的
                # 调用点（如is_native_bound_class、type_tag_text）漏判
                # （见.ai_changes/0.1/219二.2）。
                self._native_class_names.add(cls_name)
                self._native_class_names.add(existing_cls.name)
                self._native_class_names.add(existing_cls.self_name)
                # 声明里的`wrapper`同样记下（见is_source_wrapper与.ai_changes/0.1/
                # 244五·28）：内置类对象以is_wrapper=False构造，不记的话
                # "async语句涉及wrapper类对象"的判据认不出string/file/异常族
                existing_cls.mark_source_wrapper()
                if len(existing_cls.namespace) == 0:
                    # 内置类直接以C名为名（命名空间为空，见上）：报错文本里要按
                    # 声明处写出的源码名给出，登记在案（见set_display_alias与
                    # .ai_changes/0.1/223二.17）。限定名由C名自身的模块路径
                    # （`viola$lang$x$Y`的`Y`之前各段）加声明名拼出：读表时的
                    # `self._namespace`是**读入方**的命名空间，导入内联等情形
                    # 下会多出前缀，不能用作依据
                    if "." in cls_name:
                        # 表里存的就是限定名（如`viola.lang.global_resource_manager._Request`）
                        existing_cls.set_display_alias(cls_name)
                    else:
                        alias_prefix: list[str] = existing_cls.name.split("$")[:-1]
                        existing_cls.set_display_alias(".".join(alias_prefix + [cls_name]))
                return
            if self.is_reserved_builtin_exception(existing_cls):
                # 显式导入过viola.lang.exception：内置异常族类名在本模块保留
                raise CompilerException(
                    SymbolTable._name_taken_message("Class", cls_name, existing_cls), self._src_info)
            if not self.is_builtin_exception_name(existing_cls) and self.is_source_visible(existing_cls):
                raise CompilerException(
                    SymbolTable._name_taken_message("Class", cls_name, existing_cls), self._src_info)
            # 内置异常族类名在本模块未被保留（未显式导入viola.lang.exception）：
            # 用户的同名类在此顶掉它；若本模块之后（导入语句必在前）显式导入了
            # 那个命名空间，重名错误在导入处补报（见mark_source_imported_namespace）
            self.note_shadowed_exception_name(cls_name, existing_cls)
        cls_namespace, cls_self_name = SymbolTable._split_qualified_name(cls_name)
        if len(cls_namespace) == 0:
            # 未限定的类名使用本模块的命名空间
            cls_namespace = self._namespace
        modifiers: list[str] = item[0].split(" ")[1:]
        parent: ClassName = Object
        parents_text: str = item[0].split(" ")[0].split("%")[1]
        # impl声明的接口以"!"与父类型列表分隔（0.1起）
        extends_text, _, impl_text = parents_text.partition("!")
        parent_names: list[str] = []
        interfaces: list[ClassName] = []
        cls_interfaces: list[ClassName] = []
        generic_args: list[str] = list(filter(lambda x: x != "", item[1].split(" ")))
        # 类/接口声明处的泛型实参必须是**新的类型参数名**（`class X::<T>`/
        # `interface IF::<T>`）：写成具体类型（`class X::<int32>`）时该名字被当作
        # 类型参数登记，类体里的`int32`也随之指到参数上；`class C impl
        # IF::<int32>`按类型解析`int32`另有`Type int32 not found`（探针
        # agExpl249A/f3_19_bad_decl、f3_20_concrete_iface_impl）。用户答复
        # （249.txt二.9）"暂时先拒绝，未来版本再引入特化"，250.txt二.8又确认把同一
        # 拒绝推广到非接口类（探针agExpl250B/s01、s06），故两类声明都在声明处
        # 给出定向错误。判据是"该名字当前能解析到一个类型"：这同时拒绝
        # `class G::<ImportedClass>`这类把既有类名当参数名的写法（它们正是
        # "具体特化"的书写，未来引入特化时再放行）。
        for arg_name in generic_args:
            # 类自身的名字此时尚未登记（本条目还只在预登记表中），按"当前能解析
            # 到类型"的判据查不到；`class Foo::<Foo>`会把类名遮蔽成类型参数，
            # 后续成员解析报出与真实原因无关的"类名已被占用"（探针
            # agExpl251B/c06_class_self），故单独给出定向错误。
            if arg_name == cls_self_name:
                # 文案按用户答复（251-196.txt二.8）改为"泛型参数不是完整类型"的口径：
                # 类名在此指的是**正在声明**的类，它还不是一个完整类型，不能
                # 当作类型参数名使用。接口用Interface/interface（见
                # agExpl252B/c04_iface_self：原先一律写Class/class）
                kind: str = "Interface" if "interface" in modifiers else "Class"
                lower: str = kind.lower()
                raise CompilerException(
                    f"{kind} {cls_self_name} cannot use its own name as a generic "
                    f"type parameter: a generic parameter must be a new type "
                    f"parameter name, and {cls_self_name} is not a complete type "
                    f"here (it names the {lower} being declared; write {lower} "
                    f"{cls_self_name}::<T>, for example).",
                    self._src_info)
            try:
                existing: object = self[arg_name, None]
            except CompilerException:
                existing = None
            if isinstance(existing, TypeName):
                kind: str = "Interface" if "interface" in modifiers else "Class"
                article: str = "an" if kind[:1].lower() in "aeiou" else "a"
                raise CompilerException(
                    f"{kind} {cls_self_name} cannot declare the concrete type "
                    f"argument {arg_name}: generic arguments on {article} {kind.lower()} declaration "
                    f"must be new type parameter names (write {kind.lower()} {cls_self_name}::<T>, "
                    f"for example); concrete {kind.lower()} specialization is not supported yet.",
                    self._src_info)
        # 泛型参数登记会遮蔽同名的既有类型（用户可以把`int32`这样的名字写进泛型
        # 参数表）：记下登记前的绑定，条目读完后原样恢复。原先无条件remove，
        # 基类型/既有类因此被永久删除，后续条目解析`int32`会报"not found"。
        previous_arg_bindings: dict[str, Optional[tuple[int, NamedSymbol]]] = {
            arg_name: self._find_name_binding(arg_name) for arg_name in generic_args}
        # 泛型参数须先于父类解析登记：父类可以写成泛型类的形式
        # （如`class TwiceBox::<T> extends Box::<T>`，见.ai_changes/0.1/196一.3(a)），
        # 其中T正是本类的泛型参数
        for arg_name in generic_args:
            self.add(GenericArgument(self._src_info, arg_name), arg_name, None)
        if extends_text != "object":
            parent_names = _split_type_list_text(extends_text)
            parent = self.__get_parent_class(parent_names[0])
            if parent.is_final:
                raise CompilerException(f"Class {parent_names[0]} is final and can not be inherited.", self._src_info)
            if (self.is_native_bound_class(parent)
                    or (not parent.has_vtable_property and not parent.is_c_part)) \
                    and parent.name != ExceptionTypeName.name:
                # 原生绑定类（wrapper声明绑定到编译器内置类、实现由运行库提供）的
                # 继承需要运行库提供父类构造的`__new__super`与虚析构转发（只有
                # Exception提供，见lang/exception.c）。其余原生类只支持"作为类型
                # 使用"：原先前端放过，代码生成阶段以裸C错误失败
                # （`undeclared 'viola$io$file$$vtable'`、`no member named
                # '$refCount'`，见.ai_changes/0.1/218一.16/五.7），故在此显式拒绝。
                # 判据取"是否含$$vtable"（见ClassName.has_vtable_property）：
                # string/slice等内置类型与运行库共用C结构体、布局里没有该字段，
                # 而这类声明不必经`.vla`（因此_native_class_names可能还没登记
                # 它的名字，如只导入viola.io时`class S extends string`）；
                # cpart类是用户自己给出的C结构体，可以正常继承，故排除。
                raise CompilerException(
                    f"Class {cls_self_name} can not extend the native class "
                    f"{display_type_name(parent, self)}: only "
                    f"{ExceptionTypeName.source_name} supports being extended.", self._src_info)
            # 其余父类型为接口（接口允许多继承）
            for interface_name in parent_names[1:]:
                interfaces.append(self.__get_interface(interface_name))
        # impl声明的接口
        for interface_name in _split_type_list_text(impl_text):
            interfaces.append(self.__get_interface(interface_name))
        cls_interfaces = interfaces
        is_abstract: bool = "abstract" in modifiers
        # 前缀由前端按源码原样给出（见global_parser._parse_prefixes），`cpart class`
        # 给出的修饰符是"cpart"而不是"c"：此前按"c"判定恒为False，cpart类一直被当作
        # 普通类，导致自动补__del__、生成$$vtable类型信息、允许数组协变等
        # （见.ai_changes/0.1/204五）
        is_c_part: bool = "cpart" in modifiers
        is_final: bool = "final" in modifiers
        is_wrapper: bool = "wrapper" in modifiers
        is_unsafe: bool = "unsafe" in modifiers
        is_interface: bool = "interface" in modifiers
        if is_interface:
            # 接口不可实例化，方法均为抽象方法
            is_abstract = True
        if pre_cls is not None:
            # 预扫描趟已按同一份条目建好本类并登记（见_pre_register_class_items）：
            # 复用那个对象，使此前按成员类型/方法签名引用过本类的条目继续指向它
            # （重新构造会让那些引用指向被丢弃的对象，其成员表永远空着）。父类同样
            # 以预扫描趟解析出的对象为准：同一个类的两处引用必须是同一个对象。
            cls = pre_cls
            parent = pre_cls.parent
            if parent is not None and parent._generic_origin is not None \
                    and parent._generic_table is not None:
                # 预扫描趟解析父类时父模板的类体还没读入（见_pre_register_class_items），
                # 那时创建的具体实例只有空成员表（.ai_changes/0.1/248：`class X extends
                # Box::<int32>`被误判为native类）。正式趟读到本类时模板已完整，在此
                # 就地补齐成员；对象身份不变，pre_cls.parent仍指向它。
                parent._generic_table._refresh_pseudo_instance_members(
                    parent._generic_origin, parent._generic_actual_args, parent)
        else:
            cls = ClassName(self._src_info, cls_namespace, cls_self_name, parent, is_abstract, is_c_part,
                            generic_args, is_final, is_wrapper, is_unsafe, is_interface)
        cls._export = "export" in modifiers
        cls.modifier = self.__get_modifier(modifiers)
        if not self._reading_own_entry and not cls.is_foreign:
            # 导入模块声明的类（见_is_foreign与.ai_changes/0.1/258五·258.6）：
            # 模块级前向调用检查按类的src_info行号判定，而导入类的src_info
            # 指向**本模块**的共享SourceInfo（后续条目会覆盖行号），必须据此
            # 区分，否则`import lib; Lib g(1);`会被误报成"类声明在后面"。
            cls.mark_foreign()
        # 字段C名保持源码名的类（见PropertyVariableName.c_self_name与.ai_changes/0.1/
        # 253二.1）：cpart类的结构体由用户C头文件定义；Stat/StatVFS的结构体由
        # runtime.h定义（编译器也发一份镜像定义，但include guard使runtime.h的
        # 那份生效，layout assert按源码名比对）。必须在读类体（add_property）之前
        # 置位，属性对象据此记住自己的C名规则
        if cls.is_c_part or cls.name in _RUNTIME_FIXED_LAYOUT_CLASS_NAMES:
            cls.mark_fixed_field_layout()
        if len(cls_interfaces) > 0:
            cls._interfaces = cls_interfaces
        if len(generic_args) > 0 and pre_cls is None:
            # 预扫描趟已把本类登记为泛型定义（同一个对象，重复登记会报内部异常）
            self._generic_table.add_cls_def(cls)
        # 类体解析前先按最终键预登记类自身（仅当该键尚无条目）：成员类型/方法
        # 签名可以写成"本类自身的泛型实例"（如`public Box::<Box::<T>> inner;`），
        # 解析它需要模板名Box先能被查到——此前类要到类体读完后才登记，成员声明
        # 处的这类类型报"Type Box::<Box::<T>> not found"（见.ai_changes/0.1/240五/D4）。
        # 键已被别的符号占用时维持原路径（重名判定仍在读完后按原逻辑执行）；
        # 预登记的是同一个类对象，结尾的登记会命中它并跳过（见下方existing_cls is cls）
        cls_key_name: str = cls.self_name if cls.raw_name.startswith(self._namespace_without_import) else cls.raw_name
        if (cls_key_name, None) not in self:
            self.add(cls, cls_key_name, None)
        if pre_pass:
            # 预扫描趟到此为止：只求"类对象已建好、名字已登记"，使后面读到的成员
            # 类型/方法签名能解析到它。类体与尾部（父类方法表继承、虚函数表、
            # 自动析构、父类属性复制）留给正式趟（见_pre_register_class_items）
            self._pre_registered_classes[cls_name] = cls
            for arg in generic_args:
                self._restore_name_binding(arg, previous_arg_bindings.get(arg))
            return
        if parent is not None:
            # 继承父类的方法：将父类方法并入子类的方法表，使子类实例
            # 可以直接调用继承的方法。__del__ 不复制，每个类都会生成
            # 自己的析构方法。
            # 同一"虚方法身份"（名字＋不含接收者的形参类型）在父类表里可能有
            # 多条：`B extends A` 覆写`kind`后，B的表里同时有`A.kind`与`B.kind`
            # （后者是B自己的定义，前者是从A复制的），`C extends B`若把两条都
            # 复制进来，`c.kind()`就会报`Ambiguous method call`（调用点的"own"
            # 过滤只在C自己定义了该方法时才生效，见.ai_changes/0.1/240五/D6）。
            # 这里按"最派生者胜"去重：来者的接收者类比已存在的更派生时替换旧条目，
            # 否则跳过（父类表里的条目接收者就是方法定义处的类）。
            for key, method in parent.methods.items():
                if key[0] == "__del__" or key in cls._methods:
                    continue
                shadowed: bool = False
                for existing_key in list(cls._methods.keys()):
                    if existing_key[0] != key[0] or existing_key[1][1:] != key[1][1:]:
                        continue
                    if len(existing_key[1]) == 0 or len(key[1]) == 0:
                        # 零参构造/零参静态方法的键是空元组（方法键不含接收者，
                        # 见.ai_changes/0.1/247五·D4）：没有可比较的接收者，两个不同
                        # 重载各自保留，不参与"最派生者胜"去重。原先这里直接取
                        # key[1][0]，父子类同时有 0 参与 1 参构造重载时读符号表
                        # 抛 IndexError，外层误报为"缓存损坏"。
                        continue
                    if _class_receiver_derives_from(existing_key[1][0], key[1][0]):
                        shadowed = True
                        break
                    if _class_receiver_derives_from(key[1][0], existing_key[1][0]):
                        del cls._methods[existing_key]
                if shadowed:
                    continue
                cls._methods[key] = method
            # 泛型方法模板同样随继承可见（见.ai_changes/0.1/256五·D2）：方法表里
            # 它们以空元组登记，但调用点按"方法名+自身泛型参数个数"查的是
            # _generic_methods，原先只复制 methods，派生类接收者上调用继承来的
            # 泛型方法报"Method <派生类>.<名> is not generic"。模板对象与实例
            # 缓存表按引用共用：泛型方法的实例C名由模板类与类型实参决定，父子
            # 类取到同一实例。派生类自己声明的同形泛型方法在find_generic_method
            # 里优先（按'self.name'判定），不被父模板遮蔽。
            for generic_template, generic_instances in parent._generic_methods.items():
                if generic_template not in cls._generic_methods:
                    cls._generic_methods[generic_template] = generic_instances
            vtable: ClassName = ClassName(self._src_info, [], cls.name + "$$vtable", None, False,
                                          False)
            self.add(vtable, self.clean_namespace(cls.raw_name) + ".$$vtable", None)
            # 实例中保存其类型的TypeInfo指针，供catch与动态转换使用（由构造函数赋值）
            if "$$vtable" not in cls.properties:
                cls.add_property(self._src_info, "$$vtable", VOID_PTR, Modifier.PUBLIC, False)
            # wrapper/unsafe类（及其源码子类）的创建线程令牌字段（见
            # OWNER_THREAD_FIELD_NAME与is_owner_tracked_class）。在此处（类体解析
            # 之前）加入：字段因此位于$$vtable之后、本类成员之前；父类的同名
            # 字段已由末尾的"父类属性复制"带进来时不再添加（继承来的字段位置
            # 以父类为准，布局在各模块、各子类间保持一致）。判据只依赖类自身与
            # 祖先的标记，每个模块读同一条CLASS条目得到同一结果（.vlasymtab由
            # 前端写出，编译期加的字段不会出现在里面，故必须在这里统一补）。
            if is_owner_tracked_class(cls) and OWNER_THREAD_FIELD_NAME not in cls.properties:
                cls.add_property(self._src_info, OWNER_THREAD_FIELD_NAME, UINT64,
                                 Modifier.PRIVATE, False)
        if len(cls._interfaces) > 0:
            # (a) 接口的**其余**父接口（`interface C extends A, B`里的B，见开发
            # 疑问记录261五·D5）：extends列表只有首个进入父链（parent=A），其余
            # 记在_interfaces里。它们的抽象方法必须同样并入本接口的方法表，否则
            # `c.b()`报"Method not found: C.b()"，实现类的检查也漏掉b（经B调用
            # 时按C的槽位数组执行了别的下标）。
            # (b) 类impl的接口：接口声明的抽象方法若本类/祖先没有实现，作为抽象
            # 方法并入方法表——抽象类里`this.area()`要能解析并按虚分派到具体
            # 子类（探针o01_inherit_chain）；具体类漏实现由ClassDef的接口检查
            # 报出。已有实现（含从祖先进来的副本）按虚方法身份去重，不多出一条。
            # 两处同一去重口径：本类型自己声明的优先、父链已并入的次之，
            # 其余按虚方法身份先到者胜。
            extra_interfaces: list[ClassName] = []
            if cls.is_interface:
                for interface in cls._interfaces:
                    if interface.is_interface \
                            and interface.name not in map(lambda i: i.name, extra_interfaces):
                        extra_interfaces.append(interface)
                    interface._collect_interfaces(extra_interfaces, {cls.name, interface.name})
            else:
                extra_interfaces = list(cls._interfaces)
            for interface in extra_interfaces:
                if not interface.is_interface:
                    continue
                for key, method in interface.methods.items():
                    if not method.is_abstract or method.is_static \
                            or method.bare_name in ("__del__", "__new__") or key in cls._methods:
                        continue
                    # 按裸方法名+不含接收者的形参类型去重（C名带所在类前缀，
                    # 不同接口的同名副本前缀不同；见drop_shadowed_interface_
                    # method_copies的说明）
                    if any(existing.bare_name == method.bare_name
                           and existing_key[1][1:] == key[1][1:]
                           for existing_key, existing in cls._methods.items()):
                        continue
                    cls._methods[key] = method
                for generic_template, generic_instances in interface._generic_methods.items():
                    if generic_template not in cls._generic_methods:
                        cls._generic_methods[generic_template] = generic_instances
        item_loc: int = 2
        while not item[item_loc] == "END CLASS":
            item_text: list[str] = item[item_loc].split(" ")
            loc_str: list[str] = item_text[0].split(":")
            loc_tuple: tuple[int, int, int, int] = int(loc_str[0]), int(loc_str[1]), int(loc_str[2]), int(loc_str[3])
            self._src_info.set_loc(*loc_tuple)
            type_name: str = item_text[1].split("%")[0]
            property_name: str = item_text[1].split("%")[1]
            if cls.is_interface and "static" not in item_text[2:] and property_name != "$$vtable":
                # 接口只允许方法和静态属性（$$vtable为编译器内部字段）
                raise CompilerException("Interfaces only allow static properties.", self._src_info)
            if "unsafe" in item_text[2:] and not (cls.is_wrapper or cls.is_unsafe):
                # unsafe成员只允许存在于wrapper类与unsafe类（后者整个实例的内存
                # 都由用户手动管理，显式标注unsafe与类本身的口径一致，
                # 见.ai_changes/0.1/248二.3的答复"请对齐实现"）
                raise CompilerException(
                    "unsafe properties are only allowed in wrapper or unsafe classes.",
                    self._src_info)
            # noinspection PyTypeChecker
            t: TypeName = self[type_name, None]
            # 第268轮起空元组可以作类字段类型（267.txt二.2）。
            cls.add_property(self._src_info, property_name, t, self.__get_modifier(item_text[2:]),
                             "static" in item_text[2:], "unsafe" in item_text[2:])
            if item_loc == len(item) - 1:
                raise CompilerException(f"Unexpected end of class {cls_name}", self._src_info)
            item_loc += 1
        # 类体读完：去掉被本类自己声明遮蔽的接口抽象方法副本（见.ai_changes/0.1/
        # 261五·D5与ClassName.drop_shadowed_interface_method_copies）
        cls.drop_shadowed_interface_method_copies()
        if parent is not None:
            # 在解析完类体后复制父类属性（含object的$refCount、$parent），
            # 子类重新声明的同名属性优先（属性遮蔽）
            for name, prop in parent.properties.items():
                if name not in cls.properties:
                    cls.add_property_object(name, prop)
                    # 该属性属于父类：记录来源，静态存储定义由父类所在模块生成
                    # （见inherited_property_names与D3）
                    cls._inherited_property_names.add(name)
        cls_key_name = cls.self_name if cls.raw_name.startswith(self._namespace_without_import) else cls.raw_name
        if (cls_key_name, None) in self:
            existing_cls = self[cls_key_name, None]
            if existing_cls is cls:
                # 类体解析前的预登记（见上）：不是重名
                pass
            elif isinstance(existing_cls, ClassName) and existing_cls.name == cls.name:
                # 导入条目与已有类C名称一致（如viola.lang.string与编译器内置string）：
                # 仅按限定名注册，保留已有类的裸名注册
                cls_key_name = cls.raw_name
            elif self.is_reserved_builtin_exception(existing_cls) \
                    or (not self.is_builtin_exception_name(existing_cls)
                        and self.is_source_visible(existing_cls)):
                # 与_read_class_decl的同名判定同口径（见.ai_changes/0.1/230一.31）：
                # 本模块未保留的异常族内置类名不构成重名
                raise CompilerException(
                    SymbolTable._name_taken_message("Class", cls_key_name, existing_cls), self._src_info)
            else:
                self.note_shadowed_exception_name(cls_key_name, existing_cls)
        if not cls.is_c_part and not cls.is_wrapper and not cls.is_unsafe:
            # 普通类（含内置类）在**此处**自动注册析构方法：类的方法条目排在CLASS
            # 条目之后，等读完再登记会使重载序号错位（内置类的原生析构由运行库以
            # `$_0`实现，序号一变就链接失败）。普通类不可能声明__del__（见
            # _read_method_decl的同名拒绝），故此处无需看方法表。
            # wrapper类与unsafe类**未声明__del__**时同样由编译器补出（216起），
            # 但它们可以声明__del__，只有读完方法条目才能判断，故在
            # _register_auto_destructors里补（见.ai_changes/0.1/218五）
            del_method = MethodName(
                self._src_info, cls, "__del__", FunctionTypeName(self._src_info, [], []),
                False, False, [], [], Modifier.PUBLIC, True
            )
            # 标记"编译器自动注册"：ClassDef据此与用户书写的__del__区分
            # （见ClassDef.__init__与DestructorDef）
            del_method.is_auto_generated_destructor = True
            cls.add_method("__del__", del_method)
            self.add(del_method, cls_key_name + ".__del__", [cls])
        self.add(cls, cls_key_name, None)
        for arg in generic_args:
            self._restore_name_binding(arg, previous_arg_bindings.get(arg))

    def _find_name_binding(self, name: str) -> Optional[tuple[int, NamedSymbol]]:
        """查找无类型键`(名字, None)`所在的作用域下标与符号（见_restore_name_binding）。"""
        for index in range(len(self._symbols) - 1, -1, -1):
            symbol: Optional[NamedSymbol] = self._symbols[index].get((name, None))
            if symbol is not None:
                return index, symbol
        return None

    def _restore_name_binding(self, name: str,
                              previous: Optional[tuple[int, NamedSymbol]]) -> None:
        """恢复泛型参数登记前的同名绑定（见_read_class_decl）。

        只动**无类型**键（泛型参数按`(名字, None)`登记）；同名函数等带类型键
        不受影响。previous为None时即普通清理（该名字原本不存在）。
        恢复回**原来的作用域下标**而不是当前栈顶：泛型参数在类的临时作用域里
        登记时（符号表读取之外的VM执行期），栈顶作用域随后会被clear_temporaries
        弹出，恢复到栈顶等于把基类型一起丢掉。
        """
        # 只移除**临时登记所在的作用域**（add总写栈顶）里那一条：不能用
        # remove(name)清全部作用域——外层同名绑定（如基类型int32）会被一并
        # 删掉，而previous只恢复内层那一条（影子链断掉，名字彻底消失）。
        if len(self._symbols) > 0:
            self._symbols[-1].pop((name, None), None)
        if previous is not None:
            index, symbol = previous
            target = index if 0 <= index < len(self._symbols) else 0
            self._symbols[target][(name, None)] = symbol
        self._invalidate_symbols_view()

    def _read_enum_decl(self, item: list[str], pre_pass: bool = False) -> None:
        """
        读取枚举类。记载格式如下：
        <枚举类名称>%<枚举类所基于的类名>
        <位置> <成员1>%<枚举类名称>
        <......>

        pre_pass为真时只做预扫描趟的"提前登记"（见_pre_register_class_items与
        _pre_registered_enums）：正式趟读到同一条目时复用这里建好的枚举对象，
        使`class G::<Color>`这类"具体类型实参"判据与声明位置无关（开发疑问
        记录253二.2的答复"可以这样修改"）。
        """
        if item[0].strip() == "":
            raise CompilerException("Enum entry is empty.", self._src_info)
        name_parts: list[str] = item[0].split(" ")
        enum_parts: list[str] = name_parts[0].split("%")
        if len(enum_parts) < 2 or enum_parts[1] == "":
            raise CompilerException(f"Enum {enum_parts[0]} has no based type.", self._src_info)
        item_name: str = enum_parts[0]
        based_type: str = enum_parts[1]
        if (based_type, None) not in self:
            raise CompilerException(f"Based type {based_type} not found.", self._src_info)
        # 预扫描趟登记的枚举对象（见_pre_register_class_items）：正式趟复用，
        # 重名判定的"已有条目"若正是它就不算重名（与_read_class_decl的pre_cls
        # 同一手法）
        pre_enum: Optional[EnumName] = None if pre_pass else self._pre_registered_enums.pop(item_name, None)
        if (item_name, None) in self:
            # 与类/别名同一口径（见.ai_changes/0.1/230一.31）：未显式导入
            # viola.lang.exception时，内置异常族类名不保留，用户的同名枚举顶掉它
            with self.compiler_name_probe():
                existing_enum_name: NamedSymbol = self[item_name, None]
            if existing_enum_name is pre_enum and pre_enum is not None:
                pass
            elif self.is_builtin_exception_name(existing_enum_name) \
                    and not self.is_reserved_builtin_exception(existing_enum_name):
                self.note_shadowed_exception_name(item_name, existing_enum_name, "Enum")
            else:
                raise CompilerException(
                    SymbolTable._name_taken_message("Enum", item_name, existing_enum_name), self._src_info)
        enum_namespace, enum_self_name = SymbolTable._split_qualified_name(item_name)
        if len(enum_namespace) == 0:
            # 未限定的枚举名使用本模块的命名空间
            enum_namespace = self._namespace
        # noinspection PyTypeChecker
        enum: EnumName = pre_enum if pre_enum is not None else \
            EnumName(self._src_info, enum_namespace, enum_self_name, self[based_type, None])
        # 本模块的枚举同时以裸名注册（与类的处理一致）：模块内的使用处
        # （Color.RED、Color c = ...）按裸名解析（见.ai_changes/0.1/160）
        enum_key_name: str = enum.self_name if enum.raw_name.startswith(self._namespace_without_import) \
            else enum.raw_name
        if (enum_key_name, None) in self:
            with self.compiler_name_probe():
                existing = self[enum_key_name, None]
            if existing is pre_enum and pre_enum is not None:
                # 预扫描已按同一个键登记过本枚举：沿用该键重复写入即可（add按
                # 位置覆盖，不报重复）
                pass
            elif isinstance(existing, EnumName) and existing.name == enum.name:
                enum_key_name = enum.raw_name
            elif self.is_builtin_exception_name(existing) and not self.is_reserved_builtin_exception(existing):
                self.note_shadowed_exception_name(enum_key_name, existing, "Enum")
            else:
                raise CompilerException(
                    SymbolTable._name_taken_message("Enum", enum_key_name, existing), self._src_info)
        self.add(enum, enum_key_name, None)
        # 枚举项（见.ai_changes/0.1/236五的D2）：项随符号条目一起导出（格式与类属性
        # 行一致：`<位置> 类型%名称 [修饰符]`，类型位对本读取方无意义），使**导入
        # 方**也能通过`Level.HIGH`取到成员。定义模块自己会再经ADD_ENUM命令登记
        # 一遍（EnumDef.add_enum），同名同C名由add_property按幂等处理。
        for extra in item[1:]:
            line_parts: list[str] = extra.split(" ")
            if len(line_parts) < 2 or "%" not in line_parts[1]:
                continue
            loc_str: list[str] = line_parts[0].split(":")
            if len(loc_str) == 4:
                self._src_info.set_loc(int(loc_str[0]), int(loc_str[1]),
                                       int(loc_str[2]), int(loc_str[3]))
            member_name: str = line_parts[1].split("%")[1]
            prop: GlobalVariableName = GlobalVariableName(
                self._src_info, enum.as_namespace(), member_name, enum)
            enum.add_property(prop)
        if pre_pass:
            # 预扫描趟登记：正式趟按同一个名字取出并复用（见_pre_registered_enums）
            self._pre_registered_enums[enum_parts[0]] = enum

    def __get_parent_class(self, parent_name: str) -> ClassName:
        """获取父类（支持泛型父类，如`Box::<T>`）。

        父类类型文本按类型名解析（见_TypeNameParser）：泛型父类按其类型实参
        得到（含泛型参数的）伪实例——伪实例不产生定义，子类实例化时再按同一
        实参替换为具体实例（见ClassName.instantiation_full与
        ClassName.instantiation，.ai_changes/0.1/196一.3(a)）。
        """
        if (parent_name, None) in self:
            parent: NamedSymbol = self[parent_name, None]
        else:
            parent = self._type_name_parser.parse(self._src_info, parent_name)
        if not isinstance(parent, ClassName):
            # 文本不出现`$parent`这个内部字段名（见.ai_changes/0.1/230五.16）：
            # 用户写的是`class X extends <名>`，报的是"<名>不是类"
            if isinstance(parent, FunctionName):
                detail: str = f"{parent_name} is a function, not a class"
            else:
                detail = f"{parent_name} is not a class"
            raise CompilerException(
                f"Class can not be extended: {detail}.", self._src_info)
        if parent.is_generic_instance:
            # 泛型父类的伪实例（其类型实参仍为泛型参数）须与当前符号表的泛型表
            # 绑定：ClassName.instantiation据该表的实例表把伪实例替换为具体实例，
            # 而实例可能是在别的泛型表中建立的（见.ai_changes/0.1/196一.3(a)）
            parent = copy(parent)
            parent.mark_generic_instance(parent._generic_origin, parent._generic_actual_args,
                                         self._generic_table)
        return parent

    def __get_interface(self, interface_name: str) -> ClassName:
        """获取接口类（用于extends的多个父类型与impl的接口列表）。

        接口名必须是已声明的接口，否则报编译时错误。接口名也可写成泛型接口的
        类型文本（`IF::<int32>`，或泛型类/接口体内的`IF::<T>`，见.ai_changes/0.1/
        249二.11）：此时按类型名解析得到接口的（伪）实例——具体实例参与接口
        槽位数组与分派，伪实例随所属泛型类/接口一同实例化（见_TypeNameParser
        与ClassName.instantiation）。

        名字在符号表里查不到、类型文本也解析不出类型时，仍按按名查表的既有
        报错给出"Type ... not found"（含导入提示），不在这里误报"不是接口"。
        """
        if (interface_name, None) in self:
            interface: Optional[NamedSymbol] = self[interface_name, None]
        else:
            # 类型分析器只认C名式的`$`限定符（见_TypeNameParser与_lookup_symbol
            # 的item2）——限定名`lib.IF::<int32>`先换成`lib$IF::<int32>`再解析，
            # 否则词法分析在"."处报"Unexpected character ."
            interface = self._type_name_parser.parse(
                self._src_info, interface_name.replace(".", "$"))
            if interface is None:
                # 解析不出类型：交由按名查表报出既有的"Type ... not found"
                # （此处必然抛出；返回值仅用于类型收窄）
                interface = self[interface_name, None]
        if not isinstance(interface, ClassName) or not interface.is_interface:
            raise CompilerException(f"{interface_name} is not an interface.", self._src_info)
        if interface.is_generic_instance:
            # 泛型接口的（伪）实例与当前符号表的泛型表绑定，理由同父类
            # （见__get_parent_class）：模板体内的`impl IF::<T>`是伪实例，
            # 所属泛型类实例化时要经本表的实例表替换为具体实例
            interface = copy(interface)
            interface.mark_generic_instance(interface._generic_origin,
                                            interface._generic_actual_args,
                                            self._generic_table)
        return interface

    def __get_modifier(self, item: list[str]) -> Modifier:
        """
        获取访问权限级别。

        0.1起：无访问修饰符的默认情况为public（原为protected）。
        """
        is_public: bool = "public" in item
        is_private: bool = "private" in item
        is_protected: bool = "protected" in item
        if not is_public and not is_private and not is_protected:
            is_public = True
        # 措辞用中性的"Declaration"（见.ai_changes/0.1/264二.9）：本方法同时服务于
        # 方法、属性、自由函数与类声明，原先一律写"Method"，自由函数
        # `public private fn f()`的报错因此把函数说成方法。
        if is_public and is_private:
            raise CompilerException("Declaration cannot be both public and private at the same time.", self._src_info)
        if is_public and is_protected:
            raise CompilerException("Declaration cannot be both public and protected at the same time.", self._src_info)
        if is_private and is_protected:
            raise CompilerException("Declaration cannot be both private and protected at the same time.", self._src_info)
        if not is_public and not is_private and not is_protected:
            raise CompilerException("Declaration must be either public, private or protected.", self._src_info)
        if is_public:
            modifier: Modifier = Modifier.PUBLIC
        elif is_private:
            modifier = Modifier.PRIVATE
        else:
            modifier = Modifier.PROTECTED
        return modifier


class VariableState(Enum):
    """
    变量状态枚举类。
    UNDECLARED: 未声明。
    DECLARED: 已声明。
    ASYNC_ASSIGNED: 异步赋值。
    ASSIGNED: 已赋值。
    """

    def __gt__(self, other: "VariableState") -> bool:
        return self.value > other.value

    def __lt__(self, other: "VariableState") -> bool:
        return self.value < other.value

    UNDECLARED = 0
    DECLARED = 1
    ASYNC_ASSIGNED = 2
    ASSIGNED = 3


class VariableStateTable:
    """
    变量状态表。
    """

    def __contains__(self, item: VariableName) -> bool:
        """
        检查表是否包含某个变量。
        """
        return item in self.state

    def __getitem__(self, item: VariableName) -> VariableState:
        """
        获取变量的状态。
        """
        if item not in self:
            raise InternalCompilerException(f"Variable {item.name} not found.", SourceInfo(""))
        return self.state[item]

    def __init__(self, path: str = "", workspace: str = "") -> None:
        """
        创建表。
        path: 源代码目录。
        workspace: 根目录。
        """
        self._path: str = path
        # 命名空间与SymbolTable同一口径（去掉扩展名、按工作区相对路径；模块在工作区
        # 之外时相对VIOLA_HOME，见.ai_changes/0.1/230五.16——本表原先没去掉扩展名，
        # 得到的命名空间是`main.vla`而不是符号们用的`main`）
        if path and workspace:
            rel: str = os.path.relpath(os.path.splitext(path)[0], workspace)
            if rel.startswith("..") and "VIOLA_HOME" in os.environ:
                for lib_root in os.environ["VIOLA_HOME"].split(";" if os.name == "nt" else ":"):
                    lib_root = lib_root.strip()
                    if lib_root == "":
                        continue
                    try:
                        rel_in_lib: str = os.path.relpath(os.path.splitext(path)[0], lib_root)
                    except ValueError:
                        continue
                    if not rel_in_lib.startswith(".."):
                        rel = rel_in_lib
                        break
            dir_list: list[str] = rel.replace("-", "_").split(os.sep)
        else:
            dir_list: list[str] = []
        self._namespace: list[NamespaceName] = list(map(lambda x: NamespaceName(x), dir_list))
        self._state: list[dict[VariableName, VariableState]] = [{}]

    def __setitem__(self, key: VariableName, value: VariableState) -> None:
        """
        设置变量状态。
        """
        self._state[-1][key] = value

    def add_scope(self) -> None:
        """
        添加作用域。
        """
        self._state.append({})

    @property
    def assigned_variables(self) -> list[VariableName]:
        """
        获取所有已赋值变量。
        """
        return [k for k, v in self.state.items() if v == VariableState.ASSIGNED]

    @property
    def last_scope(self) -> dict[VariableName, VariableState]:
        return self._state[-1]

    def pop_scope(self) -> None:
        """
        弹出作用域。
        """
        self._state.pop()

    def set_assigned(self, variables: list[VariableName], src_info: Optional[SourceInfo] = None) -> None:
        """把变量登记为"已赋值"；已经赋值过的变量报编译错误。

        :param variables: 本次被赋值的变量。
        :param src_info: 本次赋值处的位置信息（调用方给出）。原先报错一律用
            变量**声明处**的位置，用户看到的是"声明那一行有问题"——而真正的问题
            在这次赋值上（`int32 x = 0; ... x = 5;`），位置指错行会误导排查。
            给出时按此位置报错，并把声明位置写进消息里（见.ai_changes/0.1/211五）。
        """
        for variable in variables:
            if variable in self and self[variable] == VariableState.ASSIGNED:
                raise CompilerException(self._assigned_conflict_message(variable),
                                        src_info if src_info is not None else variable.src_info)
            self[variable] = VariableState.ASSIGNED

    def _assigned_conflict_message(self, variable: VariableName) -> str:
        """重复赋值的报错文本：附上声明位置，便于找到第一次赋值（见.ai_changes/0.1/211五）。

        变量名按源码写法给出（见display_variable_name与.ai_changes/0.1/230五.16）：
        原先是`raw_name`，模块级变量因此显示成`main.x`。
        """
        return (f"Variable {self.display_variable_name(variable)} is already assigned (it is declared at "
                f"{variable.src_info.path} line {variable.src_info.lineno} "
                f"col {variable.src_info.start_col}).")

    def set_declared(self, variables: list[VariableName], src_info: Optional[SourceInfo] = None) -> None:
        """把变量登记为"已声明"；同名的既有登记报编译错误。

        :param src_info: 本次声明处的位置信息（调用方给出）。原先一律用
            `variable.src_info`——声明语句在登记之前才创建变量对象，其位置**就是**
            本次声明处，故位置本已正确；本参数与set_assigned统一接口，使报错位置
            的来源显式（见.ai_changes/0.1/214二.12）。消息里另附先前那次登记的位置。
        """
        for variable in variables:
            if variable in self and self[variable].value >= VariableState.DECLARED.value:
                raise CompilerException(self._declared_conflict_message(variable),
                                        src_info if src_info is not None else variable.src_info)
            self[variable] = VariableState.DECLARED

    def set_async_assigned(self, variables: list[VariableName], src_info: Optional[SourceInfo] = None) -> None:
        """把变量登记为"异步赋值"；已异步赋值的变量报编译错误。

        :param src_info: 本次异步赋值处的位置信息（调用方给出），口径与
            set_assigned一致；消息里附先前那次登记的位置（见.ai_changes/0.1/214二.12）。
        """
        for variable in variables:
            if variable in self and self[variable].value == VariableState.ASYNC_ASSIGNED.value:
                raise CompilerException(
                    f"Variable {variable.raw_name} is already async assigned "
                    f"({self._previous_registration_position_text(variable)}).",
                    src_info if src_info is not None else variable.src_info)
            self[variable] = VariableState.ASYNC_ASSIGNED

    def _previous_registration(self, variable: VariableName) -> Optional[VariableName]:
        """获取状态表中与给定变量同名的既有登记（先前那次声明/赋值处的变量对象）。

        状态表按键判等（名字相同的变量是同一个键），但键是**先前**那个变量对象，
        其src_info指先前那次声明/赋值；本次传入的变量对象的位置则是本次声明/赋值处
        （见.ai_changes/0.1/214二.12：报错位置与消息里的"先前位置"要分开取用）。
        """
        for key in self.state:
            if key == variable:
                return key
        return None

    def display_variable_name(self, variable: VariableName) -> str:
        """获取报错文本里的变量名（源码写法，见.ai_changes/0.1/230五.16）。

        与SymbolTable.display_variable_name同一口径：模块级变量的`raw_name`是
        `<模块命名空间>.<自身名>`（如`main.dup`），本模块的变量去掉这段前缀，
        其余保留限定名。
        """
        raw: str = variable.raw_name
        if len(self._namespace) > 0:
            prefix: str = ".".join(part.name for part in self._namespace) + "."
            if raw.startswith(prefix):
                return raw[len(prefix):]
        return raw

    def _previous_registration_position_text(self, variable: VariableName) -> str:
        """拼出"先前登记在哪里"的文本（见.ai_changes/0.1/214二.12）。"""
        previous: Optional[VariableName] = self._previous_registration(variable)
        where: VariableName = previous if previous is not None else variable
        return (f"it is declared at {where.src_info.path} line {where.src_info.lineno} "
                f"col {where.src_info.start_col}")

    def _declared_conflict_message(self, variable: VariableName) -> str:
        """获取"变量已声明"的报错文本（见.ai_changes/0.1/209一.2b）。

        冲突的另一方若是返回值槽位，用户只看得到函数体里的这处声明——同名槽位由
        函数的返回列表（`-> (int r)`）给出、不在函数体内——报错因此显得没有来由。
        此时在文本里点明冲突方是所在函数的返回值槽位，用户即知道该改哪一处的名字。
        位置文本（"先前那次登记在哪里"）自.ai_changes/0.1/214二.12起与set_assigned
        统一：报错位置指向本次声明处，消息里附上先前的位置。
        """
        message: str = (f"Variable {self.display_variable_name(variable)} is already declared "
                        f"({self._previous_registration_position_text(variable)}).")
        if variable.is_return:
            return message
        conflict_is_return_slot: bool = any(
            k.is_return for k in self.state if k == variable)
        if not conflict_is_return_slot:
            return message
        return message + \
            " The name is also used by the return slot of the enclosing function" \
            " (given in its return list): rename either the local variable or the" \
            " return slot."

    def is_outer_scope_variable(self, variable: VariableName) -> bool:
        """判断变量是否登记在**当前作用域之外**（外层函数的局部量等）。

        闭包体有自己的作用域（SqDef创建时压入）：写外层局部量的报错据此选择
        闭包专用文案（见.ai_changes/0.1/252二.7）。本闭包自己的形参/返回值槽位与
        体内声明的局部量都在最内层作用域，返回False。
        """
        if variable in self._state[-1]:
            return False
        return any(variable in scope for scope in self._state[:-1])

    @property
    def state(self) -> dict[VariableName, VariableState]:
        """
        获取变量状态字典。
        """
        result = {}
        for state in self._state:
            result.update(state)
        return result

    def update(self, other: dict[VariableName, VariableState]) -> None:
        """
        更新变量状态。
        """
        self._state[-1].update(other)
