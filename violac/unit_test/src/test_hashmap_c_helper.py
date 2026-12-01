# -*- coding: utf-8 -*-
"""Deterministic and concurrency tests for the hashmap SipHash C helper."""
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
C_TEST = os.path.join(REPO_ROOT, "violac", "unit_test", "native", "hashmap_c_test.c")
RUNTIME_INCLUDE = os.path.join(REPO_ROOT, "viola_libs", "viola")


class HashmapCHelperTest(unittest.TestCase):
    def test_siphash_key_generation_and_thread_safe_runtime_helper(self) -> None:
        cc_text = os.environ.get("VIOLA_CC") or os.environ.get("CC") or "gcc"
        cc_command = shlex.split(cc_text)
        if not cc_command or shutil.which(cc_command[0]) is None:
            self.skipTest(f"C compiler not found: {cc_text!r}")

        with tempfile.TemporaryDirectory(prefix="viola_hashmap_c_test_") as tmp:
            executable = os.path.join(
                tmp, "hashmap_c_test.exe" if os.name == "nt" else "hashmap_c_test")
            command = [
                *cc_command,
                *(["-D_GNU_SOURCE"] if sys.platform.startswith("linux") else []),
                "-std=gnu99",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-O2",
                f"-I{RUNTIME_INCLUDE}",
                f"-include{os.path.join(RUNTIME_INCLUDE, 'runtime.h')}",
                C_TEST,
                "-o",
                executable,
            ]
            command.extend(["-lbcrypt"] if os.name == "nt" else ["-pthread"])
            build = subprocess.run(
                command, capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=120)
            self.assertEqual(
                build.returncode, 0,
                f"C helper test compilation failed:\n{build.stderr}\ncommand={command!r}")

            result = subprocess.run(
                [executable], capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=30)
            self.assertEqual(
                result.returncode, 0,
                f"C helper test failed:\n{result.stdout}\n{result.stderr}")
            self.assertIn("hashmap C helper tests: PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
