"""L1-V1: checkpoint at the end of the score-side track. Read-only DB; CFBD cache only (no network).

Run from backend/ with OMP_NUM_THREADS=1:
    python ../docs/model_status/evidence/C1/l1v1/l1v1_run.py OUT_DIR
Pre-registration: docs/model_status/prereg/C1_L1V1_checkpoint.md.

Runs the CR-2a harness unchanged up to its grid section (data, baseline chain from 2005 [lags, HFA prior, FCS priors], batched solver).
L1 v1 = baseline + MC (fixed weights, coach shrink) + R (gamma). For fixed (k, f, lam_fcs) the prediction is exactly affine in the FBS prior
mean, mu = kappa * mixc + gamma * z, so three batched solves (mu = 0, mixc, z) give pred = P0 + kappa * dm + gamma * dz for every kappa.
"""
import itertools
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

from cfb.l1 import deciles  # noqa: E402

OUT_DIR = OUT
CR2A = json.loads((EVC1 / "cr2a" / "cr2a_report.json").read_text())
CR3 = json.loads((EVC1 / "cr2b3" / "cr2b3_report.json").read_text())
ZB = np.load(EVC1 / "cr3b" / "cr3b_preds.npz")
MCF = CR2A["selection"]["MC"]["picks"]["full"]
GAM = CR3["fit"]["rec"]["full"]["gamma"]
PH_ = phase
CNT = COUNTED
CT = np.isin(season, CNT)
NS = N
assert (ZB["margin"] == margin).all() and (ZB["season"] == season).all()
V1_CONST = {"k": float(MCF["k"]), "f": 0.0, "kappa": float(MCF["kappa"]), "lam_fcs": float(L1_V0["lam_fcs"])}
log("v1 constants", V1_CONST, "gamma", GAM, "MC w", MCF["w"], "c", MCF["c"])


def q(sql, params=None):
    with connection.cursor() as cur:
        cur.execute(sql, params or [])
        return cur.fetchall()


# ── recruiting z and MC mix (as CR-2b-3 / CR-3b) ─────────────────────────────────────────────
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


ZREC, MIXC = {}, {}
Wv = np.array(MCF["w"])
for y in ALLY:
    pp = PREP[y]
    tms = [PK_OF[e] for e in pp.tfbs]
    ZREC[y] = zscore([np.mean([r for yy in range(y - 3, y + 1) for r in rec.get(t, {}).get(yy, [])]) if any(rec.get(t, {}).get(yy) for yy in range(y - 3, y + 1)) else np.nan for t in tms])
    pres = ~np.isnan(pp.lags)
    den = pres.astype(float) @ Wv
    mix = np.where(den > 0, (np.nan_to_num(pp.lags) @ Wv) / np.where(den > 0, den, 1), 0.0)
    MIXC[y] = mix * np.where(pp.newhc, MCF["c"], 1.0)

# ── config cache: (k, f, lam_fcs) -> P0, dm, dz over all N rows ───────────────────────────────
CFG = {}
LAMF0 = L1_V0["lam_fcs"]


def cfg(k, f, lf):
    key = (float(k), float(f), float(lf))
    if key in CFG:
        return CFG[key]
    P0, DM, DZ = np.zeros(N), np.zeros(N), np.zeros(N)
    L1_V0["lam_fcs"] = lf
    try:
        for y in ALLY:
            pp = PREP[y]
            MU = np.column_stack([np.zeros(len(pp.fbs)), MIXC[y], ZREC[y]])
            Pm = pp.solve(pp.penalties(k, f), MU)
            P0[SL[y]], DM[SL[y]], DZ[SL[y]] = Pm[:, 0], Pm[:, 1] - Pm[:, 0], Pm[:, 2] - Pm[:, 0]
    finally:
        L1_V0["lam_fcs"] = LAMF0
    CFG[key] = (P0, DM, DZ)
    return CFG[key]


