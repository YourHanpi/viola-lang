/* -*- coding: utf-8 -*-
 * Viola字符串运行库声明。
 * 命名空间：viola.lang.string（C标识符前缀 viola$lang$string$）。
 */
#ifndef VIOLA_LANG_STRING_H
#define VIOLA_LANG_STRING_H

#include "../runtime.h"

/* 数组类型（布局与编译器生成的数组结构体一致，使用相同guard避免冲突） */
#ifndef _VIOLA_ARRAY_T_viola$lang$string$$array
#define _VIOLA_ARRAY_T_viola$lang$string$$array
typedef struct viola$lang$string$$array {
    viola$lang$atomic_uint32 $refCount;
    viola$lang$ptr $parent;
    /* 指向viola$lang$string$$array$$tag（定义见runtime.c，见.ai_changes/0.1/216） */
    viola$lang$ptr $$vtable;
    viola$lang$string **data;
    viola$lang$uint64 size;
} viola$lang$string$$array;
#endif

#ifndef _VIOLA_ARRAY_T_viola$lang$uint16$$array
#define _VIOLA_ARRAY_T_viola$lang$uint16$$array
typedef struct viola$lang$uint16$$array {
    viola$lang$atomic_uint32 $refCount;
    viola$lang$ptr $parent;
    viola$lang$ptr $$vtable;
    viola$lang$uint16 *data;
    viola$lang$uint64 size;
} viola$lang$uint16$$array;
#endif

/* 字符串相等比较（供编译器生成的按参数名传参代码使用） */
int viola$lang$string$equals(const viola$lang$string *a, const viola$lang$string *b);

/* 按"字节缓冲区+字节数"构造字符串（长度不依赖strlen，故内容可含U+0000）。
   读文件等已知道真实长度的场合用它，不能用fromCharString（strlen在第一个
   0字节处停下，字符串被截断，见.ai_changes/0.1/205）。 */
viola$lang$string *viola$lang$string$fromCharStringN(const char *str, size_t len);

/* 由静态存储的UTF-16码元数组构造字符串（见.ai_changes/0.1/205）：不复制数据，
   data直接指向传入的数组（length为0时data=NULL），析构时不释放该数组。
   编译器生成的字符串字面量用它（数据放在static数组里）。 */
viola$lang$string *viola$lang$string$fromStaticData(const viola$lang$uint16 *data, size_t length);

/* 由**拥有所有权**的UTF-16码元数组构造字符串（见.ai_changes/0.1/263）：
   data按堆分配、字符串对象接管它，析构时释放（$dataStatic=0）；length为0时
   释放data并置data为NULL。编译器生成的数组toString据此把逐元素渲染的片段
   一次拼接进一个缓冲区（字符串内容不可变，故可安全接管）。 */
viola$lang$string *viola$lang$string$fromOwnedData(viola$lang$uint16 *data, size_t length);

/* 字符串方法（实现于string.c） */
void viola$lang$string$__new__$_0(viola$lang$ptr data, viola$lang$string **this,
                                  viola$threads$Listener *listener);
void viola$lang$string$__del__$_0(viola$lang$string *_this, viola$threads$Listener *listener);
void viola$lang$string$__add__$_0(viola$lang$string *_this, viola$lang$string *s,
                                  viola$lang$string **result, viola$threads$Listener *listener);
void viola$lang$string$__eq__$_0(viola$lang$string *_this, viola$lang$string *s,
                                 viola$lang$bool *result, viola$threads$Listener *listener);
void viola$lang$string$__ge__$_0(viola$lang$string *_this, viola$lang$string *s,
                                 viola$lang$bool *result, viola$threads$Listener *listener);
void viola$lang$string$__getitem__$_0(viola$lang$string *_this, viola$lang$int64 index,
                                      viola$lang$string **ch, viola$threads$Listener *listener);
void viola$lang$string$__getitem__$_1(viola$lang$string *_this, viola$lang$slice *s,
                                      viola$lang$string **result, viola$threads$Listener *listener);
