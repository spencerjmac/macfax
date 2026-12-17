"""CR-3a: home-field prior for L1 on the CR-1 every-week as-of harness. Read-only DB; CFBD cache only.

Run from backend/ with OMP_NUM_THREADS=1:
    python ../docs/model_status/evidence/C1/cr3a/cr3a_run.py OUT_DIR
Inputs from CR-1 (committed): evidence/C1/cr1/cr1_preds.npz (game order, phases, closing line, CR-1 predictions)
and cr1_report.json (re-tune fold picks). The chains are re-run here and must reproduce the CR-1 predictions.
No benchmark table is loaded (load_games(with_benchmarks=False)).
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
CR1 = Path(__file__).resolve().parents[1] / "cr1"
SEASONS = list(range(2014, 2026))
COUNTED = [y for y in SEASONS if y != 2020]
TRAIN = {y: [t for t in COUNTED if t != y] for y in SEASONS}
PH = ["wk0-2", "wk3-5", "wk6-9", "wk10+", "ccg", "bowl", "cfp"]
T0 = time.time()


def log(*a):
    print(f"[{time.time() - T0:6.0f}s]", *a, flush=True)


cfbd = CFBDClient(max_calls=0, api_key="cache-only")
games = load_games(cfbd, with_benchmarks=False)
seasons = [build_season(y, games[y], (lambda g: True) if y in SEASONS else None) for y in [2013] + SEASONS]
Z = np.load(CR1 / "cr1_preds.npz", allow_pickle=True)
C1R = json.load(open(CR1 / "cr1_report.json"))
season, margin, fb, phase, week = Z["season"], Z["margin"].astype(float), Z["fbs_both"], Z["phase"], Z["week"]
neutral = Z["neutral"]
N = len(margin)
SL = {y: np.flatnonzero(season == y) for y in SEASONS}
NFB = {y: int(fb[SL[y]].sum()) for y in SEASONS}
spread = Z["spread_med"].astype(float)
won = (margin > 0).astype(float)
cm = np.isin(season, COUNTED)
game_ids = np.concatenate([seasons[1 + SEASONS.index(y)].game_ids[seasons[1 + SEASONS.index(y)].eval_rows] for y in SEASONS])
assert (game_ids == Z["game"]).all(), "game order differs from CR-1"
log("loaded", N, "rows; requests", cfbd.requests_made)

TUNED = {y: C1R["tuning"]["fold_picks"][str(y)] for y in SEASONS}
TUNED_FULL = C1R["tuning"]["full_pick"]

# ── chains ───────────────────────────────────────────────────────────────────────────────────
_chain = {}


def chain(consts, mode=None, k=None):
    key = (json.dumps(consts, sort_keys=True), mode, k)
    if key not in _chain:
        ch = run_chain(seasons, consts, hfa_mode=mode, hfa_k=k)
        pred = np.concatenate([ch[y]["pred"] for y in SEASONS])
        hfa = np.concatenate([ch[y]["hfa_eval"] for y in SEASONS])
        err = np.abs(margin - pred)
        sums = {y: float(err[SL[y]][fb[SL[y]]].sum()) for y in SEASONS}
        _chain[key] = (pred, hfa, sums, ch)
    return _chain[key]


# replication check: the harness reproduces CR-1
p0, _, _, ch0 = chain(L1_V0)
rep = float(np.abs(p0 - Z["pred_v0"]).max())
pt = np.zeros(N)
for y in SEASONS:
    pt[SL[y]] = chain(TUNED[y])[0][SL[y]]
rep_t = float(np.abs(pt - Z["pred_v0_tuned"]).max())
log(f"replication: max |v0 - CR-1 v0| {rep:.2e} (float32 file), max |tuned - CR-1 tuned| {rep_t:.2e}")
assert rep < 1e-3 and rep_t < 1e-3

# ── metrics (same conventions as CR-1) ───────────────────────────────────────────────────────
PRED, SIGMA, HFA = {}, {}, {}


def set_pred(name, fold_cfg):
    """fold_cfg(y) -> (consts, mode, k). Held-out season y predicted by its own fold's configuration."""
    pr, hf, sg = np.zeros(N), np.zeros(N), np.zeros(N)
    for y in SEASONS:
        c, m, k = fold_cfg(y)
        p, h, _, _ = chain(c, m, k)
        pr[SL[y]], hf[SL[y]] = p[SL[y]], h[SL[y]]
        tm = fb & np.isin(season, TRAIN[y])
        sg[SL[y]] = np.std(margin[tm] - p[tm])
    PRED[name], HFA[name], SIGMA[name] = pr, hf, sg


