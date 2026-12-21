#!/bin/bash
# wait_for_done.sh FILE REGEX [CAP_SECONDS] [PID]
# Token-free wait for a sentinel line in a file, or for a process to end.
# Exits 0 when REGEX appears in FILE, 3 if PID ends first without it, 4 at the cap (default 2400 s).
#
# Why: wait on a machine-written signal (a fixed line, a file, a PID, an exit code), never on a
# process-name match or on prose. pgrep -f matches its own shell, so this never uses it.
set -u
if [ $# -lt 2 ]; then echo "usage: wait_for_done.sh FILE REGEX [CAP_SECONDS] [PID]" >&2; exit 2; fi
F="$1"; RE="$2"; CAP="${3:-2400}"; PID="${4:-}"
end=$(( $(date +%s) + CAP ))
while [ "$(date +%s)" -lt "$end" ]; do
  if [ -f "$F" ] && grep -Eq -- "$RE" "$F"; then
    echo "SENTINEL $(TZ="${KIT_TZ:-America/New_York}" date '+%-I:%M %p'): $(grep -E -m1 -- "$RE" "$F" | cut -c1-200)"; exit 0
  fi
  if [ -n "$PID" ] && ! kill -0 "$PID" 2>/dev/null; then
    grep -Eq -- "$RE" "$F" 2>/dev/null && { echo "SENTINEL (process gone)"; exit 0; }
    echo "PID $PID ENDED WITHOUT SENTINEL in $F"; exit 3
  fi
  sleep "${POLL:-30}"
done
echo "CAP ${CAP}s REACHED, no sentinel in $F"; exit 4
