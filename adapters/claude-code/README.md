# Claude Code adapter

Claude Code is fully supported. `install_kit.sh --tools claude` does all of this for you; the steps are here so you know what it did.

## What gets installed

| File in your repo | What it does |
| --- | --- |
| `CLAUDE.md` | A short pointer to `AGENTS.md` plus the few Claude-only habits. Under 200 words. |
| `.claude/settings.json` | Registers the shell-habit hook and sets permissions (below). |
| `.claude/skills` | A link to `.agents/skills`, so Claude, Codex and Gemini share one copy of each skill. |

## The permissions, and why

- Allowed without asking: the kit's own scripts, read-only git commands and pytest. Each allowed command is one that used to stop a lane at night waiting for a "yes" nobody was there to give.
- Asks first: `git push` and `git tag`. Those reach other people.
- Denied to the file tools: `.env`, keys and certificates. This is an accident guard, not a lock. A script the agent runs can still open those files. Keep real secrets out of any folder an agent can reach.

If you already have a `.claude/settings.json`, the installer leaves it alone. Merge the `hooks` and `permissions` blocks by hand, then check the file still parses:

```bash
python3 -m json.tool .claude/settings.json > /dev/null && echo settings ok
python3 -I tools/run_hook_tests.py tools/block_bash_patterns.py
```

## Launching sessions

Set the model and effort in the launch command, never by asking inside the prompt. The report found sessions drifted onto the wrong model when the choice lived in prose.

```bash
# solo, interactive
claude --model sonnet

# a lane in tmux (multi-lane); the lane reads its brief through the restart prompt
tmux new-window -t dev -n lane-a "cd ~/projects/wt/lane-a && claude --model sonnet"

# coordinator
tmux new-window -t dev -n coord "cd ~/projects/planning && claude --model opus"

# read-only planning or review
claude --permission-mode plan
```

Effort is set with `/model` inside the session or with your Claude Code version's effort flag. Check `claude --help`, because these flags change.

## Clearing context

Claude Code clears with `/clear`. `tools/restart_lane_if_idle.sh` uses `/clear` by default.

## Usage limits

On a subscription plan the limits come in two windows: a short one of a few hours and a weekly one. Read both from `/usage` (or `/status`) at slice boundaries, enter them in `tools/usage_pace.py`, and arm `tools/restart_at_reset.sh` for the short-window reset before you leave the machine.
