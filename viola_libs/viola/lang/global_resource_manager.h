/* -*- coding: utf-8 -*-
 * Viola全局资源管理器（基于请求）。
 *
 * 命名空间：viola.lang.global_resource_manager
 * （C标识符前缀 viola$lang$global_resource_manager$）。
 * 模型：子线程通过submitRequest发起请求，主线程在waitListener的空闲期间
 * 通过drainRequests执行请求并返回相关数据。
 * 所有接口均在头文件中声明。
 */
#ifndef VIOLA_GLOBAL_RESOURCE_MANAGER_H
#define VIOLA_GLOBAL_RESOURCE_MANAGER_H

#include <stdint.h>
/* 请求的引用计数使用原子类型（viola$lang$atomic_uint32及其操作，
   见runtime.h"原子引用计数"） */
#include "../runtime.h"

/* 前置声明 */
#ifndef _VIOLA_FWD_T_viola$threads$Listener
#define _VIOLA_FWD_T_viola$threads$Listener
typedef struct viola$threads$Listener viola$threads$Listener;
#endif

/* 请求类型编码 */
typedef uint32_t viola$lang$global_resource_manager$RequestType;

/* 请求结构体，其中的第一个成员是请求类型编码，类型为RequestType。
   0.1起包含引用计数（提交方持有初始引用，处理完成后释放）。

   $parent与$$vtable（偏移16）为.ai_changes/0.1/216的"每个对象类型在同一位置都有
   $$vtable"而设：_Request在语言层面是对象类型（wrapper类），语言代码可以把它
   赋给object再对object做动态转换，此时运行期要读偏移16处的类型信息。请求对象
   一律用viola$calloc分配（见各请求的创建点与viola$malloc的约定），故两个字段
   自动为0；本运行库不为请求类型生成类型信息常量（其结构体由C侧定义），故
   $$vtable保持NULL＝"类型不可在运行期表示"——对它的动态转换在运行期判为不符并
   抛出可捕获的异常，而不是按垃圾指针解引用（见runtime.h的约定）。 */
typedef struct viola$lang$global_resource_manager$Request viola$lang$global_resource_manager$Request;
struct viola$lang$global_resource_manager$Request {
    viola$lang$global_resource_manager$RequestType type;
    viola$lang$atomic_uint32 $refCount;
    viola$lang$ptr $parent;
    viola$lang$ptr $$vtable;
};

/* 请求向量表 */
typedef struct viola$lang$global_resource_manager$RequestHandlerVector {
    uint32_t size;
    uint32_t capacity;
    void (**handler)(viola$lang$global_resource_manager$Request *request);
} viola$lang$global_resource_manager$RequestHandlerVector;

/* 请求队列 */
typedef struct viola$lang$global_resource_manager$RequestQueue {
    viola$lang$global_resource_manager$Request **queue;
    uint32_t head;
    uint32_t tail;
    uint32_t size;
    uint32_t capacity;
} viola$lang$global_resource_manager$RequestQueue;

extern viola$lang$global_resource_manager$RequestHandlerVector
    *viola$lang$global_resource_manager$handlerVector; /* 请求向量表实例 */
extern viola$lang$global_resource_manager$RequestQueue
    *viola$lang$global_resource_manager$queue;         /* 请求队列实例 */

/* 处理请求。此函数由主线程调用。 */
void viola$lang$global_resource_manager$handleRequest(viola$lang$global_resource_manager$Request *request);
/* 初始化资源管理器（由运行时统一调用）。 */
void viola$lang$global_resource_manager$init(void);
/* 注册请求处理器。 */
void viola$lang$global_resource_manager$registerHandler(
    viola$lang$global_resource_manager$RequestType type,
    void (*handler)(viola$lang$global_resource_manager$Request *request));
/* 将请求加入请求队列（由各资源模块的子线程调用）。 */
void viola$lang$global_resource_manager$enqueueRequest(viola$lang$global_resource_manager$Request *request);
/* 主线程处理所有待处理请求（在waitListener的空闲期间调用）。 */
void viola$lang$global_resource_manager$drainRequests(void);
/* 0.1新增：以Viola函数（Function结构体）注册请求处理器。
   声明文件见viola/lang/global_resource_manager.vla：
   sq register_request_handler(uint32 request_id, (_Request) -> () handler) -> ();
   可从任意线程调用（登记与派发侧的读取由实现内部的violaHandlerLock串行化，
   见实现文件的说明与.ai_changes/0.1/210二.7）；处理器本身始终在主线程上执行。 */
void viola$lang$global_resource_manager$register_request_handler(
    viola$lang$uint32 request_id, viola$lang$function$Function *handler,
    viola$threads$Listener *listener);
/* 请求析构（引用计数减一，归零时释放） */
void viola$lang$global_resource_manager$Request$__del__$_0(
    viola$lang$global_resource_manager$Request *_this, viola$threads$Listener *listener);

#endif /* VIOLA_GLOBAL_RESOURCE_MANAGER_H */
