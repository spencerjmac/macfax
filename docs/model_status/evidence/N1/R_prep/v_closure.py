# R-prep closure: production compute_adjusted_ratings with the last-seasons prior (V) against the P1 numpy solve
# (backtesting.walkforward.solver with target_dev / k_games, the code the P1 held-out results came from).
# Read-only (every production call uses --out or --no-write).
# Run: python manage.py shell -c "exec(open('<this file>').read())"
import csv
import io
import json
import math
import os
import time
from datetime import date

import numpy as np
from django.core.management import call_command

from backtesting.walkforward import closure as wc
from backtesting.walkforward import data as wd
from backtesting.walkforward.solver import solve
from ncaa.analytics.ratings_prior import last_seasons_deviations
from ncaa.management.commands.compute_adjusted_ratings import Command as Solver
from ncaa.models import PipelineConfig

OUT = os.path.expanduser(os.environ.get("R_OUT", "~/Workspace/macfax-runs/rollout-v/closure"))
os.makedirs(OUT, exist_ok=True)
cfg = PipelineConfig.get_config()
K = (cfg.adj_prior_k0_games, cfg.adj_prior_decay_games, cfg.adj_prior_floor_games)
CUTS = {2015: ["2014-11-20", "2015-01-15", "2015-03-15"], 2020: ["2019-11-15", "2020-02-15"],
        2025: ["2024-11-10", "2025-01-10", "2025-03-01"], 2026: ["2025-11-15", "2026-03-15"],
        2027: ["2026-11-15", "2026-12-06"]}


def v_inputs(year, ids, init):
    x = wc.production_inputs(year, ids, init)
    dev = last_seasons_deviations(year, ids, cfg.adj_prior_seasons, cfg.adj_prior_season_rho)
    td = np.full((len(ids), 3), np.nan)
    for i, t in enumerate(ids):
        if t in dev:
            td[i] = dev[t]
    x.prior = None
    x.target_dev, x.target_fade, x.k_games = td, None, K
    return x


def p1_dev(year, ids, m=3, rho=0.5):
    """backtesting.p1.run.build_dev + weighted_dev, on the given team set."""
    index = {t: i for i, t in enumerate(ids)}
    num = np.zeros((len(ids), 3)); den = np.zeros((len(ids), 3))
    for j in range(1, m + 1):
        src = year - j
        d1 = set(wd.d1_team_set(src))
        rows = {t: v for t, v in wd.stored_final_ratings(src).items() if t in d1 and all(x is not None for x in v)}
        out = np.full((len(ids), 3), np.nan)
        if rows:
            mean = np.mean(np.array(list(rows.values()), float), axis=0)
            for t, v in rows.items():
                if t in index:
                    out[index[t]] = np.array(v, float) - mean
        w = 1.0 if j == 1 else rho ** (j - 1)
        ok = ~np.isnan(out)
        num += np.where(ok, w * out, 0.0); den += np.where(ok, w, 0.0)
    return np.where(den > 0, num / np.where(den > 0, den, 1.0), np.nan)


res = {"asof": [], "final": [], "dev": []}
for year, cuts in CUTS.items():
    ids = wd.production_team_set(year)
    idx = {t: i for i, t in enumerate(ids)}
    d = wd.load_season(year, ids, played_only=False)
    # deviations: production module vs the P1 code
    dv = last_seasons_deviations(year, ids, cfg.adj_prior_seasons, cfg.adj_prior_season_rho)
    p1 = p1_dev(year, ids)
    prod = np.full((len(ids), 3), np.nan)
    for t, v in dv.items():
        prod[idx[t]] = v
    same_nan = bool(np.array_equal(np.isnan(prod), np.isnan(p1)))
    res["dev"].append({"season": year, "teams": len(ids), "with_history": len(dv), "nan_pattern_equal": same_nan,
                       "max_abs_diff": float(np.nanmax(np.abs(prod - p1))) if len(dv) else 0.0})
    for c in cuts:
        cd = date.fromisoformat(c)
        path = os.path.join(OUT, f"prod_v_{year}_{c}.csv")
        t0 = time.perf_counter()
        call_command("compute_adjusted_ratings", season=str(year), as_of=cd, out=path, prior_mode="last_seasons",
                     stdout=io.StringIO())
        dt = time.perf_counter() - t0
        s = solve(d, cd, v_inputs(year, ids, "raw"))
        ref = {int(r["team_id"]): r for r in csv.DictReader(open(path))}
        diff = max(max(abs(s.aor[idx[t]] - float(r["adj_o"])), abs(s.adr[idx[t]] - float(r["adj_d"])),
                       abs(s.pace[idx[t]] - float(r["adj_tempo"]))) for t, r in ref.items())
        row = {"season": year, "cutoff": c, "teams": len(ref), "max_abs_diff": float(diff), "seconds": round(dt, 1),
               "pass": bool(diff <= wc.TOL_ASOF and len(ref) == len(ids))}
        res["asof"].append(row)
        print(json.dumps(row), flush=True)
    if year in (2025, 2026):
        solver = Solver()
        call_command(solver, season=str(year), no_write=True, prior_mode="last_seasons", stdout=io.StringIO())
        s = solve(d, date(year, 12, 31), v_inputs(year, ids, wc.stored_metrics_init(year, ids)))
        diff = max(max(abs(s.aor[idx[t]] - r["aor"]), abs(s.adr[idx[t]] - r["adr"]), abs(s.pace[idx[t]] - r["pace"]))
                   for t, r in solver.solved.items() if t in idx)
        row = {"season": year, "path": "full season (stored metrics start)", "teams": len(solver.solved),
               "max_abs_diff": float(diff), "pass": bool(diff <= wc.TOL_FINAL)}
        res["final"].append(row)
        print(json.dumps(row), flush=True)
for r in res["dev"]:
    print(json.dumps(r))
ok = all(r["pass"] for r in res["asof"] + res["final"]) and all(r["nan_pattern_equal"] and r["max_abs_diff"] < 1e-9
                                                                 for r in res["dev"])
res["all_pass"] = ok
json.dump(res, open(os.path.join(OUT, "closure.json"), "w"), indent=1)
print("CLOSURE", "PASS" if ok else "FAIL")