def prob(name):
    return win_prob(PRED[name], SIGMA[name])


def met(mask, k):
    ok = mask & ~np.isnan(PRED[k])
    if ok.sum() == 0:
        return None
    e = margin[ok] - PRED[k][ok]
    p = np.clip(prob(k)[ok], 1e-6, 1 - 1e-6) if k != "line" else None
    out = {"n": int(ok.sum()), "mae": float(np.mean(np.abs(e))), "bias": float(np.mean(-e)),
           "su": float(np.mean(np.where(PRED[k][ok] == 0, 0.5, np.sign(PRED[k][ok]) == np.sign(margin[ok]))))}
    if p is not None:
        out["brier"] = float(np.mean((p - won[ok]) ** 2))
    return out


def paired(mask, a, b):
    """mean(|err_a| - |err_b|) and the Brier difference, 1 game SE; negative = a better."""
    ok = mask & ~np.isnan(PRED[a]) & ~np.isnan(PRED[b])
    n = int(ok.sum())
    if n < 3:
        return None
    d = np.abs(margin[ok] - PRED[a][ok]) - np.abs(margin[ok] - PRED[b][ok])
    out = {"n": n, "d_mae": float(d.mean()), "se": float(d.std(ddof=1) / np.sqrt(n))}
    if a != "line" and b != "line":
        db = (prob(a)[ok] - won[ok]) ** 2 - (prob(b)[ok] - won[ok]) ** 2
        out["d_brier"] = float(db.mean())
        out["se_brier"] = float(db.std(ddof=1) / np.sqrt(n))
    return out


def block_paired(mask, a, b):
    ds = []
    for y in COUNTED:
        m = mask & (season == y)
        if m.sum():
            ds.append(float(np.mean(np.abs(margin[m] - PRED[a][m]) - np.abs(margin[m] - PRED[b][m]))))
    return {"mean": float(np.mean(ds)), "se": float(np.std(ds, ddof=1) / np.sqrt(len(ds))), "better": int(sum(d < 0 for d in ds)), "seasons": len(ds)}


PRED["line"] = -spread
SIGMA["line"] = np.zeros(N)
set_pred("v0", lambda y: (L1_V0, None, None))
set_pred("retune", lambda y: (TUNED[y], None, None))

# ── step 1: re-tune vs v0 by phase; the working baseline ─────────────────────────────────────
base_cut = {"pooled": cm & fb, **{p: cm & fb & (phase == p) for p in PH}}
S1 = {c: paired(m, "retune", "v0") for c, m in base_cut.items()}
S1_block = block_paired(cm & fb, "retune", "v0")
S1_pass_pooled = S1["pooled"]["d_mae"] < -2 * S1["pooled"]["se"]
S1_worse = [p for p in PH if S1[p]["d_mae"] > 1 * S1[p]["se"]]
RETUNE_BASELINE = bool(S1_pass_pooled and not S1_worse)
log("step 1: re-tune - v0 pooled", S1["pooled"], "worse>1SE phases", S1_worse, "-> working baseline:", "retune" if RETUNE_BASELINE else "v0")
BASE = "retune" if RETUNE_BASELINE else "v0"
BASE_CONSTS = (lambda y: TUNED[y]) if RETUNE_BASELINE else (lambda y: L1_V0)
BASE_FULL = TUNED_FULL if RETUNE_BASELINE else L1_V0
set_pred("base", lambda y: (BASE_CONSTS(y), None, None))
assert np.allclose(PRED["base"], PRED[BASE])

