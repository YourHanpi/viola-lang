/* -*- coding: utf-8 -*-
 * Viola线程调度系统实现。
 *
 * 模型：主线程（线程0）执行入口main函数；工作线程执行任务队列中的异步调用。
 * 主线程在waitListener中空闲等待时，顺带处理全局资源管理器中的请求。
 * 等待方在waitListener中等待自己发起的任务时，会代做队列里的任务
 * （work-stealing，见stealOneTask）：被async调用的函数体内部再发起并等待一次
 * async调用时，执行外层任务的正是它自己，若它只顾等待，内层任务就永远没人执行
 * ——默认线程数（主线程 + 1个工作线程）下会自锁（见.ai_changes/0.1/204五）。
 * **主线程在"没有可领取任务的工作线程"时代做**（见.ai_changes/0.1/223二.9的答复
 * "考虑主线程代做任务"）：原先主线程不取队列任务，setThreadsNum(1)后"async取值"
 * 形状永久自旋（见stealOneTask）；现在这种情况下主线程与工作线程共用同一套领取
 * 逻辑，线程数与期望线程数的语义仍不受影响。有工作线程可领任务时主线程仍不取，
 * 默认线程数下的执行者语义（async任务由工作线程执行）因此不变。
 * 线程间同步使用pthread（MinGW-w64提供winpthreads）。
 *
 * 线程间共享的可变状态有四处，各由一把锁（或原子操作）保护：
 * - "线程号 -> 线程对象"的查找：s_registryLock（读写锁，见其说明）＋每个线程
 *   各持一份的本地缓存（见lookupThread与s_registryEpoch：缓存命中时无锁，
 *   只在增删线程后失效——这里的代价是性能，见那里的说明）；
 * - 任务队列、未等待监听器登记表与工作线程的暂停/空闲标志：s_queueMutex
 *   （含s_queueCond）；
 * - 工作线程槽的增删与退役：s_workerMutex（见其说明）；
 * - 期望线程数：s_expectedNum（原子变量，见其说明；任何线程都可无锁读它）。
 *
 * 增删的并发语义（.ai_changes/0.1/203一.1的答复）：维护一个"期望线程数"，
 * addThread/delThread/setThreadsNum收到请求就把该计数**立即**增减（或直接设置），
 * 实际线程数再向它收敛——这是"目标数/期望数 vs 实际数"的收敛式设计，
 * 单次请求不再直接对应一次创建/销毁，也不再相互撤销：
 * - 增加：期望数一涨，缺少的线程立即创建；
 * - 删除：先让目标线程**暂时停止领取任务**（pause），等它们各自跑完手上正在
 *   执行的任务（进入空闲态）后从顶端开始逐个退役；等待有上限
 *   （VIOLA_THREADS_REMOVE_WAIT_MS，编译期可配置），超时则恢复未退役的线程。
 *   因此删除既不即时也不有序（哪些线程被删取决于谁先空闲），
 *   实际线程数以getThreadsNum为准，期望线程数由getExpectedThreadsNum给出。
 *   删除保证"不打断正在执行的任务"，但不保证"队列里尚未被领取的任务会被执行"：
 *   任务队列是所有工作线程共享的，删到只剩主线程后，队列里剩下的异步任务就
 *   再也没人执行（既有行为，见.ai_changes/0.1/203一.1(f)与removeWorkers的说明）。
 *
 * 线程表的增删只由**主线程**执行（"增减线程的请求应当由主线程独立维护，
 * 而不是由其它线程直接操作"，见同一答复）：工作线程上的增删请求只把期望计数
 * 记账（这一步在请求方立即完成），实际收敛由主线程执行（见convergeThreadCount）；
 * 主线程在空闲等待（waitListener）期间还会补足欠下的增加（见convergeUp）。
 *
 * 兑现时机（见.ai_changes/0.1/209；修的是208五.4/208.txt二.8的"工作线程发出的请求
 * 只在主线程再进入一次调度时才被兑现"）：请求记账时置一个待兑现标记
 * （见s_requestPending），主线程在**每一处"顺手兑现"点**都检查一次该标记并
 * 兑现（见convergeRequests）：五个线程接口（addThread/delThread/setThreadsNum
 * 与**两个纯查询**getThreadsNum/getExpectedThreadsNum）、五个栈操作助手
 * （生成代码每次函数调用/返回都会调用它们）、以及等待异步任务的等待循环。
 * 因此工作线程发出的增删请求不再依赖"主线程恰好再进入一次调度"：主线程只要
 * 在跑编译产物（或在查询线程状态），请求就在毫秒级内被兑现。
 * 顺手兑现点上的删除**不等待**（等待上限只用于主线程的显式增删请求，见
 * convergeRequests与convergeThreadCountWait）：它只退役"此刻已暂停且已空闲"
 * 的线程，兑现不了（顶端候选正在执行任务）的留待下一轮（冷却见
 * VIOLA_THREADS_REQUEST_RETRY_MS），故主线程不会被顺手兑现点拖住。
 *
 * 分配失败的策略是"报错后崩溃"（见.ai_changes/0.1/205与206）：没有回滚协议的分配点
 * （任务队列及其扩容、线程对象与两个栈及其扩容收缩、待报告监听器表）失败时写到
 * stderr并abort()，绝不静默丢弃、也绝不带着空指针继续执行；只有"新增工作线程"的
 * 槽位分配保留既有的回滚协议（见viola$outOfMemory与addWorker）。
 */
#include "runtime.h"
#include "threads.h"
#include "lang/global_resource_manager.h"
#include "lang/string.h"

#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>   /* 删除的等待上限用（clock_gettime/nanosleep，见nowMillis） */

#ifdef _WIN32
#include <windows.h>
#else
#include <sched.h>
#endif

/* ================= 分配失败的处理（OOM策略） ================= */

/* 分配失败一律走运行库的统一助手viola$outOfMemory（实现见runtime.c，声明见
   runtime.h）——文案与"先打印后abort()"的处理都在那里，本文件不再自带一份
   本地实现（见.ai_changes/0.1/206）。

   用户对"任务队列扩容时malloc失败该怎么办"的答复是"可以报错后崩溃"（见开发
   疑问记录205），随后要求把它统一到运行库并覆盖生成代码（见.ai_changes/0.1/206）。
   本文件内所有**没有回滚协议**的分配点按同一策略处理：初始任务队列及其数组、
   线程对象与它的两个栈（含A栈/B栈的扩容与A栈的收缩）、待报告监听器表、
   任务队列的扩容路径。理由是：
   - 这些分配失败意味着进程已无内存，继续执行只会把失败扩散到别处（原先的
     扩容路径失败即空指针写：那既非"报错"也非"崩溃"，最坏是静默踩坏堆）；
   - 它们没有"降级运行"的含义：缺了任务队列/线程栈/线程对象，线程调度无法
     正确运行；静默丢弃一个异步任务会让等待方永久自旋。
   调用点可能在持有s_queueMutex/s_workerMutex/注册表锁时失败（如enqueue的扩容、
   reserveThreadSlots在注册表写锁下），A栈/B栈的压栈路径还可能正被该线程自己
   用以记录回溯信息：abort()直接终止进程，不释放也不等待任何锁，进程不会带着
   "半改完的队列/线程表/栈"继续跑，故不存在持锁崩溃引发的死锁问题。
   唯一的例外是"新增工作线程"的**槽位**分配：那里有既有的"本次创建没成功"
   回滚协议（与pthread_create失败同级，见addWorker），保留回滚、不崩溃，
   但同样不静默（见workerCreateFailed）。 */

/* ================= 全局状态 ================= */
viola$threads$Thread **viola$threads$threads = NULL;
viola$lang$uint32 viola$threads$threadsNum = 0;
viola$threads$TaskQueue *viola$threads$queue = NULL;

static pthread_mutex_t s_queueMutex = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t s_queueCond = PTHREAD_COND_INITIALIZER;

/* 主线程的收件箱（见WorkerSlot的inbox与viola$threads$delegateCall）。
   主线程没有WorkerSlot，故单独持有；在ensureRuntime里创建，此后指针不变，
   内容一律在s_queueMutex下存取。 */
static viola$threads$TaskQueue *s_mainInbox = NULL;

/* 主线程收件箱里待执行的代做调用**个数**（原子计数）：生成代码的收敛点
   （convergeRequests，每次函数调用/返回都会经过）据此决定是否要服务主线程的
   收件箱——主线程在纯计算、不经过任何等待循环时，别的线程委托给它的调用也
   能在下一个函数调用/返回的边界上被执行（见259三.1）。入队方加一、取走方减一；
   为0时收敛点只多一次无锁读（常规情形）。它是一个**计数**而不是提示位：收件箱
   只在s_queueMutex下增删，计数与增删在同一临界区内完成，故不会出现"还有任务
   却读到0"（漏报）。工作线程的收件箱不参与本计数（它们只在领取任务的路径上
   服务，见workerMain/stealOneTask/delegateCall）。 */
static int s_mainInboxPending = 0;

/* 本线程正在执行一个"从收件箱取出"的代做调用（TLS，仅在本线程上有意义）：
   convergeRequests在收敛点服务主线程收件箱时用它防重入——被执行的代做调用会
   再次经过收敛点，若每次都取一个任务，C栈深度会随收件箱长度增长。注意它不挡
   **等待循环**里的服务（delegateCall的等待循环照旧服务自己的收件箱：委托链
   A->B->A依赖它）。定义在"线程本地缓存"一节（那里定义VIOLA_THREAD_LOCAL）。 */

/* 工作线程槽。槽位单独分配且永不移动，因此工作线程持有的指针在
   增删线程时始终有效（viola$threads$threads的下标即线程号，
   0为主线程，1..workerNum为工作线程）。 */
typedef struct WorkerSlot {
    pthread_t thread;
    viola$lang$uint32 id;       /* 对应的viola$threads$threads下标 */
    /* 本线程的**身份令牌**（见viola$threads$currentThreadToken）：创建时从
       s_nextThreadToken分配，永不复用。wrapper/unsafe类实例的$ownerThread
       记的就是它；线程号会被复用、令牌不会，故所有权判定用它。主线程没有
       槽位、令牌恒为1。 */
    viola$lang$uint64 token;
    /* 本线程的**收件箱**（见.ai_changes/0.1/63二·1的答复(c)与259三.1）：存放
       "必须由本线程完成"的代做调用（delegateCall/析构委托）。线程领取任务时
       **先查收件箱、再查公共任务队列**（见workerMain与stealOneTask）。
       收件箱只在s_queueMutex下存取（指针在addWorker里一次分配、此后不变）；
       分配失败即报错崩溃（与公共队列同一策略，见viola$outOfMemory）。 */
    viola$threads$TaskQueue *inbox;
    volatile int shouldExit;    /* 请求该工作线程在完成当前任务后退出 */
    int started;
    int pause;                  /* 已被删除方选为目标：完成当前任务后**暂时**不再领取
                                   任务，等删除方决定退役还是恢复（见pauseWorker
                                   与removeWorkers）。一律在s_queueMutex下访问。 */
    int idle;                   /* 该工作线程当前没有在执行任务（正在等任务或被暂停），
                                   即删除语义所说的"手上的任务已经做完"。删除方以
                                   "pause && idle"判定可以安全退役该线程；由workerMain
                                   在s_queueMutex下维护。
                                   注意它是"没在执行任务"，**不是**"任务队列空了"：
                                   任务队列是所有工作线程共享的（见viola$threads$queue），
                                   删除只看候选线程自己是否空闲，不等待队列排空
                                   （见removeWorkers的说明）。
                                   访问一律用relaxed原子（__atomic_load_n/store_n）：
                                   它虽由s_queueMutex下的代码维护，却被
                                   noThreadCanProgress在s_workerMutex下读取（两把锁
                                   不同），TSan把那条读报成数据竞争（见.ai_changes/0.1/
                                   241的TSan复核）；位宽与对齐在两种平台上天然原子，
                                   显式relaxed只用来消掉竞争报告，协议本身仍由各自的
                                   锁保证。 */
    /* 收件箱里待执行的代做调用**个数**（原子计数，协议与主线程的
       s_mainInboxPending相同）：生成代码的收敛点（convergeRequests，每次函数
       调用/返回都会经过）在工作线程上也据此决定是否要服务自己的收件箱——
       .ai_changes/0.1/64二·2的答复"可以"：工作线程在纯计算中也能在调用边界上
       执行别的线程委托给它的调用，不再只能等它到达任务边界/等待点。入队方
       在s_queueMutex下加一、取走方减一；为0时收敛点只多一次无锁读。
       收件箱本身只在s_queueMutex下增删，计数与增删在同一临界区内完成，故不会
       出现"还有任务却读到0"（漏报）。退役判据仍以收件箱实际为空为准
       （见retireIdleTopOne），本计数只用于热路径的快速判定。 */
    volatile int inboxPending;
} WorkerSlot;

static WorkerSlot **s_workers = NULL;
static viola$lang$uint32 s_workerNum = 0;

/* 身份令牌分配器（见WorkerSlot的token与viola$threads$currentThreadToken）：
   0=未知线程，1=主线程（保留常量），工作线程序号从2起，只增不减、**永不复用**。
   任意线程在addWorker里取号（addWorker只在主线程执行，但用原子加法不依赖该前提）。 */
static viola$lang$uint64 s_nextThreadToken = 2;

/* 工作线程槽的增删与退役（s_workers/s_workerNum、槽位的pause，以及槽位本身的
   分配与释放）由本锁串行化。

   本锁只在"暂停槽位/恢复槽位/退役槽位/追加槽位"这些不等待其它线程的短临界区里
   持有，**绝不在等待其它线程期间持有**（等待被删线程跑完手上的任务、以及随后的
   pthread_join都在本锁之外进行）：被删的线程可能正在执行一个调用
   delThread/addThread的任务（它们的$async包装是普通任务），若持锁等待，它就会
   等在这把锁上，永远等不到它（死锁）。由此带来的结果是：
   - 一次只允许有一个删除在途，且增删线程的线程表操作**只由主线程执行**
     （见文件头说明），故s_workers的顶端始终是"线程号最大的工作线程"，
     "线程号从高到低退役"的次序始终成立（退役时减掉的必是顶端那一个）；
   - 暂停中的候选槽位不在本锁下等待，而在removeWorkers的等待循环里按
     "pause && idle"（均在s_queueMutex下）判断；本锁的持有者不会与工作线程
     互相等待。 */
static pthread_mutex_t s_workerMutex = PTHREAD_MUTEX_INITIALIZER;

/* 期望线程数（含主线程；见文件头说明）。增删请求在请求方**立即**增减它，
   主线程再驱动实际线程数（viola$threads$threadsNum）向它收敛，
   getExpectedThreadsNum直接返回它。

   它是唯一"任何线程都可无锁读写其请求的那一半"的线程表状态：实际线程数仍在
   注册表读写锁内读取（见currentThreadsNum）。原子操作用编译器的内建
   （clang/gcc均提供；运行库以C99编译，不依赖C11的stdatomic.h）——
   见.ai_changes/0.1/203一.1"如有必要，可以使用操作系统提供的原子变量类型保证
   getThreadsNum操作的原子性（按照设计，各子线程可以直接访问当前线程计数）"。

   不变量（**每一处写方都必须维持它**，共四处）：
   1 <= s_expectedNum <= UINT32_MAX。
   - setThreadsNum：num==0时先按1处理，再整字写入（见其实现）；
   - ensureRuntime：写入实际线程数（至少为1——主线程）；
   - addExpectedThreadsNum：向上饱和到UINT32_MAX，不回绕；
   - subExpectedThreadsNum：向下钳到floor（传1），不回绕。
   下界1的含义是"主线程不可删除"；上界只是不产生回绕——期望数被抬到极大值时，
   实际创建会很快失败，失败即停止收敛（见addWorker与s_createFailed），
   不会无限创建。 */
static viola$lang$uint32 s_expectedNum = 1;   /* 主线程；初始工作线程在ensureRuntime中计入 */

static viola$lang$uint32 expectedThreadsNum(void) {
    return __atomic_load_n(&s_expectedNum, __ATOMIC_SEQ_CST);
}

static void setExpectedThreadsNum(viola$lang$uint32 num) {
    __atomic_store_n(&s_expectedNum, num, __ATOMIC_SEQ_CST);
}

/* 期望数加上delta（饱和到UINT32_MAX，不回绕）：回绕会把"添加"变成一个删除请求。
   饱和本身与subExpectedThreadsNum的下限对称：边界上的请求（如addThread(0xFFFFFFFF)）
   只是把"要创建多少线程"交给硬件上限——创建失败由addWorker报告并**停止**本次收敛
   （见convergeThreadCount/convergeUp），不会空转重试（见s_createFailed）。 */
static void addExpectedThreadsNum(viola$lang$uint32 delta) {
    viola$lang$uint32 old = expectedThreadsNum();
    for (;;) {
        viola$lang$uint32 next = old > UINT32_MAX - delta ? UINT32_MAX : old + delta;
        if (__atomic_compare_exchange_n(&s_expectedNum, &old, next, 0,
                                        __ATOMIC_SEQ_CST, __ATOMIC_SEQ_CST)) {
            return;
        }
        /* 失败时old已被改写为当前值（比较交换的语义），直接重试 */
    }
}

/* 期望数减去delta，但不低于floor（主线程不可删除，故floor为1）。
   **减法必须在不发生回绕的前提下做**：先判"old是否已经减不动了"，再相减。
   曾经写成先用宽类型算 (uint64)old - delta 再与floor比较，但宽类型的减法一样会
   回绕（2-5得到2^64-3），回绕后的值不小于floor，截断成uint32就成了约43亿：
   delThread(5)会把期望数从2抬高到4294967293，主线程下一次收敛（任意增删调用，
   或waitListener里的convergeUp）就进入"actual < expected → 创建线程"的循环，
   在几百毫秒内创建上万个线程直到耗尽资源。另一种形态是delta取0xFFFFFFFF时
   回绕成"删除把期望数抬高"（2变3）。

   边界行为（floor=1，old为请求到达时的期望数）：
   - old <= delta：next直接取floor（不回绕、不换算；old本身就低于floor时也取floor，
     即本函数只会把期望数抬到floor，绝不会抬到floor以上）；
   - delta < old且old - delta < floor：next取floor；
   - delta < old且old - delta >= floor：next = old - delta；
   - delta == 0（delThread(0)）：调用方已保证不调用本函数。
   请求要求减到floor以下时，期望数停在floor，但收敛动作仍会执行（见delThread：
   把实际线程数收敛到floor——只剩主线程）。 */
static void subExpectedThreadsNum(viola$lang$uint32 delta, viola$lang$uint32 floor) {
    viola$lang$uint32 old = expectedThreadsNum();
    for (;;) {
        viola$lang$uint32 next;
        if (old <= delta || old - delta < floor) {
            next = floor;
        } else {
            next = old - delta;
        }
        if (__atomic_compare_exchange_n(&s_expectedNum, &old, next, 0,
                                        __ATOMIC_SEQ_CST, __ATOMIC_SEQ_CST)) {
            return;
        }
    }
}

/* 线程数组的容量。
   容量足够时复用块；不足时按容量增长，被替换下来的旧块在注册表写锁下
   立即释放（见s_registryLock），不再需要"退役块留到进程结束"。 */
static viola$lang$uint32 s_threadsCapacity = 0;

/* "线程号 -> 线程对象"查找的读写锁（改造方向见.ai_changes/0.1/110的建议，
   是否进行见.ai_changes/0.1/7一.1的答复）。

   viola$threads$threads的下标即线程号，两类线程会同时访问它：
   - 读方：运行中的工作线程在每次函数调用/返回时经pushStackA/popStackA等
     按下标取线程对象；它们原先完全不取锁，于是写方既不能释放被替换下来的
     数组块（读者会访问已释放内存），也不能把不再使用的槽位置为NULL
     （读者会解引用空指针）。退役块清单（见.ai_changes/0.1/86）即为此而生。
   - 写方：扩容数组块、安装/退役槽位、初始化时安装主线程槽位。增删线程的
     调用可能发生在工作线程上：异步任务体里的顺序调用语句由执行该任务的
     工作线程直接执行（已实测确认），故写路径必须对任意线程安全，
     不能假定自己运行在主线程上。
   以读写锁分离后：读方只持锁到"线程号 -> 线程对象"解析完成（见lookupThread），
   写方在写锁下置换，旧块随即可释放；线程对象一经创建即不再释放
   （见removeWorker），故读方释放锁后继续使用解析到的指针依然是安全的。

   锁的顺序：先取s_workerMutex，后取s_queueMutex或本锁；s_queueMutex与本锁
   之间不嵌套（enqueue只取前者，pushStack*与popStack*只取后者）。
   持有本锁时不得调用ensureRuntime：它是全局初始化状态机，内部会写注册表。

   **本锁的读侧已被线程本地缓存接管**（见s_registryEpoch与lookupThread）：
   winpthreads的rwlock读锁一次约160ns（实测），而生成代码的每个尾递归迭代要
   经过~55次"线程号->线程对象"查找（每次函数调用/返回各四次压/弹栈，
   见.ai_changes/0.1/241的实测），于是查找本身吃掉了几乎全部运行时间，且读锁在
   多线程下互相争用（4线程时单次涨到800ns以上）：计算量相同时"多任务并行"
   比同步执行还慢。现在常规情形（查找本线程自己的号，即生成代码的唯一用法）
   在TLS里直接命中、不取锁；只有在缓存未命中（线程号换过、或线程表刚变动过）
   时才走本锁。 */
