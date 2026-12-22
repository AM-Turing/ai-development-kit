"""Checks that template tests run under both unittest and pytest, the way installed projects run them."""
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

KIT = pathlib.Path(__file__).resolve().parents[1]


class NeutralityTemplate(unittest.TestCase):
    def setUp(self):
        self.repo = pathlib.Path(tempfile.mkdtemp())
        for d in ("src", "docs", "tests", "tools"):
            (self.repo / d).mkdir()
        shutil.copy(KIT / "templates/product-repo/tests/test_neutrality.py", self.repo / "tests")
        shutil.copy(KIT / "scripts/neutrality_scan.py", self.repo / "tools")
        (self.repo / "README.md").write_text("A product.\n")
        (self.repo / "tests/neutral_name_digests.json").write_text("[]\n")

    def unittest_run(self):
        return subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
                              cwd=self.repo, capture_output=True, text=True)

    def test_unittest_discovers_it_and_skips_with_a_reason_when_empty(self):
        r = self.unittest_run()
        self.assertIn("Ran 1 test", r.stderr)
        self.assertIn("no names stored", r.stderr)

    def test_unittest_passes_clean_and_fails_on_a_stored_name(self):
        subprocess.run([sys.executable, "tools/neutrality_scan.py", "--digests", "tests/neutral_name_digests.json",
                        "add", "devbox01"], cwd=self.repo, check=True, capture_output=True)
        self.assertEqual(self.unittest_run().returncode, 0)
        (self.repo / "docs/setup.md").write_text("ssh devbox01\n")
        r = self.unittest_run()
        self.assertEqual(r.returncode, 1)
        self.assertIn("docs/setup.md:1", r.stderr)
        self.assertNotIn("devbox01", json.dumps(r.stderr))

    @unittest.skipUnless(subprocess.run([sys.executable, "-c", "import pytest"], capture_output=True, check=False).returncode == 0, "pytest not installed")
    def test_pytest_also_runs_it(self):
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests"], cwd=self.repo, capture_output=True, text=True)
        self.assertIn("1 skipped", r.stdout)


if __name__ == "__main__":
    unittest.main()
