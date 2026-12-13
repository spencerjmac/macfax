"""
N1 walk-forward runner (task 1b-3), written to the pre-registration docs/model_status/prereg/N1_walkforward.md
(commit 6d8eeb0). Read-only on the database; outputs go to a directory outside the repo.

Phases:
  1. Start check: the numpy solve against compute_adjusted_ratings --as-of at >= 3 cutoffs; stop on any
     difference above 0.001.
  2. Season contexts (DB reads): team-game rows, counted games, as-of national averages per day, frozen
     projection, S-1 inputs for the baselines, prior HCA.
  3. Solves (no DB, parallel): for every season and solve configuration (shrinkage scale, lambda, prior fade
     or flat), every game day D: solve through D-1, the as-of HCA estimate, each game's neutral margin and
     total. Cached per (season, configuration).
  4. Tuning, leave-one-season-out over the 12 counted seasons, with the grid-edge rule.
  5. Forecasters, sigma per forecaster per fold, metrics, criteria (evaluate.py).
"""

from __future__ import annotations

import hashlib
import math
import os
from dataclasses import dataclass
from datetime import date
from multiprocessing import get_context
from pathlib import Path

import numpy as np

from backtesting.walkforward import data as wd
from backtesting.walkforward.solver import SeasonData, SolveInputs, hca_asof, nat_avg_asof, solve

INF = math.inf
COUNTED = (2014, 2015, 2016, 2017, 2018, 2019, 2020, 2022, 2023, 2024, 2025, 2026)
APART = (2012, 2013, 2021)
ALL_SEASONS = tuple(sorted(COUNTED + APART))

GRID = {
    "s": [0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 4.0],
    "lam": [0.0, 0.002, 0.004, 0.006, 0.008, 0.012, 0.016, 0.024],
    "fade": [10.0, 20.0, 30.0, 45.0, 60.0, 90.0],
    "pg": [0.0, 450.0, 900.0, 1800.0, 3600.0, 7200.0, INF],
}
EXTENSIONS = {          # steps outward, in order; an end with no steps is a natural limit
    "s": {"low": [0.125, 0.0625], "high": [8.0, 16.0]},
    "lam": {"low": [], "high": [0.032, 0.048]},
    "fade": {"low": [5.0, 2.0], "high": [135.0, 200.0]},
    "pg": {"low": [], "high": []},
}
COMMITTED = {"s": 1.0, "lam": 0.004, "fade": 30.0, "pg": 1800.0}
SHRINK_BASE = (150.0, 300.0, 6.25)      # floor, ceiling, decay at s = 1
NATAVG_BLEND_GAMES = 1000
START_CHECK_CUTOFFS = ((2015, date(2015, 1, 15)), (2020, date(2020, 2, 15)), (2025, date(2025, 3, 1)))
START_CHECK_TOL = 0.001


# ── Start check ────────────────────────────────────────────────────────────────────────────────────────────

def start_check(out_dir: Path) -> list[dict]:
    from backtesting.walkforward.closure import check_asof
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for year, cutoff in START_CHECK_CUTOFFS:
        for r in check_asof(year, [cutoff], out_dir):
            r["pass"] = r["max_abs_diff"] <= START_CHECK_TOL
            rows.append(r)
    return rows


def check_config() -> dict:
    """The committed values the pre-registration names must be the live PipelineConfig's; else stop."""
    from ncaa.models import PipelineConfig
    cfg = PipelineConfig.get_config()
    live = {
        "shrink": (cfg.adj_ratings_shrinkage_floor, cfg.adj_ratings_shrinkage_ceiling, cfg.adj_ratings_shrinkage_decay),
        "lam": cfg.recency_lambda, "fade": cfg.bpr_prior_decay_games, "iterations": cfg.adj_ratings_iterations,
        "convergence": cfg.adj_ratings_convergence, "coverage": cfg.bpr_prior_min_coverage,
        "importance": cfg.importance_enabled,
    }
    want = {"shrink": SHRINK_BASE, "lam": COMMITTED["lam"], "fade": COMMITTED["fade"], "iterations": 150,
            "convergence": 0.001, "coverage": 0.95, "importance": True}
    bad = {k: (live[k], want[k]) for k in want
           if (tuple(map(float, live[k])) != tuple(want[k]) if k == "shrink" else float(live[k]) != float(want[k]))}
    if bad:
        raise SystemExit(f"PipelineConfig differs from the pre-registered committed values: {bad}")
    from ncaa.analytics.hca import PRIOR_GAMES, PRIOR_SEASONS
    if PRIOR_GAMES != COMMITTED["pg"] or PRIOR_SEASONS != 3:
        raise SystemExit(f"hca.py PRIOR_GAMES/PRIOR_SEASONS {PRIOR_GAMES}/{PRIOR_SEASONS} differ from 1800/3")
    return {k: (list(v) if isinstance(v, tuple) else v) for k, v in live.items()}


