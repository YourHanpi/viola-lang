/* -*- coding: utf-8 -*-
 * Viola操作系统接口运行库：绑定Windows和POSIX的相关接口，使用条件编译。
 * 命名空间：viola.os（C标识符前缀 viola$os$）。
 *
 * 模型：涉及文件操作的函数由子线程发送请求（经全局资源管理器入队），
 * 主线程在waitListener的空闲期间执行请求并返回相关数据；主线程自身
 * 的操作直接执行（模型同viola/io/file.c）。
 * 纯计算类函数（getuid/getgid/major/makedev/minor等）直接执行。
 *
 * 失败上报：本模块（除下列例外）的失败都上报可被Viola层try/catch捕获的异常
 * （viola.lang.exception.Exception，口径与CPython的同名函数对齐），不再
 * "静默忽略/返回约定值"。分三步落地：remove/rmdir/rename/mkdir/makedirs/utime/
 * chmod/stat/lstat与write自.ai_changes/0.1/209二.6起（lstat自210五.22起）；
 * close/dup/fstat/ftruncate/getcwd/listdir/open/removedirs/statvfs/unlink/
 * fchdir自.ai_changes/0.1/213二.5起（改前分别是静默忽略、返回-1、全零Stat、
 * 全零StatVFS、空串或空数组）；dup2/lseek/read/pathconf/fpathconf/readlink/
 * ttyname/tcgetpgrp/openpty/pipe与仅POSIX的chown/chroot/fchmod/fchown/
 * fdatasync/lchmod/lchown自.ai_changes/0.1/214二.14起（用户答复"请尽可能统一"，
 * 改前分别是静默给-1/空串/空数组、或丢弃返回值；glibc上仅剩的5条
 * -Wunused-result告警随这批改动一并消失）。
 * 例外（CPython 3.14.7同样不抛，故本库也不抛，见各函数注释）：
 *   · isatty（坏描述符给false）、access（不可访问给false）、closerange
 *     （逐个close、整体不上报）——三者的CPython实现都不看错误码。
 *   · chflags/lchflags在Windows与Linux上是no-op（CPython在这两个平台上
 *     根本没有os.chflags）；tcsetpgrp在Windows上是no-op；Windows上CPython
 *     同样不具备的接口（pathconf/fpathconf/tcgetpgrp/ttyname/openpty/mkfifo/
 *     mknod/chown/chroot/fchown/fdatasync/lchown）在该平台上保持
 *     handleUnsupported/handleNoop（本库在Windows上确实实现了fdatasync，
 *     它的真实失败会上报；statvfs与getuid/getgid/major/minor/makedev本库也
 *     提供，CPython在这些平台上没有这几个名字，见.ai_changes/0.1/215的报告）。
 *     自215轮起readlink在Windows上不再是handleUnsupported（改为handleReadlink，
 *     CPython 3.14.7在该平台上有真实实现，改前静默给空串属静默失败）；
 *     lchmod同轮改为handleChmod、fchmod同轮改为handleFchmod（两者CPython
 *     3.14.7在该平台都真的改只读属性，本库改前是handleNoop＝静默无操作，
 *     见.ai_changes/0.1/215的报告）。
 * result槽位口径：失败路径上仍写与旧口径相同的哨兵值（-1/全零/空串/空数组），
 * 但生成的代码在异常路径上不会读它——这样既保持ABI稳定，也让"抛异常"与
 * "未抛异常"两条路径上槽位的含义都不变。
 *
 * 上报路径：处理器把失败时的errno写进请求结构体的errorNumber（成功保持0；
 * errno是线程局部的，故必须在失败时立即取走），公开入口在submitOrRun返回后
 * 据errorNumber构造异常并写入listener->exception——与viola/io/file.c的
 * viola$io$file$open同一模型（异常构造发生在调用方线程上，异步包装体
 * native_async.c同样在原生调用之后读listener->exception）。
 *
 * 平台移植性（见.ai_changes/0.1/213二.15）：glibc把struct stat的st_atime/st_mtime/
 * st_ctime定义成宏（展开到st_atim.tv_sec等），与Viola侧wrapper类Stat的同名字段
 * 相撞（WSL上gcc 15的报错是"viola$os$Stat has no member named st_atim"，因为宏
 * 把字段名改写掉了）。故在系统头文件之后#undef这三个宏，读struct stat的时间戳
 * 统一走下面的STAT_ATIME_SEC/STAT_MTIME_SEC/STAT_CTIME_SEC（glibc读st_atim/
 * st_mtim/st_ctim，其余平台读同名字段）。另外chflags/lchflags只有BSD/macOS有
 * （glibc没有声明，gcc 14+把隐式声明当error），Linux上按"不支持即no-op"处理
 * ——与Windows上这两个请求注册到handleNoop同一口径（CPython在Linux上没有
 * os.chflags）。改动后本文件在gcc 15 + glibc 2.43（WSL）下零错误零告警
 * （原先lchown/fchown/fchmodat/chown/chroot的-Wunused-result告警随214二.14
 * 的"失败即抛"一并消失：这些调用现在都检查返回值。其余"确实忽略返回值"的
 * 地方（close的批量关闭等）本就不带__wur属性，不再有告警）。
 */

/* 大文件支持（见.ai_changes/0.1/240.txt二.5的答复"应当放宽"）：lseek的偏移/返回位置
   与ftruncate的长度自241轮起都是int64，POSIX侧要保证off_t是64位——32位glibc
   默认off_t为32位（编译期按_LARGEFILE_SOURCE给出lseek/ftruncate的32位版本，
   参数在此被截断）。在**包含任何系统头文件之前**定义，只影响本编译单元；
   Windows忽略这个宏（该平台走_lseeki64/_chsize_s，天然64位）。 */
#if !defined(_WIN32)
#define _FILE_OFFSET_BITS 64
#endif

#include "lang/global_resource_manager.h"
#include "lang/string.h"
#include "threads.h"
/* 编码id常量：fdopen/popen包装出的file固定按UTF-8做文本读写（见各构造点） */
#include "io/encoding.h"

/* viola$io$print$ensureBinaryStdio（把stdin/stdout/stderr切换为二进制模式，
   见.ai_changes/0.1/206一）现由runtime.h正式声明：本文件经lang/string.h间接包含
   runtime.h。os.read/os.write可能作用于继承来的标准描述符（0/1/2），需要与
   print/input用同一套口径，故下面多处调用它。 */

#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <sys/stat.h>

#ifdef _WIN32
#include <windows.h>
#include <io.h>
#include <direct.h>
#include <fcntl.h>
#include <wchar.h>
#include <sys/utime.h>
/* errno：失败上报要在失败时立即取走它（见.ai_changes/0.1/209二.6）。
   原先只有#else分支包含它。 */
#include <errno.h>
#else
#include <unistd.h>
#include <fcntl.h>
#include <dirent.h>
#include <utime.h>
#include <limits.h>
#include <sched.h>
#include <errno.h>
#include <sys/types.h>
#include <sys/time.h>
#include <sys/statvfs.h>
#ifdef __linux__
#include <sys/sysmacros.h>
#include <pty.h>
#endif
#endif

/* glibc把st_atime/st_mtime/st_ctime定义成宏（展开到st_atim.tv_sec等），与viola侧
   wrapper class Stat的同名字段相撞（见.ai_changes/0.1/213二.15）：宏在`s->st_atime`
   与`offsetof(viola$os$Stat, st_atime)`上同样展开，于是"给viola结构体赋值"被展开成
   访问不存在的成员st_atim（WSL实测gcc 15 + glibc 2.43报"viola$os$Stat has no member
   named st_atim"）。此处取消这三个宏；读struct stat的时间戳改走下面的STAT_*_SEC。
   Windows的_stat64上这三个名字是真实成员、不是宏，故#ifdef为假、以下不生效、
   行为不变。 */
#ifdef st_atime
#undef st_atime
#endif
#ifdef st_mtime
#undef st_mtime
#endif
#ifdef st_ctime
#undef st_ctime
#endif

/* 读struct stat的时间戳（秒）。glibc的struct stat只有st_atim/st_mtim/st_ctim
   （st_atime等是宏，上面已取消），故按平台取名字；其余平台（含Windows的_stat64）
   上st_atime/st_mtime/st_ctime是真实成员。 */
#if defined(__GLIBC__)
#define STAT_ATIME_SEC(st) ((viola$lang$uint64)(st).st_atim.tv_sec)
#define STAT_MTIME_SEC(st) ((viola$lang$uint64)(st).st_mtim.tv_sec)
#define STAT_CTIME_SEC(st) ((viola$lang$uint64)(st).st_ctim.tv_sec)
#else
#define STAT_ATIME_SEC(st) ((viola$lang$uint64)(st).st_atime)
#define STAT_MTIME_SEC(st) ((viola$lang$uint64)(st).st_mtime)
#define STAT_CTIME_SEC(st) ((viola$lang$uint64)(st).st_ctime)
#endif

/* ================= wrapper类的结构体布局 ================= */
/* Stat/StatVFS的结构体定义由运行库头文件runtime.h提供（与编译器按os.vla中的
   wrapper class声明生成的布局一致），本TU与生成代码共用同一份定义，
   不再各自声明（见.ai_changes/0.1/113）。 */

/* ================= 全局变量（os.vla中的声明） ================= */

viola$lang$int32 viola$os$STDERR_FILENO = 2;
viola$lang$int32 viola$os$STDIN_FILENO = 0;
viola$lang$int32 viola$os$STDOUT_FILENO = 1;

/* open的flags常量：统一采用POSIX取值（Windows上由viola$os$open转换） */
viola$lang$uint32 viola$os$O_RDONLY = 0x0;
viola$lang$uint32 viola$os$O_WRONLY = 0x1;
viola$lang$uint32 viola$os$O_RDWR = 0x2;
viola$lang$uint32 viola$os$O_CREAT = 0x40;
viola$lang$uint32 viola$os$O_EXCL = 0x80;
viola$lang$uint32 viola$os$O_TRUNC = 0x200;
viola$lang$uint32 viola$os$O_APPEND = 0x400;
viola$lang$uint32 viola$os$O_BINARY = 0x0; /* POSIX上无二进制模式 */
/* 0.1补充的flags常量（POSIX取值；Windows上不具备对应语义者在
   viola$os$open中原样忽略，仅O_CLOEXEC转换为_O_NOINHERIT） */
viola$lang$uint32 viola$os$O_ACCMODE = 0x3;
viola$lang$uint32 viola$os$O_ASYNC = 0x2000;
viola$lang$uint32 viola$os$O_CLOEXEC = 0x80000;
viola$lang$uint32 viola$os$O_DIRECT = 0x4000;
viola$lang$uint32 viola$os$O_DIRECTORY = 0x10000;
viola$lang$uint32 viola$os$O_DSYNC = 0x1000;
viola$lang$uint32 viola$os$O_NOATIME = 0x40000;
viola$lang$uint32 viola$os$O_NOCTTY = 0x100;
viola$lang$uint32 viola$os$O_NOFOLLOW = 0x20000;
viola$lang$uint32 viola$os$O_NONBLOCK = 0x800;
viola$lang$uint32 viola$os$O_NDELAY = 0x800;
viola$lang$uint32 viola$os$O_PATH = 0x200000;
viola$lang$uint32 viola$os$O_RSYNC = 0x101000;
viola$lang$uint32 viola$os$O_SYNC = 0x101000;

/* 默认参数全局变量（编译器生成的默认参数引用指向这里） */
viola$lang$bool viola$os$rmtree$$default$ignore_errors = 0;
viola$lang$bool viola$os$symlink$$default$target_is_directory = 0;
viola$lang$uint32 viola$os$makedirs$$default$mode = 0777;
viola$lang$uint32 viola$os$mkdir$$default$mode = 0777;
viola$lang$uint32 viola$os$mkfifo$$default$mode = 0666;
viola$lang$uint32 viola$os$mknod$$default$mode = 0666;
viola$lang$uint32 viola$os$mknod$$default$dev = 0;
viola$lang$uint32 viola$os$open$$default$mode = 0666;

/* fdopen的mode默认值"r"（见.ai_changes/0.1/52二.7）：字符串对象按io/file.c的
   open默认参数同一写法给出——引用计数为1使清理代码不会释放该静态对象，
   数据指向静态数组（$dataStatic置0与io/file.c一致，永不归零故不会free）。 */
static viola$lang$string _viola_os_default_fdopen_mode = {
    1, NULL, (viola$lang$ptr)&viola$lang$type$string$$tag, 1,
    (viola$lang$uint16 *)&(viola$lang$uint16[]){ 'r' }, 0
};
viola$lang$string *viola$os$fdopen$$default$mode = &_viola_os_default_fdopen_mode;

/* ================= 基本工具 ================= */

static viola$lang$string *newStringFromBytes(const unsigned char *bytes, size_t length) {
    /* 分配走OOM助手：紧随其后逐个写入字段，无回退（见.ai_changes/0.1/207五.2） */
    viola$lang$string *s = (viola$lang$string *)viola$malloc(sizeof(viola$lang$string));
    s->$refCount = 1;
    s->$parent = NULL;
    /* 运行期类型信息：(as T)的动态转换据此判别实际类型（见.ai_changes/0.1/216） */
    s->$$vtable = (viola$lang$ptr)&viola$lang$type$string$$tag;
    s->$dataStatic = 0;
    s->length = (viola$lang$uint64)length;
    if (length > 0) {
        /* length个码元、每个2字节（见.ai_changes/0.1/207五.2） */
        s->data = (viola$lang$uint16 *)viola$mallocArray(length, sizeof(viola$lang$uint16));
        for (size_t i = 0; i < length; i++) {
            s->data[i] = (viola$lang$uint16)bytes[i];
        }
    } else {
        s->data = NULL;
    }
    return s;
}

/* ================= 描述符的字节口径 ================= */

/* 把字节缓冲区写入描述符，返回实际写入的字节数（失败返回-1）。
   两个平台用同一份逻辑，仅底层函数名与计数类型不同。 */
static long writeRawBytes(int fd, const char *bytes, size_t length) {
#ifdef _WIN32
    return (long)_write(fd, bytes, (unsigned int)length);
#else
    return (long)write(fd, bytes, length);
#endif
}

/* 描述符当前是否仍然有效（见.ai_changes/0.1/247的D7）。空串写不经过write(2)/
   _write（该调用在长度为0时不校验描述符），但CPython的os.write在**描述符无效**
   时对空串也抛OSError(EBADF)，而在有效但只读的描述符上零长度写返回0——
   故空写路径要单独判一次描述符有效性。 */
static int fdIsOpen(int fd) {
#ifdef _WIN32
    return _get_osfhandle(fd) != -1;
#else
    return fcntl(fd, F_GETFL) != -1;
#endif
}

/* 按字节口径把字符串写入描述符，返回实际写入的字节数（见.ai_changes/0.1/206二）。
   每个码元取低8位作为一个字节，长度取字符串的length字段：
     - 不能像原先那样先用toCharString按UTF-8编码、再用strlen计长——非ASCII码元
       会被编码成多个字节（"中文"由2个码元变成6字节），且strlen在第一个U+0000
       处截断，于是os.write(fd, os.read(fd, n))与原数据既不等长也不等值；
     - os.read把每个读到的字节映射为一个码元（newStringFromBytes），两者互为
       逆运算，任意字节序列（含非ASCII、U+0000、"\r\n"）都能原样往返。
   按块写入：描述符上的写入可能少于请求的字节数（部分写入后不再继续，与POSIX的
   write语义一致：调用方需要用返回值自行推进偏移）。
   失败上报（见.ai_changes/0.1/209二.6）：一个字节都没写出去就失败时把errno写进
   *errorNumber（成功写0字节——即空串——不写，故"成功写0字节"与"失败"可区分）。
   例外（.ai_changes/0.1/247的D7）：空串写在**无效描述符**上也要按EBADF上报
   （CPython口径）；有效但只读的描述符仍返回0。 */
static viola$lang$uint32 writeStringAsBytes(int fd, const viola$lang$string *data,
                                            int *errorNumber) {
    if (data == NULL || data->data == NULL) {
        /* 空串（length为0时data为NULL）：0字节、成功——不置errorNumber，
           故与"写失败"可区分（见.ai_changes/0.1/209二.6）；但描述符无效时除外
           （见上一条注释与.ai_changes/0.1/247的D7）。 */
        if (!fdIsOpen(fd)) {
            *errorNumber = EBADF;
        }
        return 0;
    }
    char chunk[4096];
    viola$lang$uint64 length = data->length;
    viola$lang$uint64 offset = 0;
    while (offset < length) {
        size_t count = 0;
        while (count < sizeof(chunk) && offset + count < length) {
            chunk[count] = (char)(data->data[offset + count] & 0xFFu);
            count++;
        }
        long written = writeRawBytes(fd, chunk, count);
        if (written <= 0) {
            /* 一个字节都没写出去时失败：取走errno供调用方上报可捕获异常；
               errno是线程局部的（本函数可能在主线程上执行子线程提交的请求，
               也可能在主线程自身的请求上执行），故必须在失败时立即取走。
               已写出部分字节后再失败仍按POSIX的短写口径返回已写字节数
               （CPython的os.write同样是"返回实际写入的字节数"）。 */
            if (offset == 0 && written < 0) {
                *errorNumber = errno;
            }
            break;
        }
        offset += (viola$lang$uint64)written;
        if ((size_t)written < count) {
            break;
        }
    }
    return (viola$lang$uint32)offset;
}

static viola$os$Stat *newStat(void) {
    /* 分配走OOM助手：需要零初始化，故用viola$calloc（见.ai_changes/0.1/207五.2） */
    viola$os$Stat *s = (viola$os$Stat *)viola$calloc(1, sizeof(viola$os$Stat));
    s->$$vtable = NULL;
    s->$refCount = 1;
    s->$parent = NULL;
    return s;
}

#ifdef _WIN32
/* 补上Python口径的st_dev/st_ino/st_nlink（见.ai_changes/0.1/205）：
   Windows的_wstat64把st_ino恒置0（st_dev是盘序号而非卷序列号）、普通文件的
   st_nlink恒为1；Python的stat_result取卷序列号+文件索引+硬链接数，
   manual_zh.md"文件状态"一节的Stat字段声明为"与Python的stat_result一致"。
   目录的st_nlink保持_wstat64给的值（Python对目录也给0）。 */
static void fillStatIdentity(HANDLE h, viola$os$Stat *s) {
    BY_HANDLE_FILE_INFORMATION info;
    if (!GetFileInformationByHandle(h, &info)) {
        return;
    }
    s->st_ino = ((viola$lang$uint64)info.nFileIndexHigh << 32) |
                (viola$lang$uint64)info.nFileIndexLow;
    s->st_dev = (viola$lang$uint64)info.dwVolumeSerialNumber;
    /* st_dev取FILE_ID_INFO的64位卷序列号、st_ino取其FileId的低64位：CPython
       3.12起（本机3.14.7实测：C:\Windows → dev=4245882592641379671、
       ino=45880421203857026）就是这两个值，两个值在FILE_ID_INFO里一次给全，
       故优先用它；旧口径（32位卷序列号）只作为取不到FileIdInfo时的回退
       （见.ai_changes/0.1/205、216）。 */
    FILE_ID_INFO fid;
    if (GetFileInformationByHandleEx(h, FileIdInfo, &fid, sizeof(fid))) {
        s->st_dev = (viola$lang$uint64)fid.VolumeSerialNumber;
        unsigned long long index = 0;
        /* 取地址：MSVC把FileId声明成BYTE[16]、MinGW声明成FILE_ID_128结构体，
           两种声明下&fid.FileId都是这16字节的首地址 */
        memcpy(&index, &fid.FileId, sizeof(index));
        s->st_ino = (viola$lang$uint64)index;
    }
    if ((s->st_mode & (viola$lang$uint32)_S_IFDIR) == 0) {
        s->st_nlink = (viola$lang$uint64)info.nNumberOfLinks;
    }
}

/* 符号链接的文件类型位。MinGW的sys/stat.h没有_S_IFLNK（Windows的CRT没有链接
   概念），故按POSIX/CPython的S_IFLNK值自带一个（0o120000）。 */
#define VIOLA_OS_S_IFLNK 0120000

/* 设备类文件类型位（见statFromHandle的"设备名/命名空间路径"一段，.ai_changes/0.1/
   224二.7）：值同CPython的stat.S_IFCHR/S_IFBLK/S_IFIFO（也就是MinGW的
   _S_IFCHR/_S_IFIFO；_S_IFBLK在sys/stat.h里没有，与_S_IFLNK同一形状自带）。 */
#define VIOLA_OS_S_IFCHR 020000
#define VIOLA_OS_S_IFBLK 060000
#define VIOLA_OS_S_IFIFO 0010000
#endif

static viola$os$StatVFS *newStatVFS(void) {
    /* 分配走OOM助手：需要零初始化，故用viola$calloc（见.ai_changes/0.1/207五.2） */
    viola$os$StatVFS *s = (viola$os$StatVFS *)viola$calloc(1, sizeof(viola$os$StatVFS));
    s->$$vtable = NULL;
    s->$refCount = 1;
    s->$parent = NULL;
    return s;
}

/* 空字符串数组：listdir的"正常否定"结果（路径不存在、空路径），也是入口级NUL
   检查提前返回时要写回结果槽的哨兵值（见.ai_changes/0.1/212二.8：生成的异步包装体
   无条件把结果槽拷给返回值，故任何提前返回都必须先把槽位写好）。 */
static viola$lang$string$$array *newEmptyStringArray(void) {
    /* 分配走OOM助手：紧随其后逐个写入字段，无回退（见.ai_changes/0.1/207五.2） */
    viola$lang$string$$array *arr = (viola$lang$string$$array *)viola$malloc(
        sizeof(viola$lang$string$$array));
    arr->$refCount = 1;
    arr->$parent = NULL;
    arr->$$vtable = (viola$lang$ptr)&viola$lang$string$$array$$tag;
    arr->data = NULL;
    arr->size = 0;
    return arr;
}

/* 空uint8数组：scandir的kinds结果槽在入口级NUL检查提前返回时要写回的哨兵值
   （见.ai_changes/0.1/269；同newEmptyStringArray的口径）。 */
static viola$lang$uint8$$array *newEmptyUint8Array(void) {
    /* 分配走OOM助手：紧随其后逐个写入字段，无回退（见.ai_changes/0.1/207五.2） */
    viola$lang$uint8$$array *arr = (viola$lang$uint8$$array *)viola$malloc(
        sizeof(viola$lang$uint8$$array));
    arr->$refCount = 1;
    arr->$parent = NULL;
    arr->$$vtable = (viola$lang$ptr)&viola$lang$uint8$$array$$tag;
    arr->data = NULL;
    arr->size = 0;
    return arr;
}

#ifdef _WIN32
/* Viola字符串（UTF-16）转宽字符串（调用方负责释放） */
static wchar_t *toWide(const viola$lang$string *s) {
    if (s == NULL) {
        return NULL;
    }
    /* 分配走OOM助手：长度+1个宽字符、每个sizeof(wchar_t)字节，无回退
       （见.ai_changes/0.1/207五.2） */
    wchar_t *w = (wchar_t *)viola$mallocArray(s->length + 1, sizeof(wchar_t));
    for (viola$lang$uint64 i = 0; i < s->length; i++) {
        w[i] = (wchar_t)s->data[i];
    }
    w[s->length] = L'\0';
    return w;
}

/* 读取环境变量的宽字符值（不含结尾NUL；调用方free），同时报告存在性。
   *errorNumber写入Win32错误码（0表示成功或"变量不存在"）。
   与_wgetenv相比有两点必要差异（见.ai_changes/0.1/267.txt的环境变量一节）：
     · 能区分"存在但值为空串"（GetEnvironmentVariableW返回0且GetLastError
       保持ERROR_SUCCESS）与"不存在"（ERROR_ENVVAR_NOT_FOUND）；
     · 能看到SetEnvironmentVariableW的修改，尤其是**删除**——CRT的_wgetenv
       会保留被删除变量的旧副本（实测：SetEnvironmentVariableW(name, NULL)
       之后_wgetenv仍返回旧值）。
   变量存在但值为空串时返回NULL且*found为true。 */
static wchar_t *readEnvironmentWide(const wchar_t *name, viola$lang$bool *found,
                                    DWORD *errorNumber) {
    DWORD needed;
    DWORD error;
    *found = false;
    *errorNumber = 0;
    SetLastError(ERROR_SUCCESS);
    needed = GetEnvironmentVariableW(name, NULL, 0);
    error = GetLastError();
    if (needed == 0) {
        if (error == ERROR_SUCCESS) {
            /* 变量存在、值为空串（Windows允许空值，与POSIX的setenv(name,"")同） */
            *found = true;
        } else if (error != ERROR_ENVVAR_NOT_FOUND) {
            *errorNumber = error;
        }
        return NULL;
    }
    for (;;) {
        DWORD length;
        /* 分配走OOM助手：紧随其后GetEnvironmentVariableW逐单元写入，无回退
           （见.ai_changes/0.1/207五.2） */
        wchar_t *buffer = (wchar_t *)viola$mallocArray(needed, sizeof(wchar_t));
        length = GetEnvironmentVariableW(name, buffer, needed);
        if (length == 0) {
            error = GetLastError();
            free(buffer);
            if (error == ERROR_SUCCESS) {
                *found = true;
            } else if (error != ERROR_ENVVAR_NOT_FOUND) {
                *errorNumber = error;
            }
            return NULL;
        }
        if (length < needed) {
            *found = true;
            return buffer;
        }
        /* 值在两次调用之间变长（别的线程改了环境）：length是新的所需长度
           （含结尾NUL），扩容后重试，不能拿未写完的缓冲区当结果。 */
        free(buffer);
        needed = length;
    }
}

/* 由宽字符序列（给定长度，不必以NUL结尾）构造Viola字符串：
   GetEnvironmentStringsW返回的是"名=值\0名=值\0\0"的整块，条目需按长度切分，
   不能直接wcslen。 */
static viola$lang$string *fromWideLength(const wchar_t *w, size_t length) {
    /* 分配走OOM助手：随后逐单元写入，无回退（见.ai_changes/0.1/207五.2） */
    viola$lang$uint16 *units =
        (viola$lang$uint16 *)viola$mallocArray(length, sizeof(viola$lang$uint16));
    size_t i;
    for (i = 0; i < length; i++) {
        units[i] = (viola$lang$uint16)w[i];
    }
    /* 分配走OOM助手：紧随其后逐个写入字段与内容，无回退（见.ai_changes/0.1/207五.2） */
    viola$lang$string *s = (viola$lang$string *)viola$malloc(sizeof(viola$lang$string));
    s->$refCount = 1;
    s->$parent = NULL;
    s->$$vtable = (viola$lang$ptr)&viola$lang$type$string$$tag;
    s->length = (viola$lang$uint64)length;
    s->$dataStatic = 0;
    if (length > 0) {
        s->data = (viola$lang$uint16 *)viola$mallocArray(length, sizeof(viola$lang$uint16));
        memcpy(s->data, units, sizeof(viola$lang$uint16) * length);
    } else {
        s->data = NULL;
    }
    free(units);
    return s;
}
#endif

static void yieldCPU(void) {
#ifdef _WIN32
    Sleep(0);
#else
    sched_yield();
#endif
}

/* ================= 请求机制 ================= */

/* 请求类型编码：与viola/io/file.c（1~6）和viola/os/path.c（201起）的
   请求类型不重叠（请求向量表按类型索引，重叠会互相覆盖处理器） */
enum {
    VIOLA_OS_REQUEST_ACCESS = 101,
    VIOLA_OS_REQUEST_CHDIR,
    VIOLA_OS_REQUEST_CHFLAGS,
    VIOLA_OS_REQUEST_CHMOD,
    VIOLA_OS_REQUEST_CHOWN,
    VIOLA_OS_REQUEST_CHROOT,
    VIOLA_OS_REQUEST_CLOSE,
    VIOLA_OS_REQUEST_CLOSERANGE,
    VIOLA_OS_REQUEST_DUP,
    VIOLA_OS_REQUEST_DUP2,
    VIOLA_OS_REQUEST_FCHDIR,
    VIOLA_OS_REQUEST_FCHMOD,
    VIOLA_OS_REQUEST_FCHOWN,
    VIOLA_OS_REQUEST_FDATASYNC,
    VIOLA_OS_REQUEST_FDOPEN,
    VIOLA_OS_REQUEST_FPATHCONF,
    VIOLA_OS_REQUEST_FSTAT,
    VIOLA_OS_REQUEST_FTRUNCATE,
    VIOLA_OS_REQUEST_GETCWD,
    VIOLA_OS_REQUEST_ISATTY,
    VIOLA_OS_REQUEST_LCHFLAGS,
    VIOLA_OS_REQUEST_LCHMOD,
    VIOLA_OS_REQUEST_LCHOWN,
    VIOLA_OS_REQUEST_LINK,
    VIOLA_OS_REQUEST_LISTDIR,
    VIOLA_OS_REQUEST_LSEEK,
    VIOLA_OS_REQUEST_LSTAT,
    VIOLA_OS_REQUEST_MAKEDIRS,
    VIOLA_OS_REQUEST_MKDIR,
    VIOLA_OS_REQUEST_MKFIFO,
    VIOLA_OS_REQUEST_MKNOD,
    VIOLA_OS_REQUEST_OPEN,
    VIOLA_OS_REQUEST_OPENPTY,
    VIOLA_OS_REQUEST_PATHCONF,
    VIOLA_OS_REQUEST_PIPE,
    VIOLA_OS_REQUEST_POPEN,
    VIOLA_OS_REQUEST_READ,
    VIOLA_OS_REQUEST_READLINK,
    VIOLA_OS_REQUEST_REMOVE,
    VIOLA_OS_REQUEST_REMOVEDIRS,
    VIOLA_OS_REQUEST_RENAME,
    VIOLA_OS_REQUEST_RENAMES,
    VIOLA_OS_REQUEST_REPLACE,
    VIOLA_OS_REQUEST_RMDIR,
    VIOLA_OS_REQUEST_RMTREE,
    VIOLA_OS_REQUEST_STAT,
    VIOLA_OS_REQUEST_STATVFS,
    VIOLA_OS_REQUEST_SYMLINK,
    VIOLA_OS_REQUEST_TCGETPGRP,
    VIOLA_OS_REQUEST_TCSETPGRP,
    VIOLA_OS_REQUEST_TRUNCATE,
    VIOLA_OS_REQUEST_TTYNAME,
    VIOLA_OS_REQUEST_UNLINK,
    VIOLA_OS_REQUEST_UTIME,
    VIOLA_OS_REQUEST_WRITE,
    VIOLA_OS_REQUEST_SCANDIR
};

/* rmtree的"顶层是符号链接/junction"错误码（见.ai_changes/0.1/226二.15）：CPython在
   这里抛的是**不带errno**的OSError("Cannot call rmtree on a symbolic link")
   （GH-46010），本库的异常文本要按errno选原因，故用一个不可能是errno的负数当
   哨兵，让入口给出同名的文本。两平台共用（POSIX侧由lstat识别、Windows侧由
   FILE_ATTRIBUTE_REPARSE_POINT识别）。 */
#define VIOLA_OS_ERROR_RMTREE_SYMLINK (-1)

