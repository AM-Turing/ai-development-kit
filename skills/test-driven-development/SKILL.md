---
name: test-driven-development
description: Use before implementing a behavior change, fixing a defect, or refactoring behavior covered by a slice contract. Also use when a change was written before its regression test.
---

# Test-driven development

Work inside the active contract and owned paths. For a new slice use the startup and contract steps in `start-slice` first. If already in that workflow, continue from the current step. Return to the caller after the test cycle.

## Choose one observable behavior

Pick one acceptance criterion. Identify an input, the expected result, and the failure the test should catch. Prefer the public interface and deterministic fixtures. Replace external dependencies only at a controlled boundary. Assert what a caller observes, not incidental call order or the structure of a mock.

For example, if retrying an accepted job must be idempotent, submit the same request twice. Check that both responses identify the same job and that only one job exists. Counting calls to an internal helper would miss a duplicate record.

## Run one cycle

1. **Red.** Add the smallest test for the behavior. Name its module explicitly in the `run-tests` module list. A new file may be absent from the committed diff. Use the kit runner and a distinct log for each phase. Read the failed count first, then the assertion and actual value. Follow `judge-failures` for failed or skipped modules. A verdict describes a module, not why an assertion failed.
2. **Confirm the failure.** A wrong fixture, missing dependency, collection error, timeout, or unrelated failure does not prove the defect. If the test passes immediately, check whether the behavior exists or the assertion misses the failing case. Do not manufacture a failure. If the test exposes a missing interface, confirm the contract requires that interface.
3. **Green.** Make the smallest production change that satisfies the criterion. Run the same module and inspect the same assertion. Keep the red and green evidence separate. A deliberate red run documents the test's sensitivity. It never counts as a passing close.
4. **Refactor.** With the behavior passing, remove duplication or improve names within scope. Rerun the module after each material change. Add a boundary or failure case in its own cycle when required. Return to the slice for final affected-module verification.

If a run exposes a separate defect, preserve the evidence and use `systematic-debugging` for in-scope investigation. Record unrelated work in the close. Individual red/green iterations do not reset or bypass the project's repair limits.

## Existing code and exceptions

- For a behavior-preserving refactor, establish a passing characterization test first. If the contract requires a new failing test, resolve that mismatch before changing code.
- If implementation came first, preserve all work. Add the regression test. Where permitted, run it against the prior behavior in an isolated copy using the same runner and dependencies. Verify the failure signature. Never discard edits, reset a branch, or revert someone else's work to obtain a red run.
- If the prior behavior cannot be tested safely, say exactly which evidence is missing. Record the deviation in the result packet. If failing-first evidence is required, leave that criterion open and route the exception through `decisions`.
- For documentation or configuration work, use the proof the contract requires. Do not invent a passing test or waive a required check.

Report the test name, assertion, observed failure, passing result, and log paths to the caller. Use `verification-before-completion` before claiming the slice is complete.
