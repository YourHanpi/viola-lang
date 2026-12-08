/* -*- coding: utf-8 -*-
 * Viola字符串运行库实现。
 *
 * 字符串内部使用UTF-16编码的uint16数组（与编译器的字符串字面量生成一致），
 * 对外（如文件读写、控制台）在UTF-8与UTF-16之间转换。
 */
#include "string.h"
#include "../io/encoding.h"

#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <float.h>
#include <errno.h>

/* ================= 空串单例与"NULL即空串" ================= */

/* string的零值是NULL（局部量/member/返回槽未赋值时的零值），而手册把null列为
   string的**合法值**、口径是空串（"`string`/数组/元组的空值（null）是合法值
   （即空串、空数组、空元组）"，见manual_zh.md的"访问修饰符"一节之前；数组的
   运行库入口同样按"NULL即空"实现）。故每个入口先把NULL的string参数归一为下面
   这个静态空串对象，之后按空串的既有逻辑执行——"读未赋值的字符串/条件分支里只
   有一条路径赋值/函数在某条路径上没写返回槽"这类形状（编译器的"使用未赋值的
   变量"检查是路径不敏感的，见.ai_changes/0.1/24二.8）于是按空串参与运算，而不是
   空指针解引用。

   该单例**永不释放**：$parent指向一个静态计数，析构只递减它、不free（与slice的
   "父计数"同一机制）。这样即使它被存进某个槽位、槽位释放时计数递减到0，析构
   也只动那个静态计数，不会free静态对象；data为NULL而length为0，正常路径不读它。 */
static viola$lang$uint32 viola$lang$string$emptyHolder = 1;
static viola$lang$string viola$lang$string$emptyObject = {
    1, (viola$lang$ptr)&viola$lang$string$emptyHolder,
    (viola$lang$ptr)&viola$lang$type$string$$tag, 0, NULL, 0
};
viola$lang$string *viola$lang$string$empty = &viola$lang$string$emptyObject;

/* ================= UTF-8 <-> UTF-16 ================= */

/* 单个UTF-8序列解码为码点。返回消耗的字节数（0表示非法）。 */
static int utf8Decode(const unsigned char *s, size_t len, uint32_t *codepoint) {
    if (len == 0) {
        return 0;
    }
    unsigned char c = s[0];
    if (c < 0x80) {
        *codepoint = c;
        return 1;
    }
    int n;
    uint32_t cp;
    if ((c & 0xE0) == 0xC0) {
        n = 2;
        cp = c & 0x1F;
    } else if ((c & 0xF0) == 0xE0) {
        n = 3;
        cp = c & 0x0F;
    } else if ((c & 0xF8) == 0xF0) {
        n = 4;
        cp = c & 0x07;
    } else {
        return 0;
    }
    if ((size_t)n > len) {
        return 0;
    }
    for (int i = 1; i < n; i++) {
        if ((s[i] & 0xC0) != 0x80) {
            return 0;
        }
        cp = (cp << 6) | (s[i] & 0x3F);
    }
    *codepoint = cp;
    return n;
}

static size_t utf8Encode(uint32_t cp, char *out) {
    if (cp < 0x80) {
        out[0] = (char)cp;
        return 1;
    }
    if (cp < 0x800) {
        out[0] = (char)(0xC0 | (cp >> 6));
        out[1] = (char)(0x80 | (cp & 0x3F));
        return 2;
    }
    if (cp < 0x10000) {
        out[0] = (char)(0xE0 | (cp >> 12));
        out[1] = (char)(0x80 | ((cp >> 6) & 0x3F));
        out[2] = (char)(0x80 | (cp & 0x3F));
        return 3;
    }
    out[0] = (char)(0xF0 | (cp >> 18));
    out[1] = (char)(0x80 | ((cp >> 12) & 0x3F));
    out[2] = (char)(0x80 | ((cp >> 6) & 0x3F));
    out[3] = (char)(0x80 | (cp & 0x3F));
    return 4;
}

/* ================= 对象构造与析构 ================= */

static viola$lang$string *newString(const uint16_t *data, uint64_t length) {
    /* 分配走OOM助手（失败即打印诊断并终止，不返回空指针），见.ai_changes/0.1/207五.2 */
    viola$lang$string *str = (viola$lang$string *)viola$malloc(sizeof(viola$lang$string));
    str->$refCount = 1;
    str->$parent = NULL;
    /* 运行期类型信息（偏移16）：(as T)的动态转换与形参类型检查据此判别实际
       类型（见.ai_changes/0.1/216） */
    str->$$vtable = (viola$lang$ptr)&viola$lang$type$string$$tag;
    str->length = length;
    /* data按值复制进堆，故不属于静态存储（见.ai_changes/0.1/205） */
    str->$dataStatic = 0;
    if (length > 0) {
        str->data = (uint16_t *)viola$mallocArray(length, sizeof(uint16_t));
        memcpy(str->data, data, sizeof(uint16_t) * length);
    } else {
        str->data = NULL;
    }
    return str;
}

/* 从src的start处取len个码元构造新字符串（本文件各处"取子串"的统一入口）。
   len为0时直接以NULL构造空串：src->data + start在src->data为NULL（空串的
   data即NULL）时是"NULL + 0"指针算术，属未定义行为——--O0（zig cc的Debug
   安全检查）下会以0xC000001D中止，见.ai_changes/0.1/207五.2。src->data为NULL
   而len非0不可能出现（data为NULL当且仅当length为0），此处的判定只为兜底。 */
static viola$lang$string *subString(const viola$lang$string *src, uint64_t start,
                                   uint64_t len) {
    if (len == 0 || src->data == NULL) {
        return newString(NULL, 0);
    }
    return newString(src->data + start, len);
}

/* 按UTF-8字节缓冲区构造字符串，长度为字节数（不依赖strlen，故可含U+0000）。
   解码失败（非法UTF-8）的字节按单码元原样收入，与原先的fromCharString一致。 */
viola$lang$string *viola$lang$string$fromCharStringN(const char *str, size_t len) {
    size_t utf16Len = 0;
    size_t pos = 0;
    while (pos < len) {
        uint32_t cp;
        int n = utf8Decode((const unsigned char *)str + pos, len - pos, &cp);
        if (n <= 0) {
            pos++;
            utf16Len++;
            continue;
        }
        pos += (size_t)n;
        utf16Len += (cp >= 0x10000) ? 2 : 1;
    }
    /* 分配走OOM助手（见.ai_changes/0.1/207五.2） */
    uint16_t *buf = utf16Len > 0 ? (uint16_t *)viola$mallocArray(utf16Len, sizeof(uint16_t)) : NULL;
    pos = 0;
    size_t i = 0;
    while (pos < len) {
        uint32_t cp;
        int n = utf8Decode((const unsigned char *)str + pos, len - pos, &cp);
        if (n <= 0) {
            buf[i++] = (uint16_t)(unsigned char)str[pos];
            pos++;
            continue;
        }
        pos += (size_t)n;
        if (cp >= 0x10000) {
            cp -= 0x10000;
            buf[i++] = (uint16_t)(0xD800 | (cp >> 10));
            buf[i++] = (uint16_t)(0xDC00 | (cp & 0x3FF));
        } else {
            buf[i++] = (uint16_t)cp;
        }
    }
    viola$lang$string *result = newString(buf, utf16Len);
    free(buf);
    return result;
}

/* 按C字符串构造（长度由strlen给出）。含U+0000的缓冲区必须用fromCharStringN：
   strlen会在第一个0字节处停下，读文件得到的字符串被截断
   （见.ai_changes/0.1/205）。 */
viola$lang$string *viola$lang$string$fromCharString(const char *str) {
    return viola$lang$string$fromCharStringN(str, strlen(str));
}

/* 按静态存储的UTF-16码元数组构造字符串，不复制数据（见.ai_changes/0.1/205）。
   编译器把字符串字面量的码元放在static数组里，每次求值只分配结构体本身，
   既省掉一次malloc与一次memcpy，也让函数体里不再内联巨大的复合字面量。
   数据必须保证在整个对象生命周期内可读（调用方传静态数组）；内容不得被
   写：多个对象可能共享同一份静态数据，写入会同时改到其它对象。 */
viola$lang$string *viola$lang$string$fromStaticData(const viola$lang$uint16 *data, size_t length) {
    /* 分配走OOM助手（见.ai_changes/0.1/207五.2） */
    viola$lang$string *str = (viola$lang$string *)viola$malloc(sizeof(viola$lang$string));
    str->$refCount = 1;
    str->$parent = NULL;
    str->$$vtable = (viola$lang$ptr)&viola$lang$type$string$$tag;
    str->length = length;
    str->data = length > 0 ? (viola$lang$uint16 *)data : NULL;
    str->$dataStatic = 1;
    return str;
}

/* 由拥有所有权的堆缓冲区构造字符串（见.ai_changes/0.1/263）：与fromStaticData
   相对，析构时释放data。length为0时释放传入的缓冲区（可能是NULL）。 */
viola$lang$string *viola$lang$string$fromOwnedData(viola$lang$uint16 *data, size_t length) {
    /* 分配走OOM助手（见.ai_changes/0.1/207五.2） */
    viola$lang$string *str = (viola$lang$string *)viola$malloc(sizeof(viola$lang$string));
    str->$refCount = 1;
    str->$parent = NULL;
    str->$$vtable = (viola$lang$ptr)&viola$lang$type$string$$tag;
    str->length = length;
    if (length == 0) {
        free(data);
        str->data = NULL;
    } else {
        str->data = data;
    }
    str->$dataStatic = 0;
    return str;
}

char *viola$lang$string$toCharString(const viola$lang$string *str) {
    str = VIOLA_STRING_NONNULL(str);
    size_t cap = (str->length + 1) * 4;
    /* 分配走OOM助手（见.ai_changes/0.1/207五.2） */
    char *out = (char *)viola$malloc(cap);
    size_t pos = 0;
    for (uint64_t i = 0; i < str->length; i++) {
        uint32_t cp = str->data[i];
        if (cp >= 0xD800 && cp <= 0xDBFF && i + 1 < str->length &&
            str->data[i + 1] >= 0xDC00 && str->data[i + 1] <= 0xDFFF) {
            cp = 0x10000 + ((cp - 0xD800) << 10) + (str->data[i + 1] - 0xDC00);
            i++;
        }
        char buf[4];
        size_t n = utf8Encode(cp, buf);
        if (pos + n + 1 > cap) {
            cap *= 2;
            /* 增长走OOM助手：原先失败后out为NULL、紧接着往NULL写（见.ai_changes/0.1/207五.2） */
            out = (char *)viola$realloc(out, cap);
        }
        memcpy(out + pos, buf, n);
        pos += n;
    }
    out[pos] = '\0';
    return out;
}

char *viola$lang$string$toDisplayCharString(const viola$lang$string *str) {
    if (str == viola$lang$string$empty) {
        /* NULL归一来的空串（见VIOLA_STRING_NONNULL与.ai_changes/0.1/235二.6）：
           报文中显示为<NULL>，与用户显式给出的空串（''）区分开。empty单例
           只由NULL归一出产（各处只把它当"NULL的替身"用、从不作为空串结果
           返回），故指针相等即"来自NULL"。文本按静态区常量整体复制，分配走
           OOM助手（与toCharString一致，见.ai_changes/0.1/207五.2）。 */
        static const char nullText[] = "<NULL>";
        char *out = (char *)viola$malloc(sizeof(nullText));
        memcpy(out, nullText, sizeof(nullText));
        return out;
    }
    return viola$lang$string$toCharString(str);
}

viola$lang$string *viola$lang$string$$array$decode(const char *str, const char *encoding) {
    /* 输入按UTF-8处理（encoding参数保留以兼容接口） */
    (void)encoding;
    return viola$lang$string$fromCharString(str);
}

void viola$lang$string$__new__$_0(viola$lang$ptr data, viola$lang$string **this,
                                  viola$threads$Listener *listener) {
    /* data为已有的uint16数组指针，长度未知时视为空（主要供内部使用） */
    (void)data;
    (void)listener;
    /* 分配走OOM助手（见.ai_changes/0.1/207五.2） */
    *this = (viola$lang$string *)viola$malloc(sizeof(viola$lang$string));
    (*this)->$refCount = 1;
    (*this)->$parent = NULL;
    (*this)->$$vtable = (viola$lang$ptr)&viola$lang$type$string$$tag;
    (*this)->length = 0;
    (*this)->data = NULL;
    (*this)->$dataStatic = 0;
}

void viola$lang$string$__del__$_0(viola$lang$string *_this, viola$threads$Listener *listener) {
    (void)listener;
    if (_this == NULL) {
        return;
    }
    if (_this->$refCount == 0) {
        if (_this->$parent) {
            viola$lang$uint32 *parentRefCount = (viola$lang$uint32 *)_this->$parent;
            (*parentRefCount)--;
        } else {
            /* 数据在静态区时不释放data——静态数组不属于堆（见.ai_changes/0.1/205） */
            if (!_this->$dataStatic) {
                free(_this->data);
            }
            free(_this);
        }
    }
}

/* ================= 基本操作 ================= */

void viola$lang$string$length$_0(viola$lang$string *_this, viola$lang$uint64 *result,
                                 viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    (void)listener;
    *result = _this->length;
}

void viola$lang$string$__add__$_0(viola$lang$string *_this, viola$lang$string *s,
                                  viola$lang$string **result, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    s = VIOLA_STRING_NONNULL(s);
    (void)listener;
    uint64_t len = _this->length + s->length;
    /* 分配走OOM助手（见.ai_changes/0.1/207五.2） */
    uint16_t *buf = len > 0 ? (uint16_t *)viola$mallocArray(len, sizeof(uint16_t)) : NULL;
    if (_this->length > 0) {
        memcpy(buf, _this->data, sizeof(uint16_t) * _this->length);
    }
    if (s->length > 0) {
        memcpy(buf + _this->length, s->data, sizeof(uint16_t) * s->length);
    }
    *result = newString(buf, len);
    free(buf);
}

void viola$lang$string$concat$_0(viola$lang$string *_this, viola$lang$string *s,
                                 viola$lang$string **result, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    s = VIOLA_STRING_NONNULL(s);
    viola$lang$string$__add__$_0(_this, s, result, listener);
}

void viola$lang$string$__mul__$_0(viola$lang$string *_this, viola$lang$uint64 times,
                                  viola$lang$string **result, viola$threads$Listener *listener) {
    /* 归一（见.ai_changes/0.1/236二.2的系统审计）：`s * n`由编译器解析到本入口
       （探针p4确认），此前只有repeat$_0归一；NULL接收者会在此崩溃（0xC0000374）。
       __rmul__$_0经本函数转发，故一并覆盖。 */
    _this = VIOLA_STRING_NONNULL(_this);
    (void)listener;
    /* 先判"长度 × 次数"的乘积回绕：回绕意味着算出的长度远小于下面要写的码元
       数（越界写），故与分配失败走同一条"打印诊断后立即终止"的路径
       （viola$outOfMemory）。原先长度直接相乘、分配后也不判NULL：实测
       "a" * 18446744073709551615u64 会以访问冲突（rc=3221225477）终止且stderr
       无任何诊断；"ab" * 9223372036854775808u64 更会把乘积回绕成0，随后在NULL
       缓冲区上memcpy。都违反手册"任何分配失败都打印viola: out of memory...
       后立即终止"的承诺（见.ai_changes/0.1/207五.2）。 */
    if (times != 0 && _this->length > UINT64_MAX / times) {
        viola$outOfMemory("viola$lang$string$__mul__$_0", "repeated string", (size_t)-1);
    }
    uint64_t len = _this->length * times;
    /* 分配走viola$mallocArray（元素数组助手，容量为len个uint16；失败不返回NULL） */
    uint16_t *buf = len > 0 ? (uint16_t *)viola$mallocArray(len, sizeof(uint16_t)) : NULL;
    /* 空串（或次数为0）时len为0、没有要复制的码元：此时**不能**按times转循环
       ——times可以是极大值（"" * 18446744073709551615u64），循环体虽不复制
       任何东西，循环本身却要转2^64次（实测挂死，2分钟超时），而CPython里
       "" * n恒为空串、立即返回。buf不为NULL时必有length > 0（乘积已判过回绕），
       故循环内的源指针、长度都有效（见.ai_changes/0.1/207五.2）。 */
    if (buf != NULL) {
        for (uint64_t t = 0; t < times; t++) {
            memcpy(buf + t * _this->length, _this->data, sizeof(uint16_t) * _this->length);
        }
    }
    *result = newString(buf, len);
    free(buf);
}

void viola$lang$string$repeat$_0(viola$lang$string *_this, viola$lang$uint64 times,
                                 viola$lang$string **result, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    viola$lang$string$__mul__$_0(_this, times, result, listener);
}

void viola$lang$string$__rmul__$_0(viola$lang$string *_this, viola$lang$uint64 times,
                                   viola$lang$string **result, viola$threads$Listener *listener) {
    viola$lang$string$__mul__$_0(_this, times, result, listener);
}

/* ================= 比较 ================= */

