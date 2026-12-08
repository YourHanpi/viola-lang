# -*- coding: utf-8 -*-
"""编译器身份指纹（见.ai_changes/0.1/211五.17(A)）。

增量编译的跳过判据原先只看"产物比源文件新 + 模块注册记录存在 + 序号表就绪"，
**编译器自身**不参与判据（CACHE_VERSION只作用于整工作区缓存的清空）。于是编译器
源码改动后（热修期间窗口常开），旧产物仍被判为"已是最新"而整块跳过：生成产物
与当前编译器不一致，而同一工程里另一部分模块被重新编译——正是"产物时好时坏、
重跑一次又好了"的那类现象（实测：同一工程副本内改前端后下一次编译的产物哈希
整体变化，而模块的.vlareg与.h的mtime没变，见p210E_report.md §3.1(A)）。

本模块给出编译器指纹：CACHE_VERSION（缓存格式版本）+ violac/src下全部.py源文件的
(相对路径, 大小, 修改时间)摘要 + 编译期配置型环境变量（见_conf_env_digest）。指纹
写进模块的注册记录（.vlareg，见backend.symbol.flush_module_record），跳过判定时
比对（见backend.compiler_vm.CompilerVM._check_skip）：**不一致即不跳过**，该模块
真正重新编译一次，产物随当前编译器更新，同时把新指纹写回记录。

指纹每进程只计算一次并缓存（编译期间同一进程内必然一致）；旧格式记录（没有
指纹行）一律视为不匹配——由改动前的编译器写下的产物因此会重编译一次，向后兼容。
"""
import hashlib
import os
import threading
from typing import Optional

from .file_marks import CACHE_VERSION, CACHE_DIR, CACHE_VERSION_FILENAME

# 注册记录中指纹行的前缀（形如"V|<指纹>"）。symbol._read_module_record只认
# T|/F|/C|开头的行，未知行原样跳过，故该行的加入不影响记录的既有语义。
FINGERPRINT_LINE_PREFIX: str = "V|"

# 编译器源码根目录（violac/src）：本文件在violac/src/utils下
_COMPILER_SRC_ROOT: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 每进程只算一次的指纹（None表示尚未计算）
_FINGERPRINT_CACHE: Optional[str] = None


def _source_digest() -> str:
    """计算编译器源码目录（violac/src）下全部.py文件的内容摘要。

    对每个文件摘要实际字节内容，而不依赖mtime/size：相同长度、相同时间戳下的
    快速改写也必须使旧编译产物失效（.ai_changes/0.1/271·D2）。__pycache__下的.pyc
    不参与（它们每次运行时都会变化，且不是源码）。
    :return: 十六进制摘要。
    """
    entries: list[tuple[str, str]] = []
    for root, dirs, files in os.walk(_COMPILER_SRC_ROOT):
        # 不遍历字节码/版本控制目录：其中没有编译器源码
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in files:
            if not name.endswith(".py"):
                continue
            path: str = os.path.join(root, name)
            try:
                with open(path, "rb") as source:
                    digest: str = hashlib.sha256(source.read()).hexdigest()
            except OSError:
                continue
            rel: str = os.path.relpath(path, _COMPILER_SRC_ROOT)
            entries.append((rel, digest))
    entries.sort()
    return hashlib.sha256("\n".join(f"{rel}|{digest}" for rel, digest in entries)
                          .encode("utf-8")).hexdigest()


# 参与指纹的"编译期配置型"环境变量（见.ai_changes/0.1/46二.1的答复"考虑允许配置"）：
# 这些变量影响生成产物的内容，改动它们必须让旧产物失效，否则增量编译会把按旧
# 设置生成的产物判为"已是最新"（VIOLA_MAX_SELF_NESTING_DEPTH决定自嵌套泛型
# 自动展开到第几层，直接改变生成C里的实例集合）。
# 这里按**原始文本**参与摘要（不做解析）：解析规则只认正整数，未设置/空串与
# 非法取值在编译器里都按默认值处理，指纹随之共用同一取值，行为一致。
_CONF_ENV_VARS: tuple[str, ...] = ("VIOLA_MAX_SELF_NESTING_DEPTH",)


