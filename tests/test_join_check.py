#!/usr/bin/env python3
"""Tests for scripts/join_check.sh. Standard library only.

Run:  python3 -m unittest tests/test_join_check.py -v
Why: about a dozen join briefs each carried a table of merge order and conflicted files that the coordinator
made by hand with `git merge-tree`, and each lane then checked by hand that its tip held nothing else. One
script does both. These tests pin the order, the conflict list, reachability, the outside-the-conflicts diff,
the exit codes, and that the repository is left exactly as it was.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


def find(name: str) -> Path:
    for folder in (HERE, HERE.parent / "scripts", HERE.parent / "tools"):
        if (folder / name).exists():
            return folder / name
    raise FileNotFoundError(name)


# Resolved lazily so the test fails with a clear message, not an import error, before the script exists.
def script() -> Path:
    return find("join_check.sh")


GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}


class JoinCheck(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        for name in ("a.txt", "b.txt", "c.txt"):
            (self.repo / name).write_text("".join(f"{name} line {i}\n" for i in range(1, 7)))
        self.commit_all("base")
        self.base = self.rev("HEAD")
        # h1 touches c.txt only. h2 and h3 both rewrite line 1 of a.txt, so they conflict.
        self.branch_from_base("h1", "c.txt", "c.txt line 1 changed by one\n", 0)
        self.branch_from_base("h2", "a.txt", "a.txt line 1 by two\n", 0)
        self.branch_from_base("h3", "a.txt", "a.txt line 1 by three\n", 0)
        # The joined tip: merge h1, h2, h3 and resolve a.txt by keeping both lines.
        self.git("switch", "-q", "-c", "tip", self.base)
        self.git("merge", "-q", "--no-ff", "-m", "join h1", "h1")
        self.git("merge", "-q", "--no-ff", "-m", "join h2", "h2")
        self.git("merge", "--no-ff", "-m", "join h3", "h3", check=False)
        (self.repo / "a.txt").write_text("a.txt line 1 by two\na.txt line 1 by three\n"
                                         + "".join(f"a.txt line {i}\n" for i in range(2, 7)))
        self.git("add", "a.txt")
        self.git("commit", "-q", "--no-edit")
        self.tip = self.rev("HEAD")
        # A tip with one extra change in a file no merge conflicts on.
        (self.repo / "extra.txt").write_text("not from any head\n")
        self.git("add", "extra.txt")
        self.git("commit", "-q", "-m", "extra")
        self.tip_extra = self.rev("HEAD")
        self.git("switch", "-q", "-c", "stray", self.base)
        (self.repo / "z.txt").write_text("a head the tip never merged\n")
        self.git("add", "z.txt")
        self.git("commit", "-q", "-m", "stray")
        self.stray = self.rev("HEAD")
        self.git("switch", "-q", "tip")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def git(self, *args: str, check: bool = True) -> str:
        env = {**os.environ, **GIT_ENV}
        r = subprocess.run(["git", "-C", str(self.repo), *args], capture_output=True, text=True, env=env)
        if check and r.returncode:
            raise AssertionError(f"git {args}: {r.stderr}")
        return r.stdout

    def rev(self, name: str) -> str:
        return self.git("rev-parse", name).strip()

    def commit_all(self, msg: str) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", msg)

    def branch_from_base(self, name: str, path: str, first_line: str, _n: int) -> None:
        self.git("switch", "-q", "-c", name, self.base)
        lines = (self.repo / path).read_text().splitlines(keepends=True)
        (self.repo / path).write_text(first_line + "".join(lines[1:]))
        self.commit_all(name)

    def run_check(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["bash", str(script()), *args], capture_output=True, text=True,
                              env={**os.environ, **GIT_ENV})

    def snapshot(self) -> tuple[str, str, str, int]:
        objects = sum(len(fs) for _, _, fs in os.walk(self.repo / ".git" / "objects"))
        return (self.git("for-each-ref"), self.git("status", "--porcelain=v2", "--branch"),
                self.git("stash", "list"), objects)

    def test_order_conflicts_and_clean_tip(self) -> None:
        # Heads are given h2 h3 h1. Against the base all three merge clean, so h2 goes first (a tie keeps
        # the order given). Then h1 still merges clean but h3 now meets h2 on a.txt, so h1 goes before h3.
        r = self.run_check(str(self.repo), self.base, self.tip, "h2", "h3", "h1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        rows = [ln for ln in r.stdout.splitlines() if ln.startswith("| ") and ln.split("|")[1].strip().isdigit()]
        self.assertEqual([c.strip() for c in rows[0].split("|")[1:4]], ["1", "h2", "none"])
        self.assertEqual([c.strip() for c in rows[1].split("|")[1:4]], ["2", "h1", "none"])
        self.assertEqual([c.strip() for c in rows[2].split("|")[1:4]], ["3", "h3", "a.txt"])
        self.assertIn("OK h1 is reachable from the tip", r.stdout)
        self.assertIn("RESULT OK", r.stdout)

    def test_unreachable_head_exits_1(self) -> None:
        r = self.run_check(str(self.repo), self.base, self.tip, "h1", "h2", "h3", "stray")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("NOT REACHABLE stray", r.stdout)

    def test_extra_change_outside_conflicts_exits_1_and_names_file(self) -> None:
        r = self.run_check(str(self.repo), self.base, self.tip_extra, "h1", "h2", "h3")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("DIFFERS extra.txt", r.stdout)
        self.assertNotIn("DIFFERS a.txt", r.stdout)

    def test_out_file_is_written(self) -> None:
        out = self.root / "o" / "join.md"
        r = self.run_check("-o", str(out), str(self.repo), self.base, self.tip, "h1", "h2", "h3")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(out.read_text(), r.stdout)

    def test_work_folder_goes_beside_out_else_tmpdir(self) -> None:
        stubs = self.root / "stubs"
        stubs.mkdir()
        seen = self.root / "mktemp.log"
        (stubs / "mktemp").write_text(f'#!/bin/bash\necho "$@" >> {seen}\nexec /usr/bin/mktemp "$@"\n')
        (stubs / "mktemp").chmod(0o755)
        env = {**os.environ, **GIT_ENV, "PATH": f"{stubs}:{os.environ['PATH']}", "TMPDIR": str(self.root / "tmpdir")}
        (self.root / "tmpdir").mkdir()
        lane = self.root / "lane"
        args = [str(self.repo), self.base, self.tip, "h1"]
        subprocess.run(["bash", str(script()), "-o", str(lane / "out.md"), *args], capture_output=True, text=True, env=env)
        self.assertIn(f"{lane}/join_check.", seen.read_text())
        subprocess.run(["bash", str(script()), *args], capture_output=True, text=True, env=env)
        self.assertIn(f"{self.root / 'tmpdir'}/join_check.", seen.read_text())
        for folder in (lane, self.root / "tmpdir"):
            self.assertEqual([p.name for p in folder.glob("join_check.*")], [])

    def test_bad_arguments_exit_2(self) -> None:
        self.assertEqual(self.run_check().returncode, 2)
        self.assertEqual(self.run_check(str(self.repo), self.base, self.tip).returncode, 2)
        self.assertEqual(self.run_check(str(self.repo), "nosuchbase", self.tip, "h1").returncode, 2)
        self.assertEqual(self.run_check(str(self.repo), self.base, self.tip, "nosuchhead").returncode, 2)
        self.assertEqual(self.run_check(str(self.root / "missing"), self.base, self.tip, "h1").returncode, 2)

    def test_repository_is_unchanged(self) -> None:
        before = self.snapshot()
        self.run_check(str(self.repo), self.base, self.tip, "h3", "h2", "h1")
        self.run_check(str(self.repo), self.base, self.tip_extra, "h1", "h2", "h3", "stray")
        self.assertEqual(self.snapshot(), before)


if __name__ == "__main__":
    unittest.main()
