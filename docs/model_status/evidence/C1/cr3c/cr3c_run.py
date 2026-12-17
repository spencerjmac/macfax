"""CR-3c: FCS handling for L1, on the CR-3a harness. Read-only DB; CFBD cache only.

Run from backend/ with OMP_NUM_THREADS=1:
    python ../docs/model_status/evidence/C1/cr3c/cr3c_run.py OUT_DIR
Inputs (committed): evidence/C1/cr1/cr1_preds.npz (game order, phases, closing line), evidence/C1/cr3a/cr3a_preds.npz
(CR-3a baseline predictions, replication check). Baseline = v0 + HFA prior (a). No benchmark table is loaded.
"""
import json
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

BACKEND = Path(os.getcwd())
load_dotenv(BACKEND / ".env")
load_dotenv(BACKEND / ".env.local", override=True)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
sys.path.insert(0, str(BACKEND))
import django  # noqa: E402

django.setup()
import numpy as np  # noqa: E402

from cfb.l1 import L1_V0, build_season, run_chain, win_prob  # noqa: E402
from cfb.management.commands.cfb_backtest_l1 import load_games  # noqa: E402
from cfb.providers.cfbd import CFBDClient  # noqa: E402

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
EV = Path(__file__).resolve().parents[1]
SEASONS = list(range(2014, 2026))
COUNTED = [y for y in SEASONS if y != 2020]
TRAIN = {y: [t for t in COUNTED if t != y] for y in SEASONS}
PH = ["wk0-2", "wk3-5", "wk6-9", "wk10+", "ccg", "bowl", "cfp"]
INF = float("inf")
T0 = time.time()


def log(*a):
    print(f"[{time.time() - T0:6.0f}s]", *a, flush=True)


cfbd = CFBDClient(max_calls=0, api_key="cache-only")
games = load_games(cfbd, with_benchmarks=False)
seasons = [build_season(y, games[y], (lambda g: True) if y in SEASONS else None) for y in [2013] + SEASONS]
SBY = {s.year: s for s in seasons}
Z = np.load(EV / "cr1" / "cr1_preds.npz", allow_pickle=True)
Z3 = np.load(EV / "cr3a" / "cr3a_preds.npz", allow_pickle=True)
season, margin, fb, phase, week = Z["season"], Z["margin"].astype(float), Z["fbs_both"], Z["phase"], Z["week"]
N = len(margin)
SL = {y: np.flatnonzero(season == y) for y in SEASONS}
NFB = {y: int(fb[SL[y]].sum()) for y in SEASONS}
NX = {y: int((~fb[SL[y]]).sum()) for y in SEASONS}
spread = Z["spread_med"].astype(float)
won = (margin > 0).astype(float)
cm = np.isin(season, COUNTED)
gid = np.concatenate([SBY[y].game_ids[SBY[y].eval_rows] for y in SEASONS])
assert (gid == Z["game"]).all()
log("loaded", N, "rows; FBS-v-FCS", int((~fb).sum()), "requests", cfbd.requests_made)

# ── chains ─────────────────────────────────────────────────────────────────────────────────────
_chain = {}


def chain(hfa=("last", INF), mode=None, k=None, team=False, w=1.0):
    key = (hfa, mode, k, team, w)
    if key not in _chain:
        ch = run_chain(seasons, L1_V0, hfa_mode=hfa[0], hfa_k=hfa[1], fcs_mode=mode, fcs_k=k, fcs_team=team, fcs_weight=w)
        pred = np.concatenate([ch[y]["pred"] for y in SEASONS])
        err = np.abs(margin - pred)
        sums = {"fb": {y: float(err[SL[y]][fb[SL[y]]].sum()) for y in SEASONS},
                "x": {y: float(err[SL[y]][~fb[SL[y]]].sum()) for y in SEASONS}}
        _chain[key] = (pred, ch, sums)
    return _chain[key]


V0 = dict(hfa=(None, None))
pv0, chv0, _ = chain(**V0)
pb, chb, _ = chain()
rep0 = float(np.abs(pv0 - Z["pred_v0"]).max())
repb = float(np.abs(pb - Z3["pred_a"]).max())
log(f"replication: v0 vs CR-1 {rep0:.1e}; baseline vs CR-3a (a) {repb:.1e}")
assert rep0 < 1e-3 and repb < 1e-3

