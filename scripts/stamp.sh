#!/bin/bash
# stamp.sh [--time]
# Prints the time now as YYYY-MM-DD HH:MM (or HH:MM with --time) in KIT_TZ (default America/New_York).
# Use it for every time stamp you write: STATE.md Updated, brief headers, LOG.md lines (or log_line.sh).
#
# Why: a stamp is read from the clock, never estimated; ctxbudget.py stamps and the planning pre-commit hook refuse the rest.
set -u
case ${1:-} in
  --time) TZ="${KIT_TZ:-America/New_York}" date '+%H:%M' ;;
  '') TZ="${KIT_TZ:-America/New_York}" date '+%Y-%m-%d %H:%M' ;;
  *) echo "usage: stamp.sh [--time]" >&2; exit 2 ;;
esac
