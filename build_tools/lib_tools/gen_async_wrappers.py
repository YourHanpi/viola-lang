# -*- coding: utf-8 -*-
"""为原生（声明式）函数批量生成$async实现与相关元组结构体。

背景（.ai_changes/0.1/106）：编译器只为有函数体的定义生成异步包装
（定义处生成`<C名>$async`），声明式（以";"结尾）的原生函数没有异步包装。
本脚本按编译器的异步调用约定为这些函数生成$async实现，供运行库链接。

覆盖两类声明（见.ai_changes/0.1/218二.4）：

  1. 模块级函数声明（`sq f(...) -> (...);`）；
  2. `wrapper class <名> { ... }`类体**内**的方法声明（如viola.lang.vla的
     `wrapper class string`、viola.io.vla的`wrapper class file`、viola.os.vla的
     `wrapper class Stat/StatVFS`）。这些方法的C名形如
     `<命名空间>$<类名>$<方法名>$_<重载序号>`，首个重载的序号是0
     （如viola$lang$string$__getitem__$_0/`$_1`）；实例方法带接收者形参`_this`，
     静态方法不带——规则与编译器一致（见symbol.py的ClassName.add_method、
     MethodName.set_cls与MethodName.__init__）。

涉及wrapper类（viola.lang.string、viola.io.file、viola.os.Stat/StatVFS）的
原生函数同样支持：这些类的结构体定义由运行库头文件runtime.h提供，本文件直接
包含该头文件即可（见.ai_changes/0.1/113）。用法见下方“用法”，生成的
native_async.c 覆盖 viola.math / viola.stat / viola.threads / viola.lang /
viola.io / viola.os / viola.os.path / viola.lang.exception / viola.util.json /
viola.util.hashmap。

native_async.c 由本脚本整体重写，因此每次修改运行库声明文件（.vla）后都应
重新生成（生成前会自动校验wrapper类的结构体与runtime.h一致，见.ai_changes/0.1/118）。
生成 native_async.c 所用的命令（在viola_libs目录下执行）：

    python ../build_tools/lib_tools/gen_async_wrappers.py \
        viola/math.vla viola/stat.vla viola/threads.vla viola/lang.vla \
        viola/io.vla viola/os.vla viola/os/path.vla viola/lang/exception.vla \
        viola/util/json.vla viola/util/hashmap.vla \
        --root . -o viola/native_async.c

异步包装的C签名（与编译器生成的完全一致）：
    void <C名>$async(<参数元组> * params, <返回元组> * returns,
                     viola$threads$Listener *listener);

用法：
    python gen_async_wrappers.py <file.vla> [<file.vla> ...] \
        --root <viola_libs目录> -o <输出.c>

    - <file.vla>：含原生函数声明的Viola声明文件（如viola/math.vla）
    - --root：命名空间根目录（.vla路径相对该目录即为命名空间，缺省为当前目录）
    - -o：输出C文件（缺省输出到标准输出）

生成内容：
    1. 各函数参数元组/返回元组的typedef（带与编译器一致的include guard，
       与编译器生成的同名结构体互不冲突）；
    2. 各函数的$async实现（解包参数 → 调用同步函数 → 写回返回值；捕获异常时
       **不**在包装体里向stderr上报、也不释放它，只把异常重新发布到listener
       供等待方取回——与编译器为有函数体的函数生成的包装体同一口径，见
       definition.py的SqDef._get_async_body与.ai_changes/0.1/197一.4）。
"""
from __future__ import annotations

import argparse
import os
import sys
from typing import Iterator, Optional

# Viola类型名 -> C类型名（覆盖运行库声明文件中所用的类型）
# 值类型（基本数据类型）的C形式即为类型名本身
TYPE_MAP: dict[str, str] = {
    "bool": "viola$lang$bool",
    "int": "viola$lang$int",
    "int8": "viola$lang$int8",
    "int16": "viola$lang$int16",
    "int32": "viola$lang$int32",
    "int64": "viola$lang$int64",
    "uint": "viola$lang$uint",
    "uint8": "viola$lang$uint8",
    "uint16": "viola$lang$uint16",
    "uint32": "viola$lang$uint32",
    "uint64": "viola$lang$uint64",
    "size_t": "viola$lang$uint64",
    "float": "viola$lang$float",
    "float32": "viola$lang$float32",
    "float64": "viola$lang$float64",
    "double": "viola$lang$double",
    "float128": "viola$lang$float128",
    "byte": "viola$lang$uint8",
    # ptr是编译器的基础类型（symbol.py的VOID_PTR，C层是
    # `typedef void *viola$lang$ptr`）：形参即viola$lang$ptr本身、输出形参为
    # viola$lang$ptr *，与其它基础类型同一规则。原先登记在OBJECT_TYPE_MAP里会
    # 多出一级指针（形参写成viola$lang$ptr *），与运行库的实现不符——只是此前
    # 没有任何声明用到ptr，故一直未暴露（viola$lang$string$__new__$_0是第一条，
    # 见.ai_changes/0.1/218二.4）
    "ptr": "viola$lang$ptr",
}
# 对象类型（C层为结构体指针）：形参用一级指针、输出形参用二级指针
OBJECT_TYPE_MAP: dict[str, str] = {
    "string": "viola$lang$string",
    "object": "viola$lang$object",
    # slice（viola.lang.slice）是编译器的内置类型，C结构体定义在runtime.h
    "slice": "viola$lang$slice",
    "file": "viola$io$file",
    # 运行库中的包装类（wrapper class）：C名称为<命名空间>$<类名>
    "Stat": "viola$os$Stat",
    "StatVFS": "viola$os$StatVFS",
}
# 指针类型（用于决定局部变量是否初始化为NULL）
POINTER_SUFFIX: str = " *"
TUPLE_PREFIX: str = "viola$collections$Tuple"
LISTENER_T: str = "viola$threads$Listener"
EXCEPTION_T: str = "viola$lang$exception$Exception"
EXCEPTION_DEL_NAME: str = "viola$lang$exception$Exception$__del__$_0"
# 重新发布异常到listener槽位时先记的这一次持有（写法与编译器definition.py的
# retain_text一致，见gen_async_wrapper的$$_async_err分支）
RETAIN_EXC_TEXT: str = "if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }"
# 调用点取回被调方重写进listener的异常时经它合并（"后抛优先 + 上下文链"，
# 与编译器调用点一致，见.ai_changes/0.1/217二.3）
RAISE_EXC_NAME: str = "viola$lang$exception$raise"

def is_c_identifier_start(c: str) -> bool:
    """判断字符能否作为C标识符的首字符（等价于正则的[A-Za-z_]）。"""
    return c == "_" or ("a" <= c <= "z") or ("A" <= c <= "Z")


def is_c_identifier_char(c: str) -> bool:
    """判断字符能否作为C标识符的后续字符（等价于正则的[A-Za-z0-9_]）。"""
    return is_c_identifier_start(c) or ("0" <= c <= "9")


def strip_default_value(text: str) -> str:
    """去掉参数/返回值写法中的默认值部分（形如"string text = \\"\\""）。

    等价于原先的DEFAULT_VALUE_PATTERN.sub("", ...)：删除首个"="及其后的全部内容，
    并去掉"="之前的空白。
    """
    index: int = text.find("=")
    if index < 0:
        return text
    return text[:index].rstrip()


