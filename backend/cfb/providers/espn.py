"""
ESPN college football scoreboard client (site.api.espn.com; undocumented, no written permission).

Used only for checks: finals against CFBD in season, and game notes (conference title games) where CFBD's
notes are empty. ESPN group 80 = FBS. 403 / 429 stop the run (SourceBlocked); never retried.
"""

from __future__ import annotations

from pathlib import Path

from django.conf import settings

from .http import CachedJSONClient


class ESPNClient(CachedJSONClient):
    source = "espn"
    base_url = "https://site.api.espn.com/apis/site/v2/sports/football/college-football"

    def __init__(self, cache_root: Path | None = None, **kwargs):
        super().__init__(Path(cache_root or settings.CFB_CACHE_DIR), **kwargs)

    def scoreboard(self, year: int, week: int, season_type: int, group: int = 80, refresh: bool = False) -> dict:
        """One week's scoreboard. season_type: 2 regular, 3 postseason (ESPN's numbering)."""
        params = {"year": year, "week": week, "seasontype": season_type, "groups": group, "limit": 500}
        return self.get("/scoreboard", params, refresh=refresh)

    def summary_fetched_at(self, event_id: int):
        return self.fetched_at("/summary", {"event": event_id})

    def summary(self, event_id: int, refresh: bool = False) -> dict:
        return self.get("/summary", {"event": event_id}, refresh=refresh)


def summary_not_final(data: dict) -> bool:
    """True when a /summary body says its game was not completed (False when it doesn't say)."""
    comp = ((data.get("header") or {}).get("competitions") or [{}])[0]
    return ((comp.get("status") or {}).get("type") or {}).get("completed") is False


def scoreboard_events(data: dict) -> list[dict]:
    """Flatten a scoreboard into {id, season, home_id, away_id, home_score, away_score, completed, neutral,
    notes, date} rows."""
    out = []
    for event in data.get("events", []):
        comp = (event.get("competitions") or [{}])[0]
        sides = {c.get("homeAway"): c for c in comp.get("competitors", [])}
        home, away = sides.get("home", {}), sides.get("away", {})

        def score(side):
            value = side.get("score")
            if isinstance(value, dict):
                value = value.get("value")
            try:
                return int(float(value)) if value not in (None, "") else None
            except (TypeError, ValueError):
                return None

        status = ((comp.get("status") or event.get("status") or {}).get("type") or {})
        out.append({
            "id": int(event["id"]),
            "season": (event.get("season") or {}).get("year"),
            "home_id": int(home["team"]["id"]) if home.get("team") else None,
            "away_id": int(away["team"]["id"]) if away.get("team") else None,
            "home_score": score(home),
            "away_score": score(away),
            "completed": bool(status.get("completed")),
            "status": status.get("name"),
            "neutral": bool(comp.get("neutralSite")),
            "notes": [n.get("headline") for n in comp.get("notes", []) if n.get("headline")],
            "date": event.get("date"),
        })
    return out
