# shellcheck shell=bash
# pane_lock.sh: sourced by send_when_idle.sh and restart_lane_if_idle.sh; not run by itself.
# One script at a time may type into a tmux pane. Each pane has one lock file under LANE_ROOT.
#   pane_lock PANE SECONDS   take PANE's lock, waiting at most SECONDS; returns 1 if it never came free
#   pane_unlock              give it back (the end of the script does too)
# While the lock is held, start programs with 9>&- so that they cannot keep it after the script ends.
#
# Why this way: the lock belongs to the open file (descriptor 9), so the system frees it the moment
# the script ends, even if it was killed. The empty lock file stays and means nothing by itself.
# The file is named from tmux's own id for the pane, because one pane goes by several names
# (%12, dev:lane-a). A machine without flock takes the same lock through Python.
pane_lock(){
  local id dir=${LANE_ROOT:-/tmp/agent-lanes}
  id=$("${TMUX_BIN:-tmux}" display-message -p -t "$1" '#{pane_id}' 2>/dev/null)
  [[ $id =~ ^%[0-9]+$ ]] || id=$1
  mkdir -p -- "$dir" || return 1
  exec 9>>"$dir/send-lock.${id//[^A-Za-z0-9%._-]/_}" || return 1
  if command -v flock >/dev/null; then flock -w "$2" 9
  else
    python3 -I -c '
import fcntl, sys, time
end = time.time() + int(sys.argv[1])
while True:
    try:
        fcntl.flock(9, fcntl.LOCK_EX | fcntl.LOCK_NB)
        break
    except BlockingIOError:
        if time.time() >= end:
            sys.exit(1)
        time.sleep(0.5)
' "$2"
  fi || { pane_unlock; return 1; }
}
pane_unlock(){ exec 9>&-; }
