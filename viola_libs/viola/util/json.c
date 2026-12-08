/* -*- coding: utf-8 -*-
 * Viola JSON库的C助手（命名空间：viola.util.json，C标识符前缀 viola$util$json$）。
 *
 * viola/util/json.vla是**纯Viola实现**（JsonValue类族、解析器与写出器）；
 * 本文件只提供三个在语言内无法实现的底层助手（绑定写法见json.vla的声明处）：
 *
 *   1. viola$util$json$formatFloat：float64的最短往返repr（CPython repr口径）。
 *      语言自带的string.fromFloat走"%.15g"（见手册"字符串"一节），不是最短
 *      往返；JSON的数值写出要求数值往返保真（dumps(parse(x)) == x），故由
 *      C侧实现"最短位数 + CPython repr形状"的转换（算法见函数注释）。
 *   2. viola$util$json$fromUnit：单个UTF-16码元构造1码元字符串。语言源码没有
 *      \uXXXX码点转义（见手册"字符串字面量"一节），而JSON解析要接受
 *      \uD800这类**孤立代理**转义（与本库UTF-16串能力一致，见.ai_changes/0.1/
 *      270），孤立代理无法经string.decode的UTF-8/latin-1路径构造（UTF-8严格
 *      模式拒绝代理码元），故由C侧直接按码元构串。
 *   3. viola$util$json$raiseValueError：编译器生成的类序列化包装体只持有C字符串
 *      字面量；由此助手把它转换为Viola ValueError并写入listener异常槽位。
 *
 * 字符串构造与释放的写法沿io/path.c的先例（newStringFromUnits /
 * releaseLocalString，见.ai_changes/0.1/190/207）。
 */
#include "runtime.h"

/* 由UTF-16单元构造新字符串（不带结尾NUL），新对象引用计数为1（与io/path.c的
   newStringFromUnits同一实现；空数据给空串，不把内部指针拿去做"NULL+0"运算）。
   分配走OOM助手：紧随其后逐个写入字段与内容，无回退（见.ai_changes/0.1/207五.2）。 */
static viola$lang$string *newStringFromUnits(const viola$lang$uint16 *data,
                                             viola$lang$uint64 length) {
    viola$lang$string *s = (viola$lang$string *)viola$malloc(sizeof(viola$lang$string));
    s->$refCount = 1;
    s->$parent = NULL;
    /* 运行期类型信息：(as T)的动态转换据此判别实际类型（见.ai_changes/0.1/216） */
    s->$$vtable = (viola$lang$ptr)&viola$lang$type$string$$tag;
    s->$dataStatic = 0;
    s->length = length;
    if (length > 0) {
        s->data = (viola$lang$uint16 *)viola$mallocArray(length, sizeof(viola$lang$uint16));
        memcpy(s->data, data, sizeof(viola$lang$uint16) * length);
    } else {
        s->data = NULL;
    }
    return s;
}

/* 单个UTF-16码元 -> 1码元字符串（json.vla的字符串解析用它构造\uXXXX转义的
   结果，含孤立代理；见文件头说明2）。 */
void viola$util$json$fromUnit(viola$lang$uint16 unit, viola$lang$string **result,
                              viola$threads$Listener *listener) {
    (void)listener;
    *result = newStringFromUnits(&unit, 1ULL);
}

/* 编译器生成的JSON包装体报错入口。message为UTF-8常量字符串；ValueError构造器会
   为message增加一份引用，故释放此处临时字符串后异常对象仍持有正文。调用方只在
   listener当前无异常时调用，避免覆盖正在传播的异常。 */
void viola$util$json$raiseValueError(viola$lang$ptr message,
                                     viola$threads$Listener *listener) {
    viola$lang$string *text;
    viola$lang$exception$ValueError *error = NULL;
    if (listener == NULL || listener->exception != NULL) {
        return;
    }
    text = viola$lang$string$fromCharString((const char *)message);
    viola$lang$exception$ValueError$__new__$_0(text, &error, listener);
    viola$lang$string$__del__$_0(text, listener);
    if (listener->exception == NULL && error != NULL) {
        listener->exception = (viola$lang$exception$Exception *)error;
    } else if (error != NULL) {
        viola$lang$exception$ValueError$__del__$_0(error, listener);
    }
}

/* ================= float64的最短往返repr（CPython repr口径） =================
 *
 * 输出形状与CPython的repr(float)/json.dumps对有限浮点数的写出逐字一致：
 *   - 整数值浮点带".0"（1.0、100.0、1000000000000000.0、-0.0）；
 *   - 定点/指数的切换与CPython repr一致：按decpt（小数点在有效数字串中的
 *     位置，value = 0.<digits> × 10^decpt）判别，decpt <= -4 或 decpt > 16
 *     时用指数形式（1e-05、1e+16、1.7976931348623157e+308），否则定点
 *     （0.0001、9999999999999998.0）；指数形带符号、至少两位数字（e+16）。
 *     注意指数形式**不**补".0"（CPython的repr(1e16)是'1e+16'）。
 *   - 有效数字位数取"能往返的最短位数"（1~17位）：从1位起用snprintf("%.*e")
 *     生成、strtod回读相等即为最短（与CPython的短repr算法同思路，见
 *     math.c的formatMathArgument的既有先例）。
 * nan/inf按CPython repr给"nan"/"inf"/"-inf"（JSON写出侧在Viola层先把它们
 * 换成NaN/Infinity/-Infinity，见json.vla的JsonFloat.toJson，本函数只兜底）。
 *
 * 为何由C实现：语言层没有printf/strtod入口，string.fromFloat的"%.15g"口径
 * 既非最短往返、也不含".0"/指数形状（见手册"字符串"一节）。
 */
