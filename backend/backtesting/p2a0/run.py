"""
N1 P2a0: the solver's home/away factors from the as-of fitted HCA (docs/model_status/prereg/N1_P2a0_hca.md).

Spec ("VH", m, rho, K0, G, F) is the P1 V spec with the site factor of each day's solve set from that day's as-of
blended HCA by a per-day fixed point. Every other spec goes to the P1 task unchanged.
"""

from __future__ import annotations

import math
from datetime import date
from multiprocessing import get_context

import numpy as np

from backtesting.p1 import run as pr
from backtesting.walkforward import run as wr
from backtesting.walkforward.solver import HOME_DEF, HOME_OFF, SolveInputs, hca_asof, solve

LIVE_V = ("V", 3, 0.5, 6.0, 90.0, 0.0)
LIVE_VH = ("VH",) + LIVE_V[1:]
MAX_PASSES = 4
TOL = 0.01          # points per game


def site_factor(h_points: float, avg_ortg: float, avg_pace: float) -> float:
    """Home offence factor f with 1/f - f = g, g = H * 100 / (avg_ortg * avg_pace)."""
    g = h_points * 100.0 / (avg_ortg * avg_pace)
    return (-g + math.sqrt(g * g + 4.0)) / 2.0


def hard_coded_points(avg_ortg: float, avg_pace: float) -> float:
    """What the constants HOME_OFF / HOME_DEF equal in points per game at these national averages."""
    return avg_ortg * (1.0 / HOME_OFF - 1.0 / HOME_DEF) * avg_pace / 100.0


def _blend1(est: float, n: int, prior: float) -> tuple[float, float, int]:
    cur = 0.0 if math.isnan(est) else est
    h = float(wr.blend(np.array([cur]), np.array([n]), prior, pr.PG)[0])
    return h, cur, n


def run_vh(task):
    year, spec, mode = task
    assert mode == "full" and spec[0] == "VH", task
    c = wr._CTX[year]
    d, ev = c.d, c.ev
    extra = pr.spec_inputs(year, ("V",) + spec[1:])
    nd = len(c.days)
    m0, tot = np.empty(len(ev.game)), np.empty(len(ev.game))
    hca_cur, hca_n = np.zeros(nd), np.zeros(nd, np.int64)
    h0, f_used = np.zeros(nd), np.full(nd, HOME_OFF)
    passes, rem = np.zeros(nd, np.int64), np.zeros(nd)
    for i, day in enumerate(c.days):
        cutoff = date.fromordinal(int(day) - 1)
        avg_o, avg_p, _ = c.natavg[i]
        base = dict(avg_ortg=avg_o, avg_pace=avg_p, shrink_floor=wr.SHRINK_BASE[0], shrink_ceiling=wr.SHRINK_BASE[1],
                    shrink_decay=wr.SHRINK_BASE[2], recency_lambda=pr.LAM, prior_decay_games=pr.FADE_LIVE, **extra)
        sol = solve(d, cutoff, SolveInputs(**base))                    # pass 0: the constants
        est, n = hca_asof(d, cutoff, sol)
        h, cur, n = _blend1(est, n, c.prior_hca)
        h0[i] = h
        done = False
        for k in range(MAX_PASSES):
            f = site_factor(h, avg_o, avg_p)
            sol = solve(d, cutoff, SolveInputs(site_factor=f, **base))
            est, n = hca_asof(d, cutoff, sol)
            hn, cur, n = _blend1(est, n, c.prior_hca)
            passes[i], rem[i], f_used[i] = k + 1, abs(hn - h), f
            h = hn
            if rem[i] < TOL:
                done = True
                break
        hca_cur[i], hca_n[i] = cur, n
        g = c.game_day == i
        hh, aa = ev.home[g], ev.away[g]
        m0[g], tot[g] = wr.neutral_forecast(sol.aor[hh], sol.adr[hh], sol.pace[hh], sol.aor[aa], sol.adr[aa],
                                            sol.pace[aa], avg_o)
    return task, {"m0": m0, "tot": tot, "hca_cur": hca_cur, "hca_n": hca_n, "h0": h0, "f_used": f_used,
                  "passes": passes, "remaining": rem}


def dispatch(task):
    return run_vh(task) if task[1][0] == "VH" else pr.run_task(task)


class Runner(pr.Runner):
    def _pool(self, tasks):
        from django.db import connections
        connections.close_all()
        with get_context("fork").Pool(self.workers) as pool:
            yield from pool.imap_unordered(dispatch, tasks, chunksize=1)
