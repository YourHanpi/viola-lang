# Viola 语言

Viola 是一个以内存安全、高并发简化和高性能为设计目标的编译型语言。

- 语法与 Java 类似，但更简单。
- 兼容 C 语言生态。
- 设计时考虑了自动内存管理，目前使用 ARC + 数据不可变。
- 所有基本数据类型都是值类型，所有对象都是指针类型。
- 除非类中包含 C 结构体，否则不需要手动定义析构函数。
- 运行时使用 C99 标准，也支持 C++。
- **所有数据一经初始化则不可变**。
- 支持闭包、运算符重载和编译期泛型。
- 有两种函数关键字：`sq`（顺序执行）和 `fn`（按需执行）。
- 内建 `async` 并发：`async` 前缀把调用投递到线程池，读取结果处自动等待。

当前版本 **0.2.0**（见 `violac/.version`）：0.1 的全部计划内容已完成并通过
审计，正在进行 0.2 的开发（已落地字典/集合花括号字面量、短 lambda、泛型特化、
装饰器（含`@dec::<T>`与闭包字面量任意操作数位置）、导入可见性、类外重载
符号（扩展方法）等，详见
[versions_dev_plan_zh.md](versions_dev_plan_zh.md)）。

| 文档 | 说明 |
|---|---|
| [manual_zh.md](manual_zh.md) | 语言参考手册（含每个标准库模块的接口） |
| [grammar_zh.md](grammar_zh.md) | 完整词法与语法产生式（EBNF） |
| [versions_dev_plan_zh.md](versions_dev_plan_zh.md) | 版本迭代计划（0.1 / 0.2） |
| [CHANGELOG.md](CHANGELOG.md) | 版本变更摘要 |
| `.ai_changes/` | 每轮开发的修复、裁定与测试记录（不入库；按版本分目录：`0.1/`与`0.2/`，最新为 `0.2/284.txt`） |

[English](README.md)

# 安装与运行方法

Viola 的编译器（`violac`）以 Python 源码形式发布，无需安装步骤；运行库与
标准库以 C 源码随仓库一起提供，编译程序时与生成的 C 一起编译链接。

## 环境要求