/* 请求结构体（第一个成员是请求类型编码） */
typedef struct viola$os$OsRequest {
    viola$lang$global_resource_manager$Request base;
    viola$lang$string *path;
    viola$lang$string *path2;
    viola$lang$string *data;
    viola$lang$uint32 mode;
    viola$lang$uint32 flags;
    viola$lang$uint32 uid;
    viola$lang$uint32 gid;
    viola$lang$uint32 nbyte;
    /* ftruncate的目标长度（自241轮起为int64，改前是uint32——比CPython窄、
       >4GB的截断无法表达，见.ai_changes/0.1/240.txt二.5）。用有符号与路径版
       truncate的length同口径：CPython的os.ftruncate接受负值并报EINVAL。 */
    viola$lang$int64 size;
    viola$lang$uint32 dev;
    viola$lang$uint32 atime;
    viola$lang$uint32 mtime;
    viola$lang$int32 fd;
    viola$lang$int32 fd2;
    /* fdopen的mode解析结果（见.ai_changes/0.1/52二.7）：入口校验并解析后写入，
       两个平台的处理器据此选择底层包装模式并设置file的读写方向/追加语义。
       primary是r/w/a/x之一（'x'按'w'包装、不截断也不独占——描述符已经打开，
       CPython的os.fdopen同样不检查"已存在"）；plus/append由入口一并给出，
       readable/writable在处理器里由这两个字段还原（不重复解析mode串）。 */
    viola$lang$int32 fdopenPrimary;
    viola$lang$bool fdopenPlus;
    viola$lang$bool fdopenAppend;
    /* lseek的偏移（自241轮起为int64，改前是int32——>2GB的偏移无法表达，
       见.ai_changes/0.1/240.txt二.5）。 */
    viola$lang$int64 offset;
    viola$lang$int32 whence;
    viola$lang$int32 name;
    viola$lang$int32 pgid;
    /* 路径版truncate的目标长度（见.ai_changes/0.1/216）。用int64而不是uint64：
       CPython的os.truncate接受负值（Windows上"打开后什么都不做"、Linux上
       EINVAL），有符号才能把这一形状表达出来。 */
    viola$lang$int64 length;
    /* 是否跟随重解析点（只给Windows的stat/lstat用，见.ai_changes/0.1/216）：
       viola$os$stat置true、viola$os$lstat保持false（newRequest清零），
       POSIX侧两个入口各有自己的处理器、不用这个字段。 */
    viola$lang$bool followLink;
    /* symlink的目标是否为目录（只给Windows用；POSIX的symlink(2)没有这个参数，
       见.ai_changes/0.1/226二.10(a)） */
    viola$lang$bool targetIsDirectory;
    /* rmtree是否忽略失败（两平台都用：失败时跳过该项继续删，并在入口处不上报，
       见.ai_changes/0.1/226二.15） */
    viola$lang$bool ignoreErrors;
    /* 原始的Win32错误码（只给Windows的symlink用，见.ai_changes/0.1/226二.10(a)）：
       errno只能表达"这一类"（1314与5都归EACCES/EINVAL），而CPython在Windows上
       报的是"[WinError 1314] ..."，权限问题的措辞对用户能不能自己修很关键
       （开发者模式/管理员），故把原始码一并带出，由入口补进异常文本。
       非Windows的失败路径上恒为0。 */
    viola$lang$uint32 winError;
    viola$lang$bool *resultBool;
    viola$lang$int32 *resultInt;
    /* lseek的返回位置（int64，见.ai_changes/0.1/240.txt二.5）：CPython的os.lseek返回
       任意精度整数，本库按int64对齐；resultInt（int32）仍给open/dup/pipe等入口
       使用，lseek不再用它（>2GB的位置在int32下会被截断）。 */
    viola$lang$int64 *resultInt64;
    /* 第二个int32结果（pipe的写端fd） */
    viola$lang$int32 *resultInt2;
    viola$lang$uint32 *resultU32;
    viola$lang$string **resultString;
    viola$lang$string$$array **resultStringArray;
    /* scandir的完整路径数组（与resultStringArray同长，见.ai_changes/0.1/269） */
    viola$lang$string$$array **resultStringArray2;
    /* scandir的类型位数组（与resultStringArray同长；1=目录 2=普通文件
       4=符号链接，目录/文件位按"跟随链接"给出，见.ai_changes/0.1/269） */
    viola$lang$uint8$$array **resultUint8Array;
    viola$os$Stat **resultStat;
    viola$os$StatVFS **resultStatVFS;
    viola$io$file **resultFile;
    /* 失败上报（见.ai_changes/0.1/209二.6）：处理器在失败时写入errno，成功保持0；
       公开入口在submitOrRun返回后据此上报可捕获异常。newRequest用viola$calloc
       分配，故此字段初值为0。 */
    int errorNumber;
    volatile uint8_t done;
} viola$os$OsRequest;

/* 子线程提交请求并等待主线程执行（主线程直接执行） */
static void submitOrRun(viola$os$OsRequest *request, viola$threads$Listener *listener) {
    /* 按当前线程判断是否为主线程：执行本任务的线程可能已改写
       listener->currentThreadId（见.ai_changes/0.1/113） */
    if (listener != NULL && viola$threads$isMainThread()) {
        viola$lang$global_resource_manager$handleRequest(&request->base);
        return;
    }
    request->done = 0;
    viola$lang$global_resource_manager$enqueueRequest(&request->base);
    while (!request->done) {
        yieldCPU();
    }
}

/* 分配并初始化一个请求 */
static viola$os$OsRequest *newRequest(viola$lang$global_resource_manager$RequestType type) {
    /* 分配走OOM助手：需要零初始化，故用viola$calloc（见.ai_changes/0.1/207五.2） */
    viola$os$OsRequest *req = (viola$os$OsRequest *)viola$calloc(1, sizeof(viola$os$OsRequest));
    req->base.type = type;
    return req;
}

/* ================= 失败上报（见.ai_changes/0.1/209二.6） ================= */

/* 按类别构造异常并写入listener->exception：文本由调用方给出（UTF-8字节序列，
   fromCharString按UTF-8解码为内部的UTF-16表示，由lang/exception.c的
   viola$lang$exception$raiseKind完成）。与io/file.c的raiseFileError、
   lang/string.c的indexErrorSigned同一条路径：生成的调用点在原生调用之后读
   listener->exception，异常由此进入Viola层的try/catch；异步包装体
   （native_async.c）同样在原生调用之后取走它并重新发布。
   listener为NULL时静默返回（正常路径不会发生）。

   227轮起按CPython的分族抛出（见.ai_changes/0.1/227二.1）：原先一律抛
   viola.lang.exception.Exception基类，而CPython对这些失败抛ValueError/
   OSError家族，移植代码里的`catch (ValueError)`/`catch (OSError)`因而接不到。
   kind由各helper按CPython 3.14的实测行为选定：errno式失败走
   viola$lang$exception$kindForErrno（本文件已把平台错误码先换算成标准errno），
   参数值本身不合法（路径含内嵌NUL、fd为负）走VIOLA$EXC_VALUE_ERROR，
   平台不支持与语义型拒绝（rmtree的顶层符号链接）走VIOLA$EXC_OS_ERROR。
   **文本一字未动**。 */
static void raiseOsError(viola$threads$Listener *listener, viola$lang$exception$Kind kind,
                         const char *message) {
    viola$lang$exception$raiseKind(listener, kind, message);
}

/* 单路径操作失败的异常文本：给出函数名、动作、路径与errno文本（errno为0时
   给出"unknown error"）。格式与io/file.c的raiseOpenError一致（"X failed: ..."），
   路径按toCharString的UTF-8口径给出，非ASCII路径不会变成乱码。
   异常类按errno选（见.ai_changes/0.1/227二.1）：与CPython一致，ENOENT ->
   FileNotFoundError、EEXIST -> FileExistsError、EACCES/EPERM -> PermissionError、
   EISDIR -> IsADirectoryError、ENOTDIR -> NotADirectoryError，其余（含
   ENOTEMPTY一类）落到OSError。 */
static void raisePathError(viola$threads$Listener *listener, const char *functionName,
                           const char *verb, const viola$lang$string *path,
                           int errorNumber) {
    char message[512];
    /* 报文里的路径用toDisplayCharString：NULL归一来的空串显示为<NULL>
       （见.ai_changes/0.1/235二.6与string.h） */
    char *pathText = viola$lang$string$toDisplayCharString(path);
    const char *reason = errorNumber != 0 ? strerror(errorNumber) : "unknown error";
    snprintf(message, sizeof(message), "%s failed: %s '%s': %s", functionName, verb,
             pathText != NULL ? pathText : "?", reason);
    free(pathText);
    raiseOsError(listener, viola$lang$exception$kindForErrno(errorNumber), message);
}

/* rmtree在"顶层是符号链接/junction"上的异常文本（见.ai_changes/0.1/226二.15）：
   措辞取自CPython的shutil.rmtree（GH-46010：opendir/打开会跟随链接、删的会是
   目标的内容，故必须拒绝）——CPython抛的是不带errno的
   OSError("Cannot call rmtree on a symbolic link")，本库的文本照抄这句话，
   格式仍是本模块统一的"<函数> failed: <动作> '<路径>': <原因>"。
   异常类是OSError（见.ai_changes/0.1/227二.1）：这一拒绝是语义型的、没有errno，
   CPython抛的也正是裸OSError（不是PermissionError一类的子类）。 */
static void raiseRmtreeSymlinkError(viola$threads$Listener *listener,
                                    const viola$lang$string *path) {
    char message[512];
    char *pathText = viola$lang$string$toDisplayCharString(path);
    snprintf(message, sizeof(message),
             "%s failed: %s '%s': Cannot call rmtree on a symbolic link", "rmtree",
             "cannot remove directory", pathText != NULL ? pathText : "?");
    free(pathText);
    raiseOsError(listener, VIOLA$EXC_OS_ERROR, message);
}

/* 双路径操作（rename）失败的异常文本：两个路径都给出。
   异常类按errno选（见.ai_changes/0.1/227二.1，与raisePathError同口径）。 */
static void raiseTwoPathError(viola$threads$Listener *listener, const char *functionName,
                              const char *verb, const viola$lang$string *path,
                              const viola$lang$string *path2, int errorNumber) {
    char message[640];
    char *pathText = viola$lang$string$toDisplayCharString(path);
    char *pathText2 = viola$lang$string$toDisplayCharString(path2);
    const char *reason = errorNumber != 0 ? strerror(errorNumber) : "unknown error";
    snprintf(message, sizeof(message), "%s failed: %s '%s' to '%s': %s", functionName, verb,
             pathText != NULL ? pathText : "?", pathText2 != NULL ? pathText2 : "?", reason);
    free(pathText);
    free(pathText2);
    raiseOsError(listener, viola$lang$exception$kindForErrno(errorNumber), message);
}

/* 描述符操作（write）失败的异常文本。
   异常类按errno选（见.ai_changes/0.1/227二.1）：CPython的os.write等价调用失败时
   同样按errno给OSError子类（EBADF仍是裸OSError）。 */
static void raiseFdError(viola$threads$Listener *listener, const char *functionName,
                         const char *verb, viola$lang$int32 fd, int errorNumber) {
    char message[256];
    const char *reason = errorNumber != 0 ? strerror(errorNumber) : "unknown error";
    snprintf(message, sizeof(message), "%s failed: %s %d: %s", functionName, verb,
             (int)fd, reason);
    raiseOsError(listener, viola$lang$exception$kindForErrno(errorNumber), message);
}

/* 无路径、无描述符的操作（getcwd）失败的异常文本：与raisePathError同形，
   只是没有可打印的对象。异常类按errno选（见.ai_changes/0.1/227二.1）。 */
static void raisePlainError(viola$threads$Listener *listener, const char *functionName,
                            const char *verb, int errorNumber) {
    char message[256];
    const char *reason = errorNumber != 0 ? strerror(errorNumber) : "unknown error";
    snprintf(message, sizeof(message), "%s failed: %s: %s", functionName, verb, reason);
    raiseOsError(listener, viola$lang$exception$kindForErrno(errorNumber), message);
}

/* os.popen的模式非法（见.ai_changes/0.1/247的D2）：CPython 3.14.7只接受"r"/"w"，
   其余（"rb"/"wb"/"r+"/"w+"/空串/"q"……）抛ValueError("invalid mode '<m>'")。
   文本与CPython逐字同句（不加本库的函数名前缀：CPython这句没有），异常类是
   ValueError（参数值本身不合法，与214二.14的fd为负同口径）。 */
static void raiseInvalidPopenModeError(viola$threads$Listener *listener,
                                       const viola$lang$string *mode) {
    char message[256];
    char *modeText = viola$lang$string$toCharString(mode);
    snprintf(message, sizeof(message), "invalid mode '%s'", modeText != NULL ? modeText : "");
    free(modeText);
    raiseOsError(listener, VIOLA$EXC_VALUE_ERROR, message);
}

/* 环境变量名是否非法（空串或含'='）。CPython的os.putenv/os.unsetenv与
   os.environ的赋值/删除对这类名字抛ValueError("illegal environment variable
   name")；get/has不做这项检查（CPython把它们当"查不到"：返回None/False）。 */
static viola$lang$bool environmentNameIsIllegal(const viola$lang$string *name) {
    viola$lang$uint64 i;
    if (name->length == 0) {
        return true;
    }
    for (i = 0; i < name->length; i++) {
        if (name->data[i] == (viola$lang$uint16)'=') {
            return true;
        }
    }
    return false;
}

/* 环境变量名非法的异常文本。异常类是ValueError（参数值本身不合法）：
   CPython在同一处报 ValueError("illegal environment variable name")。 */
static void raiseIllegalEnvironmentNameError(viola$threads$Listener *listener,
                                             const char *functionName,
                                             const viola$lang$string *name) {
    char message[512];
    char *nameText = viola$lang$string$toDisplayCharString(name);
    snprintf(message, sizeof(message),
             "%s failed: illegal environment variable name '%s'", functionName,
             nameText != NULL ? nameText : "?");
    free(nameText);
    raiseOsError(listener, VIOLA$EXC_VALUE_ERROR, message);
}

/* os.fdopen的mode解析结果与状态（见.ai_changes/0.1/52二.7的答复"加mode参数"）：
   按CPython 3.14.7的实测口径逐层校验。各错误的**先后顺序**也是逐项实测的：
     0. mode含U+0000 → "embedded null character"（CPython把mode转成C串时就失败，
        先于一切校验；实测os.fdopen(-1, "r\0")也报这一句）；
     1. 非法字符与重复字符（任意一个字符出现两次）→ "invalid mode: '<m>'"；
     2. 'b'与't'并存 → "can't have text and binary mode at once"；
     3. 主模式字符（r/w/a/x）多于一个 → "must have exactly one of
        create/read/write/append mode"（小写m）；
     4. fd为负 → "negative file descriptor"（由入口在3之后检查）；
     5. 没有任何主模式字符 → "Must have exactly one of create/read/write/append
        mode and at most one plus"（大写M；实测os.fdopen(-1, "")报的是负描述符、
        而os.fdopen(9999, "")才报这一句，故它排在4之后）。
   通过后的模式语义与CPython一致：'r'只读、'w'只写（**不截断**，描述符已经
   打开）、'a'只写且读写位置置于末尾、'x'与'w'同（CPython对fdopen接受'x'，
   不检查"已存在"）、'+'使读写均可、'b'/'t'都按二进制（本语言一律二进制，
   见.ai_changes/0.1/206一）。 */
typedef enum {
    VIOLA_FDOPEN_MODE_OK = 0,
    VIOLA_FDOPEN_MODE_EMBEDDED_NUL,
    VIOLA_FDOPEN_MODE_INVALID,
    VIOLA_FDOPEN_MODE_TEXT_BINARY,
    VIOLA_FDOPEN_MODE_MULTI_PRIMARY,
    VIOLA_FDOPEN_MODE_NO_PRIMARY
} viola$os$FdopenModeStatus;

typedef struct viola$os$FdopenMode {
    char primary;   /* 主模式字符：'r'/'w'/'a'/'x' */
    int plus;       /* 含'+'：读写均可用 */
    int append;     /* 'a'：读写位置置于末尾 */
    int readable;   /* 可读（'r'以及所有带'+'的形式） */
    int writable;   /* 可写（'w'/'a'/'x'以及所有带'+'的形式） */
} viola$os$FdopenMode;

static viola$os$FdopenModeStatus parseFdopenMode(const viola$lang$string *mode,
                                                 viola$os$FdopenMode *parsed) {
    /* r/w/a/x/+/b/t各计一次：计数为2即"重复字符"，与CPython同报invalid mode */
    int counts[7] = { 0, 0, 0, 0, 0, 0, 0 };
    int primaryCount = 0;
    char primary = 0;
    viola$lang$uint64 i;
    memset(parsed, 0, sizeof(*parsed));
    /* CPython先把mode整体转成C串：任意位置的内嵌NUL都在那里就失败，先于一切
       字符校验（实测os.fdopen(-1, "r\0")与os.fdopen(9999, "q\0")都报
       embedded null character），故NUL扫描必须先于下面的逐字符校验。 */
    for (i = 0; i < mode->length; i++) {
        if (mode->data[i] == 0) {
            return VIOLA_FDOPEN_MODE_EMBEDDED_NUL;
        }
    }
    for (i = 0; i < mode->length; i++) {
        viola$lang$uint16 c = mode->data[i];
        int index = -1;
        if (c == (viola$lang$uint16)'r') {
            index = 0;
        } else if (c == (viola$lang$uint16)'w') {
            index = 1;
        } else if (c == (viola$lang$uint16)'a') {
            index = 2;
        } else if (c == (viola$lang$uint16)'x') {
            index = 3;
        } else if (c == (viola$lang$uint16)'+') {
            index = 4;
        } else if (c == (viola$lang$uint16)'b') {
            index = 5;
        } else if (c == (viola$lang$uint16)'t') {
            index = 6;
        }
        if (index < 0 || counts[index]++ != 0) {
            return VIOLA_FDOPEN_MODE_INVALID;
        }
        if (index < 4) {
            primaryCount++;
            primary = (char)c;
        }
    }
    if (counts[5] != 0 && counts[6] != 0) {
        return VIOLA_FDOPEN_MODE_TEXT_BINARY;
    }
    if (primaryCount > 1) {
        return VIOLA_FDOPEN_MODE_MULTI_PRIMARY;
    }
    if (primaryCount == 0) {
        return VIOLA_FDOPEN_MODE_NO_PRIMARY;
    }
    parsed->primary = primary;
    parsed->plus = counts[4] != 0;
    parsed->append = primary == 'a';
    parsed->readable = primary == 'r' || parsed->plus;
    parsed->writable = primary != 'r' || parsed->plus;
    return VIOLA_FDOPEN_MODE_OK;
}

/* os.fdopen的mode非法的异常文本（见上）：四句文本与CPython 3.14.7逐字一致
   （含首字母大小写），不加本库的函数名前缀——CPython这几句都没有。
   异常类是ValueError（参数值本身不合法，与214二.14的fd为负同口径）。 */
static void raiseFdopenModeError(viola$threads$Listener *listener,
                                 const viola$lang$string *mode,
                                 viola$os$FdopenModeStatus status) {
    char message[256];
    if (status == VIOLA_FDOPEN_MODE_EMBEDDED_NUL) {
        /* CPython 3.14.7的原文（无引号、无函数名前缀） */
        snprintf(message, sizeof(message), "embedded null character");
    } else if (status == VIOLA_FDOPEN_MODE_INVALID) {
        char *modeText = viola$lang$string$toCharString(mode);
        snprintf(message, sizeof(message), "invalid mode: '%s'",
                 modeText != NULL ? modeText : "");
        free(modeText);
    } else if (status == VIOLA_FDOPEN_MODE_TEXT_BINARY) {
        snprintf(message, sizeof(message), "can't have text and binary mode at once");
    } else if (status == VIOLA_FDOPEN_MODE_MULTI_PRIMARY) {
        snprintf(message, sizeof(message),
                 "must have exactly one of create/read/write/append mode");
    } else {
        snprintf(message, sizeof(message),
                 "Must have exactly one of create/read/write/append mode and at most one plus");
    }
    raiseOsError(listener, VIOLA$EXC_VALUE_ERROR, message);
}

/* 由解析结果拼出CRT的fopen模式串（每个平台各用一次）：'x'按'w'包装（描述符
   已经打开，没有"独占创建"可做，CPython同样只是按可写文件包装）；b/t都忽略，
   本语言一律二进制口径。out至少有4字节。 */
static void fdopenCrtMode(const viola$os$FdopenMode *mode, char out[4]) {
    int index = 0;
    out[index++] = mode->primary == 'x' ? 'w' : mode->primary;
    if (mode->plus) {
        out[index++] = '+';
    }
    out[index++] = 'b';
    out[index] = '\0';
}

/* 两个描述符的操作（dup2：源与目标）失败的异常文本：两个编号都给出，
   形状与raiseTwoPathError（两条路径）一致（见.ai_changes/0.1/214二.14）。
   异常类按errno选（见.ai_changes/0.1/227二.1）。 */
static void raiseTwoFdError(viola$threads$Listener *listener, const char *functionName,
                            const char *verb, viola$lang$int32 fd, viola$lang$int32 fd2,
                            int errorNumber) {
    char message[256];
    const char *reason = errorNumber != 0 ? strerror(errorNumber) : "unknown error";
    snprintf(message, sizeof(message), "%s failed: %s %d to %d: %s", functionName, verb,
             (int)fd, (int)fd2, reason);
    raiseOsError(listener, viola$lang$exception$kindForErrno(errorNumber), message);
}

/* "本平台不支持"的异常文本（见.ai_changes/0.1/214二.14/二.15）：格式同
   raiseInvalidPathError/raiseFdError，末尾的括号里说明这是平台性的"没有这个
   操作"，而不是errno式的失败。用途是那些CPython在**本平台**上根本不提供的
   接口——Linux的lchmod、Windows的fchdir（CPython在这两处抛的是AttributeError；
   本库的声明必须保留以覆盖其它平台，故改抛可捕获异常）。
   异常类是OSError（见.ai_changes/0.1/227二.1）：被移植代码的`catch (OSError)`接住，
   与"CPython在本平台根本没有这个接口"的粒度无关，不细分到具体errno。
   两个版本各自只被一个平台的一个入口调用，故按平台条件编译，否则在另一个平台上
   是未被引用的静态函数（-Wunused-function）。 */
#ifdef __linux__
static void raiseUnsupportedPathError(viola$threads$Listener *listener,
                                      const char *functionName, const char *verb,
                                      const viola$lang$string *path, int errorNumber) {
    char message[512];
    char *pathText = viola$lang$string$toDisplayCharString(path);
    snprintf(message, sizeof(message), "%s failed: %s '%s': %s (not supported on this platform)",
             functionName, verb, pathText != NULL ? pathText : "?", strerror(errorNumber));
    free(pathText);
    raiseOsError(listener, VIOLA$EXC_OS_ERROR, message);
}
#endif

#ifdef _WIN32
static void raiseUnsupportedFdError(viola$threads$Listener *listener, const char *functionName,
                                    const char *verb, viola$lang$int32 fd, int errorNumber) {
    char message[256];
    snprintf(message, sizeof(message), "%s failed: %s %d: %s (not supported on this platform)",
             functionName, verb, (int)fd, strerror(errorNumber));
    raiseOsError(listener, VIOLA$EXC_OS_ERROR, message);
}

/* symlink在Windows上失败时的异常文本（见.ai_changes/0.1/226二.10(a)）：形状与
   raiseTwoPathError一致，只在原因之后补出原始的Win32错误码——CPython在这个
   平台的文本就是"[WinError 1314] 客户端没有所需的特权。: 'dst' -> 'src'"
   （本地化），而本库统一的errno口径只能给到"Invalid argument"这一层，光看它
   看不出是权限问题；而权限问题（需要开发者模式或管理员）恰恰是os.symlink在
   Windows上最常见的失败。errno文本仍保留在前（两者是同一件事的两个粒度：
   1314/5都归到CPython的errno口径）。只被Windows的symlink入口调用，故按平台
   条件编译（否则在POSIX上是未被引用的静态函数，-Wunused-function）。
   异常类按errno选（见.ai_changes/0.1/227二.1）：本函数只会收到errnoFromWindowsError
   给出的EINVAL（1314/4392），映射到裸OSError——与CPython实测一致
   （`OSError errno=22 winerror=...`，不是PermissionError）。 */
static void raiseSymlinkWinError(viola$threads$Listener *listener,
                                 const viola$lang$string *src,
                                 const viola$lang$string *dst, unsigned long winError,
                                 int errorNumber) {
    char message[640];
    char *srcText = viola$lang$string$toDisplayCharString(src);
    char *dstText = viola$lang$string$toDisplayCharString(dst);
    const char *reason = errorNumber != 0 ? strerror(errorNumber) : "unknown error";
    snprintf(message, sizeof(message),
             "symlink failed: cannot create symbolic link '%s' to '%s': %s (WinError %lu)",
             srcText != NULL ? srcText : "?", dstText != NULL ? dstText : "?", reason,
             winError);
    free(srcText);
    free(dstText);
    raiseOsError(listener, viola$lang$exception$kindForErrno(errorNumber), message);
}
#endif

#ifndef _WIN32
/* 负描述符（目前只有fchdir用；见.ai_changes/0.1/214二.15）。
   CPython的fd转换层在调用系统调用**之前**就把负整数拦下，抛的是
   ValueError("file descriptor cannot be a negative integer (-1)")，而不是
   裸系统调用会给的OSError(EBADF)——本库实测glibc下fchdir(-1)只置EBADF，
   与CPython的文本形状对不上。本函数的文本沿用本模块统一的
   "<函数> failed: <动作> <fd>: <原因>"形状，只把"原因"位置换成CPython的
   ValueError措辞：形状是OSError式、措辞贴近CPython，属**有意偏离**。
   异常类自227轮起与CPython对齐（见.ai_changes/0.1/227二.1）：**参数值本身不合法**，
   抛viola.lang.exception.ValueError（此前是Exception基类；文本未动，
   仍是本库自己的形状）。 */
static void raiseNegativeFdError(viola$threads$Listener *listener, const char *functionName,
                                 const char *verb, viola$lang$int32 fd) {
    char message[256];
    snprintf(message, sizeof(message),
             "%s failed: %s %d: file descriptor cannot be a negative integer (%d)",
             functionName, verb, (int)fd, (int)fd);
    raiseOsError(listener, VIOLA$EXC_VALUE_ERROR, message);
}
#endif

/* ========= 入口级内嵌'\0'检查（见.ai_changes/0.1/212二.8） ========= */

/* 路径是否含内嵌的'\0'（U+0000）。文本与判定同viola/os/path.c的pathHasNul、
   viola/io/file.c的同名助手：转成宽字符串/窄字符串时NUL会被截断，系统调用会
   作用在与调用方给出的**不同的**路径上（实测os.stat("真实文件\0尾巴")在旧口径下
   命中真实文件并返回其大小；os.mkdir("新目录\0尾巴")还会真的建出截断后的目录），
   故这是真正的失败而不是"目标不存在"（CPython对这类路径抛ValueError）。 */
static viola$lang$bool pathHasNul(const viola$lang$string *path) {
    for (viola$lang$uint64 i = 0; path != NULL && i < path->length; i++) {
        if (path->data[i] == (viola$lang$uint16)0) {
            return true;
        }
    }
    return false;
}

/* 含内嵌NUL的路径的异常文本：格式与viola/os/path.c的raiseInvalidPathError
   逐字一致（"X failed: ...: <strerror(EINVAL)> (path contains a NUL character)"），
   路径只打印NUL之前的部分。异常类是ValueError（见.ai_changes/0.1/227二.1）：
   CPython 3.14实测对这些路径抛ValueError（如os.remove("a\0b") ->
   "remove: embedded null character in path"）——参数值本身不合法，不是系统调用
   的errno式失败。 */
static void raiseInvalidPathError(viola$threads$Listener *listener, const char *functionName,
                                  const char *verb, const viola$lang$string *path) {
    char message[512];
    char *pathText = viola$lang$string$toDisplayCharString(path);
    snprintf(message, sizeof(message), "%s failed: %s '%s': %s (path contains a NUL character)",
             functionName, verb, pathText != NULL ? pathText : "?", strerror(EINVAL));
    free(pathText);
    raiseOsError(listener, VIOLA$EXC_VALUE_ERROR, message);
}

/* 单路径入口的NUL检查：含NUL则上报异常并返回true，调用方随即把结果槽写成
   哨兵值（-1/false/空串/空数组/全零Stat或StatVFS/NULL）后提前返回——这样
   系统调用一次都不会作用在截断后的路径上，且结果槽已就绪
   （见.ai_changes/0.1/212二.8）。 */
static viola$lang$bool rejectNulPath(viola$threads$Listener *listener, const char *functionName,
                                     const char *verb, const viola$lang$string *path) {
    if (!pathHasNul(path)) {
        return false;
    }
    raiseInvalidPathError(listener, functionName, verb, path);
    return true;
}

/* 双路径入口（rename/renames/link）的NUL检查：任一路径含NUL即上报该路径，
   口径同viola/os/path.c的reportTwoPathFailure（samefile）。 */
static viola$lang$bool rejectNulTwoPath(viola$threads$Listener *listener, const char *functionName,
                                        const char *verb, const viola$lang$string *path,
                                        const viola$lang$string *path2) {
    if (pathHasNul(path)) {
        raiseInvalidPathError(listener, functionName, verb, path);
        return true;
    }
    if (pathHasNul(path2)) {
        raiseInvalidPathError(listener, functionName, verb, path2);
        return true;
    }
    return false;
}

/* ================= 请求处理器 ================= */

#ifdef _WIN32

/* Windows错误码 → errno（映射口径同viola/os/path.c的errnoFromWindowsError）。
   ERROR_INVALID_NAME(123)归到EINVAL：CPython 3.14.7实测如此（见下面该case的
   注释），原先归ENOENT是错的。给"用GetLastError报错"的接口用
   （FindFirstFileW/CreateHardLinkW/GetFileAttributesW
   等Win32接口只写GetLastError，不写errno）。 */
static int errnoFromWindowsError(DWORD code) {
    switch (code) {
        case ERROR_FILE_NOT_FOUND:       /* 2 */
        case ERROR_PATH_NOT_FOUND:       /* 3 */
        case ERROR_BAD_NETPATH:          /* 53 */
            return ENOENT;
        case 161:                        /* ERROR_BAD_PATHNAME */
            /* 与viola/os/path.c的同名映射同口径：CPython的PC/errmap.h把161归
               ENOENT（见.ai_changes/0.1/247五·1与246.txt五·58）。 */
            return ENOENT;
        case ERROR_INVALID_NAME:         /* 123 */
            /* 路径含非法字符（"C:\zz<>b"这类）：**EINVAL**而不是ENOENT。
               本机CPython 3.14.7实测：
               os.stat/os.lstat/os.mkdir/os.listdir/os.remove/os.rename/os.chdir/
               os.open/os.readlink/os.chmod/os.utime/os.makedirs/os.replace/
               os.scandir/os.symlink/os.rmdir 对"C:\zz<>b"全部给
               `OSError errno=22 winerror=123`（裸OSError，不是FileNotFoundError），
               已安装的3.14.7并不按PC/errmap.h把123折成ENOENT（同一个仓库里
               os/path.c的同名映射仍是旧口径，未在本轮改动范围内）。
               同一路径里"名字合法但目录缺失/目标不是目录"的形状仍归ENOENT
               （Win32给的是2/3，见CRT侧的形状识别refinePathError）。 */
            return EINVAL;
        case ERROR_ACCESS_DENIED:        /* 5 */
            return EACCES;
        case ERROR_SHARING_VIOLATION:    /* 32 */
        case ERROR_LOCK_VIOLATION:       /* 33 */
            /* 目标/源文件仍被打开（共享冲突）：CPython的PC/errmap.h把这两个
               码都归EACCES，本机3.14.7实测os.replace对"源文件仍以读/写方式
               打开"给`PermissionError errno=13 winerror=32`（见.ai_changes/0.1/
               267五·D2的差分矩阵第34/36项）。默认支路的EIO会变成裸OSError，
               异常族对不上；os.replace（267轮新增）与os.rename共用本映射。 */
            return EACCES;
        case ERROR_ALREADY_EXISTS:       /* 183 */
            return EEXIST;
        case ERROR_FILENAME_EXCED_RANGE: /* 206 */
        case ERROR_BUFFER_OVERFLOW:      /* 111 */
            return ENAMETOOLONG;
        case ERROR_DIRECTORY:            /* 267 */
            return ENOTDIR;
        case ERROR_INVALID_PARAMETER:    /* 87 */
            return EINVAL;
        case ERROR_PRIVILEGE_NOT_HELD:   /* 1314 */
            /* 权限不足（os.symlink在Windows上最常见的失败：需要开发者模式或
               管理员，见.ai_changes/0.1/226二.10(a)）。CPython的PC/errmap.h把1314
               也归到EINVAL（实测3.14.7：os.symlink失败给
               `OSError errno=22 winerror=1314`，异常类是裸OSError——EACCES会
               变成PermissionError，对不上）。 */
            return EINVAL;
        case ERROR_INVALID_REPARSE_DATA: /* 4392 */
            /* 重解析点数据非法（os.symlink的**空目标**在Windows上就落在这里：
               CreateSymbolicLinkW("")给4392，见226二.10(a)的差分测试p03的
               t5-empty-src）。CPython同样归EINVAL（实测3.14.7：
               `OSError errno=22 winerror=4392`）。默认支路的EIO对不上，
               故与1314一样显式列出。 */
            return EINVAL;
        default:
            return EIO;
    }
}

/* 把Windows CRT折叠成ENOENT的形状识别出来（见.ai_changes/0.1/212二.9）：
   CRT（_wstat64/_waccess/_wopen/_wmkdir/_wrmdir/_wremove/_wchdir…）对
   "把文件当目录用"（如"文件/sub"）与过长路径（>=MAX_PATH）一律给
   errno=ENOENT + GetLastError=ERROR_PATH_NOT_FOUND(3)，与"缺失目录下的缺失
   文件"**逐字节相同**（实测见报告的crt_shape表），故GetLastError无法区分，
   必须在这里自己判：
     ① 全路径长度 > MAX_PATH 且无 \\?\ / \\.\ 前缀 -> ENAMETOOLONG（CRT不支持
        长路径，实测260字符起就够不着；带前缀的长路径归调用方自己负责，不判）；
     ② 尾随分隔符后的目标存在且不是目录（`file/`）-> ENOTDIR。
   祖先分量是文件但**没有尾随分隔符**（`file/sub`）时CPython给
   FileNotFoundError（见下面refinePathError末尾的说明），保持CRT的ENOENT。
   targetMustBeDir为true时（listdir/chdir/rmdir这类"目标本身必须是目录"的入口）
   还查目标自身：存在且不是目录 -> ENOTDIR（CPython对这些入口抛
   NotADirectoryError，errno=20；查证见报告）。
   只在原errno为ENOENT/EINVAL时改写，其余形状保持CRT给的原因。本函数只用
   GetFileAttributesW/GetFullPathNameW（只写GetLastError，不写errno），故不会
   污染调用方刚取走的errno。
   "非法字符"那一形状（ERROR_INVALID_NAME(123)）自本轮起在errnoFromWindowsError
   里就归EINVAL、CRT侧（stat/lstat的_wstat64）也在处理器内改写（见statFromHandle），
   故进到本函数时已是EINVAL，本函数不再对它做改写（除下面两条规则另有命中）。 */
