"""
N1 P2b: recency weighting of the games in the solve (docs/model_status/prereg/N1_P2b_recency.md).

Specs ("VR", "exp", lam) / ("VR", "pw", D, F) / ("VR", "none"): V+d2 (r 0.25) with only the recency weighting
changed. Everything else goes to the P1 / P2d tasks unchanged.
"""

from __future__ import annotations

import dataclasses
import math
from datetime import date

import numpy as np

from backtesting.p1 import run as pr
from backtesting.p2d import run as p2d
from backtesting.walkforward import run as wr
from backtesting.walkforward.solver import hca_asof, solve

BASE = p2d.spec("d2", 0.25)
SPEC_NONE = ("VR", "none")
LAMBDAS = [0.001, 0.002, 0.003, 0.004, 0.006, 0.008, 0.012]
DS = [20.0, 30.0, 40.0, 60.0, 80.0, 120.0]
FS = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]
EXT = {"lam": {"low": 0.0005, "high": 0.016}, "D": {"low": 10.0, "high": 160.0}}


def inputs(year: int, i: int, spec: tuple):
    x = p2d.inputs(year, i, BASE)
    kind = spec[1]
    if kind == "exp":
        return dataclasses.replace(x, recency_lambda=spec[2])
    if kind == "pw":
        return dataclasses.replace(x, recency=("pw", spec[2], spec[3]))
    if kind == "none":
        return dataclasses.replace(x, recency=("none",))
    raise ValueError(spec)


def run_vr(task):
    year, spec, mode = task
    c = wr._CTX[year]
    d, ev = c.d, c.ev
    m0, tot = np.empty(len(ev.game)), np.empty(len(ev.game))
    hca_cur, hca_n = np.zeros(len(c.days)), np.zeros(len(c.days), np.int64)
    for i, day in enumerate(c.days):
        cutoff = date.fromordinal(int(day) - 1)
        sol = solve(d, cutoff, inputs(year, i, spec))
        est, n = hca_asof(d, cutoff, sol)
        hca_cur[i], hca_n[i] = (0.0 if math.isnan(est) else est), n
        g = c.game_day == i
        h, a = ev.home[g], ev.away[g]
        m0[g], tot[g] = wr.neutral_forecast(sol.aor[h], sol.adr[h], sol.pace[h], sol.aor[a], sol.adr[a],
                                            sol.pace[a], c.natavg[i, 0])
    if mode == "sae":
        hca_g = wr.blend(hca_cur, hca_n, c.prior_hca, pr.PG)[c.game_day] * (~ev.neutral)
        act = ev.home_score - ev.away_score
        return task, float(np.abs(m0 + hca_g - act).sum())
    return task, {"m0": m0, "tot": tot, "hca_cur": hca_cur, "hca_n": hca_n}


def dispatch(task):
    t = task[1][0]
    return run_vr(task) if t == "VR" else (p2d.run_vl(task) if t == "VL" else pr.run_task(task))


class Runner(pr.Runner):
    def _pool(self, tasks):
        from multiprocessing import get_context

        from django.db import connections
        connections.close_all()
        with get_context("fork").Pool(self.workers) as pool:
            yield from pool.imap_unordered(dispatch, tasks, chunksize=1)


def grid_points(kind: str, lams, ds) -> list[tuple]:
    if kind == "exp":
        return [(lam, ("VR", "exp", lam)) for lam in lams]
    return [((D, F), ("VR", "pw", D, F)) for D in ds for F in FS]


def tune(runner, points, train) -> dict:
    n = sum(len(wr._CTX[y].ev.game) for y in train)
    best = None
    for idx, (pt, spec) in enumerate(points):
        tot = sum(runner.sae[(y, spec)] for y in train)
        k = (tot / n, idx)
        if best is None or k < best[0]:
            best = (k, pt, spec)
    return {"point": best[1], "spec": best[2], "train_mae": best[0][0]}


def tune_all(runner, kind: str, log=print):
    """Nested LOSO with one widening at an end picked by a fold."""
    lams, ds = list(LAMBDAS), list(DS)
    used = {"low": False, "high": False}
    rounds = []
    while True:
        points = grid_points(kind, lams, ds)
        runner.ensure_sae([(y, s) for y in wr.COUNTED for _, s in points])
        choices = {h: tune(runner, points, [y for y in wr.COUNTED if y != h]) for h in wr.COUNTED}
        choices["all"] = tune(runner, points, list(wr.COUNTED))
        axis, vals, key = ("lam", lams, "point") if kind == "exp" else ("D", ds, "point")
        pick = (lambda ch: ch["point"]) if kind == "exp" else (lambda ch: ch["point"][0])
        lo, hi = vals[0], vals[-1]
        at_lo = [h for h in wr.COUNTED if pick(choices[h]) == lo]
        at_hi = [h for h in wr.COUNTED if pick(choices[h]) == hi]
        rounds.append({"grid": {"lam": list(lams), "D": list(ds)}, "at_low": at_lo, "at_high": at_hi})
        changed = False
        if at_lo and not used["low"]:
            used["low"] = True
            vals.insert(0, EXT[axis]["low"])
            log(f"  {kind}: grid edge low {lo} picked by {at_lo}; extending with {EXT[axis]['low']}")
            changed = True
        if at_hi and not used["high"]:
            used["high"] = True
            vals.append(EXT[axis]["high"])
            log(f"  {kind}: grid edge high {hi} picked by {at_hi}; extending with {EXT[axis]['high']}")
            changed = True
        if not changed:
            break
    edge = {"low": at_lo, "high": at_hi, "low_value": vals[0], "high_value": vals[-1]}
    train_mae = {str(pt): float(sum(runner.sae[(y, sp)] for y in wr.COUNTED) / sum(len(wr._CTX[y].ev.game) for y in wr.COUNTED))
                 for pt, sp in points}
    return choices, {"lam": lams, "D": ds}, {"rounds": rounds, "edge": edge}, train_mae


def weights(pick: dict, kind: str, ages=(0, 20, 40, 60, 80, 120, 200)) -> dict:
    a = np.array(ages, float)
    if kind == "exp":
        return {"ages": list(ages), "w": [float(math.exp(-pick["point"] * x)) for x in a]}
    D, F = pick["point"]
    w = np.where(a <= D, 1.0, np.where(a >= 2 * D, F, 1.0 - (1.0 - F) * (a - D) / D))
    return {"ages": list(ages), "w": [float(x) for x in w]}
