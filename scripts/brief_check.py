#!/usr/bin/env python3
"""brief_check.py BRIEF [--slice ID] [--now "YYYY-MM-DD HH:MM"]

Read-only check of a lane brief, run before the restart. Standard library only.

FAIL (exit 1): no `**Brief TIME DATE for lane L: slice ID` first line; the ID differs from --slice; a stamp ahead
of the clock; no `Start:` or `Close:` naming the same ID; no owned paths.
WARN (exit 0): text a skill or the lane rules file now holds (each warning names where to point instead), and a
brief over 700 words. A result packet above the brief (a `# Result:` block, then a `---` line) is skipped.
Exit 2: bad arguments or an unreadable file.

The clock is the time now in KIT_TZ, the same as stamp.sh. --now or BRIEF_CHECK_NOW ("YYYY-MM-DD HH:MM") fixes it
for tests. The stamp rule is ctxbudget.stamps, the one the stamp hook uses; it is imported, not copied.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime
import io
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

MAX_WORDS = 700
HEADER = re.compile(r"^\**Brief (?:\d\d:\d\d \d{4}-\d\d-\d\d|\d{4}-\d\d-\d\d \d\d:\d\d) for lane (\S+): slice ([^\s,:*]+)")
RULES = "lanes/LANE-RULES.md (the project's lane rules file)"
HELD = [  # (pattern, where to point instead)
    (r"prlimit --as", "the run-tests skill"),
    (r"systemd-run", "the run-tests skill"),
    (r"noise only", "the judge-failures skill"),
    (r"git merge --no-ff", "the join-branches skill"),
    (r"owner_page\.py --check", "the owner-pages skill"),
    (r"\bsystemctl\b", RULES),
    (r"\bgit tag\b", RULES),
    (r"\bgit stash\b", RULES),
    (r"\bgit worktree\b", RULES),
    (r"\bgit push\b", RULES),
    (r"127\.0\.0\.1:\d+", RULES),   # a local live-service address pinned in a brief
    (r"\bheredocs?\b", RULES),
    (r"\bsed -i\b", RULES),
    (r"python -c", RULES),
    (r"git commit -F", RULES),
    (r"lane_rm\.sh", RULES),
]


def body_of(text: str) -> str:
    """The brief without a result packet above it."""
    lines = text.split("\n")
    first = next((i for i, ln in enumerate(lines) if ln.strip()), None)
    if first is not None and lines[first].startswith("<!--"):   # the template's leading comment
        for i in range(first, len(lines)):
            if "-->" in lines[i]:
                return "\n".join(lines[i + 1:])
    if first is None or not lines[first].startswith("# Result"):
        return text
    for i in range(first, len(lines)):
        if lines[i].strip() == "---" or HEADER.match(lines[i]):
            return "\n".join(lines[i + 1:] if lines[i].strip() == "---" else lines[i:])
    return text


def clock(now_text: str | None) -> datetime.datetime:
    if now_text:
        return datetime.datetime.strptime(now_text, "%Y-%m-%d %H:%M")
    import ctxbudget
    return ctxbudget.now_kit()


def stamp_errors(body: str, now: datetime.datetime) -> list[str]:
    import ctxbudget
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "BRIEF.md"
        path.write_text(body, encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            ctxbudget.stamps([path], now=now)
    return [ln[5:].replace(str(path), "brief") for ln in out.getvalue().splitlines() if ln.startswith("FAIL ")]


def check(text: str, slice_id: str | None, now: datetime.datetime):
    body = body_of(text)
    fails: list[str] = []
    warns: list[str] = []
    lines = [ln for ln in body.split("\n") if ln.strip()]
    m = HEADER.match(lines[0]) if lines else None
    brief_id = m.group(2) if m else None
    if not m:
        fails.append("first line is not `**Brief TIME DATE for lane L: slice ID`")
    elif slice_id and brief_id != slice_id:
        fails.append(f"first line names {brief_id}, not {slice_id}")
    fails += stamp_errors(body, now)
    want = slice_id or brief_id
    if want:
        for word in ("Start", "Close"):
            if not re.search(rf"\*{{0,2}}{word}:\*{{0,2}}[^\n*]*?\b{re.escape(want)}\b", body):
                fails.append(f"no {word} line naming {want}")
    if not re.search(r"owned paths?|^\s*[-*]?\s*Files:", body, re.I | re.M):
        fails.append("no owned paths: name them (`Owned paths: ...`)")
    found: dict[str, list[str]] = {}
    for pattern, pointer in HELD:
        if re.search(pattern, body):
            found.setdefault(pointer, []).append(pattern.replace(chr(92) + "d+", "PORT").replace(chr(92) + "b", "").replace(chr(92), "").replace("s?", ""))
    for pointer, names in found.items():
        warns.append(", ".join(f"`{n}`" for n in names) + f" held by {pointer}: point there instead of restating it")
    count = len(body.split())
    if count > MAX_WORDS:
        warns.append(f"{count} words, over {MAX_WORDS}: say only what is new for this slice")
    return fails, warns, count


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Check a lane brief before the restart (read-only).")
    ap.add_argument("brief")
    ap.add_argument("--slice", dest="slice_id", help="the slice id the restart prompt names")
    ap.add_argument("--now", default=os.environ.get("BRIEF_CHECK_NOW"),
                    help='fix the clock, "YYYY-MM-DD HH:MM" (or set BRIEF_CHECK_NOW); default is the time now in KIT_TZ')
    try:
        o = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    try:
        text = Path(o.brief).read_text(encoding="utf-8")
        now = clock(o.now)
    except (OSError, ValueError) as e:
        print(f"brief_check: {e}", file=sys.stderr)
        return 2
    fails, warns, count = check(text, o.slice_id, now)
    for f in fails:
        print("FAIL", f)
    for w in warns:
        print("WARN", w)
    print("OK" if not fails else f"{len(fails)} problem(s)", f"({count} words, {len(warns)} warning(s))")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
