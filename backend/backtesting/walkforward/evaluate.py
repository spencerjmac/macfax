"""
Forecasters, sigma per forecaster per fold, metrics and the pre-registered criteria (N1_walkforward.md, 6d8eeb0).
"""

from __future__ import annotations

import math
from datetime import date

import numpy as np
from scipy.stats import norm

from backtesting.walkforward import run as wr
from backtesting.walkforward.run import _CTX, COUNTED, neutral_forecast

FORECASTERS = ("model", "home", "last", "proj", "flat")
PROJ_SEASONS = tuple(y for y in COUNTED if y in (2020, 2022, 2023, 2024, 2025, 2026))
CLIP = 1e-15
MONTHS = (11, 12, 1, 2, 3, 4)
MONTH_NAME = {11: "Nov", 12: "Dec", 1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr"}


def forecasters(store, year: int, cfg: dict) -> dict:
    """name -> (home margin per game, NaN where the forecaster has no input). Plus 'total', 'const_total',
    'hca'. Every forecaster gets the model's as-of HCA of the day (pre-registration)."""
    c = _CTX[year]
    ev = c.ev
    h, a = ev.home, ev.away
    m, tot, hca_g, _ = wr.model_margin(store, year, cfg)
    out = {"model": m, "home": hca_g.copy(), "total": tot, "const_total": c.const_total, "hca": hca_g}
    L = c.last
    ok = ~np.isnan(L[h, 0]) & ~np.isnan(L[a, 0])
    m0, _ = neutral_forecast(L[h, 0], L[h, 1], L[h, 2], L[a, 0], L[a, 1], L[a, 2], c.prev_avg_ortg)
    out["last"] = np.where(ok, m0 + hca_g, np.nan)
    if c.prior_meta.get("file"):
        P = c.proj
        ok = ~np.isnan(P[h, 0]) & ~np.isnan(P[a, 0]) & ~np.isnan(L[h, 2]) & ~np.isnan(L[a, 2])
        m0, _ = neutral_forecast(P[h, 0], P[h, 1], L[h, 2], P[a, 0], P[a, 1], L[a, 2], c.prev_avg_ortg)
        out["proj"] = np.where(ok, m0 + hca_g, np.nan)
    else:
        out["proj"] = np.full(len(ev.game), np.nan)
    if c.prior_active:
        out["flat"] = store.get(year, cfg["s"], cfg["lam"], None)["m0"] + hca_g
    else:
        out["flat"] = m.copy()
    return out


def actual(year: int) -> np.ndarray:
    ev = _CTX[year].ev
    return ev.home_score - ev.away_score


def fold_sigma(store, cfg: dict, train) -> dict:
    """Sample SD of each forecaster's margin residuals over the training seasons, with this fold's constants.
    The projection forecaster trains on the training seasons that have a projection."""
    res = {f: [] for f in FORECASTERS}
    for t in train:
        F = forecasters(store, t, cfg)
        act = actual(t)
        for f in FORECASTERS:
            r = act - F[f]
            res[f].append(r[~np.isnan(r)])
    return {f: (float(np.std(np.concatenate(v), ddof=1)) if sum(len(x) for x in v) > 1 else math.nan)
            for f, v in res.items()}


def season_records(store, year: int, cfg: dict, sigma: dict) -> dict:
    c = _CTX[year]
    F = forecasters(store, year, cfg)
    rec = {"year": year, "actual": actual(year), "actual_total": c.ev.home_score + c.ev.away_score,
           "month": np.array([date.fromordinal(int(d)).month for d in c.ev.date]), "neutral": c.ev.neutral,
           "total": F["total"], "const_total": F["const_total"], "hca": F["hca"], "sigma": sigma}
    for f in FORECASTERS:
        m = F[f]
        rec[f] = m
        rec[f + "_p"] = norm.cdf(m / sigma[f]) if not math.isnan(sigma[f]) else np.full(len(m), np.nan)
    return rec


# ── metrics ───────────────────────────────────────────────────────────────────────────────────────────────

def losses(m, p, act):
    y = (act > 0).astype(float)
    pc = np.clip(p, CLIP, 1 - CLIP)
    return {
        "abs": np.abs(m - act), "sq": (m - act) ** 2, "err": m - act,
        "su": np.where(m == 0, 0.5, ((m > 0) == (act > 0)).astype(float)),
        "brier": (p - y) ** 2, "logloss": -(y * np.log(pc) + (1 - y) * np.log(1 - pc)),
    }


def summary(recs, f: str, mask_with: str | None = None) -> dict:
    ms, ps, acts = [], [], []
    for r in recs:
        ok = ~np.isnan(r[f])
        if mask_with:
            ok &= ~np.isnan(r[mask_with])
        ms.append(r[f][ok]); ps.append(r[f + "_p"][ok]); acts.append(r["actual"][ok])
    m, p, a = np.concatenate(ms), np.concatenate(ps), np.concatenate(acts)
    if not len(m):
        return {"n": 0}
    L = losses(m, p, a)
    return {"n": int(len(m)), "mae": float(L["abs"].mean()), "rmse": float(math.sqrt(L["sq"].mean())),
            "bias": float(L["err"].mean()), "su": float(L["su"].mean()), "brier": float(L["brier"].mean()),
            "logloss": float(L["logloss"].mean())}


def totals(recs) -> dict:
    t = np.concatenate([r["total"] for r in recs])
    c = np.concatenate([r["const_total"] for r in recs])
    a = np.concatenate([r["actual_total"] for r in recs])
    return {"n": int(len(t)), "mae": float(np.abs(t - a).mean()), "bias": float((t - a).mean()),
            "const_mae": float(np.abs(c - a).mean()), "const_bias": float((c - a).mean())}


def compare(recs, f: str, metric: str) -> dict:
    """Model minus forecaster f on the games both cover: pooled difference, paired game SE, season-block SE
    (cluster-robust, seasons as clusters), and the per-season differences."""
    diffs, per = [], []
    for r in recs:
        ok = ~np.isnan(r[f])
        if not ok.any():
            continue
        a = r["actual"][ok]
        lm = losses(r["model"][ok], r["model_p"][ok], a)
        lf = losses(r[f][ok], r[f + "_p"][ok], a)
        key = "abs" if metric == "mae" else "brier"
        dd = lm[key] - lf[key]
        diffs.append(dd)
        per.append({"year": r["year"], "n": int(len(dd)), "model": float(lm[key].mean()),
                    "other": float(lf[key].mean()), "diff": float(dd.mean())})
    if not diffs:
        return {"n": 0}
    allv = np.concatenate(diffs)
    N = len(allv)
    delta = float(allv.mean())
    se_game = float(allv.std(ddof=1) / math.sqrt(N))
    G = len(per)
    se_block = (float(math.sqrt(G / (G - 1)) * math.sqrt(sum(p["n"] ** 2 * (p["diff"] - delta) ** 2 for p in per)) / N)
                if G > 1 else math.nan)
    return {"n": N, "delta": delta, "se_game": se_game, "se_block": se_block, "seasons": per,
            "season_wins": sum(1 for p in per if p["diff"] < 0)}


def calibration(recs) -> list[dict]:
    p = np.concatenate([r["model_p"] for r in recs])
    y = np.concatenate([(r["actual"] > 0).astype(float) for r in recs])
    out = []
    for b in range(10):
        lo, hi = b / 10, (b + 1) / 10
        m = (p >= lo) & ((p < hi) if b < 9 else (p <= hi))
        n = int(m.sum())
        out.append({"bin": f"{lo:.1f}-{hi:.1f}", "n": n, "mean_p": float(p[m].mean()) if n else None,
                    "observed": float(y[m].mean()) if n else None,
                    "gap_pts": float(100 * (y[m].mean() - p[m].mean())) if n else None})
    return out


def by_month(recs) -> list[dict]:
    out = []
    for mo in MONTHS:
        sub = []
        for r in recs:
            k = r["month"] == mo
            if k.any():
                sub.append({key: (v[k] if isinstance(v, np.ndarray) and len(v) == len(k) else v)
                            for key, v in r.items()})
        if not sub:
            continue
        row = {"month": MONTH_NAME[mo]}
        for f in FORECASTERS:
            s = summary(sub, f)
            row[f] = {"n": s["n"], "mae": s.get("mae"), "brier": s.get("brier")}
        out.append(row)
    return out


def hca_by_month(store, year: int, cfg: dict) -> dict:
    c = _CTX[year]
    _, _, _, hca_day = wr.model_margin(store, year, cfg)
    months = np.array([date.fromordinal(int(d)).month for d in c.days])
    row = {"season": year, "stored_hca": c.stored_hca, "prior_hca": c.prior_hca}
    for mo in MONTHS:
        k = months == mo
        row[MONTH_NAME[mo]] = float(hca_day[k].mean()) if k.any() else None
    row["season_mean_daily"] = float(hca_day.mean())
    row["last_day"] = float(hca_day[-1])
    return row


# ── a run (tuned or fixed) ────────────────────────────────────────────────────────────────────────────────

def run_eval(store, cfg_for: dict) -> dict:
    """cfg_for: season -> constants (COUNTED seasons, then 2012, 2013, 2021). Returns per-season records."""
    recs = {}
    sigmas = {}
    for y in wr.ALL_SEASONS:
        cfg = cfg_for[y]
        train = [t for t in COUNTED if t != y]
        sig = fold_sigma(store, cfg, train)     # 'proj' trains on the training seasons with a projection
        sigmas[y] = sig
        recs[y] = season_records(store, y, cfg, sig)
    return {"recs": recs, "sigmas": sigmas}


def criteria(run: dict, grid_edge: list, start_ok: bool) -> dict:
    recs = [run["recs"][y] for y in COUNTED]
    c1 = compare(recs, "last", "mae")
    home = compare(recs, "home", "mae")
    thr1 = 2 * max(c1["se_game"], c1["se_block"])
    out = {}
    out["1"] = {
        "delta_mae_vs_last": c1["delta"], "se_game": c1["se_game"], "se_block": c1["se_block"], "threshold": -thr1,
        "season_wins": c1["season_wins"], "of": len(c1["seasons"]),
        "home_loses_every_season": all(p["diff"] < 0 for p in home["seasons"]),
        "home_season_losses": sum(1 for p in home["seasons"] if p["diff"] < 0),
        "pass": c1["delta"] < -thr1 and c1["season_wins"] >= 9 and all(p["diff"] < 0 for p in home["seasons"]),
    }
    c2 = compare(recs, "last", "brier")
    out["2"] = {"delta_brier_vs_last": c2["delta"], "se_game": c2["se_game"], "se_block": c2["se_block"],
                "season_wins": c2["season_wins"], "of": len(c2["seasons"]),
                "pass": c2["delta"] < 0 and c2["season_wins"] >= 9}
    precs = [run["recs"][y] for y in PROJ_SEASONS]
    c3m = compare(precs, "proj", "mae")
    c3b = compare(precs, "proj", "brier")
    out["3"] = {"delta_mae_vs_proj": c3m["delta"], "se_game": c3m["se_game"], "threshold": -2 * c3m["se_game"],
                "delta_brier_vs_proj": c3b["delta"], "n": c3m["n"],
                "season_wins_mae": c3m["season_wins"], "season_wins_brier": c3b["season_wins"],
                "pass": c3m["delta"] < -2 * c3m["se_game"] and c3b["delta"] < 0}
    cal = calibration(recs)
    big = [b for b in cal if b["n"] >= 500]
    out["4"] = {"bins_judged": len(big), "worst_gap_pts": max((abs(b["gap_pts"]) for b in big), default=None),
                "pass": all(abs(b["gap_pts"]) <= 3.0 for b in big)}
    tt = totals(recs)
    per = [totals([run["recs"][y]]) for y in COUNTED]
    wins = sum(1 for p in per if p["mae"] < p["const_mae"])
    out["5"] = {"bias": tt["bias"], "mae": tt["mae"], "const_mae": tt["const_mae"], "season_wins": wins,
                "of": len(per), "pass": abs(tt["bias"]) <= 1.0 and wins >= 9}
    out["6"] = {"pass": start_ok, "note": "closure accepted against today's data (ruling 2026-12-13); start check"}
    if grid_edge:
        for k in ("1", "2", "3", "4", "5"):
            if out[k]["pass"]:
                out[k]["pass"] = False
                out[k]["grid_edge"] = True
    return out


def tables(run: dict) -> dict:
    per_season = []
    for y in wr.ALL_SEASONS:
        r = run["recs"][y]
        row = {"season": y, "counted": y in COUNTED}
        for f in FORECASTERS:
            row[f] = summary([r], f)
        row["totals"] = totals([r])
        for f in ("last", "proj", "home", "flat"):
            cm = compare([r], f, "mae")
            cb = compare([r], f, "brier")
            row[f"vs_{f}"] = None if not cm["n"] else {
                "n": cm["n"], "d_mae": cm["delta"], "se_mae": cm["se_game"], "d_brier": cb["delta"],
                "se_brier": cb["se_game"]}
        row["excluded_games"] = {f: int(np.isnan(r[f]).sum()) for f in ("last", "proj")}
        row["sigma"] = run["sigmas"][y]
        per_season.append(row)
    recs = [run["recs"][y] for y in COUNTED]
    pooled = {f: summary(recs, f) for f in FORECASTERS}
    pooled["totals"] = totals(recs)
    for f in ("last", "home", "flat"):
        cm, cb = compare(recs, f, "mae"), compare(recs, f, "brier")
        pooled[f"vs_{f}"] = {k: {kk: v for kk, v in c.items() if kk != "seasons"} for k, c in (("mae", cm), ("brier", cb))}
    precs = [run["recs"][y] for y in PROJ_SEASONS]
    cm, cb = compare(precs, "proj", "mae"), compare(precs, "proj", "brier")
    pooled["vs_proj"] = {k: {kk: v for kk, v in c.items() if kk != "seasons"} for k, c in (("mae", cm), ("brier", cb))}
    pooled["proj_seasons"] = {f: summary(precs, f, mask_with="proj") for f in ("model", "proj")}
    return {"per_season": per_season, "pooled": pooled, "by_month": by_month(recs), "calibration": calibration(recs)}


def excluded_teams(year: int) -> dict:
    """Teams a baseline cannot forecast (no S-1 rating / no projection row or S-1 tempo), named."""
    c = _CTX[year]
    involved = set(c.ev.home.tolist()) | set(c.ev.away.tolist())
    no_last = sorted(c.team_names[i] for i in involved if np.isnan(c.last[i, 0]))
    out = {"last": no_last}
    if c.prior_meta.get("file"):
        out["proj"] = sorted(c.team_names[i] for i in involved
                             if np.isnan(c.proj[i, 0]) or np.isnan(c.last[i, 2]))
    return out
