#!/usr/bin/env python3
"""aar_metrics.py - measure a finished project so the after-action report rests on numbers.

usage: aar_metrics.py [--repo PATH] [--branch main] [--since YYYY-MM-DD] [--register FILE]
                      [--gates GLOB] [--lane-root DIR] [--count LABEL=REGEX@FILE ...]
Prints a markdown table: measure, value, and how it was measured, so every number can be
re-checked. Read-only. Standard library only.

Why: A previous project's report was useful because every claim had a command behind it.
People feel faster with AI than they are (in one study developers believed they were 20% faster
while measuring 19% slower). Measure features shipped, rework and cost, not the feeling.
"""
import argparse
import collections
import glob
import json
import re
import statistics
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROWS = []


def row(measure, value, how):
    ROWS.append((measure, str(value), how))


def git(repo, *a):
    return subprocess.run(["git", "-C", repo, *a], capture_output=True, text=True).stdout


def repo_metrics(repo, branch, since):
    rng = [branch] + ([f"--since={since}"] if since else [])
    days = git(repo, "log", *rng, "--format=%ad", "--date=short").split()
    if not days:
        row("Commits", 0, f"git log {branch}")
        return
    per = collections.Counter(days)
    row(f"Commits on {branch}", len(days), f"git log {branch} --format=%ad | wc -l")
    row("Active days", len(per), "distinct commit dates")
    row("Commits per active day", f"{len(days) / len(per):.0f}", "commits / active days")
    d, n = per.most_common(1)[0]
    row("Busiest day", f"{n} on {d}", "commit dates sorted by count")
    row("First and last commit", f"{min(days)} to {max(days)}", "commit dates")
    merges = git(repo, "log", *rng, "--merges", "--oneline").count("\n")
    row("Merge commits", merges, f"git log {branch} --merges --oneline | wc -l")
    rework = git(repo, "log", *rng, "--oneline", "-i", "-E", "--grep=fix|repair|revert").count("\n")
    row("Commits that fix, repair or revert", rework, "git log --grep='fix|repair|revert' -i")
    files = git(repo, "ls-files").split("\n")
    py = [f for f in files if f.endswith(".py")]
    tests = [f for f in py if re.search(r"(^|/)test_[^/]*\.py$", f)]
    lines = 0
    for f in py:
        try:
            lines += len((Path(repo) / f).read_text(encoding="utf-8", errors="replace").splitlines())
        except OSError:
            pass
    row("Python files (of which test files)", f"{len(py)} ({len(tests)})", "git ls-files '*.py'")
    row("Python lines", lines, "line count of tracked .py files")


def register_metrics(path):
    reg = [json.loads(x) for x in Path(path).read_text().splitlines() if x.strip()]
    row("Decisions recorded", len(reg), "lines in register.jsonl")
    st = collections.Counter(x["status"] for x in reg)
    row("Decisions by status", ", ".join(f"{k} {v}" for k, v in st.most_common()), "status field")
    ow = collections.Counter(x["owner"] for x in reg)
    row("Decisions by owner", ", ".join(f"{k} {v}" for k, v in ow.most_common()), "owner field")
    fmt = "%Y-%m-%dT%H:%M"
    lat = [(datetime.strptime(x["decided_at"], fmt) - datetime.strptime(x["asked_at"], fmt)).total_seconds() / 60
           for x in reg if x["owner"] == "operator" and x.get("decided_at") and x["status"] == "decided"]
    if lat:
        row("Owner answer time, median", f"{statistics.median(lat):.0f} min (n={len(lat)})", "decided_at - asked_at")
    recd = [x for x in reg if x["owner"] == "operator" and (x.get("decision") or "").startswith("recommended")]
    answered = [x for x in reg if x["owner"] == "operator" and x["status"] in ("decided", "expired-default")]
    if answered:
        row("Owner took the recommendation", f"{100 * len(recd) / len(answered):.0f}%", "decision starts 'recommended'")
    by = {x["id"]: x for x in reg}
    quick = 0
    for x in reg:
        for old in x.get("supersedes", []):
            o = by.get(old)
            if o and o.get("decided_at") and (datetime.strptime(x["asked_at"], fmt) - datetime.strptime(o["decided_at"], fmt)).total_seconds() < 86400:
                quick += 1
    row("Decisions amended within a day", quick, "supersedes, asked < 24 h after the old decision")
    no_assume = sum(1 for x in reg if x["owner"] == "operator" and not x.get("assumes"))
    row("Owner asks with no 'assumes' list", no_assume, "assumes field empty")


def gate_metrics(pattern):
    sums = [p for p in glob.glob(pattern) if "DONE" in Path(p).read_text(errors="replace")]
    if not sums:
        return
    walls, red = [], 0
    for p in sums:
        t = Path(p).read_text(errors="replace")
        red += bool(re.search(r"^FAIL ", t, re.M))
        m = re.search(r"^wall (\d+)s", t, re.M)
        if m:
            walls.append(int(m.group(1)))
    row("Full gates run (with a failure)", f"{len(sums)} ({red})", f"summaries matching {pattern}")
    if walls:
        row("Gate wall time, mean / total", f"{statistics.mean(walls) / 60:.0f} min / {sum(walls) / 3600:.1f} h",
            "'wall Ns' lines")


def lane_metrics(root):
    states = collections.Counter()
    for f in glob.glob(f"{root}/*/status.log"):
        for m in re.finditer(r"CLOSE lane=\S+ slice=\S+ state=(\S+)", Path(f).read_text()):
            states[m.group(1)] += 1
    if states:
        row("Lane closes", ", ".join(f"{k} {v}" for k, v in states.most_common()), "CLOSE lines in status.log")


def count_metrics(specs):
    for spec in specs:
        label, rest = spec.split("=", 1)
        rx, path = rest.rsplit("@", 1)
        n = 0
        for f in glob.glob(path):
            n += len(re.findall(rx, Path(f).read_text(errors="replace"), re.M))
        row(label, n, f"grep -cE '{rx}' {path}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo")
    ap.add_argument("--branch", default="main")
    ap.add_argument("--since")
    ap.add_argument("--register")
    ap.add_argument("--gates")
    ap.add_argument("--lane-root")
    ap.add_argument("--count", action="append", default=[], help="LABEL=REGEX@FILE_GLOB")
    o = ap.parse_args(argv)
    if o.repo:
        repo_metrics(o.repo, o.branch, o.since)
    if o.register and Path(o.register).exists():
        register_metrics(o.register)
    if o.gates:
        gate_metrics(o.gates)
    if o.lane_root:
        lane_metrics(o.lane_root)
    count_metrics(o.count)
    print("| Measure | Value | How it was measured |\n| --- | --- | --- |")
    for m, v, h in ROWS:
        print(f"| {m} | {v} | {h} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
