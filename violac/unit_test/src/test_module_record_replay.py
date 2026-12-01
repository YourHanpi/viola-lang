# -*- coding: utf-8 -*-
"""Module registration records are compiler-internal, not source-level imports."""
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(
    os.path.dirname(__file__), "..", "..", "..", "violac", "src")))

from backend import symbol  # noqa: E402
.diff
.diff


class TestModuleRecordReplay(unittest.TestCase):
    @staticmethod
    def _write_record(workspace, type_descriptors, tuple_method_requests=()):
        src_path = os.path.join(workspace, "module.vla")
        record_path = os.path.join(workspace, "module.vlareg")
        with open(src_path, "w", encoding="utf-8") as source:
            source.write("sq main() -> () {}\n")
        with open(record_path, "w", encoding="utf-8") as record:
            record.write(f"{os.path.abspath(src_path)}\n---\n")
            for descriptor in type_descriptors:
                record.write(f"T|{descriptor}\n")
            for method_kind, descriptor in tuple_method_requests:
                record.write(f"Q|{method_kind}|{descriptor}\n")
        return src_path, record_path

    @staticmethod
    def _add_generic_function(table, name="sampleFunc", generic_args=("T",)):
        args = [symbol.GenericArgument(table._src_info, item) for item in generic_args]
        function_type = symbol.FunctionTypeName(
            table._src_info, args, [], list(generic_args))
        function = symbol.FunctionName(
            table._src_info, table.namespace, f"{name}$_0", function_type,
            [f"arg{index}" for index in range(len(args))], [], True)
        table.add(function, name, None)
        table.add(function, name, args)
        table._generic_table.add_func_def(function)
        return function

    @staticmethod
    def _add_generic_class(table, name="SampleClass", generic_args=("T",)):
        cls = symbol.ClassName(
            table._src_info, table.namespace, name, None, False, False, list(generic_args))
        table.add(cls, name, None)
        table._generic_table.add_cls_def(cls)
        return cls

    def test_implicit_exception_types_resolve_in_internal_mode(self):
        with tempfile.TemporaryDirectory() as workspace:
            descriptors = [
                "(viola$lang$exception$Exception)",
                "(viola$lang$exception$Exception) -> ()",
                "(viola$lang$exception$Exception, viola$lang$exception$Exception)",
                "(viola$lang$exception$Exception, viola$lang$exception$Exception) -> ()",
            ]
            pair_descriptor = "(viola$lang$int32, viola$lang$int32)"
            descriptors.append(pair_descriptor)
            tuple_methods = [
                ("tostring", pair_descriptor),
                ("eq", pair_descriptor),
                ("ne", pair_descriptor),
            ]
            src_path, record_path = self._write_record(workspace, descriptors, tuple_methods)
            table = symbol.SymbolTable(src_path, workspace)
            generic_function = self._add_generic_function(table)
            with open(record_path, "a", encoding="utf-8") as record:
                record.write(
                    f"F|{generic_function.name}|viola$lang$exception$Exception\n")
            # Source code must explicitly import the exception namespace; compiler
            # metadata is allowed to resolve its implicit exception-handler types.
            self.assertIsNone(table.resolve_type_name(descriptors[0]))
            with table.internal_resolution():
                pair_type = table.resolve_type_name(pair_descriptor)
            self.assertIsInstance(pair_type, symbol.TupleTypeName)
            generic_requests = {}
            tuple_to_string_methods = {}
            tuple_eq_methods = {}
            tuple_ne_methods = {}
            with patch.object(symbol.SymbolTable, "read_from", return_value=table), \
                    patch.object(symbol, "_GENERIC_FUNC_INSTANCE_REQUESTS", generic_requests), \
                    patch.object(symbol, "_TUPLE_TO_STRING_METHODS", tuple_to_string_methods), \
                    patch.object(symbol, "_TUPLE_EQ_METHODS", tuple_eq_methods), \
                    patch.object(symbol, "_TUPLE_NE_METHODS", tuple_ne_methods):
                self.assertTrue(symbol.replay_module_record(record_path, src_path, "unused"))
            self.assertIn(generic_function.name, generic_requests)
            self.assertIn(pair_type.name, tuple_to_string_methods)
            self.assertIn(pair_type.name, tuple_eq_methods)
            self.assertIn(pair_type.name, tuple_ne_methods)

    def test_matching_generic_function_and_class_requests_replay(self):
        with tempfile.TemporaryDirectory() as workspace:
            src_path, record_path = self._write_record(workspace, [])
            table = symbol.SymbolTable(src_path, workspace)
            generic_function = self._add_generic_function(table)
            generic_class = self._add_generic_class(table)
            generic_method = symbol.MethodName(
                table._src_info, generic_class, "convert",
                symbol.FunctionTypeName(table._src_info, [], [], ["U"]),
                False, True, [], [], symbol.Modifier.PUBLIC, True,
                own_generic_args=["U"])
            generic_class.add_method("convert", generic_method)
            method_marker = symbol.GenericMethodMarker.create(
                table._src_info, generic_class.name,
                symbol.GenericMethodMarker.method_key_of("convert", 1))
            with open(record_path, "a", encoding="utf-8") as record:
                record.write(f"F|{generic_function.name}|viola$lang$int32\n")
                record.write(f"C|{generic_class.name}|viola$lang$int32\n")
                record.write(
                    f"C|{generic_class.name}|{symbol.type_descriptor(method_marker)}|"
                    "viola$lang$int32|viola$lang$string\n")

            generic_requests = {}
            module_records = {}
            module_cache_path = os.path.splitext(record_path)[0]
            class_requests = {}
            module_records = {}
            module_cache_path = os.path.splitext(record_path)[0]
            with patch.object(symbol.SymbolTable, "read_from", return_value=table), \
                    patch.object(symbol, "_GENERIC_FUNC_INSTANCE_REQUESTS", generic_requests), \
                    patch.object(symbol, "_GENERIC_CLS_INSTANCE_REQUESTS", class_requests), \
                    patch.object(symbol, "_MODULE_RECORDS", module_records):
                self.assertTrue(symbol.replay_module_record(record_path, src_path, "unused"))

            self.assertEqual(
                {(symbol.INT32,)}, generic_requests[generic_function.name])
            self.assertEqual(
                class_requests[generic_class.name],
                module_records[module_cache_path].cls_requests[generic_class.name])
            with patch.object(symbol, "_MODULE_RECORDS", module_records):
                external = symbol._external_generic_class_request_descriptors(
                    generic_class.name, os.path.join(workspace, "defining-module-cache"))
                local = symbol._external_generic_class_request_descriptors(
                    generic_class.name, module_cache_path)
            self.assertEqual({
                (symbol.type_descriptor(symbol.INT32),),
                tuple(symbol.type_descriptor(item) for item in
                      (method_marker, symbol.INT32, symbol.StringTypeName)),
            }, external)
            self.assertEqual(set(), local)
            self.assertEqual({
                (symbol.INT32,),
                (method_marker, symbol.INT32, symbol.StringTypeName),
            }, class_requests[generic_class.name])
            self.assertEqual(
                class_requests[generic_class.name],
                module_records[module_cache_path].cls_requests[generic_class.name])
            with patch.object(symbol, "_MODULE_RECORDS", module_records):
                external = symbol._external_generic_class_request_descriptors(
                    generic_class.name, os.path.join(workspace, "defining-module-cache"))
                local = symbol._external_generic_class_request_descriptors(
                    generic_class.name, module_cache_path)
            self.assertEqual({
                (symbol.type_descriptor(symbol.INT32),),
                tuple(symbol.type_descriptor(item) for item in
                      (method_marker, symbol.INT32, symbol.StringTypeName)),
            }, external)
            self.assertEqual(set(), local)

    def test_structurally_valid_but_unmatched_generic_requests_force_recompile(self):
        with tempfile.TemporaryDirectory() as workspace:
            src_path, record_path = self._write_record(workspace, [])
            table = symbol.SymbolTable(src_path, workspace)
            generic_function = self._add_generic_function(table)
            plain_function = symbol.FunctionName(
                table._src_info, table.namespace, "plainFunc$_0",
                symbol.FunctionTypeName(table._src_info, [symbol.INT32], []),
                ["value"], [], True)
            table.add(plain_function, "plainFunc", None)
            table.add(plain_function, "plainFunc", [symbol.INT32])
            generic_class = self._add_generic_class(table)
            plain_class = symbol.ClassName(
                table._src_info, table.namespace, "PlainClass", None, False, False)
            table.add(plain_class, "PlainClass", None)

            invalid_rows = [
                "F|missingFunc|viola$lang$int32",
                f"F|{generic_function.name}|viola$lang$int32|viola$lang$int32",
                f"F|{plain_function.name}|viola$lang$int32",
                "C|missingClass|viola$lang$int32",
                f"C|{generic_class.name}|viola$lang$int32|viola$lang$int32",
                f"C|{plain_class.name}|viola$lang$int32",
            ]
            with open(record_path, "a", encoding="utf-8") as record:
                record.writelines(row + "\n" for row in invalid_rows)

            func_requests = {}
            class_requests = {}
            with patch.object(symbol.SymbolTable, "read_from", return_value=table), \
                    patch.object(symbol, "_GENERIC_FUNC_INSTANCE_REQUESTS", func_requests), \
                    patch.object(symbol, "_GENERIC_CLS_INSTANCE_REQUESTS", class_requests), \
                    patch.object(symbol, "mark_module_unskippable") as mark_unskippable, \
                    patch.object(symbol.Logger, "warning"):
                self.assertFalse(symbol.replay_module_record(record_path, src_path, "unused"))

            mark_unskippable.assert_called_once()
            self.assertEqual({}, func_requests)
            self.assertEqual({}, class_requests)

    def test_invalid_generic_request_is_not_salvaged_during_rebuild(self):
        with tempfile.TemporaryDirectory() as workspace:
            src_path, record_path = self._write_record(workspace, [])
            cache_path = os.path.splitext(record_path)[0]
            table = symbol.SymbolTable(src_path, workspace)
            generic_function = self._add_generic_function(table)
            with open(record_path, "a", encoding="utf-8") as record:
                record.write(f"F|{generic_function.name}|viola$lang$int32|viola$lang$int32\n")

            invalid_requests = {}
            with patch.object(symbol.SymbolTable, "read_from", return_value=table), \
                    patch.object(symbol, "_INVALID_MODULE_RECORD_REQUESTS", invalid_requests), \
                    patch.object(symbol.Logger, "warning"):
                self.assertFalse(symbol.replay_module_record(record_path, src_path, "unused"))
                self.assertEqual(1, len(invalid_requests[cache_path]))
                with patch.object(symbol, "dependency_fingerprint_line", return_value=None), \
                        patch.object(symbol, "fingerprint_line", return_value="V|test-fingerprint"), \
                        patch.object(symbol, "class_facts_record_lines", return_value=[]):
                    symbol.flush_module_record(cache_path, src_path)

                with open(record_path, "r", encoding="utf-8") as record:
                    self.assertFalse(any(line.startswith("F|") for line in record))
                self.assertEqual({}, invalid_requests)

    def test_genuinely_missing_record_type_still_forces_recompile(self):
        with tempfile.TemporaryDirectory() as workspace:
            src_path, record_path = self._write_record(
                workspace, ["(missing.module.NotARealType)"])
            table = symbol.SymbolTable(src_path, workspace)
            with patch.object(symbol.SymbolTable, "read_from", return_value=table), \
                    patch.object(symbol, "mark_module_unskippable") as mark_unskippable, \
                    patch.object(symbol.Logger, "warning"):
                self.assertFalse(symbol.replay_module_record(record_path, src_path, "unused"))
            mark_unskippable.assert_called_once()

    def test_malformed_known_record_rows_reject_replay(self):
        malformed_rows = [
            "Q|unknown|(viola$lang$int32)",
            "Q|eq",
            "Q||(viola$lang$int32)",
            "Q|eq|",
            "Q|eq|(viola$lang$int32)|extra",
            "F|sampleFunc",
            "C|sampleClass",
            "F||viola$lang$int32",
            "C|sampleClass|",
            "F|sampleFunc|viola$lang$int32||viola$lang$string",
            "K|",
            "O|sampleClass|",
            "O|sampleClass|method% ",
            "T",
            "F",
            "C",
            "Q",
            "K",
            "O",
            "D",
            "V",
        ]
        for row in malformed_rows:
            with self.subTest(row=row), tempfile.TemporaryDirectory() as workspace:
                src_path, record_path = self._write_record(
                    workspace, ["(viola$lang$int32)"])
                with open(record_path, "a", encoding="utf-8") as record:
                    record.write(row + "\n")
                self.assertIsNone(symbol._read_module_record(record_path, src_path))
                # A structurally damaged record must be treated as a cache miss before
                # it can be reported as a successful module skip.
                self.assertFalse(symbol.replay_module_record(record_path, src_path, "unused"))

    def test_dependency_and_compiler_metadata_are_not_mistaken_for_bad_registrations(self):
        with tempfile.TemporaryDirectory() as workspace:
            src_path, record_path = self._write_record(
                workspace, ["(viola$lang$int32)"])
            with open(record_path, "a", encoding="utf-8") as record:
                record.write("D|dependency-digest\n")
                record.write("V|compiler-fingerprint\n")
                record.write("X|future-metadata\n")
            parsed = symbol._read_module_record(record_path, src_path)
            self.assertIsNotNone(parsed)
            self.assertEqual({"(viola$lang$int32)"}, parsed[0])

    def test_rebuild_salvages_valid_rows_around_malformed_rows(self):
        with tempfile.TemporaryDirectory() as workspace:
            src_path, record_path = self._write_record(
                workspace,
                ["(viola$lang$int32)"],
                [("eq", "(viola$lang$int32, viola$lang$int32)")],
            )
            with open(record_path, "a", encoding="utf-8") as record:
                record.write("Q|not-a-method|(viola$lang$int32)\n")
                record.write("F|incomplete\n")
            cache_path = os.path.splitext(record_path)[0]
            with patch.object(symbol, "dependency_fingerprint_line", return_value=None), \
                    patch.object(symbol, "fingerprint_line", return_value="V|test-fingerprint"), \
                    patch.object(symbol, "class_facts_record_lines", return_value=[]):
                symbol.flush_module_record(cache_path, src_path)
            parsed = symbol._read_module_record(record_path, src_path)
            self.assertIsNotNone(parsed)
            self.assertEqual({"(viola$lang$int32)"}, parsed[0])
            self.assertEqual(
                {("eq", "(viola$lang$int32, viola$lang$int32)")},
                parsed[3],
            )

    def test_replay_failure_does_not_commit_partial_global_requests_or_class_facts(self):
        with tempfile.TemporaryDirectory() as workspace:
            src_path, record_path = self._write_record(
                workspace, ["(viola$lang$int32)"])
            with open(record_path, "a", encoding="utf-8") as record:
                record.write("F|sampleFunc|viola$lang$int32\n")
                record.write("Q|tostring|(ptr, viola$lang$int32)\n")
                record.write("K|stale$Class|stale$Parent\n")

            table = symbol.SymbolTable(src_path, workspace)
            generic_requests = {}
            tuple_methods = {}
            class_facts = {}
            with patch.object(symbol.SymbolTable, "read_from", return_value=table), \
                    patch.object(symbol, "_GENERIC_FUNC_INSTANCE_REQUESTS", generic_requests), \
                    patch.object(symbol, "_GENERIC_CLS_INSTANCE_REQUESTS", {}), \
                    patch.object(symbol, "_TUPLE_TO_STRING_METHODS", tuple_methods), \
                    patch.object(symbol, "_CLASS_FACTS_BY_MODULE", class_facts), \
                    patch.object(symbol, "mark_module_unskippable"), \
                    patch.object(symbol.Logger, "warning"):
                self.assertFalse(symbol.replay_module_record(record_path, src_path, "unused"))
            self.assertEqual({}, generic_requests)
            self.assertEqual({}, tuple_methods)
            self.assertEqual({}, class_facts)


if __name__ == "__main__":
    unittest.main()
