/* -*- coding: utf-8 -*-
 * Viola数学运行库：包含math.h并生成相关绑定函数。
 * 命名空间：viola.math（C标识符前缀 viola$math$）。
 */
#include "runtime.h"
#include <errno.h>   /* gamma(x)按CPython的is_error口径判"errno被置且结果为inf" */

#ifndef _WIN32
/* glibc的gamma函数在math.h中可能未声明 */
double tgamma(double);
double lgamma(double);
#endif

#define MATH_UNARY_FUNC(func_name, c_func)                                                    \
    void viola$math$##func_name(viola$lang$float64 x, viola$lang$float64 *result,             \
                                viola$threads$Listener *listener) {                           \
        (void)listener;                                                                       \
        *result = c_func(x);                                                                  \
    }

#define MATH_BINARY_FUNC(func_name, c_func)                                                   \
    void viola$math$##func_name(viola$lang$float64 x, viola$lang$float64 y,                   \
                                viola$lang$float64 *result, viola$threads$Listener *listener) { \
        (void)listener;                                                                       \
        *result = c_func(x, y);                                                               \
    }

/* ================= 异常上报（见.ai_changes/0.1/218二.5/五.9） ================= */

/* 释放一个局部持有的字符串：递减计数，归零则析构（与lang/string.c的
   releaseLocalString、io/file.c的同名助手同一语义，见.ai_changes/0.1/190）。 */
static void releaseLocalString(viola$lang$string *str) {
    if (str != NULL && viola$lang$refcount_dec(&str->$refCount) == 0) {
        viola$lang$string$__del__$_0(str, NULL);
    }
}

/* 整数结果超出函数返回类型可表示的范围：构造异常并上报到listener
   （写法与lang/string.c的indexErrorSigned、io/file.c的raiseFileError一致：
   snprintf造文本 → fromCharString → Exception$__new__ → 释放本地的message →
   换成本类型的虚表 → viola$lang$exception$raise）。生成的调用点在同步调用之后读
   listener->exception，异常由此进入Viola层的try/catch，用户可用
   `catch (viola.lang.exception.OverflowError e)`精确捕获、或用
   `catch (viola.lang.exception.Exception e)`按基类捕获（异步路径由native_async.c
   的$async包装体转交，同样可捕获，见本轮探针m1_overflow）。
   异常类型自219.txt二.10（.ai_changes/0.1/218二.5的续）起是**具体的**
   viola.lang.exception.OverflowError子类，不再是Exception基类——原先的文本不变，
   只是类型更具体（见下面extern处的说明）。本函数不给位置字段，故what()只给消息
   本身，不追加"\n\tat <文件> line <行>"（运行库上报点的既有口径，见.ai_changes/0.1/216二.6）。
   listener为NULL时静默返回（正常路径不会发生；调用方随即给出确定值）。

   **口径**（见.ai_changes/0.1/218二.5的答复、五.9）：本库的整数函数返回uint64/int64，
   CPython的math返回任意精度整数，两者无法一致；原先"按位宽静默回绕"改成
   "溢出抛可捕获异常"，即至少不静默。文本形如
   "math.factorial: 21! overflows uint64"（函数名 + 实参 + 返回类型）。 */

/* 溢出的具体类型的虚表（viola.lang.exception.OverflowError，见lang/exception.vla）：
   该类是`class OverflowError extends Exception`定义的普通Viola类，其实例结构体、
   虚表、构造函数都由**编译器生成**。本文件只引用它的**虚表**（一个数据符号），
   不引用生成的构造函数：构造函数的名字是编译器的内部拼写，且带待传播的异常调用它
   会被其函数体开头的守卫跳过（对象分配后不写回出参，见lang/exception.c的
   nullReceiverError对同一问题的处理）。
   引用生成的虚表符号是编译器与运行库之间**既有的**接口：编译器为每个类生成的
   catch子句在**别的**编译单元里同样按这个名字引用它（`$$exc->$$vtable ==
   &<类名>$$vtable`），生成的viola/lang/exception.vla.h把它声明为extern——本文件
   故不需要包含生成的头文件。运行库不引用生成的**函数**符号这一口径（见
   lang/exception.c的设计说明）仍然成立。
   用法（见下面raiseOverflowError）：对象用Exception的构造路径建好后把$$vtable
   换成这里指向的虚表，此后该对象就是OverflowError的实例——catch按虚表指针精确
   匹配；生成的虚表的$parent指向Exception$$vtable，故基类的catch仍按$parent链
   匹配；析构经虚表的$del槽位分派到生成的OverflowError$__del__$_0（虚析构转发，
   见lang/exception.c）。
   不变式：OverflowError必须保持"只继承、不新增字段"——本文件按
   viola$lang$exception$Exception的大小与布局分配该对象，类一旦新增字段，两处
   布局即错位（编译器的内置镜像与生成的类结构体必须逐字段相同，见runtime.h的
   viola$lang$exception$Exception与symbol.py的ExceptionTypeName）。若将来该类
   需要字段或构造逻辑，这里必须改用生成的构造函数，或由编译器为库调用提供构造
   函数指针（见runtime.h的viola$lang$exception$ExceptionCtor）。 */
extern viola$dynamic$ClassTypeInfo viola$lang$exception$OverflowError$$vtable;

/* 构造异常并上报（vtable非NULL时把对象的类型换成该虚表指向的具体异常类，
   见上面extern处的说明）。只服务OverflowError一条路径（整数溢出与gamma的
   范围错误）；gamma的**定义域**错误自227轮起走raiseDomainError，经运行库的
   按类别入口直接抛ValueError（见那里与.ai_changes/0.1/227二.1）。 */
static void raiseMathError(viola$threads$Listener *listener, const char *message,
                           viola$dynamic$ClassTypeInfo *vtable) {
    viola$lang$string *text = NULL;
    viola$lang$exception$Exception *exc = NULL;
    if (listener == NULL) {
        return;
    }
    text = viola$lang$string$fromCharString(message);
    viola$lang$exception$Exception$__new__$_0(text, &exc, listener);
    /* 构造已retain该message：局部槽位不再持有，释放之，否则只增不减而泄漏
       （见.ai_changes/0.1/190） */
    releaseLocalString(text);
    text = NULL;
    /* 换成具体的（子）类型（见上面extern处的说明）：必须在raise之前——raise把对象
       装到listener上，此后catch就按对象的虚表判断类型 */
    if (exc != NULL && vtable != NULL) {
        exc->$$vtable = (void *)vtable;
    }
    /* 上报统一走后抛优先 + 上下文链（见lang/exception.c的
       viola$lang$exception$raise，.ai_changes/0.1/215二.3/二.10的答复） */
    viola$lang$exception$raise(listener, exc);
}

