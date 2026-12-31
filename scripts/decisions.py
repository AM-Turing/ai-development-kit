#!/usr/bin/env python3
"""decisions.py - one machine-readable register of decisions, one line per id, edited in place.

Why: on a previous project, 642 decisions lived in a free-text log whose status wording changed
seven times. Nothing could list what was open, no question named what would happen if nobody
answered, and 16 of 24 amendments came within a day because a fast "as recommended" missed an
assumption. This register fixes all three: every ask has a status, a deadline, a default, and a
"not asked here" list of what the recommendation already assumes.

The owner's standard: an owner ask also carries the recommendation and at least one
alternative, a pro and a con for each option, and its impact on the product and on the development
timeline. add refuses an owner ask that lacks any of these (exit 2), and validate flags an open one.
Calls the coordinator makes itself, and decisions recorded with --decided, are exempt.

Register: decisions/register.jsonl (tools read it). Detail: decisions/D-NNN.md (people read it).

Subcommands
  add      --title T --kind K --rec R [--option "A: ..." ...] [--pro "A: ..." ...] [--con "A: ..." ...]
           [--product-impact TEXT] [--timeline-impact TEXT] [--assumes A ...] [--impact I]
           [--answer-by "YYYY-MM-DD HH:MM"] [--default recommended|hold|TEXT] [--blocks B ...]
           [--decided TEXT --decided-at DATE --decided-by WHO --source OLD_ID]
           (--decided records a decision already made, e.g. when moving an existing project's
            decisions in: it is stored as decided and never asked again)
  answer   ID TEXT [--by operator]      record an answer (TEXT "rec" means the recommendation)
  reply    "12 rec, 13 B, 14 hold"      answer several at once, by id, the way the digest asks
  withdraw ID [--why TEXT]
  supersede NEW_ID OLD_ID
  list     [--open]
  digest   [--now "YYYY-MM-DD HH:MM"]    the one daily list of asks, stop-list items first
  expire   [--now ...]                   apply defaults whose deadline has passed (never "hold")
  sweep    [--now ...] [--days 3]        open items older than N days: close, re-ask or withdraw
  validate                               schema check; exit 1 on any problem

Who decides what (the kind sets the owner):
  operator    scope, product-rule, safety, release, schema   (safety/schema/release default to hold)
  coordinator wording, process, test-only                    (recorded as "operator may reverse")

Common flags: --register PATH (default decisions/register.jsonl), --dir PATH for detail files.
A planning repository keeps no register of its own: its decisions/REGISTER file holds one line, the
path (from the repository root) of the product register in force, and every command uses that.
Every command but add refuses a missing or empty register (exit 2), so "0 open" is never read from
the wrong file.
Times are local wall-clock in KIT_TZ (default America/New_York). Standard library only.
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo(os.environ.get("KIT_TZ", "America/New_York"))
except Exception:  # pragma: no cover
    TZ = None

KINDS_OPERATOR = {"scope", "product-rule", "safety", "release", "schema"}
KINDS_COORDINATOR = {"wording", "process", "test-only"}
NEVER_DEFAULT = {"safety", "schema", "release"}
STATUSES = {"open", "decided", "superseded", "withdrawn", "expired-default"}
FMT = "%Y-%m-%dT%H:%M"


def now_local(text=None) -> datetime:
    if text:
        return datetime.strptime(text.replace("T", " "), "%Y-%m-%d %H:%M")
    return datetime.now(TZ).replace(tzinfo=None) if TZ else datetime.now()


def ts(dt) -> str:
    return dt.strftime(FMT)


def load(path) -> list:
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def save(path, reg) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in reg), encoding="utf-8")
    tmp.replace(p)


def find(reg, did) -> dict:
    did = norm(did)
    for x in reg:
        if x["id"] == did:
            return x
    sys.exit(f"no decision {did}")


def norm(did) -> str:
    n = re.sub(r"\D", "", str(did))
    if not n:
        sys.exit(f"bad id: {did}")
    return f"D-{int(n):03d}"


def next_id(reg) -> str:
    return f"D-{max((int(x['id'][2:]) for x in reg), default=0) + 1:03d}"


def owner_for(kind) -> str:
    if kind in KINDS_OPERATOR:
        return "operator"
    if kind in KINDS_COORDINATOR:
        return "coordinator"
    sys.exit(f"unknown kind '{kind}'. Use one of: {', '.join(sorted(KINDS_OPERATOR | KINDS_COORDINATOR))}")


LETTER = re.compile(r"^\s*([A-Za-z])\s*[:.)]\s*")


def letter_of(text) -> str | None:
    m = LETTER.match(text or "")
    return m.group(1).upper() if m else None


def for_option(items, letter) -> list:
    """The pros or cons written for one option ("A: ..."), without the letter."""
    return [LETTER.sub("", t, count=1) for t in items or [] if letter_of(t) == letter]


def missing_parts(x) -> list:
    """What an owner ask still lacks under the owner's standard, in plain words with the flag to add it."""
    gaps, options = [], x.get("options") or []
    if len(options) < 2:
        gaps.append("list at least two options, the recommendation and an alternative (--option 'A: ...' --option 'B: ...')")
    for op in options:
        letter = letter_of(op)
        if not letter:
            gaps.append(f"start each option with its letter, as in 'A: ...' (not: {op[:40]})")
            continue
        for kind in ("pro", "con"):
            if not for_option(x.get(kind + "s"), letter):
                gaps.append(f"add a {kind} for option {letter} (--{kind} '{letter}: ...')")
    if not (x.get("product_impact") or "").strip():
        gaps.append("state the impact on the product (--product-impact)")
    if not (x.get("timeline_impact") or "").strip():
        gaps.append("state the impact on the development timeline (--timeline-impact)")
    return gaps


