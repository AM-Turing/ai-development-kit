"""End-to-end checks of the kit's scripts on a scratch git repo and a fake tmux."""
import json
import os
import pathlib
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest

KIT = pathlib.Path(__file__).resolve().parents[1]
S = KIT / "scripts"

FAKE_TMUX = """#!/bin/bash
# fake tmux: capture-pane prints $FAKE_SCREEN; other commands are appended to $FAKE_LOG
case $1 in
  capture-pane) cat "$FAKE_SCREEN" ;;
  *) echo "$*" >> "$FAKE_LOG" ;;
esac
"""


def sh(*args, cwd=None, env=None, check=False):
    e = {**os.environ, "KIT_TZ": "America/New_York", **(env or {})}
    r = subprocess.run([str(a) for a in args], cwd=cwd, env=e, capture_output=True, text=True, timeout=120)
    if check and r.returncode:
        raise AssertionError(f"{args} -> {r.returncode}\n{r.stdout}\n{r.stderr}")
    return r


class Scripts(unittest.TestCase):
    def setUp(self):
        self.t = pathlib.Path(tempfile.mkdtemp())
        self.lanes = self.t / "lanes"
        self.env = {"LANE_ROOT": str(self.lanes)}
        r = self.t / "repo"
        (r / "src" / "pkg").mkdir(parents=True)
        (r / "tests").mkdir()
        (r / "src" / "pkg" / "money.py").write_text("def add(a, b):\n    return a + b\n")
        (r / "src" / "pkg" / "other.py").write_text("X = 1\n")
        (r / "tests" / "test_money.py").write_text(
            "import sys\nsys.path.insert(0, 'src')\nfrom pkg import money\n\ndef test_add():\n    assert money.add(1, 2) == 3\n")
        (r / "tests" / "test_other.py").write_text("def test_x():\n    assert True\n")
        (r / "tests" / "test_flaky.py").write_text("def test_f():\n    assert True\n")
        (r / "tests" / "standing_set.txt").write_text("# always\ntests/test_other.py\n")
        (r / "tests" / "affected_rules.txt").write_text("^docs/ -> tests/test_other.py\n")
        (r / "tests" / "quarantine.txt").write_text("tests/test_flaky.py\n")
        for c in (["init", "-q", "-b", "main"], ["config", "user.email", "t@example.com"],
                  ["config", "user.name", "t"], ["add", "."], ["commit", "-qm", "base"]):
            sh("git", *c, cwd=r, check=True)
        self.base = sh("git", "rev-parse", "HEAD", cwd=r).stdout.strip()
        (r / "src" / "pkg" / "money.py").write_text("def add(a, b):\n    return b + a\n")
        sh("git", "commit", "-qam", "change money", cwd=r, check=True)
        self.tip = sh("git", "rev-parse", "HEAD", cwd=r).stdout.strip()
        self.repo = r
        fake = self.t / "tmux"
        fake.write_text(FAKE_TMUX)
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        self.fake = fake

    def test_affected_tests_from_diff(self):
        out = sh("bash", S / "affected_tests.sh", self.repo, self.base, self.tip, check=True).stdout.split()
        self.assertEqual(out, ["tests/test_money.py", "tests/test_other.py"])

    def test_affected_tests_when_no_python_file_changed(self):
        # A docs-only change once ended the script with exit 1 after part of its list
        # (set -e with pipefail and an empty grep), skipping the rules and the standing set.
        (self.repo / "docs").mkdir()
        (self.repo / "docs" / "guide.md").write_text("# Guide\n")
        sh("git", "add", ".", cwd=self.repo, check=True)
        sh("git", "commit", "-qm", "docs only", cwd=self.repo, check=True)
        r = sh("bash", S / "affected_tests.sh", self.repo, self.tip, "HEAD")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.split(), ["tests/test_other.py"])

    @unittest.skipUnless(shutil.which("pytest") or subprocess.run([sys.executable, "-c", "import pytest"], capture_output=True, check=False).returncode == 0,
                         "pytest not installed")
    def test_gate_chain_and_check_close(self):
        status = self.t / "gate.status"
        r = sh("bash", S / "gate_chain.sh", status, S / "gate.sh", cwd=self.repo, env={"GATE_LINT": "0"})
        self.assertEqual(r.returncode, 0, status.read_text())
        summary = (self.t / "gate.md").read_text()
        self.assertIn("passed", summary)
        self.assertIn("quarantine tests/test_flaky.py", summary)
        self.assertRegex(summary, r"DONE exit=0")
        self.assertIn("ALL DONE", status.read_text())
        again = sh("bash", S / "gate_chain.sh", status, S / "gate.sh", cwd=self.repo, env={"GATE_LINT": "0"})
        self.assertEqual(again.returncode, 0)
        self.assertNotIn("skip", status.read_text(), "a normal run must not skip on an old summary")
        self.assertIn("ALL DONE", (self.t / "gate.status.prev").read_text())
        self.assertTrue((self.t / "gate.md.prev").exists())
        resumed = sh("bash", S / "gate_chain.sh", "--resume", status, S / "gate.sh", cwd=self.repo, env={"GATE_LINT": "0"})
        self.assertEqual(resumed.returncode, 0)
        self.assertIn("skip", status.read_text())
        ok = sh("bash", S / "check_close.sh", self.repo, "main", self.tip, self.t / "gate.md.main")
        self.assertEqual(ok.returncode, 0, ok.stdout)
        bad = sh("bash", S / "check_close.sh", self.repo, "main", "deadbeef", self.t / "nolog", "/nonexistent")
        self.assertEqual(bad.returncode, 1)
        self.assertEqual(sum(x.startswith("FAIL") for x in bad.stdout.splitlines()), 4, bad.stdout)
        gf = sh(sys.executable, S / "gate_failures.py", self.t / "gate.md")
        self.assertIn("gates: 1", gf.stdout)

    def test_gate_chain_waits_and_says_so(self):
        status = self.t / "q.status"
        slow = self.t / "slow_gate.sh"
        slow.write_text('sleep 3; echo "DONE exit=0" > "$1"\n')
        quick = self.t / "quick_gate.sh"
        quick.write_text('echo "DONE exit=0" > "$1"\n')
        first = subprocess.Popen(["bash", str(S / "gate_chain.sh"), str(status), str(slow)], cwd=self.repo)
        for _ in range(50):
            if status.exists() and "start" in status.read_text():
                break
            time.sleep(0.1)
        second = sh("bash", S / "gate_chain.sh", status, quick, cwd=self.repo)
        first.wait(timeout=30)
        self.assertEqual(second.returncode, 0)
        self.assertEqual(first.returncode, 0)
        prev = (self.t / "q.status.prev").read_text()
        self.assertIn("waiting: another gate run holds the lock (pid", prev)
        self.assertIn("slow_gate.sh", prev, "the first run's lines are kept, not moved away mid-run")
        self.assertIn("ALL DONE", prev)
        self.assertIn("quick_gate.sh", status.read_text())
        self.assertIn("ALL DONE", status.read_text())

    def make_unittest_repo(self, conf):
        r = self.t / "urepo"
        (r / "src" / "app").mkdir(parents=True)
        (r / "tests").mkdir()
        (r / "src" / "app" / "__init__.py").write_text("")
        (r / "src" / "app" / "core.py").write_text("def one():\n    return 1\n")
        (r / "tests" / "__init__.py").write_text("")
        ok = "import unittest\nfrom app import core\n\nclass T(unittest.TestCase):\n    def test_one(self):\n        self.assertEqual(core.one(), 1)\n"
        (r / "tests" / "test_good.py").write_text(ok)
        (r / "tests" / "test_slow.py").write_text(ok)
        (r / "tests" / "quarantine.txt").write_text("tests/test_slow.py\n")
        (r / "tests" / "gate.conf").write_text(conf)
        return r

    def test_gate_unittest_runner_with_src_layout_and_quarantine(self):
        r = self.make_unittest_repo("GATE_RUNNER=unittest\nGATE_LINT_CMD=\n")
        g = sh("bash", S / "gate.sh", "results/gate.md", cwd=r)
        summary = (r / "results" / "gate.md").read_text()
        self.assertEqual(g.returncode, 0, summary + (r / "results" / "gate.md.main").read_text())
        self.assertIn("Ran 2 tests", summary)
        self.assertIn("quarantine tests/test_slow.py: OK", summary)
        (r / "tests" / "test_bad.py").write_text(
            "import sys, unittest\nsys.stderr.write('Ran 1 test in 0.000s\\n')\n"
            "class T(unittest.TestCase):\n    def test_no(self):\n        self.fail()\n")
        (r / "tests" / "test_broken.py").write_text("import nothing_here\n")
        g = sh("bash", S / "gate.sh", "results/gate.md", cwd=r)
        summary = (r / "results" / "gate.md").read_text()
        self.assertEqual(g.returncode, 1)
        self.assertIn("FAIL tests/test_bad.py", summary)
        self.assertIn("FAIL tests/test_broken.py", summary)
        self.assertNotIn("FAIL tests/test_good.py", summary)
        self.assertIn("DONE exit=1", summary)
        self.assertIn("Ran 4 tests", summary, "the suite's own count, not a test's printed output")
        self.assertIn("HINT 1 failure(s) say package 'nothing_here' is missing", summary)

    def test_gate_custom_runner_and_bad_settings(self):
        r = self.make_unittest_repo('GATE_RUNNER=custom\nGATE_TEST_CMD="python3 -m unittest discover -s tests"\nGATE_LINT_CMD=\n')
        g = sh("bash", S / "gate.sh", "results/gate.md", cwd=r)
        self.assertEqual(g.returncode, 0, (r / "results" / "gate.md").read_text())
        (r / "tests" / "gate.conf").write_text("GATE_RUNNER=custom\nGATE_LINT_CMD=\n")
        g = sh("bash", S / "gate.sh", "results/gate.md", cwd=r)
        self.assertEqual(g.returncode, 1)
        self.assertIn("needs GATE_TEST_CMD", (r / "results" / "gate.md").read_text())
        (r / "tests" / "gate.conf").write_text("GATE_RUNNER=unittest\nGATE_LINT_CMD=\ngate_extra() {\n  false\n}\n")
        g = sh("bash", S / "gate.sh", "results/gate.md", cwd=r)
        self.assertEqual(g.returncode, 1)
        self.assertIn("FAIL extra steps", (r / "results" / "gate.md").read_text())

    def test_gate_custom_runner_fail_and_summary_regex(self):
        runner = (
            "import sys\n"
            "print('----- failed module test_hang: timed out -----')\n"
            "print('===== test_hang: timed out =====')\n"
            "print('Modules: 3/3 finished, 1 failed; tests: 2')\n"
            "print('Optional skips: docker')\n"
            "sys.exit(1)\n")
        r = self.make_unittest_repo(
            'GATE_RUNNER=custom\nGATE_TEST_CMD="python3 run.py"\nGATE_LINT_CMD=\n'
            "GATE_FAIL_REGEX='^===== (test_[A-Za-z0-9_]+): '\n"
            "GATE_SUMMARY_REGEX='^Modules: '\n")
        (r / "run.py").write_text(runner)
        g = sh("bash", S / "gate.sh", "results/gate.md", cwd=r)
        summary = (r / "results" / "gate.md").read_text()
        self.assertEqual(g.returncode, 1)
        self.assertIn("FAIL tests/test_hang.py", summary)
        self.assertNotIn("custom-exit", summary)
        self.assertIn("main: exit 1; Modules: 3/3 finished, 1 failed", summary)

    def test_gate_conf_with_a_bash_error_fails_loudly(self):
        r = self.make_unittest_repo('GATE_RUNNER=custom\nGATE_PYTHONPATH=python3 run.py --x"\nGATE_LINT_CMD=\n')
        g = sh("bash", S / "gate.sh", "results/gate.md", cwd=r)
        summary = (r / "results" / "gate.md").read_text()
        self.assertEqual(g.returncode, 1)
        self.assertIn("is not valid bash", summary)
        self.assertTrue(summary.rstrip().endswith("DONE exit=1"), summary)

    def test_lane_close_rm_and_watch(self):
        r = sh("bash", S / "lane_close.sh", "a", "slice-1", "DONE", "abc123", env=self.env, check=True)
        self.assertIn("CLOSE lane=a slice=slice-1 state=DONE tip=abc123", r.stdout)
        self.assertEqual(sh("bash", S / "lane_close.sh", "a", "s", "MAYBE", env=self.env).returncode, 2)
        f = self.lanes / "a" / "old.log"
        f.write_text("x")
        sh("bash", S / "lane_rm.sh", "a", "old.log", env=self.env, check=True)
        self.assertFalse(f.exists())
        self.assertEqual(sh("bash", S / "lane_rm.sh", "a", "../etc", env=self.env).returncode, 2)
        self.assertEqual(sh("bash", S / "lane_rm.sh", "a", "sub/x", env=self.env).returncode, 2)
        # watcher: a dialog on screen wakes it with exit 3
        screen = self.t / "screen.txt"
        screen.write_text("some output\n Do you want to proceed?\n ❯ 1. Yes\n")
        env = {**self.env, "TMUX_BIN": str(self.fake), "FAKE_SCREEN": str(screen), "POLL": "1", "CAP": "5"}
        w = sh("bash", S / "watch_lane.sh", "b", "dev:lane-b", env=env)
        self.assertEqual(w.returncode, 3, w.stdout)
        self.assertIn("needs a person", w.stdout)
        # watcher: a new CLOSE line wakes it with exit 0
        screen.write_text("working...\n")
        p = subprocess.Popen(["bash", str(S / "watch_lane.sh"), "c"], env={**os.environ, **env},
                             stdout=subprocess.PIPE, text=True)
        import time
        time.sleep(1.5)
        sh("bash", S / "lane_close.sh", "c", "slice-2", "HOLD", "def456", env=self.env, check=True)
        out, _ = p.communicate(timeout=10)
        self.assertEqual(p.returncode, 0, out)
        self.assertIn("state=HOLD", out)

    def test_restart_lane_if_idle_respects_dialogs(self):
        screen, log, flog = self.t / "screen.txt", self.t / "restart.log", self.t / "fake.log"
        prompt = self.t / "prompt.txt"
        prompt.write_text("Read STATE.md and do the first next action.\n")
        env = {"TMUX_BIN": str(self.fake), "FAKE_SCREEN": str(screen), "FAKE_LOG": str(flog),
               "CLEAR_WAIT": "0", "START_WAIT": "0"}
        screen.write_text("Would you like to run the following command?\n")
        r = sh("bash", S / "restart_lane_if_idle.sh", "dev:a", prompt, log, env=env)
        self.assertEqual(r.returncode, 3)
        self.assertFalse(flog.exists(), "must not type into a pane with a dialog")
        screen.write_text("old\nWorking (2s • esc to interrupt)\n" + "".join(f"line {i}\n" for i in range(8)) + "> \n")
        r = sh("bash", S / "restart_lane_if_idle.sh", "dev:a", prompt, log, env=env)
        self.assertIn("restarted", log.read_text(), "an old busy line above the bottom six is not busy")
        log.unlink()
        screen.write_text("Working (12s • esc to interrupt)\n")
        self.assertEqual(sh("bash", S / "restart_lane_if_idle.sh", "dev:a", prompt, log, env=env).returncode, 0)
        self.assertIn("busy", log.read_text())
        screen.write_text("> \n")
        r = sh("bash", S / "restart_lane_if_idle.sh", "dev:a", prompt, log, env={**env, "CLEAR_CMD": "/new"})
        self.assertEqual(r.returncode, 0, r.stderr)
        sent = flog.read_text()
        self.assertIn("/new", sent)
        self.assertIn("set-buffer", sent)
        self.assertIn("paste-buffer -d -p", sent)
        self.assertIn("restarted", log.read_text())

    def test_restart_at_reset_dry_run(self):
        (self.repo / "tools").mkdir()
        (self.repo / "tools" / "x.sh").write_text("#!/bin/bash\n")
        (self.repo / "tools" / "x.sh").chmod(0o755)
        missing = sh("bash", S / "restart_at_reset.sh", "11:00pm", "tools/nope.sh", env={"DRY_RUN": "1"}, cwd=self.repo)
        self.assertEqual(missing.returncode, 2)
        self.assertIn("not an executable file", missing.stdout)
        r = sh("bash", S / "restart_at_reset.sh", "11:00pm", "tools/x.sh", "prompts/p.txt",
               env={"DRY_RUN": "1", "LANE_ROOT": "/srv/lanes"}, cwd=self.repo, check=True)
        self.assertIn("systemd-run", r.stdout)
        self.assertIn("--on-calendar=", r.stdout)
        self.assertIn(f"--working-directory={self.repo}", r.stdout)
        self.assertIn(f"-- {self.repo}/tools/x.sh prompts/p.txt", r.stdout)
        self.assertIn("--setenv=LANE_ROOT=/srv/lanes", r.stdout)
        self.assertIn("--setenv=KIT_TZ=America/New_York", r.stdout)

    def test_morning_report(self):
        sh("bash", S / "lane_close.sh", "a", "s1", "DONE", "abc", env=self.env, check=True)
        os.utime(self.lanes / "a" / "status.log", (0, 1_700_000_000))
        reg = self.t / "register.jsonl"
        reg.write_text(json.dumps({"id": "D-001", "title": "schema", "status": "open", "owner": "operator",
                                   "answer_by": "2026-12-20T18:00", "default_if_no_answer": "hold"}) + "\n")
        r = sh(sys.executable, S / "morning_report.py", "--since", "2023-01-01 00:00", "--repo", self.repo,
               "--lane-root", self.lanes, "--register", reg, "--now", "2026-12-21 07:00", check=True)
        self.assertIn("## Needs you", r.stdout)
        self.assertIn("Lane a closed DONE", r.stdout)
        self.assertIn("never default", r.stdout)

    def test_usage_pace(self):
        r = sh(sys.executable, S / "usage_pace.py", "--used", "70", "--reset", "2026-12-27 11:00",
               "--now", "2026-12-23 11:00", "--lanes", "3")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("over pace", r.stdout)

    def test_module_health_neutrality_and_metrics(self):
        long_fn = "def big():\n" + "    x = 1\n" * 100
        (self.repo / "src" / "pkg" / "big.py").write_text(long_fn)
        r = sh(sys.executable, S / "module_health.py", self.repo / "src")
        self.assertEqual(r.returncode, 1)
        base = self.t / "base.json"
        sh(sys.executable, S / "module_health.py", self.repo / "src", "--write-baseline", base, check=True)
        self.assertEqual(sh(sys.executable, S / "module_health.py", self.repo / "src", "--baseline", base).returncode, 0)
        dg = self.t / "digests.json"
        sh(sys.executable, S / "neutrality_scan.py", "--digests", dg, "add", "devbox01", check=True)
        self.assertNotIn("devbox01", dg.read_text())
        (self.repo / "README.md").write_text("Runs on devbox01.lan by default\n")
        r = sh(sys.executable, S / "neutrality_scan.py", "--digests", dg, "scan", self.repo)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("README.md:1", r.stdout)
        self.assertNotIn("devbox01", r.stdout)
        m = sh(sys.executable, S / "aar_metrics.py", "--repo", self.repo, "--lane-root", self.lanes, check=True)
        self.assertIn("| Commits on main | 2 |", m.stdout)

    def test_installer_research(self):
        for kind in ("product", "planning"):
            with self.subTest(kind=kind):
                target = self.t / kind
                target.mkdir()
                cmd = ("bash", KIT / "install_kit.sh", kind, target)
                sh(*cmd, "--tools", "local", check=True)
                root = target / ".agents/skills"
                evidence = root / "research/EVIDENCE.md"
                tracker = target / "docs/agents/issue-tracker.md"
                self.assertTrue(evidence.is_file())
                self.assertIn("## Wayfinding operations", tracker.read_text())
                for skill, ref in (("research", "EVIDENCE.md"),
                                   ("market-research", "../research/EVIDENCE.md")):
                    entry = root / skill / "SKILL.md"
                    body = entry.read_text()
                    header = body.split("---", 2)[1].splitlines()
                    self.assertIn("name: " + skill, header)
                    self.assertEqual("disable-model-invocation: true" in header,
                                     skill == "market-research")
                    self.assertIn("](" + ref + ")", body)
                    self.assertTrue((entry.parent / ref).samefile(evidence))
                wayfinder = (root / "wayfinder/SKILL.md").read_text()
                self.assertIn("docs/agents/issue-tracker.md", wayfinder)
                self.assertNotIn("setup-matt-pocock-skills", wayfinder)
                self.assertNotIn("Push the branch", wayfinder)
                evidence.unlink()
                tracker.write_text("custom tracker")
                sh(*cmd, "--tools", "local", "--update-tools", check=True)
                self.assertEqual(evidence.read_bytes(),
                                 (KIT / "skills/research/EVIDENCE.md").read_bytes())
                self.assertEqual(tracker.read_text(), "custom tracker")

    def test_installer_tracker_defaults(self):
        for kind in ("product", "planning"):
            target = self.t / kind
            target.mkdir()
            cmd = ("bash", KIT / "install_kit.sh", kind, target)
            sh(*cmd, "--dry-run", check=True)
            self.assertEqual(list(target.iterdir()), [])
            sh(*cmd, check=True)
            rules = target / "AGENTS.md"
            original = rules.read_text()
            for name in ("issue-tracker.md", "triage-labels.md", "domain.md"):
                rel = "docs/agents/" + name
                self.assertIn(rel, original)
                self.assertEqual((target / rel).read_bytes(), (KIT / rel).read_bytes())
            for skill in ("to-spec", "to-tickets"):
                self.assertTrue((target / ".agents/skills" / skill / "SKILL.md").is_file())
            tracker = target / "docs/agents/issue-tracker.md"
            tracker.write_text("custom tracker")
            sh(*cmd, "--update-tools", check=True)
            self.assertEqual(tracker.read_text(), "custom tracker")
            self.assertEqual(rules.read_text(), original)
            rules.write_text("existing rules")
            sh(*cmd, check=True)
            self.assertEqual(rules.read_text(), "existing rules")
            sh(*cmd, "--link-agent-docs", "--dry-run", check=True)
            self.assertEqual(rules.read_text(), "existing rules")
            for _ in range(2):
                sh(*cmd, "--link-agent-docs", check=True)
            self.assertTrue(rules.read_text().startswith("existing rules"))
            self.assertEqual(rules.read_text().count("<!-- kit:agent-docs -->"), 1)

    def test_installer_warns_when_kept_gitignore_misses_results(self):
        target = self.t / "existing"
        target.mkdir()
        (target / ".gitignore").write_text("__pycache__/\n")
        r = sh("bash", KIT / "install_kit.sh", "product", target, "--tools", "claude", check=True)
        self.assertIn("kept     .gitignore", r.stdout)
        self.assertIn("does not ignore results/", r.stdout)
        (target / ".gitignore").write_text("__pycache__/\n/results/\n")
        r = sh("bash", KIT / "install_kit.sh", "product", target, "--tools", "claude", check=True)
        self.assertNotIn("does not ignore results/", r.stdout)

    def test_installer_leaves_a_projects_own_tools_alone(self):
        target = self.t / "own-tools"
        (target / "tools").mkdir(parents=True)
        own = target / "tools" / "measure.py"
        own.write_text("print(1)\n")
        own.chmod(0o644)
        sh("bash", KIT / "install_kit.sh", "product", target, "--tools", "claude", check=True)
        self.assertEqual(own.stat().st_mode & 0o777, 0o644, "a project file's mode must not change")
        self.assertTrue(os.access(target / "tools" / "gate.sh", os.X_OK))
        self.assertTrue(os.access(target / "tools" / "block_large_reads.py", os.X_OK))

    def test_every_shell_script_parses(self):
        for f in S.glob("*.sh"):
            self.assertEqual(sh("bash", "-n", f).returncode, 0, f)


if __name__ == "__main__":
    unittest.main()
