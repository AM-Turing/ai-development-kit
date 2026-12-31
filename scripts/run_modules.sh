#!/bin/bash
# run_modules.sh WORKTREE MODULES_FILE LOG [AT_A_TIME]
# run_modules.sh --alone WORKTREE MODULE LOG [K]
#
# Runs unittest modules with the memory caps, so no brief has to repeat them.
#
# Run mode. MODULES_FILE has one module per line (test_x or tests.test_x; # starts a comment).
# Each module runs as `python3 -m unittest tests.MODULE -v` from WORKTREE with PYTHONPATH=SRC_DIR
# (default src), AT_A_TIME at once (default 3).
#   - Most modules: `prlimit --as=4294967296 timeout 1800 python3 ...`.
#   - A module runs in the memory scope when its name ends in _browser, it is in the memory-scope file, or its test file contains CHROMIUM, real_browser or _browser.
#     The scope is `systemd-run --user --scope -p MemoryMax=4G` with `timeout 1800` and no prlimit
#     (an address cap breaks browsers and big caches; a memory scope does not).
# LOG gets one line per module:  tests.MODULE exit=N Ns <last line of unittest output>
# and one closing line:          N modules, P passed, F failed, S skipped exit=E
# E is 0 only when every module passed. Each module's whole output is in LOG.out/tests.MODULE.txt.
# check_close.sh reads this log as it is.
#
# Alone mode reruns one module K times (default 3), to tell noise from a real failure. LOG gets one
# line per run and a last line:  tests.MODULE alone: P of K passed   (exit 0 only when P is K).
#
# Settings that differ per machine live in a settings file, never in this script. The first file
# found wins, in this order:
#   1. the file RUN_MODULES_CONF names
#   2. run_modules.conf beside this script
#   3. ${XDG_CONFIG_HOME:-$HOME/.config}/ai-development-kit/run_modules.conf
# It is bash, two names:
#   TEST_GUARD=/path/to/folder       folder put first on PYTHONPATH, to keep tests off local services
#   MEMORY_SCOPE_FILE=/path/to/list  modules (one per line) that need the memory-scope cap
# A relative MEMORY_SCOPE_FILE is read from the folder of the real settings file (a symlink is
# followed first). An environment variable of the same name beats the file.
# If no settings file is found and neither variable is set, the script refuses (exit 2) and runs
# nothing: without them, tests reach local services and big modules hit the address cap. Tell the
# coordinator. A machine with no guard can set RUN_MODULES_NO_SETTINGS=1 to run anyway.
# Also: SRC_DIR (default src).
#
# A stray .git above the temp folder: some sandboxes make an empty .git in /tmp for the length of one
# command, and the product refuses any folder under a .git. Before each module the script looks for a
# .git in the temp folder (${TMPDIR:-/tmp}) and every folder above it. If one is there it waits, checking
# every 2 seconds, up to TMPGIT_WAIT seconds (default 600; 0 means do not wait), and prints one plain
# line on stderr. On timeout the module starts anyway. A module that started while a .git was there, or
# during whose run one appeared (one check a second for the whole run), gets " tmpgit" at the end of its
# LOG line. Counts, exit codes and pass or fail never change. The script never makes or removes a .git.
#
# A temp folder of its own: with TEST_TMP_ROOT set (a third name in the settings file, or an
# environment variable, which wins), each run makes ROOT/fct-XXXXXX (mode 700), sets TMPDIR to it for
# every test, and removes it when the run ends, however it ends (INT and TERM included). A run
# that was killed leaves its folder; the next run removes it once nothing from the killed run holds it.
# The exit code never changes. A run inside a run that has a folder uses that one. Not set: nothing
# changes. A root that is missing, a link, not yours or not writable stops the run before any test with
# the command that fixes it.
# `test_tmp.sh sweep` removes dead runs' folders by hand and says what is left. See test_tmp.sh.
#
# This script never wraps itself in prlimit and never reads from a stream. Needs no network.
# Exit: 0 all passed, 1 some failed, 2 bad arguments or a missing tool.
set -u
# A non-interactive shell that starts this script with & makes it ignore Ctrl-C (SIGINT, SIGQUIT), and every
# test below inherits that. bash cannot undo it with trap, so start again once with the normal ones: same pid.
# SIGHUP stays as it is (nohup sets it on purpose). An env older than coreutils 8.31 has no --default-signal.
if [ -z "${KIT_SIG_FIXED:-}" ] && [ -r "/proc/$$/status" ]; then
  _ign=$(sed -n 's/^SigIgn:[[:space:]]*//p' "/proc/$$/status")
  if [ $(( 0x${_ign:-0} & 6 )) -ne 0 ]; then
    if env --default-signal=INT,QUIT true 2> /dev/null; then KIT_SIG_FIXED=1 exec env --default-signal=INT,QUIT bash "$0" "$@"; fi
    echo "note: this env cannot reset Ctrl-C (no --default-signal), so tests keep ignoring it; continuing." >&2
  fi
