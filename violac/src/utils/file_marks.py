# -*- coding: utf-8 -*-
TOKEN_POSTFIX: str = ".vlatoken"
SYMBOL_TABLE_POSTFIX: str = ".vlasymtab"
PARSING_LOCK_POSTFIX: str = ".parsing.lock"
SYMBOL_TYPE_POSTFIX: str = ".vlasymt"
COMMAND_POSTFIX: str = ".vlacmd"
GLOBAL_COMMAND_POSTFIX: str = ".vlacmd0"
EXPR_TOKENS_POSTFIX: str = ".vlaexpr"
IMPORTS_POSTFIX: str = ".vlaimports"
CACHE_DIR: str = "__viola_cache__"
MAKE_CONFIG_POSTFIX: str = ".vlamk.toml"
# 模块注册记录（与.vlasymtab同目录的旁文件）：记录模块在编译时登记到全局注册表的
# 复合类型、泛型实例化请求与惰性元组方法，使模块被跳过（目标头文件已是最新）时
# 仍能把它的登记重新登记一遍，见.ai_changes/0.1/200二.7
MODULE_RECORD_POSTFIX: str = ".vlareg"
LOG_DIR: str = "__log__"
# 缓存格式版本：写在工作区缓存目录下的CACHE_VERSION_FILENAME中。编译器启动时
# 若发现该文件缺失或版本不符，则清空工作区缓存——缓存只在"源文件比缓存新"时
# 才重建，旧版本编译器写下的缓存（其中的记号/符号表可能与新版本的语义不符）
# 否则会被当作最新而一直复用（见.ai_changes/0.1/196二.5(c)）。
# 修改缓存文件的格式或解析语义时请递增该版本。
# 版本2：模块注册记录（.vlareg）的内容改为只记本模块编译时登记的项——写出产物
# 时为取名重建的类型对象不计入（见.ai_changes/0.1/200二.7）。版本1写下的记录里混有
# 别的模块的类型，按新语义读会被判为"无法恢复"而白编译一次，故连同缓存一并清空。
# 版本3：函数类型的C名增加结束标记`$$_E`（见FunctionTypeName._make_c_name）——
# 此前"以函数类型为元素的数组"与"返回数组的函数类型"会拼出同一个C名。函数类型的
# C名出现在生成的声明/定义与缓存中的符号表里，旧缓存与之不符，故一并清空。
# 版本4：缓存的文本产物（.vlacmd/.vlasymtab/.vlasymt/.vlaimports等）的读写编码由
# locale默认（简体中文Windows下为GBK）改为显式的UTF-8（COMPILER_PARAMS["encoding"]，
# 见.ai_changes/0.1/204五）。旧缓存里的CJK字节按UTF-8读会变成乱码，故一并清空。
# 版本5：每个编译单元隐式导入viola.lang.exception（见.ai_changes/0.1/205一.3(b)）——
# 其符号条目/.vlaimports记录/命令流都进了各模块的解析结果。旧缓存里没有这份导入，
# 含(as T)转换的模块会在后端报"Type viola.lang.exception.RuntimeException not found"，
# 且被跳过的模块不会重新登记该导入，故一并清空。
# 版本6：两处前端改动（见.ai_changes/0.1/206）。一、隐式导入增加viola.lang.function
# （同版本5的理由，其符号条目/.vlaimports记录/命令流进入各模块的解析结果）；
# 二、词法层把不成泛型起点的`::`输出为SCOPE记号、解析层把方括号内的SCOPE拆成两个
# COLON（省略上界的切片，如s[a::c]）——记号流缓存与命令流缓存里旧的形式都是词法错，
# 不会与新语义混淆，但同版本5，被跳过（缓存命中）的模块不会重新登记上述导入，
# 故一并清空。
# 版本7：三处前端改动（见.ai_changes/0.1/207五.6）——一、对象更新块（`obj => { ... }`）
# 的条目分隔符由"只认逗号"改为"逗号与分号都认"，且空块/尾随分隔符/连续分隔符合法；
# 二、块注释`*/`之后同一行的记号不再被吞掉（原先`int x = 1; /* c */ int y = 2;`里
# 的第二条声明被整条丢弃）；三、记号耗尽时的报错位置改为收集起点（原先指向文件末尾）。
# 前两项会改变**记号流缓存**里同一份源码的记号序列，被跳过的模块若沿用旧记号会得到
# 旧的（错误的）解析结果，故一并清空。
# 版本8：表达式解析器的两处"静默丢记号"改为报错（见.ai_changes/0.1/208）——
# 一、操作数里残留的SCOPE记号（方括号之外误写的`::`）：原先只拦被跳过的标识符，
# `5::-1`这类写法会把`::`静默丢掉、把后面的负号当成减法（得4）；
# 二、本层没有运算符时同样检查操作数是否解析到结束位置：原先
# `f("abc"中"")`里的`中""`整段被静默丢弃（207.txt五、记录未修第7条）。
# 生效的**只有"拒绝"这一侧**（合法表达式的命令流不变），但被缓存跳过的模块
# 不会重新解析，故一并清空以保持一致。
# 版本9：前端改动改变"接受/拒绝"与记号流（见.ai_changes/0.1/209）——一、操作数尾部
# 残留记号的检查由"只认标识符与SCOPE"改为按形态判（`f(5 5)`、`f(true false)`、
# `f(5[0])`、`f("abc"中"")`等原先静默丢弃尾段，现在报错）；二、cpart块按花括号
# 深度配对（原先遇第一个`}`即结束，嵌套花括号被当Viola源码解析）；三、裸元组声明
# `(int, int) t;`改为声明语句（原先落到表达式解析报`Unexpected token: t`）；
# 四、C风格笔误（`for (int i = ...)`、`(is T)v`、`return expr;`、`const int C = ...`、
# `#include`等）与"非this接收者的成员赋值"给出指向性诊断；五、CLASS/METHOD/FUNCTION
# 记录头写入源码位置（`__del__`误用的报错位置由此指向前一个成员）。同版本5~8的理由：
# 被缓存跳过的模块不会重新解析，故一并清空。
# 版本10：三处改动改变**接受/拒绝**或**生成的代码**（见.ai_changes/0.1/210）——
# 一、形参名与返回值槽位同名、或形参表内重名，原先生成出C编译器直接拒绝的代码
# （`redefinition of parameter`），现改为编译期按"重复声明同一变量"报错（后端）；
# 二、泛型实例化之后的函数体重新做尾递归检测（泛型sq/fn/闭包现在会转成循环），
# 且尾递归循环回跳的形参赋值顺序改为"先让实参临时量自持一份、再释放旧槽位"
# （原顺序在自传递实参上是释放后使用，实测堆损坏）；三、被用户`cpart`文本提到过的
# 局部变量不再参与常量折叠。生成代码变化的模块若被跳过（产物比源文件新）会沿用
# 旧产物，故一并清空。
# 版本11：多处在**接受/拒绝**、**生成代码**与**缓存判据**上变化（见.ai_changes/0.1/211）——
# 一、`void;`改为用户级报错（原先被静默接受为无操作语句）；二、cpart里"撞C关键字的
# 局部变量"命名统一为`名$c`（嵌套块的唯一名也带`$c`、映射表左侧同规则），因此旧产物里
# 手写内部唯一名的写法失效；三、`viola.os.path`的失败改为抛可捕获异常、`lstat`同口径；
# 四、元组返回值出现在值位置时不再生成未声明的`$$_N`、尾递归回跳释放内联元组字面量
# 实参；五、方法自递归的尾递归优化（非泛型类且本编译单元内无重写时）；六、try/catch/
# finally/分支体内cpart提到的变量不再被常量折叠。另有缓存判据变化：跳过判定纳入
# "编译器指纹"（utils/compiler_fingerprint.py），旧格式记录一律视为不匹配。故清空。
# 版本12：多处在**接受/拒绝**、**生成代码**上变化（见.ai_changes/0.1/212）——
# 一、方法自递归TCO的判据补上"跨模块"维度（全局类登记表，落点在symbol.py；模块注册
# 记录新增K|/O|行），并放宽"本实现自身是重写者"一条；二、静态方法（sq/fn）自递归
# 也做TCO（原先栈溢出）；三、非原生被调方的实参位置"转交所有权"的临时量（内联元组/
# 数组字面量）改由调用方释放（原先每次调用泄漏一份，实测48~96字节/次）；四、闭包
# 捕获量只被`cpart`提到时也物化（原先C编译报未声明标识符）；五、`finally`体接入
# 常量折叠；六、cpart名字映射的注释文案改为"按书写名引用（撞关键字写`名$c`）"。
# 另有运行库行为变化：`viola.io.write/writeBytes/fclose`失败抛可捕获异常、`io.open`
# 拒绝内嵌NUL路径；`viola.os`族入口级NUL检查与失败上报、`os.path.exists/isdir/isfile/
# islink`改回CPython口径（吞一切失败给false）、`chdir`失败改为抛出。生成代码或
# 接受/拒绝变化的模块若被跳过（产物比源文件新）会沿用旧产物，故一并清空。
# 版本13：多处在**接受/拒绝**、**生成代码**上变化（见.ai_changes/0.1/213）——
# 一、`cname "..."`关键字移除，原生函数绑定改写作`= cpart sq <C名>;`（旧写法的
# 源文件现在报语法错误）；二、函数值调用（经Function结构体）的实参按形参类型构造，
# 元组/数组字面量实参原先保留自身推断出的成员/元素类型而由被调方按形参类型读取
# （`ft((5, 6))`得到垃圾值）；三、函数值调用的实参位置"转交所有权"的临时量改由
# 调用方释放（原先每次调用泄漏约48/56字节）；四、新增"使用未赋值的变量"编译期
# 检查（此前`Processor obj; obj.method();`运行期按NULL解引用崩溃、`int32 x;
# print(x.toString());`打印0）；五、方法自递归TCO的跨模块判据改按虚方法身份
# （裸名＋形参类型名元组）匹配，模块注册记录的O|行随之多记形参类型；六、表达式
# 嵌套上限2000→1000。生成代码或接受/拒绝变化的模块若被跳过（产物比源文件新）
# 会沿用旧产物，故一并清空。
# 版本14：接受/拒绝、生成代码与运行库行为都有变化（见.ai_changes/0.1/214）——
# 一、方法调用点新增"接收者非空"的运行期检查（空接收者改前按NULL解引用崩溃、
# 现在是可捕获的异常；同步与异步两条调用路径都生成检查）；二、语句块嵌套上限
# 500→250（超过200层的源文件现在由编译器按层拒收，而不是拿到C编译器的报错）；
# 三、重复声明/重复异步赋值的报错位置与文本统一（指向本次声明处并在消息里附
# 先前位置）；四、fn函数体内"返回值未被使用的调用被丢弃"的警告文本改写；
# 五、运行库侧：`viola.io.read/readBytes`失败时把已读到的部分数据交给调用方、
# 新增`readWithCount`、析构异常与先抛异常的报告次序；`viola.os`剩余静默点
# （dup2/lseek/read/pathconf/fpathconf/readlink/ttyname/tcgetpgrp/openpty/pipe/
# chown/chroot/fchmod/fchown/fdatasync/lchmod等）统一为"失败即抛"、Windows上
# 的fchdir由no-op改为抛"平台不支持"。生成代码、接受/拒绝或运行库行为变化的
# 模块若被跳过（产物比源文件新）会沿用旧产物，故一并清空。
# 版本15：接受/拒绝、生成代码与运行库行为都有变化（见.ai_changes/0.1/215）——
# 一、"空接收者"运行期检查抛出的异常由Exception基类改为
# viola.lang.exception.RuntimeException（与转换失败同族；生成的调用点多传一个
# "构造函数地址"实参）；二、类型语法（嵌套元组/数组/函数类型/泛型实参）自本轮
# 起按层计数、超过1000层由编译器带源位置拒收（原先只能由入口兜底拦下）；三、
# 动态转换的源/目标类型运行时不可判别时（如`(as Exception)stringVar`）改为
# **编译期拒绝**（此前源侧生成能在运行期崩溃的代码、目标侧生成非法C）；四、
# 运行库的上报优先级统一为"后抛优先 + 上下文链"（新增
# viola$lang$exception$raise，io/os/os.path/string/math的全部上报点改走它）；
# 五、Windows上lchmod/readlink/fchmod由静默no-op改为真实现（失败按真实errno
# 上报）。生成代码、接受/拒绝或运行库行为变化的模块若被跳过（产物比源文件新）
# 会沿用旧产物，故一并清空。
# 216轮：一、所有对象类型（string/slice/object/数组/元组/函数值/运行库手写对象）
# 在偏移16处加$$vtable，动态转换的适用范围因此扩大（string等不再是编译期拒绝）；
# 二、wrapper/unsafe类的析构改由编译器自动生成（del(super)移除、未写__del__时
# 编译器补出）；三、调用点与析构的异常合并改为"后抛优先 + 上下文链"、析构体在
# 展开路径上完整执行；四、平台口径更正（新增os.truncate/os.path.isjunction、
# Windows的islink/realpath/stat/lstat与POSIX的realpath）；五、表达式位置函数类型
# 的前端命令名笔误修正（SET_RETURN_TYPE→SET_RETURN_TYPES，token流变化）与若干
# 崩溃/误拒缺陷修复。生成代码、接受/拒绝或运行库行为变化的模块若被跳过会沿用
# 旧产物，故一并清空。
# 217轮：一、表达式位置的函数类型接通后端（_parse_type的`->`分支末尾补上
# FUNCTION_TYPE_REF到FINISH的接受清单），多返回值的函数类型（如`(int,int)->(int,int)`）
# 因类型名里带空格被命令流切断而无法作为形参/返回值类型书写的缺陷随之修复（接受面变化）；
# 二、闭包声明语句（`auto f = sq(...) {...};`）现在消费自己的结尾`;`（缺`;`从"静默接受
# 下一语句"变为报错），且不再产生一条空的OpStmt。生成代码与接受/拒绝变化的模块若被
# 跳过会沿用旧产物，故一并清空。
# 218轮：一、wrapper/unsafe类的析构按C++口径改为"入口转发+`$__del__super`链逐级执行
# 各基类的体"——每个类多出一个C函数、释放点的虚分派前缀移到入口开头、基类的体在
# "以子类类型释放"时也会执行（生成代码变化，旧产物的模块若被跳过会沿用旧析构）；
# 二、泛型占位符作为被调方、函数类型的数组（接受面与生成代码变化）；
# 三、string新增比较运算符`__lt__`/`__gt__`/`__le__`/`__ge__`（编译器内置方法表登记
# 变化：原先`"a" < "b"`是编译错误、现在是运行期调用，字符串与对象之间的比较结果也会
# 变化）；四、诊断文本改为源码写法（`Name <名> is not defined`等）。
# 219轮：一、一元组：字面量`(val,)`与类型`(T,)`（与`(T)`同义）开始被接受，且
# `(T) 名字 = 值;`这类语句由"C风格转换"提示改为按声明解析（接受/拒绝与生成代码
# 变化）；二、继承原生绑定类（`extends file/string/slice/...`）改为编译期拒绝
# （原先放行、在C阶段以裸错误失败）；三、模块级"先用后声明"改为编译期报错
# `Module-level variable <名> is used before its declaration.`（原先静默给零值）；
# 四、跨模块泛型实例的`$$vtable`初始化前移到模块初始化函数开头（模块级构造泛型
# 实例并调用其方法原先按空虚表分派而崩溃）、泛型类静态属性的引用名改取属性自身
# 的C名（`G::<int>.s`原先生成未声明的`G__0$s`）；五、原生类方法的`$async`声明
# 在使用方模块里补出（`async`调用string的方法不再需要`import viola.lang;`）；
# 六、运行库侧：`viola.math`的整数族（factorial/perm/comb/gcd/lcm）溢出改为抛
# 可捕获异常（原先按位宽静默回绕）、`string`等原生类的方法补上`$async`实现。
# 生成代码、接受/拒绝或运行库行为变化的模块若被跳过（产物比源文件新）会沿用
# 旧产物，故一并清空。
# 219轮（续）：七、**元组类型的C名改为"每个分量带长度前缀"**（
# `viola$collections$Tuple$3$int$...`），使`(T,)[]`与`(T[])`（以及`Tuple<X>[]`与
# `Tuple<X[]>`）不再拼出同一个C名——旧规则下同时出现就`typedef redefinition`，
# 且`(string,)[]`单独也编不过（`string[]`是运行库内建注册的数组类型）。旧产物
# 与缓存里的元组名全是旧拼法，故一并清空。
# 八、**内置类原生方法的`$async`声明随每个模块头输出**（原先只出现在`viola.lang`
# 的模块头里，`async`调用`string`的方法必须先`import viola.lang;`）；被跳过的
# 模块若沿用旧头文件，异步调用点会引用未声明的符号，故一并清空。
# 220轮：一、返回值槽位被二次写入时归还旧值（F3：保存旧值→写入→按
# `$$exc == NULL || (*槽) != 旧值`归还），构造函数写槽位（含成员槽位）同理；
# 二、未赋值的返回值槽位在隐式返回处改为编译期报错（原先静默给0/NULL）；
# 三、整数字面量的C文本带上C类型后缀（`LL`/`U`/`ULL`/`u`，两个下界用
# `(-2147483647 - 1)`一类写法），常量折叠与运行期结果不再分道扬镳；
# 四、元组新增编译器生成的`toString`（按元素单态化的C函数 + `$async`包装，
# 声明随元组typedef输出）；五、函数值写进函数类型槽位时校验签名（原先静默
# 放行、按错签名调用而崩溃）；六、析构入口自持一次计数（原先析构体内调用
# 尾递归方法会重入析构、无限递归）；七、构造函数失败时清理已赋值成员与半成品
# 对象；八、泛型伪实例的默认实参改为指向该实例自己的`$default$`存储；
# 九、同步/异步`*`解包释放解包用的临时元组（原先进程每轮泄漏）；
# 十、运行库：`viola.lang.exception.OverflowError`新增、`viola.math`整数族溢出
# 抛该类型、未捕获异常的报告统一为每条一行`viola: <消息>`；十一、前端：文件在
# 未闭合语句块处结束报`Unexpected EOF: expected '}'`、未终止块注释报
# `Unterminated block comment`（原先分别内部崩溃/静默丢弃）。
# 生成代码、接受/拒绝或运行库行为变化的模块若被跳过（产物比源文件新）会沿用
# 旧产物，故一并清空。
# 221轮：一、catch体以尾递归调用结束时，捕获到的异常在尾递归回跳**之前**归还
# （原先每轮泄漏一个异常对象与其message）；二、整型`+ - *`与一元`-`改为
# "无符号运算再转回"（运行期也按回绕，-O2/--O0两档一致）；三、带后缀的整数字面量
# 按**自身类型**回绕（`200i8`就是-56，与赋值目标宽度无关）；四、浮点字面量的后缀
# 不再被剥掉（`1.5f`按float32取值、`l`按float128）；五、二元运算的静态类型改按
# C的通常算术转换（原先恒为左操作数类型）；六、`*`标记可加在"整体就是元组"的
# 下标/切片读取目标上；七、异步调用（间接被调方/虚方法）的实参元组此刻起会被释放
# （原先只在渲染期惰性建立、释放文本从未生成，每元素泄漏56B+32B）；八、泛型类方法
# 族的默认形参改指实例自己的`$default$`存储、闭包捕获结构体的成员按"类型是否完全
# 具体"过滤（泛型体内的闭包与泛型调用原先直接报错）；九、形参默认值纳入"模块级
# 变量先用后声明"检查；十、报错文本里的函数/方法/类/变量名一律改按源码写法给出
# （原先出现`viola$io$print$print`、`main.Plain`、`long$c`这类内部名）；十一、前端：
# EOF类诊断给出期望记号（enum/interface/cpart体、参数表、返回类型、import、try无体、
# 悬空else）、顶层多余`}`报"记号不合法"、类体写一半的成员声明给出明确说法、
# **列号改为真实列**（原先普遍大1）、诊断打印源码行、不可打印字符按转义写法显示；
# 十二、运行库：处理器异常报告并入统一报告点（`viola: <消息>`）、兜底报告的异常
# 释放改为按实际类型虚分派（子类析构体执行）、报告链上限64。
# 版本26（224轮）：前端接受/拒绝面变化（普通局部变量的赋值检查、多返回值子表达式报错、
# 模块级`cpart sq`前缀放开、浮点下标/切片报错、非this成员赋值的定向文案）、生成的C
# 语义变化（对象更新式的可赋值性检查、语句形式多返回值调用的丢弃槽位、异步结构体调用的
# 闭包持有、与C库函数同名的裸名改名的两侧对齐）——旧缓存里的记号/符号表记录按新语义
# 读可能失配，故连同缓存一并清空。
# 版本27（225轮）：前端接受/拒绝面变化（多返回值子表达式由"报错"改为"值即元组"、
# `export cpart sq`放行、类名+实例成员的定向文案）、生成的C语义变化（多返回值调用在
# 值位置时建立返回槽位与元组、整数除法的除数物化与"除数求值前异常快照"守卫、标准库
# ismount/renames/dirname 口径）——旧缓存按新语义读可能失配，故连同缓存一并清空。
# 版本29（227轮）：新增异常分族（ValueError/OSError家族/IndexError，编译器内置类
# 与运行库实现两侧）、子类声明原生方法不再复用父类的同名原生方法、运行库提供
# ClassTypeInfo的类按真实类型信息参与动态转换——旧缓存里的符号表/类型信息记录
# 按新语义读会失配，故连同缓存一并清空。
# 版本33（230轮）：源码可见性（见.ai_changes/0.1/230二.3）——隐式导入的命令流带
# `$implicit`标记、模板的隐式导入不再引入裸名/传递依赖对源码不可见、内置异常族
# 类名按"是否显式导入viola.lang.exception"保留；旧命令流没有该标记，会被当作
# 显式导入而让保留类名的语义失配，故连同缓存一并清空。
# 版本34（231轮）：异常族类名须显式导入viola.lang.exception（见.ai_changes/0.1/231二.1）、
# 函数/变量声明纳入内置异常族类名的"保留/顶掉"判据（231二.3）、`cpart sq`函数/方法
# 在符号表条目里带`cbody`标记（231二.6：调用点据此归还槽位旧值）——旧的符号表条目
# 没有该标记，会被当作"由被调方归还"而漏归还；前两条也改变了源码可见性/接受面，
# 故连同缓存一并清空。
# 版本36（233轮）：多返回值调用的成员转换之间短路（232.txt二.4）、同步整元组来源
# 的解包补输出被解包调用的head_text（233轮探索缺陷：`*f(嵌套调用(...))`原先
# 生成丢值调用与NULL实参）、复合元素（嵌套数组/元组）的数组转换改为逐层递归
# （原先按目标元素宽度重解释同一块内存）、尾递归回跳的形参赋值改走普通调用点的
# 隐式转换（含浮点->整型检查）——都改变生成的C的语义/形状，故连同缓存一并清空。
# 版本37（234轮）：异步等待后取回的成员转换之间短路（233.txt二.1）——取回代码按
# 转换成员加快照守卫（$$convExc$N）、整段自带一层花括号；数组元素与元组成员的
# 转换同样在第一次失败之后短路（元组按零初始化分配、数组跳出前清零未写入的槽位）；
# 具名实参只收集一次（原先同一个表达式对象既在_arg_list又在_kwarg_dict里，前代码
# 与头声明输出两遍，生成的C报redefinition）；`super = Base(...)`的实参按父类形参
# 类型转换（原先裸赋值）；运行库的字符串/路径入口把NULL归一为空串（新增静态空串
# viola$lang$string$empty与VIOLA_STRING_NONNULL）——都改变生成的C的形状与语义，
# 故连同缓存一并清空。
# 版本38（235轮）：释放点析构异常改为"本条语句末尾取出"（释放序列之后补
# `if ($$exc) goto <块清理标签>;`，见234.txt二.1），裸析构调用路径（泛型延迟释放/
# 函数值/元组）在释放与守卫之间另补一次调用点异常同步；异步调用的入队段以
# "异常缓存与实参求值前相同"为守卫（实参求值失败不再入队），未入队时就地释放
# 监听器（新增运行库viola$threads$discardListener），各等待点一律以"调用结构体
# 非NULL"为守卫（原先正常路径的等待无条件执行）；`_old_slot_texts`的适用面从
# "返回槽位/成员槽位"扩到全部对象槽位（局部量第二次写入时归还旧值，原先泄漏）；
# 条件语句的needs_cond_guard改为"显式收集"（先渲染条件head_text再判定，不再
# 推测性渲染front_text）；运行库新增viola$lang$string$toDisplayCharString（失败
# 报文里NULL归一来的空串显示为<NULL>）并补齐四处NULL数组元素/形参的归一
# （os.path.splitext/commonprefix/commonpath与string.join原先解引用零值崩溃）
# ——都改变生成的C的形状与语义，故连同缓存一并清空。
# 版本39（236轮）：同步调用含"非调用形式上报助手"（浮点->整型、整数除法/取模）的
# 实参提升为临时量并在守卫之前同步异常（实参转换失败时被调方不再执行，见235.txt
# 二.1）；`super = Base(<转换实参>)`的父类构造初始化语句同样加异常快照守卫（原先
# 无条件执行父类构造）；语句分类的"类型-名称段计数"把方括号当括号（`boxes[0].show();`
# 这类语句原先误判为声明语句、在`(`处报解析错误）；运行库viola.lang.string的失败
# 报文改走toDisplayCharString（NULL来源显示<NULL>，见235.txt二.3）并补齐9处NULL
# 字符串入口的归一（endswith/isascii/__mul__/split$_1/rsplit$_1/join的数组与
# os.path.join/commonprefix/commonpath的数组，原先解引用零值崩溃）——都改变生成的C
# 的形状与语义，故连同缓存一并清空。
# （236轮同日续）探索会话发现的既有缺口一并修入本版本：接口参与动态转换、
# 空值源的动态转换先判NULL再读$$vtable（原先崩溃）、跨模块枚举项随符号条目导出
# （原先导入方报Unknown enum item）、`[].toString()`报普通错误而非ICE、
# violin.util.functools的同步map/filter分批（原先逐元素复制累积数组、代价平方）；
# 元组/函数类型的**裸声明**（`(int, int)[] t;`、`(int) -> (int)[] f;`）随方括号
# 计为括号后要用"类型+名称"的形状判据识别（见__starts_with_tuple_decl）。
# （237轮）236.txt各答复落实与零值审计修复都改变生成的C：异步等待点放进首次使用
# 所在的try体/子句（等待语句的位置与跳转标记变了）、fn函数体内try/catch子句随try
# 一起排序、TryStmt的finally计入input_variables/new_variables、枚举实参按基于类型
# 参与重载排序、缺构造函数与就地元素赋值的定向文案（后者只改前端）、`throw`零值
# 上报TypeError、数组/元组/函数值/字段读/slice的零值归一（NULL数组即空数组等，
# 见.ai_changes/0.1/237五）。
# （238轮）237.txt各答复落实：空对象字段读的报文改为cannot get、零值slice作下标/
# 读字段改为抛可捕获异常（数组/字符串的切片入口与slice字段读的生成文本都变了）、
# 关键字实参参与方法重载的精确匹配（symbol.py的重载解析，生成的选择可能不同）。
# （239轮，前端）238.txt二.11/二.12落实：`auto 名称 = 已有函数名;`发AUTO_TYPE_REF
# 按初始值推断函数值类型（生成的C与显式函数类型一致）、无初始化器的auto声明在
# 前端报错、声明位置嵌套泛型类型实参里的模块别名按导入映射改写（类型名文本变了）。
# （240轮）239.txt各答复落实与本轮缺陷修复：单个auto目标推断整元组/auto别名的定向
# 文案/模块级auto带位置报错、单实参字面量重载（重载选择可能不同）、零值接收者与
# 零值下标的检查顺序（生成的C文本变了）、多返回值尾递归转换（生成的C结构变了）、
# finally内throw退出不再插归还语句、继承方法表按最派生者去重、泛型实例的"未展开壳"
# 机制（实例化与C名登记时点变了）。
# （243轮）242.txt各答复落实与本轮缺陷修复：接口/抽象类方法作值、空接收者绑定失败后
# 逐次上报、更新式成员写入的逐元素转换与临时量归还、丢弃变量赋值形式立即归还、
# 覆写+关键字的最派生者胜、无体方法声明的两种越界写法、关键字报文的源码名、
# 静态方法里this的解析期报错（编译期判定与生成的C文本都变了）。
# （244轮）243.txt各答复落实与本轮缺陷修复：async语句涉及wrapper/unsafe类对象时
# 退化为同步（生成C结构变了）、关键字实参按书写顺序求值（前代码顺序变了）、
# 跨枚举比较定向拒绝（编译期判定变了）、构造函数里this作值的解析期报错、
# `T[].方法名`的直接写法（前端接受/拒绝变了）、io的NULL句柄定向异常（运行库，
# 见viola_libs的io/file.c）、unsafe成员标记随成员赋值目标带下去（引用计数与
# fn体依赖排序变了）。
# （252轮）251-196.txt各答复落实与本轮缺陷修复：模块级/函数体里的异步等待点下探
# if/elif/else分支（生成的C里等待语句的位置变了）、导入改写名带上原裸名标记
# （.vlaexpr/.vlacmd里的名字文本变了；显式限定名不再被内层绑定遮蔽）、模块级
# 初始化禁止前向调用（新增接受/拒绝）、闭包写已赋值外层局部量的报错文案、
# 类名自指泛型参数的报错文案——都改变生成的C或缓存的文本，故连同缓存一并清空。
# （254轮）253.txt各答复落实：实例字段C名加`$f`后缀（结构体布局的**名字**变了，
# cpart块的#defines也变了）、类声明的泛型参数位接受限定名并预登记枚举、对象更新
# 式按运行期动态类型克隆（ClassTypeInfo新增$clone字段，运行库头文件与异常虚表
# 同步变化）、链式更新与fn体源顺序变量检查、导入类绑定的前向调用数据流扩展、
# 内置string参与async串行化——生成的C、运行库头文件与缓存的类型名文本都变了，
# 故连同缓存一并清空。
# （269轮）内置string新增capitalize/title/center/casefold/partition/rpartition的
# 原生注册（symbol.py）：内置方法$async声明与参数/返回元组结构体的文本（随每个
# 模块头文件输出）随之变化，故连同缓存一并清空。
# 版本73（271轮）：各阶段缓存旁新增.vlasrc源树内容摘要，模块注册记录也新增D|摘要；
# 复用缓存前校验工作区及VIOLA_HOME中全部.vla的内容，而不只比较mtime，修复同时间戳
# 改写仍命中旧缓存的问题（.ai_changes/0.1/271·D2）。旧缓存无摘要，统一清空。
# 版本74（271轮）：模块注册记录新增Q|元组惰性方法请求，跳过模块时恢复其toString/
# __eq__/__ne__实现；旧记录不含这些请求，会导致缓存跳过后链接缺少实现，故统一清空。
# 版本75（272轮）：.vlaimports末尾增加内容摘要，并绑定同一代.vlasymtab；合法截断、
# 删行或导入表/符号表代际不一致时按缓存未命中重解析（.ai_changes/0.1/77·T73复核）。
# 版本76（273轮）：仅在全局解析成功后发布.vlasymt，防止依赖未就绪时写入部分
# 符号类型表，被其他解析线程当作新鲜缓存读取并形成不完整的.vlaimports（T73）。
# 版本77（279轮）：空元组类型的源码名由void改为unit（类型位置Text与符号类型表
# 里缓存了含void的类型文本），旧缓存的解析结果与新口径不一致，统一清空。
# 版本78（280轮）：编译器版本号升为0.2.0（violac/.version；0.1各项经审计确认
# 已按计划实现，见.ai_changes/0.1/85），版本串随之上调。本条不改变缓存格式：
# 旧缓存在解析结果上与0.2.0完全兼容，但源码指纹已因本轮改动（读取`_`的
# 专用诊断等）而变化，这里一并以新版本号清空工作区缓存，避免"同一份缓存
# 跨版本号复用"造成的排查歧义。
CACHE_VERSION: str = "viola-0.2.0-cache-78"
CACHE_VERSION_FILENAME: str = "$cache_version"
# 泛型实例C名序号表（工作区缓存目录下）：两趟编译的第一趟得出序号分配后写入，
# 第二趟与后续各次编译沿用，使序号只取决于实例集合而不取决于请求顺序，且
# 被跳过的模块沿用旧序号（见.ai_changes/0.1/200一.2）
GENERIC_INDEXES_FILENAME: str = "$generic_indexes"

