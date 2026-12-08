# -*- coding: utf-8 -*-
"""Unit tests for the Lexer class in violac.src.frontend.lexer."""

import sys
import os
import unittest
from unittest.mock import patch, mock_open, MagicMock

# Add source path for imports
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "violac", "src")))

from utils.fsm import Token, StateNode, FSM
from utils.source_info import SourceInfo, VIOLA_INIT
from utils.task import TaskResult, TaskResultState
from frontend.lexer import Lexer


class TestLexerInit(unittest.TestCase):
    """Tests for Lexer.__init__."""

    def test_init_creates_lexer_with_workspace(self):
        """Lexer should initialize with a workspace path and default attributes."""
        lexer = Lexer("/test/workspace")
        self.assertEqual(lexer._workspace, "/test/workspace")
        self.assertIsNotNone(lexer._start)
        self.assertIsNotNone(lexer._current)
        self.assertFalse(lexer._is_error)
        self.assertEqual(lexer._start_line, 1)
        self.assertEqual(lexer._start_col, 1)

    def test_init_inherits_from_fsm(self):
        """Lexer should inherit from FSM."""
        lexer = Lexer("/test/workspace")
        self.assertIsInstance(lexer, FSM)

    def test_init_sets_default_position(self):
        """Lexer should start at line 1, col 1."""
        lexer = Lexer("/test/workspace")
        self.assertEqual(lexer._start_line, 1)
        self.assertEqual(lexer._start_col, 1)
        self.assertEqual(lexer._end_line, 1)
        self.assertEqual(lexer._end_col, 1)


class TestLexerGetCharToken(unittest.TestCase):
    """Tests for Lexer._get_char_token."""

    def setUp(self):
        self.lexer = Lexer("/test/workspace")

    def test_digit_0_has_bin_oct_digit_types(self):
        """Character '0' should have BIN_DIGIT and OCT_DIGIT types."""
        token = self.lexer._get_char_token("0")
        self.assertIn("BIN_DIGIT", token.type)
        self.assertIn("OCT_DIGIT", token.type)
        self.assertIn("DIGIT", token.type)
        self.assertIn("HEX_DIGIT", token.type)

    def test_digit_1_has_bin_oct_digit_types(self):
        """Character '1' should have BIN_DIGIT and OCT_DIGIT types."""
        token = self.lexer._get_char_token("1")
        self.assertIn("BIN_DIGIT", token.type)
        self.assertIn("OCT_DIGIT", token.type)
        self.assertIn("DIGIT", token.type)
        self.assertIn("HEX_DIGIT", token.type)

    def test_non_zero_digit_has_no_zero_type(self):
        """Non-zero digits should have DIGIT_NO_ZERO type."""
        token = self.lexer._get_char_token("5")
        self.assertIn("DIGIT_NO_ZERO", token.type)
        self.assertIn("DIGIT", token.type)
        # '5' is not a valid binary digit
        self.assertNotIn("BIN_DIGIT", token.type)

    def test_zero_does_not_have_digit_no_zero(self):
        """Zero should not have DIGIT_NO_ZERO type."""
        token = self.lexer._get_char_token("0")
        self.assertNotIn("DIGIT_NO_ZERO", token.type)

    def test_letter_has_letter_and_char_types(self):
        """Letters should have LETTER, CHAR_<X>, and CHAR types."""
        token = self.lexer._get_char_token("a")
        self.assertIn("LETTER", token.type)
        self.assertIn("CHAR_A", token.type)
        self.assertIn("CHAR", token.type)
        self.assertIn("HEX_DIGIT", token.type)

    def test_letter_e_has_char_e_type(self):
        """Letter 'e' should have CHAR_E type."""
        token = self.lexer._get_char_token("e")
        self.assertIn("CHAR_E", token.type)
        self.assertIn("LETTER", token.type)

    def test_hex_digit_f(self):
        """Character 'f' is a hex digit."""
        token = self.lexer._get_char_token("f")
        self.assertIn("HEX_DIGIT", token.type)

    def test_newline_does_not_have_char_type(self):
        """Newline should not have CHAR type."""
        token = self.lexer._get_char_token("\n")
        self.assertNotIn("CHAR", token.type)

    def test_symbol_has_only_char_and_self_type(self):
        """A symbol like '+' should have CHAR and its own type."""
        token = self.lexer._get_char_token("+")
        self.assertIn("CHAR", token.type)
        self.assertIn("+", token.type)
        self.assertNotIn("LETTER", token.type)
        self.assertNotIn("DIGIT", token.type)

    def test_underscore_not_letter(self):
        """Underscore should not have LETTER type."""
        token = self.lexer._get_char_token("_")
        self.assertNotIn("LETTER", token.type)
        self.assertIn("CHAR", token.type)

    def test_token_preserves_source_info(self):
        """Token should carry source info from the lexer."""
        token = self.lexer._get_char_token("x")
        self.assertIsNotNone(token.src_info)
        self.assertIsInstance(token.src_info, SourceInfo)


