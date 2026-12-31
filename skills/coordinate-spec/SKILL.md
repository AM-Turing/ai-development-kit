---
name: coordinate-spec
description: Pick the next work for a feature that has local tickets. Says what can start now, what can run side by side, what blocks the rest, and which user stories still lack an accepted ticket.
disable-model-invocation: true
---

# Pick the next tickets of a feature

`to-spec` and `to-tickets` wrote the plan. This skill reads it, checks the evidence and recommends what to start. The coordinator decides, or you do when you work solo.

It only reads and recommends. It never starts a lane, writes a brief, accepts a slice, merges, or edits a ticket, the spec or `LOG.md`. Ticket labels, ticked boxes and a lane's own DONE are never proof that a ticket is done.

## Steps

1. Run the helper without paths to see what is ready. For solo work, PLANNING is the product and N is 1.
   ```
   python3 tools/ticket_graph.py --product PRODUCT --planning PLANNING --base COMMIT --feature FEATURE --capacity N
   ```
   - COMMIT is where the next slice would start.
   - N is the most lanes that may run at one time, from the planning `AGENTS.md`. If no file says it, ask.
   - Exit 1 lists wrong tickets or links. Report them with their files and stop. Exit 2 says which input is missing.
2. For each ready ticket, read the ticket and the code, and work out the paths it would change. Run the helper again with one `--paths FEATURE/NN=PATH,PATH` for each. Add `--hold FEATURE/NN=reason` for a ticket the owner wants to wait. These paths are your estimate, so say so in the report.
3. Take each ticket's state from the last run, even when the request says otherwise:
   - **Closed, but no `accepted` line:** it is not done. The next step is `validate-close`.
   - **Accepted, but not in this base:** name the commit. Start from the base the helper names, or merge first.
   - **Shares a path with a pick or a busy lane:** it waits until that work is accepted and in its base.
   - **Stale evidence:** say what changed and who should check it again.
4. Check the size of each recommended ticket against the slice limits in `AGENTS.md` or `start-slice`: about 8 production files, one new gate, no open design answer. If it is over a limit, propose slices in order. Each one works on its own and has its own paths. The pick is then the first slice. Its acceptance line says `part`, and only the last slice's says `all`.
5. Send each open choice to the `decisions` skill with your recommendation. Pick work that does not depend on the answer.

If you cannot run the helper, use the output you were given and write out the exact command to run next.

## Report

Lead with the picks and keep the whole report to one screen.

- **Start now:** for each pick, `FEATURE/NN`, the goal in one sentence, the lane, the base commit, the paths, and the proof that its blockers are done (the `LOG.md` line and commit).
- **Not now:** every other ticket, why, and what would free it. Put the one that holds up the most work first.
- **Still unproven:** user stories that are open, uncovered or not traced, and stale evidence.
- **For the owner:** open choices, each with a recommendation.

Then name the hand-off: `slice-brief` for a lane, or `docs/templates/task.md` for solo work. Put `FEATURE/NN` on the brief's `Issue:` line, where the helper looks for it.

Stop there. Run the skill again after each acceptance, merge or change to a ticket.
