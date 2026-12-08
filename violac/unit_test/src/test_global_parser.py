# -*- coding: utf-8 -*-
"""Unit tests for the GlobalParser class in violac.src.frontend.global_parser."""

import sys
import os
import unittest
from unittest.mock import patch, mock_open, MagicMock, PropertyMock

# Add source path for imports
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "violac", "src")))

# Mock the global logger controller to prevent file-handler errors
import utils.logger as logger_module
_mock_controller = MagicMock()
_mock_controller.log_level = 100  # Higher than all levels, suppresses output
logger_module.LOGGER_CONTROLLER = _mock_controller

from utils.fsm import Token
from utils.source_info import SourceInfo, VIOLA_INIT
from utils.task import TaskResult, TaskResultState
from utils.compiler_params import COMPILER_PARAMS
from frontend.global_parser import GlobalParser
# 表达式解析器复用全局解析器的记号处理与位置信息（见TestUpdateBlockExpression），
# 词法分析器用于把这些用例的源文本切成真实记号。
from frontend.expression_parser import ExprParser
from frontend.lexer import Lexer
from frontend.utils import ParsingResult, ParserGenericTable


def _make_token(text: str, types: list[str],
                start_line: int = 1, start_col: int = 1,
                end_line: int = 1, end_col: int = 1) -> Token:
    """Helper to create a Token with specific source info."""
    src = SourceInfo("<test>")
    src.set_loc(start_line, start_col, end_line, end_col)
    return Token(text, types, src)


def _make_id_token(name: str, col: int = 1) -> Token:
    """Helper to create an IDENTIFIER token."""
    return _make_token(name, ["IDENTIFIER"], start_col=col, end_col=col + len(name) - 1)


def _make_kw_token(keyword: str, col: int = 1) -> Token:
    """Helper to create a keyword token."""
    return _make_token(keyword, [keyword.upper()], start_col=col, end_col=col + len(keyword) - 1)


def _make_punct_token(text: str, ptype: str, col: int = 1) -> Token:
    """Helper to create a punctuation token."""
    return _make_token(text, [ptype], start_col=col, end_col=col)


def _make_eof_token() -> Token:
    """Helper to create an EOF token."""
    return _make_token("", ["_EOF"])


class TestGlobalParserInit(unittest.TestCase):
    """Tests for GlobalParser.__init__."""

    def test_init_sets_workspace(self):
        """Should set the workspace path."""
        parser = GlobalParser("./test/workspace")
        self.assertEqual(parser._workspace, os.path.abspath("./test/workspace"))

    def test_init_initializes_empty_tokens(self):
        """Should initialize with empty token list."""
        parser = GlobalParser("/test/workspace")
        self.assertEqual(parser._tokens, [])
        self.assertEqual(parser._tokens_num, 0)
        self.assertEqual(parser._current, 0)

    def test_init_initializes_empty_structures(self):
        """Should initialize imports, symbol types, tasks as empty."""
        parser = GlobalParser("/test/workspace")
        self.assertEqual(parser._imports, {})
        self.assertEqual(parser._symbol_types, {})
        self.assertEqual(parser._tasks, [])
        self.assertEqual(parser._expr_count, 0)
        self.assertEqual(parser._expr_tokens, [])

    def test_init_creates_generic_table(self):
        """Should create a ParserGenericTable."""
        parser = GlobalParser("/test/workspace")
        self.assertIsInstance(parser._parser_generic_table, ParserGenericTable)

    def test_init_sets_source_info_to_viola_init(self):
        """Source info should be VIOLA_INIT initially."""
        parser = GlobalParser("/test/workspace")
        self.assertEqual(parser._src_info.path, "<viola_init>")


class TestGlobalParserTokenNavigation(unittest.TestCase):
    """Tests for token navigation methods (_next, _back, _get_current, etc.)."""

    def setUp(self):
        self.parser = GlobalParser("/test/workspace")
        # Set up tokens: ID(x), ID(y), SEMICOLON, _EOF
        self.tokens = [
            _make_id_token("x", 1),
            _make_id_token("y", 2),
            _make_punct_token(";", "SEMICOLON", 3),
        ]
        self.parser._load_tokens(self.tokens)

    def test_load_tokens_appends_eof(self):
        """_load_tokens should append an EOF token."""
        self.assertEqual(len(self.parser._tokens), 4)  # 3 + EOF
        self.assertIn("_EOF", self.parser._tokens[-1].type)

    def test_get_current_returns_first_token(self):
        """_get_current should return the first non-blank token after _move_to_first_token."""
        self.parser._move_to_first_token()
        token = self.parser._get_current()
        self.assertEqual(token.text, "x")
        self.assertIn("IDENTIFIER", token.type)

    def test_match_type_positive(self):
        """_match_type should return True when type matches."""
        self.parser._move_to_first_token()
        self.assertTrue(self.parser._match_type("IDENTIFIER"))

    def test_match_type_negative(self):
        """_match_type should return False when type doesn't match."""
        self.parser._move_to_first_token()
        self.assertFalse(self.parser._match_type("SEMICOLON"))

    def test_match_types_positive(self):
        """_match_types should return True when any type matches."""
        self.parser._move_to_first_token()
        self.assertTrue(self.parser._match_types(["IDENTIFIER", "SEMICOLON"]))

    def test_match_types_negative(self):
        """_match_types should return False when no type matches."""
        self.parser._move_to_first_token()
        self.assertFalse(self.parser._match_types(["SEMICOLON", "FN"]))

    def test_next_advances_current(self):
        """_next should advance past blanks."""
        self.parser._move_to_first_token()
        self.parser._next()
        token = self.parser._get_current()
        self.assertEqual(token.text, "y")

    def test_next_to_specific_position(self):
        """_next_to should advance to a specific position."""
        self.parser._move_to_first_token()
        self.parser._next_to(2)
        token = self.parser._get_current()
        self.assertEqual(token.text, ";")

    def test_back_goes_to_previous_token(self):
        """_back should go back one step."""
        self.parser._move_to_first_token()
        self.parser._next()  # now at 'y'
        self.parser._back()
        token = self.parser._get_current()
        self.assertEqual(token.text, "x")

    def test_back_to_specific_position(self):
        """_back_to should go back to a specific position."""
        self.parser._move_to_first_token()
        self.parser._next_to(2)  # now at ';'
        self.parser._back_to(0)
        token = self.parser._get_current()
        self.assertEqual(token.text, "x")

    def test_next_no_skip_does_not_skip_blanks(self):
        """_next_no_skip should advance without skipping blanks."""
        # Add a blank token to test skipping behavior
        blank_token = Token(" ", ["_BLANK"], VIOLA_INIT.copy())
        tokens_with_blank = [
            _make_id_token("x", 1),
            blank_token,
            _make_id_token("y", 3),
        ]
        self.parser._load_tokens(tokens_with_blank)
        self.parser._move_to_first_token()
        self.parser._next_no_skip()  # moves to blank
        token = self.parser._get_current()
        self.assertIn("_BLANK", token.type)

    def test_collect_until_finds_end_token(self):
        """_collect_until should collect tokens until the end type."""
        tokens = [
            _make_id_token("a", 1),
            _make_punct_token("+", "ADD", 2),
            _make_id_token("b", 3),
            _make_punct_token(";", "SEMICOLON", 4),
        ]
        self.parser._load_tokens(tokens)
        self.parser._move_to_first_token()
        collected = self.parser._collect_until(["SEMICOLON"])
        self.assertIsNotNone(collected)
        self.assertEqual(len(collected), 3)  # a, +, b

    def test_filter_blank_removes_blanks_and_comments(self):
        """_filter_blank should remove blank and comment tokens."""
        tokens = [
            Token(" ", ["_BLANK"], VIOLA_INIT.copy()),
            _make_id_token("x", 1),
            Token("// comment", ["_COMMENT"], VIOLA_INIT.copy()),
            _make_id_token("y", 2),
        ]
        filtered = GlobalParser._filter_blank(tokens)
        self.assertEqual(len(filtered), 2)
        self.assertEqual(filtered[0].text, "x")
        self.assertEqual(filtered[1].text, "y")

    def test_buffer_match_types_matching(self):
        """_buffer_match_types should return True when types match."""
        tokens = [
            _make_id_token("x", 1),
            _make_punct_token("=", "ASSIGN", 2),
        ]
        self.assertTrue(GlobalParser._buffer_match_types(tokens, ["IDENTIFIER", "ASSIGN"]))

    def test_buffer_match_types_not_matching_wrong_length(self):
        """_buffer_match_types should return False when lengths differ."""
        tokens = [_make_id_token("x", 1)]
        self.assertFalse(GlobalParser._buffer_match_types(tokens, ["IDENTIFIER", "ASSIGN"]))

    def test_buffer_match_types_not_matching_wrong_type(self):
        """_buffer_match_types should return False when types don't match."""
        tokens = [
            _make_id_token("x", 1),
            _make_id_token("y", 2),
        ]
        self.assertFalse(GlobalParser._buffer_match_types(tokens, ["IDENTIFIER", "ASSIGN"]))


