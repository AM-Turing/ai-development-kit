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
    # Later forms (KIT-FOLLOWUPS1): subpackage, alias, comma lists, imports inside a function, and
    # the dotted name in a string (patch targets, __import__, import_module).
    "from_subpackage": "from mypkg.runtime import MOD\n",
    "from_subpackage_list": "from mypkg.runtime import a, MOD\n",
    "import_dotted_alias": "import mypkg.MOD as y\n",
    "import_dotted_second": "import mypkg.a, mypkg.MOD\n",
    "import_plain_second": "import a, MOD\n",
    "from_alias_list": "from mypkg import a as x, MOD as y\n",
    "from_continued": "from mypkg import a, \\\n    MOD\n",
    "in_function_dotted": "def f():\n    import mypkg.MOD as y\n",
    "in_function_subpackage": "def f():\n    from mypkg.runtime import MOD\n",
    "in_function_paren": "def f():\n    if True:\n        from mypkg import (\n            a,\n            MOD,\n        )\n",
    "patch_target": "def f():\n    patch('mypkg.MOD.run', None)\n",
    "patch_target_sub": "def f():\n    patch(\"mypkg.runtime.MOD.run\", None)\n",
    "dunder_import": "def f():\n    __import__('mypkg.MOD', fromlist=['x'])\n",
}
SHOULD_NOT_MATCH = {
    "word_suffix": "from mypkg import MODy\n",
    "word_prefix": "from mypkg import my_MOD, b\n",
    "paren_suffix": "from mypkg import (\n    a,\n    MODy,\n)\n",
    "next_line_name": "from mypkg import a\nMOD = 1\n",
    "after_paren": "from mypkg import (\n    a,\n)\nMOD = 1\n",
    "other_dotted": "import mypkg.my_MOD\n",
    "string_suffix": "def f():\n    patch('mypkg.MODy.run', None)\n",
    "string_prefix": "def f():\n    patch('mypkg.my_MOD.run', None)\n",
    "string_other_root": "def f():\n    patch('otherpkg.MOD.run', None)\n",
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


class AffectedTestsFixtureUsers(unittest.TestCase):
    """A changed test module (a shared fixture or helper) also lists the test modules that import it,
    and those that import those, to a depth of 2 (11-R3i: six fixture users were missed)."""

    FILES = {
        "test_fixture_base.py": "VALUE = 1\n",
        "test_orphan.py": "VALUE = 1\n",
        "test_use_dotted.py": "from tests.test_fixture_base import VALUE\n",
        "test_use_flat.py": "from test_fixture_base import VALUE\n",
        "test_use_import.py": "import tests.test_fixture_base\n",
        "test_use_pkg_list.py": "from tests import a, test_fixture_base\n",
        "test_use_paren.py": "from tests import (\n    a,\n    test_fixture_base,\n)\n",
        "test_chain.py": "from tests.test_use_dotted import VALUE\n",
        "test_deep.py": "from tests.test_chain import VALUE\n",
        "test_lookalike.py": "from tests.test_fixture_base_extra import VALUE\n",
        "test_unrelated.py": "VALUE = 1\n",
    }
    LISTED = ["test_fixture_base.py", "test_orphan.py", "test_use_dotted.py", "test_use_flat.py",
              "test_use_import.py", "test_use_pkg_list.py", "test_use_paren.py", "test_chain.py"]

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "repo"
        (self.root / "src").mkdir(parents=True)
        (self.root / "tests").mkdir()
        (self.root / "src" / "mod.py").write_text("X = 1\n")
        self.git("init", "-q", "-b", "main")
        self.git("config", "commit.gpgsign", "false")
        for fname, body in self.FILES.items():
            (self.root / "tests" / fname).write_text(body)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")
        self.base = self.git("rev-parse", "HEAD").strip()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def git(self, *args: str) -> str:
        return subprocess.run(["git", "-C", str(self.root), *args], check=True, env=ENV,
                              capture_output=True, text=True).stdout

    def listed_after_changing(self, *names: str) -> list[str]:
        for n in names:
            (self.root / "tests" / n).write_text("VALUE = 2\n" if n != "test_chain.py" else "VALUE = 3\n")
        self.git("commit", "-q", "-am", "change")
        tip = self.git("rev-parse", "HEAD").strip()
        out = subprocess.run(["bash", str(SCRIPT), str(self.root), self.base, tip], check=True,
                             capture_output=True, text=True, env={**ENV, "LC_ALL": "C"}).stdout
        return out.splitlines()

    def test_users_of_a_changed_fixture_are_listed_to_depth_two(self) -> None:
        got = self.listed_after_changing("test_fixture_base.py", "test_orphan.py")
        self.assertEqual(sorted(f"tests/{n}" for n in self.LISTED), got)

    def test_a_changed_module_nobody_imports_lists_only_itself(self) -> None:
        self.assertEqual(["tests/test_orphan.py"], self.listed_after_changing("test_orphan.py"))

    def test_depth_stops_at_two(self) -> None:
        got = self.listed_after_changing("test_fixture_base.py")
        self.assertNotIn("tests/test_deep.py", got)
        self.assertIn("tests/test_chain.py", got)

    def test_a_changed_importer_does_not_list_what_it_imports(self) -> None:
        self.assertEqual(["tests/test_chain.py", "tests/test_deep.py"],
                         self.listed_after_changing("test_chain.py"))


class AffectedTestsPageFiles(unittest.TestCase):
    """A changed page file (.js, .css or .html directly under SRC_DIR/*/templates/) lists the test
    modules whose text names it. Page tests read these files as text or through a browser, so no
    import leads to them (2026-12-25: a dashboard.js change was accepted without its page tests)."""

    PAGES = ["templates/dashboard.js", "templates/work.js", "templates/work-layout.js", "templates/layout.js",
             "templates/page.css", "templates/page.html", "templates/quiet.js", "templates/notes.txt",
             "templates/deep/nested.js", "static/loose.js"]
    TESTS = {
        "test_dash_path.py": 'P = ROOT / "templates" / "dashboard.js"\n',
        "test_dash_url.py": "U = '/static/dashboard.js?v=1'\n",
        "test_dash_dot.py": 'P = "dashboardxjs"\n',
        "test_dash_json.py": 'P = "dashboard.json"\n',
        "test_short.py": 'P = "templates/work.js"\n',
        "test_long.py": 'P = "templates/work-layout.js"\n',
        "test_tail.py": 'P = "layout.js"\n',
        "test_style.py": 'P = "page.css"\n',
        "test_markup.py": '"""Reads page.html."""\n',
        "test_others.py": 'P = ["notes.txt", "nested.js", "loose.js"]\n',
        "helper.py": 'P = "dashboard.js"\n',
    }

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "repo"
        (self.root / "tests").mkdir(parents=True)
        for page in self.PAGES:
            path = self.root / "src" / "pkg" / page
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("one\n")
        for fname, body in self.TESTS.items():
            (self.root / "tests" / fname).write_text(body)
        self.git("init", "-q", "-b", "main")
        self.git("config", "commit.gpgsign", "false")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")

    def git(self, *args: str) -> str:
        return subprocess.run(["git", "-C", str(self.root), *args], check=True, env=ENV,
                              capture_output=True, text=True).stdout

    def listed_after_changing(self, *pages: str) -> list[str]:
        for page in pages:
            (self.root / "src" / "pkg" / page).write_text("two\n")
        self.git("commit", "-q", "-am", "change")
        return subprocess.run(["bash", str(SCRIPT), str(self.root), "HEAD~1", "HEAD"], check=True,
                              capture_output=True, text=True, env={**ENV, "LC_ALL": "C"}).stdout.splitlines()

    def test_a_changed_page_file_lists_every_test_module_that_names_it(self) -> None:
        self.assertEqual(["tests/test_dash_path.py", "tests/test_dash_url.py"],
                         self.listed_after_changing("templates/dashboard.js"))

    def test_a_page_file_no_test_names_lists_nothing(self) -> None:
        self.assertEqual([], self.listed_after_changing("templates/quiet.js"))

    def test_a_name_inside_a_longer_name_does_not_match(self) -> None:
        self.assertEqual(["tests/test_short.py"], self.listed_after_changing("templates/work.js"))
        self.assertEqual(["tests/test_long.py"], self.listed_after_changing("templates/work-layout.js"))
        self.assertEqual(["tests/test_tail.py"], self.listed_after_changing("templates/layout.js"))

    def test_css_and_html_count_and_two_changed_files_give_one_sorted_list(self) -> None:
        self.assertEqual(["tests/test_markup.py", "tests/test_style.py"],
                         self.listed_after_changing("templates/page.html", "templates/page.css"))

    def test_other_file_types_and_other_folders_do_not_count(self) -> None:
        self.assertEqual([], self.listed_after_changing(
            "templates/notes.txt", "templates/deep/nested.js", "static/loose.js"))

    def test_a_deleted_page_file_still_lists_its_tests(self) -> None:
        self.git("rm", "-q", "src/pkg/templates/dashboard.js")
        self.assertEqual(["tests/test_dash_path.py", "tests/test_dash_url.py"], self.listed_after_changing())


class AffectedTestsQuotedWords(unittest.TestCase):
    """A test that asserts a sentence a changed module builds has no import and no name to find
    (11-B10JE: tests/test_late_cancel.py quotes a sentence from attempt_binding.py). A string of five
    or more words that the range adds or removes in a changed source file lists every test file that
    holds that string as a literal."""

    OLD = "The task was moved to another worker"
    NEW = "The task moved to a different worker"
    BASE_SRC = ('A = "{old}"\nB = \'Keep this sentence of five words\'\nC = "Too short here"\n'
                'D = "Gone for good, five words at least"\n')
    TESTS = {
        "test_quotes_added.py": 'assert x == "The task moved to a different worker"\n',
        "test_quotes_removed.py": "assert x == 'The task was moved to another worker'\n",
        "test_quotes_dropped_line.py": 'S = "Gone for good, five words at least"\n',
        "test_quotes_kept.py": 'assert x == "Keep this sentence of five words"\n',
        "test_quotes_short.py": 'assert x == "Too short here"\n',
        "test_quotes_part.py": 'assert x == "The task moved to a"\n',
        "test_quotes_other.py": 'assert x == "Some other sentence of many words"\n',
    }

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "repo"
        (self.root / "src" / "pkg").mkdir(parents=True)
        (self.root / "tests").mkdir()
        (self.root / "src" / "pkg" / "builder.py").write_text(self.BASE_SRC.format(old=self.OLD))
        for fname, body in self.TESTS.items():
            (self.root / "tests" / fname).write_text(body)
        self.git("init", "-q", "-b", "main")
        self.git("config", "commit.gpgsign", "false")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")

    def git(self, *args: str) -> str:
        return subprocess.run(["git", "-C", str(self.root), *args], check=True, env=ENV,
                              capture_output=True, text=True).stdout

    def listed_after(self, src: str) -> list[str]:
        (self.root / "src" / "pkg" / "builder.py").write_text(src)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "change")
        return subprocess.run(["bash", str(SCRIPT), str(self.root), "HEAD~1", "HEAD"], check=True,
                              capture_output=True, text=True, env={**ENV, "LC_ALL": "C"}).stdout.splitlines()

    def test_a_test_quoting_a_sentence_the_range_adds_or_removes_is_listed(self) -> None:
        src = self.BASE_SRC.format(old=self.NEW).replace('D = "Gone for good, five words at least"\n', "")
        self.assertEqual(["tests/test_quotes_added.py", "tests/test_quotes_dropped_line.py",
                          "tests/test_quotes_removed.py"], self.listed_after(src))

    def test_the_words_between_placeholders_of_an_f_string_count(self) -> None:
        """11-B10JE: the source says f"... attempt {attempt_id}, but ... Nothing was done." and the test
        says f"... attempt {first}, ... Nothing was done."; only the words between braces are shared."""
        (self.root / "tests" / "test_quotes_pieces.py").write_text(
            'r = f"Job {first} moved. Nothing was done here today."\n')
        (self.root / "src" / "pkg" / "builder.py").write_text(
            self.BASE_SRC.format(old=self.OLD) + 'F = f"Task {task_id} moved. Nothing was done here today."\n')
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base2")
        src = self.BASE_SRC.format(old=self.OLD) + 'F = f"Task {t} moved. Nothing was done here today, ok."\n'
        self.assertEqual(["tests/test_quotes_pieces.py"], self.listed_after(src))

    def test_a_sentence_the_range_leaves_alone_lists_nothing(self) -> None:
        self.assertEqual([], self.listed_after(self.BASE_SRC.format(old=self.OLD) + "E = 1\n"))

    def test_a_short_string_lists_nothing(self) -> None:
        src = self.BASE_SRC.format(old=self.OLD).replace("Too short here", "Still short")
        self.assertEqual([], self.listed_after(src))

    def test_a_changed_file_that_is_not_python_is_not_searched(self) -> None:
        (self.root / "src" / "pkg" / "notes.txt").write_text('"The task moved to a different worker"\n')
        self.assertEqual([], self.listed_after(self.BASE_SRC.format(old=self.OLD)))