PRED, SIGMA = {"line": -spread}, {}
CFG = {}


def set_pred(name, cfg_of):
    pr, sg = np.zeros(N), np.zeros(N)
    for y in SEASONS:
        cfg = cfg_of(y)
        p, _, _ = chain(**cfg)
        pr[SL[y]] = p[SL[y]]
        tm = np.isin(season, TRAIN[y])
        sfb = np.std(margin[tm & fb] - p[tm & fb])
        sx = np.std(margin[tm & ~fb] - p[tm & ~fb])
        sg[SL[y]] = np.where(fb[SL[y]], sfb, sx)
    PRED[name], SIGMA[name] = pr, sg
    CFG[name] = {str(y): {k: (list(v) if isinstance(v, tuple) else v) for k, v in cfg_of(y).items()} for y in SEASONS}


def prob(k):
    return win_prob(PRED[k], SIGMA[k])


def met(mask, k):
    ok = mask & ~np.isnan(PRED[k])
    if ok.sum() == 0:
        return None
    e = margin[ok] - PRED[k][ok]
    out = {"n": int(ok.sum()), "mae": float(np.mean(np.abs(e))), "bias": float(np.mean(-e)),
           "su": float(np.mean(np.where(PRED[k][ok] == 0, 0.5, np.sign(PRED[k][ok]) == np.sign(margin[ok]))))}
    if k != "line":
        p = np.clip(prob(k)[ok], 1e-6, 1 - 1e-6)
        out["brier"] = float(np.mean((p - won[ok]) ** 2))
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


def block_paired(mask, a, b):
    ds = [float(np.mean(np.abs(margin[mask & (season == y)] - PRED[a][mask & (season == y)]) - np.abs(margin[mask & (season == y)] - PRED[b][mask & (season == y)])))
          for y in COUNTED if (mask & (season == y)).sum()]
    return {"mean": float(np.mean(ds)), "se": float(np.std(ds, ddof=1) / np.sqrt(len(ds))), "better": int(sum(d < 0 for d in ds)), "seasons": len(ds)}


set_pred("v0", lambda y: V0)
set_pred("base", lambda y: dict())

# ── tuning (nested LOSO on pooled FBS-v-FCS all-weeks MAE) ──────────────────────────────────
def obj_of(cfg_fn, train):
    den = sum(NX[t] for t in train)
    return sum(chain(**cfg_fn)[2]["x"][t] for t in train) / den


def tune(values, make, edge_low, widen, label, stop):
    """values: grid list. make(v, y) -> chain kwargs for held-out/fold y (y = None: full sample).
    edge_low: the value meaning 'no change'. widen(values) -> new value or None."""
    rounds = []
    values = list(values)
    while True:
        fold = {}
        for y in SEASONS:
            o = {v: obj_of(make(v, y), TRAIN[y]) for v in values}
            fold[y] = min(o, key=o.get)
        of = {v: obj_of(make(v, None), COUNTED) for v in values}
        full = min(of, key=of.get)
        picks = set(fold.values()) | {full}
        top = max(values) if label == "k" else min(values)
        edge = sorted(v for v in picks if v == edge_low or v == top)
        rounds.append({"grid": list(values), "full": full, "fold": {str(y): fold[y] for y in SEASONS}, "edge": edge, "mae_full": {str(v): of[v] for v in values}})
        log(f"tune {label}: grid {values[0]:g}..{values[-1]:g}, full {full:g}, folds {sorted(picks)}, edge {edge}")
        nv = widen(values)
        if not edge or top not in edge or nv is None or stop(nv):
            return fold, full, rounds
        values.append(nv)
        values.sort()


def mk_a(team):
    def make(v, y, kmap=None):
        return dict(mode="last", k=v, team=team) if v > 0 else dict()
    return make


KG = [0.0, 5.0, 10.0, 25.0, 50.0, 100.0, 200.0, 400.0, 800.0]
ka_fold, ka_full, ka_rounds = tune(KG, lambda v, y: mk_a(False)(v, y), 0.0, lambda g: max(g) * 2, "k", lambda nv: nv > 102400)
set_pred("a", lambda y: mk_a(False)(ka_fold[y], y))
set_pred("b", lambda y: mk_a(True)(ka_fold[y], y))
set_pred("c", lambda y: dict(mode="pooled", k=INF))

