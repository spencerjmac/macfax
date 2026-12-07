"""
Conference records: each team's wins and losses in conference games through a date.

A conference game is a final game with Game.is_conference true (ESPN's conferenceCompetition, set by
backfill_neutral_flags; a conference tournament game is stored False). A game ESPN did not match has
is_conference NULL; it counts when both teams are in the same conference of the season's membership file
and the game is not on a neutral site, and it is listed in `fallback`. Games on or before `as_of` count, plus
the next day's games that tipped before `late_until` (the same rule as the Power 30 overall record).
"""

from datetime import date, time

from ncaa.conferences import season_conference_map
from ncaa.models import Game
from ncaa.utils.game_time import late_game_ids, through_q


def conference_records(season_year: int, as_of: date, late_until: time = None, membership: dict = None) -> dict:
    """{"records": {team slug: [wins, losses]}, "fallback": [game dicts counted by the membership+neutral
    rule], "mismatch": [game dicts flagged conference whose teams are in different conferences in the
    membership file], "unscored": [game dicts with a missing score]}."""
    membership = season_conference_map(season_year) if membership is None else membership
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