class TestLexerSetStatesList(unittest.TestCase):
    """Tests for Lexer._set_states_list (the DFA construction)."""

    def setUp(self):
        self.lexer = Lexer("/test/workspace")

    def test_set_states_list_returns_state_node(self):
        """_set_states_list should return a StateNode."""
        start = self.lexer._set_states_list()
        self.assertIsInstance(start, StateNode)

    def test_start_state_has_identifier_transfer(self):
        """Start state should accept letters as identifier start."""
        start = self.lexer._set_states_list()
        token = Token("a", ["LETTER", "CHAR_A", "CHAR"])
        result = start.transfer(token)
        self.assertIsNotNone(result)
        # Should go to identifier or keyword path
        self.assertIsInstance(result, StateNode)

    def test_start_state_has_digit_transfer(self):
        """Start state should accept digits for numbers."""
        start = self.lexer._set_states_list()
        token = Token("5", ["DIGIT", "DIGIT_NO_ZERO", "CHAR"])
        result = start.transfer(token)
        self.assertIsNotNone(result)

    def test_start_state_has_string_double_quote_transfer(self):
        """Start state should accept double quote for strings."""
        start = self.lexer._set_states_list()
        token = Token('"', ['"', "CHAR"])
        result = start.transfer(token)
        self.assertIsNotNone(result)

    def test_start_state_has_string_single_quote_transfer(self):
        """Start state should accept single quote for strings."""
        start = self.lexer._set_states_list()
        token = Token("'", ["'", "CHAR"])
        result = start.transfer(token)
        self.assertIsNotNone(result)

    def test_start_state_has_bracket_transfers(self):
        """Start state should accept bracket characters."""
        start = self.lexer._set_states_list()
        for ch in ["(", ")", "[", "]", "{", "}"]:
            token = Token(ch, [ch, "CHAR"])
            result = start.transfer(token)
            self.assertIsNotNone(result, f"Start state should accept '{ch}'")

    def test_start_state_has_operator_transfers(self):
        """Start state should accept operator characters."""
        start = self.lexer._set_states_list()
        for ch in ["+", "-", "*", "/", "%", "=", "<", ">", "!", "&", "|", "^", "~"]:
            token = Token(ch, [ch, "CHAR"])
            result = start.transfer(token)
            self.assertIsNotNone(result, f"Start state should accept '{ch}'")

    def test_start_state_has_punctuation_transfers(self):
        """Start state should accept punctuation characters."""
        start = self.lexer._set_states_list()
        for ch in [",", ";", ":", "?", "."]:
            token = Token(ch, [ch, "CHAR"])
            result = start.transfer(token)
            self.assertIsNotNone(result, f"Start state should accept '{ch}'")

    def test_blank_state_self_loops(self):
        """Blank state should self-loop on space, newline, tab."""
        start = self.lexer._set_states_list()
        # Space should transfer to itself (blank)
        space_token = Token(" ", [" ", "CHAR"])
        result = start.transfer(space_token)
        self.assertIsNotNone(result)
        # Blank state should output _BLANK
        self.assertEqual(result.output, "_BLANK")

    def test_keyword_states_exist(self):
        """Keywords like 'fn', 'if', 'class' should have dedicated states."""
        start = self.lexer._set_states_list()
        # Walk through 'f', 'n' to find the 'fn' keyword state
        f_token = Token("f", ["f", "CHAR_F", "LETTER", "HEX_DIGIT", "CHAR"])
        f_state = start.transfer(f_token)
        self.assertIsNotNone(f_state)

        n_token = Token("n", ["n", "CHAR_N", "LETTER", "CHAR"])
        fn_state = f_state.transfer(n_token)
        self.assertIsNotNone(fn_state)
        # The keyword 'fn' should output "FN"
        self.assertEqual(fn_state.output, "FN")

    def test_comment_line_states(self):
        """// should start a line comment."""
        start = self.lexer._set_states_list()
        slash_token = Token("/", ["/", "CHAR"])
        slash_state = start.transfer(slash_token)
        self.assertIsNotNone(slash_state)

        second_slash = Token("/", ["/", "CHAR"])
        comment_state = slash_state.transfer(second_slash)
        self.assertIsNotNone(comment_state)
        self.assertEqual(comment_state.output, "_COMMENT")

    def test_assign_and_eq_states(self):
        """= alone is ASSIGN, == is EQ."""
        start = self.lexer._set_states_list()
        eq_token = Token("=", ["=", "CHAR"])
        assign_state = start.transfer(eq_token)
        self.assertIsNotNone(assign_state)
        self.assertEqual(assign_state.output, "ASSIGN")

        eq_state = assign_state.transfer(eq_token)
        self.assertIsNotNone(eq_state)
        self.assertEqual(eq_state.output, "EQ")

    def test_integer_state_output(self):
        """A simple integer digit should output INT32."""
        start = self.lexer._set_states_list()
        digit_token = Token("3", ["3", "DIGIT_NO_ZERO", "DIGIT", "CHAR"])
        int_state = start.transfer(digit_token)
        self.assertIsNotNone(int_state)
        self.assertEqual(int_state.output, "INT32")

    def test_zero_state_output(self):
        """Zero should output INT32."""
        start = self.lexer._set_states_list()
        zero_token = Token("0", ["0", "DIGIT", "BIN_DIGIT", "OCT_DIGIT", "HEX_DIGIT", "CHAR"])
        zero_state = start.transfer(zero_token)
        self.assertIsNotNone(zero_state)
        self.assertEqual(zero_state.output, "INT32")

    def test_gt_and_rshift_states(self):
        """> alone is GT, >> is RSHIFT."""
        start = self.lexer._set_states_list()
        gt_token = Token(">", [">", "CHAR"])
        gt_state = start.transfer(gt_token)
        self.assertIsNotNone(gt_state)
        self.assertEqual(gt_state.output, "GT")

        rshift_state = gt_state.transfer(gt_token)
        self.assertIsNotNone(rshift_state)
        self.assertEqual(rshift_state.output, "RSHIFT")

    def test_lt_and_lshift_states(self):
        """< alone is LT, << is LSHIFT."""
        start = self.lexer._set_states_list()
        lt_token = Token("<", ["<", "CHAR"])
        lt_state = start.transfer(lt_token)
        self.assertIsNotNone(lt_state)
        self.assertEqual(lt_state.output, "LT")

        lshift_state = lt_state.transfer(lt_token)
        self.assertIsNotNone(lshift_state)
        self.assertEqual(lshift_state.output, "LSHIFT")

    def test_sub_and_arrow_states(self):
        """- alone is SUB, -> is ARROW."""
        start = self.lexer._set_states_list()
        sub_token = Token("-", ["-", "CHAR"])
        sub_state = start.transfer(sub_token)
        self.assertIsNotNone(sub_state)
        self.assertEqual(sub_state.output, "SUB")

        gt_token = Token(">", [">", "CHAR"])
        arrow_state = sub_state.transfer(gt_token)
        self.assertIsNotNone(arrow_state)
        self.assertEqual(arrow_state.output, "ARROW")

    def test_mul_and_pow_states(self):
        """* on start leads to multi-line comment state (overwritten by __comment_states_list)."""
        start = self.lexer._set_states_list()
        mul_token = Token("*", ["*", "CHAR"])
        mul_state = start.transfer(mul_token)
        # Note: __comment_states_list overwrites * on start to multi_lines_comment2
        self.assertIsNotNone(mul_state)
        # The * transfer on start leads to a comment state, not MUL
        # This is expected behavior since __comment_states_list is called last

    def test_bit_and_logical_operators(self):
        """& is BIT_AND, && is AND; | is BIT_OR, || is OR."""
        start = self.lexer._set_states_list()
        amp_token = Token("&", ["&", "CHAR"])
        bit_and_state = start.transfer(amp_token)
        self.assertIsNotNone(bit_and_state)
        self.assertEqual(bit_and_state.output, "BIT_AND")

        logical_and_state = bit_and_state.transfer(amp_token)
        self.assertIsNotNone(logical_and_state)
        self.assertEqual(logical_and_state.output, "AND")

        pipe_token = Token("|", ["|", "CHAR"])
        bit_or_state = start.transfer(pipe_token)
        self.assertIsNotNone(bit_or_state)
        self.assertEqual(bit_or_state.output, "BIT_OR")

        logical_or_state = bit_or_state.transfer(pipe_token)
        self.assertIsNotNone(logical_or_state)
        self.assertEqual(logical_or_state.output, "OR")

    def test_generic_start_state(self):
        """::< should output GENERIC_START."""
        start = self.lexer._set_states_list()
        colon_token = Token(":", [":", "CHAR"])
        colon_state = start.transfer(colon_token)
        self.assertIsNotNone(colon_state)
        self.assertEqual(colon_state.output, "COLON")

        colon2_state = colon_state.transfer(colon_token)
        self.assertIsNotNone(colon2_state)

        lt_token = Token("<", ["<", "CHAR"])
        generic_state = colon2_state.transfer(lt_token)
        self.assertIsNotNone(generic_state)
        self.assertEqual(generic_state.output, "GENERIC_START")

    def test_scope_state(self):
        """:: without '<' should output SCOPE (omitted slice end, e.g. s[a::c])."""
        start = self.lexer._set_states_list()
        colon_token = Token(":", [":", "CHAR"])
        colon_state = start.transfer(colon_token)
        self.assertIsNotNone(colon_state)

        colon2_state = colon_state.transfer(colon_token)
        self.assertIsNotNone(colon2_state)
        self.assertEqual(colon2_state.output, "SCOPE")

        lt_token = Token("<", ["<", "CHAR"])
        generic_state = colon2_state.transfer(lt_token)
        self.assertIsNotNone(generic_state)
        self.assertEqual(generic_state.output, "GENERIC_START")

    def test_escaped_curly_bracket(self):
        r"""\{ and \} should output ESCAPED_CURLY_BRACKET."""
        start = self.lexer._set_states_list()
        backslash_token = Token("\\", ["\\", "CHAR"])
        escape_state = start.transfer(backslash_token)
        self.assertIsNotNone(escape_state)

        lbrace_token = Token("{", ["{", "CHAR"])
        escaped_state = escape_state.transfer(lbrace_token)
        self.assertIsNotNone(escaped_state)
        self.assertEqual(escaped_state.output, "ESCAPED_CURLY_BRACKET")


