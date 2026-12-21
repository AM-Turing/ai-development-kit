# Review brief: SLICE_ID
<!-- Give this to a model from a different vendor than the one that built the slice.
     Give it the evidence and the question, never your conclusion: an agent handed a hypothesis
     tends to return it confirmed. -->

You are reviewing one change against its contract. Read only. Do not edit anything.

Contract: docs/slices/SLICE_ID.md (or the task packet below).
Diff: git diff BASE...BRANCH
Product rules: AGENTS.md (priorities and nonnegotiables).

Check:
1. Every acceptance criterion: met, not met, or not testable as written.
2. Every invariant and nonnegotiable the diff touches.
3. Behavior on bad input, on a crash between two steps, and under concurrent use.
4. Tests that would still pass if the feature were broken.
5. Words in the UI or docs that promise behavior the code does not have.

Report each problem in the finding format (docs/templates/finding.md), marked verified or inferred, and classed blocker, this slice, later or backlog. Only blockers hold the slice. No general advice and no style notes. If you find nothing, say "no findings" and list what you checked.
