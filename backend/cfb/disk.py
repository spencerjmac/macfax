"""
Disk floor for CFB ingests: stop before a fetch or a write would leave less than the floor free.

The floor (CFB_DISK_FLOOR_GIB, default 10 GiB) is checked on every filesystem the run writes to: the raw
cache (CFB_CACHE_DIR) and the root filesystem, where the local database lives. A fetch or write passes its
expected size; the check fails when free space minus that size is under the floor.
"""

from __future__ import annotations

import os
from pathlib import Path

from django.conf import settings

GIB = 1024 ** 3


class DiskFloorReached(RuntimeError):
    """Free disk would drop under the floor: stop and report (plan stop condition)."""


def floor_bytes() -> int:
    return int(float(getattr(settings, "CFB_DISK_FLOOR_GIB", 10)) * GIB)


def _existing(path: Path) -> Path:
    path = Path(path)
    while not path.exists() and path != path.parent:
        path = path.parent
    return path


def free_bytes(paths=None) -> int:
    """The least free space across `paths` (default: the raw cache and /), one reading per filesystem."""
    paths = paths or [settings.CFB_CACHE_DIR, Path("/")]
    seen, free = set(), []
    for p in paths:
        p = _existing(Path(p))
        st = os.statvfs(p)
        dev = os.stat(p).st_dev
        if dev in seen:
            continue
        seen.add(dev)
        free.append(st.f_bavail * st.f_frsize)
    return min(free)


def check_floor(need_bytes: int = 0, what: str = "write", paths=None) -> int:
    """Free bytes now; raises DiskFloorReached when free - need_bytes < the floor."""
    free = free_bytes(paths)
    floor = floor_bytes()
    if free - need_bytes < floor:
        raise DiskFloorReached(f"{what}: {free / GIB:.2f} GiB free, {need_bytes / GIB:.2f} GiB needed, "
                               f"floor {floor / GIB:.0f} GiB")
    return free