def _conf_env_digest() -> str:
    """获取参与指纹的配置型环境变量的当前取值文本（见_CONF_ENV_VARS）。"""
    return "\n".join(f"{name}={os.environ.get(name, '')}" for name in _CONF_ENV_VARS)


def get_compiler_fingerprint() -> str:
    """获取当前编译器的指纹（每进程计算一次并缓存）。

    同一进程内多次调用必然得到同一个值：编译过程中即使有人改了编译器源码，
    本次编译的产物与判据也按同一个指纹处理（下次编译才会发现变化）。
    :return: 指纹字符串（缓存格式版本 + 源码摘要 + 配置型环境变量）。
    """
    global _FINGERPRINT_CACHE
    if _FINGERPRINT_CACHE is None:
        _FINGERPRINT_CACHE = f"{CACHE_VERSION}+{_source_digest()}+{_conf_env_digest()}"
    return _FINGERPRINT_CACHE


def reset_compiler_fingerprint_cache() -> None:
    """丢弃进程内缓存的指纹（仅供测试使用；编译流程不需要调用）。"""
    global _FINGERPRINT_CACHE
    _FINGERPRINT_CACHE = None


def record_fingerprint(record_path: str) -> Optional[str]:
    """读取模块注册记录（.vlareg）里写下的编译器指纹。

    记录缺失/不可读/没有指纹行（改动前的编译器写下的旧格式）时返回None——
    调用方据此判定"该产物不是当前编译器写的"，不跳过该模块。
    :param record_path: 注册记录文件路径（含.vlareg后缀）。
    :return: 记录中的指纹；没有时返回None。
    """
    try:
        with open(record_path, "r", encoding="utf-8", errors="replace") as file:
            for line in file:
                if line.startswith(FINGERPRINT_LINE_PREFIX):
                    return line[len(FINGERPRINT_LINE_PREFIX):].strip()
    except (OSError, ValueError):
        # 记录在读的一瞬间被删除/尚未写出（见utils.cache_io的说明）：
        # 按"没有指纹"处理，保守地重新编译一次
        return None
    return None


def record_matches_current_compiler(record_path: str) -> bool:
    """该模块的注册记录里的指纹是否与当前编译器一致（不一致即不得跳过）。

    :param record_path: 注册记录文件路径（含.vlareg后缀）。
    :return: 一致时返回True。
    """
    stored: Optional[str] = record_fingerprint(record_path)
    return stored is not None and stored == get_compiler_fingerprint()


def fingerprint_line() -> str:
    """当前编译器指纹对应的注册记录行（写进.vlareg）。"""
    return f"{FINGERPRINT_LINE_PREFIX}{get_compiler_fingerprint()}"


# ─────────────────────────────────────────────────────────────────────────────
# 依赖源文件状态：让"缓存可否跳过"的判据感知被导入模块的变化
# （时间戳见.ai_changes/0.1/247五·D1，内容摘要见.ai_changes/0.1/271·D2）。
#
# 背景：增量编译的每个跳过点原先只比较"本模块缓存 vs 本模块源文件"。被导入模块
# 的声明面变化（函数返回槽位/类型、参数个数、可见性、类字段、枚举项等）不会改变
# 导入方的源文件，于是导入方的记号/符号表/命令流缓存仍被判为最新：
#   · 入口源文件未变时沿用旧导入声明，静默接受本应报错的调用（可见性收紧、返回
#     类型变化），或在C阶段才暴露类型不匹配；
#   · 入口源文件同时变化时，被跳过的中间模块缓存里的旧声明副本会与新声明一起被
#     重放，报"Function/Symbol ... already exists."。
# 保守判据：**只要工作区（或VIOLA_HOME中的运行库）里任何一个.vla源文件变化，
# 所有模块的缓存都按过期处理**。D|内容摘要写入每个模块注册记录，复用各阶段缓存前
# 都会校验；mtime比较仍保留作快速拒绝。宁可多编，不可陈旧——依赖声明变化会让导入方
# 重新解析/编译，增量结果与全量构建一致。
#
# 每个根目录集合的内容摘要每进程计算一次，编译期间文件系统视为不变（与
# get_compiler_fingerprint同口径）。只有缓存目录下已有编译器启动时写下的
# $cache_version标记文件才应用此判据，单元测试伪造缓存路径不受影响。
# ─────────────────────────────────────────────────────────────────────────────