/* 整数结果溢出/浮点结果超出范围（viola.lang.exception.OverflowError）。 */
static void raiseOverflowError(viola$threads$Listener *listener, const char *message) {
    raiseMathError(listener, message, &viola$lang$exception$OverflowError$$vtable);
}

/* 浮点参数的**定义域**错误（CPython 3.14实测：math.gamma(0.0) ->
   ValueError("expected a noninteger or positive integer, got 0.0")）。
   227轮起抛viola.lang.exception.ValueError（见.ai_changes/0.1/227二.1）：
   原先与io/file.c的raiseFileError一样借用基类Exception，移植代码里的
   `catch (ValueError)`接不到；现在走运行库的按类别上报入口raiseKind，
   文本与改动前逐字符相同。 */
static void raiseDomainError(viola$threads$Listener *listener, const char *message) {
    viola$lang$exception$raiseKind(listener, VIOLA$EXC_VALUE_ERROR, message);
}

/* 异常文本里的浮点实参：CPython把实参按repr拼进文本（"got 0.0"、"got -0.0"、
   "got -1.0"、"got -inf"、"got -1e+300"）。gamma的域错误只会遇到"0（含-0.0）、
   负整数、-inf"三种形状，故只需覆盖这些：
     · 整数值且|x|<1e16走"%.1f"（给出"0.0"/"-0.0"/"-1.0"；-0.0在glibc与UCRT
       上都打印成"-0.0"），与CPython的repr一致；
     · 更大的整数（如-1e300）走**最短往返**十进制（从1位有效数字起逐个增到能
       往返为止，同CPython的repr算法；直接用"%.17g"会把-1e300打成
       "-1.0000000000000001e+300"）；CPython的repr在十进制指数>=16时用科学
       记数法，而C的%g阈值是"指数>=精度"，故对|x|>=1e16显式改用%.*e。 */
static void formatMathArgument(double x, char *buf, size_t size) {
    char tmp[64];
    int p;
    if (isinf(x)) {
        snprintf(buf, size, x < 0.0 ? "-inf" : "inf");
        return;
    }
    if (x == floor(x) && fabs(x) < 1e16) {
        snprintf(buf, size, "%.1f", x);
        return;
    }
    for (p = 1; p <= 17; p++) {
        snprintf(tmp, sizeof(tmp), "%.*g", p, x);
        if (strtod(tmp, NULL) == x) {
            break;
        }
    }
    if (p > 17) {
        p = 17;
    }
    if (fabs(x) >= 1e16) {
        snprintf(buf, size, "%.*e", p - 1, x);
    } else {
        snprintf(buf, size, "%.*g", p, x);
    }
}

MATH_UNARY_FUNC(sqrt, sqrt)
MATH_UNARY_FUNC(sin, sin)
MATH_UNARY_FUNC(cos, cos)
MATH_UNARY_FUNC(tan, tan)
MATH_UNARY_FUNC(asin, asin)
MATH_UNARY_FUNC(acos, acos)
MATH_UNARY_FUNC(atan, atan)
MATH_UNARY_FUNC(sinh, sinh)
MATH_UNARY_FUNC(cosh, cosh)
MATH_UNARY_FUNC(tanh, tanh)
MATH_UNARY_FUNC(exp, exp)

/* ---- 次正规数上的对数补偿（.ai_changes/0.1/206） ----
   本机libm（zig cc链接的UCRT：api-ms-win-crt-math-l1-1-0.dll）对次正规数
   （0<|x|<2^-1022）的log/log10/log2/lgamma结果错误：
     log(1e-308)   UCRT=-746.148347721115   正确=-709.196208642166
     log(5e-324)   UCRT=-746.519513463061   正确=-744.440071921381
     log10(1e-308) UCRT=-308.00000009387    正确=-308
     log2(1e-308)  UCRT=-1023.15385353714   正确=-1023.15385322531
     lgamma(5e-324) UCRT=inf                正确=744.440071921381
   这里对次正规数先乘2^54化为正规数再补偿（乘以2的幂对二进制浮点是精确的）：
     log(x)    = log(x*2^54)   - 54*ln2
     log10(x)  = log10(x*2^54) - 54*log10(2)
     log2(x)   = log2(x*2^54)  - 54
     lgamma(x) = -log(|x|)     （0<|x|<2^-1022时|Γ(x)|≈1/|x|，log|Γ(x)|=-log|x|）
   补偿常量取CPython 3.14.7的54*math.log(2)/54*math.log10(2)的双精度舍入值。 */
#define VIOLA_MATH_MIN_NORMAL 2.2250738585072014e-308  /* 2^-1022（最小正规数） */
#define VIOLA_MATH_SCALE_2_54 1.8014398509481984e16    /* 2^54 */
#define VIOLA_MATH_LOG2_54 37.42994775023705           /* 54*ln2 */
#define VIOLA_MATH_LOG10_2_54 16.255619765854984       /* 54*log10(2) */
#define VIOLA_MATH_IS_SUBNORMAL(ax) ((ax) < VIOLA_MATH_MIN_NORMAL && (ax) > 0.0)

static double viola_math_log_impl(double x) {
    double ax = fabs(x);
    if (VIOLA_MATH_IS_SUBNORMAL(ax)) {
        return log(x * VIOLA_MATH_SCALE_2_54) - VIOLA_MATH_LOG2_54;
    }
    return log(x);
}

static double viola_math_log10_impl(double x) {
    double ax = fabs(x);
    if (VIOLA_MATH_IS_SUBNORMAL(ax)) {
        return log10(x * VIOLA_MATH_SCALE_2_54) - VIOLA_MATH_LOG10_2_54;
    }
    return log10(x);
}

static double viola_math_log2_impl(double x) {
    double ax = fabs(x);
    if (VIOLA_MATH_IS_SUBNORMAL(ax)) {
        return log2(x * VIOLA_MATH_SCALE_2_54) - 54.0;
    }
    return log2(x);
}

static double viola_math_lgamma_impl(double x) {
    double ax = fabs(x);
    if (VIOLA_MATH_IS_SUBNORMAL(ax)) {
        return -viola_math_log_impl(ax);
    }
    return lgamma(x);
}

