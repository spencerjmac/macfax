"""CR-2b-2: roster information on top of the MC preseason prior. Read-only DB; CFBD cache only (no network).

Run from backend/ with OMP_NUM_THREADS=1:
    python ../docs/model_status/evidence/C1/cr2b2/cr2b2_run.py OUT_DIR
Pre-registration: docs/model_status/prereg/C1_CR2b2_roster.md.

Reuses the CR-2a harness verbatim: the part of evidence/C1/cr2a/cr2a_run.py before its grid section (data, baseline chain from
2005, head coaches, the batched affine solver `Prep`, its equivalence check) is executed here unchanged. MC's per-fold constants come
from evidence/C1/cr2a/cr2a_report.json; features from evidence/C1/cr2b/roster_features.csv.

With HFA and FCS level held, every as-of prediction is affine in the FBS prior mean, and each variant's prior mean is affine in its
coefficients theta, so for a fade k: pred = c + M theta. theta is fit by least absolute deviations (HiGHS LP) within box bounds.
"""
import csv
import json
import sys
import time
from pathlib import Path

import numpy as np
from scipy import sparse
from scipy.optimize import linprog

HERE = Path(__file__).resolve().parent
EVC1 = HERE.parent
_src = (EVC1 / "cr2a" / "cr2a_run.py").read_text()
exec(compile(_src[:_src.index("# ── grids")], str(EVC1 / "cr2a" / "cr2a_run.py"), "exec"))   # noqa: S102  (CR-2a harness, as committed)
T1 = time.time()
OUT_DIR = OUT                                   # the harness's output directory (argv[1]); OUT is reused below for the report

CR2A = json.loads((EVC1 / "cr2a" / "cr2a_report.json").read_text())
ZA = np.load(EVC1 / "cr2a" / "cr2a_preds.npz")
assert (ZA["margin"] == margin).all() and (ZA["season"] == season).all()
PH_ = phase
WIN = [2017, 2018, 2019, 2021, 2022, 2023, 2024, 2025]
WIN_D = [2021, 2022, 2023, 2024, 2025]
EVAL = sorted(set(WIN) | {2020, 2026})
KK0 = [1, 1.5, 2, 3, 4, 6, 8, 12]
KEX = ([0.5, 0.75], [16, 24, 32])
W4 = np.array(CR2A["selection"]["MC"]["picks"]["full"]["w"])

# ── features ──────────────────────────────────────────────────────────────────────────────────
FEAT = {}
with open(EVC1 / "cr2b" / "roster_features.csv") as fh:
    for r in csv.DictReader(fh):
        FEAT[(int(r["season"]), int(r["team_espn_id"]))] = r


def fnum(r, k):
    v = r.get(k, "") if r else ""
    return float(v) if v not in ("", None) else np.nan


def mean_of(r, keys):
    v = [fnum(r, k) for k in keys]
    v = [x for x in v if not np.isnan(x)]
    return float(np.mean(v)) if len(v) == len(keys) else np.nan


OFF = ["pass_yds", "rush_yds", "rec_yds"]
DEF = ["tackles", "tfl_sacks", "pbu_int"]
FNAMES = ["ret_off", "ret_def", "ret_all", "qb", "tal", "rec", "tin_off", "tin_def", "tin_all", "tout_off", "tout_def", "tout_all"]
MISSING = {}


def season_features(y, teams):
    raw = {}
    for t in teams:
        r = FEAT.get((y, t))
        raw[t] = {"ret_off": mean_of(r, [f"ret_{c}" for c in OFF]), "ret_def": mean_of(r, [f"ret_{c}" for c in DEF]),
                  "ret_all": mean_of(r, [f"ret_{c}" for c in OFF + DEF]), "qb": fnum(r, "ret_qb"),
                  "tal": fnum(r, "talent"), "rec": fnum(r, "rec_avg4"),
                  "tin_off": mean_of(r, [f"tin_{c}_share" for c in OFF]), "tin_def": mean_of(r, [f"tin_{c}_share" for c in DEF]),
                  "tin_all": mean_of(r, [f"tin_{c}_share" for c in OFF + DEF]),
                  "tout_off": mean_of(r, [f"tout_{c}_share" for c in OFF]), "tout_def": mean_of(r, [f"tout_{c}_share" for c in DEF]),
                  "tout_all": mean_of(r, [f"tout_{c}_share" for c in OFF + DEF])}
    F = np.array([[raw[t][f] for f in FNAMES] for t in teams])
    miss = {}
    for j, f in enumerate(FNAMES):
        col = F[:, j]
        bad = np.isnan(col)
        miss[f] = int(bad.sum())
        if bad.all():
            continue
        col[bad] = np.nanmean(col)
    for f in ("tal", "rec"):
        j = FNAMES.index(f)
        F[:, j] = (F[:, j] - F[:, j].mean()) / F[:, j].std()
    MISSING[str(y)] = {**miss, "not_in_csv": int(sum((y, t) not in FEAT for t in teams))}
    return {f: F[:, j] for j, f in enumerate(FNAMES)}


