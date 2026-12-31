#!/bin/bash
# gate_chain.sh [--resume] STATUS_FILE GATE_SCRIPT...
# Runs long gates one after another, detached, so they survive a session reset or /clear.
# Start it like this (nothing ties it to the agent session), then watch it with tail -F:
#   setsid nohup bash tools/gate_chain.sh results/gate.status tools/gate.sh \
#     > /dev/null 2>&1 < /dev/null &
#   tail -F results/gate.status
# Each gate script gets its summary path as $1 (<gate>.md beside the status file) and must end the
# summary with a line starting DONE.
# A normal run starts fresh: the previous status file and summaries are kept as *.prev and every
# gate runs. --resume, after a crash, keeps them and skips each gate whose summary already has DONE.
# One lock means one full gate run at a time. A run started while another holds the lock writes a
# "waiting" line naming the other run to the shared status file, waits, and only then moves the
# old status and summaries to *.prev and starts.
#
# Why: anything that must outlive a session runs detached and writes a status file the next session reads first.
set -u
# A non-interactive shell that starts this script with & makes it ignore Ctrl-C (SIGINT, SIGQUIT), and every
# test below inherits that. bash cannot undo it with trap, so start again once with the normal ones: same pid.
# SIGHUP stays as it is (nohup sets it on purpose). An env older than coreutils 8.31 has no --default-signal.
if [ -z "${KIT_SIG_FIXED:-}" ] && [ -r "/proc/$$/status" ]; then
  _ign=$(sed -n 's/^SigIgn:[[:space:]]*//p' "/proc/$$/status")
  if [ $(( 0x${_ign:-0} & 6 )) -ne 0 ]; then
    if env --default-signal=INT,QUIT true 2> /dev/null; then KIT_SIG_FIXED=1 exec env --default-signal=INT,QUIT bash "$0" "$@"; fi
    echo "note: this env cannot reset Ctrl-C (no --default-signal), so tests keep ignoring it; continuing." >&2
  fi
fi
unset KIT_SIG_FIXED _ign
resume=0
[ "${1:-}" = --resume ] && { resume=1; shift; }
if [ $# -lt 2 ]; then echo "usage: gate_chain.sh [--resume] STATUS_FILE GATE_SCRIPT..." >&2; exit 2; fi
STATUS="$1"; shift
mkdir -p "$(dirname "$STATUS")"
summary_of(){ echo "${GATE_SUMMARY_DIR:-$(dirname "$STATUS")}/$(basename "${1%.sh}").md"; }
LOCK="${GATE_LOCK:-$STATUS.lock}"
ts(){ TZ="${KIT_TZ:-America/New_York}" date '+%F %-I:%M:%S %p'; }
# Hold the lock for the whole run. Gates get the lock file closed (9>&-), so if this chain is
# killed the lock is free at once, even while a test process it started lingers.
exec 9>"$LOCK"
if ! flock -n 9; then
  echo "$(ts) waiting: another gate run holds the lock ($(cat "$LOCK.owner" 2>/dev/null || echo "owner unknown")); this run (pid $$) starts when it ends. To stop that run: kill -- -PID" >> "$STATUS"
  flock 9
fi
echo "pid $$ started $(ts)" > "$LOCK.owner"
if [ $resume = 0 ]; then
  [ -f "$STATUS" ] && mv -f -- "$STATUS" "$STATUS.prev"
  for g in "$@"; do s=$(summary_of "$g"); [ -f "$s" ] && mv -f -- "$s" "$s.prev"; done
fi
echo "$(ts) chain start pid $$ $([ $resume = 1 ] && echo "(resume) ")gates: $*" >> "$STATUS"
for g in "$@"; do
  sum=$(summary_of "$g")
  if [ $resume = 1 ] && grep -q '^DONE' "$sum" 2>/dev/null; then echo "$(ts) skip $g (summary already DONE)" >> "$STATUS"; continue; fi
  echo "$(ts) start $g" >> "$STATUS"
  bash "$g" "$sum" 9>&-; rc=$?
  if ! grep -q '^DONE' "$sum" 2>/dev/null; then
    echo "$(ts) FAIL $g exit $rc, no DONE line; chain stops" >> "$STATUS"; echo "CHAIN STOPPED" >> "$STATUS"; exit 1
  fi
  echo "$(ts) done $g exit $rc" >> "$STATUS"
done
echo "$(ts) ALL DONE" >> "$STATUS"