static pthread_rwlock_t s_registryLock = PTHREAD_RWLOCK_INITIALIZER;

/* 线程表的"代"（epoch）：**每次"线程号 -> 线程对象"的对应关系发生变化时**在
   注册表写锁内加一（见registryChanged的调用点）。它只服务于线程本地缓存的有效性
   判定（见lookupThread）：缓存项记下解析时的代，之后代一变即整体失效，
   下次查找重新走注册表读锁。

   为什么需要它：线程对象本身一经创建即不释放、也不移动（见createThread后的
   长注释），故"陈旧的指针"在内存上总是可用的；但**线程号会被再次使用**
   （退役让线程数减少、新增又占回同一个下标），此时同一个线程号对应的对象已经
   换了一个。缓存若不设有效期，就会把"上一个占着该下标的对象"当成当前对象返回，
   而那个对象属于已退役的线程——写它的栈会与重用该号的新线程并发读写同一个栈
   （该新线程正是按同一个下标解析出自己的对象的）。加代之后，任何一次新增/退役
   都会让所有线程的缓存项失效，查找退回到与改造前完全一致的语义（读锁内解析）。

   只在写锁内加一（见各调用点），故它的值与线程表的对应关系构成一个单调递增的
   版本号；写侧用release、读侧用acquire（见lookupThread），保证"代相同"时
   缓存的对应关系仍然成立。它几乎不变（只在增删线程时变），故读它是只读的
   共享缓存行，不产生争用。 */
static viola$lang$uint64 s_registryEpoch = 0;

/* 线程号 -> 线程对象对应关系变动（见s_registryEpoch）：调用方必须持有
   s_registryLock的**写锁**。 */
static void registryChanged(void) {
    __atomic_add_fetch(&s_registryEpoch, 1, __ATOMIC_SEQ_CST);
}

/* 线程本地缓存（见lookupThread）：缓存"最近一次解析出的（线程号 -> 线程对象）"。
   线程本地存储用__thread（clang/zig cc与gcc都支持；MSVC下退化为__declspec(thread)，
   本运行库不面向MSVC，保留它只是为了让"非GNU系编译器"至少能编过）。

   为什么是TLS而不是全局缓存：每个线程解析的号都不同（工作线程解析自己的号，
   见文件末四个栈函数的说明），共享一个全局缓存只会让线程之间互相冲掉对方的
   缓存项；TLS天然按线程隔离。

   有效性判据（三者同时成立才算命中）：缓存非空、线程号相同、代相同。
   tlsLookupThread为NULL表示"本线程还没有缓存项"——**只缓存非NULL的结果**
   （与lookupThread的"越界返回NULL、调用方静默忽略"一致：把NULL也缓存起来会让
   "运行时尚未初始化"或"已退役的号"在表变化后永久解析不到——代判定本可救回它，
   但没必要让一条冷路径依赖代判定）。 */
#if defined(_MSC_VER)
#define VIOLA_THREAD_LOCAL __declspec(thread)
#else
#define VIOLA_THREAD_LOCAL __thread
#endif

static VIOLA_THREAD_LOCAL viola$threads$Thread *tlsLookupThread = NULL;
static VIOLA_THREAD_LOCAL viola$lang$uint32 tlsLookupId = 0;
static VIOLA_THREAD_LOCAL viola$lang$uint64 tlsLookupEpoch = 0;

/* 本线程身份令牌的TLS缓存（见viola$threads$currentThreadToken）。
   known为1表示tlsToken已是本线程的正式身份：工作线程在workerMain入口写入，
   主线程在首次调用时写入（1）。值为0的是**未知线程**（C代码直接创建的线程），
   每次调用重新判定、不置known——"未知"不是身份，缓存它没有意义，还可能让
   一个之后登记为工作线程（实际不会发生）的线程停在旧值上。 */
static VIOLA_THREAD_LOCAL viola$lang$uint64 tlsThreadToken = 0;
static VIOLA_THREAD_LOCAL int tlsThreadTokenKnown = 0;

/* 本线程正在执行一个"从收件箱取出"的代做调用（见文件上方s_mainInboxPending附近的
   说明）：convergeRequests在收敛点服务收件箱（主线程的s_mainInbox与工作线程
   自己的inbox，见.ai_changes/0.1/64二·2）时用它防重入——被执行的代做调用会再次
   经过收敛点，若每次都取一个任务，C栈深度会随收件箱长度增长。注意它不挡
   **等待循环**里的服务（delegateCall的等待循环照旧服务自己的收件箱：委托链
   A->B->A依赖它）。 */
static VIOLA_THREAD_LOCAL int tlsServicingInbox = 0;

/* 本线程的WorkerSlot（仅工作线程非NULL，在workerMain入口写入）。收敛点
   （convergeRequests）要用它判断"本线程有没有待做的代做调用"：每次函数
   调用/返回都经lookupOwnWorkerSlot去扫s_workers太贵，而槽位在**本线程存活
   期间**不会被退役、也不会被s_workers的realloc搬动（见WorkerSlot的说明），
   故缓存指针到线程退出为止始终有效。 */
static VIOLA_THREAD_LOCAL WorkerSlot *tlsOwnWorkerSlot = NULL;

/* 本线程当前**嵌套在途**的委托调用层数（见VIOLA_THREADS_DELEGATION_DEPTH_MAX）：
   delegateCallCore在真正跨线程委托前加一、完成后减一。等待循环里服务的收件箱
   任务若再委托，会在本层之上继续加一——这正是"每层都是C栈上的一帧"的度量。 */
static VIOLA_THREAD_LOCAL int tlsDelegationDepth = 0;

/* 尚未被等待的监听器登记表（见.ai_changes/0.1/197二.9）。

   编译器为每个异步调用都在语句末尾、块的清理路径与退出路径上生成了等待，
   正常情况下不会有"从未被等待"的监听器；但等待仍可能被跳过。这类监听器既不会被
   等待、也不会被释放，其中的任务异常因而既不报告也不析构——此处的登记表为它保留
   一处兜底：程序入口在返回前调用viola$threads$reportPendingExceptions把它们
   取出报告。

   **纯Viola代码里目前构造不出"从未被等待的监听器"**（见.ai_changes/0.1/221一.32）：
   本条原先举的例子是第6轮的"尾递归函数的循环回跳跳过了块末尾的等待语句"，但自
   197轮起编译器在**尾递归回跳**上也生成了等待，其余形状（语句尾、块清理、
   退出路径、try/finally、switch的break等）同样都有等待——219轮与221轮的探针
   （scratch_M220/agAsync/p4*、scratch_M221/agAsync/a1_subclass_dtor）实测5种以上
   的形状全部被等待。故本兜底目前只能由cpart或直接调运行库接口来构造（如先
   initListener登记、再手工往listener->exception放一条异常而不等待）。
   它作为**机制**仍然保留：登记的监听器若因为将来新增的"跳过等待"路径而真的
   从未被等待，程序入口仍会把其中的异常报告出来而不静默丢弃。

   登记/注销与enqueue共用同一把锁（异步调用本就要取该锁，多取一次是同量级的
   开销），避免为这一兜底路径再引入一把锁。 */
static viola$threads$Listener **s_pendingListeners = NULL;
static viola$lang$uint32 s_pendingCount = 0;

/* reportPendingExceptions里"报告一个监听器上的异常"的循环上限（见该函数）。
   正常情形下链长不超过该监听器上先后产生的异常对象个数（通常1个；析构体抛出时
   再加1）。只有"析构体每次都抛出"的病态类型才能让链无限延伸，取64：远大于任何
   可预期的链长，又足以在退出路径上兜住挂死。 */
#define VIOLA_THREADS_REPORT_CHAIN_MAX 64

static void registerPendingListener(viola$threads$Listener *listener) {
    pthread_mutex_lock(&s_queueMutex);
    /* 容量是"登记数+1"：本表只在等待被跳过这样异常的情况下才有多个元素，
       增长策略（每登记一个就扩一次）与原先一致。 */
    viola$lang$uint32 count = s_pendingCount + 1;
    /* 扩容无回退：原先静默跳过登记。那会让这个监听器既不在表里（其任务异常
       不会经reportPendingExceptions兜底报告）、也不会被注销，属"静默丢弃"——
       与OOM策略冲突，故改走viola$realloc（失败即报错崩溃，见runtime.h与
       .ai_changes/0.1/207五.2）。 */
    s_pendingListeners = (viola$threads$Listener **)viola$realloc(
        s_pendingListeners, sizeof(viola$threads$Listener *) * count);
    s_pendingListeners[s_pendingCount++] = listener;
    pthread_mutex_unlock(&s_queueMutex);
}

static void unregisterPendingListener(viola$threads$Listener *listener) {
    pthread_mutex_lock(&s_queueMutex);
    for (viola$lang$uint32 i = 0; i < s_pendingCount; i++) {
        if (s_pendingListeners[i] == listener) {
            s_pendingListeners[i] = s_pendingListeners[s_pendingCount - 1];
            s_pendingCount--;
            break;
        }
    }
    pthread_mutex_unlock(&s_queueMutex);
}

/* 主线程标识（运行时初始化时记录）。
   判断“当前是否主线程”不能用listener->currentThreadId：工作线程执行任务时
   会把该字段改写为自己的线程号（见workerLoop），于是主线程在waitListener中
   会误判为自己不是主线程而不再处理全局资源请求，导致异步任务内同步调用
   os/io等经资源管理器派发的原生函数时死锁（见.ai_changes/0.1/113）。 */
static pthread_t s_mainThread;
static int s_hasMainThread = 0;

/* 确保线程数组容量足够容纳newSize个线程槽。
   调用方必须持有注册表写锁：本函数换掉viola$threads$threads指向的数组块，
   并释放被替换下来的旧块——读者只在读锁内读取该指针与下标，写锁保证了
   置换时没有读者正在使用旧块（见s_registryLock）。 */
static void reserveThreadSlots(viola$lang$uint32 newSize) {
    if (newSize <= s_threadsCapacity) {
        return;
    }
    viola$lang$uint32 newCapacity = s_threadsCapacity == 0 ? 4 : s_threadsCapacity;
    while (newCapacity < newSize) {
        if (newCapacity > (viola$lang$uint32)0x7FFFFFFFu) {
            /* 新容量再翻倍就回绕成0：循环条件 0 < newSize 恒真 → 死循环。
               走到这里意味着要在2^31个槽（每个8字节，16GB起）之上再要一倍，
               任何分配都必然失败，故与分配失败同样处理：报错后崩溃
               （见viola$outOfMemory与.ai_changes/0.1/205）。 */
            viola$outOfMemory("viola$threads$reserveThreadSlots", "thread slot array",
                        (viola$lang$uint64)newCapacity * 2 * sizeof(viola$threads$Thread *));
        }
        newCapacity *= 2;
    }
    /* 失败时线程表还没有被改动（调用方在注册表写锁下，本函数只在成功时置换），
       直接报错后崩溃：没有回滚可做，继续下去就是"线程表容量不足却要写槽位"。
       分配走viola$mallocArray（元素数组助手，失败即报错崩溃，不返回NULL；
       见.ai_changes/0.1/207五.2）。 */
    viola$threads$Thread **newArray = (viola$threads$Thread **)viola$mallocArray(
        newCapacity, sizeof(viola$threads$Thread *));
    for (viola$lang$uint32 i = 0; i < s_threadsCapacity; i++) {
        newArray[i] = viola$threads$threads[i];
    }
    /* 旧块可以立即释放：读方只在读锁内读取该数组，置换期间没有读者持有它 */
    free(viola$threads$threads);
    viola$threads$threads = newArray;
    s_threadsCapacity = newCapacity;
}

/* ================= 内部工具 ================= */

/* 以下四个构造函数各自的两处分配都无回退（见viola$outOfMemory，.ai_changes/0.1/205）：
   它们只在ensureRuntime（首次进入运行时，没有可回退的状态）与addWorker里被调用，
   返回"半个对象"没有任何用处——原先不判NULL，失败即空指针写。故一律走
   viola$malloc/viola$mallocArray（失败即报错崩溃，不返回NULL，见.ai_changes/0.1/
   207五.2）。初始容量均为64（任务队列的容量即队列里最多能排64个任务，
   满了在enqueue里扩容）。 */
static viola$threads$TaskQueue *createQueue(void) {
    viola$threads$TaskQueue *q =
        (viola$threads$TaskQueue *)viola$malloc(sizeof(viola$threads$TaskQueue));
    q->capacity = 64;
    q->queue = (viola$threads$FuncCall **)viola$mallocArray(
        q->capacity, sizeof(viola$threads$FuncCall *));
    q->head = 0;
    q->tail = 0;
    q->size = 0;
    return q;
}

/* 把任务追加到指定队列（公共任务队列或某个线程的收件箱）。调用方须持有
   s_queueMutex。队列满时按2倍扩容；分配失败（内存不足，或容量翻倍到会回绕）
   时不丢弃任务：报错后崩溃（与公共队列同一策略，见viola$outOfMemory与
   viola$threads$enqueue的说明）。who是诊断里点名的分配点。 */
static void queuePush(viola$threads$TaskQueue *q, viola$threads$FuncCall *call,
                      const char *who) {
    if (q->size >= q->capacity) {
        if (q->capacity > (viola$lang$uint32)0x7FFFFFFFu) {
            /* 再翻倍就回绕：见viola$threads$enqueue里同一分支的说明 */
            viola$outOfMemory(who, "task queue array",
                        (size_t)q->capacity * 2 * sizeof(viola$threads$FuncCall *));
        }
        viola$lang$uint32 newCapacity = q->capacity * 2;
        viola$threads$FuncCall **newQueue = (viola$threads$FuncCall **)viola$mallocArray(
            newCapacity, sizeof(viola$threads$FuncCall *));
        for (viola$lang$uint32 i = 0; i < q->size; i++) {
            newQueue[i] = q->queue[(q->head + i) % q->capacity];
        }
        free(q->queue);
        q->queue = newQueue;
        q->head = 0;
        q->tail = q->size;
        q->capacity = newCapacity;
    }
    q->queue[q->tail] = call;
    q->tail = (q->tail + 1) % q->capacity;
    q->size++;
}

static viola$threads$StackA *createStackA(void) {
    viola$threads$StackA *stack =
        (viola$threads$StackA *)viola$malloc(sizeof(viola$threads$StackA));
    stack->size = 0;
    stack->capacity = 64;
    stack->stack = (viola$threads$Mark **)viola$mallocArray(
        stack->capacity, sizeof(viola$threads$Mark *));
    return stack;
}

static viola$threads$StackB *createStackB(void) {
    viola$threads$StackB *stack =
        (viola$threads$StackB *)viola$malloc(sizeof(viola$threads$StackB));
    stack->size = 0;
    stack->capacity = 64;
    stack->stack = (viola$threads$ThreadInfo *)viola$mallocArray(
        stack->capacity, sizeof(viola$threads$ThreadInfo));
    return stack;
}

static viola$threads$Thread *createThread(void) {
    viola$threads$Thread *thread =
        (viola$threads$Thread *)viola$malloc(sizeof(viola$threads$Thread));
    thread->stackA = createStackA();
    thread->stackB = createStackB();
    return thread;
}

/* 线程对象一经创建即不再销毁（"退役"）：删除工作线程后，别的线程仍可能持有
   按线程号解析出来的指针（见lookupThread——它只在读锁内解析，释放锁后才使用），
   立即释放会让它们访问已释放内存。此处原先的destroyThread已随此策略删除：
   每删除一个线程泄漏一份线程对象（两个栈结构体及其数组，数组容量各64），
   代价有界且可数，换取的是陈旧线程号仍解析到有效内存（见retireIdleTopOne）。
   注：本设计下被删线程一定是"已空闲且已被join"的线程（见removeWorkers），
   故不存在"用着用着被回收"的对象；但线程号被再次使用时会在同一个下标上
   新建对象，旧对象就此成为不可回收的垃圾（见.ai_changes/0.1/203一.1(g)）。 */

static void yieldCPU(void) {
#ifdef _WIN32
    Sleep(0);
#else
    sched_yield();
#endif
}

/* 删除的等待上限（毫秒）：删除要等目标线程跑完手上正在执行的任务，
   等待必须有上限——目标线程可能在执行一个很长的任务（见removeWorkers）。
   超时不是错误，只是"这次没删成"：它只影响实际线程数，期望线程数早已按请求
   减了下去，之后的增删请求会继续向它收敛（见convergeThreadCount）。
   允许用户在编译时用 -DVIOLA_THREADS_REMOVE_WAIT_MS=... 覆盖：
   等待越短，删除越"尽力而为"；等待越长，delThread/setThreadsNum越接近
   "删到目标为止"，但它们的调用方（可能是主线程）被拖住的时间也越长
   （见.ai_changes/0.1/203一.1的答复"应当考虑设置一个等待时间上限
   （考虑允许编译时由用户配置）"）。
   **最坏情况**：被删线程正在执行一个比本上限还长的任务时，主线程会在一次
   delThread/setThreadsNum里阻塞整个上限（默认1000毫秒，实测约993毫秒）——
   期间它仍在处理全局资源请求（见removeWorkers），但不会返回调用方。这是
   "删除不得打断正在执行的任务"的必然代价，属设计取舍（要缩短就调小本宏）。 */
#ifndef VIOLA_THREADS_REMOVE_WAIT_MS
#define VIOLA_THREADS_REMOVE_WAIT_MS 1000
#endif

/* "顺手兑现"的两次尝试之间的最小间隔（毫秒，见convergeRequests）。

   顺手兑现点是**热路径**（生成代码每次函数调用/返回都会经过栈操作助手），
   因此在请求"此刻兑现不了"（顶端候选正在执行任务）时不能每一处都重试：
   一次失败的尝试要暂停候选、唤醒全部等待中的工作线程、再恢复它们，反复做
   只是白烧CPU。冷却期内的顺手兑现点直接返回（见convergeRequests）；冷却结束后
   的下一个顺手兑现点再试一次——目标线程一旦空闲，下一次尝试即可退役它。
   取50毫秒：远小于删除自身的等待上限（默认1000毫秒），故"兑现时机"的量级
   仍是"目标空闲后几十毫秒内"，而重试的开销（每秒最多20次）可以忽略。
   与VIOLA_THREADS_REMOVE_WAIT_MS一样，允许用户在编译时用
   -DVIOLA_THREADS_REQUEST_RETRY_MS=... 覆盖。 */
#ifndef VIOLA_THREADS_REQUEST_RETRY_MS
#define VIOLA_THREADS_REQUEST_RETRY_MS 50
#endif

/* 单调时钟的毫秒读数（删除的等待上限用）：不用time()，它会因系统时间调整而回退。 */
static viola$lang$uint64 nowMillis(void) {
#ifdef _WIN32
    return (viola$lang$uint64)GetTickCount64();
#else
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (viola$lang$uint64)ts.tv_sec * 1000 + (viola$lang$uint64)(ts.tv_nsec / 1000000);
#endif
}

/* 等待期间的短暂让出。等的是另一个线程完成它的任务（毫秒级），
   让出1毫秒后重试即可：不让出会占满一个核，让出更久则会让删除变得迟钝。 */
static void sleepShort(void) {
#ifdef _WIN32
    Sleep(1);
#else
    struct timespec ts;
    ts.tv_sec = 0;
    ts.tv_nsec = 1000000;
    nanosleep(&ts, NULL);
#endif
}

/* ================= 等待循环的阻塞等待（见.ai_changes/0.1/241） ================= */

/* waitListener在"等待期间无事可做"时的阻塞上限（毫秒，编译期可覆盖）。
   0表示退回原先的纯自旋（yieldCPU）。见waitOnQueueCond的说明。

   取值：远小于停滞诊断的节奏（默认30秒），又大到足以把等待循环每秒的
   迭代次数从"百万级"压到"百级"——等待期间不再空烧一个核，也不再用
   drainRequests/convergeUp看门狗式的每轮取锁去打扰正在计算的工作线程。
   代价是"只有主线程能处理的事情"（见下）最多晚这么多毫秒被处理。 */
#ifndef VIOLA_THREADS_WAIT_POLL_MS
#define VIOLA_THREADS_WAIT_POLL_MS 5
#endif

/* 工作线程是否在生成代码的收敛点（每次函数调用/返回）上服务**自己的**收件箱
   （.ai_changes/0.1/64二·2的答复"可以"，见convergeRequests）。1=服务（默认）：
   工作线程在纯计算中也能执行别的线程委托给它的调用，委托方不必等它算完整个
   任务；代价是插入执行点扩展到任意调用边界（与主线程的收敛点服务二·1同一
   语义，被执行的调用可能与本线程当前语句读写的状态交错）。0=退回第259轮的
   行为（只在任务边界/等待循环里服务），用于对照测试或需要"一个任务内的语句
   严格按顺序执行"的调用方在编译期关掉。 */
#ifndef VIOLA_THREADS_WORKER_CONVERGE_POINTS
#define VIOLA_THREADS_WORKER_CONVERGE_POINTS 1
#endif

