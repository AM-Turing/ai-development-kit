#!/usr/bin/env python3
"""ticket_evidence.py: what LOG.md, git and the lane briefs say, read for ticket_graph.py.

Not a command: run ticket_graph.py. It reads three things and writes none of them.
- LOG.md and archive/LOG-*.md: the `validated SLICE_ID (FEATURE/NN, all|part) at COMMIT: accepted` lines (read_log)
- git in the product: which commits and files the proposed base has (Git)
- lanes/lanes.conf and the briefs it names: which lanes are busy, and the paths they hold (read_lanes)
Standard library and git only, no network.
"""
from __future__ import annotations

import os
import re
import subprocess
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from brief_check import HEADER, body_of   # the brief's first line and its result packet, read in one place

REFERENCE = re.compile(r"\(([^()/,|]+)/(\d+)\s*,\s*([^(),|]*?)\s*\)")   # (FEATURE/NN, all|part)
VALIDATED = re.compile(r"(?:^|[|.;])\s*validated\s+(?P<slice>[^()|:]+?)\s*(?P<ref>\([^()]*\))?\s+at\s+"
                       r"(?P<tip>[0-9a-f]{7,64})(?:\s+\([^()]*\))*\s*:\s*(?P<verdict>.*)$", re.I)
Key = tuple[str, int]


class BadInput(Exception):
    """The command cannot start: exit 2."""


def split_lines(data: bytes) -> list[str]:
    return data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n").split("\n")


def same(text: str) -> str:
    """Two spellings of one title compare equal: case, spaces and Unicode form do not count."""
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


