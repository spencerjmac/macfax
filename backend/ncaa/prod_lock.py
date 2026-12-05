"""
Prod write lock, container side: the same lock as ops/prod-lock.sh (fab tasks and server-side write
scripts), so the nightly and a deploy never run at once.

The lock is a directory (mkdir is atomic) at $PROD_LOCK_DIR with an `info` file of key=value lines:
holder, command, started, host, token, and a `heartbeat` file (epoch seconds). Only the token's owner
releases it. On prod the scheduler mounts the host's /opt/macfax/.locks at /locks, so
PROD_LOCK_DIR=/locks/prod there is the same lock fab takes at /opt/macfax/.locks/prod. Unset
PROD_LOCK_DIR (dev, tests by default): no locking.

Heartbeat: a live holder keeps `heartbeat` fresh (prod-lock.sh run / keepalive, the fab tasks, and
keep_alive() here). The nightly may break a lock whose heartbeat is older than STALE_SECONDS (a dead
holder: a dropped session had left the lock held through a nightly). A lock without a heartbeat file
(taken by an older prod-lock.sh) is never broken.

The container runs as root and fab as the `macfax` user, so a lock taken here is left world-writable
(directory 0777, info 0666): fab can still release a stale one with `fab lock-break --yes`.

Pure Python (no Django), so ops/tests can load it next to the bash script.
"""
from __future__ import annotations

import os
import random
import socket
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

ENV_DIR = "PROD_LOCK_DIR"
HEARTBEAT_SECONDS = 60
STALE_SECONDS = 30 * 60   # ops/prod-lock.sh STALE_SEC


def lock_dir() -> Path | None:
    d = os.environ.get(ENV_DIR)
    return Path(d) if d else None


def read_info(path: Path | None = None) -> dict | None:
    """The holder's info (a dict) when the lock is held, else None."""
    path = path or lock_dir()
    if path is None or not path.is_dir():
        return None
    info = {}
    try:
        for line in (path / "info").read_text().splitlines():
            k, _, v = line.partition("=")
            if k:
                info[k] = v
    except OSError:
        pass  # just taken (info not written yet), or left by a crash
    return info


def acquire(holder: str, command: str, path: Path | None = None) -> str | None:
    """Take the lock: the token, or None when another holder has it."""
    path = path or lock_dir()
    if path is None:
        raise RuntimeError(f"{ENV_DIR} is not set")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        if path.parent.stat().st_uid == 0:
            os.chmod(path.parent, 0o777)   # a root-created mount point: let fab (macfax) use it too
    except OSError:
        pass
    try:
        path.mkdir()
    except FileExistsError:
        return None
    os.chmod(path, 0o777)
    now = datetime.now(timezone.utc)
    token = f"{now:%Y%m%dT%H%M%SZ}-{os.getpid()}-{random.randrange(10**9)}"
    _write_heartbeat(path)   # before info: whoever sees the token sees a heartbeat
    tmp = path / "info.tmp"
    tmp.write_text(f"holder={holder}\ncommand={command}\nstarted={now:%Y-%m-%dT%H:%M:%SZ}\n"
                   f"host={socket.gethostname()}\ntoken={token}\n")
    os.chmod(tmp, 0o666)
    tmp.replace(path / "info")
    return token


def _write_heartbeat(path: Path):
    tmp = path / f"heartbeat.tmp.{os.getpid()}.{random.randrange(10**9)}"
    tmp.write_text(f"{int(time.time())}\n")
    os.chmod(tmp, 0o666)
    tmp.replace(path / "heartbeat")


def heartbeat(token: str, path: Path | None = None) -> bool:
    """Refresh the heartbeat while `token` holds the lock. False when it no longer does."""
    path = path or lock_dir()
    if path is None or (read_info(path) or {}).get("token") != token:
        return False
    try:
        _write_heartbeat(path)
    except FileNotFoundError:
        return False   # released or broken meanwhile
    return True


def heartbeat_age(path: Path | None = None, now: float | None = None) -> float | None:
    """Seconds since the last heartbeat; None when the lock has none (or is free)."""
    path = path or lock_dir()
    if path is None:
        return None
    try:
        beat = int((path / "heartbeat").read_text().strip())
    except (OSError, ValueError):
        return None
    return (time.time() if now is None else now) - beat


