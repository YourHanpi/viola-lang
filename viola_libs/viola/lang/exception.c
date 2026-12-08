/* -*- coding: utf-8 -*-
 * Viola异常运行库实现。
 * 命名空间：viola.lang.exception（C标识符前缀 viola$lang$exception$）。
 */
#include "string.h"

/* ENOENT/EISDIR/ENOTDIR等（viola$lang$exception$kindForErrno按errno选异常类）。
   MSVC的errno.h同样定义了ENOTDIR与EISDIR（POSIX扩展名，VS2010起提供）。 */
#include <errno.h>

/* 异常基类的析构函数（前置声明：下面的TypeInfo需要取其地址） */
void viola$lang$exception$Exception$__del__$_0(viola$lang$exception$Exception *_this,
                                               viola$threads$Listener *listener);

/* 释放一个局部持有的字符串（定义见下）：what()在拼接多个异常消息时使用 */
static void releaseString(viola$lang$string *str);

/* 析构的转发（异常类共用，定义见文件末尾的exceptionDelete）：ownVtable为本类的
   虚表，对象的实际类型不是本类时转交给实际类型的析构入口。此处前向声明，供
   各异常子类的虚表（取其析构函数的地址）与析构函数引用。 */
static void exceptionDelete(viola$lang$exception$Exception *_this,
                            viola$threads$Listener *listener,
                            viola$dynamic$ClassTypeInfo *ownVtable);

/* 构造一个异常对象（各异常类共用，Exception$__new__$_0与各子类构造函数都经由它）：
   分配、置引用计数1、写入虚表与"无位置"、成员message计一次数。 */
static void newExceptionObject(viola$dynamic$ClassTypeInfo *vtable,
                               viola$lang$string *message,
                               viola$lang$exception$Exception **this) {
    viola$lang$exception$Exception *exc =
        (viola$lang$exception$Exception *)viola$malloc(sizeof(viola$lang$exception$Exception));
    exc->$refCount = 1;
    exc->$parent = NULL;
    exc->$$vtable = (viola$lang$ptr)vtable;
    exc->$suppressed = NULL;
    exc->$suppressedNext = NULL;
    /* 位置字段（见.ai_changes/0.1/216二.6）：本构造路径由运行库的上报点使用，
       位置由调用方（编译器调用点/nullReceiverError）随后写入；此处先立"无位置"
       （line为0即what()不追加位置行） */
    exc->$file = NULL;
    exc->$line = 0;
    /* 成员持有message：计一次数（调用方随后释放自己的实参槽位）。
       与析构中的递减成对（见.ai_changes/0.1/190）。 */
    exc->message = message;
    if (exc->message != NULL) {
        viola$lang$refcount_inc(&exc->message->$refCount);
    }
    *this = exc;
}

/* 异常基类的TypeInfo（子类的$parent链指向此处）。
   $del为虚析构入口（见.ai_changes/0.1/170(a)）；$name为类名（见.ai_changes/0.1/175(b)）；
   异常类不实现接口，故$interfaces为NULL（见.ai_changes/0.1/170(c)）。
   字段顺序见runtime.h的viola$dynamic$ClassTypeInfo
   （$parent、$name、$kind、vfunc、$del、$interfaces、$flags、$clone，见开发疑问
   记录199二.3与253二.8）。$clone置NULL：异常子类不增加字段，对象更新式按
   静态类型复制是完整的（见runtime.h的viola$lang$cloneObject）。
   $flags置VIOLA_CLASS_FLAG_UNSAFE_MANAGED：异常族是**编译器内置的wrapper类**
   （`wrapper class`声明绑定到它们，见.ai_changes/0.1/244五·28），其实例与源码里
   声明的wrapper类实例同口径参与async串行化——异步调用的接收者静态类型是
   接口、动态落到异常子类时按它就地执行（见viola$lang$isUnsafeManagedObject
   与.ai_changes/0.1/245二.9）。下面的子类虚表同样置位 */
viola$dynamic$ClassTypeInfo viola$lang$exception$Exception$$vtable = {
    NULL, "exception.Exception", VIOLA_TYPE_KIND_CLASS, NULL,
    (void *)&viola$lang$exception$Exception$__del__$_0, NULL, VIOLA_CLASS_FLAG_UNSAFE_MANAGED, NULL};

/* 构造异常：__new__(string message) -> Exception */
void viola$lang$exception$Exception$__new__$_0(viola$lang$string *message,
                                               viola$lang$exception$Exception **this,
                                               viola$threads$Listener *listener) {
    (void)listener;
    newExceptionObject(&viola$lang$exception$Exception$$vtable, message, this);
}

/* ================= 异常子类的虚表、构造函数与析构函数（见.ai_changes/0.1/227二.1） =================
   每个子类三件东西：虚表（$parent指向Exception，故catch (Exception e)照旧捕获
   子类实例、convertibleTo沿$parent链判断）、以message为唯一实参的构造函数
   （与Exception$__new__$_0同一形状）、析构函数（转发逻辑与Exception相同）。
   与Exception同一写法：结构体在runtime.h（VIOLA_EXCEPTION_SUBCLASS_STRUCT）、
   实现在本文件；.vla里是wrapper类声明。子类之间没有额外字段，故构造只是
   换一个虚表，析构只是换一个"本类虚表"的实参。

   虚表（$name为源码里的限定名，与编译器为普通类生成的虚表同一取值口径：
   RuntimeException的$name即"viola.lang.exception.RuntimeException"） */
viola$dynamic$ClassTypeInfo viola$lang$exception$ValueError$$vtable = {
    (viola$dynamic$TypeInfo *)&viola$lang$exception$Exception$$vtable,
    "viola.lang.exception.ValueError", VIOLA_TYPE_KIND_CLASS, NULL,
    (void *)&viola$lang$exception$ValueError$__del__$_0, NULL, VIOLA_CLASS_FLAG_UNSAFE_MANAGED, NULL};
viola$dynamic$ClassTypeInfo viola$lang$exception$OSError$$vtable = {
    (viola$dynamic$TypeInfo *)&viola$lang$exception$Exception$$vtable,
    "viola.lang.exception.OSError", VIOLA_TYPE_KIND_CLASS, NULL,
    (void *)&viola$lang$exception$OSError$__del__$_0, NULL, VIOLA_CLASS_FLAG_UNSAFE_MANAGED, NULL};
viola$dynamic$ClassTypeInfo viola$lang$exception$FileNotFoundError$$vtable = {
    (viola$dynamic$TypeInfo *)&viola$lang$exception$OSError$$vtable,
    "viola.lang.exception.FileNotFoundError", VIOLA_TYPE_KIND_CLASS, NULL,
    (void *)&viola$lang$exception$FileNotFoundError$__del__$_0, NULL, VIOLA_CLASS_FLAG_UNSAFE_MANAGED, NULL};
viola$dynamic$ClassTypeInfo viola$lang$exception$FileExistsError$$vtable = {
    (viola$dynamic$TypeInfo *)&viola$lang$exception$OSError$$vtable,
    "viola.lang.exception.FileExistsError", VIOLA_TYPE_KIND_CLASS, NULL,
    (void *)&viola$lang$exception$FileExistsError$__del__$_0, NULL, VIOLA_CLASS_FLAG_UNSAFE_MANAGED, NULL};
viola$dynamic$ClassTypeInfo viola$lang$exception$PermissionError$$vtable = {
    (viola$dynamic$TypeInfo *)&viola$lang$exception$OSError$$vtable,
    "viola.lang.exception.PermissionError", VIOLA_TYPE_KIND_CLASS, NULL,
    (void *)&viola$lang$exception$PermissionError$__del__$_0, NULL, VIOLA_CLASS_FLAG_UNSAFE_MANAGED, NULL};
viola$dynamic$ClassTypeInfo viola$lang$exception$IsADirectoryError$$vtable = {
    (viola$dynamic$TypeInfo *)&viola$lang$exception$OSError$$vtable,
    "viola.lang.exception.IsADirectoryError", VIOLA_TYPE_KIND_CLASS, NULL,
    (void *)&viola$lang$exception$IsADirectoryError$__del__$_0, NULL, VIOLA_CLASS_FLAG_UNSAFE_MANAGED, NULL};
viola$dynamic$ClassTypeInfo viola$lang$exception$NotADirectoryError$$vtable = {
    (viola$dynamic$TypeInfo *)&viola$lang$exception$OSError$$vtable,
    "viola.lang.exception.NotADirectoryError", VIOLA_TYPE_KIND_CLASS, NULL,
    (void *)&viola$lang$exception$NotADirectoryError$__del__$_0, NULL, VIOLA_CLASS_FLAG_UNSAFE_MANAGED, NULL};
