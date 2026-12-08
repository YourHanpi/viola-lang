# -*- coding: utf-8 -*-
"""The negative-test runner reports a per-case timeout and continues its batch."""
import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

WHOLE_TEST_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "whole_test"))
sys.path.insert(0, WHOLE_TEST_DIR)

import run_negative_test  # noqa: E402


class TestNegativeTestTimeout(unittest.TestCase):
    def test_one_timeout_is_reported_as_a_failed_case(self):
        with tempfile.TemporaryDirectory() as workspace:
            source = os.path.join(workspace, "neg_timeout.vla")
            with open(source, "w", encoding="utf-8") as file:
                file.write("// expected compile failure\n")
            output = io.StringIO()
            with patch.object(run_negative_test, "NEGATIVE_DIR", workspace), \
                    patch.object(run_negative_test, "OUTPUT_ROOT", os.path.join(workspace, "out")), \
                    patch.object(run_negative_test, "VIOLA_LIBS", os.path.join(workspace, "libs")), \
                    patch.object(run_negative_test, "source_tree_fingerprint", return_value="digest"), \
                    patch.object(run_negative_test.subprocess, "run",
                                 side_effect=subprocess.TimeoutExpired("compiler", 900)), \
                    contextlib.redirect_stdout(output):
                self.assertFalse(run_negative_test.run_one("neg_timeout.vla"))
            self.assertIn("FAIL(timeout) neg_timeout (>900s)", output.getvalue())


if __name__ == "__main__":
    unittest.main()
