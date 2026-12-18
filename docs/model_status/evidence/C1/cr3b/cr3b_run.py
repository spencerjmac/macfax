"""CR-3b: margin cap / transform for L1, nested LOSO. Read-only DB; CFBD cache only (no network).

Run from backend/ with OMP_NUM_THREADS=1:
    python ../docs/model_status/evidence/C1/cr3b/cr3b_run.py OUT_DIR
Pre-registration: docs/model_status/prereg/C1_CR3b_cap.md.

Runs the CR-2a harness unchanged up to its grid section (data, baseline chain from 2005, the batched affine solver). For each margin
treatment f (clip / log / tanh) it rebuilds the baseline chain (v0 + HFA (a) + FCS (b-held)) from 2005 on f(margin), rebuilds the
batched-solver prep (lags = that chain's finals), and predicts every game with the working model's fixed constants
(MC full-sample + gamma 1.5 recruiting term). Predictions are on the transformed-margin scale and scored against the raw margin.
"""
import copy
import json
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
EVC1 = HERE.parent
_src = (EVC1 / "cr2a" / "cr2a_run.py").read_text()
exec(compile(_src[:_src.index("# ── grids")], str(EVC1 / "cr2a" / "cr2a_run.py"), "exec"))   # noqa: S102  (CR-2a harness, as committed)
from django.db import connection  # noqa: E402

OUT_DIR = OUT
CR2A = json.loads((EVC1 / "cr2a" / "cr2a_report.json").read_text())
CR3 = json.loads((EVC1 / "cr2b3" / "cr2b3_report.json").read_text())
ZA = np.load(EVC1 / "cr2a" / "cr2a_preds.npz")
assert (ZA["margin"] == margin).all() and (ZA["season"] == season).all()
MCPK = CR2A["selection"]["MC"]["picks"]
MCF = MCPK["full"]
GAM = CR3["fit"]["rec"]["full"]["gamma"]
PH_ = phase
CNT = COUNTED
log("working model: MC", {k: MCF[k] for k in ("w", "kappa", "k", "c")}, "gamma", GAM)
allm = np.concatenate([np.abs(s.margin) for s in seasons])
log(f"max |margin| over all seasons 2005-2026 in the chain: {allm.max():.0f}; games with |margin| > 60: {int((allm > 60).sum())} of {len(allm)}")


def q(sql, params=None):
    with connection.cursor() as cur:
        cur.execute(sql, params or [])
        return cur.fetchall()


# ── recruiting z (as CR-2b-3) ────────────────────────────────────────────────────────────────
PK_OF = {e: p for p, e in q("select id, espn_id from cfb_cfbteam")}
rec = {}
for team, yr, rt in q("select team_id, year, rating from cfb_cfbrecruit where team_id is not null and rating is not null"):
    rec.setdefault(team, {}).setdefault(yr, []).append(rt)


def zscore(x):
    x = np.asarray(x, float)
    ok = ~np.isnan(x)
    z = np.zeros(len(x))
    if ok.sum() > 1 and x[ok].std() > 0:
        z[ok] = (x[ok] - x[ok].mean()) / x[ok].std()
    return z


ZREC = {}
for y in ALLY:
    tms = [PK_OF[e] for e in PREP[y].tfbs]
    xr = [np.mean([r for yy in range(y - 3, y + 1) for r in rec.get(t, {}).get(yy, [])]) if any(rec.get(t, {}).get(yy) for yy in range(y - 3, y + 1)) else np.nan for t in tms]
    ZREC[y] = zscore(xr)


def mc_mu(pp, pk):
    w = np.array(pk["w"])
    pres = ~np.isnan(pp.lags)
    den = pres.astype(float) @ w
    mix = np.where(den > 0, (np.nan_to_num(pp.lags) @ w) / np.where(den > 0, den, 1), 0.0)
    return pk["kappa"] * mix * np.where(pp.newhc, pk["c"], 1.0)