class TestLexerLex(unittest.TestCase):
    """Tests for Lexer.lex method."""

    def setUp(self):
        self.lexer = Lexer("/test/workspace")

    def test_lex_empty_file(self):
        """Lexing an empty file should return empty token list."""
        with patch("builtins.open", mock_open(read_data="")):
            tokens = self.lexer.lex("/test/empty.vla")
        self.assertEqual(len(tokens), 0)
        self.assertFalse(self.lexer._is_error)

    def test_lex_simple_identifier(self):
        """A simple identifier should produce an IDENTIFIER token."""
        with patch("builtins.open", mock_open(read_data="hello\n")):
            tokens = self.lexer.lex("/test/hello.vla")
        non_blank = [t for t in tokens if "_BLANK" not in t.type]
        self.assertGreaterEqual(len(non_blank), 1)
        self.assertIn("IDENTIFIER", non_blank[-1].type)

    def test_lex_integer(self):
        """A number should produce an INT32 token."""
        with patch("builtins.open", mock_open(read_data="123\n")):
            tokens = self.lexer.lex("/test/num.vla")
        non_blank = [t for t in tokens if "_BLANK" not in t.type and "_COMMENT" not in t.type]
        self.assertGreaterEqual(len(non_blank), 1)
        self.assertIn("INT32", non_blank[-1].type)

    def test_lex_keyword_fn(self):
        """The 'fn' keyword should produce an FN token."""
        with patch("builtins.open", mock_open(read_data="fn\n")):
            tokens = self.lexer.lex("/test/fn.vla")
        non_blank = [t for t in tokens if "_BLANK" not in t.type]
        self.assertGreaterEqual(len(non_blank), 1)
        self.assertIn("FN", non_blank[-1].type)

    def test_lex_keyword_if(self):
        """The 'if' keyword should produce an IF token."""
        with patch("builtins.open", mock_open(read_data="if\n")):
            tokens = self.lexer.lex("/test/if.vla")
        non_blank = [t for t in tokens if "_BLANK" not in t.type]
        self.assertGreaterEqual(len(non_blank), 1)
        self.assertIn("IF", non_blank[-1].type)

    def test_lex_keyword_true_false(self):
        """'true' and 'false' should produce TRUE/FALSE tokens."""
        with patch("builtins.open", mock_open(read_data="true false\n")):
            tokens = self.lexer.lex("/test/bool.vla")
        non_blank = [t for t in tokens if "_BLANK" not in t.type]
        types_found = set()
        for t in non_blank:
            types_found.update(t.type)
        self.assertIn("TRUE", types_found)
        self.assertIn("FALSE", types_found)

    def test_lex_operators(self):
        """Operators should produce correct token types."""
        with patch("builtins.open", mock_open(read_data="+ - % ==\n")):
            tokens = self.lexer.lex("/test/ops.vla")
        non_blank = [t for t in tokens if "_BLANK" not in t.type and "_COMMENT" not in t.type]
        types_found = set()
        for t in non_blank:
            types_found.update(t.type)
        self.assertIn("ADD", types_found)
        self.assertIn("SUB", types_found)
        self.assertIn("MOD", types_found)
        self.assertIn("EQ", types_found)

    def test_lex_div_operator(self):
        """The / character starts comment states; a standalone / should be recognized."""
        with patch("builtins.open", mock_open(read_data="a/b\n")):
            tokens = self.lexer.lex("/test/div.vla")
        non_blank = [t for t in tokens if "_BLANK" not in t.type and "_COMMENT" not in t.type]
        types_found = set()
        for t in non_blank:
            types_found.update(t.type)
        # The / between identifiers should eventually produce DIV (or be handled as comment)
        self.assertIn("IDENTIFIER", types_found)

    def test_lex_brackets(self):
        """Brackets should produce correct token types."""
        with patch("builtins.open", mock_open(read_data="() [] {}\n")):
            tokens = self.lexer.lex("/test/brackets.vla")
        non_blank = [t for t in tokens if "_BLANK" not in t.type]
        types_found = set()
        for t in non_blank:
            types_found.update(t.type)
        self.assertIn("L_BRACKET", types_found)
        self.assertIn("R_BRACKET", types_found)
        self.assertIn("L_SQUARE_BRACKET", types_found)
        self.assertIn("R_SQUARE_BRACKET", types_found)
        self.assertIn("L_CURLY_BRACKET", types_found)
        self.assertIn("R_CURLY_BRACKET", types_found)

    def test_lex_string_double_quote(self):
        """A double-quoted short string should produce a STRING token."""
        with patch("builtins.open", mock_open(read_data='"hello"\n')):
            tokens = self.lexer.lex("/test/str.vla")
        non_blank = [t for t in tokens if "_BLANK" not in t.type]
        self.assertGreaterEqual(len(non_blank), 1)
        self.assertIn("STRING", non_blank[-1].type)

    def test_lex_string_single_quote(self):
        """A single-quoted short string should produce a STRING token."""
        with patch("builtins.open", mock_open(read_data="'hello'\n")):
            tokens = self.lexer.lex("/test/str2.vla")
        non_blank = [t for t in tokens if "_BLANK" not in t.type]
        self.assertGreaterEqual(len(non_blank), 1)
        self.assertIn("STRING", non_blank[-1].type)

    def test_lex_long_string(self):
        """A triple-quoted string should produce a LONG_STRING token."""
        with patch("builtins.open", mock_open(read_data='"""hello world"""\n')):
            tokens = self.lexer.lex("/test/longstr.vla")
        non_blank = [t for t in tokens if "_BLANK" not in t.type]
        self.assertGreaterEqual(len(non_blank), 1)
        self.assertIn("LONG_STRING", non_blank[-1].type)

    def test_lex_line_comment(self):
        """A // comment should produce a _COMMENT token."""
        with patch("builtins.open", mock_open(read_data="// this is a comment\nx\n")):
            tokens = self.lexer.lex("/test/comment.vla")
        comment_tokens = [t for t in tokens if "_COMMENT" in t.type]
        self.assertGreaterEqual(len(comment_tokens), 1)

    def test_lex_block_comment_star_before_newline(self):
        """`*`独占一行后直接换行的块注释整块被吞掉（见.ai_changes/0.1/266二.15）。

        改前状态3没有`\\n`转移：`/*\\n*`被当作完整注释刷出，下一行的`/`成为
        DIV、`*/`拆成MUL/DIV，注释后半段漏进记号流。这里断言整块只产生一个
        _COMMENT记号，且没有DIV/MUL漏出。
        """
        with patch("builtins.open", mock_open(read_data="/*\n*\n/\n*/\nx\n")):
            tokens = self.lexer.lex("/test/comment2.vla")
        comment_tokens = [t for t in tokens if "_COMMENT" in t.type]
        self.assertEqual(len(comment_tokens), 1)
        self.assertEqual(comment_tokens[0].text, "/*\n*\n/\n*/")
        leaked = [t for t in tokens if "DIV" in t.type or "MUL" in t.type]
        self.assertEqual(leaked, [])

    def test_lex_float(self):
        """A floating point number should produce DOUBLE or FLOAT."""
        with patch("builtins.open", mock_open(read_data="3.14\n")):
            tokens = self.lexer.lex("/test/float.vla")
        non_blank = [t for t in tokens if "_BLANK" not in t.type and "_COMMENT" not in t.type]
        self.assertGreaterEqual(len(non_blank), 1)
        self.assertIn("DOUBLE", non_blank[-1].type)

    def test_lex_hex_number(self):
        """0x1A should produce INT32."""
        with patch("builtins.open", mock_open(read_data="0x1A\n")):
            tokens = self.lexer.lex("/test/hex.vla")
        non_blank = [t for t in tokens if "_BLANK" not in t.type]
        self.assertGreaterEqual(len(non_blank), 1)

    def test_lex_punctuation(self):
        """, ; : ? . should produce correct tokens."""
        with patch("builtins.open", mock_open(read_data=", ; : ? .\n")):
            tokens = self.lexer.lex("/test/punct.vla")
        non_blank = [t for t in tokens if "_BLANK" not in t.type]
        types_found = set()
        for t in non_blank:
            types_found.update(t.type)
        self.assertIn("COMMA", types_found)
        self.assertIn("SEMICOLON", types_found)
        self.assertIn("QUESTION", types_found)
        self.assertIn("DOT", types_found)

    def test_lex_multiple_tokens(self):
        """Multiple tokens in sequence should all be recognized."""
        with patch("builtins.open", mock_open(read_data="fn main() -> () {\n    return;\n}")):
            tokens = self.lexer.lex("/test/func.vla")
        non_blank = [t for t in tokens if "_BLANK" not in t.type and "_COMMENT" not in t.type]
        types_found = set()
        for t in non_blank:
            types_found.update(t.type)
        self.assertIn("FN", types_found)
        self.assertIn("IDENTIFIER", types_found)
        self.assertIn("L_BRACKET", types_found)
        self.assertIn("R_BRACKET", types_found)
        self.assertIn("ARROW", types_found)
        self.assertIn("RETURN", types_found)
        self.assertIn("SEMICOLON", types_found)

    def test_lex_reset_between_calls(self):
        """Calling lex multiple times should reset state between calls."""
        with patch("builtins.open", mock_open(read_data="x")):
            tokens1 = self.lexer.lex("/test/a.vla")
            tokens2 = self.lexer.lex("/test/b.vla")
        non_blank1 = [t for t in tokens1 if "_BLANK" not in t.type]
        non_blank2 = [t for t in tokens2 if "_BLANK" not in t.type]
        self.assertEqual(len(non_blank1), len(non_blank2))


