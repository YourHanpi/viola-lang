/* -*- coding: utf-8 -*-
 * Viola文件串行读写系统实现。
 *
 * 命名空间：viola.io（C标识符前缀 viola$io$）。
 * 模型：子线程发起请求（经全局资源管理器入队），主线程在waitListener的
 * 空闲期间执行请求并返回相关数据。主线程自身的文件操作直接执行。
 */
/* 大文件支持（与os.c同一做法，见.ai_changes/0.1/240.txt二.5）：ftruncate的长度
   是int64，32位平台要保证off_t是64位。在**包含任何系统头文件之前**定义，
   只影响本编译单元；Windows忽略这个宏（该平台走_chsize_s，天然64位）。 */
#if !defined(_WIN32)
#define _FILE_OFFSET_BITS 64
#endif
#include "../lang/global_resource_manager.h"
#include "../lang/string.h"
#include "../threads.h"
/* 编码名解析与字节↔字符串转换（见encoding.c/encoding.h；本模块内部使用，
   没有对应的.vla声明） */
#include "encoding.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>

#ifdef _WIN32
#include <windows.h>
#include <io.h>
#include <fcntl.h>
#include <sys/stat.h>
#else
#include <sched.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#endif

/* 独占创建（模式"x"/"x+"）用到的平台接口：Windows与POSIX的函数名、常量名
   都不同，这里统一成一个名字（见.ai_changes/0.1/207五.3）。VIOLA_O_BINARY只为
   Windows而设，POSIX下取0（POSIX没有文本模式）。 */
#ifdef _WIN32
#define VIOLA_OPEN _open
#define VIOLA_FDOPEN _fdopen
#define VIOLA_CLOSE _close
#define VIOLA_O_BINARY _O_BINARY
#define VIOLA_O_CREAT _O_CREAT
#define VIOLA_O_EXCL _O_EXCL
#define VIOLA_O_RDWR _O_RDWR
#define VIOLA_O_WRONLY _O_WRONLY
#define VIOLA_OPEN_PERM (_S_IREAD | _S_IWRITE)
#else
#define VIOLA_OPEN open
#define VIOLA_FDOPEN fdopen
#define VIOLA_CLOSE close
#define VIOLA_O_BINARY 0
#define VIOLA_O_CREAT O_CREAT
#define VIOLA_O_EXCL O_EXCL
#define VIOLA_O_RDWR O_RDWR
#define VIOLA_O_WRONLY O_WRONLY
#define VIOLA_OPEN_PERM 0644
#endif

/* 数组类型（布局与编译器生成的数组结构体一致，使用相同guard避免冲突）。
   本定义实际不会生效：本文件包含的lang/string.h与runtime.h已用同名guard给出
   同一布局（含偏移16的$$vtable，见.ai_changes/0.1/216）的定义；此处同步补上该字段，
   避免包含顺序变化时本副本生效而字段错位 */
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

/* ================= 请求类型 ================= */
enum {
    VIOLA_FILE_REQUEST_OPEN = 1,
    VIOLA_FILE_REQUEST_CLOSE,
    VIOLA_FILE_REQUEST_READ,
    VIOLA_FILE_REQUEST_READ_BYTES,
    VIOLA_FILE_REQUEST_WRITE,
    VIOLA_FILE_REQUEST_WRITE_BYTES,
    /* 以下为file对象的流操作方法（seek/tell/flush/readline/readlines/
       writelines，见io.vla的wrapper class file与"文件对象方法"一节） */
    VIOLA_FILE_REQUEST_SEEK,
    VIOLA_FILE_REQUEST_TELL,
    VIOLA_FILE_REQUEST_FLUSH,
    VIOLA_FILE_REQUEST_READLINE,
    VIOLA_FILE_REQUEST_READLINES,
    VIOLA_FILE_REQUEST_WRITELINES,
    /* truncate/fileno（269轮新增，.ai_changes/0.1/269） */
    VIOLA_FILE_REQUEST_TRUNCATE,
    VIOLA_FILE_REQUEST_FILENO
};

/* 打开模式的解析结果（见.ai_changes/0.1/207五.3）：恰好一个主模式字符
   （r/w/a/x）加可选的'+'与'b'/'t'。字符顺序不限（"r+b"与"rb+"等价、"br"
   合法），但每个字符至多出现一次、且必须有一个主模式字符——与CPython的
   open()同一口径。本语言的I/O一律按二进制口径（见.ai_changes/0.1/206一），
   故't'（文本模式）与'b'同义。 */
typedef struct viola$io$OpenMode {
    char primary;    /* 主模式字符：'r'/'w'/'a'/'x' */
    int plus;        /* 含'+'：读写均可用 */
    int readable;    /* 可读（'r'以及所有带'+'的形式） */
    int writable;    /* 可写（'w'/'a'/'x'以及所有带'+'的形式） */
    int append;      /* 'a'：写出的位置总在文件末尾 */
    int exclusive;   /* 'x'：独占创建（已存在则失败） */
} viola$io$OpenMode;

/* 解析模式串（UTF-16码元；本语言只接受ASCII模式串，其余码元必然非法）。
   模式不支持时返回0，成功时返回1并填充*parsed。 */
static int parseOpenMode(const viola$lang$string *mode, viola$io$OpenMode *parsed) {
    int primary = 0;
    int plus = 0;
    int binary = 0;
    int text = 0;
    char primaryChar = 0;
    memset(parsed, 0, sizeof(*parsed));
    for (viola$lang$uint64 i = 0; i < mode->length; i++) {
        viola$lang$uint16 c = mode->data[i];
        if (c == 'r' || c == 'w' || c == 'a' || c == 'x') {
            if (primary) {
                return 0;    /* 两个主模式字符（或同一个重复） */
            }
            primary = 1;
            primaryChar = (char)c;
        } else if (c == '+') {
            if (plus) {
                return 0;
            }
            plus = 1;
        } else if (c == 'b') {
            if (binary || text) {
                return 0;    /* 'b'与't'同时出现（或重复） */
            }
            binary = 1;
        } else if (c == 't') {
            if (text || binary) {
                return 0;
            }
            text = 1;
        } else {
            return 0;        /* 不认识的字符 */
        }
    }
    if (!primary) {
        return 0;            /* 没有主模式字符（空串也在此） */
    }
    parsed->primary = primaryChar;
    parsed->plus = plus;
    parsed->readable = (primaryChar == 'r') || plus;
    parsed->writable = (primaryChar != 'r') || plus;
    parsed->append = (primaryChar == 'a');
    parsed->exclusive = (primaryChar == 'x');
    return 1;
}

/* 文件请求结构体（第一个成员是请求类型编码） */
typedef struct viola$io$FileRequest {
    viola$lang$global_resource_manager$Request base;
    viola$lang$string *path;
    viola$lang$string *mode;
    viola$lang$string *content;
    viola$lang$uint8 *bytes;
    viola$lang$uint64 bytesLength;
    viola$io$file *file;
    viola$lang$string **resultString;
    viola$lang$uint64 *resultLength;
    viola$io$file **resultFile;
    /* 读请求专用：本次从流上真正读走的**字节数**（readWithCount的count返回槽，
       见.ai_changes/0.1/214二.7）。为NULL表示发起方（read/readBytes）不要这个数；
       读取失败时它给出"已读到的部分"的字节数，与交付的部分数据一致（见二.9）。 */
    viola$lang$int64 *resultByteCount;
    /* 读请求专用：要读取的**字节**数（read/readBytes的length参数，见开发疑问
       记录213二.4）。负值表示读到EOF（默认值-1）；0表示"读0字节"（立刻给空结果、
       不碰流）。handleRead/handleReadBytes可能由主线程兑现，故随请求一起带到
       处理器里。 */
    viola$lang$int64 readLength;
    /* open请求专用：解析后的模式与失败时的errno（见.ai_changes/0.1/207五.3）。
       handleOpen可能在主线程上执行，而errno是线程局部的，故必须在那里取走、
       由发起方据此构造异常文本。 */
    viola$io$OpenMode openMode;
    int openErrno;
    /* open请求专用：入口按encoding参数解析出的编码id（见encoding.h）。解析在
       入口完成（未知名字在那里直接抛LookupError、不提交请求），处理器把它
       写到file对象上。 */
    viola$lang$uint32 encoding;
    /* 字符串读写的编码/解码失败：非空即CPython形状的报文，由入口按
       UnicodeEncodeError/UnicodeDecodeError上报（读路径Decode、写路径Encode，
       269轮换族；catch (ValueError)经父类链仍接住）。转换在处理器里（主线程）
       完成，报文也必须在那里构造好——与errno当场取走同一理由。 */
    char encodingError[256];
    /* 写/冲缓冲/关闭失败的上报信息（见.ai_changes/0.1/212二.17）：与openErrno同一
       理由必须在处理器里当场取走（errno是线程局部的；描述符在fclose之后失效，
       更不能留到发起方再取）。errorVerb为NULL表示成功；非NULL时三个字段分别是
       异常文本的"动作短语"（如"cannot flush file descriptor"）与函数名前缀
       （"write"/"close"）、失败时的描述符，都是静态字面量/纯数值，不需要释放。 */
    const char *errorVerb;
    const char *errorFunction;
    int errorFd;
    int errorNumber;
    /* seek请求专用：偏移与起始位置（whence：0=SEEK_SET、1=SEEK_CUR、
       2=SEEK_END；合法性在处理器里判定，见handleSeek）。 */
    viola$lang$int64 seekOffset;
    viola$lang$int32 seekWhence;
    /* tell请求专用：新流位置的返回槽（truncate的新大小同样经它返回） */
    viola$lang$int64 *resultInt64;
    /* truncate请求专用（269轮，.ai_changes/0.1/269）：目标长度与"是否显式给出"
       （省略时用当前流位置，CPython的truncate()口径，见io.vla的truncate说明） */
    viola$lang$int64 truncateSize;
    viola$lang$int32 truncateHasSize;
    /* fileno请求专用：底层描述符编号的返回槽 */
    viola$lang$int32 *resultInt32;
    /* readlines请求专用：行的数组返回槽（入口先写空数组，处理器成功时替换） */
    viola$lang$string$$array **resultStringArray;
    /* writelines请求专用：要逐条写出的字符串数组（可为NULL＝空数组） */
    viola$lang$string$$array *lines;
    /* 已关闭句柄（file->fp == NULL）上的流操作：处理器置1，入口据此抛
       ValueError("I/O operation on closed file.")（CPython的ValueError口径，
       见io.vla的close说明）。判定放在处理器里而不是入口：close与随后的操作
       即使来自不同线程，也按串行化顺序得到"关闭后一律ValueError"。 */
    int closedError;
    /* seek的whence不是0/1/2：处理器置1，入口据此抛ValueError
       "invalid whence (<值>, should be 0, 1 or 2)"（CPython 3.14.7实测文本）。
       与closedError同一判据位置（关闭优先于非法whence，与CPython一致）。 */
    int invalidWhence;
    volatile uint8_t done;
} viola$io$FileRequest;

static void yieldCPU(void) {
#ifdef _WIN32
    Sleep(0);
#else
    sched_yield();
#endif
}

/* 子线程提交请求并等待主线程执行（主线程直接执行） */
static void submitOrRun(viola$io$FileRequest *request, viola$threads$Listener *listener) {
    /* 按当前线程判断是否为主线程：执行本任务的线程可能已改写
       listener->currentThreadId（见.ai_changes/0.1/113） */
    if (listener != NULL && viola$threads$isMainThread()) {
        /* 主线程直接执行 */
        viola$lang$global_resource_manager$handleRequest(&request->base);
        return;
    }
    request->done = 0;
    viola$lang$global_resource_manager$enqueueRequest(&request->base);
    while (!request->done) {
        yieldCPU();
    }
}

/* ================= 请求处理器 ================= */

/* 把fopen的模式串改写为二进制模式（见.ai_changes/0.1/206一）。
   Windows的C运行库在文本模式下会把写出的'\n'改写成"\r\n"、把读入的"\r\n"
   折成'\n'，同样是这份代码在POSIX上却没有这种转换——本语言的I/O要求两者一致，
   故打开文件时一律带'b'。
   调用方（viola.io.open/doc）传的是"r"/"w"/"a"/"r+"/"w+"/"a+"及其带'b'的形式：
     - 已含'b'时原样返回（如io_test用的"wb"/"rb"）；
     - 不含'b'时在末尾补一个'b'（"r"→"rb"、"w+"→"w+b"、"a+"→"a+b"）；
     - 含显式的't'（文本模式）时改写为'b'：本语言不提供文本模式的开关。
   返回的缓冲区由调用方释放；分配失败时返回NULL，调用方回退到原模式串。 */
static char *binaryOpenMode(const char *mode) {
    size_t len = strlen(mode);
    /* 此处刻意不用viola$malloc，因为失败有回退（回退到原模式串，
       见.ai_changes/0.1/207五.2） */
    char *result = (char *)malloc(len + 2);
    if (result == NULL) {
        return NULL;
    }
    memcpy(result, mode, len + 1);
    if (strchr(result, 'b') != NULL) {
        return result;
    }
    char *text = strchr(result, 't');
    if (text != NULL) {
        *text = 'b';
        return result;
    }
    result[len] = 'b';
    result[len + 1] = '\0';
    return result;
}

/* 独占创建（模式"x"/"x+"，见.ai_changes/0.1/207五.3）：C11的fopen模式串里可以
   写"x"，但MSVCRT不支持（实测fopen("…","xb")失败且errno=22），故改用
   _open设置_O_CREAT|_O_EXCL再包成FILE*（POSIX下即open+fdopen）。
   成功返回文件流；失败返回NULL并把errno留给调用方（已存在时为EEXIST）。 */
#ifndef _WIN32
/* Windows上路径走宽字符接口（见toWidePath），独占创建由wideExclusiveOpen提供，
   本函数只服务POSIX（不这样分开，Windows构建里它会是"未被使用"的函数而告警） */
static FILE *exclusiveOpen(const char *path, const viola$io$OpenMode *mode) {
    int flags = VIOLA_O_CREAT | VIOLA_O_EXCL | VIOLA_O_BINARY |
                (mode->plus ? VIOLA_O_RDWR : VIOLA_O_WRONLY);
    int fd = VIOLA_OPEN(path, flags, VIOLA_OPEN_PERM);
    /* 与其它模式同一口径：一律二进制（'b'由binaryOpenMode补上，
       模式串里只写"w"/"w+"） */
    char textMode[3] = { 'w', mode->plus ? '+' : '\0', '\0' };
    FILE *fp = NULL;
    if (fd < 0) {
        return NULL;
    }
    char *binaryMode = binaryOpenMode(textMode);
    fp = VIOLA_FDOPEN(fd, binaryMode != NULL ? binaryMode : textMode);
    free(binaryMode);
    if (fp == NULL) {
        /* 描述符已由_open创建：包成流失败时关掉它，不留泄漏 */
        int saved = errno;
        VIOLA_CLOSE(fd);
        errno = saved;
    }
    return fp;
}
#endif

#ifdef _WIN32
/* Viola的string（UTF-16码元）→ wchar_t*（调用方负责free）。与viola.os的toWide
   同一做法（见.ai_changes/0.1/217五）：Windows上路径必须走**宽字符**接口。原先
   handleOpen用toCharString（UTF-8字节）+ narrow CRT（_open/fopen），路径被按
   本机ANSI码页重新解释——非ASCII路径要么打不开（`Illegal byte sequence`），
   要么**静默创建出名字错乱的文件**（如"中文.txt"落成"涓枃.txt"），且与
   viola.os/viola.os.path（早已走CreateFileW/_wstat64）对同一路径的判断不一致。 */
static wchar_t *toWidePath(const viola$lang$string *s) {
    /* NULL即空串（手册把null列为string的合法值，见.ai_changes/0.1/234）：路径的零值
       （未赋值/某条路径没赋值）按空路径参与打开，由后续的打开失败报出，而不是
       空指针解引用。非NULL时本行是恒等。 */
    s = VIOLA_STRING_NONNULL(s);
    wchar_t *w = (wchar_t *)viola$mallocArray(s->length + 1, sizeof(wchar_t));
    uint64_t i;
    for (i = 0; i < s->length; i++) {
        w[i] = (wchar_t)s->data[i];
    }
    w[s->length] = L'\0';
    return w;
}

