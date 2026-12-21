---
name: coord-restart
description: Use when the coordinator must clear its context and resume, or after a usage reset. Covers the checks to run before clearing and the order of steps after.
---

# Restart the coordinator cleanly

Every check runs before `/clear` (or `/new`), never after. A broken prompt found after clearing costs the session.

## Before clearing
1. Rewrite `STATE.md` from the template. Do not edit it in place. Move replaced lines to `LOG.md` as dated lines.
2. `python3 tools/ctxbudget.py check STATE.md --require "## Lanes"` must print OK.
3. `python3 tools/ctxbudget.py prompt prompts/coordinator-restart.txt --state STATE.md` must print OK.
4. Every running gate is detached with a status file. No dialog is open in any pane.
5. For each lesson since the last restart: change the script, hook, test or skill it points to and add a line to `LESSONS.md`. If nothing could change in code, add one line to `AGENTS.md` and remove the line it replaces. Never add it to the restart prompt.

## After clearing
The restart prompt carries the order. In short:
1. Read `STATE.md`. Check the clock against its Updated line.
2. Run the state check and `tools/decisions.py expire`.
3. Arm watchers before reading lane state, so no close slips between the read and the arm: for each lane, `setsid nohup tools/watch_lane.sh LANE PANE > $LANE_ROOT/LANE/watch.out 2>&1 &` (it kills its own old copy by PID).
4. Read the last line of each lane's `status.log` and validate any close found.
5. Do the first Next action.
