---
name: coord-restart
description: Use when the coordinator must clear its context and resume, or after a usage reset. Covers the checks to run before clearing and the order of steps after.
---

# Restart the coordinator cleanly

Every check runs before `/clear` (or `/new`), never after. A broken prompt found after clearing costs the session.

When: the owner asks, or the after-tool-call hook (`tools/context_reset_hook.py`) says the context has reached the reset line (the percent AGENTS.md sets, passed to the hook as `--at`). Finish the step you are on and start nothing new.

## Before clearing
1. Rewrite `STATE.md` from the template. Do not edit it in place. Move replaced lines to `LOG.md` with `tools/log_line.sh`; take the Updated time from `tools/stamp.sh`.
2. `python3 tools/ctxbudget.py check STATE.md --require "## Lanes"` must print OK.
3. `python3 tools/ctxbudget.py prompt prompts/coordinator-restart.txt --state STATE.md` must print OK.
4. Every running gate is detached with a status file. No dialog is open in any pane.
5. For each lesson since the last restart: change the script, hook, test or skill it points to and add a line to `LESSONS.md`. If nothing could change in code, add one line to `AGENTS.md` and remove the line it replaces. Never add it to the restart prompt.
6. Commit `STATE.md`, `LOG.md` and `LESSONS.md`, then run `tools/coord_reset.sh` from the planning repository. It refuses (NOT ARMED, with the reason) a STATE.md older than 20 minutes, over budget or uncommitted. Fix what it names and run it again. When it prints ARMED, end your turn: it clears the session once the pane is idle and pastes the restart prompt.

## After clearing
The restart prompt carries the order. In short:
1. Read `STATE.md`. Check the clock against its Updated line.
2. Run the state check and `tools/decisions.py expire`.
3. Arm watchers before reading lane state, so no close slips between the read and the arm: for each lane, run `tools/watch_lane.sh LANE PANE` as a background task of your session, so its exit (a close or an open dialog) wakes you; a watcher started with `setsid` only sends a desktop notice (it kills its own old copy by PID). If the lane wrote a close before the watcher was armed and no watcher has reported it, the watcher reports it at once. For each gate STATE.md names as running, read its status file: if it already says `ALL DONE` or `CHAIN STOPPED`, act on it now; otherwise run `tools/wait_for_done.sh STATUS_FILE "ALL DONE|CHAIN STOPPED" 14400` as a background task so its end wakes you.
4. Read the last line of each lane's `status.log` and validate any close found.
5. Do the first Next action.
