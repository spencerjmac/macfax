"""CR-2b-3: a recruiting level term on the MC prior, walk-forward (post-hoc variant). Read-only DB; CFBD cache only (no network).

Run from backend/ with OMP_NUM_THREADS=1:
    python ../docs/model_status/evidence/C1/cr2b3/cr2b3_run.py OUT_DIR
Pre-registration: docs/model_status/prereg/C1_CR2b3_recruiting.md.

Runs the CR-2a harness unchanged up to its grid section (data, baseline chain from 2005, head coaches, the batched affine solver),
then: prior mean = MC + gamma * z (z = within-season z-score of the 4-class mean recruiting rating, or of the talent composite for the
sensitivity). With HFA and the FCS level held, pred(gamma) = p0 + gamma * g exactly, so gamma is fit by a grid search of pooled
FBS-v-FBS MAE over the fit seasons.
"""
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

T1 = time.time()
OUT_DIR = OUT
CR2A = json.loads((EVC1 / "cr2a" / "cr2a_report.json").read_text())
ZA = np.load(EVC1 / "cr2a" / "cr2a_preds.npz")
assert (ZA["margin"] == margin).all() and (ZA["season"] == season).all()
MCPK = CR2A["selection"]["MC"]["picks"]
PH_ = phase
CNT = COUNTED                                              # 2014-2019, 2021-2025
TESTS = [y for y in CNT if y >= 2017]                      # walk-forward tests (>= 3 earlier counted seasons)
ALLTEST = TESTS + [2020, 2026]
G1 = np.round(np.arange(-4, 12.0001, 0.25), 4)
G2 = np.round(np.arange(-8, 24.0001, 0.25), 4)


def q(sql, params=None):
    with connection.cursor() as cur:
        cur.execute(sql, params or [])
        return cur.fetchall()


# ── features ──────────────────────────────────────────────────────────────────────────────────
ESPN_OF = dict(q("select id, espn_id from cfb_cfbteam"))
PK_OF = {e: p for p, e in ESPN_OF.items()}
rec = {}
for team, yr, rt in q("select team_id, year, rating from cfb_cfbrecruit where team_id is not null and rating is not null"):
    rec.setdefault(team, {}).setdefault(yr, []).append(rt)
tal = {(s, t): v for s, t, v in q("select season, team_id, talent from cfb_cfbteamtalent")}


def zscore(x):
    x = np.asarray(x, float)
    ok = ~np.isnan(x)
    z = np.zeros(len(x))
    if ok.sum() > 1 and x[ok].std() > 0:
        z[ok] = (x[ok] - x[ok].mean()) / x[ok].std()
    return z, int((~ok).sum())


ZREC, ZTAL, COV, RAW = {}, {}, {}, {}
for y in ALLY:
    tms = [PK_OF[e] for e in PREP[y].tfbs]
    xr = [np.mean([r for yy in range(y - 3, y + 1) for r in rec.get(t, {}).get(yy, [])]) if any(rec.get(t, {}).get(yy) for yy in range(y - 3, y + 1)) else np.nan for t in tms]
    xt = [tal.get((y, t), np.nan) for t in tms]
    ZREC[y], mr = zscore(xr)
    ZTAL[y], mt = zscore(xt)
    RAW[y] = np.array(xr)
    COV[str(y)] = {"fbs": len(tms), "no_recruit_rating": mr, "no_talent": mt}
# check against CR-2b-1's CSV (2015+)
import csv  # noqa: E402

csvx = {}
with open(EVC1 / "cr2b" / "roster_features.csv") as fh:
    for r in csv.DictReader(fh):
        if r["rec_avg4"] != "":
            csvx[(int(r["season"]), int(r["team_espn_id"]))] = float(r["rec_avg4"])
dmax = max(abs(RAW[y][i] - csvx[(y, e)]) for y in ALLY if y >= 2015 for i, e in enumerate(PREP[y].tfbs) if (y, e) in csvx and not np.isnan(RAW[y][i]))
log(f"recruiting feature vs CR-2b-1 csv rec_avg4: max abs diff {dmax:.1e}; coverage 2014 {COV['2014']} 2026 {COV['2026']}")
assert dmax < 1e-4                                      # csv is rounded to 5 decimals


