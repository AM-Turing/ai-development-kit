#!/bin/bash
# test_tmp.sh sweep [ROOT]      Removes test-run folders whose run is gone; prints what it removed and
#                               what is left with its size. ROOT defaults to TEST_TMP_ROOT.
# test_tmp.sh --help
#
# Gives every test run its own short-named temp folder under one root, and removes it when the run
# ends. run_modules.sh and gate.sh source this file; they do nothing here until TEST_TMP_ROOT is set
# (an environment variable, or a line in run_modules.conf, or in tests/gate.conf for gate.sh).
#
# One run:
#   - The folder is ROOT/fct-XXXXXX, mode 700, with a marker file and a lock file held with flock by
#     the run and by every program it starts that keeps its open files. The run exports it as TMPDIR.
#     Its path is ROOT plus 11 characters: 22 for /srv/fc-tmp, so tests that add up to 82 characters
#     below TMPDIR still fit a socket path (107 bytes).
#   - A run started inside a run that has one uses that one and leaves it for the outer run to remove.
#   - When the run ends (passed, failed, INT or TERM) it stops its own children, then removes its
#     folder, folders without write permission included. The exit code never changes. One line on
#     stderr if anything stayed. A program a test left running that still holds the lock keeps the folder.
#   - The run sees INT and QUIT as this script was given them, with or without a folder.
#   - A run that is killed cannot clean up. The kernel drops the lock when the last program that holds it
#     ends, so the next run (or `test_tmp.sh sweep`) removes the folder then, and never while the run
#     goes on without the script that started it. A pid that was reused does not matter.
#   - A sweep can take a folder between its making and its locking. The owner checks after it has the
#     lock that the folder is still there, and makes another if not.
#   - Only folders with this name form, this marker and your user as owner are removed. A link is
#     never followed, another mount is never entered, and anything else in the root stays and is
#     named in one line.
# Needs flock, pgrep, find, du and stat. Needs no network.

# shellcheck disable=SC1090,SC2030,SC2031
tt_say() { echo "test_tmp: $*" >&2; }

