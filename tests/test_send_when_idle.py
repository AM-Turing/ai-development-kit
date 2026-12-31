#!/usr/bin/env python3
"""Tests for the pane lock and the missing-pane check in send_when_idle.sh and restart_lane_if_idle.sh,
with a stub tmux. Standard library only; no real tmux pane is ever touched.

Run:  python3 -m unittest tests.test_send_when_idle -v
Why: on 2026-12-25 two senders waited on the same pane twice in one morning. Both would have typed at
the same idle moment, and the two prompts would have run together in one input box.
"""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "scripts"

# Two panes, each with two names (%1 is s:ONE, %2 is s:TWO). Every key press and paste goes to
# events.txt. A pane that got a prompt looks idle for 0.3 s more, then busy until 4 s after the Enter,
# as a real agent does; anything typed into it while it is busy is marked BUSY. A file named "blank"
# makes the panes show nothing. For any other pane it answers as tmux 3.4 does: capture-pane and the
# typing commands fail, and display-message prints an empty line and exits 0.
STUB = r"""#!/bin/bash
d='@DIR@'
now=${EPOCHREALTIME/[.,]/}
cmd=$1; shift
pane=; buf=; text=
while [ $# -gt 0 ]; do
  case $1 in
    -t) pane=$2; shift 2 ;;
    -b) buf=$2; shift 2 ;;
    -S) shift 2 ;;
    --) text=$2; shift 2 ;;
    -d|-p|-J|-l) shift ;;
    *) text=$1; shift ;;
  esac
done
case $pane in
  s:ONE|%1) pane=%1 ;;
  s:TWO|%2) pane=%2 ;;
  ?*) case $cmd in
        display-message) echo; exit 0 ;;
        send-keys|paste-buffer) echo "$pane $cmd $text" >> "$d/events.txt" ;;
      esac
      echo "can't find pane: $pane" >&2; exit 1 ;;
esac
busy=
if [ -s "$d/$pane.enter" ]; then
  at=$(cat "$d/$pane.enter")
  if [ "$now" -gt $((at + 300000)) ] && [ "$now" -lt $((at + 4000000)) ]; then busy=' BUSY'; fi
fi
case $cmd in
  display-message) echo "$pane" ;;
  capture-pane) if [ -e "$d/blank" ]; then :
                elif [ -e "$d/stalled" ]; then printf '%s\n' '  ⎿  API Error: output token maximum' '❯ Send a message to try again' '  ctx 40% (160K)'; elif [ -n "$busy" ]; then echo 'Working (2s - esc to interrupt)'; else echo '> '; fi ;;
  set-buffer) printf '%s' "$text" > "$d/buffer.$buf" ;;
  paste-buffer) echo "$pane paste $(cat "$d/buffer.$buf")$busy" >> "$d/events.txt"; rm -f "$d/buffer.$buf"
                echo 1 > "$d/$pane.pasted" ;;
  send-keys) echo "$pane $text$busy" >> "$d/events.txt"
             if [ "$text" = Enter ] && [ -s "$d/$pane.pasted" ]; then
               rm -f "$d/$pane.pasted"; echo "$now" > "$d/$pane.enter"; fi ;;
esac
"""

# The first question for the time is answered truly; later ones are 57 seconds ahead, so a run with
# MAX_MINUTES 1 has 3 seconds left when it asks for the lock.
FAST_DATE = r"""#!/bin/bash
if [ "$*" = +%s ]; then
  now=$(@DATE@ +%s)
  if [ -e '@DIR@/asked' ]; then echo $((now + 57)); else : > '@DIR@/asked'; echo "$now"; fi
else exec @DATE@ "$@"; fi
"""


