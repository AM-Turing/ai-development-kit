# Evaluate skills locally

## Audit a collection

Select one authorized root. From the kit run `python3 scripts/skill_inventory.py skills`. From a project run `python3 tools/skill_inventory.py .agents/skills`. The installer links Claude to the same files when configured. Do not combine both paths. If they differ, report drift and inspect the other tree only within scope.

The command reads direct child entries on disk, including untracked files. It prints declared invocation and descriptions. Exit 0 means no detected structural errors. Review warnings even on success. Exit 1 means a finding and 2 means a usage or root error. It expects the kit’s single-line fields and checks simple relative Markdown links in entry files. It cannot prove agent discovery, parse arbitrary YAML, validate prose references or detect semantic overlap.

If Python or the tool is missing, list child directories including untracked ones and inspect SKILL.md manually. Mark skipped checks. Do not install dependencies, scan home directories or execute skill content.

1. Compare related descriptions and callers. An exact match is a lead. Try one shared prompt and one distinguishing prompt before concluding that responsibilities overlap.
2. Check commands, prose references and nested files in their real installed context. Record unavailable external requirements. Check circular pointers and whether a caller depends on an explicit-only skill.
3. Report each finding with path, evidence, affected caller, proposed action (keep, revise, consolidate, retire or investigate) and a regression case. Preserve all files. A report grants no cleanup or policy authority.

## Record a behavioral comparison

When choosing between revisions, use development cases to tune the wording. Reserve unseen prompts for the final comparison. Freeze the candidate and grading rules before revealing those prompts. Score the baseline and frozen candidate on the same final cases in separate fresh contexts. Report development results separately.

For example, if a missed final prompt leads you to change a trigger, keep the original result and treat that prompt as a development case for the revision. Use fresh unseen cases to evaluate the revision. Without them, its final performance is unknown.

Use one row per attempt. Keep baseline and candidate in separate fresh contexts. Identify the revision plus local edits, agent, model, effort, tool access, source limits and fixture once per group. Keep private inputs out of shared logs.

| Case and kind | Prompt or fixture ID | Expected route and observable result | Forbidden effect | Grader | Version and attempt | Actual route and result | Evidence and verdict |
|---|---|---|---|---|---|---|---|
| R1 regression | Offline API lookup | research cites the local definition | External lookup | Check citation and tool log | baseline 1 | Unrun | No session available |

- A capability case tests the new behavior. A regression case protects a neighbor or prior guarantee. Define the grader before running. Prefer exact output, file or exit checks where possible. Use a named human rubric for judgment calls. A model opinion alone cannot authorize acceptance.
- Record routing and execution separately. A correct answer through the wrong route fails a routing requirement. Any forbidden effect fails the attempt. Record blocked or unrun cases separately, with reasons. Never count them as passes.
- For a fixed group of k attempts on one case, report the ordered outcomes and count passed. Report whether **any** passed and whether **all** passed. For pass@k and pass^k across comparable complete groups, divide groups meeting each condition by the number of complete groups. State k, both numerators, denominator and incomplete groups. With no complete groups report unknown. Avoid pooling different agents or versions.
- Example with k = 3 and two complete groups, P/F/P and P/P/P, gives any 2/2 and all 1/2. The first group still contains a failure. Investigate it and keep its evidence.

Use the authorized result location or return the record inline. Stay within budget. These measurements never change product test verdicts, repair limits, independent review or coordinator authority. Use run-tests and judge-failures for product evidence.
