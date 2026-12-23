#!/usr/bin/env python3
"""Tests for tools/watch_lane.sh with a stub tmux. Standard library only.

Run:  python3 -m unittest tests.test_watch_lane -v
Why: on 2026-12-23 lanes ran to 82 percent of their context and one compacted while it waited on a
test run, because only the coordinator was measured. The watcher now also wakes the coordinator when
a lane's status line shows the hand-off line (D-175), whether the lane is working or waiting.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "scripts"


class Watch(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.screen = self.root / "screen.txt"
        stub = self.root / "tmux"
        stub.write_text(f"#!/bin/sh\ncat '{self.screen}'\n")
        stub.chmod(0o755)
        self.env = {**os.environ, "LANE_ROOT": str(self.root / "lanes"), "TMUX_BIN": str(stub),
                    "POLL": "1", "CAP": "2", "KIT_TZ": "America/New_York"}

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def watch(self, screen: str, *extra: str) -> subprocess.CompletedProcess:
        self.screen.write_text(screen)
        env = dict(self.env)
        for item in extra:
            key, value = item.split("=", 1)
            env[key] = value
        return subprocess.run(["bash", str(HERE / "watch_lane.sh"), "a", "s:FC-LANE-A"], capture_output=True,
                              text=True, env=env, timeout=30)

    def test_a_lane_at_the_hand_off_line_wakes_the_coordinator(self) -> None:
        done = self.watch("● Waiting for the test run.\n❯ \n  ctx 75% of 1000K | Opus 5.6\n")
        self.assertEqual(5, done.returncode, done.stdout + done.stderr)
        self.assertIn("75", done.stdout)
        self.assertIn("hand off", done.stdout)

    def test_a_lane_below_the_line_is_left_to_work(self) -> None:
        done = self.watch("❯ \n  ctx 74% of 1000K | Opus 5.6\n")
        self.assertEqual(4, done.returncode, done.stdout + done.stderr)

    def test_the_line_can_be_set(self) -> None:
        done = self.watch("❯ \n  ctx 82% of 1000K | Opus 5.6\n", "CTX_LIMIT=101")
        self.assertEqual(4, done.returncode, done.stdout + done.stderr)

    def test_a_close_still_wins(self) -> None:
        status = self.root / "lanes" / "a" / "status.log"
        status.parent.mkdir(parents=True)
        status.write_text("")
        self.screen.write_text("  ctx 10% of 1000K\n")
        proc = subprocess.Popen(["bash", str(HERE / "watch_lane.sh"), "a"], stdout=subprocess.PIPE, text=True,
                                env={**self.env, "CAP": "20"})
        time.sleep(2)       # let the watcher count the lines already there, as it does when armed
        with status.open("a") as f:
            f.write("2026-12-23T10:00 CLOSE lane=a slice=X state=DONE tip=abc\n")
        out, _ = proc.communicate(timeout=30)
        self.assertEqual(0, proc.returncode, out)

    # On 2026-12-23 lane b closed at 11:04, between a watcher's exit 5 and its re-arm at 11:06. The
    # re-armed watcher counted lines from arm time, never saw the close, and the lane sat idle 50 minutes.
    def status(self, *lines: str) -> Path:
        status = self.root / "lanes" / "a" / "status.log"
        status.parent.mkdir(parents=True, exist_ok=True)
        status.write_text("".join(line + "\n" for line in lines))
        return status

    def test_a_close_written_before_the_arm_is_reported_at_once(self) -> None:
        self.status("2026-12-23T10:49 START lane=a slice=X",
                    "2026-12-23T11:04 CLOSE lane=a slice=X state=UNFINISHED tip=abc")
        done = self.watch("❯ \n  ctx 10% of 1000K\n")
        self.assertEqual(0, done.returncode, done.stdout + done.stderr)
        self.assertIn("state=UNFINISHED", done.stdout)
        self.assertIn("before this watcher", done.stdout)

    def test_a_close_already_reported_is_not_reported_again(self) -> None:
        self.status("2026-12-23T10:49 START lane=a slice=X",
                    "2026-12-23T11:04 CLOSE lane=a slice=X state=DONE tip=abc")
        self.assertEqual(0, self.watch("  ctx 10% of 1000K\n").returncode)
        again = self.watch("  ctx 10% of 1000K\n")
        self.assertEqual(4, again.returncode, again.stdout + again.stderr)

    def test_a_close_reported_while_watching_is_not_reported_again(self) -> None:
        status = self.status("2026-12-23T10:49 START lane=a slice=X")
        proc = subprocess.Popen(["bash", str(HERE / "watch_lane.sh"), "a"], stdout=subprocess.PIPE, text=True,
                                env={**self.env, "CAP": "20"})
        time.sleep(2)
        with status.open("a") as f:
            f.write("2026-12-23T11:04 CLOSE lane=a slice=X state=DONE tip=abc\n")
        out, _ = proc.communicate(timeout=30)
        self.assertEqual(0, proc.returncode, out)
        again = self.watch("  ctx 10% of 1000K\n")
        self.assertEqual(4, again.returncode, again.stdout + again.stderr)

    def test_a_close_followed_by_a_start_is_old_news(self) -> None:
        self.status("2026-12-23T11:04 CLOSE lane=a slice=X state=DONE tip=abc",
                    "2026-12-23T11:54 START lane=a slice=Y")
        done = self.watch("  ctx 10% of 1000K\n")
        self.assertEqual(4, done.returncode, done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