class TestGlobalParserChangeTokens(unittest.TestCase):
    """Tests for _change_tokens method."""

    def setUp(self):
        self.parser = GlobalParser("/test/workspace")

    def test_change_tokens_replaces_range(self):
        """_change_tokens should replace a range with a single token and blanks."""
        tokens = [
            _make_id_token("a", 1),
            _make_id_token("b", 2),
            _make_id_token("c", 3),
            _make_id_token("d", 4),
        ]
        self.parser._load_tokens(tokens)
        new_token = _make_id_token("X", 1)
        self.parser._change_tokens(new_token, 1, 3)
        self.assertEqual(self.parser._tokens[0].text, "a")
        self.assertEqual(self.parser._tokens[1].text, "X")
        self.assertIn("_BLANK", self.parser._tokens[2].type)
        self.assertEqual(self.parser._tokens[3].text, "d")


class TestGlobalParserNameParsing(unittest.TestCase):
    """Tests for _parse_name method."""

    def setUp(self):
        self.parser = GlobalParser("/test/workspace")

    def test_parse_simple_name(self):
        """Should parse a single identifier."""
        tokens = [
            _make_id_token("foo", 1),
            _make_punct_token(";", "SEMICOLON", 4),
        ]
        self.parser._load_tokens(tokens)
        self.parser._move_to_first_token()
        name = self.parser._parse_name()
        self.assertEqual(name, "foo")

    def test_parse_dotted_name(self):
        """Should parse a dotted name like foo.bar.baz."""
        tokens = [
            _make_id_token("foo", 1),
            _make_punct_token(".", "DOT", 4),
            _make_id_token("bar", 5),
            _make_punct_token(".", "DOT", 8),
            _make_id_token("baz", 9),
            _make_punct_token(";", "SEMICOLON", 12),
        ]
        self.parser._load_tokens(tokens)
        self.parser._move_to_first_token()
        name = self.parser._parse_name()
        self.assertEqual(name, "foo.bar.baz")

    def test_parse_name_stops_at_non_identifier(self):
        """Should stop parsing when a non-identifier, non-dot token is found."""
        tokens = [
            _make_id_token("foo", 1),
            _make_punct_token(";", "SEMICOLON", 4),
        ]
        self.parser._load_tokens(tokens)
        self.parser._move_to_first_token()
        name = self.parser._parse_name()
        self.assertEqual(name, "foo")


class TestGlobalParserPrefixParsing(unittest.TestCase):
    """Tests for _parse_prefixes method."""

    def setUp(self):
        self.parser = GlobalParser("/test/workspace")

    def test_parse_prefixes_empty(self):
        """Should return empty list when no prefixes match."""
        tokens = [
            _make_id_token("fn", 1),
        ]
        self.parser._load_tokens(tokens)
        self.parser._move_to_first_token()
        prefixes = self.parser._parse_prefixes(["EXPORT", "STATIC"])
        self.assertEqual(prefixes, [])

    def test_parse_prefixes_method_exists(self):
        """_parse_prefixes is callable and returns a list."""
        tokens = [
            _make_kw_token("export", 1),
            _make_kw_token("fn", 8),
        ]
        self.parser._load_tokens(tokens)
        self.parser._move_to_first_token()
        prefixes = self.parser._parse_prefixes(["EXPORT", "STATIC"])
        self.assertIsInstance(prefixes, list)


class TestGlobalParserIdListParsing(unittest.TestCase):
    """Tests for _parse_id_list method."""

    def setUp(self):
        self.parser = GlobalParser("/test/workspace")

    def test_parse_id_list_single(self):
        """Should parse a single identifier."""
        tokens = [
            _make_id_token("x", 1),
            _make_punct_token(";", "SEMICOLON", 2),
        ]
        self.parser._load_tokens(tokens)
        self.parser._move_to_first_token()
        result = self.parser._parse_id_list()
        self.assertEqual(result, ["x"])

    def test_parse_id_list_multiple(self):
        """Should parse comma-separated identifiers."""
        tokens = [
            _make_id_token("x", 1),
            _make_punct_token(",", "COMMA", 2),
            _make_id_token("y", 4),
            _make_punct_token(",", "COMMA", 5),
            _make_id_token("z", 7),
            _make_punct_token(";", "SEMICOLON", 8),
        ]
        self.parser._load_tokens(tokens)
        self.parser._move_to_first_token()
        result = self.parser._parse_id_list()
        self.assertEqual(result, ["x", "y", "z"])


class TestGlobalParserAssignTargetDetection(unittest.TestCase):
    """Tests for __starts_with_assign_target/__top_level_assign_pos (.ai_changes/0.1/206).

    语句分派只把"名称列表之后紧跟`=`"的this开头的语句当作成员赋值（this.成员 = 值;），
    其余（语句形态的成员方法调用this.方法(...);、this.成员.方法(...)等）交给操作语句
    按表达式处理——原先只看[THIS, DOT]就全部送进赋值语句解析，导致这些语句失败。
    """

    def setUp(self):
        self.parser = GlobalParser("/test/workspace")

    def _starts_with_assign_target(self, tokens: list[Token]) -> bool:
        return GlobalParser._GlobalParser__starts_with_assign_target(tokens)

    def _top_level_assign_pos(self, tokens: list[Token]) -> int:
        return GlobalParser._GlobalParser__top_level_assign_pos(tokens)

    def _this_member(self, name: str = "member", col: int = 6) -> list[Token]:
        return [
            _make_kw_token("this", 1),
            _make_punct_token(".", "DOT", 5),
            _make_id_token(name, col),
        ]

    def test_member_assign_is_target(self):
        """this.成员 = ...; 是赋值语句。"""
        tokens = self._this_member() + [
            _make_punct_token("=", "ASSIGN", 13),
            _make_id_token("v", 15),
            _make_punct_token(";", "SEMICOLON", 16),
        ]
        self.assertTrue(self._starts_with_assign_target(tokens))

    def test_member_call_is_not_target(self):
        """this.方法(...); 不是赋值语句（本题缺陷的原形）。"""
        tokens = self._this_member("method") + [
            _make_punct_token("(", "L_BRACKET", 13),
            _make_punct_token(")", "R_BRACKET", 14),
            _make_punct_token(";", "SEMICOLON", 15),
        ]
        self.assertFalse(self._starts_with_assign_target(tokens))

    def test_member_of_member_is_not_target(self):
        """this.成员.方法(...); 与this.成员.成员 = ...; 都不是直接成员赋值。"""
        call_tokens = self._this_member() + [
            _make_punct_token(".", "DOT", 13),
            _make_id_token("method", 14),
            _make_punct_token("(", "L_BRACKET", 20),
            _make_punct_token(")", "R_BRACKET", 21),
        ]
        self.assertFalse(self._starts_with_assign_target(call_tokens))
        assign_tokens = self._this_member() + [
            _make_punct_token(".", "DOT", 13),
            _make_id_token("inner", 14),
            _make_punct_token("=", "ASSIGN", 20),
        ]
        self.assertFalse(self._starts_with_assign_target(assign_tokens))
        self.assertEqual(self._top_level_assign_pos(assign_tokens), 5)

    def test_update_expr_is_not_target(self):
        """this.成员 => { ... }; 是更新表达式，不是赋值语句。"""
        tokens = self._this_member() + [
            _make_punct_token("=>", "UPDATE", 13),
            _make_punct_token("{", "L_CURLY_BRACKET", 16),
            _make_punct_token("}", "R_CURLY_BRACKET", 17),
        ]
        self.assertFalse(self._starts_with_assign_target(tokens))
        self.assertEqual(self._top_level_assign_pos(tokens), -1)

    def test_plain_names(self):
        """普通名称列表：x = ... 与 x, y = ... 是赋值语句，f(...) 不是。"""
        self.assertTrue(self._starts_with_assign_target([
            _make_id_token("x", 1), _make_punct_token("=", "ASSIGN", 3)]))
        self.assertTrue(self._starts_with_assign_target([
            _make_id_token("x", 1), _make_punct_token(",", "COMMA", 2),
            _make_id_token("y", 4), _make_punct_token("=", "ASSIGN", 6)]))
        self.assertFalse(self._starts_with_assign_target([
            _make_id_token("f", 1), _make_punct_token("(", "L_BRACKET", 2),
            _make_punct_token(")", "R_BRACKET", 3)]))

    def test_mixed_member_and_local_names(self):
        """this.成员, 名称 = ...; 是赋值语句（成员与局部变量混写）。"""
        tokens = self._this_member() + [
            _make_punct_token(",", "COMMA", 13),
            _make_id_token("y", 15),
            _make_punct_token("=", "ASSIGN", 17),
        ]
        self.assertTrue(self._starts_with_assign_target(tokens))

    def test_incomplete_member_is_not_target(self):
        """this.（后面不是成员名）不是赋值语句。"""
        self.assertFalse(self._starts_with_assign_target([
            _make_kw_token("this", 1), _make_punct_token(".", "DOT", 5)]))

    def test_assign_inside_brackets_is_not_top_level(self):
        """括号内的`=`不计入最外层（f(x = 1); 与更新表达式体内）。"""
        self.assertEqual(self._top_level_assign_pos([
            _make_id_token("f", 1), _make_punct_token("(", "L_BRACKET", 2),
            _make_id_token("x", 3), _make_punct_token("=", "ASSIGN", 4),
            _make_id_token("1", 5), _make_punct_token(")", "R_BRACKET", 6)]), -1)