# ── MC prior and affine maps ──────────────────────────────────────────────────────────────────
def mc_mu(y, pk):
    pp = PREP[y]
    w = np.array(pk["w"])
    pres = ~np.isnan(pp.lags)
    den = pres.astype(float) @ w
    mix = np.where(den > 0, (np.nan_to_num(pp.lags) @ w) / np.where(den > 0, den, 1), 0.0)
    return pk["kappa"] * mix * np.where(pp.newhc, pk["c"], 1.0)


P0 = {}      # y -> p0 (all eval rows, gamma = 0 = MC)
GS = {}      # y -> {"rec": g, "tal": g}  (d pred / d gamma)
for y in ALLY:
    pk = MCPK[str(y)]
    pp = PREP[y]
    a0, S = pp.affine(pp.penalties(pk["k"], 0.0))
    P0[y] = a0 + S @ mc_mu(y, pk)
    GS[y] = {"rec": S @ ZREC[y], "tal": S @ ZTAL[y]}
eq = max(float(np.abs(P0[y] - ZA["pred_MC"][SL[y]]).max()) for y in ALLY)
log(f"gamma = 0 vs CR-2a pred_MC: max {eq:.1e}")
assert eq < 1e-4


def obj_grid(feat, seasons, grid):
    """mean |margin - (p0 + gamma g)| over FBS-v-FBS games of `seasons`, per gamma in grid."""
    tot, n = np.zeros(len(grid)), 0
    for t in seasons:
        rows = fb[SL[t]]
        r = margin[SL[t]][rows] - P0[t][rows]
        g = GS[t][feat][rows]
        tot += np.abs(r[:, None] - g[:, None] * grid[None, :]).sum(axis=0)
        n += rows.sum()
    return tot / n


def fit_gamma(feat, seasons, grid):
    o = obj_grid(feat, seasons, grid)
    i = int(np.argmin(o))
    return float(grid[i]), float(o[i])


def schemes(feat, first_fit_year):
    """fit seasons per test season: walk-forward and LOSO."""
    avail = [t for t in CNT if t >= first_fit_year]
    wf = {y: [t for t in avail if t < y] for y in ALLTEST}
    wf = {y: f for y, f in wf.items() if len(f) >= 3}
    lo = {y: [t for t in avail if t != y] for y in CNT + [2020, 2026] if y >= first_fit_year}
    return wf, lo, avail


def run_feature(feat, first_fit_year):
    wf, lo, avail = schemes(feat, first_fit_year)
    for grid in (G1, G2):
        out = {"grid": [float(grid[0]), float(grid[-1])], "wf": {}, "loso": {}, "full": None}
        for y, f in wf.items():
            out["wf"][y] = dict(zip(("gamma", "obj"), fit_gamma(feat, f, grid)), fit=f)
        for y, f in lo.items():
            out["loso"][y] = dict(zip(("gamma", "obj"), fit_gamma(feat, f, grid)), fit=f)
        out["full"] = dict(zip(("gamma", "obj"), fit_gamma(feat, avail, grid)), fit=avail)
        picks = [p["gamma"] for p in list(out["wf"].values()) + list(out["loso"].values())] + [out["full"]["gamma"]]
        out["edge"] = [x for x in picks if x in (grid[0], grid[-1])]
        out["interior"] = not out["edge"]
        out["widened"] = grid is G2
        if out["interior"] or grid is G2:
            break
    out["own"] = {y: fit_gamma(feat, [y], out_grid(out))[0] for y in avail}
    out["own_obj0"] = {y: float(obj_grid(feat, [y], np.array([0.0]))[0]) for y in avail}
    return out


def out_grid(o):
    return G2 if o["widened"] else G1


