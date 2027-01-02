---
name: run-tests
description: Use when a brief or slice says to run tests, to rerun a failing module alone, or when you are about to write your own test runner script.
---

# Run tests

Use `tools/run_modules.sh`. It holds the memory caps, the timeout, the test guard and the log format. Do not write your own runner and do not type the caps by hand: a wrong cap fails modules that are fine.

## Pick the modules
1. Run `tools/affected_tests.sh WORKTREE BASE HEAD`. It lists the test files the diff needs. Put `AFFECTED=near` in front unless the brief says "full list": then it lists the changed tests, the tests named after a changed file, the tests that quote a changed sentence, the rules and the standing set. The batch gate runs the rest. A slice that touches security, stored data, backup or restore runs the full list. Use the planning repository's copy of the script: a product's copy may be older and not know `near`.
2. Add any module the brief names.
3. Put one module per line in a file in your lane temp folder, for example `$LANE_ROOT/LANE/modules.txt`. A line is `test_x` or `tests.test_x`. A `#` starts a comment.

## Run them
```
tools/run_modules.sh WORKTREE $LANE_ROOT/LANE/modules.txt $LANE_ROOT/LANE/run.log 3
tail -n 20 $LANE_ROOT/LANE/run.log
```
The last argument is how many modules run at once (default 3). The log has one line per module and a closing line such as `5 modules, 4 passed, 1 failed, 0 skipped exit=1`. Each module's full output is in `run.log.out/`, so read a failure there.

Read the failed count first. The exit code is 0 only when every module passed.

## Rerun one module alone
```
tools/run_modules.sh --alone WORKTREE tests.test_x $LANE_ROOT/LANE/alone.log 3
```
It prints `tests.test_x alone: P of 3 passed`. A failure is noise only if it passes 3 of 3 alone on the same commit.

## Rules
- Never wrap the script in `prlimit`, and never pipe an endless stream into it. It applies its own limits.
- A module runs in a memory scope, not under the address cap, when its name ends in `_browser`, it is in the memory-scope list, or its test file contains `CHROMIUM`, `real_browser` or `_browser`. The script chooses.
- Machine settings come from the first file it finds: the one `RUN_MODULES_CONF` names, `run_modules.conf` beside the script, then `~/.config/ai-development-kit/run_modules.conf`. If the script refuses because it finds no settings file, tell the coordinator. Do not edit the script and do not set `RUN_MODULES_NO_SETTINGS=1` yourself.
- With `TEST_TMP_ROOT` set there, each run gets its own `TMPDIR` under that folder and removes it at the end. A line that says a folder was kept names a program a test left running: end it, then run `tools/test_tmp.sh sweep`.
- The full gate is a different command. Run it only when the brief names it.

## Failed or skipped modules
Judge them with the `judge-failures` skill: `tools/judge_failures.sh WORKTREE BASE LOG OUT` reruns each failure alone, runs it at BASE, and lists every skip with its reason.

## In the close
Give the counts (modules, passed, failed, skipped), the exit code, and the log path. Give a reason for each skip. If a module failed, say whether it passed 3 of 3 alone.
