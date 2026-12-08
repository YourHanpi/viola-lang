/* -*- coding: utf-8 -*-
 * Viola路径处理运行库。
 *
 * 命名空间：viola.os.path（C标识符前缀 viola$os$path$）。
 * Windows使用反斜杠语义（同时接受正斜杠），POSIX使用正斜杠语义，
 * 通过条件编译处理。路径算法直接作用于UTF-16单元，两种平台共用。
 * 涉及文件系统查询的函数（exists、isdir、getsize、realpath、
 * samefile等）由子线程发送请求、主线程串行执行（模型同viola/io/file.c）。
 *
 * 失败上报（见.ai_changes/0.1/210一.7、二.7，212二.9、二.10，213二.10、二.13）：
 * 按CPython的口径**分族**处理：
 *   · 谓词族（exists/isdir/isfile/islink/ismount）**吞掉一切失败**，一律返回
 *     false——包括OSError（同CPython的os.path.exists/os.path.isdir等）。
 *     含NUL的路径必须在提交请求之前就返回false：转宽字符串时NUL之后的部分会被
 *     丢掉，系统调用作用在与调用方给出的**不同**的路径上（实测旧口径下
 *     exists("真实文件\0尾巴")为true）。**例外**都在ismount上、且**只限Windows**：
 *     路径含内嵌NUL时抛异常（见213二.10、225二.5，CPython的ntpath.ismount在那里
 *     由_getvolumepathname抛ValueError；POSIX侧同posixpath.ismount，给false）；
 *     驱动器不存在/未就绪（GetVolumePathNameW失败）时也抛异常
 *     （见224二.8，CPython在那里抛FileNotFoundError；POSIX侧从不抛）。
 *   · 取值族（getsize/getatime/getmtime/getctime/realpath/samefile/
 *     sameopenfile）任何失败都抛出可被Viola层try/catch捕获的异常，文本含函数名、
 *     动作、路径与strerror原因（权限EACCES、路径过长ENAMETOOLONG、ENOTDIR、
 *     非法路径EINVAL、IO错误，以及自213二.13起的"目标不存在"ENOENT——CPython在
 *     getsize/getatime/getmtime/getctime/samefile对缺失路径抛FileNotFoundError；
 *     212轮曾把ENOENT当正常否定而返回0/false）。
 *     **唯一保留**的ENOENT口径是realpath：CPython的realpath(strict=False)对缺失
 *     路径返回规范化后的路径、不抛异常，本库同样退回"规范化后原样返回"
 *     （见handleRealPath与reportPathFailure的strict参数）。216轮起POSIX分支是
 *     posixpath.realpath（非strict）的逐分量lstat移植——非strict把循环里的
 *     OSError**全部吞掉**，故除getcwd失败外一次也不上报（见realPathResolve）。
 * 纯字符串运算（join/normpath/dirname/basename/abspath/commonpath/split/
 * splitext/isabs/commonprefix）不访问文件系统、没有"系统调用失败"这一
 * 状态，保持原口径（失败给空串/false）。
 * 例外与补充（见.ai_changes/0.1/223二.12、二.13）：
 *   · abspath含内嵌'\0'时抛异常（NUL会被GetFullPathNameW截断而解析到另一个
 *     真实路径上，与realpath/ismount同口径）；
 *   · ismount在Windows上不再是纯语法判定：它按ntpath.ismount的算法先abspath、
 *     再splitroot，最后一步用GetVolumePathNameW识别"挂载到目录的卷"；
 *     最后一步失败（驱动器不存在/未就绪）时自224二.8起抛异常（同CPython的
 *     FileNotFoundError）；POSIX侧保持posixpath.ismount口径：一切失败都吞掉
 *     给false、从不抛异常（含内嵌NUL，见225二.5；Windows侧对NUL仍抛，见213二.10）；
 *   · exists在Windows上把设备名（nul/CON/conin$/conout$）与"\\.\"/"\\?\ "
 *     命名空间路径识别为存在（_waccess对它们给EINVAL，改用CreateFileW探测）。
 *
 * 上报路径：处理器把失败时的errno写进请求结构体的errorNumber（成功保持0；
 * errno是线程局部的，故必须在失败时立即取走），公开入口在submitOrRun返回后
 * 据errorNumber构造异常并写入listener->exception——与viola/io/file.c的
 * viola$io$file$open、viola/os.c的raisePathError同一模型（异常构造发生在
 * 调用方线程上，异步包装体native_async.c同样在原生调用之后读
 * listener->exception）。
 *
 * 平台移植性（见.ai_changes/0.1/213二.15）：同os.c——系统头文件之后#undef glibc
 * 的st_atime/st_mtime/st_ctime宏（它们会与Viola侧wrapper类Stat的同名字段相撞），
 * 读struct stat的时间戳走STAT_ATIME_SEC/STAT_MTIME_SEC/STAT_CTIME_SEC。
 */
#include "../lang/global_resource_manager.h"
#include "../lang/string.h"
#include "../threads.h"

#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <sys/stat.h>

#ifdef _WIN32
#include <windows.h>
#include <io.h>
#include <wchar.h>
#else
#include <unistd.h>
#include <limits.h>
#include <sched.h>
/* expanduser的"~user"/HOME缺失时的用户查询（posixpath.expanduser用pwd模块，见
   .ai_changes/0.1/240.txt二.4） */
#include <pwd.h>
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

/* ================= 全局变量（path.vla中的默认参数） ================= */
/* relpath的start默认值"."：与viola/os.c的fdopen默认参数同一写法——引用计数为1
   使清理代码不会释放该静态对象，数据指向静态数组，$dataStatic置0（静态对象
   永不归零，故不会free）。 */
static viola$lang$string _viola_os_path_default_relpath_start = {
    1, NULL, (viola$lang$ptr)&viola$lang$type$string$$tag, 1,
    (viola$lang$uint16 *)&(viola$lang$uint16[]){ '.' }, 0
};
viola$lang$string *viola$os$path$relpath$$default$start =
    &_viola_os_path_default_relpath_start;

/* ================= 基本工具 ================= */

static viola$lang$uint16 pathSepChar(void) {
#ifdef _WIN32
    return (viola$lang$uint16)'\\';
#else
    return (viola$lang$uint16)'/';
#endif
}

/* 是否为路径分隔符（Windows上正斜杠与反斜杠均视为分隔符） */
static viola$lang$bool isSep(viola$lang$uint16 c) {
#ifdef _WIN32
    return c == (viola$lang$uint16)'/' || c == (viola$lang$uint16)'\\';
#else
    return c == (viola$lang$uint16)'/';
#endif
}

/* 注：原有一个"只有ismount的驱动器根判定要用"的isAlphaUnit（ASCII字母判定）
   随本轮ismount改成CPython的abspath+splitroot算法而失去调用者，已删除
   （见.ai_changes/0.1/223二.13）。 */

#ifndef _WIN32
/* 前导分隔符个数：POSIX的normpath判断根形态（前导斜杠）要用；Windows上根前缀由
   splitRoot给出，没有调用者（不套#ifndef的话Windows编译会报-Wunused-function） */
static viola$lang$uint64 leadingSepCount(const viola$lang$string *s) {
    viola$lang$uint64 i = 0;
    while (i < s->length && isSep(s->data[i])) {
        i++;
    }
    return i;
}
#endif