FE = {y: season_features(y, PREP[y].tfbs) for y in EVAL}

# ── MC prior per fold ────────────────────────────────────────────────────────────────────────


def mc_mu(y, pk):
    pp = PREP[y]
    w = np.array(pk["w"])
    pres = ~np.isnan(pp.lags)
    den = pres.astype(float) @ w
    mix = np.where(den > 0, (np.nan_to_num(pp.lags) @ w) / np.where(den > 0, den, 1), 0.0)
    return pk["kappa"] * mix * np.where(pp.newhc, pk["c"], 1.0)


MCPK = CR2A["selection"]["MC"]["picks"]
# equivalence: MC reproduced
eqmc = 0.0
for y in EVAL:
    pk = MCPK[str(y)]
    pp = PREP[y]
    p = pp.solve(pp.penalties(pk["k"], 0.0), mc_mu(y, pk)[:, None])[:, 0]
    eqmc = max(eqmc, float(np.abs(p - ZA["pred_MC"][SL[y]]).max()))
log(f"MC reproduction vs CR-2a pred_MC: max {eqmc:.1e}")
assert eqmc < 1e-4                      # CR-2a stored float32

# ── affine maps per (season, k) ──────────────────────────────────────────────────────────────
AFF = {}


def aff(y, k):
    if (y, k) not in AFF:
        pp = PREP[y]
        AFF[(y, k)] = pp.affine(pp.penalties(k, 0.0))
    return AFF[(y, k)]


# ── variants ─────────────────────────────────────────────────────────────────────────────────
SCALE = {"A": ["ret_all"], "A-s": ["ret_off", "ret_def"], "B": ["ret_all", "qb"], "B-s": ["ret_off", "ret_def", "qb"],
         "C": ["ret_all", "qb"], "C-s": ["ret_off", "ret_def", "qb"],
         "D": ["ret_all", "qb", "tin_all", "tout_all"], "D-s": ["ret_off", "ret_def", "qb", "tin_off", "tin_def", "tout_off", "tout_def"]}
LEVEL = {"A": [], "A-s": [], "B": [], "B-s": [], "C": ["tal", "rec"], "C-s": ["tal", "rec"], "D": ["tal", "rec"], "D-s": ["tal", "rec"]}
ORDER = ["A", "A-s", "B", "B-s", "C", "C-s"]
DVARS = ["D", "D-s"]


def coef_names(v, drop=()):
    return ["a"] + [f"b:{f}" for f in SCALE[v] if f not in drop] + [f"d:{f}" for f in LEVEL[v] if f not in drop]


def design(y, v, pk, drop=()):
    """(m, B): mu' = m + B theta for season y's FBS teams; columns follow coef_names."""
    mu = mc_mu(y, pk)
    m = float(mu.mean())
    D = mu - m
    cols = [D] + [D * FE[y][f] for f in SCALE[v] if f not in drop] + [FE[y][f] for f in LEVEL[v] if f not in drop]
    return m, np.stack(cols, axis=1)


def bounds_for(names, widen):
    out = []
    for n in names:
        lo, hi = (-2.0, 4.0) if n == "a" else (-20.0, 20.0) if n.startswith("d:") else (-4.0, 4.0)
        if (n, "lo") in widen:
            lo *= 2
        if (n, "hi") in widen:
            hi *= 2
        out.append((lo, hi))
    return out


def lad(M, r, bnds):
    """min sum |r - M theta| s.t. bounds. Returns theta, objective."""
    n, q = M.shape
    c = np.concatenate([np.zeros(q), np.ones(2 * n)])
    A = sparse.hstack([sparse.csr_matrix(M), sparse.identity(n), -sparse.identity(n)], format="csr")
    res = linprog(c, A_eq=A, b_eq=r, bounds=list(bnds) + [(0, None)] * (2 * n), method="highs")
    assert res.status == 0, res.message
    return res.x[:q], float(res.fun)