/* 宽字符版本的独占创建：与exclusiveOpen同一逻辑，只是路径走_wopen */
static FILE *wideExclusiveOpen(const wchar_t *path, const viola$io$OpenMode *mode) {
    int flags = VIOLA_O_CREAT | VIOLA_O_EXCL | VIOLA_O_BINARY |
                (mode->plus ? VIOLA_O_RDWR : VIOLA_O_WRONLY);
    int fd = _wopen(path, flags, VIOLA_OPEN_PERM);
    char textMode[3] = { 'w', mode->plus ? '+' : '\0', '\0' };
    FILE *fp = NULL;
    if (fd < 0) {
        return NULL;
    }
    char *binaryMode = binaryOpenMode(textMode);
    fp = VIOLA_FDOPEN(fd, binaryMode != NULL ? binaryMode : textMode);
    free(binaryMode);
    if (fp == NULL) {
        int saved = errno;
        VIOLA_CLOSE(fd);
        errno = saved;
    }
    return fp;
}
#endif

static void handleOpen(viola$lang$global_resource_manager$Request *base) {
    viola$io$FileRequest *req = (viola$io$FileRequest *)base;
    const viola$io$OpenMode *mode = &req->openMode;
    char *path = viola$lang$string$toCharString(req->path);
    /* fopen的模式串由解析结果重新拼出（主模式字符 + 可选的'+'），不直接用调用方
       给的原文：'r'/'w'/'a'与'+'/'b'的书写顺序在CPython里是自由的（"+r"、"br"
       都合法），而MSVCRT的fopen只认标准顺序（实测fopen("+rb")、fopen("br")都
       失败并置errno=22）；'t'（文本模式）由binaryOpenMode改写为'b'。 */
    char textMode[3];
    char *binaryMode;
    FILE *fp;
    textMode[0] = mode->primary;
    textMode[1] = mode->plus ? '+' : '\0';
    textMode[2] = '\0';
    binaryMode = binaryOpenMode(textMode);
#ifdef _WIN32
    {
        /* 路径走宽字符接口（见toWidePath的说明）：'r'/'w'/…的模式串仍按ASCII拼出 */
        wchar_t *widePath = toWidePath(req->path);
        /* _wfopen的两个实参都是宽字符串：模式串按ASCII逐字符扩宽即可
           （模式字符只有rwax+b，不可能需要多字节编码） */
        const char *narrowMode = binaryMode != NULL ? binaryMode : textMode;
        wchar_t wideMode[8];
        int modeIndex = 0;
        while (modeIndex < 7 && narrowMode[modeIndex] != '\0') {
            wideMode[modeIndex] = (wchar_t)(unsigned char)narrowMode[modeIndex];
            modeIndex++;
        }
        wideMode[modeIndex] = L'\0';
        fp = mode->exclusive
                 ? wideExclusiveOpen(widePath, mode)
                 : _wfopen(widePath, wideMode);
        free(widePath);
    }
#else
    fp = mode->exclusive
             ? exclusiveOpen(path, mode)
             : fopen(path, binaryMode != NULL ? binaryMode : textMode);
#endif
    /* 打开失败时的errno必须在这里取走：本函数可能在主线程上执行（子线程
       提交的请求由主线程兑现），而errno是线程局部的（见.ai_changes/0.1/207五.3） */
    int openErrno = errno;
    free(binaryMode);
    free(path);
    if (fp == NULL) {
        /* 空路径（见.ai_changes/0.1/247的D4）：CPython 3.14.7的
           open("", 任意模式)一律抛FileNotFoundError
           "[Errno 2] No such file or directory: ''"；而CRT的fopen/_wopen/
           独占创建对空串给的是EINVAL（x模式个别给ENOENT），故这里统一
           归一为ENOENT，文本与异常族随raiseOpenError走CPython的形状。 */
        if (req->path->length == 0) {
            openErrno = ENOENT;
        }
        req->openErrno = openErrno;
        *req->resultFile = NULL;
        req->done = 1;
        return;
    }
    /* 'a'/'a+'：读位置也置于文件末尾（见.ai_changes/0.1/207五.3）。MSVCRT的
       fopen("a+")把读位置放在文件开头，而C标准与POSIX都要求在末尾，CPython
       也是末尾（实测同机上的CPython在"a+"上read()得空串），故对齐CPython。 */
    if (mode->append) {
        fseek(fp, 0, SEEK_END);
    }
    /* 分配走OOM助手：紧随其后逐个写入字段，无回退（见.ai_changes/0.1/207五.2） */
    viola$io$file *f = (viola$io$file *)viola$malloc(sizeof(viola$io$file));
    f->$refCount = 1;
    f->$parent = NULL;
    f->$$vtable = NULL;
    f->fp = fp;
    f->isPopen = 0;
    /* 访问方向与主模式字符记在句柄上：只写句柄上read、只读句柄上write要上报
       可捕获异常（CPython的io.UnsupportedOperation口径，见.ai_changes/0.1/207五.3） */
    f->readable = mode->readable;
    f->writable = mode->writable;
    f->modeChar = (viola$lang$int32)(unsigned char)mode->primary;
    /* 编码由入口按encoding参数解析好随请求带来（未知名字在入口已抛
       LookupError，不会走到这里）；暂无增量解码的待续字节 */
    f->encoding = req->encoding;
    f->pendingLength = 0;
    f->pendingBytes = 0;
    *req->resultFile = f;
    req->done = 1;
}

/* 流的底层描述符编号（异常文本里用它标识文件对象——file结构体没有路径字段，
   见.ai_changes/0.1/212二.17）。流已关闭时为-1，文本里按-1给出。 */
static int streamDescriptor(FILE *fp) {
#ifdef _WIN32
    return _fileno(fp);
#else
    return fileno(fp);
#endif
}

/* 记下一次流操作失败（见.ai_changes/0.1/212二.17）。errorFunction是异常文本的函数名
   前缀（"write"/"close"），errorVerb是失败动作的短语（"cannot write to file
   descriptor" / "cannot flush file descriptor" / "cannot close file
   descriptor"）；fd与errorNumber必须在这里取走：本处理器可能在主线程上执行
   （子线程提交的请求由主线程兑现），errno是线程局部的；描述符在fclose之后失效，
   也不能留到发起方再取。只记首个失败——后续动作的失败多半是同一个错误的下游反应，
   报最后一个会把真正的起因盖掉。 */
static void recordStreamError(viola$io$FileRequest *req, const char *errorFunction,
                              const char *errorVerb, int fd, int errorNumber) {
    if (req->errorVerb != NULL) {
        return;
    }
    req->errorFunction = errorFunction;
    req->errorVerb = errorVerb;
    req->errorFd = fd;
    req->errorNumber = errorNumber;
}

static void handleClose(viola$lang$global_resource_manager$Request *base) {
    viola$io$FileRequest *req = (viola$io$FileRequest *)base;
    if (req->file != NULL && req->file->fp != NULL) {
        FILE *fp = (FILE *)req->file->fp;
        /* 描述符要在关闭之前取走：成功关闭后它已失效，而失败时我们要报的正是它 */
        int fd = streamDescriptor(fp);
        if (req->file->isPopen) {
            /* pclose的返回值是子进程的退出状态（正常路径上非0也常见），只有-1
               才是失败（ECHILD/EINTR等） */
            if (pclose(fp) == -1) {
                recordStreamError(req, "close", "cannot close pipe file descriptor", fd, errno);
            }
        } else if (fclose(fp) != 0) {
            /* fclose失败也要上报可捕获异常（见.ai_changes/0.1/212二.17）：返回EOF
               说明冲缓冲或关闭描述符失败，已写入的数据可能没落到文件上，
               原先这里静默丢弃返回值、用户无从得知 */
            recordStreamError(req, "close", "cannot close file descriptor", fd, errno);
        }
        req->file->fp = NULL;
    }
    req->done = 1;
}

/* 流是否可定位（可用"seek到末尾取大小"的方式读取）。
   os.popen返回的file一定是管道（isPopen）；此外按底层描述符的类型判断
   （Windows下GetFileType为FILE_TYPE_PIPE/FILE_TYPE_CHAR即不可定位），
   最后用ftell/fseek探测兜底。不可定位时必须改用增量读取：管道上
   fseek/ftell的结果不可信（实测MSVCRT的fseek(SEEK_END)在管道上返回成功、
   随后ftell得0），按大小读取会恒得0字节，读不出命令输出
   （见.ai_changes/0.1/204五）。 */
/* 流位置/大小的64位口径（见.ai_changes/0.1/253五·P1）：Windows的C long是32位，
   ftell在>2GiB的普通文件上返回-1；原先按long取"大小快照"会把它当成0字节，
   再被"want==0也真读一次"的补丁改成1字节——read/readBytes/readWithCount
   于是静默只返回1个字节。POSIX的off_t在64位平台本就是64位，统一走
   ftello/fseeko。 */
static viola$lang$int64 streamTell(FILE *fp) {
#ifdef _WIN32
    return (viola$lang$int64)_ftelli64(fp);
#else
    return (viola$lang$int64)ftello(fp);
#endif
}

static int streamSeek(FILE *fp, viola$lang$int64 offset, int origin) {
#ifdef _WIN32
    return _fseeki64(fp, offset, origin);
#else
    return fseeko(fp, (off_t)offset, origin);
#endif
}

static int streamIsSeekable(const viola$io$file *file) {
    if (file->isPopen) {
        return 0;
    }
    FILE *fp = (FILE *)file->fp;
#ifdef _WIN32
    int fd = _fileno(fp);
    if (fd >= 0) {
        intptr_t handle = _get_osfhandle(fd);
        if (handle != -1) {
            DWORD type = GetFileType((HANDLE)handle);
            if (type == FILE_TYPE_PIPE || type == FILE_TYPE_CHAR) {
                return 0;
            }
        }
    }
#endif
    viola$lang$int64 saved = streamTell(fp);
    if (saved < 0) {
        return 0;
    }
    if (streamSeek(fp, 0, SEEK_END) != 0) {
        return 0;
    }
    if (streamSeek(fp, saved, SEEK_SET) != 0) {
        return 0;
    }
    return 1;
}

/* ================= file对象的流操作处理器（seek/tell/flush） =================
   与read/write同一模型：请求由子线程提交、主线程兑现，errno在处理器里当场取走。
   file->fp == NULL即"已关闭"（close/__del__把fp置空）：这类请求置closedError，
   由入口统一抛ValueError("I/O operation on closed file.")——关闭判断放在
   处理器里，故close与随后的操作即使来自不同线程也按串行化顺序生效。 */

/* seek(file, offset, whence)：不可定位流（管道/控制台）与底层seek失败都按
   OSError上报。不可定位的判断复用read的streamIsSeekable：Windows的CRT对
   popen管道_fseeki64会返回0（实测），与CPython(POSIX)的OSError(ESPIPE)不符，
   故不能只看libc的返回值。 */
static void handleSeek(viola$lang$global_resource_manager$Request *base) {
    viola$io$FileRequest *req = (viola$io$FileRequest *)base;
    FILE *fp;
    int fd;
    if (req->file == NULL || req->file->fp == NULL) {
        req->closedError = 1;
        req->done = 1;
        return;
    }
    /* whence的合法性在这里判定（入口只是提前给同一判定）：关闭必须先于
       "非法whence"，与CPython一致（已关闭的file上seek(0, 3)报closed） */
    if (req->seekWhence < 0 || req->seekWhence > 2) {
        req->invalidWhence = 1;
        req->done = 1;
        return;
    }
    fp = (FILE *)req->file->fp;
    fd = streamDescriptor(fp);
    if (!streamIsSeekable(req->file)) {
        /* errno取ESPIPE（POSIX的"非法seek"）：Windows没有对应的CRT失败，
           这里显式给出与CPython(POSIX)同族的OSError文本 */
        recordStreamError(req, "seek", "cannot seek file descriptor", fd, ESPIPE);
        req->done = 1;
        return;
    }
    errno = 0;
    if (streamSeek(fp, req->seekOffset, (int)req->seekWhence) != 0) {
        /* errno必须在这里取走：本处理器可能在主线程上执行，而errno是线程局部的 */
        recordStreamError(req, "seek", "cannot seek file descriptor", fd, errno);
        /* 错误标志是粘性的：清掉它，使下一次操作从头判断（同writeStreamBytes） */
        clearerr(fp);
    } else {
        /* 定位后上一次限长读取留下的待续字节属于旧位置，必须丢弃：否则下一次
           字符串读取会把旧字符拼到新位置的内容前面（CPython的TextIOWrapper
           在seek时同样重置解码器状态） */
        req->file->pendingLength = 0;
        req->file->pendingBytes = 0;
    }
    req->done = 1;
}

/* tell(file) -> int64：返回当前流位置（64位口径见streamTell）。 */
static void handleTell(viola$lang$global_resource_manager$Request *base) {
    viola$io$FileRequest *req = (viola$io$FileRequest *)base;
    FILE *fp;
    viola$lang$int64 position;
    if (req->file == NULL || req->file->fp == NULL) {
        req->closedError = 1;
        *req->resultInt64 = 0;
        req->done = 1;
        return;
    }
    fp = (FILE *)req->file->fp;
    errno = 0;
    position = streamTell(fp);
    if (position < 0) {
        /* 失败原因当场取走；成功的负位置不存在，故负值即失败 */
        recordStreamError(req, "tell", "cannot tell file descriptor",
                          streamDescriptor(fp), errno);
    } else {
        *req->resultInt64 = position;
    }
    req->done = 1;
}

/* flush(file)：只读句柄上是no-op（CPython的flush口径：BufferedReader.flush
   什么也不做）；可写句柄上fflush把缓冲区落到描述符。 */
static void handleFlush(viola$lang$global_resource_manager$Request *base) {
    viola$io$FileRequest *req = (viola$io$FileRequest *)base;
    FILE *fp;
    if (req->file == NULL || req->file->fp == NULL) {
        req->closedError = 1;
        req->done = 1;
        return;
    }
    if (!req->file->writable) {
        req->done = 1;
        return;
    }
    fp = (FILE *)req->file->fp;
    errno = 0;
    if (fflush(fp) != 0) {
        /* 与writeStreamBytes的fflush分支同一口径：报errno并清掉粘性错误标志 */
        recordStreamError(req, "flush", "cannot flush file descriptor",
                          streamDescriptor(fp), errno);
        clearerr(fp);
    }
    req->done = 1;
}

/* truncate(file, size, hasSize)（269轮，.ai_changes/0.1/269，268.txt二.7）：把文件
   截断/扩展到size字节；size省略时用**当前流位置**（CPython的truncate()口径）；
   size大于当前文件大小时文件被扩展（ftruncate/_chsize_s都以\0填充，与CPython
   一致）。返回值是截断到的大小（CPython的truncate返回size）。负size交由操作
   系统报EINVAL（CPython同样经ftruncate得到OSError(EINVAL)）；只读句柄的方向
   判定在入口（CPython的io.UnsupportedOperation口径）。 */
