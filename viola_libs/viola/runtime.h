/* -*- coding: utf-8 -*-
 * Viola运行时库总头文件。
 *
 * 所有编译器生成的C代码都通过编译命令行的 -include 选项包含本文件，
 * 因此本文件提供所有生成代码依赖的类型定义、宏和函数声明。
 */
#ifndef VIOLA_RUNTIME_H
#define VIOLA_RUNTIME_H

#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <signal.h>
#include <math.h>

/* ================= 基本数据类型 ================= */
typedef bool viola$lang$bool;
/* Viola源代码中的int是int32的别名，编译器生成的C代码一律使用
   viola$lang$int32（见.ai_changes/0.1/151）；本类型保留供手写C代码使用。 */
typedef int32_t viola$lang$int;
typedef int8_t viola$lang$int8;
typedef int16_t viola$lang$int16;
typedef int32_t viola$lang$int32;
typedef int64_t viola$lang$int64;
typedef uint32_t viola$lang$uint;
typedef uint8_t viola$lang$uint8;
typedef uint16_t viola$lang$uint16;
typedef uint32_t viola$lang$uint32;
typedef uint64_t viola$lang$uint64;
typedef float viola$lang$float;
typedef float viola$lang$float32;
typedef double viola$lang$float64;
typedef long double viola$lang$float128;
typedef double viola$lang$double;
typedef long double viola$lang$long_double;
typedef void *viola$lang$ptr;

/* 切片默认结束位置的最大值 */
#define I_SIZE_MAX ((viola$lang$uint64)-1)
/* 调试标记中的源文件路径（由编译器生成时未提供，暂以NULL代替） */
#define $$_PATH NULL

/* ================= 内存分配（OOM策略） ================= */
/* 分配失败一律"报错后崩溃"（见.ai_changes/0.1/206）：向stderr打印一条
   "viola: out of memory in <在哪里>: ..."的诊断后abort()——先打印再崩溃，
   OOM现场可归因（对比空指针写出来的段错误：看不出是分配失败、也看不出在哪里
   失败）；绝不返回空指针让调用方继续往下写。

   编译器生成的代码不再直接调用C的malloc/calloc，而是一律调用下面三个助手：
   - viola$malloc：单个对象（结构体、切片、监听器、调用描述等）的分配；
   - viola$mallocArray：元素数组（"元素个数 × 元素大小"）的分配，先做乘积
     溢出检查（乘积回绕意味着分配到的块远小于调用方随后要写的字节数，即越界写，
     故与分配失败同一条路径处理），供sizeof(元素)*n这类分配使用；
   - viola$calloc：需要零初始化的分配（类实例：未被构造函数赋值的成员必须为
     零值，见.ai_changes/0.1/84/91），语义同C的calloc，同样在失败时报错崩溃；
   - viola$realloc：增长/缩小既有块的分配，语义同C的realloc（**成功时旧块已被
     释放**，返回值即新块，故必须用返回值覆盖旧指针），失败时报错崩溃。
   它们都保证"要么返回一块可用内存、要么不返回"（**永不返回NULL**：请求0字节时
   按1字节分配——C的malloc(0)可以合法地返回NULL，那会违反本约定）。
   因此调用点无需再判NULL；异常清理路径里"指针为NULL表示未持有对象"的既有写法
   也仍然成立（分配失败时进程已终止，走不到清理路径）。
   "有回退语义"的分配（失败后程序能给出确定且正确的降级结果）刻意不用这些助手：
   它们保留自己的NULL判定，见各处注释（.ai_changes/0.1/207五.2）。 */
void viola$outOfMemory(const char *where, const char *what, size_t bytes);
void *viola$malloc(size_t size);
void *viola$mallocArray(size_t count, size_t size);
void *viola$calloc(size_t count, size_t size);
void *viola$realloc(void *pointer, size_t size);

/* ================= 动态类型信息（虚函数表） ================= */
/* 虚方法槽位：同步实现与异步包装各一个函数指针。
   槽位下标由基类的方法声明顺序决定，子类重写的方法占用同一槽位，
   因此以基类类型引用派生类对象时按对象的实际类型分派
   （见.ai_changes/0.1/161）。 */
typedef struct viola$dynamic$VFuncSlot {
    void *$sync;   /* 同步实现（方法C名称） */
    void *$async;  /* 异步包装（方法C名称 + "$async"） */
} viola$dynamic$VFuncSlot;

/* 接口条目：某个类（的TypeInfo）对某接口提供的槽位数组。
   接口不在类的继承链上（一个类可实现多个接口），故接口的实现单独列在此表中，
   槽位下标由接口自身的方法顺序决定，因而同一个接口在各类中的下标一致
   （见.ai_changes/0.1/170(c)）。 */
typedef struct viola$dynamic$InterfaceEntry {
    struct viola$dynamic$TypeInfo *$interface;  /* 接口的类型信息 */
    viola$dynamic$VFuncSlot *vfunc;             /* 该类对应该接口的槽位数组 */
} viola$dynamic$InterfaceEntry;

typedef struct viola$dynamic$TypeInfo {
    struct viola$dynamic$TypeInfo *$parent;
    /* 类型的名称（UTF-8的C字符串）。类由编译器在__global__中写入，未定义toString
       的类由默认转换返回该名称（见.ai_changes/0.1/175(b)）；其余类型的名称由编译器
       生成的常量或运行库给出。 */
    const char *$name;
    /* 类型信息的具体种类（VIOLA_TYPE_KIND_*）：据此判别本结构体实际是哪种
       类型信息（见下面各"子类"），不再使用魔数（见.ai_changes/0.1/199二.3）。 */
    viola$lang$uint32 $kind;
} viola$dynamic$TypeInfo;

/* 类的类型信息（TypeInfo的"子类"）。
   结构体的公共前缀与TypeInfo一致，其后是本类型专有的数据（与struct sockaddr
   的做法相同：C没有继承，以相同的前缀字段表达"子类"关系）。类的实例的$$vtable
   指向本结构体，故虚分派与类型检查都经由它。
   布局：$parent、$name、$kind、vfunc、$del、$interfaces。 */
typedef struct viola$dynamic$ClassTypeInfo {
    struct viola$dynamic$TypeInfo *$parent;
    const char *$name;
    viola$lang$uint32 $kind;         /* VIOLA_TYPE_KIND_CLASS或VIOLA_TYPE_KIND_INTERFACE */
    viola$dynamic$VFuncSlot *vfunc;  /* 虚方法槽位数组；无虚方法时为NULL */
    /* 虚析构入口：签名与析构函数一致（void (*)(<类> *, viola$threads$Listener *)）。
       编译器生成的析构函数在开头比较对象的$$vtable与自身的TypeInfo：不同则经此
       转交对象的实际类型的析构函数，从而实现虚析构（见.ai_changes/0.1/170(a)）。 */
    void *$del;
    /* 本类型实现的接口条目数组，以$interface为NULL的条目结尾；
       未实现任何接口时为NULL（见.ai_changes/0.1/170(c)）。 */
    const viola$dynamic$InterfaceEntry *$interfaces;
    /* VIOLA_CLASS_FLAG_*的位或（见下）。类由编译器在定义处写进类型信息常量
       （见backend/definition.py的outer_text），运行库自带的类（异常族）在
       exception.c里直接写。运行期问"这个对象是不是wrapper/unsafe类的实例"
       时读它（见viola$lang$isUnsafeManagedObject）：异步调用点的实参（含
       接收者）静态类型是接口、动态类型只有运行期才知道时，据此决定该调用
       是在调用方线程上就地执行（串行化）还是照常入队（见.ai_changes/0.1/245二.9）。 */
    viola$lang$uint32 $flags;
    /* 按对象的**实际**类分配并逐成员复制一个新对象（返回值引用计数为1；
       不接受NULL）。对象更新式`obj => { ... }`的源对象静态类型是基类/接口时，
       编译器按静态类型分配的副本会截断派生类的成员、却保留动态vtable
       （越界访问/堆破坏，见.ai_changes/0.1/253二.8的答复(b)），故改由本入口按
       运行期类型克隆。编译器为每个非cpart类生成实现并写入类型信息常量；
       运行库手写的类（异常族）为NULL，调用方退回按静态类型复制——异常族各
       子类不增加字段，静态复制是完整的。 */
    void *(*$clone)(void *src);
} viola$dynamic$ClassTypeInfo;

/* 类的类型信息标志位（$flags）。 */
/* 实例按"wrapper/unsafe类对象"参与async串行化：类自身或任一祖先以`wrapper`
   或`unsafe`声明，或绑定到编译器内置的wrapper类（string/file/异常族/
   Function）。wrapper类可以派生子类，子类实例的内存管理与任何祖先同为
   手动管理，故按祖先链传播——由编译器写进各类型的类型信息常量。 */
#define VIOLA_CLASS_FLAG_UNSAFE_MANAGED ((viola$lang$uint32)1)
/* 第258轮：$flags的高位（从第8位起）编码"创建线程令牌字段在实例结构体中的
   偏移/8"，供**定义在普通基类上的方法**在入口判断"动态类型是不是受管的
   wrapper/unsafe类"——那些方法自己的静态接收者没有该字段，无法按静态布局
   读取（见.ai_changes/0.1/258五·258.1与viola$lang$objectOwnerToken）。
   0表示"受管但不跟踪本字段"（如异常族：运行库按基类大小分配对象，类型信息
   里只置UNSAFE_MANAGED位）；字节偏移按8对齐（uint64字段）。 */
#define VIOLA_CLASS_FLAG_OWNER_OFFSET_SHIFT ((viola$lang$uint32)8)

/* ================= 类型信息（TypeInfo）与类型标签 ================= */
/* 类型信息描述"一个类型"。它有两个用途：
   1) 函数值（Function结构体）的形参类型表argTypes（见.ai_changes/0.1/197一.3）：
      函数值调用点的形参类型只在运行期可知，据它做动态类型检查；
   2) 每个对象实例的$$vtable字段（偏移16，见上文"对象基类"）：(as T)的运行期
      检查据此判断对象的实际类型能否转换为目标类型（见.ai_changes/0.1/216）。
   各类型信息结构体都以viola$dynamic$TypeInfo开头（"子类"），
   故可以viola$dynamic$TypeInfo *相互传递，并以$kind判别具体种类：
     - 基本数据类型与ptr：viola$lang$type$BasicTypeInfo（即TypeInfo本身，
       $parent为NULL）；
     - 类与接口类型：该类/接口的ClassTypeInfo（全局唯一，由定义该类的模块提供
       定义）；
     - 数组、元组、函数类型：下面声明的各结构体（每种类型一个全局单例，由
       编译器生成）；
     - 运行库自带的对象类型（string/slice/object，以及运行库手写的对象如
       file/Stat/Request）：viola$lang$type$BasicTypeInfo常量，种类为NOT_VALUE
       （"非值类型"）；其中string/slice/object三者各有自己的常量，运行库手写的
       其它对象类型没有（它们的$$vtable为NULL或viola$lang$type$other$$tag）；
     - wrapper类与unsafe类：该类自己的ClassTypeInfo（与普通类一样由定义该类的
       模块提供定义、在__global__中初始化$parent，见.ai_changes/0.1/7一.4）；
     - cpart类（按约定直接视为C结构体）与运行库的绑定类（结构体由C侧定义、
       不参与虚分派）：与"已知但无法在运行期分辨的类型"共用
       viola$lang$type$other$$tag（$name为"non-value"）。
   基本数据类型的值在C层仍是裸数据（int32就是一个int32_t，不带附加信息），
   也不单独用指针指向标签；类型信息只出现在argTypes里。
   $parent链上只出现参与虚分派的类型（类与接口）——数组/元组/函数类型的信息
   $parent为NULL（它们之间按结构递归比较，不是沿链派生），故读ClassTypeInfo
   专有字段前必须按$kind判别（见.ai_changes/0.1/216）。 */

/* 基本数据类型、ptr与"非值类型"的类型信息：仅有公共前缀，$parent为NULL */
typedef viola$dynamic$TypeInfo viola$lang$type$BasicTypeInfo;

/* 数组类型的类型信息：元素类型可以嵌套（如int32[][]的元素是int32[]） */
typedef struct viola$lang$type$ArrayTypeInfo {
    struct viola$dynamic$TypeInfo *$parent;  /* NULL */
    const char *$name;                       /* 类型名（供报错用） */
    viola$lang$uint32 $kind;                 /* VIOLA_TYPE_KIND_ARRAY */
    struct viola$dynamic$TypeInfo *$element; /* 元素类型 */
} viola$lang$type$ArrayTypeInfo;

/* 元组类型的类型信息：成员类型数组长度为$memberCount（元素类型可以嵌套） */
typedef struct viola$lang$type$TupleTypeInfo {
    struct viola$dynamic$TypeInfo *$parent;  /* NULL */
    const char *$name;                       /* 类型名（供报错用） */
    viola$lang$uint32 $kind;                 /* VIOLA_TYPE_KIND_TUPLE */
    viola$lang$uint64 $memberCount;
    struct viola$dynamic$TypeInfo **$members;
} viola$lang$type$TupleTypeInfo;

/* 函数类型的类型信息：形参类型数组与返回值类型数组（与函数类型的两组类型
   一一对应，元素类型可以嵌套） */