def system(y, v, k, pk, drop=(), fbs_only=True):
    P0, S = aff(y, k)
    m, B = design(y, v, pk, drop)
    rows = fb[SL[y]] if fbs_only else np.ones(len(SL[y]), bool)
    c = P0 + S @ np.full(S.shape[1], m)
    return c[rows], (S @ B)[rows], margin[SL[y]][rows]


def fit(v, train, pk, kgrid, widen, drop=()):
    """best (k, theta, obj) over kgrid on train seasons."""
    names = coef_names(v, drop)
    bnds = bounds_for(names, widen)
    best = None
    for k in kgrid:
        cs, Ms, rs = zip(*(system(t, v, k, pk, drop) for t in train))
        c, M, r = np.concatenate(cs), np.concatenate(Ms), np.concatenate(rs)
        th, obj = lad(M, r - c, bnds)
        obj /= len(r)
        if best is None or obj < best[2] - 1e-12:
            best = (k, th, obj)
    return best


def at_bound(th, bnds):
    out = []
    for x, (lo, hi), i in zip(th, bnds, range(len(th))):
        if abs(x - lo) < 1e-6:
            out.append((i, "lo"))
        if abs(x - hi) < 1e-6:
            out.append((i, "hi"))
    return out


def select(v, win, evals):
    """nested picks for held-out seasons `evals` (train = win minus that season) + full sample; widening once."""
    kgrid, widen = list(KK0), set()
    names = coef_names(v)
    for _ in range(3):
        picks = {}
        for y in evals + ["full"]:
            train = [t for t in win if t != y]
            pk = MCPK["full" if y == "full" else str(y)]
            k, th, obj = fit(v, train, pk, kgrid, widen)
            picks[str(y)] = {"k": k, "theta": th.tolist(), "obj": obj}
        grew = False
        ks = [p["k"] for p in picks.values()]
        if min(ks) == min(kgrid) and min(kgrid) == min(KK0):
            kgrid = sorted(set(kgrid) | set(KEX[0])); grew = True
        if max(ks) == max(kgrid) and max(kgrid) == max(KK0):
            kgrid = sorted(set(kgrid) | set(KEX[1])); grew = True
        bnds = bounds_for(names, widen)
        for p in picks.values():
            for i, side in at_bound(p["theta"], bnds):
                if (names[i], side) not in widen:
                    widen.add((names[i], side)); grew = True
        if not grew:
            break
    bnds = bounds_for(names, widen)
    edge = []
    for y, p in picks.items():
        if p["k"] in (min(kgrid), max(kgrid)):
            edge.append((y, "k", p["k"]))
        for i, side in at_bound(p["theta"], bnds):
            edge.append((y, names[i], side))
    return {"names": names, "picks": picks, "kgrid": kgrid, "widened": sorted(f"{a}-{b}" for a, b in widen),
            "bounds": bnds, "edge": edge, "interior": not edge}


def predict(v, y, pk, k, th, drop=()):
    P0, S = aff(y, k)
    m, B = design(y, v, pk, drop)
    return P0 + S @ (m + B @ np.asarray(th))


# equivalence: theta = (1, 0, ...) at MC's k reproduces MC
eqv = 0.0
for v in ORDER + DVARS:
    for y in (2018, 2023):
        pk = MCPK[str(y)]
        th = np.zeros(len(coef_names(v)))
        th[0] = 1.0
        eqv = max(eqv, float(np.abs(predict(v, y, pk, pk["k"], th) - ZA["pred_MC"][SL[y]]).max()))
log(f"variant at theta=(1,0..) vs MC: max {eqv:.1e}")
assert eqv < 1e-4


def run_set(variants, win, tag):
    sel, pred = {}, {}
    evals = [y for y in EVAL if y in win or y in ((2026,) if variants[0] in DVARS else (2020, 2026))]
    for v in variants:
        s = select(v, win, evals)
        p = np.full(N, np.nan)
        for y in evals:
            pk = MCPK[str(y)]
            pi = s["picks"][str(y)]
            p[SL[y]] = predict(v, y, pk, pi["k"], pi["theta"])
        sel[v], pred[v] = s, p
        log(tag, v, "full k", s["picks"]["full"]["k"], "theta", np.round(s["picks"]["full"]["theta"], 3).tolist(), "interior", s["interior"],
            "widened", s["widened"])
    return sel, pred