import hashlib
import os
import threading
import time
from typing import Optional

from .compiler_params import COMPILER_PARAMS


def write_text_atomic(path: str, text: str) -> None:
    """
    原子写出文本文件：先写同目录下的临时文件，再改名到目标路径。

    并发读取缓存文件时（见.ai_changes/0.1/128），若直接以"w"打开目标文件，
    文件在写入期间会先被截断，读者可能读到写了一半的内容。改为"写临时
    文件+改名"后，目标文件在任何时刻都是一个完整版本。

    编码固定为编译器统一的源码编码（COMPILER_PARAMS["encoding"]）：写出的
    都是符号表/符号类型表/序号表等含源码文本（标识符、类型名等）的缓存，
    不显式指定时会退化为locale默认编码（简体中文Windows下为GBK），源码
    含GBK之外的字符（如"Ä"、emoji）时写出即抛UnicodeEncodeError；读侧
    （如ParsingResult.read、symbol._read_module_record）按同一编码读取。
    :param path: 目标文件路径。
    :param text: 要写入的文本。
    """
    temp_path: str = f"{path}.tmp${os.getpid()}${threading.get_ident()}"
    try:
        with open(temp_path, "w", encoding=COMPILER_PARAMS["encoding"]) as file:
            file.write(text)
        for _ in range(50):
            try:
                os.replace(temp_path, path)
                return
            except OSError:
                # 目标文件可能正被读者/其他进程打开（Windows下改名会被拒绝），
                # 稍后重试
                time.sleep(0.02)
        # 长时间无法改名（如目标被其他进程独占）：退化为直接写出，
        # 与改动前行为一致，避免此处直接失败
        with open(path, "w", encoding=COMPILER_PARAMS["encoding"]) as file:
            file.write(text)
    finally:
        try:
            os.remove(temp_path)
        except OSError:
            pass