typedef struct viola$lang$type$FunctionTypeInfo {
    struct viola$dynamic$TypeInfo *$parent;  /* NULL */
    const char *$name;                       /* 类型名（供报错用） */
    viola$lang$uint32 $kind;                 /* VIOLA_TYPE_KIND_FUNCTION */
    viola$lang$uint64 $argCount;
    struct viola$dynamic$TypeInfo **$args;
    viola$lang$uint64 $returnCount;
    struct viola$dynamic$TypeInfo **$returns;
} viola$lang$type$FunctionTypeInfo;

#define VIOLA_TYPE_KIND_VALUE ((viola$lang$uint32)1)           /* 基本数据类型 */
#define VIOLA_TYPE_KIND_PTR ((viola$lang$uint32)2)             /* ptr */
/* 已知但不是基本数据类型的值（类之外的复合类型：数组、元组、函数值，
   以及运行库自带的无TypeInfo类型如string/slice，cpart类与运行库的绑定类）。
   有了它，调用点可以判出"形参是基本数据类型、实参本该是别的类型"这类不符。
   具体是哪一种非值类型由各常量自身的身份（指针）区分（见viola$lang$type$
   argumentMatches）；wrapper类与unsafe类有自己的ClassTypeInfo，不用它 */
#define VIOLA_TYPE_KIND_NOT_VALUE ((viola$lang$uint32)3)
#define VIOLA_TYPE_KIND_CLASS ((viola$lang$uint32)4)           /* 类 */
#define VIOLA_TYPE_KIND_INTERFACE ((viola$lang$uint32)5)       /* 接口 */
#define VIOLA_TYPE_KIND_ARRAY ((viola$lang$uint32)6)           /* 数组 */
#define VIOLA_TYPE_KIND_TUPLE ((viola$lang$uint32)7)           /* 元组 */
#define VIOLA_TYPE_KIND_FUNCTION ((viola$lang$uint32)8)        /* 函数值 */

extern const viola$lang$type$BasicTypeInfo viola$lang$type$bool$$tag;
extern const viola$lang$type$BasicTypeInfo viola$lang$type$int8$$tag;
extern const viola$lang$type$BasicTypeInfo viola$lang$type$int16$$tag;
extern const viola$lang$type$BasicTypeInfo viola$lang$type$int32$$tag;
extern const viola$lang$type$BasicTypeInfo viola$lang$type$int64$$tag;
extern const viola$lang$type$BasicTypeInfo viola$lang$type$uint8$$tag;
extern const viola$lang$type$BasicTypeInfo viola$lang$type$uint16$$tag;
extern const viola$lang$type$BasicTypeInfo viola$lang$type$uint32$$tag;
extern const viola$lang$type$BasicTypeInfo viola$lang$type$uint64$$tag;
extern const viola$lang$type$BasicTypeInfo viola$lang$type$float32$$tag;
extern const viola$lang$type$BasicTypeInfo viola$lang$type$float64$$tag;
extern const viola$lang$type$BasicTypeInfo viola$lang$type$float128$$tag;
extern const viola$lang$type$BasicTypeInfo viola$lang$type$ptr$$tag;
extern const viola$lang$type$BasicTypeInfo viola$lang$type$other$$tag;
/* 运行库自带的对象类型（没有ClassTypeInfo：不参与虚方法分派，但**有**运行期
   类型信息——其实例结构体在偏移16处有$$vtable指向这里，见.ai_changes/0.1/216。
   三者是各自独立的具体类型，按常量身份区分。 */
extern const viola$lang$type$BasicTypeInfo viola$lang$type$string$$tag;
extern const viola$lang$type$BasicTypeInfo viola$lang$type$slice$$tag;
extern const viola$lang$type$BasicTypeInfo viola$lang$type$object$$tag;

/* 运行库自建的四种数组类型（string[]/ptr[]/uint8[]/uint16[]）的类型信息常量
   （定义在runtime.c：这四种数组的结构体/创建点都在运行库内部，见下面四种
   数组结构体的声明；运行库创建它们时把对应常量写入对象的$$vtable，见开发疑问
   记录216；编译器生成代码时按同样的名字引用它们，故编译器不再为这四种数组
   生成定义，见symbol.py的type_tag_impl_texts与_TYPE_TAG_RUNTIME_ARRAY_NAMES）。
   其它数组类型（int32[]、float64[][]等）的类型信息仍由编译器按需生成在唯一的
   编译单元__main__.c中。 */
extern const viola$lang$type$ArrayTypeInfo viola$lang$string$$array$$tag;
extern const viola$lang$type$ArrayTypeInfo viola$lang$ptr$$array$$tag;
extern const viola$lang$type$ArrayTypeInfo viola$lang$uint8$$array$$tag;
extern const viola$lang$type$ArrayTypeInfo viola$lang$uint16$$array$$tag;

/* 获取类型信息的名称（$name），供报错使用 */
const char *viola$lang$type$tagName(const viola$dynamic$TypeInfo *tag);

/* 判断"静态类型为arg_tag、实际类型表为actual_vtable的实参"能否赋给
   "类型为formal_tag的形参"。规则与赋值允许的隐式转换一致：
     - 基本数据类型之间需要类型相同（类型信息按指针唯一）；
     - 类/接口类型：按实际类型沿$parent链（并查接口表）判子类型；
     - object形参接受一切非基本数据类型的实参；
     - 具体的非值类型（string、slice）须与实参的类型信息是同一个常量；
     - ptr接受一切非基本数据类型的实参（对象、其它ptr、数组/元组/函数值等）；
     - 数组按元素类型递归判断；元组/函数类型须结构一致。
   参数为NULL（类型不可在运行期表示）时一律放行。 */
int viola$lang$type$argumentMatches(void *actual_vtable,
                                    const viola$dynamic$TypeInfo *arg_tag,
                                    const viola$dynamic$TypeInfo *formal_tag);

/* 判断"实际类型为obj_vtable的对象"能否转换为目标类型target_vtable：
   (as T)的运行期检查用的就是本函数（见.ai_changes/0.1/216）。
     - obj_vtable为NULL（对象的类型不可在运行期表示，如未写入$$vtable）：
       返回0——转换失败并抛出可捕获异常，而不是崩溃；
     - 指针相等（同一个类型信息常量）即为真；
     - 目标的种类为类/接口：沿obj_vtable的$parent链查找，再查接口表；
     - 目标的种类为数组：实参必须是数组，且两侧的元素类型也满足本规则
       （逐层递归；元素为类/接口时按$parent链判断，故Cat[]可转为Animal[]、
       反之不可）；
     - 目标的种类为元组/函数类型：实参须是同种类且结构完全一致；
     - 目标为其它具体类型（基本数据类型、ptr、string/slice/object等非值类型）：
       只认指针相等（具体的非值类型之间没有子类型关系）。
   注：$parent链上都是参与虚分派的类型（类/接口），接口表只有类/接口的类型
   信息才有，故读$interfaces之前按$kind判别（见.ai_changes/0.1/216）。 */
int viola$lang$convertibleTo(void *obj_vtable, void *target_vtable);

/* 判断对象是否为wrapper/unsafe类的实例（读其类型信息的$flags，见
   VIOLA_CLASS_FLAG_UNSAFE_MANAGED与.ai_changes/0.1/245二.9）。
   object为NULL、$$vtable为NULL，或类型信息的种类不是类/接口（基本数据类型、
   string/slice/数组/元组/函数值等没有ClassTypeInfo的种类）时返回假。

   static inline（见.ai_changes/0.1/246二.7的答复"如果实现起来不难，可以现在做"）：
   生成的异步调用点对**每个候选实参**都要问一次本判定（见_managed_check_text），
   改前是跨翻译单元的真实调用（每个async语句每个候选多一次call/ret）；本函数
   只有几次指针读与$kind判别，放进本头文件内联后调用点只剩这几条指令——与
   refcount助手（见"原子引用计数"一节）同一手法。未使用的助手不产生符号、
   也不触发-Wunused-function警告（runtime.h由-include强制包含）。
   定义在下面"对象基类"一节之后（要读viola$lang$object的$$vtable字段）——
   故此处只写说明、不另写声明（static定义之前的非static声明是C的错误）。 */
/* 取某类型对某接口提供的槽位数组（无则返回NULL）。
   供接口类型的接收者上的方法调用按接口的槽位下标分派（见.ai_changes/0.1/170(c)）。 */
viola$dynamic$VFuncSlot *viola$lang$interfaceVfunc(void *vtable, void *interface_vtable);
/* 取对象的类名（未参与虚分派或无名字时返回"object"），供默认的toString使用 */
const char *viola$lang$objectTypeName(viola$lang$ptr object);

/* ================= 数组越界检查 ================= */
/* 数组下标访问（__getitem__/__setitem__）的越界检查由本符号控制：
   默认开启，越界时上报viola.lang.exception的IndexError（可被catch捕获）；
   以-DVIOLA_ARRAY_BOUNDS_CHECK=0编译可关闭该检查（关闭后越界访问为
   未定义行为，仅用于对性能敏感且已确认下标安全的场景）。
   见.ai_changes/0.1/124。 */
#ifndef VIOLA_ARRAY_BOUNDS_CHECK
#define VIOLA_ARRAY_BOUNDS_CHECK 1
#endif

/* ================= 原子引用计数 ================= */
/* 对象的引用计数$refCount以系统提供的原子设施进行增减：多线程（viola.thread）
   可并发持有同一对象，非原子的计数会发生丢失更新，进而导致提前释放或重复释放
   （见versions_dev_plan_zh.md"漏洞修复"）。
   各编译环境下所用的系统原子设施：
     - C11及以上的C：_Atomic（<stdatomic.h>）与atomic_fetch_*_explicit；
     - C++11及以上：std::atomic（<atomic>）；
     - 其它（C99等）：GCC/Clang的__atomic内建函数、MSVC的_Interlocked内建函数。
   无论采用哪一种，viola$lang$atomic_uint32的大小与对齐都与viola$lang$uint32相同，
   故各结构体的布局（以及编译器侧的结构体布局校验）不受影响。 */
#if defined(__cplusplus) && (__cplusplus >= 201103L)
#include <atomic>
typedef std::atomic<viola$lang$uint32> viola$lang$atomic_uint32;
#define VIOLA_REFCOUNT_ADD_FETCH(p, value) ((p)->fetch_add((value), std::memory_order_seq_cst) + (value))
#define VIOLA_REFCOUNT_SUB_FETCH(p, value) ((p)->fetch_sub((value), std::memory_order_seq_cst) - (value))
#define VIOLA_REFCOUNT_LOAD(p) ((p)->load(std::memory_order_seq_cst))
#define VIOLA_REFCOUNT_STORE(p, value) ((p)->store((value), std::memory_order_seq_cst))
#elif (defined(__STDC_VERSION__) && __STDC_VERSION__ >= 201112L && !defined(__STDC_NO_ATOMICS__)) \
    || (defined(__GNUC__) && (__GNUC__ >= 5)) \
    || defined(__clang__)
/* GCC/Clang在C99等更早的标准模式下也提供_Atomic与<stdatomic.h>扩展。
   **clang必须显式列出**（见.ai_changes/0.1/243五·8）：clang为兼容性把__GNUC__报成4，
   而跑板默认的`-std=gnu99`下__STDC_VERSION__是199901L，两个判据都不成立——
   zig cc（clang）因此落到下面的非原子退化分支，多线程并发持有一个对象时
   $refCount的增减发生丢失更新：同一对象析构两次、free两次（Windows实测
   0xC0000374堆破坏），或计数虚高、析构永不执行（实测4任务×20000轮引用计数
   增减5/5次堆破坏；仅把-std=gnu99换成-std=gnu11即5/5干净）。
   clang在C99/gnu99下同样提供_Atomic与<stdatomic.h>（本文件按此实测通过），
   故直接并入本分支。 */
#include <stdatomic.h>
typedef _Atomic viola$lang$uint32 viola$lang$atomic_uint32;
/* atomic_fetch_*返回的是操作前的值，而refcount_inc/dec约定"返回操作后的值"
   （dec返回0即本次递减丢弃了最后一个引用），故在此补齐差值。
   其余分支（C++的fetch_add、MSVC的_InterlockedExchangeAdd、退化分支的复合赋值）
   本来就返回操作后的值，四个分支的语义由此一致。 */
#define VIOLA_REFCOUNT_ADD_FETCH(p, value) (atomic_fetch_add_explicit((p), (value), memory_order_seq_cst) + (value))
#define VIOLA_REFCOUNT_SUB_FETCH(p, value) (atomic_fetch_sub_explicit((p), (value), memory_order_seq_cst) - (value))
#define VIOLA_REFCOUNT_LOAD(p) atomic_load_explicit((p), memory_order_seq_cst)
#define VIOLA_REFCOUNT_STORE(p, value) atomic_store_explicit((p), (value), memory_order_seq_cst)
#elif defined(_MSC_VER)
#include <intrin.h>
typedef volatile viola$lang$uint32 viola$lang$atomic_uint32;
#define VIOLA_REFCOUNT_ADD_FETCH(p, value) ((viola$lang$uint32)(_InterlockedExchangeAdd((volatile long *)(p), \
    (long)(value)) + (long)(value)))
#define VIOLA_REFCOUNT_SUB_FETCH(p, value) ((viola$lang$uint32)(_InterlockedExchangeAdd((volatile long *)(p), \
    -(long)(value)) - (long)(value)))
#define VIOLA_REFCOUNT_LOAD(p) (*(p))
#define VIOLA_REFCOUNT_STORE(p, value) (*(p) = (value))
#else
typedef viola$lang$uint32 viola$lang$atomic_uint32;
#define VIOLA_REFCOUNT_ADD_FETCH(p, value) (*(p) += (value))
#define VIOLA_REFCOUNT_SUB_FETCH(p, value) (*(p) -= (value))
#define VIOLA_REFCOUNT_LOAD(p) (*(p))
#define VIOLA_REFCOUNT_STORE(p, value) (*(p) = (value))
#endif

