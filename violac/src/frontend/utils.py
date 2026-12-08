# -*- coding: utf-8 -*-
from utils import COMPILER_PARAMS, SourceInfo, VIOLA_INIT, Token
from utils.file_marks import COMMAND_POSTFIX, GLOBAL_COMMAND_POSTFIX, SYMBOL_TABLE_POSTFIX, EXPR_TOKENS_POSTFIX, IMPORTS_POSTFIX
from utils.cache_io import read_bytes_or_none, read_lines_or_none, read_lines_complete_or_none, \
    read_text_or_none, note_cache_rebuild_attempt, write_bytes_atomic, write_text_atomic_resilient
from utils.compiler_fingerprint import write_cache_dependency_fingerprint
from utils.import_cache import parse_import_cache, serialize_import_cache

from abc import ABC, abstractmethod
import os
from typing import Callable, Optional


# ---------------------------------------------------------------------------
# 解析嵌套深度（见.ai_changes/0.1/212二.6：210.txt二.5 / 211-196.txt一.13）
#
# 前端用递归下降解析，括号嵌套与语句块嵌套都按"每层一次递归"消耗Python栈。
# 默认的sys.setrecursionlimit(1000)下只能编过12层括号（第13层起Python抛
# RecursionError：进程级异常、不带源位置，用户看到的是编译器自己的堆栈），
# 语句块同理（约160层）。入口（main.py）因此抬高递归上限，本模块给出上限值、
# 每层帧数与"超限时报用户级错误"的两个装饰器。
# ---------------------------------------------------------------------------

# 表达式的最大嵌套层数（括号、实参列表、下标、对象更新）。每层括号实测消耗72个
# Python栈帧（测量脚本见whole_test/scratch_projects/p212fe_nest/measure_frames.py）；
# 超限输入的解析代价是O(层数²)（1000层括号实测：纯解析1分钟左右、全流程2~2.5分钟，
# 见whole_test/scratch_fe213）——故上限取1000，把"千层以上"变成带源位置的编译
# 错误，给极端输入的编译时间一个上界（见.ai_changes/0.1/213二.1，原为2000层）。这个
# 上限只受Python栈约束——表达式递归不经过C层，抬高递归上限即可容纳
# （见required_recursion_limit）。
# 但**并非所有表达式形状都不撞C工具链的括号预算**（214轮实测，脚本与取证见
# whole_test/scratch_fe214）：实参列表、数组/元组字面量、下标三种形状在300层时
# 产物C的括号深度仍恒为7（与空程序相同），即代码生成把它们展平成顺序语句；而
# **圆括号分组会被原样生成到C里**（`viola$lang$string$_int32ToString$_0((((…(1)…))))`），
# 产物C的括号深度=层数+3——实测255层圆括号能走完全流程（并打印出结果）、256层在
# C编译阶段被拒（`fatal error: bracket nesting level exceeded maximum of 256`；
# 括号这一侧的预算是独立的256层：纯C探针256层圆括号通过、257层被拒，本探针的产物
# 因为在toString实参里，比纯括号多一两层，故早一层翻面）。
# 即圆括号分组的**全流程**上限约255层，比本常量低得多、且报错来自C编译器而非本
# 编译器：本轮只记录、未处理（见.ai_changes/0.1/214二.4的答复范围与任务4的实测表）。
# 另外，**写产物阶段的C栈**（与Python递归上限无关，见下）目前在本常量所允许的深度
# 内就会崩：深嵌套表达式在写产物时经三个`map`/生成器/`filter`下降点，214轮实测约
# 900层可、1000层崩（`RecursionError: Stack overflow (used 2912 kB)`，无源位置），
# 即"1000层"这一承诺对含深括号/深实参链的输入实际不可兑现（取证与调用栈见
# whole_test/scratch_fe214/log_paren1000_v.txt、log_call1000_v.txt、log_tuple1001-196.txt）：
# 本轮只记录、未处理（backend侧的三处见随后报告的任务5清单）。
MAX_NESTING_DEPTH: int = 1000

