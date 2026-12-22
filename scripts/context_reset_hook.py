#!/usr/bin/env python3
"""context_reset_hook.py [--coordinator-pane PANE] [--at 50] - Claude Code PostToolUse hook.
PANE defaults to KIT_COORDINATOR_PANE; with neither, the hook does nothing.

In the coordinator's tmux pane only, once the context share recorded by tools/context_meter.py
reaches --at percent (default 50, or KIT_RESET_PCT), it tells the coordinator to finish the
current step, update and commit the handoff, and run tools/coord_reset.sh, which refuses a stale
handoff and then clears and restarts the session when it is idle. It says so on the first call
over the line and every fifth call after, and stays quiet once the reset is armed
(KIT_METER_DIR/reset.armed) or when the reading is over 15 minutes old.
Other panes and sessions outside tmux are left alone. Never blocks a tool call; exits 0.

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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--coordinator-pane", default=os.environ.get("KIT_COORDINATOR_PANE", ""))
    ap.add_argument("--at", type=int, default=int(os.environ.get("KIT_RESET_PCT", "50")))
    o = ap.parse_args(argv)
    here = os.environ.get("TMUX_PANE", "")
    if not here or not o.coordinator_pane or here != pane_id(o.coordinator_pane):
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
    if pct < o.at or (d / "reset.armed").exists():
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
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