# 依赖时间戳按"根目录集合"缓存（每进程一次）
_DEPENDENCY_STAMP_CACHE: dict[tuple[str, ...], float] = {}
# 依赖源内容摘要按"根目录集合"缓存（每进程一次）。与mtime stamp并存：前者捕获
# 时间戳精度内的改写，后者保留现有的快速过期判据。
_DEPENDENCY_FINGERPRINT_CACHE: dict[tuple[str, ...], str] = {}
_DEPENDENCY_FINGERPRINT_LOCK: threading.Lock = threading.Lock()
TEST_DEPENDENCY_FINGERPRINT_ENV: str = "VIOLA_TEST_DEPENDENCY_FINGERPRINT"

# 外部模块（工作区之外、经VIOLA_HOME导入）的缓存目录名（见file_marks.get_cache_path）
_EXTERNAL_CACHE_DIR: str = "__external__"

# 遍历源文件时剪枝的目录：缓存、日志、字节码与版本控制目录里没有.vla源文件
_WALK_PRUNED_DIRS: frozenset[str] = frozenset((CACHE_DIR, "__log__", "__pycache__", ".git"))


def _locate_cache_workspace(cache_path: str) -> Optional[tuple[str, bool]]:
    """从缓存路径定位（工作区根目录，是否外部模块缓存）。

    缓存路径的形如`<工作区>/__viola_cache__/<相对路径>`；工作区之外的模块落在
    `<工作区>/__viola_cache__/__external__/<哈希>$<文件名>`（见file_marks.get_cache_path）。
    路径里没有`__viola_cache__`段（单元测试的伪造路径）时返回None。
    :param cache_path: 缓存文件路径（可含后缀）。
    :return: (工作区绝对路径, 是否外部模块)；无法识别时None。
    """
    path: str = os.path.dirname(os.path.abspath(cache_path))
    while path and os.path.basename(path) != CACHE_DIR:
        parent: str = os.path.dirname(path)
        if parent == path:
            return None
        path = parent
    if os.path.basename(path) != CACHE_DIR:
        return None
    # 工作区就是盘符根/文件系统根（极罕见）时dirname给出"\\"/"/"，仍可作为根
    workspace: str = os.path.dirname(path) or os.sep
    rel: str = os.path.relpath(os.path.abspath(cache_path), path)
    external: bool = rel.split(os.sep)[0] == _EXTERNAL_CACHE_DIR
    return workspace, external


def _library_roots() -> list[str]:
    """VIOLA_HOME里的模块根目录（与编译器导入查找同一拆分口径）。"""
    value: str = os.environ.get("VIOLA_HOME", "")
    return [item.strip() for item in value.split(";" if os.name == "nt" else ":") if item.strip()]


def _normalized_source_roots(roots: list[str]) -> tuple[str, ...]:
    """标准化并去重依赖源根目录，使跨调用的摘要缓存键稳定。"""
    return tuple(dict.fromkeys(os.path.normcase(os.path.abspath(root)) for root in roots))


