/* -*- coding: utf-8 -*-
 * viola.io文件读写的编码实现：编码名解析、UTF-8/UTF-16/单字节编码与
 * Windows代码页的双向转换、限长读取的增量解码状态；第269轮（.ai_changes/0.1/
 * 269二.9的答复"考虑使用操作系统库扩大可用的编码名"）起经操作系统库扩大
 * 编码名接受面——Windows侧用EnumSystemCodePagesW/GetCPInfoExW枚举系统
 * 代码页，POSIX侧用iconv（glibc的libc内置接口，链接无需-liconv）。
 * string.encode/decode与open共用本文件的解析器与编解码层（见encoding.h），
 * 差别只在错误处理口径（open的utf-8是surrogateescape；string侧严格）。
 *
 * 口径见encoding.h的文件头。这里只被io/file.c与lang/string.c调用，不属于
 * Viola声明（没有对应的.vla条目，异步包装生成器也不会为它们生成$async）。
 *
 * 线程：open的解析与全部转换在FileRequest的处理器里执行（主线程串行），
 * string.encode/decode在调用线程执行；iconv注册表用互斥锁保护（append-
 * only、条目不释放）。错误文本在这里当场构造好交给入口上报——与file.c的
 * errno当场取走同一模型。
 */
#include "encoding.h"
#include "../lang/string.h"

#include <errno.h>
#include <limits.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#include <windows.h>
#else
#include <iconv.h>
#endif

/* ================= 编码名解析 ================= */

/* 归一化缓冲上限：支持的名字都很短；更长的名字必然未知。 */
#define VIOLA_ENCODING_NAME_CAPACITY 64u

/* 编码名归一化：ASCII小写，'_'、'.'、空格按'-'处理（CPython的
   encodings.normalize_encoding把非字母数字都归一为'_'，这里统一成'-'，
   使utf_8/UTF-8/utf8/UTF_8都落到同一别名上）。名字含非ASCII码元时不可能
   是已知编码，返回0。 */
static int violaEncodingNormalizeName(const viola$lang$string *name, char *out,
                                      size_t capacity) {
    viola$lang$uint64 i;
    if (name == NULL || name->length >= capacity) {
        return 0;
    }
    for (i = 0; i < name->length; i++) {
        viola$lang$uint16 unit = name->data[i];
        char c;
        if (unit >= 0x80u) {
            return 0;
        }
        c = (char)unit;
        if (c >= 'A' && c <= 'Z') {
            c = (char)(c + ('a' - 'A'));
        } else if (c == '_' || c == '.' || c == ' ') {
            c = '-';
        }
        out[i] = c;
    }
    out[name->length] = '\0';
    return 1;
}

typedef struct ViolaEncodingAlias {
    const char *alias;
    viola$lang$uint32 encoding;
} ViolaEncodingAlias;

/* 别名表：全平台共有的内置编码（也并入第268轮string.c侧对utf-8/ascii/
   latin-1的CPython常用别名，见.ai_changes/0.1/269三——两处共用同一份解析器，
   集合天然一致）。Windows代码页别名在下面单独列出（POSIX上这些名字必须
   走iconv或按LookupError处理，不能静默当成UTF-8）。 */
static const ViolaEncodingAlias violaEncodingAliases[] = {
    {"utf-8", VIOLA_ENCODING_UTF8},
    {"utf8", VIOLA_ENCODING_UTF8},
    {"utf", VIOLA_ENCODING_UTF8},
    {"u8", VIOLA_ENCODING_UTF8},
    {"cp65001", VIOLA_ENCODING_UTF8},
    {"ascii", VIOLA_ENCODING_ASCII},
    {"us-ascii", VIOLA_ENCODING_ASCII},
    {"us", VIOLA_ENCODING_ASCII},
    {"646", VIOLA_ENCODING_ASCII},
    {"cp367", VIOLA_ENCODING_ASCII},
    {"csascii", VIOLA_ENCODING_ASCII},
    {"ibm367", VIOLA_ENCODING_ASCII},
    {"iso646-us", VIOLA_ENCODING_ASCII},
    {"iso-ir-6", VIOLA_ENCODING_ASCII},
    {"cp20127", VIOLA_ENCODING_ASCII},
    {"ansi-x3-4-1968", VIOLA_ENCODING_ASCII},
    {"ansi-x3-4-1986", VIOLA_ENCODING_ASCII},
    {"iso-646-irv-1991", VIOLA_ENCODING_ASCII},
    {"latin-1", VIOLA_ENCODING_LATIN1},
    {"latin1", VIOLA_ENCODING_LATIN1},
    {"latin", VIOLA_ENCODING_LATIN1},
    {"l1", VIOLA_ENCODING_LATIN1},
    {"8859", VIOLA_ENCODING_LATIN1},
    {"iso8859", VIOLA_ENCODING_LATIN1},
    {"iso8859-1", VIOLA_ENCODING_LATIN1},
    {"iso-8859-1", VIOLA_ENCODING_LATIN1},
    {"cp28591", VIOLA_ENCODING_LATIN1},
    {"cp819", VIOLA_ENCODING_LATIN1},
    {"ibm819", VIOLA_ENCODING_LATIN1},
    {"csisolatin1", VIOLA_ENCODING_LATIN1},
    {"iso-ir-100", VIOLA_ENCODING_LATIN1},
    {"utf-16", VIOLA_ENCODING_UTF16},
    {"utf16", VIOLA_ENCODING_UTF16},
    {"utf-16-le", VIOLA_ENCODING_UTF16LE},
    {"utf-16le", VIOLA_ENCODING_UTF16LE},
    {"utf16-le", VIOLA_ENCODING_UTF16LE},
    {"utf16le", VIOLA_ENCODING_UTF16LE},
    {"utf-16-be", VIOLA_ENCODING_UTF16BE},
    {"utf-16be", VIOLA_ENCODING_UTF16BE},
    {"utf16-be", VIOLA_ENCODING_UTF16BE},
    {"utf16be", VIOLA_ENCODING_UTF16BE},
};

#ifdef _WIN32
/* Windows上额外支持的代码页别名（至少覆盖任务要求的六个族）。命中的名字
   都会被解析成代码页id，实际转换走MultiByteToWideChar/WideCharToMultiByte。 */
static const ViolaEncodingAlias violaEncodingWindowsAliases[] = {
    /* gbk/cp936（CPython的gbk与gb2312共享cp936） */
    {"gbk", VIOLA_ENCODING_FROM_CODEPAGE(936)},
    {"gb2312", VIOLA_ENCODING_FROM_CODEPAGE(936)},
    {"cp936", VIOLA_ENCODING_FROM_CODEPAGE(936)},
    {"windows-936", VIOLA_ENCODING_FROM_CODEPAGE(936)},
    {"ms936", VIOLA_ENCODING_FROM_CODEPAGE(936)},
    {"euc-cn", VIOLA_ENCODING_FROM_CODEPAGE(936)},
    {"euccn", VIOLA_ENCODING_FROM_CODEPAGE(936)},
    {"chinese", VIOLA_ENCODING_FROM_CODEPAGE(936)},
    {"gb-2312", VIOLA_ENCODING_FROM_CODEPAGE(936)},
    /* gb18030/cp54936 */
    {"gb18030", VIOLA_ENCODING_FROM_CODEPAGE(54936)},
    {"cp54936", VIOLA_ENCODING_FROM_CODEPAGE(54936)},
    {"windows-54936", VIOLA_ENCODING_FROM_CODEPAGE(54936)},
    /* big5/cp950 */
    {"big5", VIOLA_ENCODING_FROM_CODEPAGE(950)},
    {"big-5", VIOLA_ENCODING_FROM_CODEPAGE(950)},
    {"cp950", VIOLA_ENCODING_FROM_CODEPAGE(950)},
    {"windows-950", VIOLA_ENCODING_FROM_CODEPAGE(950)},
    /* shift_jis/cp932 */
    {"shift-jis", VIOLA_ENCODING_FROM_CODEPAGE(932)},
    {"shiftjis", VIOLA_ENCODING_FROM_CODEPAGE(932)},
    {"sjis", VIOLA_ENCODING_FROM_CODEPAGE(932)},
    {"s-jis", VIOLA_ENCODING_FROM_CODEPAGE(932)},
    {"cp932", VIOLA_ENCODING_FROM_CODEPAGE(932)},
    {"windows-932", VIOLA_ENCODING_FROM_CODEPAGE(932)},
    {"ms-kanji", VIOLA_ENCODING_FROM_CODEPAGE(932)},
    {"x-sjis", VIOLA_ENCODING_FROM_CODEPAGE(932)},
    /* euc-kr/cp949 */
    {"euc-kr", VIOLA_ENCODING_FROM_CODEPAGE(949)},
    {"euckr", VIOLA_ENCODING_FROM_CODEPAGE(949)},
    {"cp949", VIOLA_ENCODING_FROM_CODEPAGE(949)},
    {"windows-949", VIOLA_ENCODING_FROM_CODEPAGE(949)},
    {"uhc", VIOLA_ENCODING_FROM_CODEPAGE(949)},
    {"ksc-5601", VIOLA_ENCODING_FROM_CODEPAGE(949)},
    {"ks-c-5601-1987", VIOLA_ENCODING_FROM_CODEPAGE(949)},
    {"ks-c-5601-1989", VIOLA_ENCODING_FROM_CODEPAGE(949)},
    {"korean", VIOLA_ENCODING_FROM_CODEPAGE(949)},
    /* euc-jp/cp51932（270轮补：与POSIX侧的iconv别名表对齐——CPython的euc_jp
       在Windows对应系统代码页51932；未安装该代码页的系统上解析仍失败、
       按未知编码LookupError，与"已安装且可转换"的接受面口径一致，见
       .ai_changes/0.1/270五） */
    {"euc-jp", VIOLA_ENCODING_FROM_CODEPAGE(51932)},
    {"eucjp", VIOLA_ENCODING_FROM_CODEPAGE(51932)},
    {"ujis", VIOLA_ENCODING_FROM_CODEPAGE(51932)},
    {"u-jis", VIOLA_ENCODING_FROM_CODEPAGE(51932)},
    /* cp1252/windows-1252 */
    {"cp1252", VIOLA_ENCODING_FROM_CODEPAGE(1252)},
    {"windows-1252", VIOLA_ENCODING_FROM_CODEPAGE(1252)},
};
#endif

/* 数字形式的代码页名（cp<N>/windows-<N>/ms<N>/纯数字"936"，CPython别名含
   纯数字写法如'936'/'1252'，见.ai_changes/0.1/269三）。成功返回1并写*cp。 */
static int violaEncodingParseCodepageName(const char *name, unsigned int *cp) {
    const char *digits;
    unsigned long value = 0;
    if (strncmp(name, "windows-", 8) == 0) {
        digits = name + 8;
    } else if (strncmp(name, "cp", 2) == 0) {
        digits = name + 2;
        if (*digits == '-') {
            digits++;
        }
    } else if (strncmp(name, "ms", 2) == 0 && name[2] >= '0' && name[2] <= '9') {
        digits = name + 2;
    } else if (name[0] >= '0' && name[0] <= '9') {
        digits = name;
    } else {
        return 0;
    }
    if (*digits == '\0') {
        return 0;
    }
    for (; *digits != '\0'; digits++) {
        unsigned digit;
        if (*digits < '0' || *digits > '9') {
            return 0;
        }
        digit = (unsigned)(*digits - '0');
        if (value > (0xFFFFFFFFul - digit) / 10ul) {
            return 0;
        }
        value = value * 10ul + digit;
    }
    *cp = (unsigned int)value;
    return 1;
}

/* 特殊代码页号映射到本库的专用编码（全平台可用，因为unicode/ascii/latin-1
   在POSIX上也有实现）；其余代码页只在Windows上接受。 */
static int violaEncodingSpecialCodepage(unsigned int cp, viola$lang$uint32 *encoding) {
    switch (cp) {
    case 65001:    /* UTF-8 */
        *encoding = VIOLA_ENCODING_UTF8;
        return 1;
    case 20127:    /* US-ASCII */
        *encoding = VIOLA_ENCODING_ASCII;
        return 1;
    case 28591:    /* ISO-8859-1 */
        *encoding = VIOLA_ENCODING_LATIN1;
        return 1;
    case 1200:     /* UTF-16LE */
        *encoding = VIOLA_ENCODING_UTF16LE;
        return 1;
    case 1201:     /* UTF-16BE */
        *encoding = VIOLA_ENCODING_UTF16BE;
        return 1;
    default:
        return 0;
    }
}

#ifdef _WIN32

