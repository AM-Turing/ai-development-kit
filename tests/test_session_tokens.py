#!/usr/bin/env python3
"""Tests that the close line counts the lane's own agent session, wherever it worked. Standard library only.

Run:  python3 -I tests/test_session_tokens.py
Why: lane j built owner pages in the planning repository and in its temp folder, so its close line said 652
tokens in where its session used about 60,000. The count looked for sessions started in the lane's worktree.
Now it finds the lane's session by the tmux pane in lanes.conf, which the Claude session registry records,
and counts that session's tokens wherever it worked. Two lanes in one folder each count only their own.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent / "scripts"
CLOSE = HERE / "lane_close.sh"
SINCE = "2026-12-25T04:00"  # America/New_York, 09:00 UTC


def rows(session: str, cwd: str, n: int, tokens_in: int, first: int = 0) -> str:
    out = []
    for i in range(first, first + n):  # each reply has its own id, as in a real session
        out.append(json.dumps({
            "type": "assistant", "sessionId": session, "cwd": cwd,
            "timestamp": f"2026-12-25T10:{i:02d}:00Z",
            "message": {"id": f"{session}-{i}", "usage": {"input_tokens": tokens_in, "cache_creation_input_tokens": 0,
                                                         "cache_read_input_tokens": 10, "output_tokens": 1}},
            "requestId": f"{session}-r{i}"}))
    return "\n".join(out) + "\n"


class Fixture(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.home = self.root / "claude"
        (self.home / "sessions").mkdir(parents=True)
        for name in ("worktree", "planning", "temp"):
            (self.root / name).mkdir()
        # A fake tmux: the pane target in lanes.conf resolves to a pane id.
        fake = self.root / "tmux"
        fake.write_text('#!/bin/sh\ncase "$*" in *"-t %7 "*) echo %7;; *LANE-Q*) echo %7;; *LANE-R*) echo %8;; *LANE-Z*) echo %9;; *) exit 1;; esac\n')
        fake.chmod(0o755)
        conf = self.root / "lanes.conf"
        conf.write_text(
            f"q  ai:LANE-Q  claude  m  high  lanes/q/BRIEF.md  {self.root / 'worktree'}\n"
            f"r  ai:LANE-R  claude  m  high  lanes/r/BRIEF.md  {self.root / 'worktree'}\n"
            f"z  ai:LANE-Z  claude  m  high  lanes/z/BRIEF.md  {self.root / 'worktree'}\n")
        self.env = {**os.environ, "LANE_ROOT": str(self.root / "lanes"), "LANES_CONF": str(conf),
                    "KIT_TZ": "America/New_York", "CLAUDE_CONFIG_DIR": str(self.home),
                    "CODEX_HOME": str(self.root / "nocodex"), "KIT_TMUX": str(fake)}

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def register(self, pid: int, session: str, pane: str) -> None:
        (self.home / "sessions" / f"{pid}.json").write_text(json.dumps(
            {"pid": pid, "sessionId": session, "cwd": str(self.root / "worktree"), "tmux": f"ai:@1.{pane}", "name": "x"}))

    def transcript(self, folder: str, session: str, text: str) -> None:
        d = self.home / "projects" / folder
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{session}.jsonl").write_text(text)

    def close(self, lane: str) -> str:
        status = self.root / "lanes" / lane / "status.log"
        status.parent.mkdir(parents=True, exist_ok=True)
        status.write_text(f"{SINCE} START lane={lane} slice=S\n")
        out = subprocess.run(["bash", str(CLOSE), lane, "S", "DONE"], cwd=self.root / "worktree", env=self.env,
                             capture_output=True, text=True, timeout=120)
        self.assertEqual(0, out.returncode, out.stderr)
        return out.stdout.strip().splitlines()[-1]

    @staticmethod
    def tokens(line: str) -> tuple[int, int, int] | None:
        m = re.search(r"tokens_in=(\d+) tokens_cached=(\d+) tokens_out=(\d+)", line)
        return tuple(int(x) for x in m.groups()) if m else None


class Count(Fixture):
    def test_a_session_that_worked_outside_its_worktree_counts_whole(self) -> None:
        self.register(101, "S-Q", "%7")
        text = rows("S-Q", str(self.root / "worktree"), 2, 100) + rows("S-Q", str(self.root / "planning"), 3, 100, 2) \
            + rows("S-Q", str(self.root / "temp"), 1, 100, 5)
        self.transcript("-folder", "S-Q", text)
        self.assertEqual((600, 60, 6), self.tokens(self.close("q")))

    def test_two_lanes_in_one_folder_each_count_only_their_own(self) -> None:
        self.register(101, "S-Q", "%7")
        self.register(102, "S-R", "%8")
        self.transcript("-one", "S-Q", rows("S-Q", str(self.root / "worktree"), 2, 100))
        self.transcript("-one", "S-R", rows("S-R", str(self.root / "worktree"), 5, 1000))
        self.assertEqual((200, 20, 2), self.tokens(self.close("q")))
        self.assertEqual((5000, 50, 5), self.tokens(self.close("r")))

    def test_a_lane_whose_session_cannot_be_found_gets_no_number(self) -> None:
        # Another lane's session works in this lane's folder; counting it would be wrong, and counting nothing
        # as a small number would be too. The close line says nothing about tokens, as when counting fails.
        self.register(102, "S-R", "%8")
        self.transcript("-one", "S-R", rows("S-R", str(self.root / "worktree"), 5, 1000))
        self.assertIsNone(self.tokens(self.close("z")))


class OwnPane(Fixture):
    """A lane that lanes.conf does not name (a product worktree has no lanes.conf) finds its session from TMUX_PANE."""

    def close_from(self, lane: str, env: dict) -> str:
        self.env = {**self.env, **env}
        return self.close(lane)

    def test_a_lane_not_in_lanes_conf_counts_its_session_from_tmux_pane(self) -> None:
        self.register(101, "S-Q", "%7")
        text = rows("S-Q", str(self.root / "worktree"), 2, 100) + rows("S-Q", str(self.root / "planning"), 3, 100, 2)
        self.transcript("-folder", "S-Q", text)
        self.assertEqual((500, 50, 5), self.tokens(self.close_from("nolane", {"TMUX_PANE": "%7"})))

    def test_no_conf_file_at_all_also_uses_tmux_pane(self) -> None:
        self.register(101, "S-Q", "%7")
        self.transcript("-folder", "S-Q", rows("S-Q", str(self.root / "planning"), 3, 100))
        got = self.close_from("q", {"TMUX_PANE": "%7", "LANES_CONF": str(self.root / "missing.conf")})
        self.assertEqual((300, 30, 3), self.tokens(got))

    def test_tmux_pane_with_no_session_in_that_pane_gets_no_number(self) -> None:
        self.transcript("-folder", "S-Q", rows("S-Q", str(self.root / "worktree"), 2, 100))
        self.assertIsNone(self.tokens(self.close_from("nolane", {"TMUX_PANE": "%7"})))

    def test_a_lane_the_conf_names_keeps_its_conf_pane_over_tmux_pane(self) -> None:
        self.register(101, "S-Q", "%7")
        self.register(102, "S-R", "%8")
        self.transcript("-one", "S-Q", rows("S-Q", str(self.root / "worktree"), 2, 100))
        self.transcript("-one", "S-R", rows("S-R", str(self.root / "worktree"), 5, 1000))
        self.assertEqual((200, 20, 2), self.tokens(self.close_from("q", {"TMUX_PANE": "%8"})))

    def test_a_codex_lane_in_the_conf_ignores_tmux_pane(self) -> None:
        self.register(102, "S-R", "%8")
        self.transcript("-one", "S-R", rows("S-R", str(self.root / "worktree"), 5, 1000))
        conf = self.root / "codex.conf"
        conf.write_text(f"c  ai:LANE-C  codex  m  high  lanes/c/BRIEF.md  {self.root / 'worktree'}\n")
        # By folder, as before: the same count whatever pane the shell is in.
        a = self.tokens(self.close_from("c", {"TMUX_PANE": "%8", "LANES_CONF": str(conf)}))
        b = self.tokens(self.close_from("c", {"TMUX_PANE": "%9"}))
        self.assertEqual(a, b)
        self.assertEqual(a, self.tokens(self.close_from("c", {"TMUX_PANE": ""})))


if __name__ == "__main__":
    unittest.main()
