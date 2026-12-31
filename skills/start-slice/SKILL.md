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
For a new contract, fill the Reuse field in `docs/templates/task.md` before freezing. Search only permitted inputs. If access is insufficient, record the gap. External lookup is optional and requires permission and public terms. A search never authorizes installation or a new dependency. Commit the contract before code when authorized.

For an existing contract, follow its reuse decision. Report conflicts to the contract owner before changing direction. Keep work inside owned paths and list unrelated findings in the close.

## 5. Build test first
Follow `test-driven-development` for each behavior and `run-tests` for test execution. Preserve existing work. Commit in small steps, one logical change each, files staged by name.

## 6. Verify
Use `verification-before-completion` on the final tip before claiming success. Use `judge-failures` for failed or skipped modules and `systematic-debugging` for unexpected failures within scope. Recheck after repairs. Report missing proof in the result packet.

When independent review is required, use `requesting-code-review` to prepare the brief and `receiving-code-review` when findings arrive. Respect the assigned reviewer and repair limits. Reverify any changed tip before closing.

## 7. Stop rules
Stop at about 80 tool calls or about 140k context, at a point where tests pass, and write `docs/templates/early-stop.md` at the top of the brief. A second repair round requires new evidence and a chosen fallback. Before a third, stop the repair and send the owner a decision.

## 8. Decisions
Do not ask and wait. Record each question with `tools/decisions.py add` (recommendation, at least one alternative, a pro and a con for each option, impact on the product and on the timeline, what it assumes, default) and keep working on everything that does not depend on it.

## 9. Close
1. Commit. Tree clean.
2. `tools/lane_close.sh LANE SLICE_ID DONE` (or `UNFINISHED` or `HOLD`). Solo work uses lane `solo`.
3. Write the result packet (`docs/templates/result.md`) at the top of the brief, or in chat when solo. Keep it under 300 words: numbers and file names, no recap of the brief. The coordinator's check fails a longer one.
4. Solo: rewrite `STATE.md`, add one line to `LOG.md`, run `python3 tools/ctxbudget.py check STATE.md`. If the slice builds a local Markdown ticket and its proof holds, use this form: `validated SLICE_ID (FEATURE/NN, all|part) at TIP: accepted`. Write `all` only when every criterion of the ticket is met. As a lane, leave that line to the coordinator.
5. Stop and wait. Do not start the next slice unasked.