/* 增减引用计数（返回操作后的值） */
static inline viola$lang$uint32 viola$lang$refcount_inc(viola$lang$atomic_uint32 *ref_count) {
    return VIOLA_REFCOUNT_ADD_FETCH(ref_count, 1);
}

/* 递减引用计数，返回递减后的值：返回0表示此次递减丢弃了最后一个引用，
   调用方应随即释放对象。整个"递减并判断是否归零"是一次原子操作，
   避免两个线程各自递减后都读到0而重复释放（见versions_dev_plan_zh.md"漏洞修复"）。 */
static inline viola$lang$uint32 viola$lang$refcount_dec(viola$lang$atomic_uint32 *ref_count) {
    return VIOLA_REFCOUNT_SUB_FETCH(ref_count, 1);
}

/* 读取引用计数 */
static inline viola$lang$uint32 viola$lang$refcount_get(const viola$lang$atomic_uint32 *ref_count) {
    return VIOLA_REFCOUNT_LOAD(ref_count);
}

/* 写入引用计数（仅在对象尚未被其他线程共享时使用，如分配点） */
static inline void viola$lang$refcount_set(viola$lang$atomic_uint32 *ref_count, viola$lang$uint32 value) {
    VIOLA_REFCOUNT_STORE(ref_count, value);
}

/* 容器（数组）元素的持有与释放：元素存入容器时计一次数，容器析构时递减。
   编译器按元素类型选用下面的一对宏——对象元素用VIOLA_ELEM_RETAIN，
   基本类型元素（无$refCount）用VIOLA_ELEM_RETAIN_NOOP（求值后丢弃）。
   计数按"$refCount位于对象首字段（偏移0）"直接取址，而不写成(e)->$refCount：
   数组方法的实现生成在__main__.c中，彼时元素类型通常只有前向声明，按成员名
   访问会报"invalid use of incomplete typedef"（见.ai_changes/0.1/190）。
   该布局由runtime.h"对象基类"保证，runtime.c的元组析构也是同样做法。 */
#define VIOLA_ELEM_RETAIN(e) do { \
    if ((e)) { viola$lang$refcount_inc((viola$lang$atomic_uint32 *)(void *)(e)); } \
} while (0)
#define VIOLA_ELEM_RETAIN_NOOP(e) ((void)(e))

/* 类类型的每个typedef都带include guard（守卫宏与编译器生成的一致，
   见backend/symbol.py的class_forward_decl_text与class_type_def_guard_prefix）：
   C99不允许在同一作用域内重复typedef，而同一个类类型会在本头文件、threads.h、
   各模块头文件与__main__.c中反复出现，clang在-std=gnu99下对重复typedef报
   -Wtypedef-redefinition（见.ai_changes/0.1/197一.7）。
   结构体定义与前置于其前的前置声明分开：前置声明给出`typedef struct X X;`，
   结构体定义只写`struct X { ... };`——两处都typedef会与别处的前置声明重复，
   而共用一个宏又会因前置声明先出现而把整段定义屏蔽掉（引用处报incomplete
   definition）。 */
/* ================= 对象基类 ================= */
/* **所有对象类型**（类实例、string/slice、数组、元组、函数值与运行库手写的
   对象）的实例结构体都以相同的三个字段开头：$refCount、$parent、$$vtable
   （见.ai_changes/0.1/216）。$$vtable位于偏移16（$refCount 4字节 + 4字节填充 +
   $parent 8字节），指向该类型全局唯一的类型信息常量（TypeInfo，见下文"类型
   信息（TypeInfo）与类型标签"）。
   统一的布局使"按某个对象的实际类型判断它能否转换为目标类型"可以只读这一个
   字段——(as T)的运行期检查即`viola$lang$convertibleTo(obj->$$vtable, &T的类型
   信息)`，与对象静态类型无关（见.ai_changes/0.1/216、215）。
   $$vtable为NULL表示"该对象的类型不可在运行期表示"，convertibleTo对NULL一律
   判否（转换失败抛异常），故未写该字段的对象不会崩溃。 */
#ifndef _VIOLA_FWD_T_viola$lang$object
#define _VIOLA_FWD_T_viola$lang$object
typedef struct viola$lang$object viola$lang$object;
#endif
#ifndef _VIOLA_CLASS_T_viola$lang$object
#define _VIOLA_CLASS_T_viola$lang$object
struct viola$lang$object {
    viola$lang$atomic_uint32 $refCount;
    viola$lang$ptr $parent;
    /* 对象的实际类型：指向viola$lang$type$object$$tag。object类型的值实际持有
       的是派生类实例、string、数组等，它们的$$vtable是自己的类型信息 */
    viola$lang$ptr $$vtable;
};
#endif

/* 判断对象是否为wrapper/unsafe类的实例（static inline定义，见上方声明处的
   说明与.ai_changes/0.1/246二.7）。放在此处是因为要读viola$lang$object的$$vtable。 */
static inline viola$lang$bool viola$lang$isUnsafeManagedObject(viola$lang$ptr object) {
    const viola$dynamic$TypeInfo *vtable = NULL;
    if (object == NULL) {
        return 0;
    }
    /* $$vtable在对象实例的偏移16处（所有对象类型共有的三个前置字段，
       见上"对象基类"）。为NULL表示类型不可在运行期表示 */
    vtable = (const viola$dynamic$TypeInfo *)
        ((const viola$lang$object *)object)->$$vtable;
    if (vtable == NULL) {
        return 0;
    }
    /* $flags是ClassTypeInfo专有的数据：数组/元组/函数值以及string/slice/object
       的类型信息不是ClassTypeInfo（见"类型信息"一节），按$kind判别后才可读 */
    if (vtable->$kind != VIOLA_TYPE_KIND_CLASS &&
            vtable->$kind != VIOLA_TYPE_KIND_INTERFACE) {
        return 0;
    }
    return (((const viola$dynamic$ClassTypeInfo *)vtable)->$flags
            & VIOLA_CLASS_FLAG_UNSAFE_MANAGED) != 0;
}

/* 取对象**动态类型**记录的"创建线程令牌"（见.ai_changes/0.1/258五·258.1与
   manual_zh的"unsafe与wrapper"）。返回0表示"该对象的动态类型不跟踪创建线程"
   ——不受管，或受管但布局由运行库固定（异常族、string/file/Stat等：它们的
   类型信息只置UNSAFE_MANAGED位，偏移位为0）。编译器为**定义在普通基类上的
   实例方法**生成入口检查调用本函数：普通基类自身没有$ownerThread字段，但其
   普通子类可能被wrapper/unsafe类继承，动态类型到运行期才知道；受管类型的
   类型信息里记着该字段的偏移（$flags高位，见VIOLA_CLASS_FLAG_OWNER_OFFSET_SHIFT）。
   偏移按8字节为单位编码，字段是uint64故天然8对齐。 */
static inline viola$lang$uint64 viola$lang$objectOwnerToken(const void *object) {
    const viola$dynamic$TypeInfo *vtable = NULL;
    viola$lang$uint32 flags;
    viola$lang$uint32 offset;
    if (object == NULL) {
        return 0;
    }
    vtable = (const viola$dynamic$TypeInfo *)
        ((const viola$lang$object *)object)->$$vtable;
    if (vtable == NULL) {
        return 0;
    }
    if (vtable->$kind != VIOLA_TYPE_KIND_CLASS &&
            vtable->$kind != VIOLA_TYPE_KIND_INTERFACE) {
        return 0;
    }
    flags = ((const viola$dynamic$ClassTypeInfo *)vtable)->$flags;
    if ((flags & VIOLA_CLASS_FLAG_UNSAFE_MANAGED) == 0) {
        return 0;
    }
    offset = flags >> VIOLA_CLASS_FLAG_OWNER_OFFSET_SHIFT;
    if (offset == 0) {
        return 0;
    }
    return *(const viola$lang$uint64 *)((const char *)object + (offset << 3));
}

/* 按对象的实际类克隆一份（对象更新式经基类/接口静态类型复制时用，见
   viola$dynamic$ClassTypeInfo.$clone与.ai_changes/0.1/253二.8）。返回NULL表示
   该对象的实际类型不提供克隆入口（运行库手写布局的类等），调用方退回按
   静态类型复制。返回值引用计数为1，源对象不变；成员按编译器生成的实现
   浅复制（对象成员另持一次计数）。 */
static inline void *viola$lang$cloneObject(void *source) {
    const viola$dynamic$TypeInfo *vtable = NULL;
    if (source == NULL) {
        return NULL;
    }
    vtable = (const viola$dynamic$TypeInfo *)
        ((const viola$lang$object *)source)->$$vtable;
    if (vtable == NULL) {
        return NULL;
    }
    /* 只有ClassTypeInfo有$clone（数组/元组/函数值/string等的类型信息不是
       ClassTypeInfo，见上） */
    if (vtable->$kind != VIOLA_TYPE_KIND_CLASS &&
            vtable->$kind != VIOLA_TYPE_KIND_INTERFACE) {
        return NULL;
    }
    if (((const viola$dynamic$ClassTypeInfo *)vtable)->$clone == NULL) {
        return NULL;
    }
    return ((const viola$dynamic$ClassTypeInfo *)vtable)->$clone(source);
}

/* ================= 字符串 ================= */
#ifndef _VIOLA_FWD_T_viola$lang$string
#define _VIOLA_FWD_T_viola$lang$string
typedef struct viola$lang$string viola$lang$string;
#endif
#ifndef _VIOLA_CLASS_T_viola$lang$string
#define _VIOLA_CLASS_T_viola$lang$string
struct viola$lang$string {
    viola$lang$atomic_uint32 $refCount;
    viola$lang$ptr $parent;
    /* 指向viola$lang$type$string$$tag（见"对象基类"的说明） */
    viola$lang$ptr $$vtable;
    viola$lang$uint64 length;
    viola$lang$uint16 *data;
    /* data是否指向静态存储（字符串字面量的数据在静态区，见.ai_changes/0.1/205）。
       非0时析构不释放data——静态数组不属于堆。
       $$vtable插入到$parent之后（偏移16，与所有对象类型一致，见.ai_changes/0.1/
       216），故本字段在结构体末尾这一事实**不再**让位置初始化器自然置0：
       本仓内所有按位置初始化viola$lang$string的地方都必须显式写出
       `{1, NULL, &viola$lang$type$string$$tag, <len>, <data>, 0}`（见
       io/print.c、io/file.c、os/path.c与backend/statement.py的标记文本）。 */
    viola$lang$uint8 $dataStatic;
};
#endif

/* 从C字符串（UTF-8）创建Viola字符串 */
viola$lang$string *viola$lang$string$fromCharString(const char *str);
/* 由静态存储的UTF-16码元数组创建字符串：不复制数据，data直接指向传入的
   数组（length为0时data=NULL），$dataStatic置1使析构不释放该数组。
   供编译器生成的字符串字面量使用（见.ai_changes/0.1/205）。 */
viola$lang$string *viola$lang$string$fromStaticData(const viola$lang$uint16 *data, size_t length);
/* 将Viola字符串（UTF-16）转换为UTF-8的C字符串（调用方负责释放） */
char *viola$lang$string$toCharString(const viola$lang$string *str);
/* 数组解码接口（由__main__.c调用，返回argv元素对应的字符串） */
viola$lang$string *viola$lang$string$$array$decode(const char *str, const char *encoding);

/* ================= 切片 ================= */
#ifndef _VIOLA_FWD_T_viola$lang$slice
#define _VIOLA_FWD_T_viola$lang$slice
typedef struct viola$lang$slice viola$lang$slice;
#endif
#ifndef _VIOLA_CLASS_T_viola$lang$slice
#define _VIOLA_CLASS_T_viola$lang$slice
struct viola$lang$slice {
    viola$lang$atomic_uint32 $refCount;
    viola$lang$ptr $parent;
    /* 指向viola$lang$type$slice$$tag（见"对象基类"的说明；$$vtable插在
       $parent之后，偏移16，见.ai_changes/0.1/216） */
    viola$lang$ptr $$vtable;
    viola$lang$uint64 start;
    viola$lang$uint64 end;
    viola$lang$uint64 step;
    /* 上界是否被写出（见.ai_changes/0.1/205）：1=源码里写了上界表达式（如s[2:5]、
       s[:-1]），此时end按有符号数解释、负值从末尾计数；0=上界被省略（如s[2:]、
       s[:]），end无意义、按容器长度处理（负步长时按"第一个元素之前"处理）。
       原先以end==I_SIZE_MAX作"省略上界"的哨兵，与显式写-1在运行期完全同值而
       不可区分（s[:-1]曾被当成整串），故改由本字段判定；end仍由编译器写为
       I_SIZE_MAX作为占位值。字段置于末尾：编译器只按字段名访问切片，不依赖
       布局，但已有字段的顺序与名字不可改动（见.ai_changes/0.1/205）。 */
    viola$lang$uint8 hasEnd;
    /* 下界是否被写出（见.ai_changes/0.1/208，承206一.5）：1=源码里写了下界表达式
       （如s[0:]、s[2:-1]、s[i::-1]），此时start按有符号数解释、负值从末尾计数；
       0=下界被省略（如s[:]、s[::2]、s[::-1]），start无意义——运行期按步长取向：
       正步长取0、负步长取容器的最后一个下标（n-1）。
       原先没有本字段，SliceRef对省略的下界写的是字面量0，a[::-1]与a[0::-1]
       （以及下界为变量而运行期取0的a[i::-1]）生成的切片对象完全同值
       （start=0、end=I_SIZE_MAX、step=-1、hasEnd=0），而CPython里前者从末尾
       开始（整个容器逆序）、后者从下标0开始（只取一个元素）——负步长因此曾
       一律上报可捕获异常。本字段补齐后，负步长按CPython语义（PySlice语义）
       实现：省略的边界按步长取默认值，写出的边界按有符号数归一化后截断。
       字段同样置于末尾，不在既有字段之间插入（见上一条注释）。 */
    viola$lang$uint8 hasStart;
};
#endif

