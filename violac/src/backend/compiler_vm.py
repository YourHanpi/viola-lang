# -*- coding: utf-8 -*-
from backend.compiling_item import CompilingItem
import backend.definition as definition
import backend.expression as expression
import backend.project as project
import backend.statement as statement
import backend.symbol as symbol
from backend.symbol import TypeName
from utils import SourceInfo, InternalCompilerException, VIOLA_INIT, COMPILER_PARAMS, CompilerException, \
    NESTED_DECL_MARKER
from utils.file_marks import SYMBOL_TABLE_POSTFIX, COMMAND_POSTFIX, CACHE_DIR, MODULE_RECORD_POSTFIX, \
    set_file_lock, break_stale_file_lock, remove_file_lock, get_cache_path
from utils.cache_io import read_text_or_none, note_cache_rebuild_attempt
from utils.compiler_fingerprint import (
    record_matches_current_compiler, record_matches_dependency_sources,
    cache_matches_dependency_sources, dependency_source_stamp)
from utils.text_utils import strip_trailing_overload_suffix
from utils.name_marks import is_rewritten_name, split_rewritten_name
from utils.logger import Logger, LogLevel, LOGGER_CONTROLLER
from utils.task import TaskResult, TaskResultState

from enum import Enum
import os
from traceback import format_exc
from typing import Callable, Optional

# 编译器补的默认构造函数在MAKE命令中的标记（见__make_def_constructor）
_DEFAULT_CTOR_MARK: str = "!DEFAULT"


class _ExecMode(Enum):
    """执行模式枚举：SQ 表示语句块模式，FN 表示函数模式。"""
    SQ = 0
    FN = 1


class _ScopeCount(Enum):
    """作用域计数枚举：HOLD 表示保持作用域，INC 表示增加作用域。"""
    HOLD = 0
    INC = 1