# tt_root_ok ROOT: prints the plain reason and the fix, exit 1, when the root cannot be used.
tt_root_ok() {
  local r=$1
  case $r in /*) ;; *) tt_say "TEST_TMP_ROOT must be a full path starting with /, and it is '$r'."
                       tt_say "Fix: set TEST_TMP_ROOT=/srv/fc-tmp, or remove the line to use /tmp as before."; return 1 ;; esac
  if [ -L "$r" ]; then
    tt_say "$r is a link, and a test run never uses a link as its folder."
    tt_say "Fix: point TEST_TMP_ROOT at the real folder: TEST_TMP_ROOT=$(readlink -f "$r")"; return 1
  fi
  if [ ! -d "$r" ]; then
    tt_say "$r does not exist, so no test ran."
    tt_say "Fix: mkdir -m 700 $r   (the folder needs to be yours)"; return 1
  fi
  if [ ! -O "$r" ]; then
    tt_say "$r belongs to another user, so no test ran."
    tt_say "Fix: ask its owner to run: sudo chown $(id -un) $r   (or point TEST_TMP_ROOT at a folder you own)"; return 1
  fi
  if [ ! -w "$r" ] || [ ! -x "$r" ]; then
    tt_say "$r is not writable by you, so no test ran."
    tt_say "Fix: chmod u+rwx $r"; return 1
  fi
  return 0
}

# tt_conf_setting: prints TEST_TMP_ROOT from the first run_modules.conf found, empty when none.
tt_conf_setting() {
  local c here; here=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")
  for c in "${RUN_MODULES_CONF:-}" "$here/run_modules.conf" \
           "${XDG_CONFIG_HOME:-$HOME/.config}/ai-development-kit/run_modules.conf"; do
    if [ -n "$c" ] && [ -f "$c" ]; then ( TEST_TMP_ROOT=; . "$(readlink -f "$c")" > /dev/null 2>&1; printf '%s' "${TEST_TMP_ROOT:-}" ); return 0; fi
  done
}

# tt_is_run_dir DIR: our name form, our marker, a real folder (not a link), owned by us.
tt_is_run_dir() {
  local d=$1 base; base=$(basename "$d")
  [[ $base =~ ^fct-[A-Za-z0-9]{6}$ ]] && [ -d "$d" ] && [ ! -L "$d" ] && [ -O "$d" ] \
    && [ -f "$d/.fc-test-run" ] && [ ! -L "$d/.fc-test-run" ] && grep -qx 'forgecommand-kit test run folder' "$d/.fc-test-run" 2> /dev/null
}

# tt_remove DIR: removes one run folder. Exit 1 when something stayed.
tt_remove() {
  local d=$1
  # Make every folder inside writable first (find does not follow links, and -xdev stays on this mount).
  find "$d" -xdev -type d ! -perm -u+rwx -exec chmod u+rwx {} + 2> /dev/null
  rm -rf --one-file-system -- "$d" 2> /dev/null
  [ ! -e "$d" ] && [ ! -L "$d" ]
}

# tt_sweep ROOT [print]: removes folders whose run is gone. Sets TT_REMOVED, TT_LIVE, TT_STRANGERS, TT_STUCK.
tt_sweep() {
  local root=$1 d base rootdev
  TT_REMOVED=() TT_LIVE=() TT_STRANGERS=() TT_STUCK=()
  rootdev=$(stat -c %d "$root" 2> /dev/null)
  for d in "$root"/* "$root"/.[!.]*; do
    [ -e "$d" ] || [ -L "$d" ] || continue
    base=$(basename "$d")
    if ! tt_is_run_dir "$d"; then
      # Our name form without a marker may be one being made this second; it is a stranger either way.
      TT_STRANGERS+=("$base"); continue
    fi
    if [ "$(stat -c %d "$d" 2> /dev/null)" != "$rootdev" ]; then TT_STRANGERS+=("$base"); continue; fi
    if [ ! -f "$d/.lock" ] || [ -L "$d/.lock" ]; then
      # Marker but no lock: its owner is making it right now, or died in the first instant. Old ones go.
      if [ -n "$(find "$d" -maxdepth 0 -mmin +10 2> /dev/null)" ]; then
        tt_remove "$d" && TT_REMOVED+=("$base") || TT_STUCK+=("$base")
      else
        TT_LIVE+=("$base")
      fi
      continue
    fi
    # A run holds this lock for as long as it lives; the kernel drops it when the run dies.
    { exec 8< "$d/.lock"; } 2> /dev/null || { TT_LIVE+=("$base"); continue; }
    if flock -n 8; then
      tt_remove "$d" && TT_REMOVED+=("$base") || TT_STUCK+=("$base")
    else
      TT_LIVE+=("$base")
    fi
    exec 8<&-
  done
}

tt_report_quiet() {  # one line on stderr when a start-of-run sweep removed or could not remove something
  [ ${#TT_REMOVED[@]} -gt 0 ] && tt_say "removed ${#TT_REMOVED[@]} old test folder(s) left by runs that were killed."
  [ ${#TT_STUCK[@]} -gt 0 ] && tt_say "could not remove ${TT_STUCK[*]} in $TEST_TMP_ROOT; look inside and delete it yourself."
  return 0
}

# tt_make ROOT: makes and locks a run folder; sets TT_DIR. Retries when a sweeper took the new folder first.
tt_make() {
  local root=$1 d i=0
  while [ $i -lt 5 ]; do
    i=$((i + 1))
    d=$(mktemp -d "$root/fct-XXXXXX") || return 1
    chmod 700 "$d"
    echo 'forgecommand-kit test run folder' > "$d/.fc-test-run"
    exec 9> "$d/.lock"
    # A sweep that got in before our lock has deleted the file: then the lock is on a file no path names.
    if flock -n 9 && [ "$d/.lock" -ef "/proc/$$/fd/9" ]; then TT_DIR=$d; return 0; fi
    exec 9>&-
  done
  return 1
}

tt_descendants() { local p; for p in $(pgrep -P "$1" 2> /dev/null); do echo "$p"; tt_descendants "$p"; done; }

# tt_run_pids PID: PID, its tree, and every program that was started with this run's folder in its environment.
# After Ctrl-C the programs in the middle of the tree can be gone already, and a test below them is then in no tree.
tt_run_pids() {
  echo "$1"; tt_descendants "$1"
  grep -lzxF "FC_TEST_TMP_RUN=$TT_DIR" /proc/[0-9]*/environ 2> /dev/null | cut -d/ -f3
}

tt_stop_run() {  # tt_stop_run PID: TERM the whole run, wait up to 10 s, then KILL what is left
  local pids=' ' i=0 p alive
  while [ $i -lt 20 ]; do
    for p in $(tt_run_pids "$1"); do
      case $pids in *" $p "*) ;; *) pids="$pids$p "; kill -TERM "$p" 2> /dev/null ;; esac
    done
    alive=; for p in $pids; do kill -0 "$p" 2> /dev/null && alive=1; done
    [ -z "$alive" ] && return 0
    sleep 0.5; i=$((i + 1))
  done
  # shellcheck disable=SC2086
  kill -KILL $pids 2> /dev/null
  return 0
}

