# -*- coding: utf-8 -*-
"""Regression tests for disposable full-suite build artifacts (T71)."""
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

WHOLE_TEST_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "whole_test"))
sys.path.insert(0, WHOLE_TEST_DIR)

import run_full_test  # noqa: E402


class TestFullTestArtifactCleanup(unittest.TestCase):
    def test_zig_cache_and_project_output_are_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            output_root = os.path.join(tmp, "test_compiled")
            cache_root = os.path.join(tmp, "opencode")
            os.makedirs(cache_root)
            seen_cache_dirs: list[str] = []

            def fake_test_one(project: str, output_dir: str, env: dict) -> bool:
                cache_dir = env["ZIG_GLOBAL_CACHE_DIR"]
                seen_cache_dirs.append(cache_dir)
                os.makedirs(cache_dir, exist_ok=True)
                with open(os.path.join(cache_dir, "link-cache"), "w", encoding="utf-8") as f:
                    f.write("temporary")
                os.makedirs(output_dir, exist_ok=True)
                with open(os.path.join(output_dir, "generated.c"), "w", encoding="utf-8") as f:
                    f.write("temporary")
                return True

            with patch.object(run_full_test, "OUTPUT_ROOT", output_root), \
                    patch.object(run_full_test, "CC_CMD", ["zig", "cc"]), \
                    patch.object(run_full_test, "_test_one", fake_test_one), \
                    patch.dict(os.environ, {
                        "VIOLA_TEST_TMPDIR": cache_root,
                        "VIOLA_KEEP_TEST_OUTPUT": "",
                    }, clear=False):
                self.assertTrue(run_full_test.test_one("fake_project"))

            self.assertEqual(len(seen_cache_dirs), 1)
            self.assertFalse(os.path.exists(seen_cache_dirs[0]))
            self.assertFalse(os.path.exists(os.path.join(output_root, "fake_project")))


if __name__ == "__main__":
    unittest.main()
