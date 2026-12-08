/* -*- coding: utf-8 -*-
 * Viola全局资源管理器（基于请求）实现。
 *
 * 模型：子线程通过enqueueRequest发起请求，主线程在waitListener的空闲期间
 * 通过drainRequests执行请求并返回相关数据。
 */
#include "global_resource_manager.h"
#include "../threads.h"

#include <pthread.h>
#include <stdlib.h>

/* ================= 全局状态 ================= */
viola$lang$global_resource_manager$RequestHandlerVector
    *viola$lang$global_resource_manager$handlerVector = NULL;
viola$lang$global_resource_manager$RequestQueue
    *viola$lang$global_resource_manager$queue = NULL;

static pthread_mutex_t s_mutex = PTHREAD_MUTEX_INITIALIZER;

/* 初始化状态机：0=未初始化，1=初始化中，2=已初始化。
   init()会经initListener()回调到threads.ensureRuntime()，后者又会
   回调init()，形成相互递归；以状态机保证幂等，递归重入时直接返回，
   避免重复分配与泄漏（见.ai_changes/0.1/#100）。 */
static int s_initState = 0;

/* 0.1新增：以Viola函数注册的请求处理器表（按request_id索引） */
static viola$lang$function$Function **s_violaHandlers = NULL;
static uint32_t s_violaHandlerCapacity = 0;
/* 请求处理器分发时使用的监听器（请求由主线程执行） */
static viola$threads$Listener s_handlerListener;

/* 请求处理器登记表与其分发入口（handlerVector）的锁
   （见.ai_changes/0.1/210二.7："加锁即可"）。

   保护对象：
   - s_violaHandlers / s_violaHandlerCapacity（Viola级处理器表）；
   - handlerVector 的槽位写入与扩容——原先前者只由init()在单线程阶段写，
     0.1起经register_request_handler的调用点也能被**任意线程**写，而派发侧
     （handleRequest，主线程）读同一个数组。
   被保护的竞态（无锁时的三条路径）：
   (a) 首次登记时"先写s_violaHandlerCapacity=16、后写s_violaHandlers=calloc(...)"，
       派发侧可能读到capacity>0而数组指针仍为NULL → 空指针解引用（反过来多线程
       同时走这一分支还会重复分配，先分配的那块无人引用，泄漏）。此窗口**只由
       代码论证确认**：要安全压到它，派发侧的请求号必须<16，而1..6是io模块的
       原生请求号、7..15是handlerVector里从未写入的槽位（mallocArray不零初始化，
       读出来是垃圾函数指针），压测会先踩到与竞态无关的崩溃（见探针
       p210B_reg的文件头说明）；
   (b) 扩容的realloc释放旧块之后、新指针写入之前，派发侧可能读到旧块 →
       释放后使用（槽位里的函数指针是垃圾值，据此调用即崩），两个线程也可能
       同时进入扩容循环、对同一个旧指针二次realloc → 堆破坏（探针的Phase B2
       把这一条压到必现）；
   (c) 槽位的纯写-读竞态（C11上是数据竞争；x86上通常表现为派发读到旧值）。

   锁序：本锁是**叶子锁**。
   - 获取它的调用点都不持有任何其它锁：register_request_handler由生成的代码
     直接调用（用户代码路径，不持运行库的锁）；派发侧的handleRequest由主线程的
     drainRequests调用，后者在进入handleRequest之前已释放s_mutex
     （见drainRequests），threads.c的三个调用点（waitListener、removeWorkers、
     reportPendingExceptions）也都在无锁状态下调用它。
   - 持锁期间**不获取任何其它锁**、**不调用任何用户代码**：登记路径只做内存分配
     与写入（分配走viola$realloc/calloc，失败即报错终止，不回调Viola层）；派发
     路径只在锁内取快照，出锁后才调用处理器（见violaHandlerDispatch与
     handleRequest）。
   故本锁与线程模块的s_workerMutex/s_queueMutex/s_registryLock（见threads.c的
   锁序说明）、本文件的队列锁s_mutex都不会嵌套，不成环；重入也不发生
   （处理器在出锁后被调用，即使处理器内部再调用register_request_handler，
   此刻本锁已释放）。

   快照出锁后仍然安全（这是"持锁拷贝快照、出锁再调用"能成立的关键）：表项一经
   登记即由本表永久持有一份引用计数，且**本表从不释放条目**（见
   register_request_handler的说明），故并发登记既不会让已登记的条目消失、也不会
   让函数值被回收；处理器的syncPtr/$capture在函数值创建时写入、此后不再改写
   （见编译器生成的Function结构体初始化），出锁后再读它们没有竞态。

   不会漏派发：登记路径在**同一次持锁**内先写表项、再登记分发入口
   （registerHandler），派发侧也在锁内读取两者（handleRequest读分发入口、
   violaHandlerDispatch读表项），故"分发入口可见 ⇒ 表项已写好"这一顺序对
   任何持锁的读者都成立；若派发在登记完成前取走快照，读到的是旧值（NULL或
   先前登记的处理器），那是"登记尚未生效"的正常语义。派发不做全表遍历
   （只按请求号取一个槽位），故也不存在"遍历期间表被改写"的问题。

   退出/清理路径：本表随进程存续，代码里**没有**释放表或其条目的路径
   （init分配、之后只增不减），故没有"表被释放时与登记/派发并发"的窗口。
   若将来要加释放（例如运行时关闭时清理），必须在同一把锁内清空并置NULL，
   且派发侧的快照仍因"表持有计数"而安全。 */