class Senders(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.lanes = self.root / "lanes"
        self.events_file = self.root / "events.txt"
        self.log = self.root / "send.log"
        self.program(self.root / "tmux", STUB)
        self.env = {**os.environ, "LANE_ROOT": str(self.lanes), "TMUX_BIN": str(self.root / "tmux"),
                    "POLL": "1", "START_WAIT": "1", "CLEAR_WAIT": "0", "KIT_TZ": "America/New_York"}

    def program(self, path: Path, text: str) -> None:
        path.write_text(text.replace("@DIR@", str(self.root)).replace("@DATE@", shutil.which("date") or "date"))
        path.chmod(0o755)

    def start(self, script: str, pane: str, words: str, *extra: str, **env: str) -> subprocess.Popen:
        prompt = self.root / f"{words}.txt"
        prompt.write_text(words + "\n")
        run = subprocess.Popen(["bash", str(HERE / script), pane, str(prompt), str(self.log), *extra],
                               env={**self.env, **env}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.addCleanup(run.stdout.close)
        self.addCleanup(run.wait)
        self.addCleanup(run.kill)
        return run

    def send(self, pane: str, words: str, *extra: str, **env: str) -> subprocess.Popen:
        return self.start("send_when_idle.sh", pane, words, "1", *extra, **env)

    def ends(self, run: subprocess.Popen, code: int = 0, within: float = 40) -> None:
        # Wait on the run itself: a leftover child of a killed run must not hold the test up.
        self.assertEqual(code, run.wait(timeout=within), self.logged())

    def logged(self) -> str:
        return self.log.read_text() if self.log.exists() else ""

    def events(self, pane: str) -> list[str]:
        lines = self.events_file.read_text().splitlines() if self.events_file.exists() else []
        return [line[len(pane) + 1:] for line in lines if line.startswith(pane + " ")]

    def until(self, check, what: str, within: float = 20) -> None:
        end = time.monotonic() + within
        while not check():
            self.assertLess(time.monotonic(), end, f"{what} never happened: {self.logged()}")
            time.sleep(0.05)

    def hold_pane_one(self) -> subprocess.Popen:
        """A sender that has typed into pane 1 and still holds its lock (for as long as START_WAIT)."""
        holder = self.send("s:ONE", "holder", START_WAIT="60")
        self.until(lambda: "Enter" in self.events("%1"), "the holder's Enter")
        time.sleep(0.3)
        return holder

    def without_flock(self) -> str:
        """A PATH with the programs the scripts use, and no flock."""
        programs = self.root / "bin"
        programs.mkdir()
        for name in ("bash", "cat", "date", "dirname", "grep", "mkdir", "rm", "sleep", "sort", "tail"):
            (programs / name).symlink_to(shutil.which(name))
        (programs / "python3").symlink_to(Path(sys.executable).resolve())
        return str(programs)

    def assert_one_after_the_other(self, pane: str, *words: str) -> None:
        typed = self.events(pane)
        one, two = ([["C-u", f"paste {w}", "Enter"] for w in words])
        self.assertIn(typed, (one + two, two + one), "the two prompts ran together, or one went to a busy pane")

    def test_two_runs_on_one_pane_type_one_after_the_other(self) -> None:
        runs = [self.send("s:ONE", "first"), self.send("s:ONE", "second")]
        for run in runs:
            self.ends(run)
        self.assert_one_after_the_other("%1", "first", "second")

    def test_two_names_of_one_pane_share_the_lock(self) -> None:
        runs = [self.send("s:ONE", "first"), self.send("%1", "second")]
        for run in runs:
            self.ends(run)
        self.assert_one_after_the_other("%1", "first", "second")

    def test_a_machine_without_flock_has_the_same_lock(self) -> None:
        path = self.without_flock()
        self.assertIsNone(shutil.which("flock", path=path))
        runs = [self.send("s:ONE", "first", PATH=path), self.send("s:ONE", "second", PATH=path)]
        for run in runs:
            self.ends(run)
        self.assert_one_after_the_other("%1", "first", "second")

    # A stalled pane needs a note: the sender must not take its error text for a dialog.
    def test_a_pane_that_shows_a_stalled_screen_is_typed_into(self) -> None:
        (self.root / "stalled").write_text("")
        self.ends(self.send("s:ONE", "note"))
        self.assertEqual(["C-u", "paste note", "Enter"], self.events("%1"))

    def test_a_run_on_another_pane_does_not_wait(self) -> None:
        holder = self.hold_pane_one()
        self.ends(self.send("s:TWO", "other"), within=20)
        self.assertEqual(["C-u", "paste other", "Enter"], self.events("%2"))
        self.assertIsNone(holder.poll(), "the holder must still hold pane 1 for this test to mean anything")

    def test_two_panes_at_once_each_get_their_own_prompt(self) -> None:
        for turn in range(3):
            runs = [self.send("s:ONE", f"one-{turn}"), self.send("s:TWO", f"two-{turn}")]
            for run in runs:
                self.ends(run)
        for pane, words in (("%1", "one"), ("%2", "two")):
            self.assertEqual([f"paste {words}-{turn}" for turn in range(3)],
                             [e for e in self.events(pane) if e.startswith("paste")])

    def test_a_stopped_run_does_not_block_the_next_one(self) -> None:
        for path in (self.env["PATH"], self.without_flock()):
            for stop in (signal.SIGKILL, signal.SIGTERM, signal.SIGINT):
                with self.subTest(stop=stop.name, flock=shutil.which("flock", path=path) is not None):
                    for name in ("events.txt", "%1.enter"):
                        (self.root / name).unlink(missing_ok=True)
                    holder = self.hold_pane_one()
                    # Its "sleep 60" lives on after SIGKILL, and must not keep the lock.
                    holder.send_signal(stop)
                    if stop == signal.SIGINT:  # bash acts on it only when its sleep ends too, as with Ctrl-C
                        subprocess.run(["pkill", "-INT", "-P", str(holder.pid), "-x", "sleep"], check=False)
                    holder.wait(timeout=10)
                    self.ends(self.send("s:ONE", "next", PATH=path), within=15)
                    self.assertEqual(["C-u", "paste next", "Enter"], self.events("%1")[-3:])

    def test_a_run_that_never_gets_the_lock_exits_4_and_says_so(self) -> None:
        self.hold_pane_one()
        (self.root / "%1.enter").unlink()  # the pane looks idle again, but its sender is not done
        programs = self.root / "fast"
        programs.mkdir()
        self.program(programs / "date", FAST_DATE)
        late = self.send("s:ONE", "late", PATH=f"{programs}:{self.env['PATH']}")
        self.ends(late, code=4, within=20)
        self.assertNotIn("paste late", self.events("%1"))
        self.assertIn("another sender held s:ONE", self.logged())
        self.assertIn("late.txt not sent", self.logged())

    def test_a_restart_and_a_send_take_turns(self) -> None:
        restart = self.send("s:ONE", "fresh", "clear")
        self.until(lambda: "/clear" in self.events("%1"), "the restart")
        send = self.send("%1", "note")
        self.ends(restart)
        self.ends(send)
        self.assertEqual(["C-u", "/clear", "Enter", "paste fresh", "Enter", "C-u", "paste note", "Enter"],
                         self.events("%1"))

    def test_a_restart_leaves_a_pane_alone_while_a_sender_holds_it(self) -> None:
        self.hold_pane_one()
        (self.root / "%1.enter").unlink()
        self.ends(self.start("restart_lane_if_idle.sh", "s:ONE", "fresh", PANE_LOCK_WAIT="1"), within=20)
        self.assertNotIn("/clear", self.events("%1"))
        self.assertIn("another sender is typing", self.logged())

    def assert_pane_gone(self, run: subprocess.Popen) -> None:
        self.ends(run, code=2, within=20)
        self.assertRegex(self.logged(), r"\A[^\n]* s:GONE pane gone\n\Z")  # the only line: no "sent", no "restarted"
        self.assertEqual([], self.events("s:GONE"))
        self.assertFalse(list(self.lanes.glob("*")), "a lock was taken for a pane that does not exist")

    def test_a_send_to_a_pane_that_does_not_exist_exits_2(self) -> None:
        self.assert_pane_gone(self.send("s:GONE", "lost"))

    def test_a_restart_of_a_pane_that_does_not_exist_exits_2(self) -> None:
        self.assert_pane_gone(self.start("restart_lane_if_idle.sh", "s:GONE", "lost"))

    def test_a_pane_that_shows_nothing_is_not_gone(self) -> None:
        (self.root / "blank").touch()
        self.ends(self.send("s:ONE", "note"))
        self.ends(self.start("restart_lane_if_idle.sh", "s:TWO", "fresh"))
        self.assertIn("paste note", self.events("%1"))
        self.assertIn("paste fresh", self.events("%2"))
        self.assertNotIn("pane gone", self.logged())

    def lane_x(self) -> Path:
        """A lane table that names lane x as pane one, and that lane's status.log."""
        conf = self.root / "lanes.conf"
        conf.write_text("x  s:ONE  claude  model  medium  lanes/x/BRIEF.md  ../x\n")
        self.env["LANES_CONF"] = str(conf)
        status = self.lanes / "x" / "status.log"
        status.parent.mkdir(parents=True)
        status.write_text("2026-12-28T10:00 START lane=x slice=OLD\n2026-12-28T10:05 CLOSE lane=x slice=OLD state=DONE tip=abc\n")
        return status

    def queued_behind_a_busy_pane(self, words: str, status: Path, *extra: str, close: bool) -> subprocess.Popen:
        holder = self.send("s:ONE", "holder")
        self.until(lambda: "Enter" in self.events("%1"), "the holder's Enter")
        run = self.start("send_when_idle.sh", "s:ONE", words, "1", *extra)
        time.sleep(0.5)  # the run has noted the close lines that were there when it was queued
        if close:
            with status.open("a") as f:
                f.write("2026-12-28T23:59 CLOSE lane=x slice=NEW state=DONE tip=def\n")
        self.ends(holder)
        return run

    def test_a_note_queued_before_the_lane_closed_is_not_typed(self) -> None:
        status = self.lane_x()
        self.ends(self.queued_behind_a_busy_pane("handoff", status, close=True))
        self.assertNotIn("paste handoff", self.events("%1"))
        self.assertRegex(self.logged(), r"s:ONE skipped handoff\.txt because lane x closed")

    def test_a_close_from_before_the_note_was_queued_does_not_stop_it(self) -> None:
        status = self.lane_x()
        self.ends(self.queued_behind_a_busy_pane("handoff", status, close=False))
        self.assertIn("paste handoff", self.events("%1"))
        self.assertNotIn("skipped", self.logged())

    def test_a_restart_after_the_close_still_goes_ahead(self) -> None:
        status = self.lane_x()
        self.ends(self.queued_behind_a_busy_pane("fresh", status, "clear", close=True))
        self.assertIn("paste fresh", self.events("%1"))

    def test_a_pane_that_is_no_lane_is_typed_into_as_before(self) -> None:
        self.env["LANES_CONF"] = str(self.root / "no-such-table")
        self.ends(self.send("s:ONE", "note"))
        self.assertIn("paste note", self.events("%1"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
