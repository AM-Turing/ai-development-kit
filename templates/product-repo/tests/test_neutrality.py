"""Fails when a stored machine, account or customer name appears in the repository.

Add names with: python3 tools/neutrality_scan.py add NAME...   (stored only as hashes)
"""
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class NeutralityTest(unittest.TestCase):
    def test_no_stored_names_in_repository(self):
        digests = ROOT / "tests" / "neutral_name_digests.json"
        if digests.read_text().strip() in ("", "[]"):
            self.skipTest("no names stored yet: python3 tools/neutrality_scan.py add NAME...")
        r = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "neutrality_scan.py"), "--digests", str(digests),
             "scan", str(ROOT / "src"), str(ROOT / "docs"), str(ROOT / "tests"), str(ROOT / "README.md")],
            capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)


if __name__ == "__main__":
    unittest.main()
