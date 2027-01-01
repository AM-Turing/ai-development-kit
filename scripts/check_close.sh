#!/bin/bash
# check_close.sh [--packet BRIEF] [--base BASE] [--affected CHAIN_BASE [--ran LOG2]...] WORKTREE BRANCH TIP LOG [FILES...]
# FILES may be given relative to WORKTREE. With --base, every commit in BASE..TIP must have a subject
# no earlier commit has (commit_msg_check.sh: a stale message file reused by git commit -F).
# With --affected, every module affected_tests.sh lists for CHAIN_BASE..TIP must have a result in LOG or a
# LOG2. CHAIN_BASE is where the chain of slices left tested code: when slice 2 builds on slice 1, a list
# made from slice 2's own base hides a module that slice 1 never ran, and the batch gate finds it late.
# The mechanical half of accepting a lane's "done". Prints FAIL/WARN lines and exits 1 on any FAIL.
# Read-only. It checks: the tip commit is on the branch, no tracked file is left modified, the
# test log exists and ends in success, no tests were skipped without notice, every file the
# close names exists, and with --packet, that the result packet at the top of BRIEF exists and is
# under PACKET_MAX_WORDS words (default 300; a long packet costs every reader and hides the numbers).
#
# Why: agents report plausible text, not verified facts, so a script checks the packet and the strongest model reads the diff.
set -u
packet= base= chain= ran=()
while :; do
  case ${1:-} in
    --packet) packet=${2:-}; shift 2 || true ;;
    --base) base=${2:-}; shift 2 || true ;;
    --affected) chain=${2:-}; shift 2 || true ;;
    --ran) ran+=("${2:-}"); shift 2 || true ;;
    *) break ;;
  esac
done
if [ $# -lt 4 ]; then echo "usage: check_close.sh [--packet BRIEF] [--base BASE] [--affected CHAIN_BASE [--ran LOG2]...] WORKTREE BRANCH TIP LOG [FILES...]" >&2; exit 2; fi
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
if [ -n "$chain" ]; then
  logs=("$log")
  for f in "${ran[@]}"; do if [ -f "$f" ]; then logs+=("$f"); else echo "FAIL log missing: $f"; fail=1; fi; done
  if listed=$("$(dirname "$0")/affected_tests.sh" "$wt" "$chain" "$tip"); then
    # A result line starts with the module: "tests.test_x exit=0 ..." (run_modules.sh) or "test_x passed=...".
    have=$(cat -- "${logs[@]}" 2>/dev/null | grep -oE '^(tests\.)?test_[A-Za-z0-9_]+' | sed 's/^tests\.//' | sort -u)
    want=$(printf '%s\n' "$listed" | sed -nE 's#^(.*/)?(test_[A-Za-z0-9_]+)(\.py)?$#\2#p' | sort -u)
    never=$(comm -23 <(printf '%s\n' "$want") <(printf '%s\n' "$have") | grep . || true)
    if [ -n "$never" ]; then
      echo "FAIL $(printf '%s\n' "$never" | wc -l) of $(printf '%s\n' "$want" | wc -l) affected modules have no result in the logs: $(printf '%s\n' "$never" | paste -sd' ')"; fail=1
    fi
  else
    echo "FAIL affected_tests.sh could not list $chain..$tip"; fail=1
  fi
fi
echo "checked $(TZ="${KIT_TZ:-America/New_York}" date '+%-I:%M %p %Z') result=$([ $fail = 0 ] && echo PASS || echo FAIL)"
exit $fail