- Python 3.10 或更高（开发使用 3.14；编译器不使用任何第三方库）。
- 任一 C 编译器：gcc、clang 或 zig cc（`zig cc` 兼容 gcc 参数）。
  Windows 上可安装 [zig](https://ziglang.org/download/) 或
  [MinGW-w64](https://www.mingw-w64.org/)；Linux/macOS 用系统 gcc/clang 即可。
- git（获取源码）。

## 获取与运行

```bash
git clone <本仓库地址> viola
cd viola
```

命令入口是 `violac/src/main.py`，有四个子命令
（`-h` 查看完整帮助）：

```bash
# 把一个 Viola 项目编译成 C（默认清缓存、清输出、清日志的完整编译）
python violac/src/main.py compile <项目目录或入口.vla> -i=<入口.vla> -o=<输出目录> -j=4

# 编译并链接为可执行文件（生成C -> 运行库对象 -> C编译器链接）
python violac/src/main.py build <项目目录或入口.vla>

# 编译、链接并运行（可执行文件的退出码即本命令的退出码）
python violac/src/main.py run <项目目录或入口.vla>

# 显示编译器版本
python violac/src/main.py version
```

- 入口未用 `-i=` 指定时，取项目目录下的 `main.vla`（只有唯一 `.vla` 文件时
  取该文件）。
- 输出目录默认 `<项目目录>/viola-compiled`（`-o=` 可改）；链接产物为
  `<输出目录>/main`（Windows 为 `main.exe`）。
- 运行库根目录由 `VIOLA_HOME` 指定（多项以 `:`/`;` 分隔）；未设置时自动指向
  仓库自带的 `viola_libs`，一般无需手动设置。
- C 编译器命令按 `--cc=` → 环境变量 `VIOLA_CC` → `gcc` 的顺序取用，
  例如 `--cc="zig cc"`。
- 运行库的 C 文件由 `viola_libs/build.py` **提前编译并缓存**
  （缓存键 = 源内容哈希 + C 编译器命令 + 编译选项，缓存目录 `viola_libs/build/`），
  `build`/`run` 直接链接缓存对象；`--print-link-args` 可打印链接参数。

## 运行测试

```bash
# 整体测试：编译全部模板工程、链接运行库并运行，检查退出码（约数小时，可分片）
python violac/whole_test/run_full_test.py [起始 [结束]] | --runtime-only
# 负向测试：编译 negative_tests 下的每个用例，断言按预期被拒绝
python violac/whole_test/run_negative_test.py
# 增量编译回归：同一工程连续编译两次，断言缓存跳过与产物一致
python violac/whole_test/run_incremental_test.py
# 编译器单元测试
python violac/unit_test/run_test.py
```

`stdlib_hunt` 等模板的期望值按宿主平台生成：跨平台跑板前请在目标平台重新执行
`violac/whole_test/generate_test.py`（详见模板 runner 的 docstring）。

# 使用示例

一个最小程序（保存为 `hello.vla`，放在任意项目目录下）：

```viola
from viola.io import *;

sq main() -> () {
    print("Hello, Viola!\n");
}
```

```bash
python violac/src/main.py run <项目目录> -i=<项目目录>/hello.vla
```

一个稍完整的示例，展示类与泛型、字典/集合花括号字面量、闭包与关键字实参、
`async` 并发与不可变更新：

```viola
from viola.io import *;
import viola.util.hashmap;

fn slowDouble(int32 x) -> (int32 result) {
    result = x * 2;
}

class Box::<T> {
    public T value;

    public sq __new__(T v) -> (this) {
        this.value = v;
    }
}

sq main() -> () {
    // 字典/集合字面量：自动哈希构造 + 链式 put/add（函数式更新：put 返回新对象，
    // 数据不可变，故用新变量承接）
    viola.util.hashmap.dict::<string, int32> counts = {"a": 1, "b": 2};
    viola.util.hashmap.dict::<string, int32> counts2 = counts.put("a", counts.get("a") + 1);
    viola.util.hashmap.set::<int32> evens = {2, 4, 6};
    print(counts2.toString() + " " + evens.toString() + "\n");

    // 泛型类与短 lambda（`(T x) -> (expr)`，等价于匿名 sq 闭包）
    Box::<int32> box(21);
    auto doubled = (int32 x) -> (x * 2);
    print(box.value.toString() + " " + doubled(box.value).toString() + "\n");

    // 闭包按参数名传参
    auto add = sq(int32 a, int32 b) -> (int32 result) {
        result = a + b;
    };
    print(add(b = 3, a = 2).toString() + "\n");

    // async 并发：两个调用投递到线程池并行执行，读取结果处自动等待
    async int32 a = slowDouble(21);
    async int32 b = slowDouble(21);
    print((a + b).toString() + "\n");
}
```

更多语言特性（接口与多态、异常处理、切片、JSON、unsafe/wrapper 手动资源
管理等）见 [manual_zh.md](manual_zh.md)；每个特性都有可编译运行的模板工程，
见 `violac/whole_test/template/`。

# 目录结构说明

```text
├── README_zh.md / README.md       本文件（中文）与英文版
├── manual_zh.md                   语言参考手册
├── grammar_zh.md                  词法与语法产生式（EBNF，以前端实现为准）
├── versions_dev_plan_zh.md        版本迭代计划（0.1 已完成；0.2 进行中）
├── viola_lib_dev_plan_zh.md       运行库内部设计（线程调度/资源管理器）
├── CHANGELOG.md                   版本变更摘要
├── note.md                          开发环境备忘（不入库）
├── .ai_changes/                     每轮开发的修复、裁定与测试记录（不入库）
├── violac/                          编译器
│   ├── LICENSE                      GPLv3 许可证全文
│   ├── .version                     编译器版本号（0.2.0）
│   └── src/
│       ├── main.py                命令入口（compile/build/run/version）
│       ├── frontend/              词法与语法分析（递归下降，产生命令流）
│       ├── backend/               语义分析与 C 代码生成（compiler_vm/语句/表达式/符号）
│       ├── controller/            会话与缓存控制器
│       ├── maker/                 build/run 驱动与运行库对象缓存
│       ├── utils/                 源码定位、缓存指纹、文本工具等
│       ├── unit_test/             编译器单元测试（run_test.py）
│       └── whole_test/            整体测试
│           ├── template/          模板源（每族 8 个变体由 runner 填充生成）
│           ├── template_runner/   模板填充器（generate_test.py 统一调用）
│           ├── template_projects/ 生成的测试工程（不入库，跑板前生成）
│           ├── negative_tests/    负向用例（断言编译器按预期拒绝）
│           ├── runtime_test_project/  运行库综合测试工程
│           └── run_*.py           全量/负向/增量测试入口
├── viola_libs/                    运行库与标准库（C 实现 + .vla 声明）
│   ├── LICENSE                      LGPLv3 许可证全文
│   ├── viola/                     runtime.c/threads.c/string.c/... 与
│   │                              io.vla/math.vla/os.vla/util/*.vla 等
│   └── build/                     运行库对象缓存（构建时生成，不入库）
├── build_tools/                   批量任务脚本（异步包装生成、声明一致性检查等）
└── violac/scratch_test/           每轮开发的探针工程（不入库）
```

# 贡献指南

欢迎任何人提出善意的建议和意见，并允许贡献代码。提交改动前请：

1. **不要使用任何第三方库**，以及 C 语言没有原生实现的标准库功能
   （包括但不限于正则表达式 `re` 等）——这是为了未来能够自举
   （编译器以 Viola 重写自身时，Python 侧依赖必须足够少）。本约束适用于
   `violac/src` 与 `viola_libs` （后者未来可能放开）；测试代码不受此限制。
2. **每一轮开发之后进行测试**：至少跑
   `run_negative_test.py` 与 `unit_test/run_test.py`；改动会生成代码的路径
   （前端语法、后端语义/代码生成、运行库）需要跑全量
   `run_full_test.py`（WSL/GCC 与 Windows/zig 两侧）。
3. **把疑问、需求、设计问题与描述冲突写入 `.ai_changes/`**：每轮一份
   （按版本分目录续编`N.txt`），包含本轮修复、用户裁定原文、剩余未决项与
   测试结果。历史记录保持原文不改。
4. **新增测试**放入对应目录：行为探针放 `violac/scratch_test/`、负向用例放
   `violac/whole_test/negative_tests/`（文件头以 `// 期望报错：` 给出期望
   文本）、可入库的回归模板放 `violac/whole_test/template/`（附 runner，
   每族 8 变体）、单元测试放 `violac/unit_test/src/`。
5. 提交前自查：`git diff --check`（行尾空白）、改动过的 Python 文件可过
   `py_compile`；源码统一 UTF-8 + LF。

# 许可证

Viola编译器以 **[GNU 通用公共许可证第 3 版（GPLv3）](violac/LICENSE)** 发布，其标准库以 **[GNU Lesser 通用公共许可证第 3 版（LGPLv3）](viola_libs/LICENSE)** 发布：
你可以在遵守该许可证的前提下自由地使用、修改与再分发本项目；
不提供任何担保。编译器的许可证全文见 [violac/LICENSE](violac/LICENSE)，标准库的许可证全文见 [viola_libs/LICENSE](viola_libs/LICENSE)，
亦见 <https://www.gnu.org/licenses/gpl-3.0.html> 与 <https://www.gnu.org/licenses/lgpl-3.0.html>。
以 PR 等形式贡献的代码即视为同意以同一许可证发布。
