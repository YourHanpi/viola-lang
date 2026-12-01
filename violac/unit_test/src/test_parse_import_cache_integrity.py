# -*- coding: utf-8 -*-
"""Global parse cache hits require a complete, current import map."""
import os
import sys
import tempfile
import threading
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(
    os.path.dirname(__file__), "..", "..", "..", "violac", "src")))

from frontend import global_parser  # noqa: E402
from frontend.utils import ParsingResult, TokenStreamIO  # noqa: E402
from utils.cache_io import write_text_atomic  # noqa: E402
from utils.file_marks import (  # noqa: E402
    GLOBAL_COMMAND_POSTFIX, IMPORTS_POSTFIX, SYMBOL_TABLE_POSTFIX, TOKEN_POSTFIX)
from utils.import_cache import parse_import_cache, read_import_cache, serialize_import_cache  # noqa: E402
from backend import symbol  # noqa: E402


class TestParseImportCacheIntegrity(unittest.TestCase):
    def test_deferred_parse_does_not_publish_partial_symbol_types(self):
        """A parse that still needs imports must not publish a fresh partial .vlasymt."""
        with tempfile.TemporaryDirectory() as workspace:
            source = os.path.join(workspace, "main.vla")
            cache_path = os.path.join(workspace, "main")
            with open(source, "w", encoding="utf-8") as file:
                file.write("import dependency;\nsq main() -> () {}\n")

            parser = global_parser.GlobalParser(workspace)

            def cache_is_fresh(path, src_path):
                return path.endswith(TOKEN_POSTFIX)

            def defer_for_dependency(_tokens):
                parser._tasks.append(
                    ["violac", "parse", os.path.join(workspace, "dependency.vla")])
                return None

            with patch.object(global_parser, "_cache_is_fresh", side_effect=cache_is_fresh), \
                    patch.object(TokenStreamIO, "try_read", return_value=[]), \
                    patch.object(parser, "parse", side_effect=defer_for_dependency), \
                    patch.object(parser, "_dump_symbol_type_list") as dump:
                result = parser.parse_from_file(cache_path, source)

            self.assertIsNone(result)
            self.assertEqual(1, len(parser._tasks))
            dump.assert_not_called()

    def test_missing_import_table_forces_global_reparse(self):
        with tempfile.TemporaryDirectory() as workspace:
            source = os.path.join(workspace, "main.vla")
            cache_path = os.path.join(workspace, "main")
            with open(source, "w", encoding="utf-8") as file:
                file.write("sq main() -> () {}\n")

            parser = global_parser.GlobalParser(workspace)
            parser._logger = MagicMock()
            rebuilt = ParsingResult(
                ["CALL FINISH"], [], [], True,
                {"viola.os.exit": "viola.os.exit"},
            )
            with patch.object(global_parser, "_cache_is_fresh", return_value=True), \
                    patch.object(global_parser, "note_cache_rebuild_attempt", return_value=True), \
                    patch.object(TokenStreamIO, "try_read", return_value=[]), \
                    patch.object(parser, "parse", return_value=rebuilt) as parse, \
                    patch.object(parser, "_dump_symbol_type_list"), \
                    patch.object(parser, "_invalidate_expr_command_cache"):
                result = parser.parse_from_file(cache_path, source)
            self.assertIs(result, rebuilt)
            parse.assert_called_once()

    def test_import_table_older_than_symbol_table_is_rejected(self):
        with tempfile.TemporaryDirectory() as workspace:
            source = os.path.join(workspace, "main.vla")
            cache_path = os.path.join(workspace, "main")
            imports_path = cache_path + ".vlaimports"
            symbol_path = cache_path + SYMBOL_TABLE_POSTFIX
            with open(source, "w", encoding="utf-8") as file:
                file.write("sq main() -> () {}\n")
            with open(imports_path, "w", encoding="utf-8") as file:
                symbol_text = f"{source}\n{workspace}\n---\n"
                file.write(serialize_import_cache(
                    {"viola.os.exit": "viola.os.exit"}, symbol_text))
            with open(symbol_path, "w", encoding="utf-8") as file:
                file.write(symbol_text)
            os.utime(imports_path, (1000, 1000))
            os.utime(symbol_path, (2000, 2000))
            parser = global_parser.GlobalParser(workspace)
            with patch.object(global_parser, "_cache_is_fresh", return_value=True):
                self.assertFalse(parser._record_import_module_paths(cache_path, source))

    def test_missing_import_member_with_equal_mtimes_is_rejected(self):
        """A valid-looking truncated map must not be accepted as a current cache."""
        with tempfile.TemporaryDirectory() as workspace:
            source = os.path.join(workspace, "main.vla")
            cache_path = os.path.join(workspace, "main")
            imports_path = cache_path + IMPORTS_POSTFIX
            symbol_path = cache_path + SYMBOL_TABLE_POSTFIX
            with open(source, "w", encoding="utf-8") as file:
                file.write("import viola.os;\nsq main() -> () {}\n")
            symbol_text = f"{source}\n{workspace}\n---\n"
            with open(symbol_path, "w", encoding="utf-8") as file:
                file.write(symbol_text)

            complete = serialize_import_cache(
                {"viola.os.exit": "viola.os.exit"}, symbol_text)
            footer = complete.splitlines(keepends=True)[-1]
            # Simulate a row dropped from an otherwise well-formed cache while retaining
            # its original checksum and a coarse-filesystem timestamp for the new symtab.
            with open(imports_path, "w", encoding="utf-8") as file:
                file.write(footer)
            os.utime(imports_path, (2000, 2000))
            os.utime(symbol_path, (2000, 2000))

            parser = global_parser.GlobalParser(workspace)
            parser._logger = MagicMock()
            with patch.object(global_parser, "_cache_is_fresh", return_value=True):
                self.assertFalse(parser._record_import_module_paths(cache_path, source))
            self.assertIsNone(parse_import_cache(footer, symbol_text))

    def test_import_table_from_another_symbol_table_generation_is_rejected(self):
        """The import map and symbol table must be from the same write generation."""
        with tempfile.TemporaryDirectory() as workspace:
            source = os.path.join(workspace, "main.vla")
            cache_path = os.path.join(workspace, "main")
            imports_path = cache_path + IMPORTS_POSTFIX
            symbol_path = cache_path + SYMBOL_TABLE_POSTFIX
            with open(source, "w", encoding="utf-8") as file:
                file.write("import viola.os;\nsq main() -> () {}\n")
            old_symbol_text = f"{source}\n{workspace}\n---\nold-entry\n---\n"
            new_symbol_text = f"{source}\n{workspace}\n---\nnew-entry\n---\n"
            write_text_atomic(symbol_path, old_symbol_text)
            write_text_atomic(
                imports_path,
                serialize_import_cache({"old": "old.module.member"}, old_symbol_text))

            symbol_written = threading.Event()
            allow_import_write = threading.Event()
            observed: list[bool] = []
            errors: list[BaseException] = []

            def writer() -> None:
                try:
                    write_text_atomic(symbol_path, new_symbol_text)
                    # Model equal mtimes on a coarse timestamp filesystem: the old,
                    # individually intact import file now appears no older than symtab.
                    os.utime(symbol_path, (3000, 3000))
                    os.utime(imports_path, (3000, 3000))
                    symbol_written.set()
                    if not allow_import_write.wait(5):
                        raise AssertionError("reader did not release the writer")
                    write_text_atomic(
                        imports_path,
                        serialize_import_cache({"new": "new.module.member"}, new_symbol_text))
                    os.utime(symbol_path, (4000, 4000))
                    os.utime(imports_path, (4000, 4000))
                except BaseException as error:
                    errors.append(error)
                    symbol_written.set()

            def reader() -> None:
                if not symbol_written.wait(5):
                    errors.append(AssertionError("writer did not publish the symbol table"))
                    allow_import_write.set()
                    return
                parser = global_parser.GlobalParser(workspace)
                parser._logger = MagicMock()
                with patch.object(global_parser, "_cache_is_fresh", return_value=True):
                    observed.append(parser._record_import_module_paths(cache_path, source))
                allow_import_write.set()

            writer_thread = threading.Thread(target=writer)
            reader_thread = threading.Thread(target=reader)
            writer_thread.start()
            reader_thread.start()
            writer_thread.join(5)
            reader_thread.join(5)
            self.assertFalse(writer_thread.is_alive())
            self.assertFalse(reader_thread.is_alive())
            self.assertEqual([], errors)
            self.assertEqual([False], observed)
            self.assertEqual(
                {"new": "new.module.member"},
                read_import_cache(imports_path, symbol_path))

    def test_parsing_result_writer_round_trips_a_bound_import_table(self):
        with tempfile.TemporaryDirectory() as workspace:
            source = os.path.join(workspace, "main.vla")
            cache_path = os.path.join(workspace, "main")
            with open(source, "w", encoding="utf-8") as file:
                file.write("sq main() -> () {}\n")

            result = ParsingResult(
                ["CALL FINISH"], [], [], True,
                {"exit": "viola.os.exit"},
            )
            result.write(cache_path, source, workspace)

            loaded = ParsingResult.read(cache_path)
            self.assertEqual({"exit": "viola.os.exit"}, loaded.imports)
            table = symbol.SymbolTable.read_from(cache_path + SYMBOL_TABLE_POSTFIX)
            self.assertIn("viola.os", table._visible_imported_namespaces)

    def test_global_parsing_result_without_import_table_is_incomplete(self):
        with tempfile.TemporaryDirectory() as workspace:
            cache_path = os.path.join(workspace, "main")
            with open(cache_path + GLOBAL_COMMAND_POSTFIX, "w", encoding="utf-8") as file:
                file.write("CALL FINISH\n")
            with open(cache_path + SYMBOL_TABLE_POSTFIX, "w", encoding="utf-8") as file:
                file.write(f"{cache_path}\n{workspace}\n---\n")
            with patch.object(TokenStreamIO, "try_read_lists", return_value=[]):
                with self.assertRaises(FileNotFoundError):
                    ParsingResult.read(cache_path)

    def test_global_parsing_result_with_truncated_import_table_is_incomplete(self):
        with tempfile.TemporaryDirectory() as workspace:
            cache_path = os.path.join(workspace, "main")
            symbol_text = f"{cache_path}\n{workspace}\n---\n"
            with open(cache_path + GLOBAL_COMMAND_POSTFIX, "w", encoding="utf-8") as file:
                file.write("CALL FINISH\n")
            with open(cache_path + SYMBOL_TABLE_POSTFIX, "w", encoding="utf-8") as file:
                file.write(symbol_text)
            complete = serialize_import_cache(
                {"viola.os.exit": "viola.os.exit"}, symbol_text)
            with open(cache_path + IMPORTS_POSTFIX, "w", encoding="utf-8") as file:
                file.write(complete.splitlines(keepends=True)[-1])
            with patch.object(TokenStreamIO, "try_read_lists", return_value=[]):
                with self.assertRaises(FileNotFoundError):
                    ParsingResult.read(cache_path)
            with self.assertRaises(FileNotFoundError):
                symbol.SymbolTable.read_from(cache_path + SYMBOL_TABLE_POSTFIX)


if __name__ == "__main__":
    unittest.main()