# 语句块（花括号块）的最大嵌套层数，**从文件级作用域算起**（见.ai_changes/0.1/214二.13
# 的答复）：文件级本身是第1层，函数体自身也计一层（函数体内部仍然可以有函数体，
# 即闭包），故文件级的一个函数体内最多可写MAX_BLOCK_NESTING_DEPTH-1层嵌套块
# （250层上限对应249层块）。超过它的输入由count_nesting按层报出带源位置的编译错误。
# 上限取250的依据在**C工具链**这一侧（214轮实测，脚本与取证见
# whole_test/scratch_fe214，括号深度统计见其中的brace_depth.py）：生成的C里嵌套块
# 是嵌套的`do { ... } while(0);`，每层块让产物C的**语句块嵌套**加深一层（实测
# 括号深度D(N)=N+5，N为函数体内的块层数），而clang（zig cc的内核）默认
# -fbracket-depth=256，撞上报
# `fatal error: bracket nesting level exceeded maximum of 256`。
# 该256的预算对**语句块嵌套**与**表达式括号嵌套**是各一份、互不叠加的（214轮用纯C
# 探针实测，见scratch_fe214/cprobe：纯语句块255层通过、256层被拒；纯圆括号256层
# 通过、257层被拒；而250层块里再套200层圆括号仍能编过）。因此块层数的余量只需在
# 块这一侧留。同一探针工程只变块层数、C编译参数用默认值，实测：
#   从文件级算254层（函数体内253层块）：全流程通过（含运行，程序打印出结果）；
#   从文件级算255层（函数体内254层块）：C编译阶段被拒（即上述fatal error）。
# 即clang的256层预算下，代码生成给每层块额外叠加约2层花括号（函数体、作用域块、
# 静态字面量的初始化器），故端到端比"纯C语句块255"更早一层翻面。取250层——比
# "能编过"的那侧低4层，为产物形状的后续变化留出余量。
# 历史上本常量取500，其依据是**写产物阶段经C层的C栈预算**（CPython 3.14对C栈的
# 软上限约2912kB、每层约3.6kB，故800层崩、600层可编过，见.ai_changes/0.1/212二.6）。
# 212.txt二.8把那一类下降改成显式栈后该瓶颈抬到约2000层（见.ai_changes/0.1/213一.13；
# 214轮实测：仍有约900~1000层就崩的下降点，见上面MAX_NESTING_DEPTH的说明），
# 于是**C工具链的括号深度成了最低的那条线**：500层对用户是不可兑现的承诺（用户先
# 撞上的是C编译器的报错，不是本语言的诊断）。本轮按.ai_changes/0.1/214二.4的答复
# （取(a)：把常量降到与C工具链一致）降到250层，不给C编译阶段补-fbracket-depth
# （见214二.21的答复：253层通常足够）。
# 两套阈值**有意分开**（见.ai_changes/0.1/213二.1的答复"维持分开"）：表达式的瓶颈
# 是前端的Python栈（抬高递归上限就能容纳，故可以取得更高；圆括号分组是例外，
# 它同样撞C工具链的括号预算，见MAX_NESTING_DEPTH的说明），语句块的瓶颈在本编译器
# 之外（C工具链的括号预算，我们改不了）。改其中一个不需要动另一个。
MAX_BLOCK_NESTING_DEPTH: int = 250

# 每层嵌套消耗的Python栈帧数（实测值：括号72、语句块6，取证见上）。
# 213轮以"二分最小recursionlimit"在100层与200层括号之间重测得到73.00帧/层
# （见whole_test/scratch_fe213/measure_limit.py）：本值偏小1帧/层，1000层即少算
# 约1000帧，由下面的NESTING_FRAME_HEADROOM吸收（余量因此是39000帧而不是40000帧）。
FRAMES_PER_NESTING_LEVEL: int = 72

# 栈帧余量：同一根Python栈上除解析阶梯外还要跑解析结果写出、后端收集等
NESTING_FRAME_HEADROOM: int = 40000


def required_recursion_limit() -> int:
    """返回编译器需要的sys.setrecursionlimit值（见.ai_changes/0.1/212二.6）。

    按"最耗栈的括号嵌套"估算：MAX_NESTING_DEPTH层×每层帧数+余量。
    入口（main.py）按它抬高上限，使深度上限内（MAX_NESTING_DEPTH以内）
    的输入不会先撞上Python的RecursionError，而由count_nesting报出
    带源位置的编译错误。

    表达式上限降到1000（见.ai_changes/0.1/213二.1）后本值随之从184000降到
    112000。实测依据（whole_test/scratch_fe213/measure_limit.py）：每层73.00帧
    （100层/200层二分），外推上限内最耗栈的1000层括号需约73084帧；给112000时
    1000层解析成功（同一台机上60~90秒，随负载浮动），只给1000×72=72000帧时失败
    ——即"72帧/层"略偏小，差值由余量吸收。余量因此是39000帧左右，不可再削。
    """
    return MAX_NESTING_DEPTH * FRAMES_PER_NESTING_LEVEL + NESTING_FRAME_HEADROOM


def _too_deep_message(limit: int) -> str:
    """按给定的层数上限拼出报错正文。

    层数由调用方传常量（count_nesting(MAX_NESTING_DEPTH) / (MAX_BLOCK_NESTING_DEPTH)），
    正文里的数字一律由它插值——改常量不必改文案。
    """
    return (f"Nesting is too deep: the compiler supports at most {limit} levels of "
            f"nested brackets or blocks. Split the expression or the block into "
            f"several statements.")