/* 探测转换：IsValidCodePage对UTF-32（12000/12001）这类代码页也返回TRUE，但
   MultiByteToWideChar实际不支持它们。接受一个代码页前先用"A"做一次往返
   探测，探测不过的名字仍按未知编码处理（见.ai_changes/0.1/269三）。
   UTF-7（65000）显式排除：Windows与glibc的UTF-7转换都与CPython的utf-7
   编码有出入（glibc实测编码器截断base64尾巴、往返丢字符），接受它会静默
   产生坏数据，故两平台一致按未知编码处理（差异见.ai_changes/0.1/269五·O）。 */
static int violaEncodingCodepageUsable(unsigned int cp) {
    wchar_t scratch[8];
    if (cp == 65000u) {
        return 0;
    }
    return MultiByteToWideChar((UINT)cp, 0, "A", 1, scratch, 8) > 0;
}

/* EnumSystemCodePagesW的回调：把代码页号追加到数组（Windows支持的最大代码页
   号65535，数组上限512远多于实测安装量）。 */
static unsigned int violaEncodingCodepageList[512];
static size_t violaEncodingCodepageCount = 0;
static int violaEncodingCodepageListReady = 0;
static pthread_mutex_t violaEncodingCodepageLock = PTHREAD_MUTEX_INITIALIZER;

static BOOL CALLBACK violaEncodingCollectCodepage(LPWSTR name) {
    wchar_t *end = NULL;
    unsigned long cp;
    if (violaEncodingCodepageCount >=
        sizeof(violaEncodingCodepageList) / sizeof(violaEncodingCodepageList[0])) {
        return TRUE;
    }
    cp = wcstoul(name, &end, 10);
    if (end != name && cp <= 0xFFFFul) {
        violaEncodingCodepageList[violaEncodingCodepageCount++] = (unsigned int)cp;
    }
    return TRUE;
}

/* 系统代码页枚举（一次性，append-only；CP_INSTALLED取不到时退回CP_SUPPORTED）。
   第269轮用GetCPInfoExW的显示名扩大编码名接受面（.ai_changes/0.1/269二.9的答复）。 */
static void violaEncodingEnsureCodepageList(void) {
    pthread_mutex_lock(&violaEncodingCodepageLock);
    if (!violaEncodingCodepageListReady) {
        if (!EnumSystemCodePagesW(violaEncodingCollectCodepage, CP_INSTALLED) ||
            violaEncodingCodepageCount == 0) {
            violaEncodingCodepageCount = 0;
            EnumSystemCodePagesW(violaEncodingCollectCodepage, CP_SUPPORTED);
        }
        violaEncodingCodepageListReady = 1;
    }
    pthread_mutex_unlock(&violaEncodingCodepageLock);
}

/* 把CPINFOEXW的显示名（如"932 (ANSI/OEM - Japanese Shift-JIS)"）切成ASCII
   记号序列（字母数字），与归一化查询名比对：单个记号（"gbk"、"big5"）与相邻
   记号的'-'连接（"shift-jis"、"iso-8859-2"）都尝试。270轮起要求**恰有一个**
   系统代码页命中：通用词记号（"ansi"/"oem"/"japanese"等）通常被多个代码页的
   显示名共享，按枚举序取第一个会随机器漂移——歧义名一律按未知编码拒绝
   （与CPython对这些名字抛LookupError一致）。恰有一个命中且探测转换可行时
   返回1并写*cp。 */
static int violaEncodingCodepageByDisplayName(const char *query, unsigned int *cp) {
    size_t i;
    /* 270轮：命中的候选收集（去重后的命中个数；>1即歧义名，拒绝） */
    unsigned int matchCp = 0;
    size_t matchCount = 0;
    violaEncodingEnsureCodepageList();
    pthread_mutex_lock(&violaEncodingCodepageLock);
    for (i = 0; i < violaEncodingCodepageCount; i++) {
        unsigned int candidate = violaEncodingCodepageList[i];
        CPINFOEXW info;
        char tokens[16][24];
        size_t tokenCount = 0;
        const wchar_t *p;
        if (!GetCPInfoExW((UINT)candidate, 0, &info)) {
            continue;
        }
        /* 提取记号（ASCII字母数字；超长的名字只取前16个记号——足够覆盖
           "ANSI/OEM - Japanese Shift-JIS"这类命名） */
        p = info.CodePageName;
        while (*p != L'\0' && tokenCount < 16u) {
            size_t length = 0;
            while (*p != L'\0' &&
                   !((*p >= L'A' && *p <= L'Z') || (*p >= L'a' && *p <= L'z') ||
                     (*p >= L'0' && *p <= L'9'))) {
                p++;
            }
            if (*p == L'\0') {
                break;
            }
            while ((*p >= L'A' && *p <= L'Z') || (*p >= L'a' && *p <= L'z') ||
                   (*p >= L'0' && *p <= L'9')) {
                char c;
                if (length + 1u >= sizeof(tokens[0])) {
                    break;
                }
                c = (char)*p;
                if (c >= 'A' && c <= 'Z') {
                    c = (char)(c + ('a' - 'A'));
                }
                tokens[tokenCount][length++] = c;
                p++;
            }
            tokens[tokenCount][length] = '\0';
            tokenCount++;
        }
        /* 从每个记号出发，向后逐个拼接'-'连接的串与查询名比对 */
        {
            size_t start;
            int found = 0;
            for (start = 0; start < tokenCount && !found; start++) {
                char joined[VIOLA_ENCODING_NAME_CAPACITY];
                size_t joinedLength = 0;
                size_t end;
                for (end = start; end < tokenCount; end++) {
                    size_t t;
                    size_t add = strlen(tokens[end]);
                    if (joinedLength + add + (end > start ? 1u : 0u) + 1u >
                        sizeof(joined)) {
                        break;
                    }
                    if (end > start) {
                        joined[joinedLength++] = '-';
                    }
                    for (t = 0; t < add; t++) {
                        joined[joinedLength++] = tokens[end][t];
                    }
                    joined[joinedLength] = '\0';
                    if (strcmp(joined, query) == 0) {
                        found = 1;
                        break;
                    }
                }
            }
            /* 270轮修：命中不再立即返回——同一记号串（如"ansi"/"oem"/
               "japanese"这类通用词）可能被**多个**代码页的显示名产生，先
               收集全部命中、恰有一个时才接受：枚举序不再影响映射，歧义名
               一律按未知编码拒绝（CPython对这类名字同样抛LookupError）。
               见.ai_changes/0.1/270五。 */
            if (found && violaEncodingCodepageUsable(candidate) &&
                (matchCount == 0 || matchCp != candidate)) {
                if (matchCount < 16u) {
                    matchCount++;
                }
                matchCp = candidate;
            }
        }
    }
    pthread_mutex_unlock(&violaEncodingCodepageLock);
    if (matchCount == 1) {
        *cp = matchCp;
        return 1;
    }
    return 0;
}

#else /* !_WIN32 */

/* ================= iconv（POSIX；glibc的libc内置接口，链接无需-liconv） =================

   iconv不认识的编码名在open/string.encode处仍抛LookupError；认识的名字注册到
   append-only注册表（互斥锁保护append，条目不释放），编码id用0x20000标志+
   下标表示（见encoding.h）。注册表上限4096——实际用到的编码名屈指可数，溢出
   按未知编码处理（记为.ai_changes/0.1/269五·O的已知限制）。 */

typedef struct ViolaEncodingIconvEntry {
    char *probe;      /* iconv_open用的名字 */
    char *display;    /* CPython规范名（错误报文与name()用） */
} ViolaEncodingIconvEntry;

#define VIOLA_ENCODING_ICONV_CAPACITY 4096u
static ViolaEncodingIconvEntry violaEncodingIconvRegistry[VIOLA_ENCODING_ICONV_CAPACITY];
static size_t violaEncodingIconvCount = 0;
static pthread_mutex_t violaEncodingIconvLock = PTHREAD_MUTEX_INITIALIZER;

/* CPython常用别名 → iconv探测名/规范显示名的静态映射（probe为NULL时用alias
   本身探测）。只列CPython认识而glibc的iconv名字匹配宽松度不足以命中的写法，
   以及错误报文要对齐CPython规范名的写法；iconv直接认识的名字（如"shift-jis"
   本身）不必列出，走探测兜底。映射表与第268轮Windows静态别名表对齐同一批
   编码族（见.ai_changes/0.1/269三）。 */
typedef struct ViolaEncodingIconvAlias {
    const char *alias;
    const char *probe;
    const char *display;
} ViolaEncodingIconvAlias;

