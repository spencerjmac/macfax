"""
N1 P1: records, comparisons against the baseline, the pre-registered bar (N1_P1_prior.md) and the ADJ-0 tables.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from backtesting.adj0 import buckets as bk
from backtesting.p1 import run as pr
from backtesting.walkforward import evaluate as we
from backtesting.walkforward import run as wr

MONTHS = ((11, "Nov"), (12, "Dec"), (1, "Jan"), (2, "Feb"), (3, "Mar"), (4, "Apr"))
GP_BINS = bk.GP_BINS
_GP: dict[int, np.ndarray] = {}


def gp(year: int) -> np.ndarray:
    """Per game: the smaller of the two teams' games (any opponent, final, played) dated before the game day."""
    if year not in _GP:
        c = wr._CTX[year]
        _GP[year] = bk.games_before(year, [int(t) for t in c.d.team_ids], c.ev, d1_only=False).min(axis=1)
    return _GP[year]


def records(runner: pr.Runner, spec_for: dict) -> dict:
    """spec_for: season -> spec (every season in ALL_SEASONS). 1b-3 records: model, last, proj, home, flat; sigma
    per forecaster per fold (training = the other counted seasons)."""
    pairs = []
    for y in wr.ALL_SEASONS:
        spec = spec_for[y]
        for t in [x for x in wr.COUNTED if x != y] + [y]:
            pairs += [(t, spec), (t, ("flat",))]
    runner.ensure_full(pairs)
    return we.run_eval(pr.Store(runner), {y: pr.cfg(spec_for[y]) for y in wr.ALL_SEASONS})


def _sub(r: dict, m: np.ndarray) -> dict:
    return {k: (v[m] if isinstance(v, np.ndarray) and len(v) == len(m) else v) for k, v in r.items()}


def _with_base(rx: dict, rb: dict, rw: dict | None = None) -> dict:
    r = dict(rx)
    if rw is not None:
        r["w"], r["w_p"] = rw["model"], rw["model_p"]
    r["base"], r["base_p"] = rb["model"], rb["model_p"]
    # evaluate.forecasters makes 'flat' the model itself when the season has no active projection; B's records
    # carry the true flat solve in every season
    r["flat"], r["flat_p"] = rb["flat"], rb["flat_p"]
    return r


def _se(c: dict) -> float:
    return max(c["se_game"], c["se_block"] if not math.isnan(c["se_block"]) else 0.0)


def compare_block(run_x: dict, run_b: dict, years, select=None, run_w: dict | None = None) -> dict:
    """X (model of run_x) against B (model of run_b), W (model of run_w) and last season, on games selected per
    season."""
    rs = []
    others = ("base", "last") + (("w",) if run_w is not None else ())
    for y in years:
        r = _with_base(run_x["recs"][y], run_b["recs"][y], run_w["recs"][y] if run_w is not None else None)
        if select is not None:
            r = _sub(r, select(y, r))
        rs.append(r)
    out = {"n": int(sum(len(r["actual"]) for r in rs))}
    if not out["n"]:
        return out
    for f in ("model",) + others + ("flat",):
        out[f] = we.summary(rs, f)
    for other in others:
        for metric in ("mae", "brier"):
            c = we.compare(rs, other, metric)
            if c.get("n"):
                out[f"vs_{other}_{metric}"] = {k: v for k, v in c.items() if k != "seasons"} | {"se": _se(c)}
    return out


def tables(run_x: dict, run_b: dict, run_w: dict | None = None) -> dict:
    C = wr.COUNTED
    cb = lambda years, sel=None: compare_block(run_x, run_b, years, sel, run_w)   # noqa: E731
    out = {"pooled": cb(C),
           "gp": [{"bin": name, **cb(C, lambda y, r, lo=lo, hi=hi: (gp(y) >= lo) & (gp(y) <= hi))}
                  for lo, hi, name in GP_BINS],
           "gp_0_3": cb(C, lambda y, r: gp(y) <= 3),
           "month": [{"month": name, **cb(C, lambda y, r, mo=mo: r["month"] == mo)} for mo, name in MONTHS],
           "season": [{"season": y, **cb([y])} for y in wr.ALL_SEASONS]}
    tx = we.totals([run_x["recs"][y] for y in C])
    tb = we.totals([run_b["recs"][y] for y in C])
    out["totals"] = {"x": tx, "base": tb}
    return out


def bar(t: dict, edge: list) -> dict:
    p = t["pooled"]
    b1m, b1b = p["vs_base_mae"], p["vs_base_brier"]
    r = {}
    r["1"] = {"d_mae": b1m["delta"], "se": b1m["se"], "se_game": b1m["se_game"], "se_block": b1m["se_block"],
              "d_brier": b1b["delta"], "pass": b1m["delta"] < -2 * b1m["se"] and b1b["delta"] < 0}
    g03 = t["gp_0_3"]["vs_last_mae"]
    nov = next(m for m in t["month"] if m["month"] == "Nov")["vs_last_mae"]
    r["2"] = {"d_mae_vs_last_0_3": g03["delta"], "se_0_3": g03["se"], "d_mae_vs_last_nov": nov["delta"],
              "se_nov": nov["se"], "pass": g03["delta"] < 0 and nov["delta"] < 0}
    worse = []
    for kind, rows in (("month", t["month"]), ("games", t["gp"])):
        for row in rows:
            c = row.get("vs_base_mae")
            if c and c["delta"] > c["se"]:
                worse.append({"bucket": f"{kind} {row.get('month', row.get('bin'))}", "d_mae": c["delta"], "se": c["se"]})
    r["3"] = {"worse_by_more_than_1se": worse, "pass": not worse}
    bx, bb = t["totals"]["x"]["bias"], t["totals"]["base"]["bias"]
    r["4"] = {"bias": bx, "base_bias": bb, "pass": abs(bx) <= abs(bb)}
    r["5"] = {"grid_edge": edge, "pass": not edge}
    r["all"] = all(r[k]["pass"] for k in "12345")
    w = p.get("vs_w_mae")
    if w:
        # Addendum 1: replaces W only if it beats W pooled by > 2 SE and passes lines 1-5 against B
        r["R"] = {"d_mae_vs_w": w["delta"], "se": w["se"], "season_wins": w["season_wins"],
                  "pass": w["delta"] < -2 * w["se"]}
        r["replaces_w"] = r["all"] and r["R"]["pass"]
    return r