# 按表达式上限插值好的报错正文，供**迭代式**扫描自行报错用（见.ai_changes/0.1/215二.5）。
# count_nesting装饰器只能统计"每层嵌套恰好经过一次递归"的解析阶梯：类型语法的
# 各层嵌套（`(T,T)`/`::<...>`/`[]`）由同一个循环顺序消费、不进递归，装饰器加在
# 那个方法上只会按"调用次数"计数，同一层的兄弟（`(int,int,...)`的多个元素、
# 逐个`[]`后缀）互不累计、永远到不了上限。故这些扫描点把"本层相对当前解析阶梯
# 深度的额外层数"加上 self._nesting_depth 后自行与MAX_NESTING_DEPTH比较，超限时
# 用本常量报错——文案与count_nesting报出的逐字一致。
NESTING_TOO_DEEP_MESSAGE: str = _too_deep_message(MAX_NESTING_DEPTH)


def nesting_entry(parse_func: Callable) -> Callable:
    """装饰器：解析入口的收尾（见.ai_changes/0.1/212二.6）。

    进入时把实例上的嵌套计数（count_nesting用）清零，使计数不跨表达式/跨文件累积
    （解析器实例在任务间复用）。

    这里原先还有一条"捕获RecursionError、转成带源位置的编译错误"的兜底分支，
    本轮按.ai_changes/0.1/213二.14的答复删除。它针对的是"不增嵌套层级却递归"的写法
    （右结合的`**`链，每多一个操作符只多压约2.00帧，不像括号那样每层重走整条
    优先级阶梯），而实测该分支不可达：撞上112000帧的递归上限需要约5.6万个`**`，
    而解析代价是O(操作符²)（两轮实测：500个1.5~1.9秒、1000个7~10秒、
    2000个26~30秒），5.6万个按O(操作符²)外推要数小时（本轮外推6.5小时）
    （见whole_test/scratch_fe213/measure_limit.py的pow节）。
    保留它只增加一段无人能测到的代码。
    """
    def wrapper(self, *args, **kwargs):
        self._nesting_depth = 0
        return parse_func(self, *args, **kwargs)
    return wrapper


def count_nesting(limit: int) -> Callable:
    """装饰器工厂：按层统计解析阶梯的嵌套深度，超过limit时报错（见.ai_changes/0.1/212二.6）。

    加在"每层嵌套恰好经过一次"的解析方法上（表达式的三种括号表达式、语句块），
    超限时调用_raise报出带源位置的编译错误并返回None——该返回值与"解析失败"的
    既有约定一致，调用方（以及整个解析入口）据此中止本次解析，不会拿着残缺的
    结果继续往后端走。计数在try/finally里恢复，中途报错也不会留在非零值上。

    上限按用途分开传：表达式取MAX_NESTING_DEPTH、语句块取
    MAX_BLOCK_NESTING_DEPTH（两者的瓶颈不同，见这两个常量的说明）。

    :param limit: 本次计数的层数上限。
    """
    message: str = _too_deep_message(limit)

    def decorator(parse_func: Callable) -> Callable:
        def wrapper(self, *args, **kwargs):
            self._nesting_depth += 1
            try:
                if self._nesting_depth > limit:
                    self._raise(message)
                    return None
                return parse_func(self, *args, **kwargs)
            finally:
                self._nesting_depth -= 1
        return wrapper
    return decorator


class CacheContentError(Exception):
    """缓存文件内容不完整/不是本格式（见.ai_changes/0.1/211五.16）。

    读者据它把"内容不可用"与"文件缺失"一并归为"缓存未命中"，退化为重建
    （见ParsingResult.try_read与global_parser.parse_from_file）。
    """


class StateNode:
    """
    有限状态机中的状态结点，包含状态转移表和输出。
    """

    def __init__(self) -> None:
        """
        初始化状态结点。
        """
        self._output: Optional[str] = None
        self._transfers: dict[str, "StateNode"] = {}

    def add_transfer(self, token_type: str, next_state: "StateNode") -> None:
        """
        添加状态转移。
        :param token_type: 触发的记号类型。
        :param next_state: 下一状态结点。
        """
        self._transfers[token_type] = next_state

    @property
    def output(self) -> Optional[str]:
        """
        获取状态输出。
        """
        return self._output

    def set_output(self, output: str) -> None:
        """
        设置状态输出。
        :param output: 输出字符串。
        """
        self._output = output

    def transfer(self, token: Token) -> Optional["StateNode"]:
        """
        根据记号进行状态转移。
        :param token: 输入记号。
        :return: 转移后的状态结点，若无匹配则返回None。
        """
        for t in token.type:
            if t in self._transfers:
                return self._transfers[t]
        return None


class FSM(ABC):
    """
    有限状态机基类，提供状态转移和重置功能。
    """

    def __init__(self) -> None:
        """
        初始化有限状态机。
        """
        self._start: StateNode = self._set_states_list()
        self._current: StateNode = self._start

    @property
    def output(self) -> Optional[str]:
        """
        获取当前状态的输出。
        """
        return self._current.output

    def reset(self) -> None:
        """
        重置状态机到起始状态。
        """
        self._current = self._start

    def transfer(self, token: Token) -> Optional[StateNode]:
        """
        根据记号进行状态转移。
        :param token: 输入记号。
        :return: 转移后的状态结点。
        """
        return self._current.transfer(token)

    @abstractmethod
    def _set_states_list(self) -> StateNode:
        """
        设置状态列表（抽象方法，由子类实现）。
        :return: 起始状态结点。
        """
        pass