static int stringEquals(const viola$lang$string *a, const viola$lang$string *b) {
    if (a->length != b->length) {
        return 0;
    }
    for (uint64_t i = 0; i < a->length; i++) {
        if (a->data[i] != b->data[i]) {
            return 0;
        }
    }
    return 1;
}

/* 对外相等比较（供编译器生成的按参数名传参代码使用） */
int viola$lang$string$equals(const viola$lang$string *a, const viola$lang$string *b) {
    a = VIOLA_STRING_NONNULL(a);
    b = VIOLA_STRING_NONNULL(b);
    return stringEquals(a, b);
}

/* 取*index处的码点并让*index前进到下一个码点：高位代理（D800..DBFF）后面紧跟
   低位代理（DC00..DFFF）时合成一个码点（前进两个码元），否则按单个码元取值
   （前进一个码元）。非BMP字符在UTF-16里正是以代理对存放的，而CPython的字符串
   是码点序列：逐码元比较会让"😀"（码元D83D DE00）小于U+FFFF（码元FFFF），
   与CPython的码点口径相反（见.ai_changes/0.1/217一.18；同口径的合成见本文件
   toCharString对代理对的解码）。
   孤立的代理（无配对，如CESU-8字节读入的码元）按码元值处理，与CPython字符串里
   直接含孤立代理时的取值一致（同上）。例外是CESU-8读入的一对代理：本函数把它
   当成一个码点（即"以UTF-16数据为准"），而CPython里"chr(0xD83D)+chr(0xDC00)"
   是两个孤立代理、与U+1F600不相等——这条偏离只在这类"以两码元表示一个字符"
   的数据上出现（源码字面量与运行库的UTF-8→UTF-16转换都不会产生它），
   与本库"字符串内部是UTF-16"的总体口径一致。
   调用方须保证*index < str->length（此时data非NULL：data为NULL当且仅当
   length为0，见newString）。 */
static uint32_t stringNextCodePoint(const viola$lang$string *str, uint64_t *index) {
    uint32_t unit = str->data[*index];
    (*index)++;
    if (unit >= 0xD800 && unit <= 0xDBFF && *index < str->length &&
        str->data[*index] >= 0xDC00 && str->data[*index] <= 0xDFFF) {
        uint32_t code = 0x10000 + ((unit - 0xD800) << 10) + (str->data[*index] - 0xDC00);
        (*index)++;
        return code;
    }
    return unit;
}

/* 按码点比较两个字符串（CPython口径）：返回负数、0、正数。
   相等时返回0，且"码元序列相等"与"码点序列相等"等价（解码是一对一且可逆的），
   故__eq__/__ne__仍直接用stringEquals，本函数只服务四个顺序比较运算符。
   一方是另一方的前缀（或两串相等）时，长度短的一方更小。 */
static int stringCompare(const viola$lang$string *a, const viola$lang$string *b) {
    uint64_t i = 0;
    uint64_t j = 0;
    while (i < a->length && j < b->length) {
        uint32_t codeA = stringNextCodePoint(a, &i);
        uint32_t codeB = stringNextCodePoint(b, &j);
        if (codeA != codeB) {
            return codeA < codeB ? -1 : 1;
        }
    }
    /* 公共前缀已比完：还有码元的一方更长（两边同时耗尽时两串相等）。 */
    if (i < a->length) {
        return 1;
    }
    if (j < b->length) {
        return -1;
    }
    return 0;
}

void viola$lang$string$__eq__$_0(viola$lang$string *_this, viola$lang$string *s,
                                 viola$lang$bool *result, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    s = VIOLA_STRING_NONNULL(s);
    (void)listener;
    *result = stringEquals(_this, s);
}

void viola$lang$string$__ne__$_0(viola$lang$string *_this, viola$lang$string *s,
                                 viola$lang$bool *result, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    s = VIOLA_STRING_NONNULL(s);
    (void)listener;
    *result = !stringEquals(_this, s);
}

/* 四个顺序比较运算符：均按码点比较（stringCompare），与CPython一致。
   原先没有它们，字符串的<、>、<=、>=一律是编译错误（见.ai_changes/0.1/216二.8
   的答复"可以，但优先级低"、217一.18）。 */

void viola$lang$string$__ge__$_0(viola$lang$string *_this, viola$lang$string *s,
                                 viola$lang$bool *result, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    s = VIOLA_STRING_NONNULL(s);
    (void)listener;
    *result = stringCompare(_this, s) >= 0;
}

void viola$lang$string$__gt__$_0(viola$lang$string *_this, viola$lang$string *s,
                                 viola$lang$bool *result, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    s = VIOLA_STRING_NONNULL(s);
    (void)listener;
    *result = stringCompare(_this, s) > 0;
}

void viola$lang$string$__le__$_0(viola$lang$string *_this, viola$lang$string *s,
                                 viola$lang$bool *result, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    s = VIOLA_STRING_NONNULL(s);
    (void)listener;
    *result = stringCompare(_this, s) <= 0;
}

void viola$lang$string$__lt__$_0(viola$lang$string *_this, viola$lang$string *s,
                                 viola$lang$bool *result, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    s = VIOLA_STRING_NONNULL(s);
    (void)listener;
    *result = stringCompare(_this, s) < 0;
}

/* ================= 前缀/后缀 ================= */

static int stringStartsWith(const viola$lang$string *a, const viola$lang$string *prefix) {
    if (prefix->length > a->length) {
        return 0;
    }
    for (uint64_t i = 0; i < prefix->length; i++) {
        if (a->data[i] != prefix->data[i]) {
            return 0;
        }
    }
    return 1;
}

static int stringEndsWith(const viola$lang$string *a, const viola$lang$string *suffix) {
    if (suffix->length > a->length) {
        return 0;
    }
    uint64_t offset = a->length - suffix->length;
    for (uint64_t i = 0; i < suffix->length; i++) {
        if (a->data[offset + i] != suffix->data[i]) {
            return 0;
        }
    }
    return 1;
}

void viola$lang$string$startswith$_0(viola$lang$string *_this, viola$lang$string *s,
                                     viola$lang$bool *result, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    s = VIOLA_STRING_NONNULL(s);
    (void)listener;
    *result = stringStartsWith(_this, s);
}

void viola$lang$string$startsWith$_0(viola$lang$string *_this, viola$lang$string *s,
                                     viola$lang$bool *result, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    s = VIOLA_STRING_NONNULL(s);
    viola$lang$string$startswith$_0(_this, s, result, listener);
}

void viola$lang$string$endswith$_0(viola$lang$string *_this, viola$lang$string *s,
                                   viola$lang$bool *result, viola$threads$Listener *listener) {
    /* 归一（见.ai_changes/0.1/236二.2的系统审计）：与startsWith$_0同形——入口漏了
       这两行时，NULL接收者/NULL实参（null即空串）会在此直接解引用并崩溃
       （0xC0000374，探针p1/p2） */
    _this = VIOLA_STRING_NONNULL(_this);
    s = VIOLA_STRING_NONNULL(s);
    (void)listener;
    *result = stringEndsWith(_this, s);
}

void viola$lang$string$endsWith$_0(viola$lang$string *_this, viola$lang$string *s,
                                   viola$lang$bool *result, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    s = VIOLA_STRING_NONNULL(s);
    viola$lang$string$endswith$_0(_this, s, result, listener);
}

void viola$lang$string$isascii$_0(viola$lang$string *_this, viola$lang$bool *result,
                                  viola$threads$Listener *listener) {
    /* 归一（见.ai_changes/0.1/236二.2的系统审计）：入口漏了本行时NULL接收者崩溃
       （0xC0000374，探针p3） */
    _this = VIOLA_STRING_NONNULL(_this);
    (void)listener;
    for (uint64_t i = 0; i < _this->length; i++) {
        if (_this->data[i] > 0x7F) {
            *result = false;
            return;
        }
    }
    *result = true;
}

/* ================= 下标越界、切片范围与切片步长的上报（数组与字符串共用） ================= */

/* 释放一个局部持有的字符串：递减计数，归零则析构（见.ai_changes/0.1/190）。
   与exception.c中的同名助手（releaseString）同一语义，供本文件中手工管理的
   局部槽位使用。 */
static void releaseLocalString(viola$lang$string *str) {
    if (str != NULL && viola$lang$refcount_dec(&str->$refCount) == 0) {
        viola$lang$string$__del__$_0(str, NULL);
    }
}

/* 数组/字符串下标越界：构造viola.lang.exception.IndexError并上报到listener
   （见.ai_changes/0.1/227二.1）。index为用户书写的原始（有符号）下标，size为容器长度。
   报错文本给出书写值（见.ai_changes/0.1/206一.4(b)）：原先给出归一化后的无符号下标，
   a[-6]在长度为5的数组上报出18446744073709551615，对用户没有意义。文本的其余
   部分与原先一致，227轮只换类、未改文本。

   生成的数组方法（__getitem__$_0/__setitem__$_0）与字符串__getitem__($_0)在
   越界时调用本函数后立即返回；调用方在同步调用之后读取listener->exception，
   异常由此传播到Viola层的try/catch（越界检查由VIOLA_ARRAY_BOUNDS_CHECK控制，
   见.ai_changes/0.1/124）。

   原先exception.c另有一份归一化下标的viola$lang$exception$indexError，两者
   同族；改用本函数后那份已无调用者，故删除（见.ai_changes/0.1/206一.4(b)）。
   本函数接收原始有符号下标，故置于此（数组侧由生成的代码调用，字符串侧由本
   文件的__getitem__调用）。 */
void viola$lang$exception$indexErrorSigned(viola$lang$int64 index, viola$lang$uint64 size,
                                           viola$threads$Listener *listener) {
    char buffer[128];
    snprintf(buffer, sizeof(buffer), "array index out of range: %lld (size: %llu)",
             (long long)index, (unsigned long long)size);
    /* 构造、上报（后抛优先 + 上下文链，见lang/exception.c）与文本的释放都走
       运行库的按类别入口raiseKind；listener为NULL时它静默返回（调用方随即
       返回，不进行越界访问）。 */
    viola$lang$exception$raiseKind(listener, VIOLA$EXC_INDEX_ERROR, buffer);
}

/* 数组切片范围非法（归一化后start > stop，仅限步长为1的拼接赋值）：构造
   viola.lang.exception.ValueError并上报到listener（见.ai_changes/0.1/227二.1：
   与切片步长为0同类，是实参/范围的值不合法）。start/end为用户书写的原始
   （有符号）起止值，normalizedStart/normalizedEnd为归一化后的下标（见开发
   疑问记录206一.4(b)与208二.4）：原先只报归一化后的无符号值（a[-1:-3]在长度
   为5的数组上报出"start 4 > end 2"，而书写的-1并不大于-3，文本自相矛盾），
   改动后双写（"start -1→4 > end -3→2"）；书写值与归一化值相同的一侧不出现
   箭头，故a[3:1]仍报"start 3 > end 1"（与改动前的文本一致）。227轮只换类、
   未改文本。

   生成的切片赋值（__setitem__$_1）在归一化后start > stop时调用本函数后立即
   返回；该情形原先使长度计算的新长度按uint64下溢（size - (end - start)），
   随后的malloc通常失败并解引用空指针（见.ai_changes/0.1/129）。

   这一上报不受VIOLA_ARRAY_BOUNDS_CHECK控制（见.ai_changes/0.1/209）：非法范围是
   语言级语义错误，与"是否检查下标越界"无关，原先关闭检查时静默按"把[stop,
   start)这段重复一遍"计算（长度算式里的下溢被随后的加法抵消，结果长度恰好
   等于各循环实际写出的个数，既不报错也不越界），与步长为0的上报同一处理
   （见exception.c的sliceStepError）。 */
void viola$lang$exception$sliceErrorSigned(viola$lang$int64 start, viola$lang$int64 end,
                                           viola$lang$int64 normalizedStart,
                                           viola$lang$int64 normalizedEnd,
                                           viola$threads$Listener *listener) {
    char buffer[192];
    if (start != normalizedStart && end != normalizedEnd) {
        snprintf(buffer, sizeof(buffer),
                 "array slice range is invalid: start %lld→%lld > end %lld→%lld",
                 (long long)start, (long long)normalizedStart,
                 (long long)end, (long long)normalizedEnd);
    } else if (start != normalizedStart) {
        snprintf(buffer, sizeof(buffer),
                 "array slice range is invalid: start %lld→%lld > end %lld",
                 (long long)start, (long long)normalizedStart, (long long)end);
    } else if (end != normalizedEnd) {
        snprintf(buffer, sizeof(buffer),
                 "array slice range is invalid: start %lld > end %lld→%lld",
                 (long long)start, (long long)end, (long long)normalizedEnd);
    } else {
        snprintf(buffer, sizeof(buffer), "array slice range is invalid: start %lld > end %lld",
                 (long long)start, (long long)end);
    }
    /* 构造、上报（后抛优先 + 上下文链，见lang/exception.c）与文本的释放都走
       运行库的按类别入口raiseKind；listener为NULL时它静默返回（调用方随即
       返回，不进行非法范围的计算与分配）。 */
    viola$lang$exception$raiseKind(listener, VIOLA$EXC_VALUE_ERROR, buffer);
}

/* 扩展切片赋值（步长不为1）的新数组长度与目标下标个数不符：构造
   viola.lang.exception.ValueError并上报到listener（见.ai_changes/0.1/207五.11与
   227二.1）。步长不为1时，切片赋值按"逐位置替换"进行（与CPython的扩展切片赋值
   同口径），要求新数组的个数与目标下标的个数严格相等；个数不等时CPython抛
   ValueError，此处同样上报可捕获的语言级异常（文案与CPython的
   "attempt to assign sequence of size N to extended slice of size M"一致），
   而不是静默地按步长1拼接——那会得到完全不同的结果，且长度不一致时越界写。
   227轮只换类、未改文本。

   上报后调用方把接收者交给返回槽位（与范围非法的路径同形）：确定值优先于未初始
   化值，因为调用方的表达式求值可能有后续语句先于异常跳转执行。 */
void viola$lang$exception$sliceAssignSizeError(viola$lang$uint64 expected,
                                               viola$lang$uint64 actual,
                                               viola$threads$Listener *listener) {
    char buffer[160];
    snprintf(buffer, sizeof(buffer),
             "attempt to assign sequence of size %llu to extended slice of size %llu",
             (unsigned long long)actual, (unsigned long long)expected);
    /* 构造、上报（后抛优先 + 上下文链，见lang/exception.c）与文本的释放都走
       运行库的按类别入口raiseKind；listener为NULL时它静默返回（调用方随即
       返回，不做替换）。 */
    viola$lang$exception$raiseKind(listener, VIOLA$EXC_VALUE_ERROR, buffer);
}

/* ================= 索引与切片 ================= */

void viola$lang$string$__getitem__$_0(viola$lang$string *_this, viola$lang$int64 index,
                                      viola$lang$string **ch, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    (void)listener;
#if VIOLA_ARRAY_BOUNDS_CHECK
    /* 报错文本给出用户书写的原始下标（见.ai_changes/0.1/206一.4(b)）：下面的
       归一化会就地改写index，故先留一份原值 */
    viola$lang$int64 rawIndex = index;
#endif
    if (index < 0) {
        index += (viola$lang$int64)_this->length;
    }
    uint16_t buf[1];
    if (index < 0 || (uint64_t)index >= _this->length) {
#if VIOLA_ARRAY_BOUNDS_CHECK
        /* 越界读上报IndexError，报错文本给出用户书写的原始下标（见.ai_changes/0.1/206
           一.4(b)）：原先上报的是归一化后的无符号下标。上报后仍返回空串：调用方的
           表达式求值可能有后续语句先于异常跳转执行，结果不应是未初始化的值。 */
        viola$lang$exception$indexErrorSigned(rawIndex, _this->length, listener);
#endif
        *ch = newString(NULL, 0);
        return;
    }
    buf[0] = _this->data[index];
    *ch = newString(buf, 1);
}