static pthread_mutex_t s_violaHandlerLock = PTHREAD_MUTEX_INITIALIZER;

/* 处理器抛出的异常：Viola处理器把未捕获的异常留在分发监听器上（生成的函数序言
   与各检查点都读写listener->exception）。
   过去此处既不检查也不清理，于是异常一直残留在静态监听器里，后果有两个：
   - **下一个**被派发的处理器带着这个陈旧异常进入，执行到第一处检查就提前退出，
     处理器剩余语句被静默跳过（本次探查实测到：一个处理器抛异常后，紧接着派发的
     另一个处理器只执行了第一条语句）；
   - 异常对象泄漏，提交方（等待请求完成的工作线程）无从得知。
   现取走异常、清空监听器，再把它交给线程模块的**统一报告点**
   （viola$threads$reportUncaught）：它写一行`viola: <消息>`到stderr并释放异常。
   本处原先自带一套报告（取消息文本、fprintf、各自析构），文案是
   "unhandled request handler exception: %s\n"——与另外两处报告点（程序入口、
   reportPendingExceptions的兜底路径）不同形（见.ai_changes/0.1/221二.9的答复
   "可以统一。直接由所有者修改即可"）。统一后三处同形，被catch的异常仍不写
   stderr（219口径不变：只有"最终未被catch"的异常才经报告点）。
   listener传本分发监听器（**非NULL**）：报告点的销毁据此按对象的实际类型虚分派
   （见lang/exception.c的转发前缀），子类的析构体得以执行——传NULL时只做基类释放。
   派发**前后各清一次**：前一次保证处理器从干净状态进入，后一次报告本次处理器
   留下的异常。报告过程中析构体若又抛出，新异常留在同一个监听器上，由下一次
   派发的前置清理报告（故本函数自身不会再递归报告）。见.ai_changes/0.1/209与221。 */
static void reportHandlerException(void) {
    viola$lang$exception$Exception *exception = s_handlerListener.exception;
    if (exception == NULL) {
        return;
    }
    s_handlerListener.exception = NULL;
    viola$threads$reportUncaught(exception, &s_handlerListener);
}

/* 将Viola处理器的调用适配为C层请求处理器 */
static void violaHandlerDispatch(viola$lang$global_resource_manager$Request *request) {
    viola$lang$function$Function *fn = NULL;
    /* 持锁只取快照，**出锁后**才调用处理器（锁序见s_violaHandlerLock）：
       处理器是用户代码，可能再调用register_request_handler、再入资源管理器或
       调用线程接口，持锁调用会把本锁与它们串起来（也可能死锁）。 */
    pthread_mutex_lock(&s_violaHandlerLock);
    if (request->type < s_violaHandlerCapacity) {
        fn = s_violaHandlers[request->type];
    }
    pthread_mutex_unlock(&s_violaHandlerLock);
    if (fn != NULL && fn->syncPtr != NULL) {
        reportHandlerException();   /* 清掉上次派发残留的异常，保证处理器从干净状态进入 */
        ((void (*)(viola$lang$global_resource_manager$Request *,
                   viola$threads$Listener *, void *))fn->syncPtr)(
            request, &s_handlerListener, fn->$capture);
        reportHandlerException();   /* 处理器未捕获的异常：报告并清理（见其说明） */
    }
}