@contextmanager
def keep_alive(token: str, path: Path | None = None, interval: float = HEARTBEAT_SECONDS,
               on_lost: Callable[[], None] | None = None):
    """
    Heartbeat from a daemon thread while the block runs; `on_lost` once if the token loses the lock.
    It keeps trying until the block ends: a passing error must not leave a live holder looking dead
    (heartbeat() only ever writes while the token holds the lock).
    """
    stop = threading.Event()

    def beat():
        reported = False
        while not stop.wait(interval):
            try:
                ok = heartbeat(token, path)
            except OSError:
                continue   # a passing file-system error: try again next time
            if not ok and not reported and not stop.is_set():
                reported = True
                if on_lost:
                    on_lost()

    thread = threading.Thread(target=beat, name="prod-lock-heartbeat", daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join(timeout=5)


def break_if_stale(stale_after: float = STALE_SECONDS, path: Path | None = None) -> dict | None:
    """
    Remove the lock when its heartbeat is older than `stale_after`: the removed holder's info (with
    "heartbeat_age"), else None. Never removes a lock without a heartbeat.

    The directory is renamed away first and checked again there, so a lock released and re-taken
    between the check and the removal is put back, not removed.
    """
    path = path or lock_dir()
    info = read_info(path) if path else None
    age = heartbeat_age(path) if info is not None else None
    if age is None or age <= stale_after:
        return None
    claimed = path.with_name(f"{path.name}.broken.{os.getpid()}.{random.randrange(10**9)}")
    try:
        path.rename(claimed)
    except OSError:
        return None
    again = read_info(claimed) or {}
    age_again = heartbeat_age(claimed)
    if again.get("token") != info.get("token") or age_again is None or age_again <= stale_after:
        try:
            claimed.rename(path)   # not the dead lock we judged (or it beat meanwhile): put it back
        except OSError:
            pass                   # someone took the lock in this instant: theirs stands
        return None
    _remove(claimed)
    return {**info, "heartbeat_age": round(age_again)}


def release(token: str, path: Path | None = None) -> bool:
    """Release the lock if `token` holds it. True when released (or not held), False otherwise."""
    path = path or lock_dir()
    if path is None or not path.is_dir():
        return True
    if (read_info(path) or {}).get("token") != token:
        return False
    _remove(path)
    return True


def clear_if_holder(holder: str, path: Path | None = None) -> dict | None:
    """Remove the lock when `holder` holds it (a stale lock of ours); the removed info, else None."""
    path = path or lock_dir()
    info = read_info(path) if path else None
    if info is not None and info.get("holder") == holder:
        _remove(path)
        return info
    return None


def acquire_waiting(holder: str, command: str, wait_seconds: float, poll_seconds: float = 60,
                    path: Path | None = None, sleep: Callable[[float], None] = time.sleep,
                    clock: Callable[[], float] = time.monotonic, stale_after: float | None = None,
                    on_break: Callable[[dict], None] | None = None) -> tuple[str | None, dict | None, float]:
    """
    Take the lock, waiting up to `wait_seconds` while someone else holds it.
    With `stale_after`, a lock whose heartbeat is older is broken (break_if_stale) and `on_break`
    gets the removed holder's info. Returns (token or None, the last holder's info when it gave up,
    seconds waited).
    """
    start = clock()
    while True:
        token = acquire(holder, command, path)
        if token:
            return token, None, clock() - start
        if stale_after is not None:
            broken = break_if_stale(stale_after, path)
            if broken is not None:
                if on_break:
                    on_break(broken)
                continue
        waited = clock() - start
        if waited >= wait_seconds:
            return None, read_info(path), waited
        sleep(min(poll_seconds, max(0.0, wait_seconds - waited)))


def _remove(path: Path):
    for attempt in (1, 2):
        try:
            for child in path.iterdir():
                child.unlink(missing_ok=True)
            path.rmdir()
            return
        except OSError:
            if attempt == 2:
                raise
            time.sleep(0.2)   # a heartbeat was being written at the same moment