# ── Season context ─────────────────────────────────────────────────────────────────────────────────────────

@dataclass
class SeasonCtx:
    year: int
    d: SeasonData
    ev: wd.EvalGames
    days: np.ndarray                 # ordinal game days
    game_day: np.ndarray             # per game, index into days
    natavg: np.ndarray               # per day (avg_ortg, avg_pace, games through D-1)
    prior: dict | None               # team index -> projected (adj_o, adj_d); None = no file
    prior_meta: dict
    prior_hca: float
    stored_hca: float | None
    stored_sigma: float | None
    prev_avg_ortg: float
    last: np.ndarray                 # (teams, 3) S-1 final adj_o, adj_d, adj_tempo; NaN if none
    proj: np.ndarray                 # (teams, 2) projected adj_o, adj_d; NaN if none
    const_total: np.ndarray          # per game
    team_names: list[str]

    @property
    def prior_active(self) -> bool:
        return bool(self.prior) and len(self.prior) / self.d.n_teams >= 0.95


def build_ctx(year: int) -> SeasonCtx:
    from ncaa.models import Team
    ids = wd.d1_team_set(year)
    d = wd.load_season(year, ids, played_only=True)
    ev = wd.load_eval_games(year, ids)
    days = np.unique(ev.date)
    game_day = np.searchsorted(days, ev.date)

    prev = wd.stored_nat_avg(year - 1)
    natavg = np.zeros((len(days), 3))
    for i, day in enumerate(days):
        cur_o, cur_p, g = nat_avg_asof(d, date.fromordinal(int(day) - 1))
        if g == 0:
            o, p = prev["avg_ortg"], prev["avg_pace"]
        elif g < NATAVG_BLEND_GAMES:
            w = g / NATAVG_BLEND_GAMES
            o, p = w * cur_o + (1 - w) * prev["avg_ortg"], w * cur_p + (1 - w) * prev["avg_pace"]
        else:
            o, p = cur_o, cur_p
        natavg[i] = (o, p, g)

    prior, meta = wd.load_frozen_projection(year, ids)
    hist = wd.stored_hca_history()
    p_hca = wd.prior_hca_for(year, hist)
    if p_hca is None:
        raise SystemExit(f"{year}: no stored HCA for the seasons before it")
    this = wd.stored_nat_avg(year)

    index = {t: i for i, t in enumerate(ids)}
    last = np.full((len(ids), 3), np.nan)
    for t, (o, dd, tp) in wd.stored_final_ratings(year - 1).items():
        if t in index:
            last[index[t]] = (o, dd, tp)
    proj = np.full((len(ids), 2), np.nan)
    for i, (o, dd) in (prior or {}).items():
        proj[i] = (o, dd)

    # constant total: mean total of the season's counted games before D; before the first, S-1's mean
    prev_ev = wd.load_eval_games(year - 1, wd.d1_team_set(year - 1))
    prev_mean = float(np.mean(prev_ev.home_score + prev_ev.away_score))
    tot = ev.home_score + ev.away_score
    const_total = np.empty(len(ev.game))
    for i, day in enumerate(days):
        before = ev.date < day
        const_total[game_day == i] = tot[before].mean() if before.any() else prev_mean
    names = dict(Team.objects.filter(id__in=ids).values_list("id", "name"))
    meta = {**meta, "coverage": (len(prior) / len(ids)) if prior else 0.0}
    return SeasonCtx(year=year, d=d, ev=ev, days=days, game_day=game_day, natavg=natavg, prior=prior or None,
                     prior_meta=meta, prior_hca=p_hca, stored_hca=this and this["hca_points"],
                     stored_sigma=this and this["prediction_sigma"], prev_avg_ortg=prev["avg_ortg"],
                     last=last, proj=proj, const_total=const_total, team_names=[names.get(t, str(t)) for t in ids])


# ── Forecast ──────────────────────────────────────────────────────────────────────────────────────────────

def neutral_forecast(o_h, d_h, t_h, o_a, d_a, t_a, avg_ortg):
    """forecast_game_unrounded at a neutral site (no ols_scale): (home margin, total)."""
    pace = np.where((t_h > 0) & (t_a > 0), 2 * t_h * t_a / np.where((t_h + t_a) != 0, t_h + t_a, 1), 70.0)
    pts_h = o_h * d_a / avg_ortg * (pace / 100)
    pts_a = o_a * d_h / avg_ortg * (pace / 100)
    return pts_h - pts_a, pts_h + pts_a