static const ViolaEncodingIconvAlias violaEncodingIconvAliases[] = {
    /* gbk/cp936 */
    {"gbk", "GBK", "gbk"},
    {"cp936", "CP936", "gbk"},
    {"windows-936", "CP936", "gbk"},
    {"ms936", "MS936", "gbk"},
    {"936", "CP936", "gbk"},
    /* gb2312 */
    {"gb2312", "GB2312", "gb2312"},
    {"euc-cn", "EUC-CN", "gb2312"},
    {"euccn", "EUCCN", "gb2312"},
    {"chinese", "GB2312", "gb2312"},
    {"gb-2312", "GB2312", "gb2312"},
    /* gb18030 */
    {"gb18030", "GB18030", "gb18030"},
    {"cp54936", "CP54936", "gb18030"},
    {"windows-54936", "CP54936", "gb18030"},
    /* big5/cp950 */
    {"big5", "BIG5", "big5"},
    {"big-5", "BIG5", "big5"},
    {"csbig5", "BIG5", "big5"},
    {"cp950", "CP950", "cp950"},
    {"windows-950", "CP950", "cp950"},
    {"950", "CP950", "cp950"},
    /* big5-hkscs */
    {"big5hkscs", "BIG5HKSCS", "big5hkscs"},
    {"big5-hkscs", "BIG5HKSCS", "big5hkscs"},
    /* shift_jis/cp932（CPython的cp932是Windows扩展表，glibc的SHIFT_JIS缺
       部分扩展字符——如0xff在cp932下解码为私用区字符——属已知限制，见
       .ai_changes/0.1/269五·O） */
    {"shift-jis", "SHIFT_JIS", "shift_jis"},
    {"shiftjis", "SHIFT_JIS", "shift_jis"},
    {"sjis", "SJIS", "shift_jis"},
    {"s-jis", "SHIFT_JIS", "shift_jis"},
    {"csshiftjis", "CSSHIFTJIS", "shift_jis"},
    {"x-sjis", "SJIS", "shift_jis"},
    {"ms-kanji", "SHIFT_JIS", "shift_jis"},
    {"mskanji", "SHIFT_JIS", "shift_jis"},
    {"cp932", "CP932", "cp932"},
    {"windows-932", "CP932", "cp932"},
    {"932", "CP932", "cp932"},
    /* euc-jp */
    {"euc-jp", "EUC-JP", "euc_jp"},
    {"eucjp", "EUCJP", "euc_jp"},
    {"ujis", "UJIS", "euc_jp"},
    {"u-jis", "EUC-JP", "euc_jp"},
    /* euc-kr/cp949 */
    {"euc-kr", "EUC-KR", "euc_kr"},
    {"euckr", "EUCKR", "euc_kr"},
    {"ksc-5601", "EUC-KR", "euc_kr"},
    {"ksc5601", "EUC-KR", "euc_kr"},
    {"ks-c-5601-1987", "EUC-KR", "euc_kr"},
    {"ks-c-5601-1989", "EUC-KR", "euc_kr"},
    {"korean", "EUC-KR", "euc_kr"},
    {"cp949", "CP949", "cp949"},
    {"windows-949", "CP949", "cp949"},
    {"uhc", "UHC", "cp949"},
    {"949", "CP949", "cp949"},
    /* koi8 */
    {"koi8-r", "KOI8-R", "koi8-r"},
    {"koi8-u", "KOI8-U", "koi8-u"},
    /* utf-32家族：glibc不认识utf-32-le/utf-32-be写法，探测名用UTF-32LE/
       UTF-32BE（见.ai_changes/0.1/269三）。utf-32的BOM与字节序由iconv的
       UTF-32自行处理。 */
    {"utf-32", "UTF-32", "utf-32"},
    {"utf32", "UTF-32", "utf-32"},
    {"u32", "UTF-32", "utf-32"},
    {"utf-32-le", "UTF-32LE", "utf-32-le"},
    {"utf-32le", "UTF-32LE", "utf-32-le"},
    {"utf32-le", "UTF-32LE", "utf-32-le"},
    {"utf32le", "UTF-32LE", "utf-32-le"},
    {"utf-32-be", "UTF-32BE", "utf-32-be"},
    {"utf-32be", "UTF-32BE", "utf-32-be"},
    {"utf32-be", "UTF-32BE", "utf-32-be"},
    {"utf32be", "UTF-32BE", "utf-32-be"},
    /* mac_roman：glibc的名字是MACINTOSH */
    {"mac-roman", "MACINTOSH", "mac-roman"},
    {"macroman", "MACINTOSH", "mac-roman"},
    {"mac", "MACINTOSH", "mac-roman"},
    /* cp125x/windows-125x与DOS代码页：CPython里都是charmap编码，错误报文名
       一律是'charmap'（见.ai_changes/0.1/269三的CPython差分口径） */
    {"cp1250", "CP1250", "charmap"},
    {"cp1251", "CP1251", "charmap"},
    {"cp1252", "CP1252", "charmap"},
    {"cp1253", "CP1253", "charmap"},
    {"cp1254", "CP1254", "charmap"},
    {"cp1255", "CP1255", "charmap"},
    {"cp1256", "CP1256", "charmap"},
    {"cp1257", "CP1257", "charmap"},
    {"cp1258", "CP1258", "charmap"},
    {"windows-1250", "CP1250", "charmap"},
    {"windows-1251", "CP1251", "charmap"},
    {"windows-1252", "CP1252", "charmap"},
    {"windows-1253", "CP1253", "charmap"},
    {"windows-1254", "CP1254", "charmap"},
    {"windows-1255", "CP1255", "charmap"},
    {"windows-1256", "CP1256", "charmap"},
    {"windows-1257", "CP1257", "charmap"},
    {"windows-1258", "CP1258", "charmap"},
    {"1250", "CP1250", "charmap"},
    {"1251", "CP1251", "charmap"},
    {"1252", "CP1252", "charmap"},
    {"1253", "CP1253", "charmap"},
    {"1254", "CP1254", "charmap"},
    {"1255", "CP1255", "charmap"},
    {"1256", "CP1256", "charmap"},
    {"1257", "CP1257", "charmap"},
    {"1258", "CP1258", "charmap"},
    {"cp437", "CP437", "charmap"},
    {"cp850", "CP850", "charmap"},
    {"cp852", "CP852", "charmap"},
    {"cp855", "CP855", "charmap"},
    {"cp857", "CP857", "charmap"},
    {"cp860", "CP860", "charmap"},
    {"cp861", "CP861", "charmap"},
    {"cp862", "CP862", "charmap"},
    {"cp863", "CP863", "charmap"},
    {"cp865", "CP865", "charmap"},
    {"cp866", "CP866", "charmap"},
    {"cp869", "CP869", "charmap"},
    {"cp874", "CP874", "charmap"},
    {"ibm437", "IBM437", "charmap"},
    {"ibm850", "IBM850", "charmap"},
    /* iso-8859家族（latin-1在内置别名表）：CPython规范名形如iso8859-N */
    {"iso-8859-2", "ISO-8859-2", "iso8859-2"},
    {"iso-8859-3", "ISO-8859-3", "iso8859-3"},
    {"iso-8859-4", "ISO-8859-4", "iso8859-4"},
    {"iso-8859-5", "ISO-8859-5", "iso8859-5"},
    {"iso-8859-6", "ISO-8859-6", "iso8859-6"},
    {"iso-8859-7", "ISO-8859-7", "iso8859-7"},
    {"iso-8859-8", "ISO-8859-8", "iso8859-8"},
    {"iso-8859-9", "ISO-8859-9", "iso8859-9"},
    {"iso-8859-10", "ISO-8859-10", "iso8859-10"},
    {"iso-8859-11", "ISO-8859-11", "iso8859-11"},
    {"iso-8859-13", "ISO-8859-13", "iso8859-13"},
    {"iso-8859-14", "ISO-8859-14", "iso8859-14"},
    {"iso-8859-15", "ISO-8859-15", "iso8859-15"},
    {"iso-8859-16", "ISO-8859-16", "iso8859-16"},
    {"iso8859-2", "ISO-8859-2", "iso8859-2"},
    {"iso8859-3", "ISO-8859-3", "iso8859-3"},
    {"iso8859-4", "ISO-8859-4", "iso8859-4"},
    {"iso8859-5", "ISO-8859-5", "iso8859-5"},
    {"iso8859-6", "ISO-8859-6", "iso8859-6"},
    {"iso8859-7", "ISO-8859-7", "iso8859-7"},
    {"iso8859-8", "ISO-8859-8", "iso8859-8"},
    {"iso8859-9", "ISO-8859-9", "iso8859-9"},
    {"iso8859-10", "ISO-8859-10", "iso8859-10"},
    {"iso8859-11", "ISO-8859-11", "iso8859-11"},
    {"iso8859-13", "ISO-8859-13", "iso8859-13"},
    {"iso8859-14", "ISO-8859-14", "iso8859-14"},
    {"iso8859-15", "ISO-8859-15", "iso8859-15"},
    {"iso8859-16", "ISO-8859-16", "iso8859-16"},
    {"latin2", "ISO-8859-2", "iso8859-2"},
    {"latin3", "ISO-8859-3", "iso8859-3"},
    {"latin4", "ISO-8859-4", "iso8859-4"},
    {"latin5", "ISO-8859-9", "iso8859-9"},
    {"latin6", "ISO-8859-10", "iso8859-10"},
    {"latin7", "ISO-8859-13", "iso8859-13"},
    {"latin8", "ISO-8859-14", "iso8859-14"},
    {"latin9", "ISO-8859-15", "iso8859-15"},
    {"latin10", "ISO-8859-16", "iso8859-16"},
};

/* 注册（或找到）一个iconv编码。displayName是CPython规范名（NULL时用查询名）。
   成功返回1并写*encoding；注册表满返回0。 */
static int violaEncodingIconvRegister(const char *probeName, const char *displayName,
                                      viola$lang$uint32 *encoding) {
    size_t i;
    iconv_t probe;
    pthread_mutex_lock(&violaEncodingIconvLock);
    for (i = 0; i < violaEncodingIconvCount; i++) {
        if (strcmp(violaEncodingIconvRegistry[i].probe, probeName) == 0) {
            *encoding = VIOLA_ENCODING_FROM_ICONV(i);
            pthread_mutex_unlock(&violaEncodingIconvLock);
            return 1;
        }
    }
    /* 探测iconv是否认识这个名字：双向各试一次（utf-32等编码两个方向的支持
       情况可能不同；只认双向都可用的） */
    probe = iconv_open("UTF-16LE", probeName);
    if (probe == (iconv_t)-1) {
        pthread_mutex_unlock(&violaEncodingIconvLock);
        return 0;
    }
    iconv_close(probe);
    probe = iconv_open(probeName, "UTF-16LE");
    if (probe == (iconv_t)-1) {
        pthread_mutex_unlock(&violaEncodingIconvLock);
        return 0;
    }
    iconv_close(probe);
    if (violaEncodingIconvCount >= VIOLA_ENCODING_ICONV_CAPACITY) {
        pthread_mutex_unlock(&violaEncodingIconvLock);
        return 0;
    }
    {
        size_t probeLength = strlen(probeName);
        size_t displayLength = strlen(displayName);
        char *probeCopy = (char *)viola$malloc(probeLength + 1u);
        char *displayCopy = (char *)viola$malloc(displayLength + 1u);
        memcpy(probeCopy, probeName, probeLength + 1u);
        memcpy(displayCopy, displayName, displayLength + 1u);
        violaEncodingIconvRegistry[violaEncodingIconvCount].probe = probeCopy;
        violaEncodingIconvRegistry[violaEncodingIconvCount].display = displayCopy;
        *encoding = VIOLA_ENCODING_FROM_ICONV(violaEncodingIconvCount);
        violaEncodingIconvCount++;
    }
    pthread_mutex_unlock(&violaEncodingIconvLock);
    return 1;
}

/* 编码id对应的注册表条目（下标必然有效——id只由本文件注册）。 */
static const ViolaEncodingIconvEntry *violaEncodingIconvEntry(viola$lang$uint32 encoding) {
    static ViolaEncodingIconvEntry fallback = {NULL, NULL};
    size_t index = VIOLA_ENCODING_ICONV_INDEX(encoding);
    const ViolaEncodingIconvEntry *entry = &fallback;
    pthread_mutex_lock(&violaEncodingIconvLock);
    if (index < violaEncodingIconvCount) {
        entry = &violaEncodingIconvRegistry[index];
    }
    pthread_mutex_unlock(&violaEncodingIconvLock);
    return entry;
}

#endif /* _WIN32 */

int viola$io$encoding$fromName(const viola$lang$string *name,
                               viola$lang$uint32 *encoding) {
    char normalized[VIOLA_ENCODING_NAME_CAPACITY];
    size_t i;
    unsigned int cp;
    if (!violaEncodingNormalizeName(name, normalized, sizeof(normalized))) {
        return 0;
    }
    for (i = 0; i < sizeof(violaEncodingAliases) / sizeof(violaEncodingAliases[0]); i++) {
        if (strcmp(normalized, violaEncodingAliases[i].alias) == 0) {
            *encoding = violaEncodingAliases[i].encoding;
            return 1;
        }
    }
#ifdef _WIN32
    for (i = 0; i < sizeof(violaEncodingWindowsAliases) / sizeof(violaEncodingWindowsAliases[0]); i++) {
        if (strcmp(normalized, violaEncodingWindowsAliases[i].alias) == 0) {
            *encoding = violaEncodingWindowsAliases[i].encoding;
            return 1;
        }
    }
#endif
    if (violaEncodingParseCodepageName(normalized, &cp)) {
        if (violaEncodingSpecialCodepage(cp, encoding)) {
            return 1;
        }
#ifdef _WIN32
        /* 任意已安装代码页（"broad codepage set"）：无效代码页号仍是未知编码；
           探测转换排除IsValidCodePage为TRUE但实际不可转换的代码页（如
           UTF-32的12000/12001，见.ai_changes/0.1/269三） */
        if (IsValidCodePage((UINT)cp) && violaEncodingCodepageUsable(cp)) {
            *encoding = VIOLA_ENCODING_FROM_CODEPAGE(cp);
            return 1;
        }
#else
        /* POSIX：cp<N>/windows-<N>等数字写法经iconv探测（glibc认识CP125x、
           CP936/CP932/CP949/CP950等），显示名按CPython惯例"cp<N>"（cp125x
           这类charmap编码的错误名是'charmap'，见注册表别名表的口径） */
        {
            char probe[32];
            size_t k;
            snprintf(probe, sizeof(probe), "CP%u", cp);
            for (k = 0; k < sizeof(violaEncodingIconvAliases) /
                                sizeof(violaEncodingIconvAliases[0]); k++) {
                if (strcmp(normalized, violaEncodingIconvAliases[k].alias) == 0) {
                    break;
                }
            }
            if (k < sizeof(violaEncodingIconvAliases) /
                        sizeof(violaEncodingIconvAliases[0])) {
                /* 别名表里有更准确的规范名（如cp936→gbk）：用表里的写法 */
                if (violaEncodingIconvRegister(violaEncodingIconvAliases[k].probe,
                                               violaEncodingIconvAliases[k].display,
                                               encoding)) {
                    return 1;
                }
            } else if (violaEncodingIconvRegister(probe, normalized, encoding)) {
                return 1;
            }
        }
#endif
    }
#ifdef _WIN32
    /* 系统代码页显示名匹配（GetCPInfoExW，见.ai_changes/0.1/269二.9的答复）：
       覆盖"932 (ANSI/OEM - Japanese Shift-JIS)"可匹配shift-jis、
       "28592 (ISO 8859-2 ...)"可匹配iso-8859-2等静态表未列的名字 */
    if (violaEncodingCodepageByDisplayName(normalized, &cp)) {
        *encoding = VIOLA_ENCODING_FROM_CODEPAGE(cp);
        return 1;
    }
#else
    /* POSIX兜底：静态别名表 → 原始名字的iconv探测（iconv的名字匹配宽松，
       gbk/shift-jis/big5/euc-kr/koi8-r/iso-8859-N等直接认识；不认识的
       名字按未知编码处理，见.ai_changes/0.1/269三） */
    {
        size_t a;
        for (a = 0; a < sizeof(violaEncodingIconvAliases) /
                            sizeof(violaEncodingIconvAliases[0]); a++) {
            if (strcmp(normalized, violaEncodingIconvAliases[a].alias) == 0) {
                if (violaEncodingIconvRegister(violaEncodingIconvAliases[a].probe,
                                               violaEncodingIconvAliases[a].display,
                                               encoding)) {
                    return 1;
                }
                break;
            }
        }
    }
    /* 名字含'-'或字母、不是cp数字写法时才直接探测（纯数字已走上面的cp分支；
       避免把"646"这类内置别名之外的名字误交给iconv）。
       黑名单：glibc的UTF-7实现与RFC 2152不符（编码器截断base64尾巴，实测
       "mixed A你"编码出"mixed A+T2"而不是"mixed A+T2A-"，往返丢字符），
       接受它会静默产生坏数据，故按未知编码处理（CPython有utf-7编码；差异
       记为.ai_changes/0.1/269五·O的已知限制） */
    if (strcmp(normalized, "utf-7") != 0 && strcmp(normalized, "utf7") != 0 &&
        strcmp(normalized, "unicode-1-1-utf-7") != 0 &&
        strcmp(normalized, "unicode-2-0-utf-7") != 0 &&
        violaEncodingIconvRegister(normalized, normalized, encoding)) {
        return 1;
    }
#endif
    return 0;
}

