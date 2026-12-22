#!/bin/bash
# restart_lane_if_idle.sh TMUX_PANE PROMPT_FILE LOG_FILE
# Restarts one agent pane with a fresh context, but only when it is safe:
#   busy (working)                 -> leave it alone, exit 0
#   a dialog or sign-in is open    -> do NOT type, log it for the morning report, exit 3
#   still shows a usage-limit line -> send "continue", exit 0
#   idle                           -> clear the context, paste the prompt from a file, press Enter
#   a stamp ahead of the clock in the prompt or a BRIEF.md it names -> do NOT touch the pane, exit 5
# Env: CLEAR_CMD (Claude Code and Gemini: /clear; Codex: /new), CLEAR_WAIT seconds (default 10),
#      TMUX_BIN (tests use a stub), KIT_TZ.
#
# Why: typing into a pane with a permission dialog open answers that dialog for you. Prompts sent
# as quoted strings broke on apostrophes and sometimes never arrived, so the prompt goes through a
# tmux buffer, and Enter is retried once if the pane did not start working. A lane reads its brief at
# restart, before anything is committed, so the stamp check runs here too (2026-12-22: briefs stamped
# 15:20 were written at 15:05 and read by lanes).
set -u
if [ $# -ne 3 ]; then echo "usage: restart_lane_if_idle.sh TMUX_PANE PROMPT_FILE LOG_FILE" >&2; exit 2; fi
P="$1"; PROMPT_FILE="$2"; LOG="$3"; TM="${TMUX_BIN:-tmux}"
here=$(cd "$(dirname "$0")" && pwd)
ts(){ TZ="${KIT_TZ:-America/New_York}" date '+%F %-I:%M %p'; }
if [ -s "$PROMPT_FILE" ]; then
  mapfile -t briefs < <(grep -oE '/[^[:space:]]*/BRIEF\.md' -- "$PROMPT_FILE" | sort -u)
  if ! python3 "$here/ctxbudget.py" stamps "$PROMPT_FILE" "${briefs[@]}" >&2; then
    echo "$(ts) $P NOT restarted: a stamp is ahead of the clock in $PROMPT_FILE ${briefs[*]}" >> "$LOG"
    echo "Restart refused: fix the stamp with tools/stamp.sh, then restart again." >&2
    exit 5
  fi
fi
pats(){ grep -Ev '^(#|$)' "$here/$1"; }
tail15(){ "$TM" capture-pane -p -J -t "$P" -S -40 2>/dev/null | grep -v '^\s*$' | tail -15; }
# The working indicator sits just above the input box, so only the bottom lines count as busy:
# an old "esc to interrupt" further up is leftover output, not a running agent.
busy(){ printf '%s\n' "$1" | tail -6 | grep -Eq -e "$(pats busy_patterns.txt)"; }
screen=$(tail15) || { echo "$(ts) $P pane gone" >> "$LOG"; exit 2; }
if busy "$screen"; then
  echo "$(ts) $P busy, left alone" >> "$LOG"; exit 0; fi
if printf '%s\n' "$screen" | grep -Eq "[Uu]sage limit reached|hit your [^ ]+ limit"; then
  echo "$(ts) $P still shows a usage-limit line; sending continue" >> "$LOG"
  "$TM" send-keys -t "$P" -l continue; sleep 0.5; "$TM" send-keys -t "$P" Enter; exit 0; fi
if printf '%s\n' "$screen" | grep -Eq -e "$(pats dialog_patterns.txt)"; then
  echo "$(ts) $P has a dialog or sign-in open, NOT restarted (needs a person): $(printf '%s\n' "$screen" | grep -E -m1 -e "$(pats dialog_patterns.txt)")" >> "$LOG"
  exit 3; fi
[ -s "$PROMPT_FILE" ] || { echo "$(ts) prompt file empty: $PROMPT_FILE" >> "$LOG"; exit 1; }
"$TM" send-keys -t "$P" C-u
"$TM" send-keys -t "$P" -l "${CLEAR_CMD:-/clear}"; "$TM" send-keys -t "$P" Enter
sleep "${CLEAR_WAIT:-10}"
# Paste without the file's trailing newline, as a bracketed paste (-p), so the agent's input box
# receives the whole prompt as one paste and only the Enter below submits it.
"$TM" set-buffer -b agent-restart -- "$(cat -- "$PROMPT_FILE")"
"$TM" paste-buffer -d -p -b agent-restart -t "$P"; sleep 1; "$TM" send-keys -t "$P" Enter
sleep "${START_WAIT:-5}"
if ! busy "$(tail15)"; then
  "$TM" send-keys -t "$P" Enter
  echo "$(ts) $P did not start; pressed Enter once more" >> "$LOG"
fi
echo "$(ts) $P restarted with $PROMPT_FILE" >> "$LOG"