static void handleTruncate(viola$lang$global_resource_manager$Request *base) {
    viola$io$FileRequest *req = (viola$io$FileRequest *)base;
    FILE *fp;
    viola$lang$int64 size;
    int fd;
    if (req->file == NULL || req->file->fp == NULL) {
        req->closedError = 1;
        *req->resultInt64 = 0;
        req->done = 1;
        return;
    }
    fp = (FILE *)req->file->fp;
    fd = streamDescriptor(fp);
    /* truncate前先把写缓冲区落到描述符（269轮实测对齐CPython：它的truncate()
       内部同样先flush）。否则挂在fd上的ftruncate之后、缓冲区延迟落盘会把
       刚扩展出的\0段覆盖成缓冲区里的原始内容（实测读回"01234567"而非
       "0123\0\0\0\0"）。flush失败按truncate上报（CPython同：其flush异常
       从truncate()抛出）；只读句柄无缓冲区可flush，跳过（fflush对只读流
       不保证无副作用）。 */
    if (req->file->writable) {
        errno = 0;
        if (fflush(fp) != 0) {
            recordStreamError(req, "truncate", "cannot flush file descriptor",
                              fd, errno);
            clearerr(fp);
            req->done = 1;
            return;
        }
    }
    /* size省略时用当前流位置；不可定位流上streamTell得-1，随后的ftruncate
       按EINVAL上报（CPython的管道truncate同样是OSError） */
    size = req->truncateHasSize ? req->truncateSize : streamTell(fp);
    errno = 0;
#ifdef _WIN32
    {
        /* 与os.ftruncate同一接口（见os.c的handleFtruncate）：长度64位、
           失败时返回errno并同时置errno（实测rc与errno一致） */
        errno_t rc = _chsize_s(fd, (long long)size);
        if (rc != 0) {
            /* errno当场取走：本处理器可能在主线程上执行（errno线程局部） */
            recordStreamError(req, "truncate", "cannot truncate file descriptor",
                              fd, errno != 0 ? errno : (int)rc);
            /* 错误标志是粘性的：清掉它，使下一次操作从头判断（同writeStreamBytes） */
            clearerr(fp);
        } else {
            *req->resultInt64 = size;
        }
    }
#else
    if (ftruncate(fd, (off_t)size) != 0) {
        /* errno必须在这里取走（与recordReadError同一理由） */
        recordStreamError(req, "truncate", "cannot truncate file descriptor", fd, errno);
        clearerr(fp);
    } else {
        *req->resultInt64 = size;
    }
#endif
    req->done = 1;
}

/* fileno(file) -> int32（269轮，.ai_changes/0.1/269）：返回流的底层描述符编号
   （CPython的fileno口径；int32，与os族接口的fd一致）。已关闭抛ValueError
   （判据与其它流操作一致：file->fp == NULL）。 */
static void handleFileno(viola$lang$global_resource_manager$Request *base) {
    viola$io$FileRequest *req = (viola$io$FileRequest *)base;
    if (req->file == NULL || req->file->fp == NULL) {
        req->closedError = 1;
        *req->resultInt32 = -1;
        req->done = 1;
        return;
    }
    *req->resultInt32 = (viola$lang$int32)streamDescriptor((FILE *)req->file->fp);
    req->done = 1;
}

/* 读请求的长度上限："全读"（读到EOF）用这个值表示（length为负时取它）。
   长度参数本身按**字节**计（与readBytes、write同一口径，见io.vla的说明）。 */
#define VIOLA_IO_READ_UNLIMITED ((viola$lang$uint64)-1)

/* 把length参数（可为负=全读）折算成读取上限。 */
static viola$lang$uint64 readLimitOf(viola$lang$int64 length) {
    return length < 0 ? VIOLA_IO_READ_UNLIMITED : (viola$lang$uint64)length;
}

/* 记下本次读真正读走的字节数（readWithCount的count返回槽，见.ai_changes/0.1/214二.7）。
   读处理器（handleRead/handleReadBytes）的每条出口路径都要经过它：成功给实际读到的
   字节数、失败给"已读到的部分"的字节数、确定空结果（length==0或句柄已关闭）给0。
   read/readBytes经readWithCount/本机构造请求时该槽位为NULL（它们不要这个数），
   写回被跳过——这样三者共用一份读取逻辑，行为不会各自漂移。 */
static void recordReadByteCount(viola$io$FileRequest *req, viola$lang$uint64 count) {
    if (req->resultByteCount != NULL) {
        *req->resultByteCount = (viola$lang$int64)count;
    }
}

/* 读取失败（ferror置位，如底层描述符已被关闭）的记录（见.ai_changes/0.1/213二.4）：
   与write/close同一套机制（recordStreamError），errno必须在这里取走——本处理器
   可能在主线程上执行，而errno是线程局部的。清掉粘性的错误标志，使下一次失败带
   **本次**的errno（与writeStreamBytes同一理由）。
   调用方随后把**已读到的部分**交给调用方（见.ai_changes/0.1/214二.9）：失败发生在
   读到一半时（典型形状：流的缓冲区里还有数据、底层描述符已经失效——此时fread把
   缓冲区的字节交付出来、同时置ferror），这部分数据能保住，不会当成"什么都没读到"。
   交付的落点是**返回槽位**：语句`box.s = read(h);`这类形状里，异常在写目标之前
   上报，`box.s`因而保留旧值、并不会收到这份部分数据（见.ai_changes/0.1/245二.7的
   答复"可以收紧"与244.txt五·36——要拿到部分数据，先把调用结果落到局部量）。
   必须在本函数里取走errno：调用方的free/构造字符串都可能改写它，而errno是线程
   局部的、本处理器又可能在主线程上执行。 */
static void recordReadError(viola$io$FileRequest *req, FILE *fp) {
    recordStreamError(req, "read", "cannot read file descriptor", streamDescriptor(fp), errno);
    clearerr(fp);
}

/* 增量读取不可定位流（管道等）的内容：每次多读一块，直到EOF或读满limit字节
   （limit为VIOLA_IO_READ_UNLIMITED时读到EOF）。与CPython同一口径：length>0时
   等待读满（实测3.14.7的pipe read(100)等到写端补齐才返回）。
   返回的缓冲区由调用方释放（末尾追加一个'\0'字节）。
   本函数不区分"EOF的空读"与"读失败"——两者都表现为fread返回0，判据是ferror
   与实际errno，由调用方（handleRead/handleReadBytes）在返回后统一判定。 */
static char *readUnseekableStream(FILE *fp, viola$lang$uint64 limit, size_t *length,
                                  int *atEof) {
    size_t capacity = 4096;
    size_t used = 0;
    /* 此处刻意不用viola$malloc/viola$realloc，因为失败有回退（返回已读到的
       部分或NULL，调用方按"读到的字节数"构造结果，见.ai_changes/0.1/207五.2） */
    char *buffer = (char *)malloc(capacity + 1);
    *atEof = 0;
    if (buffer == NULL) {
        *length = 0;
        return NULL;
    }
    for (;;) {
        size_t chunk;
        size_t got;
        if (used == capacity) {
            char *grown;
            if (limit != VIOLA_IO_READ_UNLIMITED && (viola$lang$uint64)capacity >= limit) {
                break;    /* 已达长度上限，不再扩容 */
            }
            grown = (char *)realloc(buffer, capacity * 2 + 1);
            if (grown == NULL) {
                break;
            }
            buffer = grown;
            capacity *= 2;
        }
        /* 本次最多读这么多：受缓冲区与长度上限双重限制（limit != UNLIMITED时
           used < limit恒成立：读满即下面退出） */
        chunk = capacity - used;
        if (limit != VIOLA_IO_READ_UNLIMITED && (viola$lang$uint64)chunk > limit - used) {
            chunk = (size_t)(limit - used);
        }
        if (chunk == 0) {
            break;
        }
        /* errno在每次读取前清掉：失败时文本里的原因是**本次**读取给出的
           （与writeStreamBytes同一写法，见.ai_changes/0.1/212二.17） */
        errno = 0;
        got = fread(buffer + used, 1, chunk, fp);
        if (got == 0) {
            /* 没有错误标志的0字节读即EOF（有错误标志的是真失败，由调用方
               按ferror判定） */
            if (!ferror(fp)) {
                *atEof = 1;
            }
            break;
        }
        used += got;
        if (limit != VIOLA_IO_READ_UNLIMITED && (viola$lang$uint64)used >= limit) {
            break;
        }
    }
    buffer[used] = '\0';
    *length = used;
    return buffer;
}

/* 读操作前的准备：把上一次读取留下的标志清掉（见.ai_changes/0.1/213二.4）。
   fread返回0既可能是EOF（只置feof）也可能是真失败（置ferror并给出errno），
   两者原先不可区分；按ferror判定使"EOF的空读是合法语义、不报错"与"底层描述符
   已被关闭（EBADF）必须抛"同时成立。清标志还让"上一次读到EOF之后再关掉底层fd"
   这种情形能被探测到：feof已置位的流可能不再触碰描述符（实测MSVCRT的fread在EOF
   态直接返回0），清掉标志后本次fread才会真的去读。 */
static void prepareStreamForRead(FILE *fp) {
    clearerr(fp);
}

/* ================= 字符串读写的编码转换 =================
   读/写经io/encoding.c按file对象的encoding转换：默认utf-8保持surrogateescape
   口径（合法UTF-8照常解码，每个非法字节单独映射为孤立代理U+DC00+字节值；
   写时U+DC80..U+DCFF还原成单字节，故读→写对任意字节序列逐字节保真）。
   其余编码严格转换，失败由处理器记下CPython形状的报文、入口按
   UnicodeDecodeError（读）/UnicodeEncodeError（写）上报（269轮换族）。
   readline/readlines与read同一解码口径（见encoding.h的说明）。 */

/* ================= readline/readlines（与read同一解码口径） ================= */

/* 空字符串数组：readlines的"没有行"结果（EOF/已关闭），也是入口提前返回
   （NULL句柄/方向不符）时的确定结果。布局与os.c的newEmptyStringArray一致
   （data为NULL、size为0；$$vtable供动态转换判别实际类型）。 */
static viola$lang$string$$array *newEmptyStringArray(void) {
    /* 分配走OOM助手：紧随其后逐个写入字段，无回退（见.ai_changes/0.1/207五.2） */
    viola$lang$string$$array *arr =
        (viola$lang$string$$array *)viola$malloc(sizeof(viola$lang$string$$array));
    arr->$refCount = 1;
    arr->$parent = NULL;
    arr->$$vtable = (viola$lang$ptr)&viola$lang$string$$array$$tag;
    arr->data = NULL;
    arr->size = 0;
    return arr;
}

/* 向字符串数组末尾追加一项（按需成倍扩容，与os.c的listdir同一写法）。
   数组持有元素的一次引用（元素由调用方以引用计数1交来）。 */
static void appendStringArray(viola$lang$string$$array *arr, viola$lang$string *item,
                              viola$lang$uint64 *capacity) {
    if (arr->size >= *capacity) {
        *capacity = (*capacity == 0) ? 8 : (*capacity * 2);
        /* 扩容无回退（随后即写入arr->data[arr->size]），见.ai_changes/0.1/207五.2 */
        arr->data = (viola$lang$string **)viola$realloc(
            arr->data, sizeof(viola$lang$string *) * (size_t)*capacity);
    }
    arr->data[arr->size++] = item;
}

/* 记下一次编码/解码失败（非空即报文；只记首个失败——后续动作多半是同一
   错误的下游反应）。 */
static void recordEncodingError(viola$io$FileRequest *req, const char *message) {
    if (req->encodingError[0] != '\0') {
        return;
    }
    snprintf(req->encodingError, sizeof(req->encodingError), "%s", message);
}

/* 把一段字节按file的编码解码。final=0时末尾不完整的字符由encoding层留到
   file对象的暂存区（下一次读取接着完成），final=1时全部解码（utf-8的不完整
   序列按surrogateescape处理，其余编码报错）。失败时记下报文、置*failed=1并
   返回NULL（调用方给确定结果，入口按UnicodeDecodeError上报，269轮换族）。 */
static viola$lang$string *decodeStreamBytes(viola$io$FileRequest *req,
                                            const unsigned char *bytes, size_t length,
                                            int final, int *failed) {
    char message[256];
    int conversionFailed = 0;
    viola$lang$string *result = viola$io$encoding$decodeStream(
        &req->file->encoding, &req->file->pendingBytes, &req->file->pendingLength,
        bytes, length, final, message, sizeof(message), &conversionFailed);
    if (conversionFailed) {
        recordEncodingError(req, message);
        *failed = 1;
        return NULL;
    }
    *failed = 0;
    return result;
}

/* 按file的编码编码字符串；atStart用于utf-16在文件起点写出BOM。失败时记下
   报文、置*failed=1并返回NULL——不写出任何字节（与CPython"先编码、后写"
   一致，编码失败时文件内容不变）。 */
static char *encodeStreamBytes(viola$io$FileRequest *req,
                               const viola$lang$string *content, int atStart,
                               size_t *length, int *failed) {
    char message[256];
    int conversionFailed = 0;
    char *text = viola$io$encoding$encodeStream(req->file->encoding, content, atStart,
                                                length, message, sizeof(message),
                                                &conversionFailed);
    if (conversionFailed) {
        recordEncodingError(req, message);
        *failed = 1;
        return NULL;
    }
    *failed = 0;
    return text;
}

/* 当前流位置是否为0：utf-16的BOM只在文件起点写出（与CPython的
   TextIOWrapper同一口径；不可定位的管道没有可靠的"起点"概念，按不是起点
   处理——它们由os.popen创建，编码固定为utf-8，本函数对它们不产生影响）。 */
static int streamAtStart(FILE *fp) {
    return streamTell(fp) == 0;
}

/* ================= 通用换行翻译（269轮，.ai_changes/0.1/269，268.txt二.8答复"可以"） =================
   文本读取路径（read/readline/readlines）在**解码之后**把"\r\n"与孤立'\r'
   译为'\n'（CPython文本模式的universal newlines口径）。翻译只作用于解码后
   的码元：readBytes等字节路径保持原样，write/writelines不受影响。 */

/* 把待决的末尾'\r'的原始字节插到file对象暂存区**最前面**：既有暂存字节
   （增量解码的待续字节）属于流上更靠后的内容，故先移位再并入低位。下一次
   字符串读取由decodeStream把它们拼回，'\r'重新解码出来后再由
   translateStreamNewlines按后面的内容判定（紧跟'\n'合并，否则译为'\n'）。 */
static int stashPendingCR(viola$io$file *file) {
    viola$lang$uint64 cr = 0x0Du;
    viola$lang$uint32 crLength = 1;
    if (viola$io$encoding$isUtf16(file->encoding)) {
        /* '\r'的原始字节按文件的字节序写回（LE: 0D 00；BE: 00 0D。自动判定
           的utf-16此时必然已定序——非空的解码结果存在即判定完成） */
        cr = file->encoding == VIOLA_ENCODING_UTF16BE ? 0x0D00u : 0x000Du;
        crLength = 2;
    }
    /* 暂存区最多8字节（uint64按LSB在前装字节）：增量解码待续（实测各编码
       至多4字节）加上一个'\r'（1..2字节）装得下。270轮加防御：待续若超出
       预期、装不下时放弃暂存（返回0），'\r'按普通'\r'翻译路径立即折叠成
       '\n'交付——绝不让移位超出uint64宽度（未定义行为）。见.ai_changes/0.1/270五。 */
    if ((viola$lang$uint32)file->pendingLength + crLength > 8u) {
        return 0;
    }
    file->pendingBytes = (file->pendingBytes << (8u * crLength)) | cr;
    file->pendingLength += crLength;
    return 1;
}

/* readline的CR-peek推回字节拼到暂存区**末尾**（流上它们位于既有暂存字节
   之后）。pushbackLength为0时是空操作。
   270轮加防御：暂存区最多8字节，待续（实测≤4）+'\r'（≤2）+推回（≤2）按
   分析装得下；若万一越界，剩余字节无法入暂存——直接报出并终止进程（比
   静默丢流上字节或uint64移位越界的未定义行为都诚实）。见.ai_changes/0.1/270五。 */
static void appendPushbackBytes(viola$io$file *file, const unsigned char *bytes,
                                size_t length) {
    size_t i;
    if ((viola$lang$uint32)file->pendingLength + (viola$lang$uint32)length > 8u) {
        fprintf(stderr, "viola: pending stash overflow in appendPushbackBytes (invariant violated)\n");
        abort();
    }
    for (i = 0; i < length; i++) {
        file->pendingBytes |=
            ((viola$lang$uint64)bytes[i]) << (8u * (file->pendingLength + (viola$lang$uint32)i));
    }
    file->pendingLength += (viola$lang$uint32)length;
}

/* 解码后字符串的通用换行翻译：'\r\n'与孤立'\r'译为'\n'。
   holdTrailingCR=1（read的限长读取未到EOF、readline的size恰好截在'\r'之后）
   时**末尾**的'\r'暂不交付：其原始字节由stashPendingCR插到暂存区最前面，
   下一次文本读取先拼回这个'\r'——紧跟着'\n'时合并成一个'\n'（跨读取边界的
   "\r\n"不会译成两个'\n'），否则按孤立'\r'译为'\n'；EOF（holdTrailingCR=0）
   或readline的CR-peek之后，末尾'\r'已确定是行结束，立即译出。
   readBytes会把暂存字节按原始字节交付（二进制口径保持原样），seek会丢弃
   暂存区（CPython的TextIOWrapper在seek时同样重置换行状态）。
   就地收缩实现：翻译只删不增，解码结果由调用方独占（引用计数1、尚未交付），
   直接覆写data并改length，不另分配。 */
