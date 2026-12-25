#!/usr/bin/env python3
"""Tests for scripts/owner_page.py (build and --files). Standard library only.

Run:  python3 -m unittest tests/test_owner_page.py
The --check path (headless render at 390 px) is proved by one run on scripts/examples/change-page.json, not here.
"""
from __future__ import annotations

import base64
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "owner_page.py"
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)
ASK = 'To approve, reply "approve FIX-1". To ask for a change, give the change number.'

SPEC = {
    "title": "Fixture page",
    "search": "A page for a test.",
    "header": ["This is a <strong>fixture</strong>."],
    "ask": ASK,
    "changes": [
        {"tag": "Screen", "text": "One new sentence.", "section": "c1"},
        {"tag": "New", "text": "A new step.", "section": "c2"},
    ],
    "sections": [
        {
            "id": "c1",
            "heading": "1. A sentence",
            "note": "A <em>note</em>.",
            "words": [{"label": "Under the button", "removed": "Old words.", "added": "New words.", "after": "(same for on)"}],
            "figures": [
                {
                    "caption": "Caption <script>alert(1)</script>",
                    "phone": "a-390.png",
                    "desktop": "a-1440.png",
                    "outlines": [{"change": 1, "left": 2.5, "top": 10, "width": 95, "height": 8}],
                }
            ],
        },
        {
            "id": "c2",
            "heading": "2. A step",
            "note": "Note.",
            "figures": [{"caption": "Step", "phone": "b-390.png"}],
        },
    ],
    "bands": [
        {"heading": "Questions", "alt": False, "paragraphs": ["Q one?"]},
    ],
    "footer": "Built by a test.",
}


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, timeout=60)


class OwnerPage(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for name in ("a-390.png", "a-1440.png", "b-390.png"):
            (self.root / name).write_bytes(PNG)
        self.out = self.root / "out"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def build(self, spec: dict) -> subprocess.CompletedProcess:
        path = self.root / "spec.json"
        path.write_text(json.dumps(spec), encoding="utf-8")
        return run(str(path), str(self.out))

    def refused(self, spec: dict, *words: str) -> None:
        res = self.build(spec)
        self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
        lines = res.stderr.strip().splitlines()
        self.assertEqual(len(lines), 1, res.stderr)
        for word in words:
            self.assertIn(word, lines[0])
        self.assertFalse((self.out / "index.html").exists())

    def test_builds_page_and_copies_pictures(self) -> None:
        res = self.build(SPEC)
        self.assertEqual(res.returncode, 0, res.stderr)
        html = (self.out / "index.html").read_text(encoding="utf-8")
        self.assertIn("<title>Fixture page</title>", html)
        self.assertIn("<strong>fixture</strong>", html)
        self.assertIn("<ins>New words.</ins>", html)
        self.assertIn("<del>Old words.</del>", html)
        self.assertIn('id="c1"', html)
        self.assertIn('href="#c2"', html)
        self.assertIn('src="shots/a-390.png"', html)
        self.assertIn('href="shots/a-1440.png"', html)
        self.assertIn("left:2.5%", html)
        for name in ("a-390.png", "a-1440.png", "b-390.png"):
            self.assertEqual((self.out / "shots" / name).read_bytes(), PNG)

    def test_escapes_spec_strings(self) -> None:
        self.build(SPEC)
        html = (self.out / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)

    def test_ask_text_is_exact(self) -> None:
        self.build(SPEC)
        html = (self.out / "index.html").read_text(encoding="utf-8")
        self.assertIn('<div class="ask">' + ASK.replace('"', "&quot;") + "</div>", html)

    def test_refuses_missing_picture(self) -> None:
        spec = copy.deepcopy(SPEC)
        spec["sections"][0]["figures"][0]["phone"] = "nope.png"
        self.refused(spec, "sections[0].figures[0].phone", "nope.png")

    def test_refuses_outline_outside_range(self) -> None:
        spec = copy.deepcopy(SPEC)
        spec["sections"][0]["figures"][0]["outlines"][0]["width"] = 101
        self.refused(spec, "sections[0].figures[0].outlines[0].width")

    def test_refuses_change_with_no_section(self) -> None:
        spec = copy.deepcopy(SPEC)
        spec["changes"][1]["section"] = "c9"
        self.refused(spec, "changes[1].section", "c9")
        del spec["changes"][1]["section"]
        self.refused(spec, "changes[1].section")

    def test_refuses_empty_ask(self) -> None:
        spec = copy.deepcopy(SPEC)
        spec["ask"] = "  "
        self.refused(spec, "ask")

    def test_refuses_outline_for_unknown_change(self) -> None:
        spec = copy.deepcopy(SPEC)
        spec["sections"][0]["figures"][0]["outlines"][0]["change"] = 7
        self.refused(spec, "sections[0].figures[0].outlines[0].change")

    def test_files_lists_page_and_every_picture(self) -> None:
        self.build(SPEC)
        res = run("--files", str(self.out))
        self.assertEqual(res.returncode, 0, res.stderr)
        files = json.loads(res.stdout)
        self.assertEqual(
            sorted(f["as"] for f in files),
            ["index.html", "shots/a-1440.png", "shots/a-390.png", "shots/b-390.png"],
        )
        for f in files:
            self.assertTrue(Path(f["path"]).is_absolute())
            self.assertTrue(Path(f["path"]).is_file())


if __name__ == "__main__":
    unittest.main()
