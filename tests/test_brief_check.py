#!/usr/bin/env python3
"""Tests for brief_check.py (a lane brief checker). Standard library only.

Run:  python3 -m unittest tools.test_brief_check -v   (kit: python3 -m unittest tests/test_brief_check.py -v)
Why: briefs copied the same Start, Limits and Close lines, and two slips came from that copying: a first line that
named another slice, and stamps ahead of the clock. The checker fails those and warns about text a skill now holds.
The clock is fixed with --now or BRIEF_CHECK_NOW ("YYYY-MM-DD HH:MM") so the tests do not depend on the time.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


def find(name: str) -> Path:
    for folder in (HERE, HERE.parent / "scripts", HERE.parent / "tools"):
        if (folder / name).exists():
            return folder / name
    raise FileNotFoundError(name)


NOW = "2026-12-28 12:00"
GOOD = (
    "**Brief 11:30 2026-12-28 for lane e: slice KIT-X, one change (dev kit)**\n\n"
    "- Model: Sonnet, medium effort. No workers.\n"
    "- Where: worktree /w, branch b from abc123. Owned paths: tools/x.py and tests/test_x.py.\n\n"
    "**Contract:** do the one thing.\n\n"
    "**Start:** `tools/lane_close.sh e KIT-X START`. **Close:** `tools/lane_close.sh e KIT-X DONE|UNFINISHED|HOLD`.\n"
)


def run(text: str, *args: str, env_now: str | None = NOW):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "BRIEF.md"
        path.write_text(text)
        env = {k: v for k, v in os.environ.items() if k != "BRIEF_CHECK_NOW"}
        if env_now:
            env["BRIEF_CHECK_NOW"] = env_now
        r = subprocess.run([sys.executable, str(find("brief_check.py")), str(path), *args],
                           capture_output=True, text=True, env=env)
        return r.returncode, r.stdout + r.stderr


class BriefCheckTest(unittest.TestCase):
    def test_good_brief_passes(self):
        code, out = run(GOOD, "--slice", "KIT-X")
        self.assertEqual(code, 0, out)
        self.assertNotIn("FAIL", out)
        self.assertNotIn("WARN", out)

    def test_now_option_overrides_environment(self):
        code, out = run(GOOD, "--now", "2026-12-28 11:00", env_now=NOW)
        self.assertEqual(code, 1, out)
        self.assertIn("ahead of the clock", out)

    def test_no_header_fails(self):
        code, out = run(GOOD.replace("**Brief 11:30 2026-12-28 for lane e: slice KIT-X", "Brief for KIT-X"))
        self.assertEqual(code, 1)
        self.assertIn("FAIL", out)
        self.assertIn("first line", out)

    def test_wrong_slice_fails(self):
        code, out = run(GOOD, "--slice", "KIT-OTHER")
        self.assertEqual(code, 1)
        self.assertIn("FAIL first line names KIT-X, not KIT-OTHER", out)

    def test_stamp_ahead_of_clock_fails(self):
        code, out = run(GOOD.replace("11:30", "12:05"))
        self.assertEqual(code, 1)
        self.assertIn("ahead of the clock", out)

    def test_date_first_header_form_passes(self):
        code, out = run(GOOD.replace("Brief 11:30 2026-12-28", "Brief 2026-12-28 11:30"))
        self.assertEqual(code, 0, out)

    def test_missing_start_fails(self):
        code, out = run(GOOD.replace("**Start:** `tools/lane_close.sh e KIT-X START`. ", ""))
        self.assertEqual(code, 1)
        self.assertIn("FAIL no Start line naming KIT-X", out)

    def test_start_naming_another_slice_fails(self):
        code, out = run(GOOD.replace("e KIT-X START", "e KIT-Y START"))
        self.assertEqual(code, 1)
        self.assertIn("FAIL no Start line naming KIT-X", out)

    def test_missing_close_fails(self):
        code, out = run(GOOD.replace("**Close:** `tools/lane_close.sh e KIT-X DONE|UNFINISHED|HOLD`.", ""))
        self.assertEqual(code, 1)
        self.assertIn("FAIL no Close line naming KIT-X", out)

    def test_missing_owned_paths_fails(self):
        code, out = run(GOOD.replace("Owned paths: tools/x.py and tests/test_x.py.", ""))
        self.assertEqual(code, 1)
        self.assertIn("FAIL no owned paths", out)

    def test_warns_on_text_a_skill_holds(self):
        cases = {
            "prlimit --as=4294967296": "run-tests",
            "systemd-run --user --scope": "run-tests",
            "noise only at 3 of 3": "judge-failures",
            "git merge --no-ff": "join-branches",
            "owner_page.py --check OUT": "owner-pages",
            "Never run systemctl, git tag or git stash.": "lanes/LANE-RULES.md",
            "No heredocs, no sed -i.": "lanes/LANE-RULES.md",
            "Never contact 127.0.0.1:8765.": "lanes/LANE-RULES.md",
            "Commit only with git commit -F and a fresh message file.": "lanes/LANE-RULES.md",
        }
        for phrase, pointer in cases.items():
            with self.subTest(phrase=phrase):
                code, out = run(GOOD + f"\n- {phrase}\n")
                self.assertEqual(code, 0, out)
                self.assertIn("WARN", out)
                self.assertIn(pointer, out)

    def test_warns_over_700_words(self):
        code, out = run(GOOD + "\n" + "word " * 700)
        self.assertEqual(code, 0, out)
        self.assertIn("WARN", out)
        self.assertIn("700", out)

    def test_result_packet_on_top_is_skipped(self):
        packet = ("# Result: KIT-OLD\n\nDONE. We ran prlimit --as and systemd-run and git merge --no-ff.\n"
                  "Brief 99:99 2099-01-01 in a result line.\n\n---\n\n")
        code, out = run(packet + GOOD, "--slice", "KIT-X")
        self.assertEqual(code, 0, out)
        self.assertNotIn("WARN", out)

    def test_filled_template_passes(self):
        template = next((p for p in (HERE.parent / "lanes" / "LANE-BRIEF-TEMPLATE.md",
                                     HERE.parent / "templates" / "planning-repo" / "lanes" / "LANE-BRIEF-TEMPLATE.md")
                         if p.exists()), None)
        if template is None:
            self.skipTest("no lane brief template beside the tests")
        text = template.read_text()
        for key, value in {"TIME DATE": "11:30 2026-12-28", "SLICE_ID": "KIT-X", "PATHS": "tools/x.py"}.items():
            text = text.replace(key, value)
        text = re.sub(r"\bLANE\b(?!-)", "e", text)
        code, out = run(text, "--slice", "KIT-X")
        self.assertEqual(code, 0, out)
        self.assertNotIn("FAIL", out)


if __name__ == "__main__":
    unittest.main()
