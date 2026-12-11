"""
League percentiles of MPR (bpr), O-MPR (obpr) and D-MPR (dbpr) for the team roster endpoint.

The pool is the one /ncaa/players opens on (its Impact view, Auto minutes, box estimates off), so a
player's color on a team page matches the league table:

  * D-I players with at least one game (the page loads the league with min_gp=1);
  * minutes played (mpg x gp) at or above the Auto floor: 10 minutes x the most games any player in
    that list has (capped at 40), rounded to a readable step (packages/core playerThresholds.ts);
  * MPR from lineup data (bpr_source "rapm"), as the table's default "Box-score estimates" off.

A season whose lineup data is incomplete (packages/core config/ncaa.ts) has no percentiles: the web
table shows no MPR there.

2020-2024 (ncaa/constants.py is_box_mpr_season) serve the box-score MPR, so the pool there is every
qualified player with a box estimate (the table has no lineup gate in those seasons) and the percentiles
rank box_bpr / box_obpr / box_dbpr, the values the API serves as bpr / obpr / dbpr.

percentile = (n - rank) / (n - 1), rank 1 = best (n = rated players in the pool, a single player = 1.0),
the same as computeRanks in packages/core rankingUtils.ts. Tied values share the better rank; the web
table ranks ties in list order, so the two differ only for exactly equal values.
"""
import math
from bisect import bisect_right

from ncaa.constants import is_box_mpr_season
from ncaa.models import PlayerSeasonStats, Season
from ncaa.utils.d1 import d1_q

# packages/core/src/lib/playerThresholds.ts
NCAA_MIN_PER_GAME = 10
NCAA_MAX_GAMES = 40
# packages/core/src/config/ncaa.ts NCAA_LINEUP_INCOMPLETE_SEASONS
NCAA_LINEUP_INCOMPLETE_SEASONS = (2015, 2016, 2017, 2018, 2019)

METRICS = ("bpr", "obpr", "dbpr")


def _tidy(n: float) -> int:
    """Round to a readable step: 5 below 100, 10 below 1000, 50 above (JS Math.round: halves go up)."""
    step = 5 if n < 100 else 10 if n < 1000 else 50
    return max(step, int(math.floor(n / step + 0.5)) * step)


def auto_min_minutes(max_gp: int) -> int:
    """Auto minutes floor from the most games any player has played."""
    games = min(max(max_gp or 0, 1), NCAA_MAX_GAMES)
    return _tidy(NCAA_MIN_PER_GAME * games)


def percentiles_for_pool(values: dict) -> dict:
    """{id: value or None} -> {id: percentile (0-1) or None}; None values are not ranked."""
    ranked = sorted(v for v in values.values() if v is not None)
    n = len(ranked)
    out = {}
    for key, v in values.items():
        if v is None:
            out[key] = None
            continue
        better = n - bisect_right(ranked, v)  # values strictly greater
        rank = better + 1
        out[key] = 1.0 if n == 1 else (n - rank) / (n - 1)
    return out


def season_percentiles(season_year: int) -> dict:
    """{PlayerSeasonStats id: {"bpr": p, "obpr": p, "dbpr": p}} for the season's qualified pool.

    Players outside the pool are absent; a metric the player has no value for is None.
    """
    if season_year in NCAA_LINEUP_INCOMPLETE_SEASONS:
        return {}
    season = Season.objects.filter(year=season_year).first()
    if season is None:
        return {}
    box = is_box_mpr_season(season_year)
    fields = ("box_bpr", "box_obpr", "box_dbpr") if box else ("bpr", "obpr", "dbpr")
    rows = list(
        PlayerSeasonStats.objects.filter(d1_q(season, "team"), season=season, gp__gte=1)
        .values_list("id", "gp", "mpg", "bpr_source", *fields)
    )
    if not rows:
        return {}
    floor = auto_min_minutes(max(r[1] for r in rows))
    pool = [
        r for r in rows
        if (r[2] or 0) * r[1] >= floor and (r[4] is not None if box else r[3] == "rapm")
    ]
    per_metric = {
        m: percentiles_for_pool({r[0]: r[4 + i] for r in pool})
        for i, m in enumerate(METRICS)
    }
    return {r[0]: {m: per_metric[m][r[0]] for m in METRICS} for r in pool}


class PercentileLookup:
    """Per-request memo of season_percentiles, for a view that lists rows of several seasons."""

    def __init__(self):
        self._by_season = {}

    def get(self, season_year: int, row_id: int) -> dict:
        if season_year not in self._by_season:
            self._by_season[season_year] = season_percentiles(season_year)
        return self._by_season[season_year].get(row_id) or {}
