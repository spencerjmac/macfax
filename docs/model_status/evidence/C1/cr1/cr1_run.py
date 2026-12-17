"""CR-1: extend the CR-0 every-week harness. Read-only DB; CFBD cache only (0 network requests).

Run from backend/ with OMP_NUM_THREADS=1:
    python ../docs/model_status/evidence/C1/cr1/cr1_run.py OUT_DIR [WORK_DIR]
WORK_DIR (default ~/macfax-runs/cfb-cr1) holds the grid cache (not committed).

Predictors, all as-of (a game is predicted from games dated strictly before its Eastern date), every game 2014-2025:
  v0 committed   cfb.l1 with L1_V0, unchanged
  v0 retuned     cfb.l1, constants picked per held-out season on the other counted seasons' FBS-v-FBS games, ALL weeks
  HFA only       margin = h * home                        (h: OLS on the other counted seasons)
  last + HFA     margin = a * (last season's v0 rating diff) + h * home
  SRS            uncapped least squares, no prior (cfb.baselines.SRS)
  Elo (own)      538-style Elo with margin multiplier, K and carryover tuned in nested LOSO, diff mapped to points
  CFBD Elo       CFBD pregame Elo mapped to points (benchmark table; reference)
  Line (median)  -spread, median over providers, every season;  Line (consensus) where present
"""
import itertools
import json
import multiprocessing as mp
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

from cfb.baselines import SRS, elo_run  # noqa: E402
from cfb.l1 import L1_V0, build_season, deciles, run_chain, win_prob  # noqa: E402
from cfb.management.commands.cfb_backtest_l1 import load_games, playoff_flags  # noqa: E402
from cfb.models import CFBGame  # noqa: E402
from cfb.providers.cfbd import CFBDClient  # noqa: E402

SEASONS = list(range(2014, 2026))
COUNTED = [y for y in SEASONS if y != 2020]
OUT = Path(sys.argv[1])
WORK = Path(sys.argv[2]) if len(sys.argv) > 2 else Path.home() / "macfax-runs/cfb-cr1"
OUT.mkdir(parents=True, exist_ok=True)
WORK.mkdir(parents=True, exist_ok=True)
T0 = time.time()


def log(*a):
    print(f"[{time.time() - T0:6.0f}s]", *a, flush=True)


cfbd = CFBDClient(max_calls=0, api_key="cache-only")
games = load_games(cfbd)                       # with_benchmarks=True: CFBD Elo for the benchmark only
games_nb = load_games(cfbd, with_benchmarks=False)
playoff = playoff_flags(cfbd)

# ── 2. Closing line: one rule for every season ──────────────────────────────────────────────
line_med, line_cons, line_old, line_nprov = {}, {}, {}, {}
for season in SEASONS:
    for row in cfbd.get("/lines", {"year": season, "seasonType": "both"}):
        sp = [(ln.get("provider") or "", float(ln["spread"])) for ln in row.get("lines") or [] if ln.get("spread") is not None]
        if not sp:
            continue
        gid = int(row["id"])
        vals = [v for _, v in sp]
        cons = [v for p, v in sp if p.lower() == "consensus"]
        line_med[gid] = float(np.median(vals))
        line_nprov[gid] = len(vals)
        if cons:
            line_cons[gid] = cons[0]
        line_old[gid] = cons[0] if cons else line_med[gid]       # the V0-2 / CR-0 rule
log("lines", len(line_med), "median;", len(line_cons), "consensus;", "requests", cfbd.requests_made)

