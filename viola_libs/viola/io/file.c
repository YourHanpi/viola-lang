/* -*- coding: utf-8 -*-
 * Viola文件串行读写系统实现。
 *
 * 命名空间：viola.io（C标识符前缀 viola$io$）。
 * 模型：子线程发起请求（经全局资源管理器入队），主线程在waitListener的
 * 空闲期间执行请求并返回相关数据。主线程自身的文件操作直接执行。
 */
#include "../lang/global_resource_manager.h"
#include "../lang/string.h"
#include "../threads.h"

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
   都不同，这里统一成一个名字（见开发疑问记录207五.3）。VIOLA_O_BINARY只为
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
   同一布局（含偏移16的$$vtable，见开发疑问记录216）的定义；此处同步补上该字段，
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
    VIOLA_FILE_REQUEST_WRITE_BYTES
};

/* 打开模式的解析结果（见开发疑问记录207五.3）：恰好一个主模式字符
   （r/w/a/x）加可选的'+'与'b'/'t'。字符顺序不限（"r+b"与"rb+"等价、"br"
   合法），但每个字符至多出现一次、且必须有一个主模式字符——与CPython的
   open()同一口径。本语言的I/O一律按二进制口径（见开发疑问记录206一），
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
       见开发疑问记录214二.7）。为NULL表示发起方（read/readBytes）不要这个数；
       读取失败时它给出"已读到的部分"的字节数，与交付的部分数据一致（见二.9）。 */
    viola$lang$int64 *resultByteCount;
    /* 读请求专用：要读取的**字节**数（read/readBytes的length参数，见开发疑问
       记录213二.4）。负值表示读到EOF（默认值-1）；0表示"读0字节"（立刻给空结果、
       不碰流）。handleRead/handleReadBytes可能由主线程兑现，故随请求一起带到
       处理器里。 */
    viola$lang$int64 readLength;
    /* open请求专用：解析后的模式与失败时的errno（见开发疑问记录207五.3）。
       handleOpen可能在主线程上执行，而errno是线程局部的，故必须在那里取走、
       由发起方据此构造异常文本。 */
    viola$io$OpenMode openMode;
    int openErrno;
    /* 写/冲缓冲/关闭失败的上报信息（见开发疑问记录212二.17）：与openErrno同一
       理由必须在处理器里当场取走（errno是线程局部的；描述符在fclose之后失效，
       更不能留到发起方再取）。errorVerb为NULL表示成功；非NULL时三个字段分别是
       异常文本的"动作短语"（如"cannot flush file descriptor"）与函数名前缀
       （"write"/"close"）、失败时的描述符，都是静态字面量/纯数值，不需要释放。 */
    const char *errorVerb;
    const char *errorFunction;
    int errorFd;
    int errorNumber;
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
       listener->currentThreadId（见开发疑问记录113） */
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

/* 把fopen的模式串改写为二进制模式（见开发疑问记录206一）。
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
       见开发疑问记录207五.2） */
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

/* 独占创建（模式"x"/"x+"，见开发疑问记录207五.3）：C11的fopen模式串里可以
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
   同一做法（见开发疑问记录217五）：Windows上路径必须走**宽字符**接口。原先
   handleOpen用toCharString（UTF-8字节）+ narrow CRT（_open/fopen），路径被按
   本机ANSI码页重新解释——非ASCII路径要么打不开（`Illegal byte sequence`），
   要么**静默创建出名字错乱的文件**（如"中文.txt"落成"涓枃.txt"），且与
   viola.os/viola.os.path（早已走CreateFileW/_wstat64）对同一路径的判断不一致。 */
