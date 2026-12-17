"""
Parsing and upserts for the CFB games layer (pure helpers first, then DB writers).

Source rows are CFBD's /games, /teams, /venues and /ratings/elo responses (cfb/providers/cfbd.py).
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import datetime

from django.db import transaction
from django.utils.text import slugify

from .models import (LEVEL_FBS, LEVEL_FCS, LEVEL_II, LEVEL_III, LEVEL_UNKNOWN, SOURCE_CFBD, SOURCE_ESPN,
                     CFBDEloWeekly, CFBDGameElo, CFBGame, CFBTeam, CFBTeamExternalId, CFBTeamSeason, CFBVenue)

_LEVELS = {"fbs": LEVEL_FBS, "fcs": LEVEL_FCS, "ii": LEVEL_II, "iii": LEVEL_III}
_CHAMPIONSHIP = re.compile(r"\bchampionship\b", re.I)

# Conference title games we expect per season (start year), for the ingest report. 2014: no AAC / Big 12 /
# Sun Belt game; 2015 AAC starts; 2017 Big 12 returns; 2018 Sun Belt starts; 2020 Sun Belt canceled
# (COVID; C-USA played); 2024 no Pac-12 (two members); 2026 Pac-12 returns.
# 2005-2013 (DATA-1): ACC, SEC, C-USA, MAC every year; Big 12 through 2010; Big Ten + Pac-12 from 2011; Mountain West
# from 2013 (counts are what the ESPN notes flag, which match each season's real conference title games).
EXPECTED_TITLE_GAMES = {2005: 5, 2006: 5, 2007: 5, 2008: 5, 2009: 5, 2010: 5, 2011: 6, 2012: 6, 2013: 7,
                        2014: 7, 2015: 8, 2016: 8, 2017: 9, 2018: 10, 2019: 10, 2020: 9, 2021: 10, 2022: 10,
                        2023: 10, 2024: 9, 2025: 9, 2026: 10}


# ── Pure helpers ─────────────────────────────────────────────────────────────

def level_of(classification) -> str:
    return _LEVELS.get((classification or "").strip().lower(), LEVEL_UNKNOWN)


def parse_start(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def title_from_notes(notes: str | None, season_type: str, home_conference: str, away_conference: str) -> bool:
    """A conference title game: a regular-season game whose notes name a championship, between two teams of
    the same conference. (Bowl and CFP notes also say "championship"; they are postseason.)"""
    return (season_type == "regular" and bool(notes) and bool(_CHAMPIONSHIP.search(notes))
            and bool(home_conference) and home_conference == away_conference)


def parse_game(row: dict) -> dict:
    """CFBD /games row -> CFBGame field values (team ids still ESPN ids; FKs are resolved by the writer)."""
    return {
        "espn_id": int(row["id"]),
        "season": int(row["season"]),
        "week": int(row["week"]),
        "season_type": row["seasonType"],
        "start_date": parse_start(row["startDate"]),
        "start_time_tbd": bool(row.get("startTimeTBD")),
        "completed": bool(row.get("completed")),
        "home_id": int(row["homeId"]),
        "away_id": int(row["awayId"]),
        "home_name": row.get("homeTeam") or "",
        "away_name": row.get("awayTeam") or "",
        "home_points": row.get("homePoints"),
        "away_points": row.get("awayPoints"),
        "home_line_scores": row.get("homeLineScores"),
        "away_line_scores": row.get("awayLineScores"),
        "home_level": level_of(row.get("homeClassification")),
        "away_level": level_of(row.get("awayClassification")),
        "home_conference": row.get("homeConference") or "",
        "away_conference": row.get("awayConference") or "",
        "is_neutral": bool(row.get("neutralSite")),
        "is_conference_game": bool(row.get("conferenceGame")),
        "notes": (row.get("notes") or "")[:255],
        "venue_cfbd_id": row.get("venueId"),
        "venue_name": row.get("venue") or "",
        "attendance": row.get("attendance"),
        "elo": {
            "home_pregame_elo": row.get("homePregameElo"),
            "away_pregame_elo": row.get("awayPregameElo"),
            "home_postgame_elo": row.get("homePostgameElo"),
            "away_postgame_elo": row.get("awayPostgameElo"),
            "home_postgame_win_prob": row.get("homePostgameWinProbability"),
        },
    }


def season_membership(games: list[dict]) -> dict[int, dict]:
    """team espn id -> {level, conference, note} for one season, from parsed games: each side's most common
    level and conference across the season's game rows. A team recorded at more than one level or in more
    than one conference gets a note naming the counts."""
    levels: dict[int, Counter] = defaultdict(Counter)
    confs: dict[int, Counter] = defaultdict(Counter)
    for g in games:
        for side in ("home", "away"):
            tid = g[f"{side}_id"]
            levels[tid][g[f"{side}_level"]] += 1
            confs[tid][g[f"{side}_conference"]] += 1
    out = {}
    for tid in levels:
        level = levels[tid].most_common(1)[0][0]
        conference = confs[tid].most_common(1)[0][0]
        notes = []
        if len(levels[tid]) > 1:
            notes.append(f"levels {dict(levels[tid])}")
        if len(confs[tid]) > 1:
            notes.append(f"conferences {dict(confs[tid])}")
        out[tid] = {"level": level, "conference": conference, "note": "; ".join(notes)}
    return out


def duplicate_ids(rows: list[dict], key: str = "id") -> list:
    counts = Counter(r[key] for r in rows)
    return sorted(k for k, n in counts.items() if n > 1)


# ── Writers ──────────────────────────────────────────────────────────────────

def upsert_venues(rows: list[dict]) -> int:
    n = 0
    for v in rows:
        CFBVenue.objects.update_or_create(cfbd_id=int(v["id"]), defaults={
            "name": v.get("name") or "",
            "city": v.get("city") or "",
            "state": v.get("state") or "",
            "country": v.get("countryCode") or "",
            "timezone": v.get("timezone") or "",
            "latitude": v.get("latitude"),
            "longitude": v.get("longitude"),
            "elevation": _float(v.get("elevation")),
            "capacity": v.get("capacity"),
            "grass": v.get("grass"),
            "dome": v.get("dome"),
        })
        n += 1
    return n


def _float(value):
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def upsert_teams(team_ids: set[int], cfbd_teams: list[dict], names_from_games: dict[int, str]) -> dict:
    """Create / refresh a CFBTeam (and its espn + cfbd external ids) for every id in team_ids.
    Metadata from CFBD /teams; a team missing there gets the name its game rows carry."""
    meta = {int(t["id"]): t for t in cfbd_teams}
    venues = dict(CFBVenue.objects.values_list("cfbd_id", "id"))
    taken = set(CFBTeam.objects.exclude(espn_id__in=team_ids).values_list("slug", flat=True))
    stats = {"created": 0, "updated": 0, "no_cfbd_meta": []}
    for tid in sorted(team_ids):
        t = meta.get(tid)
        school = (t or {}).get("school") or names_from_games.get(tid) or f"Team {tid}"
        logos = (t or {}).get("logos") or []
        location = (t or {}).get("location") or {}
        existing = CFBTeam.objects.filter(espn_id=tid).first()
        slug = existing.slug if existing else _unique_slug(school, tid, taken)
        taken.add(slug)
        defaults = {
            "slug": slug,
            "school": school,
            "mascot": (t or {}).get("mascot") or "",
            "abbreviation": (t or {}).get("abbreviation") or "",
            "color": (t or {}).get("color") or "",
            "alt_color": (t or {}).get("alternateColor") or "",
            "logo_url": logos[0] if logos else "",
            "home_venue_id": venues.get(location.get("id")) if location.get("id") else None,
        }
        team, created = CFBTeam.objects.update_or_create(espn_id=tid, defaults=defaults)
        stats["created" if created else "updated"] += 1
        if t is None:
            stats["no_cfbd_meta"].append((tid, school))
        CFBTeamExternalId.objects.update_or_create(team=team, source=SOURCE_ESPN, defaults={
            "external_id": str(tid), "external_name": names_from_games.get(tid) or school})
        if t is not None:
            CFBTeamExternalId.objects.update_or_create(team=team, source=SOURCE_CFBD, defaults={
                "external_id": str(t["id"]), "external_name": t.get("school") or ""})
    return stats


def _unique_slug(school: str, tid: int, taken: set) -> str:
    base = slugify(school) or f"team-{tid}"
    return base if base not in taken else f"{base}-{tid}"


@transaction.atomic
def write_season(season: int, parsed: list[dict], title_ids: dict[int, str]) -> dict:
    """Upsert one season's games, their CFBD Elo benchmark rows and the season's membership rows.
    title_ids: espn id -> flag source for the season's conference title games."""
    teams = dict(CFBTeam.objects.values_list("espn_id", "id"))
    venues = dict(CFBVenue.objects.values_list("cfbd_id", "id"))
    existing = {g.espn_id: g for g in CFBGame.objects.filter(espn_id__in=[p["espn_id"] for p in parsed])}
    created = updated = 0
    for p in parsed:
        values = {k: p[k] for k in (
            "season", "week", "season_type", "start_date", "start_time_tbd", "completed", "home_points",
            "away_points", "home_line_scores", "away_line_scores", "home_level", "away_level",
            "home_conference", "away_conference", "is_neutral", "is_conference_game", "notes", "venue_name",
            "attendance")}
        values.update(
            home_team_id=teams[p["home_id"]],
            away_team_id=teams[p["away_id"]],
            venue_id=venues.get(p["venue_cfbd_id"]),
            is_conference_title=p["espn_id"] in title_ids,
            title_flag_source=title_ids.get(p["espn_id"], ""),
            source=SOURCE_CFBD,
        )
        game = existing.get(p["espn_id"])
        if game is None:
            game = CFBGame.objects.create(espn_id=p["espn_id"], **values)
            created += 1
        else:
            for k, v in values.items():
                setattr(game, k, v)
            game.save()
            updated += 1
        CFBDGameElo.objects.update_or_create(game=game, defaults=p["elo"])

    membership = season_membership(parsed)
    for tid, m in membership.items():
        CFBTeamSeason.objects.update_or_create(season=season, team_id=teams[tid], defaults={
            "level": m["level"], "conference": m["conference"], "note": m["note"],
            "source": CFBTeamSeason.SOURCE_CFBD_GAMES})
    stale = CFBTeamSeason.objects.filter(season=season, source=CFBTeamSeason.SOURCE_CFBD_GAMES).exclude(
        team_id__in=[teams[t] for t in membership])
    removed = stale.count()
    stale.delete()
    return {"created": created, "updated": updated, "membership": len(membership), "membership_removed": removed}


@transaction.atomic
def write_elo_weekly(season: int, season_type: str, week: int, rows: list[dict], team_by_school: dict) -> dict:
    """Replace CFBD's weekly Elo rows for (season, season_type, week). Elo rows name teams by CFBD school
    string only; team_by_school maps CFBD's own /teams school names to our team ids."""
    CFBDEloWeekly.objects.filter(season=season, season_type=season_type, week=week).delete()
    objs, unmatched = [], []
    for r in rows:
        tid = team_by_school.get(r.get("team"))
        if tid is None or r.get("elo") is None:
            unmatched.append(r.get("team"))
            continue
        objs.append(CFBDEloWeekly(team_id=tid, season=season, season_type=season_type, week=week,
                                  elo=float(r["elo"]), conference=r.get("conference") or ""))
    CFBDEloWeekly.objects.bulk_create(objs)
    return {"rows": len(objs), "unmatched": unmatched}
