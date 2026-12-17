"""
L1 v0: opponent-adjusted ridge rating on capped game margins (CFB fast track, plan "Fast track").

Model (one season, fit as of a cutoff date):
    clip(home_pts - away_pts, -C, C) = r_home - r_away + HFA * (not neutral) + e
    r_team = rating for an FBS team; fcs_level + d_team for an FCS team
    penalty: lam * (r_t - kappa * prior_t)^2 for FBS teams  (prior_t = our previous-season final rating,
             centred on that season's FBS mean; 0 when the team has none), lam_fcs * d_t^2 for FCS teams.
    HFA and fcs_level are fitted in the same solve (cutoff games only); tiny ridge for stability.
The prior fades by games played through the ridge itself: its weight is lam / (lam + games).
Ratings are reported centred: the FBS mean is 0, so a rating is points vs an average FBS team, neutral field.

Backtest (cfb_backtest_l1): every eval game is predicted from a fit on games dated (US Eastern) strictly
before its date. Constants are chosen inside leave-one-season-out folds. Nothing here is a model input from
CFBD's Elo or the betting line: both are benchmarks only.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo

import numpy as np
from scipy.special import ndtr

ET = ZoneInfo("America/New_York")
TINY = 1e-6

# Widened grid (V0-2 ruling, 2026-12-08): pre-registered grid plus kappa 0.95/1.0 and lam 3.
GRID = {
    "cap": [17.0, 21.0, 24.0, 28.0, 35.0, 100.0],
    "lam": [1.0, 2.0, 3.0, 4.0, 8.0, 16.0],
    "kappa": [0.4, 0.55, 0.7, 0.85, 0.95, 1.0],
    "lam_fcs": [0.5, 2.0, 8.0],
}

# L1 v0 constants: full-sample refit on GRID over the 11 non-2020 seasons 2014-2025 (pooled margin MAE 12.819).
# cap 100 never binds, i.e. uncapped margins. Backtest (LOYO): margin MAE beats CFBD Elo 9/11 seasons
# (12.87 vs 13.01); every calibration decile within +-0.05. Win probability FAILED the bar (Brier 7/11):
# Phi(pred / sigma) probabilities are not for publication. Campus games use the season's own fitted HFA.
L1_V0 = {"cap": 100.0, "lam": 3.0, "kappa": 0.7, "lam_fcs": 2.0}
L1_V0_SIGMA = 16.28


def grid_points() -> list[dict]:
    keys = list(GRID)
    return [dict(zip(keys, values)) for values in itertools.product(*(GRID[k] for k in keys))]


@dataclass
class Season:
    """One season's completed games, sorted by Eastern date, with season-local team indices."""

    year: int
    team_ids: list[int]                   # espn ids, index = column
    is_fcs: np.ndarray                    # per team
    home: np.ndarray
    away: np.ndarray
    neutral: np.ndarray
    margin: np.ndarray                    # home - away (uncapped)
    day: np.ndarray                       # Eastern date ordinal
    game_ids: np.ndarray
    # eval rows (indices into the arrays above) and their cutoff index (games before that day)
    eval_rows: np.ndarray = field(default_factory=lambda: np.zeros(0, int))
    eval_cut: np.ndarray = field(default_factory=lambda: np.zeros(0, int))
    cuts: np.ndarray = field(default_factory=lambda: np.zeros(0, int))   # distinct cutoffs (+ final = n)
    G: np.ndarray | None = None           # (len(cuts), p, p) normal matrices
    Xt_by_cut: list | None = None

    @property
    def n_teams(self) -> int:
        return len(self.team_ids)

    def design(self) -> np.ndarray:
        n, p = len(self.home), 2 + self.n_teams
        X = np.zeros((n, p))
        rows = np.arange(n)
        X[:, 0] = ~self.neutral
        X[:, 1] = self.is_fcs[self.home].astype(float) - self.is_fcs[self.away].astype(float)
        X[rows, 2 + self.home] += 1.0
        X[rows, 2 + self.away] -= 1.0
        return X

    def prepare(self, eval_mask: np.ndarray | None):
        """Cutoffs for the eval days (+ the full season) and their normal matrices."""
        if eval_mask is not None and eval_mask.any():
            self.eval_rows = np.flatnonzero(eval_mask)
            self.eval_cut = np.searchsorted(self.day, self.day[self.eval_rows], side="left")
        cuts = sorted(set(self.eval_cut.tolist()) | {len(self.day)})
        self.cuts = np.array(cuts, int)
        X = self.design()
        self._X = X
        self.G = np.stack([X[:k].T @ X[:k] for k in self.cuts])