def parse_decl_text(line: str) -> Optional[tuple[str, str, str, Optional[str]]]:
    """解析原生函数声明行。

    对应原DECL_PATTERN：
        ^\\s*(?:sq|fn)\\s+([A-Za-z_][A-Za-z0-9_]*)\\s*
        \\((.*?)\\)\\s*->\\s*\\((.*?)\\)(?:\\s*=\\s*cpart\\s+sq\\s+(?:"([^"]+)"|([A-Za-z_][A-Za-z0-9_]*)))?\\s*;\\s*$
    返回(函数名, 参数列表文本, 返回值列表文本, 显式C名)，非声明行返回None。
    """
    # 行尾的分号之后允许有空白（含换行）
    text: str = line.strip()
    if not text.endswith(";"):
        return None
    text = text[:-1].rstrip()
    for keyword in ("sq", "fn"):
        if not text.startswith(keyword):
            continue
        rest: str = text[len(keyword):]
        if not rest[:1].isspace():
            continue
        rest = rest.lstrip()
        name_end: int = 0
        while name_end < len(rest) and is_c_identifier_char(rest[name_end]):
            name_end += 1
        name: str = rest[:name_end]
        if name == "" or not is_c_identifier_start(name[0]):
            return None
        rest = rest[name_end:].lstrip()
        if not rest.startswith("("):
            return None
        # 参数列表与返回值列表均取到本层的第一个右括号（声明中不含嵌套括号）
        args_end: int = rest.find(")", 1)
        if args_end < 0:
            return None
        args_text: str = rest[1:args_end]
        rest = rest[args_end + 1:].lstrip()
        if not rest.startswith("->"):
            return None
        rest = rest[2:].lstrip()
        if not rest.startswith("("):
            return None
        rets_end: int = rest.find(")", 1)
        if rets_end < 0:
            return None
        rets_text: str = rest[1:rets_end]
        rest = rest[rets_end + 1:].strip()
        explicit_c_name: Optional[str] = None
        # 显式C名（见.ai_changes/0.1/213二.4）：`= cpart sq <C名>;`，取代原先的
        # `cname "..."`关键字。C名可以写成字符串（带`$`的C名）或裸标识符。
        if rest.startswith("= cpart sq"):
            rest = rest[len("= cpart sq"):].lstrip()
            if rest.startswith('"'):
                quote_end: int = rest.find('"', 1)
                if quote_end < 0:
                    return None
                explicit_c_name = rest[1:quote_end]
                rest = rest[quote_end + 1:].strip()
            else:
                name_end: int = 0
                while name_end < len(rest) and is_c_identifier_char(rest[name_end]):
                    name_end += 1
                if name_end == 0:
                    return None
                explicit_c_name = rest[:name_end]
                rest = rest[name_end:].strip()
        if rest != "":
            return None
        return name, args_text, rets_text, explicit_c_name
    return None


class FuncDecl:
    """一条原生函数声明。args/rets的元素为(名称, CType)。"""

    def __init__(self, name: str, args: list[tuple[str, "CType"]],
                 rets: list[tuple[str, "CType"]], c_name: str, src: str,
                 is_static: bool = False, is_method: bool = False) -> None:
        self.name: str = name
        self.args: list[tuple[str, CType]] = args
        self.rets: list[tuple[str, CType]] = rets
        self.c_name: str = c_name
        self.src: str = src
        # 是否为类体内的静态方法（没有接收者形参；见parse_class_method_line）
        self.is_static: bool = is_static
        # 是否为wrapper类类体内的方法声明（而非模块级函数声明）：按"模块级名字"
        # 与CPython的属性表对照的调用方（check_platform_conformance.py）要排除
        # 它们——方法名（如__del__）不是模块级名字
        self.is_method: bool = is_method

    @property
    def async_name(self) -> str:
        return f"{self.c_name}$async"


def c_safe_type_name(c_type: str) -> str:
    """与编译器FunctionTypeName._c_safe_type_name一致的C名安全化。

    与编译器侧utils.text_utils.sanitize_c_identifier保持同样的规则：
    不属于[A-Za-z0-9_$]的字符逐个替换为"$"（非ASCII字符同样替换）。
    """
    return "".join(c if (c == "$" or is_c_identifier_char(c)) else "$" for c in c_type)


def tuple_c_name(types: list[str]) -> str:
    """获取类型元组的C名称（与编译器生成的元组结构体名一致）。

    成员写作"长度$成员C名"（长度按sanitize之后的C名算），与编译器的
    TupleTypeName.c_name_of_names逐字一致（见.ai_changes/0.1/219）：不加长度前缀
    时"一元组的数组"与"以数组为唯一成员的元组"会拼出同一个C名，同一程序里
    同时出现即C层的typedef重定义。成员为空时仍是TUPLE_PREFIX + "$"。
    """
    names: list[str] = [c_safe_type_name(t) for t in types]
    parts: list[str] = []
    for name in names:
        parts.append(f"{len(name)}${name}")
    return TUPLE_PREFIX + "$" + "$".join(parts)


class CType:
    """一个Viola类型对应的C形式。

    name为C类型名（用于元组/数组结构体命名），calling为形参写法，
    assigning为输出形参（返回值）写法，element为数组元素类型（非数组为None）。
    """

    def __init__(self, name: str, calling: str, assigning: str,
                 element: Optional["CType"] = None) -> None:
        self.name: str = name
        self.calling: str = calling
        self.assigning: str = assigning
        self.element: Optional[CType] = element

    @property
    def is_pointer(self) -> bool:
        return self.calling.endswith("*")


def parse_type(text: str, where: str, class_names: Optional[dict[str, str]] = None,
               this_c_name: Optional[str] = None) -> CType:
    """将Viola类型名转换为C类型。

    class_names：类名 -> C名（声明文件中wrapper类的裸名映射，见
    collect_class_c_names）；缺省时只认TYPE_MAP/OBJECT_TYPE_MAP中的类型名。
    this_c_name：`this`的C名（即所在类自己的C名）；只在一行声明属于某个
    类体时给出（见parse_class_method_line与.ai_changes/0.1/218二.4）。
    """
    text = text.strip()
    if text == "this":
        # 构造函数返回值（`-> (this)`）：C层是该类自己的结构体指针
        if this_c_name is None:
            raise ValueError(f"{where}: this 只能出现在类体内的方法声明中")
        return CType(this_c_name, this_c_name + " *", this_c_name + " **")
    if text.endswith("[]"):
        # 数组类型：C名为<元素C名>$$array，形参为指针，输出形参为二级指针
        element: CType = parse_type(text[:-2], where, class_names, this_c_name)
        array_name: str = element.name + "$$array"
        return CType(array_name, array_name + " *", array_name + " **", element)
    if text in TYPE_MAP:
        name: str = TYPE_MAP[text]
        return CType(name, name, name + " *")
    if text in OBJECT_TYPE_MAP:
        name = OBJECT_TYPE_MAP[text]
        return CType(name, name + " *", name + " **")
    if class_names is not None and text in class_names:
        # 声明文件里声明过的类（wrapper类）：C名为<命名空间>$<类名>
        name = class_names[text]
        return CType(name, name + " *", name + " **")
    raise ValueError(f"{where}: 未知类型 {text!r}（请在TYPE_MAP/OBJECT_TYPE_MAP中补充）")


