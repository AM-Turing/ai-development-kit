#!/usr/bin/env python3
"""ticket_graph.py --product DIR --planning DIR --base COMMIT [--feature NAME]... [--capacity N]
                [--paths FEATURE/NN=PATH,PATH]... [--hold FEATURE/NN=reason]... [--idle LANE]...
                [--lane-paths LANE=PATH,PATH]... [--json]

Says which tickets are done, blocked or ready, which ready ones can run at the same time, and which user stories
still lack an accepted ticket, with the file and line that prove it. It reads the tickets `to-tickets` wrote
(.scratch/FEATURE/issues/NN-slug.md), LOG.md and the lane briefs, and writes to stdout and nowhere else.
Standard library and git only, no network. The same input gives the same output.

--product     the repository that holds .scratch/ and docs/agents/
--planning    the folder that holds LOG.md and lanes/; for solo work, the product again
--base        the commit the next slice would start from
--feature     only this feature, and the features its tickets wait for (repeatable; default: all)
--capacity    the most lanes that may run at one time, busy ones included (solo: 1). Without it, nothing is recommended
--paths       what a ticket would change. Without it, a ticket is never recommended beside another
--hold        a ticket that must wait, and why
--idle        a lane that is not running, whatever its brief says
--lane-paths  the paths a lane holds, when its brief does not say them in a form this can read

Done means: the last line about the ticket in LOG.md (or archive/LOG-*.md) is
`validated SLICE_ID (FEATURE/NN, all) at COMMIT: accepted`, and that commit and every other accepted slice of the
ticket are in the base. A label, a ticked box, a lane's own close and a line that says `part` do not count.

Exit: 0 the tickets are readable, 1 a ticket or a link is wrong (each is listed with its file and line),
2 bad input. Only local Markdown tickets are read. Wayfinder maps and tickets are left out and named.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ROLES = ("needs-triage", "needs-info", "ready-for-agent", "ready-for-human", "wontfix")
FIELD = re.compile(r"^ {0,3}(?:[-*+]\s+)?(?:\*\*|__)?(Blocked by|Status|Covers|Type)\s*"
                   r"(?::\s*(?:\*\*|__)?|(?:\*\*|__)\s*:)\s*(.*)$", re.I)
BOX = re.compile(r"^\s*[-*+]\s+\[([ xX])\]\s*(.*)$")
BULLET = re.compile(r"^\s*[-*+]\s+(?!\[[ xX]\])(.+)$")
HEADING = re.compile(r"^ {0,3}(#+)\s+(.*?)\s*#*\s*$")
WAYFINDER = re.compile(r"^(?:wayfinder:)?(?:research|prototype|grilling|task)$", re.I)
NO_BLOCKER = re.compile(r"^(?:none|no blockers?|nothing)(?:\s*[.(,;:\u2013\u2014-]\D*)?$", re.I)
SPLIT = re.compile(r"(\s*(?:[,;&]|\band\b)\s*)", re.I)
REFERENCE = re.compile(r"\(([^()/,|]+)/(\d+)\s*,\s*([^(),|]*?)\s*\)")   # (FEATURE/NN, all|part)
VALIDATED = re.compile(r"(?:^|[|.;])\s*validated\s+(?P<slice>[^()|:]+?)\s*(?P<ref>\([^()]*\))?\s+at\s+"
                       r"(?P<tip>[0-9a-f]{7,64})(?:\s+\([^()]*\))*\s*:\s*(?P<verdict>.*)$", re.I)
Key = tuple[str, int]


class BadInput(Exception):
    """The command cannot start: exit 2."""


@dataclass
class Ticket:
    feature: str
    digits: str
    file: str
    title: str = ""
    status: str = ""
    blocked: list[tuple[int, str]] = field(default_factory=list)
    blockers: list[Key] = field(default_factory=list)
    covers: tuple[int, str] | None = None
    criteria: list[str] = field(default_factory=list)
    ticked: int = 0
    depth: int = 0
    lines: list[str] = field(default_factory=list)
    state: str = "open"
    reasons: list[str] = field(default_factory=list)   # why it has this state
    notes: list[str] = field(default_factory=list)     # what else the coordinator must know
    evidence: list[Line] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)   # accepted commits the base does not have
    better: str | None = None                          # a base that has them
    stale: bool = False

    @property
    def key(self) -> Key:
        return self.feature, int(self.digits)

    @property
    def id(self) -> str:
        return f"{self.feature}/{self.digits}"

    def at(self) -> str:
        return f"{self.file}:{self.blocked[0][0]}" if self.blocked else self.file


@dataclass
class Problem:
    feature: str
    kind: str
    files: list[str]
    message: str
    chain: list[str] = field(default_factory=list)


def split_lines(data: bytes) -> list[str]:
    return data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n").split("\n")


def same(text: str) -> str:
    """Two spellings of one title compare equal: case, spaces and Unicode form do not count."""
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def config(root: Path, name: str) -> list[str]:
    path = root / "docs/agents" / name
    try:
        return split_lines(path.read_bytes())
    except (OSError, UnicodeDecodeError):
        raise BadInput(f"cannot read docs/agents/{name} in {root}. The kit installs it: restore it, then run this "
                       "again.") from None


def check_tracker(root: Path) -> None:
    lines = config(root, "issue-tracker.md")
    named = next((m.group(1) for ln in lines if (m := re.match(r"^#\s*Issue tracker:\s*(.+?)\s*$", ln, re.I))), None)
    if named is None:
        raise BadInput("docs/agents/issue-tracker.md does not name the tracker. Its first heading must be "
                       "`# Issue tracker: Local Markdown`.")
    if not re.search(r"local.*markdown", named, re.I):
        raise BadInput(f"the tracker is {named}. This command reads only local Markdown tickets, so it needs each ticket "
                       "of the feature as a file in .scratch/FEATURE/issues/.")
    if ".scratch/" not in "\n".join(lines):
        raise BadInput("docs/agents/issue-tracker.md keeps the tickets somewhere other than .scratch/. "
                       "This command reads only .scratch/FEATURE/issues/.")


def read_labels(root: Path) -> dict[str, str]:
    """The project's label for each of the five roles, turned round: label -> role."""
    found: dict[str, str] = {}
    for line in config(root, "triage-labels.md"):
        cells = [c.strip().strip("`").strip() for c in line.strip().strip("|").split("|")]
        if len(cells) > 1 and cells[0] in ROLES and cells[1]:
            found[cells[0]] = cells[1]
    missing = [r for r in ROLES if r not in found]
    if missing:
        raise BadInput(f"docs/agents/triage-labels.md has no row for {', '.join(missing)}. Add it to the table.")
    roles: dict[str, str] = {}
    for role, label in found.items():
        if same(label) in roles:
            raise BadInput(f'docs/agents/triage-labels.md gives the label "{label}" to both {roles[same(label)]} and '
                           f"{role}. Give each role its own label.")
        roles[same(label)] = role
    return roles


