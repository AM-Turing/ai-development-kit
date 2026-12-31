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
        r = subprocess.run([sys.executable, str(find("ticket_graph.py")), *args], capture_output=True, env=self.env,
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


if __name__ == "__main__":
    unittest.main()