MATH_UNARY_FUNC(log, viola_math_log_impl)
MATH_UNARY_FUNC(log10, viola_math_log10_impl)
MATH_UNARY_FUNC(log2, viola_math_log2_impl)
MATH_UNARY_FUNC(fabs, fabs)
MATH_UNARY_FUNC(floor, floor)
MATH_UNARY_FUNC(ceil, ceil)
MATH_UNARY_FUNC(round, round)
MATH_UNARY_FUNC(trunc, trunc)
MATH_BINARY_FUNC(pow, pow)
MATH_BINARY_FUNC(atan2, atan2)
MATH_BINARY_FUNC(fmod, fmod)

/* ================= min/max（重载；226轮起取代fmin/fmax） ================= */
/* 见math.vla的说明：C99的fmin/fmax口径——遇到NaN返回**另一个**操作数
   （两个都是NaN才给NaN）、相等（含±0）时给**第二个**操作数。
   原先直接绑定C的fmin/fmax：两平台在±0上不一致（实测UCRT给第一个操作数、
   glibc给第二个），且3.14的CPython没有fmin/fmax，故按用户答复改为min/max的
   重载并自己实现（两平台一致；浮点断言用isnan而不是x != x，--O0的-fno-...下
   也安全）。整数没有NaN，就是较小/较大者。 */

/* 浮点版：NaN跳过 + 相等时给第二个（x < y ? x : y 在相等与±0上都给y） */
static double viola_math_fmin_impl(double x, double y) {
    if (isnan(x)) {
        return y;
    }
    if (isnan(y)) {
        return x;
    }
    return x < y ? x : y;
}

static double viola_math_fmax_impl(double x, double y) {
    if (isnan(x)) {
        return y;
    }
    if (isnan(y)) {
        return x;
    }
    return x > y ? x : y;
}

static float viola_math_fminf_impl(float x, float y) {
    if (isnan(x)) {
        return y;
    }
    if (isnan(y)) {
        return x;
    }
    return x < y ? x : y;
}

static float viola_math_fmaxf_impl(float x, float y) {
    if (isnan(x)) {
        return y;
    }
    if (isnan(y)) {
        return x;
    }
    return x > y ? x : y;
}

/* min/max各重载的定义：C名里的"$_N"是**重载序号**，由编译器按math.vla里
   同名函数的**声明顺序**给出（首个重载无序号，第二个起是$_1、$_2、…，见
   symbol.py的_func_overload_times；已有的log(int,base)重载即viola$math$log$_1）。
   改动math.vla里min/max的声明顺序会让C名与这里错位（链接期报未定义符号），
   两者必须同步。 */
#define MATH_MINMAX_FUNC(c_name, c_type, impl)                                              \
    void viola$math$##c_name(viola$lang$##c_type x, viola$lang$##c_type y,                  \
                             viola$lang$##c_type *result,                                   \
                             viola$threads$Listener *listener) {                            \
        (void)listener;                                                                     \
        *result = impl;                                                                     \
    }

/* 声明顺序（math.vla）：float64、float32、int64、uint64、int32、uint32、
   int16、uint16、int8、uint8 */
MATH_MINMAX_FUNC(min, float64, viola_math_fmin_impl(x, y))
MATH_MINMAX_FUNC(min$_1, float32, viola_math_fminf_impl(x, y))
MATH_MINMAX_FUNC(min$_2, int64, (x < y ? x : y))
MATH_MINMAX_FUNC(min$_3, uint64, (x < y ? x : y))
MATH_MINMAX_FUNC(min$_4, int32, (x < y ? x : y))
MATH_MINMAX_FUNC(min$_5, uint32, (x < y ? x : y))
MATH_MINMAX_FUNC(min$_6, int16, (x < y ? x : y))
MATH_MINMAX_FUNC(min$_7, uint16, (x < y ? x : y))
MATH_MINMAX_FUNC(min$_8, int8, (x < y ? x : y))
MATH_MINMAX_FUNC(min$_9, uint8, (x < y ? x : y))
MATH_MINMAX_FUNC(max, float64, viola_math_fmax_impl(x, y))
MATH_MINMAX_FUNC(max$_1, float32, viola_math_fmaxf_impl(x, y))
MATH_MINMAX_FUNC(max$_2, int64, (x > y ? x : y))
MATH_MINMAX_FUNC(max$_3, uint64, (x > y ? x : y))
MATH_MINMAX_FUNC(max$_4, int32, (x > y ? x : y))
MATH_MINMAX_FUNC(max$_5, uint32, (x > y ? x : y))
MATH_MINMAX_FUNC(max$_6, int16, (x > y ? x : y))
MATH_MINMAX_FUNC(max$_7, uint16, (x > y ? x : y))
MATH_MINMAX_FUNC(max$_8, int8, (x > y ? x : y))
MATH_MINMAX_FUNC(max$_9, uint8, (x > y ? x : y))

/* ================= 常量 ================= */
/* math.vla中声明的原生全局变量在此提供存储（头文件中为extern声明）。
   注意：这些全局变量必须在本文件中给出定义，否则使用它们的
   程序会在链接时报告 undefined reference。 */
viola$lang$float64 viola$math$pi = 3.14159265358979323846;
viola$lang$float64 viola$math$e = 2.71828182845904523536;
viola$lang$float64 viola$math$tau = 6.28318530717958647692;
viola$lang$float64 viola$math$nan = (viola$lang$float64)NAN;
viola$lang$float64 viola$math$inf = (viola$lang$float64)INFINITY;

/* ================= 0.1新增：反双曲函数 ================= */
MATH_UNARY_FUNC(asinh, asinh)
MATH_UNARY_FUNC(acosh, acosh)
MATH_UNARY_FUNC(atanh, atanh)

/* ================= 0.1新增：弧度与角度转换 ================= */
#define VIOLA_MATH_PI 3.14159265358979323846

/* 先乘PI再除180会让中间量x*PI先溢出：radians(1e308)得到inf，而正确值
   1.74532925199433e+306（CPython 3.14.7的math.radians同值）；degrees同理
   （原先x*180/PI，x=1e308时中间量溢出）。改为预乘常量，与CPython口径一致
   （.ai_changes/0.1/206）。 */
static double viola_math_radians_impl(double x) {
    return x * (VIOLA_MATH_PI / 180.0);
}

static double viola_math_degrees_impl(double x) {
    return x * (180.0 / VIOLA_MATH_PI);
}

MATH_UNARY_FUNC(radians, viola_math_radians_impl)
MATH_UNARY_FUNC(degrees, viola_math_degrees_impl)