def pred_of(c):
    P0, DM, DZ = cfg(c["k"], c["f"], c["lam_fcs"])
    return P0 + c["kappa"] * DM + GAM * DZ


P_V1 = pred_of(V1_CONST)
dd = float(np.abs(P_V1 - ZB["pred_base"]).max())
log(f"v1 (k 4, f 0, kappa 1, lam_fcs 2, gamma {GAM}) vs CR-3b pred_base: max {dd:.1e}")
assert dd < 1e-4

# per-season sums of |error| over FBS-v-FBS eval rows, per (config, kappa)
SUMS = {}
FBS_IDX = {y: np.flatnonzero(fb & (season == y)) for y in ALLY}
NFB = {y: len(FBS_IDX[y]) for y in ALLY}


def sums(key, kappa):
    kk = (key, round(kappa, 4))
    if kk not in SUMS:
        P0, DM, DZ = cfg(*key)
        pr = P0 + kappa * DM + GAM * DZ
        SUMS[kk] = {y: float(np.abs(margin[FBS_IDX[y]] - pr[FBS_IDX[y]]).sum()) for y in ALLY}
    return SUMS[kk]


KL = [0.5, 0.75, 1, 1.5, 2, 3, 4, 6, 8, 12, 16, 24, 32, 48, 64]
LL = [0.125, 0.25, 0.5, 1, 2, 4, 8, 16, 32, 64]
GRID = {"k": [2.0, 3.0, 4.0, 6.0, 8.0, 12.0], "f": [0.0, 0.05, 0.1, 0.15, 0.2, 0.3], "kappa": [0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3], "lam_fcs": [0.5, 1.0, 2.0, 4.0, 8.0]}
LIMIT = {"k": (0.5, 64.0), "kappa": (0.3, 2.0), "lam_fcs": (0.125, 64.0), "f": (0.0, 0.8)}
FOLDS = {y: [t for t in CNT if t != y] for y in CNT}
FOLDS.update({2020: list(CNT), 2026: list(CNT)})


def search(train, grid):
    best, bobj = None, 1e18
    nt = sum(NFB[t] for t in train)
    for k, f, lf in itertools.product(grid["k"], grid["f"], grid["lam_fcs"]):
        for ka in grid["kappa"]:
            s = sums((float(k), float(f), float(lf)), ka)
            o = sum(s[t] for t in train) / nt
            if o < bobj - 1e-12:
                bobj, best = o, {"k": float(k), "f": float(f), "lam_fcs": float(lf), "kappa": float(ka)}
    best["obj"] = float(bobj)
    return best


ROUNDS = []
for rnd in range(40):
    picks = {str(y): search(f, GRID) for y, f in FOLDS.items()}
    picks["full"] = search(CNT, GRID)
    edge = {}
    for p in ("k", "kappa", "lam_fcs", "f"):
        vals = [pk[p] for pk in picks.values()]
        lo, hi = min(GRID[p]), max(GRID[p])
        sides = []
        if p != "f" and any(v == lo for v in vals):
            sides.append("low")
        if any(v == hi for v in vals):
            sides.append("high")
        if sides:
            edge[p] = sides
    ROUNDS.append({"round": rnd, "grid": {k: list(v) for k, v in GRID.items()}, "edge": edge, "full": dict(picks["full"])})
    log("round", rnd, "full", {k: picks["full"][k] for k in ("k", "f", "kappa", "lam_fcs")}, "obj", round(picks["full"]["obj"], 4), "edge", edge)
    if not edge:
        break
    grew = False
    for p, sides in edge.items():
        for side in sides:
            v = sorted(GRID[p])
            if p == "k":
                ladder = KL
            elif p == "lam_fcs":
                ladder = LL
            else:
                ladder = None
            if side == "low":
                nv = (max([x for x in ladder if x < v[0]], default=None) if ladder else round(v[0] - 0.1, 4))
                if nv is not None and nv >= LIMIT[p][0] - 1e-9:
                    GRID[p] = sorted(set(GRID[p]) | {float(nv)}); grew = True
            else:
                nv = (min([x for x in ladder if x > v[-1]], default=None) if ladder else round(v[-1] + (0.1 if p in ("f", "kappa") else 0), 4))
                if nv is not None and nv <= LIMIT[p][1] + 1e-9:
                    GRID[p] = sorted(set(GRID[p]) | {float(nv)}); grew = True
    if not grew:
        break