void viola$lang$global_resource_manager$init(void) {
    /* 幂等：已初始化或正在初始化（递归重入）时直接返回 */
    if (s_initState != 0) {
        return;
    }
    s_initState = 1;
    /* 分配一律走OOM助手：失败时打印诊断并立即终止，不留空指针
       （见.ai_changes/0.1/207五.2） */
    viola$lang$global_resource_manager$handlerVector =
        (viola$lang$global_resource_manager$RequestHandlerVector *)viola$malloc(
            sizeof(viola$lang$global_resource_manager$RequestHandlerVector));
    viola$lang$global_resource_manager$handlerVector->size = 0;
    viola$lang$global_resource_manager$handlerVector->capacity = 16;
    viola$lang$global_resource_manager$handlerVector->handler =
        (void (**)(viola$lang$global_resource_manager$Request *))viola$calloc(
            16, sizeof(void (*)(viola$lang$global_resource_manager$Request *)));
    viola$lang$global_resource_manager$queue =
        (viola$lang$global_resource_manager$RequestQueue *)viola$malloc(
            sizeof(viola$lang$global_resource_manager$RequestQueue));
    viola$lang$global_resource_manager$queue->capacity = 64;
    viola$lang$global_resource_manager$queue->queue =
        (viola$lang$global_resource_manager$Request **)viola$mallocArray(
            64, sizeof(viola$lang$global_resource_manager$Request *));
    viola$lang$global_resource_manager$queue->head = 0;
    viola$lang$global_resource_manager$queue->tail = 0;
    viola$lang$global_resource_manager$queue->size = 0;
    /* 请求处理器分发监听器（请求在主线程执行）。
       此处会回调threads.ensureRuntime()，进而递归调用本函数；
       s_initState已为1，递归调用直接返回，不会重复分配。 */
    viola$threads$initListener(&s_handlerListener, 0);
    /* 注册各资源模块的请求处理器 */
    viola$io$registerFileHandlers();
    viola$os$registerOsHandlers();
    viola$os$path$registerPathHandlers();
    s_initState = 2;
}

void viola$lang$global_resource_manager$handleRequest(
        viola$lang$global_resource_manager$Request *request) {
    /* 未初始化、未注册处理器或类型越界时静默丢弃。
       handlerVector->handler的realloc新增区间未清零，size以外的槽位
       是垃圾值；注册表未初始化（未调用init）时handlerVector为NULL
       （见.ai_changes/0.1/#100）。
       读取在s_violaHandlerLock内取快照（数组可能正被别的线程经
       register_request_handler扩容/改写，见该锁的说明），出锁后再调用。 */
    if (request == NULL) {
        return;
    }
    void (*handler)(viola$lang$global_resource_manager$Request *) = NULL;
    pthread_mutex_lock(&s_violaHandlerLock);
    if (viola$lang$global_resource_manager$handlerVector == NULL ||
        request->type >= viola$lang$global_resource_manager$handlerVector->size) {
        pthread_mutex_unlock(&s_violaHandlerLock);
        return;
    }
    handler = viola$lang$global_resource_manager$handlerVector->handler[request->type];
    pthread_mutex_unlock(&s_violaHandlerLock);
    if (handler == NULL) {
        return;
    }
    handler(request);
}

/* 登记一个C层请求处理器。写入与扩容由s_violaHandlerLock保护：
   本函数被并发调用的唯一路径是register_request_handler（任意线程），
   那里已持锁；其余调用点是init()在单线程阶段注册各资源模块的处理器
   （此时工作线程尚未创建，也没有派发在跑）。 */
