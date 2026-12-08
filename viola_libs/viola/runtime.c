/* -*- coding: utf-8 -*-
 * Viola运行时库基础实现：动态类型转换与元组共享析构。
 */
#include "runtime.h"

/* ================= 内存分配（OOM策略，见.ai_changes/0.1/206） ================= */

/* 分配失败：写一条可归因的诊断后立即崩溃（策略与文案见runtime.h的说明）。

   where/what由调用方给出：运行库内部（如threads.c）传的是函数名与"要什么"，
   生成代码经下面的三个助手调用时由助手自己给出（生成代码只有一处调用点，
   不需要逐个调用点携带描述）。
   打印后flush再abort()：abort()不保证冲刷stdio缓冲，不冲则诊断信息可能丢失。
   调用点可能持有锁（如线程运行时在互斥锁/读写锁下分配）：abort()直接终止进程，
   不释放也不等待任何锁，进程不会带着"半改完"的状态继续跑，故不存在持锁崩溃
   引发的死锁问题。
   写之前先把stderr切到二进制模式（POSIX上是空操作，见.ai_changes/0.1/206一）：
   Windows默认文本模式下这里写的'\n'会落地成"\r\n"，诊断文本与其它平台不一致。 */
void viola$outOfMemory(const char *where, const char *what, size_t bytes) {
    viola$io$print$ensureBinaryStdio();
    fprintf(stderr, "viola: out of memory in %s: cannot allocate %s (%llu bytes requested)\n",
            where, what, (unsigned long long)bytes);
    fflush(stderr);
    abort();
}

/* 单个对象的分配；请求0字节时按1字节分配——C的malloc(0)可以合法地返回NULL，
   那会违反"永不返回NULL"的约定（见runtime.h）。 */
void *viola$malloc(size_t size) {
    void *memory = malloc(size == 0 ? 1 : size);
    if (memory == NULL) {
        viola$outOfMemory("viola$malloc", "memory block", size);
    }
    return memory;
}

/* 元素数组的分配（"元素个数 × 元素大小"）：先判乘积回绕，再分配（见runtime.h）。
   回绕时报的字节数取SIZE_MAX：真实的请求已超出size_t能表示的范围。 */
void *viola$mallocArray(size_t count, size_t size) {
    if (size != 0 && count > (size_t)-1 / size) {
        viola$outOfMemory("viola$mallocArray", "element array", (size_t)-1);
    }
    return viola$malloc(count * size);
}

/* 零初始化的分配（类实例：未被构造函数赋值的成员须为零值，见.ai_changes/0.1/84/91）：
   语义同C的calloc，失败同样报错后崩溃。请求0字节时与viola$malloc同一处理。 */
void *viola$calloc(size_t count, size_t size) {
    void *memory;
    if (size != 0 && count > (size_t)-1 / size) {
        viola$outOfMemory("viola$calloc", "zero-initialized object", (size_t)-1);
    }
    if (count == 0 || size == 0) {
        count = 1;
        size = 1;
    }
    memory = calloc(count, size);
    if (memory == NULL) {
        viola$outOfMemory("viola$calloc", "zero-initialized object", count * size);
    }
    return memory;
}

/* 既有块的重新分配（增长/缩小），语义同C的realloc：成功时旧块已被释放，
   故返回值即当前唯一有效的指针（调用方必须用它覆盖旧指针）。
   失败时报错崩溃：此时旧块仍由C库持有（进程随即终止，不构成泄漏）。
   请求0字节时与viola$malloc同一处理（C的realloc(p,0)可能返回NULL，那会违反
   "永不返回NULL"的约定）。见.ai_changes/0.1/207五.2。 */
void *viola$realloc(void *pointer, size_t size) {
    void *memory = realloc(pointer, size == 0 ? 1 : size);
    if (memory == NULL) {
        viola$outOfMemory("viola$realloc", "memory block", size);
    }
    return memory;
}

/* ================= 内置释放函数 ================= */

