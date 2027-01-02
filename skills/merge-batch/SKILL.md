---
name: merge-batch
description: Use when one or more validated lane tips are ready to join main. Coordinator only, and only if the owner granted merge authority in AGENTS.md.
---

# Merge a batch

You work in the planning repository. The merge, the gate and `main` all live in the product repository, so every step below names it: `PRODUCT` is its path from `PROJECTS.md`, `N` is the batch number, and `WT` is the absolute path of a new folder `wt-batch-N` beside the lane worktrees (`worktree_root` in `lanes/lanes.conf`), outside the product checkout.

1. Check authority: the planning `AGENTS.md` must say the coordinator may merge. If not, write the batch up for the owner and stop.
2. Make a batch worktree of the product from its local `main`:
   `git -C PRODUCT worktree add WT -b batch/N main`
3. First check approvals: for each slice that changes anything the owner sees, grep `LOG.md` for the line with the owner's approval that names that slice. An approval of one slice never covers a later slice built on it, and a tip carries every slice under it. No line: leave the tip out and ask. Put each approval's time in the merge message.
   Then merge each validated tip there: write the message to a file in your temp folder, then
   `git -C WT merge --no-ff TIP -F FILE`.
   If a tip was built on an old `main`, send it back for a slice that merges `main` first.
4. One full gate a day, overnight: collect the day's accepted tips in one batch. A second gate on one day needs the owner's word. Run it detached, from inside the batch worktree, one at a time:
   `cd WT && setsid nohup bash tools/gate_chain.sh $LANE_ROOT/coordinator/batch-N/gate.status tools/gate.sh > /dev/null 2>&1 < /dev/null &`
   Beside the gate, run ahead the modules most likely to fail, so a failure shows in minutes and not at the end of the gate: the test modules the batch changed, and those that name a changed document. In WT, with `T` a folder in your temp folder:
   `git diff --name-only main...HEAD | grep -vE '^(src|tests)/' | xargs -rn1 basename | grep -vx README.md | sort -u > T/names`
   `{ git diff --name-only --diff-filter=d main...HEAD -- 'tests/test_*.py'; grep -lFf T/names tests/test_*.py; } | xargs -rn1 basename -s .py | sort -u > T/ahead.mods`
   `tools/run_modules.sh WT T/ahead.mods T/ahead.log 4`
   No import leads to a test that only reads a document, so `tools/affected_tests.sh` can miss it. Never edit WT while the gate or this run reads it.
   Then wait without polling: `tools/wait_for_done.sh $LANE_ROOT/coordinator/batch-N/gate.status "ALL DONE|CHAIN STOPPED" 14400`.
5. Read the summary, `$LANE_ROOT/coordinator/batch-N/gate.md`: counts, every FAIL and HINT line, the exit code. A failure is noise only if that file passes 3 of 3 alone on the tip. Anything else goes back to its lane.
6. Green: fast-forward the product's `main` to the batch tip: `git -C PRODUCT merge --ff-only batch/N`. Push only if the owner granted it, and dry-run the push first.
7. Write one line in the planning `LOG.md`, update `STATE.md` Now, and note any product named under "other products affected" so its owner lane re-runs its standing set.
8. Remove the batch worktree: `git -C PRODUCT worktree remove WT`.
