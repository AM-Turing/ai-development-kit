---
name: start-slice
description: Use when starting, resuming or closing one slice of work (a single behavior change) from a brief or task packet, solo or as a lane. Not for coordinating several lanes.
---

# Start, build and close one slice

A slice is the smallest change that can be built, tested, reviewed and released on its own.

## 1. Record where you are
Run `tools/lane_close.sh LANE SLICE_ID START` (solo work uses lane `solo`). It marks where this slice's token count begins.
Run `git status --short; git rev-parse --abbrev-ref HEAD; git rev-parse --short HEAD`. Note any uncommitted or untracked files and preserve them. Check you are in the worktree and on the branch the brief names. If not, stop and say so.

## 2. Read, in this order, and nothing else yet
1. `AGENTS.md` (priorities and nonnegotiables first).
2. `STATE.md`.
3. The brief or task packet.
4. Only the source files and tests it names.

State your model and effort in your first line. If they differ from the brief, say so.

## 3. Size it before you start
Estimate what reading the slice in will cost ("reading N files, about X k tokens"). If the estimate passes 100k, or the slice needs more than about 8 production files, more than one new gate, or an open design answer, stop and propose a split instead of starting.

## 4. Freeze the contract
If no contract exists, write one from `docs/templates/task.md` and commit it before any code. Owned paths are a fence: list anything outside it in the close instead of touching it.

## 5. Build test first
Write the new test. Run it and see it fail for the right reason. Make the change. Run it and see it pass. Commit in small steps, one logical change each, files staged by name.

## 6. Verify
Run `tools/affected_tests.sh . BASE HEAD` and run each listed file, one per call, with output to a file:
`python3 -m pytest FILE -q > $LANE_ROOT/LANE/run.log 2>&1; tail -n 20 $LANE_ROOT/LANE/run.log`
Read the failed count before anything else. Never filter it out. A failure is noise only if it passes 3 of 3 alone. Do not run the full gate unless the brief names it.

## 7. Stop rules
Stop at about 80 tool calls or about 140k context, at a point where tests pass, and write `docs/templates/early-stop.md` at the top of the brief. Two repair rounds at most; a third goes to the owner as a decision.

## 8. Decisions
Do not ask and wait. Record each question with `tools/decisions.py add` (recommendation, options, what it assumes, default) and keep working on everything that does not depend on it.

## 9. Close
1. Commit. Tree clean.
2. `tools/lane_close.sh LANE SLICE_ID DONE` (or `UNFINISHED` or `HOLD`). Solo work uses lane `solo`.
3. Write the result packet (`docs/templates/result.md`) at the top of the brief, or in chat when solo. Keep it under 300 words: numbers and file names, no recap of the brief. The coordinator's check fails a longer one.
4. Solo: rewrite `STATE.md`, add one line to `LOG.md`, run `python3 tools/ctxbudget.py check STATE.md`.
5. Stop and wait. Do not start the next slice unasked.
