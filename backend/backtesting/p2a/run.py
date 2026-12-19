"""
N1 P2a: each game measured against the national average of its own date (docs/model_status/prereg/N1_P2a_natavg.md).

Specs ("VN", variant, m, rho, K0, G, F): the P1 V spec with SolveInputs.date_avg set from the variant's A(E):
variant "a" season to date, "b" trailing 21 days. Every other spec goes to the P1 task unchanged.
"""

from __future__ import annotations

from datetime import date

import numpy as np

from backtesting.p1 import run as pr
from backtesting.walkforward import run as wr
from backtesting.walkforward.solver import SolveInputs, date_averages, hca_asof, solve

LIVE_V = ("V", 3, 0.5, 6.0, 90.0, 0.0)
VARIANTS = {"a": None, "b": 21}            # variant -> window in days (None: season to date)
SPEC_A = ("VN", "a") + LIVE_V[1:]
SPEC_B = ("VN", "b") + LIVE_V[1:]

AVG: dict[tuple[int, str], tuple[int, np.ndarray]] = {}


def prepare(years):
    """Per-date averages for every season and variant; in the parent before the workers fork."""
    for y in years:
        c = wr._CTX[y]
        for v, window in VARIANTS.items():
            if (y, v) not in AVG:
                AVG[(y, v)] = date_averages(c.d, c.prev_avg_ortg, window)


def run_vn(task):
    year, spec, mode = task
    assert mode == "full" and spec[0] == "VN", task
    c = wr._CTX[year]
    d, ev = c.d, c.ev
    base, arr = AVG[(year, spec[1])]
    extra = pr.spec_inputs(year, ("V",) + spec[2:])
    m0, tot = np.empty(len(ev.game)), np.empty(len(ev.game))
    hca_cur, hca_n = np.zeros(len(c.days)), np.zeros(len(c.days), np.int64)
    for i, day in enumerate(c.days):
        cutoff = date.fromordinal(int(day) - 1)
        avg_o, avg_p, _ = c.natavg[i]
        x = SolveInputs(avg_ortg=avg_o, avg_pace=avg_p, shrink_floor=wr.SHRINK_BASE[0],
                        shrink_ceiling=wr.SHRINK_BASE[1], shrink_decay=wr.SHRINK_BASE[2], recency_lambda=pr.LAM,
                        prior_decay_games=pr.FADE_LIVE, date_avg=arr, date_avg_base=base, **extra)
        sol = solve(d, cutoff, x)
        est, n = hca_asof(d, cutoff, sol)
        hca_cur[i], hca_n[i] = (0.0 if np.isnan(est) else est), n
        g = c.game_day == i
        h, a = ev.home[g], ev.away[g]
        m0[g], tot[g] = wr.neutral_forecast(sol.aor[h], sol.adr[h], sol.pace[h], sol.aor[a], sol.adr[a],
                                            sol.pace[a], avg_o)
    return task, {"m0": m0, "tot": tot, "hca_cur": hca_cur, "hca_n": hca_n}


def dispatch(task):
    return run_vn(task) if task[1][0] == "VN" else pr.run_task(task)


class Runner(pr.Runner):
    def _pool(self, tasks):
        from multiprocessing import get_context

        from django.db import connections
        connections.close_all()
        with get_context("fork").Pool(self.workers) as pool:
            yield from pool.imap_unordered(dispatch, tasks, chunksize=1)