def body(lines: list[str]):
    """Numbered lines of a ticket, without code blocks and without the comments at the end."""
    fence = ""
    for n, line in enumerate(lines, 1):
        mark = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if mark and not fence:
            fence = mark.group(1)
        elif mark and line.strip().startswith(fence) and not line.strip().strip(fence[0]):
            fence = ""
        elif not fence:
            if re.match(r"^##\s+Comments\s*$", line, re.I):
                return
            yield n, line


def criteria_of(lines: list[str]) -> tuple[list[str], int]:
    boxes = [m for _, line in body(lines) if (m := BOX.match(line))]
    return [" ".join(m.group(2).split()) for m in boxes], sum(m.group(1) != " " for m in boxes)


def read_ticket(t: Ticket, lines: list[str], roles: dict[str, str], bad) -> bool:
    """Fill the ticket and report what is wrong with it. False means it is a Wayfinder ticket."""
    rows = list(body(lines))
    fields: dict[str, list[tuple[int, str]]] = {}
    for i, (n, line) in enumerate(rows):
        m = FIELD.match(line)
        if not m:
            continue
        name, value = m.group(1).lower(), m.group(2).strip()
        fields.setdefault(name, []).append((n, value))
        if name != "blocked by":
            continue
        for later, text in rows[i + 1:]:   # a list under the field, or a value that wraps
            bullet = BULLET.match(text)
            if FIELD.match(text) or HEADING.match(text) or BOX.match(text) or (not text.strip() and fields[name][-1][1]):
                break
            if bullet:
                fields[name].append((later, bullet.group(1).strip()))
            elif text.strip():
                fields[name][-1] = (fields[name][-1][0], f"{fields[name][-1][1]} {text.strip()}".strip())
    if any(WAYFINDER.match(v.strip("`* ")) for _, v in fields.get("type", [])) or any(
            re.match(r"^##\s+Question\s*$", line, re.I) for _, line in rows):
        return False

    head = next(((n, m.group(2)) for n, line in rows if (m := HEADING.match(line)) and len(m.group(1)) == 1), None)
    m = re.match(r"^(\d+)\s*(?::|\s[\u2013\u2014-]\s)\s*(.+)$", head[1]) if head else None
    t.title = m.group(2) if m else head[1] if head else Path(t.file).stem
    if m and int(m.group(1)) != int(t.digits):
        bad("number", [f"{t.file}:{head[0]}"], f"the heading says {m.group(1)} and the file name says {t.digits}. "
            "Make them the same.")
    t.lines = lines
    t.criteria, t.ticked = criteria_of(lines)
    t.covers = next(iter(fields.get("covers", [])), None)

    count = sum(1 for _, line in rows if (m := FIELD.match(line)) and m.group(1).lower() == "blocked by")
    values = [(n, v) for n, v in fields.get("blocked by", []) if v]
    if not count:
        bad("blocked-by", [t.file], "no `Blocked by:` line. Add one that names the blocking tickets, or says None.")
    elif count > 1:
        bad("blocked-by", [t.file], "two `Blocked by:` lines. Keep one.")
    elif not values:
        bad("blocked-by", [f"{t.file}:{fields['blocked by'][0][0]}"],
            "the `Blocked by:` line is empty. Name the blocking tickets, or write None.")
    else:
        t.blocked = values

    status = fields.get("status", [])
    known = ", ".join(sorted(roles, key=lambda label: ROLES.index(roles[label])))
    if not status:
        bad("status", [t.file], f"no `Status:` line. Add one with a label from docs/agents/triage-labels.md: {known}.")
    elif len(status) > 1:
        bad("status", [t.file], "two `Status:` lines. Keep one.")
    else:
        label = status[0][1].strip("`*_ ")
        t.status = roles.get(same(label), "")
        if not t.status:
            bad("status", [f"{t.file}:{status[0][0]}"], f'the status "{label}" is not a label in '
                f"docs/agents/triage-labels.md. Use one of: {known}.")
    return True