SEL, PRV = run_set(ORDER, WIN, "main")
SELD, PRD = run_set(DVARS, WIN_D, "D")
WIN_X = [y for y in WIN if y != 2021]
SELX, PRX = run_set(ORDER, WIN_X, "ex2021")
WIN_DX = [y for y in WIN_D if y != 2021]
SELDX, PRDX = run_set(DVARS, WIN_DX, "D ex2021")

# ── metrics ──────────────────────────────────────────────────────────────────────────────────
PRED = {"MC": ZA["pred_MC"].astype(float), "base": ZA["pred_base"].astype(float), "oracle": ZA["pred_oracle"].astype(float),
        "line": -spread}
for v in ORDER:
    PRED[v] = PRV[v]
    PRED[f"{v}|x21"] = PRX[v]
for v in DVARS:
    PRED[v] = PRD[v]
    PRED[f"{v}|x21"] = PRDX[v]
SIG = {}


def sigma(k, win):
    key = (k, tuple(win))
    if key not in SIG:
        sg = np.full(N, np.nan)
        for y in EVAL:
            tr = [t for t in win if t != y]
            tm = np.isin(season, tr) & ~np.isnan(PRED[k])
            if not tm.any():
                continue
            sg[SL[y]] = np.where(fb[SL[y]], np.std(margin[tm & fb] - PRED[k][tm & fb]), np.std(margin[tm & ~fb] - PRED[k][tm & ~fb]))
        SIG[key] = sg
    return SIG[key]


def winof(k):
    base = k.split("|")[0]
    if base in DVARS:
        return WIN_DX if k.endswith("|x21") else WIN_D
    return WIN_X if k.endswith("|x21") else WIN


def prob(k):
    return win_prob(PRED[k], sigma(k, winof(k)))


def met(mask, k):
    ok = mask & ~np.isnan(PRED[k])
    if ok.sum() == 0:
        return None
    e = margin[ok] - PRED[k][ok]
    out = {"n": int(ok.sum()), "mae": float(np.mean(np.abs(e))), "bias": float(np.mean(-e))}
    if k != "line":
        pr = np.clip(prob(k)[ok], 1e-6, 1 - 1e-6)
        out["brier"] = float(np.mean((pr - won[ok]) ** 2))
    return out


def paired(mask, a, b):
    ok = mask & ~np.isnan(PRED[a]) & ~np.isnan(PRED[b])
    n = int(ok.sum())
    if n < 3:
        return None
    d = np.abs(margin[ok] - PRED[a][ok]) - np.abs(margin[ok] - PRED[b][ok])
    out = {"n": n, "d_mae": float(d.mean()), "se": float(d.std(ddof=1) / np.sqrt(n))}
    if a != "line" and b != "line":
        db = (prob(a)[ok] - won[ok]) ** 2 - (prob(b)[ok] - won[ok]) ** 2
        out["d_brier"], out["se_brier"] = float(db.mean()), float(db.std(ddof=1) / np.sqrt(n))
    return out


def block(mask, a, b, win):
    ds = [float(np.mean(np.abs(margin[mask & (season == y)] - PRED[a][mask & (season == y)])
                        - np.abs(margin[mask & (season == y)] - PRED[b][mask & (season == y)]))) for y in win if (mask & (season == y)).sum()]
    return {"mean": float(np.mean(ds)), "se": float(np.std(ds, ddof=1) / np.sqrt(len(ds))), "better": int(sum(d < 0 for d in ds)), "seasons": len(ds)}


def rule(v, win, sel):
    wm = np.isin(season, win) & fb
    pw = paired(wm, v, "MC")
    ph = {p: paired(wm & (PH_ == p), v, "MC") for p in PH}
    worse = [p for p, x in ph.items() if x and x["n"] >= 30 and x["d_mae"] > x["se"]]
    pooled_ok = pw["d_mae"] < -2 * pw["se"]
    w02 = ph["wk0-2"]
    w02_ok = w02["d_mae"] < -2 * w02["se"] and not worse
    c26 = paired(m26 & fb, v, "MC")
    return {"pooled": pw, "block": block(wm, v, "MC", win), "phase": ph, "phases_worse_1se": worse, "pooled_gt_2se": bool(pooled_ok),
            "wk02_clause": bool(w02_ok), "interior": sel[v.split("|")[0]]["interior"], "c2026": c26, "c2026_ok": bool(c26["d_mae"] <= c26["se"]),
            "pass": bool((pooled_ok or w02_ok) and sel[v.split("|")[0]]["interior"] and c26["d_mae"] <= c26["se"]),
            "season": {str(y): paired((season == y) & fb, v, "MC") for y in EVAL}}


