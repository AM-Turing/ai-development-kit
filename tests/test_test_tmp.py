#!/usr/bin/env python3
"""Tests for scripts/test_tmp.sh and how run_modules.sh and gate.sh use it. Standard library only.

Run:  python3 -m unittest tests/test_test_tmp.py -v
Why: test modules left about 53,000 browser folders and 9,000 others in /tmp, and /srv/fc-tmp has no
restart to empty it. Each run makes its own folder under TEST_TMP_ROOT and removes it however it ends.
Every root here is a fake one in a temporary folder; the real /tmp and /srv/fc-tmp are never touched.
"""
from __future__ import annotations

import fcntl
import os
import re
import shutil
import signal
import subprocess
import tempfile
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
GATE = find("gate.sh")
TMP = find("test_tmp.sh")
STUB_PRLIMIT = '#!/bin/bash\nshift\nexec "$@"\n'
STUB_SYSTEMD = '#!/bin/bash\nwhile [ "$1" != "--" ]; do shift; done\nshift\nexec "$@"\n'
HEAD = "import os, time, unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n"
MODULES = {
    "test_ok": HEAD + "        open(os.environ['REPORT'], 'a').write(os.environ['TMPDIR'] + '\\n')\n",
    "test_bad": HEAD + "        open(os.environ['REPORT'], 'a').write(os.environ['TMPDIR'] + '\\n')\n        self.fail('x')\n",
    "test_messy": HEAD + (
        "        t = os.environ['TMPDIR']\n"
        "        open(os.environ['REPORT'], 'a').write(t + '\\n')\n"
        "        os.mkdir(t + '/ro'); open(t + '/ro/f', 'w').write('x'); os.chmod(t + '/ro', 0o500)\n"
        "        os.symlink(os.environ['OUTSIDE'], t + '/out')\n"
        "        self.assertEqual(oct(os.stat(t).st_mode & 0o777), '0o700')\n"),
    "test_sleepy": HEAD + (
        "        open(os.environ['REPORT'], 'a').write(os.environ['TMPDIR'] + '\\n')\n"
        "        open(os.environ['PIDFILE'], 'w').write(str(os.getpid()))\n        time.sleep(60)\n"),
    "test_nested": HEAD + (
        "        import subprocess\n"
        "        r = subprocess.run(['bash', os.environ['RUN'], os.environ['WT'], os.environ['INNER_LIST'], os.environ['INNER_LOG']])\n"
        "        open(os.environ['REPORT'], 'a').write('inner=%d folders=%d\\n' % (r.returncode, len(os.listdir(os.environ['ROOT']))))\n"),
    # what the test itself is given: "default" is Python's own handler, the one that raises KeyboardInterrupt
    "test_signals": HEAD + (
        "        import signal\n"
        "        names = {signal.default_int_handler: 'default', signal.SIG_DFL: 'default', signal.SIG_IGN: 'ignored'}\n"
        "        got = 'int=%s quit=%s' % (names[signal.getsignal(signal.SIGINT)], names[signal.getsignal(signal.SIGQUIT)])\n"
        "        open(os.environ['REPORT'], 'a').write(got + '\\n')\n"),
    # leaves a program behind that keeps every open file it was given, the run's lock included
    "test_leftover": HEAD + (
        "        import subprocess\n"
        "        p = subprocess.Popen(['sleep', '60'], close_fds=False, start_new_session=True,\n"
        "                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
        "        p.returncode = 0\n"
        "        open(os.environ['PIDFILE'], 'w').write(str(p.pid))\n"),
}


def given(*ignored: int):
    """Start a script with INT and QUIT as a terminal gives them, or ignored, whatever this test run was given."""
    def set_signals() -> None:
        for number in (signal.SIGINT, signal.SIGQUIT):
            signal.signal(number, signal.SIG_IGN if number in ignored else signal.SIG_DFL)
    return set_signals


