# Flow: FLOW_NAME

Status: draft | approved by the owner on YYYY-MM-DD
Walked end to end on a fresh install: never | YYYY-MM-DD

<!-- One page per user flow, approved before any slice builds it. On a previous project the first
     end-to-end walk came six weeks in, and the two flows nobody had drawn on paper (the setup
     wizard and the Work page) collected 54% of all issues. Drawing them in week one and walking
     them in week two would have moved most of that work earlier, when it is cheap. -->

## Who and why
One sentence: who uses this flow and what they want when they finish.

## Screens or steps
1. STEP: what the person sees, and the one main action.
2. STEP: ...

## States and the actions allowed in each
| State | Shown to the person | Allowed actions | Not allowed (and what the refusal says) |
| --- | --- | --- | --- |
| STATE | ... | ... | ... |

Pages and server read this same table. Never show a button whose server path refuses.

## Failure paths
- WHAT_GOES_WRONG: what the person sees, the exact words, and how they recover.

## Exact words for consent and warnings
- "QUOTE THE EXACT TEXT"

## Acceptance scenario
"A new user can DO_X from a fresh install in under N minutes without reading a guide."
Each promise in the words above has a test that exercises the behavior, not the sentence.
