#!/usr/bin/env python3
"""Tests for scripts/lane_close.sh. Standard library only.

Run:  python3 -m unittest tests/test_lane_close.py -v
Why: on a previous project two lanes ran lane_close.sh from the planning folder with no TIP,
and the close line carried the planning repo's commit, not the slice tip. A corrected close then counted tokens
from the wrong close line, one minute's worth. The tip now comes from the lane's own worktree (lanes.conf), and
the token window starts at the lane's last START.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent / "scripts"
SCRIPT = HERE / "lane_close.sh"


def git_repo(path: Path) -> str:
    path.mkdir(parents=True)
    run = lambda *a: subprocess.run(["git", "-C", str(path), *a], check=True, capture_output=True, text=True)
    run("init", "-q")
    run("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty", "-m", path.name)  # distinct hashes
    return run("rev-parse", "--short", "HEAD").stdout.strip()


class Close(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.lane_tip = git_repo(self.root / "worktree")
        self.other_tip = git_repo(self.root / "elsewhere")
        conf = self.root / "lanes.conf"
        conf.write_text(f"# comment\nq  pane:Q  claude  m  high  lanes/q/BRIEF.md  {self.root / 'worktree'}\n")
        self.env = {**os.environ, "LANE_ROOT": str(self.root / "lanes"), "LANES_CONF": str(conf), "KIT_TZ": "America/New_York"}

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def close(self, *args: str, cwd: Path) -> str:
        out = subprocess.run(["bash", str(SCRIPT), *args], cwd=cwd, env=self.env, capture_output=True, text=True, timeout=120)
        self.assertEqual(0, out.returncode, out.stderr)
        return out.stdout.strip().splitlines()[-1]

    def test_tip_comes_from_the_lane_worktree_wherever_it_is_run(self) -> None:
        self.close("q", "S", "START", cwd=self.root / "elsewhere")
        line = self.close("q", "S", "DONE", cwd=self.root / "elsewhere")
        self.assertIn(f"tip={self.lane_tip}", line)
        self.assertNotIn(f"tip={self.other_tip}", line)

    def test_a_given_tip_wins(self) -> None:
        self.close("q", "S", "START", cwd=self.root / "elsewhere")
        self.assertIn("tip=abc1234", self.close("q", "S", "DONE", "abc1234", cwd=self.root / "elsewhere"))

    def test_an_unknown_lane_falls_back_to_the_current_folder(self) -> None:
        self.close("z", "S", "START", cwd=self.root / "elsewhere")
        self.assertIn(f"tip={self.other_tip}", self.close("z", "S", "DONE", cwd=self.root / "elsewhere"))

    def linked_worktree(self) -> tuple[Path, str]:
        """A linked worktree of the 'elsewhere' repository with its own commit; returns (path, short tip)."""
        wt = self.root / "linked"
        git = lambda *a, cwd=self.root / "elsewhere": subprocess.run(["git", "-C", str(cwd), *a], check=True, capture_output=True, text=True)
        git("worktree", "add", "-q", "-b", "slice", str(wt))
        git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty", "-m", "slice work", cwd=wt)
        return wt, git("rev-parse", "--short", "HEAD", cwd=wt).stdout.strip()

    def run_close(self, *args: str, cwd: Path) -> subprocess.CompletedProcess:
        return subprocess.run(["bash", str(SCRIPT), *args], cwd=cwd, env=self.env, capture_output=True, text=True, timeout=120)

    def test_a_linked_worktree_that_is_not_the_lanes_gives_its_own_tip_and_says_so(self) -> None:
        wt, tip = self.linked_worktree()
        self.close("q", "S", "START", cwd=wt)
        out = self.run_close("q", "S", "DONE", cwd=wt)
        self.assertEqual(0, out.returncode, out.stderr)
        self.assertIn(f"tip={tip}", out.stdout.strip().splitlines()[-1])
        self.assertNotIn(f"tip={self.lane_tip}", out.stdout)
        said = [ln for ln in (out.stdout + out.stderr).splitlines() if str(wt) in ln and "CLOSE" not in ln]
        self.assertEqual(1, len(said), out.stdout + out.stderr)

    def test_a_linked_worktree_with_a_given_tip_uses_the_tip_and_says_nothing(self) -> None:
        wt, _ = self.linked_worktree()
        out = self.run_close("q", "S", "DONE", "abc1234", cwd=wt)
        self.assertIn("tip=abc1234", out.stdout)
        self.assertNotIn(str(wt), out.stdout + out.stderr)

    def test_the_lanes_own_worktree_prints_only_the_close_line(self) -> None:
        out = self.run_close("q", "S", "DONE", cwd=self.root / "worktree")
        self.assertEqual(1, len((out.stdout + out.stderr).strip().splitlines()), out.stdout + out.stderr)
        self.assertIn(f"tip={self.lane_tip}", out.stdout)

    def test_a_second_close_counts_from_the_start_line(self) -> None:
        status = self.root / "lanes" / "q" / "status.log"
        status.parent.mkdir(parents=True)
        status.write_text("2026-12-23T21:44 START lane=q slice=S\n2026-12-23T22:13 CLOSE lane=q slice=S state=DONE tip=x\n")
        out = subprocess.run(["bash", str(SCRIPT), "--since-only", "q"], env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual("2026-12-23T21:44", out.stdout.strip(), out.stderr)


if __name__ == "__main__":
    unittest.main()