/* 空切片单例（viola$lang$slice$empty）在239轮已删除：切片的null不是合法空值
   （237.txt二.3的答复"应当抛异常"），而238.txt二.2的答复进一步定为"如果切片是
   NULL，则不应进行求值，而是直接报错"——NULL切片的上报点（数组/字符串的切片
   入口、切片的字段读取）一律上报可捕获异常后立即返回，不再把NULL归一到某个
   继续值，单例因此没有任何引用。 */

/* ================= 异常 ================= */
#ifndef _VIOLA_FWD_T_viola$lang$exception$Exception
#define _VIOLA_FWD_T_viola$lang$exception$Exception
typedef struct viola$lang$exception$Exception viola$lang$exception$Exception;
#endif
#ifndef _VIOLA_CLASS_T_viola$lang$exception$Exception
#define _VIOLA_CLASS_T_viola$lang$exception$Exception
struct viola$lang$exception$Exception {
    viola$lang$atomic_uint32 $refCount;
    viola$lang$ptr $parent;
    viola$lang$ptr $$vtable;
    viola$lang$string *message;
    /* 被抑制的异常链表（见.ai_changes/0.1/196）：清理路径上取回的任务异常在已有
       异常正在传播时不再被丢弃，而是挂到该异常上随其一同报告与释放 */
    viola$lang$exception$Exception *$suppressed;
    viola$lang$exception$Exception *$suppressedNext;
    /* 抛出位置（见.ai_changes/0.1/216二.6）：$file指向**静态C字符串**（编译期由
       编译器的ThrowStmt写入、或运行库的上报入口从形参写入），故不参与引用计数、
       析构也不释放它；$line为0表示"无位置信息"（what()据此决定是否追加位置行）。
       字段同样置于末尾：既有字段的偏移不变，且必须与编译器侧的内置镜像
       （symbol.py的ExceptionTypeName）**同顺序同类型**——两处不一致会让派生类
       （如viola.lang.exception.RuntimeException）的C结构体成员错位。 */
    const char *$file;
    viola$lang$uint32 $line;
};
#endif

/* 异常子类的结构体（见viola/lang/exception.vla与.ai_changes/0.1/227二.1）：
   与Exception逐字段相同（这些子类不增加任何字段，只提供一个不同的$$vtable，
   使catch能按类精确捕获）。布局的冻结方式与Exception相同：编译器为每个
   wrapper类生成的镜像结构体与下面这份靠同名include guard二选一，
   _wrapper_layout_asserts再逐字段断言两处一致（见.ai_changes/0.1/197二.6）。
   vtables、构造函数与析构函数由lang/exception.c提供。 */
#define VIOLA_EXCEPTION_SUBCLASS_STRUCT(NAME) \
    struct NAME { \
        viola$lang$atomic_uint32 $refCount; \
        viola$lang$ptr $parent; \
        viola$lang$ptr $$vtable; \
        viola$lang$string *message; \
        viola$lang$exception$Exception *$suppressed; \
        viola$lang$exception$Exception *$suppressedNext; \
        const char *$file; \
        viola$lang$uint32 $line; \
    }

/* 各异常子类的结构体（每个类的正式定义就在本处，供运行库翻译单元与生成代码
   共用；编译器为同名wrapper类生成的镜像结构体靠同名的include guard二选一，
   _wrapper_layout_asserts再逐字段断言两处一致，见.ai_changes/0.1/197二.6）。
   前置声明与结构体定义各用一道守卫，与class_type_def_guard_prefix的写法一致：
   本头文件先定义_FWD_守卫，其后生成代码里的前置声明被跳过。 */
#ifndef _VIOLA_FWD_T_viola$lang$exception$ValueError
#define _VIOLA_FWD_T_viola$lang$exception$ValueError
typedef struct viola$lang$exception$ValueError viola$lang$exception$ValueError;
#endif
#ifndef _VIOLA_CLASS_T_viola$lang$exception$ValueError
#define _VIOLA_CLASS_T_viola$lang$exception$ValueError
VIOLA_EXCEPTION_SUBCLASS_STRUCT(viola$lang$exception$ValueError);
#endif
#ifndef _VIOLA_FWD_T_viola$lang$exception$OSError
#define _VIOLA_FWD_T_viola$lang$exception$OSError
typedef struct viola$lang$exception$OSError viola$lang$exception$OSError;
#endif
#ifndef _VIOLA_CLASS_T_viola$lang$exception$OSError
#define _VIOLA_CLASS_T_viola$lang$exception$OSError
VIOLA_EXCEPTION_SUBCLASS_STRUCT(viola$lang$exception$OSError);
#endif
#ifndef _VIOLA_FWD_T_viola$lang$exception$FileNotFoundError
#define _VIOLA_FWD_T_viola$lang$exception$FileNotFoundError
typedef struct viola$lang$exception$FileNotFoundError viola$lang$exception$FileNotFoundError;
#endif
#ifndef _VIOLA_CLASS_T_viola$lang$exception$FileNotFoundError
#define _VIOLA_CLASS_T_viola$lang$exception$FileNotFoundError
VIOLA_EXCEPTION_SUBCLASS_STRUCT(viola$lang$exception$FileNotFoundError);
#endif
#ifndef _VIOLA_FWD_T_viola$lang$exception$FileExistsError
#define _VIOLA_FWD_T_viola$lang$exception$FileExistsError
typedef struct viola$lang$exception$FileExistsError viola$lang$exception$FileExistsError;
#endif
#ifndef _VIOLA_CLASS_T_viola$lang$exception$FileExistsError
#define _VIOLA_CLASS_T_viola$lang$exception$FileExistsError
VIOLA_EXCEPTION_SUBCLASS_STRUCT(viola$lang$exception$FileExistsError);
#endif
#ifndef _VIOLA_FWD_T_viola$lang$exception$PermissionError
#define _VIOLA_FWD_T_viola$lang$exception$PermissionError
typedef struct viola$lang$exception$PermissionError viola$lang$exception$PermissionError;
#endif
#ifndef _VIOLA_CLASS_T_viola$lang$exception$PermissionError
#define _VIOLA_CLASS_T_viola$lang$exception$PermissionError
VIOLA_EXCEPTION_SUBCLASS_STRUCT(viola$lang$exception$PermissionError);
#endif
#ifndef _VIOLA_FWD_T_viola$lang$exception$IsADirectoryError
#define _VIOLA_FWD_T_viola$lang$exception$IsADirectoryError
typedef struct viola$lang$exception$IsADirectoryError viola$lang$exception$IsADirectoryError;
#endif
#ifndef _VIOLA_CLASS_T_viola$lang$exception$IsADirectoryError
#define _VIOLA_CLASS_T_viola$lang$exception$IsADirectoryError
VIOLA_EXCEPTION_SUBCLASS_STRUCT(viola$lang$exception$IsADirectoryError);
#endif
#ifndef _VIOLA_FWD_T_viola$lang$exception$NotADirectoryError
#define _VIOLA_FWD_T_viola$lang$exception$NotADirectoryError
typedef struct viola$lang$exception$NotADirectoryError viola$lang$exception$NotADirectoryError;
#endif
#ifndef _VIOLA_CLASS_T_viola$lang$exception$NotADirectoryError
#define _VIOLA_CLASS_T_viola$lang$exception$NotADirectoryError
VIOLA_EXCEPTION_SUBCLASS_STRUCT(viola$lang$exception$NotADirectoryError);
#endif
#ifndef _VIOLA_FWD_T_viola$lang$exception$UnsupportedOperation
#define _VIOLA_FWD_T_viola$lang$exception$UnsupportedOperation
typedef struct viola$lang$exception$UnsupportedOperation viola$lang$exception$UnsupportedOperation;
#endif
#ifndef _VIOLA_CLASS_T_viola$lang$exception$UnsupportedOperation
#define _VIOLA_CLASS_T_viola$lang$exception$UnsupportedOperation
VIOLA_EXCEPTION_SUBCLASS_STRUCT(viola$lang$exception$UnsupportedOperation);
#endif
#ifndef _VIOLA_FWD_T_viola$lang$exception$LookupError
#define _VIOLA_FWD_T_viola$lang$exception$LookupError
typedef struct viola$lang$exception$LookupError viola$lang$exception$LookupError;
#endif
#ifndef _VIOLA_CLASS_T_viola$lang$exception$LookupError
#define _VIOLA_CLASS_T_viola$lang$exception$LookupError
VIOLA_EXCEPTION_SUBCLASS_STRUCT(viola$lang$exception$LookupError);
#endif
#ifndef _VIOLA_FWD_T_viola$lang$exception$IndexError
#define _VIOLA_FWD_T_viola$lang$exception$IndexError
typedef struct viola$lang$exception$IndexError viola$lang$exception$IndexError;
#endif
#ifndef _VIOLA_CLASS_T_viola$lang$exception$IndexError
#define _VIOLA_CLASS_T_viola$lang$exception$IndexError
VIOLA_EXCEPTION_SUBCLASS_STRUCT(viola$lang$exception$IndexError);
#endif
#ifndef _VIOLA_FWD_T_viola$lang$exception$UnicodeError
#define _VIOLA_FWD_T_viola$lang$exception$UnicodeError
typedef struct viola$lang$exception$UnicodeError viola$lang$exception$UnicodeError;
#endif
#ifndef _VIOLA_CLASS_T_viola$lang$exception$UnicodeError
#define _VIOLA_CLASS_T_viola$lang$exception$UnicodeError
VIOLA_EXCEPTION_SUBCLASS_STRUCT(viola$lang$exception$UnicodeError);
#endif
#ifndef _VIOLA_FWD_T_viola$lang$exception$UnicodeEncodeError
#define _VIOLA_FWD_T_viola$lang$exception$UnicodeEncodeError
typedef struct viola$lang$exception$UnicodeEncodeError viola$lang$exception$UnicodeEncodeError;
#endif
#ifndef _VIOLA_CLASS_T_viola$lang$exception$UnicodeEncodeError
#define _VIOLA_CLASS_T_viola$lang$exception$UnicodeEncodeError
VIOLA_EXCEPTION_SUBCLASS_STRUCT(viola$lang$exception$UnicodeEncodeError);
#endif
#ifndef _VIOLA_FWD_T_viola$lang$exception$UnicodeDecodeError
#define _VIOLA_FWD_T_viola$lang$exception$UnicodeDecodeError
typedef struct viola$lang$exception$UnicodeDecodeError viola$lang$exception$UnicodeDecodeError;
#endif
#ifndef _VIOLA_CLASS_T_viola$lang$exception$UnicodeDecodeError
#define _VIOLA_CLASS_T_viola$lang$exception$UnicodeDecodeError
VIOLA_EXCEPTION_SUBCLASS_STRUCT(viola$lang$exception$UnicodeDecodeError);
#endif
#ifndef _VIOLA_FWD_T_viola$lang$exception$TypeError
#define _VIOLA_FWD_T_viola$lang$exception$TypeError
typedef struct viola$lang$exception$TypeError viola$lang$exception$TypeError;
#endif
#ifndef _VIOLA_CLASS_T_viola$lang$exception$TypeError
#define _VIOLA_CLASS_T_viola$lang$exception$TypeError
VIOLA_EXCEPTION_SUBCLASS_STRUCT(viola$lang$exception$TypeError);
#endif

/* Listener的前置声明（本节的raise/nullReceiverError要用它；下面"函数（Function）"
   一节里同一guard的那份因此成为幂等的重复声明） */
#ifndef _VIOLA_FWD_T_viola$threads$Listener
#define _VIOLA_FWD_T_viola$threads$Listener
typedef struct viola$threads$Listener viola$threads$Listener;
#endif

/* 各异常子类的虚表、构造函数与析构函数（定义在lang/exception.c） */
extern viola$dynamic$ClassTypeInfo viola$lang$exception$ValueError$$vtable;
void viola$lang$exception$ValueError$__new__$_0(viola$lang$string *message,
                                                viola$lang$exception$ValueError **this,
                                                viola$threads$Listener *listener);
void viola$lang$exception$ValueError$__del__$_0(viola$lang$exception$ValueError *_this,
                                                viola$threads$Listener *listener);
extern viola$dynamic$ClassTypeInfo viola$lang$exception$OSError$$vtable;
void viola$lang$exception$OSError$__new__$_0(viola$lang$string *message,
                                             viola$lang$exception$OSError **this,
                                             viola$threads$Listener *listener);
void viola$lang$exception$OSError$__del__$_0(viola$lang$exception$OSError *_this,
                                             viola$threads$Listener *listener);
extern viola$dynamic$ClassTypeInfo viola$lang$exception$FileNotFoundError$$vtable;
void viola$lang$exception$FileNotFoundError$__new__$_0(viola$lang$string *message,
                                                       viola$lang$exception$FileNotFoundError **this,
                                                       viola$threads$Listener *listener);