def alive(pid: int) -> bool:
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / "fc-tmp"
        self.root.mkdir(mode=0o700)
        self.outside = self.base / "outside"
        self.outside.mkdir()
        (self.outside / "keep.txt").write_text("keep")
        self.wt = self.base / "wt"
        (self.wt / "tests").mkdir(parents=True)
        (self.wt / "src").mkdir()
        (self.wt / "tests" / "__init__.py").write_text("")
        for name, body in MODULES.items():
            (self.wt / "tests" / f"{name}.py").write_text(body)
        stubs = self.base / "stubs"
        stubs.mkdir()
        for name, body in (("prlimit", STUB_PRLIMIT), ("timeout", STUB_PRLIMIT), ("systemd-run", STUB_SYSTEMD)):
            (stubs / name).write_text(body)
            (stubs / name).chmod(0o755)
        self.stubs = stubs
        self.report = self.base / "report.txt"
        self.pidfile = self.base / "pid.txt"
        self.log = self.base / "run.log"
        self.conf = self.base / "run_modules.conf"
        self.conf.write_text("TEST_GUARD=\nMEMORY_SCOPE_FILE=\n")
        self.fake_tmp = self.base / "plain-tmp"
        self.fake_tmp.mkdir()
        self.procs: list[subprocess.Popen] = []
        self.addCleanup(self.reap)

    def reap(self) -> None:
        for p in self.procs:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass
            for pipe in (p.stdout, p.stderr):
                if pipe:
                    pipe.close()
        if self.pidfile.exists():
            try:
                os.kill(int(self.pidfile.read_text()), signal.SIGKILL)
            except (OSError, ValueError):
                pass
        subprocess.run(["chmod", "-R", "u+rwx", str(self.base)], check=False, capture_output=True)

    def env(self, **extra: str) -> dict:
        gone = ("TEST_GUARD", "MEMORY_SCOPE_FILE", "RUN_MODULES_CONF", "RUN_MODULES_NO_SETTINGS", "XDG_CONFIG_HOME",
                "TEST_TMP_ROOT", "FC_TEST_TMP_RUN", "TMPDIR")
        env = {k: v for k, v in os.environ.items() if k not in gone}
        env.update(PATH=f"{self.stubs}:{os.environ['PATH']}", RUN_MODULES_CONF=str(self.conf),
                   XDG_CONFIG_HOME=str(self.base / "xdg-empty"), TMPDIR=str(self.fake_tmp), TMPGIT_WAIT="0",
                   REPORT=str(self.report), PIDFILE=str(self.pidfile), OUTSIDE=str(self.outside),
                   ROOT=str(self.root), RUN=str(RUN), WT=str(self.wt), TEST_TMP_ROOT=str(self.root))
        env.update(extra)
        return {k: v for k, v in env.items() if v is not None}

    def names(self, *mods: str) -> Path:
        path = self.base / "names.txt"
        path.write_text("\n".join(mods) + "\n")
        return path

    def run_script(self, *mods: str, ignored: tuple = (), **extra: str) -> subprocess.CompletedProcess:
        return subprocess.run([str(RUN), str(self.wt), str(self.names(*mods)), str(self.log)], preexec_fn=given(*ignored),
                              capture_output=True, text=True, env=self.env(**extra), timeout=120)

    def sweep(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([str(TMP), "sweep", *args], capture_output=True, text=True, env=self.env(), timeout=60)

    def until(self, what, seconds: float = 30) -> bool:
        end = time.time() + seconds
        while time.time() < end:
            if what():
                return True
            time.sleep(0.1)
        return bool(what())

    def sleeper(self) -> int:
        self.assertTrue(self.until(lambda: self.pidfile.exists() and self.pidfile.read_text()))
        return int(self.pidfile.read_text())

    def start(self, *mods: str, **extra: str) -> subprocess.Popen:
        p = subprocess.Popen([str(RUN), str(self.wt), str(self.names(*mods)), str(self.log)], env=self.env(**extra),
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True,
                             preexec_fn=given())
        self.procs.append(p)
        self.sleeper()
        return p

    def left(self) -> list[str]:
        return sorted(p.name for p in self.root.iterdir())

    def seen(self) -> list[str]:
        return self.report.read_text().split() if self.report.exists() else []

    def dead_run(self, name: str = "fct-dead01") -> Path:
        d = self.root / name
        d.mkdir(mode=0o700)
        (d / ".fc-test-run").write_text("forgecommand-kit test run folder\n")
        (d / ".lock").write_text("")
        return d


class OneRun(Base):
    def test_a_passing_run_uses_its_own_folder_and_removes_it(self) -> None:
        done = self.run_script("test_ok")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertRegex(self.log.read_text().splitlines()[-1], r"^1 modules, 1 passed, 0 failed, 0 skipped exit=0$")
        (folder,) = self.seen()
        self.assertRegex(folder, rf"^{re.escape(str(self.root))}/fct-[A-Za-z0-9]{{6}}$")
        self.assertEqual(self.left(), [])

    def test_a_failing_run_removes_it_and_keeps_its_exit_code(self) -> None:
        done = self.run_script("test_ok", "test_bad")
        self.assertEqual(done.returncode, 1)
        self.assertIn("2 modules, 1 passed, 1 failed, 0 skipped exit=1", self.log.read_text())
        self.assertEqual(self.left(), [])

    def test_the_path_stays_short_enough_for_a_socket(self) -> None:
        self.run_script("test_ok")
        name = Path(self.seen()[0]).name
        self.assertEqual(len(name) + 1, 11)
        self.assertLessEqual(len("/srv/fc-tmp") + 11, 24)
        self.assertLessEqual(24 + 82, 107)

    def test_a_folder_without_write_permission_and_a_link_inside_are_removed_and_the_target_survives(self) -> None:
        done = self.run_script("test_messy")
        self.assertEqual(done.returncode, 0, done.stderr + (self.report.read_text() if self.report.exists() else ""))
        self.assertEqual(self.left(), [])
        self.assertEqual((self.outside / "keep.txt").read_text(), "keep")
        self.assertEqual(done.stderr.strip(), "")

    def test_alone_mode_cleans_up_too(self) -> None:
        done = subprocess.run([str(RUN), "--alone", str(self.wt), "test_ok", str(self.log), "2"],
                              capture_output=True, text=True, env=self.env(), timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(len(self.seen()), 2)
        self.assertEqual(self.left(), [])

    def test_a_run_inside_a_run_uses_the_outer_folder(self) -> None:
        (self.base / "inner.txt").write_text("test_ok\n")
        done = self.run_script("test_nested", INNER_LIST=str(self.base / "inner.txt"), INNER_LOG=str(self.base / "inner.log"))
        self.assertEqual(done.returncode, 0, done.stderr)
        lines = self.seen()
        self.assertIn("inner=0", lines)
        self.assertIn("folders=1", lines)
        self.assertEqual(len({ln for ln in lines if ln.startswith("/")}), 1)
        self.assertEqual(self.left(), [])


class Setting(Base):
    def test_not_set_changes_nothing(self) -> None:
        done = self.run_script("test_ok", TEST_TMP_ROOT=None)
        self.assertEqual(done.returncode, 0)
        self.assertEqual(self.seen(), [str(self.fake_tmp)])
        self.assertEqual(self.left(), [])
        self.assertEqual(list(self.fake_tmp.iterdir()), [])
        self.assertEqual(done.stderr, "")

    def test_the_settings_file_sets_it(self) -> None:
        self.conf.write_text(f"TEST_GUARD=\nMEMORY_SCOPE_FILE=\nTEST_TMP_ROOT={self.root}\n")
        self.run_script("test_ok", TEST_TMP_ROOT=None)
        self.assertTrue(self.seen()[0].startswith(str(self.root) + "/fct-"))

    def test_the_environment_beats_the_file(self) -> None:
        self.conf.write_text(f"TEST_GUARD=\nMEMORY_SCOPE_FILE=\nTEST_TMP_ROOT={self.base}/nowhere\n")
        done = self.run_script("test_ok")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(self.seen()[0].startswith(str(self.root) + "/fct-"))

    def refused(self, root: str, *words: str) -> None:
        done = self.run_script("test_ok", TEST_TMP_ROOT=root)
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertEqual(self.seen(), [], "no test may run")
        for word in words:
            self.assertIn(word, done.stderr)

    def test_a_missing_root_is_refused_with_the_command(self) -> None:
        self.refused(str(self.base / "absent"), "does not exist", f"mkdir -m 700 {self.base}/absent")

    def test_a_relative_root_is_refused(self) -> None:
        self.refused("fc-tmp", "full path")

    def test_a_link_is_refused_and_names_the_real_folder(self) -> None:
        link = self.base / "link"
        link.symlink_to(self.root)
        self.refused(str(link), "is a link", f"TEST_TMP_ROOT={self.root}")

    def test_a_folder_that_is_not_ours_is_refused(self) -> None:
        self.refused("/usr", "belongs to another user", "chown")

    def test_a_folder_without_write_permission_is_refused(self) -> None:
        self.root.chmod(0o500)
        self.refused(str(self.root), "not writable", f"chmod u+rwx {self.root}")


class Killed(Base):
    def test_int_stops_the_children_and_removes_the_folder(self) -> None:
        p = self.start("test_sleepy")
        self.assertEqual(len(self.left()), 1)
        os.kill(p.pid, signal.SIGINT)
        p.wait(timeout=60)
        self.assertEqual(p.returncode, 130)
        self.assertEqual(self.left(), [])
        time.sleep(0.5)
        with self.assertRaises(OSError):
            os.kill(int(self.pidfile.read_text()), 0)

    def test_term_stops_the_children_and_removes_the_folder(self) -> None:
        p = self.start("test_sleepy")
        os.kill(p.pid, signal.SIGTERM)
        p.wait(timeout=60)
        self.assertEqual(p.returncode, 143)
        self.assertEqual(self.left(), [])

    def test_after_a_kill_the_next_run_sweeps_the_dead_folder(self) -> None:
        p = self.start("test_sleepy")
        (dead,) = self.left()
        os.killpg(p.pid, signal.SIGKILL)  # the whole run, as a power cut would
        p.wait(timeout=60)
        self.assertTrue(self.until(lambda: not alive(self.sleeper())))
        self.assertEqual(self.left(), [dead], "a killed run cannot clean up")
        done = self.run_script("test_ok")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("removed 1 old test folder", done.stderr)
        self.assertEqual(self.left(), [])

    def test_when_only_the_wrapper_is_killed_the_folder_stays_until_the_run_is_gone_too(self) -> None:
        p = self.start("test_sleepy")
        (live,) = self.left()
        (self.root / live / "in-use.txt").write_text("in use")
        os.kill(p.pid, signal.SIGKILL)
        p.wait(timeout=60)
        out = self.sweep()
        self.assertTrue(alive(self.sleeper()), "the tests go on without the wrapper")
        self.assertIn(f"kept: {live}", out.stdout)
        self.assertEqual((self.root / live / "in-use.txt").read_text(), "in use")
        other = self.run_script("test_ok")  # the sweep at the start of another run keeps it too
        self.assertEqual(other.returncode, 0, other.stderr)
        self.assertEqual(self.left(), [live])
        os.kill(self.sleeper(), signal.SIGKILL)  # the test ends, and the run writes its last line and ends
        self.assertTrue(self.until(lambda: self.sweep() and self.left() == [], 15), "the folder of a run that ended stays")

    def test_the_stray_git_poller_of_a_killed_run_does_not_keep_the_folder(self) -> None:
        p = self.start("test_sleepy")
        (child,) = [int(c) for c in subprocess.run(["pgrep", "-P", str(p.pid)], capture_output=True, text=True).stdout.split()]
        for pid in (p.pid, child, self.sleeper()):  # the poller is a child of the run and is not killed with it
            os.kill(pid, signal.SIGKILL)
        p.wait(timeout=60)
        self.assertTrue(self.until(lambda: self.sweep() and self.left() == [], 10), "a poller keeps the folder of a dead run")

    def test_ctrl_c_in_a_terminal_stops_a_test_in_its_own_group_too(self) -> None:
        # A terminal sends INT to the whole group. The real timeout puts each test in a group of its own, so the
        # programs between the wrapper and the test can be gone before the wrapper looks for them.
        real = shutil.which("timeout")
        (self.stubs / "timeout").write_text(f'#!/bin/bash\nexec {real} "$@"\n')
        p = self.start("test_sleepy")
        os.killpg(p.pid, signal.SIGINT)
        p.wait(timeout=60)
        self.assertEqual(p.returncode, 130)
        self.assertFalse(alive(self.sleeper()), "the test goes on after Ctrl-C")
        self.assertEqual(self.left(), [])

    def test_a_program_a_test_left_behind_keeps_the_folder_until_it_ends(self) -> None:
        done = self.run_script("test_leftover")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(alive(self.sleeper()))
        (kept,) = self.left()
        (line,) = done.stderr.splitlines()
        self.assertIn(kept, line)
        self.assertIn(f"test_tmp.sh sweep {self.root}", line)
        self.assertIn(f"kept: {kept}", self.sweep().stdout)
        os.kill(self.sleeper(), signal.SIGKILL)
        self.assertTrue(self.until(lambda: self.sweep() and self.left() == [], 10))

    def test_two_runs_at_once_never_touch_each_other(self) -> None:
        first = self.start("test_sleepy")
        (live,) = self.left()
        done = self.run_script("test_ok")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.left(), [live])
        os.kill(first.pid, signal.SIGTERM)
        first.wait(timeout=60)
        self.assertEqual(self.left(), [])


class Signals(Base):
    """A test sees INT and QUIT as the script was given them, with the setting on or off."""

    def check(self, ignored: tuple, *want: str) -> None:
        for root in (None, str(self.root)):
            with self.subTest(root=root):
                self.report.unlink(missing_ok=True)
                self.assertEqual(self.run_script("test_signals", ignored=ignored, TEST_TMP_ROOT=root).returncode, 0)
                self.assertEqual(self.seen(), list(want))

    def test_a_test_gets_the_default_int_and_quit(self) -> None:
        self.check((), "int=default", "quit=default")

    # KIT-SIGDEFAULT: a start with INT or QUIT ignored (a background start) used to reach the test as ignored.
    # run_modules.sh now starts itself again with the normal ones, so the test gets the same however it began.
    def test_signals_the_script_was_told_to_ignore_reach_the_test_as_default(self) -> None:
        self.check((signal.SIGINT, signal.SIGQUIT), "int=default", "quit=default")

    def test_each_signal_is_reset_on_its_own(self) -> None:
        self.check((signal.SIGINT,), "int=default", "quit=default")
        self.check((signal.SIGQUIT,), "int=default", "quit=default")


class Make(Base):
    def test_a_sweep_between_the_open_and_the_lock_does_not_leave_a_run_without_a_folder(self) -> None:
        script = self.base / "make.sh"
        script.write_text(
            f'. "{TMP}"\n'
            f'flock() {{ if [ "$2" = 9 ] && [ -z "${{once:-}}" ]; then once=1; bash "{TMP}" sweep "{self.root}"; fi; command flock "$@"; }}\n'
            f'tt_make "{self.root}" || exit 1\n'
            f'[ -d "$TT_DIR" ] || exit 3\n'
            f'echo "made $TT_DIR"; bash "{TMP}" sweep "{self.root}"\n')
        done = subprocess.run(["bash", str(script)], capture_output=True, text=True, env=self.env(), timeout=60)
        self.assertEqual(done.returncode, 0, "tt_make gave a folder that is gone\n" + done.stdout + done.stderr)
        self.assertIn("removed 1: fct-", done.stdout)
        (name,) = self.left()
        self.assertIn(f"made {self.root}/{name}", done.stdout)
        self.assertIn(f"kept: {name}", done.stdout)


class Sweep(Base):
    def test_a_reused_pid_does_not_keep_a_dead_folder(self) -> None:
        d = self.dead_run()
        (d / ".pid").write_text(str(os.getpid()))  # a live process, as if the dead run's pid had been reused
        out = self.sweep()
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("removed 1: fct-dead01", out.stdout)
        self.assertFalse(d.exists())

    def test_a_folder_whose_lock_is_held_is_never_touched(self) -> None:
        d = self.dead_run("fct-live01")
        with open(d / ".lock", "w") as held:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            out = self.sweep()
            self.assertIn("kept: fct-live01", out.stdout)
            self.assertTrue(d.exists())
        self.assertIn("removed 1", self.sweep().stdout)

    def test_a_folder_being_made_this_second_is_kept(self) -> None:
        d = self.root / "fct-new001"
        d.mkdir(mode=0o700)
        (d / ".fc-test-run").write_text("forgecommand-kit test run folder\n")
        out = self.sweep()
        self.assertTrue(d.exists(), out.stdout)

    def test_a_link_inside_is_not_followed(self) -> None:
        d = self.dead_run()
        (d / "out").symlink_to(self.outside)
        (d / "ro").mkdir()
        (d / "ro" / "f").write_text("x")
        (d / "ro").chmod(0o500)
        self.sweep()
        self.assertFalse(d.exists())
        self.assertEqual((self.outside / "keep.txt").read_text(), "keep")

    def test_a_link_with_our_name_is_a_stranger(self) -> None:
        (self.root / "fct-link01").symlink_to(self.outside)
        out = self.sweep()
        self.assertTrue((self.outside / "keep.txt").exists())
        self.assertIn("left alone: fct-link01", out.stdout)

    def test_strangers_are_kept_and_named_in_one_line(self) -> None:
        (self.root / "notes").mkdir()
        (self.root / "fct-nomark").mkdir()
        (self.root / "file.txt").write_text("x")
        out = self.sweep()
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ["fct-nomark", "file.txt", "notes"])
        lines = [ln for ln in out.stdout.splitlines() if "left alone" in ln]
        self.assertEqual(len(lines), 1)
        for name in ("notes", "fct-nomark", "file.txt"):
            self.assertIn(name, lines[0])

    def test_it_prints_what_is_left_with_its_size(self) -> None:
        self.dead_run()
        (self.root / "notes").mkdir()
        out = self.sweep()
        self.assertRegex(out.stdout, r"left in .*: \S+ in 1 item\(s\)")

    def test_a_bad_root_is_refused_and_unknown_words_exit_two(self) -> None:
        self.assertEqual(self.sweep(str(self.base / "absent")).returncode, 2)
        bad = subprocess.run([str(TMP), "frobnicate"], capture_output=True, text=True, timeout=30)
        self.assertEqual(bad.returncode, 2)


