/* -*- coding: utf-8 -*-
 * Viola线程调度系统。
 *
 * 命名空间：viola.threads（C标识符前缀 viola$threads$）。
 * 所有接口均在头文件中声明。
 */
#ifndef VIOLA_THREADS_H
#define VIOLA_THREADS_H

#include <stdint.h>

/* 前置声明（带与runtime.h及各模块头文件一致的include guard，
   避免同一编译单元内的重复typedef，见.ai_changes/0.1/197一.7） */
#ifndef _VIOLA_FWD_T_viola$lang$exception$Exception
#define _VIOLA_FWD_T_viola$lang$exception$Exception
typedef struct viola$lang$exception$Exception viola$lang$exception$Exception;
#endif
#ifndef _VIOLA_FWD_T_viola$lang$string
#define _VIOLA_FWD_T_viola$lang$string
typedef struct viola$lang$string viola$lang$string;
#endif
#ifndef _VIOLA_FWD_T_viola$threads$Listener
#define _VIOLA_FWD_T_viola$threads$Listener
typedef struct viola$threads$Listener viola$threads$Listener;
#endif

/* 函数调用 */
typedef struct viola$threads$FuncCall viola$threads$FuncCall;
struct viola$threads$FuncCall {
    void *args;                              /* 参数元组 */
    void *rets;                              /* 返回元组（无返回值时为NULL） */
    void *func;                              /* 被调用的函数（$async形式） */
    struct viola$threads$Listener *listener; /* 关联的任务监听器 */
};

/* 任务监听器 */
#ifndef _VIOLA_CLASS_T_viola$threads$Listener
#define _VIOLA_CLASS_T_viola$threads$Listener
struct viola$threads$Listener {
    viola$lang$exception$Exception *exception; /* 当前异常；无异常时为NULL */
    viola$lang$uint32 currentThreadId;       /* 当前执行线程 */
    volatile uint8_t done;                   /* 任务是否已完成。
                                                读写一律走原子：完成方
                                                （workerMain/stealOneTask）用release
                                                存储，等待方（waitListener/
                                                reportPendingExceptions）用acquire
                                                读——等待方在s_queueCond的阻塞等待
                                                之外还会无锁读它（见threads.c），
                                                原子访问既给"done=1以后任务的副作用
                                                均可见"一个正式依据，也消掉TSan对
                                                这条锁外读的竞争报告（见.ai_changes/0.1/
                                                241的TSan复核）。 */
};
#endif

/* 调试标记（traceback） */
typedef struct viola$threads$Mark {
    void *path;                              /* 源文件路径字符串 */
    viola$lang$uint32 line;                  /* 行号 */
    viola$lang$string *text;                 /* 文本 */
} viola$threads$Mark;

/* 线程A栈：存放traceback字符串指针。调用函数时压栈，函数返回时退栈。 */
typedef struct viola$threads$StackA {
    viola$lang$uint32 size;
    viola$lang$uint32 capacity;
    viola$threads$Mark **stack;
} viola$threads$StackA;

/* 线程信息 */
typedef struct viola$threads$ThreadInfo {
    viola$lang$uint32 targetStackASize;      /* 切换线程时，目标线程栈A的大小 */
    viola$lang$uint32 targetThreadId;        /* 目标线程ID */
    viola$lang$uint64 stackASize;            /* 当前线程栈A的大小 */
} viola$threads$ThreadInfo;

/* 线程B栈：存放ThreadInfo结构体指针。调用异步函数时压栈，异步函数返回时退栈。 */
typedef struct viola$threads$StackB {
    viola$lang$uint32 size;
    viola$lang$uint32 capacity;
    viola$threads$ThreadInfo *stack;
} viola$threads$StackB;

/* 线程 */
typedef struct viola$threads$Thread {
    viola$threads$StackA *stackA;
    viola$threads$StackB *stackB;
} viola$threads$Thread;

/* 任务队列 */
typedef struct viola$threads$TaskQueue {
    viola$threads$FuncCall **queue;
    viola$lang$uint32 head;
    viola$lang$uint32 tail;
    viola$lang$uint32 size;
    viola$lang$uint32 capacity;
} viola$threads$TaskQueue;

