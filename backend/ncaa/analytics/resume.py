"""
Résumé metrics as of a date (Power 30 Task 3): SOR, WAB, game value and quadrant records.

Every metric scores a team's games against a benchmark team picked by as-of AdjEM rank:

- SOR: P(the rank-`sor_rank` team wins at least as many of these games, at these sites), a Poisson-binomial
  tail over its per-game win probabilities. Lower is a better résumé; sor_logit = ln(p / (1 - p)).
- WAB: sum over games of (result - the rank-`bubble_rank` team's win probability).
- Game value: per game (clip(margin, ±C) - clip(the rank-`gv_rank` team's expected margin, ±C)) / 2C,
  averaged over games, so it runs from -1 to +1. margin_cap None = uncapped: mean points above the
  benchmark's expected margin.
- Quadrants: W-L by opponent as-of rank and site, with the NCAA's NET ranges.

Inputs are plain dicts so the math is testable without a DB. Ratings are {team_id: {"aor", "adr", "pace"}}
(compute_adjusted_ratings' solved ratings); games are one row per team side:
(team_id, opponent_id, site, team_pts, opp_pts) with site "home" / "away" / "neutral" from the team's side.
Win probabilities and expected margins come from forecast_game_unrounded: forecast_game's math at full
precision (forecast_game itself rounds probabilities to 0.001 and margins to 0.1 for display).
"""

import math

from api.matchup_engine import forecast_game_unrounded

# Upper bound of opponent rank for Q1, Q2, Q3 by site (team's side); anything worse is Q4.
QUADRANT_LIMITS = {
    "home": (30, 75, 160),
    "neutral": (50, 100, 200),
    "away": (75, 135, 240),
}
LOGIT_EPS = 1e-12

# WAB bubble rank (as-of AdjEM rank), from the committee's last four at-large teams 2019-26 (Power 30 Task 4).
# 61 for every backtest season; 70 for 2027 on, when the field grows by 8 at-large teams.
BUBBLE_RANK = 61
BUBBLE_RANK_2027 = 70


def default_bubble_rank(season_year: int) -> int:
    return BUBBLE_RANK_2027 if season_year >= 2027 else BUBBLE_RANK


def poisson_binomial_tail(probs, k: int) -> float:
    """P(sum of independent Bernoulli(p_i) >= k)."""
    if k <= 0:
        return 1.0
    dist = [1.0]  # dist[j] = P(j successes so far)
    for p in probs:
        nxt = [0.0] * (len(dist) + 1)
        for j, q in enumerate(dist):
            nxt[j] += q * (1.0 - p)
            nxt[j + 1] += q * p
        dist = nxt
    return float(min(1.0, max(0.0, sum(dist[k:]))))


def logit(p: float) -> float:
    p = min(1.0 - LOGIT_EPS, max(LOGIT_EPS, p))
    return math.log(p / (1.0 - p))


def quadrant(opp_rank: int, site: str) -> int:
    for q, limit in enumerate(QUADRANT_LIMITS[site], start=1):
        if opp_rank <= limit:
            return q
    return 4


def clip(x: float, cap: float) -> float:
    return max(-cap, min(cap, x))


def game_value(margin: float, bench_margin: float, cap) -> float:
    """Per game: (clip(margin, ±C) - clip(benchmark margin, ±C)) / 2C. cap None = uncapped: the plain point
    difference margin - benchmark margin (scale differs, but game value is z-scored downstream)."""
    if cap is None:
        return margin - bench_margin
    return (clip(margin, cap) - clip(bench_margin, cap)) / (2.0 * cap)


def rank_teams(ratings: dict, team_ids) -> list:
    """team ids with a rating, best AdjEM (aor - adr) first; ties broken by team id."""
    rated = [t for t in team_ids if t in ratings]
    return sorted(rated, key=lambda t: (-(ratings[t]["aor"] - ratings[t]["adr"]), t))