class TestGlobalParserAddParsingSlice(unittest.TestCase):
    """Tests for _add_parsing_slice method."""

    def setUp(self):
        self.parser = GlobalParser("/test/workspace")

    def test_add_parsing_slice_increments_count(self):
        """Should increment expr_tokens and return RAW string."""
        tokens = [
            _make_id_token("x", 1),
            _make_punct_token("+", "ADD", 3),
            _make_id_token("y", 5),
        ]
        result = self.parser._add_parsing_slice(tokens)
        self.assertEqual(len(self.parser._expr_tokens), 1)
        self.assertTrue(result.startswith("RAW 0 "))

    def test_add_parsing_slice_second_call(self):
        """Second call should use index 1."""
        self.parser._add_parsing_slice([_make_id_token("a")])
        result = self.parser._add_parsing_slice([_make_id_token("b")])
        self.assertTrue(result.startswith("RAW 1 "))


class TestGlobalParserAddTask(unittest.TestCase):
    """Tests for _add_task method."""

    def setUp(self):
        self.parser = GlobalParser("/test/workspace")

    def test_add_task_appends_command(self):
        """Should append to the tasks list."""
        self.parser._add_task(["violac", "lex", "/test/file.vla"])
        self.assertEqual(len(self.parser._tasks), 1)
        self.assertEqual(self.parser._tasks[0], ["violac", "lex", "/test/file.vla"])


class TestGlobalParserGetImportPrefix(unittest.TestCase):
    """Tests for _get_import_prefix method."""

    def setUp(self):
        self.parser = GlobalParser("/test/workspace")

    def test_no_match_returns_original(self):
        """Should return original list when no import matches."""
        result = self.parser._get_import_prefix(["foo", "bar"])
        self.assertEqual(result, ["foo", "bar"])

    def test_match_replaces_prefix(self):
        """Should replace matching prefix with full import path (marked, 252)."""
        from utils.name_marks import split_rewritten_name
        self.parser._imports["foo"] = "pkg.foo"
        result = self.parser._get_import_prefix(["foo", "bar"])
        self.assertEqual(len(result), 2)
        source, qualified = split_rewritten_name(result[0])
        # 改写名带原裸名标记：后端只对改写名做内层遮蔽（见.ai_changes/0.1/252二.4）
        self.assertNotEqual(result[0], qualified)
        self.assertEqual(source, "foo")
        self.assertEqual(qualified, "pkg.foo")
        self.assertEqual(result[1], "bar")

    def test_longest_match_wins(self):
        """Should use the longest matching prefix.

        匹配到前两段（`foo.bar`）说明用户写的是多段限定名：不是"裸名改写"，
        不加标记（内层绑定不得劫持显式限定名，见.ai_changes/0.1/252二.4）。
        """
        self.parser._imports["foo"] = "pkg.foo"
        self.parser._imports["foo.bar"] = "pkg.foo.bar"
        result = self.parser._get_import_prefix(["foo", "bar", "baz"])
        self.assertEqual(result, ["pkg.foo.bar", "baz"])

    def test_first_segment_match_is_marked(self):
        """Only a first-segment (bare-name) match is marked as a rewrite."""
        from utils.name_marks import split_rewritten_name
        self.parser._imports["foo"] = "pkg.foo"
        result = self.parser._get_import_prefix(["foo", "baz"])
        source, qualified = split_rewritten_name(result[0])
        self.assertEqual(source, "foo")
        self.assertEqual(qualified, "pkg.foo")

    def test_self_mapped_prefix_is_not_marked(self):
        """A name registered as pointing to itself is explicit, not a rewrite."""
        self.parser._imports["foo.bar"] = "foo.bar"
        result = self.parser._get_import_prefix(["foo", "bar"])
        # 显式限定名：不加改写标记（.ai_changes/0.1/252二.4）
        self.assertEqual(result, ["foo.bar"])


class TestGlobalParserCondExpr(unittest.TestCase):
    """Tests for _parse_cond_expr method."""

    def setUp(self):
        self.parser = GlobalParser("/test/workspace")

    def test_parse_simple_cond_expr(self):
        """Should parse a simple parenthesized condition."""
        tokens = [
            _make_punct_token("(", "L_BRACKET", 1),
            _make_id_token("x", 2),
            _make_punct_token(")", "R_BRACKET", 3),
        ]
        self.parser._load_tokens(tokens)
        self.parser._move_to_first_token()
        result = self.parser._parse_cond_expr()
        self.assertIsNotNone(result)
        self.assertTrue(result.startswith("RAW "))

    def test_parse_cond_expr_nested_brackets(self):
        """Should handle nested brackets in condition."""
        tokens = [
            _make_punct_token("(", "L_BRACKET", 1),
            _make_punct_token("(", "L_BRACKET", 2),
            _make_id_token("x", 3),
            _make_punct_token(")", "R_BRACKET", 4),
            _make_punct_token(")", "R_BRACKET", 5),
        ]
        self.parser._load_tokens(tokens)
        self.parser._move_to_first_token()
        result = self.parser._parse_cond_expr()
        self.assertIsNotNone(result)


class TestGlobalParserTypeParsing(unittest.TestCase):
    """Tests for _parse_type method."""

    def setUp(self):
        self.parser = GlobalParser("/test/workspace")

    def test_parse_simple_type_name(self):
        """Should parse a simple type name like 'int'."""
        tokens = [
            _make_id_token("int", 1),
            _make_id_token("x", 5),
        ]
        self.parser._load_tokens(tokens)
        self.parser._move_to_first_token()
        result = self.parser._parse_type()
        self.assertEqual(result, "int")

    def test_parse_generic_type(self):
        """Should parse a generic type like 'List::<T>'."""
        tokens = [
            _make_id_token("List", 1),
            _make_punct_token("::<", "GENERIC_START", 5),
            _make_id_token("int", 8),
            _make_punct_token(">", "GT", 11),
        ]
        self.parser._load_tokens(tokens)
        self.parser._move_to_first_token()
        result = self.parser._parse_type()
        self.assertIsNotNone(result)
        self.assertIn("List", result)

    def test_parse_array_type(self):
        """Should parse an array type like 'int[]'."""
        tokens = [
            _make_id_token("int", 1),
            _make_punct_token("[", "L_SQUARE_BRACKET", 4),
            _make_punct_token("]", "R_SQUARE_BRACKET", 5),
        ]
        self.parser._load_tokens(tokens)
        self.parser._move_to_first_token()
        result = self.parser._parse_type()
        self.assertIsNotNone(result)
        self.assertIn("int", result)


class TestGlobalParserParse(unittest.TestCase):
    """Tests for the main parse method."""

    def setUp(self):
        self.parser = GlobalParser("/test/workspace")

    def test_parse_method_exists_and_accepts_tokens(self):
        """parse() should be callable with a token list."""
        tokens = [
            _make_kw_token("import", 1),
            _make_id_token("std", 8),
            _make_punct_token(";", "SEMICOLON", 11),
        ]
        # parse() is complex and requires real filesystem for imports;
        # we verify it handles errors gracefully
        with patch.object(GlobalParser, "_find_import", return_value=None):
            with patch.object(GlobalParser, "_handle_error_from_import"):
                result = self.parser.parse(tokens)
                # Should return None when tasks are pending
                self.assertIsNone(result)


class TestGlobalParserFileOperations(unittest.TestCase):
    """Tests for file-related operations."""

    def setUp(self):
        self.parser = GlobalParser("/test/workspace")

    @patch("os.path.exists")
    def test_check_file_lock_exists(self, mock_exists):
        """_check_file_lock should return os.path.exists result."""
        mock_exists.return_value = True
        self.assertTrue(GlobalParser._check_file_lock("/test/file"))

        mock_exists.return_value = False
        self.assertFalse(GlobalParser._check_file_lock("/test/file"))

    @patch("os.makedirs")
    @patch("builtins.open", new_callable=mock_open)
    def test_set_file_lock_creates_lock_file(self, mock_file, mock_makedirs):
        """_set_file_lock should create a lock file."""
        GlobalParser._set_file_lock("/test/file")
        mock_makedirs.assert_called_once()
        mock_file.assert_called_once()

    @patch("os.remove")
    @patch("os.path.exists")
    def test_remove_file_lock_removes_lock_file(self, mock_exists, mock_remove):
        """_remove_file_lock should remove the lock file."""
        mock_exists.return_value = True
        GlobalParser._remove_file_lock("/test/file")
        mock_remove.assert_called_once()


