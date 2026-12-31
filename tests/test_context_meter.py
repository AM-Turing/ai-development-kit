#!/usr/bin/env python3
"""Tests for the coordinator's automatic reset: tools/context_meter.py (status line),
tools/context_reset_hook.py (after each tool call) and tools/coord_reset.sh (the gated reset).
Standard library only.

Run:  python3 -m unittest tests.test_context_meter -v
Why: on 2026-12-22 the coordinator ran past its restart point to compaction, because no tool
measured its context and the rule lived only in a decision. Now the status line records the
share, the hook tells the coordinator when to reset, and the reset refuses a stale handoff.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parents[1] / "scripts"
TZ = os.environ.get("KIT_TZ", "America/New_York")
PANE = "%91"


def stamp(minutes_ago: int = 0) -> str:
    t = datetime.now(ZoneInfo(TZ)).replace(tzinfo=None) - timedelta(minutes=minutes_ago)
    return t.strftime("%Y-%m-%d %H:%M")


STATE = ("# Coordinator state\nUpdated: {stamp} (session 1)\n\n## Now\n- x\n\n## Waiting on the owner\n- x\n\n"
         "## Lanes\n| a |\n\n## Next actions\n1. x\n\n## Pointers\n- x\n")
PROMPT = "You are the coordinator. Step 1. Read STATE.md.\n"


class Case(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.meter = self.root / "meter"
        self.env = {**os.environ, "KIT_TZ": TZ, "KIT_METER_DIR": str(self.meter), "TMUX_PANE": PANE}
        self.env.pop("KIT_COORDINATOR_PANE", None)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_py(self, script: str, payload, *args: str, env=None) -> subprocess.CompletedProcess:
        data = payload if isinstance(payload, str) else json.dumps(payload)
        return subprocess.run([sys.executable, "-I", str(HERE / script), *args], input=data,
                              capture_output=True, text=True, env=env or self.env)


class Meter(Case):
    def status(self, pct, session="s1"):
        return self.run_py("context_meter.py", {"session_id": session, "model": {"display_name": "Opus"},
                                                "context_window": {"used_percentage": pct, "context_window_size": 400000}})

    def test_records_the_share_and_shows_it(self) -> None:
        done = self.status(42.6)
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("43%", done.stdout)
        self.assertEqual("43", (self.meter / "s1").read_text().strip())

    def test_shows_the_tokens_in_use_not_the_model_window(self) -> None:
        # The share is of the auto-compact window, so "of 1000K" (the model's whole window) made 44% read as 440K when 172K was in use.
        done = self.run_py("context_meter.py", {"session_id": "s2", "model": {"display_name": "Opus"},
                                                "context_window": {"used_percentage": 44, "context_window_size": 1000000,
                                                                   "current_usage": {"input_tokens": 2, "cache_creation_input_tokens": 10755, "cache_read_input_tokens": 161584}}})
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("44%", done.stdout)
        self.assertIn("172K", done.stdout)
        self.assertNotIn("1000K", done.stdout)
        self.assertEqual("44", (self.meter / "s2").read_text().strip())

    def test_odd_usage_figures_do_not_crash_the_meter(self) -> None:
        for usage in ({"input_tokens": "many"}, ["x"], "x", 5, {"input_tokens": None}):
            with self.subTest(usage=usage):
                done = self.run_py("context_meter.py", {"session_id": "s3", "context_window": {"used_percentage": 10, "current_usage": usage}})
                self.assertEqual(0, done.returncode, done.stderr)
                self.assertNotIn("Traceback", done.stderr)
                self.assertTrue(done.stdout.startswith("ctx"), done.stdout)

    def test_no_share_yet_shows_dashes_and_records_nothing(self) -> None:
        done = self.status(None)
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("--", done.stdout)
        self.assertFalse((self.meter / "s1").exists())

    def test_bad_input_never_breaks_the_status_line(self) -> None:
        done = self.run_py("context_meter.py", "not json")
        self.assertEqual(0, done.returncode)
        self.assertNotEqual("", done.stdout.strip())

    def test_a_session_id_cannot_leave_the_meter_folder(self) -> None:
        self.status(60, session="../escape")
        self.assertFalse((self.root / "escape").exists())


class Hook(Case):
    def share(self, pct: int, session: str = "s1", age_seconds: int = 0) -> None:
        self.meter.mkdir(exist_ok=True)
        f = self.meter / session
        f.write_text(f"{pct}\n")
        if age_seconds:
            old = time.time() - age_seconds
            os.utime(f, (old, old))

    def hook(self, *args: str, session: str = "s1") -> subprocess.CompletedProcess:
        return self.run_py("context_reset_hook.py", {"session_id": session, "hook_event_name": "PostToolUse",
                                                     "tool_name": "Bash"}, "--coordinator-pane", PANE, *args)

    def told(self, done: subprocess.CompletedProcess) -> str:
        self.assertEqual(0, done.returncode, done.stderr)
        if not done.stdout.strip():
            return ""
        out = json.loads(done.stdout)
        self.assertEqual("PostToolUse", out["hookSpecificOutput"]["hookEventName"])
        return out["hookSpecificOutput"]["additionalContext"]

    def test_below_the_line_says_nothing(self) -> None:
        self.share(49)
        self.assertEqual("", self.told(self.hook()))

    def test_at_the_line_tells_the_coordinator_to_hand_off_then_reset(self) -> None:
        self.share(50)
        text = self.told(self.hook())
        for words in ("50%", "STATE.md", "LOG.md", "coord_reset.sh", "commit"):
            self.assertIn(words, text)

    def test_the_line_is_set_by_at(self) -> None:
        self.share(35)
        self.assertNotEqual("", self.told(self.hook("--at", "30")))

    def test_other_panes_are_left_alone(self) -> None:
        self.share(90)
        env = {**self.env, "TMUX_PANE": "%7"}
        done = self.run_py("context_reset_hook.py", {"session_id": "s1"}, "--coordinator-pane", PANE, env=env)
        self.assertEqual("", done.stdout.strip())
        env.pop("TMUX_PANE")
        done = self.run_py("context_reset_hook.py", {"session_id": "s1"}, "--coordinator-pane", PANE, env=env)
        self.assertEqual("", done.stdout.strip())

    def test_the_pane_can_come_from_the_environment(self) -> None:
        self.share(60)
        env = {**self.env, "KIT_COORDINATOR_PANE": PANE}
        done = self.run_py("context_reset_hook.py", {"session_id": "s1"}, env=env)
        self.assertIn("coord_reset.sh", done.stdout)
        # D-175: without the coordinator's pane, a session that is none of the listed lanes is left alone
        # (a kit with no lanes at all is one session: SingleSession below).
        env.pop("KIT_COORDINATOR_PANE")
        conf = self.root / "lanes.conf"
        conf.write_text("a  %92  claude  opus  high  lanes/a/BRIEF.md  ../lane-a\n")
        self.share(60, session="s2")
        done = self.run_py("context_reset_hook.py", {"session_id": "s2"}, "--lanes-conf", str(conf), env=env)
        self.assertEqual((0, ""), (done.returncode, done.stdout.strip()))

    def test_repeats_every_fifth_call_not_every_call(self) -> None:
        self.share(55)
        said = [bool(self.told(self.hook())) for _ in range(6)]
        self.assertEqual([True, False, False, False, False, True], said)

    def test_quiet_once_the_reset_is_armed(self) -> None:
        self.share(70)
        (self.meter / "reset.armed").write_text("armed\n")
        self.assertEqual("", self.told(self.hook()))

    def test_a_stale_reading_is_ignored(self) -> None:
        self.share(80, age_seconds=3600)
        self.assertEqual("", self.told(self.hook()))

    def test_bad_input_is_ignored(self) -> None:
        done = self.run_py("context_reset_hook.py", "{", "--coordinator-pane", PANE)
        self.assertEqual(0, done.returncode)
        self.assertEqual("", done.stdout.strip())


class LaneHook(Hook):
    """D-175 (owner, 2026-12-23): lanes hand off at the coordinator's line too, so they never reach compaction."""
    LANE_PANE = "%92"

    def lane(self, pct: int, pane: str = LANE_PANE) -> str:
        conf = self.root / "lanes.conf"
        conf.write_text("# lane pane tool model effort brief worktree\n"
                        f"a  {self.LANE_PANE}  claude  opus  high  lanes/a/BRIEF.md  ../lane-a\n"
                        "b  %93  claude  sonnet  medium  lanes/b/BRIEF.md  ../lane-b\n")
        self.share(pct)
        env = {**self.env, "TMUX_PANE": pane}
        return self.told(self.run_py("context_reset_hook.py", {"session_id": "s1"}, "--coordinator-pane", PANE,
                                     "--lanes-conf", str(conf), "--at", "75", env=env))

    def test_a_lane_at_the_line_is_told_to_close_unfinished_with_a_handoff(self) -> None:
        text = self.lane(75)
        for words in ("75%", "lane_close.sh a ", "UNFINISHED", "handoff", "commit"):
            self.assertIn(words, text)
        self.assertNotIn("coord_reset.sh", text)

    def test_a_lane_below_the_line_says_nothing(self) -> None:
        self.assertEqual("", self.lane(74))

    def test_the_coordinators_armed_reset_does_not_quiet_a_lane(self) -> None:
        self.meter.mkdir(exist_ok=True)
        (self.meter / "reset.armed").write_text("armed\n")
        self.assertIn("UNFINISHED", self.lane(80))

    def test_a_pane_that_is_no_lane_is_left_alone(self) -> None:
        self.assertEqual("", self.lane(90, pane="%7"))