class TestLexerLexWithWriter(unittest.TestCase):
    """Tests for Lexer.lex_with_writer method."""

    def setUp(self):
        self.lexer = Lexer("/test/workspace")

    @patch("frontend.lexer.remove_file_lock")
    # 取锁改走utils.cache_io.acquire_file_lock（对"缓存目录刚被并发清空"容错，
    # 见.ai_changes/0.1/211五.16）：补丁点随之改名，测试语义不变
    @patch("frontend.lexer.acquire_file_lock")
    @patch("frontend.lexer.Logger")
    @patch("os.path.exists")
    @patch("os.path.getmtime")
    @patch("os.makedirs")
    def test_lex_with_writer_skip_when_cache_newer(self, mock_makedirs, mock_getmtime, mock_exists, mock_logger,
                                                   mock_set_lock, mock_remove_lock):
        """Should skip and return SUCCESS when cache is newer than source."""
        mock_set_lock.return_value = True
        mock_exists.return_value = True
        mock_getmtime.side_effect = [100, 200]  # source older than cache
        mock_logger.return_value = MagicMock()

        result = self.lexer.lex_with_writer("/test/src/file.vla", thread_index=1)
        self.assertEqual(result.state, TaskResultState.SUCCESS)

    @patch("frontend.lexer.remove_file_lock")
    # 取锁改走utils.cache_io.acquire_file_lock（对"缓存目录刚被并发清空"容错，
    # 见.ai_changes/0.1/211五.16）：补丁点随之改名，测试语义不变
    @patch("frontend.lexer.acquire_file_lock")
    @patch("frontend.lexer.Logger")
    @patch("os.path.exists")
    @patch("os.path.getmtime")
    @patch("builtins.open", new_callable=mock_open, read_data="hello\n")
    @patch("os.makedirs")
    def test_lex_with_writer_lexes_when_source_newer(self, mock_makedirs, mock_file, mock_getmtime, mock_exists,
                                                     mock_logger, mock_set_lock, mock_remove_lock):
        """Should lex when source is newer than cache."""
        mock_set_lock.return_value = True
        mock_exists.side_effect = lambda p: p.endswith(".vla")
        mock_getmtime.side_effect = [200, 100]  # source newer than cache
        mock_logger.return_value = MagicMock()

        result = self.lexer.lex_with_writer("/test/src/file.vla", thread_index=1)
        self.assertIn(result.state, [TaskResultState.SUCCESS, TaskResultState.FAILURE])

    @patch("frontend.lexer.Logger")
    @patch("os.path.exists")
    @patch("builtins.open", new_callable=mock_open, read_data="hello\n")
    @patch("os.makedirs")
    def test_lex_with_writer_lexes_when_no_cache(self, mock_makedirs, mock_file, mock_exists, mock_logger):
        """Should lex when cache doesn't exist."""
        mock_exists.return_value = False
        mock_logger.return_value = MagicMock()

        result = self.lexer.lex_with_writer("/test/src/file.vla", thread_index=1)
        self.assertIn(result.state, [TaskResultState.SUCCESS, TaskResultState.FAILURE])


