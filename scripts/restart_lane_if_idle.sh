#!/bin/bash
# restart_lane_if_idle.sh TMUX_PANE PROMPT_FILE LOG_FILE
# Restarts one agent pane with a fresh context, but only when it is safe:
#   tmux cannot find the pane      -> type nothing, log "pane gone", exit 2 (also for wrong arguments)
#   busy (working)                 -> leave it alone, exit 0
#   another sender is typing in it -> wait PANE_LOCK_WAIT seconds, then leave it alone, exit 0
#   a dialog or sign-in is open    -> do NOT type, log it for the morning report, exit 3
#   still shows a usage-limit line -> send "continue", exit 0
#   idle                           -> clear the context, paste the prompt from a file, press Enter
#   a stamp ahead of the clock in the prompt or a BRIEF.md it names -> do NOT touch the pane, exit 5
#   the prompt says "slice ID" and a BRIEF.md it names lacks ID in its first line -> do NOT touch the pane, exit 6
# Env: CLEAR_CMD (Claude Code and Gemini: /clear; Codex: /new), CLEAR_WAIT seconds (default 10),
#      START_WAIT seconds (default 5), PANE_LOCK_WAIT (default 60), LANE_ROOT,
#      TMUX_BIN (tests use a stub), KIT_TZ. PANE_LOCK_HELD is set only by send_when_idle.sh.
#
# Why: typing into a pane with a permission dialog open answers that dialog for you.
# The prompt goes through a tmux buffer, not a quoted string, and Enter is retried once if the pane did not start working.
# A lane reads its brief at restart, before anything is committed, so the stamp check runs here too.
# It holds the pane's lock (pane_lock.sh) while it types, as send_when_idle.sh does, so two prompts never run together in one input box.
set -u
if [ $# -ne 3 ]; then echo "usage: restart_lane_if_idle.sh TMUX_PANE PROMPT_FILE LOG_FILE" >&2; exit 2; fi
P="$1"; PROMPT_FILE="$2"; LOG="$3"; TM="${TMUX_BIN:-tmux}"
here=$(cd "$(dirname "$0")" && pwd)
. "$here/pane_lock.sh" || exit 1
tm(){ "$TM" "$@" 9>&-; }  # 9 is the pane lock; the programs started here must not keep it
ts(){ TZ="${KIT_TZ:-America/New_York}" date '+%F %-I:%M %p'; }
if [ -s "$PROMPT_FILE" ]; then
  mapfile -t briefs < <(grep -oE '/[^[:space:]]*/BRIEF\.md' -- "$PROMPT_FILE" | sort -u)
  if ! python3 "$here/ctxbudget.py" stamps "$PROMPT_FILE" "${briefs[@]}" >&2; then
    echo "$(ts) $P NOT restarted: a stamp is ahead of the clock in $PROMPT_FILE ${briefs[*]}" >> "$LOG"
    echo "Restart refused: fix the stamp with tools/stamp.sh, then restart again." >&2
    exit 5
  fi
  # A prompt that says "slice ID" restarts the lane only if the first line of each brief it names
  # names that slice too (a new brief's header, or a hand-off's "# Result: ID"). A refused brief Write
  # can leave the old, finished brief in place while the restart in the same batch still runs.
  # An id starts with a capital or a digit and has a dash (11-B10JE, KIT-PAGES56), so "the start-slice skill" or
  # "this slice" names none.
  slice=$(grep -oE '(^|[^-[:alnum:]])slice [A-Z0-9][A-Z0-9]*-[A-Za-z0-9-]*[A-Za-z0-9]' -- "$PROMPT_FILE" | head -n 1 | sed -E 's/.*slice //')
  if [ -n "$slice" ]; then
    for b in "${briefs[@]}"; do
      first=$(grep -m 1 -v '^[[:space:]]*$' -- "$b" 2>/dev/null)
      if ! printf '%s\n' "$first" | grep -qE "(^|[^A-Za-z0-9-])${slice}([^A-Za-z0-9-]|\$)"; then
        echo "$(ts) $P NOT restarted: $b does not name slice $slice in its first line" >> "$LOG"
        echo "Restart refused: the first line of $b does not name slice $slice. Write the brief, check its first line, then restart again." >&2
        exit 6
      fi
    done
  fi
fi
pats(){ grep -Ev '^(#|$)' "$here/$1"; }
tail15(){  # fails only if tmux cannot find the pane; a pane that shows nothing is fine
  local all; all=$(tm capture-pane -p -J -t "$P" -S -40 2>/dev/null) || return 1
  printf '%s\n' "$all" | grep -v '^\s*$' | tail -15; }
# The working indicator sits just above the input box, so only the bottom lines count as busy:
# an old "esc to interrupt" further up is leftover output, not a running agent.
busy(){ printf '%s\n' "$1" | tail -6 | grep -Eq -e "$(pats busy_patterns.txt)"; }
limit(){ printf '%s\n' "$screen" | grep -Eq "[Uu]sage limit reached|hit your [^ ]+ limit"; }
look(){  # ends the script if the pane must not be typed into
  screen=$(tail15) || { echo "$(ts) $P pane gone" >> "$LOG"; exit 2; }
  if busy "$screen"; then
    echo "$(ts) $P busy, left alone" >> "$LOG"; exit 0; fi
  if ! limit && printf '%s\n' "$screen" | grep -Eq -e "$(pats dialog_patterns.txt)"; then
    echo "$(ts) $P has a dialog or sign-in open, NOT restarted (needs a person): $(printf '%s\n' "$screen" | grep -E -m1 -e "$(pats dialog_patterns.txt)")" >> "$LOG"
    exit 3; fi
}
look
if [ "${PANE_LOCK_HELD:-}" != "$P" ]; then
  pane_lock "$P" "${PANE_LOCK_WAIT:-60}" || {
    echo "$(ts) another sender is typing into $P, left alone" >> "$LOG"; exit 0; }
  look  # the pane may have changed while this run waited
fi
unset PANE_LOCK_HELD
if limit; then
  echo "$(ts) $P still shows a usage-limit line; sending continue" >> "$LOG"
  tm send-keys -t "$P" -l continue; sleep 0.5 9>&-; tm send-keys -t "$P" Enter
  sleep "${START_WAIT:-5}" 9>&-; exit 0; fi
[ -s "$PROMPT_FILE" ] || { echo "$(ts) prompt file empty: $PROMPT_FILE" >> "$LOG"; exit 1; }
tm send-keys -t "$P" C-u
tm send-keys -t "$P" -l "${CLEAR_CMD:-/clear}"; tm send-keys -t "$P" Enter
sleep "${CLEAR_WAIT:-10}" 9>&-
# Paste without the file's trailing newline, as a bracketed paste (-p), so the agent's input box
# receives the whole prompt as one paste and only the Enter below submits it. The buffer name has this
# run's number, because tmux shares buffers and another pane may be restarting at the same moment.
tm set-buffer -b "agent-restart-$$" -- "$(cat -- "$PROMPT_FILE")"
tm paste-buffer -d -p -b "agent-restart-$$" -t "$P"; sleep 1 9>&-; tm send-keys -t "$P" Enter
sleep "${START_WAIT:-5}" 9>&-
if ! busy "$(tail15)"; then
  tm send-keys -t "$P" Enter
  echo "$(ts) $P did not start; pressed Enter once more" >> "$LOG"
fi
echo "$(ts) $P restarted with $PROMPT_FILE" >> "$LOG"
