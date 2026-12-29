# ai-development-kit design

Approved 2026-12-21. Source material: *Optimized Development with AI* (Edition 1, Nov 2026) and the *ForgeCommand 1.0 After Action Report* (Dec 20, 2026).

## Intent

A starter kit for any project built with AI coding agents. It turns the lessons from both reports into files, scripts and checks that can be copied into a new project on day one. The owner is the only human reader, so the guides are written for one person running several interdependent products.

The main lesson behind the design: every rule that stayed a sentence was broken again, and every rule that became a script, hook, timer or test held. So the kit ships lessons as checks, with prose explaining why.

## Goals

- Works for any product, any AI vendor, cloud or local models.
- Day-one support for Claude Code and Codex CLI. Lighter add-ons for Gemini CLI and local models.
- Two tracks in every guide: Solo (small efforts) and Multi-lane (coordinator plus 2 to 4 lanes; most of the owner's work).
- Guides split by phase: setup, daily, weekly, wrap-up. Each step says what to do, why, and the exact command.
- Full overnight kit: timers for usage resets, watchers, morning report, before-you-leave checklist.
- Wrap-up covers release checklist and scrub, an auto-measured after-action report, archiving, and feeding lessons back into this kit.

## Non-goals

- Not a product or a framework. No installer beyond a copy script.
- No Windows or macOS support. Linux only (tmux, git worktrees, systemd user timers).
- Test-picking and size budgets handle Python and pytest only.
- Does not depend on ForgeCommand. The local adapter marks where ForgeCommand can coordinate local-model lanes later.

## Anti-goals (failure even if it "works")

- Rules copied into several files that drift apart.
- Instruction files that grow without a size limit.
- A guide full of jargon the owner has to translate.
- Scripts that need packages beyond Python's standard library, bash, git, tmux and systemd.

## Approaches considered

1. **Four separate workflow projects, one per tool.** Self-contained, but about 80% duplicated. Picked against: duplicate rules drifted on large projects.
2. **One shared core plus a thin adapter per tool.** One AGENTS.md every tool reads; each adapter holds only that tool's settings, hooks, commands and model names. **Picked.**

## Decided by the owner

- Roles, not vendors: coordinator, lane planner, worker, outside reviewer. Claude coordinates and Codex reviews, or the inverse. Local models act as workers in future, with Claude or Codex planning and reviewing (later via ForgeCommand).
- Model routing follows the report (ECO-D-116, ECO-D-126, lesson r82): Sonnet lane planners; Opus for the coordinator and for concurrency, security and failed-review repairs; no helper workers on small slices; a different vendor reviews.
- Separate planning repository beside the product repositories.
- CI: products bound for a private GitLab with CI pipelines enabled get a **weekly scheduled pipeline** (not per merge, not per release). Products on the personal GitHub get **no CI pipeline**. The local gate is the main evidence everywhere.
- Deliverable: starter kit folder plus markdown guides. All documentation passes through the humanizer skill.

## Calls left to the builder (marked as such)

- Multi-lane runs on tmux and git worktrees, as with previous projects.
- Script names and behaviour follow the report's Appendices G and H, and are generalised.
- Budgets: STATE.md at most 700 words, restart prompt at most 300 words, AGENTS.md at most 1,500 words, CLAUDE.md pointer at most 200 words.
- Gemini and local adapters ship smaller and are marked "not yet battle-tested".
