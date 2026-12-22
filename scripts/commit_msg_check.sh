#!/bin/bash
# commit_msg_check.sh MESSAGE_FILE              as a git commit-msg hook
# commit_msg_check.sh --range BASE..TIP [DIR]  every commit in a range (check_close.sh uses this)
# Refuses a commit whose subject (git's %s: the first paragraph, joined) is already the subject of a commit
# reachable from HEAD (hook) or from the commit's parent (range). Subjects starting with "Merge ", "Revert ",
# "fixup! ", "squash! " or "amend! " may repeat. KIT_ALLOW_REPEAT_SUBJECT=1 lets one meant repeat through.
# Exits 0 clean, 1 repeat found, 2 usage.
# Install as a hook: a commit-msg file in the repository's hooks folder holding the lines below. The skip
# matters when hooksPath is shared by worktrees: a branch from before the kit had this tool must still commit.
#   #!/bin/sh
#   check="$(git rev-parse --show-toplevel)/tools/commit_msg_check.sh"
#   [ -x "$check" ] || exit 0
#   exec "$check" "$1"
#
# Why: on 2026-12-22 three lane commits in one day went in with an old message file's text (git commit -F
# reused a stale file), and history cannot be rewritten without the owner. A rule in a brief did not stop
# it; a check at commit time and at close does.
set -u
exempt() { case $1 in "Merge "*|"Revert "*|"fixup! "*|"squash! "*|"amend! "*) return 0 ;; esac; return 1; }
# earlier REV SUBJECT: prints the short hash of the newest commit reachable from REV with that subject.
earlier() {
  git -C "$dir" log --format='%h%x09%s' "$1" 2>/dev/null | S=$2 awk -F'\t' '{ h=$1; sub(/^[^\t]*\t/, "") } $0 == ENVIRON["S"] { print h; exit }'
}
dir=.
if [ "${1:-}" = --range ]; then
  [ $# -ge 2 ] || { echo "usage: commit_msg_check.sh MESSAGE_FILE | --range BASE..TIP [DIR]" >&2; exit 2; }
  range=$2 dir=${3:-.}
  found=0
  for c in $(git -C "$dir" rev-list --reverse --no-merges "$range") ; do
    s=$(git -C "$dir" log -1 --format=%s "$c")
    exempt "$s" && continue
    h=$(earlier "$c^" "$s")
    [ -n "$h" ] && { echo "$(git -C "$dir" rev-parse --short "$c") repeats the subject of $h: $s"; found=1; }
  done
  exit $found
fi
[ $# -eq 1 ] && [ -f "$1" ] || { echo "usage: commit_msg_check.sh MESSAGE_FILE | --range BASE..TIP [DIR]" >&2; exit 2; }
[ "${KIT_ALLOW_REPEAT_SUBJECT:-}" = 1 ] && exit 0
git rev-parse -q --verify HEAD >/dev/null || exit 0
subject=$(awk 'NF { p = 1 } p && !NF { exit } p { sub(/[ \t]+$/, ""); sub(/^[ \t]+/, ""); out = out (out == "" ? "" : " ") $0 } END { print out }' "$1")
exempt "$subject" && exit 0
h=$(earlier HEAD "$subject")
[ -z "$h" ] && exit 0
{
  echo "This commit was not made: its first line is the same as commit $h:"
  echo "  $subject"
  echo "An old message file is the usual cause. Write a new message file and run: git commit -F NEW_FILE"
  echo "If the repeat is meant, run the same command with KIT_ALLOW_REPEAT_SUBJECT=1 in front."
} >&2
exit 1
