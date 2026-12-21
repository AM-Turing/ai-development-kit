#!/usr/bin/env python3
"""usage_pace.py - pace your weekly AI usage instead of deciding at 80%.

usage: usage_pace.py --used PCT --reset "YYYY-MM-DD HH:MM" [--reserve 10] [--lanes N] [--now ...]
  --used     weekly usage already spent, in percent (read it from your plan's usage page)
  --reset    when the weekly window resets next
  --reserve  percent to keep untouched for emergencies (default 10)
  --lanes    lanes running now, to suggest a lane count that holds the pace

Prints the plan's straight-line pace, where you are against it, today's allowance, and a
suggestion. Exit 1 when more than 10 points over pace.

Why: on a previous project, lane count followed urgency (4 lanes, then 2, then 3, then holds) with
no daily target. It boomed and stalled, and three times ended with lanes idle at a limit. Plan
the week at the reset, with a daily target and a reserve, and check at slice boundaries.
"""
import argparse
import sys
from datetime import datetime, timedelta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--used", type=float, required=True)
    ap.add_argument("--reset", required=True)
    ap.add_argument("--reserve", type=float, default=10.0)
    ap.add_argument("--lanes", type=int)
    ap.add_argument("--now")
    o = ap.parse_args(argv)
    now = datetime.strptime(o.now, "%Y-%m-%d %H:%M") if o.now else datetime.now()
    reset = datetime.strptime(o.reset, "%Y-%m-%d %H:%M")
    start = reset - timedelta(days=7)
    if not start <= now < reset:
        print("now is outside this weekly window: check --reset")
        return 2
    usable = 100.0 - o.reserve
    elapsed = (now - start) / (reset - start)
    expected = usable * elapsed
    left_days = (reset - now).total_seconds() / 86400
    left_pct = max(usable - o.used, 0.0)
    daily = left_pct / max(left_days, 0.01)
    gap = o.used - expected
    print(f"week {elapsed * 100:.0f}% elapsed, {left_days:.1f} days to reset ({reset:%a %-I:%M %p})")
    print(f"used {o.used:.0f}%  plan says {expected:.0f}% by now  ({'+' if gap >= 0 else ''}{gap:.0f} points)")
    print(f"left before reserve: {left_pct:.0f}%  ->  about {daily:.1f}% per day from here")
    rc = 0
    if gap > 10:
        rc = 1
        tip = "over pace: hold one lane, move routine planning down a tier, run nothing big overnight"
    elif gap < -10:
        tip = "under pace: room for one more lane or an Opus-heavy slice started in the evening"
    else:
        tip = "on pace: keep the current lane count"
    if o.lanes:
        per_lane = (o.used / max(elapsed, 0.01)) / 7 / o.lanes
        hold = int(daily // per_lane) if per_lane > 0 else o.lanes
        tip += f"; at the current burn about {max(hold, 0)} lane(s) hold the pace"
    print("suggestion:", tip)
    return rc


if __name__ == "__main__":
    sys.exit(main())