# ── step 2: variants ─────────────────────────────────────────────────────────────────────────
set_pred("a", lambda y: (BASE_CONSTS(y), "last", float("inf")))


def tune_k(mode, consts_fn=None, full_consts=None):
    consts_fn = consts_fn or BASE_CONSTS
    full_consts = full_consts or BASE_FULL
    kgrid = [0.0, 10.0, 25.0, 50.0, 100.0, 200.0, 400.0, 800.0, 1600.0, 3200.0]
    rounds = []
    while True:
        def obj(consts_of, train):
            den = sum(NFB[t] for t in train)
            return {k: sum(chain(consts_of, mode if k > 0 else None, k if k > 0 else None)[2][t] for t in train) / den for k in kgrid}
        fold = {}
        for y in SEASONS:
            o = obj(consts_fn(y), TRAIN[y])
            fold[y] = min(o, key=o.get)
        ofull = obj(full_consts, COUNTED)
        full = min(ofull, key=ofull.get)
        picks = list(fold.values()) + [full]
        edge = [k for k in set(picks) if k == 0.0 or k == max(kgrid)]
        rounds.append({"kgrid": list(kgrid), "full": full, "folds": {str(y): fold[y] for y in SEASONS}, "edge": edge, "mae_full": ofull})
        log(f"k tuning {mode}: grid max {max(kgrid):g}, full pick {full:g}, fold picks {sorted(set(fold.values()))}, edge {edge}")
        if not edge or (edge == [0.0]) or max(kgrid) >= 102400:
            return fold, full, rounds
        kgrid.append(max(kgrid) * 2)


kfold_b, kfull_b, rounds_b = tune_k("last")
kfold_c, kfull_c, rounds_c = tune_k("mean3")


def kcfg(mode, kf, consts_fn=None):
    consts_fn = consts_fn or BASE_CONSTS

    def f(y):
        k = kf[y]
        return (consts_fn(y), mode if k > 0 else None, k if k > 0 else None)
    return f


set_pred("b", kcfg("last", kfold_b))
set_pred("c", kcfg("mean3", kfold_c))
VARS = ["a", "b", "c"]
ALL = ["v0", "retune", "base"] + VARS + ["line"]

# ── reports ──────────────────────────────────────────────────────────────────────────────────
R = {"n_games": int(N), "n_fbs": int(fb.sum()), "replication": {"v0": rep, "retune": rep_t}, "working_baseline": BASE,
     "step1": {"cuts": S1, "block": S1_block, "pass_pooled": bool(S1_pass_pooled), "phases_worse_gt_1se": S1_worse},
     "k": {"b": {"fold": {str(y): kfold_b[y] for y in SEASONS}, "full": kfull_b, "rounds": rounds_b},
           "c": {"fold": {str(y): kfold_c[y] for y in SEASONS}, "full": kfull_c, "rounds": rounds_c}},
     "sigma": {k: {str(y): float(SIGMA[k][SL[y]][0]) for y in SEASONS} for k in ("v0", "retune", "base") + tuple(VARS)}}
cuts_all = {"pooled": cm & fb, "pooled_ex2014": cm & fb & (season != 2014), "y2020": (season == 2020) & fb,
            "fcs": cm & ~fb, "fcs_2020": (season == 2020) & ~fb}
R["pooled"] = {c: {k: met(m, k) for k in ALL} for c, m in cuts_all.items()}
R["phase"] = {p: {k: met(cm & fb & (phase == p), k) for k in ALL} for p in PH}
R["phase_2020"] = {p: {k: met((season == 2020) & fb & (phase == p), k) for k in ALL} for p in PH}
R["season"] = {str(y): {k: met((season == y) & fb, k) for k in ALL} for y in SEASONS}
R["season_phase"] = {str(y): {p: {k: met((season == y) & fb & (phase == p), k) for k in ["base"] + VARS + ["line"]} for p in PH} for y in SEASONS}
R["fcs_phase"] = {p: {k: met(cm & ~fb & (phase == p), k) for k in ["base"] + VARS + ["line"]} for p in PH}

