#!/usr/bin/env python3
"""Tests for scripts/judge_failures.sh. Standard library only.

Run:  python3 -m unittest tests/test_judge_failures.py -v
Why: lanes wrote their own judging scripts and notes about 480 times in one release, each redoing the same
three questions by hand: does it pass alone, does it also fail at the base, what did the skip say. One script
answers them. These tests pin each verdict, the skip lines, the exit codes, and that the worktree is left alone.
"""
from __future__ import annotations

import os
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


JUDGE = find("judge_failures.sh")
RUN = find("run_modules.sh")
GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}

STUB_PRLIMIT = '#!/bin/bash\nshift\nexec "$@"\n'
STUB_TIMEOUT = '#!/bin/bash\nshift\nexec "$@"\n'
STUB_SYSTEMD = '#!/bin/bash\nwhile [ "$1" != "--" ]; do shift; done\nshift\nexec "$@"\n'

GREEN = "import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(True)\n"
RED = "import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(False)\n"
# Fails on its first run and passes after, counted in a file outside the worktree.
FLAKY = ("import os, unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n"
         "        path = os.environ['JUDGE_COUNTER']\n"
         "        n = int(open(path).read() or 0) if os.path.exists(path) else 0\n"
         "        open(path, 'w').write(str(n + 1))\n"
         "        self.assertGreater(n, 0)\n")
SKIPS = ("import unittest\nclass T(unittest.TestCase):\n"
         "    @unittest.skip('needs a browser')\n    def test_a(self):\n        pass\n"
         "    @unittest.skip('needs a browser')\n    def test_b(self):\n        pass\n"
         "    @unittest.skip('no network')\n    def test_c(self):\n        pass\n"
         "    def test_d(self):\n        self.assertTrue(True)\n")
# Fails while the program `judge-fake-tool` is on PATH (the run), skips itself when it is not (every rerun).
NEEDS_TOOL = ("import shutil, unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n"
              "        if not shutil.which('judge-fake-tool'):\n            self.skipTest('judge-fake-tool is not on PATH')\n"
              "        self.fail('tool present and the test fails')\n")
# Fails in the run, and is not defined at all when the program is missing.
VANISHES = ("import shutil, unittest\nclass T(unittest.TestCase):\n    pass\n"
            "if shutil.which('judge-fake-tool'):\n    def test_a(self):\n        self.fail('tool present and the test fails')\n"
            "    T.test_a = test_a\n")
# One test skipped in the run already, one that fails then passes: the skipped test changes nothing.
SKIP_PLUS_FLAKY = ("import os, unittest\nclass T(unittest.TestCase):\n"
                   "    @unittest.skip('needs a browser')\n    def test_s(self):\n        pass\n"
                   "    def test_a(self):\n        path = os.environ['JUDGE_COUNTER']\n"
                   "        n = int(open(path).read() or 0) if os.path.exists(path) else 0\n"
                   "        open(path, 'w').write(str(n + 1))\n        self.assertGreater(n, 0)\n")
IMPORT_ERROR = "import no_such_module_for_judge_tests\n"