static viola$lang$string *translateStreamNewlines(viola$io$file *file,
                                                  viola$lang$string *text,
                                                  int holdTrailingCR) {
    viola$lang$uint64 readPos;
    viola$lang$uint64 writePos = 0;
    viola$lang$uint64 i;
    int hasCR = 0;
    if (text == NULL) {
        return text;
    }
    for (i = 0; i < text->length; i++) {
        if (text->data[i] == (viola$lang$uint16)0x000D) {
            hasCR = 1;
            break;
        }
    }
    if (!hasCR) {
        return text;
    }
    readPos = 0;
    while (readPos < text->length) {
        viola$lang$uint16 unit = text->data[readPos];
        if (unit == (viola$lang$uint16)0x000D) {
            if (readPos + 1 == text->length && holdTrailingCR &&
                stashPendingCR(file)) {
                /* 末尾'\r'暂不交付：原始字节已插到暂存区最前面，下一读合并。
                   stashPendingCR返回0（暂存区装不下，防御性分支，270轮）时
                   不暂存，顺延到下面的普通'\r'路径立即折叠成'\n'交付 */
                readPos++;
                continue;
            }
            text->data[writePos++] = (viola$lang$uint16)0x000A;
            readPos++;
            /* "\r\n"折成一个'\n'（writePos <= readPos恒成立，先写后读不冲突） */
            if (readPos < text->length &&
                text->data[readPos] == (viola$lang$uint16)0x000A) {
                readPos++;
            }
            continue;
        }
        text->data[writePos++] = unit;
        readPos++;
    }
    text->length = writePos;
    return text;
}

/* 从fp读一行：读到下一个换行（含）或EOF，最多limit字节
   （VIOLA_IO_READ_UNLIMITED为不限）。返回的缓冲区由调用方free，末尾追加'\0'
   （内容可含U+0000，故长度按*outLength，不按strlen）。
   换行按**解码字符**判定：UTF-16的换行是码元0x000A（不是某个单独的字节），
   其余受支持的编码里0x0A/0x0D不会出现在多字节字符的后续字节中，按字节找
   是安全的。自269轮起'\r'（UTF-16是码元0x000D）同样是行结束符（通用换行
   口径，见translateStreamNewlines）：读到'\r'时先peek下一个字节——是'\n'
   则并到本行（"\r\n"算一个行结束），不是则把这个多读的字节经pushback
   推回（由调用方拼到暂存区末尾，下一次读取重新见到它）。行长度恰好到
   limit时不再peek：末尾的'\r'留待翻译阶段暂存（*hitLimit置1，见
   handleReadLine）。
   上一次次限读取留在file对象上的待续字节先并入本行（它们属于这个跨边界的
   字符/这一行的开头）。
   failed置1表示读失败（原因与errno已在这里当场记录）；atEof置1表示读到了
   文件末尾（解码时据此把末尾不完整的序列按final处理）。 */
static char *readLineBytes(viola$io$FileRequest *req, FILE *fp, const char *errorFunction,
                           viola$lang$uint64 limit, size_t *outLength, int *failed,
                           int *atEof, unsigned char *pushback,
                           size_t *pushbackLength, int *hitLimit) {
    size_t capacity = 128;
    size_t used = 0;
    int utf16 = viola$io$encoding$isUtf16(req->file->encoding);
    size_t scanPos = 0;    /* UTF-16：已检查过的完整码元之后的字节偏移 */
    int crDone = 0;        /* UTF-16：'\r'行结束已处理（peek完成），退出外层循环 */
    /* 分配走OOM助手：随后逐字节写入并按需扩容，无回退（见.ai_changes/0.1/207五.2） */
    char *buffer = (char *)viola$malloc(capacity);
    *failed = 0;
    *atEof = 0;
    *pushbackLength = 0;
    *hitLimit = 0;
    /* 并入上一次读取留下的待续字节（暂存区最多8字节；其中可能含上一次限长
       读取暂存的'\r'——它按普通字节参与本行的扫描与翻译，跨边界的"\r\n"由
       翻译阶段合并，见translateStreamNewlines） */
    if (req->file->pendingLength > 0) {
        viola$lang$uint32 pending = req->file->pendingLength;
        viola$lang$uint32 i;
        if (pending > 8u) {
            pending = 8u;
        }
        if (capacity < (size_t)pending + 1u) {
            capacity = (size_t)pending + 1u;
            buffer = (char *)viola$realloc(buffer, capacity);
        }
        for (i = 0; i < pending; i++) {
            buffer[used++] = (char)(unsigned char)(
                (req->file->pendingBytes >> (8u * i)) & 0xFFu);
        }
        req->file->pendingLength = 0;
        req->file->pendingBytes = 0;
    }
    for (;;) {
        int ch;
        if (limit != VIOLA_IO_READ_UNLIMITED && (viola$lang$uint64)used >= limit) {
            *hitLimit = 1;
            break;
        }
        /* 270轮修：余量判定从"used == capacity"收紧为"used + 1 >= capacity"。
           limit判定先于扩容判定，size恰好用满时循环在used == capacity处
           break，收尾的buffer[used] = '\0'会越界写1字节（readline(128)恰逢
           128字节无换行行即触发；审计发现该缺陷先于269轮就存在）。收紧后
           任何出口都满足used < capacity，收尾写'\0'安全（.ai_changes/0.1/270五）。 */
        if (used + 1 >= capacity) {
            capacity *= 2;
            buffer = (char *)viola$realloc(buffer, capacity);
        }
        /* errno在每次读取前清掉：失败时文本里的原因是**本次**fgetc给出的 */
        errno = 0;
        ch = fgetc(fp);
        if (ch == EOF) {
            if (ferror(fp)) {
                /* errno要在clearerr/记录之前取走；清标志使下一次失败带本次的
                   errno（与recordReadError同一理由） */
                int errorNumber = errno;
                recordStreamError(req, errorFunction, "cannot read file descriptor",
                                  streamDescriptor(fp), errorNumber);
                clearerr(fp);
                *failed = 1;
            } else {
                *atEof = 1;
            }
            break;
        }
        buffer[used++] = (char)(unsigned char)ch;
        if (!utf16) {
            if (ch == '\n') {
                break;
            }
            if (ch == '\r') {
                /* 通用换行的'\r'：读流预看下一个字节，是'\n'则"\r\n"并成一行
                   （翻译阶段折成一个'\n'）；否则孤立'\r'本身确定是行结束，
                   多读的这个字节推回（暂存区此时为空——待续字节已在本函数
                   开头并入、解码待续尚未产生），由调用方拼到暂存区末尾。
                   270轮修：限长下也照常peek（原269轮守卫"used < limit"会把
                   "\r\n"的'\n'留给下一读，使这行被拆成"ab"与"\n"两行，而
                   CPython的readline(3)对"ab\r\n"给"ab\n"——折行算一行）；
                   peek/合并多消费的流上字节不计入返回长度，返回的行长度
                   （按字节计）仍不超过size。见.ai_changes/0.1/270五。 */
                int next;
                errno = 0;
                next = fgetc(fp);
                if (next == EOF) {
                    if (ferror(fp)) {
                        int errorNumber = errno;
                        recordStreamError(req, errorFunction,
                                          "cannot read file descriptor",
                                          streamDescriptor(fp), errorNumber);
                        clearerr(fp);
                        *failed = 1;
                    } else {
                        *atEof = 1;
                    }
                    break;
                }
                if (next == '\n') {
                    /* "\r\n"：'\n'并到本行，翻译阶段折成一个'\n'。
                       270轮修：余量判定从"used == capacity"收紧为
                       "used + 1 >= capacity"——used == capacity - 1时'\n'
                       恰好写到缓冲区最后一个字节，收尾buffer[used] = '\0'
                       越界写1字节（与循环顶部的修复同因，见.ai_changes/0.1/270五）。 */
                    if (used + 1 >= capacity) {
                        capacity += 2;
                        buffer = (char *)viola$realloc(buffer, capacity);
                    }
                    buffer[used++] = (char)(unsigned char)next;
                } else {
                    /* 孤立'\r'：'\r'本身已确定是行结束；多读的这一个字节推回
                       （暂存区此时为空——待续字节已在本函数开头并入、解码待续
                       尚未产生），由调用方拼到暂存区末尾 */
                    pushback[0] = (unsigned char)next;
                    *pushbackLength = 1;
                }
                break;
            }
            continue;
        }
        /* UTF-16：按码元找0x000A/0x000D。读一个字节后至多补完一个码元，
           扫描位置最多落后used一个字节 */
        if (used - scanPos >= 2) {
            viola$lang$uint32 order =
                viola$io$encoding$utf16Order(req->file->encoding,
                                             (const unsigned char *)buffer, used);
            while (used - scanPos >= 2) {
                viola$lang$uint16 unit;
                if (order == VIOLA_ENCODING_UTF16BE) {
                    unit = (viola$lang$uint16)(((viola$lang$uint16)(unsigned char)buffer[scanPos] << 8) |
                                               (unsigned char)buffer[scanPos + 1]);
                } else {
                    unit = (viola$lang$uint16)((unsigned char)buffer[scanPos] |
                                               ((viola$lang$uint16)(unsigned char)buffer[scanPos + 1] << 8));
                }
                scanPos += 2;
                if (unit == 0x000Au) {
                    *outLength = scanPos;
                    buffer[scanPos] = '\0';
                    return buffer;
                }
                if (unit == 0x000Du) {
                    /* 通用换行的'\r'（同下面的单字节路径；每个扫描轮至多处理
                       一个码元，故CR的第二个字节刚被并入、scanPos==used，peek
                       读到的确是其后的内容）。
                       270轮修：限长下也照常peek（原269轮守卫"scanPos < limit"
                       会把"\r\n"的'\n'留给下一读，使这行被拆成"ab"与"\n"两行，
                       而CPython的readline(3)对"ab\r\n"给"ab\n"——折行算一行）。
                       peek/合并多消费的流上字节不计入返回长度：合并后折成
                       一个'\n'，返回的行长度（按字节计）仍不超过size——
                       单字节路径同理放开。见.ai_changes/0.1/270五。 */
                    int b1;
                    int b2;
                    viola$lang$uint16 second;
                    crDone = 1;
                    errno = 0;
                    b1 = fgetc(fp);
                    if (b1 == EOF) {
                        if (ferror(fp)) {
                            int errorNumber = errno;
                            recordStreamError(req, errorFunction,
                                              "cannot read file descriptor",
                                              streamDescriptor(fp), errorNumber);
                            clearerr(fp);
                            *failed = 1;
                        } else {
                            *atEof = 1;
                        }
                        break;
                    }
                    errno = 0;
                    b2 = fgetc(fp);
                    if (b2 == EOF) {
                        pushback[0] = (unsigned char)b1;
                        *pushbackLength = 1;
                        if (ferror(fp)) {
                            int errorNumber = errno;
                            recordStreamError(req, errorFunction,
                                              "cannot read file descriptor",
                                              streamDescriptor(fp), errorNumber);
                            clearerr(fp);
                            *failed = 1;
                        } else {
                            *atEof = 1;
                        }
                        break;
                    }
                    if (order == VIOLA_ENCODING_UTF16BE) {
                        second = (viola$lang$uint16)(((viola$lang$uint16)(unsigned char)b1 << 8) |
                                                     (unsigned char)b2);
                    } else {
                        second = (viola$lang$uint16)((unsigned char)b1 |
                                                     ((viola$lang$uint16)(unsigned char)b2 << 8));
                    }
                    if (second == 0x000Au) {
                        /* "\r\n"：'\n'并到本行。270轮修：余量从2字节加到
                           3字节（capacity = used + 3）——合并后used == capacity
                           时收尾buffer[used] = '\0'越界写1字节（与循环顶部的
                           修复同因，见.ai_changes/0.1/270五）。 */
                        if (used + 3 > capacity) {
                            capacity = used + 3;
                            buffer = (char *)viola$realloc(buffer, capacity);
                        }
                        buffer[used++] = (char)(unsigned char)b1;
                        buffer[used++] = (char)(unsigned char)b2;
                    } else {
                        /* 孤立'\r'：多读的码元字节推回（同单字节路径） */
                        pushback[0] = (unsigned char)b1;
                        pushback[1] = (unsigned char)b2;
                        *pushbackLength = 2;
                    }
                    break;
                }
            }
        }
        if (crDone) {
            break;
        }
    }
    buffer[used] = '\0';
    *outLength = used;
    return buffer;
}

/* readline(file, size) -> string：size<0读到行尾/EOF；size==0立刻给空串、
   不碰流（CPython的readline(0)口径）；size>0最多读size字节（本库长度按字节计）。 */
static void handleReadLine(viola$lang$global_resource_manager$Request *base) {
    viola$io$FileRequest *req = (viola$io$FileRequest *)base;
    FILE *fp;
    if (req->file == NULL || req->file->fp == NULL) {
        req->closedError = 1;
        *req->resultString = viola$lang$string$fromCharString("");
        req->done = 1;
        return;
    }
    fp = (FILE *)req->file->fp;
    if (req->readLength == 0) {
        /* 读0字节：立刻给空串、不碰流（同handleRead的read(0)分支） */
        *req->resultString = viola$lang$string$fromCharString("");
        req->done = 1;
        return;
    }
    {
        size_t length = 0;
        int failed = 0;
        int atEof = 0;
        int conversionFailed = 0;
        int hitLimit = 0;
        unsigned char pushback[2];
        size_t pushbackLength = 0;
        char *buffer = readLineBytes(req, fp, "readline", readLimitOf(req->readLength),
                                     &length, &failed, &atEof, pushback,
                                     &pushbackLength, &hitLimit);
        /* 解码与read同一口径（见"字符串读写的编码转换"一节）；读到EOF时
           final=1，让末尾不完整的序列按编码规则收尾。读失败时交付已读到的
           部分（final=0，不因截断再报一个编码错误） */
        viola$lang$string *line = decodeStreamBytes(
            req, (const unsigned char *)buffer, length, atEof && !failed,
            &conversionFailed);
        free(buffer);
        if (!conversionFailed) {
            /* 通用换行翻译（269轮，.ai_changes/0.1/269）：'\r\n'与孤立'\r'译为'\n'。
               size恰好截在'\r'之后时该'\r'暂不交付（暂存到下一次读取合并）；
               CR-peek过的行尾'\r'已确定是行结束，立即译出 */
            line = translateStreamNewlines(req->file, line,
                                           hitLimit && !atEof && !failed);
        }
        if (conversionFailed) {
            line = viola$lang$string$fromCharString("");
        }
        /* CR-peek推回的字节拼到暂存区末尾（流上它们位于解码待续字节之后） */
        appendPushbackBytes(req->file, pushback, pushbackLength);
        *req->resultString = line;
    }
    req->done = 1;
}

/* readlines(file) -> string[]：反复readline直到EOF。空串只可能来自EOF
   （一行至少含一个字节：不以'\n'结尾的最后一行也至少一个字节），故length==0
   且未失败即结束。读失败时结果里是已读到的行（含失败那次的部分行），由入口
   随后抛OSError——与read"部分数据仍交给调用方"同一口径。 */
