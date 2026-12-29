[← Skill Workflow](../../../README.md#skill-workflow)

# Debugging and recovery

A browser test skipped or an export failed. Preserve the original output before trying to fix anything.

<p align="center"><a href="debug.svg"><img src="debug.svg" width="480" alt="Classify failures and skips. What needs attention? Unexpected bug → Trace the cause. Skipped check → Keep it open. After a repair or restored check → run-tests."/></a></p>

A skip leaves the requirement unverified. Keep the original logs and verdicts. A second repair needs new evidence and a chosen fallback. Stop before a third and escalate to the owner. A retrospective is optional. Preserve required editorial review for reports.

## Choose a skill

Pick the entry that matches your task. For **Explicit** entries, start the prompt with `/skill-name` in Claude Code or `$skill-name` in Codex. Replace `skill-name` with the linked name.

### A module failed or skipped

[`judge-failures`](../../../skills/judge-failures/SKILL.md)

> Use judge-failures. Compare the failure with the base and report every skip reason.

### An unexpected defect needs a cause

[`systematic-debugging`](../../../skills/systematic-debugging/SKILL.md)

> Use systematic-debugging. Reproduce the empty export and trace the first incorrect value.

### You can reproduce the defect

[`test-driven-development`](../../../skills/test-driven-development/SKILL.md)

> Use test-driven-development. Write a regression test that fails for the observed reason.

### A repair needs verification

[`run-tests`](../../../skills/run-tests/SKILL.md)

> Use run-tests. Rerun the regression and all required and newly affected modules.

### You have a candidate fix

[`verification-before-completion`](../../../skills/verification-before-completion/SKILL.md)

> Use verification-before-completion. Verify the original reproduction and final regression evidence.

### You want to improve the next session

[`retro`](../../../skills/retro/SKILL.md) · **Explicit**

> Use retro. Review this session and suggest one change to our development setup.

### A phase or release has ended

[`after-action`](../../../skills/after-action/SKILL.md) · **Explicit**

> Use after-action. Write an evidence-based report on recurring export failures and their cost.

[Back to all six workflows](../../../README.md#skill-workflow)
