#!/bin/bash
# check_close.sh [--packet BRIEF] [--base BASE] WORKTREE BRANCH TIP LOG [FILES...]
# FILES may be given relative to WORKTREE. With --base, every commit in BASE..TIP must have a subject
# no earlier commit has (commit_msg_check.sh: a stale message file reused by git commit -F).
# The mechanical half of accepting a lane's "done". Prints FAIL/WARN lines and exits 1 on any FAIL.
# Read-only. It checks: the tip commit is on the branch, no tracked file is left modified, the
# test log exists and ends in success, no tests were skipped without notice, every file the
# close names exists, and with --packet, that the result packet at the top of BRIEF exists and is
# under PACKET_MAX_WORDS words (default 300; a long packet costs every reader and hides the numbers).
#
# Why: agents report plausible text, not verified facts. On a previous project, this kind of check
# caught "pins held" claims that were false, 12 screenshots that never existed, and tests that
# skipped silently (ECO-D-107). A script does the checking so the strongest model's time goes to
# reading the diff by hand, where the real defects were found.
set -u
packet= base=
while :; do
  case ${1:-} in
    --packet) packet=${2:-}; shift 2 || true ;;
    --base) base=${2:-}; shift 2 || true ;;
    *) break ;;
  esac
done
if [ $# -lt 4 ]; then echo "usage: check_close.sh [--packet BRIEF] [--base BASE] WORKTREE BRANCH TIP LOG [FILES...]" >&2; exit 2; fi
wt=$1 br=$2 tip=$3 log=$4; shift 4
fail=0
if [ -n "$packet" ]; then
  if [ -f "$packet" ]; then
    out=$(python3 "$(dirname "$0")/ctxbudget.py" packet "$packet" --max-words "${PACKET_MAX_WORDS:-300}") ||
      { printf '%s\n' "$out" | grep '^FAIL' | sed 's/^FAIL /FAIL packet: /'; fail=1; }
  else
    echo "FAIL packet file missing: $packet"; fail=1
  fi
fi
git -C "$wt" cat-file -e "$tip^{commit}" 2>/dev/null || { echo "FAIL tip $tip does not exist"; fail=1; }
git -C "$wt" merge-base --is-ancestor "$tip" "$br" 2>/dev/null || { echo "FAIL tip $tip is not on $br"; fail=1; }
[ -z "$(git -C "$wt" status --porcelain --untracked-files=no)" ] || { echo "FAIL tracked files changed in $wt"; fail=1; }
if [ -f "$log" ]; then
  grep -qE "^OK|EXIT 0|exit=0|ALL DONE|[0-9]+ passed" "$log" || { echo "FAIL log has no success line (OK, EXIT 0, exit=0, N passed)"; fail=1; }
  # A count is a whole word ("passed=19 failed=0" is not "19 failed"); "failed=2", "errors=1" and unittest's "FAILED (" count too.
  grep -qE "(^|[^[:alnum:]_=.])[1-9][0-9]* (failed|error)|(^|[^[:alnum:]_])(failed|failures|errors?)=[1-9]|^FAILED \(" "$log" && { echo "FAIL log reports failures"; fail=1; }
  grep -iqE "skipped=[1-9]|[1-9][0-9]* skipped" "$log" && echo "WARN skipped tests in the log: the close must give a reason for each"
else
  echo "FAIL log missing: $log"; fail=1
fi
for f in "$@"; do [ -e "$f" ] || [ -e "$wt/$f" ] || { echo "FAIL named file missing: $f"; fail=1; }; done
if [ -n "$base" ]; then
  out=$("$(dirname "$0")/commit_msg_check.sh" --range "$base..$tip" "$wt") ||
    { printf '%s\n' "$out" | sed 's/^/FAIL commit message: /'; fail=1; }
fi
echo "checked $(TZ="${KIT_TZ:-America/New_York}" date '+%-I:%M %p %Z') result=$([ $fail = 0 ] && echo PASS || echo FAIL)"
exit $fail
