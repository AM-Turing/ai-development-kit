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
- Refuses every permission prompt while you are away (`tools/owner_away.py on --hours 10`), so that no prompt holds the night's work. The agent is told and goes on with other work. It never allows anything.
- To let agents push while you are away, take `Bash(git push:*)` out of `ask`. The shell hook refuses a force push either way.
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

## The coordinator's automatic reset

A coordinator that runs until Claude Code compacts it loses detail it never wrote down. The kit resets it at a set share of its context window (50 percent by default), and only after the handoff is written and committed.

- `tools/context_meter.py` is the status line. It shows the share (`ctx 43% of 400K | Opus`) and records it for each session. Claude Code gives this number to the status line but not to hooks, so the meter is required. Add it once per machine to `~/.claude/settings.json`, with the absolute path to the planning repository:

  ```json
  "statusLine": {"type": "command", "command": "python3 -I /ABSOLUTE/PATH/planning/tools/context_meter.py"}
  ```

- `tools/context_reset_hook.py` runs after every tool call (the `PostToolUse` hook). At the reset line it tells the session to hand off. The text depends on where the session runs:
  - In the coordinator's tmux pane, named by `KIT_COORDINATOR_PANE` (for example `dev:coord`) or `--coordinator-pane`: finish the step it is on, rewrite `STATE.md`, add `LOG.md` lines, commit both, and run `tools/coord_reset.sh`.
  - In a lane's pane, as listed in `lanes/lanes.conf`: finish the step, commit, close the slice `UNFINISHED` with a handoff packet at the top of its brief, and stop. The coordinator then relaunches the lane fresh on the same branch.
  - With no coordinator pane set and no lanes listed, the kit is running one session, so the hook applies to that session, in tmux or not. It hands off and asks you to run `/clear` and paste the restart prompt.
  - Any other session is left alone.

  The hook reads `lanes/lanes.conf` beside its own folder on every call (or `--lanes-conf`, or `KIT_LANES_CONF`), so keeping that file current is all the coordinator does. Change the line with `--at` or `KIT_RESET_PCT`.
- With lanes, register the hook and the status line in `~/.claude/settings.json` with absolute paths, not in the planning repository's `.claude/settings.json`. Lanes run in product worktrees, which are other projects, so a project hook never runs in them. A user-level hook runs in every session on the machine. Sessions of other projects are left alone because they match neither the coordinator's pane nor a lane's.
- `tools/watch_lane.sh` also reads the lane's status line. It exits 5 when the context shown is at or over `CTX_LIMIT` (default 75), so the coordinator wakes even when the lane is waiting on a test run. Re-arm it with `CTX_LIMIT=101` while the lane finishes its step.
- `tools/coord_reset.sh` refuses, with the reason, if `STATE.md` is over budget, has a stamp ahead of the clock, is more than 20 minutes old, or is not committed. Otherwise it prints ARMED and starts `tools/send_when_idle.sh`. That script waits until the pane is idle, never types into a dialog, clears the session, and pastes `prompts/coordinator-restart.txt`.

Launch the coordinator with its pane name set:

```bash
tmux new-window -t dev -n coord "cd ~/projects/planning && KIT_COORDINATOR_PANE=dev:coord claude --model opus"
```

The auto-compact window is a separate setting (`autoCompactWindow`, per model under `modelSettings`). On a model with a 1M window, `"auto"` compacts near 400K. The status line reports its share of that window, so 50 percent is about 200K tokens. Compaction stays as the backstop.

## Usage limits

On a subscription plan the limits come in two windows: a short one of a few hours and a weekly one. Read both from `/usage` (or `/status`) at slice boundaries, enter them in `tools/usage_pace.py`, and arm `tools/restart_at_reset.sh` for the short-window reset before you leave the machine.