class TestGlobalParserParseFromFile(unittest.TestCase):
    """Tests for parse_from_file method."""

    def setUp(self):
        self.parser = GlobalParser("/test/workspace")

    @patch("os.path.exists")
    @patch("frontend.global_parser.GlobalParser._set_file_lock")
    @patch("frontend.global_parser.GlobalParser._remove_file_lock")
    def test_parse_from_file_no_tokens_adds_task(self, mock_remove, mock_set, mock_exists):
        """When no token file exists, should add a lex task."""
        mock_exists.return_value = False
        result = self.parser.parse_from_file("/test/cache/file")
        self.assertIsNone(result)
        self.assertGreater(len(self.parser._tasks), 0)

    @patch("os.path.getmtime")
    @patch("os.path.exists")
    @patch("frontend.global_parser.GlobalParser._set_file_lock")
    @patch("frontend.global_parser.GlobalParser._remove_file_lock")
    # 记号缓存的读取改走TokenStreamIO.try_read（读不到/内容不完整按缓存未命中，
    # 见.ai_changes/0.1/211五.16）：补丁点随之改名，mock_read.return_value = []不变
    @patch("frontend.utils.TokenStreamIO.try_read")
    # 与test_parse_to_file_success同理：os.path.exists被置真时隐式导入
    # （viola.lang.exception）会去读该模块的符号类型表（其判据还要一对getmtime
    # 返回值）并真的去拿解析锁（绕过本测试对文件系统的mock）。本测试只验证
    # "记号缓存命中时按缓存解析"，故按"环境里没有该模块"关闭隐式导入
    @patch("frontend.global_parser.GlobalParser._module_source_exists", return_value=False)
    def test_parse_from_file_with_tokens(self, mock_module_exists, mock_read, mock_remove, mock_set, mock_exists,
                                         mock_getmtime):
        """When token file exists, should parse it."""
        mock_exists.return_value = True
        # 缓存判据（见.ai_changes/0.1/210二.1/三）：先查记号缓存是否比源文件新
        # （200 >= 150：记号新鲜、不重词法），再查符号表是否比源文件新
        # （100 < 150：重新解析）。顺序与调用顺序一致。
        mock_getmtime.side_effect = [200, 150, 100, 150]
        mock_read.return_value = []  # empty tokens

        result = self.parser.parse_from_file("./test/cache/file")
        self.assertIsNotNone(result)
        self.assertIsInstance(result, ParsingResult)


class TestGlobalParserParseToFile(unittest.TestCase):
    """Tests for parse_to_file method."""

    def setUp(self):
        self.parser = GlobalParser("./test/workspace")

    @patch("os.path.getmtime")
    @patch("frontend.utils.ParsingResult.write")
    # 缓存文件的原子写出（utils.file_marks.write_text_atomic）会写临时文件到目标
    # 目录：本测试的源文件在工作区之外（./test/src 对 ./test/workspace 而言是
    # ".."），缓存路径落在工作区的__viola_cache__/__external__下，而该目录在真实
    # 流程中由_set_file_lock（os.makedirs）创建——本测试把它连同os.makedirs一并
    # mock掉了，目录因此不存在，写出报FileNotFoundError（见.ai_changes/0.1/143）。
    # 与ParsingResult.write同理，此处不需要真正写文件，故一并mock。
    # 缓存文件的原子写出改走write_text_atomic_resilient（对"缓存目录刚被并发清空"
    # 容错，见.ai_changes/0.1/211五.16）：补丁点随之改名，mock语义不变
    @patch("frontend.global_parser.write_text_atomic_resilient")
    @patch("os.path.exists")
    @patch("os.makedirs")
    @patch("frontend.global_parser.GlobalParser._set_file_lock")
    @patch("frontend.global_parser.GlobalParser._remove_file_lock")
    # 与test_parse_from_file_with_tokens同理：记号缓存的读取改走TokenStreamIO.try_read
    # （读不到/内容不完整按缓存未命中，见.ai_changes/0.1/211五.16）
    @patch("frontend.utils.TokenStreamIO.try_read")
    # 隐式导入（viola.lang.exception，见.ai_changes/0.1/205一.3(b)）会读写该模块的
    # 缓存文件，绕过本测试对文件系统的mock（它mock的是GlobalParser的加锁方法，
    # 而_cache_read_lock用的是utils.file_marks.set_file_lock）：os.path.exists被
    # 置真时这些"存在"的缓存文件其实没有内容可读。本测试只验证parse_to_file的
    # 成功路径，故按"环境里没有该模块"关闭隐式导入（此时行为与引入隐式导入前一致）。
    @patch("frontend.global_parser.GlobalParser._module_source_exists", return_value=False)
    def test_parse_to_file_success(self, mock_module_exists, mock_read, mock_remove, mock_set, mock_makedirs,
                                   mock_exists, mock_write_atomic, mock_write, mock_getmtime):
        """Should return SUCCESS when parsing succeeds."""
        mock_exists.return_value = True
        # 缓存判据（见.ai_changes/0.1/210二.1/三）：先查记号缓存是否比源文件新
        # （200 >= 150：记号新鲜、不重词法），再查符号表是否比源文件新
        # （100 < 150：重新解析）。顺序与调用顺序一致。
        mock_getmtime.side_effect = [200, 150, 100, 150]
        mock_read.return_value = []

        result = self.parser.parse_to_file("./test/src/file.vla", thread_index=1)
        self.assertEqual(result.state, TaskResultState.SUCCESS)


class TestGlobalParserCollectUntilNesting(unittest.TestCase):
    """_collect_until的track_nesting参数（见.ai_changes/0.1/205、207五.6）。

    语句一级收集记号（如声明的初始化表达式）原先不跟踪括号嵌套，块内出现的
    分号（对象更新块`a => { [1] = 10; }`）与逗号（默认实参`f(a(1, 2))`）会让
    收集提前结束，初始化表达式被截断，后续记号另成一条语句。
    """

    def setUp(self):
        self.parser = GlobalParser("/test/workspace")

    def _update_block_tokens(self) -> list:
        """`a => { [1] = 10; [2] = 40; } ;`的记号序列。"""
        return [
            _make_id_token("a", 1),
            _make_punct_token("=>", "UPDATE", 3),
            _make_punct_token("{", "L_CURLY_BRACKET", 6),
            _make_punct_token("[", "L_SQUARE_BRACKET", 8),
            _make_id_token("1", 9),
            _make_punct_token("]", "R_SQUARE_BRACKET", 10),
            _make_punct_token("=", "ASSIGN", 12),
            _make_id_token("10", 14),
            _make_punct_token(";", "SEMICOLON", 16),
            _make_punct_token("[", "L_SQUARE_BRACKET", 18),
            _make_id_token("2", 19),
            _make_punct_token("]", "R_SQUARE_BRACKET", 20),
            _make_punct_token("=", "ASSIGN", 22),
            _make_id_token("40", 24),
            _make_punct_token(";", "SEMICOLON", 26),
            _make_punct_token("}", "R_CURLY_BRACKET", 28),
            _make_punct_token(";", "SEMICOLON", 29),
        ]

    def test_without_nesting_stops_at_inner_semicolon(self):
        """不跟踪嵌套时，块内的分号会提前终止收集（原缺陷的表现）。"""
        self.parser._load_tokens(self._update_block_tokens())
        self.parser._move_to_first_token()
        collected = self.parser._collect_until(["SEMICOLON"])
        self.assertIsNotNone(collected)
        self.assertEqual(len(collected), 8)  # a => { [ 1 ] = 10

    def test_track_nesting_skips_inner_semicolon(self):
        """跟踪嵌套时，只有深度为0的分号才终止收集（整个更新块被收集）。"""
        self.parser._load_tokens(self._update_block_tokens())
        self.parser._move_to_first_token()
        collected = self.parser._collect_until(["SEMICOLON"], track_nesting=True)
        self.assertIsNotNone(collected)
        self.assertEqual(len(collected), 16)  # 直至块的`}`，语句末尾的`;`不收集
        self.assertEqual(collected[-1].text, "}")

    def test_track_nesting_skips_inner_comma(self):
        """跟踪嵌套时，括号内的逗号不终止收集（默认实参，见.ai_changes/0.1/205）。"""
        tokens = [
            _make_id_token("Marker", 1),
            _make_id_token("m", 8),
            _make_punct_token("=", "ASSIGN", 10),
            _make_id_token("Marker", 12),
            _make_punct_token("(", "L_BRACKET", 18),
            _make_id_token("1", 19),
            _make_punct_token(",", "COMMA", 20),
            _make_id_token("2", 22),
            _make_punct_token(")", "R_BRACKET", 23),
            _make_punct_token(",", "COMMA", 24),
        ]
        self.parser._load_tokens(tokens)
        self.parser._move_to_first_token()
        collected = self.parser._collect_until(["COMMA"], track_nesting=True)
        self.assertIsNotNone(collected)
        self.assertEqual(len(collected), 9)
        self.assertEqual(collected[-1].text, ")")

    def test_eof_reports_expected_end_token(self):
        """记号耗尽时报出期望的结束记号，而非只报"Unexpected EOF"。"""
        self.parser._load_tokens([
            _make_id_token("a", 1),
            _make_punct_token("=", "ASSIGN", 3),
            _make_id_token("1", 5),
        ])
        self.parser._move_to_first_token()
        self.parser._logger = MagicMock()
        collected = self.parser._collect_until(["SEMICOLON"])
        self.assertIsNone(collected)
        self.assertEqual(self.parser._error_count, 1)
        message = self.parser._logger.error.call_args[0][0]
        self.assertIn("Unexpected EOF: expected ';'", message)
        # 位置应指向收集起点（该语句的第一个记号），而不是记号流末尾（文件末尾）
        self.assertIn("line 1 col 1", message)
        self.assertNotIn("line 1 col 5", message)


