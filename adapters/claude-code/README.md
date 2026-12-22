# Claude Code adapter

Claude Code is fully supported. `install_kit.sh --tools claude` does all of this for you; the steps are here so you know what it did.

## What gets installed

| File in your repo | What it does |
| --- | --- |
| `CLAUDE.md` | A short pointer to `AGENTS.md` plus the few Claude-only habits. Under 200 words. |
| `.claude/settings.json` | Registers the shell-habit and large-read hooks, caps effort and reply length, and sets permissions (below). |
| `.claude/skills` | A link to `.agents/skills`, so Claude, Codex and Gemini share one copy of each skill. |

## The permissions, and why

- Allowed without asking: the kit's own scripts, read-only git commands and pytest. Each allowed command is one that used to stop a lane at night waiting for a "yes" nobody was there to give.
- Asks first: `git push` and `git tag`. Those reach other people.
- Denied to the file tools: `.env`, keys and certificates. This is an accident guard, not a lock. A script the agent runs can still open those files. Keep real secrets out of any folder an agent can reach.

## Cost guards, and why

- `"maxEffortLevel": "xhigh"` lets a session use every effort level except "max". Higher effort means more thinking, reading and checking per turn, and those tokens are both the bill and the wait. Raise effort for one hard slice with `--effort high` or `--effort xhigh`; nothing gets past the cap, including a skill's or subagent's own `effort` setting.
- `CLAUDE_CODE_MAX_OUTPUT_TOKENS=32000` (in `env`) stops one runaway reply. A reply that hits it is cut off, so keep it generous.
- The large-read hook (`tools/block_large_reads.py`, on Read and Bash) blocks reading a file over 256 KB from the top. The agent is told to grep first and then read a range. Change the limit with `KIT_READ_MAX_KB`.
- Do not put `effortLevel` in `~/.claude/settings.json` expecting it to apply: Claude Code ignores that key in user settings for current models. Set a default in the project file or pass `--effort`.

If you already have a `.claude/settings.json`, the installer leaves it alone, and `--update-tools` never touches it. Merge the `maxEffortLevel`, `env`, `hooks` and `permissions` blocks by hand, then check the file still parses:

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

Set effort in the launch command too: `claude --model opus --effort high` for a hard slice. `/effort` changes it inside a session. The `CLAUDE_CODE_EFFORT_LEVEL` variable overrides both, so leave it unset unless you mean it.

## Clearing context

Claude Code clears with `/clear`. `tools/restart_lane_if_idle.sh` uses `/clear` by default.

## Usage limits

On a subscription plan the limits come in two windows: a short one of a few hours and a weekly one. Read both from `/usage` (or `/status`) at slice boundaries, enter them in `tools/usage_pace.py`, and arm `tools/restart_at_reset.sh` for the short-window reset before you leave the machine.