FIT = {"rec": run_feature("rec", 2014), "tal": run_feature("tal", 2015)}
for ft, o in FIT.items():
    log(ft, "full", o["full"]["gamma"], "wf", {y: p["gamma"] for y, p in o["wf"].items()}, "interior", o["interior"], "widened", o["widened"])

# ── predictions and per-test constants ───────────────────────────────────────────────────────
PRED = {"base": ZA["pred_base"].astype(float), "oracle": ZA["pred_oracle"].astype(float), "MC": ZA["pred_MC"].astype(float), "line": -spread}
FITSET = {}          # name -> {test season: (fit seasons, gamma)}


def build(name, feat, scheme):
    p = np.full(N, np.nan)
    fs = {}
    for y, d in FIT[feat][scheme].items():
        p[SL[y]] = P0[y] + d["gamma"] * GS[y][feat]
        fs[y] = (d["fit"], d["gamma"])
    PRED[name] = p
    FITSET[name] = fs


build("R", "rec", "wf")
build("R_loso", "rec", "loso")
build("T", "tal", "wf")
build("T_loso", "tal", "loso")
# MC on each scheme's test seasons: sigma from the same fit seasons
FITSET["MC"] = {y: (d["fit"], 0.0) for y, d in FIT["rec"]["wf"].items()}
FITSET["MC_loso"] = {y: (d["fit"], 0.0) for y, d in FIT["rec"]["loso"].items()}
PRED["MC_loso"] = PRED["MC"]
FITSET["MC_T"] = {y: (d["fit"], 0.0) for y, d in FIT["tal"]["wf"].items()}
PRED["MC_T"] = PRED["MC"]
FEATOF = {"R": "rec", "R_loso": "rec", "T": "tal", "T_loso": "tal"}
SIG = {}


def sigma(name):
    if name in SIG:
        return SIG[name]
    sg = np.full(N, np.nan)
    for y, (fit_seasons, gam) in FITSET[name].items():
        res_fb, res_fcs = [], []
        for t in fit_seasons:
            pr = PRED["MC"][SL[t]] if name.startswith("MC") else P0[t] + gam * GS[t][FEATOF[name]]
            e = margin[SL[t]] - pr
            res_fb.append(e[fb[SL[t]]])
            res_fcs.append(e[~fb[SL[t]]])
        s_fb, s_fcs = np.std(np.concatenate(res_fb)), np.std(np.concatenate(res_fcs))
        sg[SL[y]] = np.where(fb[SL[y]], s_fb, s_fcs)
    SIG[name] = sg
    return sg


def prob(name):
    return win_prob(PRED[name], sigma(name))


def met(mask, k):
    ok = mask & ~np.isnan(PRED[k])
    if ok.sum() == 0:
        return None
    e = margin[ok] - PRED[k][ok]
    out = {"n": int(ok.sum()), "mae": float(np.mean(np.abs(e))), "bias": float(np.mean(-e))}
    if k in FITSET:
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
    if a in FITSET and b in FITSET:
        db = (prob(a)[ok] - won[ok]) ** 2 - (prob(b)[ok] - won[ok]) ** 2
        out["d_brier"], out["se_brier"] = float(db.mean()), float(db.std(ddof=1) / np.sqrt(n))
    return out


def block(mask, a, b, seasons_):
    ds = [float(np.mean(np.abs(margin[mask & (season == y)] - PRED[a][mask & (season == y)]) - np.abs(margin[mask & (season == y)] - PRED[b][mask & (season == y)])))
          for y in seasons_ if (mask & (season == y)).sum()]
    return {"mean": float(np.mean(ds)), "se": float(np.std(ds, ddof=1) / np.sqrt(len(ds))), "better": int(sum(d < 0 for d in ds)), "seasons": len(ds)}


