import contextlib
import datetime
import io
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import ctxbudget  # noqa: E402
import decisions  # noqa: E402

GOOD_STATE = """# State
Updated: 2026-12-21 09:00 (by coordinator)

## Now
- main at abc1234. Gate clean.

## Waiting on the owner
- D-004 scope question.

## Next actions
1. Brief lane A.

## Pointers
- Decisions: decisions/register.jsonl
"""


def run(fn, *a, **k):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = fn(*a, **k)
    return rc, buf.getvalue()


class CtxBudget(unittest.TestCase):
    def setUp(self):
        self.d = pathlib.Path(tempfile.mkdtemp())

    def test_good_state_passes(self):
        p = self.d / "STATE.md"
        p.write_text(GOOD_STATE)
        rc, out = run(ctxbudget.check, p, 700, 60, 24, ctxbudget.DEFAULT_REQUIRED,
                      now=datetime.datetime(2026, 12, 21, 12, 0))
        self.assertEqual(rc, 0, out)

    def test_missing_updated_line_fails_not_crashes(self):
        p = self.d / "STATE.md"
        p.write_text(GOOD_STATE.replace("Updated: 2026-12-21 09:00 (by coordinator)\n", ""))
        rc, out = run(ctxbudget.check, p, 700, 60, 24, ctxbudget.DEFAULT_REQUIRED)
        self.assertEqual(rc, 1)
        self.assertIn("missing 'Updated:", out)

    def test_stale_long_and_missing_section(self):
        p = self.d / "STATE.md"
        p.write_text(GOOD_STATE.replace("## Pointers", "## Other") + ("word " * 80) + "\n")
        rc, out = run(ctxbudget.check, p, 50, 60, 24, ctxbudget.DEFAULT_REQUIRED,
                      now=datetime.datetime(2026, 12, 25, 9, 0))
        self.assertEqual(rc, 1)
        for text in ("words > budget", "split it into bullets", "missing section '## Pointers'", "h old"):
            self.assertIn(text, out)

    def test_prompt_lint(self):
        state = self.d / "STATE.md"
        state.write_text(GOOD_STATE + "\n- newest D-012\n")
        pr = self.d / "prompt.txt"
        pr.write_text("Read STATE.md. Open decisions newer than D-009. Do not use the coordinator's dialog.")
        rc, out = run(ctxbudget.prompt, pr, 300, state, "D-")
        self.assertEqual(rc, 1)
        self.assertIn("apostrophe", out)
        self.assertIn("newer than D-9", out)

    def test_words_ignore_markdown_punctuation(self):
        text = "| Role | Model |\n| --- | --- |\n| Coordinator | Opus |\n\n- one bullet\n1. step one -- done"
        self.assertEqual(ctxbudget.words(text), 9)
        p = self.d / "AGENTS.md"
        p.write_text(text)
        rc, out = run(ctxbudget.count, p, 9)
        self.assertEqual(rc, 0, out)
        rc, out = run(ctxbudget.count, p, 8)
        self.assertEqual(rc, 1)

    def test_compact_moves_old_lines_only(self):
        log = self.d / "LOG.md"
        log.write_text("# Log\n2026-10-01 09:00 | old event\n2026-12-20 09:00 | new event\nnote\n")
        rc, out = run(ctxbudget.compact, log, self.d / "archive", 14, today=datetime.date(2026, 12, 21))
        self.assertEqual(rc, 0)
        self.assertNotIn("old event", log.read_text())
        self.assertIn("new event", log.read_text())
        self.assertIn("old event", (self.d / "archive" / "LOG-2026-10.md").read_text())


# An owner ask carries two options, a pro and a con for each, and both impacts; PARTS is the shortest valid set.
PARTS = ("--option", "A: yes", "--option", "B: no", "--pro", "A: p", "--con", "A: c", "--pro", "B: p", "--con", "B: c",
         "--product-impact", "none", "--timeline-impact", "none")
NO_OPTIONS = PARTS[4:]