static void handleReadLines(viola$lang$global_resource_manager$Request *base) {
    viola$io$FileRequest *req = (viola$io$FileRequest *)base;
    viola$lang$string$$array *arr = newEmptyStringArray();
    viola$lang$uint64 capacity = 0;
    FILE *fp;
    if (req->file == NULL || req->file->fp == NULL) {
        req->closedError = 1;
        *req->resultStringArray = arr;
        req->done = 1;
        return;
    }
    fp = (FILE *)req->file->fp;
    for (;;) {
        size_t length = 0;
        int failed = 0;
        int atEof = 0;
        int conversionFailed = 0;
        int hitLimit = 0;
        unsigned char pushback[2];
        size_t pushbackLength = 0;
        char *buffer = readLineBytes(req, fp, "readlines", VIOLA_IO_READ_UNLIMITED,
                                     &length, &failed, &atEof, pushback,
                                     &pushbackLength, &hitLimit);
        viola$lang$string *line;
        if (length == 0 && !failed) {
            /* EOF：本行没有任何字节，不构造空行 */
            free(buffer);
            break;
        }
        if (failed && length == 0) {
            /* 一个字节也没读到的失败：没有部分行可交付 */
            free(buffer);
            break;
        }
        line = decodeStreamBytes(req, (const unsigned char *)buffer, length,
                                 atEof && !failed, &conversionFailed);
        free(buffer);
        if (!conversionFailed) {
            /* 通用换行翻译（269轮）：不限长读取的行尾'\r'都经CR-peek判定过，
               立即译出（hold恒0，见handleReadLine） */
            line = translateStreamNewlines(req->file, line, 0);
        }
        /* CR-peek推回的字节拼到暂存区末尾（流上它们位于解码待续字节之后；
           解码失败也要保留——它们已从流上读走，不能凭空消失） */
        appendPushbackBytes(req->file, pushback, pushbackLength);
        if (conversionFailed) {
            /* 本行无法按编码解码：不加入结果，入口按UnicodeDecodeError上报
               （269轮换族）；此前已读到的行仍在结果数组里 */
            break;
        }
        appendStringArray(arr, line, &capacity);
        if (failed) {
            break;
        }
    }
    *req->resultStringArray = arr;
    req->done = 1;
}

static void handleRead(viola$lang$global_resource_manager$Request *base) {
    viola$io$FileRequest *req = (viola$io$FileRequest *)base;
    FILE *fp;
    viola$lang$uint64 limit;
    if (req->file == NULL || req->file->fp == NULL) {
        /* file->fp == NULL即file对象已关闭：置closedError，由入口抛
           ValueError("I/O operation on closed file.")（CPython口径；注意与
           "底层描述符被关掉、file对象未关闭"不同——后者仍按read的EBADF上报） */
        if (req->file != NULL) {
            req->closedError = 1;
        }
        *req->resultString = viola$lang$string$fromCharString("");
        recordReadByteCount(req, 0);
        req->done = 1;
        return;
    }
    fp = (FILE *)req->file->fp;
    /* 读0字节：立刻给空串、**不碰流**（CPython的read(0)口径：实测3.14.7在已关闭的
       描述符上read(0)给b''而不报错，见.ai_changes/0.1/213二.4） */
    if (req->readLength == 0) {
        *req->resultString = viola$lang$string$fromCharString("");
        recordReadByteCount(req, 0);
        req->done = 1;
        return;
    }
    limit = readLimitOf(req->readLength);
    prepareStreamForRead(fp);
    if (!streamIsSeekable(req->file)) {
        size_t length = 0;
        int atEof = 0;
        int failed;
        int conversionFailed = 0;
        char *buffer = readUnseekableStream(fp, limit, &length, &atEof);
        failed = ferror(fp);
        if (failed) {
            /* errno要在free之前取走（见recordReadError）：free可能改写它 */
            recordReadError(req, fp);
        }
        /* 按实际读到的字节数构造：失败时交付的正是"已读到的部分"（见开发疑问
           记录214二.9），成功时是读到的全部。文件内容可以含U+0000，
           fromCharString（strlen）会在第一个0字节处截断（见.ai_changes/0.1/205）；
           解码按file的编码（默认utf-8的surrogateescape口径，见encoding.h）。
           读到EOF时final=1，让末尾不完整的序列按编码规则收尾；读失败时
           final=0，不因截断再报一个编码错误（入口优先报读失败）。 */
        viola$lang$string *str = decodeStreamBytes(
            req, (const unsigned char *)(buffer != NULL ? buffer : ""), length,
            atEof && !failed, &conversionFailed);
        if (!conversionFailed) {
            /* 通用换行翻译（269轮，.ai_changes/0.1/269）：'\r\n'与孤立'\r'译为'\n'；
               未到EOF时末尾的'\r'暂不交付（暂存到下一次读取合并） */
            str = translateStreamNewlines(req->file, str, !atEof);
        }
        if (conversionFailed) {
            str = viola$lang$string$fromCharString("");
        }
        recordReadByteCount(req, (viola$lang$uint64)length);
        free(buffer);
        *req->resultString = str;
        req->done = 1;
        return;
    }
    viola$lang$int64 saved = streamTell(fp);
    streamSeek(fp, 0, SEEK_END);
    viola$lang$int64 size = streamTell(fp);
    streamSeek(fp, saved, SEEK_SET);
    if (size < 0) {
        size = 0;
    }
    /* 本次要读的字节数：沿用原口径（按文件大小分配、由fread在EOF处截断），
       length给出上限时再截断到它（length >= 0时limit就是length本身） */
    viola$lang$uint64 want = (viola$lang$uint64)size;
    if (limit != VIOLA_IO_READ_UNLIMITED && limit < want) {
        want = limit;
    }
    /* 快照大小为0时仍要真正尝试一次读（见.ai_changes/0.1/247的D3）：fdopen包装
       只写描述符后，read 必须像CPython那样由底层读失败报EBADF（包括空文件）；
       若因want==0而跳过fread，就会静默返回空串。对普通空文件，这一次读返回
       EOF（feof而非ferror），结果仍是空串，不产生错误。 */
    if (want == 0) {
        want = 1;
    }
    /* 分配走OOM助手：紧随其后fread写入，无回退（见.ai_changes/0.1/207五.2） */
    char *buffer = (char *)viola$malloc((size_t)want + 1);
    /* fread返回的是实际读入的字节数（打开文件时已带'b'，'\r'不会被折掉；
       文件在读到want之前被截短时readSize仍可能小于want，EOF不是失败），按这个
       长度构造（见.ai_changes/0.1/205）。失败时readSize同样是有效的"已读到"字节数
       （如读到一半描述符失效），故两条路径共用后面的构造（见.ai_changes/0.1/214二.9）。 */
    errno = 0;
    size_t readSize = fread(buffer, 1, (size_t)want, fp);
    int streamFailed = ferror(fp);
    int atEof;
    int conversionFailed = 0;
    if (streamFailed) {
        recordReadError(req, fp);
    }
    /* 本次是否读到了流末尾：整读（length<0）必然读到EOF；否则本次读满
       "快照剩余字节数"即到末尾（readSize<want 也是文件在读取期间被截短）。 */
    atEof = !streamFailed &&
            (limit == VIOLA_IO_READ_UNLIMITED ||
             (viola$lang$uint64)readSize >=
                 (viola$lang$uint64)(size > saved ? size - saved : 0));
    buffer[readSize] = '\0';
    /* 解码按file的编码（默认utf-8的surrogateescape口径，见encoding.h）：
       读到EOF时final=1，末尾不完整的序列按编码规则收尾（utf-8按
       surrogateescape，其余编码报错）；未到EOF时把末尾待续字节留到暂存区
       （下一次读取接着完成，见.ai_changes/0.1/226二.10(f)以来的口径）。 */
    viola$lang$string *str = decodeStreamBytes(
        req, (const unsigned char *)buffer, readSize, atEof, &conversionFailed);
    free(buffer);
    if (!conversionFailed) {
        /* 通用换行翻译（269轮，.ai_changes/0.1/269）：'\r\n'与孤立'\r'译为'\n'；
           未到EOF时末尾的'\r'暂不交付（暂存到下一次读取合并，跨边界的"\r\n"
           不会译成两个'\n'） */
        str = translateStreamNewlines(req->file, str, !atEof);
    }
    if (conversionFailed) {
        str = viola$lang$string$fromCharString("");
    }
    recordReadByteCount(req, (viola$lang$uint64)readSize);
    *req->resultString = str;
    req->done = 1;
}

/* 把file对象上暂存的待续字节并入readBytes的原始结果。这些字节是上一次次限
   字符串读取从流上已经读走、但尚未交付的内容（见encoding.h）；readBytes是
   字节口径，把它们放在本次结果的最前面才是流上连续的一段字节。没有暂存时
   原样返回。返回的缓冲区由结果数组接管（调用方不得再free原缓冲区）。 */
static viola$lang$uint8 *prependPendingBytes(viola$io$file *file, viola$lang$uint8 *data,
                                             size_t *length) {
    viola$lang$uint32 pending = file->pendingLength;
    size_t total;
    size_t i;
    viola$lang$uint8 *combined;
    if (pending == 0) {
        return data;
    }
    if (pending > 8u) {
        pending = 8u;
    }
    total = (size_t)pending + *length;
    combined = (viola$lang$uint8 *)viola$mallocArray(total, 1);
    for (i = 0; i < (size_t)pending; i++) {
        combined[i] = (viola$lang$uint8)((file->pendingBytes >> (8u * i)) & 0xFFu);
    }
    if (*length > 0 && data != NULL) {
        memcpy(combined + pending, data, *length);
    }
    free(data);
    file->pendingLength = 0;
    file->pendingBytes = 0;
    *length = total;
    return combined;
}

static void handleReadBytes(viola$lang$global_resource_manager$Request *base) {
    viola$io$FileRequest *req = (viola$io$FileRequest *)base;
    FILE *fp;
    viola$lang$uint64 limit;
    if (req->file == NULL || req->file->fp == NULL) {
        /* 已关闭（见handleRead同一分支）：由入口抛ValueError */
        if (req->file != NULL) {
            req->closedError = 1;
        }
        req->bytes = NULL;
        *req->resultLength = 0;
        recordReadByteCount(req, 0);
        req->done = 1;
        return;
    }
    fp = (FILE *)req->file->fp;
    /* 读0字节：空数组、不碰流（同handleRead的说明） */
    if (req->readLength == 0) {
        req->bytes = NULL;
        *req->resultLength = 0;
        recordReadByteCount(req, 0);
        req->done = 1;
        return;
    }
    limit = readLimitOf(req->readLength);
    prepareStreamForRead(fp);
    if (!streamIsSeekable(req->file)) {
        size_t length = 0;
        int atEof = 0;
        char *buffer = readUnseekableStream(fp, limit, &length, &atEof);
        (void)atEof;    /* readBytes是字节口径，不按编码收尾 */
        if (ferror(fp)) {
            /* errno要在使用缓冲区之前取走（见recordReadError）；缓冲区不在这里
               释放——失败时它承载"已读到的部分"、随结果交给调用方（见开发疑问
               记录214二.9） */
            recordReadError(req, fp);
        }
        req->bytes = prependPendingBytes(req->file, (viola$lang$uint8 *)buffer, &length);
        *req->resultLength = (viola$lang$uint64)length;
        recordReadByteCount(req, (viola$lang$uint64)length);
        req->done = 1;
        return;
    }
    viola$lang$int64 saved = streamTell(fp);
    streamSeek(fp, 0, SEEK_END);
    viola$lang$int64 size = streamTell(fp);
    streamSeek(fp, saved, SEEK_SET);
    if (size < 0) {
        size = 0;
    }
    /* 本次要读的字节数（同handleRead） */
    viola$lang$uint64 want = (viola$lang$uint64)size;
    if (limit != VIOLA_IO_READ_UNLIMITED && limit < want) {
        want = limit;
    }
    /* 快照大小为0时仍要真正尝试一次读（见.ai_changes/0.1/247的D3）：fdopen包装
       只写描述符后，read 必须像CPython那样由底层读失败报EBADF（包括空文件）；
       若因want==0而跳过fread，就会静默返回空串。对普通空文件，这一次读返回
       EOF（feof而非ferror），结果仍是空串，不产生错误。 */
    if (want == 0) {
        want = 1;
    }
    /* 分配走OOM助手（want个元素、每个1字节，见.ai_changes/0.1/207五.2） */
    viola$lang$uint8 *bytes = (viola$lang$uint8 *)viola$mallocArray((size_t)want, 1);
    errno = 0;
    size_t readSize = fread(bytes, 1, (size_t)want, fp);
    if (ferror(fp)) {
        recordReadError(req, fp);
    }
    /* 失败时readSize同样是有效的"已读到"字节数（见.ai_changes/0.1/214二.9）：数组
       按它构造，调用方能拿到部分数据；readSize==0时缓冲区由newByteArray按
       size==0释放。上一次次限字符串读取留下的待续字节并入结果最前面。 */
    size_t length = readSize;
    req->bytes = prependPendingBytes(req->file, bytes, &length);
    *req->resultLength = (viola$lang$uint64)length;
    recordReadByteCount(req, (viola$lang$uint64)length);
    req->done = 1;
}

/* 写入前的准备：更新流（os.fdopen 包装出来的 "r+" 句柄）在读之后写之前，
   C标准要求有一次文件定位调用，否则写可能被静默丢弃（实测本机CRT上
   fread 之后直接 fwrite 会返回0且文件无变化）。这里补一次 fseek(SEEK_CUR)：
   可定位流上位置不变，管道等不可定位流失败时清掉错误标志后照常写。
   读路径里的 fseek/ftell 本身就是定位调用，所以只在写入口补这一句即可
   （见.ai_changes/0.1/206四）。 */
static void prepareStreamForWrite(FILE *fp) {
    if (fseek(fp, 0, SEEK_CUR) != 0) {
        clearerr(fp);
    }
}

/* 把一段字节写到流上并在失败时记下原因（见.ai_changes/0.1/212二.17）。
   data为NULL且length为0是"写0字节"的成功路径（空串/空数组），不单独判断。
   两处写入（handleWrite/handleWriteBytes）共用：fwrite失败与fflush失败区分开
   ——小数据量写入通常先进FILE缓冲区、在fflush这一步才真正落到描述符上，
   所以"写无读者的管道"这类失败多半在flush上报出，文本里如实说明。 */
static void writeStreamBytes(viola$io$FileRequest *req, const char *data, size_t length) {
    FILE *fp = (FILE *)req->file->fp;
    size_t written;
    prepareStreamForWrite(fp);
    errno = 0;
    written = fwrite(data, 1, length, fp);
    if (written < length || ferror(fp)) {
        /* 短写或流已进入错误状态：fwrite按C标准在失败时置错误标志，短写必然是
           失败（数据静默丢失的原路径，见.ai_changes/0.1/212二.17） */
        recordStreamError(req, "write", "cannot write to file descriptor",
                          streamDescriptor(fp), errno);
        /* 错误标志是粘性的：不清掉它，下一次写入即使自己没出错也会因为上一次
           留下的标志被报成失败，而那时errno已被清零、文本只能给"unknown error"
           （见.ai_changes/0.1/212二.17的验收）。清掉后每次失败都带上本次的errno；
           失败已经上报过，不存在"静默"——清标志只是让下一次从头判断。 */
        clearerr(fp);
        return;
    }
    errno = 0;
    if (fflush(fp) != 0) {
        recordStreamError(req, "write", "cannot flush file descriptor",
                          streamDescriptor(fp), errno);
        clearerr(fp);
    }
}

static void handleWrite(viola$lang$global_resource_manager$Request *base) {
    viola$io$FileRequest *req = (viola$io$FileRequest *)base;
    if (req->file == NULL) {
        req->done = 1;
        return;
    }
    if (req->file->fp == NULL) {
        /* 已关闭：由入口抛ValueError（见io.vla的close说明） */
        req->closedError = 1;
        req->done = 1;
        return;
    }
    if (req->content != NULL) {
        /* 按file的编码转换（默认utf-8的surrogateescape口径，见encoding.h）。
           编码失败时不写出任何字节（CPython先编码、后写）；utf-16在流起点
           写出BOM（见streamAtStart）。 */
        size_t length = 0;
        int failed = 0;
        int atStart = streamAtStart((FILE *)req->file->fp);
        char *text = encodeStreamBytes(req, req->content, atStart, &length, &failed);
        if (!failed) {
            writeStreamBytes(req, text, length);
            free(text);
        }
    }
    req->done = 1;
}

static void handleWriteBytes(viola$lang$global_resource_manager$Request *base) {
    viola$io$FileRequest *req = (viola$io$FileRequest *)base;
    if (req->file == NULL) {
        req->done = 1;
        return;
    }
    if (req->file->fp == NULL) {
        /* 已关闭：同handleWrite */
        req->closedError = 1;
        req->done = 1;
        return;
    }
    if (req->bytes != NULL) {
        writeStreamBytes(req, (const char *)req->bytes, (size_t)req->bytesLength);
    }
    req->done = 1;
}

