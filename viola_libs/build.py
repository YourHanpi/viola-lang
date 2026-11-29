# -*- coding: utf-8 -*-
"""Viola运行库的提前编译脚本（把运行库C源文件预编译成对象文件并缓存）。

用法（可在任意cwd下运行）：
    python <仓库>/viola_libs/build.py
        默认动作：把运行库的15个C源文件预编译到缓存目录（已是最新则秒过）。
    python <仓库>/viola_libs/build.py --clean
        删除缓存目录后退出。
    python <仓库>/viola_libs/build.py --print-link-args
        确保已构建，并在stdout打印可直接用于链接的完整参数：15个对象文件路径、
        -lpthread、Windows上的-lbcrypt、以及POSIX上的-lm；每行一个（供命令替换/脚本消费），
        进度信息走stderr。调用方另需自行加 `-I<viola_libs>/viola`、
        `-I<生成的C所在目录>`、`-include <viola_libs>/viola/runtime.h`。
    python <仓库>/viola_libs/build.py --force
        忽略缓存强制重建。
    python <仓库>/viola_libs/build.py --cc="zig cc"
        指定C编译器命令（默认取环境变量VIOLA_CC，再默认gcc）。
    python <仓库>/viola_libs/build.py --jobs=4
        并行编译的对象数（默认CPU核数）。
    python <仓库>/viola_libs/build.py -h
        显示本帮助。

缓存口径：缓存键 = 各源文件内容哈希 + C编译器命令 + 编译flags（另含缓存格式
版本号）；源文件或编译器/选项变了才重建，命中时一个C编译进程都不起。缓存目录
为 `viola_libs/build/`（已在.gitignore中忽略），对象文件与manifest都先写临时
文件再改名发布，故多进程同时构建也不会读到半成品。

实现见 `violac/src/maker/runtime_cache.py`；编译器的 `build`/`run` 子命令
（`violac/src/maker/build_driver.py`）链接时直接取这里的对象文件，不再重复
编译运行库。本脚本不再承担"编译用户项目"的职责——那是编译器入口
`violac/src/main.py compile|build|run` 的事。
"""
import importlib.util
import os
import sys

# 本脚本所在目录（viola_libs；realpath使经符号链接启动也定位正确）
_VIOLA_LIBS_DIR: str = os.path.dirname(os.path.realpath(__file__))
# 预编译实现（与编译器build/run子命令共用同一份；按路径加载，不引入编译器的
# 导入链，使预编译只依赖标准库）
_RUNTIME_CACHE_PY: str = os.path.join(
    os.path.dirname(_VIOLA_LIBS_DIR), "violac", "src", "maker", "runtime_cache.py")


def _load_runtime_cache():
    """按路径加载runtime_cache模块，返回模块对象。"""
    spec = importlib.util.spec_from_file_location("viola_runtime_cache", _RUNTIME_CACHE_PY)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"找不到运行库预编译实现: {_RUNTIME_CACHE_PY}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> None:
    args: list[str] = sys.argv[1:]
    runtime_cache = _load_runtime_cache()
    runtime_cache.use_utf8_streams()   # 重定向到文件/管道时也按UTF-8写（见205五.13）
    if any(arg in ("-h", "--help") for arg in args):
        print(__doc__)
        return
    sys.exit(runtime_cache.main(args, _VIOLA_LIBS_DIR))


if __name__ == "__main__":
    main()
