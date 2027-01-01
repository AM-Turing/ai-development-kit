#!/usr/bin/env python3
"""owner_away.py - no permission prompt may hold the coordinator while nobody is there to answer it.

Why: on 2027-01-01 the coordinator's own push dry run opened a permission prompt at night and the
work stood still until the owner came back. A lane's prompt is seen by watch_lane.sh; nothing
watched the coordinator's own pane.

    owner_away.py on [--hours N]      the owner leaves (default 12 hours, at most 72; ends by itself)
    owner_away.py off                 the owner is back
    owner_away.py status              prints "away until ..." (exit 0) or "here" (exit 1)
    owner_away.py hook                PermissionRequest hook: refuses the prompt while the owner is away
    owner_away.py watch TMUX_PANE     sounds an alarm while a dialog stands in the pane; run it detached

The hook reads one JSON object on stdin. While the owner is away it prints a deny decision, so the
agent is told and goes on with other work. In every other case, an error included, it prints nothing
and the prompt is shown as usual: it never allows anything.

The mark is a file, LANE_ROOT/owner-away (default /tmp/agent-lanes): the end time in epoch seconds.
watch: a dialog seen on two polls in a row sounds the alarm, again every REPEAT seconds (default 300)
while it stands. Env: LANE_ROOT, KIT_TZ, POLL (default 30), REPEAT, CAP seconds (default: no end),
TMUX_BIN, ALARM_CMD (run with the message as its one argument, in place of the sound and the notice).
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

MOST_HOURS = 72
REFUSED = ("Refused: the owner is away until {until}, so nobody can answer a permission prompt. Nothing was done. "
           "Do not try the same action another way. Record it for the owner (tools/decisions.py add --kind process) "
           "and go on with work that does not depend on it.")


def mark() -> Path:
    return Path(os.environ.get("LANE_ROOT", "/tmp/agent-lanes")) / "owner-away"


def away_until(now: float) -> float | None:
    """The end of the owner's absence, or None when the owner is here. A mark that cannot be read means here."""
    try:
        until = float(mark().read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None
    return until if now < until <= now + MOST_HOURS * 3600 else None


def clock(when: float) -> str:
    zone = ZoneInfo(os.environ.get("KIT_TZ", "America/New_York"))
    return datetime.datetime.fromtimestamp(when, zone).strftime("%Y-%m-%d %H:%M")


def hook() -> int:
    try:
        data = json.load(sys.stdin)
        until = away_until(time.time())
        if until is None or data.get("hook_event_name") != "PermissionRequest":
            return 0
        decision = {"behavior": "deny", "message": REFUSED.format(until=clock(until))}
        answer = json.dumps({"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": decision}})
    except Exception:  # the prompt is shown as usual
        return 0
    print(answer)
    return 0


def dialog(pane: str) -> str | None:
    """The line of a dialog that stands at the bottom of the pane, or None."""
    lines = (Path(__file__).resolve().parent / "dialog_patterns.txt").read_text(encoding="utf-8").splitlines()
    patterns = [re.compile(line) for line in lines if line and not line.startswith("#")]
    shown = subprocess.run([os.environ.get("TMUX_BIN", "tmux"), "capture-pane", "-p", "-J", "-t", pane],
                           capture_output=True, text=True, timeout=20)
    if shown.returncode != 0:
        raise LookupError(f"tmux cannot find the pane {pane}")
    bottom = [line for line in shown.stdout.splitlines() if line.strip()][-15:]
    return next((line.strip() for line in bottom if any(p.search(line) for p in patterns)), None)


def alarm(message: str) -> None:
    own = os.environ.get("ALARM_CMD")
    calls = [[own, message]] if own else [
        ["notify-send", "-u", "critical", "Coordinator waits for you", message],
        ["canberra-gtk-play", "-i", "alarm-clock-elapsed"]]
    for call in calls:
        try:
            subprocess.run(call, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
        except (OSError, subprocess.SubprocessError):
            pass  # no desktop or no sound here: the printed line stays
    print(f"{clock(time.time())} {message}", flush=True)


def watch(pane: str) -> int:
    poll, repeat = float(os.environ.get("POLL", "30")), float(os.environ.get("REPEAT", "300"))
    cap = os.environ.get("CAP")
    end = time.time() + float(cap) if cap else None
    seen, last = 0, None
    while end is None or time.time() < end:
        try:
            line = dialog(pane)
        except LookupError as exc:
            alarm(f"The alarm for the coordinator stopped: {exc}. Start it again with owner_away.py watch PANE.")
            return 6
        except (OSError, subprocess.SubprocessError):
            line = None
        seen = seen + 1 if line else 0
        if not line:
            last = None
        elif seen >= 2 and (last is None or time.time() - last >= repeat):
            alarm(f"{pane} waits for an answer: {line}")
            last = time.time()
        time.sleep(poll)
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Keep permission prompts from holding the coordinator while the owner is away.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    on = sub.add_parser("on")
    on.add_argument("--hours", type=float, default=12)
    for name in ("off", "status", "hook"):
        sub.add_parser(name)
    sub.add_parser("watch").add_argument("pane")
    args = parser.parse_args(argv)
    if args.cmd == "hook":
        return hook()
    if args.cmd == "watch":
        return watch(args.pane)
    if args.cmd == "on":
        if not 0 < args.hours <= MOST_HOURS:
            parser.error(f"--hours must be more than 0 and at most {MOST_HOURS}")
        mark().parent.mkdir(parents=True, exist_ok=True)
        mark().write_text(f"{time.time() + args.hours * 3600:.0f}\n", encoding="utf-8")
    elif args.cmd == "off":
        mark().unlink(missing_ok=True)
    until = away_until(time.time())
    print(f"away until {clock(until)}: permission prompts are refused" if until else "here: permission prompts are shown")
    return 1 if args.cmd == "status" and until is None else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
