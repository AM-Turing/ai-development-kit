#!/usr/bin/env python3
"""neutrality_scan.py - keep your own machine names, paths and accounts out of the product.

  add  NAME... [--digests FILE]        store a name as a hash (the name itself is never written)
  scan PATH... [--digests FILE] [--git-log REPO]
                                       report any stored name found in files (and commit messages)
Default digests file: tests/neutral_name_digests.json. Exit 1 on any hit.

Store host names, user names, home-folder names, internal domains, private model aliases,
customer names. Matching ignores case and checks whole words plus their dot/dash/slash parts.

Why: both source projects had to scrub machine-specific values late, and one needed a clean
second repository to publish at all. Storing the forbidden names as hashes means the guard test
itself never spells them out.
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._@-]*")
SKIP_DIRS = {".git", ".venv", "node_modules", "__pycache__", ".pytest_cache"}


def digest(word: str) -> str:
    return hashlib.sha256(word.lower().encode()).hexdigest()


def load(path) -> set:
    p = Path(path)
    return set(json.loads(p.read_text())) if p.exists() else set()


def parts(token: str):
    yield token
    for piece in re.split(r"[._@/-]+", token):
        if piece and piece != token:
            yield piece


def scan_text(text, digests, where, hits):
    for n, line in enumerate(text.splitlines(), 1):
        for tok in TOKEN.findall(line):
            for p in parts(tok):
                if len(p) >= 3 and digest(p) in digests:
                    hits.append(f"{where}:{n}: forbidden name ({p[:2]}{'*' * (len(p) - 2)})")


def files(paths):
    for root in paths:
        r = Path(root)
        if r.is_file():
            yield r
            continue
        for p in r.rglob("*"):
            if p.is_file() and not (set(p.parts) & SKIP_DIRS):
                yield p


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--digests", default="tests/neutral_name_digests.json")
    sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("add")
    a.add_argument("names", nargs="+")
    s = sp.add_parser("scan")
    s.add_argument("paths", nargs="+")
    s.add_argument("--git-log")
    o = ap.parse_args(argv)
    if o.cmd == "add":
        d = load(o.digests) | {digest(n) for n in o.names}
        Path(o.digests).parent.mkdir(parents=True, exist_ok=True)
        Path(o.digests).write_text(json.dumps(sorted(d), indent=1))
        print(f"{len(d)} name(s) stored as hashes in {o.digests}")
        return 0
    digests = load(o.digests)
    if not digests:
        print(f"WARN no names stored in {o.digests}: nothing to scan for. Add some with 'add NAME...'")
        return 0
    hits = []
    for f in files(o.paths):
        if Path(f).resolve() == Path(o.digests).resolve():
            continue
        try:
            text = f.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            scan_text(f.name, digests, f"{f} (file name)", hits)
            continue
        scan_text(text, digests, str(f), hits)
        scan_text(str(f), digests, f"{f} (path)", hits)
    if o.git_log:
        log = subprocess.run(["git", "-C", o.git_log, "log", "--all", "--format=%h %an %ae %s%n%b"],
                             capture_output=True, text=True).stdout
        scan_text(log, digests, "git log", hits)
    for h in hits:
        print(h)
    print("OK: no stored names found" if not hits else f"{len(hits)} hit(s)")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