# ── per-variant rebuild ──────────────────────────────────────────────────────────────────────
TRANS = {"clip": lambda m, c: np.clip(m, -c, c),
         "log": lambda m, c: np.sign(m) * c * np.log1p(np.abs(m) / c),
         "tanh": lambda m, c: c * np.tanh(m / c)}
CAP_OFF = 1e9
PARAMS = {**L1_V0, "cap": CAP_OFF}
ORIG = {"chB": chB, "SBY": SBY, "R": R, "PREP": PREP, "cap": L1_V0["cap"]}
VAR = {}          # (fam, c) -> dict(pred, pred_mc_fold, rating_sd)


def build_variant(fam, c):
    global chB, SBY, R
    key = (fam, c)
    if key in VAR:
        return VAR[key]
    t0 = time.time()
    f = TRANS[fam]
    ss = []
    for s in seasons:
        s2 = copy.copy(s)
        s2.margin = f(s.margin, c)
        ss.append(s2)
    chB = run_chain(ss, PARAMS, **BASE_KW)
    SBY = {s.year: s for s in ss}
    R = {y: chB[y]["ratings"] for y in WARM + ALLY}
    L1_V0["cap"] = CAP_OFF
    try:
        pred = np.zeros(N)
        pred_mcf = np.zeros(N)
        sd_fin, sd_chain = {}, {}
        for y in ALLY:
            pp = Prep(SBY[y])
            mu = mc_mu(pp, MCF) + GAM * ZREC[y]
            pr, beta = pp.solve(pp.penalties(MCF["k"], 0.0), mu[:, None], final=True)
            pred[SL[y]] = pr[:, 0]
            pk = MCPK[str(y)]
            pred_mcf[SL[y]] = pp.solve(pp.penalties(pk["k"], 0.0), mc_mu(pp, pk)[:, None])[:, 0]
            sd_fin[y] = float(pp.finals(beta)[pp.fbs, 0].std())
            sd_chain[y] = float(np.std([chB[y]["ratings"][t] for t in pp.tfbs]))
            if key == ("clip", 100.0) and y == 2014:
                pass
    finally:
        L1_V0["cap"] = ORIG["cap"]
        chB, SBY, R = ORIG["chB"], ORIG["SBY"], ORIG["R"]
    VAR[key] = {"pred": pred, "pred_mcf": pred_mcf, "sd_fin": sd_fin, "sd_chain": sd_chain}
    log(f"variant {fam} c={c}: built in {time.time() - t0:.0f}s; pooled counted FBS-v-FBS MAE {np.mean(np.abs(margin - pred)[cm & fb]):.4f}")
    return VAR[key]


cm = np.isin(season, CNT)
B0 = build_variant("clip", 100.0)
# replication checks
e_i = float(np.abs(B0["pred_mcf"] - ZA["pred_MC"]).max())
log(f"baseline (cap 100, per-fold MC picks, gamma 0) vs CR-2a pred_MC: max {e_i:.1e}")
assert e_i < 1e-4
# (ii) the harness equivalence (batched vs run_chain at v0 constants, gamma 0, baseline lags) was asserted in the CR-2a head (1e-6)
# the baseline clip(100) must equal the unclipped margin
assert allm.max() < 100

# ── families and grids ───────────────────────────────────────────────────────────────────────
CAPS = [28.0, 35.0, 42.0, 50.0, 60.0]
GRID = {"log": [7.0, 10.0, 14.0, 21.0, 28.0, 42.0, 70.0], "tanh": [14.0, 21.0, 28.0, 35.0, 42.0, 56.0, 70.0, 100.0], "cap": list(CAPS)}
WIDEN = {"log": ([3.5, 5.0], [100.0, 140.0]), "tanh": ([7.0, 10.0], [140.0, 200.0])}
FAMF = {"log": "log", "tanh": "tanh", "cap": "clip"}
fbm = fb & cm


def pooled_mae(fam, c, seasons_):
    p = build_variant(FAMF[fam], c)["pred"]
    m = np.isin(season, seasons_) & fb
    return float(np.mean(np.abs(margin[m] - p[m])))