class Tickets:
    """Every ticket under .scratch/, with the links between them resolved."""

    def __init__(self, root: Path, roles: dict[str, str]):
        self.root, self.roles = root, roles
        self.by_key: dict[Key, list[Ticket]] = {}
        self.wayfinder: dict[Key, str] = {}
        self.problems: list[Problem] = []
        self.notes: list[tuple[str, str]] = []
        self.features: list[str] = []
        scratch = root / ".scratch"
        if not scratch.is_dir():
            raise BadInput(f"no .scratch/ folder in {root}, so there are no tickets to read. `to-tickets` writes them there.")
        for folder in sorted(p for p in scratch.iterdir() if p.is_dir()):
            self.read_feature(folder)
        for t in self.all():
            self.link(t)

    def all(self) -> list[Ticket]:
        return [t for key in sorted(self.by_key) for t in self.by_key[key]]

    def read_feature(self, folder: Path) -> None:
        name, where = folder.name, f".scratch/{folder.name}"
        if (folder / "map.md").exists() and not (folder / "spec.md").exists():
            self.notes.append((name, f"{where} is a Wayfinder map (map.md and no spec.md), so it is left out."))
            return
        if not (folder / "issues").is_dir():
            return
        self.features.append(name)
        for path in sorted((folder / "issues").glob("*.md")):
            file = f"{where}/issues/{path.name}"
            m = re.match(r"^(\d+)(?:-.*)?\.md$", path.name)

            def bad(kind, files, message):
                self.problems.append(Problem(name, kind, files, message))
            if not m:
                bad("name", [file], "a ticket file is named NN-slug.md. Rename it, or move it out of issues/.")
                continue
            t = Ticket(name, m.group(1), file)
            try:
                lines = split_lines(path.read_bytes())
            except (OSError, UnicodeDecodeError):
                bad("read", [file], "the file cannot be read as UTF-8 text. Save it as UTF-8.")
                self.by_key.setdefault(t.key, []).append(t)
                continue
            if read_ticket(t, lines, self.roles, bad):
                self.by_key.setdefault(t.key, []).append(t)
            else:
                self.wayfinder[t.key] = file
                self.notes.append((name, f"{file} is a Wayfinder ticket, so it is left out."))
        for key, twins in sorted(self.by_key.items()):
            if key[0] == name and len(twins) > 1:
                self.problems.append(Problem(name, "duplicate", [t.file for t in twins],
                                             "these tickets have the same number. Renumber one, and correct every "
                                             "`Blocked by:` line that means it."))

    def resolve(self, t: Ticket, text: str) -> tuple[Key | None, list[str], str]:
        """One reference: the ticket it names, or the other files in question and what is wrong."""
        ref = text.strip().strip("`*_ ").rstrip(".").strip("`*_ ")
        if m := re.match(r"^\[([^\]]*)\]\(([^)\s]+)\)$", ref):
            ref = m.group(2) if m.group(2).endswith(".md") else m.group(1)
        feature = t.feature
        if ref.endswith(".md"):
            parts = ref[:-3].split("/")
            feature = parts[-3] if len(parts) > 2 and parts[-2] == "issues" and parts[-3] not in (".", "..") else feature
            ref = parts[-1]
        elif (m := re.match(r"^([^/]+)/#?(\d+\b.*)$", ref)) and m.group(1) in self.features:
            feature, ref = m.group(1), m.group(2)
        stems = [o for o in self.all() if o.feature == feature and same(Path(o.file).stem) == same(ref)]
        if len(stems) == 1:
            return stems[0].key, [], ""
        m = re.match(r"^(?:(?:ticket|issue)\s+)?#?(\d+)(?:\s*:\s*(.+)|\s+[\u2013\u2014-]\s+(.+)|\s*\(.*\))?$", ref, re.I)
        if m:
            key, title = (feature, int(m.group(1))), m.group(2) or m.group(3)
            if key in self.wayfinder:
                return None, [self.wayfinder[key]], "is a Wayfinder ticket: it holds a question, not work to build"
            if key not in self.by_key:
                return None, [], f"names no ticket in {feature}"
            other = self.by_key[key][0]
            if title and len(self.by_key[key]) == 1 and same(title) != same(other.title):
                return None, [other.file], f'does not match: {other.id} is titled "{other.title}"'
            return key, [], ""
        titled = [o for o in self.all() if o.feature == feature and same(o.title) == same(ref)]
        if len(titled) > 1:
            return None, [o.file for o in titled], "is the title of more than one ticket. Use the number"
        return (titled[0].key, [], "") if titled else (None, [], f"names no ticket in {feature}")

    def link(self, t: Ticket) -> None:
        if len(t.blocked) == 1 and NO_BLOCKER.match(t.blocked[0][1].strip("`*_ ")):
            return
        found: list[Key] = []
        for line, value in t.blocked:
            pieces = SPLIT.split(value)   # titles hold commas too, so the longest piece that names a ticket wins
            i = 0
            while i < len(pieces):
                if not pieces[i].strip():
                    i += 2
                    continue
                for end in range(len(pieces), i, -2):
                    key, files, wrong = self.resolve(t, "".join(pieces[i:end]))
                    if key:
                        break
                if not key:
                    self.problems.append(Problem(t.feature, "link", [f"{t.file}:{line}", *files],
                                                 f'{t.id} is blocked by "{pieces[i].strip()}", which {wrong}. '
                                                 f"Correct the `Blocked by:` line."))
                    break
                if key == t.key:
                    self.problems.append(Problem(t.feature, "self", [f"{t.file}:{line}"],
                                                 f"{t.id} names itself as its blocker. Remove that link."))
                elif key not in found:
                    found.append(key)
                i = end + 1
        t.blockers = sorted(found)

    def select(self, features: list[str]) -> list[Ticket]:
        """The tickets of these features and of every feature they wait for, dependencies first."""
        for name in features:
            if name not in self.features:
                raise BadInput(f"no tickets for a feature named {name}. .scratch/ has: {', '.join(self.features) or 'none'}.")
        need = set(features or self.features)
        while more := {k[0] for t in self.all() if t.feature in need for k in t.blockers} - need:
            need |= more
        self.problems = [p for p in self.problems if p.feature in need]
        self.notes = [n for n in self.notes if n[0] in need or not features]
        chosen = [t for t in self.all() if t.feature in need]
        self.cycles(chosen)
        if self.problems:
            self.problems.sort(key=lambda p: (p.files, p.kind, p.message))
            return []
        left = list(chosen)
        depth: dict[Key, int] = {}
        while left:   # no cycles here, so every round places at least one ticket
            for t in [t for t in left if all(b in depth for b in t.blockers)]:
                depth[t.key] = t.depth = 1 + max((depth[b] for b in t.blockers), default=0)
            left = [t for t in left if t.key not in depth]
        return sorted(chosen, key=lambda t: (t.depth, t.key))

    def cycles(self, chosen: list[Ticket]) -> None:
        told: set[Key] = set()
        for t in chosen:
            if t.key in told:
                continue
            came: dict[Key, Key] = {}
            queue, back = [t.key], None
            while queue and back is None:   # breadth first: the shortest way from this ticket back to itself
                here = queue.pop(0)
                for b in self.by_key[here][0].blockers:
                    if b == t.key:
                        back = here
                        break
                    if b not in came:
                        came[b] = here
                        queue.append(b)
            if back is None:
                continue
            path = [back]
            while path[-1] != t.key:
                path.append(came[path[-1]])
            path.reverse()
            told.update(path)
            ring = [self.by_key[k][0] for k in path]
            chain = [r.id for r in ring] + [t.id]
            steps = ", ".join(f"{a} is blocked by {b}" for a, b in zip(chain, chain[1:]))
            self.problems.append(Problem(t.feature, "cycle", [r.at() for r in ring],
                                         f"a circle: {steps}. None of them can start. Remove one of these links.", chain))


