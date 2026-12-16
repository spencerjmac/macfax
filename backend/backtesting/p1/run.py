"""
N1 P1: a last-season prior for the as-of ratings, to the pre-registration docs/model_status/prereg/N1_P1_prior.md.

Uses the 1b-3 walk-forward contexts (backtesting.walkforward.run) and its solve with the P1 options
(SolveInputs.target_dev / target_fade / k_games). Read-only on the database.

Specs (hashable):
  ("B",)                      live config: projection prior where the season has one, fade 30, live k
  ("flat",)                   flat prior, live k
  ("W",)                      plain swap: last season's centred ratings (o, d, tempo), fade 30, live k
  ("V", m, rho, K0, G, F)     m seasons weighted rho**(j-1); per-team k in games, no fade
  ("O", K0, G, F)             oracle: season S's own final ratings (leaky)
"""

from __future__ import annotations

import json
import math
from datetime import date
from multiprocessing import get_context
from pathlib import Path

import numpy as np

from backtesting.walkforward import data as wd
from backtesting.walkforward import run as wr
from backtesting.walkforward.solver import SolveInputs, hca_asof, solve

INF = math.inf
PG = 1800.0
LAM = 0.004
FADE_LIVE = 30.0
GRID = {
    "K0": [0.5, 1.0, 2.0, 3.0, 4.0, 6.0, 8.0, 12.0],
    "G": [5.0, 10.0, 15.0, 20.0, 30.0, 45.0, 60.0, 90.0, INF],
    "F": [0.0, 0.5, 1.0, 2.0, 3.0],
    "W": [(1, 0.0), (2, 0.25), (2, 0.5), (2, 1.0), (3, 0.25), (3, 0.5), (3, 1.0)],
}
# Addendum 1: widen once (first listed step per end only)
EXT = {"K0": {"low": [0.25], "high": [16.0]},
       "G": {"low": [3.0], "high": []},
       "F": {"low": [], "high": [4.0]},
       "W": {"low": [], "high": []}}
NATURAL = {("G", "high"), ("F", "low"), ("W", "low"), ("W", "high")}

DEV: dict[tuple[int, int], np.ndarray] = {}


# ── prior targets ─────────────────────────────────────────────────────────────────────────────────────────

def build_dev(year: int, lag: int) -> np.ndarray:
    """(teams, 3) stored final (adj_o, adj_d, tempo) of season year-lag minus that season's D-I means, for the
    teams of `year`'s set that were D-I in year-lag and have a full row; NaN otherwise."""
    c = wr._CTX[year]
    index = {int(t): i for i, t in enumerate(c.d.team_ids)}
    src = year - lag
    d1 = set(wd.d1_team_set(src))
    rows = {t: v for t, v in wd.stored_final_ratings(src).items()
            if t in d1 and all(x is not None for x in v)}
    out = np.full((len(index), 3), np.nan)
    if not rows:
        return out
    mean = np.mean(np.array(list(rows.values()), float), axis=0)
    for t, v in rows.items():
        if t in index:
            out[index[t]] = np.array(v, float) - mean
    return out


def prepare_dev(years, lags=(0, 1, 2, 3)):
    for y in years:
        for lag in lags:
            if (y, lag) not in DEV:
                DEV[(y, lag)] = build_dev(y, lag)


def weighted_dev(year: int, m: int, rho: float) -> np.ndarray:
    num = np.zeros_like(DEV[(year, 1)])
    den = np.zeros_like(num)
    for j in range(1, m + 1):
        w = rho ** (j - 1) if j > 1 else 1.0
        dv = DEV[(year, j)]
        ok = ~np.isnan(dv)
        num += np.where(ok, w * dv, 0.0)
        den += np.where(ok, w, 0.0)
    return np.where(den > 0, num / np.where(den > 0, den, 1.0), np.nan)


def canon_k(K0: float, G: float, F: float) -> tuple:
    """Schedules that give the same k for every n share one key."""
    if math.isinf(G) or F >= K0:
        return (max(K0, F), INF, 0.0)
    return (K0, G, F)


def v_spec(K0, G, F, W) -> tuple:
    return ("V", W[0], W[1]) + canon_k(K0, G, F)


def o_spec(K0, G, F) -> tuple:
    return ("O",) + canon_k(K0, G, F)


