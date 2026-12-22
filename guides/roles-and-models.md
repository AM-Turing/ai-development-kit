# Roles and models

Pick the model by the kind of work and by what a mistake would cost. Set it in the launch command. Record which model actually ran in every close. Model names change often, so each project keeps them in one place only: the Roles and models table of its `AGENTS.md`.

## The routing this kit uses

This is the routing a previous project ended with after two months of measurement (decisions ECO-D-116, ECO-D-126 and ECO-D-243, and lesson r82).

| Role | Claude Code | Codex | Effort |
| --- | --- | --- | --- |
| Coordinator | Opus | strongest Codex model | medium |
| Lane planner, routine slice | Sonnet | mid model | medium |
| Lane planner, hard slice: concurrency, transport, security, migrations, a repair after a failed review | Opus | strongest model | high |
| Worker inside a large slice (only for truly independent pieces) | Sonnet | mid model | medium |
| Mechanical helper: inventory, renames, running listed tests, docs drafts from checked facts | Haiku | small model | low |
| Outside reviewer | the other vendor's strongest or mid model | | high |

Gemini and local models: Gemini as a third-family reviewer or for reading long documents; local models only in the mechanical-helper row.

Three findings sit behind this table.

- Sonnet planners with Opus kept for hard work held quality where it counted. When the rule slipped once ("all workers were Sonnet on a security slice"), an Opus hand review caught it.
- The coordinator stays on Opus because it reads every lane's diff by hand, and those reviews found real defects that the lanes' own tests passed.
- Workers failed at both ends. 36 of 47 recorded workers ran past their 150k-token cap, and later small workers stopped early or sent empty calls. So: no workers on slices under about five files, one capable planner working alone instead, and hard limits written into every worker task (`docs/templates/worker-limits.md`).

## Your own preferences, and how they fit

Before this kit, your routing was Haiku for docs and running tests, Sonnet for writing code, Opus for planning and review. The kit keeps the parts the report supported (Haiku for mechanical work, Sonnet for code, Opus for review and coordination) and changes one: routine slice planning moves from Opus to Sonnet, with Opus kept for the hard slices and the coordinator.

## Swapping seats

Claude builds and Codex reviews, or the other way round. Nothing else changes: both read the same `AGENTS.md` and skills, and the same hook guards both. When Codex runs lanes, restart them with `CLEAR_CMD=/new`.

## Escalation path

Write this into `AGENTS.md` and leave it alone:

- small to mid when acceptance fails twice;
- anything to the strongest tier for an architecture, security or release question;
- never escalate for convenience;
- if the model a task needs is not available, report it and ask; never substitute silently.

## Usage and cost

On a subscription the budget is a quota with a short window (hours) and a weekly window. More agents cost more: one vendor measured an agent at about four times the tokens of a chat, and a multi-agent system at about fifteen times. Parallel lanes pay off on work that splits into independent parts, and waste usage on work that does not.

- Plan by the week at the reset, with a reserve (`tools/usage_pace.py`).
- Check at slice boundaries, not after every action.
- Stop at a clean close, never mid-slice at 100%.
- Idle sessions stop; they never poll.
- Retry a refused shared service from one place with spacing, never from every lane at once.

## Effort, verbosity and what each slice costs

Effort sets how much a model thinks, reads, checks and writes per turn, so it moves the bill and the wait more than any other setting. Benchmarks often quote a model at its maximum effort; that is not what a lane should run at. The kit sets these guards:

| Guard | Where | What it stops |
| --- | --- | --- |
| Effort cap `maxEffortLevel: "xhigh"` | `.claude/settings.json` | A session, skill or subagent running at "max". Raise effort for a hard slice with `claude --effort high` (or `xhigh`); the cap still holds |
| `CLAUDE_CODE_MAX_OUTPUT_TOKENS=32000` | `.claude/settings.json`, `env` | One runaway reply. It cuts a reply off mid-way, so it is a safety net, not a way to make replies shorter |
| `model_reasoning_effort = "medium"`, `model_verbosity = "low"` | `.codex/config.toml` | Codex thinking and writing more than a lane needs |
| `tools/block_large_reads.py` | hook for Claude, Codex and Gemini | Reading a file over 256 KB whole. Search first, then read the part you need |
| Packet and review word budgets | `tools/check_close.sh --packet`, `tools/ctxbudget.py review` | Result packets over 300 words and reviews over 800 words (150 per finding) |
| Tokens on every close line | `tools/lane_close.sh`, `tools/morning_report.py` | Cost you only see at the end of the month |

Before you move a role to a new model, run one real slice on the current model and the same slice on the new one, at the same effort. Compare the token fields on the two close lines, the time, and whether each close passed validation. Your own slice tells you more than a benchmark does.