class TestUpdateBlockExpression(unittest.TestCase):
    """对象更新块`src => { ... }`的表达式解析（见.ai_changes/0.1/207五.6、256二.9）。

    第256轮起更新项**只允许分号分隔**（255.txt二.9的答复"考虑严格化为只允许
    分号形式"）：最后一项后可不写分隔符，尾随分号合法，空块`{}`合法；
    逗号、前导分号与连续分号都是编译错误。
    """

    def setUp(self):
        self.parser = ExprParser("/test/workspace")
        self.parser._error_count = 0

    def _tokens(self, text: str) -> list:
        """用真实词法分析器切分文本，去掉空白与注释记号。"""
        lexer = Lexer("/test/workspace")
        with patch("builtins.open", mock_open(read_data=text)):
            tokens = lexer.lex("/test/update.vla")
        return [t for t in tokens if "_BLANK" not in t.type and "_COMMENT" not in t.type]

    def _parse(self, text: str) -> "list[str] | None":
        self.parser._error_count = 0
        self.parser._logger = MagicMock()
        return self.parser.parse_single_expr(self._tokens(text))

    def _parse_tokens(self, tokens: list) -> "list[str] | None":
        self.parser._error_count = 0
        self.parser._logger = MagicMock()
        return self.parser.parse_single_expr(tokens)

    def _commands(self, command: list) -> list:
        """去掉位置命令SET_INFO，只留语义命令。"""
        return [c for c in command if not c.startswith("SET_INFO")]

    def _error_message(self) -> str:
        return self.parser._logger.error.call_args[0][0]

    def test_semicolon_separated_items(self):
        """手册的示范：分号分隔的多条更新项。"""
        command = self._parse("a => { [1] = 10; [2] = 40; }")
        self.assertIsNotNone(command)
        self.assertEqual(self.parser._error_count, 0)
        commands = self._commands(command)
        self.assertEqual(commands[0], "MAKE EXPR UPDATE")
        self.assertEqual(commands.count("CALL ADD_ITEM 1"), 2)
        self.assertEqual(commands[-1], "CALL FINISH")
        self.assertEqual(commands.count("CALL SET_SRC_EXPR"), 1)

    def test_comma_separator_rejected(self):
        """逗号分隔是编译错误（第256轮起只允许分号）。"""
        command = self._parse("a => { [1] = 10, [2] = 40 }")
        self.assertIsNone(command)
        self.assertEqual(self.parser._error_count, 1)
        self.assertIn("separates its items with ';', not ','", self._error_message())

    def test_single_item_without_separator(self):
        """单条更新项可以不带分隔符。"""
        command = self._parse("a => { [0] = 7 }")
        self.assertIsNotNone(command)
        commands = self._commands(command)
        self.assertEqual(commands.count("CALL ADD_ITEM 1"), 1)
        self.assertEqual(commands[-1], "CALL FINISH")

    def test_trailing_semicolon(self):
        """尾随分号合法；逗号尾随与连续分号非法（第256轮起）。"""
        for text, expected in (("a => { [0] = 7; }", 1),
                               ("a => { [0] = 7; [1] = 8; }", 2)):
            with self.subTest(text=text):
                command = self._parse(text)
                self.assertIsNotNone(command)
                self.assertEqual(
                    self._commands(command).count("CALL ADD_ITEM 1"), expected)
        for text, fragment in (
                ("a => { [0] = 7, }", "separates its items with ';', not ','"),
                ("a => { [0] = 7;; }", "two separators in a row"),
                ("a => { [0] = 7;; , }", "two separators in a row")):
            with self.subTest(text=text):
                self.assertIsNone(self._parse(text))
                self.assertEqual(self.parser._error_count, 1)
                self.assertIn(fragment, self._error_message())

    def test_empty_block(self):
        """空块合法：只有源表达式与收尾命令。"""
        command = self._parse("a => {}")
        self.assertIsNotNone(command)
        commands = self._commands(command)
        self.assertEqual(commands, ["MAKE EXPR UPDATE", "MAKE EXPR VARIABLE_REF auto a",
                                    "CALL SET_SRC_EXPR", "CALL FINISH"])

    def test_leading_separator_rejected(self):
        """前导分号是编译错误（第256轮起）。"""
        command = self._parse("a => { ; [0] = 7 }")
        self.assertIsNone(command)
        self.assertEqual(self.parser._error_count, 1)
        self.assertIn("can not start with ';'", self._error_message())

    def test_nested_update_block_as_item_value(self):
        """更新项的值本身可以是对象更新表达式（嵌套块）。"""
        command = self._parse("a => { [0] = b => { [1] = 2 }; [2] = 3; }")
        self.assertIsNotNone(command)
        commands = self._commands(command)
        # 外层一个块、嵌套一个块：两个MAKE EXPR UPDATE、两个CALL FINISH
        self.assertEqual(commands.count("MAKE EXPR UPDATE"), 2)
        self.assertEqual(commands.count("CALL FINISH"), 2)
        self.assertEqual(commands.count("CALL ADD_ITEM 1"), 3)

    def test_comma_inside_item_value_is_not_a_separator(self):
        """条目值里的逗号（函数调用的实参）不是条目分隔符。"""
        command = self._parse("a => { [0] = f(1, 2); }")
        self.assertIsNotNone(command)
        commands = self._commands(command)
        self.assertEqual(commands.count("CALL ADD_ARG"), 2)
        self.assertEqual(commands.count("CALL ADD_ITEM 1"), 1)

    def test_slice_item_and_property_item_mixed(self):
        """切片项与属性项可以混用，分隔符用分号（第256轮起只允许分号）。"""
        command = self._parse("a => { [0:2] = [7, 8]; .p = q.x }")
        self.assertIsNotNone(command)
        commands = self._commands(command)
        self.assertIn("MAKE EXPR SLICE_REF", commands)
        self.assertIn("CALL ADD_ITEM 1", commands)
        self.assertIn("CALL ADD_PROP p", commands)
        self.assertEqual(commands[-1], "CALL FINISH")

    def test_property_items(self):
        """属性更新项（`.name = value`）。"""
        command = self._parse("a => { .x = 5; .y = 6 }")
        self.assertIsNotNone(command)
        commands = self._commands(command)
        self.assertIn("CALL ADD_PROP x", commands)
        self.assertIn("CALL ADD_PROP y", commands)
        self.assertEqual(commands[-1], "CALL FINISH")

    def test_comments_and_newlines_inside_block(self):
        """块内的注释与换行不影响解析。"""
        command = self._parse("a => {\n    // 第一条\n    [1] = 10;\n"
                              "    /* 第二条 */\n    [2] = 40;\n}")
        self.assertIsNotNone(command)
        self.assertEqual(self.parser._error_count, 0)
        self.assertEqual(self._commands(command).count("CALL ADD_ITEM 1"), 2)

    def test_unclosed_block_reports_block_start(self):
        """块没有配对的`}`时，报出块起始位置（而非记号流末尾/文件末尾）。"""
        tokens = self._tokens("a => { [1] = 10; [2] = 40; ")
        command = self._parse_tokens(tokens)
        self.assertIsNone(command)
        self.assertEqual(self.parser._error_count, 1)
        message = self._error_message()
        self.assertIn("no matching '}'", message)
        # 报出的位置应是块起始的`{`，而不是记号流末尾
        start = [t for t in tokens if "L_CURLY_BRACKET" in t.type][0].src_info.location_tuple
        self.assertIn(f"line {start[0]} col {start[1]}", message)

    def test_unclosed_block_multiline_reports_block_start(self):
        """跨行的未闭合块同样报出块起始行。"""
        command = self._parse("a => {\n    [1] = 10;\n")
        self.assertIsNone(command)
        self.assertIn("line 1", self._error_message())
        self.assertIn("no matching '}'", self._error_message())