/* 已知代码页的规范名（CPython的codec名）：未列出的按"cp<N>"给出。
   单字节代码页（cp125x/DOS/Mac等）在CPython里都是charmap编码，错误报文名
   一律是'charmap'（见.ai_changes/0.1/269三的CPython差分口径）。 */
static const char *violaEncodingKnownCodepageName(unsigned int cp) {
    switch (cp) {
    case 936:
        return "gbk";
    case 54936:
        return "gb18030";
    case 950:
        return "big5";
    case 932:
        return "shift_jis";
    case 949:
        return "euc_kr";
    default:
        break;
    }
#ifdef _WIN32
    {
        CPINFO info;
        if (GetCPInfo((UINT)cp, &info) && info.MaxCharSize == 1) {
            return "charmap";
        }
    }
#endif
    return NULL;
}

const char *viola$io$encoding$name(viola$lang$uint32 encoding) {
    static char codepageName[32];
    if (VIOLA_ENCODING_IS_CODEPAGE(encoding)) {
        unsigned int cp = VIOLA_ENCODING_CODEPAGE(encoding);
        const char *known = violaEncodingKnownCodepageName(cp);
        if (known != NULL) {
            return known;
        }
        snprintf(codepageName, sizeof(codepageName), "cp%u", cp);
        return codepageName;
    }
#ifndef _WIN32
    if (VIOLA_ENCODING_IS_ICONV(encoding)) {
        const ViolaEncodingIconvEntry *entry = violaEncodingIconvEntry(encoding);
        return entry->display != NULL ? entry->display : "utf-8";
    }
#endif
    switch (encoding) {
    case VIOLA_ENCODING_ASCII:
        return "ascii";
    case VIOLA_ENCODING_LATIN1:
        return "latin-1";
    case VIOLA_ENCODING_UTF16LE:
        return "utf-16-le";
    case VIOLA_ENCODING_UTF16BE:
        return "utf-16-be";
    case VIOLA_ENCODING_UTF16:
        return "utf-16";
    default:
        return "utf-8";
    }
}

int viola$io$encoding$isUtf16(viola$lang$uint32 encoding) {
    return encoding == VIOLA_ENCODING_UTF16LE || encoding == VIOLA_ENCODING_UTF16BE ||
           encoding == VIOLA_ENCODING_UTF16;
}

viola$lang$uint32 viola$io$encoding$utf16Order(viola$lang$uint32 encoding,
                                               const unsigned char *bytes,
                                               size_t length) {
    if (encoding == VIOLA_ENCODING_UTF16LE || encoding == VIOLA_ENCODING_UTF16BE) {
        return encoding;
    }
    if (length >= 2 && bytes[0] == 0xFF && bytes[1] == 0xFE) {
        return VIOLA_ENCODING_UTF16LE;
    }
    if (length >= 2 && bytes[0] == 0xFE && bytes[1] == 0xFF) {
        return VIOLA_ENCODING_UTF16BE;
    }
    /* 无BOM：CPython的utf-16用本机字节序；本库的目标平台（Windows与
       常见x86/ARM POSIX）都是小端 */
    return VIOLA_ENCODING_UTF16LE;
}

/* ================= 错误报文（CPython的Unicode*Error形状） ================= */

static void violaEncodingDecodeError(char *errorMessage, size_t errorCapacity,
                                     const char *codec, unsigned char byte,
                                     size_t position, const char *reason) {
    snprintf(errorMessage, errorCapacity,
             "'%s' codec can't decode byte 0x%02x in position %llu: %s",
             codec, (unsigned int)byte, (unsigned long long)position, reason);
}

static void violaEncodingEncodeError(char *errorMessage, size_t errorCapacity,
                                     const char *codec, viola$lang$uint32 cp,
                                     size_t position, const char *reason) {
    if (cp > 0xFFFFu) {
        snprintf(errorMessage, errorCapacity,
                 "'%s' codec can't encode character '\\U%08x' in position %llu: %s",
                 codec, (unsigned int)cp, (unsigned long long)position, reason);
    } else {
        snprintf(errorMessage, errorCapacity,
                 "'%s' codec can't encode character '\\u%04x' in position %llu: %s",
                 codec, (unsigned int)cp, (unsigned long long)position, reason);
    }
}

/* position处的完整码点（代理对合成一个码点；报文里的'\U0001f600'形状与
   CPython一致）。position越界时返回0（调用方不会这样用）。 */
static viola$lang$uint32 violaEncodingCodepointAt(const viola$lang$string *s,
                                                  size_t position) {
    viola$lang$uint32 cp;
    if (position >= (size_t)s->length) {
        return 0;
    }
    cp = s->data[position];
    if (cp >= 0xD800u && cp <= 0xDBFFu && position + 1 < (size_t)s->length &&
        s->data[position + 1] >= 0xDC00u && s->data[position + 1] <= 0xDFFFu) {
        cp = 0x10000u + ((cp - 0xD800u) << 10) + (s->data[position + 1] - 0xDC00u);
    }
    return cp;
}

/* ================= UTF-8（surrogateescape） ================= */

/* 单个UTF-8序列的严格解码（RFC 3629）——与file.c原先的实现逐字一致。
   合法返回序列字节数，非法返回0。不完整序列也返回0（调用方按"非法字节"
   处理；限长读取的截断由incompleteTail提前留到下一次）。 */
static int violaEncodingStrictUtf8Sequence(const unsigned char *s, size_t available,
                                           viola$lang$uint32 *codepoint) {
    unsigned char first = s[0];
    viola$lang$uint32 cp;
    viola$lang$uint32 min;
    int n;
    int i;
    if (first < 0x80) {
        *codepoint = (viola$lang$uint32)first;
        return 1;
    }
    if (first >= 0xC2 && first <= 0xDF) {
        n = 2;
        cp = (viola$lang$uint32)(first & 0x1Fu);
        min = 0x80u;
    } else if (first >= 0xE0 && first <= 0xEF) {
        n = 3;
        cp = (viola$lang$uint32)(first & 0x0Fu);
        min = 0x800u;
    } else if (first >= 0xF0 && first <= 0xF4) {
        n = 4;
        cp = (viola$lang$uint32)(first & 0x07u);
        min = 0x10000u;
    } else {
        return 0;
    }
    if ((size_t)n > available) {
        return 0;
    }
    for (i = 1; i < n; i++) {
        if ((s[i] & 0xC0) != 0x80) {
            return 0;
        }
        cp = (cp << 6) | (viola$lang$uint32)(s[i] & 0x3Fu);
    }
    if (cp < min || cp > 0x10FFFFu || (cp >= 0xD800u && cp <= 0xDFFFu)) {
        return 0;
    }
    *codepoint = cp;
    return n;
}

/* 末尾不完整UTF-8序列的字节数（0表示末尾没有待续序列）。只把"前缀合法、
   后续字节还没到"的序列算作待续：非法前导字节/非法续字节都是完整字符
   （由surrogateescape逐字节映射），不能无限期留在暂存区。 */
static size_t violaEncodingUtf8IncompleteTail(const unsigned char *s, size_t length) {
    size_t pos = 0;
    while (pos < length) {
        unsigned char c = s[pos];
        size_t need;
        size_t avail;
        if (c < 0x80) {
            pos += 1;
            continue;
        } else if (c >= 0xC2 && c <= 0xDF) {
            need = 2;
        } else if (c >= 0xE0 && c <= 0xEF) {
            need = 3;
        } else if (c >= 0xF0 && c <= 0xF4) {
            need = 4;
        } else {
            pos += 1;
            continue;
        }
        avail = length - pos;
        if (avail < need) {
            size_t i;
            int truncated = 1;
            for (i = 1; i < avail; i++) {
                if ((s[pos + i] & 0xC0) != 0x80) {
                    truncated = 0;
                    break;
                }
            }
            if (truncated) {
                return avail;
            }
            pos += 1;
            continue;
        }
        /* 完整序列：只有续字节全部合法时才整段跳过；否则按单字节前进，
           以便发现后面可能出现的"合法前缀但在末尾截断"的序列（例如
           e4 41 e4 b8 的末尾两个字节应留到下一次读取）。跳过非法序列的
           中间字节是安全的：其中的字节只能是续字节（0x80..0xBF），不可能
           是另一个待续序列的合法前导。 */
        {
            size_t i;
            int continuationOk = 1;
            for (i = 1; i < need; i++) {
                if ((s[pos + i] & 0xC0) != 0x80) {
                    continuationOk = 0;
                    break;
                }
            }
            pos += continuationOk ? need : 1;
        }
    }
    return 0;
}

/* 读入的UTF-8字节按surrogateescape口径解码：合法序列照常解码，每个非法字节
   单独映射为孤立代理U+DC00+字节值。非static：io/input()也要用同一口径
   （见print.c的前置声明），避免两处解码漂移。实现自file.c迁入本文件。 */
viola$lang$string *viola$io$surrogateescapeDecode(const char *bytes, size_t length) {
    const unsigned char *s = (const unsigned char *)bytes;
    size_t units = 0;
    size_t pos = 0;
    size_t i = 0;
    viola$lang$uint16 *buf;
    /* 第一遍数UTF-16单元数（非法字节一个单元；合法序列按码点，U+10000以上2个） */
    while (pos < length) {
        viola$lang$uint32 cp = 0;
        int n = violaEncodingStrictUtf8Sequence(s + pos, length - pos, &cp);
        if (n > 0) {
            pos += (size_t)n;
            units += (cp >= 0x10000u) ? 2u : 1u;
        } else {
            pos += 1;
            units += 1;
        }
    }
    buf = (units > 0)
              ? (viola$lang$uint16 *)viola$mallocArray(units, sizeof(viola$lang$uint16))
              : NULL;
    pos = 0;
    while (pos < length) {
        viola$lang$uint32 cp = 0;
        int n = violaEncodingStrictUtf8Sequence(s + pos, length - pos, &cp);
        if (n <= 0) {
            buf[i++] = (viola$lang$uint16)(0xDC00u + (viola$lang$uint32)s[pos]);
            pos += 1;
            continue;
        }
        pos += (size_t)n;
        if (cp >= 0x10000u) {
            cp -= 0x10000u;
            buf[i++] = (viola$lang$uint16)(0xD800u | (cp >> 10));
            buf[i++] = (viola$lang$uint16)(0xDC00u | (cp & 0x3FFu));
        } else {
            buf[i++] = (viola$lang$uint16)cp;
        }
    }
    return viola$lang$string$fromOwnedData(buf, units);
}

/* 单个码点的UTF-8编码（surrogateescape口径）。返回字节数；out不为NULL时写入，
   否则只算长度。U+DC80..U+DCFF写回单字节，其余与file.c原实现一致。 */
static size_t violaEncodingEncodeCodePointSurrogateescape(viola$lang$uint32 cp, char *out) {
    if (cp >= 0xDC80u && cp <= 0xDCFFu) {
        if (out != NULL) {
            out[0] = (char)(cp - 0xDC00u);
        }
        return 1;
    }
    if (cp < 0x80u) {
        if (out != NULL) {
            out[0] = (char)cp;
        }
        return 1;
    }
    if (cp < 0x800u) {
        if (out != NULL) {
            out[0] = (char)(0xC0u | (cp >> 6));
            out[1] = (char)(0x80u | (cp & 0x3Fu));
        }
        return 2;
    }
    if (cp < 0x10000u) {
        if (out != NULL) {
            out[0] = (char)(0xE0u | (cp >> 12));
            out[1] = (char)(0x80u | ((cp >> 6) & 0x3Fu));
            out[2] = (char)(0x80u | (cp & 0x3Fu));
        }
        return 3;
    }
    if (out != NULL) {
        out[0] = (char)(0xF0u | (cp >> 18));
        out[1] = (char)(0x80u | ((cp >> 12) & 0x3Fu));
        out[2] = (char)(0x80u | ((cp >> 6) & 0x3Fu));
        out[3] = (char)(0x80u | (cp & 0x3Fu));
    }
    return 4;
}

