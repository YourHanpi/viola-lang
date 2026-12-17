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

   $parent与$$vtable（偏移16）为开发疑问记录216的"每个对象类型在同一位置都有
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

/* 请求队列的**节点**（0.2起请求队列是无锁MPSC链表，见RequestQueue的说明）。
   每个入队的请求包一个节点；request为NULL的节点是队列的**哑元头**
   （见drainRequests与viola$lang$global_resource_manager$init的说明）。 */
typedef struct viola$lang$global_resource_manager$RequestNode
        viola$lang$global_resource_manager$RequestNode;
struct viola$lang$global_resource_manager$RequestNode {
    viola$lang$global_resource_manager$Request *request;
    viola$lang$global_resource_manager$RequestNode *next;  /* 只用原子操作访问（见下） */
};

/* 请求队列（0.2起：**无锁MPSC链表**，281轮按"任务队列改为无锁"的要求改造；
   改前是环形数组+互斥锁s_mutex，见开发疑问记录266二.13的评估与本文件
   enqueueRequest/drainRequests的说明）。

   多生产者（任意线程经enqueueRequest入队）单消费者（仅主线程drainRequests
   出队）。协议：
   - 入队（wait-free）：把新节点原子换入tail（exchange），再把**换出来的旧尾**
     的next置为本节点（release）。换出来的旧尾此后不再被任何生产者写——它是
     "曾经最新的节点"，只有本次入队会写它的next；消费者也只有在它的next已被
     写入（非NULL）后才会越过它、释放它，故没有释放后使用。
   - 出队（仅主线程，单消费者）：head永远指向一个存活节点（哑元或已取走请求
     但尚被链表引用的节点）；读head->next（acquire），为NULL即队空；否则推进
     head并释放旧head——旧head的next已被某个生产者写入（这正是它能被越过的
     原因），生产者写完next即不再碰它，释放安全。
   - 内存序：生产者写request字段后经exchange（seq_cst）发布节点、再以release
     写前驱的next；消费者以acquire读next，故节点内容对消费者可见（release/
     acquire在每条链边上配对）。
   - 唤醒不内建：入队方不在此唤醒主线程（提交方先调isMainThread再入队的既有
     约定不变，见threads.h的说明）；"入队发生在主线程检查队空之后"的请求由
     下一次drain处理——与改前互斥锁版本完全相同（锁并不消除该窗口），等待
     双方都有界轮询（VIOLA_THREADS_WAIT_POLL_MS），进度不受影响。
   - 无界：链表按需分配，与改前"满即翻倍扩容"的语义等价（原来也没有上限）；
     分配失败仍走viola$outOfMemory报错后崩溃（见开发疑问记录205/206，
     静默丢弃会让提交方永久等待）。

   head只有消费者读写；tail只有生产者交换；next只有"把它换出tail的那一个
   生产者"写、消费者读——三者都不需要锁。 */
typedef struct viola$lang$global_resource_manager$RequestQueue {
    viola$lang$global_resource_manager$RequestNode *head;  /* 哑元/最旧节点；仅消费者推进 */
    viola$lang$global_resource_manager$RequestNode *tail;  /* 最新节点；仅生产者exchange */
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
   见实现文件的说明与开发疑问记录210二.7）；处理器本身始终在主线程上执行。 */
void viola$lang$global_resource_manager$register_request_handler(
    viola$lang$uint32 request_id, viola$lang$function$Function *handler,
    viola$threads$Listener *listener);
/* 请求析构（引用计数减一，归零时释放） */
void viola$lang$global_resource_manager$Request$__del__$_0(
    viola$lang$global_resource_manager$Request *_this, viola$threads$Listener *listener);

#endif /* VIOLA_GLOBAL_RESOURCE_MANAGER_H */