/* writelines(file, lines)：逐条按file编码（默认utf-8的surrogateescape口径）
   写出，条目之间不添加分隔符/换行（CPython的writelines口径）。第一条写失败
   即停：req->errorVerb或req->encodingError已置位，后续写入只可能是同一错误
   的下游反应。 */
static void handleWriteLines(viola$lang$global_resource_manager$Request *base) {
    viola$io$FileRequest *req = (viola$io$FileRequest *)base;
    if (req->file == NULL) {
        req->done = 1;
        return;
    }
    if (req->file->fp == NULL) {
        /* 已关闭：由入口抛ValueError */
        req->closedError = 1;
        req->done = 1;
        return;
    }
    if (req->lines != NULL) {
        viola$lang$uint64 i;
        FILE *fp = (FILE *)req->file->fp;
        for (i = 0; i < req->lines->size; i++) {
            /* NULL元素按空串写出（与write对NULL content的口径一致） */
            viola$lang$string *line = VIOLA_STRING_NONNULL(req->lines->data[i]);
            size_t length = 0;
            int failed = 0;
            int atStart = streamAtStart(fp);
            char *text = encodeStreamBytes(req, line, atStart, &length, &failed);
            if (failed) {
                break;
            }
            writeStreamBytes(req, text, length);
            free(text);
            if (req->errorVerb != NULL) {
                break;
            }
        }
    }
    req->done = 1;
}

/* 注册文件请求处理器（由资源管理器初始化时调用） */
void viola$io$registerFileHandlers(void) {
    viola$lang$global_resource_manager$registerHandler(VIOLA_FILE_REQUEST_OPEN, handleOpen);
    viola$lang$global_resource_manager$registerHandler(VIOLA_FILE_REQUEST_CLOSE, handleClose);
    viola$lang$global_resource_manager$registerHandler(VIOLA_FILE_REQUEST_READ, handleRead);
    viola$lang$global_resource_manager$registerHandler(VIOLA_FILE_REQUEST_READ_BYTES, handleReadBytes);
    viola$lang$global_resource_manager$registerHandler(VIOLA_FILE_REQUEST_WRITE, handleWrite);
    viola$lang$global_resource_manager$registerHandler(VIOLA_FILE_REQUEST_WRITE_BYTES, handleWriteBytes);
    viola$lang$global_resource_manager$registerHandler(VIOLA_FILE_REQUEST_SEEK, handleSeek);
    viola$lang$global_resource_manager$registerHandler(VIOLA_FILE_REQUEST_TELL, handleTell);
    viola$lang$global_resource_manager$registerHandler(VIOLA_FILE_REQUEST_FLUSH, handleFlush);
    viola$lang$global_resource_manager$registerHandler(VIOLA_FILE_REQUEST_READLINE, handleReadLine);
    viola$lang$global_resource_manager$registerHandler(VIOLA_FILE_REQUEST_READLINES, handleReadLines);
    viola$lang$global_resource_manager$registerHandler(VIOLA_FILE_REQUEST_WRITELINES, handleWriteLines);
    viola$lang$global_resource_manager$registerHandler(VIOLA_FILE_REQUEST_TRUNCATE, handleTruncate);
    viola$lang$global_resource_manager$registerHandler(VIOLA_FILE_REQUEST_FILENO, handleFileno);
}

/* ================= 异常上报（见.ai_changes/0.1/207五.3） ================= */

/* 按类别构造异常并写入listener->exception：文本由调用方按snprintf给出
   （与lang/string.c的indexErrorSigned等同一条路径：生成的调用点在原生
   调用之后读listener->exception，异常由此进入Viola层的try/catch）。
   listener为NULL时静默返回（正常路径不会发生；调用方随即给出确定结果）。

   227轮起按CPython的分族抛出（见.ai_changes/0.1/227二.1）：原先一律抛
   viola.lang.exception.Exception基类，而CPython对这些失败抛ValueError/
   OSError家族，移植代码里的`catch (ValueError)`/`catch (OSError)`因而接不到。
   kind由各调用方按CPython 3.14的实测行为选定——errno式失败走
   viola$lang$exception$kindForErrno（本文件用到的都是标准errno），参数值
   本身不合法走VIOLA$EXC_VALUE_ERROR，句柄方向不支持走
   VIOLA$EXC_UNSUPPORTED_OPERATION。**文本一字未动**。
   构造与上报（含原先手工做的message释放，见.ai_changes/0.1/190）走运行库的
   viola$lang$exception$raiseKind。

   上报口径按.ai_changes/0.1/215二.3/二.10的答复**统一为"后抛优先 + 上下文链"**
   （与其它运行库一致，见lang/exception.c的viola$lang$exception$raise）：新抛出的
   这条成为主异常，先前正在传播的那条（典型形状：read/readBytes失败正在栈展开，
   而局部句柄在这条清理路径上析构、fclose又失败）退到新异常的上下文链上、随新异常
   一同报告（what()追加"\n\tsuppressed: <文本>"行，见lang/exception.c）。
   214轮此处曾是相反的"先抛优先"（新异常挂到旧异常上），本轮按答复改回CPython的
   方向：处理中抛出新异常时新异常传播、旧异常作为它的上下文。 */
static void raiseFileError(viola$threads$Listener *listener,
                           viola$lang$exception$Kind kind, const char *message) {
    viola$lang$exception$raiseKind(listener, kind, message);
}

/* 模式不支持（CPython的ValueError口径，见.ai_changes/0.1/227二.1）：文本给出模式串
   并列出支持的形式。CPython 3.14实测：open(f, "q") -> ValueError("invalid mode: 'q'")，
   故抛具体的viola.lang.exception.ValueError类（catch (Exception)照旧接住）。 */
static void raiseInvalidModeError(viola$threads$Listener *listener,
                                  const viola$lang$string *mode) {
    char message[512];
    /* 报文里的字符串用toDisplayCharString：NULL归一来的空串显示为<NULL>
       （见.ai_changes/0.1/235二.6） */
    char *modeText = viola$lang$string$toDisplayCharString(mode);
    snprintf(message, sizeof(message),
             "invalid mode: '%s' (expected one of r/w/a/x, optionally with '+' and/or 'b'/'t')",
             modeText != NULL ? modeText : "?");
    free(modeText);
    raiseFileError(listener, VIOLA$EXC_VALUE_ERROR, message);
}

/* 打开失败（CPython的FileNotFoundError/PermissionError/FileExistsError口径）：
   文本按CPython 3.14的形状逐字符对齐——`[Errno <errno>] <strerror>: '<路径>'`
   （实测3.14.7：open("no_such","r") -> FileNotFoundError("[Errno 2] No such file
   or directory: 'no_such'")）。errno为0（CRT没设errno）时给CPython的
   errno=None形状`[Errno None] unknown error: '<路径>'`。
   改前是本库自己的形状"open failed: cannot open '<路径>' in mode '<模式>': <原因>"，
   与同一函数打开目录时的CPython形状不一致（移植代码按CPython的"[Errno 2] ..."
   前缀匹配会落空，见232.txt一.41/二.5的答复"统一"）；模式串不再出现在文本里
   （CPython也不带），需要的调用方看自己的实参。
   异常类按errno选（见.ai_changes/0.1/227二.1）：kindForErrno把ENOENT映射到
   FileNotFoundError、EEXIST到FileExistsError、EACCES/EPERM到PermissionError
   等，其余errno落到OSError（CPython正是按errno在OSError.__new__里选具体类）。 */
static void raiseOpenError(viola$threads$Listener *listener, const viola$lang$string *path,
                           int errorNumber) {
    char message[512];
    char *pathText = viola$lang$string$toDisplayCharString(path);
    const char *shownPath = pathText != NULL ? pathText : "?";
    if (errorNumber != 0) {
        snprintf(message, sizeof(message), "[Errno %d] %s: '%s'", errorNumber,
                 strerror(errorNumber), shownPath);
    } else {
        snprintf(message, sizeof(message), "[Errno None] unknown error: '%s'", shownPath);
    }
    free(pathText);
    raiseFileError(listener, viola$lang$exception$kindForErrno(errorNumber), message);
}

/* 访问方向不允许（CPython的io.UnsupportedOperation口径，见.ai_changes/0.1/227二.1）：
   只写句柄上read、只读句柄上write在原先的实现里是静默失败（read得空串、
   write什么也不做），现按CPython上报可捕获异常。文本给出主模式字符。
   CPython 3.14实测：open(f, "r").write(...) -> io.UnsupportedOperation
   （"not writable"，属OSError家族；它也继承ValueError，本语言只支持单继承、
   故只挂OSError一侧，见lang/exception.vla的说明）。 */
/* NULL（零值）句柄上的操作：类/接口的空接收者由编译器生成的守卫报
   "null receiver: cannot call 'C.m' on a null C"（末段点名**类名**），本函数
   自246轮起按.ai_changes/0.1/246二.5的答复"把file族统一为类名"把末段改为类名
   "file"（改前是泛指的"file handle"），与编译器生成的报文逐字同构——
   "'<类名>.<方法名>' on a null <类名>"（见lang/exception.c的
   viola$lang$exception$nullReceiverError）；两族文本自此只有类名/方法名不同。
   wrapper类则由其原生实现决定口径（见手册"空接收者"一节）。file的5个操作
   原先对NULL句柄**静默成功**：read当"空文件"返回空串、write当作写完、
   readBytes给空数组——用户拿不到任何诊断（CPython对已关闭/无效的文件对象抛
   ValueError）。现按同一族给出可捕获的定向异常（见.ai_changes/0.1/244二.5的答复
   "请给出类似null receiver的定向错误"）。
   报文由本函数给出、异常类固定为viola.lang.exception.RuntimeException（见
   runtime.h的viola$lang$exception$nullValueReport，运行库侧上报入口、无源位置）；
   上报后调用方返回该操作的确定结果（空串/0/空数组），与"只写句柄上读"同款。 */
static void reportNullFileOperation(viola$threads$Listener *listener, const char *operation) {
    char message[128];
    snprintf(message, sizeof(message),
             "null receiver: cannot call 'file.%s' on a null file", operation);
    viola$lang$exception$nullValueReport(listener, message);
}

static void raiseDirectionError(viola$threads$Listener *listener, const viola$io$file *file,
                                int reading) {
    char message[128];
    char modeChar = (file->modeChar >= 32 && file->modeChar < 127)
                        ? (char)file->modeChar
                        : '?';
    snprintf(message, sizeof(message), "file not open for %s (mode '%c')",
             reading ? "reading" : "writing", modeChar);
    raiseFileError(listener, VIOLA$EXC_UNSUPPORTED_OPERATION, message);
}

/* 流操作失败（write/flush/close）的异常文本（见.ai_changes/0.1/212二.17）：格式与
   os.c的raiseFdError一致（"<函数名> failed: <动作短语> <描述符>: <errno文本>"，
   errno为0时给"unknown error"），故io侧与os.write同场景的文本风格一致。
   file结构体没有路径字段，标识用描述符（见.ai_changes/0.1/212二.17）。
   异常类按errno选（见.ai_changes/0.1/227二.1），与os.c的同名失败同口径。 */
static void raiseStreamError(viola$threads$Listener *listener, const char *errorFunction,
                             const char *errorVerb, int fd, int errorNumber) {
    char message[256];
    const char *reason = errorNumber != 0 ? strerror(errorNumber) : "unknown error";
    snprintf(message, sizeof(message), "%s failed: %s %d: %s", errorFunction, errorVerb,
             fd, reason);
    raiseFileError(listener, viola$lang$exception$kindForErrno(errorNumber), message);
}

/* 已关闭句柄上的流操作（CPython 3.14.7实测：open(...).close()之后
   read/readline/readlines/write/writelines/seek/tell/flush 一律给
   ValueError("I/O operation on closed file.")，异常类是ValueError而非OSError。
   本库的判据是file->fp == NULL（close/__del__置空，见io.vla的close说明）。 */
static void raiseClosedFileError(viola$threads$Listener *listener) {
    raiseFileError(listener, VIOLA$EXC_VALUE_ERROR, "I/O operation on closed file.");
}

/* seek的whence不是0/1/2（CPython 3.14.7实测：
   f.seek(0, 3) -> ValueError("invalid whence (3, should be 0, 1 or 2)")，
   文本逐字对齐）。关闭判定先于本判定（已关闭时CPython给closed的ValueError）。 */
static void raiseInvalidWhenceError(viola$threads$Listener *listener,
                                    viola$lang$int32 whence) {
    char message[128];
    snprintf(message, sizeof(message), "invalid whence (%d, should be 0, 1 or 2)",
             (int)whence);
    raiseFileError(listener, VIOLA$EXC_VALUE_ERROR, message);
}

/* 路径是否含内嵌的'\0'（U+0000）：有则系统调用只会看到NUL之前的部分，作用在
   与调用方给出的**不同**路径上（"a\0b"实际打开的是"a"）。与viola.os/os.path的
   本轮口径统一（见.ai_changes/0.1/212一.33、211-196.txt五.33）。 */
static viola$lang$bool openPathHasNul(const viola$lang$string *path) {
    for (viola$lang$uint64 i = 0; path != NULL && i < path->length; i++) {
        if (path->data[i] == (viola$lang$uint16)0) {
            return true;
        }
    }
    return false;
}

/* 含内嵌NUL的路径（CPython 3.14实测：open("a\0b", "r") ->
   ValueError("embedded null character")，见.ai_changes/0.1/227二.1的ValueError口径）：
   文本按CPython逐字符对齐（232.txt二.5"统一失败文本"的答复：改前是本库形状
   "open failed: cannot open '<NUL之前那段>' in mode '<模式>': ... (path contains
   a NUL character)"，与同一函数的其它失败文本风格不一）。CPython的这条不带路径
   （路径打印出来只到NUL为止，反而误导），故本库也不再打印。 */
static void raiseNulPathError(viola$threads$Listener *listener) {
    raiseFileError(listener, VIOLA$EXC_VALUE_ERROR, "embedded null character");
}

/* 目标路径是否为**已存在的目录**（226轮，.ai_changes/0.1/225.txt二.10）：
   改前POSIX上`open(目录, "r")`会**成功**（glibc的fopen只做open(O_RDONLY)，
   目录可被open），失败被推迟到第一次read()（读得EISDIR）；CPython在open()时
   就抛。Windows上改前由UCRT的fopen以EACCES失败，但文本是本库自己的形状。
   这里在打开**之前**判断，两个平台在open()时给出与CPython同形的文本
   （见raiseDirectoryOpenError）。检查放在模式校验与NUL路径检查之后，与CPython
   的顺序一致（"非法模式+目录"报非法模式、"含NUL+目录"报ValueError）。

   判断走平台各自的接口（POSIX：toCharString+stat；Windows：
   toWidePath+GetFileAttributesW）——Windows必须走宽字符（见toWidePath的说明，
   非ASCII路径按ANSI码页重解释会判错）。 */
static viola$lang$bool openPathIsDirectory(const viola$lang$string *path) {
#ifdef _WIN32
    wchar_t *widePath = toWidePath(path);
    DWORD attributes = GetFileAttributesW(widePath);
    free(widePath);
    return attributes != INVALID_FILE_ATTRIBUTES &&
           (attributes & FILE_ATTRIBUTE_DIRECTORY) != 0;
#else
    char *pathText = viola$lang$string$toCharString(path);
    struct stat info;
    int status = pathText != NULL ? stat(pathText, &info) : -1;
    free(pathText);
    return status == 0 && S_ISDIR(info.st_mode);
#endif
}

/* open()的目标是目录（见openPathIsDirectory）：文本按CPython 3.14的形状逐字符
   对齐（两平台实测，见探针p02_dir）——
     · POSIX：r/rb/r+/w/a/w+/a+ 给"[Errno 21] Is a directory: '<路径>'"，
       **x**给"[Errno 17] File exists: '<路径>'"（CPython先撞上"已存在"）；
     · Windows：**所有模式**（含x）都给"[Errno 13] Permission denied: '<路径>'"。
   文本用strerror(对应errno)取短语（'Is a directory'/'File exists'/'Permission
   denied'），与CPython的errno表在C locale下一致——本库其余错误文本同样用strerror。
   异常类按平台选（见.ai_changes/0.1/227二.1；与文本里的errno一致）：
   Windows是PermissionError（errno 13，CPython实测open(目录, "r")与
   open(目录, "x")都给PermissionError），POSIX的普通模式是IsADirectoryError
   （errno 21）、独占模式x是FileExistsError（errno 17）。 */
