# 1. Setup

Part A is done once per machine. Part B is done for every new project. Part C adds what you need when a project runs several lanes at once. Part D covers moving a project you already have onto the kit.

Every step says what to do, why, and the exact command.

## Part A: your machine (once)

### A1. Put the kit in its own git repository, and note where it lives

Keep the kit in a git repository of its own. If you cloned it, that is done. If you have it as a zip:

```bash
unzip ai-development-kit.zip -d ~/dev && cd ~/dev/ai-development-kit
git init -q && git add . && git commit -qm "ai-development-kit baseline"
```

Wherever it lives, you point to it once with `KIT` in step A4. Every command in these guides uses `$KIT`.

Why: the kit will change as each project teaches you something. With git, every lesson is a commit you can trace and undo.

### A2. Check the machine

```bash
bash scripts/preflight.sh            # run from inside the kit folder
loginctl enable-linger "$USER"
```

Fix every FAIL. WARN lines are optional tools.

Why: overnight restarts run on systemd user timers. Without "linger", those timers stop when you log out, and a lane that hits a usage limit at 8 PM sits idle until morning. That cost about 11 hours on one night of a previous project.

### A3. Install and sign in to two vendors' tools

Install Claude Code and Codex CLI and sign in to both. Gemini CLI and a local model runner are optional.

Why: the reviewer should be a different model family from the builder. Different families miss different things, and on a previous project the outside reviewer found real defects in almost every first pass.

### A4. Set three environment variables

Add these to `~/.bashrc`, then open a new terminal:

```bash
export KIT=~/dev/ai-development-kit            # where the kit repository lives (change to yours)
export KIT_TZ=America/New_York        # every timestamp the kit writes uses this zone
export LANE_ROOT=/tmp/agent-lanes      # each lane gets its own temp folder under here
```

Why: scripts never guess your time zone or temp folder, so nothing machine-specific ends up hard-coded in them. `KIT` lets every command in these guides work wherever you keep the kit.

### A5. Keep real secrets out of reach

Agents work on your machine with your permissions. Keep production credentials, SSH keys for live servers and customer data out of any folder an agent works in. Use a staging copy with made-up data for anything an agent may deploy to.

Why: an instruction like "never touch production" is a request to the model. A machine that has no production credentials on it is a boundary the model cannot talk its way past.

## Part B: a new project (solo track)

Moving a project you already have onto the kit? Do Part D in place of B2, B6 and B7.

### B1. Write what it is, before any code

Create `docs/SCOPE.md` with three things: one paragraph on what the product is and is not; who it is for (private tool, product, or public open source); and a NOW / LATER / NEVER list with the first release under NOW.

Why: deciding the expensive things first prevents rewrites. On a previous project, requirements kept arriving during the run, and the two flows nobody had drawn on paper collected 54% of all issues.

If it could ever be public, treat it as public from the first commit: nothing personal or machine-specific in code, tests, screenshots, commit messages or docs.

### B2. Create the repository and install the kit

```bash
mkdir -p ~/projects/NAME && cd ~/projects/NAME && git init -q -b main
# Business products on GitLab (weekly CI):
bash "$KIT"/install_kit.sh product . --tools claude,codex --ci gitlab
# personal product on GitHub (no CI):
bash "$KIT"/install_kit.sh product . --tools claude,codex
```

Add `gemini` to `--tools` if you will use Gemini here.

Why: the installer copies the tools, skills, templates and tool settings in one go, and keeps existing file contents by default. See D1 before refreshing tools.

### B3. Fill in AGENTS.md

Open `AGENTS.md` and replace every line marked `EDIT`:

- the product priorities, in order (the top one wins when two goals conflict);
- the nonnegotiables (what must never happen);
- the Roles and models table (see `roles-and-models.md`);
- the map of the code.

Then check its size:

```bash
python3 tools/ctxbudget.py words AGENTS.md --max-words 1500
```

Why: `AGENTS.md` is the one file every agent of every vendor reads at the start. Claude reads it through `CLAUDE.md`, Codex reads it directly, Gemini through its settings. Putting the rules in one place means they cannot drift apart. Keeping it short matters because it is re-read on every turn. A previous project coordinator prompt grew from 414 to 2,543 words, one incident at a time.

### B4. Draw each user flow on one page

