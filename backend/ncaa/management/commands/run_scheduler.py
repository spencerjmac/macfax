"""
Management command: run_scheduler
Tiny always-on scheduler for the docker-compose `scheduler` service: waits until
the next DAILY_UPDATE_AT (UTC), runs `update_daily` in a subprocess, repeats.
No cron or extra dependencies; a failed run is logged and tomorrow still runs.

Usage
─────
  python manage.py run_scheduler                 # daily at DAILY_UPDATE_AT (default 10:00 UTC)
  python manage.py run_scheduler --at 09:30
  python manage.py run_scheduler --run-now       # run once immediately, then keep the schedule
  python manage.py run_scheduler --once          # run once and exit

Prod write lock (ncaa/prod_lock.py): with PROD_LOCK_DIR set, each run takes the lock fab and the
server-side write scripts use, as holder "nightly", so a deploy can't recreate the containers under it
(and refuses while it runs). If another session holds the lock, the nightly waits up to
NIGHTLY_LOCK_WAIT_MIN (default 60) minutes, then skips that day and logs the skip (rc 75, reason) to
the pipeline run log. At startup a lock still held by "nightly" is a leftover of a killed run (this
process is the only nightly) and is cleared. A lock whose heartbeat is over 30 minutes old belongs to
a dead holder (prod_lock.STALE_SECONDS): the nightly breaks it, logs the holder to stdout and the run
log (command "prod_lock_break"), and runs. While it runs, the nightly keeps its own heartbeat fresh.

Catch-up: when the scheduler starts after today's slot and the pipeline run log has no update_daily
run (completed, failed or skipped) since that slot, it runs the nightly once now (taking the lock as
usual): a deploy or crash around the slot no longer costs the day. With no run log yet (unset, or the
first start after it was added) there is no history to judge by, so it does not catch up.
"""

import os
import subprocess
import sys
import time as time_module
from datetime import datetime, time, timedelta, timezone as dt_timezone

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from ncaa import prod_lock
from ncaa.pipeline_log import ENV_LOCK_HOLDER, ENV_LOCK_WAIT, append_run, read_runs

# 10:00 UTC is 06:00 ET: after the last West Coast NBA / NCAA finals are posted.
DEFAULT_AT = "10:00"
MAX_SLEEP_SECONDS = 60  # wake often so docker stop / clock changes are noticed
LOCK_HOLDER = "nightly"
DEFAULT_LOCK_WAIT_MIN = 60
SKIP_RC = 75  # EX_TEMPFAIL: not run because the prod lock stayed held


def parse_at(value: str) -> time:
    try:
        hour, minute = value.split(":")
        return time(int(hour), int(minute))
    except (ValueError, AttributeError):
        raise CommandError(f"--at must be HH:MM (24h, UTC), got {value!r}")


def next_run_at(now: datetime, at: time) -> datetime:
    """Next occurrence of `at` strictly after `now` (same tzinfo as `now`)."""
    candidate = now.replace(hour=at.hour, minute=at.minute, second=0, microsecond=0)
    return candidate if candidate > now else candidate + timedelta(days=1)


