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
        (self.repo / "tests/kit_neutral_names.json").write_text("[]\n")

    def unittest_run(self):
        return subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
                              cwd=self.repo, capture_output=True, text=True)

    def test_unittest_discovers_it_and_skips_with_a_reason_when_empty(self):
        r = self.unittest_run()
        self.assertIn("Ran 1 test", r.stderr)
        self.assertIn("no names stored", r.stderr)

    def test_unittest_passes_clean_and_fails_on_a_stored_name(self):
        subprocess.run([sys.executable, "tools/neutrality_scan.py", "--digests", "tests/kit_neutral_names.json",
                        "add", "devbox01"], cwd=self.repo, check=True, capture_output=True)
        self.assertEqual(self.unittest_run().returncode, 0)
        (self.repo / "docs/setup.md").write_text("ssh devbox01\n")
        r = self.unittest_run()
        self.assertEqual(r.returncode, 1)
        self.assertIn("docs/setup.md:1", r.stderr)
        self.assertNotIn("devbox01", json.dumps(r.stderr))

    def test_scan_ignores_the_folder_it_lives_in_and_refuses_a_foreign_file(self):
        home = pathlib.Path(tempfile.mkdtemp()) / "devbox01" / "product"
        shutil.copytree(self.repo, home)
        scan = [sys.executable, "tools/neutrality_scan.py", "--digests", "tests/kit_neutral_names.json"]
        subprocess.run(scan + ["add", "devbox01", "acme"], cwd=home, check=True, capture_output=True)
        r = subprocess.run(scan + ["scan", str(home / "src"), str(home / "docs")], cwd=home,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)
        (home / "src" / "acme_client.py").write_text("x = 1\n")
        r = subprocess.run(scan + ["scan", str(home / "src")], cwd=home, capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("src/acme_client.py (path)", r.stdout)
        self.assertNotIn(str(home), r.stdout)
        own = home / "tests" / "project_names.json"
        original = '{"schema_version": 1, "digests": ["x"], "banned_runs": []}\n'
        own.write_text(original)
        for args in (["add", "secret"], ["scan", "src"]):
            r = subprocess.run([sys.executable, "tools/neutrality_scan.py", "--digests", str(own), *args],
                               cwd=home, capture_output=True, text=True)
            self.assertEqual(r.returncode, 2, r.stdout)
            self.assertIn("left untouched", r.stdout.lower())
        self.assertEqual(own.read_text(), original)

    @unittest.skipUnless(subprocess.run([sys.executable, "-c", "import pytest"], capture_output=True, check=False).returncode == 0, "pytest not installed")
    def test_pytest_also_runs_it(self):
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests"], cwd=self.repo, capture_output=True, text=True)
        self.assertIn("1 skipped", r.stdout)


if __name__ == "__main__":
    unittest.main()
