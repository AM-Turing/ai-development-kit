# Lane rules

These limits hold for every lane and every slice. A brief does not repeat them. It names only what differs, such as a context limit other than the default. Edit this file for your project; `tools/brief_check.py` warns when a brief restates what it holds.

## Never run
- `systemctl`, `git tag` (even to read), `git stash`, `git worktree`, `git push`.
- Anything that contacts the live service at its real address. Use a scratch port.

## Never do
- Merge to main, publish, create an artifact, message anyone, or touch anything live.
- Write a heredoc, run `sed -i`, or pass `python -c` a double-quoted string. Write the file with the file tool into your temp folder and run it.

## Commits
- `git commit -F FILE`, with a fresh message file each time and a subject no earlier commit has.
- Stage files by literal path. Before you commit, check `git diff --cached --name-only` lists only your files.

## Deleting
- Delete only files you created, by literal path, with `tools/lane_rm.sh LANE NAME`.

## Context limit
- At the context percentage the brief names, commit what is done, write the hand-off at the top of the brief, run `tools/lane_close.sh LANE SLICE UNFINISHED`, and stop.
- With no percentage named, stop at about 80 tool calls or 140k tokens, at a point where tests pass.

## Where things are held
- Running tests: the run-tests skill. Judging failures and skips: judge-failures. Joins: join-branches. Pages the owner sees: owner-pages.
- Time stamps: `tools/stamp.sh`, never your memory.
