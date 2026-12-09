"""
Power 30 v2 research (step 1): a résumé + team-quality blend against the AP poll. Pure functions; the command
backtest_power30_ap feeds them.

Rankings are {team_id: position} (1 = best; AP ties share the average position). The AP poll's listed teams
are its Top 25 plus "others receiving votes", ordered by points; a team the poll does not list has no AP
position.

- Blend: S = w z(R) + (1 - w) z(P), R = the v1 résumé pillar, P = the v1 power pillar (AdjEM), each z-scored
  on the v1 pool (population SD). A time-varying w rises linearly from w_start on the first poll date of the
  window to w_end on Selection Sunday.
- Prediction: games after the poll between two AP-listed teams; the share won by the team a ranking puts
  higher (an AP tie scores 0.5 for AP). Every ranking is scored on the same games.
- Final verdict: Spearman between a poll-date ranking and the committee's top-40 seed list, over those 40
  teams. AP positions for teams AP does not list are tied just below its last listed team; `censor` applies
  the same cut to a model ranking (the like-for-like check).
- Stability: |Δposition| from the previous poll date for each team in the current top 30; previous positions
  beyond the AP list's length are censored at length + 1 (the AP has nothing finer), for AP and model alike.
"""

from statistics import median

import numpy as np
from scipy.stats import spearmanr


def zscores(values: dict, pool) -> dict:
    arr = np.array([values[t] for t in pool], dtype=float)
    mu, sd = float(arr.mean()), float(arr.std())
    if not sd > 0:
        raise ValueError("zero SD over the pool")
    return {t: (v - mu) / sd for t, v in values.items()}


def blend_positions(z_resume: dict, z_power: dict, w: float) -> dict:
    score = {t: w * z_resume[t] + (1.0 - w) * z_power[t] for t in z_resume}
    return {t: i for i, t in enumerate(sorted(score, key=lambda t: (-score[t], t)), start=1)}


def ramp_weight(frac: float, w_start: float, w_end: float) -> float:
    return w_start + (w_end - w_start) * min(1.0, max(0.0, frac))


def ap_positions(rows: list) -> dict:
    """rows: one poll's fixture rows (rank, order, points). Teams tied in the poll (the same rank, or others
    with the same points) share the average position."""
    rows = sorted(rows, key=lambda r: int(r["order"]))
    key = lambda r: ("rank", int(r["rank"])) if r["rank"] else ("points", int(r["points"]))
    pos, i = {}, 0
    while i < len(rows):
        j = i
        while j + 1 < len(rows) and key(rows[j + 1]) == key(rows[i]):
            j += 1
        for r in rows[i:j + 1]:
            pos[int(r["team_id"])] = (i + 1 + j + 1) / 2.0
        i = j + 1
    return pos


def pick_score(pos: dict, winner: int, loser: int) -> float:
    """1 if the ranking has the winner higher, 0 if lower, 0.5 on a tie."""
    a, b = pos[winner], pos[loser]
    return 1.0 if a < b else (0.0 if a > b else 0.5)


def prediction(games, listed: set, rankings: dict) -> dict:
    """games: (winner, loser) pairs; only games with both teams in `listed` count.
    Returns {name: (points, n)} for every ranking in `rankings` ({name: positions})."""
    out = {k: [0.0, 0] for k in rankings}
    for wnr, lsr in games:
        if wnr not in listed or lsr not in listed:
            continue
        for k, pos in rankings.items():
            out[k][0] += pick_score(pos, wnr, lsr)
            out[k][1] += 1
    return {k: tuple(v) for k, v in out.items()}


def final_verdict(pos: dict, seeds: dict, censor_at=None) -> float:
    """Spearman(committee overall seed, ranking position) over the committee's top-40 teams (`seeds`).
    A team missing from `pos` (AP: unlisted) or beyond censor_at takes censor_at + 1."""
    cap = censor_at if censor_at is not None else max(pos.values())
    ids = sorted(seeds, key=seeds.get)
    x = [seeds[t] for t in ids]
    y = [min(pos.get(t, cap + 1), cap + 1) for t in ids]
    return float(spearmanr(x, y).statistic)


def week_deltas(prev: dict, cur: dict, top: int = 30, censor_at=None) -> list:
    """|Δposition| for each team in cur's top `top`; previous positions past censor_at count as censor_at + 1
    (and a team absent before counts the same)."""
    cap = censor_at if censor_at is not None else max(prev.values())
    teams = [t for t, p in cur.items() if p <= top]
    return [abs(min(prev.get(t, cap + 1), cap + 1) - cur[t]) for t in teams]


def med(xs):
    return median(xs) if xs else None
