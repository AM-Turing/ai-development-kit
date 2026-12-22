#!/bin/bash
# lane_close.sh LANE SLICE STATE [TIP]
#   STATE is one of DONE, UNFINISHED, HOLD, or START.
# DONE, UNFINISHED and HOLD write ONE machine-readable close line to $LANE_ROOT/LANE/status.log
# and touch $LANE_ROOT/LANE/close. Watchers and the morning report read this line, never prose.
# START writes a start line and touches nothing else; it marks where the slice's token count begins.
#
# The close line ends with the tokens the agent sessions in this worktree used since the lane's
# previous line (its START, or the previous close), from tools/session_tokens.py. If they cannot
# be counted, the close line is written without them; a close is never blocked by counting.
#
# Why: on a previous project, watchers missed lane closes eight times (about 19 hours of idle
# lanes) because they searched free text for "done" or "HOLD": wrapped lines, a heading without
# "done", the word HOLD inside code. One fixed line ends that. The token fields make the cost of
# each slice visible the next morning instead of at the end of the month.
set -euo pipefail
if [ $# -lt 3 ]; then echo "usage: lane_close.sh LANE SLICE DONE|UNFINISHED|HOLD|START [TIP]" >&2; exit 2; fi
lane=$1 slice=$2 state=$3
case $lane in *[!a-z0-9-]*|'') echo "lane must be lower-case letters, digits or dashes" >&2; exit 2 ;; esac
case $state in DONE|UNFINISHED|HOLD|START) ;; *) echo "state must be DONE, UNFINISHED, HOLD or START" >&2; exit 2 ;; esac
root="${LANE_ROOT:-/tmp/agent-lanes}/$lane"
mkdir -p "$root"
now=$(TZ="${KIT_TZ:-America/New_York}" date '+%Y-%m-%dT%H:%M')
if [ "$state" = START ]; then
  line="$now START lane=$lane slice=$slice"
  printf '%s\n' "$line" >> "$root/status.log"
  echo "$line"
  exit 0
fi
tip=${4:-$(git rev-parse --short HEAD 2>/dev/null || echo none)}
tokens=
since=$(tail -n 1 "$root/status.log" 2>/dev/null | grep -oE '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}' || true)
here=$(cd "$(dirname "$0")" && pwd)
if [ -n "$since" ] && [ -f "$here/session_tokens.py" ]; then
  wt=$(git rev-parse --show-toplevel 2>/dev/null || pwd)
  tokens=$(timeout 60 python3 "$here/session_tokens.py" "$wt" --since "$since" --line 2>/dev/null || true)
fi
line="$now CLOSE lane=$lane slice=$slice state=$state tip=$tip${tokens:+ $tokens}"
printf '%s\n' "$line" >> "$root/status.log"
touch "$root/close"
echo "$line"