class Git:
    """Read-only git in the product repository: no index refresh, no fetch, no settings from a calling hook."""

    def __init__(self, root: Path, base: str):
        self.root = root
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
        return (f"{', '.join(t[:9] for t in gone)} is not a commit in the product. If it was amended, validate the slice "
                "again at the new commit.")
    better = git.holds_all(tips)
    names = ", ".join(t[:9] for t in tips)
    return (f"{names} is not in the base. Base {better[:12]} has it." if better else
            f"{names} is not in the base, and no single commit has both. Join them first (join-branches).")


def judge(t: Ticket, log: list[Line], git: Git) -> None:
    """What the acceptance lines say. The last line decides; every accepted slice must be in the base."""
    t.evidence = [e for e in log if e.key == t.key]
    if not t.evidence:
        return
    last = t.evidence[-1]
    if last.verdict == "unclear":
        t.state = "unknown"
        t.reasons.append(f"{last.where} names this ticket and cannot be read. Add a line of the form `validated SLICE_ID "
                         f"({t.id}, all) at COMMIT: accepted`, or `sent back: REASON`.")
        return
    latest = {e.slice: e for e in t.evidence if e.verdict != "unclear"}
    t.missing = sorted({e.tip for e in latest.values() if e.verdict == "accepted" and not git.in_base(e.tip)})
    whole = last.verdict == "accepted" and last.scope == "all"
    if last.verdict == "sent back":
        t.notes.append(f"its last slice was sent back ({last.where})")
    elif not whole:
        t.notes.append(f"accepted in part ({last.where}): it is done when a later line says all")
    if t.missing:
        t.state = "accepted-not-in-base" if whole else "blocked"
        t.better = git.holds_all(t.missing)
        t.reasons.append(outside(git, t.missing))
    elif whole:
        t.state = "done"