/* 删除线程的等待期间（removeWorkers），主线程是否也去公共任务队列领取任务执行
   （.ai_changes/0.1/64二·1的答复"在发生阻塞时，考虑让线程去任务队列中获取任务并
   执行，以免空转"）。**默认0（不领取）**：删除等待是**有界**操作（等待上限
   VIOLA_THREADS_REMOVE_WAIT_MS，默认1000毫秒，是第203轮答复明确要求的承诺），
   而在等待里执行队列任务会让这个上限失效——被领取的任务可能执行任意久（实测
   20秒的队列任务让 setThreadsNum(1) 等了19999毫秒），甚至永不返回（任务等待
   一个"删除返回之后"才置位的标志，形成自锁；见.ai_changes/0.1/260五·F1）。
   置1=领取：候选线程已被暂停、没有别的可领取者时，队列里此刻存在的任务会在
   删除返回前由主线程推进；按stealOneTask的既有规则，有可领取的工作线程时主线程
   仍不取。该选项适合"宁可不守删除上限也要求队列任务尽快有人做"的调用方，
   需要自行保证队列任务会返回。 */
#ifndef VIOLA_THREADS_REMOVE_WAIT_STEAL
#define VIOLA_THREADS_REMOVE_WAIT_STEAL 0
#endif

/* 单线程上**嵌套委托**的深度上限（编译期可覆盖）。actor式委托是阻塞调用：
   委托A->B->A的每一轮都在两个线程各自的C栈上多叠一层
   `delegateCallCore`+适配函数+被调方法帧，环状/深链最终会把C栈耗尽
   （实测双方互调到约1万轮（每侧深度约5000）时0xC00000FD；见.ai_changes/0.1/
   259五·6）。到达上限时按**可捕获的RuntimeException**上报并放弃本次调用，
   而不是让进程静默栈溢出：报文说明"委托嵌套过深（调用链可能是环）"。
   取2048：约是实测崩溃深度（~5000）的40%，留出足够的栈余量；探测还验证了
   到达上限后异常能沿整条委托链正常传播、深度计数归还、后续委托照常工作。 */
#ifndef VIOLA_THREADS_DELEGATION_DEPTH_MAX
#define VIOLA_THREADS_DELEGATION_DEPTH_MAX 2048
#endif

/* 在任务队列的条件变量上做一次有界阻塞等待（调用方须持有s_queueMutex；
   本函数在等待期间会释放它，返回时重新持有——与pthread_cond_timedwait一致）。

   **它只是上限，不是节拍**：被唤醒的途径有两类——
   - 队列有新任务（enqueue广播，见viola$threads$enqueue）；
   - 某个监听器被置done（workerMain/stealOneTask在s_queueMutex下广播）。
   两类都是"真的有事发生"，故常规等待（等一个正在被工作线程执行的任务）会在
   任务完成的一瞬间被唤醒，不依赖超时。**正确性不依赖"收到唤醒"**：即便唤醒
   全部丢失（例如信号落在"尚未进入等待"的窗口里），超时也保证等待循环在
   POLL毫秒内回到循环顶部重新检查（见waitListener），不存在丢失唤醒导致的死等。

   超时的精度受平台限制：CLOCK_REALTIME（pthread条件变量的默认时钟）在
   Windows上经winpthreads实测有约15毫秒的粒度（更小的值被向上取整），
   POSIX（glibc）上是毫秒级。故它适合当"上限"用，不适合当精确节拍。
   由此带来的最坏延迟：**主线程负责、而工作线程依赖的事情**（全局资源管理器
   的请求——异步任务里的os/io调用；工作线程发出的增删请求的兑现）在"主线程
   处于等待循环"时最多晚POLL毫秒（Windows上约15毫秒）被处理。这条延迟是有界
   且可接受的：它只发生在"主线程真的无事可做"的时候（有任务完成或新任务入队
   都会立刻唤醒它），而"异步任务内部做大量os/io"这类热路径另有两条快速通道——
   提交请求的一方会先调用viola$threads$isMainThread把可能睡着的主线程叫醒，
   并给它一段"保持清醒"的窗口（见wakeParkedMainThread与s_mainStayAwakeUntil），
   窗口内的请求由主线程在微秒级内处理；主线程若正在纯计算、不经过任何等待
   循环，请求则由"主线程代缴窗口"在顺手兑现点处理（见s_resourceRequestArmed
   与convergeRequests），延迟同样是微秒～毫秒级，不再无限期推后。严格地说，
   纯计算情形的上界是"主线程下一次经过收敛点"——生成代码的每次函数调用/返回
   （以及尾递归回跳）都是收敛点，故实测p17_busyreq的等待为0毫秒；若主线程正卡在
   一个不经过任何收敛点的长cpart调用里，则推迟到它返回为止（那时它也无从被别的
   机制叫醒——有限的两个快速通道都要求主线程回到运行库代码）。只有"空闲了
   一段时间之后第一个请求"才可能吃满这段超时延迟。 */
static void waitOnQueueCond(void) {
    struct timespec deadline;
    clock_gettime(CLOCK_REALTIME, &deadline);
    /* 把毫秒加到秒/纳秒上（不假设time_t的宽度，按字段进位） */
    deadline.tv_sec += VIOLA_THREADS_WAIT_POLL_MS / 1000;
    deadline.tv_nsec += (long)(VIOLA_THREADS_WAIT_POLL_MS % 1000) * 1000000L;
    if (deadline.tv_nsec >= 1000000000L) {
        deadline.tv_sec += 1;
        deadline.tv_nsec -= 1000000000L;
    }
    pthread_cond_timedwait(&s_queueCond, &s_queueMutex, &deadline);
}

/* 主线程"被叫醒后保持清醒"的时长（毫秒，见wakeParkedMainThread与
   VIOLA_THREADS_WAIT_POLL_MS的说明）：叫醒主线程的一方**先判断
   "我是不是主线程"、后把请求登记到队列里**（见os.c/io/file.c/os/path.c的
   submitOrRun），故主线程醒来时请求可能还没到——这段时间让它先自旋着看几眼
   队列，而不是立刻又睡过去（否则每个请求都要吃满一次超时）。
   取1毫秒：远大于"醒来 + 登记请求"的耗时（微秒级），又短到不会让"叫一次就
   一直烧CPU"。 */
#ifndef VIOLA_THREADS_WAIT_KEEP_AWAKE_MS
#define VIOLA_THREADS_WAIT_KEEP_AWAKE_MS 1
#endif

/* 主线程是否正阻塞在s_queueCond上（见waitListener）。1=正阻塞。
   主线程在**持有s_queueMutex**时置1并进入限时等待、醒来后清0；任何"马上要请
   主线程做事"的线程把它清0并广播唤醒（见wakeParkedMainThread）。
   读写都在s_queueMutex下（原子访问只是与主线程热路径上的无锁读并存的形式），
   故"读它"与"主线程入睡判定"不会交错出丢失唤醒（见wakeParkedMainThread）。 */
static int s_mainParked = 0;

/* 主线程"保持清醒"的截止时刻（毫秒）。写方是唤醒者（见wakeParkedMainThread），
   读方是主线程自己：等待循环顶部的判定（见waitListener）是无锁原子读，
   入睡判定的双重检查在同一把锁内。写方**先写它、后清s_mainParked**，
   两者整体在s_queueMutex内完成。 */
static viola$lang$uint64 s_mainStayAwakeUntil = 0;

/* 唤醒可能正阻塞着的主线程（见s_mainParked）。

   调用点：任何"我马上要请主线程做事"的地方——三个资源请求的提交点会先调用
   viola$threads$isMainThread（见os.c/io/file.c/os/path.c的submitOrRun，
   threads.h对该接口的说明已写明这一点），工作线程发出的增删请求经
   markThreadRequestPending。它们**都不在热路径上**（前者每提交一个请求一次、
   后者每次增删请求一次），故这里多出的一次取锁+放锁不会影响计算热路径。

   顺序与正确性（**都在s_queueMutex内，与主线程的入睡判定互斥**——这是"叫醒
   不会被漏掉"的构造性依据）：
   1. 先写s_mainStayAwakeUntil：主线程的入睡判定（见waitListener）在同一把锁
      内先查它、后置s_mainParked=1。两边的写入/判定互斥，故交错只有两种：
      - 本函数先拿到锁：清醒期已推后，主线程随后的判定必然读到新鲜值，不会睡；
      - 主线程先拿到锁：它已置s_mainParked=1并进入限时等待（timedwait在锁内
        原子地释放锁并登记等待者），本函数随后的exchange必然读到1并广播。
      改前的版本在锁外先"读s_mainParked，为0就直接返回"：主线程在"查清醒期
      （读到过期值）与置s_mainParked=1之间"存在窗口，落在窗口里的请求既推后
      了清醒期又没广播（读到的还是0），主线程照睡不误，请求要等下一次超时
      （winpthreads上约15毫秒）。（p16_idle探针上这类尾巴与调度噪声同量级——
      开发机上以yieldCPU自旋代替入睡的POLL_MS=0构建也测到同样13～16毫秒的
      尖峰，故"本改动带来多少改善"在该探针上分不出来；保留它是因为窗口本身
      由构造证伪，而不是因为探针数字。）
   2. 再原子地把s_mainParked清0：只有**确实读到1**（主线程在阻塞）的一方去唤醒，
      故不会出现"每个worker调用都去广播"的风暴。
   3. 广播：条件变量上的等待者（主线程、以及其它waitListener的等待方）一起醒来
      重新检查（见waitListener：醒来后必定会drainRequests与stealOneTask）。 */
static void wakeParkedMainThread(void) {
    pthread_mutex_lock(&s_queueMutex);
    __atomic_store_n(&s_mainStayAwakeUntil,
                     nowMillis() + VIOLA_THREADS_WAIT_KEEP_AWAKE_MS,
                     __ATOMIC_RELEASE);
    if (__atomic_exchange_n(&s_mainParked, 0, __ATOMIC_ACQ_REL) == 1) {
        pthread_cond_broadcast(&s_queueCond);
    }
    pthread_mutex_unlock(&s_queueMutex);
}

/* 运行时初始化状态：0=未初始化，1=初始化中，2=已初始化。
   global_resource_manager.init()经initListener()回调到本函数，本函数
   又回调init()，形成相互递归；以状态机保证幂等，递归重入时直接返回，
   避免一次性重复分配/泄漏（见.ai_changes/0.1/#100）。 */
static int s_runtimeState = 0;

/* 前向声明：增删线程的收敛逻辑（见convergeThreadCount）要按"线程号 -> 线程对象"
   取当前线程数、并向注册表追加线程，二者的定义在下面的"对外接口"一节
   （它们各自要说明的东西更适合放在那里）。 */
static viola$lang$uint32 currentThreadsNum(void);
static int addWorker(void);   /* 返回1=已创建，0=创建失败（已整体回滚，见其说明） */
/* 下面这些的定义在文件后半段，但removeWorkers与reportPendingExceptions也要用
   （前者在"删除"一节、后者在"对外接口"之前）：先声明。各自的说明见定义处。 */
static void drainResourceRequests(void);
static int stealOneTask(void);
static int noThreadCanProgress(void);
static int claimStallReportSlot(viola$lang$uint64 now);
static void reportWaitStall(viola$lang$uint64 waitedMs);
/* "当前线程是否为主线程"的快速判定（实现与导出接口的定义在文件末的
   "对外接口"一节）：内部热路径用它，见isMainThreadFast的说明。 */
static viola$lang$bool isMainThreadFast(void);

/* 从**本线程自己的收件箱**取出一个代做调用并就地执行，返回1=做了一个、
   0=收件箱为空（或本线程没有收件箱）。isMain/my的取值与stealOneTask相同：
   主线程用s_mainInbox（执行者号0），工作线程用my->inbox（执行者号my->id）。

   与workerMain执行任务的做法完全一致：先声明"执行者是本线程"，执行完置done
   并唤醒等待该调用的线程（置done与唤醒在同一把队列锁下，理由同workerMain：
   委托方可能正阻塞在s_queueCond上）。委托方的listener（真实监听器）由代做
   适配函数（delegationTrampoline）在**执行期间**指向本线程，执行完由委托方
   自己恢复，故这里只改任务自己的listener->currentThreadId。

   调用点：workerMain（优先于公共队列）、stealOneTask（等待循环，主线程与
   工作线程都做）、delegateCall的等待循环（委托链A->B->A的推进）、
   removeWorkers的等待循环（主线程在删除等待期间也要把主线程自己收件箱里的
   代做调用做掉）。暂停/退出中的工作线程也允许做自己的收件箱：这些调用是别的
   线程正阻塞等待的，不做会让它们永远等下去；退役方只在收件箱为空时才退役
   （见retireIdleTopOne）。 */
static int takeOwnInboxTask(int isMain, WorkerSlot *my) {
    viola$threads$TaskQueue *inbox;
    viola$lang$uint32 executorId;
    viola$threads$FuncCall *call;
    if (isMain) {
        inbox = s_mainInbox;
        executorId = 0;
    } else {
        if (my == NULL) {
            return 0;
        }
        inbox = my->inbox;
        executorId = my->id;
    }
    pthread_mutex_lock(&s_queueMutex);
    if (inbox == NULL || inbox->size == 0) {
        pthread_mutex_unlock(&s_queueMutex);
        return 0;
    }
    call = inbox->queue[inbox->head];
    inbox->head = (inbox->head + 1) % inbox->capacity;
    inbox->size--;
    if (isMain) {
        __atomic_sub_fetch(&s_mainInboxPending, 1, __ATOMIC_RELAXED);
    } else {
        __atomic_sub_fetch(&my->inboxPending, 1, __ATOMIC_RELAXED);
    }
    pthread_mutex_unlock(&s_queueMutex);
    if (call == NULL) {
        return 0;
    }
    call->listener->currentThreadId = executorId;
    ((void (*)(void *, void *, viola$threads$Listener *))call->func)(
        call->args, call->rets, call->listener);
    pthread_mutex_lock(&s_queueMutex);
    __atomic_store_n(&call->listener->done, 1, __ATOMIC_RELEASE);
    pthread_cond_broadcast(&s_queueCond);
    pthread_mutex_unlock(&s_queueMutex);
    return 1;
}

/* 工作线程入口。
   两种"停止"状态（都在s_queueMutex下判定）：
   - shouldExit：正式退出请求（删除方已决定退役本线程），观察到即离开；
   - pause：**暂时**停止领取任务（删除方正在等本线程跑完手上的任务，见
     removeWorkers），期间置idle并等待删除方决定：置shouldExit（退役）或清pause
     （恢复工作，等待超时即如此）。
   idle的维护：本线程正在执行任务时必为0，没有在执行任务（等任务或被暂停）时为1；
   删除方据此判断"能否安全退役"（它只退役"已暂停且已空闲"的线程）。 */
static void *workerMain(void *arg) {
    WorkerSlot *slot = (WorkerSlot *)arg;
    /* 本线程的身份令牌在第一条指令就落进TLS（见viola$threads$currentThreadToken）：
       不能等首次调用时再查s_workers——新线程可能在本线程被登记进s_workers之前
       就开始执行任务，那一次查不到会退回0，而0是"未知线程"的身份，随后创建的
       wrapper/unsafe对象会被错误地归到"未知线程"名下。 */
    tlsThreadToken = slot->token;
    tlsThreadTokenKnown = 1;
    /* 收敛点（convergeRequests）服务本线程收件箱时要用槽位指针：缓存在TLS里，
       避免每次函数调用/返回都去s_workers里按pthread_t查找（见tlsOwnWorkerSlot）。 */
    tlsOwnWorkerSlot = slot;
    /* 等addWorker把本槽位**登记进s_workers**之后再开始领取任务：addWorker在
       创建本线程后还要在s_workerMutex下置started并把槽位写进数组，而本线程
       一起来就可能抢到公共队列里的任务、创建wrapper/unsafe对象。若在登记
       之前就有别的线程拿到那个对象并按令牌找所有者（findOwnerInbox扫描
       s_workers），会被误判成"所有者线程已退出"。addWorker全程持有
       s_workerMutex直到登记完成，故这里取一次同一把锁即可保证顺序；代价是
       线程启动时多一次无竞争的加解锁。 */
    pthread_mutex_lock(&s_workerMutex);
    pthread_mutex_unlock(&s_workerMutex);
    for (;;) {
        viola$threads$FuncCall *call = NULL;
        int exiting = 0;
        pthread_mutex_lock(&s_queueMutex);
        for (;;) {
            /* **先查自己的收件箱、再查公共任务队列**（.ai_changes/0.1/63二·1的
               答复(c)与259三.1）：收件箱里是别的线程委托本线程（所有者）执行
               的调用，委托方正阻塞等待，必须优先完成。收件箱非空时即便本线程
               已被暂停/请求退出也照做——退役方只在"收件箱为空且空闲"时才置
               shouldExit（见retireIdleTopOne与viola$threads$delegateCall的
               入队检查），故这里看到的待做调用不会是"已被判死的线程"的遗留。 */
            if (slot->inbox->size > 0) {
                break;
            }
            if (slot->shouldExit) {
                exiting = 1;
                break;
            }
            if (slot->pause) {
                /* 暂停：本线程未在执行任务（上一轮已把idle置0的任务做完了），
                   置idle并唤醒删除方，等它决定退役还是恢复 */
                if (!__atomic_load_n(&slot->idle, __ATOMIC_RELAXED)) {
                    __atomic_store_n(&slot->idle, 1, __ATOMIC_RELAXED);
                    pthread_cond_broadcast(&s_queueCond);
                }
                pthread_cond_wait(&s_queueCond, &s_queueMutex);
                continue;
            }
            if (viola$threads$queue->size > 0) {
                break;
            }
            __atomic_store_n(&slot->idle, 1, __ATOMIC_RELAXED);
            pthread_cond_wait(&s_queueCond, &s_queueMutex);
        }
        if (exiting) {
            /* 该线程被请求移除：不再取新任务，直接退出
               （已完成当前任务，等待中的任务仍留在队列里由其他线程执行）。
               置idle：退出后本线程当然"没有在执行任务"，删除方（见
               retireIdleTopOne）判定退役时看到的就是它；唤醒等待中的删除方。 */
            __atomic_store_n(&slot->idle, 1, __ATOMIC_RELAXED);
            pthread_cond_broadcast(&s_queueCond);
            pthread_mutex_unlock(&s_queueMutex);
            break;
        }
        if (slot->inbox->size > 0) {
            call = slot->inbox->queue[slot->inbox->head];
            slot->inbox->head = (slot->inbox->head + 1) % slot->inbox->capacity;
            slot->inbox->size--;
            __atomic_sub_fetch(&slot->inboxPending, 1, __ATOMIC_RELAXED);
        } else {
            call = viola$threads$queue->queue[viola$threads$queue->head];
            viola$threads$queue->head = (viola$threads$queue->head + 1) % viola$threads$queue->capacity;
            viola$threads$queue->size--;
        }
        __atomic_store_n(&slot->idle, 0, __ATOMIC_RELAXED);   /* 开始执行任务：本线程不再空闲 */
        pthread_mutex_unlock(&s_queueMutex);
        if (call != NULL) {
            call->listener->currentThreadId = slot->id;
            ((void (*)(void *, void *, viola$threads$Listener *))call->func)(
                call->args, call->rets, call->listener);
            /* 置done并唤醒等待者（见.ai_changes/0.1/241）：等待方现在会阻塞在
               s_queueCond上（见waitListener），故置done与唤醒必须在**同一把
               队列锁**下做——否则"等待方检查done==0 → 本线程置done并广播 →
               等待方这才进入等待"的窗口里广播会丢掉，等待方要白等一次超时
               （正确性仍在，超时兜底；这里消掉的是延迟）。 */
            pthread_mutex_lock(&s_queueMutex);
            /* done用release存储、等待方用acquire读（见waitListener）：
               等待方在循环外无锁读它，故这里是"我的任务副作用（异常等）已完成"
               的发布点；x86上就是一条普通存储，无额外成本（见.ai_changes/0.1/241
               的TSan复核）。 */
            __atomic_store_n(&call->listener->done, 1, __ATOMIC_RELEASE);
            pthread_cond_broadcast(&s_queueCond);
            pthread_mutex_unlock(&s_queueMutex);
        }
    }
    return NULL;
}

/* 暂停一个槽位：让它的工作线程完成当前任务后暂时不再领取任务。
   调用方须持有s_workerMutex（锁的顺序：先s_workerMutex，后s_queueMutex）。 */
static void pauseWorker(WorkerSlot *slot) {
    pthread_mutex_lock(&s_queueMutex);
    slot->pause = 1;
    pthread_cond_broadcast(&s_queueCond);
    pthread_mutex_unlock(&s_queueMutex);
}

/* 恢复一个被暂停但最终没被退役的槽位（见removeWorkers的收尾）：
   清除暂停标志并唤醒它，让它照旧领取任务。调用方须持有s_workerMutex。 */
static void resumeWorker(WorkerSlot *slot) {
    pthread_mutex_lock(&s_queueMutex);
    slot->pause = 0;
    pthread_cond_broadcast(&s_queueCond);
    pthread_mutex_unlock(&s_queueMutex);
}

/* 尝试退役顶端那一个"已暂停且已空闲"的槽位：请求它退出、等它退出、回收槽位。
   返回1=已退役，0=顶端槽位还没空闲（此时不能越过它去删更低的线程号）。

   为什么只能从顶端删：线程号即viola$threads$threads的下标，退役时要减掉线程数，
   只有"最大的那个线程号"减掉之后下标与线程号才仍然一一对应（中间的线程号被回收
   会让正在运行的线程看到自己的线程号被复用，其栈与复用该号的线程的栈并发读写）。
   因此被删的是"最先空闲的顶端那一段"，而不是"任意空闲线程"——这正是
   "删除既不有序也不即时"的来源（见文件头说明）。

   调用方必须是主线程，且**不得**持有s_workerMutex（本函数自己加锁；唯一的调用方
   removeWorkers正是在不持锁的等待循环里调用它）。 */
