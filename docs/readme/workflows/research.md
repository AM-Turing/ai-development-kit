[← Skill Workflow](../../../README.md#skill-workflow)

# Research and discovery

Decide what evidence would change the answer. Use permitted local sources first. An offline request stays offline.

<p align="center"><a href="research.svg"><img src="research.svg" width="480" alt="Set the question and source limits. Which answer do you need? Technical fact → research. Buyer comparison → market-research. If another session takes over → handoff."/></a></p>

Cite consequential claims, preserve uncertainty and keep private material local. A handoff supplements existing state. It does not start the next task. Only revise instructions or skills when separately authorized.

If a decision depends on reconciling conflicting evidence, start with `/research` in Claude Code or `$research` in Codex. Ask which source establishes the observed behavior. Copying a value from one file needs no investigation. On clients without skill discovery, point to `.agents/skills/research/SKILL.md` in the installed project.

## Choose a skill

Pick the entry that matches your task. For **Explicit** entries, start the prompt with `/skill-name` in Claude Code or `$skill-name` in Codex. Replace `skill-name` with the linked name.

### You need a factual answer

[`research`](../../../skills/research/SKILL.md)

> Use research. Use the lockfile and local docs to check which export API we can rely on.

### You need a business comparison

[`market-research`](../../../skills/market-research/SKILL.md) · **Explicit**

> Use market-research. Compare two buyer groups using only these cleared interview notes.

### You want to learn by doing

[`teach`](../../../skills/teach/SKILL.md) · **Explicit**

> Use teach. Teach me how to evaluate evidence using this workspace.

### A different session will continue

[`handoff`](../../../skills/handoff/SKILL.md) · **Explicit**

> Use handoff. Write a short handoff with the source limits, findings and open questions.

### The finding changes agent instructions

[`writing-for-agents`](../../../skills/writing-for-agents/SKILL.md)

> Use writing-for-agents. Make the offline lookup rule in AGENTS.md unambiguous.

### The finding suggests a skill change

[`writing-skills`](../../../skills/writing-skills/SKILL.md) · **Explicit**

> Use writing-skills. Compare the two research triggers and define unseen evaluation cases.

[Back to all six workflows](../../../README.md#skill-workflow)