def get_cache_path(workspace: str, src_path: str) -> str:
    """
    计算源文件对应的缓存路径（不含后缀）。

    工作区内的文件按相对工作区的路径镜像到工作区缓存目录下。
    工作区之外的文件（如VIOLA_HOME中的运行库模块）若直接使用相对路径，
    其中的".."段会把缓存写到源文件旁边（例如violac/viola_libs/），
    --clear-cache无法覆盖，残留缓存会导致模块被错误跳过、
    或生成与修改后的.vla声明不符的代码（见.ai_changes/0.1/94）。
    此类文件改为在缓存目录的__external__子目录下按绝对路径编码命名。
    :param workspace: 工作区根目录。
    :param src_path: 源文件路径。
    :return: 缓存路径（不含后缀）。
    """
    abs_src: str = os.path.abspath(src_path)
    rel: str = os.path.relpath(abs_src, os.path.abspath(workspace))
    if rel != ".." and not rel.startswith(".." + os.sep):
        return os.path.join(workspace, CACHE_DIR, rel)
    # 以绝对路径的哈希+文件名命名，避免路径过长（Windows的路径长度限制）
    # 以及不同库目录下的同名模块互相覆盖
    digest: str = hashlib.sha1(abs_src.encode("utf-8")).hexdigest()[:16]
    return os.path.join(workspace, CACHE_DIR, "__external__", digest + "$" + os.path.basename(abs_src))