viola$dynamic$ClassTypeInfo viola$lang$exception$UnsupportedOperation$$vtable = {
    (viola$dynamic$TypeInfo *)&viola$lang$exception$OSError$$vtable,
    "viola.lang.exception.UnsupportedOperation", VIOLA_TYPE_KIND_CLASS, NULL,
    (void *)&viola$lang$exception$UnsupportedOperation$__del__$_0, NULL, VIOLA_CLASS_FLAG_UNSAFE_MANAGED, NULL};
/* LookupError与TypeError（见.ai_changes/0.1/228二.1的答复）：$parent分别指向
   Exception；IndexError挂在LookupError之下（CPython的继承链是
   IndexError -> LookupError -> Exception，catch (LookupError e)因而也接得住
   下标越界，见exception.vla） */
viola$dynamic$ClassTypeInfo viola$lang$exception$LookupError$$vtable = {
    (viola$dynamic$TypeInfo *)&viola$lang$exception$Exception$$vtable,
    "viola.lang.exception.LookupError", VIOLA_TYPE_KIND_CLASS, NULL,
    (void *)&viola$lang$exception$LookupError$__del__$_0, NULL, VIOLA_CLASS_FLAG_UNSAFE_MANAGED, NULL};
viola$dynamic$ClassTypeInfo viola$lang$exception$IndexError$$vtable = {
    (viola$dynamic$TypeInfo *)&viola$lang$exception$LookupError$$vtable,
    "viola.lang.exception.IndexError", VIOLA_TYPE_KIND_CLASS, NULL,
    (void *)&viola$lang$exception$IndexError$__del__$_0, NULL, VIOLA_CLASS_FLAG_UNSAFE_MANAGED, NULL};
viola$dynamic$ClassTypeInfo viola$lang$exception$TypeError$$vtable = {
    (viola$dynamic$TypeInfo *)&viola$lang$exception$Exception$$vtable,
    "viola.lang.exception.TypeError", VIOLA_TYPE_KIND_CLASS, NULL,
    (void *)&viola$lang$exception$TypeError$__del__$_0, NULL, VIOLA_CLASS_FLAG_UNSAFE_MANAGED, NULL};
/* UnicodeError族（见.ai_changes/0.1/269二.9的答复"考虑引入UnicodeError"）：继承链对齐
   CPython 3.14——UnicodeError的$parent是ValueError（故catch (ValueError e)接得住
   本族全部三个类），UnicodeEncodeError/UnicodeDecodeError的$parent是UnicodeError
   （故catch (UnicodeError e)接得住两个子类）。三个类同样不增加字段，构造只是
   换一个虚表，析构只是换一个"本类虚表"的实参（与本文件其余子类同一写法）。 */
viola$dynamic$ClassTypeInfo viola$lang$exception$UnicodeError$$vtable = {
    (viola$dynamic$TypeInfo *)&viola$lang$exception$ValueError$$vtable,
    "viola.lang.exception.UnicodeError", VIOLA_TYPE_KIND_CLASS, NULL,
    (void *)&viola$lang$exception$UnicodeError$__del__$_0, NULL, VIOLA_CLASS_FLAG_UNSAFE_MANAGED, NULL};
viola$dynamic$ClassTypeInfo viola$lang$exception$UnicodeEncodeError$$vtable = {
    (viola$dynamic$TypeInfo *)&viola$lang$exception$UnicodeError$$vtable,
    "viola.lang.exception.UnicodeEncodeError", VIOLA_TYPE_KIND_CLASS, NULL,
    (void *)&viola$lang$exception$UnicodeEncodeError$__del__$_0, NULL, VIOLA_CLASS_FLAG_UNSAFE_MANAGED, NULL};
viola$dynamic$ClassTypeInfo viola$lang$exception$UnicodeDecodeError$$vtable = {
    (viola$dynamic$TypeInfo *)&viola$lang$exception$UnicodeError$$vtable,
    "viola.lang.exception.UnicodeDecodeError", VIOLA_TYPE_KIND_CLASS, NULL,
    (void *)&viola$lang$exception$UnicodeDecodeError$__del__$_0, NULL, VIOLA_CLASS_FLAG_UNSAFE_MANAGED, NULL};

/* 构造函数与析构函数：分配对象、写入本类的虚表（见newExceptionObject）；
   析构走exceptionDelete（转发 + 清理）。
   这些定义**逐类写出**而不是用宏生成：C名里的`$`是标识符的一部分，
   预处理器不把`CTYPE$__new__$_0`拆成"参数+后缀"，宏参数因而替换不进去。 */