static int retireIdleTopOne(void) {
    pthread_mutex_lock(&s_workerMutex);
    if (s_workerNum == 0) {
        pthread_mutex_unlock(&s_workerMutex);
        return 0;
    }
    WorkerSlot *slot = s_workers[s_workerNum - 1];
    pthread_mutex_lock(&s_queueMutex);
    /* 只有"本次删除暂停过、且手上的任务已经做完"的线程可以被退役：
       idle保证它没有在执行任务（它的栈不再被读写），pause保证它是本次删除的
       目标（不是恰好空闲的其它线程）。started是防御性的：没能启动的槽位根本
       不会进入s_workers（见addWorker的回滚），故它恒为1，保留它只为保证
       pthread_join永远只作用于真正启动过的线程。 */
    /* 收件箱为空是退役的第三个条件（见viola$threads$delegateCall）：收件箱里
       可能有别的线程正阻塞等待的代做调用，退役会让它们永远等下去。该判定与
       delegateCall的入队同在s_queueMutex下，故"判定之后又排进一个代做调用"不会
       发生（入队方先取s_workerMutex、再取本锁，而本函数此时持有s_workerMutex）。 */
    int ready = slot->started && slot->pause
                && __atomic_load_n(&slot->idle, __ATOMIC_RELAXED)
                && slot->inbox->size == 0;
    if (ready) {
        slot->shouldExit = 1;
        pthread_cond_broadcast(&s_queueCond);
    }
    pthread_mutex_unlock(&s_queueMutex);
    if (!ready) {
        pthread_mutex_unlock(&s_workerMutex);
        return 0;
    }
    pthread_mutex_unlock(&s_workerMutex);
    /* 等它退出。此处不持有任何锁（见s_workerMutex）：它被唤醒后还要取队列锁
       （已持有、会随等待释放）、注册表读锁等，持锁等待没有好处。
       它已处于"暂停且空闲"，被唤醒后立刻观察到shouldExit并离开，
       故join不会久等——等待上限只用在"等它空闲"上（见removeWorkers）。 */
    pthread_join(slot->thread, NULL);
    pthread_mutex_lock(&s_workerMutex);
    /* 退役对应的槽位。不收缩数组（容量保留、下标不移动）：
       读方按线程号取对象，收缩会让下标与线程号的对应关系错位。 */
    pthread_rwlock_wrlock(&s_registryLock);
    if (viola$threads$threadsNum > 1) {
        /* 只减线程数，不清空槽位、不释放线程对象：可能已有别的线程按该线程号
           解析出了指针（见lookupThread），释放即访问已释放内存，置NULL即空指针
           解引用。旧对象留在槽位里"退役"；若之后在同一线程号上新增工作线程，
           槽位被新对象覆盖，旧对象成为不可回收的垃圾（见createThread之后的说明）。 */
        viola$threads$threadsNum--;
        /* 线程号到对象的下标对应关系变了一个（该号在表外）：让所有线程的查找
           缓存失效（见s_registryEpoch） */
        registryChanged();
    }
    pthread_rwlock_unlock(&s_registryLock);
    s_workerNum--;
    /* 收件箱随槽位一起释放：退役的前提是它为空（见上面的ready判据），且该
       线程已join（不会再有 takeOwnInboxTask 使用它）；本函数持有s_workerMutex，
       findOwnerInbox 找不到它（s_workerNum已减），delegateCallCore不会再把
       新的委托排进来。 */
    free(slot->inbox->queue);
    free(slot->inbox);
    free(slot);
    pthread_mutex_unlock(&s_workerMutex);
    return 1;
}

/* 尝试删除最多num个工作线程（.ai_changes/0.1/203一.1的答复）：
     1. 先让最顶端的num个候选"暂时停止领取任务"（见pauseWorker）；
     2. 在有界时间（waitMs，见下）内等它们各自跑完手上正在执行的任务（完成手上
        的任务、进入空闲态）；顶端的候选一空闲就退役它（见retireIdleTopOne），
        再接着等下一个；
     3. 超时、或本次删除已不再需要（期望数被别的线程改了回去，见循环内的判定）
        则恢复未退役的候选，它们照旧工作。
   返回实际删除的线程数。删除不即时也不有序：实际删掉了几个由"谁先空闲"决定，
   没删掉的部分只是"期望数低于实际数"（getThreadsNum仍会给出较高的数），
   由之后的增删请求继续收敛。

   waitMs是等待候选空闲的上限：主线程的**显式**增删请求传
   VIOLA_THREADS_REMOVE_WAIT_MS（"delThread在有界等待内收敛"的既有承诺，调用方
   可能被拖住整个上限）；"顺手兑现"点传0（见convergeRequests）——那里只退役
   "此刻已暂停且已空闲"的候选，绝不等待：顺手兑现点可能在生成代码的任意函数
   调用/返回处（见convergeThreadCountWait），不能让每次函数调用都可能被删除的
   等待上限拖住。传0时仍会尽最大努力：循环里的退one成功一次就继续退下一个
   （见下面的循环），故"顶端已空闲的那一段"仍会被一次退干净。

   **这里只保证"不打断正在执行的任务"，不保证"队列里还没被领取的任务会被执行"**：
   任务队列是所有工作线程共享的一个队列，不是每个线程各有一个（见
   viola$threads$queue）。候选线程一旦被暂停就不再领取新任务，因此：
   - 只要还剩至少一个未被删除的工作线程，队列里的任务仍会被它领取执行（删除
     只是可能延后它们，不会丢）；
   - 若删除到只剩主线程，队列里尚未被领取的异步任务就再也没人执行（主线程不取
     队列任务），等待方会一直等——这是既有行为，.ai_changes/0.1/203一.1(f)已接受。
   要做到"删前先把队列排空"需要让候选线程继续领取任务直到队列为空，但队列由
   其它线程随时补充（生产者不受删除方控制），等待只能收窄窗口、无法给出保证，
   却会让"队列几乎不空"的程序每次删除都白等满等待上限、并让主线程在删除期间
   无法处理资源请求——故不采用（见交付说明；如需"精确删到目标"请用
   setThreadsNum，它在静止的系统上可以完全收敛）。

   调用方必须是主线程（见convergeThreadCount），且不持有任何锁。 */
static viola$lang$uint32 removeWorkers(viola$lang$uint32 num, viola$lang$uint64 waitMs) {
    pthread_mutex_lock(&s_workerMutex);
    if (s_workerNum == 0) {
        pthread_mutex_unlock(&s_workerMutex);
        return 0;
    }
    if (num > s_workerNum) {
        num = s_workerNum;
    }
    /* 候选是线程号最大的num个：退役必须从高到低（见retireIdleTopOne），
       故只有顶端这一段能被删除 */
    viola$lang$uint32 first = s_workerNum - num;
    for (viola$lang$uint32 i = first; i < s_workerNum; i++) {
        pauseWorker(s_workers[i]);
    }
    pthread_mutex_unlock(&s_workerMutex);

    viola$lang$uint64 deadline = nowMillis() + waitMs;
    viola$lang$uint32 removed = 0;
    for (;;) {
        /* 请求可能已经被改了回去（工作线程上的addThread只登记期望计数，
           见addThread：它在删除等待期间把期望数抬了回来）——那本次删除就不该
           再继续，先把候选恢复再说（这正是"增删请求相互抵消"的正解：
           计数是权威，删除只是收敛动作）。 */
        if (expectedThreadsNum() >= currentThreadsNum()) {
            break;
        }
        if (retireIdleTopOne()) {
            removed++;
            if (removed >= num) {
                break;
            }
            continue;
        }
        if (nowMillis() >= deadline) {
            break;
        }
        /* 主线程在等待期间继续处理全局资源请求：被删的线程（或其它工作线程）
           可能正等着主线程处理资源请求才能完成任务，只顾等待会把它们一起卡住
           （与waitListener的做法一致；经drainResourceRequests防重入，
           见其说明）。 */
        if (isMainThreadFast()) {
            drainResourceRequests();
            /* 删除等待期间主线程也可能被别的线程委托（收件箱里的代做调用）：
               它正被阻塞等待，顺手做掉（见takeOwnInboxTask）。 */
            if (__atomic_load_n(&s_mainInboxPending, __ATOMIC_RELAXED) > 0) {
                takeOwnInboxTask(1, NULL);
            }
            /* 删除等待是不是也该"去任务队列取活干"（.ai_changes/0.1/64二·1的答复）：
               默认**不取**——执行队列任务会让本函数的有界等待（waitMs）失效，
               任务可能长跑甚至永不返回（见VIOLA_THREADS_REMOVE_WAIT_STEAL的
               说明与.ai_changes/0.1/260五·F1）。置位该宏（默认0）后，候选线程已
               被暂停、没有别的可领取者时，主线程按stealOneTask的既有规则代做
               （有可领取的工作线程时不取）。只在本轮还要继续等（waitMs>0）时
               走到这里，故"顺手兑现"点（waitMs=0）永远不受影响。 */
            if (VIOLA_THREADS_REMOVE_WAIT_STEAL) {
                stealOneTask();
            }
        }
        sleepShort();
    }
    /* 恢复没被退役的候选：它们只是"暂时停止领取任务"（见文件头说明） */
    pthread_mutex_lock(&s_workerMutex);
    for (viola$lang$uint32 i = first; i < s_workerNum; i++) {
        if (s_workers[i]->pause) {
            resumeWorker(s_workers[i]);
        }
    }
    pthread_mutex_unlock(&s_workerMutex);
    return removed;
}

/* 把实际线程数收敛到期望数：先补足（直接创建），再删除多余（见removeWorkers）。
   只在主线程执行——"增减线程的请求应当由主线程独立维护，而不是由其它线程直接
   操作"（见文件头说明），且不重入：主线程在等待退役期间会经资源管理器执行用户
   代码（见removeWorkers），用户代码再次增删时只登记期望计数，由外层这次收敛
   继续推进（故此处用一个标志挡住重入，而不是再加一把锁）。
   终止：实际数与期望数相等，创建失败（系统资源不足，见addWorker），或删除删不动了
   （顶端的候选一直不空闲，超时后留给之后的增删请求继续收敛）。
   waitMs是删除时等待候选空闲的上限（含义见removeWorkers）：主线程的显式增删
   请求传VIOLA_THREADS_REMOVE_WAIT_MS，"顺手兑现"点传0（见convergeRequests）。 */
static int s_converging = 0;

/* 上一次创建线程是否失败（系统资源不足等）。它挡住**自旋等待路径**里的重试：
   waitListener是自旋循环（每轮yieldCPU），若期望数因创建失败而始终高于实际数，
   每轮都再试一次失败的pthread_create会白烧CPU。下一个增删请求会再试一次
   （见convergeThreadCount清标志），失败不改变期望数——请求是用户提出的，
   实际线程数以getThreadsNum为准。 */
static int s_createFailed = 0;

static void convergeThreadCountWait(viola$lang$uint64 waitMs) {
    if (!isMainThreadFast() || s_converging) {
        return;
    }
    s_converging = 1;
    s_createFailed = 0;   /* 新的增删请求：允许再试一次创建 */
    for (;;) {
        viola$lang$uint32 actual = currentThreadsNum();
        viola$lang$uint32 expected = expectedThreadsNum();
        if (actual == expected) {
            break;
        }
        if (actual < expected) {
            if (!addWorker()) {
                break;   /* 创建失败（已回滚并置s_createFailed）：本轮到此为止 */
            }
            continue;
        }
        if (removeWorkers(actual - expected, waitMs) == 0) {
            break;
        }
    }
    s_converging = 0;
}

/* 显式请求（主线程调用增删接口）的收敛：删除允许等待到上限（既有语义）。 */
static void convergeThreadCount(void) {
    convergeThreadCountWait(VIOLA_THREADS_REMOVE_WAIT_MS);
}

/* 只补足欠下的增加（不删除）：主线程在空闲等待里调用（见waitListener）。
   工作线程上的addThread只登记期望计数（见addThread），若主线程不主动补足，
   那次添加要等到下一次增删请求才生效；而等待异步任务的主线程正好有空做这件事。
   删除不在此处执行：删除要暂停目标线程并等它跑完手上的任务（可能一直等到等待
   上限），不适合放在"顺带做一点"的空闲路径上，删除请求本就允许延后执行
   （见文件头说明）。
   创建失败（见addWorker）时立即停止，且不再重复尝试——本函数被自旋的
   waitListener每轮调用一次，重试会白烧CPU（见s_createFailed）。 */
static void convergeUp(void) {
    if (!isMainThreadFast() || s_createFailed) {
        return;
    }
    while (currentThreadsNum() < expectedThreadsNum()) {
        if (!addWorker()) {
            break;   /* 失败时addWorker已置s_createFailed */
        }
    }
}

/* ================= 待兑现请求与"顺手兑现"（见.ai_changes/0.1/209） ================= */

/* "有请求已记账、但尚未兑现"的标记。任何线程发出增删请求（addThread/delThread/
   setThreadsNum，见markThreadRequestPending）时置位；主线程在顺手兑现点兑现
   （见convergeRequests）时清除。它只是一条**廉价的提示**：热路径（栈操作助手）
   上先无锁读它，为0就直接返回，不取任何锁；实际是否还有请求要看"实际数 vs
   期望数"（见convergeRequests的收尾），故它不需要表达"恰好一次"。

   可见性用seq_cst的原子（与s_expectedNum同一套理由与写法，见.ai_changes/0.1/203
   一.1的答复）：请求方先改期望数、后置本标记，兑现方先清本标记、后读期望数，
   两侧都是seq_cst，故"清标记时已置位的请求"必定能被随后的兑现看到——不存在
   "请求被漏掉"的窗口（见convergeRequests的说明）。 */
static int s_requestPending = 0;

/* 顺手兑现的冷却截止时刻（毫秒，见VIOLA_THREADS_REQUEST_RETRY_MS）。
   只在主线程上读写（convergeRequests只由主线程执行），故不需要原子。 */
static viola$lang$uint64 s_requestRetryAfter = 0;

/* 登记一次增删请求：置"待兑现"标记。请求方（可能是工作线程）在改完期望数之后
   调用（先后顺序见s_requestPending的说明）。
   顺带唤醒可能正阻塞着的主线程（见wakeParkedMainThread）：兑现只由主线程做，
   它若正阻塞在等待循环里，这次请求要么等它的下一次超时（最多
   VIOLA_THREADS_WAIT_POLL_MS），要么更晚——叫醒它即可当场兑现。
   本函数不在计算热路径上（每次增删请求一次），故多出的这次检查无成本可言。 */
static void markThreadRequestPending(void) {
    __atomic_store_n(&s_requestPending, 1, __ATOMIC_SEQ_CST);
    wakeParkedMainThread();
}

/* 待兑现标记是否要清掉（即：是否已经兑现到"实际数不多于期望数"）。
   这一定义让"删到删不动"（顶端候选一直在执行任务）的请求保持待兑现，
   而"创建失败"（实际数少于期望数）不算——创建失败已被s_createFailed挡住重试
   （见convergeUp），反复重试只会反复打印诊断；下一次显式请求或等待路径会再试。 */
static int requestStillPending(void) {
    return currentThreadsNum() > expectedThreadsNum();
}

/* ================= 资源请求的"主线程代缴窗口"（见convergeRequests） ================= */

/* 背景：全局资源管理器（lang/global_resource_manager.c）的请求只能由主线程处理
   （请求入队后由主线程的等待循环调drainRequests排空；见os.c/io/file.c/os/path.c
   的submitOrRun：非主线程入队后自旋等待）。原先主线程只在**等待循环**里排空
   请求队列（waitListener/removeWorkers/reportPendingExceptions三处），若主线程
   正在长时间纯计算（不进入任何等待循环），工作线程的资源请求就会被无限期推迟
   ——实测：主线程跑75秒的尾递归计算时，工作线程的一次os.getcwd等待了75.48秒
   （见agHunt241c的p17_busyreq）。故"主线程负责、工作线程依赖的事情最晚POLL
   毫秒被处理"此前只在"主线程处于等待循环"时成立，本窗口把纯计算情形也覆盖掉。

   机制：提交方（三个submitOrRun）在入队**之前**先调用
   viola$threads$isMainThread，那里把本标记置1；主线程在**顺手兑现点**
   （convergeRequests——生成代码每次函数调用/返回都要经过，见pushStackA）看到
   标记后清0、打开一个时长VIOLA_THREADS_RESOURCE_DRAIN_WINDOW_MS的排空窗口，
   窗口内每VIOLA_THREADS_RESOURCE_DRAIN_POLLS个收敛点排空一次请求队列。于是
   "主线程在计算"时资源请求也会在微秒～毫秒级被处理。

   为什么不是"看到标记就排空一次"：提交方的置位在**入队之前**（isMainThread先
   被调用），一次排空可能整个落在"置位之后、入队之前"的空窗里，此时队列还是
   空的，请求随后才入队——单次排空会把它漏到下一次等待循环。窗口按**时间**计
   （而不是固定轮数）：提交方在置位与入队之间若被调度器抢占，窗口仍覆盖它恢复
   后的入队；窗口开着时主线程每POLLS个收敛点才检查一次时钟并排空一次（不是
   每个收敛点都取锁），故代价很小。没有请求时零开销：每个收敛点只多一次无锁读
   （s_resourceRequestArmed，与s_requestPending同一风格）。

   与等待循环里的排空互补：主线程若正阻塞在等待循环里，提交方的isMainThread
   调用会先把它叫醒（见wakeParkedMainThread）；本窗口管的是"主线程醒着并且在
   计算、不经过任何等待循环"的情形。 */

/* "有资源请求刚提交过"的标记：提交方（非主线程的isMainThread调用）置1，
   主线程在convergeRequests里清0。用release/acquire的原子访问：主线程看到1
   之后开启的排空窗口要覆盖到"置位线程随后的入队"，入队本身由资源管理器的
   互斥锁保护（见global_resource_manager.c）。它只是一条**廉价的提示**
   （与s_requestPending同一取舍）：漏不掉（清0在排空之前，见convergeRequests），
   多报也无妨。 */
static int s_resourceRequestArmed = 0;

/* 排空窗口的截止时刻（毫秒）与节拍（收敛点数）。都只在主线程上读写，故不需要
   原子。s_resourceDrainTicks>0表示窗口开着：每VIOLA_THREADS_RESOURCE_DRAIN_POLLS
   个收敛点排空一次；节拍归零时若已过截止时刻就关窗，否则续一个节拍。 */
static viola$lang$uint64 s_resourceDrainUntil = 0;
static int s_resourceDrainTicks = 0;

/* 窗口内两次排空之间的收敛点数（见上）。取64：在主线程的紧计算循环里约合亚微秒
   一次取锁（可以忽略），而请求的等待延迟上界也只有这么多收敛点——远小于任何
   需要它的时限（实测p16_idle的延迟预算是毫秒级）。 */
#ifndef VIOLA_THREADS_RESOURCE_DRAIN_POLLS
#define VIOLA_THREADS_RESOURCE_DRAIN_POLLS 64
#endif

/* 每次"收到新请求提交"后保持排空的时长（毫秒，见上）。取1000毫秒：足以覆盖
   提交方在置位与入队之间任何正常的调度延迟（包括被抢占一整个时间片，Windows
   默认约15毫秒），把"单次排空落在入队之前"的窗口基本关死。代价只在"确实有请求
   提交"后支付：窗口内每POLLS个收敛点一次取锁，故宁可取大。 */
#ifndef VIOLA_THREADS_RESOURCE_DRAIN_WINDOW_MS
#define VIOLA_THREADS_RESOURCE_DRAIN_WINDOW_MS 1000
#endif

/* 排空一次全局资源请求队列。
   防重入：排空的实现会执行用户代码（注册过的C处理函数/Viola处理函数），那段
   用户代码会再次走到收敛点（convergeRequests）并可能再次要求排空；嵌套排空
   本身不会死锁（drainRequests逐个取锁、逐个处理），但"处理函数里再处理一个
   请求、那个处理函数又处理一个……"会让C栈深度随队列长度增长。本标记只在主线程
   上读写（所有调用点都在isMainThreadFast()为真的分支里），故不需要原子；被挡住
   的那次不排空也没有损失：外层排空一直做到队列为空（见drainRequests）。 */
static int s_inResourceDrain = 0;
static void drainResourceRequests(void) {
    if (s_inResourceDrain) {
        return;
    }
    s_inResourceDrain = 1;
    viola$lang$global_resource_manager$drainRequests();
    s_inResourceDrain = 0;
}

/* 顺手兑现待处理的增删请求（见文件头的"兑现时机"说明）。
   调用点：五个线程接口（含纯查询）、五个栈操作助手、以及waitListener的等待循环
   ——即"主线程只要在执行编译产物或查询线程状态"就会经过的每一处。
   只由主线程执行（线程表的增删只由主线程维护，见文件头说明）；被s_converging
   挡住重入（主线程在删除等待期间会经资源管理器执行用户代码，那段用户代码可能
   再次走到这里）。
   删除**不等待**（waitMs为0，见removeWorkers）：顺手兑现点在热路径上，不能让
   每一次函数调用都可能被删除的等待上限拖住。兑现不了的（顶端候选正在执行任务）
   留待下一轮：标记重新置位、并设冷却（见VIOLA_THREADS_REQUEST_RETRY_MS），
   冷却期内的顺手兑现点直接返回，避免在热路径上反复暂停/恢复同一个忙线程。

   它同时是**资源请求的代缴点**：看到s_resourceRequestArmed就排空请求队列
   （见该标记与drainResourceRequests的说明）——主线程纯计算时工作线程的
   os/io请求也由此被及时处理，不再无限期推迟。 */