void viola$lang$string$__gt__$_0(viola$lang$string *_this, viola$lang$string *s,
                                 viola$lang$bool *result, viola$threads$Listener *listener);
void viola$lang$string$__le__$_0(viola$lang$string *_this, viola$lang$string *s,
                                 viola$lang$bool *result, viola$threads$Listener *listener);
void viola$lang$string$__lt__$_0(viola$lang$string *_this, viola$lang$string *s,
                                 viola$lang$bool *result, viola$threads$Listener *listener);
void viola$lang$string$__mul__$_0(viola$lang$string *_this, viola$lang$uint64 times,
                                  viola$lang$string **result, viola$threads$Listener *listener);
void viola$lang$string$__ne__$_0(viola$lang$string *_this, viola$lang$string *s,
                                 viola$lang$bool *result, viola$threads$Listener *listener);
void viola$lang$string$__rmul__$_0(viola$lang$string *_this, viola$lang$uint64 times,
                                   viola$lang$string **result, viola$threads$Listener *listener);
void viola$lang$string$concat$_0(viola$lang$string *_this, viola$lang$string *s,
                                 viola$lang$string **result, viola$threads$Listener *listener);
void viola$lang$string$endswith$_0(viola$lang$string *_this, viola$lang$string *s,
                                   viola$lang$bool *result, viola$threads$Listener *listener);
void viola$lang$string$endsWith$_0(viola$lang$string *_this, viola$lang$string *s,
                                   viola$lang$bool *result, viola$threads$Listener *listener);
void viola$lang$string$isascii$_0(viola$lang$string *_this, viola$lang$bool *result,
                                  viola$threads$Listener *listener);
void viola$lang$string$join$_0(viola$lang$string *_this, viola$lang$string$$array *s,
                               viola$lang$string **result, viola$threads$Listener *listener);
void viola$lang$string$length$_0(viola$lang$string *_this, viola$lang$uint64 *result,
                                 viola$threads$Listener *listener);
void viola$lang$string$lower$_0(viola$lang$string *_this, viola$lang$string **result,
                                viola$threads$Listener *listener);
void viola$lang$string$replace$_0(viola$lang$string *_this, viola$lang$string *old,
                                  viola$lang$string *new, viola$lang$string **result,
                                  viola$threads$Listener *listener);
void viola$lang$string$repeat$_0(viola$lang$string *_this, viola$lang$uint64 times,
                                 viola$lang$string **result, viola$threads$Listener *listener);
void viola$lang$string$rsplit$_0(viola$lang$string *_this, viola$lang$string *s,
                                 viola$lang$string$$array **results,
                                 viola$threads$Listener *listener);
void viola$lang$string$rsplit$_1(viola$lang$string *_this, viola$lang$string *s,
                                 viola$lang$uint64 maxsplit, viola$lang$string$$array **results,
                                 viola$threads$Listener *listener);
void viola$lang$string$slice$_0(viola$lang$string *_this, viola$lang$int64 start,
                                viola$lang$int64 end, viola$lang$string **result,
                                viola$threads$Listener *listener);
void viola$lang$string$split$_0(viola$lang$string *_this, viola$lang$string *s,
                                viola$lang$string$$array **results,
                                viola$threads$Listener *listener);
void viola$lang$string$split$_1(viola$lang$string *_this, viola$lang$string *s,
                                viola$lang$uint64 maxsplit, viola$lang$string$$array **results,
                                viola$threads$Listener *listener);
void viola$lang$string$startswith$_0(viola$lang$string *_this, viola$lang$string *s,
                                     viola$lang$bool *result, viola$threads$Listener *listener);
void viola$lang$string$startsWith$_0(viola$lang$string *_this, viola$lang$string *s,
                                     viola$lang$bool *result, viola$threads$Listener *listener);
void viola$lang$string$unicode$_0(viola$lang$string *_this, viola$lang$uint16$$array **result,
                                  viola$threads$Listener *listener);
