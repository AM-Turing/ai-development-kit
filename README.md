# ai-dev-kit

A starter kit for building software with AI coding agents. It turns the lessons from two of my own write-ups into files, scripts and checks anyone can drop into any new project: *Optimized Development with AI* and the *ForgeCommand 1.0 After Action Report*.

It works with any product and any vendor. Claude Code and Codex CLI are fully wired. Gemini CLI and local models have lighter add-ons that have not been used for any significant projects yet.

## Note:

This project was tailored from my own development efforts, mistakes, and best practices.

## The idea behind it

Almost every large loss on major development projects had the same cause: a lesson was written down as a sentence when it needed to be a script, a hook, a timer or a test. The sentence rules were broken again and again (here-docs and `sed -i` alone at least six times). The rules enforced by a test or hook never caused a repeat incident.

So this kit ships each lesson as something that runs, plus a short explanation of why it is there.

## What is in the box

| Folder | What it holds | Who owns it after install |
| --- | --- | --- |
| `guides/` | Plain-language instructions: setup, daily, weekly, wrap-up, plus principles and model routing | you read these |
| `templates/product-repo/` | `AGENTS.md`, `CLAUDE.md`, `STATE.md`, flow page, test lists | you edit these |
| `templates/planning-repo/` | Coordinator rules, lane table, lane brief, restart prompts, project list | you edit these |
| `templates/packets/` | Task, result, finding, review brief, worker limits, early stop | you edit these |
| `scripts/` | Tools installed as `tools/` (standard-library Python and bash); `scripts/README.md` lists them | the kit; refresh with `--update-tools` |
| `skills/` | Shared skills installed as `.agents/skills/` | the kit |
| `adapters/` | Settings for Claude Code, Codex, Gemini and local models | you |
| `ci/` | The weekly GitLab pipeline for business products | you |
| `tests/` | Tests for the kit itself | the kit |

## Start here

1. Read `guides/00-principles.md` once. It is short and everything else depends on it.
2. Follow `guides/01-setup.md` to set up your machine and your first project.
3. Use `guides/02-daily.md` and `guides/03-weekly.md` as checklists.
4. At the end of a release or project, follow `guides/04-wrap-up.md`.

Each guide has a Solo track (one agent session, small efforts) and a Multi-lane track (a coordinator plus two to four lanes, for larger products). Read the Solo track first; the Multi-lane track adds to it.

## Install in one line

```bash
# a product you ship on a private GitLab with CI pipelines enabled
bash "$KIT"/install_kit.sh product ~/projects/my-product --tools claude,codex --ci gitlab
# a personal product on GitHub: no CI file
bash "$KIT"/install_kit.sh product ~/projects/my-tool --tools claude,codex
# the planning repository that coordinates lanes across products
bash "$KIT"/install_kit.sh planning ~/projects/planning --tools claude,codex
```

An ordinary rerun keeps existing file contents. `--update-tools` replaces matching
files in `tools/` and `.agents/skills/`, including local edits. Preview with
`--dry-run` and compare customizations first. See setup guide D1.

## Research

Use `research` for cited factual questions. It works inline with local material.
Ask explicitly for `market-research` to compare segments, alternatives or market
size. For example, “Use market-research offline with these interview notes.
Which buyer group should we interview next, and what would reverse that choice?”
Both use `skills/research/EVIDENCE.md` (under `.agents/` after installation).
Keep private inputs local. Check what Git tracks before saving sensitive notes.

## Public writing

Ask for the first three skills by name. Where a client lacks skill discovery,
read the corresponding `.agents/skills/<name>/SKILL.md` in the installed project.

| Task | Workflow |
| --- | --- |
| Describe the speaker’s style from approved examples | `brand-voice` |
| Write or edit one article, tutorial or standalone newsletter | `article-writing` |
| Adapt an approved asset for a feed, email, video or calendar | `content-engine` |
| Write a profile bio or headline | `bio-writer` |

Example request — “Use content-engine offline. Turn this approved release
note into a LinkedIn draft for operators and an email teaser for managers.
Keep the pilot limits in both. Return drafts only.”

The [shared guidance](skills/brand-voice/VOICE.md) works without an account
or a saved profile. The [blank profile](templates/packets/brand-voice.md)
installs as `docs/templates/brand-voice.md`. Keep an approved project copy
outside the managed skills tree, for example at `docs/brand/voice.md`.
Name it in the brief when needed. Check audience and repository access before
saving. No workflow grants permission to send, schedule or publish.

## Specifications and tickets

Both install modes copy the three project defaults in `docs/agents/` and link them
from newly installed `AGENTS.md` files. Existing projects can review the change with
`bash install_kit.sh product TARGET --link-agent-docs --dry-run`, then omit
`--dry-run` to append the guidance once. Use `planning` for a planning repository.
If your own instructions already cover the tracker, omit the flag.

Invoke `to-spec` and `to-tickets` explicitly. The default tracker writes
`.scratch/<feature-slug>/spec.md` and numbered files under its `issues/`
directory. Edit the target's tracker and labels to change that behavior.
Even `--update-tools` preserves those edits. CI selection is independent.

## Skill inventory and evaluation

From the kit run `python3 scripts/skill_inventory.py skills`. From an installed
project run `python3 tools/skill_inventory.py .agents/skills`. Choose one tree.
The read-only inventory reports what is on disk, including untracked skills.
Use `writing-skills` to review overlapping triggers or compare behavior across
versions. Its [evaluation guide](skills/writing-skills/EVALUATION.md) explains
the checks and their limits. Both workflows work offline.

## Check the kit itself

```bash
cd "$KIT"
python3 -m unittest discover -s tests          # the kit's own tests
python3 -I scripts/run_hook_tests.py scripts/block_bash_patterns.py
bash scripts/preflight.sh                       # is this machine ready?
```

## Changing the kit

When a project teaches you something new, the wrap-up guide has you change the kit file it affects and add a line to `CHANGELOG.md`. Keep the kit in its own git repository so each lesson is a commit you can trace.