/* viola.lang.string的析构（定义见lang/string.c）：释放Function.argNames中
   由fromCharString创建的形参名字符串。本文件只包含runtime.h，故在此声明。 */
void viola$lang$string$__del__$_0(viola$lang$string *_this, viola$threads$Listener *listener);

/* 函数值（Function结构体）的析构：引用计数归零后释放其持有的一切。
   构造函数与调用约定见runtime.h的viola$lang$function$Function。
   $capture由编译器为每个闭包生成的$captureDel释放（其中含捕获的对象成员
   与捕获结构体自身）；静态函数封装的$capture与$captureDel均为NULL。
   argNames与其中的形参名字符串同样在此释放（此前二者都不释放，见开发疑问
   记录195）。 */
void viola$lang$function$__del__(viola$lang$function$Function *_this, viola$threads$Listener *listener) {
    if (_this == NULL) {
        return;
    }
    if (_this->$capture != NULL) {
        if (_this->$captureDel != NULL) {
            _this->$captureDel(_this->$capture, listener);
        }
        _this->$capture = NULL;
    }
    if (_this->argTypes != NULL) {
        viola$lang$ptr$$array *types = _this->argTypes;
        _this->argTypes = NULL;
        if (viola$lang$refcount_dec(&types->$refCount) == 0) {
            free(types->data);
            free(types);
        }
    }
    if (_this->argNames != NULL) {
        viola$lang$string$$array *names = _this->argNames;
        _this->argNames = NULL;
        if (viola$lang$refcount_dec(&names->$refCount) == 0) {
            for (viola$lang$uint64 i = 0; i < names->size; i++) {
                viola$lang$string *name = names->data[i];
                if (name != NULL && viola$lang$refcount_dec(&name->$refCount) == 0) {
                    viola$lang$string$__del__$_0(name, listener);
                }
            }
            free(names->data);
            free(names);
        }
    }
    free(_this);
}

/* viola$lang$function$isManaged的定义已移入runtime.h（static inline，见开发疑问
   记录246二.7）：生成的异步调用点对每个函数值候选都要问一次，跨翻译单元的调用
   换算成头文件里的字段读取。 */

/* viola.lang.del的内置实现。
   自.ai_changes/0.1/216起源码中不可达：del(super);（wrapper类__del__中释放普通成员）
   已从语言中移除（现在由编译器在用户__del__体之后自动生成"释放非unsafe成员+
   回收对象"的尾部），而解析器只接受del(super)这一特殊形式（`del(其他)`报
   Unexpected token: ），故本函数保留为空操作、仅用于兼容既有产物。 */
void viola$lang$del(viola$lang$object *_this, viola$threads$Listener *listener) {
    (void)_this;
    (void)listener;
}

/* ================= 动态类型转换 ================= */

/* 判断两个类型信息描述的类型是否完全一致（定义见下方"类型信息常量"之后）。
   此处前置声明：接口条目的查找要用到"子类型"判断，而那条路径上可能回到本
   判定（数组目标比较元素类型）。 */
static int typeInfoEquals(const viola$dynamic$TypeInfo *left,
                          const viola$dynamic$TypeInfo *right);

/* 目标是否为obj_vtable（沿$parent链）实现的接口（见.ai_changes/0.1/170(c)）。
   接口条目中的接口自身也可以继承接口，故沿接口的$parent链查找。

   $interfaces是ClassTypeInfo专有的数据（见runtime.h），而obj_vtable可能是
   数组/元组/函数类型或string/slice/object等"没有$parent链"的类型信息
   （有了$$vtable之后任何对象类型都可能出现在这里，见.ai_changes/0.1/216），
   故按$kind判别后才读该字段：否则读的是结构体之外的相邻内存。 */
