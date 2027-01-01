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


class AffectedModules(unittest.TestCase):
    """--affected: a chain's first slice left a module out, and the second slice's own list could not show it."""

    setUp, tearDown = LogReading.setUp, LogReading.tearDown

    def git(self, *args: str) -> str:
        return subprocess.run(["git", "-C", str(self.root), *args], check=True, env=ENV,
                              capture_output=True, text=True).stdout.strip()

    def chain(self) -> tuple[str, str]:
        (self.root / "src/pkg").mkdir(parents=True)
        (self.root / "tests").mkdir()
        for leaf in ("one", "two"):
            (self.root / f"src/pkg/{leaf}.py").write_text("x = 1\n")
            (self.root / f"tests/test_{leaf}.py").write_text(f"from pkg import {leaf}\n")
        commits = []
        for subject, leaf in (("base", ""), ("slice one", "one"), ("slice two", "two")):
            if leaf:
                (self.root / f"src/pkg/{leaf}.py").write_text("x = 2\n")
            self.git("add", ".")
            self.git("commit", "-q", "-m", subject)
            commits.append(self.git("rev-parse", "HEAD"))
        return commits[0], commits[1]

    def check(self, base: str, *logs: str) -> subprocess.CompletedProcess:
        paths = []
        for n, text in enumerate(logs):
            paths.append(Path(self.tmp.name) / f"run{n}.log")
            paths[-1].write_text(text)
        extra = [part for path in paths[1:] for part in ("--ran", str(path))]
        return subprocess.run([str(CLOSE), "--affected", base, *extra, str(self.root), "main", "HEAD", str(paths[0])],
                              capture_output=True, text=True, env=ENV)

    def test_a_module_of_the_first_slice_that_never_ran_fails(self) -> None:
        first, second = self.chain()
        log = "tests.test_two exit=0 1s OK\n1 modules, 1 passed, 0 failed, 0 skipped exit=0\n"
        self.assertEqual(0, self.check(second, log).returncode)
        done = self.check(first, log)
        self.assertEqual(1, done.returncode, done.stdout)
        self.assertIn("FAIL 1 of 2 affected modules have no result in the logs: test_one", done.stdout)

    def test_the_first_slices_own_log_counts(self) -> None:
        first, _ = self.chain()
        done = self.check(first, "tests.test_two exit=0 1s OK\n", "tests.test_one exit=0 1s OK\n")
        self.assertEqual(0, done.returncode, done.stdout + done.stderr)

    def test_an_unknown_base_fails(self) -> None:
        self.chain()
        done = self.check("nosuch", "tests.test_two exit=0 1s OK\n")
        self.assertEqual(1, done.returncode)
        self.assertIn("FAIL affected_tests.sh could not list", done.stdout)


if __name__ == "__main__":
    unittest.main()
