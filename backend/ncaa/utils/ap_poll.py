"""
AP Top 25 from ESPN, cached one file per poll under tools/assets/ap_poll/.

The latest poll comes from the site rankings endpoint, or from the core API when that one has none (it
returns an empty list around a poll release). Each run saves what it gets; a window uses the season's newest
saved poll dated on or before its first day. There is no age limit: the preseason poll and the last poll
before the NCAA tournament stay in force for weeks.
"""

import json
import logging
import re
from datetime import date
from pathlib import Path

import requests
from django.conf import settings

from ncaa.models import TeamExternalId

logger = logging.getLogger(__name__)

URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/rankings"
CORE_URL = "https://sports.core.api.espn.com/v2/sports/basketball/leagues/mens-college-basketball/rankings/1"
CACHE_DIR = Path(settings.BASE_DIR).parent / "tools" / "assets" / "ap_poll"


def _team_id(team: dict) -> str:
    """The site endpoint gives team.id; the core API only a team $ref URL."""
    return str(team["id"]) if "id" in team else re.search(r"/teams/(\d+)", team["$ref"]).group(1)


def parse_poll(data: dict):
    """{season, date, week, ranks: {ESPN id: rank}} of the AP poll in an ESPN rankings response, else None."""
    for poll in data.get("rankings", []):
        if poll.get("type") != "ap" or not poll.get("ranks"):
            continue
        return {"season": poll["season"]["year"], "date": poll["date"][:10],
                "week": poll.get("occurrence", {}).get("displayValue", ""),
                "ranks": {_team_id(r["team"]): r["current"] for r in poll["ranks"]}}
    return None


def _get(url: str) -> dict:
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    return response.json()


def fetch_poll():
    """The latest AP poll from ESPN (site endpoint, then core API), None when neither has it."""
    # the core API's response is the poll itself, not a list of polls
    for url, wrap in ((URL, lambda d: d), (CORE_URL, lambda d: {"rankings": [d]})):
        try:
            poll = parse_poll(wrap(_get(url)))
        except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError) as err:
            logger.warning("AP poll fetch failed (%s): %s", url, err)
            continue
        if poll:
            return poll
        logger.warning("No AP poll at %s", url)
    return None


def poll_for(season_year: int, start: date, cache_dir: Path = CACHE_DIR, fetch=fetch_poll):
    """The poll for a window starting on `start` (see the module docstring), None when there is none."""
    latest = fetch()
    if latest:
        cache_dir.mkdir(parents=True, exist_ok=True)
        (cache_dir / f"{latest['season']}_{latest['date']}.json").write_text(json.dumps(latest, indent=1) + "\n")
    for path in sorted(cache_dir.glob(f"{season_year}_*.json"), reverse=True):
        if date.fromisoformat(path.stem.split("_", 1)[1]) <= start:
            return json.loads(path.read_text())
    return None


def ranks_by_slug(poll: dict) -> dict:
    """{team slug: AP rank} through the ESPN team ids; ranked teams without one are logged."""
    found = dict(TeamExternalId.objects.filter(source="espn", external_id__in=list(poll["ranks"]))
                 .values_list("external_id", "team__slug"))
    missing = {eid: rank for eid, rank in poll["ranks"].items() if eid not in found}
    if missing:
        logger.warning("AP poll: no team for ESPN ids (id: rank) %s", missing)
    return {slug: poll["ranks"][eid] for eid, slug in found.items()}
