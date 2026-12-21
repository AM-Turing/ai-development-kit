# 1. Setup

Part A is done once per machine. Part B is done for every new project. Part C adds what you need when a project runs several lanes at once. Part D covers moving a project you already have onto the kit.

Every step says what to do, why, and the exact command.

## Part A: your machine (once)

### A1. Put the kit in its own git repository

```bash
cp -r ai-dev-kit ~/ai-dev-kit
cd ~/ai-dev-kit && git init -q && git add . && git commit -qm "ai-dev-kit baseline"
```

Why: the kit will change as each project teaches you something. With git, every lesson is a commit you can trace and undo.

### A2. Check the machine

```bash
bash ~/ai-dev-kit/scripts/preflight.sh
loginctl enable-linger "$USER"
```

Fix every FAIL. WARN lines are optional tools.

Why: overnight restarts run on systemd user timers. Without "linger", those timers stop when you log out, and a lane that hits a usage limit at 8 PM sits idle until morning. That cost about 11 hours on one night of a previous project.

### A3. Install and sign in to two vendors' tools

Install Claude Code and Codex CLI and sign in to both. Gemini CLI and a local model runner are optional.

Why: the reviewer should be a different model family from the builder. Different families miss different things, and on a previous project the outside reviewer found real defects in almost every first pass.

### A4. Set two environment variables

Add these to `~/.bashrc`, then open a new terminal:

```bash
export KIT_TZ=America/New_York        # every timestamp the kit writes uses this zone
export LANE_ROOT=/tmp/agent-lanes      # each lane gets its own temp folder under here
```

Why: scripts never guess your time zone or temp folder, so nothing machine-specific ends up hard-coded in them.

### A5. Keep real secrets out of reach

Agents work on your machine with your permissions. Keep production credentials, SSH keys for live servers and customer data out of any folder an agent works in. Use a staging copy with made-up data for anything an agent may deploy to.

Why: an instruction like "never touch production" is a request to the model. A machine that has no production credentials on it is a boundary the model cannot talk its way past.

## Part B: a new project (solo track)

### B1. Write what it is, before any code

Create `docs/SCOPE.md` with three things: one paragraph on what the product is and is not; who it is for (private tool, product, or public open source); and a NOW / LATER / NEVER list with the first release under NOW.

Why: deciding the expensive things first prevents rewrites. On a previous project, requirements kept arriving during the run, and the two flows nobody had drawn on paper collected 54% of all issues.

If it could ever be public, treat it as public from the first commit: nothing personal or machine-specific in code, tests, screenshots, commit messages or docs.

### B2. Create the repository and install the kit

```bash
mkdir -p ~/projects/NAME && cd ~/projects/NAME && git init -q -b main
# Business products on GitLab (weekly CI):
~/ai-dev-kit/install_kit.sh product . --tools claude,codex --ci gitlab
# personal product on GitHub (no CI):
~/ai-dev-kit/install_kit.sh product . --tools claude,codex
```

Add `gemini` to `--tools` if you will use Gemini here.

Why: the installer copies the tools, skills, templates and tool settings in one go, and never overwrites a file you already have.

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

Why: an agent works best on files it can read whole. Budgets checked by a script stop growth while it is cheap; the baseline means existing large files do not fail the check, only growth does.

### B7. Make the gate run green on day one

```bash
bash tools/gate.sh results/gate.md; tail -n 5 results/gate.md
```

You should see a `DONE exit=0` line. Add any project-specific steps (type check, build) inside `tools/gate.sh` where it says `PROJECT-SPECIFIC`.

Why: the gate is the only "done" that counts. If it does not run on an empty project, it will not run on a busy one.

### B8. Check the safety hook in every tool you installed

```bash
python3 -I tools/run_hook_tests.py tools/block_bash_patterns.py
```

All cases must pass. Then:

- Codex: start `codex` in the repository, trust the project, and approve the hook with `/hooks`.
- Gemini: follow the check in `~/ai-dev-kit/adapters/gemini/README.md`.

Why: the hook blocks the shell commands that were broken over and over on a previous project (here-docs, `sed -i`, `pkill -f`, deleting a path built from a variable) and tells the agent what to do instead, on the spot.

