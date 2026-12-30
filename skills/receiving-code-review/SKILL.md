---
name: receiving-code-review
description: Use when a reviewer has returned findings. Evaluate the evidence and proposed fixes before accepting, disputing, deferring or implementing feedback.
---

# Evaluate review findings

Keep the original finding IDs and reviewer evidence. Treat each proposed cause and fix as a claim to check. Apply the project's authority order.

## Triage each finding

1. Identify the reviewed tip, current tip, applicable acceptance criterion or invariant, and the claimed failure. Check whether later commits changed the behavior. If the tip changed, explain the relevant difference.
2. Trace the cited path and check the smallest safe reproduction. For executable tests use `run-tests` and `judge-failures`. Respect read-only roles. If you cannot reproduce it, distinguish insufficient evidence from evidence that contradicts it.
3. Evaluate the problem separately from the proposed fix. A valid defect can have an unsafe or out-of-scope remedy. Compare against the contract, tests and approved decisions. Ask for a specific missing input when it would change the conclusion.
4. Preserve the kit's distinct fields: evidence (verified or inferred), class (blocker, this slice, later, backlog), and severity (Critical, High, Medium, Low). Explain disagreements with the original classification. Apply slice and release holds separately. Do not clear an unresolved blocker on your own authority.

## Decide and respond

For each ID give the disposition, supporting evidence, and next action.

| Disposition | Action |
| --- | --- |
| Confirmed and authorized | Identify the smallest in-scope fix and a regression check. |
| Confirmed but outside scope | Record it for the close or route a scope decision. Preserve any applicable hold. |
| Already addressed | Cite the correcting revision and current evidence. |
| Disputed | Give the counterexample or governing rule. Route unresolved material disagreements through `decisions`. |
| Unverified | State what is missing and how to resolve it. Continue independent work. |

## Repair only within authority

If the task is assessment only, stop after the response. For authorized work, group related findings by root cause, then isolate changes and verify each. Use `systematic-debugging` when the cause is uncertain and `test-driven-development` for behavior changes.

Count repair rounds across the slice, including prior sessions. Record new evidence and a chosen fallback before round two. Stop before a third and route the owner decision. Never restart the allowance for each finding.

Use `verification-before-completion` on the resulting tip. Report addressed IDs, regression evidence, deferred items and remaining blockers. Do not start an automatic review loop. The coordinator retains `validate-close` and merge authority.