tt_finish() {  # removes this run's folder unless a program of the run still holds the lock; one stderr line if it stayed
  [ -n "${TT_DIR:-}" ] || return 0
  exec 9>&-
  if { exec 8< "$TT_DIR/.lock"; } 2> /dev/null && ! flock -w 5 8; then
    tt_say "kept $TT_DIR: a program a test started is still running. When it ends, the next run removes the folder, or: test_tmp.sh sweep $(dirname "$TT_DIR")"
  elif ! tt_remove "$TT_DIR"; then
    tt_say "could not remove all of $TT_DIR; look inside and delete it yourself."
  fi
  exec 8<&-
}

# tt_wrap SCRIPT ARGS...: with TEST_TMP_ROOT unset, returns at once and nothing changes. With it set,
# makes the run folder (or joins the one this run already has), runs SCRIPT again as a child with
# TMPDIR pointing there, cleans up, and exits with the child's exit code. Never returns when it wraps.
tt_wrap() {
  [ -n "${TEST_TMP_ROOT:-}" ] || return 0
  if [ -n "${FC_TEST_TMP_RUN:-}" ] && tt_is_run_dir "$FC_TEST_TMP_RUN" && [ "${TMPDIR:-}" = "$FC_TEST_TMP_RUN" ]; then
    # Joined only while the outer run is alive: a dead run's lock is free.
    if { exec 8< "$FC_TEST_TMP_RUN/.lock"; } 2> /dev/null; then
      if ! flock -n 8; then exec 8<&-; return 0; fi
      exec 8<&-
    fi
  fi
  tt_root_ok "$TEST_TMP_ROOT" || exit 2
  tt_sweep "$TEST_TMP_ROOT"; tt_report_quiet
  tt_make "$TEST_TMP_ROOT" || { tt_say "could not make a folder in $TEST_TMP_ROOT. Fix: ls -ld $TEST_TMP_ROOT, then chmod u+rwx $TEST_TMP_ROOT"; exit 2; }
  local child sig=0
  trap 'sig=130' INT
  trap 'sig=143' TERM
  # bash starts a background child with INT and QUIT ignored. "trap -" gives back what this script was given,
  # which is "ignored" when it was started that way.
  # The child keeps fd 9, so the lock is held for as long as the run lives, also when this script is killed.
  (
    trap - INT QUIT
    export FC_TEST_TMP_RUN=$TT_DIR TMPDIR=$TT_DIR
    exec "$@"
  ) &
  child=$!
  local rc
  while :; do
    wait "$child"; rc=$?
    [ "$sig" -ne 0 ] && break
    kill -0 "$child" 2> /dev/null || break
  done
  if [ "$sig" -ne 0 ]; then tt_stop_run "$child"; wait "$child" 2> /dev/null; rc=$sig; fi
  trap - INT TERM
  tt_finish
  exit "$rc"
}

tt_main() {
  case ${1:-} in
    sweep)
      local root=${2:-${TEST_TMP_ROOT:-$(tt_conf_setting)}} n
      [ -n "$root" ] || { tt_say "no folder to sweep. Fix: test_tmp.sh sweep /srv/fc-tmp   (or set TEST_TMP_ROOT)"; exit 2; }
      tt_root_ok "$root" || exit 2
      tt_sweep "$root"
      echo "removed ${#TT_REMOVED[@]}${TT_REMOVED[*]:+: ${TT_REMOVED[*]}}"
      [ ${#TT_LIVE[@]} -gt 0 ] && echo "in use by a live run, kept: ${TT_LIVE[*]}"
      [ ${#TT_STUCK[@]} -gt 0 ] && echo "could not remove: ${TT_STUCK[*]}"
      [ ${#TT_STRANGERS[@]} -gt 0 ] && echo "not made by a test run, left alone: ${TT_STRANGERS[*]}"
      n=$(du -sh -x -- "$root" 2> /dev/null | cut -f1)
      echo "left in $root: ${n:-0} in $(find "$root" -mindepth 1 -maxdepth 1 2> /dev/null | wc -l) item(s)" ;;
    ''|-h|--help) sed -n '2,/^# Needs flock/p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//' ;;
    *) tt_say "unknown command '$1'. Usage: test_tmp.sh sweep [ROOT]"; exit 2 ;;
  esac
}

[ "${BASH_SOURCE[0]}" = "$0" ] && tt_main "$@"
