---
name: after-action
description: Use at the end of a project, phase or major release to write the after-action report: measured numbers, what worked, what cost time, root causes, and the changes to carry into the kit.
---

# Write the after-action report

The report is useful only if every number has a command behind it. Write "not measured" when a thing was not measured.

## 1. Measure first
```
python3 tools/aar_metrics.py --repo PRODUCT_REPO --since START_DATE \
  --register decisions/register.jsonl --gates "$LANE_ROOT/coordinator/*.md" --lane-root "$LANE_ROOT" \
  --count "Lane restarts=restarted@$LANE_ROOT/*/restart.log" > results/aar-metrics.md
python3 tools/gate_failures.py $LANE_ROOT/coordinator/*.md >> results/aar-metrics.md
```
Add the owner's issue count by severity if an issues file exists. Record the usage readings from LOG.md.

## 2. Write the report (docs/AAR-VERSION.md), in this order
1. Summary: what was built, at what scale, in how long. Then a table of the largest time losses, each with its measured cost and the chapter it comes from.
2. What worked: practices with evidence, and the owner's rules that held.
3. The owner's part, candidly: rules that paid off, and instructions that added cost (rules changed more than once, sentences added after one incident, things left pending overnight).
4. One chapter each for agents, context, overnight work, rules and documents, design, decisions. Each chapter: what happened, what worked, what cost time (ranked, with evidence), root causes, improvements with working code.
5. The ten changes worth making first, ranked by hours saved per hour of effort.

Keep stories out. A finding is: what happened, its measured cost, the root cause, the general rule, stated without project details so it carries to any project.

## 3. Carry it forward
For each improvement: name the kit file it changes (script, hook, template, skill, guide). Make those changes in the kit repository on a branch, and add the lesson to the kit's `CHANGELOG.md`. A lesson that changes no file is not finished.

## 4. Words
Run the humanizer skill over the report before the owner reads it.
