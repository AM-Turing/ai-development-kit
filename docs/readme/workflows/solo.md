[← Skill Workflow](../../../README.md#skill-workflow)

# Solo development

Use one approved brief for one behavior change. Here the task is to reject an empty date range.

<p align="center"><a href="solo.svg"><img src="solo.svg" width="480" alt="Check the approved brief. How did the tests go? Failed or skipped → judge-failures. All passed → Review if required. After all required checks → verification-before-completion."/></a></p>

Keep architectural exploration outside a frozen slice unless assigned. Route failures and skips to [debugging](debug.md). Recheck any repaired tip. Preserve required independent review, then return the result, update solo state and stop.

When independent review is required, name the role explicitly. The builder uses `requesting-code-review` to prepare a neutral brief. Only the assigned independent reviewer uses [`outside-review`](../../../skills/outside-review/SKILL.md) to inspect the change read-only. The recipient uses `receiving-code-review` to check returned findings. Preparing the brief never satisfies the review requirement.

You can invoke any of these directly. For example, the builder can start with `/requesting-code-review` in Claude Code or `$requesting-code-review` in Codex.

## Choose a skill

Pick the entry that matches your task. For **Explicit** entries, start the prompt with `/skill-name` in Claude Code or `$skill-name` in Codex. Replace `skill-name` with the linked name.

### Tickets exist and you must pick the next one

[`coordinate-spec`](../../../skills/coordinate-spec/SKILL.md) · **Explicit**

> Use coordinate-spec. I work alone, so use one lane. Which export ticket should I do next?

It recommends one ticket and its paths and starts nothing. Copy the pick into `docs/templates/task.md`, then use `start-slice`.

### You have a brief

[`start-slice`](../../../skills/start-slice/SKILL.md)

> Use start-slice. Check the assigned branch, owned paths and reuse evidence before starting.

### The module boundary is unclear

[`codebase-design`](../../../skills/codebase-design/SKILL.md)

> Use codebase-design. Which interface should own date validation?

### You want a separate architecture investigation

[`improve-codebase-architecture`](../../../skills/improve-codebase-architecture/SKILL.md) · **Explicit**

> Use improve-codebase-architecture. Find opportunities to simplify the export modules and show me the trade-offs.

### A behavior is changing

[`test-driven-development`](../../../skills/test-driven-development/SKILL.md)

> Use test-driven-development. Show the failing empty-range test before changing the validator.

### You need evidence for this revision

[`run-tests`](../../../skills/run-tests/SKILL.md)

> Use run-tests. Run the required and newly affected modules. Keep the logs.

### An independent check is required

[`requesting-code-review`](../../../skills/requesting-code-review/SKILL.md)

> Use requesting-code-review. Prepare a neutral review brief for this exact change.

### Findings came back

[`receiving-code-review`](../../../skills/receiving-code-review/SKILL.md)

> Use receiving-code-review. Verify each finding against the contract before proposing a repair.

### You are about to claim success

[`verification-before-completion`](../../../skills/verification-before-completion/SKILL.md)

> Use verification-before-completion. Match each acceptance criterion to evidence from the final tip.

[Back to all six workflows](../../../README.md#skill-workflow)
