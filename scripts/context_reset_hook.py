#!/usr/bin/env python3
"""context_reset_hook.py [--coordinator-pane PANE] [--lanes-conf FILE] [--at 50] - Claude Code PostToolUse hook.
PANE defaults to KIT_COORDINATOR_PANE. FILE defaults to KIT_LANES_CONF, then ../lanes/lanes.conf beside this tool.

Once the context share recorded by tools/context_meter.py reaches --at percent (default 50, or
KIT_RESET_PCT), the session is told to hand off. Which text it gets depends on where it runs (D-175):
- the coordinator's tmux pane: finish the step, update and commit the handoff, and run
  tools/coord_reset.sh, which refuses a stale handoff and then clears and restarts the session when idle.
  Quiet once the reset is armed (KIT_METER_DIR/reset.armed).
- a lane's pane from lanes.conf: finish the step, commit, close UNFINISHED with a handoff packet, stop.
- no coordinator pane and no lanes listed (the kit runs one session): that session, in tmux or not,
  hands off and asks the person to clear and resume.
Any other session is left alone: the hook is installed for the user, so it runs in every project.
It says so on the first call over the line and every fifth call after, and is quiet when the reading
is over 15 minutes old. Never blocks a tool call; exits 0.

PANE is a tmux pane id (%23) or target (session:window); it is compared with $TMUX_PANE.
Install, in Claude Code settings:
  "hooks": {"PostToolUse": [{"hooks": [{"type": "command",
    "command": "python3 -I /ABS/PATH/tools/context_reset_hook.py --coordinator-pane SESSION:WINDOW"}]}]}

Why: on 2026-12-22 the coordinator ran past its restart point to compaction; the rule lived in
a decision and nothing measured it. Standard library only.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

STALE_SECONDS = 15 * 60
EVERY = 5


def meter_dir() -> Path:
    return Path(os.environ.get("KIT_METER_DIR") or Path(os.environ.get("LANE_ROOT", "/tmp/agent-lanes")) / "meter")


def pane_id(target: str) -> str:
    if target.startswith("%"):
        return target
    try:
        out = subprocess.run([os.environ.get("TMUX_BIN", "tmux"), "display-message", "-p", "-t", target, "#{pane_id}"],
                             capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return ""
    return out.stdout.strip() if out.returncode == 0 else ""


def lanes(conf: str) -> list[tuple[str, str]]:
    """(lane, tmux pane) for each lane line of lanes.conf; none when the file is missing."""
    try:
        lines = Path(conf).read_text().splitlines()
    except OSError:
        return []
    rows = [line.split() for line in lines]
    return [(f[0], f[1]) for f in rows if len(f) >= 2 and re.fullmatch(r"[a-z0-9]{1,8}", f[0])]


def role(coordinator: str, conf: str, here: str) -> str:
    """'coordinator', 'lane:NAME', 'single' or '' (leave this session alone)."""
    if here and coordinator and here == pane_id(coordinator):
        return "coordinator"
    listed = lanes(conf)
    for lane, pane in listed:
        if here and pane_id(pane) == here:
            return f"lane:{lane}"
    return "single" if not coordinator and not listed else ""


SINGLE_TEXT = ("Context is at {pct}% (hand-off at {at}%). Finish the step you are on and start nothing new. Commit your "
               "work, then write the handoff: STATE.md (Updated from tools/stamp.sh, under its word budget) and LOG.md "
               "lines with tools/log_line.sh, committed. Then end your turn and tell the person: context is at {pct}%; "
               "run /clear and paste the restart prompt (prompts/coordinator-restart.txt).")


def lane_text(lane: str, pct: int, at: int) -> str:
    close = Path(__file__).resolve().parent / "lane_close.sh"
    return (f"Context is at {pct}% (hand-off at {at}%, owner rule D-175). Finish the step you are on and start nothing "
            f"new. Commit your work with git commit -F, then run {close} {lane} SLICE UNFINISHED and put a handoff "
            "packet at the top of your brief: tip and commits, what is done with its test counts, what is left, and "
            "the exact next step. Then stop and wait; the coordinator relaunches this lane fresh on the same branch.")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--coordinator-pane", default=os.environ.get("KIT_COORDINATOR_PANE", ""))
    ap.add_argument("--lanes-conf", default=os.environ.get("KIT_LANES_CONF")
                    or str(Path(__file__).resolve().parent.parent / "lanes" / "lanes.conf"))
    ap.add_argument("--at", type=int, default=int(os.environ.get("KIT_RESET_PCT", "50")))
    o = ap.parse_args(argv)
    who = role(o.coordinator_pane, o.lanes_conf, os.environ.get("TMUX_PANE", ""))
    if not who:
        return 0
    try:
        session = str(json.loads(sys.stdin.read() or "{}").get("session_id") or "")
    except (ValueError, AttributeError):
        return 0
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", session):
        return 0
    d = meter_dir()
    reading = d / session
    try:
        if time.time() - reading.stat().st_mtime > STALE_SECONDS:
            return 0
        pct = int(reading.read_text().strip())
    except (OSError, ValueError):
        return 0
    if pct < o.at or (who == "coordinator" and (d / "reset.armed").exists()):
        return 0
    count_file = d / f".{session}.calls"
    try:
        calls = int(count_file.read_text().strip()) + 1
    except (OSError, ValueError):
        calls = 1
    try:
        count_file.write_text(f"{calls}\n")
    except OSError:
        pass
    if (calls - 1) % EVERY:
        return 0
    text = (f"Context is at {pct}% (reset at {o.at}%). Finish the step you are on, start nothing new, then hand off: "
            "rewrite STATE.md (Updated from tools/stamp.sh, under its word budget), add LOG.md lines with "
            "tools/log_line.sh, commit both, and run tools/coord_reset.sh from the planning repository. It refuses a "
            "stale or uncommitted handoff; once it prints ARMED, end your turn. It clears this session when idle "
            "and pastes the restart prompt.")
    if who.startswith("lane:"):
        text = lane_text(who[5:], pct, o.at)
    elif who == "single":
        text = SINGLE_TEXT.format(pct=pct, at=o.at)
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
