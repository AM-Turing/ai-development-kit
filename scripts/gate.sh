#!/bin/bash
# gate.sh SUMMARY_FILE
# The full local gate: lint, then the test suite, then each quarantined test file alone and last.
# Writes counts, one FAIL line per failing test file, the wall time, and a final line starting
# DONE (gate_chain.sh waits on it). Exit code: 0 only when every step passed.
#
# Settings come from tests/gate.conf (owned by the project, never overwritten by the kit), or from
# the environment. Defaults suit a new pytest project:
#   GATE_RUNNER      pytest | unittest | custom          (default pytest)
#   GATE_TEST_CMD    the whole test command, for GATE_RUNNER=custom (an existing project's own gate)
#   GATE_FAIL_REGEX  custom only: an extended regex whose first group names a failing test module
#                    or file in the runner's output, for failures that are not unittest FAIL/ERROR
#                    lines (a timeout, a crash). Bare names become tests/NAME.py.
#   GATE_SUMMARY_REGEX custom only: the summary's "main:" line shows the last output line matching
#                    it (default: the last line)
#   GATE_LINT_CMD    lint command; empty skips lint     (default: ruff check . without the kit's
#                    own scripts, when ruff is installed)
#   GATE_PYTHONPATH  added to PYTHONPATH                 (default: src when a src/ folder exists)
#   TESTS_DIR (default tests), QUARANTINE (default tests/quarantine.txt), PYTEST_ARGS, GATE_CONF,
#   GATE_LINT=0 skips the lint step.
#   gate_extra       a bash function in gate.conf for project steps; non-zero exit fails the gate
#   TEST_TMP_ROOT    a folder (for example /srv/fc-tmp) in which the gate makes one temp folder of its own,
#                    sets it as TMPDIR for every step and removes it when the gate ends, however it ends.
#                    The exit code does not change. Not set: the gate uses TMPDIR as before. See test_tmp.sh.
#
# Why: the gate is the evidence: its counts and exit code are facts, "it passes" is a claim. Load-sensitive tests run alone and last so a busy machine does not fail the gate.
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
sum=${1:?usage: gate.sh SUMMARY_FILE}
conf=${GATE_CONF:-${TESTS_DIR:-tests}/gate.conf}
# A typo in gate.conf (an unclosed quote) would silently drop every setting after it, so check first.
if [ -f "$conf" ] && ! conf_err=$(bash -n "$conf" 2>&1); then
  mkdir -p "$(dirname "$sum")"
  printf 'FAIL %s is not valid bash, so no setting in it was used:\n%s\nDONE exit=1\n' "$conf" "$conf_err" > "$sum"
  exit 1
fi
# shellcheck disable=SC1090
env_root=${TEST_TMP_ROOT-} have_root=${TEST_TMP_ROOT+x}
[ -f "$conf" ] && . "$conf"
# TEST_TMP_ROOT: a temp folder of its own for this run, removed when it ends (see test_tmp.sh). The
# environment wins over gate.conf, which wins over run_modules.conf. Not set anywhere: nothing changes.
# shellcheck disable=SC1091
if [ -f "$(dirname "$(readlink -f "$0")")/test_tmp.sh" ]; then . "$(dirname "$(readlink -f "$0")")/test_tmp.sh"
else  # a copy of this script alone: fine until TEST_TMP_ROOT is set
  tt_conf_setting() { :; }
  tt_wrap() { [ -z "${TEST_TMP_ROOT:-}" ] || { echo "gate.sh: TEST_TMP_ROOT is set, and test_tmp.sh is not beside this script. Fix: copy test_tmp.sh into $(dirname "$0")" >&2; exit 2; }; }