def fit_family(fam, grid):
    out = {"grid": list(grid), "loso": {}, "full": None}
    for y in CNT + [2020, 2026]:
        fit = [t for t in CNT if t != y]
        o = [pooled_mae(fam, c, fit) for c in grid]
        out["loso"][y] = {"c": grid[int(np.argmin(o))], "obj": float(min(o)), "fit": fit}
    o = [pooled_mae(fam, c, CNT) for c in grid]
    out["full"] = {"c": grid[int(np.argmin(o))], "obj": float(min(o)), "curve": dict(zip(map(str, grid), o))}
    picks = [d["c"] for d in out["loso"].values()] + [out["full"]["c"]]
    out["edge"] = [x for x in picks if x in (grid[0], grid[-1])]
    return out


FIT = {}
for fam in ("log", "tanh", "cap"):
    grid = list(GRID[fam])
    fit = fit_family(fam, grid)
    fit["widened"] = []
    for _ in range(2):
        if not fit["edge"] or fam == "cap":
            break
        lo, hi = WIDEN[fam]
        add = (lo if grid[0] in fit["edge"] and "low" not in fit["widened"] else []) + (hi if grid[-1] in fit["edge"] and "high" not in fit["widened"] else [])
        fit["widened"] += (["low"] if grid[0] in fit["edge"] and any(a in lo for a in add) else []) + (["high"] if grid[-1] in fit["edge"] and any(a in hi for a in add) else [])
        if not add:
            break
        grid = sorted(set(grid) | set(add))
        w = fit["widened"]
        fit = fit_family(fam, grid)
        fit["widened"] = w
    fit["interior"] = (not fit["edge"]) if fam != "cap" else (not fit["edge"])
    FIT[fam] = fit
    log(fam, "full", fit["full"]["c"], "loso", {y: d["c"] for y, d in fit["loso"].items()}, "edge", fit["edge"], "widened", fit["widened"])

# ── assembled held-out predictions per candidate ─────────────────────────────────────────────
PRED = {"base": B0["pred"]}
CONST = {"base": {y: None for y in ALLY}}          # per held-out season: the (family, c) used
for c in CAPS:
    PRED[f"cap{int(c)}"] = build_variant("clip", c)["pred"]
    CONST[f"cap{int(c)}"] = {y: ("clip", c) for y in ALLY}
for fam in ("log", "tanh", "cap"):
    nm = "capfam" if fam == "cap" else fam
    p = np.full(N, np.nan)
    ch = {}
    for y in ALLY:
        cy = FIT[fam]["loso"][y]["c"] if y in FIT[fam]["loso"] else FIT[fam]["full"]["c"]
        ch[y] = (FAMF[fam], cy)
        p[SL[y]] = build_variant(FAMF[fam], cy)["pred"][SL[y]]
    PRED[nm] = p
    CONST[nm] = ch
CONST["base"] = {y: ("clip", 100.0) for y in ALLY}
NAMES = ["base", "cap60", "cap50", "cap42", "cap35", "cap28", "log", "tanh", "capfam"]
CANDS = ["cap60", "cap50", "cap42", "cap35", "cap28", "log", "tanh"]
SIG = {}


def fit_seasons(y):
    return [t for t in CNT if t != y]


def sigma(nm):
    if nm in SIG:
        return SIG[nm]
    sg = np.full(N, np.nan)
    for y in ALLY:
        fam, c = CONST[nm][y]
        pr = build_variant(fam, c)["pred"]
        res_fb, res_o = [], []
        for t in fit_seasons(y):
            e = margin[SL[t]] - pr[SL[t]]
            res_fb.append(e[fb[SL[t]]])
            res_o.append(e[~fb[SL[t]]])
        s_fb, s_o = np.std(np.concatenate(res_fb)), np.std(np.concatenate(res_o))
        sg[SL[y]] = np.where(fb[SL[y]], s_fb, s_o)
    SIG[nm] = sg
    return sg