static int refinePathError(const viola$lang$string *path, int errorNumber,
                           viola$lang$bool targetMustBeDir,
                           viola$lang$bool trailingSeparatorIsNotDir) {
    if (path == NULL || path->length == 0) {
        return errorNumber;
    }
    if (errorNumber != ENOENT && errorNumber != EINVAL) {
        return errorNumber;
    }
    wchar_t *wide = toWide(path);
    if (wide == NULL) {
        return errorNumber;
    }
    /* ② 长度：带前缀的路径（\\?\ / \\.\、UNC）不判 */
    viola$lang$bool prefixed = wide[0] == L'\\' && wide[1] == L'\\';
    if (!prefixed) {
        DWORD fullLen = GetFullPathNameW(wide, 0, NULL, NULL);
        if (fullLen != 0 && (size_t)fullLen - 1 > MAX_PATH) {
            free(wide);
            return ENAMETOOLONG;
        }
    }
    /* ① 目标自身（只对"必须是目录"的入口） */
    if (targetMustBeDir) {
        DWORD attrs = GetFileAttributesW(wide);
        if (attrs != INVALID_FILE_ATTRIBUTES && (attrs & FILE_ATTRIBUTE_DIRECTORY) == 0) {
            free(wide);
            return ENOTDIR;
        }
    }
    /* ③ 尾随分隔符后的目标：`file/`这类形状上Windows的CRT与GetFileAttributesW
       都给ENOENT/EINVAL（尾随分隔符只允许出现在目录路径上），而"路径里出现
       非目录分量"是①的既有口径ENOTDIR——CPython在Windows上对
       stat("file/")/getsize("file/")/chdir("file/")同样给
       NotADirectoryError(winerror 267)，本库的listdir在②之外已给同一文本
       （见.ai_changes/0.1/245五·F6）。剥掉尾随分隔符后若该路径存在且不是目录，
       按ENOTDIR上报；根（"/"、"C:/"）除外。与os/path.c的同名助手同一份修改。 */
    {
        size_t end = wcslen(wide);
        size_t stripped = end;
        while (stripped > 0 && (wide[stripped - 1] == L'\\' || wide[stripped - 1] == L'/')) {
            if (stripped == 1 || (stripped == 3 && wide[1] == L':')) {
                break;
            }
            stripped--;
        }
        /* 写回ENOTDIR的条件：errno为ENOENT（stat/getsize/lstat一族：CRT对
           "file\"给ENOENT），或本入口是"目标必须是目录"的形态（targetMustBeDir
           ——chdir/rmdir/listdir等；`_wchdir("file\")`给的是EINVAL，
           CPython同样给NotADirectoryError，见.ai_changes/0.1/245五·F6的补修），
           或本入口对"尾随分隔符指向文件"的CPython口径是NotADirectoryError
           （trailingSeparatorIsNotDir——remove/unlink/chmod/lchmod/rename：
           CRT给EINVAL，CPython 3.14.7给NotADirectoryError(267)，见开发疑问
           记录256五·D1）。
           **打开/截断族**（os.open/os.truncate，两者都为假）不在此列：
           CPython对open("file\")/truncate("file\")给EINVAL(22)，实测一致 */
        if (stripped > 0 && stripped < end
                && (errorNumber == ENOENT || targetMustBeDir
                    || trailingSeparatorIsNotDir)) {
            wchar_t saved = wide[stripped];
            wide[stripped] = L'\0';
            DWORD attrs = GetFileAttributesW(wide);
            wide[stripped] = saved;
            if (attrs != INVALID_FILE_ATTRIBUTES && (attrs & FILE_ATTRIBUTE_DIRECTORY) == 0) {
                free(wide);
                return ENOTDIR;
            }
        }
    }
    /* 祖先分量是文件、但路径**没有尾随分隔符**（`file/sub`）时CPython给
       FileNotFoundError（errno=ENOENT），不是NotADirectoryError——实测
       os.stat/lstat/mkdir/rmdir/remove/rename/listdir/chdir/utime/chmod/
       truncate/open("a.txt/sub") 在3.14.7上全是FileNotFoundError(winerror 3)；
       只有尾随分隔符形状（`file/`）才给NotADirectoryError。原先这里逐级检查
       祖先并把它们一律改写成ENOTDIR，与CPython不符（见.ai_changes/0.1/254
       五·255.14）。尾随形状已由上面的③处理，故这里保持CRT的ENOENT。 */
    free(wide);
    return errorNumber;
}

static void handleAccess(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    wchar_t *wide = toWide(req->path);
    int mode = 0;
    if (req->mode == 0) {
        mode = 0;
    } else if ((req->mode & 4) && (req->mode & 2)) {
        mode = 6;
    } else if (req->mode & 4) {
        mode = 4;
    } else if (req->mode & 2) {
        mode = 2;
    } else {
        mode = 0;
    }
    *req->resultBool = _waccess(wide, mode) == 0;
    free(wide);
    req->done = 1;
}

static void handleChdir(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    wchar_t *wide = toWide(req->path);
    /* 失败不再静默（见.ai_changes/0.1/212二.22）：原先丢弃_wchdir的返回值，
       chdir("不存在的目录")与chdir("")都静默"成功"返回，调用方以为切换成功
       （CPython分别抛FileNotFoundError与OSError(EINVAL)）。 */
    if (_wchdir(wide) != 0) {
        /* 失败时立即取走errno（见.ai_changes/0.1/209二.6），并按被折叠形状改写
           （`file`/`file/`这类"不是目录"的形状给ENOTDIR，与CPython的
           winerror 267同口径；见.ai_changes/0.1/245五·F6与refinePathError） */
        int chdirError = errno;
        req->errorNumber = refinePathError(req->path, chdirError, true, false);
    }
    free(wide);
    req->done = 1;
}

static void handleChmod(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    wchar_t *wide = toWide(req->path);
    if (_wchmod(wide, (int)req->mode) != 0) {
        /* 失败时立即取走errno（见.ai_changes/0.1/209二.6） */
        req->errorNumber = errno;
    }
    free(wide);
    req->done = 1;
}

/* 改变文件权限（经文件描述符，见.ai_changes/0.1/215）：CPython 3.14.7在Windows上
   **有可用的os.fchmod**（实测：O_RDWR描述符上0o444把属性置成READONLY|ARCHIVE、
   0o666清掉READONLY；O_RDONLY描述符抛PermissionError(errno=13)、坏描述符抛
   OSError(errno=9)），而本库改前在该平台上注册的是handleNoop（静默no-op、恒不抛）——
   属"静默失败"，故本轮改为真实现（与POSIX分支的handleFchmod同名不同平台）。
   实现取"经句柄改FILE_ATTRIBUTE_READONLY"这一条（Windows没有Unix权限位，
   chmod/fchmod只影响只读属性，故写位存在即清READONLY、否则置上）；句柄来自
   _get_osfhandle，O_RDONLY打开的描述符不带FILE_WRITE_ATTRIBUTES、SetFileInformationByHandle
   因此失败为ERROR_ACCESS_DENIED→EACCES，与CPython实测的PermissionError一致。
   先读回当前属性再改写：SetFileInformationByHandle的FileBasicInfo里时间字段一次
   全给，不读回会把它们清零（等于改时间戳）。 */
static void handleFchmod(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    intptr_t handle = _get_osfhandle(req->fd);
    FILE_BASIC_INFO info;
    if (handle == -1) {
        /* _get_osfhandle对坏描述符给-1并置errno=EBADF（CPython的os.fchmod(999)
           抛OSError(EBADF)，见上） */
        req->errorNumber = EBADF;
        req->done = 1;
        return;
    }
    memset(&info, 0, sizeof(info));
    if (!GetFileInformationByHandleEx((HANDLE)handle, FileBasicInfo, &info, sizeof(info))) {
        req->errorNumber = errnoFromWindowsError(GetLastError());
        req->done = 1;
        return;
    }
    /* 0o200（C里写0200）= 用户在Viola里写的0o644的写位，也等于Windows CRT的
       S_IWRITE(0x0080)：CPython在Windows上就是按这一位决定READONLY属性 */
    if ((req->mode & 0200) != 0) {
        info.FileAttributes &= ~(DWORD)FILE_ATTRIBUTE_READONLY;
    } else {
        info.FileAttributes |= (DWORD)FILE_ATTRIBUTE_READONLY;
    }
    if (!SetFileInformationByHandle((HANDLE)handle, FileBasicInfo, &info, sizeof(info))) {
        req->errorNumber = errnoFromWindowsError(GetLastError());
    }
    req->done = 1;
}

static void handleClose(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    if (_close(req->fd) != 0) {
        /* 失败时立即取走errno（见.ai_changes/0.1/209二.6、213二.5） */
        req->errorNumber = errno;
    }
    req->done = 1;
}

static void handleCloseRange(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    /* 上界**不含**（CPython的os.closerange(fd_low, fd_high)关闭
       [fd_low, fd_high)）：原先写成fd <= fd2，每个区间都多关一个描述符
       （closerange(91, 92)连92一起关；closerange(93, 93)会关掉93），
       见.ai_changes/0.1/258五·258.8。 */
    for (viola$lang$int32 fd = req->fd; fd < req->fd2; fd++) {
        _close(fd);
    }
    req->done = 1;
}

static void handleDup(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    int fd = _dup(req->fd);
    if (fd < 0) {
        /* 失败时立即取走errno（见.ai_changes/0.1/209二.6、213二.5） */
        req->errorNumber = errno;
        *req->resultInt = -1;
    } else {
        *req->resultInt = fd;
    }
    req->done = 1;
}

/* 复制文件描述符到指定编号：成功返回新的fd编号（即第二个实参），失败给-1
   （os.vla"复制文件描述符到指定编号"，与POSIX的dup2一致）。_dup2成功时返回0、
   失败时返回-1，故需转换为新编号（见.ai_changes/0.1/204五）。
   失败上报（见.ai_changes/0.1/214二.14）：置errorNumber，入口据此抛异常
   （CPython的os.dup2对无效描述符抛OSError(EBADF)）。 */
static void handleDup2(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    if (_dup2(req->fd, req->fd2) != 0) {
        /* 失败时立即取走errno（见.ai_changes/0.1/209二.6） */
        req->errorNumber = errno;
        *req->resultInt = -1;
    } else {
        *req->resultInt = req->fd2;
    }
    req->done = 1;
}

/* fchdir在Windows上**不是**no-op（见.ai_changes/0.1/214二.15）：CPython 3.14.7在
   Windows上根本没有os.fchdir（AttributeError），用户裁定"如果在Windows上调用，
   考虑警告或抛异常——但仍然以CPython 3.14.7的实现为准"。故这里置
   errorNumber=ENOSYS，公开入口据此抛"not supported on this platform"的可捕获
   异常；改前本请求注册到handleNoop（静默no-op、恒不抛，213二.5的口径作废）。 */
static void handleFchdirUnsupported(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    req->errorNumber = ENOSYS;
    req->done = 1;
}

static void handleFdatasync(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    /* 失败上报（见.ai_changes/0.1/214二.14）：CPython在Windows上没有os.fdatasync，
       但本库在这个平台上确实实现了它（_commit），故它的真实失败照样上报
       （改前丢弃返回值，无效描述符静默"成功"）。 */
    if (_commit(req->fd) != 0) {
        req->errorNumber = errno;
    }
    req->done = 1;
}

static void handleFdopen(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    /* 包装模式由入口按请求的mode算好并存在请求里（见parseFdopenMode，
       .ai_changes/0.1/52二.7）。'x'按'w'包装，b/t忽略。 */
    viola$os$FdopenMode mode;
    char crtMode[4];
    FILE *fp;
    /* 入口已校验并解析过mode，此处按下发字段还原（见OsRequest的说明） */
    mode.primary = (char)req->fdopenPrimary;
    mode.plus = req->fdopenPlus != 0;
    mode.append = req->fdopenAppend != 0;
    mode.readable = mode.primary == 'r' || mode.plus;
    mode.writable = mode.primary != 'r' || mode.plus;
    fdopenCrtMode(&mode, crtMode);
    errno = 0;
    fp = _fdopen(req->fd, crtMode);
    if (fp == NULL) {
        /* 回退只为**取得可用的FILE***：UCRT的_fdopen不校验描述符权限（实测
           只读/只写描述符都接受"r+"），但其它CRT（glibc）会校验——POSIX侧的
           说明见同名处理器。回退不改变句柄方向（方向取自请求的mode，见下）。 */
        fp = _fdopen(req->fd, "r+b");
    }
    if (fp == NULL) {
        fp = _fdopen(req->fd, "rb");
    }
    if (fp == NULL) {
        fp = _fdopen(req->fd, "wb");
    }
    if (fp != NULL) {
        /* _fdopen会把描述符重新标成文本模式——即使它本来是os.open（_O_BINARY）
           打开的：这里改回二进制，使经fdopen得到的file与其它路径的字节口径一致
           （见.ai_changes/0.1/206一）。 */
        _setmode(_fileno(fp), _O_BINARY);
        /* 'a'/'a+'：读写位置置于文件末尾（见.ai_changes/0.1/52二.7与CPython实测：
           tell()为10、read()为空）。fopen的"a"只保证写入到末尾，读位置由实现
           决定（MSVCRT放在开头），故统一显式seek。 */
        if (mode.append) {
            fseek(fp, 0, SEEK_END);
        }
    }
    if (fp == NULL) {
        /* 失败即抛（见.ai_changes/0.1/247的D1）：_fdopen对无效/已关闭的描述符
           返回NULL并置errno=EBADF；入口据errorNumber上报OSError。
           改前这里只写NULL、不置errorNumber，失败被推迟到第一次使用时的
           "null receiver"运行期异常，与CPython的os.fdopen当场抛OSError不符。 */
        req->errorNumber = errno != 0 ? errno : EBADF;
        *req->resultFile = NULL;
    } else {
        /* 分配走OOM助手：紧随其后逐个写入字段，无回退（见.ai_changes/0.1/207五.2） */
        viola$io$file *f = (viola$io$file *)viola$malloc(sizeof(viola$io$file));
        f->$refCount = 1;
        f->$parent = NULL;
        f->$$vtable = NULL;
        f->fp = fp;
        f->isPopen = 0;
        /* 读写方向按**请求的mode**设置（与CPython的readable()/writable()一致，
           见.ai_changes/0.1/52二.7）：请求'w'包装一个只读描述符同样成功，写时才由
           底层流报EBADF——CPython正是如此。改前按描述符实际权限推断方向
           （.ai_changes/0.1/247的D3），本轮引入mode参数后不再需要。 */
        f->readable = mode.readable;
        f->writable = mode.writable;
        f->modeChar = (viola$lang$int32)(unsigned char)mode.primary;
        /* fdopen没有encoding参数：文本读写按UTF-8（surrogateescape），与
           io.open的默认值一致；暂无增量解码的待续字节 */
        f->encoding = VIOLA_ENCODING_UTF8;
        f->pendingLength = 0;
        f->pendingBytes = 0;
        *req->resultFile = f;
    }
    req->done = 1;
}

static void handleFstat(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    viola$os$Stat *s = newStat();
    struct _stat64 st;
    if (_fstat64(req->fd, &st) == 0) {
        /* 成功路径填写全部字段（失败时errorNumber非0，公共入口抛异常） */
        s->st_mode = (viola$lang$uint32)st.st_mode;
        s->st_ino = (viola$lang$uint64)st.st_ino;
        s->st_dev = (viola$lang$uint64)st.st_dev;
        s->st_nlink = (viola$lang$uint64)st.st_nlink;
        s->st_uid = (viola$lang$uint32)st.st_uid;
        s->st_gid = (viola$lang$uint32)st.st_gid;
        s->st_size = (viola$lang$uint64)st.st_size;
        s->st_atime = STAT_ATIME_SEC(st);
        s->st_mtime = STAT_MTIME_SEC(st);
        s->st_ctime = STAT_CTIME_SEC(st);
        /* st_dev/st_ino/st_nlink改用Python口径（见.ai_changes/0.1/205） */
        intptr_t osHandle = _get_osfhandle(req->fd);
        if (osHandle != -1) {
            fillStatIdentity((HANDLE)osHandle, s);
        }
    } else {
        /* 失败时立即取走errno（见.ai_changes/0.1/209二.6、213二.5） */
        req->errorNumber = errno;
    }
    *req->resultStat = s;
    req->done = 1;
}

static void handleFtruncate(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    /* 用_chsize_s：旧实现是_chsize，它的长度参数是32位long（Windows上long就是
       32位，>2GB的长度在此被截断；CPython的os.ftruncate走_chsize_s）。
       返回errno_t，失败时同时置errno（实测rc与errno一致：负长度22/EINVAL、
       无效描述符9/EBADF、5GB截断成功）。 */
    int error = (int)_chsize_s(req->fd, req->size);
    if (error != 0) {
        /* 失败时立即取走errno（见.ai_changes/0.1/209二.6、213二.5） */
        req->errorNumber = errno != 0 ? errno : error;
    }
    req->done = 1;
}

static void handleGetCwd(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    wchar_t buffer[4096];
    if (_wgetcwd(buffer, 4096) != NULL) {
        size_t len = wcslen(buffer);
        /* 分配走OOM助手：紧随其后逐个写入，无回退（见.ai_changes/0.1/207五.2） */
        viola$lang$uint16 *units =
            (viola$lang$uint16 *)viola$mallocArray(len, sizeof(viola$lang$uint16));
        for (size_t i = 0; i < len; i++) {
            units[i] = (viola$lang$uint16)buffer[i];
        }
        viola$lang$string *s = (viola$lang$string *)viola$malloc(sizeof(viola$lang$string));
        s->$refCount = 1;
        s->$parent = NULL;
        s->$$vtable = (viola$lang$ptr)&viola$lang$type$string$$tag;
        s->$dataStatic = 0;
        s->length = (viola$lang$uint64)len;
        if (len > 0) {
            s->data = (viola$lang$uint16 *)viola$mallocArray(len, sizeof(viola$lang$uint16));
            memcpy(s->data, units, sizeof(viola$lang$uint16) * len);
        } else {
            s->data = NULL;
        }
        free(units);
        *req->resultString = s;
    } else {
        /* 失败时立即取走errno（见.ai_changes/0.1/209二.6、213二.5） */
        req->errorNumber = errno;
        *req->resultString = viola$lang$string$fromCharString("");
    }
    req->done = 1;
}

static void handleIsatty(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    *req->resultBool = _isatty(req->fd) != 0;
    req->done = 1;
}

static void handleLink(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    wchar_t *newPath = toWide(req->path2);
    wchar_t *oldPath = toWide(req->path);
    /* 失败不再静默（见.ai_changes/0.1/212第5条）：原先丢弃CreateHardLinkW的返回值，
       源不存在时link静默无操作而调用方以为链接已建好（CPython抛OSError）。
       CreateHardLinkW只写GetLastError、不写errno，故走errnoFromWindowsError。 */
    if (!CreateHardLinkW(newPath, oldPath, NULL)) {
        req->errorNumber = errnoFromWindowsError(GetLastError());
    }
    free(newPath);
    free(oldPath);
    req->done = 1;
}

static void handleListDir(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    /* 统计数量 */
    viola$lang$string$$array *arr = newEmptyStringArray();
    /* 空路径：拼出的通配符会退化成"*"，FindFirstFileW把它当当前目录、静默列出
       全部内容；其余接口（stat/open/access/remove等）对空串一律按失败处理，
       CPython的os.listdir("")也抛FileNotFoundError。这里按失败记录ENOENT
       并交给入口上报（见.ai_changes/0.1/209、213二.5）。 */
    if (req->path->length == 0) {
        req->errorNumber = ENOENT;
        *req->resultStringArray = arr;
        req->done = 1;
        return;
    }
    wchar_t *pattern = toWide(req->path);
    size_t plen = wcslen(pattern);
    /* 扩容无回退（随后即写入pattern[plen+1]），见.ai_changes/0.1/207五.2 */
    pattern = (wchar_t *)viola$realloc(pattern, sizeof(wchar_t) * (plen + 3));
    /* "C:"形式的驱动器相对路径（只有盘符、无根）：不能补分隔符，否则"\\*"会数到
       驱动器根去。Windows的DOS命名空间里"C:*"正是"该盘符当前目录下的所有项"，
       与stat/open/remove等不碰路径的接口一致，也与CPython的os.listdir("C:")一致；
       而"C:sub"这类带后续内容的驱动器相对路径本来就走相对解析。只对"恰好两个字符
       的盘符"放宽：更长的以':'结尾的路径（NTFS备用数据流、设备命名空间）保持原样，
       免得"foo:"被当成流枚举（见.ai_changes/0.1/209）。 */
    int bareDrive = (plen == 2 && pattern[1] == L':'
                     && ((pattern[0] >= L'a' && pattern[0] <= L'z')
                         || (pattern[0] >= L'A' && pattern[0] <= L'Z')));
    if (plen > 0 && !bareDrive && pattern[plen - 1] != L'\\' && pattern[plen - 1] != L'/') {
        pattern[plen++] = L'\\';
    }
    pattern[plen++] = L'*';
    pattern[plen] = L'\0';
    WIN32_FIND_DATAW findData;
    HANDLE hFind = FindFirstFileW(pattern, &findData);
    if (hFind != INVALID_HANDLE_VALUE) {
        viola$lang$uint64 capacity = 0;
        viola$lang$uint64 count = 0;
        do {
            if (wcscmp(findData.cFileName, L".") == 0 || wcscmp(findData.cFileName, L"..") == 0) {
                continue;
            }
            if (count >= capacity) {
                capacity = capacity == 0 ? 8 : capacity * 2;
                /* 扩容无回退（随后即写入arr->data[count]），见.ai_changes/0.1/207五.2 */
                arr->data = (viola$lang$string **)viola$realloc(
                    arr->data, sizeof(viola$lang$string *) * (size_t)capacity);
            }
            size_t nameLen = wcslen(findData.cFileName);
            /* 分配走OOM助手：紧随其后逐个写入，无回退（见.ai_changes/0.1/207五.2） */
            viola$lang$string *name = (viola$lang$string *)viola$malloc(sizeof(viola$lang$string));
            name->$refCount = 1;
            name->$parent = NULL;
            name->$$vtable = (viola$lang$ptr)&viola$lang$type$string$$tag;
            name->$dataStatic = 0;
            name->length = (viola$lang$uint64)nameLen;
            /* nameLen个码元、每个2字节（nameLen为0时仍返回可写块，
               与改动前malloc(0)的口径一致，见.ai_changes/0.1/207五.2） */
            name->data = (viola$lang$uint16 *)viola$mallocArray(nameLen,
                                                               sizeof(viola$lang$uint16));
            for (size_t i = 0; i < nameLen; i++) {
                name->data[i] = (viola$lang$uint16)findData.cFileName[i];
            }
            arr->data[count++] = name;
        } while (FindNextFileW(hFind, &findData));
        FindClose(hFind);
        arr->size = count;
    } else {
        /* 失败时立即取走原因（见.ai_changes/0.1/212第5条）：FindFirstFileW只写
           GetLastError、不写errno，故走errnoFromWindowsError。ENOENT原先被
           入口按"正常否定"吞掉（返回空数组），自213二.5起与其余失败一样上报
           （CPython的os.listdir(不存在的路径)同样抛FileNotFoundError）。 */
        req->errorNumber = errnoFromWindowsError(GetLastError());
    }
    free(pattern);
    *req->resultStringArray = arr;
    req->done = 1;
}

/* scandir的Windows处理器（见.ai_changes/0.1/269）：一次取齐名字、完整路径与类型位。
   FindFirstFileW自带dwFileAttributes，普通项不再需要stat——这正是scandir
   存在的理由（CPython的DirEntry.is_dir()/is_file()同样走这条零syscall路径）。
   类型位的口径与CPython的DirEntry一致：
     · 普通项：目录位=DIRECTORY属性，文件位=非目录（CPython在Windows上把
       dwFileAttributes换算为S_IFDIR/S_IFREG，只按DIRECTORY位区分）；
     · 符号链接（reparse tag为IO_REPARSE_TAG_SYMLINK）：链接位=1；"目录/文件"位
       按**跟随链接**的目标给出（CPython的DirEntry.is_dir()/is_file()同样跟随），
       故用GetFileAttributesW查一次拼接出的完整路径；查询失败即悬空链接，两位
       都保持0（实测CPython 3.14：悬空链接的is_dir()/is_file()都是False）；
     · junction等其他reparse点（tag为MOUNT_POINT等）：按CPython的口径**不算**
       符号链接（os.path.islink对junction给false，bpo-37834，见viola/os/path.vla），
       其dwFileAttributes就是它自身的属性（junction自带DIRECTORY位），直接按
       普通项给位，不再查目标。
   完整路径的拼接规则与CPython的os.path.join一致：路径末尾不是分隔符就补一个
   "\\\\"（"C:"这种裸盘符也补——ntpath.join("C:", "x")="C:\\\\x"，这是CPython
   的既有quirk，本库照抄）。 */
static void handleScandir(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    viola$lang$string$$array *names = newEmptyStringArray();
    viola$lang$string$$array *paths = newEmptyStringArray();
    viola$lang$uint8$$array *kinds = newEmptyUint8Array();
    /* 空路径：同listdir的口径（拼出的通配符会退化成"*"被当当前目录），
       CPython的os.scandir("")同样抛FileNotFoundError */
    if (req->path->length == 0) {
        req->errorNumber = ENOENT;
        *req->resultStringArray = names;
        *req->resultStringArray2 = paths;
        *req->resultUint8Array = kinds;
        req->done = 1;
        return;
    }
    wchar_t *prefix = toWide(req->path);
    size_t prefixLen = wcslen(prefix);
    /* 末尾是否需要补分隔符（裸盘符"C:"也补，见上面的join口径说明） */
    int needSep = prefixLen > 0 && prefix[prefixLen - 1] != L'\\'
                  && prefix[prefixLen - 1] != L'/';
    wchar_t *pattern = (wchar_t *)viola$mallocArray(prefixLen + (size_t)needSep + 3,
                                                    sizeof(wchar_t));
    memcpy(pattern, prefix, sizeof(wchar_t) * prefixLen);
    size_t plen = prefixLen;
    /* "C:"形式的驱动器相对路径（只有盘符、无根）：通配符不能补分隔符
       （同handleListDir的bareDrive口径："C:*"正是"该盘符当前目录下的所有项"）；
       但**完整路径**仍按join规则补分隔符（ntpath.join("C:", "x")="C:\\x"）。 */
    int bareDrive = (prefixLen == 2 && prefix[1] == L':'
                     && ((prefix[0] >= L'a' && prefix[0] <= L'z')
                         || (prefix[0] >= L'A' && prefix[0] <= L'Z')));
    if (!bareDrive && needSep) {
        pattern[plen++] = L'\\';
    }
    pattern[plen++] = L'*';
    pattern[plen] = L'\0';
    WIN32_FIND_DATAW findData;
    HANDLE hFind = FindFirstFileW(pattern, &findData);
    if (hFind != INVALID_HANDLE_VALUE) {
        viola$lang$uint64 capacity = 0;
        viola$lang$uint64 count = 0;
        do {
            if (wcscmp(findData.cFileName, L".") == 0 || wcscmp(findData.cFileName, L"..") == 0) {
                continue;
            }
            size_t nameLen = wcslen(findData.cFileName);
            if (count >= capacity) {
                capacity = capacity == 0 ? 8 : capacity * 2;
                /* 扩容无回退（随后即写入三个数组的第count项），见.ai_changes/0.1/207五.2 */
                names->data = (viola$lang$string **)viola$realloc(
                    names->data, sizeof(viola$lang$string *) * (size_t)capacity);
                paths->data = (viola$lang$string **)viola$realloc(
                    paths->data, sizeof(viola$lang$string *) * (size_t)capacity);
                kinds->data = (viola$lang$uint8 *)viola$realloc(
                    kinds->data, sizeof(viola$lang$uint8) * (size_t)capacity);
            }
            /* 完整路径：prefix + (needSep ? "\\" : "") + name（join规则） */
            size_t fullLen = prefixLen + (size_t)needSep + nameLen;
            /* 分配走OOM助手：紧随其后逐单元写入，无回退（见.ai_changes/0.1/207五.2） */
            wchar_t *full = (wchar_t *)viola$mallocArray(fullLen + 1, sizeof(wchar_t));
            memcpy(full, prefix, sizeof(wchar_t) * prefixLen);
            if (needSep) {
                full[prefixLen] = L'\\';
            }
            memcpy(full + prefixLen + (size_t)needSep, findData.cFileName,
                   sizeof(wchar_t) * nameLen);
            full[fullLen] = L'\0';
            /* 类型位（见函数头注释）：1=目录 2=普通文件 4=符号链接 */
            viola$lang$uint8 kind = 0;
            DWORD attrs = findData.dwFileAttributes;
            if ((attrs & FILE_ATTRIBUTE_REPARSE_POINT) != 0
                    && findData.dwReserved0 == IO_REPARSE_TAG_SYMLINK) {
                kind = 4;
                DWORD targetAttrs = GetFileAttributesW(full);
                if (targetAttrs != INVALID_FILE_ATTRIBUTES) {
                    if ((targetAttrs & FILE_ATTRIBUTE_DIRECTORY) != 0) {
                        kind |= 1;
                    } else {
                        kind |= 2;
                    }
                }
            } else if ((attrs & FILE_ATTRIBUTE_DIRECTORY) != 0) {
                kind = 1;
            } else {
                kind = 2;
            }
            names->data[count] = fromWideLength(findData.cFileName, nameLen);
            /* 完整路径同时是DirEntry.path（宽字符转内部UTF-16串） */
            paths->data[count] = fromWideLength(full, fullLen);
            free(full);
            kinds->data[count] = kind;
            count++;
        } while (FindNextFileW(hFind, &findData));
        FindClose(hFind);
        names->size = count;
        paths->size = count;
        kinds->size = count;
    } else {
        /* 失败时立即取走原因（同handleListDir：FindFirstFileW只写GetLastError） */
        req->errorNumber = errnoFromWindowsError(GetLastError());
    }
    free(pattern);
    free(prefix);
    *req->resultStringArray = names;
    *req->resultStringArray2 = paths;
    *req->resultUint8Array = kinds;
    req->done = 1;
}

static void handleLseek(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    /* 失败上报（见.ai_changes/0.1/214二.14）：置errorNumber，入口据此抛异常
       （CPython的os.lseek对无效描述符抛OSError(EBADF)、对负位置抛EINVAL）。
       result槽位仍是旧口径的-1。位置自241轮起按int64写回（见.ai_changes/0.1/
       240.txt二.5）：_lseeki64本就是64位，旧实现把它截成int32。 */
    long long position = _lseeki64(req->fd, req->offset, req->whence);
    if (position < 0) {
        /* 失败时立即取走errno（见.ai_changes/0.1/209二.6） */
        req->errorNumber = errno;
        *req->resultInt64 = -1;
    } else {
        *req->resultInt64 = (viola$lang$int64)position;
    }
    req->done = 1;
}

static void handleMakedirs(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    wchar_t *path = toWide(req->path);
    /* 自顶向下逐级创建目录：mkdir只创建最后一段，故必须按"从最短的前缀到
       完整路径"的顺序调用。原先自底向上（从最长的前缀到最短）并把每一层
       截断后的前缀都建一次，除最后的短前缀外都会被父目录不存在而拒绝——
       实测makedirs("x/a/b")只建出"x"（见.ai_changes/0.1/200）。
       失败上报（见.ai_changes/0.1/209二.6，口径同CPython的os.makedirs）：
       只记最后一段（叶目录）的失败——中间各级已存在是正常的（"C:"这类盘符
       前缀更是不可能建出来）；叶目录的mkdir失败后若该路径确实已是目录
       （如makedirs("a/b")而"a/b"已存在）则仍算成功、不上报。 */
    size_t len = wcslen(path);
    if (len == 0) {
        /* 空路径：下面的循环从i=1开始，对空串一次都不执行，原先因此静默"成功"；
           CPython的os.makedirs("")抛FileNotFoundError（见.ai_changes/0.1/209二.6）。
           紧随其后的"已是目录"复核也不会放行它（_wstat64(L"")失败）。 */
        req->errorNumber = ENOENT;
    }
    /* 分配走OOM助手：紧随其后memcpy写入，无回退（见.ai_changes/0.1/207五.2） */
    wchar_t *tmp = (wchar_t *)viola$mallocArray(len + 1, sizeof(wchar_t));
    memcpy(tmp, path, sizeof(wchar_t) * (len + 1));
    for (size_t i = 1; i <= len; i++) {
        if (tmp[i] == L'\\' || tmp[i] == L'/' || tmp[i] == L'\0') {
            wchar_t saved = tmp[i];
            tmp[i] = L'\0';
            if (_wmkdir(tmp) != 0 && i == len) {
                req->errorNumber = errno;
            }
            tmp[i] = saved;
        }
    }
    if (req->errorNumber != 0) {
        struct _stat64 st;
        if (_wstat64(path, &st) == 0 && (st.st_mode & _S_IFDIR) != 0) {
            /* 目标已是目录：成功（CPython的makedirs("a/b")在"a/b"已存在时不抛） */
            req->errorNumber = 0;
        }
    }
    free(tmp);
    free(path);
    req->done = 1;
}

