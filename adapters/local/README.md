# Local models adapter (lighter, not yet battle-tested)

The plan: local models do a growing share of the work as workers, with Claude or Codex planning, reviewing and coordinating, and later with ForgeCommand coordinating local lanes. This adapter covers the setup and the limits that keep a local model useful instead of quietly wrong.

## What local models are for

Small-tier work where a subtle error is cheap to catch:

- inventory and search ("list every caller of X with file:line");
- running listed tests and reporting the counts;
- drafting docs from facts already checked;
- generating fixtures and demo data;
- mechanical edits with an exact spec.

Never on a local model: architecture, security boundaries, release acceptance, or reviewing its own work. Route by the cost of being wrong.

## Setup that avoids the known traps

```bash
# Always set the context size. Some runtimes default to a few thousand tokens and silently drop
# the oldest text when it overflows, which is usually the instructions and tool descriptions.
OLLAMA_CONTEXT_LENGTH=32768 OLLAMA_NUM_PARALLEL=1 ollama serve
ollama ps                              # confirm loaded size, context and processor share
curl -s http://127.0.0.1:11434/api/tags  # bound to the local address only
```

Five choices worth copying from the reference machine in the guide (a 128 GB unified-memory mini PC):

1. Run the model as an always-on managed service, so no session pays the load time.
2. Start offline: the service refuses to download anything, so today's model is yesterday's model. Upgrades become deliberate.
3. Bind to the local address only.
4. Set an output cap per answer, so one runaway answer cannot hold a slot for an hour.
5. Set the number of parallel slots on purpose and measure both speeds (prompt and generation) before deciding how to shape the work.

On a local model, tokens are waiting time. Every habit that keeps context small matters more here than with a hosted model: short briefs, files named in the task, results under 25 lines.

## Running a local worker

Any runner that reads `AGENTS.md` works (Codex with a local provider, OpenCode, Aider). With Codex:

```bash
codex --config model_provider="ollama" --model MODEL_NAME \
  exec --sandbox workspace-write "Follow docs/templates/worker-limits.md. Task: ..."
```

Give local workers tighter limits than `worker-limits.md`: fewer files, one test file, an exact output format. Have the planner check every local result with `tools/check_close.sh` and read the diff.

## ForgeCommand hook-in point (later)

When ForgeCommand coordinates local lanes, it replaces the tmux and timer layer only. Keep these contracts the same so nothing else changes:

- briefs follow `lanes/LANE-BRIEF-TEMPLATE.md`;
- a lane closes with one line written by `tools/lane_close.sh` (`CLOSE lane=... slice=... state=... tip=...`);
- decisions go through `tools/decisions.py`;
- acceptance is `tools/check_close.sh` plus a hand read of the diff.

ForgeCommand is the product that enforces "work is accepted because required evidence passes, not because a worker reports success", so its acceptance path should call the same checks.