static int viola$lang$implementsInterface(viola$dynamic$TypeInfo *obj_vtable,
                                          viola$dynamic$TypeInfo *target_vtable) {
    while (obj_vtable != NULL) {
        if (obj_vtable->$kind == VIOLA_TYPE_KIND_CLASS ||
                obj_vtable->$kind == VIOLA_TYPE_KIND_INTERFACE) {
            const viola$dynamic$InterfaceEntry *entry =
                ((const viola$dynamic$ClassTypeInfo *)obj_vtable)->$interfaces;
            while (entry != NULL && entry->$interface != NULL) {
                if (entry->$interface == target_vtable ||
                        viola$lang$convertibleTo(entry->$interface, target_vtable)) {
                    return 1;
                }
                entry++;
            }
        }
        obj_vtable = obj_vtable->$parent;
    }
    return 0;
}

/* ================= 类型信息常量 ================= */
/* 基本数据类型与ptr的类型信息（见runtime.h"类型信息（TypeInfo）与类型标签"）。
   这些常量是进程内唯一的，调用点按指针比较即可判断类型是否一致；基本数据
   类型的值本身仍是裸数据，不带任何附加信息。 */
#define VIOLA_VALUE_TAG(literal_name, c_name)                                \
    const viola$lang$type$BasicTypeInfo viola$lang$type$##c_name##$$tag =    \
        {NULL, literal_name, VIOLA_TYPE_KIND_VALUE}
VIOLA_VALUE_TAG("bool", bool);
VIOLA_VALUE_TAG("int8", int8);
VIOLA_VALUE_TAG("int16", int16);
VIOLA_VALUE_TAG("int32", int32);
VIOLA_VALUE_TAG("int64", int64);
VIOLA_VALUE_TAG("uint8", uint8);
VIOLA_VALUE_TAG("uint16", uint16);
VIOLA_VALUE_TAG("uint32", uint32);
VIOLA_VALUE_TAG("uint64", uint64);
VIOLA_VALUE_TAG("float32", float32);
VIOLA_VALUE_TAG("float64", float64);
VIOLA_VALUE_TAG("float128", float128);
#undef VIOLA_VALUE_TAG

const viola$lang$type$BasicTypeInfo viola$lang$type$ptr$$tag =
    {NULL, "ptr", VIOLA_TYPE_KIND_PTR};
/* 已知但不是基本数据类型的值（见runtime.h的VIOLA_TYPE_KIND_NOT_VALUE）：
   无法在运行期分辨的具体类型（cpart类、运行库的绑定类等）都用它。
   wrapper类与unsafe类有各自的ClassTypeInfo（由编译器生成），不用它 */
const viola$lang$type$BasicTypeInfo viola$lang$type$other$$tag =
    {NULL, "non-value", VIOLA_TYPE_KIND_NOT_VALUE};
/* 运行库自带的无虚分派类型（有确定的类型，但C层不参与虚分派）。
   $parent为NULL：这些类型信息不是ClassTypeInfo，链上不可解释为接口条目
   （见runtime.h"类型信息"），"可赋给object形参"由argumentMatches按
   NOT_VALUE单独处理，不靠$parent链 */
#define VIOLA_NON_VALUE_TAG(literal_name, c_name)                            \
    const viola$lang$type$BasicTypeInfo viola$lang$type$##c_name##$$tag =    \
        {NULL, literal_name, VIOLA_TYPE_KIND_NOT_VALUE}
VIOLA_NON_VALUE_TAG("string", string);
VIOLA_NON_VALUE_TAG("slice", slice);
VIOLA_NON_VALUE_TAG("object", object);
#undef VIOLA_NON_VALUE_TAG

/* 运行库自建的四种数组类型（string[]/ptr[]/uint8[]/uint16[]）的类型信息：
   这四种数组的结构体（见runtime.h与lang/string.h）与全部创建点都在运行库内部
   （见.ai_changes/0.1/216），故常量也由运行库定义，编译器不再为它们生成定义
   （见symbol.py的_TYPE_TAG_RUNTIME_ARRAY_NAMES）。$name与编译器为其它数组
   类型生成的常量同口径（源代码形式的限定名，供运行期的类型名报错使用），
   数组元素的类型信息即上面/后面那些基本数据类型的常量。
   $parent为NULL：数组类型不参与类/接口的$parent链（见typeInfoConvertible）。 */