def parse_arg_list(text: str, where: str, class_names: Optional[dict[str, str]] = None,
                   this_c_name: Optional[str] = None) -> list[tuple[str, CType]]:
    """解析"<类型> <名字>, ..."形式的形参表（可带默认值）。"""
    result: list[tuple[str, CType]] = []
    for item in filter(lambda x: x.strip() != "", text.split(",")):
        parts = strip_default_value(item.strip()).rsplit(" ", 1)
        if len(parts) != 2:
            raise ValueError(f"{where}: 参数写法无法识别：{item!r}")
        result.append((parts[1].strip(), parse_type(parts[0], where, class_names, this_c_name)))
    return result


def parse_ret_list(text: str, where: str, class_names: Optional[dict[str, str]] = None,
                   this_c_name: Optional[str] = None) -> list[tuple[str, CType]]:
    """解析"<类型> <名字>, ..."形式的返回值表。

    构造函数的返回值写成`-> (this)`（不带名字）：编译器把它记为"<类名>%_this"
    （见global_parser的`rets = [f"{cls_name}%_this"]`），故这里同样取`_this`，
    使生成的同步原型与运行库实现逐字一致（见.ai_changes/0.1/218二.4）。
    """
    result: list[tuple[str, CType]] = []
    for item in filter(lambda x: x.strip() != "", text.split(",")):
        item = item.strip()
        if item == "this":
            result.append(("_this", parse_type(item, where, class_names, this_c_name)))
            continue
        parts = item.rsplit(" ", 1)
        if len(parts) != 2:
            raise ValueError(f"{where}: 返回值写法无法识别：{item!r}")
        result.append((parts[1].strip(), parse_type(parts[0], where, class_names, this_c_name)))
    return result


def gen_array_def(array_type: CType) -> str:
    """生成数组结构体的typedef（带与编译器一致的include guard）。

    data字段的类型是元素的"输出形参"写法，即元素类型再加一级指针：基本类型
    得到`viola$lang$uint16 *data`、对象类型（元素本身已是指针）得到
    `viola$lang$string **data`（与编译器的ArrayTypeName.c_typedef_text用
    `elem.c_assigning_name`、runtime.h/lang/string.h的运行库数组结构体三处
    一致）。原先只给对象类型多加一级指针，基本类型（uint8/float64等）的data
    写成非指针，与另外两处不一致——只是这些结构体在runtime.h/string.h里有
    同名include guard（形如_VIOLA_ARRAY_T_...），实际编译到时用的是那里的
    定义，故一直未暴露（见.ai_changes/0.1/218二.4）。
    """
    assert array_type.element is not None
    element: CType = array_type.element
    data_type: str = element.calling + "*"
    guard = "_VIOLA_ARRAY_T_" + c_safe_type_name(array_type.name)
    return "\n".join([
        f"#ifndef {guard}",
        f"#define {guard}",
        f"typedef struct {array_type.name} {{",
        "\tviola$lang$atomic_uint32 $refCount;",
        "\tviola$lang$ptr $parent;",
        # 运行期类型信息（偏移16），与编译器symbol.py的_array_type_decl_text、
        # runtime.h的运行库数组结构体三处必须一致（见.ai_changes/0.1/216）
        "\tviola$lang$ptr $$vtable;",
        f"\t{data_type} data;",
        "\tviola$lang$uint64 size;",
        f"}} {array_type.name};",
        "#endif",
    ])


def parse_decl_line(line: str, namespace: str, overload_counts: dict[str, int],
                    class_names: Optional[dict[str, str]] = None) -> Optional[FuncDecl]:
    """解析一行模块级原生函数声明，非声明行返回None。"""
    match = parse_decl_text(line)
    if match is None:
        return None
    name, args_text, rets_text, explicit_c_name = match
    args: list[tuple[str, CType]] = parse_arg_list(args_text, line.strip(), class_names)
    rets: list[tuple[str, CType]] = parse_ret_list(rets_text, line.strip(), class_names)
    if explicit_c_name is not None:
        c_name = explicit_c_name
    else:
        # 与编译器一致：原生函数的第2个及以后的重载追加$_N序号
        times = overload_counts.get(name, 0)
        overload_counts[name] = times + 1
        c_name = f"{namespace}${name}" + (f"$_{times}" if times > 0 else "")
    return FuncDecl(name, args, rets, c_name, line.strip())


def namespace_of(path: str, root: str) -> str:
    """由.vla路径相对根目录得到命名空间（与编译器的规则一致）。"""
    rel = os.path.relpath(os.path.abspath(path), os.path.abspath(root))
    rel = os.path.splitext(rel)[0]
    # 等价于原先的re.split(r"[\\/]", rel)：两种路径分隔符均作为分隔符
    parts = rel.replace("\\", "/").split("/")
    return "$".join(parts)


def collect_class_c_names(paths: list[str], root: str) -> dict[str, str]:
    """收集声明文件里各wrapper类的 裸类名 -> C名 映射。

    供两种解析使用：类体内声明的方法名里要带类的C名；方法/函数的形参、
    返回值写成裸类名时（如`-> (Stat result)`）也要换成C名。同一裸类名若在
    多个声明文件里出现，先出现的优先（本表只用于解析裸名引用，方法名的
    命名空间取自所在文件，不受影响）。
    """
    result: dict[str, str] = {}
    for path in paths:
        namespace = namespace_of(path, root)
        for cls_name, _parent, _body in iter_wrapper_class_bodies(path):
            if cls_name not in result:
                result[cls_name] = f"{namespace}${cls_name}"
    return result


def collect_decls(paths: list[str], root: str) -> list[FuncDecl]:
    """收集所有声明文件中的原生函数声明（模块级函数与wrapper类类体内的方法）。

    类体内的方法声明同样是原生（声明式）函数：编译器只为有函数体的定义生成
    $async包装，故这些方法的$async实现也由本脚本生成（见.ai_changes/0.1/218二.4）。
    """
    class_names: dict[str, str] = collect_class_c_names(paths, root)
    result: list[FuncDecl] = []
    for path in paths:
        namespace = namespace_of(path, root)
        overload_counts: dict[str, int] = {}
        # newline=""：按原样读入（生成端只写LF；避免Windows上文本模式把CRLF
        # 归一化，破坏"逐字节比对提交产物"的检查，见.ai_changes/0.1/228一.35）
        with open(path, encoding="utf-8", newline="") as f:
            for line in f:
                decl = parse_decl_line(line, namespace, overload_counts, class_names)
                if decl is not None:
                    result.append(decl)
        for cls_name, _parent, body in iter_wrapper_class_bodies(path):
            cls_c_name: str = f"{namespace}${cls_name}"
            method_overload_counts: dict[str, int] = {}
            for line in body:
                decl = parse_class_method_line(line, cls_c_name, class_names,
                                               method_overload_counts)
                if decl is not None:
                    result.append(decl)
    return result


