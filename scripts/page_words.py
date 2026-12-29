#!/usr/bin/env python3
"""Print the before-and-after words of a git diff, in the shape owner_page.py reads. Read-only.

  page_words.py WORKTREE BASE TIP PATH...

Runs `git diff BASE TIP -- PATH...` in WORKTREE and prints a JSON list of `words` entries
({label, before, removed, added, after}): one per changed line, with the changed words split out at word
level (the words both sides share go to `before` and `after`). The label is the file and line at TIP.
A file added or removed whole is one entry. The words come from git, never from a packet or a draft.
Exit 0 with the list (empty when nothing changed), 2 with one line on stderr for a bad argument.
Standard library only; no network.
"""
from __future__ import annotations

import difflib
import json
import re
import subprocess
import sys

HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def fail(msg: str) -> None:
    print(f"page_words.py: {msg}", file=sys.stderr)
    sys.exit(2)


def git_diff(worktree: str, base: str, tip: str, paths: list[str]) -> str:
    cmd = ["git", "-C", worktree, "-c", "core.quotepath=false", "diff", "-U0", "--no-color", "--no-ext-diff",
           "--no-renames", "--src-prefix=a/", "--dst-prefix=b/", base, tip, "--", *paths]
    r =subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        fail((r.stderr.strip().splitlines() or ["git diff failed"])[-1])
    return r.stdout


def word_split(old: str, new: str) -> dict:
    a, b = old.split(), new.split()
    i = 0
    while i < len(a) and i < len(b) and a[i] == b[i]:
        i += 1
    j = 0
    while j < len(a) - i and j < len(b) - i and a[-1 - j] == b[-1 - j]:
        j += 1
    if i == len(a) == len(b):  # only spacing changed: show the whole lines
        return {"removed": old.strip(), "added": new.strip()}
    out = {"before": " ".join(a[:i]), "removed": " ".join(a[i:len(a) - j]),
           "added": " ".join(b[i:len(b) - j]), "after": " ".join(a[len(a) - j:])}
    return {k: v for k, v in out.items() if v}


def pair_lines(old: list[str], new: list[str]) -> list[tuple[int | None, int | None]]:
    """Match each old line to the best later-ordered new line (ratio >= 0.5); the rest stand alone."""
    pairs: list[tuple[int | None, int | None]] = []
    nxt = 0
    for oi, o in enumerate(old):
        best, best_r = None, 0.5
        for ni in range(nxt, len(new)):
            r = difflib.SequenceMatcher(None, o, new[ni]).ratio()
            if r >= best_r:
                best, best_r = ni, r
        if best is None:
            pairs.append((oi, None))
            continue
        pairs.extend((None, k) for k in range(nxt, best))
        pairs.append((oi, best))
        nxt = best + 1
    pairs.extend((None, k) for k in range(nxt, len(new)))
    return pairs


def flush(entries: list, path: str, start: int, old: list[str], new: list[str]) -> None:
    for oi, ni in pair_lines(old, new):
        line = start + (ni if ni is not None else len(new))
        label = f"{path}:{max(line, 1)}"
        if oi is not None and ni is not None:
            e = word_split(old[oi], new[ni])
        elif oi is not None:
            if not old[oi].strip():
                continue
            e = {"removed": old[oi].strip()}
        else:
            if not new[ni].strip():
                continue
            e = {"added": new[ni].strip()}
        entries.append({"label": label, **e})


def parse(diff: str) -> list[dict]:
    entries: list[dict] = []
    path = old_path = ""
    whole: str | None = None  # "new" or "deleted" for a file added or removed whole
    old: list[str] = []
    new: list[str] = []
    start = 0
    whole_lines: list[str] = []
    in_hunk = False

    def end_hunk() -> None:
        nonlocal old, new
        if old or new:
            if whole:
                whole_lines.extend(new if whole == "new" else old)
            else:
                flush(entries, path, start, old, new)
        old, new = [], []

    def end_file() -> None:
        nonlocal whole_lines
        end_hunk()
        if whole and whole_lines:
            text = "\n".join(whole_lines).strip()
            if whole == "new":
                entries.append({"label": f"{path} (new file)", "added": text})
            else:
                entries.append({"label": f"{old_path} (removed)", "removed": text})
        whole_lines = []

    for raw in diff.splitlines():
        if raw.startswith("diff --git "):
            if path or old_path:
                end_file()
            path = old_path = ""
            whole = None
            in_hunk = False
        elif not in_hunk and raw.startswith("new file mode"):
            whole = "new"
        elif not in_hunk and raw.startswith("deleted file mode"):
            whole = "deleted"
        elif not in_hunk and raw.startswith("--- "):
            old_path = raw[4:].removeprefix("a/") if raw[4:] != "/dev/null" else ""
        elif not in_hunk and raw.startswith("+++ "):
            path = raw[4:].removeprefix("b/") if raw[4:] != "/dev/null" else ""
            path = path or old_path
        elif raw.startswith("Binary files"):
            m = re.match(r"Binary files (.*) and (.*) differ", raw)
            name = (m.group(2) if m and m.group(2) != "/dev/null" else (m.group(1) if m else "file"))
            entries.append({"label": f"{name.removeprefix('a/').removeprefix('b/')} (binary file changed)"})
        else:
            m = HUNK.match(raw)
            if m:
                end_hunk()
                in_hunk = True
                start = int(m.group(3))
            elif in_hunk and raw.startswith("-"):
                old.append(raw[1:])
            elif in_hunk and raw.startswith("+"):
                new.append(raw[1:])
    if path or old_path:
        end_file()
    return entries


def main(argv: list[str]) -> int:
    if len(argv) < 5:
        fail("usage: page_words.py WORKTREE BASE TIP PATH...")
    worktree, base, tip, paths = argv[1], argv[2], argv[3], argv[4:]
    print(json.dumps(parse(git_diff(worktree, base, tip, paths)), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