def set_file_lock(path: str) -> bool:
    """
    设置文件解析锁（防止并发处理同一缓存文件）。
    使用排他创建保证原子性：若锁文件已存在则说明其他线程正在处理该文件。
    锁文件里写下持有者的pid与取得时刻：进程被强杀时锁文件会留在磁盘上，
    由break_stale_file_lock据此判断"持有者已消失"并接管（见.ai_changes/0.1/222二.7）。
    :param path: 文件路径（不含锁后缀）。
    :return: 锁文件已存在（其他线程正在处理）时返回False，否则返回True。
    """
    lock_path: str = path + PARSING_LOCK_POSTFIX
    os.makedirs(os.path.dirname(lock_path), exist_ok=True)
    try:
        with open(lock_path, "x") as file:
            file.write(f"{os.getpid()}\n{time.time()}\n")
    except (FileExistsError, PermissionError):
        # 锁文件已存在，或正被其他线程创建/删除，视为已有其他线程在处理
        return False
    return True


def _process_is_alive(pid: int) -> Optional[bool]:
    """
    判断进程是否仍在运行（供break_stale_file_lock判断锁的持有者是否已消失）。
    :param pid: 进程号。
    :return: 存活为True、已退出为False、判断不出（权限不足、接口不可用）为None。
    """
    if pid == os.getpid():
        return True
    if os.name == "nt":
        # Windows上不能用os.kill(pid, 0)：它并非"发信号0探活"，而是直接以退出码
        # 0终止该进程。改用OpenProcess(SYNCHRONIZE)+WaitForSingleObject(0)：
        # 句柄可取到且已触发即"已退出"，超时即"仍在运行"。
        import ctypes
        from ctypes import wintypes
        synchronize: int = 0x00100000
        error_invalid_parameter: int = 87
        wait_object_0: int = 0
        wait_timeout: int = 0x102
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = ctypes.c_void_p
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.WaitForSingleObject.restype = wintypes.DWORD
        kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, wintypes.DWORD]
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel32.OpenProcess(synchronize, False, pid)
        if not handle:
            # 打不开：进程不存在（ERROR_INVALID_PARAMETER）时已退出；其它错误
            # （权限不足等）判断不出，返回None由调用方按锁的年龄决定
            return False if ctypes.get_last_error() == error_invalid_parameter else None
        try:
            result: int = kernel32.WaitForSingleObject(handle, 0)
            if result == wait_object_0:
                return False
            if result == wait_timeout:
                return True
            return None
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        # EPERM等：进程存在但没有权限对它发信号
        return True
    return True