# wrapper类结构体的固定前缀字段（与编译器生成的类结构体布局一致）：
# $refCount/$parent来自object类（见symbol.py中Object.add_property），
# $$vtable由编译器为每个类自动添加
WRAPPER_STRUCT_PREFIX: list[tuple[str, str]] = [
    ("$refCount", "viola$lang$atomic_uint32"),
    ("$parent", "viola$lang$ptr"),
    ("$$vtable", "viola$lang$ptr"),
]
# 允许出现在声明字段之后的运行库内部字段（wrapper类的C实现自用，
# 不在.vla中声明）。运行时新增此类字段需同步更新此表。
RUNTIME_INTERNAL_FIELDS: dict[str, list[str]] = {
    "viola$io$file": ["fp", "isPopen", "readable", "writable", "modeChar",
                      "encoding", "pendingLength", "pendingBytes"],
    # Exception的message与"被抑制的异常"链表由运行库维护（见.ai_changes/0.1/214五：
    # 这几个字段自196/213轮加入后未在本表登记，于是校验一直报"内部字段不一致"，
    # 使用者只能以--skip-struct-check绕过——校验因而形同失效）
    # $file/$line为抛出点位置（见.ai_changes/0.1/216：what()据此追加"\tat <文件> line <行>"）
    "viola$lang$exception$Exception": ["message", "$suppressed", "$suppressedNext", "$file", "$line"],
}
# 布局不由.vla声明决定的wrapper类：其C结构体由编译器内置类型或运行库
# 自行定义（.vla声明仅列出方法），无法据声明推导字段，故跳过校验。
LAYOUT_NOT_FROM_VLA: dict[str, str] = {
    "viola$lang$string": "编译器内置类型StringTypeName，布局由编译器与运行库维护",
    # 下面四个同理（见.ai_changes/0.1/214五）：function.vla里的这三个类只有空声明
    # 与服务方法，成员表在注释里说明"以内置注册为准"；SyncPtr/AsyncPtr本身是
    # 函数指针typedef、不是结构体；_Request的布局定义在global_resource_manager.h。
    "viola$lang$function$Function": "编译器内置类型的封装，布局以内置注册为准",
    "viola$lang$function$SyncPtr": "同步函数指针的类型别名，不是结构体",
    "viola$lang$function$AsyncPtr": "异步函数指针的类型别名，不是结构体",
    "viola$lang$global_resource_manager$_Request": "运行库内部请求结构体，布局定义在global_resource_manager.h",
}

def parse_wrapper_class_line(line: str) -> Optional[tuple[str, Optional[str]]]:
    """识别wrapper类声明的起始行，返回(类名, 父类名或None)。

    对应的原WRAPPER_CLASS_PATTERN：
        ^\\s*wrapper\\s+class\\s+([A-Za-z_][A-Za-z0-9_]*)\\s*\\{
    原先要求名称之后**直接**是左花括号，于是
    `wrapper class LookupError extends Exception {`整段被跳过——类体里声明的
    原生方法没有$async包装，`async`调用会在链接期报undefined symbol
    （见.ai_changes/0.1/228一.36）。现在名称与`{`之间接受可选的`extends <父类名>`
    子句（父类名可写成带"."的限定名），例如：
        wrapper class Exception {
        wrapper class LookupError extends Exception {
        wrapper class IndexError extends viola.lang.exception.LookupError {
    `{`之后的内容仍不参与匹配。
    """
    text: str = line.strip()
    for keyword in ("wrapper", "class"):
        if not text.startswith(keyword):
            return None
        text = text[len(keyword):]
        if not text[:1].isspace():
            return None
        text = text.lstrip()
    name_end: int = 0
    while name_end < len(text) and is_c_identifier_char(text[name_end]):
        name_end += 1
    name: str = text[:name_end]
    if name == "" or not is_c_identifier_start(name[0]) or name == "extends":
        # `extends`是词法关键字（lexer.py），不能作类名：`wrapper class extends {`
        # 不是合法声明（原先会被当成名为"extends"的类，整段后续内容被吞掉）
        return None
    rest: str = text[name_end:]
    brace_pos: int = rest.find("{")
    if brace_pos < 0:
        return None
    # 名称与`{`之间只允许`extends <限定名>`与空白；其它词法一律不认，避免把
    # 方法声明一类的行误认成类声明
    tail: str = rest[:brace_pos].strip()
    parent: Optional[str] = None
    if tail != "":
        if not tail.startswith("extends") or not tail[len("extends"):len("extends") + 1].isspace():
            return None
        parent_text: str = tail[len("extends"):].strip()
        if parent_text == "":
            return None
        for part in parent_text.split("."):
            if part == "" or not is_c_identifier_start(part[0]):
                return None
            for c in part[1:]:
                if not is_c_identifier_char(c):
                    return None
        parent = parent_text
    return name, parent


def is_class_end_line(line: str) -> bool:
    """判断该行是否为单独的右花括号（对应原CLASS_END_PATTERN：^\\s*\\}\\s*$）。"""
    return line.strip() == "}"


def parse_wrapper_property_line(line: str) -> Optional[tuple[str, str, str]]:
    """解析wrapper类的属性声明行，返回(修饰符文本, 类型文本, 字段名)。

    对应原WRAPPER_PROPERTY_PATTERN：
        ^\\s*((?:public|private|protected|static)\\s+)*([^(){};]+?)\\s+([A-Za-z_][A-Za-z0-9_]*)\\s*;\\s*$
    与原实现的不同之处：修饰符文本收集全部修饰符（原实现的捕获组在重复时
    只保留最后一个），故"static public uint32 x;"也能被识别为静态属性。
    """
    text: str = line.strip()
    if not text.endswith(";"):
        return None
    text = text[:-1].rstrip()
    modifiers: list[str] = []
    while True:
        matched: str = ""
        for keyword in ("public", "private", "protected", "static"):
            if text.startswith(keyword) and text[len(keyword):len(keyword) + 1].isspace():
                matched = keyword
                break
        if matched == "":
            break
        modifiers.append(matched)
        text = text[len(matched):].lstrip()
    # 字段名位于行尾
    name_end: int = len(text)
    name_start: int = name_end
    while name_start > 0 and is_c_identifier_char(text[name_start - 1]):
        name_start -= 1
    name: str = text[name_start:name_end]
    if name == "" or not is_c_identifier_start(name[0]):
        return None
    raw_type_text: str = text[:name_start]
    # 类型与名称之间必须有空白分隔（对应正则中的\s+）
    if raw_type_text == "" or not raw_type_text[-1].isspace():
        return None
    type_text: str = raw_type_text.strip()
    if type_text == "":
        return None
    for c in type_text:
        if c in "(){};":
            return None
    return " ".join(modifiers), type_text, name


def iter_wrapper_class_bodies(path: str) -> Iterator[tuple[str, Optional[str], list[str]]]:
    """按出现顺序给出一个声明文件里各wrapper类的(类名, 父类名或None, 类体行表)。

    类体从`wrapper class <名> ... {`的下一行起、到首个"单独的右花括号"行为止
    （与编译器读.vla的口径一致；类体里不写方法体，故不需要配对花括号）。
    父类名来自可选的`extends <父类名>`子句（见parse_wrapper_class_line）。
    本函数供结构体校验（parse_wrapper_classes）与方法声明解析（collect_decls）
    共用，使"哪些行属于类体"只有一处定义。
    """
    with open(path, encoding="utf-8", newline="") as f:
        lines = f.readlines()
    i = 0
    while i < len(lines):
        matched = parse_wrapper_class_line(lines[i])
        if matched is None:
            i += 1
            continue
        cls_name, parent = matched
        body: list[str] = []
        i += 1
        while i < len(lines) and not is_class_end_line(lines[i]):
            body.append(lines[i])
            i += 1
        yield cls_name, parent, body


