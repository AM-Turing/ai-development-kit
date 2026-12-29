---
name: research
description: Investigate a factual question using primary sources, including supplied notes, local code, specifications and API documentation. Use for cited findings or a research ticket. Leave open-ended ideation to brainstorming.
---

# Investigate a question

1. State the question and the evidence that would answer it. Check the requested source limits, active brief, owned paths and budget. For a broad question, split only the uncertainties that could change the answer.
2. Work inline by default. Delegate only if requested or authorized by the active workflow, available and within budget. Give a worker the narrow question, permitted sources and boundaries. Verify returned claims yourself. If delegation is required but unavailable, report the gap.
3. Apply [Evidence rules](EVIDENCE.md). Start with supplied material and relevant local sources. Stop when the question is answered, permitted evidence runs out or the budget is reached.
   - For version-sensitive questions, distinguish what the manifest allows, what the lockfile resolves and what the target runtime actually loads. Cite each available source and flag gaps or conflicts.
   - For example, a manifest allows 2.x, the lockfile selects 2.3 and a trace from the target shows 2.2. Documentation for 3.0 leaves the target behavior unverified. Look for matching local documentation or a test result from that runtime within the permitted sources.
4. Lead with the answer, cite the evidence beside each material claim and explain any disagreement or missing proof. For a ticket, return the answer and pointers to its owner. Leave resolution to the tracker workflow.
5. For a standalone investigation, use one Markdown note in the project's established location when authorized. Report its path. Return Markdown inline for read-only work, an inline request or an unclear destination. Preserve earlier notes and unrelated edits.