void viola$lang$string$__getitem__$_1(viola$lang$string *_this, viola$lang$slice *s,
                                      viola$lang$string **result, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    /* 切片的null**不是合法空值**（见.ai_changes/0.1/238二.3的答复"应当抛异常"）：
       上报可捕获异常后**立即返回、不进行求值**（见.ai_changes/0.1/239，238.txt二.2
       的答复"如果切片是NULL，则不应进行求值，而是直接报错"）。返回槽位写NULL
       （调用方的守卫与析构都按零值处理），异常由语句末尾的同步路径（或异步的
       等待点）送出。改前裸NULL切片在本函数按s->step/s->hasStart解引用崩溃
       （实测SIGILL，探针p47）；238轮先归一到空切片算出确定值继续，本轮按答复
       改为直接返回。 */
    if (s == NULL) {
        viola$lang$exception$nullValueReport(
            listener, "null slice: cannot use a null slice as a subscript");
        *result = NULL;
        return;
    }
    /* 本函数与生成的数组__getitem__$_1（见symbol.py的_array_slice_bounds_text）
       是同一套语义，按CPython的PySlice_Unpack + PySlice_AdjustIndices实现：

       1. start/stop/step以SIZE_T存放，负值即其二补码：按有符号数还原；
       2. 下界/上界"是否被写出"由s->hasStart/s->hasEnd给出（struct
          viola$lang$slice，由编译器SliceRef写入）：省略的下界按步长取向
          （正步长取0、负步长取length-1），省略的上界正步长取length、
          负步长取-1（"第一个元素之前"）；
          原先以end==I_SIZE_MAX作"省略上界"的哨兵，与显式写-1在运行期完全
          同值而不可区分（s[:-1]曾被当成整串、s[-3:-1]曾得"def"），故改用
          字段判定（见.ai_changes/0.1/205）；没有hasStart时s[::-1]与s[0::-1]
          也完全同值，负步长因而曾一律上报（见.ai_changes/0.1/206一.5、208）；
       3. 写出的边界负值先加length、仍为负则截到步长方向的起点，超过上界则
          截到步长方向的终点（越界按边界截断、不报错，见.ai_changes/0.1/204五、
          205）；
       4. 命中下标的个数按步长方向计算，取出时以个数约束、以下标表达式逐个
          取（不按 i += step 递推：步长极大时递推会回绕）。 */
    int64_t step = (int64_t)s->step;
    int64_t length = (int64_t)_this->length;
    int64_t start = s->hasStart ? (int64_t)s->start : (step < 0 ? length - 1 : 0);
    int64_t stop = s->hasEnd ? (int64_t)s->end : (step < 0 ? -1 : length);
    if (s->hasStart) {
        if (start < 0) {
            start += length;
            if (start < 0) { start = step < 0 ? -1 : 0; }
        } else if (start >= length) {
            start = step < 0 ? length - 1 : length;
        }
    }
    if (s->hasEnd) {
        if (stop < 0) {
            stop += length;
            if (stop < 0) { stop = step < 0 ? -1 : 0; }
        } else if (stop >= length) {
            stop = step < 0 ? length - 1 : length;
        }
    }
    if (step == 0) {
        /* 步长为0无条件上报（见.ai_changes/0.1/135、208）：元素个数会除以0
           （UB），原先该检查受VIOLA_ARRAY_BOUNDS_CHECK控制，关闭检查时即
           除零。仍返回空串：确定值优先于未初始化值（见.ai_changes/0.1/204五）。 */
        viola$lang$exception$sliceStepError(0, listener);
        *result = newString(NULL, 0);
        return;
    }
    uint64_t stride = 0;
    uint64_t count = 0;
    int forward = step > 0 ? 1 : 0;
    if (forward) {
        stride = (uint64_t)step;
        count = start < stop ? (uint64_t)(stop - start - 1) / stride + 1 : 0;
    } else {
        /* |step|按"先加一、再取负、再补一"计算：step为INT64_MIN时直接取负会溢出 */
        stride = (uint64_t)(-(step + 1)) + 1;
        count = stop < start ? (uint64_t)(start - stop - 1) / stride + 1 : 0;
    }
    /* 分配走OOM助手（见.ai_changes/0.1/207五.2） */
    uint16_t *buf = count > 0 ? (uint16_t *)viola$mallocArray(count, sizeof(uint16_t)) : NULL;
    for (uint64_t j = 0; j < count; j++) {
        /* 第j个命中下标：正步长为start + j*stride、负步长为start - j*stride。
           j*stride不超过命中区间的跨度（小于length），故乘积与减法都不回绕
           （与生成的数组__getitem__$_1的同一循环一致，见.ai_changes/0.1/206一.5） */
        uint64_t index = (uint64_t)(forward ? start + (int64_t)(j * stride)
                                           : start - (int64_t)(j * stride));
        buf[j] = _this->data[index];
    }
    *result = newString(buf, count);
    free(buf);
}

void viola$lang$string$slice$_0(viola$lang$string *_this, viola$lang$int64 start,
                                viola$lang$int64 end, viola$lang$string **result,
                                viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    (void)listener;
    if (start < 0) {
        start += (viola$lang$int64)_this->length;
    }
    if (end < 0) {
        end += (viola$lang$int64)_this->length;
    }
    /* 负数归一化后仍可能越界：原先只夹紧end，start为负时
       newString(_this->data + start, ...)会从缓冲区之前读取
       （见.ai_changes/0.1/204五）。 */
    if (start < 0) {
        start = 0;
    }
    if (end > (viola$lang$int64)_this->length) {
        end = (viola$lang$int64)_this->length;
    }
    if (end <= start) {
        *result = newString(NULL, 0);
        return;
    }
    *result = subString(_this, start, (uint64_t)(end - start));
}

/* ================= 大小写 ================= */

static uint16_t toLowerChar(uint16_t c) {
    if (c >= 'A' && c <= 'Z') {
        return (uint16_t)(c + 32);
    }
    return c;
}

static uint16_t toUpperChar(uint16_t c) {
    if (c >= 'a' && c <= 'z') {
        return (uint16_t)(c - 32);
    }
    return c;
}

void viola$lang$string$lower$_0(viola$lang$string *_this, viola$lang$string **result,
                                viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    (void)listener;
    /* 分配走OOM助手（lower/upper/swapcase三处同，见.ai_changes/0.1/207五.2） */
    uint16_t *buf = _this->length > 0 ? (uint16_t *)viola$mallocArray(_this->length, sizeof(uint16_t)) : NULL;
    for (uint64_t i = 0; i < _this->length; i++) {
        buf[i] = toLowerChar(_this->data[i]);
    }
    *result = newString(buf, _this->length);
    free(buf);
}

void viola$lang$string$upper$_0(viola$lang$string *_this, viola$lang$string **result,
                                viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    (void)listener;
    uint16_t *buf = _this->length > 0 ? (uint16_t *)viola$mallocArray(_this->length, sizeof(uint16_t)) : NULL;
    for (uint64_t i = 0; i < _this->length; i++) {
        buf[i] = toUpperChar(_this->data[i]);
    }
    *result = newString(buf, _this->length);
    free(buf);
}

/* ================= 查找与替换 ================= */

static int64_t stringFind(const viola$lang$string *a, const viola$lang$string *needle,
                          uint64_t from) {
    if (needle->length == 0) {
        return (int64_t)from;
    }
    if (needle->length > a->length) {
        return -1;
    }
    for (uint64_t i = from; i + needle->length <= a->length; i++) {
        int match = 1;
        for (uint64_t j = 0; j < needle->length; j++) {
            if (a->data[i + j] != needle->data[j]) {
                match = 0;
                break;
            }
        }
        if (match) {
            return (int64_t)i;
        }
    }
    return -1;
}

void viola$lang$string$replace$_0(viola$lang$string *_this, viola$lang$string *old,
                                  viola$lang$string *new, viola$lang$string **result,
                                  viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    old = VIOLA_STRING_NONNULL(old);
    new = VIOLA_STRING_NONNULL(new);
    (void)listener;
    if (old->length == 0 || old->length > _this->length) {
        *result = newString(_this->data, _this->length);
        return;
    }
    /* 计算替换次数并构建结果 */
    uint64_t count = 0;
    int64_t pos = 0;
    while ((pos = stringFind(_this, old, (uint64_t)pos)) >= 0) {
        count++;
        pos += (int64_t)old->length;
    }
    uint64_t outLen = _this->length + count * (new->length - old->length);
    /* 分配走OOM助手（replace的另两处重载同，见.ai_changes/0.1/207五.2） */
    uint16_t *buf = outLen > 0 ? (uint16_t *)viola$mallocArray(outLen, sizeof(uint16_t)) : NULL;
    uint64_t src = 0;
    uint64_t dst = 0;
    while (src < _this->length) {
        if (src + old->length <= _this->length &&
            stringFind(_this, old, src) == (int64_t)src) {
            if (new->length > 0) {
                memcpy(buf + dst, new->data, sizeof(uint16_t) * new->length);
                dst += new->length;
            }
            src += old->length;
        } else {
            buf[dst++] = _this->data[src++];
        }
    }
    *result = newString(buf, dst);
    free(buf);
}

/* ================= 分割与连接 ================= */

/* 在[0, limit)内从右往左查找needle，返回最后一个匹配的起始索引，未找到返回-1。
   与后文的stringFindFrom（供find/count/replace用）的区别是允许重叠：命中后
   不从命中位置跳过needle的长度，而是逐位向左继续比较，故"aaa"找"aa"得1
   （stringFindFrom得0）。rsplit的"从右切分"与rfind/rindex用本函数
   （见.ai_changes/0.1/205）。
   limit为右边界（匹配整体须落在[0, limit)内，即i + needle->length <= limit）。 */
static int64_t stringLastFind(const viola$lang$string *a, const viola$lang$string *needle,
                              uint64_t limit) {
    if (needle->length == 0) {
        return limit <= a->length ? (int64_t)limit : (int64_t)a->length;
    }
    if (needle->length > limit || needle->length > a->length) {
        return -1;
    }
    /* i从limit - needle->length递减到0（i为0时也要比较，故用i-- > 0的形式） */
    for (uint64_t i = limit - needle->length + 1; i-- > 0;) {
        int match = 1;
        for (uint64_t j = 0; j < needle->length; j++) {
            if (a->data[i + j] != needle->data[j]) {
                match = 0;
                break;
            }
        }
        if (match) {
            return (int64_t)i;
        }
    }
    return -1;
}

static viola$lang$string$$array *newStringArray(void) {
    /* 分配走OOM助手（见.ai_changes/0.1/207五.2） */
    viola$lang$string$$array *arr = (viola$lang$string$$array *)viola$malloc(sizeof(viola$lang$string$$array));
    arr->$refCount = 1;
    arr->$parent = NULL;
    arr->$$vtable = (viola$lang$ptr)&viola$lang$string$$array$$tag;
    arr->data = NULL;
    arr->size = 0;
    return arr;
}

/* 空分隔符：与CPython一致抛viola.lang.exception.ValueError（见.ai_changes/0.1/
   206一.6(a)与227二.1）。
   原先split/rsplit把空分隔符当作"按逐个码元切分"（"abc".split("")得
   ["","a","b","c"]），而CPython对空分隔符一律抛ValueError（文案
   "empty separator"，空串的split("")也一样），用户已裁定按CPython的真实行为
   实现为可被catch的语言级异常；227轮起类也与CPython对齐（CPython 3.14实测：
   "abc".split("") -> ValueError("empty separator")）。构造、上报（后抛优先 +
   上下文链，见lang/exception.c）与文本的释放都走运行库的按类别入口raiseKind；
   listener为NULL时它静默返回（调用方仍会立即返回，不进行切分）。 */
static void emptySeparatorError(viola$threads$Listener *listener) {
    viola$lang$exception$raiseKind(listener, VIOLA$EXC_VALUE_ERROR, "empty separator");
}

void viola$lang$string$split$_0(viola$lang$string *_this, viola$lang$string *s,
                                viola$lang$string$$array **results,
                                viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    s = VIOLA_STRING_NONNULL(s);
    viola$lang$string$split$_1(_this, s, UINT64_MAX, results, listener);
}

void viola$lang$string$split$_1(viola$lang$string *_this, viola$lang$string *s,
                                viola$lang$uint64 maxsplit, viola$lang$string$$array **results,
                                viola$threads$Listener *listener) {
    /* 归一（见.ai_changes/0.1/236二.2的系统审计）：$_1是带maxsplit的公开入口，
       编译器对两实参形式直接调用它（split$_0只覆盖缺省maxsplit的形式）；
       入口漏了归一使NULL接收者/NULL分隔符崩溃（0xC0000374，探针p5）。
       NULL按空串参与，故NULL分隔符与显式空串一样走下面的ValueError。 */
    _this = VIOLA_STRING_NONNULL(_this);
    s = VIOLA_STRING_NONNULL(s);
    /* 空分隔符：抛异常，不进行切分（见emptySeparatorError与.ai_changes/0.1/206
       一.6(a)）。maxsplit不影响该判定，故在它被归一化之前先判。
       异常路径上仍给返回槽位一个确定的值——长度为0的空数组（既有约定见
       .ai_changes/0.1/124：越界读__getitem__$_0也返回确定的空串，理由同——
       调用方的表达式求值可能有后续语句先于异常跳转执行，槽位不应是未初始化的
       值）。该数组由调用方持有（构造时计数为1），与正常返回值的处理完全一致：
       调用方读到listener->exception后转入清理路径并释放本槽位，故此处不需要
       也不能再自行release（那会与清理路径重复释放）。 */
    if (s->length == 0) {
        emptySeparatorError(listener);
        *results = newStringArray();
        return;
    }
    /* -1（UINT64_MAX）表示不限制分割次数 */
    if (maxsplit == UINT64_MAX) {
        maxsplit = _this->length;
    }
    viola$lang$string$$array *arr = newStringArray();
    uint64_t cap = 8;
    /* 分配与扩容走OOM助手（见.ai_changes/0.1/207五.2） */
    arr->data = (viola$lang$string **)viola$mallocArray(cap, sizeof(viola$lang$string *));
    uint64_t start = 0;
    uint64_t splits = 0;
    /* 空分隔符已在上面返回，故下面只需看"位置i起是否为分隔符"：
       命中后跳过整个分隔符（i += s->length - 1，配合循环的i++） */
    for (uint64_t i = 0; i <= _this->length; i++) {
        int isSep = 0;
        if (i + s->length <= _this->length) {
            isSep = 1;
            for (uint64_t j = 0; j < s->length; j++) {
                if (_this->data[i + j] != s->data[j]) {
                    isSep = 0;
                    break;
                }
            }
        }
        if (isSep && splits < maxsplit) {
            if (arr->size >= cap) {
                cap *= 2;
                /* 扩容走OOM助手（见.ai_changes/0.1/207五.2） */
                arr->data = (viola$lang$string **)viola$realloc(arr->data,
                                                            sizeof(viola$lang$string *) * cap);
            }
            /* 取子串一律走subString助手：空元素或整串为空时start可能落在
               data为NULL的起点上，"NULL + offset"是未定义行为（--O0下会
               中止，见.ai_changes/0.1/207五.2） */
            arr->data[arr->size++] = subString(_this, start, i - start);
            start = i + s->length;
            splits++;
            i += s->length - 1;
        }
    }
    if (arr->size >= cap) {
        cap++;
        arr->data = (viola$lang$string **)viola$realloc(arr->data, sizeof(viola$lang$string *) * cap);
    }
    arr->data[arr->size++] = subString(_this, start, _this->length - start);
    *results = arr;
}

void viola$lang$string$rsplit$_0(viola$lang$string *_this, viola$lang$string *s,
                                 viola$lang$string$$array **results,
                                 viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    s = VIOLA_STRING_NONNULL(s);
    viola$lang$string$rsplit$_1(_this, s, UINT64_MAX, results, listener);
}

void viola$lang$string$rsplit$_1(viola$lang$string *_this, viola$lang$string *s,
                                 viola$lang$uint64 maxsplit, viola$lang$string$$array **results,
                                 viola$threads$Listener *listener) {
    /* 归一（见.ai_changes/0.1/236二.2的系统审计）：与split$_1同因——带maxsplit的
       公开入口此前未归一，NULL接收者/NULL分隔符崩溃（0xC0000374，探针p6） */
    _this = VIOLA_STRING_NONNULL(_this);
    s = VIOLA_STRING_NONNULL(s);
    /* 空分隔符：与split同一处理（抛异常、返回槽位给空数组），故转发给split$_1，
       使这条判定与上报只有一处，见emptySeparatorError与.ai_changes/0.1/206一.6(a)。
       listener在本路径上确实被用到（传给split$_1），故无需(void)listener */
    if (s->length == 0) {
        viola$lang$string$split$_1(_this, s, maxsplit, results, listener);
        return;
    }
    if (maxsplit == UINT64_MAX) {
        maxsplit = _this->length;
    }
    /* 从右往左切最多maxsplit次：每一轮在当前剩余前缀[0, limit)里找最后一个
       （允许重叠的）匹配位置，在该处切一刀，再在其左侧继续找。
       原先预先把所有分隔位置按"非重叠"方式从左扫出、取末尾若干个，自重叠的
       分隔符会切错位置（"aaa".rsplit("aa", 1)得["","a"]而非["a",""]，
       见.ai_changes/0.1/205）。 */
    uint64_t maxCuts = maxsplit < _this->length ? maxsplit : _this->length;
    /* 分配走OOM助手（见.ai_changes/0.1/207五.2） */
    uint64_t *cutPos = maxCuts > 0 ? (uint64_t *)viola$mallocArray(maxCuts, sizeof(uint64_t)) : NULL;
    uint64_t cutCount = 0;
    uint64_t limit = _this->length;
    while (cutCount < maxsplit && s->length <= limit) {
        int64_t hit = stringLastFind(_this, s, limit);
        if (hit < 0) {
            break;
        }
        cutPos[cutCount++] = (uint64_t)hit;
        limit = (uint64_t)hit;
    }
    /* 切分点自右向左存放，构建结果时倒序取用即为从左到右 */
    viola$lang$string$$array *arr = newStringArray();
    arr->data = (viola$lang$string **)viola$mallocArray(cutCount + 1, sizeof(viola$lang$string *));
    uint64_t start = 0;
    for (uint64_t k = cutCount; k-- > 0;) {
        uint64_t idx = cutPos[k];
        /* 取子串走subString助手（同上：避免空串data为NULL时的"NULL + offset"，
           见.ai_changes/0.1/207五.2） */
        arr->data[arr->size++] = subString(_this, start, idx - start);
        start = idx + s->length;
    }
    arr->data[arr->size++] = subString(_this, start, _this->length - start);
    free(cutPos);
    *results = arr;
}