void viola$lang$exception$FileNotFoundError$__del__$_0(viola$lang$exception$FileNotFoundError *_this,
                                                       viola$threads$Listener *listener);
extern viola$dynamic$ClassTypeInfo viola$lang$exception$FileExistsError$$vtable;
void viola$lang$exception$FileExistsError$__new__$_0(viola$lang$string *message,
                                                     viola$lang$exception$FileExistsError **this,
                                                     viola$threads$Listener *listener);
void viola$lang$exception$FileExistsError$__del__$_0(viola$lang$exception$FileExistsError *_this,
                                                     viola$threads$Listener *listener);
extern viola$dynamic$ClassTypeInfo viola$lang$exception$PermissionError$$vtable;
void viola$lang$exception$PermissionError$__new__$_0(viola$lang$string *message,
                                                     viola$lang$exception$PermissionError **this,
                                                     viola$threads$Listener *listener);
void viola$lang$exception$PermissionError$__del__$_0(viola$lang$exception$PermissionError *_this,
                                                     viola$threads$Listener *listener);
extern viola$dynamic$ClassTypeInfo viola$lang$exception$IsADirectoryError$$vtable;
void viola$lang$exception$IsADirectoryError$__new__$_0(viola$lang$string *message,
                                                       viola$lang$exception$IsADirectoryError **this,
                                                       viola$threads$Listener *listener);
void viola$lang$exception$IsADirectoryError$__del__$_0(viola$lang$exception$IsADirectoryError *_this,
                                                       viola$threads$Listener *listener);
extern viola$dynamic$ClassTypeInfo viola$lang$exception$NotADirectoryError$$vtable;
void viola$lang$exception$NotADirectoryError$__new__$_0(viola$lang$string *message,
                                                        viola$lang$exception$NotADirectoryError **this,
                                                        viola$threads$Listener *listener);
void viola$lang$exception$NotADirectoryError$__del__$_0(viola$lang$exception$NotADirectoryError *_this,
                                                        viola$threads$Listener *listener);
extern viola$dynamic$ClassTypeInfo viola$lang$exception$UnsupportedOperation$$vtable;
void viola$lang$exception$UnsupportedOperation$__new__$_0(viola$lang$string *message,
                                                          viola$lang$exception$UnsupportedOperation **this,
                                                          viola$threads$Listener *listener);
void viola$lang$exception$UnsupportedOperation$__del__$_0(viola$lang$exception$UnsupportedOperation *_this,
                                                          viola$threads$Listener *listener);
extern viola$dynamic$ClassTypeInfo viola$lang$exception$LookupError$$vtable;
void viola$lang$exception$LookupError$__new__$_0(viola$lang$string *message,
                                                 viola$lang$exception$LookupError **this,
                                                 viola$threads$Listener *listener);
void viola$lang$exception$LookupError$__del__$_0(viola$lang$exception$LookupError *_this,
                                                 viola$threads$Listener *listener);
extern viola$dynamic$ClassTypeInfo viola$lang$exception$IndexError$$vtable;
void viola$lang$exception$IndexError$__new__$_0(viola$lang$string *message,
                                                viola$lang$exception$IndexError **this,
                                                viola$threads$Listener *listener);
void viola$lang$exception$IndexError$__del__$_0(viola$lang$exception$IndexError *_this,
                                                viola$threads$Listener *listener);
extern viola$dynamic$ClassTypeInfo viola$lang$exception$TypeError$$vtable;
void viola$lang$exception$TypeError$__new__$_0(viola$lang$string *message,
                                               viola$lang$exception$TypeError **this,
                                               viola$threads$Listener *listener);
void viola$lang$exception$TypeError$__del__$_0(viola$lang$exception$TypeError *_this,
                                               viola$threads$Listener *listener);
/* UnicodeError族（见.ai_changes/0.1/269二.9的答复）：继承链对齐CPython 3.14——
   UnicodeError的$parent是ValueError、UnicodeEncodeError/UnicodeDecodeError的
   $parent是UnicodeError，故catch (ValueError e)接得住本族全部三个类，
   catch (UnicodeError e)接得住两个子类（匹配沿$parent链，见lang/exception.vla）。 */
extern viola$dynamic$ClassTypeInfo viola$lang$exception$UnicodeError$$vtable;
void viola$lang$exception$UnicodeError$__new__$_0(viola$lang$string *message,
                                                  viola$lang$exception$UnicodeError **this,
                                                  viola$threads$Listener *listener);
void viola$lang$exception$UnicodeError$__del__$_0(viola$lang$exception$UnicodeError *_this,
                                                  viola$threads$Listener *listener);
extern viola$dynamic$ClassTypeInfo viola$lang$exception$UnicodeEncodeError$$vtable;
void viola$lang$exception$UnicodeEncodeError$__new__$_0(viola$lang$string *message,
                                                        viola$lang$exception$UnicodeEncodeError **this,
                                                        viola$threads$Listener *listener);
void viola$lang$exception$UnicodeEncodeError$__del__$_0(viola$lang$exception$UnicodeEncodeError *_this,
                                                        viola$threads$Listener *listener);
extern viola$dynamic$ClassTypeInfo viola$lang$exception$UnicodeDecodeError$$vtable;
void viola$lang$exception$UnicodeDecodeError$__new__$_0(viola$lang$string *message,
                                                        viola$lang$exception$UnicodeDecodeError **this,
                                                        viola$threads$Listener *listener);
void viola$lang$exception$UnicodeDecodeError$__del__$_0(viola$lang$exception$UnicodeDecodeError *_this,
                                                        viola$threads$Listener *listener);

/* 运行库上报点按类别选择要抛出的异常类（见.ai_changes/0.1/227二.1）：
   与viola/lang/exception.vla里各异常类的对应关系见lang/exception.c的
   viola$lang$exception$kindVtables。基础库原先一律抛Exception基类
   （CPython对这些失败抛ValueError/OSError家族），移植代码里的
   `catch (ValueError)`/`catch (OSError)`因而接不到；引入本族后可以精确捕获，
   `catch (Exception)`照旧捕获全部。 */
typedef enum {
    VIOLA$EXC_EXCEPTION = 0,           /* viola.lang.exception.Exception（基类） */
    VIOLA$EXC_VALUE_ERROR,             /* ValueError：实参的值不合法 */
    VIOLA$EXC_OS_ERROR,                /* OSError：系统调用失败（未能更精确归类） */
    VIOLA$EXC_FILE_NOT_FOUND_ERROR,    /* ENOENT */
    VIOLA$EXC_FILE_EXISTS_ERROR,       /* EEXIST */
    VIOLA$EXC_PERMISSION_ERROR,        /* EACCES / EPERM */
    VIOLA$EXC_IS_A_DIRECTORY_ERROR,    /* EISDIR */
    VIOLA$EXC_NOT_A_DIRECTORY_ERROR,   /* ENOTDIR */
    VIOLA$EXC_UNSUPPORTED_OPERATION,   /* 句柄方向/模式不支持该操作（CPython的
                                          io.UnsupportedOperation，属OSError家族） */
    VIOLA$EXC_INDEX_ERROR,             /* 下标越界（CPython的IndexError） */
    VIOLA$EXC_LOOKUP_ERROR,            /* 查找失败（CPython的LookupError，IndexError的
                                          父类，见.ai_changes/0.1/228二.1） */
    VIOLA$EXC_TYPE_ERROR,              /* 类型错误（CPython的TypeError：函数值调用的
                                          实参类型不符/关键字名不在形参表，
                                          见.ai_changes/0.1/228二.1） */
    VIOLA$EXC_UNICODE_ERROR,           /* Unicode错误（CPython的UnicodeError，见开发
                                          疑问记录269二.9）：ValueError的子类，
                                          UnicodeEncodeError/UnicodeDecodeError的父类 */
    VIOLA$EXC_UNICODE_ENCODE_ERROR,    /* 编码失败（CPython的UnicodeEncodeError） */
    VIOLA$EXC_UNICODE_DECODE_ERROR,    /* 解码失败（CPython的UnicodeDecodeError） */
    VIOLA$EXC_KIND_COUNT               /* 类别总数（不是可用的类别，仅供边界检查） */
} viola$lang$exception$Kind;

/* 按errno选择OSError家族的类别：EEXIST→FileExistsError、ENOENT→
   FileNotFoundError、EACCES/EPERM→PermissionError、EISDIR→IsADirectoryError、
   ENOTDIR→NotADirectoryError，其余→OSError。实参是**标准errno**（平台相关错误码
   由调用方先用errnoFromWindowsError一类换算，见os.c）。 */
viola$lang$exception$Kind viola$lang$exception$kindForErrno(int errorNumber);
/* 按类别构造异常并上报到listener（message为UTF-8字节序列，fromCharString解码）。
   上报走统一入口viola$lang$exception$raise（后抛优先 + 上下文链）。 */
void viola$lang$exception$raiseKind(viola$threads$Listener *listener,
                                    viola$lang$exception$Kind kind, const char *message);

extern viola$dynamic$ClassTypeInfo viola$lang$exception$Exception$$vtable;
/* 把与正在传播的异常同时出现的异常挂到其被抑制异常链上（见.ai_changes/0.1/196） */
void viola$lang$exception$suppress(viola$lang$exception$Exception *primary,
                                   viola$lang$exception$Exception *extra);
/* 释放被抑制的异常链（见.ai_changes/0.1/229五.7与247五·1）：链上的每个异常由
   suppress/raiseWithContext/raise计过一次数，这里逐个递减、归零则递归析构，并把
   链字段清空（重复调用为空操作）。**编译器生成的异常子类析构**必须在free对象之前
   调用它——运行库自己的析构（exceptionDelete）已经做了这件事，而编译器生成的析构
   原先只释放message就直接free，挂在用户异常子类上的上下文因而连同其message
   一起泄漏（WSL+LSan实测每次72B）。
   listener传给链上每个异常的析构：异常基类的析构入口（exceptionDelete）靠它
   转交**实际类型**的$del（用户异常子类的__del__体与成员释放）。改前这里固定传
   NULL，而NULL路径按"内部调用"跳过转发，于是链上用户子类的成员与用户__del__
   整体不执行（48B/轮的线性泄漏，见.ai_changes/0.1/247五·1）。listener为NULL时自
   .ai_changes/0.1/52二.9起**临时创建一个堆监听器**完成链释放（249二.5起其
   senderThreadId取`viola$threads$currentThreadId()`的实际执行线程号，见
   .ai_changes/0.1/249二.5：工作线程上的链释放不能让A栈操作落到主线程），
   析构体抛出的异常在临时监听器上按"未捕获但忽略"逐个释放（有64轮上限），随后
   discardListener(tmp)注销并free——故NULL调用点同样执行实际类型析构，且不打印
   诊断。链为空（无上下文/被抑制异常）时先摘链直接返回，不创建临时监听器——这是
   绝大多数普通异常释放的路径，固定开销不因此增加。 */
void viola$lang$exception$releaseSuppressedChain(viola$lang$exception$Exception *_this,
                                                 viola$threads$Listener *listener);
/* 运行期上报的统一入口（见.ai_changes/0.1/215二.3/二.10）：把exc装为listener上的主异常，
   先前正在传播的那条（连同它自己的链）作为**上下文**挂到新的这条上（与CPython
   "处理中抛出新异常时新异常传播、旧异常进__context__"同一形状）。
   所有权：exc转入本函数（调用方不再持有），旧异常由新异常链持有。 */
void viola$lang$exception$raise(viola$threads$Listener *listener,
                                viola$lang$exception$Exception *exc);
/* 带**借来的**上下文的同款上报（见.ai_changes/0.1/229一.34）：catch体内抛出的新异常
   把"正在处理的异常"（catch变量，实参context）挂成上下文链，与CPython
   "处理中抛出新异常时__context__是被处理的那条"同一形状。
   与raise的区别只在context的所有权：context由调用方（catch变量）继续持有，
   本函数需要挂链时自行retain一次（链持有，随主异常一同释放），故调用方**不要**
   为它增减计数；context为NULL、与exc同一对象、或已在exc的链上时仅装填主异常。
   所有权：exc转入本函数（调用方不再持有），与raise一致。 */
void viola$lang$exception$raiseWithContext(viola$threads$Listener *listener,
                                           viola$lang$exception$Exception *exc,
                                           viola$lang$exception$Exception *context);

/* 异常类构造函数指针：签名与编译器为"以message为唯一实参的异常类"生成的__new__
   一致（见.ai_changes/0.1/215二.9——运行期检查抛出的是语言层的
   viola.lang.exception.RuntimeException，其构造函数由编译器生成，故由生成的调用点
   把它的地址交给运行库，运行库不直接引用生成的符号）。 */
typedef void (*viola$lang$exception$ExceptionCtor)(viola$lang$string *message,
                                                   viola$lang$exception$Exception **this,
                                                   viola$threads$Listener *listener);

/* ================= 函数（Function） ================= */
/* 同步/异步函数指针的不透明类型（具体调用时按函数签名转换）。
   注：计划文档中的viola$lang$function$S$ / viola$lang$function$A$名称
   与按签名生成的函数指针typedef族（S$<args>$$R$<rets>）冲突，
   故采用AsyncPtr / SyncPtr命名（见.ai_changes/0.1/）。 */
typedef void (*viola$lang$function$SyncPtr)(void);
typedef void (*viola$lang$function$AsyncPtr)(void);

/* 字符串数组类型（viola$lang$string$$array，供Function.argNames使用；
   带include guard，与string.h中的定义互斥） */
