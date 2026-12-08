# -*- coding: utf-8 -*-
"""前端"导入改写名"的标记（见.ai_changes/0.1/252二.4）。

前端在表达式位置把裸名按导入表改写为限定名（`e` -> `viola.math.e`，见
global_parser._get_import_prefix）。后端原先无法区分"用户显式书写的限定名"
与"前端改写的限定名"，一律对内层同名绑定做遮蔽（symbol._shadowing_binding）：
用户写`helper.Foo`时，内层同名泛型参数/局部量会把类型名顶掉（探针
agExpl251B/g05b、g11）。用户答复（251-196.txt二.4）"考虑引入改写标记"：前端在
**确实发生了改写**的名字上附带原裸名，后端只对这些名字做遮蔽。

标记格式：``\x01<原裸名>\x02<改写后的限定名>``。两个控制字符不会出现在
合法的标识符里，也不属于空白（命令流按空格/换行分割），随.vlacmd/
.vlaexpr缓存原样往返。
"""

# 改写标记的控制字符（见模块说明）
REWRITE_MARK: str = "\x01"
REWRITE_SEPARATOR: str = "\x02"


def mark_rewritten_name(source_name: str, qualified_name: str) -> str:
    """给前端改写出的限定名加上"原裸名"标记（见模块说明）。

    :param source_name: 用户书写的裸名（遮蔽判定用它，而不是限定名的末段：
        如`from X import y as z;`的改写结果末段是y，内层绑定z才应当遮蔽）。
    :param qualified_name: 改写后的限定名。
    """
    return REWRITE_MARK + source_name + REWRITE_SEPARATOR + qualified_name


def is_rewritten_name(name: str) -> bool:
    """名字是否带有"导入改写"标记。"""
    return name.startswith(REWRITE_MARK)


def split_rewritten_name(name: str) -> tuple[str, str]:
    """拆出(原裸名, 改写后的限定名)；名字没有标记时原样返回(name, name)。"""
    if not name.startswith(REWRITE_MARK):
        return name, name
    source, separator, qualified = name[len(REWRITE_MARK):].partition(REWRITE_SEPARATOR)
    if separator == "":
        # 残缺的标记（缓存被截断等）：按无标记处理，交给名字解析报未定义
        return name, name
    return source, qualified