class SingleSession(Hook):
    """D-175: with no coordinator pane and no lanes, the kit runs one session, and the line applies to it."""

    def single(self, pct: int, conf_text: str = "# no lanes\n", tmux_pane: str | None = None, session: str = "s1") -> str:
        conf = self.root / "lanes.conf"
        conf.write_text(conf_text)
        self.share(pct, session=session)
        env = {k: v for k, v in self.env.items() if k != "TMUX_PANE"}
        if tmux_pane:
            env["TMUX_PANE"] = tmux_pane
        return self.told(self.run_py("context_reset_hook.py", {"session_id": session}, "--lanes-conf", str(conf),
                                     "--at", "75", env=env))

    def test_one_session_at_the_line_is_told_to_hand_off_in_or_out_of_tmux(self) -> None:
        for session, pane in (("out-of-tmux", None), ("in-tmux", "%5")):
            text = self.single(75, tmux_pane=pane, session=session)
            for words in ("75%", "commit", "STATE.md", "/clear"):
                self.assertIn(words, text)

    def test_one_session_below_the_line_says_nothing(self) -> None:
        self.assertEqual("", self.single(74))

    def test_with_lanes_listed_a_session_that_is_none_of_them_is_left_alone(self) -> None:
        self.assertEqual("", self.single(90, "a  %92  claude  opus  high  lanes/a/BRIEF.md  ../lane-a\n", "%5"))