# ── seasons, every game an eval row ────────────────────────────────────────────────────────
seasons = [build_season(y, games[y], (lambda g: True) if y in SEASONS else None) for y in [2013] + SEASONS]
ot_ids = {e: len(ls or []) > 4 for e, ls in CFBGame.objects.filter(season__in=SEASONS).values_list("espn_id", "home_line_scores")}
rows = {k: [] for k in ("season", "game", "week", "phase", "fbs_both", "neutral", "margin", "elo_diff", "ot")}
for s in seasons:
    if s.year not in SEASONS:
        continue
    for r in s.eval_rows:
        g = s.games[r]
        rows["season"].append(s.year)
        rows["game"].append(g["espn_id"])
        rows["week"].append(g["week"] if g["season_type"] == "regular" else 99)
        rows["phase"].append("ccg" if g["is_conference_title"] else "cfp" if g["espn_id"] in playoff else
                             "bowl" if g["season_type"] == "postseason" else
                             "wk0-2" if g["week"] <= 2 else "wk3-5" if g["week"] <= 5 else
                             "wk6-9" if g["week"] <= 9 else "wk10+")
        rows["fbs_both"].append(g["home_level"] == "fbs" and g["away_level"] == "fbs")
        rows["neutral"].append(bool(g["is_neutral"]))
        rows["margin"].append(g["home_points"] - g["away_points"])
        eh, ea = g.get("elo_h"), g.get("elo_a")
        rows["elo_diff"].append(eh - ea if eh is not None and ea is not None else np.nan)
        rows["ot"].append(ot_ids.get(g["espn_id"], False))
D = {k: np.array(v) for k, v in rows.items()}
season, margin, fb = D["season"], D["margin"].astype(float), D["fbs_both"]
home = (~D["neutral"]).astype(float)
N = len(margin)
spread_med = np.array([line_med.get(int(g), np.nan) for g in D["game"]])
spread_cons = np.array([line_cons.get(int(g), np.nan) for g in D["game"]])
spread_old = np.array([line_old.get(int(g), np.nan) for g in D["game"]])
n_prov = np.array([line_nprov.get(int(g), 0) for g in D["game"]])
log("eval rows", N, "FBS-v-FBS", int(fb.sum()))

# rows per season slice (concatenation order of seasons)
SL = {y: np.flatnonzero(season == y) for y in SEASONS}
TRAIN = {y: [t for t in COUNTED if t != y] for y in SEASONS}
S_BY_YEAR = {s.year: s for s in seasons}


def chain_concat(params):
    ch = run_chain(seasons, params)
    return np.concatenate([ch[y]["pred"] for y in SEASONS]), ch


def abs_sums(pred):
    """per-season sum of |err| on FBS-v-FBS rows and their counts."""
    err = np.abs(margin - pred)
    return [float(err[SL[y]][fb[SL[y]]].sum()) for y in SEASONS]


NFB = [int(fb[SL[y]].sum()) for y in SEASONS]


def job(params):
    pred, _ = chain_concat(params)
    return json.dumps(params, sort_keys=True), abs_sums(pred)


# ── 4. v0 re-tuned on every week, nested LOSO, grid widened until the pick is interior ───────────
CACHE = WORK / "grid_cache.json"
cache = json.load(open(CACHE)) if CACHE.exists() else {}
DIMS = {"lam": [0.5, 1.0, 2.0, 3.0, 4.0, 6.0, 8.0, 12.0, 16.0, 24.0, 32.0],
        "kappa": [0.4, 0.55, 0.7, 0.85, 1.0, 1.15],
        "cap": [14.0, 21.0, 28.0, 35.0, 50.0, 100.0],
        "lam_fcs": [0.5, 2.0, 8.0, 32.0]}
NO_CAP = 100.0      # >= the largest margin in the data (79): "uncapped" is a limit, not a grid edge
EXTEND = {"lam": (0.25, 0.125, 48.0, 64.0, 96.0), "kappa": (0.25, 1.3, 1.5), "cap": (7.0, 10.0),
          "lam_fcs": (0.125, 128.0, 512.0)}


def grid_points():
    keys = list(DIMS)
    return [dict(zip(keys, v)) for v in itertools.product(*(DIMS[k] for k in keys))]


def run_grid():
    todo = [p for p in grid_points() if json.dumps(p, sort_keys=True) not in cache]
    log("grid:", len(grid_points()), "points,", len(todo), "to run")
    if todo:
        with mp.get_context("fork").Pool(min(8, os.cpu_count())) as pool:
            for i, (k, sums) in enumerate(pool.imap_unordered(job, todo, chunksize=4)):
                cache[k] = sums
                if i % 200 == 0:
                    log("  done", i, "of", len(todo))
        json.dump(cache, open(CACHE, "w"))


