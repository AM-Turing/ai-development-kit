# 3. Weekly work

Three short sessions a week keep the project from slowly getting expensive: a budget at the start, a walk in the middle, and a cleanup at the end. Solo projects need the Friday list most; the rest applies once lanes run.

## Start of the week (at the usage reset), 10 minutes

### Set the week's usage budget

Read the weekly figure from your plan's usage page right after the reset. Decide the reserve (about 10%) and the daily target:

```bash
python3 tools/usage_pace.py --used 0 --reset "NEXT_RESET_DATE HH:MM" --reserve 10
```

Write the daily target and the lane count into `STATE.md` under Now.

Why: deciding at 80% is too late. A previous project spent one free reset on four lanes, which bought a big week followed by stalls and a two-lane cap. A daily target set at the reset keeps the pace even.

### Line up the week's slices

Check that the queue for each lane holds work that needs no decision from you: test-only fixes, docs checked against the code, design drafts that stop for a decision at the end, measurements with no product change.

Why: a lane that closes and finds nothing queued waits for you, and you are often asleep or at work.

## Midweek, 30 to 45 minutes

### Walk one flow end to end from a fresh install

Pick the flow under the most work. Install from scratch, with made-up data, and go through it the way a new user would, following `docs/flows/FLOW.md`. Report what you find in chat; the coordinator logs it.

Why: a passing test suite is necessary, not sufficient. Accept work by scenario: "a new user can do X from a fresh install".

## Friday, 30 minutes

Run these in order. Each step makes the next one cheaper.

### 1. Clean up the records

```bash
python3 tools/ctxbudget.py compact LOG.md archive/ --keep-days 14
python3 tools/ctxbudget.py check STATE.md
python3 tools/decisions.py sweep
```

Anything open longer than three days gets closed, asked again once with a default, or withdrawn.

Why: files every session reads must stay small, and old open questions quietly block work. On a previous project the handoff grew to 889 KB, every restart paid to re-read it, and a weekly sweep would have caught 7 stale questions.

### 2. Find the flaky tests

```bash
python3 tools/gate_failures.py results/*gate*.md "$LANE_ROOT"/coordinator/*.md
```

For each candidate: run it alone three times. If it passes 3 of 3, add it to `tests/quarantine.txt`, open an issue for it, and get it fixed or split.

Why: of 139 full gates on a previous project, 103 had at least one failure, at about 51 minutes each: roughly 118 gate-hours. Most came from one or two load-sensitive tests.

### 3. Turn this week's lessons into code

Open `LESSONS.md` (or your notes for a solo project). For each lesson, ask "which script, hook, test or skill changes?" and change it:

- a "remember to also run X" becomes a line in `tests/affected_rules.txt`;
- a shell habit becomes a rule in `tools/block_bash_patterns.py` with a case in `run_hook_tests.py`;
- a dialog a watcher missed becomes a line in `tools/dialog_patterns.txt`;
- a procedure with more than three steps becomes a skill;
- anything else becomes one line in `AGENTS.md` that replaces another line.

Check the size of the rule files afterwards:

```bash
python3 tools/ctxbudget.py words AGENTS.md --max-words 1500
python3 tools/ctxbudget.py words CLAUDE.md --max-words 200
```

Delete any rule a script now enforces, and any rule whose reason has gone.

Why: this is the single habit that would have saved the most time on a previous project. Your costliest pattern was answering an incident with a sentence. Each sentence was right on its own terms, but none came with a size limit or the script that would have made it stick, so the prompt grew sixfold and the same mistakes came back.

### 4. Check size budgets

```bash
python3 tools/module_health.py src --baseline tests/module_health_baseline.json
```

Anything new or grown past its limit gets a slice to split it.

Why: files an agent can read whole are cheaper and get fewer mistakes. Failing on growth stops the problem while it is small.

### 5. Read the CI result (Private Business GitLab products)

The weekly pipeline runs early Friday. Open it in GitLab, read the gate artifact, and compare it with your local gate. A difference between the two usually means something on your machine is leaking into the result.

Personal GitHub products have no CI; the local gate is the record.

Why: CI is the weekly second opinion. It never blocks a merge, but it catches "works on my machine".

### 6. Review the routing

Look at which models ran this week (the `Usage:` line in each close) and what each slice cost (the token fields on its close line):

```bash
grep -h " CLOSE " $LANE_ROOT/*/status.log | grep -oE "lane=.*tokens_out=[0-9]+" | awk -F'tokens_out=' '{print $2, $0}' | sort -n | tail -n 5
```

Anything on the strongest model that did not need it moves down a tier. A slice that needed two repair rounds on a mid model may have needed the strongest one. A slice whose output tokens are several times its neighbors' usually ran at too high an effort, read too much, or wrote long reports: check which before changing the model.

Why: the strongest tier costs several times the small one. Running tests or drafting docs on it is the most common avoidable cost in agent work.

If skill selection was wrong or a skill changed, explicitly invoke `writing-skills` to audit the affected entries and compare a failing prompt with a neighboring task. Keep the findings separate from product gate results.

## Monthly

- Restore one backup to a scratch location and check it works.
- Update dependencies; remove unused ones.
- Read `tools/dialog_patterns.txt` against your current tool versions; approval wording changes.
- Run `bash tools/preflight.sh` again.