class TestFrontendTightening264(unittest.TestCase):
    """.ai_changes/0.1/264二.7的前端收紧（B5/B6/B7/B12/B13/B18/B19/B20/B24）。

    每个B条目都给出拒绝用例（断言定向报错文本）与合法写法的接受用例，
    确保收紧没有误拒文档化的语法。
    """

    def setUp(self):
        self.parser = GlobalParser("/test/workspace")
        self.parser._error_count = 0
        self.parser._logger = MagicMock()

    def _tokens(self, text: str) -> list:
        """用真实词法分析器切分文本，去掉空白与注释记号。"""
        lexer = Lexer("/test/workspace")
        with patch("builtins.open", mock_open(read_data=text)):
            tokens = lexer.lex("/test/tighten264.vla")
        return [t for t in tokens if "_BLANK" not in t.type and "_COMMENT" not in t.type]

    def _load(self, text: str) -> None:
        self.parser._error_count = 0
        self.parser._logger = MagicMock()
        self.parser._load_tokens(self._tokens(text))
        self.parser._move_to_first_token()

    def _error_message(self) -> str:
        return self.parser._logger.error.call_args[0][0]

    def _type(self, text: str):
        self._load(text + " x;")
        return self.parser._parse_type()

    def _params(self, text: str):
        """形参列表（`(`之后的位置；text以`)`结尾）。"""
        self._load(text)
        return self.parser._parse_type_name_list_with_default(["R_BRACKET"])

    def _returns(self, text: str):
        """返回表（`(`之后的位置；text以`)`结尾）。"""
        self._load(text)
        return self.parser._parse_type_name_list(["R_BRACKET"], is_return_list=True)

    def _func_decl(self, text: str, func_type: str = "FN", prefixes=None, cls_name: str = ""):
        self._load(text)
        return self.parser._parse_func_decl(func_type, prefixes or [], cls_name=cls_name)

    def assert_rejected(self, result, fragment: str) -> None:
        self.assertIsNone(result)
        self.assertEqual(self.parser._error_count, 1)
        self.assertIn(fragment, self._error_message())

    # ---------- B5：unit ----------

    def test_b5_unit_return_alone_accepted(self):
        """`-> (unit)`与`-> ()`等价于无返回值。"""
        for text in ("unit)", ")"):
            with self.subTest(text=text):
                result = self._returns(text)
                self.assertIsNotNone(result)
                self.assertEqual(result[1], [])
                self.assertEqual(self.parser._error_count, 0)

    def test_b5_unit_return_mixed_rejected(self):
        """**不带名字**的`unit`与其它返回项混写是编译错误。"""
        for text in ("unit, int32 x)", "int32 x, unit)", "unit, unit)"):
            with self.subTest(text=text):
                self.assert_rejected(self._returns(text),
                                     "unit must be the only item of a return type list")

    def test_unit_named_return_item_accepted(self):
        """第268轮起`unit`/`()`可以作**有名**返回项（267.txt二.2）。

        `unit r`是普通的空元组返回槽，与其它返回项并存也合法；"没有返回值"
        仍只能写成不带名字的`-> (unit)`/`-> ()`。
        """
        for text in ("unit r)", "() r)", "unit r, int32 x)", "() r, int32 x)"):
            with self.subTest(text=text):
                result = self._returns(text)
                self.assertIsNotNone(result)
                self.assertEqual(self.parser._error_count, 0)
                self.assertTrue(any(entry.startswith("unit%") or entry.startswith("()%")
                                    for entry in result[1]))

    def test_unit_param_accepted(self):
        """`unit`/`()`可以作形参类型；缺形参名的`unit`仍按语法错误拒绝。"""
        for text in ("unit x)", "() x)"):
            with self.subTest(text=text):
                result = self._params(text)
                self.assertIsNotNone(result)
                self.assertEqual(self.parser._error_count, 0)
                self.assertTrue(any(entry.startswith("unit%") or entry.startswith("()%")
                                    for entry in result[1]))
        self.assert_rejected(self._params("unit)"), "Unexpected token: )")

    # ---------- B6：this ----------

    def test_b6_this_param_rejected(self):
        """`this`不能作形参（含缺逗号的`this int32 x`写法）。"""
        for text in ("this)", "this int32 x)"):
            with self.subTest(text=text):
                self.assert_rejected(self._params(text),
                                     "this is only allowed as the constructor return type.")

    def test_b6_this_return_mixed_rejected(self):
        """返回表里`this`与其它项混写是编译错误。"""
        for text in ("this, int32 x)", "int32 x, this)", "this,)"):
            with self.subTest(text=text):
                self.assert_rejected(self._returns(text),
                                     "this is only allowed as the constructor return type.")

    def test_b6_constructor_this_return_accepted(self):
        """构造函数的`-> (this)`仍然合法。"""
        result = self._func_decl("sq __new__(int32 x) -> (this)", "SQ",
                                 ["public"], cls_name="Box")
        self.assertIsNotNone(result)
        self.assertEqual(self.parser._error_count, 0)

    def test_b6_non_constructor_this_return_rejected(self):
        """非构造函数返回`this`是编译错误。"""
        for text in ("fn probe() -> (this)", "sq probe() -> (this)"):
            with self.subTest(text=text):
                self.assert_rejected(self._func_decl(text),
                                     "this is only allowed as the constructor return type.")

    # ---------- B7：构造/析构 ----------

    def test_b7_generic_constructor_rejected(self):
        """构造函数不能声明类型参数。"""
        self.assert_rejected(
            self._func_decl("sq __new__::<U>(U x) -> (this)", "SQ", ["public"], cls_name="Box"),
            "Constructors and destructors cannot declare generic parameters.")

    def test_b7_generic_destructor_rejected(self):
        """析构函数不能声明类型参数。"""
        self.assert_rejected(
            self._func_decl("sq __del__::<T>() -> ()", "SQ", ["public"], cls_name="Res"),
            "Constructors and destructors cannot declare generic parameters.")

    def test_b7_destructor_return_rejected(self):
        """析构函数的返回表只能是空表或`(unit)`。"""
        self.assert_rejected(
            self._func_decl("sq __del__() -> (int32 x)", "SQ", ["public"], cls_name="Res"),
            "__del__ cannot declare return items")

    def test_b7_destructor_empty_returns_accepted(self):
        """`__del__`的`-> ()`与`-> (unit)`仍然合法。"""
        for text in ("sq __del__() -> ()", "sq __del__() -> (unit)"):
            with self.subTest(text=text):
                result = self._func_decl(text, "SQ", ["public"], cls_name="Res")
                self.assertIsNotNone(result)
                self.assertEqual(self.parser._error_count, 0)

    # ---------- B12：声明位置的泛型参数表 ----------

    def test_b12_function_generic_list_empty_or_trailing_rejected(self):
        """函数/方法声明处的`::<>`与`::<T,>`是编译错误。"""
        cases = (
            ("fn probe::<>() -> ()", "FN", []),
            ("fn probe::<T,>() -> ()", "FN", []),
            ("fn probe::<T>() -> ()", "FN", []),          # 合法，下面单独断言
            ("fn probe::<T, U>() -> ()", "FN", []),
        )
        for index, (text, func_type, prefixes) in enumerate(cases[:2]):
            with self.subTest(text=text):
                self.assert_rejected(
                    self._func_decl(text, func_type, prefixes),
                    "A generic parameter list cannot be empty or end with a comma.")
        for text, func_type, prefixes in cases[2:]:
            with self.subTest(text=text):
                self.assertIsNotNone(self._func_decl(text, func_type, prefixes))
                self.assertEqual(self.parser._error_count, 0)

    def test_b12_method_generic_list_trailing_rejected(self):
        """方法声明处的尾随逗号泛型参数表同样拒绝。"""
        self.assert_rejected(
            self._func_decl("fn probe::<T,>() -> ()", "FN", ["public"], cls_name="Box"),
            "A generic parameter list cannot be empty or end with a comma.")

    def test_b12_class_generic_list_empty_or_trailing_rejected(self):
        """类声明处的`::<>`与`::<T,>`是编译错误；`::<T>`合法。"""
        for text in ("class C::<> { }", "class C::<T,> { }"):
            with self.subTest(text=text):
                self._load(text)
                self.assert_rejected(self.parser._parse_class([]),
                                     "A generic parameter list cannot be empty or end with a comma.")
        for text in ("class C::<T> { }", "class C::<T, U> { }"):
            with self.subTest(text=text):
                self._load(text)
                self.assertIsNotNone(self.parser._parse_class([]))
                self.assertEqual(self.parser._error_count, 0)

    # ---------- B13：类型扫描器 ----------

    def test_b13_documented_type_forms_accepted(self):
        """文档化的类型写法全部接受。"""
        type_texts = [
            "int32", "viola.os.Stat", "int32[]", "int32[][]", "Box::<int32>",
            "Box::<Box::<int32>>", "Pointer::<uint8>", "Array::<T>[]",
            "Map::<K, V>", "(int32, string)", "(int32,)", "(int32)", "()",
            "(int32) -> (int32)", "(int32) -> (int32)[]", "(int32) -> ()",
            "() -> (int32)", "(int32) -> (int32, string)",
            "((int32) -> (int32))[]", "((int32, int32)[], string)",
            "(int32,)[]", "Box::<(int) -> (int)>", "(int) -> ((int) -> (int))",
        ]
        for text in type_texts:
            with self.subTest(text=text):
                result = self._type(text)
                self.assertIsNotNone(result)
                self.assertEqual(self.parser._error_count, 0)

    def test_b13_undocumented_type_shapes_rejected(self):
        """`int[3]`、括号里塞任意记号等不再被当作类型通过。"""
        for text, shown in (
                ("int[3]", "int[3]"),
                ("int32[int32]", "int32[int32]"),
                ("int32[,]", "int32[,]"),
                ("Box::<>", "Box::<>"),
                ("Box::<T,>", "Box::<T,>"),
                ("Box::<T>::<U>", "Box::<T>::<U>")):
            with self.subTest(text=text):
                self.assert_rejected(self._type(text), f"Invalid type syntax: {shown}")

    def test_b13_arrow_after_array_suffix_rejected(self):
        """`(int32)[] -> (int32)`不在类型语法内（`[]`之后不能再有`->`）。"""
        self._load("fn probe((int32)[] -> (int32) f) -> () { }")
        self.assertIsNone(self.parser._parse_func_decl("FN", []))
        self.assertIn("Invalid type syntax", self._error_message())

    # ---------- B18：导入 ----------

    def _from_import(self, text: str, with_load_mocks: bool = False):
        self._load(text)
        if not with_load_mocks:
            return self.parser._parse_from_import()
        with patch.object(GlobalParser, "_load_symbol_type_list"), \
                patch.object(GlobalParser, "_load_symbol", return_value=["---"]):
            return self.parser._parse_from_import()

    def _import(self, text: str, with_load_mocks: bool = False):
        self._load(text)
        if not with_load_mocks:
            return self.parser._parse_import()
        with patch.object(GlobalParser, "_load_symbol_type_list"), \
                patch.object(GlobalParser, "_load_symbol", return_value=["---"]):
            return self.parser._parse_import()

    def test_b18_wildcard_mixed_rejected(self):
        """通配符必须独占导入表。"""
        for text in ("from m import a, *;", "from m import * *;"):
            with self.subTest(text=text):
                self.assert_rejected(self._from_import(text),
                                     "Wildcard imports must stand alone.")

    def test_b18_import_trailing_comma_rejected(self):
        """from导入表的尾随逗号是编译错误。"""
        self.assert_rejected(self._from_import("from m import a,;"),
                             "A trailing comma is not allowed in an import list.")

    def test_b18_import_dotted_name_trailing_dot_rejected(self):
        """`import a.;`的尾随点报定向错误。"""
        self.assert_rejected(self._import("import a.;"),
                             "Expected an identifier after '.'.")
        self.assert_rejected(self._from_import("from a. import b;"),
                             "Expected an identifier after '.'.")

    def test_b18_import_empty_module_rejected(self):
        """`import ;`报"需要模块名"而不是Cannot find module。"""
        self.assert_rejected(self._import("import ;"),
                             "Expected a module name after 'import'.")

    def test_b18_documented_import_forms_accepted(self):
        """`import m;`、`from m import *;`、`from m import a, b;`仍然合法。"""
        self.assertIsNotNone(self._import("import m;", with_load_mocks=True))
        self.assertEqual(self.parser._error_count, 0)
        self.assertIsNotNone(self._from_import("from m import *;", with_load_mocks=True))
        self.assertEqual(self.parser._error_count, 0)
        self.assertIsNotNone(self._from_import("from m import a, b;", with_load_mocks=True))
        self.assertEqual(self.parser._error_count, 0)

    # ---------- B19：接口/类头部 ----------

    def test_b19_interface_impl_rejected(self):
        """接口不能用impl继承接口。"""
        self._load("interface I impl J { }")
        self.assert_rejected(self.parser._parse_class(["interface"]),
                             "Interfaces inherit with 'extends': 'impl' is not allowed "
                             "on an interface.")

    def test_b19_interface_instance_property_rejected(self):
        """接口不能声明实例属性。"""
        self._load("{ int32 x; }")
        self.assert_rejected(self.parser._parse_class_body("I", ["interface"]),
                             "Interfaces cannot declare instance properties.")

    def test_b19_interface_static_property_accepted(self):
        """接口的static属性仍然合法。"""
        self._load("{ static int32 x = 1; }")
        self.assertIsNotNone(self.parser._parse_class_body("I", ["interface"]))
        self.assertEqual(self.parser._error_count, 0)

    def test_b19_class_multiple_extends_rejected(self):
        """类不支持多重继承。"""
        self._load("class C extends A, B { }")
        self.assert_rejected(self.parser._parse_class([]),
                             "Classes cannot extend multiple parent classes.")

    def test_b19_interface_multiple_extends_accepted(self):
        """`interface I extends J, K`与`class C impl I, J`仍然合法。"""
        self._load("interface I extends J, K { }")
        self.assertIsNotNone(self.parser._parse_class(["interface"]))
        self.assertEqual(self.parser._error_count, 0)
        self._load("class C impl I, J { }")
        self.assertIsNotNone(self.parser._parse_class([]))
        self.assertEqual(self.parser._error_count, 0)

    # ---------- B20：自由函数修饰符 ----------

    def test_b20_free_function_modifiers_rejected(self):
        """static/wrapper/abstract不能修饰模块级自由函数。"""
        for text, fragment in (
                ("static fn probe() -> () { }",
                 "'static' is not allowed on a free function"),
                ("static sq probe() -> () { }",
                 "'static' is not allowed on a free function"),
                ("wrapper fn probe() -> () { }",
                 "'wrapper' is not allowed on a free function"),
                ("abstract fn probe() -> () { }",
                 "'abstract' is not allowed on a free function"),
                ("abstract sq probe() -> () { }",
                 "'abstract' is not allowed on a free function")):
            with self.subTest(text=text):
                self._load(text)
                self.assert_rejected(self.parser._parse_def(), fragment)

    def test_b20_visibility_and_export_modifiers_accepted(self):
        """可见性前缀与export在自由函数上仍然合法。"""
        for text in ("public fn probe() -> () { }",
                     "export fn probe() -> () { }",
                     "export sq probe() -> () { }"):
            with self.subTest(text=text):
                self._load(text)
                self.assertIsNotNone(self.parser._parse_def())
                self.assertEqual(self.parser._error_count, 0)

    # ---------- B24：类成员auto ----------

    def test_b24_class_member_auto_rejected(self):
        """类成员的auto（含static）全部拒绝。"""
        for prefixes, text in (([], "auto x;"),
                               (["static"], "auto x = 1;")):
            with self.subTest(text=text):
                self._load(text)
                self.assert_rejected(self.parser._parse_property("C", prefixes),
                                     "'auto' is only allowed for local variables with an "
                                     "initializer (class members can not use 'auto').")

    def test_b24_local_auto_still_accepted(self):
        """函数体内带初值的`auto`局部量不受影响。"""
        self._load("auto x = 1;")
        self.parser._block_depth = 1
        with patch.object(GlobalParser, "_add_parsing_slice", return_value="SLICE0"):
            result = self.parser._parse_decl_stmt()
        self.assertIsNotNone(result)
        self.assertEqual(self.parser._error_count, 0)


