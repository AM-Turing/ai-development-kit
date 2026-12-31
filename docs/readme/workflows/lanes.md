[← Skill Workflow](../../../README.md#skill-workflow)

# Coordinated development

Use a coordinator when separate workers own different parts of a change. Each worker follows the [single-slice process](solo.md) in its assigned worktree.

<p align="center"><a href="lanes.svg"><img src="lanes.svg" width="480" alt="Assign worktrees to lanes. Then coordinate-spec, slice-brief, lane work, validate-close. Does the close hold up? Missing evidence → Hold the slice. Validated tip → Check authority. Only with merge authority → merge-batch."/></a></p>

A join stays off main. Hold any unmet check or approval, including required editorial review. Use `humanizer` for new text people will read, and say so in the close. Visible changes need owner approval. Merge authority and push authority are separate.

## Choose a skill

Pick the entry that matches your task. For **Explicit** entries, start the prompt with `/skill-name` in Claude Code or `$skill-name` in Codex. Replace `skill-name` with the linked name.

### The coordinator is preparing isolated work

[`manage-worktrees`](../../../skills/manage-worktrees/SKILL.md)

> Use manage-worktrees. Check branch ownership and provision the authorized worktrees.

### The tickets exist and you must choose what starts next

[`coordinate-spec`](../../../skills/coordinate-spec/SKILL.md) · **Explicit**

> Use coordinate-spec. With two lanes, which export tickets can start now, and which share files?

It reads the tickets and the log, then recommends. It starts no lane, accepts nothing and merges nothing. Take its picks to `slice-brief`, and run it again after each accepted slice.

### A lane needs one bounded assignment

[`slice-brief`](../../../skills/slice-brief/SKILL.md)

> Use slice-brief. Write a brief for the export UI with the owned paths and required checks.

### An owner decision blocks a step

[`decisions`](../../../skills/decisions/SKILL.md)

> Use decisions. Record the open retention question and keep unrelated work moving.

### A slice adds or changes words people will read

[`humanizer`](../../../skills/humanizer/SKILL.md)

> Use humanizer. Edit the new export error messages. Keep every command and number exactly as it is.

### The owner will see a change

[`owner-pages`](../../../skills/owner-pages/SKILL.md)

> Use owner-pages. Prepare the change page showing exactly what changed in the date picker.

### The owner's report is due

[`owner-report`](../../../skills/owner-report/SKILL.md)

> Use owner-report. Build tonight's report page and list what needs my answer.

### You are the assigned independent reviewer

[`outside-review`](../../../skills/outside-review/SKILL.md)

> Use outside-review. Review this diff against the contract, read-only. Check for lost coverage.

### A join brief lists specific branch heads

[`join-branches`](../../../skills/join-branches/SKILL.md)

> Use join-branches. Check the join order and preserve both branches on the assigned join branch.

### A lane reports its result

[`validate-close`](../../../skills/validate-close/SKILL.md)

> Use validate-close. As coordinator, check the reported tip, evidence and outstanding blockers.

### The coordinator has explicit merge authority

[`merge-batch`](../../../skills/merge-batch/SKILL.md)

> Use merge-batch. Check the validated tips and run the full batch gate before advancing main.

### The coordinator needs a context reset

[`coord-restart`](../../../skills/coord-restart/SKILL.md)

> Use coord-restart. Check state and restart prompts before clearing context.

[Back to all six workflows](../../../README.md#skill-workflow)