/* 字符串按UTF-8+surrogateescape写出（见file.c原说明）：代理对合成4字节，
   孤立代理U+DC80..U+DCFF回到单字节，其余码点（含U+DC00..U+DC7F与孤立高位
   代理）编码同toCharString。返回malloc缓冲区，长度按*outLength。 */
static char *violaEncodingEncodeUtf8Surrogateescape(const viola$lang$string *content,
                                                    size_t *outLength) {
    size_t bytes = 0;
    size_t pos = 0;
    viola$lang$uint64 i;
    char *out;
    for (i = 0; i < content->length; i++) {
        viola$lang$uint32 cp = content->data[i];
        if (cp >= 0xD800u && cp <= 0xDBFFu && i + 1 < content->length &&
            content->data[i + 1] >= 0xDC00u && content->data[i + 1] <= 0xDFFFu) {
            cp = 0x10000u + ((cp - 0xD800u) << 10) + (content->data[i + 1] - 0xDC00u);
            i++;
        }
        bytes += violaEncodingEncodeCodePointSurrogateescape(cp, NULL);
    }
    out = (char *)viola$malloc(bytes + 1);
    for (i = 0; i < content->length; i++) {
        viola$lang$uint32 cp = content->data[i];
        if (cp >= 0xD800u && cp <= 0xDBFFu && i + 1 < content->length &&
            content->data[i + 1] >= 0xDC00u && content->data[i + 1] <= 0xDFFFu) {
            cp = 0x10000u + ((cp - 0xD800u) << 10) + (content->data[i + 1] - 0xDC00u);
            i++;
        }
        pos += violaEncodingEncodeCodePointSurrogateescape(cp, out + pos);
    }
    out[pos] = '\0';
    *outLength = bytes;
    return out;
}

/* ================= 单字节编码（ascii/latin-1） ================= */

static viola$lang$string *violaEncodingDecodeSingleByte(const unsigned char *bytes,
                                                        size_t length, int ascii,
                                                        char *errorMessage,
                                                        size_t errorCapacity,
                                                        int *failed) {
    viola$lang$uint16 *buf = NULL;
    size_t i;
    *failed = 0;
    if (length > 0) {
        buf = (viola$lang$uint16 *)viola$mallocArray(length, sizeof(viola$lang$uint16));
    }
    for (i = 0; i < length; i++) {
        if (ascii && bytes[i] >= 0x80u) {
            free(buf);
            violaEncodingDecodeError(errorMessage, errorCapacity, "ascii", bytes[i], i,
                                     "ordinal not in range(128)");
            *failed = 1;
            return NULL;
        }
        buf[i] = (viola$lang$uint16)bytes[i];
    }
    return viola$lang$string$fromOwnedData(buf, length);
}

static char *violaEncodingEncodeSingleByte(const viola$lang$string *content, int ascii,
                                           size_t *outLength, char *errorMessage,
                                           size_t errorCapacity, int *failed) {
    size_t i;
    char *out;
    const char *codec = ascii ? "ascii" : "latin-1";
    *failed = 0;
    out = (char *)viola$malloc((size_t)content->length + 1);
    for (i = 0; i < (size_t)content->length; i++) {
        viola$lang$uint32 cp = content->data[i];
        if (ascii && cp >= 0x80u) {
            free(out);
            violaEncodingEncodeError(errorMessage, errorCapacity, codec, cp, i,
                                     "ordinal not in range(128)");
            *failed = 1;
            return NULL;
        }
        if (!ascii && cp > 0xFFu) {
            free(out);
            violaEncodingEncodeError(errorMessage, errorCapacity, codec, cp, i,
                                     "ordinal not in range(256)");
            *failed = 1;
            return NULL;
        }
        out[i] = (char)(unsigned char)cp;
    }
    out[content->length] = '\0';
    *outLength = (size_t)content->length;
    return out;
}

/* ================= UTF-16（显式LE/BE；自动判定已由调用方写回encoding） ================= */

static viola$lang$uint16 violaEncodingReadUnit(viola$lang$uint32 encoding,
                                               const unsigned char *bytes) {
    if (encoding == VIOLA_ENCODING_UTF16BE) {
        return (viola$lang$uint16)(((viola$lang$uint16)bytes[0] << 8) | bytes[1]);
    }
    return (viola$lang$uint16)((viola$lang$uint16)bytes[0] | ((viola$lang$uint16)bytes[1] << 8));
}

/* UTF-16的末尾不完整字节数：奇数字节1个；末尾是未配对的高代理时留2字节
   （下一次读取可能补上低代理）。自动判定时先按BOM确定字节序。 */
static size_t violaEncodingUtf16IncompleteTail(viola$lang$uint32 encoding,
                                               const unsigned char *bytes,
                                               size_t length) {
    size_t start = 0;
    size_t rem;
    size_t tail;
    viola$lang$uint32 order;
    if (length == 0) {
        return 0;
    }
    order = viola$io$encoding$utf16Order(encoding, bytes, length);
    if (encoding == VIOLA_ENCODING_UTF16) {
        if (length < 2) {
            return length;
        }
        if ((bytes[0] == 0xFF && bytes[1] == 0xFE) ||
            (bytes[0] == 0xFE && bytes[1] == 0xFF)) {
            start = 2;
        }
    }
    rem = length - start;
    tail = rem & 1u;
    if (rem >= 2) {
        /* 最后一个**完整**码元是未配对的高代理时，也要把它留到下一次：
           下一次的字节可能是它的低代理（奇数字节截断时高代理后面还跟着
           低代理的第一个字节，待续长度是3） */
        size_t lastUnitEnd = length - tail;
        viola$lang$uint16 last = violaEncodingReadUnit(order, bytes + lastUnitEnd - 2);
        if (last >= 0xD800u && last <= 0xDBFFu) {
            tail += 2;
        }
    }
    return tail;
}

static viola$lang$string *violaEncodingDecodeUtf16(viola$lang$uint32 encoding,
                                                   const unsigned char *bytes,
                                                   size_t length,
                                                   char *errorMessage,
                                                   size_t errorCapacity,
                                                   int *failed) {
    const char *codec = encoding == VIOLA_ENCODING_UTF16BE ? "utf-16-be" : "utf-16-le";
    viola$lang$uint16 *buf;
    size_t units;
    size_t pos = 0;
    size_t out = 0;
    *failed = 0;
    if (length % 2 != 0) {
        size_t posLast = length - 1;
        snprintf(errorMessage, errorCapacity,
                 "'%s' codec can't decode byte 0x%02x in position %llu: truncated data",
                 codec, (unsigned int)bytes[posLast], (unsigned long long)posLast);
        *failed = 1;
        return NULL;
    }
    units = length / 2;
    buf = units > 0
              ? (viola$lang$uint16 *)viola$mallocArray(units, sizeof(viola$lang$uint16))
              : NULL;
    while (pos < length) {
        viola$lang$uint16 unit = violaEncodingReadUnit(encoding, bytes + pos);
        size_t unitPos = pos;
        pos += 2;
        if (unit >= 0xD800u && unit <= 0xDBFFu) {
            viola$lang$uint16 low;
            if (pos >= length) {
                free(buf);
                snprintf(errorMessage, errorCapacity,
                         "'%s' codec can't decode bytes in position %llu-%llu: "
                         "illegal UTF-16 surrogate",
                         codec, (unsigned long long)unitPos,
                         (unsigned long long)(unitPos + 1));
                *failed = 1;
                return NULL;
            }
            low = violaEncodingReadUnit(encoding, bytes + pos);
            if (low < 0xDC00u || low > 0xDFFFu) {
                free(buf);
                snprintf(errorMessage, errorCapacity,
                         "'%s' codec can't decode bytes in position %llu-%llu: "
                         "illegal UTF-16 surrogate",
                         codec, (unsigned long long)unitPos,
                         (unsigned long long)(unitPos + 1));
                *failed = 1;
                return NULL;
            }
            buf[out++] = unit;
            buf[out++] = low;
            pos += 2;
        } else if (unit >= 0xDC00u && unit <= 0xDFFFu) {
            free(buf);
            snprintf(errorMessage, errorCapacity,
                     "'%s' codec can't decode bytes in position %llu-%llu: "
                     "illegal UTF-16 surrogate",
                     codec, (unsigned long long)unitPos,
                     (unsigned long long)(unitPos + 1));
            *failed = 1;
            return NULL;
        } else {
            buf[out++] = unit;
        }
    }
    return viola$lang$string$fromOwnedData(buf, out);
}

static char *violaEncodingEncodeUtf16(viola$lang$uint32 encoding,
                                      const viola$lang$string *content, int atStart,
                                      size_t *outLength, char *errorMessage,
                                      size_t errorCapacity, int *failed) {
    int littleEndian = encoding != VIOLA_ENCODING_UTF16BE;
    const char *codec = littleEndian ? "utf-16-le" : "utf-16-be";
    int emitBom = encoding == VIOLA_ENCODING_UTF16 && atStart && content->length > 0;
    size_t capacity = (size_t)content->length * 2u + (emitBom ? 2u : 0u);
    char *out = (char *)viola$malloc(capacity + 1);
    size_t pos = 0;
    viola$lang$uint64 i;
    *failed = 0;
    if (emitBom) {
        out[pos++] = (char)0xFF;
        out[pos++] = (char)0xFE;
    }
    for (i = 0; i < content->length; i++) {
        viola$lang$uint32 unit = content->data[i];
        if (unit >= 0xD800u && unit <= 0xDBFFu) {
            if (i + 1 < content->length && content->data[i + 1] >= 0xDC00u &&
                content->data[i + 1] <= 0xDFFFu) {
                /* 代理对按两个码元原样写出（UTF-16的合法写法） */
                viola$lang$uint32 low = content->data[i + 1];
                if (littleEndian) {
                    out[pos++] = (char)(unit & 0xFFu);
                    out[pos++] = (char)((unit >> 8) & 0xFFu);
                    out[pos++] = (char)(low & 0xFFu);
                    out[pos++] = (char)((low >> 8) & 0xFFu);
                } else {
                    out[pos++] = (char)((unit >> 8) & 0xFFu);
                    out[pos++] = (char)(unit & 0xFFu);
                    out[pos++] = (char)((low >> 8) & 0xFFu);
                    out[pos++] = (char)(low & 0xFFu);
                }
                i++;
                continue;
            }
            free(out);
            violaEncodingEncodeError(errorMessage, errorCapacity, codec, unit,
                                     (size_t)i, "surrogates not allowed");
            *failed = 1;
            return NULL;
        }
        if (unit >= 0xDC00u && unit <= 0xDFFFu) {
            free(out);
            violaEncodingEncodeError(errorMessage, errorCapacity, codec, unit,
                                     (size_t)i, "surrogates not allowed");
            *failed = 1;
            return NULL;
        }
        if (littleEndian) {
            out[pos++] = (char)(unit & 0xFFu);
            out[pos++] = (char)((unit >> 8) & 0xFFu);
        } else {
            out[pos++] = (char)((unit >> 8) & 0xFFu);
            out[pos++] = (char)(unit & 0xFFu);
        }
    }
    out[pos] = '\0';
    *outLength = pos;
    return out;
}

/* ================= Windows代码页 ================= */

#ifdef _WIN32

/* 一个"字符单元"的字节数：返回1/2/4；剩余字节不足以构成完整字符时返回0
   （调用方把它留到下一次读取）。GB18030（54936）有4字节形式，需单独判定；
   其余双字节代码页用IsDBCSLeadByteEx识别前导字节。 */
static int violaEncodingCodepageUnitLength(unsigned int cp, const unsigned char *s,
                                           size_t avail) {
    if (avail == 0) {
        return 0;
    }
    if (cp == 54936u) {
        if (s[0] < 0x80u) {
            return 1;
        }
        if (s[0] >= 0x81u && s[0] <= 0xFEu) {
            if (avail < 2) {
                return 0;
            }
            if (s[1] >= 0x30u && s[1] <= 0x39u) {
                return avail < 4 ? 0 : 4;
            }
            return 2;
        }
        return 1;
    }
    if (IsDBCSLeadByteEx((UINT)cp, s[0])) {
        return avail < 2 ? 0 : 2;
    }
    return 1;
}

/* 末尾不完整字符的字节数（0表示末尾完整）。 */
static size_t violaEncodingCodepageIncompleteTail(unsigned int cp,
                                                  const unsigned char *bytes,
                                                  size_t length) {
    size_t pos = 0;
    while (pos < length) {
        int unit = violaEncodingCodepageUnitLength(cp, bytes + pos, length - pos);
        if (unit == 0) {
            return length - pos;
        }
        pos += (size_t)unit;
    }
    return 0;
}

