#!/usr/bin/env python3
"""neutrality_scan.py - keep your own machine names, paths and accounts out of the product.

  add  NAME... [--digests FILE]        store a name as a hash (the name itself is never written)
  scan PATH... [--digests FILE] [--git-log REPO]
                                       report any stored name found in files (and commit messages)
Default digests file: tests/kit_neutral_names.json, a JSON list of hashes. Exit 1 on any hit.
Paths are checked relative to the folder you scan (src/acme_client.py), never as absolute paths,
so the name of your own home folder does not match every file on your machine.
The script only ever writes a file that is empty or already a list of hashes. A file in any other
shape (a project's own name list, for example) is refused and left untouched (exit 2).

Store host names, user names, home-folder names, internal domains, private model aliases,
customer names. Matching ignores case and checks whole words plus their dot/dash/slash parts.

Why: both source projects had to scrub machine-specific values late, and one needed a clean
second repository to publish at all. Storing the forbidden names as hashes means the guard test
itself never spells them out. The file name is the kit's own because an earlier version shared a
name with a project's existing, differently shaped name list and rewrote it on "add".
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._@-]*")
HEX = re.compile(r"^[0-9a-f]{64}$")
DEFAULT = "tests/kit_neutral_names.json"


class NotOurs(Exception):
    pass
SKIP_DIRS = {".git", ".venv", "node_modules", "__pycache__", ".pytest_cache"}


def digest(word: str) -> str:
    return hashlib.sha256(word.lower().encode()).hexdigest()


def load(path) -> set:
    """The stored hashes. Refuses anything that is not a list of hashes rather than guessing."""
    p = Path(path)
    if not p.exists() or not p.read_text().strip():
        return set()
    try:
        data = json.loads(p.read_text())
    except ValueError as e:
        raise NotOurs(f"{path} is not valid JSON ({e})") from None
    if not isinstance(data, list) or not all(isinstance(x, str) and HEX.match(x) for x in data):
        shape = type(data).__name__
        raise NotOurs(f"{path} is not a list of name hashes (it holds a {shape}); it may be the "
                      f"project's own file. Left untouched. Use --digests with a different file.")
    return set(data)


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
    """Each file with the path to report and check: relative to the scanned folder's parent, so
    scanning /home/me/product/src reports src/x.py and never checks /home/me."""
    for root in paths:
        r = Path(root)
        if r.is_file():
            yield r, Path(r.name)
            continue
        for p in r.rglob("*"):
            rel = p.relative_to(r)
            if p.is_file() and not (set(rel.parts) & SKIP_DIRS):
                yield p, (Path(r.resolve().name) / rel if r.resolve() != Path.cwd().resolve() else rel)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--digests", default=DEFAULT)
    sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("add")
    a.add_argument("names", nargs="+")
    s = sp.add_parser("scan")
    s.add_argument("paths", nargs="+")
    s.add_argument("--git-log")
    o = ap.parse_args(argv)
    try:
        stored = load(o.digests)
    except NotOurs as e:
        print(f"FAIL {e}")
        return 2
    if o.cmd == "add":
        d = stored | {digest(n) for n in o.names}
        Path(o.digests).parent.mkdir(parents=True, exist_ok=True)
        Path(o.digests).write_text(json.dumps(sorted(d), indent=1))
        print(f"{len(d)} name(s) stored as hashes in {o.digests}")
        return 0
    digests = stored
    if not digests:
        print(f"WARN no names stored in {o.digests}: nothing to scan for. Add some with 'add NAME...'")
        return 0
    hits = []
    for f, rel in files(o.paths):
        if f.resolve() == Path(o.digests).resolve():
            continue
        try:
            text = f.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            scan_text(str(rel), digests, f"{rel} (path)", hits)
            continue
        scan_text(text, digests, str(rel), hits)
        scan_text(str(rel), digests, f"{rel} (path)", hits)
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
