#!/usr/bin/env python3
"""context_meter.py - Claude Code status line: shows how full the context is and records it.

Reads the status-line JSON on stdin, prints one line ("ctx 43% (172K) | Opus"), and writes the
whole-number share to KIT_METER_DIR/SESSION_ID (default $LANE_ROOT/meter, LANE_ROOT default
/tmp/agent-lanes), where tools/context_reset_hook.py reads it. Hooks do not receive the context
share; the status line does.

Install, in Claude Code settings:
  "statusLine": {"type": "command", "command": "python3 -I /ABS/PATH/tools/context_meter.py"}

Why: a coordinator that nothing measures runs past its restart point into compaction.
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
        current = window.get("current_usage") or {}
        tokens = sum(current.get(key) or 0 for key in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")) if isinstance(current, dict) else 0
        model = (data.get("model") or {}).get("display_name") or ""
    except (ValueError, AttributeError, TypeError):
        print("ctx --")
        return 0
    # The share is of the auto-compact window, not of context_window_size (the model's whole window), so show the tokens in use.
    size_text = f" ({round(tokens / 1000)}K)" if isinstance(tokens, (int, float)) and tokens else ""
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