def check_text(t: Ticket, git: Git, spec: list[str] | None) -> None:
    """Text a brief must carry, and text that changed after the ticket was accepted."""
    if t.state in ("done", "accepted-not-in-base"):
        when = t.evidence[-1]
        spec_file = f".scratch/{t.feature}/spec.md"
        checks = [("the ticket's criteria", t.file, criteria_of(t.lines)[0], lambda old: criteria_of(old)[0])]
        if spec is not None:
            checks.append((spec_file, spec_file, tidy(spec), tidy))
        for what, path, now, read in checks:
            old = git.text_at(path, when.time)
            if old is None:
                t.notes.append(f"cannot tell whether {what} changed after the acceptance: the base has no copy from then")
            elif read(old) != now:
                t.stale = True
                t.notes.append(f"stale evidence: {what} changed after {when.time} ({when.where}). Check it again")
    elif t.file not in git.files:
        t.notes.append("this file is not in the base, so the brief must carry its text")
    elif tidy(git.text(git.base, t.file) or []) != tidy(t.lines):
        t.notes.append("this file differs from the copy in the base, so the brief must carry its text")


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
    sys.dont_write_bytecode = True
    from brief_check import HEADER, body_of   # the brief's first line and its result packet, read in one place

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


WHY_NOT = {"needs-triage": "nobody has checked it yet", "needs-info": "it waits for an answer",
           "ready-for-human": "a person does this one", "wontfix": "it will not be built"}
WAITS = {"wontfix": "will not be built. Remove the link or change that ticket", "ready": "can start now",
         "accepted-not-in-base": "is accepted", "blocked": "is blocked too", "active": "is in a lane now",
         "held": "is on hold", "not-ready": "is not ready for an agent", "unknown": "has a log line that cannot be read"}


