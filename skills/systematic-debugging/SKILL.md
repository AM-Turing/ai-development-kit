---
name: systematic-debugging
description: Use when a defect, unexpected test result, build failure, performance regression, or intermittent behavior needs a root cause before a repair.
---

# Systematic debugging

Stay within the active role, contract, and owned paths. A read-only reviewer reports findings without changing files or running commands that write. A diagnosis request alone gives no permission to implement a fix.

## 1. Establish the failure

Record the expected behavior, actual result, smallest known input, revision, relevant local changes, environment, and reproducibility. Preserve the first failure and its log. Remove secrets and private data from examples.

For tests, follow `run-tests` and read the failed count first. Use `judge-failures` for failed or skipped modules. Read the underlying output. Compare the actual failure signatures at the tip and base. If the same module fails for different reasons, flag the discrepancy before relying on its verdict. Leave inherited failures alone unless assigned. Only call a failure noise with the kit's three successful isolated runs on unchanged code and a supporting verdict.

For intermittent faults, capture the frequency and conditions of both outcomes. If reproduction is unsafe or unavailable, state what remains unverified and identify the next safe observation.

## 2. Locate the first divergence

Trace a failing value from the symptom back through the relevant boundaries. Compare with a working input or a known-good revision. Check assumptions about configuration, state, versions, timing, and error handling. Use existing evidence before adding narrowly scoped, authorized instrumentation.

Example: if a planner reports that a worker is unreachable, compare the recorded dispatch, worker receipt, and response for the same job. A missing receipt and a rejected response lead to different investigations. Missing logs alone prove neither.

## 3. Test one explanation

Write a falsifiable prediction: “If X caused the failure, changing only Y should produce Z.” Choose the smallest reversible observation or experiment. Keep the other conditions fixed. Record the result and discard explanations it contradicts. Do not combine speculative fixes or change timeouts to hide the symptom.

If blocked, report the strongest remaining hypothesis, competing explanations, and evidence needed. A plausible hypothesis is not a verified root cause.

## 4. Repair within the existing limits

- For authorized repairs, use `test-driven-development` to capture the confirmed defect and make the smallest correction. Continue the current cycle if already in one. Do not re-enter the same investigation recursively.
- Before a second repair round, record the new evidence and chosen fallback. Without both, hold the repair. Count prior rounds across sessions and agents.
- Before a third round, stop the repair. Use `decisions` to record the failed approaches, architectural implications, options, recommendation, and impact. Continue independent work only. Never silently widen the contract.
- Use `verification-before-completion` for the reproduction and required regression checks. Report cause, evidence, affected scope, change, and remaining uncertainty. Return to the caller without closing the lane.
