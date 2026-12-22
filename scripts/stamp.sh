#!/bin/bash
# stamp.sh [--time]
# Prints the time now as YYYY-MM-DD HH:MM (or HH:MM with --time) in KIT_TZ (default America/New_York).
# Use it for every time stamp you write: STATE.md Updated, brief headers, LOG.md lines (or log_line.sh).
#
# Why: on 2026-12-22 a coordinator estimated the time instead of reading it and wrote stamps up to six
# minutes ahead of the clock. ctxbudget.py stamps and the planning pre-commit hook refuse those now.
set -u
case ${1:-} in
  --time) TZ="${KIT_TZ:-America/New_York}" date '+%H:%M' ;;
  '') TZ="${KIT_TZ:-America/New_York}" date '+%Y-%m-%d %H:%M' ;;
  *) echo "usage: stamp.sh [--time]" >&2; exit 2 ;;
esac