class Reset(Case):
    def setUp(self) -> None:
        super().setUp()
        self.repo = self.root / "planning"
        (self.repo / "tools").mkdir(parents=True)
        (self.repo / "prompts").mkdir()
        for name in ("ctxbudget.py", "coord_reset.sh"):
            (self.repo / "tools" / name).write_bytes((HERE / name).read_bytes())
            (self.repo / "tools" / name).chmod(0o755)
        (self.repo / "prompts" / "coordinator-restart.txt").write_text(PROMPT)
        (self.repo / "LOG.md").write_text(f"{stamp(1)} | x | p\n")
        self.genv = {**self.env, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                     "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid", "KIT_RESET_DRY": "1"}
        for args in (("init", "-q", "-b", "main"), ("config", "commit.gpgsign", "false")):
            self.git(*args)

    def git(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(self.repo), *args], capture_output=True, text=True, env=self.genv)

    def state(self, minutes_ago: int, commit: bool = True) -> None:
        (self.repo / "STATE.md").write_text(STATE.format(stamp=stamp(minutes_ago)))
        if commit:
            self.git("add", "-A")
            self.git("commit", "-q", "-m", f"state {minutes_ago}")

    def reset(self) -> subprocess.CompletedProcess:
        return subprocess.run([str(self.repo / "tools" / "coord_reset.sh")], cwd=self.repo,
                              capture_output=True, text=True, env=self.genv)

    def test_a_current_committed_handoff_arms_the_reset(self) -> None:
        self.state(2)
        done = self.reset()
        self.assertEqual(0, done.returncode, done.stdout + done.stderr)
        self.assertIn("send_when_idle.sh", done.stdout)
        self.assertIn(PANE, done.stdout)
        self.assertIn("coordinator-restart.txt", done.stdout)
        self.assertTrue((self.meter / "reset.armed").exists())

    def test_an_old_updated_line_is_refused(self) -> None:
        self.state(45)
        done = self.reset()
        self.assertEqual(1, done.returncode)
        self.assertIn("Updated", done.stdout + done.stderr)
        self.assertFalse((self.meter / "reset.armed").exists())

    def test_an_uncommitted_handoff_is_refused(self) -> None:
        self.state(2)
        (self.repo / "LOG.md").write_text(f"{stamp(1)} | x | p\n{stamp(0)} | y | p\n")
        done = self.reset()
        self.assertEqual(1, done.returncode)
        self.assertIn("commit", done.stdout + done.stderr)

    def test_a_state_over_budget_is_refused(self) -> None:
        (self.repo / "STATE.md").write_text(STATE.format(stamp=stamp(1)) + "word " * 720)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "big")
        self.assertEqual(1, self.reset().returncode)

    def test_no_pane_is_refused(self) -> None:
        self.state(2)
        self.genv.pop("TMUX_PANE")
        done = self.reset()
        self.assertEqual(1, done.returncode)
        self.assertIn("pane", done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