static void convergeRequests(void) {
    if (!isMainThreadFast()) {
        /* 工作线程也在收敛点上服务**自己的**收件箱（.ai_changes/0.1/64二·2的答复
           "可以"）：本线程在纯计算中（不经过任何等待循环/任务边界）也能在每次
           函数调用/返回的边界上执行别的线程委托给它的调用，委托方不再必须等
           本线程算完整个任务。语义与主线程的收敛点服务相同（二·1的答复）：
           用户可见的插入执行点扩展到任意调用边界；被执行的调用可能与本线程
           当前语句正在读写的状态交错。
           槽位指针在workerMain入口缓存进TLS（见tlsOwnWorkerSlot）；未知线程
           （C代码直接创建、没有槽位）不服务。inboxPending只在入队/取走时于
           s_queueMutex下增减，故这个无锁读不会漏报；为0（常规情形）只多一次
           原子读。tlsServicingInbox与主线程分支同义：被执行的代做调用会再次
           经过收敛点，不挡的话C栈深度会随收件箱长度增长。 */
        WorkerSlot *my = tlsOwnWorkerSlot;
        if (VIOLA_THREADS_WORKER_CONVERGE_POINTS
            && my != NULL
            && __atomic_load_n(&my->inboxPending, __ATOMIC_RELAXED) > 0
            && !tlsServicingInbox) {
            tlsServicingInbox = 1;
            takeOwnInboxTask(0, my);
            tlsServicingInbox = 0;
        }
        return;
    }
    /* 主线程收件箱里的代做调用（见s_mainInboxPending与259三.1）：别的线程正
       阻塞等待主线程执行这些调用；主线程在纯计算时不经过任何等待循环，故在这里
       （每次函数调用/返回的边界上）做掉一个。tlsServicingInbox挡住嵌套——被执行的
       代做调用会再次经过本函数，不挡的话C栈深度会随收件箱长度增长。为0时（常规
       情形）只多一次无锁读。 */
    if (__atomic_load_n(&s_mainInboxPending, __ATOMIC_RELAXED) > 0
        && !tlsServicingInbox) {
        tlsServicingInbox = 1;
        takeOwnInboxTask(1, NULL);
        tlsServicingInbox = 0;
    }
    /* 资源请求的代缴窗口（见s_resourceRequestArmed的说明）：主线程即使正在纯
       计算，也在这里把工作线程提交的资源请求排空掉，不再无限期推迟。
       顺序与s_requestPending一致的"先清后做"：清掉之后提交的请求会重新置位
       （下一次收敛点再开一次窗），清掉之前提交的请求由随后打开的窗口覆盖
       （窗口按时间计，见说明）。 */
    if (__atomic_load_n(&s_resourceRequestArmed, __ATOMIC_ACQUIRE)) {
        __atomic_store_n(&s_resourceRequestArmed, 0, __ATOMIC_RELAXED);
        s_resourceDrainUntil = nowMillis() + VIOLA_THREADS_RESOURCE_DRAIN_WINDOW_MS;
        s_resourceDrainTicks = VIOLA_THREADS_RESOURCE_DRAIN_POLLS;
        drainResourceRequests();
    } else if (s_resourceDrainTicks > 0 && --s_resourceDrainTicks == 0) {
        /* 节拍到：窗口还开着就续一拍；无论开不开都排空一次（关窗时再收个尾） */
        if (nowMillis() < s_resourceDrainUntil) {
            s_resourceDrainTicks = VIOLA_THREADS_RESOURCE_DRAIN_POLLS;
        }
        drainResourceRequests();
    }
    if (__atomic_load_n(&s_requestPending, __ATOMIC_SEQ_CST) == 0) {
        return;   /* 常规情形：热路径上只需这一次无锁读 */
    }
    if (nowMillis() < s_requestRetryAfter) {
        return;   /* 冷却中：上一次尝试没能兑现，不在热路径上反复重试 */
    }
    /* **先清后兑现**：清掉之后到达的请求会重新置位，故不会漏掉任何请求；
       清掉之前到达的请求，其"改期望数→置标记"都已在本行之前完成（同为seq_cst），
       随后的兑现必定看得到（见s_requestPending的说明）。 */
    __atomic_store_n(&s_requestPending, 0, __ATOMIC_SEQ_CST);
    convergeThreadCountWait(0);
    if (requestStillPending()) {
        /* 本次没能兑现（顶端候选正在执行任务）：请求仍在，等冷却后再试 */
        __atomic_store_n(&s_requestPending, 1, __ATOMIC_SEQ_CST);
        s_requestRetryAfter = nowMillis() + VIOLA_THREADS_REQUEST_RETRY_MS;
    }
}

/* 主线程的显式增删请求：在调用处即兑现（删除允许等待到上限，与既有语义一致），
   并顺带把之前工作线程欠下的请求一并兑现——它同样把"待兑现"标记清掉。
   不是主线程（工作线程上的请求）时立即返回：请求只登记（见markThreadRequestPending），
   由主线程在顺手兑现点兑现（见convergeRequests）。 */
static void fulfillRequestNow(void) {
    if (!isMainThreadFast()) {
        return;
    }
    __atomic_store_n(&s_requestPending, 0, __ATOMIC_SEQ_CST);
    convergeThreadCount();
    if (requestStillPending()) {
        /* 仍有没能退役的：留待顺手兑现点继续（见convergeRequests） */
        __atomic_store_n(&s_requestPending, 1, __ATOMIC_SEQ_CST);
        s_requestRetryAfter = nowMillis() + VIOLA_THREADS_REQUEST_RETRY_MS;
    }
}

/* 回滚一次失败的新增（见addWorker）：把线程数退回，让线程号与下标重新对应。
   线程对象留在viola$threads$threads里**不释放**：可能已有别的线程按该线程号
   解析出了指针（见lookupThread），释放即访问已释放内存；下一次在同一线程号上
   创建线程时该槽位被覆盖，旧对象成为不可回收的垃圾——与退役路径同一取舍
   （见retireIdleTopOne与.ai_changes/0.1/203一.1(g)）。
   调用方是主线程，且不持有任何锁。 */
static void rollbackNewThread(viola$lang$uint32 id) {
    pthread_rwlock_wrlock(&s_registryLock);
    if (viola$threads$threadsNum == id + 1) {
        viola$threads$threadsNum = id;
        registryChanged();   /* 该号回到表外：查找缓存整体失效（见s_registryEpoch） */
    }
    pthread_rwlock_unlock(&s_registryLock);
}

/* 新增工作线程失败（槽位分配或pthread_create失败）时的收尾：写一条stderr便于
   诊断、置s_createFailed（让自旋的等待路径不再重复尝试，见convergeUp）、
   返回addWorker的失败返回值0。调用方须已释放s_workerMutex（本函数要写stderr，
   不想在持锁时阻塞）。
   这条路径**不**崩溃：它是既有的"本次创建没成功"回滚协议（见addWorker），
   与viola$outOfMemory的"报错后崩溃"不同——"这次请求没兑现"本身是可恢复的：
   期望数不回退，实际线程数以getThreadsNum为准，下一次增删请求会再试。
   但它同样不静默：失败原因写到stderr（见.ai_changes/0.1/205）。 */
static int workerCreateFailed(const char *reason) {
    /* 写之前把stderr切到二进制模式（POSIX上是空操作）：Windows默认文本模式下
       这里写的'\n'会落地成"\r\n"，诊断文本与其它平台不一致（见.ai_changes/0.1/206一） */
    viola$io$print$ensureBinaryStdio();
    fprintf(stderr, "viola: cannot create worker thread: %s\n", reason);
    s_createFailed = 1;
    return 0;
}

/* 新增一个工作线程（真实创建pthread），并扩展线程槽数组与注册表。
   只由主线程调用（见convergeThreadCount与ensureRuntime）：
   增删线程的线程表操作由主线程独立维护，工作线程只登记期望计数。
   返回1=已创建，0=失败（**槽位分配**或pthread_create失败；此时**整体回滚**，
   线程表、期望数之外的状态都回到调用前的样子，期望数不回退——请求是用户提出的，
   实际数量以getThreadsNum为准，下一次增删请求会再试，见convergeThreadCount）。
   失败时置s_createFailed并写一条stderr，让自旋的等待路径不再重试（见
   workerCreateFailed/convergeUp）。
   注：本函数里另有**不**回滚的分配——线程对象与它的两个栈（见reserveThreadSlots
   与createThread），它们失败即报错后崩溃（见viola$outOfMemory与.ai_changes/0.1/205），
   因为"只建了半个线程"没有可用的状态可退；槽位分配（本函数的两处）则保留回滚，
   它的失败与pthread_create失败同级，是"这次创建没成功"而非"进程已无内存"。 */
static int addWorker(void) {
    pthread_mutex_lock(&s_workerMutex);
    /* 1. 扩展viola$threads$threads（线程号即下标） */
    pthread_rwlock_wrlock(&s_registryLock);
    viola$lang$uint32 id = viola$threads$threadsNum;
    reserveThreadSlots(id + 1);
    viola$threads$threads[id] = createThread();
    viola$threads$threadsNum = id + 1;
    /* 该号有了新的对象：让所有线程的查找缓存失效（见s_registryEpoch）。
       放在线程数写入之后：缓存失效必须覆盖"新对象已可被解析"的整个窗口。 */
    registryChanged();
    pthread_rwlock_unlock(&s_registryLock);
    /* 2. 槽位单独分配，指针数组扩容不会移动已分配槽位。
       此处刻意不用viola$malloc/viola$realloc，因为失败有回退（保留既有语义：
       失败即整体回滚，见.ai_changes/0.1/207五.2与下面的分支） */
    WorkerSlot **workers = (WorkerSlot **)realloc(s_workers,
                                                  sizeof(WorkerSlot *) * (s_workerNum + 1));
    WorkerSlot *slot = (WorkerSlot *)malloc(sizeof(WorkerSlot));
    if (workers == NULL || slot == NULL) {
        /* 分配失败：回滚（保留既有语义：这是"本次创建没成功"，不是"进程已无内存"，
           见workerCreateFailed）。realloc成功而malloc失败时新数组已经生效，
           必须写回（否则s_workers仍指向已被realloc释放的旧块）。
           两条分支都不会解引用NULL：workers为NULL时s_workers保持原块不动，
           slot为NULL时free(NULL)无害，且槽位从未被放进s_workers。 */
        free(slot);   /* slot为NULL时free(NULL)无害 */
        if (workers != NULL) {
            s_workers = workers;
        }
        pthread_mutex_unlock(&s_workerMutex);
        rollbackNewThread(id);
        return workerCreateFailed("out of memory for the worker slot");
    }
    s_workers = workers;
    slot->id = id;
    slot->token = __atomic_add_fetch(&s_nextThreadToken, 1, __ATOMIC_SEQ_CST);
    slot->shouldExit = 0;
    slot->started = 0;
    slot->pause = 0;
    /* 收件箱（见WorkerSlot的inbox）：分配失败即报错崩溃（与公共队列同一策略），
       故不会给"半个槽位"留下可回退的状态 */
    slot->inbox = createQueue();
    __atomic_store_n(&slot->inboxPending, 0, __ATOMIC_RELAXED);
    __atomic_store_n(&slot->idle, 0, __ATOMIC_RELAXED);
    /* 3. 创建pthread：失败则整个回滚，**绝不**把"没能启动"的槽位留在表里——
       workerMain没跑过，它的idle永远不会置1（若在顶端就永久挡住一切删除：
       retireIdleTopOne每次都要等满等待上限），而且对未启动的pthread_t调
       pthread_join是未定义行为（见retireIdleTopOne只join"已启动且空闲"的线程）。
       新线程只会取队列锁与注册表读锁（见workerMain与lookupThread），
       不会反过来等本函数，故在锁内创建线程不会死锁 */
    if (pthread_create(&slot->thread, NULL, workerMain, slot) != 0) {
        /* 回滚：收件箱也一并释放（它还没被任何线程使用，见WorkerSlot的inbox） */
        free(slot->inbox->queue);
        free(slot->inbox);
        free(slot);   /* s_workers里还没放它（此时仍未计入s_workerNum） */
        pthread_mutex_unlock(&s_workerMutex);
        rollbackNewThread(id);
        return workerCreateFailed("pthread_create failed (thread limit reached?)");
    }
    slot->started = 1;   /* 只有真正启动过的槽位才会被join（见retireIdleTopOne） */
    s_workers[s_workerNum] = slot;
    s_workerNum++;
    pthread_mutex_unlock(&s_workerMutex);
    return 1;
}

/* 确保运行时已初始化（线程数组、任务队列、工作线程、资源管理器） */
static void ensureRuntime(void) {
    if (s_runtimeState != 0) {
        return;
    }
    s_runtimeState = 1;
    /* 首次进入运行时的线程即主线程（工作线程只在本函数创建之后存在） */
    s_mainThread = pthread_self();
    s_hasMainThread = 1;
    viola$threads$queue = createQueue();
    /* 主线程的收件箱（见viola$threads$delegateCall与WorkerSlot的inbox） */
    s_mainInbox = createQueue();
    /* 主线程（线程0）。此时还没有其它线程存在，但读方一律按同一把锁进入
       （见lookupThread），故安装槽位同样在写锁下进行。 */
    pthread_rwlock_wrlock(&s_registryLock);
    viola$threads$threadsNum = 1;
    reserveThreadSlots(1);
    viola$threads$threads[0] = createThread();
    registryChanged();   /* 线程0可用：查找缓存整体失效（见s_registryEpoch） */
    pthread_rwlock_unlock(&s_registryLock);
    /* 默认1个工作线程（主线程 + 1个工作线程，共2个）。
       addWorker要取s_workerMutex与注册表写锁，故此处必须先放开上面的写锁；
       同理本函数整体不得在持有注册表锁时被调用（见s_registryLock）。
       创建失败（系统资源不足，见addWorker）时只是没有工作线程：下面的
       setExpectedThreadsNum把期望数设成实际线程数，二者仍一致。 */
    addWorker();
    /* 期望线程数=实际线程数（主线程 + 初始工作线程）。
       此后期望数只由增删请求改动（见addExpectedThreadsNum），
       实际线程数由主线程向它收敛。 */
    setExpectedThreadsNum(viola$threads$threadsNum);
    s_runtimeState = 2;
    /* 资源管理器的初始化会回调initListener->ensureRuntime，
       此时s_runtimeState已为2，递归调用直接返回 */
    viola$lang$global_resource_manager$init();
}

/* ================= 对外接口 ================= */

/* 解析"线程号 -> 线程对象"（读方入口，见s_registryLock）。
   只持锁到解析完成为止：线程对象一经创建即不移动也不释放（见removeWorker、
   createThread），故返回的指针在锁外使用始终有效，调用方也无需把后续的
   realloc等操作纳入锁内。
   线程号越界（或运行时尚未初始化完成）时返回NULL：调用方按"该线程不存在"
   静默处理——这类线程号只可能来自已退役的线程或初始化中的重入调用。

   **快路径走线程本地缓存**（见tlsLookupThread/s_registryEpoch）：命中时返回
   与"持读锁重新解析"相同的结果且不取任何锁。命中的三个条件：
   - 缓存非空；
   - 请求的线程号与缓存项相同（同一个线程会先后解析不同的号：工作线程每领一个
     任务都把它改写为自己的号，而任务所属的监听器可能换，见workerMain；
     缓存按**请求的号**为键，故换号只是未命中，不是错误）；
   - 代相同（线程表自缓存以来没有变动，对应关系仍然成立，见s_registryEpoch）。
   未命中时按原路（读锁内解析）并更新缓存；**只缓存非NULL的结果**。

   为什么这样是安全的：线程对象永不释放、永不移动（见createThread），故缓存的
   指针在内存上始终有效；"对应关系是否会变"由代判定兜住（见s_registryEpoch）。
   代本身在锁外读（acquire），与写锁内的release配对：读到相同的代，就意味着
   期间没有发生过任何增删线程的写操作。 */
static viola$threads$Thread *lookupThread(viola$lang$uint32 threadId) {
    if (tlsLookupThread != NULL && tlsLookupId == threadId
        && tlsLookupEpoch == __atomic_load_n(&s_registryEpoch, __ATOMIC_ACQUIRE)) {
        return tlsLookupThread;
    }
    pthread_rwlock_rdlock(&s_registryLock);
    /* 代在读锁内读，与本次解析同属一个一致快照：写方要改对应关系必须拿写锁，
       而写锁与读锁互斥，故"本次读到的对应关系"与"本次读到的代"必然配套。
       （即使写方在我们释放读锁后立刻加一，缓存项也只是立即失效、下次重新解析，
       不会把陈旧的对应关系留在缓存里。） */
    viola$lang$uint64 epoch = __atomic_load_n(&s_registryEpoch, __ATOMIC_RELAXED);
    viola$threads$Thread *thread = NULL;
    if (viola$threads$threads != NULL && threadId < viola$threads$threadsNum) {
        thread = viola$threads$threads[threadId];
    }
    pthread_rwlock_unlock(&s_registryLock);
    if (thread != NULL) {
        tlsLookupThread = thread;
        tlsLookupId = threadId;
        tlsLookupEpoch = epoch;
    }
    return thread;
}

/* 取当前线程数（注册表读锁内的快照）。增删接口自身可能运行在工作线程上，
   线程数可能正被别的线程改动，故一律经本函数读取；
   不能在持锁状态下调用增删（它们各自要取写锁，读写锁不可重入）。 */
static viola$lang$uint32 currentThreadsNum(void) {
    pthread_rwlock_rdlock(&s_registryLock);
    viola$lang$uint32 num = viola$threads$threadsNum;
    pthread_rwlock_unlock(&s_registryLock);
    return num;
}

void viola$threads$discardListener(viola$threads$Listener *listener) {
    if (listener == NULL) {
        return;
    }
    /* 注销登记：initListener已把监听器放进s_pendingListeners，而本函数的前提是
       它**从未入队**、无人等待（waitListener的注销与free不在此路径上）。
       不注销就free会让程序退出时的reportPendingExceptions（以及任何按表遍历的
       路径）读到已释放的监听器——ASan实测heap-use-after-free（见.ai_changes/0.1/
       235五.2）。监听器上不可能有任务异常（任务从未入队），故不取、不报告。 */
    unregisterPendingListener(listener);
    free(listener);
}

void viola$threads$initListener(viola$threads$Listener *listener, viola$lang$uint32 senderThreadId) {
    ensureRuntime();
    memset(listener, 0, sizeof(viola$threads$Listener));
    listener->currentThreadId = senderThreadId;
    /* done的读写一律走原子（见workerMain的说明）：这里只是初始化（监听器尚未
       被发布给任何线程），release与等待方的acquire配对即可。 */
    __atomic_store_n(&listener->done, 1, __ATOMIC_RELEASE);
    /* 登记为"尚未被等待"：等待（waitListener）时注销（见s_pendingListeners） */
    registerPendingListener(listener);
}

/* 报告一个"未捕获"的异常（声明与契约见threads.h）。
   形态固定为一行`viola: <消息>`（前缀 + what()的消息 + 换行）：
   - 前缀`viola: `与运行库其它诊断（"viola: out of memory in ..."、
     "viola: cannot create worker thread: ..."）一致；
   - 换行由本函数补上：原先入口调用的perror本身不写换行（writeStringToStream
     只写内容），多条未捕获异常的消息会挤在同一行上（见.ai_changes/0.1/220二.7）。
   what()给的文本可能自带换行（抛出位置行、被抑制异常链，见exception.c），
   此时该条异常占多行——那是它自己的内容，本函数不改写。 */
void viola$threads$reportUncaught(viola$lang$exception$Exception *exception,
                                  viola$threads$Listener *listener) {
    viola$lang$string *message = NULL;
    char *text = NULL;
    if (exception == NULL) {
        return;
    }
    /* what()给返回值槽位记一份新持有（见exception.c），报完要归还（见下） */
    viola$lang$exception$Exception$what$_0(exception, &message, listener);
    text = message == NULL ? NULL : viola$lang$string$toCharString(message);
    if (text != NULL) {
        /* 写之前把stderr切到二进制模式（POSIX上是空操作）：Windows默认文本模式
           下这里写的'\n'会落地成"\r\n"（见.ai_changes/0.1/206一） */
        viola$io$print$ensureBinaryStdio();
        /* 消息里含NUL字节时toCharString的结果在此截断：stderr是C流，只能写到
           第一个NUL（与print/perror同一既有限制） */
        fprintf(stderr, "viola: %s\n", text);
        free(text);
    }
    /* 递减并判断归零后再调析构：Exception/string 的__del__约定"计数已归零"，
       直接调用时计数仍为1（what()返回的持有 + 异常成员的持有），两个析构都不会
       做事——异常对象与消息字符串双双泄漏。实测：每次报告净增88B（异常48B +
       消息40B，见.ai_changes/0.1/209）。
       消息这里只归还what()的那份持有（异常析构随后释放它作为成员持有的那份），
       故路径上两份都归零。 */
    if (message != NULL
        && viola$lang$refcount_dec(&message->$refCount) == 0) {
        viola$lang$string$__del__$_0(message, NULL);
    }
    /* 释放调用方交出的那份持有：调用方（入口或reportPendingExceptions）不再持有
       该异常，故此处是它唯一的持有者。传给析构的listener用于虚分派（子类析构体
       需要它，见exception.c），与调用方交给本函数的那一份同源。 */
    if (viola$lang$refcount_dec(&exception->$refCount) == 0) {
        viola$lang$exception$Exception$__del__$_0(exception, listener);
    }
}