fi
[ -n "$have_root" ] && TEST_TMP_ROOT=$env_root
[ -n "${TEST_TMP_ROOT+x}" ] || TEST_TMP_ROOT=$(tt_conf_setting)
tt_wrap bash "$0" "$@"
tests=${TESTS_DIR:-tests}
q=${QUARANTINE:-$tests/quarantine.txt}
runner=${GATE_RUNNER:-pytest}
if [ -z "${GATE_PYTHONPATH+x}" ]; then [ -d src ] && GATE_PYTHONPATH=src || GATE_PYTHONPATH=; fi
if [ -n "$GATE_PYTHONPATH" ]; then  # made absolute, so a test that changes directory still imports
  abs=; IFS=: read -r -a parts <<< "$GATE_PYTHONPATH"
  for p in "${parts[@]}"; do abs="${abs:+$abs:}$(realpath -m -- "$p")"; done
  export PYTHONPATH="$abs${PYTHONPATH:+:$PYTHONPATH}"
fi
if [ -z "${GATE_LINT_CMD+x}" ]; then
  GATE_LINT_CMD=
  if command -v ruff >/dev/null 2>&1; then
    # The kit's own scripts are not the project's code: the project's lint rules do not apply to them.
    kit_rel=$(realpath --relative-to=. "$(cd "$(dirname "$0")" && pwd)")
    kit_files=$(cd "$(dirname "$0")" && ls -- *.py 2>/dev/null | sed "s|^|$kit_rel/|" | paste -sd, -)
    GATE_LINT_CMD="ruff check .${kit_files:+ --extend-exclude $kit_files}"
  fi
fi
start=$(date +%s)
rc=0
mkdir -p "$(dirname "$sum")"
: > "$sum"
echo "# Gate $(TZ="${KIT_TZ:-America/New_York}" date '+%F %-I:%M %p') at $(git rev-parse --short HEAD 2>/dev/null) runner=$runner" >> "$sum"

if [ "${GATE_LINT:-1}" = 1 ] && [ -n "$GATE_LINT_CMD" ]; then
  if bash -c "$GATE_LINT_CMD" > "$sum.lint" 2>&1; then echo "lint: ok" >> "$sum"; else echo "FAIL lint (see $sum.lint)" >> "$sum"; rc=1; fi
fi
# Project-specific steps (type check, build, docs check) go in a gate_extra function in gate.conf,
# never in this file: the kit replaces tools/ on --update-tools.
if declare -F gate_extra >/dev/null; then
  if gate_extra > "$sum.extra" 2>&1; then echo "extra steps: ok" >> "$sum"; else echo "FAIL extra steps (see $sum.extra)" >> "$sum"; rc=1; fi
fi

quarantined=()
if [ -f "$q" ]; then
  while IFS= read -r t; do
    case $t in ''|'#'*) continue ;; esac
    quarantined+=("$t")
  done < "$q"
fi
is_quarantined(){ local t; for t in "${quarantined[@]}"; do [ "$t" = "$1" ] && return 0; done; return 1; }

# Module names from GATE_FAIL_REGEX's first group, as tests/NAME.py unless already a path.
regex_fails(){
  [ -n "${GATE_FAIL_REGEX:-}" ] || return 0
  python3 -c 'import os, re, sys
pattern = re.compile(os.environ["GATE_FAIL_REGEX"], re.M)
text = open(sys.argv[1], errors="replace").read()
print("\n".join(sorted({m.group(1) for m in pattern.finditer(text) if m.group(1)})))' "$1" |
    while read -r name; do
      [ -n "$name" ] || continue
      case $name in */*|*.py) echo "$name" ;; *) echo "$tests/$name.py" ;; esac
    done
}

# unittest names a failing test "test_x (pkg.test_mod.Class.test_x)", or "test_mod
# (unittest.loader._FailedTest.test_mod)" when the module did not import. Both become tests/test_mod.py.
unittest_fails(){
  sed -nE 's/^(FAIL|ERROR): ([^ ]+) \(([^)]*)\).*/\2 \3/p' "$1" | while read -r name where; do
    case $where in
      *_FailedTest*) mod=$name ;;
      *) mod=$(printf '%s\n' "$where" | tr '.' '\n' | grep -m1 '^test') ;;
    esac
    [ -n "$mod" ] && echo "$tests/$mod.py"
  done | sort -u
}