/* 线程实例数组（下标即线程号，0为主线程）与线程数量。
   二者由threads.c内部的读写锁保护（见s_registryLock）：此处的extern仅为
   threads.c自身与调试所用，其它代码不要直接按下标访问——增删线程会换掉数组块，
   无锁访问会读到已释放的块；取某线程的对象请经threads.c内的查找（见lookupThread）。 */
extern viola$threads$Thread **viola$threads$threads;   /* 线程实例数组 */
extern viola$lang$uint32 viola$threads$threadsNum;     /* 线程数量 */
extern viola$threads$TaskQueue *viola$threads$queue;   /* 任务队列实例 */

/* 添加线程。此函数提供Viola接口。
   立即把**期望线程数**加上num（原子操作，任意线程可做），实际线程数随之收敛：
   缺少的线程由主线程创建。工作线程上的添加由主线程**顺手兑现**：工作线程发出请求
   时记下"有待处理请求"，主线程在下一个兑现点（任何线程接口调用——**包括纯查询**
   ——、生成代码的栈操作助手、等待监听器的循环）兑现它，因此不需要主线程恰好再次
   进入调度（见.ai_changes/0.1/209与threads.c的convergeRequests）。
   边界：期望数在UINT32_MAX处饱和（不回绕）；创建失败（系统资源不足）时本次
   收敛停止，期望数不回退——实际线程数以getThreadsNum为准（失败会在stderr上
   留一条"viola: cannot create worker thread: ..."）。
   见threads.c的addExpectedThreadsNum/convergeThreadCount。 */
void viola$threads$addThread(viola$lang$uint32 num, viola$threads$Listener *listener);
/* 删除线程。此函数提供Viola接口。
   立即把期望线程数减去num（不低于1：主线程不可删除；num大到越过下限时期望数
   停在下限，不会回绕——见threads.c的subExpectedThreadsNum）；实际的删除由主线程
   执行：先让目标线程暂时停止领取任务，再等它们跑完手上正在执行的任务后逐个退役，
   等待上限为VIOLA_THREADS_REMOVE_WAIT_MS毫秒（编译期可覆盖，见threads.c）。
   工作线程上的删除同样由主线程**顺手兑现**（见addThread的说明）：兑现点上的这次
   收敛**不等待**（等待上限按0处理，免得阻塞热路径），目标线程正忙时改为退避后重试
   （退避VIOLA_THREADS_REQUEST_RETRY_MS毫秒，见threads.c），故收敛有界但比
   主线程自己发起的删除稍慢。
   因此删除既不即时也不有序，实际线程数以getThreadsNum为准
   （见threads.c的removeWorkers）。
   删除只保证不打断正在执行的任务，**不保证**任务队列里尚未被领取的任务会被执行：
   任务队列是所有工作线程共享的，删到只剩主线程后，队列里剩下的异步任务在一段
   时间内没人执行。其中**正在被等待**的那部分自第223轮起会由等待它的主线程自己
   代做（等待循环里主线程与工作线程走同一套领取逻辑，见threads.c的stealOneTask
   与.ai_changes/0.1/223二.9的答复"考虑主线程代做任务"）：原先 setThreadsNum(1) 后
   `async int v = twice(21); print(v)` 会在取值处永久自旋、没有任何诊断，现在会
   正常跑完。第260轮评估过"主线程在**删除等待本身**里也代做队列任务"（开发
   疑问记录64二·1的答复"阻塞时去任务队列取任务执行"），默认**不启用**：
   删除等待是有界操作，执行队列任务会让 VIOLA_THREADS_REMOVE_WAIT_MS 的上限
   失效，且可能自锁（任务等待"删除之后"才置位的标志；实测见.ai_changes/0.1/
   260五·F1）。需要该行为的调用方可在编译运行库时定义
   `VIOLA_THREADS_REMOVE_WAIT_STEAL=1`，并自行保证队列任务会返回。
   没有被任何线程等待、且在删除返回之后才入队的任务，删光工作线程后仍然无人
   执行——这一条不变（既有行为，见.ai_changes/0.1/203一.1(f)）。 */
