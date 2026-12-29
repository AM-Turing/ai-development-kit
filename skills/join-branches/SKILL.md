---
name: join-branches
description: Use when a brief tells you to join branch heads into one tip, and before you write the close of a join.
---

# Join branches

A join brief names the base, the heads, the owned paths, your context limit and any extra tests. This skill holds the rules every join shares. Do not ask the brief to repeat them.

## Order
Run `tools/join_check.sh -o OUT WORKTREE BASE TIP HEAD...` with the heads before you merge, and again at your final tip. It never changes the repository. It prints the order that puts the fewest conflicting files first, the files each merge conflicts on, and whether the tip differs from Git's own merge outside those files. It exits 0 when every head is reachable and nothing else differs, 1 when not, and 2 for bad arguments.

## Merge
Merge each head with `git merge --no-ff` and a fresh message file, in the script's order. Never touch main, other branches or other lanes' work.

## Keep both sides
- Keep every behavior of both sides.
- For each conflicted hunk, write one line in `conflict.md`: what each side meant, what you kept, and why.
- On a state-machine path, keep each side's checks and name them.
- Change no sentence. Where two approved texts meet, keep both and list where.
- A test fixed for the join keeps its assertions. List each fix with its reason.

## Limits
- Every pinned lint count ends at or below its pin. Lower a pin your fixes take below it. Never raise one. The brief names the tool and the rules.
- The size check exits 0 and its baseline is never edited. The brief names the command.
- A fix that needs more than about 15 new lines in one file stops the join. Close HOLD with the file, the lines and the options.

## Test
Use the run-tests skill. Judge each failure and skip with the judge-failures skill. A failure that also fails at a head's own tip is inherited: name that head.

## Close
- The three tips: base, your final tip and each head.
- The `join_check.sh` output. Say why each file it lists under "differs" is there: the join's own fixes, with their commits.
- `conflict.md`, the list of fixed tests and the lint counts.
- The test counts and exit codes, and the judge-failures report.
- Anything you found outside the owned paths, listed and not touched.
