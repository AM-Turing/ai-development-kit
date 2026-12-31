"""Exercise the shipped Bash installer against disposable source and target trees."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]
MODES = ("product", "planning")


def contents(root):
    return {
        path.relative_to(root): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file()
    }


class Installer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.kit = self.root / "source kit"
        self.kit.mkdir()
        for name in ("scripts", "skills", "templates", "adapters", "docs"):
            shutil.copytree(
                KIT / name,
                self.kit / name,
                ignore=shutil.ignore_patterns(
                    "__pycache__",
                    ".git",
                    "node_modules",
                    ".venv",
                    ".pytest_cache",
                    ".ruff_cache",
                ),
            )
        shutil.copy(KIT / "install_kit.sh", self.kit)
        self.scratch = self.root / "scratch"
        self.scratch.mkdir()

    def install(self, mode, *flags, fail=False, **env):
        target = self.root / mode
        target.mkdir(exist_ok=True)
        result = subprocess.run(
            [
                "bash",
                self.kit / "install_kit.sh",
                mode,
                target,
                "--tools",
                "claude,codex,gemini,local",
                *flags,
            ],
            env={**os.environ, "TMPDIR": str(self.scratch), **env},
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(list(self.scratch.iterdir()), [])
        if fail:
            self.assertNotEqual(result.returncode, 0, result.stdout[-200:])
        else:
            self.assertEqual(result.returncode, 0, result.stderr)
        return result

    def test_partial_enumeration_aborts_before_writes(self):
        # Fail only the final packet listing, after emitting a valid partial list.
        for tool in ("find", "sort"):
            stub = self.root / tool
            real = shutil.which(tool)
            stub.write_text(
                "#!/bin/bash\n"
                + (
                    "input=$1\n"
                    if tool == "find"
                    else 'cat > "$TMPDIR/input"\ninput=$(tr "\\0" "\\n" < "$TMPDIR/input" | head -1)\n'
                    'exec 0< "$TMPDIR/input"\nrm "$TMPDIR/input"\n'
                )
                + f'"{real}" "$@"\n'
                + 'case "$input" in */packets|*/packets/*) exit 13 ;; esac\n'
            )
            stub.chmod(0o755)
            for mode in MODES:
                for flags in [(), ("--dry-run",), ("--update-tools",)]:
                    with self.subTest(tool=tool, mode=mode, flags=flags):
                        target = self.root / mode
                        target.mkdir(exist_ok=True)
                        (target / "AGENTS.md").write_text("owner")
                        result = self.install(
                            mode,
                            *flags,
                            fail=True,
                            PATH=str(self.root) + os.pathsep + os.environ["PATH"],
                        )
                        self.assertIn("packets", result.stderr)
                        self.assertEqual(list(target.iterdir()), [target / "AGENTS.md"])
                        self.assertNotIn("would copy", result.stdout)
            stub.unlink()

    def test_unavailable_temp_storage_and_copy_error(self):
        for mode in MODES:
            target = self.root / mode
            self.install(mode, fail=True, TMPDIR=str(self.root / "missing"))
            self.assertEqual(list(target.iterdir()), [])
            (target / "tools").write_text("owner")
            self.install(mode, fail=True)
            self.assertEqual((target / "tools").read_text(), "owner")

    def test_payload_and_refresh(self):
        for src in ("scripts", "skills/teach"):
            for name in (
                "build/ok.md",
                "dist/space here",
                "node_modules.md",
                "a\nb",
                ".example",
            ):
                path = self.kit / src / name
                path.parent.mkdir(exist_ok=True)
                path.write_text("keep")
        # Template resources retain their existing inclusion rules.
        resource = self.kit / "templates/packets/node_modules/example.md"
        resource.parent.mkdir()
        resource.write_text("template")
        expected = {
            dst: contents(self.kit / src)
            for src, dst in (
                ("scripts", "tools"),
                ("skills", ".agents/skills"),
                ("templates/packets", "docs/templates"),
            )
        }
        for src in ("scripts", "skills/teach"):
            (self.kit / src / ".git").write_text("gitdir: private location")
            for name in (
                ".git",
                "node_modules",
                ".venv",
                ".ruff_cache",
                ".pytest_cache",
                "__pycache__",
            ):
                path = self.kit / src / "nested" / name / "unwanted"
                path.parent.mkdir(parents=True)
                path.write_text("exclude")
        for mode in MODES:
            with self.subTest(mode=mode):
                target = self.root / mode
                dry = self.install(mode, "--dry-run")
                self.assertNotIn("unwanted", dry.stdout)
                self.assertEqual(list(target.iterdir()), [])
                self.install(mode)
                for dst, files in expected.items():
                    self.assertEqual(contents(target / dst), files)
                self.assertEqual(
                    (target / ".claude/skills").resolve(), target / ".agents/skills"
                )
                self.assertFalse(list(target.rglob("skill_value.py")))
                stale = target / "tools/node_modules/local"
                stale.parent.mkdir()
                stale.write_text("local")
                managed = [
                    target / "tools/skill_inventory.py",
                    target / ".agents/skills/teach/SKILL.md",
                ]
                owned = [
                    target / "docs/templates/finding.md",
                    target / "docs/agents/domain.md",
                    target / "CLAUDE.md",
                    target / "tools/custom",
                    stale,
                ]
                for path in managed + owned:
                    path.write_text("local")
                (target / "AGENTS.md").write_text("owner")
                before = contents(target)
                self.install(mode)
                self.install(mode, "--update-tools", "--link-agent-docs", "--dry-run")
                self.assertEqual(contents(target), before)
                for _ in range(2):
                    self.install(mode, "--update-tools", "--link-agent-docs")
                    for path in owned:
                        self.assertEqual(path.read_text(), "local")
                    for dst in ("tools", ".agents/skills"):
                        for rel, body in expected[dst].items():
                            self.assertEqual((target / dst / rel).read_bytes(), body)
                    rules = (target / "AGENTS.md").read_text()
                    self.assertTrue(rules.startswith("owner"))
                    self.assertEqual(rules.count("<!-- kit:agent-docs -->"), 1)
                    self.assertFalse(list(target.rglob("unwanted")))
                    self.assertFalse(list(target.rglob("skill_value.py")))

    def test_coordinate_spec_and_its_helpers_arrive_and_follow_the_update_rules(self):
        skill = ".agents/skills/coordinate-spec"
        files = (
            f"{skill}/SKILL.md",
            f"{skill}/agents/openai.yaml",
            "tools/ticket_graph.py",
            "tools/ticket_evidence.py",
            "tools/brief_check.py",
        )
        for mode in MODES:
            with self.subTest(mode=mode):
                target = self.root / mode
                self.install(mode, "--dry-run")
                self.assertEqual(list(target.iterdir()), [])
                self.install(mode)
                for rel in files:
                    source = rel.replace(".agents/skills", "skills").replace("tools/", "scripts/")
                    self.assertEqual((target / rel).read_bytes(), (self.kit / source).read_bytes())
                helper = subprocess.run(
                    ["python3", target / "tools/ticket_graph.py", "--help"],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(helper.returncode, 0, helper.stderr)
                for rel in (files[0], files[2]):
                    (target / rel).write_text("my edit")
                edited = contents(target)
                self.install(mode)
                self.assertEqual(contents(target), edited)  # an ordinary rerun keeps the edit
                self.install(mode, "--update-tools", "--dry-run")
                self.assertEqual(contents(target), edited)
                self.install(mode, "--update-tools")  # the kit owns these two folders
                for rel in files:
                    self.assertNotEqual((target / rel).read_text(errors="replace"), "my edit")
