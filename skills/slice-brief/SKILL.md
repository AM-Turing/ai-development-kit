---
name: slice-brief
description: Use when you write or rewrite a lane brief for one slice, before you restart the lane.
---

# Write a slice brief

A brief says what is new for this slice. Limits, test running, failure judging, joins and owner pages are held elsewhere. Point at them and stop.

## Steps
1. Start from `lanes/LANE-BRIEF-TEMPLATE.md`. Save it as `lanes/LANE/BRIEF.md`.
2. Take the stamp from `tools/stamp.sh`. Never estimate the time: a stamp ahead of the clock is refused.
3. Make the first line `**Brief TIME DATE for lane L: slice ID, one sentence**`. The ID must be the one the restart prompt names. A brief that names another slice sends the lane to the wrong work.
4. Write only what differs for this slice:
   - the goal, in one sentence;
   - the base commit, the worktree and the branch;
   - the owned paths, the fence the lane may not leave;
   - the ticket, if the slice builds one from `.scratch/`: put `FEATURE/NN` on the `Issue:` line, where `tools/ticket_graph.py` looks for it;
   - the contract, numbered, each item testable;
   - extra tests beyond what `tools/affected_tests.sh` lists;
   - the context limit, if it is not the default;
   - the decision IDs that apply.
5. Name the rules instead of restating them:
   - the project's lane rules file (`lanes/LANE-RULES.md`): forbidden commands, the live-service address, commit and delete rules, the hand-off.
   - run-tests, judge-failures, join-branches, owner-pages: how to run, judge, join and show.
6. Keep the Start line (`tools/lane_close.sh L ID START`) and the Close line (`... ID DONE|UNFINISHED|HOLD`). Both name the same ID as the first line.
7. Run the checker before the restart:
   ```
   tools/brief_check.py lanes/LANE/BRIEF.md --slice ID
   ```
   It exits 1 on a missing or wrong first line, a stamp ahead of the clock, a Start or Close line that does not name the ID, or no owned paths. It warns, and still exits 0, about text a skill or the rules file now holds, and about a brief over 700 words. A result packet above the brief is skipped. Fix every FAIL and read every WARN.
8. Read the first line of the saved file, then the restart prompt's slice ID. They must match.

## Words
Run the humanizer skill over any sentence the owner will read. Use American English.

## Do not
- Paste a command list from an older brief.
- Restate what a skill says. If a rule is missing from the skill or the rules file, add it there once.
