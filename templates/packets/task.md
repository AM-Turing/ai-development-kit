# Task: SLICE_ID SLICE_NAME
<!-- The slice contract. Commit it before the code. Under 40 lines. If it does not fit on a page,
     split the slice. -->

Objective: one behavior change, one sentence.
Release: holds VERSION / next release.
Owned paths: the only files this slice may change.
Reuse (file:line): check permitted local code, tests, manifests and cached dependencies. Record reuse, extend or build and why. For gaps, list searches and limits.
Interfaces and contracts: names, signatures, data shapes other code relies on.
Invariants: what must not change (point to AGENTS.md nonnegotiables by name).
Out of scope: what to list in the close instead of building.
Acceptance criteria: observable results, each one checkable.
Steps in dependency order: for each, name the owned file, behavior, check and expected result.
Required verification: the new failing-first test, plus `tools/affected_tests.sh` output.
Exact failing evidence (for repairs): the reproduction and the failing output.
Other products affected: NAMES or none.
Model and effort: MODEL EFFORT. Workers: none / MODEL for REASON.
Stop rule: about 80 tool calls or about 140k context, at a passing point; two repair rounds.
Report: result packet (`docs/templates/result.md`), under 25 lines.
