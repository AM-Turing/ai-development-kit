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
  packet  FILE [--max-words 300]
          Check the result or early-stop packet ("# Result: ..." or "# Early stop: ...") at the
          top of a brief: it must exist and stay under the word budget. check_close.sh --packet
          runs this.
  review  FILE [--max-words 800] [--max-finding-words 150]
          Check an outside review: total words, words per "# Finding" section, and the closing
          "Review: MODEL EFFORT, N findings" line.
  measure FILE
          Size facts about any file: bytes, words, lines, longest line.
  compact LOG ARCHIVE_DIR [--keep-days 14]
  stamps  FILE ...   fail on a written-at stamp ahead of the clock (check fails a future Updated too)
          Move log lines dated older than N days ("YYYY-MM-DD ..." at line start) into
          ARCHIVE_DIR/LOG-YYYY-MM.md. Never deletes text; undated lines stay put.

Standard library only.
"""
import argparse
import datetime
import os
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


def idle_lanes(text: str) -> list[str]:
    """An IDLE row in the Lanes table must say what the lane does next ("next:") or why it waits ("hold:").
    A lane that sits idle after its close is accepted wastes time when nothing asks for its next slice."""
    heading = re.search(r"^## Lanes[ \t]*$", text, re.M)     # the heading line, not a mention such as --require "## Lanes"
    section = text[heading.end():].split("\n## ", 1)[0] if heading else ""
    errs = []
    for row in section.split("\n"):
        cells = [c.strip() for c in row.strip().strip("|").split("|")]
        if len(cells) < 2 or not cells[1].upper().startswith("IDLE"):
            continue
        if not re.search(r"\b(next|hold):", cells[1], re.I):
            errs.append(f"lane {cells[0]} is IDLE with no 'next:' slice and no 'hold:' reason: give it work or say why it waits")
        elif (re.search(r"hold:[^|]*(\bD-\d+|owner|answer)", cells[1], re.I) and not re.search(r"\bnext:", cells[1], re.I)
              and not re.search(r"no (other )?item fits", cells[1], re.I)):
            # A lane held only by a decision should take another remaining item that does not depend on the answer.
            errs.append(f"lane {cells[0]} is IDLE waiting on a decision: give it another remaining item that does not depend on it, "
                        "or add 'no item fits:' with why")
    return errs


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
    errs += idle_lanes(t)
    m = UPDATED.search(t)
    if not m:
        errs.append("missing 'Updated: YYYY-MM-DD HH:MM' line")
    else:
        stamp = datetime.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M")
        age = ((now or now_kit()) - stamp).total_seconds() / 3600
        if age > max_age_hours:
            errs.append(f"state is {age:.0f} h old > {max_age_hours} h: rewrite it before working")
        if age * 60 < -SLACK_MINUTES:
            errs.append(f"Updated is {-age * 60:.0f} min ahead of the clock: take the time from tools/stamp.sh")
    return report(errs, words(t))


# Stamps that record when a line was written, never deadlines: STATE.md "Updated: 2026-12-22 13:58", a LOG.md
# line's first field "2026-12-22 13:58 | ...", and a brief header "**Brief 13:58 2026-12-22 for lane ...".
WRITTEN_AT = [re.compile(r"^Updated: (\d{4}-\d\d-\d\d) (\d\d:\d\d)\b"),
              re.compile(r"^(\d{4}-\d\d-\d\d) (\d\d:\d\d) \|"),
              re.compile(r"^\**Brief (?P<t>\d\d:\d\d) (?P<d>\d{4}-\d\d-\d\d)\b"),
              re.compile(r"^\**Brief (?P<d>\d{4}-\d\d-\d\d) (?P<t>\d\d:\d\d)\b")]   # the date-first form
SLACK_MINUTES = 0   # a time read from stamp.sh is never ahead of the clock, so any stamp ahead was estimated


def now_kit() -> datetime.datetime:
    """The wall clock in KIT_TZ, without a zone, to compare with stamps written in that zone."""
    from zoneinfo import ZoneInfo
    return datetime.datetime.now(ZoneInfo(os.environ.get("KIT_TZ", "America/New_York"))).replace(tzinfo=None)


def stamps(paths, now=None) -> int:
    """Fail on any stamp more than SLACK_MINUTES ahead of the clock: such a time was estimated, not read."""
    limit = (now or now_kit()) + datetime.timedelta(minutes=SLACK_MINUTES)
    errs = []
    for path in paths:
        for i, line in enumerate(read(path).split("\n"), 1):
            for pattern in WRITTEN_AT:
                m = pattern.match(line)
                if not m:
                    continue
                d, t = (m.group("d"), m.group("t")) if "d" in pattern.groupindex else m.groups()
                try:
                    when = datetime.datetime.strptime(f"{d} {t}", "%Y-%m-%d %H:%M")
                except ValueError:
                    continue
                if when > limit:
                    errs.append(f"{path} line {i}: {d} {t} is ahead of the clock: take the time from tools/stamp.sh")
    return report(errs, 0)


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


PACKET_START = re.compile(r"^# (Result|Early stop)\b")
SECTION_END = re.compile(r"^(# |\*\*Brief |---\s*$)")
FINDING = re.compile(r"^# Finding\b")
REVIEW_LINE = re.compile(r"^Review: .*\d+ findings?", re.M)


def packet(path, max_words) -> int:
    """The packet runs from its heading to the next top-level heading, the brief's own first line,
    or a --- rule. Template comments do not count."""
    lines = read(path).split("\n")
    start = next((i for i, x in enumerate(lines) if PACKET_START.match(x)), None)
    if start is None:
        return report(["no result packet: expected a '# Result: SLICE' or '# Early stop: SLICE' heading"], 0)
    end = next((i for i in range(start + 1, len(lines)) if SECTION_END.match(lines[i])), len(lines))
    body = re.sub(r"<!--.*?-->", "", "\n".join(lines[start:end]), flags=re.S)
    n = words(body)
    errs = [f"packet is {n} words > {max_words}: keep the numbers, move detail to a result file"] if n > max_words else []
    return report(errs, n)


def review(path, max_words, max_finding_words) -> int:
    t = re.sub(r"<!--.*?-->", "", read(path), flags=re.S)
    errs = []
    if words(t) > max_words:
        errs.append(f"{words(t)} words > {max_words}: findings only, no general advice")
    lines = t.split("\n")
    starts = [i for i, x in enumerate(lines) if FINDING.match(x)] + [len(lines)]
    for a, b in zip(starts, starts[1:]):
        n = words("\n".join(lines[a:b]))
        if n > max_finding_words:
            errs.append(f"line {a + 1}: finding is {n} words > {max_finding_words}")
    if not REVIEW_LINE.search(t):
        errs.append("missing the closing line 'Review: MODEL EFFORT, N findings (N blockers)'")
    return report(errs, words(t))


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
    pk = sp.add_parser("packet")
    pk.add_argument("file")
    pk.add_argument("--max-words", type=int, default=300)
    rv = sp.add_parser("review")
    rv.add_argument("file")
    rv.add_argument("--max-words", type=int, default=800)
    rv.add_argument("--max-finding-words", type=int, default=150)
    m = sp.add_parser("measure")
    m.add_argument("file")
    k = sp.add_parser("compact")
    k.add_argument("log")
    k.add_argument("archive_dir")
    k.add_argument("--keep-days", type=int, default=14)
    st = sp.add_parser("stamps", help="fail on a time stamp ahead of the clock (STATE.md, LOG.md, briefs)")
    st.add_argument("files", nargs="+")
    o = ap.parse_args(argv)
    if o.cmd == "stamps":
        return stamps(o.files)
    if o.cmd == "check":
        return check(o.state, o.max_words, o.max_line_words, o.max_age_hours,
                     DEFAULT_REQUIRED + (o.require or []))
    if o.cmd == "prompt":
        return prompt(o.file, o.max_words, o.state, o.id_prefix)
    if o.cmd == "words":
        return count(o.file, o.max_words)
    if o.cmd == "packet":
        return packet(o.file, o.max_words)
    if o.cmd == "review":
        return review(o.file, o.max_words, o.max_finding_words)
    if o.cmd == "measure":
        return measure(o.file)
    return compact(o.log, o.archive_dir, o.keep_days)


if __name__ == "__main__":
    sys.exit(main())