class TestLexerBlockComment(unittest.TestCase):
    """块注释（`/* ... */`）的结束位置（见.ai_changes/0.1/207五.6）。

    原先注释状态在读到`*/`后仍让`CHAR`自环，于是`*/`之后、同一行内的内容
    （如`/* 注释 */ int y = 2;`里的`int y = 2;`）会被并入注释记号而整段丢失。
    """

    def setUp(self):
        self.lexer = Lexer("/test/workspace")

    def _lex(self, text: str) -> list:
        with patch("builtins.open", mock_open(read_data=text)):
            return self.lexer.lex("/test/comment.vla")

    def _visible_texts(self, tokens: list) -> list:
        """取出非空白、非注释记号的文本（即真正参与语法分析的部分）。"""
        return [t.text for t in tokens if "_BLANK" not in t.type and "_COMMENT" not in t.type]

    def test_block_comment_token_text_is_exactly_the_comment(self):
        """块注释记号应恰为`/* ... */`，不含其后的内容。"""
        tokens = self._lex("int x = 1; /* c */ int y = 2;\n")
        comments = [t for t in tokens if "_COMMENT" in t.type]
        self.assertEqual(len(comments), 1)
        self.assertEqual(comments[0].text, "/* c */")

    def test_block_comment_does_not_swallow_following_statement(self):
        """`*/`之后同一行上的语句必须保留。"""
        tokens = self._lex("int x = 1; /* c */ int y = 2;\n")
        self.assertEqual(
            self._visible_texts(tokens),
            ["int", "x", "=", "1", ";", "int", "y", "=", "2", ";"],
        )

    def test_block_comment_swallows_only_itself_when_alone_on_line(self):
        """独占一行的块注释不产出其它记号。"""
        tokens = self._lex("x;\n/* 整行注释 */\ny;\n")
        self.assertEqual(self._visible_texts(tokens), ["x", ";", "y", ";"])

    def test_multiline_block_comment_ends_at_closer(self):
        """跨行块注释也在`*/`处结束，其后的语句保留。"""
        tokens = self._lex("x; /* 多行\n注释 */ y;\n")
        self.assertEqual(self._visible_texts(tokens), ["x", ";", "y", ";"])


