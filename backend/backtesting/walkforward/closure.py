"""
Closure check (pre-registration, criterion 6), before any walk-forward number.

(a) The numpy solve against compute_adjusted_ratings' own --as-of output (same inputs): every team within
    0.0001 (the CSV is rounded to 4 places).
(b) The numpy solve with the stored full-season inputs (stored NationalAverages, stored metrics as start values,
    production team set, current PipelineConfig, stored projection rows by team id) against the stored final
    ratings: every team's adj_o, adj_d and adj_tempo within 0.01.
"""

from __future__ import annotations

import csv
import io
from datetime import date
from pathlib import Path

import numpy as np
from django.core.management import call_command

from backtesting.walkforward import data as wd
from backtesting.walkforward.solver import SolveInputs, solve

TOL_ASOF = 1e-4
TOL_FINAL = 0.01


def production_inputs(year: int, ids: list[int], init) -> SolveInputs:
    from ncaa.models import PipelineConfig, TeamSeasonProjection
    cfg = PipelineConfig.get_config()
    na = wd.stored_nat_avg(year)
    idx = {t: i for i, t in enumerate(ids)}
    prior = None
    if cfg.use_bpr_prior:
        prior = {idx[t]: (o, d) for t, o, d in TeamSeasonProjection.objects.filter(
            projected_season_year=year, projected_adj_o__isnull=False, projected_adj_d__isnull=False)
            .values_list("team_id", "projected_adj_o", "projected_adj_d") if t in idx}
    return SolveInputs(
        avg_ortg=na["avg_ortg"], avg_pace=na["avg_pace"], shrink_floor=cfg.adj_ratings_shrinkage_floor,
        shrink_ceiling=cfg.adj_ratings_shrinkage_ceiling, shrink_decay=cfg.adj_ratings_shrinkage_decay,
        recency_lambda=cfg.recency_lambda, importance=cfg.importance_enabled, iterations=cfg.adj_ratings_iterations,
        convergence=cfg.adj_ratings_convergence, prior=prior, prior_decay_games=cfg.bpr_prior_decay_games,
        prior_min_coverage=cfg.bpr_prior_min_coverage, init=init)


def stored_metrics_init(year: int, ids: list[int]) -> np.ndarray:
    from ncaa.models import TeamSeasonMetrics
    m = {t: (o, d, p) for t, o, d, p in TeamSeasonMetrics.all_objects.filter(
        season__year=year, is_pre_tournament=False, team_id__in=ids).values_list("team_id", "ortg", "drtg", "pace")}
    return np.array([m[t] for t in ids], float)


def check_asof(year: int, cutoffs: list[date], out_dir: Path) -> list[dict]:
    ids = wd.production_team_set(year)
    d = wd.load_season(year, ids, played_only=False)
    idx = {t: i for i, t in enumerate(ids)}
    rows = []
    for c in cutoffs:
        path = out_dir / f"prod_asof_{year}_{c}.csv"
        call_command("compute_adjusted_ratings", season=str(year), as_of=c, out=str(path), stdout=io.StringIO())
        s = solve(d, c, production_inputs(year, ids, "raw"))
        ref = {int(r["team_id"]): r for r in csv.DictReader(open(path))}
        diff = max(max(abs(s.aor[idx[t]] - float(r["adj_o"])), abs(s.adr[idx[t]] - float(r["adj_d"])),
                       abs(s.pace[idx[t]] - float(r["adj_tempo"]))) for t, r in ref.items())
        rows.append({"season": year, "cutoff": c.isoformat(), "teams": len(ref), "max_abs_diff": diff,
                     "pass": diff <= TOL_ASOF and len(ref) == len(ids)})
    return rows


def check_final(year: int) -> dict:
    ids = wd.production_team_set(year)
    d = wd.load_season(year, ids, played_only=False)
    s = solve(d, date(year, 12, 31), production_inputs(year, ids, stored_metrics_init(year, ids)))
    stored = wd.stored_final_ratings(year)
    missing = [t for t in ids if t not in stored]
    worst = (0.0, None, None)
    over = 0
    for i, t in enumerate(ids):
        if t not in stored:
            continue
        o, dd, p = stored[t]
        diffs = {"adj_o": abs(s.aor[i] - o), "adj_d": abs(s.adr[i] - dd), "adj_tempo": abs(s.pace[i] - p)}
        m = max(diffs.values())
        if m > TOL_FINAL:
            over += 1
        if m > worst[0]:
            worst = (m, t, max(diffs, key=diffs.get))
    return {"season": year, "teams": len(ids), "stored_missing": len(missing), "teams_over_tol": over,
            "max_abs_diff": worst[0], "worst_team_id": worst[1], "worst_field": worst[2],
            "iterations": s.iterations, "prior_used": s.prior_used,
            "pass": over == 0 and not missing}