pw = {}
for v in VARS + ["retune"]:
    ref = "v0" if v == "retune" else "base"
    pw[v] = {"ref": ref,
             "pooled": paired(cm & fb, v, ref), "pooled_ex2014": paired(cm & fb & (season != 2014), v, ref),
             "block": block_paired(cm & fb, v, ref), "y2020": paired((season == 2020) & fb, v, ref),
             "fcs": paired(cm & ~fb, v, ref),
             "phase": {p: paired(cm & fb & (phase == p), v, ref) for p in PH},
             "season": {str(y): paired((season == y) & fb, v, ref) for y in SEASONS},
             "season_wk02": {str(y): paired((season == y) & fb & (phase == "wk0-2"), v, ref) for y in SEASONS}}
R["paired"] = pw
R["gap_line"] = {}
for k in ["v0", "retune", "base"] + VARS:
    hl = ~np.isnan(spread)
    R["gap_line"][k] = {"pooled": paired(cm & fb & hl, k, "line"), "phase": {p: paired(cm & fb & hl & (phase == p), k, "line") for p in PH},
                        "season": {str(y): paired((season == y) & fb & hl, k, "line") for y in SEASONS}}

# pass rule against the working baseline
verdict = {}
for v in VARS:
    d, ph = pw[v]["pooled"], pw[v]["phase"]
    pooled_ok = d["d_mae"] < -2 * d["se"]
    wk02_ok = ph["wk0-2"]["d_mae"] < -2 * ph["wk0-2"]["se"]
    worse = [p for p in PH if p != "wk0-2" and ph[p]["d_mae"] > ph[p]["se"]]
    kf = {"a": None, "b": kfold_b, "c": kfold_c}[v]
    edgek = None
    if kf is not None:
        rr = (rounds_b if v == "b" else rounds_c)[-1]
        edgek = [k for k in set(list(kf.values()) + [rr["full"]]) if k == 0.0 or k == max(rr["kgrid"])]
    interior = (not edgek) if kf is not None else True
    verdict[v] = {"pooled_gt_2se": bool(pooled_ok), "wk02_gt_2se": bool(wk02_ok), "other_phases_worse_gt_1se": worse,
                  "interior": bool(interior), "edge_k": edgek,
                  "pass": bool((pooled_ok or (wk02_ok and not worse)) and interior),
                  "pass_via": "pooled" if pooled_ok else ("wk0-2" if (wk02_ok and not worse) else None)}
R["verdict"] = verdict
passing = [v for v in VARS if verdict[v]["pass"]]
cand = None
if passing:
    m = {v: R["pooled"]["pooled"][v]["mae"] for v in passing}
    best = min(m.values())
    cand = [v for v in "abc" if v in m and m[v] <= best + 0.005][0]
R["candidate"] = cand
log("verdict", {v: (verdict[v]["pass"], verdict[v]["pass_via"]) for v in VARS}, "candidate", cand)

# Sensitivity (not part of the pre-registered verdict): the same variants on the re-tune constants
SENS = {}
if BASE != "retune":
    set_pred("rt_a", lambda y: (TUNED[y], "last", float("inf")))
    kf_rb, kfull_rb, rounds_rb = tune_k("last", lambda y: TUNED[y], TUNED_FULL)
    kf_rc, kfull_rc, rounds_rc = tune_k("mean3", lambda y: TUNED[y], TUNED_FULL)
    set_pred("rt_b", kcfg("last", kf_rb, lambda y: TUNED[y]))
    set_pred("rt_c", kcfg("mean3", kf_rc, lambda y: TUNED[y]))
    for v in ("rt_a", "rt_b", "rt_c"):
        SENS[v] = {"pooled": met(cm & fb, v), "vs_retune": paired(cm & fb, v, "retune"), "vs_v0": paired(cm & fb, v, "v0"),
                   "phase_vs_retune": {p: paired(cm & fb & (phase == p), v, "retune") for p in PH},
                   "phase": {p: met(cm & fb & (phase == p), v) for p in PH}}
    SENS["k"] = {"b": {"fold": {str(y): kf_rb[y] for y in SEASONS}, "full": kfull_rb}, "c": {"fold": {str(y): kf_rc[y] for y in SEASONS}, "full": kfull_rc}}