/* 停滞诊断的节奏（判据与全局节流的说明见文件后面的"等待循环的停滞诊断"一节）：
   一次等待持续超过VIOLA_THREADS_WAIT_STALL_MS才可能报第一条，之后每
   VIOLA_THREADS_WAIT_STALL_REPEAT_MS至多一条。定义在此是因为
   reportPendingExceptions的退出路径等待循环也要用（它在waitListener的定义
   之前）。两个宏都允许在编译时覆盖（与VIOLA_THREADS_REMOVE_WAIT_MS同一风格）。 */
#ifndef VIOLA_THREADS_WAIT_STALL_MS
#define VIOLA_THREADS_WAIT_STALL_MS 30000
#endif
#ifndef VIOLA_THREADS_WAIT_STALL_REPEAT_MS
#define VIOLA_THREADS_WAIT_STALL_REPEAT_MS 60000
#endif

/* 正在等待（waitListener或reportPendingExceptions的等待循环）中的线程数
   （含主线程）。它是"停滞"判据的一半：所有忙线程都停在这里时，没有任何线程
   能推进任务（见noThreadCanProgress）。任何线程都会增减它，故用原子操作；
   它只是一条诊断用的提示，不需要与别的状态构成不变量。 */
static viola$lang$uint32 s_waitingThreads = 0;

void viola$threads$reportPendingExceptions(void) {
    /* 取出全部未被等待的监听器：报告其中的任务异常（若有）并释放。
       程序入口在返回前调用（见__main__.c与.ai_changes/0.1/197二.9）。 */
    viola$threads$Listener **pending = NULL;
    viola$lang$uint32 count = 0;
    pthread_mutex_lock(&s_queueMutex);
    pending = s_pendingListeners;
    count = s_pendingCount;
    s_pendingListeners = NULL;
    s_pendingCount = 0;
    pthread_mutex_unlock(&s_queueMutex);
    for (viola$lang$uint32 i = 0; i < count; i++) {
        viola$threads$Listener *listener = pending[i];
        if (listener == NULL) {
            continue;
        }
        /* 先等任务完成再取异常：入口返回时工作线程可能仍在执行该任务，直接读取
           会漏报其中的异常。等待方式与waitListener完全一致（见其循环处的说明）：
           - 主线程处理全局资源请求（否则依赖主线程的任务会死等）；
           - 等待方代做队列里的任务（stealOneTask）：入口返回后若没有工作线程
             能领任务（被删到只剩主线程，或工作线程都停在自己的等待里），这个
             任务只有主线程自己能做（"主线程在无人可领时代做"的同一规则，见
             stealOneTask与.ai_changes/0.1/223二.9的答复）——否则队列里的任务无人
             领取，这里会无声地永久自旋（实测：探针p08_pending在AG_VARIANT_B=1
             下挂死，45秒超时只见横幅）；
           - "没有任何线程能推进"时周期性写一条停滞诊断（见noThreadCanProgress），
             不再静默死等；
           - 等待可阻塞（waitOnQueueCond）：任务完成与"本线程代做后完成"都会
             广播唤醒（见workerMain/stealOneTask），超时只是兜底，不假设唤醒
             一定送达。
           s_waitingThreads把本线程计为"停在等待里"：停滞判据要求所有忙线程都
           停在等待里（见noThreadCanProgress），不计数的话本路径的停滞永远
           不会被报出来；只把while循环本身计入（报告异常时本线程在做别的事）。 */
        viola$lang$uint64 waitStart = nowMillis();
        viola$lang$uint64 nextStallCheck = waitStart + VIOLA_THREADS_WAIT_STALL_MS;
        __atomic_fetch_add(&s_waitingThreads, 1, __ATOMIC_SEQ_CST);
        while (!__atomic_load_n(&listener->done, __ATOMIC_ACQUIRE)) {
            if (isMainThreadFast()) {
                drainResourceRequests();
            }
            if (stealOneTask() && isMainThreadFast()) {
                __atomic_store_n(&s_mainStayAwakeUntil,
                                 nowMillis() + VIOLA_THREADS_WAIT_KEEP_AWAKE_MS,
                                 __ATOMIC_RELEASE);
            }
            viola$lang$uint64 now = nowMillis();
            if (now >= nextStallCheck) {
                if (noThreadCanProgress() && claimStallReportSlot(now)) {
                    reportWaitStall(now - waitStart);
                }
                nextStallCheck = now + 1000;
            }
            if (VIOLA_THREADS_WAIT_POLL_MS > 0
                && (!isMainThreadFast()
                    || now >= __atomic_load_n(&s_mainStayAwakeUntil, __ATOMIC_ACQUIRE))) {
                pthread_mutex_lock(&s_queueMutex);
                if (!__atomic_load_n(&listener->done, __ATOMIC_ACQUIRE)
                    && nowMillis() >= __atomic_load_n(
                        &s_mainStayAwakeUntil, __ATOMIC_ACQUIRE)) {
                    __atomic_store_n(&s_mainParked, 1, __ATOMIC_RELEASE);
                    waitOnQueueCond();
                    __atomic_store_n(&s_mainParked, 0, __ATOMIC_RELEASE);
                }
                pthread_mutex_unlock(&s_queueMutex);
            } else {
                yieldCPU();
            }
        }
        __atomic_fetch_sub(&s_waitingThreads, 1, __ATOMIC_SEQ_CST);
        /* 报告该监听器上的异常（若有）。循环而非单次：报告的销毁按对象的实际类型
           虚分派，运行**子类的析构体**——体是在此处执行的用户代码，它若抛出，新异常
           落在同一个监听器上（见exception.c的转发前缀与generatedDestructor的
           合并文本），再报告一次（见.ai_changes/0.1/221二.10）。
           终止性：每一轮取走并释放一个对象，而"对象的析构体最多执行一次"
           （见.ai_changes/0.1/170(a)的虚分派），故轮数不超过本监听器上先后产生的
           异常对象个数。**唯一的例外**是"析构体每次都抛出"的类型（每轮都由用户的
           析构体体产生一个新对象，链可以无限延伸）——对这种病态代码，循环加一个
           上限以免在退出路径上挂死（超限即停止报告，剩余异常留在监听器上，
           与"不报告多余异常"的旧行为一致；不打印额外诊断，报告点的stderr形态
           仍只有异常消息行，见219/206口径）。 */
        /* 报告点在本线程上执行（入口返回前的主线程）：监听器的currentThreadId
           原先仍是**执行任务的线程号**，而下面reportUncaught的异常析构体按它
           做A栈压/弹——工作线程的栈号从主线程被操作，违反"A/B栈只由执行线程
           修改"的不变量（两个线程同时改同一个StackA会造成标记丢失，容量收缩时
           甚至是写入已释放内存）。报告前改成**实际报告线程**的线程号：任务已
           完成（上面的等待循环），该监听器此后只在本线程使用
           （见.ai_changes/0.1/249五·D1）。 */
        listener->currentThreadId = viola$threads$currentThreadId();
        viola$lang$uint32 reportGuard = 0;
        while (listener->exception != NULL && reportGuard < VIOLA_THREADS_REPORT_CHAIN_MAX) {
            reportGuard++;
            viola$lang$exception$Exception *exception = listener->exception;
            listener->exception = NULL;
            /* listener传本监听器（**非NULL**）：原先传NULL，于是只做基类释放、
               子类析构体不执行（见.ai_changes/0.1/221二.10的答复"请尽可能析构子类"）。
               传给它即可让lang/exception.c的转发前缀按对象的$$vtable转交实际类型的
               析构入口——编译器生成的析构入口**始终读listener**（序言取
               listener->exception、退出处按listener->currentThreadId回弹A栈），
               故NULL下根本不能调用它们，这正是"子类不析构"的根因。
               传本监听器而不是别的上下文：异常正是从它上面取下的，它就是该异常的
               持有者与持有期间的执行上下文（与入口把main的listener传给
               reportUncaught同一口径）。被报告的监听器不一定是堆分配的——这一点
               只影响"能否free它"（见本函数末尾），与能否把它交给析构无关：
               析构只读写它的exception/currentThreadId字段。 */
            viola$threads$reportUncaught(exception, listener);
        }
        /* 不释放监听器自身：登记表里的监听器不全是堆分配的——全局资源管理器
           的处理监听器是静态存储（见global_resource_manager.c），free它会破坏
           堆。等待被跳过的堆监听器由此残留；这条路径本就异常，且只发生在
           进程结束前，泄漏是可控的（见.ai_changes/0.1/197二.9）。 */
    }
    free(pending);
}


void viola$threads$enqueue(viola$threads$FuncCall *call) {
    ensureRuntime();
    /* 入队方把done清0（说明"任务尚未完成"）；队列锁的获取/释放（见下）与
       workerMain读取它的顺序无关紧要——done只在任务真的完成时被置1
       （见workerMain），这里的0是给"任务还没人做"准备的初值。 */
    __atomic_store_n(&call->listener->done, 0, __ATOMIC_RELAXED);
    pthread_mutex_lock(&s_queueMutex);
    /* 队列满时的扩容与失败策略见queuePush（与.ai_changes/0.1/205一致：分配失败
       即报错后崩溃，绝不丢弃任务——丢弃会让等待它的线程永久自旋）。 */
    queuePush(viola$threads$queue, call, "viola$threads$enqueue");
    /* 广播而不是signal（见.ai_changes/0.1/241）：等待方可能正阻塞在s_queueCond上
       （见waitListener），其中既有"等自己任务"的线程、也有"等队列里的活"的
       线程（work-stealing）；signal只叫醒一个，而叫醒的那个未必是本任务要
       唤醒的那个（它虽会顺手偷走任务执行，但"偷"只是它的顺手行为、不是它的
       等待目的，故signal下本任务的等待者可能睡着等超时）。等待方数量很少
       （每个在飞的嵌套等待一个），广播的代价可忽略。 */
    pthread_cond_broadcast(&s_queueCond);
    pthread_mutex_unlock(&s_queueMutex);
}

void viola$threads$executeInline(viola$threads$FuncCall *call) {
    ensureRuntime();
    /* 就地执行（见threads.h的契约）：本线程即该任务的执行线程，与workerMain
       一样按统一签名调用$async包装。任务在执行期间读的
       listener->currentThreadId由生成代码在initListener时初始化为**调用方**的
       线程号（`initListener(新listener, 外层listener->currentThreadId)`），故无需
       改写——被调方体内的栈操作（pushStackA/popStackA）据此落在本线程的栈上。
       执行完置done=1（release，与workerMain同一发布口径）：调用点随后的
       waitListener立即返回，任务的所有副作用对调用方可见。done自
       initListener起本来就是1（任务不曾入队、无人清0），此处显式再置一次，
       使"完成"的发布与本路径的语义自洽，不依赖initListener的初值口径。 */
    ((void (*)(void *, void *, viola$threads$Listener *))call->func)(
        call->args, call->rets, call->listener);
    __atomic_store_n(&call->listener->done, 1, __ATOMIC_RELEASE);
}

/* ================= 等待方代做任务（work-stealing，见.ai_changes/0.1/204五） ================= */

/* 取当前线程自己的WorkerSlot；不是工作线程（主线程、以及未知线程）时返回NULL。
   调用方不得持有s_workerMutex或s_queueMutex。

   指针有效期：返回的槽位只在"本线程正在执行任务"期间被使用——本函数只在
   waitListener里被调用，而工作线程调用waitListener时必然正处在某个任务的执行
   之中（见stealOneTask），此时slot->idle为0；删除方只退役"pause && idle"的槽位
   （见retireIdleTopOne），故本次使用期间本槽位不可能被退役与释放。
   槽位本身也不因s_workers的realloc而移动（槽位单独分配，见WorkerSlot的说明）。 */
static WorkerSlot *lookupOwnWorkerSlot(void) {
    pthread_t self = pthread_self();
    WorkerSlot *slot = NULL;
    pthread_mutex_lock(&s_workerMutex);
    for (viola$lang$uint32 i = 0; i < s_workerNum; i++) {
        if (pthread_equal(s_workers[i]->thread, self) != 0) {
            slot = s_workers[i];
            break;
        }
    }
    pthread_mutex_unlock(&s_workerMutex);
    return slot;
}

/* 是否有**可以领取任务的**工作线程：至少存在一个既没被暂停、也没有被请求退出、
   且已经启动（started）的槽位。主线程据此决定要不要代做（见stealOneTask）。
   调用方不得持有s_queueMutex（本函数取s_workerMutex，加锁顺序见其说明的
   "先s_workerMutex、后s_queueMutex"）。 */
static int anyWorkerCanSteal(void) {
    int found = 0;
    pthread_mutex_lock(&s_workerMutex);
    for (viola$lang$uint32 i = 0; i < s_workerNum; i++) {
        WorkerSlot *slot = s_workers[i];
        if (slot->started && !slot->pause && !slot->shouldExit) {
            found = 1;
            break;
        }
    }
    pthread_mutex_unlock(&s_workerMutex);
    return found;
}

/* 等待方代做任务：等待自己的异步任务时，若队列里还有待执行的任务，就自己领取并
   执行一个（与工作线程领取任务的做法完全一致，见workerMain）。

   解决的问题（见.ai_changes/0.1/204五）：被async调用的函数体内部再发起并等待一次
   async调用时，执行外层任务的那个工作线程在等一个"排在它自己后面的任务"——
   默认线程数（主线程 + 1个工作线程）下没有第二个线程能领取内层任务，等待方与
   被等待的任务互相等待，整个程序挂死。

   **主线程在"无人可领取"时代做**（见.ai_changes/0.1/223二.9的答复"考虑主线程代做
   任务"）：本函数原先对主线程直接返回0（主线程不取队列任务，见.ai_changes/0.1/203
   一.1(f)），于是 setThreadsNum(1) 之后 `async int v = twice(21); print(v)` 形状里
   队列中的任务无人领取，等待无上限、无任何诊断，永久自旋（实测15秒/40秒两次超时，
   探针p06_wait_no_worker）。现在：
   - **没有任何可以领取任务的工作线程时**（一个工作线程都没有，或现有的都在暂停/
     退出中——见anyWorkerCanSteal），主线程与工作线程走同一套领取/执行逻辑；
   - **有可领取的工作线程时主线程仍不取队列任务**：这是默认线程数（主线程+工作线程）
     下既有的可观察行为——async任务由工作线程执行（`viola.threads.isMainThread()`
     在任务体内为假，并发模板concurrency_hunt的"async任务的执行者是工作线程"一条就
     钉住了它），主线程保留自己"处理全局资源请求"的角色。故多线程路径的并发语义
     逐字节不变，只有"没人干活"的形态被救活；
   - 线程数、期望线程数与队列本身都不变（代做不创建也不删除线程），只是"等待方
     自己把队列里的活干了"，等待因此能收敛；
   - 随之修正的语义：删到只剩主线程后，**正在等待**的主线程会把队列里的任务做完
     （原先记录为"删到只剩主线程后队列里尚未被领取的任务不会被执行"，见
     .ai_changes/0.1/203一.1(f)）——等待者本就无法继续，代做是唯一能不挂起的选择；
     不等待的主线程（或不发起异步调用的程序）行为不变。

   不变量（改动本函数时必须维持）：
   1. 只有"正在执行任务的等待方"代做：工作线程调用waitListener时必在任务执行中
      （见lookupOwnWorkerSlot），主线程则正在执行入口函数（它的等待就发生在入口
      函数的调用链上），故本函数不会把**空闲**线程卷进任务执行；
   2. 处于暂停（pause）或退出（shouldExit）中的**工作线程**不代做：删除方要求
      候选线程停止领取任务（见pauseWorker/removeWorkers）。代价是这类等待最多被
      延迟到删除的等待上限（VIOLA_THREADS_REMOVE_WAIT_MS，超时即恢复候选线程），
      不是永久挂死。主线程不可删除，不存在这两个状态；
   3. 领取（从队列取出）在s_queueMutex下原子完成，一个任务绝不会被两个线程领取；
      因此不会出现"等待方执行自己正在等待的任务"以外的自等待——而若恰好取到的就是
      自己等待的那个任务，执行完即置done，等待随之结束（与同步调用等效，仍然终止）；
   4. 被代做任务的listener->currentThreadId置为代做线程的线程号（主线程为0，
      与workerMain一致）：该任务内的标记压栈/弹栈落在这个线程自己的A/B栈上，
      与嵌套的函数调用同源（生成代码的压/弹是配对的），不会与别的线程共用同一个栈；
   5. 代做不创建也不删除线程、不改动期望线程数：getThreadsNum/getExpectedThreadsNum
      的语义不变（期望数仍只由增删请求决定，见addExpectedThreadsNum）；
   6. 代做是嵌套执行（在被代做处的C栈上），嵌套深度等于用户程序"等待链"的长度，
      与同步嵌套调用同阶；没有可代做的任务时本函数立即返回，等待方照旧空转等待。

   返回1=代做了一个任务（调用方应回头检查自己的listener），0=队列空或本线程不代做。 */
static int stealOneTask(void) {
    int isMain = isMainThreadFast();
    WorkerSlot *my = NULL;
    viola$lang$uint32 executorId;
    ensureRuntime();
    if (isMain) {
        executorId = 0;   /* 不变量4：主线程即线程号0（它的A/B栈就是这个号的栈） */
    } else {
        my = lookupOwnWorkerSlot();
        if (my == NULL) {
            return 0;   /* 不是已知的工作线程：无法确定该把任务的标记压到哪个栈上 */
        }
        executorId = my->id;
    }
    /* **先做自己收件箱里的代做调用**（.ai_changes/0.1/63二·1的答复(c)）：这些是
       别的线程正阻塞等待本线程完成的调用，任何情况下都优先于公共队列，也不受
       "主线程只在没人可代做时才取公共队列"的限制（收件箱是主线程**自己的**
       责任，别人替不了）。 */
    if (takeOwnInboxTask(isMain, my)) {
        return 1;
    }
    if (isMain && anyWorkerCanSteal()) {
        /* 主线程只"救没人干的活"：有工作线程可领任务时它不取（见函数头的说明），
           免得默认线程数下async任务的执行者从工作线程变成主线程。
           注意：本判定必须在取s_queueMutex**之前**做——anyWorkerCanSteal要取
           s_workerMutex，而既定的加锁顺序是"先s_workerMutex、后s_queueMutex"
           （见s_registryLock的说明与pauseWorker），反过来会与删除路径死锁。
           判定与领取之间的竞态无害：工作线程恰好在这一瞬被暂停/启动时，要么主线程
           多做一个任务、要么本轮的等待方（工作线程）自己领取。 */
        return 0;
    }
    pthread_mutex_lock(&s_queueMutex);
    if (viola$threads$queue == NULL || viola$threads$queue->size == 0 ||
        (!isMain && (my->pause || my->shouldExit))) {
        pthread_mutex_unlock(&s_queueMutex);
        return 0;   /* 不变量2（主线程没有pause/shouldExit） */
    }
    viola$threads$FuncCall *call = viola$threads$queue->queue[viola$threads$queue->head];
    viola$threads$queue->head = (viola$threads$queue->head + 1) % viola$threads$queue->capacity;
    viola$threads$queue->size--;
    pthread_mutex_unlock(&s_queueMutex);
    if (call == NULL) {
        return 0;
    }
    /* 与workerMain执行任务的做法一致：先声明"执行者是本线程"（任务内的标记压/弹栈
       据此选择线程），执行完置done唤醒等待该任务的线程（置done与唤醒在同一把
       队列锁下，理由同workerMain：等待方阻塞在s_queueCond上） */
    call->listener->currentThreadId = executorId;
    ((void (*)(void *, void *, viola$threads$Listener *))call->func)(
        call->args, call->rets, call->listener);
    pthread_mutex_lock(&s_queueMutex);
    __atomic_store_n(&call->listener->done, 1, __ATOMIC_RELEASE);   /* 见workerMain */
    pthread_cond_broadcast(&s_queueCond);
    pthread_mutex_unlock(&s_queueMutex);
    return 1;
}

/* ================= 跨线程调用的代为执行（actor式委托，见.ai_changes/0.1/63二·1/二·2的答复与259三.1/三.2） ================= */

/* 一次在途的委托调用。放在**委托方线程的C栈**上（delegateCall是阻塞调用，
   等到done之前栈帧一直有效），故不需要堆分配、也不需要释放。

   三个监听器的分工：
   - wait：队列项自己的监听器。workerMain/takeOwnInboxTask执行任务时把它的
     currentThreadId置为执行线程号，执行完置done；委托方在它上面等待完成。
   - real：委托方**自己的**监听器。被调方在所有者线程上直接读写它——异常写进
     real->exception（与同步调用完全一致，委托方返回后按普通调用处理），A栈按
     real->currentThreadId压/弹；适配函数把real->currentThreadId临时指向执行
     线程，委托方在等待结束后恢复（见delegateCallCore）。
   - call.listener = &wait（不是real）：workerMain会把call->listener->done置1，
     若指向real就会把委托方自己的异步任务误标为完成。 */