def options_text(x) -> str:
    lines = []
    for op in x.get("options") or []:
        lines.append(f"- {op}")
        letter = letter_of(op)
        lines += [f"  - Pro: {t}" for t in for_option(x.get("pros"), letter)]
        lines += [f"  - Con: {t}" for t in for_option(x.get("cons"), letter)]
    return "\n".join(lines) or "- (none listed)"


def detail_text(x) -> str:
    opts = options_text(x)
    assumes = "\n".join(f"- {a}" for a in x.get("assumes") or []) or "- (nothing listed: ask what this assumes before a fast yes)"
    return (f"# {x['id']}: {x['title']}\n\n"
            f"kind: {x['kind']}    owner: {x['owner']}\n"
            f"asked: {x['asked_at']}    answer by: {x['answer_by'] or 'n/a'}\n"
            f"if no answer: {x['default_if_no_answer']}\n"
            f"blocks: {', '.join(x.get('blocks') or []) or 'nothing else waits'}\n\n"
            f"## Recommended\n{x['recommendation']}\n\n## Options\n{opts}\n\n"
            f"## Impact on the product\n{x.get('product_impact') or '(not stated)'}\n\n"
            f"## Impact on the development timeline\n{x.get('timeline_impact') or '(not stated)'}\n\n"
            + (f"## Other impact\n{x['impact']}\n\n" if x.get("impact") else "")
            + f"## Not asked here (so a fast answer is safe)\n{assumes}\n\n"
            f"## Answer\n{x['decision'] or '(open)'}\n"
            + (f"\nSource: {x['source']}\n" if x.get("source") else ""))


