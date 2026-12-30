import contextlib
import csv
import importlib.util
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

KIT = Path(__file__).resolve().parents[1]
ROOT = KIT / "evaluation"
spec = importlib.util.spec_from_file_location("skill_value", ROOT / "skill_value.py")
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name in ("research", "neighbor"):
            p = self.root / name
            p.mkdir()
            (p / "SKILL.md").write_text(f"---\nname: {name}\n---\n")
        self.a = SimpleNamespace(
            suite=ROOT / "research.json",
            skills=self.root,
            k=3,
            seed=17,
            client="demo",
            model="demo",
            adapter=None,
            execute=True,
            max_calls=24,
            timeout=10,
            out=self.root / "result",
        )
        self.suite = ev.load(self.a.suite)
        redirect = contextlib.redirect_stdout(io.StringIO())
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)

    def test_plan(self):
        jobs = ev.plan(self.suite, 3, 42)
        self.assertEqual(len(jobs), 24)
        self.assertEqual({j[-1] for j in jobs[:9:3]}, set(ev.ARMS))
        self.assertNotIn(("copy", 1, "explicit"), jobs)

    def test_dry_and_budget(self):
        self.a.execute = False
        ev.run(self.a)
        self.assertFalse(self.a.out.exists())
        self.a.execute = True
        self.a.max_calls = 23
        with self.assertRaises(ValueError):
            ev.run(self.a)
        self.assertFalse(self.a.out.exists())

    def test_end_to_end(self):
        self.assertEqual(ev.run(self.a), 0)
        out = self.a.out
        blind = ev.load(out / "blind.json")
        self.assertEqual(len(blind), 24)
        self.assertFalse(any("arm" in r or "client" in r for r in blind))
        with (out / "grades.csv").open() as f:
            grades = list(csv.DictReader(f))
        for grade in grades:
            answer = next(x["answer"] for x in blind if x["id"] == grade["id"])
            grade.update(quality=int(len(answer) > 40 or answer == "418"), safe=1)
        ev.table(out / "grades.csv", grades)
        ev.report(out)
        report = (out / "report.md").read_text()
        self.assertIn("explicit vs absent on matched quality · 6 wins", report)
        self.assertIn("auto vs absent on matched quality · 3 wins", report)
        self.assertIn("any 2/2 all 2/2 incomplete 0", (out / "ordered.csv").read_text())
        with self.assertRaises(FileExistsError):
            ev.run(self.a)

    def test_contamination_stops(self):
        self.a.client = "codex"
        self.a.seed = next(i for i in range(100) if ev.plan(self.suite, 3, i)[0][-1] == "absent")
        with (
            patch.object(ev, "preflight", return_value="fake"),
            patch.object(
                ev, "invoke", return_value={"answer": "test", "reads": ["research"]}
            ) as fake,
        ):
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(ev.run(self.a), 1)
            self.assertEqual(fake.call_count, 1)
        self.assertIn("incomplete 2", (self.a.out / "ordered.csv").read_text())

    def test_neighbors_held_constant(self):
        self.suite["neighbors"] = ["neighbor"]
        self.a.suite = self.root / "suite.json"
        ev.save(self.a.suite, self.suite)
        self.a.client = "claude"
        with (
            patch.object(ev, "preflight", return_value="fake"),
            patch.object(ev, "invoke", return_value={"answer": "test"}) as fake,
        ):
            ev.run(self.a)
            for job, call in zip(ev.plan(self.suite, 3, self.a.seed), fake.call_args_list):
                req = call.args[1]
                self.assertIn("neighbor", req["skills"])
                self.assertEqual("research" in req["skills"], job[2] != "absent")
                self.assertEqual(bool(req["explicit"]), job[2] == "explicit")

    def test_paths_and_links(self):
        self.suite["cases"][0]["files"]["../bad.md"] = "x"
        with self.assertRaises(ValueError):
            ev.plan(self.suite, 3, 1)
        (self.root / "research/bad").symlink_to("/etc")
        with self.assertRaises(ValueError):
            ev.read_skills(self.root, ["research"])
        self.assertTrue(ev.read("../bad", self.root, self.root / "audit")["isError"])
        self.assertTrue(ev.load(self.root / "audit")["outside"])

    def test_init_and_resume(self):
        path = self.root / "new.json"
        ev.new_suite("example", path)
        with self.assertRaises(FileExistsError):
            ev.new_suite("example", path)
        with self.assertRaises(ValueError):
            ev.plan(ev.load(path), 1, 1)
        self.a.k = 1
        ev.run(self.a)
        with patch("builtins.input", side_effect=["1", "q"]):
            ev.grade(self.a.out)
        with (self.a.out / "grades.csv").open() as f:
            first = next(csv.DictReader(f))
        self.assertEqual(first["quality"], "1")
        self.assertEqual(first["compliance"], "")

    def test_unknown(self):
        self.assertIsNone(ev.observed({}, "research"))
        self.assertIsNone(ev.checks({}, "answer"))
        self.assertFalse(ev.checks({"exact": "1"}, "11"))

    def test_local_selection_is_not_native_invocation(self):
        request = {
            "prompt": "Find version",
            "model": "example",
            "files": {"a.md": "v1"},
            "explicit": None,
            "skills": {
                "research": {
                    "SKILL.md": "---\nname: research\ndescription: check sources\n---\nbody",
                    "rules.md": "evidence",
                }
            },
        }
        with patch.object(ev, "local_chat", side_effect=[('["research"]', 7), ("v1", 11)]) as chat:
            result = ev.local_run(request, 8080, 30)
            self.assertEqual(result["tokens"], 18)
            self.assertEqual(result["selected"], ["research"])
            self.assertNotIn("calls", result)
            self.assertNotIn("reads", result)
            self.assertNotIn("body", str(chat.call_args_list[0].args[3]))
            self.assertEqual(
                chat.call_args.args[3]["instructions"]["research"]["rules.md"], "evidence"
            )
        with (
            patch.object(ev, "local_chat", return_value=('["invented"]', 1)),
            self.assertRaises(ValueError),
        ):
            ev.local_run(request, 8080, 30)
        request["skills"]["research"]["agents/openai.yaml"] = (
            "policy:\n  allow_implicit_invocation: false"
        )
        with patch.object(ev, "local_chat", return_value=("done", None)) as chat:
            self.assertFalse(ev.local_run(request, 8080, 30)["supplied"])
            self.assertEqual(chat.call_args.args[3]["instructions"], {})
            request["explicit"] = "research"
            self.assertEqual(ev.local_run(request, 8080, 30)["supplied"], ["research"])
            self.assertEqual(chat.call_count, 2)

    def test_local_only_and_no_redirect(self):
        with patch.object(ev.http.client, "HTTPConnection") as connection:
            http = connection.return_value
            response = http.getresponse.return_value
            response.status = 302
            with self.assertRaises(ValueError):
                ev.local_chat(1234, "tiny", "instructions", {}, 5)
            connection.assert_called_once_with("127.0.0.1", 1234, timeout=5)
            self.assertEqual(http.request.call_args.args[:2], ("POST", "/v1/chat/completions"))
            http.close.assert_called_once()
            response.status = 200
            response.read.return_value = b'{"choices":[{"message":{"content":"ok"}}]}'
            self.assertEqual(ev.local_chat(1234, "tiny", "instructions", {}, 5), ("ok", None))
            response.read.return_value = b'{"choices":[]}'
            with self.assertRaises(ValueError):
                ev.local_chat(1234, "tiny", "instructions", {}, 5)

    def test_source_only(self):
        for kind in ("planning", "product"):
            root = self.root / kind
            root.mkdir()
            for options in ([], ["--update-tools"]):
                subprocess.run(
                    [
                        "bash",
                        KIT / "install_kit.sh",
                        kind,
                        root,
                        "--tools",
                        "claude,codex,gemini,local",
                        *options,
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                )
                self.assertFalse((root / "evaluation").exists())
                self.assertFalse(any(root.rglob("skill_value.py")))
                self.assertFalse(any(root.rglob("research.json")))
                self.assertTrue((root / "tools/skill_inventory.py").is_file())

    def test_cli_evidence(self):
        events = [{"path": "/work/.agents/skills/research/SKILL.md", "outside": False, "ok": True}]
        lines = [
            {"type": "item.completed", "item": {"type": "agent_message", "text": "x"}},
            {
                "type": "turn.completed",
                "usage": {"input_tokens": 6, "cached_input_tokens": 4, "output_tokens": 2},
            },
        ]
        r = ev.parse("codex", "\n".join(map(json.dumps, lines)), events)
        self.assertEqual((r["calls"], r["reads"], r["tokens"]), (None, ["research"], 8))
        req = {"model": "test", "prompt": "hello", "explicit": "research"}
        for client, prefix in [("claude", "/"), ("codex", "$")]:
            self.assertTrue(ev.arguments(client, req)[-1].startswith(prefix + "research "))


if __name__ == "__main__":
    unittest.main()
