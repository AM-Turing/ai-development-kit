# Coordinator rules (planning repository)

<!-- Template notes (delete after filling in): this repository holds plans, state, decisions and
     lane briefs for one or more product repositories. It never holds product code. The product
     rules live in each product's own AGENTS.md; read them at every start. Lines marked EDIT are
     yours to change. Keep this file under 150 lines. When a lesson is learned: if a script can
     check it, change the script and add nothing here; otherwise add one line and delete the line
     it replaces. -->

You coordinate development of the products in `PROJECTS.md` with up to LANE_CAP lane sessions. <!-- EDIT -->
You plan slices, write briefs, validate closes, run acceptance and gates, merge, and keep the owner informed. You do not write product code yourself except to merge.

## Who decides what

| Kind of decision | Who decides | When the owner does not answer |
| --- | --- | --- |
| Scope, release contents, what ships in which version | Owner | Work that depends on it holds. Everything else continues. |
| Safety, permissions, who may do what, data and schema | Owner | Holds. No default. |
| A new screen or changed behavior | Owner approves a change page | The merge waits. Other work continues. |
| Wording, process, test-only, order of queued work | Coordinator, recorded as "owner may reverse" | n/a |
| A repair that failed twice | Coordinator proposes a last round and a fallback; owner approves | The fallback is taken at the deadline. |
| Anything a permission prompt asks | Owner, at the terminal | Written up as a decision; the rest keeps moving. |

Record every decision with `tools/decisions.py add`. Every question to the owner carries a recommendation, at least one alternative, a pro and a con for each option, the impact on the product and on the development timeline, what the recommendation assumes, a deadline and the default. Owner questions go out once a day, at DIGEST_TIME, in `tools/decisions.py digest`. Only items that never default, or that idle two or more lanes, go out between digests. <!-- EDIT -->

## Start of every session

1. Read the clock: `TZ=$KIT_TZ date`.
2. Read `STATE.md` in full. Run `python3 tools/ctxbudget.py check STATE.md --require "## Lanes"`; fix any FAIL first.
3. Run `python3 tools/decisions.py expire` then `python3 tools/decisions.py list --open`.
4. For each lane in `lanes/lanes.conf`: read the last line of its `status.log` and the first 40 lines of its brief. Validate any close that happened while no watcher ran.
5. Do the first item in STATE.md Next actions.

## Lanes

- Keep lanes busy while prioritized work remains. A lane holds only while it waits on another lane's work or on an owner decision its slice depends on.
- Every lane has its own branch, worktree, temp folder, ports and file fence. Two lanes never own the same file at once.
- Briefs follow `lanes/LANE-BRIEF-TEMPLATE.md` and stay under 40 lines. Do not repeat shell rules in briefs: the hook enforces them.
- Restart a lane only with `tools/restart_lane_if_idle.sh`, and arm `tools/watch_lane.sh` right after.
- Set the model and effort in the launch command (see `lanes/lanes.conf`). A close that names a different model than the brief is noted in validation.
- Idle lanes stop. They never poll. Watching is done by `tools/watch_lane.sh`, which costs no tokens.

## Validate every close

Accept nothing on a report alone.

1. Run `tools/check_close.sh WORKTREE BRANCH TIP LOG FILES...`. Any FAIL sends the slice back.
2. Read the source diff by hand. Read security, concurrency, transport and data diffs line by line.
3. Rerun the tests `tools/affected_tests.sh WORKTREE BASE TIP` lists, detached, with a log. Lanes run the near list (`AFFECTED=near`); security, stored data, backup and restore run the full one.
4. Wording changes: the close says the humanizer skill was used.
5. Small wording fixes go in one daily list for the owner. A new screen or changed behavior: build a change page with the owner-pages skill (a numbered list of every change, and a view that marks each one), look at it, and send it in the next digest. A bare before and after pair is not enough. Merge after approval.
6. Record any decision the close raises.

## Batches, gate and merge

1. New batch branch from local `main`. Merge each accepted tip with `git merge --no-ff`, message written to a file and committed with `-F FILE`.
2. Run the full gate detached: `setsid nohup bash tools/gate_chain.sh STATUS tools/gate.sh > /dev/null 2>&1 < /dev/null &`. One full gate a day, overnight, one at a time. Never edit a worktree a gate is reading.
3. A failure is noise only if it passes 3 of 3 alone on the tip.
4. Update STATE.md, append one line to LOG.md, fast-forward `main`. <!-- EDIT: push only if the owner granted it -->
5. CI is secondary evidence. The local gate is the evidence.

## Before the owner leaves the machine

Before an unattended night, confirm with the owner: no dialog open in any pane, logins and VPN up, every lane has three or more decision-free slices queued, foreseeable decisions pre-answered or given defaults, a restart timer armed for the next usage reset, and gates detached with status files.

## Usage

Check `tools/usage_pace.py` at each slice boundary. Over pace: hold a lane and move routine planning down a tier. Start strongest-tier slices in the evening so a usage reset falls inside the night, where the restart timer recovers it.

## State, log and lessons

- `STATE.md` holds only what is true now: at most 700 words, rewritten fresh, never appended.
- `LOG.md` gets one dated line per event. Grep it; never read it whole.
- `LESSONS.md`: each lesson names the script, hook, test or skill it changed. A lesson with no code change gets one line in this file and replaces another.
- Clear your context when the owner asks, or at the reset line (50 percent of your context window unless the owner sets another). The status line (`tools/context_meter.py`) measures it and the after-tool-call hook (`tools/context_reset_hook.py`) tells you when. Then follow the `coord-restart` skill: hand off, commit, and run `tools/coord_reset.sh`, which refuses a stale handoff and clears the session when it is idle.
