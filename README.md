# Viola

Viola is a compiled language designed around memory safety, simple high-level
concurrency, and high performance.

- Java-like syntax, but simpler.
- Compatible with the C ecosystem.
- Designed with automatic memory management in mind; currently ARC +
  immutable data.
- All basic data types are value types; all objects are pointer types.
- Unless a class contains C structs, you never need to write a destructor
  by hand.
- The runtime uses C99; C++ also works.
- **All data is immutable once initialized.**
- Closures, operator overloading, and compile-time generics are supported.
- Two function keywords: `sq` (executed in order) and `fn` (executed on
  demand, like a spreadsheet cell).
- Built-in `async` concurrency: an `async` prefix dispatches the call to a
  thread pool; reading the result waits for it automatically.

Current version: **0.2.0** (see `violac/.version`). Everything planned for
0.1 has been implemented and audited; 0.2 is in progress (brace literals for
dicts/sets, short lambdas, generic specialization, decorators with generic
names and closure literals in any operand position, import visibility, and
out-of-class method definitions (extension methods) have landed — see
[versions_dev_plan_zh.md](versions_dev_plan_zh.md)).

| Document | Description |
|---|---|
| [manual_zh.md](manual_zh.md) | Language reference manual (Chinese; covers every standard library module) |
| [grammar_zh.md](grammar_zh.md) | Full lexer and grammar productions (EBNF, Chinese) |
| [versions_dev_plan_zh.md](versions_dev_plan_zh.md) | Version plan for 0.1 / 0.2 (Chinese) |
| [CHANGELOG.md](CHANGELOG.md) | Release notes |
| `.ai_changes/` | Per-round development log: fixes, user rulings, test results (not tracked; organized by version: `0.1/`, `0.2/`; latest is `0.2/284.txt`) |

[简体中文](README_zh.md)

# Installation and Running

The Viola compiler (`violac`) ships as Python source — no installation step
is needed. The runtime and standard library are provided as C sources inside
the repository and are compiled together with the generated C.

## Requirements

- Python 3.10 or later (development uses 3.14; the compiler uses **no**
  third-party packages).
