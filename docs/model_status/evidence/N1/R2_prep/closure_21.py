# R2-prep closure: production model 2.1 (compute_adjusted_ratings with V + the luck-neutral rescoring, and the
# matchup engine's additive forecast) against the walk-forward harness (backtesting.walkforward.solver with
# target_dev / k_games / luck, the code P2d and P2f were judged on; backtesting.p2f.run.forecast).
# Read-only: the config is patched in memory (nothing saved), every production solve is --no-write.
# Run from backend/: python manage.py shell -c "exec(open('<this file>').read())"
# Output: R_OUT (default ~/Workspace/macfax-runs/r2prep/closure)/closure_21.json; prints CLOSURE PASS / FAIL.
import io
import json
import os
import time
from datetime import date, timedelta
from unittest import mock

import numpy as np
from django.core.management import call_command
from scipy.stats import norm

from api.matchup_engine import forecast_game_unrounded
from backtesting.p2d import run as p2d
from backtesting.p2f import run as p2f
from backtesting.walkforward import closure as wc
from backtesting.walkforward import data as wd
from backtesting.walkforward.solver import solve
from ncaa.analytics.luck_neutral import prior_season_k
from ncaa.analytics.ratings_prior import last_seasons_deviations
from ncaa.management.commands.compute_adjusted_ratings import Command as Solver
from ncaa.models import PipelineConfig

TOL = 1e-9
OUT = os.path.expanduser(os.environ.get("R_OUT", "~/Workspace/macfax-runs/r2prep/closure"))
os.makedirs(OUT, exist_ok=True)
real = PipelineConfig.get_config()
cfg = PipelineConfig.objects.get(pk=1)            # an in-memory copy: switched to 2.1, never saved
cfg.adj_prior_mode, cfg.model_21 = PipelineConfig.ADJ_PRIOR_LAST_SEASONS, True
K = (cfg.adj_prior_k0_games, cfg.adj_prior_decay_games, cfg.adj_prior_floor_games)
A, D = PipelineConfig.FORECAST_EFF_WEIGHTS
# 2027 is the season 2.1 is for; 2015 / 2020 / 2025 run with both guards moved back (in memory only) to test the
# port on full seasons of data
CUTS = {2015: ["2014-11-20", "2015-01-15", "2015-03-15"], 2020: ["2019-11-15", "2020-02-15"],
        2025: ["2024-11-10", "2025-01-10", "2025-03-01"], 2027: ["2026-11-15", "2026-11-30", "2026-12-07"]}
p2d.prepare(list(CUTS), lambda m: None)          # the harness's k_FT, k_3 (from season S-1)


def h_inputs(year, ids, init):
    x = wc.production_inputs(year, ids, init)
    dev = last_seasons_deviations(year, ids, cfg.adj_prior_seasons, cfg.adj_prior_season_rho)
    td = np.full((len(ids), 3), np.nan)
    for i, t in enumerate(ids):
        if t in dev:
            td[i] = dev[t]
    x.prior, x.target_dev, x.target_fade, x.k_games = None, td, None, K
    x.luck = ("d2", PipelineConfig.LUCK_R, p2d.K[year]["k_ft"], p2d.K[year]["k_3"])
    return x


def prod_solve(year, **kw):
    s = Solver()
    with mock.patch.object(PipelineConfig, "get_config", return_value=cfg), \
            mock.patch.object(PipelineConfig, "MODEL_21_FIRST_SEASON", min(year, 2027)), \
            mock.patch.object(PipelineConfig, "ADJ_PRIOR_V_FIRST_SEASON", min(year, 2027)):
        call_command(s, season=str(year), no_write=True, stdout=io.StringIO(), **kw)
    return s


def diff(s, solver, idx):
    return max(max(abs(s.aor[idx[t]] - r["aor"]), abs(s.adr[idx[t]] - r["adr"]), abs(s.pace[idx[t]] - r["pace"]))
               for t, r in solver.solved.items() if t in idx)


def forecast_closure(sol, ids, idx, games, avg, hca, sigma):
    """Production forecast (engine, per game) vs the harness's vectorised additive forecast, same ratings."""
    h = np.array([idx[g[0]] for g in games], int); a = np.array([idx[g[1]] for g in games], int)
    neu = np.array([g[2] for g in games], bool)
    arr = {"o_h": sol.aor[h], "d_h": sol.adr[h], "t_h": sol.pace[h], "o_a": sol.aor[a], "d_a": sol.adr[a],
           "t_a": sol.pace[a], "avg": np.full(len(games), avg)}
    m0, tot = p2f.forecast(arr, A, D)
    m_h = m0 + np.where(neu, 0.0, hca)
    p_h = norm.cdf(m_h / sigma)
    worst = [0.0, 0.0, 0.0]
    for i, g in enumerate(games):
        f = forecast_game_unrounded(
            adj_o_a=arr["o_h"][i], adj_d_a=arr["d_h"][i], adj_em_a=arr["o_h"][i] - arr["d_h"][i], tempo_a=arr["t_h"][i],
            adj_o_b=arr["o_a"][i], adj_d_b=arr["d_a"][i], adj_em_b=arr["o_a"][i] - arr["d_a"][i], tempo_b=arr["t_a"][i],
            nat_avg_ortg=avg, hca_points=hca, sigma=sigma, site="neutral" if neu[i] else "home", eff_weights=(A, D))
        worst = [max(worst[0], abs(f["margin"] - m_h[i])), max(worst[1], abs(f["total"] - tot[i])),
                 max(worst[2], abs(f["prob_a"] - p_h[i]))]
    return {"games": len(games), "margin": worst[0], "total": worst[1], "prob": worst[2]}