def place(chosen: list[Ticket], lanes: list[Lane], holds: dict[Key, str], git: Git) -> None:
    """Give every ticket the acceptance lines did not settle its state. Blockers come first in the list."""
    by_key = {t.key: t for t in chosen}
    for t in chosen:
        for b in (by_key[k] for k in t.blockers):
            if b.stale:
                t.notes.append(f"the evidence for its blocker {b.id} is stale")
        if t.state in ("done", "accepted-not-in-base", "unknown"):
            continue
        waits = [by_key[k] for k in t.blockers if by_key[k].state != "done"]
        for b in waits:
            t.reasons.append(f"waits for {b.id}, which " + (WAITS["wontfix"] if b.status == "wontfix" else WAITS[b.state]))
        if waits and all(b.state == "accepted-not-in-base" for b in waits):
            tips = sorted({tip for b in waits for tip in b.missing} | set(t.missing))
            t.better = git.holds_all(tips)
            t.reasons.append(outside(git, tips))
        at = [lane for lane in lanes if t.id in lane.tickets]
        t.reasons += [f"lane {lane.name} has it ({lane.where})" for lane in at]
        if t.key in holds:
            t.reasons.append(f"on hold: {holds[t.key]}")
        if t.status != "ready-for-agent":
            t.reasons.append(f"its status is {t.status}: {WHY_NOT[t.status]}")
        t.state = ("active" if at else "blocked" if waits or t.state == "blocked" else "held" if t.key in holds
                   else "ready" if t.status == "ready-for-agent" else "not-ready")


def recommend(chosen: list[Ticket], lanes: list[Lane], paths: dict[Key, list[str]],
              capacity: int | None) -> tuple[list[str], list[tuple[str, str]]]:
    """Ready tickets that can run at the same time, first in order first, and why each other one was left out."""
    ready = [t for t in chosen if t.state == "ready"]
    if capacity is None:
        return [], [(t.id, "no --capacity given") for t in ready]
    busy = [lane for lane in lanes if lane.busy]
    taken = [(f"lane {lane.name}", p) for lane in lanes if lane.holds for p in lane.paths]
    unread = [lane.name for lane in lanes if lane.holds and not lane.paths]
    picks: list[str] = []
    left: list[tuple[str, str]] = []
    for t in ready:
        mine = paths.get(t.key)
        clash = next(((who, both) for who, p in taken for m in mine or [] if (both := overlap(m, p)) is not None), None)
        if mine is None:
            why = "paths not stated"
        elif clash:
            why = f"{clash[0]} has {clash[1]}"
        elif unread:
            why = f"the paths of lane {', '.join(unread)} cannot be read. Give them with --lane-paths"
        elif len(busy) + len(picks) >= capacity:
            why = f"no free lane: {len(busy)} busy, {len(picks)} recommended, capacity {capacity}"
        else:
            picks.append(t.id)
            taken += [(t.id, m) for m in mine]
            continue
        left.append((t.id, why))
    if not picks and not busy and not any(lane.holds for lane in lanes):
        alone = next((t.id for t in ready if t.key not in paths), None)   # nothing runs beside it, so nothing can clash
        if alone:
            return [alone], [row for row in left if row[0] != alone]
    return picks, left


def trace(tickets: Tickets, chosen: list[Ticket], specs: dict[str, list[str] | None]) -> list[dict]:
    """Which ticket covers which user story, from the optional `Covers:` lines."""
    out: list[dict] = []
    for name, spec in specs.items():
        mine = [t for t in chosen if t.feature == name]
        numbers: list[int] = []
        inside = False
        for line in spec or []:
            if m := HEADING.match(line):
                inside = same(m.group(2)) == "user stories" if len(m.group(1)) <= 2 else inside
            elif inside and (m := re.match(r"^ {0,3}(\d+)[.)]\s", line)):
                numbers.append(int(m.group(1)))
        fault = ("has no spec.md" if spec is None else "has no numbered list under `## User Stories` in spec.md"
                 if not numbers else "uses a story number more than once in spec.md" if len(set(numbers)) < len(numbers) else "")
        if fault:
            tickets.notes.append((name, f"{name} {fault}, so its stories are not traced."))
            continue
        covers: dict[str, set[int]] = {}
        for t in mine:
            text = re.sub(r"\b(?:user )?stor(?:y|ies)\b|\band\b|[`*#.]", " ", t.covers[1] if t.covers else "", flags=re.I)
            spans = re.findall(r"(\d+)(?:\s*[-\u2013]\s*(\d+))?", text)
            wild = any(b and not 0 <= int(b) - int(a) < 1000 for a, b in spans)
            if not spans or wild or not re.fullmatch(r"[\d\s,;\u2013-]+", text):
                t.notes.append("not traced to a story: " + ("its `Covers:` line is not a list of story numbers" if t.covers
                                                            else "it has no `Covers:` line"))
                continue
            covers[t.id] = {n for a, b in spans for n in range(int(a), int(b or a) + 1)}
            for n in sorted(covers[t.id] - set(numbers)):
                t.notes.append(f"its `Covers:` line names story {n}, which spec.md does not have")
        state = {t.id: t.state for t in mine}
        for n in sorted(numbers):
            by = [i for i in covers if n in covers[i]]
            out.append({"feature": name, "number": n, "tickets": by, "state": "uncovered" if not by else
                        "accepted" if all(state[i] == "done" for i in by) else "open"})
    return out