WFT = np.isin(season, TESTS) & fb
R_OUT = {"requests": cfbd.requests_made, "gamma0_vs_mc": eq, "csv_check": float(dmax), "coverage": COV,
         "n2026": {"fb": int((m26 & fb).sum()), "last": str(max(g["start_date"] for g in g26).date())},
         "fit": {ft: {k: ({str(y): v for y, v in o[k].items()} if isinstance(o[k], dict) and k in ("wf", "loso", "own", "own_obj0") else o[k]) for k in
                      ("grid", "wf", "loso", "full", "edge", "interior", "widened", "own", "own_obj0")} for ft, o in FIT.items()}}
KS = ["base", "oracle", "MC", "R", "R_loso", "T", "line"]
PHN = ["wk0-2", "wk3-5", "wk6-9", "wk10+", "ccg", "bowl", "cfp"]
# rule
ph = {p: paired(WFT & (PH_ == p), "R", "MC") for p in PHN}
worse = [p for p, x in ph.items() if x and x["n"] >= 30 and x["d_mae"] > x["se"]]
pw = paired(WFT, "R", "MC")
w02 = ph["wk0-2"]
c26 = paired(m26 & fb, "R", "MC")
R_OUT["rule"] = {"pooled": pw, "block": block(WFT, "R", "MC", TESTS), "phase": ph, "phases_worse_1se": worse,
                 "pooled_gt_2se": bool(pw["d_mae"] < -2 * pw["se"]), "wk02_gt_2se": bool(w02["d_mae"] < -2 * w02["se"]),
                 "wk02_clause": bool(w02["d_mae"] < -2 * w02["se"] and not worse), "interior": FIT["rec"]["interior"],
                 "c2026": c26, "c2026_ok": bool(c26["d_mae"] <= c26["se"])}
R_OUT["rule"]["pass"] = bool((R_OUT["rule"]["pooled_gt_2se"] or R_OUT["rule"]["wk02_clause"]) and R_OUT["rule"]["interior"] and R_OUT["rule"]["c2026_ok"])
R_OUT["season_paired"] = {str(y): paired((season == y) & fb, "R", "MC") for y in ALLTEST}
R_OUT["season_paired_loso"] = {str(y): paired((season == y) & fb, "R_loso", "MC") for y in CNT + [2020, 2026]}
# loso comparison (8 test seasons and all 11 counted)
for nm, ss in (("tests8", TESTS), ("counted11", CNT)):
    mk = np.isin(season, ss) & fb
    R_OUT[f"loso_{nm}"] = {"R_loso_vs_MC": paired(mk, "R_loso", "MC"), "block": block(mk, "R_loso", "MC", ss)}
R_OUT["loso_vs_wf_tests8"] = paired(WFT, "R_loso", "R")
# pooled tables (walk-forward window; fb and fcs)
for nm, mk in (("fb", fb), ("fcs", ~fb)):
    wm = np.isin(season, TESTS) & mk
    R_OUT[f"pooled_{nm}"] = {k: met(wm, k) for k in KS}
    R_OUT[f"phase_{nm}"] = {p: {k: met(wm & (PH_ == p), k) for k in KS} for p in PHN}
    R_OUT[f"season_{nm}"] = {str(y): {k: met((season == y) & mk, k) for k in KS} for y in [2014, 2015, 2016] + ALLTEST}
R_OUT["fcs_paired"] = paired(np.isin(season, TESTS) & ~fb, "R", "MC")
R_OUT["y2020"] = {nm: {k: met((season == 2020) & mk, k) for k in KS} for nm, mk in (("fb", fb), ("fcs", ~fb))}
R_OUT["c2026"] = {nm: {k: met(m26 & mk, k) for k in KS} for nm, mk in (("fb", fb), ("fcs", ~fb))}
R_OUT["c2026_paired"] = {nm: {"R": paired(m26 & mk, "R", "MC"), "T": paired(m26 & mk, "T", "MC"), "oracle": paired(m26 & mk, "oracle", "MC")} for nm, mk in (("fb", fb), ("fcs", ~fb))}
R_OUT["c2026_phase"] = {p: paired(m26 & fb & (PH_ == p), "R", "MC") for p in PHN[:5]}
R_OUT["bias_by_week"] = {k: {str(wk): float(np.mean(PRED[k][WFT & (week == wk)] - margin[WFT & (week == wk)])) for wk in range(0, 6) if (WFT & (week == wk)).any()}
                         for k in ["base", "oracle", "MC", "R", "R_loso"]}
