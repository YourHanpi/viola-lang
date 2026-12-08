/* -*- coding: utf-8 -*-
 * Viola标准输入输出实现。
 * 命名空间：viola.io（C标识符前缀 viola$io$）。
 */
#include "../lang/string.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#include <io.h>
#include <fcntl.h>
#endif

/* 由io/file.c提供的surrogateescape解码（与read()同一口径，见.ai_changes/0.1/247
   的D8）：合法UTF-8照常解码，非法字节映射为U+DC00+字节值，故
   input()+write(file, ...)对任意字节序列与read()/write()同样逐字节保真。
   改前input()用fromCharStringN，非法字节按U+00xx（Latin-1式）收，
   与同一库的read()不一致。 */
viola$lang$string *viola$io$surrogateescapeDecode(const char *bytes, size_t length);

/* ================= 标准流的写出锁（见.ai_changes/0.1/228二.4的答复） =================
   单次print的内容可能超过内部缓冲（4096字节），于是写出由多次fwrite组成；
   改前没有任何互斥，多线程同时print时两次输出的字节会在缓冲边界处交错
   （4096字节粒度）。现在整个writeStringToStream期间持有目标流自身的锁：
     - POSIX：flockfile/funlockfile（POSIX的stdout锁）；
     - Windows：CRT的_lock_file/_unlock_file（与fwrite内部用的是同一把锁，
       mingw-w64的头文件里没有flockfile；_lock_file由msvcrt/ucrt提供）。
   用流自身的锁（而不是另立互斥量）也使print与其它走同一FILE*的写出（如
   cpart里的fwrite/printf）互不交错。锁是可重入的（同一线程重复加锁无碍），
   故writeStringToStream内部再有fwrite/fflush不会自锁。 */
#ifdef _WIN32
#define VIOLA_STDOUT_LOCK(stream) _lock_file(stream)
#define VIOLA_STDOUT_UNLOCK(stream) _unlock_file(stream)
#else
#define VIOLA_STDOUT_LOCK(stream) flockfile(stream)
#define VIOLA_STDOUT_UNLOCK(stream) funlockfile(stream)
#endif

/* ================= 二进制模式（Windows） =================
   Windows的C运行库默认以文本模式打开标准流：写出的'\n'被改写成"\r\n"、
   读入的"\r\n"被折成'\n'；POSIX上没有这种转换。本语言的I/O要求与POSIX一致，
   0.2起在第一次I/O之前把stdin/stdout/stderr都置为二进制模式
   （见.ai_changes/0.1/206一）：
     - print/perror写出的字节原样落地（只有'\n'，不再多一个'\r'）；
     - input()在二进制模式下逐字节读取，行结束符（'\n'、"\r\n"、孤立'\r'）由
       input自己按通用换行口径识别（见.ai_changes/0.1/209）；
     - os.read/os.write作用于继承来的标准描述符时同样是字节口径。
   由本函数统一切换（os模块在读写描述符前也会调用），且是幂等的：所有调用点
   都在实际I/O之前，_setmode重复设置同一模式无害，故不加锁（多线程同时首次
   进入只会重复设置同一模式，结果一致）。POSIX上函数体条件编译为空。 */
void viola$io$print$ensureBinaryStdio(void) {
#ifdef _WIN32
    static int done = 0;
    if (done) {
        return;
    }
    done = 1;
    _setmode(_fileno(stdin), _O_BINARY);
    _setmode(_fileno(stdout), _O_BINARY);
    _setmode(_fileno(stderr), _O_BINARY);
#endif
}