def pairs(rows: list[str], name: str, need: str) -> list[tuple[str, str]]:
    out = []
    for row in rows:
        left, sep, right = row.partition("=")
        if not sep or not left.strip() or not right.strip():
            raise BadInput(f"{name} {row}: write it as {need}.")
        out.append((left.strip(), right.strip()))
    return out


def ticket_key(chosen: list[Ticket], text: str, name: str) -> Key:
    feature, _, number = text.rpartition("/")
    found = [t.key for t in chosen if number.isdecimal() and t.key == (feature, int(number))]
    if not found:
        raise BadInput(f"{name}: there is no ticket {text}. Write it as FEATURE/NN.")
    return found[0]


def analyze(o: argparse.Namespace) -> dict:
    product, planning = Path(o.product), Path(o.planning)
    for name, path in (("--product", product), ("--planning", planning)):
        if not path.is_dir():
            raise BadInput(f"{name}: there is no folder {path}.")
    if not (planning / "LOG.md").is_file():
        raise BadInput(f"no LOG.md in {planning}. It holds the acceptance lines. For solo work, give the product as --planning.")
    if o.capacity is not None and not (o.capacity.isdecimal() and int(o.capacity) > 0):
        raise BadInput(f"--capacity {o.capacity}: give the most lanes that may run at one time, 1 or more.")
    check_tracker(product)
    tickets = Tickets(product, read_labels(product))
    git = Git(product, o.base)
    chosen = tickets.select(o.feature)
    if tickets.problems:
        return {"valid": False, "problems": [{"kind": p.kind, "files": p.files, "message": p.message, "chain": p.chain}
                                             for p in tickets.problems]}
    paths: dict[Key, list[str]] = {}
    for ref, text in pairs(o.paths, "--paths", "FEATURE/NN=PATH,PATH"):
        paths.setdefault(ticket_key(chosen, ref, "--paths"), []).extend(path_list(text))
    holds = {ticket_key(chosen, ref, "--hold"): why for ref, why in pairs(o.hold, "--hold", "FEATURE/NN=reason")}
    given = {lane: path_list(text) for lane, text in pairs(o.lane_paths, "--lane-paths", "LANE=PATH,PATH")}

    log = read_log(planning)
    features = sorted({t.feature for t in chosen})
    specs: dict[str, list[str] | None] = {}
    for name in features:
        path = product / ".scratch" / name / "spec.md"
        try:
            specs[name] = split_lines(path.read_bytes()) if path.is_file() else None
        except (OSError, UnicodeDecodeError):
            raise BadInput(f"cannot read .scratch/{name}/spec.md as UTF-8 text.") from None
    lanes = read_lanes(planning, [t.id for t in chosen], log, git, o.idle, given)
    for t in chosen:
        judge(t, log, git)
        check_text(t, git, specs[t.feature])
    place(chosen, lanes, holds, git)
    picks, left = recommend(chosen, lanes, paths, int(o.capacity) if o.capacity else None)
    stories = trace(tickets, chosen, specs)
    known = {t.key for t in chosen}
    notes = [n for _, n in tickets.notes]
    notes += [f"{e.where} names {e.key[0]}/{e.key[1]:02d}, and there is no such ticket."
              for e in log if e.key and e.key[0] in features and e.key not in known]
    if not (planning / "lanes/lanes.conf").is_file():
        notes.append("There is no lanes/lanes.conf in the planning folder, so no running lane was read.")
    ids = {t.key: t.id for t in chosen}
    return {
        "valid": True, "base": git.base, "capacity": int(o.capacity) if o.capacity else None,
        "tickets": [{
            "id": t.id, "title": t.title, "file": t.file, "status": t.status, "state": t.state,
            "blocked_by": [ids[b] for b in t.blockers], "reasons": t.reasons, "notes": t.notes, "base_that_works": t.better,
            "evidence": [{"where": e.where, "time": e.time, "slice": e.slice.upper(), "scope": e.scope, "commit": e.tip,
                          "verdict": e.verdict} for e in t.evidence],
            "criteria": {"total": len(t.criteria), "ticked": t.ticked}, "paths": paths.get(t.key)} for t in chosen],
        "recommended": picks, "not_recommended": [{"id": i, "reason": why} for i, why in left],
        "lanes": [{"lane": x.name, "brief": x.where, "slice": x.slice, "busy": x.busy, "paths": x.paths if x.holds else [],
                   "tickets": x.tickets, "note": x.note} for x in lanes],
        "stories": stories, "notes": notes}


