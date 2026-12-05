#!/usr/bin/env bash
# Prod write lock: one session at a time may change prod (deploys, migrations, data fixes, backfills).
#
# Why: on 2026-11-26 one session's `fab deploy` recreated the containers 13 s after another session
# started a data backfill in the backend container, killing it mid-run. The deploy's guard only looks
# for manage.py commands already running, so two sessions starting together both pass it.
#
# The lock is a directory (mkdir is atomic) holding an `info` file: holder, command, start time, host
# and a token, and a `heartbeat` file (epoch seconds). Only the token's owner releases it.
#
#   prod-lock.sh acquire <holder> <command...>   take it; prints the token (exit 3 + holder if held)
#   prod-lock.sh release <token>                 release it (exit 4 if another holder has it)
#   prod-lock.sh status                          "free", or "HELD", the info and the heartbeat's age
#   prod-lock.sh heartbeat <token>               refresh the heartbeat (exit 4 if <token> no longer holds it)
#   prod-lock.sh keepalive <token> <pid>         heartbeat every PROD_LOCK_HEARTBEAT_SEC while <pid> lives
#   prod-lock.sh run <holder> -- <cmd...>        take it, run cmd (stdin passes through), heartbeat while
#                                                it runs, release on exit
#   prod-lock.sh break --yes                     remove a stale lock (prints what it removes)
#
# Heartbeat: the nightly may break a lock whose heartbeat is over PROD_LOCK_STALE_SEC (30 min) old: its
# holder is taken to be dead. `run`, the fab tasks and the nightly keep it fresh by themselves. A holder
# that uses `acquire` directly must keep it fresh: `heartbeat` at least every 30 min, or, for a detached
# job, `keepalive <token> $$` in the background from that job. Prefer `run`. A lock without a heartbeat
# file (taken by an older copy of this script) is never broken automatically.
#
# fab sends this file over SSH (`bash -s`), so the fab tasks work before it is deployed. On the server,
# wrap a write: /opt/macfax/ops/prod-lock.sh run "spencer/session-A" -- docker compose exec -T backend ...
# The nightly (scheduler container) takes the same lock as holder "nightly" through ncaa/prod_lock.py,
# with /opt/macfax/.locks mounted at /locks: a deploy refuses while the nightly runs.
# PROD_LOCK_DIR overrides the location (default /opt/macfax/.locks/prod).
set -u
LOCK_DIR="${PROD_LOCK_DIR:-/opt/macfax/.locks/prod}"
HEARTBEAT_SEC="${PROD_LOCK_HEARTBEAT_SEC:-60}"
STALE_SEC="${PROD_LOCK_STALE_SEC:-1800}"   # the nightly's limit (ncaa/prod_lock.py STALE_SECONDS)

show_info() {
  if [ -f "$LOCK_DIR/info" ]; then cat "$LOCK_DIR/info"; else echo "(lock directory without info: just taken, or left by a crash)"; fi
}

token_of() { sed -n 's/^token=//p' "$LOCK_DIR/info" 2>/dev/null; }

write_heartbeat() {  # atomic; fails when the lock directory is gone (never recreates it)
  local tmp="$LOCK_DIR/heartbeat.tmp.$$.$RANDOM"
  { date +%s > "$tmp" && mv -f "$tmp" "$LOCK_DIR/heartbeat"; } 2>/dev/null || { rm -f "$tmp" 2>/dev/null; return 1; }
}

show_heartbeat() {
  local beat age
  beat=$(cat "$LOCK_DIR/heartbeat" 2>/dev/null)
  case "$beat" in
    ''|*[!0-9]*) echo "heartbeat=none (taken by an older prod-lock.sh, or just taken; never broken automatically)"; return ;;
  esac
  age=$(( $(date +%s) - beat ))
  if [ "$age" -gt "$STALE_SEC" ]; then
    echo "heartbeat_age=${age}s (STALE: over ${STALE_SEC}s; the nightly may break this lock)"
  else
    echo "heartbeat_age=${age}s"
  fi
}

