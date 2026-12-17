"""
CFB benchmark predictors built in-house (CR-1). Benchmarks only: nothing here feeds a rating we publish.

- elo_run: a 538-style Elo with a margin-of-victory multiplier, run over seasons in order, predicted as of the
  day before each game. The rating difference is mapped to points by the caller (leave-one-season-out OLS).
- SRS and the other baselines are the L1 machinery with other constants (see cfb.l1 / the CR-1 harness).
"""

from __future__ import annotations

import math

import numpy as np

from cfb.l1 import Season

ELO_BASE = 1500.0
ELO_FCS_BASE = 1000.0      # about 500 Elo ~ 27 points at ~19 Elo per point (a 400 gap is a 91% favourite, ~21 points)
ELO_HFA = 65.0             # Elo points of home field (~3.4 points); fixed, not tuned
SRS = {"cap": 1000.0, "lam": 1e-3, "kappa": 0.0, "lam_fcs": 1e-3}   # uncapped least squares, no prior


def elo_run(seasons: list[Season], K: float, carry: float, hfa: float = ELO_HFA) -> dict[int, np.ndarray]:
    """Year -> pre-game rating difference (home - away, home field NOT included) for every game of the season,
    in the Season's game order. Same-day games are all predicted before any of that day's results.

    Season rollover: r <- carry * r + (1 - carry) * base(level last season). New teams start at the base of
    their level. Update: r_home += K * mult * (S - E), E from the difference plus home field (none at neutral
    sites); mult = ln(|margin| + 1) * 2.2 / (0.001 * winner's Elo edge + 2.2) (538's NFL form), edge floored so
    the denominator stays above 0.5."""
    rating: dict[int, float] = {}
    level: dict[int, str] = {}
    out: dict[int, np.ndarray] = {}
    for s in seasons:
        base_of = lambda lv: ELO_BASE if lv == "fbs" else ELO_FCS_BASE  # noqa: E731
        for t in list(rating):
            rating[t] = carry * rating[t] + (1.0 - carry) * base_of(level.get(t, "fbs"))
        this_level = {t: ("fcs" if f else "fbs") for t, f in zip(s.team_ids, s.is_fcs)}
        for t, lv in this_level.items():
            rating.setdefault(t, base_of(lv))
            level[t] = lv
        n = len(s.home)
        pre = np.zeros(n)
        ids = s.team_ids
        i = 0
        while i < n:
            j = i
            while j < n and s.day[j] == s.day[i]:
                j += 1
            for g in range(i, j):          # predictions for the day first (teams play once a day)
                pre[g] = rating[ids[s.home[g]]] - rating[ids[s.away[g]]]
            for g in range(i, j):
                h, a = ids[s.home[g]], ids[s.away[g]]
                d = rating[h] - rating[a] + (0.0 if s.neutral[g] else hfa)
                m = s.margin[g]
                exp = 1.0 / (1.0 + 10.0 ** (-d / 400.0))
                score = 1.0 if m > 0 else 0.0 if m < 0 else 0.5
                win_edge = d if m > 0 else -d
                mult = math.log(abs(m) + 1.0) * 2.2 / max(0.001 * win_edge + 2.2, 0.5)
                delta = K * mult * (score - exp)
                rating[h] += delta
                rating[a] -= delta
            i = j
        out[s.year] = pre
    return out
