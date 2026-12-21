# Worker limits (paste word for word into every worker task)
<!-- Limits written in a rules file were not enforced on a previous project: 36 of 47 recorded
     workers went past their 150k cap. A worker cannot see its own token count, so the limits go
     in the task itself, in numbers. Use workers only for independent pieces of slices over about
     5 files. -->

WORKER LIMITS (hard): stop at 60 tool calls or when your context passes 120k, at the next point
where your tests pass, and report DONE-SO-FAR and LEFT.
Every shell call does real work: never send an empty, echo-only or test call.
Test runs: only the files listed below, each under 2 minutes, one per call, with
  systemd-run --user --scope --quiet -p MemoryMax=4G timeout 150 python3 -m pytest FILE -q
Temp files: $LANE_ROOT/LANE/SLICE_ID/ only. Deletes only with tools/lane_rm.sh LANE NAME.
Final message under 25 lines. Last line: Usage: worker MODEL EFFORT, N turns, peak Nk.