R_OUT["bias_by_week_2026"] = {k: {str(wk): float(np.mean(PRED[k][m26 & fb & (week == wk)] - margin[m26 & fb & (week == wk)])) for wk in range(0, 6) if (m26 & fb & (week == wk)).any()}
                              for k in ["base", "oracle", "MC", "R"]}


def mae(mask, k):
    return float(np.mean(np.abs(margin[mask] - PRED[k][mask])))


def gaps(mask_all, ks):
    out = {}
    for lab, mk in (("pooled", mask_all), ("wk0-2", mask_all & (PH_ == "wk0-2")), ("wk3-5", mask_all & (PH_ == "wk3-5"))):
        b, o, mc = mae(mk, "base"), mae(mk, "oracle"), mae(mk, "MC")
        out[lab] = {k: {"total": (b - mae(mk, k)) / (b - o), "over_MC": (mc - mae(mk, k)) / (b - o)} for k in ks}
    return out


R_OUT["gap"] = gaps(WFT, ["MC", "R", "R_loso"])
R_OUT["gap_2026"] = gaps(m26 & fb, ["MC", "R", "T"])
# line gap
hl = ~np.isnan(spread)
R_OUT["gap_line"] = {k: {"wf": paired(WFT & hl, k, "line"), "wk02": paired(WFT & hl & (PH_ == "wk0-2"), k, "line"), "2026": paired(m26 & fb & hl, k, "line")} for k in ["MC", "R"]}
# sensitivity: talent. common games = talent walk-forward tests (2018+)
TT = [y for y in TESTS if y >= 2018]
TM = np.isin(season, TT) & fb
S_OUT = {"tests": TT, "pooled": {k: met(TM, k) for k in ["base", "oracle", "MC", "R", "T", "R_loso", "T_loso"]},
         "T_vs_MC": paired(TM, "T", "MC"), "R_vs_MC": paired(TM, "R", "MC"), "T_vs_R": paired(TM, "T", "R"),
         "T_vs_MC_block": block(TM, "T", "MC", TT), "R_vs_MC_block": block(TM, "R", "MC", TT),
         "phase_T_vs_MC": {p: paired(TM & (PH_ == p), "T", "MC") for p in PHN}, "phase_R_vs_MC": {p: paired(TM & (PH_ == p), "R", "MC") for p in PHN},
         "T26": paired(m26 & fb, "T", "MC"), "R26": paired(m26 & fb, "R", "MC"),
         "gap": gaps(TM, ["MC", "R", "T"]), "season_T_vs_MC": {str(y): paired((season == y) & fb, "T", "MC") for y in TT + [2020, 2026]},
         "corr_z": {str(y): float(np.corrcoef(ZREC[y], ZTAL[y])[0, 1]) for y in ALLY if y >= 2015},
         "bias_wk": {k: {str(wk): float(np.mean(PRED[k][TM & (week == wk)] - margin[TM & (week == wk)])) for wk in range(0, 6) if (TM & (week == wk)).any()} for k in ["MC", "R", "T"]},
         "fit": R_OUT["fit"]["tal"]}
R_OUT["sens_talent"] = S_OUT
json.dump(R_OUT, open(OUT_DIR / "cr2b3_report.json", "w"), indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
np.savez_compressed(OUT_DIR / "cr2b3_preds.npz", season=season, phase=PH_, week=week, fbs_both=fb, margin=margin,
                    **{f"pred_{k}": PRED[k].astype(np.float32) for k in ["base", "oracle", "MC", "R", "R_loso", "T", "T_loso"]})
log("rule", {k: R_OUT["rule"][k] for k in ("pooled_gt_2se", "wk02_clause", "interior", "c2026_ok", "pass")}, "pooled", R_OUT["rule"]["pooled"], "| requests", cfbd.requests_made)