/* ================= 0.1新增：对数 ================= */
MATH_UNARY_FUNC(log1p, log1p)
/* log(x, base)重载（Viola声明中的第二个重载） */
void viola$math$log$_1(viola$lang$float64 x, viola$lang$float64 base,
                       viola$lang$float64 *result, viola$threads$Listener *listener) {
    (void)listener;
    /* 用带次正规补偿的log（.ai_changes/0.1/206）：否则log(1e-308, 10)这类
       次正规实参仍会落到UCRT的错误结果上。base=1/0等退化底数不抛异常，
       按浮点口径给出inf/nan（CPython抛ZeroDivisionError，见手册未写明）。 */
    *result = viola_math_log_impl(x) / viola_math_log_impl(base);
}

/* ================= 0.1新增：误差函数与伽马函数 ================= */
MATH_UNARY_FUNC(erf, erf)
MATH_UNARY_FUNC(erfc, erfc)

/* gamma(x)：Γ(x)，语义同C标准库的tgamma。226轮起函数名按CPython 3.14的API面
   ——3.14删除了tgamma、规范名是gamma（3.14.7/3.14.4实测hasattr(math,"tgamma")
   为False），故本库只有gamma，原先的tgamma移除。
   与大多数一元函数不同，这里**不静默**，口径与CPython逐条对齐（见math.vla）：
     · 极点（0含-0.0、负整数含-inf）：CPython 3.14抛ValueError，文本是
       "expected a noninteger or positive integer, got <x>"（**没有**"math domain
       error"前缀，那是3.13及以前的文本）；本库抛viola.lang.exception.ValueError
       （227轮起，见.ai_changes/0.1/227二.1；此前是Exception基类），文本与CPython
       **逐字符相同**（便于差分对照）。判据同CPython：
       x == 0.0 || (x < 0 && x == floor(x))，且-inf == floor(-inf)故一并落网。
     · 溢出：CPython抛OverflowError("math range error")；本库抛
       viola.lang.exception.OverflowError，文本同为"math range error"。判据同
       CPython的is_error()：C的tgamma置了errno且结果为±inf——glibc对**下溢**
       （结果有限，如gamma(-172.5)给-1.1197835032887635e-312）同样置ERANGE，
       只看errno会把CPython不抛的输入抛成异常，故必须带上isinf。
     · nan与+inf原样穿过（CPython给nan/inf，不抛）。
   异步路径由native_async.c的$async包装体转交，同样可捕获（探针p03_math）。 */
void viola$math$gamma(viola$lang$float64 x, viola$lang$float64 *result,
                      viola$threads$Listener *listener) {
    char message[128];
    char argText[48];
    double r;
    if (x == 0.0 || (x < 0.0 && x == floor(x))) {
        formatMathArgument(x, argText, sizeof(argText));
        snprintf(message, sizeof(message),
                 "expected a noninteger or positive integer, got %s", argText);
        /* 同viola$math$factorial：先写确定值再抛 */
        *result = (viola$lang$float64)NAN;
        raiseDomainError(listener, message);
        return;
    }
    errno = 0;
    r = tgamma(x);
    if (errno != 0 && isinf(r)) {
        *result = r;
        raiseOverflowError(listener, "math range error");
        return;
    }
    *result = r;
}

MATH_UNARY_FUNC(lgamma, viola_math_lgamma_impl)

/* 阶乘（整数参数，uint64结果）。
   结果超出uint64时抛可捕获异常：n > 20时真值必然超出（20! = 2432902008176640000
   < 2^64-1 = 18446744073709551615，21! = 51090942171709440000 > 2^64-1），
   故判定就是n > 20（精确——21!与更大的阶乘都超出，20!及更小都放得下）。
   原先按2^64静默回绕：factorial(21)给14197454024290336768、factorial(66)给0
   （见.ai_changes/0.1/218五.9；CPython的math.factorial返回精确大整数，本库的返回
   类型是uint64，无法一致，故至少不静默）。
   异常文本形如"math.factorial: 21! overflows uint64"（函数名 + 实参 + 返回类型）。
   计数器必须用uint64：原先用uint32 i，当n=UINT32_MAX时i自增回绕、i<=n恒成立而
   死循环（.ai_changes/0.1/206）；判定改为n>20后循环上界不超过20，该回绕不可达
   （n极大时在进入循环之前就抛出），故原先"r==0后提前结束"的加速也不再需要。 */
void viola$math$factorial(viola$lang$uint32 n, viola$lang$uint64 *result,
                          viola$threads$Listener *listener) {
    char message[128];
    viola$lang$uint64 r = 1;
    if (n > 20) {
        /* 同viola$math$gcd：先写确定值再抛 */
        *result = 0;
        snprintf(message, sizeof(message), "math.factorial: %u! overflows uint64",
                 (unsigned int)n);
        raiseOverflowError(listener, message);
        return;
    }
    for (viola$lang$uint64 i = 2; i <= (viola$lang$uint64)n; i++) {
        r *= i;
    }
    *result = r;
}

/* ================= 0.1新增：指数与尾数 ================= */
/* frexp(x) -> (mantissa, exp)：分离为尾数与指数 */
void viola$math$frexp(viola$lang$float64 x, viola$lang$float64 *mantissa,
                      viola$lang$int32 *exp, viola$threads$Listener *listener) {
    (void)listener;
    int e = 0;
    *mantissa = frexp(x, &e);
    /* 非有限（±inf/nan）时C标准未规定*e的值：本机CRT给-1，CPython的math.frexp
       约定给0（"frexp(inf)返回(inf, 0)"）。这里显式归一为0，避免口径随平台变化
       （见.ai_changes/0.1/209）。 */
    if (isinf(x) || isnan(x)) {
        e = 0;
    }
    *exp = e;
}

/* ldexp(x, exp)：由尾数与指数组合浮点数 */
void viola$math$ldexp(viola$lang$float64 x, viola$lang$int32 exp,
                      viola$lang$float64 *result, viola$threads$Listener *listener) {
    (void)listener;
    *result = ldexp(x, (int)exp);
}

/* ================= 0.1新增：整数函数 ================= */

/* 取绝对值（无符号）：用(0-x)在uint64上做二进制补码取负，避免对
   INT64_MIN取负的有符号溢出UB（.ai_changes/0.1/206）——原先的 a=-a 在
   a=INT64_MIN时是UB：zig cc的-O0即Debug模式带UB检查，会直接
   "panic: negation of -9223372036854775808 cannot be represented in type 'int64_t'"，
   整个进程崩溃（--O0下gcd(INT64_MIN,任意值)必崩）。 */
static uint64_t viola_math_abs_u64(int64_t x) {
    return (x < 0) ? (uint64_t)0 - (uint64_t)x : (uint64_t)x;
}

