---
name: validate-close
description: Use when a lane or worker reports a slice as done, unfinished or held, before accepting or merging it. Coordinator only.
---

# Validate a lane close

Accept nothing on a report alone. Agents write plausible text; only tool output is evidence.

1. Archive the brief and its packet before anything else, so a new brief cannot go over them: `tools/archive_briefs.py LANE` (add `--planning PLANNING` when the script is not in the planning folder). It exits 1 and names the lane when there is no result packet; send the slice back to write one. Then read the close line: `tail -n 1 $LANE_ROOT/LANE/status.log`. Read the result packet at the top of the brief.
2. Mechanical check:
   `tools/check_close.sh --packet PLANNING/lanes/LANE/BRIEF.md --base BASE WORKTREE BRANCH TIP LOG FILES...` (BASE: the commit the brief says to start from; FILES relative to WORKTREE)
   Add `--affected CHAIN_BASE`: it fails when a module `tools/affected_tests.sh` lists for CHAIN_BASE..TIP has no result in LOG. CHAIN_BASE is the last commit a gate passed or whose own list ran in full, so for a slice built on an unmerged slice it is the first slice's base. Name each further log with `--ran LOG2`.
   Put `AFFECTED=near` in front when the brief asked for the near list, so the same list is checked.
   Pass every file the close names. Any FAIL sends the slice back with the FAIL lines quoted. An over-long packet goes back to be cut, not read.
   Note the token fields on the close line. A slice that used several times the tokens of similar slices goes in the digest with the reason, if you can see one.
3. Read the source diff by hand: `git -C WORKTREE diff BASE TIP -- src/`. Read security, concurrency, transport and data changes line by line. Spend your time here; step 2 already did the mechanical checks.
4. Rerun the tests yourself, detached, with a log:
   `tools/affected_tests.sh WORKTREE BASE TIP` and run each file listed, with `AFFECTED=near` in front when the brief asked for the near list. Check each file exists first.
   Only a finding that could lose data, break security or stop a main feature sends a slice back for a repair, whatever level a review gave it. The others go on the follow-up list for a bundled slice.
5. Compare the close to the brief: same model, all items done or explained, nothing outside the owned paths, other products affected named.
6. Wording changes: the close says the humanizer skill was used. Small wording fixes get no page of their own: put them, before and after, in one daily list for the owner. A new screen or changed behavior: build a change page (a numbered list of every change, and a view marking each one: highlighted words or outlined elements; terminal text before and after for a command-line change) with `tools/owner_page.py SPEC.json OUT_DIR` from a spec (copy `tools/examples/change-page.json`), check it with `tools/owner_page.py --check OUT_DIR CHECK_DIR` (needs Pillow) and look at every part listed in `CHECK_DIR/LOOK.txt`, publish it as a private artifact (`--files OUT_DIR` lists what to send), put it in the next digest; merge after approval. A bare BEFORE/AFTER pair is not reviewable.
7. Record what the close raises with `tools/decisions.py add`.
8. Result: write one line in `LOG.md` ("validated SLICE_ID at TIP: accepted / sent back: reason") and update the Lanes table in `STATE.md`.
   For a slice of a local Markdown ticket, name the ticket: `validated SLICE_ID (FEATURE/NN, all|part) at TIP: accepted`. FEATURE is its folder in `.scratch/`. Write `all` only when the accepted slices together meet every criterion of the ticket, otherwise `part`. `tools/ticket_graph.py` reads this line, so put a comma, a period or a bracket after `accepted`, and one slice on a line.
9. Restart the lane on its next slice with `tools/restart_lane_if_idle.sh`, then run `tools/watch_lane.sh LANE PANE` as a background task of your session, so a close or an open dialog wakes you (with `setsid` it only sends a desktop notice).