const viola$lang$type$ArrayTypeInfo viola$lang$string$$array$$tag =
    {NULL, "viola.lang.string[]", VIOLA_TYPE_KIND_ARRAY,
     (viola$dynamic$TypeInfo *)&viola$lang$type$string$$tag};
const viola$lang$type$ArrayTypeInfo viola$lang$ptr$$array$$tag =
    {NULL, "viola.lang.ptr[]", VIOLA_TYPE_KIND_ARRAY,
     (viola$dynamic$TypeInfo *)&viola$lang$type$ptr$$tag};
const viola$lang$type$ArrayTypeInfo viola$lang$uint8$$array$$tag =
    {NULL, "viola.lang.uint8[]", VIOLA_TYPE_KIND_ARRAY,
     (viola$dynamic$TypeInfo *)&viola$lang$type$uint8$$tag};
const viola$lang$type$ArrayTypeInfo viola$lang$uint16$$array$$tag =
    {NULL, "viola.lang.uint16[]", VIOLA_TYPE_KIND_ARRAY,
     (viola$dynamic$TypeInfo *)&viola$lang$type$uint16$$tag};

const char *viola$lang$type$tagName(const viola$dynamic$TypeInfo *tag) {
    if (tag == NULL || tag->$name == NULL) {
        return "unknown";
    }
    return tag->$name;
}

/* 判断两个类型信息描述的类型是否一致（复合类型按结构递归比较：
   数组比较元素类型，元组按成员类型逐项比较，函数类型比较形参与返回值）。
   类/接口类型不在此列（其一致性用viola$lang$convertibleTo判断）。 */
static int typeInfoEquals(const viola$dynamic$TypeInfo *left, const viola$dynamic$TypeInfo *right) {
    viola$lang$uint64 i;
    if (left == right) {
        return 1;
    }
    if (left == NULL || right == NULL || left->$kind != right->$kind) {
        return 0;
    }
    switch (left->$kind) {
        case VIOLA_TYPE_KIND_ARRAY:
            return typeInfoEquals(((const viola$lang$type$ArrayTypeInfo *)left)->$element,
                                  ((const viola$lang$type$ArrayTypeInfo *)right)->$element);
        case VIOLA_TYPE_KIND_TUPLE: {
            const viola$lang$type$TupleTypeInfo *l = (const viola$lang$type$TupleTypeInfo *)left;
            const viola$lang$type$TupleTypeInfo *r = (const viola$lang$type$TupleTypeInfo *)right;
            if (l->$memberCount != r->$memberCount) {
                return 0;
            }
            for (i = 0; i < l->$memberCount; i++) {
                if (!typeInfoEquals(l->$members[i], r->$members[i])) {
                    return 0;
                }
            }
            return 1;
        }
        case VIOLA_TYPE_KIND_FUNCTION: {
            const viola$lang$type$FunctionTypeInfo *l = (const viola$lang$type$FunctionTypeInfo *)left;
            const viola$lang$type$FunctionTypeInfo *r = (const viola$lang$type$FunctionTypeInfo *)right;
            if (l->$argCount != r->$argCount || l->$returnCount != r->$returnCount) {
                return 0;
            }
            for (i = 0; i < l->$argCount; i++) {
                if (!typeInfoEquals(l->$args[i], r->$args[i])) {
                    return 0;
                }
            }
            for (i = 0; i < l->$returnCount; i++) {
                if (!typeInfoEquals(l->$returns[i], r->$returns[i])) {
                    return 0;
                }
            }
            return 1;
        }
        default:
            /* 基本数据类型/ptr/非值类型：名称一致即视为同一类型
               （同一类型只有一个全局常量，指针相等已在上方判过） */
            return 0;
    }
}