void viola$lang$string$join$_0(viola$lang$string *_this, viola$lang$string$$array *s,
                               viola$lang$string **result, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    (void)listener;
    /* 数组本身为NULL（数组的零值，即空数组）：结果为空串。235轮只归一了元素，
       数组为零值时 s->size 这一处先崩（见.ai_changes/0.1/236二.2的系统审计，探针p7） */
    if (s == NULL) {
        *result = newString(NULL, 0);
        return;
    }
    /* 元素按"NULL即空串"归一（见.ai_changes/0.1/235五.4）：数组元素可以是零值
       （条件分支里未赋值的字符串变量），原先直接解引用会崩溃0xC0000374。
       与os/path.c的join（逐元素已归一）口径一致 */
    uint64_t totalLen = 0;
    for (uint64_t i = 0; i < s->size; i++) {
        totalLen += VIOLA_STRING_NONNULL(s->data[i])->length;
        if (i + 1 < s->size) {
            totalLen += _this->length;
        }
    }
    /* 分配走OOM助手（见.ai_changes/0.1/207五.2） */
    uint16_t *buf = totalLen > 0 ? (uint16_t *)viola$mallocArray(totalLen, sizeof(uint16_t)) : NULL;
    uint64_t pos = 0;
    for (uint64_t i = 0; i < s->size; i++) {
        const viola$lang$string *elem = VIOLA_STRING_NONNULL(s->data[i]);
        if (elem->length > 0) {
            memcpy(buf + pos, elem->data, sizeof(uint16_t) * elem->length);
            pos += elem->length;
        }
        if (i + 1 < s->size && _this->length > 0) {
            memcpy(buf + pos, _this->data, sizeof(uint16_t) * _this->length);
            pos += _this->length;
        }
    }
    *result = newString(buf, totalLen);
    free(buf);
}

void viola$lang$string$unicode$_0(viola$lang$string *_this, viola$lang$uint16$$array **result,
                                  viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    (void)listener;
    /* 分配走OOM助手（见.ai_changes/0.1/207五.2） */
    viola$lang$uint16$$array *arr = (viola$lang$uint16$$array *)viola$malloc(sizeof(viola$lang$uint16$$array));
    arr->$refCount = 1;
    arr->$parent = NULL;
    arr->$$vtable = (viola$lang$ptr)&viola$lang$uint16$$array$$tag;
    arr->size = _this->length;
    arr->data = _this->length > 0 ? (viola$lang$uint16 *)viola$mallocArray(_this->length, sizeof(viola$lang$uint16)) : NULL;
    if (_this->length > 0) {
        memcpy(arr->data, _this->data, sizeof(viola$lang$uint16) * _this->length);
    }
    *result = arr;
}

/* ================= 0.1新增：查找与统计 ================= */

/* 从from位置起查找子串（from可超出长度）。返回索引，未找到返回-1。 */
static int64_t stringFindFrom(const viola$lang$string *a, const viola$lang$string *needle,
                              uint64_t from) {
    if (needle->length == 0) {
        return from <= a->length ? (int64_t)from : -1;
    }
    if (needle->length > a->length) {
        return -1;
    }
    for (uint64_t i = from; i + needle->length <= a->length; i++) {
        int match = 1;
        for (uint64_t j = 0; j < needle->length; j++) {
            if (a->data[i + j] != needle->data[j]) {
                match = 0;
                break;
            }
        }
        if (match) {
            return (int64_t)i;
        }
    }
    return -1;
}

static uint32_t findResult(int64_t pos) {
    /* 未找到时返回UINT32_MAX（对应Python的-1，uint32无法表示负数） */
    return pos < 0 ? UINT32_MAX : (uint32_t)pos;
}

/* count(sub) -> uint32：统计sub非重叠出现的次数 */
void viola$lang$string$count$_0(viola$lang$string *_this, viola$lang$string *sub,
                                viola$lang$uint32 *result, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    sub = VIOLA_STRING_NONNULL(sub);
    (void)listener;
    uint32_t count = 0;
    if (sub->length == 0) {
        /* 空子串：长度为length+1 */
        *result = (viola$lang$uint32)_this->length + 1;
        return;
    }
    uint64_t pos = 0;
    while (pos + sub->length <= _this->length) {
        if (stringFindFrom(_this, sub, pos) == (int64_t)pos) {
            count++;
            pos += sub->length;
        } else {
            pos++;
        }
    }
    *result = count;
}

/* find(sub) -> uint32：返回sub首次出现的索引，未找到返回UINT32_MAX */
void viola$lang$string$find$_0(viola$lang$string *_this, viola$lang$string *sub,
                               viola$lang$uint32 *result, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    sub = VIOLA_STRING_NONNULL(sub);
    (void)listener;
    *result = findResult(stringFindFrom(_this, sub, 0));
}

/* rfind(sub) -> uint32：返回sub最后一次出现的索引，未找到返回UINT32_MAX */
void viola$lang$string$rfind$_0(viola$lang$string *_this, viola$lang$string *sub,
                                viola$lang$uint32 *result, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    sub = VIOLA_STRING_NONNULL(sub);
    (void)listener;
    /* 空子串：最后一次出现的位置在末尾之后（python口径，与原先的实现一致） */
    if (sub->length == 0) {
        *result = (viola$lang$uint32)_this->length;
        return;
    }
    /* 从右往左逐位扫描（允许重叠），命中即返回。原先以stringFindFrom从命中位置
       跳过sub->length继续向前扫，只能得到"非重叠意义下最后一次出现"，与lang.vla
       与手册的"最后一次出现"不符（见.ai_changes/0.1/205）。 */
    *result = findResult(stringLastFind(_this, sub, _this->length));
}

/* index(sub) -> uint32：与find一致（0.1未实现异常，未找到返回UINT32_MAX） */
void viola$lang$string$index$_0(viola$lang$string *_this, viola$lang$string *sub,
                                viola$lang$uint32 *result, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    sub = VIOLA_STRING_NONNULL(sub);
    viola$lang$string$find$_0(_this, sub, result, listener);
}

/* rindex(sub) -> uint32：与rfind一致 */
void viola$lang$string$rindex$_0(viola$lang$string *_this, viola$lang$string *sub,
                                 viola$lang$uint32 *result, viola$threads$Listener *listener) {
    viola$lang$string$rfind$_0(_this, sub, result, listener);
}

/* ================= 0.1新增：数值转换（223轮重写，见.ai_changes/0.1/223二.14） =================

   用户答复（222.txt二.14的"↑"）："可以改为抛异常。考虑补加示例"。
   原先按C库的strtoll/strtod口径"原谅式"解析，有三种**静默给错值**的形状：
     ① 允许前缀解析（"42abc".int()==42、"3.5abc".float()==3.5）；
     ② 解析不出数字时给0（"abc".int()==0、"".float()==0.0）；
     ③ int64溢出**饱和**到LLONG_MAX/LLONG_MIN（"99999999999999999999999".int()）。
   现在改成CPython int()/float()的语法：整个字符串必须是一个合法的数字字面量
   （前后可有空白），否则抛可被catch的Exception（文案与CPython的ValueError一致）；
   溢出抛viola.lang.exception.OverflowError（与viola.math整数族同一口径，
   见math.c的raiseOverflowError）。
   改用自写扫描器而不是strtoll/strtod的原因：C库的解析接受"0x10"（strtoll按
   十六进制前缀、strtod按C99十六进制浮点），也接受部分消耗，还与"下划线"、
   Unicode十进制数字等CPython规则无关。 */
/* 整数解析溢出的异常类型（viola.lang.exception.OverflowError，见lang/exception.vla）：
   与viola.math的整数族同一口径（见math.c的raiseOverflowError：该类由编译器生成，
   这里只引用它的虚表——编译器与运行库之间既有的接口；对象用Exception的构造路径
   建好后把$$vtable换成这个虚表，catch即按虚表精确匹配）。 */
extern viola$dynamic$ClassTypeInfo viola$lang$exception$OverflowError$$vtable;

/* 空白：与库的isspace/trim默认集合同一集合（ASCII六个字符，见本文件isspace）。
   CPython的int()/float()按str.strip()口径还认Unicode空白（实测int("1\xa0")==1、
   float("　1")==1.0），本库有意保留这一处偏离（见报告"有意保留"）。 */
static int isSpaceUnit(uint16_t c) {
    return c == ' ' || c == '\t' || c == '\n' || c == '\r' || c == '\v' || c == '\f';
}

/* 单个码元的数值：0~9、a~z/A~Z（10~35），以及本库isUnicodeDigit覆盖的4个Unicode
   十进制数字区段（给0~9，与CPython的Py_UNICODE_TODECIMAL在这些区段上一致）。
   区段之外的Unicode十进制数字（Unicode比这4段多）本库不认——与isdecimal/isnumeric
   的既有覆盖范围一致（见报告"有意保留"）。不是数字/字母时返回-1。 */
static int digitUnitValue(uint16_t c) {
    if (c >= '0' && c <= '9') {
        return c - '0';
    }
    if (c >= 'a' && c <= 'z') {
        return c - 'a' + 10;
    }
    if (c >= 'A' && c <= 'Z') {
        return c - 'A' + 10;
    }
    if (c >= 0x0660 && c <= 0x0669) {
        return c - 0x0660;
    }
    if (c >= 0x06F0 && c <= 0x06F9) {
        return c - 0x06F0;
    }
    if (c >= 0x0966 && c <= 0x096F) {
        return c - 0x0966;
    }
    if (c >= 0xFF10 && c <= 0xFF19) {
        return c - 0xFF10;
    }
    return -1;
}

/* 构造viola.lang.exception.ValueError并上报（见.ai_changes/0.1/227二.1；与
   indexErrorSigned等同一套做法，只是类按CPython选）：int()/float()的非法字面量
   与非法base在CPython里都是ValueError（3.14实测：int("42abc") ->
   ValueError("invalid literal for int() with base 10: '42abc'")、
   int("10", 1) -> ValueError("int() base must be >= 2 and <= 36, or 0")）。
   文本未变。构造、上报（后抛优先 + 上下文链，见lang/exception.c）与文本的释放
   都走运行库的按类别入口raiseKind；listener为NULL时它静默返回（调用方仍会
   立即返回确定值）。 */
static void raiseConversionError(viola$threads$Listener *listener, const char *message) {
    viola$lang$exception$raiseKind(listener, VIOLA$EXC_VALUE_ERROR, message);
}

/* ========= 异常报文里的"字面量repr"（.ai_changes/0.1/247的D5） =========
   CPython的int()/float()在失败消息里放的是repr(字面量)：含单引号且不含
   双引号时改用双引号；控制字符、NUL、非打印字符按\xNN/\uNNNN/\UNNNNNNNN
   转义；孤立代理按\uXXXX转义。本库原先用'%s'原样嵌入（含NUL时还被strlen
   截断，丢掉NUL之后的内容）。下面按该口径生成**带引号的完整表示**，调用方
   的格式串相应改成"%s"。
   300字节级别的截断是既有口径（超长用户输入不应让报文无限长，见开发疑问
   记录236），截断按完整的转义单元进行，不会切在多字节字符/转义序列中间。
   可打印性按常见Unicode区段近似（Cc/Cf/Cs/Zs/Zl/Zp）；字符串是UTF-16码元
   序列，代理对在这里解码为码点。 */

static int reprIsPrintable(uint32_t cp) {
    if (cp < 0x20u || (cp >= 0x7Fu && cp <= 0xA0u)) {
        return 0; /* C0控制字符、DEL、C1控制字符、NBSP */
    }
    if (cp >= 0xD800u && cp <= 0xDFFFu) {
        return 0; /* 孤立代理 */
    }
    /* Zs/Zl/Zp（空格U+0020除外，CPython的repr对它们转义） */
    if (cp == 0x1680u || (cp >= 0x2000u && cp <= 0x200Au) || cp == 0x2028u ||
        cp == 0x2029u || cp == 0x202Fu || cp == 0x205Fu || cp == 0x3000u) {
        return 0;
    }
    /* 常见Cf（格式字符） */
    if (cp == 0x00ADu || cp == 0x061Cu || cp == 0x180Eu ||
        (cp >= 0x200Bu && cp <= 0x200Fu) || (cp >= 0x202Au && cp <= 0x202Eu) ||
        (cp >= 0x2060u && cp <= 0x2064u) || (cp >= 0x2066u && cp <= 0x206Fu) ||
        cp == 0xFEFFu || (cp >= 0xFFF9u && cp <= 0xFFFBu)) {
        return 0;
    }
    return 1;
}

/* 把码点按UTF-8编码进out（repr里原样输出的可打印字符），返回字节数。 */
static size_t reprUtf8Encode(uint32_t cp, char out[4]) {
    if (cp < 0x80u) {
        out[0] = (char)cp;
        return 1;
    }
    if (cp < 0x800u) {
        out[0] = (char)(0xC0u | (cp >> 6));
        out[1] = (char)(0x80u | (cp & 0x3Fu));
        return 2;
    }
    if (cp < 0x10000u) {
        out[0] = (char)(0xE0u | (cp >> 12));
        out[1] = (char)(0x80u | ((cp >> 6) & 0x3Fu));
        out[2] = (char)(0x80u | (cp & 0x3Fu));
        return 3;
    }
    out[0] = (char)(0xF0u | (cp >> 18));
    out[1] = (char)(0x80u | ((cp >> 12) & 0x3Fu));
    out[2] = (char)(0x80u | ((cp >> 6) & 0x3Fu));
    out[3] = (char)(0x80u | (cp & 0x3Fu));
    return 4;
}

typedef struct {
    char *buffer;
    size_t size;
    size_t length;
    int truncated;
} violaReprWriter;

/* 追加一段已转义好的文本；始终为"..."、右引号与NUL预留5字节，
   保证截断时还能追加省略号（既有口径：超长字面量截断加"..."）。 */
static void reprAppend(violaReprWriter *w, const char *text, size_t length) {
    if (w->length + length + 5 > w->size) {
        w->truncated = 1;
        return;
    }
    memcpy(w->buffer + w->length, text, length);
    w->length += length;
}

static void reprAppendHex(violaReprWriter *w, const char *prefix, uint32_t value,
                          int digits) {
    static const char hex[] = "0123456789abcdef";
    char token[16];
    size_t prefixLength = strlen(prefix);
    int k;
    memcpy(token, prefix, prefixLength);
    for (k = 0; k < digits; k++) {
        int shift = 4 * (digits - 1 - k);
        token[prefixLength + (size_t)k] = hex[(value >> shift) & 0xFu];
    }
    reprAppend(w, token, prefixLength + (size_t)digits);
}

/* 把字面量文本生成CPython repr样式的带引号表示，最多size字节；
   超长时在完整转义单元边界截断并加"..."（既有口径）。 */
static void literalPrefixUtf8(const viola$lang$string *text, char *buffer, size_t size) {
    violaReprWriter w;
    viola$lang$uint64 i = 0;
    int hasSingle = 0;
    int hasDouble = 0;
    char quote;
    if (size < 4) {
        if (size > 0) {
            buffer[0] = '\0';
        }
        return;
    }
    w.buffer = buffer;
    w.size = size;
    w.length = 0;
    w.truncated = 0;
    if (text == NULL || text == viola$lang$string$empty) {
        /* NULL（零值）来源的显示口径与改前一致（<NULL>，带引号）。
           注意`int$_0`/`float$_0`在入口已把NULL归一成empty单例
           （VIOLA_STRING_NONNULL），故empty同样要按"来自NULL"显示；
           改前这里只判NULL，NULL来源的int()/float()报文因此退化成''，
           与显式空串无法区分（edge_cases的null string检查发现）。 */
        /* 长度是8（前后各一个单引号）；改前写7会丢掉收尾的引号 */
        reprAppend(&w, "'<NULL>'", 8);
        buffer[w.length] = '\0';
        return;
    }
    for (i = 0; i < text->length; i++) {
        if (text->data[i] == (viola$lang$uint16)0x27) {
            hasSingle = 1;
        }
        if (text->data[i] == (viola$lang$uint16)0x22) {
            hasDouble = 1;
        }
    }
    /* CPython的引号选择：含单引号且不含双引号时用双引号，否则用单引号 */
    quote = (hasSingle && !hasDouble) ? '"' : '\'';
    reprAppend(&w, &quote, 1);
    i = 0;
    while (i < text->length) {
        uint32_t cp = text->data[i];
        viola$lang$uint64 width = 1;
        if (w.truncated) {
            break;
        }
        if (cp >= 0xD800u && cp <= 0xDBFFu && i + 1 < text->length &&
            text->data[i + 1] >= 0xDC00u && text->data[i + 1] <= 0xDFFFu) {
            cp = 0x10000u + ((cp - 0xD800u) << 10) +
                 (text->data[i + 1] - 0xDC00u);
            width = 2;
        }
        if (cp == (uint32_t)(unsigned char)quote) {
            char token[2];
            token[0] = '\\';
            token[1] = (char)cp;
            reprAppend(&w, token, 2);
        } else if (cp == (uint32_t)'\\') {
            reprAppend(&w, "\\\\", 2);
        } else if (cp == (uint32_t)'\n') {
            reprAppend(&w, "\\n", 2);
        } else if (cp == (uint32_t)'\r') {
            reprAppend(&w, "\\r", 2);
        } else if (cp == (uint32_t)'\t') {
            reprAppend(&w, "\\t", 2);
        } else if (!reprIsPrintable(cp)) {
            if (cp <= 0xFFu) {
                reprAppendHex(&w, "\\x", cp, 2);
            } else if (cp <= 0xFFFFu) {
                reprAppendHex(&w, "\\u", cp, 4);
            } else {
                reprAppendHex(&w, "\\U", cp, 8);
            }
        } else {
            char utf8[4];
            size_t encoded = reprUtf8Encode(cp, utf8);
            reprAppend(&w, utf8, encoded);
        }
        i += width;
    }
    if (w.truncated && w.length + 3 + 2 <= w.size) {
        memcpy(w.buffer + w.length, "...", 3);
        w.length += 3;
    }
    w.buffer[w.length++] = quote;
    w.buffer[w.length] = '\0';
}