# 类体内方法声明之前可以出现的修饰符（与parse_wrapper_property_line同一集合）
CLASS_METHOD_MODIFIERS: tuple[str, ...] = ("public", "private", "protected", "static")


def strip_class_method_modifiers(text: str) -> tuple[list[str], str]:
    """去掉类体内方法声明行首的修饰符，返回(修饰符表, 剩余文本)。"""
    modifiers: list[str] = []
    while True:
        matched: str = ""
        for keyword in CLASS_METHOD_MODIFIERS:
            if text.startswith(keyword) and text[len(keyword):len(keyword) + 1].isspace():
                matched = keyword
                break
        if matched == "":
            return modifiers, text
        modifiers.append(matched)
        text = text[len(matched):].lstrip()


def parse_class_method_line(line: str, cls_c_name: str, class_names: dict[str, str],
                            overload_counts: dict[str, int]) -> Optional[FuncDecl]:
    """解析wrapper类类体内的一行原生方法声明，非声明行返回None（见.ai_changes/0.1/218二.4）。

    类体里的方法声明（以";"结尾）是原生方法，实现由运行库提供，编译器不会为
    它们生成实现，故其$async包装必须由本脚本生成。C名规则与编译器一致
    （见symbol.py的ClassName.add_method与MethodName.set_cls）：

        <命名空间>$<类名>$<方法名>$_<序号>

    序号按"本类内同名方法出现的次序"从0起编号（第一个重载是$_0）；源文件里的
    书写次序即编译器登记的次序（如viola$lang$string$__getitem__$_0是int64、
    $_1是slice）。实例方法的接收者是首个形参（名`_this`，类型为本类的C结构体
    指针），静态方法没有接收者（见MethodName.__init__的
    `arg_types = [cls] + t.args`与`arg_names = ["_this"] + arg_names`）。

    只处理以";"结尾的声明：编译器为带函数体的方法自己生成实现与$async包装，
    本脚本再生成一份会与它重名（运行库的声明文件里只有以";"结尾的原生声明，
    故按"同一类里不混写带体的同名方法"处理——若混写，序号会与编译器错位，
    链接期报未定义符号）。
    """
    modifiers, rest = strip_class_method_modifiers(line.strip())
    match = parse_decl_text(rest)
    if match is None:
        return None
    name, args_text, rets_text, _explicit_c_name = match
    # 显式C名（`= cpart sq <C名>`）对方法不生效：编译器只在模块级函数上读它
    # （symbol.py的_read_function_decl读item[5]，_read_method_decl不读），
    # 方法名一律按上面的规则拼出，故此处同样忽略
    #
    # 构造函数按名字判定为静态方法（没有接收者形参）：声明处不必写static
    # （见MethodName.__init__的`is_static or name == "__new__" or
    # name.startswith("__new__$")`与_read_method_decl）
    is_static: bool = "static" in modifiers or name == "__new__" or name.startswith("__new__$")
    this_type: CType = CType(cls_c_name, cls_c_name + " *", cls_c_name + " **")
    args: list[tuple[str, CType]] = parse_arg_list(args_text, line.strip(), class_names, cls_c_name)
    if not is_static:
        args.insert(0, ("_this", this_type))
    rets: list[tuple[str, CType]] = parse_ret_list(rets_text, line.strip(), class_names, cls_c_name)
    times: int = overload_counts.get(name, 0)
    overload_counts[name] = times + 1
    return FuncDecl(name, args, rets, f"{cls_c_name}${name}$_{times}", line.strip(),
                    is_static, is_method=True)


def parse_wrapper_classes(paths: list[str], root: str) -> dict[str, list[tuple[str, str]]]:
    """解析.vla文件中的wrapper类声明。

    返回：C结构体名 -> [(字段名, C类型), ...]（不含固定前缀字段）。
    字段顺序与编译器的结构体布局一致（即声明顺序，static属性不进入结构体）。
    """
    class_names: dict[str, str] = collect_class_c_names(paths, root)
    result: dict[str, list[tuple[str, str]]] = {}
    for path in paths:
        namespace = namespace_of(path, root)
        for cls_name, parent, body in iter_wrapper_class_bodies(path):
            c_name = f"{namespace}${cls_name}"
            fields: list[tuple[str, str]] = []
            for line in body:
                text = line.strip()
                if text != "" and not text.startswith("//") and "(" not in text:
                    prop = parse_wrapper_property_line(line)
                    if prop is not None:
                        modifiers, type_name, field_name = prop
                        if "static" not in modifiers:
                            c_type = parse_type(type_name, f"{path}:{cls_name}", class_names)
                            fields.append((field_name, c_type.calling))
            if parent is not None:
                # 带`extends`的wrapper类（当前全部是异常子类，见.ai_changes/0.1/
                # 227二.1/228一.36）：C结构体由运行库按父类的布局提供
                # （runtime.h的VIOLA_EXCEPTION_SUBCLASS_STRUCT与Exception逐字段
                # 相同），.vla的子类体只声明方法、不声明字段；字段布局的校验由
                # 父类那一条覆盖，故派生类不入表。若哪天派生类声明了字段，
                # 运行库的结构体里不会有它，这里直接报错而不是静默通过。
                if len(fields) > 0:
                    raise ValueError(
                        f"{path}: 派生wrapper类 {cls_name}（extends {parent}）声明了字段"
                        f" {fields[0][0]}：派生类不增加字段，字段应声明在父类")
                continue
            if c_name in result:
                raise ValueError(f"{path}: wrapper类 {cls_name} 重复声明（C名 {c_name}）")
            result[c_name] = fields
    return result


def strip_c_comments(text: str) -> str:
    """去掉C块注释。

    等价于原先的re.sub(r"/\\*.*?\\*/", "", text, flags=re.S)：
    跨行匹配、按最短匹配（不支持嵌套注释，也不处理字符串字面量中的"/*"）。
    """
    result: list[str] = []
    index: int = 0
    while True:
        start: int = text.find("/*", index)
        if start < 0:
            result.append(text[index:])
            return "".join(result)
        end: int = text.find("*/", start + 2)
        if end < 0:
            result.append(text[index:start])
            return "".join(result)
        result.append(text[index:start])
        index = end + 2


def skip_whitespace(text: str, pos: int) -> int:
    """从pos起跳过空白字符，返回第一个非空白字符的位置。"""
    while pos < len(text) and text[pos].isspace():
        pos += 1
    return pos