# 陈旧解析锁的接管阈值（秒，见break_stale_file_lock）：持有者已消失时立即接管；
# 判断不出持有者是否存活时，锁文件存活超过这个时长即视为陈旧。解析/编译一个
# 模块的持锁时间是秒级，本阈值远大于它，正常并发编译不会误触发接管。
STALE_LOCK_TIMEOUT: float = 600.0


def _parse_lock_owner(fields: list[str]) -> tuple[Optional[int], Optional[float]]:
    """
    解析锁文件内容里的"持有者pid"与"取得时刻"（见set_file_lock）。

    解析不出pid（旧格式的空锁文件、内容被截断、非数字）时pid为None：
    调用方据此退化为"按锁文件年龄"判断（见break_stale_file_lock）。
    :param fields: 锁文件内容按换行split的结果。
    :return: (持有者pid, 取得时刻)；各字段缺失或解析不出时为None。
    """
    owner_pid: Optional[int] = None
    owner_time: Optional[float] = None
    try:
        if len(fields) > 0 and fields[0].strip() != "":
            owner_pid = int(fields[0])
    except ValueError:
        owner_pid = None
    try:
        if len(fields) > 1 and fields[1].strip() != "":
            owner_time = float(fields[1])
    except ValueError:
        owner_time = None
    # 与原先的单try写法等价：pid解析不出来时按"没有记录"处理（时间字段不影响判定）；
    # pid能解析而时间不能时，pid照旧用于判活、时间保持None
    return owner_pid, owner_time