void viola$lang$exception$ValueError$__new__$_0(viola$lang$string *message,
                                                viola$lang$exception$ValueError **this,
                                                viola$threads$Listener *listener) {
    (void)listener;
    newExceptionObject(&viola$lang$exception$ValueError$$vtable, message,
                       (viola$lang$exception$Exception **)this);
}
void viola$lang$exception$ValueError$__del__$_0(viola$lang$exception$ValueError *_this,
                                                viola$threads$Listener *listener) {
    exceptionDelete((viola$lang$exception$Exception *)_this, listener,
                    &viola$lang$exception$ValueError$$vtable);
}
void viola$lang$exception$OSError$__new__$_0(viola$lang$string *message,
                                             viola$lang$exception$OSError **this,
                                             viola$threads$Listener *listener) {
    (void)listener;
    newExceptionObject(&viola$lang$exception$OSError$$vtable, message,
                       (viola$lang$exception$Exception **)this);
}
void viola$lang$exception$OSError$__del__$_0(viola$lang$exception$OSError *_this,
                                             viola$threads$Listener *listener) {
    exceptionDelete((viola$lang$exception$Exception *)_this, listener,
                    &viola$lang$exception$OSError$$vtable);
}
void viola$lang$exception$FileNotFoundError$__new__$_0(
        viola$lang$string *message, viola$lang$exception$FileNotFoundError **this,
        viola$threads$Listener *listener) {
    (void)listener;
    newExceptionObject(&viola$lang$exception$FileNotFoundError$$vtable, message,
                       (viola$lang$exception$Exception **)this);
}
void viola$lang$exception$FileNotFoundError$__del__$_0(
        viola$lang$exception$FileNotFoundError *_this, viola$threads$Listener *listener) {
    exceptionDelete((viola$lang$exception$Exception *)_this, listener,
                    &viola$lang$exception$FileNotFoundError$$vtable);
}
void viola$lang$exception$FileExistsError$__new__$_0(
        viola$lang$string *message, viola$lang$exception$FileExistsError **this,
        viola$threads$Listener *listener) {
    (void)listener;
    newExceptionObject(&viola$lang$exception$FileExistsError$$vtable, message,
                       (viola$lang$exception$Exception **)this);
}
void viola$lang$exception$FileExistsError$__del__$_0(
        viola$lang$exception$FileExistsError *_this, viola$threads$Listener *listener) {
    exceptionDelete((viola$lang$exception$Exception *)_this, listener,
                    &viola$lang$exception$FileExistsError$$vtable);
}
void viola$lang$exception$PermissionError$__new__$_0(
        viola$lang$string *message, viola$lang$exception$PermissionError **this,
        viola$threads$Listener *listener) {
    (void)listener;
    newExceptionObject(&viola$lang$exception$PermissionError$$vtable, message,
                       (viola$lang$exception$Exception **)this);
}
void viola$lang$exception$PermissionError$__del__$_0(
        viola$lang$exception$PermissionError *_this, viola$threads$Listener *listener) {
    exceptionDelete((viola$lang$exception$Exception *)_this, listener,
                    &viola$lang$exception$PermissionError$$vtable);
}
void viola$lang$exception$IsADirectoryError$__new__$_0(
        viola$lang$string *message, viola$lang$exception$IsADirectoryError **this,
        viola$threads$Listener *listener) {
    (void)listener;
    newExceptionObject(&viola$lang$exception$IsADirectoryError$$vtable, message,
                       (viola$lang$exception$Exception **)this);
}
void viola$lang$exception$IsADirectoryError$__del__$_0(
        viola$lang$exception$IsADirectoryError *_this, viola$threads$Listener *listener) {
    exceptionDelete((viola$lang$exception$Exception *)_this, listener,
                    &viola$lang$exception$IsADirectoryError$$vtable);
}
void viola$lang$exception$NotADirectoryError$__new__$_0(
        viola$lang$string *message, viola$lang$exception$NotADirectoryError **this,
        viola$threads$Listener *listener) {
    (void)listener;
    newExceptionObject(&viola$lang$exception$NotADirectoryError$$vtable, message,
                       (viola$lang$exception$Exception **)this);
}
void viola$lang$exception$NotADirectoryError$__del__$_0(
        viola$lang$exception$NotADirectoryError *_this, viola$threads$Listener *listener) {
    exceptionDelete((viola$lang$exception$Exception *)_this, listener,
                    &viola$lang$exception$NotADirectoryError$$vtable);
}
void viola$lang$exception$UnsupportedOperation$__new__$_0(
        viola$lang$string *message, viola$lang$exception$UnsupportedOperation **this,
        viola$threads$Listener *listener) {
    (void)listener;
    newExceptionObject(&viola$lang$exception$UnsupportedOperation$$vtable, message,
                       (viola$lang$exception$Exception **)this);
}
void viola$lang$exception$UnsupportedOperation$__del__$_0(
        viola$lang$exception$UnsupportedOperation *_this, viola$threads$Listener *listener) {
    exceptionDelete((viola$lang$exception$Exception *)_this, listener,
                    &viola$lang$exception$UnsupportedOperation$$vtable);
}
void viola$lang$exception$LookupError$__new__$_0(
        viola$lang$string *message, viola$lang$exception$LookupError **this,
        viola$threads$Listener *listener) {
    (void)listener;
    newExceptionObject(&viola$lang$exception$LookupError$$vtable, message,
                       (viola$lang$exception$Exception **)this);
}
void viola$lang$exception$LookupError$__del__$_0(
        viola$lang$exception$LookupError *_this, viola$threads$Listener *listener) {
    exceptionDelete((viola$lang$exception$Exception *)_this, listener,
                    &viola$lang$exception$LookupError$$vtable);
}
void viola$lang$exception$IndexError$__new__$_0(
        viola$lang$string *message, viola$lang$exception$IndexError **this,
        viola$threads$Listener *listener) {
    (void)listener;
    newExceptionObject(&viola$lang$exception$IndexError$$vtable, message,
                       (viola$lang$exception$Exception **)this);
}
void viola$lang$exception$IndexError$__del__$_0(
        viola$lang$exception$IndexError *_this, viola$threads$Listener *listener) {
    exceptionDelete((viola$lang$exception$Exception *)_this, listener,
                    &viola$lang$exception$IndexError$$vtable);
}
void viola$lang$exception$TypeError$__new__$_0(
        viola$lang$string *message, viola$lang$exception$TypeError **this,
        viola$threads$Listener *listener) {
    (void)listener;
    newExceptionObject(&viola$lang$exception$TypeError$$vtable, message,
                       (viola$lang$exception$Exception **)this);
}
void viola$lang$exception$TypeError$__del__$_0(
        viola$lang$exception$TypeError *_this, viola$threads$Listener *listener) {
    exceptionDelete((viola$lang$exception$Exception *)_this, listener,
                    &viola$lang$exception$TypeError$$vtable);
}
void viola$lang$exception$UnicodeError$__new__$_0(
        viola$lang$string *message, viola$lang$exception$UnicodeError **this,
        viola$threads$Listener *listener) {
    (void)listener;
    newExceptionObject(&viola$lang$exception$UnicodeError$$vtable, message,
                       (viola$lang$exception$Exception **)this);
}
void viola$lang$exception$UnicodeError$__del__$_0(
        viola$lang$exception$UnicodeError *_this, viola$threads$Listener *listener) {
    exceptionDelete((viola$lang$exception$Exception *)_this, listener,
                    &viola$lang$exception$UnicodeError$$vtable);
}
void viola$lang$exception$UnicodeEncodeError$__new__$_0(
        viola$lang$string *message, viola$lang$exception$UnicodeEncodeError **this,
        viola$threads$Listener *listener) {
    (void)listener;
    newExceptionObject(&viola$lang$exception$UnicodeEncodeError$$vtable, message,
                       (viola$lang$exception$Exception **)this);
}
void viola$lang$exception$UnicodeEncodeError$__del__$_0(
        viola$lang$exception$UnicodeEncodeError *_this, viola$threads$Listener *listener) {
    exceptionDelete((viola$lang$exception$Exception *)_this, listener,
                    &viola$lang$exception$UnicodeEncodeError$$vtable);
}
void viola$lang$exception$UnicodeDecodeError$__new__$_0(
        viola$lang$string *message, viola$lang$exception$UnicodeDecodeError **this,
        viola$threads$Listener *listener) {
    (void)listener;
    newExceptionObject(&viola$lang$exception$UnicodeDecodeError$$vtable, message,
                       (viola$lang$exception$Exception **)this);
}
void viola$lang$exception$UnicodeDecodeError$__del__$_0(
        viola$lang$exception$UnicodeDecodeError *_this, viola$threads$Listener *listener) {
    exceptionDelete((viola$lang$exception$Exception *)_this, listener,
                    &viola$lang$exception$UnicodeDecodeError$$vtable);
}

/* 类别 -> 虚表（下标即runtime.h的viola$lang$exception$Kind取值） */
static viola$dynamic$ClassTypeInfo *const viola$lang$exception$kindVtables[] = {
    &viola$lang$exception$Exception$$vtable,
    &viola$lang$exception$ValueError$$vtable,
    &viola$lang$exception$OSError$$vtable,
    &viola$lang$exception$FileNotFoundError$$vtable,
    &viola$lang$exception$FileExistsError$$vtable,
    &viola$lang$exception$PermissionError$$vtable,
    &viola$lang$exception$IsADirectoryError$$vtable,
    &viola$lang$exception$NotADirectoryError$$vtable,
    &viola$lang$exception$UnsupportedOperation$$vtable,
    &viola$lang$exception$IndexError$$vtable,
    &viola$lang$exception$LookupError$$vtable,
    &viola$lang$exception$TypeError$$vtable,
    /* UnicodeError族（见.ai_changes/0.1/269二.9）：与runtime.h的Kind枚举同序追加在
       末尾（既有取值不变）。string.encode/decode与io.file的编码转换失败点已
       换为本族（269轮换族已落地：读路径→UnicodeDecodeError、写路径/encode→
       UnicodeEncodeError，报文文本不变；见.ai_changes/0.1/269三.15）。 */
    &viola$lang$exception$UnicodeError$$vtable,
    &viola$lang$exception$UnicodeEncodeError$$vtable,
    &viola$lang$exception$UnicodeDecodeError$$vtable,
};

/* 按errno选择类别（见runtime.h该函数的说明）：映射口径与CPython的
   OSError子类一致（CPython按errno在OSError.__new__里选具体类）。 */
viola$lang$exception$Kind viola$lang$exception$kindForErrno(int errorNumber) {
    switch (errorNumber) {
        case ENOENT:
            return VIOLA$EXC_FILE_NOT_FOUND_ERROR;
        case EEXIST:
            return VIOLA$EXC_FILE_EXISTS_ERROR;
        case EACCES:
        case EPERM:
            return VIOLA$EXC_PERMISSION_ERROR;
        case EISDIR:
            return VIOLA$EXC_IS_A_DIRECTORY_ERROR;
        case ENOTDIR:
            return VIOLA$EXC_NOT_A_DIRECTORY_ERROR;
        default:
            return VIOLA$EXC_OS_ERROR;
    }
}

/* 按类别构造并上报（见runtime.h该函数的说明）。位置（$file/$line）不写：
   运行库上报点没有源位置（与改动前一致，what()因而只给文本）。 */
void viola$lang$exception$raiseKind(viola$threads$Listener *listener,
                                    viola$lang$exception$Kind kind, const char *message) {
    viola$lang$string *text = NULL;
    viola$lang$exception$Exception *exc = NULL;
    viola$dynamic$ClassTypeInfo *vtable = NULL;
    if (listener == NULL) {
        return;
    }
    /* 边界：kind是枚举，小于VIOLA$EXC_KIND_COUNT才是可用类别（表与枚举同序） */
    vtable = (kind >= 0 && kind < VIOLA$EXC_KIND_COUNT)
                 ? viola$lang$exception$kindVtables[kind]
                 : &viola$lang$exception$Exception$$vtable;
    if (vtable == NULL) {
        vtable = &viola$lang$exception$Exception$$vtable;
    }
    text = viola$lang$string$fromCharString(message == NULL ? "" : message);
    newExceptionObject(vtable, text, &exc);
    /* 构造已retain该text：局部槽位不再持有，释放之（见.ai_changes/0.1/190） */
    releaseString(text);
    /* 上报统一走后抛优先 + 上下文链（见本文件viola$lang$exception$raise） */
    viola$lang$exception$raise(listener, exc);
}

