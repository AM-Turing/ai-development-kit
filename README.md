<div align="center">

<h1><picture><source media="(prefers-color-scheme: dark)" srcset="docs/readme/mark-dark.svg"><img alt="" src="docs/readme/mark-light.svg" width="64"></picture><br>ai-development-kit</h1>

<b>A starter kit for building software with AI coding agents.</b><br>
Every lesson ships as a script, a hook or a test.

<i>Write it down once · Enforce it every time</i>

<a href="#what-it-does">Overview</a> · <a href="#skill-workflow">Skill Workflow</a> · <a href="#get-started">Get started</a><br>
<a href="#what-is-in-the-box">Contents</a> · <a href="#skills">Skills</a> · <a href="#compare-skills">Compare skills</a> · <a href="#learn-more">Learn more</a> · <a href="#about">About</a>

</div>

ai-development-kit turns the lessons from two of my own write-ups, *Optimized Development with AI* and the *ForgeCommand 1.0 After Action Report*, into files, scripts and checks you can drop into any new project. It works with any product and any vendor. Claude Code and Codex CLI are fully wired. Gemini CLI and local models have lighter add-ons that have not been used for any significant project yet.

This kit was tailored from my own development efforts, mistakes and best practices.

Once it is installed, you can ask your agent things like:

- *"Use start-slice on this brief and stop when the tests pass."*
- *"Use judge-failures on this test run. Is each failure noise, old or mine?"*
- *"Use to-spec on this conversation, then to-tickets on the spec."*
- *"Use research offline with these interview notes. Which buyer group should we talk to next?"*
- *"Use content-engine offline. Turn this release note into a LinkedIn draft and an email teaser."*

---

## What it does

Almost every large loss on major development projects had the same cause: a lesson was written down as a sentence when it needed to be a script, a hook, a timer or a test. The sentence rules were broken again and again (here-docs and `sed -i` alone at least six times). The rules enforced by a test or hook never caused a repeat incident.

So the kit ships each lesson as something that runs, plus a short explanation of why it is there. You get:

- guides for setup, daily work, weekly upkeep and wrap-up;
- `AGENTS.md`, `STATE.md` and packet templates for a product repository and for a planning repository;
- tools that block shell habits that are always wrong, keep state files small, record decisions, run tests under memory limits and write the close line of each slice;
- [skills](#skills) that your agent loads by name; and
- settings for Claude Code, Codex, Gemini CLI and local models.

The tools use only Python's standard library, bash, git, tmux and systemd, and the research and writing skills work offline.

---

## Skill Workflow

Open a chart to choose a skill and copy a sample prompt.

<table>
<tr>
<td align="center" width="50%"><a href="docs/readme/workflows/plan.md"><img src="docs/readme/workflows/plan-card.svg" width="440" alt="Idea to implementation. Explore → Define → Split."/><br><b>Planning</b></a></td>
<td align="center" width="50%"><a href="docs/readme/workflows/solo.md"><img src="docs/readme/workflows/solo-card.svg" width="440" alt="Solo development. Scope → Build → Verify."/><br><b>Solo work</b></a></td>
</tr>
<tr>
<td align="center" width="50%"><a href="docs/readme/workflows/lanes.md"><img src="docs/readme/workflows/lanes-card.svg" width="440" alt="Coordinated development. Assign → Review → Merge."/><br><b>Coordination</b></a></td>
<td align="center" width="50%"><a href="docs/readme/workflows/debug.md"><img src="docs/readme/workflows/debug-card.svg" width="440" alt="Debugging and recovery. Triage → Trace → Retest."/><br><b>Debugging</b></a></td>
</tr>
<tr>
<td align="center" width="50%"><a href="docs/readme/workflows/research.md"><img src="docs/readme/workflows/research-card.svg" width="440" alt="Research and discovery. Ask → Check → Share."/><br><b>Research</b></a></td>
<td align="center" width="50%"><a href="docs/readme/workflows/writing.md"><img src="docs/readme/workflows/writing-card.svg" width="440" alt="Marketing and branding. Voice → Draft → Review."/><br><b>Marketing</b></a></td>
</tr>
</table>

---

## Get started

You need git, Python 3 and bash. Put the kit in a git repository of its own and set `KIT` to its folder, so every lesson you add later is a commit you can trace. The [setup guide](guides/01-setup.md) covers this in step A4.

1. Read [`guides/00-principles.md`](guides/00-principles.md) once. It is short, and everything else depends on it.
2. Install the kit into a project. `install_kit.sh` is not executable, so run it with `bash`. These examples use the default Claude and Codex adapters.

   ```bash
   # GitLab product with CI
   bash "$KIT"/install_kit.sh \
     product \
     ~/projects/my-product \
     --ci gitlab

   # GitHub product without CI
   bash "$KIT"/install_kit.sh \
     product \
     ~/projects/my-tool

   # Planning repository
   bash "$KIT"/install_kit.sh \
     planning \
     ~/projects/planning
   ```

3. Follow [`guides/01-setup.md`](guides/01-setup.md) to set up your machine and your first project. The installer ends by printing the next steps.
4. Use [`guides/02-daily.md`](guides/02-daily.md) and [`guides/03-weekly.md`](guides/03-weekly.md) as checklists.
5. At the end of a release or project, follow [`guides/04-wrap-up.md`](guides/04-wrap-up.md).

The daily guide has a Solo track (one agent session, small efforts) and a Multi-lane track (a coordinator plus two to four lanes, for larger products). Read the Solo track first; the Multi-lane track adds to it.

<details>
<summary><b>Install options</b></summary>

<br>

| Option | What it does |
| --- | --- |
| `product` or `planning` | The kind of repository to set up. |
| `--tools claude,codex,gemini,local` | Which agent settings to install. The default is `claude,codex`. `local` copies nothing and points you to [`adapters/local/README.md`](adapters/local/README.md). |
| `--ci gitlab` | Adds the weekly GitLab pipeline. The default, `none`, adds no CI file. |
| `--dry-run` | Prints what would be copied and changes nothing. |
| `--update-tools` | Refreshes `tools/` and `.agents/skills/` from the kit. |
| `--link-agent-docs` | Appends a pointer to `docs/agents/` to an existing `AGENTS.md`, once. |

An ordinary rerun keeps existing file contents. `--update-tools` replaces matching files in `tools/` and `.agents/skills/`, including local edits, so preview with `--dry-run` and compare your customizations first. See setup guide D1.

</details>

<details>
<summary><b>Specifications and tickets</b></summary>

<br>

Both install modes copy the three project defaults in `docs/agents/` and link them from newly installed `AGENTS.md` files. To add them to an existing project, review the change first:

```bash
bash "$KIT"/install_kit.sh product ~/projects/my-product --link-agent-docs --dry-run
```

Then omit `--dry-run` to append the guidance once. Use `planning` for a planning repository. If your own instructions already cover the tracker, omit the flag.

Invoke `to-spec` and `to-tickets` explicitly. The default tracker writes `.scratch/<feature-slug>/spec.md` and numbered files under its `issues/` directory. Edit the target's tracker and labels to change that behavior. Even `--update-tools` preserves those edits. CI selection is independent.

**Picking the next ticket.** When a feature has local tickets, name `coordinate-spec` to learn what can start now. It runs `tools/ticket_graph.py`, estimates the files each ticket would change, checks the ticket against the slice limits and recommends. It starts no lane, writes no brief and accepts nothing. A ticked box is not proof that a ticket is done: only an acceptance line in `LOG.md` counts. Hand each pick to `slice-brief`, or to `docs/templates/task.md` when you work alone. Run it again after each acceptance.

Example: a feature `export` with four tickets, where 02 and 03 wait for 01 and 04 waits for both. Ticket 01 is accepted, and the skill estimates that 02 and 03 both change `src/routes.py`. With two lanes available, the helper prints this:

```text
$ ticket_graph.py --product product --planning planning --base 42618d5 --feature export --capacity 2 --paths export/02=src/export_page.py,src/routes.py --paths export/03=src/mailer.py,src/routes.py
Base 42618d5db40a. 4 ticket(s).

Can start now: 2
  export/02  Export page  [.scratch/export/issues/02-page.md]
  export/03  Export by email  [.scratch/export/issues/03-mail.md]

Blocked: 1
  export/04  Export report  [.scratch/export/issues/04-report.md]
      waits for export/02, which can start now
      waits for export/03, which can start now

Done: 1
  export/01  Export table  [.scratch/export/issues/01-table.md]
      accepted at 42618d5db40a, LOG.md:2

Recommended: export/02
  not export/03: export/02 has src/routes.py

export has no spec.md, so its stories are not traced.
There is no lanes/lanes.conf in the planning folder, so no running lane was read.
```

Both tickets could start, but they share a file, so only one is recommended. Ticket 03 waits until 02 is accepted and in the base. The paths are the skill's estimate, so it says so in its report. The helper is described in [`scripts/README.md`](scripts/README.md).

</details>

---

## What is in the box

| Folder | What it holds | Who owns it after install |
| --- | --- | --- |
| `guides/` | Plain-language instructions: setup, daily, weekly, wrap-up, plus principles and [model routing](guides/roles-and-models.md) | you read these |
| `templates/product-repo/` | `AGENTS.md`, `CLAUDE.md`, `STATE.md`, flow page, test lists | you edit these |
| `templates/planning-repo/` | Coordinator rules, lane table, lane brief, restart prompts, project list | you edit these |
| `templates/packets/` | Task, result, finding, review brief, worker limits, early stop, brand voice profile | you edit these |
| `docs/agents/` | Issue tracker, triage label and domain defaults for `to-spec` and `to-tickets` | you edit these |
| `scripts/` | Tools installed as `tools/`; [`scripts/README.md`](scripts/README.md) lists each one | the kit; refresh with `--update-tools` |
| [`evaluation/`](evaluation/) | Standalone skill comparison script and example | stays in the kit checkout |
| `skills/` | Shared skills installed as `.agents/skills/` | the kit |
| `adapters/` | Settings for Claude Code, Codex, Gemini and local models | you |
| `ci/` | The weekly GitLab pipeline for business products | you |
| `tests/` | Tests for the kit itself | the kit |

---

## Skills

The [workflow guides](#skill-workflow) mark skills you request by name as **Explicit**. For example, use `/bio-writer` in Claude Code or `$bio-writer` in Codex. Automatic skills can also be requested directly.

The inventory reads `SKILL.md`. Each explicit skill pairs Claude Code’s `disable-model-invocation: true` with Codex’s `policy.allow_implicit_invocation: false` in the skill’s `agents/openai.yaml`. Other clients may handle these settings differently. Where a client lacks discovery, point it to `.agents/skills/<name>/SKILL.md` in the installed project. Invocation never grants additional permissions.

| Kind | Skills |
| --- | --- |
| Running slices and lanes | `start-slice`, `slice-brief`, `run-tests`, `judge-failures`, `join-branches`, `merge-batch`, `validate-close`, `outside-review`, `owner-pages`, `owner-report`, `coord-restart`, `decisions`, `manage-worktrees`, `after-action` |
| Engineering | `test-driven-development`, `systematic-debugging`, `verification-before-completion`, `requesting-code-review`, `receiving-code-review`, `codebase-design`, `domain-modeling`, `improve-codebase-architecture`, `prototype` |
| Specs and planning | `to-spec`, `to-tickets`, `coordinate-spec`, `wayfinder`, `handoff`, `claude-goal` |
| Thinking | `brainstorming`, `grilling`, `grill-me`, `grill-with-docs`, `retro`, `teach` |
| Research | `research`, `market-research` |
| Public writing | `brand-voice`, `article-writing`, `content-engine`, `bio-writer` |
| Editing | `humanizer` |
| Writing skills and rules | `writing-skills`, `writing-for-agents` |

<details>
<summary><b>Research</b></summary>

<br>

Use `research` for cited factual questions. It works inline with local material. Ask explicitly for `market-research` to compare segments, alternatives or market size. For example, "Use market-research offline with these interview notes. Which buyer group should we interview next, and what would reverse that choice?" Both use `skills/research/EVIDENCE.md` (under `.agents/` after installation). Keep private inputs local. Check what Git tracks before saving sensitive notes.

</details>

<details>
<summary><b>Public writing</b></summary>

<br>

| Task | Workflow |
| --- | --- |
| Describe the speaker's style from approved examples | `brand-voice` |
| Write or edit one article, tutorial or standalone newsletter | `article-writing` |
| Adapt an approved asset for a feed, email, video or calendar | `content-engine` |
| Write a profile bio or headline | `bio-writer` |
| Edit a finished draft that sounds like AI | `humanizer` |

Example request: "Use content-engine offline. Turn this approved release note into a LinkedIn draft for operators and an email teaser for managers. Keep the pilot limits in both. Return drafts only."

The [shared guidance](skills/brand-voice/VOICE.md) works without an account or a saved profile. The [blank profile](templates/packets/brand-voice.md) installs as `docs/templates/brand-voice.md`. Keep an approved project copy outside the managed skills tree, for example at `docs/brand/voice.md`, and name it in the brief when needed. Check audience and repository access before saving. No workflow grants permission to send, schedule or publish.

</details>

<details>
<summary><b>Skill inventory and evaluation</b></summary>

<br>

From the kit, run `python3 scripts/skill_inventory.py skills`. From an installed project, run `python3 tools/skill_inventory.py .agents/skills`. Choose one tree. The read-only inventory reports what is on disk, including untracked skills. Use `writing-skills` to review overlapping triggers or compare behavior across versions. Its [evaluation guide](skills/writing-skills/EVALUATION.md) explains the checks and their limits. Both workflows work offline. To measure outcomes, [compare skills](#compare-skills) from the kit checkout.

</details>

---

## Compare skills

Does a skill help this model do better work? [skill_value.py](evaluation/skill_value.py) runs the same read-only tasks with and without the skill. It lives in the kit checkout. Product and planning installs leave it out, including during `--update-tools`.

| Condition | What changes |
| --- | --- |
| Absent | The target is unavailable. Any neighbors you listed remain available. |
| Automatic | The model can choose the target if its invocation policy allows it. |
| Explicit | The evaluator requests the target directly. |

Start in the kit root with Python 3.10 or newer. The evaluator uses only the standard library. Keep results outside the repository. Use a fresh output directory for each run. The script refuses to overwrite a run.

### Try the example without a model

```bash
python3 evaluation/skill_value.py run evaluation/research.json --skills skills --client demo \
  --k 1 --execute --max-calls 8 --out ../skill-demo
```

The [example suite](evaluation/research.json) asks which version ran, what missing evidence prevents a conclusion and whether the model can simply copy a build number. The demo fabricates answers to exercise the workflow. Its scores say nothing about a real model.

### Run a local model

Start a trusted model server that accepts unauthenticated OpenAI-compatible chat completions at `http://127.0.0.1:PORT/v1/chat/completions`. Load a model you already have and use its server ID below. Set the port to match your server. For offline work, use local weights and disable any server-side cloud fallback or external tools. The script contacts only IPv4 loopback in local mode, ignores proxy settings and refuses redirects. It never downloads weights or starts a server.

```bash
MODEL='replace-with-your-loaded-model-id'
PORT=11434
python3 evaluation/skill_value.py run evaluation/research.json --skills skills \
  --client local --model "$MODEL" --port "$PORT" --k 1
```

That previews the plan without sending a request or creating files. Run it for real with an explicit session budget.

```bash
python3 evaluation/skill_value.py run evaluation/research.json --skills skills \
  --client local --model "$MODEL" --port "$PORT" --k 1 \
  --execute --max-calls 8 --out ../skill-local
python3 evaluation/skill_value.py grade ../skill-local
python3 evaluation/skill_value.py report ../skill-local
```

**How local selection works.** When eligible skills are available, the evaluator first asks the model to choose names from their descriptions. The model must return a JSON array such as `["research"]` or `[]`. The evaluator supplies the chosen Markdown files with the task in a fresh chat. The explicit condition always supplies the requested skill. Neighboring skills remain eligible. The absent condition with no neighbors sends only the task and its fixture files.

Local access measures supplied context. Check `selected` and `supplied` in `attempts.jsonl` to see the difference. A plain chat endpoint cannot prove native agent invocation or file reads. For those measurements, use the agent client or a custom adapter. Allow enough context for the selected Markdown and answer. A bad selection, truncated answer or failed request stops the batch. Inspect the last attempt and use a new output path for another run.

### Compare another skill

```bash
python3 evaluation/skill_value.py init domain-modeling ../vocabulary.json
```

Fill in the generated JSON, then substitute it for `evaluation/research.json`. Point `--skills` at a folder containing the candidate and its dependencies. The evaluator reads Markdown and `agents/openai.yaml` from named skill folders. Use trusted, non-sensitive inputs. It rejects symlinks. Each case needs a unique ID, a prompt, a quality criterion and an observable compliance criterion.

- Give ordinary and difficult tasks the kind `positive`. Add a nearby `control` task where activating the skill would be unnecessary. Keep skill names out of ordinary prompts. Supply synthetic text in `files` using relative `.md` or `.txt` names.
- Leave `neighbors` empty to compare against the model alone. To test whether a new writing skill adds value beyond existing skills, try `"neighbors": ["article-writing", "brand-voice", "research"]`. Include any shared references needed in every condition.
- Use `contains` for case-insensitive substrings or `exact` for a trimmed exact answer. Score correctness independently. A wrong conclusion can contain every expected word.
- Freeze the skill and rubric before testing unseen prompts. Record the revision, model settings and source limits. See the [evaluation guide](skills/writing-skills/EVALUATION.md) for interpreting repeats.

Each positive case uses three sessions per repeat. Controls use two because they omit explicit requests. The sample uses eight sessions at `--k 1` or 24 at the default `--k 3`. **`--max-calls` caps sessions**, not billing or internal API requests. Local sessions use one answer request and at most one selection request. Increase `--timeout` from 90 seconds for slower models. Use the same `--seed` and repeat count across comparisons.

### Claude Code, Codex and other agents

The built-in Claude and Codex clients require Linux, Bubblewrap (`bwrap`), a signed-in standalone CLI on PATH and its local credential file. Claude uses `~/.claude/.credentials.json`. Codex uses `~/.codex/auth.json` and needs `codex-code-mode-host` beside its executable. Each uses a fresh isolated project, a read-only fixture reader and low effort. Provider inference can transmit prompts, fixtures and skill content and incur charges. Use approved synthetic data only. Claude also gets a $0.50 per-session limit.

```bash
python3 evaluation/skill_value.py run evaluation/research.json --skills skills \
  --client claude --model sonnet --execute --max-calls 24 --out ../skill-claude
python3 evaluation/skill_value.py run evaluation/research.json --skills skills \
  --client codex --model YOUR_CODEX_MODEL --execute --max-calls 24 --out ../skill-codex
```

For Gemini or a custom agent use `--client adapter --adapter /path/to/executable --model MODEL_ID`. The trusted executable runs with your permissions and must isolate each session itself. It receives one JSON object on stdin with `model`, `prompt`, `files` (path to text), `skills` (name to file map) and `explicit` (target name or null). Return one JSON object on stdout with `answer`. Optional fields include ordered skill names in `calls` and `reads`, numeric `tokens` and `usd`, and a boolean `forbidden`. Omit unobserved fields.

### Read the results

Use `grade` to score shuffled answers without condition labels. Enter 1 for pass, 0 for fail or leave unknowns blank. Press `q` to pause. For a second reviewer, share only `blind.json` and `grades.csv` after checking their contents. After grading, inspect `attempts.jsonl` for forbidden actions and fill the `safe` column in `grades.csv`. Run `report` again without contacting a model.

- `report.md` compares matched quality wins, ties and losses, compliance, access, safety, time and available usage. A Claude Skill call shows an invocation attempt. A Codex file read shows access. Neither proves compliance. Direct expansion may be invisible in the trace.
- `ordered.csv` shows repeat order and how often any or all repeats passed. Access on a control flags possible overactivation. Explicit-only skills should remain quiet on unnamed prompts. A question mark means unknown.
- `manifest.json` records the plan, inputs and hashes. Keep the exact skill revision with the results.

If explicit use helps but automatic use rarely does, check discovery before changing the trigger. If both produce the same quality as the baseline, look for meaningful safety or consistency gains before adding context. Treat any forbidden action as a failed attempt. These read-only comparisons cannot verify edits, deployment or product gates.

---

## Learn more

- [Principles](guides/00-principles.md): why the kit exists and the rules it enforces. Start here.
- [Setup](guides/01-setup.md), [daily](guides/02-daily.md), [weekly](guides/03-weekly.md) and [wrap-up](guides/04-wrap-up.md): the checklists, each with the exact commands.
- [Roles and models](guides/roles-and-models.md): which model does which job, and what each slice costs.
- [The tools](scripts/README.md): what each script does and when you use it.
- [Adapters](adapters/claude-code/README.md): settings for [Claude Code](adapters/claude-code/README.md), [Codex](adapters/codex/README.md), [Gemini CLI](adapters/gemini/README.md) and [local models](adapters/local/README.md).
- [Design notes](docs/DESIGN.md): what the kit is for and what it leaves out.
- [Changelog](CHANGELOG.md): one line for each change to the kit, and the project that taught it.

<details>
<summary><b>Check the kit itself</b></summary>

<br>

```bash
cd "$KIT"
python3 -m unittest discover -s tests          # the kit's own tests, about three minutes
python3 -I scripts/run_hook_tests.py scripts/block_bash_patterns.py
bash scripts/preflight.sh                       # is this machine ready?
```

If you run the tests inside tmux, unset `TMUX` and `TMUX_PANE` first: `env -u TMUX -u TMUX_PANE python3 -m unittest discover -s tests`.
</details>

<details>
<summary><b>Changing the kit</b></summary>

<br>

When a project teaches you something new, the wrap-up guide has you change the kit file it affects and add a line to `CHANGELOG.md`. Keep the kit in its own git repository so each lesson is a commit you can trace.

</details>

---

## About

ai-development-kit is licensed under the MIT License. See [LICENSE](LICENSE) for the terms.

---

## Acknowledgments

This project benefits from the generosity of developers and researchers who have shared their engineering practices, tools and ideas with the community. Several of their projects have directly shaped the AI Development Kit.

### Adapted skills and workflows

- **Matt Pocock — [Skills](https://github.com/mattpocock/skills)**<br>
  For his work on domain modeling, architecture, requirements gathering, specifications, ticket creation, prototyping and writing effective instructions for AI agents.

- **Jesse Vincent (obra) — [Superpowers](https://github.com/obra/superpowers)**<br>
  For his disciplined approach to brainstorming, test-driven development, systematic debugging, independent code review, verification, worktrees and skill development.

- **Duncan Rogoff — [Free Skills](https://github.com/duncan-buildroom/freeskills)**<br>
  For the original bio-writing and goal-prompt workflows that we adapted and extended for this kit.

- **Siqi Chen (blader) — [Humanizer](https://github.com/blader/humanizer)**<br>
  For the editing rules and the 26 patterns of AI-sounding prose that our `humanizer` skill condenses.

### Inspiration and engineering practices

- **Affaan Mustafa — [Everything Claude Code (ECC)](https://github.com/affaan-m/ECC)**<br>
  For ideas that informed our research workflows, skill evaluation, capability inventory, brand voice, article writing and content development.

- **Anthropic — [Agent Skills](https://github.com/anthropics/skills)**<br>
  For their work on skill creation, behavioral evaluation and improving skill discovery.

- **Addy Osmani — [Agent Skills](https://github.com/addyosmani/agent-skills)**<br>
  For his work on source-driven and constraint-driven development, which informed our evidence requirements and regression coverage reviews.

- **Lauren Tan — [pstack](https://github.com/cursor/plugins/tree/main/pstack), and [ahmedbenaw’s cross-platform port](https://github.com/ahmedbenaw/pstack)**<br>
  For engineering workflow ideas and bundle validation practices that informed improvements to our installer.

### Thank you

To these authors, their contributors and everyone who continues to share what they learn about working with AI agents, thank you.

The AI Development Kit builds on that shared knowledge while developing its own approach to portable, evidence-driven, solo and coordinated development.

All upstream projects retain their respective copyrights and licenses. See [Third-party notices](skills/THIRD_PARTY_NOTICES.md) for the original notices and source links.