def _source_tree_fingerprint(roots: list[str]) -> str:
    """对根目录下全部.vla源文件的路径和内容计算摘要。

    依赖mtime的判据无法发现“同一时间戳内改写”；模块注册记录保存本摘要，
    所有阶段在复用缓存前校验它。遍历规则与dependency_source_stamp相同。
    """
    key: tuple[str, ...] = _normalized_source_roots(roots)
    with _DEPENDENCY_FINGERPRINT_LOCK:
        cached: Optional[str] = _DEPENDENCY_FINGERPRINT_CACHE.get(key)
    if cached is not None:
        return cached

    entries: list[str] = []
    for root in key:
        if not os.path.isdir(root):
            entries.append(f"{root}|<missing-root>")
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [name for name in dirnames if name not in _WALK_PRUNED_DIRS]
            for name in filenames:
                if not name.endswith(".vla"):
                    continue
                path: str = os.path.join(dirpath, name)
                rel: str = os.path.relpath(path, root)
                try:
                    with open(path, "rb") as source:
                        content_digest: str = hashlib.sha256(source.read()).hexdigest()
                except OSError:
                    # 读不到的文件也必须参与摘要，避免权限/删除竞态下误认为源集合未变。
                    content_digest = "<unreadable>"
                entries.append(f"{root}|{rel}|{content_digest}")
    entries.sort()
    result: str = hashlib.sha256("\n".join(entries).encode("utf-8")).hexdigest()
    with _DEPENDENCY_FINGERPRINT_LOCK:
        # 编译期间文件系统视为不变；setdefault使并发首算时各线程最终沿用同一值。
        result = _DEPENDENCY_FINGERPRINT_CACHE.setdefault(key, result)
    return result


def source_tree_fingerprint(roots: list[str]) -> str:
    """Public wrapper for test runners that compile a frozen source snapshot in shards."""
    return _source_tree_fingerprint(roots)


def _max_source_mtime(roots: list[str]) -> float:
    """这些根目录下全部.vla源文件的最新修改时间（每进程按根目录集合缓存）。

    这是快速过期判据，仍只stat；D|内容摘要负责捕获同时间戳改写。
    :param roots: 根目录列表（工作区、VIOLA_HOME项）。
    :return: 最新mtime；没有源文件时0.0。
    """
    # 去重：VIOLA_HOME里可能包含工作区本身（重复遍历没有意义）
    unique_roots: tuple[str, ...] = _normalized_source_roots(roots)
    key: tuple[str, ...] = tuple(unique_roots)
    cached: Optional[float] = _DEPENDENCY_STAMP_CACHE.get(key)
    if cached is not None:
        return cached
    newest: float = 0.0
    for root in unique_roots:
        if not os.path.isdir(root):
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [name for name in dirnames if name not in _WALK_PRUNED_DIRS]
            for name in filenames:
                if not name.endswith(".vla"):
                    continue
                try:
                    info: os.stat_result = os.stat(os.path.join(dirpath, name))
                except OSError:
                    # 遍历期间被删除/不可读的文件不参与（保守起见不因此阻断编译）
                    continue
                if info.st_mtime > newest:
                    newest = info.st_mtime
    _DEPENDENCY_STAMP_CACHE[key] = newest
    return newest


def dependency_source_stamp(cache_path: str) -> float:
    """缓存所在模块的"依赖源文件时间戳"（见本节说明）。

    工作区模块：工作区 + VIOLA_HOME 下全部.vla的最新mtime；外部（运行库）模块：
    VIOLA_HOME 下全部.vla的最新mtime。失败判定：缓存路径不在真实增量工作区
    （没有`$cache_version`标记文件）时返回0.0，即不改变原有判据。
    :param cache_path: 缓存文件路径（可含后缀）。
    :return: 时间戳（秒）；不适用时0.0。
    """
    located: Optional[tuple[str, bool]] = _locate_cache_workspace(cache_path)
    if located is None:
        return 0.0
    workspace, external = located
    version_path: str = os.path.join(workspace, CACHE_DIR, CACHE_VERSION_FILENAME)
    if not os.path.isfile(version_path):
        return 0.0
    library_roots: list[str] = _library_roots()
    if external:
        return _max_source_mtime(library_roots)
    return _max_source_mtime([workspace] + library_roots)


