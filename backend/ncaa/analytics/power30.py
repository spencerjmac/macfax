"""
Power 30 composite and head-to-head engine (Power 30 Task 5). Pure math; compute_power30 feeds it.

Per team (0-game teams excluded; every input must be finite):
- Inputs, all "higher is better": SOR as -sor_logit, WAB, game value, AdjEM with the BPR prior and AdjEM
  without it. SOR, WAB and game value must each have a positive Spearman correlation with AdjEM (prior)
  across the pool, or the build stops.
- Pool = top `pool_size` by AdjEM rank (prior) union top `pool_size` by WAB rank. Every team is z-scored
  with the pool's mean and SD (population SD).
- Résumé R = w_sor z(SOR) + w_wab z(WAB) + w_gv z(GV) + w_qs z(QS). Power P = mean(z AdjEM prior, z AdjEM no prior).
  QS (quadrant score) = Q1 wins + 0.5 Q2 wins - Q3 losses - 2 Q4 losses, higher is better; it needs the
  teams' q1_w/q2_w/q3_l/q4_l and enters only when w_qs is nonzero (z-scored on the pool like the rest).
  Composite = w_resume R + (1 - w_resume) P.
- Pillar correlation r = Pearson(R, P) over the pool; VIF = 1 / (1 - r^2).
- Head-to-head: pairs (A, B), both in the pool, where A ranks below B on the composite, A won their season
  series (more wins than B; splits ignored) and the gap composite(B) - composite(A) <= tau x the pool's
  composite SD.
  Smallest gap first; when neither team has been touched, A moves directly ahead of B and both are touched.
"""

import math
from collections import defaultdict

import numpy as np
from scipy.stats import spearmanr

INPUTS = ("sor", "wab", "gv", "adj_em_prior", "adj_em_no_prior")
QS_KEYS = ("q1_w", "q2_w", "q3_l", "q4_l")


def quadrant_score(d: dict) -> float:
    return d["q1_w"] + 0.5 * d["q2_w"] - d["q3_l"] - 2.0 * d["q4_l"]


def series_wins(games) -> dict:
    """{(team, opp): wins} from per-side game rows (team_id, opp_id, site, pts, opp_pts)."""
    wins = defaultdict(int)
    for team_id, opp_id, _site, pts, opp_pts in games:
        if pts > opp_pts:
            wins[(team_id, opp_id)] += 1
    return dict(wins)


def _order(values: dict) -> list:
    """Team ids, highest value first; ties by team id."""
    return sorted(values, key=lambda t: (-values[t], t))


def head_to_head(order: list, composite: dict, wins: dict, threshold: float, eligible=None) -> tuple:
    """Apply head-to-head moves to `order` (best first). Returns (new order, {moved A: B it moved ahead of}).

    eligible: when given, only pairs with both teams in it count (build_power30 passes the pool).
    """
    pos = {t: i for i, t in enumerate(order)}
    pairs = []
    for (a, b), w_ab in wins.items():
        if a not in pos or b not in pos or pos[a] < pos[b]:
            continue
        if eligible is not None and (a not in eligible or b not in eligible):
            continue
        if w_ab <= wins.get((b, a), 0):
            continue
        gap = composite[b] - composite[a]
        if gap <= threshold:
            pairs.append((gap, pos[b], pos[a], a, b))
    pairs.sort()
    order = list(order)
    touched, moved = set(), {}
    for _gap, _pb, _pa, a, b in pairs:
        if a in touched or b in touched:
            continue
        order.remove(a)
        order.insert(order.index(b), a)
        touched.update((a, b))
        moved[a] = b
    return order, moved


