#!/usr/bin/env python3
"""context_meter.py - Claude Code status line: shows how full the context is and records it.

Reads the status-line JSON on stdin, prints one line ("ctx 43% of 400K | Opus"), and writes the
whole-number share to KIT_METER_DIR/SESSION_ID (default $LANE_ROOT/meter, LANE_ROOT default
/tmp/agent-lanes), where tools/context_reset_hook.py reads it. Hooks do not receive the context
share; the status line does.

Install, in Claude Code settings:
  "statusLine": {"type": "command", "command": "python3 -I /ABS/PATH/tools/context_meter.py"}

Why: on 2026-12-22 the coordinator ran past its restart point to compaction; no tool measured it.
Never fails: a status line that errors shows nothing, so bad input prints "ctx --" and exits 0.
Standard library only.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path


def meter_dir() -> Path:
    return Path(os.environ.get("KIT_METER_DIR") or Path(os.environ.get("LANE_ROOT", "/tmp/agent-lanes")) / "meter")


def record(session: str, pct: int) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", session):
        return
    d = meter_dir()
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / f".{session}.tmp"
    tmp.write_text(f"{pct}\n")
    tmp.replace(d / session)


def main() -> int:
    try:
        data = json.loads(sys.stdin.read() or "{}")
        window = data.get("context_window") or {}
        used = window.get("used_percentage")
        size = window.get("context_window_size")
        model = (data.get("model") or {}).get("display_name") or ""
    except (ValueError, AttributeError):
        print("ctx --")
        return 0
    size_text = f" of {round(size / 1000)}K" if isinstance(size, (int, float)) and size else ""
    if not isinstance(used, (int, float)):
        print(f"ctx --{size_text}" + (f" | {model}" if model else ""))
        return 0
    pct = int(round(used))
    try:
        record(str(data.get("session_id") or ""), pct)
    except OSError:
        pass
    print(f"ctx {pct}%{size_text}" + (f" | {model}" if model else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
