#!/bin/bash
# join_check.sh [-o OUT] WORKTREE BASE TIP HEAD...
#
# Read-only check of a join. BASE is where the join started, TIP is the joined result, HEAD... are the
# branch tips that were joined.
#   a. Each HEAD is reachable from TIP, or it is named as not reachable.
#   b. The order to merge the heads: at each step the head that conflicts in the fewest files with the
#      growing result goes next (a tie keeps the order you gave). Made with `git merge-tree --write-tree`.
#   c. The files each merge puts in conflict.
#   d. `git diff` between Git's own merge result and TIP is empty outside the conflicted files, or the
#      files that differ are named.
# Prints Markdown. With -o OUT it also writes the same text to OUT.
# Nothing in WORKTREE changes: no checkout, commit, stash, worktree or ref. The merge objects go in a
# throwaway object folder that is deleted at the end. It sits in OUT's folder (the lane temp folder)
# when -o is given, else in TMPDIR.
# Exit: 0 when (a) and (d) hold, 1 when not, 2 for bad arguments.
set -u

usage() { sed -n '2,/^set -u/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; }
die() { echo "join_check.sh: $*" >&2; exit 2; }

case ${1:-} in -h|--help) usage; exit 0 ;; esac
out=""
if [ "${1:-}" = "-o" ]; then
  [ $# -ge 2 ] || { usage >&2; exit 2; }
  out=$2; shift 2
fi
[ $# -ge 4 ] || { usage >&2; exit 2; }
wt=$1 base=$2 tip=$3; shift 3
[ -d "$wt" ] || die "no such folder: $wt"
wt=$(readlink -f "$wt")
git -C "$wt" rev-parse --git-dir > /dev/null 2>&1 || die "not a git folder: $wt"
for ref in "$base" "$tip" "$@"; do
  git -C "$wt" rev-parse --verify --quiet "$ref^{commit}" > /dev/null || die "$ref is not a commit in $wt"
done

gitdir=$(git -C "$wt" rev-parse --absolute-git-dir)
objdir=$(git -C "$wt" rev-parse --path-format=absolute --git-path objects)
workroot=${TMPDIR:-/tmp}
[ -n "$out" ] && workroot=$(dirname "$out")
mkdir -p "$workroot" || die "cannot make $workroot"
work=$(mktemp -d "$workroot/join_check.XXXXXX") || die "cannot make a work folder"
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/objects"
# Every object Git writes for us lands in $work/objects; the real object folder is only read.
g() {
  GIT_DIR=$gitdir GIT_OBJECT_DIRECTORY=$work/objects GIT_ALTERNATE_OBJECT_DIRECTORIES=$objdir \
    GIT_AUTHOR_NAME=join GIT_AUTHOR_EMAIL=join@example.invalid GIT_AUTHOR_DATE="2000-01-01T00:00:00Z" \
    GIT_COMMITTER_NAME=join GIT_COMMITTER_EMAIL=join@example.invalid GIT_COMMITTER_DATE="2000-01-01T00:00:00Z" \
    git "$@"
}

text=""
add() { text+="$1"$'\n'; }
status=0

add "# Join check"
add ""
add "- worktree: $wt"
add "- base: $(g rev-parse --short "$base")  tip: $(g rev-parse --short "$tip")"
add ""
add "## Reachable from the tip"
for h in "$@"; do
  if g merge-base --is-ancestor "$h" "$tip"; then
    add "- OK $h is reachable from the tip"
  else
    add "- NOT REACHABLE $h"; status=1
  fi
done

# merge_try CUR HEAD: sets m_tree and m_files (conflicted files, one per line, sorted).
merge_try() {
  local res
  res=$(g merge-tree --write-tree --name-only --no-messages "$1" "$2" 2> /dev/null)
  m_tree=$(printf '%s\n' "$res" | sed -n 1p)
  m_files=$(printf '%s\n' "$res" | sed '1d' | sed '/^$/,$d' | sort -u)
  [ -n "$m_tree" ] || m_tree=""
}

cur=$(g rev-parse "$base^{commit}")
remaining=("$@")
order_rows=""; all_conflicts=""; n=0
while [ ${#remaining[@]} -gt 0 ]; do
  best=-1; best_count=-1
  for i in "${!remaining[@]}"; do
    merge_try "$cur" "${remaining[$i]}"
    count=0; [ -n "$m_files" ] && count=$(printf '%s\n' "$m_files" | wc -l)
    if [ "$best_count" -lt 0 ] || [ "$count" -lt "$best_count" ]; then best=$i; best_count=$count; fi
  done
  head=${remaining[$best]}
  merge_try "$cur" "$head"
  [ -n "$m_tree" ] || { add ""; add "join_check.sh: merge-tree failed for $head"; printf '%s' "$text"; exit 2; }
  n=$((n + 1))
  files="none"
  if [ -n "$m_files" ]; then
    files=$(printf '%s\n' "$m_files" | paste -sd, - | sed 's/,/, /g')
    all_conflicts+="$m_files"$'\n'
  fi
  order_rows+="| $n | $head | $files |"$'\n'
  cur=$(g commit-tree "$m_tree" -p "$cur" -p "$(g rev-parse "$head^{commit}")" -m "join_check step $n")
  unset 'remaining[best]'; remaining=("${remaining[@]}")
done

add ""
add "## Order to merge, and the files each merge puts in conflict"
add ""
add "| Order | Head | Files in conflict |"
add "| --- | --- | --- |"
text+="$order_rows"

add ""
add "## Tip against Git's own merge"
conflicted=$(printf '%s' "$all_conflicts" | sort -u)
differ=$(g diff --name-only "$cur" "$tip" | sort -u)
if [ -n "$conflicted" ]; then
  differ=$(comm -23 <(printf '%s\n' "$differ" | sed '/^$/d') <(printf '%s\n' "$conflicted"))
fi
differ=$(printf '%s\n' "$differ" | sed '/^$/d')
if [ -z "$differ" ]; then
  add "- OK the tip matches Git's own merge outside the conflicted files"
else
  while IFS= read -r f; do add "- DIFFERS $f"; done <<< "$differ"
  status=1
fi
add ""
if [ "$status" -eq 0 ]; then add "RESULT OK"; else add "RESULT NOT OK"; fi

printf '%s' "$text"
if [ -n "$out" ]; then
  mkdir -p "$(dirname "$out")"
  printf '%s' "$text" > "$out"
fi
exit "$status"
