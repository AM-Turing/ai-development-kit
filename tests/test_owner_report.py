"""Tests for scripts/owner_report.py. Standard library only.

Run:  python3 -m unittest tests.test_owner_report
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "owner_report.py"
if not SCRIPT.exists():  # installed beside the tools
    SCRIPT = Path(__file__).resolve().parent / "owner_report.py"
NOW = "2026-03-05 18:00"
STATE = """# State

## Lanes
| Lane | State | Slice | Base | Model |
| --- | --- | --- | --- | --- |
| a | RUNNING since 17:00 | FIX-1 | abc | big |
| b | IDLE; hold: gate | - | abc | big |
| z | RETIRED | - | - | - |

## Queue
| not | a lane | row |
"""
STATUS_A = """2026-03-05T06:00 CLOSE lane=a slice=OLD state=DONE tip=0000001 tokens_in=1
2026-03-05T09:00 START lane=a slice=FIX-0
2026-03-05T10:00 CLOSE lane=a slice=FIX-0 state=DONE tip=1111111 tokens_in=1
2026-03-05T10:01 CLOSE lane=a slice=FIX-0 state=HOLD tip=1111111 tokens_in=1
2026-03-05T11:00 CLOSE lane=a slice=FIX-0 state=DONE tip=2222222 tokens_in=1
"""
GATE = """# Gate at abc
main: exit 0; Modules: 12/12 finished, 0 failed; tests: 1345, skipped: 2; wall 5s, workers 8
DONE exit=0
"""


def decision(did: str, **over: object) -> dict:
    base = {"id": did, "title": f"Title of {did}", "status": "open", "kind": "safety", "asked_at": "2026-03-05T09:00",
            "answer_by": "2026-03-06T12:00", "default_if_no_answer": "hold", "recommendation": "B: keep it",
            "options": ["A: hide <it>", "B: keep it"], "pros": ["A: safer", "B: nothing to build"],
            "cons": ["A: one slice", "B: still shown"], "product_impact": "Pages change", "timeline_impact": "One day",
            "assumes": ["the rule holds"], "blocks": [], "decided_at": None, "decision": None, "decided_by": None}
    return {**base, **over}


class Report(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        (self.dir / "root" / "a").mkdir(parents=True)
        (self.dir / "root" / "a" / "status.log").write_text(STATUS_A)
        self.gate = self.dir / "root" / "coordinator" / "batch-1" / "gate.md"
        self.gate.parent.mkdir(parents=True)
        (self.dir / "STATE.md").write_text(STATE)
        self.notes = self.dir / "notes.json"
        self.decisions([])

    def decisions(self, rows: list[dict]) -> None:
        (self.dir / "register.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))

    def stamp(self, path: Path, text: str, when: str) -> None:
        path.write_text(text)
        shell = subprocess.run(["date", "-d", when, "+%s"], capture_output=True, text=True, check=True,
                               env={**os.environ, "TZ": "America/New_York"})
        os.utime(path, (int(shell.stdout), int(shell.stdout)))

    def run_tool(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPT), *args, "--notes", str(self.notes), "--now", NOW],
                              capture_output=True, text=True, env={**os.environ, "KIT_TZ": "America/New_York"})

    def draft(self, *more: str) -> dict:
        run = self.run_tool("draft", "--kind", "evening", "--since", "2026-03-05 07:00", "--register", str(self.dir / "register.jsonl"),
                            "--state", str(self.dir / "STATE.md"), "--lane-root", str(self.dir / "root"), *more)
        self.assertEqual(0, run.returncode, run.stderr)
        return json.loads(self.notes.read_text())

    def fill(self, notes: dict, **over: object) -> None:
        notes.update(summary=["All <strong>good</strong>."], news=["One result."],
                     lanes={"a": {"state": "Working", "work": "Fix 1"}, "b": {"state": "Idle", "work": "Waits for the gate"}},
                     settled={}, calls={}, decisions={})
        notes.update(over)
        self.notes.write_text(json.dumps(notes))

    def page(self) -> str:
        run = self.run_tool("build", "--out", str(self.dir / "out"))
        self.assertEqual(0, run.returncode, run.stderr)
        return (self.dir / "out" / "index.html").read_text()

    def refused(self, *args: str) -> str:
        run = self.run_tool(*args)
        self.assertEqual(2, run.returncode, run.stdout)
        self.assertEqual(1, len(run.stderr.strip().splitlines()), run.stderr)
        return run.stderr

    def test_a_corrected_close_counts_once_and_old_ones_not_at_all(self) -> None:
        self.fill(self.draft())
        self.assertIn("<b>2</b><span>lane closes: 1 done, 1 on hold</span>", self.page())

    def test_counts_are_read_again_at_build(self) -> None:
        self.fill(self.draft())
        self.assertIn("<b>0</b><span>full gates</span>", self.page())
        self.stamp(self.gate, GATE, "2026-03-05 17:30")
        page = self.page()
        self.assertIn("<b>1</b><span>full gate, all green</span>", page)
        self.assertIn("5:30 PM: 12 modules, 0 failed, 1,345 tests, 2 skipped, exit 0", page)

    def test_a_red_gate_is_not_called_green_and_a_running_one_is_not_counted(self) -> None:
        self.fill(self.draft())
        self.stamp(self.gate, GATE.replace("exit 0;", "exit 1;").replace("0 failed", "3 failed"), "2026-03-05 17:30")
        self.assertIn("full gate, 1 with failures", self.page())
        self.stamp(self.gate, GATE.replace("DONE exit=0\n", ""), "2026-03-05 17:30")
        self.assertIn("<b>0</b><span>full gates</span>", self.page())

    def test_an_unfilled_field_stops_the_build_and_is_named(self) -> None:
        self.draft()
        error = self.refused("build", "--out", str(self.dir / "out"))
        for field in ("summary.0", "news.0", "lanes.a.state"):
            self.assertIn(field, error)
        self.assertFalse((self.dir / "out").exists())

    def test_an_edited_note_is_never_overwritten(self) -> None:
        again = ("draft", "--kind", "evening", "--since", "2026-03-05 07:00", "--register", str(self.dir / "register.jsonl"),
                 "--state", str(self.dir / "STATE.md"), "--lane-root", str(self.dir / "root"))
        self.draft()
        self.draft()      # untouched: a second draft may replace it
        self.fill(self.draft())
        before = self.notes.read_text()
        self.assertIn("has been edited; nothing was written", self.refused(*again))
        self.assertEqual(before, self.notes.read_text())

    def test_an_open_decision_has_every_part_and_the_blocking_one_is_first(self) -> None:
        self.decisions([decision("D-1", answer_by="2026-03-05T20:00"), decision("D-2", blocks=["FIX-9 joining the batch"])])
        self.fill(self.draft(), links={"D-2": "https://example.test/two"})
        page = self.page()
        self.assertIn("reply “D-2 B, D-1 B”", page)
        self.assertLess(page.index("<strong>D-2</strong> (answer by"), page.index("<strong>D-1</strong> (answer by"))
        for part in ("A.</strong> hide &lt;it&gt;", "Pro: safer", "Con: one slice", "Product:</strong> Pages change",
                     "Timeline:</strong> One day", "Assumes:</strong> the rule holds", "Blocks:</strong> FIX-9 joining the batch",
                     "Answer by 8:00 PM today. With no answer, it holds.", "Reply: D-1 B", 'href="https://example.test/two"'):
            self.assertIn(part, page)

    def test_a_card_can_be_put_in_plain_words_but_its_letters_and_reply_cannot_change(self) -> None:
        self.decisions([decision("D-1")])
        words = self.draft()["decisions"]["D-1"]
        self.assertTrue(words["title"].startswith("TODO"))
        words.update(title="Hide the path?", recommendation="I recommend B, because nothing leaks.", options=["A: hide the path", "B: leave the path"])
        self.fill(self.draft(), decisions={"D-1": words})
        page = self.page()
        self.assertIn("D-1: Hide the path?", page)
        self.assertIn("B.</strong> leave the path", page)
        self.assertNotIn("Title of D-1", page)
        self.assertIn("Reply: D-1 B", page)
        words["options"].reverse()
        self.fill(json.loads(self.notes.read_text()), decisions={"D-1": words})
        self.assertIn("decisions.D-1.options", self.refused("build", "--out", str(self.dir / "out")))

    def test_owner_answers_and_coordinator_calls_are_drafted_apart(self) -> None:
        done = {"status": "decided", "decided_at": "2026-03-05T12:00", "decision": "A"}
        self.decisions([decision("D-1", decided_by="owner", **done), decision("D-2", decided_by="coordinator", **done),
                        decision("D-3", decided_by="owner", **{**done, "status": "withdrawn"}),
                        decision("D-4", decided_by="owner", **{**done, "decided_at": "2026-03-04T12:00"})])
        notes = self.draft()
        self.assertEqual(["D-1"], list(notes["settled"]))
        self.assertEqual(["D-2"], list(notes["calls"]))

    def test_an_applied_default_is_always_shown(self) -> None:
        self.decisions([decision("D-1", status="expired-default", decided_at="2026-03-05T12:00", decided_by="default")])
        self.fill(self.draft())
        self.assertIn("Title of D-1 (default applied; you may reverse it)", self.page())

    def spec(self, folder: str, text: str) -> Path:
        base = self.dir / folder
        base.mkdir()
        for name in ("before.png", "after.png"):
            (base / name).write_bytes(folder.encode() + name.encode())
        section = {"id": "c1", "heading": "The button", "words": [{"label": "Button", "removed": "Old", "added": "New"}],
                   "figures": [{"caption": "BEFORE", "phone": "before.png"},
                               {"caption": "AFTER", "phone": "after.png", "outlines": [{"change": 1, "left": 5, "top": 6, "width": 20, "height": 8}]}]}
        (base / "spec.json").write_text(json.dumps({"title": "T", "search": "S", "ask": "A", "changes": [{"tag": "Words", "text": text, "section": "c1"},
                                        {"tag": "Words", "text": "A second change", "section": "c2"}], "sections": [section, {"id": "c2", "heading": "The note"}]}))
        return base / "spec.json"

    def test_a_change_page_shows_its_marked_pictures_and_its_reply(self) -> None:
        entries = [{"slice": f"FIX-{n}", "what": "New words", "link": "https://example.test/p", "spec": str(self.spec(f"p{n}", f"Change of {n}"))} for n in (1, 2)]
        self.fill(self.draft(), pages=entries)
        page = self.page()
        self.assertIn("reply “approve FIX-1, approve FIX-2”", page)
        for part in ("Change of 1", "<del>Old</del> <ins>New</ins>", 'src="shots/FIX-1-before.png"', 'src="shots/FIX-2-after.png"',
                     'class="box" style="left:5%;top:6%;width:20%;height:8%"', "Reply: approve FIX-1", 'href="https://example.test/p"'):
            self.assertIn(part, page)
        shots = self.dir / "out" / "shots"      # both pages have a before.png; each keeps its own
        self.assertEqual([b"p1before.png", b"p2before.png"], [(shots / f"FIX-{n}-before.png").read_bytes() for n in (1, 2)])
        self.fill(self.draft_again(), pages=[{**entries[0], "sections": ["c2"]}])
        page = self.page()
        self.assertIn('<li value="2">A second change</li>', page)
        self.assertNotIn("Change of 1", page)
        self.assertEqual([], list(shots.glob("*")))      # no picture of the earlier build is left to be sent

    def draft_again(self) -> dict:
        return json.loads(self.notes.read_text())

    def test_a_change_page_without_pictures_must_say_why(self) -> None:
        entry = {"slice": "FIX-1", "what": "New words"}
        self.fill(self.draft(), pages=[entry])
        self.assertIn("pages FIX-1: name its change page's SPEC.json", self.refused("build", "--out", str(self.dir / "out")))
        self.fill(self.draft_again(), pages=[{**entry, "no_pictures": "terminal text only"}])
        self.assertIn("No pictures: terminal text only", self.page())
        path = self.spec("gone", "Change")
        (path.parent / "after.png").unlink()
        self.fill(self.draft_again(), pages=[{**entry, "spec": str(path)}])
        self.assertIn("picture not found: after.png", self.refused("build", "--out", str(self.dir / "out")))

    def test_every_lane_in_the_state_file_must_be_described(self) -> None:
        notes = self.draft()
        self.assertEqual(["a", "b"], list(notes["lanes"]))      # the retired lane and the other table are left out
        self.fill(notes, lanes={"a": {"state": "Working", "work": "Fix 1"}})
        self.assertIn("lists b but the notes do not", self.refused("build", "--out", str(self.dir / "out")))
        self.fill(notes, lanes={"a, b": {"state": "Idle", "work": "Wait"}})
        self.assertIn("a, b", self.page())

    def test_one_state_row_may_name_several_lanes(self) -> None:
        (self.dir / "STATE.md").write_text(STATE.replace("| b | IDLE", "| b, c | IDLE"))
        notes = self.draft()
        self.fill(notes, lanes={"a": {"state": "Working", "work": "Fix 1"}, "b": {"state": "Waiting", "work": "-"}})
        self.assertIn("lists c but", self.refused("build", "--out", str(self.dir / "out")))
        self.fill(notes, lanes={"a": {"state": "Working", "work": "Fix 1"}, "b, c": {"state": "Waiting", "work": "-"}})
        self.assertIn("b, c", self.page())

    def test_merges_come_from_the_history_of_the_main_branch(self) -> None:
        repo = self.dir / "product"
        env = {**os.environ, "TZ": "America/New_York", "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.test",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.test"}

        def git(*words: str, when: str = "2026-03-05T12:00:00") -> None:
            subprocess.run(["git", "-C", str(repo), *words], check=True, capture_output=True, env={**env, "GIT_COMMITTER_DATE": when})
        repo.mkdir()
        git("init", "-q", "-b", "main")
        git("commit", "-q", "--allow-empty", "-m", "one")
        git("switch", "-q", "-c", "batch/1")
        git("commit", "-q", "--allow-empty", "-m", "two")
        git("switch", "-q", "main")
        git("merge", "-q", "--ff-only", "batch/1")
        self.fill(self.draft("--repo", str(repo)))
        self.assertIn("<b>1</b><span>merge to main</span>", self.page())

    def test_a_bad_source_is_one_line(self) -> None:
        self.fill(self.draft())
        (self.dir / "register.jsonl").unlink()
        self.assertIn("register.jsonl", self.refused("build", "--out", str(self.dir / "out")))


if __name__ == "__main__":
    unittest.main()