def parse_struct_field(field_text: str) -> tuple[str, str]:
    """解析结构体中的一个字段，返回(字段名, C类型)。

    对应原先的re.match(r"^(.+?)\\s*(\\**)\\s*([A-Za-z_$][A-Za-z0-9_$]*)$", field_text)：
    字段名是行尾的标识符串，"*"紧随其后（如"viola$lang$uint16 *data"）。

    函数指针字段按"返回类型 (*名字)(形参表)"的写法解析（如元组的$del，
    见.ai_changes/0.1/192）：字段名位于括号内，不在行尾。这类字段只出现在不由
    .vla声明决定布局的结构体中，此处以规范化的整段声明作为其"类型"。
    """
    pointer_pos: int = field_text.find("(*")
    if pointer_pos >= 0:
        name_end_pos: int = field_text.find(")", pointer_pos + 2)
        if name_end_pos > pointer_pos + 2:
            pointer_name: str = field_text[pointer_pos + 2:name_end_pos].strip()
            if pointer_name != "" and \
                    (is_c_identifier_start(pointer_name[0]) or pointer_name[0] == "$"):
                return pointer_name, field_text
    name_end: int = len(field_text)
    name_start: int = name_end
    while name_start > 0 and (is_c_identifier_char(field_text[name_start - 1]) or field_text[name_start - 1] == "$"):
        name_start -= 1
    name: str = field_text[name_start:name_end]
    if name == "" or not (is_c_identifier_start(name[0]) or name[0] == "$"):
        raise ValueError(f"无法解析字段：{field_text!r}")
    stars_end: int = name_start
    stars_start: int = stars_end
    while stars_start > 0 and field_text[stars_start - 1] == "*":
        stars_start -= 1
    stars: str = field_text[stars_start:stars_end]
    type_text: str = field_text[:stars_start].rstrip()
    if type_text == "":
        raise ValueError(f"无法解析字段：{field_text!r}")
    return name, (type_text + " " + stars).strip()


def parse_struct_body(path: str, struct_name: str, body: str) -> list[tuple[str, str]]:
    """把结构体体的文本解析为字段表（顺序与定义一致）。"""
    fields: list[tuple[str, str]] = []
    for field_text in body.split(";"):
        field_text = " ".join(field_text.split())
        if field_text == "":
            continue
        try:
            fields.append(parse_struct_field(field_text))
        except ValueError:
            raise ValueError(f"{path}: 无法解析结构体 {struct_name} 的字段：{field_text!r}") from None
    return fields


def find_forward_declared_structs(text: str) -> set[str]:
    """取出"两步式"结构体声明的前半：`typedef struct X X;`（见.ai_changes/0.1/214五）。

    runtime.h里wrapper类（viola$io$file、viola$os$Stat等）的结构体用两步式写：
    先`typedef struct X X;`前置声明、后面另写`struct X { ... };`定义。原先的解析
    只认"一体式"`typedef struct X {...} X;`，于是这些结构体一律找不到，校验
    报"缺少该wrapper类的结构体定义"（HEAD上同样复现，属既有缺陷）。本函数把
    前置声明过的名字收集起来，供查找后面的裸定义使用。
    """
    declared: set[str] = set()
    index: int = 0
    while True:
        start: int = text.find("typedef", index)
        if start < 0:
            break
        pos: int = skip_whitespace(text, start + len("typedef"))
        if not text.startswith("struct", pos):
            index = pos
            continue
        pos = skip_whitespace(text, pos + len("struct"))
        name_start: int = pos
        while pos < len(text) and (is_c_identifier_char(text[pos]) or text[pos] == "$"):
            pos += 1
        struct_name: str = text[name_start:pos]
        if struct_name == "":
            index = pos
            continue
        pos = skip_whitespace(text, pos)
        if text.startswith("{", pos):
            # 一体式：由parse_runtime_structs的主循环处理
            index = pos
            continue
        alias_start: int = pos
        while pos < len(text) and (is_c_identifier_char(text[pos]) or text[pos] == "$"):
            pos += 1
        alias: str = text[alias_start:pos]
        pos = skip_whitespace(text, pos)
        if alias != "" and text.startswith(";", pos):
            declared.add(struct_name)
        index = pos if pos > index else index + 1
    return declared


def find_bare_struct_definitions(text: str, names: set[str]) -> dict[str, str]:
    """取出`struct X { ... };`形式的定义体（仅限names里的名字）。

    返回：结构体名 -> 定义体文本。这些定义是"两步式"声明的前半（见
    find_forward_declared_structs），一体式的定义仍由主循环处理。
    """
    result: dict[str, str] = {}
    index: int = 0
    while True:
        start: int = text.find("struct", index)
        if start < 0:
            break
        pos: int = skip_whitespace(text, start + len("struct"))
        name_start: int = pos
        while pos < len(text) and (is_c_identifier_char(text[pos]) or text[pos] == "$"):
            pos += 1
        struct_name: str = text[name_start:pos]
        pos = skip_whitespace(text, pos)
        if struct_name not in names or not text.startswith("{", pos):
            index = start + len("struct")
            continue
        body_end: int = text.find("}", pos + 1)
        if body_end < 0:
            break
        result[struct_name] = text[pos + 1:body_end]
        index = body_end + 1
    return result


def parse_runtime_structs(path: str) -> dict[str, list[tuple[str, str]]]:
    """解析runtime.h中的结构体定义。

    返回：结构体名 -> [(字段名, C类型), ...]（按定义顺序）。
    """
    with open(path, encoding="utf-8", newline="") as f:
        # 先去掉注释，避免结构体外的说明文字干扰匹配
        text = strip_c_comments(f.read())
    result: dict[str, list[tuple[str, str]]] = {}
    index: int = 0
    while True:
        start: int = text.find("typedef", index)
        if start < 0:
            break
        pos: int = skip_whitespace(text, start + len("typedef"))
        if not text.startswith("struct", pos):
            index = pos
            continue
        pos = skip_whitespace(text, pos + len("struct"))
        name_start: int = pos
        while pos < len(text) and (is_c_identifier_char(text[pos]) or text[pos] == "$"):
            pos += 1
        struct_name: str = text[name_start:pos]
        if struct_name == "":
            index = pos
            continue
        pos = skip_whitespace(text, pos)
        if not text.startswith("{", pos):
            # typedef struct X Y;（前置声明）等形式，不作为结构体定义
            index = pos
            continue
        body_end: int = text.find("}", pos + 1)
        if body_end < 0:
            break
        body: str = text[pos + 1:body_end]
        pos = skip_whitespace(text, body_end + 1)
        alias_start: int = pos
        while pos < len(text) and (is_c_identifier_char(text[pos]) or text[pos] == "$"):
            pos += 1
        alias: str = text[alias_start:pos]
        pos = skip_whitespace(text, pos)
        if not text.startswith(";", pos):
            index = body_end + 1
            continue
        index = pos + 1
        if struct_name != alias:
            # typedef struct X {...} Y;形式（如匿名结构体）不作为wrapper类定义
            continue
        result[struct_name] = parse_struct_body(path, struct_name, body)
    # 两步式定义（`typedef struct X X;`之后另写`struct X { ... };`，见
    # find_forward_declared_structs）：主循环找不到它们，此处补上
    forward_declared: set[str] = find_forward_declared_structs(text)
    for struct_name, body in find_bare_struct_definitions(text, forward_declared).items():
        if struct_name not in result:
            result[struct_name] = parse_struct_body(path, struct_name, body)
    return result


