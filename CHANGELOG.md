# 变更摘要（Changelog）

本文件只记录**版本级**的变更摘要；逐轮的修复、裁定与测试记录见
`.ai_changes/`（按版本分目录：`0.1/`内`1-196.txt`是逐条列示的早期疑问清单，
`197.txt`–`280.txt`是0.1各轮记录，`0.2/281.txt`起是0.2各轮记录，最新为
`0.2/284.txt`），语言语义的完整说明见 [manual_zh.md](manual_zh.md)。

## [latest] —— 0.2.0（开发中）

编译器版本号由 0.1.0 升为 0.2.0（`violac/.version`）：0.1 的全部计划内容经
第 280 轮逐项审计确认已实现（见`.ai_changes/0.1/280.txt`）。

已落地的 0.2 内容：

- **字典/集合花括号字面量**（第 275/278 轮）：`{"a": 1, "b": 2}`、`{1, 2}`、
  `{}`（空 dict/set），基于`viola.util.hashmap`的泛型`dict::<K, V>`/
  `set::<E>`；第 278 轮起经泛型特化自动派发哈希（`autoDict::<K, V>()`/
  `autoSet::<E>()`自动哈希构造，string/int32/int64/uint32/uint64/bool 六类
  键无需手动传入哈希函数；自定义键类型仍可显式传入`(K) -> (uint64)`哈希器，
  也可用短 lambda）。
- **短 lambda 表达式**（第 277 轮）：`(T x, ...) -> (expr, ...)`，操作数
  位置的匿名函数；展开为匿名 sq 闭包，返回类型 auto 推断。
- **泛型特化**（第 278 轮）：泛型函数/方法体内对重载名的调用按类型实参
  特化——模板上推迟、每个实例按具体实参类型绑定重载（`hashOf(key)`这类
  按键类型重载的派发因此可行）。
- **模块级 `protected`/`private` 对类与函数生效**（第 278 轮）：跨模块访问
  （含重载解析选中的路径）报编译错误；默认 `public`。
- **空元组类型改名**（第 279 轮，**源码不兼容**）：空元组类型`()`的类型名
  由`void`改为**`unit`**（`()`是该类型唯一的实例）；`void`成为普通标识符。
  迁移：把类型位置的`void`改写为`unit`或`()`；`void`此前无其他类型含义。
- **装饰器**（第 281/283 轮，见`.ai_changes/0.2/281.txt`二节与`283.txt`）：
  `@名字`/`@名字(实参...)`应用于模块级`fn`/`sq`，可叠加（`@a @b f`即`a(b(f))`，
  首实参隐式为原函数值）；装饰器名可写泛型特化形式`@dec::<T>`（283轮）；被装饰
  函数体先按自身关键字（fn按需裁剪/sq全保留）编译、再被装饰；体内递归引用解析
  到装饰后的名字（经函数值结构体分派）。语法说明见
  [manual_zh.md](manual_zh.md)"函数"一章的"装饰器"一节。
- **完整闭包字面量在任意操作数位置可用**（第 283 轮，282.txt三.4(a)的答复）：
  `sq/fn(...) -> (...) {...}`可作为赋值右值、调用实参、显式类型声明的初值、
  对象更新项的值等（此前仅`auto 名 = ...;`声明形态）；机制见`283.txt`一.1。
- **导入可见性**（第 283 轮）：`public import module;`与`import module;`同义、
  `from module public import symbol;`与`from module import symbol;`同义；
  `protected import module;`/`from module protected import symbol;`声明"该导入
  对本模块之外不可见"（记号随命令流持久化并登记进符号表；当前无可观察的
  再导出语义，为类外重载符号/类外接口实现的传递可见性控制预置）。
- **类外重载符号（扩展方法）**（第 284 轮，283.txt四.5的落地）：在类定义之外
  为类补充方法——`sq 类名.方法(...) -> (...) {...}`与`fn 类名.方法(...) ->
  (...) {...}`（类按本模块可引用的形式书写：本模块类裸名、导入类写限定名）。
  语义为**静态绑定的扩展方法**（C#/Kotlin口径）：不进虚表、不可被子类重写，
  调用按"接收者前置+直调"分派。同名且同签名来自不同定义模块（扩展对扩展、
  扩展对类自身方法）在导入时报编译错误；同名不同签名是合法重载。构造/析构
  （`__new__`/`__del__`）、泛型形参表、`= cpart sq`原生绑定与无体`;`声明均
  不可用于类外定义。选择性导入：`from 模块 import 类.方法;`导入单个扩展、
  `from 模块 import 类.*;`导入该类的全部类外符号（不含类的自身方法）——
  `import 模块;`的整表加载照旧包含扩展条目。
- **全局资源请求队列改无锁**（第 281 轮）：`viola.lang.global_resource_manager`
  的请求队列由"环形数组+互斥锁"改为**无锁 MPSC 链表**（多生产者 wait-free
  入队、主线程单消费者出队；`viola.lang.function`与线程模块的接口不受影响）。
  线程模块的公共异步任务队列与收件箱仍由`s_queueMutex`保护——按第 266 轮
  评估与 282.txt三.1的裁定(b)（替换唤醒协议+支持增长）另行推进。
- 测试基建：模板族`generic_dispatch`（泛型特化/自动哈希/字面量）、
  Windows 分片跑板脚本（`build_tools/test_tools`）等。

## 0.1.0（2026-12-08）

0.1 计划的全部内容（见`versions_dev_plan_zh.md`的 0.1 节）：

- **关键字**：`export`、`final`、`impl`/`interface`（接口多继承）、
  `public`/`protected`/`private`（类成员与模块级两套语义）、`return`、
  `static`、`unsafe`（成员/类两级）、`wrapper`（析构口径：用户`__del__`体
  先跑、编译器尾随释放并回收，`del(super)`移除）、丢弃变量`_`。
- **编译器内置**：`unsafe Pointer::<T>`、`unit`类型、默认访问修饰符
  `public`、函数值`Function`结构体（asyncPtr/syncPtr/捕获环境/argNames）、
  元组为 object 子类、闭包按参数名传参。
- **标准库**：`viola.io`（标准输入输出与文件读写，经全局资源管理器串行
  执行）、`viola.lang`（string 的方法族、exception 族、function、slice、
  object）、`viola.lang.global_resource_manager`（基于请求的全局资源
  管理器）、`viola.threads`（线程调度：async 任务队列、监听器、traceback
  双栈）、`viola.math`（math.h 绑定与常量/双曲/误差/伽马/组合等）、
  `viola.os`/`viola.os.path`/`viola.stat`（Windows/POSIX 条件编译的系统
  接口）、`viola.util.control_flow`/`functools`/`array`。
- **漏洞修复**：函数类型与元组类型的 C 表示、尾递归的实参求值语义、
  原子引用计数、移除 Python `re` 与第三方库依赖（为自举做准备）。
