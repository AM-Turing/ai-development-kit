# 4. Product wrap-up

Run this when a release, a phase or a whole project ends. It has two goals: leave the work in a state a stranger could pick up, and carry what you learned into the next project. Steps 1 to 4 apply to every project; step 5 applies when you publish; steps 6 to 8 are where the learning happens, and they are the steps people skip.

## 1. Finish or close every open piece of work

- Every slice is merged, or closed with its state written down (`docs/templates/early-stop.md`).
- No uncommitted changes, stray worktrees or unmerged branches without a note:
  ```bash
  git status --short; git worktree list; git branch --no-merged main
  ```
- The final gate is recorded: counts, exit code, and the reason for every skipped test.
- Known defects and accepted risks are listed in one place, each as a decision in the register.

Why: half-finished work with no note is the most expensive state to come back to.

## 2. Close the decision register

```bash
python3 tools/decisions.py list --open
python3 tools/decisions.py validate
```

Close, withdraw or carry forward every open item. Nothing stays "open" into the next release without a new deadline.

Why: open questions with no owner become surprises in the next release.

## 3. Release checklist

- The scope matches what was frozen at the release candidate. Anything added late was an explicit decision.
- The gate is green on the release commit, with counts recorded in `STATE.md`.
- If the product keeps data: the upgrade was rehearsed on a restored copy, key figures match before and after, and the rollback command is written down and tested.
- A ten-minute manual walk: the main screens, phone and desktop width, light and dark, one flow by keyboard.
- You have seen what you are approving. Nothing in the release is still in progress.
- A person runs the live change. The agent checks the result afterwards and writes the dated release record.

Why: agents prepare and verify; a person approves anything that cannot be undone.

## 4. Leave it recoverable

- `STATE.md` describes the final state: what is live, which version, where.
- The README lets a stranger install, run, test and deploy it.
- Architecture and definition documents match the code. Ask an agent for a docs-against-code pass and fix what it finds.
- Background agents, timers, watchers and cron lines made for this project are stopped, or kept on purpose:
  ```bash
  systemctl --user list-timers --all --no-pager
  crontab -l
  ps -eo pid,etime,args | grep -E "watch_lane|gate_chain|wait_for_done" | grep -v grep
  ```
  Stop leftovers by PID with `kill PID`, and remove timers with `systemctl --user stop UNIT.timer`.
- Development credentials are revoked or rotated. Temporary worktrees, containers and large files are removed:
  ```bash
  git worktree remove ~/projects/wt/lane-a      # one per lane, by name
  ```

Why: a scheduled job nobody remembers is a surprise waiting to happen, and a credential nobody needs is a risk nobody is watching.

## 5. Publishing: scrub before it leaves your machine

Where it goes decides what runs:

- Business products go to the private business GitLab, and the weekly scheduled pipeline runs there.
- Personal products go to your GitHub, with no CI pipeline.

Before the first push of anything public:

```bash
python3 tools/neutrality_scan.py scan . --git-log .
```

It checks every file, every file name and the whole commit history for the names you stored at setup. Then check by eye: screenshots and demo data use made-up content only; a license, a contribution note and a security contact exist.

If the history holds something that must not be published, publish from a clean repository with an explicit list of what goes in, and keep one codebase: never a hand-maintained private copy.

Why: both source projects had to scrub machine-specific values late, and one needed a clean second repository to publish at all. The scan makes this a one-minute check instead of a week of cleanup.

## 6. Measure the project

```bash
mkdir -p results
python3 tools/aar_metrics.py --repo . --since START_DATE --register decisions/register.jsonl \
  --gates "results/*gate*.md" --lane-root "$LANE_ROOT" > results/aar-metrics.md
python3 tools/gate_failures.py results/*gate*.md >> results/aar-metrics.md
```

Add what the scripts cannot see: usage readings from `LOG.md`, the number of issues you found yourself by severity, and the hours you spent.

Why: every number in a previous project report had a command behind it, which is why its conclusions could be trusted. Your own sense of speed is not a measurement.

## 7. Write the after-action report

Start a fresh session in the project and ask: "Use the after-action skill. Metrics are in results/aar-metrics.md." The skill lays out the report in the order used by a previous project: summary and largest losses, what worked, your part, one chapter per topic, and the ten changes worth making first. It runs the humanizer before you read it.

Read the "your part" section carefully. On a previous project, it found that your strongest moves were short general rules set once and left alone, and your costliest pattern was answering an incident with a new sentence.

Why: a report written from measured numbers turns a vague "that went badly" into ranked, fixable causes.

## 8. Carry the lessons into this kit

For each of the report's improvements, change the kit as well as the project:

1. `cd ~/ai-dev-kit && git switch -c lessons-PROJECT`
2. Make the change in the right place: a script in `scripts/`, a rule in the hook, a line in a template, a step in a skill or a guide. Add or update a test in `tests/` for any script change.
3. Run the kit's checks:
   ```bash
   python3 -m unittest discover -s tests
   python3 -I scripts/run_hook_tests.py scripts/block_bash_patterns.py
   ```
4. Add a line to `CHANGELOG.md`: date, project, what changed and why.
5. Merge to the kit's `main`. Refresh tools in live projects with `install_kit.sh product PATH --update-tools`.

Delete anything in the kit that this project proved useless.

Why: a lesson that changes no file will be learned again on the next project, at full price.

## 9. Archive the records

```bash
mkdir -p archive/RELEASE
git mv LOG.md archive/RELEASE/LOG.md && cp ~/ai-dev-kit/templates/product-repo/LOG.md LOG.md
cp decisions/register.jsonl archive/RELEASE/register.jsonl
```

Keep the register itself in place for the next release; the copy marks where this release ended. Commit with a message naming the release.

Why: the next release starts with small files and a clean log, and the history stays one `grep` away.
