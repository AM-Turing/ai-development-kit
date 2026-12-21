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
| `scripts/` | 22 tools, installed as `tools/` (standard-library Python and bash); `scripts/README.md` lists them | the kit; refresh with `--update-tools` |
| `skills/` | 7 shared skills, installed as `.agents/skills/` | the kit |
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
~/ai-dev-kit/install_kit.sh product ~/projects/my-product --tools claude,codex --ci gitlab
# a personal product on GitHub: no CI file
~/ai-dev-kit/install_kit.sh product ~/projects/my-tool --tools claude,codex
# the planning repository that coordinates lanes across products
~/ai-dev-kit/install_kit.sh planning ~/projects/planning --tools claude,codex
```

The installer never overwrites a file that already exists, so you can run it again safely.

## Check the kit itself

```bash
cd ~/ai-dev-kit
python3 -m unittest discover -s tests          # the kit's own tests
python3 -I scripts/run_hook_tests.py scripts/block_bash_patterns.py
bash scripts/preflight.sh                       # is this machine ready?
```

## Changing the kit

When a project teaches you something new, the wrap-up guide has you change the kit file it affects and add a line to `CHANGELOG.md`. Keep the kit in its own git repository so each lesson is a commit you can trace.