def check_wrapper_structs(paths: list[str], root: str, runtime_header: str) -> list[str]:
    """校验.vla中的wrapper类声明与runtime.h中的结构体定义是否一致。

    两份定义必须字段顺序与类型完全一致（编译器与运行库按相同偏移读写，
    不一致时不会报错而是静默读写错误字段，见.ai_changes/0.1/113/118）。
    返回不一致的说明列表，为空表示一致。
    """
    if not os.path.exists(runtime_header):
        return [f"运行库头文件不存在：{runtime_header}"]
    declared = parse_wrapper_classes(paths, root)
    structs = parse_runtime_structs(runtime_header)
    problems: list[str] = []
    for c_name, fields in sorted(declared.items()):
        if c_name in LAYOUT_NOT_FROM_VLA:
            # 布局不由.vla声明决定（见LAYOUT_NOT_FROM_VLA的说明）
            continue
        expected: list[tuple[str, str]] = WRAPPER_STRUCT_PREFIX + fields
        actual: Optional[list[tuple[str, str]]] = structs.get(c_name)
        if actual is None:
            problems.append(f"{c_name}: {runtime_header} 中缺少该wrapper类的结构体定义")
            continue
        if len(actual) < len(expected):
            problems.append(
                f"{c_name}: {runtime_header} 中的字段过少（需至少{len(expected)}个，实际{len(actual)}个）")
            continue
        for index, (want, got) in enumerate(zip(expected, actual)):
            if want != got:
                problems.append(
                    f"{c_name}: 第{index}个字段不一致：.vla声明为 {want[0]} ({want[1]})，"
                    f"runtime.h为 {got[0]} ({got[1]})")
        extras: list[str] = [name for name, _ in actual[len(expected):]]
        allowed: list[str] = RUNTIME_INTERNAL_FIELDS.get(c_name, [])
        if extras != allowed:
            problems.append(
                f"{c_name}: 声明字段之后的运行库内部字段不一致：runtime.h为{extras}，"
                f"预期为{allowed}（若为新增的运行时内部字段，请在RUNTIME_INTERNAL_FIELDS中登记）")
    return problems


def gen_tuple_def(types: list[CType]) -> str:
    """生成元组结构体的typedef（带与编译器一致的include guard）。"""
    name = tuple_c_name([t.name for t in types])
    guard = "_VIOLA_TUPLE_T_" + c_safe_type_name(name)
    lines = [
        f"#ifndef {guard}",
        f"#define {guard}",
        "typedef struct {",
        "\tviola$lang$atomic_uint32 $refCount;",
        "\tviola$lang$ptr $parent;",
        # 运行期类型信息（偏移16），与编译器symbol.py的TupleTypeName.c_typedef_text、
        # runtime.h的viola$collections$Tuple三处必须一致（见.ai_changes/0.1/216）
        "\tviola$lang$ptr $$vtable;",
        "\tviola$lang$uint64 size;",
        # 析构函数指针：由编译器在元组的分配处写入该元组具体类型的析构函数，
        # 释放元组的代码只调用运行库的固定名字转发（见.ai_changes/0.1/192）
        f"\tvoid (*$del)(void *_this, {LISTENER_T} *listener);",
    ]
    lines += [f"\t{t.calling}  ${i};" for i, t in enumerate(types)]
    lines += ["", f"}} {name};", "#endif"]
    return "\n".join(lines)


def gen_async_wrapper(decl: FuncDecl) -> str:
    """生成一个原生函数的$async实现（与编译器生成的包装体等价）。"""
    args_tuple: str = tuple_c_name([t.name for _, t in decl.args]) + " *"
    rets_tuple: str = tuple_c_name([t.name for _, t in decl.rets]) + " *"
    lines: list[str] = [
        # 元组形参用含$的内部名：用户形参可能就叫params/returns（见.ai_changes/0.1/260五·A3）
        f"void {decl.async_name}({args_tuple} $$params, {rets_tuple} $$returns,",
        f"                          {LISTENER_T} *listener) {{",
        f"\t{EXCEPTION_T} *$$exc = listener->exception;",
        # 异步任务开始执行：压入B栈（与编译器生成的包装体一致）
        "\tviola$threads$pushStackB(listener->currentThreadId);",
        "\tdo {",
    ]
    indent = "\t\t"
    # 无参数/无返回值的函数不使用对应的元组，显式标记以避免-Wunused-parameter
    if len(decl.args) == 0:
        lines.append(f"{indent}(void)$$params;")
    if len(decl.rets) == 0:
        lines.append(f"{indent}(void)$$returns;")
    for arg_name, arg_type in decl.args:
        init = " = NULL" if arg_type.is_pointer else ""
        lines.append(f"{indent}{arg_type.calling} {arg_name}{init};")
    for ret_name, ret_type in decl.rets:
        init = " = NULL" if ret_type.is_pointer else ""
        lines.append(f"{indent}{ret_type.calling} {ret_name}{init};")
    for i, (arg_name, _) in enumerate(decl.args):
        lines.append(f"{indent}{arg_name} = $$params->${i};")
        lines.append(f"{indent}if ($$exc) goto $$_async_err;")
    call_args: list[str] = [name for name, _ in decl.args]
    call_args += [f"&{name}" for name, _ in decl.rets]
    call_args.append("listener")
    lines.append(f"{indent}{decl.c_name}({', '.join(call_args)});")
    # 同步调用可能通过listener上报异常：取回口径与编译器生成的调用点一致，
    # 即"后抛优先 + 上下文链"（见vilac/src/backend/symbol.py的sync_exc_text，
    # 以及.ai_changes/0.1/217二.3）：本包装体的缓存$$exc为空时采纳槽位上的异常；
    # 缓存与槽位都非空且不是同一对象时，把槽位上那条作为主异常、缓存里那条
    # 挂到它的被抑制链上作为上下文。原先此处只在缓存为空时才采纳，于是被调方
    # 在本次调用期间重写进槽位的新异常被静默忽略、随后被catch子句清槽抹掉
    # （异常对象与其message无人释放）。合并经运行库的raise上报，不自行释放
    # 任何一份引用（理由见sync_exc_text的说明）。
    lines.extend([
        f"{indent}if ($$exc == NULL) {{ $$exc = listener->exception; }}",
        f"{indent}else if (listener->exception != NULL && listener->exception != $$exc) {{",
        f"{indent}\t{EXCEPTION_T} *$$_syncExc = listener->exception;",
        f"{indent}\tlistener->exception = $$exc;",
        f"{indent}\t{RAISE_EXC_NAME}(listener, $$_syncExc);",
        f"{indent}\t$$exc = listener->exception;",
        f"{indent}}}",
    ])
    for i, (ret_name, _) in enumerate(decl.rets):
        lines.append(f"{indent}$$returns->${i} = {ret_name};")
    lines.append(f"{indent}if ($$exc) goto $$_async_err;")
    lines.append(f"{indent}goto $$_async_done;")
    lines.append("\t} while (0);")
    lines.extend([
        "$$_async_err:",
        f"\tif ({EXCEPTION_T_REPORT_COND}) {{",
        f"\t\t{EXCEPTION_T} *exc = $$exc;",
        "\t\t$$exc = NULL;",
        "\t\tlistener->exception = NULL;",
        # 与编译器为**有函数体**的函数生成的包装体同一口径
        # （definition.py的SqDef._get_async_body，见.ai_changes/0.1/197一.4、215）：
        # 此处**不**向stderr预打印、也**不**在这里释放异常，只把它重新发布到
        # listener->exception供等待方取回。原先的"what()→perror→释放→重装"是
        # 声明式原生函数独有的另一套实现，有两处毛病（实测见.ai_changes/0.1/222）：
        #   · 已被catch的异常也污染stderr（300轮"异步抛+捕获"写了302条消息）；
        #   · 未捕获时与等待方/程序入口的报错重复（同一条消息出现两次）。
        # 异常是否"被处理"由catch块决定，报错职责因此交给等待方/程序入口。
        # 发布时先retain：那是**另一次**持有（收尾要归还的是$$exc原来那一次），
        # 否则收尾会把仍在槽位上的对象析构掉，等待方取回悬垂指针（见206一）。
        f"\t\t{RETAIN_EXC_TEXT}",
        "\t\tlistener->exception = exc;",
        # 收尾：归还$$exc原来持有的那一次（它已转给exc；等待方拿到的是上面
        # retain出来的那一次）
        "\t\tif (exc) {",
        "\t\t\tif (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {",
        f"\t\t\t\t{EXCEPTION_DEL_NAME}(exc, listener);",
        "\t\t\t}",
        "\t\t}",
        "\t\texc = NULL;",
        "\t}",
        "$$_async_done:",
        # 条件跳转必须在标签**之前**（标签就在下一行，故这是一次空跳，与编译器
        # 生成的包装体同一顺序）。原先写作"标签在前、条件跳转在后"，异常在报告
        # 分支之后仍非空时会原地死循环（编译器侧因实测挂住runtime_test_project
        # 删掉了同一写法，见.ai_changes/0.1/222二）
        "\tif ($$exc) { goto $$_async_cleanup; }",
        "$$_async_cleanup: ;",
        "\tviola$threads$popStackB(listener->currentThreadId);",
        "}",
    ])
    return "\n".join(lines)


