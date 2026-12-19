"""
N1 P2dt: forecast-side calibration of the predicted margin (docs/model_status/prereg/N1_P2dt_tails.md).

C1: m' = b m. C2: m' = sign(m) [b1 min(|m|, 15) + b2 max(|m| - 15, 0)]. Fitted by least absolute deviation on
earlier seasons only; sigma of the calibrated forecast refit in-fold.
"""

from __future__ import annotations

import math

import numpy as np
from scipy import sparse
from scipy.optimize import linprog
from scipy.stats import norm

from backtesting.p2d import run as p2d
from backtesting.walkforward import evaluate as we
from backtesting.walkforward import run as wr

HINGE = 15.0
TRAIN_EXTRA = (2012, 2013)          # apart seasons that may train later folds (2021 never trains)
THRESHOLDS = (20.0, 25.0, 30.0)
SPEC_B = p2d.spec("d2", 0.25)
SPEC_V = p2d.LIVE_V


def weighted_median(values: np.ndarray, weights: np.ndarray) -> float:
    """Lower weighted median."""
    o = np.argsort(values, kind="stable")
    v, w = values[o], weights[o]
    c = np.cumsum(w)
    return float(v[np.searchsorted(c, 0.5 * c[-1], side="left")])


def fit_c1(m: np.ndarray, a: np.ndarray) -> float:
    """argmin_b sum |a - b m|: the |m|-weighted median of a / m."""
    k = np.abs(m) > 1e-12
    return weighted_median(a[k] / m[k], np.abs(m[k]))


def hinge_parts(m: np.ndarray):
    am = np.abs(m)
    return np.minimum(am, HINGE), np.maximum(am - HINGE, 0.0)


def _c2_loss_given_b2(s, u, v, b2, pos):
    """min over b1 of sum |s - b1 u - b2 v|: b1 is the u-weighted median of (s - b2 v) / u over rows with u > 0."""
    r = (s[pos] - b2 * v[pos]) / u[pos]
    b1 = weighted_median(r, u[pos])
    return float(np.abs(s - b1 * u - b2 * v).sum()), b1


def fit_c2(m: np.ndarray, a: np.ndarray, tol: float = 1e-7) -> tuple[float, float]:
    """argmin_{b1, b2} sum |sign(m) a - (b1 u + b2 v)|. Exact: the loss after minimising over b1 (a weighted median)
    is convex in b2, so a golden-section search over b2 finds the LAD optimum (the same optimum as the linear
    program, fit_c2_lp, which is the test oracle)."""
    u, v = hinge_parts(m)
    s = np.sign(m) * a
    pos = u > 1e-12
    lo, hi = 0.0, 4.0
    phi = (math.sqrt(5) - 1) / 2
    x1, x2 = hi - phi * (hi - lo), lo + phi * (hi - lo)
    f1, f2 = _c2_loss_given_b2(s, u, v, x1, pos)[0], _c2_loss_given_b2(s, u, v, x2, pos)[0]
    while hi - lo > tol:
        if f1 <= f2:
            hi, x2, f2 = x2, x1, f1
            x1 = hi - phi * (hi - lo)
            f1 = _c2_loss_given_b2(s, u, v, x1, pos)[0]
        else:
            lo, x1, f1 = x1, x2, f2
            x2 = lo + phi * (hi - lo)
            f2 = _c2_loss_given_b2(s, u, v, x2, pos)[0]
    b2 = 0.5 * (lo + hi)
    return _c2_loss_given_b2(s, u, v, b2, pos)[1], b2


def fit_c2_lp(m: np.ndarray, a: np.ndarray) -> tuple[float, float]:
    """The same fit as a linear program (HiGHS); the oracle for fit_c2 in the tests (slow on a full season set)."""
    u, v = hinge_parts(m)
    s = np.sign(m) * a
    n = len(m)
    eye = sparse.identity(n, format="csr")
    A = sparse.hstack([sparse.csr_matrix(u.reshape(-1, 1)), sparse.csr_matrix(v.reshape(-1, 1)), eye, -eye], format="csr")
    c = np.concatenate([[0.0, 0.0], np.ones(2 * n)])
    res = linprog(c, A_eq=A, b_eq=s, bounds=[(None, None)] * 2 + [(0, None)] * (2 * n), method="highs")
    if res.status != 0:
        raise RuntimeError(f"C2 fit failed: {res.message}")
    return float(res.x[0]), float(res.x[1])


