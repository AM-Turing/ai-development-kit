[← Skill Workflow](../../../README.md#skill-workflow)

# Idea to implementation

Which problem should a new export feature solve? Start with the first decision you still need to make.

<p align="center"><a href="plan.svg"><img src="plan.svg" width="480" alt="Explore the options. What still needs work? Open questions → grill-me. Unclear design → prototype. Once the plan is settled → to-spec, then to-tickets, then coordinate-spec."/></a></p>

The interview choices are alternatives. `grill-me` uses `grilling`. Choose `grill-with-docs` to add domain modeling. Check the configured tracker and storage permissions before creating records. For a ready, approved brief, go straight to [solo development](solo.md).

For an open choice, use `/brainstorming` in Claude Code or `$brainstorming` in Codex to compare alternatives. If the disagreement is about what a term means, use `/domain-modeling` or `$domain-modeling` to test definitions against a counterexample. Reading an agreed definition needs neither workflow.

## Choose a skill

Pick the entry that matches your task. For **Explicit** entries, start the prompt with `/skill-name` in Claude Code or `$skill-name` in Codex. Replace `skill-name` with the linked name.

### The direction is open

[`brainstorming`](../../../skills/brainstorming/SKILL.md)

> Use brainstorming. Compare three ways to give users a copy of their data.

### The decision spans sessions

[`wayfinder`](../../../skills/wayfinder/SKILL.md) · **Explicit**

> Use wayfinder. Map the export decisions into tickets on our configured tracker.

### Assumptions need a challenge

[`grilling`](../../../skills/grilling/SKILL.md)

> Use grilling. Stress-test my plan for exporting account history.

### You want an interview

[`grill-me`](../../../skills/grill-me/SKILL.md) · **Explicit**

> Use grill-me. Interview me about who can request an export.

### You also want decisions documented

[`grill-with-docs`](../../../skills/grill-with-docs/SKILL.md) · **Explicit**

> Use grill-with-docs. Interview me and record the terms and decisions we settle.

### Two terms overlap

[`domain-modeling`](../../../skills/domain-modeling/SKILL.md)

> Use domain-modeling. Check whether “archive” and “export” mean the same thing here.

### A design question needs a quick experiment

[`prototype`](../../../skills/prototype/SKILL.md)

> Use prototype. Show two throwaway layouts for choosing a date range.

### The plan is settled and tracker publication is authorized

[`to-spec`](../../../skills/to-spec/SKILL.md) · **Explicit**

> Use to-spec. Publish a spec for the export behavior we agreed on.

### The work needs an ordered backlog

[`to-tickets`](../../../skills/to-tickets/SKILL.md) · **Explicit**

> Use to-tickets. Publish vertical slices for this spec with their blockers.

### The backlog exists and you need the next ticket

[`coordinate-spec`](../../../skills/coordinate-spec/SKILL.md) · **Explicit**

> Use coordinate-spec. Which export tickets can start now, and which can run at the same time?

### You only need a Claude goal prompt

[`claude-goal`](../../../skills/claude-goal/SKILL.md) · **Explicit**

> Use claude-goal. Turn the export objective into a Claude /goal prompt. Stop after the prompt.

[Back to all six workflows](../../../README.md#skill-workflow)
