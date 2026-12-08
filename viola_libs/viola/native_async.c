/* 本文件由build_tools/lib_tools/gen_async_wrappers.py生成，请勿手工修改。
 * 为原生（声明式）函数提供$async实现与相关的元组/数组结构体
 * （见.ai_changes/0.1/106）。含模块级函数与wrapper类类体内的方法
 * （viola.lang.string / viola.io.file / viola.os.Stat / viola.os.StatVFS，
 * 见.ai_changes/0.1/218二.4）。 */
#include "runtime.h"

#ifndef _VIOLA_ARRAY_T_viola$lang$float64$$array
#define _VIOLA_ARRAY_T_viola$lang$float64$$array
typedef struct viola$lang$float64$$array {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$float64* data;
	viola$lang$uint64 size;
} viola$lang$float64$$array;
#endif

#ifndef _VIOLA_ARRAY_T_viola$lang$string$$array
#define _VIOLA_ARRAY_T_viola$lang$string$$array
typedef struct viola$lang$string$$array {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$string ** data;
	viola$lang$uint64 size;
} viola$lang$string$$array;
#endif

#ifndef _VIOLA_ARRAY_T_viola$lang$uint16$$array
#define _VIOLA_ARRAY_T_viola$lang$uint16$$array
typedef struct viola$lang$uint16$$array {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint16* data;
	viola$lang$uint64 size;
} viola$lang$uint16$$array;
#endif

#ifndef _VIOLA_ARRAY_T_viola$lang$uint8$$array
#define _VIOLA_ARRAY_T_viola$lang$uint8$$array
typedef struct viola$lang$uint8$$array {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint8* data;
	viola$lang$uint64 size;
} viola$lang$uint8$$array;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$
#define _VIOLA_TUPLE_T_viola$collections$Tuple$
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);

} viola$collections$Tuple$;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$13$viola$io$file
#define _VIOLA_TUPLE_T_viola$collections$Tuple$13$viola$io$file
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$io$file *  $0;

} viola$collections$Tuple$13$viola$io$file;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$13$viola$io$file$16$viola$lang$int64
#define _VIOLA_TUPLE_T_viola$collections$Tuple$13$viola$io$file$16$viola$lang$int64
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$io$file *  $0;
	viola$lang$int64  $1;

} viola$collections$Tuple$13$viola$io$file$16$viola$lang$int64;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$13$viola$io$file$16$viola$lang$int64$16$viola$lang$int32
#define _VIOLA_TUPLE_T_viola$collections$Tuple$13$viola$io$file$16$viola$lang$int64$16$viola$lang$int32
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$io$file *  $0;
	viola$lang$int64  $1;
	viola$lang$int32  $2;

} viola$collections$Tuple$13$viola$io$file$16$viola$lang$int64$16$viola$lang$int32;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$13$viola$io$file$17$viola$lang$string
#define _VIOLA_TUPLE_T_viola$collections$Tuple$13$viola$io$file$17$viola$lang$string
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$io$file *  $0;
	viola$lang$string *  $1;

} viola$collections$Tuple$13$viola$io$file$17$viola$lang$string;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$13$viola$io$file$23$viola$lang$uint8$$array
#define _VIOLA_TUPLE_T_viola$collections$Tuple$13$viola$io$file$23$viola$lang$uint8$$array
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$io$file *  $0;
	viola$lang$uint8$$array *  $1;

} viola$collections$Tuple$13$viola$io$file$23$viola$lang$uint8$$array;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$13$viola$io$file$24$viola$lang$string$$array
#define _VIOLA_TUPLE_T_viola$collections$Tuple$13$viola$io$file$24$viola$lang$string$$array
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$io$file *  $0;
	viola$lang$string$$array *  $1;

} viola$collections$Tuple$13$viola$io$file$24$viola$lang$string$$array;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$13$viola$os$Stat
#define _VIOLA_TUPLE_T_viola$collections$Tuple$13$viola$os$Stat
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$os$Stat *  $0;

} viola$collections$Tuple$13$viola$os$Stat;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$14$viola$lang$ptr
#define _VIOLA_TUPLE_T_viola$collections$Tuple$14$viola$lang$ptr
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$ptr  $0;

} viola$collections$Tuple$14$viola$lang$ptr;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$15$viola$lang$bool
#define _VIOLA_TUPLE_T_viola$collections$Tuple$15$viola$lang$bool
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$bool  $0;

} viola$collections$Tuple$15$viola$lang$bool;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$15$viola$lang$int8
#define _VIOLA_TUPLE_T_viola$collections$Tuple$15$viola$lang$int8
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$int8  $0;

} viola$collections$Tuple$15$viola$lang$int8;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$15$viola$lang$int8$15$viola$lang$int8
#define _VIOLA_TUPLE_T_viola$collections$Tuple$15$viola$lang$int8$15$viola$lang$int8
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$int8  $0;
	viola$lang$int8  $1;

} viola$collections$Tuple$15$viola$lang$int8$15$viola$lang$int8;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$int16
#define _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$int16
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$int16  $0;

} viola$collections$Tuple$16$viola$lang$int16;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$int16$16$viola$lang$int16
#define _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$int16$16$viola$lang$int16
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$int16  $0;
	viola$lang$int16  $1;

} viola$collections$Tuple$16$viola$lang$int16$16$viola$lang$int16;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$int32
#define _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$int32
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$int32  $0;

} viola$collections$Tuple$16$viola$lang$int32;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$int32$16$viola$lang$int32
#define _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$int32$16$viola$lang$int32
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$int32  $0;
	viola$lang$int32  $1;

} viola$collections$Tuple$16$viola$lang$int32$16$viola$lang$int32;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$int32$16$viola$lang$int64
#define _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$int32$16$viola$lang$int64
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$int32  $0;
	viola$lang$int64  $1;

} viola$collections$Tuple$16$viola$lang$int32$16$viola$lang$int64;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$int32$16$viola$lang$int64$16$viola$lang$int32
#define _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$int32$16$viola$lang$int64$16$viola$lang$int32
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$int32  $0;
	viola$lang$int64  $1;
	viola$lang$int32  $2;

} viola$collections$Tuple$16$viola$lang$int32$16$viola$lang$int64$16$viola$lang$int32;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$int32$17$viola$lang$string
#define _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$int32$17$viola$lang$string
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$int32  $0;
	viola$lang$string *  $1;

} viola$collections$Tuple$16$viola$lang$int32$17$viola$lang$string;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$int32$17$viola$lang$uint32
#define _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$int32$17$viola$lang$uint32
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$int32  $0;
	viola$lang$uint32  $1;

} viola$collections$Tuple$16$viola$lang$int32$17$viola$lang$uint32;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$int32$17$viola$lang$uint32$17$viola$lang$uint32
#define _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$int32$17$viola$lang$uint32$17$viola$lang$uint32
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$int32  $0;
	viola$lang$uint32  $1;
	viola$lang$uint32  $2;

} viola$collections$Tuple$16$viola$lang$int32$17$viola$lang$uint32$17$viola$lang$uint32;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$int64
#define _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$int64
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$int64  $0;

} viola$collections$Tuple$16$viola$lang$int64;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$int64$16$viola$lang$int64
#define _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$int64$16$viola$lang$int64
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$int64  $0;
	viola$lang$int64  $1;

} viola$collections$Tuple$16$viola$lang$int64$16$viola$lang$int64;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$int64$16$viola$lang$uint8
#define _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$int64$16$viola$lang$uint8
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$int64  $0;
	viola$lang$uint8  $1;

} viola$collections$Tuple$16$viola$lang$int64$16$viola$lang$uint8;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$uint8
#define _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$uint8
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$uint8  $0;

} viola$collections$Tuple$16$viola$lang$uint8;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$uint8$16$viola$lang$uint8
#define _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$lang$uint8$16$viola$lang$uint8
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$uint8  $0;
	viola$lang$uint8  $1;

} viola$collections$Tuple$16$viola$lang$uint8$16$viola$lang$uint8;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$os$StatVFS
#define _VIOLA_TUPLE_T_viola$collections$Tuple$16$viola$os$StatVFS
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$os$StatVFS *  $0;

} viola$collections$Tuple$16$viola$os$StatVFS;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$object
#define _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$object
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$object *  $0;

} viola$collections$Tuple$17$viola$lang$object;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string
#define _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$string *  $0;

} viola$collections$Tuple$17$viola$lang$string;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$15$viola$lang$bool
#define _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$15$viola$lang$bool
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$string *  $0;
	viola$lang$bool  $1;

} viola$collections$Tuple$17$viola$lang$string$15$viola$lang$bool;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$16$viola$lang$int32
#define _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$16$viola$lang$int32
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$string *  $0;
	viola$lang$int32  $1;

} viola$collections$Tuple$17$viola$lang$string$16$viola$lang$int32;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$16$viola$lang$int64
#define _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$16$viola$lang$int64
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$string *  $0;
	viola$lang$int64  $1;

} viola$collections$Tuple$17$viola$lang$string$16$viola$lang$int64;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$16$viola$lang$int64$16$viola$lang$int64
#define _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$16$viola$lang$int64$16$viola$lang$int64
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$string *  $0;
	viola$lang$int64  $1;
	viola$lang$int64  $2;

} viola$collections$Tuple$17$viola$lang$string$16$viola$lang$int64$16$viola$lang$int64;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$16$viola$lang$slice
#define _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$16$viola$lang$slice
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$string *  $0;
	viola$lang$slice *  $1;

} viola$collections$Tuple$17$viola$lang$string$16$viola$lang$slice;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$16$viola$lang$uint8
#define _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$16$viola$lang$uint8
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$string *  $0;
	viola$lang$uint8  $1;

} viola$collections$Tuple$17$viola$lang$string$16$viola$lang$uint8;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string
#define _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$string *  $0;
	viola$lang$string *  $1;

} viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string$15$viola$lang$bool
#define _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string$15$viola$lang$bool
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$string *  $0;
	viola$lang$string *  $1;
	viola$lang$bool  $2;

} viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string$15$viola$lang$bool;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string$17$viola$lang$string
#define _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string$17$viola$lang$string
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$string *  $0;
	viola$lang$string *  $1;
	viola$lang$string *  $2;

} viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string$17$viola$lang$string;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string$17$viola$lang$string$17$viola$lang$uint32
#define _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string$17$viola$lang$string$17$viola$lang$uint32
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$string *  $0;
	viola$lang$string *  $1;
	viola$lang$string *  $2;
	viola$lang$uint32  $3;

} viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string$17$viola$lang$string$17$viola$lang$uint32;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string$17$viola$lang$uint64
#define _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string$17$viola$lang$uint64
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$string *  $0;
	viola$lang$string *  $1;
	viola$lang$uint64  $2;

} viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string$17$viola$lang$uint64;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint32
#define _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint32
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$string *  $0;
	viola$lang$uint32  $1;

} viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint32;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint32$17$viola$lang$string
#define _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint32$17$viola$lang$string
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$string *  $0;
	viola$lang$uint32  $1;
	viola$lang$string *  $2;

} viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint32$17$viola$lang$string;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint32$17$viola$lang$uint32
#define _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint32$17$viola$lang$uint32
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$string *  $0;
	viola$lang$uint32  $1;
	viola$lang$uint32  $2;

} viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint32$17$viola$lang$uint32;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint64
#define _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint64
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$string *  $0;
	viola$lang$uint64  $1;

} viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint64;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$24$viola$lang$string$$array
#define _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$string$24$viola$lang$string$$array
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$string *  $0;
	viola$lang$string$$array *  $1;

} viola$collections$Tuple$17$viola$lang$string$24$viola$lang$string$$array;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$uint16
#define _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$uint16
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$uint16  $0;

} viola$collections$Tuple$17$viola$lang$uint16;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$uint16$17$viola$lang$uint16
#define _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$uint16$17$viola$lang$uint16
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$uint16  $0;
	viola$lang$uint16  $1;

} viola$collections$Tuple$17$viola$lang$uint16$17$viola$lang$uint16;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$uint32
#define _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$uint32
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$uint32  $0;

} viola$collections$Tuple$17$viola$lang$uint32;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$uint32$17$viola$lang$uint32
#define _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$uint32$17$viola$lang$uint32
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$uint32  $0;
	viola$lang$uint32  $1;

} viola$collections$Tuple$17$viola$lang$uint32$17$viola$lang$uint32;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$uint64
#define _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$uint64
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$uint64  $0;

} viola$collections$Tuple$17$viola$lang$uint64;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$uint64$17$viola$lang$uint64
#define _VIOLA_TUPLE_T_viola$collections$Tuple$17$viola$lang$uint64$17$viola$lang$uint64
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$uint64  $0;
	viola$lang$uint64  $1;

} viola$collections$Tuple$17$viola$lang$uint64$17$viola$lang$uint64;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$18$viola$lang$float32
#define _VIOLA_TUPLE_T_viola$collections$Tuple$18$viola$lang$float32
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$float32  $0;

} viola$collections$Tuple$18$viola$lang$float32;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$18$viola$lang$float32$18$viola$lang$float32
#define _VIOLA_TUPLE_T_viola$collections$Tuple$18$viola$lang$float32$18$viola$lang$float32
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$float32  $0;
	viola$lang$float32  $1;

} viola$collections$Tuple$18$viola$lang$float32$18$viola$lang$float32;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$18$viola$lang$float64
#define _VIOLA_TUPLE_T_viola$collections$Tuple$18$viola$lang$float64
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$float64  $0;

} viola$collections$Tuple$18$viola$lang$float64;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$18$viola$lang$float64$16$viola$lang$int32
#define _VIOLA_TUPLE_T_viola$collections$Tuple$18$viola$lang$float64$16$viola$lang$int32
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$float64  $0;
	viola$lang$int32  $1;

} viola$collections$Tuple$18$viola$lang$float64$16$viola$lang$int32;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$18$viola$lang$float64$18$viola$lang$float64
#define _VIOLA_TUPLE_T_viola$collections$Tuple$18$viola$lang$float64$18$viola$lang$float64
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$float64  $0;
	viola$lang$float64  $1;

} viola$collections$Tuple$18$viola$lang$float64$18$viola$lang$float64;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$18$viola$lang$float64$18$viola$lang$float64$18$viola$lang$float64$18$viola$lang$float64
#define _VIOLA_TUPLE_T_viola$collections$Tuple$18$viola$lang$float64$18$viola$lang$float64$18$viola$lang$float64$18$viola$lang$float64
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$float64  $0;
	viola$lang$float64  $1;
	viola$lang$float64  $2;
	viola$lang$float64  $3;

} viola$collections$Tuple$18$viola$lang$float64$18$viola$lang$float64$18$viola$lang$float64$18$viola$lang$float64;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$23$viola$lang$uint8$$array
#define _VIOLA_TUPLE_T_viola$collections$Tuple$23$viola$lang$uint8$$array
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$uint8$$array *  $0;

} viola$collections$Tuple$23$viola$lang$uint8$$array;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$23$viola$lang$uint8$$array$17$viola$lang$string
#define _VIOLA_TUPLE_T_viola$collections$Tuple$23$viola$lang$uint8$$array$17$viola$lang$string
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$uint8$$array *  $0;
	viola$lang$string *  $1;

} viola$collections$Tuple$23$viola$lang$uint8$$array$17$viola$lang$string;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$24$viola$lang$string$$array
#define _VIOLA_TUPLE_T_viola$collections$Tuple$24$viola$lang$string$$array
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$string$$array *  $0;

} viola$collections$Tuple$24$viola$lang$string$$array;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$24$viola$lang$string$$array$24$viola$lang$string$$array$23$viola$lang$uint8$$array
#define _VIOLA_TUPLE_T_viola$collections$Tuple$24$viola$lang$string$$array$24$viola$lang$string$$array$23$viola$lang$uint8$$array
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$string$$array *  $0;
	viola$lang$string$$array *  $1;
	viola$lang$uint8$$array *  $2;

} viola$collections$Tuple$24$viola$lang$string$$array$24$viola$lang$string$$array$23$viola$lang$uint8$$array;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$24$viola$lang$uint16$$array
#define _VIOLA_TUPLE_T_viola$collections$Tuple$24$viola$lang$uint16$$array
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$uint16$$array *  $0;

} viola$collections$Tuple$24$viola$lang$uint16$$array;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$25$viola$lang$float64$$array
#define _VIOLA_TUPLE_T_viola$collections$Tuple$25$viola$lang$float64$$array
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$float64$$array *  $0;

} viola$collections$Tuple$25$viola$lang$float64$$array;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$25$viola$lang$float64$$array$25$viola$lang$float64$$array
#define _VIOLA_TUPLE_T_viola$collections$Tuple$25$viola$lang$float64$$array$25$viola$lang$float64$$array
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$float64$$array *  $0;
	viola$lang$float64$$array *  $1;

} viola$collections$Tuple$25$viola$lang$float64$$array$25$viola$lang$float64$$array;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$28$viola$lang$exception$OSError
#define _VIOLA_TUPLE_T_viola$collections$Tuple$28$viola$lang$exception$OSError
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$exception$OSError *  $0;

} viola$collections$Tuple$28$viola$lang$exception$OSError;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$30$viola$lang$exception$Exception
#define _VIOLA_TUPLE_T_viola$collections$Tuple$30$viola$lang$exception$Exception
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$exception$Exception *  $0;

} viola$collections$Tuple$30$viola$lang$exception$Exception;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$30$viola$lang$exception$TypeError
#define _VIOLA_TUPLE_T_viola$collections$Tuple$30$viola$lang$exception$TypeError
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$exception$TypeError *  $0;

} viola$collections$Tuple$30$viola$lang$exception$TypeError;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$31$viola$lang$exception$IndexError
#define _VIOLA_TUPLE_T_viola$collections$Tuple$31$viola$lang$exception$IndexError
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$exception$IndexError *  $0;

} viola$collections$Tuple$31$viola$lang$exception$IndexError;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$31$viola$lang$exception$ValueError
#define _VIOLA_TUPLE_T_viola$collections$Tuple$31$viola$lang$exception$ValueError
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$exception$ValueError *  $0;

} viola$collections$Tuple$31$viola$lang$exception$ValueError;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$32$viola$lang$exception$LookupError
#define _VIOLA_TUPLE_T_viola$collections$Tuple$32$viola$lang$exception$LookupError
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$exception$LookupError *  $0;

} viola$collections$Tuple$32$viola$lang$exception$LookupError;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$33$viola$lang$exception$UnicodeError
#define _VIOLA_TUPLE_T_viola$collections$Tuple$33$viola$lang$exception$UnicodeError
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$exception$UnicodeError *  $0;

} viola$collections$Tuple$33$viola$lang$exception$UnicodeError;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$36$viola$lang$exception$FileExistsError
#define _VIOLA_TUPLE_T_viola$collections$Tuple$36$viola$lang$exception$FileExistsError
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$exception$FileExistsError *  $0;

} viola$collections$Tuple$36$viola$lang$exception$FileExistsError;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$36$viola$lang$exception$PermissionError
#define _VIOLA_TUPLE_T_viola$collections$Tuple$36$viola$lang$exception$PermissionError
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$exception$PermissionError *  $0;

} viola$collections$Tuple$36$viola$lang$exception$PermissionError;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$38$viola$lang$exception$FileNotFoundError
#define _VIOLA_TUPLE_T_viola$collections$Tuple$38$viola$lang$exception$FileNotFoundError
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$exception$FileNotFoundError *  $0;

} viola$collections$Tuple$38$viola$lang$exception$FileNotFoundError;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$38$viola$lang$exception$IsADirectoryError
#define _VIOLA_TUPLE_T_viola$collections$Tuple$38$viola$lang$exception$IsADirectoryError
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$exception$IsADirectoryError *  $0;

} viola$collections$Tuple$38$viola$lang$exception$IsADirectoryError;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$39$viola$lang$exception$NotADirectoryError
#define _VIOLA_TUPLE_T_viola$collections$Tuple$39$viola$lang$exception$NotADirectoryError
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$exception$NotADirectoryError *  $0;

} viola$collections$Tuple$39$viola$lang$exception$NotADirectoryError;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$39$viola$lang$exception$UnicodeDecodeError
#define _VIOLA_TUPLE_T_viola$collections$Tuple$39$viola$lang$exception$UnicodeDecodeError
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$exception$UnicodeDecodeError *  $0;

} viola$collections$Tuple$39$viola$lang$exception$UnicodeDecodeError;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$39$viola$lang$exception$UnicodeEncodeError
#define _VIOLA_TUPLE_T_viola$collections$Tuple$39$viola$lang$exception$UnicodeEncodeError
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$exception$UnicodeEncodeError *  $0;

} viola$collections$Tuple$39$viola$lang$exception$UnicodeEncodeError;
#endif