/* gcd(a, b)的内部实现：最大公约数，按无符号量（|a|、|b|）求，结果取非负。
   返回值是uint64——INT64_MIN对应2^63，int64放不下（见viola$math$gcd：
   该结果由调用方判出并抛异常）。 */
static uint64_t gcdImpl(int64_t a, int64_t b) {
    uint64_t ua = viola_math_abs_u64(a);
    uint64_t ub = viola_math_abs_u64(b);
    while (ub != 0) {
        uint64_t t = ua % ub;
        ua = ub;
        ub = t;
    }
    return ua;
}

/* gcd(a, b)：最大公约数。结果取非负。
   唯一放不进int64的结果是2^63（= |INT64_MIN|）：|a|、|b|都不超过2^63，故真值
   不超过2^63；g == 2^63（即g > INT64_MAX）当且仅当两个实参都是0或INT64_MIN、
   且不全为0，即 gcd(INT64_MIN, 0) / gcd(0, INT64_MIN) / gcd(INT64_MIN, INT64_MIN)
   三种形状。这一情形原先按模2^64回绕成INT64_MIN，现改为抛可捕获异常
   （.ai_changes/0.1/218二.5；CPython返回精确大整数9223372036854775808）。
   判定精确：无符号欧几里得算法给出的g就是真值，而g是否> INT64_MAX即"真值是否为
   2^63"（真值不会超过2^63）。 */
void viola$math$gcd(viola$lang$int64 a, viola$lang$int64 b, viola$lang$int64 *result,
                    viola$threads$Listener *listener) {
    char message[128];
    viola$lang$uint64 g = gcdImpl(a, b);
    if (g > (viola$lang$uint64)INT64_MAX) {
        /* 异常时调用点不读返回值（生成的调用点先查listener->exception再取值），
           这里仍先写一个确定值：与同文件的dist同一做法，函数在任何路径上都不
           留下未初始化的出参（listener为NULL时调用方读到这个0而不是回绕值）。 */
        *result = 0;
        snprintf(message, sizeof(message), "math.gcd: gcd(%lld, %lld) overflows int64",
                 (long long)a, (long long)b);
        raiseOverflowError(listener, message);
        return;
    }
    *result = (viola$lang$int64)g;
}

/* lcm(a, b)：最小公倍数（任一实参为0时结果为0，不抛异常）。
   真值 |a/g| * |b| 超出int64时抛可捕获异常（.ai_changes/0.1/218二.5），不再按
   位宽回绕：lcm(INT64_MAX, INT64_MAX-1) 的真值是
   85070591730234615838173535747377725442，原先把位型按int64解释成
   -9223372036854775806（CPython返回精确大整数）。
   整体走无符号运算：原先是(a/g)*b的有符号乘法，溢出的真值在C里是UB
   （.ai_changes/0.1/206）。
   溢出判定用除法：q > INT64_MAX / ub 等价于 q*ub > INT64_MAX（q、ub都是正整数），
   而除法本身不会溢出（ub >= 1——两个实参都非0；q = |a|/g）。 */
void viola$math$lcm(viola$lang$int64 a, viola$lang$int64 b, viola$lang$int64 *result,
                    viola$threads$Listener *listener) {
    char message[128];
    viola$lang$uint64 ua = viola_math_abs_u64(a);
    viola$lang$uint64 ub = viola_math_abs_u64(b);
    viola$lang$uint64 g, q;
    if (ua == 0 || ub == 0) {
        /* 任一实参为0：lcm为0（CPython同口径，不是溢出） */
        *result = 0;
        return;
    }
    g = gcdImpl(a, b);       /* >= 1（ua、ub都非0） */
    q = ua / g;
    if (q > (viola$lang$uint64)INT64_MAX / ub) {
        /* 同viola$math$gcd：先写确定值再抛 */
        *result = 0;
        snprintf(message, sizeof(message), "math.lcm: lcm(%lld, %lld) overflows int64",
                 (long long)a, (long long)b);
        raiseOverflowError(listener, message);
        return;
    }
    *result = (viola$lang$int64)(q * ub);
}

/* perm(n, k)：排列数（n!/(n-k)!，k>n时为0）。
   真值超出uint64时抛可捕获异常（.ai_changes/0.1/218二.5），不再按位宽回绕
   （原先perm(30,20)给回绕值7324805792373932032，真值是
   73096577329197271449600000；CPython返回精确大整数）。
   循环里在乘法**之前**用除法判定：r * (n-i) > UINT64_MAX 等价于
   r > UINT64_MAX / (n-i)，除法本身不会溢出；因子n-i >= n-k+1 >= 1（k<=n），
   故不需要处理除数为0的情形。部分积单调不减，故一旦某步超出，后续只会更大。 */
void viola$math$perm(viola$lang$uint32 n, viola$lang$uint32 k, viola$lang$uint64 *result,
                     viola$threads$Listener *listener) {
    char message[128];
    viola$lang$uint64 r = 1;
    if (k > n) {
        *result = 0;
        return;
    }
    for (viola$lang$uint64 i = 0; i < (viola$lang$uint64)k; i++) {
        viola$lang$uint64 factor = (viola$lang$uint64)n - i;
        if (r > UINT64_MAX / factor) {
            /* 同viola$math$gcd：先写确定值再抛 */
            *result = 0;
            snprintf(message, sizeof(message), "math.perm: perm(%u, %u) overflows uint64",
                     (unsigned int)n, (unsigned int)k);
            raiseOverflowError(listener, message);
            return;
        }
        r *= factor;
    }
    *result = r;
}

/* comb(n, k)：组合数（C(n,k)，k>n时为0）。
   递推 r = r*(n-k+i)/i 的中间量 r*(n-k+i) 会超出uint64：原先用uint64累乘，
   结果虽在uint64内的输入也会静默算错（.ai_changes/0.1/206）：
     comb(63,29) 正确=759510004936100355   原先=123415381704736506
     comb(67,33) 正确=14226520737620288370 原先=23341572944240599
   故中间量用unsigned __int128（只要中间量不超过2^128，每一步就精确）。
   每步除完得到的r就是**精确真值**C(n-k+i, i)（该除法整除、无余数），
   一旦r > UINT64_MAX就立即抛可捕获异常（.ai_changes/0.1/218二.5）：不再按位宽回绕，
   也不再在中间量超过2^128后给出"不是真值低64位"的错值（实测原先
   comb(1000,500)给4801751206084988487，而真值的低64位是2548782591045708352）。
   CPython返回精确大整数，本库的返回类型是uint64，无法一致。
   判定既精确又不会让中间量溢出：抛出发生在r刚超过UINT64_MAX的那一步，此时
   上一步的r <= UINT64_MAX、因子n-k+i <= n < 2^32，故乘积 < 2^96 < 2^128；
   抛出前不再继续累乘，故任何一步的中间量都不会超过2^96。 */