#ifndef _VIOLA_ARRAY_T_viola$lang$string$$array
#define _VIOLA_ARRAY_T_viola$lang$string$$array
typedef struct viola$lang$string$$array {
    viola$lang$atomic_uint32 $refCount;
    viola$lang$ptr $parent;
    /* 指向viola$lang$string$$array$$tag（定义见runtime.c，声明在本文件"类型
       信息"一节） */
    viola$lang$ptr $$vtable;
    viola$lang$string **data;
    viola$lang$uint64 size;
} viola$lang$string$$array;
#endif

#ifndef _VIOLA_ARRAY_T_viola$lang$ptr$$array
#define _VIOLA_ARRAY_T_viola$lang$ptr$$array
typedef struct viola$lang$ptr$$array {
    viola$lang$atomic_uint32 $refCount;
    viola$lang$ptr $parent;
    viola$lang$ptr $$vtable;
    viola$lang$ptr *data;
    viola$lang$uint64 size;
} viola$lang$ptr$$array;
#endif

/* 函数值结构体（原Closure，0.1起更名为Function并扩展）。
   所有函数（无论静态还是动态）作为值使用时均封装为本结构体；
   调用静态函数时仍然直接传递函数指针。 */
#ifndef _VIOLA_FWD_T_viola$threads$Listener
#define _VIOLA_FWD_T_viola$threads$Listener
typedef struct viola$threads$Listener viola$threads$Listener;
#endif
#ifndef _VIOLA_FWD_T_viola$lang$function$Function
#define _VIOLA_FWD_T_viola$lang$function$Function
typedef struct viola$lang$function$Function viola$lang$function$Function;
#endif
#ifndef _VIOLA_CLASS_T_viola$lang$function$Function
#define _VIOLA_CLASS_T_viola$lang$function$Function
struct viola$lang$function$Function {
    viola$lang$atomic_uint32 $refCount;
    viola$lang$ptr $parent;
    /* 函数值本身也是对象：$$vtable指向其**函数类型**的类型信息
       （FunctionTypeInfo，如viola$lang$function$S$...$$tag，见.ai_changes/0.1/216） */
    viola$lang$ptr $$vtable;
    viola$lang$function$AsyncPtr *asyncPtr;
    viola$lang$function$SyncPtr *syncPtr;
    /* 捕获的环境（元组类型）。以$开头，避免被用户代码意外修改 */
    void *$capture;
    viola$lang$string$$array *argNames;
    /* 形参类型表（与argNames平行、等长）：元素为形参类型的类型信息（TypeInfo，
       见"类型信息（TypeInfo）与类型标签"），元素为NULL表示该位置的类型无法在
       运行期表示（如泛型参数，不检查）。整表为NULL表示类型未知（静态函数封装
       为函数值时如此）。函数值调用点据此对实参做动态类型检查
       （见.ai_changes/0.1/197一.3、199二.2）。 */
    viola$lang$ptr$$array *argTypes;
    /* 捕获环境的释放入口：由编译器为每个闭包生成（释放$capture中的对象成员
       并free捕获结构体自身，见.ai_changes/0.1/195）；静态函数封装为Function值时
       $capture为NULL、本指针也为NULL。形参写成void *，以免依赖Listener类型
       在本头文件中的声明顺序 */
    void (*$captureDel)(void *, void *);
    /* 调用本函数值是否**可能触及wrapper/unsafe类的对象**（见.ai_changes/0.1/245
       二.9的补充）。在**绑定/创建处**填好：
         - 绑定的接收者静态类型是wrapper/unsafe类（含编译器内置的wrapper类型，
           见is_source_wrapper）时恒为真；
         - 静态类型是接口或带虚表的类时按运行期动态类型判定——填
           viola$lang$isUnsafeManagedObject(接收者)的值；
         - 具名函数、闭包与未绑定/静态方法值恒为假。
       异步调用点（见CallOp._uses_managed_enqueue）读本标志决定是否在调用方
       线程就地执行：形如`auto bv = w.bump; async uint32 n = loopF(bv, N);`的
       调用，被调方是具名函数、函数值只在别的函数体里被同步调用——调用点看不到
       任何wrapper对象，只有这个跟随值走的标志能认出"这次调用会碰到wrapper类
       对象"（此前该形状的4任务×2000递增丢失更新，见探针p03_lostupdate）。
       放在结构体末尾：本结构体无位置初始化器，末尾仍是最不影响既有代码的位置。 */
    viola$lang$bool $managed;
};
#endif

/* 函数值（Function结构体）的析构：释放捕获环境、形参名数组与结构体自身。
   编译器生成的释放代码在引用计数归零后调用本函数（见.ai_changes/0.1/195：
   此前函数值从不释放，捕获结构体与其捕获的对象成员都随之泄漏）。 */
void viola$lang$function$__del__(viola$lang$function$Function *_this, viola$threads$Listener *listener);

/* 函数值是否可能触及wrapper/unsafe类的对象（读Function.$managed，见其说明）。
   异步调用点的运行期串行化判定用它；NULL返回假（空函数值由调用点的非空检查
   单独上报，见_null_function_value_check）。

   static inline：与viola$lang$isUnsafeManagedObject同一理由与手法（见该函数的
   说明与.ai_changes/0.1/246二.7）——本函数只读一个字段，生成的调用点却每个候选
   实参/被调函数值问一次。 */
static inline viola$lang$bool viola$lang$function$isManaged(viola$lang$function$Function *function) {
    if (function == NULL) {
        return 0;
    }
    return function->$managed;
}

/* ================= 元组 ================= */
/* 具体的元组结构体由编译器按元素类型生成（成员为$0、$1等，析构函数按元素类型
   单态化，见.ai_changes/0.1/192）；此处定义所有元组共有的前缀，顺序为
   $refCount、$parent、$$vtable、size、$del。
   $del指向该元组具体类型的析构函数（元素类型为对象时需逐个释放成员，故析构
   必须按类型单态化），由编译器在元组的分配处写入。释放元组的代码一律调用
   固定名字的viola$collections$Tuple$__del__转发：这样释放代码的文本不含元素
   类型名，可以在泛型函数体（彼时类型仍是占位符，如Tuple$U）中提前渲染而不会
   引用到不存在的符号（泛型体的释放代码在语句加入块时渲染、实例化后复用）。
   $$vtable（偏移16）由编译器在分配处写入，指向该元组类型全局唯一的
   TupleTypeInfo常量（见.ai_changes/0.1/216）。 */
typedef struct viola$collections$Tuple {
    viola$lang$atomic_uint32 $refCount;
    viola$lang$ptr $parent;
    viola$lang$ptr $$vtable;
    viola$lang$uint64 size;
    void (*$del)(void *_this, viola$threads$Listener *listener);
} viola$collections$Tuple;
void viola$collections$Tuple$__del__(void *_this, viola$threads$Listener *listener);

/* object类型的析构。编译器为object注册了__del__（见symbol.py的Object.add_method），
   静态类型为object的值被释放时会调用它（如object[]的元素、object类型的变量）。
   object只递减计数并在归零时回收结构体，不做类型分派；
   实际类型为派生类的对象在此按静态类型（object）释放，派生类成员不会随之释放
   （与"按变量的静态类型调用析构"的既有约定一致，见.ai_changes/0.1/190）。 */
void viola$lang$object$__del__$_0(viola$lang$object *_this, viola$threads$Listener *listener);

/* ================= 文件 ================= */
/* wrapper类的结构体定义由编译器按.vla中的wrapper class声明生成；此处给出
   正式定义，供运行库与生成代码共用（见.ai_changes/0.1/113）。编译器生成的同名
   定义带相同的include guard，二者不会冲突（本文件先行包含时以本定义为准）。
   修改viola.io/viola.os的wrapper类声明时，必须同步修改此处，否则两侧按
   不同的字段偏移读写。 */
#ifndef _VIOLA_FWD_T_viola$io$file
#define _VIOLA_FWD_T_viola$io$file
typedef struct viola$io$file viola$io$file;
#endif
#ifndef _VIOLA_CLASS_T_viola$io$file
#define _VIOLA_CLASS_T_viola$io$file
struct viola$io$file {
    viola$lang$atomic_uint32 $refCount;
    viola$lang$ptr $parent;
    /* 运行期类型信息（偏移16，见runtime.h"对象基类"与.ai_changes/0.1/216）。
       本类的结构体由C侧定义与创建（见io/file.c），没有可供引用的类型信息常量
       ——指向它的引用会引入"运行库引用编译器生成的符号"这一依赖，而生成该符号
       的模块并非每个工程都编译（见viola/os.vla.c），故此处恒为NULL：
       NULL表示"实际类型不可在运行期表示"，对它的动态转换判为不符并抛出
       可捕获的异常，而不是按垃圾指针解引用 */
    viola$lang$ptr $$vtable;
    void *fp;
    /* 是否为popen创建的文件（关闭时使用pclose而非fclose） */
    viola$lang$int32 isPopen;
    /* 打开模式解析出的访问方向与主模式字符（见.ai_changes/0.1/207五.3）：
       只写句柄上read、只读句柄上write要上报可捕获异常（CPython的
       io.UnsupportedOperation口径），报错文本要给出主模式字符'r'/'w'/'a'/'x'。
       由viola$io$file$open按解析结果设置；os.fdopen/os.popen包装出的file由os.c
       按实际打开方向设置。字段追加在末尾：编译器生成的代码对本结构体只有前置
       声明（正式定义取自本文件），追加字段不影响既有字段的偏移。 */
    viola$lang$int32 readable;
    viola$lang$int32 writable;
    viola$lang$int32 modeChar;
    /* 文本读写的编码（viola/io/encoding.h的VIOLA_ENCODING_*；默认UTF-8）。
       viola$io$file$open在打开时按encoding参数解析写入；os.fdopen/os.popen
       包装出的file固定为UTF-8（见os.c的构造点）。readBytes/writeBytes不经
       转换，仍按原始字节读写。 */
    viola$lang$uint32 encoding;
    /* 增量解码暂存：上一次限长读取（read/readline的字节数参数）在字符中途
       截断的末尾字节数（0..8）。pendingBytes按低字节在前打包。下一次字符串
       读取先与这些字节拼接，字符跨边界时不会被拆成两个码元；seek会清空
       （见file.c的handleSeek）。readBytes不暂存（见handleReadBytes）。 */
    viola$lang$uint32 pendingLength;
    viola$lang$uint64 pendingBytes;
};
#endif

/* viola.os的wrapper类（字段与viola/os.vla中的声明一致） */
#ifndef _VIOLA_FWD_T_viola$os$Stat
#define _VIOLA_FWD_T_viola$os$Stat
typedef struct viola$os$Stat viola$os$Stat;
#endif
#ifndef _VIOLA_CLASS_T_viola$os$Stat
#define _VIOLA_CLASS_T_viola$os$Stat
struct viola$os$Stat {
    viola$lang$atomic_uint32 $refCount;
    viola$lang$ptr $parent;
    viola$lang$ptr $$vtable;
    viola$lang$uint32 st_mode;
    viola$lang$uint64 st_ino;
    viola$lang$uint64 st_dev;
    viola$lang$uint64 st_nlink;
    viola$lang$uint32 st_uid;
    viola$lang$uint32 st_gid;
    viola$lang$uint64 st_size;
    viola$lang$uint64 st_atime;
    viola$lang$uint64 st_mtime;
    viola$lang$uint64 st_ctime;
};
#endif
#ifndef _VIOLA_FWD_T_viola$os$StatVFS
#define _VIOLA_FWD_T_viola$os$StatVFS
typedef struct viola$os$StatVFS viola$os$StatVFS;
#endif
#ifndef _VIOLA_CLASS_T_viola$os$StatVFS
#define _VIOLA_CLASS_T_viola$os$StatVFS
struct viola$os$StatVFS {
    viola$lang$atomic_uint32 $refCount;
    viola$lang$ptr $parent;
    viola$lang$ptr $$vtable;
    viola$lang$uint64 f_bsize;
    viola$lang$uint64 f_frsize;
    viola$lang$uint64 f_blocks;
    viola$lang$uint64 f_bfree;
    viola$lang$uint64 f_bavail;
    viola$lang$uint64 f_files;
    viola$lang$uint64 f_ffree;
    viola$lang$uint64 f_favail;
    viola$lang$uint64 f_flag;
    viola$lang$uint64 f_namemax;
};
#endif

/* 本头文件内的数组类型（布局与编译器生成的数组结构体一致）。
   使用与编译器相同的include guard，避免与模块头文件中的typedef冲突 */
#ifndef _VIOLA_ARRAY_T_viola$lang$uint8$$array
#define _VIOLA_ARRAY_T_viola$lang$uint8$$array
typedef struct viola$lang$uint8$$array {
    viola$lang$atomic_uint32 $refCount;
    viola$lang$ptr $parent;
    viola$lang$ptr $$vtable;
    viola$lang$uint8 *data;
    viola$lang$uint64 size;
} viola$lang$uint8$$array;
#endif

/* ================= viola.io：标准输入输出与文件 ================= */
/* open()的默认参数全局变量（定义于viola/io/file.c） */
extern viola$lang$string *viola$io$file$open$$default$mode;
extern viola$lang$string *viola$io$file$open$$default$encoding;
/* read()/readBytes()/readWithCount()的length默认参数（-1＝全读，定义于
   viola/io/file.c；见.ai_changes/0.1/213二.4与214二.7） */
