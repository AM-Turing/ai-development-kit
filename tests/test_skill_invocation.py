"""Check the kit's declared routes, including the examples in the README gallery."""
import re
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]


def explicit(name):
    entry = KIT / "skills" / name / "SKILL.md"
    header = entry.read_text(encoding="utf-8").split("---", 2)[1]
    return "disable-model-invocation: true" in header.splitlines()


class Invocation(unittest.TestCase):
    def test_deliberate_requests(self):
        for name in ("after-action", "bio-writer", "claude-goal", "writing-skills"):
            with self.subTest(name=name):
                self.assertTrue(explicit(name))

    def test_shared_workflows_stay_discoverable(self):
        for name in (
            "codebase-design", "domain-modeling", "grilling", "prototype", "research",
            "writing-for-agents", "start-slice", "test-driven-development", "run-tests",
            "judge-failures", "systematic-debugging", "verification-before-completion",
            "requesting-code-review", "outside-review", "receiving-code-review",
            "coord-restart", "decisions", "slice-brief", "owner-pages", "owner-report", "join-branches",
            "validate-close", "merge-batch", "manage-worktrees",
        ):
            with self.subTest(name=name):
                self.assertFalse(explicit(name))

    def test_workflow_labels_follow_frontmatter(self):
        examples = set()
        for guide in (KIT / "docs/readme/workflows").glob("*.md"):
            for line in guide.read_text(encoding="utf-8").splitlines():
                link = re.match(r"^\[`([\w-]+)`\]\(.*?/SKILL\.md\)", line)
                if link:
                    name = link.group(1)
                    examples.add(name)
                    with self.subTest(guide=guide.name, name=name):
                        self.assertEqual("**Explicit**" in line, explicit(name))
        self.assertTrue(examples)
        kit = {entry.parent.name for entry in (KIT / "skills").glob("*/SKILL.md")}
        self.assertEqual(kit, examples, "Give every skill an entry in docs/readme/workflows")

    def test_readme_lists_every_skill_once(self):
        section = (KIT / "README.md").read_text(encoding="utf-8").split("| Kind | Skills |", 1)[1]
        listed = []
        for line in section.splitlines()[2:]:
            if not line.startswith("|"):
                break
            listed += re.findall(r"`([\w-]+)`", line)
        self.assertEqual(sorted(listed), sorted(entry.parent.name for entry in (KIT / "skills").glob("*/SKILL.md")))

    def test_codex_and_claude_agree_in_source_and_both_installs(self):
        import subprocess
        import tempfile

        def check(root):
            for entry in (KIT / "skills").glob("*/SKILL.md"):
                name = entry.parent.name
                with self.subTest(root=root, name=name):
                    config = root / name / "agents/openai.yaml"
                    if explicit(name):
                        self.assertTrue(config.is_file(), str(config))
                        self.assertEqual(config.read_text().splitlines(), [
                            "policy:", "  allow_implicit_invocation: false",
                        ])
                    elif config.is_file():
                        self.assertNotIn("allow_implicit_invocation: false", config.read_text())

        check(KIT / "skills")
        for mode in ("product", "planning"):
            with tempfile.TemporaryDirectory() as tmp:
                subprocess.run(["bash", KIT / "install_kit.sh", mode, tmp,
                                "--tools", "claude,codex"], check=True, stdout=subprocess.DEVNULL)
                skills = Path(tmp) / ".agents/skills"
                self.assertTrue((Path(tmp) / ".claude/skills").samefile(skills))
                check(skills)
