/* -*- coding: utf-8 -*-
 * viola.io文件读写的编码支持（file.c与encoding.c内部使用，不属于Viola声明）。
 *
 * 编码名在open()时解析成一个编码id，记在file对象上（viola$io$file.encoding）；
 * 之后read/readline/readlines按它解码、write/writelines按它编码。readBytes/
 * writeBytes不经转换，仍按原字节读写。string.encode/decode与open走**同一份**
 * 解析器（fromName）与编解码层（见.ai_changes/0.1/269三），两者接受的编码名集合
 * 一致；差别只在错误处理口径（见下）。
 *
 * 支持的编码（见encoding.c的fromName）：
 *   · 全平台内置：utf-8/utf8/utf_8/cp65001、ascii/us-ascii（含CPython的常用
 *     别名）、latin-1/latin1/iso-8859-1/iso8859-1/cp28591、utf-16/utf-16-le/
 *     utf-16-be（utf-16按BOM判定字节序，无BOM按小端——与CPython在x86/ARM
 *     小端平台上的本地序一致）；
 *   · 仅Windows：经MultiByteToWideChar/WideCharToMultiByte的代码页。除内置
 *     别名表与cp<N>/windows-<N>写法外，本轮（.ai_changes/0.1/269二.9的答复
 *     "考虑使用操作系统库扩大可用的编码名"）再经EnumSystemCodePagesW +
 *     GetCPInfoExW枚举系统支持的代码页、按显示名的记号匹配（如"932
 *     (ANSI/OEM - Japanese Shift-JIS)"可匹配shift-jis/shift/jis等写法），
 *     以及纯数字写法（"936"等，CPython别名同口径）——凡IsValidCodePage且
 *     探测转换可行的代码页都接受；
 *   · 仅POSIX：经iconv（glibc的libc内置接口，无额外链接依赖）接受iconv认识
 *     的编码名（gbk/gb2312/gb18030/big5/big5hkscs/shift_jis/sjis/euc-jp/
 *     euc-kr/cp125x系列/iso-8859-N/koi8-r/koi8-u/utf-32家族/utf-7/若干DOS与
 *     Macintosh代码页等），内置别名表对齐CPython的常用写法；iconv不认识的
 *     名字一律LookupError。
 *
 * 错误口径：open的读写路径里utf-8保持surrogateescape（与既有行为一致，读→写
 * 逐字节保真）；其余编码严格转换，非法字节由调用方按UnicodeDecodeError、
 * 不可编码字符按UnicodeEncodeError上报（269轮UnicodeError族落地后换族；
 * catch (ValueError)经父类链仍接住）。UTF-16的奇数字节数同样是错误。
 * string.encode/decode是一次性**严格**转换（utf-8也严格：孤立代理/非法字节
 * 报UnicodeEncodeError/UnicodeDecodeError，与open的surrogateescape口径
 * 区分），编码名解析与open共享。
 */
#ifndef VIOLA_IO_ENCODING_H
#define VIOLA_IO_ENCODING_H

#include "../runtime.h"
#include <stddef.h>

/* 编码id。0..5是内置固定编号；Windows代码页用0x10000高位标志+代码页号；
   POSIX的iconv编码用0x20000标志+注册表下标（名字字符串保存在encoding.c的
   注册表里），三者互斥，file对象上只需一个uint32字段。 */
enum {
    VIOLA_ENCODING_UTF8 = 0,
    VIOLA_ENCODING_ASCII = 1,
    VIOLA_ENCODING_LATIN1 = 2,
    VIOLA_ENCODING_UTF16LE = 3,
    VIOLA_ENCODING_UTF16BE = 4,
    /* utf-16（不带字节序后缀）：首次解码时按BOM判定，无BOM按小端；
       判定结果会写回file对象的encoding字段，之后按显式字节序处理 */
    VIOLA_ENCODING_UTF16 = 5
};
#define VIOLA_ENCODING_CODEPAGE_FLAG 0x10000u
#define VIOLA_ENCODING_IS_CODEPAGE(id) (((id) & VIOLA_ENCODING_CODEPAGE_FLAG) != 0u)
#define VIOLA_ENCODING_CODEPAGE(id) ((unsigned int)((id) & 0xFFFFu))
#define VIOLA_ENCODING_FROM_CODEPAGE(cp) \
    (VIOLA_ENCODING_CODEPAGE_FLAG | (viola$lang$uint32)(unsigned int)(cp))