# ── step 1 report pieces ────────────────────────────────────────────────────────────────────
cuts = {"fcs": cm & ~fb, "fcs_ex2014": cm & ~fb & (season != 2014), "fb": cm & fb, "fb_ex2014": cm & fb & (season != 2014),
        "fcs_2020": (season == 2020) & ~fb, "fb_2020": (season == 2020) & fb}
VARS = ["a", "b", "c"]


def verdict(v, interior, ref="base"):
    px = paired(cm & ~fb, v, ref)
    pf = paired(cm & fb, v, ref)
    ph = {p: paired(cm & fb & (phase == p), v, ref) for p in PH}
    x_ok = px["d_mae"] < -2 * px["se"]
    f_ok = pf["d_mae"] <= pf["se"]
    bad = [p for p in PH if ph[p] and ph[p]["n"] >= 30 and ph[p]["d_mae"] > ph[p]["se"]]
    return {"fcs": px, "fb": pf, "fb_phase": ph, "fcs_gt_2se": bool(x_ok), "fb_pooled_ok": bool(f_ok), "fb_phases_worse": bad,
            "interior": bool(interior), "pass": bool(x_ok and f_ok and not bad and interior)}


edge_a = [v for v in set(ka_fold.values()) | {ka_full} if v == 0.0 or v == max(ka_rounds[-1]["grid"])]
VD = {"a": verdict("a", not edge_a), "b": verdict("b", not edge_a), "c": verdict("c", True)}
log("verdicts a-c", {v: (VD[v]["pass"], round(VD[v]["fcs"]["d_mae"], 3), round(VD[v]["fcs"]["se"], 3)) for v in VARS})

# (d): base = best passing of a-c by FBS-v-FCS MAE, else best overall
fm = {v: met(cm & ~fb, v)["mae"] for v in VARS}
pool = [v for v in VARS if VD[v]["pass"]] or VARS
d_base = min(pool, key=lambda v: fm[v])
tied = [v for v in pool if v == d_base or abs(paired(cm & ~fb, v, d_base)["d_mae"]) <= paired(cm & ~fb, v, d_base)["se"]]
d_base = [v for v in "cabd" if v in tied][0] if len(tied) > 1 else d_base          # simplest of the tied (c < a < b)
log("(d) base:", d_base, "(passing set", pool, "tied", tied, ")")


def mk_d(v, wv, y):
    if v == "a":
        c = mk_a(False)(ka_fold[y] if y is not None else ka_full, y)
    elif v == "b":
        c = mk_a(True)(ka_fold[y] if y is not None else ka_full, y)
    else:
        c = dict(mode="pooled", k=INF)
    return dict(c, w=wv)


WG = [1.0, 0.75, 0.5, 0.35, 0.25, 0.15, 0.1]
kd_fold, kd_full, kd_rounds = tune(WG, lambda wv, y: mk_d(d_base, wv, y), 1.0, lambda g: min(g) / 2, "w", lambda nv: nv < 0.01)
set_pred("d", lambda y: mk_d(d_base, kd_fold[y], y))
edge_d = [v for v in set(kd_fold.values()) | {kd_full} if v == 1.0 or v == min(kd_rounds[-1]["grid"])]
VD["d"] = verdict("d", not edge_d and (d_base == "c" or not edge_a))
VD["d"]["base_variant"] = d_base
log("verdict d", VD["d"]["pass"], round(VD["d"]["fcs"]["d_mae"], 3), "w picks", sorted(set(kd_fold.values())))

passing = [v for v in "abcd" if VD[v]["pass"]]
cand = None
if passing:
    mm = {v: met(cm & ~fb, v)["mae"] for v in passing}
    best = min(passing, key=lambda v: mm[v])
    tie = [v for v in passing if v == best or abs(paired(cm & ~fb, v, best)["d_mae"]) <= paired(cm & ~fb, v, best)["se"]]
    cand = [v for v in "cabd" if v in tie][0]
    CAND_TIE = tie
else:
    CAND_TIE = []
log("passing", passing, "tied", CAND_TIE, "candidate", cand)
ALL = ["v0", "base", "a", "b", "c", "d", "line"]

