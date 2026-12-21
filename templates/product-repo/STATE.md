# State
Updated: YYYY-MM-DD HH:MM (by WHO)

<!-- What is true right now, and nothing else. At most 700 words, no line over 60 words, rewritten
     fresh (never appended) before any turn that changed state ends. When a fact stops being true,
     move it to LOG.md as one dated line. Check it: python3 tools/ctxbudget.py check STATE.md -->

## Now
- Live: VERSION (COMMIT), deployed DATE. Or "nothing live yet".
- In flight: SLICE_ID SLICE_NAME on branch BRANCH, repair round N of 2.
- Last gate: N passed, N failed, N skipped (reason), exit N, at COMMIT.

## Waiting on the owner
- D-NNN one-line question (default if no answer: X at TIME). Or "nothing".

## Next actions
1. The single next step.

## Pointers
- Decisions: decisions/register.jsonl (run tools/decisions.py list --open)
- Rules: AGENTS.md. History: LOG.md (grep it). Flows: docs/flows/.