class ParserGenericTable:
    """
    泛型参数表，记录类型名称与其泛型参数数量的映射关系。
    """

    def __contains__(self, item: str) -> bool:
        return item in self._table

    def __init__(self) -> None:
        """
        初始化泛型参数表。
        """
        self._table: dict[str, list[str]] = {}

    def add(self, name: str, params: list[str]) -> None:
        """
        添加泛型类型及其参数数量。
        :param name: 类型名称。
        :param params: 泛型参数数量。
        """
        self._table[name] = params

    def dump(self) -> str:
        """
        序列化泛型参数表为字符串。
        """
        return "\n".join(f"{name} {' '.join(params_num)}" for name, params_num in self._table.items())

    def get_params(self, name: str) -> list[str]:
        """
        获取指定类型的泛型参数数量。
        :param name: 类型名称。
        """
        return self._table[name]

    def remove(self, name: str) -> None:
        """
        移除指定名称的泛型参数记录。

        模块级本地声明覆盖同名导入时（见.ai_changes/0.1/53二.2的答复），导入时
        登记的泛型形参表不能残留：本地声明若是非泛型类型/函数，残留的表会让
        使用处仍按泛型调用解析。
        :param name: 类型名称。
        """
        self._table.pop(name, None)

    @classmethod
    def load(cls, data: str) -> "ParserGenericTable":
        """
        从字符串加载泛型参数表。
        :param data: 序列化后的数据字符串。
        """
        self = cls()
        for line in data.split("\n"):
            params = line.split()
            self.add(params[0], params[1:])
        return self


class ParsingSlice(str):
    """
    解析切片类，表示一段待解析的表达式及其源代码信息。
    """

    def __init__(self, src_info: SourceInfo, token_list: list[Token], index: int) -> None:
        """
        初始化解析切片。
        :param src_info: 源代码信息。
        :param token_list: 记号列表。
        :param index: 切片索引。
        """
        self._src_info: SourceInfo = src_info.copy()
        self._tokens: list[Token] = token_list
        self._index: int = index

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}({self._src_info}, {self._tokens}, {self._index})"

    def __str__(self) -> str:
        return f"RAW {self._index}"

    @property
    def src_info(self) -> SourceInfo:
        """
        获取源代码信息。
        """
        return self._src_info

    @property
    def tokens(self) -> list[Token]:
        """
        获取记号列表。
        """
        return self._tokens