/* 判断"实际类型为src的值"能否转换为"目标类型tgt"（viola$lang$convertibleTo的
   实现，见runtime.h中该函数对外的说明；(as T)的运行期检查与接口条目的查找共用
   本判据，见.ai_changes/0.1/216）：
     - 任一侧为NULL（类型不可在运行期表示，如对象未写入$$vtable）：判否——
       转换失败并抛出可捕获的异常，而不是按垃圾指针解引用；
     - 同一个类型信息常量：判是；
     - 目标是类/接口：沿src的$parent链查找，src不是类/接口时再查接口表；
     - 目标是数组：src必须是数组，且元素类型递归满足本判据（故Cat[]可转为
       Animal[]，反之不可；string[]与Cat[]的元素不同且都不可相互转换，判否）；
     - 目标是元组/函数类型：src须是同种类且结构完全一致（与赋值允许的隐式
       转换一致，见typeInfoAssignable）；
     - 其它目标（基本数据类型、ptr与string/slice/object等非值类型）：只认
       指针相等——具体的非值类型之间没有子类型关系，已在上方判过。 */
static int typeInfoConvertible(const viola$dynamic$TypeInfo *src,
                               const viola$dynamic$TypeInfo *tgt) {
    if (src == NULL || tgt == NULL) {
        return 0;
    }
    if (src == tgt) {
        return 1;
    }
    switch (tgt->$kind) {
        case VIOLA_TYPE_KIND_CLASS:
        case VIOLA_TYPE_KIND_INTERFACE: {
            /* $parent链上只出现参与虚分派的类型（见typeInfoDerivesFrom）；
               数组/元组/函数类型与string等非值类型不入链 */
            const viola$dynamic$TypeInfo *node = src;
            while (node != NULL) {
                if (node == tgt) {
                    return 1;
                }
                node = node->$parent;
            }
            if (src->$kind != VIOLA_TYPE_KIND_CLASS &&
                    src->$kind != VIOLA_TYPE_KIND_INTERFACE) {
                return 0;
            }
            return viola$lang$implementsInterface((viola$dynamic$TypeInfo *)src,
                                                  (viola$dynamic$TypeInfo *)tgt);
        }
        case VIOLA_TYPE_KIND_ARRAY:
            if (src->$kind != VIOLA_TYPE_KIND_ARRAY) {
                return 0;
            }
            return typeInfoConvertible(((const viola$lang$type$ArrayTypeInfo *)src)->$element,
                                       ((const viola$lang$type$ArrayTypeInfo *)tgt)->$element);
        case VIOLA_TYPE_KIND_TUPLE:
        case VIOLA_TYPE_KIND_FUNCTION:
            return typeInfoEquals(src, tgt);
        default:
            return 0;
    }
}

/* 判断tag（含其自身）是否经$parent链派生自base。
   参与本判断的类型信息可以是数组/元组/函数类型等非类的类型信息，故只沿
   $parent链查找、不查接口表（接口条目是ClassTypeInfo专有的数据，见
   viola$lang$convertibleTo）。链上的每个节点都由编译器在__global__中写入
   （见ClassDef.global_init_text）：类/接口指向父类的类型信息，顶层类型
   （直接继承object的类）与数组/元组/函数类型为NULL。 */
static int typeInfoDerivesFrom(const viola$dynamic$TypeInfo *tag,
                               const viola$dynamic$TypeInfo *base) {
    while (tag != NULL) {
        if (tag == base) {
            return 1;
        }
        tag = tag->$parent;
    }
    return 0;
}

/* 判断实参的静态类型arg_tag能否赋给形参类型formal_tag（与赋值允许的隐式
   转换一致，见viola$lang$type$argumentMatches对外的说明）。
   复合类型（数组、元组、函数类型）的成员按同一规则递归判断。 */
