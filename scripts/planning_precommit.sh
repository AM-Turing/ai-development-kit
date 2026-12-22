#!/bin/bash
# planning_precommit.sh
# Pre-commit check for a planning repository: STATE.md passes `ctxbudget.py check` (budget, sections, no
# Updated time ahead of the clock), and no staged STATE.md, LOG.md or lanes/*/BRIEF.md holds a time stamp
# ahead of the clock (`ctxbudget.py stamps`). Exit 1 stops the commit and prints why.
# Install: a pre-commit file in the repository's hooks folder holding
#   #!/bin/sh
#   check="$(git rev-parse --show-toplevel)/tools/planning_precommit.sh"
#   [ -x "$check" ] || exit 0
#   exec "$check"
#
# Why: on 2026-12-22 a coordinator committed STATE.md over its word budget once (the check ran, but its
# failure did not stop the commit) and wrote stamps ahead of the clock several times.
set -u
top=$(git rev-parse --show-toplevel) || exit 1
cd "$top" || exit 1
staged=$(git diff --cached --name-only --diff-filter=ACM)
fail=0
if printf '%s\n' "$staged" | grep -qx 'STATE.md'; then
  python3 tools/ctxbudget.py check STATE.md --require "## Lanes" || fail=1
fi
files=$(printf '%s\n' "$staged" | grep -E '^(STATE\.md|LOG\.md|lanes/[^/]+/BRIEF\.md)$' || true)
if [ -n "$files" ]; then
  # shellcheck disable=SC2086
  python3 tools/ctxbudget.py stamps $files || fail=1
fi
[ $fail = 0 ] || echo "Commit stopped: fix the lines above. Take times from tools/stamp.sh." >&2
exit $fail