/* 整数解析溢出：与math.c的raiseOverflowError同一形状（文本形如
   "string.int: int('9223372036854775808') overflows int64"——
   函数名 + 实参 + 返回类型；带base时实参写作int('<文本>', <base>)）。 */
static void raiseIntOverflow(viola$threads$Listener *listener, const viola$lang$string *text,
                             int base) {
    char buffer[320];
    char literal[192];
    viola$lang$string *message = NULL;
    viola$lang$exception$Exception *exc = NULL;
    literalPrefixUtf8(text, literal, sizeof(literal));
    if (base == 10) {
        snprintf(buffer, sizeof(buffer), "string.int: int(%s) overflows int64", literal);
    } else {
        snprintf(buffer, sizeof(buffer), "string.int: int(%s, %d) overflows int64", literal,
                 base);
    }
    if (listener == NULL) {
        return;
    }
    message = viola$lang$string$fromCharString(buffer);
    viola$lang$exception$Exception$__new__$_0(message, &exc, listener);
    /* 构造已retain该message：局部槽位不再持有，释放之，否则只增不减而泄漏
       （见.ai_changes/0.1/190） */
    releaseLocalString(message);
    /* 换成具体的溢出类型（与math.c的raiseOverflowError同一做法，见该函数上方
       关于$$vtable的说明）：必须在raise之前 */
    if (exc != NULL) {
        exc->$$vtable = (void *)&viola$lang$exception$OverflowError$$vtable;
    }
    viola$lang$exception$raise(listener, exc);
}

/* 整数的"非法字面量"上报：文案与CPython的ValueError一致
   （"invalid literal for int() with base 10: '42abc'"）。 */
static void raiseInvalidIntegerLiteral(viola$threads$Listener *listener,
                                       const viola$lang$string *text, int base) {
    char buffer[320];
    char literal[192];
    literalPrefixUtf8(text, literal, sizeof(literal));
    snprintf(buffer, sizeof(buffer), "invalid literal for int() with base %d: %s", base,
             literal);
    raiseConversionError(listener, buffer);
}

/* 整数解析（语法与CPython的PyLong_FromString一致，见报告里的参考表）：
     [空白] [符号] [前缀] 数字 [空白]，数字之间允许下划线（且只允许夹在数字之间，
     或紧跟在前缀之后——CPython实测"0x_1f"合法而"_1"/"1_"/"1__0"/"0_x1"非法）。
   base==0时按前缀0x/0o/0b自动定基数（无前缀则十进制，且**前导0只允许全0**：
   "0"/"00"/"0_0"合法、"01"/"017"非法，与CPython一致）；base∈2..36时前缀必须
   与基数匹配（"0x10".int(16)、"0b101".int(2)；"0o17".int(16)非法）。
   成功返回1；失败返回0，*overflow区分"真值超出int64"与"非法字面量"。 */
static int parseIntegerText(const viola$lang$string *text, int base, viola$lang$int64 *value,
                            int *overflow) {
    const uint16_t *d = text->data;
    viola$lang$uint64 i = 0;
    viola$lang$uint64 end = text->length;
    int negative = 0;
    int effectiveBase = base;
    int sawPrefix = 0;
    int zeroOnly = 0;
    int prevIsDigit = 0;
    viola$lang$uint64 prefixEnd = 0;
    viola$lang$uint64 digits = 0;
    viola$lang$uint64 acc = 0;

    *overflow = 0;
    while (i < end && isSpaceUnit(d[i])) {
        i++;
    }
    while (end > i && isSpaceUnit(d[end - 1])) {
        end--;
    }
    if (i >= end) {
        return 0; /* 空串或只有空白 */
    }
    if (d[i] == '+' || d[i] == '-') {
        negative = d[i] == '-';
        i++;
    }
    /* 基数与前缀 */
    if (effectiveBase == 0) {
        effectiveBase = 10;
        /* 前导"0"按十进制数字的值判定（见.ai_changes/0.1/247的D6）：CPython先把
           Unicode十进制数字归一到ASCII再做base=0的字面量判断，故全角/阿拉伯
           数字的"0"同样触发"无前缀时只允许全0"的规则——"０１２３"（→"0123"）
           与"٠١"（→"01"）都非法，而"٣٤٥"（→"345"）合法；"０x1f"（→"0x1f"）
           仍按十六进制前缀接受。 */
        if (i < end && digitUnitValue(d[i]) == 0) {
            if (i + 1 < end && (d[i + 1] | 0x20) == 'x') {
                effectiveBase = 16;
                i += 2;
                sawPrefix = 1;
            } else if (i + 1 < end && (d[i + 1] | 0x20) == 'o') {
                effectiveBase = 8;
                i += 2;
                sawPrefix = 1;
            } else if (i + 1 < end && (d[i + 1] | 0x20) == 'b') {
                effectiveBase = 2;
                i += 2;
                sawPrefix = 1;
            } else {
                zeroOnly = 1; /* 前导0且无前缀：只允许全0（CPython："01"非法） */
            }
        }
    } else if (i + 1 < end && d[i] == '0') {
        uint16_t prefixLetter = 0;
        if (effectiveBase == 16) {
            prefixLetter = 'x';
        } else if (effectiveBase == 8) {
            prefixLetter = 'o';
        } else if (effectiveBase == 2) {
            prefixLetter = 'b';
        }
        if (prefixLetter != 0 && (d[i + 1] | 0x20) == prefixLetter) {
            i += 2;
            sawPrefix = 1;
        }
    }
    prefixEnd = i;
    /* 数字（含下划线规则） */
    while (i < end) {
        if (d[i] == '_') {
            int afterPrefix = sawPrefix && i == prefixEnd;
            if (!prevIsDigit && !afterPrefix) {
                return 0; /* 下划线必须在数字之后（或紧跟前缀） */
            }
            if (i + 1 >= end) {
                return 0; /* 末尾的下划线非法 */
            }
            i++;
            prevIsDigit = 0;
            continue;
        }
        int dv = digitUnitValue(d[i]);
        if (dv < 0 || dv >= effectiveBase) {
            return 0;
        }
        if (zeroOnly && dv != 0) {
            return 0;
        }
        /* 先按uint64累加并查溢出（真值超出uint64时下面的int64判定也必然溢出） */
        if (acc > (UINT64_MAX - (viola$lang$uint64)dv) / (viola$lang$uint64)effectiveBase) {
            *overflow = 1;
            return 0;
        }
        acc = acc * (viola$lang$uint64)effectiveBase + (viola$lang$uint64)dv;
        digits++;
        prevIsDigit = 1;
        i++;
    }
    if (digits == 0) {
        return 0; /* "0x"、""、"+"等 */
    }
    /* int64范围判定：溢出抛异常（原先按LLONG_MAX/LLONG_MIN饱和，
       见.ai_changes/0.1/223二.14） */
    if (negative) {
        if (acc > (viola$lang$uint64)INT64_MAX + 1) {
            *overflow = 1;
            return 0;
        }
        *value = acc == (viola$lang$uint64)INT64_MAX + 1 ? INT64_MIN : -(viola$lang$int64)acc;
    } else {
        if (acc > (viola$lang$uint64)INT64_MAX) {
            *overflow = 1;
            return 0;
        }
        *value = (viola$lang$int64)acc;
    }
    return 1;
}

/* 十进制数字的消费（下划线只允许夹在数字之间——**前后都必须**是数字，
   与CPython一致：实测"1_0"合法而"1_.5"、"1._5"、"1_e5"非法；
   数字写进buffer时把本库认得的Unicode十进制数字归一化为ASCII），
   返回消费后的位置。没有任何数字时原地返回。 */
static viola$lang$uint64 scanDecimalDigits(const uint16_t *d, viola$lang$uint64 i,
                                           viola$lang$uint64 end, char *buffer, size_t *n,
                                           int *sawDigit) {
    int prevIsDigit = 0;
    while (i < end) {
        if (d[i] == '_') {
            int nextIsDigit = 0;
            if (i + 1 < end) {
                int nextValue = digitUnitValue(d[i + 1]);
                nextIsDigit = nextValue >= 0 && nextValue <= 9;
            }
            if (!prevIsDigit || !nextIsDigit) {
                break; /* 下划线两侧必须都是十进制数字 */
            }
            i++;
            prevIsDigit = 0;
            continue;
        }
        int dv = digitUnitValue(d[i]);
        if (dv < 0 || dv > 9) {
            break;
        }
        buffer[(*n)++] = (char)('0' + dv);
        i++;
        prevIsDigit = 1;
        *sawDigit = 1;
    }
    return i;
}

/* 浮点解析（语法与CPython的float()一致，见报告里的参考表）：
     [空白] [符号] ( 数字 [. 数字] | . 数字 | inf | infinity | nan ) [指数] [空白]
   其中数字之间允许下划线；指数形如 e/E [符号] 数字。
   与C的strtod相比**不接受**"0x10"/"0x1p3"（C99十六进制浮点，CPython拒绝）与
   部分消耗（"3.5abc"）；"1e999"仍给inf、"1e-999"给0.0（CPython如此，见报告）。 */
static int parseFloatText(const viola$lang$string *text, viola$lang$float64 *value) {
    const uint16_t *d = text->data;
    viola$lang$uint64 i = 0;
    viola$lang$uint64 end = text->length;
    /* 缓冲区：验证通过后是纯ASCII数字串，长度不会超过单元数 */
    char *buffer = (char *)viola$mallocArray(text->length + 1, sizeof(char));
    size_t n = 0;
    size_t k;
    int sawInt = 0;
    int sawFrac = 0;
    int sawExp = 0;
    int isSpecial = 0;

    while (i < end && isSpaceUnit(d[i])) {
        i++;
    }
    while (end > i && isSpaceUnit(d[end - 1])) {
        end--;
    }
    if (i >= end) {
        free(buffer);
        return 0;
    }
    if (d[i] == '+' || d[i] == '-') {
        buffer[n++] = (char)d[i];
        i++;
    }
    /* inf/infinity/nan（大小写无关；不允许下划线） */
    if (end - i >= 3 && (d[i] | 0x20) == 'i' && (d[i + 1] | 0x20) == 'n' &&
        (d[i + 2] | 0x20) == 'f') {
        viola$lang$uint64 word = 3;
        if (end - i >= 8 && (d[i + 3] | 0x20) == 'i' && (d[i + 4] | 0x20) == 'n' &&
            (d[i + 5] | 0x20) == 'i' && (d[i + 6] | 0x20) == 't' && (d[i + 7] | 0x20) == 'y') {
            word = 8;
        }
        if (end - i != word) {
            free(buffer);
            return 0;
        }
        for (k = 0; k < word; k++) {
            buffer[n++] = (char)(d[i + k] | 0x20);
        }
        isSpecial = 1;
    } else if (end - i >= 3 && (d[i] | 0x20) == 'n' && (d[i + 1] | 0x20) == 'a' &&
               (d[i + 2] | 0x20) == 'n') {
        if (end - i != 3) {
            free(buffer);
            return 0;
        }
        buffer[n++] = 'n';
        buffer[n++] = 'a';
        buffer[n++] = 'n';
        isSpecial = 1;
    }
    if (!isSpecial) {
        i = scanDecimalDigits(d, i, end, buffer, &n, &sawInt);
        if (i < end && d[i] == '.') {
            buffer[n++] = '.';
            i++;
            i = scanDecimalDigits(d, i, end, buffer, &n, &sawFrac);
        }
        if (!sawInt && !sawFrac) {
            free(buffer);
            return 0; /* "."、"+."、"+"等 */
        }
        if (i < end && (d[i] == 'e' || d[i] == 'E')) {
            buffer[n++] = 'e';
            i++;
            if (i < end && (d[i] == '+' || d[i] == '-')) {
                buffer[n++] = (char)d[i];
                i++;
            }
            i = scanDecimalDigits(d, i, end, buffer, &n, &sawExp);
            if (!sawExp) {
                free(buffer);
                return 0; /* "1e"、"1e+" */
            }
        }
        if (i != end) {
            free(buffer);
            return 0; /* 尾部还有东西："3.5abc"、"1 2"、"0x10" */
        }
    }
    buffer[n] = '\0';
    *value = strtod(buffer, NULL);
    free(buffer);
    return 1;
}

/* 整数解析的公共入口：base为10（int()）或调用方给出的基数（int(base)）。 */
static void intWithBase(const viola$lang$string *text, int base, viola$lang$int64 *result,
                        viola$threads$Listener *listener) {
    viola$lang$int64 value = 0;
    int overflow = 0;
    if (base != 0 && (base < 2 || base > 36)) {
        /* 与CPython同一文案（实测ValueError("int() base must be >= 2 and <= 36, or 0")）。
           原先base不在2~16时静默给0（见.ai_changes/0.1/223二.14）。 */
        *result = 0;
        raiseConversionError(listener, "int() base must be >= 2 and <= 36, or 0");
        return;
    }
    if (!parseIntegerText(text, base, &value, &overflow)) {
        /* 失败：先写确定值再抛（同indexErrorSigned的调用方口径） */
        *result = 0;
        if (overflow) {
            raiseIntOverflow(listener, text, base);
        } else {
            raiseInvalidIntegerLiteral(listener, text, base);
        }
        return;
    }
    *result = value;
}

/* float() -> float64：解析为浮点数（支持inf/nan与科学计数法）。
   失败（含"3.5abc"这类部分解析不了的形状）抛Exception，不再静默给0.0
   （见.ai_changes/0.1/223二.14）。 */
void viola$lang$string$float$_0(viola$lang$string *_this, viola$lang$float64 *result,
                                viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    viola$lang$float64 value = 0.0;
    if (!parseFloatText(_this, &value)) {
        char buffer[320];
        char literal[192];
        *result = 0.0;
        literalPrefixUtf8(_this, literal, sizeof(literal));
        snprintf(buffer, sizeof(buffer), "could not convert string to float: %s", literal);
        raiseConversionError(listener, buffer);
        return;
    }
    *result = value;
}

/* int(base = 10) -> int64：解析为整数（base为0时按前缀自动定基数，2~36为显式基数） */
void viola$lang$string$int$_0(viola$lang$string *_this, viola$lang$int64 *result,
                              viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    intWithBase(_this, 10, result, listener);
}

void viola$lang$string$int$_1(viola$lang$string *_this, viola$lang$uint8 base,
                              viola$lang$int64 *result, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    intWithBase(_this, (int)base, result, listener);
}

/* 整数按base（2~36）转换为字符串（含负号），写入UTF-16缓冲区。
   10~35用'a'~'z'（小写，与CPython的hex/format口径一致；原先数字表只到'f'，
   因为base上限是16，见.ai_changes/0.1/224二.6）。 */
static viola$lang$string *intToString(int64_t value, int base) {
    char buf[72];
    char *p = buf + sizeof(buf) - 1;
    *p = '\0';
    uint64_t u = value < 0 ? (uint64_t)(-(value + 1)) + 1 : (uint64_t)value;
    static const char digits[] = "0123456789abcdefghijklmnopqrstuvwxyz";
    if (u == 0) {
        *--p = '0';
    }
    while (u > 0) {
        *--p = digits[u % base];
        u /= base;
    }
    if (value < 0) {
        *--p = '-';
    }
    return viola$lang$string$fromCharString(p);
}

/* fromInt(value, base = 10) -> string：整数转换为字符串（支持2~36进制） */
void viola$lang$string$fromInt$_0(viola$lang$int64 value, viola$lang$string **result,
                                  viola$threads$Listener *listener) {
    (void)listener;
    *result = intToString(value, 10);
}

