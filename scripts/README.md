# The tools

Installed into each repository as `tools/`. Every tool prints its usage with `--help` (Python) or with no arguments (bash), exits non-zero when something is wrong, and uses only Python's standard library, bash, git, tmux and systemd. Each file's header says why it exists and which performance loss it prevents.

| Tool | What it does | When you use it |
| --- | --- | --- |
| `block_bash_patterns.py` | Hook that blocks shell commands that are always wrong, for Claude Code, Codex and Gemini | Installed once; runs on every shell call |
| `block_large_reads.py` | Hook that blocks reading a file over 256 KB whole; says to grep, then read a range | Installed once; runs on every read and shell call |
| `run_hook_tests.py` | Replays 54 sample calls through the hook | After installing or editing the hook |
| `ctxbudget.py` | Word budgets and freshness for STATE.md, prompts, rule files, result packets (`packet`) and reviews (`review`); moves old log lines to an archive | Every restart; every close and review; Friday cleanup |
| `decisions.py` | The decision register: add, answer by id, digest, apply defaults, sweep | Every question; daily digest |
| `affected_tests.sh` | Test files a change needs, worked out from the diff | Every slice |
| `gate.sh` | The full local gate (pytest, unittest or your own command, set in `tests/gate.conf`), with flaky tests run alone and last | Once per batch or end of day |
| `gate_chain.sh` | Runs gates detached, one at a time, skipping finished ones | Any long run |
| `wait_for_done.sh` | Waits for a line in a file or for a process, at no token cost | Waiting on a gate |
| `gate_failures.py` | Which test files fail gates most; quarantine candidates | Friday |
| `check_close.sh` | The mechanical check of a "done": commit, clean tree, log, named files, and with `--packet` the result packet's size | Every close |
| `lane_close.sh` | Writes the one machine-readable close line, with the tokens the slice used; `START` marks where a slice begins | Start and end of every slice |
| `session_tokens.py` | Tokens the Claude Code and Codex sessions in one folder used since a time | Called by `lane_close.sh`; any time you want a count |
| `lane_rm.sh` | Deletes temp files inside a lane's own folder only | Instead of `rm` |
| `watch_lane.sh` | Wakes on a close line or on a dialog needing a person | After every lane restart |
| `restart_lane_if_idle.sh` | Restarts a pane only if it is idle with no dialog open | Restarts and timers |
| `restart_at_reset.sh` | Arms a systemd timer for just after a usage reset | Before you leave the machine |
| `morning_report.py` | Overnight summary with tokens per lane (and cost, with `--prices`), ending in a numbered "Needs you" list | Every morning (cron) |
| `usage_pace.py` | Weekly usage against a straight-line plan, with a lane suggestion | Monday; slice boundaries |
| `module_health.py` | File and function size budgets; fails on growth | Friday; CI |
| `page_budget.py` | Page asset weight for web products | Friday; CI |
| `neutrality_scan.py` | Finds your stored machine and account names (kept as hashes) | Setup; before publishing |
| `aar_metrics.py` | Measured numbers for the after-action report | Wrap-up |
| `preflight.sh` | Checks the machine has what the kit needs | Setup; monthly |

`dialog_patterns.txt` and `busy_patterns.txt` hold the screen wording the watchers and restart script look for. Add a line when a tool's wording changes.