typedef struct Delegation {
    viola$threads$FuncCall call;
    viola$threads$Listener wait;
    void (*func)(void *, void *, viola$threads$Listener *);
    void *args;
    void *rets;
    viola$threads$Listener *real;
} Delegation;

/* 队列项的通用入口（见Delegation）：把真实监听器的执行线程号指到本线程，再执行
   用户给出的函数。执行线程号由执行方（workerMain/takeOwnInboxTask）写进
   wait.currentThreadId；real->currentThreadId的**恢复**由委托方负责（它仍在
   等待，直到done发布）。real为NULL时（运行库内部不带上下文的调用）跳过。 */
static void delegationTrampoline(void *$$args, void *$$rets,
                                 viola$threads$Listener *$$listener) {
    Delegation *delegation = (Delegation *)$$args;
    (void)$$rets;
    (void)$$listener;
    if (delegation->real != NULL) {
        delegation->real->currentThreadId = delegation->wait.currentThreadId;
    }
    delegation->func(delegation->args, delegation->rets, delegation->real);
}

/* 在委托方的等待循环里报告"所有者线程迟迟不执行"的诊断（见delegateCallCore）。
   与reportWaitStall同一形态（一行、`viola: `前缀）与同一全局节流
   （claimStallReportSlot）：只报事实，不超时终止。 */
static void reportDelegateStall(viola$lang$uint64 waitedMs, viola$lang$uint64 ownerToken,
                                const char *what) {
    viola$io$print$ensureBinaryStdio();
    fprintf(stderr,
            "viola: waited %llus for the owning thread (token %llu) to run a delegated "
            "call '%s' (the owner is busy or waiting; the caller cannot make progress)\n",
            (unsigned long long)(waitedMs / 1000),
            (unsigned long long)ownerToken,
            what == NULL ? "?" : what);
}

/* 报告"所有者线程已退役、无法代做"（见delegateCallCore的runInlineIfUnavailable
   为0的分支）。报文形态与生成代码的所有权守卫一致（RuntimeException、含
   "<类>.<方法>"与源位置），只是把"不能从别的线程调用"换成"所有者已退出"；
   位置行手工拼进报文（nullValueReport不带位置，见runtime.h的说明）。 */
static void reportOwnerGone(const char *what, const char *file, viola$lang$uint32 line,
                            viola$threads$Listener *listener) {
    char message[512];
    if (file != NULL) {
        snprintf(message, sizeof(message),
                 "thread ownership: '%s' cannot run because the thread that created the "
                 "object has exited (objects owned by a retired thread can only be released)"
                 "\n\tat %s line %u",
                 what == NULL ? "?" : what, file, (unsigned)line);
    } else {
        snprintf(message, sizeof(message),
                 "thread ownership: '%s' cannot run because the thread that created the "
                 "object has exited (objects owned by a retired thread can only be released)",
                 what == NULL ? "?" : what);
    }
    message[sizeof(message) - 1] = '\0';
    viola$lang$exception$nullValueReport(listener, message);
}

/* 报告"委托嵌套过深"（见VIOLA_THREADS_DELEGATION_DEPTH_MAX）：可捕获的
   RuntimeException，报文说明调用链可能是环，带调用点的what与源位置。
   位置行与reportOwnerGone一样手工拼进报文（nullValueReport不带位置）。 */
static void reportDelegationDepth(const char *what, const char *file,
                                  viola$lang$uint32 line,
                                  viola$threads$Listener *listener) {
    char message[512];
    if (file != NULL) {
        snprintf(message, sizeof(message),
                 "thread ownership: delegated call '%s' exceeds the delegation nesting "
                 "limit (%d): cross-thread calls block until the owner runs, and every "
                 "nesting level consumes C stack (is the call chain cyclic?)\n\tat %s line %u",
                 what == NULL ? "?" : what, (int)VIOLA_THREADS_DELEGATION_DEPTH_MAX,
                 file, (unsigned)line);
    } else {
        snprintf(message, sizeof(message),
                 "thread ownership: delegated call '%s' exceeds the delegation nesting "
                 "limit (%d): cross-thread calls block until the owner runs, and every "
                 "nesting level consumes C stack (is the call chain cyclic?)",
                 what == NULL ? "?" : what, (int)VIOLA_THREADS_DELEGATION_DEPTH_MAX);
    }
    message[sizeof(message) - 1] = '\0';
    viola$lang$exception$nullValueReport(listener, message);
}

/* 寻找所有者线程的收件箱（见delegateCallCore）。成功时返回收件箱并置*slot；
   主线程（令牌1）返回s_mainInbox且*slot为NULL。找不到（令牌未知/线程已退役）
   返回NULL。调用方必须持有s_workerMutex（本函数不取锁）：返回的收件箱在
   s_workerMutex内被使用到入队完成，故不会与退役竞态。 */
static viola$threads$TaskQueue *findOwnerInbox(viola$lang$uint64 ownerToken,
                                               WorkerSlot **slot) {
    *slot = NULL;
    if (ownerToken == 1) {
        return s_mainInbox;
    }
    for (viola$lang$uint32 i = 0; i < s_workerNum; i++) {
        if (s_workers[i]->token == ownerToken) {
            *slot = s_workers[i];
            return s_workers[i]->inbox;
        }
    }
    return NULL;
}

/* delegateCall/delegateDestructor的共同实现（见threads.h的接口说明）。
   runInlineIfUnavailable为1时（析构委托），所有者不可用就**就地执行**；为0时
   （普通方法调用）上报"所有者已退出"的RuntimeException、不执行被调方。 */
static void delegateCallCore(viola$lang$uint64 ownerToken,
                             void (*func)(void *, void *, viola$threads$Listener *),
                             void *args, void *rets,
                             viola$threads$Listener *listener,
                             const char *what, const char *file,
                             viola$lang$uint32 line,
                             int runInlineIfUnavailable) {
    Delegation delegation;
    WorkerSlot *slot = NULL;
    viola$threads$TaskQueue *inbox = NULL;
    viola$lang$uint32 savedThreadId;
    viola$lang$uint64 waitStart;
    viola$lang$uint64 nextStallCheck;
    ensureRuntime();
    if (ownerToken == 0 || ownerToken == viola$threads$currentThreadToken()) {
        /* 未知线程（令牌0）或本线程就是所有者：就地执行（不排队）。 */
        func(args, rets, listener);
        return;
    }
    /* **入队之前**记下真实监听器的执行线程号：入队后所有者可能立刻执行适配
       函数并把它改成所有者线程号，之后再读就会读到错的值，恢复时会把调用方
       的监听器永久指向所有者的栈（实测会破坏后续的A栈配对）。 */
    savedThreadId = listener != NULL ? listener->currentThreadId : 0;
    /* 定位所有者并**在其s_workerMutex保护下完成入队**：退役路径要取同一把锁，
       故"找到收件箱"与"判定线程正在退出"不会被退役插进来；入队之后再退役也
       不会发生（retireIdleTopOne要求收件箱为空，见那里）。 */
    pthread_mutex_lock(&s_workerMutex);
    inbox = findOwnerInbox(ownerToken, &slot);
    if (inbox == NULL) {
        pthread_mutex_unlock(&s_workerMutex);
        if (runInlineIfUnavailable) {
            func(args, rets, listener);
        } else {
            reportOwnerGone(what, file, line, listener);
        }
        return;
    }
    pthread_mutex_lock(&s_queueMutex);
    if (slot != NULL && slot->shouldExit) {
        /* 该线程已被请求退出（退役判定发生在收件箱为空时）：不再接收新的委托 */
        pthread_mutex_unlock(&s_queueMutex);
        pthread_mutex_unlock(&s_workerMutex);
        if (runInlineIfUnavailable) {
            func(args, rets, listener);
        } else {
            reportOwnerGone(what, file, line, listener);
        }
        return;
    }
    /* 嵌套委托的C栈预算（见VIOLA_THREADS_DELEGATION_DEPTH_MAX）：环形/深链
       委托每层都在这条C栈上多一帧，到上限就按可捕获异常上报，绝不让进程
       静默栈溢出。析构委托没有"拒绝"的余地（对象必须被回收），到上限时就地
       执行实现（其体内的方法调用若再委托会继续被本限制挡住）。 */
    if (tlsDelegationDepth >= VIOLA_THREADS_DELEGATION_DEPTH_MAX) {
        pthread_mutex_unlock(&s_queueMutex);
        pthread_mutex_unlock(&s_workerMutex);
        if (runInlineIfUnavailable) {
            func(args, rets, listener);
        } else {
            reportDelegationDepth(what, file, line, listener);
        }
        return;
    }
    delegation.call.args = &delegation;
    delegation.call.rets = NULL;
    delegation.call.func = (void *)&delegationTrampoline;
    delegation.call.listener = &delegation.wait;
    delegation.wait.exception = NULL;
    delegation.wait.currentThreadId = 0;
    __atomic_store_n(&delegation.wait.done, 0, __ATOMIC_RELAXED);
    delegation.func = func;
    delegation.args = args;
    delegation.rets = rets;
    delegation.real = listener;
    queuePush(inbox, &delegation.call, "viola$threads$delegateCall");
    /* 本层计入嵌套深度（见VIOLA_THREADS_DELEGATION_DEPTH_MAX）：从入队到
       完成之间，本线程的C栈上一直有 delegateCallCore 这一帧。 */
    tlsDelegationDepth++;
    if (slot == NULL) {
        /* 主线程的收件箱：记进计数，让主线程在收敛点也能看到它（见
           s_mainInboxPending与convergeRequests） */
        __atomic_add_fetch(&s_mainInboxPending, 1, __ATOMIC_RELAXED);
    } else {
        /* 工作线程的收件箱：同样记进计数，让它在**纯计算**的收敛点上也能看到
           并执行（见WorkerSlot.inboxPending与.ai_changes/0.1/64二·2的答复）。 */
        __atomic_add_fetch(&slot->inboxPending, 1, __ATOMIC_RELAXED);
    }
    /* 唤醒可能正阻塞在条件变量上的所有者（workerMain/takeOwnInboxTask的等待方
       与其它等待方一起醒来重新检查）。 */
    pthread_cond_broadcast(&s_queueCond);
    pthread_mutex_unlock(&s_queueMutex);
    pthread_mutex_unlock(&s_workerMutex);

    /* 等待所有者完成。等待期间本线程不空转：先做自己收件箱里的代做调用，主线程
       还排空全局资源请求——委托链A->B->A因此不会自锁：每一方等的是对方的收件箱，
       而每一方在等待时都会把自己的收件箱做掉。 */
    waitStart = nowMillis();
    nextStallCheck = waitStart + VIOLA_THREADS_WAIT_STALL_MS;
    for (;;) {
        int isMain;
        WorkerSlot *my = NULL;
        viola$lang$uint64 now;
        if (__atomic_load_n(&delegation.wait.done, __ATOMIC_ACQUIRE)) {
            break;
        }
        isMain = isMainThreadFast();
        if (isMain) {
            takeOwnInboxTask(1, NULL);
            drainResourceRequests();
            /* 顺带兑现工作线程发出的增删线程请求（与waitListener一致）：
               convergeRequests同时是资源请求的代缴点与主线程收件箱的服务点，
               故这里不再单独调用convergeUp。 */
            convergeRequests();
        } else {
            my = lookupOwnWorkerSlot();
            takeOwnInboxTask(0, my);
        }
        /* 等待期间也像waitListener一样代做公共队列里的任务（见stealOneTask）：
           所有者可能正在等一个公共任务，而在没有工作线程可领时只有等待方能
           推进它；不做就会与本委托互相等待。主线程的"有工作线程可领时不取"
           规则仍由stealOneTask维持。 */
        if (!__atomic_load_n(&delegation.wait.done, __ATOMIC_ACQUIRE)) {
            stealOneTask();
        }
        if (__atomic_load_n(&delegation.wait.done, __ATOMIC_ACQUIRE)) {
            break;
        }
        /* 长期无人执行时按分钟级节奏写一条诊断（与waitListener的停滞诊断同一
           节流）：所有者可能正卡在很长的cpart调用里，或委托链成了环。 */
        now = nowMillis();
        if (now >= nextStallCheck) {
            if (claimStallReportSlot(now)) {
                reportDelegateStall(now - waitStart, ownerToken, what);
            }
            nextStallCheck = now + 1000;
        }
        if (VIOLA_THREADS_WAIT_POLL_MS > 0) {
            pthread_mutex_lock(&s_queueMutex);
            if (!__atomic_load_n(&delegation.wait.done, __ATOMIC_ACQUIRE)) {
                waitOnQueueCond();   /* 等待期间释放/重取s_queueMutex（见其说明） */
            }
            pthread_mutex_unlock(&s_queueMutex);
        } else {
            yieldCPU();
        }
    }
    /* 本层委托结束：归还嵌套深度（见VIOLA_THREADS_DELEGATION_DEPTH_MAX） */
    tlsDelegationDepth--;
    /* 恢复真实监听器的执行线程号（执行期间由适配函数指向所有者线程）：委托方
       随后按普通的同步调用继续（读listener->exception、按自己的线程号弹A栈）。 */
    if (listener != NULL) {
        listener->currentThreadId = savedThreadId;
    }
}

void viola$threads$delegateCall(viola$lang$uint64 ownerToken,
                                void (*func)(void *, void *, viola$threads$Listener *),
                                void *args, void *rets,
                                viola$threads$Listener *listener,
                                const char *what, const char *file,
                                viola$lang$uint32 line) {
    delegateCallCore(ownerToken, func, args, rets, listener, what, file, line, 0);
}

void viola$threads$delegateDestructor(viola$lang$uint64 ownerToken,
                                      void (*func)(void *, void *, viola$threads$Listener *),
                                      void *args,
                                      viola$threads$Listener *listener,
                                      const char *what, const char *file,
                                      viola$lang$uint32 line) {
    delegateCallCore(ownerToken, func, args, NULL, listener, what, file, line, 1);
}

/* ================= 等待循环的"停滞"诊断（见.ai_changes/0.1/223二.9的答复(c)） ================= */

/* 代做任务之后，仍然存在**真的无人领取**的形状：队列里的任务互相等待（任务A等
   任务B、任务B等任务A），或某个任务等待一个再也不会入队的任务——此时所有正在执行
   任务的线程都停在自己的等待里，谁也无法推进，程序静默死等（等待本身没有上限，
   见.ai_changes/0.1/203一.1(f)/(c)）。本诊断不做语义干预（不超时终止、不改线程数），
   只在"确认无任何线程能推进"时以周期性的warning把事实写到stderr，避免静默死等。

   **判据（无假阳性）**：任务队列为空，且**所有正在执行任务的线程**（主线程 +
   idle为0的工作线程）都停在waitListener的自旋里（s_waitingThreads >= 忙线程数）。
   队列非空时不报——等待方会把任务领走；有线程正在计算时不报——它可能只是在算一个
   长任务。反过来说，满足判据时每个在飞的顶层任务都在等别的任务、而队列里一个任务
   都没有，故确实不会有任何任务完成（直到有外部事件，如资源请求，但那些也由主线程
   在同一个等待循环里处理，不改变结论）。

   节奏：一次等待自旋持续超过VIOLA_THREADS_WAIT_STALL_MS（默认30秒）才可能报第一条，
   之后每VIOLA_THREADS_WAIT_STALL_REPEAT_MS（默认60秒）至多一条——这条节奏是**全局**
   的（见claimStallReportSlot）：停滞是全体等待方共同处于的状态，多个等待线程不会
   把同一个事实各写一遍。两个宏的定义在reportPendingExceptions之前（那里也要用），
   都允许在编译时覆盖（与VIOLA_THREADS_REMOVE_WAIT_MS同一风格）；s_waitingThreads
   的定义同样在那里。 */

/* 上一次停滞报告的全局时刻（毫秒，0=还没有报过）。停滞是所有等待方共同处于的
   状态（见noThreadCanProgress），若不设全局节流，N个等待线程会在各自的30秒点
   各报一条——同一个事实写N遍。这条原子量让"每VIOLA_THREADS_WAIT_STALL_REPEAT_MS
   至多一条"成为全局性质（见claimStallReportSlot）。 */
static viola$lang$uint64 s_lastStallReportMs = 0;

/* 尝试占用"本次停滞报告"的名额：距上次报告不足重复间隔时返回0（本次不报），
   否则把时刻写成now并返回1。比较交换保证只有一个线程能同时占到名额。 */
static int claimStallReportSlot(viola$lang$uint64 now) {
    viola$lang$uint64 last = __atomic_load_n(&s_lastStallReportMs, __ATOMIC_SEQ_CST);
    if (last != 0 && now - last < VIOLA_THREADS_WAIT_STALL_REPEAT_MS) {
        return 0;
    }
    return __atomic_compare_exchange_n(&s_lastStallReportMs, &last, now, 0,
                                       __ATOMIC_SEQ_CST, __ATOMIC_SEQ_CST);
}

/* 当前是否"没有任何线程能推进"（判据见上面的说明）。
   锁的顺序：先s_workerMutex、后s_queueMutex（与pauseWorker/removeWorkers一致）。 */
static int noThreadCanProgress(void) {
    viola$lang$uint32 busy = 1;   /* 主线程：执行入口函数（含它代做的任务） */
    pthread_mutex_lock(&s_workerMutex);
    for (viola$lang$uint32 i = 0; i < s_workerNum; i++) {
        if (!__atomic_load_n(&s_workers[i]->idle, __ATOMIC_RELAXED)) {
            busy++;   /* 正在执行任务的工作线程（被暂停但任务没做完的也算） */
        }
    }
    pthread_mutex_unlock(&s_workerMutex);
    pthread_mutex_lock(&s_queueMutex);
    viola$lang$uint32 queued = viola$threads$queue != NULL ? viola$threads$queue->size : 0;
    pthread_mutex_unlock(&s_queueMutex);
    if (queued > 0) {
        return 0;
    }
    return __atomic_load_n(&s_waitingThreads, __ATOMIC_SEQ_CST) >= busy;
}

/* 写一条"停滞"诊断。形态与运行库其它诊断一致（一行、`viola: `前缀，见
   workerCreateFailed与.ai_changes/0.1/206一）。 */
static void reportWaitStall(viola$lang$uint64 waitedMs) {
    viola$io$print$ensureBinaryStdio();
    fprintf(stderr,
            "viola: waited %llus for an async task that no thread can complete: "
            "the task queue is empty and every thread running a task is waiting for one "
            "(tasks waiting on each other, or on a task that will never be enqueued)\n",
            (unsigned long long)(waitedMs / 1000));
}

/* "当前线程是否为主线程"的快速判定（不含唤醒主线程的副作用，见下面导出的
   viola$threads$isMainThread）：运行库内部的热路径用它——尤其是convergeRequests
   （生成代码每次函数调用/返回都要经过，见pushStackA），那里的每次调用都去
   检查"主线程是否在阻塞"没有必要，还多一次共享缓存行访问。 */
static viola$lang$bool isMainThreadFast(void) {
    if (!s_hasMainThread) {
        ensureRuntime();
    }
    return s_hasMainThread && pthread_equal(pthread_self(), s_mainThread) != 0;
}

viola$lang$bool viola$threads$isMainThread(void) {
    viola$lang$bool isMain = isMainThreadFast();
    /* 本接口是"非主线程要请主线程做事"的必经点（见threads.h：非主线程需入队并
       等待主线程处理；三个资源请求的提交点都先调用它，见os.c/io/file.c/
       os/path.c的submitOrRun），故在这里顺带把可能正阻塞着的主线程叫醒：
       否则该请求要么等主线程的下一次超时（最多VIOLA_THREADS_WAIT_POLL_MS，
       Windows上约15毫秒），要么（若调用方先登记后调用）更晚。
       不是主线程时才有这一件事；常规情形只付一次原子读（见wakeParkedMainThread）。 */
    if (!isMain) {
        /* 置"有资源请求刚提交过"标记（见s_resourceRequestArmed）：主线程即使在
           纯计算、不经过任何等待循环，也会在顺手兑现点（convergeRequests）
           排空请求队列。置位在入队之前（调用方随后的enqueueRequest），窗口按
           时间计，两者之间的调度延迟由窗口覆盖（见s_resourceRequestArmed）。 */
        __atomic_store_n(&s_resourceRequestArmed, 1, __ATOMIC_RELEASE);
        wakeParkedMainThread();
    }
    return isMain;
}

viola$lang$uint32 viola$threads$currentThreadId(void) {
    WorkerSlot *my = NULL;
    /* 主线程按运行库约定就是线程号0（见ensureRuntime与stealOneTask的不变量4）。
       isMainThreadFast在运行时尚未初始化时会先ensureRuntime，故此处返回false
       意味着运行时已就绪；随后再ensureRuntime只是为了与本文件其它入口的写法
       一致（已初始化时是直接返回的原子读）。 */
    if (isMainThreadFast()) {
        return 0;
    }
    ensureRuntime();
    my = lookupOwnWorkerSlot();
    /* 未知线程（既不是主线程、也不在s_workers里，如刚创建尚未登记的线程）
       回退0：它们没有自己的A/B栈，与主线程同号是既有的安全回退口径。 */
    return my == NULL ? 0 : my->id;
}

