#!/usr/bin/env python3
"""Large-file read guard for AI coding agents. One script serves Claude Code, Codex CLI and Gemini CLI.

Blocks reading a large file from the top when nothing says which part is needed:
    Claude Code  PreToolUse  tool_name "Read"       tool_input.file_path, no offset and no limit
    Gemini CLI   BeforeTool  tool_name "read_file"  tool_input.absolute_path or file_path, no offset or limit
    any shell    tool_name "Bash" / "run_shell_command" / "shell" / "exec_command":
                 a plain cat, less, more, bat or nl of the file, not piped into anything
Everything else is allowed: grep, head, tail, sed -n 'A,Bp', and a read with an offset or limit.
Large means over KIT_READ_MAX_KB kilobytes (default 256, about 64k tokens).
Exit 2 blocks and stderr is the reason; exit 0 allows. Any error inside the hook allows the call.

Why: every token an agent reads is paid for, and a 1M-token context makes it easy to read far more
than the task needs. On a previous project, single planning files grew past 1.5 MB (about 400k
tokens each), and "read the log only by grep" was a sentence agents did not always follow. Search
first, then read the part you need.
"""
from __future__ import annotations

import json
import os
import shlex
import sys

READ_TOOLS = {"Read", "read_file"}
SHELL_TOOLS = {"Bash", "run_shell_command", "shell", "exec_command"}
READERS = {"cat", "less", "more", "bat", "batcat", "nl", "tac"}


def limit_bytes() -> int:
    try:
        return int(float(os.environ.get("KIT_READ_MAX_KB", "256")) * 1024)
    except ValueError:
        return 256 * 1024


def size_of(path: str, cwd: str) -> int:
    full = os.path.join(cwd, os.path.expanduser(path))
    try:
        return os.path.getsize(full) if os.path.isfile(full) else 0
    except OSError:
        return 0


def message(path: str, size: int) -> str:
    kb = size // 1024
    return (f"BLOCKED large read: {path} is {kb:,} KB (about {size // 4:,} tokens). "
            f"Find what you need first: grep -n 'PATTERN' {path}, then read only that part "
            f"(Read with offset and limit, or sed -n 'START,ENDp' {path}). "
            f"Limit: KIT_READ_MAX_KB={limit_bytes() // 1024}.")


def check_read(tool_input: dict, cwd: str) -> str | None:
    if tool_input.get("offset") is not None or tool_input.get("limit") is not None:
        return None
    path = tool_input.get("file_path") or tool_input.get("absolute_path") or tool_input.get("path")
    if not isinstance(path, str):
        return None
    size = size_of(path, cwd)
    return message(path, size) if size > limit_bytes() else None


def check_shell(command, cwd: str) -> str | None:
    if isinstance(command, list):
        command = " ".join(shlex.quote(str(x)) for x in command)
    if not isinstance(command, str):
        return None
    # A nested shell (bash -lc 'cat big') is checked as its inner command.
    try:
        words = shlex.split(command, posix=True)
    except ValueError:
        return None
    if len(words) >= 3 and os.path.basename(words[0]) in {"bash", "sh", "zsh", "dash"} and words[1] in {"-c", "-lc"}:
        return check_shell(words[2], cwd)
    for part in split_lines(command):
        try:
            seg = shlex.split(part, posix=True)
        except ValueError:
            continue
        if "|" in part or ">" in part:  # piped into a filter (grep, head, wc) or sent to a file: allowed
            continue
        if not seg or os.path.basename(seg[0]) not in READERS:
            continue
        for arg in seg[1:]:
            if arg.startswith("-") or arg in {">", ">>"}:
                continue
            size = size_of(arg, cwd)
            if size > limit_bytes():
                return message(arg, size)
    return None


def split_lines(command: str) -> list[str]:
    """Split on ; && || and newlines, keeping pipes inside a part. Quotes are respected roughly."""
    parts, cur, quote, i = [], [], None, 0
    while i < len(command):
        ch = command[i]
        if quote:
            if ch == quote:
                quote = None
            cur.append(ch)
        elif ch in "'\"":
            quote = ch
            cur.append(ch)
        elif ch in ";\n":
            parts.append("".join(cur))
            cur = []
        elif command.startswith("&&", i) or command.startswith("||", i):
            parts.append("".join(cur))
            cur = []
            i += 1
        else:
            cur.append(ch)
        i += 1
    parts.append("".join(cur))
    return [p.strip() for p in parts if p.strip()]


def main() -> int:
    try:
        data = json.load(sys.stdin)
        if not isinstance(data, dict):
            return 0
        tool = data.get("tool_name")
        tool_input = data.get("tool_input") or {}
        cwd = data.get("cwd") or os.getcwd()
        if tool in READ_TOOLS:
            reason = check_read(tool_input, cwd)
        elif tool in SHELL_TOOLS:
            reason = check_shell(tool_input.get("command"), cwd)
        else:
            return 0
    except Exception:  # fail open: a guard on habits, not a security boundary
        return 0
    if reason:
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