# ── metrics ────────────────────────────────────────────────────────────────────────────────
R = {"replication": {"v0": rep0, "base_vs_cr3a": repb}, "n": int(N), "requests": cfbd.requests_made,
     "verdict": VD, "candidate": cand, "tied": CAND_TIE, "d_base": d_base, "passing": passing,
     "k": {"fold": {str(y): ka_fold[y] for y in SEASONS}, "full": ka_full, "rounds": ka_rounds},
     "w": {"fold": {str(y): kd_fold[y] for y in SEASONS}, "full": kd_full, "rounds": kd_rounds},
     "cfg": CFG}
R["pooled"] = {c: {k: met(m, k) for k in ALL} for c, m in cuts.items()}
for cls, mk in (("fcs", ~fb), ("fb", fb)):
    R[f"phase_{cls}"] = {p: {k: met(cm & mk & (phase == p), k) for k in ALL} for p in PH}
    R[f"season_{cls}"] = {str(y): {k: met((season == y) & mk, k) for k in ALL} for y in SEASONS}
    R[f"season_phase_{cls}"] = {str(y): {p: {k: met((season == y) & mk & (phase == p), k) for k in ["base"] + VARS + ["d", "line"]} for p in PH[:4]} for y in SEASONS}
R["paired"] = {}
for v in ["a", "b", "c", "d"]:
    R["paired"][v] = {
        "fcs": paired(cm & ~fb, v, "base"), "fcs_block": block_paired(cm & ~fb, v, "base"),
        "fb": paired(cm & fb, v, "base"), "fb_block": block_paired(cm & fb, v, "base"),
        "fcs_ex2014": paired(cm & ~fb & (season != 2014), v, "base"), "fb_ex2014": paired(cm & fb & (season != 2014), v, "base"),
        "fcs_2020": paired((season == 2020) & ~fb, v, "base"), "fb_2020": paired((season == 2020) & fb, v, "base"),
        "fcs_phase": {p: paired(cm & ~fb & (phase == p), v, "base") for p in PH},
        "fb_phase": {p: paired(cm & fb & (phase == p), v, "base") for p in PH},
        "fcs_season": {str(y): paired((season == y) & ~fb, v, "base") for y in SEASONS},
        "fb_season": {str(y): paired((season == y) & fb, v, "base") for y in SEASONS}}
R["paired_base_vs_v0"] = {"fcs": paired(cm & ~fb, "base", "v0"), "fb": paired(cm & fb, "base", "v0"),
                          "fcs_phase": {p: paired(cm & ~fb & (phase == p), "base", "v0") for p in PH},
                          "fb_phase": {p: paired(cm & fb & (phase == p), "base", "v0") for p in PH}}
hl = ~np.isnan(spread)
R["gap_line"] = {k: {"fcs": paired(cm & ~fb & hl, k, "line"), "fb": paired(cm & fb & hl, k, "line"),
                     "fcs_phase": {p: paired(cm & ~fb & hl & (phase == p), k, "line") for p in PH[:4]}} for k in ["v0", "base", "a", "b", "c", "d"]}

# straight-up and calibration for FBS-v-FCS (deciles of FBS win probability)
def fcs_deciles(k):
    m = cm & ~fb
    pp = prob(k)[m]
    o = np.argsort(pp, kind="stable")
    return [{"n": int(len(b)), "pred": float(pp[b].mean()), "obs": float(won[m][b].mean())} for b in np.array_split(o, 5)]


R["fcs_quintiles"] = {k: fcs_deciles(k) for k in ["base", "a", "b", "c", "d"]}

# ── FCS level path by week ───────────────────────────────────────────────────────────────────
def lvl_rows(cfg, key):
    ch = chain(**cfg)[1]
    return np.concatenate([ch[y][key] for y in SEASONS])


def cfg_full(v):
    if v == "base":
        return dict()
    if v == "v0":
        return V0
    if v in ("a", "b"):
        return mk_a(v == "b")(ka_full, None)
    if v == "c":
        return dict(mode="pooled", k=INF)
    return mk_d(d_base, kd_full, None)


wkv = sorted(set(week[cm].tolist()))
LV = {}
for v in ["v0", "base", "a", "c", "d"]:
    used, target = lvl_rows(cfg_full(v), "lvl_eval"), lvl_rows(cfg_full(v), "lvl_target")
    LV[v] = {"used": {str(w): float(used[cm & (week == w)].mean()) for w in wkv if (cm & (week == w)).any()},
             "target": {str(w): float(target[cm & (week == w)].mean()) for w in wkv if (cm & (week == w)).any()},
             "season": {str(y): {str(w): float(used[(season == y) & (week == w)].mean()) for w in (1, 2, 3, 5, 8, 12) if ((season == y) & (week == w)).any()} for y in SEASONS}}
