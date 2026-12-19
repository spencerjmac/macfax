"""
N1 P2a0: VH against V, the pre-registered bar (N1_P2a0_hca.md) and the reported tables.
"""

from __future__ import annotations

import math
from datetime import date

import numpy as np

from backtesting.p1 import bars as pb
from backtesting.p1 import run as pr
from backtesting.p2a0 import run as p2
from backtesting.walkforward import data as wd
from backtesting.walkforward import evaluate as we
from backtesting.walkforward import run as wr
from backtesting.walkforward.solver import SolveInputs, solve

MARGIN_BINS = ((0, 5, "0–5"), (5, 10, "5–10"), (10, 15, "10–15"), (15, 20, "15–20"), (20, 25, "20–25"),
               (25, 10 ** 6, "≥25"))


def tables(run_x: dict, run_b: dict, label: str = "VH") -> dict:
    t = pb.tables(run_x, run_b)
    C = wr.COUNTED
    t["feb_mar"] = pb.compare_block(run_x, run_b, C, lambda y, r: np.isin(r["month"], (2, 3)))
    t["margin"] = [{"bin": name, **pb.compare_block(
        run_x, run_b, C, lambda y, r, lo=lo, hi=hi: (np.abs(r["base"]) >= lo) & (np.abs(r["base"]) < hi))}
        for lo, hi, name in MARGIN_BINS]
    t["tail"] = tail(run_x, run_b, label=label)
    return t


def _fav(m, a):
    return float(np.mean(np.sign(m) * (m - a))) if len(m) else None


def tail(run_x: dict, run_b: dict, thresholds=(20.0, 25.0, 30.0), label: str = "VH") -> dict:
    """Games whose own predicted |margin| >= threshold (each run its own selection): n, MAE, favourite-side bias.
    The paired set (V predicts >= threshold) is also given, with both runs' numbers on the same games."""
    out = {}
    C = wr.COUNTED
    for th in thresholds:
        row = {}
        for name, run in ((label, run_x), ("V", run_b)):
            m = np.concatenate([run["recs"][y]["model"] for y in C])
            a = np.concatenate([run["recs"][y]["actual"] for y in C])
            k = np.abs(m) >= th
            row[name] = {"n": int(k.sum()), "mae": float(np.abs(m[k] - a[k]).mean()) if k.any() else None,
                         "bias_fav": _fav(m[k], a[k]),
                         "mean_abs_pred": float(np.abs(m[k]).mean()) if k.any() else None,
                         "mean_fav_actual": float(np.mean(np.sign(m[k]) * a[k])) if k.any() else None}
        mx = np.concatenate([run_x["recs"][y]["model"] for y in C])
        mb = np.concatenate([run_b["recs"][y]["model"] for y in C])
        a = np.concatenate([run_x["recs"][y]["actual"] for y in C])
        k = np.abs(mb) >= th
        row["paired_on_V"] = {"n": int(k.sum()), "X_mae": float(np.abs(mx[k] - a[k]).mean()),
                              "V_mae": float(np.abs(mb[k] - a[k]).mean()), "X_bias_fav": float(np.mean(np.sign(mb[k]) * (mx[k] - a[k]))),
                              "V_bias_fav": _fav(mb[k], a[k])}
        out[f"{th:g}"] = row
    return out


def bar(t: dict) -> dict:
    p = t["pooled"]["vs_base_mae"]
    fm = t["feb_mar"]["vs_base_mae"]
    nov = next(m for m in t["month"] if m["month"] == "Nov")["vs_base_mae"]
    a_pass = p["delta"] < -2 * p["se"]
    b_pass = fm["delta"] < -2 * fm["se"] and nov["delta"] <= nov["se"]
    r = {"1": {"pooled_d_mae": p["delta"], "pooled_se": p["se"], "a": a_pass, "feb_mar_d_mae": fm["delta"],
               "feb_mar_se": fm["se"], "nov_d_mae": nov["delta"], "nov_se": nov["se"], "b": b_pass,
               "pass": a_pass or b_pass}}
    worse = []
    for kind, rows in (("month", t["month"]), ("games", t["gp"])):
        for row in rows:
            c = row.get("vs_base_mae")
            if c and c["delta"] > c["se"]:
                worse.append({"bucket": f"{kind} {row.get('month', row.get('bin'))}", "d_mae": c["delta"], "se": c["se"]})
    r["2"] = {"worse_by_more_than_1se": worse, "pass": not worse}
    bx, bb = t["totals"]["x"]["bias"], t["totals"]["base"]["bias"]
    r["3"] = {"bias_vh": bx, "bias_v": bb, "pass": abs(bx) <= abs(bb)}
    r["all"] = all(r[k]["pass"] for k in "123")
    return r


# ── as-of H, convergence, hard-coded points ───────────────────────────────────────────────────────────────

