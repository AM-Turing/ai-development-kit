#!/bin/bash
# log_line.sh LOG TEXT [WHERE]
# Appends one line "YYYY-MM-DD HH:MM | TEXT | WHERE" to LOG, stamped by stamp.sh. WHERE defaults to "planning".
#
# Why: a LOG.md line written by hand carried an estimated time; this one always carries the clock's.
set -u
if [ $# -lt 2 ] || [ ! -f "$1" ]; then echo "usage: log_line.sh LOG TEXT [WHERE] (LOG must exist)" >&2; exit 2; fi
printf '%s | %s | %s\n' "$("$(dirname "$0")/stamp.sh")" "$2" "${3:-planning}" >> "$1"