/* 首个非法字节的位置（解码失败时用于报文）。逐单元调用MultiByteToWideChar，
   单元边界按与解码同一套规则取；转换失败的单元起点即CPython报文里的position。 */
static size_t violaEncodingCodepageFirstInvalid(unsigned int cp,
                                                const unsigned char *bytes,
                                                size_t length) {
    wchar_t scratch[8];
    size_t pos = 0;
    while (pos < length) {
        int unit = violaEncodingCodepageUnitLength(cp, bytes + pos, length - pos);
        if (unit == 0 || (size_t)unit > length - pos) {
            return pos;
        }
        if (MultiByteToWideChar((UINT)cp, MB_ERR_INVALID_CHARS,
                                (LPCCH)(bytes + pos), unit, scratch, 8) <= 0) {
            return pos;
        }
        pos += (size_t)unit;
    }
    return length > 0 ? length - 1 : 0;
}

/* 报文里的原因短语：双字节代码页给"illegal multibyte sequence"，
   单字节代码页（如cp1252的未定义字节）给CPython的"character maps to <undefined>"。 */
static const char *violaEncodingCodepageReason(unsigned int cp) {
    CPINFO info;
    if (GetCPInfo((UINT)cp, &info) && info.MaxCharSize > 1) {
        return "illegal multibyte sequence";
    }
    return "character maps to <undefined>";
}

/* cp1252在CPython里未定义的字节：Windows的MultiByteToWideChar会把这些字节
   映射成C1控制字符而不报错，CPython则给UnicodeDecodeError("character maps to
   <undefined>")。为使"严格转换"的口径与CPython一致，这里显式拒绝。 */
static int violaEncodingCodepageByteUndefined(unsigned int cp, unsigned char byte) {
    if (cp == 1252u) {
        return byte == 0x81u || byte == 0x8Du || byte == 0x8Fu ||
               byte == 0x90u || byte == 0x9Du;
    }
    return 0;
}

/* 首个未定义字节的位置（没有时返回length）。 */
static size_t violaEncodingCodepageFirstUndefinedByte(unsigned int cp,
                                                      const unsigned char *bytes,
                                                      size_t length) {
    size_t i;
    if (cp != 1252u) {
        return length;
    }
    for (i = 0; i < length; i++) {
        if (violaEncodingCodepageByteUndefined(cp, bytes[i])) {
            return i;
        }
    }
    return length;
}

/* cp1252同样无法表示U+0080..U+009F这些C1控制字符（CPython的cp1252编码表
   把这些字节映射成别的字符，不是控制字符本身）；Windows API却会原样映射。 */
static int violaEncodingCodepageUnitUndefined(unsigned int cp, wchar_t unit) {
    return cp == 1252u && unit >= 0x80 && unit <= 0x9F;
}

static viola$lang$string *violaEncodingDecodeCodepage(unsigned int cp,
                                                      const unsigned char *bytes,
                                                      size_t length,
                                                      char *errorMessage,
                                                      size_t errorCapacity,
                                                      int *failed) {
    const char *codec = viola$io$encoding$name(VIOLA_ENCODING_FROM_CODEPAGE(cp));
    viola$lang$uint16 *units;
    size_t pos = 0;
    size_t out = 0;
    *failed = 0;
    if (length == 0) {
        return viola$lang$string$fromOwnedData(NULL, 0);
    }
    /* 每字节至多产生一个UTF-16单元（GB18030的4字节序列产生2个），按字节数
       分配上界；末尾由fromOwnedData接管 */
    units = (viola$lang$uint16 *)viola$mallocArray(length, sizeof(viola$lang$uint16));
    while (pos < length) {
        size_t chunk = length - pos;
        int wideLength;
        wchar_t *wide;
        if (chunk > (size_t)(1u << 20)) {
            chunk = (size_t)(1u << 20);
        }
        if (pos + chunk < length) {
            /* 分块内不能把多字节字符切开：退到本块最后一个完整字符之后 */
            size_t tail = violaEncodingCodepageIncompleteTail(cp, bytes + pos, chunk);
            chunk -= tail;
        }
        {
            /* cp1252的未定义字节（Windows API不报错，CPython报错） */
            size_t undefinedPos =
                violaEncodingCodepageFirstUndefinedByte(cp, bytes + pos, chunk);
            if (undefinedPos < chunk) {
                size_t bad = pos + undefinedPos;
                unsigned char byte = bytes[bad];
                free(units);
                violaEncodingDecodeError(errorMessage, errorCapacity, codec, byte, bad,
                                         "character maps to <undefined>");
                *failed = 1;
                return NULL;
            }
        }
        wideLength = MultiByteToWideChar((UINT)cp, MB_ERR_INVALID_CHARS,
                                         (LPCCH)(bytes + pos), (int)chunk, NULL, 0);
        if (wideLength <= 0) {
            size_t bad = pos + violaEncodingCodepageFirstInvalid(cp, bytes + pos, chunk);
            unsigned char byte = bytes[bad];
            free(units);
            violaEncodingDecodeError(errorMessage, errorCapacity, codec, byte, bad,
                                     violaEncodingCodepageReason(cp));
            *failed = 1;
            return NULL;
        }
        wide = (wchar_t *)viola$mallocArray((size_t)wideLength, sizeof(wchar_t));
        MultiByteToWideChar((UINT)cp, MB_ERR_INVALID_CHARS, (LPCCH)(bytes + pos),
                            (int)chunk, wide, wideLength);
        {
            int i;
            for (i = 0; i < wideLength; i++) {
                units[out++] = (viola$lang$uint16)wide[i];
            }
        }
        free(wide);
        pos += chunk;
    }
    return viola$lang$string$fromOwnedData(units, out);
}

/* 首个无法编码的UTF-16单元位置（编码失败时用于报文）。
   注意WC_ERR_INVALID_CHARS在本机对936/950/932/949/1252这些代码页**不生效**
   （对合法字符也返回0并置ERROR_NO_UNICODE_TRANSLATION，实测），故改用
   WC_NO_BEST_FIT_CHARS + lpUsedDefaultChar 判定"是否被替换成默认字符"；
   GB18030（54936）则支持WC_ERR_INVALID_CHARS（WC_NO_BEST_FIT_CHARS在该代码页
   上返回ERROR_INVALID_PARAMETER）。cp1252的C1控制字符另行显式判为不可编码。 */
static size_t violaEncodingCodepageFirstUnencodable(unsigned int cp,
                                                    const wchar_t *wide,
                                                    size_t length) {
    char scratch[16];
    size_t pos = 0;
    while (pos < length) {
        size_t unitLength = 1;
        BOOL usedDefault = FALSE;
        int converted;
        if (wide[pos] >= 0xD800 && wide[pos] <= 0xDBFF && pos + 1 < length &&
            wide[pos + 1] >= 0xDC00 && wide[pos + 1] <= 0xDFFF) {
            unitLength = 2;
        }
        if (unitLength == 1 && violaEncodingCodepageUnitUndefined(cp, wide[pos])) {
            return pos;
        }
        if (cp == 54936u) {
            converted = WideCharToMultiByte((UINT)cp, WC_ERR_INVALID_CHARS, wide + pos,
                                            (int)unitLength, scratch, sizeof(scratch),
                                            NULL, NULL);
        } else {
            converted = WideCharToMultiByte((UINT)cp, WC_NO_BEST_FIT_CHARS, wide + pos,
                                            (int)unitLength, scratch, sizeof(scratch),
                                            NULL, &usedDefault);
        }
        if (converted <= 0 || usedDefault) {
            return pos;
        }
        pos += unitLength;
    }
    return length > 0 ? length - 1 : 0;
}

static char *violaEncodingEncodeCodepage(unsigned int cp,
                                         const viola$lang$string *content,
                                         size_t *outLength, char *errorMessage,
                                         size_t errorCapacity, int *failed) {
    const char *codec = viola$io$encoding$name(VIOLA_ENCODING_FROM_CODEPAGE(cp));
    wchar_t *wide;
    char *out;
    size_t pos;
    size_t outPos;
    size_t total = 0;
    *failed = 0;
    if (content->length == 0) {
        out = (char *)viola$malloc(1);
        out[0] = '\0';
        *outLength = 0;
        return out;
    }
    wide = (wchar_t *)viola$mallocArray((size_t)content->length, sizeof(wchar_t));
    for (pos = 0; pos < (size_t)content->length; pos++) {
        wide[pos] = (wchar_t)content->data[pos];
    }
    /* 孤立代理先按CPython的"surrogates not allowed"报出（WideCharToMultiByte
       对它只是ERROR_NO_UNICODE_TRANSLATION，无法区分） */
    for (pos = 0; pos < (size_t)content->length; pos++) {
        viola$lang$uint16 unit = content->data[pos];
        if (unit >= 0xD800u && unit <= 0xDBFFu) {
            if (pos + 1 < (size_t)content->length &&
                content->data[pos + 1] >= 0xDC00u && content->data[pos + 1] <= 0xDFFFu) {
                pos++;
                continue;
            }
            free(wide);
            violaEncodingEncodeError(errorMessage, errorCapacity, codec, unit, pos,
                                     "surrogates not allowed");
            *failed = 1;
            return NULL;
        }
        if (unit >= 0xDC00u && unit <= 0xDFFFu) {
            free(wide);
            violaEncodingEncodeError(errorMessage, errorCapacity, codec, unit, pos,
                                     "surrogates not allowed");
            *failed = 1;
            return NULL;
        }
    }
    /* cp1252无法表示C1控制字符（CPython的cp1252编码表把0x80..0x9F映射成
       其它字符）；Windows API会原样映射，故显式拒绝。 */
    if (cp == 1252u) {
        for (pos = 0; pos < (size_t)content->length; pos++) {
            viola$lang$uint16 unit = content->data[pos];
            if (unit >= 0x80u && unit <= 0x9Fu) {
                free(wide);
                violaEncodingEncodeError(errorMessage, errorCapacity, codec, unit, pos,
                                         "character maps to <undefined>");
                *failed = 1;
                return NULL;
            }
        }
    }
    /* 第一遍算字节数（分块，块边界不切代理对）。非GB18030代码页用flag 0：
       真正的严格校验在第二遍（WC_NO_BEST_FIT_CHARS + lpUsedDefaultChar），
       因为WC_ERR_INVALID_CHARS在本机对这些代码页的合法字符也会失败（见
       violaEncodingCodepageFirstUnencodable的说明）。 */
    pos = 0;
    while (pos < (size_t)content->length) {
        size_t chunk = (size_t)content->length - pos;
        int bytes;
        if (chunk > (size_t)(1u << 20)) {
            chunk = (size_t)(1u << 20);
        }
        if (pos + chunk < (size_t)content->length && wide[pos + chunk - 1] >= 0xD800 &&
            wide[pos + chunk - 1] <= 0xDBFF && wide[pos + chunk] >= 0xDC00 &&
            wide[pos + chunk] <= 0xDFFF) {
            chunk -= 1;
        }
        bytes = WideCharToMultiByte((UINT)cp,
                                    cp == 54936u ? WC_ERR_INVALID_CHARS : 0u,
                                    wide + pos, (int)chunk, NULL, 0, NULL, NULL);
        if (bytes <= 0) {
            size_t bad = pos + violaEncodingCodepageFirstUnencodable(cp, wide + pos, chunk);
            free(wide);
            violaEncodingEncodeError(errorMessage, errorCapacity, codec,
                                     violaEncodingCodepointAt(content, bad), bad,
                                     violaEncodingCodepageReason(cp));
            *failed = 1;
            return NULL;
        }
        total += (size_t)bytes;
        pos += chunk;
    }
    out = (char *)viola$malloc(total + 1);
    pos = 0;
    outPos = 0;
    while (pos < (size_t)content->length) {
        size_t chunk = (size_t)content->length - pos;
        BOOL usedDefault = FALSE;
        int bytes;
        if (chunk > (size_t)(1u << 20)) {
            chunk = (size_t)(1u << 20);
        }
        if (pos + chunk < (size_t)content->length && wide[pos + chunk - 1] >= 0xD800 &&
            wide[pos + chunk - 1] <= 0xDBFF && wide[pos + chunk] >= 0xDC00 &&
            wide[pos + chunk] <= 0xDFFF) {
            chunk -= 1;
        }
        bytes = WideCharToMultiByte((UINT)cp,
                                    cp == 54936u ? WC_ERR_INVALID_CHARS
                                                 : WC_NO_BEST_FIT_CHARS,
                                    wide + pos, (int)chunk, out + outPos,
                                    (int)(total - outPos), NULL,
                                    cp == 54936u ? NULL : &usedDefault);
        if (bytes <= 0 || usedDefault) {
            size_t bad = pos + violaEncodingCodepageFirstUnencodable(cp, wide + pos, chunk);
            free(out);
            free(wide);
            violaEncodingEncodeError(errorMessage, errorCapacity, codec,
                                     violaEncodingCodepointAt(content, bad), bad,
                                     violaEncodingCodepageReason(cp));
            *failed = 1;
            return NULL;
        }
        outPos += (size_t)bytes;
        pos += chunk;
    }
    out[outPos] = '\0';
    free(wide);
    *outLength = outPos;
    return out;
}

