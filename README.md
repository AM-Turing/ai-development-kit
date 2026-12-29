<div align="center">

<h1><picture><source media="(prefers-color-scheme: dark)" srcset="docs/readme/mark-dark.svg"><img alt="" src="docs/readme/mark-light.svg" width="64"></picture><br>ai-development-kit</h1>

<b>A starter kit for building software with AI coding agents.</b><br>
Every lesson ships as a script, a hook or a test.

<i>Write it down once · Enforce it every time</i>

<a href="#what-it-does">Overview</a> · <a href="#skill-workflow">Skill Workflow</a> · <a href="#get-started">Get started</a><br>
<a href="#what-is-in-the-box">Contents</a> · <a href="#skills">Skills</a> · <a href="#learn-more">Learn more</a> · <a href="#about">About</a>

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
- 41 skills that your agent loads by name; and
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
| Running slices and lanes | `start-slice`, `slice-brief`, `run-tests`, `judge-failures`, `join-branches`, `merge-batch`, `validate-close`, `outside-review`, `owner-pages`, `coord-restart`, `decisions`, `manage-worktrees`, `after-action` |
| Engineering | `test-driven-development`, `systematic-debugging`, `verification-before-completion`, `requesting-code-review`, `receiving-code-review`, `codebase-design`, `domain-modeling`, `improve-codebase-architecture`, `prototype` |
| Specs and planning | `to-spec`, `to-tickets`, `wayfinder`, `handoff`, `claude-goal` |
| Thinking | `brainstorming`, `grilling`, `grill-me`, `grill-with-docs`, `retro`, `teach` |
| Research | `research`, `market-research` |
| Public writing | `brand-voice`, `article-writing`, `content-engine`, `bio-writer` |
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

Example request: "Use content-engine offline. Turn this approved release note into a LinkedIn draft for operators and an email teaser for managers. Keep the pilot limits in both. Return drafts only."

The [shared guidance](skills/brand-voice/VOICE.md) works without an account or a saved profile. The [blank profile](templates/packets/brand-voice.md) installs as `docs/templates/brand-voice.md`. Keep an approved project copy outside the managed skills tree, for example at `docs/brand/voice.md`, and name it in the brief when needed. Check audience and repository access before saving. No workflow grants permission to send, schedule or publish.

</details>

<details>
<summary><b>Skill inventory and evaluation</b></summary>

<br>

From the kit, run `python3 scripts/skill_inventory.py skills`. From an installed project, run `python3 tools/skill_inventory.py .agents/skills`. Choose one tree. The read-only inventory reports what is on disk, including untracked skills. Use `writing-skills` to review overlapping triggers or compare behavior across versions. Its [evaluation guide](skills/writing-skills/EVALUATION.md) explains the checks and their limits. Both workflows work offline.

</details>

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
