#!/usr/bin/env python3
"""owner_report.py - the owner's morning or evening report as one phone page.

  owner_report.py draft --kind morning|evening --since "YYYY-MM-DD HH:MM" --notes NOTES.json [sources]
  owner_report.py build --notes NOTES.json --out OUT_DIR

draft   reads the sources and writes NOTES.json: the facts, and the few fields only a person or the
        coordinator can write, marked TODO. It refuses to overwrite notes someone has edited.
build   reads the sources again, so every count is from now and not from the draft, and writes
        OUT_DIR/index.html and OUT_DIR/shots/*. It exits 2 and names each field that still says TODO.

Sources (draft stores them in the notes, build reuses them):
  --register FILE    decision register (decisions.py): open cards, what was settled, coordinator calls
  --lane-root DIR    status.log of each lane: closes; DIR/coordinator: gate summaries and reviews
  --state FILE       STATE.md: the Lanes table
  --repo PATH        product checkout; repeat it. Merges are the times its main branch moved by a merge
  --main NAME        name of the main branch (default main)

Written by hand in the notes: summary, needs, pages, news, lanes (words for each lane), settled and
calls (one plain sentence each), decisions (the register's text of each open one, to put in plain words;
the deadline, the default and the reply always come from the register), links ({"D-12": "https://..."}). Only <strong>, <em> and <code> pass through.
Each entry of pages is {"slice", "what", "link", "spec"}. spec is the SPEC.json its change page was built from
(owner_page.py): the report shows that page's numbered changes, marked words and BEFORE and AFTER pictures with
their outlines. "sections": ["c1"] shows only those. An entry with nothing to show says why in "no_pictures".
Check the page with owner_page.py --check OUT_DIR CHECK_DIR; owner_page.py --files OUT_DIR lists what to send.
Times are KIT_TZ (default America/New_York). Standard library only.

Why: the page was built by hand twice a day. Counts came from reading logs, one close with two lines was
counted twice, and a batch landed while the page was being written, so its text was already wrong.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import zlib
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
from owner_page import CSS, SpecError, esc, figure_html, pictures, validate, words_html  # noqa: E402

TODO = "TODO"
CLOSE = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2})\S* CLOSE lane=(\S+) slice=(\S+) state=(\S+) tip=(\S+)")
GATE = re.compile(r"main: exit (\d+); Modules: (\d+)/(\d+) finished, (\d+) failed; tests: (\d+), skipped: (\d+)")
MERGE = re.compile(r"^(\S+ \S+) \S+\|merge (\S+?):")
WORDS = ("title", "recommendation", "options", "pros", "cons", "product_impact", "timeline_impact", "assumes", "blocks")
STATES = {"DONE": "done", "UNFINISHED": "unfinished", "HOLD": "on hold"}
EXTRA = """
.card{border:1px solid var(--bd);border-left:6px solid var(--acc);border-radius:6px;padding:14px 16px;margin:0 0 22px;max-width:90ch}
.card p{margin:.5em 0}.rec{background:var(--ins);padding:8px 10px;border-radius:4px}
.card h4{margin:1.2em 0 .4em;font-size:16px}.card .narrow{margin:12px 0}
.card ul{margin:.3em 0;padding-left:1.2em}li{margin:.5em 0}.con,.meta{color:var(--soft)}.meta{font-size:14px}
.reply{display:inline-block;margin-top:6px;padding:8px 12px;border:2px solid var(--acc);font-weight:600}
.nums{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:0 0 18px}
.nums div{border-top:3px solid var(--acc);padding-top:8px}.nums b{display:block;font-size:34px;line-height:1}.nums span{font-size:14px;color:var(--soft)}
article{margin:0 0 40px;max-width:none}article>p,article>ul,article>ol{max-width:80ch}
table{border-collapse:collapse;width:100%;font-size:14px}th,td{border-bottom:1px solid var(--line);text-align:left;padding:6px 4px;vertical-align:top}
@media(max-width:600px){.nums{grid-template-columns:repeat(2,minmax(0,1fr))}thead{display:none}tr{display:grid;padding-block:10px;border-bottom:1px solid var(--line)}
td{display:flow-root;border:0;padding:3px 0;padding-inline-start:5em}td::before{content:attr(data-l);float:inline-start;width:4.5em;margin-inline-start:-5em;color:var(--soft)}}
"""


class ReportError(Exception):
    """A problem the caller can fix; printed as one line, exit 2."""


def zone() -> ZoneInfo:
    return ZoneInfo(os.environ.get("KIT_TZ", "America/New_York"))


def parse(text: str) -> datetime:
    return datetime.strptime(text.replace("T", " ")[:16], "%Y-%m-%d %H:%M")


def changed(path: Path) -> datetime:
    return datetime.fromtimestamp(path.stat().st_mtime, zone()).replace(tzinfo=None)


def clock(when: datetime) -> str:
    return when.strftime("%-I:%M %p")


def count(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else many or one + 's'}"


# ---- facts, read from the sources ----

def closes(root: Path, since: datetime) -> list[dict]:
    """One entry per close. A second line for the same lane, slice and tip corrects the first."""
    found: dict[tuple, dict] = {}
    for log in sorted(root.glob("*/status.log")):
        for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
            m = CLOSE.match(line)
            if m and parse(m[1]) >= since:
                found[(m[2], m[3], m[5])] = {"at": m[1], "lane": m[2], "slice": m[3], "state": m[4], "tip": m[5]}
    return sorted(found.values(), key=lambda c: c["at"])


def gates(root: Path, since: datetime) -> list[dict]:
    out = []
    for path in sorted(root.glob("coordinator/*/gate.md")):
        text = path.read_text(encoding="utf-8", errors="replace")
        m = GATE.search(text)
        if m and "DONE exit=" in text and changed(path) >= since:
            code, _done, modules, failed, tests, skipped = map(int, m.groups())
            out.append({"at": changed(path), "name": path.parent.name, "exit": code, "modules": modules,
                        "failed": failed, "tests": tests, "skipped": skipped})
    return sorted(out, key=lambda g: g["at"])


def reviews(root: Path, since: datetime) -> list[str]:
    return sorted(p.stem for p in root.glob("coordinator/review-*.md") if changed(p) >= since)


def merges(repos: list[str], main: str, since: datetime) -> list[dict]:
    out = []
    for repo in repos:
        run = subprocess.run(["git", "-C", repo, "reflog", "show", main, "--format=%gd|%gs", "--date=iso"],
                             capture_output=True, text=True, env={**os.environ, "TZ": str(zone())})
        if run.returncode:
            raise ReportError(f"--repo {repo}: git cannot read the history of {main}: {run.stderr.strip()[:200]}")
        for line in run.stdout.splitlines():
            m = MERGE.match(line.partition("@{")[2].replace("}|", "|", 1))
            if m and parse(m[1]) >= since:
                out.append({"at": m[1][:16], "repo": Path(repo).name, "branch": m[2]})
    return sorted(out, key=lambda x: x["at"])


def register(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def lanes(state: Path) -> list[dict]:
    """Rows of the table under "## Lanes", without the retired ones."""
    section = state.read_text(encoding="utf-8").partition("\n## Lanes")[2].partition("\n## ")[0]
    rows = [[c.strip() for c in line.strip().strip("|").split("|")] for line in section.splitlines() if line.startswith("|")]
    return [{"lane": r[0], "state": r[1], "slice": r[2]} for r in rows[2:] if len(r) > 2 and "RETIRED" not in r[1]]


def gather(src: dict) -> dict:
    since, root = parse(src["since"]), Path(src["lane_root"])
    reg = register(Path(src["register"]))
    recent = [d for d in reg if d["status"] in ("decided", "expired-default") and d.get("decided_at") and len(d["decided_at"]) >= 16
              and parse(d["decided_at"]) >= since]
    waiting = [d for d in reg if d["status"] == "open"]
    waiting.sort(key=lambda d: (not d.get("blocks"), d.get("answer_by") or "9999", d["id"]))
    return {"closes": closes(root, since), "gates": gates(root, since), "reviews": reviews(root, since),
            "merges": merges(src["repo"], src["main"], since), "open": waiting,
            "calls": [d for d in recent if d.get("decided_by") == "coordinator"],
            "defaults": [d for d in recent if d["status"] == "expired-default"],
            "settled": [d for d in recent if d.get("decided_by") in ("owner", "operator")],
            "lanes": lanes(Path(src["state"]))}


# ---- the notes ----

def draft(src: dict, kind: str, path: Path) -> None:
    if path.exists():
        old = json.loads(path.read_text(encoding="utf-8"))
        if old.pop("untouched", None) != fingerprint(old):
            raise ReportError(f"{path} has been edited; nothing was written. Build from it, or name another --notes file.")
    f = gather(src)
    listed = "; ".join(f"{c['at'][11:16]} {c['lane']} {c['slice']} {c['state']}" for c in f["closes"])
    notes = {
        "kind": kind, "sources": src,
        "summary": [f"{TODO}: what matters most, in one or two short paragraphs"],
        "needs": [], "pages": [],
        "news": [f"{TODO}: what changed, one line per result"],
        "decisions": {d["id"]: {**{k: d.get(k) for k in WORDS}, "title": f"{TODO}: {d['title']}",
                                "recommendation": f"{TODO}: {d.get('recommendation') or ''}"} for d in f["open"]},
        "settled": {d["id"]: f"{TODO}: {d['title']} -> {d.get('decision') or ''}" for d in f["settled"]},
        "calls": {d["id"]: f"{TODO}: {d['title']} -> {d.get('decision') or ''}" for d in f["calls"]},
        "lanes": {r["lane"]: {"state": f"{TODO}: {r['state']}", "work": f"{TODO}: {r['slice']}"} for r in f["lanes"]},
        "links": {},
        "facts_at_draft": {"closes": listed, "gates": [f"{clock(g['at'])} {g['name']}: {gate_text(g)}" for g in f["gates"]],
                           "reviews": f["reviews"], "merges": [f"{m['at']} {m['repo']} {m['branch']}" for m in f["merges"]]},
        "how": "needs: strings. pages: {slice, what, link, spec}; spec is the change page's SPEC.json, whose pictures the report shows. Delete a settled or calls entry that is not worth the owner's time. "
               "Decisions, change pages and every count are added by build.",
    }
    notes["untouched"] = fingerprint(notes)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(notes, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def fingerprint(notes: dict) -> int:
    return zlib.crc32(json.dumps(notes, sort_keys=True).encode())


def todos(value: object, where: str = "") -> list[str]:
    if isinstance(value, str):
        return [where] if value.startswith(TODO) else []
    items = value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ()
    return [hit for key, item in items for hit in todos(item, f"{where}.{key}" if where else str(key))]


# ---- the page ----

def gate_text(g: dict) -> str:
    return (f"{g['modules']:,} modules, {g['failed']} failed, {g['tests']:,} tests, {g['skipped']} skipped, exit {g['exit']}")


def due(d: dict, now: datetime) -> str:
    if not d.get("answer_by"):
        return "no deadline"
    when = parse(d["answer_by"])
    day = "today" if when.date() == now.date() else when.strftime("%A, %B %-d")
    return f"{clock(when)} {day}" + (" (past)" if when < now else "")


def if_silent(d: dict) -> str:
    return "it holds" if (d.get("default_if_no_answer") or "hold") == "hold" else f"default: {d['default_if_no_answer']}"


def reply(d: dict) -> str:
    m = re.match(r"\s*([A-Z])\b\s*(?::|$)", d.get("recommendation") or "")
    return f"{d['id']} {m[1]}" if m else f"{d['id']} rec"


def ul(items: list[str]) -> str:
    return "<ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>" if items else ""


def without_letter(text: str) -> str:
    return re.sub(r"^\s*[A-Z]:\s*", "", text)


def plain(d: dict, words: dict) -> dict:
    """The decision in the words of the notes. Every option keeps its letter, so a reply means what the register says."""
    new = {**d, **{k: words[k] for k in WORDS if words.get(k)}}
    for key in ("options", "pros", "cons"):
        if [x.strip()[:1] for x in new.get(key) or []] != [x.strip()[:1] for x in d.get(key) or []]:
            raise ReportError(f"decisions.{d['id']}.{key}: keep the register's entries and their letters, in the same order; change only the words")
    return new


def card(d: dict, answer: str, link: str | None, now: datetime) -> str:
    options = []
    for opt in d.get("options") or []:
        letter = opt.strip()[:1]
        side = [f"<li>Pro: {esc(without_letter(p))}</li>" for p in d.get("pros") or [] if p.strip()[:1] == letter]
        side += [f'<li class="con">Con: {esc(without_letter(c))}</li>' for c in d.get("cons") or [] if c.strip()[:1] == letter]
        options.append(f"<p><strong>{esc(letter)}.</strong> {esc(without_letter(opt))}</p><ul>{''.join(side)}</ul>")
    parts = [f'<div class="card"><h3>{esc(d["id"])}: {esc(d["title"])}</h3>',
             f'<p class="rec"><strong>Recommended:</strong> {esc(d.get("recommendation") or "none given")}</p>', *options]
    for label, value in (("Product", d.get("product_impact")), ("Timeline", d.get("timeline_impact")),
                         ("Assumes", "; ".join(d.get("assumes") or [])), ("Blocks", "; ".join(d.get("blocks") or []))):
        parts.append(f"<p><strong>{label}:</strong> {esc(value or ('nothing' if label == 'Blocks' else 'not given'))}</p>")
    parts.append(f'<p class="meta">Answer by {esc(due(d, now))}. With no answer, {esc(if_silent(d))}.'
                 + (f' <a href="{esc(link)}">Full page</a>' if link else "") + "</p>")
    parts.append(f'<span class="reply">Reply: {esc(answer)}</span></div>')
    return "".join(parts)


def change_page(p: dict, shots: dict[str, Path]) -> str:
    """One waiting change page: its numbered changes, marked words and pictures, then the reply. Adds its pictures to shots."""
    name, body = p["slice"], ""
    if p.get("spec"):
        path = Path(p["spec"])
        spec, base = json.loads(path.read_text(encoding="utf-8")), path.resolve().parent
        try:
            validate(spec, base)
        except SpecError as error:
            raise ReportError(f"pages {name}: {path}: {error}") from error
        wanted = p.get("sections") or [s["id"] for s in spec["sections"]]
        unknown = [i for i in wanted if i not in {s["id"] for s in spec["sections"]}]
        if unknown:
            raise ReportError(f"pages {name}: {path} has no section {', '.join(unknown)}")
        parts = [s for s in spec["sections"] if s["id"] in wanted]
        prefix = re.sub(r"[^A-Za-z0-9-]+", "-", name)
        for pic in pictures({"sections": parts}):
            shots[f"{prefix}-{Path(pic).name}"] = base / pic
        body = "<ol>" + "".join(f'<li value="{n}">{esc(c["text"])}</li>' for n, c in enumerate(spec["changes"], 1) if c["section"] in wanted) + "</ol>"
        for s in parts:
            figures = [{**g, **{k: f"{prefix}-{Path(g[k]).name}" for k in ("phone", "desktop") if g.get(k)}} for g in s.get("figures", [])]
            body += f"<h4>{esc(s['heading'])}</h4>" + (f'<p class="note">{esc(s["note"])}</p>' if s.get("note") else "")
            body += "".join(words_html(w) for w in s.get("words", []))
            body += '<div class="narrow">' + "".join(figure_html(g) for g in figures) + "</div>" if figures else ""
    elif p.get("no_pictures"):
        body = f'<p class="note">No pictures: {esc(p["no_pictures"])}</p>'
    else:
        raise ReportError(f'pages {name}: name its change page\'s SPEC.json in "spec", so the pictures are shown, or say why there are none in "no_pictures"')
    link = f'<p><a href="{esc(p["link"])}">Open the full change page</a></p>' if p.get("link") else ""
    return f'<div class="card"><h3>{esc(name)}: {esc(p["what"])}</h3>{body}{link}<span class="reply">Reply: approve {esc(name)}</span></div>'


def tiles(f: dict) -> str:
    by = {word: sum(c["state"] == state for c in f["closes"]) for state, word in STATES.items()}
    split = ", ".join(f"{n} {word}" for word, n in by.items() if n)
    n_merge, n_review, n_gate = len(f["merges"]), len(f["reviews"]), len(f["gates"])
    red = sum(1 for g in f["gates"] if g["exit"] or g["failed"])
    cells = [(len(f["closes"]), ("lane close" if len(f["closes"]) == 1 else "lane closes") + (f": {split}" if split else "")),
             (n_merge, "merge to main" if n_merge == 1 else "merges to main"),
             (n_gate, ("full gate" if n_gate == 1 else "full gates") + (f", {red} with failures" if red else ", all green" if n_gate else "")),
             (n_review, "outside review" if n_review == 1 else "outside reviews")]
    return '<div class="nums">' + "".join(f"<div><b>{n}</b><span>{esc(t)}</span></div>" for n, t in cells) + "</div>"


def render(notes: dict, f: dict, now: datetime, shots: dict[str, Path]) -> str:
    kind, pages = notes["kind"], notes.get("pages") or []
    replies = [reply(d) for d in f["open"]] + [f"approve {p['slice']}" for p in pages]      # (from the register, before any rewording)
    shown = [plain(d, (notes.get("decisions") or {}).get(d["id"]) or {}) for d in f["open"]]
    title = f"{kind.capitalize()} report, {now.day} {now:%B}"
    ask = ("Fastest path: reply “" + ", ".join(replies) + "”.") if replies else "Nothing to reply right now."
    needs = [f"<strong>{esc(d['id'])}</strong> (answer by {esc(due(d, now))}; with no answer, {esc(if_silent(d))}): {esc(d['title'])}"
             + (f". Blocks: {esc('; '.join(d['blocks']))}" if d.get("blocks") else "") for d in shown]
    needs += [f"<strong>approve {esc(p['slice'])}</strong>: {esc(p['what'])}" for p in pages] + [esc(n) for n in notes.get("needs") or []]
    links = notes.get("links") or {}
    settled = [f"<strong>{esc(i)}:</strong> {esc(t)}" for i, t in (notes.get("settled") or {}).items()]
    calls = [f"<strong>{esc(i)}:</strong> {esc(t)}" for i, t in (notes.get("calls") or {}).items()]
    defaults = [f"<strong>{esc(d['id'])}:</strong> {esc(d['title'])} (default applied; you may reverse it)" for d in f["defaults"]]
    decisions = "".join(card(d, r, links.get(d["id"]), now) for d, r in zip(shown, replies)) or "<p>None.</p>"
    if settled:
        decisions += f"<h3>Settled since the last report</h3>{ul(settled)}"
    if calls or defaults:
        decisions += "<h3>Calls you can reverse</h3><p>Reply with the id and what you want instead.</p>" + ul(calls + defaults)
    waiting = "".join(change_page(p, shots) for p in pages)
    gate_items = [f"<strong>Gate {esc(g['name'])}</strong>, {clock(g['at'])}: {gate_text(g)}" for g in f["gates"]]
    words = notes.get("lanes") or {}
    known = {part.strip() for r in f["lanes"] for part in r["lane"].split(",")}   # one row may name several lanes
    rows = "".join(f'<tr><td data-l="Lane">{esc(name)}</td><td data-l="State">{esc(w["state"])}</td><td data-l="Work">{esc(w["work"])}</td></tr>'
                   for name, w in words.items())
    missing = sorted(known - {part.strip() for name in words for part in name.split(",")})
    if missing:
        raise ReportError(f"lanes: STATE.md lists {', '.join(missing)} but the notes do not; add them (one entry may name several, \"a, c, d\")")
    sections = [("needs", "Needs you", "<ol>" + "".join(f"<li>{n}</li>" for n in needs) + "</ol>" if needs else "<p>Nothing right now.</p>"),
                ("decisions", f"Open decisions ({len(f['open'])})", decisions),
                ("pages", "Change pages waiting for approval", waiting or "<p>None.</p>"),
                ("news", "Since the last report", tiles(f) + ul([esc(n) for n in notes["news"]] + gate_items)),
                ("lanes", "Lanes now", f"<table><thead><tr><th>Lane</th><th>State</th><th>Work</th></tr></thead><tbody>{rows}</tbody></table>")]
    body = "".join(f'<article id="{i}"><h2>{n}. {esc(h)}</h2>{b}</article>' for n, (i, h, b) in enumerate(sections, 1))
    search = (f"The {kind} status report of a software project, laid out for a phone: what needs an answer, open decisions as cards with "
              "options, pros and cons, change pages to approve, counts of finished work, and what each work lane is doing.")
    return (f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">\n'
            f'<title>{esc(title)}</title>\n<meta name="claude:search" content="{esc(search)}">\n<style>{CSS}{EXTRA}</style></head><body>\n'
            f'<header class="band"><div class="wrapc"><h1>{esc(title)}</h1>' + "".join(f"<p>{esc(p)}</p>" for p in notes["summary"])
            + f'<div class="ask">{esc(ask)}</div></div></header>\n<div class="band"><div class="wrapc">{body}'
            f'<p class="meta">Counts since {esc(notes["sources"]["since"])}, read at {clock(now)}.</p></div></div>\n</body></html>\n')


def build(path: Path, out: Path, now: datetime) -> None:
    notes = json.loads(path.read_text(encoding="utf-8"))
    left = todos({k: v for k, v in notes.items() if k not in ("facts_at_draft", "how")})
    if left:
        raise ReportError(f"{path} still has TODO in: {', '.join(left)}. Write or delete each one, then build again.")
    shots: dict[str, Path] = {}
    page = render(notes, gather(notes["sources"]), now, shots)
    out.mkdir(parents=True, exist_ok=True)
    folder = out / "shots"
    for old in folder.glob("*"):      # (pictures of an earlier build would be sent with this one)
        old.unlink()
    for name, source in shots.items():
        folder.mkdir(exist_ok=True)
        shutil.copyfile(source, folder / name)
    (out / "index.html").write_text(page, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("draft")
    d.add_argument("--kind", choices=("morning", "evening"), required=True)
    d.add_argument("--since", required=True)
    d.add_argument("--register", required=True)
    d.add_argument("--state", default="STATE.md")
    d.add_argument("--lane-root", default=os.environ.get("LANE_ROOT", "/tmp/agent-lanes"))
    d.add_argument("--repo", action="append", default=[])
    d.add_argument("--main", default="main")
    b = sub.add_parser("build")
    b.add_argument("--out", required=True)
    for p in (d, b):
        p.add_argument("--notes", required=True)
        p.add_argument("--now", help="pretend the time is 'YYYY-MM-DD HH:MM' (tests)")
    o = ap.parse_args(argv)
    now = parse(o.now) if o.now else datetime.now(zone()).replace(tzinfo=None)
    notes = Path(o.notes)
    try:
        if o.cmd == "draft":
            parse(o.since)
            src = {"since": o.since, "register": str(Path(o.register).resolve()), "state": str(Path(o.state).resolve()),
                   "lane_root": str(Path(o.lane_root).resolve()), "repo": [str(Path(r).resolve()) for r in o.repo], "main": o.main}
            draft(src, o.kind, notes)
            print(notes)
        else:
            build(notes, Path(o.out), now)
            print(Path(o.out) / "index.html")
    except (ReportError, OSError, ValueError, KeyError) as error:
        what = f"missing field {error}" if isinstance(error, KeyError) else str(error)
        print(f"owner_report.py: {what}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
