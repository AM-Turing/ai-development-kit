#!/usr/bin/env python3
"""Tests for scripts/run_modules.sh. Standard library only.

Run:  python3 -m unittest tests/test_run_modules.py -v
Why: lanes wrote their own test runners about 1,000 times in one release (one.sh, run.sh, t.sh ...), each
rebuilding the same memory caps, and some still got them wrong (a module run under the address cap that
needs the memory-scope cap). One script owns the caps; these tests pin which wrapper each module gets, the
closing line check_close.sh reads, and that machine settings come from a file.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


def find(name: str) -> Path:
    for folder in (HERE, HERE.parent / "scripts", HERE.parent / "tools"):
        if (folder / name).exists():
            return folder / name
    raise FileNotFoundError(name)


RUN = find("run_modules.sh")
CLOSE = find("check_close.sh")
GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}

STUB_PRLIMIT = '#!/bin/bash\necho "prlimit $*" >> "$CALLS"\nshift\nexec "$@"\n'
STUB_TIMEOUT = '#!/bin/bash\necho "timeout $*" >> "$CALLS"\nshift\nexec "$@"\n'
STUB_SYSTEMD = ('#!/bin/bash\necho "systemd-run $*" >> "$CALLS"\n'
                'while [ "$1" != "--" ]; do shift; done\nshift\nexec "$@"\n')
MODULES = {
    "test_ok": "import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(True)\n",
    "test_bad": "import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(False)\n",
    "test_skip": "import unittest\nclass T(unittest.TestCase):\n    @unittest.skip('why')\n    def test_a(self):\n        pass\n",
    "test_page_browser": "import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        pass\n",
    "test_chromium_marker": "import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.flag = 'CHROMIUM'\n",
    "test_real_marker": "import unittest\nclass T(unittest.TestCase):\n    def test_real_browser_page(self):\n        pass\n",
    "test_dash_marker": "import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.name = 'x_browser'\n",
    "test_heavy": "import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        pass\n",
    "test_appears": ("import os, time, unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n"
                     "        os.mkdir(os.environ['STRAY']); time.sleep(2.5); os.rmdir(os.environ['STRAY'])\n"),
    "test_guard": ("import os, unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n"
                   "        want = open('expected_path.txt').read().strip()\n"
                   "        self.assertEqual(os.environ['PYTHONPATH'], want)\n"),
}


class RunModules(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        # A fake temp folder with a fake .git above it; the real /tmp and $HOME are never touched.
        self.fake_tmp = self.root / "x" / "tmp"
        self.fake_tmp.mkdir(parents=True)
        self.stray = self.root / "x" / ".git"
        self.wt = self.root / "wt"
        (self.wt / "tests").mkdir(parents=True)
        (self.wt / "src").mkdir()
        (self.wt / "tests" / "__init__.py").write_text("")
        for name, body in MODULES.items():
            (self.wt / "tests" / f"{name}.py").write_text(body)
        self.stubs = self.root / "stubs"
        self.stubs.mkdir()
        for name, body in (("prlimit", STUB_PRLIMIT), ("timeout", STUB_TIMEOUT), ("systemd-run", STUB_SYSTEMD)):
            (self.stubs / name).write_text(body)
            (self.stubs / name).chmod(0o755)
        self.calls = self.root / "calls.log"
        self.log = self.root / "run.log"
        self.guard = self.root / "guard"
        self.guard.mkdir()
        self.memfile = self.root / "memory.txt"
        self.memfile.write_text("# modules that need the memory-scope cap\ntests.test_heavy\n")
        self.conf = self.root / "run_modules.conf"
        self.conf.write_text(f"TEST_GUARD={self.guard}\nMEMORY_SCOPE_FILE={self.memfile}\n")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def names(self, *mods: str) -> Path:
        path = self.root / "names.txt"
        path.write_text("# a comment\n" + "\n".join(mods) + "\n")
        return path

    def env(self, **extra: str) -> dict:
        # An outer run_modules.sh exports its own temp-folder settings; the inner run must not see them,
        # or it makes its own TMPDIR and never meets the fake stray .git these tests build.
        gone = ("TEST_GUARD", "MEMORY_SCOPE_FILE", "RUN_MODULES_CONF", "RUN_MODULES_NO_SETTINGS", "XDG_CONFIG_HOME",
                "TEST_TMP_ROOT", "FC_TEST_TMP_RUN", "SRC_DIR")
        base = {k: v for k, v in os.environ.items() if k not in gone}
        base.update(PATH=f"{self.stubs}:{os.environ['PATH']}", CALLS=str(self.calls),
                    RUN_MODULES_CONF=str(self.conf), XDG_CONFIG_HOME=str(self.root / "xdg-empty"),
                    TMPDIR=str(self.fake_tmp), TMPGIT_WAIT="0", STRAY=str(self.stray))
        base.update(extra)
        return base

    def run_script(self, *args: str, **extra: str) -> subprocess.CompletedProcess:
        return subprocess.run([str(RUN), *args], capture_output=True, text=True, env=self.env(**extra), timeout=300)

    def calls_for(self, mod: str) -> list[str]:
        if not self.calls.exists():
            return []
        return [ln for ln in self.calls.read_text().splitlines() if f"tests.{mod}" in ln]

    def test_closing_line_counts_and_exit(self) -> None:
        (self.wt / "expected_path.txt").write_text(f"{self.guard}:src")
        names = self.names("test_ok", "tests.test_bad", "test_skip", "test_guard")
        done = self.run_script(str(self.wt), str(names), str(self.log), "2")
        text = self.log.read_text()
        last = text.strip().splitlines()[-1]
        self.assertEqual(last, "4 modules, 3 passed, 1 failed, 1 skipped exit=1", text)
        self.assertEqual(done.returncode, 1)
        lines = text.splitlines()
        self.assertRegex(lines[0], r"^tests\.test_ok exit=0 \d+s ")
        self.assertRegex(lines[1], r"^tests\.test_bad exit=1 \d+s FAILED")
        self.assertIn("OK (skipped=1)", lines[2])
        self.assertTrue((Path(str(self.log) + ".out") / "tests.test_bad.txt").exists())

    def test_all_pass_exits_zero(self) -> None:
        done = self.run_script(str(self.wt), str(self.names("test_ok")), str(self.log))
        self.assertEqual(self.log.read_text().strip().splitlines()[-1], "1 modules, 1 passed, 0 failed, 0 skipped exit=0")
        self.assertEqual(done.returncode, 0)

    def test_output_names_the_reason_for_each_skip(self) -> None:
        self.run_script(str(self.wt), str(self.names("test_skip")), str(self.log))
        out = (Path(str(self.log) + ".out") / "tests.test_skip.txt").read_text()
        self.assertIn("skipped 'why'", out)
        self.assertIn("OK (skipped=1)", self.log.read_text())

    def test_each_module_gets_its_wrapper(self) -> None:
        names = self.names("test_ok", "test_page_browser", "test_heavy")
        self.run_script(str(self.wt), str(names), str(self.log))
        for mod in ("test_ok",):
            calls = self.calls_for(mod)
            self.assertTrue(any(c.startswith("prlimit --as=4294967296 ") for c in calls), calls)
            self.assertTrue(any(c.startswith("timeout 1800 ") for c in calls), calls)
        for mod in ("test_page_browser", "test_heavy"):
            calls = self.calls_for(mod)
            self.assertTrue(any(c.startswith("systemd-run --user --scope -p MemoryMax=4G") for c in calls), calls)
            self.assertFalse(any(c.startswith("prlimit") for c in calls), calls)
            self.assertTrue(any(c.startswith("timeout 1800 ") for c in calls), calls)

    def test_a_marker_in_the_file_puts_the_module_in_the_memory_scope(self) -> None:
        mods = ("test_chromium_marker", "test_real_marker", "test_dash_marker", "test_ok")
        self.run_script(str(self.wt), str(self.names(*mods)), str(self.log))
        for mod in mods[:3]:
            calls = self.calls_for(mod)
            self.assertTrue(any(c.startswith("systemd-run --user --scope -p MemoryMax=4G") for c in calls), (mod, calls))
            self.assertFalse(any(c.startswith("prlimit") for c in calls), (mod, calls))
        self.assertTrue(any(c.startswith("prlimit") for c in self.calls_for("test_ok")))
        # --alone applies the same rule.
        self.calls.unlink()
        self.run_script("--alone", str(self.wt), "test_chromium_marker", str(self.log), "1")
        self.assertTrue(self.calls_for("test_chromium_marker")[0].startswith("systemd-run"))

    def test_help_says_the_scope_rule_in_one_line(self) -> None:
        out = self.run_script("--help").stdout
        self.assertTrue(any("CHROMIUM" in ln and "real_browser" in ln and "_browser" in ln for ln in out.splitlines()), out)

    def test_settings_come_from_the_file(self) -> None:
        (self.wt / "expected_path.txt").write_text(f"{self.guard}:src")
        self.run_script(str(self.wt), str(self.names("test_guard", "test_heavy")), str(self.log))
        self.assertIn("tests.test_guard exit=0", self.log.read_text())
        self.assertTrue(self.calls_for("test_heavy")[0].startswith("systemd-run"))
        # No settings: no guard on the path, and test_heavy gets the address cap.
        self.conf.write_text("")
        self.calls.unlink()
        (self.wt / "expected_path.txt").write_text("src")
        self.run_script(str(self.wt), str(self.names("test_guard", "test_heavy")), str(self.log))
        self.assertIn("tests.test_guard exit=0", self.log.read_text())
        self.assertTrue(self.calls_for("test_heavy")[0].startswith("prlimit"))

    def test_environment_beats_the_file(self) -> None:
        other = self.root / "other"
        other.mkdir()
        (self.wt / "expected_path.txt").write_text(f"{other}:src")
        self.run_script(str(self.wt), str(self.names("test_guard")), str(self.log), TEST_GUARD=str(other))
        self.assertIn("tests.test_guard exit=0", self.log.read_text())

    def bare_env(self) -> dict:
        """No RUN_MODULES_CONF; the script is copied so no conf sits beside it."""
        env = self.env()
        del env["RUN_MODULES_CONF"]
        return env

    def bare_script(self) -> Path:
        copy = self.root / "bin"
        copy.mkdir(exist_ok=True)
        (copy / "run_modules.sh").write_text(RUN.read_text())
        (copy / "run_modules.sh").chmod(0o755)
        return copy / "run_modules.sh"

    def run_bare(self, env: dict, *mods: str) -> subprocess.CompletedProcess:
        return subprocess.run([str(self.bare_script()), str(self.wt), str(self.names(*mods)), str(self.log)],
                              capture_output=True, text=True, env=env, timeout=300)

    def test_refuses_without_settings(self) -> None:
        done = self.run_bare(self.bare_env(), "test_ok")
        self.assertEqual(done.returncode, 2, done.stderr)
        for word in ("RUN_MODULES_CONF", "run_modules.conf", "ai-development-kit", "RUN_MODULES_NO_SETTINGS", "cp "):
            self.assertIn(word, done.stderr)
        self.assertIn("edit the copied file", done.stderr)
        self.assertIn("address cap", done.stderr)
        self.assertNotIn("memory cap", done.stderr)
        self.assertFalse(self.calls.exists(), "a module ran")
        self.assertFalse((self.root / "run.log.out").exists())

    def test_per_user_file_is_found(self) -> None:
        xdg = self.root / "xdg"
        (xdg / "ai-development-kit").mkdir(parents=True)
        (xdg / "ai-development-kit" / "run_modules.conf").write_text(f"TEST_GUARD={self.guard}\n")
        (self.wt / "expected_path.txt").write_text(f"{self.guard}:src")
        env = self.bare_env()
        env["XDG_CONFIG_HOME"] = str(xdg)
        done = self.run_bare(env, "test_guard")
        self.assertEqual(done.returncode, 0, done.stderr + self.log.read_text())

    def test_symlinked_file_reads_list_beside_its_target(self) -> None:
        target = self.root / "planning"
        target.mkdir()
        (target / "mem.txt").write_text("tests.test_heavy\n")
        (target / "run_modules.conf").write_text("MEMORY_SCOPE_FILE=mem.txt\n")
        link = self.root / "elsewhere"
        link.mkdir()
        (link / "run_modules.conf").symlink_to(target / "run_modules.conf")
        env = self.bare_env()
        env["RUN_MODULES_CONF"] = str(link / "run_modules.conf")
        self.run_bare(env, "test_heavy")
        self.assertTrue(self.calls_for("test_heavy")[0].startswith("systemd-run"), self.calls_for("test_heavy"))

    def test_no_settings_override_runs(self) -> None:
        env = self.bare_env()
        env["RUN_MODULES_NO_SETTINGS"] = "1"
        done = self.run_bare(env, "test_ok")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("1 modules, 1 passed", self.log.read_text())

    def test_alone_mode_counts_passes(self) -> None:
        done = self.run_script("--alone", str(self.wt), "test_ok", str(self.log), "3")
        self.assertEqual(self.log.read_text().strip().splitlines()[-1], "tests.test_ok alone: 3 of 3 passed")
        self.assertEqual(done.returncode, 0)
        done = self.run_script("--alone", str(self.wt), "tests.test_bad", str(self.log))
        self.assertEqual(self.log.read_text().strip().splitlines()[-1], "tests.test_bad alone: 0 of 3 passed")
        self.assertEqual(done.returncode, 1)

    def test_help_names_the_settings(self) -> None:
        done = self.run_script("--help")
        for word in ("TEST_GUARD", "MEMORY_SCOPE_FILE", "RUN_MODULES_CONF"):
            self.assertIn(word, done.stdout)
        self.assertEqual(done.returncode, 0)

    def test_bad_arguments_exit_two(self) -> None:
        self.assertEqual(self.run_script(str(self.wt)).returncode, 2)
        empty = self.root / "empty.txt"
        empty.write_text("# nothing\n")
        self.assertEqual(self.run_script(str(self.wt), str(empty), str(self.log)).returncode, 2)

    def test_waits_for_a_stray_git_and_marks_nothing_when_it_goes(self) -> None:
        self.stray.mkdir()
        threading.Timer(3.0, self.stray.rmdir).start()
        start = time.time()
        done = self.run_script(str(self.wt), str(self.names("test_ok")), str(self.log), TMPGIT_WAIT="30")
        self.assertGreaterEqual(time.time() - start, 2.0, done.stderr)
        self.assertEqual(done.stderr.count("another program"), 1, done.stderr)
        self.assertIn(str(self.stray), done.stderr)
        self.assertNotIn("tmpgit", self.log.read_text())
        self.assertEqual(done.returncode, 0)

    def test_starts_anyway_after_the_wait_and_marks_the_module(self) -> None:
        self.stray.mkdir()
        done = self.run_script(str(self.wt), str(self.names("test_ok", "test_bad")), str(self.log), TMPGIT_WAIT="2")
        lines = self.log.read_text().splitlines()
        self.assertRegex(lines[0], r"^tests\.test_ok exit=0 \d+s .* tmpgit$")
        self.assertRegex(lines[1], r"^tests\.test_bad exit=1 \d+s .* tmpgit$")
        self.assertEqual(lines[-1], "2 modules, 1 passed, 1 failed, 0 skipped exit=1")
        self.assertEqual(done.returncode, 1)

    def test_marks_a_module_during_whose_run_a_stray_git_appeared(self) -> None:
        done = self.run_script(str(self.wt), str(self.names("test_appears", "test_ok")), str(self.log), "1")
        lines = self.log.read_text().splitlines()
        self.assertRegex(lines[0], r"^tests\.test_appears exit=0 \d+s .* tmpgit$", self.log.read_text())
        self.assertNotIn("tmpgit", lines[1])
        self.assertEqual(done.returncode, 0)

    def test_no_stray_git_means_no_wait_line_and_no_mark(self) -> None:
        done = self.run_script(str(self.wt), str(self.names("test_ok")), str(self.log), TMPGIT_WAIT="30")
        self.assertNotIn("another program", done.stderr)
        self.assertNotIn("tmpgit", self.log.read_text())

    def test_a_git_folder_with_a_file_in_it_is_not_stray(self) -> None:
        self.stray.mkdir()
        (self.stray / "HEAD").write_text("ref: refs/heads/main\n")
        start = time.time()
        done = self.run_script(str(self.wt), str(self.names("test_ok")), str(self.log), TMPGIT_WAIT="30")
        self.assertLess(time.time() - start, 10, done.stderr)
        self.assertNotIn("another program", done.stderr)
        self.assertNotIn("tmpgit", self.log.read_text())

    def test_a_git_file_is_not_stray(self) -> None:
        self.stray.write_text("gitdir: elsewhere\n")
        done = self.run_script(str(self.wt), str(self.names("test_ok")), str(self.log), TMPGIT_WAIT="30")
        self.assertNotIn("another program", done.stderr)
        self.assertNotIn("tmpgit", self.log.read_text())

    def test_only_the_first_module_waits_when_the_wait_times_out(self) -> None:
        self.stray.mkdir()
        start = time.time()
        done = self.run_script(str(self.wt), str(self.names("test_ok", "test_skip")), str(self.log), "1", TMPGIT_WAIT="2")
        took = time.time() - start
        self.assertGreaterEqual(took, 2.0, done.stderr)
        self.assertLess(took, 3.9, f"the second module waited too: {took:.1f}s")
        self.assertEqual(len([ln for ln in self.log.read_text().splitlines() if ln.endswith("tmpgit")]), 2)

    def test_alone_mode_waits_and_marks_too(self) -> None:
        self.stray.mkdir()
        done = self.run_script("--alone", str(self.wt), "test_ok", str(self.log), "2", TMPGIT_WAIT="2")
        self.assertEqual(done.stderr.count("another program"), 1, done.stderr)
        self.assertEqual(len([ln for ln in self.log.read_text().splitlines() if ln.endswith("tmpgit")]), 2)
        self.assertEqual(done.returncode, 0)

    def close(self) -> subprocess.CompletedProcess:
        repo = self.root / "repo"
        env = {**os.environ, **GIT_ENV}
        if not repo.exists():
            repo.mkdir()
            for args in (("init", "-q", "-b", "main"), ("config", "commit.gpgsign", "false")):
                subprocess.run(["git", "-C", str(repo), *args], check=True, env=env)
            (repo / "f").write_text("1")
            subprocess.run(["git", "-C", str(repo), "add", "."], check=True, env=env)
            subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "first"], check=True, env=env)
        return subprocess.run([str(CLOSE), str(repo), "main", "HEAD", str(self.log)],
                              capture_output=True, text=True, env=env)

    def test_check_close_reads_the_log(self) -> None:
        self.run_script(str(self.wt), str(self.names("test_ok", "test_page_browser")), str(self.log))
        done = self.close()
        self.assertEqual(done.returncode, 0, done.stdout)
        self.run_script(str(self.wt), str(self.names("test_ok", "test_bad")), str(self.log))
        done = self.close()
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertIn("FAIL log reports failures", done.stdout)
        self.run_script(str(self.wt), str(self.names("test_ok", "test_skip")), str(self.log))
        done = self.close()
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertIn("WARN skipped", done.stdout)


if __name__ == "__main__":
    unittest.main()