R["lvl_path"] = LV
R["lvl_final"] = {str(y): {"free_final": chv0[y]["lvl_free_final"], "prior": chain(**cfg_full("a"))[1][y]["lvl_prior"]} for y in [2013] + SEASONS}
R["lvl_week_n"] = {str(w): int((cm & ~fb & (week == w)).sum()) for w in wkv}

# ── step 1: week-1 FBS-v-FCS bias decomposition against the hindsight fit ────────────────────
def decompose(cfg, sel):
    """Rows `sel` (FBS home, FCS away). Terms are means of (used - hindsight) pieces; hindsight = v0's final-cutoff fit of the season."""
    ch = chain(**cfg)[1]
    terms = {"hfa": [], "home": [], "level": [], "dev": [], "hind": [], "bias": [], "ncut": [], "actual": [], "pred": []}
    for y in SEASONS:
        s = SBY[y]
        rows = SL[y][sel[SL[y]]]
        loc = rows - SL[y][0]
        er = s.eval_rows[loc]
        pos = {k: i for i, k in enumerate(ch[y]["cuts"])}
        ci = np.array([pos[k] for k in s.eval_cut[loc]], dtype=int)
        B = ch[y]["beta"][ci]
        H = chv0[y]["beta"][-1]
        h, a = s.home[er], s.away[er]
        nn = (~s.neutral[er]).astype(float)
        ar = np.arange(len(er))
        t_hfa = (B[:, 0] - H[0]) * nn
        t_home = B[ar, 2 + h] - H[2 + h]
        t_lvl = -(B[:, 1] - H[1])
        t_dev = -(B[ar, 2 + a] - H[2 + a])
        hp = H[2 + h] - (H[2 + a] + H[1]) + H[0] * nn
        pr = B[ar, 2 + h] - (B[ar, 2 + a] + B[:, 1]) + B[:, 0] * nn
        for k_, v_ in (("hfa", t_hfa), ("home", t_home), ("level", t_lvl), ("dev", t_dev), ("hind", hp - margin[rows]),
                       ("bias", pr - margin[rows]), ("ncut", s.eval_cut[loc].astype(float)), ("actual", margin[rows]), ("pred", pr)):
            terms[k_].append(v_)
    T = {k: np.concatenate(v) for k, v in terms.items()}
    assert np.allclose(T["hfa"] + T["home"] + T["level"] + T["dev"] + T["hind"], T["bias"], atol=1e-6)
    return T


def summarize(T, mask=None):
    m = np.ones(len(T["bias"]), bool) if mask is None else mask
    if m.sum() == 0:
        return None
    out = {"n": int(m.sum())}
    for k in ("actual", "pred", "bias", "hfa", "home", "level", "dev", "hind"):
        out[k] = float(T[k][m].mean())
    out["gap"] = out["home"] + out["level"] + out["dev"]
    return out


sel1 = cm & ~fb & (week == 1)
selwk02 = cm & ~fb & (phase == "wk0-2")
BIN = [("first day (no game before)", 0, 0), ("1-30 games before", 1, 30), ("31-100", 31, 100), ("101-300", 101, 300), (">300", 301, 10 ** 6)]
dec = {}
for nm, cfg in (("v0", V0), ("base", dict())):
    row = {}
    for sname, sel in (("week1", sel1), ("wk0-2", selwk02), ("all_fcs", cm & ~fb)):
        T = decompose(cfg, sel)
        row[sname] = {"all": summarize(T), "bins": {b[0]: summarize(T, (T["ncut"] >= b[1]) & (T["ncut"] <= b[2])) for b in BIN}}
    dec[nm] = row
R["decomp"] = dec
# CR-0's week-1 number for reference
R["week1_cr0_check"] = {"n": int(sel1.sum()), "v0_bias": float(np.mean(PRED["v0"][sel1] - margin[sel1]))}

json.dump(R, open(OUT / "cr3c_report.json", "w"), indent=1)
np.savez_compressed(OUT / "cr3c_preds.npz", season=season, game=Z["game"], phase=phase, week=week, fbs_both=fb, margin=margin,
                    **{f"pred_{k}": PRED[k].astype(np.float32) for k in PRED})
log("done; requests", cfbd.requests_made)
