#!/usr/bin/env python3
"""ticket_graph.py --product DIR --planning DIR --base COMMIT [--feature NAME]... [--json]

Reads the tickets `to-tickets` wrote (.scratch/FEATURE/issues/NN-slug.md) and checks the links between them.
Read-only: it writes to stdout and nowhere else. Standard library and git only, no network.

--product   the repository that holds .scratch/ and docs/agents/
--planning  the folder that holds LOG.md; for solo work, the product again
--base      the commit the next slice would start from
--feature   only this feature, and the features its tickets wait for (repeatable; default: all)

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
from pathlib import Path

ROLES = ("needs-triage", "needs-info", "ready-for-agent", "ready-for-human", "wontfix")
FIELD = re.compile(r"^ {0,3}(?:[-*+]\s+)?(?:\*\*|__)?(Blocked by|Status|Covers|Type)\s*"
                   r"(?::\s*(?:\*\*|__)?|(?:\*\*|__)\s*:)\s*(.*)$", re.I)
BOX = re.compile(r"^\s*[-*+]\s+\[([ xX])\]\s*(.*)$")
BULLET = re.compile(r"^\s*[-*+]\s+(?!\[[ xX]\])(.+)$")
HEADING = re.compile(r"^ {0,3}(#+)\s+(.*?)\s*#*\s*$")
WAYFINDER = re.compile(r"^(?:wayfinder:)?(?:research|prototype|grilling|task)$", re.I)
NO_BLOCKER = re.compile(r"^(?:none|no blockers?|nothing)(?:\s*[.(,;:\u2013\u2014-]\D*)?$", re.I)
SPLIT = re.compile(r"(\s*(?:[,;&]|\band\b)\s*)", re.I)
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
        raise BadInput(f"cannot read docs/agents/{name} in {root}. The kit installs it: restore it, then run this again.") from None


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

    def __init__(self, root: Path):
        self.root = root
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") or k.startswith("GIT_CONFIG_")}
        self.env.update(GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0", LC_ALL="C")

    def run(self, *args: str) -> bytes | None:
        """The output, or None when git says no."""
        r = subprocess.run(["git", "-C", str(self.root), *args], capture_output=True, env=self.env)
        return r.stdout if r.returncode == 0 else None

    def commit(self, name: str) -> str | None:
        out = self.run("rev-parse", "--verify", "--quiet", "--end-of-options", f"{name}^{{commit}}")
        return out.decode().strip() if out else None


def analyze(o: argparse.Namespace) -> dict:
    product, planning = Path(o.product), Path(o.planning)
    for name, path in (("--product", product), ("--planning", planning)):
        if not path.is_dir():
            raise BadInput(f"{name}: there is no folder {path}.")
    if not (planning / "LOG.md").is_file():
        raise BadInput(f"no LOG.md in {planning}. It holds the acceptance lines. For solo work, give the product as --planning.")
    check_tracker(product)
    tickets = Tickets(product, read_labels(product))
    git = Git(product)
    if git.run("rev-parse", "--git-dir") is None:
        raise BadInput(f"{product} is not a git repository git can read.")
    base = git.commit(o.base)
    if base is None:
        raise BadInput(f"--base: {o.base} is not a commit in {product}.")
    chosen = tickets.select(o.feature)
    if tickets.problems:
        return {"valid": False, "problems": [{"kind": p.kind, "files": p.files, "message": p.message, "chain": p.chain}
                                             for p in tickets.problems]}
    ids = {t.key: t.id for t in chosen}
    return {"valid": True, "base": base, "notes": [n for _, n in tickets.notes],
            "tickets": [{"id": t.id, "title": t.title, "file": t.file, "status": t.status,
                         "blocked_by": [ids[b] for b in t.blockers]} for t in chosen]}


def report(d: dict) -> str:
    if not d["valid"]:
        out = [f"{len(d['problems'])} problem(s). Fix them first: no ticket is recommended until the links are right."]
        for p in d["problems"]:
            out += ["", *p["files"], f"  {p['message']}"]
        return "\n".join(out)
    out = [f"Base {d['base'][:12]}"]
    out += [f"{t['id']}  {t['title']}" + (f"  (blocked by {', '.join(t['blocked_by'])})" if t["blocked_by"] else "")
            for t in d["tickets"]]
    return "\n".join(out + d["notes"])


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