- Any C compiler: gcc, clang, or zig cc (`zig cc` accepts gcc-style
  arguments). On Windows install [zig](https://ziglang.org/download/) or
  [MinGW-w64](https://www.mingw-w64.org/); on Linux/macOS the system
  gcc/clang is fine.
- git (to fetch the sources).

## Getting and Running

```bash
git clone <this repository> viola
cd viola
```

The entry point is `violac/src/main.py` with four subcommands
(`-h` prints the full help):

```bash
# Compile a Viola project to C (a clean compile: cache/output/log cleared)
python violac/src/main.py compile <project-dir-or-entry.vla> -i=<entry.vla> -o=<out-dir> -j=4

# Compile to C and link with the runtime library into an executable
python violac/src/main.py build <project-dir-or-entry.vla>

# Compile, link, then run (the process exits with the program's exit code)
python violac/src/main.py run <project-dir-or-entry.vla>

# Show the compiler version
python violac/src/main.py version
```

- Without `-i=`, the entry is `<project>/main.vla` (or the only `.vla` file
  in the directory).
- The output directory defaults to `<project>/viola-compiled` (`-o=` to
  change); the linked binary is `<out-dir>/main` (`main.exe` on Windows).
- The runtime root is taken from `VIOLA_HOME` (multiple roots separated by
  `:`/`;`); when unset it automatically points at the repository's own
  `viola_libs`, so normally you do not need to set it.
- The C compiler command is taken from `--cc=`, then the `VIOLA_CC`
  environment variable, then `gcc` — e.g. `--cc="zig cc"`.
- Runtime C files are **precompiled and cached** by `viola_libs/build.py`
  (cache key = source content hash + compiler command + options; cache dir
  `viola_libs/build/`); `build`/`run` link the cached objects directly.
  `--print-link-args` prints the link arguments.

## Running the Tests

```bash
# Whole-suite test: compile every template project, link with the runtime,
# run, and check the exit code (takes hours; can be sharded)
python violac/whole_test/run_full_test.py [start [end]] | --runtime-only
# Negative tests: compile every case in negative_tests and assert it is
# rejected in the expected way
python violac/whole_test/run_negative_test.py
# Incremental-compilation regression: compile the same project twice and
# assert cache skipping plus identical output
python violac/whole_test/run_incremental_test.py
# Compiler unit tests
python violac/unit_test/run_test.py
```

Template suites such as `stdlib_hunt` generate their expected values per
host platform: re-run `violac/whole_test/generate_test.py` on the target
platform before sharding there (see the template runners' docstrings).

# Usage Example

A minimal program (save as `hello.vla` in any project directory):

```viola
from viola.io import *;

sq main() -> () {
    print("Hello, Viola!\n");
}
```

```bash
python violac/src/main.py run <project-dir> -i=<project-dir>/hello.vla
```

A slightly larger example showing classes and generics, dict/set brace
literals, closures with keyword arguments, and `async` concurrency:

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
    // Dict/set literals: auto-hash construction + chained put/add
    // (functional update: put returns a new object, so use a new variable)
    viola.util.hashmap.dict::<string, int32> counts = {"a": 1, "b": 2};
    viola.util.hashmap.dict::<string, int32> counts2 = counts.put("a", counts.get("a") + 1);
    viola.util.hashmap.set::<int32> evens = {2, 4, 6};
    print(counts2.toString() + " " + evens.toString() + "\n");

    // Generic class and short lambda (`(T x) -> (expr)`, sugar for an
    // anonymous sq closure)
    Box::<int32> box(21);
    auto doubled = (int32 x) -> (x * 2);
    print(box.value.toString() + " " + doubled(box.value).toString() + "\n");

    // Closures support keyword arguments
    auto add = sq(int32 a, int32 b) -> (int32 result) {
        result = a + b;
    };
    print(add(b = 3, a = 2).toString() + "\n");

    // async concurrency: both calls run on the thread pool in parallel;
    // reading the results waits for them
    async int32 a = slowDouble(21);
    async int32 b = slowDouble(21);
    print((a + b).toString() + "\n");
}
```

For the rest of the language (interfaces and polymorphism, exceptions,
slices, JSON, manual resource management with unsafe/wrapper, …) see
[manual_zh.md](manual_zh.md); every feature has a compilable template
project under `violac/whole_test/template/`.

# Repository Layout

```text
├── README_zh.md / README.md       This file (Chinese) and the English version
├── manual_zh.md                   Language reference manual (Chinese)
├── grammar_zh.md                  Lexer and grammar productions (EBNF, Chinese)
├── versions_dev_plan_zh.md        Version plan (0.1 done; 0.2 in progress)
├── viola_lib_dev_plan_zh.md       Runtime internals design (threads/GRM)
├── CHANGELOG.md                   Release notes
├── note.md                        Development environment notes (not tracked)
├── .ai_changes/                    Per-round development log (not tracked)
├── violac/                         The compiler
│   ├── LICENSE                     GPLv3 license text
│   ├── .version                   Compiler version (0.2.0)
│   └── src/
│       ├── main.py                CLI entry (compile/build/run/version)
│       ├── frontend/              Lexer and parser (recursive descent → command stream)
│       ├── backend/               Semantic analysis and C code generation
│       ├── controller/            Session and cache controller
│       ├── maker/                 build/run driver and runtime object cache
│       ├── utils/                 Source location, cache fingerprint, text utils
│       ├── unit_test/             Compiler unit tests (run_test.py)
│       └── whole_test/            Whole-suite tests
│           ├── template/          Template sources (8 variants per family)
│           ├── template_runner/   Template fillers (invoked by generate_test.py)
│           ├── template_projects/ Generated test projects (not tracked)
│           ├── negative_tests/    Negative cases (assert expected rejections)
│           ├── runtime_test_project/  Runtime test project
│           └── run_*.py           Full/negative/incremental test entry points
├── viola_libs/                    Runtime and standard library (C + .vla decls)
│   ├── LICENSE                     LGPLv3 license text
│   ├── viola/                     runtime.c/threads.c/string.c/... and
│   │                              io.vla/math.vla/os.vla/util/*.vla etc.
│   └── build/                     Runtime object cache (generated, not tracked)
├── build_tools/                   Batch-task scripts (async wrapper generation,
│                                  declaration consistency checks, …)
└── violac/scratch_test/           Per-round probe projects (not tracked)
```

# Contributing

Suggestions and pull requests are welcome. Before submitting changes:

1. **Do not use any third-party libraries**, nor standard-library features
   that C does not natively provide (including, but not limited to, regular
   expressions `re`) — this is preparation for bootstrapping (rewriting the
   compiler in Viola itself). The constraint applies to `violac/src` and
   `viola_libs`; test code is exempt.
2. **Test after every round of development**: at least
   `run_negative_test.py` and `unit_test/run_test.py`; changes that touch
   code generation (frontend syntax, backend semantics/codegen, runtime)
   need the full `run_full_test.py` on both WSL/GCC and Windows/zig.
3. **Record questions, requirements, design problems, and spec conflicts in
   `.ai_changes/`**: one file per round (numbered `N.txt`, organized by
   version directory), containing that round's fixes, the user's rulings,
   open items, and test results. Historical records are never edited.
4. **Put new tests in the right place**: behavior probes in
   `violac/scratch_test/`; negative cases in
   `violac/whole_test/negative_tests/` (start the file with
   `// 期望报错：` stating the expected error text); trackable regression
   templates in `violac/whole_test/template/` (with a runner, 8 variants
   per family); unit tests in `violac/unit_test/src/`.
5. Before submitting: `git diff --check` (trailing whitespace), and
   `py_compile` every changed Python file; sources are UTF-8 + LF.

# License

The compiler of this project is licensed under the
**[GNU General Public License v3.0 (GPLv3)](violac/LICENSE)**, 
and the standard library is licensed under the **[GNU Lesser General Public License v3.0 (LGPLv3)](viola_libs/LICENSE)**: 
you may use, modify, and redistribute it under the terms of that license; it comes with no
warranty. The full text is in [violac/LICENSE](violac/LICENSE) and [viola_libs/LICENSE](viola_libs/LICENSE).
See also: <https://www.gnu.org/licenses/gpl-3.0.html> and <https://www.gnu.org/licenses/lgpl-3.0.html>. Contributions (e.g. pull
requests) are understood to be licensed under the same GPLv3 or LGPLv3 terms.
