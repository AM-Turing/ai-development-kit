#!/usr/bin/env python3
"""Tests for ticket_graph.py (which tickets are done, blocked or ready). Standard library and git only.

Run:  python3 -m unittest tools.test_ticket_graph -v   (kit: python3 -m unittest tests/test_ticket_graph.py -v)
Each test builds a small product repository and planning folder in a temp folder. Every run of the command goes through
Fixture.run, which hashes both trees (.git included) before and after, so a write anywhere fails the test that caused it.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = HERE.parent


def find(name: str) -> Path:
    for folder in (HERE, KIT / "scripts", KIT / "tools"):
        if (folder / name).exists():
            return folder / name
    raise FileNotFoundError(name)


TRACKER = "# Issue tracker: Local Markdown\n\n- One feature per directory: `.scratch/<feature-slug>/`\n"
ROLES = ("needs-triage", "needs-info", "ready-for-agent", "ready-for-human", "wontfix")


def labels(**changed: str) -> str:
    rows = [f"| `{r}` | `{changed.get(r.replace('-', '_'), r)}` | meaning |" for r in ROLES]
    return "# Triage Labels\n\n| Role | Label in our tracker | Meaning |\n| --- | --- | --- |\n" + "\n".join(rows) + "\n"


def ticket(number: str, title: str, blocked: str = "None (can start immediately)", status: str = "ready-for-agent",
           covers: str | None = None, boxes: str = "- [ ] It works\n") -> str:
    extra = f"**Covers:** {covers}\n\n" if covers else ""
    return (f"# {number}: {title}\n\n**What to build:** {title}, from end to end.\n\n**Blocked by:** {blocked}\n\n"
            f"{extra}**Status:** {status}\n\n{boxes}")


def tree_hash(root: Path) -> str:
    """Every file name, mode and byte under root, the git refs, index and objects included."""
    h = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        h.update(f"{path.relative_to(root)} {path.lstat().st_mode}\n".encode())
        if path.is_file():
            h.update(path.read_bytes())
    return h.hexdigest()


class Fixture(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.top = Path(temp.name)
        self.product, self.planning = self.top / "product", self.top / "planning"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") and k != "KIT_TZ"}
        self.env.update(GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1", KIT_TZ="UTC",
                        GIT_AUTHOR_NAME="Dev", GIT_AUTHOR_EMAIL="dev@example.org",
                        GIT_COMMITTER_NAME="Dev", GIT_COMMITTER_EMAIL="dev@example.org")
        self.write("docs/agents/issue-tracker.md", TRACKER)
        self.write("docs/agents/triage-labels.md", labels())
        self.planning.mkdir()
        (self.planning / "LOG.md").write_text("# Log\n")
        self.git("init", "-q", "-b", "main")
        (self.top / "tools").mkdir()   # a copy inside the hashed folder, so a __pycache__ beside it is seen too
        for name in ("ticket_graph.py", "ticket_evidence.py", "brief_check.py"):
            shutil.copy(find(name), self.top / "tools" / name)

    def write(self, name: str, text: str | bytes) -> None:
        path = self.product / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode() if isinstance(text, str) else text)

    def issue(self, name: str, text: str | bytes, feature: str = "shop") -> None:
        self.write(f".scratch/{feature}/issues/{name}.md", text)

    def git(self, *args: str, when: str = "2026-01-01 09:00") -> str:
        env = {**self.env, "GIT_AUTHOR_DATE": f"{when}:00 +0000", "GIT_COMMITTER_DATE": f"{when}:00 +0000"}
        return subprocess.run(["git", "-C", str(self.product), *args], env=env, check=True,
                              capture_output=True, text=True).stdout.strip()

    def commit(self, message: str = "work", when: str = "2026-01-01 09:00") -> str:
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message, when=when)
        return self.git("rev-parse", "HEAD")

    def run_raw(self, *args: str) -> tuple[int, str]:
        before = tree_hash(self.top)
        r = subprocess.run([sys.executable, str(self.top / "tools/ticket_graph.py"), *args], capture_output=True, env=self.env,
                           cwd=self.top)
        self.assertEqual(before, tree_hash(self.top), "the command wrote something")
        self.assertEqual(r.stderr, b"")
        return r.returncode, r.stdout.decode("utf-8")

    def run_tool(self, *args: str, base: str = "HEAD") -> tuple[int, str]:
        return self.run_raw("--product", str(self.product), "--planning", str(self.planning), "--base", base, *args)

    def data(self, *args: str, base: str = "HEAD", code: int = 0) -> dict:
        got, out = self.run_tool("--json", *args, base=base)
        self.assertEqual(got, code, out)
        return json.loads(out)

    def log(self, text: str, when: str = "2026-01-02 10:00", name: str = "LOG.md") -> None:
        path = self.planning / name
        path.parent.mkdir(exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"{when} | coordinator | {text} | planning\n")

    def accept(self, ref: str, tip: str, scope: str = "all", name: str = "S-1", verdict: str = "accepted. Diff read",
               when: str = "2026-01-02 10:00") -> None:
        self.log(f"validated {name} ({ref}, {scope}) at {tip[:9]}: {verdict}", when)

    def states(self, *args: str, base: str = "HEAD") -> dict[str, str]:
        return {t["id"][5:]: t["state"] for t in self.data(*args, base=base)["tickets"]}

    def one(self, name: str, *args: str, base: str = "HEAD") -> dict:
        return next(t for t in self.data(*args, base=base)["tickets"] if t["id"] == name)

    def diamond(self) -> str:
        """01 -> {02, 03} -> 04, committed."""
        self.issue("01-table", ticket("01", "Table"))
        self.issue("02-page", ticket("02", "Page", "01"))
        self.issue("03-mail", ticket("03", "Mail", "01"))
        self.issue("04-report", ticket("04", "Report", "02, 03"))
        return self.commit("tickets")

    def refused(self, *needles: str) -> str:
        self.commit()
        code, out = self.run_tool()
        self.assertEqual(code, 1, out)
        for needle in needles:
            self.assertIn(needle, out)
        self.assertNotIn("Can start now", out)
        return out


class Graph(Fixture):
    def order(self) -> list[str]:
        self.commit()
        return [t["id"] for t in self.data()["tickets"]]

    def blockers(self, name: str = "shop/09") -> list[str]:
        self.commit()
        return next(t["blocked_by"] for t in self.data()["tickets"] if t["id"] == name)

    def test_order_is_by_dependency_then_number(self):
        self.issue("01-last", ticket("01", "Last", "03"))
        self.issue("02-first", ticket("02", "First"))
        self.issue("03-middle", ticket("03", "Middle", "02"))
        self.issue("04-also-first", ticket("04", "Also first"))
        self.assertEqual(self.order(), ["shop/02", "shop/04", "shop/03", "shop/01"])

    def test_every_way_to_name_a_blocker(self):
        self.issue("01-cart", ticket("01", "Cart, totals and tax"))
        self.issue("02-pay", ticket("02", "Pay"))
        for text in ("01, 02", "#01 and #02", "1; 2", "01: Cart, totals and tax, 02: Pay", "Cart, totals and tax, Pay",
                     "cart,  totals AND tax and `02`", "[the cart](01-cart.md), 02-pay", "Ticket 01, and ticket 02.",
                     "\n- 01\n- Pay", "01 (needs the table), shop/02", "\n\n- 01: Cart, totals and tax\n- 02-pay.md"):
            with self.subTest(text=text):
                self.issue("09-end", ticket("09", "End", text))
                self.assertEqual(self.blockers(), ["shop/01", "shop/02"])

    def test_every_way_to_say_no_blocker(self):
        for text in ("None", "none.", "None (can start immediately)", "None - can start immediately", "No blockers"):
            with self.subTest(text=text):
                self.issue("09-end", ticket("09", "End", text))
                self.assertEqual(self.blockers(), [])

    def test_crlf_bom_and_titles_in_other_languages(self):
        self.issue("01-a", b"\xef\xbb\xbf" + ticket("01", "Übersicht für Käufer").replace("\n", "\r\n").encode())
        self.issue("02-b", ticket("02", "注文の一覧", "U\u0308bersicht für Käufer").replace("\n", "\r\n"))
        self.issue("09-end", ticket("09", "End", "注文の一覧"))
        self.assertEqual(self.blockers("shop/02"), ["shop/01"])
        self.assertEqual(self.blockers(), ["shop/02"])
        self.assertIn("注文の一覧", self.run_tool()[1])

    def test_two_features_with_the_same_numbers(self):
        self.issue("01-a", ticket("01", "Start"))
        self.issue("02-b", ticket("02", "Next", "01"))
        self.issue("01-a", ticket("01", "Start"), feature="admin")
        self.issue("02-b", ticket("02", "Next", "01, shop/02"), feature="admin")
        self.assertEqual(self.blockers("admin/02"), ["admin/01", "shop/02"])
        self.assertEqual(self.blockers("shop/02"), ["shop/01"])

    def test_one_feature_is_not_stopped_by_a_fault_in_another(self):
        self.issue("01-a", ticket("01", "Start"))
        self.issue("01-a", ticket("01", "Start", "07"), feature="admin")
        self.commit()
        self.assertEqual([t["id"] for t in self.data("--feature", "shop")["tickets"]], ["shop/01"])
        self.assertFalse(self.data(code=1)["valid"])

    def test_comments_and_code_are_not_fields(self):
        self.issue("01-a", ticket("01", "Start") + "\n```\n**Status:** nonsense\n```\n\n## Comments\n\nStatus: nonsense\n")
        self.assertEqual(self.order(), ["shop/01"])

    def test_wayfinder_tickets_are_left_out_and_named(self):
        self.write(".scratch/route/map.md", "# Map\n")
        self.issue("01-ask", "# 01: Ask\n\nType: research\nStatus: claimed\n\n## Question\n\nWhich?\n", feature="route")
        self.issue("01-a", ticket("01", "Start"))
        self.issue("02-ask", "# 02: Ask\n\nType: grilling\nStatus: resolved\n")
        self.issue("03-ask", "# 03: Ask\n\nStatus: resolved\n\n## Question\n\nWhich?\n")
        self.assertEqual(self.order(), ["shop/01"])
        notes = " ".join(self.data()["notes"])
        for name in (".scratch/route", "02-ask.md", "03-ask.md"):
            self.assertIn(name, notes)

    def test_a_blocker_that_is_a_wayfinder_ticket_is_refused(self):
        self.issue("01-ask", "# 01: Ask\n\nType: research\nStatus: claimed\n")
        self.issue("02-b", ticket("02", "Next", "01"))
        self.refused("shop/02", "01-ask.md", "Wayfinder")


class Refusals(Fixture):
    def test_duplicate_number(self):
        self.issue("01-a", ticket("01", "One"))
        self.issue("1-b", ticket("1", "Two"))
        self.refused("01-a.md", "1-b.md", "same number")

    def test_ambiguous_title(self):
        self.issue("01-a", ticket("01", "Same"))
        self.issue("02-b", ticket("02", "same"))
        self.issue("03-c", ticket("03", "Next", "Same"))
        self.refused("03-c.md:5", "01-a.md", "02-b.md", "Use the number")

    def test_missing_blocker(self):
        self.issue("01-a", ticket("01", "One", "07"))
        self.refused("01-a.md:5", '"07"', "no ticket")

    def test_number_and_title_that_disagree(self):
        self.issue("01-a", ticket("01", "One"))
        self.issue("02-b", ticket("02", "Two", "01: Something else"))
        self.refused("02-b.md:5", "01-a.md", "Something else")

    def test_self_link(self):
        self.issue("01-a", ticket("01", "One", "01"))
        self.refused("01-a.md:5", "names itself")

    def test_cycle_gives_the_exact_chain(self):
        self.issue("01-a", ticket("01", "One", "03"))
        self.issue("02-b", ticket("02", "Two", "01"))
        self.issue("03-c", ticket("03", "Three", "02, 04"))
        self.issue("04-d", ticket("04", "Four"))
        out = self.refused("shop/01 is blocked by shop/03, shop/03 is blocked by shop/02, shop/02 is blocked by shop/01",
                           "01-a.md:5", "02-b.md:5", "03-c.md:5")
        self.assertNotIn("04-d.md", out)
        self.assertEqual(self.data(code=1)["problems"][0]["chain"], ["shop/01", "shop/03", "shop/02", "shop/01"])

    def test_blocked_by_missing_empty_or_not_readable(self):
        for text, needle in ((ticket("01", "One").replace("**Blocked by:**", "Blocked"), "no `Blocked by:` line"),
                             (ticket("01", "One", ""), "is empty"),
                             (ticket("01", "One", "None, but see 02"), "None"),
                             (ticket("01", "One") + "\n**Blocked by:** None\n", "two `Blocked by:` lines")):
            with self.subTest(needle=needle):
                self.issue("01-a", text)
                self.refused("01-a.md", needle)

    def test_status_missing_or_unknown(self):
        self.issue("01-a", ticket("01", "One", status="done"))
        self.refused("01-a.md:7", '"done"', "ready-for-agent")
        self.issue("01-a", ticket("01", "One").replace("**Status:** ready-for-agent", ""))
        self.refused("01-a.md", "no `Status:` line")

    def test_file_names_and_bytes_it_cannot_read(self):
        self.issue("notes", "# Notes\n")
        self.issue("02-b", b"# 02: \xff\xfe\n")
        self.issue("03-c", ticket("04", "Three"))
        self.refused("notes.md", "02-b.md", "UTF-8", "03-c.md", "says 04")

    def test_every_problem_is_listed_in_one_run(self):
        self.issue("01-a", ticket("01", "One", "07", status="done"))
        self.issue("02-b", ticket("02", "Two", "02"))
        self.commit()
        self.assertEqual(len(self.data(code=1)["problems"]), 3)


class BadInput(Fixture):
    def bad(self, *needles: str, args: tuple[str, ...] = (), base: str = "HEAD") -> None:
        code, out = self.run_tool(*args, base=base)
        self.assertEqual(code, 2, out)
        for needle in needles:
            self.assertIn(needle, out)

    def setUp(self):
        super().setUp()
        self.issue("01-a", ticket("01", "One"))
        self.commit()

    def test_another_tracker_is_refused(self):
        self.write("docs/agents/issue-tracker.md", "# Issue tracker: GitHub\n")
        self.bad("GitHub", "local Markdown")

    def test_missing_configuration(self):
        for name in ("issue-tracker.md", "triage-labels.md"):
            path = self.product / "docs/agents" / name
            text = path.read_text()
            path.unlink()
            self.bad(name)
            path.write_text(text)

    def test_labels_that_do_not_tell_two_roles_apart(self):
        self.write("docs/agents/triage-labels.md", labels(needs_info="todo", ready_for_agent="todo"))
        self.bad("todo", "needs-info", "ready-for-agent")

    def test_remapped_labels(self):
        self.write("docs/agents/triage-labels.md", labels(ready_for_agent="Go ahead"))
        self.issue("01-a", ticket("01", "One", status="Go ahead"))
        self.assertEqual(self.data()["tickets"][0]["status"], "ready-for-agent")

    def test_missing_repository_log_base_and_feature(self):
        self.bad("nowhere", base="nowhere")
        self.bad("absent", args=("--feature", "absent"))
        (self.planning / "LOG.md").unlink()
        self.bad("LOG.md")
        code, out = self.run_raw("--product", str(self.product), "--base", "HEAD")
        self.assertEqual(code, 2)
        self.assertIn("--planning", out)
        code, out = self.run_raw("--product", str(self.product), "--planning", str(self.top / "gone"), "--base", "HEAD")
        self.assertEqual(code, 2)
        self.assertIn("gone", out)

    def test_json_says_so_in_json(self):
        code, out = self.run_tool("--json", base="nowhere")
        self.assertEqual(code, 2)
        self.assertIn("nowhere", json.loads(out)["error"])


class Done(Fixture):
    """A ticket is done only by an acceptance line that says all, whose commit is in the base."""

    def test_diamond(self):
        tip = self.diamond()
        self.assertEqual(self.states(), {"01": "ready", "02": "blocked", "03": "blocked", "04": "blocked"})
        self.accept("shop/01", tip)
        self.assertEqual(self.states(), {"01": "done", "02": "ready", "03": "ready", "04": "blocked"})
        self.accept("shop/02", tip, name="S-2")
        self.assertEqual(self.states(), {"01": "done", "02": "done", "03": "ready", "04": "blocked"})
        self.assertIn("shop/03", " ".join(self.one("shop/04")["reasons"]))
        self.assertNotIn("shop/02", " ".join(self.one("shop/04")["reasons"]))
        self.accept("shop/03", tip, name="S-3")
        self.assertEqual(self.states()["04"], "ready")

    def test_evidence_is_a_file_and_line(self):
        self.accept("shop/01", self.diamond())
        got = self.one("shop/01")["evidence"]
        self.assertEqual([(e["where"], e["slice"], e["scope"], e["verdict"]) for e in got],
                         [("LOG.md:2", "S-1", "all", "accepted")])
        self.assertIn("LOG.md:2", self.run_tool()[1])

    def test_what_never_counts(self):
        tip = self.diamond()
        self.issue("01-table", ticket("01", "Table", boxes="- [x] It works\n- [X] And this\n"))
        self.log(f"validated S-1 at {tip[:9]}: accepted")                        # an old line, no reference
        self.log(f"e S-1 (shop/01, all) DONE at {tip[:9]}: all accepted")        # a lane's own close
        self.log(f"DONE lane=e slice=S-1 (shop/01, all) tip={tip[:9]}")
        self.assertEqual(self.states()["01"], "ready")
        self.assertEqual(self.one("shop/01")["criteria"], {"total": 2, "ticked": 2})

    def test_part_is_not_done(self):
        tip = self.diamond()
        self.accept("shop/01", tip, "part")
        self.assertEqual(self.states()["01"], "ready")
        self.assertEqual(self.states()["02"], "blocked")
        self.assertIn("in part", " ".join(self.one("shop/01")["notes"]))
        self.accept("shop/01", tip, "all", "S-2")
        self.assertEqual(self.states()["02"], "ready")
        self.accept("shop/01", tip, "part", "S-3")
        self.assertEqual(self.states()["02"], "blocked")

    def test_sent_back_later_and_accepted_again(self):
        tip = self.diamond()
        self.accept("shop/01", tip)
        self.accept("shop/01", tip, verdict="sent back: a test is missing")
        self.assertEqual(self.states()["01"], "ready")
        self.assertEqual(self.states()["02"], "blocked")
        self.assertIn("sent back", " ".join(self.one("shop/01")["notes"]))
        self.accept("shop/01", tip, name="S-1R1", verdict="accepted, not merged")
        self.assertEqual(self.states()["02"], "ready")

    def test_a_verdict_it_cannot_read_is_told_and_does_not_count(self):
        tip = self.diamond()
        for n, line in enumerate((f"validated S-1 (shop/01, all) at {tip[:9]}: both items accepted",
                                  f"validated S-1 (shop/01, all) at {tip[:9]}: accepted pending its review",
                                  f"validated S-1 (shop/01, most) at {tip[:9]}: accepted",
                                  "validated S-1 (shop/01, all) at the tip: accepted",
                                  f"not validated S-1 (shop/01, all) at {tip[:9]}: accepted",
                                  f"validated S-1 (shop/01, all) and S-2 (shop/02, all) at {tip[:9]}: accepted")):
            with self.subTest(line=line):
                self.accept("shop/01", tip)
                self.log(line)
                self.assertEqual(self.states()["01"], "unknown")
                self.assertIn(f"LOG.md:{2 * n + 3}", " ".join(self.one("shop/01")["reasons"]))

    def test_accepted_but_not_in_the_base(self):
        base = self.diamond()
        self.git("switch", "-q", "-c", "lane")
        tip = self.commit("the table")
        self.accept("shop/01", tip)
        self.assertEqual(self.states(base=base),
                         {"01": "accepted-not-in-base", "02": "blocked", "03": "blocked", "04": "blocked"})
        for name in ("shop/01", "shop/02"):
            self.assertEqual(self.one(name, base=base)["base_that_works"], tip)
        self.assertIn(tip[:12], self.run_tool(base=base)[1])
        self.assertEqual(self.states(base=tip)["02"], "ready")
        self.git("switch", "-q", "main")
        moved = self.commit("something else")
        self.assertIsNone(self.one("shop/02", base=moved)["base_that_works"])
        self.assertIn("join", " ".join(self.one("shop/02", base=moved)["reasons"]).lower())

    def test_every_accepted_slice_must_be_in_the_base(self):
        base = self.diamond()
        self.git("switch", "-q", "-c", "lane")
        first = self.commit("first half")
        self.git("switch", "-q", "main")
        self.accept("shop/01", first, "part", "S-1")
        self.assertEqual(self.states()["01"], "blocked")
        self.accept("shop/01", base, "all", "S-2")
        self.assertEqual(self.states()["01"], "accepted-not-in-base")
        self.accept("shop/01", base, "part", "S-1")   # the first slice again, at an amended commit
        self.accept("shop/01", base, "all", "S-2")
        self.assertEqual(self.states()["01"], "done")

    def test_a_commit_the_product_does_not_have(self):
        self.diamond()
        self.accept("shop/01", "0123456789abcdef")
        got = self.one("shop/01")
        self.assertEqual((got["state"], got["base_that_works"]), ("accepted-not-in-base", None))
        self.assertIn("012345678 is not a commit in the product", " ".join(got["reasons"]))

    def test_the_report_writes_one_commit_one_way(self):
        """In a trial, readers took 904e8f774 and 904e8f7741c9 in one report for two commits."""
        base = self.diamond()
        self.git("switch", "-q", "-c", "lane")
        tip = self.commit("the table")
        self.log(f"validated S-1 (shop/01, part) at {tip[:7]}: accepted")
        self.accept("shop/01", tip, name="S-2")   # the same commit, two characters longer
        out = self.run_tool(base=base)[1]
        self.assertEqual(set(re.findall(r"\b[0-9a-f]{7,64}\b", out)), {base[:12], tip[:12]}, out)
        self.assertIn(f"accepted at {tip[:12]}, LOG.md:3", out)
        self.assertIn(f"      {tip[:12]} is not in the base. Base {tip[:12]} has it.", out)
        got = self.one("shop/01", base=base)      # --json keeps its values
        self.assertEqual([e["commit"] for e in got["evidence"]], [tip[:7], tip[:9]])
        self.assertEqual(got["reasons"], [f"{tip[:7]}, {tip[:9]} is not in the base. Base {tip[:12]} has it."])

    def test_the_report_keeps_an_unknown_commit_as_the_log_wrote_it(self):
        self.diamond()
        self.log("validated S-1 (shop/01, all) at 0123456789abcdef: accepted")
        out = self.run_tool()[1]
        self.assertIn("accepted at 0123456789abcdef, LOG.md:2", out)
        self.assertIn("      0123456789abcdef is not a commit in the product", out)
        self.assertIn("012345678 is not a commit in the product", " ".join(self.one("shop/01")["reasons"]))

    def test_lines_moved_to_the_archive_still_count(self):
        tip = self.diamond()
        self.log(f"validated S-1 (shop/01, all) at {tip[:9]}: accepted", name="archive/LOG-2026-01.md")
        self.assertEqual(self.one("shop/01")["evidence"][0]["where"], "archive/LOG-2026-01.md:1")
        self.assertEqual(self.states()["02"], "ready")
        self.accept("shop/01", tip, verdict="sent back: it broke")
        self.assertEqual(self.states()["02"], "blocked")

    def test_a_line_that_names_no_ticket_is_told(self):
        self.accept("shop/09", self.diamond())
        self.assertIn("LOG.md:2", " ".join(self.data()["notes"]))


class Stale(Fixture):
    SPEC = "# Shop\n\n## User Stories\n\n1. As a buyer, I see it\n"

    def setUp(self):
        super().setUp()
        self.write(".scratch/shop/spec.md", self.SPEC)
        self.accept("shop/01", self.diamond())

    def stale(self, name: str = "shop/01") -> str:
        return " ".join(n for n in self.one(name)["notes"] if "stale" in n or "cannot tell" in n)

    def test_nothing_changed(self):
        self.issue("01-table", ticket("01", "Table", boxes="- [x] It works\n") + "\n## Comments\n\nDone.\n")
        self.commit("tick the box", when="2026-01-03 09:00")
        self.assertEqual(self.stale(), "")

    def test_criteria_changed_after_the_acceptance(self):
        self.issue("01-table", ticket("01", "Table", boxes="- [ ] It works offline\n"))
        self.assertIn("criteria", self.stale())
        self.commit("more", when="2026-01-03 09:00")
        self.assertIn("criteria", self.stale())
        self.assertEqual(self.states()["01"], "done")
        self.assertIn("shop/01", self.stale("shop/02"))

    def test_spec_changed_after_the_acceptance(self):
        self.write(".scratch/shop/spec.md", self.SPEC + "2. As a buyer, I pay\n")
        self.commit("more", when="2026-01-03 09:00")
        self.assertIn("spec.md", self.stale())
        self.accept("shop/01", self.git("rev-parse", "HEAD"), when="2026-01-03 10:00")
        self.assertEqual(self.stale(), "")

    def test_no_history_to_compare_with(self):
        self.git("rm", "-q", "-r", "--cached", ".scratch")
        self.git("commit", "-q", "--amend", "-m", "without the tickets")
        (self.planning / "LOG.md").write_text("# Log\n")
        self.accept("shop/01", self.git("rev-parse", "HEAD"))
        self.assertIn("cannot tell", self.stale())
        self.assertIn("not in the base", " ".join(self.one("shop/02")["notes"]))


class Eligible(Fixture):
    def setUp(self):
        super().setUp()
        for name in ("src/page.py", "src/mail/send.py", "src/mail/text.py", "docs/guide.md"):
            self.write(name, "x\n")
        self.tip = self.diamond()
        self.accept("shop/01", self.tip)

    def picks(self, *args: str) -> list[str]:
        return self.data(*args)["recommended"]

    def why(self, name: str, *args: str) -> str:
        return " ".join(e["reason"] for e in self.data(*args)["not_recommended"] if e["id"] == name)

    def lanes(self, **briefs: str) -> None:
        folder = self.planning / "lanes"
        for name, text in briefs.items():
            (folder / name).mkdir(parents=True, exist_ok=True)
            (folder / name / "BRIEF.md").write_text(text)
        rows = [f"{n}  dev:lane-{n}  claude  mid  medium  lanes/{n}/BRIEF.md  ../wt" for n in (*briefs, "z")]
        (folder / "lanes.conf").write_text("# lanes\n" + "\n".join(rows) + "\n")

    def brief(self, lane: str, paths: str, issue: str = "none", name: str = "S-7") -> str:
        return (f"**Brief 09:00 2026-01-03 for lane {lane}: slice {name}**\n\n- Where: branch b. Owned paths: {paths} "
                f"Temp folder $LANE_ROOT/{lane}. Not `docs/guide.md`.\n- Issue: {issue}\n")

    PATHS = ("--paths", "shop/02=src/page.py", "--paths", "shop/03=src/mail")

    def test_two_tickets_that_share_no_path(self):
        self.assertEqual(self.picks("--capacity", "3", *self.PATHS), ["shop/02", "shop/03"])

    def test_a_shared_path_keeps_them_apart(self):
        args = ("--capacity", "3", "--paths", "shop/02=src/page.py,src/mail/send.py", "--paths", "shop/03=./src/mail/")
        self.assertEqual(self.picks(*args), ["shop/02"])
        self.assertIn("src/mail/send.py", self.why("shop/03", *args))
        args = ("--capacity", "3", "--paths", "shop/02=src/mail/*.py", "--paths", "shop/03=src/mail/text.py")
        self.assertEqual(self.picks(*args), ["shop/02"])

    def test_names_that_only_start_the_same_do_not_overlap(self):
        self.assertEqual(self.picks("--capacity", "2", "--paths", "shop/02=src/mail", "--paths", "shop/03=src/mailer"),
                         ["shop/02", "shop/03"])

    def test_no_paths_means_never_beside_another(self):
        self.assertEqual(self.picks("--capacity", "3"), ["shop/02"])
        self.assertIn("paths not stated", self.why("shop/03", "--capacity", "3"))
        args = ("--capacity", "3", "--paths", "shop/03=src/mail")
        self.assertEqual(self.picks(*args), ["shop/03"])
        self.assertIn("paths not stated", self.why("shop/02", *args))

    def test_capacity(self):
        got = self.data(*self.PATHS)
        self.assertEqual((got["recommended"], got["capacity"]), ([], None))
        self.assertIn("--capacity", self.run_tool(*self.PATHS)[1])
        self.assertEqual(self.picks("--capacity", "1", *self.PATHS), ["shop/02"])
        self.assertIn("no free lane", self.why("shop/03", "--capacity", "1", *self.PATHS))

    def test_a_running_lane_holds_its_ticket_its_paths_and_its_place(self):
        self.lanes(a=self.brief("a", "`src/mail/send.py`, `new.py`.", "shop/02"))
        self.assertEqual(self.states()["02"], "active")
        self.assertIn("lanes/a/BRIEF.md", " ".join(self.one("shop/02")["reasons"]))
        self.assertIn("lane a", self.why("shop/03", "--capacity", "3", *self.PATHS))
        self.assertEqual(self.picks("--capacity", "2", "--paths", "shop/03=docs/guide.md"), ["shop/03"])
        self.assertEqual(self.picks("--capacity", "1", "--paths", "shop/03=docs/guide.md"), [])

    def test_a_short_file_name_in_a_brief_is_found_in_the_base(self):
        self.lanes(a=self.brief("a", "`text.py` and its tests."))
        self.assertEqual(self.data()["lanes"][0]["paths"], ["src/mail/text.py"])
        self.assertIn("src/mail/text.py", self.why("shop/03", "--capacity", "3", *self.PATHS))

    def test_a_lane_whose_paths_cannot_be_read(self):
        self.lanes(a=self.brief("a", "the mail module."))
        self.assertEqual(self.picks("--capacity", "3", *self.PATHS), [])
        self.assertIn("lane a", self.why("shop/02", "--capacity", "3", *self.PATHS))
        self.assertEqual(self.picks("--capacity", "3", "--lane-paths", "a=src/mail", *self.PATHS), ["shop/02"])
        self.assertEqual(self.picks("--capacity", "3", "--idle", "a", *self.PATHS), ["shop/02", "shop/03"])

    def test_a_lane_is_free_once_its_slice_is_accepted(self):
        self.lanes(a="# Result: S-7\n\nDone.\n\n---\n" + self.brief("a", "`src/page.py`.", "shop/02"))
        self.log(f"validated S-7 at {self.tip[:9]}: accepted", when="2026-01-03 08:00")   # before this brief
        self.assertEqual(self.states()["02"], "active")
        self.log(f"validated a S-7 at {self.tip[:9]} (DONE 11:00): sent back: no test", when="2026-01-03 11:00")
        self.assertEqual(self.states()["02"], "active")
        self.log(f"validated a S-7 at {self.tip[:9]} (DONE 12:00): accepted", when="2026-01-03 12:00")
        self.assertEqual(self.states()["02"], "ready")
        self.assertEqual(self.picks("--capacity", "1", *self.PATHS), ["shop/02"])

    def test_accepted_work_outside_the_base_keeps_its_paths(self):
        self.lanes(a=self.brief("a", "`src/page.py`."))
        self.git("switch", "-q", "-c", "lane")
        tip = self.commit("page")
        self.git("switch", "-q", "main")
        self.log(f"validated S-7 at {tip[:9]}: accepted, not merged", when="2026-01-03 12:00")
        self.assertIn("lane a", self.why("shop/02", "--capacity", "1", *self.PATHS))
        self.assertEqual(self.picks("--capacity", "1", *self.PATHS), ["shop/03"])

    def test_holds_and_labels(self):
        self.issue("03-mail", ticket("03", "Mail", "01", status="needs-info"))
        self.commit()
        self.assertEqual(self.states("--hold", "shop/02=owner looks first")["02"], "held")
        self.assertIn("owner looks first", self.run_tool("--hold", "shop/02=owner looks first")[1])
        self.assertEqual(self.states()["03"], "not-ready")
        self.issue("03-mail", ticket("03", "Mail", "01", status="wontfix"))
        self.commit()
        self.assertIn("will not be built", " ".join(self.one("shop/04")["reasons"]))

    def test_a_ticket_that_differs_from_the_base(self):
        self.issue("02-page", ticket("02", "Page", "01", boxes="- [ ] Another\n"))
        self.assertIn("differs from the copy in the base", " ".join(self.one("shop/02")["notes"]))

    def test_arguments_it_cannot_use(self):
        for args, needle in ((("--paths", "shop/09=src"), "shop/09"), (("--paths", "shop/02"), "="),
                             (("--paths", "shop/02=/etc/x"), "/etc/x"), (("--paths", "shop/02=../x"), "../x"),
                             (("--capacity", "0"), "--capacity"), (("--capacity", "many"), "--capacity"),
                             (("--hold", "shop/02="), "reason"), (("--idle", "q"), "lane q")):
            with self.subTest(args=args):
                code, out = self.run_tool(*args)
                self.assertEqual(code, 2, out)
                self.assertIn(needle, out)

    def test_same_input_same_bytes(self):
        self.lanes(a=self.brief("a", "`docs/guide.md`."), b=self.brief("b", "`src/page.py`.", name="S-8"))
        for args in (("--capacity", "4", *self.PATHS), ("--capacity", "4", *self.PATHS, "--json")):
            self.assertEqual(self.run_tool(*args), self.run_tool(*args))


class Stories(Fixture):
    def stories(self) -> dict[int, tuple[str, list[str]]]:
        return {s["number"]: (s["state"], s["tickets"]) for s in self.data()["stories"]}

    def test_stories_and_their_tickets(self):
        self.write(".scratch/shop/spec.md",
                   "# Shop\n\n## User Stories\n\n1. One\n2. Two\n3. Three\n4. Four\n\n## Notes\n\n9. No\n")
        self.issue("01-a", ticket("01", "A", covers="1, 2"))
        self.issue("02-b", ticket("02", "B", covers="stories 2-3"))
        self.issue("03-c", ticket("03", "C"))
        self.accept("shop/01", self.commit())
        self.assertEqual(self.stories(), {1: ("accepted", ["shop/01"]), 2: ("open", ["shop/01", "shop/02"]),
                                          3: ("open", ["shop/02"]), 4: ("uncovered", [])})
        self.assertIn("not traced", " ".join(self.one("shop/03")["notes"]))
        out = self.run_tool()[1]
        self.assertIn("uncovered: 4", out)

    def test_covers_that_does_not_fit_the_spec(self):
        self.write(".scratch/shop/spec.md", "# Shop\n\n## User Stories\n\n1. One\n")
        self.issue("01-a", ticket("01", "A", covers="1, 8"))
        self.issue("02-b", ticket("02", "B", covers="the first one"))
        self.commit()
        self.assertIn("story 8", " ".join(self.one("shop/01")["notes"]))
        self.assertIn("not traced", " ".join(self.one("shop/02")["notes"]))

    def test_a_spec_without_numbered_stories(self):
        self.issue("01-a", ticket("01", "A", covers="1"))
        self.commit()
        self.assertIn("no spec.md", " ".join(self.data()["notes"]))
        self.write(".scratch/shop/spec.md", "# Shop\n\n## User Stories\n\n1. One\n1. Two\n")
        self.assertIn("more than once", " ".join(self.data()["notes"]))
        self.assertEqual(self.stories(), {})


class Cases(Fixture):
    def test_the_guard_sees_a_write(self):
        """run_raw compares these hashes around every run of the command, so they must see each kind of change."""
        self.diamond()
        seen = {tree_hash(self.top)}
        for change in (lambda: (self.planning / "LOG.md").write_text("# Log\n\n"), lambda: self.git("branch", "other"),
                       lambda: (self.top / "tools/__pycache__").mkdir(), lambda: self.git("update-index", "--chmod=+x",
                                                                                          ".scratch/shop/issues/01-table.md")):
            change()
            seen.add(tree_hash(self.top))
        self.assertEqual(len(seen), 5)

    def test_a_chain_opens_one_ticket_at_a_time(self):
        for n in range(1, 6):
            self.issue(f"0{n}-step", ticket(f"0{n}", f"Step {n}", f"0{n - 1}" if n > 1 else "None"))
        tip = self.commit()
        for n in range(1, 6):
            self.assertEqual([k for k, v in self.states().items() if v == "ready"], [f"0{n}"])
            self.accept(f"shop/0{n}", tip, name=f"S-{n}")
        self.assertEqual(set(self.states().values()), {"done"})

    def test_a_line_counts_for_its_own_feature_only(self):
        self.issue("01-a", ticket("01", "Start"), feature="admin")
        self.issue("02-b", ticket("02", "Next", "01, shop/01"), feature="admin")
        self.accept("shop/01", self.diamond())
        got = {t["id"]: t["state"] for t in self.data("--feature", "admin")["tickets"]}
        self.assertEqual(got, {"admin/01": "ready", "admin/02": "blocked", "shop/01": "done", "shop/02": "ready",
                               "shop/03": "ready", "shop/04": "blocked"})

    def test_solo_work_keeps_the_log_in_the_product(self):
        tip = self.diamond()
        self.write("LOG.md", f"# Log\r\n2026-01-02 10:00 | validated S-1 (shop/01, all) at {tip[:9]}: accepted\r\n")
        code, out = self.run_raw("--product", "product", "--planning", "product", "--base", "main", "--capacity", "1")
        self.assertEqual(code, 0, out)
        self.assertIn("Recommended: shop/02\n", out)

    def test_a_feature_named_in_another_language(self):
        self.issue("01-a", ticket("01", "注文"), feature="注文 [2]")
        self.accept("注文 [2]/01", self.commit())
        got = self.one("注文 [2]/01")
        self.assertEqual((got["state"], got["notes"]), ("done", []))

    def test_a_title_cannot_color_the_terminal(self):
        self.issue("01-a", ticket("01", "Red \x1b[31m title"))
        self.commit()
        self.assertNotIn("\x1b", self.run_tool()[1])

    def test_one_bad_line_does_not_stop_the_command(self):
        tip = self.diamond()
        self.log(f"validated S-1 (shop/01, all) at {tip[:9]}: accepted", when="2026-13-45 10:00")
        (self.planning / "lanes/a").mkdir(parents=True)
        (self.planning / "lanes/lanes.conf").write_text("a  dev:a  claude  mid  medium  lanes/a/BRIEF.md  ../wt\n")
        (self.planning / "lanes/a/BRIEF.md").write_text("Owned paths: `src/../../x.py`, `src/page.py`.\n")
        self.assertEqual(self.states()["01"], "unknown")
        self.assertEqual(self.data()["lanes"][0]["paths"], ["src/page.py"])

    def test_a_log_it_cannot_read_is_bad_input(self):
        self.diamond()
        (self.planning / "LOG.md").write_bytes(b"\xff\xfe")
        code, out = self.run_tool()
        self.assertEqual(code, 2)
        self.assertIn("LOG.md", out)


class SkillText(Fixture):
    """The forms the skills tell an agent to write are the forms this command reads."""

    def skill(self, name: str) -> str:
        for folder in (KIT / "skills", KIT / ".agents/skills"):
            if (folder / name / "SKILL.md").exists():
                return (folder / name / "SKILL.md").read_text(encoding="utf-8")
        raise FileNotFoundError(name)

    def test_the_acceptance_line_of_both_closing_skills_counts(self):
        form = "validated SLICE_ID (FEATURE/NN, all|part) at TIP: accepted"
        tip = self.diamond()
        for name in ("validate-close", "start-slice"):
            with self.subTest(skill=name):
                self.assertIn(form, self.skill(name))
        self.log(form.replace("SLICE_ID", "S-1").replace("FEATURE/NN", "shop/01").replace("all|part", "all").replace("TIP", tip[:9]))
        self.assertEqual(self.states()["01"], "done")

    def test_the_ticket_template_is_valid_with_and_without_covers(self):
        body = self.skill("to-tickets").split("<local-ticket-template>")[1].split("</local-ticket-template>")[0].strip()
        self.assertIn("**Covers:**", body)
        self.write(".scratch/shop/spec.md", "# Shop\n\n## User Stories\n\n1. One\n2. Two\n")
        filled = body.replace("<NN>", "01").replace("<Ticket title>", "Start")
        filled = "\n".join("**Blocked by:** None (can start immediately)" if line.startswith("**Blocked by:**") else
                           "**Covers:** 1, 2" if line.startswith("**Covers:**") else line for line in filled.split("\n"))
        self.issue("01-start", filled + "\n")
        self.commit()
        self.assertEqual([s["tickets"] for s in self.data()["stories"]], [["shop/01"], ["shop/01"]])
        self.issue("01-start", "\n".join(line for line in filled.split("\n") if not line.startswith("**Covers:**")) + "\n")
        self.assertEqual(self.states(), {"01": "ready"})


if __name__ == "__main__":
    unittest.main()
