#!/usr/bin/env python3
"""Tests for tools/commit_msg_check.sh and its use in tools/check_close.sh. Standard library only.

Run:  python3 -m unittest tests.test_commit_msg_check -v
Every test builds a scratch repository under TMPDIR; nothing here touches a real repository.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "scripts"
CHECK = HERE / "commit_msg_check.sh"
CLOSE = HERE / "check_close.sh"
ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
ENV.pop("KIT_ALLOW_REPEAT_SUBJECT", None)


class Repo:
    def __init__(self, root: Path) -> None:
        self.root = root
        root.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "commit.gpgsign", "false")
        self.n = 0

    def git(self, *args: str, env: dict | None = None, check: bool = True) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(self.root), *args], capture_output=True, text=True, env=env or ENV, check=check)

    def commit(self, message: str, env: dict | None = None, check: bool = True) -> subprocess.CompletedProcess:
        self.n += 1
        (self.root / f"f{self.n}").write_text(str(self.n))
        self.git("add", ".")
        msg = self.root.parent / f"msg-{self.n}.txt"
        msg.write_text(message)
        return self.git("commit", "-q", "-F", str(msg), env=env, check=check)

    def head(self) -> str:
        return self.git("rev-parse", "--short", "HEAD").stdout.strip()

    def hook(self) -> None:
        hooks = self.root / ".hooks"
        hooks.mkdir()
        # The install form the tool's header gives, pointed at the tool under test.
        (hooks / "commit-msg").write_text(f'#!/bin/sh\ncheck="{CHECK}"\n[ -x "$check" ] || exit 0\nexec "$check" "$1"\n')
        (hooks / "commit-msg").chmod(0o755)
        self.git("config", "core.hooksPath", ".hooks")


class Case(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Repo(Path(self.tmp.name) / "r")
        self.repo.commit("first: the starting point\n\nbody\n")
        self.first = self.repo.head()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_check(self, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([str(CHECK), *args], cwd=self.repo.root, capture_output=True, text=True, env=env or ENV)


class HookMode(Case):
    def setUp(self) -> None:
        super().setUp()
        self.repo.hook()

    def test_repeated_first_line_is_refused_and_names_the_earlier_commit(self) -> None:
        before = self.repo.head()
        done = self.repo.commit("first: the starting point\n", check=False)
        self.assertNotEqual(0, done.returncode)
        self.assertEqual(before, self.repo.head(), "nothing was committed")
        self.assertIn(self.first, done.stderr)
        self.assertIn("git commit -F", done.stderr)
        self.assertIn("KIT_ALLOW_REPEAT_SUBJECT=1", done.stderr)

    def test_new_first_line_is_accepted(self) -> None:
        self.assertEqual(0, self.repo.commit("second: something new\n").returncode)

    def test_subject_is_read_as_git_stores_it(self) -> None:
        # git keeps '#' lines under -F and joins the first paragraph into one subject (%s); the hook sees the text after that clean-up.
        self.assertEqual(0, self.repo.commit("# a comment\n\nfirst: the starting point\n").returncode, "a '#' line is the subject under -F")
        done = self.repo.commit("\n\nfirst: the\nstarting point\n\nbody\n", check=False)
        self.assertNotEqual(0, done.returncode)
        self.assertIn(self.first, done.stderr)

    def test_trailing_spaces_do_not_hide_a_repeat(self) -> None:
        done = self.repo.commit("first: the starting point   \n", check=False)
        self.assertNotEqual(0, done.returncode)
        self.assertIn(self.first, done.stderr)

    def test_merge_revert_fixup_squash_lines_pass(self) -> None:
        for line in ("Merge branch 'x'", "Revert \"first\"", "fixup! first", "squash! first"):
            self.assertEqual(0, self.repo.commit(line + "\n").returncode, line)
            self.assertEqual(0, self.repo.commit(line + "\n").returncode, line + " twice")

    def test_override_accepts_a_repeat(self) -> None:
        env = {**ENV, "KIT_ALLOW_REPEAT_SUBJECT": "1"}
        self.assertEqual(0, self.repo.commit("first: the starting point\n", env=env).returncode)

    def test_first_commit_in_an_empty_repository_passes(self) -> None:
        empty = Repo(Path(self.tmp.name) / "e")
        msg = Path(self.tmp.name) / "m.txt"
        msg.write_text("anything\n")
        done = subprocess.run([str(CHECK), str(msg)], cwd=empty.root, capture_output=True, text=True, env=ENV)
        self.assertEqual(0, done.returncode, done.stderr)


class RangeMode(Case):
    def test_range_names_each_repeat_and_exits_1(self) -> None:
        base = self.repo.head()
        self.repo.commit("second: new\n")
        self.repo.commit("first: the starting point\n")
        bad = self.repo.head()
        done = self.run_check("--range", f"{base}..HEAD")
        self.assertEqual(1, done.returncode)
        self.assertIn(bad, done.stdout)
        self.assertIn(self.first, done.stdout)
        self.assertNotIn("second: new", done.stdout)

    def test_clean_range_exits_0(self) -> None:
        base = self.repo.head()
        self.repo.commit("second: new\n")
        self.assertEqual(0, self.run_check("--range", f"{base}..HEAD").returncode)

    def test_usage_without_arguments_exits_2(self) -> None:
        self.assertEqual(2, self.run_check().returncode)


class CloseCheck(Case):
    def close(self, base: str) -> subprocess.CompletedProcess:
        log = Path(self.tmp.name) / "run.log"
        log.write_text("Ran 1 test\n\nOK\n")
        return subprocess.run([str(CLOSE), "--base", base, str(self.repo.root), "main", "HEAD", str(log)],
                              capture_output=True, text=True, env=ENV)

    def test_close_fails_on_a_repeated_subject_in_the_slice(self) -> None:
        base = self.repo.head()
        self.repo.commit("first: the starting point\n")
        done = self.close(base)
        self.assertEqual(1, done.returncode)
        self.assertIn("FAIL commit message", done.stdout)

    def test_close_passes_a_clean_slice(self) -> None:
        base = self.repo.head()
        self.repo.commit("second: new\n")
        done = self.close(base)
        self.assertEqual(0, done.returncode, done.stdout)


if __name__ == "__main__":
    unittest.main()