static void handleMkdir(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    wchar_t *wide = toWide(req->path);
    if (_wmkdir(wide) != 0) {
        /* 已存在（EEXIST）或父目录不存在（ENOENT）等都上报（见.ai_changes/0.1/209二.6） */
        req->errorNumber = errno;
    }
    free(wide);
    req->done = 1;
}

static void handleOpen(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    wchar_t *wide = toWide(req->path);
    int flags = _O_BINARY;
    if ((req->flags & 0x2) != 0) {
        flags |= _O_RDWR;
    } else if ((req->flags & 0x1) != 0) {
        flags |= _O_WRONLY;
    } else {
        flags |= _O_RDONLY;
    }
    if ((req->flags & 0x40) != 0) {
        flags |= _O_CREAT;
    }
    if ((req->flags & 0x80) != 0) {
        flags |= _O_EXCL;
    }
    if ((req->flags & 0x200) != 0) {
        flags |= _O_TRUNC;
    }
    if ((req->flags & 0x400) != 0) {
        flags |= _O_APPEND;
    }
    if ((req->flags & 0x80000) != 0) { /* O_CLOEXEC -> _O_NOINHERIT */
        flags |= _O_NOINHERIT;
    }
    int pmode = 0;
    if ((req->mode & 0x100) != 0) {
        pmode |= _S_IREAD;
    }
    if ((req->mode & 0x80) != 0) {
        pmode |= _S_IWRITE;
    }
    int fd = _wopen(wide, flags, pmode);
    if (fd < 0) {
        /* 失败时立即取走errno（见.ai_changes/0.1/209二.6、213二.5） */
        req->errorNumber = errno;
    }
    *req->resultInt = fd;
    free(wide);
    req->done = 1;
}

static void handlePipe(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    int fds[2];
    if (_pipe(fds, 256, _O_BINARY) == 0) {
        *req->resultInt = fds[0];
        *req->resultInt2 = fds[1];
    } else {
        /* 失败上报（见.ai_changes/0.1/214二.14）：置errorNumber，入口据此抛异常
           （CPython的os.pipe在描述符耗尽等情况下抛OSError）。
           两个槽位仍是旧口径的-1。 */
        req->errorNumber = errno;
        *req->resultInt = -1;
        *req->resultInt2 = -1;
    }
    req->done = 1;
}

static void handlePopen(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    wchar_t *command = toWide(req->path);
    wchar_t *mode = toWide(req->data);
    /* 访问方向按模式串的首字符（"r"只读、"w"只写，见.ai_changes/0.1/207五.3）：
       mode在下面即被释放，故先取出 */
    viola$lang$int32 modeChar = (viola$lang$int32)(unsigned char)(mode != NULL ? mode[0] : L'r');
    FILE *fp = _wpopen(command, mode);
    /* 失败即抛（见.ai_changes/0.1/247的D2）：改前popen失败只写NULL、不置
       errorNumber，调用方拿到空句柄、第一次使用时才报"null receiver"。
       模式非法在入口已按CPython的ValueError拒绝；这里只剩管道创建失败
       （资源不足等），按本模块的errno口径上报。 */
    int popenError = fp == NULL ? (errno != 0 ? errno : EINVAL) : 0;
    free(command);
    free(mode);
    if (fp != NULL) {
        /* 管道的换行不做转换（见.ai_changes/0.1/206一）：模式串由调用方给出
           （如os_test的"r"），这里在包装之后把描述符置为二进制。 */
        _setmode(_fileno(fp), _O_BINARY);
    }
    if (fp == NULL) {
        req->errorNumber = popenError;
        *req->resultFile = NULL;
    } else {
        /* 分配走OOM助手：紧随其后逐个写入字段，无回退（见.ai_changes/0.1/207五.2） */
        viola$io$file *f = (viola$io$file *)viola$malloc(sizeof(viola$io$file));
        f->$refCount = 1;
        f->$parent = NULL;
        f->$$vtable = NULL;
        f->fp = fp;
        f->isPopen = 1;
        /* 管道按调用方给出的模式串定方向（见.ai_changes/0.1/207五.3） */
        f->readable = modeChar == 'r';
        f->writable = modeChar != 'r';
        f->modeChar = modeChar;
        /* popen没有encoding参数：文本读写按UTF-8（surrogateescape），与
           io.open的默认值一致；暂无增量解码的待续字节 */
        f->encoding = VIOLA_ENCODING_UTF8;
        f->pendingLength = 0;
        f->pendingBytes = 0;
        *req->resultFile = f;
    }
    req->done = 1;
}

/* os.read：每个读到的字节映射为一个码元（latin-1口径，见newStringFromBytes），
   与os.write的"每码元写一个字节"互为逆运算（见.ai_changes/0.1/206二）。
   读之前把标准流置为二进制（见.ai_changes/0.1/206一）：描述符可能是继承来的
   标准描述符，文本模式下会折叠"\r\n"、且把0x1A当文件结束符。 */
static void handleRead(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    viola$io$print$ensureBinaryStdio();
    size_t nbyte = req->nbyte;
    /* 分配走OOM助手：紧随其后_read写入（nbyte为0时也要有可读的1字节，
       故取nbyte>0?nbyte:1），无回退（见.ai_changes/0.1/207五.2） */
    unsigned char *buffer = (unsigned char *)viola$malloc(nbyte > 0 ? nbyte : 1);
    /* count按INT_MAX截断（CPython 3.14.7实测：2GB+的文件上os.read(fd, 2^31+11)
       与os.read(fd, 2^32)返回的字节数都是INT_MAX、位置也只前移INT_MAX，即CPython
       在Windows上按min(length, INT_MAX)调_read、**不分块续读**）。CRT的_read对
       count > INT_MAX直接给EINVAL且一个字节都不读（位置不动），原先把nbyte原样
       传下去，于是这类请求报出假的"Invalid argument"。缓冲区仍按nbyte分配：
       与CPython同形（按请求长度建结果对象、只读min(length, INT_MAX)）。 */
    size_t readCount = nbyte > 0x7FFFFFFFu ? 0x7FFFFFFFu : nbyte;
    int readSize = _read(req->fd, buffer, (unsigned int)readCount);
    if (readSize < 0) {
        /* 失败上报（见.ai_changes/0.1/214二.14）：置errorNumber，入口据此抛异常
           （CPython的os.read对无效描述符抛OSError(EBADF)——**长度0也一样**，
           实测CRT的_read(-1, buf, 0)给EBADF、CPython在此不特判长度）。
           result槽位仍是旧口径的空串（部分读到的数据不交给调用方，
           口径同io.read，见.ai_changes/0.1/213二.4）。 */
        req->errorNumber = errno;
        readSize = 0;
    }
    *req->resultString = newStringFromBytes(buffer, (size_t)readSize);
    free(buffer);
    req->done = 1;
}

/* Windows的重解析点数据（ntifs.h的REPARSE_DATA_BUFFER）。zig自带的MinGW头文件里
   没有这个结构体（winioctl.h只给了FSCTL_GET_REPARSE_POINT，winnt.h给了
   IO_REPARSE_TAG_*与SYMLINK_FLAG_RELATIVE），故按ntifs.h的布局自带一份。
   PathBuffer在缓冲区内的偏移是16：ReparseTag(4)+ReparseDataLength(2)+
   Reserved(2)+四个USHORT（symlink再多一个ULONG Flags）。 */
typedef struct {
    ULONG ReparseTag;
    USHORT ReparseDataLength;
    USHORT Reserved;
    union {
        struct {
            USHORT SubstituteNameOffset;
            USHORT SubstituteNameLength;
            USHORT PrintNameOffset;
            USHORT PrintNameLength;
            ULONG Flags;
            WCHAR PathBuffer[1];
        } SymbolicLinkReparseBuffer;
        struct {
            USHORT SubstituteNameOffset;
            USHORT SubstituteNameLength;
            USHORT PrintNameOffset;
            USHORT PrintNameLength;
            WCHAR PathBuffer[1];
        } MountPointReparseBuffer;
    };
} viola$os$ReparseDataBuffer;

/* 重解析点的target（UTF-16码元，count个）→ Viola字符串。唯一的改写：开头的NT
   对象名前缀"\??\"（4个码元）换成Win32 verbatim前缀"\\?\"（长度不变，故逐码元
   照抄后只动第2个码元）。这正是CPython 3.14.7的口径（见.ai_changes/0.1/215的实测：
   junction的substitute name是"\??\C:\..."时os.readlink返回"\\?\C:\..."；手工把
   substitute name写成"C:\..."的junction则原样返回、不加前缀）。其余码元逐个照抄，
   口径同handleGetCwd（viola字符串按UTF-16码元计长，每个码元2字节）。 */
static viola$lang$string *newStringFromReparseTarget(const wchar_t *name, size_t count) {
    /* 分配走OOM助手：紧随其后逐个写入字段，无回退（见.ai_changes/0.1/207五.2） */
    viola$lang$string *s = (viola$lang$string *)viola$malloc(sizeof(viola$lang$string));
    s->$refCount = 1;
    s->$parent = NULL;
    s->$$vtable = (viola$lang$ptr)&viola$lang$type$string$$tag;
    s->$dataStatic = 0;
    s->length = (viola$lang$uint64)count;
    if (count > 0) {
        s->data = (viola$lang$uint16 *)viola$mallocArray(count, sizeof(viola$lang$uint16));
        for (size_t i = 0; i < count; i++) {
            s->data[i] = (viola$lang$uint16)name[i];
        }
        if (count >= 4 && name[0] == L'\\' && name[1] == L'?' && name[2] == L'?' &&
            name[3] == L'\\') {
            s->data[1] = (viola$lang$uint16)L'\\';
        }
    } else {
        s->data = NULL;
    }
    return s;
}

/* Windows的readlink（见.ai_changes/0.1/215）：CPython 3.14.7在该平台上**有**真实实现，
   改前本请求注册到handleUnsupported——静默给空串、恒不抛，属"静默失败"。
   实测口径（本机CPython 3.14.7，四个形状见报告）：
     · 缺失路径 -> FileNotFoundError，errno=ENOENT（WinError 2）；
     · 普通文件/普通目录（不是重解析点）-> OSError(EINVAL)（WinError 4390
       ERROR_NOT_A_REPARSE_POINT）；
     · 权限不足 -> PermissionError，errno=EACCES（WinError 5）；
     · 是重解析点但tag不是SYMLINK/MOUNT_POINT（如WindowsApps下的app-exec link，
       tag=0x8000001B）-> CPython抛ValueError("not a symbolic link")，本库没有
       ValueError可抛，按家族口径折成EINVAL的可捕获异常（见报告）。
   返回值：重解析点的**substitute name**（NT形式），不是print name——CPython刻意
   如此（bpo-40654/issue#87123：print name"不是文件系统协议强制的、经常缺失"），
   本库照做。Junction（tag=MOUNT_POINT）与符号链接（tag=SYMLINK）走同一套取值。
   打开时用FILE_FLAG_OPEN_REPARSE_POINT（打开链接**本身**而不是它的目标）+0访问
   权限+全共享（与CPython一致；实测这四个形状的成败与错误码都对得上）。 */
static void handleReadlink(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    wchar_t *wide = toWide(req->path);
    viola$lang$string *result = viola$lang$string$fromCharString("");
    HANDLE h = CreateFileW(wide, 0,
                           FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, NULL,
                           OPEN_EXISTING,
                           FILE_FLAG_OPEN_REPARSE_POINT | FILE_FLAG_BACKUP_SEMANTICS, NULL);
    free(wide);
    if (h == INVALID_HANDLE_VALUE) {
        /* CreateFileW只写GetLastError（实测：缺失路径给2=ERROR_FILE_NOT_FOUND、
           权限不足给5=ERROR_ACCESS_DENIED、空路径给3=ERROR_PATH_NOT_FOUND），
           故走errnoFromWindowsError（空路径与缺失路径都归到ENOENT，与CPython
           抛FileNotFoundError一致）。 */
        req->errorNumber = errnoFromWindowsError(GetLastError());
    } else {
        /* MAXIMUM_REPARSE_DATA_BUFFER_SIZE（winnt.h给的16KB上限）缓冲：重解析点
           数据的最大长度，一次读全（CPython同样按这个上限分配）。 */
        unsigned char buffer[MAXIMUM_REPARSE_DATA_BUFFER_SIZE];
        DWORD returned = 0;
        if (!DeviceIoControl(h, FSCTL_GET_REPARSE_POINT, NULL, 0, buffer, sizeof(buffer),
                             &returned, NULL)) {
            /* 实测：普通文件、普通目录都给ERROR_NOT_A_REPARSE_POINT(4390)。 */
            DWORD code = GetLastError();
            req->errorNumber =
                code == ERROR_NOT_A_REPARSE_POINT ? EINVAL : errnoFromWindowsError(code);
        } else if (returned < 16) {
            /* 连头部都放不下：数据不可用，按"不是重解析点"同一口径报EINVAL */
            req->errorNumber = EINVAL;
        } else {
            viola$os$ReparseDataBuffer *data = (viola$os$ReparseDataBuffer *)buffer;
            const char *bytes = NULL;
            size_t offset = 0;
            size_t length = 0;
            if (data->ReparseTag == IO_REPARSE_TAG_SYMLINK) {
                bytes = (const char *)data->SymbolicLinkReparseBuffer.PathBuffer;
                offset = data->SymbolicLinkReparseBuffer.SubstituteNameOffset;
                length = data->SymbolicLinkReparseBuffer.SubstituteNameLength;
            } else if (data->ReparseTag == IO_REPARSE_TAG_MOUNT_POINT) {
                bytes = (const char *)data->MountPointReparseBuffer.PathBuffer;
                offset = data->MountPointReparseBuffer.SubstituteNameOffset;
                length = data->MountPointReparseBuffer.SubstituteNameLength;
            } else {
                /* 其它tag（app-exec link等）：CPython抛ValueError，本库折成EINVAL */
                req->errorNumber = EINVAL;
            }
            /* 边界检查：substitute name必须整段落在DeviceIoControl给出的数据里
               （PathBuffer在缓冲区内的偏移是16），长度必须是偶数（UTF-16码元） */
            if (req->errorNumber == 0 &&
                (length % sizeof(wchar_t) != 0 || offset + length > (size_t)returned - 16)) {
                req->errorNumber = EINVAL;
            }
            if (req->errorNumber == 0) {
                result = newStringFromReparseTarget((const wchar_t *)(bytes + offset),
                                                    length / sizeof(wchar_t));
            }
        }
        CloseHandle(h);
    }
    *req->resultString = result;
    req->done = 1;
}

static void handleRemove(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    wchar_t *wide = toWide(req->path);
    if (_wremove(wide) != 0) {
        /* 失败时立即取走errno（见.ai_changes/0.1/209二.6）。本处理器同时供
           viola$os$remove与viola$os$unlink使用，两者都检查errorNumber并
           上报（unlink原先静默，自213二.5起与remove一致）。 */
        int removeError = errno;
        /* **重解析点目录**（目录联接/目录符号链接）走RemoveDirectoryW回退
           （见.ai_changes/0.1/245五·F4）：_wremove对任何目录恒失败（CPython的
           os.remove在Windows上同样是DeleteFileW失败后回退RemoveDirectoryW，
           实测对junction成功且目标不受影响）。只在该形状回退——普通目录仍按
           EACCES上报（CPython对普通目录的remove也是PermissionError(13)），
           文件重解析点（符号链接文件）_wremove本来就能删。 */
        DWORD attrs = GetFileAttributesW(wide);
        if (removeError == EACCES && attrs != INVALID_FILE_ATTRIBUTES
                && (attrs & FILE_ATTRIBUTE_DIRECTORY) != 0
                && (attrs & FILE_ATTRIBUTE_REPARSE_POINT) != 0
                && RemoveDirectoryW(wide)) {
            req->errorNumber = 0;
        } else {
            req->errorNumber = removeError;
        }
    }
    free(wide);
    req->done = 1;
}

/* 递归删除空目录：先删叶目录，再自底向上逐级删除父目录，遇到非空目录
   （删除失败）即停止（os.vla第170行"递归删除空目录（自底向上，遇到非空目录
   停止）"，语义同Python的os.removedirs）。
   原先从最后一个分隔符处截断后rmdir，叶目录本身不删：不带尾随分隔符时
   整个调用没有任何效果（见.ai_changes/0.1/204五）。
   删除失败自213二.5起不再静默：叶目录删除失败时把errno交给入口上报
   （CPython的os.removedirs对叶目录的rmdir失败同样抛OSError）；上溯父目录
   时的失败仍按"遇到非空目录即停止"静默break（CPython的removedirs把那一段
   放在try/except里），空路径按ENOENT上报（CPython的removedirs("")也抛
   FileNotFoundError）。 */
static void handleRemovedirs(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    wchar_t *path = toWide(req->path);
    size_t len = wcslen(path);
    /* 去掉尾随分隔符：Windows的RemoveDirectory不接受尾随分隔符，而
       "a/b/"与"a/b"指同一目录，两种写法应等价（根目录除外） */
    while (len > 0 && (path[len - 1] == L'\\' || path[len - 1] == L'/')) {
        if (len == 1 || (len == 3 && path[1] == L':')) {
            break;
        }
        path[--len] = L'\0';
    }
    if (len == 0) {
        req->errorNumber = ENOENT;
    }
    /* 叶目录删除失败（不存在或非空）时不再上溯父目录 */
    if (len > 0 && _wrmdir(path) == 0) {
        /* 分配走OOM助手：紧随其后memcpy写入，无回退（见.ai_changes/0.1/207五.2） */
        wchar_t *tmp = (wchar_t *)viola$mallocArray(len + 1, sizeof(wchar_t));
        memcpy(tmp, path, sizeof(wchar_t) * (len + 1));
        /* 连续分隔符（`a\\b`）按一个看待：原先逐个分隔符往前截断，遇到`\\`时
           先得到以分隔符结尾的前缀（_wrmdir不接受尾随分隔符而失败）、真正的
           父目录从未被尝试——`removedirs("...\\rd2\\\\a\\\\b")`因而留下`rd2`，
           与CPython（其内部用dirname，会折叠连续分隔符）不一致（见开发疑问
           记录265五·D49）。截断时把整段连续分隔符一并折叠。 */
        size_t i = len;
        while (i > 0) {
            if (tmp[i - 1] != L'\\' && tmp[i - 1] != L'/') {
                i--;
                continue;
            }
            size_t j = i - 1;
            while (j > 0 && (tmp[j - 1] == L'\\' || tmp[j - 1] == L'/')) {
                j--;
            }
            tmp[j] = L'\0';
            /* 已无剩余路径分量（如根目录"\""）或到达驱动器根（如"C:"）即停止 */
            if (j == 0 || tmp[j - 1] == L':') {
                break;
            }
            if (_wrmdir(tmp) != 0) {
                break;
            }
            i = j;
        }
        free(tmp);
    } else if (len > 0) {
        /* 叶目录删除失败（不存在或非空等）：把errno交给入口上报 */
        req->errorNumber = errno;
    }
    free(path);
    req->done = 1;
}

static void handleRename(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    wchar_t *oldPath = toWide(req->path);
    wchar_t *newPath = toWide(req->path2);
    if (_wrename(oldPath, newPath) != 0) {
        /* 失败时立即取走errno（见.ai_changes/0.1/209二.6） */
        req->errorNumber = errno;
    }
    free(oldPath);
    free(newPath);
    req->done = 1;
}

/* os.replace（第267轮新增，见.ai_changes/0.1/266.txt二.9的答复"可以"）：
   与rename的区别是**目标已存在时静默替换**（CPython的os.replace口径：
   目标存在且是文件就替换、目标是目录则失败）。CRT的_wrename在目标存在时
   恒失败，故改用MoveFileExW + MOVEFILE_REPLACE_EXISTING（CPython的Windows
   实现同样如此）。MoveFileExW只写GetLastError、不写errno，故走
   errnoFromWindowsError；失败时立即取走错误码（errno是线程局部的）。 */
static void handleReplace(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    wchar_t *oldPath = toWide(req->path);
    wchar_t *newPath = toWide(req->path2);
    if (!MoveFileExW(oldPath, newPath, MOVEFILE_REPLACE_EXISTING)) {
        req->errorNumber = errnoFromWindowsError(GetLastError());
    }
    free(oldPath);
    free(newPath);
    req->done = 1;
}

/* renames搬运成功后打扫源路径留下的空目录链（自225轮起；与CPython的
   os.renames逐条对齐：CPython在rename成功后调用removedirs(dirname(old))，
   其内部先rmdir该目录、成功才继续自底向上删各级空的父目录，任何一步失败
   都静默停止——renames把整个removedirs放在try/except OSError里，故本函数
   不上报任何失败）。path是可变缓冲区，函数只在调用期间临时截断、返回前还原。
   len为要处理的前缀长度；先把"tail"（最后一个分隔符之后的部分）切出来：
   tail为空（路径以分隔符结尾、或压根没有分隔符）即不做打扫，与CPython的
   `if head and tail:`一致；再要求head非空（"C:"这类驱动器前缀不算）。 */
static void pruneRenamedSourceW(wchar_t *path, size_t len) {
    if (len == 0 || path[len - 1] == L'\\' || path[len - 1] == L'/') {
        return;
    }
    size_t headEnd = len;
    while (headEnd > 0 && path[headEnd - 1] != L'\\' && path[headEnd - 1] != L'/') {
        headEnd--;
    }
    while (headEnd > 0 && (path[headEnd - 1] == L'\\' || path[headEnd - 1] == L'/')) {
        headEnd--;
    }
    /* head为空，或只剩驱动器根（"C:"/"C:\"）时不再上溯 */
    if (headEnd == 0 || (headEnd == 2 && path[1] == L':')) {
        return;
    }
    wchar_t saved = path[headEnd];
    path[headEnd] = L'\0';
    if (_wrmdir(path) != 0) {
        path[headEnd] = saved;
        return;
    }
    path[headEnd] = saved;
    pruneRenamedSourceW(path, headEnd);
}

static void handleRenames(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    wchar_t *oldPath = toWide(req->path);
    wchar_t *newPath = toWide(req->path2);
    /* 确保目标各级父目录存在（语义同Python的os.renames）：必须自顶向下创建，
       父目录先建好、子目录才建得出来。原先自底向上_wmkdir（先建最深的父目录），
       目标路径上缺多级目录时一级都建不出来，重命名随之失败
       （见.ai_changes/0.1/205）。已存在时_wmkdir失败，按sq约定忽略。 */
    size_t len = wcslen(newPath);
    /* 分配走OOM助手：紧随其后memcpy写入，无回退（见.ai_changes/0.1/207五.2） */
    wchar_t *tmp = (wchar_t *)viola$mallocArray(len + 1, sizeof(wchar_t));
    memcpy(tmp, newPath, sizeof(wchar_t) * (len + 1));
    for (size_t i = 1; i < len; i++) {
        if (tmp[i] == L'\\' || tmp[i] == L'/') {
            /* 跳过盘符前缀"C:"自身（"C:"指该盘的当前目录，不是可创建的目录） */
            if (i == 2 && tmp[1] == L':') {
                continue;
            }
            wchar_t saved = tmp[i];
            tmp[i] = L'\0';
            _wmkdir(tmp);
            tmp[i] = saved;
        }
    }
    /* 失败不再静默（见.ai_changes/0.1/212第5条）：原先丢弃_wrename的返回值，
       源不存在时renames只把目标各级父目录建出来、静默返回，调用方以为已经搬完
       （CPython的os.renames抛FileNotFoundError）。 */
    if (_wrename(oldPath, newPath) != 0) {
        req->errorNumber = errno;
    } else {
        /* 与CPython的os.renames一致（见pruneRenamedSourceW的注释；自225轮起）：
           搬运成功后打扫源路径留下的空目录链，失败一律静默 */
        pruneRenamedSourceW(oldPath, wcslen(oldPath));
    }
    free(tmp);
    free(oldPath);
    free(newPath);
    req->done = 1;
}

static void handleRmdir(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    wchar_t *wide = toWide(req->path);
    if (_wrmdir(wide) != 0) {
        /* 不存在（ENOENT）与非空（ENOTEMPTY）都上报（见.ai_changes/0.1/209二.6） */
        req->errorNumber = errno;
    }
    free(wide);
    req->done = 1;
}

/* 递归删除目录树（viola.os.rmtree，见.ai_changes/0.1/226二.15；CPython的对位是
   shutil.rmtree，不在os里）。与只删空目录链的handleRemovedirs不同：这里删的
   是**整棵树**，自底向上——先删目录里的每一项（子目录先递归、其余DeleteFileW），
   最后RemoveDirectoryW删目录本身。失败时的口径：
     · 只读项：DeleteFileW/RemoveDirectoryW都在ERROR_ACCESS_DENIED上失败 ->
       EACCES（PermissionError语义）。这与CPython一致——shutil.rmtree在Windows上
       **不**清除只读属性（实测3.14.7：目录里有只读文件时抛
       PermissionError(errno=13, winerror=5)，目录留在原地）；
     · 重解析点（符号链接/junction）：**不**递归进入（否则会删掉目标的内容），
       按DeleteFileW当作一项删掉（同CPython的entry.is_dir(follow_symlinks=False)
       分支：链接本身被unlink）；
   ignoreErrors为true时跳过失败的项继续删（同shutil的ignore_errors：错误被忽略、
   遍历继续），返回0；否则返回第一个失败的errno。 */
static int removeTreeW(const wchar_t *dir, viola$lang$bool ignoreErrors) {
    size_t dirLen = wcslen(dir);
    /* pattern = "<dir>\\*"：分配走OOM助手，随后逐个写入，无回退
       （见.ai_changes/0.1/207五.2） */
    wchar_t *pattern = (wchar_t *)viola$mallocArray(dirLen + 3, sizeof(wchar_t));
    memcpy(pattern, dir, sizeof(wchar_t) * dirLen);
    pattern[dirLen] = L'\\';
    pattern[dirLen + 1] = L'*';
    pattern[dirLen + 2] = L'\0';
    int result = 0;
    WIN32_FIND_DATAW data;
    HANDLE handle = FindFirstFileW(pattern, &data);
    free(pattern);
    if (handle != INVALID_HANDLE_VALUE) {
        do {
            if (wcscmp(data.cFileName, L".") == 0 || wcscmp(data.cFileName, L"..") == 0) {
                continue;
            }
            size_t nameLen = wcslen(data.cFileName);
            wchar_t *child = (wchar_t *)viola$mallocArray(dirLen + nameLen + 2, sizeof(wchar_t));
            memcpy(child, dir, sizeof(wchar_t) * dirLen);
            child[dirLen] = L'\\';
            memcpy(child + dirLen + 1, data.cFileName, sizeof(wchar_t) * (nameLen + 1));
            int childError = 0;
            if ((data.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) != 0 &&
                (data.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) == 0) {
                childError = removeTreeW(child, ignoreErrors);
            } else if ((data.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) != 0) {
                /* 重解析点**目录**（目录联接/目录符号链接）：删链接本身
                   （DeleteFileW对目录恒失败，CPython的os.unlink同样回退
                   RemoveDirectoryW），**不递归进目标**——递归会删掉链接指向
                   的目录内容（见.ai_changes/0.1/245五·F5：改前整棵树删不掉、
                   报Permission denied） */
                if (!RemoveDirectoryW(child)) {
                    childError = errnoFromWindowsError(GetLastError());
                }
            } else if (!DeleteFileW(child)) {
                childError = errnoFromWindowsError(GetLastError());
            }
            free(child);
            if (childError != 0 && !ignoreErrors) {
                result = childError;
                break;
            }
        } while (FindNextFileW(handle, &data));
        FindClose(handle);
    } else {
        /* 空目录在FindFirstFileW上给ERROR_FILE_NOT_FOUND，属正常（下面照样删目录
           本身）；其余失败（如无权限列目录）按错误记下。注意ignoreErrors时也
           记下——入口不上报，但"跳过并继续"的语义对整棵子树一样成立。 */
        DWORD code = GetLastError();
        if (code != ERROR_FILE_NOT_FOUND && code != ERROR_NO_MORE_FILES) {
            result = errnoFromWindowsError(code);
        }
    }
    if (result == 0 && !RemoveDirectoryW(dir)) {
        result = errnoFromWindowsError(GetLastError());
    }
    return result;
}

static void handleRmtree(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    wchar_t *wide = toWide(req->path);
    DWORD attributes = GetFileAttributesW(wide);
    if (attributes == INVALID_FILE_ATTRIBUTES) {
        /* 缺失路径与空路径都归ENOENT（CPython的shutil.rmtree对空串抛
           FileNotFoundError(winerror=3)） */
        req->errorNumber = errnoFromWindowsError(GetLastError());
    } else if ((attributes & FILE_ATTRIBUTE_DIRECTORY) == 0) {
        /* CPython：os.scandir失败给NotADirectoryError(errno=20, winerror=267) */
        req->errorNumber = ENOTDIR;
    } else if ((attributes & FILE_ATTRIBUTE_REPARSE_POINT) != 0) {
        /* 顶层是符号链接/junction：CPython抛OSError("Cannot call rmtree on a
           symbolic link")（GH-46010，不带errno），这里用负数哨兵在本平台的
           errno之外表达它 */
        req->errorNumber = VIOLA_OS_ERROR_RMTREE_SYMLINK;
    } else {
        req->errorNumber = removeTreeW(wide, req->ignoreErrors);
    }
    free(wide);
    req->done = 1;
}

static void handleSymlink(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    wchar_t *target = toWide(req->path);
    wchar_t *link = toWide(req->path2);
    /* 与CPython的os.symlink同旗标：目标为目录时给SYMBOLIC_LINK_FLAG_DIRECTORY，
       并总是带SYMBOLIC_LINK_FLAG_ALLOW_UNPRIVILEGED_CREATE（"开发者模式"下不需要
       管理员权限即可建链接；CPython 3.8起同样这么做）。
       CreateSymbolicLinkW只写GetLastError、不写errno，故走errnoFromWindowsError。
       本机实测（Windows 11，未开开发者模式、非管理员）：正常形状全部给
       ERROR_PRIVILEGE_NOT_HELD(1314)，与CPython的
       `OSError: [WinError 1314] ...: 'dst' -> 'src'`同一来源；另两种形状先于
       权限先返回：dst的父目录缺失给3(ERROR_PATH_NOT_FOUND)、**空目标**给
       4392(ERROR_INVALID_REPARSE_DATA)——三者都与CPython 3.14.7逐码相同
       （差分测试p03的t5-empty-src就是这样发现4392要显式归EINVAL的）。 */
    DWORD flags = req->targetIsDirectory ? SYMBOLIC_LINK_FLAG_DIRECTORY : 0;
    flags |= SYMBOLIC_LINK_FLAG_ALLOW_UNPRIVILEGED_CREATE;
    if (!CreateSymbolicLinkW(link, target, flags)) {
        DWORD code = GetLastError();
        req->winError = (viola$lang$uint32)code;
        req->errorNumber = errnoFromWindowsError(code);
    }
    free(target);
    free(link);
    req->done = 1;
}

/* FILETIME（1601年起的100纳秒计数）→ Unix秒。与CPython的filetime_to_time_t
   同式：先减116444736000000000再整除10000000（正数截断即向下取整）。 */
static viola$lang$uint64 fileTimeToUnixSeconds(const FILETIME *ft) {
    unsigned long long ticks = ((unsigned long long)ft->dwHighDateTime << 32) |
                               (unsigned long long)ft->dwLowDateTime;
    long long seconds = ((long long)ticks - 116444736000000000LL) / 10000000LL;
    return (viola$lang$uint64)seconds;
}

/* Unix秒（本接口的atime/mtime是uint32）→ FILETIME，见上面fileTimeToUnixSeconds
   的反向与handleUtime：乘10000000（100纳秒）再加1601到1970之间的100纳秒数
   116444736000000000。uint32秒都在1970年之后，不会下溢。 */
static FILETIME unixSecondsToFileTime(viola$lang$uint32 seconds) {
    unsigned long long ticks =
        (unsigned long long)seconds * 10000000ULL + 116444736000000000ULL;
    FILETIME ft;
    ft.dwLowDateTime = (DWORD)(ticks & 0xFFFFFFFFULL);
    ft.dwHighDateTime = (DWORD)(ticks >> 32);
    return ft;
}

/* 路径最后一段的扩展名是否在"可执行后缀"名单里（.com/.exe/.bat/.cmd，大小写
   无关，只看最后一个点之后的部分）。CPython 3.13+在Windows上给st_mode补的
   三位执行位就按这个名单（实测3.14.7：notepad.exe=0o100777、a.txt=0o100666、
   f.msc与f.ps1=0o100666——这两个虽在PATHEXT里但不在名单里、f.exe.txt=0o100666
   说明只看最后一个点）。 */
static viola$lang$bool pathHasExecutableExtension(const wchar_t *wide) {
    const wchar_t *base = wide;
    for (const wchar_t *p = wide; *p != L'\0'; p++) {
        if (*p == L'\\' || *p == L'/') {
            base = p + 1;
        }
    }
    const wchar_t *dot = NULL;
    for (const wchar_t *p = base; *p != L'\0'; p++) {
        if (*p == L'.') {
            dot = p;
        }
    }
    if (dot == NULL || dot[1] == L'\0') {
        return false;
    }
    static const wchar_t *const executableExtensions[] = { L"com", L"exe", L"bat", L"cmd" };
    for (size_t i = 0; i < 4; i++) {
        if (_wcsicmp(dot + 1, executableExtensions[i]) == 0) {
            return true;
        }
    }
    return false;
}

