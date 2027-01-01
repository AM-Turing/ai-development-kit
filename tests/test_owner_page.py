#!/usr/bin/env python3
"""Tests for scripts/owner_page.py (build and --files). Standard library only.

Run:  python3 -m unittest tests/test_owner_page.py
The --check path (headless render at 390 px) is proved by one run on scripts/examples/change-page.json, not here.
"""
from __future__ import annotations

import base64
import copy
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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

    def test_a_long_path_in_a_words_box_wraps(self) -> None:
        rule = next(line for line in SCRIPT.read_text().splitlines() if line.startswith(".words{"))
        self.assertIn("overflow-wrap:anywhere", rule)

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

    def before_after(self, after_bytes: bytes, **after_extra: str) -> dict:
        (self.root / "after-390.png").write_bytes(after_bytes)
        (self.root / "after-1440.png").write_bytes(after_bytes)
        spec = copy.deepcopy(SPEC)
        figs = spec["sections"][0]["figures"]
        figs[0]["caption"] = "Before: the sentence"
        figs.append({"caption": "After: the sentence", "phone": "after-390.png", "desktop": "after-1440.png", **after_extra})
        return spec

    def test_refuses_same_picture_as_before_and_after_of_one_change(self) -> None:
        spec = self.before_after(PNG)  # a-390.png and after-390.png are two files with the same bytes
        res = self.build(spec)
        self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
        line = res.stderr.strip()
        self.assertEqual(len(line.splitlines()), 1, line)
        for word in ("1. A sentence", "a-390.png", "after-390.png", "Fix:"):
            self.assertIn(word, line)
        self.assertFalse((self.out / "index.html").exists())

    def test_different_before_and_after_pictures_build(self) -> None:
        spec = self.before_after(PNG + b"\0")
        spec["sections"][0]["figures"][0]["desktop"] = "a-1440.png"
        (self.root / "a-1440.png").write_bytes(PNG + b"\1")
        res = self.build(spec)
        self.assertEqual(res.returncode, 0, res.stderr)

    def pairs(self, second_after_same_as_second_before: bool) -> dict:
        """Before 1, After 1, Before 2, After 2. After 1 always equals Before 2 (a step that rightly repeats)."""
        for name, extra in (("p-b1", b"1"), ("p-a1", b"2"), ("p-b2", b"2"),
                            ("p-a2", b"2" if second_after_same_as_second_before else b"3")):
            for size in ("390", "1440"):
                (self.root / f"{name}-{size}.png").write_bytes(PNG + extra)
        spec = copy.deepcopy(SPEC)
        spec["sections"][0]["figures"] = [
            {"caption": f"{word} {n}", "phone": f"p-{word[0].lower()}{n}-390.png",
             "desktop": f"p-{word[0].lower()}{n}-1440.png"}
            for n in (1, 2) for word in ("Before", "After")
        ]
        return spec

    def test_after_equal_to_the_next_pairs_before_builds(self) -> None:
        res = self.build(self.pairs(False))
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_second_pair_with_equal_pictures_is_still_refused(self) -> None:
        res = self.build(self.pairs(True))
        self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
        self.assertIn("p-b2-390.png", res.stderr)
        self.assertIn("p-a2-390.png", res.stderr)

    def test_one_picture_or_words_only_build_as_before(self) -> None:
        self.assertEqual(self.build(SPEC).returncode, 0)
        spec = copy.deepcopy(SPEC)
        del spec["sections"][0]["figures"]
        self.assertEqual(self.build(spec).returncode, 0)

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


def load_module():
    spec = importlib.util.spec_from_file_location("owner_page_under_test", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


try:
    from PIL import Image
except ImportError:  # the cutting tests need Pillow; the missing-Pillow test below does not
    Image = None

NEEDS_PIL = unittest.skipIf(Image is None, "Pillow is not installed for this python; the cutting needs it")


class CutPictures(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.mod = load_module()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    @NEEDS_PIL
    def test_tall_noise_is_cut_within_both_limits(self) -> None:
        width, height = 390, 5000
        raw = os.urandom(width * height * 3)
        src = self.root / "big.png"
        Image.frombytes("RGB", (width, height), raw).save(src)
        self.assertGreater(src.stat().st_size, 256 * 1024)
        parts = self.mod.cut_picture(src, self.root, "section-c1")
        names = [p.name for p in parts]
        self.assertEqual(names, [f"section-c1-{i}.png" for i in range(1, len(parts) + 1)])
        self.assertGreater(len(parts), 1)
        rows = b""
        for part in parts:
            self.assertLessEqual(part.stat().st_size, 200 * 1024)
            with Image.open(part) as im:
                self.assertLessEqual(im.height, 1400)
                self.assertGreater(im.height, 0)
                self.assertEqual(im.width, width)
                rows += im.convert("RGB").tobytes()
        self.assertEqual(rows, raw)

    @NEEDS_PIL
    def test_short_picture_is_one_part(self) -> None:
        src = self.root / "top.png"
        Image.new("RGB", (390, 844), "white").save(src)
        parts = self.mod.cut_picture(src, self.root, "top")
        self.assertEqual([p.name for p in parts], ["top-1.png"])

    def test_look_file_lists_every_part_and_counts(self) -> None:
        paths = [self.root / "top-1.png", self.root / "top-2.png"]
        lines = self.mod.write_look(self.root, paths)
        text = (self.root / "LOOK.txt").read_text(encoding="utf-8").splitlines()
        self.assertEqual(text, lines)
        self.assertEqual(len(text), 3)
        self.assertEqual(text[0], str(self.root / "top-1.png"))
        self.assertEqual(text[1], str(self.root / "top-2.png"))
        self.assertEqual(text[2], "2 parts")

    def test_missing_pillow_names_the_package(self) -> None:
        with mock.patch.dict(sys.modules, {"PIL": None}), self.assertRaises(self.mod.SpecError) as ctx:
            self.mod.check(self.root, self.root / "check")
        msg = str(ctx.exception)
        self.assertIn("pillow", msg.lower())
        self.assertIn("pip install", msg)
        self.assertFalse((self.root / "check").exists())


if __name__ == "__main__":
    unittest.main()