void viola$threads$delThread(viola$lang$uint32 num, viola$threads$Listener *listener);
/* 将函数调用加入任务队列。队列满时按2倍容量扩容。
   分配失败（内存不足，或容量翻倍到会回绕）时**不**丢弃任务：向stderr打印一条
   "viola: out of memory in ..."后abort()——静默丢弃会让等待该任务的线程永久
   自旋，带着空指针继续执行则会踩坏堆（见runtime.h的viola$outOfMemory与
   .ai_changes/0.1/205/206）。 */
void viola$threads$enqueue(viola$threads$FuncCall *call);
/* 在**调用方线程**上就地执行一个已构造好的异步调用（不经过任务队列）：
   与workerMain同一口径调用任务的$async包装，执行完把listener->done置1
   （release），调用方随后的waitListener立即返回、任务的所有副作用对调用方
   可见（见.ai_changes/0.1/245二.9与manual_zh的"unsafe与wrapper"一节）。

   用途：编译器为"实参（含接收者）静态类型是接口、动态类型只有运行期才知道
   是不是wrapper/unsafe类实现"的异步调用点生成"运行期串行化"分支——先按
   viola$lang$isUnsafeManagedObject逐个判候选实参对象，命中则调用本函数就地
   执行（与静态判据命中时"退化为同步执行"同一语义：这次调用内涉及该对象的
   全部操作由同一线程执行），未命中则照常enqueue（真异步）。

   listener->currentThreadId由生成代码在initListener时初始化为**调用方**的
   线程号（`initListener(新listener, 外层listener->currentThreadId)`），故被调方
   体内的栈操作（pushStackA/popStackA）与异常上报都落在本线程上，无需改写。
   任务异常不在本函数处理：运行库把它记在listener上（与workerMain一致），
   由调用方随后的waitListener取回。 */
void viola$threads$executeInline(viola$threads$FuncCall *call);
/* 把一次"必须由对象的创建线程完成"的调用提交给所有者线程并在当前线程上
   **阻塞等待**其完成（actor式代为执行，见.ai_changes/0.1/63二·1的答复(c)与
   .ai_changes/0.1/259三.1）。

   背景：wrapper/unsafe对象绑定到创建它的线程（第258轮），原实现让其它线程的
   方法调用直接抛RuntimeException。按第259轮的口径，跨线程调用不再拒绝，而是
   **转交给所有者线程执行**：调用方阻塞，所有者按自己的节奏执行，调用返回时
   全部副作用（含返回槽位与异常）对调用方可见。语义仍是"对象的方法由创建它的
   线程完成"，只是"完成"包含了代做。

   调用约定：
   - func按通用任务签名`void (void *args, void *rets, Listener *listener)`调用，
     与enqueue/workerMain一致；args/rets/args指向的对象在等待期间必须保持有效
     （生成代码用**调用方栈上**的实参结构体与本函数的返回槽位，等待保证其存活）。
   - listener是**调用方自己的**监听器：被调方在所有者线程上直接读写它（异常写
     进listener->exception，A栈按listener->currentThreadId压/弹）。本函数在
     等待前后保存/恢复listener->currentThreadId，调用方随后按普通的同步调用
     对待返回值与异常。
   - ownerToken是对象的$ownerThread（0=未知线程/不跟踪；1=主线程；其余=工作
     线程的令牌）。ownerToken==0或等于当前线程令牌时**就地执行**（不排队）。
     所有者线程已经退役（令牌找不到、或该线程正在退出）时无法代做：按
     RuntimeException上报一条"owning thread has exited"（报文含what与源位置），
     被调方不执行。被调方在所有者线程上执行时，方法入口的所有权守卫自然通过
     （当前令牌==对象令牌），不会递归代做。
   - what是"<类>.<方法>"（或析构的"<类>.__del__"），只用于诊断与拒绝报文；
     file/line为调用点源位置。

   等待期间本线程（若无活可干）会**服务自己的收件箱**（见下）、主线程还会排空
   全局资源请求：委托链A->B->A不会自锁——每一方等的是对方的收件箱，而等待方
   都会把自己的收件箱做掉。确认长期无人执行时按分钟级节奏写一条`viola: waited
   ... for the owning thread ...`诊断（只诊断，不超时终止）。

   **嵌套深度上限**：每层跨线程委托在本线程的C栈上都是一帧，环状/深链委托
   （A<->B互调）最终会耗尽C栈。本线程的嵌套层数达到
   VIOLA_THREADS_DELEGATION_DEPTH_MAX（默认2048，编译期可覆盖）时，本函数按
   可捕获的RuntimeException上报（报文含`delegation nesting limit`并提示调用链
   可能是环）并放弃该次调用——而不是让进程以0xC00000FD静默崩溃。析构委托
   在该情形下就地执行实现（对象必须被回收）；到达上限后异常沿整条委托链传播，
   深度计数随各层返回归还，之后的委托照常工作。

   每个工作线程有自己的任务收件箱（WorkerSlot.inbox），主线程有s_mainInbox；
   线程领取任务时**先查自己的收件箱、再查公共任务队列**（按答复(c)的口径）。
   收件箱只存放代做的调用（delegateCall与析构委托）；普通async任务仍进公共
   队列。
   自第260轮起，工作线程在**纯计算中**也会在生成代码的每个函数调用/返回
   （收敛点，见threads.c的convergeRequests与pushStackA的说明）上服务自己的
   收件箱（.ai_changes/0.1/64二·2的答复"可以"）：所有者不再必须等整个任务算完才
   执行别人的委托。与主线程的收敛点服务（二·1）同一语义——用户可见的插入执行
   点扩展到任意调用边界，被执行的调用可能与本线程当前语句正在读写的状态交错；
   编译期可用VIOLA_THREADS_WORKER_CONVERGE_POINTS=0退回第259轮的行为。 */