def build_season(year: int, games: list[dict], eval_pred=None) -> Season:
    """games: dicts with espn_id, home_id, away_id, home_level, away_level, is_neutral, home_points,
    away_points, start_date (aware). Only completed games with scores belong here."""
    games = sorted(games, key=lambda g: (g["start_date"].astimezone(ET).date(), g["espn_id"]))
    level = {}
    for g in games:
        level.setdefault(g["home_id"], g["home_level"])
        level.setdefault(g["away_id"], g["away_level"])
    team_ids = sorted(level)
    idx = {t: i for i, t in enumerate(team_ids)}
    s = Season(
        year=year,
        team_ids=team_ids,
        is_fcs=np.array([level[t] != "fbs" for t in team_ids]),
        home=np.array([idx[g["home_id"]] for g in games], int),
        away=np.array([idx[g["away_id"]] for g in games], int),
        neutral=np.array([bool(g["is_neutral"]) for g in games]),
        margin=np.array([g["home_points"] - g["away_points"] for g in games], float),
        day=np.array([g["start_date"].astimezone(ET).date().toordinal() for g in games], int),
        game_ids=np.array([g["espn_id"] for g in games], np.int64),
    )
    s.games = games
    mask = np.array([bool(eval_pred(g)) for g in games]) if eval_pred else None
    s.prepare(mask)
    return s


def solve_season(s: Season, params: dict, prior: dict[int, float], hfa_prior: float | None = None,
                 hfa_k: float | None = None, fcs: dict | None = None) -> dict:
    """Fit every cutoff of a season at once. Returns coefficients per cutoff (len(cuts), p).

    hfa_prior / hfa_k (CR-3a, research only; v0 leaves both None): when hfa_prior is given, the HFA at each
    cutoff is (n * h_season + k * hfa_prior) / (n + k), n = non-neutral games before the cutoff and h_season
    the free fit's HFA; hfa_k = inf holds it at hfa_prior. Ratings are then refit with the HFA fixed.
    "hfa_free" in the result is the free HFA per cutoff (what the next season's prior is built from).

    fcs (CR-3c, research only; v0 leaves it None), keys all optional:
      level_prior, level_k: the shared FCS level (relative to the FBS mean) at each cutoff is
          (m * l_season + k * level_prior) / (m + k), m = FBS-v-FCS games before the cutoff, l_season the free
          fit's level at the cutoff; k = inf holds it. The rest is refit with the level fixed.
      pooled: every FCS team deviation is fixed at 0 (one pooled FCS team at the level above).
      team_prior: {espn id: last season's deviation}; the FCS penalty becomes lam_fcs * (d - kappa * prior)^2.
      weight: rows with an FCS team get this weight in the least squares.
    "lvl_free" / "lvl_target" / "lvl_used" in the result: the free level, the fixed target (both relative to the
    free fit's FBS mean) and the level in the refit solution (relative to its own FBS mean, which moves a little
    when the fixed level disagrees with the data), per cutoff.
    """
    fcs = fcs or {}
    p = 2 + s.n_teams
    L = np.full(p, TINY)
    mu = np.zeros(p)
    fbs = ~s.is_fcs
    L[2:][fbs] = params["lam"]
    L[2:][s.is_fcs] = params["lam_fcs"]
    mu[2:][fbs] = [params["kappa"] * prior.get(t, 0.0) for t, f in zip(s.team_ids, fbs) if f]
    if fcs.get("team_prior"):
        mu[2:][s.is_fcs] = [params["kappa"] * fcs["team_prior"].get(t, 0.0) for t, f in zip(s.team_ids, s.is_fcs) if f]
    y = np.clip(s.margin, -params["cap"], params["cap"])
    X = s._X
    w = fcs.get("weight", 1.0)
    if w != 1.0:
        cache = s.__dict__.setdefault("_gw", {})
        if w not in cache:
            rw = np.where(s.is_fcs[s.home] | s.is_fcs[s.away], w, 1.0)
            cache[w] = (rw, np.stack([X[:k].T @ (X[:k] * rw[:k, None]) for k in s.cuts]))
        rw, G = cache[w]
        yw = y * rw
    else:
        G, yw = s.G, y
    b = np.stack([X[:k].T @ yw[:k] for k in s.cuts])
    A = G + np.diag(L)[None, :, :]
    rhs = b + (L * mu)[None, :]
    beta = np.linalg.solve(A, rhs[..., None])[..., 0]
    nc = len(s.cuts)
    fbs_mean = beta[:, 2:][:, fbs].mean(axis=1)
    out = {"beta": beta, "hfa_free": beta[:, 0].copy(), "lvl_free": beta[:, 1] - fbs_mean}
    V = np.zeros((nc, p))
    fixed = np.zeros(p, bool)
    if hfa_prior is not None and hfa_k:
        n = G[:, 0, 0] if w == 1.0 else s.G[:, 0, 0]
        V[:, 0] = float(hfa_prior) if np.isinf(hfa_k) else (n * beta[:, 0] + hfa_k * hfa_prior) / (n + hfa_k)
        fixed[0] = True
    if fcs.get("level_prior") is not None and fcs.get("level_k"):
        m = np.concatenate([[0.0], np.cumsum(np.abs(X[:, 1]))])[s.cuts]
        lp, k = float(fcs["level_prior"]), fcs["level_k"]
        lvl = np.full(nc, lp) if np.isinf(k) else (m * out["lvl_free"] + k * lp) / (m + k)
        V[:, 1] = lvl + fbs_mean
        out["lvl_target"] = lvl
        fixed[1] = True
    if fcs.get("pooled"):
        fixed[2:][s.is_fcs] = True
    if fixed.any():
        J, F = np.flatnonzero(~fixed), np.flatnonzero(fixed)
        adj = np.einsum("cjf,cf->cj", G[:, J][:, :, F], V[:, F])
        rest = np.linalg.solve(A[:, J][:, :, J], (rhs[:, J] - adj)[..., None])[..., 0]
        full = np.zeros((nc, p))
        full[:, J] = rest
        full[:, F] = V[:, F]
        out["beta"] = full
    bb = out["beta"]
    out["lvl_used"] = bb[:, 1] - bb[:, 2:][:, fbs].mean(axis=1)
    out.setdefault("lvl_target", out["lvl_free"])
    return out