void viola$math$comb(viola$lang$uint32 n, viola$lang$uint32 k, viola$lang$uint64 *result,
                     viola$threads$Listener *listener) {
    char message[128];
    /* 实参k用于报错文本：下面的k会为减少迭代次数被换成n-k，直接打印会给出与
       用户书写不一致的参数（comb(100, 80)会报成"comb(100, 20)"） */
    viola$lang$uint32 argK = k;
    unsigned __int128 r = 1;
    if (k > n) {
        *result = 0;
        return;
    }
    if (k > n - k) {
        k = n - k;
    }
    for (uint64_t i = 1; i <= (uint64_t)k; i++) {
        r = r * (unsigned __int128)(uint64_t)(n - k + i) / (unsigned __int128)i;
        if (r > (unsigned __int128)UINT64_MAX) {
            /* 同viola$math$gcd：先写确定值再抛 */
            *result = 0;
            snprintf(message, sizeof(message), "math.comb: comb(%u, %u) overflows uint64",
                     (unsigned int)n, (unsigned int)argK);
            raiseOverflowError(listener, message);
            return;
        }
    }
    *result = (uint64_t)r;
}

/* ================= 0.1新增：数组范数 ================= */

/* float64[]的结构体由编译器按类型生成（本文件与生成代码的include guard同名，
   故两处的字段顺序必须一致）：$refCount、$parent、$$vtable、data、size。
   $$vtable在偏移16（见runtime.h"对象基类"与.ai_changes/0.1/216）——漏掉该字段会让
   本文件里的data/size整体前移8字节，即hypot/dist读到别的字段当size（实测：
   hypot([3.0,4.0])本应5.0而给出inf，dist对两个等长数组报"a与b长度不同"）。 */
#ifndef _VIOLA_ARRAY_T_viola$lang$float64$$array
#define _VIOLA_ARRAY_T_viola$lang$float64$$array
typedef struct viola$lang$float64$$array {
    viola$lang$atomic_uint32 $refCount;
    viola$lang$ptr $parent;
    viola$lang$ptr $$vtable;
    viola$lang$float64 *data;
    viola$lang$uint64 size;
} viola$lang$float64$$array;
#endif

/* hypot(a)：欧几里得范数。
   原先直接累加x*x再开方：|x|>1.34e154时平方溢出，结果被静默算成inf
   （.ai_changes/0.1/206）：
     hypot([1e308,1e308])        正确=1.4142135623731e+308 原先=inf
     hypot([1e300,1e300,1e300])  正确=1.73205080756888e+300 原先=inf
   小数相乘则下溢（[1e-200,1e-200]之类会丢掉有效位）。改为两趟：先取各元素
   绝对值的最大值m，再累加(x/m)^2（每项≤1，不会溢出/下溢），最后m*sqrt(和)。
   特殊值口径与CPython 3.14.7的math.hypot一致：有±inf则结果为+inf（即使同时
   有NaN），否则有NaN则为NaN；空数组为0.0。 */
static double viola_math_hypot_core(const viola$lang$float64 *data, uint64_t n) {
    if (n == 0) {
        return 0.0;
    }
    double m = 0.0;
    bool hasNaN = false;
    for (uint64_t i = 0; i < n; i++) {
        double v = fabs(data[i]);
        if (isinf(v)) {
            return (double)INFINITY;   /* 含±inf：结果必为+inf（NaN不参与） */
        }
        if (isnan(v)) {
            hasNaN = true;
        } else if (v > m) {
            m = v;
        }
    }
    if (hasNaN) {
        return (double)NAN;
    }
    if (m == 0.0) {
        return 0.0;                    /* 全0（含±0）：结果+0.0 */
    }
    double sum = 0.0;
    for (uint64_t i = 0; i < n; i++) {
        double q = data[i] / m;
        sum += q * q;
    }
    return m * sqrt(sum);
}

void viola$math$hypot(viola$lang$float64$$array *a, viola$lang$float64 *result,
                      viola$threads$Listener *listener) {
    (void)listener;
    *result = (a == NULL) ? 0.0 : viola_math_hypot_core(a->data, a->size);
}

/* dist(a, b)：欧几里得距离。
   要求a与b长度相同，长度不等时抛出异常（不再按较短者静默计算）。异常类是
   viola.lang.exception.ValueError（见.ai_changes/0.1/227二.1）：CPython 3.14实测
   math.dist([1], [1,2]) -> ValueError("both points must have the same number of
   dimensions")，长度不等是实参的值不合法；文本仍是本库自己的形状（未与CPython
   对齐），227轮只换类、未改文本。
   求和的溢出/下溢问题与hypot同（.ai_changes/0.1/206）：
     dist([1e308],[1e308]) 正确=1.4142135623731e+308 原先=inf
   改为同一套缩放算法；特殊值口径同hypot（±inf优先于NaN）。 */
void viola$math$dist(viola$lang$float64$$array *a, viola$lang$float64$$array *b,
                     viola$lang$float64 *result, viola$threads$Listener *listener) {
    uint64_t n = a != NULL ? a->size : 0;
    uint64_t m = b != NULL ? b->size : 0;
    *result = 0.0;
    if (n != m) {
        /* 长度不等是实参的值不合法：抛viola.lang.exception.ValueError
           （见.ai_changes/0.1/227二.1）。构造、message的释放与上报（后抛优先 +
           上下文链，见lang/exception.c）都走运行库的按类别入口raiseKind，
           listener为NULL时它静默返回（与原先的判空写法等价）。 */
        viola$lang$exception$raiseKind(listener, VIOLA$EXC_VALUE_ERROR,
                                       "viola.math.dist: a与b长度不同");
        return;
    }
    if (n == 0) {
        return;
    }
    double mx = 0.0;
    bool hasNaN = false;
    for (uint64_t i = 0; i < n; i++) {
        double d = fabs(a->data[i] - b->data[i]);
        if (isinf(d)) {
            *result = (double)INFINITY;
            return;
        }
        if (isnan(d)) {
            hasNaN = true;
        } else if (d > mx) {
            mx = d;
        }
    }
    if (hasNaN) {
        *result = (double)NAN;
        return;
    }
    if (mx == 0.0) {
        return;
    }
    double sum = 0.0;
    for (uint64_t i = 0; i < n; i++) {
        double q = (a->data[i] - b->data[i]) / mx;
        sum += q * q;
    }
    *result = mx * sqrt(sum);
}

