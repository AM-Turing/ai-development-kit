#!/bin/bash
# send_when_idle.sh TMUX_PANE PROMPT_FILE LOG_FILE MAX_MINUTES [clear]
# Waits (checking every 30 s, up to MAX_MINUTES) until the agent in TMUX_PANE is idle, then types
# the prompt from PROMPT_FILE. With "clear", it restarts the pane instead (restart_lane_if_idle.sh:
# clear the context, then the prompt). A dialog in the pane is never typed into: it waits, and logs it.
# Exit: 0 sent, 1 empty prompt file, 2 pane gone, 3 dialog at restart, 4 still busy at MAX_MINUTES.
# Used for scheduled reports to the coordinator and for coord_reset.sh. Env: TMUX_BIN, KIT_TZ.
#
# Why: typing into a busy pane interleaves with the agent's own output, and typing into a pane with a
# permission dialog open answers that dialog for you.
set -u
if [ $# -lt 4 ]; then echo "usage: send_when_idle.sh TMUX_PANE PROMPT_FILE LOG_FILE MAX_MINUTES [clear]" >&2; exit 2; fi
P="$1"; PROMPT_FILE="$2"; LOG="$3"; MAX="$4"; MODE="${5:-}"; TM="${TMUX_BIN:-tmux}"
here=$(cd "$(dirname "$0")" && pwd)
ts(){ TZ="${KIT_TZ:-America/New_York}" date '+%F %-I:%M %p'; }
pats(){ grep -Ev '^(#|$)' "$here/$1"; }
tail15(){ "$TM" capture-pane -p -J -t "$P" -S -40 2>/dev/null | grep -v '^\s*$' | tail -15; }
busy(){ printf '%s\n' "$1" | tail -6 | grep -Eq -e "$(pats busy_patterns.txt)"; }
[ -s "$PROMPT_FILE" ] || { echo "$(ts) prompt file empty: $PROMPT_FILE" >> "$LOG"; exit 1; }
deadline=$(( $(date +%s) + MAX * 60 ))
while [ "$(date +%s)" -lt "$deadline" ]; do
  screen=$(tail15) || { echo "$(ts) $P pane gone" >> "$LOG"; exit 2; }
  if busy "$screen"; then sleep 30; continue; fi
  if printf '%s\n' "$screen" | grep -Eq -e "$(pats dialog_patterns.txt)"; then
    echo "$(ts) $P has a dialog open; waiting, not typing" >> "$LOG"; sleep 30; continue; fi
  if [ "$MODE" = clear ]; then
    echo "$(ts) $P idle; restarting with $PROMPT_FILE" >> "$LOG"
    exec bash "$here/restart_lane_if_idle.sh" "$P" "$PROMPT_FILE" "$LOG"; fi
  "$TM" send-keys -t "$P" C-u
  "$TM" set-buffer -b send-when-idle -- "$(cat -- "$PROMPT_FILE")"
  "$TM" paste-buffer -d -p -b send-when-idle -t "$P"; sleep 1; "$TM" send-keys -t "$P" Enter
  echo "$(ts) $P sent $PROMPT_FILE" >> "$LOG"; exit 0
done
echo "$(ts) $P stayed busy for $MAX minutes; $PROMPT_FILE not sent" >> "$LOG"; exit 4