def apply(kind: str, m: np.ndarray, p: tuple) -> np.ndarray:
    if kind == "c1":
        return p[0] * m
    u, v = hinge_parts(m)
    return np.sign(m) * (p[0] * u + p[1] * v)


def training_pool(h: int) -> list[int]:
    return [s for s in TRAIN_EXTRA + tuple(wr.COUNTED) if s < h]


def fit_fold(run_b: dict, h: int) -> dict:
    """Fits for held-out season h on B's margins of the seasons strictly earlier than h."""
    pool = training_pool(h)
    out = {"train": pool}
    if not pool:
        out.update({"c1": (1.0,), "c2": (1.0, 1.0), "n": 0})
        return out
    m = np.concatenate([run_b["recs"][s]["model"] for s in pool])
    a = np.concatenate([run_b["recs"][s]["actual"] for s in pool])
    c1, c2 = (fit_c1(m, a),), fit_c2(m, a)
    out.update({"c1": c1, "c2": c2, "n": int(len(m)), "mae_b": float(np.abs(m - a).mean()),
                "mae_c1": float(np.abs(apply("c1", m, c1) - a).mean()),
                "mae_c2": float(np.abs(apply("c2", m, c2) - a).mean())})
    return out


def sigma_in_fold(run_b: dict, h: int, kind: str, p: tuple) -> float:
    """Sample SD (ddof 1) of actual - m' over the counted seasons other than h, fold parameters applied."""
    res = [run_b["recs"][t]["actual"] - apply(kind, run_b["recs"][t]["model"], p) for t in wr.COUNTED if t != h]
    return float(np.std(np.concatenate(res), ddof=1))


def calibrated_run(run_b: dict, folds: dict, kind: str) -> dict:
    """Records of B with the model margin replaced by the fold's calibrated margin, sigma refit in-fold."""
    recs, sigmas = {}, {}
    for y in wr.ALL_SEASONS:
        p = folds[y][kind]
        r = dict(run_b["recs"][y])
        m = apply(kind, run_b["recs"][y]["model"], p)
        sig = sigma_in_fold(run_b, y, kind, p)
        r["model"] = m
        r["model_p"] = norm.cdf(m / sig)
        r["sigma"] = {**run_b["recs"][y]["sigma"], "model": sig}
        recs[y] = r
        sigmas[y] = r["sigma"]
    return {"recs": recs, "sigmas": sigmas}


def tails(runs: dict, thresholds=THRESHOLDS) -> dict:
    """name -> threshold -> own-selection n, MAE, favourite-side bias, mean predicted; counted seasons."""
    out = {}
    for name, run in runs.items():
        m = np.concatenate([run["recs"][y]["model"] for y in wr.COUNTED])
        a = np.concatenate([run["recs"][y]["actual"] for y in wr.COUNTED])
        row = {}
        for th in thresholds:
            k = np.abs(m) >= th
            row[f"{th:g}"] = {"n": int(k.sum()), "mae": float(np.abs(m[k] - a[k]).mean()) if k.any() else None,
                              "bias_fav": float(np.mean(np.sign(m[k]) * (m[k] - a[k]))) if k.any() else None,
                              "mean_abs_pred": float(np.abs(m[k]).mean()) if k.any() else None}
        out[name] = row
    return out


def line4(run_c: dict, run_v: dict, threshold: float = 25.0) -> dict:
    tc = tails({"c": run_c}, (threshold,))["c"][f"{threshold:g}"]
    tv = tails({"v": run_v}, (threshold,))["v"][f"{threshold:g}"]
    return {"bias_c": tc["bias_fav"], "bias_v": tv["bias_fav"], "n_c": tc["n"], "n_v": tv["n"],
            "pass": tc["bias_fav"] >= tv["bias_fav"]}
