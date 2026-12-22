# Claude Code sessions in this repository

Read `AGENTS.md` first. It holds the priorities, the nonnegotiables and the slice workflow for every agent, Claude or not. This file adds only what is specific to Claude Code. Where the two differ, `AGENTS.md` wins on product rules, this file wins on how a Claude session works, and the owner's current instruction wins over both.

- The shell hook in `.claude/settings.json` blocks here-docs, `sed -i`, `pkill -f` and deletes on a variable path. Use the Write and Edit tools instead. If the hook blocks you, do what its message says; never send a test call to probe it.
- Skills live in `.agents/skills/` (linked as `.claude/skills/`). Use `start-slice` to begin a slice and `outside-review` when asked to review.
- Never open a question dialog while other sessions run. Ask in text.
- Before ending any turn that changed state, update `STATE.md` and run `python3 tools/ctxbudget.py check STATE.md`.

@AGENTS.md
<!-- Keep this file under 200 words. Anything that applies to every agent belongs in AGENTS.md. -->
