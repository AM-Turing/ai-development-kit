"""Cost and verbosity controls: the large-read hook, token counts on close lines, the morning
report's token totals, and the word budgets for result packets and reviews."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

KIT = pathlib.Path(__file__).resolve().parents[1]
S = KIT / "scripts"
sys.path.insert(0, str(S))
import session_tokens  # noqa: E402


def run(args, stdin=None, cwd=None, env=None):
    e = {**os.environ, "KIT_TZ": "America/New_York", **(env or {})}
    return subprocess.run([str(a) for a in args], input=stdin, cwd=cwd, env=e,
                          capture_output=True, text=True, timeout=60)


def utc(minutes_ago):
    t = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
    return t.strftime("%Y-%m-%dT%H:%M:%S.000Z")


class LargeReads(unittest.TestCase):
    def setUp(self):
        self.t = pathlib.Path(tempfile.mkdtemp())
        (self.t / "big.md").write_text("x" * (300 * 1024))
        (self.t / "small.md").write_text("hello\n")

    def hook(self, payload, env=None):
        payload = {"cwd": str(self.t), **payload}
        return run([sys.executable, "-I", S / "block_large_reads.py"], stdin=json.dumps(payload), env=env)

    def test_verdicts(self):
        block = {
            "claude read whole": {"tool_name": "Read", "tool_input": {"file_path": "big.md"}},
            "claude read absolute": {"tool_name": "Read", "tool_input": {"file_path": str(self.t / "big.md")}},
            "gemini read_file": {"tool_name": "read_file", "tool_input": {"absolute_path": str(self.t / "big.md")}},
            "shell cat": {"tool_name": "Bash", "tool_input": {"command": "cat big.md"}},
            "shell cat after cd": {"tool_name": "Bash", "tool_input": {"command": "git status && cat big.md"}},
            "nested shell": {"tool_name": "Bash", "tool_input": {"command": "bash -lc 'cat big.md'"}},
            "codex list": {"tool_name": "Bash", "tool_input": {"command": ["bash", "-lc", "cat big.md"]}},
            "gemini shell": {"tool_name": "run_shell_command", "tool_input": {"command": "less big.md"}},
        }
        allow = {
            "read with limit": {"tool_name": "Read", "tool_input": {"file_path": "big.md", "limit": 200}},
            "read with offset": {"tool_name": "Read", "tool_input": {"file_path": "big.md", "offset": 4000}},
            "read small": {"tool_name": "Read", "tool_input": {"file_path": "small.md"}},
            "read missing": {"tool_name": "Read", "tool_input": {"file_path": "nope.md"}},
            "grep": {"tool_name": "Bash", "tool_input": {"command": "grep -n Result big.md"}},
            "cat piped": {"tool_name": "Bash", "tool_input": {"command": "cat big.md | wc -l"}},
            "cat to a file": {"tool_name": "Bash", "tool_input": {"command": "cat big.md > copy.md"}},
            "sed range": {"tool_name": "Bash", "tool_input": {"command": "sed -n '10,40p' big.md"}},
            "cat small": {"tool_name": "Bash", "tool_input": {"command": "cat small.md"}},
            "other tool": {"tool_name": "Edit", "tool_input": {"file_path": "big.md"}},
        }
        for name, payload in block.items():
            r = self.hook(payload)
            self.assertEqual(r.returncode, 2, name)
            self.assertIn("BLOCKED large read", r.stderr, name)
            self.assertIn("grep -n", r.stderr, name)
        for name, payload in allow.items():
            self.assertEqual(self.hook(payload).returncode, 0, name)

    def test_limit_setting_and_fail_open(self):
        payload = {"tool_name": "Read", "tool_input": {"file_path": "big.md"}}
        self.assertEqual(self.hook(payload, env={"KIT_READ_MAX_KB": "512"}).returncode, 0)
        r = run([sys.executable, "-I", S / "block_large_reads.py"], stdin="not json")
        self.assertEqual(r.returncode, 0)


class Tokens(unittest.TestCase):
    def setUp(self):
        self.t = pathlib.Path(tempfile.mkdtemp())
        self.wt = self.t / "wt-lane-a"
        (self.wt / "sub").mkdir(parents=True)
        self.claude = self.t / "claude"
        self.codex = self.t / "codex"
        proj = self.claude / "projects" / "-wt-lane-a"
        proj.mkdir(parents=True)

        def reply(mid, req, minutes_ago, cwd, usage):
            return json.dumps({"type": "assistant", "timestamp": utc(minutes_ago), "cwd": str(cwd),
                               "requestId": req, "message": {"id": mid, "usage": usage}})
        u = {"input_tokens": 10, "cache_creation_input_tokens": 100, "cache_read_input_tokens": 1000,
             "output_tokens": 50}
        rows = [
            json.dumps({"type": "user", "timestamp": utc(30), "cwd": str(self.wt)}),
            reply("m1", "r1", 30, self.wt, u),
            reply("m1", "r1", 30, self.wt, u),  # same reply, second content block: counted once
            reply("m2", "r2", 20, self.wt / "sub", u),  # a folder below the worktree counts
            reply("m3", "r3", 20, self.t / "elsewhere", u),  # another folder does not
            reply("m4", "r4", 600, self.wt, u),  # before the window does not
            "{broken line",
        ]
        (proj / "s1.jsonl").write_text("\n".join(rows) + "\n")
        day = self.codex / "sessions" / "2026" / "12" / "22"
        day.mkdir(parents=True)

        def tc(minutes_ago, inp, cached, out):
            return json.dumps({"timestamp": utc(minutes_ago), "type": "event_msg", "payload": {
                "type": "token_count", "info": {"total_token_usage": {
                    "input_tokens": inp, "cached_input_tokens": cached, "output_tokens": out}}}})
        rollout = [
            json.dumps({"timestamp": utc(700), "type": "session_meta", "payload": {"cwd": str(self.wt)}}),
            tc(650, 5000, 4000, 300),  # before the window: the baseline
            tc(25, 7000, 5000, 500),
            tc(10, 9000, 6000, 800),
        ]
        (day / "rollout-1.jsonl").write_text("\n".join(rollout) + "\n")
        self.env = {"CLAUDE_CONFIG_DIR": str(self.claude), "CODEX_HOME": str(self.codex)}

    def test_count(self):
        since = datetime.now(timezone.utc) - timedelta(minutes=60)
        got = session_tokens.count(str(self.wt), since, str(self.claude), str(self.codex))
        # Claude: two replies of 110 in, 1000 cached, 50 out. Codex: +4000 input of which +2000 cached, +500 out.
        self.assertEqual(got, {"in": 220 + 2000, "cached": 2000 + 2000, "out": 100 + 500})

    def test_close_line_carries_tokens_and_report_sums_them(self):
        subprocess.run(["git", "init", "-q", str(self.wt)], check=True)
        lanes = self.t / "lanes"
        env = {**self.env, "LANE_ROOT": str(lanes), "TMUX_PANE": ""}      # (else the real pane this test runs in is counted)
        start = (datetime.now(timezone.utc) - timedelta(minutes=60)).astimezone(session_tokens.TZ)
        (lanes / "a").mkdir(parents=True)
        (lanes / "a" / "status.log").write_text(f"{start:%Y-%m-%dT%H:%M} START lane=a slice=s1\n")
        r = run(["bash", S / "lane_close.sh", "a", "s1", "DONE", "abc"], cwd=self.wt, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("state=DONE tip=abc tokens_in=2220 tokens_cached=4000 tokens_out=600", r.stdout)
        r = run(["bash", S / "lane_close.sh", "a", "s2", "START"], cwd=self.wt, env=env)
        self.assertIn("START lane=a slice=s2", r.stdout)
        self.assertNotIn("CLOSE", (lanes / "a" / "status.log").read_text().splitlines()[-1])
        since = (start - timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M")
        r = run([sys.executable, S / "morning_report.py", "--since", since, "--lane-root", lanes,
                 "--prices", "in=4,cached=0.4,out=20"], env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Tokens overnight, all lanes: in 2,220, cached 4,000, out 600", r.stdout)
        cost = (2220 * 4 + 4000 * 0.4 + 600 * 20) / 1e6
        self.assertIn(f"(about ${cost:,.2f})", r.stdout)
        self.assertIn("Largest slice: a/s1", r.stdout)

    def test_close_without_a_start_has_no_tokens(self):
        lanes = self.t / "lanes2"
        r = run(["bash", S / "lane_close.sh", "b", "s1", "DONE", "abc"], cwd=self.wt,
                env={**self.env, "LANE_ROOT": str(lanes)})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(r.stdout.strip().endswith("tip=abc"), r.stdout)


class WordBudgets(unittest.TestCase):
    def setUp(self):
        self.t = pathlib.Path(tempfile.mkdtemp())

    def budget(self, *args):
        return run([sys.executable, S / "ctxbudget.py", *args])

    def test_packet(self):
        brief = self.t / "BRIEF.md"
        packet = "# Result: s1\n<!-- template note " + "word " * 500 + "-->\nStatus: done. " + "fact " * 40
        brief.write_text(packet + "\n\n**Brief 9:00 for lane a: slice s1**\n" + "brief " * 900)
        r = self.budget("packet", brief, "--max-words", "60")
        self.assertEqual(r.returncode, 0, r.stdout)
        r = self.budget("packet", brief, "--max-words", "30")
        self.assertEqual(r.returncode, 1)
        self.assertIn("packet is", r.stdout)
        brief.write_text("**Brief only**\n")
        r = self.budget("packet", brief)
        self.assertEqual(r.returncode, 1)
        self.assertIn("no result packet", r.stdout)
        brief.write_text("# Early stop: s1\nStopped at the cap.\n")
        self.assertEqual(self.budget("packet", brief).returncode, 0)

    def test_review(self):
        rev = self.t / "review.md"
        rev.write_text("# Finding F1: x\nshort\n\n# Finding F2: y\n" + "detail " * 200
                       + "\nReview: gpt-5 medium, 2 findings (0 blockers)\n")
        r = self.budget("review", rev)
        self.assertEqual(r.returncode, 1)
        self.assertIn("finding is", r.stdout)
        rev.write_text("no findings. Checked criteria 1-3.\nReview: gpt-5 medium, 0 findings (0 blockers)\n")
        self.assertEqual(self.budget("review", rev).returncode, 0)
        rev.write_text("no findings.\n")
        self.assertIn("missing the closing line", self.budget("review", rev).stdout)

    def test_check_close_packet(self):
        repo = self.t / "repo"
        subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
        (repo / "a.txt").write_text("a\n")
        g = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@e"]
        subprocess.run(g + ["add", "a.txt"], check=True)
        subprocess.run(g + ["commit", "-qm", "a"], check=True)
        tip = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True,
                             text=True).stdout.strip()
        log = self.t / "run.log"
        log.write_text("Ran 3 tests\nOK\n")
        brief = self.t / "BRIEF.md"
        brief.write_text("# Result: s1\n" + "fact " * 400 + "\n")
        r = run(["bash", S / "check_close.sh", "--packet", brief, repo, "main", tip, log])
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("FAIL packet: packet is", r.stdout)
        r = run(["bash", S / "check_close.sh", "--packet", brief, repo, "main", tip, log],
                env={"PACKET_MAX_WORDS": "500"})
        self.assertEqual(r.returncode, 0, r.stdout)
        r = run(["bash", S / "check_close.sh", repo, "main", tip, log])
        self.assertEqual(r.returncode, 0, r.stdout)


if __name__ == "__main__":
    unittest.main()
