# Codex CLI adapter

Codex is fully supported, in either seat: as the outside reviewer of Claude's work, or as the coordinator and lanes with Claude reviewing.

## What gets installed

| File | What it does |
| --- | --- |
| `AGENTS.md` | Codex reads it natively. Nothing else is needed for the rules. |
| `.agents/skills/` | Codex reads skills from here natively. |
| `.codex/config.toml` | Sandbox, approvals and the shell-habit hook. |

## Turning it on

1. Start Codex in the repository and mark the project as trusted when asked. Codex ignores a project's `.codex/` folder until you do.
2. Run `/hooks` and approve the shell-habit hook. Codex will not run a new hook until you review it.
3. Check the hook works: `python3 -I tools/run_hook_tests.py tools/block_bash_patterns.py`.

## Codex as the outside reviewer (the usual setup)

A reviewer from another vendor has different blind spots. On a previous project, the outside reviewer found real defects in almost every first pass. Run it read-only:

```bash
codex exec --sandbox read-only \
  "Use the outside-review skill. Review branch BRANCH against BASE. Contract: docs/slices/SLICE.md."
```

Give it the evidence and the question, not your conclusion. Watch its daily allowance: on a previous project, refused calls during a limit still counted against the review budget, so retry from one place with spacing, never from every lane at once.

## Codex as coordinator or lane

```bash
tmux new-window -t dev -n lane-c "cd ~/projects/wt/lane-c && codex"
```

Set the model and effort at launch (`codex --model MODEL -c model_reasoning_effort=medium`), not in the prompt. Codex starts a fresh conversation with `/new`, so restart its lanes with:

```bash
CLEAR_CMD=/new tools/restart_lane_if_idle.sh dev:lane-c prompts/lane-restart.txt $LANE_ROOT/c/restart.log
```

If Codex's approval prompt wording in your version differs from the lines in `tools/dialog_patterns.txt`, add it there so watchers and restarts recognize it.

## Model names

A previous projects routing table used four Codex models by tier (strongest for architecture and security, a mid model for building and review, one for screens, a small one for mechanical work). Model names change; keep them only in the Roles and models table of each `AGENTS.md`.

## Cost guards

`config.toml` keeps `model_reasoning_effort = "medium"` and sets `model_verbosity = "low"`, so answers are shorter on models that support it; code and commands are not shortened. Raise effort for one hard slice with `codex -c model_reasoning_effort=high`, never in the project file. A second hook runs `tools/block_large_reads.py` on every shell call and blocks a plain `cat` of a file over 256 KB (`KIT_READ_MAX_KB`), because Codex reads files through the shell.