def spec_inputs(year: int, spec: tuple) -> dict:
    c = wr._CTX[year]
    kind = spec[0]
    if kind == "B":
        return {"prior": c.prior if c.prior_active else None}
    if kind == "flat":
        return {}
    if kind == "W":
        return {"target_dev": DEV[(year, 1)], "target_fade": FADE_LIVE}
    if kind == "V":
        _, m, rho, K0, G, F = spec
        return {"target_dev": weighted_dev(year, m, rho), "k_games": (K0, G, F)}
    if kind == "O":
        _, K0, G, F = spec
        return {"target_dev": DEV[(year, 0)], "k_games": (K0, G, F)}
    raise ValueError(spec)


def key(year: int, spec: tuple) -> str:
    return f"{year}_" + "_".join("inf" if (isinstance(v, float) and math.isinf(v)) else f"{v:g}" if isinstance(v, (int, float)) else str(v)
                                 for v in spec)


# ── solves ────────────────────────────────────────────────────────────────────────────────────────────────

def run_task(task):
    year, spec, mode = task
    c = wr._CTX[year]
    d, ev = c.d, c.ev
    extra = spec_inputs(year, spec)
    m0 = np.empty(len(ev.game))
    tot = np.empty(len(ev.game))
    hca_cur = np.zeros(len(c.days))
    hca_n = np.zeros(len(c.days), np.int64)
    for i, day in enumerate(c.days):
        cutoff = date.fromordinal(int(day) - 1)
        avg_o, avg_p, _ = c.natavg[i]
        x = SolveInputs(avg_ortg=avg_o, avg_pace=avg_p, shrink_floor=wr.SHRINK_BASE[0],
                        shrink_ceiling=wr.SHRINK_BASE[1], shrink_decay=wr.SHRINK_BASE[2], recency_lambda=LAM,
                        prior_decay_games=FADE_LIVE, **extra)
        sol = solve(d, cutoff, x)
        est, n = hca_asof(d, cutoff, sol)
        hca_cur[i], hca_n[i] = (0.0 if math.isnan(est) else est), n
        g = c.game_day == i
        h, a = ev.home[g], ev.away[g]
        m0[g], tot[g] = wr.neutral_forecast(sol.aor[h], sol.adr[h], sol.pace[h], sol.aor[a], sol.adr[a],
                                            sol.pace[a], avg_o)
    if mode == "sae":
        hca_g = wr.blend(hca_cur, hca_n, c.prior_hca, PG)[c.game_day] * (~ev.neutral)
        act = ev.home_score - ev.away_score
        return task, float(np.abs(m0 + hca_g - act).sum())
    return task, {"m0": m0, "tot": tot, "hca_cur": hca_cur, "hca_n": hca_n}


class Runner:
    """SAE per (season, spec) in a JSON-lines file; full arrays per (season, spec) as npz; both resumable."""

    def __init__(self, out: Path, workers: int, log=print):
        self.out = out
        self.cache = out / "cache"
        self.cache.mkdir(parents=True, exist_ok=True)
        self.sae_file = out / "sae.jsonl"
        self.sae: dict[tuple, float] = {}
        if self.sae_file.exists():
            for line in self.sae_file.read_text().splitlines():
                r = json.loads(line)
                self.sae[(r["year"], tuple(INF if v == "inf" else v for v in r["spec"]))] = r["sae"]
        self.full: dict[tuple, dict] = {}
        self.workers = workers
        self.log = log

    def _pool(self, tasks):
        from django.db import connections
        connections.close_all()
        with get_context("fork").Pool(self.workers) as pool:
            yield from pool.imap_unordered(run_task, tasks, chunksize=1)

    def ensure_sae(self, pairs):
        todo = [(y, s, "sae") for y, s in dict.fromkeys(pairs) if (y, s) not in self.sae]
        if not todo:
            return
        self.log(f"  solving {len(todo)} season-specs (SAE) on {self.workers} workers")
        with open(self.sae_file, "a") as fh:
            for k, ((y, s, _), v) in enumerate(self._pool(todo), 1):
                self.sae[(y, s)] = v
                fh.write(json.dumps({"year": y, "spec": ["inf" if (isinstance(x, float) and math.isinf(x)) else x for x in s],
                                     "sae": v}) + "\n")
                if k % 250 == 0:
                    fh.flush()
                    self.log(f"    {k}/{len(todo)}")

    def ensure_full(self, pairs):
        todo = []
        for y, s in dict.fromkeys(pairs):
            if (y, s) in self.full:
                continue
            p = self.cache / f"{key(y, s)}.npz"
            if p.exists():
                with np.load(p) as z:
                    self.full[(y, s)] = {k: z[k] for k in z.files}
            else:
                todo.append((y, s, "full"))
        if not todo:
            return
        self.log(f"  solving {len(todo)} season-specs (full) on {self.workers} workers")
        for (y, s, _), res in self._pool(todo):
            np.savez(self.cache / f"{key(y, s)}.npz", **res)
            self.full[(y, s)] = res


