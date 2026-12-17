"""
CollegeFootballData.com (CFBD) client.

- Key: settings.CFBD_API_KEY (backend/.env). Sent only in the Authorization header; never logged or printed.
- Quota: the Academic tier allows 3,000 calls a month (HTTP 429 after that until the 1st). Every network
  request is counted in <CFB_CACHE_DIR>/cfbd_calls.json by UTC month, and a run stops at max_calls.
  remaining() asks CFBD's /info, the authority.
- Raw responses: gzipped under <CFB_CACHE_DIR>/cfbd/ (cache.py). Re-parsing never spends calls.

Ids: CFBD game ids are ESPN event ids and CFBD team ids are ESPN team ids (CFB-1: 30/30 games).
Seasons: CFBD's `season` / `year` is the start year (2026 = the 2026 season, CFP 2026-27).
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from django.conf import settings

from .http import CachedJSONClient

COUNTER_FILE = "cfbd_calls.json"


class CallBudgetExceeded(RuntimeError):
    pass


class CallCounter:
    """CFBD network requests per UTC month, in a small JSON file next to the cache."""

    def __init__(self, path: Path):
        self.path = Path(path)

    @staticmethod
    def month(now: datetime | None = None) -> str:
        return (now or datetime.now(timezone.utc)).strftime("%Y-%m")

    def read(self) -> dict:
        try:
            return json.loads(self.path.read_text())
        except (FileNotFoundError, ValueError):
            return {}

    def this_month(self) -> int:
        return int(self.read().get(self.month(), 0))

    def increment(self) -> int:
        counts = self.read()
        key = self.month()
        counts[key] = int(counts.get(key, 0)) + 1
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(counts, sort_keys=True))
        os.replace(tmp, self.path)
        return counts[key]


class CFBDClient(CachedJSONClient):
    source = "cfbd"
    base_url = "https://api.collegefootballdata.com"

    def __init__(self, cache_root: Path | None = None, max_calls: int | None = None, api_key: str | None = None,
                 **kwargs):
        root = Path(cache_root or settings.CFB_CACHE_DIR)
        super().__init__(root, **kwargs)
        self._key = api_key if api_key is not None else settings.CFBD_API_KEY
        if not self._key:
            raise RuntimeError("CFBD_API_KEY is not set (backend/.env)")
        self.counter = CallCounter(root / COUNTER_FILE)
        self.max_calls = max_calls

    def __repr__(self):  # never show the key
        return f"<CFBDClient requests={self.requests_made} cache_hits={self.cache_hits}>"

    def _headers(self) -> dict:
        return {"Accept": "application/json", "Authorization": f"Bearer {self._key}"}

    def _before_request(self, path: str) -> None:
        if self.max_calls is not None and self.requests_made >= self.max_calls:
            raise CallBudgetExceeded(f"CFBD run budget of {self.max_calls} calls reached")
        self.counter.increment()

    # ── Account ──────────────────────────────────────────────────────────────
    def info(self) -> dict:
        """Tier and quota from /info (always fetched; the key-bearing fields are not part of the reply)."""
        data = self.get("/info", refresh=True)
        return {k: data.get(k) for k in ("tierName", "monthlyLimit", "remainingCalls", "usedCalls", "resetAt")}

    # ── Endpoints used by V0-1 ───────────────────────────────────────────────
    def teams(self, refresh: bool = False) -> list:
        return self.get("/teams", refresh=refresh)

    def fbs_teams(self, year: int, refresh: bool = False) -> list:
        return self.get("/teams/fbs", {"year": year}, refresh=refresh)

    def venues(self, refresh: bool = False) -> list:
        return self.get("/venues", refresh=refresh)

    def games(self, year: int, refresh: bool = False) -> list:
        """Every regular-season and postseason game with an FBS team in `year` (start year)."""
        return self.get("/games", {"year": year, "seasonType": "both", "classification": "fbs"}, refresh=refresh)

    def games_by_classification(self, year: int, classification: str, refresh: bool = False) -> list:
        return self.get("/games", {"year": year, "seasonType": "both", "classification": classification},
                        refresh=refresh)

    def elo(self, year: int, *, week: int | None = None, season_type: str | None = None,
            preseason: bool = False, refresh: bool = False) -> list:
        params: dict = {"year": year}
        if preseason:
            params["preseason"] = "true"
        if week is not None:
            params["week"] = week
        if season_type:
            params["seasonType"] = season_type
        return self.get("/ratings/elo", params, refresh=refresh)

    # ── Phase 1 (CFB-2b) ─────────────────────────────────────────────────────
    # Every division is requested (no classification filter); the ingest keeps rows of our games / teams.
    def week_fetched_at(self, path: str, year: int, week: int, season_type: str):
        """When /plays, /games/teams or /games/players was cached for one week, or None."""
        return self.fetched_at(path, {"year": year, "week": week, "seasonType": season_type})

    def drives_fetched_at(self, year: int, season_type: str):
        return self.fetched_at("/drives", {"year": year, "seasonType": season_type})

    def drives(self, year: int, season_type: str, refresh: bool = False) -> list:
        return self.get("/drives", {"year": year, "seasonType": season_type}, refresh=refresh)

    def plays(self, year: int, week: int, season_type: str, refresh: bool = False) -> list:
        return self.get("/plays", {"year": year, "week": week, "seasonType": season_type}, refresh=refresh)

    def game_team_stats(self, year: int, week: int, season_type: str, refresh: bool = False) -> list:
        return self.get("/games/teams", {"year": year, "week": week, "seasonType": season_type}, refresh=refresh)

    def game_player_stats(self, year: int, week: int, season_type: str, refresh: bool = False) -> list:
        return self.get("/games/players", {"year": year, "week": week, "seasonType": season_type},
                        refresh=refresh)

    def rankings(self, year: int, refresh: bool = False) -> list:
        return self.get("/rankings", {"year": year, "seasonType": "both"}, refresh=refresh)

    def recruiting_players(self, year: int, refresh: bool = False) -> list:
        return self.get("/recruiting/players", {"year": year}, refresh=refresh)

    def recruiting_teams(self, year: int, refresh: bool = False) -> list:
        return self.get("/recruiting/teams", {"year": year}, refresh=refresh)

    def talent(self, year: int, refresh: bool = False) -> list:
        return self.get("/talent", {"year": year}, refresh=refresh)

    def roster(self, year: int, refresh: bool = False) -> list:
        return self.get("/roster", {"year": year}, refresh=refresh)

    def portal(self, year: int, refresh: bool = False) -> list:
        return self.get("/player/portal", {"year": year}, refresh=refresh)

    def returning(self, year: int, refresh: bool = False) -> list:
        return self.get("/player/returning", {"year": year}, refresh=refresh)

    # ── DATA-1 ───────────────────────────────────────────────────────────────
    def coaches(self, min_year: int, max_year: int, refresh: bool = False) -> list:
        """Head coaches with a season in [min_year, max_year]: one row per coach, each with its seasons."""
        return self.get("/coaches", {"minYear": min_year, "maxYear": max_year}, refresh=refresh)

    def lines(self, year: int, refresh: bool = False) -> list:
        return self.get("/lines", {"year": year, "seasonType": "both"}, refresh=refresh)