class Gate(Base):
    def gate(self, cmd: str, **extra: str) -> subprocess.Popen:
        proj = self.base / "proj"
        (proj / "tests").mkdir(parents=True, exist_ok=True)
        (proj / "tests" / "gate.conf").write_text(f"GATE_RUNNER=custom\nGATE_TEST_CMD='{cmd}'\n")
        return subprocess.Popen([str(GATE), str(self.base / "sum.md")], cwd=proj, env=self.env(GATE_LINT="0", **extra), preexec_fn=given(),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)

    def test_the_gate_uses_a_folder_and_removes_it(self) -> None:
        p = self.gate('echo $TMPDIR >> "$REPORT"; ls -ld "$TMPDIR" >> "$REPORT"')
        p.communicate(timeout=60)
        self.assertEqual(p.returncode, 0)
        self.assertIn("DONE exit=0", (self.base / "sum.md").read_text())
        self.assertTrue(self.seen()[0].startswith(str(self.root) + "/fct-"))
        self.assertTrue(self.seen()[1].startswith("drwx------"))
        self.assertEqual(self.left(), [])

    def test_a_failing_gate_keeps_its_exit_code(self) -> None:
        p = self.gate("echo $TMPDIR >> \"$REPORT\"; exit 3")
        p.communicate(timeout=60)
        self.assertEqual(p.returncode, 1)
        self.assertIn("DONE exit=1", (self.base / "sum.md").read_text())
        self.assertEqual(self.left(), [])

    def test_term_stops_the_gate_and_removes_the_folder(self) -> None:
        p = self.gate('echo $$ > "$PIDFILE"; sleep 60')
        self.procs.append(p)
        end = time.time() + 30
        while not self.pidfile.exists() and time.time() < end:
            time.sleep(0.1)
        self.assertEqual(len(self.left()), 1)
        os.kill(p.pid, signal.SIGTERM)
        p.communicate(timeout=60)
        self.assertEqual(p.returncode, 143)
        self.assertEqual(self.left(), [])

    def test_the_gate_gives_its_steps_the_default_int_and_quit(self) -> None:
        p = self.gate('grep SigIgn /proc/self/status >> "$REPORT"')
        p.communicate(timeout=60)
        self.assertEqual(p.returncode, 0)
        self.assertEqual(int(self.seen()[1], 16) & 0b110, 0, "INT or QUIT is ignored in the gate's steps")

    def test_the_gate_with_no_setting_changes_nothing(self) -> None:
        p = self.gate('echo $TMPDIR >> "$REPORT"', TEST_TMP_ROOT=None)
        p.communicate(timeout=60)
        self.assertEqual(p.returncode, 0)
        self.assertEqual(self.seen(), [str(self.fake_tmp)])

    def test_the_gate_refuses_a_missing_root_before_any_step(self) -> None:
        p = self.gate('echo ran >> "$REPORT"', TEST_TMP_ROOT=str(self.base / "absent"))
        _, err = p.communicate(timeout=60)
        self.assertEqual(p.returncode, 2)
        self.assertIn("mkdir -m 700", err)
        self.assertEqual(self.seen(), [])


if __name__ == "__main__":
    unittest.main()