void viola$lang$global_resource_manager$registerHandler(
        viola$lang$global_resource_manager$RequestType type,
        void (*handler)(viola$lang$global_resource_manager$Request *request)) {
    if (type >= viola$lang$global_resource_manager$handlerVector->capacity) {
        uint32_t newCapacity = viola$lang$global_resource_manager$handlerVector->capacity;
        while (type >= newCapacity) {
            newCapacity *= 2;
        }
        /* 扩容无回退：失败后紧随的handler[type]写入即解引用空指针，
           故用viola$realloc（见.ai_changes/0.1/207五.2） */
        viola$lang$global_resource_manager$handlerVector->handler =
            (void (**)(viola$lang$global_resource_manager$Request *))viola$realloc(
                viola$lang$global_resource_manager$handlerVector->handler,
                sizeof(void (*)(viola$lang$global_resource_manager$Request *)) *
                    (size_t)newCapacity);
        /* 新增区间清零（见.ai_changes/0.1/210五）：未登记的槽位必须是NULL。
           不清零时它们是realloc刚拿到的垃圾值，而handleRequest只用
           "type >= size"与"handler == NULL"判定可否派发——一个"号小于size但
           从未登记"的请求（例如用户登记了请求号1000，则size=1001，而7..999
           都是空槽）会带着垃圾函数指针走到handler(request)处，直接跳到无效地址。 */
        memset(viola$lang$global_resource_manager$handlerVector->handler +
                   viola$lang$global_resource_manager$handlerVector->capacity,
               0,
               sizeof(void (*)(viola$lang$global_resource_manager$Request *)) *
                   (size_t)(newCapacity - viola$lang$global_resource_manager$handlerVector->capacity));
        viola$lang$global_resource_manager$handlerVector->capacity = newCapacity;
    }
    viola$lang$global_resource_manager$handlerVector->handler[type] = handler;
    if (type + 1 > viola$lang$global_resource_manager$handlerVector->size) {
        viola$lang$global_resource_manager$handlerVector->size = type + 1;
    }
}

void viola$lang$global_resource_manager$enqueueRequest(
        viola$lang$global_resource_manager$Request *request) {
    pthread_mutex_lock(&s_mutex);
    if (viola$lang$global_resource_manager$queue->size >=
        viola$lang$global_resource_manager$queue->capacity) {
        uint32_t newCapacity = viola$lang$global_resource_manager$queue->capacity * 2;
        /* 新队列无回退（失败后循环立即向空指针复制），见.ai_changes/0.1/207五.2 */
        viola$lang$global_resource_manager$Request **newQueue =
            (viola$lang$global_resource_manager$Request **)viola$mallocArray(
                newCapacity, sizeof(viola$lang$global_resource_manager$Request *));
        for (uint32_t i = 0; i < viola$lang$global_resource_manager$queue->size; i++) {
            newQueue[i] = viola$lang$global_resource_manager$queue->queue[
                (viola$lang$global_resource_manager$queue->head + i) %
                viola$lang$global_resource_manager$queue->capacity];
        }
        free(viola$lang$global_resource_manager$queue->queue);
        viola$lang$global_resource_manager$queue->queue = newQueue;
        viola$lang$global_resource_manager$queue->head = 0;
        viola$lang$global_resource_manager$queue->tail =
            viola$lang$global_resource_manager$queue->size;
        viola$lang$global_resource_manager$queue->capacity = newCapacity;
    }
    viola$lang$global_resource_manager$queue->queue[
        viola$lang$global_resource_manager$queue->tail] = request;
    viola$lang$global_resource_manager$queue->tail =
        (viola$lang$global_resource_manager$queue->tail + 1) %
        viola$lang$global_resource_manager$queue->capacity;
    viola$lang$global_resource_manager$queue->size++;
    pthread_mutex_unlock(&s_mutex);
}