def prob(nm):
    return win_prob(PRED[nm], sigma(nm))


def met(mask, k):
    ok = mask & ~np.isnan(PRED[k])
    if ok.sum() == 0:
        return None
    e = margin[ok] - PRED[k][ok]
    pr = np.clip(prob(k)[ok], 1e-6, 1 - 1e-6)
    return {"n": int(ok.sum()), "mae": float(np.mean(np.abs(e))), "bias": float(np.mean(-e)), "brier": float(np.mean((pr - won[ok]) ** 2))}


def paired(mask, a, b="base"):
    ok = mask & ~np.isnan(PRED[a]) & ~np.isnan(PRED[b])
    n = int(ok.sum())
    if n < 3:
        return None
    d = np.abs(margin[ok] - PRED[a][ok]) - np.abs(margin[ok] - PRED[b][ok])
    db = (prob(a)[ok] - won[ok]) ** 2 - (prob(b)[ok] - won[ok]) ** 2
    return {"n": n, "d_mae": float(d.mean()), "se": float(d.std(ddof=1) / np.sqrt(n)), "d_brier": float(db.mean()), "se_brier": float(db.std(ddof=1) / np.sqrt(n))}


def block(mask, a, seasons_, b="base"):
    ds = [float(np.mean(np.abs(margin[mask & (season == y)] - PRED[a][mask & (season == y)]) - np.abs(margin[mask & (season == y)] - PRED[b][mask & (season == y)])))
          for y in seasons_ if (mask & (season == y)).sum()]
    return {"mean": float(np.mean(ds)), "se": float(np.std(ds, ddof=1) / np.sqrt(len(ds))), "better": int(sum(d < 0 for d in ds)), "seasons": len(ds)}


PHN = ["wk0-2", "wk3-5", "wk6-9", "wk10+", "ccg", "bowl", "cfp"]
CT = np.isin(season, CNT)
RES = {"requests": cfbd.requests_made, "max_abs_margin": float(allm.max()), "replication_pred_MC_max": e_i,
       "working_model": {"mc": {k: MCF[k] for k in ("w", "kappa", "k", "c")}, "gamma": GAM},
       "fit": {fam: {k: ({str(a): b for a, b in v.items()} if k == "loso" else v) for k, v in d.items()} for fam, d in FIT.items()},
       "const": {nm: {str(y): list(v) if v else None for y, v in CONST[nm].items()} for nm in NAMES}}
# metrics tables
for tag, mk in (("fb", fb), ("fcs", ~fb)):
    RES[f"pooled_{tag}"] = {k: met(CT & mk, k) for k in NAMES}
    RES[f"phase_{tag}"] = {p: {k: met(CT & mk & (PH_ == p), k) for k in NAMES} for p in PHN}
    RES[f"season_{tag}"] = {str(y): {k: met((season == y) & mk, k) for k in NAMES} for y in ALLY}
    RES[f"paired_pooled_{tag}"] = {k: paired(CT & mk, k) for k in NAMES[1:]}
    RES[f"paired_phase_{tag}"] = {k: {p: paired(CT & mk & (PH_ == p), k) for p in PHN} for k in NAMES[1:]}
    RES[f"paired_season_{tag}"] = {k: {str(y): paired((season == y) & mk, k) for y in ALLY} for k in NAMES[1:]}
