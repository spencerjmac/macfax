"""
Luck-neutral game efficiencies for model 2.1 (N1 P2d, docs/model_status/prereg/N1_P2d_luck.md; variant d2 at
r = PipelineConfig.LUCK_R, ruling 2026-12-19). The production port of backtesting.walkforward.solver.luck_deltas /
as_of_rates and backtesting.p2d.run.prepare; closure against them: docs/model_status/evidence/N1/R2_prep.

Before the solve, each team-game row's points are rescored: free throws at the shooting team's FT%, and threes
pulled toward its 3P% by r, both rates over the rows in the solve (games on or before the cutoff) and shrunk to
the league rate with prior strengths k_FT, k_3 in attempts (empirical Bayes on season S-1's final D-I team
totals). A row whose box is missing or inconsistent is left as it is.
"""

from __future__ import annotations

import math
from collections import defaultdict


def box_ok(fga, ftm, fta, fg3m, fg3a) -> bool:
    """The walk-forward's consistent-box test: shots taken, made <= attempted, nothing negative."""
    return fga > 0 and 0 <= ftm <= fta and 0 <= fg3m <= fg3a


def _f(v) -> float:
    return float(v or 0)


def _row_box(r):
    return _f(r["fga"]), _f(r["ftm"]), _f(r["fta"]), _f(r["fg3m"]), _f(r["fg3a"])


def eb_k(made: list, att: list) -> float:
    """Empirical-Bayes prior strength in attempts from team totals: p(1-p) / tau^2 (inf if tau^2 <= 0), over
    teams with attempts; tau^2 = sample variance of the team rates (ddof 1) minus the mean binomial variance."""
    pairs = [(m, a) for m, a in zip(made, att) if a > 0]
    if len(pairs) < 2:
        return math.inf      # no spread to estimate: every team at the league rate
    m_tot, a_tot = sum(m for m, _ in pairs), sum(a for _, a in pairs)
    p = m_tot / a_tot
    rates = [m / a for m, a in pairs]
    n = len(rates)
    mean = sum(rates) / n
    var = sum((x - mean) ** 2 for x in rates) / (n - 1)
    tau2 = var - sum(p * (1 - p) / a for _, a in pairs) / n
    return p * (1 - p) / tau2 if tau2 > 0 else math.inf


def prior_season_k(season_year: int) -> tuple[float, float]:
    """(k_FT, k_3) from season S-1's final D-I team totals: rows of played final games with both teams D-I that
    season and a consistent box (backtesting.p2d.run.prepare)."""
    from ncaa.models import Season, TeamGameStats
    from ncaa.utils.d1 import d1_q
    from ncaa.utils.played_games import played_games_q

    prev = Season.objects.get(year=int(season_year) - 1)
    q = (d1_q(prev, "team") & d1_q(prev, "opponent") & played_games_q("game__"))
    tot = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])
    for r in TeamGameStats.objects.filter(q, game__season_year=prev.year, game__status="final").values(
            "team_id", "fga", "ftm", "fta", "fg3m", "fg3a"):
        fga, ftm, fta, m3, a3 = _row_box(r)
        if not box_ok(fga, ftm, fta, m3, a3):
            continue
        t = tot[r["team_id"]]
        t[0] += ftm; t[1] += fta; t[2] += m3; t[3] += a3
    teams = sorted(tot)
    return (eb_k([tot[t][0] for t in teams], [tot[t][1] for t in teams]),
            eb_k([tot[t][2] for t in teams], [tot[t][3] for t in teams]))


def as_of_rates(rows, team_ids, k_ft: float, k_3: float) -> tuple[dict, dict]:
    """team_id -> shrunk FT% and 3P% over its own rows with a consistent box; rows of teams outside team_ids
    (the solve's team set) do not count, the league rate is over the same rows."""
    team_ids = set(team_ids)
    tot = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])
    for r in rows:
        if r["team_id"] not in team_ids:
            continue
        fga, ftm, fta, m3, a3 = _row_box(r)
        if not box_ok(fga, ftm, fta, m3, a3):
            continue
        t = tot[r["team_id"]]
        t[0] += ftm; t[1] += fta; t[2] += m3; t[3] += a3

    def shrunk(i_m, i_a, k):
        m_all = sum(t[i_m] for t in tot.values())
        a_all = sum(t[i_a] for t in tot.values())
        lg = m_all / a_all if a_all > 0 else 0.0
        out = {}
        for tid in team_ids:
            m, a = (tot[tid][i_m], tot[tid][i_a]) if tid in tot else (0.0, 0.0)
            if math.isinf(k):
                out[tid] = lg
            else:
                out[tid] = (m + k * lg) / (a + k) if a + k > 0 else lg
        return out

    return shrunk(0, 1, k_ft), shrunk(2, 3, k_3)


def luck_deltas(rows, stats_lookup, team_ids, r: float, k_ft: float, k_3: float) -> dict:
    """(game_id, team_id) -> (points change of the team's own shooting, of its opponent's shooting) for every
    row in rows; the solve uses 100 (pts + own) / poss and 100 (opp_pts + opp) / poss."""
    p_ft, p_3 = as_of_rates(rows, team_ids, k_ft, k_3)

    def delta(row, tid):
        fga, ftm, fta, m3, a3 = _row_box(row)
        if not box_ok(fga, ftm, fta, m3, a3) or tid not in p_ft:
            return 0.0
        return (fta * p_ft[tid] - ftm) + 3 * r * (a3 * p_3[tid] - m3)

    out = {}
    for row in rows:
        opp = stats_lookup.get((row["game_id"], row["opponent_id"]))
        out[(row["game_id"], row["team_id"])] = (
            delta(row, row["team_id"]), delta(opp, row["opponent_id"]) if opp is not None else 0.0)
    return out