static int typeInfoAssignable(const viola$dynamic$TypeInfo *arg_tag,
                              const viola$dynamic$TypeInfo *formal_tag) {
    if (arg_tag == NULL || formal_tag == NULL) {
        /* 类型不可在运行期表示（泛型参数等）：不检查 */
        return 1;
    }
    if (arg_tag == formal_tag) {
        return 1;
    }
    switch (formal_tag->$kind) {
        case VIOLA_TYPE_KIND_CLASS:
        case VIOLA_TYPE_KIND_INTERFACE:
            /* 形参是类/接口类型：实参须为可转换到它的对象
               （类/接口的$parent链上都是类/接口，故查接口表是安全的） */
            if (arg_tag->$kind == VIOLA_TYPE_KIND_CLASS || arg_tag->$kind == VIOLA_TYPE_KIND_INTERFACE) {
                return viola$lang$convertibleTo((void *)arg_tag, (void *)formal_tag);
            }
            /* 实参不是对象（基本类型、ptr、复合类型等）：不能赋给类类型 */
            return 0;
        case VIOLA_TYPE_KIND_PTR:
            /* ptr接受一切非基本数据类型的实参（对象、其它ptr、数组/元组/函数值
               等），不接受基本数据类型（与赋值允许的隐式转换一致） */
            return arg_tag->$kind != VIOLA_TYPE_KIND_VALUE;
        case VIOLA_TYPE_KIND_NOT_VALUE:
            /* 非值类型：object形参接受一切非基本数据类型的实参（任何类、数组、
               元组、函数值都可赋给object，与赋值允许的隐式转换一致）；
               "非值类型"占位符（运行期无法分辨的cpart类、运行库的绑定类等，
               见symbol.py的_NO_VTABLE_CLASS_TAG_NAMES与runtime_type_tag_
               expression）同样只拒绝基本数据类型；其余具体的非值类型
               （string、slice）须是同一类型，或沿$parent链派生自它——否则
               `string`形参会静默接收`int32[]`实参（见.ai_changes/0.1/7一.4） */
            if (formal_tag == &viola$lang$type$object$$tag ||
                    formal_tag == &viola$lang$type$other$$tag) {
                return arg_tag->$kind != VIOLA_TYPE_KIND_VALUE;
            }
            return typeInfoDerivesFrom(arg_tag, formal_tag);
        case VIOLA_TYPE_KIND_ARRAY:
            /* 数组：实参须是同为数组且元素类型可赋给形参的元素类型
               （形参是数组而实参是元组/函数值时判为不符） */
            if (arg_tag->$kind != VIOLA_TYPE_KIND_ARRAY) {
                return 0;
            }
            return typeInfoAssignable(((const viola$lang$type$ArrayTypeInfo *)arg_tag)->$element,
                                      ((const viola$lang$type$ArrayTypeInfo *)formal_tag)->$element);
        case VIOLA_TYPE_KIND_TUPLE:
        case VIOLA_TYPE_KIND_FUNCTION:
            /* 元组与函数类型：成员逐项一致（与赋值允许的隐式转换一致：
               它们只在结构完全一致时可相互赋值） */
            return typeInfoEquals(arg_tag, formal_tag);
        default:
            /* 形参是基本数据类型：两侧都是基本数据类型即放行（与赋值允许的
               隐式转换一致——数值类型之间的隐式转换由调用点的转换助手完成，
               见.ai_changes/0.1/235二.2：234.txt答"可以放开"）。改前要求类型信息
               指针相等，函数值调用的关键字实参（f(x = <float64>)）因而被
               运行期检查拒成TypeError、实参转换助手从不执行，而位置实参同一
               表达式却按赋值的隐式转换正确转换（手册与runtime.h两处文档冲突，
               按手册放开）。对象/ptr/复合类型仍不接受基本数据类型：
               它们走各自的case，落不到这里（见各case的说明）。 */
            return formal_tag->$kind == VIOLA_TYPE_KIND_VALUE &&
                   arg_tag->$kind == VIOLA_TYPE_KIND_VALUE;
    }
}

