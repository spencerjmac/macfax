"""
N1 P2d: luck-neutral game efficiencies before solving (docs/model_status/prereg/N1_P2d_luck.md).

Specs ("VL", variant, r, m, rho, K0, G, F): the P1 V spec with SolveInputs.luck = (variant, r, k_ft, k_3), the
k's fixed per season by empirical Bayes on season S-1. Every other spec goes to the P1 task unchanged.
"""

from __future__ import annotations

import math
from datetime import date

import numpy as np

from backtesting.p1 import run as pr
from backtesting.walkforward import data as wd
from backtesting.walkforward import run as wr
from backtesting.walkforward.solver import SolveInputs, box_ok, eb_k, hca_asof, luck_deltas, solve

LIVE_V = ("V", 3, 0.5, 6.0, 90.0, 0.0)
R_GRID = (0.0, 0.25, 0.5, 0.75, 1.0)
VARIANTS = ("d1", "d2")
K: dict[int, dict] = {}


def spec(variant: str, r: float) -> tuple:
    return ("VL", variant, r) + LIVE_V[1:]


def team_totals(d) -> dict:
    n = len(d.date)
    ok = box_ok(d, n, own=True) & (d.team >= 0)
    t = d.team[ok]
    tot = {k: np.bincount(t, getattr(d, k)[ok], d.n_teams) for k in ("ftm", "fta", "fg3m", "fg3a")}
    return tot


def prepare(years, log=print):
    """k_FT, k_3 per season from season S-1's final D-I team totals (in the parent, before the workers fork)."""
    for y in years:
        if y in K:
            continue
        prev = wd.load_season(y - 1, wd.d1_team_set(y - 1), played_only=True)
        tot = team_totals(prev)
        K[y] = {"k_ft": eb_k(tot["ftm"], tot["fta"]), "k_3": eb_k(tot["fg3m"], tot["fg3a"]),
                "prev_ft": float(tot["ftm"].sum() / tot["fta"].sum()), "prev_3": float(tot["fg3m"].sum() / tot["fg3a"].sum())}
        log(f"  {y}: k_FT {K[y]['k_ft']:.0f}, k_3 {K[y]['k_3']:.0f} (from {y - 1})")


def inputs(year: int, i: int, sp: tuple) -> SolveInputs:
    c = wr._CTX[year]
    avg_o, avg_p, _ = c.natavg[i]
    extra = pr.spec_inputs(year, ("V",) + sp[3:])
    luck = None if sp[0] != "VL" else (sp[1], sp[2], K[year]["k_ft"], K[year]["k_3"])
    return SolveInputs(avg_ortg=avg_o, avg_pace=avg_p, shrink_floor=wr.SHRINK_BASE[0],
                       shrink_ceiling=wr.SHRINK_BASE[1], shrink_decay=wr.SHRINK_BASE[2], recency_lambda=pr.LAM,
                       prior_decay_games=pr.FADE_LIVE, luck=luck, **extra)


def run_vl(task):
    year, sp, mode = task
    assert mode == "full" and sp[0] == "VL", task
    c = wr._CTX[year]
    d, ev = c.d, c.ev
    m0, tot = np.empty(len(ev.game)), np.empty(len(ev.game))
    hca_cur, hca_n = np.zeros(len(c.days)), np.zeros(len(c.days), np.int64)
    for i, day in enumerate(c.days):
        cutoff = date.fromordinal(int(day) - 1)
        sol = solve(d, cutoff, inputs(year, i, sp))
        est, n = hca_asof(d, cutoff, sol)
        hca_cur[i], hca_n[i] = (0.0 if math.isnan(est) else est), n
        g = c.game_day == i
        h, a = ev.home[g], ev.away[g]
        m0[g], tot[g] = wr.neutral_forecast(sol.aor[h], sol.adr[h], sol.pace[h], sol.aor[a], sol.adr[a],
                                            sol.pace[a], c.natavg[i, 0])
    return task, {"m0": m0, "tot": tot, "hca_cur": hca_cur, "hca_n": hca_n}


def dispatch(task):
    return run_vl(task) if task[1][0] == "VL" else pr.run_task(task)