class Store:
    """The 1b-3 evaluate.py interface: get(year, s, lam, fade) with the spec carried in `fade`."""

    def __init__(self, runner: Runner):
        self.r = runner

    def get(self, year, s, lam, fade):
        return self.r.full[(year, fade if fade is not None else ("flat",))]


def cfg(spec: tuple) -> dict:
    return {"s": None, "lam": None, "fade": spec, "pg": PG}


# ── tuning ────────────────────────────────────────────────────────────────────────────────────────────────

def grid_specs(grid: dict, kind: str) -> list[tuple[tuple, tuple]]:
    """[(grid point, spec)] in grid order K0, G, F(, W)."""
    out = []
    for K0 in grid["K0"]:
        for G in grid["G"]:
            for F in grid["F"]:
                if kind == "O":
                    out.append(((K0, G, F), o_spec(K0, G, F)))
                else:
                    for W in grid["W"]:
                        out.append(((K0, G, F, W), v_spec(K0, G, F, W)))
    return out


def tune(runner: Runner, points, train) -> dict:
    n = sum(len(wr._CTX[y].ev.game) for y in train)
    best = None
    for idx, (pt, spec) in enumerate(points):
        tot = sum(runner.sae[(y, spec)] for y in train)
        k = (tot / n, idx)
        if best is None or k < best[0]:
            best = (k, pt, spec)
    return {"point": best[1], "spec": best[2], "train_mae": best[0][0]}


def tune_all(runner: Runner, kind: str, w_only=None, log=print):
    """Leave-one-season-out over the counted seasons with the grid-edge rule. kind 'V' or 'O'; w_only
    restricts the weights (V1)."""
    grid = {k: list(v) for k, v in GRID.items()}
    if w_only is not None:
        grid["W"] = list(w_only)
    names = ["K0", "G", "F"] + (["W"] if kind == "V" else [])
    used = {k: {"low": 0, "high": 0} for k in names}
    rounds = []
    while True:
        points = grid_specs(grid, kind)
        runner.ensure_sae([(y, s) for y in wr.COUNTED for _, s in points])
        choices = {h: tune(runner, points, [y for y in wr.COUNTED if y != h]) for h in wr.COUNTED}
        choices["all"] = tune(runner, points, list(wr.COUNTED))
        extend = []
        for i, k in enumerate(names):
            for end, pos in (("low", 0), ("high", -1)):
                at = [h for h in wr.COUNTED if choices[h]["point"][i] == grid[k][pos]]
                steps = EXT[k][end]
                if at and steps and used[k][end] < len(steps):
                    extend.append((k, end, steps[used[k][end]], at))
        rounds.append({"grid": {k: [str(x) for x in v] for k, v in grid.items()}, "extend": [(k, e, v, h) for k, e, v, h in extend]})
        if not extend:
            break
        for k, end, v, at in extend:
            log(f"  grid edge: {k} {end} chosen by {at}; extending with {v}")
            used[k][end] += 1
            (grid[k].insert(0, v) if end == "low" else grid[k].append(v))
    stuck = []
    for i, k in enumerate(names):
        for end, pos in (("low", 0), ("high", -1)):
            if (k, end) in NATURAL:
                continue
            at = [h for h in wr.COUNTED if choices[h]["point"][i] == grid[k][pos]]
            if at:
                stuck.append({"constant": k, "end": end, "value": grid[k][pos], "folds": at})
    return choices, grid, {"rounds": rounds, "grid_edge": stuck}