def h_tables(runner, spec_v, spec_vh) -> list[dict]:
    rows = []
    for y in wr.ALL_SEASONS:
        c = wr._CTX[y]
        nat = wd.stored_nat_avg(y)
        row = {"season": y, "stored_hca": c.stored_hca, "prior_hca": c.prior_hca,
               "hard_coded_points": p2.hard_coded_points(nat["avg_ortg"], nat["avg_pace"]),
               "avg_ortg": nat["avg_ortg"], "avg_pace": nat["avg_pace"]}
        months = np.array([date.fromordinal(int(dd)).month for dd in c.days])
        for name, spec in (("V", spec_v), ("VH", spec_vh)):
            r = runner.full[(y, spec)]
            h = wr.blend(r["hca_cur"], r["hca_n"], c.prior_hca, pr.PG)
            row[name] = {"first": float(h[0]), "last": float(h[-1]), "mean": float(h.mean()),
                         "month": {we.MONTH_NAME[m]: (float(h[months == m].mean()) if (months == m).any() else None)
                                   for m in we.MONTHS}}
        r = runner.full[(y, spec_vh)]
        row["passes_max"], row["passes_mean"] = int(r["passes"].max()), float(r["passes"].mean())
        row["remaining_max"] = float(r["remaining"].max())
        row["not_converged_days"] = int((r["remaining"] >= p2.TOL).sum())
        row["h0_minus_h_mean"] = float(np.mean(wr.blend(r["hca_cur"], r["hca_n"], c.prior_hca, pr.PG) - r["h0"]))
        row["f_used"] = {"first": float(r["f_used"][0]), "last": float(r["f_used"][-1]), "mean": float(r["f_used"].mean())}
        rows.append(row)
    return rows


def rating_shift(runner, spec_v, spec_vh) -> list[dict]:
    """VH - V at the last forecast day of each season: mean |dAdjEM|, and its relation to the share of a team's
    non-neutral games played at home (home-heavy v road-heavy)."""
    rows = []
    for y in wr.ALL_SEASONS:
        c = wr._CTX[y]
        d = c.d
        i = len(c.days) - 1
        cutoff = date.fromordinal(int(c.days[i]) - 1)
        avg_o, avg_p, _ = c.natavg[i]
        extra = pr.spec_inputs(y, ("V",) + spec_vh[1:])
        base = dict(avg_ortg=avg_o, avg_pace=avg_p, shrink_floor=wr.SHRINK_BASE[0], shrink_ceiling=wr.SHRINK_BASE[1],
                    shrink_decay=wr.SHRINK_BASE[2], recency_lambda=pr.LAM, prior_decay_games=pr.FADE_LIVE, **extra)
        sv = solve(d, cutoff, SolveInputs(**base))
        f = float(runner.full[(y, spec_vh)]["f_used"][i])
        sx = solve(d, cutoff, SolveInputs(site_factor=f, **base))
        played = (sv.games > 0) & (sx.games > 0)
        dem = (sx.aor - sx.adr) - (sv.aor - sv.adr)
        n = int(np.searchsorted(d.date, cutoff.toordinal(), side="right"))
        t, ha, neu = d.team[:n], d.home_away[:n], d.neutral[:n]
        ok = (t >= 0) & ~neu & np.isin(ha, ("H", "A"))
        home = np.bincount(t[ok & (ha == "H")], minlength=d.n_teams).astype(float)
        away = np.bincount(t[ok & (ha == "A")], minlength=d.n_teams).astype(float)
        share = np.where(home + away > 0, home / np.maximum(home + away, 1), np.nan)
        m = played & ~np.isnan(share)
        q = np.nanpercentile(share[m], [25, 75])
        hh, rr = m & (share >= q[1]), m & (share <= q[0])
        rows.append({"season": y, "day": str(cutoff), "f_used": f, "mean_abs_d_em": float(np.abs(dem[played]).mean()),
                     "mean_d_em": float(dem[played].mean()), "max_abs_d_em": float(np.abs(dem[played]).max()),
                     "corr_with_home_share": float(np.corrcoef(share[m], dem[m])[0, 1]),
                     "home_heavy_mean_d_em": float(dem[hh].mean()), "road_heavy_mean_d_em": float(dem[rr].mean()),
                     "teams": int(played.sum())})
    return rows


# ── markdown ──────────────────────────────────────────────────────────────────────────────────────────────

def margin_md(t: dict, label: str = "VH") -> list[str]:
    L = [f"| V-predicted |margin| | Games | MAE {label} | MAE V | Δ MAE {label} − V ± SE |", "|---|---|---|---|---|"]
    for r in t["margin"]:
        if not r.get("n"):
            continue
        L.append(f"| {r['bin']} | {r['n']} | {pb.f(r['model']['mae'])} | {pb.f(r['base']['mae'])} | {pb._d(r.get('vs_base_mae'))} |")
    return L


def tail_md(t: dict, label: str = "VH") -> list[str]:
    L = ["| Predicted |margin| ≥ | Run | Games | MAE | Favourite-side bias (m − actual, in favourite's direction) | Mean predicted | Mean actual (favourite side) |",
         "|---|---|---|---|---|---|---|"]
    for th, row in t["tail"].items():
        for name in ("V", label):
            r = row[name]
            L.append(f"| {th} | {name} | {r['n']} | {pb.f(r['mae'])} | {pb.f(r['bias_fav'], 3, True)} | "
                     f"{pb.f(r['mean_abs_pred'], 2)} | {pb.f(r['mean_fav_actual'], 2)} |")
    L += ["", "On the games V predicts at ≥ threshold (same games for both runs):", "",
          f"| ≥ | Games | MAE V | MAE {label} | Bias V | Bias {label} ({label} margin, same games) |", "|---|---|---|---|---|---|"]
    for th, row in t["tail"].items():
        p = row["paired_on_V"]
        L.append(f"| {th} | {p['n']} | {pb.f(p['V_mae'])} | {pb.f(p['X_mae'])} | {pb.f(p['V_bias_fav'], 3, True)} | "
                 f"{pb.f(p['X_bias_fav'], 3, True)} |")
    return L