class NearList(unittest.TestCase):
    """AFFECTED=near: the short list for a slice whose full gate runs later."""

    FILES = {
        "src/pkg/__init__.py": "",
        "src/pkg/builder.py": "A = 1\n",
        "src/pkg/templates/layout.js": "var a = 1;\n",
        "tests/test_builder.py": "X = 1\n",
        "tests/test_far.py": "from pkg import builder\n",
        "tests/test_page.py": "PAGE = 'layout.js'\n",
        "tests/test_fixture.py": "X = 1\n",
        "tests/test_uses_fixture.py": "from tests import test_fixture\n",
        "tests/test_quotes.py": "W = 'The task moved to another worker'\n",
        "tests/affected_rules.txt": "^src/pkg/builder -> tests/test_rule.py\n",
        "tests/standing_set.txt": "tests/test_standing.py\n",
    }
    NEAR = ["tests/test_builder.py", "tests/test_fixture.py", "tests/test_quotes.py", "tests/test_rule.py", "tests/test_standing.py"]
    FAR = ["tests/test_far.py", "tests/test_page.py", "tests/test_uses_fixture.py"]

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "repo"
        for path, body in self.FILES.items():
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text(body)
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")
        (self.root / "src/pkg/builder.py").write_text("A = 'The task moved to another worker'\n")
        (self.root / "src/pkg/templates/layout.js").write_text("var a = 2;\n")
        (self.root / "tests/test_fixture.py").write_text("X = 2\n")
        self.git("commit", "-q", "-a", "-m", "tip")

    def git(self, *args: str) -> None:
        subprocess.run(["git", *args], cwd=self.root, env=ENV, check=True, capture_output=True)

    def run_script(self, mode: str | None) -> subprocess.CompletedProcess[str]:
        env = {key: value for key, value in ENV.items() if key != "AFFECTED"}
        if mode is not None:
            env["AFFECTED"] = mode
        return subprocess.run(["bash", str(SCRIPT), str(self.root), "HEAD~1", "HEAD"], env=env, capture_output=True, text=True)

    def test_near_leaves_out_what_only_an_import_or_a_page_name_finds(self) -> None:
        done = self.run_script("near")
        self.assertEqual((0, self.NEAR), (done.returncode, done.stdout.split()), done.stderr)

    def test_full_is_the_default_and_lists_both(self) -> None:
        for mode in (None, "full"):
            done = self.run_script(mode)
            self.assertEqual((0, sorted(self.NEAR + self.FAR)), (done.returncode, done.stdout.split()), done.stderr)

    def test_another_value_is_refused_and_named(self) -> None:
        done = self.run_script("short")
        self.assertEqual((2, ""), (done.returncode, done.stdout))
        self.assertIn("must be full or near, not 'short'", done.stderr)


if __name__ == "__main__":
    unittest.main()