#endif /* _WIN32 */

#ifndef _WIN32

/* ================= iconv转换（POSIX；注册的名字见上面的解析段） =================

   每次转换新建iconv句柄、把暂存字节重新拼进输入，因而不保存跨调用的转换
   状态——对无状态编码（GBK/Big5/Shift_JIS/EUC/单字节代码页/UTF-7的每个
   字符等）完全正确；ISO-2022这类带转义状态的编码在跨边界限长读取下可能
   不可靠（已知限制，见.ai_changes/0.1/269五·O）。 */

/* 报文原因短语的启发式：多字节编码（GB/Big5/Shift_JIS/EUC/UHC/UTF/ISO-2022/
   cp9xx/windows-9xx等）给CPython的"illegal multibyte sequence"（截断时给
   "incomplete multibyte sequence"），单字节charmap编码给
   "character maps to <undefined>"。按iconv探测名（大写）的前缀判定。 */
static int violaEncodingIconvIsMultibyte(const char *probeName) {
    static const char *const prefixes[] = {
        "GB", "BIG", "SHIFT", "SJIS", "EUC", "UHC", "CP9", "WINDOWS-9",
        "UTF", "ISO-2022", "JOHAB", "HZ", "MS-9",
    };
    size_t i;
    size_t nameLength = strlen(probeName);
    for (i = 0; i < sizeof(prefixes) / sizeof(prefixes[0]); i++) {
        size_t prefixLength = strlen(prefixes[i]);
        if (nameLength >= prefixLength &&
            strncmp(probeName, prefixes[i], prefixLength) == 0) {
            return 1;
        }
    }
    return 0;
}

/* 末尾不完整字符的字节数（0表示末尾完整）。把整段喂给iconv：errno==EINVAL
   表示输入末尾是不完整序列（余下字节留到下一次）；EILSEQ（非法序列）与成功
   都返回0——非法序列由随后的正式解码报错。file对象的暂存区只能装8字节
   （uint64打包）：超过8字节的待续尾巴只可能来自转义序列编码的垃圾输入
   （UTF-7/GB18030的合法尾巴至多4字节），此时按0处理、让正式解码在末尾报
   "incomplete multibyte sequence"，避免静默丢字节（见.ai_changes/0.1/269五·O）。 */
static size_t violaEncodingIconvIncompleteTail(const char *probeName,
                                               const unsigned char *bytes,
                                               size_t length) {
    size_t tail = 0;
    if (length > 0) {
        iconv_t cd = iconv_open("UTF-16LE", probeName);
        if (cd != (iconv_t)-1) {
            size_t outCapacity = length * 2u + 64u;
            char *out = (char *)viola$malloc(outCapacity);
            char *in = (char *)(void *)bytes;
            size_t inLeft = length;
            char *outCursor = out;
            size_t outLeft = outCapacity;
            size_t converted = iconv(cd, &in, &inLeft, &outCursor, &outLeft);
            if (converted == (size_t)-1 && errno == EINVAL && inLeft <= 8u) {
                tail = inLeft;
            }
            free(out);
            iconv_close(cd);
        }
    }
    return tail;
}

static viola$lang$string *violaEncodingDecodeIconv(viola$lang$uint32 encoding,
                                                   const unsigned char *bytes,
                                                   size_t length,
                                                   char *errorMessage,
                                                   size_t errorCapacity,
                                                   int *failed) {
    const ViolaEncodingIconvEntry *entry = violaEncodingIconvEntry(encoding);
    const char *codec = entry->display != NULL ? entry->display : "utf-8";
    const char *probe = entry->probe != NULL ? entry->probe : "UTF-8";
    size_t outCapacity = length * 2u + 64u;
    char *out;
    char *in;
    size_t inLeft;
    char *outCursor;
    size_t outLeft;
    size_t converted;
    iconv_t cd;
    *failed = 0;
    if (length == 0) {
        return viola$lang$string$fromOwnedData(NULL, 0);
    }
    cd = iconv_open("UTF-16LE", probe);
    if (cd == (iconv_t)-1) {
        /* 注册时已探测双向可用，这里失败只可能是资源问题；按解码失败上报 */
        violaEncodingDecodeError(errorMessage, errorCapacity, codec, bytes[0], 0,
                                 "illegal multibyte sequence");
        *failed = 1;
        return NULL;
    }
    out = (char *)viola$mallocArray(outCapacity, sizeof(char));
    in = (char *)(void *)bytes;
    inLeft = length;
    outCursor = out;
    outLeft = outCapacity;
    converted = iconv(cd, &in, &inLeft, &outCursor, &outLeft);
    if (converted == (size_t)-1) {
        size_t bad = length - inLeft;
        unsigned char byte = bytes[bad];
        const char *reason;
        if (errno == EINVAL) {
            reason = "incomplete multibyte sequence";
        } else if (violaEncodingIconvIsMultibyte(probe)) {
            reason = "illegal multibyte sequence";
        } else {
            reason = "character maps to <undefined>";
        }
        free(out);
        iconv_close(cd);
        violaEncodingDecodeError(errorMessage, errorCapacity, codec, byte, bad,
                                 reason);
        *failed = 1;
        return NULL;
    }
    iconv_close(cd);
    {
        size_t outLength = outCapacity - outLeft;
        /* UTF-16LE输出总是偶数字节（iconv保证），outLength/2个码元 */
        viola$lang$string *result = viola$lang$string$fromOwnedData(
            (viola$lang$uint16 *)(void *)out, outLength / 2u);
        return result;
    }
}

static char *violaEncodingEncodeIconv(viola$lang$uint32 encoding,
                                      const viola$lang$string *content,
                                      size_t *outLength, char *errorMessage,
                                      size_t errorCapacity, int *failed) {
    const ViolaEncodingIconvEntry *entry = violaEncodingIconvEntry(encoding);
    const char *codec = entry->display != NULL ? entry->display : "utf-8";
    const char *probe = entry->probe != NULL ? entry->probe : "UTF-8";
    size_t unitCount = (size_t)content->length;
    char *in;
    char *out;
    size_t inLeft;
    char *outCursor;
    size_t outLeft;
    size_t converted;
    size_t i;
    iconv_t cd;
    *failed = 0;
    if (unitCount == 0) {
        out = (char *)viola$malloc(1);
        out[0] = '\0';
        *outLength = 0;
        return out;
    }
    /* 孤立代理先按CPython的"surrogates not allowed"报出（iconv只能给出
       EILSEQ，无法区分原因）；合法代理对交给iconv合成码点转换 */
    for (i = 0; i < unitCount; i++) {
        viola$lang$uint16 unit = content->data[i];
        if (unit >= 0xD800u && unit <= 0xDBFFu) {
            if (i + 1 < unitCount && content->data[i + 1] >= 0xDC00u &&
                content->data[i + 1] <= 0xDFFFu) {
                i++;
                continue;
            }
            violaEncodingEncodeError(errorMessage, errorCapacity, codec, unit, i,
                                     "surrogates not allowed");
            *failed = 1;
            return NULL;
        }
        if (unit >= 0xDC00u && unit <= 0xDFFFu) {
            violaEncodingEncodeError(errorMessage, errorCapacity, codec, unit, i,
                                     "surrogates not allowed");
            *failed = 1;
            return NULL;
        }
    }
    cd = iconv_open(probe, "UTF-16LE");
    if (cd == (iconv_t)-1) {
        violaEncodingEncodeError(errorMessage, errorCapacity, codec,
                                 violaEncodingCodepointAt(content, 0), 0,
                                 "character maps to <undefined>");
        *failed = 1;
        return NULL;
    }
    /* 输入：本机小端UTF-16（目标平台都是小端）直接按字节视图 */
    char *inBuffer = (char *)viola$malloc(unitCount * 2u);
    for (i = 0; i < unitCount; i++) {
        viola$lang$uint16 unit = content->data[i];
        inBuffer[2u * i] = (char)(unit & 0xFFu);
        inBuffer[2u * i + 1u] = (char)((unit >> 8) & 0xFFu);
    }
    /* 输出上界：GB18030每码点4字节；UTF-7的"+XXX-"形式每码元至多6字节，
       按每码元6字节分配。270轮：额外+1给收尾的'\0'——iconv恰好填满缓冲
       （E2BIG且outLeft==0）时out[*outLength]会写到界外1字节（按每码元6字节
       的上界实际不可达，防御性修复，见.ai_changes/0.1/270五） */
    out = (char *)viola$malloc(unitCount * 6u + 64u + 1u);
    in = inBuffer;
    inLeft = unitCount * 2u;
    outCursor = out;
    outLeft = unitCount * 6u + 64u;
    converted = iconv(cd, &in, &inLeft, &outCursor, &outLeft);
    if (converted == (size_t)-1) {
        size_t consumedUnits = (unitCount * 2u - inLeft) / 2u;
        const char *reason;
        if (errno == EINVAL) {
            reason = "incomplete multibyte sequence";
        } else if (violaEncodingIconvIsMultibyte(probe)) {
            reason = "illegal multibyte sequence";
        } else {
            reason = "character maps to <undefined>";
        }
        violaEncodingEncodeError(errorMessage, errorCapacity, codec,
                                 violaEncodingCodepointAt(content, consumedUnits),
                                 consumedUnits, reason);
        free(inBuffer);
        free(out);
        iconv_close(cd);
        *failed = 1;
        return NULL;
    }
    free(inBuffer);
    iconv_close(cd);
    *outLength = (unitCount * 6u + 64u) - outLeft;
    out[*outLength] = '\0';
    return out;
}

#endif /* !_WIN32 */

/* ================= 增量解码与编码入口 ================= */

/* 末尾不完整字符的字节数。只有多字节编码需要暂存。 */
static size_t violaEncodingIncompleteTail(viola$lang$uint32 encoding,
                                          const unsigned char *bytes,
                                          size_t length) {
    if (length == 0) {
        return 0;
    }
    if (encoding == VIOLA_ENCODING_UTF8) {
        return violaEncodingUtf8IncompleteTail(bytes, length);
    }
    if (viola$io$encoding$isUtf16(encoding)) {
        return violaEncodingUtf16IncompleteTail(encoding, bytes, length);
    }
    if (VIOLA_ENCODING_IS_CODEPAGE(encoding)) {
#ifdef _WIN32
        return violaEncodingCodepageIncompleteTail(VIOLA_ENCODING_CODEPAGE(encoding),
                                                   bytes, length);
#else
        return 0;
#endif
    }
#ifndef _WIN32
    if (VIOLA_ENCODING_IS_ICONV(encoding)) {
        const ViolaEncodingIconvEntry *entry = violaEncodingIconvEntry(encoding);
        if (entry->probe != NULL) {
            return violaEncodingIconvIncompleteTail(entry->probe, bytes, length);
        }
    }
#endif
    return 0;    /* ascii/latin-1：每字节都是完整字符 */
}

static viola$lang$string *violaEncodingEmptyString(void) {
    return viola$lang$string$fromOwnedData(NULL, 0);
}

/* 把已经切在字符边界上的字节解码为字符串。utf-16（自动）在这里判定BOM并把
   字节序写回*encoding，之后同一file对象上的后续读取按显式字节序处理。 */