### B9. Write the first STATE.md and record the expensive decisions

Fill in `STATE.md` (it is a template), then check it:

```bash
python3 tools/ctxbudget.py check STATE.md
```

Record each decision from B1 that would be expensive to change:

```bash
python3 tools/decisions.py add --kind product-rule --title "Money stored as integer cents" \
  --rec "Integer cents everywhere" --assumes "Single currency in 1.0"
python3 tools/decisions.py answer 1 rec
```

Why: `STATE.md` is what a fresh session reads first. It is capped at 700 words and must be under 24 hours old, so it stays cheap to read and cannot go stale quietly. Decisions go in the register, one line each, so "what is in force" is one command away.

### B10. Note your usage limits

Write the weekly reset day and time into `STATE.md` under Now. Decide what share you keep in reserve (10% is a good start).

Why: planning the week at the reset, with a daily target, avoids the boom and stall cycle that left a previous project's lanes idle at a limit three times.

### B11. First commit

```bash
git add -A && git commit -qm "Project skeleton with ai-dev-kit"
```

For business products on GitLab, push and then create the weekly schedule once (the steps are at the top of `.gitlab-ci.yml`). Personal products have no CI.

## Part C: multi-lane additions

Do Part B for each product first. Then:

### C1. Create the planning repository

```bash
mkdir -p ~/projects/planning && cd ~/projects/planning && git init -q -b main
~/ai-dev-kit/install_kit.sh planning . --tools claude,codex
```

Fill in `PROJECTS.md`: each product, where it lives, which other products a change to it can break, and its CI rule. Fill in `lanes/lanes.conf`: one line per lane with its tmux pane, tool, model and brief file. Then make one restart prompt per lane:

```bash
for L in a b c; do sed "s/LANE/$L/g" prompts/lane-restart.txt > prompts/lane-restart-$L.txt; done
```

Why: one planning repository can serve several products that depend on each other. The coordinator uses `PROJECTS.md` to name the other products a change affects before it merges. The lane table means scripts never guess which lane is which; a wrong pane title once sent one previous project's lane another lane's work.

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
tmux send-keys -t dev:coord "cd ~/projects/planning && claude --model opus" Enter
tmux send-keys -t dev:lane-a "cd ~/projects/wt/lane-a && claude --model sonnet" Enter
```

Why: the model set in the launch command is the model that runs. Asking for a model inside the prompt drifted on a previous project.

### C5. Pick your decision window and morning report time

Pick one time a day to answer questions (for example 6 PM). Put it in the planning `STATE.md`. Then schedule the morning report:

```bash
crontab -e
# add this line (6:30 AM every day):
30 6 * * * cd ~/projects/planning && KIT_TZ=America/New_York python3 tools/morning_report.py --since "$(date -d yesterday +\%F) 18:00" --repo ~/projects/PRODUCT --lane-root /tmp/agent-lanes --register decisions/register.jsonl --status-dir /tmp/agent-lanes/coordinator > ~/morning-report.md 2>&1
```

Cron does not read `~/.bashrc`, so the line spells out the time zone and the lane folder.

Why: questions batched into one sitting get better answers and cost you less. The morning report is generated from data and ends with a numbered "Needs you" list, so the first ten minutes of your day unblock the night's work.

### C6. Test the overnight tools once, unattended

On a scratch project: arm `tools/restart_at_reset.sh` for five minutes from now, leave a lane idle, and walk away. Check that it restarted. Open a permission dialog in a pane and check that `tools/watch_lane.sh` notices it and that the restart script refuses to type into it.

Why: a tool that has never run unattended will fail the first night you need it. Test it on dummy data first.

## Part D: moving an existing project onto the kit

1. Run the installer. It keeps every file you already have and lists what it skipped. Merge `AGENTS.md` and `.claude/settings.json` by hand where you already had one.
2. Write a fresh `STATE.md` from the template. Move your old handoff or status file to `archive/` and stop updating it.
3. Start the decision register at D-001. Old decisions stay where they are, as history.
4. Run `python3 tools/module_health.py src --write-baseline tests/module_health_baseline.json` so existing large files do not fail the check.
5. Fill `tests/quarantine.txt` with any test you already know is timing-sensitive.