def objective(train):
    idx = [SEASONS.index(t) for t in train]
    den = sum(NFB[i] for i in idx)
    pts = grid_points()
    val = np.array([sum(cache[json.dumps(p, sort_keys=True)][i] for i in idx) / den for p in pts])
    return pts, val


def edges(p):
    out = []
    for k, v in p.items():
        vals = sorted(DIMS[k])
        if k == "cap" and v == NO_CAP:
            continue
        if v == vals[0] or v == vals[-1]:
            out.append(k)
    return out


rounds = []
for rnd in range(6):
    run_grid()
    picks = {}
    for y in SEASONS:
        pts, val = objective(TRAIN[y])
        picks[y] = pts[int(np.argmin(val))]
    pts, val = objective(COUNTED)
    full = pts[int(np.argmin(val))]
    bad = sorted({k for p in list(picks.values()) + [full] for k in edges(p)})
    rounds.append({"round": rnd, "dims": {k: list(v) for k, v in DIMS.items()}, "edge_dims": bad, "full": full})
    log("round", rnd, "full pick", full, "edge dims", bad)
    if not bad:
        break
    nxt = False
    for k in bad:
        vals = sorted(DIMS[k])
        hits_lo = any(p[k] == vals[0] for p in list(picks.values()) + [full])
        hits_hi = any(p[k] == vals[-1] for p in list(picks.values()) + [full])
        for cand in EXTEND[k]:
            if (hits_lo and cand < vals[0]) or (hits_hi and cand > vals[-1]):
                DIMS[k] = sorted(set(DIMS[k]) | {cand})
                nxt = True
                break
    if not nxt:
        break
run_grid()
picks = {y: objective(TRAIN[y])[0][int(np.argmin(objective(TRAIN[y])[1]))] for y in SEASONS}
pts, val_full = objective(COUNTED)
full = pts[int(np.argmin(val_full))]
order = np.argsort(val_full)
top = [{"params": pts[i], "pooled_mae": float(val_full[i])} for i in order[:15]]
committed_key = json.dumps(L1_V0, sort_keys=True)
committed_in_grid = committed_key in cache
log("tuned picks", {y: picks[y] for y in SEASONS})

# predictions of committed, of each distinct fold pick, and of the full-sample pick
pred_cache = {}


def preds_for(params):
    k = json.dumps(params, sort_keys=True)
    if k not in pred_cache:
        pred_cache[k] = chain_concat(params)
    return pred_cache[k]


v0_pred, v0_chain = preds_for(L1_V0)
tuned_pred = np.zeros(N)
sig = {}
for y in SEASONS:
    p, _ = preds_for(picks[y])
    tuned_pred[SL[y]] = p[SL[y]]
full_pred, _ = preds_for(full)
srs_pred, _ = chain_concat(SRS)
log("v0, tuned, SRS preds done")

# ── 3. baselines, as-of, LOSO-mapped ──────────────────────────────────────────────────────
prior_diff = np.zeros(N)
for y in SEASONS:
    prev = v0_chain[y - 1]["ratings"]
    hid = np.array([S_BY_YEAR[y].team_ids[i] for i in S_BY_YEAR[y].home])
    aid = np.array([S_BY_YEAR[y].team_ids[i] for i in S_BY_YEAR[y].away])
    prior_diff[SL[y]] = [prev.get(h, 0.0) - prev.get(a, 0.0) for h, a in zip(hid, aid)]


def ols(X, y):
    c, *_ = np.linalg.lstsq(X, y, rcond=None)
    return c


PRED = {"v0": v0_pred, "v0_tuned": tuned_pred, "srs": srs_pred}
SIGMA = {k: np.full(N, np.nan) for k in ("v0", "v0_tuned", "srs", "hfa", "last", "elo_own", "elo_cfbd", "line_med", "line_cons")}
COEF = {}
for k in ("hfa", "last", "elo_own", "elo_cfbd"):
    PRED[k] = np.full(N, np.nan)

