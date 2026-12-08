# -*- coding: utf-8 -*-
"""Cross-process workspace cache serialization regression tests."""
import os
import json
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

SRC_DIR = os.path.abspath(os.path.join(
    os.path.dirname(__file__), "..", "..", "..", "violac", "src"))
sys.path.insert(0, SRC_DIR)

from utils import workspace_lock  # noqa: E402
from utils.workspace_lock import workspace_compile_lock  # noqa: E402


class TestWorkspaceCompileLock(unittest.TestCase):
    def _write_lock(self, path, started, modified):
        with open(path, "w", encoding="utf-8") as lock_file:
            json.dump({
                "pid": 12345,
                "namespace": workspace_lock._NAMESPACE,
                "started": started,
                "token": "test",
            }, lock_file)
        os.utime(path, (modified, modified))

    def test_live_owner_with_fresh_heartbeat_is_not_stale_after_six_hours(self):
        with tempfile.TemporaryDirectory() as workspace:
            now = time.time()
            lock_path = os.path.join(workspace, workspace_lock.LOCK_FILENAME)
            self._write_lock(lock_path, now - 7 * 3600, now - 1)
            with patch("utils.workspace_lock._process_is_alive", return_value=True):
                self.assertFalse(workspace_lock._is_stale(lock_path))

    def test_reused_live_pid_does_not_keep_abandoned_lock_forever(self):
        with tempfile.TemporaryDirectory() as workspace:
            now = time.time()
            lock_path = os.path.join(workspace, workspace_lock.LOCK_FILENAME)
            self._write_lock(lock_path, now - 7 * 3600, now - 2 * 3600)
            with patch("utils.workspace_lock._process_is_alive", return_value=True):
                self.assertTrue(workspace_lock._is_stale(lock_path))

    def test_another_process_waits_for_workspace_owner(self):
        with tempfile.TemporaryDirectory() as workspace:
            child_code = (
                "import sys, time\n"
                f"sys.path.insert(0, {SRC_DIR!r})\n"
                "from utils.workspace_lock import workspace_compile_lock\n"
                "with workspace_compile_lock(sys.argv[1]):\n"
                "    print('lock-acquired', flush=True)\n"
                "    time.sleep(0.45)\n"
            )
            child = subprocess.Popen(
                [sys.executable, "-c", child_code, workspace],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                self.assertEqual(child.stdout.readline().strip(), "lock-acquired")
                started = time.monotonic()
                with workspace_compile_lock(workspace):
                    elapsed = time.monotonic() - started
                self.assertGreaterEqual(elapsed, 0.2)
                _, stderr = child.communicate(timeout=10)
                self.assertEqual(child.returncode, 0, stderr)
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