class Command(BaseCommand):
    help = "Run update_daily every day at a fixed UTC time (for the compose scheduler service)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--at",
            default=os.environ.get("DAILY_UPDATE_AT", DEFAULT_AT),
            help=f"Daily run time, HH:MM UTC (env DAILY_UPDATE_AT, default {DEFAULT_AT})",
        )
        parser.add_argument("--run-now", action="store_true", help="Run once immediately, then keep the schedule")
        parser.add_argument("--once", action="store_true", help="Run once immediately and exit")

    def handle(self, *args, **options):
        at = parse_at(options["at"])
        self._clear_stale_lock()

        if options["once"] or options["run_now"]:
            self._run_update()
            if options["once"]:
                return
        elif self._missed_today(datetime.now(dt_timezone.utc), at):
            self.stdout.write("[scheduler] today's run is missing from the pipeline run log: catching up now")
            self._run_update()

        self.stdout.write(f"[scheduler] daily update at {at:%H:%M} UTC")
        while True:
            now = datetime.now(dt_timezone.utc)
            target = next_run_at(now, at)
            self.stdout.write(f"[scheduler] next run {target:%Y-%m-%d %H:%M} UTC")
            while datetime.now(dt_timezone.utc) < target:
                remaining = (target - datetime.now(dt_timezone.utc)).total_seconds()
                time_module.sleep(max(1.0, min(MAX_SLEEP_SECONDS, remaining)))
            self._run_update()

    def _missed_today(self, now: datetime, at: time) -> bool:
        """Today's slot has passed and no update_daily run (any outcome) is logged since it."""
        slot = now.replace(hour=at.hour, minute=at.minute, second=0, microsecond=0)
        if now < slot:
            return False
        runs = read_runs()
        if runs is None:
            return False   # no run log: nothing to judge by
        for r in runs:
            if r.get("command") != "update_daily":
                continue
            try:
                started = datetime.fromisoformat(r["started"])
            except (KeyError, ValueError):
                continue
            if started.tzinfo is None:
                started = started.replace(tzinfo=dt_timezone.utc)
            if started >= slot:
                return False
        return True

    def _clear_stale_lock(self):
        """A lock held by "nightly" at startup was left by a killed run: no nightly can be running now."""
        if prod_lock.lock_dir() is None:
            return
        info = prod_lock.clear_if_holder(LOCK_HOLDER)
        if info:
            self.stdout.write(f"[scheduler] cleared a stale prod lock left by the nightly (started {info.get('started')})")

    def _run_update(self):
        if prod_lock.lock_dir() is None:
            self._run_update_locked(None, None)
            return
        wait_min = float(os.environ.get("NIGHTLY_LOCK_WAIT_MIN", DEFAULT_LOCK_WAIT_MIN))
        asked = datetime.now(dt_timezone.utc)
        held = prod_lock.read_info()
        if held is not None:
            self.stdout.write(f"[scheduler] prod lock held by {held.get('holder')} ({held.get('command')}, "
                              f"since {held.get('started')}); waiting up to {wait_min:g} min")
            self.stdout.flush()
        token, holder, waited = prod_lock.acquire_waiting(LOCK_HOLDER, "update_daily", wait_min * 60,
                                                          stale_after=prod_lock.STALE_SECONDS,
                                                          on_break=self._log_break)
        if token is None:
            self._log_skip(asked, holder or {}, waited)
            return
        try:
            with prod_lock.keep_alive(token, interval=prod_lock.HEARTBEAT_SECONDS, on_lost=self._warn_lost):
                self._run_update_locked(LOCK_HOLDER, waited)
        finally:
            if not prod_lock.release(token):
                self.stdout.write("[scheduler] WARNING: the prod lock was no longer ours at release")

    def _log_break(self, holder: dict):
        reason = (f"broke a stale prod lock held by {holder.get('holder', '?')} ({holder.get('command', '?')}, since "
                  f"{holder.get('started', '?')}, last heartbeat {holder.get('heartbeat_age', 0) / 60:.0f} min ago)")
        self.stdout.write(f"[scheduler] {reason}")
        self.stdout.flush()
        now = datetime.now(dt_timezone.utc)
        append_run({
            "command": "prod_lock_break", "title": "PROD LOCK BROKEN", "options": {},
            "started": now.isoformat(), "finished": now.isoformat(), "seconds": 0.0,
            "rc": 0, "reason": reason, "lock_holder": holder.get("holder"), "lock_wait_seconds": None,
            "host": os.uname().nodename, "pid": os.getpid(), "steps": [],
        })

    def _warn_lost(self):
        self.stdout.write("[scheduler] WARNING: the prod lock is no longer ours while update_daily runs")
        self.stdout.flush()

    def _log_skip(self, asked, holder: dict, waited: float):
        reason = (f"prod lock held by {holder.get('holder', '?')} ({holder.get('command', '?')}, since "
                  f"{holder.get('started', '?')}); waited {waited / 60:.0f} min, skipped today's run")
        self.stdout.write(f"[scheduler] SKIPPED update_daily: {reason}")
        self.stdout.flush()
        finished = datetime.now(dt_timezone.utc)
        append_run({
            "command": "update_daily", "title": "DAILY UPDATE", "options": {},
            "started": asked.isoformat(), "finished": finished.isoformat(),
            "seconds": round((finished - asked).total_seconds(), 1),
            "rc": SKIP_RC, "skipped": True, "reason": reason,
            # who held the lock instead, and how long the nightly waited for it
            "lock_holder": holder.get("holder"), "lock_wait_seconds": round(waited, 1),
            "host": os.uname().nodename, "pid": os.getpid(), "steps": [],
        })

    def _run_update_locked(self, holder: str | None, waited: float | None):
        started = datetime.now(dt_timezone.utc)
        self.stdout.write(f"[scheduler] {started:%Y-%m-%d %H:%M:%S} UTC: starting update_daily")
        self.stdout.flush()
        # Subprocess, so a crash or SystemExit in the pipeline can't kill the scheduler.
        # Every update_* run it starts records the holder and the wait (ncaa/pipeline_log.py).
        env = {k: v for k, v in os.environ.items() if k not in (ENV_LOCK_HOLDER, ENV_LOCK_WAIT)}
        if holder is not None:
            env[ENV_LOCK_HOLDER] = holder
            env[ENV_LOCK_WAIT] = f"{waited:.1f}"
        result = subprocess.run(
            [sys.executable, "manage.py", "update_daily"],
            cwd=settings.BASE_DIR,
            env=env,
        )
        elapsed = (datetime.now(dt_timezone.utc) - started).total_seconds()
        level = "finished" if result.returncode == 0 else f"FAILED (exit {result.returncode})"
        self.stdout.write(f"[scheduler] update_daily {level} after {elapsed / 60:.1f} min")
        self.stdout.flush()