class CompilerVM:
    """编译器虚拟机，负责执行编译指令、管理符号表和编译栈。"""

    _ENCODING: str = COMPILER_PARAMS["encoding"]

    def __init__(self, proj: project.Project) -> None:
        """
        初始化编译器虚拟机。
        :param proj: 项目对象，包含输出路径和根路径等信息。
        """
        self._project: project.Project = proj
        self._output_path = proj.output_path
        workspace = proj.root_path
        self._workspace: str = workspace
        self._exec_mode_stack: list[_ExecMode] = [_ExecMode.SQ]
        self._scope_count_stack: list[_ScopeCount] = [_ScopeCount.HOLD]
        self._src_info: SourceInfo = VIOLA_INIT
        self._symbol_table: symbol.SymbolTable = symbol.SymbolTable()
        self._var_state_table: symbol.VariableStateTable = symbol.VariableStateTable()
        self._stack: list[CompilingItem] = []
        # `函数类型 f = 重载名;`声明里在初始值表达式之前登记的目标函数类型
        # （见__call_set_decl_func_type与开发疑问记录240二.3）：重载名没有无类型的
        # 默认查找键，只有结合声明的函数类型才解析得出被引用的是哪个重载
        self._decl_type_stack: list[symbol.TypeName] = []
        # 当前执行到的命令流及其行下标：实参位置上的重载名要等到**被调方引用**
        # 入栈后才能按声明形参类型解析（见开发疑问记录45二.10），而前端命令流里
        # 实参先于被调方——只有向前看一条命令才能区分"此刻解析的是被调方引用
        # 还是某项实参"（见__is_callee_position）
        self._cmd_lines: list[str] = []
        self._line_index: int = -1
        self._current_class: Optional[symbol.ClassName] = None
        self._logger: Logger = Logger(f"Compiler VM[0]")
        # noinspection PyTypeChecker
        self._DEF_MAKER_DICT: dict[str, Callable[[list[str]], definition.Definition]] = {
            "CONST": lambda cmd: self.__make(
                definition.ConstDef(self._src_info, self._symbol_table, self._symbol_table.namespace)),
            "SQ": self.__make_def_sq,
            "CONSTRUCTOR": self.__make_def_constructor,
            "DESTRUCTOR": self.__make_def_destructor,
            "FN": self.__make_def_fn,
            "C_PART_SQ": lambda cmd: self.__make(
                definition.CPartSqDef(self._src_info, self._symbol_table, self._symbol_table.namespace,
                                      self._var_state_table.assigned_variables, cmd[0], " ".join(cmd[1:]).split("%"))),
            "CLASS": lambda cmd: self.__make_class(cmd),
            # 空载荷（`MAKE DEF CPART_IMPORT `）没有cmd[0]（前端第265轮起已拒绝，
            # 见开发疑问记录265五·D42）：传空串让CPartImportDef报普通编译错误，
            # 而不是以IndexError崩出Python回溯。
            "CPART_IMPORT": lambda cmd: self.__make(definition.CPartImportDef(
                self._src_info, self._symbol_table, cmd[0] if len(cmd) > 0 else "")),
            "FROM_IMPORT": lambda cmd: self.__make(
                definition.FromImportDef(self._src_info, self._symbol_table, workspace, cmd[0],
                                         cmd[1:-1] if len(cmd) > 1 and cmd[-1] in ("public", "protected")
                                         else cmd[1:],
                                         cmd[-1] if len(cmd) > 1 and cmd[-1] in ("public", "protected")
                                         else None)),
            # 隐式导入（编译器注入，见frontend/global_parser.__load_implicit_import）
            # 在命令尾部带$implicit标记：它登记源码可见性，但不构成"保留类名"的
            # 判据（见开发疑问记录230二.3）。导入可见性（0.2，283轮：public/protected
            # import）同样在命令尾部——$implicit与可见性互斥（隐式导入不带可见性）
            "IMPORT": lambda cmd: self.__make(
                project.ImportDef(self._src_info, self._symbol_table, workspace, cmd[0],
                                  "$implicit" in cmd[1:],
                                  cmd[-1] if len(cmd) > 1 and cmd[-1] in ("public", "protected") else None)),
            "ENUM": lambda cmd: self.__make(
                definition.EnumDef(self._src_info, self._symbol_table, self._symbol_table.namespace, cmd[0]))
        }
        # noinspection PyTypeChecker
        self._EXPR_MAKER_DICT: dict[str, Callable[[list[str]], expression.Expression]] = {
            "C": lambda cmd: self.__make(expression.CExpr(self._src_info, self._symbol_table)),
            "UNPACK": lambda cmd: self.__make(expression.UnpackExpr(self._src_info, self._symbol_table)),
            "VARIABLE_REF": lambda cmd: self.__make_variable_ref_with_module_init_check(cmd),
            "STRING_LITERAL": lambda cmd: self.__make_string_literal(cmd),
            "BOOL_LITERAL": lambda cmd: self.__make(expression.BoolLiteral(self._src_info, self._symbol_table, cmd[0])),
            "INTEGER_LITERAL": lambda cmd: self.__make(
                expression.IntegerLiteral(self._src_info, self._symbol_table, cmd[0], cmd[1])),
            "FLOAT_LITERAL": lambda cmd: self.__make(
                expression.FloatLiteral(self._src_info, self._symbol_table, cmd[0])),
            "SLICE_REF": lambda cmd: self.__make(expression.SliceRef(self._src_info, self._symbol_table)),
            "ARRAY_REF": lambda cmd: self.__make(expression.ArrayRef(self._src_info, self._symbol_table)),
            "ARRAY_TYPE_REF": lambda cmd: self.__make(expression.ArrayTypeRef(self._src_info, self._symbol_table)),
            "TUPLE_REF": lambda cmd: self.__make(expression.TupleRef(self._src_info, self._symbol_table)),
            # 元组类型引用：与TUPLE_REF（元组值）不同，它只在类型位置出现
            # （形如Box::<(int, string)>的类型实参）。前端早已发出该命令
            # （expression_parser的MAKE EXPR TUPLE_TYPE_REF），后端此前没有
            # 对应条目，故元组作类型实参时抛KeyError: 'TUPLE_TYPE_REF'
            # （见开发疑问记录207五.3）
            "TUPLE_TYPE_REF": lambda cmd: self.__make(
                expression.TupleTypeRef(self._src_info, self._symbol_table)),
            "AUTO_TYPE_REF": lambda cmd: self.__make(expression.AutoTypeRef(self._src_info, self._symbol_table)),
            "FUNCTION_TYPE_REF": lambda cmd: self.__make(expression.FunctionTypeRef(self._src_info, self._symbol_table)),
            "TYPE_REF": lambda cmd: self.__make(
                expression.TypeRef.from_name(self._src_info, self._symbol_table, " ".join(cmd))),
            # "值后面跟空下标再接成员"（`arr[].m`）专用的类型引用命令（见开发疑问
            # 记录245二.6）：名称不是类型时给出"空下标只能用在类型名上"的定向
            # 报文，而不是笼统的TypeRef is not a type。除报文外与TYPE_REF同路
            "EMPTY_SUBSCRIPT_TYPE_REF": lambda cmd: self.__make(
                expression.TypeRef.from_name(self._src_info, self._symbol_table,
                                             " ".join(cmd), empty_subscript=True)),
            "CLASS_REF": lambda cmd: self.__make(
                expression.ClassRef.from_name(self._src_info, self._symbol_table, " ".join(cmd))),
            "ATTR_OP": lambda cmd: self.__make(expression.AttrOp(self._src_info, self._symbol_table)),
            "CALL_OP": lambda cmd: self.__make(expression.CallOp(self._src_info, self._symbol_table)),
            "ADD_OP": lambda cmd: self.__make(expression.AddOp(self._src_info, self._symbol_table)),
            "SUB_OP": lambda cmd: self.__make(expression.SubOp(self._src_info, self._symbol_table)),
            "MUL_OP": lambda cmd: self.__make(expression.MulOp(self._src_info, self._symbol_table)),
            "DIV_OP": lambda cmd: self.__make(expression.DivOp(self._src_info, self._symbol_table)),
            "MOD_OP": lambda cmd: self.__make(expression.ModOp(self._src_info, self._symbol_table)),
            "MATMUL_OP": lambda cmd: self.__make(expression.MatMulOp(self._src_info, self._symbol_table)),
            "POW_OP": lambda cmd: self.__make(expression.PowOp(self._src_info, self._symbol_table)),
            "LSHIFT_OP": lambda cmd: self.__make(expression.LeftShiftOp(self._src_info, self._symbol_table)),
            "RSHIFT_OP": lambda cmd: self.__make(expression.RightShiftOp(self._src_info, self._symbol_table)),
            "BIT_AND_OP": lambda cmd: self.__make(expression.BitAndOp(self._src_info, self._symbol_table)),
            "BIT_OR_OP": lambda cmd: self.__make(expression.BitOrOp(self._src_info, self._symbol_table)),
            "BIT_XOR_OP": lambda cmd: self.__make(expression.BitXorOp(self._src_info, self._symbol_table)),
            "BIT_NOT_OP": lambda cmd: self.__make(expression.BitNotOp(self._src_info, self._symbol_table)),
            "EQ_OP": lambda cmd: self.__make(expression.EqualOp(self._src_info, self._symbol_table)),
            "NE_OP": lambda cmd: self.__make(expression.NotEqualOp(self._src_info, self._symbol_table)),
            "NEQ_OP": lambda cmd: self.__make(expression.NotEqualOp(self._src_info, self._symbol_table)),
            "LT_OP": lambda cmd: self.__make(expression.LessThanOp(self._src_info, self._symbol_table)),
            "LE_OP": lambda cmd: self.__make(expression.LessThanOrEqualOp(self._src_info, self._symbol_table)),
            "GT_OP": lambda cmd: self.__make(expression.GreaterThanOp(self._src_info, self._symbol_table)),
            "GE_OP": lambda cmd: self.__make(expression.GreaterThanOrEqualOp(self._src_info, self._symbol_table)),
            "NOT_OP": lambda cmd: self.__make(expression.LogicalNotOp(self._src_info, self._symbol_table)),
            "AND_OP": lambda cmd: self.__make(expression.LogicalAndOp(self._src_info, self._symbol_table)),
            "OR_OP": lambda cmd: self.__make(expression.LogicalOrOp(self._src_info, self._symbol_table)),
            "POSITIVE_OP": lambda cmd: self.__make(expression.PositiveOp(self._src_info, self._symbol_table)),
            "NEGATIVE_OP": lambda cmd: self.__make(expression.NegativeOp(self._src_info, self._symbol_table)),
            "ITEM_OP": lambda cmd: self.__make(expression.ItemOp(self._src_info, self._symbol_table)),
            "BRACKETS_OP": lambda cmd: self.__make(expression.BracketsOp(self._src_info, self._symbol_table)),
            "COND_OP": lambda cmd: self.__make(expression.ConditionalOp(self._src_info, self._symbol_table)),
            "UPDATE": lambda cmd: self.__make(expression.UpdateExpr(self._src_info, self._symbol_table)),
            "BRACE_REF": lambda cmd: self.__make(expression.BraceRef(self._src_info, self._symbol_table)),
            "CAST_OP": lambda cmd: self.__make(
                statement.CastOp(self._src_info, self._symbol_table, self._var_state_table)),
            "CLOSURE": lambda cmd: self.__make(definition.Closure(self._src_info, self._symbol_table)),
            "GENERIC_CALL": lambda cmd: self.__make(definition.GenericCall(self._src_info, self._symbol_table)),
        }
        # noinspection PyTypeChecker
        self._STMT_MAKER_DICT: dict[str, Callable[[list[str]], statement.Statement]] = {
            "DECL": lambda cmd: self.__make_decl_stmt(cmd),
            "ASSIGN": lambda cmd: self.__make(
                statement.AssignStmt(self._src_info, self._symbol_table, self._var_state_table, self._current_class)
            ),
            "OP": lambda cmd: self.__make(statement.OpStmt(self._src_info, self._symbol_table, self._var_state_table)),
            "RETURN": lambda cmd: self.__make(
                statement.ReturnStmt(self._src_info, self._symbol_table, self._var_state_table)),
            "THROW": lambda cmd: self.__make(
                statement.ThrowStmt(self._src_info, self._symbol_table, self._var_state_table)),
            "C": lambda cmd: self.__make(statement.CStmt(self._src_info, self._symbol_table, self._var_state_table)),
            "IF": lambda cmd: self.__make(statement.IfStmt(self._src_info, self._symbol_table, self._var_state_table)),
            "ELIF": lambda cmd: self.__make(
                statement.ElifStmt(self._src_info, self._symbol_table, self._var_state_table)),
            "ELSE": lambda cmd: self.__make(
                statement.ElseStmt(self._src_info, self._symbol_table, self._var_state_table)),
            "TRY": lambda cmd: self.__make(
                statement.TryStmt(self._src_info, self._symbol_table, self._var_state_table)
            ),
            "CATCH": lambda cmd: self.__make_catch_stmt(),
            "FINALLY": lambda cmd: self.__make(
                statement.FinallyStmt(self._src_info, self._symbol_table, self._var_state_table)),
            "TYPE_DEF": lambda cmd: self.__make(
                statement.TypeDefStmt(self._src_info, self._symbol_table, self._var_state_table, cmd[0])),
            "BLOCK": lambda cmd: self.__make_stmt_block(),
            "BLOCK_SCOPE": lambda cmd: self.__make_stmt_block(True),
            "BLOCK_NESTED": lambda cmd: self.__make_stmt_block(False, True),
        }
        self._CALLER_DICT: dict[str, Callable[[list[str]], None]] = {
            "ADD_ARG": lambda cmd: self.__call_add_arg(cmd),
            "ADD_DEF": lambda cmd: self.__call_add_def(),
            "ADD_ENUM": lambda cmd: self.__call_add_enum(cmd),
            "ADD_ITEM": lambda cmd: self.__call_add_item(cmd),
            "BRACE_ADD_PAIR": lambda cmd: self.__call_brace_add_pair(),
            "BRACE_ADD_ITEM": lambda cmd: self.__call_brace_add_item(),
            "ADD_METHOD": lambda cmd: self.__call_add_method(),
            "ADD_PROP": lambda cmd: self.__call_add_property(cmd),
            "ADD_STATIC_PROP": lambda cmd: self.__call_add_static_prop(cmd),
            "ADD_STMT": lambda cmd: self.__call_add_stmt(),
            "ADD_TEXT": lambda cmd: self.__call_add_text(cmd),
            "ADD_TYPE": lambda cmd: self.__call_add_type(),
            "ADD_TYPE_ARG": lambda cmd: self.__call_add_type_arg(),
            "ADD_VALUE": lambda cmd: self.__call_add_value(),
            "ADD_VAR": lambda cmd: self.__call_add_var(cmd),
            "ADD_VAR_NAME": lambda cmd: self.__call_add_var_name(cmd[0]),
            "AS_ASYNC": lambda cmd: self.__call_as_async(),
            "FINISH": lambda cmd: self.__call_finish(),
            "FINISH_GENERIC": lambda cmd: self.__call_finish_generic(),
            "SET_ATTR": lambda cmd: self.__call_set_attr(cmd),
            "SET_ARG_TYPES": lambda cmd: self.__call_set_arg_types(),
            "SET_CALLER": lambda cmd: self.__call_set_caller(),
            "SET_COND_EXPR": lambda cmd: self.__call_set_cond_expr(),
            "SET_DECL_FUNC_TYPE": lambda cmd: self.__call_set_decl_func_type(cmd),
            "CLEAR_DECL_FUNC_TYPE": lambda cmd: self.__call_clear_decl_func_type(),
            "SET_DEF": lambda cmd: self.__call_set_def(),
            "POP": lambda cmd: self.__call_pop(),
            "SET_DEFAULT_PARAM": lambda cmd: self.__call_set_default_param(cmd),
            "SET_END": lambda cmd: self.__call_set_end(),
            "SET_EXCEPT_DECL": lambda cmd: self.__call_set_except_decl(cmd),
            "SET_EXPR": lambda cmd: self.__call_set_expr(),
            "SET_EXPR_COND": lambda cmd: self.__call_set_expr_cond(),
            "SET_EXPR_ELSE": lambda cmd: self.__call_set_expr_else(),
            "SET_EXPR_LEFT": lambda cmd: self.__call_set_expr_left(),
            "SET_EXPR_RIGHT": lambda cmd: self.__call_set_expr_right(),
            "SET_EXPR_THEN": lambda cmd: self.__call_set_expr_then(),
            "SET_FUNC": lambda cmd: self.__call_set_func(),
            "SET_GENERIC_EXPR": lambda cmd: self.__call_set_generic_expr(),
            "SET_RETURN_TYPES": lambda cmd: self.__call_set_return_types(),
            "SET_SRC_EXPR": lambda cmd: self.__call_set_src_expr(),
            "SET_START": lambda cmd: self.__call_set_start(),
            "SET_STEP": lambda cmd: self.__call_set_step(),
            "SET_STMT": lambda cmd: self.__call_set_stmt(),
            "SET_TYPE": lambda cmd: self.__call_set_type(),
            "SET_VARS": lambda cmd: self.__call_set_vars(cmd),
            "SET_VAR_VALUE": lambda cmd: self.__call_set_var_value(),
        }

    def compile(self, src_path: str, thread_index: int = 0) -> TaskResult:
        """
        编译指定的源文件。
        :param src_path: 源文件的路径。
        :param thread_index: 线程索引，用于日志标识。
        :return: 包含编译结果的任务结果对象。
        """
        self._logger = Logger(f"Compiler VM[{thread_index}]")
        self._src_info = SourceInfo(src_path)
        src_path = os.path.abspath(src_path)
        src_relpath = os.path.relpath(src_path, self._workspace)
        cache_path = get_cache_path(self._workspace, src_path)
        if src_relpath.startswith(".."):
            # 工作区之外的模块（如运行库viola_libs）：输出到输出目录下
            # 相对VIOLA_HOME的路径（如viola/util/control_flow.vla.h）
            if "VIOLA_HOME" in os.environ:
                for lib_root in os.environ["VIOLA_HOME"].split(";" if os.name == "nt" else ":"):
                    lib_root = lib_root.strip()
                    if lib_root == "":
                        continue
                    try:
                        rel_in_lib: str = os.path.relpath(src_path, lib_root)
                    except ValueError:
                        continue
                    if not rel_in_lib.startswith(".."):
                        src_relpath = rel_in_lib
                        break
        output_path = os.path.join(self._output_path, src_relpath)
        if not os.path.exists(src_path):
            self._logger.error(f"Source file not found: {src_path}")
            return TaskResult(TaskResultState.FAILURE)
        self._logger.debug(f"Found compiling target: {src_path}")
        if CompilerVM._check_skip(src_path, output_path, cache_path):
            try:
                return self._skip_module(src_path, cache_path, output_path)
            except CompilerException as e:
                # 重放模块记录（replay_module_record）同样要读符号表缓存，抛出的
                # 语义错误的处理与下面外层try的注释所述一致：旧版本编译器写下的
                # 缓存被新版本读到时正是走这条路（见开发疑问记录222一.38）
                self._report_compiler_error(e)
                return TaskResult(TaskResultState.FAILURE)
        if not CompilerVM._cache_is_fresh(cache_path + SYMBOL_TABLE_POSTFIX, src_path) or \
                not CompilerVM._cache_is_fresh(cache_path + COMMAND_POSTFIX, src_path):
            # 符号表/命令流缓存缺失或比源文件旧：重新解析该模块。
            # 原先只检查这两个缓存文件在不在：源文件改动后（本模块由导入它的模块
            # 安排run-vm任务，自身没有走解析链）这里会拿着旧符号表与旧命令流编译，
            # 还写出一个时间戳很新的产物，此后便一直被当作最新跳过
            # （见开发疑问记录210主会话报告）
            self._logger.debug(f"Required: {cache_path + SYMBOL_TABLE_POSTFIX}")
            self._logger.debug(f"Required: {cache_path + COMMAND_POSTFIX}")
            return TaskResult(TaskResultState.DELAYED, [["violac", "parse", src_path]])
        if not set_file_lock(cache_path):
            # 取锁失败：先看是不是"持有者已被强杀留下的陈旧锁"（见开发疑问记录
            # 222二.7——原先这种锁会让该模块在"占用→重新入队"之间无限重排、
            # 编译永不结束且日志狂刷）。接管成功后重试一次取锁。
            stale_reason: Optional[str] = break_stale_file_lock(cache_path)
            if stale_reason is None or not set_file_lock(cache_path):
                # 该文件正在被其他线程处理，重新入队等待
                return TaskResult(TaskResultState.DELAYED, [["violac", "run-vm", src_path]])
            self._logger.warning(f"Took over a stale parsing lock of {cache_path}: {stale_reason}")
        try:
            if CompilerVM._check_skip(src_path, output_path, cache_path):
                # 等待期间该文件已被其他线程编译完成：其登记由那个线程完成，
                # 只需把它登记进主入口文件（重复登记由add_global_call去重）
                self._logger.debug(f"Skipped: {src_path}")
                self._project.add_skipped_module(src_path)
                return TaskResult(TaskResultState.SUCCESS, [["violac", "add-make", output_path]])
            # 符号表/命令流仍可能在"判据成立"与"读取"之间消失或读不出来
            # （同一工作区上的并发编译进程、--clear-cache正在清空缓存目录，
            # 见开发疑问记录211五.16）：按"缓存未命中"重新解析该模块，
            # 而不是让FileNotFoundError以内部错误打断整次编译
            symbol_table: Optional[symbol.SymbolTable] = CompilerVM._read_symbol_table_or_none(
                cache_path + SYMBOL_TABLE_POSTFIX)
            if symbol_table is None:
                return self._retry_after_cache_miss("run-vm-symbol", cache_path + SYMBOL_TABLE_POSTFIX,
                                                    src_path,
                                                    f"Cannot read the symbol table of {src_path}; "
                                                    f"delete the cache directory (--clear-cache) and try again")
            commands: Optional[str] = read_text_or_none(cache_path + COMMAND_POSTFIX, CompilerVM._ENCODING)
            if commands is None or commands.strip() == "":
                # 内容为空也算"不可用"：0字节的命令流一定是残片，执行空文本等于
                # 把模块的声明静默丢掉（产物里少掉类型标签，编译却报成功）。
                # 表达式解析器"已解析过表达式"的mtime短路（parse_expr_to_file）
                # 不读内容，这里是在此之前真正的兜底（见开发疑问记录211五.16）
                return self._retry_after_cache_miss("run-vm-command", cache_path + COMMAND_POSTFIX,
                                                    src_path,
                                                    f"Cannot read the command stream of {src_path}; "
                                                    f"delete the cache directory (--clear-cache) and try again")
            self._symbol_table = symbol_table
            self._var_state_table = symbol.VariableStateTable(src_path, self._workspace)
            self._stack.clear()
            # 上一个文件里若因编译错误未走到CLEAR_DECL_FUNC_TYPE，残留会误影响本文件
            self._decl_type_stack.clear()
            self._stack.append(project.SourceFile(
                self._src_info, self._symbol_table, self._var_state_table, src_path, output_path,
                self._symbol_table.namespace
            ))
            # 本模块编译期间登记到全局注册表的复合类型与泛型实例化请求归属本模块，
            # 与其产物一同写入注册记录（见开发疑问记录200二.7）
            symbol.begin_module_registration(cache_path)
            try:
                try:
                    self.exec(commands)
                    # 模块级变量"先用后声明"检查：命令流执行完毕（模块级语句与
                    # 类静态属性初值均已构建），此时才知道每个模块级变量的声明
                    # 位置（见SymbolTable.check_module_global_order与开发疑问
                    # 记录218一.15/五.6）
                    self._symbol_table.check_module_global_order()
                    # 异常族类名"须显式导入viola.lang.exception"的判定：声明期的
                    # 引用在命令流执行完毕后才判得了（导入定义此刻已构造，
                    # 见SymbolTable.check_exception_name_imports与开发疑问记录231二.1）
                    self._symbol_table.check_exception_name_imports()
                    src_file = self.get()
                except CompilerException as e:
                    self._report_compiler_error(e)
                    return TaskResult(TaskResultState.FAILURE)
                except Exception as e:
                    # 未预期的Python异常（编译器缺陷，不属于编译错误）：堆栈写进
                    # 日志文件备查，控制台由任务线程的包装打印一次（见
                    # ThreadWithResult.__target_wrapper），不在此重复打印
                    self._logger.log_to_file(LogLevel.ERROR, format_exc())
                    raise e
            finally:
                symbol.end_module_registration()
            self._project.add_source_file(src_file)
            self._logger.info(f"Successfully compiled: {src_path}")
            # 被导入的模块同样需要编译：模块解析命中缓存时不会安排其
            # 自身的parse→run-vm任务链，由本模块的导入定义补充安排
            # （输出已是最新时会被_check_skip跳过）
            data: list[list[str]] = [["violac", "add-make", output_path]]
            for d in src_file.definitions:
                import_src: Optional[str] = getattr(d, "imported_src_path", None)
                if import_src is not None and os.path.exists(import_src):
                    data.append(["violac", "run-vm", import_src])
            return TaskResult(TaskResultState.SUCCESS, data)
        except CompilerException as e:
            # 读符号表缓存时抛出的语义错误（见开发疑问记录222一.38）：
            # SymbolTable.read_from在**读取**缓存条目时就做一部分语义判定
            # （普通类不得重写__del__、类型别名指向未知类型、类/方法重名等），
            # 而它在本方法的内层try（只包住命令流执行）之外。原先这类错误
            # 以未捕获异常收场：控制台只有一段Python回溯、没有[ERROR]行，
            # 日志解析工具（取第一条CompilerException行的）会取到回溯末行
            # （129条负向用例里有9条如此，见scratch_M222/agBack222的扫描）。
            # 它与命令流执行期抛出的错误是同一类，故同样走_report_compiler_error。
            self._report_compiler_error(e)
            return TaskResult(TaskResultState.FAILURE)
        finally:
            remove_file_lock(cache_path)

    @staticmethod
    def _read_symbol_table_or_none(symbol_table_path: str) -> Optional[symbol.SymbolTable]:
        """读取符号表缓存；文件缺失/内容不完整时返回None（按缓存未命中处理）。

        符号表是文本缓存，读者与写者分属不同进程/线程时（并发编译、
        --clear-cache）文件可能在"检查存在"与"读取"之间消失，或内容不完整
        （见开发疑问记录211五.16）。此处把这类失败统一收敛为None，
        由调用方重新解析该模块，而不是以内部错误打断整次编译。
        :param symbol_table_path: 符号表缓存文件路径（含后缀）。
        :return: 符号表对象；缓存不可用时返回None。
        """
        if not os.path.exists(symbol_table_path):
            return None
        try:
            return symbol.SymbolTable.read_from(symbol_table_path)
        except (OSError, UnicodeError, ValueError, IndexError):
            # 部分写入/被截断的符号表：同样按缓存未命中处理。
            # 不含KeyError：那是"内容可读但重放签名的实例化过程出错"，属于
            # 编译器缺陷（见开发疑问记录240五/D3），按缓存未命中处理会引导
            # 用户删缓存并给出错误建议，还会把缺陷掩盖成"缓存不可读"
            return None

    def _retry_after_cache_miss(self, phase: str, cache_file_path: str, src_path: str,
                                message: str) -> TaskResult:
        """读到不可用的编译缓存后重新安排该模块的解析（有界重试）。

        重建次数超过上限（见utils.cache_io.note_cache_rebuild_attempt）说明该缓存
        始终写不出/读不到：此时报出真正的错误正文并让本次编译失败，而不是在
        "重建→又读不到"之间无限循环，也不是只留一句
        "[CRITICAL] Critical error occurred. Stop."（见开发疑问记录211五.16）。
        :param phase: 阶段名（重建计数用）。
        :param cache_file_path: 读不到的缓存文件路径（含后缀）。
        :param src_path: 该缓存的源文件路径。
        :param message: 超过重试上限时报告的错误正文。
        :return: 重新安排解析（DELAYED）或失败（FAILURE）的任务结果。
        """
        if not note_cache_rebuild_attempt(phase, cache_file_path):
            self._logger.error(message)
            return TaskResult(TaskResultState.FAILURE)
        self._logger.debug(f"Cache of {src_path} is not available, parsing it again")
        return TaskResult(TaskResultState.DELAYED, [["violac", "parse", src_path]])

    def _report_compiler_error(self, exc: CompilerException) -> None:
        """报告一个编译错误（见开发疑问记录210二.1）。

        编译错误的控制台输出与日志正文都只给错误正文，不再附带Python traceback：
        本路径原先直接记录format_exc()，错误正文只出现在整段堆栈的最后一行，
        用户看到的是与源码无关的Python内部调用栈，而前端路径（global_parser._raise、
        lexer的词法错误）报的只有正文，两条路径的风格也不一致。

        例外是InternalCompilerException（正文里的"please report this exception"）：
        它需要一份可上报的堆栈，故堆栈仍然保留，但只写进日志文件（__log__/*.log），
        控制台只给正文。

        报告前先按需补上报错位置的源码行（见_fill_src_text）：这是后端诊断的
        唯一报告点，在此一处补即可覆盖全部后端诊断。
        :param exc: 被捕获的编译异常。
        """
        CompilerVM._fill_src_text(exc)
        self._logger.error(str(exc))
        if isinstance(exc, InternalCompilerException):
            self._logger.log_to_file(LogLevel.ERROR, format_exc())
            # 内部异常的堆栈只在日志文件里（见上），故给出一条提示，让用户知道
            # 上报时该附哪个文件（见开发疑问记录211五第24条）。
            log_path: str = LOGGER_CONTROLLER.log_file_path
            if log_path != "":
                self._logger.error(
                    f"Internal compiler error: the Python traceback is written to the log file "
                    f"({log_path}). Please attach it when reporting this error.")

    @staticmethod
    def _fill_src_text(exc: CompilerException) -> None:
        """诊断缺少源码行时，按需从源文件补上报错位置所在的那一行（见开发疑问记录222二.6）。

        221轮给前端加了同样的补齐（global_parser._fill_src_text），但后端诊断走的是
        另一条打印路径（_report_compiler_error），插入符上方仍是空行：后端的
        SourceInfo只有位置、没有文本——位置来自命令流（SET_INFO只带4个位置数，
        见_set_info）与符号表缓存（每条记录只写`<行:列:行:列>`），记号缓存
        （frontend/utils.py的TokenStreamIO）也只序列化位置与记号文本、不序列化
        源行文本。于是123条负向用例里经后端报出的72条都看不到插入符指的是哪段源码。

        与前端同一口径：只在**记录诊断时**读一次（正常路径零开销、各类缓存体积
        不变），同一COMPILER_PARAMS["encoding"]，同一"行号1基"口径（行号来自记号
        位置，与前端_fill_src_text同源）；已有源文本（前端SET_INFO带文本的旧格式、
        或单元测试刻意设置）时不读文件。

        诊断的SourceInfo即异常自己的那个（CompilerException.__str__按它渲染
        traceback）；该字段没有公开读取接口，这里按名称直接取用——按开发疑问
        记录222二.6的答复，本补齐的位置就是compiler_vm.py一处。
        :param exc: 被报告的编译异常。
        """
        src_info: Optional[SourceInfo] = getattr(exc, "_src_info", None)
        if src_info is None or src_info.src_text != "":
            # 没有源位置信息，或已有源文本：不动
            return
        line_number: int = src_info.lineno
        if line_number < 1:
            return
        try:
            with open(src_info.path, "r", encoding=CompilerVM._ENCODING) as file:
                lines: list[str] = file.read().split("\n")
        except OSError:
            # 源文件打不开（如单元测试里用"<test>"这样的假路径、入口是伪路径的
            # 内部异常）：维持没有源码行的原样
            return
        if line_number <= len(lines):
            src_info.set_text(lines[line_number - 1])

    def exec(self, cmd: str) -> None:
        """逐行执行编译命令字符串。"""
        lines: list[str] = cmd.split("\n")
        # 记下命令流与当前位置，供__is_callee_position向前看一条命令：
        # 被调方引用的后面是CALL SET_FUNC，实参引用的后面是CALL ADD_ARG
        # （见开发疑问记录45二.10）
        self._cmd_lines = lines
        for i, line in enumerate(lines):
            self._line_index = i
            self._exec_line(line)

    def get(self) -> project.SourceFile:
        """获取栈底的源文件对象，完成写入并返回。

        写出受项目对象的写出开关控制：两趟编译的第一趟（发现趟）只登记实例化
        请求与复合类型，不写出产物（见开发疑问记录200一.2）。
        """
        # noinspection PyTypeChecker
        src_file: project.SourceFile = self._stack[0]
        src_file.finish()
        if self._project.write_outputs_enabled:
            src_file.write()
        return src_file

    def _skip_module(self, src_path: str, cache_path: str, output_path: str) -> TaskResult:
        """跳过一个已是最新的模块，并恢复它本应登记的注册项。

        被跳过的模块不再编译，它在编译时登记到全局注册表的复合类型与泛型实例化
        请求便不再发生：定义方模块看不到它发起的实例化（实例不会生成），元组/
        数组类型的实现也不会进入__main__.c（见开发疑问记录200二.7）。故按其注册
        记录重新登记一遍（见symbol.replay_module_record），并把它登记进主入口文件。
        :param src_path: 源文件路径。
        :param cache_path: 模块的缓存路径（不含后缀）。
        :param output_path: 生成产物的路径（不含后缀）。
        :return: 跳过的任务结果；记录无法重放时改为重新编译该模块。
        """
        try:
            replayed: bool = symbol.replay_module_record(cache_path + MODULE_RECORD_POSTFIX, src_path,
                                                         cache_path + SYMBOL_TABLE_POSTFIX)
        except (OSError, UnicodeError, ValueError, IndexError, KeyError):
            # 记录或符号表在"判据成立"与"读取"之间消失/读不出来（并发编译、
            # --clear-cache，见开发疑问记录211五.16）：本模块这次不跳过，
            # 重新排队编译一次（有界重试，不会"跳过失败→编译→又被跳过"地循环）
            self._logger.debug(f"Module record of {src_path} is not readable, compiling it again")
            return self._retry_after_cache_miss("skip-record", cache_path + MODULE_RECORD_POSTFIX, src_path,
                                                f"Cannot read the module record of {src_path}; "
                                                f"delete the cache directory (--clear-cache) and try again")
        if replayed:
            # Keep this log truthful: a failed replay falls back to compilation and must
            # not be reported as a completed skip (the incremental test runner checks it).
            self._logger.debug(f"Skipped: {src_path}")
            # 跳过的模块同样要进入__main__.c的全局初始化调用与头文件引入
            # （__main__.c每次编译都重新生成，见开发疑问记录200二.7）
            self._project.add_skipped_module(src_path)
            return TaskResult(TaskResultState.SUCCESS, [["violac", "add-make", output_path]])
        # 记录里的某些类型在其模块中已解析不了（如模块改动了导入）：不重新编译
        # 就恢复不了它登记过的内容，故本进程内不再跳过该模块，重新入队编译一次
        # （该标记在进程内保持，不会出现"跳过失败→编译→又被跳过"的循环）
        symbol.mark_module_unskippable(cache_path)
        return TaskResult(TaskResultState.DELAYED, [["violac", "run-vm", src_path]])

    def _call(self, cmd: list[str]) -> None:
        """根据命令调用对应的处理器函数。"""
        try:
            self._CALLER_DICT[cmd[1]](cmd[2:])
        except symbol.UninstantiatedGenericInstanceException as exc:
            # 未展开的泛型实例壳（自嵌套泛型族的更深层，见symbol.get_cls_instance）
            # 的成员查找只报在自己类型的声明位置（见ClassName._ensure_instantiated
            # 与开发疑问记录46二.1）：用户需要的是"哪一处表达式用了它"。命令边界
            # 是唯一知道"当前命令出自源码哪里"的地方（见_set_info），故在这里把
            # 位置补上（见attach_consumer_position）。异常若在更深处被处理掉
            # （如definition.ClassDef.instantiation据此跳过相关方法），根本不会
            # 走到这里，判据不受影响。
            exc.attach_consumer_position(self._src_info)
            raise

    @staticmethod
    def _cache_is_fresh(cache_path: str, src_path: str) -> bool:
        """判断编译缓存是否比它对应的源文件新（不早于源文件）。

        增量编译的每个跳过点共用这一判据：缓存必须比源文件新，否则必须重建
        （前端侧的同名判据见global_parser._cache_is_fresh与_check_skip）。
        比较的源文件是**该缓存自己的源文件**：模块的缓存在模块自己的.vla之下，
        不是工作区里别的文件。
        缓存不存在时返回False（必须重建）；源文件不存在时返回True沿用缓存，
        由compile报出"Source file not found"。
        :param cache_path: 缓存文件路径（含后缀）。
        :param src_path: 该缓存对应的源文件路径。
        :return: 是否可以复用该缓存。
        """
        if not os.path.exists(cache_path):
            return False
        if not os.path.exists(src_path):
            return True
        try:
            cache_mtime: float = os.path.getmtime(cache_path)
        except OSError:
            # 缓存文件在"检查存在"与"取mtime"之间被并发进程删掉（同一工作区上的
            # 另一次编译、--clear-cache，见开发疑问记录211五.16）：按"缓存不可用"
            # 处理，退化为重建，而不是让FileNotFoundError以内部错误打断整次编译
            # （前端侧的同名判据见global_parser._cache_is_fresh，两处改动一致）
            return False
        try:
            src_mtime: float = os.path.getmtime(src_path)
        except OSError:
            # 源文件不见了：沿用原有语义（缓存可用，由compile报出Source file not found）
            return True
        # 被导入模块的声明面变化不改变本模块源文件的mtime：再与"依赖源文件时间戳"
        # 比较（见utils.compiler_fingerprint.dependency_source_stamp与开发疑问记录
        # 247五·D1）。保守起见，工作区/运行库任一.vla更新即让本缓存过期。
        try:
            dependency_mtime: float = dependency_source_stamp(cache_path)
        except OSError:
            dependency_mtime = 0.0
        return cache_mtime >= max(src_mtime, dependency_mtime) \
            and cache_matches_dependency_sources(cache_path)

    @staticmethod
    def _check_skip(src_path: str, dst_path: str, cache_path: str) -> bool:
        """检查是否需要跳过编译（若目标头文件比源文件更新则跳过）。

        跳过还要求该模块的注册记录存在且本进程允许跳过（见开发疑问记录200二.7）：
        被跳过的模块只能靠记录恢复它登记过的复合类型与泛型实例化请求。记录不存在
        （产物由改动前的编译器写下，或缓存被清空）时必须重新编译一次以写下记录；
        序号表不可用时不得跳过任何模块（见symbol.is_module_skippable）。

        记录的**编译器指纹**还必须与当前编译器一致（见开发疑问记录211五.17(A)）：
        编译器源码改动后，旧产物（由旧编译器写下）与当前编译器并不一致，跳过它
        就等于让同一工程里的一部分模块按新编译器重新生成、另一部分沿用旧产物。
        不一致（含改动前的编译器写下的旧格式记录，它没有指纹行）时不跳过，
        重新编译一次：产物随当前编译器更新，同时把新指纹写回记录。
        :param src_path: 源文件路径。
        :param dst_path: 生成产物的路径（不含后缀）。
        :param cache_path: 模块的缓存路径（不含后缀）。
        """
        header_output_exists = os.path.exists(dst_path + ".h")
        if not header_output_exists:
            return False
        if not os.path.exists(cache_path + MODULE_RECORD_POSTFIX):
            return False
        if not record_matches_current_compiler(cache_path + MODULE_RECORD_POSTFIX):
            return False
        if not record_matches_dependency_sources(
                cache_path + MODULE_RECORD_POSTFIX, cache_path):
            return False
        if not symbol.is_module_skippable(cache_path):
            return False
        # 判据同_cache_is_fresh：产物必须比源文件新才可跳过。
        # 产物/源文件同样可能在"检查存在"与"取mtime"之间消失（并发编译的
        # --clear-output、--clear-cache，见开发疑问记录211五.16）：取不到mtime时
        # 按"不可跳过"处理（重新编译一次），而不是以内部错误打断整次编译
        try:
            dst_mtime: float = os.path.getmtime(dst_path + ".h")
            src_mtime: float = os.path.getmtime(src_path)
        except OSError:
            return False
        # 与_cache_is_fresh同理：被导入模块的声明面变化不改变本模块源文件的mtime，
        # 故跳过判据必须同时看依赖源文件时间戳（见开发疑问记录247五·D1）。
        try:
            dependency_mtime: float = dependency_source_stamp(cache_path)
        except OSError:
            dependency_mtime = 0.0
        return dst_mtime >= max(src_mtime, dependency_mtime) \
            and record_matches_dependency_sources(
                cache_path + MODULE_RECORD_POSTFIX, cache_path)

    def _exec_line(self, cmd: str) -> None:
        """解析并执行单行编译命令。"""
        # 只去行首缩进与行尾ASCII空白：默认空白集合（str.strip()）会把全角空格
        # U+3000、制表符等一并去掉，而STRING_LITERAL的载荷就是字面量原文
        # （ASCII空格与换行已由前端转义为\s/\n，故只可能有其它空白字符），
        # 于是"　"（仅一个U+3000）会被削成空串、长度变成0（见开发疑问记录204五）。
        # 行尾不能去空格：定义类命令合法地以空格结尾（如"MAKE DEF SQ input "）。
        cmd = cmd.lstrip(" \t").rstrip(" \r\n")
        if not cmd:
            return
        cmd_parts: list[str] = cmd.split(" ")
        match cmd_parts[0]:
            case "CALL":
                self._call(cmd_parts)
            case "MAKE":
                self._make(cmd_parts)
            case "SET_INFO":
                self._set_info(cmd_parts)
            case _:
                raise InternalCompilerException(f"{cmd_parts[0]} is not a valid command", self._src_info)

    def _make(self, cmd: list[str]) -> None:
        """创建编译项（定义、表达式或语句）并压入栈中。"""
        match cmd[1]:
            case "DEF":
                result: CompilingItem = self._DEF_MAKER_DICT[cmd[2]](cmd[3:])
                self._stack.append(result)
            case "EXPR":
                result = self._EXPR_MAKER_DICT[cmd[2]](cmd[3:])
                self._stack.append(result)
            case "STMT":
                result = self._STMT_MAKER_DICT[cmd[2]](cmd[3:])
                self._stack.append(result)
            case _:
                raise InternalCompilerException(f"{cmd[1]} is not a valid command", self._src_info)
        self._stack[-1].bind_parent(self._stack[-2])

    def _set_info(self, cmd: list[str]) -> None:
        """设置当前源代码位置信息。"""
        loc: tuple[int, int, int, int] = int(cmd[1]), int(cmd[2]), int(cmd[3]), int(cmd[4])
        src_text: str = " ".join(cmd[5:])
        self._src_info.set_loc(*loc)
        self._src_info.set_text(src_text)
        self._symbol_table.set_src_info(self._src_info)

    def __call_add_arg(self, cmd: list[str]) -> None:
        """为调用操作添加参数。"""
        self.__check_type(self._stack[-1], [expression.Expression])
        self.__check_type(self._stack[-2], [expression.CallOp])
        # noinspection PyUnresolvedReferences
        self._stack[-2].add_arg(self._stack[-1], cmd[0] if len(cmd) == 1 else None)
        self.__pop()

    def __call_add_def(self) -> None:
        """将定义添加到源文件中。"""
        self.__check_type(self._stack[-1], [definition.Definition])
        self.__check_type(self._stack[-2], [project.SourceFile])
        # noinspection PyUnresolvedReferences
        self._stack[-2].add_def(self._stack[-1])
        self.__pop()

    def __call_add_enum(self, cmd: list[str]) -> None:
        """为枚举定义添加枚举值。"""
        self.__check_type(self._stack[-1], [expression.Expression])
        self.__check_type(self._stack[-2], [definition.EnumDef])
        # noinspection PyUnresolvedReferences
        self._stack[-2].add_enum(cmd[0], self._stack[-1])
        self.__pop()

    def __call_add_item(self, cmd: list[str]) -> None:
        """向更新表达式中添加元素。"""
        target_index: int = int(cmd[0])
        value_expr = self._stack[-1]
        self.__check_type(value_expr, [expression.Expression])
        if target_index < 0:
            raise InternalCompilerException("Invalid index", self._src_info)
        selected_expr = self._stack[-1 - target_index:-1]
        for expr in selected_expr:
            self.__check_type(expr, [expression.Expression])
        self.__check_type(self._stack[-2 - target_index], [expression.UpdateExpr])
        # noinspection PyUnresolvedReferences
        self._stack[-2 - target_index].add_item(selected_expr, value_expr)
        self.__pop()
        for _ in selected_expr:
            self.__pop()

    def __call_brace_add_pair(self) -> None:
        """向字典/集合字面量登记一个键值对（值与键先后入栈，见BraceRef）。"""
        self.__check_type(self._stack[-1], [expression.Expression])
        self.__check_type(self._stack[-2], [expression.Expression])
        self.__check_type(self._stack[-3], [expression.BraceRef])
        # noinspection PyUnresolvedReferences
        self._stack[-3].add_pair(self._stack[-2], self._stack[-1])
        self.__pop()
        self.__pop()

    def __call_brace_add_item(self) -> None:
        """向字典/集合字面量登记一个裸元素（见BraceRef）。"""
        self.__check_type(self._stack[-1], [expression.Expression])
        self.__check_type(self._stack[-2], [expression.BraceRef])
        # noinspection PyUnresolvedReferences
        self._stack[-2].add_item(self._stack[-1])
        self.__pop()

    def __call_add_method(self) -> None:
        """向类的定义中添加方法。"""
        self.__check_type(self._stack[-1], [definition.SqDef])
        self.__check_type(self._stack[-2], [definition.ClassDef])
        # noinspection PyUnresolvedReferences
        self._stack[-2].add_method(self._stack[-1])
        self.__pop()

    def __call_add_property(self, cmd: list[str]) -> None:
        """为更新表达式添加属性。"""
        self.__check_type(self._stack[-1], [expression.Expression])
        self.__check_type(self._stack[-2], [expression.UpdateExpr])
        # noinspection PyUnresolvedReferences
        self._stack[-2].add_property(cmd[0], self._stack[-1])
        self.__pop()

    def __call_add_static_prop(self, cmd: list[str]) -> None:
        """为类的定义中添加静态属性。"""
        self.__check_type(self._stack[-1], [expression.Expression])
        self.__check_type(self._stack[-2], [definition.ClassDef])
        cls_def: definition.ClassDef = self._stack[-2]
        static_value: expression.Expression = self._stack[-1]
        declared_prop = cls_def.decl.properties.get(cmd[0])
        if isinstance(static_value.return_type, symbol.TupleTypeName) \
                and len(static_value.return_type.types) == 0 \
                and expression.is_void_call_expression(static_value):
            # 72.txt二.1答复(c)：静态属性也是数据槽——声明类型能容纳空元组
            # （`public static () s = nov();`）时允许，把调用当语句执行、
            # 槽位写NULL；其余目标类型仍拒绝（写进去会被C按错误的类型重解释）。
            prop_type = declared_prop.type if declared_prop is not None else None
            if not (isinstance(prop_type, symbol.TupleTypeName)
                    and len(prop_type.types) == 0):
                raise CompilerException(
                    "Can not initialize a variable with a call that returns no values (unit): "
                    "the call has no value to store (write the call as a statement instead, "
                    "or declare the static property with type '()').",
                    static_value.src_info)
        if declared_prop is not None:
            # 初值按**声明的类型**推断数组字面量的元素类型（见开发疑问记录242
            # 二.7(c)）：`static public Box::<T>[] sibs = [];`的空字面量此前没有
            # 任何地方给出期望类型，元素类型保持"空数组"占位（viola$lang$empty），
            # 而该占位类型不注册C定义（见register_array_type），生成的C里临时变量
            # 声明引用不存在的类型名（`viola$lang$empty$$array *$$_1`）编译不过。
            # 其它位置（变量声明/赋值、实参）的字面量由infer_array_literal_element_type
            # 按同一口径推断，静态属性初值也应一致。声明类型此刻可能仍是含泛型
            # 参数的伪实例（模板上的Box::<T>[]），无妨：实例化时初值随类型实参
            # 替换（见ClassDef.instantiation）。
            # 第264轮补：与变量声明/赋值同一入口做**值适配**（括号透明、数组/元组
            # 字面量推断、非数组目标上的空字面量报错）——原先只调推断，`static ptr
            # p = [];` 直接生成未定义的空数组C类型（见开发疑问记录264五·D35）。
            # 先按目标推断（convert_array_value对元素类型相同的字面量直接原样
            # 返回，不负责推断），再做逐元素/逐成员适配。
            # 字典/集合字面量按声明的属性类型展开（0.2，与变量声明同一口径）；
            # 声明类型此刻可能仍是含泛型参数的伪实例，无妨：实例化时初值随
            # 类型实参替换（见ClassDef.instantiation）。
            expanded_brace = statement.infer_brace_literal_type(static_value, declared_prop.type)
            if expanded_brace is not None:
                static_value = expanded_brace
            statement.infer_array_literal_element_type(static_value, declared_prop.type)
            static_value = statement.convert_array_value(
                static_value, declared_prop.type, self._symbol_table)
        # noinspection PyUnresolvedReferences
        cls_def.add_static_prop(cmd[0], static_value)
        self.__pop()

    def __call_add_stmt(self) -> None:
        """向语句块或函数定义中添加语句。"""
        self.__check_type(self._stack[-1], [statement.Statement])
        self.__check_type(self._stack[-2], [definition.SqDef, statement.BlockStmt])
        # noinspection PyUnresolvedReferences
        self._stack[-2].add_stmt(self._stack[-1])
        self.__pop()

    def __call_add_text(self, cmd: list[str]) -> None:
        """向 C 语句或表达式中添加文本。"""
        self.__check_type(self._stack[-1], [statement.CStmt, expression.CExpr])
        # noinspection PyUnresolvedReferences
        self._stack[-1].add_text(" ".join(cmd))

    def __call_add_type(self) -> None:
        """向元组类型引用中添加类型。"""
        self.__check_type(self._stack[-1], [expression.TypeRef])
        self.__check_type(self._stack[-2], [expression.TupleTypeRef])
        # noinspection PyUnresolvedReferences
        self._stack[-2].add_type(self._stack[-1])
        self.__pop()

    def __call_add_type_arg(self) -> None:
        """为泛型调用添加类型参数。"""
        self.__check_type(self._stack[-2], [definition.GenericCall])
        self.__check_type(self._stack[-1], [expression.TypeRef])
        # noinspection PyUnresolvedReferences
        self._stack[-2].add_type_arg(self._stack[-1])
        self.__pop()

    def __call_add_value(self) -> None:
        """向数组或元组引用中添加值。"""
        self.__check_type(self._stack[-1], [expression.Expression])
        self.__check_type(self._stack[-2], [expression.ArrayRef, expression.TupleRef])
        # noinspection PyUnresolvedReferences
        self._stack[-2].add_value(self._stack[-1])
        self.__pop()

    def __call_add_var(self, cmd: list[str]) -> None:
        """为声明语句添加变量。"""
        self.__check_type(self._stack[-1], [expression.TypeRef])
        self.__check_type(self._stack[-2], [statement.DeclStmt])
        # noinspection PyUnresolvedReferences
        self._stack[-2].add_var(cmd[0], self._stack[-1], self.__scope_level == 0)
        # 声明目标已入栈：初始值里的"重载名占位"（`int32 x = ov;`）此刻可按目标的
        # 声明类型解析或报出定向文案（见DeclStmt.resolve_deferred_value_overloads）
        # noinspection PyUnresolvedReferences
        self._stack[-2].resolve_deferred_value_overloads()
        self.__pop()

    def __call_add_var_name(self, cmd: str) -> None:
        """为赋值语句设置变量名列表。"""
        self.__check_type(self._stack[-1], [statement.AssignStmt])
        # noinspection PyUnresolvedReferences
        self._stack[-1].add_var_name(cmd)
        # 目标名已入栈：值里的"重载名占位"（`f = ov;`，值的命令先于目标名，
        # 见__make_variable_ref）此刻可按目标的声明类型解析（见开发疑问记录45二.11
        # 与statement.AssignStmt.resolve_deferred_value_overloads）
        self._stack[-1].resolve_deferred_value_overloads()

    def __call_as_async(self) -> None:
        """将栈顶语句转换为异步版本。

        unsafe类方法体内的`async`记号一律忽略（55.txt二.4的答复）：这类类的
        实例由用户手动管理内存（不参与引用计数、析构也由用户负责），把语句
        交给工作线程执行会读写与`this`相关的非安全状态（至少是可变字段的写），
        存在泄漏/野指针/线程竞态风险；答复给出的更保守方案（整个unsafe类方法
        忽略async）因此优先于"只忽略可变字段写入"。被忽略的语句保持同步语义，
        与`async`写在unsafe变量/调用上的既有退化（DeclStmt/AssignStmt.as_async）
        同一口径。
        """
        self.__check_type(self._stack[-1], [statement.Statement])
        current_class: Optional[symbol.ClassName] = self._current_class
        if current_class is not None and current_class.is_unsafe:
            return
        # noinspection PyUnresolvedReferences
        self._stack[-1] = self._stack[-1].as_async()

    def __call_finish(self) -> None:
        """完成栈顶编译项的构建。"""
        self.__check_type(self._stack[-1], [
            definition.SqDef, definition.ClassDef, definition.ConstDef, definition.EnumDef, definition.GenericCall,
            statement.DeclStmt, statement.AssignStmt, statement.TryStmt, statement.BlockStmt, statement.CStmt,
            statement.TypeDefStmt,
            expression.ArrayRef, expression.TupleRef, expression.TupleTypeRef, expression.UpdateExpr,
            expression.BraceRef,
            # 表达式位置的函数类型（如泛型实参写`f::<(int) -> (int)>(...)`）：
            # 前端_parse_type在`->`分支末尾会发一条CALL FINISH完成FunctionTypeRef，
            # 而它原先不在本清单里，于是以"FunctionTypeRef is not in expected types"
            # 崩掉编译器（见开发疑问记录217二.5）
            expression.FunctionTypeRef
        ])
        # noinspection PyUnresolvedReferences
        self._stack[-1].finish()
        if isinstance(self._stack[-1], statement.CStmt):
            # 用户`cpart`块里定义的C函数名：登记下来，供"从Viola表达式里调用
            # cpart里的C函数"给指向性报错（见开发疑问记录211二.6）。finish之后
            # c_part_text才有值（finish把本语句标记为cpart，见CStmt.finish）。
            c_part_text: Optional[str] = self._stack[-1].c_part_text
            if c_part_text is not None:
                symbol.register_c_part_c_functions(c_part_text, self._stack[-1].src_info.path)
        # if isinstance(self._stack[-1], statement.BlockStmt):
        #     blk = self._stack[-1]
        #     self.__pop()
        #     if len(self._stack) >= 2 and isinstance(self._stack[-1], definition.SqDef):
        #         self._stack[-1].add_stmt(blk)

    def __call_finish_generic(self) -> None:
        """完成泛型调用，生成实例化后的表达式。"""
        self.__check_type(self._stack[-1], [definition.GenericCall])
        # noinspection PyUnresolvedReferences
        self._stack[-1].finish()
        # noinspection PyUnresolvedReferences
        instance = self._stack[-1].instance
        self.__pop()
        # 实例化后的表达式压栈替换泛型调用（含执行模式与作用域计数）
        self._stack.append(instance)
        self._stack[-1].bind_parent(self._stack[-2])
        self._exec_mode_stack.append(self._exec_mode_stack[-1])
        self._scope_count_stack.append(_ScopeCount.HOLD)

    def __call_set_attr(self, cmd: list[str]) -> None:
        """设置属性表达式的属性名。"""
        self.__check_type(self._stack[-1], [expression.AttrOp])
        # noinspection PyUnresolvedReferences
        self._stack[-1].set_attr(cmd[0])

    def __call_set_arg_types(self) -> None:
        """为函数类型引用设置参数类型。"""
        self.__check_type(self._stack[-1], [expression.TupleTypeRef])
        self.__check_type(self._stack[-2], [expression.FunctionTypeRef])
        # noinspection PyUnresolvedReferences
        self._stack[-2].set_arg_types(self._stack[-1])
        self.__pop()

    def __call_set_caller(self) -> None:
        """设置属性表达式的调用者。"""
        self.__check_type(self._stack[-1], [expression.Expression])
        self.__check_type(self._stack[-2], [expression.AttrOp])
        # noinspection PyUnresolvedReferences
        self._stack[-2].set_caller(self._stack[-1])
        self.__pop()

    def __call_set_cond_expr(self) -> None:
        """设置条件语句的条件表达式。"""
        self.__check_type(self._stack[-1], [statement.CondStmt])
        self.__check_type(self._stack[-2], [expression.Expression])
        # noinspection PyUnresolvedReferences
        self._stack[-1].set_cond_expr(self._stack[-2])
        self.__pop()

    def __call_set_def(self) -> None:
        """设置闭包中的函数定义。"""
        self.__check_type(self._stack[-1], [definition.SqDef])
        self.__check_type(self._stack[-2], [definition.Closure])
        # noinspection PyUnresolvedReferences
        self._stack[-2].set_definition(self._stack[-1])
        self.__pop()

    def __call_set_default_param(self, cmd: list[str]) -> None:
        """为函数定义设置默认参数。"""
        self.__check_type(self._stack[-1], [expression.Expression])
        self.__check_type(self._stack[-2], [definition.SqDef])
        # noinspection PyUnresolvedReferences
        self._stack[-2].set_default_param(cmd[0], self._stack[-1])
        self.__pop()

    def __call_set_end(self) -> None:
        """设置切片引用的结束位置。"""
        self.__check_type(self._stack[-1], [expression.Expression])
        self.__check_type(self._stack[-2], [expression.SliceRef])
        # noinspection PyUnresolvedReferences
        self._stack[-2].set_end(self._stack[-1])
        self.__pop()

    def __call_set_except_decl(self, cmd: list[str]) -> None:
        """设置 catch 语句的异常声明。"""
        self.__check_type(self._stack[-1], [expression.TypeRef])
        self.__check_type(self._stack[-2], [statement.CatchStmt])
        # noinspection PyUnresolvedReferences
        self._stack[-2].set_except_decl(symbol.LocalVariableName(self._src_info, cmd[0], self._stack[-1].return_type))
        self.__pop()

    def __call_set_expr(self) -> None:
        """设置运算符语句或转换操作的表达式。"""
        self.__check_type(self._stack[-1], [expression.Expression])
        self.__check_type(self._stack[-2], [
            statement.OpStmt, statement.ThrowStmt, statement.CastOp, expression.UnaryOperator, expression.UnpackExpr
        ])
        # noinspection PyUnresolvedReferences
        self._stack[-2].set_expr(self._stack[-1])
        self.__pop()

    def __call_set_expr_cond(self) -> None:
        """设置条件运算符的条件表达式。"""
        self.__check_type(self._stack[-1], [expression.Expression])
        self.__check_type(self._stack[-2], [expression.ConditionalOp, statement.CondStmt])
        # noinspection PyUnresolvedReferences
        self._stack[-2].set_expr_cond(self._stack[-1])
        self.__pop()

    def __call_set_expr_else(self) -> None:
        """设置条件运算符的 else 分支表达式。"""
        self.__check_type(self._stack[-1], [expression.Expression])
        self.__check_type(self._stack[-2], [expression.ConditionalOp])
        # noinspection PyUnresolvedReferences
        self._stack[-2].set_expr_else(self._stack[-1])
        self.__pop()

    def __call_set_expr_left(self) -> None:
        """设置双目运算符的左操作数。"""
        self.__check_type(self._stack[-1], [expression.Expression])
        self.__check_type(self._stack[-2], [expression.BinaryOperator, expression.ItemOp])
        # noinspection PyUnresolvedReferences
        self._stack[-2].set_expr_left(self._stack[-1])
        self.__pop()

    def __call_set_expr_right(self) -> None:
        """设置双目运算符的右操作数。"""
        self.__check_type(self._stack[-1], [expression.Expression])
        self.__check_type(self._stack[-2], [expression.BinaryOperator])
        # noinspection PyUnresolvedReferences
        self._stack[-2].set_expr_right(self._stack[-1])
        self.__pop()

    def __call_set_expr_then(self) -> None:
        """设置条件运算符的 then 分支表达式。"""
        self.__check_type(self._stack[-1], [expression.Expression])
        self.__check_type(self._stack[-2], [expression.ConditionalOp])
        # noinspection PyUnresolvedReferences
        self._stack[-2].set_expr_then(self._stack[-1])
        self.__pop()

    def __call_set_func(self) -> None:
        """设置调用操作的函数表达式。"""
        self.__check_type(self._stack[-1], [expression.Expression])
        self.__check_type(self._stack[-2], [expression.CallOp])
        self.__check_module_forward_call(self._stack[-1])
        # noinspection PyUnresolvedReferences
        self._stack[-2].set_func(self._stack[-1])
        # 构造/静态方法的前向调用判据要等set_func把被调方绑定到__new__/方法的
        # MethodName之后才能判（常见形状的被调方表达式是ClassRef/AttrOp，
        # SET_FUNC命令上拿不到方法身份），见__check_module_forward_member_call。
        # noinspection PyUnresolvedReferences
        self.__check_module_forward_member_call(self._stack[-2])
        self.__pop()

    def __check_module_forward_call(self, callee: expression.Expression) -> None:
        """拒绝"模块级语句调用本模块之后才声明的函数"（见开发疑问记录252二.5）。

        模块级语句在`__global__`中按源码顺序执行，而函数的默认形参初始化文本
        插在**声明所在位置**（250口径）：模块级语句调用"声明在本处之后"的函数
        时，被调方读到的是默认参数存储的零值（55.txt二.10的场景）。用户答复
        （56.txt二.5）"考虑禁止模块级的前向调用"，故在调用处给出定向报错。

        只检查**直接**调用（本方法在SET_FUNC处、且最内层定义项是模块级语句的
        ConstDef或类静态初值的ClassDef）：函数体里的调用（最内层定义项是
        SqDef/FnDef）不受影响，它们发生在模块初始化之后或按调用时状态执行。
        间接前向调用（模块级语句调用的本模块函数体内再调用更晚声明的函数）
        不在此判据内，见开发疑问记录252二.5的记录。

        导入函数的声明在别的源文件（路径不同）或原生函数，按源码顺序本就
        不参与本模块初始化，不检查。
        """
        innermost: Optional[definition.Definition] = self.__innermost_definition()
        if not isinstance(innermost, (definition.ConstDef, definition.ClassDef)):
            return
        func: Optional[symbol.FunctionName] = None
        if isinstance(callee, expression.VariableRef):
            var = callee.var
            if isinstance(var, symbol.FunctionName):
                func = var
        elif isinstance(callee, definition.GenericCall):
            # 泛型调用：`GenericCall.finish`已解析出实例引用（VariableRef）
            instance = getattr(callee, "_instance", None)
            if isinstance(instance, expression.VariableRef) and \
                    isinstance(instance.var, symbol.FunctionName):
                func = instance.var
        if func is None or func.is_method or func.is_native:
            return
        decl_path: str = func.src_info.path
        call_path: str = self._src_info.path
        try:
            if os.path.abspath(decl_path) != os.path.abspath(call_path):
                # 别的模块声明的函数：它的默认值在导入模块初始化时已就绪
                return
        except (TypeError, ValueError):
            return
        if func.src_info.lineno <= self._src_info.lineno:
            return
        name: str = symbol.display_function_name(func, self._symbol_table)
        raise CompilerException(
            f"Module-level call to function {name} before its declaration "
            f"(it is declared at line {func.src_info.lineno}): module-level "
            f"statements run in source order, so the function's default "
            f"parameter values and any module-level variables it reads are "
            f"not initialized yet. Move the call after the declaration or "
            f"call it from a function body.",
            self._src_info)

    def __check_module_forward_member_call(self, call: expression.CallOp) -> None:
        """拒绝模块级初始化期对"声明在本处之后"的类的构造/静态方法调用。

        开发疑问记录253二.1(a)（用户答复"可以按(a)(b)进行"）：上一轮的直接
        前向调用判据只覆盖自由函数，本轮推广到**类构造（`C(...)`，即`__new__`）
        与静态方法（`C.m(...)`）**。判据用**类的声明行号**（不是方法的声明
        行号）：调用点所在模块级事件（模块级语句/类静态初值）的源码行号小于
        该类在本文件中的声明行号时拒绝——模块级语句按源码顺序执行，调用时该
        类的静态成员（虚函数表、静态属性）与方法默认值尚未初始化（见
        开发疑问记录252二.5对同一时序的说明）。

        本方法在`set_func`**之后**运行：构造调用在`set_func`里才绑定到
        `__new__`的`MethodName`，静态方法的`MethodName`也在那里解析；被调方
        表达式通常是`ClassRef`/`AttrOp`/合成的`AttrOp`，在SET_FUNC命令上还
        拿不到方法身份（`call._method`）。

        **实例方法不判类声明行号**（`is_static`为假时早退）：对象只能在类声明
        之后构造，既有口径；但实例方法**方法体内**的调用仍由
        project.SourceFile._check_module_forward_calls沿调用图下探。工厂/静态
        方法的体内调用同样继续下探（在project层）。类来自别的源文件（导入
        模块/原生类）时不检查；找不到类声明位置时保守跳过。间接（经本模块
        函数/静态方法/构造方法体的）前向调用不由本方法覆盖，见project层。
        """
        innermost: Optional[definition.Definition] = self.__innermost_definition()
        if not isinstance(innermost, (definition.ConstDef, definition.ClassDef)):
            return
        method: Optional[symbol.MethodName] = call._method
        if method is None or not method.is_static or method.is_native:
            return
        cls: Optional[symbol.ClassName] = getattr(method, "cls", None)
        if cls is None:
            return
        # 泛型实例的类声明位置取模板（实例的src_info可能来自实例化时刻，
        # 不一定是类声明行）
        origin: Optional[symbol.ClassName] = getattr(cls, "_generic_origin", None)
        cls_decl: symbol.ClassName = origin if isinstance(origin, symbol.ClassName) else cls
        if getattr(cls_decl, "is_foreign", False):
            # 导入模块声明的类：初始化在导入模块的__global__里已完成；且它的
            # src_info指向**本模块**的共享SourceInfo（行号会被后续条目覆盖），
            # 按行号比较会误报（开发疑问记录258五·258.6）
            return
        decl_info: Optional[SourceInfo] = getattr(cls_decl, "src_info", None)
        if decl_info is None:
            return
        try:
            if os.path.abspath(decl_info.path) != os.path.abspath(self._src_info.path):
                # 别的源文件声明的类：它的静态初始化在导入模块初始化时已完成
                return
        except (TypeError, ValueError):
            return
        if decl_info.lineno <= self._src_info.lineno:
            return
        cls_name: str = symbol.display_type_name(cls, self._symbol_table)
        if method.bare_name == "__new__":
            raise CompilerException(
                f"Module-level call to constructor of class {cls_name} before its "
                f"declaration (it is declared at line {decl_info.lineno}): "
                f"module-level statements run in source order, so the class and "
                f"its static members are not initialized yet. Move the call after "
                f"the class declaration or call it from a function body.",
                self._src_info)
        method_name: str = symbol.display_function_name(method, self._symbol_table)
        raise CompilerException(
            f"Module-level call to static method {method_name} before the "
            f"declaration of class {cls_name} (it is declared at line "
            f"{decl_info.lineno}): module-level statements run in source order, "
            f"so the class and its static members are not initialized yet. Move "
            f"the call after the class declaration or call it from a function "
            f"body.",
            self._src_info)

    def __call_set_generic_expr(self) -> None:
        """设置泛型调用的泛型表达式。"""
        self.__check_type(self._stack[-1], [expression.VariableRef, expression.AttrOp, expression.ClassRef, expression.TypeRef])
        self.__check_type(self._stack[-2], [definition.GenericCall])
        # noinspection PyUnresolvedReferences
        self._stack[-2].set_generic_expr(self._stack[-1])
        self.__pop()

    def __call_set_return_types(self) -> None:
        """为函数类型引用设置返回值类型。"""
        self.__check_type(self._stack[-1], [expression.TupleTypeRef])
        self.__check_type(self._stack[-2], [expression.FunctionTypeRef])
        # noinspection PyUnresolvedReferences
        self._stack[-2].set_return_types(self._stack[-1])
        self.__pop()

    def __call_set_src_expr(self) -> None:
        """设置对象更新的源表达式。"""
        self.__check_type(self._stack[-1], [expression.Expression])
        self.__check_type(self._stack[-2], [expression.UpdateExpr])
        # noinspection PyUnresolvedReferences
        self._stack[-2].set_src_expr(self._stack[-1])
        self.__pop()

    def __call_set_start(self) -> None:
        """设置切片引用的起始位置。"""
        self.__check_type(self._stack[-1], [expression.Expression])
        self.__check_type(self._stack[-2], [expression.SliceRef])
        # noinspection PyUnresolvedReferences
        self._stack[-2].set_start(self._stack[-1])
        self.__pop()

    def __call_set_step(self) -> None:
        """设置切片引用的步长。"""
        self.__check_type(self._stack[-1], [expression.Expression])
        self.__check_type(self._stack[-2], [expression.SliceRef])
        # noinspection PyUnresolvedReferences
        self._stack[-2].set_step(self._stack[-1])
        self.__pop()

    def __call_set_stmt(self) -> None:
        """为常量定义或条件语句设置语句。"""
        self.__check_type(self._stack[-2], [
            definition.ConstDef, statement.CondStmt, statement.CatchStmt, statement.FinallyStmt, statement.TryStmt
        ])
        self.__check_type(self._stack[-1], [statement.Statement])
        if isinstance(self._stack[-2], definition.ConstDef) and \
                isinstance(self._stack[-1], statement.DeclStmt):
            # 模块级声明语句：登记它声明的模块级变量，供"模块级变量先用后声明"
            # 检查判定声明与读取的先后（见开发疑问记录219二.1）。此处是该语句
            # 的最后一条命令，其表达式里的读取已经全部登记完毕。
            # 嵌套块内声明的变量是局部变量（add_var按作用域级别判定），
            # 不在该表里出现，故不会被误登记为模块级变量。
            self._symbol_table.note_module_global_decl(self._stack[-1].new_variables_ordered)
        # noinspection PyUnresolvedReferences
        self._stack[-2].set_stmt(self._stack[-1])
        self.__pop()

    def __call_pop(self) -> None:
        """丢弃栈顶编译项（如类型定义语句取用后残留的类型引用）。"""
        self.__pop()

    def __call_set_type(self) -> None:
        """为类型转换或类型定义语句设置类型。"""
        self.__check_type(self._stack[-1], [expression.TypeRef])
        self.__check_type(self._stack[-2], [statement.CastOp, statement.TypeDefStmt, expression.ArrayTypeRef])
        # noinspection PyUnresolvedReferences
        self._stack[-2].set_type(self._stack[-1])

    def __call_set_vars(self, cmd: list[str]) -> None:
        """为声明语句设置变量列表（类型和名称交替）。"""
        self.__check_type(self._stack[-1], [statement.DeclStmt])
        var_type_names: list[str] = cmd[::2]
        var_names: list[str] = cmd[1::2]
        is_global: bool = self.__scope_level == 0
        # noinspection PyUnresolvedReferences
        self._stack[-1].set_vars_by_name(var_names, var_type_names, is_global)

    def __call_set_var_value(self) -> None:
        """为声明或赋值语句设置变量的值表达式。"""
        self.__check_type(self._stack[-1], [expression.Expression])
        self.__check_type(self._stack[-2], [statement.DeclStmt, statement.AssignStmt])
        # noinspection PyUnresolvedReferences
        self._stack[-2].set_var_value(self._stack[-1])
        self.__pop()

    def __call_set_decl_func_type(self, cmd: list[str]) -> None:
        """登记当前声明语句书写的函数类型，供初始值按目标类型解析重载名。

        `(int32) -> (int32) f = ov;`的初始值`ov`是重载名：重载名在符号表里
        没有无类型的默认键（见__make_variable_ref的重载分支），不结合声明的
        类型解析不出被引用的是哪个重载。前端在初始值表达式**之前**发出本命令
        （见global_parser._parse_decl_stmt），在语句的值求值结束后发
        CLEAR_DECL_FUNC_TYPE配对清除。类型文本经与声明处同一路径解析
        （TypeRef.from_name），解析失败与原先在语句末尾发TYPE_REF时一致。
        非函数类型（如"元素是函数类型的数组"）也照样登记：配对清除要求
        入栈/出栈严格对应，消费点自行按类型判定（见__make_variable_ref）。
        """
        type_ref: expression.TypeRef = expression.TypeRef.from_name(
            self._src_info, self._symbol_table, " ".join(cmd))
        self._decl_type_stack.append(type_ref.return_type)

    def __call_clear_decl_func_type(self) -> None:
        """清除__call_set_decl_func_type登记的声明类型（配对使用）。"""
        if len(self._decl_type_stack) > 0:
            self._decl_type_stack.pop()

    def __resolve_overload_by_function_type(
            self, var_name: str, declared: symbol.FunctionTypeName) -> Optional[symbol.FunctionName]:
        """按声明处写出的函数类型从同名重载中选出唯一相符的一个（见开发疑问记录240二.3）。

        `(int32) -> (int32) f = ov;`的初始值要按声明的类型选出重载：先以声明的
        参数类型走一次常规重载解析（与调用点同一套规则、同一可见性过滤），再要求
        候选的形参个数与声明一致、能赋给声明的函数类型（与声明检查同一
        convertible_to判据），且自身不是未实例化的泛型（泛型由调用点报定向文案）。
        恰好一个才算成功，否则返回None，由调用点报出候选表。
        """
        candidates: list[symbol.FunctionName] = self._symbol_table.find_functions(
            var_name, list(declared.args), {}, visible_only=True)
        matches: list[symbol.FunctionName] = list(filter(
            lambda f: len(f.type.args) == len(declared.args)
            and len(list(filter(lambda x: x != "", f.type.generic_args_str or []))) == 0
            and f.type.convertible_to(declared, self._symbol_table.symbols),
            candidates))
        return matches[0] if len(matches) == 1 else None

    def __check_type(self, obj: CompilingItem, types: list[type]) -> None:
        """检查编译项是否为指定的类型之一，若不是则抛出异常。"""
        for t in types:
            if isinstance(obj, t):
                return
        raise InternalCompilerException(
            f"{obj.__class__.__name__} is not in expected types: {', '.join(t.__name__ for t in types)}",
            self._src_info
        )

    def __make(self, obj: CompilingItem) -> CompilingItem:
        """将一个编译项压入栈管理机制中，更新执行模式和作用域计数。"""
        self._exec_mode_stack.append(self._exec_mode_stack[-1])
        self._scope_count_stack.append(_ScopeCount.HOLD)
        return obj

    def __make_catch_stmt(self) -> statement.CatchStmt:
        """创建异常处理语句并添加新的作用域。"""
        self._exec_mode_stack.append(self._exec_mode_stack[-1])
        self._scope_count_stack.append(_ScopeCount.INC)
        self._symbol_table.add_scope()
        self._var_state_table.add_scope()
        result = statement.CatchStmt(self._src_info, self._symbol_table, self._var_state_table)
        self._current_catch = result
        return result

    def __make_class(self, cmd: list[str]) -> definition.ClassDef:
        """创建类的定义并添加新的作用域。"""
        self._symbol_table.add_scope()
        self._var_state_table.add_scope()
        self._exec_mode_stack.append(_ExecMode.SQ)
        self._scope_count_stack.append(_ScopeCount.INC)
        result = definition.ClassDef(self._src_info, self._symbol_table, self._symbol_table.namespace, cmd[0], self._var_state_table)
        self._current_class = result.decl
        self._symbol_table.current_cls = result.decl
        return result

    def __make_def_constructor(self, cmd: list[str]) -> definition.ConstructorDef:
        """创建构造函数的定义并添加新的作用域。

        命令中的!DEFAULT标记编译器为"无自定义__new__且无动态属性"的类补的
        默认构造函数（见开发疑问记录196二.3），后端据此判断能否隐式调用父类的
        构造函数（见开发疑问记录197二.3(b)）。
        """
        self._exec_mode_stack.append(_ExecMode.SQ)
        self._scope_count_stack.append(_ScopeCount.INC)
        self._symbol_table.add_scope()
        self._var_state_table.add_scope()
        arg_types_text: str = cmd[1] if len(cmd) > 1 and cmd[1] != _DEFAULT_CTOR_MARK else ""
        construct_def: definition.ConstructorDef = definition.ConstructorDef(
            self._src_info, self._symbol_table, self._var_state_table, self._symbol_table.namespace, cmd[0],
            arg_types_text.split("%") if arg_types_text != "" else [],
            is_default=_DEFAULT_CTOR_MARK in cmd
        )
        return construct_def

    def __make_def_destructor(self, cmd: list[str]) -> definition.DestructorDef:
        """创建析构函数的定义并添加新的作用域。"""
        self._exec_mode_stack.append(_ExecMode.SQ)
        self._scope_count_stack.append(_ScopeCount.INC)
        self._symbol_table.add_scope()
        self._var_state_table.add_scope()
        destructor_def: definition.DestructorDef = definition.DestructorDef(
            self._src_info, self._symbol_table, self._var_state_table, self._symbol_table.namespace, cmd[0]
        )
        return destructor_def

    def __make_def_fn(self, cmd: list[str]) -> definition.FnDef:
        """创建函数（fn）的定义并添加新的作用域。"""
        self._exec_mode_stack.append(_ExecMode.FN)
        self._scope_count_stack.append(_ScopeCount.INC)
        self._symbol_table.add_scope()
        self._var_state_table.add_scope()
        func_name: str = cmd[0]
        is_anonymous: bool = func_name == "!ANONYMOUS"
        arg_types: list[str] = cmd[1].split("%") if len(cmd) > 1 else []
        decl: Optional[symbol.FunctionName] = None
        if is_anonymous:
            # 闭包为匿名函数，无符号表条目：由命令中的类型信息直接构造函数声明
            decl, arg_types = self.__make_anonymous_decl(cmd)
            func_name = decl.name
        fn_def: definition.FnDef = definition.FnDef(
            self._src_info, self._symbol_table, self._var_state_table, self._symbol_table.namespace, func_name,
            arg_types, decl
        )
        fn_def.is_anonymous_closure = is_anonymous
        if fn_def._method_decl is not None and \
                getattr(fn_def._method_decl, "is_extension", False):
            # 类外重载符号（fn形态）：方法体的所属类上下文（见__make_def_sq的同名分支）
            self._current_class = fn_def._method_decl.cls
            self._symbol_table.current_cls = fn_def._method_decl.cls
        return fn_def

    def __make_def_sq(self, cmd: list[str]) -> definition.SqDef:
        """创建函数（sq，语句函数）的定义并添加新的作用域。"""
        self._exec_mode_stack.append(_ExecMode.SQ)
        self._scope_count_stack.append(_ScopeCount.INC)
        self._symbol_table.add_scope()
        self._var_state_table.add_scope()
        func_name: str = cmd[0]
        is_anonymous: bool = func_name == "!ANONYMOUS"
        arg_types: list[str] = cmd[1].split("%") if len(cmd) > 1 else []
        decl: Optional[symbol.FunctionName] = None
        if is_anonymous:
            # 闭包为匿名函数，无符号表条目：由命令中的类型信息直接构造函数声明
            decl, arg_types = self.__make_anonymous_decl(cmd)
            func_name = decl.name
        sq_def: definition.SqDef = definition.SqDef(
            self._src_info, self._symbol_table, self._var_state_table, self._symbol_table.namespace, func_name,
            arg_types, decl
        )
        sq_def.is_anonymous_closure = is_anonymous
        if sq_def._method_decl is not None and \
                getattr(sq_def._method_decl, "is_extension", False):
            # 类外重载符号（0.2，283.txt四.5）：方法体里的`this.成员 = 值;`需要
            # 所属类上下文（AssignStmt的成员赋值目标生成与检查按_current_class
            # 判定）——扩展没有打开的ClassDef，这里按扩展方法的所属类补上，
            # 方法完成（__pop到模块级）时由既有逻辑清空
            self._current_class = sq_def._method_decl.cls
            self._symbol_table.current_cls = sq_def._method_decl.cls
        return sq_def

    def __make_anonymous_decl(self, cmd: list[str]) -> tuple[symbol.FunctionName, list[str]]:
        """为匿名函数（闭包）直接构造函数声明。

        命令格式：MAKE DEF SQ/FN !ANONYMOUS <参数类型%参数名%...>!<返回类型%返回名%...>
        """
        body: str = cmd[1] if len(cmd) > 1 else ""
        arg_part, _, ret_part = body.partition("!")
        arg_items: list[str] = arg_part.split("%") if arg_part else []
        arg_types: list[str] = arg_items[::2]
        arg_names: list[str] = arg_items[1::2]
        ret_items: list[str] = ret_part.split("%") if ret_part else []
        # auto返回类型（闭包的auto返回槽，第276轮见开发疑问记录81）：类型对象直接
        # 取AutoTypeName占位，函数体完成后由SqDef.finish按体内首次赋值的表达式
        # 类型回填签名；具名函数与闭包外的auto仍按符号表查找（报未定义）。
        ret_types: list[TypeName] = [
            symbol.AutoTypeName(self._src_info) if t == "auto" else self._symbol_table[t, None]
            for t in ret_items[::2]]
        ret_names: list[str] = ret_items[1::2]
        decl = symbol.FunctionName(
            self._src_info, self._symbol_table.namespace, self._symbol_table.get_counter(),
            symbol.FunctionTypeName(self._src_info,
                                    [self._symbol_table[t, None] for t in arg_types], ret_types),
            arg_names, ret_names, False
        )
        return decl, arg_types

    def __make_decl_stmt(self, cmd: list[str]) -> statement.DeclStmt:
        """创建变量声明语句。

        本语句的所属函数由当前栈顶（尚未压栈，即本语句的父级编译项）沿父级链
        向上确定，其局部变量名登记表交给声明语句（见开发疑问记录199二.7）：
        函数体作用域与代码块作用域之间不得有同名局部变量。
        """
        parent: Optional[CompilingItem] = self._stack[-1] if len(self._stack) > 0 else None
        return self.__make(statement.DeclStmt(
            self._src_info, self._symbol_table, self._var_state_table,
            self._symbol_table.namespace, NESTED_DECL_MARKER in cmd,
            statement.find_function_scope_names(parent)))

    def __make_stmt_block(self, introduces_c_scope: bool = False,
                          declarations_nested: bool = False) -> statement.BlockStmt:
        """创建语句块（普通块或函数块）并添加新的作用域。

        introduces_c_scope为真表示本块在C层输出`do { ... } while(0);`：块内声明的
        变量在块外（含函数级统一释放处）不可见（见开发疑问记录196）。
        declarations_nested为真表示本块的花括号由所属语句输出（if/try等分支体），
        块内声明的变量同样在块外不可见（见开发疑问记录197二.3）。
        """
        self._exec_mode_stack.append(self._exec_mode_stack[-1])
        self._scope_count_stack.append(_ScopeCount.INC)
        self._symbol_table.add_scope()
        self._var_state_table.add_scope()
        if self._exec_mode_stack[-1] == _ExecMode.FN:
            return statement.FnBlockStmt(self._src_info, self._symbol_table, self._var_state_table,
                                         introduces_c_scope, declarations_nested)
        return statement.BlockStmt(self._src_info, self._symbol_table, self._var_state_table,
                                   introduces_c_scope, declarations_nested)

    def __make_string_literal(self, cmd: list[str]) -> expression.StringLiteral:
        """创建字符串字面量表达式（载荷解码见__decode_string_payload）。"""
        # noinspection PyTypeChecker
        return self.__make(expression.StringLiteral(
            self._src_info, self._symbol_table, self.__decode_string_payload(" ".join(cmd))))

    @staticmethod
    def __decode_string_payload(payload: str) -> str:
        r"""单趟扫描还原STRING_LITERAL命令载荷里的空格编码。

        载荷由前端按"字面量值的一份逃逸写法"编码（见expression_parser.
        _escape_content与_escape_raw_content）：真实空格写成`\s`、反斜杠写成
        `\\`、换行写成`\n`，其余字符（含源文里已识别的转义序列，如`\t`）
        原样写出，由StringLiteral._unescape按转义表还原为实际字符。

        此处只解开命令层的`\s`，且必须单趟从左到右扫描、把`\\`整体跳过：
        `\s`里的s是否表示空格取决于这个反斜杠有没有被转义，拆开看就会错。
        原先对整条载荷做str.replace("\s", " ")，任何"反斜杠+s"都被换成空格：
        "C:\\src"的长度虽是6，第4个码元却是空格而非s（应为115）；r"a\sb"
        的第3个码元同样成了32（见开发疑问记录204五）。
        未识别的转义（如载荷末尾孤立的反斜杠）原样保留。

        :param payload: 前端编码后的字面量载荷。
        :return: `\s`还原为空格、其余原样保留的载荷。
        """
        result: list[str] = []
        index: int = 0
        length: int = len(payload)
        while index < length:
            char: str = payload[index]
            if char == "\\" and index + 1 < length:
                escaped: str = payload[index + 1]
                if escaped == "s":
                    result.append(" ")
                    index += 2
                    continue
                if escaped == "\\":
                    # 转义的反斜杠：整对保留，由StringLiteral._unescape还原为一个反斜杠
                    result.append("\\\\")
                    index += 2
                    continue
            result.append(char)
            index += 1
        return "".join(result)

    def __undefined_name_error(self, var_name: str, cause: Optional[CompilerException] = None) \
            -> CompilerException:
        """构造"表达式里的名字未定义"的编译错误（见开发疑问记录218二.4a）。

        表达式位置的未声明标识符（写错变量名、把cpart里的C函数当Viola函数调用等）
        此前复用符号表查找失败的那条`Type <名> not found`，看起来像"类型找不到"；
        按218二.4a的答复改为`Name <名> is not defined`。**类型位置**（形参/返回值/
        成员声明、`::<T>`的类型实参等）仍用符号表原样的`Type ... not found`。

        :param var_name: 用户书写的名字（源码形式）。
        :param cause: 符号表查找失败抛出的原异常，作为`raise ... from`的原因保留。
        """
        ambiguous: Optional[CompilerException] = \
            self._symbol_table.ambiguous_bare_name_error(var_name)
        if ambiguous is not None:
            # 裸名由两个通配导入导出、且没有内层绑定可遮蔽（开发疑问记录
            # 249二.12）：报"名字歧义"而不是"名字未定义"
            return ambiguous
        from_import_module: Optional[str] = self._symbol_table.from_import_name_hint(var_name)
        if from_import_module is not None:
            # 该名字是源码里某条 `from 模块 import 名字` 显式写出的：模块里没有
            # 这个符号（见开发疑问记录247五·D12）。改前 import 行静默接受，
            # 使用点只报一句看不出与导入有关的"Name ... is not defined"。
            return CompilerException(
                f"Name {var_name} is not defined: module {from_import_module} has no such "
                f"symbol (check the from ... import ... statement).",
                self._src_info)
        return CompilerException(
            f"Name {var_name} is not defined"
            f"{symbol.c_part_call_hint(var_name, self._src_info.path)}.",
            self._src_info)

    def __invisible_name_error(self, var_name: str, invisible: symbol.NamedSymbol) -> CompilerException:
        """构造"名字存在但对本模块源码不可见"的编译错误（见开发疑问记录230二.3）。

        名字只是随被导入模块的符号表复制进来的传递依赖，或编译器隐式导入的
        异常族内置类名：用户没有显式导入它所在的模块，故按"未定义"处理，
        并附上"该导入哪个模块"的提示。
        """
        return CompilerException(
            f"Name {var_name} is not defined: "
            f"{self._symbol_table.invisible_name_hint(invisible)}.",
            self._src_info)

    def __innermost_definition(self) -> Optional[definition.Definition]:
        """取命令栈上最内层的定义项（不在任何定义项内时返回None）。

        定义项即Definition：函数/方法/闭包体（SqDef及其子类）在其体内语句的
        整个构建期间都在栈上，故"最内层的定义项是什么"恰好区分了各段代码的
        求值时机（见__make_variable_ref_with_module_init_check）。
        """
        for item in reversed(self._stack):
            if isinstance(item, definition.Definition):
                return item
        return None

    def __innermost_statement(self) -> Optional[statement.Statement]:
        """取命令栈上最内层的语句项（不在任何语句内时返回None）。

        语句项在其值表达式的整个构建期间都在栈上（值以SET_VAR_VALUE设入语句，
        见__call_set_var_value），故"最内层的语句项"恰好是当前表达式所属的语句。
        用于区分赋值位置的表达式（`f = ov;`，占位等目标类型到达后再解析，
        见开发疑问记录45二.11）与其余位置。
        """
        for item in reversed(self._stack):
            if isinstance(item, statement.Statement):
                return item
        return None

    def __make_variable_ref_with_module_init_check(self, cmd: list[str]) -> expression.Expression:
        """创建变量引用表达式，并在"模块初始化期求值"期间登记其中的模块级变量读取。

        "模块级变量先用后声明"检查（见开发疑问记录219二.1）只覆盖**模块初始化期**
        求值的表达式：模块级语句自身的表达式（最内层定义项是ConstDef，如
        `int a = b;`）与类静态属性的初值表达式（最内层定义项是ClassDef，如
        `class C { public static int s = laterVar; }`）——它们按源码顺序执行。
        函数体/闭包体/泛型模板体/形参默认值/枚举成员初值里的引用要么不在模块
        初始化时执行，要么按函数体处理：它们的最内层定义项是别的Definition
        （SqDef及其子类/EnumDef），故一律不登记，不会被误报。

        **泛型类（模板）的静态属性初值同样查**：泛型实例的初始化文本插回模板
        在源码里的位置（见project.SourceFile._initialize_all_symbols），故它的
        求值位置就是源码顺序，与普通类同口径。实测`class G4::<T> { public static
        int s4 = laterVar + 1; }`且`int laterVar = 41;`在后时，生成的
        `main$G4$s4 = main$laterVar + 1;`排在`main$laterVar = 41;`之前，
        即s4确实读到零值（见scratch_M219/x1_c3b_gstatic与a2_gstatic_later）。

        标志由本方法置位（而非在VariableRef里判定）：命令栈只有编译器虚拟机
        持有，而VariableRef是用户书写的标识符引用的唯一构造入口，标志在那里
        生效即可覆盖全部引用（见expression.VariableRef.__init__）。
        """
        innermost: Optional[definition.Definition] = self.__innermost_definition()
        is_module_init: bool = isinstance(innermost, (definition.ConstDef, definition.ClassDef))
        previous: bool = self._symbol_table.is_module_init_read
        self._symbol_table.set_module_init_read(is_module_init)
        try:
            return self.__make_variable_ref(cmd)
        finally:
            self._symbol_table.set_module_init_read(previous)

    def __make_variable_ref(self, cmd: list[str]) -> expression.Expression:
        """创建变量引用表达式，根据作用域级别决定是全局变量还是局部变量。"""
        var_type_name = " ".join(cmd[:-1])
        var_name: str = cmd[-1]
        # 前端把裸名按导入表改写为限定名时附带原裸名（见utils.name_marks与
        # 开发疑问记录252二.4）：只有这种改写名允许内层同名绑定遮蔽；用户
        # 显式书写的限定名不做遮蔽。此后一律使用改写后的限定名。
        shadow_name: Optional[str] = None
        if is_rewritten_name(var_name):
            shadow_name, var_name = split_rewritten_name(var_name)
        if var_name == "_":
            # 丢弃变量只能作为赋值目标（见statement的$_discard$处理），不能读取
            # （0.1计划"`_`不可被读取"）。判别放在查表之前：`_`在符号表里没有
            # 条目，原先落到下面的"按名解析函数"分支，报出的是与真实原因无关的
            # `Name _ is not defined.`（第280轮审计补；下方FunctionName分支之后
            # 的同一判据因该分支先行报错而不可达）。
            raise CompilerException("The discard variable '_' can not be read.", self._src_info)
        overloaded_func: Optional[symbol.FunctionName] = None
        # noinspection PyTypeChecker
        # noinspection PyUnresolvedReferences
        if var_type_name != "auto":
            var_type = self._symbol_table[var_type_name, None]
            self._symbol_table.check_module_access(var_type)
        else:
            # 名字存在但对源码不可见（未显式导入的模块的传递依赖，或隐式导入的
            # 异常族内置类名）：先按"名字未定义 + 该导入哪个模块"报出
            # （见开发疑问记录230二.3）。必须在下面的try之外：那个except按
            # "名字未定义"兜底，会把这条更精确的报错吞掉
            invisible_hit: Optional[symbol.NamedSymbol] = \
                self._symbol_table.get_ignoring_visibility(
                    var_name, None, shadow_name)
            if invisible_hit is not None and self._symbol_table.is_source_visible(invisible_hit):
                invisible_hit = None
            if invisible_hit is not None:
                raise self.__invisible_name_error(var_name, invisible_hit)
            try:
                var_type = self._symbol_table.lookup_rewritten(var_name, shadow_name) \
                    if shadow_name is not None else self._symbol_table[var_name, None]
            except CompilerException as name_error:
                if var_name == "__new__" and self._current_class is not None and "__new__" in map(
                        lambda x: x[0], self._current_class.methods.keys()):
                    # 构造函数调用：解析到当前类自身定义的__new__方法
                    for (m_name, _), method in self._current_class.methods.items():
                        if m_name == "__new__" and method.cls.name == self._current_class.name:
                            expr = expression.VariableRef(self._src_info, self._symbol_table, method.as_function())
                            self.__make(expr)
                            return expr
                    raise self.__undefined_name_error(var_name, name_error)
                # 重载函数没有默认查找键：结合**正在构建的那个调用**的参数类型解析
                # 具体重载（见__pending_call：被调方引用的命令未必紧跟在调用之后，
                # 如模块路径写法`pkg.fn(...)`的实参先于被调方引用入栈）。
                # 判断顺序与原先一致：栈顶是"被调方待定"的调用时直接用它；栈顶是
                # 泛型调用项时交给下面的分支（`f::<T>(...)`不是重载解析）；两者都
                # 不是时才向下找（模块路径写法的形状）。
                top_item: object = self._stack[-1] if len(self._stack) > 0 else None
                call: Optional[expression.CallOp] = None
                if isinstance(top_item, expression.CallOp) and top_item._func_expr is None:
                    call = top_item
                elif isinstance(top_item, definition.GenericCall):
                    call = None
                else:
                    call = self.__pending_call()
                if call is not None:
                    # 泛型函数不做类型推断：该名称下只有泛型声明时必须显式给出类型
                    # 实参。先给出可理解的报错，否则会落到下面的find_functions按实参
                    # 类型名查表——实参类型名（如函数类型的C名）在符号表中没有条目，
                    # 报出与真实原因无关的"Type function.S..._E not found"
                    # （见开发疑问记录204五）
                    # 报错文本与expression.py中同义的报错（CallOp的泛型函数分支、
                    # 泛型方法分支）逐字一致：手册"泛型函数与泛型方法"一节记的是
                    # 这一句，三处必须同步改动（见开发疑问记录204五）
                    if self.__is_generic_only(var_name):
                        raise CompilerException(
                            f"Function {var_name} is generic: explicit type arguments are required "
                            f"(write {var_name}::<T>(...)).",
                            self._src_info)
                    if self.__is_callee_position():
                        # 被调方位置：先把实参里的"重载名占位"按本函数声明的形参
                        # 类型解出——本函数自身是重载名时，下面这一步的
                        # find_functions正要读实参类型（见开发疑问记录45二.10）
                        call.resolve_arg_overloads(var_name, self._symbol_table)
                    else:
                        # **实参位置**的重载名（`call(ov, 41)`的`ov`）：不能按外层
                        # 调用已有的实参类型解析——外层调用与`ov`无关，`ov`只是它
                        # 的一项实参（改前正是这么解析的，也就报出了与真实原因无关的
                        # `No matching overload: ov()`，见开发疑问记录45二.10）。
                        # 名字确为多声明时先建占位，等被调方解析出来后再按形参类型
                        # 解析；不是多声明时按原路径处理（0个候选→未定义等）
                        same_name: list[symbol.FunctionName] = \
                            self._symbol_table.find_functions_by_name(var_name)
                        if len(same_name) >= 2:
                            placeholder: expression.DeferredOverloadRef = \
                                expression.DeferredOverloadRef(
                                    self._src_info, self._symbol_table, var_name, same_name)
                            self.__make(placeholder)
                            return placeholder
                    # 泛型特化（278轮）：**被调方位置**且实参类型含泛型参数的按名
                    # 重载调用推迟到实例化解析。模板体内的`hashOf(key)`（key的类型
                    # 是T）此刻无从选择重载——占位泛型参数对任何形参类型都按可转换
                    # 放行：多个候选时全部命中（报与真实原因无关的Ambiguous call），
                    # 单候选时更糟，会静默把每个实例都调到那一条上（K=int32的实例
                    # 调到h(int64)，靠隐式转换掩盖了错误的特化）。记下名字推迟后，
                    # 实例化副本按具体类型重做解析（见
                    # expression.CallOp._resolve_deferred_overload_call）。只判被调
                    # 方位置：实参位置的重载名走占位机制（按被调方声明的形参类型
                    # 解析，见DeferredOverloadRef），与本判据无关。
                    if self.__is_callee_position():
                        # 谓词对未解出的实参占位（DeferredOverloadRef，见45二.10）
                        # 读不到类型：那种实参由set_func开头的占位解析按被调方声明
                        # 形参类型处理（推迟判定不能替它抢报），此处按"不含模板
                        # 占位"处理、照常走下面的解析
                        try:
                            deferred_overload: bool = any(
                                symbol.type_contains_template_placeholder(t)
                                for t in [*call.arg_types, *call.kwarg_types.values()])
                        except CompilerException:
                            deferred_overload: bool = False
                    else:
                        deferred_overload: bool = False
                    if deferred_overload:
                        same_name: list[symbol.FunctionName] = \
                            self._symbol_table.find_functions_by_name(var_name)
                        if len(same_name) == 0:
                            raise self.__undefined_name_error(var_name, name_error)
                        # 占位引用同一名字下的第一条声明，仅供命令流入栈；真正的
                        # 被调方身份由set_func按deferred_overload_call_name推迟
                        # （不绑定到这条声明），见expression.CallOp.set_func
                        callee_ref: expression.VariableRef = expression.VariableRef(
                            self._src_info, self._symbol_table, same_name[0])
                        callee_ref.deferred_overload_call_name = var_name
                        expr: expression.VariableRef = callee_ref
                        self.__make(expr)
                        return expr
                    # 实参类型按**类型对象**交给find_functions（它两者都接受）：
                    # 原先取`.name`再查符号表，空数组字面量的类型名是内部占位
                    # `empty`，查不到而报"Type empty not found"——`pick([])`
                    # （pick有int32[]/string[]两个重载）连唯一可行的候选都选不出；
                    # 数组、元组、函数类型的C名同样在符号表里没有条目
                    # （见开发疑问记录264五·D30）。
                    funcs = self._symbol_table.find_functions(
                        var_name,
                        call.arg_types,
                        call.kwarg_types,
                        # 只认"对本模块源码可见"的候选：别的模块的传递依赖
                        # （本模块没显式导入那个模块）不参与解析
                        # （见开发疑问记录230二.3）
                        visible_only=True
                    )
                    if len(funcs) == 1:
                        overloaded_func = funcs[0]
                        var_type = overloaded_func
                    elif len(funcs) > 1:
                        # 多个重载都能接受这组实参：原先与"名字未定义"共用同一条
                        # 报错（`Name <名> is not defined.`），名字明明存在，用户
                        # 会去查拼写与import，看不到真实原因——而**方法**的同一情形
                        # 早就有`Ambiguous method call: ... (candidates: ...)`。此处
                        # 给出自由函数的对应形状并列出候选（见开发疑问记录229五.2）。
                        # 函数名与类型名都按源码写法给出（见display_function_name/
                        # display_type_name）。
                        candidates: str = ", ".join(
                            f"{symbol.display_function_name(f, self._symbol_table)}"
                            f"({', '.join(symbol.display_type_name(t, self._symbol_table) for t in f.type.args)})"
                            for f in funcs)
                        raise CompilerException(
                            f"Ambiguous call: {var_name}(...) (candidates: {candidates})",
                            self._src_info)
                    else:
                        # 0个候选：名字可能根本不存在，也可能存在但没有一个重载
                        # 接受这组实参。此前两者共用`Name <名> is not defined.`
                        # （见开发疑问记录229五.2），名字明明存在时会把用户引向
                        # 拼写与import。现在按"只看名字"的同名重载集合区分：一个
                        # 同名函数都没有仍是名字未定义，否则列出全部同名重载
                        # （见开发疑问记录230一.33）。
                        same_name: list[symbol.FunctionName] = \
                            self._symbol_table.find_functions_by_name(var_name)
                        if len(same_name) == 0:
                            raise self.__undefined_name_error(var_name, name_error)
                        candidates: str = ", ".join(
                            f"{symbol.display_function_name(f, self._symbol_table)}"
                            f"({', '.join(symbol.display_type_name(t, self._symbol_table) for t in f.type.args)})"
                            for f in same_name)
                        # 关键字实参一并列出（见开发疑问记录44二.6的答复"可以"）：
                        # 与方法路径的`Method not found`同一口径——只列位置实参时，
                        # 用户看不出这次调用其实还写了关键字实参（`f(nope = 1)`报
                        # `No matching overload: f()`，看上去像零实参调用）。
                        actual_args: str = ", ".join(
                            [symbol.display_type_name(t, self._symbol_table)
                             for t in call.arg_types]
                            + [f"{name} = {symbol.display_type_name(t, self._symbol_table)}"
                               for name, t in call.kwarg_types.items()])
                        raise CompilerException(
                            f"No matching overload: {var_name}({actual_args}) "
                            f"(candidates: {candidates})",
                            self._src_info)
                elif isinstance(top_item, definition.GenericCall):
                    # 泛型调用：按名称取第一个同名泛型函数（重载按类型参数数量
                    # 在GenericCall.finish中进一步解析）
                    for (k_name, _), v in self._symbol_table.symbols.items():
                        if k_name == var_name and isinstance(v, symbol.FunctionName) and \
                                v.type.generic_args_str is not None and \
                                self._symbol_table.is_source_visible(v):
                            overloaded_func = v
                            var_type = overloaded_func
                            break
                    if overloaded_func is None:
                        raise self.__undefined_name_error(var_name, name_error)
                else:
                    # 函数作为值使用（如 f = twice）：按名称查找唯一重载
                    # （同样只认源码可见的候选，见开发疑问记录230二.3）
                    funcs = self._symbol_table.find_functions(var_name, [], {}, visible_only=True)
                    if len(funcs) == 0:
                        # 无实参的这次解析会滤掉带必填形参的重载（find_functions里
                        # "未被实参覆盖的形参须有默认值"那条过滤）：函数值使用时没有
                        # 实参可依，按"只看名字"的同名集合取，把"名字不存在"与"名下
                        # 有重载/泛型声明"区分开（见开发疑问记录240二.3）
                        funcs = self._symbol_table.find_functions_by_name(var_name)
                    if len(funcs) == 1 and len(list(filter(
                            lambda x: x != "", funcs[0].type.generic_args_str or []))) > 0:
                        # 未实例化的泛型函数不能当值用：原先报在**声明处**的
                        # `Generic argument is not instantiated.`（渲染函数类型时才
                        # 失败，位置指向g的声明行），与本次使用无关。改在使用处报出，
                        # 并给出可行的写法（见开发疑问记录240二.3）
                        raise CompilerException(
                            f"Function {var_name} is generic: it can not be used as a value "
                            f"before instantiation (write the explicit function type with type "
                            f"arguments, e.g. `(int32) -> (int32) f = {var_name}::<int32>;`).",
                            self._src_info)
                    if len(funcs) == 1:
                        overloaded_func = funcs[0]
                        var_type = overloaded_func
                    elif len(funcs) > 1:
                        # 重载名不能当值用（不知道选哪个）：原先与"名字未定义"共用
                        # `Name ov is not defined.`，名字其实存在。声明处写了函数类型
                        # 时（`(int32) -> (int32) f = ov;`，前端在初始值之前发
                        # SET_DECL_FUNC_TYPE登记，见__call_set_decl_func_type）按它
                        # 选出唯一重载；赋值位置（`(int32) -> (int32) f; f = ov;`）
                        # 先建占位、等目标入栈后再按目标的声明类型解析（见下）；否则
                        # 给出定向文案与候选表（见开发疑问记录240二.3、45二.11）
                        if self.__is_default_value_position():
                            # 默认参数值的位置（`fn f(int32 x, (int32) -> (uint64) g = h)`）：
                            # 值之后是CALL SET_DEFAULT_PARAM，声明的形参类型在
                            # SqDef.set_default_param里给出——先建占位、那里按形参
                            # 声明类型解析（第279轮审计补，见开发疑问记录84）。泛型
                            # 函数的默认值类型含T时模板上解不出，由
                            # _instantiate_default_value_expressions在实例化后按
                            # 具体类型再解。
                            default_placeholder: expression.DeferredOverloadRef = \
                                expression.DeferredOverloadRef(
                                    self._src_info, self._symbol_table, var_name, funcs)
                            self.__make(default_placeholder)
                            return default_placeholder
                        resolved: Optional[symbol.FunctionName] = None
                        declared: Optional[symbol.TypeName] = \
                            self._decl_type_stack[-1] if len(self._decl_type_stack) > 0 else None
                        current: Optional[statement.Statement] = self.__innermost_statement()
                        if isinstance(declared, symbol.FunctionTypeName) \
                                and symbol.type_is_fully_concrete(declared) \
                                and isinstance(current, statement.DeclStmt):
                            resolved = self.__resolve_overload_by_function_type(var_name, declared)
                        if resolved is None and isinstance(current, (statement.AssignStmt, statement.DeclStmt)):
                            # 赋值位置的右值：目标类型在值的命令**之后**才随
                            # ADD_VAR_NAME到达（见global_parser._parse_assign_stmt），
                            # 此刻解析不出唯一重载。先建占位，目标入栈后按目标的
                            # 声明类型解析（见AssignStmt.resolve_deferred_value_overloads
                            # 与__call_add_var_name）；解不出时任何取用报定向文案
                            # （见DeferredOverloadRef._value）。
                            # 声明位置的初始值同理（目标类型随ADD_VAR到达，见
                            # DeclStmt.resolve_deferred_value_overloads与
                            # __call_add_var）：函数类型的声明由SET_DECL_FUNC_TYPE
                            # 提前解析（上面resolved非空），这里覆盖的是
                            # `int32 x = ov;`这类声明——目标不是函数类型时按
                            # "占位永远解不出"报出定向文案（探索发现o10_wrongtype）
                            placeholder: expression.DeferredOverloadRef = \
                                expression.DeferredOverloadRef(
                                    self._src_info, self._symbol_table, var_name, funcs)
                            self.__make(placeholder)
                            return placeholder
                        if resolved is not None:
                            overloaded_func = resolved
                            var_type = resolved
                        else:
                            candidates: str = ", ".join(
                                f"{symbol.display_function_name(f, self._symbol_table)}"
                                f"({', '.join(symbol.display_type_name(t, self._symbol_table) for t in f.type.args)})"
                                for f in funcs)
                            raise CompilerException(
                                f"Function {var_name} has multiple overloads: it can not be used "
                                f"as a value before choosing one (write the explicit function type "
                                f"to choose, e.g. `(int32) -> (int32) f = {var_name};`; "
                                f"candidates: {candidates}).",
                                self._src_info)
                    else:
                        raise self.__undefined_name_error(var_name, name_error)
        if overloaded_func is not None:
            self._symbol_table.check_module_access(overloaded_func)
            expr: expression.VariableRef = expression.VariableRef(self._src_info, self._symbol_table, overloaded_func)
            self.__make(expr)
            return expr

        if isinstance(var_type, symbol.FunctionName):
            # 未实例化的泛型函数不能当值用（`auto f = g;`）：原先报在**声明处**的
            # `Generic argument is not instantiated.`（渲染函数类型时才失败，位置
            # 指向g的声明行）。此处在使用处报出，并给出可行的写法；调用位置
            # （`g(1)`、`g::<int32>`）不在此列，由泛型调用的既有检查处理
            # （见开发疑问记录240二.3）
            if len(list(filter(lambda x: x != "", var_type.type.generic_args_str or []))) > 0 \
                    and self.__is_function_value_usage():
                raise CompilerException(
                    f"Function {var_name} is generic: it can not be used as a value "
                    f"before instantiation (write the explicit function type with type "
                    f"arguments, e.g. `(int32) -> (int32) f = {var_name}::<int32>;`).",
                    self._src_info)
            # 泛型特化（278轮）：被调方位置且实参类型含泛型参数时同样推迟。
            # 只有一条声明的函数在符号表里有"无类型"默认键，正常查表就命中、
            # 不走上面的重载分支；若在这里直接绑定，模板上占位泛型参数对形参
            # 类型"可转换"放行，每个实例都会静默落到这一条上（K=string的实例
            # 调到h(int64)，靠隐式转换掩盖了错误的特化）。机制与重载分支的
            # 推迟相同：占位引用按名推迟（此刻栈顶正是"被调方待定"的调用），
            # 实例化副本重做解析（见expression.CallOp._resolve_deferred_overload_call）。
            if self.__is_callee_position():
                pending: object = self._stack[-1] if len(self._stack) > 0 else None
                if isinstance(pending, expression.CallOp) and pending._func_expr is None:
                    # 谓词对未解出的实参占位（DeferredOverloadRef）读不到类型：
                    # 那种实参由set_func开头的占位解析处理（推迟判定不能替它
                    # 抢报），此处按"不含模板占位"处理
                    try:
                        deferred_overload: bool = any(
                            symbol.type_contains_template_placeholder(t)
                            for t in [*pending.arg_types, *pending.kwarg_types.values()])
                    except CompilerException:
                        deferred_overload: bool = False
                    if deferred_overload:
                        deferred_ref: expression.VariableRef = expression.VariableRef(
                            self._src_info, self._symbol_table, var_type)
                        deferred_ref.deferred_overload_call_name = var_name
                        expr: expression.VariableRef = deferred_ref
                        self.__make(expr)
                        return expr
            # 函数引用（如import导入的原生函数按限定名注册）：直接引用函数符号
            self._symbol_table.check_module_access(var_type)
            expr = expression.VariableRef(self._src_info, self._symbol_table, var_type)
            self.__make(expr)
            return expr
        if var_name == "_":
            raise CompilerException("The discard variable '_' can not be read.", self._src_info)
        if var_name == "__new__" and self._current_class is not None and "__new__" in map(
                lambda x: x[0], self._current_class.methods.keys()):
            # 构造函数调用：解析到当前类的__new__方法
            for (m_name, _), method in self._current_class.methods.items():
                if m_name == "__new__":
                    expr = expression.VariableRef(self._src_info, self._symbol_table, method.as_function())
                    self.__make(expr)
                    return expr
        var_entry: Optional[symbol.NamedSymbol] = None
        if shadow_name is not None:
            # 前端改写名：按遮蔽后的解析结果取符号（见lookup_rewritten与
            # 开发疑问记录252二.4）——显式限定名的原判据只看表里有没有该键，
            # 改写名被内层绑定遮蔽时表里并没有这个键
            var_entry = self._symbol_table.get_ignoring_visibility(
                var_name, None, shadow_name)
        elif (var_name, None) in self._symbol_table:
            var_entry = self._symbol_table.get_ignoring_visibility(var_name)
        if var_entry is not None:
            # 取符号时不做可见性过滤（见get_ignoring_visibility）：不可见时的
            # 报错由下一段给出（比__getitem__的"Type ... not found"更贴切）
            var = var_entry
            if var is None:
                var = self._symbol_table[var_name, None]
            if not self._symbol_table.is_source_visible(var):
                # 名字存在但对源码不可见（别模块的传递依赖，或未显式导入的
                # 异常族内置类名）：按"名字未定义"报出，并附上该导入哪个模块
                # （见开发疑问记录230二.3）
                raise self.__invisible_name_error(var_name, var)
            self._symbol_table.check_module_access(var)
            # noinspection PyTypeChecker
            if isinstance(var, symbol.VariableName):
                expr = expression.VariableRef(self._src_info, self._symbol_table, var)
            elif isinstance(var, symbol.TupleTypeName):
                # 元组类型名（`unit`是空元组类型）出现在值/语句位置：与`int;`同口径
                # 报用户级错误（见开发疑问记录211二.1）。原先它落进下面的ClassName
                # 分支被当成ClassRef，于是`unit;`被静默接受为无操作语句——同为
                # "类型名当值用"，与int/其它类型名的口径不一致。
                # 注意放在ClassName之前：TupleTypeName是ClassName的子类。
                raise CompilerException(
                    f"Type name '{var_name}' can not be used as a value: a type name is not an "
                    f"expression or a statement (unit is the empty tuple type '()' and has no "
                    f"value to use).",
                    self._src_info
                )
            elif isinstance(var, symbol.ClassName):
                expr = expression.ClassRef(self._src_info, self._symbol_table, var)
            elif isinstance(var, symbol.EnumName):
                # 枚举名：以类型引用出现，供Color.RED这类成员访问使用
                # （见开发疑问记录160）
                expr = expression.TypeRef(self._src_info, self._symbol_table, var)
            elif isinstance(var, symbol.TypeName):
                # 名字解析到的是**类型**（TypeName）而不是值：用户把类型名写在了
                # 表达式或语句位置（`int;`、`f(int)`、`int x = int;`、`x = int;`、
                # `unit;`等）。拒绝是对的，但原先报InternalCompilerException，
                # 用户看到"please report this exception"却无从判断哪里写错
                # （见开发疑问记录210二.10）。用户源码触发的错误一律给用户级报错：
                # 指明类型名不能作为值使用，并给出该类型的可用写法
                raise CompilerException(
                    f"Type name '{var_name}' can not be used as a value: a type name is not an "
                    f"expression or a statement (to declare a variable of this type write "
                    f"'{var_name} <name>;').",
                    self._src_info
                )
            else:
                # 其余符号种类（命名空间名等）出现在值位置只可能来自命令流与符号
                # 表不一致，属编译器内部状态
                raise InternalCompilerException(
                    f"{var_name} is not a variable name or a class name",
                    self._src_info
                )
            self.__make(expr)
            return expr
        if isinstance(var_type, symbol.TypeName):
            # Composite/generic types (notably `Box::<T>`) are resolved through the
            # type-name parser rather than a bare `(name, None)` symbol-table entry.
            # If such a type is used as a constructor target or member receiver, it is
            # a TypeRef/ClassRef—not a local variable whose source name happens to be
            # `Box::<T>`. Treating it as a LocalVariableName produced undeclared C
            # expressions such as `Box::<int32>` in reference-count cleanup.
            if isinstance(var_type, symbol.ClassName) and (
                    self.__is_callee_position() or self.__is_attribute_caller_position()):
                expr = expression.ClassRef(self._src_info, self._symbol_table, var_type)
                self.__make(expr)
                return expr
            raise CompilerException(
                f"Type name '{var_name}' can not be used as a value: a type name is not an "
                f"expression or a statement (write a variable declaration of this type "
                f"instead).",
                self._src_info)
        if self.__scope_level == 0:
            var: symbol.VariableName = symbol.GlobalVariableName(self._src_info, self._symbol_table.namespace, var_name, var_type)
        else:
            var = symbol.LocalVariableName(self._src_info, var_name, var_type)
        expr: expression.VariableRef = expression.VariableRef(self._src_info, self._symbol_table, var)
        self.__make(expr)
        return expr

    def __pending_call(self) -> Optional[expression.CallOp]:
        """取栈上**最内层**"还没解析出被调方"的调用表达式（没有则None）。

        重载函数的符号表里没有"无类型"的默认键（见symbol._read_func_decl），
        解析要按本次调用的实参类型来（见__make_variable_ref的重载分支）。原先只看
        `self._stack[-1]`，要求"被调方引用的命令紧跟在`MAKE EXPR CALL_OP`之后"：
        前端对裸名与被import改写的名字确实如此，但**模块路径写法**
        （`viola.math.min(...)`、`lib.pick(...)`）把实参先入栈、被调方引用最后入栈，
        栈顶因此是最后一个实参而不是那个CallOp——重载函数于是完全解析不到，报
        `Name viola.math.min is not defined.`（见开发疑问记录31.txt：同一形状在
        226轮之前就存在，本轮math的min/max重载让它常见）。

        向下找最近的"被调方待定"的CallOp即可（栈上位于其后的都是本次调用的实参，
        见CallOp.arg_types）；遇到定义项/语句项就停——那说明栈上再往下的调用不属于
        当前位置。
        """
        for item in reversed(self._stack):
            if isinstance(item, expression.CallOp):
                if item._func_expr is None:
                    return item
                continue
            if isinstance(item, (definition.Definition, statement.Statement)):
                break
        return None

    def __is_function_value_usage(self) -> bool:
        """判断当前命令栈位置是"函数名当值用"还是"调用/泛型实例化的被调方"。

        与被调方解析同一口径（见__make_variable_ref的重载分支）：栈顶是"被调方
        待定"的调用项、栈顶是泛型调用项（`g::<T>`的实例化，值位置合法）、或向下
        最近的待定调用项（模块路径写法的实参先入栈）时是调用；其余是当值用。
        用于"未实例化的泛型函数不能当值用"的定向报错（见开发疑问记录240二.3）：
        调用位置（`g(1)`）由泛型调用的既有检查处理，不在此列。
        """
        top_item: Optional[CompilingItem] = self._stack[-1] if len(self._stack) > 0 else None
        if isinstance(top_item, definition.GenericCall):
            return False
        if isinstance(top_item, expression.CallOp) and top_item._func_expr is None:
            return False
        return self.__pending_call() is None

    def __is_callee_position(self) -> bool:
        """判断当前命令位置是否是某次调用的**被调方引用**（而不是某项实参）。

        前端命令流里实参先于被调方（MAKE EXPR CALL_OP、每个实参后跟
        CALL ADD_ARG、被调方引用、CALL SET_FUNC，见__parse_postfix_chain）。
        两种位置的后续命令因此不同：被调方引用之后是CALL SET_FUNC，实参引用
        之后是CALL ADD_ARG。向前看第一条非空、非SET_INFO（源码位置更新）的
        命令即可区分（见开发疑问记录45二.10）。
        """
        for line in self._cmd_lines[self._line_index + 1:]:
            # 与_exec_line同一口径：行首缩进与行尾空白都不算内容
            stripped: str = line.lstrip(" \t").rstrip(" \r\n")
            if not stripped or stripped.startswith("SET_INFO"):
                continue
            return stripped.startswith("CALL SET_FUNC")
        return False

    def __is_default_value_position(self) -> bool:
        """判断当前命令位置是否是默认参数值的表达式（其后是CALL SET_DEFAULT_PARAM）。

        默认参数值里写重载名（`fn f(int32 x, (int32) -> (uint64) g = h)`）时，
        解析`h`此刻没有赋值目标可依（见__make_variable_ref的"函数作为值使用"
        分支）：向前看第一条非空、非SET_INFO命令是否为CALL SET_DEFAULT_PARAM
        即可把"重载名占位交给set_default_param按形参声明类型解析"这条路径
        与"真正的值使用"区分开（第279轮审计补，见开发疑问记录84）。
        """
        for line in self._cmd_lines[self._line_index + 1:]:
            stripped: str = line.lstrip(" \t").rstrip(" \r\n")
            if not stripped or stripped.startswith("SET_INFO"):
                continue
            return stripped.startswith("CALL SET_DEFAULT_PARAM")
        return False

    def __is_attribute_caller_position(self) -> bool:
        """判断当前类型引用是否紧随CALL SET_CALLER（类名上的静态成员/方法）。

        普通名字引用在这里通常已有符号表键；解析出的复合泛型类型（如
        `Box::<int32>.staticMethod()`）没有裸名键，需要与构造调用一样保留为
        ClassRef，交给AttrOp按类型接收者解析。
        """
        for line in self._cmd_lines[self._line_index + 1:]:
            stripped: str = line.lstrip(" \t").rstrip(" \r\n")
            if not stripped or stripped.startswith("SET_INFO"):
                continue
            return stripped.startswith("CALL SET_CALLER")
        return False

    def __is_generic_only(self, name: str) -> bool:
        """判断某个名称在符号表中是否只有泛型函数声明（模板）。

        name: 调用点书写的函数名（可能已被前端改写为限定名）。
        用于在调用泛型函数却未给出类型实参时给出可理解的报错：泛型函数不做类型
        推断，故"名下有泛型声明、且没有任何非泛型声明"时一定是漏写了`::<...>`。
        同名既有非泛型声明又有泛型声明时返回False，让按实参类型解析重载的原有
        路径去处理（见开发疑问记录204五）。
        """
        bare: str = strip_trailing_overload_suffix(name)
        has_generic: bool = False
        for (k_name, _), v in self._symbol_table.symbols.items():
            if not isinstance(v, symbol.FunctionName):
                continue
            generic_decl: bool = len(list(filter(lambda x: x != "", v.type.generic_args_str or []))) > 0
            if generic_decl and (k_name == name or strip_trailing_overload_suffix(v.raw_name) == bare):
                has_generic = True
            elif not generic_decl and k_name == name:
                # 同名存在非泛型声明（含泛型函数的实例）：本次要调用的可能就是它，
                # 交给按实参类型解析重载的原有路径处理
                return False
        return has_generic

    def __pop(self) -> None:
        """从编译栈中弹出栈顶元素，恢复执行模式和作用域状态。"""
        self._stack.pop()
        self._exec_mode_stack.pop()
        scope = self._scope_count_stack.pop()
        if scope == _ScopeCount.INC:
            self._symbol_table.clear_temporaries()
            self._var_state_table.pop_scope()
        if len(self._scope_count_stack) == 1:
            self._current_class = None
            self._symbol_table.current_cls = None

    @property
    def __scope_level(self) -> int:
        """获取当前作用域级别。"""
        return sum(map(lambda x: x.value, self._scope_count_stack))
        