RES["block_fb"] = {k: block(CT & fb, k, CNT) for k in NAMES[1:]}
RES["block_fcs"] = {k: block(CT & ~fb, k, CNT) for k in NAMES[1:]}
RES["season_2026_phase"] = {k: {p: paired(m26 & fb & (PH_ == p), k) for p in PHN[:5]} for k in NAMES[1:]}
# pass rule
rule = {}
for k in CANDS:
    pw = paired(CT & fb, k)
    ph = {p: paired(CT & fb & (PH_ == p), k) for p in PHN}
    worse = [p for p, x in ph.items() if x and x["n"] >= 30 and x["d_mae"] > x["se"]]
    t = ph["wk0-2"]
    c26 = paired(m26 & fb, k)
    fam = {"log": "log", "tanh": "tanh"}.get(k)
    interior = (FIT[fam]["interior"] if fam else None)
    r = {"pooled": pw, "block": block(CT & fb, k, CNT), "pooled_gt_2se": bool(pw["d_mae"] < -2 * pw["se"]),
         "target_gt_2se": bool(t["d_mae"] < -2 * t["se"]), "phases_worse_1se": worse,
         "target_clause": bool(t["d_mae"] < -2 * t["se"] and not worse), "interior": interior, "c2026": c26, "c2026_ok": bool(c26["d_mae"] <= c26["se"])}
    r["pass"] = bool((r["pooled_gt_2se"] or r["target_clause"]) and (interior is None or interior) and r["c2026_ok"])
    rule[k] = r
RES["rule"] = rule
# descriptive
desc = {}
mk = CT & fb
for k in NAMES:
    p, m = PRED[k][mk], margin[mk]
    slope = float(np.cov(p, m)[0, 1] / np.var(p, ddof=1))
    bands = {}
    for lab, lo, hi in (("<=14", 0, 14), ("14-28", 14, 28), (">28", 28, 999)):
        bm = (np.abs(m) > lo) & (np.abs(m) <= hi) if lo else (np.abs(m) <= hi)
        bands[lab] = {"n": int(bm.sum()), "mae": float(np.mean(np.abs(m[bm] - p[bm]))), "bias_signed_toward_winner": float(np.mean((p[bm] - m[bm]) * np.sign(m[bm])))}
    fam, c = CONST[k][2025]
    v = build_variant(fam, c)
    desc[k] = {"calib_slope": slope, "bands": bands, "sd_final_rating_2025": v["sd_fin"][2025], "sd_final_rating_mean": float(np.mean([v["sd_fin"][y] for y in CNT])),
               "sd_chain_final_mean": float(np.mean([v["sd_chain"][y] for y in CNT])), "pred_sd": float(np.std(p))}
RES["desc"] = desc
# descriptive (one in-sample constant, not a candidate): the baseline's predictions scaled by a single factor
sg = np.round(np.arange(0.88, 1.0501, 0.01), 2)
sc = [float(np.mean(np.abs(margin[mk] - s_ * PRED["base"][mk]))) for s_ in sg]
s_best = float(sg[int(np.argmin(sc))])
pr_s = s_best * PRED["base"]
d_s = np.abs(margin[mk] - pr_s[mk]) - np.abs(margin[mk] - PRED["base"][mk])
RES["desc_scale"] = {"grid": [float(sg[0]), float(sg[-1])], "best": s_best, "mae": float(min(sc)), "mae_at_1": sc[int(np.flatnonzero(sg == 1.0)[0])] if (sg == 1.0).any() else None,
                     "d_mae": float(d_s.mean()), "se": float(d_s.std(ddof=1) / np.sqrt(len(d_s))), "curve": dict(zip(map(str, sg), sc))}
RES["curves"] = {f"{fam}@{c}": {"mae_counted_fb": pooled_mae(fam2, c, CNT)} for fam, fam2 in (("log", "log"), ("tanh", "tanh"), ("cap", "cap")) for c in FIT[fam]["grid"]}
RES["varlist"] = [f"{a}@{b}" for a, b in VAR]
json.dump(RES, open(OUT_DIR / "cr3b_report.json", "w"), indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
np.savez_compressed(OUT_DIR / "cr3b_preds.npz", season=season, phase=PH_, week=week, fbs_both=fb, margin=margin,
                    **{f"pred_{k}": PRED[k].astype(np.float32) for k in NAMES})
log("rule", {k: (r["pooled"]["d_mae"], r["pooled"]["se"], r["pass"]) for k, r in rule.items()}, "| requests", cfbd.requests_made)