def describe_pending_file_lock(path: str) -> Optional[tuple[str, Optional[float]]]:
    """
    取锁失败且**没有**达到接管条件时，描述这把锁的现状与"还要等多久才可能被接管"
    （供取锁方给出周期性warning，见.ai_changes/0.1/223二.8）。

    接管规则见break_stale_file_lock：持有者已消失→立即接管；判断不出存活→锁龄
    超过STALE_LOCK_TIMEOUT接管；持有者存活→持锁时间超过STALE_LOCK_TIMEOUT*6接管，
    锁记录里没有取得时刻时按锁文件的mtime兜底（见.ai_changes/0.1/224二.11）。
    故本函数按同一套规则算剩余的等待上限，让warning能给出"已等待多久/最长还要多久"。
    这期间取锁方（main_controller的调度）会以约9条/秒重排该模块，日志里只有
    `File is being parsed by another thread`（DEBUG级），用户看不到任何诊断——
    最长可能空转3600秒。
    :param path: 文件路径（不含锁后缀）。
    :return: None表示锁文件已不存在/读不出来（刚被释放，调用方不该记等待）；
        否则为(描述, 剩余秒数)；剩余秒数为None表示按现有规则**没有**接管上限
        （只有"本进程持有"这一种：另一个线程正在解析同一模块，解析完就会释放）。
    """
    lock_path: str = path + PARSING_LOCK_POSTFIX
    try:
        with open(lock_path, "r", encoding="utf-8") as file:
            fields: list[str] = file.read().split("\n")
        mtime: float = os.path.getmtime(lock_path)
    except OSError:
        return None
    owner_pid, owner_time = _parse_lock_owner(fields)
    now: float = time.time()
    if owner_pid == os.getpid():
        # 本进程持有：不是陈旧锁，而是本进程的另一个线程正在解析同一模块
        # （break_stale_file_lock对此有重入保护，永不接管）。持有者一旦解析完就会
        # 释放，故没有接管上限。
        return (f"it is held by this process (pid {owner_pid}, another thread is parsing "
                f"the module)", None)
    if owner_pid is None:
        remaining: float = STALE_LOCK_TIMEOUT - (now - mtime)
        return (f"the lock file is {int(now - mtime)}s old and records no owner",
                remaining if remaining > 0 else 0.0)
    alive: Optional[bool] = _process_is_alive(owner_pid)
    if alive is False:
        # 持有者已消失：下一次取锁尝试就会立即接管（本函数只把事实说出）
        return (f"the process holding it (pid {owner_pid}) no longer exists", 0.0)
    if alive is None:
        remaining = STALE_LOCK_TIMEOUT - (now - mtime)
        return (f"the lock file is {int(now - mtime)}s old and its owner (pid {owner_pid}) "
                f"cannot be checked", remaining if remaining > 0 else 0.0)
    if owner_time is None:
        # 活着、但锁记录里没有取得时刻（旧格式锁文件、内容被截断、或写时刻那一步
        # 失败）：224轮起按锁文件的mtime兜底接管（见.ai_changes/0.1/224二.11）——
        # 锁文件由set_file_lock以排他创建写出后不再被修改，其mtime就是取得时刻的
        # 最好近似，上限与"持有者存活"同一档
        remaining = STALE_LOCK_TIMEOUT * 6 - (now - mtime)
        return (f"its owner (pid {owner_pid}) is alive and the lock records no "
                f"acquisition time (the lock file is {int(now - mtime)}s old)",
                remaining if remaining > 0 else 0.0)
    remaining = STALE_LOCK_TIMEOUT * 6 - (now - owner_time)
    return (f"its owner (pid {owner_pid}) is alive and has held it for "
            f"{int(now - owner_time)}s", remaining if remaining > 0 else 0.0)


