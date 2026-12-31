# Coordinator state
Updated: YYYY-MM-DD HH:MM (session N, by the coordinator)

<!-- What is true now. At most 700 words, no line over 60 words, rewritten fresh, never appended.
     Each fact appears once. A replaced fact moves to LOG.md as one dated line, not "(superseded)".
     Ids and hashes are fine; stories are not.
     An IDLE lane row says "next: SLICE" or "hold: WHY". A hold on a decision also says "no item fits: WHY".
     Check: python3 tools/ctxbudget.py check STATE.md --require "## Lanes" -->

## Now
- PRODUCT main: origin = local = COMMIT (batch N). Last gate: clean at COMMIT.
- Release VERSION: open holds or "none".
- Usage: N% of the week used, reset DAY TIME. Pace: on / over / under.

## Waiting on the owner
- D-NNN one line (default at TIME: X). Items that never default first.

## Lanes
| Lane | State | Slice | Branch / tip | Model | Watcher |
| --- | --- | --- | --- | --- | --- |
| a | RUNNING / HOLD / IDLE | SLICE | BRANCH @ TIP | MODEL EFFORT | armed / none |

## Next actions
1. The single next step.
2. The one after it.

## Pointers
- Decisions: decisions/register.jsonl. Products: PROJECTS.md. Lanes: lanes/lanes.conf.
- Rules: AGENTS.md. History: LOG.md (grep only). Lessons: LESSONS.md.