def blend(cur: np.ndarray, n: np.ndarray, prior: float, pg: float) -> np.ndarray:
    """ncaa.analytics.hca.blend_hca per day; no home game yet (n = 0) or pg = inf gives the prior."""
    if math.isinf(pg):
        return np.full(len(cur), prior)
    cur = np.where(n > 0, cur, 0.0)
    den = n + pg
    return np.where(den > 0, (n * cur + pg * prior) / np.where(den > 0, den, 1), prior)


# ── Solves ────────────────────────────────────────────────────────────────────────────────────────────────

_CTX: dict[int, SeasonCtx] = {}


def solve_key(year: int, s: float, lam: float, fade: float | None) -> str:
    return f"{year}_s{s:g}_l{lam:g}_" + ("flat" if fade is None else f"f{fade:g}")


def run_config(task):
    year, s, lam, fade = task
    c = _CTX[year]
    d, ev = c.d, c.ev
    m0 = np.empty(len(ev.game))
    tot = np.empty(len(ev.game))
    hca_cur = np.zeros(len(c.days))
    hca_n = np.zeros(len(c.days), np.int64)
    for i, day in enumerate(c.days):
        cutoff = date.fromordinal(int(day) - 1)
        avg_o, avg_p, _ = c.natavg[i]
        x = SolveInputs(avg_ortg=avg_o, avg_pace=avg_p, shrink_floor=SHRINK_BASE[0] * s,
                        shrink_ceiling=SHRINK_BASE[1] * s, shrink_decay=SHRINK_BASE[2] * s, recency_lambda=lam,
                        prior=c.prior if fade is not None else None, prior_decay_games=fade or 30.0)
        sol = solve(d, cutoff, x)
        est, n = hca_asof(d, cutoff, sol)
        hca_cur[i], hca_n[i] = (0.0 if math.isnan(est) else est), n
        g = c.game_day == i
        h, a = ev.home[g], ev.away[g]
        m0[g], tot[g] = neutral_forecast(sol.aor[h], sol.adr[h], sol.pace[h], sol.aor[a], sol.adr[a], sol.pace[a],
                                         avg_o)
    return task, {"m0": m0, "tot": tot, "hca_cur": hca_cur, "hca_n": hca_n}


def code_hash() -> str:
    h = hashlib.sha256()
    here = Path(__file__).resolve().parent
    for f in ("solver.py", "data.py", "run.py"):
        h.update((here / f).read_bytes())
    return h.hexdigest()[:12]


class SolveStore:
    """Per (season, configuration) arrays, in memory and cached on disk under the code hash."""

    def __init__(self, cache_dir: Path, workers: int, log=print):
        self.dir = cache_dir / code_hash()
        self.dir.mkdir(parents=True, exist_ok=True)
        self.workers = workers
        self.mem: dict[tuple, dict] = {}
        self.log = log

    def ensure(self, tasks: list[tuple]):
        todo = []
        for t in tasks:
            if t in self.mem:
                continue
            p = self.dir / f"{solve_key(*t)}.npz"
            if p.exists():
                with np.load(p) as z:
                    self.mem[t] = {k: z[k] for k in z.files}
            else:
                todo.append(t)
        if not todo:
            return
        self.log(f"  solving {len(todo)} season-configurations on {self.workers} workers")
        from django.db import connections
        connections.close_all()
        with get_context("fork").Pool(self.workers) as pool:
            for k, (t, res) in enumerate(pool.imap_unordered(run_config, todo, chunksize=1), 1):
                np.savez(self.dir / f"{solve_key(*t)}.npz", **res)
                self.mem[t] = res
                if k % 200 == 0:
                    self.log(f"    {k}/{len(todo)}")

    def get(self, year, s, lam, fade):
        c = _CTX[year]
        return self.mem[(year, s, lam, fade if c.prior_active else None)]


def tasks_for(grid: dict, years) -> list[tuple]:
    out = []
    for y in years:
        fades = ([None] + list(grid["fade"])) if _CTX[y].prior_active else [None]
        out += [(y, s, lam, f) for s in grid["s"] for lam in grid["lam"] for f in fades]
    return out


# ── Tuning ────────────────────────────────────────────────────────────────────────────────────────────────