# Elo (own): grid, nested LOSO pick of (K, carryover), diff mapped to points on the training seasons
ELO_K = [4.0, 8.0, 12.0, 16.0, 24.0, 32.0, 48.0, 64.0]
ELO_C = [0.3, 0.45, 0.6, 0.75, 0.9, 1.0]
ELO_EXT = {"K": (2.0, 1.0, 96.0, 128.0), "C": (0.15, 0.0)}
elo_pre = {}


def elo_pre_for(K, C):
    if (K, C) not in elo_pre:
        r = elo_run(seasons, K, C)
        elo_pre[(K, C)] = np.concatenate([r[y] for y in SEASONS])
    return elo_pre[(K, C)]


def elo_fold(train, pre):
    m = fb & np.isin(season, train)
    X = np.column_stack([pre, home])
    c = ols(X[m], margin[m])
    return c, float(np.mean(np.abs(margin[m] - X[m] @ c)))


elo_rounds = []
for rnd in range(4):
    grid = list(itertools.product(ELO_K, ELO_C))
    fold_pick = {}
    for y in SEASONS:
        best = min(grid, key=lambda kc: elo_fold(TRAIN[y], elo_pre_for(*kc))[1])
        fold_pick[y] = best
    full_pick = min(grid, key=lambda kc: elo_fold(COUNTED, elo_pre_for(*kc))[1])
    bad = []
    for p in list(fold_pick.values()) + [full_pick]:
        if p[0] in (min(ELO_K), max(ELO_K)):
            bad.append("K")
        if p[1] in (min(ELO_C), max(ELO_C)) and p[1] != 1.0:
            bad.append("carry")
        if p[1] == min(ELO_C):
            bad.append("carry")
    bad = sorted(set(bad))
    elo_rounds.append({"round": rnd, "K": list(ELO_K), "C": list(ELO_C), "edge": bad, "full": full_pick})
    log("elo round", rnd, "full", full_pick, "edge", bad)
    if not bad:
        break
    lo_k = any(p[0] == min(ELO_K) for p in list(fold_pick.values()) + [full_pick])
    hi_k = any(p[0] == max(ELO_K) for p in list(fold_pick.values()) + [full_pick])
    lo_c = any(p[1] == min(ELO_C) for p in list(fold_pick.values()) + [full_pick])
    if lo_k:
        ELO_K = sorted(set(ELO_K) | {min(ELO_K) / 2})
    if hi_k:
        ELO_K = sorted(set(ELO_K) | {max(ELO_K) * 1.5})
    if lo_c:
        ELO_C = sorted(set(ELO_C) | {max(min(ELO_C) - 0.15, 0.0)})
    if not (lo_k or hi_k or lo_c):
        break

for y in SEASONS:
    K, C = fold_pick[y]
    pre = elo_pre_for(K, C)
    c, _ = elo_fold(TRAIN[y], pre)
    X = np.column_stack([pre, home])
    PRED["elo_own"][SL[y]] = (X @ c)[SL[y]]
    COEF.setdefault("elo_own", {})[y] = {"K": K, "carry": C, "a": float(c[0]), "h": float(c[1])}
log("elo (own) done")

for y in SEASONS:
    tm = fb & np.isin(season, TRAIN[y])
    sl = SL[y]
    for k, X in (("hfa", home[:, None]), ("last", np.column_stack([prior_diff, home])),
                 ("elo_cfbd", np.column_stack([D["elo_diff"], home]))):
        ok = tm & ~np.isnan(X).any(axis=1)
        c = ols(X[ok], margin[ok])
        PRED[k][sl] = X[sl] @ c            # NaN features (CFBD Elo missing) propagate to NaN
        COEF.setdefault(k, {})[y] = c.tolist()
PRED["line_med"] = -spread_med
PRED["line_cons"] = -spread_cons
PRED["line_old"] = -spread_old

# sigma: SD of the training seasons' residuals (FBS-v-FBS), per predictor and fold
for k in ("v0", "hfa", "last", "srs", "elo_own", "elo_cfbd", "line_med", "line_cons"):
    for y in SEASONS:
        tm = fb & np.isin(season, TRAIN[y]) & ~np.isnan(PRED[k])
        SIGMA[k][SL[y]] = np.std(margin[tm] - PRED[k][tm])
