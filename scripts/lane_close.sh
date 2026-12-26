#!/bin/bash
# lane_close.sh LANE SLICE STATE [TIP]
#   STATE is one of DONE, UNFINISHED, HOLD, or START.
# DONE, UNFINISHED and HOLD write ONE machine-readable close line to $LANE_ROOT/LANE/status.log
# and touch $LANE_ROOT/LANE/close. Watchers and the morning report read this line, never prose.
# START writes a start line and touches nothing else; it marks where the slice's token count begins.
#
# The close line ends with the tokens the lane's own agent session (found by its pane in lanes.conf, wherever it
# worked) used since the lane's
# last START, from tools/session_tokens.py. If they cannot be counted, the close line is written
# without them; a close is never blocked by counting.
#
# With no TIP, the tip and the token count come from the lane's worktree in lanes/lanes.conf
# (LANES_CONF overrides), wherever the script is run; a lane not in the table uses the current folder.
# Why: on a previous project two lanes ran this from the planning folder and their close lines carried the
# planning repo's commit; the corrected close then counted tokens from the wrong close, one minute.
# Exception: with no TIP, when the current folder is a linked git worktree that is not the lane's,
# that worktree's HEAD and sessions are used, and one line on stderr names it. A slice built in its own
# worktree (a planning slice) closes with its own tip. Run from the lane's worktree, or with a TIP: no change.
# `lane_close.sh --since-only LANE` prints the time the token count starts from (for tests).
#
# Why: on a previous project, watchers missed lane closes eight times (about 19 hours of idle
# lanes) because they searched free text for "done" or "HOLD": wrapped lines, a heading without
# "done", the word HOLD inside code. One fixed line ends that. The token fields make the cost of
# each slice visible the next morning instead of at the end of the month.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
started(){ grep -E '^[0-9T:-]+ START ' "${LANE_ROOT:-/tmp/agent-lanes}/$1/status.log" 2>/dev/null | tail -n 1 | grep -oE '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}' || true; }
if [ "${1:-}" = --since-only ]; then started "${2:?lane}"; exit 0; fi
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
conf="${LANES_CONF:-$here/../lanes/lanes.conf}"
wt=$(awk -v l="$lane" '$1==l {print $7; exit}' "$conf" 2>/dev/null || true)
pane=$(awk -v l="$lane" '$1==l && $3=="claude" {print $2; exit}' "$conf" 2>/dev/null || true)
# A lane the table does not name (no file, or not in it) runs from its own worktree, as a product lane does: the
# pane its shell runs in (TMUX_PANE) finds its session. A Codex lane that is in the table counts by folder.
in_conf=$(awk -v l="$lane" '$1==l {print "yes"; exit}' "$conf" 2>/dev/null || true)
[ -n "$in_conf" ] || pane=${TMUX_PANE:-}
case $wt in ''|/*) ;; *) wt="$(cd "$(dirname "$conf")/.." && pwd)/$wt" ;; esac
[ -n "$wt" ] && [ -d "$wt" ] || wt=$(git rev-parse --show-toplevel 2>/dev/null || pwd)
# With no TIP, a linked git worktree that is not the lane's own wins: a slice built in its own worktree
# (a planning slice, for example) records that worktree's HEAD. The planning checkout itself is not linked.
if [ -z "${4:-}" ]; then
  here_wt=$(git rev-parse --show-toplevel 2>/dev/null || true)
  if [ -n "$here_wt" ] && [ "$(git rev-parse --absolute-git-dir 2>/dev/null)" != "$(cd "$(git rev-parse --git-common-dir)" && pwd)" ] \
     && [ "$(cd "$here_wt" && pwd -P)" != "$(cd "$wt" && pwd -P)" ]; then
    wt=$here_wt
    echo "lane_close.sh: no TIP given; using the tip of this worktree: $wt" >&2
  fi
fi
tip=${4:-$(git -C "$wt" rev-parse --short HEAD 2>/dev/null || echo none)}
tokens=
since=$(started "$lane")
if [ -n "$since" ] && [ -f "$here/session_tokens.py" ]; then
  # A Claude lane is counted by its own session (found by its pane in the table, else by TMUX_PANE), wherever that session worked.
  # If the session cannot be found, the line carries no tokens; a smaller number is never written as whole.
  tokens=$(timeout 60 python3 "$here/session_tokens.py" "$wt" --since "$since" ${pane:+--lane-pane "$pane"} --line 2>/dev/null || true)
fi
line="$now CLOSE lane=$lane slice=$slice state=$state tip=$tip${tokens:+ $tokens}"
printf '%s\n' "$line" >> "$root/status.log"
touch "$root/close"
echo "$line"