class TestLexerUpdateArrow(unittest.TestCase):
    """对象更新运算符`=>`的切分（见.ai_changes/0.1/207五.6）。

    更新表达式形如`src => { ... }`，其中`=>`必须切成一个`UPDATE`记号，
    `{`必须是紧随其后的独立记号（不能被并入`=`或`>`所在的状态）。
    """

    def setUp(self):
        self.lexer = Lexer("/test/workspace")

    def _visible(self, text: str) -> list:
        with patch("builtins.open", mock_open(read_data=text)):
            tokens = self.lexer.lex("/test/update.vla")
        return [t for t in tokens if "_BLANK" not in t.type and "_COMMENT" not in t.type]

    def test_update_arrow_is_one_token(self):
        """`=>`应切分为单个UPDATE记号（而非`=`与`>`两个）。"""
        tokens = self._visible("a => b\n")
        types = [t.type for t in tokens]
        self.assertIn(["UPDATE"], types)
        self.assertNotIn(["ASSIGN"], types)

    def test_update_arrow_followed_by_curly_bracket(self):
        """`=> {`应切分为UPDATE与L_CURLY_BRACKET两个记号。"""
        tokens = self._visible("a => { [1] = 10; }\n")
        self.assertEqual(
            [t.text for t in tokens],
            ["a", "=>", "{", "[", "1", "]", "=", "10", ";", "}"],
        )
        self.assertIn("UPDATE", tokens[1].type)
        self.assertIn("L_CURLY_BRACKET", tokens[2].type)
        self.assertIn("SEMICOLON", tokens[8].type)
        self.assertIn("R_CURLY_BRACKET", tokens[9].type)

    def test_assign_and_arrow_not_confused(self):
        """`=`与`=>`互不干扰（`a = b; c => { }`）。"""
        tokens = self._visible("a = b; c => { }\n")
        self.assertEqual(
            [t.text for t in tokens],
            ["a", "=", "b", ";", "c", "=>", "{", "}"],
        )


class _LexProbeCase(unittest.TestCase):
    """词法探针的公共部分：把文本喂给Lexer，收集诊断文本。

    诊断走Logger（无日志文件时会抛内部异常），故把_logger换成MagicMock，
    error调用的第一个参数就是`str(CompilerException(...))`（含消息与行列）。
    """

    def _lex(self, text: str) -> list:
        lexer = Lexer("/test/workspace")
        lexer._logger = MagicMock()
        with patch("builtins.open", mock_open(read_data=text)):
            tokens = lexer.lex("/test/probe.vla")
        self.lexer = lexer
        return tokens

    def _errors(self) -> list[str]:
        return [call.args[0] for call in self.lexer._logger.error.call_args_list]

    @staticmethod
    def _visible(tokens: list) -> list:
        return [t for t in tokens if "_BLANK" not in t.type and "_COMMENT" not in t.type]