/* Windows上按CPython的win32_xstat口径填充Stat（见.ai_changes/0.1/216，215.txt五.3
   的"lstat等同stat"与"目录st_size不同"两条结论）：
     · 打开用0访问权限+全共享+FILE_FLAG_BACKUP_SEMANTICS；followLink为false时
       再加FILE_FLAG_OPEN_REPARSE_POINT（打开链接**本身**而不是目标）——与
       CPython逐旗标一致。access=0是"别人独占打开着也能stat"的关键（实测：
       FILE_READ_ATTRIBUTES在这种情形下会以共享冲突失败，而CPython成功）；
     · st_dev/st_ino取FILE_ID_INFO的64位卷序列号与FileId低64位（见
       fillStatIdentity的说明）；
     · st_size取句柄给的nFileSize：目录也是这个值（实测C:\Windows=16384、
       新建目录=0，与CPython逐字节一致）；
     · st_mode：不follow且tag是IO_REPARSE_TAG_SYMLINK时恒为S_IFLNK|0777
       （junction的tag是MOUNT_POINT，**不**算链接——bpo-37834，CPython自家测试
       断言这一点）；否则目录为S_IFDIR|(只读?0555:0777)、普通文件为
       S_IFREG|(只读?0444:0666)再补可执行后缀的三位执行位（executableBits；
       fstat无路径可查后缀，故传false——CPython的fstat对notepad.exe也给
       S_IFREG|0666）；
     · st_atime/mtime/ctime分别取句柄的最后访问/最后写/创建时间——Windows的
       st_ctime就是创建时间（CPython同）；
     · st_nlink取nNumberOfLinks（文件与目录实测都是1）；st_uid/st_gid恒0。
   设备名与"\\\\.\\"/"\\\\?\\"命名空间路径（224二.7）：CPython的os.stat对
   "nul"/"CON"/conin$/conout$/"\\\\.\\C:"/"\\\\.\\PhysicalDrive0"都成功，本库改前
   是**假否定**（掩码0打不开"CON"，\\\\.\\C:这类句柄又给不出文件信息，于是落到
   _wstat64的ENOENT/EINVAL）。现在的口径（逐条对照实测，见报告里的表）：
     · 掩码0打不开时再按掩码GENERIC_READ探一次（与os/path.c的devicePathExists
       同一形状；控制台设备要求读权限，实测"CON"掩码0/掩码FILE_READ_ATTRIBUTES
       都给ERROR_INVALID_PARAMETER(87)、GENERIC_READ能开）；
     · GetFileType为CHAR（nul/CON/conin$/conout$等）→ st_mode=S_IFCHR，其余字段
       全0——CPython实测os.stat("nul")为mode=0o20000、size=0、mtime=0.0（这类
       句柄上GetFileInformationByHandle给ERROR_INVALID_FUNCTION(1)）；
     · GetFileType非CHAR且非DISK（"\\\\.\\PIPE\\"是PIPE）→ 按该句柄的DIRECTORY
       属性给S_IFDIR（CPython实测mode=0o40000），其余字段全0（CPython同样给0，
       不是把ticks=0换算成秒）；
     · DISK但GetFileInformationByHandle失败（卷句柄"\\\\.\\C:"/"\\\\?\\C:"、物理
       驱动器"\\\\.\\PhysicalDrive0"）→ st_mode=S_IFBLK，其余字段全0（CPython
       实测mode=0o60000、size=0、mtime=0.0）。
   失败时**保留CRT的errno形状**：句柄打不开时先用_wstat64取errno（"把文件当
   目录用"、过长路径等被CRT折叠成ENOENT的形状识别refinePathError依赖它，见
   .ai_changes/0.1/212二.9）；只有当_wstat64说"路径存在"而句柄打不开时才用Win32
   错误码——junction指向文件时的stat(跟随)正是这一形状（CreateFileW给
   267=ERROR_DIRECTORY，CPython同样给ENOTDIR，见报告）。两次CreateFileW都失败
   时用**第一次**（掩码0）的错误码上报，保持改前的errno形状不变。
   返回true表示*s已填好；false表示*errorNumber是errno。 */
static viola$lang$bool statFromHandle(const wchar_t *wide, viola$lang$bool followLink,
                                      viola$lang$bool executableBits,
                                      viola$os$Stat *s, int *errorNumber) {
    DWORD openFlags = FILE_FLAG_BACKUP_SEMANTICS;
    if (!followLink) {
        openFlags |= FILE_FLAG_OPEN_REPARSE_POINT;
    }
    HANDLE h = CreateFileW(wide, 0, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                           NULL, OPEN_EXISTING, openFlags, NULL);
    DWORD firstError = h == INVALID_HANDLE_VALUE ? GetLastError() : 0;
    if (h == INVALID_HANDLE_VALUE) {
        /* 掩码0打不开：控制台设备（"CON"/"\\.\CON"）要读权限，掩码0与
           FILE_READ_ATTRIBUTES都给ERROR_INVALID_PARAMETER(87)（实测），
           故按devicePathExists同一形状再用GENERIC_READ探一次
           （CPython的os.stat("CON")成功，见.ai_changes/0.1/224二.7）。 */
        h = CreateFileW(wide, GENERIC_READ,
                        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                        NULL, OPEN_EXISTING, openFlags, NULL);
    }
    if (h == INVALID_HANDLE_VALUE) {
        struct _stat64 legacy;
        if (_wstat64(wide, &legacy) != 0) {
            /* CRT把"名字含非法字符"折叠成errno=ENOENT（GetLastError仍是
               ERROR_INVALID_NAME(123)，实测_wstat64("C:\zz<>b")：errno=2、
               LastError=123；而"目录缺失/把文件当目录用"给的是3、缺失文件给2）。
               CPython对这种形状给EINVAL（实测3.14.7：os.stat/os.lstat("C:\zz<>b")
               都是`OSError errno=22 winerror=123`），故按123改写；其余形状保持
               CRT给的errno（后续refinePathError再识别ENOTDIR/ENAMETOOLONG）。
               GetLastError在这里取是安全的：就在失败调用之后、同一线程内。 */
            *errorNumber = GetLastError() == ERROR_INVALID_NAME ? EINVAL : errno;
            return false;
        }
        /* 两次都打不开时用第一次（掩码0）的错误码：改前就是这个形状，
           保持既有errno不变（见上面的函数注释）。 */
        *errorNumber = errnoFromWindowsError(firstError);
        return false;
    }
    DWORD fileType = GetFileType(h);
    BY_HANDLE_FILE_INFORMATION info;
    viola$lang$bool haveInfo = GetFileInformationByHandle(h, &info) != 0;
    if (fileType != FILE_TYPE_DISK || !haveInfo) {
        /* 非磁盘设备，或磁盘设备但取不到文件信息（卷句柄/物理驱动器）：
           CPython同样只按句柄给类型位、其余字段全0（逐条实测见函数注释与报告）。
           这里不分"有没有info"分别返回，而是统一在下面按类型填值。 */
        s->st_uid = 0;
        s->st_gid = 0;
        s->st_nlink = 0;
        s->st_size = 0;
        s->st_atime = 0;
        s->st_mtime = 0;
        s->st_ctime = 0;
        s->st_ino = 0;
        s->st_dev = 0;
        if (fileType == FILE_TYPE_CHAR) {
            s->st_mode = (viola$lang$uint32)VIOLA_OS_S_IFCHR;
        } else if (fileType == FILE_TYPE_DISK) {
            /* 卷/物理驱动器：GetFileInformationByHandle给ERROR_INVALID_FUNCTION(1) */
            s->st_mode = (viola$lang$uint32)VIOLA_OS_S_IFBLK;
        } else if (haveInfo && (info.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) != 0) {
            /* "\\.\PIPE\"：管道命名空间的根，DIRECTORY属性 → CPython给S_IFDIR */
            s->st_mode = (viola$lang$uint32)_S_IFDIR;
        } else if (fileType == FILE_TYPE_PIPE) {
            /* 真实命名管道（fileType为FILE_TYPE_PIPE，实测"\\.\pipe"、
               "\\.\pipe\某名字"）：按POSIX口径给S_IFIFO（与CPython一致） */
            s->st_mode = (viola$lang$uint32)VIOLA_OS_S_IFIFO;
        } else {
            /* 未知句柄类型（FILE_TYPE_UNKNOWN，如"\\?\UNC"、"\\.\UNC"这类
               命名空间伪根）：CPython 3.14.7给的st_mode是0（无类型位），
               改前这里按"其余管道"一律给S_IFIFO，与CPython不一致
               （见.ai_changes/0.1/264五·D22，stdlib差分发现的唯一真实差异） */
            s->st_mode = 0;
        }
        CloseHandle(h);
        return true;
    }
    /* 属性与重解析点tag分开取：BY_HANDLE_FILE_INFORMATION里没有tag */
    DWORD attributes = info.dwFileAttributes;
    DWORD reparseTag = 0;
    FILE_ATTRIBUTE_TAG_INFO tagInfo;
    if (GetFileInformationByHandleEx(h, FileAttributeTagInfo, &tagInfo, sizeof(tagInfo))) {
        attributes = tagInfo.FileAttributes;
        reparseTag = tagInfo.ReparseTag;
    }
    viola$lang$bool isSymlink = !followLink &&
                                (attributes & FILE_ATTRIBUTE_REPARSE_POINT) != 0 &&
                                reparseTag == IO_REPARSE_TAG_SYMLINK;
    viola$lang$bool readOnly = (attributes & FILE_ATTRIBUTE_READONLY) != 0;
    if (isSymlink) {
        s->st_mode = (viola$lang$uint32)(VIOLA_OS_S_IFLNK | 0777);
    } else if ((attributes & FILE_ATTRIBUTE_DIRECTORY) != 0) {
        s->st_mode = (viola$lang$uint32)(_S_IFDIR | (readOnly ? 0555 : 0777));
    } else {
        viola$lang$uint32 mode = (viola$lang$uint32)_S_IFREG | (readOnly ? 0444u : 0666u);
        if (executableBits && pathHasExecutableExtension(wide)) {
            mode |= 0111u;
        }
        s->st_mode = mode;
    }
    s->st_uid = 0;
    s->st_gid = 0;
    s->st_nlink = (viola$lang$uint64)info.nNumberOfLinks;
    s->st_size = ((viola$lang$uint64)info.nFileSizeHigh << 32) |
                 (viola$lang$uint64)info.nFileSizeLow;
    s->st_atime = fileTimeToUnixSeconds(&info.ftLastAccessTime);
    s->st_mtime = fileTimeToUnixSeconds(&info.ftLastWriteTime);
    s->st_ctime = fileTimeToUnixSeconds(&info.ftCreationTime);
    /* st_dev/st_ino按Python口径（见fillStatIdentity） */
    s->st_ino = ((viola$lang$uint64)info.nFileIndexHigh << 32) |
                (viola$lang$uint64)info.nFileIndexLow;
    s->st_dev = (viola$lang$uint64)info.dwVolumeSerialNumber;
    FILE_ID_INFO fid;
    if (GetFileInformationByHandleEx(h, FileIdInfo, &fid, sizeof(fid))) {
        s->st_dev = (viola$lang$uint64)fid.VolumeSerialNumber;
        unsigned long long index = 0;
        /* 取地址：MSVC把FileId声明成BYTE[16]、MinGW声明成FILE_ID_128结构体，
           两种声明下&fid.FileId都是这16字节的首地址 */
        memcpy(&index, &fid.FileId, sizeof(index));
        s->st_ino = (viola$lang$uint64)index;
    }
    CloseHandle(h);
    return true;
}

static void handleStat(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    viola$os$Stat *s = newStat();
    wchar_t *wide = toWide(req->path);
    int error = 0;
    /* Windows上stat/lstat走同一处理器（见.ai_changes/0.1/210五.22的同口径上报），
       跟随与否由入口给出的req->followLink决定：stat为true（解析重解析点，
       取目标的身份/大小/时间），lstat为false（取链接本身，符号链接的st_mode
       置S_IFLNK——改前Windows上两者逐字节相同，见.ai_changes/0.1/216）。 */
    if (!statFromHandle(wide, req->followLink, true, s, &error)) {
        req->errorNumber = error;
    }
    free(wide);
    *req->resultStat = s;
    req->done = 1;
}

static void handleStatVfs(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    viola$os$StatVFS *s = newStatVFS();
    wchar_t *wide = toWide(req->path);
    ULARGE_INTEGER freeBytesAvail;
    ULARGE_INTEGER totalBytes;
    ULARGE_INTEGER totalFreeBytes;
    if (GetDiskFreeSpaceExW(wide, &freeBytesAvail, &totalBytes, &totalFreeBytes)) {
        s->f_bsize = 1;
        s->f_frsize = 1;
        s->f_blocks = (viola$lang$uint64)totalBytes.QuadPart;
        s->f_bfree = (viola$lang$uint64)totalFreeBytes.QuadPart;
        s->f_bavail = (viola$lang$uint64)freeBytesAvail.QuadPart;
        s->f_namemax = 260;
    } else {
        /* 失败时立即取走原因（见.ai_changes/0.1/213二.5）：GetDiskFreeSpaceExW
           只写GetLastError、不写errno，故走errnoFromWindowsError。原先失败
           静默返回全零StatVFS，调用方无从与"容量为0"区分。 */
        req->errorNumber = errnoFromWindowsError(GetLastError());
    }
    free(wide);
    *req->resultStatVFS = s;
    req->done = 1;
}

/* Windows版os.truncate（路径版，见.ai_changes/0.1/216——215.txt五.3"其余结论"的
   第1条：改前本库没有这个接口，而CPython两边都有）。
   实测CPython 3.14.7**逐形状反推出来的路线**（见报告的truncate对照表；
   对照探针：cp_probe/p15_truncate.py、p16_open_ftruncate.py、p18_fingerprint.py
   与cp_probe/truncprobe4.c、truncprobe5.c）：
     · 打开既不是_wopen（对空路径/目录带尾分隔符给EACCES，CPython给ENOENT）
       也不走"CreateFileW + SetFileInformationByHandle"（对NUL设备给EACCES=EIO，
       CPython给成功），而是
       CreateFileW(GENERIC_WRITE, 共享全给, OPEN_EXISTING, 属性0)
       + _open_osfhandle + _chsize_s —— 与os.open(O_RDWR)逐形状一致
       （p16确认两者形状表**完全相同**，含分隔符敏感的两格：
        "目录\\"->ENOENT、"目录/"->EACCES）；
     · 错误码走CPython的PC/errmap.h：ERROR_DIRECTORY(267)->EINVAL（与
       stat/listdir路线不同，那条路上CPython自己给ENOTDIR，见errnoFromWindowsError）；
     · 负长度：**先打开、成功则什么都不做**（实测os.truncate(缺失,-1)给ENOENT、
       os.truncate(目录,-1)给EACCES、os.truncate(普通文件,-1)成功且文件大小不变；
       POSIX相反：truncate(2)给EINVAL）；
     · 2**63及以上：CPython在Python层就给OverflowError（本库是int64参数，
       调用方传不进来）；
     · 内嵌NUL：ValueError，入口rejectNulPath已按可捕获异常上报。
   注：Windows与POSIX的形状表不同（目录：这里EACCES、那边EISDIR；负长度：
   这里无操作、那边EINVAL），与CPython两个平台各自的形状一致。 */
static void handleTruncate(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    wchar_t *wide = toWide(req->path);
    HANDLE handle = CreateFileW(wide, GENERIC_WRITE,
                                FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                                NULL, OPEN_EXISTING, 0, NULL);
    free(wide);
    if (handle == INVALID_HANDLE_VALUE) {
        DWORD code = GetLastError();
        /* ERROR_DIRECTORY在CPython的errmap.h里归EINVAL（本库的
           errnoFromWindowsError把它归ENOTDIR，那是stat/listdir路线的口径） */
        req->errorNumber = code == ERROR_DIRECTORY ? EINVAL : errnoFromWindowsError(code);
        req->done = 1;
        return;
    }
    int fd = _open_osfhandle((intptr_t)handle, _O_BINARY);
    if (fd < 0) {
        /* 失败时立即取走errno（见.ai_changes/0.1/209二.6） */
        req->errorNumber = errno;
        CloseHandle(handle);
        req->done = 1;
        return;
    }
    if (req->length >= 0) {
        /* 负长度是"打开后什么都不做"：_chsize_s对负值给EINVAL（实测），
           而CPython这一格是成功。_chsize_s返回errno（不写errno），
           与CPython的os.ftruncate同一口径。_close会一并关掉句柄。 */
        errno_t rc = _chsize_s(fd, (long long)req->length);
        if (rc != 0) {
            req->errorNumber = (int)rc;
        }
    }
    _close(fd);
    req->done = 1;
}

static void handleTtyname(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    (void)req;
    *req->resultString = viola$lang$string$fromCharString("");
    req->done = 1;
}

static void handleUtime(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    wchar_t *wide = toWide(req->path);
    HANDLE handle;
    FILETIME atime;
    FILETIME mtime;
    /* 用CreateFileW + SetFileTime给路径设时间戳（与CPython同口径，见开发疑问
       记录242五·D1）：CRT的_wutime按"写权限"打开路径，对**目录**一律失败
       （实测Permission denied），而CPython可以给目录设时间戳。FILE_WRITE_ATTRIBUTES
       是设时间戳所需的最小权限，FILE_FLAG_BACKUP_SEMANTICS让目录也能被打开
       （备份语义；CPython同样用它）。 */
    handle = CreateFileW(wide, FILE_WRITE_ATTRIBUTES,
                         FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                         NULL, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, NULL);
    if (handle == INVALID_HANDLE_VALUE) {
        /* CreateFileW只写GetLastError（缺失路径给ERROR_FILE_NOT_FOUND），
           故走errnoFromWindowsError（与其它Win32接口同一口径） */
        req->errorNumber = errnoFromWindowsError(GetLastError());
        free(wide);
        req->done = 1;
        return;
    }
    mtime = unixSecondsToFileTime(req->mtime);
    atime = unixSecondsToFileTime(req->atime);
    if (!SetFileTime(handle, NULL, &atime, &mtime)) {
        req->errorNumber = errnoFromWindowsError(GetLastError());
    }
    CloseHandle(handle);
    free(wide);
    req->done = 1;
}

static void handleWrite(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    /* 描述符可能是继承来的标准描述符（文本模式）：本语言的I/O一律按字节口径
       （见.ai_changes/0.1/206一、二） */
    viola$io$print$ensureBinaryStdio();
    *req->resultU32 = writeStringAsBytes(req->fd, req->data, &req->errorNumber);
    req->done = 1;
}

/* Windows上不支持的操作：静默忽略或返回约定值 */
static void handleNoop(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    req->done = 1;
}

static void handleUnsupported(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    if (req->resultInt != NULL) {
        *req->resultInt = -1;
    }
    if (req->resultBool != NULL) {
        *req->resultBool = false;
    }
    if (req->resultString != NULL) {
        *req->resultString = viola$lang$string$fromCharString("");
    }
    if (req->resultStat != NULL) {
        *req->resultStat = newStat();
    }
    if (req->resultStatVFS != NULL) {
        *req->resultStatVFS = newStatVFS();
    }
    req->done = 1;
}

#else /* POSIX */

/* POSIX侧errno不折叠：ENOENT/ENOTDIR/ENAMETOOLONG由内核直接给出，无需识别
   （与Windows分支的同名函数同签名，见.ai_changes/0.1/212二.9）。 */
static int refinePathError(const viola$lang$string *path, int errorNumber,
                           viola$lang$bool targetMustBeDir,
                           viola$lang$bool trailingSeparatorIsNotDir) {
    (void)path;
    (void)targetMustBeDir;
    (void)trailingSeparatorIsNotDir;
    return errorNumber;
}

static void handleAccess(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char *utf8 = viola$lang$string$toCharString(req->path);
    *req->resultBool = access(utf8, (int)req->mode) == 0;
    free(utf8);
    req->done = 1;
}

static void handleChdir(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char *utf8 = viola$lang$string$toCharString(req->path);
    /* 失败不再静默（见.ai_changes/0.1/212二.22）；与_WIN32分支保持一致 */
    if (chdir(utf8) != 0) {
        req->errorNumber = errno;
    }
    free(utf8);
    req->done = 1;
}

static void handleChflags(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char *utf8 = viola$lang$string$toCharString(req->path);
    /* chflags/lchflags是BSD/macOS的文件标志接口，glibc没有声明它（见.ai_changes/0.1/
       213二.15的平台移植性一节）：Linux上按"不支持即no-op"处理——与Windows上
       这两个请求注册到handleNoop同一口径（CPython在Linux上根本没有os.chflags）。
       不加这段的话gcc 15把隐式声明当error（-Wimplicit-function-declaration），
       整个运行库在WSL上编不过。 */
#if defined(__linux__)
    (void)utf8;
#else
    chflags(utf8, (unsigned int)req->flags);
#endif
    free(utf8);
    req->done = 1;
}

static void handleChmod(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char *utf8 = viola$lang$string$toCharString(req->path);
    if (chmod(utf8, (mode_t)req->mode) != 0) {
        /* 失败时立即取走errno（见.ai_changes/0.1/209二.6）；与_WIN32分支保持一致 */
        req->errorNumber = errno;
    }
    free(utf8);
    req->done = 1;
}

static void handleChown(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char *utf8 = viola$lang$string$toCharString(req->path);
    /* 失败上报（见.ai_changes/0.1/214二.14）：改前丢弃返回值（glibc的__wur属性
       因此给-Wunused-result告警），路径不存在时静默"成功"（CPython的os.chown
       抛FileNotFoundError）。Windows上本请求注册的是handleNoop，不经此路径。 */
    if (chown(utf8, (uid_t)req->uid, (gid_t)req->gid) != 0) {
        req->errorNumber = errno;
    }
    free(utf8);
    req->done = 1;
}

static void handleChroot(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char *utf8 = viola$lang$string$toCharString(req->path);
    /* 失败上报（见.ai_changes/0.1/214二.14）：同handleChown（CPython的os.chroot
       对缺失路径抛FileNotFoundError；权限不足时抛EPERM）。 */
    if (chroot(utf8) != 0) {
        req->errorNumber = errno;
    }
    free(utf8);
    req->done = 1;
}

static void handleClose(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    if (close(req->fd) != 0) {
        /* 失败时立即取走errno（见.ai_changes/0.1/209二.6、213二.5） */
        req->errorNumber = errno;
    }
    req->done = 1;
}

static void handleCloseRange(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    /* 上界**不含**（CPython的os.closerange(fd_low, fd_high)关闭
       [fd_low, fd_high)），理由同Windows分支的说明（.ai_changes/0.1/258五·258.8）。 */
    for (viola$lang$int32 fd = req->fd; fd < req->fd2; fd++) {
        close(fd);
    }
    req->done = 1;
}

static void handleDup(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    int fd = dup(req->fd);
    if (fd < 0) {
        /* 失败时立即取走errno（见.ai_changes/0.1/209二.6、213二.5） */
        req->errorNumber = errno;
        *req->resultInt = -1;
    } else {
        *req->resultInt = fd;
    }
    req->done = 1;
}

static void handleDup2(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    /* 失败上报（见.ai_changes/0.1/214二.14）：改前不看返回值，无效描述符静默给-1
       （CPython的os.dup2抛OSError(EBADF)）。POSIX的dup2成功时返回**新编号**
       （即第二个实参），失败给-1，故直接落槽即可。 */
    int fd = dup2(req->fd, req->fd2);
    *req->resultInt = fd;
    if (fd < 0) {
        req->errorNumber = errno;
    }
    req->done = 1;
}

static void handleFchdir(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    if (fchdir(req->fd) != 0) {
        /* 失败时立即取走errno（见.ai_changes/0.1/209二.6、213二.5） */
        req->errorNumber = errno;
    }
    req->done = 1;
}

static void handleFchmod(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    /* 失败上报（见.ai_changes/0.1/214二.14）：改前丢弃返回值，无效描述符静默
       "成功"（CPython的os.fchmod(999)抛OSError(EBADF)）。 */
    if (fchmod(req->fd, (mode_t)req->mode) != 0) {
        req->errorNumber = errno;
    }
    req->done = 1;
}

static void handleFchown(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    /* 失败上报（见.ai_changes/0.1/214二.14）：同handleFchmod（glibc的__wur属性
       原先给-Wunused-result告警；CPython的os.fchown(999)抛OSError(EBADF)）。 */
    if (fchown(req->fd, (uid_t)req->uid, (gid_t)req->gid) != 0) {
        req->errorNumber = errno;
    }
    req->done = 1;
}

static void handleFdatasync(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    /* 失败上报（见.ai_changes/0.1/214二.14）：改前丢弃返回值，无效描述符静默
       "成功"（CPython的os.fdatasync(999)抛OSError(EBADF)）。 */
#ifdef __linux__
    if (fdatasync(req->fd) != 0) {
        req->errorNumber = errno;
    }
#else
    if (fsync(req->fd) != 0) {
        req->errorNumber = errno;
    }
#endif
    req->done = 1;
}

static void handleFdopen(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    /* 包装模式由入口按请求的mode算好（见parseFdopenMode，.ai_changes/0.1/52二.7） */
    viola$os$FdopenMode mode;
    char crtMode[4];
    FILE *fp;
    /* 入口已校验并解析过mode，此处按下发字段还原（见OsRequest的说明） */
    mode.primary = (char)req->fdopenPrimary;
    mode.plus = req->fdopenPlus != 0;
    mode.append = req->fdopenAppend != 0;
    mode.readable = mode.primary == 'r' || mode.plus;
    mode.writable = mode.primary != 'r' || mode.plus;
    fdopenCrtMode(&mode, crtMode);
    errno = 0;
    fp = fdopen(req->fd, crtMode);
    if (fp == NULL) {
        /* 回退只为**取得可用的FILE***：glibc的fdopen会校验mode与描述符权限的
           兼容性（实测O_RDONLY描述符上"wb"/"r+b"失败EINVAL），而CPython直接
           在描述符上建FileIO、不校验——请求'w'包装只读描述符会成功、写时才报
           EBADF。故按老实现的三串依次再试，方向仍取自请求的mode（见下），
           底层流允许的操作由实际描述符权限决定，失败在read/write时按errno上报。
           "w"/"a"回退不会截断文件（fdopen从不截断，见.ai_changes/0.1/206四）。 */
        fp = fdopen(req->fd, "r+b");
    }
    if (fp == NULL) {
        fp = fdopen(req->fd, "rb");
    }
    if (fp == NULL) {
        fp = fdopen(req->fd, "wb");
    }
    if (fp != NULL && mode.append) {
        /* 'a'/'a+'：读写位置置于文件末尾（CPython实测tell()=10、read()为空）。
           glibc对"a+"的读位置在开头（对"ab"在末尾），故统一显式seek。 */
        fseek(fp, 0, SEEK_END);
    }
    if (fp == NULL) {
        /* 失败即抛（见.ai_changes/0.1/247的D1）：无效/已关闭的描述符在这里
           以NULL返回、errno=EBADF；入口据errorNumber上报OSError。
           改前只写NULL，失败被推迟到第一次使用时的"null receiver"异常。 */
        req->errorNumber = errno != 0 ? errno : EBADF;
        *req->resultFile = NULL;
    } else {
        /* 分配走OOM助手：紧随其后逐个写入字段，无回退（见.ai_changes/0.1/207五.2） */
        viola$io$file *f = (viola$io$file *)viola$malloc(sizeof(viola$io$file));
        f->$refCount = 1;
        f->$parent = NULL;
        f->$$vtable = NULL;
        f->fp = fp;
        f->isPopen = 0;
        /* 读写方向按**请求的mode**设置（同Windows侧，见.ai_changes/0.1/52二.7）。 */
        f->readable = mode.readable;
        f->writable = mode.writable;
        f->modeChar = (viola$lang$int32)(unsigned char)mode.primary;
        /* fdopen没有encoding参数：文本读写按UTF-8（surrogateescape），与
           io.open的默认值一致；暂无增量解码的待续字节 */
        f->encoding = VIOLA_ENCODING_UTF8;
        f->pendingLength = 0;
        f->pendingBytes = 0;
        *req->resultFile = f;
    }
    req->done = 1;
}

static void handleFpathconf(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    /* errno==0是"成功"的判据：POSIX允许fpathconf对"该变量无限制"返回-1而
       **不改errno**，故只有当errno非0时才算失败（见.ai_changes/0.1/214二.14；
       CPython对无效name抛OSError(EINVAL)、对无效描述符抛EBADF）。
       失败时置errorNumber，入口据此抛异常；result槽位仍是旧口径的-1。 */
    errno = 0;
    long result = fpathconf(req->fd, req->name);
    if (errno != 0) {
        req->errorNumber = errno;
        *req->resultInt = -1;
    } else {
        *req->resultInt = (viola$lang$int32)result;
    }
    req->done = 1;
}

static void handleFstat(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    viola$os$Stat *s = newStat();
    struct stat st;
    if (fstat(req->fd, &st) == 0) {
        s->st_mode = (viola$lang$uint32)st.st_mode;
        s->st_ino = (viola$lang$uint64)st.st_ino;
        s->st_dev = (viola$lang$uint64)st.st_dev;
        s->st_nlink = (viola$lang$uint64)st.st_nlink;
        s->st_uid = (viola$lang$uint32)st.st_uid;
        s->st_gid = (viola$lang$uint32)st.st_gid;
        s->st_size = (viola$lang$uint64)st.st_size;
        s->st_atime = STAT_ATIME_SEC(st);
        s->st_mtime = STAT_MTIME_SEC(st);
        s->st_ctime = STAT_CTIME_SEC(st);
    } else {
        /* 失败时立即取走errno（见.ai_changes/0.1/209二.6、213二.5）：原先失败
           静默返回全零Stat，调用方无从与"空文件"区分。 */
        req->errorNumber = errno;
    }
    *req->resultStat = s;
    req->done = 1;
}

static void handleFtruncate(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    /* 长度自241轮起是int64（见.ai_changes/0.1/240.txt二.5）：off_t保证为64位
       （本文件开头的_FILE_OFFSET_BITS=64），旧实现把uint32直接交给ftruncate、
       >4GB的截断无法表达。 */
    if (ftruncate(req->fd, (off_t)req->size) != 0) {
        /* 失败时立即取走errno（见.ai_changes/0.1/209二.6、213二.5） */
        req->errorNumber = errno;
    }
    req->done = 1;
}

static void handleGetCwd(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char buffer[PATH_MAX];
    if (getcwd(buffer, sizeof(buffer)) != NULL) {
        *req->resultString = viola$lang$string$fromCharString(buffer);
    } else {
        /* 失败时立即取走errno（见.ai_changes/0.1/209二.6、213二.5）：原先失败
           静默返回空串，调用方无从与"当前目录是空串"区分。 */
        req->errorNumber = errno;
        *req->resultString = viola$lang$string$fromCharString("");
    }
    req->done = 1;
}

static void handleIsatty(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    *req->resultBool = isatty(req->fd) != 0;
    req->done = 1;
}

static void handleLchflags(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char *utf8 = viola$lang$string$toCharString(req->path);
    /* 同handleChflags：glibc没有lchflags，Linux上按no-op处理 */
#if defined(__linux__)
    (void)utf8;
#else
    lchflags(utf8, (unsigned int)req->flags);
#endif
    free(utf8);
    req->done = 1;
}

static void handleLchmod(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char *utf8 = viola$lang$string$toCharString(req->path);
    /* 失败上报（见.ai_changes/0.1/214二.14）：**Linux上按"本平台不支持"上报**
       （errorNumber=ENOTSUP），入口据此抛带"(not supported on this platform)"
       的可捕获异常。理由：CPython在Linux上根本没有os.lchmod（AttributeError），
       glibc也没有可用的lchmod——原先走的fchmodat(AT_SYMLINK_NOFOLLOW)在
       Linux上并不可靠（内核的fchmodat不支持AT_SYMLINK_NOFOLLOW，glibc只能
       模拟或给ENOTSUP），且这个调用原先丢弃返回值、连-Wunused-result都要报
       （glibc给fchmodat加了__wur）。用户裁定"尽量统一为抛出"，故这里不保留
       "静默no-op"，而是明确地抛——本库的声明必须保留以覆盖macOS/BSD。
       其余POSIX（BSD/macOS）上lchmod是真实接口，按errno上报。 */
#ifdef __linux__
    (void)utf8;
    req->errorNumber = ENOTSUP;
#else
    if (lchmod(utf8, (mode_t)req->mode) != 0) {
        req->errorNumber = errno;
    }
#endif
    free(utf8);
    req->done = 1;
}

static void handleLchown(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char *utf8 = viola$lang$string$toCharString(req->path);
    /* 失败上报（见.ai_changes/0.1/214二.14）：改前丢弃返回值（glibc的__wur属性
       原先给-Wunused-result告警），路径不存在时静默"成功"（CPython的
       os.lchown抛FileNotFoundError）。 */
    if (lchown(utf8, (uid_t)req->uid, (gid_t)req->gid) != 0) {
        req->errorNumber = errno;
    }
    free(utf8);
    req->done = 1;
}