void viola$lang$global_resource_manager$drainRequests(void) {
    while (viola$lang$global_resource_manager$queue != NULL) {
        pthread_mutex_lock(&s_mutex);
        if (viola$lang$global_resource_manager$queue->size == 0) {
            pthread_mutex_unlock(&s_mutex);
            break;
        }
        viola$lang$global_resource_manager$Request *request =
            viola$lang$global_resource_manager$queue->queue[
                viola$lang$global_resource_manager$queue->head];
        viola$lang$global_resource_manager$queue->head =
            (viola$lang$global_resource_manager$queue->head + 1) %
            viola$lang$global_resource_manager$queue->capacity;
        viola$lang$global_resource_manager$queue->size--;
        pthread_mutex_unlock(&s_mutex);
        /* 引用计数为0的请求在入队时由调用方清零（如文件请求由提交方自行释放），
           仅在请求携带引用计数（>0）时由管理器释放。
           必须在执行处理器之前读取并递减：处理器末尾会置done=1，提交方
           （等待中的工作线程）随即可能释放该请求，之后再访问它即为
           释放后使用——读到已回收内存中的非零值会对该内存递减，
           并可能再次free，造成堆破坏（见.ai_changes/0.1/126）。 */
        viola$lang$uint32 refCount = viola$lang$refcount_get(&request->$refCount);
        if (refCount > 0) {
            viola$lang$refcount_dec(&request->$refCount);
        }
        viola$lang$global_resource_manager$handleRequest(request);
        if (refCount == 1) {
            free(request);
        }
    }
}

/* 0.1新增：以Viola函数注册请求处理器。
   全过程（表分配/扩容/写入 + 分发入口登记）持s_violaHandlerLock：本函数可被任意
   线程调用，而主线程可能正在派发（见该锁的说明；用户答复见.ai_changes/0.1/210二.7）。 */
void viola$lang$global_resource_manager$register_request_handler(
        viola$lang$uint32 request_id, viola$lang$function$Function *handler,
        viola$threads$Listener *listener) {
    (void)listener;
    if (handler == NULL) {
        return;
    }
    pthread_mutex_lock(&s_violaHandlerLock);
    if (s_violaHandlers == NULL) {
        /* 先分配、后发布capacity：反过来（改前的顺序）会让派发侧读到
           "capacity已就位而数组仍为NULL"，见s_violaHandlerLock的说明(a)。 */
        uint32_t initialCapacity = 16;
        /* 零初始化用viola$calloc（见.ai_changes/0.1/207五.2） */
        viola$lang$function$Function **table =
            (viola$lang$function$Function **)viola$calloc(
                (size_t)initialCapacity, sizeof(viola$lang$function$Function *));
        s_violaHandlerCapacity = initialCapacity;
        s_violaHandlers = table;
    }
    while (request_id >= s_violaHandlerCapacity) {
        uint32_t newCapacity = s_violaHandlerCapacity * 2;
        viola$lang$function$Function **grown =
            (viola$lang$function$Function **)viola$realloc(
                s_violaHandlers,
                sizeof(viola$lang$function$Function *) * (size_t)newCapacity);
        memset(grown + s_violaHandlerCapacity, 0,
               sizeof(viola$lang$function$Function *) * (newCapacity - s_violaHandlerCapacity));
        /* 先写新数组、后发布新容量：派发侧在锁内读，不会看到"容量已变大而
           数组还是旧的"这一中间态（见s_violaHandlerLock的说明(b)）。 */
        s_violaHandlers = grown;
        s_violaHandlerCapacity = newCapacity;
    }
    /* 处理器表长期持有该函数值：计一次数，否则调用方释放自己的实参槽位后
       表中留下悬空指针（派发时读取$syncPtr即释放后使用）。
       本表不释放条目，故此计数不与之配对（随进程存续，见.ai_changes/0.1/190）。
       计数在**发布表项之前**完成：派发侧只在锁内读表项，出锁时该函数值必然
       已被表持有（快照出锁后可安全使用，见s_violaHandlerLock的说明）。 */
    viola$lang$refcount_inc(&handler->$refCount);
    s_violaHandlers[request_id] = handler;
    viola$lang$global_resource_manager$registerHandler(request_id, violaHandlerDispatch);
    pthread_mutex_unlock(&s_violaHandlerLock);
}

/* 请求析构：引用计数减一，归零时释放 */
void viola$lang$global_resource_manager$Request$__del__$_0(
        viola$lang$global_resource_manager$Request *_this, viola$threads$Listener *listener) {
    (void)listener;
    if (_this == NULL) {
        return;
    }
    if (viola$lang$refcount_get(&_this->$refCount) > 0) {
        if (viola$lang$refcount_dec(&_this->$refCount) == 0) {
            free(_this);
        }
    }
}