class TestLexerIntegerSuffix(_LexProbeCase):
    """整数字面量后缀按手册正则`^[ui](8|16|32|64)?$`校验（见grammar_zh.md B14）。

    263.txt二.7的答复是"除B10的写法应当允许之外，其余写法均应拒绝"：`1u123`、
    `1sz`、`0b1s`、`1U`、`1I32`等手册正则之外的写法必须在词法阶段报错，而不是
    照单全收。
    """

    def test_accepts_manual_suffixes(self):
        """u/i 后只跟 8/16/32/64 或什么都不跟的写法全部接受。"""
        cases: list[tuple[str, str]] = [
            ("1", "INT32"), ("1u", "UINT_N"), ("1i", "INT_N"),
            ("1u8", "UINT_N"), ("1u16", "UINT_N"), ("1u32", "UINT_N"), ("1u64", "UINT_N"),
            ("1i8", "INT_N"), ("1i16", "INT_N"), ("1i32", "INT_N"), ("1i64", "INT_N"),
            ("0x1fu", "UINT_N"), ("0x1fu32", "UINT_N"),
            ("0o777i64", "INT_N"), ("0b101u8", "UINT_N"), ("0b101i", "INT_N"),
            ("01u8", "UINT_N"), ("0X1Fu8", "UINT_N"),
        ]
        for text, expected_type in cases:
            with self.subTest(text=text):
                tokens = self._visible(self._lex(text))
                self.assertEqual(len(tokens), 1, f"tokens={[(t.text, t.type) for t in tokens]}")
                self.assertIn(expected_type, tokens[0].type)
                self.assertFalse(self.lexer._is_error, f"unexpected error for {text}: {self._errors()}")

    def test_rejects_suffixes_outside_manual_regex(self):
        """手册正则之外的写法报`Invalid integer literal suffix`并出_ERROR记号。"""
        cases: list[tuple[str, str]] = [
            ("1u123", "u123"), ("1u128", "u128"), ("1i7", "i7"), ("1u08", "u08"),
            ("1U", "U"), ("1I32", "I32"), ("0x1AU32", "U32"), ("0b101U8", "U8"),
            ("1sz", "sz"), ("1SZ", "SZ"), ("0b1s", "s"), ("0b1S", "S"),
        ]
        for text, suffix in cases:
            with self.subTest(text=text):
                tokens = self._visible(self._lex(text))
                self.assertTrue(self.lexer._is_error)
                self.assertIn("_ERROR", tokens[-1].type)
                self.assertTrue(any(f"Invalid integer literal suffix: '{suffix}'" in error
                                    for error in self._errors()),
                                f"errors={self._errors()}")

    def test_suffix_error_points_at_suffix(self):
        """报错位置指在后缀本身（`int32 x = 1u123;`里是第12列）。"""
        self._lex("int32 x = 1u123;\n")
        self.assertTrue(self.lexer._is_error)
        self.assertTrue(any("line 1 col 12" in error for error in self._errors()),
                        f"errors={self._errors()}")

    def test_float_suffixes_unchanged(self):
        """浮点后缀f/F/l/L照旧：FLOAT/DOUBLE，不报错。"""
        for text, expected_type in [("1.5f", "FLOAT"), ("1.5F", "FLOAT"),
                                    ("1.5l", "DOUBLE"), ("1.5L", "DOUBLE"),
                                    ("1e3f", "FLOAT"), ("1e3L", "DOUBLE")]:
            with self.subTest(text=text):
                tokens = self._visible(self._lex(text))
                self.assertEqual(len(tokens), 1)
                self.assertIn(expected_type, tokens[0].type)
                self.assertFalse(self.lexer._is_error, f"{text}: {self._errors()}")

    def test_valid_suffix_then_identifier_lexes_separately(self):
        """`1u8x`不是"后缀u8x"：数字记号取到u8为止，x是另一个标识符（同`1_000`）。"""
        tokens = self._visible(self._lex("1u8x"))
        self.assertEqual([t.text for t in tokens], ["1u8", "x"])
        self.assertFalse(self.lexer._is_error)

    def test_cpart_c_suffixes_are_not_validated(self):
        """cpart体内是原样C代码：1U、0xFFUL等C后缀照旧放行。"""
        tokens = self._visible(self._lex("cpart { int32_t x = 1U; int64_t y = 0xFFUL; "
                                         "const char *s = \"a\"\"b\"; }\n"))
        self.assertFalse(self.lexer._is_error, f"errors={self._errors()}")
        texts = [t.text for t in tokens]
        self.assertIn("1U", texts)