static void handleLink(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char *oldPath = viola$lang$string$toCharString(req->path);
    char *newPath = viola$lang$string$toCharString(req->path2);
    /* 失败不再静默（见.ai_changes/0.1/212第5条）；与_WIN32分支保持一致 */
    if (link(oldPath, newPath) != 0) {
        req->errorNumber = errno;
    }
    free(oldPath);
    free(newPath);
    req->done = 1;
}

static void handleListDir(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    viola$lang$string$$array *arr = newEmptyStringArray();
    char *utf8 = viola$lang$string$toCharString(req->path);
    DIR *dir = opendir(utf8);
    free(utf8);
    if (dir != NULL) {
        viola$lang$uint64 capacity = 0;
        viola$lang$uint64 count = 0;
        struct dirent *entry;
        while ((entry = readdir(dir)) != NULL) {
            if (strcmp(entry->d_name, ".") == 0 || strcmp(entry->d_name, "..") == 0) {
                continue;
            }
            if (count >= capacity) {
                capacity = capacity == 0 ? 8 : capacity * 2;
                /* 扩容无回退（随后即写入arr->data[count]），见.ai_changes/0.1/207五.2 */
                arr->data = (viola$lang$string **)viola$realloc(
                    arr->data, sizeof(viola$lang$string *) * (size_t)capacity);
            }
            arr->data[count++] = viola$lang$string$fromCharString(entry->d_name);
        }
        closedir(dir);
        arr->size = count;
    } else {
        /* 失败时立即取走errno（见.ai_changes/0.1/212第5条）；与_WIN32分支保持一致 */
        req->errorNumber = errno;
    }
    *req->resultStringArray = arr;
    req->done = 1;
}

/* scandir的POSIX处理器（见.ai_changes/0.1/269）：一次取齐名字、完整路径与类型位，
   类型位优先用dirent的d_type（与CPython的DirEntry同一路径——目录/普通文件/
   符号链接都不需要再stat）：
     · DT_DIR/DT_REG：目录位/文件位直接给；
     · DT_LNK：链接位=1；"目录/文件"位按**跟随链接**用stat(2)查一次（悬空链接
       stat失败，两位都保持0，与CPython实测一致）；
     · DT_UNKNOWN（文件系统不给类型，如个别虚拟文件系统）：退回lstat(2)判别，
       符号链接同样再stat一次取跟随后的位；lstat失败（枚举到但随即被删的竞态）
       给0——CPython的DirEntry.is_dir()/is_file()对"stat不到"同样给False；
     · 其余d_type（DT_FIFO/DT_SOCK等）：两位都是0，与CPython一致（fifo的
       is_dir()/is_file()都是False）。
   完整路径的拼接规则与CPython的posixpath.join一致：末尾不是'/'就补一个。 */
static void handleScandir(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    viola$lang$string$$array *names = newEmptyStringArray();
    viola$lang$string$$array *paths = newEmptyStringArray();
    viola$lang$uint8$$array *kinds = newEmptyUint8Array();
    char *prefix = viola$lang$string$toCharString(req->path);
    size_t prefixLen = prefix != NULL ? strlen(prefix) : 0;
    /* 空路径：opendir("")给ENOENT，与CPython的os.scandir("")一致（errno在
       opendir失败时取走） */
    DIR *dir = opendir(prefix != NULL ? prefix : "");
    if (dir != NULL) {
        int needSep = prefixLen > 0 && prefix[prefixLen - 1] != '/';
        viola$lang$uint64 capacity = 0;
        viola$lang$uint64 count = 0;
        struct dirent *entry;
        while ((entry = readdir(dir)) != NULL) {
            if (strcmp(entry->d_name, ".") == 0 || strcmp(entry->d_name, "..") == 0) {
                continue;
            }
            size_t nameLen = strlen(entry->d_name);
            if (count >= capacity) {
                capacity = capacity == 0 ? 8 : capacity * 2;
                /* 扩容无回退（随后即写入三个数组的第count项），见.ai_changes/0.1/207五.2 */
                names->data = (viola$lang$string **)viola$realloc(
                    names->data, sizeof(viola$lang$string *) * (size_t)capacity);
                paths->data = (viola$lang$string **)viola$realloc(
                    paths->data, sizeof(viola$lang$string *) * (size_t)capacity);
                kinds->data = (viola$lang$uint8 *)viola$realloc(
                    kinds->data, sizeof(viola$lang$uint8) * (size_t)capacity);
            }
            /* 完整路径：prefix + (needSep ? "/" : "") + name（join规则） */
            size_t fullLen = prefixLen + (size_t)needSep + nameLen;
            /* 分配走OOM助手：紧随其后逐字节写入，无回退（见.ai_changes/0.1/207五.2） */
            char *full = (char *)viola$mallocArray(fullLen + 1, sizeof(char));
            memcpy(full, prefix, prefixLen);
            if (needSep) {
                full[prefixLen] = '/';
            }
            memcpy(full + prefixLen + (size_t)needSep, entry->d_name, nameLen);
            full[fullLen] = '\0';
            /* 类型位（见函数头注释）：1=目录 2=普通文件 4=符号链接 */
            viola$lang$uint8 kind = 0;
            unsigned char dtype = entry->d_type;
            if (dtype == DT_DIR) {
                kind = 1;
            } else if (dtype == DT_REG) {
                kind = 2;
            } else if (dtype == DT_LNK) {
                struct stat st;
                kind = 4;
                if (stat(full, &st) == 0) {
                    if (S_ISDIR(st.st_mode)) {
                        kind |= 1;
                    } else if (S_ISREG(st.st_mode)) {
                        kind |= 2;
                    }
                }
            } else {
                /* DT_UNKNOWN与特殊类型：lstat判别（见函数头注释） */
                struct stat lst;
                if (lstat(full, &lst) == 0) {
                    if (S_ISLNK(lst.st_mode)) {
                        struct stat st;
                        kind = 4;
                        if (stat(full, &st) == 0) {
                            if (S_ISDIR(st.st_mode)) {
                                kind |= 1;
                            } else if (S_ISREG(st.st_mode)) {
                                kind |= 2;
                            }
                        }
                    } else if (S_ISDIR(lst.st_mode)) {
                        kind = 1;
                    } else if (S_ISREG(lst.st_mode)) {
                        kind = 2;
                    }
                }
            }
            names->data[count] = viola$lang$string$fromCharString(entry->d_name);
            /* 完整路径同时是DirEntry.path（按UTF-8转内部串，与listdir同口径） */
            paths->data[count] = viola$lang$string$fromCharString(full);
            free(full);
            kinds->data[count] = kind;
            count++;
        }
        closedir(dir);
        names->size = count;
        paths->size = count;
        kinds->size = count;
    } else {
        /* 失败时立即取走errno（见.ai_changes/0.1/212第5条）；与listdir同口径 */
        req->errorNumber = errno;
    }
    free(prefix);
    *req->resultStringArray = names;
    *req->resultStringArray2 = paths;
    *req->resultUint8Array = kinds;
    req->done = 1;
}

static void handleLseek(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    /* 失败上报（见.ai_changes/0.1/214二.14）：同Windows侧（无效描述符EBADF、
       负位置EINVAL），result槽位仍是旧口径的-1。偏移与位置自241轮起是int64
       （见.ai_changes/0.1/240.txt二.5）：off_t保证为64位（本文件开头的
       _FILE_OFFSET_BITS=64），旧实现把位置截成int32写回。 */
    off_t position = lseek(req->fd, (off_t)req->offset, req->whence);
    if (position < 0) {
        req->errorNumber = errno;
        *req->resultInt64 = -1;
    } else {
        *req->resultInt64 = (viola$lang$int64)position;
    }
    req->done = 1;
}

static void handleLstat(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    viola$os$Stat *s = newStat();
    char *utf8 = viola$lang$string$toCharString(req->path);
    struct stat st;
    if (lstat(utf8, &st) != 0) {
        /* 失败时立即取走errno（口径同handleStat，见.ai_changes/0.1/210五.22：
           lstat与stat同口径上报，不再静默返回全零Stat） */
        req->errorNumber = errno;
    } else {
        s->st_mode = (viola$lang$uint32)st.st_mode;
        s->st_ino = (viola$lang$uint64)st.st_ino;
        s->st_dev = (viola$lang$uint64)st.st_dev;
        s->st_nlink = (viola$lang$uint64)st.st_nlink;
        s->st_uid = (viola$lang$uint32)st.st_uid;
        s->st_gid = (viola$lang$uint32)st.st_gid;
        s->st_size = (viola$lang$uint64)st.st_size;
        s->st_atime = STAT_ATIME_SEC(st);
        s->st_mtime = STAT_MTIME_SEC(st);
        s->st_ctime = STAT_CTIME_SEC(st);
    }
    free(utf8);
    *req->resultStat = s;
    req->done = 1;
}

static void handleMakedirs(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char *path = viola$lang$string$toCharString(req->path);
    /* 自顶向下逐级创建目录：mkdir只创建最后一段，故必须按"从最短的前缀到
       完整路径"的顺序调用（与Windows分支同理，见handleMakedirs的说明）。
       失败上报（见.ai_changes/0.1/209二.6，口径同CPython的os.makedirs）：
       只记最后一段（叶目录）的失败；叶目录的mkdir失败后若该路径确实已是
       目录（如makedirs("a/b")而"a/b"已存在）则仍算成功、不上报。 */
    size_t len = strlen(path);
    if (len == 0) {
        /* 空路径：同Windows分支——循环对空串一次都不执行，原先静默"成功"；
           CPython的os.makedirs("")抛FileNotFoundError（见.ai_changes/0.1/209二.6）。 */
        req->errorNumber = ENOENT;
    }
    /* 分配走OOM助手：紧随其后memcpy写入，无回退（见.ai_changes/0.1/207五.2） */
    char *tmp = (char *)viola$malloc(len + 1);
    memcpy(tmp, path, len + 1);
    for (size_t i = 1; i <= len; i++) {
        if (tmp[i] == '/' || tmp[i] == '\0') {
            char saved = tmp[i];
            tmp[i] = '\0';
            if (mkdir(tmp, (mode_t)req->mode) != 0 && i == len) {
                req->errorNumber = errno;
            }
            tmp[i] = saved;
        }
    }
    if (req->errorNumber != 0) {
        struct stat st;
        if (stat(path, &st) == 0 && S_ISDIR(st.st_mode)) {
            /* 目标已是目录：成功（CPython的makedirs("a/b")在"a/b"已存在时不抛） */
            req->errorNumber = 0;
        }
    }
    free(tmp);
    free(path);
    req->done = 1;
}

static void handleMkdir(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char *utf8 = viola$lang$string$toCharString(req->path);
    if (mkdir(utf8, (mode_t)req->mode) != 0) {
        /* 已存在（EEXIST）或父目录不存在（ENOENT）等都上报（见.ai_changes/0.1/209二.6） */
        req->errorNumber = errno;
    }
    free(utf8);
    req->done = 1;
}

static void handleMkfifo(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char *utf8 = viola$lang$string$toCharString(req->path);
    mkfifo(utf8, (mode_t)req->mode);
    free(utf8);
    req->done = 1;
}

static void handleMknod(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char *utf8 = viola$lang$string$toCharString(req->path);
    mknod(utf8, (mode_t)req->mode, (dev_t)req->dev);
    free(utf8);
    req->done = 1;
}

static void handleOpen(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char *utf8 = viola$lang$string$toCharString(req->path);
    int fd = open(utf8, (int)req->flags, (mode_t)req->mode);
    if (fd < 0) {
        /* 失败时立即取走errno（见.ai_changes/0.1/209二.6、213二.5）；与_WIN32分支
           保持一致。原先这里丢弃返回值：Windows上open失败会上报，而POSIX上
           仍静默返回-1（WSL实测发现，见报告"平台一致性"一节）。 */
        req->errorNumber = errno;
    }
    *req->resultInt = fd;
    free(utf8);
    req->done = 1;
}

static void handleOpenpty(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    *req->resultInt = -1;
#ifdef __linux__
    /* 失败上报（见.ai_changes/0.1/214二.14）：改前丢弃openpty的返回值、静默给-1
       （CPython的os.openpty失败时抛OSError）。result槽位仍是旧口径的-1。 */
    int master;
    int slave;
    if (openpty(&master, &slave, NULL, NULL, NULL) == 0) {
        close(slave);
        *req->resultInt = master;
    } else {
        req->errorNumber = errno;
    }
#else
    /* 非Linux的POSIX：本层未接openpty（BSD/macOS的声明在<util.h>里，本机无
       环境、**未实测**）。原先这里给-1、完全静默；按"尽量统一为抛出"改为
       明确上报"本平台不支持"（同lchmod在Linux上的口径）。 */
    req->errorNumber = ENOSYS;
#endif
    req->done = 1;
}

static void handlePathconf(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char *utf8 = viola$lang$string$toCharString(req->path);
    /* 判据同handleFpathconf（errno==0才算成功）；失败上报见.ai_changes/0.1/
       214二.14（CPython对无效name抛EINVAL、对缺失路径抛ENOENT）。 */
    errno = 0;
    long result = pathconf(utf8, req->name);
    if (errno != 0) {
        req->errorNumber = errno;
        *req->resultInt = -1;
    } else {
        *req->resultInt = (viola$lang$int32)result;
    }
    free(utf8);
    req->done = 1;
}

static void handlePipe(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    int fds[2];
    if (pipe(fds) == 0) {
        *req->resultInt = fds[0];
        *req->resultInt2 = fds[1];
    } else {
        /* 失败上报（见.ai_changes/0.1/214二.14）：同Windows侧 */
        req->errorNumber = errno;
        *req->resultInt = -1;
        *req->resultInt2 = -1;
    }
    req->done = 1;
}

static void handlePopen(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char *command = viola$lang$string$toCharString(req->path);
    char *mode = viola$lang$string$toCharString(req->data);
    /* 访问方向按模式串的首字符（"r"只读、"w"只写，见.ai_changes/0.1/207五.3）：
       mode在下面即被释放，故先取出 */
    viola$lang$int32 modeChar = (viola$lang$int32)(unsigned char)(mode != NULL ? mode[0] : 'r');
    FILE *fp = popen(command, mode);
    /* 失败即抛（同Windows侧，见.ai_changes/0.1/247的D2）：改前只写NULL、不置
       errorNumber；模式非法已在入口按CPython的ValueError拒绝。 */
    int popenError = fp == NULL ? (errno != 0 ? errno : EINVAL) : 0;
    free(command);
    free(mode);
    if (fp == NULL) {
        req->errorNumber = popenError;
        *req->resultFile = NULL;
    } else {
        /* 分配走OOM助手：紧随其后逐个写入字段，无回退（见.ai_changes/0.1/207五.2） */
        viola$io$file *f = (viola$io$file *)viola$malloc(sizeof(viola$io$file));
        f->$refCount = 1;
        f->$parent = NULL;
        f->$$vtable = NULL;
        f->fp = fp;
        f->isPopen = 1;
        /* 管道按调用方给出的模式串定方向（见.ai_changes/0.1/207五.3） */
        f->readable = modeChar == 'r';
        f->writable = modeChar != 'r';
        f->modeChar = modeChar;
        /* popen没有encoding参数：文本读写按UTF-8（surrogateescape），与
           io.open的默认值一致；暂无增量解码的待续字节 */
        f->encoding = VIOLA_ENCODING_UTF8;
        f->pendingLength = 0;
        f->pendingBytes = 0;
        *req->resultFile = f;
    }
    req->done = 1;
}

/* os.read：每个读到的字节映射为一个码元（latin-1口径，见newStringFromBytes），
   与os.write的"每码元写一个字节"互为逆运算（见.ai_changes/0.1/206二）。
   POSIX上没有文本模式，ensureBinaryStdio是空操作（见.ai_changes/0.1/206一）。 */
static void handleRead(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    viola$io$print$ensureBinaryStdio();
    size_t nbyte = req->nbyte;
    /* 分配走OOM助手：紧随其后read写入（nbyte为0时也要有可读的1字节，
       故取nbyte>0?nbyte:1），无回退（见.ai_changes/0.1/207五.2） */
    unsigned char *buffer = (unsigned char *)viola$malloc(nbyte > 0 ? nbyte : 1);
    ssize_t readSize = read(req->fd, buffer, nbyte);
    if (readSize < 0) {
        /* 失败上报（见.ai_changes/0.1/214二.14）：置errorNumber，入口据此抛异常。
           Linux上read(-1, buf, 0)同样给EBADF（实测），与CPython一致——
           CPython在此不特判长度。result槽位仍是旧口径的空串。 */
        req->errorNumber = errno;
        readSize = 0;
    }
    *req->resultString = newStringFromBytes(buffer, (size_t)readSize);
    free(buffer);
    req->done = 1;
}

static void handleReadlink(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char *utf8 = viola$lang$string$toCharString(req->path);
    char buffer[PATH_MAX];
    ssize_t len = readlink(utf8, buffer, sizeof(buffer) - 1);
    free(utf8);
    if (len < 0) {
        /* 失败上报（见.ai_changes/0.1/214二.14）：改前静默给空串，路径不存在时
           调用方无从与"符号链接目标为空"区分（CPython的os.readlink抛
           FileNotFoundError）。result槽位仍是旧口径的空串。注意路径**不是**
           符号链接时Linux给EINVAL（CPython同样抛OSError(EINVAL)）。 */
        req->errorNumber = errno;
        *req->resultString = viola$lang$string$fromCharString("");
    } else {
        buffer[len] = '\0';
        *req->resultString = viola$lang$string$fromCharString(buffer);
    }
    req->done = 1;
}

static void handleRemove(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char *utf8 = viola$lang$string$toCharString(req->path);
    /* unlink(2)而不是remove(3)（见.ai_changes/0.1/226二.10(d)）：C的remove(3)在
       POSIX上对空目录调用rmdir(2)、**真的会把空目录删掉**，而CPython的
       os.remove/os.unlink对目录一律抛IsADirectoryError（errno=21）——实测
       3.14.4：os.remove("空目录")/os.unlink("空目录")都是IsADirectoryError，
       两者在CPython里是同一个实现（os.unlink）。改用unlink(2)后目录一律给
       EISDIR（内核行为），文件与符号链接的语义不变（remove(3)对文件本来就
       等价于unlink(2)）；Windows侧改前改后都是_wremove、对目录恒失败
       （CRT给EACCES，CPython在Windows上给PermissionError(errno=13)，一致）。
       失败时立即取走errno（见.ai_changes/0.1/209二.6）。本处理器同时供
       viola$os$remove与viola$os$unlink使用，两者都检查errorNumber并
       上报（unlink原先静默，自213二.5起与remove一致）。 */
    if (unlink(utf8) != 0) {
        req->errorNumber = errno;
    }
    free(utf8);
    req->done = 1;
}

/* 递归删除空目录：先删叶目录，再自底向上逐级删除父目录，遇到非空目录
   （删除失败）即停止（os.vla第170行"递归删除空目录（自底向上，遇到非空目录
   停止）"，语义同Python的os.removedirs）。
   原先从最后一个分隔符处截断后rmdir，叶目录本身不删：不带尾随分隔符时
   整个调用没有任何效果（见.ai_changes/0.1/204五）。
   删除失败自213二.5起不再静默：叶目录删除失败时把errno交给入口上报
   （CPython的os.removedirs对叶目录的rmdir失败同样抛OSError）；上溯父目录
   时的失败仍按"遇到非空目录即停止"静默break（CPython的removedirs把那一段
   放在try/except里），空路径按ENOENT上报（CPython的removedirs("")也抛
   FileNotFoundError）。 */
static void handleRemovedirs(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char *path = viola$lang$string$toCharString(req->path);
    size_t len = strlen(path);
    /* 去掉尾随分隔符："a/b/"与"a/b"指同一目录，两种写法应等价（根目录除外） */
    while (len > 1 && path[len - 1] == '/') {
        path[--len] = '\0';
    }
    if (len == 0) {
        req->errorNumber = ENOENT;
    }
    /* 叶目录删除失败（不存在或非空）时不再上溯父目录 */
    if (len > 0 && rmdir(path) == 0) {
        /* 分配走OOM助手：紧随其后memcpy写入，无回退（见.ai_changes/0.1/207五.2） */
        char *tmp = (char *)viola$malloc(len + 1);
        memcpy(tmp, path, len + 1);
        /* 自底向上逐个删除父目录。连续分隔符（`a//b`）按一个看待：原先逐个
           分隔符往前截断，遇到`//`时先得到以分隔符结尾的前缀（rmdir可能成功）、
           再得到`a//`，真正的父目录`a`从未被尝试——`removedirs("...\\rd2\\\\a\\\\b")`
           因而留下`rd2`，与CPython（其内部用dirname，会折叠连续分隔符）不一致
           （见.ai_changes/0.1/265五·D49）。截断时把整段连续分隔符一并折叠。 */
        size_t i = len;
        while (i > 0) {
            if (tmp[i - 1] != '/') {
                i--;
                continue;
            }
            size_t j = i - 1;
            while (j > 0 && tmp[j - 1] == '/') {
                j--;
            }
            tmp[j] = '\0';
            /* 分隔符在首位时已无剩余路径分量（如根目录"/"）即停止 */
            if (j == 0) {
                break;
            }
            if (rmdir(tmp) != 0) {
                break;
            }
            i = j;
        }
        free(tmp);
    } else if (len > 0) {
        /* 叶目录删除失败（不存在或非空等）：把errno交给入口上报 */
        req->errorNumber = errno;
    }
    free(path);
    req->done = 1;
}

static void handleRename(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char *oldPath = viola$lang$string$toCharString(req->path);
    char *newPath = viola$lang$string$toCharString(req->path2);
    if (rename(oldPath, newPath) != 0) {
        /* 失败时立即取走errno（见.ai_changes/0.1/209二.6） */
        req->errorNumber = errno;
    }
    free(oldPath);
    free(newPath);
    req->done = 1;
}

/* os.replace（第267轮新增，见.ai_changes/0.1/266.txt二.9的答复"可以"）：
   POSIX的rename(2)本身就是"目标已存在时静默替换"的语义（同CPython的
   os.replace在POSIX上的实现），故与handleRename同一实现。 */
static void handleReplace(viola$lang$global_resource_manager$Request *base) {
    handleRename(base);
}

/* renames搬运成功后打扫源路径留下的空目录链（自225轮起；与CPython的
   os.renames逐条对齐：CPython在rename成功后调用removedirs(dirname(old))，
   其内部先rmdir该目录、成功才继续自底向上删各级空的父目录，任何一步失败
   都静默停止——renames把整个removedirs放在try/except OSError里，故本函数
   不上报任何失败）。path是可变缓冲区，函数只在调用期间临时截断、返回前还原。
   len为要处理的前缀长度；先把"tail"（最后一个分隔符之后的部分）切出来：
   tail为空（路径以分隔符结尾、或压根没有分隔符）即不做打扫，与CPython的
   `if head and tail:`一致；再要求head非空（"//"这类"根"不算，rmdir本也会失败）。 */
static void pruneRenamedSource(char *path, size_t len) {
    if (len == 0 || path[len - 1] == '/') {
        return;
    }
    size_t headEnd = len;
    while (headEnd > 0 && path[headEnd - 1] != '/') {
        headEnd--;
    }
    while (headEnd > 0 && path[headEnd - 1] == '/') {
        headEnd--;
    }
    if (headEnd == 0) {
        return;
    }
    char saved = path[headEnd];
    path[headEnd] = '\0';
    if (rmdir(path) != 0) {
        path[headEnd] = saved;
        return;
    }
    path[headEnd] = saved;
    pruneRenamedSource(path, headEnd);
}

static void handleRenames(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char *oldPath = viola$lang$string$toCharString(req->path);
    char *newPath = viola$lang$string$toCharString(req->path2);
    /* 确保目标各级父目录存在（语义同Python的os.renames）：自顶向下创建，
       原先自底向上mkdir，目标路径上缺多级目录时一级都建不出来
       （见.ai_changes/0.1/205）。已存在时mkdir失败，按sq约定忽略。 */
    size_t len = strlen(newPath);
    /* 分配走OOM助手：紧随其后memcpy写入，无回退（见.ai_changes/0.1/207五.2） */
    char *tmp = (char *)viola$malloc(len + 1);
    memcpy(tmp, newPath, len + 1);
    for (size_t i = 1; i < len; i++) {
        if (tmp[i] == '/') {
            char saved = tmp[i];
            tmp[i] = '\0';
            mkdir(tmp, 0777);
            tmp[i] = saved;
        }
    }
    /* 失败不再静默（见.ai_changes/0.1/212第5条）；与_WIN32分支保持一致 */
    if (rename(oldPath, newPath) != 0) {
        req->errorNumber = errno;
    } else {
        /* 与CPython的os.renames一致（见pruneRenamedSource的注释；自225轮起）：
           搬运成功后打扫源路径留下的空目录链，失败一律静默 */
        pruneRenamedSource(oldPath, strlen(oldPath));
    }
    free(tmp);
    free(oldPath);
    free(newPath);
    req->done = 1;
}

static void handleRmdir(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char *utf8 = viola$lang$string$toCharString(req->path);
    if (rmdir(utf8) != 0) {
        /* 不存在（ENOENT）与非空（ENOTEMPTY）都上报（见.ai_changes/0.1/209二.6） */
        req->errorNumber = errno;
    }
    free(utf8);
    req->done = 1;
}

/* 递归删除目录树（viola.os.rmtree，见.ai_changes/0.1/226二.15；CPython的对位是
   shutil.rmtree，不在os里）。与只删空目录链的handleRemovedirs不同：这里删的
   是**整棵树**，自底向上——先删目录里的每一项（子目录先递归、其余unlink(2)），
   最后rmdir(2)删目录本身。
   符号链接（含指向目录的）按"项"删掉、**不**跟随（与CPython的
   entry.is_dir(follow_symlinks=False)分支一致：链接本身被unlink，目标不动）。
   只读项在POSIX上照删（权限取决于父目录的写位，与CPython一致：实测3.14.4，
   目录里的0444文件与0555目录都能删干净）。
   ignoreErrors为true时跳过失败的项继续删（同shutil的ignore_errors：错误被忽略、
   遍历继续），返回0；否则返回第一个失败的errno。 */
static int removeTreePosix(const char *path, viola$lang$bool ignoreErrors) {
    DIR *dir = opendir(path);
    if (dir == NULL) {
        return errno;
    }
    size_t pathLen = strlen(path);
    viola$lang$bool needsSep = pathLen > 0 && path[pathLen - 1] != '/';
    int result = 0;
    struct dirent *entry;
    while ((entry = readdir(dir)) != NULL) {
        if (strcmp(entry->d_name, ".") == 0 || strcmp(entry->d_name, "..") == 0) {
            continue;
        }
        size_t nameLen = strlen(entry->d_name);
        /* child = "<path>/<name>"：分配走OOM助手，随后snprintf写入，无回退
           （见.ai_changes/0.1/207五.2） */
        size_t childLen = pathLen + (needsSep ? 1 : 0) + nameLen;
        char *child = (char *)viola$malloc(childLen + 1);
        if (needsSep) {
            snprintf(child, childLen + 1, "%s/%s", path, entry->d_name);
        } else {
            snprintf(child, childLen + 1, "%s%s", path, entry->d_name);
        }
        struct stat st;
        int childError = 0;
        if (lstat(child, &st) != 0) {
            childError = errno;
        } else if (S_ISDIR(st.st_mode)) {
            childError = removeTreePosix(child, ignoreErrors);
        } else if (unlink(child) != 0) {
            childError = errno;
        }
        free(child);
        if (childError != 0 && !ignoreErrors) {
            result = childError;
            break;
        }
    }
    closedir(dir);
    if (result == 0 && rmdir(path) != 0) {
        result = errno;
    }
    return result;
}

static void handleRmtree(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char *utf8 = viola$lang$string$toCharString(req->path);
    struct stat st;
    if (lstat(utf8, &st) != 0) {
        /* 缺失路径与空路径都归ENOENT（CPython的shutil.rmtree对空串抛
           FileNotFoundError） */
        req->errorNumber = errno;
    } else if (S_ISLNK(st.st_mode)) {
        /* 顶层是符号链接：CPython抛OSError("Cannot call rmtree on a symbolic
           link")（GH-46010，不带errno），这里用负数哨兵在本平台的errno之外
           表达它。**必须**先判：opendir会跟随链接，不判的话删的是目标的
           内容。 */
        req->errorNumber = VIOLA_OS_ERROR_RMTREE_SYMLINK;
    } else if (!S_ISDIR(st.st_mode)) {
        /* CPython：os.open成功但os.scandir在普通文件上失败，给
           NotADirectoryError(errno=20) */
        req->errorNumber = ENOTDIR;
    } else {
        req->errorNumber = removeTreePosix(utf8, req->ignoreErrors);
    }
    free(utf8);
    req->done = 1;
}

static void handleSymlink(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char *target = viola$lang$string$toCharString(req->path);
    char *link = viola$lang$string$toCharString(req->path2);
    /* POSIX的symlink(2)没有"目标是不是目录"这个参数（目标可以为空、也可以
       不存在——悬空链接是合法的），故target_is_directory在该平台被忽略，
       与CPython的os.symlink一致（CPython只在Windows分支里用它）。 */
    (void)req->targetIsDirectory;
    if (symlink(target, link) != 0) {
        req->errorNumber = errno;
    }
    free(target);
    free(link);
    req->done = 1;
}

static void handleStat(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    viola$os$Stat *s = newStat();
    char *utf8 = viola$lang$string$toCharString(req->path);
    struct stat st;
    if (stat(utf8, &st) != 0) {
        /* 失败时立即取走errno（见.ai_changes/0.1/209二.6）。lstat有本分支自己的
           处理器（handleLstat），自.ai_changes/0.1/210五.22起与stat同口径上报。 */
        req->errorNumber = errno;
    } else {
        s->st_mode = (viola$lang$uint32)st.st_mode;
        s->st_ino = (viola$lang$uint64)st.st_ino;
        s->st_dev = (viola$lang$uint64)st.st_dev;
        s->st_nlink = (viola$lang$uint64)st.st_nlink;
        s->st_uid = (viola$lang$uint32)st.st_uid;
        s->st_gid = (viola$lang$uint32)st.st_gid;
        s->st_size = (viola$lang$uint64)st.st_size;
        s->st_atime = STAT_ATIME_SEC(st);
        s->st_mtime = STAT_MTIME_SEC(st);
        s->st_ctime = STAT_CTIME_SEC(st);
    }
    free(utf8);
    *req->resultStat = s;
    req->done = 1;
}

static void handleStatVfs(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    viola$os$StatVFS *s = newStatVFS();
    char *utf8 = viola$lang$string$toCharString(req->path);
    struct statvfs st;
    if (statvfs(utf8, &st) == 0) {
        s->f_bsize = (viola$lang$uint64)st.f_bsize;
        s->f_frsize = (viola$lang$uint64)st.f_frsize;
        s->f_blocks = (viola$lang$uint64)st.f_blocks;
        s->f_bfree = (viola$lang$uint64)st.f_bfree;
        s->f_bavail = (viola$lang$uint64)st.f_bavail;
        s->f_files = (viola$lang$uint64)st.f_files;
        s->f_ffree = (viola$lang$uint64)st.f_ffree;
        s->f_favail = (viola$lang$uint64)st.f_favail;
        s->f_flag = (viola$lang$uint64)st.f_flag;
        s->f_namemax = (viola$lang$uint64)st.f_namemax;
    } else {
        /* 失败时立即取走errno（见.ai_changes/0.1/209二.6、213二.5）：原先失败
           静默返回全零StatVFS，调用方无从与"容量为0"区分。 */
        req->errorNumber = errno;
    }
    free(utf8);
    *req->resultStatVFS = s;
    req->done = 1;
}

static void handleTcgetpgrp(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    /* 判据同handleFpathconf（errno==0才算成功）；失败上报见.ai_changes/0.1/
       214二.14（CPython的os.tcgetpgrp(999)抛OSError(EBADF)、对非终端抛ENOTTY）。
       result槽位仍是旧口径的-1。 */
    errno = 0;
    pid_t pgid = tcgetpgrp(req->fd);
    if (errno != 0) {
        req->errorNumber = errno;
        *req->resultInt = -1;
    } else {
        *req->resultInt = (viola$lang$int32)pgid;
    }
    req->done = 1;
}

static void handleTcsetpgrp(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    tcsetpgrp(req->fd, (pid_t)req->pgid);
    req->done = 1;
}

/* POSIX的os.truncate（路径版，见.ai_changes/0.1/216——215.txt五.3"其余结论"的
   第1条：改前本库没有这个接口，CPython两边都有）。
   走truncate(2)：跟随符号链接、不需要写打开（与CPython一致，CPython的
   posix_truncate就是这一句）。形状：缺失->ENOENT、目录->EISDIR、
   负长度->EINVAL（与Windows不同：那边负长度是"打开后什么都不做"）、
   空路径->ENOENT、只读文件->EACCES（若调用者无权限）——由truncate自己给，
   本库原样上报。 */
static void handleTruncate(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char *utf8 = viola$lang$string$toCharString(req->path);
    if (truncate(utf8, (off_t)req->length) != 0) {
        /* 失败时立即取走errno（见.ai_changes/0.1/209二.6） */
        req->errorNumber = errno;
    }
    free(utf8);
    req->done = 1;
}