/* ================= 0.1新增：小数部分 ================= */

/* modf(x) -> (fractional, integer)：分离整数部分与小数部分 */
void viola$math$modf(viola$lang$float64 x, viola$lang$float64 *fractional,
                     viola$lang$float64 *integer, viola$threads$Listener *listener) {
    (void)listener;
    double ip = 0.0;
    *fractional = modf(x, &ip);
    *integer = ip;
}

/* remainder(x, y)：IEEE 754风格的小数余数 */
MATH_BINARY_FUNC(remainder, remainder)

/* ================= 0.1新增：无效值判断 ================= */

/* isfinite(x)：判断x是否为有限值 */
void viola$math$isfinite(viola$lang$float64 x, viola$lang$bool *result,
                         viola$threads$Listener *listener) {
    (void)listener;
    *result = isfinite(x);
}

/* isinf(x)：判断x是否为正负无穷 */
void viola$math$isinf(viola$lang$float64 x, viola$lang$bool *result,
                      viola$threads$Listener *listener) {
    (void)listener;
    *result = isinf(x);
}

/* isnan(x)：判断x是否为NaN */
void viola$math$isnan(viola$lang$float64 x, viola$lang$bool *result,
                      viola$threads$Listener *listener) {
    (void)listener;
    *result = isnan(x);
}
/* ================= 第268轮新增：isclose / isqrt / exp2 ================= */

/* isclose的默认参数（编译器生成的默认实参引用这些全局变量，见os.c的同类定义） */
viola$lang$float64 viola$math$isclose$$default$rel_tol = 1e-09;
viola$lang$float64 viola$math$isclose$$default$abs_tol = 0.0;

/* CPython math.isclose：a==b直接为真；否则任一为无穷/NaN时为假（NaN与自身也
   不相等，按CPython给False）；公差为负抛ValueError（幅度同CPython，文本
   "tolerances must be non-negative"）。比较顺序与CPython 3.14一致：
   diff <= |rel_tol*b|、diff <= |rel_tol*a|、diff <= abs_tol。
   NaN穿过所有比较得到False。 */
void viola$math$isclose(viola$lang$float64 a, viola$lang$float64 b,
                        viola$lang$float64 rel_tol, viola$lang$float64 abs_tol,
                        viola$lang$bool *result, viola$threads$Listener *listener) {
    double diff;
    if (rel_tol < 0.0 || abs_tol < 0.0) {
        *result = 0;
        raiseDomainError(listener, "tolerances must be non-negative");
        return;
    }
    if (a == b) {
        *result = 1;
        return;
    }
    if (isinf(a) || isinf(b) || isnan(a) || isnan(b)) {
        *result = 0;
        return;
    }
    diff = fabs(b - a);
    if (diff <= fabs(rel_tol * b) || diff <= fabs(rel_tol * a) || diff <= abs_tol) {
        *result = 1;
        return;
    }
    *result = 0;
}

/* 整数平方根：逐位恢复法（不经过double，避免2^64附近的精度损失）。
   负数按CPython math.isqrt抛ValueError；文本与CPython一致
   （"isqrt() argument must be nonnegative"）。 */
void viola$math$isqrt(viola$lang$int64 n, viola$lang$uint64 *result,
                      viola$threads$Listener *listener) {
    viola$lang$uint64 x;
    viola$lang$uint64 root = 0;
    viola$lang$uint64 bit = (viola$lang$uint64)1 << 62;
    if (n < 0) {
        *result = 0;
        raiseDomainError(listener, "isqrt() argument must be nonnegative");
        return;
    }
    x = (viola$lang$uint64)n;
    while (bit > x) {
        bit >>= 2;
    }
    while (bit != 0) {
        if (x >= root + bit) {
            x -= root + bit;
            root = (root >> 1) + bit;
        } else {
            root >>= 1;
        }
        bit >>= 2;
    }
    *result = root;
}

/* exp2：与CPython的math.exp2对齐——上溢（有限输入得到inf，如exp2(1024)）
   抛OverflowError("math range error")；下溢返回0.0、不抛；+inf/-inf/nan输入
   按IEEE原样穿过（CPython同样不抛）。
   第268轮差分测试发现：原先按其它一元浮点函数的"给inf"口径，CPython在此抛
   异常（见.ai_changes/0.1/268五·D1）。**不能只看errno**：本机UCRT的exp2上溢
   不置errno（实测zig cc/UCRT：exp2(1024)=inf、errno=0），故判据用
   "输入有限、结果为inf"；glibc上该判据与errno判据一致。 */
void viola$math$exp2(viola$lang$float64 x, viola$lang$float64 *result,
                     viola$threads$Listener *listener) {
    double r = exp2(x);
    if (isinf(r) && !isinf(x) && !isnan(x)) {
        *result = r;
        raiseOverflowError(listener, "math range error");
        return;
    }
    *result = r;
}

/* ================= 第269轮新增：copysign/fsum/cbrt/expm1/nextafter/ulp
   （267.txt二.6第三批、268.txt二.7答复；见.ai_changes/0.1/269） ================= */

/* copysign(x, y)：返回与x同幅度、符号与y相同的值（CPython math.copysign）。
   nan的符号位同样随y（copysign(nan, -1.0)给-nan，CPython同）；±0的符号
   也按IEEE处理（copysign(2.5, -0.0)给-2.5）。本函数不抛异常。 */
MATH_BINARY_FUNC(copysign, copysign)

/* cbrt(x)：立方根（CPython math.cbrt；负数给负根，nan/±inf原样穿过；
   不抛异常——无溢出/域错误形状）。 */
MATH_UNARY_FUNC(cbrt, cbrt)

/* expm1(x)：e^x - 1（x接近0时更精确；CPython math.expm1）。
   上溢给inf、**不抛**（CPython抛OverflowError("math range error")——与
   exp(1000)给inf的既有偏离同族，按本库"浮点域/范围错误不抛"的既有口径，
   见lang/exception.vla的注释；exp2的上溢抛异常是既有特例，不外推）。
   expm1(-inf)给-1.0、nan原样穿过。 */
MATH_UNARY_FUNC(expm1, expm1)

/* nextafter(x, toward)：沿toward方向的下一个可表示浮点数（CPython
   math.nextafter）。上溢给±inf、不抛——与CPython一致（3.14实测：
   nextafter(DBL_MAX, inf)给inf、nextafter(-DBL_MAX, -inf)给-inf，均不抛）；
   nextafter(0, 1)给最小次正规数5e-324、nan原样穿过、nextafter(inf, 0)给
   DBL_MAX。 */
