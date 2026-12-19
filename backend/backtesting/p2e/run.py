"""
N1 P2e: game weighting in the solver (docs/model_status/prereg/N1_P2e_weights.md).

Specs ("VG", e): V+d2 (r 0.25) with the game weight base avg_pace (poss / avg_pace) ** e. Everything else goes to the
P1 / P2d tasks unchanged.
"""

from __future__ import annotations

import dataclasses
import math
from datetime import date

import numpy as np

from backtesting.p1 import run as pr
from backtesting.p2d import run as p2d
from backtesting.walkforward import run as wr
from backtesting.walkforward.solver import SolveInputs, hca_asof, solve

BASE = p2d.spec("d2", 0.25)
SPEC_SQRT = ("VG", 0.5)
SPEC_EQUAL = ("VG", 0.0)


def inputs(year: int, i: int, spec: tuple) -> SolveInputs:
    return dataclasses.replace(p2d.inputs(year, i, BASE), weight_exp=spec[1])


def run_vg(task):
    year, spec, mode = task
    assert mode == "full", task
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
    return task, {"m0": m0, "tot": tot, "hca_cur": hca_cur, "hca_n": hca_n}


def dispatch(task):
    t = task[1][0]
    return run_vg(task) if t == "VG" else (p2d.run_vl(task) if t == "VL" else pr.run_task(task))


class Runner(pr.Runner):
    def _pool(self, tasks):
        from multiprocessing import get_context

        from django.db import connections
        connections.close_all()
        with get_context("fork").Pool(self.workers) as pool:
            yield from pool.imap_unordered(dispatch, tasks, chunksize=1)


def size_of_change(year: int = 2026) -> dict:
    """On the season's last forecast day: AdjEM correlation and mean |change| of each candidate against B, and the
    coefficient of variation of the weights."""
    c = wr._CTX[year]
    i = len(c.days) - 1
    cutoff = date.fromordinal(int(c.days[i]) - 1)
    sols = {name: solve(c.d, cutoff, inputs(year, i, sp) if sp[0] == "VG" else p2d.inputs(year, i, sp))
            for name, sp in (("B", BASE), ("sqrt", SPEC_SQRT), ("equal", SPEC_EQUAL))}
    em = {k: s.aor - s.adr for k, s in sols.items()}
    played = sols["B"].games > 0
    n = int(np.searchsorted(c.d.date, cutoff.toordinal(), side="right"))
    poss = c.d.fga[:n] - c.d.oreb[:n] + c.d.tov[:n] + 0.44 * c.d.fta[:n]
    poss = poss[poss > 0]
    avg_p = c.natavg[i, 1]
    cv = {"poss": float(poss.std() / poss.mean()),
          "sqrt": float(((avg_p * (poss / avg_p) ** 0.5).std()) / (avg_p * (poss / avg_p) ** 0.5).mean()), "equal": 0.0}
    return {"season": year, "day": str(cutoff), "cv_weights": cv,
            **{f"{k}_corr": float(np.corrcoef(em["B"][played], em[k][played])[0, 1]) for k in ("sqrt", "equal")},
            **{f"{k}_mean_abs": float(np.abs(em[k][played] - em["B"][played]).mean()) for k in ("sqrt", "equal")},
            **{f"{k}_max_abs": float(np.abs(em[k][played] - em["B"][played]).max()) for k in ("sqrt", "equal")}}
