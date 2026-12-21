#!/bin/bash
# gate.sh SUMMARY_FILE
# The full local gate: lint (if ruff is installed), then pytest on everything except the
# quarantine list, then each quarantined file alone and last. Writes counts, one FAIL line per
# failing test file, the wall time, and a final line starting DONE (gate_chain.sh waits on it).
# Exit code: 0 only when every step passed.
# Env: TESTS_DIR (default tests), QUARANTINE (default tests/quarantine.txt), PYTEST_ARGS,
#      GATE_LINT=0 skips the lint step.
#
# Why: the gate is the evidence. "It passes" from an agent is a claim; this file's counts and
# exit code are not. Load-sensitive tests run alone and last because on a previous project most of
# the 103 failed gates (about 118 gate-hours) came from one or two timing tests on a busy machine.
# PROJECT-SPECIFIC: add your own steps (type check, build, docs check) where marked.
set -u
sum=${1:?usage: gate.sh SUMMARY_FILE}
tests=${TESTS_DIR:-tests}
q=${QUARANTINE:-$tests/quarantine.txt}
start=$(date +%s)
rc=0
mkdir -p "$(dirname "$sum")"
: > "$sum"
echo "# Gate $(TZ="${KIT_TZ:-America/New_York}" date '+%F %-I:%M %p') at $(git rev-parse --short HEAD 2>/dev/null)" >> "$sum"
if [ "${GATE_LINT:-1}" = 1 ] && command -v ruff >/dev/null 2>&1; then
  if ruff check . > "$sum.lint" 2>&1; then echo "lint: ok" >> "$sum"; else echo "FAIL lint (see $sum.lint)" >> "$sum"; rc=1; fi
fi
# PROJECT-SPECIFIC: more steps here, each appending "FAIL <step>" to "$sum" and setting rc=1.
ignore=()
quarantined=()
if [ -f "$q" ]; then
  while IFS= read -r t; do
    case $t in ''|'#'*) continue ;; esac
    ignore+=(--ignore "$t"); quarantined+=("$t")
  done < "$q"
fi
python3 -m pytest "$tests" -q -rfE "${ignore[@]}" ${PYTEST_ARGS:-} > "$sum.main" 2>&1; r=$?
tail -n 1 "$sum.main" | sed 's/^=* *//; s/ *=*$//; s/^/main: /' >> "$sum"
grep -E '^(FAILED|ERROR) ' "$sum.main" | sed -E 's/^(FAILED|ERROR) ([^: ]+).*/FAIL \2/' | sort -u >> "$sum"
[ $r -eq 0 ] || [ $r -eq 5 ] || rc=1
for t in "${quarantined[@]}"; do
  python3 -m pytest "$t" -q ${PYTEST_ARGS:-} > "$sum.q" 2>&1; r=$?
  echo "quarantine $t: $(tail -n 1 "$sum.q" | sed 's/^=* *//; s/ *=*$//')" >> "$sum"
  [ $r -eq 0 ] || { echo "FAIL $t" >> "$sum"; rc=1; }
done
echo "wall $(( $(date +%s) - start ))s" >> "$sum"
echo "DONE exit=$rc" >> "$sum"
exit $rc
