"""Packaging and dependency checks for public writing workflows."""
import subprocess
import tempfile
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]
EXPLICIT = ("brand-voice", "article-writing", "content-engine")


class Marketing(unittest.TestCase):
    def test_explicit_entries_share_one_reference(self):
        for name in (*EXPLICIT, "bio-writer"):
            with self.subTest(name=name):
                entry = KIT / "skills" / name / "SKILL.md"
                self.assertTrue(entry.is_file(), name)
                body = entry.read_text()
                header = body.split("---", 2)[1].splitlines()
                self.assertIn("name: " + name, header)
                self.assertEqual("disable-model-invocation: true" in header, name in EXPLICIT)
                link = "VOICE.md" if name == "brand-voice" else "../brand-voice/VOICE.md"
                self.assertIn("](" + link + ")", body)
                self.assertTrue((entry.parent / link).samefile(KIT / "skills/brand-voice/VOICE.md"))
                for old in ("~/", "positioning-filter", "personalize", "x-api", "crosspost"):
                    self.assertNotIn(old, body)

    def test_public_goal_exits_before_general_discovery(self):
        goal = (KIT / "skills/claude-goal/SKILL.md").read_text()
        first = goal.split("## The philosophy", 1)[0]
        self.assertIn("](../brand-voice/VOICE.md)", first)
        self.assertIn("return immediately", first)
        self.assertIn("draft only", first)
        self.assertNotIn("~/.claude/brand-profile.md", goal)

    def test_shared_guidance_and_template(self):
        voice = KIT / "skills/brand-voice/VOICE.md"
        self.assertTrue(voice.is_file())
        self.assertIn("](../research/EVIDENCE.md)", voice.read_text())
        self.assertTrue((voice.parent / "../research/EVIDENCE.md").is_file())
        self.assertIn("docs/templates/brand-voice.md", voice.read_text())
        self.assertTrue((KIT / "templates/packets/brand-voice.md").is_file())

    def test_marketing_installs(self):
        for mode in ("product", "planning"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp)
                cmd = ["bash", KIT / "install_kit.sh", mode, target, "--tools", "local"]
                subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
                skills = target / ".agents/skills"
                refs = ["brand-voice/VOICE.md", "research/EVIDENCE.md", "bio-writer/SKILL.md"]
                for rel in refs + [f"{n}/SKILL.md" for n in EXPLICIT]:
                    self.assertTrue((skills / rel).is_file(), rel)
                    self.assertEqual((skills / rel).read_bytes(), (KIT / "skills" / rel).read_bytes())
                template = target / "docs/templates/brand-voice.md"
                self.assertEqual(template.read_bytes(), (KIT / "templates/packets/brand-voice.md").read_bytes())
                self.assertFalse((target / ".claude").exists())
                profile = target / "docs/brand/voice.md"
                profile.parent.mkdir(exist_ok=True)
                self.assertFalse(profile.exists())
                profile.write_text("project voice")
                template.write_text("custom template")
                ref = skills / "brand-voice/VOICE.md"
                ref.write_text("local edit")
                subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
                self.assertEqual(ref.read_text(), "local edit")
                subprocess.run(cmd + ["--update-tools"], check=True, stdout=subprocess.DEVNULL)
                self.assertEqual(ref.read_bytes(), (KIT / "skills/brand-voice/VOICE.md").read_bytes())
                self.assertEqual(template.read_text(), "custom template")
                self.assertEqual(profile.read_text(), "project voice")