/* 转换失败异常（viola.lang.exception.RuntimeException，见.ai_changes/0.1/203一.7）：
   它是viola/lang/exception.vla中以`class RuntimeException extends Exception`
   定义的普通Viola类——C侧的TypeInfo（$parent指向上面的Exception$$vtable）、
   实例结构体（与Exception同布局的镜像）、构造函数与析构函数都由编译器生成，
   故本文件没有、也不应有它的实现，其构造函数经下面的__new__super$_0初始化
   基类成员message（对象与其vtable由生成的构造函数负责分配与设置）。
   运行期检查失败——(as T)的向下转换、数组转换的元素类型不符——时抛出的即是它。
   它继承自Exception，故catch (viola.lang.exception.Exception e)仍能捕获。 */

/* 父类构造初始化：在子类已分配的对象上设置message。
   子类以`super = Exception(message);`调用（如RuntimeException，见
   .ai_changes/0.1/203一.7）：对象与其vtable均由子类构造函数
   负责分配与设置，此处只初始化基类成员（见.ai_changes/0.1/107）。 */
void viola$lang$exception$Exception$__new__super$_0(viola$lang$string *message,
                                                    viola$lang$exception$Exception *this,
                                                    viola$threads$Listener *listener) {
    (void)listener;
    if (this == NULL) {
        return;
    }
    this->message = message;
    if (this->message != NULL) {
        viola$lang$refcount_inc(&this->message->$refCount);
    }
    /* 位置字段（见.ai_changes/0.1/216二.6）：与__new__同样置"无位置"——子类构造函数
       经本函数初始化基类成员（对象由子类calloc分配，故此处实际为重复置零），
       位置随后由编译器的ThrowStmt按抛出点写入 */
    this->$file = NULL;
    this->$line = 0;
}

/* 位置行的文本（见.ai_changes/0.1/216二.6）："\n\tat <文件> line <行>"。

   无位置信息（$line == 0）时返回NULL（调用方据此不追加任何文本——这是"文本只在
   末尾追加"的落地方式：既有断言按前缀/子串比较，故不做位置行时文本与改前逐字节
   相同）。文件名为NULL（$file未写入）时以"?"代替，不把空指针交给%s。
   返回值是一个**新**字符串（引用计数为1），由调用方负责释放。

   缓冲区长度上限：位置行比文件路径多约20个字符（"\n\tat " + " line " + 十进制行号），
   超长路径在缓冲区边界截断——截断只影响这一行诊断文本，不影响程序其它行为。 */
static viola$lang$string *locationString(const viola$lang$exception$Exception *exc) {
    char buffer[512];
    if (exc == NULL || exc->$line == 0) {
        return NULL;
    }
    snprintf(buffer, sizeof(buffer), "\n\tat %s line %lu",
             exc->$file == NULL ? "?" : exc->$file, (unsigned long)exc->$line);
    return viola$lang$string$fromCharString(buffer);
}

/* 获取异常消息：what() -> string。
   message未被设置（子类__new__未调用基类构造）时返回空串，
   避免把未初始化/空指针交给打印路径（见.ai_changes/0.1/84）。
   末尾追加抛出位置（见.ai_changes/0.1/216二.6）：主消息之后是**主异常**的位置行，
   suppressed链上的每个异常随后各自带自己的位置行（被抑制的那条因此不会借用
   主异常的位置）；$line == 0的异常（运行库上报点抛出的那些）不追加任何内容，
   其文本与改前逐字节相同。 */
void viola$lang$exception$Exception$what$_0(viola$lang$exception$Exception *_this,
                                            viola$lang$string **result,
                                            viola$threads$Listener *listener) {
    (void)listener;
    if (_this == NULL || _this->message == NULL) {
        *result = viola$lang$string$fromCharString("");
        return;
    }
    /* 返回值槽位成为新的持有者：该槽位释放时会递减，故此处先计一次数，
       否则调用方释放返回值时会把异常仍在使用中的message释放掉
       （见.ai_changes/0.1/190）。 */
    *result = _this->message;
    viola$lang$refcount_inc(&(*result)->$refCount);
    {
        /* 主异常自己的位置行：在主消息之后、suppressed链之前 */
        viola$lang$string *location = locationString(_this);
        if (location != NULL) {
            viola$lang$string *joined = NULL;
            viola$lang$string$__add__$_0(*result, location, &joined, listener);
            releaseString(*result);
            releaseString(location);
            *result = joined;
        }
    }
    if (_this->$suppressed != NULL) {
        /* 同时存在多个异常（被抑制的异常链，见.ai_changes/0.1/196）：
           把它们的消息一并追加，使报告处一次给出全部报错。 */
        viola$lang$exception$Exception *item = _this->$suppressed;
        viola$lang$string *separator = viola$lang$string$fromCharString("\n\tsuppressed: ");
        while (item != NULL) {
            if (item->message != NULL) {
                viola$lang$string *joined = NULL;
                viola$lang$string$__add__$_0(*result, separator, &joined, listener);
                releaseString(*result);
                *result = joined;
                viola$lang$string$__add__$_0(*result, item->message, &joined, listener);
                releaseString(*result);
                *result = joined;
                /* 被抑制的这条自己的位置行（与主异常同一写法） */
                viola$lang$string *location = locationString(item);
                if (location != NULL) {
                    viola$lang$string$__add__$_0(*result, location, &joined, listener);
                    releaseString(*result);
                    releaseString(location);
                    *result = joined;
                }
            }
            item = item->$suppressedNext;
        }
        releaseString(separator);
    }
}

/* 抑制一个异常：在primary已在传播时，把与其同时出现的extra挂到primary上
   （按出现顺序追加到链表尾部），随primary一同报告与释放（见.ai_changes/0.1/196）。
   extra的所有权转入链表中，调用方不再持有。 */
void viola$lang$exception$suppress(viola$lang$exception$Exception *primary,
                                   viola$lang$exception$Exception *extra) {
    viola$lang$exception$Exception *tail = NULL;
    if (primary == NULL || extra == NULL || primary == extra) {
        return;
    }
    tail = primary;
    while (tail->$suppressedNext != NULL) {
        if (tail->$suppressedNext == extra) {
            /* 已在链上，不重复挂接 */
            return;
        }
        tail = tail->$suppressedNext;
    }
    tail->$suppressedNext = extra;
    extra->$suppressedNext = NULL;
    primary->$suppressed = primary->$suppressedNext;
    /* 链表持有extra：计一次数，其释放由primary的析构负责 */
    viola$lang$refcount_inc(&extra->$refCount);
}

/* 把context（连同它自己的链）接到exc被抑制链的尾部；exc或context为空、两者同一
   对象（自环）、或context已在exc的链上（链会成环、释放时递归不终止）时不动作。
   borrow为真时为新链计一次数（链持有context），假时表示那一份引用由调用方随
   "槽位改指"一并转交，不额外计数——两种口径的差别见raise与raiseWithContext。
   返回是否真的挂接了。 */
static int attachContext(viola$lang$exception$Exception *exc,
                         viola$lang$exception$Exception *context, int borrow) {
    viola$lang$exception$Exception *tail = NULL;
    viola$lang$exception$Exception *item = NULL;
    if (exc == NULL || context == NULL || exc == context) {
        return 0;
    }
    for (item = exc; item != NULL; item = item->$suppressedNext) {
        if (item == context) {
            return 0;
        }
    }
    /* 挂到新异常链的尾部：exc自己已有的链（throw语句与finally合并处挂上的
       被抑制异常）保持不变，context**连同它自己的链**整体接到后面 */
    tail = exc;
    while (tail->$suppressedNext != NULL) {
        tail = tail->$suppressedNext;
    }
    tail->$suppressedNext = context;
    /* $suppressed与$suppressedNext都指向链头，与suppress保持同一不变式 */
    exc->$suppressed = exc->$suppressedNext;
    if (borrow != 0) {
        /* 链表持有context：计一次数，其释放由exc的析构负责（与suppress同一口径） */
        viola$lang$refcount_inc(&context->$refCount);
    }
    return 1;
}