int viola$lang$type$argumentMatches(void *actual_vtable,
                                    const viola$dynamic$TypeInfo *arg_tag,
                                    const viola$dynamic$TypeInfo *formal_tag) {
    /* 类型不可在运行期表示（泛型参数等）：不检查 */
    if (formal_tag == NULL || arg_tag == NULL) {
        return 1;
    }
    if (arg_tag == formal_tag) {
        return 1;
    }
    if (actual_vtable != NULL &&
            (formal_tag->$kind == VIOLA_TYPE_KIND_CLASS ||
             formal_tag->$kind == VIOLA_TYPE_KIND_INTERFACE)) {
        /* 已知实参对象：按其实际类型（$$vtable）判断 */
        return viola$lang$convertibleTo(actual_vtable, (void *)formal_tag);
    }
    return typeInfoAssignable(arg_tag, formal_tag);
}

int viola$lang$convertibleTo(void *obj_vtable, void *target_vtable) {
    return typeInfoConvertible((const viola$dynamic$TypeInfo *)obj_vtable,
                               (const viola$dynamic$TypeInfo *)target_vtable);
}

/* viola$lang$isUnsafeManagedObject的定义已移入runtime.h（static inline，见开发
   疑问记录246二.7）：生成的异步调用点对每个候选实参都要问一次，跨翻译单元的
   调用换算成头文件里的几次指针读与$kind判别。 */

viola$dynamic$VFuncSlot *viola$lang$interfaceVfunc(void *vtable, void *interface_vtable) {
    viola$dynamic$TypeInfo *target = (viola$dynamic$TypeInfo *)interface_vtable;
    int exact_pass;
    /* 两遍查找：先找**精确**条目，再接受"可转换为目标"的条目（见.ai_changes/0.1/
       261五·D5）。同一个类的接口表里可能同时列出子接口C与它继承的父接口B，
       而C也"可转换为"B：单遍的"先到者胜"在查询B时先命中C，返回C的槽位数组，
       调用点按B的下标取到的是别的方法（实测`B b = c; b.b()`执行了`a()`）。
       没有精确条目的场合（运行库只为某个类登记了子接口）仍按可转换条目兜底，
       与原行为一致。 */
    for (exact_pass = 1; exact_pass >= 0; exact_pass--) {
        viola$dynamic$TypeInfo *type_info = (viola$dynamic$TypeInfo *)vtable;
        while (type_info != NULL) {
            /* $interfaces是ClassTypeInfo专有的数据：vtable可能是数组/元组/函数
               类型或string/slice/object等非类的类型信息（见.ai_changes/0.1/216），
               按$kind判别后才可读该字段 */
            if (type_info->$kind == VIOLA_TYPE_KIND_CLASS ||
                    type_info->$kind == VIOLA_TYPE_KIND_INTERFACE) {
                const viola$dynamic$InterfaceEntry *entry =
                    ((const viola$dynamic$ClassTypeInfo *)type_info)->$interfaces;
                while (entry != NULL && entry->$interface != NULL) {
                    int matched = exact_pass
                        ? (entry->$interface == target)
                        : (entry->$interface == target ||
                           viola$lang$convertibleTo(entry->$interface, target));
                    if (matched) {
                        return entry->vfunc;
                    }
                    entry++;
                }
            }
            type_info = type_info->$parent;
        }
    }
    return NULL;
}

/* 取对象的类名（供未定义toString的类的默认转换使用，见.ai_changes/0.1/175(b)）。
   编译器生成的类实例的第2个指针成员是$$vtable（布局：$refCount、$parent、$$vtable）；
   未参与虚分派（$$vtable为NULL）或无名字时返回"object"。 */
const char *viola$lang$objectTypeName(viola$lang$ptr object) {
    viola$dynamic$TypeInfo *type_info;
    if (object == NULL) {
        return "object";
    }
    type_info = ((viola$dynamic$TypeInfo **)object)[2];
    if (type_info == NULL || type_info->$name == NULL) {
        return "object";
    }
    return type_info->$name;
}

