#!/bin/bash
# judge_failures.sh WORKTREE BASE RUN_LOG OUT
#
# Judges every failed module in a log run_modules.sh wrote, and gives each skip its reason.
#   - Reruns each failed module alone 3 times at the worktree's HEAD (run_modules.sh --alone).
#   - Runs it once at BASE, in a copy made with `git archive BASE | tar -x` under OUT's folder
#     (never a git worktree, a stash or a checkout), through the same run_modules.sh.
# Verdict per failed module:
#   NOISE      passed 3 of 3 alone. Say so in the close.
#   INHERITED  failed alone and also fails at BASE. Name BASE in the close.
#   NEW        failed alone and passes at BASE, or the test file is not at BASE. The slice broke it: fix it.
# OUT is Markdown: one line per failed module, then the skips grouped by module and reason.
#   - NEW tests.test_x alone 0 of 3 base exit=0 output /path/to/the/full/output.txt
# Work files (the BASE copy, the alone logs, the BASE log) go in OUT.work beside OUT.
# The worktree is only read. Settings come from run_modules.sh's settings file lookup.
# Exit: 0 when nothing is NEW, 1 when anything is NEW, 2 for bad arguments.
set -u

usage() { sed -n '2,/^set -u/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; }

case ${1:-} in -h|--help) usage; exit 0 ;; esac
[ $# -eq 4 ] || { usage >&2; exit 2; }
wt=$1 base=$2 runlog=$3 out=$4
[ -d "$wt" ] || { echo "judge_failures.sh: no such folder: $wt" >&2; exit 2; }
[ -f "$runlog" ] || { echo "judge_failures.sh: no such log: $runlog" >&2; exit 2; }
git -C "$wt" rev-parse --verify --quiet "$base^{commit}" > /dev/null ||
  { echo "judge_failures.sh: $base is not a commit in $wt" >&2; exit 2; }
runner=$(dirname "$(readlink -f "$0")")/run_modules.sh
[ -x "$runner" ] || { echo "judge_failures.sh: run_modules.sh is not beside this script" >&2; exit 2; }

wt=$(readlink -f "$wt"); runlog=$(readlink -f "$runlog")
mkdir -p "$(dirname "$out")"; out=$(readlink -f -m "$out")
work=$out.work
rm -rf "$work"; mkdir -p "$work/base"
export PYTHONDONTWRITEBYTECODE=1

failed=() okmods=()
while IFS= read -r line; do
  mod=${line%% *}
  case $mod in tests.*) ;; *) continue ;; esac
  case $line in "$mod exit=0 "*) okmods+=("$mod") ;; "$mod exit="*) failed+=("$mod") ;; esac
done < "$runlog"

base_exit() {  # base_exit tests.NAME: prints the module's exit at BASE, or "absent"
  local line
  line=$(grep -m1 "^$1 exit=" "$work/base.log" 2> /dev/null) || { echo absent; return; }
  line=${line#* exit=}; echo "${line%% *}"
}

if [ ${#failed[@]} -gt 0 ]; then
  git -C "$wt" archive "$base" | tar -x -C "$work/base"
  present=()
  for m in "${failed[@]}"; do
    [ -f "$work/base/tests/${m#tests.}.py" ] && present+=("$m")
  done
  if [ ${#present[@]} -gt 0 ]; then
    printf '%s\n' "${present[@]}" > "$work/base-modules.txt"
    "$runner" "$work/base" "$work/base-modules.txt" "$work/base.log" 3 > /dev/null 2>&1
  fi
fi

new=0 lines=()
for m in "${failed[@]+"${failed[@]}"}"; do
  "$runner" --alone "$wt" "$m" "$work/alone-$m.log" 3 > /dev/null 2>&1
  p=$(sed -n "s/^$m alone: \([0-9]*\) of 3 passed\$/\1/p" "$work/alone-$m.log" | tail -n 1)
  p=${p:-0}
  b=$(base_exit "$m")
  if [ "$p" -eq 3 ]; then v=NOISE
  elif [ "$b" != absent ] && [ "$b" != 0 ]; then v=INHERITED
  else v=NEW; new=$((new + 1)); fi
  lines+=("- $v $m alone $p of 3 base exit=$b output $runlog.out/$m.txt")
done

{
  echo "# Judged failures"
  echo
  echo "Worktree HEAD $(git -C "$wt" rev-parse --short HEAD), BASE $(git -C "$wt" rev-parse --short "$base"), from $runlog"
  echo
  echo "## Failed modules"
  echo
  if [ ${#lines[@]} -eq 0 ]; then echo "No failed modules."; else printf '%s\n' "${lines[@]}"; fi
  echo
  echo "## Skipped tests"
  echo
  skips=$(for m in "${failed[@]+"${failed[@]}"}" "${okmods[@]+"${okmods[@]}"}"; do
    f=$runlog.out/$m.txt
    [ -f "$f" ] || continue
    grep -oE "\.\.\. skipped (.*)\$" "$f" | sed -E "s/^\.\.\. skipped //; s/^'(.*)'\$/\\1/; s/^\"(.*)\"\$/\\1/" |
      sort | uniq -c | while read -r n reason; do echo "- $m: $n skipped, $reason"; done
  done)
  if [ -z "$skips" ]; then echo "No skipped tests."; else printf '%s\n' "$skips"; fi
} > "$out"

cat "$out"
[ "$new" -eq 0 ] || exit 1
exit 0
