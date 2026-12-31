#!/usr/bin/env python3
"""Tests for which register tools/decisions.py reads. Standard library only.

Run:  python3 -m unittest tests.test_decisions_register -v
Why: on 2026-12-22 a coordinator restart ran `decisions.py list --open` in the planning repository,
whose own register is empty, and was told "0 shown" while three decisions were open in the
product's register. An empty or missing register must refuse, and a planning repository names
the register in force in decisions/REGISTER.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "scripts" / "decisions.py"
OPEN = {"id": "D-001", "title": "An open question", "status": "open", "owner": "operator", "kind": "scope",
        "asked_at": "2026-12-22 10:00", "answer_by": "2099-01-01 10:00", "default_if_no_answer": "hold",
        "recommendation": "r", "options": [], "assumes": [], "impact": None, "decided_at": None, "decision": None,
        "decided_by": None, "blocks": [], "supersedes": [], "superseded_by": [], "detail": "decisions/D-001.md"}


class Case(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.planning = self.root / "planning"
        (self.planning / "decisions").mkdir(parents=True)
        self.product = self.root / "product" / "decisions"
        self.product.mkdir(parents=True)
        (self.product / "register.jsonl").write_text(json.dumps(OPEN) + "\n")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_tool(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(TOOL), *args], cwd=self.planning, capture_output=True, text=True)

    def point(self, text: str = "../product/decisions/register.jsonl") -> None:
        (self.planning / "decisions" / "REGISTER").write_text(text + "\n")


class EmptyRegister(Case):
    def test_list_on_a_missing_register_refuses_and_says_what_to_do(self) -> None:
        done = self.run_tool("list", "--open")
        self.assertEqual(2, done.returncode)
        self.assertNotIn("shown", done.stdout)
        self.assertIn("decisions/REGISTER", done.stderr)
        self.assertIn("--register", done.stderr)

    def test_expire_on_an_empty_register_refuses(self) -> None:
        (self.planning / "decisions" / "register.jsonl").write_text("")
        done = self.run_tool("expire")
        self.assertEqual(2, done.returncode)
        self.assertNotIn("default(s) applied", done.stdout)

    def test_add_on_a_missing_register_starts_one(self) -> None:
        done = self.run_tool("add", "--title", "First", "--kind", "wording", "--rec", "Say it plainly")
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn('"D-001"', (self.planning / "decisions" / "register.jsonl").read_text())


class Pointer(Case):
    def test_list_follows_the_pointer(self) -> None:
        self.point()
        done = self.run_tool("list", "--open")
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("D-001", done.stdout)
        self.assertIn("1 shown", done.stdout)

    def test_add_through_the_pointer_writes_beside_the_register_and_stores_a_product_relative_detail(self) -> None:
        self.point()
        done = self.run_tool("add", "--title", "Second", "--kind", "wording", "--rec", "r")
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertTrue((self.product / "D-002.md").exists())
        self.assertFalse((self.planning / "decisions" / "D-002.md").exists())
        last = json.loads((self.product / "register.jsonl").read_text().splitlines()[-1])
        self.assertEqual("decisions/D-002.md", last["detail"])

    def test_register_flag_overrides_the_pointer(self) -> None:
        self.point("../nowhere/register.jsonl")
        done = self.run_tool("--register", str(self.product / "register.jsonl"), "list", "--open")
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("1 shown", done.stdout)

    def test_a_pointer_to_a_missing_register_refuses_and_names_the_pointer(self) -> None:
        self.point("../nowhere/register.jsonl")
        done = self.run_tool("list")
        self.assertEqual(2, done.returncode)
        self.assertIn("decisions/REGISTER", done.stderr)
        self.assertIn("nowhere", done.stderr)


FULL_ASK = ("add", "--title", "Ship export in 1.1", "--kind", "scope", "--rec", "A: ship CSV only",
            "--option", "A: CSV only in 1.1", "--option", "B: CSV and JSON in 1.2",
            "--pro", "A: people get export now", "--con", "A: JSON users wait",
            "--pro", "B: one export page, finished", "--con", "B: nothing ships in 1.1",
            "--product-impact", "Export page only", "--timeline-impact", "A: none. B: lane b idle one day",
            "--answer-by", "2099-01-01 10:00")


class WholeAsk(Case):
    """Owner standard (2026-12-22): every owner ask carries the recommendation and its alternatives, the pros
    and cons of each, and the impact on the product and on the development timeline."""

    def setUp(self) -> None:
        super().setUp()
        self.point()

    @staticmethod
    def without(*values: str) -> list[str]:
        """FULL_ASK with each named flag value removed, together with its flag."""
        args = list(FULL_ASK)
        for value in values:
            i = args.index(value)
            del args[i - 1:i + 1]
        return args

    def entries(self) -> list[dict]:
        return [json.loads(line) for line in (self.product / "register.jsonl").read_text().splitlines() if line.strip()]

    def test_a_whole_ask_is_stored_and_shown_with_pros_cons_and_both_impacts(self) -> None:
        done = self.run_tool(*FULL_ASK)
        self.assertEqual(0, done.returncode, done.stderr)
        x = self.entries()[-1]
        self.assertEqual(["A: people get export now", "B: one export page, finished"], x["pros"])
        self.assertEqual(["A: JSON users wait", "B: nothing ships in 1.1"], x["cons"])
        self.assertEqual("Export page only", x["product_impact"])
        self.assertEqual("A: none. B: lane b idle one day", x["timeline_impact"])
        page = (self.product / "D-002.md").read_text()
        for text in ("Pro: people get export now", "Con: nothing ships in 1.1", "## Impact on the product",
                     "Export page only", "## Impact on the development timeline", "lane b idle one day"):
            self.assertIn(text, page)
        digest = self.run_tool("--now", "2026-12-22 12:00", "digest")
        self.assertEqual(0, digest.returncode, digest.stderr)
        for text in ("pro: people get export now", "con: JSON users wait", "product: Export page only",
                     "timeline: A: none. B: lane b idle one day"):
            self.assertIn(text, digest.stdout)

    def test_the_digest_prints_every_field_whole(self) -> None:
        # The owner asked for the full format of every decision, with nothing cut short.
        # The digest cut titles at 80 characters, options at 100 and impacts at 160.
        long = " and then some more words the owner must read before answering" * 4
        ask = ["add", "--title", "Title" + long, "--kind", "scope", "--rec", "A: recommend" + long,
               "--option", "A: first" + long, "--option", "B: second" + long,
               "--pro", "A: first pro" + long, "--con", "A: first con" + long,
               "--pro", "B: second pro" + long, "--con", "B: second con" + long,
               "--product-impact", "Product" + long, "--timeline-impact", "Timeline" + long,
               "--assumes", "Assumes" + long, "--answer-by", "2099-01-01 10:00"]
        self.assertEqual(0, self.run_tool("--now", "2026-12-22 11:00", *ask).returncode)
        call = self.run_tool("--now", "2026-12-22 11:00", "add", "--title", "Call" + long, "--kind", "wording",
                             "--rec", "r", "--decided", "Decided" + long, "--decided-at", "2026-12-22 11:00")
        self.assertEqual(0, call.returncode, call.stderr)
        digest = self.run_tool("--now", "2026-12-22 12:00", "digest")
        self.assertEqual(0, digest.returncode, digest.stderr)
        for head in ("Title", "A: recommend", "A: first", "B: second", "first pro", "first con", "second pro", "second con",
                     "Product", "Timeline", "Assumes", "Call", "Decided"):
            with self.subTest(field=head):
                self.assertIn(head + long, digest.stdout)

    def test_an_owner_ask_missing_any_part_is_refused_and_nothing_is_stored(self) -> None:
        cases = {
            "Export page only": "impact on the product",
            "A: none. B: lane b idle one day": "impact on the development timeline",
        }
        for value, words in cases.items():
            with self.subTest(missing=words):
                done = self.run_tool(*self.without(value))
                self.assertEqual(2, done.returncode)
                self.assertIn(words, done.stderr)
                self.assertEqual(1, len(self.entries()))

    def test_an_option_without_its_own_pro_and_con_is_refused(self) -> None:
        for value, words in (("B: nothing ships in 1.1", "a con for option B"), ("A: people get export now", "a pro for option A")):
            with self.subTest(missing=words):
                done = self.run_tool(*self.without(value))
                self.assertEqual(2, done.returncode)
                self.assertIn(words, done.stderr)
                self.assertEqual(1, len(self.entries()))

    def test_an_owner_ask_with_no_alternative_is_refused(self) -> None:
        done = self.run_tool(*self.without("B: CSV and JSON in 1.2", "B: one export page, finished", "B: nothing ships in 1.1"))
        self.assertEqual(2, done.returncode)
        self.assertIn("at least two options", done.stderr)

    def test_a_coordinator_call_and_an_imported_decision_need_no_pros_or_cons(self) -> None:
        self.assertEqual(0, self.run_tool("add", "--title", "Wording", "--kind", "wording", "--rec", "r").returncode)
        done = self.run_tool("add", "--title", "Old", "--kind", "scope", "--rec", "r", "--decided", "r",
                             "--decided-at", "2026-11-01")
        self.assertEqual(0, done.returncode, done.stderr)

    def test_a_decided_time_ahead_of_the_clock_is_refused_and_nothing_is_stored(self) -> None:
        # 2026-12-22: a coordinator guessed --decided-at 21:12 at 21:06; the register kept a future stamp.
        before = len(self.entries())
        done = self.run_tool("--now", "2026-12-22 21:06", "add", "--title", "Later", "--kind", "test-only", "--rec", "r",
                             "--decided", "r", "--decided-at", "2026-12-22 21:12")
        self.assertEqual(2, done.returncode, done.stderr)
        self.assertIn("ahead of the clock", done.stderr)
        self.assertEqual(before, len(self.entries()))
        done = self.run_tool("--now", "2026-12-22 21:06", "add", "--title", "Now", "--kind", "test-only", "--rec", "r",
                             "--decided", "r", "--decided-at", "2026-12-22 21:06")
        self.assertEqual(0, done.returncode, done.stderr)

    def test_validate_flags_an_open_owner_ask_missing_parts_but_not_a_decided_one(self) -> None:
        done = self.run_tool("validate")
        self.assertEqual(1, done.returncode)
        self.assertIn("D-001", done.stdout)
        self.assertIn("timeline", done.stdout)
        reg = self.entries()
        reg[0].update(status="decided", decision="r", decided_at="2026-12-22T11:00")
        (self.product / "register.jsonl").write_text("".join(json.dumps(x) + "\n" for x in reg))
        done = self.run_tool("validate")
        self.assertEqual(0, done.returncode, done.stdout)

    def test_a_register_written_before_the_standard_still_reads_and_validates(self) -> None:
        # An old open ask has none of the new fields, even no options list. Every command reads it; validate says what is missing.
        old = {k: v for k, v in OPEN.items() if k not in ("options", "assumes", "impact")}
        (self.product / "register.jsonl").write_text(json.dumps(old) + "\n")
        for args in (("list", "--open"), ("digest",), ("validate",), ("list",)):
            with self.subTest(command=args[0]):
                done = self.run_tool(*args)
                self.assertNotIn("Traceback", done.stderr)
                self.assertIn(done.returncode, (0, 1), done.stderr)
        done = self.run_tool("validate")
        self.assertEqual(1, done.returncode)
        self.assertIn("D-001: list at least two options", done.stdout)
        self.assertIn("impact on the product", done.stdout)

    def test_a_command_that_fails_leaves_the_register_as_it_was(self) -> None:
        before = (self.product / "register.jsonl").read_text()
        done = self.run_tool("add", "--title", "Half", "--kind", "scope", "--rec", "A: x", "--option", "A: only one")
        self.assertEqual(2, done.returncode)
        self.assertEqual(before, (self.product / "register.jsonl").read_text())
        self.assertFalse((self.product / "D-002.md").exists())


if __name__ == "__main__":
    unittest.main()
