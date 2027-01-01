#!/usr/bin/env python3
"""Tests for scripts/owner_away.py with a stub tmux and a stub alarm. Standard library only.

Run:  python3 -m unittest tests.test_owner_away -v
Why: on 2027-01-01 the coordinator's own permission prompt held the night's work, and nothing said so.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = (ROOT / "scripts" if (ROOT / "scripts/owner_away.py").exists() else ROOT / "tools") / "owner_away.py"
ASK = {"hook_event_name": "PermissionRequest", "tool_name": "Bash", "tool_input": {"command": "git tag v1"}}


class Away(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.screen, self.rings = self.root / "screen.txt", self.root / "rings.txt"
        self.script("tmux", f"cat '{self.screen}'")
        self.script("ring", f"echo \"$1\" >> '{self.rings}'")
        self.env = {**os.environ, "LANE_ROOT": str(self.root), "KIT_TZ": "America/New_York", "TMUX_BIN": str(self.root / "tmux"),
                    "ALARM_CMD": str(self.root / "ring"), "POLL": "0.1", "REPEAT": "60", "CAP": "1.5"}

    def script(self, name: str, body: str) -> None:
        path = self.root / name
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)

    def run_tool(self, *args: str, stdin: str = "", **env: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-I", str(TOOL), *args], input=stdin, text=True, capture_output=True,
                              env={**self.env, **env}, timeout=30)

    def rung(self) -> list[str]:
        return self.rings.read_text().splitlines() if self.rings.exists() else []

    def test_a_prompt_is_refused_only_while_the_owner_is_away(self) -> None:
        self.assertEqual("", self.run_tool("hook", stdin=json.dumps(ASK)).stdout)
        self.assertEqual(0, self.run_tool("on", "--hours", "1").returncode)
        answer = json.loads(self.run_tool("hook", stdin=json.dumps(ASK)).stdout)["hookSpecificOutput"]
        self.assertEqual(("PermissionRequest", "deny"), (answer["hookEventName"], answer["decision"]["behavior"]))
        self.assertIn("Nothing was done", answer["decision"]["message"])
        self.run_tool("off")
        self.assertEqual("", self.run_tool("hook", stdin=json.dumps(ASK)).stdout)

    def test_an_absence_ends_by_itself_and_a_damaged_mark_means_here(self) -> None:
        for text in (f"{time.time() - 1:.0f}", f"{time.time() + 1e9:.0f}", "soon", ""):
            (self.root / "owner-away").write_text(text)
            self.assertEqual("", self.run_tool("hook", stdin=json.dumps(ASK)).stdout, text)
            self.assertEqual(1, self.run_tool("status").returncode, text)

    def test_the_hook_never_speaks_for_another_event_or_bad_input(self) -> None:
        self.run_tool("on")
        for text in (json.dumps({**ASK, "hook_event_name": "PreToolUse"}), "{", "[]", ""):
            got = self.run_tool("hook", stdin=text)
            self.assertEqual((0, ""), (got.returncode, got.stdout), text)

    def test_a_wrong_number_of_hours_is_refused(self) -> None:
        for hours in ("0", "-1", "73", "nan"):
            self.assertEqual(2, self.run_tool("on", "--hours", hours).returncode, hours)

    def test_a_standing_dialog_rings_once_until_the_repeat(self) -> None:
        self.screen.write_text("text\nDo you want to proceed?\n❯ 1. Yes\n")
        self.run_tool("watch", "pane")
        self.assertEqual(1, len(self.rung()))
        self.assertIn("Do you want to proceed?", self.rung()[0])
        self.run_tool("watch", "pane", REPEAT="0.3")
        self.assertGreater(len(self.rung()), 2)

    def test_a_working_pane_is_quiet_and_a_lost_pane_rings(self) -> None:
        self.screen.write_text("working\nesc to interrupt\n")
        self.assertEqual(0, self.run_tool("watch", "pane").returncode)
        self.assertEqual([], self.rung())
        self.script("tmux", "exit 1")
        self.assertEqual(6, self.run_tool("watch", "pane").returncode)
        self.assertEqual(1, len(self.rung()))


if __name__ == "__main__":
    unittest.main()