class Decisions(unittest.TestCase):
    def setUp(self):
        self.d = pathlib.Path(tempfile.mkdtemp())
        self.reg = str(self.d / "decisions" / "register.jsonl")

    def dec(self, *args):
        return run(decisions.main, ["--register", self.reg, "--dir", str(self.d / "decisions"), *args])

    def rows(self):
        return [json.loads(x) for x in pathlib.Path(self.reg).read_text().splitlines()]

    def test_kind_sets_owner_and_coordinator_calls_are_decided(self):
        self.dec("--now", "2026-12-21 10:00", "add", "--title", "rename a heading", "--kind", "wording", "--rec", "use Setup")
        self.dec("--now", "2026-12-21 10:00", "add", "--title", "ship X in 1.1", "--kind", "scope", "--rec", "yes", *PARTS)
        a, b = self.rows()
        self.assertEqual((a["owner"], a["status"]), ("coordinator", "decided"))
        self.assertEqual((b["owner"], b["status"]), ("operator", "open"))
        self.assertEqual(b["answer_by"], "2026-12-22T10:00")
        self.assertTrue((self.d / "decisions" / "D-002.md").exists())

    def test_safety_must_hold(self):
        with self.assertRaises(SystemExit):
            self.dec("add", "--title", "open a port", "--kind", "safety", "--rec", "no", "--default", "recommended")

    def test_expire_applies_default_but_never_hold(self):
        self.dec("--now", "2026-12-20 10:00", "add", "--title", "scope", "--kind", "scope", "--rec", "B",
                 "--answer-by", "2026-12-20 18:00", *PARTS)
        self.dec("--now", "2026-12-20 10:00", "add", "--title", "schema change", "--kind", "schema", "--rec", "add col",
                 "--answer-by", "2026-12-20 18:00", *PARTS)
        rc, out = self.dec("--now", "2026-12-21 09:00", "expire")
        a, b = self.rows()
        self.assertEqual(a["status"], "expired-default")
        self.assertEqual(b["status"], "open")
        self.assertIn("1 default(s) applied", out)

    def test_reply_by_id_and_letter(self):
        self.dec("--now", "2026-12-21 10:00", "add", "--title", "pick", "--kind", "scope", "--rec", "A",
                 "--option", "A: keep", "--option", "B: drop", *NO_OPTIONS)
        self.dec("--now", "2026-12-21 10:00", "add", "--title", "pick2", "--kind", "scope", "--rec", "go", *PARTS)
        self.dec("--now", "2026-12-21 11:00", "reply", "1 B, 2 rec")
        a, b = self.rows()
        self.assertEqual(a["decision"], "B: drop")
        self.assertEqual(b["decision"], "recommended: go")

    def test_record_a_decision_already_made(self):
        self.dec("--now", "2026-12-21 10:00", "add", "--title", "Keep working while a decision is open",
                 "--kind", "process", "--rec", "only dependent work waits",
                 "--decided", "Work continues; only dependent work waits", "--decided-at", "2026-11-22",
                 "--source", "ECO-D-101")
        self.dec("--now", "2026-12-21 10:00", "add", "--title", "Network listener needs TLS", "--kind", "safety",
                 "--rec", "TLS by default", "--default", "hold", "--decided", "TLS by default, documented opt-out",
                 "--decided-at", "2026-11-22 14:30", "--source", "governance 12")
        a, b = self.rows()
        self.assertEqual((a["status"], a["decided_at"], a["source"]), ("decided", "2026-11-22T12:00", "ECO-D-101"))
        self.assertEqual((b["status"], b["owner"], b["answer_by"]), ("decided", "operator", None))
        rc, out = self.dec("--now", "2026-12-21 18:00", "digest")
        self.assertIn("Waiting on you (0)", out)
        self.assertEqual(self.dec("validate")[0], 0)
        self.assertIn("Source: governance 12", (self.d / "decisions" / "D-002.md").read_text())

    def test_validate_and_sweep(self):
        self.dec("--now", "2026-12-10 10:00", "add", "--title", "old ask", "--kind", "scope", "--rec", "x", *PARTS)
        rc, _ = self.dec("validate")
        self.assertEqual(rc, 0)
        rc, out = self.dec("--now", "2026-12-21 10:00", "sweep")
        self.assertEqual(rc, 1)
        self.assertIn("D-001", out)

    def test_digest_lists_hold_items_first(self):
        self.dec("--now", "2026-12-21 08:00", "add", "--title", "scope q", "--kind", "scope", "--rec", "x",
                 "--assumes", "cloud models stay out of scope", *PARTS)
        self.dec("--now", "2026-12-21 09:00", "add", "--title", "release q", "--kind", "release", "--rec", "y", *PARTS)
        rc, out = self.dec("--now", "2026-12-21 18:00", "digest")
        self.assertLess(out.index("release q"), out.index("scope q"))
        self.assertIn("cloud models stay out of scope", out)


if __name__ == "__main__":
    unittest.main()