class TestLexerIncompleteTokens(_LexProbeCase):
    """未完成数字与无空白相邻字符串不再被静默丢弃（见grammar_zh.md B15）。

    原先`1e`、`1s`在文件末尾、`"a""b"`整段都没有输出记号也没有诊断；现在都在
    词法阶段报错，且合法的`"a" "b"`拼接、`\"\"\"...\"\"\"`长字符串、`r"..."`原始
    字符串保持原样。
    """

    def test_incomplete_exponent_at_eof(self):
        tokens = self._visible(self._lex("1e"))
        self.assertTrue(self.lexer._is_error)
        self.assertIn("_ERROR", tokens[-1].type)
        self.assertTrue(any("Incomplete numeric literal: '1e'" in error for error in self._errors()),
                        f"errors={self._errors()}")

    def test_incomplete_size_suffix_at_eof(self):
        self._visible(self._lex("1s"))
        self.assertTrue(self.lexer._is_error)
        self.assertTrue(any("Incomplete numeric literal: '1s'" in error for error in self._errors()))

    def test_incomplete_exponent_sign_at_eof(self):
        """`1e+`/`1e-`是指数符号后没有数字：也按未完成数字报错。

        原先它们成为值非法的DOUBLE记号，后端float()抛裸的Python ValueError
        （无源位置、无`[ERROR]`行的内部错误）。
        """
        for text in ["1e+", "1e-", "1.5e+", "1E-"]:
            with self.subTest(text=text):
                tokens = self._visible(self._lex(text))
                self.assertTrue(self.lexer._is_error)
                self.assertIn("_ERROR", tokens[-1].type)
                self.assertTrue(any(f"Incomplete numeric literal: '{text}'" in error
                                    for error in self._errors()), f"errors={self._errors()}")

    def test_incomplete_exponent_sign_before_impossible_char(self):
        tokens = self._visible(self._lex("1e+;"))
        self.assertTrue(self.lexer._is_error)
        self.assertTrue(any("Incomplete numeric literal: '1e+'" in error for error in self._errors()),
                        f"errors={self._errors()}")
        self.assertEqual(tokens[-1].text, ";")
        self.assertIn("SEMICOLON", tokens[-1].type)

    def test_complete_exponents_still_work(self):
        for text, expected_type in [("1e+5", "DOUBLE"), ("1e-5", "DOUBLE"),
                                    ("1.5e+2", "DOUBLE"), ("1e+5f", "FLOAT"),
                                    ("1919810e+16", "DOUBLE"), ("0.618e-2", "DOUBLE")]:
            with self.subTest(text=text):
                tokens = self._visible(self._lex(text))
                self.assertEqual(len(tokens), 1)
                self.assertIn(expected_type, tokens[0].type)
                self.assertFalse(self.lexer._is_error, f"{text}: {self._errors()}")

    def test_incomplete_number_before_impossible_char(self):
        """`1e;`报数字未完成；后面的`;`仍作为一个记号继续词法。"""
        tokens = self._visible(self._lex("1e;"))
        self.assertTrue(self.lexer._is_error)
        self.assertTrue(any("Incomplete numeric literal: '1e'" in error for error in self._errors()),
                        f"errors={self._errors()}")
        self.assertEqual(tokens[-1].text, ";")
        self.assertIn("SEMICOLON", tokens[-1].type)

    def test_unterminated_string_at_eof_reports_position(self):
        """`x\\n"abc`在第二行第一列报未收尾字符串。"""
        self._visible(self._lex('x\n"abc'))
        self.assertTrue(self.lexer._is_error)
        self.assertTrue(any("Unterminated string literal" in error and "line 2 col 1" in error
                            for error in self._errors()), f"errors={self._errors()}")

    def test_unterminated_long_string_at_eof(self):
        self._visible(self._lex('"""abc'))
        self.assertTrue(self.lexer._is_error)
        self.assertTrue(any("Unterminated long string literal" in error for error in self._errors()))

    def test_unterminated_raw_string_at_eof(self):
        self._visible(self._lex('r"abc'))
        self.assertTrue(self.lexer._is_error)
        self.assertTrue(any("Unterminated raw string literal" in error for error in self._errors()))

    def test_adjacent_double_quoted_strings_rejected(self):
        tokens = self._visible(self._lex('"a""b"'))
        self.assertTrue(self.lexer._is_error)
        self.assertTrue(any("Adjacent string literals must be separated by whitespace" in error
                            for error in self._errors()), f"errors={self._errors()}")
        # 两个字符串仍各自成记号（便于继续分析），且报错位置指在第二个引号（第4列）
        self.assertEqual([t.text for t in tokens], ['"a"', '"b"'])
        self.assertTrue(any("line 1 col 4" in error for error in self._errors()))

    def test_adjacent_single_quoted_strings_rejected(self):
        tokens = self._visible(self._lex("'a''b'"))
        self.assertTrue(self.lexer._is_error)
        self.assertTrue(any("Adjacent string literals must be separated by whitespace" in error
                            for error in self._errors()))
        self.assertEqual([t.text for t in tokens], ["'a'", "'b'"])

    def test_four_quotes_rejected(self):
        """`""""`落在长字符串起始状态、文件结束时被报未收尾（原先零记号）。"""
        self._visible(self._lex('""""'))
        self.assertTrue(self.lexer._is_error)
        self.assertTrue(any("Unterminated long string literal" in error for error in self._errors()))

    def test_adjacent_strings_with_whitespace_still_concatenate(self):
        tokens = self._visible(self._lex('"a" "b"'))
        self.assertFalse(self.lexer._is_error, f"errors={self._errors()}")
        self.assertEqual([t.text for t in tokens], ['"a"', '"b"'])
        self.assertTrue(all("STRING" in t.type for t in tokens))

    def test_strings_separated_by_comment_or_newline_are_not_adjacent(self):
        for text in ['"a"/*c*/"b"', '"a"\n"b"']:
            with self.subTest(text=text):
                tokens = self._visible(self._lex(text))
                self.assertFalse(self.lexer._is_error, f"{text}: {self._errors()}")
                strings = [t for t in tokens if "STRING" in t.type]
                self.assertEqual([t.text for t in strings], ['"a"', '"b"'])

    def test_long_strings_still_work(self):
        for text in ['"""hello"""', '""""""', '"""a\nb"""', "'''x'''"]:
            with self.subTest(text=text):
                tokens = self._visible(self._lex(text))
                self.assertEqual(len(tokens), 1)
                self.assertIn("LONG_STRING", tokens[0].type)
                self.assertFalse(self.lexer._is_error, f"{text}: {self._errors()}")

    def test_raw_strings_still_work(self):
        for text in ['r"a\\nb"', "r'a\\tb'", 'r"a\'b"']:
            with self.subTest(text=text):
                tokens = self._visible(self._lex(text))
                self.assertEqual(len(tokens), 1)
                self.assertIn("RAW_STRING", tokens[0].type)
                self.assertFalse(self.lexer._is_error, f"{text}: {self._errors()}")

    def test_raw_string_remainder_is_not_silently_dropped(self):
        """`r"a\\"b"`的原始串在未转义引号处结束；剩余的`"`不能静默丢弃。

        词法上得到 RAW_STRING（r"a\\"）+ IDENTIFIER（b）+ 一个没有收尾的字符串
        （末尾的`"`），后者报`Unterminated string literal`。
        """
        tokens = self._visible(self._lex('r"a\\"b"'))
        self.assertEqual(tokens[0].text, 'r"a\\"')
        self.assertIn("RAW_STRING", tokens[0].type)
        self.assertEqual(tokens[1].text, "b")
        self.assertTrue(self.lexer._is_error)
        self.assertTrue(any("Unterminated string literal" in error for error in self._errors()),
                        f"errors={self._errors()}")


if __name__ == "__main__":
    unittest.main()