/* 运行期上报的统一入口（见.ai_changes/0.1/215二.3/二.10的答复）：把exc装为listener上的
   主异常，先前正在传播的那条（连同它自己的链）作为**上下文**挂到新的这条上，随新异常
   一同报告与释放——即"后抛优先 + 上下文链"，与CPython"处理中抛出新异常时新异常传播、
   旧异常进__context__"同一形状。
   改前各处口径不一：os.c/string.c/math.c/os/path.c等直接覆盖listener->exception
   （旧异常连同它的文本一起丢失、不可见），io/file.c则相反（先抛优先，把新异常挂到
   旧异常上）。本函数把两种情形统一：新抛出的那条成为主异常（catch/程序末尾报告的是
   它），旧的那条不再被丢弃——它退到上下文链上（what()里以"\n\tsuppressed: "给出，
   见本文件what()），故文本不丢。
   所有权：exc转入本函数，调用方此后不再持有（旧异常由新异常的链持有，链的释放由
   新异常的析构负责）；listener或exc为NULL时静默返回（正常路径不会发生）。 */
void viola$lang$exception$raise(viola$threads$Listener *listener,
                                viola$lang$exception$Exception *exc) {
    if (listener == NULL || exc == NULL) {
        return;
    }
    /* 槽位上原先那条（连同它自己的链）整体接到exc的链尾。
       **不额外计数**：listener槽位原先持有的那一份引用随槽位改指新异常而转交给链
       （链的释放由新异常的析构负责，见Exception$__del__$_0），与编译器为throw语句
       生成的代码同一口径——那里在`$$exc = $$thrown`之前显式归还槽位旧值的那一份
       计数（见statement.py的ThrowStmt）。多发一次计数会让旧异常（连同它的message）
       随链一起泄漏。槽位上就是exc自己时（同一对象被重复上报，如catch体内重抛同一条）
       attachContext按自环拒绝，与改前一致（挂上去会让what()与析构绕着环走）。 */
    attachContext(exc, listener->exception, 0);
    listener->exception = exc;
}

/* 带**借来的**上下文的同款上报（见.ai_changes/0.1/229一.34）：catch体内抛出的新异常把
   "正在处理的异常"（catch变量）挂成上下文链，与CPython"处理中抛出新异常时
   __context__是被处理的那条"同一形状（改前catch前导把$$exc与listener->exception
   都清空，链是断的；finally体那条路不受影响——它在进入时就暂存了正在传播的异常）。
   context与raise里的"槽位上原先那条"是同一角色，区别只在所有权：context由调用方
   （catch变量）**继续持有**，故本函数挂链时自行retain一次（borrow=1，链持有、
   随主异常一同释放），调用方不要为它增减计数——catch变量仍由子句末尾的释放归还。
   context为空、与exc同一对象、或已在exc链上时仅装填主异常。 */
void viola$lang$exception$raiseWithContext(viola$threads$Listener *listener,
                                           viola$lang$exception$Exception *exc,
                                           viola$lang$exception$Exception *context) {
    if (listener == NULL || exc == NULL) {
        return;
    }
    attachContext(exc, context, 1);
    listener->exception = exc;
}

/* 释放被抑制的异常链（见.ai_changes/0.1/196与229五.7）：链上的每个异常由suppress/
   raiseWithContext/raise计过一次数，这里逐个递减、归零则递归析构。先把链字段
   清空再释放，重复调用因而是空操作（与suppress的"已在链上不重复挂接"配套）。
   **编译器为异常子类生成的析构也要调用本函数**（在free对象之前）：那条路径不经
   exceptionDelete的清理分支，原先只释放message就free，挂在用户异常子类上的
   上下文连同其message一起泄漏（WSL+LSan实测72B/次）。
   listener参数见runtime.h的声明：非NULL时链上元素的析构按实际类型转发（用户
   异常子类的__del__体与成员释放）；NULL时临时创建一个堆监听器走同一条转发
   路径（.ai_changes/0.1/52二.9），不再是改前的"退回基类清理"（247五·1）。 */
/* 临时监听器上"被忽略的异常"的清理循环上限（见releaseSuppressedChain）。
   正常情形下一轮取走一个对象，而对象的析构体最多执行一次，故轮数不超过链上
   先后产生的异常对象个数；只有"析构体每次都抛出"的病态类型才能让它无限延伸。
   取64与threads.c的VIOLA_THREADS_REPORT_CHAIN_MAX同值同理由：远大于任何可预期
   的链长，又足以兜住挂死。 */
#define VIOLA_EXCEPTION_IGNORED_CHAIN_MAX 64

void viola$lang$exception$releaseSuppressedChain(viola$lang$exception$Exception *_this,
                                                 viola$threads$Listener *listener) {
    viola$lang$exception$Exception *item = NULL;
    viola$threads$Listener *temporaryListener = NULL;
    int temporaryListenerOwned = 0;
    if (_this == NULL) {
        return;
    }
    /* 先摘链再判断：链为空是**绝大多数**情形（没有上下文/被抑制异常的普通异常），
       此时无需析构链上元素，也就不必为NULL listener造临时监听器——何况每次异常
       释放都要走本函数，临时监听器要在s_pendingListeners上登记/注销并malloc，
       无条件创建会给普通路径添一份可观的固定开销。 */
    item = _this->$suppressedNext;
    _this->$suppressed = NULL;
    _this->$suppressedNext = NULL;
    if (item == NULL) {
        return;
    }
    if (listener == NULL) {
        /* .ai_changes/0.1/52二.9的答复"请创建临时listener"：内部清理路径原本传NULL，
           而编译器生成的析构入口**始终读listener**（序言取listener->exception、
           退出处按listener->currentThreadId回弹A栈），NULL会直接解引用崩溃——于是
           exceptionDelete只能跳过转发，链上用户异常子类的__del__体与成员释放整体
           不执行（247五·1的48B/轮线性泄漏在"listener为NULL"的调用点上仍在）。
           这里临时造一个堆监听器交给链释放，用完即弃。
           senderThreadId传**实际当前线程号**（.ai_changes/0.1/53二.5的答复）：
           本函数可能在**工作线程**上被调用（如工作线程里释放异常链），若固定传0，
           临时监听器的currentThreadId就指成主线程，链上元素析构体内的A栈压/弹
           （pushStackA/popStackA按listener->currentThreadId操作）与基于listener
           的异常分发会落到主线程，与正在本线程执行的任务/调用链错位。改为
           viola$threads$currentThreadId()：主线程为0、已知工作线程为其槽位号、
           未知线程回退0（安全口径，与"按线程0的栈操作"这一既有回退一致）。
           initListener会把它登记进s_pendingListeners（供程序退出兜底），紧接着的
           discardListener注销并free，故它不会残留在表里。 */
        temporaryListener =
            (viola$threads$Listener *)viola$malloc(sizeof(viola$threads$Listener));
        viola$threads$initListener(temporaryListener, viola$threads$currentThreadId());
        listener = temporaryListener;
        temporaryListenerOwned = 1;
    }
    while (item != NULL) {
        viola$lang$exception$Exception *next = item->$suppressedNext;
        /* $suppressed与$suppressedNext在链头是同一角色（见suppress/attachContext），
           对链上每个元素都清空：本循环按**扁平链**逐个归还链的持有，元素自己的
           子链也因此一并归还。若某个元素还被链外持有（计数未归零），不清空它的
           链字段就会留下指向已释放子链的悬空指针，随后对该对象调用what()会读到
           已释放内存（what()先读$suppressed再走$suppressedNext）。 */
        item->$suppressed = NULL;
        item->$suppressedNext = NULL;
        if (viola$lang$refcount_dec(&item->$refCount) == 0) {
            /* listener非NULL时基类析构入口会转交给链上元素的**实际类型**析构
               （用户异常子类的__del__体与成员释放）；改前固定传NULL，那一路
               按"内部调用"只做基类清理，子类成员与用户__del__因此整体被跳过
               （.ai_changes/0.1/247五·1，p03_chain_leak 48B/轮）。临时监听器使
               listener为NULL的调用点也走同一条转发路径（.ai_changes/0.1/52二.9）。 */
            viola$lang$exception$Exception$__del__$_0(item, listener);
        }
        item = next;
    }
    if (temporaryListenerOwned) {
        /* 链上元素的析构体是用户代码，可能抛出；运行库的__del__（如file.close）
           也可能上报。这些异常落在临时监听器上——本函数没有可报告的上下文，
           按"未捕获但忽略"处理：逐个取走、按实际类型析构释放，**不打印任何诊断**。
           所有权与reportUncaught一致：监听器持有一份，取走时递减；归零才调析构
           （计数未归零说明别处还持有它，此处不得释放）。
           循环与reportPendingExceptions同款（见threads.c）：析构体每次都抛出的
           病态类型会让链无限延伸，故上限64；超限后剩余异常留在监听器上随监听器
           一起丢弃（异常对象本身仍有效，只是没人引用——不会悬空，也不会挂死）。 */
        viola$lang$uint32 ignoredGuard = 0;
        while (listener->exception != NULL
               && ignoredGuard < VIOLA_EXCEPTION_IGNORED_CHAIN_MAX) {
            viola$lang$exception$Exception *ignored = listener->exception;
            ignoredGuard++;
            listener->exception = NULL;
            if (viola$lang$refcount_dec(&ignored->$refCount) == 0) {
                viola$lang$exception$Exception$__del__$_0(ignored, listener);
            }
        }
        viola$threads$discardListener(temporaryListener);
    }
}