def cmd_add(o, reg):
    owner = owner_for(o.kind)
    default = o.default or ("hold" if o.kind in NEVER_DEFAULT else "recommended")
    if o.kind in NEVER_DEFAULT and default != "hold":
        sys.exit(f"kind '{o.kind}' may never default: use --default hold")
    asked = now_local(o.now)
    answer_by = o.answer_by
    if owner == "operator" and not answer_by:
        answer_by = ts(asked + timedelta(hours=24))
    elif answer_by:
        answer_by = ts(now_local(answer_by))
    x = {"id": next_id(reg), "title": o.title, "status": "open" if owner == "operator" else "decided",
         "owner": owner, "kind": o.kind, "asked_at": ts(asked), "answer_by": answer_by,
         "default_if_no_answer": default, "recommendation": o.rec, "options": o.option or [],
         "pros": o.pro or [], "cons": o.con or [], "product_impact": o.product_impact,
         "timeline_impact": o.timeline_impact,
         "assumes": o.assumes or [], "impact": o.impact, "decided_at": None, "decision": None,
         "decided_by": None, "blocks": o.blocks or [], "supersedes": [], "superseded_by": [],
         "detail": f"{o.detail_ref}/{next_id(reg)}.md"}
    if owner == "coordinator":
        x.update(decided_at=ts(asked), decision=o.rec, decided_by="coordinator (operator may reverse)")
    if o.decided:  # a decision already made elsewhere, recorded so the register lists what is in force
        when = now_local(o.decided_at if len(o.decided_at or "") > 10 else f"{o.decided_at} 12:00") if o.decided_at else asked
        if when > asked:  # a guessed stamp; read the clock (TZ=$KIT_TZ date) and give that
            print(f"--decided-at {ts(when)} is ahead of the clock ({ts(asked)}). Give the time it was decided.", file=sys.stderr)
            return 2
        x.update(status="decided", answer_by=None, asked_at=ts(when), decided_at=ts(when),
                 decision=o.decided, decided_by=o.decided_by)
    if o.source:
        x["source"] = o.source
    gaps = missing_parts(x) if x["status"] == "open" else []
    if gaps:
        print("This ask is not ready for the owner. Add:\n" + "\n".join(f"- {g}" for g in gaps), file=sys.stderr)
        return 2
    reg.append(x)
    Path(o.dir).mkdir(parents=True, exist_ok=True)
    (Path(o.dir) / f"{x['id']}.md").write_text(detail_text(x), encoding="utf-8")
    print(f"{x['id']} {x['status']} owner={owner} default={default} answer_by={answer_by or 'n/a'}")


def apply_answer(x, text, by, when):
    t = text.strip()
    if t.lower() in ("rec", "recommended", "as recommended", "yes"):
        t = "recommended: " + (x["recommendation"] or "")
    elif t.lower() == "hold":
        t = "hold"
    x.update(status="decided", decision=t, decided_by=by, decided_at=ts(when))


def cmd_answer(o, reg):
    x = find(reg, o.id)
    apply_answer(x, o.text, o.by, now_local(o.now))
    print(f"{x['id']} decided: {x['decision'][:100]}")


def cmd_reply(o, reg):
    when = now_local(o.now)
    for part in [p.strip() for p in o.text.split(",") if p.strip()]:
        m = re.match(r"^(?:D-)?(\d+)\s+(.+)$", part, re.I)
        if not m:
            sys.exit(f"cannot read '{part}': write it as '<id> <answer>', e.g. '12 rec'")
        x = find(reg, m.group(1))
        ans = m.group(2)
        letter = re.fullmatch(r"[A-Za-z]", ans)
        if letter:
            hit = [op for op in x.get("options") or [] if op.upper().startswith(ans.upper() + ":")
                   or op.upper().startswith(ans.upper() + ".") or op.upper().startswith(ans.upper() + " ")]
            ans = hit[0] if hit else f"option {ans.upper()}"
        apply_answer(x, ans, o.by, when)
        print(f"{x['id']} decided: {x['decision'][:100]}")


def cmd_withdraw(o, reg):
    x = find(reg, o.id)
    x.update(status="withdrawn", decision=o.why or "withdrawn", decided_at=ts(now_local(o.now)))
    print(f"{x['id']} withdrawn")


def cmd_supersede(o, reg):
    new, old = find(reg, o.new), find(reg, o.old)
    new["supersedes"] = sorted(set(new["supersedes"] + [old["id"]]))
    old["superseded_by"] = sorted(set(old["superseded_by"] + [new["id"]]))
    old["status"] = "superseded"
    print(f"{old['id']} superseded by {new['id']}")


def age(x, now) -> str:
    h = (now - now_local(x["asked_at"])).total_seconds() / 3600
    return f"{h / 24:.1f} d" if h >= 48 else f"{h:.0f} h"


def cmd_list(o, reg):
    now = now_local(o.now)
    rows = [x for x in reg if not o.open or x["status"] == "open"]
    for x in sorted(rows, key=lambda x: x["asked_at"]):
        print(f"{x['id']:6} {x['status']:15} {x['owner']:11} {age(x, now):>7}  {x['title'][:70]}")
    print(f"{len(rows)} shown")