def effective(s: Season, beta: np.ndarray) -> np.ndarray:
    """Team ratings (FCS teams = fcs_level + deviation), centred on the FBS mean."""
    r = beta[2:] + beta[1] * s.is_fcs
    return r - r[~s.is_fcs].mean()


def predict_eval(s: Season, sol: dict) -> tuple[np.ndarray, np.ndarray]:
    """Home-margin predictions for the season's eval rows, each from its cutoff's fit; and the HFA used."""
    pos = {k: i for i, k in enumerate(s.cuts)}
    beta = sol["beta"][[pos[k] for k in s.eval_cut]]
    h, a = s.home[s.eval_rows], s.away[s.eval_rows]
    r_h = beta[np.arange(len(h)), 2 + h] + beta[:, 1] * s.is_fcs[h]
    r_a = beta[np.arange(len(a)), 2 + a] + beta[:, 1] * s.is_fcs[a]
    hfa = beta[:, 0]
    return r_h - r_a + hfa * (~s.neutral[s.eval_rows]), hfa


def final_ratings(s: Season, sol: dict) -> tuple[dict[int, float], float, float]:
    """(espn id -> centred rating, HFA, fcs_level relative to the FBS mean) from the full-season fit."""
    beta = sol["beta"][-1]
    r = effective(s, beta)
    raw_fbs_mean = (beta[2:] + beta[1] * s.is_fcs)[~s.is_fcs].mean()
    return dict(zip(s.team_ids, r.tolist())), float(beta[0]), float(beta[1] - raw_fbs_mean)