static void handleTtyname(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    /* 失败上报（见.ai_changes/0.1/214二.14）：改前静默给空串（CPython的
       os.ttyname抛OSError——无效描述符EBADF、非终端ENOTTY；实测glibc在这两种
       情况下都置errno）。result槽位仍是旧口径的空串。
       注：Windows侧的同名处理器不走这里（那个平台上的ttyname恒给空串，
       CPython在Windows上也没有os.ttyname）。 */
    errno = 0;
    char *name = ttyname(req->fd);
    if (name == NULL) {
        req->errorNumber = errno != 0 ? errno : ENOTTY;
        *req->resultString = viola$lang$string$fromCharString("");
    } else {
        *req->resultString = viola$lang$string$fromCharString(name);
    }
    req->done = 1;
}

static void handleUtime(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    char *utf8 = viola$lang$string$toCharString(req->path);
    struct utimbuf times;
    times.actime = (time_t)req->atime;
    times.modtime = (time_t)req->mtime;
    if (utime(utf8, &times) != 0) {
        /* 失败时立即取走errno（见.ai_changes/0.1/209二.6） */
        req->errorNumber = errno;
    }
    free(utf8);
    req->done = 1;
}

static void handleWrite(viola$lang$global_resource_manager$Request *base) {
    viola$os$OsRequest *req = (viola$os$OsRequest *)base;
    /* 描述符可能是继承来的标准描述符：与Windows用同一口径（POSIX上没有文本模式，
       ensureBinaryStdio是空操作，见.ai_changes/0.1/206一、二） */
    viola$io$print$ensureBinaryStdio();
    *req->resultU32 = writeStringAsBytes(req->fd, req->data, &req->errorNumber);
    req->done = 1;
}

#endif

/* 注册操作系统请求处理器（由全局资源管理器初始化时调用） */
void viola$os$registerOsHandlers(void) {
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_ACCESS, handleAccess);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_CHDIR, handleChdir);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_CHMOD, handleChmod);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_CLOSE, handleClose);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_CLOSERANGE, handleCloseRange);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_DUP, handleDup);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_DUP2, handleDup2);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_FDATASYNC, handleFdatasync);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_FDOPEN, handleFdopen);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_FSTAT, handleFstat);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_FTRUNCATE, handleFtruncate);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_GETCWD, handleGetCwd);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_ISATTY, handleIsatty);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_LINK, handleLink);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_LISTDIR, handleListDir);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_SCANDIR, handleScandir);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_LSEEK, handleLseek);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_MAKEDIRS, handleMakedirs);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_MKDIR, handleMkdir);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_OPEN, handleOpen);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_PIPE, handlePipe);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_POPEN, handlePopen);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_READ, handleRead);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_REMOVE, handleRemove);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_REMOVEDIRS, handleRemovedirs);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_RENAME, handleRename);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_RENAMES, handleRenames);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_REPLACE, handleReplace);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_RMDIR, handleRmdir);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_RMTREE, handleRmtree);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_STAT, handleStat);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_STATVFS, handleStatVfs);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_SYMLINK, handleSymlink);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_TRUNCATE, handleTruncate);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_TTYNAME, handleTtyname);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_UTIME, handleUtime);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_WRITE, handleWrite);
#ifdef _WIN32
    /* Windows上不支持的操作 */
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_CHFLAGS, handleNoop);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_CHOWN, handleNoop);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_CHROOT, handleNoop);
    /* fchdir在Windows上抛可捕获异常（见.ai_changes/0.1/214二.15）：该平台没有
       fchdir，CPython 3.14.7在那里也没有os.fchdir */
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_FCHDIR, handleFchdirUnsupported);
    /* fchmod在Windows上是真实现（见.ai_changes/0.1/215：CPython 3.14.7在该平台上有
       可用的os.fchmod，改前这里的handleNoop是静默失败） */
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_FCHMOD, handleFchmod);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_FCHOWN, handleNoop);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_FPATHCONF, handleUnsupported);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_LCHFLAGS, handleNoop);
    /* lchmod在Windows上**不是**no-op（见.ai_changes/0.1/215）：CPython 3.14.7在该平台上
       有可用的os.lchmod——实测它真的改文件（只读属性）、路径不存在时抛
       FileNotFoundError（`os.lchmod('missing', 0o444)`→FileNotFoundError(WinError 2)）。
       故这里走与chmod同一条实现（`_wchmod`）而不是handleNoop：改前是静默no-op，
       连"路径不存在"也不上报，属"静默失败"（口径以CPython为准）。
       与CPython的差别只在符号链接上：CPython的follow_symlinks=False会打开重解析点
       本身（改链接而非目标），_wchmod改的是目标——Windows上创建符号链接需要开发者
       模式/管理员权限，这一差别已在os.vla写明。 */
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_LCHMOD, handleChmod);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_LCHOWN, handleNoop);
    /* lstat在Windows上走stat的同一处理器（见.ai_changes/0.1/216、215）：
       · 改前它与stat**完全**共享处理（先GetFileAttributesExW、再_wstat64），
         重解析点被跟随，拿不到链接自身的信息；
       · 改后handleStat按req->followLink分流，lstat置false走
         FILE_FLAG_OPEN_REPARSE_POINT（同CPython的os.lstat），符号链接得到
         0o120777、其余形状与CPython逐项对齐。
       注：CPython的os.lstat对junction**不**返回链接模式（bpo-37834），本库
       同——所以lstat走同一条路、由mode规则区分即可。 */
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_LSTAT, handleStat);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_MKFIFO, handleNoop);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_MKNOD, handleNoop);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_OPENPTY, handleUnsupported);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_PATHCONF, handleUnsupported);
    /* readlink在Windows上**不是**handleUnsupported（见.ai_changes/0.1/215）：CPython
       3.14.7在该平台上有真实实现（对junction返回"\\?\..."形式的substitute name、
       缺失路径抛FileNotFoundError），改前静默给空串属"静默失败"。 */
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_READLINK, handleReadlink);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_TCGETPGRP, handleUnsupported);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_TCSETPGRP, handleNoop);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_UNLINK, handleRemove);
#else
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_CHFLAGS, handleChflags);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_CHOWN, handleChown);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_CHROOT, handleChroot);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_FCHDIR, handleFchdir);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_FCHMOD, handleFchmod);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_FCHOWN, handleFchown);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_FPATHCONF, handleFpathconf);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_LCHFLAGS, handleLchflags);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_LCHMOD, handleLchmod);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_LCHOWN, handleLchown);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_LSTAT, handleLstat);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_MKFIFO, handleMkfifo);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_MKNOD, handleMknod);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_OPENPTY, handleOpenpty);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_PATHCONF, handlePathconf);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_READLINK, handleReadlink);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_TCGETPGRP, handleTcgetpgrp);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_TCSETPGRP, handleTcsetpgrp);
    viola$lang$global_resource_manager$registerHandler(VIOLA_OS_REQUEST_UNLINK, handleRemove);
#endif
}

/* ================= 类析构 ================= */

void viola$os$Stat$__del__$_0(viola$os$Stat *_this, viola$threads$Listener *listener) {
    (void)listener;
    if (_this == NULL) {
        return;
    }
    if (_this->$refCount == 0) {
        if (_this->$parent) {
            ((viola$lang$uint32 *)_this->$parent)[0]--;
        } else {
            free(_this);
        }
    }
}

void viola$os$StatVFS$__del__$_0(viola$os$StatVFS *_this, viola$threads$Listener *listener) {
    (void)listener;
    if (_this == NULL) {
        return;
    }
    if (_this->$refCount == 0) {
        if (_this->$parent) {
            ((viola$lang$uint32 *)_this->$parent)[0]--;
        } else {
            free(_this);
        }
    }
}

/* ================= Viola接口 ================= */

void viola$os$access(viola$lang$string *path, viola$lang$uint32 mode, viola$lang$bool *result,
                     viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8）：含NUL的路径只会作用在截断后的
       路径上，故上报异常并写回哨兵值（access的"不可访问"结果为false）。 */
    if (rejectNulPath(listener, "access", "cannot access", path)) {
        *result = false;
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_ACCESS);
    req->path = path;
    req->mode = mode;
    req->resultBool = result;
    submitOrRun(req, listener);
    free(req);
}

void viola$os$chdir(viola$lang$string *path, viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8；无结果槽） */
    if (rejectNulPath(listener, "chdir", "cannot change directory to", path)) {
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_CHDIR);
    req->path = path;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/212二.22）：原先_wchdir的返回值
           被丢弃，chdir("不存在的目录")与chdir("")都静默"成功"返回，调用方以为
           切换成功了（CPython分别抛FileNotFoundError与OSError(EINVAL)）。
           refinePathError把CRT折叠掉的两种形状（"把文件当目录用"、过长路径）
           识别成ENOTDIR/ENAMETOOLONG（见.ai_changes/0.1/212二.9）。 */
        raisePathError(listener, "chdir", "cannot change directory to", path,
                       refinePathError(path, req->errorNumber, true, false));
    }
    free(req);
}

void viola$os$chflags(viola$lang$string *path, viola$lang$uint32 flags,
                      viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8；无结果槽） */
    if (rejectNulPath(listener, "chflags", "cannot set flags of", path)) {
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_CHFLAGS);
    req->path = path;
    req->flags = flags;
    submitOrRun(req, listener);
    free(req);
}

void viola$os$chmod(viola$lang$string *path, viola$lang$uint32 mode,
                    viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8；无结果槽） */
    if (rejectNulPath(listener, "chmod", "cannot change mode of", path)) {
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_CHMOD);
    req->path = path;
    req->mode = mode;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/209二.6；形状识别见212二.9） */
        raisePathError(listener, "chmod", "cannot change mode of", path,
                       refinePathError(path, req->errorNumber, false, true));
    }
    free(req);
}

void viola$os$chown(viola$lang$string *path, viola$lang$uint32 uid, viola$lang$uint32 gid,
                    viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8；无结果槽） */
    if (rejectNulPath(listener, "chown", "cannot change owner of", path)) {
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_CHOWN);
    req->path = path;
    req->uid = uid;
    req->gid = gid;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/214二.14）：改前丢弃chown的
           返回值，路径不存在时静默"成功"（CPython抛FileNotFoundError）。
           本平台差异：Windows上注册的是handleNoop，errorNumber恒为0、不上报。 */
        raisePathError(listener, "chown", "cannot change owner of", path,
                       refinePathError(path, req->errorNumber, false, false));
    }
    free(req);
}

void viola$os$chroot(viola$lang$string *path, viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8；无结果槽） */
    if (rejectNulPath(listener, "chroot", "cannot change root to", path)) {
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_CHROOT);
    req->path = path;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/214二.14）：同chown。
           Windows上注册的是handleNoop，不上报。 */
        raisePathError(listener, "chroot", "cannot change root to", path,
                       refinePathError(path, req->errorNumber, false, false));
    }
    free(req);
}

void viola$os$close(viola$lang$int32 fd, viola$threads$Listener *listener) {
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_CLOSE);
    req->fd = fd;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/213二.5）：原先_close的返回值被
           丢弃，close(无效描述符)与"关闭成功"无从区分（CPython抛OSError(EBADF)）。 */
        raiseFdError(listener, "close", "cannot close file descriptor", fd,
                     req->errorNumber);
    }
    free(req);
}

void viola$os$closerange(viola$lang$int32 fd1, viola$lang$int32 fd2,
                         viola$threads$Listener *listener) {
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_CLOSERANGE);
    req->fd = fd1;
    req->fd2 = fd2;
    submitOrRun(req, listener);
    free(req);
}

void viola$os$cpu_count(viola$lang$int64 *result, viola$threads$Listener *listener) {
    (void)listener;
#ifdef _WIN32
    /* GetActiveProcessorCount(ALL_PROCESSOR_GROUPS)覆盖超过64个逻辑处理器的
       机器（GetSystemInfo的dwNumberOfProcessors只给当前处理器组）。该函数自
       Windows 7起存在；用ALL_PROCESSOR_GROUPS宏判断头文件是否提供，未提供时
       退回GetSystemInfo（CPython的win32_cpu_count同此路线）。 */
#ifdef ALL_PROCESSOR_GROUPS
    DWORD count = GetActiveProcessorCount(ALL_PROCESSOR_GROUPS);
    if (count != 0) {
        *result = (viola$lang$int64)count;
        return;
    }
#endif
    SYSTEM_INFO info;
    GetSystemInfo(&info);
    *result = (viola$lang$int64)info.dwNumberOfProcessors;
#else
    long count = sysconf(_SC_NPROCESSORS_ONLN);
    /* 无法确定时给0（CPython给None；Viola没有None，属有意偏离，见os.vla） */
    *result = count > 0 ? (viola$lang$int64)count : 0;
#endif
}

void viola$os$dup(viola$lang$int32 fd, viola$lang$int32 *result,
                  viola$threads$Listener *listener) {
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_DUP);
    req->fd = fd;
    req->resultInt = result;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/213二.5）：原先失败返回-1，
           与"描述符0被复制成0"无从区分（CPython抛OSError(EBADF)）。
           result槽位保持处理器写入的-1——异常路径上生成的代码不会用它。 */
        raiseFdError(listener, "dup", "cannot duplicate file descriptor", fd,
                     req->errorNumber);
    }
    free(req);
}

void viola$os$dup2(viola$lang$int32 fd1, viola$lang$int32 fd2, viola$lang$int32 *result,
                   viola$threads$Listener *listener) {
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_DUP2);
    req->fd = fd1;
    req->fd2 = fd2;
    req->resultInt = result;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/214二.14）：原先不看返回值，
           失败静默给-1、与"复制成功但新描述符恰好是-1"无从区分
           （CPython的os.dup2(999, 4)抛OSError(EBADF)）。
           result槽位保持处理器写入的-1——异常路径上生成的代码不会用它。 */
        raiseTwoFdError(listener, "dup2", "cannot duplicate file descriptor", fd1, fd2,
                        req->errorNumber);
    }
    free(req);
}

void viola$os$fchdir(viola$lang$int32 fd, viola$threads$Listener *listener) {
#ifndef _WIN32
    /* 负描述符在提交请求之前就上报（见.ai_changes/0.1/214二.15与
       raiseNegativeFdError的注释）：CPython在POSIX上对os.fchdir(-1)抛
       ValueError("file descriptor cannot be a negative integer (-1)")，
       而裸fchdir(-1)只给EBADF，文本对不上。Windows上不做这个检查——该平台
       连os.fchdir都没有（CPython 3.14.7抛AttributeError），故一律报
       "not supported on this platform"，本库在Windows上正是这么做的。 */
    if (fd < 0) {
        raiseNegativeFdError(listener, "fchdir",
                             "cannot change directory to file descriptor", fd);
        return;
    }
#endif
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_FCHDIR);
    req->fd = fd;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/213二.5）：原先fchdir的返回值被
           丢弃，无效描述符静默"成功"（CPython在POSIX上抛OSError(EBADF)/ENOTDIR）。
           Windows上**也上报**（见.ai_changes/0.1/214二.15）：该平台没有fchdir、
           CPython 3.14.7在那里也没有os.fchdir，故处理器置ENOSYS、这里改抛
           "not supported on this platform"（改前是静默no-op）。 */
#ifdef _WIN32
        raiseUnsupportedFdError(listener, "fchdir",
                                "cannot change directory to file descriptor", fd,
                                req->errorNumber);
#else
        raiseFdError(listener, "fchdir", "cannot change directory to file descriptor", fd,
                     req->errorNumber);
#endif
    }
    free(req);
}

void viola$os$fchmod(viola$lang$int32 fd, viola$lang$uint32 mode,
                     viola$threads$Listener *listener) {
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_FCHMOD);
    req->fd = fd;
    req->mode = mode;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/214二.14）：改前丢弃返回值，
           无效描述符静默"成功"（CPython的os.fchmod(999)抛OSError(EBADF)）。
           本平台差异：Windows上注册的是handleNoop（CPython在Windows上确实有
           os.fchmod，但那属于"本平台未实现的接口"清单），不上报。 */
        raiseFdError(listener, "fchmod", "cannot change mode of file descriptor", fd,
                     req->errorNumber);
    }
    free(req);
}

void viola$os$fchown(viola$lang$int32 fd, viola$lang$uint32 uid, viola$lang$uint32 gid,
                     viola$threads$Listener *listener) {
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_FCHOWN);
    req->fd = fd;
    req->uid = uid;
    req->gid = gid;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/214二.14）：同fchmod。 */
        raiseFdError(listener, "fchown", "cannot change owner of file descriptor", fd,
                     req->errorNumber);
    }
    free(req);
}

void viola$os$fdatasync(viola$lang$int32 fd, viola$threads$Listener *listener) {
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_FDATASYNC);
    req->fd = fd;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/214二.14）：改前丢弃返回值，
           无效描述符静默"成功"（CPython在POSIX上抛OSError(EBADF)）。
           Windows上本库真的调用_commit，其真实失败在那边也上报（见handleFdatasync），
           故这里两个平台共用同一条上报路径——用户清单把fdatasync列为"仅POSIX的"，
           但本库在Windows上确实实现了它（CPython在Windows上没有os.fdatasync）。 */
        raiseFdError(listener, "fdatasync", "cannot sync file descriptor", fd,
                     req->errorNumber);
    }
    free(req);
}

void viola$os$fdopen(viola$lang$int32 fd, viola$lang$string *mode,
                     viola$io$file **result, viola$threads$Listener *listener) {
    viola$os$FdopenMode parsedMode;
    viola$os$FdopenModeStatus modeStatus;
    mode = VIOLA_STRING_NONNULL(mode);
    /* mode校验（见.ai_changes/0.1/52二.7）：顺序与CPython 3.14.7逐项实测一致——
       非法/重复字符、b与t并存、主模式字符多于一个都**先于**负描述符检查
       （实测os.fdopen(-1, "zzz")报invalid mode、os.fdopen(-1, "rw")报must have
       exactly one…）；"没有任何主模式字符"排在负描述符之后（os.fdopen(-1, "")
       报negative file descriptor，os.fdopen(9999, "")才报Must have…）。 */
    modeStatus = parseFdopenMode(mode, &parsedMode);
    if (modeStatus != VIOLA_FDOPEN_MODE_OK && modeStatus != VIOLA_FDOPEN_MODE_NO_PRIMARY) {
        raiseFdopenModeError(listener, mode, modeStatus);
        *result = NULL;
        return;
    }
    /* 负描述符在提交请求之前就拒绝（见.ai_changes/0.1/247的D1）：CPython 3.14.7
       的os.fdopen(-1)抛ValueError("negative file descriptor")，而不是OSError
       （参数值本身不合法，与214二.14的"fd为负"同口径）。 */
    if (fd < 0) {
        /* 文本与CPython 3.14.7逐字一致：ValueError("negative file descriptor")
           （.ai_changes/0.1/247的D1与手册"校验文本逐字对齐"；探针agStd262/p09
           实测原先多带了`fdopen failed: cannot wrap file descriptor -1: `前缀） */
        raiseOsError(listener, VIOLA$EXC_VALUE_ERROR, "negative file descriptor");
        *result = NULL;
        return;
    }
    if (modeStatus == VIOLA_FDOPEN_MODE_NO_PRIMARY) {
        raiseFdopenModeError(listener, mode, modeStatus);
        *result = NULL;
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_FDOPEN);
    req->fd = fd;
    req->fdopenPrimary = (viola$lang$int32)(unsigned char)parsedMode.primary;
    req->fdopenPlus = parsedMode.plus;
    req->fdopenAppend = parsedMode.append;
    req->resultFile = result;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 无效/已关闭的描述符：_fdopen全失败并置errno=EBADF（见.ai_changes/0.1/
           247的D1）。entry在此当场上报OSError，不再把NULL句柄交给调用方。 */
        raiseFdError(listener, "fdopen", "cannot wrap file descriptor", fd,
                     req->errorNumber);
    }
    free(req);
}

void viola$os$fpathconf(viola$lang$int32 fd, viola$lang$int32 name, viola$lang$int32 *result,
                        viola$threads$Listener *listener) {
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_FPATHCONF);
    req->fd = fd;
    req->name = name;
    req->resultInt = result;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/214二.14）：改前静默给-1
           （CPython对无效name抛OSError(EINVAL)、对无效描述符抛EBADF）。
           result槽位保持处理器写入的-1。本平台差异：Windows上注册的是
           handleUnsupported（CPython在Windows上没有os.fpathconf），不上报。 */
        raiseFdError(listener, "fpathconf", "cannot query file descriptor", fd,
                     req->errorNumber);
    }
    free(req);
}

void viola$os$fstat(viola$lang$int32 fd, viola$os$Stat **result,
                    viola$threads$Listener *listener) {
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_FSTAT);
    req->fd = fd;
    req->resultStat = result;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/213二.5）：原先失败返回全零Stat，
           与"空文件"无从区分（CPython抛OSError(EBADF)）。result槽位仍是全零Stat
           （不是NULL）——异常路径上生成的代码不会用它。 */
        raiseFdError(listener, "fstat", "cannot stat file descriptor", fd,
                     req->errorNumber);
    }
    free(req);
}

void viola$os$ftruncate(viola$lang$int32 fd, viola$lang$int64 size,
                        viola$threads$Listener *listener) {
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_FTRUNCATE);
    req->fd = fd;
    req->size = size;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/213二.5）：原先_chsize/ftruncate的
           返回值被丢弃，无效描述符静默"成功"（CPython抛OSError(EBADF)）。 */
        raiseFdError(listener, "ftruncate", "cannot truncate file descriptor", fd,
                     req->errorNumber);
    }
    free(req);
}

void viola$os$getcwd(viola$lang$string **result, viola$threads$Listener *listener) {
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_GETCWD);
    req->resultString = result;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/213二.5）：原先失败返回空串，
           与"当前目录是空串"无从区分（CPython抛OSError）。
           result槽位仍是空串（不是NULL）——异常路径上生成的代码不会用它。 */
        raisePlainError(listener, "getcwd", "cannot get current directory",
                        req->errorNumber);
    }
    free(req);
}

void viola$os$getcwdb(viola$lang$string **result, viola$threads$Listener *listener) {
    /* Viola中字符串为UTF-16，字节形式与getcwd一致 */
    viola$os$getcwd(result, listener);
}

void viola$os$getgid(viola$lang$uint32 *result, viola$threads$Listener *listener) {
    (void)listener;
#ifdef _WIN32
    *result = 0;
#else
    *result = (viola$lang$uint32)getgid();
#endif
}

void viola$os$getpid(viola$lang$int64 *result, viola$threads$Listener *listener) {
    (void)listener;
#ifdef _WIN32
    *result = (viola$lang$int64)GetCurrentProcessId();
#else
    *result = (viola$lang$int64)getpid();
#endif
}

void viola$os$getuid(viola$lang$uint32 *result, viola$threads$Listener *listener) {
    (void)listener;
#ifdef _WIN32
    *result = 0;
#else
    *result = (viola$lang$uint32)getuid();
#endif
}

void viola$os$isatty(viola$lang$int32 fd, viola$lang$bool *result,
                     viola$threads$Listener *listener) {
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_ISATTY);
    req->fd = fd;
    req->resultBool = result;
    submitOrRun(req, listener);
    free(req);
}

void viola$os$lchflags(viola$lang$string *path, viola$lang$uint32 flags,
                       viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8；无结果槽） */
    if (rejectNulPath(listener, "lchflags", "cannot set flags of", path)) {
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_LCHFLAGS);
    req->path = path;
    req->flags = flags;
    submitOrRun(req, listener);
    free(req);
}

void viola$os$lchmod(viola$lang$string *path, viola$lang$uint32 mode,
                     viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8；无结果槽） */
    if (rejectNulPath(listener, "lchmod", "cannot change mode of", path)) {
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_LCHMOD);
    req->path = path;
    req->mode = mode;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/214二.14）：Linux上处理器恒给
           ENOTSUP，故这里抛出带"(not supported on this platform)"的文本
           （CPython在Linux上根本没有os.lchmod，抛的是AttributeError；用户在
           "统一为抛出"的清单里点了lchmod，故不保留静默no-op）。
           Windows上自215轮起走handleChmod（CPython 3.14.7在Windows上有可用的
           os.lchmod，见registration处的注释），故这里按真实errno上报。 */
#ifdef __linux__
        raiseUnsupportedPathError(listener, "lchmod", "cannot change mode of", path,
                                  req->errorNumber);
#else
        raisePathError(listener, "lchmod", "cannot change mode of", path,
                       refinePathError(path, req->errorNumber, false, true));
#endif
    }
    free(req);
}

void viola$os$lchown(viola$lang$string *path, viola$lang$uint32 uid, viola$lang$uint32 gid,
                     viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8；无结果槽） */
    if (rejectNulPath(listener, "lchown", "cannot change owner of", path)) {
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_LCHOWN);
    req->path = path;
    req->uid = uid;
    req->gid = gid;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/214二.14）：同chown
           （CPython抛FileNotFoundError）。Windows上是handleNoop，不上报。 */
        raisePathError(listener, "lchown", "cannot change owner of", path,
                       refinePathError(path, req->errorNumber, false, false));
    }
    free(req);
}

void viola$os$link(viola$lang$string *path, viola$lang$string *newPath,
                   viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    newPath = VIOLA_STRING_NONNULL(newPath);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8；两条路径都查，无结果槽） */
    if (rejectNulTwoPath(listener, "link", "cannot link", path, newPath)) {
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_LINK);
    req->path = path;
    req->path2 = newPath;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/212第5条）：原先CreateHardLinkW/
           link的返回值被丢弃，源不存在时link静默无操作而调用方以为链接已建好
           （CPython抛FileNotFoundError）。 */
        raiseTwoPathError(listener, "link", "cannot link", path, newPath, req->errorNumber);
    }
    free(req);
}

/* 创建符号链接（见.ai_changes/0.1/226二.10(a)；CPython两平台都有os.symlink）：
   src是链接指向的目标、dst是要创建的链接本身（与CPython的
   os.symlink(src, dst, target_is_directory=False)同序同名）。平台差异：
     · Windows：CreateSymbolicLinkW(dst, src, 目录位|允许非特权位)。权限要求
       与CPython相同——需要**开发者模式**或管理员，否则给
       ERROR_PRIVILEGE_NOT_HELD(1314)（本机实测：未开开发者模式、非管理员时
       任何参数组合都给1314；CPython在同机同参数下给
       `OSError: [WinError 1314] ...`）。target_is_directory决定目录位，
       CPython在Windows上同样如此（传错时链接能用但资源管理器里会当成文件，
       与CPython一致地不报错）；
     · POSIX：symlink(2)，target_is_directory被忽略（CPython同样只在Windows
       分支里用它）。目标可以为空串以外的任意字符串、也可以不存在（悬空链接
       合法，实测CPython 3.14.4：symlink("缺失目标", dst)成功）。
   两平台的共同失败形状（实测CPython 3.14.7/3.14.4对照）：dst的父目录不存在
   -> FileNotFoundError（ENOENT）、dst已存在 -> FileExistsError（EEXIST）、
   路径含内嵌NUL -> ValueError（本库按入口级NUL检查抛EINVAL语义的文本）。 */
void viola$os$symlink(viola$lang$string *src, viola$lang$string *dst,
                      viola$lang$bool targetIsDirectory, viola$threads$Listener *listener) {
    src = VIOLA_STRING_NONNULL(src);
    dst = VIOLA_STRING_NONNULL(dst);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8；两条路径都查，无结果槽） */
    if (rejectNulTwoPath(listener, "symlink", "cannot create symbolic link", src, dst)) {
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_SYMLINK);
    req->path = src;
    req->path2 = dst;
    req->targetIsDirectory = targetIsDirectory;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
#ifdef _WIN32
        /* Windows上把原始的Win32错误码一并给出（WinError 1314这类信息是
           "该开开发者模式"的唯一线索，见raiseSymlinkWinError）。 */
        if (req->winError != 0) {
            raiseSymlinkWinError(listener, src, dst, (unsigned long)req->winError,
                                 req->errorNumber);
        } else {
            raiseTwoPathError(listener, "symlink", "cannot create symbolic link", src, dst,
                              req->errorNumber);
        }
#else
        raiseTwoPathError(listener, "symlink", "cannot create symbolic link", src, dst,
                          req->errorNumber);
#endif
    }
    free(req);
}

void viola$os$listdir(viola$lang$string *path, viola$lang$string$$array **result,
                      viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8）：哨兵值是"空数组"——与
       "路径不存在"的结果同形。 */
    if (rejectNulPath(listener, "listdir", "cannot list directory", path)) {
        *result = newEmptyStringArray();
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_LISTDIR);
    req->path = path;
    req->resultStringArray = result;
    submitOrRun(req, listener);
    /* 失败一律上报（见.ai_changes/0.1/213二.5）：原先FindFirstFileW/opendir的失败被
       丢弃，listdir对"不可读的目录"静默返回空数组、与"空目录"无从区分；212轮
       把ENOENT单独留作"正常否定"（空数组），213二.5起ENOENT也上报——
       CPython的os.listdir(不存在的路径)/os.listdir("")同样抛FileNotFoundError。
       空路径的ENOENT由处理器给出，ENOTDIR/ENAMETOOLONG由refinePathError
       识别（见212二.9）。result槽位仍是空数组——异常路径上生成的代码不会用它。 */
    {
        int refined = refinePathError(path, req->errorNumber, true, false);
        if (refined != 0) {
            raisePathError(listener, "listdir", "cannot list directory", path, refined);
        }
    }
    free(req);
}

/* scandir的原生入口（见.ai_changes/0.1/269）：一次取齐目录项的名字、完整路径与
   类型位（与CPython的os.scandir对位；本库没有生成器，Viola侧的scandir把
   结果包装成DirEntry[]）。三个结果数组同长；kinds的类型位
   1=目录 2=普通文件 4=符号链接，目录/文件位按"跟随符号链接"给出（悬空链接
   两位都是0，与CPython的DirEntry.is_dir()/is_file()一致）。
   失败即抛（同listdir的口径：目标不存在/空路径/不是目录/过长路径都抛，
   CPython的os.scandir在这几处同样抛FileNotFoundError/NotADirectoryError）；
   失败时三个结果槽位仍是空数组——异常路径上生成的代码不会读它们。 */
void viola$os$scandirNative(viola$lang$string *path,
                            viola$lang$string$$array **names,
                            viola$lang$string$$array **paths,
                            viola$lang$uint8$$array **kinds,
                            viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8）：哨兵值是三个空数组 */
    if (rejectNulPath(listener, "scandir", "cannot list directory", path)) {
        *names = newEmptyStringArray();
        *paths = newEmptyStringArray();
        *kinds = newEmptyUint8Array();
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_SCANDIR);
    req->path = path;
    req->resultStringArray = names;
    req->resultStringArray2 = paths;
    req->resultUint8Array = kinds;
    submitOrRun(req, listener);
    /* 失败一律上报（同listdir，见.ai_changes/0.1/213二.5与269）：ENOENT/ENOTDIR/
       ENAMETOOLONG等按errno分族（FileNotFoundError/NotADirectoryError等） */
    {
        int refined = refinePathError(path, req->errorNumber, true, false);
        if (refined != 0) {
            raisePathError(listener, "scandir", "cannot list directory", path, refined);
        }
    }
    free(req);
}

void viola$os$lseek(viola$lang$int32 fd, viola$lang$int64 offset, viola$lang$int32 whence,
                    viola$lang$int64 *result, viola$threads$Listener *listener) {
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_LSEEK);
    req->fd = fd;
    req->offset = offset;
    req->whence = whence;
    req->resultInt64 = result;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/214二.14）：改前不看返回值，
           无效描述符静默给-1（CPython的os.lseek(999, 0, 0)抛OSError(EBADF)）。
           result槽位保持处理器写入的-1——异常路径上生成的代码不会用它。 */
        raiseFdError(listener, "lseek", "cannot seek file descriptor", fd,
                     req->errorNumber);
    }
    free(req);
}

void viola$os$lstat(viola$lang$string *path, viola$os$Stat **result,
                    viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8）：哨兵值是与失败路径同口径的
       全零Stat（见下面的说明）。 */
    if (rejectNulPath(listener, "lstat", "cannot stat", path)) {
        *result = newStat();
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_LSTAT);
    req->path = path;
    req->resultStat = result;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/210五.22：lstat改为与stat同口径，
           不再静默返回全零Stat；CPython的os.lstat也抛OSError）。
           result槽位仍是原口径的零Stat（不是NULL）：异常路径上生成的代码不会用它，
           而成功路径的值与改动前逐字节相同。形状识别见212二.9。 */
        raisePathError(listener, "lstat", "cannot stat", path,
                       refinePathError(path, req->errorNumber, false, false));
    }
    free(req);
}

void viola$os$major(viola$lang$uint32 dev, viola$lang$uint32 *result,
                    viola$threads$Listener *listener) {
    (void)listener;
#ifdef _WIN32
    *result = (dev >> 8) & 0xFF;
#else
    *result = (viola$lang$uint32)major((dev_t)dev);
#endif
}

void viola$os$makedev(viola$lang$uint32 major, viola$lang$uint32 minor,
                      viola$lang$uint32 *result, viola$threads$Listener *listener) {
    (void)listener;
#ifdef _WIN32
    *result = ((major & 0xFF) << 8) | (minor & 0xFF);
#else
    *result = (viola$lang$uint32)makedev((unsigned int)major, (unsigned int)minor);
#endif
}

