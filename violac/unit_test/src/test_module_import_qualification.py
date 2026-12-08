# -*- coding: utf-8 -*-
"""Imported module type names are qualified inside composite type signatures."""
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(
    os.path.dirname(__file__), "..", "..", "..", "violac", "src")))

from frontend.global_parser import GlobalParser  # noqa: E402


class TestModuleImportTypeQualification(unittest.TestCase):
    def test_qualifies_nested_composite_type_names(self):
        self.assertEqual(
            "(left.Node[], (left.Node, int32) -> (left.Node[][]), left.Box::<left.Node>)",
            GlobalParser._qualify_type_name(
                "(Node[], (Node, int32) -> (Node[][]), Box::<Node>)",
                "left",
                {"Node", "Box"},
            ),
        )

    def test_preserves_other_qualifiers_and_generic_parameters(self):
        self.assertEqual(
            "(other.Node[], T[], left.Node)",
            GlobalParser._qualify_type_name(
                "(other.Node[], T[], Node)",
                "left",
                {"Node", "T", "other"},
                {"T"},
            ),
        )
        self.assertEqual(
            [],
            GlobalParser._module_type_references("other.Node[]", {"other", "Node"}),
        )

    def test_keeps_types_bare_in_namespaces_without_import(self):
        self.assertEqual(
            "(Node[], (Node) -> ())",
            GlobalParser._qualify_type_name(
                "(Node[], (Node) -> ())",
                "viola.lang.global_resource_manager",
                {"Node"},
            ),
        )

    def test_function_entry_uses_generic_parameters_when_qualifying(self):
        entry = [
            "first",
            "",
            "Node[]%values",
            "(Node, int32)%result",
            "",
        ]
        self.assertEqual(
            [
                "left.first",
                "",
                "left.Node[]%values",
                "(left.Node, int32)%result",
                "",
            ],
            GlobalParser._qualify_symbol_entry("FUNCTION", entry, "left", {"Node"}),
        )

        generic_entry = [
            "identity",
            "Node",
            "Node[]%values",
            "Node%result",
            "",
        ]
        self.assertEqual(
            [
                "left.identity",
                "Node",
                "Node[]%values",
                "Node%result",
                "",
            ],
            GlobalParser._qualify_symbol_entry(
                "FUNCTION", generic_entry, "left", {"Node"}),
        )

    def test_overloaded_function_entries_qualify_nested_composite_types(self):
        entries = [
            ["identify", "", "Node[]%values", "string%result", ""],
            ["identify", "", "(Node,int32)%value", "string%result", ""],
            ["identify", "", "Box::<Node>%value", "string%result", ""],
            ["identify", "", "(Node)->(Node)%mapper", "string%result", ""],
            ["genericPick", "T", "Node[]%values%T%marker", "Node%result", ""],
        ]
        qualified = [
            GlobalParser._qualify_symbol_entry("FUNCTION", entry, "left", {"Node", "Box"})
            for entry in entries
        ]
        self.assertEqual(
            [
                ["left.identify", "", "left.Node[]%values", "string%result", ""],
                ["left.identify", "", "(left.Node,int32)%value", "string%result", ""],
                ["left.identify", "", "left.Box::<left.Node>%value", "string%result", ""],
                ["left.identify", "", "(left.Node)->(left.Node)%mapper", "string%result", ""],
                ["left.genericPick", "T", "left.Node[]%values%T%marker", "left.Node%result", ""],
            ],
            qualified,
        )

    def test_class_entry_qualifies_parent_and_fields_but_not_class_parameters(self):
        entry = [
            "Container%Base::<T>",
            "T",
            "1:1:1:1 Node[]%nodes public",
            "1:2:1:2 T[]%values public",
            "END CLASS",
        ]
        self.assertEqual(
            [
                "left.Container%left.Base::<T>",
                "T",
                "1:1:1:1 left.Node[]%nodes public",
                "1:2:1:2 T[]%values public",
                "END CLASS",
            ],
            GlobalParser._qualify_symbol_entry(
                "CLASS", entry, "left", {"Base", "Container", "Node", "T"}),
        )

    def test_method_entry_respects_method_generic_parameters(self):
        entry = [
            "Container select",
            "Node",
            "Node[]%values",
            "Node%result",
            "",
        ]
        self.assertEqual(
            [
                "left.Container select",
                "Node",
                "Node[]%values",
                "Node%result",
                "",
            ],
            GlobalParser._qualify_symbol_entry(
                "METHOD",
                entry,
                "left",
                {"Container", "Node"},
            ),
        )


if __name__ == "__main__":
    unittest.main()