/* 释放一个局部持有的字符串：递减计数，归零则析构（见.ai_changes/0.1/190）。
   与编译器生成的释放代码同一语义，供本文件中手工管理的局部槽位使用。 */
static void releaseString(viola$lang$string *str) {
    if (str != NULL && viola$lang$refcount_dec(&str->$refCount) == 0) {
        viola$lang$string$__del__$_0(str, NULL);
    }
}

/* 函数值调用给出的关键字名不在被调函数的形参表中：构造viola.lang.exception.
   TypeError并上报到listener（CPython对这种情形抛TypeError，见.ai_changes/0.1/228
   二.1的答复；改前抛Exception基类，`catch (TypeError e)`接不到）。
   形参名只在运行期由Function结构体的argNames给出，故这一校验只能在此进行。
   原先该情形是静默空操作（按名称填槽的if条件不成立，实参被丢弃而调用照常
   进行），见.ai_changes/0.1/197一.3。 */
void viola$lang$exception$keywordNameError(const char *functionName, const char *name,
                                           viola$threads$Listener *listener) {
    char buffer[512];
    viola$lang$string *message = NULL;
    viola$lang$exception$Exception *exc = NULL;
    if (listener == NULL) {
        return;
    }
    /* 文本按CPython 3.14的口径（`f() got an unexpected keyword argument 'x'`，
       见.ai_changes/0.1/229二.1的答复）：函数值的C结构体不携带被调函数的**名字**，
       故由调用点把被调表达式的源码写法作为functionName传入；拿不到时用占位说法
       （CPython拿得到是因为被调方是真正的函数对象）。 */
    snprintf(buffer, sizeof(buffer), "%s() got an unexpected keyword argument '%s'",
             functionName == NULL ? "<function value>" : functionName,
             name == NULL ? "" : name);
    message = viola$lang$string$fromCharString(buffer);
    newExceptionObject(&viola$lang$exception$TypeError$$vtable, message, &exc);
    releaseString(message);
    message = NULL;
    /* 上报统一走后抛优先 + 上下文链（见本文件viola$lang$exception$raise） */
    viola$lang$exception$raise(listener, exc);
}

/* 函数值调用给出的实参类型与形参类型不符：构造viola.lang.exception.TypeError
   并上报到listener（CPython对这种情形抛TypeError，见.ai_changes/0.1/228二.1的答复；
   改前抛Exception基类，`catch (TypeError e)`接不到）。
   形参类型在运行期由Function结构体的argTypes给出（见.ai_changes/0.1/197一.3），
   调用点据实参的静态类型标签与形参的标签在此校验。
   本上报点只覆盖**关键字**实参（位置实参的相容性由编译期的静态检查负责，见
   ClosureCallArgs._kwarg_type_match_text），故"实参名"就是关键字名——调用点以
   C字符串给出（它同时是被匹配到的形参名：槽位条件要求两者相等）。
   文本按CPython的Argument Clinic口径（`f() argument 'x' must be int, not str`，
   见.ai_changes/0.1/229二.1的答复）：expected取形参的类型标签、actual取实参的
   静态类型标签（都经tagName给出源码形式的类型名）。 */
void viola$lang$exception$argumentTypeError(const char *functionName, const char *argumentName,
                                            const void *actual_tag, const void *formal_tag,
                                            viola$threads$Listener *listener) {
    char buffer[512];
    viola$lang$string *message = NULL;
    viola$lang$exception$Exception *exc = NULL;
    if (listener == NULL) {
        return;
    }
    snprintf(buffer, sizeof(buffer), "%s() argument '%s' must be %s, not %s",
             functionName == NULL ? "<function value>" : functionName,
             argumentName == NULL ? "?" : argumentName,
             viola$lang$type$tagName(formal_tag), viola$lang$type$tagName(actual_tag));
    message = viola$lang$string$fromCharString(buffer);
    newExceptionObject(&viola$lang$exception$TypeError$$vtable, message, &exc);
    releaseString(message);
    message = NULL;
    /* 上报统一走后抛优先 + 上下文链（见本文件viola$lang$exception$raise） */
    viola$lang$exception$raise(listener, exc);
}

/* 对空对象调用方法：构造异常并上报到listener（见.ai_changes/0.1/214二.5）。
   接收者表达式的值为NULL时，生成的调用点在取接收者虚表（或把它作为_this
   传给被调方）之前调用本函数。改前该情形按NULL解引用直接崩溃——Windows实测
   0xC0000005，用户拿到的是进程级错误而不是可捕获的异常；编译器看得见范围的
   空接收者（如调用方从"某个分支才赋值"的对象上取方法、或从可能不赋值的
   函数返回值上取方法）因此有了确定的语义：抛可被catch接住的异常。
   文本给出接收者的**静态**类型与方法名（静态类型是编译期已知的，调用点以
   C字符串给出；方法名同理）。自.ai_changes/0.1/216二.6起，本上报点**带源位置**：
   file/line由生成的调用点以编译期常量给出（静态类型与方法名同样是编译期常量，
   故不需要调用点做任何运行期求值），本函数把两者写进构造出的异常，故空接收者
   异常与throw抛出的异常一样在what()末尾带"\n\tat <文件> line <行>"。
   （运行库自身的其它上报点——os/io/math/string的失败——仍不带位置，
   见.ai_changes/0.1/216二.6的报告：那些上报点不在本轮改动范围内。）
   异常类型按.ai_changes/0.1/215二.9的答复**统一为viola.lang.exception.RuntimeException**
   （与本编译器在转换失败处的口径一致，故"运行期检查失败"这一类异常可以一起
   捕获；214轮抛的是Exception基类，与库的运行期错误无从区分）。该类的构造函数由
   编译器生成（见lang/exception.vla），故由**生成的调用点**把它的地址经ctor传入
   （见runtime.h的viola$lang$exception$ExceptionCtor），运行库不直接引用生成的符号；
   环境里没有该模块时调用点传NULL，退回运行库的Exception基类（此时也没有别的
   运行期异常可捕获）。
   上报走"后抛优先 + 上下文链"（见viola$lang$exception$raise）：214轮此处是
   "listener上已有异常则直接返回"（先抛者优先），但生成的调用点在实参求值之后
   才执行本检查，而CPython的求值顺序是接收者在实参之前——实参求值上报了异常时，
   本条（接收者为空）才是应当传播的那条，旧的那条退到上下文链上。 */
void viola$lang$exception$nullReceiverError(viola$lang$exception$ExceptionCtor ctor,
                                            const char *type_name, const char *method_name,
                                            const char *file, viola$lang$uint32 line,
                                            viola$threads$Listener *listener) {
    char buffer[320];
    viola$lang$string *message = NULL;
    viola$lang$exception$Exception *exc = NULL;
    viola$lang$exception$Exception *previous = NULL;
    if (listener == NULL) {
        return;
    }
    /* 报文末段点名"什么为空"（见.ai_changes/0.1/245二.8的答复"可以按前者统一"）：
       编译器生成的上报点按同一句式给出**类名**——改前这里与字段读取/更新式
       都写泛指的"on a null object"，两族文本各说各话（"前者更具体"）。
       246轮起两族文本**逐字同构**（见.ai_changes/0.1/246二.5的答复"把file族统一为
       类名"）：file族（io/file.c的reportNullFileOperation）自本轮把末段的
       "on a null file handle"改为"on a null file"，与本节生成的
       "'<类名>.<方法名>' on a null <类名>"只有类名/方法名不同。 */
    snprintf(buffer, sizeof(buffer), "null receiver: cannot call '%s.%s' on a null %s",
             type_name == NULL ? "?" : type_name,
             method_name == NULL ? "?" : method_name,
             type_name == NULL ? "object" : type_name);
    message = viola$lang$string$fromCharString(buffer);
    /* 编译器生成的函数（含构造函数）开头有一道守卫：listener上已有未处理异常时
       跳过整个函数体（见生成的C里`if ($$exc) goto ...`）。带着待传播的异常调用
       构造函数的话，对象不会被构造、出参仍是未初始化的值。故构造期间把槽位临时
       清空、构造完再还原，让构造函数走正常路径；随后由raise把旧异常挂成新异常的
       上下文（新异常是主异常，与"后抛优先"一致）。 */
    previous = listener->exception;
    listener->exception = NULL;
    if (ctor != NULL) {
        ctor(message, &exc, listener);
    } else {
        viola$lang$exception$Exception$__new__$_0(message, &exc, listener);
    }
    listener->exception = previous;
    /* 位置（见.ai_changes/0.1/216二.6）：$file指向调用点给出的静态字符串字面量，
       本函数只存指针、不复制也不释放（见runtime.h该字段的说明）。构造刚返回，
       exc必然是新建的（$line == 0），这里的判断与ThrowStmt写位置时的判断是同
       一条不变式——"位置只写一次、已有的不覆盖"，使两条路径的行为无差别。 */
    if (exc != NULL && exc->$line == 0) {
        exc->$file = file;
        exc->$line = line;
    }
    /* 构造已retain该message：局部槽位不再持有，释放之（见上） */
    releaseString(message);
    message = NULL;
    viola$lang$exception$raise(listener, exc);
}