static void raiseDirectoryOpenError(viola$threads$Listener *listener,
                                    const viola$lang$string *path,
                                    const viola$io$OpenMode *mode) {
    char message[512];
    char *pathText = viola$lang$string$toDisplayCharString(path);
    const char *shownPath = pathText != NULL ? pathText : "?";
    viola$lang$exception$Kind kind;
#ifdef _WIN32
    (void)mode;
    kind = VIOLA$EXC_PERMISSION_ERROR;
    snprintf(message, sizeof(message), "[Errno %d] %s: '%s'", EACCES, strerror(EACCES),
             shownPath);
#else
    kind = mode->exclusive ? VIOLA$EXC_FILE_EXISTS_ERROR : VIOLA$EXC_IS_A_DIRECTORY_ERROR;
    if (mode->exclusive) {
        snprintf(message, sizeof(message), "[Errno %d] %s: '%s'", EEXIST, strerror(EEXIST),
                 shownPath);
    } else {
        snprintf(message, sizeof(message), "[Errno %d] %s: '%s'", EISDIR, strerror(EISDIR),
                 shownPath);
    }
#endif
    free(pathText);
    raiseFileError(listener, kind, message);
}

/* 未知编码（open/file.__new__的encoding参数）：CPython的
   LookupError("unknown encoding: <名>")，文本逐字对齐。编码名在入口解析，
   故不必进主线程；解析失败时文件不会被打开。 */
static void raiseUnknownEncodingError(viola$threads$Listener *listener,
                                      const viola$lang$string *encoding) {
    char message[512];
    char *text = viola$lang$string$toCharString(encoding);
    snprintf(message, sizeof(message), "unknown encoding: %s", text != NULL ? text : "");
    free(text);
    raiseFileError(listener, VIOLA$EXC_LOOKUP_ERROR, message);
}

/* 构造uint8[]数组（readBytes的结果）：size为0时data为NULL（空数组的约定，
   与改动前一致）并释放传入的缓冲区。 */
static viola$lang$uint8$$array *newByteArray(viola$lang$uint8 *data, viola$lang$uint64 size) {
    viola$lang$uint8$$array *arr =
        (viola$lang$uint8$$array *)viola$malloc(sizeof(viola$lang$uint8$$array));
    arr->$refCount = 1;
    arr->$parent = NULL;
    /* 运行期类型信息：(as T)的动态转换据此判别实际类型（见.ai_changes/0.1/216） */
    arr->$$vtable = (viola$lang$ptr)&viola$lang$uint8$$array$$tag;
    arr->size = size;
    arr->data = size > 0 ? data : NULL;
    if (size == 0) {
        free(data);
    }
    return arr;
}

/* ================= Viola接口 ================= */

/* file.__new__(path, mode, encoding) -> this（与open函数等效） */
void viola$io$file$__new__$_0(viola$lang$string *path, viola$lang$string *mode,
                              viola$lang$string *encoding, viola$io$file **this,
                              viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    mode = VIOLA_STRING_NONNULL(mode);
    encoding = VIOLA_STRING_NONNULL(encoding);
    viola$io$file$open(path, mode, encoding, this, listener);
}

/* open()的默认参数全局变量（编译器生成的默认参数引用指向这里）：
 * mode = "r"，encoding = "utf-8"。引用计数为1使清理代码不会释放
 * 该静态对象（见.ai_changes/0.1/70）。 */
static viola$lang$string _viola_io_default_mode = {
    1, NULL, (viola$lang$ptr)&viola$lang$type$string$$tag, 1,
    (viola$lang$uint16 *)&(viola$lang$uint16[]){ 'r' }, 0
};
static viola$lang$string _viola_io_default_encoding = {
    1, NULL, (viola$lang$ptr)&viola$lang$type$string$$tag, 5,
    (viola$lang$uint16 *)&(viola$lang$uint16[]){ 'u', 't', 'f', '-', '8' }, 0
};
viola$lang$string *viola$io$file$open$$default$mode = &_viola_io_default_mode;
viola$lang$string *viola$io$file$open$$default$encoding = &_viola_io_default_encoding;

/* read()/readBytes()/readWithCount()的length默认参数全局变量（-1＝全读，即读到EOF；
   见.ai_changes/0.1/213二.4与214二.7）。值类型没有静态对象要保护，直接给出常量。 */
viola$lang$int64 viola$io$file$read$$default$length = -1;
viola$lang$int64 viola$io$file$readBytes$$default$length = -1;
viola$lang$int64 viola$io$file$readWithCount$$default$length = -1;

/* open(path, mode, encoding) -> file */
void viola$io$file$open(viola$lang$string *path, viola$lang$string *mode,
                   viola$lang$string *encoding, viola$io$file **f,
                   viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    mode = VIOLA_STRING_NONNULL(mode);
    encoding = VIOLA_STRING_NONNULL(encoding);
    viola$io$OpenMode openMode;
    viola$lang$uint32 codec;
    /* 结果槽位先置NULL：模式不支持或打开失败时它就是确定结果，且生成的代码
       在异常路径上会析构本槽位（viola$io$file$__del__$_0对NULL是空操作，
       见.ai_changes/0.1/207五.3） */
    *f = NULL;
    if (!parseOpenMode(mode, &openMode)) {
        /* 模式不支持：CPython的ValueError口径（模式串校验不必进主线程，
           故在此直接上报，不再提交请求） */
        raiseInvalidModeError(listener, mode);
        return;
    }
    if (openPathHasNul(path)) {
        /* 路径含内嵌'\0'：不再"按NUL之前那段"静默打开（那会打开一条与调用方
           给出的不同的路径），改为上报可捕获异常（见.ai_changes/0.1/212一.33）。
           检查放在模式校验之后：CPython的open()对"非法模式+含NUL路径"报的是
           非法模式（实测），本库取同一顺序。 */
        raiseNulPathError(listener);
        return;
    }
    if (openPathIsDirectory(path)) {
        /* 目标是目录：CPython在open()时就报错，不经由read()（见
           openPathIsDirectory的说明）。改前POSIX上"r"/"rb"/"r+"会打开成功、
           读到EISDIR才失败，现在打开前即上报（见.ai_changes/0.1/225.txt二.10）。 */
        raiseDirectoryOpenError(listener, path, &openMode);
        return;
    }
    /* 编码名在打开前解析（CPython的LookupError口径）：未知名字直接上报、
       不再打开文件；编码id随请求带到处理器，写到file对象上。二进制模式
       同样接受encoding参数（本库的I/O始终是同一字节流，不学CPython
       "binary mode doesn't take an encoding argument"的拒绝口径）。 */
    if (!viola$io$encoding$fromName(encoding, &codec)) {
        raiseUnknownEncodingError(listener, encoding);
        return;
    }
    /* 分配走OOM助手：请求对象需要零初始化（含done与失败时的errno），
       故用viola$calloc（见.ai_changes/0.1/207五.2） */
    viola$io$FileRequest *req = (viola$io$FileRequest *)viola$calloc(1, sizeof(viola$io$FileRequest));
    req->base.type = VIOLA_FILE_REQUEST_OPEN;
    req->path = path;
    req->mode = mode;
    req->resultFile = f;
    req->openMode = openMode;
    req->encoding = codec;
    submitOrRun(req, listener);
    if (*f == NULL) {
        /* 打开失败（文件不存在、无权限、独占创建时已存在等）：上报路径、模式
           与errno文本，由try/catch捕获（见.ai_changes/0.1/207五.3） */
        raiseOpenError(listener, path, req->openErrno);
    }
    free(req);
}

/* readWithCount(file, length) -> (string result, int64 count) */
void viola$io$file$readWithCount(viola$io$file *file, viola$lang$int64 length,
                            viola$lang$string **result, viola$lang$int64 *count,
                            viola$threads$Listener *listener) {
    if (file == NULL) {
        reportNullFileOperation(listener, "readWithCount");
        *result = viola$lang$string$fromCharString("");
        *count = 0;
        return;
    }
    if (file->fp == NULL) {
        /* 已关闭：CPython对关闭后的read一律给ValueError（见io.vla的close说明），
           且关闭判定先于方向判定（CPython实测：只读文件关闭后write给closed的
           ValueError而不是not writable） */
        raiseClosedFileError(listener);
        *result = viola$lang$string$fromCharString("");
        *count = 0;
        return;
    }
    if (!file->readable) {
        /* 只写句柄上读：上报可捕获异常并给出确定的空串（原先静默返回空串，
           CPython的io.UnsupportedOperation口径，见.ai_changes/0.1/207五.3） */
        raiseDirectionError(listener, file, 1);
        *result = viola$lang$string$fromCharString("");
        *count = 0;
        return;
    }
    /* 分配走OOM助手：请求对象需要零初始化（含done），故用viola$calloc
       （见.ai_changes/0.1/207五.2） */
    viola$io$FileRequest *req = (viola$io$FileRequest *)viola$calloc(1, sizeof(viola$io$FileRequest));
    req->base.type = VIOLA_FILE_REQUEST_READ;
    req->file = file;
    req->readLength = length;
    req->resultString = result;
    /* 字节数返回槽（见.ai_changes/0.1/214二.7）：处理器的每条出口路径都会经
       recordReadByteCount写它——成功给实际读到的字节数、失败给"已读到的部分"
       的字节数、确定空结果给0 */
    req->resultByteCount = count;
    submitOrRun(req, listener);
    if (req->closedError) {
        /* close与本次读由不同线程竞争时，串行化顺序可能让处理器看到已关闭：
           此时结果槽是空串/0，按CPython抛ValueError（见io.vla的close说明） */
        raiseClosedFileError(listener);
        free(req);
        return;
    }
    if (req->errorVerb != NULL) {
        /* 读取失败上报为可捕获异常（见.ai_changes/0.1/213二.4）：原先底层描述符
           已被关闭（EBADF）时静默返回空串——EOF的空读是合法语义、两者原先
           不可区分；现按ferror判定，真失败在此上报（文本与os.write同形）。
           结果与count槽已由处理器写好"已读到的部分"（见.ai_changes/0.1/214二.9），
           异常在这里抛出，故catch处理程序能保住这部分数据；未捕获时异常会跳过
           其后的语句，不会把不完整数据当成读到的全文。 */
        raiseStreamError(listener, req->errorFunction, req->errorVerb, req->errorFd,
                         req->errorNumber);
    } else if (req->encodingError[0] != '\0') {
        /* 解码失败（269轮换族为UnicodeDecodeError；catch (ValueError)经父类链
           仍接住）。报文由处理器按CPython的UnicodeDecodeError形状构造。读失败
           （OSError）优先于它上报——部分数据在失败状态下可能再触发一个解码错误。 */
        raiseFileError(listener, VIOLA$EXC_UNICODE_DECODE_ERROR, req->encodingError);
    }
    free(req);
}

/* read(file, length) -> string（经readWithCount实现，读到的字节数丢弃）：
   两者共用同一份读取逻辑，避免"read/readWithCount各自漂移"（见io.vla的说明与
   .ai_changes/0.1/214二.7）。 */
void viola$io$file$read(viola$io$file *file, viola$lang$int64 length,
                   viola$lang$string **result, viola$threads$Listener *listener) {
    if (file == NULL) {
        /* 报文按用户写的函数名（read）：本函数是readWithCount的薄壳，判据在
           后者里也有，但那里报的是"readWithCount"（见readWithCount） */
        reportNullFileOperation(listener, "read");
        *result = viola$lang$string$fromCharString("");
        return;
    }
    viola$lang$int64 count = 0;
    viola$io$file$readWithCount(file, length, result, &count, listener);
}

/* readBytes(file, length) -> uint8[] */
void viola$io$file$readBytes(viola$io$file *file, viola$lang$int64 length,
                        viola$lang$uint8$$array **result,
                        viola$threads$Listener *listener) {
    if (file == NULL) {
        reportNullFileOperation(listener, "readBytes");
        *result = newByteArray(NULL, 0);
        return;
    }
    if (file->fp == NULL) {
        /* 已关闭：同readWithCount（关闭判定先于方向判定） */
        raiseClosedFileError(listener);
        *result = newByteArray(NULL, 0);
        return;
    }
    if (!file->readable) {
        /* 只写句柄上读：同read（见.ai_changes/0.1/207五.3），给出确定的空数组 */
        raiseDirectionError(listener, file, 1);
        *result = newByteArray(NULL, 0);
        return;
    }
    viola$lang$uint64 resultLength = 0;
    /* 分配走OOM助手：请求对象需要零初始化（含done），故用viola$calloc
       （见.ai_changes/0.1/207五.2） */
    viola$io$FileRequest *req = (viola$io$FileRequest *)viola$calloc(1, sizeof(viola$io$FileRequest));
    req->base.type = VIOLA_FILE_REQUEST_READ_BYTES;
    req->file = file;
    req->readLength = length;
    req->resultLength = &resultLength;
    submitOrRun(req, listener);
    *result = newByteArray(req->bytes, resultLength);
    if (req->closedError) {
        /* 同readWithCount：处理器看到已关闭时按CPython抛ValueError */
        raiseClosedFileError(listener);
        free(req);
        return;
    }
    if (req->errorVerb != NULL) {
        /* 同read（见.ai_changes/0.1/213二.4）：异常在此上报；数组里是"已读到的
           部分"（.ai_changes/0.1/214二.9），失败时一个字节也没读到才是空数组 */
        raiseStreamError(listener, req->errorFunction, req->errorVerb, req->errorFd,
                         req->errorNumber);
    }
    free(req);
}

/* write(file, content) -> () */
void viola$io$file$write(viola$io$file *file, viola$lang$string *content,
                    viola$threads$Listener *listener) {
    content = VIOLA_STRING_NONNULL(content);
    if (file == NULL) {
        reportNullFileOperation(listener, "write");
        return;
    }
    if (file->fp == NULL) {
        /* 已关闭：关闭判定先于方向判定（CPython实测：已关闭的只读文件上write
           给closed的ValueError） */
        raiseClosedFileError(listener);
        return;
    }
    if (!file->writable) {
        /* 只读句柄上写：上报可捕获异常（原先静默忽略——实测文件内容不变、
           也无任何诊断，CPython的io.UnsupportedOperation口径，
           见.ai_changes/0.1/207五.3） */
        raiseDirectionError(listener, file, 0);
        return;
    }
    /* 分配走OOM助手：请求对象需要零初始化（含done），故用viola$calloc
       （见.ai_changes/0.1/207五.2） */
    viola$io$FileRequest *req = (viola$io$FileRequest *)viola$calloc(1, sizeof(viola$io$FileRequest));
    req->base.type = VIOLA_FILE_REQUEST_WRITE;
    req->file = file;
    req->content = content;
    submitOrRun(req, listener);
    if (req->closedError) {
        /* 同readWithCount：处理器看到已关闭时按CPython抛ValueError */
        raiseClosedFileError(listener);
        free(req);
        return;
    }
    if (req->errorVerb != NULL) {
        /* 写入/冲缓冲失败上报为可捕获异常（见.ai_changes/0.1/212二.17）：原先
           fwrite/fflush的返回值被丢弃，写无读者的管道、底层fd已关闭等场景下
           文件长度为0、数据静默丢失且在语言层不可观测 */
        raiseStreamError(listener, req->errorFunction, req->errorVerb, req->errorFd,
                         req->errorNumber);
    } else if (req->encodingError[0] != '\0') {
        /* 编码失败（非utf-8的严格编码遇到不可编码字符等）：按
           UnicodeEncodeError上报（269轮换族）；处理器在编码失败时不写出任何字节 */
        raiseFileError(listener, VIOLA$EXC_UNICODE_ENCODE_ERROR, req->encodingError);
    }
    free(req);
}

