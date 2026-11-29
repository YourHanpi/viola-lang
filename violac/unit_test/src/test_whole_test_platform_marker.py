# -*- coding: utf-8 -*-
"""Tests for host-specific generated whole-test projects."""
import json
import os
import sys
import tempfile
import unittest

WHOLE_TEST_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "whole_test"))
sys.path.insert(0, WHOLE_TEST_DIR)

from platform_marker import (MARKER_NAME, current_platform, validate_platform_marker,
                             write_platform_marker)  # noqa: E402


class TestPlatformMarker(unittest.TestCase):
    def test_missing_marker_requires_regeneration(self):
        with tempfile.TemporaryDirectory() as tmp:
            ok, message = validate_platform_marker(tmp)
            self.assertFalse(ok)
            self.assertIn("generate_test.py", message)

    def test_generated_marker_matches_current_host(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_platform_marker(tmp)
            self.assertEqual(os.path.basename(path), MARKER_NAME)
            self.assertTrue(validate_platform_marker(tmp)[0])

    def test_cross_platform_marker_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(tmp, exist_ok=True)
            marker = os.path.join(tmp, MARKER_NAME)
            other_platform = dict(current_platform())
            other_platform["sys_platform"] = "deliberately-different"
            with open(marker, "w", encoding="utf-8") as f:
                json.dump(other_platform, f)
            ok, message = validate_platform_marker(tmp)
            self.assertFalse(ok)
            self.assertIn("current host", message)

    def test_cross_user_posix_marker_is_rejected(self):
        if os.name != "posix":
            self.skipTest("POSIX UID/GID are part of the marker only on POSIX")
        with tempfile.TemporaryDirectory() as tmp:
            marker = os.path.join(tmp, MARKER_NAME)
            other_identity = dict(current_platform())
            other_identity["uid"] = str(int(other_identity["uid"]) + 1)
            with open(marker, "w", encoding="utf-8") as f:
                json.dump(other_identity, f)
            ok, message = validate_platform_marker(tmp)
            self.assertFalse(ok)
            self.assertIn("current host", message)


if __name__ == "__main__":
    unittest.main()
