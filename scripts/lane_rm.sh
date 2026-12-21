#!/bin/bash
# lane_rm.sh LANE NAME...
# Deletes files that sit directly inside the lane's own temp folder ($LANE_ROOT/LANE), by bare
# file name only. Allow this script in your tool's permission settings and have agents use it
# instead of rm.
#
# Why: six overnight stalls on prior project(9 to 30 hours each) came from a deletion guard
# asking a sleeping person about "rm $VAR". A helper that can only delete inside one folder gives
# the guard no reason to ask.
set -euo pipefail
if [ $# -lt 2 ]; then echo "usage: lane_rm.sh LANE NAME..." >&2; exit 2; fi
lane=$1; shift
case $lane in *[!a-z0-9-]*|'') echo "bad lane name: $lane" >&2; exit 2 ;; esac
root=$(realpath -m -- "${LANE_ROOT:-/tmp/agent-lanes}/$lane")
for n in "$@"; do
  case $n in */*|..|.|'') echo "file name only, no folders: $n" >&2; exit 2 ;; esac
  p=$(realpath -m -- "$root/$n")
  [ "${p%/*}" = "$root" ] || { echo "outside $root: $n" >&2; exit 2; }
  rm -f -- "$p"
done
