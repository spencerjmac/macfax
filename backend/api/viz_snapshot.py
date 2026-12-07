"""
Which TeamSeasonRatings / TeamSeasonMetrics rows the NCAA visualizations read.

Every team has two kinds of rows per season:
  is_pre_tournament=False  full-season ratings, recomputed by the daily pipeline
  is_pre_tournament=True   frozen snapshot taken once at Selection Sunday

The tournament-oriented charts (trapezoid, landscape, crystal ball, cinderella)
want the Selection Sunday snapshot so a season is judged on what was known
before the bracket. But the snapshot only exists from Selection Sunday on, so a
season in progress has none and those charts came back empty all regular
season. Rule: use the snapshot when the season has one, otherwise the
full-season rows.
"""

from django.db.models import Max

from ncaa.utils.d1 import d1_q
from ncaa.models import Game, Season, TeamSeasonRatings


def use_pre_tournament_rows(season: Season) -> bool:
    """True if `season` has a Selection Sunday snapshot to show, else False."""
    return TeamSeasonRatings.all_objects.filter(
        d1_q(season, "team"),
        season=season,
        is_pre_tournament=True,
        games_played__gt=0,
    ).exists()


def through_date(season: Season, is_pre: bool):
    """ISO date of the season's latest final game, which full-season rows run through; None for
    Selection Sunday snapshot rows (later games aren't in them) and for a season with no finals."""
    if is_pre:
        return None
    latest = Game.objects.filter(season_year=season.year, status="final").aggregate(d=Max("game_date"))["d"]
    return latest.isoformat() if latest else None
