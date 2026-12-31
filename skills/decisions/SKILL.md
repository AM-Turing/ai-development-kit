---
name: decisions
description: Use whenever a question needs an answer from the owner or a call must be recorded, and when building the daily digest or applying answers the owner sent by id.
---

# Ask, record and close decisions

The register is `decisions/register.jsonl`, one line per id, edited in place by `tools/decisions.py`. Never write decisions as free text in a log.

## Who decides
The kind sets the owner. `scope`, `product-rule`, `safety`, `release`, `schema` go to the owner. `wording`, `process`, `test-only` you decide yourself; they are recorded as "owner may reverse". `safety`, `schema` and `release` never default: their default is `hold`.

## Ask well
A fast "as recommended" is only safe when the question lists what it assumes. An ask to the owner has all of these parts:

- the recommendation and at least one alternative, each option starting with its letter;
- a pro and a con for every option, starting with the same letter;
- the impact on the product and the impact on the development timeline;
- what the recommendation assumes, an answer-by time and what blocks.

```
python3 tools/decisions.py add --kind scope \
  --title "Ship the export button in 1.1 or 1.2" \
  --rec "B: 1.2, because the export format is not settled" \
  --option "A: 1.1 with CSV only" --option "B: 1.2 with CSV and JSON" \
  --pro "A: people get export now" --con "A: JSON users wait for a later release" \
  --pro "B: one export page, finished" --con "B: nothing new ships in 1.1" \
  --product-impact "The export page only; nothing else changes for users" \
  --timeline-impact "A: 1.1 stays on date. B: lane b has no export work for a week" \
  --assumes "No customer has asked for export in 1.1" \
  --answer-by "2026-12-22 18:00" --blocks "lane b"
```

`add` refuses an owner ask that lacks a part, exits 2, names each missing part with the flag that adds it, and stores nothing. `validate` lists open asks recorded before this rule with the same words. A call you decide yourself, or one recorded with `--decided`, needs none of this. `--decided-at` must not be later than the clock: read the time with `TZ=$KIT_TZ date` and give that.

Then keep working on everything that does not depend on it. Never open a blocking dialog.

## Digest
At the time the planning `AGENTS.md` sets for owner questions: `python3 tools/decisions.py expire` then `python3 tools/decisions.py digest`. Send the digest as one message, as printed: it shows every field whole, so never shorten it. Between digests, send only items that never default or that idle two or more lanes.

## Apply answers
The owner answers by id: `python3 tools/decisions.py reply "12 rec, 13 B, 14 hold"`. A short answer like "yes" or "both" with no id gets one question back: "which ids?".

## Bring in decisions already made
When a project moves onto the kit, record each older decision that is still in force, once, as decided. No question is opened and nothing goes in the digest:

```
python3 tools/decisions.py add --kind process --title "Keep working while a decision is open" \
  --rec "Only work that depends on the open decision waits" \
  --decided "Work continues; only dependent work waits" --decided-at 2026-11-22 --source ECO-D-101
```

Only decisions still in force. Superseded ones stay in the old record as history.

## Close loops
- A permission prompt or a sign-in is a `process` decision, closed by whoever answers it, the same minute.
- An answer that changes an earlier decision: add the new one, then `python3 tools/decisions.py supersede NEW OLD`.
- Weekly: `python3 tools/decisions.py sweep`. Anything older than 3 days is closed, re-asked once with a default, or withdrawn.