def cmd_digest(o, reg):
    now = now_local(o.now)
    day = now.strftime("%Y-%m-%d")
    opn = [x for x in reg if x["status"] == "open"]
    hold_first = sorted(opn, key=lambda x: (x["default_if_no_answer"] != "hold", x["asked_at"]))
    print(f"DIGEST {day} {now:%H:%M}. Reply by id, for example: "
          + ", ".join(f"{x['id'][2:].lstrip('0') or '0'} rec" for x in hold_first[:3]))
    print(f"\nWaiting on you ({len(opn)}), items that never default first:")
    for x in hold_first:
        print(f"  {x['id']} {x['title']}")
        print(f"      recommend: {x['recommendation'] or ''}")
        for op in x.get("options") or []:
            print(f"      option: {op}")
            for kind in ("pro", "con"):
                for t in for_option(x.get(kind + "s"), letter_of(op)):
                    print(f"        {kind}: {t}")
        print(f"      product: {x.get('product_impact') or 'NOT STATED'}")
        print(f"      timeline: {x.get('timeline_impact') or 'NOT STATED'}")
        print(f"      assumes: {'; '.join(x.get('assumes') or []) or 'NOT LISTED: ask what this assumes'}")
        print(f"      if no answer by {x['answer_by']}: {x['default_if_no_answer']}"
              f"   blocks: {', '.join(x.get('blocks') or []) or 'nothing'}   age {age(x, now)}")
    expired = [x for x in reg if x["status"] == "expired-default" and (x["decided_at"] or "").startswith(day)]
    if expired:
        print("\nDefaults applied today (reversible):")
        for x in expired:
            print(f"  {x['id']} {x['title']} -> {x['decision']}")
    calls = [x for x in reg if x["owner"] == "coordinator" and x["asked_at"].startswith(day)]
    if calls:
        print("\nCoordinator calls today (you may reverse any):")
        for x in calls:
            print(f"  {x['id']} {x['title']} -> {x['decision'] or ''}")
    stale = [x for x in opn if now - now_local(x["asked_at"]) > timedelta(days=3)]
    print(f"\nOpen longer than 3 days: {len(stale)} (close, re-ask once with a default, or withdraw)")


def cmd_expire(o, reg):
    now = now_local(o.now)
    n = 0
    for x in reg:
        if x["status"] != "open" or not x["answer_by"] or x["default_if_no_answer"] == "hold":
            continue
        if now_local(x["answer_by"]) <= now:
            d = x["default_if_no_answer"]
            text = ("recommended: " + (x["recommendation"] or "")) if d == "recommended" else d
            x.update(status="expired-default", decision=text, decided_at=ts(now),
                     decided_by="default at deadline (reversible)")
            print(f"{x['id']} default applied: {text[:80]}")
            n += 1
    print(f"{n} default(s) applied")


def cmd_sweep(o, reg):
    now = now_local(o.now)
    stale = [x for x in reg if x["status"] == "open" and now - now_local(x["asked_at"]) > timedelta(days=o.days)]
    for x in stale:
        print(f"{x['id']} open {age(x, now)}: {x['title'][:80]}")
    print(f"{len(stale)} item(s) older than {o.days} days: close, re-ask once with a default, or withdraw")
    return 1 if stale else 0


def problems(reg) -> list:
    errs, seen = [], set()
    for i, x in enumerate(reg, 1):
        if x.get("id") in seen:
            errs.append(f"line {i}: duplicate id {x.get('id')}")
        seen.add(x.get("id"))
        if x.get("status") not in STATUSES:
            errs.append(f"{x.get('id')}: bad status {x.get('status')}")
        if x.get("owner") == "operator" and x.get("status") == "open":
            if not x.get("answer_by"):
                errs.append(f"{x['id']}: operator ask with no answer_by")
            if not x.get("default_if_no_answer"):
                errs.append(f"{x['id']}: operator ask with no default")
            errs += [f"{x['id']}: {gap}" for gap in missing_parts(x)]
        if x.get("kind") in NEVER_DEFAULT and x.get("default_if_no_answer") != "hold":
            errs.append(f"{x['id']}: kind {x['kind']} must default to hold")
        if x.get("status") in ("decided", "expired-default") and not x.get("decision"):
            errs.append(f"{x['id']}: {x['status']} with no decision text")
    return errs