GROUPS = (("ready", "Can start now"), ("active", "In a lane now"), ("accepted-not-in-base", "Accepted, but not in this base"),
          ("unknown", "Cannot tell"), ("held", "On hold"), ("not-ready", "Not ready for an agent"), ("blocked", "Blocked"),
          ("done", "Done"))


def plain(text: str) -> str:
    """A title or a file name cannot move the cursor or color the terminal."""
    return "".join(c if c == "\n" or unicodedata.category(c) != "Cc" else "?" for c in text)


def report(d: dict) -> str:
    if not d["valid"]:
        out = [f"{len(d['problems'])} problem(s). Fix them first: no ticket is recommended until the links are right."]
        for p in d["problems"]:
            out += ["", *p["files"], f"  {p['message']}"]
        return plain("\n".join(out))
    out = [f"Base {d['base'][:12]}. {len(d['tickets'])} ticket(s)."]
    for state, name in GROUPS:
        rows = [t for t in d["tickets"] if t["state"] == state]
        out += ["", f"{name}: {len(rows)}"] if rows else []
        for t in rows:
            out.append(f"  {t['id']}  {t['title']}  [{t['file']}]")
            if state in ("done", "accepted-not-in-base"):
                last = t["evidence"][-1]
                out.append(f"      accepted at {last['commit'][:9]}, {last['where']}")
            out += [f"      {text}" for text in t["reasons"] + t["notes"]]
            if state != "done" and t["criteria"]["ticked"]:
                out.append(f"      {t['criteria']['ticked']} of {t['criteria']['total']} boxes are ticked. A box is not proof")
    if d["capacity"] is None:
        out += ["", "Recommended: nothing yet. Give --capacity, the most lanes that may run at one time."]
    else:
        out += ["", f"Recommended: {', '.join(d['recommended']) or 'none'}"]
        out += [f"  not {e['id']}: {e['reason']}" for e in d["not_recommended"]]
    if d["lanes"]:
        out += ["", "Lanes"]
        for x in d["lanes"]:
            text = x["note"] or f"busy with {x['slice'] or 'a slice its brief does not name'} ({x['brief']})"
            held = f". Holds {', '.join(x['paths'])}" if x["paths"] else ". Its paths cannot be read" if x["busy"] else ""
            out.append(f"  {x['lane']}  {text}{held}")
    for name in sorted({s["feature"] for s in d["stories"]}):
        mine = [s for s in d["stories"] if s["feature"] == name]
        out += ["", f"User stories of {name}: {sum(s['state'] == 'accepted' for s in mine)} of {len(mine)} accepted"]
        out += [f"  open: {s['number']} ({', '.join(s['tickets'])})" for s in mine if s["state"] == "open"]
        bare = ", ".join(str(s["number"]) for s in mine if s["state"] == "uncovered")
        out += [f"  uncovered: {bare}"] if bare else []
    return plain("\n".join(out + ([""] if d["notes"] else []) + d["notes"]))


class Parser(argparse.ArgumentParser):
    def error(self, message: str):
        raise BadInput(f"{message}. Run it with --help to see the arguments.")


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    argv = sys.argv[1:] if argv is None else argv
    ap = Parser(description="Which tickets are done, blocked or ready (read-only).")
    ap.add_argument("--product", required=True, help="the repository with .scratch/ and docs/agents/")
    ap.add_argument("--planning", required=True, help="the folder with LOG.md; for solo work, the product again")
    ap.add_argument("--base", required=True, help="the commit the next slice would start from")
    ap.add_argument("--feature", action="append", default=[], help="only this feature and what it waits for")
    ap.add_argument("--capacity", help="the most lanes that may run at one time, busy ones included")
    ap.add_argument("--paths", action="append", default=[], help="FEATURE/NN=PATH,PATH: what a ticket would change")
    ap.add_argument("--hold", action="append", default=[], help="FEATURE/NN=reason: do not start this ticket")
    ap.add_argument("--idle", action="append", default=[], help="a lane that is not running, whatever its brief says")
    ap.add_argument("--lane-paths", action="append", default=[], help="LANE=PATH,PATH: use these, not the brief's")
    ap.add_argument("--json", action="store_true", help="one JSON object instead of the report")
    try:
        o = ap.parse_args(argv)
        result = analyze(o)
    except BadInput as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False) if "--json" in argv else f"ticket_graph: {e}")
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=1) if o.json else report(result))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