class JudgeFailures(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.wt = self.root / "wt"
        (self.wt / "tests").mkdir(parents=True)
        (self.wt / "src").mkdir()
        (self.wt / "tests" / "__init__.py").write_text("")
        for name, body in (("test_inherited", RED), ("test_new", GREEN), ("test_noise", FLAKY),
                           ("test_skips", SKIPS), ("test_ok", GREEN)):
            (self.wt / "tests" / f"{name}.py").write_text(body)
        self.git("init", "-q", "-b", "main")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "base")
        self.base = self.git("rev-parse", "HEAD").stdout.strip()
        (self.wt / "tests" / "test_new.py").write_text(RED)
        (self.wt / "tests" / "test_added.py").write_text(RED)
        self.git("add", ".")
        self.git("commit", "-q", "-m", "head")
        self.stubs = self.root / "stubs"
        self.stubs.mkdir()
        for name, body in (("prlimit", STUB_PRLIMIT), ("timeout", STUB_TIMEOUT), ("systemd-run", STUB_SYSTEMD)):
            (self.stubs / name).write_text(body)
            (self.stubs / name).chmod(0o755)
        guard = self.root / "guard"
        guard.mkdir()
        self.conf = self.root / "run_modules.conf"
        self.conf.write_text(f"TEST_GUARD={guard}\nMEMORY_SCOPE_FILE=\n")
        self.counter = self.root / "counter.txt"
        self.out = self.root / "report" / "judge.md"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def git(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(self.wt), *args], capture_output=True, text=True,
                              env={**os.environ, **GIT_ENV}, check=True)

    def env(self) -> dict:
        gone = ("TEST_GUARD", "MEMORY_SCOPE_FILE", "RUN_MODULES_CONF", "RUN_MODULES_NO_SETTINGS", "XDG_CONFIG_HOME")
        base = {k: v for k, v in os.environ.items() if k not in gone}
        base.update(PATH=f"{self.stubs}:{os.environ['PATH']}", RUN_MODULES_CONF=str(self.conf),
                    XDG_CONFIG_HOME=str(self.root / "xdg-empty"), JUDGE_COUNTER=str(self.counter),
                    PYTHONDONTWRITEBYTECODE="1")
        return base

    def make_log(self, *mods: str) -> Path:
        names = self.root / "names.txt"
        names.write_text("\n".join(mods) + "\n")
        log = self.root / "run.log"
        subprocess.run([str(RUN), str(self.wt), str(names), str(log), "1"], capture_output=True, text=True,
                       env=self.env(), timeout=300)
        return log

    def judge(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([str(JUDGE), *args], capture_output=True, text=True, env=self.env(), timeout=600)

    def verdicts(self) -> dict:
        found = {}
        for line in self.out.read_text().splitlines():
            for word in ("NOISE", "INHERITED", "NEW"):
                if line.startswith(f"- {word} "):
                    found[line.split()[2]] = line
        return found

    def test_each_verdict_and_exit_one_when_new(self) -> None:
        log = self.make_log("test_inherited", "test_new", "test_noise", "test_added", "test_ok")
        done = self.judge(str(self.wt), self.base, str(log), str(self.out))
        report = self.out.read_text()
        found = self.verdicts()
        self.assertEqual(set(found), {"tests.test_inherited", "tests.test_new", "tests.test_noise", "tests.test_added"}, report)
        self.assertIn("- NOISE tests.test_noise alone 3 of 3", found["tests.test_noise"])
        self.assertIn("- INHERITED tests.test_inherited alone 0 of 3 base exit=1", found["tests.test_inherited"])
        self.assertIn("- NEW tests.test_new alone 0 of 3 base exit=0", found["tests.test_new"])
        # A module that does not exist at the base cannot have failed there: it is new.
        self.assertIn("- NEW tests.test_added alone 0 of 3 base exit=absent", found["tests.test_added"])
        for line in found.values():
            self.assertRegex(line, r"output (/\S+\.txt)$")
            self.assertTrue(Path(line.rsplit(" ", 1)[1]).exists(), line)
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)

    def test_exit_zero_when_nothing_is_new(self) -> None:
        log = self.make_log("test_inherited", "test_noise", "test_ok")
        done = self.judge(str(self.wt), self.base, str(log), str(self.out))
        self.assertEqual(set(self.verdicts()), {"tests.test_inherited", "tests.test_noise"}, self.out.read_text())
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_skips_grouped_by_module_and_reason(self) -> None:
        log = self.make_log("test_skips", "test_ok")
        done = self.judge(str(self.wt), self.base, str(log), str(self.out))
        report = self.out.read_text()
        self.assertIn("- tests.test_skips: 2 skipped, needs a browser", report)
        self.assertIn("- tests.test_skips: 1 skipped, no network", report)
        self.assertNotIn("tests.test_ok:", report)
        self.assertEqual(done.returncode, 0)

    def test_nothing_failed_nothing_skipped(self) -> None:
        log = self.make_log("test_ok")
        done = self.judge(str(self.wt), self.base, str(log), str(self.out))
        report = self.out.read_text()
        self.assertIn("No failed modules.", report)
        self.assertIn("No skipped tests.", report)
        self.assertEqual(done.returncode, 0)

    def test_worktree_is_left_as_it_was(self) -> None:
        log = self.make_log("test_inherited", "test_new", "test_skips")
        before = (self.git("status", "--porcelain", "--ignored").stdout, self.git("rev-parse", "HEAD").stdout,
                  self.git("worktree", "list").stdout, self.git("stash", "list").stdout,
                  self.git("branch", "--list").stdout)
        self.judge(str(self.wt), self.base, str(log), str(self.out))
        after = (self.git("status", "--porcelain", "--ignored").stdout, self.git("rev-parse", "HEAD").stdout,
                 self.git("worktree", "list").stdout, self.git("stash", "list").stdout,
                 self.git("branch", "--list").stdout)
        self.assertEqual(before, after)
        self.assertEqual(before[0], "")

    def run_with_tool(self, *mods: str) -> Path:
        """Make the run log with judge-fake-tool on PATH; the judge then runs without it."""
        tool = self.stubs / "judge-fake-tool"
        tool.write_text("#!/bin/bash\nexit 0\n")
        tool.chmod(0o755)
        log = self.make_log(*mods)
        tool.unlink()
        return log

    def put(self, name: str, body: str) -> None:
        (self.wt / "tests" / f"{name}.py").write_text(body)
        self.git("add", ".")
        self.git("commit", "-q", "-m", f"add {name}")
        self.base = self.git("rev-parse", "HEAD").stdout.strip()

    def test_failed_test_that_skips_in_the_rerun_is_unproven(self) -> None:
        self.put("test_needs", NEEDS_TOOL)
        log = self.run_with_tool("test_needs")
        done = self.judge(str(self.wt), self.base, str(log), str(self.out))
        self.assertEqual(set(self.verdicts()), set(), self.out.read_text())  # no NOISE, INHERITED or NEW line
        line = [x for x in self.out.read_text().splitlines() if x.startswith("- UNPROVEN tests.test_needs ")]
        self.assertEqual(len(line), 1, self.out.read_text())
        self.assertIn("test_a", line[0])
        self.assertIn("judge-fake-tool is not on PATH", line[0])
        self.assertIn("Fix:", line[0])
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)

    def test_failed_test_missing_in_the_rerun_is_unproven(self) -> None:
        self.put("test_vanish", VANISHES)
        log = self.run_with_tool("test_vanish")
        done = self.judge(str(self.wt), self.base, str(log), str(self.out))
        self.assertIn("- UNPROVEN tests.test_vanish ", self.out.read_text())
        self.assertIn("did not run", self.out.read_text())
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)

    def test_test_already_skipped_in_the_run_changes_nothing(self) -> None:
        self.put("test_skipflaky", SKIP_PLUS_FLAKY)
        log = self.make_log("test_skipflaky")
        done = self.judge(str(self.wt), self.base, str(log), str(self.out))
        self.assertIn("- NOISE tests.test_skipflaky alone 3 of 3", self.out.read_text())
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_module_that_fails_without_a_test_name_keeps_the_old_rule(self) -> None:
        self.put("test_broken_import", IMPORT_ERROR)
        log = self.make_log("test_broken_import")
        done = self.judge(str(self.wt), self.base, str(log), str(self.out))
        self.assertIn("- INHERITED tests.test_broken_import ", self.out.read_text())
        self.assertNotIn("UNPROVEN", self.out.read_text())
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_bad_arguments_exit_two(self) -> None:
        log = self.make_log("test_ok")
        for args in ([], [str(self.wt), self.base, str(log)],
                     [str(self.root / "nope"), self.base, str(log), str(self.out)],
                     [str(self.wt), "no-such-commit", str(log), str(self.out)],
                     [str(self.wt), self.base, str(self.root / "no.log"), str(self.out)]):
            done = self.judge(*args)
            self.assertEqual(done.returncode, 2, f"{args}: {done.stdout}{done.stderr}")
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