fi
unset KIT_SIG_FIXED _ign
orig=("$@")
if [ -f "$(dirname "$(readlink -f "$0")")/test_tmp.sh" ]; then . "$(dirname "$(readlink -f "$0")")/test_tmp.sh"
else  # a copy of this script alone: fine until TEST_TMP_ROOT is set
  tt_wrap() { [ -z "${TEST_TMP_ROOT:-}" ] || { echo "run_modules.sh: TEST_TMP_ROOT is set, and test_tmp.sh is not beside this script. Fix: copy test_tmp.sh into $(dirname "$0")" >&2; exit 2; }; }
fi

usage() { sed -n '2,/^set -u/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; }

load_settings() {
  local env_guard=${TEST_GUARD-} env_mem=${MEMORY_SCOPE_FILE-}
  local have_guard=${TEST_GUARD+x} have_mem=${MEMORY_SCOPE_FILE+x}
  local env_root=${TEST_TMP_ROOT-} have_root=${TEST_TMP_ROOT+x}
  local conf='' c
  for c in "${RUN_MODULES_CONF:-}" "$(dirname "$0")/run_modules.conf" \
           "${XDG_CONFIG_HOME:-$HOME/.config}/ai-development-kit/run_modules.conf"; do
    [ -n "$c" ] && [ -f "$c" ] && { conf=$(readlink -f "$c"); break; }
  done
  TEST_GUARD= MEMORY_SCOPE_FILE= TEST_TMP_ROOT=
  if [ -n "$conf" ]; then
    . "$conf"
    case $MEMORY_SCOPE_FILE in ''|/*) ;; *) MEMORY_SCOPE_FILE=$(dirname "$conf")/$MEMORY_SCOPE_FILE ;; esac
  elif [ -z "$have_guard$have_mem" ] && [ -z "${RUN_MODULES_NO_SETTINGS:-}" ]; then
    local here; here=$(dirname "$(readlink -f "$0")")
    local user=${XDG_CONFIG_HOME:-$HOME/.config}/ai-development-kit
    {
      echo "run_modules.sh: no settings file found, so nothing ran."
      echo "Without one, tests can reach local services and big modules hit the address cap."
      echo "I looked in these three places:"
      echo "  1. the file RUN_MODULES_CONF names (not set or not a file)"
      echo "  2. $here/run_modules.conf"
      echo "  3. $user/run_modules.conf"
      echo "Tell the coordinator. To set up this machine, copy the example to the per-user place:"
      echo "  mkdir -p $user && cp $here/run_modules.conf.example $user/run_modules.conf"
      echo "Then edit the copied file: the example is all comments, so a plain copy gives no guard."
      echo "A machine with no test guard can run anyway with RUN_MODULES_NO_SETTINGS=1."
    } >&2
    exit 2
  fi
  [ -n "$have_guard" ] && TEST_GUARD=$env_guard
  [ -n "$have_mem" ] && MEMORY_SCOPE_FILE=$env_mem
  [ -n "$have_root" ] && TEST_TMP_ROOT=$env_root
  SRC_DIR=${SRC_DIR:-src}
  export TEST_GUARD MEMORY_SCOPE_FILE SRC_DIR TEST_TMP_ROOT
}

norm() { local m=${1#tests.}; echo "tests.$m"; }

in_memory_scope() {  # in_memory_scope tests.NAME
  [ -n "$MEMORY_SCOPE_FILE" ] && [ -f "$MEMORY_SCOPE_FILE" ] || return 1
  local line
  while IFS= read -r line; do
    line=${line%%#*}; line=${line//[[:space:]]/}
    [ -n "$line" ] && [ "$(norm "$line")" = "$1" ] && return 0
  done < "$MEMORY_SCOPE_FILE"
  return 1
}

needs_scope() {  # needs_scope WORKTREE tests.NAME
  local file=$1/tests/${2#tests.}.py
  [[ $2 == *_browser ]] && return 0
  in_memory_scope "$2" && return 0
  [ -f "$file" ] && grep -qE 'CHROMIUM|real_browser|_browser' "$file"
}

stray_git() {  # prints the first .git found in the temp folder or above it; exit 1 when none
  local d
  d=$(readlink -f "${TMPDIR:-/tmp}" 2> /dev/null) || d=${TMPDIR:-/tmp}
  while :; do
    # Only an empty folder named .git is stray (a sandbox makes those); a .git file or a folder with anything in it is real.
    if [ -d "${d%/}/.git" ] && [ ! -L "${d%/}/.git" ] && [ -z "$(ls -A "${d%/}/.git" 2> /dev/null)" ]; then echo "${d%/}/.git"; return 0; fi
    [ "$d" = / ] && return 1
    d=$(dirname "$d")
  done
}

tmpgit_wait() {  # waits out a stray .git; says so once per run
  local max=${TMPGIT_WAIT:-600} waited=0 found
  case $max in ''|*[!0-9]*) max=600 ;; esac
  [ -e "$TMPGIT_SAID.waited" ] && return 0  # one timed-out wait per run is enough
  found=$(stray_git) || return 0
  while [ "$waited" -lt "$max" ]; do
    if mkdir "$TMPGIT_SAID" 2> /dev/null; then
      echo "run_modules.sh: another program (for example a sandbox) made $found. Waiting for it to go away, up to $max seconds." >&2
    fi
    sleep 2; waited=$((waited + 2))
    stray_git > /dev/null || return 0
  done
  : > "$TMPGIT_SAID.waited"
}

tmpgit_poll() {  # one check a second for the whole run; writes the time of each sighting
  while :; do
    stray_git > /dev/null && date +%s.%N >> "$TMPGIT_SEEN"
    sleep 1
  done
}

tmpgit_start() {  # tmpgit_start OUTDIR: sets the sighting files and starts the poller
  TMPGIT_SAID=$1/.tmpgit.said TMPGIT_SEEN=$1/.tmpgit.seen
  rm -rf "$TMPGIT_SAID" "$TMPGIT_SAID.waited" "$TMPGIT_SEEN"
  export TMPGIT_SAID TMPGIT_SEEN
  tmpgit_poll 9>&- &  # 9 is the lock of the run's temp folder (test_tmp.sh): a poller must not keep it
  TMPGIT_POLLER=$!
  trap 'kill "$TMPGIT_POLLER" 2> /dev/null' EXIT
}

# run_one WORKTREE tests.NAME OUTFILE: prints "exit=N Ns SUMMARY"; the whole output goes to OUTFILE.
run_one() {
  local wt=$1 mod=$2 out=$3 pp=$SRC_DIR rc start end fs fe mark=''
  [ -n "$TEST_GUARD" ] && pp=$TEST_GUARD:$SRC_DIR
  tmpgit_wait
  stray_git > /dev/null && mark=' tmpgit'
  start=$(date +%s) fs=$(date +%s.%N)
  if needs_scope "$wt" "$mod"; then
    (cd "$wt" && PYTHONPATH=$pp systemd-run --user --scope -p MemoryMax=4G --quiet -- \
      timeout 1800 python3 -m unittest "$mod" -v) > "$out" 2>&1 < /dev/null
  else
    (cd "$wt" && PYTHONPATH=$pp prlimit --as=4294967296 \
      timeout 1800 python3 -m unittest "$mod" -v) > "$out" 2>&1 < /dev/null
  fi
  rc=$?
  end=$(date +%s) fe=$(date +%s.%N)
  if [ -z "$mark" ] && [ -f "$TMPGIT_SEEN" ] \
     && awk -v s="$fs" -v e="$fe" '$1 >= s && $1 <= e {f = 1} END {exit !f}' "$TMPGIT_SEEN"; then
    mark=' tmpgit'
  fi
  echo "exit=$rc $(( end - start ))s $(grep -v '^[[:space:]]*$' "$out" | tail -n 1)$mark"
}

need_tools() {
  local t
  for t in prlimit systemd-run timeout python3; do
    command -v "$t" > /dev/null 2>&1 || { echo "run_modules.sh: $t is not installed" >&2; exit 2; }
  done
}

case ${1:-} in
  -h|--help) usage; exit 0 ;;
  --one)  # internal: run one module, write its log line to LINEFILE
    shift; load_settings
    wt=$1 mod=$2 outdir=$3
    : "${TMPGIT_SAID:=$outdir/.tmpgit.said}"
    line=$(run_one "$wt" "$mod" "$outdir/$mod.txt")
    echo "$mod $line" > "$outdir/$mod.line"
    exit 0 ;;
  --alone)
    shift
    [ $# -ge 3 ] || { usage >&2; exit 2; }
    wt=$1 mod=$(norm "$2") log=$3 k=${4:-3}
    [ -d "$wt" ] || { echo "run_modules.sh: no such folder: $wt" >&2; exit 2; }
    need_tools; load_settings; tt_wrap bash "$0" "${orig[@]}"
    outdir=$log.out; mkdir -p "$outdir"; : > "$log"
    tmpgit_start "$outdir"
    passed=0 i=1
    while [ "$i" -le "$k" ]; do
      line=$(run_one "$wt" "$mod" "$outdir/$mod.alone$i.txt")
      echo "$mod run $i $line" >> "$log"
      case $line in exit=0\ *) passed=$((passed + 1)) ;; esac
      i=$((i + 1))
    done
    echo "$mod alone: $passed of $k passed" | tee -a "$log"
    [ "$passed" -eq "$k" ]; exit $? ;;
esac

[ $# -ge 3 ] || { usage >&2; exit 2; }
wt=$1 list=$2 log=$3 par=${4:-3}
[ -d "$wt" ] || { echo "run_modules.sh: no such folder: $wt" >&2; exit 2; }
[ -f "$list" ] || { echo "run_modules.sh: no such file: $list" >&2; exit 2; }
case $par in ''|*[!0-9]*|0) echo "run_modules.sh: AT_A_TIME must be a number above 0" >&2; exit 2 ;; esac
need_tools; load_settings; tt_wrap bash "$0" "${orig[@]}"

mods=()
while IFS= read -r line; do
  line=${line%%#*}; line=${line//[[:space:]]/}
  [ -n "$line" ] && mods+=("$(norm "$line")")
done < "$list"
[ ${#mods[@]} -gt 0 ] || { echo "run_modules.sh: $list names no modules" >&2; exit 2; }

self=$(readlink -f "$0")
wt=$(readlink -f "$wt"); outdir=$log.out
rm -rf "$outdir"; mkdir -p "$outdir"; : > "$log"
tmpgit_start "$outdir"
printf '%s\n' "${mods[@]}" | xargs -P "$par" -I{} "$self" --one "$wt" {} "$outdir" > /dev/null || true

passed=0 failed=0 skipped=0
for m in "${mods[@]}"; do
  if [ -f "$outdir/$m.line" ]; then
    line=$(cat "$outdir/$m.line")
  else
    line="$m exit=255 0s no result (the runner died)"
  fi
  echo "$line" >> "$log"
  case $line in
    "$m exit=0 "*) passed=$((passed + 1)) ;;
    *) failed=$((failed + 1)) ;;
  esac
  n=$(grep -oE 'skipped=[0-9]+' "$outdir/$m.txt" 2> /dev/null | tail -n 1 | cut -d= -f2)
  skipped=$((skipped + ${n:-0}))
done
code=0; [ "$failed" -eq 0 ] || code=1
echo "${#mods[@]} modules, $passed passed, $failed failed, $skipped skipped exit=$code" | tee -a "$log"
exit $code
