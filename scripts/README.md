# The tools

Installed into each repository as `tools/`. Every tool prints its usage with `--help` (Python) or with no arguments (bash), exits non-zero when something is wrong, and uses only Python's standard library, bash, git, tmux and systemd. Each file's header says why it exists and which performance loss it prevents.

| Tool | What it does | When you use it |
| --- | --- | --- |
| `block_bash_patterns.py` | Hook that blocks shell commands that are always wrong, for Claude Code, Codex and Gemini | Installed once; runs on every shell call |
| `block_large_reads.py` | Hook that blocks reading a file over 256 KB whole; says to grep, then read a range | Installed once; runs on every read and shell call |
| `run_hook_tests.py` | Replays the sample calls through the hook and prints PASS or FAIL for each | After installing or editing the hook |
| `skill_inventory.py` | Lists local skills, checks entry metadata and Markdown references, flags matching descriptions | Optional audit with `python3 tools/skill_inventory.py .agents/skills` |
| `ctxbudget.py` | Word budgets and freshness for STATE.md, prompts, rule files, result packets (`packet`) and reviews (`review`); moves old log lines to an archive | Every restart; every close and review; Friday cleanup |
| `stamp.sh` | Prints the time now in `KIT_TZ`; take every time stamp you write from it | STATE.md Updated, brief headers |
| `log_line.sh` | Appends one stamped line to LOG.md | Every LOG.md line |
| `stamp_on_write.py` | After-tool-call hook: when STATE.md, LOG.md, a `BRIEF.md` or a brief draft is written, checks its stamps and reports one ahead of the clock to the agent at once | Installed once as a `PostToolUse` hook with matcher `Write\|Edit\|MultiEdit` |
| `planning_precommit.sh` | Pre-commit hook for a planning repository: STATE.md passes `ctxbudget.py check`, and no staged STATE.md, LOG.md or brief has a stamp ahead of the clock (`ctxbudget.py stamps`) | Installed once as the planning repository's `pre-commit` hook |
| `decisions.py` | The decision register: add, answer by id, digest, apply defaults, sweep. In a planning repository it follows `decisions/REGISTER` to the product register in force, and it refuses a missing or empty register | Every question; daily digest |
| `ticket_graph.py` | Read-only. Says which tickets of a feature are done, blocked or ready, with the file and line that prove it, which ready ones can run at the same time, and which user stories still lack an accepted ticket. Done means an acceptance line in `LOG.md` that says `all`, with its commit in `--base`. Exit 1 when a ticket or a link is wrong, 2 for bad input. Local Markdown tickets only | Before you brief the next slice of a feature that has tickets, through the `coordinate-spec` skill |
| `ticket_evidence.py` | Reads the log, git and the lane briefs for `ticket_graph.py`. It is not a command | Never by hand; keep it beside `ticket_graph.py` |
| `affected_tests.sh` | Test files a change needs, worked out from the diff, including tests that import a changed module in a list or in parentheses, and tests that quote a sentence the change edits. Without `grep -P` it warns on stderr that those are missed | Every slice |
| `run_modules.sh` | Runs a list of unittest modules with the memory caps, a timeout and a log `check_close.sh` reads; `--alone` reruns one module K times to tell noise from a failure. Machine settings (test guard folder, memory-scope module list) come from `run_modules.conf` (see `run_modules.conf.example`) or the `TEST_GUARD` and `MEMORY_SCOPE_FILE` variables. Before each module it waits (`TMPGIT_WAIT` seconds, default 600) for a stray `.git` in or above the temp folder to go away, and marks any module that ran with one present as `tmpgit` on its log line | Every slice, through the `run-tests` skill |
| `judge_failures.sh` | Judges each failed module in a `run_modules.sh` log: reruns it alone 3 times at HEAD and once at BASE (a `git archive` copy), gives NOISE, INHERITED or NEW, and lists every skip with its reason. Exit 1 when anything is NEW | Any run with a failed or skipped module, through the `judge-failures` skill |
| `join_check.sh` | Read-only check of a join: each head reachable from the tip, the merge order (fewest conflicting files first), the files each merge conflicts on, and the files where the tip differs from Git's own merge outside those conflicts. Exit 1 when a head is not reachable or a file differs | Before and after joining branch heads, through the `join-branches` skill |
| `owner_page.py` | Builds a change page for the owner from a JSON spec (`owner_page.py SPEC.json OUT_DIR`; copy `examples/change-page.json`), renders it at 390 px and cuts each picture into parts of at most 200 KB and 1400 px, listed in `CHECK_DIR/LOOK.txt` (`--check OUT_DIR CHECK_DIR`; look at every part listed there; needs Pillow: `python3 -m pip install pillow`, and run it without a memory limit, since the headless browser needs its own), and lists the files to publish as an artifact (`--files OUT_DIR`) | Every visible change |
| `page_words.py` | Read-only. `page_words.py WORKTREE BASE TIP PATH...` prints the `words` entries `owner_page.py` reads (`label`, `before`, `removed`, `added`, `after`) from `git diff BASE TIP`: one per changed line, changed words split out, the line at TIP in the label, a file added or removed whole as one entry. Exit 2 with one line for a bad argument | A change page's before-and-after words, through the `owner-pages` skill |
| `gate.sh` | The full local gate (pytest, unittest or your own command, set in `tests/gate.conf`), with flaky tests run alone and last | Once per batch or end of day |
| `gate_chain.sh` | Runs gates detached, one at a time, skipping finished ones | Any long run |
| `test_tmp.sh` | Gives each `run_modules.sh` and `gate.sh` run its own short temp folder under `TEST_TMP_ROOT` (mode 700, set as `TMPDIR`) and removes it when the run ends, or later if a program of the run still uses it; `test_tmp.sh sweep` removes dead runs' folders and prints what is left. Nothing changes until `TEST_TMP_ROOT` is set | Runs it by itself; `sweep` by hand after a killed run |
| `wait_for_done.sh` | Waits for a line in a file or for a process, at no token cost | Waiting on a gate |
| `gate_failures.py` | Which test files fail gates most; quarantine candidates | Friday |
| `check_close.sh` | The mechanical check of a "done": commit, clean tree, log, named files, with `--packet` the result packet's size, and with `--base` repeated commit subjects | Every close |
| `commit_msg_check.sh` | Refuses a commit whose subject is already in the branch's history, the mark of a reused message file; `--range` checks a slice (used by `check_close.sh --base`). A repeat of a commit on another branch is not caught | Installed once as the `commit-msg` hook; every close |
| `lane_close.sh` | Writes the one machine-readable close line, with the tokens the slice used; `START` marks where a slice begins. With no `TIP` it uses the lane's worktree from `lanes/lanes.conf`, or the linked worktree you run it from, and says so on stderr | Start and end of every slice |
| `session_tokens.py` | Tokens the Claude Code and Codex sessions in one folder used since a time | Called by `lane_close.sh`; any time you want a count |
| `lane_rm.sh` | Deletes temp files inside a lane's own folder only | Instead of `rm` |
| `watch_lane.sh` | Wakes on a close line, on a dialog needing a person, when the lane's context reaches the hand-off line (exit 5, `CTX_LIMIT`, default 75), or when its pane is gone (exit 6) | After every lane restart |
| `restart_lane_if_idle.sh` | Restarts a pane only if it is idle with no dialog open; refuses (exit 5) a prompt, or a `BRIEF.md` it names, stamped ahead of the clock | Restarts and timers |
| `send_when_idle.sh` | Waits until a pane is idle with no dialog open, then types a prompt, or with `clear` restarts it | Scheduled reports; `coord_reset.sh` |
| `pane_lock.sh` | Lets one script at a time type into a pane; one lock file per pane under `LANE_ROOT` | Sourced by the two scripts above |
| `context_meter.py` | Claude Code status line: shows the context share and records it per session for the hook | Installed once as the `statusLine` command |
| `context_reset_hook.py` | After-tool-call hook: at the reset line (default 50 percent), tells the coordinator to hand off and run `coord_reset.sh`, a lane from `lanes/lanes.conf` to close `UNFINISHED` with a handoff, or a kit run as one session to hand off itself | Installed once as a `PostToolUse` hook with `--coordinator-pane SESSION:WINDOW`; user-level when there are lanes |
| `coord_reset.sh` | The coordinator's reset: refuses a handoff that is stale, over budget or uncommitted, then clears the session when idle and pastes `prompts/coordinator-restart.txt` | When the hook says so, or the owner asks |
| `restart_at_reset.sh` | Arms a systemd timer for just after a usage reset | Before you leave the machine |
| `morning_report.py` | Overnight summary with tokens per lane (and cost, with `--prices`), ending in a numbered "Needs you" list | Every morning (cron) |
| `owner_report.py` | The owner's morning or evening report as one phone page. `draft` writes a notes file with the facts and marks what a person must write; `build` reads every count again and refuses a field left as TODO | At each report time, with the owner-report skill |
| `usage_pace.py` | Weekly usage against a straight-line plan, with a lane suggestion | Monday; slice boundaries |
| `module_health.py` | File and function size budgets; fails on growth | Friday; CI |
| `page_budget.py` | Page asset weight for web products | Friday; CI |
| `neutrality_scan.py` | Finds your stored machine and account names (kept as hashes) | Setup; before publishing |
| `aar_metrics.py` | Measured numbers for the after-action report | Wrap-up |
| `preflight.sh` | Checks the machine has what the kit needs | Setup; monthly |

`dialog_patterns.txt` and `busy_patterns.txt` hold the screen wording the watchers and restart script look for. Add a line when a tool's wording changes.
