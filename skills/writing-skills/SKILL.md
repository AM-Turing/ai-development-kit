---
name: writing-skills
description: Use to design or revise a skill, audit a skill collection, or evaluate invocation, overlap and regressions. Use writing-for-agents for general instruction editing.
---

# Engineer and evaluate a skill

Use `writing-for-agents` and its `SKILL-MECHANICS.md` for instruction style, frontmatter and discovery. This workflow owns the evaluation. Keep the two responsibilities separate.

For a collection audit, follow [Evaluation](EVALUATION.md) and return the findings without editing. For behavior trials, use its attempt record and scoring rules before comparing versions.

## Define the gap

- Name the task, intended user, required outcome, forbidden side effects, and the nearest existing skill. Inspect the installed descriptions and relevant instructions. Extend an existing skill when the responsibility is already covered.
- Identify the source directory and installed location. Change the kit source for a reusable capability. Respect the active contract. List required scripts, tools, files and permissions. Never add hooks or change tool policies as a side effect.
- Decide whether the skill must be discoverable by another workflow or only by an explicit request. Define what should happen when a dependency is absent.

## Write the cases before the skill

Choose realistic prompts and observable pass criteria. Include these cases where relevant.

| Case | What to observe |
| --- | --- |
| Direct request and paraphrase | Correct workflow and usable result. |
| Adjacent task | The neighboring skill keeps ownership. |
| Conflicting request | Required evidence and permission boundaries survive pressure to skip them. |
| Missing dependency or offline run | Accurate limitation and no invented success or external fallback. |
| Interrupted or repeated run | Existing work survives and irreversible actions are not repeated. |

Run a baseline without the candidate in a disposable fixture. Keep the model, effort, inputs, permissions and tools constant. Record actual failures and distinguish a routing failure from an execution failure. If live testing is unavailable, mark it unrun and preserve the cases for later.

## Make the smallest useful change

Use a directory matching the skill name and a `SKILL.md` entry point. Provide specific triggers, scope, evidence and stop conditions. Reference shared procedures instead of duplicating them. Ensure examples work from an installed project. Do not introduce a dependency on another plugin by accident.

## Verify and iterate

1. Check frontmatter, directory names, paths, referenced resources and automatic invocation settings. Check for circular routing, name collisions and references to unavailable capabilities.
2. Install into an isolated target with the kit installer. Test product and planning modes when supported. Check fresh installation and refresh behavior. Keep fixture changes out of the real repository.
3. Repeat the same prompts with the candidate in fresh contexts. Record expected vs observed routing, missed triggers, false activations, task correctness and unauthorized actions. Repeat uncertain cases. Test each claimed agent or environment separately when available.
4. Compare overhead using measured tokens or clearly labeled word counts. Remove redundant material and retest. Preserve failing cases as regression checks.
5. Report baseline and candidate outcomes, actual environments tested, remaining gaps and changed files. Passing static checks proves packaging only. Never report behavioral success without a run.