class TokenStreamIO:
    """
    记号流IO类，提供记号的二进制序列化与反序列化。
    """
    # noinspection PyTypeChecker
    _ENCODING: str = COMPILER_PARAMS["encoding"]

    @staticmethod
    def read(path: str) -> list[Token]:
        """
        从文件读取记号列表。
        :param path: 文件路径。
        :return: 记号列表。
        """
        with open(path, "rb") as f:
            return TokenStreamIO._load_token_list_bytes(f.read())

    @staticmethod
    def try_read(path: str) -> Optional[list[Token]]:
        """读取记号列表缓存；文件缺失或内容不完整时返回None（按缓存未命中处理）。

        读者与写者不共享锁的场合（同一工作区上的并发编译进程、--clear-cache
        正在清空缓存目录）下，文件可能在"检查存在"与"读取"之间消失，或读到
        写了一半的内容：前者抛FileNotFoundError、后者解析出错误的记号序列或
        抛UnicodeDecodeError，两者原先都会以内部错误打断整次编译，控制台只剩
        "[CRITICAL] Critical error occurred. Stop."（见.ai_changes/0.1/211五.16）。
        此处一并按"缓存未命中"处理，由调用方重新词法分析。
        :param path: 文件路径。
        :return: 记号列表；缓存不可用时返回None。
        """
        data: Optional[bytes] = read_bytes_or_none(path)
        if data is None or len(data) < 8 or data[:4] != b"VLAt":
            # 文件缺失，或被清空/截断到连头部都没有：缓存未命中
            return None
        try:
            tokens, rest = TokenStreamIO._load_token_list_bytes_with_rest(data)
        except (CacheContentError, IndexError, ValueError, UnicodeError):
            return None
        if len(rest) != 0:
            # 尾部有多余字节：文件被截断后又被续写、或不是本编译器写下的格式
            return None
        return tokens

    @staticmethod
    def read_lists(path: str) -> list[list[Token]]:
        """
        从文件读取多层记号列表。
        :param path: 文件路径。
        :return: 多层记号列表。
        """
        with open(path, "rb") as f:
            return TokenStreamIO._load_token_lists(f.read())

    @staticmethod
    def try_read_lists(path: str) -> Optional[list[list[Token]]]:
        """读取多层记号列表缓存；文件缺失或内容不完整时返回None（缓存未命中）。

        与try_read同理：读不到或读不全时返回None，由调用方重建该缓存
        （见.ai_changes/0.1/211五.16）。
        :param path: 文件路径。
        :return: 多层记号列表；缓存不可用时返回None。
        """
        data: Optional[bytes] = read_bytes_or_none(path)
        if data is None or len(data) < 8 or data[:4] != b"VLAe":
            return None
        try:
            return TokenStreamIO._load_token_lists(data)
        except (CacheContentError, IndexError, ValueError, UnicodeError):
            return None

    @staticmethod
    def write(path: str, tokens: list[Token]) -> bool:
        """
        将记号列表写入文件。
        :param path: 文件路径。
        :param tokens: 记号列表。
        """
        # 原子写出（写临时文件+改名）：并发读者不会读到写了一半的记号流
        # （见utils.cache_io与.ai_changes/0.1/211五.16）
        return write_bytes_atomic(path, TokenStreamIO._dump_token_list_bytes(tokens))

    @staticmethod
    def write_lists(path: str, token_lists: list[list[Token]]) -> bool:
        """
        将多层记号列表写入文件。
        :param path: 文件路径。
        :param token_lists: 多层记号列表。
        """
        # 原子写出，同write
        return write_bytes_atomic(path, TokenStreamIO._dump_token_lists(token_lists))

    @staticmethod
    def _dump_single_token_bytes(token: Token) -> bytes:
        """
        将单个记号序列化为字节。
        :param token: 记号对象。
        :return: 字节数据。
        """
        text_buffer: bytes = token.text.encode(TokenStreamIO._ENCODING)
        text_length_buffer: bytes = len(text_buffer).to_bytes(4, "little")
        text_head: bytes = b"TEXT"
        start_line, start_col, end_line, end_col = token.src_info.location_tuple
        text_length_buffer += start_line.to_bytes(4, "little") + start_col.to_bytes(4, "little") + end_line.to_bytes(
            4, "little") + end_col.to_bytes(4, "little")
        # 分片收集后一次join：原先在循环里 text += token_type，而bytes不可变，
        # 每次都要把已拼好的整段复制一遍（见.ai_changes/0.1/224二.9）。这里各分片
        # 的先后顺序与原先完全相同，产物逐字节不变。
        parts: list[bytes] = [text_head, text_length_buffer, text_buffer, b"TYPE",
                              len(token.type).to_bytes(2, "little")]
        for t in token.type:
            parts.append(len(t).to_bytes(2, "little"))
            parts.append(t.encode(TokenStreamIO._ENCODING))
        return b"".join(parts)

    @staticmethod
    def _dump_token_list_bytes(tokens: list[Token]) -> bytes:
        """
        将记号列表序列化为字节。
        :param tokens: 记号列表。
        :return: 字节数据。
        """
        # 分片收集后一次join（同上）：原先逐记号 text += 分片，bytes不可变，
        # 每次拼接都要复制已拼好的部分，写出一个含T个记号的列表是O(T²)
        # （见.ai_changes/0.1/224二.9）。字节序列与原先完全相同。
        parts: list[bytes] = [b"VLAt", len(tokens).to_bytes(4, "little")]
        for token in tokens:
            parts.append(TokenStreamIO._dump_single_token_bytes(token))
        return b"".join(parts)

    @staticmethod
    def _dump_token_lists(tokens: list[list[Token]]) -> bytes:
        """
        将多层记号列表序列化为字节。
        :param tokens: 多层记号列表。
        :return: 字节数据。
        """
        data: list[bytes] = [TokenStreamIO._dump_token_list_bytes(token) for token in tokens]
        # 位置表改用前缀和一次扫出：原先第i项要重新求一次data前i段的长度和
        # （sum(map(len, data[:i]))），共O(段数²)（见.ai_changes/0.1/224二.9）。
        # 累加方式给出的是同一串数（第i项＝前i段的长度和），产物逐字节不变。
        pos_list: list[int] = [0]
        position: int = 0
        for segment in data[:-1]:
            position += len(segment)
            pos_list.append(position)
        header: bytes = b"VLAe" + len(pos_list).to_bytes(4, "little")
        pos_buffers: bytes = b"".join([pos.to_bytes(4, "little") for pos in pos_list])
        return header + pos_buffers + b"".join(data)

    @staticmethod
    def _load_single_token_bytes(buffer: bytes, offset: int) -> tuple[Token, int]:
        """
        从字节数据加载单个记号。
        :param buffer: 字节数据缓冲区。
        :param offset: 本记号在缓冲区中的起始偏移。
        :return: 记号对象及其结束后在缓冲区中的偏移。
        """
        # 原先每读一个记号都把"剩余缓冲区"整段切片（buffer = buffer[24 + text_length:]、
        # 类型名循环里又逐项 buffer = buffer[2 + type_length:]）：每次切片都要拷贝
        # O(剩余字节数)，读一个含T个记号的列表就是O(T²)（见.ai_changes/0.1/224二.9：
        # 顶层函数2000个的工程单是这一项就要数分钟）。现在只在读取本记号自身的字段时
        # 切片（长度固定、或等于本记号自身的长度），游标只前进不拷贝剩余缓冲区，
        # 整体降为O(总字节数)；返回的第二个值随之由"剩余缓冲区"改为"新偏移"，
        # 由唯一调用方_load_token_list_bytes_with_rest在末尾一次性切出剩余部分。
        # 截断输入上的行为与原实现一致：越界的切片一样给出空段（而不是IndexError），
        # 由调用方按"剩下0字节"处理（见try_read的rest检查）。
        if len(buffer) - offset < 24:
            # 缓冲区短于一个记号的固定头部：文件写了一半（见try_read）
            raise CacheContentError("truncated token record")
        text_length: int = int.from_bytes(buffer[offset + 4:offset + 8], "little")
        token_location: tuple[int, int, int, int] = (
            int.from_bytes(buffer[offset + 8:offset + 12], "little"), int.from_bytes(buffer[offset + 12:offset + 16], "little"),
            int.from_bytes(buffer[offset + 16:offset + 20], "little"), int.from_bytes(buffer[offset + 20:offset + 24], "little")
        )
        text_buffer: bytes = buffer[offset + 24:offset + 24 + text_length]
        text_data: str = text_buffer.decode(TokenStreamIO._ENCODING)
        offset += 24 + text_length
        type_data: list[str] = []
        type_length: int = int.from_bytes(buffer[offset + 4:offset + 6], "little")
        offset += 6
        for _ in range(type_length):
            type_length: int = int.from_bytes(buffer[offset:offset + 2], "little")
            type_data.append(buffer[offset + 2:offset + 2 + type_length].decode(TokenStreamIO._ENCODING))
            offset += 2 + type_length
        src_info = VIOLA_INIT.copy()
        src_info.set_loc(*token_location)
        return Token(text_data, type_data, src_info), offset

    @staticmethod
    def _load_token_list_bytes(buffer: bytes) -> list[Token]:
        """
        从字节数据加载记号列表。
        :param buffer: 字节数据缓冲区。
        :return: 记号列表。
        """
        return TokenStreamIO._load_token_list_bytes_with_rest(buffer)[0]

    @staticmethod
    def _load_token_list_bytes_with_rest(buffer: bytes) -> tuple[list[Token], bytes]:
        """
        从字节数据加载记号列表，并返回未消费的剩余字节。
        :param buffer: 字节数据缓冲区。
        :return: 记号列表及剩余字节数据。
        """
        if len(buffer) == 0:
            # 空段：写侧为"没有任何表达式"的模块写下的正是空段
            # （见_dump_token_lists：位置表只有一项0，其后没有数据）
            return [], b""
        if len(buffer) < 8 or buffer[:4] != b"VLAt":
            # 头部缺失或不是本格式（文件被清空/写了一半/是别的文件）：
            # 按缓存内容不可用报出，由读侧退化为重建（见try_read）
            raise CacheContentError("invalid token list header")
        tokens: list[Token] = []
        token_count: int = int.from_bytes(buffer[4:8], "little")
        # 游标只前进、不切片：原先这里每读一个记号都要切一次剩余缓冲区（见
        # _load_single_token_bytes的说明），这里配合它改成偏移游标，
        # 末尾只切一次"未消费的剩余字节"（调用方按它判断是否读完了整段）
        offset: int = 8
        for _ in range(token_count):
            token, offset = TokenStreamIO._load_single_token_bytes(buffer, offset)
            tokens.append(token)
        return tokens, buffer[offset:]

    @staticmethod
    def _load_token_lists(buffer: bytes) -> list[list[Token]]:
        """
        从字节数据加载多层记号列表。
        :param buffer: 字节数据缓冲区。
        :return: 多层记号列表。
        """
        if len(buffer) < 8 or buffer[:4] != b"VLAe":
            raise CacheContentError("invalid expression token cache header")
        pos_count: int = int.from_bytes(buffer[4:8], "little")
        if len(buffer) < 8 + pos_count * 4:
            raise CacheContentError("truncated expression token cache")
        buffer = buffer[8:]
        pos_list: list[int] = [int.from_bytes(buffer[4 * i:4 * i + 4], "little") for i in range(pos_count)]
        buffer = buffer[pos_count * 4:]
        # 各段偏移必须非降且不越过数据区：越界说明文件被截断（读到的偏移指向
        # 数据区之外，切片会给出空段，解出的记号序列与写下的不符）
        if any(pos > len(buffer) for pos in pos_list) or \
                any(pos_list[i] > pos_list[i + 1] for i in range(len(pos_list) - 1)):
            raise CacheContentError("inconsistent expression token cache offsets")
        data_list: list[bytes] = [buffer[pos:pos_list[i + 1]] for i, pos in enumerate(pos_list[:-1])] + [buffer[pos_list[-1]:]]
        lists: list[list[Token]] = []
        for data in data_list:
            tokens, rest = TokenStreamIO._load_token_list_bytes_with_rest(data)
            if len(rest) != 0:
                raise CacheContentError("trailing bytes in expression token cache")
            lists.append(tokens)
        return lists


