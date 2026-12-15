"""
Raw response cache for the CFB providers: one gzipped JSON file per request, written atomically.

Generalizes the NBA provider's play-by-play cache (nba/providers/nba_api_provider.py) without nba_api:
  <root>/<source>/<name>.json.gz   the raw response body
  <root>/<source>/<name>.failed    {"failed_at", "status", "error"}: a request that gave up; calls within
                                   failed_ttl of it are skipped (FetchSkipped) unless retry_failed

Raw responses stay private: CFBD's terms allow private caching, never republishing.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

FAILED_TTL = timedelta(hours=24)


class FetchSkipped(RuntimeError):
    """An earlier request for this name gave up within the failed-record TTL."""


def cache_name(path: str, params: dict | None = None) -> str:
    """A file-safe, stable name for a request: '/games' {'year': 2014} -> 'games__year-2014'."""
    parts = [re.sub(r"[^A-Za-z0-9]+", "-", path).strip("-") or "root"]
    for key in sorted(params or {}):
        value = re.sub(r"[^A-Za-z0-9]+", "-", str(params[key])).strip("-")
        parts.append(f"{key}-{value}")
    name = "__".join(parts)
    if len(name) > 150:
        name = name[:120] + "__" + hashlib.sha1(name.encode()).hexdigest()[:16]
    return name


class RawCache:
    def __init__(self, root: Path, source: str, failed_ttl: timedelta = FAILED_TTL):
        self.dir = Path(root) / source
        self.failed_ttl = failed_ttl

    def path(self, name: str) -> Path:
        return self.dir / f"{name}.json.gz"

    def failed_path(self, name: str) -> Path:
        return self.dir / f"{name}.failed"

    def fetched_at(self, name: str) -> datetime | None:
        """When the cached body was written (file mtime, UTC), or None when not cached."""
        try:
            return datetime.fromtimestamp(self.path(name).stat().st_mtime, tz=timezone.utc)
        except FileNotFoundError:
            return None

    def read(self, name: str):
        """The cached body parsed as JSON, or None when not cached."""
        path = self.path(name)
        if not path.exists():
            return None
        with gzip.open(path, "rt", encoding="utf-8") as f:
            return json.load(f)

    def write(self, name: str, body: str) -> Path:
        """Store a raw body atomically (tmp file + rename) and clear any failed record."""
        self.dir.mkdir(parents=True, exist_ok=True)
        path = self.path(name)
        tmp = path.with_name(path.name + ".tmp")
        with gzip.open(tmp, "wt", encoding="utf-8") as f:
            f.write(body)
        os.replace(tmp, path)
        self.failed_path(name).unlink(missing_ok=True)
        return path

    def check_failed(self, name: str, retry_failed: bool = False) -> None:
        """Raise FetchSkipped when a failed record younger than the TTL exists (and not retry_failed)."""
        failed = self.failed_path(name)
        if retry_failed or not failed.exists():
            return
        try:
            record = json.loads(failed.read_text())
            failed_at = datetime.fromisoformat(record["failed_at"])
        except (ValueError, KeyError, TypeError):
            return
        if datetime.now(timezone.utc) - failed_at < self.failed_ttl:
            raise FetchSkipped(f"{self.dir.name}/{name}: gave up at {record['failed_at']} ({record.get('error')})")

    def mark_failed(self, name: str, status: int | None, error: str) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        self.failed_path(name).write_text(json.dumps({
            "failed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "status": status,
            "error": error[:300],
        }))