res = {"k": [], "asof": [], "final": [], "forecast": []}
for year, cuts in CUTS.items():
    ids = wd.production_team_set(year)
    idx = {t: i for i, t in enumerate(ids)}
    d = wd.load_season(year, ids, played_only=False)
    kp = prior_season_k(year)
    kh = (p2d.K[year]["k_ft"], p2d.K[year]["k_3"])
    res["k"].append({"season": year, "prod": kp, "harness": kh, "max_abs_diff": max(abs(kp[0] - kh[0]), abs(kp[1] - kh[1])),
                     "pass": bool(max(abs(kp[0] - kh[0]), abs(kp[1] - kh[1])) <= TOL * max(1.0, kh[0]))})
    na = wd.stored_nat_avg(year)
    for c in cuts:
        cd = date.fromisoformat(c)
        t0 = time.perf_counter()
        ps = prod_solve(year, as_of=cd)
        dt = time.perf_counter() - t0
        s = solve(d, cd, h_inputs(year, ids, "raw"))
        dd = diff(s, ps, idx)
        row = {"season": year, "cutoff": c, "teams": len(ps.solved), "luck": list(ps.luck or ()), "prior": ps.prior_mode,
               "max_abs_diff": float(dd), "seconds": round(dt, 1),
               "pass": bool(dd <= TOL and len(ps.solved) == len(ids) and ps.luck is not None)}
        res["asof"].append(row)
        print(json.dumps(row), flush=True)
        # the first game day after the cutoff, forecast from these ratings (stored average, HCA 3.2, sigma 2.1)
        later = sorted(set(d.date[d.date > cd.toordinal()].tolist()))
        day = later[0] if later else -1
        pick = ((d.date == day) & (d.team >= 0) & (d.opp >= 0)
                & ((d.home_away == "H") | ((d.home_away == "N") & (d.team < d.opp))))
        games = [(int(d.team_ids[d.team[i]]), int(d.team_ids[d.opp[i]]), bool(d.neutral[i] or d.home_away[i] == "N"))
                 for i in np.flatnonzero(pick)]
        src = "final games"
        if not games:     # the cutoff is the last played day: the next scheduled day's games instead
            from ncaa.models import Game
            sched = Game.objects.filter(season_year=year, status="scheduled", game_date__gt=cd,
                                        home_team_id__in=idx, away_team_id__in=idx).order_by("game_date")
            first = sched.values_list("game_date", flat=True).first()
            games = [(h, a, bool(n)) for h, a, n in sched.filter(game_date=first)
                     .values_list("home_team_id", "away_team_id", "neutral_site")] if first else []
            src = f"scheduled games {first}"
        fr = forecast_closure(s, ids, idx, games, na["avg_ortg"], 3.2, PipelineConfig.FORECAST_SIGMA_21)
        fr.update({"season": year, "cutoff": c, "source": src,
                   "pass": bool(fr["games"] > 0 and max(fr["margin"], fr["total"], fr["prob"]) <= TOL)})
        res["forecast"].append(fr)
        print(json.dumps(fr), flush=True)
    if year in (2025, 2027):
        ps = prod_solve(year)
        s = solve(d, date(year, 12, 31), h_inputs(year, ids, wc.stored_metrics_init(year, ids)))
        dd = diff(s, ps, idx)
        row = {"season": year, "path": "full season (stored metrics start)", "teams": len(ps.solved),
               "max_abs_diff": float(dd), "pass": bool(dd <= TOL and ps.luck is not None)}
        res["final"].append(row)
        print(json.dumps(row), flush=True)
for r in res["k"]:
    print(json.dumps(r))
ok = all(r["pass"] for r in res["k"] + res["asof"] + res["final"] + res["forecast"])
assert real.model_21 == PipelineConfig.objects.get(pk=1).model_21    # nothing saved
res["tol"] = TOL
res["all_pass"] = ok
json.dump(res, open(os.path.join(OUT, "closure_21.json"), "w"), indent=1)
print("CLOSURE", "PASS" if ok else "FAIL")
