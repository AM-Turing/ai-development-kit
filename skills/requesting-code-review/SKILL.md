---
name: requesting-code-review
description: Use when preparing a change for independent review, including the review checkpoint of an active slice. Use outside-review when assigned to evaluate the change yourself.
---

# Prepare an independent review

Give the reviewer a reproducible question and the evidence to answer it. Preserve the existing review count, routing and approval rules.

## Establish the review target

1. Read the active contract, product rules and `docs/templates/reviewer-brief.md`. Identify the builder, required reviewer independence, owned paths and review budget. In planning work use the named product's repository for the diff.
2. Resolve BASE from the brief and TIP from the intended committed change. Record both full commit IDs, worktree and branch. Check `git status --short`, `git merge-base BASE TIP` and `git diff --name-status BASE...TIP` using the actual revisions. Flag unexpected ancestry, changed scope or work excluded from the diff. Never silently substitute main or include unrelated edits.
3. Use `verification-before-completion` to summarize what was actually checked at TIP. Identify missing evidence. An early diagnostic review can cover an incomplete change if clearly labeled. Do not mark it ready for acceptance.
4. Reuse an existing request for the same scope and tip. If the tip moved, disclose the change and identify which evidence needs refreshing.

## Prepare the brief

Use the kit's reviewer brief and include only relevant details. Keep lane briefs within the project limit. Point to long evidence by path.

- Slice ID, contract path, product rules, relevant decision IDs and affected invariants.
- Builder, requested independent reviewer, BASE, TIP, and exact diff command.
- Owned and changed paths, acceptance criteria and any explicit exclusions.
- Test commands, counts, skip reasons, logs and checks still missing.
- Neutral questions about observable behavior. Ask what happens after a retry instead of asserting that retries duplicate a job.
- Request a read-only `outside-review` with `docs/templates/finding.md` and the required review footer. Include no confidential material outside the reviewer's allowed environment.

## Route once

Use the project's assigned reviewer and authorized channel. Follow the stricter independence requirement when the product requires a different vendor. If no eligible reviewer is available, report the gap to the coordinator. Do not silently substitute the builder or spawn extra reviewers. Without authority to dispatch, return the prepared brief and mark it unsent.

Distinguish prepared, requested and completed review. Pass returned findings to `receiving-code-review`. A submitted request alone never satisfies a review requirement.