/* fromInt(value, base) -> string：base的取值域与int(base)**同一套口径**——
   0或2~36（0表示十进制输出，与int(base=0)的"默认值"位置对应，
   见.ai_changes/0.1/224二.6）；其余值一律抛Exception。
   原先base<2或>16时静默按十进制输出（与int(base)的0/2~36不对称），
   现改为与intWithBase同一套校验：非法base先写确定值（空串，所有权约定与
   正常返回完全一致：调用方读到异常后走清理路径释放它）再抛。
   文案与CPython的int()同形状（int() base must be >= 2 and <= 36, or 0），
   只有函数名不同——CPython没有fromInt可直接对照（见报告"残留差异"）。 */
void viola$lang$string$fromInt$_1(viola$lang$int64 value, viola$lang$uint8 base,
                                  viola$lang$string **result, viola$threads$Listener *listener) {
    if (base != 0 && (base < 2 || base > 36)) {
        *result = viola$lang$string$fromCharString("");
        raiseConversionError(listener, "fromInt() base must be >= 2 and <= 36, or 0");
        return;
    }
    *result = intToString(value, base == 0 ? 10 : (int)base);
}

/* fromFloat(value) -> string：浮点数转换为字符串（类似%.15g，去除多余尾零） */
void viola$lang$string$fromFloat$_0(viola$lang$float64 value, viola$lang$string **result,
                                    viola$threads$Listener *listener) {
    (void)listener;
    char buf[64];
    if (value != value) {
        *result = viola$lang$string$fromCharString("nan");
        return;
    }
    if (value > DBL_MAX || value < -DBL_MAX) {
        *result = viola$lang$string$fromCharString(value > 0 ? "inf" : "-inf");
        return;
    }
    snprintf(buf, sizeof(buf), "%.15g", value);
    /* 去除指数表示外的多余尾零：保留至少一位小数 */
    if (strchr(buf, 'e') == NULL && strchr(buf, '.') != NULL) {
        size_t len = strlen(buf);
        while (len > 1 && buf[len - 1] == '0') {
            len--;
        }
        if (len > 0 && buf[len - 1] == '.') {
            len--;
        }
        buf[len] = '\0';
    }
    *result = viola$lang$string$fromCharString(buf);
}

/* ================= 0.1新增：字符类别判断 ================= */

static int isAsciiAlpha(uint16_t c) {
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z');
}

static int isAsciiDigit(uint16_t c) {
    return c >= '0' && c <= '9';
}

static int isUnicodeDigit(uint16_t c) {
    if (isAsciiDigit(c)) {
        return 1;
    }
    /* 常见Unicode十进制数字区段 */
    if (c >= 0x0660 && c <= 0x0669) {
        return 1; /* 阿拉伯-印度数字 */
    }
    if (c >= 0x06F0 && c <= 0x06F9) {
        return 1; /* 扩展阿拉伯-印度数字 */
    }
    if (c >= 0x0966 && c <= 0x096F) {
        return 1; /* 天城文数字 */
    }
    if (c >= 0xFF10 && c <= 0xFF19) {
        return 1; /* 全角数字 */
    }
    return 0;
}

static int stringAll(const viola$lang$string *s, int (*pred)(uint16_t), int emptyValue) {
    if (s->length == 0) {
        return emptyValue;
    }
    for (uint64_t i = 0; i < s->length; i++) {
        if (!pred(s->data[i])) {
            return 0;
        }
    }
    return 1;
}

void viola$lang$string$isalnum$_0(viola$lang$string *_this, viola$lang$bool *result,
                                  viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    (void)listener;
    *result = 1;
    for (uint64_t i = 0; i < _this->length; i++) {
        uint16_t c = _this->data[i];
        if (!isAsciiAlpha(c) && !isUnicodeDigit(c)) {
            *result = 0;
            break;
        }
    }
    if (_this->length == 0) {
        *result = 0;
    }
}

void viola$lang$string$isalpha$_0(viola$lang$string *_this, viola$lang$bool *result,
                                  viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    (void)listener;
    *result = 1;
    for (uint64_t i = 0; i < _this->length; i++) {
        if (!isAsciiAlpha(_this->data[i])) {
            *result = 0;
            break;
        }
    }
    if (_this->length == 0) {
        *result = 0;
    }
}

void viola$lang$string$isdecimal$_0(viola$lang$string *_this, viola$lang$bool *result,
                                    viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    (void)listener;
    *result = stringAll(_this, isUnicodeDigit, 0);
}

void viola$lang$string$isdigit$_0(viola$lang$string *_this, viola$lang$bool *result,
                                  viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    (void)listener;
    *result = stringAll(_this, isUnicodeDigit, 0);
}

/* ================= 标识符判定：C99标识符字母表（见.ai_changes/0.1/205/206一.6(b)） ================= */

/* 码点闭区间（表的元素类型；见下面的表与.ai_changes/0.1/206一.6(b)） */
typedef struct violaC99IdentRange {
    uint16_t start;
    uint16_t end;
} violaC99IdentRange;

/* ==== 生成区开始：C99标识符字母表（由build_tools/lib_tools/gen_c99_ident_table.py生成） ==== */
/* C99标识符字母表（C99附录D集合的BMP部分，闭区间，按起点升序）。
   共186个区间、34475个码点。
   本表来自 lexer.py 的 `_C99_IDENTIFIER_LETTER_RANGES`：词法层据此判定标识符
   字符，运行库的string.isidentifier()必须与之一致（见.ai_changes/0.1/206一.6(b)）。
   改动需同步：先改lexer.py，再用本脚本的--emit重新生成此块（--check校验一致性）。 */
static const violaC99IdentRange violaC99IdentifierLetterRanges[] = {
    {0x00AA, 0x00AA}, {0x00B5, 0x00B5}, {0x00BA, 0x00BA},
    {0x00C0, 0x00D6}, {0x00D8, 0x00F6}, {0x00F8, 0x01F5},
    {0x01FA, 0x0217}, {0x0250, 0x02A8}, {0x02B0, 0x02B8},
    {0x02BB, 0x02BB}, {0x02BD, 0x02C1}, {0x02D0, 0x02D1},
    {0x02E0, 0x02E4}, {0x037A, 0x037A}, {0x0386, 0x0386},
    {0x0388, 0x038A}, {0x038C, 0x038C}, {0x038E, 0x03A1},
    {0x03A3, 0x03CE}, {0x03D0, 0x03D6}, {0x03DA, 0x03DA},
    {0x03DC, 0x03DC}, {0x03DE, 0x03DE}, {0x03E0, 0x03E0},
    {0x03E2, 0x03F3}, {0x0401, 0x040C}, {0x040E, 0x044F},
    {0x0451, 0x045C}, {0x045E, 0x0481}, {0x0490, 0x04C4},
    {0x04C7, 0x04C8}, {0x04CB, 0x04CC}, {0x04D0, 0x04EB},
    {0x04EE, 0x04F5}, {0x04F8, 0x04F9}, {0x0531, 0x0556},
    {0x0559, 0x0559}, {0x0561, 0x0587}, {0x05D0, 0x05EA},
    {0x05F0, 0x05F2}, {0x0621, 0x063A}, {0x0640, 0x064A},
    {0x0671, 0x06B7}, {0x06BA, 0x06BE}, {0x06C0, 0x06CE},
    {0x06D0, 0x06D3}, {0x06D5, 0x06D5}, {0x06E5, 0x06E6},
    {0x0905, 0x0939}, {0x093D, 0x093D}, {0x0950, 0x0950},
    {0x0958, 0x0961}, {0x0985, 0x098C}, {0x098F, 0x0990},
    {0x0993, 0x09A8}, {0x09AA, 0x09B0}, {0x09B2, 0x09B2},
    {0x09B6, 0x09B9}, {0x09DC, 0x09DD}, {0x09DF, 0x09E1},
    {0x09F0, 0x09F1}, {0x0A05, 0x0A0A}, {0x0A0F, 0x0A10},
    {0x0A13, 0x0A28}, {0x0A2A, 0x0A30}, {0x0A32, 0x0A33},
    {0x0A35, 0x0A36}, {0x0A38, 0x0A39}, {0x0A59, 0x0A5C},
    {0x0A5E, 0x0A5E}, {0x0A74, 0x0A74}, {0x0A85, 0x0A8B},
    {0x0A8D, 0x0A8D}, {0x0A8F, 0x0A91}, {0x0A93, 0x0AA8},
    {0x0AAA, 0x0AB0}, {0x0AB2, 0x0AB3}, {0x0AB5, 0x0AB9},
    {0x0ABD, 0x0ABD}, {0x0AD0, 0x0AD0}, {0x0AE0, 0x0AE0},
    {0x0B05, 0x0B0C}, {0x0B0F, 0x0B10}, {0x0B13, 0x0B28},
    {0x0B2A, 0x0B30}, {0x0B32, 0x0B33}, {0x0B36, 0x0B39},
    {0x0B3D, 0x0B3D}, {0x0B5C, 0x0B5D}, {0x0B5F, 0x0B61},
    {0x0B83, 0x0B83}, {0x0B85, 0x0B8A}, {0x0B8E, 0x0B90},
    {0x0B92, 0x0B95}, {0x0B99, 0x0B9A}, {0x0B9C, 0x0B9C},
    {0x0B9E, 0x0B9F}, {0x0BA3, 0x0BA4}, {0x0BA8, 0x0BAA},
    {0x0BAE, 0x0BB5}, {0x0BB7, 0x0BB9}, {0x0C05, 0x0C0C},
    {0x0C0E, 0x0C10}, {0x0C12, 0x0C28}, {0x0C2A, 0x0C33},
    {0x0C35, 0x0C39}, {0x0C60, 0x0C61}, {0x0C85, 0x0C8C},
    {0x0C8E, 0x0C90}, {0x0C92, 0x0CA8}, {0x0CAA, 0x0CB3},
    {0x0CB5, 0x0CB9}, {0x0CDE, 0x0CDE}, {0x0CE0, 0x0CE1},
    {0x0D05, 0x0D0C}, {0x0D0E, 0x0D10}, {0x0D12, 0x0D28},
    {0x0D2A, 0x0D39}, {0x0D60, 0x0D61}, {0x0E01, 0x0E30},
    {0x0E32, 0x0E33}, {0x0E40, 0x0E46}, {0x0E81, 0x0E82},
    {0x0E84, 0x0E84}, {0x0E87, 0x0E88}, {0x0E8A, 0x0E8A},
    {0x0E8D, 0x0E8D}, {0x0E94, 0x0E97}, {0x0E99, 0x0E9F},
    {0x0EA1, 0x0EA3}, {0x0EA5, 0x0EA5}, {0x0EA7, 0x0EA7},
    {0x0EAA, 0x0EAB}, {0x0EAD, 0x0EAE}, {0x0EB0, 0x0EB0},
    {0x0EB2, 0x0EB3}, {0x0EBD, 0x0EBD}, {0x0EC0, 0x0EC4},
    {0x0EC6, 0x0EC6}, {0x0EDC, 0x0EDD}, {0x0F00, 0x0F00},
    {0x0F40, 0x0F47}, {0x0F49, 0x0F69}, {0x0F88, 0x0F8B},
    {0x10A0, 0x10C5}, {0x10D0, 0x10F6}, {0x1E00, 0x1E9B},
    {0x1EA0, 0x1EF9}, {0x1F00, 0x1F15}, {0x1F18, 0x1F1D},
    {0x1F20, 0x1F45}, {0x1F48, 0x1F4D}, {0x1F50, 0x1F57},
    {0x1F59, 0x1F59}, {0x1F5B, 0x1F5B}, {0x1F5D, 0x1F5D},
    {0x1F5F, 0x1F7D}, {0x1F80, 0x1FB4}, {0x1FB6, 0x1FBC},
    {0x1FBE, 0x1FBE}, {0x1FC2, 0x1FC4}, {0x1FC6, 0x1FCC},
    {0x1FD0, 0x1FD3}, {0x1FD6, 0x1FDB}, {0x1FE0, 0x1FEC},
    {0x1FF2, 0x1FF4}, {0x1FF6, 0x1FFC}, {0x207F, 0x207F},
    {0x2102, 0x2102}, {0x2107, 0x2107}, {0x210A, 0x2113},
    {0x2115, 0x2115}, {0x2119, 0x211D}, {0x2124, 0x2124},
    {0x2126, 0x2126}, {0x2128, 0x2128}, {0x212A, 0x212D},
    {0x212F, 0x2131}, {0x2133, 0x2138}, {0x3005, 0x3006},
    {0x3041, 0x3093}, {0x30A1, 0x30F6}, {0x30FC, 0x30FC},
    {0x3105, 0x312C}, {0x4E00, 0x9FA5}, {0xAC00, 0xD7A3},
};
/* ==== 生成区结束 ==== */

/* 查表：码点是否为C99允许出现在标识符中的BMP字母（C99附录D集合）。
   表按起点升序且区间互不重叠（由词法层的实测数据整理而来），故用二分查找。
   字符串是UTF-16码元序列，按码元判定即可：非BMP字符是两个码元、都落在代理区
   0xD800~0xDFFF，既不在表内（表的最大终点是0xD7A3），也不会与别的区间命中，
   故非BMP字符自然为false（词法层同样不接受，见.ai_changes/0.1/205）。 */
static int isC99IdentifierLetter(uint16_t c) {
    int low = 0;
    int high = (int)(sizeof(violaC99IdentifierLetterRanges)
                     / sizeof(violaC99IdentifierLetterRanges[0])) - 1;
    while (low <= high) {
        int mid = low + (high - low) / 2;
        if (violaC99IdentifierLetterRanges[mid].start <= c) {
            if (c <= violaC99IdentifierLetterRanges[mid].end) {
                return 1;
            }
            low = mid + 1;
        } else {
            high = mid - 1;
        }
    }
    return 0;
}

/* 标识符字符（首码元与后续码元共用）：ASCII字母、下划线，或C99允许的BMP字母
   （与lexer.py的_is_identifier_start同一规则，见.ai_changes/0.1/206一.6(b)）。
   ASCII数字只是后续码元允许，故不在此函数内，由调用方另判。 */
static int isIdentifierLetter(uint16_t c) {
    return isAsciiAlpha(c) || c == '_' || isC99IdentifierLetter(c);
}

void viola$lang$string$isidentifier$_0(viola$lang$string *_this, viola$lang$bool *result,
                                       viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    (void)listener;
    *result = 0;
    if (_this->length == 0) {
        return;
    }
    /* 首码元须为标识符字符，后续码元还允许ASCII数字0-9——与词法层的标识符
       规则一致（见.ai_changes/0.1/206一.6(b)）：原先只认ASCII（字母/下划线开头，
       后接字母、数字、下划线），于是语言允许写进标识符的CJK等C99字母
       （如`int 中文名 = 1;`）在isidentifier里被判为false，两者矛盾。 */
    if (!isIdentifierLetter(_this->data[0])) {
        return;
    }
    *result = 1;
    for (uint64_t i = 1; i < _this->length; i++) {
        uint16_t c = _this->data[i];
        if (!isIdentifierLetter(c) && !isAsciiDigit(c)) {
            *result = 0;
            break;
        }
    }
}

void viola$lang$string$islower$_0(viola$lang$string *_this, viola$lang$bool *result,
                                  viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    (void)listener;
    int hasCased = 0;
    *result = 1;
    for (uint64_t i = 0; i < _this->length; i++) {
        uint16_t c = _this->data[i];
        if (c >= 'A' && c <= 'Z') {
            *result = 0;
            break;
        }
        if (c >= 'a' && c <= 'z') {
            hasCased = 1;
        }
    }
    if (!hasCased) {
        *result = 0;
    }
}

void viola$lang$string$isupper$_0(viola$lang$string *_this, viola$lang$bool *result,
                                  viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    (void)listener;
    int hasCased = 0;
    *result = 1;
    for (uint64_t i = 0; i < _this->length; i++) {
        uint16_t c = _this->data[i];
        if (c >= 'a' && c <= 'z') {
            *result = 0;
            break;
        }
        if (c >= 'A' && c <= 'Z') {
            hasCased = 1;
        }
    }
    if (!hasCased) {
        *result = 0;
    }
}

void viola$lang$string$isnumeric$_0(viola$lang$string *_this, viola$lang$bool *result,
                                    viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    (void)listener;
    *result = stringAll(_this, isUnicodeDigit, 0);
}

void viola$lang$string$isprintable$_0(viola$lang$string *_this, viola$lang$bool *result,
                                      viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    (void)listener;
    *result = 1;
    for (uint64_t i = 0; i < _this->length; i++) {
        uint16_t c = _this->data[i];
        if (c < 0x20 || c == 0x7F) {
            *result = 0;
            break;
        }
    }
}

void viola$lang$string$isspace$_0(viola$lang$string *_this, viola$lang$bool *result,
                                  viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    (void)listener;
    *result = 1;
    for (uint64_t i = 0; i < _this->length; i++) {
        uint16_t c = _this->data[i];
        if (c != ' ' && c != '\t' && c != '\n' && c != '\r' && c != '\v' && c != '\f') {
            *result = 0;
            break;
        }
    }
    if (_this->length == 0) {
        *result = 0;
    }
}

