---
name: merge-batch
description: Use when one or more validated lane tips are ready to join main. Coordinator only, and only if the owner granted merge authority in AGENTS.md.
---

# Merge a batch

1. Check authority: `AGENTS.md` must say the coordinator may merge. If not, write the batch up for the owner and stop.
2. Make a batch branch from local `main` in your own worktree: `git worktree add ../wt-batch-N -b batch/N main`.
3. Merge each validated tip: write the message to a file in your temp folder, then `git merge --no-ff TIP -F FILE`. If a tip was built on an old `main`, send it back for a slice that merges `main` first.
4. Run the full gate detached, one at a time:
   `setsid nohup bash tools/gate_chain.sh $LANE_ROOT/coordinator/batch-N.status tools/gate.sh > /dev/null 2>&1 < /dev/null &`
   Then wait without polling: `tools/wait_for_done.sh $LANE_ROOT/coordinator/batch-N.status "ALL DONE|CHAIN STOPPED" 5400`.
5. Read the summary (`gate.md`): counts, every FAIL line, the exit code. A failure is noise only if that file passes 3 of 3 alone on the tip. Anything else goes back to its lane.
6. Green: fast-forward local `main` to the batch tip. Push only if the owner granted it, and dry-run the push first.
7. Write one line in `LOG.md`, update `STATE.md` Now, and note any product named under "other products affected" so its owner lane re-runs its standing set.
8. Remove the batch worktree: `git worktree remove ../wt-batch-N`.