def cmd_validate(o, reg):
    errs = problems(reg)
    for e in errs:
        print("FAIL", e)
    print("OK" if not errs else f"{len(errs)} problem(s)", f"({len(reg)} decisions)")
    return 1 if errs else 0


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--register", help="default: the path in decisions/REGISTER, else decisions/register.jsonl")
    ap.add_argument("--dir", help="default: the register's folder")
    ap.add_argument("--now", help="pretend the time is 'YYYY-MM-DD HH:MM' (tests, reports)")
    sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("add")
    a.add_argument("--title", required=True)
    a.add_argument("--kind", required=True)
    a.add_argument("--rec", required=True, help="the recommendation, one sentence")
    a.add_argument("--option", action="append", help="one option, starting with its letter: 'A: ...'")
    a.add_argument("--pro", action="append", help="a pro of one option, starting with its letter: 'A: ...'")
    a.add_argument("--con", action="append", help="a con of one option, starting with its letter: 'A: ...'")
    a.add_argument("--product-impact", help="what changes for the product and its users under each option")
    a.add_argument("--timeline-impact", help="what each option does to the development timeline: lanes, slices, dates")
    a.add_argument("--assumes", action="append", help="something the recommendation already assumes")
    a.add_argument("--impact", help="any other impact (older asks used this alone)")
    a.add_argument("--answer-by")
    a.add_argument("--default")
    a.add_argument("--blocks", action="append")
    a.add_argument("--decided", help="record a decision already made: the decision text (no question is opened)")
    a.add_argument("--decided-at", help="when it was decided, 'YYYY-MM-DD' or 'YYYY-MM-DD HH:MM'")
    a.add_argument("--decided-by", default="operator")
    a.add_argument("--source", help="where the original decision is recorded, e.g. an old decision id")
    b = sp.add_parser("answer")
    b.add_argument("id")
    b.add_argument("text")
    b.add_argument("--by", default="operator")
    r = sp.add_parser("reply")
    r.add_argument("text")
    r.add_argument("--by", default="operator")
    w = sp.add_parser("withdraw")
    w.add_argument("id")
    w.add_argument("--why")
    s = sp.add_parser("supersede")
    s.add_argument("new")
    s.add_argument("old")
    li = sp.add_parser("list")
    li.add_argument("--open", action="store_true")
    sp.add_parser("digest")
    sp.add_parser("expire")
    sw = sp.add_parser("sweep")
    sw.add_argument("--days", type=int, default=3)
    sp.add_parser("validate")
    return ap


POINTER = Path("decisions/REGISTER")
NO_REGISTER = ("{what}. Each product keeps its decisions in its own repository (see PROJECTS.md). In a planning "
               "repository, put the product register's path in decisions/REGISTER, or pass --register PATH.")


def resolve(o) -> str | None:
    """Fill in o.register, o.dir (where detail files are written) and o.detail_ref (the folder stored in each
    entry, relative to the register's own repository). Returns a refusal, or None."""
    via = None
    if not o.register:
        if POINTER.is_file():
            via = POINTER.read_text(encoding="utf-8").strip()
            o.register = via
        else:
            o.register = "decisions/register.jsonl"
    if o.dir:
        o.detail_ref = o.dir
    else:
        o.dir = str(Path(o.register).parent)
        o.detail_ref = Path(o.register).parent.name if via else o.dir
    p = Path(o.register)
    if o.cmd != "add" and (not p.is_file() or not p.read_text(encoding="utf-8").strip()):
        state = "is missing" if not p.is_file() else "has no decisions"
        where = f" (named in {POINTER})" if via else ""
        return NO_REGISTER.format(what=f"The register {o.register}{where} {state}")
    return None


def main(argv=None) -> int:
    o = build_parser().parse_args(argv)
    refusal = resolve(o)
    if refusal:
        print(refusal, file=sys.stderr)
        return 2
    reg = load(o.register)
    fn = globals()["cmd_" + o.cmd]
    rc = fn(o, reg) or 0
    if rc == 0 and o.cmd in ("add", "answer", "reply", "withdraw", "supersede", "expire"):
        save(o.register, reg)
    return rc


if __name__ == "__main__":
    sys.exit(main())
