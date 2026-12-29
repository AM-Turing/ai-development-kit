"""Exercise the local inventory without network, installed agents or Git history."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]
TOOL = KIT / "scripts/skill_inventory.py"


class Inventory(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        self.root = self.repo / "skills"
        self.root.mkdir()

    def skill(self, folder, name=None, desc=None, body=""):
        entry = self.root / folder / "SKILL.md"
        entry.parent.mkdir()
        entry.write_text(f"---\nname: {name or folder}\ndescription: {desc or folder}\n---\n{body}")
        return entry

    def scan(self, expected=0, root=None, tool=TOOL):
        result = subprocess.run([sys.executable, tool, root or self.root],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, expected, result.stderr + result.stdout)
        return result.stdout + result.stderr

    def test_untracked_and_read_only(self):
        subprocess.run(["git", "init", "-q", self.repo], check=True)
        self.skill("new", body="[notes](notes.md#section) [web](https://example.org/x.md)")
        (self.root / "new/notes.md").write_text("notes")
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.assertIn("new", self.scan())
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})

    def test_missing_link_and_entry(self):
        self.skill("one", body="[missing](absent.md)")
        (self.root / "two").mkdir()
        report = self.scan(1)
        self.assertIn("absent.md", report)
        self.assertIn("two/SKILL.md", report)

    def test_name_collision_and_duplicate_trigger(self):
        self.skill("one", desc="Same trigger")
        self.skill("two", name="one", desc='"same  trigger"')
        report = self.scan(1)
        for issue in ("directory mismatch", "duplicate name", "same description"):
            self.assertIn(issue, report)

    def test_empty_or_missing(self):
        self.scan(1)
        self.scan(2, self.repo / "nonexistent")

    def test_links_cannot_escape(self):
        outside = self.repo / "outside.md"
        outside.write_text("private")
        entry = self.skill("one", body="[escape](../../outside.md) [alias](alias.md)")
        (entry.parent / "alias.md").symlink_to(outside)
        self.assertEqual(self.scan(1).count("outside root"), 2)

    def test_malformed_and_linked_entries(self):
        entry = self.skill("broken")
        entry.write_text("no header")
        (self.root / "alias").symlink_to(entry.parent)
        report = self.scan(1)
        self.assertIn("frontmatter", report)
        self.assertIn("symlink", report)

    def test_kit_and_installations(self):
        names = {p.parent.name for p in (KIT / "skills").glob("*/SKILL.md")}
        self.assertIn("writing-skills", names)
        self.scan(root=KIT / "skills")
        for mode in ("product", "planning"):
            with self.subTest(mode=mode):
                target = self.repo / mode
                target.mkdir()
                command = ["bash", KIT / "install_kit.sh", mode, target]
                subprocess.run(command, check=True, stdout=subprocess.DEVNULL)
                root = target / ".agents/skills"
                tool = target / "tools/skill_inventory.py"
                report = self.scan(root=root, tool=tool)
                self.assertIn(f"{len(names)} skills", report)
                self.assertEqual(report, self.scan(root=target / ".claude/skills", tool=tool))
                self.assertEqual(names, {p.parent.name for p in root.glob("*/SKILL.md")})
                self.assertTrue((root / "writing-skills/EVALUATION.md").is_file())
                packet = target / "docs/templates/task.md"
                self.assertLess(len(packet.read_text().splitlines()), 40)
                self.assertIn("manifests", packet.read_text())
                packet.write_text("custom")
                tool.write_text("old")
                subprocess.run(command + ["--update-tools"], check=True, stdout=subprocess.DEVNULL)
                self.assertEqual(packet.read_text(), "custom")
                self.assertEqual(report, self.scan(root=root, tool=tool))