void viola$threads$delegateCall(viola$lang$uint64 ownerToken,
                                void (*func)(void *, void *, viola$threads$Listener *),
                                void *args, void *rets,
                                viola$threads$Listener *listener,
                                const char *what, const char *file,
                                viola$lang$uint32 line);
/* 析构体在**所有者线程**上执行的委托（.ai_changes/0.1/63二·2的答复(iii)与
   .ai_changes/0.1/259三.2）：编译器为受管类生成的析构入口在入口处调用本函数。

   与delegateCall的区别只在"所有者不可用"时的处理：析构不能拒绝（拒绝会让
   对象永不回收、并在清理路径上再抛一个异常），故ownerToken为0、所有者已退役、
   或ownerToken==当前令牌时一律**就地执行**（既是第258轮之前的既有行为，也是
   "退役线程的对象只能被释放"的落实）。其余情形与delegateCall相同：提交给
   所有者线程、阻塞等待，析构体里的方法调用在所有者线程上自然通过所有权守卫。
   func按通用任务签名调用，args是对象指针（生成代码为每个析构入口生成的
   适配函数把它转回静态类型），rets为NULL。 */
void viola$threads$delegateDestructor(viola$lang$uint64 ownerToken,
                                      void (*func)(void *, void *, viola$threads$Listener *),
                                      void *args,
                                      viola$threads$Listener *listener,
                                      const char *what, const char *file,
                                      viola$lang$uint32 line);
/* 获取**实际**线程数量（含主线程）。此函数提供Viola接口。
   它是权威值，但可能暂时高于期望数（删除不即时，见delThread）；
   增删请求生效后的数量见getExpectedThreadsNum。
   纯查询也是兑现点：主线程调用它时会顺手兑现待处理的增删请求
   （见.ai_changes/0.1/209与threads.c的convergeRequests），故"轮询观察"本身
   就能推进收敛，无需再调用别的线程接口。 */
void viola$threads$getThreadsNum(viola$lang$uint32 *result, viola$threads$Listener *listener);
/* 获取增删请求生效后的**期望**线程数量（含主线程）。此函数提供Viola接口。
   由addThread/delThread/setThreadsNum在请求方立即更新（原子变量，
   见threads.c的s_expectedNum）；实际线程数向它收敛。
   与getThreadsNum一样，主线程上调用它也是兑现点（工作线程上不是——兑现只由
   主线程做，其它线程读到的期望数是"已登记但可能尚未兑现"的值）。 */
