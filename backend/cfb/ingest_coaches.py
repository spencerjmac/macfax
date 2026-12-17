"""
Head coaches by team-season (DATA-1): parse CFBD /coaches and write CFBCoachSeason.

/coaches returns one row per head coach, each with the seasons he coached (teamId = ESPN team id, school, conference,
year = start year, games / wins / losses / ties, ranks, SRS, SP+). Rows are matched to teams by id, never by name.
"""

from __future__ import annotations

from collections import Counter
from datetime import date

from django.db import transaction

from .ingest_detail import duplicates, to_float, to_int
from .models import CFBCoachSeason, CFBTeam, CFBTeamSeason


def parse_hire(value) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def parse_coaches(rows: list[dict], first: int, last: int) -> list[dict]:
    """Flatten /coaches rows to one dict per (coach, season, team) within [first, last]."""
    out = []
    for c in rows:
        for s in c.get("seasons") or []:
            year = to_int(s.get("year"))
            if year is None or not first <= year <= last or to_int(s.get("teamId")) is None:
                continue
            out.append({
                "coach_id": int(c["id"]), "first_name": (c.get("firstName") or "")[:60],
                "last_name": (c.get("lastName") or "")[:60], "hire_date": parse_hire(c.get("hireDate")),
                "season": year, "team_espn_id": int(s["teamId"]), "school": (s.get("school") or "")[:100],
                "conference": (s.get("conference") or "")[:60], "games": to_int(s.get("games")),
                "wins": to_int(s.get("wins")), "losses": to_int(s.get("losses")), "ties": to_int(s.get("ties")),
                "preseason_rank": to_int(s.get("preseasonRank")), "postseason_rank": to_int(s.get("postseasonRank")),
                "srs": to_float(s.get("srs")), "sp_overall": to_float(s.get("spOverall")),
                "sp_offense": to_float(s.get("spOffense")), "sp_defense": to_float(s.get("spDefense"))})
    return out


@transaction.atomic
def write_coaches(parsed: list[dict], first: int, last: int) -> dict:
    """Replace the coach rows of seasons [first, last]. One row per (coach, season, team): duplicates stop the write."""
    dup = duplicates((p["coach_id"], p["season"], p["team_espn_id"]) for p in parsed)
    if dup:
        raise AssertionError(f"coach appears twice for one team-season: {dup[:5]}")
    teams = dict(CFBTeam.objects.values_list("espn_id", "id"))
    CFBCoachSeason.objects.filter(season__gte=first, season__lte=last).delete()
    CFBCoachSeason.objects.bulk_create([CFBCoachSeason(team_id=teams.get(p["team_espn_id"]), **p) for p in parsed],
                                       batch_size=2000)
    unmatched = Counter((p["team_espn_id"], p["school"]) for p in parsed if p["team_espn_id"] not in teams)
    return {"rows": len(parsed), "unmatched_team_rows": sum(unmatched.values()), "unmatched_teams": len(unmatched)}


def fbs_coverage(first: int, last: int) -> dict:
    """Per season: FBS team-seasons (from the games layer), those with at least one coach row, and those without."""
    fbs = {}
    for season, tid in CFBTeamSeason.objects.filter(season__gte=first, season__lte=last, level="fbs") \
            .values_list("season", "team_id"):
        fbs.setdefault(season, set()).add(tid)
    have = {}
    for season, tid in CFBCoachSeason.objects.filter(season__gte=first, season__lte=last, team__isnull=False) \
            .values_list("season", "team_id"):
        have.setdefault(season, set()).add(tid)
    names = dict(CFBTeam.objects.values_list("id", "school"))
    out = {}
    for season in range(first, last + 1):
        f, h = fbs.get(season, set()), have.get(season, set())
        out[season] = {"fbs": len(f), "with_coach": len(f & h), "missing": sorted(names[t] for t in f - h)}
    return out