def build_power30(teams: dict, wins: dict, *, pool_size: int = 100, w_resume: float = 0.60,
                  w_sor: float = 0.35, w_wab: float = 0.30, w_gv: float = 0.35, w_qs: float = 0.0,
                  tau: float = 0.30) -> tuple:
    """teams: {team_id: {"games", "sor_logit", "wab", "game_value", "adj_em_prior", "adj_em_no_prior"}}.

    Returns (rows best first, stats). Rows carry rank (after head-to-head), composite and its pre-H2H rank,
    résumé and power scores and ranks, each input's raw value and z, in_pool, h2h_moved and h2h_over.
    """
    played = {t: d for t, d in teams.items() if d.get("games")}
    has_qs = bool(played) and all(all(k in d for k in QS_KEYS) for d in played.values())
    if w_qs and not has_qs:
        raise ValueError("w_qs is nonzero but teams have no quadrant records")
    inputs = INPUTS + (("qs",) if has_qs else ())
    vals = {}
    for t, d in played.items():
        v = {"sor": None if d["sor_logit"] is None else -d["sor_logit"], "wab": d["wab"], "gv": d["game_value"],
             "adj_em_prior": d["adj_em_prior"], "adj_em_no_prior": d["adj_em_no_prior"]}
        if has_qs:
            v["qs"] = quadrant_score(d)
        bad = [k for k, x in v.items() if x is None or not math.isfinite(x)]
        if bad:
            raise ValueError(f"team {t}: non-finite {bad}")
        vals[t] = v
    if not vals:
        raise ValueError("no teams with games")

    em_order = _order({t: v["adj_em_prior"] for t, v in vals.items()})
    wab_order = _order({t: v["wab"] for t, v in vals.items()})
    pool = set(em_order[:pool_size]) | set(wab_order[:pool_size])
    pool_ids = sorted(pool)

    direction = {}
    for k in ("sor", "wab", "gv") + (("qs",) if w_qs else ()):
        rho = float(spearmanr([vals[t][k] for t in pool_ids], [vals[t]["adj_em_prior"] for t in pool_ids]).statistic)
        if not rho > 0:
            raise ValueError(f"direction: Spearman({k}, AdjEM) over the pool is {rho:.3f}, not positive")
        direction[k] = rho

    z = {t: {} for t in vals}
    for k in inputs:
        arr = np.array([vals[t][k] for t in pool_ids], dtype=float)
        mu, sd = float(arr.mean()), float(arr.std())
        if not sd > 0:
            raise ValueError(f"{k}: zero SD over the pool")
        for t in vals:
            z[t][k] = (vals[t][k] - mu) / sd

    resume = {t: w_sor * z[t]["sor"] + w_wab * z[t]["wab"] + w_gv * z[t]["gv"]
              + (w_qs * z[t]["qs"] if w_qs else 0.0) for t in vals}
    power = {t: (z[t]["adj_em_prior"] + z[t]["adj_em_no_prior"]) / 2.0 for t in vals}
    composite = {t: w_resume * resume[t] + (1.0 - w_resume) * power[t] for t in vals}

    r = float(np.corrcoef([resume[t] for t in pool_ids], [power[t] for t in pool_ids])[0, 1])
    vif = 1.0 / (1.0 - r * r) if abs(r) < 1 else math.inf
    comp_sd = float(np.std([composite[t] for t in pool_ids]))
    threshold = tau * comp_sd

    comp_order = _order(composite)
    final, moved = head_to_head(comp_order, composite, wins, threshold, eligible=pool)
    comp_rank = {t: i for i, t in enumerate(comp_order, start=1)}
    res_rank = {t: i for i, t in enumerate(_order(resume), start=1)}
    pow_rank = {t: i for i, t in enumerate(_order(power), start=1)}

    rows = []
    for i, t in enumerate(final, start=1):
        row = {"rank": i, "team_id": t, "composite": composite[t], "composite_rank": comp_rank[t],
               "resume_score": resume[t], "resume_rank": res_rank[t],
               "power_score": power[t], "power_rank": pow_rank[t]}
        for k in inputs:
            row[k] = vals[t][k]
            row[f"z_{k}"] = z[t][k]
        row.update(in_pool=t in pool, h2h_moved=t in moved, h2h_over=moved.get(t))
        rows.append(row)
    stats = {"n": len(rows), "pool_n": len(pool), "pillar_r": r, "vif": vif, "pool_composite_sd": comp_sd,
             "h2h_threshold": threshold, "h2h_moves": len(moved), "direction": direction,
             "excluded": sorted(set(teams) - set(vals))}
    return rows, stats


def blend_v2(rows: list, w_resume: float = 0.5) -> tuple:
    """Power 30 v2 from build_power30 rows built with w_resume=1.0 and tau=0 (every row carries resume_score,
    power_score and in_pool). Both scores are z-scored again on the pool (population SD), then
    S = w z(résumé) + (1 - w) z(power). Returns (rows best first, with rank, composite = S, z_resume, z_power,
    resume_rank and power_pillar_rank added; copies, input untouched). Ties break on team id, as in the
    research harness (power30_ap.blend_positions)."""
    pool = [r["team_id"] for r in rows if r["in_pool"]]
    if not pool:
        raise ValueError("empty pool")
    by_team = {r["team_id"]: r for r in rows}
    z = {}
    for key in ("resume_score", "power_score"):
        arr = np.array([by_team[t][key] for t in pool], dtype=float)
        mu, sd = float(arr.mean()), float(arr.std())
        if not sd > 0:
            raise ValueError(f"{key}: zero SD over the pool")
        z[key] = {t: (r[key] - mu) / sd for t, r in by_team.items()}
    score = {t: w_resume * z["resume_score"][t] + (1.0 - w_resume) * z["power_score"][t] for t in by_team}
    order = _order(score)
    res_rank = {t: i for i, t in enumerate(_order(z["resume_score"]), start=1)}
    pow_rank = {t: i for i, t in enumerate(_order(z["power_score"]), start=1)}
    out = []
    for i, t in enumerate(order, start=1):
        row = dict(by_team[t])
        row.update(rank=i, composite=score[t], z_resume=z["resume_score"][t], z_power=z["power_score"][t],
                   resume_rank=res_rank[t], power_pillar_rank=pow_rank[t])
        out.append(row)
    return out
