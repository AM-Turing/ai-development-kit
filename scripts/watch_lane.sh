#!/bin/bash
# watch_lane.sh LANE [TMUX_PANE]
# Token-free watcher. Waits until the lane writes a new CLOSE line (see lane_close.sh), or, if a
# tmux pane is given, until that pane shows a dialog a person must answer. Prints what it saw,
# sends a desktop notice if notify-send exists, and exits:
#   0 a CLOSE line appeared     3 a dialog or sign-in wall appeared     4 the cap was reached
#   5 the pane's status line shows context at or over CTX_LIMIT percent (D-175 hand-off line)
#   6 the pane is gone: tmux cannot find it (a pane that shows nothing is not gone)
#   7 the pane stands still on an API error (stall_patterns.txt) on two polls in a row; a note restarts it
# Env: LANE_ROOT (default /tmp/agent-lanes), POLL seconds (default 30), CAP seconds (default 43200),
#      CTX_LIMIT percent (default 75; re-arm with CTX_LIMIT=101 while a told lane finishes its step),
#      TMUX_BIN (tests use a stub), KIT_TZ.
#
# Why: an agent session is asleep unless something prompts it, and an agent used as a timer burns tokens, so a shell watcher waits instead.
# It records its PID, so re-arming kills the old watcher by number, never by pattern.
# A CLOSE written before the arm and not yet reported by a watcher is reported at once.
# The last reported CLOSE is kept in watcher.seen so a re-arm never repeats it.
# Every CLOSE line not yet reported is printed, one message each, oldest first.
# When armed, it starts after the CLOSE named in watcher.seen; if that file is empty or names a line the
# log does not have, it starts after the lane's last START.
set -u
if [ $# -lt 1 ]; then echo "usage: watch_lane.sh LANE [TMUX_PANE]" >&2; exit 2; fi
lane=$1 pane=${2:-}
here=$(cd "$(dirname "$0")" && pwd)
root="${LANE_ROOT:-/tmp/agent-lanes}/$lane"
mkdir -p "$root"
status="$root/status.log"; touch "$status"
pidfile="$root/watcher.pid"
if [ -s "$pidfile" ]; then
  old=$(cat "$pidfile")
  case $old in *[!0-9]*|'') ;; *) [ "$old" != "$$" ] && kill "$old" 2>/dev/null ;; esac
fi
echo $$ > "$pidfile"
TM=${TMUX_BIN:-tmux}
patterns=$(grep -Ev '^(#|$)' "$here/dialog_patterns.txt")
stalls=$(grep -Ev '^(#|$)' "$here/stall_patterns.txt")
busy=$(grep -Ev '^(#|$)' "$here/busy_patterns.txt")
stalled=0
seen="$root/watcher.seen"
known=$(tail -n 1 "$seen" 2>/dev/null)
from=
[ -n "$known" ] && from=$(grep -nxF -e "$known" "$status" | tail -n 1 | cut -d: -f1)
[ -n "$from" ] || from=$(grep -n ' START ' "$status" | tail -n 1 | cut -d: -f1)
say() {
  msg="$(TZ="${KIT_TZ:-America/New_York}" date '+%-I:%M %p') lane $lane: $1"
  echo "$msg"
  command -v notify-send >/dev/null 2>&1 && notify-send "Lane $lane" "$1" 2>/dev/null
  return 0
}
# Print every CLOSE after line $from, record the last one, and exit 0. Return if there is none.
# The record comes after the printing, so a watcher killed in between repeats a close, never loses one.
report_closes() {
  local new line
  new=$(tail -n +"$((${from:-0} + 1))" "$status" | grep ' CLOSE ') || return 0
  while IFS= read -r line; do say "$line${1:-}"; done <<< "$new"
  printf '%s\n' "$new" | tail -n 1 > "$seen"
  rm -f -- "$pidfile"; exit 0
}
report_closes " (written before this watcher was armed)"
end=$(( $(date +%s) + ${CAP:-43200} ))
while [ "$(date +%s)" -lt "$end" ]; do
  report_closes
  if [ -n "$pane" ]; then
    # Read the pane on its own first: a pipe into tail would hide that tmux cannot find it.
    all=$("$TM" capture-pane -p -J -t "$pane" -S -40 2>/dev/null) || {
      report_closes  # a close written as the pane went comes first
      say "pane $pane is gone (tmux cannot find it)"; rm -f -- "$pidfile"; exit 6; }
    screen=$(printf '%s\n' "$all" | grep -v '^\s*$' | tail -15)
    hit=$(printf '%s\n' "$screen" | grep -E -m1 -e "$patterns" || true)
    if [ -n "$hit" ]; then say "needs a person: $hit"; rm -f -- "$pidfile"; exit 3; fi
    ctx=$(printf '%s\n' "$screen" | grep -oE 'ctx [0-9]+%' | tail -n 1 | grep -oE '[0-9]+')
    if [ -n "$ctx" ] && [ "$ctx" -ge "${CTX_LIMIT:-75}" ]; then
      say "context at ${ctx}% (D-175 line ${CTX_LIMIT:-75}%): let it finish the step, then hand off"
      rm -f -- "$pidfile"; exit 5
    fi
    # A stalled screen: an API error in the last 8 lines, no reply after it, and no sign of work. A tool
    # that retries by itself shows it is working, and a stall must hold on two polls in a row.
    stall=
    if ! printf '%s\n' "$screen" | tail -6 | grep -Eq -e "$busy"; then
      last8=$(printf '%s\n' "$screen" | tail -8)
      at=$(printf '%s\n' "$last8" | grep -nE -e "$stalls" | tail -n 1 | cut -d: -f1)
      if [ -n "$at" ] && ! printf '%s\n' "$last8" | tail -n +"$((at + 1))" | grep -Eq '^[[:space:]]*(●|⏺)'; then
        stall=$(printf '%s\n' "$last8" | grep -E -m1 -e "$stalls" | sed 's/^[[:space:]⎿]*//')
      fi
    fi
    if [ -n "$stall" ]; then stalled=$((stalled + 1)); else stalled=0; fi
    if [ "$stalled" -ge 2 ]; then
      say "stalled on an error: $stall. A note gets it going again"
      rm -f -- "$pidfile"; exit 7
    fi
  fi
  sleep "${POLL:-30}"
done
say "watcher cap reached with no close"
rm -f -- "$pidfile"
exit 4
