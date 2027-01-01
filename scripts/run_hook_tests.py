#!/usr/bin/env python3
"""Replay sample tool calls through the shell-habit hook and check each verdict.

Usage: python3 -I run_hook_tests.py PATH/TO/block_bash_patterns.py
Builds the cases in a temporary folder (nothing is written next to this script), runs the hook
on each one the way Claude Code, Codex CLI or Gemini CLI would, and prints PASS/FAIL per case.
Exit 1 on any mismatch. Run it after installing the hook and after every edit to it.
"""
import json
import pathlib
import subprocess
import sys
import tempfile

BLOCK = {
    "push-force": "git push --force",
    "push-force-last": "git push origin main --force",
    "push-f": "git push -f origin main",
    "push-uf": "git push -uf origin main",
    "push-lease": "git push --force-with-lease=main origin main",
    "push-mirror": "git push --mirror origin",
    "push-plus": "git push origin +main:main",
    "push-force-C": "git -C /srv/x push origin main --force",
    "push-force-after-and": "git fetch && git push --force",
    "push-force-in-sh-c": "sh -c 'git push -f'",
    "heredoc-cat": "cat > /tmp/agent-lanes/a/x.py <<'EOF'\nprint(1)\nEOF",
    "heredoc-python": "python3 - <<EOF\nprint(1)\nEOF",
    "heredoc-dash": "cat <<-END\n\tx\nEND",
    "herestring": "grep foo <<< \"$text\"",
    "heredoc-noop": ": <<'X'\nX",
    "heredoc-in-bash-c": "bash -c 'cat <<EOF\nhi\nEOF'",
    "heredoc-in-bash-lc": "bash -lc 'cat <<EOF\nhi\nEOF'",
    "heredoc-commit": "git commit -F - <<'MSG'\nfix\nMSG",
    "sed-i": "sed -i 's/a/b/' file.txt",
    "sed-i-suffix": "sed -i.bak 's/a/b/' file.txt",
    "sed-Ei": "sed -Ei 's/a/b/' file.txt",
    "sed-in-place-long": "sed --in-place=.orig 's/a/b/' f",
    "sed-i-after-timeout": "timeout 30 sed -i 's/x/y/' f",
    "sed-i-noop-devnull": "sed -i.x 's/x/x/;' /dev/null && grep -n a b",
    "sed-i-systemd-run": "systemd-run --user --scope --quiet -p MemoryMax=4G timeout 300 sed -i 's/a/b/' f",
    "pkill-f": "pkill -f watch_lane.sh",
    "pkill-full": "pkill --full 'until grep'",
    "pkill-ef": "pkill -ef run_tests",
    "rm-var": "rm -rf \"$WORK/tmp\"",
    "rm-cmdsubst": "rm -f $(ls *.log)",
    "rm-backtick": "rm `cat list.txt`",
    "mv-var": "mv /tmp/agent-lanes/a/x \"$DEST\"",
    "xargs-rm": "find . -name '*.pyc' | xargs rm -f",
    "find-delete-var": "find \"$T\" -name '*.tmp' -delete",
    "rm-var-in-sh-c": "sh -c 'rm -rf $HOME/x'",
    "rm-var-after-sudo": "sudo rm -rf ${TARGET}",
    "eval-sed-i": "eval sed -i s/a/b/ f",
    "flock-sed-i": "flock /tmp/agent-lanes/full-gate.lock sed -i s/a/b/ f",
    "git-C-worktree-add-relative": "git -C product worktree add ../product-temp/wt-x main",
    "git-C-worktree-add-b-relative": "git -C /srv/product worktree add -b lane-x/s1 wt-x HEAD",
    "git-C-worktree-add-in-bash-c": "bash -c 'git -C product worktree add --detach wt-y abc123'",
    "python-c-dq-backtick": "python3 -c \"print(`date`)\"",
    "python-c-dq-cmdsubst": "python3 -c \"import os; print('$(whoami)')\"",
    "python-c-dq-python-plain": "python -c \"x = `id`\"",
    "python-c-dq-versioned": "python3.12 -c \"print(`id`)\"",
    "python-c-dq-env-prefix": "env python3 -c \"print(`id`)\"",
    "python-c-dq-timeout-prefix": "timeout 60 python3 -c \"print('$(id)')\"",
    "python-c-dq-after-assignment": "PYTHONPATH=src python3 -c \"print(`id`)\"",
    "python-c-dq-after-pipe": "echo hi | python3 -c \"print(`id`)\"",
    "python-c-dq-in-bash-c": "bash -c 'python3 -c \"print(`id`)\"'",
    "python-W-value-then-c-dq-backtick": "python3 -W ignore -c \"print(`id`)\"",
    "python-X-value-then-c-dq-cmdsubst": "python3 -X dev -c \"print('$(id)')\"",
    "python-check-hash-then-c-dq": "python3 --check-hash-based-pycs never -c \"print(`id`)\"",
    "python-I-W-X-then-c-dq": "python3 -I -W error -X utf8 -c \"print(`id`)\"",
    "python-clustered-W-value-then-c-dq": "python3 -IW error -c \"print(`id`)\"",
    "python-c-joined-dq-backtick": "python3 -c\"print(`id`)\"",
    "python-Ic-joined-dq-cmdsubst": "python3 -Ic\"print('$(id)')\"",
    "python-W-then-c-joined-dq": "python3 -W x -c\"print(`id`)\"",
}
ALLOW = {
    "push-plain": "git push origin main",
    "push-dry": "git -C /srv/x push --dry-run origin main",
    "push-follow-tags": "git push --follow-tags",
    "push-option": "git push -ofast origin main",
    "push-words-only": "git commit -m 'no push --force here'",
    "python-c-single-quoted": "python3 -c 'print(1)'",
    "python-W-then-c-single": "python3 -W x -c 'print(\"`id`\")'",
    "python-X-then-c-dq-plain": "python3 -X dev -c \"print(1)\"",
    "python-check-hash-then-c-dq-plain": "python3 --check-hash-based-pycs never -c \"print(1)\"",
    "python-c-joined-single": "python3 -c'print(1)'",
    "python-c-joined-single-backtick": "python3 -c'print(\"`id`\")'",
    "python-Ic-joined-dq-plain": "python3 -Ic\"print(1)\"",
    "python-W-value-then-m-dq-backtick-arg": "python3 -W x -m unittest -k \"`x`\"",
    "python-W-value-then-script-dq-backtick-arg": "python3 -W x tool.py \"`x`\"",
    "python-W-value-is-c-letter": "python3 -W c tool.py \"`x`\"",
    "python-c-single-with-backtick":"python3 -c 'print(\"`x`\")'",
    "python-c-single-with-cmdsubst": "python3 -c 'print(\"$(x)\")'",
    "python-c-dq-plain": "python3 -c \"print(1)\"",
    "python-c-dq-var-only": "python3 -c \"import os; print('$HOME')\"",
    "python-c-dq-escaped-backtick": "python3 -c \"print('\\`x\\`')\"",
    "python-file-backtick-single-quoted": "python3 tool.py 'a `b` $(c)'",
    "python-file-then-c-elsewhere": "python3 tool.py && grep -c \"`x`\" f",
    "python-m-with-dq-backtick-arg": "python3 -m unittest -k \"`x`\"",
    "other-program-dq-backtick": "echo \"`date`\"",
    "python-c-single-then-dq-backtick-arg": "python3 -c 'print(1)' \"`date`\"",
    "plain-ls": "ls -la /tmp/agent-lanes/a",
    "sed-n": "sed -n '1,40p' STATE.md",
    "sed-e-with-i-in-script": "sed -e 's/i/I/g' file.txt",
    "grep-for-heredoc-text": "grep -n '<<' tests/test_x.py",
    "grep-dq-heredoc-text": "grep -c \"<<EOF\" notes.md",
    "rm-literal": "rm /tmp/agent-lanes/a/run1.log",
    "rm-rf-literal": "rm -rf /tmp/agent-lanes/a/shots",
    "kill-by-pid": "ps -eo pid,etime,args | grep watch_lane; kill 12345",
    "pgrep-no-f": "pgrep python3",
    "pkill-exact-name": "pkill -x watch_lane.sh",
    "git-log-format": "git log --format='%h <<%an>>' -3",
    "echo-var": "echo \"$HOME\"",
    "find-literal-delete": "find /tmp/agent-lanes/a -name '*.tmp' -delete",
    "pytest-capped": "systemd-run --user --scope --quiet -p MemoryMax=4G timeout 300 python3 -m pytest tests/test_x.py -q",
    "commit-F": "git commit -F /tmp/agent-lanes/a/msg.txt",
    "mv-literal": "mv /tmp/agent-lanes/a/a.png /tmp/agent-lanes/a/b.png",
    "python-redirect": "python3 x.py > /tmp/agent-lanes/a/out.log 2>&1; tail -n 40 /tmp/agent-lanes/a/out.log",
    "lane-rm-helper": "tools/lane_rm.sh a old.log",
    "git-C-worktree-add-absolute": "git -C product worktree add /srv/product-temp/wt-x main",
    "git-C-worktree-add-var": "git -C product worktree add \"$FT/wt-x\" main",
    "git-worktree-add-relative-no-C": "git worktree add ../product-temp/wt-x main",
    "git-C-worktree-list": "git -C product worktree list",
    "git-C-worktree-remove-relative": "git -C product worktree remove wt-x",
}


