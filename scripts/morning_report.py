#!/usr/bin/env python3
"""morning_report.py - what happened overnight, and a numbered "Needs you" list.

usage: morning_report.py --since "YYYY-MM-DD HH:MM" [--repo PATH ...] [--lane-root DIR]
                         [--status-dir DIR] [--register FILE] [--pane NAME=TMUX_PANE ...]
Read-only. Times are KIT_TZ (default America/New_York). Standard library only.

Why: the first ten minutes of the day should unblock the night's work. On a previous project,
lanes sat idle for hours behind a dialog, a sign-in or an unanswered question that nobody saw
until late morning. This report is generated from data, not written by hand, and ends with the
list of things only a person can clear.
"""
import argparse
import collections
import glob
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo(os.environ.get("KIT_TZ", "America/New_York"))
except Exception:  # pragma: no cover
    TZ = None
HERE = Path(__file__).resolve().parent
CLOSE = re.compile(r"CLOSE lane=(\S+) slice=(\S+) state=(\S+) tip=(\S+)")


def patterns():
    p = HERE / "dialog_patterns.txt"
    lines = [x for x in p.read_text().splitlines() if x and not x.startswith("#")] if p.exists() else []
    return re.compile("|".join(lines)) if lines else None


def git(repo, *a):
    r = subprocess.run(["git", "-C", repo, *a], capture_output=True, text=True,
                       env={**os.environ, "TZ": os.environ.get("KIT_TZ", "America/New_York")})
    return r.stdout if r.returncode == 0 else ""


def mtime(path):
    return datetime.fromtimestamp(os.path.getmtime(path), TZ).replace(tzinfo=None)


def build(o, now):
    since = datetime.strptime(o.since, "%Y-%m-%d %H:%M")
    out, needs = [f"# Morning report: {since:%a %b %-d %-I:%M %p} to {now:%a %b %-d %-I:%M %p}\n"], []
    for repo in o.repo:
        log = git(repo, "log", "--all", f"--since={since:%Y-%m-%d %H:%M}", "--format=%ad|%h|%s",
                  "--date=format-local:%H")
        rows = [x.split("|", 2) for x in log.splitlines() if x]
        out.append(f"## {Path(repo).name}: {len(rows)} commit(s)")
        if rows:
            byh = collections.Counter(int(r[0]) for r in rows)
            out.append("By hour: " + ", ".join(f"{h:02d}h {byh[h]}" for h in sorted(byh)))
        ahead = git(repo, "rev-list", "--count", "@{u}..HEAD").strip()
        if ahead and ahead != "0":
            out.append(f"**Unpushed: {ahead} commit(s) ahead of upstream.**")
            needs.append(f"{Path(repo).name}: push {ahead} commit(s) after checking the remote/VPN.")
    if o.lane_root and os.path.isdir(o.lane_root):
        out.append("\n## Lanes")
        for status in sorted(glob.glob(os.path.join(o.lane_root, "*", "status.log"))):
            lane = Path(status).parent.name
            closes = [m for m in map(CLOSE.search, Path(status).read_text().splitlines()) if m]
            if not closes:
                out.append(f"- {lane}: no close recorded")
                continue
            m = closes[-1]
            when = mtime(status)
            idle = (now - when).total_seconds() / 3600
            out.append(f"- {lane}: last close {when:%-I:%M %p} slice={m.group(2)} state={m.group(3)} tip={m.group(4)}")
            if idle > 1 and m.group(3) in ("DONE", "UNFINISHED"):
                needs.append(f"Lane {lane} closed {m.group(3)} at {when:%-I:%M %p} and has sat {idle:.1f} h: "
                             "validate the close and restart it.")
    pat = patterns()
    for spec in o.pane:
        name, pane = spec.split("=", 1)
        screen = subprocess.run([os.environ.get("TMUX_BIN", "tmux"), "capture-pane", "-p", "-J", "-t", pane,
                                 "-S", "-40"], capture_output=True, text=True).stdout
        hit = [x.strip() for x in screen.splitlines()[-15:] if pat and pat.search(x)]
        if hit:
            needs.append(f"Pane {name} ({pane}) is waiting for a person: {hit[-1][:120]}")
    if o.status_dir:
        out.append("\n## Detached jobs")
        for f in sorted(glob.glob(os.path.join(o.status_dir, "*.status"))):
            if mtime(f) < since:
                continue
            last = (Path(f).read_text().strip().splitlines() or ["(empty)"])[-1]
            out.append(f"- {Path(f).name} ({mtime(f):%-I:%M %p}): {last[:140]}")
            if not re.search(r"ALL DONE|restarted|left alone", last):
                needs.append(f"{Path(f).name} did not finish: {last[:100]}")
    if o.register and os.path.exists(o.register):
        reg = [json.loads(x) for x in Path(o.register).read_text().splitlines() if x.strip()]
        opn = [x for x in reg if x["status"] == "open"]
        late = [x for x in opn if x.get("answer_by") and x["answer_by"] <= now.strftime("%Y-%m-%dT%H:%M")]
        applied = [x for x in reg if x["status"] == "expired-default" and (x.get("decided_at") or "") >= since.strftime("%Y-%m-%dT%H:%M")]
        out.append(f"\n## Decisions: {len(opn)} open, {len(late)} past deadline, {len(applied)} defaults applied overnight")
        for x in applied:
            out.append(f"- {x['id']} default applied (you may reverse): {x['title'][:100]}")
        holds = [x for x in opn if x.get("default_if_no_answer") == "hold"]
        if holds:
            needs.append(f"{len(holds)} decision(s) that never default are waiting: "
                         + ", ".join(x["id"] for x in holds) + ". Run: tools/decisions.py digest")
        elif opn:
            needs.append(f"{len(opn)} open decision(s). Run: tools/decisions.py digest")
    out.append("\n## Needs you")
    out += [f"{i}. {n}" for i, n in enumerate(needs, 1)] or ["Nothing. The night ran clean."]
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--since", required=True)
    ap.add_argument("--repo", action="append", default=[])
    ap.add_argument("--lane-root", default=os.environ.get("LANE_ROOT", "/tmp/agent-lanes"))
    ap.add_argument("--status-dir")
    ap.add_argument("--register")
    ap.add_argument("--pane", action="append", default=[], help="NAME=TMUX_PANE, e.g. A=dev:lane-a")
    ap.add_argument("--now", help="pretend the time is 'YYYY-MM-DD HH:MM' (tests)")
    o = ap.parse_args(argv)
    now = (datetime.strptime(o.now, "%Y-%m-%d %H:%M") if o.now
           else (datetime.now(TZ).replace(tzinfo=None) if TZ else datetime.now()))
    print(build(o, now))
    return 0


if __name__ == "__main__":
    sys.exit(main())
