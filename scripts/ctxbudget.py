#!/usr/bin/env python3
"""ctxbudget.py - keep the files every agent session reads small, fresh and honest.

Why: on a previous project, the handoff file grew to 889 KB and the restart prompt to 12.9 KB.
Every restart paid to re-read it, and stale counters in the prompt contradicted the files.
A word budget checked by a script holds; a budget written as a sentence does not.

Subcommands
  check   STATE [--max-words 700] [--max-line-words 60] [--max-age-hours 24] [--require "## X" ...]
          Exit 1 when the state file breaks its budget, misses a section or is stale.
  prompt  FILE [--max-words 300] [--state STATE] [--id-prefix D-]
          Lint a restart prompt: word budget, no apostrophes (they break single-quoted shell),
          and no "newer than D-N" floor that lags the newest decision id named in STATE.
  words   FILE [--max-words N]
          Count words; with --max-words, exit 1 when over (use it on AGENTS.md, CLAUDE.md, briefs).
  measure FILE
          Size facts about any file: bytes, words, lines, longest line.
  compact LOG ARCHIVE_DIR [--keep-days 14]
          Move log lines dated older than N days ("YYYY-MM-DD ..." at line start) into
          ARCHIVE_DIR/LOG-YYYY-MM.md. Never deletes text; undated lines stay put.

Standard library only.
"""
import argparse
import datetime
import re
import sys
from pathlib import Path

DEFAULT_REQUIRED = ["## Now", "## Waiting on the owner", "## Next actions", "## Pointers"]
UPDATED = re.compile(r"^Updated: (\d{4}-\d\d-\d\d \d\d:\d\d)", re.M)
DATED = re.compile(r"^(\d{4})-(\d\d)-(\d\d)\b")


WORD = re.compile(r"\w")
LIST_NUMBER = re.compile(r"\d+[.)]")


def words(s: str) -> int:
    """Count real words: pieces with at least one letter or digit. Markdown table pipes, rules
    (---), bullets (-), list numbers (1.) and dashes are not words."""
    return sum(1 for piece in s.split() if WORD.search(piece) and not LIST_NUMBER.fullmatch(piece))


def read(path) -> str:
    return Path(path).read_text(encoding="utf-8")


def report(errs, total_words) -> int:
    for e in errs:
        print("FAIL", e)
    print("OK" if not errs else f"{len(errs)} problem(s)", f"({total_words} words)")
    return 1 if errs else 0


def check(path, max_words, max_line_words, max_age_hours, required, now=None) -> int:
    t = read(path)
    errs = []
    if words(t) > max_words:
        errs.append(f"{words(t)} words > budget {max_words}: move detail to the log or archive")
    for i, line in enumerate(t.split("\n"), 1):
        if words(line) > max_line_words:
            errs.append(f"line {i}: {words(line)} words > {max_line_words}: split it into bullets")
    for h in required:
        if h not in t:
            errs.append(f"missing section '{h}'")
    m = UPDATED.search(t)
    if not m:
        errs.append("missing 'Updated: YYYY-MM-DD HH:MM' line")
    else:
        stamp = datetime.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M")
        age = ((now or datetime.datetime.now()) - stamp).total_seconds() / 3600
        if age > max_age_hours:
            errs.append(f"state is {age:.0f} h old > {max_age_hours} h: rewrite it before working")
    return report(errs, words(t))


def prompt(path, max_words, state, id_prefix) -> int:
    t = read(path)
    errs = []
    if words(t) > max_words:
        errs.append(f"{words(t)} words > {max_words}")
    if "'" in t:
        errs.append("apostrophe found: it breaks a single-quoted shell prompt; reword it")
    if state:
        s = read(state)
        pat = re.escape(id_prefix) + r"(\d+)"
        hi = max(map(int, re.findall(pat, s)), default=0)
        for n in map(int, re.findall(r"newer than " + pat, t)):
            if n < hi:
                errs.append(f"prompt says 'newer than {id_prefix}{n}' but state names {id_prefix}{hi}")
    return report(errs, words(t))


def count(path, max_words) -> int:
    t = read(path)
    if max_words is None:
        print(words(t))
        return 0
    return report([f"{words(t)} words > {max_words}"] if words(t) > max_words else [], words(t))


def measure(path) -> int:
    t = read(path)
    lines = t.split("\n")
    print(f"bytes              {len(t.encode()):>9}")
    print(f"words              {words(t):>9}")
    print(f"lines              {len(lines):>9}")
    print(f"longest line words {max((words(x) for x in lines), default=0):>9}")
    print(f"lines over 60 words {sum(1 for x in lines if words(x) > 60):>8}")
    return 0


def compact(log, archive_dir, keep_days, today=None) -> int:
    p = Path(log)
    cutoff = (today or datetime.date.today()) - datetime.timedelta(days=keep_days)
    keep, moved = [], {}
    for line in p.read_text(encoding="utf-8").split("\n"):
        m = DATED.match(line)
        if m:
            d = datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            if d < cutoff:
                moved.setdefault(f"{d:%Y-%m}", []).append(line)
                continue
        keep.append(line)
    if not moved:
        print("nothing to compact")
        return 0
    out = Path(archive_dir)
    out.mkdir(parents=True, exist_ok=True)
    n = 0
    for month, rows in sorted(moved.items()):
        with open(out / f"LOG-{month}.md", "a", encoding="utf-8") as a:
            a.write("\n".join(rows) + "\n")
        n += len(rows)
    p.write_text("\n".join(keep), encoding="utf-8")
    print(f"archived {n} line(s) older than {cutoff} into {out}; kept {len(keep)} line(s)")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    c = sp.add_parser("check")
    c.add_argument("state")
    c.add_argument("--max-words", type=int, default=700)
    c.add_argument("--max-line-words", type=int, default=60)
    c.add_argument("--max-age-hours", type=int, default=24)
    c.add_argument("--require", action="append", help="extra required heading, e.g. '## Lanes'")
    p = sp.add_parser("prompt")
    p.add_argument("file")
    p.add_argument("--max-words", type=int, default=300)
    p.add_argument("--state")
    p.add_argument("--id-prefix", default="D-")
    w = sp.add_parser("words")
    w.add_argument("file")
    w.add_argument("--max-words", type=int)
    m = sp.add_parser("measure")
    m.add_argument("file")
    k = sp.add_parser("compact")
    k.add_argument("log")
    k.add_argument("archive_dir")
    k.add_argument("--keep-days", type=int, default=14)
    o = ap.parse_args(argv)
    if o.cmd == "check":
        return check(o.state, o.max_words, o.max_line_words, o.max_age_hours,
                     DEFAULT_REQUIRED + (o.require or []))
    if o.cmd == "prompt":
        return prompt(o.file, o.max_words, o.state, o.id_prefix)
    if o.cmd == "words":
        return count(o.file, o.max_words)
    if o.cmd == "measure":
        return measure(o.file)
    return compact(o.log, o.archive_dir, o.keep_days)


if __name__ == "__main__":
    sys.exit(main())