class TestTypeShapeAndRecovery(unittest.TestCase):
    """类型形状判定与错误恢复（见.ai_changes/0.1/266二.3、二.8）。"""

    def setUp(self):
        self.parser = GlobalParser("/test/workspace")
        self.parser._logger = MagicMock()

    def _tokens(self, text: str) -> list:
        """用真实词法分析器切分文本，去掉空白与注释记号。"""
        lexer = Lexer("/test/workspace")
        with patch("builtins.open", mock_open(read_data=text)):
            tokens = lexer.lex("/test/shape.vla")
        return [t for t in tokens if "_BLANK" not in t.type and "_COMMENT" not in t.type]

    def _load(self, tokens: list, index: int) -> None:
        self.parser._load_tokens(tokens + [_make_eof_token()])
        self.parser._current = index
        self.parser._src_info = SourceInfo("<test>")

    def test_empty_tuple_array_decl_shape(self):
        """`()[] a;`与裸`() a;`都按声明识别（见267二.7的答复"考虑支持`()`
        类型变量"；改前裸声明被当作C风格转换语句拒绝）。"""
        tokens = self._tokens("()[] a;")
        self.assertTrue(GlobalParser._GlobalParser__starts_with_tuple_decl(tokens[:-1]))
        bare = self._tokens("() a;")
        self.assertTrue(GlobalParser._GlobalParser__starts_with_tuple_decl(bare[:-1]))
        initialized = self._tokens("() a = ();")
        self.assertTrue(GlobalParser._GlobalParser__starts_with_tuple_decl(initialized[:-1]))
        # 以`()`开头但不是"类型 + 名字"的表达式形状仍不是声明
        expression = self._tokens("() == ();")
        self.assertFalse(GlobalParser._GlobalParser__starts_with_tuple_decl(expression[:-1]))

    def test_unit_variable_declaration_accepted(self):
        """`unit x;`是空元组类型变量（第279轮起类型名由此前的void改为unit）。"""
        tokens = self._tokens("unit x;")
        self._load(tokens, 0)
        with patch.object(GlobalParser, "_add_parsing_slice", return_value="SLICE0"):
            result = self.parser._parse_decl_stmt()
        self.assertIsNotNone(result)
        self.assertEqual(self.parser._error_count, 0)
        self.assertIn("unit%x", result[1])

    def test_empty_tuple_variable_declaration_accepted(self):
        """裸`() x;`在第267轮起被接受（`()`是合法的数据变量类型）。"""
        tokens = self._tokens("() x;")
        self._load(tokens, 0)
        with patch.object(GlobalParser, "_add_parsing_slice", return_value="SLICE0"):
            result = self.parser._parse_decl_stmt()
        self.assertIsNotNone(result)
        self.assertEqual(self.parser._error_count, 0)

    def test_empty_tuple_array_skip_type_shape(self):
        """__skip_type_shape把`()`后的`[]`一并跳过。"""
        tokens = self._tokens("()[] a;")
        after: int = GlobalParser._GlobalParser__skip_type_shape(tokens, 0)
        self.assertEqual(tokens[after].text, "a")

    def test_empty_return_group_function_type_decl_shape(self):
        """`() -> () f;`与`() -> ()[] fns;`按声明识别（空返回组，见266二.2）。"""
        tokens = self._tokens("() -> () f;")
        self.assertTrue(GlobalParser._GlobalParser__starts_with_tuple_decl(tokens[:-1]))
        array_tokens = self._tokens("() -> ()[] fns;")
        self.assertTrue(GlobalParser._GlobalParser__starts_with_tuple_decl(array_tokens[:-1]))

    def test_class_body_error_does_not_reparse_constructor_as_top_level(self):
        """类成员报错后跳过整个类体，构造函数不会被当作顶层函数再解析。"""
        tokens = self._tokens(
            "class C { auto x; public sq __new__() -> (this) { } } sq main() { }")
        index = next(i for i, t in enumerate(tokens) if "L_CURLY_BRACKET" in t.type)
        self._load(tokens, index)
        result = self.parser._parse_class_body("C", [])
        self.assertIsNone(result)
        self.assertEqual(self.parser._error_count, 1)
        self.assertEqual(self.parser._get_current().text, "sq")

    def test_static_interface_skips_its_body(self):
        """头部报错后跳过类体，类体里的fn不会被当成顶层定义。"""
        tokens = self._tokens("static interface I { fn f() -> (); } sq main() { }")
        index = next(i for i, t in enumerate(tokens) if "INTERFACE" in t.type)
        self._load(tokens, index)
        self.parser._GlobalParser__skip_class_header_and_body()
        self.assertEqual(self.parser._get_current().text, "sq")

    def test_from_import_dot_error_skips_import_line(self):
        """`from m. import a;`报错后跳过本行，不把`import a`再解析一次。"""
        tokens = self._tokens("from m. import a; sq main() { }")
        index = next(i for i, t in enumerate(tokens) if "IMPORT" in t.type)
        self._load(tokens, index)
        self.parser._GlobalParser__skip_import_line_after_error()
        self.assertEqual(self.parser._get_current().text, "sq")

    def test_class_header_error_skips_body(self):
        """类头报错（空泛型参数表）后跳过类体，不把构造函数当顶层定义。"""
        tokens = self._tokens(
            "class C::<> { public sq __new__() -> (this) { } } sq main() { }")
        self._load(tokens, 0)
        self.assertIsNone(self.parser._parse_def())
        self.assertEqual(self.parser._error_count, 1)
        self.assertEqual(self.parser._get_current().text, "sq")

    def test_class_multiple_parents_error_skips_body(self):
        """多父类报错后同样跳过类体（见.ai_changes/0.1/266二.8）。"""
        tokens = self._tokens(
            "class C extends A, B { public fn f() -> (int32 r) { r = 1; } } sq main() { }")
        self._load(tokens, 0)
        self.assertIsNone(self.parser._parse_def())
        self.assertEqual(self.parser._error_count, 1)
        self.assertEqual(self.parser._get_current().text, "sq")

    def test_class_header_recovery_stops_at_update_expression(self):
        """畸形类没有类体时，后续模块级更新式的`{...}`不被当类体吞掉
        （267.txt二.9的答复"尽可能收紧"）。"""
        tokens = self._tokens("class C v => { .v = 1; }; sq main() { }")
        index = next(i for i, t in enumerate(tokens) if t.text == "v")
        self._load(tokens, index)
        self.parser._GlobalParser__skip_class_header_and_body()
        self.assertIn("UPDATE", self.parser._get_current().type)

    def test_class_header_recovery_stops_at_assignment(self):
        """赋值表达式前的`{`同样不是类体（与更新式同一判据）。"""
        tokens = self._tokens("class C v = (); sq main() { }")
        index = next(i for i, t in enumerate(tokens) if t.text == "v")
        self._load(tokens, index)
        self.parser._GlobalParser__skip_class_header_and_body()
        self.assertIn("ASSIGN", self.parser._get_current().type)

    # ---------- 269：停止集合扩大到"任何不可能出现在类头与`{`之间的记号" ----------

    def test_class_header_recovery_stops_at_literals(self):
        """残缺类头后接模块级字面量（数组/元组/字符串/布尔）时停在字面量上，
        不再把后面的`{...}`当类体吞掉（268.txt二.11的答复"尽可能这么做"）。"""
        cases = [
            ("class C [1, 2]; sq main() { }", "INT32"),      # 数组字面量
            ("class C (1, 2); sq main() { }", "INT32"),      # 元组字面量
            ("class C \"{ not a body\"; sq main() { }", "STRING"),
            ("class C true; sq main() { }", "TRUE"),
        ]
        for text, stop_type in cases:
            with self.subTest(text=text):
                tokens = self._tokens(text)
                index = next(i for i, t in enumerate(tokens) if t.text == "C") + 1
                self._load(tokens, index)
                self.parser._GlobalParser__skip_class_header_and_body()
                self.assertIn(stop_type, self.parser._get_current().type)

    def test_class_header_recovery_stops_at_async_block(self):
        """`async { ... }`块的`{`不再被当类体吞掉（268轮只收`=>`/`=`，此处原先
        会越过async继续吞块）。"""
        tokens = self._tokens("class C async { }; sq main() { }")
        index = next(i for i, t in enumerate(tokens) if t.text == "C") + 1
        self._load(tokens, index)
        self.parser._GlobalParser__skip_class_header_and_body()
        self.assertIn("ASYNC", self.parser._get_current().type)

    def test_class_header_recovery_stops_at_statement_keyword(self):
        """语句级关键字（return/if等）同样停止：它们不可能出现在类头里。"""
        for keyword in ("return", "if"):
            text = f"class C {keyword} {{ }} sq main() {{ }}"
            with self.subTest(text=text):
                tokens = self._tokens(text)
                index = next(i for i, t in enumerate(tokens) if t.text == "C") + 1
                self._load(tokens, index)
                self.parser._GlobalParser__skip_class_header_and_body()
                self.assertIn(keyword.upper(), self.parser._get_current().type)

    def test_class_header_recovery_stops_at_operator(self):
        """运算符（如`-`/`+`）前的`{`不是类体：类头里没有中缀/前缀运算。"""
        tokens = self._tokens("class C - { }; sq main() { }")
        index = next(i for i, t in enumerate(tokens) if t.text == "C") + 1
        self._load(tokens, index)
        self.parser._GlobalParser__skip_class_header_and_body()
        self.assertIn("SUB", self.parser._get_current().type)

    def test_class_header_recovery_stops_at_r_curly(self):
        """游离的`}`不可能属于类头：停在那里，不再越过它吞掉后面的块。"""
        tokens = self._tokens("class C } sq main() { }")
        index = next(i for i, t in enumerate(tokens) if t.text == "C") + 1
        self._load(tokens, index)
        self.parser._GlobalParser__skip_class_header_and_body()
        self.assertIn("R_CURLY_BRACKET", self.parser._get_current().type)

    def test_class_header_recovery_qualified_update_still_stops(self):
        """限定名接收者的更新式（`m.v => {...};`）：点号链是类头合法记号，
        扫描越过它、停在`=>`上。"""
        tokens = self._tokens("class C m.v => { .v = 1; }; sq main() { }")
        index = next(i for i, t in enumerate(tokens) if t.text == "C") + 1
        self._load(tokens, index)
        self.parser._GlobalParser__skip_class_header_and_body()
        self.assertIn("UPDATE", self.parser._get_current().type)

    def test_class_header_recovery_nested_generics_still_skip_body(self):
        """类头合法记号不停止：嵌套泛型（`>>`为RSHIFT）的extends列表之后
        仍找到类体并跳过。"""
        tokens = self._tokens(
            "class C extends A::<B::<int32>> { fn f() -> (); } sq main() { }")
        index = next(i for i, t in enumerate(tokens) if t.text == "extends")
        self._load(tokens, index)
        self.parser._GlobalParser__skip_class_header_and_body()
        self.assertEqual(self.parser._get_current().text, "sq")

    def test_class_header_recovery_function_type_still_skip_body(self):
        """extends写函数类型（含`(`/`)`/`->`）时同样仍跳过类体。"""
        tokens = self._tokens(
            "class C extends (int32) -> (int32) { fn f() -> (); } sq main() { }")
        index = next(i for i, t in enumerate(tokens) if t.text == "extends")
        self._load(tokens, index)
        self.parser._GlobalParser__skip_class_header_and_body()
        self.assertEqual(self.parser._get_current().text, "sq")

    def test_class_header_recovery_static_class_behavior_unchanged(self):
        """CLASS保持停止：它是_handle_error的重启记号，`static class`报错后
        该类自身会按普通类再解析一遍（既有行为，见_CLASS_HEADER_STOP_TYPES的
        注释），本轮不动。"""
        tokens = self._tokens("static class C { fn f() -> (); } sq main() { }")
        index = next(i for i, t in enumerate(tokens) if "CLASS" in t.type)
        self._load(tokens, index)
        self.parser._GlobalParser__skip_class_header_and_body()
        self.assertIn("CLASS", self.parser._get_current().type)


if __name__ == "__main__":
    os.chdir("./violac/unit_test")
    unittest.main()
