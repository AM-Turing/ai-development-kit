#!/usr/bin/env python3
"""Archive each named lane's BRIEF.md, with the result packet at its top, before a new brief goes over it.

  archive_briefs.py [--planning DIR] LANE [LANE ...]

Copies PLANNING/lanes/LANE/BRIEF.md to $LANE_ROOT/coordinator/lane-LANE-BRIEF-SLICE-done.md, where SLICE is the
slice ID on the packet's first line (`# Result: SLICE`, any form of ID). LANE_ROOT defaults to /tmp/agent-lanes.
PLANNING is --planning, else the folder above the folder this script sits in.
Never writes over a different archive: text that differs goes to the next free -2, -3 name. The same text again
is left alone. A lane with no result packet is named, nothing is copied for it, and the exit is 1; the other
lanes are still archived.
Exit: 0 when every lane was archived or already was, 1 when any lane has no brief or no packet, 2 for bad arguments.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

PACKET = re.compile(r"#\s*(?:Result|HAND-OFF)[:\s]+([\w][\w.-]*)")


def archive(lane: str, plan: Path, coord: Path) -> bool:
    brief = plan / "lanes" / lane / "BRIEF.md"
    if not brief.is_file():
        print(f"{lane}: there is no BRIEF.md at {brief}. Check the lane letter and the planning folder (--planning).")
        return False
    text = brief.read_text(encoding="utf-8")
    first = text.splitlines()[0] if text.strip() else ""
    m = PACKET.match(first)
    if not m:
        print(f"{lane}: no result packet; the first line is {first[:80]!r}. Write the packet first, "
              f"a line `# Result: SLICE-ID` at the top of {brief}, then run this again.")
        return False
    coord.mkdir(parents=True, exist_ok=True)
    dest = coord / f"lane-{lane}-BRIEF-{m.group(1)}-done.md"
    n = 1
    while dest.exists() and dest.read_text(encoding="utf-8") != text:
        n += 1
        dest = coord / f"lane-{lane}-BRIEF-{m.group(1)}-done-{n}.md"
    if dest.exists():
        print(f"{lane}: already archived as {dest.name}")
    else:
        dest.write_text(text, encoding="utf-8")
        print(f"{lane}: archived as {dest.name}" + ("; an earlier archive differed, so this one is numbered" if n > 1 else ""))
    return True


def main(argv: list[str]) -> int:
    plan = Path(__file__).resolve().parent.parent
    args = list(argv)
    if args[:1] == ["--planning"] and len(args) >= 2:
        plan = Path(args[1])
        args = args[2:]
    if not args or any(a.startswith("-") for a in args):
        print("Usage: archive_briefs.py [--planning DIR] LANE [LANE ...]", file=sys.stderr)
        return 2
    coord = Path(os.environ.get("LANE_ROOT") or "/tmp/agent-lanes") / "coordinator"
    results = [archive(lane, plan, coord) for lane in args]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