/* ================= 0.1新增：填充与修剪 ================= */

static uint16_t fillCharOf(const viola$lang$string *fill) {
    if (fill != NULL && fill->length > 0) {
        return fill->data[0];
    }
    return ' ';
}

/* 左对齐：用fill字符在右侧填充到length长度（"ab".ljust(4,"*") == "ab**"） */
void viola$lang$string$ljust$_0(viola$lang$string *_this, viola$lang$uint32 length,
                                viola$lang$string *fillChar, viola$lang$string **result,
                                viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    fillChar = VIOLA_STRING_NONNULL(fillChar);
    (void)listener;
    uint16_t fill = fillCharOf(fillChar);
    uint64_t total = (uint64_t)length > _this->length ? length : _this->length;
    /* 分配走OOM助手（ljust/rjust/zfill三处同，见.ai_changes/0.1/207五.2） */
    uint16_t *buf = total > 0 ? (uint16_t *)viola$mallocArray(total, sizeof(uint16_t)) : NULL;
    if (_this->length > 0) {
        memcpy(buf, _this->data, sizeof(uint16_t) * _this->length);
    }
    for (uint64_t i = _this->length; i < total; i++) {
        buf[i] = fill;
    }
    *result = newString(buf, total);
    free(buf);
}

/* 右对齐：用fill字符在左侧填充到length长度（"ab".rjust(4,"*") == "**ab"） */
void viola$lang$string$rjust$_0(viola$lang$string *_this, viola$lang$uint32 length,
                                viola$lang$string *fillChar, viola$lang$string **result,
                                viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    fillChar = VIOLA_STRING_NONNULL(fillChar);
    (void)listener;
    uint16_t fill = fillCharOf(fillChar);
    uint64_t total = (uint64_t)length > _this->length ? length : _this->length;
    uint16_t *buf = total > 0 ? (uint16_t *)viola$mallocArray(total, sizeof(uint16_t)) : NULL;
    for (uint64_t i = 0; i + _this->length < total; i++) {
        buf[i] = fill;
    }
    if (_this->length > 0) {
        memcpy(buf + total - _this->length, _this->data, sizeof(uint16_t) * _this->length);
    }
    *result = newString(buf, total);
    free(buf);
}

/* 字符是否在修剪集合中 */
static int inStripSet(uint16_t c, const viola$lang$string *set) {
    for (uint64_t i = 0; i < set->length; i++) {
        if (set->data[i] == c) {
            return 1;
        }
    }
    return 0;
}

void viola$lang$string$lstrip$_0(viola$lang$string *_this, viola$lang$string **result,
                                 viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    /* 默认修剪集合：ASCII空白字符（与本库的isspace同一集合，见.ai_changes/0.1/215）。
       原先只认空格、\t、\n、\r，而isspace认\v/\f，两者口径不一致；
       CPython的str.strip()按str.isspace()判定的字符集修剪。 */
    viola$lang$string *def = viola$lang$string$fromCharString(" \t\n\v\f\r");
    viola$lang$string$lstrip$_1(_this, def, result, listener);
    /* 临时构造的修剪集合不再被持有：按引用计数释放（原先直接free，
       既绕过计数又漏掉data缓冲区，见.ai_changes/0.1/190） */
    if (def != NULL && viola$lang$refcount_dec(&def->$refCount) == 0) {
        viola$lang$string$__del__$_0(def, NULL);
    }
}

/* 去除左侧的修剪集合字符 */
void viola$lang$string$lstrip$_1(viola$lang$string *_this, viola$lang$string *toRemove,
                                 viola$lang$string **result, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    toRemove = VIOLA_STRING_NONNULL(toRemove);
    (void)listener;
    uint64_t start = 0;
    while (start < _this->length && inStripSet(_this->data[start], toRemove)) {
        start++;
    }
    /* 取子串走subString助手：整串为空（data为NULL）且start为0时，
       "NULL + 0"是未定义行为（--O0下会中止），见.ai_changes/0.1/207五.2 */
    *result = subString(_this, start, _this->length - start);
}

void viola$lang$string$rstrip$_0(viola$lang$string *_this, viola$lang$string **result,
                                 viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    viola$lang$string *def = viola$lang$string$fromCharString(" \t\n\v\f\r");
    viola$lang$string$rstrip$_1(_this, def, result, listener);
    /* 临时构造的修剪集合不再被持有：按引用计数释放（原先直接free，
       既绕过计数又漏掉data缓冲区，见.ai_changes/0.1/190） */
    if (def != NULL && viola$lang$refcount_dec(&def->$refCount) == 0) {
        viola$lang$string$__del__$_0(def, NULL);
    }
}

/* 去除右侧的修剪集合字符 */
void viola$lang$string$rstrip$_1(viola$lang$string *_this, viola$lang$string *toRemove,
                                 viola$lang$string **result, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    toRemove = VIOLA_STRING_NONNULL(toRemove);
    (void)listener;
    uint64_t end = _this->length;
    while (end > 0 && inStripSet(_this->data[end - 1], toRemove)) {
        end--;
    }
    *result = newString(_this->data, end);
}

void viola$lang$string$strip$_0(viola$lang$string *_this, viola$lang$string **result,
                                viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    viola$lang$string *def = viola$lang$string$fromCharString(" \t\n\v\f\r");
    viola$lang$string$strip$_1(_this, def, result, listener);
    /* 临时构造的修剪集合不再被持有：按引用计数释放（原先直接free，
       既绕过计数又漏掉data缓冲区，见.ai_changes/0.1/190） */
    if (def != NULL && viola$lang$refcount_dec(&def->$refCount) == 0) {
        viola$lang$string$__del__$_0(def, NULL);
    }
}

/* 去除两侧的修剪集合字符 */
void viola$lang$string$strip$_1(viola$lang$string *_this, viola$lang$string *toRemove,
                                viola$lang$string **result, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    toRemove = VIOLA_STRING_NONNULL(toRemove);
    (void)listener;
    uint64_t start = 0;
    uint64_t end = _this->length;
    while (start < end && inStripSet(_this->data[start], toRemove)) {
        start++;
    }
    while (end > start && inStripSet(_this->data[end - 1], toRemove)) {
        end--;
    }
    /* 取子串走subString助手（同上，见.ai_changes/0.1/207五.2） */
    *result = subString(_this, start, end - start);
}

/* 大小写互换 */
void viola$lang$string$swapcase$_0(viola$lang$string *_this, viola$lang$string **result,
                                   viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    (void)listener;
    uint16_t *buf = _this->length > 0 ? (uint16_t *)viola$mallocArray(_this->length, sizeof(uint16_t)) : NULL;
    for (uint64_t i = 0; i < _this->length; i++) {
        uint16_t c = _this->data[i];
        if (c >= 'a' && c <= 'z') {
            buf[i] = (uint16_t)(c - 32);
        } else if (c >= 'A' && c <= 'Z') {
            buf[i] = (uint16_t)(c + 32);
        } else {
            buf[i] = c;
        }
    }
    *result = newString(buf, _this->length);
    free(buf);
}

/* 左侧补零到length长度（符号保持在最前） */
void viola$lang$string$zfill$_0(viola$lang$string *_this, viola$lang$uint32 length,
                                viola$lang$string **result, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    (void)listener;
    uint64_t total = (uint64_t)length > _this->length ? length : _this->length;
    uint64_t signLen = 0;
    if (_this->length > 0 && (_this->data[0] == '+' || _this->data[0] == '-')) {
        signLen = 1;
    }
    uint16_t *buf = total > 0 ? (uint16_t *)viola$mallocArray(total, sizeof(uint16_t)) : NULL;
    /* 需要补的零的个数：有符号时符号位也占用一个位置（补零数加一） */
    uint64_t zeroCount = total - _this->length + signLen;
    for (uint64_t i = 0; i < zeroCount; i++) {
        buf[i] = '0';
    }
    if (signLen > 0 && total > 0) {
        buf[0] = _this->data[0];
        if (_this->length > 0) {
            memcpy(buf + total - _this->length + 1, _this->data + 1,
                   sizeof(uint16_t) * (_this->length - 1));
        }
    } else if (_this->length > 0) {
        memcpy(buf + total - _this->length, _this->data, sizeof(uint16_t) * _this->length);
    }
    *result = newString(buf, total);
    free(buf);
}

/* replace(oldSub, newSub, count)：count为0时替换全部 */
void viola$lang$string$replace$_1(viola$lang$string *_this, viola$lang$string *old,
                                  viola$lang$string *new, viola$lang$uint32 count,
                                  viola$lang$string **result, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    old = VIOLA_STRING_NONNULL(old);
    new = VIOLA_STRING_NONNULL(new);
    (void)listener;
    if (old->length == 0 || old->length > _this->length) {
        *result = newString(_this->data, _this->length);
        return;
    }
    /* 收集所有匹配位置 */
    uint64_t total = 0;
    /* 分配走OOM助手（见.ai_changes/0.1/207五.2） */
    uint64_t *posList = (uint64_t *)viola$mallocArray(_this->length + 1, sizeof(uint64_t));
    uint64_t pos = 0;
    while (pos + old->length <= _this->length) {
        if (stringFindFrom(_this, old, pos) == (int64_t)pos) {
            posList[total++] = pos;
            pos += old->length;
        } else {
            pos++;
        }
    }
    /* count为0时一次也不替换（CPython口径，见.ai_changes/0.1/207.txt二.1的答复）：
       原先按手册写成"count为0时替换全部"，与CPython的"替换0次"相反，本轮改为
       与CPython一致（手册同步改写）。count大于匹配个数时替换全部匹配 */
    uint64_t replaceCount = (uint64_t)count < total ? (uint64_t)count : total;
    uint64_t outLen = _this->length + replaceCount * (new->length - old->length);
    uint16_t *buf = outLen > 0 ? (uint16_t *)viola$mallocArray(outLen, sizeof(uint16_t)) : NULL;
    uint64_t src = 0;
    uint64_t dst = 0;
    for (uint64_t i = 0; i < replaceCount; i++) {
        uint64_t matchPos = posList[i];
        if (matchPos > src) {
            memcpy(buf + dst, _this->data + src, sizeof(uint16_t) * (matchPos - src));
            dst += matchPos - src;
        }
        if (new->length > 0) {
            memcpy(buf + dst, new->data, sizeof(uint16_t) * new->length);
            dst += new->length;
        }
        src = matchPos + old->length;
    }
    if (src < _this->length) {
        memcpy(buf + dst, _this->data + src, sizeof(uint16_t) * (_this->length - src));
        dst += _this->length - src;
    }
    free(posList);
    *result = newString(buf, dst);
    free(buf);
}

/* ================= 值到字符串的转换（x.toString()，见.ai_changes/0.1/166） ================= */

/* 无符号整数按10进制转换为字符串 */
static viola$lang$string *uintToString(uint64_t value) {
    char buf[32];
    char *p = buf + sizeof(buf) - 1;
    *p = '\0';
    if (value == 0) {
        *--p = '0';
    }
    while (value > 0) {
        *--p = (char)('0' + (value % 10));
        value /= 10;
    }
    return viola$lang$string$fromCharString(p);
}

void viola$lang$string$_int32ToString$_0(viola$lang$int32 value, viola$lang$string **result,
                                         viola$threads$Listener *listener) {
    (void)listener;
    *result = intToString((int64_t)value, 10);
}

void viola$lang$string$_int64ToString$_0(viola$lang$int64 value, viola$lang$string **result,
                                         viola$threads$Listener *listener) {
    (void)listener;
    *result = intToString(value, 10);
}

void viola$lang$string$_uint32ToString$_0(viola$lang$uint32 value, viola$lang$string **result,
                                          viola$threads$Listener *listener) {
    (void)listener;
    *result = uintToString((uint64_t)value);
}

void viola$lang$string$_uint64ToString$_0(viola$lang$uint64 value, viola$lang$string **result,
                                          viola$threads$Listener *listener) {
    (void)listener;
    *result = uintToString(value);
}

void viola$lang$string$_float64ToString$_0(viola$lang$float64 value, viola$lang$string **result,
                                           viola$threads$Listener *listener) {
    /* 与fromFloat一致（%.15g，去除多余尾零） */
    viola$lang$string$fromFloat$_0(value, result, listener);
}

void viola$lang$string$_boolToString$_0(viola$lang$bool value, viola$lang$string **result,
                                        viola$threads$Listener *listener) {
    (void)listener;
    *result = viola$lang$string$fromCharString(value ? "true" : "false");
}

void viola$lang$string$_stringToString$_0(viola$lang$string *value, viola$lang$string **result,
                                          viola$threads$Listener *listener) {
    value = VIOLA_STRING_NONNULL(value);
    (void)listener;
    /* 字符串的toString返回自身：结果由调用方持有，引用计数加一 */
    *result = value;
    if (value != NULL) {
        viola$lang$refcount_inc(&value->$refCount);
    }
}

/* 容器toString里的字符串元素（数组/元组共用，见.ai_changes/0.1/263的
   262.txt二.4/二.9答复）：单引号包裹并转义，NULL按空串。转义集合：反斜杠、
   单引号与常用的C0控制符用短转义（\\ \' \n \r \t \b \f \v \a），其余C0与DEL
   写成\xNN；U+0020..U+007E之外的码元原样保留（Viola的字符串是UTF-16，
   非BMP字符的代理对原样输出）。结果串由调用方持有。 */
void viola$lang$string$_quotedToString$_0(viola$lang$string *value, viola$lang$string **result,
                                          viola$threads$Listener *listener) {
    static const char hex[] = "0123456789abcdef";
    value = VIOLA_STRING_NONNULL(value);
    (void)listener;
    /* 先算总长：两端引号 + 每个码元的转义后长度 */
    uint64_t total = 2;
    for (uint64_t i = 0; i < value->length; i++) {
        uint16_t unit = value->data[i];
        if (unit == '\\' || unit == '\'') {
            total += 2;
        } else if (unit == '\n' || unit == '\r' || unit == '\t'
                   || unit == '\b' || unit == '\f' || unit == '\v' || unit == '\a') {
            total += 2;
        } else if (unit < 0x20 || unit == 0x7F) {
            total += 4;
        } else {
            total += 1;
        }
    }
    /* 分配走OOM助手；total至少为2（两个引号），data不会为NULL */
    viola$lang$uint16 *buf = (viola$lang$uint16 *)viola$mallocArray(total, sizeof(viola$lang$uint16));
    uint64_t pos = 0;
    buf[pos++] = '\'';
    for (uint64_t i = 0; i < value->length; i++) {
        uint16_t unit = value->data[i];
        if (unit == '\\' || unit == '\'') {
            buf[pos++] = '\\';
            buf[pos++] = unit;
        } else if (unit == '\n' || unit == '\r' || unit == '\t'
                   || unit == '\b' || unit == '\f' || unit == '\v' || unit == '\a') {
            buf[pos++] = '\\';
            buf[pos++] = unit == '\n' ? 'n' : unit == '\r' ? 'r' : unit == '\t' ? 't'
                        : unit == '\b' ? 'b' : unit == '\f' ? 'f' : unit == '\v' ? 'v' : 'a';
        } else if (unit < 0x20 || unit == 0x7F) {
            buf[pos++] = '\\';
            buf[pos++] = 'x';
            buf[pos++] = (viola$lang$uint16)hex[(unit >> 4) & 0xF];
            buf[pos++] = (viola$lang$uint16)hex[unit & 0xF];
        } else {
            buf[pos++] = unit;
        }
    }
    buf[pos++] = '\'';
    *result = viola$lang$string$fromOwnedData(buf, pos);
}

/* 未定义toString的类的默认转换（见.ai_changes/0.1/175(b)/190/197）：
   返回"(类型名@地址)"（如(main.Plain@0x7ff6a1b2c3d0)）。
   两端加圆括号：便于与普通标识符/表达式区分（见199.txt第131行对"默认转换格式"的
   答复"建议默认转换格式两端有括号，以提高可读性"）。
   不用尖括号：`<...>`在Viola中是泛型实参的书写形式，用作默认转换的结果会引起
   混乱（见.ai_changes/0.1/196第197行对第3项的答复）。
   类的toString约定：类可以定义`fn toString() -> (string result);`，
   x.toString()按x的静态类型解析到该方法（该方法参与虚分派，见第187条）；
   未定义时用本函数，按对象的实际类型给出类型名（$vtable为NULL者退回"object"）。 */
void viola$lang$string$_objectToString$_0(viola$lang$ptr value, viola$lang$string **result,
                                          viola$threads$Listener *listener) {
    (void)listener;
    char buffer[256];
    snprintf(buffer, sizeof(buffer), "(%s@%p)", viola$lang$objectTypeName(value), (void *)value);
    *result = viola$lang$string$fromCharString(buffer);
}

/* ================= 前后缀移除与字节编解码（CPython对齐） ================= */