/* ================= 元组析构转发 ================= */
/* 所有元组结构体共享相同的前缀（$refCount、$parent、$$vtable、size、$del），故可在此
   统一转发到该元组具体类型的析构函数（$del，由编译器在分配处写入；元素类型为
   对象时需逐个释放成员，故析构按元素类型单态化，见.ai_changes/0.1/192）。
   编译器生成的释放代码只引用本固定名字，不引用具体类型的析构函数名。 */
void viola$collections$Tuple$__del__(void *_this, viola$threads$Listener *listener) {
    viola$collections$Tuple *tuple = (viola$collections$Tuple *)_this;
    if (tuple == NULL || tuple->$del == NULL) {
        return;
    }
    tuple->$del(_this, listener);
}

/* ================= object析构 ================= */
void viola$lang$object$__del__$_0(viola$lang$object *_this, viola$threads$Listener *listener) {
    (void)listener;
    if (_this == NULL) {
        return;
    }
    if (_this->$refCount == 0) {
        if (_this->$parent) {
            ((viola$lang$uint32 *)_this->$parent)[0]--;
        } else {
            free(_this);
        }
    }
}

/* ================= 切片析构 ================= */
void viola$lang$slice$__del__$_0(viola$lang$slice *_this, viola$threads$Listener *listener) {
    (void)listener;
    if (_this == NULL) {
        return;
    }
    if (_this->$refCount == 0) {
        if (_this->$parent) {
            ((viola$lang$uint32 *)_this->$parent)[0]--;
        } else {
            free(_this);
        }
    }
}

/* ============ 空切片单例（239轮已删除，见runtime.h） ============ */
/* 见runtime.h的同名说明：238.txt二.2的答复把NULL切片定为"不应进行求值、直接
   报错"，上报点一律提前返回，不再存在"上报后的继续值"，单例（237五·D6引入、
   238二.3改用）因而删除。 */

/* ================= 整数幂 ================= */
/* 整数 `**` 的求值（见.ai_changes/0.1/215）：原先整数形态也编译为C的pow()（double），
   结果超出double的精确整数范围（2^53）时给出错误值——如 7**20 实测得到
   79792266297612000（正确值 ...201）、5**27 得到 ...3828224（正确值 ...828125）。

   这里按"平方-乘"在**整数域**求值：内部用uint64累乘（无符号溢出是良定义的、
   按2^64回绕），结果按调用点给出的目标类型回绕——与 `*` 的溢出口径一致
   （手册：定宽类型溢出按回绕）。生成代码把实参统一转成int64传入、把返回值再转
   成表达式的静态类型：对更窄的类型（int8/16/32）而言，"先按64位回绕再截断"与
   "直接按该宽度回绕"结果相同（模2^32/2^16/2^8同余），故一个助手覆盖全部整数类型。

   指数为负时（CPython的 `2 ** -1` 得float 0.5，而本语言该表达式的静态类型是
   整数）：按整数截断的确定值给出——|base|>1 给0，base为1给1，base为-1按指数
   奇偶给±1（0**负数给0；CPython在那处抛ZeroDivisionError，本语言没有该形状，
   与手册"整数幂"的其余口径一样取确定值）。 */
viola$lang$int64 viola$lang$intPow(viola$lang$int64 base, viola$lang$int64 exponent) {
    viola$lang$uint64 result = 1;
    viola$lang$uint64 factor = (viola$lang$uint64)base;
    viola$lang$int64 remaining = exponent;
    if (remaining < 0) {
        if (base == 1) {
            return 1;
        }
        if (base == -1) {
            return (remaining % 2 == 0) ? 1 : -1;
        }
        return 0;
    }
    while (remaining > 0) {
        if ((remaining & 1) != 0) {
            result *= factor;
        }
        remaining >>= 1;
        if (remaining > 0) {
            factor *= factor;
        }
    }
    return (viola$lang$int64)result;
}
