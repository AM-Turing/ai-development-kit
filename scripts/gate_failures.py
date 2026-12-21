#!/usr/bin/env python3
"""gate_failures.py SUMMARY... [--threshold 3]

Reads gate summaries written by gate.sh and reports:
  - gates run, gates fully green, mean wall time;
  - how often each test file failed;
  - quarantine candidates: files that failed in THRESHOLD or more gates.
Exit 1 when there is at least one candidate, so the weekly review cannot miss it.

Why: on a previous project, 103 of 139 full gates had at least one failure, at about 51 minutes
each. Most were one or two load-sensitive files. A file that fails three gates and passes alone
goes on tests/quarantine.txt, gets its own issue, and is fixed or split.
"""
import argparse
import collections
import re
import statistics
import sys
from pathlib import Path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("summaries", nargs="+")
    ap.add_argument("--threshold", type=int, default=3)
    o = ap.parse_args(argv)
    fails, walls, green, total = collections.Counter(), [], 0, 0
    for s in o.summaries:
        t = Path(s).read_text(encoding="utf-8", errors="replace")
        if "DONE" not in t:
            continue
        total += 1
        names = set(re.findall(r"^FAIL (\S+)", t, re.M))
        fails.update(names)
        green += not names
        m = re.search(r"^wall (\d+)s", t, re.M)
        if m:
            walls.append(int(m.group(1)))
    print(f"gates: {total}   fully green: {green}   with a failure: {total - green}")
    if walls:
        print(f"mean wall time: {statistics.mean(walls) / 60:.1f} min   total: {sum(walls) / 3600:.1f} h")
    print("\nfailures by file:")
    for name, n in fails.most_common(20):
        print(f"  {n:4d}  {name}")
    cands = [n for n, c in fails.items() if c >= o.threshold and n != "lint"]
    print(f"\nquarantine candidates (failed {o.threshold}+ gates): {len(cands)}")
    for n in sorted(cands):
        print(f"  {n}    -> run it alone 3 times; if it passes 3/3, add it to tests/quarantine.txt")
    return 1 if cands else 0


if __name__ == "__main__":
    sys.exit(main())
