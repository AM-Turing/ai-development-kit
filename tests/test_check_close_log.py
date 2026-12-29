#!/usr/bin/env python3
"""Tests for how tools/check_close.sh reads a test log. Standard library only.

Run:  python3 -m unittest tools/test_check_close_log.py -v
Why: the failure pattern once read "passed=19 failed=0" as "19 failed", so every per-module summary
log was reported as failing, and real failures written as "failed=2" were not counted at all.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLOSE = next(f / "check_close.sh" for f in (HERE, HERE.parent / "scripts", HERE.parent / "tools")
             if (f / "check_close.sh").exists())
ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}


class LogReading(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "r"
        self.root.mkdir()
        for args in (("init", "-q", "-b", "main"), ("config", "commit.gpgsign", "false")):
            subprocess.run(["git", "-C", str(self.root), *args], check=True, env=ENV)
        (self.root / "f").write_text("1")
        subprocess.run(["git", "-C", str(self.root), "add", "."], check=True, env=ENV)
        subprocess.run(["git", "-C", str(self.root), "commit", "-q", "-m", "first"], check=True, env=ENV)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def close(self, text: str) -> subprocess.CompletedProcess:
        log = Path(self.tmp.name) / "run.log"
        log.write_text(text)
        return subprocess.run([str(CLOSE), str(self.root), "main", "HEAD", str(log)], capture_output=True, text=True, env=ENV)

    def assertFails(self, text: str) -> None:
        done = self.close(text)
        self.assertEqual(1, done.returncode, done.stdout)
        self.assertIn("FAIL log reports failures", done.stdout)

    def test_per_module_summary_with_no_failures_passes(self) -> None:
        done = self.close("test_a passed=19 failed=0 skipped=0 exit=0\ntest_b passed=3 failed=0 skipped=0 exit=0\n22 passed, 0 failed, exit=0\n")
        self.assertEqual(0, done.returncode, done.stdout)

    def test_count_before_failed_is_a_failure(self) -> None:
        self.assertFails("2 failed, 10 passed\n")

    def test_failed_equals_count_is_a_failure(self) -> None:
        self.assertFails("test_a failed=2 skipped=0 exit=1\n20 passed\n")

    def test_errors_equals_count_is_a_failure(self) -> None:
        self.assertFails("test_a errors=1 exit=1\n20 passed\n")

    def test_unittest_failed_line_is_a_failure(self) -> None:
        self.assertFails("Ran 5 tests in 0.1s\n\nFAILED (failures=1)\n4 passed\n")

    def test_count_before_error_is_a_failure(self) -> None:
        self.assertFails("1 error\n9 passed\n")


if __name__ == "__main__":
    unittest.main()
