#!/usr/bin/env python3
"""Tests for time stamps the coordinator writes: tools/stamp.sh, tools/log_line.sh, ctxbudget.py stamps,
the future check in ctxbudget.py check, and tools/planning_precommit.sh. Standard library only.

Run:  python3 -m unittest tests.test_stamps -v
Why: on 2026-12-22 a coordinator wrote brief headers, STATE.md Updated lines and LOG.md lines up to six
minutes ahead of the clock, because it estimated the time instead of reading it, and once committed
STATE.md over its word budget. Stamps now come from a tool, and a check refuses one in the future.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parents[1] / "scripts"
TZ = os.environ.get("KIT_TZ", "America/New_York")
ENV = {**os.environ, "KIT_TZ": TZ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}


def now() -> datetime:
    return datetime.now(ZoneInfo(TZ)).replace(tzinfo=None)


def fmt(t: datetime) -> str:
    return t.strftime("%Y-%m-%d %H:%M")


STATE = ("# Coordinator state\nUpdated: {stamp} (session 1)\n\n## Now\n- x\n\n## Waiting on the owner\n- x\n\n"
         "## Lanes\n| a |\n\n## Next actions\n1. x\n\n## Pointers\n- x\n")


class Case(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_tool(self, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([str(a) for a in args], cwd=cwd or self.root, capture_output=True, text=True, env=ENV)

    def budget(self, *args: str) -> subprocess.CompletedProcess:
        return self.run_tool(sys.executable, HERE / "ctxbudget.py", *args)


class Stamp(Case):
    def test_stamp_prints_the_clock_in_kit_tz(self) -> None:
        done = self.run_tool(HERE / "stamp.sh")
        self.assertEqual(0, done.returncode, done.stderr)
        printed = datetime.strptime(done.stdout.strip(), "%Y-%m-%d %H:%M")
        self.assertLess(abs((printed - now()).total_seconds()), 120)

    def test_log_line_appends_a_stamped_line(self) -> None:
        log = self.root / "LOG.md"
        log.write_text("2026-01-01 10:00 | old | planning\n")
        done = self.run_tool(HERE / "log_line.sh", log, "validated X at abc: accepted", "lane-b/x")
        self.assertEqual(0, done.returncode, done.stderr)
        last = log.read_text().splitlines()[-1]
        m = re.fullmatch(r"(\d{4}-\d\d-\d\d \d\d:\d\d) \| validated X at abc: accepted \| lane-b/x", last)
        self.assertIsNotNone(m, last)
        self.assertLess(abs((datetime.strptime(m.group(1), "%Y-%m-%d %H:%M") - now()).total_seconds()), 120)
        self.assertEqual(2, len(log.read_text().splitlines()))


class Stamps(Case):
    def test_a_future_log_stamp_fails_and_names_the_line(self) -> None:
        f = self.root / "LOG.md"
        f.write_text(f"{fmt(now() - timedelta(hours=1))} | fine | p\n{fmt(now() + timedelta(minutes=6))} | ahead | p\n")
        done = self.budget("stamps", str(f))
        self.assertEqual(1, done.returncode)
        self.assertIn("line 2", done.stdout)
        self.assertIn("stamp.sh", done.stdout)

    def test_a_future_brief_header_fails(self) -> None:
        ahead = now() + timedelta(minutes=10)
        f = self.root / "BRIEF.md"
        f.write_text(f"**Brief {ahead:%H:%M} {ahead:%Y-%m-%d} for lane a: slice X**\n")
        self.assertEqual(1, self.budget("stamps", str(f)).returncode)

    def test_a_future_brief_header_with_the_date_first_fails(self) -> None:
        # A brief header may put the date before the time; that form must be checked too.
        ahead = now() + timedelta(minutes=10)
        f = self.root / "BRIEF.md"
        f.write_text(f"**Brief {ahead:%Y-%m-%d} {ahead:%H:%M} for lane a: slice X**\n")
        self.assertEqual(1, self.budget("stamps", str(f)).returncode)

    def test_a_current_brief_header_with_the_date_first_passes(self) -> None:
        f = self.root / "BRIEF.md"
        f.write_text(f"**Brief {now():%Y-%m-%d} {now():%H:%M} for lane a: slice X**\n")
        self.assertEqual(0, self.budget("stamps", str(f)).returncode)

    def test_past_and_current_stamps_pass(self) -> None:
        f = self.root / "LOG.md"
        f.write_text(f"{fmt(now() - timedelta(days=3))} | old | p\n{fmt(now())} | this minute | p\n")
        done = self.budget("stamps", str(f))
        self.assertEqual(0, done.returncode, done.stdout)

    def test_a_stamp_one_minute_ahead_fails(self) -> None:
        # A time read from stamp.sh is never ahead of the clock, so there is no slack: 14:41 written at 14:39 fails.
        f = self.root / "LOG.md"
        f.write_text(f"{fmt(now() + timedelta(minutes=2))} | ahead | p\n")
        self.assertEqual(1, self.budget("stamps", str(f)).returncode)

    def test_deadlines_and_other_future_times_pass(self) -> None:
        # Only the stamps that say when something was written count: Updated lines, the first field of a
        # LOG line and a brief header. "Answer by" deadlines are meant to be in the future.
        ahead = now() + timedelta(days=7)
        f = self.root / "STATE.md"
        f.write_text(STATE.format(stamp=fmt(now())) + f"- D-070: answer by {fmt(ahead)}.\n"
                     f"{fmt(now())} | asked D-099, answer by {fmt(ahead)} | p\n")
        done = self.budget("stamps", str(f))
        self.assertEqual(0, done.returncode, done.stdout)

    def test_check_refuses_an_updated_line_in_the_future(self) -> None:
        f = self.root / "STATE.md"
        f.write_text(STATE.format(stamp=fmt(now() + timedelta(minutes=6))))
        done = self.budget("check", str(f), "--require", "## Lanes")
        self.assertEqual(1, done.returncode)
        self.assertIn("ahead of the clock", done.stdout)

    def test_check_passes_a_current_updated_line(self) -> None:
        f = self.root / "STATE.md"
        f.write_text(STATE.format(stamp=fmt(now())))
        done = self.budget("check", str(f), "--require", "## Lanes")
        self.assertEqual(0, done.returncode, done.stdout)

    # A lane that sits IDLE after its close is accepted wastes time when nothing asks for its next slice.
    def lanes(self, *rows: str) -> Path:
        f = self.root / "STATE.md"
        table = "## Lanes\n| Lane | State |\n| --- | --- |\n" + "".join(f"| {row} |\n" for row in rows)
        mention = '<!-- Check: python3 tools/ctxbudget.py check STATE.md --require "## Lanes" -->\n'   # as in the real file
        f.write_text(STATE.format(stamp=fmt(now())).replace("\n\n## Now", "\n" + mention + "\n## Now", 1).replace("## Lanes\n| a |\n", table))
        return f

    def test_check_refuses_an_idle_lane_with_no_next_slice_and_no_reason(self) -> None:
        done = self.budget("check", str(self.lanes("a | RUNNING since 21:55", "d | IDLE. S2AR1 ACCEPTED 22:12")), "--require", "## Lanes")
        self.assertEqual(1, done.returncode, done.stdout)
        self.assertIn("lane d is IDLE", done.stdout)

    def test_check_passes_an_idle_lane_that_names_its_next_slice_or_why_it_waits(self) -> None:
        f = self.lanes("d | IDLE. next: V1 after the review", "e | IDLE. hold: usage plan pauses e first")
        done = self.budget("check", str(f), "--require", "## Lanes")
        self.assertEqual(0, done.returncode, done.stdout)

    def test_check_refuses_an_idle_lane_held_only_by_a_decision(self) -> None:
        f = self.lanes("c | IDLE since 06:06. hold: owner answers at 12:00", "d | IDLE since 05:44. hold: D-163 (A gives it Q28F)")
        done = self.budget("check", str(f), "--require", "## Lanes")
        self.assertEqual(1, done.returncode, done.stdout)
        self.assertIn("lane c is IDLE", done.stdout)
        self.assertIn("lane d is IDLE", done.stdout)
        self.assertIn("another remaining item", done.stdout)
        self.assertNotIn("(D-1", done.stdout)

    def test_check_passes_a_decision_hold_that_says_why_no_other_item_fits(self) -> None:
        f = self.lanes("d | IDLE. hold: D-163; no item fits: 13 overlaps lane b, 48 and 51 need the owner")
        done = self.budget("check", str(f), "--require", "## Lanes")
        self.assertEqual(0, done.returncode, done.stdout)


class PreCommit(Case):
    def setUp(self) -> None:
        super().setUp()
        self.repo = self.root / "planning"
        (self.repo / "lanes" / "a").mkdir(parents=True)
        (self.repo / "tools").mkdir()
        for name in ("ctxbudget.py", "planning_precommit.sh"):
            (self.repo / "tools" / name).write_bytes((HERE / name).read_bytes())
            (self.repo / "tools" / name).chmod(0o755)
        hooks = self.repo / ".git-hooks"
        hooks.mkdir()
        (hooks / "pre-commit").write_text('#!/bin/sh\ncheck="$(git rev-parse --show-toplevel)/tools/planning_precommit.sh"\n'
                                          '[ -x "$check" ] || exit 0\nexec "$check"\n')
        (hooks / "pre-commit").chmod(0o755)
        for args in (("init", "-q", "-b", "main"), ("config", "core.hooksPath", ".git-hooks"), ("config", "commit.gpgsign", "false")):
            self.git(*args)

    def git(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(self.repo), *args], capture_output=True, text=True, env=ENV)

    def commit(self, name: str, text: str) -> subprocess.CompletedProcess:
        (self.repo / name).write_text(text)
        self.git("add", name)
        return self.git("commit", "-q", "-m", f"add {name}")

    def test_state_with_a_future_stamp_is_not_committed(self) -> None:
        done = self.commit("STATE.md", STATE.format(stamp=fmt(now() + timedelta(minutes=6))))
        self.assertNotEqual(0, done.returncode)
        self.assertIn("ahead of the clock", done.stdout + done.stderr)
        self.assertEqual("", self.git("log", "--oneline").stdout)

    def test_state_over_its_word_budget_is_not_committed(self) -> None:
        done = self.commit("STATE.md", STATE.format(stamp=fmt(now())) + ("word " * 720))
        self.assertNotEqual(0, done.returncode)
        self.assertIn("budget", done.stdout + done.stderr)

    def test_a_brief_with_a_future_header_is_not_committed(self) -> None:
        ahead = now() + timedelta(minutes=10)
        done = self.commit("lanes/a/BRIEF.md", f"**Brief {ahead:%H:%M} {ahead:%Y-%m-%d} for lane a: slice X**\n")
        self.assertNotEqual(0, done.returncode)

    def test_good_files_commit(self) -> None:
        self.assertEqual(0, self.commit("STATE.md", STATE.format(stamp=fmt(now()))).returncode)
        self.assertEqual(0, self.commit("LOG.md", f"{fmt(now())} | fine | p\n").returncode)

    def test_other_files_are_not_checked(self) -> None:
        self.assertEqual(0, self.commit("notes.md", f"{fmt(now() + timedelta(days=2))} planned\n").returncode)


def brief(at: datetime) -> str:
    return f"**Brief {at:%H:%M} {at:%Y-%m-%d} for lane a: slice X**\n\nbody\n"


class RestartGate(Case):
    """Lanes read their brief at restart, before any commit, so the restart refuses a brief stamped ahead of the clock."""

    def setUp(self) -> None:
        super().setUp()
        self.calls = self.root / "tmux-calls"
        self.stub = self.root / "tmux"
        self.stub.write_text(f'#!/bin/sh\necho "$@" >> "{self.calls}"\n')
        self.stub.chmod(0o755)
        self.brief = self.root / "lanes" / "a" / "BRIEF.md"
        self.brief.parent.mkdir(parents=True)
        self.prompt = self.root / "lane-restart-a.txt"
        self.prompt.write_text(f"You are lane a. Read your brief at {self.brief}, then build it.\n")
        self.log = self.root / "restart.log"

    def restart(self) -> subprocess.CompletedProcess:
        env = {**ENV, "TMUX_BIN": str(self.stub), "CLEAR_WAIT": "0", "START_WAIT": "0"}
        return subprocess.run(["bash", str(HERE / "restart_lane_if_idle.sh"), "s:LANE", str(self.prompt), str(self.log)],
                              capture_output=True, text=True, env=env)

    def test_a_brief_stamped_ahead_is_refused_before_the_pane_is_touched(self) -> None:
        self.brief.write_text(brief(now() + timedelta(minutes=15)))
        done = self.restart()
        self.assertEqual(5, done.returncode, done.stderr)
        self.assertIn("ahead of the clock", done.stderr)
        self.assertIn("NOT restarted", self.log.read_text())
        self.assertFalse(self.calls.exists(), "the pane was touched")

    def test_a_current_brief_restarts_the_lane(self) -> None:
        self.brief.write_text(brief(now()))
        done = self.restart()
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("paste-buffer", self.calls.read_text())


class WriteHook(Case):
    """The PostToolUse hook checks a stamp when the file is written, not only when it is committed."""

    def hook(self, path: Path) -> subprocess.CompletedProcess:
        event = json.dumps({"hook_event_name": "PostToolUse", "tool_name": "Write", "tool_input": {"file_path": str(path)}})
        return subprocess.run([sys.executable, "-I", str(HERE / "stamp_on_write.py")], input=event, capture_output=True, text=True, env=ENV)

    def test_a_brief_written_ahead_of_the_clock_is_reported(self) -> None:
        path = self.root / "lanes" / "b" / "BRIEF.md"
        path.parent.mkdir(parents=True)
        path.write_text(brief(now() + timedelta(minutes=15)))
        done = self.hook(path)
        self.assertEqual(2, done.returncode)
        self.assertIn("ahead of the clock", done.stderr)

    def test_a_brief_draft_and_a_log_are_checked_too(self) -> None:
        for name, text in (("brief-a-X.md", brief(now() + timedelta(minutes=5))), ("LOG.md", f"{fmt(now() + timedelta(minutes=5))} | x | p\n")):
            path = self.root / name
            path.write_text(text)
            with self.subTest(name=name):
                self.assertEqual(2, self.hook(path).returncode)

    def test_current_stamps_and_other_files_pass(self) -> None:
        good = self.root / "STATE.md"
        good.write_text(STATE.format(stamp=fmt(now())))
        other = self.root / "notes.md"
        other.write_text(f"{fmt(now() + timedelta(days=2))} | planned | p\n")
        for path in (good, other):
            with self.subTest(path=path.name):
                done = self.hook(path)
                self.assertEqual(0, done.returncode, done.stderr)


if __name__ == "__main__":
    unittest.main()