For each thing a user does (sign up, set up, the main task), copy `docs/flows/FLOW-TEMPLATE.md` and fill it in: the steps, what is allowed in each state, what happens when something fails, and the exact words of any consent or warning. Mark it approved when you are happy with it.

Why: A previous project's first end-to-end walk came six weeks in. Drawing the two worst flows in week one and walking them in week two would have moved most of that rework to the point where it is cheap.

### B5. Store the names that must never appear in the product

```bash
python3 tools/neutrality_scan.py add YOUR_HOSTNAME YOUR_USERNAME YOUR_HOME_FOLDER_NAME INTERNAL_DOMAIN
```

Add customer names and private model aliases too. The tool stores them as hashes, so the check never spells them out.

Why: both source projects had to scrub machine-specific values late, and one needed a clean second repository to publish at all. `tests/test_neutrality.py` now fails the moment one slips in.

### B6. Set size budgets

```bash
python3 tools/module_health.py src --write-baseline tests/module_health_baseline.json
```

For a web product, also run `python3 tools/page_budget.py PATH_TO_ASSETS` and note the numbers.

Why: an agent works best on files it can read whole. Budgets checked by a script stop growth while it is cheap; the baseline means existing large files do not fail the check, only growth does. On a new project the baseline is usually empty.

### B7. Make the gate run green on day one

```bash
bash tools/gate.sh results/gate.md; tail -n 5 results/gate.md
```

You should see a `DONE exit=0` line. The defaults suit a pytest project. Settings and extra steps (type check, build) go in `tests/gate.conf`, never inside `tools/gate.sh`, because the kit replaces `tools/` when you update it.

Why: the gate is the only "done" that counts. If it does not run on an empty project, it will not run on a busy one.

### B8. Check the safety hook in every tool you installed

```bash
python3 -I tools/run_hook_tests.py tools/block_bash_patterns.py
```

All cases must pass. Then:

- Codex: start `codex` in the repository, trust the project, and approve the hook with `/hooks`.
- Gemini: follow the check in `$KIT/adapters/gemini/README.md`.

Why: the hook blocks the shell commands that were broken over and over on a previous project (here-docs, `sed -i`, `pkill -f`, deleting a path built from a variable, a relative worktree path after `git -C`) and tells the agent what to do instead, on the spot.

### B9. Write the first STATE.md and record the expensive decisions

Fill in `STATE.md` (it is a template), then check it:

```bash
python3 tools/ctxbudget.py check STATE.md
```

Record each decision from B1 that would be expensive to change:

```bash
python3 tools/decisions.py add --kind product-rule --title "Money stored as integer cents" \
  --rec "A: integer cents everywhere" \
  --option "A: integer cents everywhere" --option "B: decimal strings" \
  --pro "A: no rounding errors in sums" --con "A: every screen converts for display" \
  --pro "B: values read as written" --con "B: sums need a decimal library" \
  --product-impact "Prices, totals and exports all use one number format" \
  --timeline-impact "A: no extra work. B: one extra week for the library" \
  --assumes "Single currency in 1.0"
python3 tools/decisions.py answer 1 rec
```

Why: `STATE.md` is what a fresh session reads first. It is capped at 700 words and must be under 24 hours old, so it stays cheap to read and cannot go stale quietly. Decisions go in the register, one line each, so "what is in force" is one command away.

### B10. Note your usage limits

Write the weekly reset day and time into `STATE.md` under Now. Decide what share you keep in reserve (10% is a good start).

Why: planning the week at the reset, with a daily target, avoids the boom and stall cycle that left a previous project's lanes idle at a limit three times.

### B11. First commit

```bash
git add -A && git commit -qm "Project skeleton with ai-development-kit"
```

For business products on GitLab, push and then create the weekly schedule once (the steps are at the top of `.gitlab-ci.yml`). Personal products have no CI.

## Part C: multi-lane additions

Do Part B for each product first. Then:

### C1. Create the planning repository

```bash
mkdir -p ~/projects/planning && cd ~/projects/planning && git init -q -b main
bash "$KIT"/install_kit.sh planning . --tools claude,codex
```

Fill in `PROJECTS.md`: each product, where it lives, which other products a change to it can break, and its CI rule. Fill in `lanes/lanes.conf`: one line per lane with its tmux pane, tool, model and brief file. Then make one restart prompt per lane:

```bash
for L in a b c; do
  sed -e "s|PLANNING|$PWD|g" -e "s/LANE/$L/g" prompts/lane-restart.txt > prompts/lane-restart-$L.txt
done
```

Install the two commit checks in the planning repository. Each hook file calls the kit's script and does nothing if the script is missing:

```bash
printf '%s\n' '#!/bin/sh' 'check="$(git rev-parse --show-toplevel)/tools/planning_precommit.sh"' '[ -x "$check" ] || exit 0' 'exec "$check"' > .git/hooks/pre-commit
printf '%s\n' '#!/bin/sh' 'check="$(git rev-parse --show-toplevel)/tools/commit_msg_check.sh"' '[ -x "$check" ] || exit 0' 'exec "$check" "$1"' > .git/hooks/commit-msg
chmod +x .git/hooks/pre-commit .git/hooks/commit-msg
```

The pre-commit check stops a commit when `STATE.md` is over its word budget, or when `STATE.md`, `LOG.md` or a brief has a time stamp ahead of the clock. Take times from `tools/stamp.sh` and write log lines with `tools/log_line.sh`. The commit-msg check stops a commit whose first line repeats one already in the branch.

Why: one planning repository can serve several products that depend on each other. The coordinator uses `PROJECTS.md` to name the other products a change affects before it merges. The lane table is where the coordinator looks up each lane's pane, tool and brief, instead of guessing from pane titles; a wrong pane title once sent one previous project's lane another lane's work. Each restart prompt carries the full path to its lane's brief, because a lane works inside its own copy of the product and cannot find the planning repository on its own.

### C2. Decide who decides what

Read the "Who decides what" table at the top of the planning `AGENTS.md` and change it to suit you. In particular, decide whether the coordinator may merge tested work into `main` and push it.

Why: every question that has to wait for you stops some work. On a previous project, 278 decisions were coordinator calls you could reverse, so you ruled on far fewer items than were decided. The four rules that removed the most waiting were one sentence each, and you set them once and left them alone: keep working while a decision is open, idle lanes hold instead of polling, accept nothing without proof, and the coordinator may merge.

### C3. Set up tmux and the worktrees

```bash
tmux new-session -d -s dev -n coord
for L in a b c; do
  git -C ~/projects/PRODUCT worktree add ~/projects/wt/lane-$L -b lane-$L/start main
  tmux new-window -t dev -n lane-$L
  mkdir -p "$LANE_ROOT/$L"
done
```

Why: each lane gets its own copy of the code, its own branch and its own temp folder, so two lanes never edit the same file. Only the coordinator merges.

### C4. Choose the seats

The usual setup is Claude Code as coordinator and lanes, with Codex as the outside reviewer. The inverse (Codex building, Claude reviewing) uses the same files. Launch each session with the model set in the command:

```bash
tmux send-keys -t dev:coord "cd ~/projects/planning && KIT_COORDINATOR_PANE=dev:coord claude --model opus" Enter
tmux send-keys -t dev:lane-a "cd ~/projects/wt/lane-a && claude --model sonnet" Enter
```

Why: the model set in the launch command is the model that runs. Asking for a model inside the prompt drifted on a previous project.

For Claude Code, add the context meter once per machine as the status line in `~/.claude/settings.json`, with the absolute path to the planning repository:

```json
"statusLine": {"type": "command", "command": "python3 -I /home/YOU/projects/planning/tools/context_meter.py"}
```

With the meter in place and `KIT_COORDINATOR_PANE` set, the coordinator resets itself at 50 percent of its context window, after it has written and committed its handoff. Lanes listed in `lanes/lanes.conf` get the same line: each one closes `UNFINISHED` with a handoff and is relaunched fresh. With lanes, register the hook in `~/.claude/settings.json` too, so it runs in the lanes' worktrees. With one session and no lanes, the hook applies to that session. `adapters/claude-code/README.md` explains how.

Why: a coordinator that ran until Claude Code compacted it lost detail it had never written down. A reset rule that lived only in a sentence was missed.

### C5. Pick your decision window and morning report time

Pick one time a day to answer questions (for example 6 PM). Put it in the planning `STATE.md`. Then schedule the morning report:

```bash
crontab -e
# add this line (6:30 AM every day):
30 6 * * * cd ~/projects/planning && KIT_TZ=America/New_York python3 tools/morning_report.py --since "$(date -d yesterday +\%F) 18:00" --repo ~/projects/PRODUCT --lane-root /tmp/agent-lanes --register decisions/register.jsonl --status-dir /tmp/agent-lanes/coordinator > ~/morning-report.md 2>&1
```

Cron does not read `~/.bashrc`, so the line spells out the time zone and the lane folder.

To see a cost next to each lane's tokens, add `--prices "in=4,cached=0.4,out=20"`: dollars per million tokens for new input, cached input and output, from your vendor's price page. The numbers here are an example, not a quote. On a subscription the cost line is only a comparison between slices, not a bill.

Why: questions batched into one sitting get better answers and cost you less. The morning report is generated from data and ends with a numbered "Needs you" list, so the first ten minutes of your day unblock the night's work.

### C6. Test the overnight tools once, unattended

On a scratch project: arm `tools/restart_at_reset.sh` for five minutes from now, leave a lane idle, and walk away. Check that it restarted. Open a permission dialog in a pane and check that `tools/watch_lane.sh` notices it and that the restart script refuses to type into it.

Why: a tool that has never run unattended will fail the first night you need it. Test it on dummy data first.

## Part D: moving an existing project onto the kit

An existing project already has habits the kit should fit around: its own test command, its own checks, maybe its own state record. Do these steps in place of B2, B6 and B7. The other Part B steps (B3 to B5 and B8 to B11) still apply.

### D1. Install without overwriting anything

```bash
cd ~/projects/NAME
bash "$KIT"/install_kit.sh product . --tools claude,codex --ci none
```

The installer lists every file it kept because one already existed. Merge those by hand: usually `AGENTS.md`, `CLAUDE.md`, `.gitignore`, `.claude/settings.json` and any CI file. In `.gitignore`, the line that matters most is `/results/`: the gate writes several megabytes of logs there, and `git add -A` would commit them. Add `.claude/settings.local.json` too. Leave `--ci` at `none` if the project already has CI.

Why: your existing files hold decisions the kit cannot know about. An ordinary rerun keeps their contents.

For upgrades, preview with `bash "$KIT"/install_kit.sh product . --update-tools --dry-run` (use `planning` for a planning repo). The preview lists paths only. Compare your copies first. Removing `--dry-run` replaces matching scripts and skills, including custom edits. If customized, install into an empty staging directory and merge selected differences by hand. Keep the research and market-research directories together, including research/EVIDENCE.md. Existing tracker documents and packet templates require manual merges. Review the tracker’s “Wayfinding operations” before using wayfinder. Use `--link-agent-docs` only to append missing guidance to an existing AGENTS.md.

The installer checks every source directory listing before copying files. If listing or sorting fails, check the reported path, read permissions and temporary storage, then retry. A later copy failure can still leave partial changes. Inspect the target before retrying.

Under `scripts/` and `skills/`, the installer skips directories named `.git`, `node_modules`, `.venv`, `.ruff_cache`, `.pytest_cache` or `__pycache__`. It also skips a worktree’s `.git` pointer file. Keep required resources outside those directories. Templates still skip `__pycache__`. An upgrade leaves previously copied extras in place. Compare with an empty staging install and check ownership before removing anything.

For explicit skills, review `SKILL.md` and its sibling `agents/openai.yaml` together. Claude Code reads the frontmatter and Codex reads the YAML policy. An ordinary rerun can add a missing policy while keeping an older skill entry. An update can replace custom policy settings. Compare both files with a fresh install before merging. If you switch a skill back to automatic, check for a stale opt-out in either file. Refresh the client session after changes.

### D2. Point the gate at your real test and lint commands

Open `tests/gate.conf` and tell the gate how this project runs. An ordinary product install adds the file if missing.

- `GATE_RUNNER=unittest` if the tests use `unittest` (look for `python3 -m unittest` in the README or test docs);
- `GATE_PYTHONPATH=src` if the code lives under `src/` and is not installed in the environment;
- `GATE_LINT_CMD="..."` with the project's own lint command, or `GATE_LINT_CMD=` to skip lint;
- `GATE_RUNNER=custom` with `GATE_TEST_CMD="..."` if the project already has its own gate script. The kit then runs yours and records the result.