void viola$threads$getExpectedThreadsNum(viola$lang$uint32 *result,
                                         viola$threads$Listener *listener);
/* 初始化任务监听器。senderThreadId指的是发出任务的线程ID。 */
void viola$threads$initListener(viola$threads$Listener *listener, viola$lang$uint32 senderThreadId);
/* 丢弃一个**从未入队**、也无人等待的监听器（见.ai_changes/0.1/235二.3）：
   从"未被等待的监听器"表上注销并释放；listener为NULL时是空操作。
   调用点：异步调用的实参求值上报异常（或接收者为空）时任务不再入队，而
   initListener已把监听器登记进s_pendingListeners——不注销就free会让程序退出时
   的reportPendingExceptions读到已释放的内存（ASan实测heap-use-after-free，
   见.ai_changes/0.1/235五.2）。
   不等待、也不取异常：调用点本就处在"上报的异常正在传播"的路径上，监听器上
   不可能有任务产生的异常（任务从未入队）。 */
void viola$threads$discardListener(viola$threads$Listener *listener);
/* 当前线程是否为主线程（线程0）。用于判断能否直接执行资源管理器派发的
   请求（文件、os等）：非主线程需入队并等待主线程处理。
   非主线程调用本函数另有一个附带效果：唤醒可能正阻塞等待的主线程，并给它一段
   "保持清醒"的窗口（见threads.c的wakeParkedMainThread与s_mainStayAwakeUntil）。
   故调用方应**先调用本函数、后登记请求**（三个submitOrRun即如此）：先喊一声
   才能让主线程当场把请求处理掉，否则要等它下一次超时（有界，见threads.c的
   VIOLA_THREADS_WAIT_POLL_MS）。主线程调用它没有这一效果；常规调用只多付
   一次原子读。 */
viola$lang$bool viola$threads$isMainThread(void);
/* 取**当前执行线程**的线程号（运行库内部接口，不提供Viola接口）：主线程为0，
   已知的工作线程为其槽位号（lookupOwnWorkerSlot()->id），未知线程回退0
   （安全口径：未知线程没有自己的A/B栈，0与"按线程0的栈操作"这一既有回退
   一致——线程号越界的栈操作会被静默忽略，见pushStackA/popStackA的说明）。
   用途：运行库内部临时构造的listener（如lang/exception.c的
   releaseSuppressedChain）必须继承**实际执行线程**，使链上元素析构体内的
   A栈压/弹（pushStackA/popStackA按listener->currentThreadId操作）与基于
   listener的异常分发落在本线程，而不是固定写成主线程0
   （见.ai_changes/0.1/53二.5的答复）。
   调用方不得持有threads.c内部锁（本函数会取s_workerMutex做槽位查找；
   与lookupOwnWorkerSlot同一约束）。 */
viola$lang$uint32 viola$threads$currentThreadId(void);
/* 对相应线程的A栈进行退栈。
   popStackA/popStackB/pushStackA/pushStackB四个函数的"线程号 -> 线程对象"
   查找是同步的（见threads.c的s_registryLock）：线程号越界（已退役的线程号）
   时静默忽略；被操作的线程号应为当前执行线程的号（生成代码即如此，
   见threads.c的说明）。
   这四者与stackASize都是兑现点：函数调用/返回（以及尾递归循环回跳）都要经过它们，
   主线程**只做纯计算**（不调用任何线程接口）时也能在此顺手兑现待处理的增删请求
   （见.ai_changes/0.1/209）。自第260轮起，工作线程也在这里服务自己的收件箱——
   跨线程委托给它的调用能在纯计算中执行（.ai_changes/0.1/64二·2，见threads.c的
   convergeRequests与VIOLA_THREADS_WORKER_CONVERGE_POINTS）。代价是一次原子读，
   无锁、不阻塞。 */
