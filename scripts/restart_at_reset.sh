#!/bin/bash
# restart_at_reset.sh "RESET_TIME" COMMAND [ARGS...]
# Arms a one-shot systemd user timer that runs COMMAND a few minutes after a usage-window reset.
# RESET_TIME is anything `date -d` understands, read in KIT_TZ: "10:50pm", "2026-12-21 02:20".
# A time already past today means tomorrow. List armed timers: systemctl --user list-timers
# Env: MARGIN_MIN minutes after the reset (default 3), DRY_RUN=1 prints the command only, KIT_TZ.
# The timer runs COMMAND in the current folder, with KIT_TZ, LANE_ROOT, CLEAR_CMD and PATH as set now.
#
# Why: on a previous project, the 5-hour window stopped all four lanes at 7:55 PM, reset at 10:50 PM,
# and nothing restarted them until 7 AM: about 11 hours lost. A session cannot wake itself; a
# timer outside the session can. Every "later" goes on an external timer.
# Tip: run `loginctl enable-linger "$USER"` once so user timers fire while you are logged out.
set -u
if [ $# -lt 2 ]; then echo "usage: restart_at_reset.sh RESET_TIME COMMAND [ARGS...]" >&2; exit 2; fi
WHEN="$1"; shift
Z="${KIT_TZ:-America/New_York}"
MARGIN_MIN="${MARGIN_MIN:-3}"
t=$(TZ="$Z" date -d "$WHEN" +%s 2>/dev/null) || { echo "cannot parse '$WHEN'"; exit 2; }
now=$(date +%s); [ "$t" -lt "$now" ] && t=$(( t + 86400 ))
at=$(TZ="$Z" date -d "@$(( t + MARGIN_MIN * 60 ))" "+%Y-%m-%d %H:%M:%S $Z")
unit="agent-restart-$(date -d "@$t" +%m%d-%H%M)-$$"
# The timer runs later, from systemd, not from this shell: give it this folder (relative paths in
# the command keep working), an absolute program path, and the kit settings from this environment.
prog=$1; shift
case $prog in
  */*) [ -x "$prog" ] || { echo "not an executable file: $prog (check the path and chmod +x)"; exit 2; }
       prog=$(realpath -- "$prog") ;;
  *) command -v "$prog" >/dev/null || { echo "command not found: $prog"; exit 2; } ;;
esac
envs=()
for v in KIT_TZ LANE_ROOT CLEAR_CMD PATH TMUX_TMPDIR; do [ -n "${!v:-}" ] && envs+=(--setenv="$v=${!v}"); done
cmd=(systemd-run --user --collect --unit="$unit" --on-calendar="$at" --timer-property=AccuracySec=30s
     --working-directory="$PWD" "${envs[@]}" -- "$prog" "$@")
if [ "${DRY_RUN:-0}" = 1 ]; then printf '%q ' "${cmd[@]}"; echo; exit 0; fi
systemd-analyze calendar "$at" >/dev/null 2>&1 || { echo "bad calendar spec: $at"; exit 2; }
"${cmd[@]}" && echo "armed $unit for $at (list: systemctl --user list-timers)"
