#!/bin/bash
# affected_tests.sh WORKTREE BASE TIP
# Prints the pytest files a change needs, one per line, worked out from the diff:
#   1. test files that import a changed Python module, or are named after it;
#   2. lines from tests/affected_rules.txt whose path pattern matches a changed file
#      (format: EXTENDED_REGEX -> tests/test_something.py);
#   3. the standing set every acceptance carries (tests/standing_set.txt, one path per line).
# Env: SRC_DIR (default src), TESTS_DIR (default tests). Read-only: git diff, grep, ls.
#
# Why: on a previous project, lists of "also run X" were written by hand and fixed lesson after
# lesson; each miss became a failed hour-long gate. Every "remember to also run X" rule now
# becomes one line in affected_rules.txt instead of another sentence in a prompt.
set -euo pipefail
if [ $# -ne 3 ]; then echo "usage: affected_tests.sh WORKTREE BASE TIP" >&2; exit 2; fi
wt=$1 base=$2 tip=$3
cd "$wt"
src=${SRC_DIR:-src} tests=${TESTS_DIR:-tests}
changed=$(git diff --name-only "$base" "$tip")
{
  # (grep finds nothing when no Python file changed; "|| true" keeps set -e with pipefail from ending the run)
  { printf '%s\n' "$changed" | grep -E "^$src/.*\.py$" || true; } | while read -r f; do
    leaf=$(basename "$f" .py)
    [ "$leaf" = "__init__" ] && continue
    grep -lE "(^|[^A-Za-z0-9_])(import|from) [A-Za-z0-9_.]*\b${leaf}\b" "$tests"/test_*.py 2>/dev/null || true
    ls "$tests"/test_*"${leaf}"*.py 2>/dev/null || true
  done
  printf '%s\n' "$changed" | grep -E "^$tests/test_.*\.py$" || true
  if [ -f "$tests/affected_rules.txt" ]; then
    grep -Ev '^(#|$)' "$tests/affected_rules.txt" | while IFS= read -r rule; do
      pat=${rule%% -> *} target=${rule##* -> }
      if grep -qE -- "$pat" < <(printf '%s\n' "$changed"); then echo "$target"; fi  # (no pipe: grep -q may exit before printf ends)
    done
  fi
  if [ -f "$tests/standing_set.txt" ]; then grep -Ev '^(#|$)' "$tests/standing_set.txt" || true; fi
} | sort -u
