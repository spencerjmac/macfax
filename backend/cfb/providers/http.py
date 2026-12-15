"""
Cached, rate-limited JSON GETs for the CFB providers (CFBD and ESPN).

Every request goes through CachedJSONClient.get():
  - a cached response is returned without a request (refresh=True refetches);
  - otherwise disk_guard() (when given: raises to stop before a fetch, e.g. under the disk floor), at least
    min_interval seconds since the last request, then one GET;
  - HTTP 403 / 429 raise SourceBlocked and are never retried (plan stop condition);
  - other failures are retried up to `tries` times with backoff, then recorded as .failed.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime
from pathlib import Path

import requests

from .cache import RawCache, cache_name

logger = logging.getLogger(__name__)

USER_AGENT = "macfax-cfb/1.0"


class SourceBlocked(RuntimeError):
    """HTTP 403 or 429: stop and report; never retry harder."""


class FetchFailed(RuntimeError):
    pass


class CachedJSONClient:
    source = "source"
    base_url = ""

    def __init__(self, cache_root: Path, min_interval: float = 1.1, timeout: int = 90, tries: int = 3,
                 session: requests.Session | None = None, disk_guard=None):
        self.cache = RawCache(cache_root, self.source)
        self.min_interval = min_interval
        self.timeout = timeout
        self.tries = tries
        self.session = session or requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self._last_request = 0.0
        self.requests_made = 0
        self.cache_hits = 0
        self.disk_guard = disk_guard

    # Subclasses: headers (auth) and accounting around each network request
    def _headers(self) -> dict:
        return {"Accept": "application/json"}

    def _before_request(self, path: str) -> None:
        pass

    def fetched_at(self, path: str, params: dict | None = None) -> datetime | None:
        """When the response for this request was cached, or None when it isn't."""
        return self.cache.fetched_at(cache_name(path, params))

    def get(self, path: str, params: dict | None = None, *, refresh: bool = False, name: str | None = None,
            retry_failed: bool = False):
        """Parsed JSON for base_url + path with params, from the cache unless refresh."""
        name = name or cache_name(path, params)
        if not refresh:
            cached = self.cache.read(name)
            if cached is not None:
                self.cache_hits += 1
                return cached
        self.cache.check_failed(name, retry_failed=retry_failed)
        if self.disk_guard is not None:
            self.disk_guard()

        last_error, status = None, None
        for attempt in range(1, self.tries + 1):
            wait = self.min_interval - (time.monotonic() - self._last_request)
            if wait > 0:
                time.sleep(wait)
            self._before_request(path)
            self.requests_made += 1
            try:
                response = self.session.get(self.base_url + path, params=params, headers=self._headers(),
                                            timeout=self.timeout)
            except requests.RequestException as exc:
                last_error, status = type(exc).__name__, None
            else:
                status = response.status_code
                if status in (403, 429):
                    raise SourceBlocked(f"{self.source} HTTP {status} on {path}")
                if status == 200:
                    try:
                        data = response.json()
                    except ValueError:
                        last_error = "response is not JSON"
                    else:
                        self.cache.write(name, response.text)
                        return data
                else:
                    last_error = f"HTTP {status}"
            finally:
                self._last_request = time.monotonic()
            logger.warning("%s %s failed (try %d/%d): %s", self.source, path, attempt, self.tries, last_error)
            if attempt < self.tries:
                time.sleep(min(30.0, 2.0 ** attempt))
        self.cache.mark_failed(name, status, last_error or "unknown")
        raise FetchFailed(f"{self.source} {path} {params}: {last_error}")
