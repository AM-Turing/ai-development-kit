#!/bin/bash
# check_close.sh WORKTREE BRANCH TIP LOG [FILES...]
# The mechanical half of accepting a lane's "done". Prints FAIL/WARN lines and exits 1 on any FAIL.
# Read-only. It checks: the tip commit is on the branch, no tracked file is left modified, the
# test log exists and ends in success, no tests were skipped without notice, and every file the
# close names exists.
#
# Why: agents report plausible text, not verified facts. On a previous project, this kind of check
# caught "pins held" claims that were false, 12 screenshots that never existed, and tests that
# skipped silently (ECO-D-107). A script does the checking so the strongest model's time goes to
# reading the diff by hand, where the real defects were found.
set -u
if [ $# -lt 4 ]; then echo "usage: check_close.sh WORKTREE BRANCH TIP LOG [FILES...]" >&2; exit 2; fi
wt=$1 br=$2 tip=$3 log=$4; shift 4
fail=0
git -C "$wt" cat-file -e "$tip^{commit}" 2>/dev/null || { echo "FAIL tip $tip does not exist"; fail=1; }
git -C "$wt" merge-base --is-ancestor "$tip" "$br" 2>/dev/null || { echo "FAIL tip $tip is not on $br"; fail=1; }
[ -z "$(git -C "$wt" status --porcelain --untracked-files=no)" ] || { echo "FAIL tracked files changed in $wt"; fail=1; }
if [ -f "$log" ]; then
  grep -qE "^OK|EXIT 0|exit=0|ALL DONE|[0-9]+ passed" "$log" || { echo "FAIL log has no success line (OK, EXIT 0, exit=0, N passed)"; fail=1; }
  grep -qE "[1-9][0-9]* (failed|error)" "$log" && { echo "FAIL log reports failures"; fail=1; }
  grep -iqE "skipped=[1-9]|[1-9][0-9]* skipped" "$log" && echo "WARN skipped tests in the log: the close must give a reason for each"
else
  echo "FAIL log missing: $log"; fail=1
fi
for f in "$@"; do [ -e "$f" ] || { echo "FAIL named file missing: $f"; fail=1; }; done
echo "checked $(TZ="${KIT_TZ:-America/New_York}" date '+%-I:%M %p %Z') result=$([ $fail = 0 ] && echo PASS || echo FAIL)"
exit $fail
