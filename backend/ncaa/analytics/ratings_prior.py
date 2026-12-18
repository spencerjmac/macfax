"""
Adjusted-ratings prior from past seasons: V of N1 P1 (docs/model_status/evidence/N1/P1_report.md), the 2.0 model.

For season S, each team's target is a weighted mean of its centred stored final ratings of seasons S-1 .. S-m:

    dev_j(team) = (adj_o, adj_d, adj_tempo) of season S-j  -  the mean of those columns over season S-j's D-I teams

using only full-season rows (is_pre_tournament=False) of teams that were D-I in S-j with all three values. Season S-j
has weight rho**(j-1), renormalised over the seasons the team has. A team with none gets no entry (league average).
The solver adds the deviations to the season's league averages (avg_ortg for AdjO and AdjD, avg_pace for tempo).

Matches backtesting.p1.run.build_dev / weighted_dev, the code the P1 held-out results were produced with.
"""

from __future__ import annotations

import math


def season_deviations(source_year: int) -> dict[int, tuple[float, float, float]]:
    """team id -> (adj_o, adj_d, adj_tempo) minus the D-I means, for season source_year's D-I teams."""
    from ncaa.models import TeamSeasonRatings
    from ncaa.utils.d1 import d1_team_ids

    source_year = int(source_year)
    d1 = set(d1_team_ids(source_year))
    rows = {t: (o, d, p) for t, o, d, p in TeamSeasonRatings.objects.filter(
        season__year=source_year, is_pre_tournament=False).values_list("team_id", "adj_o", "adj_d", "adj_tempo")
        if t in d1 and o is not None and d is not None and p is not None}
    if not rows:
        return {}
    n = len(rows)
    mean = tuple(math.fsum(v[i] for v in rows.values()) / n for i in range(3))
    return {t: (v[0] - mean[0], v[1] - mean[1], v[2] - mean[2]) for t, v in rows.items()}


def last_seasons_deviations(season_year: int, team_ids, seasons: int = 3, rho: float = 0.5
                            ) -> dict[int, tuple[float, float, float]]:
    """team id -> weighted (dev_o, dev_d, dev_tempo) over seasons S-1 .. S-seasons, for the teams given that have
    at least one of those seasons."""
    season_year = int(season_year)
    num: dict[int, list[float]] = {}
    den: dict[int, float] = {}
    wanted = set(team_ids)
    for j in range(1, seasons + 1):
        w = 1.0 if j == 1 else rho ** (j - 1)
        for t, dv in season_deviations(season_year - j).items():
            if t not in wanted:
                continue
            acc = num.setdefault(t, [0.0, 0.0, 0.0])
            for i in range(3):
                acc[i] += w * dv[i]
            den[t] = den.get(t, 0.0) + w
    return {t: (v[0] / den[t], v[1] / den[t], v[2] / den[t]) for t, v in num.items() if den[t] > 0}


def prior_k(avg_pace: float, games: int, k0: float, decay_games: float, floor: float) -> float:
    """Per-team prior strength in possessions: avg_pace * max(floor, K0 * max(0, 1 - games / G)); G <= 0 or inf
    means no decay."""
    decay = 1.0 if (decay_games is None or decay_games <= 0 or math.isinf(decay_games)) \
        else max(0.0, 1.0 - games / decay_games)
    return avg_pace * max(floor, k0 * decay)