void viola$threads$popStackA(viola$lang$uint32 threadId);
/* 取**当前执行线程**的身份令牌（运行库内部接口，不提供Viola接口）：
   主线程恒为1；每个工作线程在创建时从全局计数器分配一个**永不复用**的令牌
   （0保留给"未知线程"——既不是主线程、也不是工作线程的C线程，与
   viola$threads$currentThreadId的0回退同口径）。
   与currentThreadId的区别：线程号（槽位号）在线程退役、新增后会**被复用**，
   令牌不会。wrapper/unsafe类实例在构造时把本令牌写进`$ownerThread`（见
   manual_zh的"unsafe与wrapper"一节），方法入口据此判定"调用方是不是创建
   该对象的线程"；线程号复用因此不会让一个新线程冒充旧对象的所有者。

   实现细节：工作线程在workerMain入口把自己的令牌写进TLS，之后每次调用只读
   TLS、不取任何锁；主线程首次调用时经isMainThreadFast判定（一次
   pthread_equal）。未知线程每次返回0（不缓存：0表示"没有身份"而不是身份，
   缓存会让"尚未登记"的线程永久停在0）。 */
viola$lang$uint64 viola$threads$currentThreadToken(void);
/* 对相应线程的B栈进行退栈。 */
void viola$threads$popStackB(viola$lang$uint32 threadId);
/* 对相应线程的A栈进行压栈。 */
void viola$threads$pushStackA(viola$lang$uint32 threadId, viola$threads$Mark *mark);
/* 对相应线程的B栈进行压栈。 */
void viola$threads$pushStackB(viola$lang$uint32 threadId);
/* 获取相应线程的A栈（回溯标记栈）当前深度。尾递归函数在循环入口记下该深度，
   由循环回跳清理弹回该深度：循环回跳越过了若干语句的弹栈，不补齐会让每轮
   迭代都多留下若干标记，长循环持续增长（见.ai_changes/0.1/203）。
   线程号越界（已退役的线程号）时返回0。 */
viola$lang$uint32 viola$threads$stackASize(viola$lang$uint32 threadId);
/* 设置线程数量。此函数提供Viola接口。
   即"设置期望线程数=num"（num为0时按1处理），再让实际线程数向它收敛：
   缺少的直接创建，多余的按delThread的有界等待删除（见threads.c的
   convergeThreadCount）。因此删除可能因等待上限而未全部完成，
   此时getThreadsNum()仍高于num；并发调用时以最后完成的那次为准。 */
void viola$threads$setThreadsNum(viola$lang$uint32 num, viola$threads$Listener *listener);
/* 等待监听器，返回该任务未捕获的异常（无异常时为NULL），并销毁监听器。
   调用方用返回值把异步调用抛出的异常传播到自己的try/catch
   （见.ai_changes/0.1/84）。
   等待期间的行为按线程区分：主线程处理全局资源管理器中的请求并补足欠下的
   线程添加；等待方代做队列中的任务（work-stealing，见threads.c的stealOneTask）
   ——被async调用的函数体内部再发起并等待一次async调用时，只有代做才能让内层
   任务被执行（默认线程数下会自锁，见.ai_changes/0.1/204五）。
   **主线程也代做，但只在"没有可领取任务的工作线程"时**（工作线程全被删光，或
   现有的都在暂停/退出中）：此时它就是唯一能不让等待永久挂起的执行者——原先
   setThreadsNum(1) 后 `async int v = twice(21); print(v)` 形状永久自旋、无诊断
   （见.ai_changes/0.1/223二.9的答复与探针p06_wait_no_worker）。有工作线程可领任务时
   主线程仍不取队列任务，默认线程数下"async任务由工作线程执行"的可见行为不变。
   暂停（删除候选）与退出中的工作线程不代做，代做也不改变线程数与期望线程数。
   等待自旋期间若确认"没有任何线程能推进"（队列为空且所有正在执行任务的线程都
   停在等待里，如任务互相等待或等一个永远不会入队的任务），自第223轮起会按
   分钟级节奏向stderr写一条 `viola: waited ...` 诊断，不再静默死等
   （见threads.c的noThreadCanProgress/reportWaitStall）。 */
viola$lang$exception$Exception *viola$threads$waitListener(viola$threads$Listener *listener);
/* 与waitListener相同，但**不释放**listener：调用方随后可继续用它
   （程序入口要在reportUncaught之前用原始listener做异常析构的虚分派——
   waitListener返回时已free掉它，再用就是use-after-free，见.ai_changes/0.1/
   261五·D261-1）。用完后调用viola$threads$freeListener释放。
   除程序入口外不要使用：普通等待方应直接调用waitListener。 */