/* ================= 字符串的写出编码（surrogateescape口径） =================
   见.ai_changes/0.1/227（一.28/二.2的答复"可以"）：print/perror把字符串写到标准流
   时按**CPython的surrogateescape**编码——CPython两平台的 sys.stdout.errors 都是
   'surrogateescape'，于是read()读进来的非法字节（read按surrogateescape解码，
   每个非法字节映射为孤立代理U+DC00+字节值，见io/file.c）经print写出时**原样
   落地那一个字节**。逐码点的口径：
     - 普通码点按UTF-8编码；成对的代理（高位D800..DBFF后跟低位DC00..DFFF）
       合成U+10000以上、写4字节；
     - **孤立代理且落在U+DC80..U+DCFF**：写出**单个字节** cp - 0xDC00
       （即read侧"非法字节→U+DC00+字节值"的逆变换）；
     - 其它孤立代理（U+D800..U+DC7F）：按WTF-8写3字节。这是与CPython的**已知
       差异**——CPython的surrogateescape编码器只接受U+DC80..U+DCFF，其余孤立
       代理抛UnicodeEncodeError；print没有返回值也没有listener，本库不宜抛，
       故保持改前的WTF-8三字节（这类码元只能由程序显式构造，不会从文件读出）。
   改前这里用lang/string.c的toCharString（纯WTF-8，孤立代理一律3字节），
   e4 b8 ad ff 41 读进来再print出去会变成 e4 b8 ad c3 bf 41。只改本文件的
   写出路径：toCharString仍按原口径服务路径名/C接口（见.ai_changes/0.1/227一.29），
   写文件另有io/file.c的同口径实现（那条路在226轮已对齐）。
   编码结果攒在栈缓冲里、攒满才fwrite（不逐码点fwrite、不引入堆分配）。
   U+0000是合法字符（手册的转义表把\0列为合法字符），按长度原样写出——
   不能用strlen判长度：strlen会在第一个0字节处停下来，把内容截断
   （见.ai_changes/0.1/205）。 */