static viola$lang$string *violaEncodingDecodeComplete(viola$lang$uint32 *encoding,
                                                      const unsigned char *bytes,
                                                      size_t length, int final,
                                                      char *errorMessage,
                                                      size_t errorCapacity,
                                                      int *failed) {
    *failed = 0;
    if (*encoding == VIOLA_ENCODING_UTF8) {
        return viola$io$surrogateescapeDecode((const char *)bytes, length);
    }
    if (*encoding == VIOLA_ENCODING_ASCII || *encoding == VIOLA_ENCODING_LATIN1) {
        return violaEncodingDecodeSingleByte(bytes, length,
                                             *encoding == VIOLA_ENCODING_ASCII,
                                             errorMessage, errorCapacity, failed);
    }
    if (*encoding == VIOLA_ENCODING_UTF16) {
        if (length < 2) {
            if (!final || length == 0) {
                /* 字节还不够判定BOM：保持自动状态，等下一次（final时空输入是空串） */
                return violaEncodingEmptyString();
            }
            /* final且只剩1字节：按小端报奇数字节错误 */
            *encoding = VIOLA_ENCODING_UTF16LE;
        } else if (bytes[0] == 0xFF && bytes[1] == 0xFE) {
            *encoding = VIOLA_ENCODING_UTF16LE;
            bytes += 2;
            length -= 2;
        } else if (bytes[0] == 0xFE && bytes[1] == 0xFF) {
            *encoding = VIOLA_ENCODING_UTF16BE;
            bytes += 2;
            length -= 2;
        } else {
            /* 无BOM：与本机字节序一致（目标平台都是小端） */
            *encoding = VIOLA_ENCODING_UTF16LE;
        }
    }
    if (*encoding == VIOLA_ENCODING_UTF16LE || *encoding == VIOLA_ENCODING_UTF16BE) {
        return violaEncodingDecodeUtf16(*encoding, bytes, length, errorMessage,
                                        errorCapacity, failed);
    }
    if (VIOLA_ENCODING_IS_CODEPAGE(*encoding)) {
#ifdef _WIN32
        return violaEncodingDecodeCodepage(VIOLA_ENCODING_CODEPAGE(*encoding), bytes,
                                           length, errorMessage, errorCapacity, failed);
#else
        /* 非Windows不会产生代码页id（fromName只接受特殊代码页号并映射到
           上面的专用编码），这里只是防御 */
        (void)bytes;
        (void)length;
        return violaEncodingEmptyString();
#endif
    }
#ifndef _WIN32
    if (VIOLA_ENCODING_IS_ICONV(*encoding)) {
        return violaEncodingDecodeIconv(*encoding, bytes, length, errorMessage,
                                        errorCapacity, failed);
    }
#endif
    return violaEncodingEmptyString();
}

viola$lang$string *viola$io$encoding$decodeStream(
        viola$lang$uint32 *encoding,
        viola$lang$uint64 *pendingBytes, viola$lang$uint32 *pendingLength,
        const unsigned char *bytes, size_t length, int final,
        char *errorMessage, size_t errorCapacity, int *failed) {
    size_t pending = (size_t)*pendingLength;
    size_t total;
    size_t tail = 0;
    size_t cut;
    size_t i;
    unsigned char *combined = NULL;
    const unsigned char *data;
    viola$lang$string *result;
    *failed = 0;
    if (errorCapacity > 0) {
        errorMessage[0] = '\0';
    }
    if (pending > 8u) {
        /* 不应发生（暂存区最多8字节）：防御性地丢弃多余部分 */
        pending = 8u;
        *pendingLength = 8u;
    }
    total = pending + length;
    if (pending > 0) {
        combined = (unsigned char *)viola$malloc(total > 0 ? total : 1);
        for (i = 0; i < pending; i++) {
            combined[i] = (unsigned char)((*pendingBytes >> (8u * i)) & 0xFFu);
        }
        if (length > 0) {
            memcpy(combined + pending, bytes, length);
        }
        data = combined;
    } else {
        data = bytes;
    }
    if (!final && total > 0) {
        tail = violaEncodingIncompleteTail(*encoding, data, total);
    }
    cut = total - tail;
    /* 暂存区只保留本次末尾的待续字节（UTF-16自动判定的字节序在下一轮
       仍可按BOM/默认重新得到，不依赖暂存区） */
    *pendingLength = (viola$lang$uint32)tail;
    *pendingBytes = 0;
    for (i = 0; i < tail; i++) {
        *pendingBytes |= ((viola$lang$uint64)data[cut + i]) << (8u * i);
    }
    result = violaEncodingDecodeComplete(encoding, data, cut, final, errorMessage,
                                         errorCapacity, failed);
    free(combined);
    if (*failed) {
        return NULL;
    }
    return result;
}

char *viola$io$encoding$encodeStream(
        viola$lang$uint32 encoding, const viola$lang$string *s, int atStart,
        size_t *outLength, char *errorMessage, size_t errorCapacity, int *failed) {
    *failed = 0;
    if (errorCapacity > 0) {
        errorMessage[0] = '\0';
    }
    s = VIOLA_STRING_NONNULL(s);
    if (encoding == VIOLA_ENCODING_UTF8) {
        return violaEncodingEncodeUtf8Surrogateescape(s, outLength);
    }
    if (encoding == VIOLA_ENCODING_ASCII || encoding == VIOLA_ENCODING_LATIN1) {
        return violaEncodingEncodeSingleByte(s, encoding == VIOLA_ENCODING_ASCII,
                                             outLength, errorMessage, errorCapacity,
                                             failed);
    }
    if (viola$io$encoding$isUtf16(encoding)) {
        return violaEncodingEncodeUtf16(encoding, s, atStart, outLength,
                                        errorMessage, errorCapacity, failed);
    }
    if (VIOLA_ENCODING_IS_CODEPAGE(encoding)) {
#ifdef _WIN32
        return violaEncodingEncodeCodepage(VIOLA_ENCODING_CODEPAGE(encoding), s,
                                           outLength, errorMessage, errorCapacity,
                                           failed);
#else
        (void)atStart;
        (void)outLength;
        return NULL;    /* 不可达：POSIX不接受代码页id */
#endif
    }
#ifndef _WIN32
    if (VIOLA_ENCODING_IS_ICONV(encoding)) {
        return violaEncodingEncodeIconv(encoding, s, outLength, errorMessage,
                                        errorCapacity, failed);
    }
#endif
    return violaEncodingEncodeUtf8Surrogateescape(s, outLength);
}

/* ================= 一次性严格转换（string.encode/decode用） =================

   与open的流式转换共用同一套编码id与编解码层（见.ai_changes/0.1/269三），差别
   只在utf-8的错误口径：严格模式下非法字节/截断/过长编码/代理码点报错
   （decode）与孤立代理报错（encode），而不是surrogateescape逐字节保真。
   其余编码与流式final口径一致。 */

/* 严格UTF-8序列解码：拒绝过长编码、代理区码点、超出U+10FFFF的码点、截断
   序列与非法续字节（CPython的strict错误处理器口径；自lang/string.c迁入，
   使string.decode与open共用一份实现，见.ai_changes/0.1/269三）。成功返回1并
   给出码点与消耗的字节数；失败返回0并给出原因文本（用于ValueError报文）。 */
static int violaEncodingUtf8DecodeStrict(const unsigned char *s, size_t len,
                                         viola$lang$uint32 *codepoint,
                                         size_t *consumed, const char **reason) {
    unsigned char c = s[0];
    size_t n;
    viola$lang$uint32 cp;
    if (c < 0x80u) {
        *codepoint = c;
        *consumed = 1;
        return 1;
    }
    if ((c & 0xE0u) == 0xC0u) {
        n = 2;
        cp = c & 0x1Fu;
    } else if ((c & 0xF0u) == 0xE0u) {
        n = 3;
        cp = c & 0x0Fu;
    } else if ((c & 0xF8u) == 0xF0u) {
        n = 4;
        cp = c & 0x07u;
    } else {
        *reason = "invalid start byte";
        return 0;
    }
    if (n > len) {
        *reason = "unexpected end of data";
        return 0;
    }
    {
        size_t i;
        for (i = 1; i < n; i++) {
            if ((s[i] & 0xC0u) != 0x80u) {
                *reason = "invalid continuation byte";
                return 0;
            }
            cp = (cp << 6) | (viola$lang$uint32)(s[i] & 0x3Fu);
        }
    }
    /* 过长编码（同一码点的最短写法之外的形式） */
    if ((n == 2 && cp < 0x80u) || (n == 3 && cp < 0x800u) || (n == 4 && cp < 0x10000u)) {
        *reason = "invalid start byte";
        return 0;
    }
    if (cp > 0x10FFFFu) {
        *reason = "invalid start byte";
        return 0;
    }
    if (cp >= 0xD800u && cp <= 0xDFFFu) {
        *reason = "invalid continuation byte";
        return 0;
    }
    *codepoint = cp;
    *consumed = n;
    return 1;
}

/* 严格UTF-8解码（string.decode的utf-8口径；错误原因文本与CPython的strict
   错误处理器一致）。 */
static viola$lang$string *violaEncodingDecodeUtf8Strict(const unsigned char *bytes,
                                                        size_t length,
                                                        char *errorMessage,
                                                        size_t errorCapacity,
                                                        int *failed) {
    /* 1字节至多产生1个UTF-16码元（4字节序列产生2个），按字节数分配足够 */
    viola$lang$uint16 *buf =
        length > 0
            ? (viola$lang$uint16 *)viola$mallocArray(length, sizeof(viola$lang$uint16))
            : NULL;
    size_t pos = 0;
    size_t out = 0;
    *failed = 0;
    while (pos < length) {
        viola$lang$uint32 cp;
        size_t consumed;
        const char *reason;
        if (!violaEncodingUtf8DecodeStrict(bytes + pos, length - pos, &cp, &consumed,
                                           &reason)) {
            free(buf);
            violaEncodingDecodeError(errorMessage, errorCapacity, "utf-8", bytes[pos],
                                     pos, reason);
            *failed = 1;
            return NULL;
        }
        if (cp >= 0x10000u) {
            cp -= 0x10000u;
            buf[out++] = (viola$lang$uint16)(0xD800u | (cp >> 10));
            buf[out++] = (viola$lang$uint16)(0xDC00u | (cp & 0x3FFu));
        } else {
            buf[out++] = (viola$lang$uint16)cp;
        }
        pos += consumed;
    }
    return viola$lang$string$fromOwnedData(buf, out);
}

/* 严格UTF-8编码（string.encode的utf-8口径）：先按CPython的"surrogates not
   allowed"拒绝孤立代理（含U+DC80..U+DCFF——严格模式下不还原字节），其余
   码点走与流式编码相同的逐码点写出。 */
static char *violaEncodingEncodeUtf8Strict(const viola$lang$string *s,
                                           size_t *outLength, char *errorMessage,
                                           size_t errorCapacity, int *failed) {
    viola$lang$uint64 i;
    *failed = 0;
    for (i = 0; i < s->length; i++) {
        viola$lang$uint32 cp = s->data[i];
        if (cp >= 0xD800u && cp <= 0xDBFFu) {
            if (i + 1 < s->length && s->data[i + 1] >= 0xDC00u &&
                s->data[i + 1] <= 0xDFFFu) {
                i++;
                continue;
            }
            violaEncodingEncodeError(errorMessage, errorCapacity, "utf-8", cp,
                                     (size_t)i, "surrogates not allowed");
            *failed = 1;
            return NULL;
        }
        if (cp >= 0xDC00u && cp <= 0xDFFFu) {
            violaEncodingEncodeError(errorMessage, errorCapacity, "utf-8", cp,
                                     (size_t)i, "surrogates not allowed");
            *failed = 1;
            return NULL;
        }
    }
    return violaEncodingEncodeUtf8Surrogateescape(s, outLength);
}

char *viola$io$encoding$encodeStrict(
        viola$lang$uint32 encoding, const viola$lang$string *s,
        size_t *outLength, char *errorMessage, size_t errorCapacity, int *failed) {
    *failed = 0;
    if (errorCapacity > 0) {
        errorMessage[0] = '\0';
    }
    s = VIOLA_STRING_NONNULL(s);
    if (encoding == VIOLA_ENCODING_UTF8) {
        return violaEncodingEncodeUtf8Strict(s, outLength, errorMessage,
                                             errorCapacity, failed);
    }
    /* 其余编码与流式编码（atStart=1：utf-16自动判定带BOM）同口径 */
    return viola$io$encoding$encodeStream(encoding, s, 1, outLength, errorMessage,
                                          errorCapacity, failed);
}

viola$lang$string *viola$io$encoding$decodeStrict(
        viola$lang$uint32 encoding, const unsigned char *bytes, size_t length,
        char *errorMessage, size_t errorCapacity, int *failed) {
    viola$lang$uint64 pendingBytes = 0;
    viola$lang$uint32 pendingLength = 0;
    *failed = 0;
    if (errorCapacity > 0) {
        errorMessage[0] = '\0';
    }
    if (encoding == VIOLA_ENCODING_UTF8) {
        return violaEncodingDecodeUtf8Strict(bytes, length, errorMessage,
                                             errorCapacity, failed);
    }
    /* 其余编码按final=1的流式解码（无暂存；utf-16自动判定在此判定BOM） */
    return viola$io$encoding$decodeStream(&encoding, &pendingBytes, &pendingLength,
                                          bytes, length, 1, errorMessage,
                                          errorCapacity, failed);
}
