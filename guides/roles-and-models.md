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
