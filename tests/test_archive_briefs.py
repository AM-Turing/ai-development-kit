#!/usr/bin/env python3
"""Tests for scripts/archive_briefs.py. Standard library only.

Run:  python3 -m unittest tests/test_archive_briefs.py -v
Why: a new brief goes over the old one in lanes/L/BRIEF.md, and the result packet at its top was lost when the
coordinator did not copy it first. The script copies each brief with its packet to the coordinator folder and
never writes over an archive that holds different text.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = next(f / "archive_briefs.py" for f in (HERE, HERE.parent / "scripts", HERE.parent / "tools")
              if (f / "archive_briefs.py").exists())


class ArchiveBriefs(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.plan = self.root / "plan"
        (self.plan / "lanes" / "e").mkdir(parents=True)
        self.lane_root = self.root / "lanes"
        self.coord = self.lane_root / "coordinator"
        self.coord.mkdir(parents=True)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def brief(self, lane: str, text: str) -> None:
        (self.plan / "lanes" / lane).mkdir(parents=True, exist_ok=True)
        (self.plan / "lanes" / lane / "BRIEF.md").write_text(text, encoding="utf-8")

    def run_it(self, *args: str) -> subprocess.CompletedProcess:
        env = {**os.environ, "LANE_ROOT": str(self.lane_root)}
        return subprocess.run([sys.executable, str(SCRIPT), "--planning", str(self.plan), *args],
                              capture_output=True, text=True, env=env, timeout=60)

    def test_archives_brief_with_its_packet_under_any_slice_id(self) -> None:
        for slice_id in ("11-HEADNOTER1", "KIT-THREEFIXES", "D-12.b", "hotfix_3"):
            text = f"# Result: {slice_id}\nDone.\n---\n**Brief** for {slice_id}\n"
            self.brief("e", text)
            done = self.run_it("e")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertEqual((self.coord / f"lane-e-BRIEF-{slice_id}-done.md").read_text(encoding="utf-8"), text)

    def test_same_text_again_is_not_a_second_archive(self) -> None:
        self.brief("e", "# Result: KIT-X\n---\nbrief\n")
        self.run_it("e")
        done = self.run_it("e")
        self.assertEqual(done.returncode, 0)
        self.assertIn("already archived", done.stdout)
        self.assertEqual(len(list(self.coord.iterdir())), 1)

    def test_different_text_never_overwrites_an_archive(self) -> None:
        self.brief("e", "# Result: KIT-X\nfirst\n")
        self.run_it("e")
        self.brief("e", "# Result: KIT-X\nsecond\n")
        self.run_it("e")
        self.brief("e", "# Result: KIT-X\nthird\n")
        self.run_it("e")
        texts = sorted(p.read_text(encoding="utf-8") for p in self.coord.iterdir())
        self.assertEqual(texts, ["# Result: KIT-X\nfirst\n", "# Result: KIT-X\nsecond\n", "# Result: KIT-X\nthird\n"])
        self.assertEqual((self.coord / "lane-e-BRIEF-KIT-X-done.md").read_text(encoding="utf-8"), "# Result: KIT-X\nfirst\n")

    def test_no_result_packet_says_so_and_exits_one(self) -> None:
        self.brief("e", "**Brief 01:57 for lane e: slice KIT-X**\n- Model: x\n")
        done = self.run_it("e")
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("no result packet", done.stdout + done.stderr)
        self.assertIn("# Result: SLICE-ID", done.stdout + done.stderr)  # what to do
        self.assertEqual(list(self.coord.iterdir()), [])

    def test_one_lane_without_a_packet_does_not_stop_the_others(self) -> None:
        self.brief("a", "no packet here\n")
        self.brief("e", "# Result: KIT-X\nok\n")
        done = self.run_it("a", "e")
        self.assertEqual(done.returncode, 1)
        self.assertTrue((self.coord / "lane-e-BRIEF-KIT-X-done.md").exists())

    def test_missing_brief_or_no_lane_is_a_plain_refusal(self) -> None:
        done = self.run_it("zzz")
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("BRIEF.md", done.stdout + done.stderr)
        done = self.run_it()
        self.assertEqual(done.returncode, 2)
        self.assertIn("Usage", done.stderr)

    def test_planning_folder_from_the_script_place_without_the_argument(self) -> None:
        tools = self.plan / "tools"
        tools.mkdir()
        (tools / "archive_briefs.py").write_text(SCRIPT.read_text(encoding="utf-8"), encoding="utf-8")
        self.brief("e", "# Result: KIT-Y\nok\n")
        env = {**os.environ, "LANE_ROOT": str(self.lane_root)}
        done = subprocess.run([sys.executable, str(tools / "archive_briefs.py"), "e"], capture_output=True, text=True,
                              env=env, timeout=60)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertTrue((self.coord / "lane-e-BRIEF-KIT-Y-done.md").exists())

    def test_no_path_of_ours_in_the_script(self) -> None:
        text = SCRIPT.read_text(encoding="utf-8")
        for needle in ("/home/", "ChainFire", "obsidian", "ecosystem-development-planning"):
            self.assertNotIn(needle, text)


if __name__ == "__main__":
    unittest.main()