extern viola$lang$int64 viola$io$file$read$$default$length;
extern viola$lang$int64 viola$io$file$readBytes$$default$length;
extern viola$lang$int64 viola$io$file$readWithCount$$default$length;
/* print()/perror()的默认参数（content = ""，定义于viola/io/print.c） */
extern viola$lang$string *viola$io$print$print$$default$text;
extern viola$lang$string *viola$io$print$perror$$default$text;
void viola$io$print$print(viola$lang$string *content, viola$threads$Listener *listener);
void viola$io$print$perror(viola$lang$string *content, viola$threads$Listener *listener);
void viola$io$print$input(viola$lang$string **result, viola$threads$Listener *listener);
/* 把stdin/stdout/stderr切到二进制模式（Windows；POSIX上是空操作，见开发疑问
   记录206一）：Windows的C运行库默认以文本模式打开标准流，写出的'\n'会变成
   "\r\n"。本语言的I/O要求与POSIX一致，故在第一次I/O之前调用它；函数幂等，
   重复调用无害。实现于viola/io/print.c，那里的print/input与os.c的描述符读写
   都调用它；本运行库内部直接向stderr写诊断的地方（runtime.c的OOM诊断、
   threads.c的两条诊断）同样要在写之前调用，否则Windows下这些诊断的行尾会
   多出一个'\r'（见.ai_changes/0.1/206）。 */
void viola$io$print$ensureBinaryStdio(void);
void viola$io$file$open(viola$lang$string *path, viola$lang$string *mode,
                   viola$lang$string *encoding, viola$io$file **f,
                   viola$threads$Listener *listener);
/* read/readBytes的长度参数按字节计，负值＝读到EOF（见io.vla与.ai_changes/0.1/213二.4） */
void viola$io$file$read(viola$io$file *file, viola$lang$int64 length,
                   viola$lang$string **result, viola$threads$Listener *listener);
void viola$io$file$readBytes(viola$io$file *file, viola$lang$int64 length,
                        viola$lang$uint8$$array **result,
                        viola$threads$Listener *listener);
/* readWithCount：与read同口径，多一个"本次读走的**字节数**"返回槽count
   （见io.vla与.ai_changes/0.1/214二.7；读失败时count给出已读到的部分） */
void viola$io$file$readWithCount(viola$io$file *file, viola$lang$int64 length,
                            viola$lang$string **result, viola$lang$int64 *count,
                            viola$threads$Listener *listener);
void viola$io$file$write(viola$io$file *file, viola$lang$string *content,
                    viola$threads$Listener *listener);
void viola$io$file$writeBytes(viola$io$file *file, viola$lang$uint8$$array *content,
                         viola$threads$Listener *listener);
void viola$io$file$__del__$_0(viola$io$file *_this, viola$threads$Listener *listener);
void viola$io$file$__new__$_0(viola$lang$string *path, viola$lang$string *mode,
                              viola$lang$string *encoding, viola$io$file **this,
                              viola$threads$Listener *listener);
/* 注册文件请求处理器（由全局资源管理器初始化时调用，实现于viola/io/file.c） */
void viola$io$registerFileHandlers(void);

/* ================= viola.os ================= */
/* 注册操作系统请求处理器（由全局资源管理器初始化时调用，实现于viola/os.c） */
void viola$os$registerOsHandlers(void);
/* 注册路径查询请求处理器（由全局资源管理器初始化时调用，实现于viola/os/path.c） */
void viola$os$path$registerPathHandlers(void);

/* ================= viola.lang ================= */
/* viola.lang.del内置实现（自.ai_changes/0.1/216起源码中不可达：del(super)已移除、
   解析器只接受该形式，故本函数现为保留的空操作） */
void viola$lang$del(viola$lang$object *_this, viola$threads$Listener *listener);

/* ================= viola.lang.exception ================= */
void viola$lang$exception$Exception$__new__$_0(viola$lang$string *message,
                                               viola$lang$exception$Exception **this,
                                               viola$threads$Listener *listener);
/* 父类构造初始化（super = Exception(...)）：在子类已分配的对象上设置message，
   不重新分配对象、不覆盖子类vtable（见.ai_changes/0.1/107） */
void viola$lang$exception$Exception$__new__super$_0(viola$lang$string *message,
                                                    viola$lang$exception$Exception *this,
                                                    viola$threads$Listener *listener);
void viola$lang$exception$Exception$what$_0(viola$lang$exception$Exception *_this,
                                            viola$lang$string **result,
                                            viola$threads$Listener *listener);
void viola$lang$exception$Exception$__del__$_0(viola$lang$exception$Exception *_this,
                                               viola$threads$Listener *listener);
/* 数组/字符串下标越界：构造IndexError异常并写入listener->exception。index为
   用户书写的原始（有符号）下标，报错文本给出该值（见.ai_changes/0.1/206一.4(b)）：
   原先报归一化后的无符号值（a[-6]在长度为5的数组上报出18446744073709551615）。
   供生成的数组__getitem__/__setitem__与字符串__getitem__($_0)在越界时调用。
   实现于viola/lang/string.c。 */
void viola$lang$exception$indexErrorSigned(viola$lang$int64 index, viola$lang$uint64 size,
                                           viola$threads$Listener *listener);
/* 数组切片范围非法（归一化后start > stop，仅限步长为1的拼接赋值）：构造异常并写入
   listener->exception。报错文本给出用户书写的原始（有符号）起止值与归一化后的值
   （见.ai_changes/0.1/206一.4(b)与208二.4）：
     - 书写值与归一化值不同时双写（"start -1→4 > end -3→2"，长度5的a[-1:-3]）；
     - 相同时只写书写值（"start 3 > end 1"），与改动前的文本一致。
   供生成的切片赋值（__setitem__$_1）上报；该上报**无条件执行**，不受
   VIOLA_ARRAY_BOUNDS_CHECK控制（见.ai_changes/0.1/209）。实现于viola/lang/string.c。 */
void viola$lang$exception$sliceErrorSigned(viola$lang$int64 start, viola$lang$int64 end,
                                           viola$lang$int64 normalizedStart,
                                           viola$lang$int64 normalizedEnd,
                                           viola$threads$Listener *listener);
/* 数组切片步长为0：构造异常并写入listener->exception，供生成的切片访问
   （__getitem__$_1）上报——步长为0时元素个数计算会除以0，取值为0与变量时
   均可达（见.ai_changes/0.1/135） */
void viola$lang$exception$sliceStepError(viola$lang$uint64 step,
                                         viola$threads$Listener *listener);
/* 切片步长为负的上报函数（viola$lang$exception$sliceNegativeStepError）曾用于
   "负步长不受支持"的口径，已在.ai_changes/0.1/208按CPython语义实现负步长后删除
   （见本文件struct viola$lang$slice的hasStart注释）。 */
/* 扩展切片赋值（步长不为1）给出的新数组长度与目标下标个数不符：构造异常并写入
   listener->exception，供生成的数组切片赋值（__setitem__$_1）上报。步长不为1时
   赋值按"逐位置替换"进行（与CPython的扩展切片赋值同口径），要求个数严格相等；
   原先该路径完全忽略步长、按步长1的拼接处理，静默给出错值（a[0:4:2] = [7,8]等价
   于a[0:4] = [7,8]，见.ai_changes/0.1/207五.11）。实现于viola/lang/string.c。 */
void viola$lang$exception$sliceAssignSizeError(viola$lang$uint64 expected,
                                               viola$lang$uint64 actual,
                                               viola$threads$Listener *listener);
/* 函数值调用给出的关键字名不在被调函数的形参表中：构造异常并写入
   listener->exception，供生成的函数值调用上报。形参名只在运行期由
   Function结构体的argNames给出，故这一校验只能在运行期进行；原先该情形是
   静默空操作（见.ai_changes/0.1/197一.3）。 */
void viola$lang$exception$keywordNameError(const char *functionName, const char *name,
                                           viola$threads$Listener *listener);
/* 函数值调用给出的实参类型与形参类型不符：构造异常并写入listener->exception，
   供生成的函数值调用上报（只覆盖关键字实参，见.ai_changes/0.1/229二.1）。
   functionName为被调表达式的源码写法（函数值的C结构体不带名字，拿不到时为NULL）；
   argumentName为关键字名（槽位条件要求它等于被匹配到的形参名）。 */
void viola$lang$exception$argumentTypeError(const char *functionName, const char *argumentName,
                                            const void *actual_tag, const void *formal_tag,
                                            viola$threads$Listener *listener);
/* 对空对象调用方法：构造异常并写入listener->exception，供生成的调用点在取
   接收者虚表/把接收者作为_this传递之前上报（见.ai_changes/0.1/214二.5）。
   改前该情形按NULL解引用崩溃（0xC0000005、不可捕获）。type_name为接收者的
   静态类型、method_name为方法名，两者都由调用点作为C字符串给出；ctor为该异常类
   的构造函数（见上面的viola$lang$exception$ExceptionCtor与.ai_changes/0.1/215二.9：
   调用点给出viola.lang.exception.RuntimeException的构造函数，抛出的异常因而与
   转换失败同族；取不到该类时为NULL，退回Exception基类）。
   file/line为调用点的源位置（见.ai_changes/0.1/216二.6），由**生成的调用点**以编译期
   常量给出（file为静态C字符串字面量、line为行号），本函数把两者写进构造出的异常，
   使运行期检查抛出的异常与throw一样在what()里带位置；file为NULL时只写line。
   实现于viola/lang/exception.c。 */
void viola$lang$exception$nullReceiverError(viola$lang$exception$ExceptionCtor ctor,
                                            const char *type_name, const char *method_name,
                                            const char *file, viola$lang$uint32 line,
                                            viola$threads$Listener *listener);

/* ================= 整数除法/取模的零除检查（见.ai_changes/0.1/226二.2） ============= */
/* 整数除零的上报入口（实现于viola/lang/exception.c）：构造
   viola.lang.exception.ZeroDivisionError（ctor为该类的构造函数，见上面的
   viola$lang$exception$ExceptionCtor；取不到该类时为NULL，退回Exception基类）
   并上报到listener，报文为"division by zero"（与CPython 3.14.7一致）。
   file/line为调用点的源位置（与nullReceiverError同一口径：file为静态C字符串
   字面量、NULL表示不写位置，line为行号），运行库把它们写进构造出的异常。
   **生成代码不直接调用本函数**：整数`/`、`%`一律走下面的intDiv与intMod助手。 */
void viola$lang$exception$zeroDivisionError(viola$lang$exception$ExceptionCtor ctor,
                                            const char *file, viola$lang$uint32 line,
                                            viola$threads$Listener *listener);

/* ============ 浮点->整型转换的运行期检查（见.ai_changes/0.1/232三） ============ */
/* 开关：默认开启。开启时浮点值转整型（含隐式转换）在NaN/无穷/越界时上报
   可捕获异常；以-DVIOLA_FLOAT_INT_CONVERT_CHECK=0编译可关闭，关闭后转换
   退化为纯C转换（零开销，但NaN/越界时是C的UB——仅在确认取值安全且对性能
   敏感的场景使用）。与VIOLA_ARRAY_BOUNDS_CHECK同一形状。 */
#ifndef VIOLA_FLOAT_INT_CONVERT_CHECK
#define VIOLA_FLOAT_INT_CONVERT_CHECK 1
#endif

/* 浮点->整型转换失败的上报入口（实现于viola/lang/exception.c）：构造由
   ctor指定的异常类（NaN时给ValueError的构造函数、无穷/越界时给OverflowError
   的构造函数，见runtime.h的ExceptionCtor；取不到该类时为NULL，退回Exception
   基类）并上报到listener，报文由调用方拼好（message）。
   file/line为调用点的源位置（与zeroDivisionError同一口径），运行库把它们写进
   构造出的异常，故异常在what()末尾带"\n\tat <文件> line <行>"。
   **生成代码不直接调用本函数**：浮点->整型一律走下面的floatToInt*助手。 */
void viola$lang$exception$floatToIntError(viola$lang$exception$ExceptionCtor ctor,
                                          const char *message, const char *file,
                                          viola$lang$uint32 line,
                                          viola$threads$Listener *listener);

/* 空值解引用上报入口（见.ai_changes/0.1/237五·D2/D3a/D3b/D4，实现于
   viola/lang/exception.c）：构造由ctor指定的异常类（调用点给RuntimeException或
   IndexError的构造函数，取不到该类时为NULL、退回Exception基类）并上报到
   listener。报文由调用点整句给出（与nullReceiverError在运行库运行时拼装不同：
   元组成员读取、空对象字段读取、空对象更新式、空函数值调用四种形状的报文各不
   相同，见expression.py各自的构造处）。file/line为调用点的源位置（与
   nullReceiverError同一口径，见.ai_changes/0.1/216二.6），故异常在what()末尾带
   "\n\tat <文件> line <行>"。生成代码以表达式（三元）/守卫（if-else）形式在
   各解引用点内联调用本入口；语句级异常同步按本名字识别（见
   symbol.non_call_report_sync_text）。 */
void viola$lang$exception$nullValueError(viola$lang$exception$ExceptionCtor ctor,
                                         const char *message, const char *file,
                                         viola$lang$uint32 line,
                                         viola$threads$Listener *listener);

/* 运行库侧的零值（null）上报入口（见.ai_changes/0.1/238二.3）：报文由调用点给出，
   异常类型固定为viola.lang.exception.RuntimeException（与编译器侧nullValueError
   族同一"运行期检查"异常族）。与nullValueError的区别是没有ctor形参（调用点是
   运行库/生成的数组方法，见lang/exception.c的说明——RuntimeException总被隐式
   导入，直接引用其虚表）且不带源位置（$line为0、what()不追加位置行）。
   调用点：lang/string.c的字符串切片下标、symbol.py生成的数组切片方法
   （_array_slice_bounds_text）。上报后调用方归一到空切片继续算出确定值。 */