void viola$lang$string$upper$_0(viola$lang$string *_this, viola$lang$string **result,
                                viola$threads$Listener *listener);

/* ================= 0.1新增方法 ================= */
void viola$lang$string$count$_0(viola$lang$string *_this, viola$lang$string *sub,
                                viola$lang$uint32 *result, viola$threads$Listener *listener);
void viola$lang$string$find$_0(viola$lang$string *_this, viola$lang$string *sub,
                               viola$lang$uint32 *result, viola$threads$Listener *listener);
void viola$lang$string$rfind$_0(viola$lang$string *_this, viola$lang$string *sub,
                                viola$lang$uint32 *result, viola$threads$Listener *listener);
void viola$lang$string$index$_0(viola$lang$string *_this, viola$lang$string *sub,
                                viola$lang$uint32 *result, viola$threads$Listener *listener);
void viola$lang$string$rindex$_0(viola$lang$string *_this, viola$lang$string *sub,
                                 viola$lang$uint32 *result, viola$threads$Listener *listener);
void viola$lang$string$float$_0(viola$lang$string *_this, viola$lang$float64 *result,
                                viola$threads$Listener *listener);
void viola$lang$string$int$_0(viola$lang$string *_this, viola$lang$int64 *result,
                              viola$threads$Listener *listener);
void viola$lang$string$int$_1(viola$lang$string *_this, viola$lang$uint8 base,
                              viola$lang$int64 *result, viola$threads$Listener *listener);
void viola$lang$string$fromInt$_0(viola$lang$int64 value, viola$lang$string **result,
                                  viola$threads$Listener *listener);
void viola$lang$string$fromInt$_1(viola$lang$int64 value, viola$lang$uint8 base,
                                  viola$lang$string **result, viola$threads$Listener *listener);
void viola$lang$string$fromFloat$_0(viola$lang$float64 value, viola$lang$string **result,
                                    viola$threads$Listener *listener);
void viola$lang$string$isalnum$_0(viola$lang$string *_this, viola$lang$bool *result,
                                  viola$threads$Listener *listener);
void viola$lang$string$isalpha$_0(viola$lang$string *_this, viola$lang$bool *result,
                                  viola$threads$Listener *listener);
void viola$lang$string$isdecimal$_0(viola$lang$string *_this, viola$lang$bool *result,
                                    viola$threads$Listener *listener);
void viola$lang$string$isdigit$_0(viola$lang$string *_this, viola$lang$bool *result,
                                  viola$threads$Listener *listener);
void viola$lang$string$isidentifier$_0(viola$lang$string *_this, viola$lang$bool *result,
                                       viola$threads$Listener *listener);
void viola$lang$string$islower$_0(viola$lang$string *_this, viola$lang$bool *result,
                                  viola$threads$Listener *listener);
void viola$lang$string$isnumeric$_0(viola$lang$string *_this, viola$lang$bool *result,
                                    viola$threads$Listener *listener);
void viola$lang$string$isprintable$_0(viola$lang$string *_this, viola$lang$bool *result,
                                      viola$threads$Listener *listener);
void viola$lang$string$isspace$_0(viola$lang$string *_this, viola$lang$bool *result,
                                  viola$threads$Listener *listener);
void viola$lang$string$isupper$_0(viola$lang$string *_this, viola$lang$bool *result,
                                  viola$threads$Listener *listener);
void viola$lang$string$ljust$_0(viola$lang$string *_this, viola$lang$uint32 length,
                                viola$lang$string *fillChar, viola$lang$string **result,
                                viola$threads$Listener *listener);
void viola$lang$string$lstrip$_0(viola$lang$string *_this, viola$lang$string **result,
                                 viola$threads$Listener *listener);
void viola$lang$string$lstrip$_1(viola$lang$string *_this, viola$lang$string *toRemove,
                                 viola$lang$string **result, viola$threads$Listener *listener);