#define VIOLA_ENCODING_ICONV_FLAG 0x20000u
#define VIOLA_ENCODING_IS_ICONV(id) (((id) & VIOLA_ENCODING_ICONV_FLAG) != 0u)
#define VIOLA_ENCODING_ICONV_INDEX(id) ((size_t)((id) & 0xFFFFu))
#define VIOLA_ENCODING_FROM_ICONV(index) \
    (VIOLA_ENCODING_ICONV_FLAG | (viola$lang$uint32)(size_t)(index))

/* 把编码名解析为编码id（不区分大小写；'_'、'.'、空格按'-'处理，与CPython的
   名字归一化同口径）。成功返回1并写*encoding；未知名字返回0（由调用方抛
   LookupError("unknown encoding: <名>")）。 */
int viola$io$encoding$fromName(const viola$lang$string *name,
                               viola$lang$uint32 *encoding);

/* 编码id的规范名（错误报文用；Windows代码页形如"cp936"，iconv编码是注册时
   记下的CPython规范名）。 */
const char *viola$io$encoding$name(viola$lang$uint32 encoding);

/* 是否为UTF-16家族（含按BOM自动判定的utf-16）。 */
int viola$io$encoding$isUtf16(viola$lang$uint32 encoding);

/* UTF-16的字节序：显式LE/BE原样返回；UTF16（自动）按bytes开头的BOM判定，
   无BOM时返回LE（CPython在x86/ARM小端平台上的本地序）。 */
viola$lang$uint32 viola$io$encoding$utf16Order(viola$lang$uint32 encoding,
                                               const unsigned char *bytes,
                                               size_t length);

/* 解码：pendingBytes/pendingLength是file对象上暂存的"上一次限长读取在字符
   中途截断的末尾字节"（按低字节在前打包）。本函数把暂存字节与bytes拼起来，
   非final时再把末尾不完整的字符留回暂存区（下一次调用接着完成），final时
   全部解码（不完整序列按该编码的规则处理：utf-8仍逐字节surrogateescape，
   其余编码报错）。成功返回新字符串（引用计数1）；失败返回NULL、置*failed=1，
   并在errorMessage里给出CPython形状的报文（调用方按UnicodeDecodeError上报）。
   *encoding可能被改写：utf-16自动判定出字节序后改成显式LE/BE。
   iconv编码每次调用重置转换状态（无状态编码正确；ISO-2022/UTF-7这类带
   转义状态的编码在跨边界限长读取下可能不可靠，属已知限制，见.ai_changes/0.1/
   269五·O）。 */
viola$lang$string *viola$io$encoding$decodeStream(
        viola$lang$uint32 *encoding,
        viola$lang$uint64 *pendingBytes, viola$lang$uint32 *pendingLength,
        const unsigned char *bytes, size_t length, int final,
        char *errorMessage, size_t errorCapacity, int *failed);

/* 编码：atStart表示当前流位置为0（utf-16要写出BOM）。返回malloc分配的
   缓冲区（末尾追加'\0'，长度按*outLength——内容可含U+0000），调用方free。
   失败返回NULL、置*failed=1并给出报文（调用方按UnicodeEncodeError上报）。 */
char *viola$io$encoding$encodeStream(
        viola$lang$uint32 encoding, const viola$lang$string *s, int atStart,
        size_t *outLength, char *errorMessage, size_t errorCapacity, int *failed);

/* 一次性严格编码（string.encode用，见.ai_changes/0.1/269三）：与encodeStream的
   差别只在utf-8——严格模式下孤立代理报错而不是按surrogateescape写回字节；
   其余编码与encodeStream(atStart=1)同口径（utf-16自动判定带BOM）。
   返回malloc缓冲区（末尾追加'\0'，长度按*outLength），调用方free；失败返回
   NULL、置*failed=1并给出CPython形状报文（调用方按UnicodeEncodeError上报）。 */
char *viola$io$encoding$encodeStrict(
        viola$lang$uint32 encoding, const viola$lang$string *s,
        size_t *outLength, char *errorMessage, size_t errorCapacity, int *failed);

/* 一次性严格解码（string.decode用）：无暂存、按final处理；utf-8严格校验
   （非法字节/截断/过长编码/代理码点报错，报文与CPython的strict错误处理器
   一致），与open的surrogateescape口径区分；其余编码同decodeStream(final=1)。 */
viola$lang$string *viola$io$encoding$decodeStrict(
        viola$lang$uint32 encoding, const unsigned char *bytes, size_t length,
        char *errorMessage, size_t errorCapacity, int *failed);

#endif /* VIOLA_IO_ENCODING_H */