/* 空值解引用上报入口（见.ai_changes/0.1/237五·D2/D3a/D3b/D4）：构造由ctor指定的
   异常类并上报到listener。与nullReceiverError（运行库按类型名/方法名拼报文）
   不同，本入口的报文由**调用点整句给出**——零值元组成员读取（RuntimeException，
   "null tuple: cannot read '...' on a null tuple"）、空对象字段读取
   （RuntimeException，"null receiver: cannot get '...' on a null <类名>"，
   文案见237.txt二.1的答复；末段给出类名是245二.8的答复"可以按前者统一"）、
   源为空的对象更新式（RuntimeException，"null receiver: cannot apply the
   object update form..."）与空函数值调用（RuntimeException，"null function
   value: cannot call..."）四种形状的报文各不相同，且需要的信息（字段名、
   类型名）在编译器一侧。
   异常类型由生成的调用点经ctor给出（与nullReceiverError/floatToIntError同一
   做法，见.ai_changes/0.1/215二.9）：取不到该类时ctor为NULL，退回运行库的Exception
   基类（环境里没有viola.lang.exception时那些类的C不会被链接，引用它会让链接
   失败）。file/line为调用点的源位置（见.ai_changes/0.1/216二.6）：file是静态C
   字符串字面量，本函数只存指针、不复制也不释放；位置只写一次、已有的不覆盖
   （与nullReceiverError同一不变式）。上报走"后抛优先 + 上下文链"
   （见viola$lang$exception$raise）：调用点可能在条件表达式里求值（元组成员
   读取的三元），槽位上已有的异常退到上下文链上、本条目成为主异常。 */
void viola$lang$exception$nullValueError(viola$lang$exception$ExceptionCtor ctor,
                                         const char *message, const char *file,
                                         viola$lang$uint32 line,
                                         viola$threads$Listener *listener) {
    viola$lang$string *text = NULL;
    viola$lang$exception$Exception *exc = NULL;
    viola$lang$exception$Exception *previous = NULL;
    if (listener == NULL) {
        return;
    }
    text = viola$lang$string$fromCharString(message == NULL ? "" : message);
    /* 编译器生成的函数（含构造函数）开头有一道守卫：listener上已有未处理异常时
       跳过整个函数体。带着待传播的异常调用构造函数的话，对象不会被构造、出参仍是
       未初始化的值。故构造期间把槽位临时清空、构造完再还原（与nullReceiverError
       同一处理）；随后由raise把旧异常挂成新异常的上下文（新异常是主异常）。 */
    previous = listener->exception;
    listener->exception = NULL;
    if (ctor != NULL) {
        ctor(text, &exc, listener);
    } else {
        viola$lang$exception$Exception$__new__$_0(text, &exc, listener);
    }
    listener->exception = previous;
    /* 位置：只写一次、已有的不覆盖（与ThrowStmt/nullReceiverError同一不变式） */
    if (exc != NULL && exc->$line == 0) {
        exc->$file = file;
        exc->$line = line;
    }
    /* 构造已retain该text：局部槽位不再持有，释放之（见上） */
    releaseString(text);
    text = NULL;
    viola$lang$exception$raise(listener, exc);
}

/* 运行库侧的零值（null）上报入口（见.ai_changes/0.1/238二.3）：报文由调用点给出，
   异常类型固定为viola.lang.exception.RuntimeException——与编译器侧那些零值检查
   （nullReceiverError/nullValueError族）同一"运行期检查"异常族，故可被
   `catch (RuntimeException e)`一起捕获。

   与nullValueError的两点不同：
   1. 没有ctor形参：本入口的调用点都是**运行库/生成的数组方法**（字符串的切片
      下标见lang/string.c，数组的切片方法见symbol.py的_array_slice_bounds_text），
      不持有编译器生成的构造函数地址；RuntimeException由编译器为
      viola/lang/exception.vla生成、且该模块总被隐式导入（见global_parser的
      IMPLICIT_IMPORT_MODULES），故直接引用其虚表（与lang/string.c、math.c引用
      OverflowError$$vtable同一做法，见.ai_changes/0.1/227）；
   2. 不带源位置（$file为NULL、$line为0）：运行库的上报点没有调用方位置
      （见.ai_changes/0.1/216二.6），what()因此不追加位置行。

   调用方上报后**立即返回、不进行求值**（见.ai_changes/0.1/239，238.txt二.2的答复
   "如果切片是NULL，则不应进行求值，而是直接报错"）：NULL切片不是合法值，没有
   可继续的语义，数组/字符串的切片入口因此写零值到返回槽位并提前返回，异常由
   语句末尾的同步路径（或异步的等待点）送出。 */
extern viola$dynamic$ClassTypeInfo viola$lang$exception$RuntimeException$$vtable;
void viola$lang$exception$nullValueReport(viola$threads$Listener *listener,
                                          const char *message) {
    viola$lang$string *text = NULL;
    viola$lang$exception$Exception *exc = NULL;
    if (listener == NULL) {
        return;
    }
    text = viola$lang$string$fromCharString(message == NULL ? "" : message);
    newExceptionObject(&viola$lang$exception$RuntimeException$$vtable, text, &exc);
    /* 构造已retain该text：局部槽位不再持有，释放之（见上） */
    releaseString(text);
    /* 上报走后抛优先 + 上下文链（见本文件viola$lang$exception$raise） */
    viola$lang$exception$raise(listener, exc);
}

/* 整数除零（见.ai_changes/0.1/226二.2）：构造viola.lang.exception.ZeroDivisionError
   并上报到listener，报文与CPython 3.14.7一致（"division by zero"）。

   **改前的行为**：整数`/`、`%`的除数为0时执行的是C的整数除法——那是UB：x86上
   SIGFPE（POSIX上rc=136、Windows上0xC0000094），stderr为空，try/catch接不住，
   整个进程死掉。手册只把"常量折叠期的1/0"定为编译错误（运行期的除数取自变量）。
   本函数是唯一的运行期上报点，由runtime.h的intDiv与intMod助手调用（生成的C里
   整数除法一律走那些助手）。

   异常类型由**生成的调用点**经ctor给出（见runtime.h该形参与.ai_changes/0.1/215二.9
   对同一做法的说明：异常类以普通Viola类定义在viola/lang/exception.vla，构造函数
   与虚表都由编译器生成，运行库不引用生成的符号）；ctor为NULL时退回运行库的
   Exception基类（环境里没有该模块时ZeroDivisionError的C不会被链接，引用它会让
   链接失败）。

   file/line为调用点的源位置（与nullReceiverError同一口径，见.ai_changes/0.1/216二.6）：
   file是静态C字符串字面量，本函数只存指针、不复制也不释放。 */
void viola$lang$exception$zeroDivisionError(viola$lang$exception$ExceptionCtor ctor,
                                            const char *file, viola$lang$uint32 line,
                                            viola$threads$Listener *listener) {
    viola$lang$string *message = NULL;
    viola$lang$exception$Exception *exc = NULL;
    viola$lang$exception$Exception *previous = NULL;
    if (listener == NULL) {
        return;
    }
    message = viola$lang$string$fromCharString("division by zero");
    /* 编译器生成的函数（含构造函数）开头有一道守卫：listener上已有未处理异常时
       跳过整个函数体。带着待传播的异常调用构造函数的话，对象不会被构造、出参仍是
       未初始化的值。故构造期间把槽位临时清空、构造完再还原（与nullReceiverError
       同一处理）；随后由raise把旧异常挂成新异常的上下文（新异常是主异常）。 */
    previous = listener->exception;
    listener->exception = NULL;
    if (ctor != NULL) {
        ctor(message, &exc, listener);
    } else {
        viola$lang$exception$Exception$__new__$_0(message, &exc, listener);
    }
    listener->exception = previous;
    /* 位置：只写一次、已有的不覆盖（与ThrowStmt/nullReceiverError同一不变式） */
    if (exc != NULL && exc->$line == 0) {
        exc->$file = file;
        exc->$line = line;
    }
    /* 构造已retain该message：局部槽位不再持有，释放之（见上） */
    releaseString(message);
    message = NULL;
    viola$lang$exception$raise(listener, exc);
}

