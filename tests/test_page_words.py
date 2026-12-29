#!/usr/bin/env python3
"""Tests for page_words.py (git diff to the words an owner page shows). Standard library only.

Run:  python3 -m unittest tools.test_page_words -v   (kit: python3 -m unittest tests/test_page_words.py -v)
Why: lanes wrote their own spec builders 179 times to copy before and after words by hand. One read-only script
takes them from git, so a page never shows a lane's own draft as the "before". These tests build a temp repo with
two commits and pin the entry shape, the word-level split, the line at TIP, whole files added or removed, and that
owner_page.py builds a page from the output.
"""
from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


def find(name: str) -> Path:
    for folder in (HERE, HERE.parent / "scripts", HERE.parent / "tools"):
        if (folder / name).exists():
            return folder / name
    raise FileNotFoundError(name)


KEYS = {"label", "before", "removed", "added", "after"}


def git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                        "-c", "commit.gpgsign=false", *args], capture_output=True, text=True, check=True)
    return r.stdout.strip()


class PageWordsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.repo = Path(cls.tmp.name)
        git(cls.repo, "init", "-q")
        (cls.repo / "docs").mkdir()
        (cls.repo / "src").mkdir()
        (cls.repo / "docs/flow.md").write_text(
            "# Flow\n\nThe set is CANCELLED when all fail today.\nLast line stays.\n")
        (cls.repo / "src/mod.py").write_text("def hello():\n    return 'hello world'\n")
        (cls.repo / "old.txt").write_text("gone one\ngone two\n")
        git(cls.repo, "add", "-A")
        git(cls.repo, "commit", "-q", "-m", "base")
        cls.base = git(cls.repo, "rev-parse", "HEAD")
        (cls.repo / "docs/flow.md").write_text(
            "# Flow\n\nA new line goes in above.\n\nThe set is `CANCELLED` when all fail today.\nLast line stays.\n")
        (cls.repo / "src/mod.py").write_text("def hello():\n    return 'hello there world'\n")
        (cls.repo / "new.md").write_text("Brand new words.\nSecond line.\n")
        (cls.repo / "old.txt").unlink()
        git(cls.repo, "add", "-A")
        git(cls.repo, "commit", "-q", "-m", "tip")
        cls.tip = git(cls.repo, "rev-parse", "HEAD")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_pw(self, *paths: str, base: str | None = None, tip: str | None = None):
        r = subprocess.run(["python3", str(find("page_words.py")), str(self.repo), base or self.base,
                            tip or self.tip, *paths], capture_output=True, text=True)
        return r

    def entries(self, *paths: str) -> list[dict]:
        r = self.run_pw(*paths)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_shape(self):
        for e in self.entries("docs", "src", "new.md", "old.txt"):
            self.assertTrue(set(e) <= KEYS, e)
            self.assertIn("label", e)
            self.assertTrue(all(isinstance(v, str) for v in e.values()), e)

    def test_word_level_split(self):
        found = [e for e in self.entries("docs/flow.md") if e.get("removed") == "CANCELLED"]
        self.assertEqual(len(found), 1)
        e = found[0]
        self.assertEqual(e["added"], "`CANCELLED`")
        self.assertEqual(e["before"], "The set is")
        self.assertEqual(e["after"], "when all fail today.")

    def test_label_names_line_at_tip(self):
        e = [e for e in self.entries("docs/flow.md") if e.get("removed") == "CANCELLED"][0]
        self.assertEqual(e["label"], "docs/flow.md:5")
        self.assertEqual(self.entries("src/mod.py")[0]["label"], "src/mod.py:2")

    def test_python_file_inserted_word(self):
        e = self.entries("src/mod.py")[0]
        self.assertEqual(e.get("removed", ""), "")
        self.assertEqual(e["added"], "there")

    def test_file_added_whole(self):
        es = self.entries("new.md")
        self.assertEqual(len(es), 1)
        self.assertIn("new.md", es[0]["label"])
        self.assertIn("Brand new words.", es[0]["added"])
        self.assertNotIn("removed", es[0])

    def test_file_removed_whole(self):
        es = self.entries("old.txt")
        self.assertEqual(len(es), 1)
        self.assertIn("old.txt", es[0]["label"])
        self.assertIn("gone one", es[0]["removed"])
        self.assertNotIn("added", es[0])

    def test_no_change_prints_empty_list(self):
        self.assertEqual(self.entries("docs/nothing-here.md"), [])

    def test_bad_argument_exits_2(self):
        r = self.run_pw("docs", base="not-a-commit")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(len(r.stderr.strip().splitlines()), 1)

    def test_read_only(self):
        before = git(self.repo, "status", "--porcelain")
        self.entries("docs", "src")
        self.assertEqual(git(self.repo, "status", "--porcelain"), before)

    def test_owner_page_builds_from_output(self):
        words = self.entries("docs/flow.md")
        spec = {
            "title": "Fixture page", "search": "A page for a test.", "header": ["A fixture."],
            "ask": 'To approve, reply "approve FIX-1". To ask for a change, give the change number.',
            "changes": [{"tag": "Words", "text": "One word got backticks.", "section": "c1"}],
            "sections": [{"id": "c1", "heading": "1. Backticks", "words": words}],
        }
        with tempfile.TemporaryDirectory() as d:
            sp = Path(d) / "spec.json"
            sp.write_text(json.dumps(spec))
            out = Path(d) / "out"
            r = subprocess.run(["python3", str(find("owner_page.py")), str(sp), str(out)],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            page = (out / "index.html").read_text()
            self.assertIn("<del>CANCELLED</del>", page)
            self.assertIn("<ins>`CANCELLED`</ins>", page)


if __name__ == "__main__":
    unittest.main()
