#!/bin/bash
# affected_tests.sh WORKTREE BASE TIP
# Prints the pytest files a change needs, one per line, worked out from the diff:
#   1. test files that import a changed Python module, or are named after it;
#   2. lines from tests/affected_rules.txt whose path pattern matches a changed file
#      (format: EXTENDED_REGEX -> tests/test_something.py);
#   3. the standing set every acceptance carries (tests/standing_set.txt, one path per line);
#   4. when a changed file is itself a test module (a shared fixture or helper class), the test
#      modules that import it, and the modules that import those, two steps out and no further;
#   5. when a changed file is a page file (.js, .css or .html directly in SRC_DIR/*/templates/), the
#      test modules whose text names it, such as "dashboard.js". Page tests read these files as text
#      or through a browser, so no import leads to them.
#      "Imports" includes comma lists (import a, b), lists continued after a backslash, imports inside a
#      function, and the dotted name in a string such as patch("pkg.leaf.run") or __import__("pkg.leaf").
#   6. test files that hold, as a literal, a string of five or more words that the range adds or removes
#      in a changed source file. A test that asserts a sentence a module builds imports nothing from it.
#      An f-string counts by the text between its {braces}. A shorter string, or a sentence built by
#      joining separate strings, is not found.
#   The multi-line import forms need grep -P; when it is missing, one warning line goes to stderr.
# AFFECTED=near leaves out every test found only through an import or a page file's name (1 but for the
# name match, 4 and 5): the short list for a slice whose full gate runs later. Default: full.
# Env: AFFECTED (full or near), SRC_DIR (default src), TESTS_DIR (default tests). Read-only: git diff, grep, ls, sed (as a filter).
#
# Why: each "also run X" rule is one line in affected_rules.txt, not a sentence in a prompt that gets missed.
set -euo pipefail
if [ $# -ne 3 ]; then echo "usage: affected_tests.sh WORKTREE BASE TIP" >&2; exit 2; fi
wt=$1 base=$2 tip=$3
cd "$wt"
src=${SRC_DIR:-src} tests=${TESTS_DIR:-tests} mode=${AFFECTED:-full}
case $mode in full|near) ;; *) echo "affected_tests.sh: AFFECTED must be full or near, not '$mode'" >&2; exit 2 ;; esac
if ! printf 'x\n' | grep -P 'x' > /dev/null 2>&1; then
  echo "affected_tests.sh: warning: this grep has no -P, so test files that import a changed module in a parenthesized or multi-line list (from pkg import (a, leaf)) are not found; install GNU grep or add those tests by hand" >&2
fi

pkgs=$(for d in "$src"/*/; do [ -d "$d" ] && basename "$d"; done 2>/dev/null | grep -Ev '^(__pycache__|templates)$' | paste -sd'|' || true)

# importers LEAF: the test files that import a module named LEAF (one path per line, may repeat).
importers() {
  local leaf=$1
  [ "$mode" = near ] && return 0
  grep -lE "(^|[^A-Za-z0-9_])(import|from) [A-Za-z0-9_.]*\b${leaf}\b" "$tests"/test_*.py 2>/dev/null || true
  # Names in a list or in parentheses, over one or several lines:
  #   from pkg import a, leaf     from pkg import (\n a,\n leaf,\n)     from . import a, leaf
  # Each file is one record (-z). An unparenthesized list ends at the line end.
  # A list may continue after a backslash at the line end. Imports inside a function are indented, so
  # the line start allows blanks.
  grep -lPz "(?m)^[ \t]*from[ \t]+[\w.]+[ \t]+import[ \t]+(\((?:[\w\s,]|#[^\n]*)*?\b${leaf}\b|(?:[\w \t,]|\\\\\n)*?\b${leaf}\b)" "$tests"/test_*.py 2>/dev/null || true
  # Plain imports with a comma list: import a, pkg.leaf     import pkg.a as x, pkg.leaf
  grep -lP "^[ \t]*import[ \t]+[\w. \t,]*?\b${leaf}\b" "$tests"/test_*.py 2>/dev/null || true
  # The dotted name in a string: patch("pkg.leaf.run"), __import__("pkg.leaf"), import_module("pkg.sub.leaf").
  # The package names are the folders directly under SRC_DIR, so nothing here names one project.
  if [ -n "$pkgs" ]; then
    grep -lE "[\"'](${pkgs})\.([A-Za-z0-9_]+\.)*${leaf}([^A-Za-z0-9_]|$)" "$tests"/test_*.py 2>/dev/null || true
  fi
}

changed=$(git diff --name-only "$base" "$tip")
{
  # (grep finds nothing when no Python file changed; "|| true" keeps set -e with pipefail from ending the run)
  { printf '%s\n' "$changed" | grep -E "^$src/.*\.py$" || true; } | while read -r f; do
    leaf=$(basename "$f" .py)
    [ "$leaf" = "__init__" ] && continue
    importers "$leaf"
    ls "$tests"/test_*"${leaf}"*.py 2>/dev/null || true
  done
  printf '%s\n' "$changed" | grep -E "^$tests/test_.*\.py$" || true
  # Users of a changed test module, then users of those (depth 2).
  { printf '%s\n' "$changed" | grep -E "^$tests/test_.*\.py$" || true; } | while read -r f; do
    importers "$(basename "$f" .py)"
  done | sort -u | while read -r f; do
    echo "$f"
    importers "$(basename "$f" .py)"
  done
  # Test modules that name a changed page file. The name must stand alone: layout.js is not found in
  # work-layout.js. The sed puts a backslash before each character that is special in a pattern.
  { printf '%s\n' "$changed" | grep -E "^$src/[^/]+/templates/[^/]+\.(js|css|html)$" || true; } | while read -r f; do
    [ "$mode" = near ] && continue
    page=$(basename "$f" | sed 's/[][\.*^$+?(){}|]/\\&/g')
    grep -lE "(^|[^A-Za-z0-9_.-])${page}([^A-Za-z0-9_-]|$)" "$tests"/test_*.py 2>/dev/null || true
  done
  # Test files that hold, as a literal, a string of five or more words that the range adds or removes
  # in a changed source file (a test that asserts a sentence a module builds imports nothing from it).
  { printf '%s\n' "$changed" | grep -E "^$src/.*\.py$" || true; } | while read -r f; do
    words=$(mktemp)
    git diff -U0 "$base" "$tip" -- "$f" | { grep -E '^[-+]' || true; } | { grep -Ev '^(\+\+\+|---) ' || true; } \
      | { grep -oP "\"(?:[^\"\\\\]|\\\\.)*\"|'(?:[^'\\\\]|\\\\.)*'" 2>/dev/null || true; } \
      | sed -E 's/^.(.*).$/\1/; s/\{[^}]*\}/\n/g' | awk 'NF >= 5' > "$words"
    if [ -s "$words" ]; then grep -lFf "$words" "$tests"/test_*.py 2>/dev/null || true; fi
    rm -f "$words"
  done
  if [ -f "$tests/affected_rules.txt" ]; then
    grep -Ev '^(#|$)' "$tests/affected_rules.txt" | while IFS= read -r rule; do
      pat=${rule%% -> *} target=${rule##* -> }
      if grep -qE -- "$pat" < <(printf '%s\n' "$changed"); then echo "$target"; fi  # (no pipe: grep -q may exit before printf ends)
    done
  fi
  if [ -f "$tests/standing_set.txt" ]; then grep -Ev '^(#|$)' "$tests/standing_set.txt" || true; fi
} | sort -u