for y in SEASONS:
    # tuned v0: residuals of the SAME picked constants on the training seasons
    p, _ = preds_for(picks[y])
    tm = fb & np.isin(season, TRAIN[y])
    SIGMA["v0_tuned"][SL[y]] = np.std(margin[tm] - p[tm])
PROB = {k: np.where(np.isnan(PRED[k]), np.nan, win_prob(np.nan_to_num(PRED[k]), SIGMA[k])) for k in SIGMA}
won = (margin > 0).astype(float)
NAMES = {"v0": "v0 (committed)", "v0_tuned": "v0 re-tuned, all weeks", "hfa": "HFA only", "last": "Last-season rating + HFA",
         "srs": "SRS (uncapped LS)", "elo_own": "Elo (own, tuned)", "elo_cfbd": "CFBD Elo (benchmark)",
         "line_med": "Closing line (median)", "line_cons": "Closing line (consensus)"}
KEYS = list(NAMES)

np.savez_compressed(OUT / "cr1_preds.npz", season=season, game=D["game"], week=D["week"], phase=D["phase"].astype(str),
                    fbs_both=fb, neutral=D["neutral"], margin=margin, spread_med=spread_med, spread_cons=spread_cons,
                    spread_old=spread_old, n_prov=n_prov, **{f"pred_{k}": PRED[k].astype(np.float32) for k in PRED},
                    **{f"sigma_{k}": SIGMA[k].astype(np.float32) for k in SIGMA})
log("saved preds")


# ── metrics ────────────────────────────────────────────────────────────────────────────────
def met(mask, k):
    ok = mask & ~np.isnan(PRED[k])
    if ok.sum() == 0:
        return None
    e = margin[ok] - PRED[k][ok]
    out = {"n": int(ok.sum()), "mae": float(np.mean(np.abs(e))), "rmse": float(np.sqrt(np.mean(e ** 2))),
           "bias": float(np.mean(-e)), "su": float(np.mean(np.where(PRED[k][ok] == 0, 0.5, np.sign(PRED[k][ok]) == np.sign(margin[ok]))))}
    if k in PROB and not np.isnan(PROB[k][ok]).any():
        p = np.clip(PROB[k][ok], 1e-6, 1 - 1e-6)
        out["brier"] = float(np.mean((p - won[ok]) ** 2))
        out["logloss"] = float(-np.mean(won[ok] * np.log(p) + (1 - won[ok]) * np.log(1 - p)))
    return out


def paired(mask, a, b, brier=True):
    """mean over games of (|err_a| - |err_b|) and Brier difference, with 1 SE per game; negative = a better."""
    ok = mask & ~np.isnan(PRED[a]) & ~np.isnan(PRED[b])
    n = int(ok.sum())
    if n < 3:
        return None
    d = np.abs(margin[ok] - PRED[a][ok]) - np.abs(margin[ok] - PRED[b][ok])
    out = {"n": n, "d_mae": float(d.mean()), "se_mae": float(d.std(ddof=1) / np.sqrt(n))}
    if brier and a in PROB and b in PROB and not np.isnan(PROB[a][ok]).any() and not np.isnan(PROB[b][ok]).any():
        db = (PROB[a][ok] - won[ok]) ** 2 - (PROB[b][ok] - won[ok]) ** 2
        out["d_brier"] = float(db.mean())
        out["se_brier"] = float(db.std(ddof=1) / np.sqrt(n))
    return out


def block_paired(mask, a, b):
    """season-block version: per-season mean differences over `mask`, SE across seasons."""
    ds = []
    for y in COUNTED:
        m = mask & (season == y) & ~np.isnan(PRED[a]) & ~np.isnan(PRED[b])
        if m.sum():
            ds.append(np.mean(np.abs(margin[m] - PRED[a][m]) - np.abs(margin[m] - PRED[b][m])))
    return {"mean": float(np.mean(ds)), "se": float(np.std(ds, ddof=1) / np.sqrt(len(ds))), "seasons": len(ds)} if len(ds) > 2 else None


