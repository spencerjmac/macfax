"""CR-3c-2: FCS level held + FCS team priors (post-hoc variant), with a 2026 confirmation. Read-only DB; CFBD cache only.

Run from backend/ with OMP_NUM_THREADS=1:
    python ../docs/model_status/evidence/C1/cr3c2/cr3c2_run.py OUT_DIR
Inputs (committed): evidence/C1/cr1/cr1_preds.npz (2014-2025 game order, phases, closing line), evidence/C1/cr3c/cr3c_preds.npz
(CR-3c predictions, equivalence check). 2026 games come from the local DB; their cached closing lines from the CFBD cache.
No constants are tuned here. No benchmark table is loaded.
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
ALLY = SEASONS + [2026]
PH = ["wk0-2", "wk3-5", "wk6-9", "wk10+", "ccg", "bowl", "cfp"]
INF = float("inf")
T0 = time.time()


def log(*a):
    print(f"[{time.time() - T0:6.0f}s]", *a, flush=True)


cfbd = CFBDClient(max_calls=0, api_key="cache-only")
games = load_games(cfbd, with_benchmarks=False, seasons=ALLY)
seasons = [build_season(y, games[y], (lambda g: True) if y in ALLY else None) for y in [2013] + ALLY]
SBY = {s.year: s for s in seasons}
Z = np.load(EV / "cr1" / "cr1_preds.npz", allow_pickle=True)
Z3 = np.load(EV / "cr3c" / "cr3c_preds.npz", allow_pickle=True)
N0 = len(Z["margin"])
gid0 = np.concatenate([SBY[y].game_ids[SBY[y].eval_rows] for y in SEASONS])
assert (gid0 == Z["game"]).all()

# 2026 eval rows appended after the 2014-2025 rows
s26 = SBY[2026]
g26 = [s26.games[r] for r in s26.eval_rows]
playoff26 = {int(r["id"]) for r in cfbd.games(2026) if r.get("playoff")} if True else set()


def phase_of(g):
    return ("ccg" if g["is_conference_title"] else "cfp" if g["espn_id"] in playoff26 else "bowl" if g["season_type"] == "postseason" else
            "wk0-2" if g["week"] <= 2 else "wk3-5" if g["week"] <= 5 else "wk6-9" if g["week"] <= 9 else "wk10+")


season = np.concatenate([Z["season"], np.full(len(g26), 2026)])
margin = np.concatenate([Z["margin"].astype(float), [g["home_points"] - g["away_points"] for g in g26]])
fb = np.concatenate([Z["fbs_both"], [g["home_level"] == "fbs" and g["away_level"] == "fbs" for g in g26]])
phase = np.concatenate([Z["phase"].astype(str), [phase_of(g) for g in g26]])
week = np.concatenate([Z["week"], [g["week"] if g["season_type"] == "regular" else 99 for g in g26]])
line = {}
for row in cfbd.get("/lines", {"year": 2026, "seasonType": "both"}):
    sp = [float(ln["spread"]) for ln in row.get("lines") or [] if ln.get("spread") is not None]
    if sp:
        line[int(row["id"])] = float(np.median(sp))
spread = np.concatenate([Z["spread_med"].astype(float), [line.get(int(g["espn_id"]), np.nan) for g in g26]])
N = len(margin)
SL = {y: np.flatnonzero(season == y) for y in ALLY}
won = (margin > 0).astype(float)
cm = np.isin(season, COUNTED)
m26 = season == 2026
TRAIN = {y: [t for t in COUNTED if t != y] for y in SEASONS}
TRAIN[2026] = COUNTED
last26 = max(g["start_date"] for g in g26)
log("loaded", N, "rows; 2026:", int(m26.sum()), "FBS-v-FBS", int((m26 & fb).sum()), "FBS-v-FCS", int((m26 & ~fb).sum()),
    "last game", last26.date(), "lines 2026", int((~np.isnan(spread) & m26).sum()), "requests", cfbd.requests_made)

# ── chains ─────────────────────────────────────────────────────────────────────────────────────
_chain = {}


def chain(hfa=("last", INF), mode=None, k=None, team=False):
    key = (hfa, mode, k, team)
    if key not in _chain:
        ch = run_chain(seasons, L1_V0, hfa_mode=hfa[0], hfa_k=hfa[1], fcs_mode=mode, fcs_k=k, fcs_team=team)
        _chain[key] = (np.concatenate([ch[y]["pred"] for y in ALLY]), ch)
    return _chain[key]


CFG = {"v0": dict(hfa=(None, None)), "base": dict(), "bheld": dict(mode="last", k=INF, team=True)}
for k, c in CFG.items():
    chain(**c)
PRED, SIGMA = {"line": -spread}, {}
for name, c in CFG.items():
    p, _ = chain(**c)
    sg = np.zeros(N)
    for y in ALLY:
        tm = np.isin(season, TRAIN[y])
        sg[SL[y]] = np.where(fb[SL[y]], np.std(margin[tm & fb] - p[tm & fb]), np.std(margin[tm & ~fb] - p[tm & ~fb]))
    PRED[name], SIGMA[name] = p, sg
rep0 = float(np.abs(PRED["v0"][:N0] - Z["pred_v0"]).max())
repb = float(np.abs(PRED["base"][:N0] - Z3["pred_base"]).max())
repe = float(np.abs(PRED["bheld"][:N0] - Z3["pred_b"]).max())
repe_mean = float(np.abs(PRED["bheld"][:N0] - Z3["pred_b"]).mean())
log(f"replication: v0 vs CR-1 {rep0:.1e}; baseline vs CR-3c {repb:.1e}; (b-held) vs CR-3c (b) max {repe:.4f} mean {repe_mean:.5f}")
assert rep0 < 1e-3 and repb < 1e-3 and repe < 0.05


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


KS = ["v0", "base", "bheld", "line"]
R = {"replication": {"v0": rep0, "base": repb, "bheld_vs_cr3c_b_max": repe, "bheld_vs_cr3c_b_mean": repe_mean}, "requests": cfbd.requests_made,
     "n2026": {"all": int(m26.sum()), "fb": int((m26 & fb).sum()), "fcs": int((m26 & ~fb).sum()), "last_game": str(last26.date()),
               "first_game": str(min(g["start_date"] for g in g26).date()), "weeks": {str(w): int((m26 & (week == w)).sum()) for w in sorted(set(week[m26].tolist()))},
               "phases": {p: int((m26 & (phase == p)).sum()) for p in PH}, "lines": int((~np.isnan(spread) & m26).sum())}}

# 2014-2025 bar (post-hoc, not independent)
cuts = {"fcs": cm & ~fb, "fb": cm & fb, "fcs_ex2014": cm & ~fb & (season != 2014), "fb_ex2014": cm & fb & (season != 2014),
        "fcs_2020": (season == 2020) & ~fb, "fb_2020": (season == 2020) & fb}
R["pooled"] = {c: {k: met(m, k) for k in KS} for c, m in cuts.items()}
for cls, mk in (("fcs", ~fb), ("fb", fb)):
    R[f"phase_{cls}"] = {p: {k: met(cm & mk & (phase == p), k) for k in KS} for p in PH}
    R[f"season_{cls}"] = {str(y): {k: met((season == y) & mk, k) for k in KS} for y in ALLY}
    R[f"season_phase_{cls}"] = {str(y): {p: {k: met((season == y) & mk & (phase == p), k) for k in ["v0", "base", "bheld"]} for p in PH[:5]} for y in ALLY}
PW = {"fcs": paired(cm & ~fb, "bheld", "base"), "fcs_block": block_paired(cm & ~fb, "bheld", "base"),
      "fb": paired(cm & fb, "bheld", "base"), "fb_block": block_paired(cm & fb, "bheld", "base"),
      "fcs_ex2014": paired(cm & ~fb & (season != 2014), "bheld", "base"), "fb_ex2014": paired(cm & fb & (season != 2014), "bheld", "base"),
      "fcs_2020": paired((season == 2020) & ~fb, "bheld", "base"), "fb_2020": paired((season == 2020) & fb, "bheld", "base"),
      "fcs_phase": {p: paired(cm & ~fb & (phase == p), "bheld", "base") for p in PH},
      "fb_phase": {p: paired(cm & fb & (phase == p), "bheld", "base") for p in PH},
      "fcs_season": {str(y): paired((season == y) & ~fb, "bheld", "base") for y in ALLY},
      "fb_season": {str(y): paired((season == y) & fb, "bheld", "base") for y in ALLY}}
R["paired"] = PW
PWB = {"fcs": paired(cm & ~fb, "base", "v0"), "fb": paired(cm & fb, "base", "v0"),
       "fb_phase": {p: paired(cm & fb & (phase == p), "base", "v0") for p in PH}, "fcs_phase": {p: paired(cm & ~fb & (phase == p), "base", "v0") for p in PH}}
R["paired_base_vs_v0"] = PWB
x, f_, ph = PW["fcs"], PW["fb"], PW["fb_phase"]
bad = [p for p in PH if ph[p] and ph[p]["n"] >= 30 and ph[p]["d_mae"] > ph[p]["se"]]
R["bar_2014_2025"] = {"fcs_gt_2se": bool(x["d_mae"] < -2 * x["se"]), "fb_pooled_ok": bool(f_["d_mae"] <= f_["se"]), "fb_phases_worse": bad,
                      "pass": bool(x["d_mae"] < -2 * x["se"] and f_["d_mae"] <= f_["se"] and not bad)}
hl = ~np.isnan(spread)
R["gap_line"] = {k: {"fcs": paired(cm & ~fb & hl, k, "line"), "fb": paired(cm & fb & hl, k, "line")} for k in ["v0", "base", "bheld"]}

# 2026 confirmation
C = {}
for cls, mk in (("fcs", ~fb), ("fb", fb)):
    C[cls] = {"pooled": {k: met(m26 & mk, k) for k in KS},
              "bheld_vs_base": paired(m26 & mk, "bheld", "base"), "base_vs_v0": paired(m26 & mk, "base", "v0"), "bheld_vs_v0": paired(m26 & mk, "bheld", "v0"),
              "phase": {p: {k: met(m26 & mk & (phase == p), k) for k in KS} for p in PH[:5]},
              "phase_bheld_vs_base": {p: paired(m26 & mk & (phase == p), "bheld", "base") for p in PH[:5]},
              "phase_base_vs_v0": {p: paired(m26 & mk & (phase == p), "base", "v0") for p in PH[:5]},
              "gap_line": {k: paired(m26 & mk & hl, k, "line") for k in ["v0", "base", "bheld"]}}
cb = C["fcs"]["bheld_vs_base"]["d_mae"] <= 0 and C["fb"]["bheld_vs_base"]["d_mae"] <= 0
ca = C["fb"]["base_vs_v0"]["d_mae"] <= 0 and C["fb"]["phase_base_vs_v0"]["wk0-2"]["d_mae"] <= 0
C["confirmed_bheld"] = bool(cb)
C["confirmed_hfa_a"] = bool(ca)
R["c2026"] = C
log("bar 2014-2025", R["bar_2014_2025"], "| 2026 confirmed b-held", cb, "| 2026 confirmed HFA(a)", ca)

# level path by week (2014-2025 counted) and 2026
def lvl(cfg, key):
    ch = chain(**cfg)[1]
    return np.concatenate([ch[y][key] for y in ALLY])


wkv = sorted(set(week[cm].tolist()))
LP = {}
for k in ["v0", "base", "bheld"]:
    u = lvl(CFG[k], "lvl_eval")
    LP[k] = {"used": {str(w): float(u[cm & (week == w)].mean()) for w in wkv if (cm & (week == w)).any()},
             "used26": {str(w): float(u[m26 & (week == w)].mean()) for w in sorted(set(week[m26].tolist())) if (m26 & (week == w)).any()},
             "season": {str(y): {str(w): float(u[(season == y) & (week == w)].mean()) for w in (1, 2, 3, 5, 8, 12) if ((season == y) & (week == w)).any()} for y in ALLY}}
R["lvl_path"] = LP
chb = chain(**CFG["bheld"])[1]
chv = chain(**CFG["v0"])[1]
R["lvl_final"] = {str(y): {"free_final": chv[y]["lvl_free_final"], "prior": chb[y]["lvl_prior"]} for y in [2013] + ALLY}
# FCS team priors available: share of FCS opponents with a last-season deviation
cov = {}
for y in ALLY:
    s = SBY[y]
    prev = SBY.get(y - 1)
    if prev is None:
        continue
    fcs_now = {t for t, f in zip(s.team_ids, s.is_fcs) if f}
    fcs_prev = {t for t, f in zip(prev.team_ids, prev.is_fcs) if f}
    gm = [g for g in s.games if g["home_level"] != g["away_level"]]
    opp = [g["away_id"] if g["away_level"] != "fbs" else g["home_id"] for g in gm]
    cov[str(y)] = {"games": len(opp), "with_prior": int(sum(o in fcs_prev for o in opp)), "fcs_teams": len(fcs_now), "teams_with_prior": len(fcs_now & fcs_prev)}
R["prior_coverage"] = cov
# week-1 FBS-v-FCS bias, all and 2026
w1 = ~fb & (week == 1)
R["week1_fcs_bias"] = {k: {"cm": float(np.mean(PRED[k][cm & w1] - margin[cm & w1])), "y2026": float(np.mean(PRED[k][m26 & w1] - margin[m26 & w1])), "n_cm": int((cm & w1).sum()), "n_2026": int((m26 & w1).sum())} for k in ["v0", "base", "bheld"]}

json.dump(R, open(OUT / "cr3c2_report.json", "w"), indent=1)
np.savez_compressed(OUT / "cr3c2_preds.npz", season=season, phase=phase, week=week, fbs_both=fb, margin=margin, spread=spread,
                    **{f"pred_{k}": PRED[k].astype(np.float32) for k in PRED})
log("done; requests", cfbd.requests_made)
