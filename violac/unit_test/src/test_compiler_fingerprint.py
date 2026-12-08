# -*- coding: utf-8 -*-
"""Regression tests for content-based compiler cache invalidation."""
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(
    os.path.dirname(__file__), "..", "..", "..", "violac", "src")))

from utils.compiler_fingerprint import (  # noqa: E402
    cache_matches_dependency_sources, dependency_fingerprint_line,
    record_matches_dependency_sources, reset_dependency_stamp_cache,
    write_cache_dependency_fingerprint)
from utils.file_marks import (  # noqa: E402
    CACHE_DIR, CACHE_VERSION, CACHE_VERSION_FILENAME, MODULE_RECORD_POSTFIX,
    SYMBOL_TABLE_POSTFIX, get_cache_path)
from backend.compiler_vm import CompilerVM  # noqa: E402


class TestDependencySourceFingerprint(unittest.TestCase):
    def test_same_size_same_mtime_rewrite_invalidates_module_cache(self):
        with tempfile.TemporaryDirectory() as workspace, \
                patch.dict(os.environ, {"VIOLA_HOME": workspace}, clear=False):
            source_path = os.path.join(workspace, "main.vla")
            with open(source_path, "wb") as source:
                source.write(b"aaaa")

            cache_path = get_cache_path(workspace, source_path)
            os.makedirs(os.path.dirname(cache_path), exist_ok=True)
            with open(os.path.join(workspace, CACHE_DIR, CACHE_VERSION_FILENAME),
                      "w", encoding="utf-8") as version:
                version.write(CACHE_VERSION)

            record_path = cache_path + MODULE_RECORD_POSTFIX
            dep_line = dependency_fingerprint_line(cache_path)
            self.assertIsNotNone(dep_line)
            with open(record_path, "w", encoding="utf-8") as record:
                record.write(dep_line + "\n")
            token_cache_path = cache_path + ".vlatoken"
            with open(token_cache_path, "wb") as token_cache:
                token_cache.write(b"cache")
            self.assertTrue(write_cache_dependency_fingerprint(token_cache_path))
            self.assertTrue(cache_matches_dependency_sources(token_cache_path))

            original = os.stat(source_path)
            with open(source_path, "wb") as source:
                source.write(b"bbbb")
            os.utime(source_path, ns=(original.st_atime_ns, original.st_mtime_ns))
            rewritten = os.stat(source_path)
            self.assertEqual(rewritten.st_size, original.st_size)
            self.assertEqual(rewritten.st_mtime_ns, original.st_mtime_ns)

            reset_dependency_stamp_cache()
            self.assertFalse(record_matches_dependency_sources(record_path, cache_path))
            self.assertFalse(cache_matches_dependency_sources(token_cache_path))

    def test_legacy_or_missing_dependency_digest_is_not_reusable(self):
        with tempfile.TemporaryDirectory() as workspace, \
                patch.dict(os.environ, {"VIOLA_HOME": workspace}, clear=False):
            source_path = os.path.join(workspace, "main.vla")
            with open(source_path, "w", encoding="utf-8") as source:
                source.write("sq main() -> () {}\n")
            cache_path = get_cache_path(workspace, source_path)
            os.makedirs(os.path.dirname(cache_path), exist_ok=True)
            with open(os.path.join(workspace, CACHE_DIR, CACHE_VERSION_FILENAME),
                      "w", encoding="utf-8") as version:
                version.write(CACHE_VERSION)
            record_path = cache_path + MODULE_RECORD_POSTFIX
            with open(record_path, "w", encoding="utf-8") as record:
                record.write("old-format-record\n")
            reset_dependency_stamp_cache()
            self.assertFalse(record_matches_dependency_sources(record_path, cache_path))

    def test_compiler_freshness_rejects_same_mtime_source_rewrite(self):
        with tempfile.TemporaryDirectory() as workspace, \
                patch.dict(os.environ, {"VIOLA_HOME": workspace}, clear=False):
            source_path = os.path.join(workspace, "main.vla")
            with open(source_path, "wb") as source:
                source.write(b"aaaa")
            cache_path = get_cache_path(workspace, source_path)
            cache_file = cache_path + SYMBOL_TABLE_POSTFIX
            os.makedirs(os.path.dirname(cache_file), exist_ok=True)
            with open(os.path.join(workspace, CACHE_DIR, CACHE_VERSION_FILENAME),
                      "w", encoding="utf-8") as version:
                version.write(CACHE_VERSION)
            with open(cache_file, "w", encoding="utf-8") as cache:
                cache.write("synthetic parse cache\n")
            self.assertTrue(write_cache_dependency_fingerprint(cache_file))

            original = os.stat(source_path)
            os.utime(cache_file, ns=(original.st_atime_ns, original.st_mtime_ns + 10_000_000_000))
            reset_dependency_stamp_cache()
            self.assertTrue(CompilerVM._cache_is_fresh(cache_file, source_path))

            with open(source_path, "wb") as source:
                source.write(b"bbbb")
            os.utime(source_path, ns=(original.st_atime_ns, original.st_mtime_ns))
            reset_dependency_stamp_cache()
            self.assertFalse(CompilerVM._cache_is_fresh(cache_file, source_path))


if __name__ == "__main__":
    unittest.main()