PH = ["wk0-2", "wk3-5", "wk6-9", "wk10+", "ccg", "bowl", "cfp"]
cm = np.isin(season, COUNTED)
haveline = ~np.isnan(spread_med)
common = cm & fb & haveline & ~np.isnan(PRED["elo_cfbd"])      # games every predictor can score
R = {"n_games": int(N), "n_fbs": int(fb.sum()), "common_n": int(common.sum())}
GAP_VS = "line_med"
lastv = {}

# the whole set of cuts, for each predictor: pooled, per season, per phase, week
def cuts(mask_fn):
    return {k: met(mask_fn, k) for k in KEYS}


R["pooled"] = cuts(cm & fb)
R["pooled_common"] = cuts(common)
R["pooled_with_2020"] = cuts(np.isin(season, SEASONS) & fb)
R["y2020"] = cuts((season == 2020) & fb)
R["per_season"] = {str(y): cuts((season == y) & fb) for y in SEASONS}
R["phase"] = {p: cuts(cm & fb & (D["phase"] == p)) for p in PH}
R["phase_2020"] = {p: cuts((season == 2020) & fb & (D["phase"] == p)) for p in PH}
R["season_phase"] = {str(y): {p: cuts((season == y) & fb & (D["phase"] == p)) for p in PH} for y in SEASONS}
R["week"] = {str(w): cuts(cm & fb & (D["week"] == w)) for w in sorted(set(D["week"][cm & fb].tolist()))}
# FBS-v-FCS apart
R["fcs_pooled"] = cuts(cm & ~fb)
R["fcs_phase"] = {p: cuts(cm & ~fb & (D["phase"] == p)) for p in PH}
R["fcs_season"] = {str(y): cuts((season == y) & ~fb) for y in SEASONS}
R["fcs_week"] = {str(w): cuts(cm & ~fb & (D["week"] == w)) for w in sorted(set(D["week"][cm & ~fb].tolist())) if w <= 6}
# paired vs committed v0 and vs the line
FOCUS = [k for k in KEYS]
for nm, mask in (("pooled", cm & fb), ("y2020", (season == 2020) & fb), ("fcs_pooled", cm & ~fb)):
    R[f"paired_v0_{nm}"] = {k: paired(mask, k, "v0") for k in FOCUS if k != "v0"}
    R[f"gap_line_{nm}"] = {k: paired(mask, k, GAP_VS) for k in FOCUS if k != GAP_VS}
R["paired_elo_pooled"] = {k: paired(cm & fb, k, "elo_cfbd") for k in ("v0", "v0_tuned", "elo_own", "line_med", "last", "srs")}
R["paired_tuned_phase"] = {p: {k: paired(cm & fb & (D["phase"] == p), "v0_tuned", k) for k in ("last", "elo_cfbd", "elo_own", "v0")} for p in PH}
R["paired_v0_phase_vs"] = {p: {k: paired(cm & fb & (D["phase"] == p), "v0", k) for k in ("last", "elo_cfbd", "elo_own")} for p in PH}
R["paired_v0_block"] = {k: block_paired(cm & fb, k, "v0") for k in FOCUS if k != "v0"}
R["gap_line_block"] = {k: block_paired(cm & fb, k, GAP_VS) for k in FOCUS if k != GAP_VS}
R["paired_v0_season"] = {str(y): {k: paired((season == y) & fb, k, "v0") for k in FOCUS if k != "v0"} for y in SEASONS}
R["gap_line_season"] = {str(y): {k: paired((season == y) & fb, k, GAP_VS) for k in FOCUS if k != GAP_VS} for y in SEASONS}
R["paired_v0_phase"] = {p: {k: paired(cm & fb & (D["phase"] == p), k, "v0") for k in FOCUS if k != "v0"} for p in PH}
R["gap_line_phase"] = {p: {k: paired(cm & fb & (D["phase"] == p), k, GAP_VS) for k in FOCUS if k != GAP_VS} for p in PH}
R["gap_line_phase_2020"] = {p: {k: paired((season == 2020) & fb & (D["phase"] == p), k, GAP_VS) for k in ("v0", "v0_tuned")} for p in PH}
R["gap_line_fcs_phase"] = {p: {k: paired(cm & ~fb & (D["phase"] == p), k, GAP_VS) for k in ("v0", "v0_tuned")} for p in PH}
R["gap_line_fcs_season"] = {str(y): {k: paired((season == y) & ~fb, k, GAP_VS) for k in ("v0", "v0_tuned")} for y in SEASONS}
R["paired_v0_fcs_phase"] = {p: {k: paired(cm & ~fb & (D["phase"] == p), k, "v0") for k in ("v0_tuned", "hfa", "last", "srs", "elo_own", "line_med")} for p in PH}
# season wins vs v0 / line / CFBD Elo (MAE, FBS-v-FBS, counted seasons)
def wins(a, b):
    out = []
    for y in COUNTED:
        m = (season == y) & fb & ~np.isnan(PRED[a]) & ~np.isnan(PRED[b])
        if m.sum() and np.mean(np.abs(margin[m] - PRED[a][m])) < np.mean(np.abs(margin[m] - PRED[b][m])):
            out.append(y)
    return out