interior = not edge
log("interior", interior, "edge", edge, "configs", len(CFG))
FULLPK = picks["full"]
# profile of the full-sample objective: one parameter at a time, the others at the full-sample pick (and v1's current constants)
nt_all = sum(NFB[t] for t in CNT)


def obj_at(c):
    s_ = sums((c["k"], c["f"], c["lam_fcs"]), c["kappa"])
    return sum(s_[t] for t in CNT) / nt_all


PROFILE = {}
for p_ in ("k", "f", "kappa", "lam_fcs"):
    PROFILE[p_] = {str(v): obj_at(dict(FULLPK, **{p_: float(v)})) for v in GRID[p_]}
TOPCFG = []
allc = []
for key in CFG:
    for ka in GRID["kappa"]:
        if (key, round(ka, 4)) in SUMS:
            allc.append(({"k": key[0], "f": key[1], "lam_fcs": key[2], "kappa": ka}, obj_at({"k": key[0], "f": key[1], "lam_fcs": key[2], "kappa": ka})))
allc.sort(key=lambda x: x[1])
TOPCFG = [dict(c, obj=o) for c, o in allc[:12]]
OBJ_V1 = obj_at(V1_CONST)
PRED = {"v1": P_V1}
tuned = np.full(N, np.nan)
PICKP = {}
for y in ALLY:
    pk = picks[str(y)] if str(y) in picks else picks["full"]
    PICKP[y] = pk
    tuned[SL[y]] = pred_of(pk)[SL[y]]
PRED["v1t"] = tuned
tuned_full = pred_of(FULLPK)

# ── benchmarks: v0 (committed, chain), Last+HFA, CFBD Elo, closing line ──────────────────────
N0 = len(Z["margin"])
ZC = np.load(EVC1 / "cr1" / "cr1_preds.npz", allow_pickle=True)
assert (ZC["margin"] == margin[:N0]).all() and (ZC["season"] == season[:N0]).all()
v0_chain = run_chain([SBY[y] for y in [2013] + ALLY], L1_V0)           # starts at the 2013 seed, as CR-1
v0_pred = np.concatenate([v0_chain[y]["pred"] for y in ALLY])
d_v0 = float(np.abs(v0_pred[:N0] - ZC["pred_v0"]).max())
log(f"v0 rebuilt vs CR-1 pred_v0 (2014-2025): max {d_v0:.1e}")
home = (~np.concatenate([ZC["neutral"].astype(bool), [bool(g["is_neutral"]) for g in g26]])).astype(float)
prior_diff = np.zeros(N)
for y in ALLY:
    s = SBY[y]
    prev = v0_chain[y - 1]["ratings"]
    hid = [s.team_ids[i] for i in s.home[s.eval_rows]]
    aid = [s.team_ids[i] for i in s.away[s.eval_rows]]
    prior_diff[SL[y]] = [prev.get(h_, 0.0) - prev.get(a_, 0.0) for h_, a_ in zip(hid, aid)]
gids = np.concatenate([ZC["game"], [int(g["espn_id"]) for g in g26]])
elo = {int(e): (h_, a_) for e, h_, a_ in q("select g.espn_id, e.home_pregame_elo, e.away_pregame_elo from cfb_cfbdgameelo e join cfb_cfbgame g on g.id = e.game_id where g.season >= 2014")}
elo_diff = np.array([(elo[int(e)][0] - elo[int(e)][1]) if int(e) in elo and elo[int(e)][0] is not None and elo[int(e)][1] is not None else np.nan for e in gids])