def model_margin(store: SolveStore, year: int, cfg: dict, flat: bool = False):
    """(margin, total, hca per game, hca per day) for the model with constants cfg."""
    c = _CTX[year]
    r = store.get(year, cfg["s"], cfg["lam"], None if flat else cfg["fade"])
    hca_day = blend(r["hca_cur"], r["hca_n"], c.prior_hca, cfg["pg"])
    hca_g = hca_day[c.game_day] * (~c.ev.neutral)
    return r["m0"] + hca_g, r["tot"], hca_g, hca_day


def sae_table(store: SolveStore, grid: dict, years) -> dict:
    """year -> {(s, lam, fade, pg): sum of absolute margin errors}; fade ignored without an active prior."""
    out = {}
    for y in years:
        c = _CTX[y]
        actual = c.ev.home_score - c.ev.away_score
        home = ~c.ev.neutral
        tab = {}
        fades = grid["fade"] if c.prior_active else [None]
        for s in grid["s"]:
            for lam in grid["lam"]:
                for f in fades:
                    r = store.get(y, s, lam, f)
                    for pg in grid["pg"]:
                        hca_g = blend(r["hca_cur"], r["hca_n"], c.prior_hca, pg)[c.game_day] * home
                        tab[(s, lam, f, pg)] = float(np.abs(r["m0"] + hca_g - actual).sum())
        out[y] = tab
    return out


def _dist(grid, point) -> float:
    return sum(abs(grid[k].index(point[k]) - grid[k].index(COMMITTED[k])) for k in ("s", "lam", "fade", "pg"))


def tune(grid: dict, sae: dict, train) -> dict:
    n = sum(len(_CTX[y].ev.game) for y in train)
    best = None
    for s in grid["s"]:
        for lam in grid["lam"]:
            for f in grid["fade"]:
                for pg in grid["pg"]:
                    tot = sum(sae[y][(s, lam, f if _CTX[y].prior_active else None, pg)] for y in train)
                    point = {"s": s, "lam": lam, "fade": f, "pg": pg}
                    key = (tot / n, _dist(grid, point))
                    if best is None or key < best[0]:
                        best = (key, point)
    return {**best[1], "train_mae": best[0][0]}


def tune_all(store: SolveStore, log=print):
    """Leave-one-season-out choices with the grid-edge rule. Returns (choices, grid, edge_report)."""
    grid = {k: list(v) for k, v in GRID.items()}
    used = {k: {"low": 0, "high": 0} for k in grid}
    rounds = []
    while True:
        store.ensure(tasks_for(grid, ALL_SEASONS))
        sae = sae_table(store, grid, ALL_SEASONS)
        choices = {h: tune(grid, sae, [y for y in COUNTED if y != h]) for h in COUNTED}
        choices["all"] = tune(grid, sae, COUNTED)
        extend = []
        for k in ("s", "lam", "fade", "pg"):
            for end, pos in (("low", 0), ("high", -1)):
                at_edge = [h for h in COUNTED if choices[h][k] == grid[k][pos]]
                steps = EXTENSIONS[k][end]
                if at_edge and steps and used[k][end] < len(steps):
                    extend.append((k, end, steps[used[k][end]], at_edge))
        rounds.append({"grid": {k: list(v) for k, v in grid.items()},
                       "extend": [(k, e, v, h) for k, e, v, h in extend]})
        if not extend:
            break
        for k, end, v, at in extend:
            log(f"  grid edge: {k} {end} chosen by {at}; extending with {v}")
            used[k][end] += 1
            if end == "low":
                grid[k].insert(0, v)
            else:
                grid[k].append(v)
    # still on a non-natural edge after the extensions?
    stuck = []
    for k in ("s", "lam", "fade", "pg"):
        for end, pos in (("low", 0), ("high", -1)):
            natural = not EXTENSIONS[k][end] and not (k == "lam" and end == "high")
            if natural:
                continue
            at = [h for h in COUNTED if choices[h][k] == grid[k][pos]]
            if at:
                stuck.append({"constant": k, "end": end, "value": grid[k][pos], "folds": at})
    return choices, grid, {"rounds": rounds, "grid_edge": stuck}


def setup(years, log=print):
    for y in years:
        if y not in _CTX:
            _CTX[y] = build_ctx(y)
            c = _CTX[y]
            log(f"  {y}: {len(c.ev.game)} games, {len(c.days)} days, {c.d.n_teams} teams, "
                f"{len(c.d.date)} team-game rows, prior {'on' if c.prior_active else 'flat'} "
                f"({c.prior_meta.get('rows_mapped', 0)} mapped)")
    return _CTX


def workers_default() -> int:
    return max(1, (os.cpu_count() or 2) - 2)
