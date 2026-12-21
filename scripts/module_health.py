#!/usr/bin/env python3
"""module_health.py SRC_DIR [--top 20] [--fn-limit 80] [--file-limit 600] [--baseline FILE] [--write-baseline FILE]

Reports the largest Python files and the longest functions. Exit 1 when a file or function is
over its limit, unless it is already recorded in the baseline at the same size or smaller
(fail on growth, not on legacy).

Why: with AI agents as the developers, a module an agent can read whole is a design requirement.
A previous project ended with functions hundreds of lines long that every lane had to re-read.
Budgets checked by a script stop the growth while it is still cheap.
"""
import argparse
import ast
import json
import pathlib
import sys


def functions(path):
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (SyntaxError, UnicodeDecodeError):
        return
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield node.name, node.lineno, node.end_lineno - node.lineno + 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src")
    ap.add_argument("--top", type=int, default=20)
    ap.add_argument("--fn-limit", type=int, default=80)
    ap.add_argument("--file-limit", type=int, default=600)
    ap.add_argument("--baseline")
    ap.add_argument("--write-baseline")
    a = ap.parse_args(argv)
    root = pathlib.Path(a.src)
    files = sorted(p for p in root.rglob("*.py") if p.is_file() and ".venv" not in p.parts)
    sized = sorted(((len(p.read_text(encoding="utf-8", errors="replace").splitlines()), p) for p in files), reverse=True)
    print(f"files: {len(files)}   lines: {sum(n for n, _ in sized)}")
    print(f"\nTop {a.top} files by lines")
    for n, p in sized[: a.top]:
        print(f"{n:6d}  {p.relative_to(root)}")
    over = {}
    for n, p in sized:
        if n > a.file_limit:
            over[f"file:{p.relative_to(root)}"] = n
    for p in files:
        for name, line, length in functions(p):
            if length > a.fn_limit:
                over[f"fn:{p.relative_to(root)}:{name}"] = length
    if a.write_baseline:
        pathlib.Path(a.write_baseline).write_text(json.dumps(over, indent=1, sort_keys=True))
        print(f"\nbaseline written: {len(over)} item(s) over limit recorded in {a.write_baseline}")
        return 0
    base = json.loads(pathlib.Path(a.baseline).read_text()) if a.baseline and pathlib.Path(a.baseline).exists() else {}
    grew = {k: v for k, v in over.items() if k not in base or v > base[k]}
    print(f"\nOver limit (files > {a.file_limit} lines, functions > {a.fn_limit} lines): {len(over)}; "
          f"new or grown since baseline: {len(grew)}")
    for k, v in sorted(grew.items(), key=lambda kv: -kv[1]):
        print(f"  {v:6d}  {k}" + (f"   (was {base[k]})" if k in base else "   (new)"))
    return 1 if grew else 0


if __name__ == "__main__":
    sys.exit(main())
