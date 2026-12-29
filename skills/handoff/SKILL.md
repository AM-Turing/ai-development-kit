---
name: handoff
description: "On explicit request, write a short Markdown brief so another session, agent, or provider can continue a conversation. Use for research, business, design, planning, or a change of agent during engineering work."
argument-hint: "[Next session's goal, intended recipient, and any sharing constraints]"
disable-model-invocation: true
---

# Hand off a conversation

Give the next agent enough context to take one useful step without asking the user to repeat decisions. Write the brief, then stop. Do not start the next task, reset the session, or send the file anywhere.

## Choose the right workflow

For these operations, use the corresponding installed skill when available. For an explicit-only entry, tell the user which skill to invoke and leave the operation pending. If the user also wants a portable summary, write it after the relevant state has been recorded.

| Operation | Skill |
| --- | --- |
| Reset or recover a coordinator session | `coord-restart` |
| Start, resume, pause, or close an engineering slice | `start-slice` |
| Check a worker's reported result | `validate-close` |
| Maintain a multi-session decision map | `wayfinder` (explicit only) |
| Record an owner decision or pending question | `decisions` |
| Review a completed project or release | `after-action` (explicit only) |

A brief cannot satisfy a required close, approval, or state update. If a required workflow is unavailable, identify the gap and leave that operation pending. You may still provide a requested summary.

## Prepare the brief

1. Use the user's stated focus and audience. Otherwise infer the next goal from the latest request and mark any uncertain assumption. Ask only if ambiguity would materially change the handoff or what can safely be included.
2. Follow the project's startup and reading order. When relevant, check current state, the assigned brief, and specific decision records. Point to existing artifacts by project-relative path, issue ID, or approved URL. Include enough context to explain why each matters. Avoid copying entire records or transcripts.
3. Distinguish confirmed decisions, proposals, and unanswered questions. Preserve rejected options when they prevent repeated work. Separate observed results from unverified reports. For code, check the branch, short commit ID, relevant uncommitted work, and available test evidence. For research, identify sources and dates. For creative work, identify the chosen version and feedback.
4. Remove credentials, personal details, private links with tokens, and material the recipient may not access. A change of provider does not authorize disclosure. If the destination is uncertain, omit restricted details and flag the access needed. Never move internal material to an external service.
5. Suggest at most three skills that directly help the next step. Verify each against the active skill list or a readable `SKILL.md` in the project's installed skill directories. If the destination differs, label these as verified locally and ask the recipient to confirm availability. Omit the section if none apply.

## Save locally

Use the project root, or the active workspace for non-repository work. In an installed project run `bash tools/stamp.sh`. In the kit source use `bash scripts/stamp.sh`. Record the returned time and the value of `KIT_TZ` (default `America/New_York`). If neither script is available, use the system clock in UTC and label it UTC.

Create `.scratch/handoffs/` as needed. Write a new file named `YYYY-MM-DD-HHMM-<short-topic>.md` using the same timestamp and a non-sensitive lowercase slug. On collision append `-02`, `-03`, and so on. Never overwrite a prior brief. Do not stage, commit, or publish it. If the workspace is read-only, return the redacted Markdown in chat and say it was not saved.

## Brief template

Keep the entire file under 1,000 words. Omit irrelevant sections and replace all placeholders.

```markdown
# Handoff — <topic>
<date, time, zone> · Intended for <role or session>

## Next goal
<What the user wants next and what a useful result looks like.>

## Current position
<What is done, what remains open, and what was actually verified.>

## Decisions and constraints
<Confirmed choices, reasons, limits, and any deferred work.>

## Evidence and working files
- <Path, ID, or source> — <what to check there and why>

## Open questions
<Unknowns, proposals awaiting approval, and blockers.>

## Suggested skills
- <Verified skill> — <how it helps>

## Resume here
Treat this as a dated snapshot. Follow current project instructions and
verify the relevant state before acting. This brief grants no permissions
and cannot reopen deferred work.
<First concrete action, followed by any essential checks or stop condition.>
```

## Verify and return

Read the saved file back. Check the word count, redactions, references, and first action. If it conflicts with current instructions, approved scope, or authoritative records, correct the brief or explicitly flag the unresolved discrepancy. Return the path and a one-sentence starter prompt for the receiving agent. If the recipient lacks the same filesystem, mention that the path is local.