def ols(X, y_):
    c, *_ = np.linalg.lstsq(X, y_, rcond=None)
    return c


def mapped(feat, y):
    """CR-1's rule: OLS of margin on [feat, home] over the other counted seasons' FBS-v-FBS games (all counted for 2020 / 2026)."""
    tm = fb & np.isin(season, FOLDS[y]) & ~np.isnan(feat)
    X = np.column_stack([feat, home])
    c = ols(X[tm], margin[tm])
    return X[SL[y]] @ c


last_pred = np.full(N, np.nan)
elo_pred = np.full(N, np.nan)
for y in ALLY:
    last_pred[SL[y]] = mapped(prior_diff, y)
    elo_pred[SL[y]] = mapped(elo_diff, y)
d_last = float(np.nanmax(np.abs(last_pred[:N0] - ZC["pred_last"])))
d_elo = float(np.nanmax(np.abs(elo_pred[:N0] - ZC["pred_elo_cfbd"])))
log(f"Last+HFA rebuilt vs CR-1: max {d_last:.1e}; CFBD Elo rebuilt vs CR-1: max {d_elo:.1e}; elo nan 2026 {int(np.isnan(elo_diff[m26]).sum())}")
# take CR-1's own arrays for 2014-2025 where they differ at float32 precision
PRED["v0"] = v0_pred
PRED["last"] = last_pred
PRED["elo"] = elo_pred
PRED["line"] = -spread
assert (np.abs(-spread[:N0] - (-ZC["spread_med"])) < 1e-6)[~np.isnan(spread[:N0])].all()
for k_ in ("last", "elo"):
    pass

# ── sigma and probabilities (CR-1's rule) ────────────────────────────────────────────────────
def fold_pred_for_sigma(name, y):
    if name == "v1t":
        return pred_of(PICKP[y])
    return PRED[name]


SIG = {}


def sigma(name):
    if name in SIG:
        return SIG[name]
    sg = np.full(N, np.nan)
    for y in ALLY:
        pr = fold_pred_for_sigma(name, y)
        tm = fb & np.isin(season, FOLDS[y]) & ~np.isnan(pr)
        s_fb = np.std((margin - pr)[tm])
        tm2 = ~fb & np.isin(season, FOLDS[y]) & ~np.isnan(pr)
        s_o = np.std((margin - pr)[tm2]) if tm2.any() else s_fb
        sg[SL[y]] = np.where(fb[SL[y]], s_fb, s_o)
    SIG[name] = sg
    return sg


def prob(name):
    return win_prob(PRED[name], sigma(name))


def met(mask, k):
    ok = mask & ~np.isnan(PRED[k])
    if ok.sum() == 0:
        return None
    e = margin[ok] - PRED[k][ok]
    pr = np.clip(prob(k)[ok], 1e-6, 1 - 1e-6)
    return {"n": int(ok.sum()), "mae": float(np.mean(np.abs(e))), "bias": float(np.mean(-e)), "brier": float(np.mean((pr - won[ok]) ** 2))}


def paired(mask, a, b):
    ok = mask & ~np.isnan(PRED[a]) & ~np.isnan(PRED[b])
    n = int(ok.sum())
    if n < 3:
        return None
    d = np.abs(margin[ok] - PRED[a][ok]) - np.abs(margin[ok] - PRED[b][ok])
    db = (prob(a)[ok] - won[ok]) ** 2 - (prob(b)[ok] - won[ok]) ** 2
    return {"n": n, "d_mae": float(d.mean()), "se": float(d.std(ddof=1) / np.sqrt(n)), "d_brier": float(db.mean()), "se_brier": float(db.std(ddof=1) / np.sqrt(n))}


