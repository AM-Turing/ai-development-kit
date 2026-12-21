#!/bin/bash
# gate_chain.sh STATUS_FILE GATE_SCRIPT...
# Runs long gates one after another, detached, so they survive a session reset or /clear.
# Start it like this (nothing ties it to the agent session):
#   setsid nohup bash tools/gate_chain.sh /tmp/agent-lanes/coordinator/gate.status tools/gate.sh \
#     > /dev/null 2>&1 < /dev/null &
# Each gate script gets its summary path as $1 (<gate>.md beside it) and must end the summary
# with a line starting DONE. The chain skips a gate whose summary already has DONE, so rerunning
# after a crash never repeats finished work. One lock means one full gate at a time.
#
# Why: anything that must outlive a session runs detached and writes a status file the next
# session reads first. On a previous project, a planner waited 75 minutes on a signal that never came.
set -u
if [ $# -lt 2 ]; then echo "usage: gate_chain.sh STATUS_FILE GATE_SCRIPT..." >&2; exit 2; fi
STATUS="$1"; shift
LOCK="${GATE_LOCK:-$STATUS.lock}"
ts(){ TZ="${KIT_TZ:-America/New_York}" date '+%F %-I:%M:%S %p'; }
echo "$(ts) chain start pid $$ gates: $*" >> "$STATUS"
for g in "$@"; do
  sum="${GATE_SUMMARY_DIR:-$(dirname "$STATUS")}/$(basename "${g%.sh}").md"
  if grep -q '^DONE' "$sum" 2>/dev/null; then echo "$(ts) skip $g (summary already DONE)" >> "$STATUS"; continue; fi
  echo "$(ts) start $g" >> "$STATUS"
  flock "$LOCK" bash "$g" "$sum"; rc=$?
  if ! grep -q '^DONE' "$sum" 2>/dev/null; then
    echo "$(ts) FAIL $g exit $rc, no DONE line; chain stops" >> "$STATUS"; echo "CHAIN STOPPED" >> "$STATUS"; exit 1
  fi
  echo "$(ts) done $g exit $rc" >> "$STATUS"
done
echo "$(ts) ALL DONE" >> "$STATUS"
