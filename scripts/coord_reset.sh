#!/bin/bash
# coord_reset.sh [PANE]
# Run by the coordinator, from the planning repository, after it has handed off. Refuses (exit 1,
# "NOT ARMED: reason") unless the handoff is current:
#   STATE.md passes `ctxbudget.py check` (budget, sections), no stamp in STATE.md or LOG.md is ahead
#   of the clock, STATE.md Updated is at most KIT_RESET_FRESH_MIN minutes old (default 20),
#   STATE.md and LOG.md are committed, and prompts/coordinator-restart.txt passes `ctxbudget.py prompt`.
# Then it writes KIT_METER_DIR/reset.armed (context_reset_hook.py goes quiet), prints ARMED, and
# starts a detached waiter: send_when_idle.sh waits for the pane to go idle (up to 60 minutes, never
# typing into a dialog), clears the context and pastes the restart prompt. The waiter removes
# reset.armed 90 seconds after the restart. PANE defaults to KIT_COORDINATOR_PANE, then $TMUX_PANE.
# KIT_RESET_DRY=1 prints the waiter command instead of starting it (tests).
#
# Why: on 2026-12-22 the coordinator ran past its restart point to compaction. A reset that clears
# the session before the handoff is written loses the work in flight, so the reset checks it first.
set -u
here=$(cd "$(dirname "$0")" && pwd)
if [ "${1:-}" = --run ]; then
  shift; pane=$1; prompt=$2; log=$3; armed=$4
  bash "$here/send_when_idle.sh" "$pane" "$prompt" "$log" 60 clear; rc=$?
  [ $rc = 0 ] && sleep 90
  rm -f -- "$armed"; exit $rc
fi
plan=$(cd "$here/.." && pwd)
cd "$plan" || exit 1
pane=${1:-${KIT_COORDINATOR_PANE:-${TMUX_PANE:-}}}
fresh=${KIT_RESET_FRESH_MIN:-20}
meter=${KIT_METER_DIR:-${LANE_ROOT:-/tmp/agent-lanes}/meter}
prompt=prompts/coordinator-restart.txt
tz=${KIT_TZ:-America/New_York}
fail(){ echo "NOT ARMED: $1" >&2; exit 1; }
[ -n "$pane" ] || fail "no tmux pane: run this from the coordinator's pane, or pass the pane"
[ -s "$prompt" ] || fail "$prompt is missing or empty"
python3 tools/ctxbudget.py check STATE.md --require "## Lanes" || fail "STATE.md fails its check (lines above)"
python3 tools/ctxbudget.py stamps STATE.md LOG.md || fail "a stamp is ahead of the clock (lines above); take times from tools/stamp.sh"
python3 tools/ctxbudget.py prompt "$prompt" --state STATE.md || fail "the restart prompt fails its check (lines above)"
upd=$(grep -m1 -oE '^Updated: [0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}' STATE.md | cut -c10-)
[ -n "$upd" ] || fail "STATE.md has no Updated line"
age=$(( ( $(date +%s) - $(TZ=$tz date -d "$upd" +%s) ) / 60 ))
[ "$age" -le "$fresh" ] || fail "STATE.md Updated is $age minutes old (limit $fresh): rewrite STATE.md now, Updated from tools/stamp.sh, then commit"
[ -z "$(git status --porcelain -- STATE.md LOG.md)" ] || fail "STATE.md or LOG.md has changes not in a commit: commit them, then run this again"
mkdir -p "$meter" || fail "cannot create $meter"
log="$meter/reset.log"
armed="$meter/reset.armed"
if [ "${KIT_RESET_DRY:-}" = 1 ]; then
  echo "would run: $here/send_when_idle.sh $pane $plan/$prompt $log 60 clear"
else
  setsid nohup "$here/coord_reset.sh" --run "$pane" "$plan/$prompt" "$log" "$armed" > /dev/null 2>&1 < /dev/null &
fi
echo "armed for $pane at $(TZ=$tz date '+%F %H:%M')" > "$armed"
echo "ARMED: end your turn now. When this pane is idle the session is cleared and $prompt is pasted. Log: $log"