OUT = {"requests": cfbd.requests_made, "mc_reproduction": eqmc, "theta_identity": eqv, "missing": MISSING,
       "n2026": {"fb": int((m26 & fb).sum()), "last": str(max(g["start_date"] for g in g26).date())}}
OUT["rule"] = {v: rule(v, WIN, SEL) for v in ORDER}
OUT["rule_x21"] = {v: rule(f"{v}|x21", WIN_X, SELX) for v in ORDER}
OUT["rule_D"] = {v: rule(v, WIN_D, SELD) for v in DVARS}
OUT["rule_D_x21"] = {v: rule(f"{v}|x21", WIN_DX, SELDX) for v in DVARS}
# D vs the A-C variants on 2021-2025
passing = [v for v in ORDER if OUT["rule"][v]["pass"]]
cand = None
if passing:
    best = min(passing, key=lambda v: met(np.isin(season, WIN) & fb, v)["mae"])
    cand = best
    for v in ORDER:
        if v in passing and v != best:
            d = paired(np.isin(season, WIN) & fb, v, best)
            if abs(d["d_mae"]) <= d["se"]:
                cand = v
                break
        if v == best:
            break
ref = cand or "MC"
dm = np.isin(season, WIN_D) & fb
OUT["D_vs_ref"] = {"ref": ref, **{v: paired(dm, v, ref) for v in DVARS}}
dcand = [v for v in DVARS if OUT["rule_D"][v]["pass"] and OUT["D_vs_ref"][v]["d_mae"] < -OUT["D_vs_ref"][v]["se"]]
if len(dcand) == 2:
    d = paired(dm, "D-s", "D")
    dcand = ["D"] if abs(d["d_mae"]) <= d["se"] else [min(dcand, key=lambda v: met(dm, v)["mae"])]
if dcand:
    cand = dcand[0]
OUT["passing"] = passing
OUT["passing_D"] = [v for v in DVARS if OUT["rule_D"][v]["pass"]]
OUT["candidate"] = cand
OUT["selection"] = {**SEL, **SELD}
OUT["selection_x21"] = {**{v: s for v, s in SELX.items()}, **{v: s for v, s in SELDX.items()}}
KS = ["base", "oracle", "MC"] + ORDER + DVARS + ["line"]
for nm, mk in (("fb", fb), ("fcs", ~fb)):
    for wn, win in (("win", WIN), ("winD", WIN_D), ("win_x21", WIN_X)):
        wm = np.isin(season, win) & mk
        OUT[f"pooled_{nm}_{wn}"] = {k: met(wm, k) for k in KS}
        OUT[f"phase_{nm}_{wn}"] = {p: {k: met(wm & (PH_ == p), k) for k in KS} for p in PH}
    OUT[f"season_{nm}"] = {str(y): {k: met((season == y) & mk, k) for k in KS} for y in EVAL}
OUT["fcs_paired"] = {v: paired(np.isin(season, WIN_D if v in DVARS else WIN) & ~fb, v, "MC") for v in ORDER + DVARS}
OUT["c2026"] = {nm: {k: met(m26 & mk, k) for k in KS} for nm, mk in (("fb", fb), ("fcs", ~fb))}
OUT["c2026_phase"] = {v: {p: paired(m26 & fb & (PH_ == p), v, "MC") for p in PH[:5]} for v in ORDER + DVARS}
# bias weeks 0-5
OUT["bias_by_week"] = {k: {str(wk): float(np.mean(PRED[k][np.isin(season, WIN) & fb & (week == wk)] - margin[np.isin(season, WIN) & fb & (week == wk)]))
                           for wk in range(0, 6) if (np.isin(season, WIN) & fb & (week == wk)).any()} for k in ["base", "oracle", "MC"] + ORDER + DVARS}


def mae(mask, k):
    return float(np.mean(np.abs(margin[mask] - PRED[k][mask])))


def gaps(win, ks):
    out = {}
    for ph in (None, "wk0-2"):
        mk = np.isin(season, win) & fb & ((PH_ == ph) if ph else True)
        b, o, mc = mae(mk, "base"), mae(mk, "oracle"), mae(mk, "MC")
        out[ph or "pooled"] = {k: {"total": (b - mae(mk, k)) / (b - o), "over_MC": (mc - mae(mk, k)) / (b - o)} for k in ks}
    return out


OUT["gap"] = gaps(WIN, ["MC"] + ORDER)
OUT["gap_D"] = gaps(WIN_D, ["MC"] + ORDER + DVARS)
hl = ~np.isnan(spread)
OUT["gap_line"] = {k: paired(np.isin(season, WIN) & fb & hl, k, "line") for k in ["MC"] + ORDER}