acquire() {  # acquire <holder> <command>
  local holder=$1 cmd=$2 token
  mkdir -p "$(dirname "$LOCK_DIR")" 2>/dev/null
  if ! mkdir "$LOCK_DIR" 2>/dev/null; then
    echo "prod lock is held:" >&2
    show_info | sed 's/^/  /' >&2
    return 3
  fi
  token="$(date -u +%Y%m%dT%H%M%SZ)-$$-$RANDOM$RANDOM"
  write_heartbeat   # before info: whoever sees the token sees a heartbeat
  {
    echo "holder=$holder"
    echo "command=$cmd"
    echo "started=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "host=$(hostname)"
    echo "token=$token"
  } > "$LOCK_DIR/info.tmp" && mv "$LOCK_DIR/info.tmp" "$LOCK_DIR/info"
  echo "$token"
}

remove_lock() {  # a heartbeat being written at the same moment can make rm fail once
  rm -rf "$LOCK_DIR" 2>/dev/null || { sleep 0.2; rm -rf "$LOCK_DIR"; }
}

heartbeat() {  # heartbeat <token>
  local token=$1
  if [ ! -d "$LOCK_DIR" ] || [ -z "$token" ] || [ "$(token_of)" != "$token" ]; then
    echo "not refreshing: this token no longer holds the prod lock" >&2
    [ -d "$LOCK_DIR" ] && show_info | sed 's/^/  /' >&2
    return 4
  fi
  write_heartbeat
}

keepalive() {  # keepalive <token> <pid>: heartbeat while <pid> lives and <token> holds the lock
  local token=$1 pid=$2 nap=
  trap 'kill "$nap" 2>/dev/null; exit 0' TERM INT HUP
  while kill -0 "$pid" 2>/dev/null; do
    heartbeat "$token" 2>/dev/null
    [ $? -eq 4 ] && return 0   # no longer ours; any other failure (a write error) is retried
    sleep "$HEARTBEAT_SEC" & nap=$!
    wait "$nap"
  done
}

release() {  # release <token>
  local token=$1 cur
  if [ ! -d "$LOCK_DIR" ]; then
    echo "prod lock was not held" >&2
    return 0
  fi
  cur=$(token_of)
  if [ -n "$token" ] && [ "$cur" = "$token" ]; then
    remove_lock
    return 0
  fi
  echo "not releasing: the prod lock belongs to another holder:" >&2
  show_info | sed 's/^/  /' >&2
  return 4
}

case "${1:-}" in
  acquire)
    [ $# -ge 2 ] || { echo "usage: $0 acquire <holder> <command...>" >&2; exit 2; }
    holder=$2; shift 2
    acquire "$holder" "$*"; exit $?
    ;;
  release)
    [ $# -eq 2 ] || { echo "usage: $0 release <token>" >&2; exit 2; }
    release "$2"; exit $?
    ;;
  status)
    if [ -d "$LOCK_DIR" ]; then echo "HELD"; show_info; show_heartbeat; else echo "free"; fi
    ;;
  heartbeat)
    [ $# -eq 2 ] || { echo "usage: $0 heartbeat <token>" >&2; exit 2; }
    heartbeat "$2"; exit $?
    ;;
  keepalive)
    [ $# -eq 3 ] || { echo "usage: $0 keepalive <token> <pid>" >&2; exit 2; }
    keepalive "$2" "$3"; exit 0
    ;;
  run)
    [ $# -ge 3 ] || { echo "usage: $0 run <holder> -- <cmd...>" >&2; exit 2; }
    holder=$2; shift 2
    [ "${1:-}" = "--" ] && shift
    [ $# -ge 1 ] || { echo "usage: $0 run <holder> -- <cmd...>" >&2; exit 2; }
    token=$(acquire "$holder" "$*") || exit 3
    # heartbeat while this script lives; stdio detached so it never holds the caller's pipes open
    keepalive "$token" $$ </dev/null >/dev/null 2>&1 &
    keeper=$!
    trap 'kill "$keeper" 2>/dev/null; wait "$keeper" 2>/dev/null; release "$token" >/dev/null' EXIT
    trap 'exit 130' INT TERM
    "$@"
    exit $?
    ;;
  break)
    [ "${2:-}" = "--yes" ] || { echo "usage: $0 break --yes   (removes the lock whoever holds it)" >&2; exit 2; }
    if [ -d "$LOCK_DIR" ]; then echo "removing prod lock:"; { show_info; show_heartbeat; } | sed 's/^/  /'; remove_lock; else echo "free"; fi
    ;;
  *)
    awk 'NR > 1 && /^#/ { print; next } NR > 1 { exit }' "$0" 2>/dev/null || true
    echo "usage: $0 {acquire|release|status|heartbeat|keepalive|run|break} ..." >&2
    exit 2
    ;;
esac