void viola$lang$string$rjust$_0(viola$lang$string *_this, viola$lang$uint32 length,
                                viola$lang$string *fillChar, viola$lang$string **result,
                                viola$threads$Listener *listener);
void viola$lang$string$rstrip$_0(viola$lang$string *_this, viola$lang$string **result,
                                 viola$threads$Listener *listener);
void viola$lang$string$rstrip$_1(viola$lang$string *_this, viola$lang$string *toRemove,
                                 viola$lang$string **result, viola$threads$Listener *listener);
void viola$lang$string$strip$_0(viola$lang$string *_this, viola$lang$string **result,
                                viola$threads$Listener *listener);
void viola$lang$string$strip$_1(viola$lang$string *_this, viola$lang$string *toRemove,
                                viola$lang$string **result, viola$threads$Listener *listener);
void viola$lang$string$swapcase$_0(viola$lang$string *_this, viola$lang$string **result,
                                   viola$threads$Listener *listener);
void viola$lang$string$zfill$_0(viola$lang$string *_this, viola$lang$uint32 length,
                                viola$lang$string **result, viola$threads$Listener *listener);
void viola$lang$string$replace$_1(viola$lang$string *_this, viola$lang$string *old,
                                  viola$lang$string *new, viola$lang$uint32 count,
                                  viola$lang$string **result, viola$threads$Listener *listener);

/* 前后缀移除与字节编解码（与CPython的同名方法对齐，实现见string.c）。
   removeprefix/removesuffix在空前缀（后缀）或不匹配时返回原值的新引用；
   encode返回新建的uint8数组（长度0时data为NULL，与空数组的既有约定一致），
   decode是静态方法、返回新建的字符串。编码名支持utf-8/utf8、
   ascii/us-ascii、latin-1/iso-8859-1（大小写不敏感），未知编码上报
   LookupError，无法编解码的输入上报ValueError。 */
void viola$lang$string$removeprefix$_0(viola$lang$string *_this, viola$lang$string *prefix,
                                       viola$lang$string **result, viola$threads$Listener *listener);
void viola$lang$string$removesuffix$_0(viola$lang$string *_this, viola$lang$string *suffix,
                                       viola$lang$string **result, viola$threads$Listener *listener);
void viola$lang$string$encode$_0(viola$lang$string *_this, viola$lang$uint8$$array **result,
                                 viola$threads$Listener *listener);
void viola$lang$string$encode$_1(viola$lang$string *_this, viola$lang$string *encoding,
                                 viola$lang$uint8$$array **result, viola$threads$Listener *listener);
void viola$lang$string$decode$_0(viola$lang$uint8$$array *data, viola$lang$string **result,
                                 viola$threads$Listener *listener);
void viola$lang$string$decode$_1(viola$lang$uint8$$array *data, viola$lang$string *encoding,
                                 viola$lang$string **result, viola$threads$Listener *listener);

/* 第269轮新增（CPython对齐，见.ai_changes/0.1/269）：
   capitalize/title/casefold只映射ASCII字母（与lower/upper/swapcase的既有
   口径一致，非ASCII码点原样保留，属已知偏离）；center的填充字符取fillChar的
   第一个码元（空串按空格，与ljust/rjust同）；partition按首次出现切成三段
   （未找到给(原串,'','')），rpartition按最后一次出现（未找到给('','',原串)），
   空分隔符抛ValueError("empty separator")（与split同一文案）。 */
void viola$lang$string$capitalize$_0(viola$lang$string *_this, viola$lang$string **result,
                                     viola$threads$Listener *listener);
void viola$lang$string$title$_0(viola$lang$string *_this, viola$lang$string **result,
                                viola$threads$Listener *listener);
void viola$lang$string$center$_0(viola$lang$string *_this, viola$lang$uint32 width,
                                 viola$lang$string **result, viola$threads$Listener *listener);
void viola$lang$string$center$_1(viola$lang$string *_this, viola$lang$uint32 width,
                                 viola$lang$string *fillChar, viola$lang$string **result,
                                 viola$threads$Listener *listener);