class Runner(pr.Runner):
    def _pool(self, tasks):
        from multiprocessing import get_context

        from django.db import connections
        connections.close_all()
        with get_context("fork").Pool(self.workers) as pool:
            yield from pool.imap_unordered(dispatch, tasks, chunksize=1)


# ── tuning, checks, sizes ─────────────────────────────────────────────────────────────────────────────────

def sae(runner, year: int, sp: tuple) -> tuple[float, int]:
    c = wr._CTX[year]
    r = runner.full[(year, sp)]
    h = wr.blend(r["hca_cur"], r["hca_n"], c.prior_hca, pr.PG)[c.game_day] * (~c.ev.neutral)
    act = c.ev.home_score - c.ev.away_score
    return float(np.abs(r["m0"] + h - act).sum()), len(act)


def tune(runner, variant: str) -> dict:
    """Nested LOSO over R_GRID: per counted season the r with the lowest pooled MAE on the other 11 (ties: smaller
    r); 'all' = the pick on all 12. Also the training MAE of every r on all 12."""
    s = {(y, r): sae(runner, y, spec(variant, r)) for y in wr.COUNTED for r in R_GRID}

    def pick(train):
        best = None
        for r in R_GRID:
            tot = sum(s[(y, r)][0] for y in train) / sum(s[(y, r)][1] for y in train)
            if best is None or tot < best[1] - 1e-15:
                best = (r, tot)
        return {"r": best[0], "train_mae": best[1]}

    out = {h: pick([y for y in wr.COUNTED if y != h]) for h in wr.COUNTED}
    out["all"] = pick(list(wr.COUNTED))
    out["mae_by_r_all12"] = {r: sum(s[(y, r)][0] for y in wr.COUNTED) / sum(s[(y, r)][1] for y in wr.COUNTED)
                             for r in R_GRID}
    return out


def closure_k0() -> list[dict]:
    """With k = 0, each team's own-shooting deltas over its box rows dated <= C sum to 0."""
    rows = []
    for y, cut in wr.START_CHECK_CUTOFFS:
        d = wr._CTX[y].d
        n = int(np.searchsorted(d.date, cut.toordinal(), side="right"))
        vi = np.flatnonzero(d.team[:n] >= 0)
        own, _ = luck_deltas(d, n, vi, ("d2", 1.0, 0.0, 0.0))
        sums = np.bincount(d.team[:n][vi], own, d.n_teams)
        rows.append({"season": y, "cutoff": str(cut), "max_abs_team_sum": float(np.abs(sums).max()),
                     "rows": int(len(vi))})
    return rows


def coverage() -> list[dict]:
    rows = []
    for y in wr.ALL_SEASONS:
        d = wr._CTX[y].d
        n = len(d.date)
        own = box_ok(d, n, own=True)
        rows.append({"season": y, "rows": n, "box_ok": int(own.sum()), "no_box": int((d.fga == 0).sum()),
                     "inconsistent": int(((d.fga > 0) & ~own).sum()),
                     "league_ft": float(d.ftm[own].sum() / d.fta[own].sum()),
                     "league_3": float(d.fg3m[own].sum() / d.fg3a[own].sum()), **{k: K[y][k] for k in ("k_ft", "k_3")}})
    return rows


def sizes() -> list[dict]:
    """Mean |delta| per row at the season's last forecast day: FT part and 3P part at r = 1."""
    rows = []
    for y in wr.ALL_SEASONS:
        c = wr._CTX[y]
        d = c.d
        n = int(np.searchsorted(d.date, int(c.days[-1]) - 1, side="right"))
        vi = np.flatnonzero((d.team[:n] >= 0) & box_ok(d, n, own=True))
        ft, _ = luck_deltas(d, n, vi, ("d2", 0.0, K[y]["k_ft"], K[y]["k_3"]))
        both, _ = luck_deltas(d, n, vi, ("d2", 1.0, K[y]["k_ft"], K[y]["k_3"]))
        rows.append({"season": y, "mean_abs_ft": float(np.abs(ft).mean()), "mean_abs_3": float(np.abs(both - ft).mean()),
                     "mean_abs_both": float(np.abs(both).mean()), "sd_both": float(both.std()),
                     "mean_ft": float(ft.mean()), "mean_3": float((both - ft).mean())})
    return rows