def block(mask, a, b, seasons_):
    ds = [float(np.mean(np.abs(margin[mask & (season == y)] - PRED[a][mask & (season == y)]) - np.abs(margin[mask & (season == y)] - PRED[b][mask & (season == y)])))
          for y in seasons_ if (mask & (season == y)).sum() > 1]
    return {"mean": float(np.mean(ds)), "se": float(np.std(ds, ddof=1) / np.sqrt(len(ds))), "better": int(sum(d < 0 for d in ds)), "seasons": len(ds)}


PHN = ["wk0-2", "wk3-5", "wk6-9", "wk10+", "ccg", "bowl", "cfp"]
MODELS = ["v1", "v1t"]
ALLM = ["v0", "v1", "v1t", "last", "elo", "line"]
SEA = [y for y in ALLY]
RES = {"requests": cfbd.requests_made, "replication": {"v1_vs_cr3b_pred_base": dd, "v0_vs_cr1": d_v0, "last_vs_cr1": d_last, "elo_vs_cr1": d_elo},
       "v1_const": V1_CONST, "gamma": GAM, "mc": {k: MCF[k] for k in ("w", "c", "kappa", "k")},
       "tune": {"profile": PROFILE, "top": TOPCFG, "obj_v1": OBJ_V1, "rounds": ROUNDS, "final_grid": {k: list(v) for k, v in GRID.items()}, "picks": picks, "interior": interior, "edge": edge, "n_configs": len(CFG)}}
for tag, mk in (("fb", fb), ("fcs", ~fb)):
    RES[f"pooled_{tag}"] = {k: met(CT & mk, k) for k in ALLM}
    RES[f"phase_{tag}"] = {p: {k: met(CT & mk & (PH_ == p), k) for k in ALLM} for p in PHN}
    RES[f"season_{tag}"] = {str(y): {k: met((season == y) & mk, k) for k in ALLM} for y in SEA}
    RES[f"week_{tag}"] = {str(wk): {k: met(CT & mk & (week == wk), k) for k in ["v0", "v1", "v1t", "line"]} for wk in range(0, 16) if (CT & mk & (week == wk)).any()}
    RES[f"p_vs_v0_pooled_{tag}"] = {k: paired(CT & mk, k, "v0") for k in ("v1", "v1t")}
    RES[f"p_vs_v0_phase_{tag}"] = {k: {p: paired(CT & mk & (PH_ == p), k, "v0") for p in PHN} for k in ("v1", "v1t")}
    RES[f"p_vs_v0_season_{tag}"] = {k: {str(y): paired((season == y) & mk, k, "v0") for y in SEA} for k in ("v1", "v1t")}
    RES[f"block_vs_v0_{tag}"] = {k: block(CT & mk, k, "v0", CNT) for k in ("v1", "v1t")}
RES["p_v1t_vs_v1"] = {"pooled": paired(CT & fb, "v1t", "v1"), "block": block(CT & fb, "v1t", "v1", CNT),
                      "season": {str(y): paired((season == y) & fb, "v1t", "v1") for y in SEA}, "phase": {p: paired(CT & fb & (PH_ == p), "v1t", "v1") for p in PHN},
                      "c2026": paired(m26 & fb, "v1t", "v1")}
