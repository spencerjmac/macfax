"""CR-3d: context adjustments to L1 predictions (scale, game-type multipliers, travel, rest, altitude), nested LOSO.
Read-only DB; CFBD cache only (no network).

Run from backend/ with OMP_NUM_THREADS=1:
    python ../docs/model_status/evidence/C1/cr3d/cr3d_run.py OUT_DIR
Pre-registration: docs/model_status/prereg/C1_CR3d_context.md.

Baseline = CR-3b's committed pred_base (working L1, uncapped). P' = s*m(type)*P + tau*(d_away-d_home)/1000 + rho*(r_home-r_away)
+ alpha*(g_away-g_home)/1000, constants by coordinate descent on grids minimising pooled FBS-v-FBS MAE over the fit seasons.
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVC1 = HERE.parent
_src = (EVC1 / "cr2a" / "cr2a_run.py").read_text()
exec(compile(_src[:_src.index("# ── baseline chains")], str(EVC1 / "cr2a" / "cr2a_run.py"), "exec"))   # noqa: S102  (data only)
from cfb.l1 import ET  # noqa: E402

exec(compile((HERE / "cr3d_features.py").read_text(), str(HERE / "cr3d_features.py"), "exec"))   # noqa: S102
ZB = np.load(EVC1 / "cr3b" / "cr3b_preds.npz")
assert (ZB["margin"] == margin).all() and (ZB["season"] == season).all() and (ZB["phase"] == phase).all()
P = ZB["pred_base"].astype(float)
PH_ = phase
CNT = COUNTED
CT = np.isin(season, CNT)
log("baseline loaded; counted FBS-v-FBS MAE", float(np.mean(np.abs(margin - P)[CT & fb])))

# ── features ──────────────────────────────────────────────────────────────────────────────────
XTR = np.nan_to_num((F["d_away"] - F["d_home"]) / 1000.0)
rh = np.where(np.isnan(F["rest_home"]), np.where(H_FCS, 7.0, 14.0), F["rest_home"])
ra = np.where(np.isnan(F["rest_away"]), np.where(A_FCS, 7.0, 14.0), F["rest_away"])
# FCS team with a known previous game in the data keeps it; unknown -> 7 (above). FBS first game -> 14.
XRE = np.clip(rh, 5, 14) - np.clip(ra, 5, 14)
EV, EH, EA = F["elev_venue"], F["elev_home"], F["elev_away"]
okalt = ~np.isnan(EV) & ~np.isnan(EH) & ~np.isnan(EA)


def galt(T):
    gh = np.maximum(0.0, EV - np.maximum(EH, T))
    ga = np.maximum(0.0, EV - np.maximum(EA, T))
    return np.where(okalt, (ga - gh) / 1000.0, 0.0)


TYPE = np.select([PH_ == "bowl", PH_ == "cfp", PH_ == "ccg"], [1, 2, 3], 0)

# ── grids ─────────────────────────────────────────────────────────────────────────────────────
def rng(a, b, st):
    return [round(x, 4) for x in np.arange(a, b + st / 2, st)]


GRID0 = {"s": rng(0.80, 1.10, 0.01), "mb": rng(0.30, 1.50, 0.05), "mc": rng(0.30, 1.50, 0.05), "mt": rng(0.30, 1.50, 0.05),
         "tau": rng(-2.0, 4.0, 0.1), "rho": rng(-0.5, 0.5, 0.02), "alpha": rng(-4.0, 8.0, 0.25), "T": [500.0, 750.0, 1000.0, 1250.0, 1500.0, 1750.0]}
WIDE = {"s": (rng(0.70, 0.79, 0.01), rng(1.11, 1.20, 0.01)), "mb": (rng(0.0, 0.25, 0.05), rng(1.55, 2.0, 0.05)),
        "mc": (rng(0.0, 0.25, 0.05), rng(1.55, 2.0, 0.05)), "mt": (rng(0.0, 0.25, 0.05), rng(1.55, 2.0, 0.05)),
        "tau": (rng(-4.0, -2.1, 0.1), rng(4.1, 8.0, 0.1)), "rho": (rng(-1.0, -0.52, 0.02), rng(0.52, 1.0, 0.02)),
        "alpha": (rng(-8.0, -4.25, 0.25), rng(8.25, 16.0, 0.25)), "T": ([250.0], [2000.0])}
IDENT = {"s": 1.0, "mb": 1.0, "mc": 1.0, "mt": 1.0, "tau": 0.0, "rho": 0.0, "alpha": 0.0, "T": 1000.0}
COMP = {"a": ["s"], "b": ["mb", "mc", "mt"], "c": ["tau"], "d": ["rho"], "e": ["alpha", "T"]}
GALT = {}


def G_alt(T):
    if T not in GALT:
        GALT[T] = galt(T)
    return GALT[T]


def predict(c, idx=slice(None)):
    m = np.choose(TYPE[idx], [1.0, c["mb"], c["mc"], c["mt"]])
    return c["s"] * m * P[idx] + c["tau"] * XTR[idx] + c["rho"] * XRE[idx] + c["alpha"] * G_alt(c["T"])[idx]


def fit(comps, seasons_, grids):
    idx = np.flatnonzero(np.isin(season, seasons_) & fb)
    y = margin[idx]
    c = dict(IDENT)
    free = [k for cp in comps for k in COMP[cp]]
    TYi, Pi, Xt, Xr = TYPE[idx], P[idx], XTR[idx], XRE[idx]
    for sweep in range(30):
        changed = False
        for k in [x for x in free if x != "T"]:
            if k == "alpha":
                best = None
                for T in grids["T"]:
                    c2 = dict(c, alpha=0.0, T=T)
                    base = predict(c2, idx)
                    g = G_alt(T)[idx]
                    a = np.array(grids["alpha"])
                    o = np.abs(y[:, None] - base[:, None] - g[:, None] * a[None, :]).mean(axis=0)
                    j = int(np.argmin(o))
                    if best is None or o[j] < best[0] - 1e-12:
                        best = (o[j], a[j], T)
                new = {"alpha": float(best[1]), "T": float(best[2]) if best[1] != 0 else c["T"]}
            else:
                v = np.array(grids[k])
                if k == "s":
                    m = np.choose(TYi, [1.0, c["mb"], c["mc"], c["mt"]])
                    rest_ = c["tau"] * Xt + c["rho"] * Xr + c["alpha"] * G_alt(c["T"])[idx]
                    o = np.abs(y[:, None] - rest_[:, None] - (m * Pi)[:, None] * v[None, :]).mean(axis=0)
                elif k in ("mb", "mc", "mt"):
                    t = {"mb": 1, "mc": 2, "mt": 3}[k]
                    sel = TYi == t
                    base = predict(c, idx)
                    other = base.copy()
                    other[sel] -= c["s"] * c[k] * Pi[sel]
                    o_sel = np.abs(y[sel][:, None] - other[sel][:, None] - (c["s"] * Pi[sel])[:, None] * v[None, :]).sum(axis=0)
                    o = (np.abs(y[~sel] - base[~sel]).sum() + o_sel) / len(y)
                else:
                    X = Xt if k == "tau" else Xr
                    base = predict(c, idx) - c[k] * X
                    o = np.abs(y[:, None] - base[:, None] - X[:, None] * v[None, :]).mean(axis=0)
                j = int(np.argmin(o))
                new = {k: float(v[j])}
            for kk, vv in new.items():
                if c[kk] != vv:
                    changed = True
                    c[kk] = vv
        if not changed:
            break
    c["obj"] = float(np.mean(np.abs(y - predict(c, idx))))
    c["sweeps"] = sweep + 1
    return c


FOLDS = {y: [t for t in CNT if t != y] for y in CNT}
FOLDS.update({2020: list(CNT), 2026: list(CNT)})


def edges(picks, grids, free):
    out = []
    for nm, c in picks.items():
        for k in free:
            if k == "T" and c["alpha"] == 0:
                continue
            g = grids[k]
            if c[k] == g[0]:
                out.append((nm, k, "low", c[k]))
            elif c[k] == g[-1]:
                out.append((nm, k, "high", c[k]))
    return out


def run_model(comps):
    free = [k for cp in comps for k in COMP[cp]]
    grids = {k: list(v) for k, v in GRID0.items()}
    widened = []
    for _ in range(2):
        picks = {str(y): fit(comps, f, grids) for y, f in FOLDS.items()}
        picks["full"] = fit(comps, CNT, grids)
        ed = edges(picks, grids, free)
        todo = sorted({(k, side) for _, k, side, _ in ed if (k, side) not in widened})
        if not todo or widened:
            break
        for k, side in todo:
            grids[k] = sorted(set(grids[k]) | set(WIDE[k][0 if side == "low" else 1]))
            widened.append((k, side))
    pred = np.full(N, np.nan)
    for y in ALLY:
        pred[SL[y]] = predict(picks[str(y)], SL[y])
    return {"comps": comps, "picks": picks, "widened": widened, "edges": ed, "interior": not ed, "pred": pred}


MODELS = {"bundle": list("abcde")}
for cp in "abcde":
    MODELS[cp] = [cp]
    MODELS["-" + cp] = [x for x in "abcde" if x != cp]
RUN = {}
for nm, comps in MODELS.items():
    RUN[nm] = run_model(comps)
    pk = RUN[nm]["picks"]["full"]
    log(nm, "full", {k: pk[k] for k in IDENT}, "obj", round(pk["obj"], 4), "widened", RUN[nm]["widened"], "interior", RUN[nm]["interior"])

PRED = {"base": P}
PRED.update({nm: r["pred"] for nm, r in RUN.items()})
SIG = {}


def sigma(nm):
    if nm in SIG:
        return SIG[nm]
    sg = np.full(N, np.nan)
    for y in ALLY:
        if nm == "base":
            pr = P
        else:
            c = RUN[nm]["picks"][str(y)]
            pr = predict(c)
        fit_m = np.isin(season, FOLDS[y])
        e = margin - pr
        s_fb, s_o = np.std(e[fit_m & fb]), np.std(e[fit_m & ~fb])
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
          for y in seasons_ if (mask & (season == y)).sum() > 1]
    if len(ds) < 2:
        return None
    return {"mean": float(np.mean(ds)), "se": float(np.std(ds, ddof=1) / np.sqrt(len(ds))), "better": int(sum(d < 0 for d in ds)), "seasons": len(ds)}


PHN = ["wk0-2", "wk3-5", "wk6-9", "wk10+", "ccg", "bowl", "cfp"]
SLICE = {"bowls": PH_ == "bowl", "title": np.isin(PH_, ["ccg", "cfp"]), "ccg": PH_ == "ccg", "cfp": PH_ == "cfp"}
NAMES = ["base"] + list(MODELS)
RES = {"requests": cfbd.requests_made, "grids0": GRID0,
       "fit": {nm: {"comps": r["comps"], "picks": r["picks"], "widened": r["widened"], "edges": r["edges"], "interior": r["interior"]} for nm, r in RUN.items()}}
for tag, mk in (("fb", fb), ("fcs", ~fb)):
    RES[f"pooled_{tag}"] = {k: met(CT & mk, k) for k in NAMES}
    RES[f"phase_{tag}"] = {p: {k: met(CT & mk & (PH_ == p), k) for k in NAMES} for p in PHN}
    RES[f"slice_{tag}"] = {sl: {k: met(CT & mk & sm, k) for k in NAMES} for sl, sm in SLICE.items()}
    RES[f"season_{tag}"] = {str(y): {k: met((season == y) & mk, k) for k in NAMES} for y in ALLY}
    RES[f"paired_pooled_{tag}"] = {k: paired(CT & mk, k) for k in NAMES[1:]}
    RES[f"paired_phase_{tag}"] = {k: {p: paired(CT & mk & (PH_ == p), k) for p in PHN} for k in NAMES[1:]}
    RES[f"paired_slice_{tag}"] = {k: {sl: paired(CT & mk & sm, k) for sl, sm in SLICE.items()} for k in NAMES[1:]}
    RES[f"paired_season_{tag}"] = {k: {str(y): paired((season == y) & mk, k) for y in ALLY} for k in NAMES[1:]}
    RES[f"block_{tag}"] = {k: block(CT & mk, k, CNT) for k in NAMES[1:]}
RES["block_slice_fb"] = {k: {sl: block(CT & fb & sm, k, CNT) for sl, sm in SLICE.items()} for k in NAMES[1:]}
RES["drop_vs_bundle"] = {cp: {"pooled": paired(CT & fb, "-" + cp, "bundle"), **{sl: paired(CT & fb & sm, "-" + cp, "bundle") for sl, sm in SLICE.items()},
                              "2026": paired(m26 & fb, "-" + cp, "bundle")} for cp in "abcde"}
RES["c2026"] = {k: paired(m26 & fb, k) for k in NAMES[1:]}
RES["c2026_phase"] = {k: {p: paired(m26 & fb & (PH_ == p), k) for p in PHN[:5]} for k in NAMES[1:]}
# rule (bundle)
rule = {}
for nm in NAMES[1:]:
    pw = paired(CT & fb, nm)
    ph = {p: paired(CT & fb & (PH_ == p), nm) for p in PHN}
    worse = [p for p, x in ph.items() if x and x["n"] >= 30 and x["d_mae"] > x["se"]]
    tg = {sl: paired(CT & fb & SLICE[sl], nm) for sl in ("bowls", "title")}
    tg_ok = [sl for sl, x in tg.items() if x["d_mae"] < -2 * x["se"]]
    c26 = paired(m26 & fb, nm)
    r = {"pooled": pw, "pooled_gt_2se": bool(pw["d_mae"] < -2 * pw["se"]), "targets": tg, "targets_gt_2se": tg_ok, "phases_worse_1se": worse,
         "target_clause": bool(tg_ok and not worse), "interior": RUN[nm]["interior"], "c2026": c26, "c2026_ok": bool(c26["d_mae"] <= c26["se"])}
    r["pass"] = bool((r["pooled_gt_2se"] or r["target_clause"]) and r["interior"] and r["c2026_ok"])
    rule[nm] = r
RES["rule"] = rule
# descriptive
mk = CT & fb
RES["desc"] = {
    "calib_slope": {k: float(np.cov(PRED[k][mk], margin[mk])[0, 1] / np.var(PRED[k][mk], ddof=1)) for k in NAMES},
    "travel": {"away_campus_games_p50": float(np.median(F["d_away"][fb & ~NEUTRAL & ~np.isnan(F["d_away"])])),
               "xtr_sd": float(XTR[mk].std()), "xtr_p90": float(np.percentile(XTR[mk], 90)), "xtr_p10": float(np.percentile(XTR[mk], 10))},
    "rest": {"diff_counts": {str(int(k)): int(v) for k, v in zip(*np.unique(XRE[mk], return_counts=True))}},
    "altitude": {str(T): {"games_nonzero": int((G_alt(T)[mk] != 0).sum()), "mean_abs_nonzero": float(np.abs(G_alt(T)[mk][G_alt(T)[mk] != 0]).mean()) if (G_alt(T)[mk] != 0).any() else 0.0}
                 for T in GRID0["T"]},
    "type_counts": {t: int((mk & (PH_ == t)).sum()) for t in ("bowl", "cfp", "ccg")},
    "neutral_fb": int((mk & NEUTRAL).sum()),
}
# simple descriptive residual means (baseline) by feature band, FBS-v-FBS counted (residual = margin - pred)
res = margin - P
RES["desc"]["resid_by_band"] = {
    "travel_xtr": {lab: {"n": int(b.sum()), "mean_resid": float(res[b].mean()), "se": float(res[b].std(ddof=1) / np.sqrt(b.sum()))}
                   for lab, b in (("<-0.5", mk & (XTR < -0.5)), ("-0.5..0.5", mk & (np.abs(XTR) <= 0.5)), ("0.5..1.5", mk & (XTR > 0.5) & (XTR <= 1.5)), (">1.5", mk & (XTR > 1.5)))},
    "rest_diff": {lab: {"n": int(b.sum()), "mean_resid": float(res[b].mean()), "se": float(res[b].std(ddof=1) / np.sqrt(b.sum()))}
                  for lab, b in (("<=-3", mk & (XRE <= -3)), ("-2..-1", mk & (XRE >= -2) & (XRE <= -1)), ("0", mk & (XRE == 0)), ("1..2", mk & (XRE >= 1) & (XRE <= 2)), (">=3", mk & (XRE >= 3)))},
    "altitude_1000": {lab: {"n": int(b.sum()), "mean_resid": float(res[b].mean()), "se": float(res[b].std(ddof=1) / np.sqrt(b.sum())) if b.sum() > 1 else None}
                      for lab, b in (("visitor gain > 0.5 km", mk & (G_alt(1000.0) > 0.5)), ("visitor gain 0-0.5 km", mk & (G_alt(1000.0) > 0) & (G_alt(1000.0) <= 0.5)), ("none", mk & (G_alt(1000.0) == 0)), ("home gain > 0", mk & (G_alt(1000.0) < 0)))},
}
json.dump(RES, open(OUT / "cr3d_report.json", "w"), indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
np.savez_compressed(OUT / "cr3d_preds.npz", season=season, phase=PH_, fbs_both=fb, margin=margin, game=gid,
                    xtr=XTR.astype(np.float32), xre=XRE.astype(np.float32), galt1000=G_alt(1000.0).astype(np.float32),
                    **{f"pred_{k.replace('-', 'no_')}": PRED[k].astype(np.float32) for k in NAMES})
log("rule", {k: (round(r["pooled"]["d_mae"], 4), round(r["pooled"]["se"], 4), r["targets_gt_2se"], r["interior"], r["pass"]) for k, r in rule.items()}, "| requests", cfbd.requests_made)