EXCEPTION_T_REPORT_COND: str = (
    f"viola$lang$convertibleTo($$exc->$$vtable, &{EXCEPTION_T}$$vtable)")


def render_output(decls: list[FuncDecl]) -> str:
    """把声明表渲染成native_async.c的完整文本（生成与陈旧性检查共用）。

    输出与main的-o路径逐字节相同；check_runtime_decls.py用它对提交的
    native_async.c做"是否为最新"的比对（见.ai_changes/0.1/228一.35、二.2），
    复用调用方已收集的声明表以免重复解析。
    """
    # 先收集所有需要的元组/数组结构体定义（按C名去重：每次解析生成的CType是
    # 新对象，按对象身份去重会输出重复的typedef）。输出按C名排序（用户答复：
    # 可以按名字排序输出，见.ai_changes/0.1/228一.37）：排序后与声明出现的先后
    # 顺序、输入文件的顺序以及dict/set的遍历顺序都无关，重新生成的diff只
    # 反映真正的变化。
    tuples: list[list[CType]] = []
    tuple_names: set[str] = set()
    arrays: list[CType] = []
    array_names: set[str] = set()
    for decl in decls:
        for types in ([t for _, t in decl.args], [t for _, t in decl.rets]):
            tuple_name: str = tuple_c_name([t.name for t in types])
            if tuple_name not in tuple_names:
                tuple_names.add(tuple_name)
                tuples.append(types)
            for c_type in types:
                if c_type.element is not None and c_type.name not in array_names:
                    array_names.add(c_type.name)
                    arrays.append(c_type)
    tuples.sort(key=lambda types: tuple_c_name([t.name for t in types]))
    arrays.sort(key=lambda array_type: array_type.name)

    blocks: list[str] = [
        "/* 本文件由build_tools/lib_tools/gen_async_wrappers.py生成，请勿手工修改。",
        " * 为原生（声明式）函数提供$async实现与相关的元组/数组结构体",
        " * （见.ai_changes/0.1/106）。含模块级函数与wrapper类类体内的方法",
        " * （viola.lang.string / viola.io.file / viola.os.Stat / viola.os.StatVFS，",
        " * 见.ai_changes/0.1/218二.4）。 */",
        '#include "runtime.h"',
        "",
    ]
    for array_type in arrays:
        blocks.append(gen_array_def(array_type))
        blocks.append("")
    for types in tuples:
        blocks.append(gen_tuple_def(types))
        blocks.append("")
    # 同步函数的原型声明（原生函数的实现位于运行库的其他.c文件，
    # 此处显式声明以便本文件独立编译）
    blocks.append("/* 同步函数原型 */")
    for decl in decls:
        params: list[str] = [f"{t.calling} {n}" for n, t in decl.args]
        params += [f"{t.assigning} {n}" for n, t in decl.rets]
        params.append(f"{LISTENER_T} *listener")
        blocks.append(f"void {decl.c_name}({', '.join(params)});")
    blocks.append("")
    for decl in decls:
        blocks.append(gen_async_wrapper(decl))
        blocks.append("")

    return "\n".join(blocks)


def generate_text(paths: list[str], root: str) -> tuple[str, int]:
    """生成native_async.c的完整文本，返回(文本, $async实现个数)。"""
    decls: list[FuncDecl] = collect_decls(paths, root)
    return render_output(decls), len(decls)


def main() -> int:
    parser = argparse.ArgumentParser(description="为原生函数生成$async实现")
    parser.add_argument("files", nargs="+", help="Viola声明文件（.vla）")
    parser.add_argument("--root", default=".", help="命名空间根目录")
    parser.add_argument("-o", "--output", default="", help="输出C文件")
    parser.add_argument("--list", action="store_true", help="仅列出解析到的声明")
    parser.add_argument("--runtime-header", default="",
                        help="运行库头文件路径（缺省为<root>/viola/runtime.h），"
                             "用于校验wrapper类结构体定义是否一致")
    parser.add_argument("--skip-struct-check", action="store_true",
                        help="跳过wrapper类结构体的一致性校验")
    args = parser.parse_args()

    if args.list:
        decls: list[FuncDecl] = collect_decls(args.files, args.root)
        for decl in decls:
            print(f"{decl.async_name}")
        return 0

    # wrapper类的结构体定义在runtime.h中，与.vla声明是两份必须保持一致的
    # 定义（见.ai_changes/0.1/113/118）：不一致时按不同偏移读写且不会报错，
    # 因此生成前先校验
    if not args.skip_struct_check:
        runtime_header: str = args.runtime_header or os.path.join(
            args.root, "viola", "runtime.h")
        problems: list[str] = check_wrapper_structs(args.files, args.root, runtime_header)
        if len(problems) > 0:
            print("wrapper类结构体定义不一致（.vla声明 与 runtime.h）：", file=sys.stderr)
            for problem in problems:
                print(f"  - {problem}", file=sys.stderr)
            print("请同步修改两侧定义（或确认后以--skip-struct-check跳过校验）。",
                  file=sys.stderr)
            return 1

    text, decl_count = generate_text(args.files, args.root)
    if args.output:
        with open(args.output, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print(f"已生成 {args.output}（{decl_count}个$async实现）")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