class Git:
    """Read-only git in the product repository: no index refresh, no fetch, no settings from a calling hook."""

    def __init__(self, root: Path, base: str, as_logged: bool = False):
        self.root = root
        self.as_logged = as_logged   # --json: commits as the log has them, not as the report shows them
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") or k.startswith("GIT_CONFIG_")}
        self.env.update(GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0",
                        GIT_LITERAL_PATHSPECS="1", LC_ALL="C")
        self.seen: dict[tuple[str, ...], bytes | None] = {}
        if self.run("rev-parse", "--git-dir") is None:
            raise BadInput(f"{root} is not a git repository git can read.")
        found = self.commit(base)
        if found is None:
            raise BadInput(f"--base: {base} is not a commit in {root}.")
        self.base = found
        names = (self.run("ls-tree", "-r", "-z", "--name-only", self.base) or b"").decode("utf-8", "replace")
        self.files = set(filter(None, names.split("\0")))
        self.folders = {str(parent) for f in self.files for parent in Path(f).parents} - {"."}

    def run(self, *args: str) -> bytes | None:
        """The output, or None when git says no."""
        if args not in self.seen:
            r = subprocess.run(["git", "-C", str(self.root), *args], capture_output=True, env=self.env)
            self.seen[args] = r.stdout if r.returncode == 0 else None
        return self.seen[args]

    def commit(self, name: str) -> str | None:
        out = self.run("rev-parse", "--verify", "--quiet", "--end-of-options", f"{name}^{{commit}}")
        return out.decode().strip() if out else None

    def tip(self, short: str) -> str | None:
        """The commit a log line names. A branch that happens to have that name does not count."""
        full = self.commit(short)
        return full if full and full.startswith(short) else None

    def shown(self, tips: list[str]) -> str:
        """These commits for the reader: 12 characters each, like the base, so one commit is never read as two.
        A commit the product does not have stays as the log wrote it."""
        if self.as_logged:
            return ", ".join(t[:9] for t in tips)
        return ", ".join(dict.fromkeys((self.tip(t) or "")[:12] or t for t in tips))

    def has(self, commit: str, tip: str) -> bool:
        return self.run("merge-base", "--is-ancestor", tip, commit) is not None

    def in_base(self, short: str) -> bool:
        full = self.tip(short)
        return full is not None and self.has(self.base, full)

    def holds_all(self, tips: list[str]) -> str | None:
        """The one commit, among the base and these tips, that holds the base and every tip."""
        known = [self.tip(t) for t in tips]
        if None in known:
            return None
        every = [self.base, *sorted({k for k in known if k})]
        return next((c for c in every if all(self.has(c, other) for other in every)), None)

    def text(self, commit: str, path: str) -> list[str] | None:
        blob = self.run("cat-file", "blob", f"{commit}:./{path}")
        try:
            return None if blob is None else split_lines(blob)
        except UnicodeDecodeError:
            return None

    def text_at(self, path: str, when: str) -> list[str] | None:
        """The file as the base's history had it at the end of that minute (KIT_TZ, as stamp.sh writes it)."""
        zone = os.environ.get("KIT_TZ", "America/New_York")
        try:
            limit = datetime.strptime(when, "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo(zone)).timestamp() + 59
        except (ValueError, OSError, ZoneInfoNotFoundError):
            raise BadInput(f'cannot read the time "{when}" in the zone KIT_TZ={zone}.') from None
        rows = (self.run("rev-list", "--timestamp", self.base, "--", path) or b"").decode().split("\n")
        sha = next((r.split()[1] for r in rows if r and int(r.split()[0]) <= limit), None)
        return self.text(sha, path) if sha else None


@dataclass
class Line:
    """One `validated` line of the log."""
    where: str
    time: str
    slice: str
    verdict: str   # accepted, sent back or unclear
    tip: str = ""
    scope: str = ""
    key: Key | None = None


def planning_text(planning: Path, name: str) -> list[str]:
    try:
        return split_lines((planning / name).read_bytes())
    except (OSError, UnicodeDecodeError):
        raise BadInput(f"cannot read {name} in {planning} as UTF-8 text.") from None


def read_log(planning: Path) -> list[Line]:
    """Every acceptance line, oldest first: the months ctxbudget.py moved to archive/, then LOG.md."""
    out: list[Line] = []
    for path in [*sorted((planning / "archive").glob("LOG-*.md")), planning / "LOG.md"]:
        name = path.relative_to(planning).as_posix()
        for n, line in enumerate(planning_text(planning, name), 1):
            if not re.search(r"validated\b", line, re.I):
                continue
            refs = REFERENCE.findall(line)
            stamp = re.match(r"^\d{4}-\d\d-\d\d \d\d:\d\d(?=\s)", line)
            try:
                datetime.strptime(stamp.group() if stamp else "", "%Y-%m-%d %H:%M")
            except ValueError:
                stamp = None   # no such time: the line is told as unreadable
            m = VALIDATED.search(line[16:]) if stamp else None
            verdict = "unclear"
            formed = not refs or (len(refs) == 1 and m and REFERENCE.fullmatch(m["ref"] or "") and refs[0][2] in ("all", "part"))
            if m and formed:
                verdict = ("accepted" if re.match(r"accepted\s*(?:$|[.,;(|])", m["verdict"], re.I)
                           else "sent back" if re.match(r"sent back\b", m["verdict"], re.I) else "unclear")
            for feature, number, scope in refs or [("", "0", "")]:
                out.append(Line(f"{name}:{n}", stamp.group() if stamp else "", same(m["slice"]) if m else "", verdict,
                                m["tip"].lower() if m else "", scope, (feature.strip(), int(number)) if refs else None))
    return out


def outside(git: Git, tips: list[str]) -> str:
    """Accepted commits the base does not have, and the base that would."""
    gone = [t for t in tips if git.tip(t) is None]
    if gone:
        return (f"{git.shown(gone)} is not a commit in the product. If it was amended, validate the slice "
                "again at the new commit.")
    better = git.holds_all(tips)
    names = git.shown(tips)
    return (f"{names} is not in the base. Base {better[:12]} has it." if better else
            f"{names} is not in the base, and no single commit has both. Join them first (join-branches).")


def tidy(lines: list[str]) -> list[str]:
    return [line.rstrip() for line in "\n".join(lines).strip().split("\n")]


@dataclass
class Lane:
    name: str
    where: str
    slice: str = ""
    busy: bool = True
    holds: bool = True   # its paths are taken
    paths: list[str] = field(default_factory=list)
    tickets: list[str] = field(default_factory=list)
    note: str = ""


def clean_path(text: str) -> str:
    """A path in the product, cut at the first wildcard. '' is the whole product."""
    parts: list[str] = []
    if text.startswith(("/", "~")):
        raise BadInput(f"{text}: give paths from the top of the product.")
    for part in text.split("/"):
        if re.search(r"[*?\[{]", part):
            break
        if part == "..":
            if not parts:
                raise BadInput(f"{text}: this path leaves the product.")
            parts.pop()
        elif part not in ("", "."):
            parts.append(part)
    return "/".join(parts)


def path_list(text: str) -> list[str]:
    return [clean_path(p.strip()) for p in text.split(",") if p.strip()]


def overlap(a: str, b: str) -> str | None:
    """The narrower path when one holds the other."""
    for wide, narrow in ((a, b), (b, a)):
        if not wide or narrow == wide or narrow.startswith(wide + "/"):
            return narrow or wide or "the whole product"
    return None


def brief_paths(lines: list[str], git: Git) -> list[str]:
    """The paths of the `Owned paths:` text. A short name is looked up in the base."""
    joined = "\n".join(lines)
    m = re.search(r"owned paths?\W*?(?::\**|(?=\s`))\s*(.*(?:\n(?!\s*\n).*)*)", joined, re.I)
    if not m:
        return []
    first, *rest = re.split(r"(?<=\.)\s+(?=[A-Z*])", m.group(1).split("\n")[0] or m.group(1))
    kept = [first, *(s for s in rest if not re.search(r"\b(?:not|no|never|temp|limits?)\b", s, re.I))]
    found: set[str] = set()
    for word in re.findall(r"`([^`]+)`|(\S+)", " ".join(kept)):
        name = (word[0] or word[1]).strip("`,;:()*").rstrip(".") if not word[0].endswith("/") else word[0]
        if name in ("and/or", "e.g", "i.e") or not re.fullmatch(r"[\w.][\w./*\[\]{},-]*", name) or not (
                "/" in name or re.search(r"\.[A-Za-z]\w{0,9}$", name)):
            continue
        try:
            path = clean_path(name)
        except BadInput:
            continue   # outside the product, so no ticket can share it
        if not path:
            continue
        inside = git.files | git.folders
        full = {path} if path in inside else {p for p in inside if p.endswith("/" + path)}
        found |= full or {path}
    return sorted(found)


def read_lanes(planning: Path, ids: list[str], log: list[Line], git: Git, idle: list[str],
               given: dict[str, list[str]]) -> list[Lane]:
    lanes: list[Lane] = []
    conf = planning / "lanes/lanes.conf"
    rows = planning_text(planning, "lanes/lanes.conf") if conf.is_file() else []
    for n, row in enumerate(rows, 1):
        cells = row.split()
        if not cells or cells[0].startswith("#"):
            continue
        if len(cells) < 6:
            raise BadInput(f"lanes/lanes.conf:{n} has {len(cells)} fields, and the brief file is the sixth.")
        lane = Lane(cells[0], cells[5])
        lanes.append(lane)
        if lane.name in idle or not (planning / cells[5]).is_file():
            lane.busy = lane.holds = False
            lane.note = "free: --idle" if lane.name in idle else "free: it has no brief"
            continue
        whole = planning_text(planning, cells[5])
        brief = body_of("\n".join(whole)).split("\n")
        first = next((i for i, line in enumerate(brief) if line.strip()), 0)
        lane.where = f"{cells[5]}:{len(whole) - len(brief) + first + 1}"
        head = HEADER.match(brief[first])
        lane.slice = head.group(2) if head else ""
        lane.paths = given.get(lane.name) or brief_paths(brief, git)
        named = [brief[first], *(line for line in brief if re.match(r"^\W*Issues?:", line, re.I))]
        lane.tickets = [i for i in ids if any(re.search(rf"(?<![\w/.-]){re.escape(i)}(?!\w)", line) for line in named)]
        release(lane, brief[first], log, git)
    for name in [*idle, *given]:
        if name not in [lane.name for lane in lanes]:
            raise BadInput(f"there is no lane {name} in lanes/lanes.conf.")
    return lanes


def release(lane: Lane, header: str, log: list[Line], git: Git) -> None:
    """A lane is free once a line newer than its brief accepts its slice. Its paths wait until the base has the work."""
    day, clock = re.search(r"\d{4}-\d\d-\d\d", header), re.search(r"\b\d\d:\d\d\b", header)
    stamp = f"{day.group()} {clock.group()}" if day and clock else ""
    word = re.compile(rf"(?<![\w-]){re.escape(same(lane.slice))}(?![\w-])")
    lines = [e for e in log if lane.slice and stamp and e.time >= stamp and word.search(e.slice)]
    if lines and lines[-1].verdict == "accepted":
        lane.busy, lane.tickets = False, []
        lane.holds = not git.in_base(lines[-1].tip)
        lane.note = f"free: accepted ({lines[-1].where})" + (", and its work is not in the base yet" if lane.holds else "")
