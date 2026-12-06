"""
Tip-off times and the late-games window for as-of runs.

game_date is the US Eastern calendar date of tip-off, every season and source (ESPN-sourced rows through
2024-25 stored the UTC date until data_fixes/2026-12-03_eastern_game_dates.py; eastern_date() is what the
ingest writes now). A west-coast or Hawaii game that tips after midnight Eastern is dated the next day, so a run
"through Sunday" misses it. late_game_ids() picks the games dated as_of + 1 that tipped before a given
Eastern time on that day. Games without a stored tip time are never included.
"""

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from django.db.models import Q

ET = ZoneInfo("America/New_York")


def tip_off(start_time_utc, raw_json):
    """Aware tip-off datetime from what is stored, else None: Game.start_time_utc, else the NCAA feed's
    raw_json._raw.startTimeEpoch, else ESPN's ISO raw_json.date."""
    if start_time_utc:
        return start_time_utc
    raw = raw_json or {}
    epoch = str((raw.get("_raw") or {}).get("startTimeEpoch") or "")
    if epoch.isdigit() and int(epoch) > 0:
        return datetime.fromtimestamp(int(epoch), timezone.utc)
    stamp = raw.get("date")
    if isinstance(stamp, str) and "T" in stamp:
        try:
            parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        except ValueError:
            return None
        return parsed if parsed.tzinfo else None
    return None


def listed_tip(start_time_utc, raw_json):
    """Aware tip-off time, or None when the schedule has no set time. A stored start_time_utc (ESPN's time,
    backfill_neutral_flags, or a correction) wins; else None for NCAA "TBA" (a midnight placeholder epoch)
    and ESPN timeValid false; else tip_off()."""
    if start_time_utc:
        return start_time_utc
    raw = raw_json or {}
    inner = raw.get("_raw") or {}
    if str(inner.get("startTime", "")).strip().upper() in ("TBA", "TBD"):
        return None
    if any(c.get("timeValid") is False for c in inner.get("competitions", []) or []):
        return None
    return tip_off(start_time_utc, raw)


def eastern_date(tipped: datetime) -> date:
    """US Eastern calendar date of an aware tip-off datetime (a naive one is taken as already local)."""
    return tipped.astimezone(ET).date() if tipped.tzinfo else tipped.date()


def late_game_ids(season_year: int, as_of: date, until: time) -> frozenset:
    """Ids of games dated as_of + 1 that tipped before `until` Eastern that day. until None -> none."""
    if until is None:
        return frozenset()
    from ncaa.models import Game

    next_day = as_of + timedelta(days=1)
    limit = datetime.combine(next_day, until, ET)
    out = set()
    rows = Game.objects.filter(season_year=season_year, game_date=next_day) \
        .values_list("id", "start_time_utc", "raw_json")
    for game_id, start_time_utc, raw_json in rows:
        tipped = tip_off(start_time_utc, raw_json)
        if tipped is not None and tipped < limit:
            out.add(game_id)
    return frozenset(out)


def through_q(cutoff: date, late_ids=frozenset(), prefix: str = "") -> Q:
    """Games dated on or before `cutoff`, plus the late games. prefix "game__" for rows that point at a game."""
    q = Q(**{f"{prefix}game_date__lte": cutoff})
    if late_ids:
        q |= Q(**{f"{prefix}id__in": sorted(late_ids)})
    return q
