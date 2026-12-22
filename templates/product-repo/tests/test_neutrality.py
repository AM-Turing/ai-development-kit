"""Fails when a stored machine, account or customer name appears in the repository.

Add names with: python3 tools/neutrality_scan.py add NAME...   (stored only as hashes)
"""
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
DIGESTS = ROOT / "tests" / "neutral_name_digests.json"
SCANNED = ("src", "docs", "tests", "README.md")


class NeutralityTest(unittest.TestCase):
    def test_no_stored_names_in_repository(self):
        if DIGESTS.read_text().strip() in ("", "[]"):
            self.skipTest("no names stored: python3 tools/neutrality_scan.py add NAME")
        command = [sys.executable, str(ROOT / "tools" / "neutrality_scan.py"),
                   "--digests", str(DIGESTS), "scan", *(str(ROOT / p) for p in SCANNED)]
        r = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 0, r.stdout)


if __name__ == "__main__":
    unittest.main()
