#!/bin/bash
# send_when_idle.sh TMUX_PANE PROMPT_FILE LOG_FILE MAX_MINUTES [clear]
# Waits (checking every 30 s, up to MAX_MINUTES) until the agent in TMUX_PANE is idle, then types
# the prompt from PROMPT_FILE. With "clear", it restarts the pane instead (restart_lane_if_idle.sh:
# clear the context, then the prompt). A dialog in the pane is never typed into: it waits, and logs it.
# Exit: 0 sent, 1 empty prompt file, 2 pane gone (tmux cannot find it; nothing is typed) or too few
# arguments, 3 dialog at restart, 4 still busy at MAX_MINUTES, or another sender held the pane until then.
# A note (no "clear") for a pane that is a lane's in lanes.conf is not typed when that lane's status.log
# gets a CLOSE line after the note was queued; one log line says it was skipped, and the exit is 0.
# Used for scheduled reports to the coordinator and for coord_reset.sh. Env: TMUX_BIN, KIT_TZ,
# LANE_ROOT, POLL (seconds between checks, default 30), START_WAIT (seconds, default 5).
#
# Why: typing into a busy pane interleaves with the agent's own output, and typing into a pane with a
# permission dialog open answers that dialog for you.
# Only one sender types into a pane at a time (pane_lock.sh). Two senders that wait on one pane see
# it go idle at the same moment, and their prompts would run together in one input box (2026-12-25).
# So a sender takes the pane's lock, looks at the pane again, types, and keeps the lock START_WAIT
# seconds after the Enter, until the agent shows it is working and the next sender can see that.
set -u
if [ $# -lt 4 ]; then echo "usage: send_when_idle.sh TMUX_PANE PROMPT_FILE LOG_FILE MAX_MINUTES [clear]" >&2; exit 2; fi
P="$1"; PROMPT_FILE="$2"; LOG="$3"; MAX="$4"; MODE="${5:-}"; TM="${TMUX_BIN:-tmux}"
here=$(cd "$(dirname "$0")" && pwd); POLL="${POLL:-30}"
. "$here/pane_lock.sh" || exit 1
tm(){ "$TM" "$@" 9>&-; }  # 9 is the pane lock; the programs started here must not keep it
ts(){ TZ="${KIT_TZ:-America/New_York}" date '+%F %-I:%M %p'; }
pats(){ grep -Ev '^(#|$)' "$here/$1"; }
tail15(){  # fails only if tmux cannot find the pane; a pane that shows nothing is fine
  local all; all=$(tm capture-pane -p -J -t "$P" -S -40 2>/dev/null) || return 1
  printf '%s\n' "$all" | grep -v '^\s*$' | tail -15; }
busy(){ printf '%s\n' "$1" | tail -6 | grep -Eq -e "$(pats busy_patterns.txt)"; }
# A note queued for a lane that then closes is stale: the close came first (2026-12-28, a hand-off note
# for lane g). The lane is the row of lanes.conf whose pane is this one; its CLOSE lines are counted now,
# and a new one by the time the note would be typed means the note is skipped. A restart ("clear") is
# the next step after a close, so it is never skipped. A pane that is no lane's is typed into as before.
conf="${LANES_CONF:-$here/../lanes/lanes.conf}"
lane=$(awk -v p="$P" '$1!~/^#/ && $2==p {print $1; exit}' "$conf" 2>/dev/null || true)
closes(){ local n=0; [ -n "$lane" ] && n=$(grep -c ' CLOSE ' "${LANE_ROOT:-/tmp/agent-lanes}/$lane/status.log" 2>/dev/null); echo "${n:-0}"; }
closes_at_queue=$(closes)
[ -s "$PROMPT_FILE" ] || { echo "$(ts) prompt file empty: $PROMPT_FILE" >> "$LOG"; exit 1; }
deadline=$(( $(date +%s) + MAX * 60 )); locked=
while [ "$(date +%s)" -lt "$deadline" ]; do
  screen=$(tail15) || { echo "$(ts) $P pane gone" >> "$LOG"; exit 2; }
  if busy "$screen"; then pane_unlock; locked=; sleep "$POLL"; continue; fi
  if printf '%s\n' "$screen" | grep -Eq -e "$(pats dialog_patterns.txt)"; then
    echo "$(ts) $P has a dialog open; waiting, not typing" >> "$LOG"; pane_unlock; locked=; sleep "$POLL"; continue; fi
  if [ -z "$locked" ]; then
    left=$(( deadline - $(date +%s) )); [ "$left" -gt 0 ] || left=0
    pane_lock "$P" "$left" || {
      echo "$(ts) another sender held $P until the $MAX minutes were over; $PROMPT_FILE not sent" >> "$LOG"; exit 4; }
    locked=1; continue  # the pane may have changed while this run waited: look again
  fi
  if [ "$MODE" = clear ]; then
    echo "$(ts) $P idle; restarting with $PROMPT_FILE" >> "$LOG"
    export PANE_LOCK_HELD="$P"  # the restart goes on under this lock
    exec bash "$here/restart_lane_if_idle.sh" "$P" "$PROMPT_FILE" "$LOG"; fi
  if [ -n "$lane" ] && [ "$(closes)" -gt "$closes_at_queue" ]; then
    echo "$(ts) $P skipped $(basename "$PROMPT_FILE") because lane $lane closed after it was queued" >> "$LOG"; exit 0; fi
  # The buffer name has this run's number: tmux shares buffers, and a sender to another pane has its own.
  tm send-keys -t "$P" C-u
  tm set-buffer -b "send-when-idle-$$" -- "$(cat -- "$PROMPT_FILE")"
  tm paste-buffer -d -p -b "send-when-idle-$$" -t "$P"; sleep 1 9>&-; tm send-keys -t "$P" Enter
  echo "$(ts) $P sent $PROMPT_FILE" >> "$LOG"; sleep "${START_WAIT:-5}" 9>&-; exit 0
done
echo "$(ts) $P stayed busy for $MAX minutes; $PROMPT_FILE not sent" >> "$LOG"; exit 4