def wins_brier(a, b):
    out = []
    for y in COUNTED:
        m = (season == y) & fb & ~np.isnan(PROB[a]) & ~np.isnan(PROB[b])
        if m.sum() and np.mean((PROB[a][m] - won[m]) ** 2) < np.mean((PROB[b][m] - won[m]) ** 2):
            out.append(y)
    return out


R["wins_mae"] = {f"{a}>{b}": wins(a, b) for a in ("v0", "v0_tuned", "elo_own", "srs") for b in ("v0", "elo_cfbd", "line_med", "last", "hfa", "elo_own", "srs") if a != b}
R["wins_brier"] = {f"{a}>{b}": wins_brier(a, b) for a in ("v0", "v0_tuned", "elo_own") for b in ("elo_cfbd", "v0", "line_med") if a != b}
# buckets (CR-0): |predicted margin|, v0 and v0 re-tuned, FBS-v-FBS and FCS
edges_b = [0, 3, 7, 14, 21, 28, 100]
R["bucket"] = {}
for k in ("v0", "v0_tuned"):
    for nm, sel in (("fbs", cm & fb), ("fcs", cm & ~fb)):
        for lo, hi in zip(edges_b[:-1], edges_b[1:]):
            m = sel & (np.abs(PRED[k]) >= lo) & (np.abs(PRED[k]) < hi)
            if m.sum() == 0:
                continue
            fav = np.sign(PRED[k][m])
            lm = m & haveline
            R["bucket"].setdefault(k, {}).setdefault(nm, {})[f"{lo}-{hi}"] = {
                "n": int(m.sum()), "mae": float(np.mean(np.abs(margin[m] - PRED[k][m]))),
                "fav_bias": float(np.mean(fav * (margin[m] - PRED[k][m]))),
                "su": float(np.mean(np.sign(PRED[k][m]) == np.sign(margin[m]))),
                "mae_line": float(np.mean(np.abs(margin[lm] - PRED["line_med"][lm]))) if lm.any() else None,
                "mae_k_on_line_games": float(np.mean(np.abs(margin[lm] - PRED[k][lm]))) if lm.any() else None}
# calibration, equal-count deciles, pooled FBS-v-FBS
R["calibration"] = {}
for k in ("v0", "v0_tuned", "elo_own", "elo_cfbd", "line_med"):
    ok = cm & fb & ~np.isnan(PROB[k])
    R["calibration"][k] = deciles(PROB[k][ok], margin[ok], True)
# Brier decomposition on the common set
def decomp(p, y, bins=10):
    order = np.argsort(p, kind="stable")
    rel = res = within = 0.0
    ybar = y.mean()
    for b in np.array_split(order, bins):
        pk, ok_ = p[b].mean(), y[b].mean()
        rel += len(b) * (pk - ok_) ** 2
        res += len(b) * (ok_ - ybar) ** 2
        within += float(np.sum((p[b] - pk) ** 2))
    n = len(p)
    return {"brier": float(np.mean((p - y) ** 2)), "rel": rel / n, "res": res / n, "unc": float(ybar * (1 - ybar)), "within": within / n}