def run_chain(seasons: list[Season], params: dict, hfa_mode: str | None = None, hfa_k: float | None = None,
              fcs_mode: str | None = None, fcs_k: float | None = None, fcs_team: bool = False,
              fcs_weight: float = 1.0) -> dict:
    """Sequential seasons with the previous final rating as prior. Returns per-season eval predictions,
    eval-day HFA, and final ratings / HFA.

    hfa_mode (CR-3a, research only): None = free HFA (v0); "last" = prior is last season's final free HFA;
    "mean3" = mean of the last three seasons' final free HFA (fewer where fewer exist). hfa_k as in solve_season.
    fcs_mode (CR-3c, research only): None = free shared FCS level (v0); "last" = level prior is last season's final
    free level (shrunk with fcs_k games); "pooled" = held at it, every FCS deviation 0. fcs_team: each FCS team's
    last-season deviation is its prior. fcs_weight: weight of rows with an FCS team.
    """
    prior: dict[int, float] = {}
    hist: list[float] = []
    lvl_hist: list[float] = []
    dprev: dict[int, float] = {}
    out = {}
    for s in seasons:
        hp = None
        if hfa_mode and hist:
            hp = hist[-1] if hfa_mode == "last" else float(np.mean(hist[-3:]))
        fc = None
        if (fcs_mode or fcs_weight != 1.0) or fcs_team:
            fc = {"weight": fcs_weight}
            if fcs_mode and lvl_hist:
                fc["level_prior"] = lvl_hist[-1]
                fc["level_k"] = float("inf") if fcs_mode == "pooled" else fcs_k
                fc["pooled"] = fcs_mode == "pooled"
            if fcs_team and dprev:
                fc["team_prior"] = dprev
        sol = solve_season(s, params, prior, hp, hfa_k, fc)
        pred, hfa = predict_eval(s, sol) if len(s.eval_rows) else (np.zeros(0), np.zeros(0))
        ratings, hfa_final, fcs_level = final_ratings(s, sol)
        pos = {k: i for i, k in enumerate(s.cuts)}
        ix = [pos[k] for k in s.eval_cut]
        lvl_eval = sol["lvl_used"][ix] if len(s.eval_rows) else np.zeros(0)
        lvl_target = sol["lvl_target"][ix] if len(s.eval_rows) else np.zeros(0)
        out[s.year] = {"pred": pred, "hfa_eval": hfa, "ratings": ratings, "hfa": hfa_final, "fcs": fcs_level,
                       "hfa_free_final": float(sol["hfa_free"][-1]), "hfa_prior": hp,
                       "lvl_free_final": float(sol["lvl_free"][-1]), "lvl_eval": lvl_eval, "lvl_target": lvl_target,
                       "lvl_prior": None if fc is None else fc.get("level_prior"), "beta": sol["beta"], "cuts": s.cuts}
        hist.append(float(sol["hfa_free"][-1]))
        lvl_hist.append(float(sol["lvl_free"][-1]))
        bf = sol["beta"][-1]
        dprev = {t: float(bf[2 + i]) for i, t in enumerate(s.team_ids) if s.is_fcs[i]}
        prior = ratings
    return out


# ── Metrics ──────────────────────────────────────────────────────────────────

def phi(x):
    return ndtr(np.asarray(x, float))


def win_prob(pred: np.ndarray, sigma: float) -> np.ndarray:
    return phi(pred / sigma)


def metrics(pred: np.ndarray, margin: np.ndarray, prob: np.ndarray | None) -> dict:
    won = (margin > 0).astype(float)
    out = {"n": int(len(pred)), "mae": float(np.mean(np.abs(margin - pred))),
           "rmse": float(np.sqrt(np.mean((margin - pred) ** 2))),
           "su": float(np.mean(np.where(pred == 0, 0.5, (np.sign(pred) == np.sign(margin)).astype(float))))}
    if prob is not None:
        p = np.clip(prob, 1e-6, 1 - 1e-6)
        out["brier"] = float(np.mean((p - won) ** 2))
        out["logloss"] = float(-np.mean(won * np.log(p) + (1 - won) * np.log(1 - p)))
    return out


def deciles(prob: np.ndarray, margin: np.ndarray, equal_count: bool = True) -> list[dict]:
    won = (margin > 0).astype(float)
    if equal_count:
        order = np.argsort(prob, kind="stable")
        bins = np.array_split(order, 10)
    else:
        edges = np.minimum((prob * 10).astype(int), 9)
        bins = [np.flatnonzero(edges == b) for b in range(10)]
    rows = []
    for b in bins:
        if len(b) == 0:
            rows.append({"n": 0})
            continue
        pred, obs = float(prob[b].mean()), float(won[b].mean())
        rows.append({"n": int(len(b)), "pred": pred, "obs": obs, "gap": obs - pred})
    return rows