def break_stale_file_lock(path: str) -> Optional[str]:
    """
    取锁失败时，尝试接管一个陈旧的解析锁（见.ai_changes/0.1/222二.7）。

    解析锁以"排他创建空文件"实现，进程被强杀（timeout、任务管理器、Ctrl+C）时
    锁文件留在磁盘上且再也不会被删除；此后该模块的每次编译都在"锁被占用→重新
    入队"之间无限重排——实测日志以每秒数MB的速度刷"File is being parsed by
    another thread"，编译永不结束（比直接报错的旧行为更难诊断）。
    本函数在set_file_lock返回False后由调用方调用：锁文件里记着持有者的pid与
    取得时刻（见set_file_lock），持有进程已不存在时立即删除锁文件；判断不出
    存活（旧格式的空锁文件、权限不足）或pid已被复用时，按"锁文件比
    STALE_LOCK_TIMEOUT更老"接管；持有者存活时按"持锁超过STALE_LOCK_TIMEOUT*6"
    接管，锁记录里没有取得时刻（旧格式锁文件、内容被截断）时按"锁文件比
    STALE_LOCK_TIMEOUT*6更老"兜底接管（见.ai_changes/0.1/224二.11）。
    接管后调用方重试一次取锁即可。
    :param path: 文件路径（不含锁后缀）。
    :return: 接管原因（供调用方记日志）；未接管时返回None。
    """
    lock_path: str = path + PARSING_LOCK_POSTFIX
    try:
        with open(lock_path, "r", encoding="utf-8") as file:
            fields: list[str] = file.read().split("\n")
        mtime: float = os.path.getmtime(lock_path)
    except OSError:
        # 锁文件刚被持有者释放/被清理：调用方重试取锁即可，不在此报接管
        return None
    owner_pid, owner_time = _parse_lock_owner(fields)
    if owner_pid == os.getpid():
        # 本进程持有：是调用方的重入而不是陈旧锁，不接管（正常路径不会走到这里，
        # 解析器实例记着自己持有的锁，见_held_locks）
        return None
    reason: Optional[str] = None
    if owner_pid is not None:
        alive: Optional[bool] = _process_is_alive(owner_pid)
        if alive is False:
            reason = f"the process holding it (pid {owner_pid}) no longer exists"
        elif alive is None and time.time() - mtime > STALE_LOCK_TIMEOUT:
            reason = f"its owner (pid {owner_pid}) cannot be checked and the lock is older than " \
                     f"{int(STALE_LOCK_TIMEOUT)}s"
        elif alive is True and owner_time is not None and \
                time.time() - owner_time > STALE_LOCK_TIMEOUT * 6:
            # 持有者还在（或pid已被复用），但持锁时间远超单个模块的解析耗时：
            # 该持有者已卡死。同样接管——缓存写出是原子的（见write_text_atomic），
            # 读侧另有超时退化，接管不会读到写了一半的内容。
            reason = f"its owner (pid {owner_pid}) has held it for more than " \
                     f"{int(STALE_LOCK_TIMEOUT * 6)}s"
        elif alive is True and owner_time is None and \
                time.time() - mtime > STALE_LOCK_TIMEOUT * 6:
            # 持有者还活着（或pid被复用）、但锁记录里没有取得时刻（旧格式锁文件、
            # 内容被截断、或写时刻那一步失败）：原先这一支既不在"判活不出且锁龄
            # 老"里、也不在"持锁超时"里，只是一直报warning、永不接管，整个模块
            # 无限重排（见.ai_changes/0.1/224二.11，探针 scratch_M224/agLock224）。
            # 锁文件由set_file_lock以排他创建一次写出后不再被修改，故其mtime就是
            # 取得时刻的最好近似，按同一上限兜底接管。
            reason = f"its owner (pid {owner_pid}) is alive and the lock records no " \
                     f"acquisition time, but the lock file is older than " \
                     f"{int(STALE_LOCK_TIMEOUT * 6)}s"
    elif time.time() - mtime > STALE_LOCK_TIMEOUT:
        reason = f"the lock is older than {int(STALE_LOCK_TIMEOUT)}s and records no owner"
    if reason is None:
        return None
    try:
        os.remove(lock_path)
    except OSError:
        return None
    return reason


def remove_file_lock(path: str) -> None:
    """
    移除文件解析锁。容忍锁文件已被删除或暂时被占用的情况。
    :param path: 文件路径（不含锁后缀）。
    """
    lock_path: str = path + PARSING_LOCK_POSTFIX
    for _ in range(10):
        try:
            os.remove(lock_path)
            return
        except FileNotFoundError:
            return
        except OSError:
            # 锁文件正被其他线程短暂占用，稍后重试
            time.sleep(0.05)