def _rank_desc(values: dict, reverse: bool) -> dict:
    """1-based ranks; None last."""
    present = sorted((t for t in values if values[t] is not None), key=lambda t: (values[t], t) if not reverse
                     else (-values[t], t))
    ranks = {t: i for i, t in enumerate(present, start=1)}
    nxt = len(present) + 1
    for t in values:
        if values[t] is None:
            ranks[t] = nxt
    return ranks


def build_resume(games, ratings: dict, team_ids, *, nat_avg_ortg: float, hca_points: float, sigma: float,
                 sor_rank: int = 25, bubble_rank: int = BUBBLE_RANK, gv_rank: int = 5,
                 margin_cap=15.0, eff_weights=None) -> tuple:
    """Résumé rows, one per team in `team_ids`, and a dict of benchmark team ids.

    A game counts only when both teams are in `team_ids` and rated (caller passes D-I-that-season teams).
    """
    team_ids = list(team_ids)
    members = set(team_ids)
    ranked = rank_teams(ratings, team_ids)
    rank = {t: i for i, t in enumerate(ranked, start=1)}
    for name, r in (("sor_rank", sor_rank), ("bubble_rank", bubble_rank), ("gv_rank", gv_rank)):
        if not 1 <= r <= len(ranked):
            raise ValueError(f"{name}={r} outside 1..{len(ranked)} rated teams")
    bench = {"sor": ranked[sor_rank - 1], "bubble": ranked[bubble_rank - 1], "gv": ranked[gv_rank - 1]}

    cache: dict = {}

    def forecast(a: int, b: int, site: str) -> tuple:
        key = (a, b, site)
        if key not in cache:
            ra, rb = ratings[a], ratings[b]
            f = forecast_game_unrounded(
                adj_o_a=ra["aor"], adj_d_a=ra["adr"], adj_em_a=ra["aor"] - ra["adr"], tempo_a=ra["pace"],
                adj_o_b=rb["aor"], adj_d_b=rb["adr"], adj_em_b=rb["aor"] - rb["adr"], tempo_b=rb["pace"],
                nat_avg_ortg=nat_avg_ortg, hca_points=hca_points, sigma=sigma, site=site, eff_weights=eff_weights)
            cache[key] = (f["prob_a"], f["margin"])
        return cache[key]

    per_team = {t: [] for t in team_ids}
    for team_id, opp_id, site, pts, opp_pts in games:
        if team_id not in members or opp_id not in members or team_id not in rank or opp_id not in rank:
            continue
        per_team[team_id].append((opp_id, site, pts, opp_pts))

    rows = {}
    for t in team_ids:
        gs = per_team[t]
        wins = sum(1 for _, _, p, o in gs if p > o)
        sor_probs, wab, gv, quads = [], 0.0, [], [[0, 0] for _ in range(4)]
        for opp, site, p, o in gs:
            won = p > o
            sor_probs.append(forecast(bench["sor"], opp, site)[0])
            wab += int(won) - forecast(bench["bubble"], opp, site)[0]
            gv.append(game_value(p - o, forecast(bench["gv"], opp, site)[1], margin_cap))
            quads[quadrant(rank[opp], site) - 1][0 if won else 1] += 1
        sor_p = poisson_binomial_tail(sor_probs, wins)
        row = {
            "team_id": t,
            "adj_em": (ratings[t]["aor"] - ratings[t]["adr"]) if t in ratings else None,
            "rank_adj_em": rank.get(t),
            "games": len(gs), "wins": wins, "losses": len(gs) - wins,
            "sor_p": sor_p, "sor_logit": logit(sor_p),
            "wab": wab,
            "game_value": (sum(gv) / len(gv)) if gv else None,
        }
        for q in range(4):
            row[f"q{q + 1}_w"], row[f"q{q + 1}_l"] = quads[q]
        rows[t] = row

    for col, key, reverse in (("sor_rank", "sor_p", False), ("wab_rank", "wab", True),
                              ("game_value_rank", "game_value", True)):
        r = _rank_desc({t: rows[t][key] for t in rows}, reverse)
        for t in rows:
            rows[t][col] = r[t]
    return [rows[t] for t in team_ids], bench
