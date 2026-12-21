#!/bin/bash
# lane_close.sh LANE SLICE STATE [TIP]
#   STATE is one of DONE, UNFINISHED, HOLD.
# Writes ONE machine-readable close line to $LANE_ROOT/LANE/status.log and touches
# $LANE_ROOT/LANE/close. Watchers and the morning report read this line, never prose.
#
# Why: on a previous project, watchers missed lane closes eight times (about 19 hours of idle
# lanes) because they searched free text for "done" or "HOLD": wrapped lines, a heading without
# "done", the word HOLD inside code. One fixed line ends that.
set -euo pipefail
if [ $# -lt 3 ]; then echo "usage: lane_close.sh LANE SLICE DONE|UNFINISHED|HOLD [TIP]" >&2; exit 2; fi
lane=$1 slice=$2 state=$3 tip=${4:-$(git rev-parse --short HEAD 2>/dev/null || echo none)}
case $lane in *[!a-z0-9-]*|'') echo "lane must be lower-case letters, digits or dashes" >&2; exit 2 ;; esac
case $state in DONE|UNFINISHED|HOLD) ;; *) echo "state must be DONE, UNFINISHED or HOLD" >&2; exit 2 ;; esac
root="${LANE_ROOT:-/tmp/agent-lanes}/$lane"
mkdir -p "$root"
line="$(TZ="${KIT_TZ:-America/New_York}" date '+%Y-%m-%dT%H:%M') CLOSE lane=$lane slice=$slice state=$state tip=$tip"
printf '%s\n' "$line" >> "$root/status.log"
touch "$root/close"
echo "$line"