/* writeBytes(file, content: uint8[]) -> () */
void viola$io$file$writeBytes(viola$io$file *file, viola$lang$uint8$$array *content,
                         viola$threads$Listener *listener) {
    if (file == NULL) {
        reportNullFileOperation(listener, "writeBytes");
        return;
    }
    if (file->fp == NULL) {
        /* 已关闭：同write（关闭判定先于方向判定） */
        raiseClosedFileError(listener);
        return;
    }
    if (!file->writable) {
        /* 只读句柄上写：同write（见.ai_changes/0.1/207五.3） */
        raiseDirectionError(listener, file, 0);
        return;
    }
    /* 分配走OOM助手：请求对象需要零初始化（含done），故用viola$calloc
       （见.ai_changes/0.1/207五.2） */
    viola$io$FileRequest *req = (viola$io$FileRequest *)viola$calloc(1, sizeof(viola$io$FileRequest));
    req->base.type = VIOLA_FILE_REQUEST_WRITE_BYTES;
    req->file = file;
    req->bytes = content != NULL ? content->data : NULL;
    req->bytesLength = content != NULL ? content->size : 0;
    submitOrRun(req, listener);
    if (req->closedError) {
        /* 同write */
        raiseClosedFileError(listener);
        free(req);
        return;
    }
    if (req->errorVerb != NULL) {
        /* 同write（见.ai_changes/0.1/212二.17） */
        raiseStreamError(listener, req->errorFunction, req->errorVerb, req->errorFd,
                         req->errorNumber);
    }
    free(req);
}

/* seek(file, offset, whence) -> ()（whence：0=SEEK_SET、1=SEEK_CUR、2=SEEK_END）
   先于`seek(offset)`定义，使后者可直接转调（C需要先有原型）。
   入口的关闭/whence判定只是提前给出同一结果（不必进主线程）；处理器里还会
   按串行化顺序再判一次，故close与seek跨线程竞争时同样正确。 */
void viola$io$file$seek$_1(viola$io$file *_this, viola$lang$int64 offset,
                           viola$lang$int32 whence, viola$threads$Listener *listener) {
    if (_this == NULL) {
        reportNullFileOperation(listener, "seek");
        return;
    }
    if (_this->fp == NULL) {
        raiseClosedFileError(listener);
        return;
    }
    if (whence < 0 || whence > 2) {
        /* 非法whence（CPython的ValueError口径，文本见raiseInvalidWhenceError）；
           关闭判定在前，与CPython一致 */
        raiseInvalidWhenceError(listener, whence);
        return;
    }
    /* 分配走OOM助手：请求对象需要零初始化（含done/closedError），
       故用viola$calloc（见.ai_changes/0.1/207五.2） */
    viola$io$FileRequest *req = (viola$io$FileRequest *)viola$calloc(1, sizeof(viola$io$FileRequest));
    req->base.type = VIOLA_FILE_REQUEST_SEEK;
    req->file = _this;
    req->seekOffset = offset;
    req->seekWhence = whence;
    submitOrRun(req, listener);
    if (req->closedError) {
        raiseClosedFileError(listener);
    } else if (req->invalidWhence) {
        raiseInvalidWhenceError(listener, whence);
    } else if (req->errorVerb != NULL) {
        /* 不可定位流/底层seek失败：OSError家族（errno随文本一起给出） */
        raiseStreamError(listener, req->errorFunction, req->errorVerb, req->errorFd,
                         req->errorNumber);
    }
    free(req);
}

/* seek(file, offset) -> ()：whence缺省为SEEK_SET（与CPython的seek(offset)一致） */
void viola$io$file$seek$_0(viola$io$file *_this, viola$lang$int64 offset,
                           viola$threads$Listener *listener) {
    viola$io$file$seek$_1(_this, offset, 0, listener);
}

/* tell(file) -> int64 */
void viola$io$file$tell$_0(viola$io$file *_this, viola$lang$int64 *result,
                           viola$threads$Listener *listener) {
    if (_this == NULL) {
        reportNullFileOperation(listener, "tell");
        *result = 0;
        return;
    }
    if (_this->fp == NULL) {
        raiseClosedFileError(listener);
        *result = 0;
        return;
    }
    /* 分配走OOM助手：请求对象需要零初始化，故用viola$calloc */
    viola$io$FileRequest *req = (viola$io$FileRequest *)viola$calloc(1, sizeof(viola$io$FileRequest));
    req->base.type = VIOLA_FILE_REQUEST_TELL;
    req->file = _this;
    req->resultInt64 = result;
    submitOrRun(req, listener);
    if (req->closedError) {
        raiseClosedFileError(listener);
    } else if (req->errorVerb != NULL) {
        raiseStreamError(listener, req->errorFunction, req->errorVerb, req->errorFd,
                         req->errorNumber);
    }
    free(req);
}

/* truncate(file, size, hasSize) -> int64 的共用实现（269轮，.ai_changes/0.1/269）。
   入口的关闭/方向判定只是提前给出同一结果（不必进主线程）；处理器里还会按
   串行化顺序再判一次关闭，故close与truncate跨线程竞争时同样正确。 */
static void truncateImpl(viola$io$file *_this, viola$lang$int64 size, int hasSize,
                         viola$lang$int64 *result, viola$threads$Listener *listener) {
    if (_this == NULL) {
        reportNullFileOperation(listener, "truncate");
        *result = 0;
        return;
    }
    if (_this->fp == NULL) {
        raiseClosedFileError(listener);
        *result = 0;
        return;
    }
    if (!_this->writable) {
        /* 只读句柄上truncate：CPython的io.UnsupportedOperation口径（实测3.14
           open(path,"rb").truncate() -> UnsupportedOperation("truncate")；
           本库沿用write的方向错误文本"file not open for writing (mode '<c>')"，
           见.ai_changes/0.1/269） */
        raiseDirectionError(listener, _this, 0);
        *result = 0;
        return;
    }
    /* 分配走OOM助手：请求对象需要零初始化，故用viola$calloc */
    viola$io$FileRequest *req = (viola$io$FileRequest *)viola$calloc(1, sizeof(viola$io$FileRequest));
    req->base.type = VIOLA_FILE_REQUEST_TRUNCATE;
    req->file = _this;
    req->truncateSize = size;
    req->truncateHasSize = hasSize;
    req->resultInt64 = result;
    submitOrRun(req, listener);
    if (req->closedError) {
        raiseClosedFileError(listener);
    } else if (req->errorVerb != NULL) {
        /* 截断失败（负size的EINVAL、只读描述符的EACCES/EINVAL等）：OSError家族 */
        raiseStreamError(listener, req->errorFunction, req->errorVerb, req->errorFd,
                         req->errorNumber);
    }
    free(req);
}

/* truncate(file) -> int64：size缺省为当前流位置（CPython的truncate()口径） */
void viola$io$file$truncate$_0(viola$io$file *_this, viola$lang$int64 *result,
                               viola$threads$Listener *listener) {
    truncateImpl(_this, 0, 0, result, listener);
}

/* truncate(file, size) -> int64 */
void viola$io$file$truncate$_1(viola$io$file *_this, viola$lang$int64 size,
                               viola$lang$int64 *result,
                               viola$threads$Listener *listener) {
    truncateImpl(_this, size, 1, result, listener);
}

/* fileno(file) -> int32（269轮，.ai_changes/0.1/269） */
void viola$io$file$fileno$_0(viola$io$file *_this, viola$lang$int32 *result,
                             viola$threads$Listener *listener) {
    if (_this == NULL) {
        reportNullFileOperation(listener, "fileno");
        *result = -1;
        return;
    }
    if (_this->fp == NULL) {
        raiseClosedFileError(listener);
        *result = -1;
        return;
    }
    /* 分配走OOM助手：请求对象需要零初始化，故用viola$calloc */
    viola$io$FileRequest *req = (viola$io$FileRequest *)viola$calloc(1, sizeof(viola$io$FileRequest));
    req->base.type = VIOLA_FILE_REQUEST_FILENO;
    req->file = _this;
    req->resultInt32 = result;
    submitOrRun(req, listener);
    if (req->closedError) {
        raiseClosedFileError(listener);
    }
    free(req);
}

/* flush(file) -> () */
void viola$io$file$flush$_0(viola$io$file *_this, viola$threads$Listener *listener) {
    if (_this == NULL) {
        reportNullFileOperation(listener, "flush");
        return;
    }
    if (_this->fp == NULL) {
        raiseClosedFileError(listener);
        return;
    }
    /* 分配走OOM助手：请求对象需要零初始化，故用viola$calloc */
    viola$io$FileRequest *req = (viola$io$FileRequest *)viola$calloc(1, sizeof(viola$io$FileRequest));
    req->base.type = VIOLA_FILE_REQUEST_FLUSH;
    req->file = _this;
    submitOrRun(req, listener);
    if (req->closedError) {
        raiseClosedFileError(listener);
    } else if (req->errorVerb != NULL) {
        raiseStreamError(listener, req->errorFunction, req->errorVerb, req->errorFd,
                         req->errorNumber);
    }
    free(req);
}

/* close(file) -> ()：幂等（处理器对已关闭的句柄什么都不做，与CPython一致）。
   关闭失败（fclose/pclose失败）抛可捕获OSError；本函数只关闭流、不释放file
   对象本身（释放仍由__del__按引用计数负责，故不会二次关闭/二次释放）。 */
void viola$io$file$close$_0(viola$io$file *_this, viola$threads$Listener *listener) {
    if (_this == NULL) {
        reportNullFileOperation(listener, "close");
        return;
    }
    /* 分配走OOM助手：请求对象需要零初始化，故用viola$calloc */
    viola$io$FileRequest *req = (viola$io$FileRequest *)viola$calloc(1, sizeof(viola$io$FileRequest));
    req->base.type = VIOLA_FILE_REQUEST_CLOSE;
    req->file = _this;
    submitOrRun(req, listener);
    if (req->errorVerb != NULL) {
        raiseStreamError(listener, req->errorFunction, req->errorVerb, req->errorFd,
                         req->errorNumber);
    }
    free(req);
}

/* readline(file, size) -> string（先于readline()定义，使后者可直接转调） */
void viola$io$file$readline$_1(viola$io$file *_this, viola$lang$int64 size,
                               viola$lang$string **result,
                               viola$threads$Listener *listener) {
    if (_this == NULL) {
        reportNullFileOperation(listener, "readline");
        *result = viola$lang$string$fromCharString("");
        return;
    }
    if (_this->fp == NULL) {
        raiseClosedFileError(listener);
        *result = viola$lang$string$fromCharString("");
        return;
    }
    if (!_this->readable) {
        /* 只写句柄上读：与read同一口径（io.UnsupportedOperation） */
        raiseDirectionError(listener, _this, 1);
        *result = viola$lang$string$fromCharString("");
        return;
    }
    /* 分配走OOM助手：请求对象需要零初始化，故用viola$calloc */
    viola$io$FileRequest *req = (viola$io$FileRequest *)viola$calloc(1, sizeof(viola$io$FileRequest));
    req->base.type = VIOLA_FILE_REQUEST_READLINE;
    req->file = _this;
    req->readLength = size;
    req->resultString = result;
    submitOrRun(req, listener);
    if (req->closedError) {
        raiseClosedFileError(listener);
    } else if (req->errorVerb != NULL) {
        /* 读失败：结果槽里是已读到的部分（与read同口径），异常在此上报 */
        raiseStreamError(listener, req->errorFunction, req->errorVerb, req->errorFd,
                         req->errorNumber);
    } else if (req->encodingError[0] != '\0') {
        /* 本行无法按编码解码：结果槽是空串，按ValueError上报 */
        raiseFileError(listener, VIOLA$EXC_UNICODE_DECODE_ERROR, req->encodingError);
    }
    free(req);
}

/* readline(file) -> string：size缺省为-1（读到行尾/EOF） */
void viola$io$file$readline$_0(viola$io$file *_this, viola$lang$string **result,
                               viola$threads$Listener *listener) {
    viola$io$file$readline$_1(_this, -1, result, listener);
}

/* readlines(file) -> string[] */
void viola$io$file$readlines$_0(viola$io$file *_this,
                                viola$lang$string$$array **result,
                                viola$threads$Listener *listener) {
    if (_this == NULL) {
        reportNullFileOperation(listener, "readlines");
        *result = newEmptyStringArray();
        return;
    }
    if (_this->fp == NULL) {
        raiseClosedFileError(listener);
        *result = newEmptyStringArray();
        return;
    }
    if (!_this->readable) {
        /* 只写句柄上读：与read同一口径 */
        raiseDirectionError(listener, _this, 1);
        *result = newEmptyStringArray();
        return;
    }
    /* 分配走OOM助手：请求对象需要零初始化，故用viola$calloc */
    viola$io$FileRequest *req = (viola$io$FileRequest *)viola$calloc(1, sizeof(viola$io$FileRequest));
    req->base.type = VIOLA_FILE_REQUEST_READLINES;
    req->file = _this;
    req->resultStringArray = result;
    submitOrRun(req, listener);
    if (req->closedError) {
        raiseClosedFileError(listener);
    } else if (req->errorVerb != NULL) {
        /* 读失败：结果槽里是已读到的行（含失败那次的部分行），异常在此上报 */
        raiseStreamError(listener, req->errorFunction, req->errorVerb, req->errorFd,
                         req->errorNumber);
    } else if (req->encodingError[0] != '\0') {
        /* 某一行无法按编码解码：结果槽里是它之前的行，按ValueError上报 */
        raiseFileError(listener, VIOLA$EXC_UNICODE_DECODE_ERROR, req->encodingError);
    }
    free(req);
}

/* writelines(file, lines) -> () */
void viola$io$file$writelines$_0(viola$io$file *_this, viola$lang$string$$array *lines,
                                 viola$threads$Listener *listener) {
    if (_this == NULL) {
        reportNullFileOperation(listener, "writelines");
        return;
    }
    if (_this->fp == NULL) {
        raiseClosedFileError(listener);
        return;
    }
    if (!_this->writable) {
        /* 只读句柄上写：与write同一口径（io.UnsupportedOperation） */
        raiseDirectionError(listener, _this, 0);
        return;
    }
    /* 分配走OOM助手：请求对象需要零初始化，故用viola$calloc */
    viola$io$FileRequest *req = (viola$io$FileRequest *)viola$calloc(1, sizeof(viola$io$FileRequest));
    req->base.type = VIOLA_FILE_REQUEST_WRITELINES;
    req->file = _this;
    req->lines = lines;
    submitOrRun(req, listener);
    if (req->closedError) {
        raiseClosedFileError(listener);
    } else if (req->errorVerb != NULL) {
        /* 第一条写失败即停：异常在此上报（文本与write同形） */
        raiseStreamError(listener, req->errorFunction, req->errorVerb, req->errorFd,
                         req->errorNumber);
    } else if (req->encodingError[0] != '\0') {
        /* 某一条无法按编码编码：该条及之后的条目没有写出，按ValueError上报 */
        raiseFileError(listener, VIOLA$EXC_UNICODE_ENCODE_ERROR, req->encodingError);
    }
    free(req);
}

/* file.__del__() -> () */
void viola$io$file$__del__$_0(viola$io$file *_this, viola$threads$Listener *listener) {
    if (_this == NULL) {
        return;
    }
    if (_this->$refCount == 0) {
        if (_this->$parent) {
            viola$lang$uint32 *parentRefCount = (viola$lang$uint32 *)_this->$parent;
            (*parentRefCount)--;
        } else {
            if (_this->fp != NULL) {
                /* 分配走OOM助手：请求对象需要零初始化（含done），
                   故用viola$calloc（见.ai_changes/0.1/207五.2） */
                viola$io$FileRequest *req =
                    (viola$io$FileRequest *)viola$calloc(1, sizeof(viola$io$FileRequest));
                req->base.type = VIOLA_FILE_REQUEST_CLOSE;
                req->file = _this;
                submitOrRun(req, listener);
                if (req->errorVerb != NULL) {
                    /* 关闭失败上报为可捕获异常（见.ai_changes/0.1/212二.17）：原先
                       fclose的返回值被丢弃，数据可能没落盘而用户无从得知。
                       本函数是析构函数：生成的代码在调用点之后按语句边界取
                       listener->exception，故异常沿所在的块/语句继续传播，
                       未被捕获时由顶层机制报告并非零退出（见p212io_uncaught）。 */
                    raiseStreamError(listener, req->errorFunction, req->errorVerb,
                                     req->errorFd, req->errorNumber);
                }
                free(req);
            }
            free(_this);
        }
    }
}
