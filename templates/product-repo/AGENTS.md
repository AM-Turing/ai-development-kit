# PROJECT_NAME: rules for every agent <!-- EDIT -->

<!-- Template notes (delete this block after filling it in):
     Every agent reads this file: Claude Code (through CLAUDE.md), Codex (natively), Gemini CLI
     (through .gemini/settings.json) and local runners. It is the one home of the priorities and
     the nonnegotiables. Other files point here and never repeat them.
     Lines marked EDIT are project-specific. Keep the file under 1,500 words: each line you add
     should replace one. Rules a script can check go in tests and hooks, not here.
     State (commits, open work) never goes here. It goes in STATE.md. -->

These rules govern development work in this repository. They are not product behavior.

## What the product must be, in priority order <!-- EDIT -->

When two goals conflict, the higher one wins. Rank findings and recommendations by this list.

1. EXAMPLE: Usable without a manual. Refusals say what went wrong and give the next command.
2. EXAMPLE: Reliable. No lost, duplicated or stuck work. Upgrade, backup and restore work.
3. EXAMPLE: Secure. Shape fixes to keep the flow easy; if no fix does both, ask the owner.
4. EXAMPLE: Docs with exact commands, proven by running them.
5. Neutral. Nothing specific to one machine, account, vendor or deployment.
6. Honest evidence. Never weaken a test or an invariant to make something pass.
7. Maintainable code. Files small enough for an agent to read whole.

## Nonnegotiable (a breach is at least High) <!-- EDIT -->

- EXAMPLE: Money is stored as integer cents.
- EXAMPLE: No request is served without an authorization check.
- Nothing personal or install-specific in code, tests, docs, screenshots or commit messages.
- Unknown or ambiguous input is refused, not guessed.

A Critical or High finding holds the release. Medium and lower go to the next release unless they break an acceptance criterion.

## Order of authority

1. The owner's current, explicit instruction.
2. Safety invariants and the tests that enforce them.
3. The priorities and nonnegotiables above.
4. Decisions in `decisions/register.jsonl` (detail in `decisions/D-NNN.md`).
5. The active slice contract.
6. Old plans, handoffs and logs: evidence only, never permission to bring back deferred scope.

## Session start

1. Record the repository root, branch, `HEAD`, and any uncommitted or untracked files. Preserve all existing work.
2. Read this file, then `STATE.md`, then the task packet or slice contract you were given. Nothing else yet.
3. Read only the source files and tests the packet names. Search large records by id; do not load them whole.
4. Say which model and effort you are running on in your first line. If it differs from the packet, say so.

## Roles and models <!-- EDIT: model names change; this table is their only home -->

Use the least expensive model that can do the job, and route by the cost of being wrong. Model names are development routing only and never enter product code, config or docs.

| Role | What it does | Default |
| --- | --- | --- |
| Coordinator | Plans slices, writes briefs, validates closes, merges, keeps STATE.md | Strongest tier (Claude Opus or Codex strongest), medium effort |
| Lane planner | Builds one slice end to end | Mid tier (Claude Sonnet or Codex mid), medium effort |
| Lane planner, hard slice | Concurrency, transport, security, migrations, a repair after a failed review | Strongest tier, high effort |
| Worker | One independent piece inside a large slice | Mid tier. No workers on slices under about 5 files |
| Mechanical helper | Inventory, renames, running listed tests, docs drafts from checked facts | Small tier (Claude Haiku, Codex small, or a local model) |
| Outside reviewer | Read-only review against the contract | A different vendor from the builder |

Small-tier models and local models never decide architecture, security boundaries or release acceptance. If the model you need is not available, report it and ask; never substitute silently.

## Slice workflow

1. Classify. What it changes, whether it touches security, stored data, schema or a promise in the docs.
2. Freeze a contract before code (`docs/templates/task.md`): owned paths, invariants, acceptance criteria, the test that proves it, the stop rule. Split the slice if it needs more than about 8 production files, more than one new gate, or an open design answer.
3. Build test first. The new test fails before the change and passes after.
4. Verify with the tests `tools/affected_tests.sh` lists for the change. The full gate (`tools/gate.sh`) runs once per batch, not per edit.
5. Review once, read-only, by a different model. Each blocker gives exact reproduction, the broken rule, a bounded fix and its regression test.
6. Repair once. A second round needs new evidence and a chosen fallback first. A third round goes to the owner.
7. Close. Commit, write the result packet, write the close line with `tools/lane_close.sh`, stop.

Only blockers hold a slice. A finding a later planned slice will fix is not a blocker.

## Evidence

- "Done", "passing" and "verified" are claims. Evidence is an exit code, passed and failed counts, a diff, a screenshot that exists.
- Report passed, failed and skipped counts and the exit code. Give a reason for every skip.
- A failure is noise only if the test passes 3 of 3 times alone on the same commit.
- Never filter test output before reading the failed count.

## Scope

- New asks found mid-slice go on a list in the close. Do not build them.
- After a release candidate freezes, nothing new enters without an owner decision.
- Do not broaden a repair into speculative hardening.

## Asking the owner

Ask in text, never with a blocking dialog, and keep doing work that does not depend on the answer. Record the question with `tools/decisions.py add`: the recommendation and at least one alternative, a pro and a con for each option, the impact on the product and on the development timeline, what the recommendation assumes, a deadline and what happens with no answer. `add` refuses an ask that lacks one of these.

You may decide wording, process and test-only questions yourself; they are recorded as "owner may reverse". Scope, product rules, safety, schema and release always go to the owner.

## Safety

- Work only in the worktree and branch named in your packet. Never reset, stash or overwrite other work.
- Temp files go in your lane temp folder (`$LANE_ROOT/LANE`), never bare `/tmp`. Delete temp files with `tools/lane_rm.sh LANE NAME`.
- Delete only what you created, inside your worktree or temp folder, by literal path.
- Send long output to a file and read the end: `cmd > LOG 2>&1; tail -n 40 LOG`.
- These need the owner's explicit go every time: deploy or change anything live, push, publish or tag, delete or rewrite real data, change credentials or access, spend money, message anyone, rewrite history. <!-- EDIT: add "coordinator may merge gated tips and push main" if you grant it -->

## Checks that enforce these rules <!-- EDIT -->

The shell hook (`tools/block_bash_patterns.py`), `tools/gate.sh`, `tools/neutrality_scan.py`, `tools/module_health.py` and `tools/ctxbudget.py`. If one fails, fix the cause. Do not edit a check without an owner decision.

## Map <!-- EDIT -->

- `src/`: EXAMPLE one line per area
- `tests/`: pytest; `tests/standing_set.txt` runs with every change
- `docs/flows/`: one page per user flow, approved before code
- `STATE.md`: what is true now. `LOG.md`: one line per event, grep it, never read it whole.