/* 浮点->整型转换失败（见.ai_changes/0.1/232三）：构造由ctor指定的异常类并上报到
   listener。报文由调用点（runtime.h的floatToInt*助手）拼好传入：
     - NaN：ValueError，"cannot convert float NaN to integer"（与CPython逐字一致）；
     - ±无穷：OverflowError，"cannot convert float infinity to integer"（同上）；
     - 有限但越界：OverflowError，"float value out of range for <目标类型名>"。
   改前浮点->整型（含隐式）在NaN/越界时执行的是C的转换——那是UB（-O2下不可预测、
   -O0+UBSan直接终止）。本函数是唯一的运行期上报点，由runtime.h的floatToInt*助手
   调用（生成的C里浮点->整型一律走那些助手，可用VIOLA_FLOAT_INT_CONVERT_CHECK=0关）。

   异常类型由**生成的调用点**经ctor给出（与zeroDivisionError/ nullReceiverError
   同一做法，见.ai_changes/0.1/215二.9）：NaN给ValueError的构造函数、无穷/越界给
   OverflowError的构造函数；ctor为NULL时退回运行库的Exception基类（环境里没有
   viola.lang.exception时那些类的C不会被链接，引用它会让链接失败）。

   file/line为调用点的源位置（与zeroDivisionError同一口径，见.ai_changes/0.1/216二.6）：
   file是静态C字符串字面量，本函数只存指针、不复制也不释放。 */
void viola$lang$exception$floatToIntError(viola$lang$exception$ExceptionCtor ctor,
                                          const char *message, const char *file,
                                          viola$lang$uint32 line,
                                          viola$threads$Listener *listener) {
    viola$lang$string *text = NULL;
    viola$lang$exception$Exception *exc = NULL;
    viola$lang$exception$Exception *previous = NULL;
    if (listener == NULL) {
        return;
    }
    text = viola$lang$string$fromCharString(message == NULL ? "" : message);
    /* 编译器生成的函数（含构造函数）开头有一道守卫：listener上已有未处理异常时
       跳过整个函数体。带着待传播的异常调用构造函数的话，对象不会被构造、出参仍是
       未初始化的值。故构造期间把槽位临时清空、构造完再还原（与zeroDivisionError
       同一处理）；随后由raise把旧异常挂成新异常的上下文（新异常是主异常）。 */
    previous = listener->exception;
    listener->exception = NULL;
    if (ctor != NULL) {
        ctor(text, &exc, listener);
    } else {
        viola$lang$exception$Exception$__new__$_0(text, &exc, listener);
    }
    listener->exception = previous;
    /* 位置：只写一次、已有的不覆盖（与ThrowStmt/zeroDivisionError同一不变式） */
    if (exc != NULL && exc->$line == 0) {
        exc->$file = file;
        exc->$line = line;
    }
    /* 构造已retain该text：局部槽位不再持有，释放之（见上） */
    releaseString(text);
    text = NULL;
    viola$lang$exception$raise(listener, exc);
}

/* 切片步长为0：构造viola.lang.exception.ValueError并上报到listener
   （见.ai_changes/0.1/227二.1：步长为0是实参/范围的值不合法；CPython 3.14实测
   [1,2,3][::0] -> ValueError("slice step cannot be zero")）。
   上报文本是本库自己的"array slice step must not be 0"（不是CPython的
   "slice step cannot be zero"；异常类型与CPython一致，文本属有意偏离）。
   生成的数组__getitem__$_1/__setitem__$_1（切片访问与扩展切片赋值）以及
   字符串__getitem__(slice)在step == 0时调用本函数后返回确定值（空数组/空串/
   接收者本身）；该情形原先使元素个数计算 (end - start + step - 1) / step 除以0
   （整数除零，x86上触发SIGFPE），且步长为0时遍历循环永不结束
   （见.ai_changes/0.1/135）。
   这一上报不受VIOLA_ARRAY_BOUNDS_CHECK控制（见.ai_changes/0.1/208）：除零是UB、
   与"是否检查越界"无关，原先关闭检查时除零仍然发生。切片赋值的"范围非法"
   上报（sliceErrorSigned）自.ai_changes/0.1/209起同样无条件执行。 */
void viola$lang$exception$sliceStepError(viola$lang$uint64 step,
                                         viola$threads$Listener *listener) {
    /* step形参保留（调用点按既有签名传入，其值恒为0——本函数只在步长为0时被调用）：
       文本按手册"字符串的访问与操作"一节的引文给出，不把"%llu: step 0"这种与前半句
       重复的片段写进去（见.ai_changes/0.1/215五：原先的文本比手册多一段冗余后缀）。 */
    (void)step;
    /* 构造、上报（后抛优先 + 上下文链，见本文件viola$lang$exception$raise）与
       文本的释放都走按类别入口raiseKind；listener为NULL时它静默返回（调用方
       仍会立即返回空结果，不进行除以0的计算与遍历）。 */
    viola$lang$exception$raiseKind(listener, VIOLA$EXC_VALUE_ERROR,
                                   "array slice step must not be 0");
}

/* 析构的转发前缀（与编译器为每个类生成的析构入口同一写法，见
   DestructorDef._forward_text）：对象的实际类型不是ownVtable所指的类时，转交给
   实际类型的析构入口，使它自己的体与成员释放得以执行——否则"以基类类型
   释放子类实例"（如catch (Exception e)对RuntimeException或用户异常类的
   实例）会跳过子类的析构，子类成员与其unsafe资源泄漏（见.ai_changes/0.1/218
   五.3）。Exception与各异常子类（见.ai_changes/0.1/227二.1）共用本函数，ownVtable
   是本类的虚表。
   listener为NULL时不转发：编译器生成的入口要读listener，NULL会解引用崩溃。
   releaseSuppressedChain自.ai_changes/0.1/52二.9起在listener为NULL时临时造一个
   监听器再释放链，故那条内部清理路径已不再走到这里；保留这道NULL守卫是因为
   本函数的调用方是运行库内部代码，将来新增的NULL调用点应当安全退化，而不是
   把崩溃推迟到生成的析构入口里。 */
static void exceptionDelete(viola$lang$exception$Exception *_this,
                            viola$threads$Listener *listener,
                            viola$dynamic$ClassTypeInfo *ownVtable) {
    if (_this == NULL) {
        return;
    }
    if (listener != NULL && _this->$$vtable != NULL
        && _this->$$vtable != (void *)ownVtable) {
        viola$dynamic$ClassTypeInfo *typeInfo = (viola$dynamic$ClassTypeInfo *)_this->$$vtable;
        if (typeInfo->$del != NULL) {
            ((void (*)(void *, viola$threads$Listener *))typeInfo->$del)(_this, listener);
            return;
        }
    }
    if (_this->$refCount == 0) {
        if (_this->$parent) {
            viola$lang$uint32 *parentRefCount = (viola$lang$uint32 *)_this->$parent;
            (*parentRefCount)--;
        } else {
            /* message成员失去一个持有者：与构造中的retain成对
               （见.ai_changes/0.1/190）。直接调用string析构而不递减会使计数永不
               归零，message（含其data缓冲区）随异常一起泄漏。 */
            if (_this->message != NULL
                && viola$lang$refcount_dec(&_this->message->$refCount) == 0) {
                viola$lang$string$__del__$_0(_this->message, NULL);
            }
            /* 被抑制的异常链随本异常一同释放（见.ai_changes/0.1/196与229五.7）；
               listener原样传下去，链上用户子类的实际类型析构才得以执行
               （.ai_changes/0.1/247五·1） */
            viola$lang$exception$releaseSuppressedChain(_this, listener);
            free(_this);
        }
    }
}

/* 析构异常：Exception与各异常子类（见.ai_changes/0.1/227二.1）各自的入口，
   转发与清理都在exceptionDelete里。 */
void viola$lang$exception$Exception$__del__$_0(viola$lang$exception$Exception *_this,
                                               viola$threads$Listener *listener) {
    exceptionDelete(_this, listener, &viola$lang$exception$Exception$$vtable);
}