/* removeprefix/removesuffix（与CPython的str.removeprefix/removesuffix一致）：
   匹配时取剩余部分；空前缀（后缀）或不匹配时**返回原值的新引用**——CPython在
   这两种情形下同样返回原对象（PyUnicode_FromObject），故这里只加引用计数，
   不复制内容。参数归一化沿用本文件"NULL即空串"的口径（见VIOLA_STRING_NONNULL）。 */

void viola$lang$string$removeprefix$_0(viola$lang$string *_this, viola$lang$string *prefix,
                                       viola$lang$string **result, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    prefix = VIOLA_STRING_NONNULL(prefix);
    (void)listener;
    if (prefix->length > 0 && prefix->length <= _this->length) {
        int match = 1;
        for (uint64_t i = 0; i < prefix->length; i++) {
            if (_this->data[i] != prefix->data[i]) {
                match = 0;
                break;
            }
        }
        if (match) {
            *result = subString(_this, prefix->length, _this->length - prefix->length);
            return;
        }
    }
    viola$lang$refcount_inc(&_this->$refCount);
    *result = _this;
}

void viola$lang$string$removesuffix$_0(viola$lang$string *_this, viola$lang$string *suffix,
                                       viola$lang$string **result, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    suffix = VIOLA_STRING_NONNULL(suffix);
    (void)listener;
    if (suffix->length > 0 && suffix->length <= _this->length) {
        uint64_t start = _this->length - suffix->length;
        int match = 1;
        for (uint64_t i = 0; i < suffix->length; i++) {
            if (_this->data[start + i] != suffix->data[i]) {
                match = 0;
                break;
            }
        }
        if (match) {
            *result = subString(_this, 0, start);
            return;
        }
    }
    viola$lang$refcount_inc(&_this->$refCount);
    *result = _this;
}

/* ================= 第269轮新增：capitalize/title/casefold（CPython对齐，见
   .ai_changes/0.1/269） ================= */

/* capitalize()：首字符大写、其余小写（CPython str.capitalize口径）。与
   lower/upper/swapcase的既有口径一致只映射ASCII字母：非ASCII码点原样保留
   （"ßx".capitalize()得"ßx"而CPython得"Ssx"、"ǅabc"得"ǅabc"，属已知偏离）。
   空串给空串。 */
void viola$lang$string$capitalize$_0(viola$lang$string *_this, viola$lang$string **result,
                                     viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    (void)listener;
    uint16_t *buf = _this->length > 0 ? (uint16_t *)viola$mallocArray(_this->length, sizeof(uint16_t)) : NULL;
    for (uint64_t i = 0; i < _this->length; i++) {
        /* 首字符走大写映射、其余走小写映射（ASCII一对一映射，长度不变） */
        buf[i] = (i == 0) ? toUpperChar(_this->data[i]) : toLowerChar(_this->data[i]);
    }
    *result = newString(buf, _this->length);
    free(buf);
}

/* title()：每个"词"的首字符大写、词内其余小写（CPython str.title口径）。
   词边界是**非cased字符**：CPython按Unicode的cased类别（Lu/Ll/Lt）判定，
   本库按ASCII字母判定（与capitalize同一偏离口径），故数字/下划线/连字符/
   撇号都断开词（CPython 3.14实测："they're"得"They'Re"、"ab12cd"得"Ab12Cd"、
   "25abc"得"25Abc"、"a_b-c"得"A_B-C"）。空串给空串。 */
void viola$lang$string$title$_0(viola$lang$string *_this, viola$lang$string **result,
                                viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    (void)listener;
    uint16_t *buf = _this->length > 0 ? (uint16_t *)viola$mallocArray(_this->length, sizeof(uint16_t)) : NULL;
    int prevCased = 0;
    for (uint64_t i = 0; i < _this->length; i++) {
        uint16_t c = _this->data[i];
        int cased = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z');
        if (!prevCased && cased) {
            buf[i] = toUpperChar(c);   /* 词首：titlecase（ASCII即大写映射） */
        } else if (prevCased && cased) {
            buf[i] = toLowerChar(c);   /* 词内：小写 */
        } else {
            buf[i] = c;                /* 非cased字符原样保留（词边界） */
        }
        prevCased = cased;
    }
    *result = newString(buf, _this->length);
    free(buf);
}

/* casefold()：大小写折叠（CPython str.casefold口径的ASCII部分）。与lower一致
   只折叠ASCII字母："ß".casefold()得"ß"而CPython得"ss"、"İ"原样保留而CPython
   得"i̇"（U+0069 U+0307），属已知偏离（全量折叠需要Unicode映射表，
   见.ai_changes/0.1/269）。空串给空串。 */
void viola$lang$string$casefold$_0(viola$lang$string *_this, viola$lang$string **result,
                                   viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    (void)listener;
    uint16_t *buf = _this->length > 0 ? (uint16_t *)viola$mallocArray(_this->length, sizeof(uint16_t)) : NULL;
    for (uint64_t i = 0; i < _this->length; i++) {
        buf[i] = toLowerChar(_this->data[i]);
    }
    *result = newString(buf, _this->length);
    free(buf);
}

/* center(width, fillChar)：居中对齐（CPython str.center口径）。
   总填充量marg = width - 原长；为奇数时多出的一个**给左还是给右取决于
   宽度奇偶**：left = marg/2 + (marg & width & 1)（与CPython的
   unicode_center一致）。即marg为奇数时：原长为偶数→多出的一个给左侧，
   原长为奇数→给右侧。CPython 3.14实测："ab".center(5,'*')得"**ab*"
   （marg=3、原长偶，左2右1）、"a".center(4)得" a  "（marg=3、原长奇，
   左1右2）、"a".center(2)得"a "（左0右1）。269轮初版误按"marg为奇数
   一律给左侧"（left = marg/2 + (marg&1)），在原长为奇数且marg为奇数时
   与CPython相反，由diff269sm差分探针（1781例）发现后修正。
   width不大于原长时原样返回（含width为0）。
   填充字符取fillChar的第一个码元、空串按空格处理（与ljust/rjust的既有口径
   一致；CPython对非单字符fillchar抛TypeError，本库是无异常偏离，见开发疑问
   记录269）。width是uint32，与ljust/rjust同一口径——不要传负数（会回绕成
   极大值）。 */
static void centerImpl(const viola$lang$string *s, viola$lang$uint32 width,
                       const viola$lang$string *fillChar, viola$lang$string **result) {
    uint16_t fill = fillCharOf(fillChar);
    uint64_t total = (uint64_t)width > s->length ? width : s->length;
    uint64_t marg = total - s->length;
    /* marg>0时total即width，故"marg & width & 1"可写作"marg & total & 1" */
    uint64_t left = marg / 2 + (marg & total & 1);
    uint16_t *buf = total > 0 ? (uint16_t *)viola$mallocArray(total, sizeof(uint16_t)) : NULL;
    for (uint64_t i = 0; i < left; i++) {
        buf[i] = fill;
    }
    if (s->length > 0) {
        memcpy(buf + left, s->data, sizeof(uint16_t) * s->length);
    }
    for (uint64_t i = left + s->length; i < total; i++) {
        buf[i] = fill;
    }
    *result = newString(buf, total);
    free(buf);
}

void viola$lang$string$center$_0(viola$lang$string *_this, viola$lang$uint32 width,
                                 viola$lang$string **result, viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    (void)listener;
    centerImpl(_this, width, viola$lang$string$empty, result);
}

void viola$lang$string$center$_1(viola$lang$string *_this, viola$lang$uint32 width,
                                 viola$lang$string *fillChar, viola$lang$string **result,
                                 viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    fillChar = VIOLA_STRING_NONNULL(fillChar);
    (void)listener;
    centerImpl(_this, width, fillChar, result);
}

/* ================= 第269轮新增：partition/rpartition（CPython对齐，见开发
   疑问记录269） ================= */

/* 返回sep在s中**最后一次**出现的下标，未找到返回-1（stringFind是正向首次，
   这里补反向版）。 */
static int64_t stringRFind(const viola$lang$string *a, const viola$lang$string *needle) {
    if (needle->length > a->length) {
        return -1;
    }
    /* i + needle->length <= a->length 倒序枚举；needle非空由调用方保证
       （partition的空分隔符已先抛出） */
    for (uint64_t i = a->length - needle->length; ; i--) {
        int match = 1;
        for (uint64_t j = 0; j < needle->length; j++) {
            if (a->data[i + j] != needle->data[j]) {
                match = 0;
                break;
            }
        }
        if (match) {
            return (int64_t)i;
        }
        if (i == 0) {
            break;
        }
    }
    return -1;
}

/* partition/rpartition的公共部分：hit < 0表示未找到（partition给(原串,'','')、
   rpartition给('','',原串)，由reverse区分）。空分隔符抛
   ValueError("empty separator")（与split同一文案、同一上报路径；CPython
   3.14实测："abc".partition("") -> ValueError("empty separator")）。
   异常路径上三个返回槽位都写确定的空串（与split的空分隔符路径同一口径：
   调用方读到listener->exception后的清理路径会释放这些槽位）。 */
static void partitionImpl(const viola$lang$string *s, const viola$lang$string *sep,
                          int reverse, viola$lang$string **before,
                          viola$lang$string **middle, viola$lang$string **after,
                          viola$threads$Listener *listener) {
    if (sep->length == 0) {
        emptySeparatorError(listener);
        *before = newString(NULL, 0);
        *middle = newString(NULL, 0);
        *after = newString(NULL, 0);
        return;
    }
    int64_t hit = reverse ? stringRFind(s, sep)
                          : stringFind(s, sep, 0);
    if (hit < 0) {
        /* 未找到：partition给(原串,'','')，rpartition给('','',原串)。
           原串返回**新引用**（与removeprefix的不匹配路径同一口径） */
        viola$lang$string *empty1 = newString(NULL, 0);
        viola$lang$string *empty2 = newString(NULL, 0);
        /* 借用串按"新引用"返回：refcount_inc取非const指针，s只是借用的const视图，
           与下面两个返回槽位的去const写法一致（const是借用标记，对象本体非const） */
        viola$lang$refcount_inc(&((viola$lang$string *)s)->$refCount);
        if (reverse) {
            *before = empty1;
            *middle = empty2;
            *after = (viola$lang$string *)s;
        } else {
            *before = (viola$lang$string *)s;
            *middle = empty1;
            *after = empty2;
        }
        return;
    }
    uint64_t start = (uint64_t)hit;
    *before = subString(s, 0, start);
    /* middle是分隔符本身的新副本（返回对象互不共享data，与split的元素同口径） */
    *middle = subString(s, start, sep->length);
    *after = subString(s, start + sep->length, s->length - start - sep->length);
}

void viola$lang$string$partition$_0(viola$lang$string *_this, viola$lang$string *sep,
                                    viola$lang$string **before, viola$lang$string **middle,
                                    viola$lang$string **after,
                                    viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    sep = VIOLA_STRING_NONNULL(sep);
    partitionImpl(_this, sep, 0, before, middle, after, listener);
}

void viola$lang$string$rpartition$_0(viola$lang$string *_this, viola$lang$string *sep,
                                     viola$lang$string **before, viola$lang$string **middle,
                                     viola$lang$string **after,
                                     viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    sep = VIOLA_STRING_NONNULL(sep);
    partitionImpl(_this, sep, 1, before, middle, after, listener);
}

/* 编码名解析与编解码层：与io.open共用io/encoding.c的fromName与一次性严格
   转换（见.ai_changes/0.1/269三——第268轮两侧各自维护别名表曾造成口径不一致，
   见268.txt五·D6；本轮起两者接受的编码名集合天然一致）。差别只在错误
   口径：string.encode/decode是严格转换（utf-8的孤立代理/非法字节报错），
   open的utf-8保持surrogateescape。未知编码上报LookupError
   ("unknown encoding: <名>")，与CPython的LookupError一致。 */

/* 未知编码：CPython的LookupError("unknown encoding: <名>")。
   构造、上报与文本的释放走运行库的按类别入口raiseKind；listener为NULL时它
   静默返回（调用方随即带着确定的空结果返回）。 */
static void stringRaiseUnknownEncoding(viola$threads$Listener *listener,
                                       const viola$lang$string *name) {
    char *text = viola$lang$string$toCharString(name);
    char buffer[512];
    snprintf(buffer, sizeof(buffer), "unknown encoding: %s", text);
    free(text);
    viola$lang$exception$raiseKind(listener, VIOLA$EXC_LOOKUP_ERROR, buffer);
}

/* 构造uint8[]数组（encode的结果）：size为0时data为NULL（空数组的约定，与
   io.file.readBytes的newByteArray一致）并释放传入的缓冲区。 */
static viola$lang$uint8$$array *newByteArray(viola$lang$uint8 *data, uint64_t size) {
    /* 分配走OOM助手（见.ai_changes/0.1/207五.2） */
    viola$lang$uint8$$array *arr =
        (viola$lang$uint8$$array *)viola$malloc(sizeof(viola$lang$uint8$$array));
    arr->$refCount = 1;
    arr->$parent = NULL;
    arr->$$vtable = (viola$lang$ptr)&viola$lang$uint8$$array$$tag;
    arr->data = size > 0 ? data : NULL;
    arr->size = size;
    if (size == 0) {
        free(data);
    }
    return arr;
}

/* encode的实现（按编码id）：一次性严格转换（io/encoding.c的encodeStrict；
   utf-8也是严格模式——孤立代理报UnicodeEncodeError，与open的surrogateescape
   口径区分）。失败时先给返回槽位确定的空数组再上报，报文由编码层按CPython的
   UnicodeEncodeError形状构造（269轮随UnicodeError族落地换族，不再是
   ValueError；catch (ValueError)经父类链仍接住）。 */
static void stringEncodeWithId(const viola$lang$string *s, viola$lang$uint32 codec,
                               viola$threads$Listener *listener,
                               viola$lang$uint8$$array **result) {
    char message[256];
    size_t outLength = 0;
    int failed = 0;
    char *bytes = viola$io$encoding$encodeStrict(codec, s, &outLength, message,
                                                 sizeof(message), &failed);
    if (failed) {
        *result = newByteArray(NULL, 0);
        viola$lang$exception$raiseKind(listener, VIOLA$EXC_UNICODE_ENCODE_ERROR, message);
        return;
    }
    *result = newByteArray((viola$lang$uint8 *)(void *)bytes, outLength);
}

void viola$lang$string$encode$_0(viola$lang$string *_this, viola$lang$uint8$$array **result,
                                 viola$threads$Listener *listener) {
    _this = VIOLA_STRING_NONNULL(_this);
    stringEncodeWithId(_this, VIOLA_ENCODING_UTF8, listener, result);
}

void viola$lang$string$encode$_1(viola$lang$string *_this, viola$lang$string *encoding,
                                 viola$lang$uint8$$array **result, viola$threads$Listener *listener) {
    viola$lang$uint32 codec;
    _this = VIOLA_STRING_NONNULL(_this);
    encoding = VIOLA_STRING_NONNULL(encoding);
    if (!viola$io$encoding$fromName(encoding, &codec)) {
        *result = newByteArray(NULL, 0);
        stringRaiseUnknownEncoding(listener, encoding);
        return;
    }
    stringEncodeWithId(_this, codec, listener, result);
}

/* decode的实现（按编码id）：一次性严格转换（io/encoding.c的decodeStrict；
   utf-8严格校验，见上）。NULL数组按空字节序列处理（"NULL即空"与string一致）。
   失败时先给返回槽位确定的空串再上报，报文由编码层按CPython的
   UnicodeDecodeError形状构造（269轮换族，不再是ValueError）。 */
static void stringDecodeWithId(const viola$lang$uint8$$array *data, viola$lang$uint32 codec,
                               viola$threads$Listener *listener,
                               viola$lang$string **result) {
    static const unsigned char emptyBytes[] = "";
    uint64_t size = data == NULL ? 0 : data->size;
    const unsigned char *bytes = size > 0 ? (const unsigned char *)(void *)data->data
                                          : emptyBytes;
    char message[256];
    int failed = 0;
    viola$lang$string *decoded = viola$io$encoding$decodeStrict(
        codec, bytes, (size_t)size, message, sizeof(message), &failed);
    if (failed) {
        *result = newString(NULL, 0);
        viola$lang$exception$raiseKind(listener, VIOLA$EXC_UNICODE_DECODE_ERROR, message);
        return;
    }
    *result = decoded;
}

void viola$lang$string$decode$_0(viola$lang$uint8$$array *data, viola$lang$string **result,
                                 viola$threads$Listener *listener) {
    stringDecodeWithId(data, VIOLA_ENCODING_UTF8, listener, result);
}

void viola$lang$string$decode$_1(viola$lang$uint8$$array *data, viola$lang$string *encoding,
                                 viola$lang$string **result, viola$threads$Listener *listener) {
    viola$lang$uint32 codec;
    encoding = VIOLA_STRING_NONNULL(encoding);
    if (!viola$io$encoding$fromName(encoding, &codec)) {
        *result = newString(NULL, 0);
        stringRaiseUnknownEncoding(listener, encoding);
        return;
    }
    stringDecodeWithId(data, codec, listener, result);
}
