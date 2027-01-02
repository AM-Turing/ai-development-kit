# 2. Daily work

The Solo track is the loop for one agent session working through slices. The Multi-lane track is the rhythm of a day when a coordinator runs two to four lanes, some of them overnight.

## Solo track

### Start a session fresh

Start a new session for each slice. Do not continue yesterday's conversation.

```bash
cd ~/projects/PRODUCT && claude --model sonnet      # or: codex
```

Then ask: "Use the start-slice skill. The slice is: ONE SENTENCE." The skill makes the agent record the branch and uncommitted files, read `AGENTS.md`, `STATE.md` and the contract, and nothing else yet.

Why: the model forgets everything between sessions, and quality drops as the context fills. A fresh session with a short brief beats a long one that has seen everything.

### Write the contract before the code

If the slice has no contract, the agent writes one from `docs/templates/task.md` and commits it first. Read it. Check the owned paths, the acceptance criteria and the test that proves it. If it does not fit on a page, split it.

Why: a contract settles "is it finished?" before anyone argues about it, and it stops "while I was there" changes. Agents can produce 2,000 changed lines in minutes; reviewers find fewer defects once a change passes a few hundred lines.

### Let it build, test first

The new test must fail before the change and pass after. The agent runs only the tests `tools/affected_tests.sh` picks from the diff, not the full suite on every edit. With `AFFECTED=near` in front it leaves out the tests found only through an import, which makes the list much shorter; the batch gate still runs everything. Use the full list for security, stored data, backup and restore.

The agent runs them with the `run-tests` skill, which calls `tools/run_modules.sh`: put the module names in a file, then `tools/run_modules.sh WORKTREE MODULES LOG 3`. The script applies the address cap, the memory-scope cap for browser modules and the modules you list in a memory-scope file, a 30-minute timeout, and your test guard folder on `PYTHONPATH`. Copy `tools/run_modules.conf.example` to `tools/run_modules.conf` and set `TEST_GUARD` and `MEMORY_SCOPE_FILE` once per machine; briefs then never repeat caps. `tools/run_modules.sh --alone WORKTREE MODULE LOG 3` reruns one module three times. It needs `prlimit`, `systemd-run` and `timeout`.

Why: a test that never failed may not test anything. Picking tests from the diff replaces "remember to also run X". On a previous project, hand-written test lists that were wrong or incomplete were a leading cause of the 99 acceptance runs that failed.

### Check the result yourself

When the agent says it is done, look at the evidence:

```bash
git log --oneline -5 && git status --short
bash tools/check_close.sh . "$(git branch --show-current)" HEAD "$LANE_ROOT/solo/run.log"
```

Read the failed and skipped counts in the log. Read the diff.

Why: "done" is a sentence the model wrote. On a previous project, checking closes against evidence caught false claims, screenshots that never existed and tests that skipped silently.

### Get an outside review for anything that matters

For security, data, money or anything users rely on:

```bash
codex exec --sandbox read-only "Use the outside-review skill on BRANCH against main. Contract: docs/slices/SLICE.md."
```

Fix only the blockers. One repair round; a second needs new evidence; a third comes to you as a decision.

Why: a different model family has different blind spots. A cap on repair rounds stops endless patching. When the same kind of problem comes back twice, the design needs to change.

### Close the slice

The agent closes with `tools/lane_close.sh solo SLICE DONE`, rewrites `STATE.md`, adds one line to `LOG.md`, and stops. Run the gate once at the end of the day or before merging:

```bash
bash tools/gate.sh results/gate.md; tail -n 5 results/gate.md
```

Why: the full gate is slow, so it runs at boundaries, not after every edit. `STATE.md` rewritten at the end of each slice means tomorrow's fresh session starts from the truth.

### Answer questions once a day

```bash
python3 tools/decisions.py digest
python3 tools/decisions.py reply "4 rec, 5 B"
```

Before a quick "as recommended", read the "assumes" line. If it is missing or wrong, ask "what does this assume?" first.

