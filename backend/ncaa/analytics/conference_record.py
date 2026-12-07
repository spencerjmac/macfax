"""
Conference records: each team's wins and losses in conference games through a date.

A conference game is a final game with Game.is_conference true (ESPN's conferenceCompetition, set by
backfill_neutral_flags; a conference tournament game is stored False). A game ESPN did not match has
is_conference NULL; it counts when both teams are in the same conference of the season's membership
(conference_membership: the season's data file; independents belong to none) and the game is not on a neutral
site, and it is listed in `fallback`. Games on or before `as_of` count, plus
the next day's games that tipped before `late_until` (the same rule as the Power 30 overall record).
"""

from datetime import date, time

from django.db.models import Count

from ncaa.conf_utils import CONF_MAP
from ncaa.conferences import season_conference_map
from ncaa.models import Game
from ncaa.utils.d1 import d1_q
from ncaa.utils.game_time import late_game_ids, through_q

# season_records() returns None below this share of D1-vs-D1 finals with Game.is_conference set
MIN_FLAG_COVERAGE = 0.95


def conference_membership(season_year: int) -> dict:
    """{team slug: conference code} from the season's data file, independents left out. Seasons before the
    first file use CONF_MAP."""
    by_slug = season_conference_map(season_year)
    if by_slug is None:
        return CONF_MAP
    return {slug: code for slug, code in by_slug.items() if code != "IND"}


def flag_coverage(season_year: int):
    """Share of the season's D1-vs-D1 finals (0-0 canceled games left out) with is_conference set; None
    when there is no such game."""
    n = (Game.objects
         .filter(d1_q(season_year, "home_team"), d1_q(season_year, "away_team"),
                 season_year=season_year, status="final")
         .exclude(home_score=0, away_score=0)
         .aggregate(games=Count("id"), flagged=Count("is_conference")))
    return n["flagged"] / n["games"] if n["games"] else None


def season_records(season_year: int, as_of: date = date.max):
    """{team slug: "W-L"} through `as_of` for every team with a conference ("0-0" before its first conference
    game), or None when the season's flag coverage is under MIN_FLAG_COVERAGE (no fallback records then)."""
    coverage = flag_coverage(season_year)
    if coverage is None or coverage < MIN_FLAG_COVERAGE:
        return None
    membership = conference_membership(season_year)
    records = conference_records(season_year, as_of, membership=membership)["records"]
    return {slug: "{}-{}".format(*records.get(slug, (0, 0))) for slug in membership}


def conference_records(season_year: int, as_of: date, late_until: time = None, membership: dict = None) -> dict:
    """{"records": {team slug: [wins, losses]}, "fallback": [game dicts counted by the membership+neutral
    rule], "mismatch": [game dicts flagged conference whose teams are in different conferences in the
    membership file], "unscored": [game dicts with a missing score]}."""
    membership = conference_membership(season_year) if membership is None else membership
    late = late_game_ids(season_year, as_of, late_until)
    games = (Game.objects.filter(through_q(as_of, late), season_year=season_year, status="final")
             .select_related("home_team", "away_team").order_by("game_date", "id"))
    records, fallback, mismatch, unscored = {}, [], [], []
    for g in games:
        home, away = g.home_team.slug, g.away_team.slug
        same = home in membership and membership.get(home) == membership.get(away)
        info = {"id": g.id, "date": g.game_date.isoformat(), "home": home, "away": away,
                "neutral": g.neutral_site, "is_conference": g.is_conference}
        if g.is_conference is False:
            continue
        if g.is_conference is None:
            if not same or g.neutral_site:
                continue
            fallback.append(info)
        elif not same:
            mismatch.append(info)
        if g.home_score is None or g.away_score is None or g.home_score == g.away_score:
            unscored.append(info)
            continue
        home_won = g.home_score > g.away_score
        for slug, won in ((home, home_won), (away, not home_won)):
            records.setdefault(slug, [0, 0])[0 if won else 1] += 1
    return {"records": records, "fallback": fallback, "mismatch": mismatch, "unscored": unscored}