viola$lang$uint64 viola$threads$currentThreadToken(void) {
    if (tlsThreadTokenKnown) {
        /* 热路径（每次wrapper/unsafe方法调用经过一次）：只读TLS，不取锁 */
        return tlsThreadToken;
    }
    if (isMainThreadFast()) {
        tlsThreadToken = 1;   /* 主线程的令牌是保留常量（见WorkerSlot的token） */
        tlsThreadTokenKnown = 1;
        return 1;
    }
    ensureRuntime();
    /* 工作线程的令牌已在workerMain入口写入TLS（见那里），走到这里的非主线程
       都是**未知线程**（C代码直接创建、不经过workerMain）——回退0且不缓存：
       0表示"没有身份"，每次重新判定（见tlsThreadTokenKnown的说明）。 */
    return 0;
}

/* waitListener的核心：等到done、取走未捕获的异常并注销登记，但**不释放**
   listener。两个公开入口见其后：waitListener释放、waitListenerKeep留给
   调用方释放（程序入口的报告路径要在销毁前用同一个listener做虚分派，
   见.ai_changes/0.1/261五·D261-1）。 */
static viola$lang$exception$Exception *waitListenerCore(viola$threads$Listener *listener) {
    viola$lang$uint64 waitStart = nowMillis();
    /* 下一次检查"是否无人能推进"的时刻（见noThreadCanProgress与reportWaitStall）：
       每1秒最多检查一次；本次等待满VIOLA_THREADS_WAIT_STALL_MS后才可能报第一条，
       之后由claimStallReportSlot做**全局**节流（每REPEAT毫秒至多一条，
       不随等待线程数重复）。 */
    viola$lang$uint64 nextStallCheck = waitStart + VIOLA_THREADS_WAIT_STALL_MS;
    __atomic_fetch_add(&s_waitingThreads, 1, __ATOMIC_SEQ_CST);
    while (!__atomic_load_n(&listener->done, __ATOMIC_ACQUIRE)) {
        /* 主线程在等待期间处理全局资源请求（如文件读写）。
           注意：本任务可能正被工作线程执行（listener->currentThreadId已被其
           改写为工作线程号），故必须按线程自身判断是否为主线程 */
        if (isMainThreadFast()) {
            drainResourceRequests();
            /* 顺带补足欠下的添加：工作线程上的addThread只登记期望计数
               （见addThread），主线程在这里正好有空把它兑现。 */
            convergeUp();
            /* 顺手兑现：等待异步任务期间正好把工作线程发出的**删除**请求
               （以及还没补足的添加）一并兑现——等待循环也是主线程的"顺手
               兑现点"，删除不等待（见convergeRequests与.ai_changes/0.1/209），
               故不会把这次等待拖长。 */
            convergeRequests();
        }
        /* 等待方代做任务（主线程与工作线程**同一套**领取逻辑，见stealOneTask）：
           工作线程在等自己发起的任务时，若队列里还有待执行的任务就自己领取执行
           一个——否则嵌套的async等待（执行任务的线程等一个排在它自己后面的任务）
           在默认线程数下无人可执行、整个程序挂死（见.ai_changes/0.1/204五）；
           主线程原先不代做，setThreadsNum(1)后"发起异步再取值"会永久自旋
           （见.ai_changes/0.1/223二.9的答复，探针p06_wait_no_worker）。
           代做了一个任务=本线程刚刚做过实事：接下来大概率还有活（嵌套等待链、
           连续的小任务），故把"保持清醒"的截止时刻往后推，别马上睡过去
           （见waitOnQueueCond对延迟的说明）。 */
        if (stealOneTask() && isMainThreadFast()) {
            __atomic_store_n(&s_mainStayAwakeUntil,
                             nowMillis() + VIOLA_THREADS_WAIT_KEEP_AWAKE_MS,
                             __ATOMIC_RELEASE);
        }
        /* 停滞诊断：确认"没有任何线程能推进"时周期性warning，不静默死等
           （见noThreadCanProgress与.ai_changes/0.1/223二.9的答复(c)）。 */
        viola$lang$uint64 now = nowMillis();
        if (now >= nextStallCheck) {
            if (noThreadCanProgress() && claimStallReportSlot(now)) {
                reportWaitStall(now - waitStart);
            }
            nextStallCheck = now + 1000;
        }
        /* 让出CPU：长时间无事时阻塞等待（见waitOnQueueCond与.ai_changes/0.1/241）。
           判定"要不要阻塞"的两条：
           - 本线程不是主线程：工作线程的等待一定是"等自己发起的那个任务"，
             它没有任何别人依赖的职责（资源请求由主线程处理、增删兑现也是），
             故可以直接阻塞——被等任务的完成会广播唤醒它（见workerMain/
             stealOneTask），队列里的新任务也会（见enqueue）；即便唤醒全丢，
             超时也会把它带回循环顶部；
           - 本线程是主线程：它还担着"处理全局资源请求"等职责，故只在
             **确实无事可做**（已过了保持清醒的截止时刻）时才阻塞；请它做事的
             一方会先把它叫醒并给它一段清醒期（见wakeParkedMainThread与
             viola$threads$isMainThread），故"连续的资源请求"仍以微秒级被处理，
             只有"空闲一段时间之后第一个请求"才吃满一次超时的延迟。
           VIOLA_THREADS_WAIT_POLL_MS为0时退回原先的纯自旋（yieldCPU）。 */
        if (VIOLA_THREADS_WAIT_POLL_MS > 0
            && (!isMainThreadFast()
                || now >= __atomic_load_n(&s_mainStayAwakeUntil, __ATOMIC_ACQUIRE))) {
            pthread_mutex_lock(&s_queueMutex);
            /* 双重检查（都在s_queueMutex下）：任务可能已经完成，或"保持清醒"
               的截止时刻刚被推后——唤醒方的"推后清醒期+清s_mainParked"整体在
               同一把锁内（见wakeParkedMainThread），故与这里的判定互斥：
               要么它先发生、这里读到新鲜值而继续自旋，要么这里的判定先发生、
               它随后的exchange必然读到1并广播。不存在"它推后了清醒期而我们
               没看到、照样睡过去"的交错。 */
            if (!__atomic_load_n(&listener->done, __ATOMIC_ACQUIRE)
                && nowMillis() >= __atomic_load_n(
                    &s_mainStayAwakeUntil, __ATOMIC_ACQUIRE)) {
                __atomic_store_n(&s_mainParked, 1, __ATOMIC_RELEASE);
                waitOnQueueCond();
                __atomic_store_n(&s_mainParked, 0, __ATOMIC_RELEASE);
            }
            pthread_mutex_unlock(&s_queueMutex);
        } else {
            yieldCPU();
        }
    }
    __atomic_fetch_sub(&s_waitingThreads, 1, __ATOMIC_SEQ_CST);
    /* 取出任务未捕获的异常后再注销登记：调用方据此把异步调用
       抛出的异常传播到自己的try/catch。监听器的释放由公开入口负责 */
    viola$lang$exception$Exception *exception = listener->exception;
    listener->exception = NULL;
    unregisterPendingListener(listener);
    return exception;
}

viola$lang$exception$Exception *viola$threads$waitListener(viola$threads$Listener *listener) {
    viola$lang$exception$Exception *exception = waitListenerCore(listener);
    free(listener);
    return exception;
}

/* 与waitListener相同，但**不释放**listener：调用方随后可以继续用它
   （程序入口在reportUncaught之前需要——报告路径要拿listener做异常析构的
   虚分派，waitListener返回时已把它free掉，再用就是堆-use-after-free，
   见.ai_changes/0.1/261五·D261-1）。用完后调用viola$threads$freeListener。 */
viola$lang$exception$Exception *viola$threads$waitListenerKeep(viola$threads$Listener *listener) {
    return waitListenerCore(listener);
}

void viola$threads$freeListener(viola$threads$Listener *listener) {
    free(listener);
}

/* 以下四个函数是"线程号 -> 线程对象"的读方（见s_registryLock）：先ensureRuntime
   （它自己会写注册表，故必须在取读锁之前调用），再经lookupThread在锁内解析，
   出锁后按本地指针读改写该线程自己的两个栈。

   注意：这里只保证"解析"是线程安全的，栈的内容本身没有自己的锁。依据是生成代码
   中这四个函数的线程号恒为**当前执行线程**的号：普通标记用
   listener->currentThreadId（该字段由workerMain在任务开始前改写为执行线程号），
   常量定义标记固定用0，而固定用0的标记只出现在各模块的__global__初始化函数里，
   由生成代码的main入口在主线程上、任何异步调用之前逐个调用（已核对生成的
   __main__.c）。因此不存在两个线程同时改同一个栈的情形。若将来编译器把标记改到
   别的线程号上（例如__global__改由工作线程调用），则需要给每个线程的栈再加一把锁。 */
void viola$threads$pushStackA(viola$lang$uint32 threadId, viola$threads$Mark *mark) {
    ensureRuntime();
    viola$threads$Thread *thread = lookupThread(threadId);
    if (thread == NULL) {
        return;
    }
    viola$threads$StackA *stack = thread->stackA;
    if (stack->size >= stack->capacity) {
        /* 扩容到2倍容量。三点必须如此写：
           - 先算出新容量，**成功之后**才写回capacity：曾经是先写回再realloc，
             一旦realloc失败，capacity已翻倍而数组仍是旧的，下一次压栈就会越界写；
           - realloc失败：报错后崩溃（见viola$outOfMemory）。原先这里是"丢弃本次
             标记"（回溯信息少一条，好过越界写），现按用户答复统一为崩溃（见开发
             疑问记录206）：分配失败意味着进程已无内存，静默丢弃一个标记会让回溯
             信息与实际执行路径不符（且本函数没有可回退的状态可退）；
           - 判新容量回绕：capacity到2^31后再翻倍就是0，realloc(0)返回的块按
             0项使用，同样会越界写；与分配失败同一处理（A栈深度到10亿层本就不可能，
             该分支只为不出现未定义行为）。 */
        if (stack->capacity > (viola$lang$uint32)0x7FFFFFFFu) {
            viola$outOfMemory("viola$threads$pushStackA", "thread A-stack array",
                              (viola$lang$uint64)stack->capacity * 2 * sizeof(viola$threads$Mark *));
        }
        viola$lang$uint32 newCapacity = stack->capacity * 2;
        /* 走viola$realloc：成功时旧块已被释放、返回值是唯一有效的指针；
           失败即报错崩溃（不返回NULL，见.ai_changes/0.1/207五.2）。 */
        stack->stack = (viola$threads$Mark **)viola$realloc(
            stack->stack, sizeof(viola$threads$Mark *) * newCapacity);
        stack->capacity = newCapacity;
    }
    stack->stack[stack->size++] = mark;
    /* 顺手兑现待处理的增删请求：本函数是生成代码**每次函数调用**都要经过的
       路径（见.ai_changes/0.1/209），主线程只要在执行编译产物，工作线程发出的请求
       就会被兑现——不需要它"恰好再进入一次调度"。非主线程与"无待兑现请求"
       （常规情形）在这里只是一次无锁读（见convergeRequests）。 */
    convergeRequests();
}

/* A栈标记数组的容量下限：与createStackA的初始容量一致（低于它的收缩没有意义，
   初始态就是它）。 */
#define VIOLA_THREADS_STACK_A_MIN_CAPACITY 64

void viola$threads$popStackA(viola$lang$uint32 threadId) {
    ensureRuntime();
    viola$threads$Thread *thread = lookupThread(threadId);
    if (thread == NULL) {
        return;
    }
    viola$threads$StackA *stack = thread->stackA;
    if (stack->size > 0) {
        stack->size--;
    }
    /* 深度降到容量的1/4以下时收缩标记数组（见.ai_changes/0.1/203一.11：原先只减
       size、容量保持在峰值，深度抖动大的程序会一直持有峰值容量）。
       收缩到2倍当前深度（不低于初始容量）：既留出"涨回去也不用立刻重分配"的
       余量，又不会在深度回升时反复扩容（每次收缩后至少要再涨一倍深度才会
       触及容量，见pushStackA的倍增）。
       指针安全：指向标记数组的指针只有stack->stack这一个字段，pushStackA/
       popStackA每次调用都按stack->stack现取（见这两个函数），收缩即更新该字段；
       编译器生成的代码只保存A栈的**深度数值**（viola$threads$stackASize的返回值，
       见backend/definition.py的TAIL_DEPTH_VAR与尾递归循环的清理），不保存数组
       指针，故重分配不会让任何引用失效；cpart代码（如测试探针）读的是
       ...->stackA->size/capacity，也每次都从线程对象重新取。
       线程安全：标记栈按约定只由"线程号为其自身"的那个线程读写（见文件末四个
       栈函数的说明），收缩发生在该线程自己的弹栈路径上，与它的压栈同源；
       别处（如stackASize）只会读size，不触碰数组。 */
    if (stack->capacity > VIOLA_THREADS_STACK_A_MIN_CAPACITY &&
        stack->size < stack->capacity / 4) {
        viola$lang$uint32 newCapacity = stack->size * 2;
        if (newCapacity < VIOLA_THREADS_STACK_A_MIN_CAPACITY) {
            newCapacity = VIOLA_THREADS_STACK_A_MIN_CAPACITY;
        }
        /* 失败即报错后崩溃（走viola$realloc，不返回NULL，见.ai_changes/0.1/207五.2）。
           原先这里是"维持原容量"（收缩是优化、不是必需），现按用户答复统一为
           崩溃（见.ai_changes/0.1/206）：分配失败意味着进程已无内存，此后连标记都
           压不进去，继续执行只是把失败推到下一次分配；且此处没有"降级运行"的
           含义——收缩本身是可选的，但"分配失败"这件事不可忽略。 */
        stack->stack = (viola$threads$Mark **)viola$realloc(
            stack->stack, sizeof(viola$threads$Mark *) * newCapacity);
        stack->capacity = newCapacity;
    }
    /* 顺手兑现待处理的增删请求（见pushStackA的说明与.ai_changes/0.1/209）：
       生成代码每次函数返回也经过本函数。 */
    convergeRequests();
}

/* 获取某线程的A栈（回溯标记栈）当前深度。尾递归函数在循环入口记下该深度，
   由循环回跳清理弹回该深度：循环回跳越过了若干语句的弹栈，若不补齐，每轮
   迭代都会在该栈上多留下若干标记，长循环持续增长（见.ai_changes/0.1/203）。
   线程号不存在（已退役或运行时尚未初始化）时返回0。 */
viola$lang$uint32 viola$threads$stackASize(viola$lang$uint32 threadId) {
    ensureRuntime();
    viola$threads$Thread *thread = lookupThread(threadId);
    if (thread == NULL) {
        return 0;
    }
    /* 顺手兑现待处理的增删请求：尾递归优化生成的循环在回跳时调用本函数取深度
       （见.ai_changes/0.1/203），故"主线程只在做纯计算的循环里"也能兑现请求
       （见convergeRequests与.ai_changes/0.1/209）。 */
    convergeRequests();
    return thread->stackA->size;
}

void viola$threads$pushStackB(viola$lang$uint32 threadId) {
    ensureRuntime();
    viola$threads$Thread *thread = lookupThread(threadId);
    if (thread == NULL) {
        return;
    }
    viola$threads$StackB *stack = thread->stackB;
    if (stack->size >= stack->capacity) {
        /* 与pushStackA同一处理：新容量算好、realloc成功后才写回capacity，
           失败（或新容量回绕）则报错后崩溃——绝不在capacity已翻倍而数组仍是
           旧块的情况下继续往下写（越界写）。原先这里是"丢弃本次压栈"（B栈存放的
           是线程切换用的ThreadInfo，丢弃一条只影响回溯信息，且没有任何读方按
           位置读它，见threads.h的说明），现按用户答复统一为崩溃（见
           viola$outOfMemory与.ai_changes/0.1/206）：分配失败意味着进程已无内存，
           静默丢弃一条会让B栈记录的线程切换现场与实际执行路径不符。 */
        if (stack->capacity > (viola$lang$uint32)0x7FFFFFFFu) {
            viola$outOfMemory("viola$threads$pushStackB", "thread B-stack array",
                              (viola$lang$uint64)stack->capacity * 2 * sizeof(viola$threads$ThreadInfo));
        }
        viola$lang$uint32 newCapacity = stack->capacity * 2;
        /* 走viola$realloc：成功时旧块已被释放、返回值是唯一有效的指针；
           失败即报错崩溃（不返回NULL，见.ai_changes/0.1/207五.2）。 */
        stack->stack = (viola$threads$ThreadInfo *)viola$realloc(
            stack->stack, sizeof(viola$threads$ThreadInfo) * newCapacity);
        stack->capacity = newCapacity;
    }
    viola$threads$ThreadInfo info;
    info.targetStackASize = 0;
    info.targetThreadId = 0;
    info.stackASize = thread->stackA->size;
    stack->stack[stack->size++] = info;
    /* 顺手兑现待处理的增删请求（见pushStackA的说明与.ai_changes/0.1/209）：
       发起异步调用时也要经过本函数。 */
    convergeRequests();
}

void viola$threads$popStackB(viola$lang$uint32 threadId) {
    ensureRuntime();
    viola$threads$Thread *thread = lookupThread(threadId);
    if (thread == NULL) {
        return;
    }
    viola$threads$StackB *stack = thread->stackB;
    if (stack->size > 0) {
        stack->size--;
    }
    /* 顺手兑现待处理的增删请求（见pushStackA的说明与.ai_changes/0.1/209）：
       异步调用返回时也要经过本函数。 */
    convergeRequests();
}

/* 该函数提供Viola接口。请求可能来自任意线程（viola.threads.addThread的$async
   包装是普通任务）：任何线程都能"立即"把期望计数加上去（原子操作），
   但实际创建线程只由主线程执行（见convergeThreadCount）——工作线程上的添加
   由主线程在**顺手兑现点**兑现（见convergeRequests：五个线程接口（含纯查询）、
   五个栈操作助手、等待循环；修的是"只在主线程再进入一次调度时才兑现"，
   见.ai_changes/0.1/209）。
   边界：期望计数在UINT32_MAX处饱和（见addExpectedThreadsNum）；创建失败时
   本次收敛停止且期望数不回退，实际线程数以getThreadsNum为准。 */
void viola$threads$addThread(viola$lang$uint32 num, viola$threads$Listener *listener) {
    ensureRuntime();
    (void)listener;
    if (num > 0) {
        addExpectedThreadsNum(num);
        markThreadRequestPending();
    }
    fulfillRequestNow();
}

/* 该函数提供Viola接口。删除同addThread：期望计数立即减下去（不低于1——
   主线程不可删除），实际的删除由主线程执行（见removeWorkers）——主线程上的
   请求在调用处即兑现（删除允许等待到上限），工作线程上的请求由主线程在顺手
   兑现点兑现（见convergeRequests），因此删除既不即时也不有序，
   实际线程数以getThreadsNum为准。
   边界：num大于当前期望数时，期望数停在下限1，不会回绕（见subExpectedThreadsNum）；
   收敛动作仍执行，即"实际线程数收敛到只剩主线程"。 */
void viola$threads$delThread(viola$lang$uint32 num, viola$threads$Listener *listener) {
    ensureRuntime();
    (void)listener;
    if (num > 0) {
        subExpectedThreadsNum(num, 1);
        markThreadRequestPending();
    }
    fulfillRequestNow();
}

/* 该函数提供Viola接口。返回**实际**线程数（注册表读写锁内的快照）：
   它是权威值，但可能暂时高于期望数（删除不即时，见文件头说明）。
   请求生效后的数量见getExpectedThreadsNum。
   **查询也顺手兑现**（见convergeRequests）：主线程调用本函数时，之前工作线程
   发出的增删请求会在这里被兑现，故"只用os.sleep加轮询观察"的主线程同样能看到
   收敛（见.ai_changes/0.1/209）。删除不等待（见convergeRequests），本函数不会因为
   兑现请求而被拖住（兑现不了的留待下一轮重试）。 */
void viola$threads$getThreadsNum(viola$lang$uint32 *result, viola$threads$Listener *listener) {
    ensureRuntime();
    (void)listener;
    convergeRequests();
    *result = currentThreadsNum();
}

/* 该函数提供Viola接口。返回增删请求生效后的**期望**线程数（含主线程）：
   任何线程调用addThread/delThread/setThreadsNum都会立即改动它，
   实际线程数（getThreadsNum）随后向它收敛。
   与getThreadsNum一样，本查询也顺手兑现待处理的请求（见convergeRequests）。 */
void viola$threads$getExpectedThreadsNum(viola$lang$uint32 *result,
                                         viola$threads$Listener *listener) {
    ensureRuntime();
    (void)listener;
    convergeRequests();
    *result = expectedThreadsNum();
}

/* 该函数提供Viola接口。即"设置期望线程数=num"（num为0时按1处理：主线程不可
   删除），随后把实际线程数向它收敛：缺少的直接创建，多余的按removeWorkers
   删除（有界等待）。并发调用时以最后完成的那次为准——别的线程的增删请求会
   立即改变期望计数，本次设置的目标因而可能被立即偏离，这是接口本身允许的
   （要"精确达到"请在系统静止时调用）。 */
void viola$threads$setThreadsNum(viola$lang$uint32 num, viola$threads$Listener *listener) {
    ensureRuntime();
    (void)listener;
    if (num == 0) {
        num = 1;
    }
    setExpectedThreadsNum(num);
    markThreadRequestPending();
    fulfillRequestNow();
}