R["decomp"] = {k: decomp(PROB[k][common], won[common]) for k in KEYS if not np.isnan(PROB[k][common]).any()}
# line rule diagnostics
R["line_rule"] = {}
for y in SEASONS:
    m = (season == y) & fb
    mc = m & ~np.isnan(spread_cons)
    R["line_rule"][str(y)] = {
        "n": int(m.sum()), "with_median": int((m & ~np.isnan(spread_med)).sum()), "with_consensus": int(mc.sum()),
        "mean_providers": float(np.mean(n_prov[m][n_prov[m] > 0])) if (n_prov[m] > 0).any() else None,
        "mae_median": float(np.nanmean(np.abs(margin[m] + spread_med[m]))),
        "mae_old_rule": float(np.nanmean(np.abs(margin[m] + spread_old[m]))),
        "mae_consensus": float(np.mean(np.abs(margin[mc] + spread_cons[mc]))) if mc.any() else None,
        "mae_median_on_consensus_games": float(np.mean(np.abs(margin[mc] + spread_med[mc]))) if mc.any() else None,
        "rule_changed_games": int(np.sum(np.abs(spread_old[m] - spread_med[m]) > 1e-9)),
        "mean_abs_med_minus_cons": float(np.mean(np.abs(spread_med[mc] - spread_cons[mc]))) if mc.any() else None}
cmL = cm & fb
R["line_rule_pooled"] = {"mae_median": float(np.mean(np.abs(margin[cmL] + spread_med[cmL]))),
                         "mae_old_rule": float(np.mean(np.abs(margin[cmL] + spread_old[cmL]))), "n": int(cmL.sum())}
# tuning report
R["tuning"] = {"rounds": rounds, "dims_final": {k: list(v) for k, v in DIMS.items()}, "full_pick": full,
               "fold_picks": {str(y): picks[y] for y in SEASONS}, "top15": top, "committed": L1_V0,
               "committed_in_grid": committed_in_grid,
               "committed_pooled_mae_allweeks": float(val_full[[json.dumps(p, sort_keys=True) for p in pts].index(committed_key)]) if committed_in_grid else None,
               "full_pick_pooled_mae_allweeks": float(val_full.min()),
               "sigma_tuned_by_fold": {str(y): float(SIGMA["v0_tuned"][SL[y][0]]) for y in SEASONS},
               "sigma_v0_by_fold": {str(y): float(SIGMA["v0"][SL[y][0]]) for y in SEASONS},
               "grid_size": len(pts)}
# the committed constants' rank in the all-weeks objective
if committed_in_grid:
    R["tuning"]["committed_rank"] = int(np.sum(val_full < R["tuning"]["committed_pooled_mae_allweeks"]) + 1)
R["elo_tuning"] = {"rounds": elo_rounds, "fold_picks": {str(y): {"K": fold_pick[y][0], "carry": fold_pick[y][1]} for y in SEASONS},
                   "full_pick": {"K": full_pick[0], "carry": full_pick[1]}, "hfa_elo": 65.0}
R["elo_tuning"]["grid_mae"] = {f"{K:g}|{C:g}": elo_fold(COUNTED, elo_pre_for(K, C))[1] for K, C in itertools.product(ELO_K, ELO_C)}
R["coef"] = COEF
# the isolation check: ratings from the benchmark-free loader equal those from the normal one
chk = run_chain([build_season(y, games_nb[y]) for y in sorted(games_nb) if y <= 2025], L1_V0)
chk2 = run_chain([build_season(y, games[y]) for y in sorted(games) if y <= 2025], L1_V0)
R["loader_isolation"] = {"max_abs_rating_diff": float(max(abs(chk[2025]["ratings"][t] - chk2[2025]["ratings"][t]) for t in chk2[2025]["ratings"])),
                         "elo_keys_in_nb": any("elo_h" in g for y in games_nb for g in games_nb[y]),
                         "elo_keys_in_normal": any("elo_h" in g for y in games for g in games[y])}
R["requests"] = cfbd.requests_made
json.dump(R, open(OUT / "cr1_report.json", "w"), indent=1, default=float)
log("done; requests", cfbd.requests_made)