# ── ADJ-0 tables (Torvik, last season), per run ───────────────────────────────────────────────────────────

def save_games(run: dict, run_dir: Path):
    run_dir.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(run_dir / "games_tuned.npz", **{
        f"{y}_{k}": v for y, r in run["recs"].items() for k, v in r.items() if isinstance(v, np.ndarray)})


def adj0_tables(run_dir: Path, torvik_dir: Path) -> dict:
    S = bk.load_all(run_dir, torvik_dir, log=lambda m: None)
    R = bk.fit_records(S)
    years = [y for y in bk.SEASONS if y in wr.COUNTED]
    return {"gp": bk.by_bins(S, R, years, "gp_all", bk.GP_BINS),
            "month": bk.by_bins(S, R, years, "month", [(m, m, n) for m, n in MONTHS]),
            "margin": bk.by_margin(S, R, years),
            "pooled": bk.by_bins(S, R, years, "gp_all", ((0, 10 ** 6, "all"),))[0],
            "season": [{"bin": y, **bk._row(*bk._pool(S, R, (y,), None))} for y in bk.SEASONS]}


# ── markdown ──────────────────────────────────────────────────────────────────────────────────────────────

def f(v, nd=3, signed=False):
    if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
        return "—"
    return f"{v:+.{nd}f}" if signed else f"{v:.{nd}f}"


def _d(c, nd=3):
    if not c:
        return "—"
    return f"{c['delta']:+.{nd}f} ± {c['se']:.{nd}f}"


def compare_md(rows, label_key, xname, bname="B") -> list[str]:
    has_w = any("vs_w_mae" in r for r in rows)
    wcols = (f"MAE W | Δ MAE {xname} − W ± SE | " if has_w else "")
    L = [f"| {label_key} | Games | MAE {xname} | MAE {bname} | {wcols}MAE last | Δ MAE {xname} − {bname} ± SE | "
         f"Δ MAE {xname} − last ± SE | Brier {xname} | Brier {bname} | Δ Brier {xname} − {bname} |",
         "|" + "---|" * (10 + 2 * has_w)]
    for r in rows:
        if not r.get("n"):
            continue
        wv = (f"{f(r['w']['mae'])} | {_d(r.get('vs_w_mae'))} | " if has_w else "")
        L.append(f"| {r.get(label_key.lower(), r.get('bin', r.get('month', r.get('season'))))} | {r['n']} | {f(r['model']['mae'])} | "
                 f"{f(r['base']['mae'])} | {wv}{f(r['last'].get('mae'))} | {_d(r.get('vs_base_mae'))} | {_d(r.get('vs_last_mae'))} | "
                 f"{f(r['model']['brier'], 4)} | {f(r['base']['brier'], 4)} | {_d(r.get('vs_base_brier'), 4)} |")
    return L


def adj0_md(t: dict) -> list[str]:
    L = ["| Bucket | Games | MAE model | MAE Torvik | MAE last | Δ model − Torvik ± SE | Brier model | Brier Torvik | Brier last |",
         "|---|---|---|---|---|---|---|---|---|"]
    for r in [t["pooled"]] + t["gp"] + t["month"] + t.get("season", []):
        if not r["n"]:
            continue
        d = r["d_abs_model_torvik"]
        se = max(d["se_game"], d["se_block"] if d["se_block"] == d["se_block"] else 0)
        L.append(f"| {r['bin']} | {r['n']} | {f(r['model']['mae'])} | {f(r['torvik']['mae'])} | {f(r['last']['mae'])} | "
                 f"{d['delta']:+.3f} ± {se:.3f} | {f(r['model']['brier'], 4)} | {f(r['torvik']['brier'], 4)} | {f(r['last']['brier'], 4)} |")
    return L


def margin_md(t: dict) -> list[str]:
    L = ["| Predicted margin | Games model | MAE model | Bias model | MAE Torvik | Bias Torvik | MAE last | Bias last |",
         "|---|---|---|---|---|---|---|---|"]
    for r in t["margin"]:
        g = lambda k, q: f(r.get(k, {}).get(q), 3, q == "bias_fav")   # noqa: E731
        L.append(f"| {r['bin']} | {r.get('model', {}).get('n', '—')} | {g('model', 'mae')} | {g('model', 'bias_fav')} | "
                 f"{g('torvik', 'mae')} | {g('torvik', 'bias_fav')} | {g('last', 'mae')} | {g('last', 'bias_fav')} |")
    return L