#ifndef _VIOLA_TUPLE_T_viola$collections$Tuple$41$viola$lang$exception$UnsupportedOperation
#define _VIOLA_TUPLE_T_viola$collections$Tuple$41$viola$lang$exception$UnsupportedOperation
typedef struct {
	viola$lang$atomic_uint32 $refCount;
	viola$lang$ptr $parent;
	viola$lang$ptr $$vtable;
	viola$lang$uint64 size;
	void (*$del)(void *_this, viola$threads$Listener *listener);
	viola$lang$exception$UnsupportedOperation *  $0;

} viola$collections$Tuple$41$viola$lang$exception$UnsupportedOperation;
#endif

/* 同步函数原型 */
void viola$math$sqrt(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$sin(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$cos(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$tan(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$asin(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$acos(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$atan(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$sinh(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$cosh(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$tanh(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$exp(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$log(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$log10(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$log2(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$fabs(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$floor(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$ceil(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$round(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$trunc(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$pow(viola$lang$float64 x, viola$lang$float64 y, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$atan2(viola$lang$float64 x, viola$lang$float64 y, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$fmod(viola$lang$float64 x, viola$lang$float64 y, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$min(viola$lang$float64 x, viola$lang$float64 y, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$max(viola$lang$float64 x, viola$lang$float64 y, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$min$_1(viola$lang$float32 x, viola$lang$float32 y, viola$lang$float32 * result, viola$threads$Listener *listener);
void viola$math$max$_1(viola$lang$float32 x, viola$lang$float32 y, viola$lang$float32 * result, viola$threads$Listener *listener);
void viola$math$min$_2(viola$lang$int64 x, viola$lang$int64 y, viola$lang$int64 * result, viola$threads$Listener *listener);
void viola$math$max$_2(viola$lang$int64 x, viola$lang$int64 y, viola$lang$int64 * result, viola$threads$Listener *listener);
void viola$math$min$_3(viola$lang$uint64 x, viola$lang$uint64 y, viola$lang$uint64 * result, viola$threads$Listener *listener);
void viola$math$max$_3(viola$lang$uint64 x, viola$lang$uint64 y, viola$lang$uint64 * result, viola$threads$Listener *listener);
void viola$math$min$_4(viola$lang$int32 x, viola$lang$int32 y, viola$lang$int32 * result, viola$threads$Listener *listener);
void viola$math$max$_4(viola$lang$int32 x, viola$lang$int32 y, viola$lang$int32 * result, viola$threads$Listener *listener);
void viola$math$min$_5(viola$lang$uint32 x, viola$lang$uint32 y, viola$lang$uint32 * result, viola$threads$Listener *listener);
void viola$math$max$_5(viola$lang$uint32 x, viola$lang$uint32 y, viola$lang$uint32 * result, viola$threads$Listener *listener);
void viola$math$min$_6(viola$lang$int16 x, viola$lang$int16 y, viola$lang$int16 * result, viola$threads$Listener *listener);
void viola$math$max$_6(viola$lang$int16 x, viola$lang$int16 y, viola$lang$int16 * result, viola$threads$Listener *listener);
void viola$math$min$_7(viola$lang$uint16 x, viola$lang$uint16 y, viola$lang$uint16 * result, viola$threads$Listener *listener);
void viola$math$max$_7(viola$lang$uint16 x, viola$lang$uint16 y, viola$lang$uint16 * result, viola$threads$Listener *listener);
void viola$math$min$_8(viola$lang$int8 x, viola$lang$int8 y, viola$lang$int8 * result, viola$threads$Listener *listener);
void viola$math$max$_8(viola$lang$int8 x, viola$lang$int8 y, viola$lang$int8 * result, viola$threads$Listener *listener);
void viola$math$min$_9(viola$lang$uint8 x, viola$lang$uint8 y, viola$lang$uint8 * result, viola$threads$Listener *listener);
void viola$math$max$_9(viola$lang$uint8 x, viola$lang$uint8 y, viola$lang$uint8 * result, viola$threads$Listener *listener);
void viola$math$asinh(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$acosh(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$atanh(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$radians(viola$lang$float64 degrees, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$degrees(viola$lang$float64 radians, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$log1p(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$log$_1(viola$lang$float64 x, viola$lang$float64 base, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$erf(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$erfc(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$gamma(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$lgamma(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$factorial(viola$lang$uint32 n, viola$lang$uint64 * result, viola$threads$Listener *listener);
void viola$math$frexp(viola$lang$float64 x, viola$lang$float64 * mantissa, viola$lang$int32 * exp, viola$threads$Listener *listener);
void viola$math$ldexp(viola$lang$float64 x, viola$lang$int32 exp, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$gcd(viola$lang$int64 a, viola$lang$int64 b, viola$lang$int64 * result, viola$threads$Listener *listener);
void viola$math$lcm(viola$lang$int64 a, viola$lang$int64 b, viola$lang$int64 * result, viola$threads$Listener *listener);
void viola$math$perm(viola$lang$uint32 n, viola$lang$uint32 k, viola$lang$uint64 * result, viola$threads$Listener *listener);
void viola$math$comb(viola$lang$uint32 n, viola$lang$uint32 k, viola$lang$uint64 * result, viola$threads$Listener *listener);
void viola$math$hypot(viola$lang$float64$$array * a, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$dist(viola$lang$float64$$array * a, viola$lang$float64$$array * b, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$modf(viola$lang$float64 x, viola$lang$float64 * fractional, viola$lang$float64 * integer, viola$threads$Listener *listener);
void viola$math$remainder(viola$lang$float64 x, viola$lang$float64 y, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$isfinite(viola$lang$float64 x, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$math$isinf(viola$lang$float64 x, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$math$isnan(viola$lang$float64 x, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$math$isclose(viola$lang$float64 a, viola$lang$float64 b, viola$lang$float64 rel_tol, viola$lang$float64 abs_tol, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$math$isqrt(viola$lang$int64 n, viola$lang$uint64 * result, viola$threads$Listener *listener);
void viola$math$exp2(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$copysign(viola$lang$float64 x, viola$lang$float64 y, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$fsum(viola$lang$float64$$array * a, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$cbrt(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$expm1(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$nextafter(viola$lang$float64 x, viola$lang$float64 toward, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$math$ulp(viola$lang$float64 x, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$stat$S_ISBLK(viola$lang$uint32 mode, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$stat$S_ISCHR(viola$lang$uint32 mode, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$stat$S_ISDIR(viola$lang$uint32 mode, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$stat$S_ISFIFO(viola$lang$uint32 mode, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$stat$S_ISLNK(viola$lang$uint32 mode, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$stat$S_ISREG(viola$lang$uint32 mode, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$stat$S_ISSOCK(viola$lang$uint32 mode, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$stat$filemode(viola$lang$uint32 mode, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$threads$addThread(viola$lang$uint32 num, viola$threads$Listener *listener);
void viola$threads$delThread(viola$lang$uint32 num, viola$threads$Listener *listener);
void viola$threads$getThreadsNum(viola$lang$uint32 * result, viola$threads$Listener *listener);
void viola$threads$getExpectedThreadsNum(viola$lang$uint32 * result, viola$threads$Listener *listener);
void viola$threads$setThreadsNum(viola$lang$uint32 num, viola$threads$Listener *listener);
void viola$lang$del(viola$lang$object * _this, viola$threads$Listener *listener);
void viola$lang$string$__new__$_0(viola$lang$ptr data, viola$lang$string ** _this, viola$threads$Listener *listener);
void viola$lang$string$__add__$_0(viola$lang$string * _this, viola$lang$string * s, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$__eq__$_0(viola$lang$string * _this, viola$lang$string * s, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$lang$string$__ge__$_0(viola$lang$string * _this, viola$lang$string * s, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$lang$string$__getitem__$_0(viola$lang$string * _this, viola$lang$int64 index, viola$lang$string ** ch, viola$threads$Listener *listener);
void viola$lang$string$__getitem__$_1(viola$lang$string * _this, viola$lang$slice * s, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$__gt__$_0(viola$lang$string * _this, viola$lang$string * s, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$lang$string$__le__$_0(viola$lang$string * _this, viola$lang$string * s, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$lang$string$__lt__$_0(viola$lang$string * _this, viola$lang$string * s, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$lang$string$__mul__$_0(viola$lang$string * _this, viola$lang$uint64 times, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$__ne__$_0(viola$lang$string * _this, viola$lang$string * s, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$lang$string$__rmul__$_0(viola$lang$string * _this, viola$lang$uint64 times, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$concat$_0(viola$lang$string * _this, viola$lang$string * s, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$endswith$_0(viola$lang$string * _this, viola$lang$string * s, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$lang$string$endsWith$_0(viola$lang$string * _this, viola$lang$string * s, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$lang$string$isascii$_0(viola$lang$string * _this, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$lang$string$join$_0(viola$lang$string * _this, viola$lang$string$$array * s, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$length$_0(viola$lang$string * _this, viola$lang$uint64 * result, viola$threads$Listener *listener);
void viola$lang$string$lower$_0(viola$lang$string * _this, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$replace$_0(viola$lang$string * _this, viola$lang$string * old, viola$lang$string * new, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$repeat$_0(viola$lang$string * _this, viola$lang$uint64 times, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$rsplit$_0(viola$lang$string * _this, viola$lang$string * s, viola$lang$string$$array ** results, viola$threads$Listener *listener);
void viola$lang$string$rsplit$_1(viola$lang$string * _this, viola$lang$string * s, viola$lang$uint64 maxsplit, viola$lang$string$$array ** results, viola$threads$Listener *listener);
void viola$lang$string$slice$_0(viola$lang$string * _this, viola$lang$int64 start, viola$lang$int64 end, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$split$_0(viola$lang$string * _this, viola$lang$string * s, viola$lang$string$$array ** results, viola$threads$Listener *listener);
void viola$lang$string$split$_1(viola$lang$string * _this, viola$lang$string * s, viola$lang$uint64 maxsplit, viola$lang$string$$array ** results, viola$threads$Listener *listener);
void viola$lang$string$startswith$_0(viola$lang$string * _this, viola$lang$string * s, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$lang$string$startsWith$_0(viola$lang$string * _this, viola$lang$string * s, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$lang$string$unicode$_0(viola$lang$string * _this, viola$lang$uint16$$array ** result, viola$threads$Listener *listener);
void viola$lang$string$upper$_0(viola$lang$string * _this, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$count$_0(viola$lang$string * _this, viola$lang$string * sub, viola$lang$uint32 * result, viola$threads$Listener *listener);
void viola$lang$string$find$_0(viola$lang$string * _this, viola$lang$string * sub, viola$lang$uint32 * result, viola$threads$Listener *listener);
void viola$lang$string$rfind$_0(viola$lang$string * _this, viola$lang$string * sub, viola$lang$uint32 * result, viola$threads$Listener *listener);
void viola$lang$string$index$_0(viola$lang$string * _this, viola$lang$string * sub, viola$lang$uint32 * result, viola$threads$Listener *listener);
void viola$lang$string$rindex$_0(viola$lang$string * _this, viola$lang$string * sub, viola$lang$uint32 * result, viola$threads$Listener *listener);
void viola$lang$string$float$_0(viola$lang$string * _this, viola$lang$float64 * result, viola$threads$Listener *listener);
void viola$lang$string$int$_0(viola$lang$string * _this, viola$lang$int64 * result, viola$threads$Listener *listener);
void viola$lang$string$int$_1(viola$lang$string * _this, viola$lang$uint8 base, viola$lang$int64 * result, viola$threads$Listener *listener);
void viola$lang$string$fromInt$_0(viola$lang$int64 value, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$fromInt$_1(viola$lang$int64 value, viola$lang$uint8 base, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$fromFloat$_0(viola$lang$float64 value, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$_int32ToString$_0(viola$lang$int32 value, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$_int64ToString$_0(viola$lang$int64 value, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$_uint32ToString$_0(viola$lang$uint32 value, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$_uint64ToString$_0(viola$lang$uint64 value, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$_float64ToString$_0(viola$lang$float64 value, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$_boolToString$_0(viola$lang$bool value, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$_stringToString$_0(viola$lang$string * value, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$isalnum$_0(viola$lang$string * _this, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$lang$string$isalpha$_0(viola$lang$string * _this, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$lang$string$isdecimal$_0(viola$lang$string * _this, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$lang$string$isdigit$_0(viola$lang$string * _this, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$lang$string$isidentifier$_0(viola$lang$string * _this, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$lang$string$islower$_0(viola$lang$string * _this, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$lang$string$isnumeric$_0(viola$lang$string * _this, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$lang$string$isprintable$_0(viola$lang$string * _this, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$lang$string$isspace$_0(viola$lang$string * _this, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$lang$string$isupper$_0(viola$lang$string * _this, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$lang$string$ljust$_0(viola$lang$string * _this, viola$lang$uint32 length, viola$lang$string * fillChar, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$lstrip$_0(viola$lang$string * _this, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$lstrip$_1(viola$lang$string * _this, viola$lang$string * toRemove, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$rjust$_0(viola$lang$string * _this, viola$lang$uint32 length, viola$lang$string * fillChar, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$rstrip$_0(viola$lang$string * _this, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$rstrip$_1(viola$lang$string * _this, viola$lang$string * toRemove, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$strip$_0(viola$lang$string * _this, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$strip$_1(viola$lang$string * _this, viola$lang$string * toRemove, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$swapcase$_0(viola$lang$string * _this, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$zfill$_0(viola$lang$string * _this, viola$lang$uint32 length, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$replace$_1(viola$lang$string * _this, viola$lang$string * oldSub, viola$lang$string * newSub, viola$lang$uint32 count, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$_objectToString$_0(viola$lang$ptr value, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$removeprefix$_0(viola$lang$string * _this, viola$lang$string * prefix, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$removesuffix$_0(viola$lang$string * _this, viola$lang$string * suffix, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$encode$_0(viola$lang$string * _this, viola$lang$uint8$$array ** result, viola$threads$Listener *listener);
void viola$lang$string$encode$_1(viola$lang$string * _this, viola$lang$string * encoding, viola$lang$uint8$$array ** result, viola$threads$Listener *listener);
void viola$lang$string$decode$_0(viola$lang$uint8$$array * data, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$decode$_1(viola$lang$uint8$$array * data, viola$lang$string * encoding, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$capitalize$_0(viola$lang$string * _this, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$title$_0(viola$lang$string * _this, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$center$_0(viola$lang$string * _this, viola$lang$uint32 width, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$center$_1(viola$lang$string * _this, viola$lang$uint32 width, viola$lang$string * fillChar, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$casefold$_0(viola$lang$string * _this, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$string$partition$_0(viola$lang$string * _this, viola$lang$string * sep, viola$lang$string ** before, viola$lang$string ** middle, viola$lang$string ** after, viola$threads$Listener *listener);
void viola$lang$string$rpartition$_0(viola$lang$string * _this, viola$lang$string * sep, viola$lang$string ** before, viola$lang$string ** middle, viola$lang$string ** after, viola$threads$Listener *listener);
void viola$lang$string$__del__$_0(viola$lang$string * _this, viola$threads$Listener *listener);
void viola$io$print$print(viola$lang$string * text, viola$threads$Listener *listener);
void viola$io$print$perror(viola$lang$string * text, viola$threads$Listener *listener);
void viola$io$print$input(viola$lang$string ** result, viola$threads$Listener *listener);
void viola$io$file$open(viola$lang$string * path, viola$lang$string * mode, viola$lang$string * encoding, viola$io$file ** f, viola$threads$Listener *listener);
void viola$io$file$read(viola$io$file * f, viola$lang$int64 length, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$io$file$readWithCount(viola$io$file * f, viola$lang$int64 length, viola$lang$string ** result, viola$lang$int64 * count, viola$threads$Listener *listener);
void viola$io$file$readBytes(viola$io$file * f, viola$lang$int64 length, viola$lang$uint8$$array ** result, viola$threads$Listener *listener);
void viola$io$file$write(viola$io$file * f, viola$lang$string * content, viola$threads$Listener *listener);
void viola$io$file$writeBytes(viola$io$file * f, viola$lang$uint8$$array * content, viola$threads$Listener *listener);
void viola$io$file$__new__$_0(viola$lang$string * path, viola$lang$string * mode, viola$lang$string * encoding, viola$io$file ** _this, viola$threads$Listener *listener);
void viola$io$file$close$_0(viola$io$file * _this, viola$threads$Listener *listener);
void viola$io$file$flush$_0(viola$io$file * _this, viola$threads$Listener *listener);
void viola$io$file$seek$_0(viola$io$file * _this, viola$lang$int64 offset, viola$threads$Listener *listener);
void viola$io$file$seek$_1(viola$io$file * _this, viola$lang$int64 offset, viola$lang$int32 whence, viola$threads$Listener *listener);
void viola$io$file$tell$_0(viola$io$file * _this, viola$lang$int64 * result, viola$threads$Listener *listener);
void viola$io$file$truncate$_0(viola$io$file * _this, viola$lang$int64 * result, viola$threads$Listener *listener);
void viola$io$file$truncate$_1(viola$io$file * _this, viola$lang$int64 size, viola$lang$int64 * result, viola$threads$Listener *listener);
void viola$io$file$fileno$_0(viola$io$file * _this, viola$lang$int32 * result, viola$threads$Listener *listener);
void viola$io$file$readline$_0(viola$io$file * _this, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$io$file$readline$_1(viola$io$file * _this, viola$lang$int64 size, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$io$file$readlines$_0(viola$io$file * _this, viola$lang$string$$array ** result, viola$threads$Listener *listener);
void viola$io$file$writelines$_0(viola$io$file * _this, viola$lang$string$$array * lines, viola$threads$Listener *listener);
void viola$io$file$__del__$_0(viola$io$file * _this, viola$threads$Listener *listener);
void viola$os$environGet(viola$lang$string * name, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$os$environHas(viola$lang$string * name, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$os$environSet(viola$lang$string * name, viola$lang$string * value, viola$threads$Listener *listener);
void viola$os$environUnset(viola$lang$string * name, viola$threads$Listener *listener);
void viola$os$environKeys(viola$lang$string$$array ** result, viola$threads$Listener *listener);
void viola$os$access(viola$lang$string * path, viola$lang$uint32 mode, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$os$chdir(viola$lang$string * path, viola$threads$Listener *listener);
void viola$os$chflags(viola$lang$string * path, viola$lang$uint32 flags, viola$threads$Listener *listener);
void viola$os$chmod(viola$lang$string * path, viola$lang$uint32 mode, viola$threads$Listener *listener);
void viola$os$chown(viola$lang$string * path, viola$lang$uint32 uid, viola$lang$uint32 gid, viola$threads$Listener *listener);
void viola$os$chroot(viola$lang$string * path, viola$threads$Listener *listener);
void viola$os$close(viola$lang$int32 fd, viola$threads$Listener *listener);
void viola$os$closerange(viola$lang$int32 fd1, viola$lang$int32 fd2, viola$threads$Listener *listener);
void viola$os$cpu_count(viola$lang$int64 * result, viola$threads$Listener *listener);
void viola$os$dup(viola$lang$int32 fd, viola$lang$int32 * result, viola$threads$Listener *listener);
void viola$os$dup2(viola$lang$int32 fd1, viola$lang$int32 fd2, viola$lang$int32 * result, viola$threads$Listener *listener);
void viola$os$fchdir(viola$lang$int32 fd, viola$threads$Listener *listener);
void viola$os$fchmod(viola$lang$int32 fd, viola$lang$uint32 mode, viola$threads$Listener *listener);
void viola$os$fchown(viola$lang$int32 fd, viola$lang$uint32 uid, viola$lang$uint32 gid, viola$threads$Listener *listener);
void viola$os$fdatasync(viola$lang$int32 fd, viola$threads$Listener *listener);
void viola$os$fdopen(viola$lang$int32 fd, viola$lang$string * mode, viola$io$file ** result, viola$threads$Listener *listener);
void viola$os$fpathconf(viola$lang$int32 fd, viola$lang$int32 name, viola$lang$int32 * result, viola$threads$Listener *listener);
void viola$os$fstat(viola$lang$int32 fd, viola$os$Stat ** result, viola$threads$Listener *listener);
void viola$os$ftruncate(viola$lang$int32 fd, viola$lang$int64 size, viola$threads$Listener *listener);
void viola$os$getcwd(viola$lang$string ** result, viola$threads$Listener *listener);
void viola$os$getcwdb(viola$lang$string ** result, viola$threads$Listener *listener);
void viola$os$getgid(viola$lang$uint32 * result, viola$threads$Listener *listener);
void viola$os$getpid(viola$lang$int64 * result, viola$threads$Listener *listener);
void viola$os$getuid(viola$lang$uint32 * result, viola$threads$Listener *listener);
void viola$os$isatty(viola$lang$int32 fd, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$os$lchflags(viola$lang$string * path, viola$lang$uint32 flags, viola$threads$Listener *listener);
void viola$os$lchmod(viola$lang$string * path, viola$lang$uint32 mode, viola$threads$Listener *listener);
void viola$os$lchown(viola$lang$string * path, viola$lang$uint32 uid, viola$lang$uint32 gid, viola$threads$Listener *listener);
void viola$os$link(viola$lang$string * path, viola$lang$string * newPath, viola$threads$Listener *listener);
void viola$os$listdir(viola$lang$string * path, viola$lang$string$$array ** result, viola$threads$Listener *listener);
void viola$os$scandirNative(viola$lang$string * path, viola$lang$string$$array ** names, viola$lang$string$$array ** paths, viola$lang$uint8$$array ** kinds, viola$threads$Listener *listener);
void viola$os$lseek(viola$lang$int32 fd, viola$lang$int64 offset, viola$lang$int32 whence, viola$lang$int64 * result, viola$threads$Listener *listener);
void viola$os$lstat(viola$lang$string * path, viola$os$Stat ** result, viola$threads$Listener *listener);
void viola$os$major(viola$lang$uint32 dev, viola$lang$uint32 * result, viola$threads$Listener *listener);
void viola$os$makedev(viola$lang$uint32 major, viola$lang$uint32 minor, viola$lang$uint32 * result, viola$threads$Listener *listener);
void viola$os$makedirs(viola$lang$string * path, viola$lang$uint32 mode, viola$threads$Listener *listener);
void viola$os$minor(viola$lang$uint32 dev, viola$lang$uint32 * result, viola$threads$Listener *listener);
void viola$os$mkdir(viola$lang$string * path, viola$lang$uint32 mode, viola$threads$Listener *listener);
void viola$os$mkfifo(viola$lang$string * path, viola$lang$uint32 mode, viola$threads$Listener *listener);
void viola$os$mknod(viola$lang$string * path, viola$lang$uint32 mode, viola$lang$uint32 dev, viola$threads$Listener *listener);
void viola$os$open(viola$lang$string * path, viola$lang$uint32 flags, viola$lang$uint32 mode, viola$lang$int32 * fd, viola$threads$Listener *listener);
void viola$os$openpty(viola$lang$int32 * result, viola$threads$Listener *listener);
void viola$os$pathconf(viola$lang$string * path, viola$lang$int32 name, viola$lang$int32 * result, viola$threads$Listener *listener);
void viola$os$pipe(viola$lang$int32 * readFd, viola$lang$int32 * writeFd, viola$threads$Listener *listener);
void viola$os$popen(viola$lang$string * command, viola$lang$string * mode, viola$io$file ** result, viola$threads$Listener *listener);
void viola$os$read(viola$lang$int32 fd, viola$lang$uint32 nbyte, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$os$readlink(viola$lang$string * path, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$os$remove(viola$lang$string * path, viola$threads$Listener *listener);
void viola$os$removedirs(viola$lang$string * path, viola$threads$Listener *listener);
void viola$os$rename(viola$lang$string * oldPath, viola$lang$string * newPath, viola$threads$Listener *listener);
void viola$os$renames(viola$lang$string * oldPath, viola$lang$string * newPath, viola$threads$Listener *listener);
void viola$os$replace(viola$lang$string * oldPath, viola$lang$string * newPath, viola$threads$Listener *listener);
void viola$os$rmdir(viola$lang$string * path, viola$threads$Listener *listener);
void viola$os$rmtree(viola$lang$string * path, viola$lang$bool ignore_errors, viola$threads$Listener *listener);
void viola$os$stat(viola$lang$string * path, viola$os$Stat ** result, viola$threads$Listener *listener);
void viola$os$stat_float_times(viola$lang$bool useFloat, viola$threads$Listener *listener);
void viola$os$statvfs(viola$lang$string * path, viola$os$StatVFS ** result, viola$threads$Listener *listener);
void viola$os$symlink(viola$lang$string * src, viola$lang$string * dst, viola$lang$bool target_is_directory, viola$threads$Listener *listener);
void viola$os$tcgetpgrp(viola$lang$int32 fd, viola$lang$int32 * result, viola$threads$Listener *listener);
void viola$os$tcsetpgrp(viola$lang$int32 fd, viola$lang$int32 pgid, viola$threads$Listener *listener);
void viola$os$truncate(viola$lang$string * path, viola$lang$int64 length, viola$threads$Listener *listener);
void viola$os$ttyname(viola$lang$int32 fd, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$os$unlink(viola$lang$string * path, viola$threads$Listener *listener);
void viola$os$utime(viola$lang$string * path, viola$lang$uint32 atime, viola$lang$uint32 mtime, viola$threads$Listener *listener);
void viola$os$write(viola$lang$int32 fd, viola$lang$string * data, viola$lang$uint32 * result, viola$threads$Listener *listener);
void viola$os$sleep(viola$lang$uint64 milliseconds, viola$threads$Listener *listener);
void viola$os$exit(viola$lang$int32 code, viola$threads$Listener *listener);
void viola$os$getEnv(viola$lang$string * name, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$os$time(viola$lang$uint64 * result, viola$threads$Listener *listener);
void viola$os$system(viola$lang$string * command, viola$lang$int32 * result, viola$threads$Listener *listener);
void viola$os$Stat$__del__$_0(viola$os$Stat * _this, viola$threads$Listener *listener);
void viola$os$StatVFS$__del__$_0(viola$os$StatVFS * _this, viola$threads$Listener *listener);
void viola$os$path$abspath(viola$lang$string * path, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$os$path$basename(viola$lang$string * path, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$os$path$commonpath(viola$lang$string$$array * paths, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$os$path$commonprefix(viola$lang$string$$array * paths, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$os$path$dirname(viola$lang$string * path, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$os$path$expanduser(viola$lang$string * path, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$os$path$expandvars(viola$lang$string * path, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$os$path$exists(viola$lang$string * path, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$os$path$getatime(viola$lang$string * path, viola$lang$uint64 * result, viola$threads$Listener *listener);
void viola$os$path$getctime(viola$lang$string * path, viola$lang$uint64 * result, viola$threads$Listener *listener);
void viola$os$path$getmtime(viola$lang$string * path, viola$lang$uint64 * result, viola$threads$Listener *listener);
void viola$os$path$getsize(viola$lang$string * path, viola$lang$uint64 * result, viola$threads$Listener *listener);
void viola$os$path$isabs(viola$lang$string * path, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$os$path$isdir(viola$lang$string * path, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$os$path$isfile(viola$lang$string * path, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$os$path$isjunction(viola$lang$string * path, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$os$path$islink(viola$lang$string * path, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$os$path$ismount(viola$lang$string * path, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$os$path$join(viola$lang$string$$array * paths, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$os$path$normcase(viola$lang$string * path, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$os$path$normpath(viola$lang$string * path, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$os$path$realpath(viola$lang$string * path, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$os$path$relpath(viola$lang$string * path, viola$lang$string * start, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$os$path$samefile(viola$lang$string * path1, viola$lang$string * path2, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$os$path$sameopenfile(viola$lang$int32 fd1, viola$lang$int32 fd2, viola$lang$bool * result, viola$threads$Listener *listener);
void viola$os$path$split(viola$lang$string * path, viola$lang$string$$array ** result, viola$threads$Listener *listener);
void viola$os$path$splitdrive(viola$lang$string * path, viola$lang$string$$array ** result, viola$threads$Listener *listener);
void viola$os$path$splitext(viola$lang$string * path, viola$lang$string$$array ** result, viola$threads$Listener *listener);
void viola$lang$exception$Exception$__new__$_0(viola$lang$string * message, viola$lang$exception$Exception ** _this, viola$threads$Listener *listener);
void viola$lang$exception$Exception$what$_0(viola$lang$exception$Exception * _this, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$lang$exception$Exception$__del__$_0(viola$lang$exception$Exception * _this, viola$threads$Listener *listener);
void viola$lang$exception$ValueError$__new__$_0(viola$lang$string * message, viola$lang$exception$ValueError ** _this, viola$threads$Listener *listener);
void viola$lang$exception$ValueError$__del__$_0(viola$lang$exception$ValueError * _this, viola$threads$Listener *listener);
void viola$lang$exception$OSError$__new__$_0(viola$lang$string * message, viola$lang$exception$OSError ** _this, viola$threads$Listener *listener);
void viola$lang$exception$OSError$__del__$_0(viola$lang$exception$OSError * _this, viola$threads$Listener *listener);
void viola$lang$exception$FileNotFoundError$__new__$_0(viola$lang$string * message, viola$lang$exception$FileNotFoundError ** _this, viola$threads$Listener *listener);
void viola$lang$exception$FileNotFoundError$__del__$_0(viola$lang$exception$FileNotFoundError * _this, viola$threads$Listener *listener);
void viola$lang$exception$FileExistsError$__new__$_0(viola$lang$string * message, viola$lang$exception$FileExistsError ** _this, viola$threads$Listener *listener);
void viola$lang$exception$FileExistsError$__del__$_0(viola$lang$exception$FileExistsError * _this, viola$threads$Listener *listener);
void viola$lang$exception$PermissionError$__new__$_0(viola$lang$string * message, viola$lang$exception$PermissionError ** _this, viola$threads$Listener *listener);
void viola$lang$exception$PermissionError$__del__$_0(viola$lang$exception$PermissionError * _this, viola$threads$Listener *listener);
void viola$lang$exception$IsADirectoryError$__new__$_0(viola$lang$string * message, viola$lang$exception$IsADirectoryError ** _this, viola$threads$Listener *listener);
void viola$lang$exception$IsADirectoryError$__del__$_0(viola$lang$exception$IsADirectoryError * _this, viola$threads$Listener *listener);
void viola$lang$exception$NotADirectoryError$__new__$_0(viola$lang$string * message, viola$lang$exception$NotADirectoryError ** _this, viola$threads$Listener *listener);
void viola$lang$exception$NotADirectoryError$__del__$_0(viola$lang$exception$NotADirectoryError * _this, viola$threads$Listener *listener);
void viola$lang$exception$UnsupportedOperation$__new__$_0(viola$lang$string * message, viola$lang$exception$UnsupportedOperation ** _this, viola$threads$Listener *listener);
void viola$lang$exception$UnsupportedOperation$__del__$_0(viola$lang$exception$UnsupportedOperation * _this, viola$threads$Listener *listener);
void viola$lang$exception$LookupError$__new__$_0(viola$lang$string * message, viola$lang$exception$LookupError ** _this, viola$threads$Listener *listener);
void viola$lang$exception$LookupError$__del__$_0(viola$lang$exception$LookupError * _this, viola$threads$Listener *listener);
void viola$lang$exception$IndexError$__new__$_0(viola$lang$string * message, viola$lang$exception$IndexError ** _this, viola$threads$Listener *listener);
void viola$lang$exception$IndexError$__del__$_0(viola$lang$exception$IndexError * _this, viola$threads$Listener *listener);
void viola$lang$exception$UnicodeError$__new__$_0(viola$lang$string * message, viola$lang$exception$UnicodeError ** _this, viola$threads$Listener *listener);
void viola$lang$exception$UnicodeError$__del__$_0(viola$lang$exception$UnicodeError * _this, viola$threads$Listener *listener);
void viola$lang$exception$UnicodeEncodeError$__new__$_0(viola$lang$string * message, viola$lang$exception$UnicodeEncodeError ** _this, viola$threads$Listener *listener);
void viola$lang$exception$UnicodeEncodeError$__del__$_0(viola$lang$exception$UnicodeEncodeError * _this, viola$threads$Listener *listener);
void viola$lang$exception$UnicodeDecodeError$__new__$_0(viola$lang$string * message, viola$lang$exception$UnicodeDecodeError ** _this, viola$threads$Listener *listener);
void viola$lang$exception$UnicodeDecodeError$__del__$_0(viola$lang$exception$UnicodeDecodeError * _this, viola$threads$Listener *listener);
void viola$lang$exception$TypeError$__new__$_0(viola$lang$string * message, viola$lang$exception$TypeError ** _this, viola$threads$Listener *listener);
void viola$lang$exception$TypeError$__del__$_0(viola$lang$exception$TypeError * _this, viola$threads$Listener *listener);
void viola$util$json$formatFloat(viola$lang$float64 x, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$util$json$fromUnit(viola$lang$uint16 unit, viola$lang$string ** result, viola$threads$Listener *listener);
void viola$util$json$raiseValueError(viola$lang$ptr message, viola$threads$Listener *listener);
void viola$util$hashmap$hashString(viola$lang$string * value, viola$lang$uint64 * result, viola$threads$Listener *listener);

void viola$math$sqrt$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$sqrt(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$sin$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$sin(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$cos$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$cos(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$tan$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$tan(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$asin$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$asin(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$acos$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$acos(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$atan$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$atan(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$sinh$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$sinh(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$cosh$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$cosh(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$tanh$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$tanh(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$exp$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$exp(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$log$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$log(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$log10$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$log10(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$log2$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$log2(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$fabs$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$fabs(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$floor$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$floor(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$ceil$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$ceil(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$round$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$round(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$trunc$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$trunc(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$pow$async(viola$collections$Tuple$18$viola$lang$float64$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 y;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		y = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$pow(x, y, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$atan2$async(viola$collections$Tuple$18$viola$lang$float64$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 y;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		y = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$atan2(x, y, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$fmod$async(viola$collections$Tuple$18$viola$lang$float64$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 y;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		y = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$fmod(x, y, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$min$async(viola$collections$Tuple$18$viola$lang$float64$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 y;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		y = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$min(x, y, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$max$async(viola$collections$Tuple$18$viola$lang$float64$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 y;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		y = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$max(x, y, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$min$_1$async(viola$collections$Tuple$18$viola$lang$float32$18$viola$lang$float32 * $$params, viola$collections$Tuple$18$viola$lang$float32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float32 x;
		viola$lang$float32 y;
		viola$lang$float32 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		y = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$min$_1(x, y, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$max$_1$async(viola$collections$Tuple$18$viola$lang$float32$18$viola$lang$float32 * $$params, viola$collections$Tuple$18$viola$lang$float32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float32 x;
		viola$lang$float32 y;
		viola$lang$float32 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		y = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$max$_1(x, y, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$min$_2$async(viola$collections$Tuple$16$viola$lang$int64$16$viola$lang$int64 * $$params, viola$collections$Tuple$16$viola$lang$int64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$int64 x;
		viola$lang$int64 y;
		viola$lang$int64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		y = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$min$_2(x, y, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$max$_2$async(viola$collections$Tuple$16$viola$lang$int64$16$viola$lang$int64 * $$params, viola$collections$Tuple$16$viola$lang$int64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$int64 x;
		viola$lang$int64 y;
		viola$lang$int64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		y = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$max$_2(x, y, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$min$_3$async(viola$collections$Tuple$17$viola$lang$uint64$17$viola$lang$uint64 * $$params, viola$collections$Tuple$17$viola$lang$uint64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$uint64 x;
		viola$lang$uint64 y;
		viola$lang$uint64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		y = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$min$_3(x, y, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$max$_3$async(viola$collections$Tuple$17$viola$lang$uint64$17$viola$lang$uint64 * $$params, viola$collections$Tuple$17$viola$lang$uint64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$uint64 x;
		viola$lang$uint64 y;
		viola$lang$uint64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		y = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$max$_3(x, y, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$min$_4$async(viola$collections$Tuple$16$viola$lang$int32$16$viola$lang$int32 * $$params, viola$collections$Tuple$16$viola$lang$int32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$int32 x;
		viola$lang$int32 y;
		viola$lang$int32 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		y = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$min$_4(x, y, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$max$_4$async(viola$collections$Tuple$16$viola$lang$int32$16$viola$lang$int32 * $$params, viola$collections$Tuple$16$viola$lang$int32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$int32 x;
		viola$lang$int32 y;
		viola$lang$int32 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		y = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$max$_4(x, y, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$min$_5$async(viola$collections$Tuple$17$viola$lang$uint32$17$viola$lang$uint32 * $$params, viola$collections$Tuple$17$viola$lang$uint32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$uint32 x;
		viola$lang$uint32 y;
		viola$lang$uint32 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		y = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$min$_5(x, y, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$max$_5$async(viola$collections$Tuple$17$viola$lang$uint32$17$viola$lang$uint32 * $$params, viola$collections$Tuple$17$viola$lang$uint32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$uint32 x;
		viola$lang$uint32 y;
		viola$lang$uint32 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		y = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$max$_5(x, y, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$min$_6$async(viola$collections$Tuple$16$viola$lang$int16$16$viola$lang$int16 * $$params, viola$collections$Tuple$16$viola$lang$int16 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$int16 x;
		viola$lang$int16 y;
		viola$lang$int16 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		y = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$min$_6(x, y, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$max$_6$async(viola$collections$Tuple$16$viola$lang$int16$16$viola$lang$int16 * $$params, viola$collections$Tuple$16$viola$lang$int16 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$int16 x;
		viola$lang$int16 y;
		viola$lang$int16 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		y = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$max$_6(x, y, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$min$_7$async(viola$collections$Tuple$17$viola$lang$uint16$17$viola$lang$uint16 * $$params, viola$collections$Tuple$17$viola$lang$uint16 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$uint16 x;
		viola$lang$uint16 y;
		viola$lang$uint16 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		y = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$min$_7(x, y, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$max$_7$async(viola$collections$Tuple$17$viola$lang$uint16$17$viola$lang$uint16 * $$params, viola$collections$Tuple$17$viola$lang$uint16 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$uint16 x;
		viola$lang$uint16 y;
		viola$lang$uint16 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		y = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$max$_7(x, y, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$min$_8$async(viola$collections$Tuple$15$viola$lang$int8$15$viola$lang$int8 * $$params, viola$collections$Tuple$15$viola$lang$int8 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$int8 x;
		viola$lang$int8 y;
		viola$lang$int8 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		y = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$min$_8(x, y, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$max$_8$async(viola$collections$Tuple$15$viola$lang$int8$15$viola$lang$int8 * $$params, viola$collections$Tuple$15$viola$lang$int8 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$int8 x;
		viola$lang$int8 y;
		viola$lang$int8 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		y = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$max$_8(x, y, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$min$_9$async(viola$collections$Tuple$16$viola$lang$uint8$16$viola$lang$uint8 * $$params, viola$collections$Tuple$16$viola$lang$uint8 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$uint8 x;
		viola$lang$uint8 y;
		viola$lang$uint8 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		y = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$min$_9(x, y, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$max$_9$async(viola$collections$Tuple$16$viola$lang$uint8$16$viola$lang$uint8 * $$params, viola$collections$Tuple$16$viola$lang$uint8 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$uint8 x;
		viola$lang$uint8 y;
		viola$lang$uint8 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		y = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$max$_9(x, y, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$asinh$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$asinh(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$acosh$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$acosh(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$atanh$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$atanh(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$radians$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 degrees;
		viola$lang$float64 result;
		degrees = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$radians(degrees, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$degrees$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 radians;
		viola$lang$float64 result;
		radians = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$degrees(radians, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$log1p$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$log1p(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$log$_1$async(viola$collections$Tuple$18$viola$lang$float64$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 base;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		base = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$log$_1(x, base, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$erf$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$erf(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$erfc$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$erfc(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$gamma$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$gamma(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$lgamma$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$lgamma(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$factorial$async(viola$collections$Tuple$17$viola$lang$uint32 * $$params, viola$collections$Tuple$17$viola$lang$uint64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$uint32 n;
		viola$lang$uint64 result;
		n = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$factorial(n, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$frexp$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64$16$viola$lang$int32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 mantissa;
		viola$lang$int32 exp;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$frexp(x, &mantissa, &exp, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = mantissa;
		$$returns->$1 = exp;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$ldexp$async(viola$collections$Tuple$18$viola$lang$float64$16$viola$lang$int32 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$int32 exp;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		exp = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$ldexp(x, exp, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$gcd$async(viola$collections$Tuple$16$viola$lang$int64$16$viola$lang$int64 * $$params, viola$collections$Tuple$16$viola$lang$int64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$int64 a;
		viola$lang$int64 b;
		viola$lang$int64 result;
		a = $$params->$0;
		if ($$exc) goto $$_async_err;
		b = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$gcd(a, b, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$lcm$async(viola$collections$Tuple$16$viola$lang$int64$16$viola$lang$int64 * $$params, viola$collections$Tuple$16$viola$lang$int64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$int64 a;
		viola$lang$int64 b;
		viola$lang$int64 result;
		a = $$params->$0;
		if ($$exc) goto $$_async_err;
		b = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$lcm(a, b, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$perm$async(viola$collections$Tuple$17$viola$lang$uint32$17$viola$lang$uint32 * $$params, viola$collections$Tuple$17$viola$lang$uint64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$uint32 n;
		viola$lang$uint32 k;
		viola$lang$uint64 result;
		n = $$params->$0;
		if ($$exc) goto $$_async_err;
		k = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$perm(n, k, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$comb$async(viola$collections$Tuple$17$viola$lang$uint32$17$viola$lang$uint32 * $$params, viola$collections$Tuple$17$viola$lang$uint64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$uint32 n;
		viola$lang$uint32 k;
		viola$lang$uint64 result;
		n = $$params->$0;
		if ($$exc) goto $$_async_err;
		k = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$comb(n, k, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$hypot$async(viola$collections$Tuple$25$viola$lang$float64$$array * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64$$array * a = NULL;
		viola$lang$float64 result;
		a = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$hypot(a, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$dist$async(viola$collections$Tuple$25$viola$lang$float64$$array$25$viola$lang$float64$$array * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64$$array * a = NULL;
		viola$lang$float64$$array * b = NULL;
		viola$lang$float64 result;
		a = $$params->$0;
		if ($$exc) goto $$_async_err;
		b = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$dist(a, b, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$modf$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 fractional;
		viola$lang$float64 integer;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$modf(x, &fractional, &integer, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = fractional;
		$$returns->$1 = integer;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$remainder$async(viola$collections$Tuple$18$viola$lang$float64$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 y;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		y = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$remainder(x, y, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$isfinite$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$bool result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$isfinite(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$isinf$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$bool result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$isinf(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$isnan$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$bool result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$isnan(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$isclose$async(viola$collections$Tuple$18$viola$lang$float64$18$viola$lang$float64$18$viola$lang$float64$18$viola$lang$float64 * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 a;
		viola$lang$float64 b;
		viola$lang$float64 rel_tol;
		viola$lang$float64 abs_tol;
		viola$lang$bool result;
		a = $$params->$0;
		if ($$exc) goto $$_async_err;
		b = $$params->$1;
		if ($$exc) goto $$_async_err;
		rel_tol = $$params->$2;
		if ($$exc) goto $$_async_err;
		abs_tol = $$params->$3;
		if ($$exc) goto $$_async_err;
		viola$math$isclose(a, b, rel_tol, abs_tol, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$isqrt$async(viola$collections$Tuple$16$viola$lang$int64 * $$params, viola$collections$Tuple$17$viola$lang$uint64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$int64 n;
		viola$lang$uint64 result;
		n = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$isqrt(n, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$exp2$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$exp2(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$copysign$async(viola$collections$Tuple$18$viola$lang$float64$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 y;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		y = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$copysign(x, y, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$fsum$async(viola$collections$Tuple$25$viola$lang$float64$$array * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64$$array * a = NULL;
		viola$lang$float64 result;
		a = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$fsum(a, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$cbrt$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$cbrt(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$expm1$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$expm1(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$nextafter$async(viola$collections$Tuple$18$viola$lang$float64$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 toward;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		toward = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$math$nextafter(x, toward, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$math$ulp$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$float64 result;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$math$ulp(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$stat$S_ISBLK$async(viola$collections$Tuple$17$viola$lang$uint32 * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$uint32 mode;
		viola$lang$bool result;
		mode = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$stat$S_ISBLK(mode, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$stat$S_ISCHR$async(viola$collections$Tuple$17$viola$lang$uint32 * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$uint32 mode;
		viola$lang$bool result;
		mode = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$stat$S_ISCHR(mode, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$stat$S_ISDIR$async(viola$collections$Tuple$17$viola$lang$uint32 * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$uint32 mode;
		viola$lang$bool result;
		mode = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$stat$S_ISDIR(mode, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$stat$S_ISFIFO$async(viola$collections$Tuple$17$viola$lang$uint32 * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$uint32 mode;
		viola$lang$bool result;
		mode = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$stat$S_ISFIFO(mode, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$stat$S_ISLNK$async(viola$collections$Tuple$17$viola$lang$uint32 * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$uint32 mode;
		viola$lang$bool result;
		mode = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$stat$S_ISLNK(mode, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$stat$S_ISREG$async(viola$collections$Tuple$17$viola$lang$uint32 * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$uint32 mode;
		viola$lang$bool result;
		mode = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$stat$S_ISREG(mode, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$stat$S_ISSOCK$async(viola$collections$Tuple$17$viola$lang$uint32 * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$uint32 mode;
		viola$lang$bool result;
		mode = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$stat$S_ISSOCK(mode, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$stat$filemode$async(viola$collections$Tuple$17$viola$lang$uint32 * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$uint32 mode;
		viola$lang$string * result = NULL;
		mode = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$stat$filemode(mode, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$threads$addThread$async(viola$collections$Tuple$17$viola$lang$uint32 * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$uint32 num;
		num = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$threads$addThread(num, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$threads$delThread$async(viola$collections$Tuple$17$viola$lang$uint32 * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$uint32 num;
		num = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$threads$delThread(num, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$threads$getThreadsNum$async(viola$collections$Tuple$ * $$params, viola$collections$Tuple$17$viola$lang$uint32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$params;
		viola$lang$uint32 result;
		viola$threads$getThreadsNum(&result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$threads$getExpectedThreadsNum$async(viola$collections$Tuple$ * $$params, viola$collections$Tuple$17$viola$lang$uint32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$params;
		viola$lang$uint32 result;
		viola$threads$getExpectedThreadsNum(&result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$threads$setThreadsNum$async(viola$collections$Tuple$17$viola$lang$uint32 * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$uint32 num;
		num = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$threads$setThreadsNum(num, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$del$async(viola$collections$Tuple$17$viola$lang$object * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$object * _this = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$del(_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$__new__$_0$async(viola$collections$Tuple$14$viola$lang$ptr * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$ptr data;
		viola$lang$string * _this = NULL;
		data = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$__new__$_0(data, &_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = _this;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$__add__$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * s = NULL;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		s = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$__add__$_0(_this, s, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$__eq__$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * s = NULL;
		viola$lang$bool result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		s = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$__eq__$_0(_this, s, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$__ge__$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * s = NULL;
		viola$lang$bool result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		s = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$__ge__$_0(_this, s, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$__getitem__$_0$async(viola$collections$Tuple$17$viola$lang$string$16$viola$lang$int64 * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$int64 index;
		viola$lang$string * ch = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		index = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$__getitem__$_0(_this, index, &ch, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = ch;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$__getitem__$_1$async(viola$collections$Tuple$17$viola$lang$string$16$viola$lang$slice * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$slice * s = NULL;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		s = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$__getitem__$_1(_this, s, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$__gt__$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * s = NULL;
		viola$lang$bool result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		s = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$__gt__$_0(_this, s, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$__le__$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * s = NULL;
		viola$lang$bool result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		s = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$__le__$_0(_this, s, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$__lt__$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * s = NULL;
		viola$lang$bool result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		s = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$__lt__$_0(_this, s, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$__mul__$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint64 * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$uint64 times;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		times = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$__mul__$_0(_this, times, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$__ne__$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * s = NULL;
		viola$lang$bool result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		s = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$__ne__$_0(_this, s, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$__rmul__$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint64 * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$uint64 times;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		times = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$__rmul__$_0(_this, times, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$concat$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * s = NULL;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		s = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$concat$_0(_this, s, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$endswith$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * s = NULL;
		viola$lang$bool result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		s = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$endswith$_0(_this, s, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$endsWith$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * s = NULL;
		viola$lang$bool result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		s = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$endsWith$_0(_this, s, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$isascii$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$bool result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$isascii$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$join$_0$async(viola$collections$Tuple$17$viola$lang$string$24$viola$lang$string$$array * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string$$array * s = NULL;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		s = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$join$_0(_this, s, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$length$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$uint64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$uint64 result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$length$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$lower$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$lower$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$replace$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * old = NULL;
		viola$lang$string * new = NULL;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		old = $$params->$1;
		if ($$exc) goto $$_async_err;
		new = $$params->$2;
		if ($$exc) goto $$_async_err;
		viola$lang$string$replace$_0(_this, old, new, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$repeat$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint64 * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$uint64 times;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		times = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$repeat$_0(_this, times, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$rsplit$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$24$viola$lang$string$$array * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * s = NULL;
		viola$lang$string$$array * results = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		s = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$rsplit$_0(_this, s, &results, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = results;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$rsplit$_1$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string$17$viola$lang$uint64 * $$params, viola$collections$Tuple$24$viola$lang$string$$array * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * s = NULL;
		viola$lang$uint64 maxsplit;
		viola$lang$string$$array * results = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		s = $$params->$1;
		if ($$exc) goto $$_async_err;
		maxsplit = $$params->$2;
		if ($$exc) goto $$_async_err;
		viola$lang$string$rsplit$_1(_this, s, maxsplit, &results, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = results;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$slice$_0$async(viola$collections$Tuple$17$viola$lang$string$16$viola$lang$int64$16$viola$lang$int64 * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$int64 start;
		viola$lang$int64 end;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		start = $$params->$1;
		if ($$exc) goto $$_async_err;
		end = $$params->$2;
		if ($$exc) goto $$_async_err;
		viola$lang$string$slice$_0(_this, start, end, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$split$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$24$viola$lang$string$$array * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * s = NULL;
		viola$lang$string$$array * results = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		s = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$split$_0(_this, s, &results, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = results;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$split$_1$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string$17$viola$lang$uint64 * $$params, viola$collections$Tuple$24$viola$lang$string$$array * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * s = NULL;
		viola$lang$uint64 maxsplit;
		viola$lang$string$$array * results = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		s = $$params->$1;
		if ($$exc) goto $$_async_err;
		maxsplit = $$params->$2;
		if ($$exc) goto $$_async_err;
		viola$lang$string$split$_1(_this, s, maxsplit, &results, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = results;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$startswith$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * s = NULL;
		viola$lang$bool result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		s = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$startswith$_0(_this, s, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$startsWith$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * s = NULL;
		viola$lang$bool result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		s = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$startsWith$_0(_this, s, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$unicode$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$24$viola$lang$uint16$$array * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$uint16$$array * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$unicode$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$upper$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$upper$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$count$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$uint32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * sub = NULL;
		viola$lang$uint32 result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		sub = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$count$_0(_this, sub, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$find$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$uint32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * sub = NULL;
		viola$lang$uint32 result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		sub = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$find$_0(_this, sub, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$rfind$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$uint32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * sub = NULL;
		viola$lang$uint32 result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		sub = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$rfind$_0(_this, sub, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$index$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$uint32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * sub = NULL;
		viola$lang$uint32 result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		sub = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$index$_0(_this, sub, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$rindex$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$uint32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * sub = NULL;
		viola$lang$uint32 result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		sub = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$rindex$_0(_this, sub, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$float$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$18$viola$lang$float64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$float64 result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$float$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$int$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$16$viola$lang$int64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$int64 result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$int$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$int$_1$async(viola$collections$Tuple$17$viola$lang$string$16$viola$lang$uint8 * $$params, viola$collections$Tuple$16$viola$lang$int64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$uint8 base;
		viola$lang$int64 result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		base = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$int$_1(_this, base, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$fromInt$_0$async(viola$collections$Tuple$16$viola$lang$int64 * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$int64 value;
		viola$lang$string * result = NULL;
		value = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$fromInt$_0(value, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$fromInt$_1$async(viola$collections$Tuple$16$viola$lang$int64$16$viola$lang$uint8 * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$int64 value;
		viola$lang$uint8 base;
		viola$lang$string * result = NULL;
		value = $$params->$0;
		if ($$exc) goto $$_async_err;
		base = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$fromInt$_1(value, base, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$fromFloat$_0$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 value;
		viola$lang$string * result = NULL;
		value = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$fromFloat$_0(value, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$_int32ToString$_0$async(viola$collections$Tuple$16$viola$lang$int32 * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$int32 value;
		viola$lang$string * result = NULL;
		value = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$_int32ToString$_0(value, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$_int64ToString$_0$async(viola$collections$Tuple$16$viola$lang$int64 * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$int64 value;
		viola$lang$string * result = NULL;
		value = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$_int64ToString$_0(value, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$_uint32ToString$_0$async(viola$collections$Tuple$17$viola$lang$uint32 * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$uint32 value;
		viola$lang$string * result = NULL;
		value = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$_uint32ToString$_0(value, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$_uint64ToString$_0$async(viola$collections$Tuple$17$viola$lang$uint64 * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$uint64 value;
		viola$lang$string * result = NULL;
		value = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$_uint64ToString$_0(value, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$_float64ToString$_0$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 value;
		viola$lang$string * result = NULL;
		value = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$_float64ToString$_0(value, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$_boolToString$_0$async(viola$collections$Tuple$15$viola$lang$bool * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$bool value;
		viola$lang$string * result = NULL;
		value = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$_boolToString$_0(value, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$_stringToString$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * value = NULL;
		viola$lang$string * result = NULL;
		value = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$_stringToString$_0(value, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$isalnum$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$bool result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$isalnum$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$isalpha$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$bool result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$isalpha$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$isdecimal$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$bool result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$isdecimal$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$isdigit$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$bool result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$isdigit$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$isidentifier$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$bool result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$isidentifier$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$islower$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$bool result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$islower$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$isnumeric$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$bool result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$isnumeric$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$isprintable$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$bool result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$isprintable$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$isspace$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$bool result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$isspace$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$isupper$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$bool result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$isupper$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$ljust$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint32$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$uint32 length;
		viola$lang$string * fillChar = NULL;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		length = $$params->$1;
		if ($$exc) goto $$_async_err;
		fillChar = $$params->$2;
		if ($$exc) goto $$_async_err;
		viola$lang$string$ljust$_0(_this, length, fillChar, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$lstrip$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$lstrip$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$lstrip$_1$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * toRemove = NULL;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		toRemove = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$lstrip$_1(_this, toRemove, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$rjust$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint32$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$uint32 length;
		viola$lang$string * fillChar = NULL;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		length = $$params->$1;
		if ($$exc) goto $$_async_err;
		fillChar = $$params->$2;
		if ($$exc) goto $$_async_err;
		viola$lang$string$rjust$_0(_this, length, fillChar, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$rstrip$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$rstrip$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$rstrip$_1$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * toRemove = NULL;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		toRemove = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$rstrip$_1(_this, toRemove, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$strip$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$strip$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$strip$_1$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * toRemove = NULL;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		toRemove = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$strip$_1(_this, toRemove, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$swapcase$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$swapcase$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$zfill$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint32 * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$uint32 length;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		length = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$zfill$_0(_this, length, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$replace$_1$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string$17$viola$lang$string$17$viola$lang$uint32 * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * oldSub = NULL;
		viola$lang$string * newSub = NULL;
		viola$lang$uint32 count;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		oldSub = $$params->$1;
		if ($$exc) goto $$_async_err;
		newSub = $$params->$2;
		if ($$exc) goto $$_async_err;
		count = $$params->$3;
		if ($$exc) goto $$_async_err;
		viola$lang$string$replace$_1(_this, oldSub, newSub, count, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$_objectToString$_0$async(viola$collections$Tuple$14$viola$lang$ptr * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$ptr value;
		viola$lang$string * result = NULL;
		value = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$_objectToString$_0(value, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$removeprefix$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * prefix = NULL;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		prefix = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$removeprefix$_0(_this, prefix, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$removesuffix$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * suffix = NULL;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		suffix = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$removesuffix$_0(_this, suffix, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$encode$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$23$viola$lang$uint8$$array * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$uint8$$array * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$encode$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$encode$_1$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$23$viola$lang$uint8$$array * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * encoding = NULL;
		viola$lang$uint8$$array * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		encoding = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$encode$_1(_this, encoding, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$decode$_0$async(viola$collections$Tuple$23$viola$lang$uint8$$array * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$uint8$$array * data = NULL;
		viola$lang$string * result = NULL;
		data = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$decode$_0(data, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$decode$_1$async(viola$collections$Tuple$23$viola$lang$uint8$$array$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$uint8$$array * data = NULL;
		viola$lang$string * encoding = NULL;
		viola$lang$string * result = NULL;
		data = $$params->$0;
		if ($$exc) goto $$_async_err;
		encoding = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$decode$_1(data, encoding, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$capitalize$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$capitalize$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$title$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$title$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$center$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint32 * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$uint32 width;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		width = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$center$_0(_this, width, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$center$_1$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint32$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$uint32 width;
		viola$lang$string * fillChar = NULL;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		width = $$params->$1;
		if ($$exc) goto $$_async_err;
		fillChar = $$params->$2;
		if ($$exc) goto $$_async_err;
		viola$lang$string$center$_1(_this, width, fillChar, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$casefold$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$casefold$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$partition$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * sep = NULL;
		viola$lang$string * before = NULL;
		viola$lang$string * middle = NULL;
		viola$lang$string * after = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		sep = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$partition$_0(_this, sep, &before, &middle, &after, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = before;
		$$returns->$1 = middle;
		$$returns->$2 = after;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$rpartition$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * _this = NULL;
		viola$lang$string * sep = NULL;
		viola$lang$string * before = NULL;
		viola$lang$string * middle = NULL;
		viola$lang$string * after = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		sep = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$lang$string$rpartition$_0(_this, sep, &before, &middle, &after, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = before;
		$$returns->$1 = middle;
		$$returns->$2 = after;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$string$__del__$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * _this = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$string$__del__$_0(_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$io$print$print$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * text = NULL;
		text = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$io$print$print(text, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$io$print$perror$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * text = NULL;
		text = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$io$print$perror(text, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$io$print$input$async(viola$collections$Tuple$ * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$params;
		viola$lang$string * result = NULL;
		viola$io$print$input(&result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$io$file$open$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$13$viola$io$file * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$string * mode = NULL;
		viola$lang$string * encoding = NULL;
		viola$io$file * f = NULL;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		mode = $$params->$1;
		if ($$exc) goto $$_async_err;
		encoding = $$params->$2;
		if ($$exc) goto $$_async_err;
		viola$io$file$open(path, mode, encoding, &f, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = f;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$io$file$read$async(viola$collections$Tuple$13$viola$io$file$16$viola$lang$int64 * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$io$file * f = NULL;
		viola$lang$int64 length;
		viola$lang$string * result = NULL;
		f = $$params->$0;
		if ($$exc) goto $$_async_err;
		length = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$io$file$read(f, length, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$io$file$readWithCount$async(viola$collections$Tuple$13$viola$io$file$16$viola$lang$int64 * $$params, viola$collections$Tuple$17$viola$lang$string$16$viola$lang$int64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$io$file * f = NULL;
		viola$lang$int64 length;
		viola$lang$string * result = NULL;
		viola$lang$int64 count;
		f = $$params->$0;
		if ($$exc) goto $$_async_err;
		length = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$io$file$readWithCount(f, length, &result, &count, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		$$returns->$1 = count;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$io$file$readBytes$async(viola$collections$Tuple$13$viola$io$file$16$viola$lang$int64 * $$params, viola$collections$Tuple$23$viola$lang$uint8$$array * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$io$file * f = NULL;
		viola$lang$int64 length;
		viola$lang$uint8$$array * result = NULL;
		f = $$params->$0;
		if ($$exc) goto $$_async_err;
		length = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$io$file$readBytes(f, length, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$io$file$write$async(viola$collections$Tuple$13$viola$io$file$17$viola$lang$string * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$io$file * f = NULL;
		viola$lang$string * content = NULL;
		f = $$params->$0;
		if ($$exc) goto $$_async_err;
		content = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$io$file$write(f, content, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$io$file$writeBytes$async(viola$collections$Tuple$13$viola$io$file$23$viola$lang$uint8$$array * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$io$file * f = NULL;
		viola$lang$uint8$$array * content = NULL;
		f = $$params->$0;
		if ($$exc) goto $$_async_err;
		content = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$io$file$writeBytes(f, content, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$io$file$__new__$_0$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$13$viola$io$file * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$string * mode = NULL;
		viola$lang$string * encoding = NULL;
		viola$io$file * _this = NULL;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		mode = $$params->$1;
		if ($$exc) goto $$_async_err;
		encoding = $$params->$2;
		if ($$exc) goto $$_async_err;
		viola$io$file$__new__$_0(path, mode, encoding, &_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = _this;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$io$file$close$_0$async(viola$collections$Tuple$13$viola$io$file * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$io$file * _this = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$io$file$close$_0(_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$io$file$flush$_0$async(viola$collections$Tuple$13$viola$io$file * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$io$file * _this = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$io$file$flush$_0(_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$io$file$seek$_0$async(viola$collections$Tuple$13$viola$io$file$16$viola$lang$int64 * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$io$file * _this = NULL;
		viola$lang$int64 offset;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		offset = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$io$file$seek$_0(_this, offset, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$io$file$seek$_1$async(viola$collections$Tuple$13$viola$io$file$16$viola$lang$int64$16$viola$lang$int32 * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$io$file * _this = NULL;
		viola$lang$int64 offset;
		viola$lang$int32 whence;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		offset = $$params->$1;
		if ($$exc) goto $$_async_err;
		whence = $$params->$2;
		if ($$exc) goto $$_async_err;
		viola$io$file$seek$_1(_this, offset, whence, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$io$file$tell$_0$async(viola$collections$Tuple$13$viola$io$file * $$params, viola$collections$Tuple$16$viola$lang$int64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$io$file * _this = NULL;
		viola$lang$int64 result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$io$file$tell$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$io$file$truncate$_0$async(viola$collections$Tuple$13$viola$io$file * $$params, viola$collections$Tuple$16$viola$lang$int64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$io$file * _this = NULL;
		viola$lang$int64 result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$io$file$truncate$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$io$file$truncate$_1$async(viola$collections$Tuple$13$viola$io$file$16$viola$lang$int64 * $$params, viola$collections$Tuple$16$viola$lang$int64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$io$file * _this = NULL;
		viola$lang$int64 size;
		viola$lang$int64 result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		size = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$io$file$truncate$_1(_this, size, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$io$file$fileno$_0$async(viola$collections$Tuple$13$viola$io$file * $$params, viola$collections$Tuple$16$viola$lang$int32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$io$file * _this = NULL;
		viola$lang$int32 result;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$io$file$fileno$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$io$file$readline$_0$async(viola$collections$Tuple$13$viola$io$file * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$io$file * _this = NULL;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$io$file$readline$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$io$file$readline$_1$async(viola$collections$Tuple$13$viola$io$file$16$viola$lang$int64 * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$io$file * _this = NULL;
		viola$lang$int64 size;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		size = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$io$file$readline$_1(_this, size, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$io$file$readlines$_0$async(viola$collections$Tuple$13$viola$io$file * $$params, viola$collections$Tuple$24$viola$lang$string$$array * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$io$file * _this = NULL;
		viola$lang$string$$array * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$io$file$readlines$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$io$file$writelines$_0$async(viola$collections$Tuple$13$viola$io$file$24$viola$lang$string$$array * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$io$file * _this = NULL;
		viola$lang$string$$array * lines = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		lines = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$io$file$writelines$_0(_this, lines, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$io$file$__del__$_0$async(viola$collections$Tuple$13$viola$io$file * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$io$file * _this = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$io$file$__del__$_0(_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$environGet$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * name = NULL;
		viola$lang$string * result = NULL;
		name = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$environGet(name, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$environHas$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * name = NULL;
		viola$lang$bool result;
		name = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$environHas(name, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$environSet$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * name = NULL;
		viola$lang$string * value = NULL;
		name = $$params->$0;
		if ($$exc) goto $$_async_err;
		value = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$environSet(name, value, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$environUnset$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * name = NULL;
		name = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$environUnset(name, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$environKeys$async(viola$collections$Tuple$ * $$params, viola$collections$Tuple$24$viola$lang$string$$array * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$params;
		viola$lang$string$$array * result = NULL;
		viola$os$environKeys(&result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$access$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint32 * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$uint32 mode;
		viola$lang$bool result;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		mode = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$access(path, mode, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$chdir$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * path = NULL;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$chdir(path, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$chflags$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint32 * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * path = NULL;
		viola$lang$uint32 flags;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		flags = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$chflags(path, flags, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$chmod$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint32 * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * path = NULL;
		viola$lang$uint32 mode;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		mode = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$chmod(path, mode, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$chown$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint32$17$viola$lang$uint32 * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * path = NULL;
		viola$lang$uint32 uid;
		viola$lang$uint32 gid;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		uid = $$params->$1;
		if ($$exc) goto $$_async_err;
		gid = $$params->$2;
		if ($$exc) goto $$_async_err;
		viola$os$chown(path, uid, gid, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$chroot$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * path = NULL;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$chroot(path, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$close$async(viola$collections$Tuple$16$viola$lang$int32 * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$int32 fd;
		fd = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$close(fd, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$closerange$async(viola$collections$Tuple$16$viola$lang$int32$16$viola$lang$int32 * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$int32 fd1;
		viola$lang$int32 fd2;
		fd1 = $$params->$0;
		if ($$exc) goto $$_async_err;
		fd2 = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$closerange(fd1, fd2, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$cpu_count$async(viola$collections$Tuple$ * $$params, viola$collections$Tuple$16$viola$lang$int64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$params;
		viola$lang$int64 result;
		viola$os$cpu_count(&result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$dup$async(viola$collections$Tuple$16$viola$lang$int32 * $$params, viola$collections$Tuple$16$viola$lang$int32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$int32 fd;
		viola$lang$int32 result;
		fd = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$dup(fd, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$dup2$async(viola$collections$Tuple$16$viola$lang$int32$16$viola$lang$int32 * $$params, viola$collections$Tuple$16$viola$lang$int32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$int32 fd1;
		viola$lang$int32 fd2;
		viola$lang$int32 result;
		fd1 = $$params->$0;
		if ($$exc) goto $$_async_err;
		fd2 = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$dup2(fd1, fd2, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$fchdir$async(viola$collections$Tuple$16$viola$lang$int32 * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$int32 fd;
		fd = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$fchdir(fd, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$fchmod$async(viola$collections$Tuple$16$viola$lang$int32$17$viola$lang$uint32 * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$int32 fd;
		viola$lang$uint32 mode;
		fd = $$params->$0;
		if ($$exc) goto $$_async_err;
		mode = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$fchmod(fd, mode, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$fchown$async(viola$collections$Tuple$16$viola$lang$int32$17$viola$lang$uint32$17$viola$lang$uint32 * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$int32 fd;
		viola$lang$uint32 uid;
		viola$lang$uint32 gid;
		fd = $$params->$0;
		if ($$exc) goto $$_async_err;
		uid = $$params->$1;
		if ($$exc) goto $$_async_err;
		gid = $$params->$2;
		if ($$exc) goto $$_async_err;
		viola$os$fchown(fd, uid, gid, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$fdatasync$async(viola$collections$Tuple$16$viola$lang$int32 * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$int32 fd;
		fd = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$fdatasync(fd, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$fdopen$async(viola$collections$Tuple$16$viola$lang$int32$17$viola$lang$string * $$params, viola$collections$Tuple$13$viola$io$file * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$int32 fd;
		viola$lang$string * mode = NULL;
		viola$io$file * result = NULL;
		fd = $$params->$0;
		if ($$exc) goto $$_async_err;
		mode = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$fdopen(fd, mode, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$fpathconf$async(viola$collections$Tuple$16$viola$lang$int32$16$viola$lang$int32 * $$params, viola$collections$Tuple$16$viola$lang$int32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$int32 fd;
		viola$lang$int32 name;
		viola$lang$int32 result;
		fd = $$params->$0;
		if ($$exc) goto $$_async_err;
		name = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$fpathconf(fd, name, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$fstat$async(viola$collections$Tuple$16$viola$lang$int32 * $$params, viola$collections$Tuple$13$viola$os$Stat * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$int32 fd;
		viola$os$Stat * result = NULL;
		fd = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$fstat(fd, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$ftruncate$async(viola$collections$Tuple$16$viola$lang$int32$16$viola$lang$int64 * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$int32 fd;
		viola$lang$int64 size;
		fd = $$params->$0;
		if ($$exc) goto $$_async_err;
		size = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$ftruncate(fd, size, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$getcwd$async(viola$collections$Tuple$ * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$params;
		viola$lang$string * result = NULL;
		viola$os$getcwd(&result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$getcwdb$async(viola$collections$Tuple$ * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$params;
		viola$lang$string * result = NULL;
		viola$os$getcwdb(&result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$getgid$async(viola$collections$Tuple$ * $$params, viola$collections$Tuple$17$viola$lang$uint32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$params;
		viola$lang$uint32 result;
		viola$os$getgid(&result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$getpid$async(viola$collections$Tuple$ * $$params, viola$collections$Tuple$16$viola$lang$int64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$params;
		viola$lang$int64 result;
		viola$os$getpid(&result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$getuid$async(viola$collections$Tuple$ * $$params, viola$collections$Tuple$17$viola$lang$uint32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$params;
		viola$lang$uint32 result;
		viola$os$getuid(&result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$isatty$async(viola$collections$Tuple$16$viola$lang$int32 * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$int32 fd;
		viola$lang$bool result;
		fd = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$isatty(fd, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$lchflags$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint32 * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * path = NULL;
		viola$lang$uint32 flags;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		flags = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$lchflags(path, flags, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$lchmod$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint32 * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * path = NULL;
		viola$lang$uint32 mode;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		mode = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$lchmod(path, mode, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$lchown$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint32$17$viola$lang$uint32 * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * path = NULL;
		viola$lang$uint32 uid;
		viola$lang$uint32 gid;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		uid = $$params->$1;
		if ($$exc) goto $$_async_err;
		gid = $$params->$2;
		if ($$exc) goto $$_async_err;
		viola$os$lchown(path, uid, gid, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$link$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * path = NULL;
		viola$lang$string * newPath = NULL;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		newPath = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$link(path, newPath, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$listdir$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$24$viola$lang$string$$array * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$string$$array * result = NULL;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$listdir(path, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$scandirNative$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$24$viola$lang$string$$array$24$viola$lang$string$$array$23$viola$lang$uint8$$array * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$string$$array * names = NULL;
		viola$lang$string$$array * paths = NULL;
		viola$lang$uint8$$array * kinds = NULL;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$scandirNative(path, &names, &paths, &kinds, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = names;
		$$returns->$1 = paths;
		$$returns->$2 = kinds;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$lseek$async(viola$collections$Tuple$16$viola$lang$int32$16$viola$lang$int64$16$viola$lang$int32 * $$params, viola$collections$Tuple$16$viola$lang$int64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$int32 fd;
		viola$lang$int64 offset;
		viola$lang$int32 whence;
		viola$lang$int64 result;
		fd = $$params->$0;
		if ($$exc) goto $$_async_err;
		offset = $$params->$1;
		if ($$exc) goto $$_async_err;
		whence = $$params->$2;
		if ($$exc) goto $$_async_err;
		viola$os$lseek(fd, offset, whence, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$lstat$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$13$viola$os$Stat * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$os$Stat * result = NULL;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$lstat(path, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$major$async(viola$collections$Tuple$17$viola$lang$uint32 * $$params, viola$collections$Tuple$17$viola$lang$uint32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$uint32 dev;
		viola$lang$uint32 result;
		dev = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$major(dev, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$makedev$async(viola$collections$Tuple$17$viola$lang$uint32$17$viola$lang$uint32 * $$params, viola$collections$Tuple$17$viola$lang$uint32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$uint32 major;
		viola$lang$uint32 minor;
		viola$lang$uint32 result;
		major = $$params->$0;
		if ($$exc) goto $$_async_err;
		minor = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$makedev(major, minor, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$makedirs$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint32 * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * path = NULL;
		viola$lang$uint32 mode;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		mode = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$makedirs(path, mode, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$minor$async(viola$collections$Tuple$17$viola$lang$uint32 * $$params, viola$collections$Tuple$17$viola$lang$uint32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$uint32 dev;
		viola$lang$uint32 result;
		dev = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$minor(dev, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$mkdir$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint32 * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * path = NULL;
		viola$lang$uint32 mode;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		mode = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$mkdir(path, mode, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$mkfifo$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint32 * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * path = NULL;
		viola$lang$uint32 mode;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		mode = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$mkfifo(path, mode, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$mknod$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint32$17$viola$lang$uint32 * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * path = NULL;
		viola$lang$uint32 mode;
		viola$lang$uint32 dev;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		mode = $$params->$1;
		if ($$exc) goto $$_async_err;
		dev = $$params->$2;
		if ($$exc) goto $$_async_err;
		viola$os$mknod(path, mode, dev, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$open$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint32$17$viola$lang$uint32 * $$params, viola$collections$Tuple$16$viola$lang$int32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$uint32 flags;
		viola$lang$uint32 mode;
		viola$lang$int32 fd;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		flags = $$params->$1;
		if ($$exc) goto $$_async_err;
		mode = $$params->$2;
		if ($$exc) goto $$_async_err;
		viola$os$open(path, flags, mode, &fd, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = fd;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$openpty$async(viola$collections$Tuple$ * $$params, viola$collections$Tuple$16$viola$lang$int32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$params;
		viola$lang$int32 result;
		viola$os$openpty(&result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$pathconf$async(viola$collections$Tuple$17$viola$lang$string$16$viola$lang$int32 * $$params, viola$collections$Tuple$16$viola$lang$int32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$int32 name;
		viola$lang$int32 result;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		name = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$pathconf(path, name, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$pipe$async(viola$collections$Tuple$ * $$params, viola$collections$Tuple$16$viola$lang$int32$16$viola$lang$int32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$params;
		viola$lang$int32 readFd;
		viola$lang$int32 writeFd;
		viola$os$pipe(&readFd, &writeFd, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = readFd;
		$$returns->$1 = writeFd;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$popen$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$13$viola$io$file * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * command = NULL;
		viola$lang$string * mode = NULL;
		viola$io$file * result = NULL;
		command = $$params->$0;
		if ($$exc) goto $$_async_err;
		mode = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$popen(command, mode, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$read$async(viola$collections$Tuple$16$viola$lang$int32$17$viola$lang$uint32 * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$int32 fd;
		viola$lang$uint32 nbyte;
		viola$lang$string * result = NULL;
		fd = $$params->$0;
		if ($$exc) goto $$_async_err;
		nbyte = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$read(fd, nbyte, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$readlink$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$string * result = NULL;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$readlink(path, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$remove$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * path = NULL;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$remove(path, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$removedirs$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * path = NULL;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$removedirs(path, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$rename$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * oldPath = NULL;
		viola$lang$string * newPath = NULL;
		oldPath = $$params->$0;
		if ($$exc) goto $$_async_err;
		newPath = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$rename(oldPath, newPath, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$renames$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * oldPath = NULL;
		viola$lang$string * newPath = NULL;
		oldPath = $$params->$0;
		if ($$exc) goto $$_async_err;
		newPath = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$renames(oldPath, newPath, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$replace$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * oldPath = NULL;
		viola$lang$string * newPath = NULL;
		oldPath = $$params->$0;
		if ($$exc) goto $$_async_err;
		newPath = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$replace(oldPath, newPath, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$rmdir$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * path = NULL;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$rmdir(path, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$rmtree$async(viola$collections$Tuple$17$viola$lang$string$15$viola$lang$bool * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * path = NULL;
		viola$lang$bool ignore_errors;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		ignore_errors = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$rmtree(path, ignore_errors, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$stat$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$13$viola$os$Stat * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$os$Stat * result = NULL;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$stat(path, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$stat_float_times$async(viola$collections$Tuple$15$viola$lang$bool * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$bool useFloat;
		useFloat = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$stat_float_times(useFloat, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$statvfs$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$16$viola$os$StatVFS * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$os$StatVFS * result = NULL;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$statvfs(path, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$symlink$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string$15$viola$lang$bool * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * src = NULL;
		viola$lang$string * dst = NULL;
		viola$lang$bool target_is_directory;
		src = $$params->$0;
		if ($$exc) goto $$_async_err;
		dst = $$params->$1;
		if ($$exc) goto $$_async_err;
		target_is_directory = $$params->$2;
		if ($$exc) goto $$_async_err;
		viola$os$symlink(src, dst, target_is_directory, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$tcgetpgrp$async(viola$collections$Tuple$16$viola$lang$int32 * $$params, viola$collections$Tuple$16$viola$lang$int32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$int32 fd;
		viola$lang$int32 result;
		fd = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$tcgetpgrp(fd, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$tcsetpgrp$async(viola$collections$Tuple$16$viola$lang$int32$16$viola$lang$int32 * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$int32 fd;
		viola$lang$int32 pgid;
		fd = $$params->$0;
		if ($$exc) goto $$_async_err;
		pgid = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$tcsetpgrp(fd, pgid, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$truncate$async(viola$collections$Tuple$17$viola$lang$string$16$viola$lang$int64 * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * path = NULL;
		viola$lang$int64 length;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		length = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$truncate(path, length, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$ttyname$async(viola$collections$Tuple$16$viola$lang$int32 * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$int32 fd;
		viola$lang$string * result = NULL;
		fd = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$ttyname(fd, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$unlink$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * path = NULL;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$unlink(path, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$utime$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$uint32$17$viola$lang$uint32 * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$string * path = NULL;
		viola$lang$uint32 atime;
		viola$lang$uint32 mtime;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		atime = $$params->$1;
		if ($$exc) goto $$_async_err;
		mtime = $$params->$2;
		if ($$exc) goto $$_async_err;
		viola$os$utime(path, atime, mtime, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$write$async(viola$collections$Tuple$16$viola$lang$int32$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$uint32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$int32 fd;
		viola$lang$string * data = NULL;
		viola$lang$uint32 result;
		fd = $$params->$0;
		if ($$exc) goto $$_async_err;
		data = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$write(fd, data, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$sleep$async(viola$collections$Tuple$17$viola$lang$uint64 * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$uint64 milliseconds;
		milliseconds = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$sleep(milliseconds, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$exit$async(viola$collections$Tuple$16$viola$lang$int32 * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$int32 code;
		code = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$exit(code, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$getEnv$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * name = NULL;
		viola$lang$string * result = NULL;
		name = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$getEnv(name, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$time$async(viola$collections$Tuple$ * $$params, viola$collections$Tuple$17$viola$lang$uint64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$params;
		viola$lang$uint64 result;
		viola$os$time(&result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$system$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$16$viola$lang$int32 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * command = NULL;
		viola$lang$int32 result;
		command = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$system(command, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$Stat$__del__$_0$async(viola$collections$Tuple$13$viola$os$Stat * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$os$Stat * _this = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$Stat$__del__$_0(_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$StatVFS$__del__$_0$async(viola$collections$Tuple$16$viola$os$StatVFS * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$os$StatVFS * _this = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$StatVFS$__del__$_0(_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$abspath$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$string * result = NULL;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$path$abspath(path, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$basename$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$string * result = NULL;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$path$basename(path, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$commonpath$async(viola$collections$Tuple$24$viola$lang$string$$array * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string$$array * paths = NULL;
		viola$lang$string * result = NULL;
		paths = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$path$commonpath(paths, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$commonprefix$async(viola$collections$Tuple$24$viola$lang$string$$array * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string$$array * paths = NULL;
		viola$lang$string * result = NULL;
		paths = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$path$commonprefix(paths, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$dirname$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$string * result = NULL;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$path$dirname(path, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$expanduser$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$string * result = NULL;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$path$expanduser(path, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$expandvars$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$string * result = NULL;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$path$expandvars(path, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$exists$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$bool result;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$path$exists(path, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$getatime$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$uint64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$uint64 result;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$path$getatime(path, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$getctime$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$uint64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$uint64 result;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$path$getctime(path, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$getmtime$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$uint64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$uint64 result;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$path$getmtime(path, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$getsize$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$uint64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$uint64 result;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$path$getsize(path, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$isabs$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$bool result;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$path$isabs(path, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$isdir$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$bool result;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$path$isdir(path, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$isfile$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$bool result;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$path$isfile(path, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$isjunction$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$bool result;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$path$isjunction(path, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$islink$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$bool result;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$path$islink(path, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$ismount$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$bool result;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$path$ismount(path, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$join$async(viola$collections$Tuple$24$viola$lang$string$$array * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string$$array * paths = NULL;
		viola$lang$string * result = NULL;
		paths = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$path$join(paths, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$normcase$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$string * result = NULL;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$path$normcase(path, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$normpath$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$string * result = NULL;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$path$normpath(path, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$realpath$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$string * result = NULL;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$path$realpath(path, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$relpath$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$string * start = NULL;
		viola$lang$string * result = NULL;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		start = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$path$relpath(path, start, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$samefile$async(viola$collections$Tuple$17$viola$lang$string$17$viola$lang$string * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path1 = NULL;
		viola$lang$string * path2 = NULL;
		viola$lang$bool result;
		path1 = $$params->$0;
		if ($$exc) goto $$_async_err;
		path2 = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$path$samefile(path1, path2, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$sameopenfile$async(viola$collections$Tuple$16$viola$lang$int32$16$viola$lang$int32 * $$params, viola$collections$Tuple$15$viola$lang$bool * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$int32 fd1;
		viola$lang$int32 fd2;
		viola$lang$bool result;
		fd1 = $$params->$0;
		if ($$exc) goto $$_async_err;
		fd2 = $$params->$1;
		if ($$exc) goto $$_async_err;
		viola$os$path$sameopenfile(fd1, fd2, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$split$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$24$viola$lang$string$$array * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$string$$array * result = NULL;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$path$split(path, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$splitdrive$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$24$viola$lang$string$$array * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$string$$array * result = NULL;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$path$splitdrive(path, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$os$path$splitext$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$24$viola$lang$string$$array * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * path = NULL;
		viola$lang$string$$array * result = NULL;
		path = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$os$path$splitext(path, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$Exception$__new__$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$30$viola$lang$exception$Exception * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * message = NULL;
		viola$lang$exception$Exception * _this = NULL;
		message = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$Exception$__new__$_0(message, &_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = _this;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$Exception$what$_0$async(viola$collections$Tuple$30$viola$lang$exception$Exception * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$exception$Exception * _this = NULL;
		viola$lang$string * result = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$Exception$what$_0(_this, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$Exception$__del__$_0$async(viola$collections$Tuple$30$viola$lang$exception$Exception * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$exception$Exception * _this = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$Exception$__del__$_0(_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$ValueError$__new__$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$31$viola$lang$exception$ValueError * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * message = NULL;
		viola$lang$exception$ValueError * _this = NULL;
		message = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$ValueError$__new__$_0(message, &_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = _this;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$ValueError$__del__$_0$async(viola$collections$Tuple$31$viola$lang$exception$ValueError * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$exception$ValueError * _this = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$ValueError$__del__$_0(_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$OSError$__new__$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$28$viola$lang$exception$OSError * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * message = NULL;
		viola$lang$exception$OSError * _this = NULL;
		message = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$OSError$__new__$_0(message, &_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = _this;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$OSError$__del__$_0$async(viola$collections$Tuple$28$viola$lang$exception$OSError * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$exception$OSError * _this = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$OSError$__del__$_0(_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$FileNotFoundError$__new__$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$38$viola$lang$exception$FileNotFoundError * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * message = NULL;
		viola$lang$exception$FileNotFoundError * _this = NULL;
		message = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$FileNotFoundError$__new__$_0(message, &_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = _this;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$FileNotFoundError$__del__$_0$async(viola$collections$Tuple$38$viola$lang$exception$FileNotFoundError * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$exception$FileNotFoundError * _this = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$FileNotFoundError$__del__$_0(_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$FileExistsError$__new__$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$36$viola$lang$exception$FileExistsError * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * message = NULL;
		viola$lang$exception$FileExistsError * _this = NULL;
		message = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$FileExistsError$__new__$_0(message, &_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = _this;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$FileExistsError$__del__$_0$async(viola$collections$Tuple$36$viola$lang$exception$FileExistsError * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$exception$FileExistsError * _this = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$FileExistsError$__del__$_0(_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$PermissionError$__new__$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$36$viola$lang$exception$PermissionError * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * message = NULL;
		viola$lang$exception$PermissionError * _this = NULL;
		message = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$PermissionError$__new__$_0(message, &_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = _this;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$PermissionError$__del__$_0$async(viola$collections$Tuple$36$viola$lang$exception$PermissionError * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$exception$PermissionError * _this = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$PermissionError$__del__$_0(_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$IsADirectoryError$__new__$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$38$viola$lang$exception$IsADirectoryError * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * message = NULL;
		viola$lang$exception$IsADirectoryError * _this = NULL;
		message = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$IsADirectoryError$__new__$_0(message, &_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = _this;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$IsADirectoryError$__del__$_0$async(viola$collections$Tuple$38$viola$lang$exception$IsADirectoryError * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$exception$IsADirectoryError * _this = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$IsADirectoryError$__del__$_0(_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$NotADirectoryError$__new__$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$39$viola$lang$exception$NotADirectoryError * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * message = NULL;
		viola$lang$exception$NotADirectoryError * _this = NULL;
		message = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$NotADirectoryError$__new__$_0(message, &_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = _this;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$NotADirectoryError$__del__$_0$async(viola$collections$Tuple$39$viola$lang$exception$NotADirectoryError * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$exception$NotADirectoryError * _this = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$NotADirectoryError$__del__$_0(_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$UnsupportedOperation$__new__$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$41$viola$lang$exception$UnsupportedOperation * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * message = NULL;
		viola$lang$exception$UnsupportedOperation * _this = NULL;
		message = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$UnsupportedOperation$__new__$_0(message, &_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = _this;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$UnsupportedOperation$__del__$_0$async(viola$collections$Tuple$41$viola$lang$exception$UnsupportedOperation * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$exception$UnsupportedOperation * _this = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$UnsupportedOperation$__del__$_0(_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$LookupError$__new__$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$32$viola$lang$exception$LookupError * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * message = NULL;
		viola$lang$exception$LookupError * _this = NULL;
		message = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$LookupError$__new__$_0(message, &_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = _this;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$LookupError$__del__$_0$async(viola$collections$Tuple$32$viola$lang$exception$LookupError * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$exception$LookupError * _this = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$LookupError$__del__$_0(_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$IndexError$__new__$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$31$viola$lang$exception$IndexError * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * message = NULL;
		viola$lang$exception$IndexError * _this = NULL;
		message = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$IndexError$__new__$_0(message, &_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = _this;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$IndexError$__del__$_0$async(viola$collections$Tuple$31$viola$lang$exception$IndexError * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$exception$IndexError * _this = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$IndexError$__del__$_0(_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$UnicodeError$__new__$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$33$viola$lang$exception$UnicodeError * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * message = NULL;
		viola$lang$exception$UnicodeError * _this = NULL;
		message = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$UnicodeError$__new__$_0(message, &_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = _this;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$UnicodeError$__del__$_0$async(viola$collections$Tuple$33$viola$lang$exception$UnicodeError * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$exception$UnicodeError * _this = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$UnicodeError$__del__$_0(_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$UnicodeEncodeError$__new__$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$39$viola$lang$exception$UnicodeEncodeError * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * message = NULL;
		viola$lang$exception$UnicodeEncodeError * _this = NULL;
		message = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$UnicodeEncodeError$__new__$_0(message, &_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = _this;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$UnicodeEncodeError$__del__$_0$async(viola$collections$Tuple$39$viola$lang$exception$UnicodeEncodeError * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$exception$UnicodeEncodeError * _this = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$UnicodeEncodeError$__del__$_0(_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$UnicodeDecodeError$__new__$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$39$viola$lang$exception$UnicodeDecodeError * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * message = NULL;
		viola$lang$exception$UnicodeDecodeError * _this = NULL;
		message = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$UnicodeDecodeError$__new__$_0(message, &_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = _this;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$UnicodeDecodeError$__del__$_0$async(viola$collections$Tuple$39$viola$lang$exception$UnicodeDecodeError * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$exception$UnicodeDecodeError * _this = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$UnicodeDecodeError$__del__$_0(_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$TypeError$__new__$_0$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$30$viola$lang$exception$TypeError * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * message = NULL;
		viola$lang$exception$TypeError * _this = NULL;
		message = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$TypeError$__new__$_0(message, &_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = _this;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$lang$exception$TypeError$__del__$_0$async(viola$collections$Tuple$30$viola$lang$exception$TypeError * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$exception$TypeError * _this = NULL;
		_this = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$lang$exception$TypeError$__del__$_0(_this, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$util$json$formatFloat$async(viola$collections$Tuple$18$viola$lang$float64 * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$float64 x;
		viola$lang$string * result = NULL;
		x = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$util$json$formatFloat(x, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$util$json$fromUnit$async(viola$collections$Tuple$17$viola$lang$uint16 * $$params, viola$collections$Tuple$17$viola$lang$string * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$uint16 unit;
		viola$lang$string * result = NULL;
		unit = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$util$json$fromUnit(unit, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$util$json$raiseValueError$async(viola$collections$Tuple$14$viola$lang$ptr * $$params, viola$collections$Tuple$ * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		(void)$$returns;
		viola$lang$ptr message;
		message = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$util$json$raiseValueError(message, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}

void viola$util$hashmap$hashString$async(viola$collections$Tuple$17$viola$lang$string * $$params, viola$collections$Tuple$17$viola$lang$uint64 * $$returns,
                          viola$threads$Listener *listener) {
	viola$lang$exception$Exception *$$exc = listener->exception;
	viola$threads$pushStackB(listener->currentThreadId);
	do {
		viola$lang$string * value = NULL;
		viola$lang$uint64 result;
		value = $$params->$0;
		if ($$exc) goto $$_async_err;
		viola$util$hashmap$hashString(value, &result, listener);
		if ($$exc == NULL) { $$exc = listener->exception; }
		else if (listener->exception != NULL && listener->exception != $$exc) {
			viola$lang$exception$Exception *$$_syncExc = listener->exception;
			listener->exception = $$exc;
			viola$lang$exception$raise(listener, $$_syncExc);
			$$exc = listener->exception;
		}
		$$returns->$0 = result;
		if ($$exc) goto $$_async_err;
		goto $$_async_done;
	} while (0);
$$_async_err:
	if (viola$lang$convertibleTo($$exc->$$vtable, &viola$lang$exception$Exception$$vtable)) {
		viola$lang$exception$Exception *exc = $$exc;
		$$exc = NULL;
		listener->exception = NULL;
		if (exc) { viola$lang$refcount_inc(&(exc)->$refCount); }
		listener->exception = exc;
		if (exc) {
			if (viola$lang$refcount_dec(&(exc)->$refCount) == 0) {
				viola$lang$exception$Exception$__del__$_0(exc, listener);
			}
		}
		exc = NULL;
	}
$$_async_done:
	if ($$exc) { goto $$_async_cleanup; }
$$_async_cleanup: ;
	viola$threads$popStackB(listener->currentThreadId);
}