/* 单个码点的surrogateescape编码：返回字节数，out不为NULL时写入。 */
static size_t encodeCodePointForOutput(viola$lang$uint32 cp, char *out) {
    if (cp >= 0xDC80u && cp <= 0xDCFFu) {
        /* 读侧escape掉的那个字节（见本节开头说明） */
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

/* 向指定流输出UTF-8编码的字符串（surrogateescape口径，见上一节说明）。
   缓冲放在栈上、攒满才fwrite；fwrite/fflush的结果仍与改前一样不检查：
   print/perror没有返回值也没有listener，写失败无从上报。 */
static void writeStringToStream(FILE *stream, viola$lang$string *content) {
    /* 4096字节：够放若干个码点（单个码点最多4字节），只在放不下下一个码点时才
       fwrite，不逐码点写（见上一节说明） */
    char buffer[4096];
    size_t used = 0;
    viola$lang$uint64 i;
    if (content == NULL) {
        return;
    }
    /* 写第一个字节之前切换到二进制模式（见.ai_changes/0.1/206一） */
    viola$io$print$ensureBinaryStdio();
    /* 整段输出持有流锁（见本文件开头的锁说明）：单次print的多次fwrite
       因而不会与其它线程的print交错 */
    VIOLA_STDOUT_LOCK(stream);
    for (i = 0; i < content->length; i++) {
        viola$lang$uint32 cp = content->data[i];
        if (cp >= 0xD800u && cp <= 0xDBFFu && i + 1 < content->length &&
            content->data[i + 1] >= 0xDC00u && content->data[i + 1] <= 0xDFFFu) {
            cp = 0x10000u + ((cp - 0xD800u) << 10) + (content->data[i + 1] - 0xDC00u);
            i++;
        }
        if (used + 4 > sizeof(buffer)) {
            fwrite(buffer, 1, used, stream);
            used = 0;
        }
        used += encodeCodePointForOutput(cp, buffer + used);
    }
    if (used > 0) {
        fwrite(buffer, 1, used, stream);
    }
    fflush(stream);
    VIOLA_STDOUT_UNLOCK(stream);
}

/* print()/perror()的默认参数全局变量（编译器生成的默认参数引用指向这里）：
 * content = ""（空字符串）。引用计数为1使清理代码不会释放该静态对象。
 * 第3项是$$vtable（偏移16的运行期类型信息，见.ai_changes/0.1/216），第6项是
 * $dataStatic：按位置初始化，字段顺序见runtime.h的viola$lang$string。 */
static viola$lang$string _viola_io_default_text = {
    1, NULL, (viola$lang$ptr)&viola$lang$type$string$$tag, 0, NULL, 0
};
viola$lang$string *viola$io$print$print$$default$text = &_viola_io_default_text;
viola$lang$string *viola$io$print$perror$$default$text = &_viola_io_default_text;

/* print(string content) -> () */
void viola$io$print$print(viola$lang$string *content, viola$threads$Listener *listener) {
    (void)listener;
    writeStringToStream(stdout, content);
}

/* perror(string content) -> () */
void viola$io$print$perror(viola$lang$string *content, viola$threads$Listener *listener) {
    (void)listener;
    writeStringToStream(stderr, content);
}

/* input() -> string：从标准输入读取一行（不含行结束符）。
   行结束符按**通用换行**口径判定（见.ai_changes/0.1/209）：'\n'、"\r\n"、孤立'\r'
   三者都结束一行、"\r\n"算一个行结束符——与CPython的input()（sys.stdin为
   通用换行文本模式）一致，故`a\rb\nc\n`读作"a"、"b"、"c"三行。 */
void viola$io$print$input(viola$lang$string **result, viola$threads$Listener *listener) {
    (void)listener;
    /* 读之前切换到二进制模式（见.ai_changes/0.1/206一）：标准输入不再做"\r\n"→'\n'
       的折叠，行尾字节由下面的逐字节循环自己识别，input()的返回值与POSIX上一致。 */
    viola$io$print$ensureBinaryStdio();
    size_t cap = 256;
    size_t len = 0;
    /* 此处刻意不用viola$malloc，因为失败有回退（返回空串，见.ai_changes/0.1/207五.2） */
    char *buffer = (char *)malloc(cap);
    if (buffer == NULL) {
        *result = viola$lang$string$fromCharString("");
        return;
    }
    /* 逐字节读取（原先用fgets + strlen累计长度，有两个问题，见.ai_changes/0.1/205）：
       1) EOF时fgets不写缓冲区，len仍为0，却直接fromCharString(buffer)——
          返回的是未初始化堆内存（长度与内容每次都不同）；
       2) 输入里含0字节时strlen在NUL处停止累计，len与实际读入的字节数失步，
          buffer[len-1]不是换行，于是循环把下一行读进同一缓冲区（两行粘连、
          第二次调用再读不到东西）。
       fgetc逐个字节读取则两者都不存在；缓冲区仍按需倍增。 */
    buffer[0] = '\0';
    for (;;) {
        int c = fgetc(stdin);
        if (c == EOF) {
            break;
        }
        /* 通用换行（见.ai_changes/0.1/209）：'\n'、"\r\n"、孤立'\r'都结束一行，
           且行结束符本身不进入返回值（原先读到'\n'再回头剥掉行尾的"\r\n"，
           会把行内的'\r'一起吃掉、也分不出"\r\r\n"里的两行）。读到'\r'时看
           下一个字节：是'\n'就一并吃掉（"\r\n"算一个行结束符），否则把它退回
           流中——它是下一行的内容。 */
        if (c == '\r') {
            int next = fgetc(stdin);
            if (next != EOF && next != '\n') {
                ungetc(next, stdin);
            }
            break;
        }
        if (c == '\n') {
            break;
        }
        if (len + 2 > cap) {
            cap *= 2;
            /* 此处刻意不用viola$realloc，因为失败有回退（返回已读到的部分，
               见.ai_changes/0.1/207五.2） */
            char *grown = (char *)realloc(buffer, cap);
            if (grown == NULL) {
                /* 内存不足：返回已读到的部分（原先realloc失败后直接往NULL写） */
                break;
            }
            buffer = grown;
        }
        buffer[len++] = (char)c;
    }
    buffer[len] = '\0';
    /* 按已读到的字节数构造（fromCharString按strlen算长度，行内含U+0000时会被截断，
       与上面的逐字节读取口径不一致，见.ai_changes/0.1/205）；解码按read()的
       surrogateescape口径（见.ai_changes/0.1/247的D8）：合法UTF-8不受影响，
       非法字节得到U+DC00+字节值，而不再是U+00xx。 */
    *result = viola$io$surrogateescapeDecode(buffer, len);
    free(buffer);
}