R["sensitivity_retune_base"] = SENS

# why early HFA is noisy: the share of FCS games among the non-neutral games before each early eval game
early = {}
for y in SEASONS:
    s_ = seasons[1 + SEASONS.index(y)]
    rows_ = s_.eval_rows
    wk_ = np.array([s_.games[r]["week"] for r in rows_])
    for w in (1, 2, 3, 6):
        sel = rows_[wk_ == w]
        if not len(sel):
            continue
        cut = int(s_.eval_cut[np.searchsorted(rows_, sel[0])])
        nn = ~s_.neutral[:cut]
        fcs_any = (s_.is_fcs[s_.home[:cut]] | s_.is_fcs[s_.away[:cut]])
        early[f"{y}:{w}"] = {"n_before_first": cut, "non_neutral": int(nn.sum()), "fcs_share_non_neutral": float((fcs_any & nn).sum() / max(nn.sum(), 1))}
R["early_cut"] = early

# HFA path (mean HFA used when predicting), by week; final free HFA and priors by season
wkvals = sorted(set(week[cm].tolist()))
R["hfa_week"] = {k: {str(w): float(HFA[k][cm & (week == w)].mean()) for w in wkvals if (cm & (week == w)).any()} for k in ["base"] + VARS}
R["hfa_week_n"] = {str(w): int((cm & (week == w)).sum()) for w in wkvals}
R["hfa_week_season"] = {k: {str(y): {str(w): float(HFA[k][(season == y) & (week == w)].mean()) for w in (1, 2, 3, 5, 8, 12) if ((season == y) & (week == w)).any()} for y in SEASONS} for k in ["base"] + VARS}
cb = chain(BASE_FULL)[3]
ca = chain(BASE_FULL, "last", float("inf"))[3]
cc = chain(BASE_FULL, "mean3", 1e12)[3]
R["hfa_final"] = {str(y): {"free_final": cb[y]["hfa_free_final"], "prior_last": ca[y]["hfa_prior"], "prior_mean3": cc[y]["hfa_prior"],
                           "free_final_v0_consts": ch0[y]["hfa_free_final"]} for y in [2013] + SEASONS}
# the first-game HFA: week-1 games, base vs variants (all weeks' first cutoff has no games before it)
R["first_cut_hfa"] = {k: {str(y): float(HFA[k][SL[y]][0]) for y in SEASONS} for k in ["base"] + VARS}

# calibration: Brier deciles (pooled) for base and winner/candidate
def decile_gaps(k):
    m = cm & fb
    p = prob(k)[m]
    o = np.argsort(p, kind="stable")
    rows = []
    for b in np.array_split(o, 10):
        rows.append({"n": int(len(b)), "pred": float(p[b].mean()), "obs": float(won[m][b].mean())})
    return rows


R["deciles"] = {k: decile_gaps(k) for k in ["base"] + VARS}
R["requests"] = cfbd.requests_made
json.dump(R, open(OUT / "cr3a_report.json", "w"), indent=1)
np.savez_compressed(OUT / "cr3a_preds.npz", season=season, game=Z["game"], phase=phase, week=week, fbs_both=fb, margin=margin,
                    **{f"pred_{k}": PRED[k].astype(np.float32) for k in PRED}, **{f"hfa_{k}": HFA[k].astype(np.float32) for k in ["base"] + VARS},
                    **{f"sigma_{k}": SIGMA[k].astype(np.float32) for k in ["v0", "retune", "base"] + VARS})
log("done; requests", cfbd.requests_made)
