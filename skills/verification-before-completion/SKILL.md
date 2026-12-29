---
name: verification-before-completion
description: Use before reporting a fix, test result, build, deployment, or task as complete, and before a slice close or acceptance recommendation.
---

# Verify before claiming success

Match each claim to evidence from the exact state being reported. A recent successful run can support several claims about the same unchanged state. A plan, another agent's summary, or an older run after relevant changes cannot.

## Determine the proof

| Claim | Evidence to obtain |
| --- | --- |
| Defect fixed | Original reproduction now succeeds and the regression test checks the intended behavior. |
| Required modules passed | Complete required module list, runner summary, exit code, skips, and log for the tested revision. |
| Build works | Successful authorized build and expected artifact. Test runtime behavior separately. |
| Documentation works | Check referenced files and exercise documented examples where safe and authorized. |
| Deployment succeeded | Authorized deployment result and an observation of the intended environment and version. A build alone is insufficient. |
| Slice complete | Each criterion mapped to evidence, required reviews satisfied, owned diff checked, and no unresolved blocker. |

## Verify the scope

1. Identify the active contract, starting commit, tested tip, and relevant working-tree changes. Compare the required checks with those actually run. After a code, configuration, or dependency change, refresh affected evidence. If a check is unavailable or outside your role, identify the gap instead of performing an unauthorized action.
2. For final slice tests, use `run-tests`. Use `tools/affected_tests.sh WORKTREE BASE TIP` with actual revisions and include every brief-required module. This diff omits uncommitted work. Include changed or new test modules explicitly and verify the final committed tip. An empty selection is not proof of coverage.
3. Read the unfiltered failed count first. Check exit status, totals, individual output, and skipped cases. Use `judge-failures` for failures and skips. Retain the original run and verdicts. A clean rerun does not erase a failure. A skipped requirement remains unverified unless the contract explicitly permits that skip.
4. Run a full gate only when the assigned brief or authorized batch workflow requires one. Never infer a full regression pass from a subset. A lane reports its own checks. The coordinator uses `validate-close` independently.
5. Match each result to its claim. Distinguish failure, blocked execution, untested scope, and accepted exceptions. Do not claim completion with missing required evidence, a NEW failure, or an open blocker.

## Return evidence

Use the existing result packet for a slice. Report tested revision, exact check, exit code, counts with units, reasons for skips, log path, and what remains untested. Include verdicts and base revision as applicable. Keep the packet under 300 words and 25 lines. Put detail in a referenced file.

Example: “At 8a3d201, 4 required modules passed, 0 failed, 0 skipped, exit 0. Log: lane/run.log. The batch gate has not run.” Replace every example value with actual evidence.

Return to the calling workflow. This skill does not authorize a commit, deployment, lane close, merge, or release.
