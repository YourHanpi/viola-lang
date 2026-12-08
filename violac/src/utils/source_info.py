# -*- coding: utf-8 -*-
from typing import Optional


class SourceInfo:
    """
    源代码信息。
    """

    def __init__(self, src_file_name: str) -> None:
        """
        初始化源代码信息对象。
        :param src_file_name: 源文件路径。
        """
        self._src_text: str = ""
        self._src_file_name: str = src_file_name
        self._start_line: int = 0
        self._start_col: int = 0
        self._end_line: int = 0
        self._end_col: int = 0

    @classmethod
    def concat(cls, info_list: list["SourceInfo"]) -> "SourceInfo":
        """
        合并多个源代码信息对象为一个源代码信息对象。
        :param info_list: 源代码信息对象列表。
        """
        result = SourceInfo(info_list[0]._src_file_name)
        result.set_loc(info_list[0]._start_line, info_list[0]._start_col, info_list[-1]._end_line, info_list[-1]._end_col)
        return result

    def copy(self) -> "SourceInfo":
        """
        复制源代码信息对象。
        """
        result = SourceInfo(self._src_file_name)
        result._src_text = self._src_text
        result._start_line = self._start_line
        result._start_col = self._start_col
        result._end_line = self._end_line
        result._end_col = self._end_col
        return result

    @property
    def lineno(self) -> int:
        """
        获取源代码行数。
        """
        return self._start_line

    @property
    def location(self) -> str:
        """
        获取源代码位置。
        """
        return f"{self._start_line}:{self._start_col}:{self._end_line}:{self._end_col}"

    @property
    def location_tuple(self) -> tuple[int, int, int, int]:
        """
        获取源代码位置元组。
        """
        return self._start_line, self._start_col, self._end_line, self._end_col

    @property
    def path(self) -> str:
        """
        获取源代码文件路径。
        """
        return self._src_file_name

    def set_loc(self, start_line: Optional[int], start_col: Optional[int], end_line: Optional[int], end_col: Optional[int]) -> None:
        """
        设置源代码位置。
        :param start_line: 开始行。
        :param start_col: 开始列。
        :param end_line: 结束行。
        :param end_col: 结束列。
        """
        self._start_line = start_line if start_line is not None else self._start_line
        self._start_col = start_col if start_col is not None else self._start_col
        self._end_line = end_line if end_line is not None else self._end_line
        self._end_col = end_col if end_col is not None else self._end_col

    def set_text(self, src_text: str) -> None:
        """
        设置源代码文本。
        :param src_text: 源代码的一行文本。
        """
        self._src_text = src_text.split("\n")[0]

    @property
    def src_text(self) -> str:
        """
        获取源代码文本。
        """
        return self._src_text

    @property
    def start_col(self) -> int:
        """
        获取源代码开始列。
        """
        return self._start_col

    @property
    def _location_mark(self) -> str:
        """获取插入符行（源码行下方用`^`标出跨度）。

        跨行（end_line > start_line）时标到该行行尾。**空跨度（end_col <= start_col）
        至少给一个`^`**：有4条负向用例的诊断正是这种形状（见.ai_changes/0.1/223二.5(a)），
        原先 `"^" * 0` 使插入符行为空串，用户看到的诊断只有源码行与位置、
        没有任何指向（`neg_cpart_in_fn.vla:15:11` 等）。指向该起点字符即可。
        行尾余量（len(text) - end_col）为负时同样截到0，避免`" " * 负数`。
        """
        text: str = self._src_text
        if self._end_line > self._start_line:
            end_col: int = len(text)
        else:
            end_col = self._end_col
        caret_count: int = max(end_col - self._start_col, 1)
        return " " * max(self._start_col - 1, 0) + "^" * caret_count \
            + " " * max(len(text) - end_col, 0)

    @property
    def traceback(self) -> str:
        """
        获取回溯信息。
        """
        location: str = f"file {self._src_file_name} line {self._start_line} col {self._start_col}"
        return f"{self._src_text}\n{self._location_mark}\n\tat {location}"

    @property
    def traceback_no_location(self) -> str:
        """
        获取无位置回溯信息。
        """
        return f"{self._src_text}\n{self._location_mark}"


VIOLA_INIT = SourceInfo("<viola_init>")