def payload(command, tool="Bash", event="PreToolUse"):
    return {"session_id": "test", "cwd": "/tmp", "hook_event_name": event,
            "tool_name": tool, "tool_input": {"command": command}}


def cases():
    for name, cmd in BLOCK.items():
        yield f"block-{name}", payload(cmd)
    for name, cmd in ALLOW.items():
        yield f"allow-{name}", payload(cmd)
    # the same hook must work for Gemini CLI and Codex CLI payload shapes
    yield "block-gemini-heredoc", payload("cat <<EOF\nx\nEOF", "run_shell_command", "BeforeTool")
    yield "block-gemini-rm-var", payload("rm -rf $X", "run_shell_command", "BeforeTool")
    yield "allow-gemini-ls", payload("ls", "run_shell_command", "BeforeTool")
    yield "block-codex-list-heredoc", payload(["bash", "-lc", "cat <<EOF\nx\nEOF"])
    yield "block-codex-list-sed-i", payload(["bash", "-lc", "sed -i s/a/b/ f"])
    yield "allow-codex-list-ls", payload(["bash", "-lc", "ls -la"])
    yield "allow-not-shell-tool", {"tool_name": "Write", "tool_input": {"file_path": "/tmp/x", "content": "a <<EOF"}}
    yield "allow-bad-json", "{not json"


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    hook = sys.argv[1]
    failures = total = 0
    with tempfile.TemporaryDirectory() as tmp:
        for name, data in cases():
            text = data if isinstance(data, str) else json.dumps(data)
            path = pathlib.Path(tmp) / f"{name}.json"
            path.write_text(text)
            want = 2 if name.startswith("block-") else 0
            done = subprocess.run([sys.executable, "-I", hook], input=text, capture_output=True,
                                  text=True, timeout=10)
            ok = done.returncode == want and (want == 0 or done.stderr.strip())
            failures += not ok
            total += 1
            print(f"{'PASS' if ok else 'FAIL'} exit={done.returncode} want={want} {name} "
                  f"{done.stderr.strip()[:80]}")
    print(f"{total} cases, {failures} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