# ── feature attribution: leave-one-feature-out, full sample (in-sample) ──────────────────────
LOFO = {}
for v, win, feats in (("C-s", WIN, ["ret_off", "ret_def", "qb", "tal", "rec"]), ("D-s", WIN_D, ["ret_off", "ret_def", "qb", "tal", "rec", "tin_off", "tin_def", "tout_off", "tout_def"])):
    sel = SEL.get(v) or SELD[v]
    k = sel["picks"]["full"]["k"]
    pk = MCPK["full"]
    widen = {(n, s) for n, s in (w.rsplit("-", 1) for w in sel["widened"])}
    full = fit(v, win, pk, [k], widen)[2]
    LOFO[v] = {"k": k, "full_obj": full, "mc_obj": float(np.mean(np.abs(margin[np.isin(season, win) & fb] - PRED["MC"][np.isin(season, win) & fb]))),
               "drop": {f: fit(v, win, pk, [k], widen, drop=(f,))[2] - full for f in feats}}
OUT["lofo"] = LOFO

# ── era check ────────────────────────────────────────────────────────────────────────────────
ERA = {}
rng = np.random.default_rng(20261217)
for v, eras in (("C-s", {"2017-2019": [2017, 2018, 2019], "2021-2025": WIN_D, "2017-2025": WIN}), ("D-s", {"2021-2023": [2021, 2022, 2023], "2024-2025": [2024, 2025]})):
    sel = SEL.get(v) or SELD[v]
    k = sel["picks"]["full"]["k"]
    pk = MCPK["full"]
    names = coef_names(v)
    bnds = bounds_for(names, {(n, s) for n, s in (w.rsplit("-", 1) for w in sel["widened"])})
    res = {}
    syst = {}
    for nm, yrs in eras.items():
        cs, Ms, rs = zip(*(system(t, v, k, pk) for t in yrs))
        c, M, r = np.concatenate(cs), np.concatenate(Ms), np.concatenate(rs)
        syst[nm] = (c, M, r)
        th, obj = lad(M, r - c, bnds)
        boots = []
        for _ in range(200):
            ix = rng.integers(0, len(r), len(r))
            boots.append(lad(M[ix], (r - c)[ix], bnds)[0])
        res[nm] = {"theta": th.tolist(), "se": np.std(boots, axis=0, ddof=1).tolist(), "mae_in": obj / len(r), "n": len(r)}
    keys = list(eras)
    a_, b_ = keys[0], keys[1]
    diff = {names[i]: (res[a_]["theta"][i] - res[b_]["theta"][i]) / np.hypot(res[a_]["se"][i], res[b_]["se"][i]) for i in range(len(names))}
    cross = {}
    for src, dst in ((a_, b_), (b_, a_)):
        c, M, r = syst[dst]
        cross[f"{src}->{dst}"] = float(np.mean(np.abs(r - c - M @ np.array(res[src]["theta"]))))
        cross[f"{dst}->{dst}"] = res[dst]["mae_in"]
        cross[f"MC on {dst}"] = float(np.mean(np.abs(r - c - M @ np.eye(len(names))[0])))
    ERA[v] = {"k": k, "names": names, "fits": res, "z_diff": diff, "cross_mae": cross}
OUT["era"] = ERA
OUT["feature_means"] = {str(y): {f: float(np.mean(FE[y][f])) for f in ["ret_off", "ret_def", "ret_all", "qb", "tin_all", "tout_all"]} for y in EVAL}
OUT["feature_means_raw_tal_rec"] = {str(y): {"tal": float(np.nanmean([fnum(FEAT.get((y, t)), "talent") for t in PREP[y].tfbs])),
                                             "rec": float(np.nanmean([fnum(FEAT.get((y, t)), "rec_avg4") for t in PREP[y].tfbs]))} for y in EVAL}

json.dump(OUT, open(OUT_DIR / "cr2b2_report.json", "w"), indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
np.savez_compressed(OUT_DIR / "cr2b2_preds.npz", season=season, phase=PH_, week=week, fbs_both=fb, margin=margin,
                    **{f"pred_{k.replace('|', '_')}": PRED[k].astype(np.float32) for k in PRED})
log("candidate", cand, "passing", passing, "passing D", OUT["passing_D"], "| requests", cfbd.requests_made, f"| {time.time() - T1:.0f}s after harness")