static wchar_t *toWidePath(const viola$lang$string *s) {
    /* NULL即空串（手册把null列为string的合法值，见开发疑问记录234）：路径的零值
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
       提交的请求由主线程兑现），而errno是线程局部的（见开发疑问记录207五.3） */
    int openErrno = errno;
    free(binaryMode);
    free(path);
    if (fp == NULL) {
        /* 空路径（见开发疑问记录247的D4）：CPython 3.14.7的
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
    /* 'a'/'a+'：读位置也置于文件末尾（见开发疑问记录207五.3）。MSVCRT的
       fopen("a+")把读位置放在文件开头，而C标准与POSIX都要求在末尾，CPython
       也是末尾（实测同机上的CPython在"a+"上read()得空串），故对齐CPython。 */
    if (mode->append) {
        fseek(fp, 0, SEEK_END);
    }
    /* 分配走OOM助手：紧随其后逐个写入字段，无回退（见开发疑问记录207五.2） */
    viola$io$file *f = (viola$io$file *)viola$malloc(sizeof(viola$io$file));
    f->$refCount = 1;
    f->$parent = NULL;
    f->$$vtable = NULL;
    f->fp = fp;
    f->isPopen = 0;
    /* 访问方向与主模式字符记在句柄上：只写句柄上read、只读句柄上write要上报
       可捕获异常（CPython的io.UnsupportedOperation口径，见开发疑问记录207五.3） */
    f->readable = mode->readable;
    f->writable = mode->writable;
    f->modeChar = (viola$lang$int32)(unsigned char)mode->primary;
    *req->resultFile = f;
    req->done = 1;
}

/* 流的底层描述符编号（异常文本里用它标识文件对象——file结构体没有路径字段，
   见开发疑问记录212二.17）。流已关闭时为-1，文本里按-1给出。 */
static int streamDescriptor(FILE *fp) {
#ifdef _WIN32
    return _fileno(fp);
#else
    return fileno(fp);
#endif
}

/* 记下一次流操作失败（见开发疑问记录212二.17）。errorFunction是异常文本的函数名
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
            /* fclose失败也要上报可捕获异常（见开发疑问记录212二.17）：返回EOF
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
   （见开发疑问记录204五）。 */
/* 流位置/大小的64位口径（见开发疑问记录253五·P1）：Windows的C long是32位，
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

/* 读请求的长度上限："全读"（读到EOF）用这个值表示（length为负时取它）。
   长度参数本身按**字节**计（与readBytes、write同一口径，见io.vla的说明）。 */
#define VIOLA_IO_READ_UNLIMITED ((viola$lang$uint64)-1)

/* 把length参数（可为负=全读）折算成读取上限。 */
static viola$lang$uint64 readLimitOf(viola$lang$int64 length) {
    return length < 0 ? VIOLA_IO_READ_UNLIMITED : (viola$lang$uint64)length;
}

/* 记下本次读真正读走的字节数（readWithCount的count返回槽，见开发疑问记录214二.7）。
   读处理器（handleRead/handleReadBytes）的每条出口路径都要经过它：成功给实际读到的
   字节数、失败给"已读到的部分"的字节数、确定空结果（length==0或句柄已关闭）给0。
   read/readBytes经readWithCount/本机构造请求时该槽位为NULL（它们不要这个数），
   写回被跳过——这样三者共用一份读取逻辑，行为不会各自漂移。 */
static void recordReadByteCount(viola$io$FileRequest *req, viola$lang$uint64 count) {
    if (req->resultByteCount != NULL) {
        *req->resultByteCount = (viola$lang$int64)count;
    }
}

/* 读取失败（ferror置位，如底层描述符已被关闭）的记录（见开发疑问记录213二.4）：
   与write/close同一套机制（recordStreamError），errno必须在这里取走——本处理器
   可能在主线程上执行，而errno是线程局部的。清掉粘性的错误标志，使下一次失败带
   **本次**的errno（与writeStreamBytes同一理由）。
   调用方随后把**已读到的部分**交给调用方（见开发疑问记录214二.9）：失败发生在
   读到一半时（典型形状：流的缓冲区里还有数据、底层描述符已经失效——此时fread把
   缓冲区的字节交付出来、同时置ferror），这部分数据能保住，不会当成"什么都没读到"。
   交付的落点是**返回槽位**：语句`box.s = read(h);`这类形状里，异常在写目标之前
   上报，`box.s`因而保留旧值、并不会收到这份部分数据（见开发疑问记录245二.7的
   答复"可以收紧"与49.txt五·36——要拿到部分数据，先把调用结果落到局部量）。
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
static char *readUnseekableStream(FILE *fp, viola$lang$uint64 limit, size_t *length) {
    size_t capacity = 4096;
    size_t used = 0;
    /* 此处刻意不用viola$malloc/viola$realloc，因为失败有回退（返回已读到的
       部分或NULL，调用方按"读到的字节数"构造结果，见开发疑问记录207五.2） */
    char *buffer = (char *)malloc(capacity + 1);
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
           （与writeStreamBytes同一写法，见开发疑问记录212二.17） */
        errno = 0;
        got = fread(buffer + used, 1, chunk, fp);
        if (got == 0) {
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

/* 读操作前的准备：把上一次读取留下的标志清掉（见开发疑问记录213二.4）。
   fread返回0既可能是EOF（只置feof）也可能是真失败（置ferror并给出errno），
   两者原先不可区分；按ferror判定使"EOF的空读是合法语义、不报错"与"底层描述符
   已被关闭（EBADF）必须抛"同时成立。清标志还让"上一次读到EOF之后再关掉底层fd"
   这种情形能被探测到：feof已置位的流可能不再触碰描述符（实测MSVCRT的fread在EOF
   态直接返回0），清掉标志后本次fread才会真的去读。 */
static void prepareStreamForRead(FILE *fp) {
    clearerr(fp);
}

/* ================= 字符串读写的UTF-8转换（surrogateescape口径） =================
   见开发疑问记录226二.10(f)：读→写对任意字节序列**逐字节保真**（CPython
   open(..., encoding="utf-8", errors="surrogateescape")的口径）。
   - 读：字节流按**严格UTF-8**（RFC 3629）解码；每一个非法字节——包括过长
     编码、代理码点、U+10FFFF以上、非法的后续字节与被截断的序列——**单独**
     映射为孤立代理U+DC00+字节值（即U+DC80..U+DCFF）。
   - 写：孤立代理U+DC80..U+DCFF映射回**单字节**；代理对合成4字节；其余码点
     （含U+DC00..U+DC7F等其它孤立代理）按UTF-8/WTF-8编码。
   改前读侧用lang/string.c的fromCharStringN（宽松解码：非法字节按"码元=字节值"
   收入）、写侧用toCharString，于是 e4 b8 ad ff 41 读回后那个0xFF成了U+00FF、
   再写出变成 e4 b8 ad c3 bf 41（往返被改写）。转换放在本模块内而不改
   lang/string.c（语言核心，主会话独占）：文件读写是唯一需要surrogateescape的
   场合，字符串字面量与print/控制台仍按各自原有口径。 */

/* 单个UTF-8序列的严格解码（RFC 3629）：合法返回序列字节数，非法返回0。
   拒绝0x80..0xC1的前导字节、过长编码、0xD800..0xDFFF代理码点、U+10FFFF以上
   与不完整序列——判据与CPython的严格UTF-8解码器一致（逐字节的受限范围检查
   等价于这里对最小值的检查：C2起/过长由 min 筛掉，ED A0..由代理区间筛掉，
   F4 90..由上限筛掉）。 */
static int strictUtf8Sequence(const unsigned char *s, size_t available,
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

/* 由UTF-16单元构造新字符串（不带结尾NUL），新对象引用计数为1。写法与
   os/path.c的newStringFromUnits相同：lang/string.c没有从uint16缓冲区公开构造
   的入口，而surrogateescape的解码结果无法用fromCharStringN得到（它会对
   U+DCFF这类孤立代理再走一遍宽松解码——事实上得到的结果恰好相同，但依赖
   它的"非法字节=字节值"口径就等于没实现surrogateescape）。 */
static viola$lang$string *newStringFromUnits(const viola$lang$uint16 *data,
                                             viola$lang$uint64 length) {
    /* 分配走OOM助手：紧随其后逐个写入字段与内容，无回退（见开发疑问记录207五.2） */
    viola$lang$string *s = (viola$lang$string *)viola$malloc(sizeof(viola$lang$string));
    s->$refCount = 1;
    s->$parent = NULL;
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

/* 读入的UTF-8字节按surrogateescape口径解码（见本节开头说明）：
   合法序列照常解码（U+10000以上合成代理对），每个非法字节单独映射为孤立
   代理U+DC00+字节值。例如 e4 b8 ad ff 41 解码为 U+4E2D U+DCFF U+0041，
   写出时U+DCFF回到字节0xFF——往返对任意字节序列逐字节还原。 */
/* 按read()的surrogateescape口径把字节解码为字符串：合法UTF-8照常解码，
   每个非法字节映射为孤立代理U+DC00+字节值（见开发疑问记录226二.10(f)）。
   非static：io/input()也要用同一口径（见开发疑问记录247的D8，print.c里有
   前置声明），避免两处解码漂移。 */
viola$lang$string *viola$io$surrogateescapeDecode(const char *bytes, size_t length) {
    const unsigned char *s = (const unsigned char *)bytes;
    size_t units = 0;
    size_t pos = 0;
    size_t i = 0;
    viola$lang$uint16 *buf;
    viola$lang$string *result;
    /* 第一遍数UTF-16单元数（非法字节一个单元；合法序列按码点，U+10000以上2个） */
    while (pos < length) {
        viola$lang$uint32 cp = 0;
        int n = strictUtf8Sequence(s + pos, length - pos, &cp);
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
        int n = strictUtf8Sequence(s + pos, length - pos, &cp);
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
    result = newStringFromUnits(buf, (viola$lang$uint64)units);
    /* newStringFromUnits已复制内容；length==0时buf为NULL，free(NULL)是合法的 */
    free(buf);
    return result;
}

/* 单个码点的UTF-8编码（surrogateescape口径）。返回字节数；out不为NULL时写入，
   否则只算长度。唯一偏离UTF-8标准的分支是U+DC80..U+DCFF（写回解码时被
   escape掉的那个字节）；CPython的surrogateescape编码器只接受这一段，U+DC00..
   U+DC7F在CPython里会报UnicodeEncodeError，本库按WTF-8的3字节形式编码，
   与本轮之前的行为一致（这类码元只能由程序显式构造，不会从文件读出）。 */
static size_t encodeCodePointSurrogateescape(viola$lang$uint32 cp, char *out) {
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

/* 把字符串按UTF-8写出（surrogateescape口径，见本节开头说明）：代理对合成
   4字节，孤立代理U+DC80..U+DCFF回到单字节，其余码点（含U+DC00..U+DC7F与
   孤立高位代理）编码同toCharString。*outLength给出字节数，返回的缓冲区由
   调用方free。不能用strlen判断长度：字符串可以含U+0000（见开发疑问记录205），
   故先算长度、再按长度写出。 */
static char *utf8EncodeSurrogateescape(const viola$lang$string *content,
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
        bytes += encodeCodePointSurrogateescape(cp, NULL);
    }
    /* 分配走OOM助手（见开发疑问记录207五.2）：随后逐字节写入，无回退 */
    out = (char *)viola$malloc(bytes + 1);
    for (i = 0; i < content->length; i++) {
        viola$lang$uint32 cp = content->data[i];
        if (cp >= 0xD800u && cp <= 0xDBFFu && i + 1 < content->length &&
            content->data[i + 1] >= 0xDC00u && content->data[i + 1] <= 0xDFFFu) {
            cp = 0x10000u + ((cp - 0xD800u) << 10) + (content->data[i + 1] - 0xDC00u);
            i++;
        }
        pos += encodeCodePointSurrogateescape(cp, out + pos);
    }
    out[pos] = '\0';
    *outLength = bytes;
    return out;
}

static void handleRead(viola$lang$global_resource_manager$Request *base) {
    viola$io$FileRequest *req = (viola$io$FileRequest *)base;
    FILE *fp;
    viola$lang$uint64 limit;
    if (req->file == NULL || req->file->fp == NULL) {
        *req->resultString = viola$lang$string$fromCharString("");
        recordReadByteCount(req, 0);
        req->done = 1;
        return;
    }
    fp = (FILE *)req->file->fp;
    /* 读0字节：立刻给空串、**不碰流**（CPython的read(0)口径：实测3.14.7在已关闭的
       描述符上read(0)给b''而不报错，见开发疑问记录213二.4） */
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
        char *buffer = readUnseekableStream(fp, limit, &length);
        int failed = ferror(fp);
        if (failed) {
            /* errno要在free之前取走（见recordReadError）：free可能改写它 */
            recordReadError(req, fp);
        }
        /* 按实际读到的字节数构造：失败时交付的正是"已读到的部分"（见开发疑问
           记录214二.9），成功时是读到的全部。文件内容可以含U+0000，
           fromCharString（strlen）会在第一个0字节处截断（见开发疑问记录205）；
           解码按surrogateescape口径（见本文件"字符串读写的UTF-8转换"一节，
           开发疑问记录226二.10(f)） */
        viola$lang$string *str = viola$io$surrogateescapeDecode(
            buffer != NULL ? buffer : "", buffer != NULL ? length : 0);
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
    /* 快照大小为0时仍要真正尝试一次读（见开发疑问记录247的D3）：fdopen包装
       只写描述符后，read 必须像CPython那样由底层读失败报EBADF（包括空文件）；
       若因want==0而跳过fread，就会静默返回空串。对普通空文件，这一次读返回
       EOF（feof而非ferror），结果仍是空串，不产生错误。 */
    if (want == 0) {
        want = 1;
    }
    /* 分配走OOM助手：紧随其后fread写入，无回退（见开发疑问记录207五.2） */
    char *buffer = (char *)viola$malloc((size_t)want + 1);
    /* fread返回的是实际读入的字节数（打开文件时已带'b'，'\r'不会被折掉；
       文件在读到want之前被截短时readSize仍可能小于want，EOF不是失败），按这个
       长度构造（见开发疑问记录205）。失败时readSize同样是有效的"已读到"字节数
       （如读到一半描述符失效），故两条路径共用后面的构造（见开发疑问记录214二.9）。 */
    errno = 0;
    size_t readSize = fread(buffer, 1, (size_t)want, fp);
    if (ferror(fp)) {
        recordReadError(req, fp);
    }
    buffer[readSize] = '\0';
    /* 解码按surrogateescape口径（见本文件"字符串读写的UTF-8转换"一节，
       开发疑问记录226二.10(f)） */
    viola$lang$string *str = viola$io$surrogateescapeDecode(buffer, readSize);
    free(buffer);
    recordReadByteCount(req, (viola$lang$uint64)readSize);
    *req->resultString = str;
    req->done = 1;
}

static void handleReadBytes(viola$lang$global_resource_manager$Request *base) {
    viola$io$FileRequest *req = (viola$io$FileRequest *)base;
    FILE *fp;
    viola$lang$uint64 limit;
    if (req->file == NULL || req->file->fp == NULL) {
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
        char *buffer = readUnseekableStream(fp, limit, &length);
        if (ferror(fp)) {
            /* errno要在使用缓冲区之前取走（见recordReadError）；缓冲区不在这里
               释放——失败时它承载"已读到的部分"、随结果交给调用方（见开发疑问
               记录214二.9） */
            recordReadError(req, fp);
        }
        req->bytes = (viola$lang$uint8 *)buffer;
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
    /* 快照大小为0时仍要真正尝试一次读（见开发疑问记录247的D3）：fdopen包装
       只写描述符后，read 必须像CPython那样由底层读失败报EBADF（包括空文件）；
       若因want==0而跳过fread，就会静默返回空串。对普通空文件，这一次读返回
       EOF（feof而非ferror），结果仍是空串，不产生错误。 */
    if (want == 0) {
        want = 1;
    }
    /* 分配走OOM助手（want个元素、每个1字节，见开发疑问记录207五.2） */
    viola$lang$uint8 *bytes = (viola$lang$uint8 *)viola$mallocArray((size_t)want, 1);
    errno = 0;
    size_t readSize = fread(bytes, 1, (size_t)want, fp);
    if (ferror(fp)) {
        recordReadError(req, fp);
    }
    /* 失败时readSize同样是有效的"已读到"字节数（见开发疑问记录214二.9）：数组
       按它构造，调用方能拿到部分数据；readSize==0时缓冲区由newByteArray按
       size==0释放。 */
    req->bytes = bytes;
    *req->resultLength = (viola$lang$uint64)readSize;
    recordReadByteCount(req, (viola$lang$uint64)readSize);
    req->done = 1;
}

/* 写入前的准备：更新流（os.fdopen 包装出来的 "r+" 句柄）在读之后写之前，
   C标准要求有一次文件定位调用，否则写可能被静默丢弃（实测本机CRT上
   fread 之后直接 fwrite 会返回0且文件无变化）。这里补一次 fseek(SEEK_CUR)：
   可定位流上位置不变，管道等不可定位流失败时清掉错误标志后照常写。
   读路径里的 fseek/ftell 本身就是定位调用，所以只在写入口补这一句即可
   （见开发疑问记录206四）。 */
static void prepareStreamForWrite(FILE *fp) {
    if (fseek(fp, 0, SEEK_CUR) != 0) {
        clearerr(fp);
    }
}

/* 把一段字节写到流上并在失败时记下原因（见开发疑问记录212二.17）。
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
           失败（数据静默丢失的原路径，见开发疑问记录212二.17） */
        recordStreamError(req, "write", "cannot write to file descriptor",
                          streamDescriptor(fp), errno);
        /* 错误标志是粘性的：不清掉它，下一次写入即使自己没出错也会因为上一次
           留下的标志被报成失败，而那时errno已被清零、文本只能给"unknown error"
           （见开发疑问记录212二.17的验收）。清掉后每次失败都带上本次的errno；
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
    if (req->file != NULL && req->file->fp != NULL && req->content != NULL) {
        /* 编码按surrogateescape口径（见本文件"字符串读写的UTF-8转换"一节，
           开发疑问记录226二.10(f)）：U+DC80..U+DCFF回到单字节，读写往返
           对任意字节序列逐字节保真 */
        size_t length = 0;
        char *text = utf8EncodeSurrogateescape(req->content, &length);
        writeStreamBytes(req, text, length);
        free(text);
    }
    req->done = 1;
}

static void handleWriteBytes(viola$lang$global_resource_manager$Request *base) {
    viola$io$FileRequest *req = (viola$io$FileRequest *)base;
    if (req->file != NULL && req->file->fp != NULL && req->bytes != NULL) {
        writeStreamBytes(req, (const char *)req->bytes, (size_t)req->bytesLength);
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
}

/* ================= 异常上报（见开发疑问记录207五.3） ================= */

/* 按类别构造异常并写入listener->exception：文本由调用方按snprintf给出
   （与lang/string.c的indexErrorSigned等同一条路径：生成的调用点在原生
   调用之后读listener->exception，异常由此进入Viola层的try/catch）。
   listener为NULL时静默返回（正常路径不会发生；调用方随即给出确定结果）。

   227轮起按CPython的分族抛出（见开发疑问记录227二.1）：原先一律抛
   viola.lang.exception.Exception基类，而CPython对这些失败抛ValueError/
   OSError家族，移植代码里的`catch (ValueError)`/`catch (OSError)`因而接不到。
   kind由各调用方按CPython 3.14的实测行为选定——errno式失败走
   viola$lang$exception$kindForErrno（本文件用到的都是标准errno），参数值
   本身不合法走VIOLA$EXC_VALUE_ERROR，句柄方向不支持走
   VIOLA$EXC_UNSUPPORTED_OPERATION。**文本一字未动**。
   构造与上报（含原先手工做的message释放，见开发疑问记录190）走运行库的
   viola$lang$exception$raiseKind。

   上报口径按开发疑问记录215二.3/二.10的答复**统一为"后抛优先 + 上下文链"**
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

/* 模式不支持（CPython的ValueError口径，见开发疑问记录227二.1）：文本给出模式串
   并列出支持的形式。CPython 3.14实测：open(f, "q") -> ValueError("invalid mode: 'q'")，
   故抛具体的viola.lang.exception.ValueError类（catch (Exception)照旧接住）。 */
static void raiseInvalidModeError(viola$threads$Listener *listener,
                                  const viola$lang$string *mode) {
    char message[512];
    /* 报文里的字符串用toDisplayCharString：NULL归一来的空串显示为<NULL>
       （见开发疑问记录235二.6） */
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
   前缀匹配会落空，见37.txt一.41/二.5的答复"统一"）；模式串不再出现在文本里
   （CPython也不带），需要的调用方看自己的实参。
   异常类按errno选（见开发疑问记录227二.1）：kindForErrno把ENOENT映射到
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

/* 访问方向不允许（CPython的io.UnsupportedOperation口径，见开发疑问记录227二.1）：
   只写句柄上read、只读句柄上write在原先的实现里是静默失败（read得空串、
   write什么也不做），现按CPython上报可捕获异常。文本给出主模式字符。
   CPython 3.14实测：open(f, "r").write(...) -> io.UnsupportedOperation
   （"not writable"，属OSError家族；它也继承ValueError，本语言只支持单继承、
   故只挂OSError一侧，见lang/exception.vla的说明）。 */
/* NULL（零值）句柄上的操作：类/接口的空接收者由编译器生成的守卫报
   "null receiver: cannot call 'C.m' on a null C"（末段点名**类名**），本函数
   自246轮起按开发疑问记录246二.5的答复"把file族统一为类名"把末段改为类名
   "file"（改前是泛指的"file handle"），与编译器生成的报文逐字同构——
   "'<类名>.<方法名>' on a null <类名>"（见lang/exception.c的
   viola$lang$exception$nullReceiverError）；两族文本自此只有类名/方法名不同。
   wrapper类则由其原生实现决定口径（见手册"空接收者"一节）。file的5个操作
   原先对NULL句柄**静默成功**：read当"空文件"返回空串、write当作写完、
   readBytes给空数组——用户拿不到任何诊断（CPython对已关闭/无效的文件对象抛
   ValueError）。现按同一族给出可捕获的定向异常（见开发疑问记录244二.5的答复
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

/* 流操作失败（write/flush/close）的异常文本（见开发疑问记录212二.17）：格式与
   os.c的raiseFdError一致（"<函数名> failed: <动作短语> <描述符>: <errno文本>"，
   errno为0时给"unknown error"），故io侧与os.write同场景的文本风格一致。
   file结构体没有路径字段，标识用描述符（见开发疑问记录212二.17）。
   异常类按errno选（见开发疑问记录227二.1），与os.c的同名失败同口径。 */
static void raiseStreamError(viola$threads$Listener *listener, const char *errorFunction,
                             const char *errorVerb, int fd, int errorNumber) {
    char message[256];
    const char *reason = errorNumber != 0 ? strerror(errorNumber) : "unknown error";
    snprintf(message, sizeof(message), "%s failed: %s %d: %s", errorFunction, errorVerb,
             fd, reason);
    raiseFileError(listener, viola$lang$exception$kindForErrno(errorNumber), message);
}

/* 路径是否含内嵌的'\0'（U+0000）：有则系统调用只会看到NUL之前的部分，作用在
   与调用方给出的**不同**路径上（"a\0b"实际打开的是"a"）。与viola.os/os.path的
   本轮口径统一（见开发疑问记录212一.33、16.txt五.33）。 */
static viola$lang$bool openPathHasNul(const viola$lang$string *path) {
    for (viola$lang$uint64 i = 0; path != NULL && i < path->length; i++) {
        if (path->data[i] == (viola$lang$uint16)0) {
            return true;
        }
    }
    return false;
}

/* 含内嵌NUL的路径（CPython 3.14实测：open("a\0b", "r") ->
   ValueError("embedded null character")，见开发疑问记录227二.1的ValueError口径）：
   文本按CPython逐字符对齐（37.txt二.5"统一失败文本"的答复：改前是本库形状
   "open failed: cannot open '<NUL之前那段>' in mode '<模式>': ... (path contains
   a NUL character)"，与同一函数的其它失败文本风格不一）。CPython的这条不带路径
   （路径打印出来只到NUL为止，反而误导），故本库也不再打印。 */
static void raiseNulPathError(viola$threads$Listener *listener) {
    raiseFileError(listener, VIOLA$EXC_VALUE_ERROR, "embedded null character");
}

/* 目标路径是否为**已存在的目录**（226轮，开发疑问记录30.txt二.10）：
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
   异常类按平台选（见开发疑问记录227二.1；与文本里的errno一致）：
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

/* 构造uint8[]数组（readBytes的结果）：size为0时data为NULL（空数组的约定，
   与改动前一致）并释放传入的缓冲区。 */
static viola$lang$uint8$$array *newByteArray(viola$lang$uint8 *data, viola$lang$uint64 size) {
    viola$lang$uint8$$array *arr =
        (viola$lang$uint8$$array *)viola$malloc(sizeof(viola$lang$uint8$$array));
    arr->$refCount = 1;
    arr->$parent = NULL;
    /* 运行期类型信息：(as T)的动态转换据此判别实际类型（见开发疑问记录216） */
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
 * 该静态对象（见开发疑问记录70）。 */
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
   见开发疑问记录213二.4与214二.7）。值类型没有静态对象要保护，直接给出常量。 */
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
    (void)encoding;
    viola$io$OpenMode openMode;
    /* 结果槽位先置NULL：模式不支持或打开失败时它就是确定结果，且生成的代码
       在异常路径上会析构本槽位（viola$io$file$__del__$_0对NULL是空操作，
       见开发疑问记录207五.3） */
    *f = NULL;
    if (!parseOpenMode(mode, &openMode)) {
        /* 模式不支持：CPython的ValueError口径（模式串校验不必进主线程，
           故在此直接上报，不再提交请求） */
        raiseInvalidModeError(listener, mode);
        return;
    }
    if (openPathHasNul(path)) {
        /* 路径含内嵌'\0'：不再"按NUL之前那段"静默打开（那会打开一条与调用方
           给出的不同的路径），改为上报可捕获异常（见开发疑问记录212一.33）。
           检查放在模式校验之后：CPython的open()对"非法模式+含NUL路径"报的是
           非法模式（实测），本库取同一顺序。 */
        raiseNulPathError(listener);
        return;
    }
    if (openPathIsDirectory(path)) {
        /* 目标是目录：CPython在open()时就报错，不经由read()（见
           openPathIsDirectory的说明）。改前POSIX上"r"/"rb"/"r+"会打开成功、
           读到EISDIR才失败，现在打开前即上报（见开发疑问记录30.txt二.10）。 */
        raiseDirectoryOpenError(listener, path, &openMode);
        return;
    }
    /* 分配走OOM助手：请求对象需要零初始化（含done与失败时的errno），
       故用viola$calloc（见开发疑问记录207五.2） */
    viola$io$FileRequest *req = (viola$io$FileRequest *)viola$calloc(1, sizeof(viola$io$FileRequest));
    req->base.type = VIOLA_FILE_REQUEST_OPEN;
    req->path = path;
    req->mode = mode;
    req->resultFile = f;
    req->openMode = openMode;
    submitOrRun(req, listener);
    if (*f == NULL) {
        /* 打开失败（文件不存在、无权限、独占创建时已存在等）：上报路径、模式
           与errno文本，由try/catch捕获（见开发疑问记录207五.3） */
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
    if (!file->readable) {
        /* 只写句柄上读：上报可捕获异常并给出确定的空串（原先静默返回空串，
           CPython的io.UnsupportedOperation口径，见开发疑问记录207五.3） */
        raiseDirectionError(listener, file, 1);
        *result = viola$lang$string$fromCharString("");
        *count = 0;
        return;
    }
    /* 分配走OOM助手：请求对象需要零初始化（含done），故用viola$calloc
       （见开发疑问记录207五.2） */
    viola$io$FileRequest *req = (viola$io$FileRequest *)viola$calloc(1, sizeof(viola$io$FileRequest));
    req->base.type = VIOLA_FILE_REQUEST_READ;
    req->file = file;
    req->readLength = length;
    req->resultString = result;
    /* 字节数返回槽（见开发疑问记录214二.7）：处理器的每条出口路径都会经
       recordReadByteCount写它——成功给实际读到的字节数、失败给"已读到的部分"
       的字节数、确定空结果给0 */
    req->resultByteCount = count;
    submitOrRun(req, listener);
    if (req->errorVerb != NULL) {
        /* 读取失败上报为可捕获异常（见开发疑问记录213二.4）：原先底层描述符
           已被关闭（EBADF）时静默返回空串——EOF的空读是合法语义、两者原先
           不可区分；现按ferror判定，真失败在此上报（文本与os.write同形）。
           结果与count槽已由处理器写好"已读到的部分"（见开发疑问记录214二.9），
           异常在这里抛出，故catch处理程序能保住这部分数据；未捕获时异常会跳过
           其后的语句，不会把不完整数据当成读到的全文。 */
        raiseStreamError(listener, req->errorFunction, req->errorVerb, req->errorFd,
                         req->errorNumber);
    }
    free(req);
}

/* read(file, length) -> string（经readWithCount实现，读到的字节数丢弃）：
   两者共用同一份读取逻辑，避免"read/readWithCount各自漂移"（见io.vla的说明与
   开发疑问记录214二.7）。 */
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
    if (!file->readable) {
        /* 只写句柄上读：同read（见开发疑问记录207五.3），给出确定的空数组 */
        raiseDirectionError(listener, file, 1);
        *result = newByteArray(NULL, 0);
        return;
    }
    viola$lang$uint64 resultLength = 0;
    /* 分配走OOM助手：请求对象需要零初始化（含done），故用viola$calloc
       （见开发疑问记录207五.2） */
    viola$io$FileRequest *req = (viola$io$FileRequest *)viola$calloc(1, sizeof(viola$io$FileRequest));
    req->base.type = VIOLA_FILE_REQUEST_READ_BYTES;
    req->file = file;
    req->readLength = length;
    req->resultLength = &resultLength;
    submitOrRun(req, listener);
    *result = newByteArray(req->bytes, resultLength);
    if (req->errorVerb != NULL) {
        /* 同read（见开发疑问记录213二.4）：异常在此上报；数组里是"已读到的
           部分"（开发疑问记录214二.9），失败时一个字节也没读到才是空数组 */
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
    if (!file->writable) {
        /* 只读句柄上写：上报可捕获异常（原先静默忽略——实测文件内容不变、
           也无任何诊断，CPython的io.UnsupportedOperation口径，
           见开发疑问记录207五.3） */
        raiseDirectionError(listener, file, 0);
        return;
    }
    /* 分配走OOM助手：请求对象需要零初始化（含done），故用viola$calloc
       （见开发疑问记录207五.2） */
    viola$io$FileRequest *req = (viola$io$FileRequest *)viola$calloc(1, sizeof(viola$io$FileRequest));
    req->base.type = VIOLA_FILE_REQUEST_WRITE;
    req->file = file;
    req->content = content;
    submitOrRun(req, listener);
    if (req->errorVerb != NULL) {
        /* 写入/冲缓冲失败上报为可捕获异常（见开发疑问记录212二.17）：原先
           fwrite/fflush的返回值被丢弃，写无读者的管道、底层fd已关闭等场景下
           文件长度为0、数据静默丢失且在语言层不可观测 */
        raiseStreamError(listener, req->errorFunction, req->errorVerb, req->errorFd,
                         req->errorNumber);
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
    if (!file->writable) {
        /* 只读句柄上写：同write（见开发疑问记录207五.3） */
        raiseDirectionError(listener, file, 0);
        return;
    }
    /* 分配走OOM助手：请求对象需要零初始化（含done），故用viola$calloc
       （见开发疑问记录207五.2） */
    viola$io$FileRequest *req = (viola$io$FileRequest *)viola$calloc(1, sizeof(viola$io$FileRequest));
    req->base.type = VIOLA_FILE_REQUEST_WRITE_BYTES;
    req->file = file;
    req->bytes = content != NULL ? content->data : NULL;
    req->bytesLength = content != NULL ? content->size : 0;
    submitOrRun(req, listener);
    if (req->errorVerb != NULL) {
        /* 同write（见开发疑问记录212二.17） */
        raiseStreamError(listener, req->errorFunction, req->errorVerb, req->errorFd,
                         req->errorNumber);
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
                   故用viola$calloc（见开发疑问记录207五.2） */
                viola$io$FileRequest *req =
                    (viola$io$FileRequest *)viola$calloc(1, sizeof(viola$io$FileRequest));
                req->base.type = VIOLA_FILE_REQUEST_CLOSE;
                req->file = _this;
                submitOrRun(req, listener);
                if (req->errorVerb != NULL) {
                    /* 关闭失败上报为可捕获异常（见开发疑问记录212二.17）：原先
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