MATH_BINARY_FUNC(nextafter, nextafter)

/* ulp(x)：x的ULP（相邻可表示浮点数的间距；CPython math.ulp，3.14实测）：
     · nan原样返回；±inf给+inf（取|x|）；
     · ±0与次正规数给5e-324（最小次正规数2^-1074）；
     · 其余取|x|的二进制指数e（frexp），ulp = 2^(e-53)；次正规范围
       （e-53 < -1074）钳到2^-1074。
   不抛异常。 */
static double viola_math_ulp_impl(double x) {
    if (isnan(x)) {
        return x;
    }
    if (isinf(x)) {
        return fabs(x);        /* +inf（CPython：ulp(-inf) == inf） */
    }
    double ax = fabs(x);
    if (ax == 0.0) {
        return 4.9406564584124654e-324;   /* 2^-1074（最小次正规数） */
    }
    int e = 0;
    (void)frexp(ax, &e);
    int k = e - 53;            /* 尾数53位 → ulp的指数 */
    if (k < -1074) {
        k = -1074;             /* 次正规范围的间距恒为2^-1074 */
    }
    return ldexp(1.0, k);      /* 2的整数次幂，处处精确（无舍入） */
}

void viola$math$ulp(viola$lang$float64 x, viola$lang$float64 *result,
                    viola$threads$Listener *listener) {
    (void)listener;
    *result = (viola$lang$float64)viola_math_ulp_impl(x);
}

/* fsum(a)：精确求和——移植CPython 3.14 mathmodule.c的math_fsum（Shewchuk
   partials算法；见viola_libs/viola/math.vla的声明注释），保留其精度口径：
     · 部分和表32项、按幅度有序、lo != 0才保留、末尾的half-even修正
       （[1e-16, 1, 1e16]会给2.0而非1.0，保证交换性）；
     · 非有限元素记入special_sum并重置部分和表（与CPython同），含inf给同号
       inf、含nan给nan、空数组给0.0。
   两处按本库"浮点域/范围错误不抛"的既有口径改为不抛（见.ai_changes/0.1/269）：
     · 中间部分和上溢（x != 0且!isfinite(x)而元素本身有限）直接给±inf
       （CPython抛OverflowError("intermediate overflow in fsum")）；
     · 同时含+inf与-inf（CPython的inf_sum为nan）给nan——此时special_sum
       本身已是nan，直接返回它（CPython抛ValueError("-inf + inf in fsum")）。 */
#define VIOLA_FSUM_PARTIALS 32

void viola$math$fsum(viola$lang$float64$$array *a, viola$lang$float64 *result,
                     viola$threads$Listener *listener) {
    (void)listener;
    double stack_ps[VIOLA_FSUM_PARTIALS];
    double *ps = stack_ps;
    size_t capacity = VIOLA_FSUM_PARTIALS;
    size_t n = 0;
    double special_sum = 0.0;
    uint64_t count = (a != NULL) ? a->size : 0;
    for (uint64_t k = 0; k < count; k++) {
        double x = a->data[k];
        double xsave = x;
        size_t i = 0;
        /* 与现有部分和做2-sum（hi/lo对），保持部分和表非零、非重叠、
           按幅度严格递增（与CPython math_fsum的内层循环一致） */
        for (size_t j = 0; j < n; j++) {
            double y = ps[j];
            if (fabs(x) < fabs(y)) {
                double t = x;
                x = y;
                y = t;
            }
            double hi = x + y;
            double yr = hi - x;
            double lo = y - yr;
            if (lo != 0.0) {
                ps[i++] = lo;
            }
            x = hi;
        }
        n = i;
        if (x != 0.0) {
            if (!isfinite(x)) {
                if (isfinite(xsave)) {
                    /* 中间部分和上溢：CPython抛OverflowError("intermediate
                       overflow in fsum")；本库不抛，给±inf（其余有限部分和
                       不改变±inf，故直接返回） */
                    if (ps != stack_ps) {
                        free(ps);
                    }
                    *result = (viola$lang$float64)x;
                    return;
                }
                /* 元素本身是inf/nan：与CPython同——记入special_sum并重置
                   部分和表（非有限元素不与有限部分和混合） */
                special_sum += xsave;
                n = 0;
            } else {
                if (n == capacity) {
                    /* 表满：与CPython的_fsum_realloc同——容量倍增（对抗性输入
                       可以让部分和表超过32项，不能直接丢弃x，否则结果不再精确）。
                       分配与扩容走OOM助手（见.ai_changes/0.1/207五.2） */
                    size_t newCapacity = capacity * 2;
                    if (ps == stack_ps) {
                        ps = (double *)viola$mallocArray(newCapacity, sizeof(double));
                        memcpy(ps, stack_ps, n * sizeof(double));
                    } else {
                        ps = (double *)viola$realloc(ps, newCapacity * sizeof(double));
                    }
                    capacity = newCapacity;
                }
                ps[n++] = x;
            }
        }
    }
    if (special_sum != 0.0) {
        /* 含非有限元素：inf给同号inf、nan给nan；+inf与-inf并存时special_sum
           本身为nan（CPython抛ValueError("-inf + inf in fsum")，本库不抛，
           见math.vla） */
        if (ps != stack_ps) {
            free(ps);
        }
        *result = (viola$lang$float64)special_sum;
        return;
    }
    double hi = 0.0;
    if (n > 0) {
        double lo = 0.0;
        hi = ps[--n];
        /* sum_exact：自顶向下做2-sum，和变得不精确时停止（CPython同） */
        while (n > 0) {
            double x = hi;
            double y = ps[--n];
            hi = x + y;
            double yr = hi - x;
            lo = y - yr;
            if (lo != 0.0) {
                break;
            }
        }
        /* half-even修正：让[1e-16, 1, 1e16]舍到2.0而不是1.0（保证交换性，
           与CPython math_fsum一致） */
        if (n > 0 && ((lo < 0.0 && ps[n - 1] < 0.0) ||
                      (lo > 0.0 && ps[n - 1] > 0.0))) {
            double y = lo * 2.0;
            double x = hi + y;
            double yr = x - hi;
            if (y == yr) {
                hi = x;
            }
        }
    }
    if (ps != stack_ps) {
        free(ps);
    }
    *result = (viola$lang$float64)hi;
}

#undef VIOLA_FSUM_PARTIALS
