#!/usr/bin/env python3
"""session_tokens.py - tokens the agent sessions in one folder used since a given time.

usage: session_tokens.py DIR --since "YYYY-MM-DDTHH:MM" [--line | --json]
Read-only. DIR is a worktree or repository; sessions started in it or below it count. --since is
in KIT_TZ (default America/New_York). Standard library only.

It reads the session logs the tools already keep on disk:
    Claude Code  $CLAUDE_CONFIG_DIR/projects/**/*.jsonl (default ~/.claude): the usage on each
                 assistant message, counted once per message
    Codex CLI    $CODEX_HOME/sessions/**/rollout-*.jsonl (default ~/.codex): the running total in
                 its token_count events
Gemini CLI keeps no usage log on disk that this script reads, so Gemini sessions count as zero.

Output: in (new input), cached (input read from the prompt cache, billed far lower), out (output,
reasoning included). --line prints "tokens_in=N tokens_cached=N tokens_out=N" for lane_close.sh.
Both log formats are internal to the tools and can change. If a session clearly ran and this prints
zeros, the format moved: fix the reader here.

Why: cost per slice was invisible. A model that writes three times the tokens for the same slice
costs three times as much, and nobody sees it until the bill. lane_close.sh adds these numbers to
the close line and morning_report.py sums them per lane.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo(os.environ.get("KIT_TZ", "America/New_York"))
except Exception:  # pragma: no cover
    TZ = timezone.utc


def parse_time(text: str) -> datetime | None:
    """An ISO time from a log line, as UTC. Logs write UTC with a Z."""
    try:
        t = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def inside(cwd: str | None, root: str) -> bool:
    if not cwd:
        return False
    cwd = os.path.realpath(cwd)
    return cwd == root or cwd.startswith(root + os.sep)


def lines(path: str):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                try:
                    yield json.loads(raw)
                except ValueError:
                    continue
    except OSError:
        return


def recent(pattern: str, since: datetime) -> list[str]:
    cutoff = since.timestamp()
    return [p for p in glob.glob(pattern, recursive=True) if os.path.getmtime(p) >= cutoff]


def claude(root: str, since: datetime, home: str) -> dict:
    total = {"in": 0, "cached": 0, "out": 0}
    seen = set()
    for path in recent(os.path.join(home, "projects", "**", "*.jsonl"), since):
        for row in lines(path):
            if not isinstance(row, dict) or row.get("type") != "assistant":
                continue
            when = parse_time(row.get("timestamp"))
            if when is None or when < since or not inside(row.get("cwd"), root):
                continue
            msg = row.get("message") or {}
            usage = msg.get("usage") or {}
            # One reply is written as several lines (one per content block) carrying the same usage.
            key = (msg.get("id"), row.get("requestId"))
            if key != (None, None):
                if key in seen:
                    continue
                seen.add(key)
            total["in"] += int(usage.get("input_tokens") or 0) + int(usage.get("cache_creation_input_tokens") or 0)
            total["cached"] += int(usage.get("cache_read_input_tokens") or 0)
            total["out"] += int(usage.get("output_tokens") or 0)
    return total


def codex(root: str, since: datetime, home: str) -> dict:
    total = {"in": 0, "cached": 0, "out": 0}
    for path in recent(os.path.join(home, "sessions", "**", "rollout-*.jsonl"), since):
        cwd, before, last = None, None, None
        for row in lines(path):
            if not isinstance(row, dict):
                continue
            payload = row.get("payload") or {}
            if row.get("type") == "session_meta":
                cwd = payload.get("cwd")
            if row.get("type") != "event_msg" or payload.get("type") != "token_count":
                continue
            usage = (payload.get("info") or {}).get("total_token_usage")
            when = parse_time(row.get("timestamp"))
            if not usage or when is None:
                continue
            if when < since:
                before = usage
            else:
                last = usage
        if last is None or not inside(cwd, root):
            continue
        base = before or {}

        def delta(key, last=last, base=base):
            return max(0, int(last.get(key) or 0) - int(base.get(key) or 0))

        cached = delta("cached_input_tokens")
        total["in"] += max(0, delta("input_tokens") - cached)  # Codex input includes the cached part
        total["cached"] += cached
        total["out"] += delta("output_tokens")
    return total


def count(root: str, since: datetime, claude_home: str | None = None, codex_home: str | None = None) -> dict:
    root = os.path.realpath(root)
    claude_home = claude_home or os.environ.get("CLAUDE_CONFIG_DIR") or str(Path.home() / ".claude")
    codex_home = codex_home or os.environ.get("CODEX_HOME") or str(Path.home() / ".codex")
    a, b = claude(root, since, claude_home), codex(root, since, codex_home)
    return {k: a[k] + b[k] for k in a}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dir")
    ap.add_argument("--since", required=True, help="YYYY-MM-DDTHH:MM in KIT_TZ")
    out = ap.add_mutually_exclusive_group()
    out.add_argument("--line", action="store_true")
    out.add_argument("--json", action="store_true")
    o = ap.parse_args(argv)
    try:
        since = datetime.strptime(o.since.replace(" ", "T"), "%Y-%m-%dT%H:%M").replace(tzinfo=TZ)
    except ValueError:
        print("--since must look like 2026-12-22T09:30", file=sys.stderr)
        return 2
    t = count(o.dir, since.astimezone(timezone.utc))
    if o.line:
        print(f"tokens_in={t['in']} tokens_cached={t['cached']} tokens_out={t['out']}")
    elif o.json:
        print(json.dumps(t))
    else:
        print(f"in {t['in']:,}  cached {t['cached']:,}  out {t['out']:,}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
