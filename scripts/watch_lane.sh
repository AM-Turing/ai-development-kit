#!/bin/bash
# watch_lane.sh LANE [TMUX_PANE]
# Token-free watcher. Waits until the lane writes a new CLOSE line (see lane_close.sh), or, if a
# tmux pane is given, until that pane shows a dialog a person must answer. Prints what it saw,
# sends a desktop notice if notify-send exists, and exits:
#   0 a CLOSE line appeared     3 a dialog or sign-in wall appeared     4 the cap was reached
#   5 the pane's status line shows context at or over CTX_LIMIT percent (D-175 hand-off line)
# Env: LANE_ROOT (default /tmp/agent-lanes), POLL seconds (default 30), CAP seconds (default 43200),
#      CTX_LIMIT percent (default 75; re-arm with CTX_LIMIT=101 while a told lane finishes its step),
#      TMUX_BIN (tests use a stub), KIT_TZ.
#
# Why: an agent session is asleep unless something prompts it, and an agent used as a timer burns
# tokens. On a previous project, this kind of polling was used with small shell watchers.
# This one also records its PID, so re-arming kills the old watcher by number, never by pattern.
# A CLOSE written before the arm (after the lane's last START) and not yet reported by a watcher is
# reported at once: on 2026-12-23 a close landed between a watcher's exit and its re-arm and the lane
# sat idle 50 minutes. The last reported CLOSE is kept in watcher.seen so a re-arm never repeats it.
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
start=$(wc -l < "$status")
seen="$root/watcher.seen"
last=$(grep -E ' (START|CLOSE) ' "$status" | tail -n 1)
case $last in
  *' CLOSE '*)
    if [ "$last" != "$(cat "$seen" 2>/dev/null)" ]; then
      printf '%s\n' "$last" > "$seen"
      msg="$(TZ="${KIT_TZ:-America/New_York}" date '+%-I:%M %p') lane $lane: $last (written before this watcher was armed)"
      echo "$msg"; command -v notify-send >/dev/null 2>&1 && notify-send "Lane $lane" "$last" 2>/dev/null
      rm -f -- "$pidfile"; exit 0
    fi ;;
esac
end=$(( $(date +%s) + ${CAP:-43200} ))
say() {
  msg="$(TZ="${KIT_TZ:-America/New_York}" date '+%-I:%M %p') lane $lane: $1"
  echo "$msg"
  command -v notify-send >/dev/null 2>&1 && notify-send "Lane $lane" "$1" 2>/dev/null
  return 0
}
while [ "$(date +%s)" -lt "$end" ]; do
  new=$(tail -n +"$((start + 1))" "$status" | grep -m1 ' CLOSE ' || true)
  if [ -n "$new" ]; then printf '%s\n' "$new" > "$seen"; say "$new"; rm -f -- "$pidfile"; exit 0; fi
  if [ -n "$pane" ]; then
    screen=$("$TM" capture-pane -p -J -t "$pane" -S -40 2>/dev/null | grep -v '^\s*$' | tail -15)
    hit=$(printf '%s\n' "$screen" | grep -E -m1 -e "$patterns" || true)
    if [ -n "$hit" ]; then say "needs a person: $hit"; rm -f -- "$pidfile"; exit 3; fi
    ctx=$(printf '%s\n' "$screen" | grep -oE 'ctx [0-9]+% of' | tail -n 1 | grep -oE '[0-9]+')
    if [ -n "$ctx" ] && [ "$ctx" -ge "${CTX_LIMIT:-75}" ]; then
      say "context at ${ctx}% (D-175 line ${CTX_LIMIT:-75}%): let it finish the step, then hand off"
      rm -f -- "$pidfile"; exit 5
    fi
  fi
  sleep "${POLL:-30}"
done
say "watcher cap reached with no close"
rm -f -- "$pidfile"
exit 4