Put extra steps (type check, build) in a `gate_extra` function in the same file, never inside `tools/gate.sh`. Then run it:

```bash
bash tools/gate.sh results/gate.md; tail -n 5 results/gate.md
```

The counts should match what the project's own test command reports. If every test file fails within seconds, the gate cannot import the code: check `GATE_PYTHONPATH` and `GATE_RUNNER` first. A long test suite can take an hour; start it detached with `tools/gate_chain.sh` (see `02-daily.md`).

Why: the kit's defaults suit a new pytest project. An existing project's own test command is the one you already trust, so the gate wraps it and adds the summary, the quarantine handling and the `DONE` line the other tools read.

### D3. Freeze the size of what is already there

```bash
python3 tools/module_health.py src --write-baseline tests/module_health_baseline.json
```

A large codebase can record hundreds of items over the limits (files over 600 lines, functions over 80). That is expected. The baseline records each one at its current size, and from then on the check fails only when a file or function is new and over the limit, or grows. Nothing fails today.

Each Friday, pick the largest item on the list and give it a slice to split it. Rewrite the baseline after a split, so the smaller size becomes the new ceiling.

Why: you cannot fix years of growth in one go, and a check that fails on day one gets switched off. Freezing the current sizes stops the problem getting worse while you shrink it a piece at a time.

### D4. Keep your existing checks and list them

If the project already has a pre-push hook, a lint baseline, a state check or a CI pipeline, keep them. Do not duplicate them with the kit's tools. Write them all into the "Checks that enforce these rules" table in `AGENTS.md`, with the command to run each one.

Set the CI schedule to match where the project lives: weekly for business products on GitLab, none for personal products.

Why: an agent follows the checks it knows about. A check missing from `AGENTS.md` gets skipped, and two checks that test the same thing differently send agents in circles.

### D5. Decide where state lives

If the project already has a state record that a hook or test checks, keep it as the source of truth. Use `STATE.md` as the short session note: what is in flight now, what waits on you, the next action, and a pointer to the checked record. Otherwise write a fresh `STATE.md` from the template and move the old handoff or status file to `archive/`.

Why: two state files that both claim to be current will disagree within a day.

### D6. Fill the test lists

- `tests/standing_set.txt`: uncomment `tests/test_neutrality.py` and add any cheap guard tests you already run on every change.
- `tests/quarantine.txt`: every test file you already know is timing-sensitive.
- `tests/affected_rules.txt`: one line for each "when X changes, also run Y" habit you already have.

If the project uses `unittest`, run a single test file by module name: `PYTHONPATH=src python3 -m unittest tests.test_NAME -q`.

### D7. Store the private names

If the project already has its own check for private names (a test that scans for host names, user names or model names), keep that one and skip this step: delete `tests/test_neutrality.py` and its line in `tests/standing_set.txt`. Two checks with two name lists drift apart, and a project's own check usually knows more than the kit's.

```bash
python3 tools/neutrality_scan.py add YOUR_HOSTNAME YOUR_USERNAME OLD_PRODUCT_NAMES
PYTHONPATH=src python3 -m unittest tests.test_neutrality -v     # or: python3 -m pytest tests/test_neutrality.py
```

Then scan the history once: `python3 tools/neutrality_scan.py scan . --git-log .`. An existing project usually has a few to clean up.

The names go in `tests/kit_neutral_names.json`. The scanner only writes a file that is empty or already a list of hashes, and refuses any other file instead of rewriting it.

### D8. Fill in the Map in AGENTS.md

Group the code by area, one line each, using the folder or file-name prefixes the project already has. Name the large documents agents should grep and never read whole.

Why: in a big codebase an agent without a map reads files at random to find its bearings, which is the most expensive way to start a slice.

### D9. Start the decision register

Start at D-001. Old decisions stay where they are, as history. Record each one still in force as a new decision that is already decided and points at the old one, so it never comes back as a question:

```bash
python3 tools/decisions.py add --kind process --title "Keep working while a decision is open" \
  --rec "Only dependent work waits" --decided "Only dependent work waits" --decided-at 2026-11-22 --source OLD_ID
```
