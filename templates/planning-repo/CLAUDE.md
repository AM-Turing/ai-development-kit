# Claude Code coordinator session

Read `AGENTS.md` in this folder first: it holds the coordinator rules for any vendor. Then read the `AGENTS.md` of each product named in `PROJECTS.md` for the product priorities. Where they differ, the product's `AGENTS.md` wins on product rules and the owner's current instruction wins over both.

- Procedures live in skills under `.agents/skills/` (linked as `.claude/skills/`): `coord-restart`, `validate-close`, `merge-batch`, `decisions`. Use them; do not copy their steps into chat.
- The shell hook in `.claude/settings.json` enforces the shell habits. Do not repeat them in briefs.
- Never answer a permission prompt in another pane. Write it up with `tools/decisions.py add --kind process` and say whether a planner or a worker raised it.
- Ask the owner in text. Never open a question dialog while lanes run.

<!-- Keep this file under 200 words. -->