class ParsingResult:
    """
    解析结果类，包含命令、符号表、表达式记号以及来源标记。
    """

    # 命令/符号表/导入表等缓存与中间产物一律按编译器统一的源码编码读写（与
    # Lexer.lex读源码、TokenStreamIO存取记号相同，均为COMPILER_PARAMS["encoding"]）：
    # 这些文件的内容直接来自源码文本（如字符串字面量、符号表中的源码行），
    # 不显式指定encoding时会退化为locale默认编码（简体中文Windows下为GBK），
    # 源码含GBK之外的字符（如"Ä"、emoji）时读写即抛UnicodeEncodeError/
    # UnicodeDecodeError而编译中断（见.ai_changes/0.1/204五）
    _ENCODING: str = COMPILER_PARAMS["encoding"]

    def __init__(self, command: list[str], symbol: list[str], expr_tokens: list[list[Token]], from_global_parser: bool,
                 imports: Optional[dict[str, str]] = None) -> None:
        """
        初始化解析结果对象。
        :param command: 命令列表。
        :param symbol: 符号列表。
        :param expr_tokens: 表达式记号列表。
        :param from_global_parser: 是否来自全局解析器。
        :param imports: 导入映射表（别名限定名 -> 真实限定名）。
        """
        self._command: list[str] = command
        self._symbol: list[str] = symbol
        self._expr_tokens: list[list[Token]] = expr_tokens
        self._from_global_parser: bool = from_global_parser
        self._imports: Optional[dict[str, str]] = imports

    @property
    def command(self) -> list[str]:
        """
        获取命令列表。
        """
        return self._command

    @property
    def expr_tokens(self) -> list[list[Token]]:
        """
        获取表达式记号列表。
        """
        return self._expr_tokens

    @property
    def imports(self) -> Optional[dict[str, str]]:
        """
        获取导入映射表。
        """
        return self._imports

    @classmethod
    def try_read(cls, path: str) -> Optional["ParsingResult"]:
        """读取解析结果缓存；缓存缺失或内容不完整时返回None（按缓存未命中处理）。

        并发编译（同一工作区上多个编译进程、--clear-cache正在清空缓存目录）与
        同进程内的调度都会在"检查存在"与"读取"之间删掉/尚未写出这些缓存文件：
        原先直接open会抛FileNotFoundError，以内部错误打断整次编译、丢掉真正的
        报错正文（见.ai_changes/0.1/211五.16）。调用方（global_parser.parse_from_file、
        expression_parser.parse_expr_to_file）据None退化为重建该模块的解析结果。
        :param path: 文件路径（不含后缀）。
        :return: 解析结果对象；缓存不可用时返回None。
        """
        try:
            return cls.read(path)
        except (OSError, UnicodeError, ValueError, CacheContentError):
            return None

    @classmethod
    def read(cls, path: str) -> "ParsingResult":
        """
        从文件中读取解析结果。
        :param path: 文件路径（不含后缀）。
        :return: 解析结果对象。
        """
        if os.path.exists(path + COMMAND_POSTFIX):
            # 空内容按"不完整"处理（read_lines_complete_or_none）：0字节的命令流
            # 一定是残片，读回空列表会被当作"该模块没有任何命令"静默接受，
            # 模块的声明从产物里消失而编译仍报成功（见utils.cache_io的注释）
            command = read_lines_complete_or_none(path + COMMAND_POSTFIX, ParsingResult._ENCODING)
            if command is None:
                raise FileNotFoundError(path + COMMAND_POSTFIX)
            from_global_parser = False
        else:
            command = read_lines_complete_or_none(path + GLOBAL_COMMAND_POSTFIX, ParsingResult._ENCODING)
            if command is None:
                # 两个命令流都不在（或读不出来、读到空内容）：与FileNotFoundError
                # 同一处理，读侧退化为"缓存未命中"（见try_read）
                raise FileNotFoundError(path + GLOBAL_COMMAND_POSTFIX)
            from_global_parser = True
        symbol = read_lines_or_none(path + SYMBOL_TABLE_POSTFIX, ParsingResult._ENCODING)
        if symbol is None:
            raise FileNotFoundError(path + SYMBOL_TABLE_POSTFIX)
        symbol_text: str = "".join(symbol)
        # 符号表文件的前三行是元数据（源路径、缓存目录、`---`，见write与
        # global_parser._load_symbol）：读侧把这三行剥掉，让内存里的symbol只含条目，
        # 与write"总是补头部"对称。原先读侧不剥、写侧照补，命中缓存后又被写回
        # （global_parser.parse_to_file在缓存命中的路径上调用write），同一个工作区
        # 里连续编译两次起，被编译模块的.vlasymtab就变成"头+头+条目"；导入它的模块
        # 经_load_symbol读这份文件时只剥掉第一个头，残留的头（源路径两行与`---`）
        # 被当成条目内联进导入者的符号表，报出的
        # `Unknown symbol table head: <源路径>`警告没有源位置，用户无从判断哪里出错
        # （见.ai_changes/0.1/222二.5与D2）。剥头判据与_load_symbol保持完全一致：第3行
        # 为`---`才剥，两侧不会对同一份文件给出不同解释；正常首次生成的单头文件
        # 读回后与写出的内容逐字节相同（见.ai_changes/0.1/222二.5的D2）。
        if len(symbol) > 2 and symbol[2].strip() == "---":
            symbol = symbol[3:]
        if from_global_parser:
            expr_tokens = TokenStreamIO.try_read_lists(path + EXPR_TOKENS_POSTFIX)
            if expr_tokens is None:
                raise CacheContentError(f"expression token cache is not available: {path}")
        else:
            expr_tokens = []
        imports: Optional[dict[str, str]] = None
        imports_path: str = path + IMPORTS_POSTFIX
        if from_global_parser and not os.path.exists(imports_path):
            # 全局解析结果总会写入导入表（空表也会写成零字节文件）。
            # 缺失时不能把None交给ExpressionParser并退化成空映射，否则带RAW表达式
            # 的缓存可能报"Module X is not imported"或错误改写名字；按缓存未命中重建。
            raise FileNotFoundError(imports_path)
        if os.path.exists(imports_path):
            imports_text: Optional[str] = read_text_or_none(imports_path, ParsingResult._ENCODING)
            imports = None if imports_text is None else parse_import_cache(imports_text, symbol_text)
            if imports is None:
                raise FileNotFoundError(imports_path)
        return cls(command, symbol, expr_tokens, from_global_parser, imports)

    @property
    def symbol(self) -> list[str]:
        """
        获取符号列表。
        """
        return self._symbol

    def write(self, path: str, src_path: str = "", workspace: str = "") -> None:
        """
        将解析结果写入文件。
        :param path: 文件路径（不含后缀）。
        :param src_path: 源文件路径（写入符号表元数据，便于还原模块命名空间）。
        :param workspace: 工作区路径。
        """
        # 命令流原子写出（见utils.cache_io与.ai_changes/0.1/211五.16）：写出的是
        # 临时文件、改名后才可见，并发读者（同工作区上的另一个编译进程、
        # 表达式解析器）不会读到写了一半的命令流。文本内容与逐行write完全相同
        command_text: list[str] = []
        for cmd in self._command:
            text: str = str(cmd) if not isinstance(cmd, str) else cmd
            command_text.append(text)
            if not (isinstance(cmd, str) and text.endswith('\n')):
                command_text.append('\n')
        command_path: str = path + (
            GLOBAL_COMMAND_POSTFIX if self._from_global_parser else COMMAND_POSTFIX)
        if write_text_atomic_resilient(command_path, "".join(command_text)):
            write_cache_dependency_fingerprint(command_path)
        # 符号表原子写出：并发读取该缓存时不会读到写了一半的内容
        # （见.ai_changes/0.1/128与file_marks.write_text_atomic）
        symbol_text: list[str] = [(src_path if src_path != "" else path) + "\n",
                                  (workspace if workspace != "" else os.path.dirname(path)) + "\n", "---\n"]
        for sym in self._symbol:
            s = str(sym) if not isinstance(sym, str) else sym
            symbol_text.append(s)
            if not s.endswith('\n'):
                symbol_text.append('\n')
        symbol_path: str = path + SYMBOL_TABLE_POSTFIX
        serialized_symbol_table: str = "".join(symbol_text)
        if write_text_atomic_resilient(symbol_path, serialized_symbol_table):
            write_cache_dependency_fingerprint(symbol_path)
        if self._from_global_parser:
            expr_tokens_path: str = path + EXPR_TOKENS_POSTFIX
            if TokenStreamIO.write_lists(expr_tokens_path, self._expr_tokens):
                write_cache_dependency_fingerprint(expr_tokens_path)
        if self._from_global_parser:
            # 导入表每次重写（含空表）：只在非空时写会让"导入被全部删除"的模块
            # 读回磁盘上旧的非空导入表，把已不再导入的模块继续排入编译/链接
            # （多编译一个模块；该模块已被删除时还会报Source file not found，
            # 见.ai_changes/0.1/210五）。原子写出，同命令流
            imports_path: str = path + IMPORTS_POSTFIX
            if write_text_atomic_resilient(
                    imports_path, serialize_import_cache(self._imports or {}, serialized_symbol_table)):
                write_cache_dependency_fingerprint(imports_path)
