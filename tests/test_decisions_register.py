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


if __name__ == "__main__":
    unittest.main()
