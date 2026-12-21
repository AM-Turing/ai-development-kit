#!/usr/bin/env python3
"""page_budget.py ASSET_DIR [--budget-kb 150]

For web products only. Raw and gzip size of each .js, .css and .html file in ASSET_DIR against a
budget on the gzip size. Exit 1 if any asset is over budget.

Why: on a previous project, page weight crept up slice by slice until pages were slow (issue 242).
Nobody saw it because nothing measured it.
"""
import argparse
import gzip
import pathlib
import sys


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dir")
    ap.add_argument("--budget-kb", type=float, default=150)
    a = ap.parse_args(argv)
    rows = []
    for p in sorted(pathlib.Path(a.dir).rglob("*")):
        if p.suffix in (".js", ".css", ".html") and p.is_file():
            raw = p.read_bytes()
            rows.append((len(raw), len(gzip.compress(raw, 6)), str(p.relative_to(a.dir))))
    if not rows:
        print("no .js, .css or .html files found")
        return 0
    over = 0
    print(f"{'asset':40s} {'raw KB':>7} {'gzip KB':>8}   budget")
    for raw, gz, name in sorted(rows, reverse=True):
        flag = "OVER" if gz / 1024 > a.budget_kb else "ok"
        over += flag == "OVER"
        print(f"{name[:40]:40s} {raw / 1024:7.0f} {gz / 1024:8.0f}   {flag}")
    print(f"{'TOTAL':40s} {sum(r for r, _, _ in rows) / 1024:7.0f} {sum(g for _, g, _ in rows) / 1024:8.0f}")
    return 1 if over else 0


if __name__ == "__main__":
    sys.exit(main())