main_fails=()
case $runner in
  pytest)
    ignore=(); for t in "${quarantined[@]}"; do ignore+=(--ignore "$t"); done
    python3 -m pytest "$tests" -q -rfE "${ignore[@]}" ${PYTEST_ARGS:-} > "$sum.main" 2>&1; r=$?
    tail -n 1 "$sum.main" | sed 's/^=* *//; s/ *=*$//; s/^/main: /' >> "$sum"
    mapfile -t main_fails < <(grep -E '^(FAILED|ERROR) ' "$sum.main" | sed -E 's/^(FAILED|ERROR) ([^: ]+).*/\2/' | sort -u)
    [ $r -eq 0 ] || [ $r -eq 5 ] || [ ${#main_fails[@]} -gt 0 ] || main_fails=("pytest-exit-$r") ;;
  unittest)
    # discover cannot leave files out, so quarantined files run here too; a failure in one of them
    # counts only if it also fails when run alone below.
    python3 -m unittest discover -s "$tests" > "$sum.main" 2>&1; r=$?
    # the last "Ran N tests" line is the suite's own; earlier ones can come from tests that run unittest themselves
    echo "main: $(grep -E '^Ran [0-9]+ tests?' "$sum.main" | tail -n 1) $(tail -n 1 "$sum.main")" >> "$sum"
    mapfile -t main_fails < <(unittest_fails "$sum.main")
    [ $r -eq 0 ] || [ ${#main_fails[@]} -gt 0 ] || main_fails=("unittest-exit-$r") ;;
  custom)
    [ -n "${GATE_TEST_CMD:-}" ] || { echo "FAIL GATE_RUNNER=custom needs GATE_TEST_CMD" >> "$sum"; echo "DONE exit=1" >> "$sum"; exit 1; }
    bash -c "$GATE_TEST_CMD" > "$sum.main" 2>&1; r=$?
    if [ -n "${GATE_SUMMARY_REGEX:-}" ]; then
      last=$(grep -E -- "$GATE_SUMMARY_REGEX" "$sum.main" | tail -n 1)
    else
      last=$(tail -n 1 "$sum.main")
    fi
    echo "main: exit $r; $(printf '%s' "$last" | cut -c1-200)" >> "$sum"
    export GATE_FAIL_REGEX="${GATE_FAIL_REGEX:-}"
    mapfile -t main_fails < <({ unittest_fails "$sum.main"; regex_fails "$sum.main"; } | sort -u)
    [ $r -eq 0 ] || [ ${#main_fails[@]} -gt 0 ] || main_fails=("custom-exit-$r") ;;
  *) echo "FAIL unknown GATE_RUNNER=$runner (use pytest, unittest or custom)" >> "$sum"; echo "DONE exit=1" >> "$sum"; exit 1 ;;
esac

# A package missing from the environment fails every test that imports it, which looks like a
# broken codebase. Name each one, so the fix (install it) is obvious before anyone reads code.
grep -ohE "No module named '[^']+'" "$sum.main" 2>/dev/null | sed -E "s/No module named '([^'.]+).*/\1/" | sort | uniq -c | sort -rn |
  while read -r n mod; do
    echo "HINT $n failure(s) say package '$mod' is missing: install it in this environment, or if it is this project's own code, check GATE_PYTHONPATH in tests/gate.conf" >> "$sum"
  done

for t in "${quarantined[@]}"; do
  if [ "$runner" = pytest ]; then
    python3 -m pytest "$t" -q ${PYTEST_ARGS:-} > "$sum.q" 2>&1; r=$?
  else
    # run exactly as discovery runs it, from the project root, so imports resolve the same way
    python3 -m unittest discover -s "$tests" -p "$(basename "$t")" > "$sum.q" 2>&1; r=$?
  fi
  echo "quarantine $t: $(tail -n 1 "$sum.q" | sed 's/^=* *//; s/ *=*$//')" >> "$sum"
  [ $r -eq 0 ] || { echo "FAIL $t" >> "$sum"; rc=1; }
done
for f in "${main_fails[@]}"; do
  is_quarantined "$f" && continue
  echo "FAIL $f" >> "$sum"; rc=1
done
echo "wall $(( $(date +%s) - start ))s" >> "$sum"
echo "DONE exit=$rc" >> "$sum"
exit $rc
