#!/bin/bash
# preflight.sh - checks this Linux machine has what the kit needs before you trust it with a night.
# Prints OK / WARN / FAIL per item and exits 1 on any FAIL.
#
# Why: test every unattended tool unattended once before relying on it. A missing tool found at
# 2 AM costs the whole night; found now, it costs a minute.
set -u
USER=${USER:-$(id -un)}
fail=0
ok(){ printf 'OK    %s\n' "$1"; }
warn(){ printf 'WARN  %s\n' "$1"; }
bad(){ printf 'FAIL  %s\n' "$1"; fail=1; }
need(){ command -v "$1" >/dev/null 2>&1 && ok "$1 found" || bad "$1 missing: $2"; }
want(){ command -v "$1" >/dev/null 2>&1 && ok "$1 found" || warn "$1 missing: $2"; }

need git "install git"
need python3 "install Python 3.10 or newer"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null && ok "python3 is 3.10+" || bad "python3 older than 3.10"
need tmux "multi-lane work runs each agent in a tmux pane"
need flock "util-linux provides flock (one gate at a time)"
need realpath "coreutils provides realpath"
need systemd-run "overnight restarts use systemd user timers"
if systemctl --user show-environment >/dev/null 2>&1; then ok "systemd user session reachable"; else bad "no systemd user session: timers cannot be armed"; fi
if loginctl show-user "$USER" -p Linger 2>/dev/null | grep -q 'Linger=yes'; then ok "linger on: timers fire while logged out"
else warn "linger off: run 'loginctl enable-linger $USER' so timers fire while you are logged out"; fi
want notify-send "desktop notices from watchers (libnotify-bin)"
python3 -c 'import pytest' 2>/dev/null && ok "pytest importable" || warn "pytest missing: gate.sh and affected_tests.sh assume pytest"
want ruff "gate.sh runs ruff when present"
want claude "Claude Code CLI"
want codex "Codex CLI"
want gemini "Gemini CLI (optional)"
want ollama "local models (optional)"
avail=$(df -Pk "${LANE_ROOT:-/tmp}" 2>/dev/null | awk 'NR==2 {print int($4/1048576)}')
[ "${avail:-0}" -ge 5 ] && ok "${avail} GB free for lane temp folders" || warn "under 5 GB free where lane temp folders live"
exit $fail
