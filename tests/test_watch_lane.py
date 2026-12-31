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

    # On 2026-12-25 a validator wrote three CLOSE lines in one minute. The watcher printed one and exited,
    # and the next one looked only at the last line, so two verdicts sat unread for 20 minutes.
    THREE = ("2026-12-25T10:00 CLOSE lane=a slice=X1 state=DONE tip=aaa",
             "2026-12-25T10:00 CLOSE lane=a slice=X2 state=HOLD tip=bbb",
             "2026-12-25T10:00 CLOSE lane=a slice=X3 state=DONE tip=ccc")

    def seen(self) -> Path:
        return self.root / "lanes" / "a" / "watcher.seen"

    def assert_reported(self, lines: tuple[str, ...], out: str) -> None:
        printed = out.splitlines()
        self.assertEqual(len(lines), len(printed), out)
        for want, got in zip(lines, printed):
            self.assertIn(want, got)
        self.assertEqual(lines[-1] + "\n", self.seen().read_text())

    def test_closes_written_together_while_watching_are_all_reported(self) -> None:
        status = self.status("2026-12-25T09:50 START lane=a slice=X")
        proc = subprocess.Popen(["bash", str(HERE / "watch_lane.sh"), "a"], stdout=subprocess.PIPE, text=True,
                                env={**self.env, "CAP": "20"})
        time.sleep(2)
        with status.open("a") as f:
            f.write("".join(line + "\n" for line in self.THREE))
        out, _ = proc.communicate(timeout=30)
        self.assertEqual(0, proc.returncode, out)
        self.assert_reported(self.THREE, out)
        self.assertNotIn("before this watcher", out)
        again = self.watch("  ctx 10% of 1000K\n")
        self.assertEqual(4, again.returncode, again.stdout + again.stderr)
        self.assertNotIn(" CLOSE ", again.stdout)

    def test_closes_written_before_the_arm_are_all_reported_after_the_last_seen_one(self) -> None:
        old = "2026-12-25T09:40 CLOSE lane=a slice=W state=DONE tip=000"
        # A START between them does not hide a close that no watcher has reported.
        self.status("2026-12-25T09:30 START lane=a slice=W", old, self.THREE[0],
                    "2026-12-25T10:00 START lane=a slice=X2", *self.THREE[1:])
        self.seen().write_text(old + "\n")
        done = self.watch("  ctx 10% of 1000K\n")
        self.assertEqual(0, done.returncode, done.stdout + done.stderr)
        self.assert_reported(self.THREE, done.stdout)
        self.assertEqual(3, done.stdout.count("before this watcher"), done.stdout)
        again = self.watch("  ctx 10% of 1000K\n")
        self.assertEqual(4, again.returncode, again.stdout + again.stderr)
        self.assertNotIn(" CLOSE ", again.stdout)

    def test_without_a_known_seen_line_every_close_after_the_last_start_is_reported(self) -> None:
        for seen in ("", "2026-12-24T08:00 CLOSE lane=a slice=GONE state=DONE tip=fff\n"):
            with self.subTest(seen=seen):
                self.status("2026-12-25T09:40 CLOSE lane=a slice=W state=DONE tip=000", "",
                            "2026-12-25T09:50 START lane=a slice=X", *self.THREE)
                self.seen().write_text(seen)
                done = self.watch("  ctx 10% of 1000K\n")
                self.assertEqual(0, done.returncode, done.stdout + done.stderr)
                self.assert_reported(self.THREE, done.stdout)

    # On 2026-12-25 a pane that was gone looked like an idle one: the failed capture-pane was hidden by the
    # tail after it, so the watcher ran on to its cap and nobody was woken.
    def watch_pane(self, pane: str, late_close: str = "") -> subprocess.CompletedProcess:
        """Watch with a tmux that knows only s:FC-LANE-A, and fails for any other pane as tmux 3.4 does.
        With late_close, that line lands in the status log while the watcher asks for the missing pane."""
        stub = self.root / "tmux"
        stub.write_text("#!/bin/sh\n"
                        f"case \"$*\" in *'-t s:FC-LANE-A '*) cat '{self.screen}'; exit 0 ;; esac\n"
                        f"[ -z '{late_close}' ] || echo '{late_close}' >> '{self.root}/lanes/a/status.log'\n"
                        "echo \"can't find pane\" >&2; exit 1\n")
        return subprocess.run(["bash", str(HERE / "watch_lane.sh"), "a", pane], capture_output=True,
                              text=True, env=self.env, timeout=30)

    def test_a_pane_that_is_gone_wakes_the_coordinator(self) -> None:
        done = self.watch_pane("s:GONE")
        self.assertEqual(6, done.returncode, done.stdout + done.stderr)
        self.assertRegex(done.stdout, r"\A[^\n]* lane a: pane s:GONE is gone[^\n]*\n\Z")
        self.assertFalse((self.root / "lanes" / "a" / "watcher.pid").exists())

    def test_a_pane_that_shows_nothing_is_not_gone(self) -> None:
        self.screen.write_text("")
        done = self.watch_pane("s:FC-LANE-A")
        self.assertEqual(4, done.returncode, done.stdout + done.stderr)
        self.assertNotIn("gone", done.stdout)

    def test_a_close_written_as_the_pane_goes_is_reported(self) -> None:
        done = self.watch_pane("s:GONE", late_close=self.THREE[0])
        self.assertEqual(0, done.returncode, done.stdout + done.stderr)
        self.assert_reported(self.THREE[:1], done.stdout)

    # On 2026-12-31 a lane stood still for over an hour on an API error. The watcher knew neither text.
    STALLED = ("● Reading the brief.\n"
               "  ⎿  API Error: Claude's response exceeded the 32000 output token maximum\n"
               "────────────────\n❯ Send a message to try again\n────────────────\n"
               "  ctx 40% (160K) | Sonnet 5.5\n")

    def test_a_stalled_screen_wakes_the_coordinator_with_exit_7(self) -> None:
        done = self.watch(self.STALLED, "CAP=6")
        self.assertEqual(7, done.returncode, done.stdout + done.stderr)
        self.assertIn("32000 output token maximum", done.stdout)
        self.assertIn("note", done.stdout)
        self.assertFalse((self.root / "lanes" / "a" / "watcher.pid").exists())

    def test_one_poll_of_a_stalled_screen_is_not_enough(self) -> None:
        done = self.watch(self.STALLED, "CAP=1")
        self.assertEqual(4, done.returncode, done.stdout + done.stderr)

    def test_an_error_the_tool_retries_shows_it_is_working(self) -> None:
        done = self.watch(self.STALLED + "✻ Retrying in 4 seconds… (esc to interrupt)\n", "CAP=6")
        self.assertEqual(4, done.returncode, done.stdout + done.stderr)

    def test_an_old_error_above_a_later_reply_does_not_count(self) -> None:
        done = self.watch("  ⎿  API Error: Claude's response exceeded the 32000 output token maximum\n"
                          "● Sorry, here is the shorter answer.\n❯ \n  ctx 40% (160K)\n", "CAP=6")
        self.assertEqual(4, done.returncode, done.stdout + done.stderr)

    def test_a_close_still_wins_over_a_stall(self) -> None:
        self.status("2026-12-31T10:00 START lane=a slice=X",
                    "2026-12-31T10:30 CLOSE lane=a slice=X state=DONE tip=abc")
        done = self.watch(self.STALLED, "CAP=6")
        self.assertEqual(0, done.returncode, done.stdout + done.stderr)

    def test_both_status_line_forms_count_for_the_hand_off_line(self) -> None:
        for line in ("ctx 76% (306K)", "ctx 76% of 1000K"):
            with self.subTest(line=line):
                done = self.watch(f"❯ \n  {line} | Opus 5.6\n")
                self.assertEqual(5, done.returncode, done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
