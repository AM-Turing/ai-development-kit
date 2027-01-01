#!/usr/bin/env python3
"""Shell-habit guard for AI coding agents. One script serves Claude Code, Codex CLI and Gemini CLI.

Why: a shell rule kept as a sentence gets broken again, so the hook blocks the shapes that are always wrong and says what to do instead.

How each tool calls it (all send one JSON object on stdin; exit 2 blocks and stderr is the reason):
    Claude Code  PreToolUse  tool_name "Bash"              tool_input.command
    Codex CLI    PreToolUse  tool_name "Bash"              tool_input.command (string or list)
    Gemini CLI   BeforeTool  tool_name "run_shell_command" tool_input.command
Exit 0 allows the call. Any error inside the hook also allows it (fail open): this is a habit
guard, not a security boundary. Real boundaries are sandboxes and credentials kept out of reach.

Blocked:
    B1 here-documents and here-strings (<<EOF, <<-EOF, <<'EOF', <<<)      -> write the file instead
    B2 in-place sed (sed -i, -i.bak, -Ei, --in-place)                     -> use the edit tool
    B3 pkill -f / --full (matches its own shell and other sessions)       -> kill a PID by number
    B4 rm/rmdir/unlink/shred/mv on a path built from $VAR, $(...), backticks, or fed by xargs
    B5 find ... -delete / -exec rm under a variable start path
    B6 git -C DIR worktree add with a relative path (git puts it inside DIR)  -> give the absolute path
    B7 python -c "..." (also after -W x / -X y, or joined as -c"...") whose double-quoted code
       holds a backtick or $(                                              -> write the script to a file
    B8 git push with -f, --force, --force-with-lease, --mirror or a +refspec  -> merge and push without force
    B0 a line that cannot be parsed and deletes, moves, kills or edits in place
Nested shells (bash -c '...', sh -c, eval) are checked with the same rules.
To add a rule, add a function to RULES.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import sys

SHELL_TOOLS = {"Bash", "run_shell_command", "shell", "exec_command"}
OPERATORS = {";", "&&", "||", "|", "&", "(", ")", "\n", "|&", ";;"}
PREFIXES = {"sudo", "env", "command", "builtin", "exec", "nice", "nohup", "time", "timeout",
            "setsid", "doas", "ionice", "systemd-run", "flock"}
DELETERS = {"rm", "rmdir", "unlink", "shred", "mv"}
SHELLS = {"bash", "sh", "zsh", "dash"}
DYNAMIC = re.compile(r"[$`]")
LANE_HINT = "your lane temp folder (" + os.environ.get("LANE_ROOT", "/tmp/agent-lanes") + "/<lane>)"


def unquoted(command: str) -> str:
    """The command with the contents of quoted strings blanked out (quote characters kept)."""
    out, quote, i = [], None, 0
    while i < len(command):
        ch = command[i]
        if quote is None:
            if ch == "\\" and i + 1 < len(command):
                out.append("  ")
                i += 2
                continue
            if ch in "'\"":
                quote = ch
            out.append(ch)
        else:
            if ch == "\\" and quote == '"' and i + 1 < len(command):
                out.append("  ")
                i += 2
                continue
            if ch == quote:
                quote = None
                out.append(ch)
            else:
                out.append(" ")
        i += 1
    return "".join(out)


def segments(command: str) -> list[list[str]] | None:
    """Split a command line into simple commands (lists of words); None if it cannot be parsed."""
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|()\n")
        lexer.whitespace_split = True
        lexer.commenters = ""
        tokens = list(lexer)
    except ValueError:
        return None
    result, current = [], []
    for tok in tokens + [";"]:
        if tok in OPERATORS or set(tok) <= set(";&|()\n"):
            if current:
                result.append(current)
            current = []
        else:
            current.append(tok)
    return result


def strip_prefixes(words: list[str]) -> list[str]:
    words = list(words)
    while words:
        head = os.path.basename(words[0])
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[0]):
            words.pop(0)
        elif head in PREFIXES:
            words.pop(0)
            # options and numbers: timeout 300, nice -n 5, systemd-run --user --scope -p X=Y
            while words and (words[0].startswith("-") or re.match(r"^[0-9.]+[smhd]?$", words[0])):
                words.pop(0)
            if head == "flock" and words:
                words.pop(0)  # flock LOCKFILE command ...
        else:
            break
    return words


# --- rules: each takes (raw command, segments) and returns a message or None -------------------

def rule_heredoc(command: str, segs) -> str | None:
    if "<<" in unquoted(command):
        return ("B1: here-documents and here-strings (<<, <<<) are not allowed in shell calls. "
                "Write the file or script with your file-writing tool into " + LANE_HINT +
                " and run it. For a commit message, write it to a file and use git commit -F FILE. "
                "Do not send a test call to probe this rule.")
    return None


def rule_sed_in_place(command: str, segs) -> str | None:
    for words in segs or []:
        words = strip_prefixes(words)
        if words and os.path.basename(words[0]) in ("sed", "gsed"):
            for w in words[1:]:
                if w == "--":
                    break
                if w.startswith("--in-place") or (re.match(r"^-[A-Za-z]*i", w) and not w.startswith("--")):
                    return ("B2: sed -i (in-place edit) is not allowed. Use your edit tool for a file "
                            "change; read with sed -n or grep -n.")
    return None


def rule_pkill_f(command: str, segs) -> str | None:
    for words in segs or []:
        words = strip_prefixes(words)
        if words and os.path.basename(words[0]) == "pkill":
            if any(w == "--full" or re.match(r"^-[A-Za-z]*f", w) for w in words[1:]):
                return ("B3: pkill -f matches its own shell and other sessions' commands. "
                        "Find the PID with ps -eo pid,etime,args, then kill that PID by number.")
    return None


def rule_dynamic_delete(command: str, segs) -> str | None:
    for words in segs or []:
        words = strip_prefixes(words)
        if not words:
            continue
        name = os.path.basename(words[0])
        if name == "xargs":
            rest = strip_prefixes([w for w in words[1:] if not w.startswith("-")])
            if rest and os.path.basename(rest[0]) in DELETERS:
                return ("B4: xargs " + os.path.basename(rest[0]) + " deletes or moves paths nobody "
                        "can read first. List the paths, then remove each one by its literal path.")
        if name in DELETERS:
            targets = [w for w in words[1:] if not w.startswith("-")]
            bad = [w for w in targets if DYNAMIC.search(w)]
            if bad:
                return ("B4: " + name + " with a path built from a variable or command substitution ("
                        + bad[0] + ") is not allowed. Write the full literal path, or use "
                        "tools/lane_rm.sh LANE NAME for temp files. Delete only what this session "
                        "created, inside your worktree or " + LANE_HINT + ".")
        if name == "find" and any(w in ("-delete", "-exec", "-execdir") for w in words):
            if "-delete" in words or any(os.path.basename(w) in DELETERS for w in words):
                starts = [w for w in words[1:] if not w.startswith(("-", "(", "!"))][:1]
                if any(DYNAMIC.search(w) for w in starts):
                    return ("B5: find -delete or -exec rm under a variable start path is not allowed. "
                            "Write the literal path.")
    return None


GIT_VALUE_OPTS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path"}
WORKTREE_ADD_VALUE_OPTS = {"-b", "-B", "--reason"}


def rule_worktree_relative(command: str, segs) -> str | None:
    # 2026-12-23: git -C PRODUCT worktree add ../temp/wt-x put the worktree inside the product checkout,
    # which must stay clean. git resolves the path from DIR, not from where the shell stands.
    for words in segs or []:
        words = strip_prefixes(words)
        if not words or os.path.basename(words[0]) != "git":
            continue
        i, has_c = 1, False
        while i < len(words) and words[i].startswith("-"):
            has_c = has_c or words[i] == "-C"
            i += 2 if words[i] in GIT_VALUE_OPTS else 1
        if not has_c or words[i:i + 2] != ["worktree", "add"]:
            continue
        j = i + 2
        while j < len(words) and words[j].startswith("-"):
            j += 2 if words[j] in WORKTREE_ADD_VALUE_OPTS else 1
        if j < len(words) and not words[j].startswith(("/", "$", "~")):
            return ("B6: git -C DIR worktree add " + words[j] + " puts the new worktree inside DIR, because git "
                    "reads a relative path from DIR. Give the absolute path of the new worktree.")
    return None


def rule_force_push(command: str, segs) -> str | None:
    # 2027-01-01: a plain git push no longer asks first, so the push that can destroy history is refused here.
    for words in segs or []:
        words = strip_prefixes(words)
        if not words or os.path.basename(words[0]) != "git":
            continue
        i = 1
        while i < len(words) and words[i].startswith("-"):
            i += 2 if words[i] in GIT_VALUE_OPTS else 1
        if words[i:i + 1] != ["push"]:
            continue
        for w in words[i + 1:]:
            # (-o takes a value: what follows the o in one word is not a flag)
            if w.startswith(("--force", "--mirror", "+")) and w != "--force-if-includes" or re.match(r"^-[A-Za-np-z]*f", w):
                return ("B8: git push " + w + " can overwrite commits on the remote, so an agent never runs it. Nothing "
                        "was pushed. Fetch, merge the remote branch and push without force. If the history must be "
                        "rewritten, ask the owner to run the command.")
    return None


def raw_segments(command: str) -> list[list[tuple[str, bool]]]:
    """Simple commands as lists of (raw word, expands inside double quotes).

    The raw word keeps its quote characters. The flag is True when an unescaped backtick or $(
    sits inside double quotes in that word: the shell runs it before the program starts.
    """
    result, current, word, flag, quote, i = [], [], [], False, None, 0

    def end_word():
        nonlocal word, flag
        if word:
            current.append(("".join(word), flag))
        word, flag = [], False

    def end_segment():
        nonlocal current
        end_word()
        if current:
            result.append(current)
        current = []

    while i < len(command):
        ch = command[i]
        if quote is None and ch in ";&|()\n":
            end_segment()
        elif quote is None and ch in " \t":
            end_word()
        else:
            word.append(ch)
            if ch == "\\" and quote != "'" and i + 1 < len(command):
                i += 1
                word.append(command[i])
            elif quote is None and ch in "'\"":
                quote = ch
            elif ch == quote:
                quote = None
            elif quote == '"' and (ch == "`" or command.startswith("$(", i)):
                flag = True
        i += 1
    end_segment()
    return result


def rule_python_c_expands(command: str, segs) -> str | None:
    # 2026-12-25: python3 -c "...`x`..." ran the backticks in the shell before Python saw the code.
    for raw in raw_segments(command):
        words = [w for w, _ in raw]
        start = len(words) - len(strip_prefixes(words))
        raw = raw[start:]
        if not raw or not re.match(r"^python[0-9]*(\.[0-9]+)*$", os.path.basename(raw[0][0])):
            continue
        if python_c_code_expands(raw):
            return ("B7: python -c code in double quotes holds a backtick or $(, so the shell runs "
                    "that part before Python sees the code. Write the script to a file in " +
                    LANE_HINT + " with your file tool and run the file.")
    return None


def python_c_code_expands(raw) -> bool:
    # Walk python's options: a short-option cluster ends at -c (code), -m (module) or a value
    # option (-W, -X: the value is the rest of the word or the next word). The code is the next
    # word after a bare -c, or the rest of the word when it is joined (-c"..." or -Ic"...").
    k = 1
    while k < len(raw):
        word, flagged = raw[k]
        if word == "--check-hash-based-pycs":
            k += 2
        elif word.startswith("--"):
            k += 1
        elif re.match(r"^-[A-Za-z]", word):
            m = re.search(r"[cmWX]", word)
            if m is None:
                k += 1
            elif m.group() == "c":
                if m.end() < len(word):
                    return flagged
                return k + 1 < len(raw) and raw[k + 1][1]
            elif m.group() == "m":
                return False
            else:
                k += 1 if m.end() < len(word) else 2
        else:
            return False
    return False


RULES = [rule_heredoc, rule_sed_in_place, rule_pkill_f, rule_dynamic_delete, rule_worktree_relative,
         rule_python_c_expands, rule_force_push]


def check(command: str, depth: int = 0) -> str | None:
    segs = segments(command)
    for rule in RULES:
        message = rule(command, segs)
        if message:
            return message
    if segs is None:
        if re.search(r"\b(rm|rmdir|unlink|shred|mv|pkill)\b", command) or re.search(r"\bsed\b.*\s-[A-Za-z]*i", command):
            return ("B0: this command could not be parsed, and it deletes, moves, kills or edits in "
                    "place. Split it into simple commands.")
        return None
    if depth < 3:
        for words in segs:
            words = strip_prefixes(words)
            if not words:
                continue
            name = os.path.basename(words[0])
            inner = None
            flag = next((i for i, w in enumerate(words[1:], 1) if re.match(r"^-[A-Za-z]*c$", w)), None)
            if name in SHELLS and flag is not None:  # bash -c, bash -lc, sh -ec ...
                inner = words[flag + 1] if flag + 1 < len(words) else None
            elif name == "eval":
                inner = " ".join(words[1:])
            if inner:
                message = check(inner, depth + 1)
                if message:
                    return message + " (found inside " + name + ")"
    return None


def command_of(data: dict) -> str:
    raw = (data.get("tool_input") or {}).get("command") or ""
    if isinstance(raw, list):  # some Codex shell calls send ["bash", "-lc", "..."]
        return shlex.join(str(x) for x in raw)
    return str(raw)


def main() -> int:
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    if not isinstance(data, dict) or data.get("tool_name") not in SHELL_TOOLS:
        return 0
    try:
        message = check(command_of(data))
    except Exception:
        return 0
    if message:
        print(message, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