void viola$os$makedirs(viola$lang$string *path, viola$lang$uint32 mode,
                       viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8；无结果槽） */
    if (rejectNulPath(listener, "makedirs", "cannot create directory", path)) {
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_MAKEDIRS);
    req->path = path;
    req->mode = mode;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/209二.6）。目标已存在且是目录时
           处理器不上报（CPython的makedirs口径），故这里只处理真正的失败。
           形状识别见212二.9。 */
        raisePathError(listener, "makedirs", "cannot create directory", path,
                       refinePathError(path, req->errorNumber, false, false));
    }
    free(req);
}

void viola$os$minor(viola$lang$uint32 dev, viola$lang$uint32 *result,
                    viola$threads$Listener *listener) {
    (void)listener;
#ifdef _WIN32
    *result = dev & 0xFF;
#else
    *result = (viola$lang$uint32)minor((dev_t)dev);
#endif
}

void viola$os$mkdir(viola$lang$string *path, viola$lang$uint32 mode,
                    viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8；无结果槽） */
    if (rejectNulPath(listener, "mkdir", "cannot create directory", path)) {
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_MKDIR);
    req->path = path;
    req->mode = mode;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/209二.6；已存在时CPython为
           FileExistsError，父目录不存在时为FileNotFoundError）。形状识别见212二.9。 */
        raisePathError(listener, "mkdir", "cannot create directory", path,
                       refinePathError(path, req->errorNumber, false, false));
    }
    free(req);
}

void viola$os$mkfifo(viola$lang$string *path, viola$lang$uint32 mode,
                     viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8；无结果槽） */
    if (rejectNulPath(listener, "mkfifo", "cannot create fifo", path)) {
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_MKFIFO);
    req->path = path;
    req->mode = mode;
    submitOrRun(req, listener);
    free(req);
}

void viola$os$mknod(viola$lang$string *path, viola$lang$uint32 mode, viola$lang$uint32 dev,
                    viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8；无结果槽） */
    if (rejectNulPath(listener, "mknod", "cannot create node", path)) {
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_MKNOD);
    req->path = path;
    req->mode = mode;
    req->dev = dev;
    submitOrRun(req, listener);
    free(req);
}

void viola$os$open(viola$lang$string *path, viola$lang$uint32 flags, viola$lang$uint32 mode,
                   viola$lang$int32 *fd, viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8）：哨兵值-1与_wopen失败一致。 */
    if (rejectNulPath(listener, "open", "cannot open", path)) {
        *fd = -1;
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_OPEN);
    req->path = path;
    req->flags = flags;
    req->mode = mode;
    req->resultInt = fd;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/213二.5）：原先失败静默返回-1
           （0.1的既有口径，212轮保留），与"打开的正是描述符-1"无从区分；
           用户已明确要求统一为抛出（CPython抛FileNotFoundError/OSError）。
           fd槽位保持处理器写入的-1——异常路径上生成的代码不会用它。 */
        raisePathError(listener, "open", "cannot open", path,
                       refinePathError(path, req->errorNumber, false, false));
    }
    free(req);
}

void viola$os$openpty(viola$lang$int32 *result, viola$threads$Listener *listener) {
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_OPENPTY);
    req->resultInt = result;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/214二.14）：改前静默给-1
           （CPython的os.openpty失败时抛OSError）。result槽位保持-1。
           本平台差异：Windows上注册的是handleUnsupported（CPython在Windows上
           没有os.openpty），不上报。 */
        raisePlainError(listener, "openpty", "cannot open pseudo terminal",
                        req->errorNumber);
    }
    free(req);
}

void viola$os$pathconf(viola$lang$string *path, viola$lang$int32 name, viola$lang$int32 *result,
                       viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8）：哨兵值-1与pathconf失败一致。 */
    if (rejectNulPath(listener, "pathconf", "cannot query", path)) {
        *result = -1;
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_PATHCONF);
    req->path = path;
    req->name = name;
    req->resultInt = result;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/214二.14）：改前静默给-1
           （CPython对无效name抛OSError(EINVAL)、对缺失路径抛ENOENT）。
           result槽位保持处理器写入的-1。Windows上是handleUnsupported，不上报。 */
        raisePathError(listener, "pathconf", "cannot query", path, req->errorNumber);
    }
    free(req);
}

void viola$os$pipe(viola$lang$int32 *readFd, viola$lang$int32 *writeFd,
                   viola$threads$Listener *listener) {
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_PIPE);
    req->resultInt = readFd;
    req->resultInt2 = writeFd;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/214二.14）：改前两个槽都静默给-1
           （CPython的os.pipe失败时抛OSError）。两个槽位保持-1。 */
        raisePlainError(listener, "pipe", "cannot create pipe", req->errorNumber);
    }
    free(req);
}

void viola$os$popen(viola$lang$string *command, viola$lang$string *mode,
                    viola$io$file **result, viola$threads$Listener *listener) {
    command = VIOLA_STRING_NONNULL(command);
    mode = VIOLA_STRING_NONNULL(mode);
    /* 模式只接受"r"/"w"（见.ai_changes/0.1/247的D2）：CPython 3.14.7对
       "rb"/"wb"/"r+"/"w+"/空串/"q"等一律抛ValueError("invalid mode '<m>'")。
       校验放在NUL命令行检查之前，与CPython的os.popen（先校验模式）同序。 */
    if (mode->length != 1 || (mode->data[0] != (viola$lang$uint16)'r' &&
                              mode->data[0] != (viola$lang$uint16)'w')) {
        raiseInvalidPopenModeError(listener, mode);
        *result = NULL;
        return;
    }
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8）：命令行里的NUL会被命令外壳
       截断，执行的将是**另一条**命令（CPython的os.popen对含NUL的命令抛
       ValueError）。哨兵值与popen失败一致（NULL）。 */
    if (rejectNulPath(listener, "popen", "cannot run command", command)) {
        *result = NULL;
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_POPEN);
    req->path = command;
    req->data = mode;
    req->resultFile = result;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 管道创建失败（见.ai_changes/0.1/247的D2）：改前静默返回NULL句柄；
           现在与其它os入口一致，按errno上报可捕获异常。 */
        raisePlainError(listener, "popen", "cannot run command", req->errorNumber);
    }
    free(req);
}

void viola$os$read(viola$lang$int32 fd, viola$lang$uint32 nbyte, viola$lang$string **result,
                   viola$threads$Listener *listener) {
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_READ);
    req->fd = fd;
    req->nbyte = nbyte;
    req->resultString = result;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/214二.14）：改前静默给空串
           （CPython的os.read(999, 4)抛OSError(EBADF)；**长度0也不特判**——
           实测两平台的read(-1/999, buf, 0)都返回-1+EBADF）。
           result槽位保持处理器写入的空串（部分读到的数据不交给调用方，
           口径同io.read）——异常路径上生成的代码不会用它。 */
        raiseFdError(listener, "read", "cannot read file descriptor", fd,
                     req->errorNumber);
    }
    free(req);
}

void viola$os$readlink(viola$lang$string *path, viola$lang$string **result,
                       viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8）：哨兵值是空串（readlink失败
       时的原口径）。 */
    if (rejectNulPath(listener, "readlink", "cannot read link", path)) {
        *result = viola$lang$string$fromCharString("");
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_READLINK);
    req->path = path;
    req->resultString = result;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/214二.14）：改前静默给空串
           （CPython的os.readlink对缺失路径抛FileNotFoundError）。
           result槽位保持处理器写入的空串。
           Windows上自215轮起也上报（CPython 3.14.7在该平台上有真实实现，见
           handleReadlink与registration处的注释）：缺失路径给ENOENT、普通文件给
           EINVAL（CPython是OSError(EINVAL)，WinError 4390）、权限不足给EACCES。
           另：CPython对"是重解析点但tag不是符号链接/junction"抛ValueError
           ("not a symbolic link")，本库没有ValueError可抛，折成EINVAL的文本。 */
        raisePathError(listener, "readlink", "cannot read link", path,
                       refinePathError(path, req->errorNumber, false, false));
    }
    free(req);
}

void viola$os$remove(viola$lang$string *path, viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8；无结果槽） */
    if (rejectNulPath(listener, "remove", "cannot remove", path)) {
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_REMOVE);
    req->path = path;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/209二.6；路径不存在时CPython为
           FileNotFoundError）。形状识别见212二.9。 */
        raisePathError(listener, "remove", "cannot remove", path,
                       refinePathError(path, req->errorNumber, false, true));
    }
    free(req);
}

void viola$os$removedirs(viola$lang$string *path, viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8；无结果槽）。 */
    if (rejectNulPath(listener, "removedirs", "cannot remove directory", path)) {
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_REMOVEDIRS);
    req->path = path;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/213二.5）：原先叶目录删除失败被
           静默忽略（212轮按sq约定保留），调用方以为整条目录链都删掉了
           （CPython的os.removedirs对叶目录失败抛FileNotFoundError等）。
           注：上溯父目录时的"遇到非空目录即停止"仍不算失败、不上报
           （与CPython一致，见handleRemovedirs）。 */
        raisePathError(listener, "removedirs", "cannot remove directory", path,
                       refinePathError(path, req->errorNumber, true, false));
    }
    free(req);
}

void viola$os$rename(viola$lang$string *oldPath, viola$lang$string *newPath,
                     viola$threads$Listener *listener) {
    oldPath = VIOLA_STRING_NONNULL(oldPath);
    newPath = VIOLA_STRING_NONNULL(newPath);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8；两条路径都查） */
    if (rejectNulTwoPath(listener, "rename", "cannot rename", oldPath, newPath)) {
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_RENAME);
    req->path = oldPath;
    req->path2 = newPath;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/209二.6；源路径不存在时CPython为
           FileNotFoundError）。形状识别只针对源路径（见212二.9）。 */
        raiseTwoPathError(listener, "rename", "cannot rename", oldPath, newPath,
                          refinePathError(oldPath, req->errorNumber, false, true));
    }
    free(req);
}

void viola$os$renames(viola$lang$string *oldPath, viola$lang$string *newPath,
                      viola$threads$Listener *listener) {
    oldPath = VIOLA_STRING_NONNULL(oldPath);
    newPath = VIOLA_STRING_NONNULL(newPath);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8；两条路径都查） */
    if (rejectNulTwoPath(listener, "renames", "cannot rename", oldPath, newPath)) {
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_RENAMES);
    req->path = oldPath;
    req->path2 = newPath;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/212第5条）：原先_wrename/rename的
           返回值被丢弃，源不存在时renames只把目标各级父目录建出来、静默返回，
           调用方以为已经搬完（CPython的os.renames抛FileNotFoundError）。 */
        raiseTwoPathError(listener, "renames", "cannot rename", oldPath, newPath,
                          req->errorNumber);
    }
    free(req);
}

void viola$os$replace(viola$lang$string *oldPath, viola$lang$string *newPath,
                      viola$threads$Listener *listener) {
    oldPath = VIOLA_STRING_NONNULL(oldPath);
    newPath = VIOLA_STRING_NONNULL(newPath);
    /* 入口级内嵌NUL检查（与rename同一口径，见.ai_changes/0.1/212二.8） */
    if (rejectNulTwoPath(listener, "replace", "cannot replace", oldPath, newPath)) {
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_REPLACE);
    req->path = oldPath;
    req->path2 = newPath;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（第267轮新增，见.ai_changes/0.1/266.txt二.9）。
           形状识别只针对源路径，与rename同一口径（见212二.9）；尾随分隔符
           指向文件时CPython给NotADirectoryError（同rename，见256五·D1）。 */
        raiseTwoPathError(listener, "replace", "cannot replace", oldPath, newPath,
                          refinePathError(oldPath, req->errorNumber, false, true));
    }
    free(req);
}

void viola$os$rmdir(viola$lang$string *path, viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8；无结果槽） */
    if (rejectNulPath(listener, "rmdir", "cannot remove directory", path)) {
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_RMDIR);
    req->path = path;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/209二.6；路径不存在时CPython为
           FileNotFoundError，目录非空时为OSError(ENOTEMPTY)）。目标不是目录时
           CRT给EINVAL（实测），refinePathError识别成ENOTDIR——CPython这里也是
           NotADirectoryError(errno=20)（见212二.9）。 */
        raisePathError(listener, "rmdir", "cannot remove directory", path,
                       refinePathError(path, req->errorNumber, true, false));
    }
    free(req);
}

/* 递归删除目录树（见.ai_changes/0.1/226二.15；CPython的对位是shutil.rmtree，不在
   os里，语义取自它）。形状（两平台实测对照见报告）：
     · 路径不存在（含空串）-> FileNotFoundError语义的文本（ENOENT）；
     · 路径存在但不是目录 -> NotADirectoryError语义的文本（ENOTDIR）；
     · 顶层是符号链接/junction -> OSError("Cannot call rmtree on a symbolic
       link")的措辞（哨兵码，见VIOLA_OS_ERROR_RMTREE_SYMLINK）；
     · 树里有删不掉的东西（Windows上的只读项最典型）-> 该错误的errno。
   ignoreErrors为true时不抛：失败的项被跳过、遍历继续（同shutil的ignore_errors，
   连"路径不存在/不是目录"也一并吞掉），result槽位本来就没有。 */
void viola$os$rmtree(viola$lang$string *path, viola$lang$bool ignoreErrors,
                     viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8；无结果槽） */
    if (rejectNulPath(listener, "rmtree", "cannot remove directory", path)) {
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_RMTREE);
    req->path = path;
    req->ignoreErrors = ignoreErrors;
    submitOrRun(req, listener);
    if (req->errorNumber == VIOLA_OS_ERROR_RMTREE_SYMLINK) {
        /* 符号链接的拒绝也走onexc链（见shutil的_rmtree_unsafe/_rmtree_impl：
           顶层是链接时onexc(os.path.islink, ...)后直接return、不删任何东西）：
           ignore_errors=True时被吞掉、链接**留在原地**，false时抛异常。故此处
           与下面一样按ignoreErrors取舍（2026-09-30实测3.14.4/3.14.7）。 */
        if (!ignoreErrors) {
            raiseRmtreeSymlinkError(listener, path);
        }
    } else if (req->errorNumber != 0 && !ignoreErrors) {
        raisePathError(listener, "rmtree", "cannot remove directory", path,
                       refinePathError(path, req->errorNumber, true, false));
    }
    free(req);
}

void viola$os$stat(viola$lang$string *path, viola$os$Stat **result,
                   viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8）：哨兵值是与失败路径同口径的
       全零Stat（见下面的说明）。 */
    if (rejectNulPath(listener, "stat", "cannot stat", path)) {
        *result = newStat();
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_STAT);
    req->path = path;
    req->resultStat = result;
    /* 跟随重解析点（见.ai_changes/0.1/216）：CPython的os.stat在Windows上跟随
       符号链接/junction（stat得到目标的信息），os.lstat不跟随。
       改前两者共用一个"按路径"的实现，都跟随——所以这里要显式置true，
       而viola$os$lstat保持newRequest清零的false。 */
    req->followLink = true;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/209二.6；CPython为FileNotFoundError）。
           result槽位仍是原口径的零Stat（不是NULL）：异常路径上生成的代码不会用它，
           而成功路径的值与改动前逐字节相同。形状识别见212二.9。 */
        raisePathError(listener, "stat", "cannot stat", path,
                       refinePathError(path, req->errorNumber, false, false));
    }
    free(req);
}

void viola$os$stat_float_times(viola$lang$bool useFloat, viola$threads$Listener *listener) {
    (void)useFloat;
    (void)listener;
    /* Python兼容保留接口：无操作 */
}

void viola$os$statvfs(viola$lang$string *path, viola$os$StatVFS **result,
                      viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8）：哨兵值是与失败路径同口径的
       全零StatVFS。 */
    if (rejectNulPath(listener, "statvfs", "cannot stat filesystem", path)) {
        *result = newStatVFS();
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_STATVFS);
    req->path = path;
    req->resultStatVFS = result;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/213二.5）：原先失败静默返回全零
           StatVFS，与"容量为0"无从区分。result槽位仍是全零StatVFS（不是NULL）
           ——异常路径上生成的代码不会用它。形状识别见212二.9。 */
        raisePathError(listener, "statvfs", "cannot stat filesystem", path,
                       refinePathError(path, req->errorNumber, true, false));
    }
    free(req);
}

void viola$os$tcgetpgrp(viola$lang$int32 fd, viola$lang$int32 *result,
                        viola$threads$Listener *listener) {
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_TCGETPGRP);
    req->fd = fd;
    req->resultInt = result;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/214二.14）：改前静默给-1
           （CPython的os.tcgetpgrp(999)抛OSError(EBADF)、非终端抛ENOTTY）。
           result槽位保持处理器写入的-1。Windows上是handleUnsupported，不上报。 */
        raiseFdError(listener, "tcgetpgrp",
                     "cannot get foreground process group of file descriptor", fd,
                     req->errorNumber);
    }
    free(req);
}

void viola$os$tcsetpgrp(viola$lang$int32 fd, viola$lang$int32 pgid,
                        viola$threads$Listener *listener) {
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_TCSETPGRP);
    req->fd = fd;
    req->pgid = pgid;
    submitOrRun(req, listener);
    free(req);
}

void viola$os$truncate(viola$lang$string *path, viola$lang$int64 length,
                       viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8；无结果槽）。CPython这里是
       ValueError（os.truncate('\0', 0)->ValueError），口径同stat（见216）。
       注：负长度**不**在这里拦——CPython在Windows上打开文件后什么都不做、
       在POSIX上由truncate(2)给EINVAL，两平台形状不同，故由处理器分流。 */
    if (rejectNulPath(listener, "truncate", "cannot truncate", path)) {
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_TRUNCATE);
    req->path = path;
    req->length = length;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/216；CPython为
           FileNotFoundError/PermissionError/OSError，形状识别见212二.9）。 */
        raisePathError(listener, "truncate", "cannot truncate", path,
                       refinePathError(path, req->errorNumber, false, false));
    }
    free(req);
}

void viola$os$ttyname(viola$lang$int32 fd, viola$lang$string **result,
                      viola$threads$Listener *listener) {
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_TTYNAME);
    req->fd = fd;
    req->resultString = result;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/214二.14）：改前静默给空串
           （CPython的os.ttyname(999)抛OSError(EBADF)、非终端抛ENOTTY）。
           result槽位保持处理器写入的空串。本平台差异：Windows侧的
           handleTtyname恒给空串、不置errorNumber，故那边仍是静默的
           （CPython在Windows上也没有os.ttyname）。 */
        raiseFdError(listener, "ttyname", "cannot get terminal name of file descriptor",
                     fd, req->errorNumber);
    }
    free(req);
}

void viola$os$unlink(viola$lang$string *path, viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8；无结果槽）。 */
    if (rejectNulPath(listener, "unlink", "cannot remove", path)) {
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_UNLINK);
    req->path = path;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/213二.5）：原先unlink的入口不检查
           errorNumber（本处理器与remove共用），删除不存在的文件静默无操作
           （CPython抛FileNotFoundError）。形状识别见212二.9。 */
        raisePathError(listener, "unlink", "cannot remove", path,
                       refinePathError(path, req->errorNumber, false, true));
    }
    free(req);
}

void viola$os$utime(viola$lang$string *path, viola$lang$uint32 atime, viola$lang$uint32 mtime,
                    viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8；无结果槽） */
    if (rejectNulPath(listener, "utime", "cannot set times of", path)) {
        return;
    }
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_UTIME);
    req->path = path;
    req->atime = atime;
    req->mtime = mtime;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/209二.6；路径不存在时CPython为
           FileNotFoundError）。形状识别见212二.9。 */
        raisePathError(listener, "utime", "cannot set times of", path,
                       refinePathError(path, req->errorNumber, false, false));
    }
    free(req);
}

void viola$os$write(viola$lang$int32 fd, viola$lang$string *data, viola$lang$uint32 *result,
                    viola$threads$Listener *listener) {
    data = VIOLA_STRING_NONNULL(data);
    viola$os$OsRequest *req = newRequest(VIOLA_OS_REQUEST_WRITE);
    req->fd = fd;
    req->data = data;
    req->resultU32 = result;
    submitOrRun(req, listener);
    if (req->errorNumber != 0) {
        /* 失败上报为可捕获异常（见.ai_changes/0.1/209二.6）：原先失败与"成功写0字节"
           都返回0，用户无从区分；现在一个字节都没写出去就失败时抛异常，空串
           （成功写0字节）仍返回0。
           result槽位保持处理器写入的0——异常路径上生成的代码不会用它。 */
        raiseFdError(listener, "write", "cannot write to file descriptor", fd,
                     req->errorNumber);
    }
    free(req);
}

/* ================= 进程与其他 ================= */

void viola$os$sleep(viola$lang$uint64 milliseconds, viola$threads$Listener *listener) {
    (void)listener;
#ifdef _WIN32
    Sleep((DWORD)milliseconds);
#else
    usleep((useconds_t)(milliseconds * 1000));
#endif
}

void viola$os$exit(viola$lang$int32 code, viola$threads$Listener *listener) {
    (void)listener;
    exit(code);
}

void viola$os$getEnv(viola$lang$string *name, viola$lang$string **result,
                     viola$threads$Listener *listener) {
    name = VIOLA_STRING_NONNULL(name);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/213二.11）：变量名含内嵌NUL时，转成
       宽/窄字符串会被截断，于是**另一个**变量名的值会被返回（实测
       getEnv("PATH\0junk")在旧口径下取到PATH自身的值）。212轮曾按"CPython的
       os.getenv对含NUL的名字返回None"而返回空串（见os.vla的例外说明），
       213二.11改为与其余入口级NUL检查同口径：上报非法路径异常
       （CPython在此抛ValueError，本库按EINVAL口径给文本——属有意偏离，
       见viola/os/path.c对路径族的分族说明）。哨兵值是空串。 */
    if (rejectNulPath(listener, "getEnv", "cannot read environment variable", name)) {
        *result = viola$lang$string$fromCharString("");
        return;
    }
#ifdef _WIN32
    /* 用宽字符接口：原先走ANSI版getenv，非ASCII变量名在ANSI代码页下匹配不到
       （返回空字符串），非ASCII的值会按ANSI字节被当成UTF-8解码而成为乱码
       （见.ai_changes/0.1/205）。
       现改用GetEnvironmentVariableW（经readEnvironmentWide）：与os.environ的
       set/unset（SetEnvironmentVariableW）读写同一份进程环境块。改用_wgetenv
       时，environ.unset之后getEnv仍会返回被删除变量的旧值（CRT保留了副本），
       两者口径不一致（见.ai_changes/0.1/267.txt的环境变量一节）。失败与不存在
       都按本函数原有口径给空串、不上报。 */
    wchar_t *wideName = toWide(name);
    viola$lang$bool found = false;
    DWORD environmentError = 0;
    wchar_t *value = readEnvironmentWide(wideName, &found, &environmentError);
    free(wideName);
    (void)found;
    if (value == NULL) {
        *result = viola$lang$string$fromCharString("");
        return;
    }
    *result = fromWideLength(value, wcslen(value));
    free(value);
#else
    char *nameText = viola$lang$string$toCharString(name);
    const char *value = getenv(nameText);
    free(nameText);
    *result = viola$lang$string$fromCharString(value != NULL ? value : "");
#endif
}

/* ================= 环境变量（os.environ类的方法体调用的原生辅助） =================
 * 语义与偏离见os.vla的environ类声明处。要点：
 *   · 读取的是**当前**进程环境（不缓存）；Windows上名字大小写无关（Win32环境
 *     API本身如此，与CPython的os.environ一致），POSIX上区分大小写；
 *   · get在"不存在"与"存在但值为空串"两种情形下都给空串，存在性由has区分
 *     （CPython用None区分，Viola没有None——有意偏离）；
 *   · 名字/值含内嵌'\0'时按getEnv的入口级NUL检查上报ValueError语义的异常
 *     （CPython的get/has对含NUL名字只当查不到，本库按用户裁定的"NUL即非法"
 *     口径上报，属有意偏离）；
 *   · set/unset的名字为空串或含'='时上报ValueError语义的异常（CPython报
 *     "illegal environment variable name"）；
 *   · 系统调用失败按errno上报OSError族（Windows的GetLastError经
 *     errnoFromWindowsError换算）。
 */
void viola$os$environGet(viola$lang$string *name, viola$lang$string **result,
                         viola$threads$Listener *listener) {
    name = VIOLA_STRING_NONNULL(name);
    if (rejectNulPath(listener, "environ.get", "cannot read environment variable", name)) {
        *result = viola$lang$string$fromCharString("");
        return;
    }
#ifdef _WIN32
    wchar_t *wideName = toWide(name);
    viola$lang$bool found = false;
    DWORD environmentError = 0;
    wchar_t *value = readEnvironmentWide(wideName, &found, &environmentError);
    free(wideName);
    if (environmentError != 0) {
        raisePathError(listener, "environ.get", "cannot read environment variable", name,
                       errnoFromWindowsError(environmentError));
        *result = viola$lang$string$fromCharString("");
        return;
    }
    if (value == NULL) {
        /* 不存在，或存在但值为空串：两种口径都是空串（用has区分） */
        (void)found;
        *result = viola$lang$string$fromCharString("");
        return;
    }
    *result = fromWideLength(value, wcslen(value));
    free(value);
#else
    char *nameText = viola$lang$string$toCharString(name);
    const char *value = getenv(nameText);
    free(nameText);
    *result = viola$lang$string$fromCharString(value != NULL ? value : "");
#endif
}

void viola$os$environHas(viola$lang$string *name, viola$lang$bool *result,
                         viola$threads$Listener *listener) {
    name = VIOLA_STRING_NONNULL(name);
    if (rejectNulPath(listener, "environ.has", "cannot read environment variable", name)) {
        *result = false;
        return;
    }
#ifdef _WIN32
    wchar_t *wideName = toWide(name);
    viola$lang$bool found = false;
    DWORD environmentError = 0;
    wchar_t *value = readEnvironmentWide(wideName, &found, &environmentError);
    free(value);
    free(wideName);
    if (environmentError != 0) {
        raisePathError(listener, "environ.has", "cannot read environment variable", name,
                       errnoFromWindowsError(environmentError));
        *result = false;
        return;
    }
    *result = found;
#else
    char *nameText = viola$lang$string$toCharString(name);
    *result = getenv(nameText) != NULL;
    free(nameText);
#endif
}

void viola$os$environSet(viola$lang$string *name, viola$lang$string *value,
                         viola$threads$Listener *listener) {
    name = VIOLA_STRING_NONNULL(name);
    value = VIOLA_STRING_NONNULL(value);
    if (rejectNulPath(listener, "environ.set", "cannot set environment variable", name)) {
        return;
    }
    if (rejectNulPath(listener, "environ.set", "cannot set environment variable", value)) {
        return;
    }
    if (environmentNameIsIllegal(name)) {
        raiseIllegalEnvironmentNameError(listener, "environ.set", name);
        return;
    }
#ifdef _WIN32
    wchar_t *wideName = toWide(name);
    wchar_t *wideValue = toWide(value);
    /* 空值合法（进程环境里保留"存在但为空串"，与CPython的os.environ一致）；
       SetEnvironmentVariableW只在value为NULL时删除变量。 */
    if (!SetEnvironmentVariableW(wideName, wideValue)) {
        DWORD environmentError = GetLastError();
        free(wideName);
        free(wideValue);
        raisePathError(listener, "environ.set", "cannot set environment variable", name,
                       errnoFromWindowsError(environmentError));
        return;
    }
    free(wideName);
    free(wideValue);
#else
    char *nameText = viola$lang$string$toCharString(name);
    char *valueText = viola$lang$string$toCharString(value);
    if (setenv(nameText, valueText, 1) != 0) {
        int environmentError = errno;
        free(nameText);
        free(valueText);
        raisePathError(listener, "environ.set", "cannot set environment variable", name,
                       environmentError);
        return;
    }
    free(nameText);
    free(valueText);
#endif
}

void viola$os$environUnset(viola$lang$string *name, viola$threads$Listener *listener) {
    name = VIOLA_STRING_NONNULL(name);
    if (rejectNulPath(listener, "environ.unset", "cannot unset environment variable",
                      name)) {
        return;
    }
    if (environmentNameIsIllegal(name)) {
        raiseIllegalEnvironmentNameError(listener, "environ.unset", name);
        return;
    }
#ifdef _WIN32
    wchar_t *wideName = toWide(name);
    if (!SetEnvironmentVariableW(wideName, NULL)) {
        DWORD environmentError = GetLastError();
        free(wideName);
        raisePathError(listener, "environ.unset", "cannot unset environment variable",
                       name, errnoFromWindowsError(environmentError));
        return;
    }
    free(wideName);
#else
    char *nameText = viola$lang$string$toCharString(name);
    if (unsetenv(nameText) != 0) {
        int environmentError = errno;
        free(nameText);
        raisePathError(listener, "environ.unset", "cannot unset environment variable",
                       name, environmentError);
        return;
    }
    free(nameText);
#endif
}

void viola$os$environKeys(viola$lang$string$$array **result,
                          viola$threads$Listener *listener) {
    viola$lang$string$$array *arr = newEmptyStringArray();
    viola$lang$uint64 capacity = 0;
    viola$lang$uint64 count = 0;
    /* POSIX分支不失败、用不到listener；Windows分支只在GetEnvironmentStringsW
       失败时用它上报 */
    (void)listener;
#ifdef _WIN32
    /* 快照：GetEnvironmentStringsW返回"名=值\0名=值\0\0"的整块（调用方负责
       FreeEnvironmentStringsW）。'='开头的条目是每驱动器当前目录的伪变量，
       CPython的os.environ同样不暴露它们（实测keys里没有这些项）。 */
    SetLastError(ERROR_SUCCESS);
    wchar_t *block = GetEnvironmentStringsW();
    if (block == NULL) {
        DWORD environmentError = GetLastError();
        *result = arr;
        raisePlainError(listener, "environ.keys",
                        "cannot enumerate environment variables",
                        errnoFromWindowsError(environmentError));
        return;
    }
    wchar_t *entry = block;
    while (*entry != L'\0') {
        wchar_t *equals = wcschr(entry, L'=');
        if (equals != NULL && equals != entry) {
            size_t nameLength = (size_t)(equals - entry);
            if (count >= capacity) {
                capacity = capacity == 0 ? 16 : capacity * 2;
                arr->data = (viola$lang$string **)viola$realloc(
                    arr->data, sizeof(viola$lang$string *) * (size_t)capacity);
            }
            arr->data[count++] = fromWideLength(entry, nameLength);
        }
        entry += wcslen(entry) + 1;
    }
    FreeEnvironmentStringsW(block);
#else
    /* POSIX的environ是NUL结尾的"名=值"指针数组；名字是第一个'='之前的部分。
       空名条目（"=值"）跳过（Windows侧同样跳过，保持两平台一致）。 */
    extern char **environ;
    char **entry;
    for (entry = environ; entry != NULL && *entry != NULL; entry++) {
        char *equals = strchr(*entry, '=');
        if (equals != NULL && equals != *entry) {
            size_t nameLength = (size_t)(equals - *entry);
            if (count >= capacity) {
                capacity = capacity == 0 ? 16 : capacity * 2;
                arr->data = (viola$lang$string **)viola$realloc(
                    arr->data, sizeof(viola$lang$string *) * (size_t)capacity);
            }
            arr->data[count++] = viola$lang$string$fromCharStringN(*entry, nameLength);
        }
    }
#endif
    arr->size = count;
    *result = arr;
}

void viola$os$time(viola$lang$uint64 *result, viola$threads$Listener *listener) {
    (void)listener;
#ifdef _WIN32
    /* 返回Unix时间戳（毫秒），与os.vla第204行的注释一致。
       原先用GetTickCount64（自系统启动以来的毫秒数，不是Unix时间戳），
       与POSIX分支及文档都不符（见.ai_changes/0.1/205）。 */
    FILETIME ft;
    ULARGE_INTEGER li;
    GetSystemTimeAsFileTime(&ft);
    li.LowPart = ft.dwLowDateTime;
    li.HighPart = ft.dwHighDateTime;
    /* FILETIME是1601-01-01起的100纳秒数；减UNIX纪元与1601年的差11644473600秒 */
    *result = (viola$lang$uint64)(li.QuadPart / 10000ULL - 11644473600000ULL);
#else
    struct timeval tv;
    gettimeofday(&tv, NULL);
    *result = (viola$lang$uint64)tv.tv_sec * 1000 + (viola$lang$uint64)tv.tv_usec / 1000;
#endif
}

void viola$os$system(viola$lang$string *command, viola$lang$int32 *result,
                     viola$threads$Listener *listener) {
    command = VIOLA_STRING_NONNULL(command);
    /* 入口级内嵌NUL检查（见.ai_changes/0.1/212二.8）：命令行里的NUL会被命令外壳
       截断，执行的将是**另一条**命令（CPython的os.system对含NUL的命令抛
       ValueError）。哨兵值与system失败一致（-1）。 */
    if (rejectNulPath(listener, "system", "cannot run command", command)) {
        *result = -1;
        return;
    }
    char *cmdText = viola$lang$string$toCharString(command);
    *result = system(cmdText);
    free(cmdText);
}