viola$lang$exception$Exception *viola$threads$waitListenerKeep(viola$threads$Listener *listener);
/* 释放一个由waitListenerKeep留下的监听器（不注销——waitListenerKeep已注销）。 */
void viola$threads$freeListener(viola$threads$Listener *listener);
/* 报告一个"未捕获"的异常：把它的消息写成**一行**`viola: <消息>`到stderr，
   并释放调用方交出的那份持有（计数归零时调用析构）。
   这是"未捕获异常"的唯一报告形态，**三处**报告点都经它写stderr：
   - 程序入口取回waitListener返回的异常后（见backend/project.py的main文本）；
   - 本模块reportPendingExceptions的兜底路径；
   - 全局资源管理器的处理器异常（lang/global_resource_manager.c的
     reportHandlerException，见.ai_changes/0.1/221二.9）。
   统一的理由（见.ai_changes/0.1/220二.7）：入口原先调用的perror既不加前缀也不加
   换行，多条未捕获异常的消息会挤在同一行上，也与运行库其它诊断的
   `viola: `前缀不一致；处理器异常那一处原先自带的文案
   （"unhandled request handler exception: %s\n"）同样与另外两处不同形。
   **被catch的异常不写stderr**（219口径不变）：只有"最终未被catch"的异常才
   到达这三处报告点。
   exception为NULL时不做任何事（调用方无需预先判空）。

   关于listener（**释放/析构口径**，见.ai_changes/0.1/221二.10）：
   异常对象由本函数交给析构，析构据此按对象的$$vtable虚分派（见lang/exception.c的
   Exception$__del__$_0与编译器生成的析构入口）——**子类的析构体、以及子类成员的
   释放**都只在listener非NULL时执行；listener为NULL时只做基类释放（Exception的
   message与对象本身）。
   三处报告点**都**传非NULL的listener：
   - 入口传main自己的listener；
   - 兜底路径传被报告的那个监听器本身（异常正是从它上面取下的，它就是该异常的
     持有者与持有期间的执行上下文）；
   - 处理器异常传全局资源管理器的分发监听器（静态存储）。
   注意"传NULL"并不等于"没有监听器可用"：编译器生成的析构入口**始终读listener**
   （序言取listener->exception、退出处按listener->currentThreadId回弹A栈），
   故传NULL时那些入口根本不能被调用——这正是"兜底路径只做基类释放"的根因。
   NULL留给运行库内部"确实没有上下文"的清理路径（如exception.c释放被抑制异常链时
   的递归释放），这些路径只对**基类**实例或已归零的内部对象使用。 */
void viola$threads$reportUncaught(viola$lang$exception$Exception *exception,
                                  viola$threads$Listener *listener);
/* 报告所有"从未被等待"的监听器中的任务异常并释放它们。
   程序入口在返回前调用，作为等待被跳过时的兜底（见.ai_changes/0.1/197二.9）；
   报告形态与viola$threads$reportUncaught一致（经它报告）。
   报告时**传该监听器本身**给reportUncaught（不是NULL），故子类析构体会执行
   （见reportUncaught的"释放/析构口径"，与.ai_changes/0.1/221二.10的答复）。
   析构体在执行中抛出时，新异常落在同一监听器上并被继续报告（循环）；
   循环有上限（VIOLA_THREADS_REPORT_CHAIN_MAX=64，见threads.c）：只有"析构体
   每次都抛出"的病态类型才可能触到上限，触到即停止报告（剩余异常留在监听器上），
   以免在退出路径上挂死。
   监听器自身一律不释放：登记表里的监听器不全是堆分配的（全局资源管理器的处理
   监听器是静态存储）。
   另见s_pendingListeners的说明：**纯Viola代码里已构造不出**"从未被等待的监听器"
   （编译器在语句尾、块清理、退出路径与尾递归回跳都生成了等待），本兜底目前只能
   靠cpart或直接调运行库构造（见.ai_changes/0.1/221一.32）。 */
void viola$threads$reportPendingExceptions(void);

#endif /* VIOLA_THREADS_H */
