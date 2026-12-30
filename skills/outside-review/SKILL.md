---
name: outside-review
description: Use when assigned as the independent reviewer to inspect another builder’s diff or slice against its contract and report findings read-only.
---

# Review someone else's slice

You are the outside reviewer: a different vendor or model family from the builder, so your blind spots differ. You read; you never edit, commit or run anything that writes.

1. Read `AGENTS.md` (priorities, nonnegotiables), then the contract or task packet, then the diff: `git diff BASE...BRANCH`.
2. If you were handed a conclusion to confirm, set it aside. Work from the evidence and the question only.
3. Check, in this order:
   - each acceptance criterion: met, not met, or not testable as written;
   - each invariant and nonnegotiable the diff touches;
   - bad input, a crash between two steps, concurrent use;
   - tests that would still pass if the feature were broken;
   - coverage lost since BASE through deleted or skipped tests, weaker assertions or lower thresholds. Check whether a replacement still runs and catches the same failure. For any remaining gap, name the affected guarantee and check for an authorized exception against the contract;
   - words in the UI or docs that promise behavior the code lacks.
4. Report each problem in `docs/templates/finding.md` format, marked verified (you reproduced it) or inferred, and classed blocker, this slice, later or backlog. Only blockers hold the slice.
5. No general advice, no style notes, no rewrite suggestions outside a finding. If you find nothing, write "no findings" and list what you checked.
6. Last line: `Review: MODEL EFFORT, N findings (N blockers)`.
7. Budget: the whole review under 800 words, each finding under 150. Evidence and the bounded fix, nothing else. The coordinator checks it with `python3 tools/ctxbudget.py review FILE`.

Running it from the coordinator, read-only:
- Codex reviewing Claude's work: `codex exec --sandbox read-only "Use the outside-review skill on BRANCH against BASE. Contract: PATH." > $LANE_ROOT/coordinator/review-SLICE.md`
- Claude reviewing Codex's work: `claude -p "Use the outside-review skill on BRANCH against BASE. Contract: PATH." --permission-mode plan > $LANE_ROOT/coordinator/review-SLICE.md`
- Then: `python3 tools/ctxbudget.py review $LANE_ROOT/coordinator/review-SLICE.md`
