#!/usr/bin/env python3
"""PostToolUse hook for Write and Edit: when the file written is STATE.md, LOG.md, a lane's BRIEF.md or a brief draft
(brief-*.md, lane-*-BRIEF-*.md), run `ctxbudget.py stamps` on it. A stamp ahead of the clock exits 2, which shows the
reason to the agent that wrote it. Any other file, or an event it cannot read, exits 0. Standard library only.

Why: on 2026-12-22 brief headers stamped 15:20 were written at 15:05 and lanes read them. The stamp check ran only
in the planning pre-commit hook, and a lane reads its brief before anything is committed.
"""
from __future__ import annotations

import fnmatch
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAMES = ("STATE.md", "LOG.md", "BRIEF.md", "brief-*.md", "lane-*-BRIEF-*.md")


def main() -> int:
    try:
        event = json.load(sys.stdin)
        path = Path(event["tool_input"]["file_path"])
    except (ValueError, KeyError, TypeError):
        return 0
    if not path.is_file() or not any(fnmatch.fnmatchcase(path.name, n) for n in NAMES):
        return 0
    done = subprocess.run([sys.executable, str(HERE / "ctxbudget.py"), "stamps", str(path)], capture_output=True, text=True)
    if done.returncode == 0:
        return 0
    sys.stderr.write((done.stdout + done.stderr).strip() + "\nFix the stamp now: lanes read briefs before any commit.\n")
    return 2


if __name__ == "__main__":
    sys.exit(main())
