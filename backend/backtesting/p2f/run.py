"""
N1 P2f: forecast-side efficiency weights a and d, ratings unchanged (docs/model_status/prereg/N1_P2f_effweights.md).

("VX",) is V+d2 (r 0.25): the solve of P2d, returning per game the two teams' as-of AdjO, AdjD and tempo and the
day's national average, which the additive forecast needs. Other specs go to the P1 / P2d tasks.
"""

from __future__ import annotations

import math
from datetime import date

import numpy as np

from backtesting.p1 import run as pr
from backtesting.p2d import run as p2d
from backtesting.walkforward import run as wr
from backtesting.walkforward.solver import hca_asof, solve

BASE = p2d.spec("d2", 0.25)
SPEC_X = ("VX",)
TRAIN_EXTRA = (2012, 2013)
D_BOUNDS = (-0.5, 3.0)


def run_vx(task):
    year, spec, mode = task
    assert mode == "full" and spec == SPEC_X, task
    c = wr._CTX[year]
    d, ev = c.d, c.ev
    n = len(ev.game)
    arr = {k: np.empty(n) for k in ("o_h", "d_h", "t_h", "o_a", "d_a", "t_a", "avg", "m0", "tot")}
    for i, day in enumerate(c.days):
        cutoff = date.fromordinal(int(day) - 1)
        sol = solve(d, cutoff, p2d.inputs(year, i, BASE))
        g = c.game_day == i
        h, a = ev.home[g], ev.away[g]
        arr["o_h"][g], arr["d_h"][g], arr["t_h"][g] = sol.aor[h], sol.adr[h], sol.pace[h]
        arr["o_a"][g], arr["d_a"][g], arr["t_a"][g] = sol.aor[a], sol.adr[a], sol.pace[a]
        arr["avg"][g] = c.natavg[i, 0]
        arr["m0"][g], arr["tot"][g] = wr.neutral_forecast(sol.aor[h], sol.adr[h], sol.pace[h], sol.aor[a], sol.adr[a],
                                                          sol.pace[a], c.natavg[i, 0])
    return task, arr


def dispatch(task):
    t = task[1][0]
    return run_vx(task) if t == "VX" else (p2d.run_vl(task) if t == "VL" else pr.run_task(task))


class Runner(pr.Runner):
    def _pool(self, tasks):
        from multiprocessing import get_context

        from django.db import connections
        connections.close_all()
        with get_context("fork").Pool(self.workers) as pool:
            yield from pool.imap_unordered(dispatch, tasks, chunksize=1)


# ── the additive forecast and its fit ─────────────────────────────────────────────────────────────────────

def pace_of(arr: dict) -> np.ndarray:
    th, ta = arr["t_h"], arr["t_a"]
    return np.where((th > 0) & (ta > 0), 2 * th * ta / np.where((th + ta) != 0, th + ta, 1), 70.0)


def forecast(arr: dict, a: float, d: float) -> tuple[np.ndarray, np.ndarray]:
    """(neutral margin, total) of the additive form."""
    avg, pace = arr["avg"], pace_of(arr)
    e_h = avg + a * (arr["o_h"] - avg) + d * (arr["d_a"] - avg)
    e_a = avg + a * (arr["o_a"] - avg) + d * (arr["d_h"] - avg)
    return (e_h - e_a) * pace / 100, (e_h + e_a) * pace / 100


def regressors(arr: dict) -> tuple[np.ndarray, np.ndarray]:
    pace = pace_of(arr)
    return pace / 100 * (arr["o_h"] - arr["o_a"]), pace / 100 * (arr["d_a"] - arr["d_h"])


def weighted_median(values: np.ndarray, weights: np.ndarray) -> float:
    o = np.argsort(values, kind="stable")
    v, w = values[o], weights[o]
    c = np.cumsum(w)
    return float(v[np.searchsorted(c, 0.5 * c[-1], side="left")])


def _best_a(x1, x2, y, d, pos):
    r = (y[pos] - d * x2[pos]) / x1[pos]
    a = weighted_median(r, np.abs(x1[pos]))
    return float(np.abs(y - a * x1 - d * x2).sum()), a


def fit_ad(x1: np.ndarray, x2: np.ndarray, y: np.ndarray, tol: float = 1e-7) -> tuple[float, float]:
    """argmin_{a, d} sum |y - a x1 - d x2|: exact (weighted median in a inside a golden-section search in d)."""
    pos = np.abs(x1) > 1e-12
    lo, hi = D_BOUNDS
    phi = (math.sqrt(5) - 1) / 2
    x_1, x_2 = hi - phi * (hi - lo), lo + phi * (hi - lo)
    f1, f2 = _best_a(x1, x2, y, x_1, pos)[0], _best_a(x1, x2, y, x_2, pos)[0]
    while hi - lo > tol:
        if f1 <= f2:
            hi, x_2, f2 = x_2, x_1, f1
            x_1 = hi - phi * (hi - lo)
            f1 = _best_a(x1, x2, y, x_1, pos)[0]
        else:
            lo, x_1, f1 = x_1, x_2, f2
            x_2 = lo + phi * (hi - lo)
            f2 = _best_a(x1, x2, y, x_2, pos)[0]
    d = 0.5 * (lo + hi)
    return _best_a(x1, x2, y, d, pos)[1], d


def training_pool(h: int) -> list[int]:
    return [s for s in TRAIN_EXTRA + tuple(wr.COUNTED) if s < h]