void viola$lang$string$casefold$_0(viola$lang$string *_this, viola$lang$string **result,
                                   viola$threads$Listener *listener);
void viola$lang$string$partition$_0(viola$lang$string *_this, viola$lang$string *sep,
                                    viola$lang$string **before, viola$lang$string **middle,
                                    viola$lang$string **after,
                                    viola$threads$Listener *listener);
void viola$lang$string$rpartition$_0(viola$lang$string *_this, viola$lang$string *sep,
                                     viola$lang$string **before, viola$lang$string **middle,
                                     viola$lang$string **after,
                                     viola$threads$Listener *listener);

/* 值到字符串的转换（x.toString()按x的静态类型解析到这些静态函数，
   见.ai_changes/0.1/166）。参数为值本身，结果为新建的字符串。 */
void viola$lang$string$_int32ToString$_0(viola$lang$int32 value, viola$lang$string **result,
                                         viola$threads$Listener *listener);
void viola$lang$string$_int64ToString$_0(viola$lang$int64 value, viola$lang$string **result,
                                         viola$threads$Listener *listener);
void viola$lang$string$_uint32ToString$_0(viola$lang$uint32 value, viola$lang$string **result,
                                          viola$threads$Listener *listener);
void viola$lang$string$_uint64ToString$_0(viola$lang$uint64 value, viola$lang$string **result,
                                          viola$threads$Listener *listener);
void viola$lang$string$_float64ToString$_0(viola$lang$float64 value, viola$lang$string **result,
                                           viola$threads$Listener *listener);
void viola$lang$string$_boolToString$_0(viola$lang$bool value, viola$lang$string **result,
                                        viola$threads$Listener *listener);
void viola$lang$string$_stringToString$_0(viola$lang$string *value, viola$lang$string **result,
                                          viola$threads$Listener *listener);
/* 容器（数组/元组）toString里的字符串元素：单引号包裹并转义的形态
   （`'ab'`、`'a\nb'`、空串与NULL都是`''`，见.ai_changes/0.1/263）。 */
void viola$lang$string$_quotedToString$_0(viola$lang$string *value, viola$lang$string **result,
                                          viola$threads$Listener *listener);
/* 未定义toString的类的默认转换（形参为对象的void *，见.ai_changes/0.1/175(b)/196） */
void viola$lang$string$_objectToString$_0(viola$lang$ptr value, viola$lang$string **result,
                                          viola$threads$Listener *listener);

/* 空串单例：NULL即空串（手册把null列为string的合法值、口径是空串）的归一目标。
   定义见string.c；该对象永不释放（析构只递减它$parent指向的静态计数）。 */
extern viola$lang$string *viola$lang$string$empty;
/* 把可能是NULL的string归一为非空：NULL按空串口径参与运算（见.ai_changes/0.1/234）。
   各入口在函数体开头对本函数收到的string参数做一次归一，之后按空串的既有逻辑
   执行；非NULL值时本宏是恒等（编译后无开销）。 */
#define VIOLA_STRING_NONNULL(s) ((s) == NULL ? viola$lang$string$empty : (s))
/* 失败报文里嵌入字符串参数的C文本（调用方free）。NULL归一来的空串
   （viola$lang$string$empty）显示为"<NULL>"，与用户显式给出的空串（''）区分开
   （见.ai_changes/0.1/235二.6：234.txt的答复"考虑把其中的'显式空串'（''）替换为
   <NULL>或类似"）；其余与toCharString一致（NULL先经其归一为空串、不返回NULL）。
   empty单例只由
   VIOLA_STRING_NONNULL产出，故指针相等即"来自NULL"。仅用于**报文**：参与运算
   与系统调用的路径仍用toCharString，空路径的行为不变。 */
char *viola$lang$string$toDisplayCharString(const viola$lang$string *str);

#endif /* VIOLA_LANG_STRING_H */