# weeks 0-2 vs last season's rating and CFBD Elo; all phases vs those for context
RES["vs_bench_phase"] = {k: {b: {p: paired(CT & fb & (PH_ == p), k, b) for p in PHN} for b in ("last", "elo")} for k in ("v0", "v1", "v1t")}
RES["wk02_vs_bench"] = {k: {b: paired(CT & fb & (PH_ == "wk0-2"), k, b) for b in ("last", "elo")} for k in ("v0", "v1", "v1t")}
RES["wk02_vs_bench_2026"] = {k: {b: paired(m26 & fb & (PH_ == "wk0-2"), k, b) for b in ("last", "elo")} for k in ("v0", "v1", "v1t")}
RES["wk02_vs_bench_season"] = {k: {b: {str(y): paired((season == y) & fb & (PH_ == "wk0-2"), k, b) for y in SEA} for b in ("last", "elo")} for k in ("v1", "v1t")}
# gap to the line, same games
hl = ~np.isnan(spread)
RES["line_gap_pooled"] = {k: paired(CT & fb & hl, k, "line") for k in ("v0", "v1", "v1t", "elo", "last")}
RES["line_gap_phase"] = {k: {p: paired(CT & fb & hl & (PH_ == p), k, "line") for p in PHN} for k in ("v0", "v1", "v1t")}
RES["line_gap_season"] = {k: {str(y): paired((season == y) & fb & hl, k, "line") for y in SEA} for k in ("v0", "v1", "v1t")}
RES["line_mae_pooled"] = met(CT & fb & hl, "line")
RES["line_have"] = {str(y): float(hl[(season == y) & fb].mean()) for y in SEA}
# 2026 and 2020 apart
RES["c2026"] = {"vs_v0": {k: paired(m26 & fb, k, "v0") for k in ("v1", "v1t")}, "phase": {k: {p: paired(m26 & fb & (PH_ == p), k, "v0") for p in PHN[:5]} for k in ("v1", "v1t")},
                "line_gap": {k: paired(m26 & fb & hl, k, "line") for k in ("v0", "v1", "v1t")}}
# clauses
cl = {}
for k in MODELS:
    pw = RES["p_vs_v0_pooled_fb"][k]
    bl = RES["block_vs_v0_fb"][k]
    ph = {p: RES["p_vs_v0_phase_fb"][k][p] for p in PHN}
    worse = [p for p, x in ph.items() if x and x["n"] >= 30 and x["d_mae"] > x["se"]]
    wl = RES["wk02_vs_bench"][k]
    cl[k] = {"c1_pooled_gt_2se": bool(pw["d_mae"] < -2 * pw["se"]), "c1_seasons_better": bl["better"], "c1_seasons_ok": bool(bl["better"] >= 9),
             "c1": bool(pw["d_mae"] < -2 * pw["se"] and bl["better"] >= 9), "c2_phases_worse": worse, "c2_wk02_beats_last": bool(wl["last"]["d_mae"] < 0),
             "c2_wk02_beats_elo": bool(wl["elo"]["d_mae"] < 0), "c2": bool(not worse and wl["last"]["d_mae"] < 0 and wl["elo"]["d_mae"] < 0),
             "c4_interior": (interior if k == "v1t" else True)}
RES["clauses"] = cl
# reference: Brier, deciles
ok = CT & fb
RES["brier_season"] = {k: {str(y): met((season == y) & fb, k)["brier"] for y in CNT} for k in ALLM}
RES["brier_wins"] = {f"{k}>elo": int(sum(RES["brier_season"][k][str(y)] < RES["brier_season"]["elo"][str(y)] for y in CNT)) for k in ("v0", "v1", "v1t", "line")}
RES["brier_paired_elo"] = {k: paired(CT & fb, k, "elo") for k in ("v0", "v1", "v1t")}
RES["deciles"] = {}
for k in ("v0", "v1", "v1t", "elo", "line"):
    okk = ok & ~np.isnan(PRED[k])
    RES["deciles"][k] = deciles(prob(k)[okk], margin[okk], True)
json.dump(RES, open(OUT_DIR / "l1v1_report.json", "w"), indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
np.savez_compressed(OUT_DIR / "l1v1_preds.npz", season=season, phase=PH_, week=week, fbs_both=fb, margin=margin, game=gids,
                    **{f"pred_{k}": PRED[k].astype(np.float32) for k in ALLM}, pred_v1t_full=tuned_full.astype(np.float32))
log("clauses", {k: {kk: v for kk, v in c.items() if kk in ("c1", "c2", "c4_interior", "c1_seasons_better", "c2_phases_worse")} for k, c in cl.items()}, "| requests", cfbd.requests_made)
