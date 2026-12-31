---
name: judge-failures
description: Use when a test run has a failed or skipped module, before you call a failure noise, old, or yours, and before you write the close.
---

# Judge failures

Do not write your own rerun script or notes. One script answers the three questions for every failed module: does it pass alone, does it also fail at the base, and what did each skip say.

## Run it
After `tools/run_modules.sh` wrote its log:
```
tools/judge_failures.sh WORKTREE BASE $LANE_ROOT/LANE/run.log $LANE_ROOT/LANE/judge.md
```
BASE is the commit your slice started from. The script reruns each failed module alone 3 times at your HEAD, runs it once at BASE in a copy under the report's folder, and writes `judge.md`. It never touches your worktree. It exits 0 when nothing is NEW, 1 when anything is NEW, and 2 when an argument is wrong.

## What each verdict means
- **NEW**: it passes at BASE and fails at HEAD, or the test file is not at BASE. Your slice broke it. Fix it, then run the module again. The slice does not close with a NEW line.
- **INHERITED**: it fails at BASE too. You did not break it. Name BASE in the close, and do not fix it unless the brief says to.
- **NOISE**: it passed 3 of 3 alone. Only then may you call it noise. Say it passed 3 of 3 alone.
- **UNPROVEN**: a test that failed in the run was skipped, or did not run, in a rerun (alone or at BASE), so the rerun proves nothing. The usual cause is a program missing from PATH. The line names the test, the skip reason and what to do. Fix the cause, run the script again, and do not write noise, old or yours until the verdict changes. The script exits 1. A module that failed without naming a test (an import error, a timeout, a crash) is judged by the three rules above. A test that was already skipped in the run changes nothing.

Each line ends with the path to the module's full output. Read that file before you decide what to do.

## Skips
The report lists skips by module and reason, with counts. A skip with no reason you can explain goes in the close as a question, not as a pass.

## In the close
- Paste the report's lines for failed modules, or write "no failed modules".
- Give each skip group with its reason.
- Name BASE for every INHERITED line.
- Never use the words noise, flaky or pre-existing without a verdict line behind them.

Read the failed count first, and do not filter the run log before you do.