void viola$lang$exception$nullValueReport(viola$threads$Listener *listener,
                                          const char *message);

/* 浮点->整型的运行期助手（见.ai_changes/0.1/232三）。生成的C形如
       viola$lang$floatToInt32((<值>), <ValueError的构造函数>,
                               <OverflowError的构造函数>, "<源文件>", 行号, listener)
   语义与CPython的float->int转换一致（文案逐字一致）：
     - NaN：上报ValueError("cannot convert float NaN to integer")并返回0；
     - ±无穷：上报OverflowError("cannot convert float infinity to integer")并返回0；
     - 越界：上报OverflowError("float value out of range for <目标类型名>")并返回0
       （CPython的int是任意精度、有限浮点总能转换，固定宽度整型的"越界"是本语言的
       自然延伸，见.ai_changes/0.1/232三的答复）；
     - 其余：按C的向零截断返回(target)value，与CPython的int()一致。
   形参取long double：float32/float64/float128三种来源都精确（float128在本
   运行库是long double）。范围判据取**转换结果可表示**（与C的转换定义域一致，
   见C11 6.3.1.4）：向零截断后的值落在目标类型范围内才通过，越界与C会UB的
   区间一致——故两侧都是**开区间**，边界用精确可表示的double给出：
   写成!(value > lo && value < hi)后，int8的-128.5（截断得-128）与uint8的
   -0.5（截断得0）都通过，只有截断结果仍越界才报错（如int8的-129.0、uint8的
   -1.0、int64的9223372036854775808.0）。int64的下界写成-(2^63)-2048
   （比-2^63小的第一个double）：`value > 下界`因而等价于`value >= -2^63`，
   -2^63本身仍通过。
   static inline：runtime.h由-include强制包含，未使用的助手不产生符号、
   也不触发-Wunused-function警告。关闭开关时退化为纯C转换（零开销）。
   bool不在此列：C的浮点->_Bool是"非零即真"，无UB，不需要助手。 */
#define VIOLA_FLOAT_INT_HELPER(suffix, type, lowBound, highBound, typeName)                    \
    static inline type viola$lang$floatToInt##suffix(long double value,                        \
            viola$lang$exception$ExceptionCtor valueErrorCtor,                                 \
            viola$lang$exception$ExceptionCtor overflowCtor,                                   \
            const char *file, viola$lang$uint32 line, viola$threads$Listener *listener) {      \
        char buffer[64];                                                                       \
        if (value != value) {                                                                  \
            viola$lang$exception$floatToIntError(valueErrorCtor,                               \
                    "cannot convert float NaN to integer", file, line, listener);              \
            return (type)0;                                                                    \
        }                                                                                      \
        if (!isfinite(value)) {                                                                \
            viola$lang$exception$floatToIntError(overflowCtor,                                 \
                    "cannot convert float infinity to integer", file, line, listener);         \
            return (type)0;                                                                    \
        }                                                                                      \
        if (!(value > (long double)(lowBound) && value < (long double)(highBound))) {          \
            snprintf(buffer, sizeof(buffer), "float value out of range for %s", typeName);     \
            viola$lang$exception$floatToIntError(overflowCtor, buffer, file, line, listener);  \
            return (type)0;                                                                    \
        }                                                                                      \
        return (type)value;                                                                    \
    }

/* 关闭检查：退化为纯C转换，错误上报函数与位置参数都不被引用（零开销）。 */
#define VIOLA_FLOAT_INT_HELPER_DISABLED(suffix, type, lowBound, highBound, typeName)           \
    static inline type viola$lang$floatToInt##suffix(long double value,                        \
            viola$lang$exception$ExceptionCtor valueErrorCtor,                                 \
            viola$lang$exception$ExceptionCtor overflowCtor,                                   \
            const char *file, viola$lang$uint32 line, viola$threads$Listener *listener) {      \
        (void)valueErrorCtor;                                                                  \
        (void)overflowCtor;                                                                    \
        (void)file;                                                                            \
        (void)line;                                                                            \
        (void)listener;                                                                        \
        (void)lowBound;                                                                        \
        (void)highBound;                                                                       \
        (void)typeName;                                                                        \
        return (type)value;                                                                    \
    }

#if VIOLA_FLOAT_INT_CONVERT_CHECK
#define VIOLA_FLOAT_INT_HELPERS(suffix, type, lowBound, highBound, typeName)                   \
    VIOLA_FLOAT_INT_HELPER(suffix, type, lowBound, highBound, typeName)
#else
#define VIOLA_FLOAT_INT_HELPERS(suffix, type, lowBound, highBound, typeName)                   \
    VIOLA_FLOAT_INT_HELPER_DISABLED(suffix, type, lowBound, highBound, typeName)
#endif

/* 两侧都是开区间：有符号取(-2^(N-1)-1, 2^(N-1))、无符号取(-1.0, 2^N)
   ——边界在double/long double中精确可表示；int64的下界-(2^63)-2048是"比
   -2^63小的第一个double"。 */
VIOLA_FLOAT_INT_HELPERS(int8, viola$lang$int8, -129.0, 128.0, "int8")
VIOLA_FLOAT_INT_HELPERS(int16, viola$lang$int16, -32769.0, 32768.0, "int16")
VIOLA_FLOAT_INT_HELPERS(int32, viola$lang$int32, -2147483649.0, 2147483648.0, "int32")
VIOLA_FLOAT_INT_HELPERS(int64, viola$lang$int64,
                        (-9223372036854775808.0 - 2048.0),
                        9223372036854775808.0, "int64")
VIOLA_FLOAT_INT_HELPERS(uint8, viola$lang$uint8, -1.0, 256.0, "uint8")
VIOLA_FLOAT_INT_HELPERS(uint16, viola$lang$uint16, -1.0, 65536.0, "uint16")
VIOLA_FLOAT_INT_HELPERS(uint32, viola$lang$uint32, -1.0, 4294967296.0, "uint32")
VIOLA_FLOAT_INT_HELPERS(uint64, viola$lang$uint64, -1.0, 18446744073709551616.0, "uint64")

/* 整数`/`、`%`的运行期助手（见.ai_changes/0.1/226二.2）。生成的C是
       viola$lang$intDiv32(a, b, <ZeroDivisionError的构造函数>, "<源文件>", 行号, listener)
   除数是**实参**，只求值一次（上一轮"最小值/-1"的三元式改写把除数写两遍，
   不可重复求值的除数因此要物化到一个临时变量，见.ai_changes/0.1/225二.6——
   改走助手后那次物化不再需要）。语义：
     - 除数为0：上报ZeroDivisionError并返回0（C的整数除零是UB：x86上SIGFPE、
       不可捕获；改前整个进程死掉）；
     - 有符号的`MIN / -1`：返回MIN（数学商2^(N-1)按二补码截断，与常量折叠
       _fold_int_op一致；C里是UB），`MIN % -1`返回0；
     - 其余照C的整数除法/取模（向零截断）。
   static inline：编译每个生成的C单元时都会看到它们（runtime.h由-include强制
   包含），未使用的那些不产生符号、也不触发-Wunused-function警告。 */
#define VIOLA_INT_DIV_HELPERS(suffix, type)                                                    \
    static inline type viola$lang$intDiv##suffix(type left, type right,                        \
            viola$lang$exception$ExceptionCtor ctor, const char *file,                         \
            viola$lang$uint32 line, viola$threads$Listener *listener) {                        \
        if (right == 0) {                                                                      \
            viola$lang$exception$zeroDivisionError(ctor, file, line, listener);                 \
            return (type)0;                                                                    \
        }                                                                                      \
        return left / right;                                                                   \
    }                                                                                          \
    static inline type viola$lang$intMod##suffix(type left, type right,                        \
            viola$lang$exception$ExceptionCtor ctor, const char *file,                         \
            viola$lang$uint32 line, viola$threads$Listener *listener) {                        \
        if (right == 0) {                                                                      \
            viola$lang$exception$zeroDivisionError(ctor, file, line, listener);                 \
            return (type)0;                                                                    \
        }                                                                                      \
        return left % right;                                                                   \
    }

/* 有符号类型：`MIN / -1`与`MIN % -1`在C里是UB（商超出类型），按语言口径改写
   （除/取模分别为MIN/0，与折叠侧_fold_int_op一致）。minimum为该类型的最小值
   （stdint.h的INT8_MIN等宏）。 */
#define VIOLA_INT_DIV_HELPERS_SIGNED(suffix, type, minimum)                                    \
    static inline type viola$lang$intDiv##suffix(type left, type right,                        \
            viola$lang$exception$ExceptionCtor ctor, const char *file,                         \
            viola$lang$uint32 line, viola$threads$Listener *listener) {                        \
        if (right == 0) {                                                                      \
            viola$lang$exception$zeroDivisionError(ctor, file, line, listener);                 \
            return (type)0;                                                                    \
        }                                                                                      \
        if (right == (type)-1 && left == (minimum)) {                                          \
            return (minimum);                                                                  \
        }                                                                                      \
        return left / right;                                                                   \
    }                                                                                          \
    static inline type viola$lang$intMod##suffix(type left, type right,                        \
            viola$lang$exception$ExceptionCtor ctor, const char *file,                         \
            viola$lang$uint32 line, viola$threads$Listener *listener) {                        \
        if (right == 0) {                                                                      \
            viola$lang$exception$zeroDivisionError(ctor, file, line, listener);                 \
            return (type)0;                                                                    \
        }                                                                                      \
        if (right == (type)-1) {                                                               \
            return (type)0;                                                                    \
        }                                                                                      \
        return left % right;                                                                   \
    }

VIOLA_INT_DIV_HELPERS_SIGNED(int8, viola$lang$int8, INT8_MIN)
VIOLA_INT_DIV_HELPERS_SIGNED(int16, viola$lang$int16, INT16_MIN)
VIOLA_INT_DIV_HELPERS_SIGNED(int32, viola$lang$int32, INT32_MIN)
VIOLA_INT_DIV_HELPERS_SIGNED(int64, viola$lang$int64, INT64_MIN)
VIOLA_INT_DIV_HELPERS(uint8, viola$lang$uint8)
VIOLA_INT_DIV_HELPERS(uint16, viola$lang$uint16)
VIOLA_INT_DIV_HELPERS(uint32, viola$lang$uint32)
VIOLA_INT_DIV_HELPERS(uint64, viola$lang$uint64)

/* ================= viola.lang.slice ================= */
void viola$lang$slice$__del__$_0(viola$lang$slice *_this, viola$threads$Listener *listener);

/* ================= viola.math ================= */
#define VIOLA_MATH_UNARY(name) \
    void viola$math$##name(viola$lang$float64 x, viola$lang$float64 *result, \
                           viola$threads$Listener *listener);
#define VIOLA_MATH_BINARY(name) \
    void viola$math$##name(viola$lang$float64 x, viola$lang$float64 y, \
                           viola$lang$float64 *result, viola$threads$Listener *listener);
VIOLA_MATH_UNARY(sqrt)
VIOLA_MATH_UNARY(sin)
VIOLA_MATH_UNARY(cos)
VIOLA_MATH_UNARY(tan)
VIOLA_MATH_UNARY(asin)
VIOLA_MATH_UNARY(acos)
VIOLA_MATH_UNARY(atan)
VIOLA_MATH_UNARY(sinh)
VIOLA_MATH_UNARY(cosh)
VIOLA_MATH_UNARY(tanh)
VIOLA_MATH_UNARY(exp)
VIOLA_MATH_UNARY(log)
VIOLA_MATH_UNARY(log10)
VIOLA_MATH_UNARY(log2)
VIOLA_MATH_UNARY(fabs)
VIOLA_MATH_UNARY(floor)
VIOLA_MATH_UNARY(ceil)
VIOLA_MATH_UNARY(round)
VIOLA_MATH_UNARY(trunc)
VIOLA_MATH_BINARY(pow)
VIOLA_MATH_BINARY(atan2)
VIOLA_MATH_BINARY(fmod)
#undef VIOLA_MATH_UNARY
#undef VIOLA_MATH_BINARY

/* ================= viola.os ================= */
void viola$os$sleep(viola$lang$uint64 milliseconds, viola$threads$Listener *listener);
void viola$os$exit(viola$lang$int32 code, viola$threads$Listener *listener);
void viola$os$getEnv(viola$lang$string *name, viola$lang$string **result,
                     viola$threads$Listener *listener);
void viola$os$time(viola$lang$uint64 *result, viola$threads$Listener *listener);
void viola$os$system(viola$lang$string *command, viola$lang$int32 *result,
                     viola$threads$Listener *listener);

/* ================= 整数幂 ================= */
/* 整数 `**` 的求值（实现见runtime.c，见.ai_changes/0.1/215）：按平方-乘在整数域求值、
   结果按2^64回绕；调用方把返回值转成表达式的静态类型（更窄的类型"先按64位回绕
   再截断"与"按该宽度回绕"结果相同）。原先整数形态也走C的pow()（double），
   结果超过2^53时给出错误值。 */
viola$lang$int64 viola$lang$intPow(viola$lang$int64 base, viola$lang$int64 exponent);

/* ================= 线程调度 ================= */
#include "threads.h"

/* ================= 全局资源管理器 ================= */
#include "lang/global_resource_manager.h"

/* ================= 字符串 ================= */
#include "lang/string.h"

#endif /* VIOLA_RUNTIME_H */