Why: on a previous project you took the recommendation 75% of the time, but 16 of 24 amendments came within a day of the decision they changed. The asks were missing context, and a two-minute answer to an incomplete question cost a day of rework.

## Multi-lane track

### Morning, about 10 minutes

```bash
cat ~/morning-report.md
```

Clear the "Needs you" list first, top to bottom: dialogs and permission prompts waiting in a pane, closes waiting for approval, decisions that never default, unpushed work.

Why: everything on that list is blocking a lane. A permission prompt left overnight cost 9 to 30 hours each time it happened on a previous project (six times).

### Let the coordinator run the lanes

The coordinator validates each close (`validate-close` skill), restarts lanes (`restart_lane_if_idle.sh`), and merges batches (`merge-batch` skill), once you have approved each visible slice by name. Beside the gate it runs the changed tests and the tests that read changed documents, so a failure there shows early. Lanes close with one machine-written line, and token-free watchers wake the coordinator.

Your job during the day is the two items below. Stay off the critical path for everything else.

Why: on a previous project the operator was on the critical path for image approvals, permission prompts, logins and 27 decisions still open at the end. Each of those stopped a lane until a person came back.

### One decision window

At your chosen time, the coordinator sends one digest (`tools/decisions.py digest`). Answer it in one sitting, by id:

```
12 rec, 13 B, 14 hold, 15 rec but keep the old flag for one release
```

Only items that never default, or that idle two or more lanes, come to you between digests.

Why: every question carries a deadline and a default, so silence is a decision instead of a stall. Answering by id removes "yes to both" confusion.

### Walk the product, 20 to 30 minutes

Use the product the way a user would, on a scratch install with made-up data. Tell the coordinator what you found, in your own words, in chat. It logs, classifies and queues each finding. You never write notes or take screenshots.

Why: tests prove the code does what the tests say. Walking the flow proves it does what a user needs. Defects found in week two cost a fraction of those found in week seven.

### Before you leave the machine, 5 minutes

Run through this list every time you step away for more than an hour, and always before bed.

1. No dialog or permission prompt is open in any pane. Check each pane; the watchers flag new ones.
2. Logins and the VPN are up and will stay up: `git push --dry-run` works, or you accept "local commits only tonight". Then run `tools/owner_away.py on --hours 10`: a permission prompt is refused and the coordinator goes on, in place of waiting for you until the morning. Run `tools/owner_away.py off` when you are back.
3. Every lane has three or more slices queued that need no decision from you. Lanes blocked on a decision hold.
4. Decisions you can foresee are answered now, or carry a default and a deadline. Pre-answer the five usual ones: merge a validated tip (yes, or local only); a new screen or changed behavior waiting for your approval (lane continues, merge waits); one more repair round after a failed review (yes once, then the fallback); scope creep found mid-slice (no, log it); anything touching security or data migration (hold that lane only).
5. A restart timer is armed for the next usage reset:
   ```bash
   for L in a b c; do
     tools/restart_at_reset.sh "11:00pm" tools/restart_lane_if_idle.sh dev:lane-$L \
       prompts/lane-restart-$L.txt "$LANE_ROOT/$L/restart.log"
   done
   systemctl --user list-timers --all --no-pager
   ```
6. Gates and long runs are detached with status files (`tools/gate_chain.sh` under `setsid nohup`).
7. Tell the coordinator when you will be back, and that no question dialog may be opened before then.

Why: an unattended agent stops at the first thing that needs a person and waits until morning. A coordinator paused with nothing to wake it cost about 100 idle lane-hours on a previous project; a question dialog left open cost about 7 hours with three lanes idle; a usage reset with no restart cost about 11 hours.

### Check usage at slice boundaries

```bash
python3 tools/usage_pace.py --used 46 --reset "2026-12-27 11:00" --lanes 3
```

Over pace: hold a lane and move routine planning to a cheaper model. Under pace: start a strongest-model slice in the evening, so a short-window reset falls in the night where the timer recovers it.

Why: lane count on the previous project followed urgency (four lanes, then two, then three, then holds) and three times ended with lanes idle at a limit.
