#!/usr/bin/env python3
"""Tests for scripts/affected_tests.sh import matching. Standard library only.

Run:  python3 -m unittest tests/test_affected_tests.py -v
Every test builds a scratch repository under TMPDIR; nothing here touches a real repository.
The fixture changes two modules (CHANGED), leaves a third alone, and writes each import form
for each changed module (MOD stands for the module name), so the match must follow the diff.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "affected_tests.sh"
ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}

CHANGED = ["retry_start", "relay_stop"]
UNCHANGED = "idle_mod"

# Test file name stem -> source with MOD for the module name. Stems never contain a module name.
SHOULD_MATCH = {
    "import_dotted": "import mypkg.MOD\n",
    "from_single": "from mypkg import MOD\n",
    "from_list_last": "from mypkg import a, MOD\n",
    "from_list_first": "from mypkg import MOD, b\n",
    "from_paren": "from mypkg import (\n    a,\n    MOD,\n)\n",
    "from_paren_nocomma": "from mypkg import (\n    a,\n    MOD\n)\n",
    "from_paren_oneline": "from mypkg import (a, MOD)\n",
    "from_paren_alias": "from mypkg import (\n    a as b,\n    MOD as m,\n)\n",
    "from_mod_import": "from mypkg.MOD import x\n",
    "from_dot": "from . import MOD\n",
    "from_dot_list": "from . import a, MOD\n",
    "indented": "def f():\n    from mypkg import a, MOD\n",
}
SHOULD_NOT_MATCH = {
    "word_suffix": "from mypkg import MODy\n",
    "word_prefix": "from mypkg import my_MOD, b\n",
    "paren_suffix": "from mypkg import (\n    a,\n    MODy,\n)\n",
    "next_line_name": "from mypkg import a\nMOD = 1\n",
    "after_paren": "from mypkg import (\n    a,\n)\nMOD = 1\n",
    "other_dotted": "import mypkg.my_MOD\n",
}


def name(kind: str, stem: str, mod: str) -> str:
    return f"test_{kind}_{stem}_{CHANGED.index(mod)}.py"


class AffectedTestsImports(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "repo"
        pkg = self.root / "src" / "mypkg"
        pkg.mkdir(parents=True)
        (self.root / "tests").mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "commit.gpgsign", "false")
        for mod in [*CHANGED, UNCHANGED]:
            (pkg / f"{mod}.py").write_text("X = 1\n")
        for mod in CHANGED:
            for kind, table in (("yes", SHOULD_MATCH), ("no", SHOULD_NOT_MATCH)):
                for stem, body in table.items():
                    (self.root / "tests" / name(kind, stem, mod)).write_text(
                        body.replace("MOD", mod))
        # A test that imports only the unchanged module, in the list form.
        (self.root / "tests" / "test_unchanged_only.py").write_text(
            f"from mypkg import a, {UNCHANGED}\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")
        self.base = self.git("rev-parse", "HEAD").strip()
        for mod in CHANGED:
            (pkg / f"{mod}.py").write_text("X = 2\n")
        self.git("commit", "-q", "-am", "change two modules")
        self.tip = self.git("rev-parse", "HEAD").strip()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def git(self, *args: str) -> str:
        return subprocess.run(["git", "-C", str(self.root), *args], check=True, env=ENV,
                              capture_output=True, text=True).stdout

    def listed(self) -> list[str]:
        out = subprocess.run(["bash", str(SCRIPT), str(self.root), self.base, self.tip],
                             check=True, capture_output=True, text=True,
                             env={**ENV, "LC_ALL": "C"}).stdout
        return out.splitlines()

    def test_every_import_form_is_listed_for_every_changed_module(self) -> None:
        got = set(self.listed())
        missing = sorted(f"tests/{name('yes', s, m)}" for m in CHANGED for s in SHOULD_MATCH
                         if f"tests/{name('yes', s, m)}" not in got)
        self.assertEqual(missing, [], "import forms the list misses")

    def test_names_that_only_contain_the_module_are_not_listed(self) -> None:
        got = set(self.listed())
        extra = sorted(f"tests/{name('no', s, m)}" for m in CHANGED for s in SHOULD_NOT_MATCH
                       if f"tests/{name('no', s, m)}" in got)
        self.assertEqual(extra, [], "false matches")

    def test_unchanged_module_is_not_listed(self) -> None:
        self.assertNotIn("tests/test_unchanged_only.py", self.listed())

    def test_a_grep_without_P_gets_one_warning_on_stderr_and_the_same_stdout(self) -> None:
        fake = Path(self._tmp.name) / "bin"
        fake.mkdir()
        real = subprocess.run(["which", "grep"], capture_output=True, text=True, check=True).stdout.strip()
        (fake / "grep").write_text(
            '#!/bin/bash\nfor a in "$@"; do case $a in -*P*) echo "grep: Perl matching not supported" >&2; exit 2;; esac; done\n'
            f'exec {real} "$@"\n')
        (fake / "grep").chmod(0o755)
        env = {**ENV, "LC_ALL": "C", "PATH": f"{fake}:{ENV['PATH']}"}
        out = subprocess.run(["bash", str(SCRIPT), str(self.root), self.base, self.tip],
                             check=True, capture_output=True, text=True, env=env)
        warns = [ln for ln in out.stderr.splitlines() if "-P" in ln]
        self.assertEqual(1, len(warns), out.stderr)
        self.assertIn("import", warns[0])
        self.assertEqual(out.stdout.splitlines(), sorted(set(out.stdout.splitlines())))

    def test_a_grep_with_P_prints_no_warning(self) -> None:
        out = subprocess.run(["bash", str(SCRIPT), str(self.root), self.base, self.tip],
                             check=True, capture_output=True, text=True, env={**ENV, "LC_ALL": "C"})
        self.assertEqual("", out.stderr)

    def test_output_is_sorted_and_unique(self) -> None:
        got = self.listed()
        self.assertEqual(got, sorted(set(got)))


if __name__ == "__main__":
    unittest.main()
