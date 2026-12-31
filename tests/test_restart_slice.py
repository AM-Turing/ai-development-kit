#!/usr/bin/env python3
"""Tests for the slice check in scripts/restart_lane_if_idle.sh.

Run:  python3 -m unittest tests.test_restart_slice -v
Why: a brief Write can be refused (the file changed on disk) while the restart in the same tool batch still
runs, so a lane starts on its old, finished brief. The prompt names the slice; the brief's first line names
the slice it is for. A restart whose two do not agree must not touch the pane.
"""
from __future__ import annotations

import subprocess
import unittest
from datetime import timedelta

from tests.test_stamps import ENV, HERE, Case, now


def stamp() -> str:
    return f"{now() - timedelta(minutes=1):%H:%M %Y-%m-%d}"


class SliceGate(Case):
    def setUp(self) -> None:
        super().setUp()
        self.calls = self.root / "tmux-calls"
        self.stub = self.root / "tmux"
        self.stub.write_text(f'#!/bin/sh\necho "$@" >> "{self.calls}"\n')
        self.stub.chmod(0o755)
        self.brief = self.root / "lanes" / "i" / "BRIEF.md"
        self.brief.parent.mkdir(parents=True)
        self.prompt = self.root / "prompt-i.txt"
        self.log = self.root / "restart.log"

    def run_restart(self) -> subprocess.CompletedProcess:
        env = {**ENV, "TMUX_BIN": str(self.stub), "CLEAR_WAIT": "0", "START_WAIT": "0"}
        return subprocess.run(["bash", str(HERE / "restart_lane_if_idle.sh"), "s:LANE", str(self.prompt), str(self.log)],
                              capture_output=True, text=True, env=env)

    def restart(self, slice_id: str, verb: str = "doing") -> subprocess.CompletedProcess:
        self.prompt.write_text(f"You are lane i, {verb} slice {slice_id}. Your context was just cleared on purpose. "
                               f"Read your brief at {self.brief}, and follow it.\n")
        return self.run_restart()

    def assert_refused(self, done: subprocess.CompletedProcess) -> None:
        self.assertEqual(6, done.returncode, done.stderr)
        self.assertIn("does not name slice", done.stderr)
        self.assertIn("NOT restarted", self.log.read_text())
        self.assertFalse(self.calls.exists(), "the pane was touched")

    def test_an_old_finished_brief_is_refused_before_the_pane_is_touched(self) -> None:
        self.brief.write_text("# Result: 11-B10RED\n\nStatus: DONE.\n")
        self.assert_refused(self.restart("11-B10JE"))

    def test_a_brief_for_a_longer_id_does_not_count(self) -> None:
        self.brief.write_text(f"**Brief {stamp()} for lane i: slice 11-B10JER1, the repair**\n")
        self.assert_refused(self.restart("11-B10JE"))

    def test_a_new_brief_for_the_slice_restarts_the_lane(self) -> None:
        self.brief.write_text(f"**Brief {stamp()} for lane i: slice 11-B10JE, join the rest**\n")
        done = self.restart("11-B10JE")
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("paste-buffer", self.calls.read_text())

    def test_a_resume_reads_its_hand_off_packet(self) -> None:
        self.brief.write_text("# Result: 11-B10RED (hand-off)\n\nStatus: UNFINISHED.\n")
        done = self.restart("11-B10RED", verb="resuming")
        self.assertEqual(0, done.returncode, done.stderr)

    def test_a_prompt_that_names_no_slice_is_not_checked(self) -> None:
        self.brief.write_text("# Result: 11-B10RED\n")
        self.prompt.write_text(f"Coordinator note: read {self.brief} again, finish this slice with the start-slice skill.\n")
        done = self.run_restart()
        self.assertEqual(0, done.returncode, done.stderr)


if __name__ == "__main__":
    unittest.main()