DEPENDENCY_FINGERPRINT_LINE_PREFIX: str = "D|"
CACHE_DEPENDENCY_FINGERPRINT_POSTFIX: str = ".vlasrc"


def dependency_source_fingerprint(cache_path: str) -> Optional[str]:
    """取该缓存对应工作区/运行库源文件集合的内容摘要。

    路径不在可识别的工作区缓存目录中时返回None（单元测试伪造缓存路径不受影响）。
    """
    # The whole/negative test runners compile a frozen source snapshot across many child
    # processes. They compute its content digest once in the parent and pass this internal
    # override to avoid rescanning hundreds of unrelated fixtures per child.
    override: str = os.environ.get(TEST_DEPENDENCY_FINGERPRINT_ENV, "")
    if len(override) == 64:
        try:
            int(override, 16)
            return override
        except ValueError:
            pass
    located: Optional[tuple[str, bool]] = _locate_cache_workspace(cache_path)
    if located is None:
        return None
    workspace, external = located
    roots: list[str] = _library_roots() if external else [workspace] + _library_roots()
    return _source_tree_fingerprint(roots)


def dependency_fingerprint_line(cache_path: str) -> Optional[str]:
    """返回写入模块注册记录的依赖源内容摘要行。"""
    fingerprint: Optional[str] = dependency_source_fingerprint(cache_path)
    if fingerprint is None:
        return None
    return f"{DEPENDENCY_FINGERPRINT_LINE_PREFIX}{fingerprint}"


def write_cache_dependency_fingerprint(cache_file_path: str) -> bool:
    """Store the dependency digest beside one stage cache after it has been written."""
    fingerprint: Optional[str] = dependency_source_fingerprint(cache_file_path)
    if fingerprint is None:
        return False
    # Import lazily: cache_io intentionally does not depend on compiler fingerprints.
    from .cache_io import write_text_atomic_resilient
    return write_text_atomic_resilient(
        cache_file_path + CACHE_DEPENDENCY_FINGERPRINT_POSTFIX, fingerprint + "\n")


def record_matches_dependency_sources(record_path: str, cache_path: str) -> bool:
    """模块注册记录是否仍对应当前全部依赖.vla文件的内容。

    旧记录没有D|行时拒绝复用；无法识别的伪造缓存路径则保持旧行为。
    """
    current: Optional[str] = dependency_source_fingerprint(cache_path)
    if current is None:
        return True
    try:
        with open(record_path, "r", encoding="utf-8", errors="replace") as record:
            for line in record:
                if line.startswith(DEPENDENCY_FINGERPRINT_LINE_PREFIX):
                    stored: str = line[len(DEPENDENCY_FINGERPRINT_LINE_PREFIX):].strip()
                    return stored == current
    except (OSError, ValueError):
        return False
    return False


def cache_matches_dependency_sources(cache_path: str) -> bool:
    """判断单个中间缓存是否匹配当前源树（每阶段有独立摘要旁文件）。"""
    located: Optional[tuple[str, bool]] = _locate_cache_workspace(cache_path)
    if located is None:
        return True
    workspace, _ = located
    version_path: str = os.path.join(workspace, CACHE_DIR, CACHE_VERSION_FILENAME)
    if not os.path.isfile(version_path):
        return True
    current: Optional[str] = dependency_source_fingerprint(cache_path)
    if current is None:
        return True
    fingerprint_path: str = cache_path + CACHE_DEPENDENCY_FINGERPRINT_POSTFIX
    try:
        with open(fingerprint_path, "r", encoding="ascii") as fingerprint:
            stored: str = fingerprint.read().strip()
    except (OSError, UnicodeError, ValueError):
        return False
    return stored == current


def reset_dependency_stamp_cache() -> None:
    """丢弃进程内缓存的依赖源文件时间戳（仅供测试使用）。"""
    _DEPENDENCY_STAMP_CACHE.clear()
    with _DEPENDENCY_FINGERPRINT_LOCK:
        _DEPENDENCY_FINGERPRINT_CACHE.clear()