/* 由UTF-16单元构造新字符串（不带结尾NUL），新对象引用计数为1 */
static viola$lang$string *newStringFromUnits(const viola$lang$uint16 *data, viola$lang$uint64 length) {
    /* 分配走OOM助手：紧随其后逐个写入字段与内容，无回退（见.ai_changes/0.1/207五.2） */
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

/* 把'/'统一为平台分隔符（POSIX上分隔符本就是'/'，内容原样复制）。与ntpath各函数
   先把path.replace(altsep, sep)再计算的步骤对应（见.ai_changes/0.1/209）。 */
static viola$lang$string *withPlatformSeps(const viola$lang$string *s) {
#ifdef _WIN32
    /* 分配走OOM助手（元素个数乘元素大小由助手做溢出检查）：随后逐单元写入，
       无回退（见.ai_changes/0.1/207五.2） */
    viola$lang$uint16 *units = (viola$lang$uint16 *)viola$mallocArray(
        s->length + 1, sizeof(viola$lang$uint16));
    for (viola$lang$uint64 i = 0; i < s->length; i++) {
        units[i] = (s->data[i] == (viola$lang$uint16)'/') ? (viola$lang$uint16)'\\'
                                                         : s->data[i];
    }
    viola$lang$string *result = newStringFromUnits(units, s->length);
    free(units);
    return result;
#else
    return newStringFromUnits(s->data, s->length);
#endif
}

/* 连接两个字符串（结果为新对象），直接调用string.__add__实现 */
static viola$lang$string *concatStrings(viola$lang$string *a, viola$lang$string *b,
                                        viola$threads$Listener *listener) {
    viola$lang$string *result = NULL;
    viola$lang$string$__add__$_0(a, b, &result, listener);
    return result;
}

#ifdef _WIN32
/* Viola字符串（UTF-16）转宽字符串（调用方负责释放） */
static wchar_t *toWide(const viola$lang$string *s) {
    if (s == NULL) {
        return NULL;
    }
    /* 分配走OOM助手：紧随其后逐单元写入，无回退（见.ai_changes/0.1/207五.2） */
    wchar_t *w = (wchar_t *)viola$mallocArray(s->length + 1, sizeof(wchar_t));
    for (viola$lang$uint64 i = 0; i < s->length; i++) {
        w[i] = (wchar_t)s->data[i];
    }
    w[s->length] = L'\0';
    return w;
}

/* 宽字符串转Viola字符串 */
static viola$lang$string *fromWide(const wchar_t *w) {
    size_t len = wcslen(w);
    /* 分配走OOM助手：紧随其后逐单元写入（len为0时也返回可写块），
       无回退（见.ai_changes/0.1/207五.2） */
    viola$lang$uint16 *units =
        (viola$lang$uint16 *)viola$mallocArray(len, sizeof(viola$lang$uint16));
    for (size_t i = 0; i < len; i++) {
        units[i] = (viola$lang$uint16)w[i];
    }
    viola$lang$string *s = newStringFromUnits(units, (viola$lang$uint64)len);
    free(units);
    return s;
}
#endif

/* 路径的（驱动器/UNC前缀, 根, 尾部）三元组，三段长度之和等于整个路径的长度。
   口径与Python的ntpath.splitroot一致（见.ai_changes/0.1/207五.4）：
   - "C:a"→(2,0,1)、"C:\\a"→(2,1,1)：驱动器前缀，或再跟一个根分隔符；
   - "//server/share/x"→(14,1,1)：UNC的驱动器部分直到共享名之后的那个分隔符；
   - 扩展UNC（"\\\\?\\UNC\\srv\\shr\\x"）跳过前8个单元再看共享名，
     设备路径（"\\\\?\\C:\\a"）则按普通的两个前导分隔符规则处理；
   - "//"、"//server"（缺共享名）→整个路径都算驱动器部分，根与尾部为空；
   - 前导单个分隔符→根长度为1（POSIX上同理）。
   注意"1:/a"（冒号前不必是字母）也按驱动器前缀处理，与ntpath一致。 */
typedef struct {
    viola$lang$uint64 driveLen;
    viola$lang$uint64 rootLen;
    viola$lang$uint64 tailLen;
} viola$os$path$SplitRoot;

/* 单个UTF-16单元的"大写"形式（用于驱动器前缀的大小写无关比较）。
   Windows上走系统的大小写映射（CharUpperW），`Ä`/`ä`这类非ASCII盘符
   因而与ntpath.join的Unicode `.lower()` 口径一致；原先只转A-Z，非ASCII
   盘符被当成跨盘、join丢弃前段（见.ai_changes/0.1/254五·255.13）。
   POSIX上路径区分大小写，这里保持ASCII口径即可（该比较只在Windows分支使用）。 */
static viola$lang$uint16 upperUnit(viola$lang$uint16 c) {
#ifdef _WIN32
    wchar_t buffer[2];
    buffer[0] = (wchar_t)c;
    buffer[1] = L'\0';
    CharUpperW(buffer);
    return (viola$lang$uint16)buffer[0];
#else
    if (c >= (viola$lang$uint16)'a' && c <= (viola$lang$uint16)'z') {
        return (viola$lang$uint16)(c - (viola$lang$uint16)32);
    }
    return c;
#endif
}

#ifdef _WIN32
/* 前8个单元是否为"\\?\UNC\"（大小写无关）。'/'与'\\'都算分隔符，与ntpath先把
   '/'换成'\\'再比较前8个单元等价。 */
static viola$lang$bool isExtendedUncPrefix(const viola$lang$string *s) {
    if (s->length < 8) {
        return false;
    }
    if (!isSep(s->data[0]) || !isSep(s->data[1]) ||
        s->data[2] != (viola$lang$uint16)'?' || !isSep(s->data[3])) {
        return false;
    }
    return upperUnit(s->data[4]) == (viola$lang$uint16)'U' &&
           upperUnit(s->data[5]) == (viola$lang$uint16)'N' &&
           upperUnit(s->data[6]) == (viola$lang$uint16)'C' && isSep(s->data[7]);
}
#endif

/* 按ntpath.splitroot的口径切出（驱动器, 根, 尾部）三段的长度（见.ai_changes/0.1/207五.4） */
static viola$os$path$SplitRoot splitRoot(const viola$lang$string *path) {
    viola$os$path$SplitRoot sr;
    sr.driveLen = 0;
    sr.rootLen = 0;
    sr.tailLen = path->length;
#ifdef _WIN32
    if (path->length >= 1 && isSep(path->data[0])) {
        if (path->length >= 2 && isSep(path->data[1])) {
            /* UNC/设备路径：驱动器部分到共享名之后的那个分隔符为止 */
            viola$lang$uint64 start = isExtendedUncPrefix(path) ? 8 : 2;
            viola$lang$uint64 index = start;
            viola$lang$uint64 index2;
            while (index < path->length && !isSep(path->data[index])) {
                index++;
            }
            if (index >= path->length) {
                /* 缺共享名（"//"、"//server"）：整个路径都算驱动器部分 */
                sr.driveLen = path->length;
                sr.tailLen = 0;
                return sr;
            }
            index2 = index + 1;
            while (index2 < path->length && !isSep(path->data[index2])) {
                index2++;
            }
            if (index2 >= path->length) {
                sr.driveLen = path->length;
                sr.tailLen = 0;
                return sr;
            }
            sr.driveLen = index2;
            sr.rootLen = 1;
            sr.tailLen = path->length - index2 - 1;
            return sr;
        }
        sr.rootLen = 1;
        sr.tailLen = path->length - 1;
        return sr;
    }
    if (path->length >= 2 && path->data[1] == (viola$lang$uint16)':') {
        sr.driveLen = 2;
        if (path->length >= 3 && isSep(path->data[2])) {
            sr.rootLen = 1;
            sr.tailLen = path->length - 3;
        } else {
            sr.tailLen = path->length - 2;
        }
        return sr;
    }
#else
    if (path->length >= 1 && isSep(path->data[0])) {
        sr.rootLen = 1;
        sr.tailLen = path->length - 1;
    }
#endif
    return sr;
}

/* 取路径的[index, index+length)段为新字符串；空段返回空串，不把内部指针拿去做
   "NULL+0"运算（见.ai_changes/0.1/207五.2）。path为NULL时按空串处理。 */
static viola$lang$string *partOf(const viola$lang$string *path, viola$lang$uint64 index,
                                 viola$lang$uint64 length) {
    if (path == NULL || length == 0) {
        return newStringFromUnits(NULL, 0);
    }
    return newStringFromUnits(path->data + index, length);
}

/* 取路径的三段为新字符串（驱动器/根/尾部），供join使用 */
static void splitRootParts(const viola$lang$string *path, viola$lang$string **drive,
                           viola$lang$string **root, viola$lang$string **tail) {
    viola$os$path$SplitRoot sr;
    if (path == NULL) {
        sr.driveLen = 0;
        sr.rootLen = 0;
        sr.tailLen = 0;
    } else {
        sr = splitRoot(path);
    }
    *drive = partOf(path, 0, sr.driveLen);
    *root = partOf(path, sr.driveLen, sr.rootLen);
    *tail = partOf(path, sr.driveLen + sr.rootLen, sr.tailLen);
}

/* 递减引用计数，归零才析构（见.ai_changes/0.1/191） */
static void releaseLocalString(viola$lang$string *s, viola$threads$Listener *listener) {
    if (s != NULL && viola$lang$refcount_dec(&s->$refCount) == 0) {
        viola$lang$string$__del__$_0(s, listener);
    }
}

/* ================= 失败上报（见.ai_changes/0.1/210一.7、二.7） ================= */

/* 按类别构造异常并写入listener->exception：文本由调用方给出（UTF-8字节序列，
   fromCharString按UTF-8解码为内部的UTF-16表示，由lang/exception.c的
   viola$lang$exception$raiseKind完成）。与viola/os.c的raiseOsError、
   io/file.c的raiseFileError同一条路径：生成的调用点在原生调用之后读
   listener->exception，异常由此进入Viola层的try/catch；异步包装体
   （native_async.c）同样在原生调用之后取走它并重新发布。
   listener为NULL时静默返回（正常路径不会发生）。

   227轮起按CPython的分族抛出（见.ai_changes/0.1/227二.1）：原先一律抛
   viola.lang.exception.Exception基类，而CPython对这些失败抛ValueError/
   OSError家族，移植代码里的`catch (ValueError)`/`catch (OSError)`因而接不到。
   kind由各helper按CPython 3.14的实测行为选定：errno式失败走
   viola$lang$exception$kindForErrno（本文件已把平台错误码先换算成标准errno），
   路径含内嵌NUL走VIOLA$EXC_VALUE_ERROR。**文本一字未动**。 */
static void raiseOsError(viola$threads$Listener *listener, viola$lang$exception$Kind kind,
                         const char *message) {
    viola$lang$exception$raiseKind(listener, kind, message);
}

/* 异常文本里单个路径的最大字节数。超长路径（如"路径过长"失败现场，见
   ENAMETOOLONG）会把定长的消息缓冲整个占满、把**原因文本**挤掉；而口径要求
   文本必须同时含函数名、动作、路径与原因（见.ai_changes/0.1/210一.7），
   故超出部分截断并加省略号，保证原因始终可见。 */
#define VIOLA_PATH_MESSAGE_PATH_MAX 200

/* 把路径写成消息用的UTF-8文本（超长则截断，且不切在多字节序列中间）。
   调用方的buffer必须至少有 VIOLA_PATH_MESSAGE_PATH_MAX + 4 字节；
   路径为NULL时写"?"。 */
static void pathTextForMessage(const viola$lang$string *path, char *buffer, size_t size) {
    /* NULL归一来的空串在报文里显示为<NULL>（见.ai_changes/0.1/235二.6） */
    char *text = viola$lang$string$toDisplayCharString(path);
    size_t full;
    size_t n;
    if (text == NULL) {
        snprintf(buffer, size, "?");
        return;
    }
    full = strlen(text);
    n = full > VIOLA_PATH_MESSAGE_PATH_MAX ? VIOLA_PATH_MESSAGE_PATH_MAX : full;
    /* 不切在UTF-8序列中间：continuation字节(10xxxxxx)不能作为结尾 */
    while (n > 0 && (((unsigned char)text[n] & 0xC0) == 0x80)) {
        n--;
    }
    memcpy(buffer, text, n);
    if (n < full) {
        buffer[n] = '.';
        buffer[n + 1] = '.';
        buffer[n + 2] = '.';
        buffer[n + 3] = '\0';
    } else {
        buffer[n] = '\0';
    }
    free(text);
}

/* 单路径操作失败的异常文本：给出函数名、动作、路径与errno文本（errno为0时
   给出"unknown error"）。格式与viola/os.c的raisePathError、io/file.c的
   raiseOpenError一致（"X failed: ..."），路径按toCharString的UTF-8口径给出，
   非ASCII路径不会变成乱码；含内嵌NUL的路径只打印NUL之前的部分（见
   raiseInvalidPathError，那里的原因文本会说明这一点）；超长路径截断到
   VIOLA_PATH_MESSAGE_PATH_MAX字节并加省略号，以免挤掉原因文本。
   异常类按errno选（见.ai_changes/0.1/227二.1）：与CPython一致，ENOENT ->
   FileNotFoundError、EEXIST -> FileExistsError、EACCES/EPERM -> PermissionError、
   EISDIR -> IsADirectoryError、ENOTDIR -> NotADirectoryError，其余落到OSError。 */
static void raisePathError(viola$threads$Listener *listener, const char *functionName,
                           const char *verb, const viola$lang$string *path,
                           int errorNumber) {
    char message[512];
    char pathText[VIOLA_PATH_MESSAGE_PATH_MAX + 4];
    const char *reason = errorNumber != 0 ? strerror(errorNumber) : "unknown error";
    pathTextForMessage(path, pathText, sizeof(pathText));
    snprintf(message, sizeof(message), "%s failed: %s '%s': %s", functionName, verb,
             pathText, reason);
    raiseOsError(listener, viola$lang$exception$kindForErrno(errorNumber), message);
}

/* 双路径操作（samefile）失败的异常文本：两个路径都给出。
   异常类按errno选（见.ai_changes/0.1/227二.1）：CPython的os.path.samefile对缺失的
   任一路径抛FileNotFoundError，与单路径族同口径。 */
static void raiseTwoPathError(viola$threads$Listener *listener, const char *functionName,
                              const char *verb, const viola$lang$string *path,
                              const viola$lang$string *path2, int errorNumber) {
    char message[640];
    char pathText[VIOLA_PATH_MESSAGE_PATH_MAX + 4];
    char pathText2[VIOLA_PATH_MESSAGE_PATH_MAX + 4];
    const char *reason = errorNumber != 0 ? strerror(errorNumber) : "unknown error";
    pathTextForMessage(path, pathText, sizeof(pathText));
    pathTextForMessage(path2, pathText2, sizeof(pathText2));
    snprintf(message, sizeof(message), "%s failed: %s '%s' and '%s': %s", functionName, verb,
             pathText, pathText2, reason);
    raiseOsError(listener, viola$lang$exception$kindForErrno(errorNumber), message);
}

/* 描述符对操作（sameopenfile）失败的异常文本。
   异常类按errno选（见.ai_changes/0.1/227二.1）。 */
static void raiseTwoFdError(viola$threads$Listener *listener, const char *functionName,
                            const char *verb, viola$lang$int32 fd, viola$lang$int32 fd2,
                            int errorNumber) {
    char message[256];
    const char *reason = errorNumber != 0 ? strerror(errorNumber) : "unknown error";
    snprintf(message, sizeof(message), "%s failed: %s %d and %d: %s", functionName, verb,
             (int)fd, (int)fd2, reason);
    raiseOsError(listener, viola$lang$exception$kindForErrno(errorNumber), message);
}

/* 非法路径（含内嵌的'\0'）的异常文本：转成C字符串/宽字符串时NUL会被截断，
   系统调用会作用在与调用方给出的**不同的**路径上，故这是真正的失败而不是
   "目标不存在"（CPython对这类路径抛ValueError("embedded null byte")）。
   路径只打印NUL之前的部分，原因给出strerror(EINVAL)并补一句说明。
   异常类是ValueError（见.ai_changes/0.1/227二.1）：参数值本身不合法，
   与errno式的系统调用失败不是一类（CPython实测：os.path.getsize("a\0b") ->
   ValueError("embedded null character")）。 */
static void raiseInvalidPathError(viola$threads$Listener *listener, const char *functionName,
                                  const char *verb, const viola$lang$string *path) {
    char message[512];
    char *pathText = viola$lang$string$toDisplayCharString(path);
    snprintf(message, sizeof(message), "%s failed: %s '%s': %s (path contains a NUL character)",
             functionName, verb, pathText != NULL ? pathText : "?", strerror(EINVAL));
    free(pathText);
    raiseOsError(listener, VIOLA$EXC_VALUE_ERROR, message);
}

/* 路径是否含内嵌的'\0'（U+0000）。有则系统调用只会看到NUL之前的部分，
   属于非法路径（见raiseInvalidPathError）。 */
static viola$lang$bool pathHasNul(const viola$lang$string *path) {
    for (viola$lang$uint64 i = 0; path != NULL && i < path->length; i++) {
        if (path->data[i] == (viola$lang$uint16)0) {
            return true;
        }
    }
    return false;
}

/* 失败的errno是否为"目标不存在"。自213二.13起，取值族里**只有realpath**
   把ENOENT当正常答案（CPython的strict=False对缺失路径返回规范化路径、
   不抛异常，见reportPathFailure的strict参数与realpath入口）；getsize/
   getatime/getmtime/getctime/samefile改为上报（CPython在这几处对缺失路径抛
   FileNotFoundError），故它们不再经过本判定。
   注：Windows的CRT把"把文件当目录用"（ERROR_PATH_NOT_FOUND）与过长路径也报成
   ENOENT，与"缺失目录下的缺失文件"逐字节相同（实测见报告）；自212二.9起由
   refinePathError在errno之外再实地查询一次，把这两种形状改写成POSIX口径的
   ENOTDIR/ENAMETOOLONG（此后本判定不再认它，于是照常上报）。
   谓词族（exists/isdir/isfile/islink）自212二.10起按CPython口径吞掉一切失败、
   一律返回false，不经过这里也不经过refinePathError（见各谓词入口）；
   ismount的两条例外都**只在Windows上**：自213二.10起"路径含内嵌NUL"（抛异常；
   自225二.5起POSIX侧同posixpath给false），自224二.8起还有"驱动器不存在/未就绪"
   （本判定只被isNotFoundError/isReportableError的
   既有使用面看到，ismount走的是strict=true的reportPathFailure，不受这里影响）。 */
static viola$lang$bool isNotFoundError(int errorNumber) {
    return errorNumber == ENOENT;
}

/* 是否需要上报异常（"目标不存在"以外的一切失败）。剩下的用户是描述符族
   （sameopenfile的处理器与reportFdFailure）与非严格模式的单路径上报
   （realpath）——它们都把ENOENT当正常答案。 */
static viola$lang$bool isReportableError(int errorNumber) {
    return errorNumber != 0 && !isNotFoundError(errorNumber);
}

/* 两个字符串内容是否相同 */
static viola$lang$bool stringsEqual(const viola$lang$string *a, const viola$lang$string *b) {
    viola$lang$uint64 i;
    if (a->length != b->length) {
        return false;
    }
    for (i = 0; i < a->length; i++) {
        if (a->data[i] != b->data[i]) {
            return false;
        }
    }
    return true;
}

/* 两个字符串内容是否相同（大小写无关；join按Windows口径比较驱动器前缀） */
static viola$lang$bool stringsEqualIgnoreCase(const viola$lang$string *a,
                                              const viola$lang$string *b) {
    viola$lang$uint64 i;
    if (a->length != b->length) {
        return false;
    }
    for (i = 0; i < a->length; i++) {
        if (upperUnit(a->data[i]) != upperUnit(b->data[i])) {
            return false;
        }
    }
    return true;
}

/* ================= 纯字符串路径操作 ================= */

void viola$os$path$isabs(viola$lang$string *path, viola$lang$bool *result,
                         viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    (void)listener;
#ifdef _WIN32
    /* 与ntpath.isabs（CPython 3.14）逐字一致（见.ai_changes/0.1/207五.4、223二.13）：
       取前3个单元、把'/'换成'\\'后，以":\\"（第2单元是冒号、第3单元是分隔符）或
       "\\\\"（两个前导分隔符）开头才算绝对路径。
       "C:\\"、"1:/"这类"驱动器+根分隔符"与UNC（"//server"）是绝对路径；
       "C:"、"C:a"、"C:."、"a:b"这类驱动器相对路径不是（原先只要有驱动器前缀就算）。
       驱动器前缀的冒号前不必是字母，故这里直接看前3个单元、不走splitRoot的
       驱动器前缀切分（见.ai_changes/0.1/209）。
       **单前导分隔符（"/"、"\\"、"/a"、"\\a\\b"）自本轮起判为相对路径**：Python 3.13
       起ntpath把s[:3]换成"\\"后按上表判定，单分隔符不再算绝对（本库原先沿用旧口径，
       与同库的ismount对"根"的判定自相矛盾——isabs("/")=true而ismount("/")=false，
       见.ai_changes/0.1/223二.13的答复"前者应当统一"）。 */
    viola$lang$bool driveRooted = path->length >= 3 &&
                                  path->data[1] == (viola$lang$uint16)':' &&
                                  isSep(path->data[2]);
    viola$lang$bool uncRooted = path->length >= 2 && isSep(path->data[0]) &&
                                isSep(path->data[1]);
    *result = driveRooted || uncRooted;
#else
    *result = path->length >= 1 && isSep(path->data[0]);
#endif
}

void viola$os$path$dirname(viola$lang$string *path, viola$lang$string **result,
                           viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    (void)listener;
    /* 与ntpath.dirname口径一致（见.ai_changes/0.1/207五.4）：先按splitroot切出驱动器/
       根前缀，再在尾部里回扫最后一个分隔符；目录部分末尾的分隔符全部去掉
       （dirname("x/")=="x"、dirname("a//b")=="a"、dirname("a/b/")=="a/b"），
       而驱动器/UNC前缀本身保持原样（dirname("//server/share")=="//server/share"）。
       原先目录部分整体保留末尾分隔符并丢掉驱动器前缀之外的根，
       dirname("x/")得空串、dirname("//server/share")得"//server"，见.ai_changes/0.1/207。 */
    viola$os$path$SplitRoot sr = splitRoot(path);
    viola$lang$uint64 tailStart = sr.driveLen + sr.rootLen;
    viola$lang$uint64 end = path->length;
    while (end > tailStart && !isSep(path->data[end - 1])) {
        end--;
    }
#ifdef _WIN32
    while (end > tailStart && isSep(path->data[end - 1])) {
        end--;
    }
#else
    /* POSIX侧按posixpath.split的口径（见225二.5的差分测试）：head是不含尾随
       分隔符的前缀，**但head全由分隔符组成时原样保留**——CPython对
       "//"、"///"、"//.."、"///a"这类路径的head正是"全是分隔符"，
       posixpath刻意不动它（POSIX规定以两个前导斜杠开头的路径名"由实现
       定义"，CPython保留这两个斜杠）。本库原先一律截到根分隔符（rootLen=1）
       为止，于是dirname("//")=="/"、dirname("///a")=="/"、split("//..")==
       ("/","..")，与posixpath的("//"、"///"、("//",".."))不一致。 */
    viola$lang$bool allSeps = true;
    for (viola$lang$uint64 i = 0; i < end; i++) {
        if (!isSep(path->data[i])) {
            allSeps = false;
            break;
        }
    }
    if (!allSeps) {
        while (end > tailStart && isSep(path->data[end - 1])) {
            end--;
        }
    }
#endif
    *result = partOf(path, 0, end);
}

void viola$os$path$basename(viola$lang$string *path, viola$lang$string **result,
                            viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    (void)listener;
    /* 与ntpath.basename口径一致（见.ai_changes/0.1/207五.4）：尾部里最后一个分隔符
       之后的全部内容，分隔符在末尾时为空串（basename("x/")==""、
       basename("a/b/")==""），驱动器/UNC前缀本身不算文件名
       （basename("C:a")=="a"、basename("//server/share")==""）。
       原先会先去掉末尾分隔符再取最后一段，于是basename("x/")=="x"、
       basename("//server/share")=="share"，见.ai_changes/0.1/207。 */
    viola$os$path$SplitRoot sr = splitRoot(path);
    viola$lang$uint64 tailStart = sr.driveLen + sr.rootLen;
    viola$lang$uint64 start = path->length;
    while (start > tailStart && !isSep(path->data[start - 1])) {
        start--;
    }
    *result = partOf(path, start, path->length - start);
}

void viola$os$path$split(viola$lang$string *path, viola$lang$string$$array **result,
                         viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    viola$lang$string *head = NULL;
    viola$lang$string *tail = NULL;
    viola$os$path$dirname(path, &head, listener);
    viola$os$path$basename(path, &tail, listener);
    /* 分配走OOM助手：紧随其后逐个写入字段，无回退（见.ai_changes/0.1/207五.2） */
    viola$lang$string$$array *arr = (viola$lang$string$$array *)viola$malloc(
        sizeof(viola$lang$string$$array));
    arr->$refCount = 1;
    arr->$parent = NULL;
    /* 运行期类型信息：(as T)的动态转换据此判别实际类型（见.ai_changes/0.1/216） */
    arr->$$vtable = (viola$lang$ptr)&viola$lang$string$$array$$tag;
    arr->size = 2;
    arr->data = (viola$lang$string **)viola$mallocArray(2, sizeof(viola$lang$string *));
    arr->data[0] = head;
    arr->data[1] = tail;
    *result = arr;
}

void viola$os$path$splitext(viola$lang$string *path, viola$lang$string$$array **result,
                            viola$threads$Listener *listener) {
    /* NULL按空串口径参与（本入口原先漏了归一，见.ai_changes/0.1/235五.4：splitext(null)
       会解引用空指针崩溃0xC0000374，其余路径入口都已归一） */
    path = VIOLA_STRING_NONNULL(path);
    (void)listener;
    /* 在最后一个分隔符之后查找最后一个'.'；'.'位于开头时不拆分 */
    viola$lang$uint64 lastSep = 0;
    for (viola$lang$uint64 i = 0; i < path->length; i++) {
        if (isSep(path->data[i])) {
            lastSep = i + 1;
        }
    }
    viola$lang$uint64 lastDot = path->length;
    viola$lang$uint64 dotIdx = path->length;
    for (viola$lang$uint64 i = path->length; i > lastSep; i--) {
        if (path->data[i - 1] == (viola$lang$uint16)'.') {
            dotIdx = i - 1;
            break;
        }
    }
    if (dotIdx < path->length) {
        /* 基名开头连续的点不算扩展名分隔：".bashrc"、".."、"dir/.hidden"都不拆分
           （与Python的os.path.splitext一致）。原先只判断"点不在下标0"，于是
           "dir/.hidden"被拆成"dir/"与".hidden"、'..'被拆成'.'与'.'、'...'被拆成
           '..'与'.'，见.ai_changes/0.1/205。 */
        viola$lang$bool allDots = true;
        for (viola$lang$uint64 j = lastSep; j < dotIdx; j++) {
            if (path->data[j] != (viola$lang$uint16)'.') {
                allDots = false;
                break;
            }
        }
        if (!allDots) {
            lastDot = dotIdx;
        }
    }
    /* 分配走OOM助手：紧随其后逐个写入字段，无回退（见.ai_changes/0.1/207五.2） */
    viola$lang$string$$array *arr = (viola$lang$string$$array *)viola$malloc(
        sizeof(viola$lang$string$$array));
    arr->$refCount = 1;
    arr->$parent = NULL;
    arr->$$vtable = (viola$lang$ptr)&viola$lang$string$$array$$tag;
    arr->size = 2;
    arr->data = (viola$lang$string **)viola$mallocArray(2, sizeof(viola$lang$string *));
    if (lastDot < path->length && lastDot > 0) {
        arr->data[0] = newStringFromUnits(path->data, lastDot);
        arr->data[1] = newStringFromUnits(path->data + lastDot, path->length - lastDot);
    } else {
        arr->data[0] = newStringFromUnits(path->data, path->length);
        arr->data[1] = newStringFromUnits(NULL, 0);
    }
    *result = arr;
}

/* os.path.splitdrive（第267轮新增，见.ai_changes/0.1/266.txt二.9的答复"可以"）：
   CPython的splitdrive = (splitroot的三段里 drive, root+tail)。splitRoot已是
   ntpath.splitroot的逐行移植（isabs/ismount早就用它，见.ai_changes/0.1/207五.4），
   故这里只需按splitRoot给出的driveLen切片：驱动器部分 = path[:driveLen]，
   其余部分 = path[driveLen:]（root+tail）。POSIX上splitRoot的driveLen恒为0、
   其余部分即整条路径，与posixpath.splitdrive一致。纯字符串运算，不访问
   文件系统、不上报任何失败（与split/splitext同族）。 */
void viola$os$path$splitdrive(viola$lang$string *path, viola$lang$string$$array **result,
                              viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    (void)listener;
    viola$os$path$SplitRoot sr = splitRoot(path);
    /* 分配走OOM助手：紧随其后逐个写入字段，无回退（见.ai_changes/0.1/207五.2） */
    viola$lang$string$$array *arr = (viola$lang$string$$array *)viola$malloc(
        sizeof(viola$lang$string$$array));
    arr->$refCount = 1;
    arr->$parent = NULL;
    arr->$$vtable = (viola$lang$ptr)&viola$lang$string$$array$$tag;
    arr->size = 2;
    arr->data = (viola$lang$string **)viola$mallocArray(2, sizeof(viola$lang$string *));
    arr->data[0] = partOf(path, 0, sr.driveLen);
    arr->data[1] = partOf(path, sr.driveLen, path->length - sr.driveLen);
    *result = arr;
}

void viola$os$path$join(viola$lang$string$$array *paths, viola$lang$string **result,
                        viola$threads$Listener *listener) {
    viola$lang$string *drive = NULL;
    viola$lang$string *root = NULL;
    viola$lang$string *rest = NULL;
    viola$lang$uint64 i;
    /* 数组本身为NULL（数组的零值，即空数组）；见.ai_changes/0.1/236二.2的系统审计，
       探针p8（235轮只归一了元素，数组为零值时在 paths->size 处崩溃0xC0000374） */
    if (paths == NULL || paths->size == 0) {
        /* ntpath.join()不带参数会抛TypeError；本库按"失败静默"的约定返回空串
           （见os.c文件头）。 */
        *result = newStringFromUnits(NULL, 0);
        return;
    }
    /* 与ntpath.join口径一致（见.ai_changes/0.1/207五.4）：结果按（驱动器, 根, 尾部）
       三段累积——后面带根的路径重置结果，驱动器不同则丢弃前面的路径，驱动器仅
       大小写不同则只换成后者的写法；两段尾部之间沿用前一段自己的末尾字符
       （末尾不是分隔符才补一个平台分隔符），于是join(["x/","b"])=="x/b"、
       join(["//","b"])=="//b"（UNC前缀保留）、join(["C:","a"])=="C:a"。
       原先用"取头段→去掉末尾分隔符→补一个平台分隔符→拼接"的做法，与ntpath
       在上述几处都不一致（见.ai_changes/0.1/207）。 */
    splitRootParts(paths->data[0], &drive, &root, &rest);
    for (i = 1; i < paths->size; i++) {
        viola$lang$string *pDrive = NULL;
        viola$lang$string *pRoot = NULL;
        viola$lang$string *pRest = NULL;
        viola$lang$bool reset = false;
        splitRootParts(paths->data[i], &pDrive, &pRoot, &pRest);
        if (pRoot->length > 0) {
            /* 后面的路径带根（绝对路径）：重置结果；前面有驱动器而后面的路径
               没有时保留前一个驱动器（ntpath.join同此） */
            if (pDrive->length > 0 || drive->length == 0) {
                releaseLocalString(drive, listener);
                drive = pDrive;
                pDrive = NULL;
            }
            releaseLocalString(root, listener);
            root = pRoot;
            pRoot = NULL;
            releaseLocalString(rest, listener);
            rest = pRest;
            pRest = NULL;
            reset = true;
        } else if (pDrive->length > 0 && !stringsEqual(pDrive, drive)) {
            if (!stringsEqualIgnoreCase(pDrive, drive)) {
                /* 驱动器不同：忽略前面的路径 */
                releaseLocalString(drive, listener);
                drive = pDrive;
                pDrive = NULL;
                releaseLocalString(root, listener);
                root = pRoot;
                pRoot = NULL;
                releaseLocalString(rest, listener);
                rest = pRest;
                pRest = NULL;
                reset = true;
            } else {
                /* 驱动器仅大小写不同：保留结果，只把驱动器换成后者的写法 */
                releaseLocalString(drive, listener);
                drive = pDrive;
                pDrive = NULL;
            }
        }
        if (!reset) {
            if (rest->length > 0 && !isSep(rest->data[rest->length - 1])) {
                viola$lang$uint16 sep = pathSepChar();
                viola$lang$string *sepStr = newStringFromUnits(&sep, 1);
                viola$lang$string *withSep = concatStrings(rest, sepStr, listener);
                releaseLocalString(sepStr, listener);
                releaseLocalString(rest, listener);
                rest = withSep;
            }
            if (pRest->length > 0) {
                viola$lang$string *newRest = concatStrings(rest, pRest, listener);
                releaseLocalString(rest, listener);
                rest = newRest;
            }
        }
        releaseLocalString(pDrive, listener);
        releaseLocalString(pRoot, listener);
        releaseLocalString(pRest, listener);
    }
    /* UNC与非绝对路径之间要补一个分隔符（ntpath.join的最后一步）：结果无根、尾部
       非空、驱动器不以':'或分隔符结尾时，驱动器与尾部之间加一个分隔符——
       join(["//","b"])=="//b"就来自这里（见.ai_changes/0.1/207五.4）。 */
    {
        viola$lang$string *head = NULL;
        viola$lang$string *finalResult = NULL;
        viola$lang$bool driveEndsWithColonOrSep =
            drive->length > 0 &&
            (drive->data[drive->length - 1] == (viola$lang$uint16)':' ||
             isSep(drive->data[drive->length - 1]));
        if (rest->length > 0 && root->length == 0 && drive->length > 0 &&
            !driveEndsWithColonOrSep) {
            viola$lang$uint16 sep = pathSepChar();
            viola$lang$string *sepStr = newStringFromUnits(&sep, 1);
            head = concatStrings(drive, sepStr, listener);
            finalResult = concatStrings(head, rest, listener);
            releaseLocalString(head, listener);
            releaseLocalString(sepStr, listener);
        } else {
            head = concatStrings(drive, root, listener);
            finalResult = concatStrings(head, rest, listener);
            releaseLocalString(head, listener);
        }
        releaseLocalString(drive, listener);
        releaseLocalString(root, listener);
        releaseLocalString(rest, listener);
        *result = finalResult;
    }
}

/* normpath的通用实现（组件级解析".."与"."）。
   输入中分隔符已统一为平台分隔符。与ntpath.normpath口径一致（见.ai_changes/0.1/209）：
   先用splitroot切出（驱动器, 根, 尾部），前缀=驱动器+根；尾部按分隔符切成组件
   （空组件与"."组件不进入列表，与ntpath一致），逐个解析".."后拼成
   "前缀 + 组件（组件之间加一个分隔符）"——分隔符只出现在组件之间
   （normpath("C:a")不会被拼成"C:\\a"），前缀原样保留（UNC/设备路径的双反斜杠、
   UNC共享名之后的那个分隔符都在前缀里）。原先把UNC前缀当普通组件、拼装时又按
   "结果末尾不是分隔符就补一个"处理，于是normpath("///")只得两个反斜杠、
   normpath("//server/share/")丢掉尾分隔符、normpath("\\\\.\\C:")把设备命名空间
   读成"\\\\"，见.ai_changes/0.1/208五.2、209。 */
static viola$lang$string *normPathInternal(const viola$lang$string *path,
                                           viola$threads$Listener *listener) {
    viola$lang$uint64 prefixLen;
    viola$lang$uint64 start;
    viola$lang$bool rooted;
#ifdef _WIN32
    viola$os$path$SplitRoot sr = splitRoot(path);
    prefixLen = sr.driveLen + sr.rootLen;
    start = prefixLen;
    /* 只有"驱动器+分隔符"（如"C:\\"）或UNC/设备前缀带根时才是根。"C:"是**驱动器
       相对路径**（相对C盘的当前目录），此时".."不能当"越根"丢弃，否则
       normpath("C:..")会给出"C:"——把一个有意义的路径静默改成别的路径；
       Python的ntpath.normpath对"C:.."保持原样，见.ai_changes/0.1/206。 */
    rooted = sr.rootLen > 0;
#else
    /* POSIX：前导斜杠是根，恰好两个前导斜杠保留两个（与posixpath.splitroot一致），
       三个及以上仍只算一个根 */
    viola$lang$uint64 leading = leadingSepCount(path);
    if (leading > 0) {
        prefixLen = leading == 2 ? 2 : 1;
        start = leading;
        rooted = true;
    } else {
        prefixLen = 0;
        start = 0;
        rooted = false;
    }
#endif
    /* 收集组件（跳过分隔符；空组件与"."组件与ntpath一样不进列表） */
    /* 分配走OOM助手（元素个数乘元素大小由助手做溢出检查）：随后逐个写入，
       无回退（见.ai_changes/0.1/207五.2） */
    viola$lang$string **components = (viola$lang$string **)viola$mallocArray(
        path->length + 1, sizeof(viola$lang$string *));
    viola$lang$uint64 compCount = 0;
    while (start < path->length) {
        while (start < path->length && isSep(path->data[start])) {
            start++;
        }
        if (start >= path->length) {
            break;
        }
        viola$lang$uint64 compEnd = start;
        while (compEnd < path->length && !isSep(path->data[compEnd])) {
            compEnd++;
        }
        if (!(compEnd - start == 1 && path->data[start] == (viola$lang$uint16)'.')) {
            components[compCount++] = newStringFromUnits(path->data + start, compEnd - start);
        }
        start = compEnd;
    }
    /* 解析".."（"."与前导空组件已在收集时滤掉，见上） */
    viola$lang$uint64 outCount = 0;
    for (viola$lang$uint64 i = 0; i < compCount; i++) {
        viola$lang$string *c = components[i];
        viola$lang$bool isDotDot = c->length == 2 && c->data[0] == (viola$lang$uint16)'.' &&
                                   c->data[1] == (viola$lang$uint16)'.';
        if (isDotDot) {
            /* 释放：递减计数，归零才析构（原先直接调用析构而不递减，计数从不归零，这些临时字符串只增不减地泄漏，见.ai_changes/0.1/191） */
            if (c != NULL && viola$lang$refcount_dec(&c->$refCount) == 0) {
                viola$lang$string$__del__$_0(c, listener);
            }
            /* 栈顶是已保留的".."时不能再抵消它：相对路径开头的多个".."都要保留，
               否则"..\\.."会被折叠成"."（既丢失信息，也与Python的ntpath.normpath
               不一致），见.ai_changes/0.1/205。 */
            viola$lang$bool topIsParent = false;
            if (outCount > 0) {
                viola$lang$string *top = components[outCount - 1];
                topIsParent = top->length == 2 && top->data[0] == (viola$lang$uint16)'.' &&
                              top->data[1] == (viola$lang$uint16)'.';
            }
            if (outCount > 0 && !topIsParent) {
                releaseLocalString(components[outCount - 1], listener);
                outCount--;
            } else if (!rooted) {
                /* 相对路径中开头的".."保留 */
                viola$lang$uint16 units[2] = {(viola$lang$uint16)'.', (viola$lang$uint16)'.'};
                components[outCount++] = newStringFromUnits(units, 2);
            }
            continue;
        }
        components[outCount++] = c;
    }
    /* 组装：前缀 + 组件（分隔符只加在组件之间；ntpath同此，normpath("C:a")不会
       被拼成"C:\\a"，见.ai_changes/0.1/206） */
    viola$lang$string *resultStr = newStringFromUnits(path->data, prefixLen);
    for (viola$lang$uint64 i = 0; i < outCount; i++) {
        if (i > 0) {
            viola$lang$uint16 sep = pathSepChar();
            viola$lang$string *sepStr = newStringFromUnits(&sep, 1);
            viola$lang$string *withSep = concatStrings(resultStr, sepStr, listener);
            releaseLocalString(resultStr, listener);
            releaseLocalString(sepStr, listener);
            resultStr = withSep;
        }
        viola$lang$string *newResult = concatStrings(resultStr, components[i], listener);
        releaseLocalString(resultStr, listener);
        releaseLocalString(components[i], listener);
        resultStr = newResult;
    }
    if (resultStr->length == 0) {
        viola$lang$uint16 dot = (viola$lang$uint16)'.';
        viola$lang$string *old = resultStr;
        resultStr = newStringFromUnits(&dot, 1);
        /* 释放：递减计数，归零才析构（原先直接调用析构而不递减，计数从不归零，这些临时字符串只增不减地泄漏，见.ai_changes/0.1/191） */
        if (old != NULL && viola$lang$refcount_dec(&old->$refCount) == 0) {
            viola$lang$string$__del__$_0(old, listener);
        }
    }
    free(components);
    return resultStr;
}

void viola$os$path$normpath(viola$lang$string *path, viola$lang$string **result,
                            viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
#ifdef _WIN32
    /* Windows：先把'/'统一为'\\'，再按组件解析 */
    viola$lang$string *normalized = withPlatformSeps(path);
    viola$lang$string *resolved = normPathInternal(normalized, listener);
    releaseLocalString(normalized, listener);
    *result = resolved;
#else
    *result = normPathInternal(path, listener);
#endif
}

void viola$os$path$commonprefix(viola$lang$string$$array *paths, viola$lang$string **result,
                                viola$threads$Listener *listener) {
    (void)listener;
    /* 数组本身为NULL即空数组（见.ai_changes/0.1/236二.2的系统审计，探针p9）：
       235轮只归一了元素，数组为零值时在 paths->size 处崩溃0xC0000374 */
    if (paths == NULL || paths->size == 0) {
        *result = newStringFromUnits(NULL, 0);
        return;
    }
    /* 元素同样按"NULL即空串"归一（见.ai_changes/0.1/235五.4）：数组元素可以是零值
       （条件分支里未赋值的字符串变量），原先直接解引用会崩溃0xC0000374 */
    viola$lang$string *first = VIOLA_STRING_NONNULL(paths->data[0]);
    viola$lang$uint64 common = first->length;
    for (viola$lang$uint64 i = 1; i < paths->size; i++) {
        viola$lang$string *p = VIOLA_STRING_NONNULL(paths->data[i]);
        viola$lang$uint64 j = 0;
        while (j < common && j < p->length && first->data[j] == p->data[j]) {
            j++;
        }
        common = j;
    }
    *result = newStringFromUnits(first->data, common);
}

/* 两个区间的内容是否相同（组件与驱动器前缀的比较；Windows上大小写无关：ntpath的
   commonpath先对各输入做lower()，POSIX上大小写敏感：posixpath直接比较） */
static viola$lang$bool unitsEqual(const viola$lang$uint16 *a, const viola$lang$uint16 *b,
                                  viola$lang$uint64 length) {
    for (viola$lang$uint64 i = 0; i < length; i++) {
        viola$lang$uint16 ca = a[i];
        viola$lang$uint16 cb = b[i];
#ifdef _WIN32
        ca = upperUnit(ca);
        cb = upperUnit(cb);
#endif
        if (ca != cb) {
            return false;
        }
    }
    return true;
}

/* 取区间[start, s->length)里的第index个组件（跳过分隔符；空组件与"."组件与ntpath
   一样都不算组件）：找到时写入[compStart, compStart+compLength)并返回true */
static viola$lang$bool componentAt(const viola$lang$string *s, viola$lang$uint64 start,
                                   viola$lang$uint64 index, viola$lang$uint64 *compStart,
                                   viola$lang$uint64 *compLength) {
    viola$lang$uint64 at = start;
    viola$lang$uint64 seen = 0;
    while (at < s->length) {
        while (at < s->length && isSep(s->data[at])) {
            at++;
        }
        if (at >= s->length) {
            break;
        }
        viola$lang$uint64 end = at;
        while (end < s->length && !isSep(s->data[end])) {
            end++;
        }
        if (!(end - at == 1 && s->data[at] == (viola$lang$uint16)'.')) {
            if (seen == index) {
                *compStart = at;
                *compLength = end - at;
                return true;
            }
            seen++;
        }
        at = end;
    }
    return false;
}

void viola$os$path$commonpath(viola$lang$string$$array *paths, viola$lang$string **result,
                              viola$threads$Listener *listener) {
    /* 与ntpath.commonpath口径一致（见.ai_changes/0.1/209）：各输入先归一化分隔符，再用
       splitroot切出（驱动器, 根, 尾部）——驱动器必须大小写无关地相同、根形态必须
       逐项一致；尾部按分隔符切成组件（空组件与"."组件与ntpath一样都不算组件），
       公共部分取各组件的逐项公共前缀（比较大小写无关，输出用首项的写法）。结果是
       "首项的（驱动器+根）+ 公共组件（组件之间加一个分隔符）"，于是UNC/设备前缀的
       双反斜杠与根分隔符都原样保留（commonpath(["//s/share/a","//s/share/b"])得
       "\\\\s\\share\\"，与ntpath一致）——原先把UNC前缀当普通组件、又丢掉根分隔符，
       得"\\s\\share"，见.ai_changes/0.1/208五.1。跨盘符/有根无根混合/空数组时仍按本模块
       "失败不抛异常"的口径返回空串（CPython此时抛ValueError，见手册）。 */
    /* 数组本身为NULL即空数组（见.ai_changes/0.1/236二.2的系统审计，探针p10）：
       235轮只归一了元素，数组为零值时在 paths->size 处崩溃0xC0000374 */
    if (paths == NULL || paths->size == 0) {
        *result = newStringFromUnits(NULL, 0);
        return;
    }
    viola$lang$uint64 count = paths->size;
    /* 分配走OOM助手（元素个数乘元素大小由助手做溢出检查）：随后逐个写入，
       无回退（见.ai_changes/0.1/207五.2） */
    viola$lang$string **norm = (viola$lang$string **)viola$mallocArray(
        count, sizeof(viola$lang$string *));
    viola$lang$uint64 *driveLen = (viola$lang$uint64 *)viola$mallocArray(
        count, sizeof(viola$lang$uint64));
    viola$lang$uint64 *tailStart = (viola$lang$uint64 *)viola$mallocArray(
        count, sizeof(viola$lang$uint64));
    for (viola$lang$uint64 i = 0; i < count; i++) {
        /* 元素同 commonprefix：零值按空串归一（见.ai_changes/0.1/235五.4） */
        norm[i] = withPlatformSeps(VIOLA_STRING_NONNULL(paths->data[i]));
        viola$os$path$SplitRoot sr = splitRoot(norm[i]);
        driveLen[i] = sr.driveLen;
        tailStart[i] = sr.driveLen + sr.rootLen;
    }
    /* 驱动器必须一致（大小写无关）、根形态必须逐项一致，否则返回空串。原先把
       "有根/无根"按首项一刀切，于是["/a","b"]返回"\"、["a","/b"]返回空串；驱动器
       又只按字节比较，于是["C:/a","c:/b"]被误判为跨盘符——两者都与ntpath不一致，
       见.ai_changes/0.1/208五、三.15。 */
    viola$lang$bool consistent = true;
    for (viola$lang$uint64 i = 1; i < count && consistent; i++) {
        if (driveLen[i] != driveLen[0] ||
            (tailStart[i] - driveLen[i]) != (tailStart[0] - driveLen[0]) ||
            !unitsEqual(norm[0]->data, norm[i]->data, driveLen[0])) {
            consistent = false;
        }
    }
    viola$lang$string *resultStr = NULL;
    if (!consistent) {
        resultStr = newStringFromUnits(NULL, 0);
    } else {
        /* 逐组件比较：第k个组件必须各项都有且内容相同（比较与求公共前缀等价，
           见ntpath的min/max写法） */
        viola$lang$uint64 matched = 0;
        for (;;) {
            viola$lang$uint64 refStart = 0;
            viola$lang$uint64 refLength = 0;
            if (!componentAt(norm[0], tailStart[0], matched, &refStart, &refLength)) {
                break;
            }
            viola$lang$bool allMatch = true;
            for (viola$lang$uint64 i = 1; i < count; i++) {
                viola$lang$uint64 compStart = 0;
                viola$lang$uint64 compLength = 0;
                if (!componentAt(norm[i], tailStart[i], matched, &compStart, &compLength) ||
                    compLength != refLength ||
                    !unitsEqual(norm[0]->data + refStart, norm[i]->data + compStart,
                                refLength)) {
                    allMatch = false;
                    break;
                }
            }
            if (!allMatch) {
                break;
            }
            matched++;
        }
        /* 组装：首项的（驱动器+根）+ 公共组件（组件之间加一个分隔符） */
        resultStr = newStringFromUnits(norm[0]->data, tailStart[0]);
        for (viola$lang$uint64 k = 0; k < matched; k++) {
            viola$lang$uint64 compStart = 0;
            viola$lang$uint64 compLength = 0;
            if (!componentAt(norm[0], tailStart[0], k, &compStart, &compLength)) {
                break;
            }
            if (k > 0) {
                viola$lang$uint16 sep = pathSepChar();
                viola$lang$string *sepStr = newStringFromUnits(&sep, 1);
                viola$lang$string *withSep = concatStrings(resultStr, sepStr, listener);
                releaseLocalString(resultStr, listener);
                releaseLocalString(sepStr, listener);
                resultStr = withSep;
            }
            viola$lang$string *comp =
                newStringFromUnits(norm[0]->data + compStart, compLength);
            viola$lang$string *newResult = concatStrings(resultStr, comp, listener);
            releaseLocalString(resultStr, listener);
            releaseLocalString(comp, listener);
            resultStr = newResult;
        }
    }
    for (viola$lang$uint64 i = 0; i < count; i++) {
        releaseLocalString(norm[i], listener);
    }
    free(norm);
    free(driveLen);
    free(tailStart);
    *result = resultStr;
}

/* ================= 大小写与环境变量（normcase/expanduser/expandvars） ================= */
/* 三个入口都只做纯字符串运算与环境变量查询，不访问文件系统，失败不上报
   （同文件头的①）。环境变量查询按平台分（见.ai_changes/0.1/240.txt二.4）：
   - Windows：GetEnvironmentVariableW——**大小写无关**（os.environ的口径，
     3.14.7实测os.path.expandvars("%Path%")与"%PATH%"同值）；"存在但值为空串"
     与"不存在"要分开（os.environ把前者当存在）。实测这两种情形函数都返回0：
     不存在时把GetLastError置为ERROR_ENVVAR_NOT_FOUND(203)，存在但为空时
     **不动**last error，故先清零last error、再按"返回0且last error不是203"
     判"存在但为空"。
   - POSIX：getenv。名字与值都走UTF-8（toCharString/fromCharString口径，与同文件
     的getcwd一致）；名字含内嵌NUL时判"不存在"（环境变量名不可能含NUL，且
     getenv会在NUL处截断而命中另一个变量——与os.getEnv的NUL检查同一条理由，
     只是这里按"查不到"处理，与CPython的os.environ[name]给KeyError同效）。 */

#ifdef _WIN32
/* 连接两个字符串（等价于join([a,b])，口径见viola$os$path$join）：ntpath.expanduser
   的两处join（join(HOMEDRIVE, HOMEPATH)与join(dirname(userhome), target_user)）
   都用它，直接复用本库的join而不另写拼接。a、b只读、不被接管（join不改动入参）。
   只有Windows的expanduser用（posixpath.expanduser不做join），不套#ifndef的话
   POSIX编译会报-Wunused-function。 */
static viola$lang$string *joinTwoStrings(viola$lang$string *a, viola$lang$string *b,
                                         viola$threads$Listener *listener) {
    viola$lang$string *result = NULL;
    viola$lang$string$$array *pair =
        (viola$lang$string$$array *)viola$malloc(sizeof(viola$lang$string$$array));
    pair->$refCount = 1;
    pair->$parent = NULL;
    pair->$$vtable = (viola$lang$ptr)&viola$lang$string$$array$$tag;
    pair->size = 2;
    pair->data = (viola$lang$string **)viola$mallocArray(2, sizeof(viola$lang$string *));
    pair->data[0] = (a == NULL) ? viola$lang$string$empty : a;
    pair->data[1] = (b == NULL) ? viola$lang$string$empty : b;
    viola$os$path$join(pair, &result, listener);
    free(pair->data);
    free(pair);
    return result;
}
#endif

/* UTF-16单元缓冲区：expandvars逐段拼接用（局部量，不跨线程；data由调用方free）。 */
typedef struct {
    viola$lang$uint16 *data;
    viola$lang$uint64 length;
    viola$lang$uint64 capacity;
} viola$os$path$UnitBuffer;

/* 预留extra个单元（容量翻倍增长，首次至少32） */
static void unitBufferReserve(viola$os$path$UnitBuffer *buffer, viola$lang$uint64 extra) {
    viola$lang$uint64 needed = buffer->length + extra;
    viola$lang$uint64 grown;
    if (needed <= buffer->capacity) {
        return;
    }
    grown = buffer->capacity == 0 ? 32 : buffer->capacity;
    while (grown < needed) {
        grown *= 2;
    }
    /* 增长走OOM助手（见.ai_changes/0.1/207五.2） */
    buffer->data = (viola$lang$uint16 *)viola$realloc(
        buffer->data, (size_t)grown * sizeof(viola$lang$uint16));
    buffer->capacity = grown;
}

static void unitBufferAppendUnits(viola$os$path$UnitBuffer *buffer,
                                  const viola$lang$uint16 *units,
                                  viola$lang$uint64 length) {
    if (length == 0) {
        return;
    }
    unitBufferReserve(buffer, length);
    memcpy(buffer->data + buffer->length, units, sizeof(viola$lang$uint16) * length);
    buffer->length += length;
}

static void unitBufferAppendUnit(viola$os$path$UnitBuffer *buffer, viola$lang$uint16 unit) {
    unitBufferAppendUnits(buffer, &unit, 1);
}

static void unitBufferAppendString(viola$os$path$UnitBuffer *buffer,
                                   const viola$lang$string *s) {
    if (s != NULL) {
        unitBufferAppendUnits(buffer, s->data, s->length);
    }
}

/* 取缓冲区内容为新字符串（缓冲区本身保持不变，由调用方free(data)） */
static viola$lang$string *unitBufferToNewString(const viola$os$path$UnitBuffer *buffer) {
    return newStringFromUnits(buffer->data, buffer->length);
}

/* re.ASCII口径的\w：字母/数字/'_'（expandvars的变量名字符集，ntpath另加'-'） */
static viola$lang$bool isWordUnit(viola$lang$uint16 c) {
    return (c >= (viola$lang$uint16)'a' && c <= (viola$lang$uint16)'z') ||
           (c >= (viola$lang$uint16)'A' && c <= (viola$lang$uint16)'Z') ||
           (c >= (viola$lang$uint16)'0' && c <= (viola$lang$uint16)'9') ||
           c == (viola$lang$uint16)'_';
}

#ifdef _WIN32
/* 宽字符串（NUL结尾）名查环境变量。命中（含"存在但为空串"）返回true；
   value非NULL时产出值为**新字符串**（空串时是新的空串对象）。口径见本节开头。 */
static viola$lang$bool envLookupWide(const wchar_t *name, viola$lang$string **value) {
    wchar_t stackBuffer[512];
    DWORD length;
    if (value != NULL) {
        *value = NULL;
    }
    SetLastError(ERROR_SUCCESS);
    length = GetEnvironmentVariableW(name, stackBuffer, 512);
    if (length == 0) {
        if (GetLastError() == ERROR_ENVVAR_NOT_FOUND) {
            return false;
        }
        /* 存在但值为空串（last error不是ERROR_ENVVAR_NOT_FOUND） */
        if (value != NULL) {
            *value = newStringFromUnits(NULL, 0);
        }
        return true;
    }
    if (length < 512) {
        if (value != NULL) {
            *value = newStringFromUnits((const viola$lang$uint16 *)stackBuffer,
                                        (viola$lang$uint64)length);
        }
        return true;
    }
    /* 值比栈缓冲长：按所需长度（含结尾NUL）再取一次 */
    {
        wchar_t *heapBuffer = (wchar_t *)viola$mallocArray(
            (viola$lang$uint64)length + 1, sizeof(wchar_t));
        DWORD length2 = GetEnvironmentVariableW(name, heapBuffer, length + 1);
        viola$lang$bool found = length2 != 0;
        if (found && value != NULL) {
            *value = newStringFromUnits((const viola$lang$uint16 *)heapBuffer,
                                        (viola$lang$uint64)length2);
        }
        free(heapBuffer);
        return found;
    }
}

/* 名字为UTF-16单元区间（来自路径）的版本 */
static viola$lang$bool envLookupUnits(const viola$lang$uint16 *name,
                                      viola$lang$uint64 length,
                                      viola$lang$string **value) {
    viola$lang$bool found;
    if (length == 0) {
        return envLookupWide(L"", value);
    }
    {
        viola$lang$uint16 *terminated = (viola$lang$uint16 *)viola$mallocArray(
            length + 1, sizeof(viola$lang$uint16));
        memcpy(terminated, name, sizeof(viola$lang$uint16) * length);
        terminated[length] = 0;
        found = envLookupWide((const wchar_t *)terminated, value);
        free(terminated);
    }
    return found;
}
#else
/* C字符串名查环境变量（expanduser的固定名字用） */
static viola$lang$bool envLookupAscii(const char *name, viola$lang$string **value) {
    const char *text;
    if (value != NULL) {
        *value = NULL;
    }
    text = getenv(name);
    if (text == NULL) {
        return false;
    }
    if (value != NULL) {
        *value = viola$lang$string$fromCharString(text);
    }
    return true;
}

/* 名字为UTF-16单元区间的版本（expandvars的名字来自路径） */
static viola$lang$bool envLookupUnits(const viola$lang$uint16 *name,
                                      viola$lang$uint64 length,
                                      viola$lang$string **value) {
    viola$lang$string *nameString;
    char *utf8;
    const char *text;
    viola$lang$bool found = false;
    if (value != NULL) {
        *value = NULL;
    }
    for (viola$lang$uint64 i = 0; i < length; i++) {
        if (name[i] == 0) {
            return false;   /* 内嵌NUL：环境变量名不可能含它 */
        }
    }
    nameString = newStringFromUnits(name, length);
    utf8 = viola$lang$string$toCharString(nameString);
    releaseLocalString(nameString, NULL);
    text = getenv(utf8);
    if (text != NULL) {
        if (value != NULL) {
            *value = viola$lang$string$fromCharString(text);
        }
        found = true;
    }
    free(utf8);
    return found;
}
#endif

/* 名字（来自路径）查环境变量：命中则把**值**拼进缓冲区并返回true。值为空串时也
   返回true（CPython的repl把""照常替换，变量存在但为空时整段被删掉）；未命中返回
   false，调用方把匹配到的原文原样拼回（与repl的`return m[0]`一致）。 */
static viola$lang$bool appendEnvValue(viola$os$path$UnitBuffer *buffer,
                                      const viola$lang$uint16 *name,
                                      viola$lang$uint64 length) {
    viola$lang$string *value = NULL;
    if (!envLookupUnits(name, length, &value)) {
        return false;
    }
    unitBufferAppendString(buffer, value);
    releaseLocalString(value, NULL);
    return true;
}

#ifdef _WIN32
/* ASCII小写副本：LCMapStringEx失败时的兜底（现实里走不到，失败也只保证ASCII段） */
static viola$lang$string *asciiLowerCopy(const viola$lang$string *s) {
    viola$lang$uint16 *units = (viola$lang$uint16 *)viola$mallocArray(
        s->length + 1, sizeof(viola$lang$uint16));
    viola$lang$string *result;
    for (viola$lang$uint64 i = 0; i < s->length; i++) {
        viola$lang$uint16 c = s->data[i];
        units[i] = (c >= (viola$lang$uint16)'A' && c <= (viola$lang$uint16)'Z')
                       ? (viola$lang$uint16)(c + (viola$lang$uint16)32)
                       : c;
    }
    result = newStringFromUnits(units, s->length);
    free(units);
    return result;
}
#endif

void viola$os$path$normcase(viola$lang$string *path, viola$lang$string **result,
                            viola$threads$Listener *listener) {
    (void)listener;   /* 纯字符串运算，失败不上报（同文件头①） */
    path = VIOLA_STRING_NONNULL(path);
#ifdef _WIN32
    {
        /* 与ntpath.normcase同一算法：先把'/'换成'\\'，再做**不变区域**的小写映射
           （LCMapStringEx(LOCALE_NAME_INVARIANT, LCMAP_LOWERCASE, s)）——不是完整
           的Unicode小写折叠：ÄÖÜ→äöü，而İ、ı、ẞ、中文字符原样（3.14.7实测）。
           空串直接返回（实测LCMapStringEx对长度为0的输入返回0）；其余"先问所需
           长度、再分配、再映射"两步走（实测：孤立代理项D800不报错、原样保留）。 */
        viola$lang$string *slashed = withPlatformSeps(path);
        int needed;
        wchar_t *wide;
        wchar_t *mapped;
        int written;
        if (slashed->length == 0) {
            *result = slashed;
            return;
        }
        if (slashed->length > (viola$lang$uint64)0x7FFFFFFF) {
            /* 现实里到不了（20亿单元的路径）：退回ASCII小写，保证有结果 */
            *result = asciiLowerCopy(slashed);
            releaseLocalString(slashed, listener);
            return;
        }
        wide = toWide(slashed);
        needed = LCMapStringEx(LOCALE_NAME_INVARIANT, LCMAP_LOWERCASE, wide,
                               (int)slashed->length, NULL, 0, NULL, NULL, 0);
        if (needed <= 0) {
            *result = asciiLowerCopy(slashed);
            free(wide);
            releaseLocalString(slashed, listener);
            return;
        }
        mapped = (wchar_t *)viola$mallocArray((viola$lang$uint64)needed + 1,
                                              sizeof(wchar_t));
        written = LCMapStringEx(LOCALE_NAME_INVARIANT, LCMAP_LOWERCASE, wide,
                                (int)slashed->length, mapped, needed + 1,
                                NULL, NULL, 0);
        if (written <= 0) {
            *result = asciiLowerCopy(slashed);
        } else {
            /* 长度已知，不用fromWide（它的wcslen会在内嵌NUL处截断，而ntpath是纯
               字符串运算、U+0000原样保留） */
            *result = newStringFromUnits((const viola$lang$uint16 *)mapped,
                                         (viola$lang$uint64)written);
        }
        free(mapped);
        free(wide);
        releaseLocalString(slashed, listener);
    }
#else
    /* posixpath.normcase是恒等（3.14.7）：原样返回新对象（与本文件其余纯字符串
       入口"返回新串"的约定一致） */
    *result = newStringFromUnits(path->data, path->length);
#endif
}

void viola$os$path$expanduser(viola$lang$string *path, viola$lang$string **result,
                              viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    if (path->length == 0 || path->data[0] != (viola$lang$uint16)'~') {
        /* 不以'~'开头、空串：原样返回（ntpath/posixpath同此） */
        *result = newStringFromUnits(path->data, path->length);
        return;
    }
#ifdef _WIN32
    {
        /* ntpath.expanduser（3.14.7）：主目录取USERPROFILE，缺失时退回
           join(HOMEDRIVE, HOMEPATH)（HOMEDRIVE缺失按空串），HOMEPATH也缺失则
           原样返回；"~user"先与USERNAME逐码点比较，不同时仅当USERPROFILE的最后
           一个分量（basename）恰好等于USERNAME才按join(dirname(userhome), user)
           猜、猜不中同样原样返回。主目录**不做**尾部裁剪，返回"主目录 + path[i:]"
           （i为'~'之后第一个分隔符的位置）。 */
        viola$lang$uint64 i = 1;
        viola$lang$string *userhome = NULL;
        while (i < path->length && !isSep(path->data[i])) {
            i++;
        }
        if (!envLookupWide(L"USERPROFILE", &userhome)) {
            viola$lang$string *homePath = NULL;
            viola$lang$string *homeDrive = NULL;
            if (!envLookupWide(L"HOMEPATH", &homePath)) {
                *result = newStringFromUnits(path->data, path->length);
                return;
            }
            if (!envLookupWide(L"HOMEDRIVE", &homeDrive)) {
                homeDrive = newStringFromUnits(NULL, 0);
            }
            userhome = joinTwoStrings(homeDrive, homePath, listener);
            releaseLocalString(homePath, listener);
            releaseLocalString(homeDrive, listener);
        }
        if (i != 1) {
            /* ~user */
            viola$lang$string *targetUser = partOf(path, 1, i - 1);
            viola$lang$string *currentUser = NULL;
            viola$lang$bool sameUser = false;
            viola$lang$bool canGuess = false;
            envLookupWide(L"USERNAME", &currentUser);
            if (currentUser != NULL) {
                sameUser = stringsEqual(targetUser, currentUser);
                if (!sameUser) {
                    viola$lang$string *homeBase = NULL;
                    /* 猜的前提：USERPROFILE的最后一个分量就是当前用户名 */
                    viola$os$path$basename(userhome, &homeBase, listener);
                    canGuess = stringsEqual(homeBase, currentUser);
                    releaseLocalString(homeBase, listener);
                }
            }
            if (!sameUser && !canGuess) {
                /* target_user != current_user 且猜不出：原样返回 */
                releaseLocalString(targetUser, listener);
                releaseLocalString(currentUser, listener);
                releaseLocalString(userhome, listener);
                *result = newStringFromUnits(path->data, path->length);
                return;
            }
            if (!sameUser) {
                viola$lang$string *homeDir = NULL;
                viola$lang$string *newHome = NULL;
                viola$os$path$dirname(userhome, &homeDir, listener);
                newHome = joinTwoStrings(homeDir, targetUser, listener);
                releaseLocalString(homeDir, listener);
                releaseLocalString(userhome, listener);
                userhome = newHome;
            }
            releaseLocalString(targetUser, listener);
            releaseLocalString(currentUser, listener);
        }
        {
            viola$lang$string *tail = partOf(path, i, path->length - i);
            *result = concatStrings(userhome, tail, listener);
            releaseLocalString(tail, listener);
        }
        releaseLocalString(userhome, listener);
    }
#else
    {
        /* posixpath.expanduser（3.14.7）：'~'取HOME（**存在即用、哪怕为空串**），
           HOME不存在时pwd.getpwuid(getuid())；"~user"用pwd.getpwnam，查不到就
           原样返回。主目录先rstrip('/')，再拼path[i:]（i为'~'之后第一个'/'
           的位置，没有则取串尾），结果为空串时给"/"（原文 (userhome+path[i:])
           or sep）。 */
        viola$lang$uint64 i = path->length;
        viola$lang$string *userhome = NULL;
        for (viola$lang$uint64 k = 1; k < path->length; k++) {
            if (path->data[k] == (viola$lang$uint16)'/') {
                i = k;
                break;
            }
        }
        if (i == 1) {
            if (!envLookupAscii("HOME", &userhome)) {
                struct passwd *pw = getpwuid(getuid());
                if (pw == NULL || pw->pw_dir == NULL) {
                    *result = newStringFromUnits(path->data, path->length);
                    return;
                }
                userhome = viola$lang$string$fromCharString(pw->pw_dir);
            }
        } else {
            viola$lang$string *name = partOf(path, 1, i - 1);
            struct passwd *pw = NULL;
            viola$lang$bool hasNul = false;
            for (viola$lang$uint64 k = 0; k < name->length; k++) {
                if (name->data[k] == 0) {
                    hasNul = true;
                    break;
                }
            }
            if (!hasNul) {
                char *utf8 = viola$lang$string$toCharString(name);
                pw = getpwnam(utf8);
                free(utf8);
            }
            releaseLocalString(name, listener);
            if (pw == NULL || pw->pw_dir == NULL) {
                *result = newStringFromUnits(path->data, path->length);
                return;
            }
            userhome = viola$lang$string$fromCharString(pw->pw_dir);
        }
        /* userhome.rstrip('/')：裁掉全部尾部'/'（Windows侧不做这一步） */
        {
            viola$lang$uint64 trimmed = userhome->length;
            while (trimmed > 0 && userhome->data[trimmed - 1] == (viola$lang$uint16)'/') {
                trimmed--;
            }
            if (trimmed != userhome->length) {
                viola$lang$string *stripped = newStringFromUnits(userhome->data, trimmed);
                releaseLocalString(userhome, listener);
                userhome = stripped;
            }
        }
        {
            viola$lang$string *tail = partOf(path, i, path->length - i);
            viola$lang$string *joined = concatStrings(userhome, tail, listener);
            releaseLocalString(tail, listener);
            releaseLocalString(userhome, listener);
            if (joined->length == 0) {
                viola$lang$uint16 sep = (viola$lang$uint16)'/';
                releaseLocalString(joined, listener);
                joined = newStringFromUnits(&sep, 1);
            }
            *result = joined;
        }
    }
#endif
}

void viola$os$path$expandvars(viola$lang$string *path, viola$lang$string **result,
                              viola$threads$Listener *listener) {
    (void)listener;   /* 纯字符串运算与环境变量查询，失败不上报（同文件头①） */
    path = VIOLA_STRING_NONNULL(path);
    {
        /* 逐位置扫描，等价于CPython用re.sub(_varpattern, repl, path)从左到右的
           不重叠替换（未匹配的单元原样复制、匹配段按repl的返回值替换，替换值
           不再重扫）。Windows的_varpattern是
           "'[^']*'?|%(%|[^%]*%?)|\$(\$|[-\w]+|\{[^}]*\}?)"、POSIX的只有
           "\$(\w+|\{[^}]*\}?)"。 */
        viola$os$path$UnitBuffer buffer;
        viola$lang$uint64 index = 0;
        buffer.data = NULL;
        buffer.length = 0;
        buffer.capacity = 0;
        while (index < path->length) {
            viola$lang$uint16 c = path->data[index];
#ifdef _WIN32
            /* 单引号段：'[^']*'? 整段原样复制（含可选的闭合引号），不展开
               （第一个分支没有捕获组，repl原样返回m[0]） */
            if (c == (viola$lang$uint16)'\'') {
                viola$lang$uint64 end = index + 1;
                while (end < path->length && path->data[end] != (viola$lang$uint16)'\'') {
                    end++;
                }
                if (end < path->length) {
                    end++;   /* 闭合引号也在匹配内 */
                }
                unitBufferAppendUnits(&buffer, path->data + index, end - index);
                index = end;
                continue;
            }
            /* %名%：组是 %(%|[^%]*%?)——"%%"→"%"；名不带结尾'%'（含末尾孤立的
               '%'）或名查不到时整段原样（repl的`return m[0]`）；名大小写无关 */
            if (c == (viola$lang$uint16)'%') {
                viola$lang$uint64 closing = index + 1;
                while (closing < path->length &&
                       path->data[closing] != (viola$lang$uint16)'%') {
                    closing++;
                }
                if (closing == index + 1 && closing < path->length) {
                    unitBufferAppendUnit(&buffer, (viola$lang$uint16)'%');
                    index = closing + 1;
                    continue;
                }
                if (closing < path->length) {
                    if (!appendEnvValue(&buffer, path->data + index + 1,
                                        closing - index - 1)) {
                        unitBufferAppendUnits(&buffer, path->data + index,
                                              closing - index + 1);
                    }
                    index = closing + 1;
                    continue;
                }
                /* 没有配对的'%'：从它到串尾原样（组不以'%'结尾） */
                unitBufferAppendUnits(&buffer, path->data + index,
                                      path->length - index);
                index = path->length;
                continue;
            }
#endif
            if (c == (viola$lang$uint16)'$') {
                viola$lang$uint64 start = index + 1;
#ifdef _WIN32
                /* $$→"$"（组的第一个选项\$） */
                if (start < path->length && path->data[start] == (viola$lang$uint16)'$') {
                    unitBufferAppendUnit(&buffer, (viola$lang$uint16)'$');
                    index = start + 1;
                    continue;
                }
                /* $名：名为[-\w]+（'-'也在内，re.ASCII口径），按最长匹配取；
                   $5、$-$等匹配到的名字查不到时整段原样 */
                if (start < path->length &&
                    (isWordUnit(path->data[start]) ||
                     path->data[start] == (viola$lang$uint16)'-')) {
                    viola$lang$uint64 end = start;
                    while (end < path->length &&
                           (isWordUnit(path->data[end]) ||
                            path->data[end] == (viola$lang$uint16)'-')) {
                        end++;
                    }
                    if (!appendEnvValue(&buffer, path->data + start, end - start)) {
                        unitBufferAppendUnits(&buffer, path->data + index, end - index);
                    }
                    index = end;
                    continue;
                }
                /* ${名}：组为\{[^}]*\}?——没有闭合'}'时整段原样（repl的
                   `if not name.endswith(rbrace): return m[0]`），名查不到也原样 */
                if (start < path->length && path->data[start] == (viola$lang$uint16)'{') {
                    viola$lang$uint64 closing = start + 1;
                    while (closing < path->length &&
                           path->data[closing] != (viola$lang$uint16)'}') {
                        closing++;
                    }
                    if (closing < path->length) {
                        if (!appendEnvValue(&buffer, path->data + start + 1,
                                            closing - start - 1)) {
                            unitBufferAppendUnits(&buffer, path->data + index,
                                                  closing - index + 1);
                        }
                        index = closing + 1;
                    } else {
                        unitBufferAppendUnits(&buffer, path->data + index,
                                              path->length - index);
                        index = path->length;
                    }
                    continue;
                }
#else
                /* POSIX的组只有\w+与\{[^}]*\}?：没有$$分支，'$$'逐字符原样 */
                if (start < path->length && isWordUnit(path->data[start])) {
                    viola$lang$uint64 end = start;
                    while (end < path->length && isWordUnit(path->data[end])) {
                        end++;
                    }
                    if (!appendEnvValue(&buffer, path->data + start, end - start)) {
                        unitBufferAppendUnits(&buffer, path->data + index, end - index);
                    }
                    index = end;
                    continue;
                }
                if (start < path->length && path->data[start] == (viola$lang$uint16)'{') {
                    viola$lang$uint64 closing = start + 1;
                    while (closing < path->length &&
                           path->data[closing] != (viola$lang$uint16)'}') {
                        closing++;
                    }
                    if (closing < path->length) {
                        if (!appendEnvValue(&buffer, path->data + start + 1,
                                            closing - start - 1)) {
                            unitBufferAppendUnits(&buffer, path->data + index,
                                                  closing - index + 1);
                        }
                        index = closing + 1;
                    } else {
                        unitBufferAppendUnits(&buffer, path->data + index,
                                              path->length - index);
                        index = path->length;
                    }
                    continue;
                }
#endif
            }
            unitBufferAppendUnit(&buffer, c);
            index++;
        }
        *result = unitBufferToNewString(&buffer);
        free(buffer.data);
    }
}

#ifdef _WIN32
/* GetFullPathNameW失败（超长、非法形状）时的兜底，与ntpath.abspath的except分支
   同形：绝对路径（按上面的isabs口径）直接用规范化结果；相对路径接到当前工作目录
   之后再做一次normpath。调用方移交normalized的所有权（本函数负责释放）。
   原先失败时"原样返回未规范化的输入"：abspath("x/")在失败路径上会带着尾分隔符
   返回，与成功路径不一致（见.ai_changes/0.1/223二.12）。 */
static viola$lang$string *abspathFallback(viola$lang$string *normalized,
                                          viola$threads$Listener *listener) {
    viola$lang$bool abs = false;
    viola$os$path$isabs(normalized, &abs, listener);
    if (abs) {
        return normalized;
    }
    wchar_t cwdBuffer[MAX_PATH * 4];
    if (_wgetcwd(cwdBuffer, MAX_PATH * 4) == NULL) {
        return normalized;
    }
    viola$lang$string *cwdStr = fromWide(cwdBuffer);
    viola$lang$uint16 sep = pathSepChar();
    viola$lang$string *sepStr = newStringFromUnits(&sep, 1);
    viola$lang$string *withSep = concatStrings(cwdStr, sepStr, listener);
    viola$lang$string *joined = concatStrings(withSep, normalized, listener);
    releaseLocalString(cwdStr, listener);
    releaseLocalString(sepStr, listener);
    releaseLocalString(withSep, listener);
    viola$lang$string *resolved = normPathInternal(joined, listener);
    releaseLocalString(joined, listener);
    releaseLocalString(normalized, listener);
    return resolved;
}
#endif

void viola$os$path$abspath(viola$lang$string *path, viola$lang$string **result,
                           viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
#ifdef _WIN32
    /* 内嵌NUL：抛异常（见.ai_changes/0.1/223二.12的答复"内嵌NUL应当抛异常"）。
       toWide/GetFullPathNameW都只看NUL之前的部分，于是abspath("真实路径\0尾巴")
       会解析到**另一个真实路径**上——这是非法路径而不是"目标不存在"，
       与realpath/ismount同一口径（原先静默截断，见.ai_changes/0.1/222一.34(a)）。
       与CPython的偏离：CPython 3.14的ntpath.abspath是纯字符串运算
       （_getfullpathname失败后落到normpath(join(cwd,path))），实测
       abspath("a\0b")原样保留NUL、不抛异常；本库按用户答复改为抛异常。 */
    if (pathHasNul(path)) {
        raiseInvalidPathError(listener, "abspath", "cannot resolve", path);
        *result = newStringFromUnits(path->data, path->length);
        return;
    }
    /* 与ntpath.abspath（CPython 3.14）同序：先normpath（纯字符串、不查文件系统），
       再GetFullPathNameW。由此尾分隔符与"."/".."分量在进系统调用之前就被规范化，
       abspath("x/")与abspath("x")结果相同（原先保留尾分隔符，x/与x结果不等，
       还与自家的normpath自相矛盾，见.ai_changes/0.1/222一.34(a)、223二.12）。
       空路径由normpath("")=="."覆盖（绝对路径即当前目录，与CPython一致；
       原先为GetFullPathNameW("")的失败单独写了_wgetcwd分支，见.ai_changes/0.1/205）。 */
    viola$lang$string *normalized = NULL;
    viola$os$path$normpath(path, &normalized, listener);
    wchar_t *wide = toWide(normalized);
    /* 先问所需长度再取结果（GetFullPathNameW(path, 0, NULL, NULL)），
       长路径因此不受固定缓冲区限制（原先缓冲区固定为MAX_PATH*4，
       ≥1040单元的路径会落到失败分支，见.ai_changes/0.1/223二.12） */
    DWORD needed = GetFullPathNameW(wide, 0, NULL, NULL);
    if (needed == 0) {
        free(wide);
        *result = abspathFallback(normalized, listener);
        return;
    }
    /* 分配走OOM助手：紧随其后由GetFullPathNameW逐单元写入，无回退
       （见.ai_changes/0.1/207五.2） */
    wchar_t *buffer = (wchar_t *)viola$mallocArray(needed, sizeof(wchar_t));
    DWORD len = GetFullPathNameW(wide, needed, buffer, NULL);
    free(wide);
    if (len == 0 || len >= needed) {
        free(buffer);
        *result = abspathFallback(normalized, listener);
        return;
    }
    *result = fromWide(buffer);
    free(buffer);
    releaseLocalString(normalized, listener);
#else
    viola$lang$bool abs = false;
    viola$os$path$isabs(path, &abs, listener);
    if (abs) {
        *result = normPathInternal(path, listener);
        return;
    }
    char cwd[PATH_MAX];
    if (getcwd(cwd, sizeof(cwd)) == NULL) {
        *result = newStringFromUnits(path->data, path->length);
        return;
    }
    viola$lang$string *cwdStr = viola$lang$string$fromCharString(cwd);
    viola$lang$uint16 sep = pathSepChar();
    viola$lang$string *sepStr = newStringFromUnits(&sep, 1);
    viola$lang$string *withSep = concatStrings(cwdStr, sepStr, listener);
    viola$lang$string *joined = concatStrings(withSep, path, listener);
    /* 释放：递减计数，归零才析构（原先直接调用析构而不递减，计数从不归零，这些临时字符串只增不减地泄漏，见.ai_changes/0.1/191） */
    if (cwdStr != NULL && viola$lang$refcount_dec(&cwdStr->$refCount) == 0) {
        viola$lang$string$__del__$_0(cwdStr, listener);
    }
    /* 释放：递减计数，归零才析构（原先直接调用析构而不递减，计数从不归零，这些临时字符串只增不减地泄漏，见.ai_changes/0.1/191） */
    if (sepStr != NULL && viola$lang$refcount_dec(&sepStr->$refCount) == 0) {
        viola$lang$string$__del__$_0(sepStr, listener);
    }
    /* 释放：递减计数，归零才析构（原先直接调用析构而不递减，计数从不归零，这些临时字符串只增不减地泄漏，见.ai_changes/0.1/191） */
    if (withSep != NULL && viola$lang$refcount_dec(&withSep->$refCount) == 0) {
        viola$lang$string$__del__$_0(withSep, listener);
    }
    viola$lang$string *normalized = normPathInternal(joined, listener);
    /* 释放：递减计数，归零才析构（原先直接调用析构而不递减，计数从不归零，这些临时字符串只增不减地泄漏，见.ai_changes/0.1/191） */
    if (joined != NULL && viola$lang$refcount_dec(&joined->$refCount) == 0) {
        viola$lang$string$__del__$_0(joined, listener);
    }
    *result = normalized;
#endif
}

/* ================= 请求机制（文件系统查询） ================= */

/* 请求类型编码：与viola/io/file.c（1~6）和viola/os.c（101起）的
   请求类型不重叠（请求向量表按类型索引，重叠会互相覆盖处理器） */
enum {
    VIOLA_PATH_REQUEST_EXISTS = 201,
    VIOLA_PATH_REQUEST_GETATIME,
    VIOLA_PATH_REQUEST_GETCTIME,
    VIOLA_PATH_REQUEST_GETMTIME,
    VIOLA_PATH_REQUEST_GETSIZE,
    VIOLA_PATH_REQUEST_ISDIR,
    VIOLA_PATH_REQUEST_ISFILE,
    VIOLA_PATH_REQUEST_ISJUNCTION,
    VIOLA_PATH_REQUEST_ISLINK,
    VIOLA_PATH_REQUEST_ISMOUNT,
    VIOLA_PATH_REQUEST_REALPATH,
    VIOLA_PATH_REQUEST_SAMEFILE,
    VIOLA_PATH_REQUEST_SAMEOPENFILE
};

typedef struct viola$os$path$PathRequest {
    viola$lang$global_resource_manager$Request base;
    viola$lang$string *path;
    viola$lang$string *path2;
    viola$lang$int32 fd1;
    viola$lang$int32 fd2;
    viola$lang$bool *resultBool;
    viola$lang$uint64 *resultU64;
    viola$lang$string **resultString;
    /* 失败上报（见.ai_changes/0.1/210一.7、二.7）：处理器在失败时写入errno，
       成功保持0；公开入口在submitOrRun返回后据此上报可捕获异常。
       请求对象用viola$calloc分配，故此字段初值为0。 */
    int errorNumber;
    /* ismount专用（见.ai_changes/0.1/226二.12）：路径含内嵌'\0'、且按ntpath.ismount
       的算法**走到了最后一步查卷名**（GetVolumePathNameW）时为1——只有这一步
       才会在CPython里撞上NUL抛ValueError，"驱动器根/UNC根"形状在splitroot一步
       就返回、不抛。处理器不能抛异常（没有listener），故把判定结果带出来，
       由入口按raiseInvalidPathError上报。其余入口/其余情况恒为0。 */
    viola$lang$bool nulBlocked;
    volatile uint8_t done;
} viola$os$path$PathRequest;

static void yieldCPU(void) {
#ifdef _WIN32
    Sleep(0);
#else
    sched_yield();
#endif
}

/* 子线程提交请求并等待主线程执行（主线程直接执行） */
static void submitOrRun(viola$os$path$PathRequest *request, viola$threads$Listener *listener) {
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

/* 获取路径的stat信息。返回0表示成功。 */
#ifdef _WIN32
/* 前向声明：实现在下面"Windows错误码 → errno"一节（1533行起），本处的stat
   助手要用同一张映射表。 */
static int errnoFromWindowsError(DWORD code);

/* 符号链接的文件类型位（MinGW的sys/stat.h没有_S_IFLNK，见viola/os.c的同名
   定义；0o120000与POSIX/CPython一致）。 */
#define VIOLA_PATH_S_IFLNK 0120000

/* 设备类文件类型位（见statFromHandleInto的"设备名/命名空间路径"一段，开发疑问
   记录224二.7；值与viola/os.c的VIOLA_OS_S_IFCHR/BLK/IFIFO及CPython的
   stat.S_IFCHR/S_IFBLK/S_IFIFO一致）。 */
#define VIOLA_PATH_S_IFCHR 020000
#define VIOLA_PATH_S_IFBLK 060000
#define VIOLA_PATH_S_IFIFO 0010000

/* 文件时间（100ns计数、1601年起）→ Unix秒（与viola/os.c的fileTimeToUnixSeconds
   同一口径）。 */
static viola$lang$int64 fileTimeToUnixSeconds(const FILETIME *ft) {
    unsigned long long ticks = ((unsigned long long)ft->dwHighDateTime << 32) |
                               (unsigned long long)ft->dwLowDateTime;
    return (viola$lang$int64)((ticks - 116444736000000000ULL) / 10000000ULL);
}

/* Windows上按CPython的win32_xstat口径取stat（见.ai_changes/0.1/216；与viola/os.c的
   statFromHandle是同一套调用序列，两个编译单元各持一份）：
     · 打开用0访问权限+全共享+FILE_FLAG_BACKUP_SEMANTICS，followLink为false时
       再加FILE_FLAG_OPEN_REPARSE_POINT（打开链接本身而不是目标）——与CPython
       逐旗标一致；
     · st_mode：不follow且tag为IO_REPARSE_TAG_SYMLINK时恒为S_IFLNK|0777
       （junction的tag是MOUNT_POINT，**不算**链接——bpo-37834）；否则目录
       S_IFDIR|(只读?0555:0777)、普通文件S_IFREG|(只读?0444:0666)。本文件只用到
       类型位与取值族，故不补"可执行后缀"的三位执行位（见os.c的同名说明）；
     · st_size取句柄的nFileSize（目录也是这个值，实测C:\Windows=16384，与CPython
       一致；CRT的_wstat64对目录恒给0）；
     · st_atime/mtime/ctime取句柄的最后访问/最后写/创建时间（Windows的ctime
       就是创建时间，CPython同）；
     · st_dev/st_ino保持0：本文件的同一性判定走fileHandleIdentity（句柄身份），
       而CRT的struct _stat64里st_ino只有16位（_ino_t=unsigned short）装不下
       卷文件索引。
   这套口径必须与CPython对齐的原因：ntpath的谓词与取值族全部落在os.stat/os.lstat
   上（isdir/isfile看stat的S_IFDIR/S_IFREG、islink看lstat的S_ISLNK、getsize与
   getatime族看stat的对应字段），而CRT的_wstat64在这三处都与CPython不同：
   junction指向文件时它会成功（CPython的os.stat给ENOTDIR）、目录st_size给0、
   跟随重解析点故永远拿不到S_IFLNK。
   设备名与"\\\\.\\"/"\\\\?\\"命名空间路径（224二.7，口径与os.c的statFromHandle
   逐条一致）：掩码0打不开时再按掩码GENERIC_READ探一次（控制台设备要读权限），
   GetFileType为CHAR给S_IFCHR、DISK但取不到文件信息（卷/物理驱动器）给S_IFBLK、
   其余非DISK（管道）按DIRECTORY属性给S_IFDIR或S_IFIFO，这几种形状的其余字段
   全0（CPython实测：getsize("CON")=0、getmtime("nul")=0）。改前这些形状全部
   是假否定（落到_wstat64的ENOENT/EINVAL），"\\\\.\\PIPE\\"还会给出S_IFDIR|0777
   与越界的巨大时间戳。
   失败时保留CRT的errno形状：句柄打不开时先用_wstat64取errno（被CRT折叠成
   ENOENT的"把文件当目录用"等形状靠它，refinePathError依赖），只有_wstat64说
   路径存在时才用Win32错误码——junction指向文件时的stat（跟随）正是这一形状
   （CreateFileW给267=ERROR_DIRECTORY，CPython同样给ENOTDIR）。两次CreateFileW
   都失败时用第一次（掩码0）的错误码，保持改前的errno形状不变。 */
static viola$lang$bool statFromHandleInto(const wchar_t *wide, viola$lang$bool followLink,
                                          struct _stat64 *st, int *errorNumber) {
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
           故按devicePathExists同一形状再用GENERIC_READ探一次（见.ai_changes/0.1/
           224二.7；CPython的os.path.getsize("CON")为0）。 */
        h = CreateFileW(wide, GENERIC_READ,
                        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                        NULL, OPEN_EXISTING, openFlags, NULL);
    }
    if (h == INVALID_HANDLE_VALUE) {
        struct _stat64 legacy;
        if (_wstat64(wide, &legacy) != 0) {
            /* CRT把"名字含非法字符"折叠成errno=ENOENT（GetLastError仍是
               ERROR_INVALID_NAME(123)）；CPython的os.path.getsize/getmtime对
               "C:\\zz<>b"给EINVAL(22)。与os.c的statFromHandle同一改法
               （见.ai_changes/0.1/254五·255.13）；其余形状保持CRT的errno。 */
            *errorNumber = GetLastError() == ERROR_INVALID_NAME ? EINVAL : errno;
            return false;
        }
        /* 两次都打不开时用第一次（掩码0）的错误码，保持改前的errno形状 */
        *errorNumber = errnoFromWindowsError(firstError);
        return false;
    }
    DWORD fileType = GetFileType(h);
    BY_HANDLE_FILE_INFORMATION info;
    viola$lang$bool haveInfo = GetFileInformationByHandle(h, &info) != 0;
    if (fileType != FILE_TYPE_DISK || !haveInfo) {
        /* 设备名/命名空间路径（224二.7）：CPython对这类句柄只给类型位、其余字段
           全0（"nul"/"CON"/conin$/conout$给S_IFCHR、"\\\\.\\C:"/物理驱动器给
           S_IFBLK、"\\\\.\\PIPE\\"给S_IFDIR），本库改前是假否定（落到_wstat64的
           ENOENT/EINVAL）或给出错误的类型位与巨大的时间戳（ticks=0换算成秒为负）。
           取值全0（不换算时间），口径与os.c的statFromHandle逐条一致。 */
        memset(st, 0, sizeof(*st));
        if (fileType == FILE_TYPE_CHAR) {
            st->st_mode = (unsigned short)VIOLA_PATH_S_IFCHR;
        } else if (fileType == FILE_TYPE_DISK) {
            st->st_mode = (unsigned short)VIOLA_PATH_S_IFBLK;
        } else if (haveInfo && (info.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) != 0) {
            st->st_mode = (unsigned short)_S_IFDIR;
        } else {
            st->st_mode = (unsigned short)VIOLA_PATH_S_IFIFO;
        }
        CloseHandle(h);
        return true;
    }
    DWORD attributes = info.dwFileAttributes;
    DWORD reparseTag = 0;
    if (!followLink) {
        /* tag与属性分开取：BY_HANDLE_FILE_INFORMATION里没有tag */
        FILE_ATTRIBUTE_TAG_INFO tagInfo;
        if (GetFileInformationByHandleEx(h, FileAttributeTagInfo, &tagInfo, sizeof(tagInfo))) {
            reparseTag = tagInfo.ReparseTag;
        }
    }
    viola$lang$bool readOnly = (attributes & FILE_ATTRIBUTE_READONLY) != 0;
    memset(st, 0, sizeof(*st));
    if (!followLink && reparseTag == IO_REPARSE_TAG_SYMLINK) {
        st->st_mode = (unsigned short)(VIOLA_PATH_S_IFLNK | 0777);
    } else if ((attributes & FILE_ATTRIBUTE_DIRECTORY) != 0) {
        st->st_mode = (unsigned short)(_S_IFDIR | (readOnly ? 0555 : 0777));
    } else {
        st->st_mode = (unsigned short)(_S_IFREG | (readOnly ? 0444 : 0666));
    }
    st->st_nlink = (short)info.nNumberOfLinks;
    st->st_size = ((viola$lang$int64)info.nFileSizeHigh << 32) |
                  (viola$lang$int64)info.nFileSizeLow;
    st->st_atime = (time_t)fileTimeToUnixSeconds(&info.ftLastAccessTime);
    st->st_mtime = (time_t)fileTimeToUnixSeconds(&info.ftLastWriteTime);
    st->st_ctime = (time_t)fileTimeToUnixSeconds(&info.ftCreationTime);
    CloseHandle(h);
    return true;
}

static int pathStat(const viola$lang$string *path, struct _stat64 *st, viola$lang$bool followLink) {
    wchar_t *wide = toWide(path);
    int error = 0;
    viola$lang$bool ok = statFromHandleInto(wide, followLink, st, &error);
    free(wide);
    if (!ok) {
        /* statPathWithError读的是errno，故在这里显式写回（句柄路线的失败原因
           是取出来的，不是当前errno） */
        errno = error;
        return -1;
    }
    return 0;
}
#else
static int pathStat(const viola$lang$string *path, struct stat *st, viola$lang$bool followLink) {
    char *utf8 = viola$lang$string$toCharString(path);
    int rc = followLink ? stat(utf8, st) : lstat(utf8, st);
    free(utf8);
    return rc;
}
#endif

/* stat结果缓冲区（Windows用_stat64、POSIX用stat；两种平台的字段名一致：
   st_mode/st_size/st_atime/st_mtime/st_ctime），供下面的助手与各处理器共用。 */
#ifdef _WIN32
typedef struct _stat64 pathStatBuf;
#else
typedef struct stat pathStatBuf;
#endif

/* 在被折叠的两种形状上把errno改写成POSIX口径（见.ai_changes/0.1/212二.9）：
   Windows的CRT对"把文件当目录用"（file/sub）和"过长路径"（≥MAX_PATH且无
   \\?\ 前缀）一律给ENOENT + GetLastError=ERROR_PATH_NOT_FOUND(3)，与"缺失
   目录下的缺失文件"完全相同，故errno本身区分不出来，只能在errno之外实地查询：
     · 长度规则：GetFullPathNameW(path)得到的绝对路径长度-1 > MAX_PATH -> ENAMETOOLONG
     · 尾随分隔符后的目标存在且不是目录（`file/`）-> ENOTDIR；
       祖先分量是文件但无尾随分隔符（`file/sub`）时CPython给
       FileNotFoundError，保持ENOENT（见.ai_changes/0.1/254五·255.14）
   两者都只用不碰errno的Win32调用（见报告里的实测证据），故不会破坏已取走的
   errno；仅在errno为ENOENT/EINVAL且路径非空、非 \\?\ \\.\ 前缀时才做这件事
   （空串是另一种形状：CPython给ENOENT/errno 2，本库保持ENOENT）。
   targetMustBeDir为true时还检查"目标自身"必须是目录（listdir/rmdir/chdir
   这类入口；file -> ENOTDIR，同CPython的winerror 267）。
   POSIX上恒等返回（真实errno已经足够）。 */
#ifdef _WIN32
static int refinePathError(const viola$lang$string *path, int errorNumber,
                           viola$lang$bool targetMustBeDir) {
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
    /* ② 长度：带前缀的路径（\\?\、\\.\、UNC）不判长——调用方已声明绕过MAX_PATH，
       真正的名字过长会由系统直接给ENAMETOOLONG（见报告里的411字符实测）。 */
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
       按ENOTDIR上报；根（"/"、"C:/"）除外。 */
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
           CPython同样给NotADirectoryError，见.ai_changes/0.1/245五·F6的补修）。
           **打开/截断族**（os.open/os.truncate，targetMustBeDir为假）不在此列：
           CPython对open("file\")/truncate("file\")给EINVAL(22)，实测一致 */
        if (stripped > 0 && stripped < end
                && (errorNumber == ENOENT || targetMustBeDir)) {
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
#else
static int refinePathError(const viola$lang$string *path, int errorNumber,
                           viola$lang$bool targetMustBeDir) {
    (void)path;
    (void)targetMustBeDir;
    return errorNumber;
}
#endif

/* 取路径的stat并保留失败原因（见.ai_changes/0.1/210二.7）：成功返回true；
   失败返回false且把errno写入*errorNumber——errno是线程局部的，必须在这里
   立即取走（回到调用方线程时它可能已被改写）。followLink为false时用lstat
   （不跟随符号链接；Windows上两者一致）。 */
static viola$lang$bool statPathWithError(const viola$lang$string *path, pathStatBuf *st,
                                         viola$lang$bool followLink, int *errorNumber) {
    if (pathStat(path, st, followLink) != 0) {
        *errorNumber = errno;
        return false;
    }
    return true;
}

/* 取值族里"要做被折叠形状二次判别"的查询（getsize/atime/mtime/ctime）用这个
   包装：先取走errno，再交给refinePathError。两处**不用**它：
     · realpath——ENOENT对realpath是正常答案（CPython的strict=False返回规范化
       路径、不抛异常），在此改写会把"目标不存在"误报成形状错误；
     · samefile——它自213二.13起也把ENOENT当失败上报（文本沿用"cannot compare"），
       何况CPython自己在Windows上对这两种形状也只给errno 2（见报告对照表），
       故保持原样、不要再改写（留给后续轮次按需统一）。 */
static viola$lang$bool statPathWithRefinedError(const viola$lang$string *path, pathStatBuf *st,
                                                viola$lang$bool followLink,
                                                int *errorNumber) {
    if (!statPathWithError(path, st, followLink, errorNumber)) {
        *errorNumber = refinePathError(path, *errorNumber, false);
        return false;
    }
    return true;
}

/* stat结果的文件类型判定（两种平台的写法不同，故各自封装） */
static viola$lang$bool statBufIsDir(const pathStatBuf *st) {
#ifdef _WIN32
    return (st->st_mode & _S_IFMT) == _S_IFDIR;
#else
    return S_ISDIR(st->st_mode) != 0;
#endif
}

static viola$lang$bool statBufIsReg(const pathStatBuf *st) {
#ifdef _WIN32
    return (st->st_mode & _S_IFMT) == _S_IFREG;
#else
    return S_ISREG(st->st_mode) != 0;
#endif
}

/* 类型判定：POSIX直接用S_ISLNK；Windows由pathStat按重解析点tag给出S_IFLNK
   （见statFromHandleInto；junction的tag是MOUNT_POINT、不算链接，见
   .ai_changes/0.1/216），故两边同一份实现。 */
static viola$lang$bool statBufIsLink(const pathStatBuf *st) {
#ifdef _WIN32
    return (st->st_mode & _S_IFMT) == VIOLA_PATH_S_IFLNK;
#else
    return S_ISLNK(st->st_mode) != 0;
#endif
}

#ifdef _WIN32
/* 设备名（NUL/CON/CONIN$/CONOUT$）与"\\\\.\\"/"\\\\?\\"命名空间路径的探测：
   _waccess对它们给EINVAL（见handleExists），但CreateFileW能打开（CPython的
   os.stat同样打开它们，实测os.stat("nul")成功、mode为字符设备），故再探一次，
   打开成功即视为存在（见.ai_changes/0.1/223二.13的答复"后者可以识别为存在"）。
   两次尝试（本机实测，见报告的表）：
     · 访问掩码0：nul/conin$/conout$/"\\.\C:"/"\\?\C:\"/普通文件与目录都能打开，
       但"CON"给ERROR_INVALID_PARAMETER(87)；
     · 访问掩码GENERIC_READ："CON"能打开（控制台设备要求读权限），
       "\\.\C:"给ERROR_ACCESS_DENIED(5)但上一次尝试已覆盖。
   "aux"/"prn"/"com1"/"lpt1"两次都失败（err 2）——与CPython一致（它们不是本机
   真实存在的设备，os.path.exists给false）。注意GetFileAttributesW对这些保留名
   一律返回"存在"（attrs=FILE_ATTRIBUTE_ARCHIVE），故不能用它来判。
   文件共享标志与statFromHandleInto一致；只关心能否打开，随即关闭。 */
static viola$lang$bool devicePathExists(const wchar_t *wide) {
    DWORD share = FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE;
    DWORD accesses[2] = {0, GENERIC_READ};
    for (int i = 0; i < 2; i++) {
        HANDLE h = CreateFileW(wide, accesses[i], share, NULL, OPEN_EXISTING,
                               FILE_FLAG_BACKUP_SEMANTICS, NULL);
        if (h != INVALID_HANDLE_VALUE) {
            CloseHandle(h);
            return true;
        }
    }
    return false;
}
#endif

static void handleExists(viola$lang$global_resource_manager$Request *base) {
    viola$os$path$PathRequest *req = (viola$os$path$PathRequest *)base;
#ifdef _WIN32
    /* 内嵌NUL：存在与否都给false（谓词族口径；CPython的os.stat对它抛ValueError、
       ntpath.exists把ValueError吞掉返回False，实测exists("true_file\0tail")为false）。
       转宽字符串时NUL之后的部分会被丢掉，若不先判NUL，"nul\0x"会被当成"nul"而
       误判为存在（见.ai_changes/0.1/223二.13）。 */
    if (pathHasNul(req->path)) {
        *req->resultBool = false;
        req->done = 1;
        return;
    }
    wchar_t *wide = toWide(req->path);
    if (_waccess(wide, 0) == 0) {
        /* 目录联接/符号链接指向**不存在的目标**（悬挂链接）时_waccess按"条目
           本身存在"成功，而CPython的os.path.exists跟随链接、返回False（lexists
           才是True）——否则与同族谓词自相矛盾（isdir/isfile都以跟随目标的
           stat为准，此时为False，见.ai_changes/0.1/245五·F3）。只在条目带重解析点
           属性时复核一次（普通路径不多付代价），复核用与isdir/isfile同一份
           "跟随链接的stat"：stat失败即False（CPython对exists的判据就是
           os.stat不抛异常）。 */
        DWORD attrs = GetFileAttributesW(wide);
        if (attrs != INVALID_FILE_ATTRIBUTES
                && (attrs & FILE_ATTRIBUTE_REPARSE_POINT) != 0) {
            pathStatBuf followed;
            int followError = 0;
            *req->resultBool = statPathWithError(req->path, &followed, true, &followError);
        } else {
            *req->resultBool = true;
        }
    } else {
        /* 失败时立即取走errno（见.ai_changes/0.1/210二.7）。Windows的_waccess对
           设备名与"\\\\.\\"命名空间路径给EINVAL（原先据此给false，是**假否定**：
           CPython的os.path.exists("nul")为true），对含"<>|?"等非法字符的路径
           也给EINVAL（这些形状CPython同样为false），故用CreateFileW再探一次，
           两者都不成立才false。 */
        int accessError = errno;
        if (devicePathExists(wide)) {
            *req->resultBool = true;
        } else {
            req->errorNumber = accessError;
            *req->resultBool = false;
        }
    }
    free(wide);
#else
    char *utf8 = viola$lang$string$toCharString(req->path);
    if (access(utf8, F_OK) == 0) {
        *req->resultBool = true;
    } else {
        req->errorNumber = errno;
        *req->resultBool = false;
    }
    free(utf8);
#endif
    req->done = 1;
}

static void handleGetAtime(viola$lang$global_resource_manager$Request *base) {
    viola$os$path$PathRequest *req = (viola$os$path$PathRequest *)base;
    pathStatBuf st;
    if (statPathWithRefinedError(req->path, &st, true, &req->errorNumber)) {
        *req->resultU64 = STAT_ATIME_SEC(st);
    } else {
        *req->resultU64 = 0;
    }
    req->done = 1;
}

static void handleGetCtime(viola$lang$global_resource_manager$Request *base) {
    viola$os$path$PathRequest *req = (viola$os$path$PathRequest *)base;
    pathStatBuf st;
    if (statPathWithRefinedError(req->path, &st, true, &req->errorNumber)) {
        *req->resultU64 = STAT_CTIME_SEC(st);
    } else {
        *req->resultU64 = 0;
    }
    req->done = 1;
}

static void handleGetMtime(viola$lang$global_resource_manager$Request *base) {
    viola$os$path$PathRequest *req = (viola$os$path$PathRequest *)base;
    pathStatBuf st;
    if (statPathWithRefinedError(req->path, &st, true, &req->errorNumber)) {
        *req->resultU64 = STAT_MTIME_SEC(st);
    } else {
        *req->resultU64 = 0;
    }
    req->done = 1;
}

static void handleGetSize(viola$lang$global_resource_manager$Request *base) {
    viola$os$path$PathRequest *req = (viola$os$path$PathRequest *)base;
    pathStatBuf st;
    if (statPathWithRefinedError(req->path, &st, true, &req->errorNumber)) {
        *req->resultU64 = (viola$lang$uint64)st.st_size;
    } else {
        *req->resultU64 = 0;
    }
    req->done = 1;
}

static void handleIsDir(viola$lang$global_resource_manager$Request *base) {
    viola$os$path$PathRequest *req = (viola$os$path$PathRequest *)base;
    pathStatBuf st;
    if (statPathWithError(req->path, &st, true, &req->errorNumber)) {
        *req->resultBool = statBufIsDir(&st);
    } else {
        *req->resultBool = false;
    }
    req->done = 1;
}

static void handleIsFile(viola$lang$global_resource_manager$Request *base) {
    viola$os$path$PathRequest *req = (viola$os$path$PathRequest *)base;
    pathStatBuf st;
    if (statPathWithError(req->path, &st, true, &req->errorNumber)) {
        *req->resultBool = statBufIsReg(&st);
    } else {
        *req->resultBool = false;
    }
    req->done = 1;
}

static void handleIsLink(viola$lang$global_resource_manager$Request *base) {
    viola$os$path$PathRequest *req = (viola$os$path$PathRequest *)base;
    /* 两边同一套判定：lstat + S_ISLNK（见.ai_changes/0.1/216与statFromHandleInto）。
       改前Windows分支查的是"有没有重解析点属性"，于是junction（MOUNT_POINT）
       也被当成链接——CPython 3.14.7实测islink(junction)=False（bpo-37834），
       现在两边都只认IO_REPARSE_TAG_SYMLINK。 */
    pathStatBuf st;
    if (statPathWithError(req->path, &st, false, &req->errorNumber)) {
        *req->resultBool = statBufIsLink(&st);
    } else {
        *req->resultBool = false;
    }
    req->done = 1;
}

static void handleIsJunction(viola$lang$global_resource_manager$Request *base) {
    viola$os$path$PathRequest *req = (viola$os$path$PathRequest *)base;
#ifdef _WIN32
    /* 与CPython的os.path.isjunction同口径（见.ai_changes/0.1/216）：lstat的重解析点
       tag是否为IO_REPARSE_TAG_MOUNT_POINT。CPython的实现是
       `os.lstat(path).st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT`；本库的
       Stat没有st_reparse_tag字段，故在处理器里直接读tag（同一句调用）。
       失败（缺失/不可读/不是重解析点）一律false，不置errorNumber——谓词族口径
       （见.ai_changes/0.1/212二.10）：CPython的ntpath.isjunction把OSError与
       ValueError都吞掉返回False，含内嵌NUL的路径也一样（os.lstat抛ValueError
       后被吞），故这里也不需要入口级的NUL检查。 */
    wchar_t *wide = toWide(req->path);
    DWORD tag = 0;
    HANDLE h = CreateFileW(wide, 0, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                           NULL, OPEN_EXISTING,
                           FILE_FLAG_OPEN_REPARSE_POINT | FILE_FLAG_BACKUP_SEMANTICS, NULL);
    free(wide);
    if (h != INVALID_HANDLE_VALUE) {
        FILE_ATTRIBUTE_TAG_INFO tagInfo;
        if (GetFileInformationByHandleEx(h, FileAttributeTagInfo, &tagInfo, sizeof(tagInfo))) {
            tag = tagInfo.ReparseTag;
        }
        CloseHandle(h);
    }
    *req->resultBool = tag == IO_REPARSE_TAG_MOUNT_POINT;
#else
    /* POSIX：posixpath.isjunction就是"os.fspath(path); return False"——不查
       文件系统、不抛异常（含内嵌NUL的路径也返回false，故本处理器不读路径，
       入口也不做NUL检查；见.ai_changes/0.1/216）。 */
    (void)req->path;
    *req->resultBool = false;
#endif
    req->done = 1;
}

#ifndef _WIN32
/* join(path, "..")：posixpath.ismount取父目录的方式（见handleIsMount的POSIX分支）。
   以分隔符结尾的路径不重复加分隔符（join("a/", "..")=="a/.."）、空路径给".."。
   POSIX上join就是拼接。 */
static viola$lang$string *parentJoinDotDot(viola$lang$string *path,
                                           viola$threads$Listener *listener) {
    viola$lang$uint16 dotdot[2] = {(viola$lang$uint16)'.', (viola$lang$uint16)'.'};
    viola$lang$string *dots = newStringFromUnits(dotdot, 2);
    viola$lang$string *result = NULL;
    if (path->length > 0 && isSep(path->data[path->length - 1])) {
        result = concatStrings(path, dots, listener);
    } else {
        viola$lang$uint16 sep = pathSepChar();
        viola$lang$string *sepStr = newStringFromUnits(&sep, 1);
        viola$lang$string *base = concatStrings(path, sepStr, listener);
        result = concatStrings(base, dots, listener);
        releaseLocalString(base, listener);
        releaseLocalString(sepStr, listener);
    }
    releaseLocalString(dots, listener);
    return result;
}
#endif

#ifdef _WIN32
/* 去掉尾部的分隔符：ntpath.ismount里_getvolumepathname比较前两侧都做rstrip(seps)
   （"C:\\"→"C:"、"\\\\server\\share\\"→"\\\\server\\share"），本函数是同一口径。 */
static viola$lang$string *trimTrailingSeps(const viola$lang$string *s) {
    viola$lang$uint64 end = s->length;
    while (end > 0 && isSep(s->data[end - 1])) {
        end--;
    }
    return newStringFromUnits(s->data, end);
}

/* 与ntpath.ismount最后一个分支同一判据：路径与GetVolumePathNameW给的卷根都去掉
   尾分隔符后**大小写无关**地比较（CPython用casefold，这里沿用本文件的ASCII
   upperUnit口径——卷路径都是ASCII，差别只在非ASCII的怪异名字上）。
   GetVolumePathNameW失败（驱动器不存在/未就绪，如实测的"A:\\b"给WinError 2）
   时CPython的nt._getvolumepathname抛OSError（实测FileNotFoundError errno 2），
   本函数把该错误码经errorNumber带出（0=成功；见.ai_changes/0.1/224二.8：改前按
   谓词族口径吞掉返回false，是**假否定**，现与CPython一致改由入口抛异常）。
   wide为NULL（转宽字符串失败）时不算文件系统错误、errorNumber保持0、给false。 */
static viola$lang$bool isVolumeRoot(const viola$lang$string *path, int *errorNumber) {
    wchar_t *wide = toWide(path);
    wchar_t volumeBuffer[MAX_PATH * 4];
    viola$lang$bool result = false;
    *errorNumber = 0;
    if (wide != NULL && GetVolumePathNameW(wide, volumeBuffer, MAX_PATH * 4)) {
        viola$lang$string *volume = fromWide(volumeBuffer);
        viola$lang$string *trimmedPath = trimTrailingSeps(path);
        viola$lang$string *trimmedVolume = trimTrailingSeps(volume);
        result = stringsEqualIgnoreCase(trimmedPath, trimmedVolume);
        releaseLocalString(trimmedPath, NULL);
        releaseLocalString(trimmedVolume, NULL);
        releaseLocalString(volume, NULL);
    } else if (wide != NULL) {
        /* 失败原因立即取走（见.ai_changes/0.1/209二.6的做法）；CPython用
           PyErr_SetFromWindowsErr(0)，同样按GetLastError分类 */
        *errorNumber = errnoFromWindowsError(GetLastError());
    }
    free(wide);
    return result;
}
#endif

static void handleIsMount(viola$lang$global_resource_manager$Request *base) {
    viola$os$path$PathRequest *req = (viola$os$path$PathRequest *)base;
#ifdef _WIN32
    /* 与ntpath.ismount（CPython 3.14）同一算法（见.ai_changes/0.1/223二.13的答复
       "前者应当统一"）：原先只做纯语法判定，把"驱动器根/UNC根"的判定与isabs的
       "根"定义割裂开，于是 isabs("/")=true 而 ismount("/")=false（同库两条谓词
       对"根"的定义相反），另有11种形状偏离ntpath的实测行为。现在按CPython的
       四步走：
         ① path = abspath(path)（先normpath再GetFullPathNameW，与ntpath同序）；
         ② splitroot(path) → (驱动器前缀, 根, 尾部)；
         ③ 驱动器前缀以分隔符开头（UNC/设备形式："//server/share"、"\\?\C:"、
            "\\.\nul"）→ 尾部为空即根；
         ④ 根非空且尾部为空（"C:\"、"/"、"\\"经abspath后都是"C:\"这类）→ 根；
         ⑤ 其余交给GetVolumePathNameW（识别"挂载到目录的卷"，如C:\mnt上是另一个
            卷）。第⑤步要查文件系统，故不再是纯语法判定；"驱动器不存在/未就绪"
            （A:\b）时CPython在这一步抛FileNotFoundError，本库自224二.8起把失败
            记到req->errorNumber上，由入口抛异常（改前吞掉返回false）。
    内嵌'\0'的路径（见.ai_changes/0.1/226二.12）：ntpath.ismount的①abspath与②
    splitroot都是**纯字符串**运算（NUL原样保留、不会撞上），只有走到第⑤步
    _getvolumepathname的路径才抛ValueError（实测3.14.7：ismount("//server/\0share")
    与ismount("\\\\.\\C:\0")都是True，因为它们在splitroot一步就给出了"根"）。
    故本处理器对含NUL的路径改用纯字符串的normpath（与ntpath.abspath的normpath
    一步同形；只差"相对路径接cwd"——含NUL的相对路径在任何形态下都落不进③④，
    接不接cwd都走⑤，判定相同），③④照常判定；只有真会走到⑤的路径才记下
    nulBlocked=1、result写false，由入口抛异常（自225二.5起POSIX侧仍是入口直接
    给false，见入口）。原先在入口对所有含NUL的Windows路径一律先抛、result给
    false，与CPython的这两个True不符，是"假阳性异常"（见225.txt二.12）。 */
    viola$lang$string *absolute = NULL;
    /* abspath/normpath都是纯字符串运算（不提交请求），故在处理器里直接调用；
       listener传NULL——这里的释放/规范化不需要上报
       （处理器没有listener参数，同本文件POSIX分支的写法）。
       含NUL的路径不能走abspath：abspath自223二.12起对这类路径主动抛异常
       （会经listener=NULL落空），且GetFullPathNameW只见NUL之前的部分。 */
    if (pathHasNul(req->path)) {
        viola$os$path$normpath(req->path, &absolute, NULL);
    } else {
        viola$os$path$abspath(req->path, &absolute, NULL);
    }
    viola$os$path$SplitRoot sr = splitRoot(absolute);
    if (sr.driveLen > 0 && isSep(absolute->data[0])) {
        *req->resultBool = sr.tailLen == 0;
    } else if (sr.rootLen > 0 && sr.tailLen == 0) {
        *req->resultBool = true;
    } else if (pathHasNul(req->path)) {
        /* 真要走GetVolumePathNameW了：这一步在CPython里撞上NUL抛ValueError
           （errno通道不通，错误码不合用），由入口按非法路径上报 */
        req->nulBlocked = 1;
        *req->resultBool = false;
    } else {
        *req->resultBool = isVolumeRoot(absolute, &req->errorNumber);
    }
    releaseLocalString(absolute, NULL);
#else
    /* 与posixpath.ismount（CPython 3.14，2026-09-29实测3.14.4）同一算法
       （见.ai_changes/0.1/223二.13的答复"前者应当统一"）：
         ① lstat(path)——**不跟随符号链接**：符号链接永远不是挂载点；
         ② 父目录是join(path, "..")（**不是dirname**：posixpath用join，
            "/"的父目录是"/.."而不是它自己；用dirname的话"根"这一形状会
            被误判成非挂载点，实测posixpath.ismount("/")为true）；
         ③ 判据是"父目录在**另一个设备**上"或"路径与父目录是**同一个inode**"
            ——后者对文件系统根成立（"/"与"/.."是同一个目录，subvolume根同理）。
       原先只看st_dev并用dirname取父目录，于是ismount("/")=false（CPython为true）；
       谓词族口径不变：任何失败（不存在/权限/含内嵌NUL——自225二.5起入口直接给
       false，不再抛异常，同posixpath.ismount）给false。
       CPython在②取不到stat时会先realpath(parent)再试一次，本库不实现这一层
       （见报告"有意保留"：它只在父目录不可查时才走到）。 */
    pathStatBuf stPath;
    int pathError = 0;
    if (!statPathWithError(req->path, &stPath, false, &pathError)) {
        req->errorNumber = pathError;
        *req->resultBool = false;
    } else if (statBufIsLink(&stPath)) {
        *req->resultBool = false;
    } else {
        viola$lang$string *parent = parentJoinDotDot(req->path, NULL);
        pathStatBuf stParent;
        int parentError = 0;
        if (!statPathWithError(parent, &stParent, false, &parentError)) {
            /* 父目录取不到stat：路径本身存在而父目录不可查（如权限），
               属于真正的失败（见.ai_changes/0.1/210二.7上报） */
            req->errorNumber = parentError;
            *req->resultBool = false;
        } else {
            *req->resultBool =
                stPath.st_dev != stParent.st_dev || stPath.st_ino == stParent.st_ino;
        }
        /* 释放：递减计数，归零才析构（原先直接调用析构而不递减，计数从不归零，这些临时字符串只增不减地泄漏，见.ai_changes/0.1/191） */
        if (parent != NULL && viola$lang$refcount_dec(&parent->$refCount) == 0) {
            viola$lang$string$__del__$_0(parent, NULL);
        }
    }
#endif
    req->done = 1;
}

#ifdef _WIN32
/* Windows错误码 → errno：只给"用GetLastError报错"的接口用（CRT的接口自己
   就写errno，不需要转换）。映射口径与CPython 3.14实测一致：
   ERROR_INVALID_NAME(123)归到EINVAL而不是ENOENT（第243轮的差分实测：
   `os.stat("C:\\zz<>b")`在CPython是`OSError errno=22 winerror=123`，
   而"路径非法"若归ENOENT，用户`except FileNotFoundError`会把非法路径当
   "文件不存在"；见.ai_changes/0.1/243五·2的后续与viola/os.c里的同名映射）。 */
static int errnoFromWindowsError(DWORD code) {
    switch (code) {
        case ERROR_FILE_NOT_FOUND:       /* 2 */
        case ERROR_PATH_NOT_FOUND:       /* 3 */
        case ERROR_BAD_NETPATH:          /* 53 */
            return ENOENT;
        case 161:                        /* ERROR_BAD_PATHNAME */
            /* 成环联接上ismount的最后一步（GetVolumePathNameW）给161，CPython的
               PC/errmap.h把它归ENOENT，异常类是FileNotFoundError（实测3.14.7：
               ismount(cyc1) -> FileNotFoundError errno=2 winerror=161）。改前落到
               默认支路EIO、异常类是裸OSError（见.ai_changes/0.1/247五·1与246.txt五·58）。 */
            return ENOENT;
        case ERROR_INVALID_NAME:         /* 123 */
            return EINVAL;
        case ERROR_ACCESS_DENIED:        /* 5 */
            return EACCES;
        case ERROR_FILENAME_EXCED_RANGE: /* 206 */
        case ERROR_BUFFER_OVERFLOW:      /* 111 */
            return ENAMETOOLONG;
        case ERROR_DIRECTORY:            /* 267 */
            return ENOTDIR;
        case ERROR_INVALID_PARAMETER:    /* 87 */
            return EINVAL;
        default:
            /* 分类不出：按IO错误上报，不静默（见.ai_changes/0.1/210二.7） */
            return EIO;
    }
}
#endif

/* ================= 重解析点与"链接本身"的原语（Windows） ================= */
/* 215.txt五.3的第一条、第三条结论（本轮216修）：CPython在Windows上把"是不是链接"
   全部落在lstat上，而lstat的口径是"打开链接本身（FILE_FLAG_OPEN_REPARSE_POINT）
   + 看tag"：
     · os.path.islink = os.lstat() + S_ISLNK，只有tag为IO_REPARSE_TAG_SYMLINK
       才算链接，junction（IO_REPARSE_TAG_MOUNT_POINT）**不算**（bpo-37834；本机
       CPython 3.14.7实测：islink(junction)=False、islink(符号链接)=True）；
     · os.path.isjunction（3.12+）= lstat().st_reparse_tag == MOUNT_POINT
       （POSIX上posixpath.isjunction是纯`return False`，不查文件系统、不抛异常）；
     · os.path.realpath 会解析重解析点（改前本库只用GetFullPathNameW，junction
       下给出的还是链接自己的名字）。
   下面这套原语与viola/os.c的handleReadlink是同一组调用序列（那边是静态函数，
   两个编译单元各持有一份；REPARSE_DATA_BUFFER同样按ntifs.h的布局自带——zig自带的
   MinGW头文件里没有这个结构体，winioctl.h只给了FSCTL_GET_REPARSE_POINT）。 */
#ifdef _WIN32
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
} pathReparseData;

/* 打开"链接本身"（不跟随重解析点）：与CPython的os.lstat同一组旗标
   （0访问权限+全共享，实测CPython对独占打开的文件同样取得到属性）。 */
static HANDLE openReparsePoint(const wchar_t *wide) {
    return CreateFileW(wide, 0, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                       NULL, OPEN_EXISTING,
                       FILE_FLAG_OPEN_REPARSE_POINT | FILE_FLAG_BACKUP_SEMANTICS, NULL);
}

/* 取重解析点tag。成功返回true（*tag已写好）；"不是重解析点"、路径不可查、
   数据不可用都返回false（不设errno——各调用方有自己的失败口径）。 */
static viola$lang$bool readReparseTag(const wchar_t *wide, DWORD *tag) {
    HANDLE h = openReparsePoint(wide);
    if (h == INVALID_HANDLE_VALUE) {
        return false;
    }
    /* MAXIMUM_REPARSE_DATA_BUFFER_SIZE（winnt.h给的16KB上限）缓冲，一次读全 */
    unsigned char buffer[MAXIMUM_REPARSE_DATA_BUFFER_SIZE];
    DWORD returned = 0;
    viola$lang$bool ok = false;
    if (DeviceIoControl(h, FSCTL_GET_REPARSE_POINT, NULL, 0, buffer, sizeof(buffer),
                        &returned, NULL) && returned >= 16) {
        *tag = ((pathReparseData *)buffer)->ReparseTag;
        ok = true;
    }
    CloseHandle(h);
    return ok;
}

/* 取重解析点的substitute name（NT对象名，如\??\C:\...）。CPython的os.readlink取的
   也是substitute name而不是print name（bpo-40654），realpath要拿它继续当路径用。
   成功返回true（out里是UTF-16码元+结尾NUL，*length是码元数，不含NUL）；
   数据可用但缓冲区不足时返回false并把所需长度（不含NUL）写进*length；
   不是重解析点/数据不可用时返回false且*length为0。 */
static viola$lang$bool readReparseSubstitute(const wchar_t *wide, wchar_t *out,
                                             size_t capacity, size_t *length) {
    *length = 0;
    HANDLE h = openReparsePoint(wide);
    if (h == INVALID_HANDLE_VALUE) {
        return false;
    }
    unsigned char buffer[MAXIMUM_REPARSE_DATA_BUFFER_SIZE];
    DWORD returned = 0;
    viola$lang$bool ok = false;
    if (DeviceIoControl(h, FSCTL_GET_REPARSE_POINT, NULL, 0, buffer, sizeof(buffer),
                        &returned, NULL) && returned >= 16) {
        pathReparseData *data = (pathReparseData *)buffer;
        const char *bytes = NULL;
        size_t offset = 0;
        size_t byteLength = 0;
        if (data->ReparseTag == IO_REPARSE_TAG_SYMLINK) {
            bytes = (const char *)data->SymbolicLinkReparseBuffer.PathBuffer;
            offset = data->SymbolicLinkReparseBuffer.SubstituteNameOffset;
            byteLength = data->SymbolicLinkReparseBuffer.SubstituteNameLength;
        } else if (data->ReparseTag == IO_REPARSE_TAG_MOUNT_POINT) {
            bytes = (const char *)data->MountPointReparseBuffer.PathBuffer;
            offset = data->MountPointReparseBuffer.SubstituteNameOffset;
            byteLength = data->MountPointReparseBuffer.SubstituteNameLength;
        }
        /* 边界检查同viola/os.c的handleReadlink：整段必须落在DeviceIoControl给出的
           数据里（PathBuffer在缓冲区内的偏移是16），长度必须是偶数（UTF-16码元） */
        if (bytes != NULL && byteLength % sizeof(wchar_t) == 0 &&
            offset + byteLength <= (size_t)returned - 16) {
            size_t count = byteLength / sizeof(wchar_t);
            *length = count;
            if (count + 1 <= capacity) {
                const wchar_t *name = (const wchar_t *)(bytes + offset);
                for (size_t i = 0; i < count; i++) {
                    out[i] = name[i];
                }
                out[count] = L'\0';
                ok = true;
            }
        }
    }
    CloseHandle(h);
    return ok;
}

/* substitute name开头的NT对象名前缀"\??\"换成Win32 verbatim前缀"\\?\"——长度不变，
   故逐码元照抄后只动第2个码元（与viola/os.c的newStringFromReparseTarget同一口径，
   也正是CPython 3.14.7的os.readlink口径）。 */
static void normalizeReparsePrefix(wchar_t *target) {
    if (target[0] == L'\\' && target[1] == L'?' && target[2] == L'?' &&
        target[3] == L'\\') {
        target[1] = L'\\';
    }
}

/* ================= realpath用的原语（Windows） ================= */
/* CPython 3.14.7的ntpath.realpath（非strict）走的算法：
     path = normpath(path)（词法折叠）
     → 没有\\?\前缀且不是绝对路径时拼cwd
     → _getfinalpathname(整条路径)：CreateFileW（**跟随**重解析点）+
       GetFinalPathNameByHandleW，得到逐分量规范化大小写、解析掉重解析点的路径
     → 整条路径不存在时 _getfinalpathname_nonstrict：反复剥掉最后一个分量、
       对剩下的前缀重试（并在每一级上自己readlink解析链接，见_readlink_deep），
       最后把剥下来的分量**按原样**拼回去（不改变缺失尾段的大小写；只有错误码
       落在_findfirstfile集合里时才改用目录项里的规范名，见.ai_changes/0.1/266二.7）
     → 原路径没有\\?\前缀时把结果的前缀去掉（去掉前再解析一次确认等价）。
   本库改前只有GetFullPathNameW（=只做词法折叠），故junction下给的是链接自己的
   名字、大小写不规范化。下面是这套算法的C实现，逐条对应ntpath.py的同名函数。 */

/* 复制一个宽串（调用方free） */
static wchar_t *dupWide(const wchar_t *text) {
    size_t length = wcslen(text);
    /* 分配走OOM助手：长度+1个宽字符，无回退（见.ai_changes/0.1/207五.2） */
    wchar_t *copy = (wchar_t *)viola$mallocArray(length + 1, sizeof(wchar_t));
    memcpy(copy, text, sizeof(wchar_t) * (length + 1));
    return copy;
}

/* 大小写无关的相等（对应CPython的normcase比较；Windows上normcase只做小写化） */
static viola$lang$bool wideEqualsFold(const wchar_t *a, const wchar_t *b) {
    return _wcsicmp(a, b) == 0;
}

/* ntpath.isabs（s[:3]把'/'换成'\\'后："X:\\"或"\\\\"开头才算绝对） */
static viola$lang$bool wideIsAbsolute(const wchar_t *path) {
    wchar_t head[4] = {L'\0', L'\0', L'\0', L'\0'};
    for (size_t i = 0; i < 3 && path[i] != L'\0'; i++) {
        head[i] = (path[i] == L'/') ? L'\\' : path[i];
    }
    return (head[1] == L':' && head[2] == L'\\') ||
           (head[0] == L'\\' && head[1] == L'\\');
}

/* 根前缀的长度（splitdrive的意思："C:\"、"C:"、"\\server\share\"、"\\?\C:"、
   "\\?\UNC\server\share\"；无根给0）。剥分量时不许剥到根里面去。 */
static size_t wideRootLength(const wchar_t *path) {
    size_t length = wcslen(path);
    if (length >= 2 && (path[0] == L'\\' || path[0] == L'/') &&
        (path[1] == L'\\' || path[1] == L'/')) {
        size_t i = 2;
        if (i + 2 <= length && (path[i] == L'?' || path[i] == L'.') &&
            (path[i + 1] == L'\\' || path[i + 1] == L'/')) {
            i += 2;
            if (i + 4 <= length &&
                (path[i] == L'U' || path[i] == L'u') &&
                (path[i + 1] == L'N' || path[i + 1] == L'n') &&
                (path[i + 2] == L'C' || path[i + 2] == L'c') &&
                (path[i + 3] == L'\\' || path[i + 3] == L'/')) {
                i += 4;     /* \\?\UNC\ 之后按 \\server\share 走 */
            } else {
                /* \\?\C: / \\.\C:：根就是整段"\\?\C:"（没有尾分隔符） */
                while (i < length && path[i] != L'\\' && path[i] != L'/') {
                    i++;
                }
                return i;
            }
        }
        /* \\server\share：跳过server与share两段（各自后面的分隔符也算根） */
        for (int part = 0; part < 2; part++) {
            while (i < length && path[i] != L'\\' && path[i] != L'/') {
                i++;
            }
            if (i < length) {
                i++;
            }
        }
        return i;
    }
    if (length >= 2 && path[1] == L':') {
        if (length >= 3 && (path[2] == L'\\' || path[2] == L'/')) {
            return 3;
        }
        return 2;
    }
    if (length >= 1 && (path[0] == L'\\' || path[0] == L'/')) {
        return 1;
    }
    return 0;
}

/* ntpath.split的C版：head的长度写进*headLength（不含尾分隔符，根除外）、
   最后一个分量的起点写进*nameOffset。路径以分隔符结尾或只剩根时，分量是空串。 */
static void wideSplit(const wchar_t *path, size_t *headLength, size_t *nameOffset) {
    size_t length = wcslen(path);
    size_t root = wideRootLength(path);
    size_t i = length;
    while (i > root && path[i - 1] != L'\\' && path[i - 1] != L'/') {
        i--;
    }
    *nameOffset = i;
    size_t head = i;
    while (head > root && (path[head - 1] == L'\\' || path[head - 1] == L'/')) {
        head--;
    }
    *headLength = head;
}

/* 把tail拼到已解析出来的路径后面（CPython的`join(path, tail) if tail else path`）：
   path以分隔符结尾时不重复加分隔符。 */
static wchar_t *joinResolvedAndTail(const wchar_t *path, const wchar_t *tail,
                                    size_t tailLength) {
    size_t pathLength = wcslen(path);
    viola$lang$bool needsSep = tailLength > 0 && pathLength > 0 &&
                               path[pathLength - 1] != L'\\' &&
                               path[pathLength - 1] != L'/';
    /* 分配走OOM助手：长度算好一次分配，无回退（见.ai_changes/0.1/207五.2） */
    wchar_t *result = (wchar_t *)viola$mallocArray(
        pathLength + (needsSep ? 1 : 0) + tailLength + 1, sizeof(wchar_t));
    memcpy(result, path, sizeof(wchar_t) * pathLength);
    size_t offset = pathLength;
    if (needsSep) {
        result[offset++] = L'\\';
    }
    memcpy(result + offset, tail, sizeof(wchar_t) * tailLength);
    result[offset + tailLength] = L'\0';
    return result;
}

/* CPython的_readlink_deep：反复readlink直到不再是符号链接（相对目标按链接自己所在
   目录解析、用seen集合挡住循环）。返回堆串（调用方free）；解析不动时返回当前路径
   的副本。CPython的seen集合无上限，这里按40个（旧版的_MAXSYMLINKS上限）截断。
   改前（见.ai_changes/0.1/246五·F1）这里的tag判定只认IO_REPARSE_TAG_SYMLINK，**把
   junction排除在外**：悬挂目录联接（链接条目在、目标目录已删）这一路"系统解析不了
   就自己跟随链接"根本没走，直接退化成"逐级剥分量"，于是realpath给的是**联接自己**
   的路径（实测：realpath(sb\j_dang)=sb\j_dang，CPython 3.14.7给sb\gone）。
   CPython的nt._readlink对MOUNT_POINT与SYMLINK一视同仁地取substitute name
   （本文件的readReparseSubstitute也是），故这里接受**两种**tag。 */
static wchar_t *readLinkDeepAlloc(const wchar_t *wide) {
    wchar_t *current = dupWide(wide);
    wchar_t *seen[40];
    size_t seenCount = 0;
    while (seenCount < 40) {
        DWORD tag = 0;
        if (!readReparseTag(current, &tag) ||
            (tag != IO_REPARSE_TAG_SYMLINK && tag != IO_REPARSE_TAG_MOUNT_POINT)) {
            break;      /* 不是链接（或打不开/取不到tag）：到此为止（CPython的readlink抛
                           ERROR_NOT_A_REPARSE_POINT(4390)——它在_readlink_deep的
                           allowed_winerror表里，同样break） */
        }
        viola$lang$bool repeated = false;
        for (size_t i = 0; i < seenCount; i++) {
            if (wideEqualsFold(seen[i], current)) {
                repeated = true;
                break;
            }
        }
        if (repeated) {
            break;      /* 循环（CPython的`while normcase(path) not in seen`） */
        }
        seen[seenCount++] = dupWide(current);
        /* 先问目标长度：readReparseSubstitute在"数据可用但缓冲区不足"时同样返回false，
           但会把所需长度写进targetLength，故这里**只看长度**。改前（见.ai_changes/0.1/246
           五·F1）这一处是`if (!readReparseSubstitute(current, NULL, 0, &targetLength)
           || targetLength == 0) break;`——把询问调用必然的false当成了"读不到目标"，
           于是每一个重解析点都在这里断掉、**下面"自己跟随链接"的代码从未执行过**：
           这既解释了"悬挂联接realpath给链接自己"，也意味着悬挂符号链接同样没被跟随
           （本库此前这条路径等于空转，真正的跟随全靠系统调用，系统跟随不了就退化）。 */
        size_t targetLength = 0;
        (void)readReparseSubstitute(current, NULL, 0, &targetLength);
        if (targetLength == 0) {
            break;      /* 打不开/不是重解析点/数据不可用：保持当前串（CPython的break） */
        }
        /* 分配走OOM助手：长度+1个宽字符，无回退（见.ai_changes/0.1/207五.2） */
        wchar_t *target = (wchar_t *)viola$mallocArray(targetLength + 1,
                                                       sizeof(wchar_t));
        if (!readReparseSubstitute(current, target, targetLength + 1, &targetLength)) {
            free(target);
            break;
        }
        normalizeReparsePrefix(target);
        if (wideIsAbsolute(target)) {
            free(current);
            current = target;
        } else if (tag != IO_REPARSE_TAG_SYMLINK) {
            /* CPython在相对目标这一支先问islink(old_path)：**只有符号链接**才按
               "相对链接所在目录"解析，其它重解析点（junction、以及r!=s的其它tag）
               "无从判断它相对谁解析"，原样返回当前路径（ntpath的注释原话）。
               本库的islink同样是lstat的S_ISLNK口径（只有SYMLINK tag算链接，
               junction不算，见viola/os.c的handleLstat），故这里等价于tag判定。
               实测限制：本机没有SeCreateSymbolicLinkPrivilege、mklink /J又把相对
               目标存成绝对substitute name，真正的"相对目标重解析点"造不出来，
               这一支只能按CPython源码口径实现（见.ai_changes/0.1/246五·F1）。 */
            free(target);
            break;
        } else {
            /* 相对目标：CPython按 join(dirname(old_path), target) 再normpath
               （这里用的是本库自己的dirname/join/normpath——三个都是纯字符串
               运算、不访问文件系统，故可以在处理器里直接调用）。 */
            viola$lang$string *currentStr = fromWide(current);
            viola$lang$string *targetStr = fromWide(target);
            viola$lang$string *dir = NULL;
            viola$lang$string *joined = NULL;
            viola$lang$string *normalized = NULL;
            viola$os$path$dirname(currentStr, &dir, NULL);
            /* join要的是字符串数组，故临时装两个元素（与split/splitext里构造
               返回值数组的写法一致，只是这里用完就释放） */
            viola$lang$string$$array *pair =
                (viola$lang$string$$array *)viola$malloc(sizeof(viola$lang$string$$array));
            pair->$refCount = 1;
            pair->$parent = NULL;
            pair->$$vtable = (viola$lang$ptr)&viola$lang$string$$array$$tag;
            pair->size = 2;
            pair->data = (viola$lang$string **)viola$mallocArray(2, sizeof(viola$lang$string *));
            pair->data[0] = dir;
            pair->data[1] = targetStr;
            viola$os$path$join(pair, &joined, NULL);
            free(pair->data);
            free(pair);
            viola$os$path$normpath(joined, &normalized, NULL);
            free(current);
            current = toWide(normalized);
            /* 释放：递减计数，归零才析构（见.ai_changes/0.1/191） */
            if (normalized != NULL && viola$lang$refcount_dec(&normalized->$refCount) == 0) {
                viola$lang$string$__del__$_0(normalized, NULL);
            }
            if (joined != NULL && viola$lang$refcount_dec(&joined->$refCount) == 0) {
                viola$lang$string$__del__$_0(joined, NULL);
            }
            if (dir != NULL && viola$lang$refcount_dec(&dir->$refCount) == 0) {
                viola$lang$string$__del__$_0(dir, NULL);
            }
            if (targetStr != NULL && viola$lang$refcount_dec(&targetStr->$refCount) == 0) {
                viola$lang$string$__del__$_0(targetStr, NULL);
            }
            if (currentStr != NULL && viola$lang$refcount_dec(&currentStr->$refCount) == 0) {
                viola$lang$string$__del__$_0(currentStr, NULL);
            }
            free(target);
        }
    }
    for (size_t i = 0; i < seenCount; i++) {
        free(seen[i]);
    }
    return current;
}

/* 按句柄取规范路径（CPython的_getfinalpathname）：CreateFileW（跟随重解析点）+
   GetFinalPathNameByHandleW(VOLUME_NAME_DOS)。成功返回堆串（调用方free），
   失败返回NULL并把winerror写进*error。 */
static wchar_t *finalPathNameAlloc(const wchar_t *wide, DWORD *error) {
    HANDLE h = CreateFileW(wide, 0,
                           FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, NULL,
                           OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, NULL);
    if (h == INVALID_HANDLE_VALUE) {
        *error = GetLastError();
        return NULL;
    }
    /* 先问所需长度（含结尾NUL）再按需分配：路径长于MAX_PATH时一次给不够会返回
       所需长度而不是失败（CPython的_getfinalpathname同样先问再分配） */
    DWORD needed = GetFinalPathNameByHandleW(h, NULL, 0, VOLUME_NAME_DOS);
    wchar_t *result = NULL;
    if (needed != 0) {
        /* 分配走OOM助手：needed已含结尾NUL，多给一个（见.ai_changes/0.1/207五.2） */
        wchar_t *buffer = (wchar_t *)viola$mallocArray((size_t)needed + 1,
                                                       sizeof(wchar_t));
        DWORD written = GetFinalPathNameByHandleW(h, buffer, needed + 1, VOLUME_NAME_DOS);
        if (written != 0 && written <= needed) {
            result = buffer;
        } else {
            *error = GetLastError();
            free(buffer);
        }
    } else {
        *error = GetLastError();
    }
    CloseHandle(h);
    return result;
}

/* CPython的allowed_winerror（_getfinalpathname_nonstrict的注释里逐码列出）：
   这些winerror表示"解析到此为止"，其余错误原样抛出。 */
static viola$lang$bool allowedResolveError(DWORD code) {
    switch (code) {
        case 1:     /* ERROR_INVALID_FUNCTION */
        case 2:     /* ERROR_FILE_NOT_FOUND */
        case 3:     /* ERROR_PATH_NOT_FOUND */
        case 5:     /* ERROR_ACCESS_DENIED */
        case 21:    /* ERROR_NOT_READY（无介质的驱动器） */
        case 32:    /* ERROR_SHARING_VIOLATION（如分页文件） */
        case 50:    /* ERROR_NOT_SUPPORTED（不支持重解析点） */
        case 53:    /* ERROR_BAD_NETPATH */
        case 65:    /* ERROR_NETWORK_ACCESS_DENIED */
        case 67:    /* ERROR_BAD_NET_NAME */
        case 87:    /* ERROR_INVALID_PARAMETER */
        case 123:   /* ERROR_INVALID_NAME */
        case 161:   /* ERROR_BAD_PATHNAME */
        case 1005:  /* ERROR_UNRECOGNIZED_VOLUME */
        case 1920:  /* ERROR_CANT_ACCESS_FILE */
        case 1921:  /* ERROR_CANT_RESOLVE_FILENAME（无法跟随的符号链接） */
            return true;
        default:
            return false;
    }
}

/* CPython的_getfinalpathname_nonstrict里`if ex.winerror in (1, 5, 32, 50, 87,
   1920, 1921)`这一支专查目录项（_findfirstfile）：这些错误下系统在查找前会把尾部
   的点与空格去掉（如"NUL."、"NUL.."、"NUL "都按"NUL"这个DOS设备名处理），
   目录项查得到的名字正是规范化后的最后分量名。CPython用它替换调用方给的尾分量，
   于是realpath("...\NUL.")给"...\NUL"（见.ai_changes/0.1/266二.7）。 */
static viola$lang$bool findFirstResolveError(DWORD code) {
    switch (code) {
        case 1:     /* ERROR_INVALID_FUNCTION */
        case 5:     /* ERROR_ACCESS_DENIED */
        case 32:    /* ERROR_SHARING_VIOLATION */
        case 50:    /* ERROR_NOT_SUPPORTED */
        case 87:    /* ERROR_INVALID_PARAMETER */
        case 1920:  /* ERROR_CANT_ACCESS_FILE */
        case 1921:  /* ERROR_CANT_RESOLVE_FILENAME */
            return true;
        default:
            return false;
    }
}

/* CPython的_findfirstfile：FindFirstFileW成功时把目录项的cFileName复制到out并
   返回true；失败（含"不是通配能匹配的名字"的一切错误）返回false，调用方回退到
   split给出的分量名。cFileName最多MAX_PATH个宽字符（Win32的目录项名上限）。 */
static viola$lang$bool findFirstFileName(const wchar_t *wide, wchar_t *out,
                                         size_t capacity) {
    WIN32_FIND_DATAW data;
    HANDLE h = FindFirstFileW(wide, &data);
    if (h == INVALID_HANDLE_VALUE) {
        return false;
    }
    FindClose(h);
    size_t length = wcslen(data.cFileName);
    if (length + 1 > capacity) {
        return false;
    }
    memcpy(out, data.cFileName, sizeof(wchar_t) * (length + 1));
    return true;
}

/* CPython的_getfinalpathname_nonstrict：逐级剥离最后一个分量、对剩下的前缀重试，
   并把剥下来的分量按原样拼回去（findfirst集合里的错误改用目录项的规范名，见上）。
   成功返回堆串（调用方free——路径被剥完时至少返回
   tail的副本）；遇到allowed集合之外的winerror时返回**NULL**并把该winerror写进
   *error（调用方据此上报异常，同CPython在_getfinalpathname那一行直接raise）。
   改前（见.ai_changes/0.1/246五·F2）这一支也走"result == NULL → 返回tail的副本"的
   兜底（那时tail是空串），于是**失败退化成"成功返回空串"**：handleRealPath拿到
   非NULL就照常写结果、errorNumber保持0，最终给调用方一个空字符串、**不抛异常**。
   实测形状：junction指向文件（CreateFileW给267=ERROR_DIRECTORY，不在allowed表里）
   时CPython抛NotADirectoryError(267)，改前本库给空串（realpath(j_file)=""、无异常）。 */
static wchar_t *finalPathNameNonstrictAlloc(const wchar_t *wide, DWORD *error) {
    size_t length = wcslen(wide);
    /* tail缓冲：最坏情况是原路径的全部码元（分量之间还要加分隔符，故+2）。
       findfirst取回的规范名可能比调用方给的分量更长（如8.3短名展开成长名），
       故容量单独记账、需要时扩容（见下面的tail增长）。 */
    size_t tailCapacity = length + 2;
    wchar_t *tail = (wchar_t *)viola$mallocArray(tailCapacity, sizeof(wchar_t));
    size_t tailLength = 0;
    tail[0] = L'\0';
    wchar_t *current = dupWide(wide);
    wchar_t *result = NULL;
    viola$lang$bool failed = false;
    while (current[0] != L'\0') {
        DWORD resolveError = 0;
        wchar_t *resolved = finalPathNameAlloc(current, &resolveError);
        if (resolved != NULL) {
            result = joinResolvedAndTail(resolved, tail, tailLength);
            free(resolved);
            break;
        }
        if (!allowedResolveError(resolveError)) {
            *error = resolveError;
            failed = true;
            break;
        }
        /* 系统解析不了这一级：自己跟随链接（CPython的_readlink_deep），
           若确实解析出了别的路径就带上tail返回 */
        wchar_t *target = readLinkDeepAlloc(current);
        if (!wideEqualsFold(target, current)) {
            result = joinResolvedAndTail(target, tail, tailLength);
            free(target);
            break;
        }
        free(target);
        /* 剥离最后一个分量（CPython的`path, name = split(path)`；上一支错误码在
           findfirst集合里时CPython先用_findfirstfile取回规范化的分量名，见
           .ai_changes/0.1/266二.7） */
        size_t headLength = 0;
        size_t nameOffset = 0;
        wideSplit(current, &headLength, &nameOffset);
        const wchar_t *name = current + nameOffset;
        wchar_t foundName[MAX_PATH];
        if (findFirstResolveError(resolveError) &&
            findFirstFileName(current, foundName, MAX_PATH)) {
            name = foundName;
        }
        if (headLength > 0 && name[0] == L'\0') {
            /* 只剩根了（如"C:\"）：返回"根+tail"（CPython的`if path and not
               name`）。设备形式的根可能少了尾分隔符（`\\.\C:`）——**有尾段时**
               补一个再问系统一次，否则得到的是"原样前缀+尾段"（`\\.\C:\x`），
               而CPython对`\\.\C:\`求规范名得`\\?\C:\`、去前缀后给`C:\x`
               （见.ai_changes/0.1/256五·D2）。没有尾段时不能补：CPython对整条就是
               根、尚未剥下任何分量的`\\.\C:`直接`return path + tail`，原样保留
               设备前缀；补反斜杠会解析成`\\?\C:\`、再去前缀成`C:\`。`\\?\C:`
               同理应原样保留（见.ai_changes/0.1/266二.7）。 */
            size_t rootLength = wcslen(current);
            if (tailLength > 0 && rootLength > 0 &&
                current[rootLength - 1] != L'\\'
                    && current[rootLength - 1] != L'/') {
                wchar_t *rootWithSep = (wchar_t *)viola$mallocArray(
                    rootLength + 2, sizeof(wchar_t));
                memcpy(rootWithSep, current, sizeof(wchar_t) * rootLength);
                rootWithSep[rootLength] = L'\\';
                rootWithSep[rootLength + 1] = L'\0';
                DWORD rootError = 0;
                wchar_t *resolvedRoot = finalPathNameAlloc(rootWithSep, &rootError);
                free(rootWithSep);
                if (resolvedRoot != NULL) {
                    result = joinResolvedAndTail(resolvedRoot, tail, tailLength);
                    free(resolvedRoot);
                    break;
                }
            }
            result = joinResolvedAndTail(current, tail, tailLength);
            break;
        }
        /* tail = name + "\" + tail（按原样，不改变大小写） */
        size_t nameLength = wcslen(name);
        if (nameLength > 0) {
            size_t sep = tailLength > 0 ? 1 : 0;
            size_t needed = nameLength + sep + tailLength + 1;
            if (needed > tailCapacity) {
                /* findfirst给的名字可能比原分量长：按需翻倍扩容（分配走OOM助手，
                   无回退，见.ai_changes/0.1/207五.2） */
                size_t grown = tailCapacity * 2;
                while (grown < needed) {
                    grown *= 2;
                }
                wchar_t *moved = (wchar_t *)viola$mallocArray(grown, sizeof(wchar_t));
                memcpy(moved, tail, sizeof(wchar_t) * tailLength);
                free(tail);
                tail = moved;
                tailCapacity = grown;
            }
            memmove(tail + nameLength + sep, tail, sizeof(wchar_t) * tailLength);
            memcpy(tail, name, sizeof(wchar_t) * nameLength);
            if (sep != 0) {
                tail[nameLength] = L'\\';
            }
            tailLength += nameLength + sep;
            tail[tailLength] = L'\0';
        }
        current[headLength] = L'\0';
    }
    if (result == NULL && !failed) {
        /* 路径被剥完（或只剩根时的重复进入）：CPython的`return tail` */
        result = dupWide(tail);
    }
    free(tail);
    free(current);
    return result;
}
#endif

#ifndef _WIN32
/* ---- POSIX realpath的辅助件（算法、与CPython的对应关系见handleRealPath） ---- */

/* 待处理分量栈/在飞链接栈：items[size-1]是栈顶。值为NULL的条目是哨兵——某个
   符号链接的目标分量已经处理完，弹出时把该链接从在飞表里去掉（环检测）。
   容量按需翻倍（分配走OOM助手，无回退，见.ai_changes/0.1/207五.2）。 */
typedef struct {
    char **items;
    size_t size;
    size_t capacity;
} viola$os$path$RealPathStack;

static void realPathStackPush(viola$os$path$RealPathStack *stack, char *text) {
    if (stack->size == stack->capacity) {
        size_t grown = stack->capacity == 0 ? 16 : stack->capacity * 2;
        char **moved = (char **)viola$mallocArray(grown, sizeof(char *));
        if (stack->size > 0) {
            memcpy(moved, stack->items, stack->size * sizeof(char *));
        }
        free(stack->items);
        stack->items = moved;
        stack->capacity = grown;
    }
    stack->items[stack->size++] = text;
}

/* 释放栈里剩下的条目与栈本身（正常结束时栈已空；本函数只为不泄漏而存在） */
static void realPathStackRelease(viola$os$path$RealPathStack *stack) {
    while (stack->size > 0) {
        free(stack->items[--stack->size]);
    }
    free(stack->items);
}

/* 把text按'/'切成分量、**逆序**压栈（栈顶是第一个分量，故弹出顺序是从左到右，
   与CPython的`rest.extend(target.split(sep)[::-1])`同）。空分量与"."由主循环
   跳过（CPython的`if not name or name == curdir`）。 */
static void realPathPushComponents(viola$os$path$RealPathStack *stack, const char *text) {
    size_t end = strlen(text);
    while (end > 0) {
        size_t start = end;
        while (start > 0 && text[start - 1] != '/') {
            start--;
        }
        size_t length = end - start;
        char *part = (char *)viola$mallocArray(length + 1, 1);
        memcpy(part, text + start, length);
        part[length] = '\0';
        realPathStackPush(stack, part);
        if (start == 0) {
            break;
        }
        end = start - 1;
    }
}

/* 缓冲区容量扩到至少needed字节（含结尾NUL）：翻倍并搬运，返回新指针 */
static char *realPathGrow(char *buffer, size_t *capacity, size_t needed) {
    if (needed <= *capacity) {
        return buffer;
    }
    size_t grown = *capacity;
    while (grown < needed) {
        grown *= 2;
    }
    char *moved = (char *)viola$mallocArray(grown, 1);
    memcpy(moved, buffer, *capacity);
    free(buffer);
    *capacity = grown;
    return moved;
}

/* 某条链接是否已在"在飞"表里（= CPython的seen字典里值为None的条目） */
static viola$lang$bool realPathLinkInFlight(const viola$os$path$RealPathStack *links,
                                            const char *text) {
    size_t i;
    for (i = 0; i < links->size; i++) {
        if (links->items[i] != NULL && strcmp(links->items[i], text) == 0) {
            return true;
        }
    }
    return false;
}

/* 在飞链接表的兜底上限。CPython 3.14不设上限（posixpath.realpath里maxlinks恒为
   None），"链接目标自身越展开越长"的病态形状会让它的seen字典无限增长；本库到
   上限后按非strict的环口径接受当前路径（真实的链接环到不了这里——它们在
   realPathLinkInFlight那一格就被接住了）。 */
#define VIOLA_PATH_REALPATH_MAX_LINKS 512

/* CPython 3.14的posixpath.realpath（非strict）的移植：先定起点（绝对路径用"/"、
   相对路径用getcwd），再逐分量lstat——命中符号链接就把链接目标的分量压回待处理
   栈（目标为绝对路径时已解析前缀重置为根）；**循环里的任何OSError都被吞掉**
   （非strict），故结果恒为绝对路径、一次也不抛。返回新分配的路径。
   唯一的失败上报是getcwd失败（errno写进*errorNumber，结果退化为"原样返回"）：
   CPython在那里也抛OSError——getcwd不在ignored_error的范围内。 */
static char *realPathResolve(const char *given, int *errorNumber) {
    *errorNumber = 0;
    size_t capacity = 256;
    char *path = (char *)viola$mallocArray(capacity, 1);
    size_t length;
    if (given[0] == '/') {
        path[0] = '/';
        path[1] = '\0';
        length = 1;
    } else {
        /* CPython：`path = sep if filename.startswith(sep) else getcwd()` */
        char cwd[PATH_MAX];
        if (getcwd(cwd, sizeof(cwd)) == NULL) {
            size_t givenLength = strlen(given);
            char *fallback = (char *)viola$mallocArray(givenLength + 1, 1);
            memcpy(fallback, given, givenLength + 1);
            free(path);
            *errorNumber = errno;
            return fallback;
        }
        length = strlen(cwd);
        path = realPathGrow(path, &capacity, length + 1);
        memcpy(path, cwd, length + 1);
    }

    viola$os$path$RealPathStack pending;
    pending.items = NULL;
    pending.size = 0;
    pending.capacity = 0;
    viola$os$path$RealPathStack links;
    links.items = NULL;
    links.size = 0;
    links.capacity = 0;
    realPathPushComponents(&pending, given);

    while (pending.size > 0) {
        char *name = pending.items[--pending.size];
        if (name == NULL) {
            /* 哨兵：一个符号链接的目标分量处理完了，它不再是"在飞"状态 */
            if (links.size > 0) {
                free(links.items[--links.size]);
            }
            continue;
        }
        if (name[0] == '\0' || strcmp(name, ".") == 0) {
            free(name);
            continue;
        }
        if (strcmp(name, "..") == 0) {
            /* CPython：`path = path[:path.rindex(sep)] or sep`——在**已解析**的
               前缀上按字符串截断（不是normpath的"分量栈"语义） */
            char *lastSep = strrchr(path, '/');
            free(name);
            if (lastSep != NULL && lastSep != path) {
                *lastSep = '\0';
                length = (size_t)(lastSep - path);
            } else {
                path[1] = '\0';
                length = 1;
            }
            continue;
        }
        /* newpath：CPython的`path + name`（前缀是根时只拼名字、不重复分隔符） */
        size_t nameLength = strlen(name);
        path = realPathGrow(path, &capacity,
                            length + (length == 1 ? 0 : 1) + nameLength + 1);
        if (length != 1) {
            path[length] = '/';
            length++;
        }
        memcpy(path + length, name, nameLength);
        length += nameLength;
        path[length] = '\0';
        /* lstat失败（ENOENT/ENOTDIR/EACCES/ENAMETOOLONG…）一律吞掉：非strict把该
           分量原样接下（CPython的`except ignored_error: pass` + `path = newpath`） */
        struct stat st;
        if (lstat(path, &st) == 0 && S_ISLNK(st.st_mode)) {
            char target[PATH_MAX];
            ssize_t targetLength = readlink(path, target, sizeof(target) - 1);
            if (targetLength > 0 && !realPathLinkInFlight(&links, path) &&
                links.size < VIOLA_PATH_REALPATH_MAX_LINKS) {
                target[targetLength] = '\0';
                /* 先把链接路径本身记进"在飞"表（下面的相对目标调整会把path退到
                   父目录） */
                size_t linkLength = strlen(path);
                char *linkCopy = (char *)viola$mallocArray(linkLength + 1, 1);
                memcpy(linkCopy, path, linkLength + 1);
                if (target[0] == '/') {
                    /* CPython：`if target.startswith(sep): path = sep` */
                    path[0] = '/';
                    path[1] = '\0';
                    length = 1;
                } else {
                    /* 相对目标相对**链接所在目录**解析：CPython里path此刻还停在父
                       目录（`path = newpath`只在"不是链接"那一支执行），目标分量是
                       接在父目录后面的。写法同".."那一格 */
                    char *lastSep = strrchr(path, '/');
                    if (lastSep != NULL && lastSep != path) {
                        *lastSep = '\0';
                        length = (size_t)(lastSep - path);
                    } else {
                        path[1] = '\0';
                        length = 1;
                    }
                }
                realPathStackPush(&links, linkCopy);
                /* 哨兵先压（它因此在目标分量**之下**、目标分量处理完才弹出），
                   再把目标的分量压上去（弹出顺序即链接目标从左到右） */
                realPathStackPush(&pending, NULL);
                realPathPushComponents(&pending, target);
            }
            /* readlink失败、链接成环、或到兜底上限：非strict吞掉、按"不是链接"
               处理——path保持newpath（CPython的`path = newpath; continue`） */
        }
        free(name);
    }
    realPathStackRelease(&links);
    realPathStackRelease(&pending);
    return path;
}
#endif

static void handleRealPath(viola$lang$global_resource_manager$Request *base) {
    viola$os$path$PathRequest *req = (viola$os$path$PathRequest *)base;
#ifdef _WIN32
    /* 复刻CPython 3.14.7的ntpath.realpath（见.ai_changes/0.1/216——215.txt五.3
       "其余结论"的第3条：改前本库只做GetFullPathNameW，既不解析重解析点、
       也不还原磁盘上的真实大小写）。逐句对应ntpath.realpath与
       _getfinalpathname_nonstrict：
       ① normpath（空路径于是变成"."，与CPython同）；
       ② 整串是"nul"（不分大小写）时直接给 \\.\NUL（bpo-38081）；
       ③ 没有\\?\前缀、且不是绝对路径时拼上cwd；
       ④ GetFinalPathNameByHandleW（跟随重解析点、VOLUME_NAME_DOS）成功即得；
          失败则进"逐级剥离 + 自己跟随符号链接"的非strict循环；
       ⑤ 去掉\\?\前缀——只在原来没有前缀、且**去掉后重新解析得到同一个串**时才去，
          重解析也失败时若失败原因与最初那次相同则照去；UNC形式\\?\UNC\x
          去成\\x。
       两处说明：
         · _findfirstfile（自266轮起实现，见.ai_changes/0.1/266二.7）：CPython对
           ERROR_INVALID_FUNCTION/ACCESS_DENIED/SHARING_VIOLATION/NOT_SUPPORTED/
           INVALID_PARAMETER/CANT_ACCESS_FILE/CANT_RESOLVE_FILENAME这7种winerror
           会去查目录项，用目录项里的规范化名字（Win32在查找前去掉尾部点/空格，
           故"...\NUL."给"...\NUL"）还原尾分量的大小写与形状；本库在
           finalPathNameNonstrictAlloc里同样调用FindFirstFileW；
         · strict参数：本库入口只有"非strict"一种口径（ENOENT不抛，见
           reportPathFailure的strict=false）。
       实测形状（cp_probe/realpath_cpython.txt、p19_realpath_edge.py）：junction
       与符号链接都会被解析到目标（改前不会）、磁盘上存在的路径还原真实大小写
       （C:\USERS\ALL USERS -> C:\ProgramData）、不存在的尾分量按原样接回
       （C:\Users\All Users\nope -> C:\ProgramData\nope）、\\?\前缀原样保留、
       \\.\C:\Windows -> C:\Windows；junction指向文件时CPython抛
       NotADirectoryError(267)，本库走同一errno上报（见下面nonstrict返回NULL）。 */
    viola$lang$string *normalized = NULL;
    viola$os$path$normpath(req->path, &normalized, NULL);
    wchar_t *wide = toWide(normalized);
    releaseLocalString(normalized, NULL);
    /* ② "nul" */
    if (wideEqualsFold(wide, L"nul")) {
        free(wide);
        *req->resultString = fromWide(L"\\\\.\\NUL");
        req->done = 1;
        return;
    }
    /* ③ 没有\\?\前缀且非绝对路径：拼cwd */
    viola$lang$bool hadPrefix = wcsncmp(wide, L"\\\\?\\", 4) == 0;
    if (!hadPrefix && !wideIsAbsolute(wide)) {
        wchar_t cwdBuffer[MAX_PATH * 4];
        if (_wgetcwd(cwdBuffer, MAX_PATH * 4) != NULL) {
            viola$lang$string *cwdStr = fromWide(cwdBuffer);
            viola$lang$string *pathStr = fromWide(wide);
            /* join要的是字符串数组，故临时装两个元素（写法同readLinkDeepAlloc） */
            viola$lang$string$$array *pair =
                (viola$lang$string$$array *)viola$malloc(sizeof(viola$lang$string$$array));
            pair->$refCount = 1;
            pair->$parent = NULL;
            pair->$$vtable = (viola$lang$ptr)&viola$lang$string$$array$$tag;
            pair->size = 2;
            pair->data = (viola$lang$string **)viola$mallocArray(2, sizeof(viola$lang$string *));
            pair->data[0] = cwdStr;
            pair->data[1] = pathStr;
            viola$lang$string *joined = NULL;
            viola$os$path$join(pair, &joined, NULL);
            free(pair->data);
            free(pair);
            free(wide);
            wide = toWide(joined);
            releaseLocalString(joined, NULL);
            releaseLocalString(pathStr, NULL);
            releaseLocalString(cwdStr, NULL);
        }
    }
    /* ④ 解析：先严格，失败退非strict */
    DWORD initialWinError = 0;
    DWORD resolveError = 0;
    wchar_t *finalPath = finalPathNameAlloc(wide, &resolveError);
    if (finalPath == NULL) {
        initialWinError = resolveError;
        finalPath = finalPathNameNonstrictAlloc(wide, &resolveError);
        if (finalPath == NULL) {
            /* allowed集合之外的失败（如junction指向文件时的267）：上报
               （CPython在这里抛OSError）。结果槽位仍写回"规范绝对路径"——
               与本接口失败路径的既有口径一致（异常路径上生成的代码不会用它）。 */
            req->errorNumber = errnoFromWindowsError(resolveError);
            *req->resultString = fromWide(wide);
            free(wide);
            req->done = 1;
            return;
        }
    }
    free(wide);
    /* ⑤ 去\\?\前缀（UNC形式去成\\） */
    if (!hadPrefix && wcsncmp(finalPath, L"\\\\?\\", 4) == 0) {
        wchar_t *stripped = NULL;
        if (wcsncmp(finalPath, L"\\\\?\\UNC\\", 8) == 0) {
            size_t restLength = wcslen(finalPath + 8);
            /* 分配走OOM助手：2个前导反斜杠+尾部+结尾NUL，无回退
               （见.ai_changes/0.1/207五.2） */
            stripped = (wchar_t *)viola$mallocArray(restLength + 3, sizeof(wchar_t));
            stripped[0] = L'\\';
            stripped[1] = L'\\';
            memcpy(stripped + 2, finalPath + 8, sizeof(wchar_t) * (restLength + 1));
        } else {
            stripped = dupWide(finalPath + 4);
        }
        DWORD verifyError = 0;
        wchar_t *verify = finalPathNameAlloc(stripped, &verifyError);
        viola$lang$bool strip = false;
        if (verify != NULL) {
            strip = wideEqualsFold(verify, finalPath);
            free(verify);
        } else if (verifyError == initialWinError) {
            /* 去掉前缀后解析不了、而最初那次也是同样的原因：CPython照去 */
            strip = true;
        }
        if (strip) {
            free(finalPath);
            finalPath = stripped;
        } else {
            free(stripped);
        }
    }
    *req->resultString = fromWide(finalPath);
    free(finalPath);
#else
    /* 复刻CPython 3.14的posixpath.realpath（非strict，见realPathResolve）。
       改前直接调系统realpath(3)：解析能力够，但**失败口径**与CPython不同——
       realpath(3)失败时把除ENOENT外的errno（ENOTDIR/ELOOP/ENAMETOOLONG/EACCES…）
       上报成异常，而CPython的非strict把循环里的OSError**全部吞掉**
       （posixpath.py：`except ignored_error: pass`，strict为假时ignored_error
       就是OSError），返回值恒为绝对路径。WSL实测（CPython 3.14.4）：改前
       realpath("file/sub")抛"Not a directory"、realpath(符号链接环)抛
       "Too many levels of symbolic links"，而CPython对这两者分别给
       ".../file/sub"与链接路径本身、一次也不抛（对照表见报告"平台口径"一节）。
       故本轮改为逐分量lstat的移植版：除getcwd失败外不再上报errno。 */
    char *utf8 = viola$lang$string$toCharString(req->path);
    int resolveError = 0;
    char *resolvedPath = realPathResolve(utf8, &resolveError);
    *req->resultString = viola$lang$string$fromCharString(resolvedPath);
    free(resolvedPath);
    free(utf8);
    req->errorNumber = resolveError;
#endif
    req->done = 1;
}

#ifdef _WIN32
/* 取文件身份（卷序列号+文件索引）。Python的os.path.samefile比较的就是这两个值；
   Windows的_wstat64把st_ino恒置0（st_dev只是盘序号），于是两个不同文件也被判为
   同一文件（见.ai_changes/0.1/205），故这里直接用文件句柄取身份。 */
static viola$lang$bool fileHandleIdentity(HANDLE h, viola$lang$uint64 *dev, viola$lang$uint64 *ino) {
    BY_HANDLE_FILE_INFORMATION info;
    if (h == INVALID_HANDLE_VALUE || !GetFileInformationByHandle(h, &info)) {
        return false;
    }
    *dev = (viola$lang$uint64)info.dwVolumeSerialNumber;
    *ino = ((viola$lang$uint64)info.nFileIndexHigh << 32) | (viola$lang$uint64)info.nFileIndexLow;
    return true;
}

static viola$lang$bool pathIdentity(const wchar_t *wide, viola$lang$uint64 *dev, viola$lang$uint64 *ino) {
    HANDLE h = CreateFileW(wide, FILE_READ_ATTRIBUTES,
                           FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                           NULL, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, NULL);
    viola$lang$bool ok = fileHandleIdentity(h, dev, ino);
    if (h != INVALID_HANDLE_VALUE) {
        CloseHandle(h);
    }
    return ok;
}

/* 路径是否存在（供samefile判定"身份不可得"的原因：设备等特殊文件 vs 路径不存在）。
   失败时把errno写入*errorNumber（见.ai_changes/0.1/210二.7）。 */
static viola$lang$bool pathExistsInternal(const viola$lang$string *path, int *errorNumber) {
    pathStatBuf st;
    return statPathWithError(path, &st, true, errorNumber);
}
#endif

static void handleSameFile(viola$lang$global_resource_manager$Request *base) {
    viola$os$path$PathRequest *req = (viola$os$path$PathRequest *)base;
#ifdef _WIN32
    wchar_t *wide1 = toWide(req->path);
    wchar_t *wide2 = toWide(req->path2);
    viola$lang$uint64 dev1 = 0, ino1 = 0, dev2 = 0, ino2 = 0;
    int error1 = 0;
    int error2 = 0;
    viola$lang$bool ok1 = pathIdentity(wide1, &dev1, &ino1);
    viola$lang$bool ok2 = pathIdentity(wide2, &dev2, &ino2);
    viola$lang$bool exist1 = ok1 || pathExistsInternal(req->path, &error1);
    viola$lang$bool exist2 = ok2 || pathExistsInternal(req->path2, &error2);
    /* errorX：路径不存在时为ENOENT（自213二.13起也上报，见下面的判定） */
    free(wide1);
    free(wide2);
    /* 见.ai_changes/0.1/205：Windows上字符设备（NUL、控制台）等取不到文件身份
       （GetFileInformationByHandle失败），而CPython的samefile是把fstat结果按
       st_dev/st_ino比较，此时两侧都是"0/0"即同一个未知身份——实测Python 3.14：
       samefile("NUL","NUL")==true，samefile("NUL", 磁盘文件)==false。
       故：两侧都取不到身份且都存在 -> true（未知==未知）；仅一侧取不到 -> false；
       路径不存在 -> 槽位写false并上报（见下面的失败上报；自213二.13起与CPython的
       FileNotFoundError同口径）。 */
    if (ok1 && ok2) {
        *req->resultBool = dev1 == dev2 && ino1 == ino2;
    } else if (!ok1 && !ok2) {
        *req->resultBool = exist1 && exist2;
    } else {
        *req->resultBool = false;
    }
    /* 失败上报（见.ai_changes/0.1/210二.7、213二.13）：两条路径里任一"取不到stat"
       的失败原因都上报（err为0=成功，不上报）。自213二.13起ENOENT（路径不存在）
       也上报——CPython的os.path.samefile对缺失路径抛FileNotFoundError
       （212轮曾按"正常否定"返回false）。原先两个errno都被丢弃，一律返回false。 */
    if (error1 != 0) {
        req->errorNumber = error1;
    } else if (error2 != 0) {
        req->errorNumber = error2;
    }
#else
    pathStatBuf st1;
    pathStatBuf st2;
    int error1 = 0;
    int error2 = 0;
    viola$lang$bool ok1 = statPathWithError(req->path, &st1, true, &error1);
    viola$lang$bool ok2 = ok1 && statPathWithError(req->path2, &st2, true, &error2);
    *req->resultBool = ok1 && ok2 && st1.st_dev == st2.st_dev && st1.st_ino == st2.st_ino;
    /* 与_WIN32分支同一口径（见上面那段注释）：自213二.13起ENOENT（路径不存在）
       也上报，故这里不能再经isReportableError过滤（它会滤掉ENOENT——212轮
       "目标不存在算正常否定"的遗留口径；WSL实测发现POSIX分支漏改，见报告
       "平台一致性"一节）。 */
    if (error1 != 0) {
        req->errorNumber = error1;
    } else if (error2 != 0) {
        req->errorNumber = error2;
    }
#endif
    req->done = 1;
}

static void handleSameOpenFile(viola$lang$global_resource_manager$Request *base) {
    viola$os$path$PathRequest *req = (viola$os$path$PathRequest *)base;
#ifdef _WIN32
    viola$lang$uint64 dev1 = 0, ino1 = 0, dev2 = 0, ino2 = 0;
    intptr_t h1 = _get_osfhandle(req->fd1);
    intptr_t h2 = _get_osfhandle(req->fd2);
    viola$lang$bool valid = h1 != -1 && h2 != -1;
    viola$lang$bool ok1 = valid && fileHandleIdentity((HANDLE)h1, &dev1, &ino1);
    viola$lang$bool ok2 = valid && fileHandleIdentity((HANDLE)h2, &dev2, &ino2);
    /* 见.ai_changes/0.1/205：CPython的sameopenfile是fstat(fd1)/fstat(fd2)按st_dev/st_ino
       比较；MSVCRT(Python 3.14实测)对字符设备（NUL、控制台）与管道恒给出
       st_dev=0/st_ino=0，于是"身份不可得"被当作同一个未知身份。实测Python：
       sameopenfile(0,0)、sameopenfile(0,1)、NUL的两个独立fd、NUL与CONIN$、
       管道的读写端全部为true，NUL与磁盘文件为false。故这里采用同样语义：
       两侧都取不到身份 -> true；仅一侧取不到 -> false；都取到 -> 比较卷序列号+文件索引。
       （不采用"退回比较fd1==fd2"的严格版本：它会在上述Python为true的三个用例上
       给出false，与预言不符。）fd本身无效（_get_osfhandle失败，Python会抛OSError）
       仍按false处理。 */
    if (!valid) {
        /* 描述符无效：这是真正的失败（CPython抛OSError(EBADF)），上报
           （见.ai_changes/0.1/210二.7）。原先返回false */
        req->errorNumber = EBADF;
        *req->resultBool = false;
    } else if (ok1 && ok2) {
        *req->resultBool = dev1 == dev2 && ino1 == ino2;
    } else {
        *req->resultBool = !ok1 && !ok2;
    }
#else
    pathStatBuf st1;
    pathStatBuf st2;
    int error1 = 0;
    int error2 = 0;
    viola$lang$bool ok1 = fstat(req->fd1, &st1) == 0;
    if (!ok1) {
        error1 = errno;
    }
    viola$lang$bool ok2 = ok1 && fstat(req->fd2, &st2) == 0;
    if (ok1 && !ok2) {
        error2 = errno;
    }
    *req->resultBool = ok1 && ok2 && st1.st_dev == st2.st_dev && st1.st_ino == st2.st_ino;
    if (error1 != 0) {
        req->errorNumber = error1;
    } else if (error2 != 0) {
        req->errorNumber = error2;
    }
#endif
    req->done = 1;
}

/* 注册路径请求处理器（由全局资源管理器初始化时调用） */
void viola$os$path$registerPathHandlers(void) {
    viola$lang$global_resource_manager$registerHandler(VIOLA_PATH_REQUEST_EXISTS, handleExists);
    viola$lang$global_resource_manager$registerHandler(VIOLA_PATH_REQUEST_GETATIME, handleGetAtime);
    viola$lang$global_resource_manager$registerHandler(VIOLA_PATH_REQUEST_GETCTIME, handleGetCtime);
    viola$lang$global_resource_manager$registerHandler(VIOLA_PATH_REQUEST_GETMTIME, handleGetMtime);
    viola$lang$global_resource_manager$registerHandler(VIOLA_PATH_REQUEST_GETSIZE, handleGetSize);
    viola$lang$global_resource_manager$registerHandler(VIOLA_PATH_REQUEST_ISDIR, handleIsDir);
    viola$lang$global_resource_manager$registerHandler(VIOLA_PATH_REQUEST_ISFILE, handleIsFile);
    viola$lang$global_resource_manager$registerHandler(VIOLA_PATH_REQUEST_ISJUNCTION, handleIsJunction);
    viola$lang$global_resource_manager$registerHandler(VIOLA_PATH_REQUEST_ISLINK, handleIsLink);
    viola$lang$global_resource_manager$registerHandler(VIOLA_PATH_REQUEST_ISMOUNT, handleIsMount);
    viola$lang$global_resource_manager$registerHandler(VIOLA_PATH_REQUEST_REALPATH, handleRealPath);
    viola$lang$global_resource_manager$registerHandler(VIOLA_PATH_REQUEST_SAMEFILE, handleSameFile);
    viola$lang$global_resource_manager$registerHandler(VIOLA_PATH_REQUEST_SAMEOPENFILE, handleSameOpenFile);
}

/* ================= Viola接口 ================= */

/* 路径分隔符全局变量（path.vla中的`string pathsep;`声明；
   引用计数为1使清理代码不会释放该静态对象）。
   第3项是$$vtable（偏移16的运行期类型信息，见.ai_changes/0.1/216），第5项是
   $dataStatic：本对象从不释放（计数恒为1），取值与析构无关；显式写出以免
   -Wextra的-Wmissing-field-initializers告警（见.ai_changes/0.1/205）。 */
static viola$lang$string s_pathSepString = {
    1, NULL, (viola$lang$ptr)&viola$lang$type$string$$tag,
#ifdef _WIN32
    1, (viola$lang$uint16 *)&(viola$lang$uint16[]){ ';' },
#else
    1, (viola$lang$uint16 *)&(viola$lang$uint16[]){ ':' },
#endif
    0
};
viola$lang$string *viola$os$path$pathsep = &s_pathSepString;

/* 单路径查询入口的失败处理（见.ai_changes/0.1/210一.7、二.7；口径见213二.13）：
   由公开入口在submitOrRun返回之后调用。含内嵌NUL的路径的判定优先于errno判定
   ——系统调用只会看到NUL之前的部分，作用在与调用方给出的**不同的**路径上，
   属于非法路径（见raiseInvalidPathError）。
   strict为true时任何非0的errno都上报（取值族的getsize/getatime/getmtime/
   getctime走这条：目标不存在在CPython里同样是FileNotFoundError）；
   strict为false时ENOENT仍是正常答案，只有realpath走这条（CPython的
   realpath(strict=False)对缺失路径返回规范化路径、不抛异常，是取值族的既有
   明确口径，213轮保留）。
   此时请求已经执行、结果槽位已按"正常否定"口径写好（false/0/空串），
   故异常路径上调用方拿到的槽位值与改前一致。 */
static void reportPathFailure(viola$threads$Listener *listener, const char *functionName,
                              const char *verb, const viola$lang$string *path,
                              viola$lang$bool hasNul, int errorNumber,
                              viola$lang$bool strict) {
    if (hasNul) {
        raiseInvalidPathError(listener, functionName, verb, path);
    } else if (strict ? errorNumber != 0 : isReportableError(errorNumber)) {
        raisePathError(listener, functionName, verb, path, errorNumber);
    }
}

/* 双路径查询（samefile）入口的失败处理：任一路径含内嵌NUL即上报该路径；
   否则任何非0的errno都上报（自213二.13起ENOENT也算——CPython的
   os.path.samefile对缺失路径抛FileNotFoundError，212轮曾按"正常否定"返回false）。 */
static void reportTwoPathFailure(viola$threads$Listener *listener, const char *functionName,
                                 const char *verb, const viola$lang$string *path,
                                 const viola$lang$string *path2, int errorNumber) {
    if (pathHasNul(path)) {
        raiseInvalidPathError(listener, functionName, verb, path);
    } else if (pathHasNul(path2)) {
        raiseInvalidPathError(listener, functionName, verb, path2);
    } else if (errorNumber != 0) {
        raiseTwoPathError(listener, functionName, verb, path, path2, errorNumber);
    }
}

/* 描述符对查询（sameopenfile）入口的失败处理：没有路径，只报errno。 */
static void reportFdFailure(viola$threads$Listener *listener, const char *functionName,
                            const char *verb, viola$lang$int32 fd, viola$lang$int32 fd2,
                            int errorNumber) {
    if (isReportableError(errorNumber)) {
        raiseTwoFdError(listener, functionName, verb, fd, fd2, errorNumber);
    }
}

void viola$os$path$exists(viola$lang$string *path, viola$lang$bool *result,
                          viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 谓词族口径（见.ai_changes/0.1/212二.10，同CPython的os.path.exists）：吞掉一切
       失败（OSError与内嵌NUL的ValueError）返回false，不抛异常。含内嵌NUL的路径
       必须在提交请求**之前**就返回false——转成宽字符串时NUL之后的部分会被丢掉，
       实测旧口径下exists("真实文件\0尾巴")为true（命中的是截断后的真实文件）。 */
    if (pathHasNul(path)) {
        *result = false;
        return;
    }
    /* 分配走OOM助手并一次清零（请求字段随后逐个填好），无回退
       （见.ai_changes/0.1/207五.2） */
    viola$os$path$PathRequest *req =
        (viola$os$path$PathRequest *)viola$calloc(1, sizeof(viola$os$path$PathRequest));
    req->base.type = VIOLA_PATH_REQUEST_EXISTS;
    req->path = path;
    req->resultBool = result;
    submitOrRun(req, listener);
    free(req);
}

void viola$os$path$getatime(viola$lang$string *path, viola$lang$uint64 *result,
                            viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 分配走OOM助手并一次清零（请求字段随后逐个填好），无回退
       （见.ai_changes/0.1/207五.2） */
    viola$os$path$PathRequest *req =
        (viola$os$path$PathRequest *)viola$calloc(1, sizeof(viola$os$path$PathRequest));
    req->base.type = VIOLA_PATH_REQUEST_GETATIME;
    req->path = path;
    req->resultU64 = result;
    viola$lang$bool hasNul = pathHasNul(path);
    submitOrRun(req, listener);
    reportPathFailure(listener, "getatime", "cannot stat", path, hasNul, req->errorNumber, true);
    free(req);
}

void viola$os$path$getctime(viola$lang$string *path, viola$lang$uint64 *result,
                            viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 分配走OOM助手并一次清零（请求字段随后逐个填好），无回退
       （见.ai_changes/0.1/207五.2） */
    viola$os$path$PathRequest *req =
        (viola$os$path$PathRequest *)viola$calloc(1, sizeof(viola$os$path$PathRequest));
    req->base.type = VIOLA_PATH_REQUEST_GETCTIME;
    req->path = path;
    req->resultU64 = result;
    viola$lang$bool hasNul = pathHasNul(path);
    submitOrRun(req, listener);
    reportPathFailure(listener, "getctime", "cannot stat", path, hasNul, req->errorNumber, true);
    free(req);
}

void viola$os$path$getmtime(viola$lang$string *path, viola$lang$uint64 *result,
                            viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 分配走OOM助手并一次清零（请求字段随后逐个填好），无回退
       （见.ai_changes/0.1/207五.2） */
    viola$os$path$PathRequest *req =
        (viola$os$path$PathRequest *)viola$calloc(1, sizeof(viola$os$path$PathRequest));
    req->base.type = VIOLA_PATH_REQUEST_GETMTIME;
    req->path = path;
    req->resultU64 = result;
    viola$lang$bool hasNul = pathHasNul(path);
    submitOrRun(req, listener);
    reportPathFailure(listener, "getmtime", "cannot stat", path, hasNul, req->errorNumber, true);
    free(req);
}

void viola$os$path$getsize(viola$lang$string *path, viola$lang$uint64 *result,
                           viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 分配走OOM助手并一次清零（请求字段随后逐个填好），无回退
       （见.ai_changes/0.1/207五.2） */
    viola$os$path$PathRequest *req =
        (viola$os$path$PathRequest *)viola$calloc(1, sizeof(viola$os$path$PathRequest));
    req->base.type = VIOLA_PATH_REQUEST_GETSIZE;
    req->path = path;
    req->resultU64 = result;
    viola$lang$bool hasNul = pathHasNul(path);
    submitOrRun(req, listener);
    reportPathFailure(listener, "getsize", "cannot stat", path, hasNul, req->errorNumber, true);
    free(req);
}

void viola$os$path$isdir(viola$lang$string *path, viola$lang$bool *result,
                         viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 谓词族口径（见.ai_changes/0.1/212二.10，同CPython的os.path.isdir）：吞掉一切
       失败返回false，含内嵌NUL的路径在提交请求前就返回false（理由见exists）。 */
    if (pathHasNul(path)) {
        *result = false;
        return;
    }
    /* 分配走OOM助手并一次清零（请求字段随后逐个填好），无回退
       （见.ai_changes/0.1/207五.2） */
    viola$os$path$PathRequest *req =
        (viola$os$path$PathRequest *)viola$calloc(1, sizeof(viola$os$path$PathRequest));
    req->base.type = VIOLA_PATH_REQUEST_ISDIR;
    req->path = path;
    req->resultBool = result;
    submitOrRun(req, listener);
    /* 不再reportPathFailure：处理器写下的errorNumber（EACCES/非法字符等）按
       "正常否定"处理，槽位已是false（见.ai_changes/0.1/212二.10）。 */
    free(req);
}

void viola$os$path$isfile(viola$lang$string *path, viola$lang$bool *result,
                          viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 谓词族口径（见.ai_changes/0.1/212二.10，同CPython的os.path.isfile）：吞掉一切
       失败返回false，含内嵌NUL的路径在提交请求前就返回false（理由见exists）。 */
    if (pathHasNul(path)) {
        *result = false;
        return;
    }
    /* 分配走OOM助手并一次清零（请求字段随后逐个填好），无回退
       （见.ai_changes/0.1/207五.2） */
    viola$os$path$PathRequest *req =
        (viola$os$path$PathRequest *)viola$calloc(1, sizeof(viola$os$path$PathRequest));
    req->base.type = VIOLA_PATH_REQUEST_ISFILE;
    req->path = path;
    req->resultBool = result;
    submitOrRun(req, listener);
    /* 不再reportPathFailure（见isdir的说明）。 */
    free(req);
}

void viola$os$path$isjunction(viola$lang$string *path, viola$lang$bool *result,
                              viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 谓词族口径（见.ai_changes/0.1/212二.10，同CPython的os.path.isjunction）：
       吞掉一切失败返回false。含内嵌NUL的路径在提交请求前就返回false：CPython的
       ntpath.isjunction把OSError与ValueError都吞掉（含NUL的路径由os.lstat抛
       ValueError后被吞），POSIX根本不看路径——两个平台都给false、都不抛异常。
       原先（216轮起）按"处理器不读路径"不做入口检查，但Windows处理器实际用
       toWide+CreateFileW读路径，NUL之后被截断、可能命中另一个真实junction而
       给出true（见.ai_changes/0.1/253五·P2，探针agExpl253C/s12_pathfs）。 */
    if (pathHasNul(path)) {
        *result = false;
        return;
    }
    /* 分配走OOM助手并一次清零（请求字段随后逐个填好），无回退
       （见.ai_changes/0.1/207五.2） */
    viola$os$path$PathRequest *req =
        (viola$os$path$PathRequest *)viola$calloc(1, sizeof(viola$os$path$PathRequest));
    req->base.type = VIOLA_PATH_REQUEST_ISJUNCTION;
    req->path = path;
    req->resultBool = result;
    submitOrRun(req, listener);
    /* 不再reportPathFailure（见isdir的说明；处理器恒不置errorNumber）。 */
    free(req);
}

void viola$os$path$islink(viola$lang$string *path, viola$lang$bool *result,
                          viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 谓词族口径（见.ai_changes/0.1/212二.10，同CPython的os.path.islink）：吞掉一切
       失败返回false，含内嵌NUL的路径在提交请求前就返回false（理由见exists）。 */
    if (pathHasNul(path)) {
        *result = false;
        return;
    }
    /* 分配走OOM助手并一次清零（请求字段随后逐个填好），无回退
       （见.ai_changes/0.1/207五.2） */
    viola$os$path$PathRequest *req =
        (viola$os$path$PathRequest *)viola$calloc(1, sizeof(viola$os$path$PathRequest));
    req->base.type = VIOLA_PATH_REQUEST_ISLINK;
    req->path = path;
    req->resultBool = result;
    submitOrRun(req, listener);
    /* 不再reportPathFailure（见isdir的说明）。 */
    free(req);
}

void viola$os$path$ismount(viola$lang$string *path, viola$lang$bool *result,
                           viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 谓词族口径（见.ai_changes/0.1/212二.10）：吞掉一切失败返回false。含内嵌NUL的
       路径按**平台**分口径（见.ai_changes/0.1/225二.5的答复"按平台拆分：POSIX侧给
       false，Windows侧维持抛异常"）：
         · POSIX：给false、不抛。posixpath.ismount把os.lstat的OSError**与
           ValueError**一并吞掉，含内嵌NUL的路径同样返回false（实测3.14.4），
           故自225二.5起与posixpath对齐——原先POSIX侧也抛（自213二.10起），是
           有意保留的"残留差异"，现按答复消除。POSIX侧因此仍在入口直接返回，
           不提交请求（系统调用只会看到NUL之前的部分）；
         · Windows：**不再在入口一律抛**（见.ai_changes/0.1/226二.12）：CPython的
           os.path.ismount把NUL带过abspath/splitroot两步纯字符串运算，"驱动器根/
           UNC根"形状在那里就返回True（实测3.14.7：ismount("//server/\0share")=True、
           ismount("\\\\.\\C:\0")=True），只有真走到nt._getvolumepathname的路径才抛
           ValueError。故改由处理器按ntpath的算法判定，只有走到最后一步查卷名的
           路径才把nulBlocked带回（此时抛可捕获异常、result槽位写false）；改前
           这两个形状被一律抛异常、是"假阳性"，现与CPython一致（见225.txt二.12）。 */
#ifndef _WIN32
    if (pathHasNul(path)) {
        *result = false;
        return;
    }
#endif
    /* 分配走OOM助手并一次清零（请求字段随后逐个填好），无回退
       （见.ai_changes/0.1/207五.2） */
    viola$os$path$PathRequest *req =
        (viola$os$path$PathRequest *)viola$calloc(1, sizeof(viola$os$path$PathRequest));
    req->base.type = VIOLA_PATH_REQUEST_ISMOUNT;
    req->path = path;
    req->resultBool = result;
    submitOrRun(req, listener);
#ifdef _WIN32
    /* 两个例外（都在Windows上）：
       ①（见.ai_changes/0.1/224二.8）GetVolumePathNameW失败（驱动器不存在/未就绪，
         实测ismount("A:/b")与ismount("A:b")）时CPython的os.path.ismount抛
         FileNotFoundError，这里同样上报（改前按谓词族口径吞掉返回false，是**假
         否定**）。
       ②（见.ai_changes/0.1/226二.12）含内嵌NUL、且算法走到"要查卷名"一步
         （req->nulBlocked）时与CPython的ValueError同一触发点，按非法路径上报
         （错误码通道留给①；result槽位此时已写false，与改前一致）。
       strict=true——这一步的任何失败CPython都上报（含"目标不存在"）。
       POSIX侧**不**上报：posixpath.ismount把os.lstat的OSError/ValueError全部
       吞掉、从不抛异常（实测3.14.4：不存在的路径与含NUL的路径都给false），
       故本段只在Windows编译。 */
    reportPathFailure(listener, "ismount", "cannot check", path, req->nulBlocked,
                      req->errorNumber, true);
#endif
    free(req);
}

void viola$os$path$realpath(viola$lang$string *path, viola$lang$string **result,
                            viola$threads$Listener *listener) {
    path = VIOLA_STRING_NONNULL(path);
    /* 分配走OOM助手并一次清零（请求字段随后逐个填好），无回退
       （见.ai_changes/0.1/207五.2） */
    viola$os$path$PathRequest *req =
        (viola$os$path$PathRequest *)viola$calloc(1, sizeof(viola$os$path$PathRequest));
    req->base.type = VIOLA_PATH_REQUEST_REALPATH;
    req->path = path;
    req->resultString = result;
    viola$lang$bool hasNul = pathHasNul(path);
    submitOrRun(req, listener);
    reportPathFailure(listener, "realpath", "cannot resolve", path, hasNul, req->errorNumber, false);
    free(req);
}

/* relpath的分量区间：指向所属路径字符串的data，[begin, end)之间不含分隔符
   （分隔符只作切分用，不计入分量——与CPython的[s for s in s.split(sep) if s]
   同一口径）。 */
typedef struct {
    viola$lang$uint64 begin;
    viola$lang$uint64 end;
} viola$os$path$ComponentRange;

/* 把s从from起的尾部按平台分隔符切成非空分量，返回分量数（*out为堆数组，
   调用方free；无分量时*out为NULL）。 */
static viola$lang$uint64 collectComponents(const viola$lang$string *s,
                                           viola$lang$uint64 from,
                                           viola$os$path$ComponentRange **out) {
    viola$lang$uint64 count = 0;
    viola$lang$uint64 capacity = 0;
    viola$lang$uint64 index = from;
    *out = NULL;
    while (index < s->length) {
        viola$lang$uint64 begin;
        while (index < s->length && isSep(s->data[index])) {
            index++;
        }
        if (index >= s->length) {
            break;
        }
        begin = index;
        while (index < s->length && !isSep(s->data[index])) {
            index++;
        }
        if (count >= capacity) {
            capacity = capacity == 0 ? 8 : capacity * 2;
            /* 扩容无回退（随后即写入本项），见.ai_changes/0.1/207五.2 */
            *out = (viola$os$path$ComponentRange *)viola$realloc(
                *out, sizeof(viola$os$path$ComponentRange) * (size_t)capacity);
        }
        (*out)[count].begin = begin;
        (*out)[count].end = index;
        count++;
    }
    return count;
}

/* 两个分量是否相同。Windows上大小写无关（ntpath.relpath对每个分量用
   normcase后比较），POSIX上区分大小写。 */
static viola$lang$bool componentsEqual(const viola$lang$string *a,
                                       const viola$os$path$ComponentRange *ca,
                                       const viola$lang$string *b,
                                       const viola$os$path$ComponentRange *cb) {
    viola$lang$uint64 length = ca->end - ca->begin;
    viola$lang$uint64 i;
    if (length != cb->end - cb->begin) {
        return false;
    }
    for (i = 0; i < length; i++) {
#ifdef _WIN32
        if (upperUnit(a->data[ca->begin + i]) != upperUnit(b->data[cb->begin + i])) {
            return false;
        }
#else
        if (a->data[ca->begin + i] != b->data[cb->begin + i]) {
            return false;
        }
#endif
    }
    return true;
}

void viola$os$path$relpath(viola$lang$string *path, viola$lang$string *start,
                           viola$lang$string **result,
                           viola$threads$Listener *listener) {
    viola$lang$string *startAbs = NULL;
    viola$lang$string *pathAbs = NULL;
    viola$lang$string *startDrive = NULL;
    viola$lang$string *pathDrive = NULL;
    viola$os$path$ComponentRange *startComponents = NULL;
    viola$os$path$ComponentRange *pathComponents = NULL;
    viola$lang$uint64 startCount = 0;
    viola$lang$uint64 pathCount = 0;
    viola$lang$uint64 common = 0;
    viola$lang$uint64 relCount = 0;
    viola$lang$uint64 totalUnits = 0;
    viola$lang$uint64 position = 0;
    viola$lang$uint64 k;
    viola$lang$uint16 *buffer = NULL;

    path = VIOLA_STRING_NONNULL(path);
    start = VIOLA_STRING_NONNULL(start);
    /* 取值族的入口级NUL检查（同abspath；CPython的relpath不查，属本库既定口径） */
    if (pathHasNul(path)) {
        raiseInvalidPathError(listener, "relpath", "cannot compute relative path", path);
        *result = newStringFromUnits(NULL, 0);
        return;
    }
    if (pathHasNul(start)) {
        raiseInvalidPathError(listener, "relpath", "cannot compute relative path", start);
        *result = newStringFromUnits(NULL, 0);
        return;
    }
    if (path->length == 0) {
        /* CPython在ntpath/posixpath.relpath的第一句就是这道检查：
           raise ValueError("no path specified")（start为空串则先abspath成当前
           目录，不算错误）。 */
        char message[256];
        snprintf(message, sizeof(message), "relpath failed: no path specified");
        raiseOsError(listener, VIOLA$EXC_VALUE_ERROR, message);
        *result = newStringFromUnits(NULL, 0);
        return;
    }
    /* 与CPython同序：两端都先abspath（abspath内部先normpath再绝对化），
       之后的切分与比较都作用于规范化后的结果。 */
    viola$os$path$abspath(start, &startAbs, listener);
    viola$os$path$abspath(path, &pathAbs, listener);
    if (startAbs == NULL || pathAbs == NULL) {
        /* abspath只在NUL（上面已拦）与内存不足时失败；保守起见把槽位写成空串 */
        *result = newStringFromUnits(NULL, 0);
        releaseLocalString(startAbs, listener);
        releaseLocalString(pathAbs, listener);
        return;
    }
    {
        /* 驱动器/UNC前缀的比较与ntpath.relpath一致：不同"挂载"直接上报
           ValueError（文本同CPython的"path is on mount %r, start on mount
           %r"）。POSIX上splitRoot恒给空驱动器，这一条不会命中。 */
        viola$os$path$SplitRoot startRoot = splitRoot(startAbs);
        viola$os$path$SplitRoot pathRoot = splitRoot(pathAbs);
        startDrive = partOf(startAbs, 0, startRoot.driveLen);
        pathDrive = partOf(pathAbs, 0, pathRoot.driveLen);
#ifdef _WIN32
        if (!stringsEqualIgnoreCase(startDrive, pathDrive)) {
            char message[512];
            char pathDriveText[VIOLA_PATH_MESSAGE_PATH_MAX + 4];
            char startDriveText[VIOLA_PATH_MESSAGE_PATH_MAX + 4];
            pathTextForMessage(pathDrive, pathDriveText, sizeof(pathDriveText));
            pathTextForMessage(startDrive, startDriveText, sizeof(startDriveText));
            snprintf(message, sizeof(message),
                     "relpath failed: path is on mount '%s', start on mount '%s'",
                     pathDriveText, startDriveText);
            raiseOsError(listener, VIOLA$EXC_VALUE_ERROR, message);
            *result = newStringFromUnits(NULL, 0);
            releaseLocalString(startDrive, listener);
            releaseLocalString(pathDrive, listener);
            releaseLocalString(startAbs, listener);
            releaseLocalString(pathAbs, listener);
            return;
        }
#else
        /* POSIX上驱动器前缀恒为空串，无需比较（同posixpath.relpath） */
        (void)startDrive;
        (void)pathDrive;
#endif
        /* 分量从驱动器+根之后开始切（根分隔符被collectComponents跳过；与
           CPython对rest.split(sep)再滤空的结果相同）。 */
        startCount = collectComponents(startAbs, startRoot.driveLen + startRoot.rootLen,
                                       &startComponents);
        pathCount = collectComponents(pathAbs, pathRoot.driveLen + pathRoot.rootLen,
                                      &pathComponents);
    }
    /* 公共前缀长度（ntpath对每段用normcase比较；componentsEqual按平台处理） */
    while (common < startCount && common < pathCount &&
           componentsEqual(startAbs, &startComponents[common], pathAbs,
                           &pathComponents[common])) {
        common++;
    }
    relCount = (startCount - common) + (pathCount - common);
    if (relCount == 0) {
        /* 两端规范化后相同：CPython返回curdir（"."） */
        *result = newStringFromUnits((const viola$lang$uint16[]){ '.' }, 1);
    } else {
        /* 总单元数：start剩余每段记2个单元（".."），path剩余段记自身长度，
           段与段之间各一个分隔符。 */
        totalUnits = (startCount - common) * 2 + (relCount - 1);
        for (k = common; k < pathCount; k++) {
            totalUnits += pathComponents[k].end - pathComponents[k].begin;
        }
        buffer = (viola$lang$uint16 *)viola$mallocArray(totalUnits,
                                                        sizeof(viola$lang$uint16));
        for (k = 0; k < startCount - common; k++) {
            if (position > 0) {
                buffer[position++] = pathSepChar();
            }
            buffer[position++] = (viola$lang$uint16)'.';
            buffer[position++] = (viola$lang$uint16)'.';
        }
        for (k = common; k < pathCount; k++) {
            viola$lang$uint64 i;
            if (position > 0) {
                buffer[position++] = pathSepChar();
            }
            for (i = pathComponents[k].begin; i < pathComponents[k].end; i++) {
                buffer[position++] = pathAbs->data[i];
            }
        }
        *result = newStringFromUnits(buffer, position);
        free(buffer);
    }
    free(startComponents);
    free(pathComponents);
    releaseLocalString(startDrive, listener);
    releaseLocalString(pathDrive, listener);
    releaseLocalString(startAbs, listener);
    releaseLocalString(pathAbs, listener);
}

void viola$os$path$samefile(viola$lang$string *path1, viola$lang$string *path2,
                            viola$lang$bool *result, viola$threads$Listener *listener) {
    path1 = VIOLA_STRING_NONNULL(path1);
    path2 = VIOLA_STRING_NONNULL(path2);
    /* 分配走OOM助手并一次清零（请求字段随后逐个填好），无回退
       （见.ai_changes/0.1/207五.2） */
    viola$os$path$PathRequest *req =
        (viola$os$path$PathRequest *)viola$calloc(1, sizeof(viola$os$path$PathRequest));
    req->base.type = VIOLA_PATH_REQUEST_SAMEFILE;
    req->path = path1;
    req->path2 = path2;
    req->resultBool = result;
    submitOrRun(req, listener);
    reportTwoPathFailure(listener, "samefile", "cannot compare", path1, path2, req->errorNumber);
    free(req);
}

void viola$os$path$sameopenfile(viola$lang$int32 fd1, viola$lang$int32 fd2,
                                viola$lang$bool *result, viola$threads$Listener *listener) {
    /* 分配走OOM助手并一次清零（请求字段随后逐个填好），无回退
       （见.ai_changes/0.1/207五.2） */
    viola$os$path$PathRequest *req =
        (viola$os$path$PathRequest *)viola$calloc(1, sizeof(viola$os$path$PathRequest));
    req->base.type = VIOLA_PATH_REQUEST_SAMEOPENFILE;
    req->fd1 = fd1;
    req->fd2 = fd2;
    req->resultBool = result;
    submitOrRun(req, listener);
    reportFdFailure(listener, "sameopenfile", "cannot compare", fd1, fd2, req->errorNumber);
    free(req);
}