void viola$util$json$formatFloat(viola$lang$float64 x, viola$lang$string **result,
                                 viola$threads$Listener *listener) {
    (void)listener;
    char digits[32];   /* 有效数字串（去掉小数点后），最多17位 */
    char buf[64];      /* 输出文本（ASCII） */
    viola$lang$uint16 units[64];
    viola$lang$uint64 length = 0;
    viola$lang$uint64 i;
    if (isnan(x)) {
        snprintf(buf, sizeof(buf), "nan");
    } else if (isinf(x)) {
        snprintf(buf, sizeof(buf), x < 0.0 ? "-inf" : "inf");
    } else if (x == 0.0) {
        /* -0.0在"=="下与0.0相等，须按符号位区分（CPython的repr(-0.0)是'-0.0'） */
        snprintf(buf, sizeof(buf), signbit(x) ? "-0.0" : "0.0");
    } else {
        double a = fabs(x);
        char tmp[64];
        int p;
        int nd = 0;
        int exp10 = 0;
        int decpt;
        int pos;
        /* 1) 最短位数的有效数字（%.*e的精度取p-1即p位有效数字） */
        for (p = 1; p <= 17; p++) {
            snprintf(tmp, sizeof(tmp), "%.*e", p - 1, a);
            if (strtod(tmp, NULL) == a) {
                break;
            }
        }
        if (p > 17) {
            p = 17;
            snprintf(tmp, sizeof(tmp), "%.16e", a);
        }
        /* 2) 从"d.dddde±XX"形状取出有效数字串与十进制指数 */
        for (i = 0; tmp[i] != '\0' && tmp[i] != 'e' && tmp[i] != 'E'; i++) {
            if (tmp[i] >= '0' && tmp[i] <= '9') {
                digits[nd++] = tmp[i];
            }
        }
        if (tmp[i] == 'e' || tmp[i] == 'E') {
            exp10 = (int)strtol(tmp + i + 1, NULL, 10);
        }
        digits[nd] = '\0';
        decpt = exp10 + 1;   /* value = 0.<digits> × 10^decpt */
        pos = 0;
        if (signbit(x)) {
            buf[pos++] = '-';
        }
        if (decpt <= -4 || decpt > 16) {
            /* 3a) 指数形式：d[.ddd]e±XX（指数带符号、至少两位；不补".0"） */
            int e = decpt - 1;
            int ev = e < 0 ? -e : e;
            buf[pos++] = digits[0];
            if (nd > 1) {
                buf[pos++] = '.';
                for (i = 1; (int)i < nd; i++) {
                    buf[pos++] = digits[i];
                }
            }
            buf[pos++] = 'e';
            buf[pos++] = e < 0 ? '-' : '+';
            if (ev >= 100) {
                buf[pos++] = (char)('0' + ev / 100);
                buf[pos++] = (char)('0' + (ev / 10) % 10);
                buf[pos++] = (char)('0' + ev % 10);
            } else {
                buf[pos++] = (char)('0' + ev / 10);
                buf[pos++] = (char)('0' + ev % 10);
            }
        } else if (decpt <= 0) {
            /* 3b) 定点、值小于1：0.000ddd（decpt个前导零） */
            buf[pos++] = '0';
            buf[pos++] = '.';
            for (i = 0; (int)i < -decpt; i++) {
                buf[pos++] = '0';
            }
            for (i = 0; (int)i < nd; i++) {
                buf[pos++] = digits[i];
            }
        } else if (decpt >= nd) {
            /* 3c) 定点、整数值：digits后补零再带".0" */
            for (i = 0; (int)i < nd; i++) {
                buf[pos++] = digits[i];
            }
            for (i = 0; (int)i < decpt - nd; i++) {
                buf[pos++] = '0';
            }
            buf[pos++] = '.';
            buf[pos++] = '0';
        } else {
            /* 3d) 定点、其余：小数点插在decpt处 */
            for (i = 0; (int)i < decpt; i++) {
                buf[pos++] = digits[i];
            }
            buf[pos++] = '.';
            for (i = decpt; (int)i < nd; i++) {
                buf[pos++] = digits[i];
            }
        }
        buf[pos] = '\0';
    }
    for (i = 0; buf[i] != '\0' && i < sizeof(units) / sizeof(units[0]); i++) {
        units[length++] = (viola$lang$uint16)buf[i];
    }
    *result = newStringFromUnits(units, length);
}
