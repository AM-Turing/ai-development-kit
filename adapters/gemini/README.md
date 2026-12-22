# Gemini CLI adapter (lighter, not yet battle-tested)

Neither source project ran Gemini, so this adapter rests on Gemini CLI's documentation alone. Test it on a scratch repository before trusting it with a night.

## What gets installed

`.gemini/settings.json` does two things:

1. `context.fileName` tells Gemini to load `AGENTS.md` as its instruction file, so it reads the same rules as Claude and Codex. Without it Gemini looks for `GEMINI.md`, and you would end up with a second copy of the rules that drifts.
2. A `BeforeTool` hook runs the same shell-habit guard on `run_shell_command`. Gemini blocks a call when the hook exits 2 and passes the hook's message back to the model.

## Check it

```bash
python3 -m json.tool .gemini/settings.json > /dev/null && echo settings ok
python3 -I tools/run_hook_tests.py tools/block_bash_patterns.py   # includes Gemini-shaped cases
```

Then, in a Gemini session in the repository, ask it to run `sed -i s/a/b/ README.md`. It should be refused with the B2 message.

## Where Gemini fits

Good uses are a second opinion as reviewer (a third model family), reading long documents, and research. Keep it off the coordinator seat until you have run it there by hand for a while.

```bash
gemini -p "Use the outside-review skill on BRANCH against BASE. Contract: docs/slices/SLICE.md."
```

Gemini also reads skills in the shared Agent Skills format. If your version does not pick up `.agents/skills/`, link it: `ln -s ../.agents/skills .gemini/skills`.

## Watchers and restarts

Gemini clears with `/clear`. Its confirmation wording is in `tools/dialog_patterns.txt` as a best guess; when a prompt slips past a watcher, copy its exact text into that file.

## Large reads

`settings.json` also runs `tools/block_large_reads.py` before `read_file` and shell calls. It blocks reading a file over 256 KB whole (`KIT_READ_MAX_KB`) and tells the agent to search first. Gemini keeps no token log that `tools/session_tokens.py` can read, so Gemini lanes close without token counts.
