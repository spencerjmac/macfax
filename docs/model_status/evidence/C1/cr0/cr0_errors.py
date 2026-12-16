"""CR-0 errors: CFB L1 v0 as-of predictions for EVERY game 2014-2025, with baselines. Read-only.

Run from the repo's backend dir (any worktree), with the project venv:
    python ../docs/model_status/evidence/C1/cr0/cr0_errors.py OUT_DIR

- DB read-only (CFBGame / CFBDGameElo through cfb_backtest_l1.load_games). CFBD: cache only
  (max_calls=0: any network request would raise; 0 made).
- Model: cfb.l1 with the committed constants L1_V0 for every season (no tuning here). Each game is predicted
  from games dated (US Eastern) strictly before its Eastern date, prior = previous season's final rating.
- Baselines are mapped to points on the training seasons (leave-one-season-out, 2020 never in training):
  CFBD pregame Elo, last season's final rating (the model's own prior), HFA only; closing line = -spread.
"""
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).resolve()
BACKEND = Path(os.getcwd())
load_dotenv(BACKEND / ".env")
load_dotenv(BACKEND / ".env.local", override=True)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
sys.path.insert(0, str(BACKEND))
import django  # noqa: E402

django.setup()
import numpy as np  # noqa: E402

from cfb.l1 import ET, L1_V0, build_season, deciles, metrics, run_chain, win_prob  # noqa: E402
from cfb.management.commands.cfb_backtest_l1 import closing_spreads, load_games, playoff_flags  # noqa: E402
from cfb.providers.cfbd import CFBDClient  # noqa: E402

SEASONS = list(range(2014, 2026))
COUNTED = [y for y in SEASONS if y != 2020]
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)

cfbd = CFBDClient(max_calls=0, api_key="cache-only")
games = load_games(cfbd)
playoff = playoff_flags(cfbd)
spreads = closing_spreads(cfbd)
print("network requests:", cfbd.requests_made, "cache hits:", cfbd.cache_hits)

from cfb.models import CFBGame  # noqa: E402
ot_ids = {e: len(ls or []) > 4 for e, ls in CFBGame.objects.filter(season__in=SEASONS).values_list("espn_id", "home_line_scores")}

# ── Every game is an eval game ───────────────────────────────────────────────
seasons = [build_season(y, games[y], (lambda g: True) if y in SEASONS else None) for y in [2013] + SEASONS]
chain = run_chain(seasons, L1_V0)

rows = defaultdict(list)
for s in seasons:
    if s.year not in SEASONS:
        continue
    prior = chain[s.year - 1]["ratings"]
    prior_ids = set(prior)
    # games played by each team before each eval game's cutoff
    n = len(s.day)
    played_h = np.zeros(len(s.eval_rows), int)
    played_a = np.zeros(len(s.eval_rows), int)
    cnt = np.zeros((n + 1, s.n_teams), np.int32)
    for i in range(n):
        cnt[i + 1] = cnt[i]
        cnt[i + 1, s.home[i]] += 1
        cnt[i + 1, s.away[i]] += 1
    out = chain[s.year]
    pos = {k: i for i, k in enumerate(s.cuts)}
    for j, r in enumerate(s.eval_rows):
        g = s.games[r]
        h, a = s.home[r], s.away[r]
        cut = s.eval_cut[j]
        hid, aid = g["home_id"], g["away_id"]
        phase = ("ccg" if g["is_conference_title"] else "cfp" if g["espn_id"] in playoff else
                 "bowl" if g["season_type"] == "postseason" else
                 "wk0-2" if g["week"] <= 2 else "wk3-5" if g["week"] <= 5 else
                 "wk6-9" if g["week"] <= 9 else "wk10+")
        fbs_both = g["home_level"] == "fbs" and g["away_level"] == "fbs"
        rows["season"].append(s.year)
        rows["game"].append(g["espn_id"])
        rows["week"].append(g["week"] if g["season_type"] == "regular" else 99)
        rows["phase"].append(phase)
        rows["fbs_both"].append(fbs_both)
        rows["neutral"].append(bool(g["is_neutral"]))
        rows["margin"].append(g["home_points"] - g["away_points"])
        rows["pred"].append(out["pred"][j])
        rows["hfa_used"].append(out["hfa_eval"][j])
        rows["cut_games"].append(int(cut))
        rows["played_h"].append(int(cnt[cut, h]))
        rows["played_a"].append(int(cnt[cut, a]))
        rows["prior_h"].append(prior.get(hid, np.nan))
        rows["prior_a"].append(prior.get(aid, np.nan))
        rows["has_prior_h"].append(hid in prior_ids)
        rows["has_prior_a"].append(aid in prior_ids)
        rows["home_level"].append(g["home_level"])
        rows["away_level"].append(g["away_level"])
        eh, ea = g.get("elo_h"), g.get("elo_a")
        rows["elo_diff"].append(eh - ea if eh is not None and ea is not None else np.nan)
        rows["spread"].append(spreads.get(g["espn_id"], np.nan))
        rows["ot"].append(ot_ids.get(g["espn_id"], False))
D = {k: np.array(v) for k, v in rows.items()}
D["home"] = (~D["neutral"]).astype(float)
print("eval rows:", len(D["game"]), "FBS-v-FBS:", int(D["fbs_both"].sum()))

# ── Baselines (in-fold OLS on training seasons' FBS-v-FBS games, every week) ────────────
season, margin, pred = D["season"], D["margin"].astype(float), D["pred"]
fb = D["fbs_both"]
prior_diff = np.nan_to_num(D["prior_h"], nan=0.0) - np.nan_to_num(D["prior_a"], nan=0.0)
base = {k: np.full(len(margin), np.nan) for k in ("model", "elo", "last", "hfa", "line")}
sig = {k: np.full(len(margin), np.nan) for k in ("model", "elo", "last", "hfa", "line")}
coef_log = {}
features = {"elo": np.column_stack([D["elo_diff"], D["home"]]),
            "last": np.column_stack([prior_diff, D["home"]]),
            "hfa": D["home"][:, None]}
for y in SEASONS:
    train = fb & np.isin(season, [t for t in COUNTED if t != y])
    m = season == y
    base["model"][m] = pred[m]
    sig["model"][m] = np.std(margin[train] - pred[train])
    for k, X in features.items():
        ok = train & ~np.isnan(X).any(axis=1)
        c, *_ = np.linalg.lstsq(X[ok], margin[ok], rcond=None)
        coef_log.setdefault(k, {})[y] = c.tolist()
        resid_sd = float(np.std(margin[ok] - X[ok] @ c))
        base[k][m] = X[m] @ c        # NaN stays NaN where a feature is missing
        sig[k][m] = resid_sd
    lm = train & ~np.isnan(D["spread"])
    sig["line"][m] = np.std(margin[lm] + D["spread"][lm])
    base["line"][m] = -D["spread"][m]
prob = {k: win_prob(np.nan_to_num(base[k]), sig[k]) for k in base}
for k in prob:
    prob[k][np.isnan(base[k])] = np.nan
# Elo's own logistic (no mapping)
elo_raw = 1.0 / (1.0 + 10 ** (-D["elo_diff"] / 400.0))
won = (margin > 0).astype(float)

np.savez_compressed(OUT / "cr0_preds.npz", **{k: v for k, v in D.items() if v.dtype != object and k != "phase"},
                    phase=D["phase"].astype(str), **{f"base_{k}": v for k, v in base.items()},
                    **{f"prob_{k}": v for k, v in prob.items()}, elo_raw=elo_raw)
json.dump({"coef": coef_log, "sigma_model_by_season": {int(y): float(sig["model"][season == y][0]) for y in SEASONS}},
          open(OUT / "cr0_baseline_coefs.json", "w"), indent=1)


# ── Metrics helpers ──────────────────────────────────────────────────────────
def met(mask, key, need=None):
    """metrics for baseline `key` on mask (rows where the baseline exists)."""
    ok = mask & ~np.isnan(base[key])
    if need is not None:
        ok &= need
    if ok.sum() == 0:
        return None
    m = metrics(base[key][ok], margin[ok], prob[key][ok])
    m["bias"] = float(np.mean(base[key][ok] - margin[ok]))   # pred - actual, home margin
    return m


def brier_decomp(p, y, bins=10):
    """Murphy decomposition on equal-count bins: Brier = REL - RES + UNC + WITHIN (within-bin forecast variance)."""
    order = np.argsort(p, kind="stable")
    parts = np.array_split(order, bins)
    n, ybar = len(p), y.mean()
    rel = res = within = 0.0
    for b in parts:
        pk, ok = p[b].mean(), y[b].mean()
        rel += len(b) * (pk - ok) ** 2
        res += len(b) * (ok - ybar) ** 2
        within += float(np.sum((p[b] - pk) ** 2))
    unc = ybar * (1 - ybar)
    rel, res, within = rel / n, res / n, within / n
    return {"brier": float(np.mean((p - y) ** 2)), "rel": rel, "res": res, "unc": unc, "within": within,
            "check": rel - res + unc + within}


def paired(mask, a, b):
    ok = mask & ~np.isnan(base[a]) & ~np.isnan(base[b])
    d = np.abs(margin[ok] - base[a][ok]) - np.abs(margin[ok] - base[b][ok])
    db = (prob[a][ok] - won[ok]) ** 2 - (prob[b][ok] - won[ok]) ** 2
    n = int(ok.sum())
    return {"n": n, "d_mae": float(d.mean()), "se_mae": float(d.std(ddof=1) / np.sqrt(n)),
            "d_brier": float(db.mean()), "se_brier": float(db.std(ddof=1) / np.sqrt(n))}


R = {}
cm = np.isin(season, COUNTED)
# per season
R["per_season"] = {int(y): {k: met((season == y) & fb, k) for k in base} for y in SEASONS}
R["per_season_fcs"] = {int(y): {k: met((season == y) & ~fb, k) for k in base} for y in SEASONS}
R["pooled"] = {k: met(cm & fb, k) for k in base}
R["pooled_fcs"] = {k: met(cm & ~fb, k) for k in base}
R["pooled_with_2020"] = {k: met(np.isin(season, SEASONS) & fb, k) for k in base}
# line subset: model on the games that have a closing line
ls = cm & fb & ~np.isnan(D["spread"])
R["line_subset"] = {"n": int(ls.sum()), **{k: met(ls, k) for k in base}}
R["line_subset_2020"] = {"n": int(((season == 2020) & fb & ~np.isnan(D["spread"])).sum()),
                         **{k: met((season == 2020) & fb & ~np.isnan(D["spread"]), k) for k in base}}
# common subset for Elo and line (both exist), pooled counted FBS-v-FBS
common = cm & fb & ~np.isnan(base["elo"]) & ~np.isnan(base["line"])
R["common"] = {"n": int(common.sum()), **{k: met(common, k) for k in base}}
R["paired_common"] = {f"model-{k}": paired(common, "model", k) for k in ("elo", "last", "hfa", "line")}
# by phase
PH = ["wk0-2", "wk3-5", "wk6-9", "wk10+", "ccg", "bowl", "cfp"]
R["phase"] = {p: {k: met(cm & fb & (D["phase"] == p), k) for k in base} for p in PH}
R["phase_2020"] = {p: {k: met((season == 2020) & fb & (D["phase"] == p), k) for k in base} for p in PH}
R["phase_fcs"] = {p: {k: met(cm & ~fb & (D["phase"] == p), k) for k in base} for p in PH}
# by week number (regular season), pooled counted
R["week"] = {int(w): {k: met(cm & fb & (D["week"] == w), k) for k in base}
             for w in sorted(set(D["week"][cm & fb].tolist()))}
# season x phase MAE of the model vs elo
R["season_phase_mae"] = {int(y): {p: (lambda mm: None if mm is None else {"n": mm["n"], "mae": mm["mae"]})(
    met((season == y) & fb & (D["phase"] == p), "model")) for p in PH} for y in SEASONS}
R["season_phase_mae_elo"] = {int(y): {p: (lambda mm: None if mm is None else {"n": mm["n"], "mae": mm["mae"]})(
    met((season == y) & fb & (D["phase"] == p), "elo")) for p in PH} for y in SEASONS}
# by |predicted margin| bucket (FBS-v-FBS and FBS-v-FCS), signed toward the favourite
edges = [0, 3, 7, 14, 21, 28, 100]
R["bucket"], R["bucket_fcs"] = {}, {}
for name, sel, store in (("fbs", cm & fb, R["bucket"]), ("fcs", cm & ~fb, R["bucket_fcs"])):
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = sel & (np.abs(pred) >= lo) & (np.abs(pred) < hi)
        if m.sum() == 0:
            continue
        fav = np.sign(pred[m])
        store[f"{lo}-{hi}"] = {"n": int(m.sum()), "mae": float(np.mean(np.abs(margin[m] - pred[m]))),
                               "fav_bias": float(np.mean(fav * (margin[m] - pred[m]))),   # + : favourite did better than predicted
                               "su": float(np.mean(np.sign(pred[m]) == np.sign(margin[m]))),
                               "mae_line": (lambda k: float(np.mean(np.abs(margin[k] + D["spread"][k]))) if k.sum() else None)(m & ~np.isnan(D["spread"])),
                               "mean_abs_actual": float(np.mean(np.abs(margin[m])))}
# HFA: campus vs neutral bias; fitted HFA used by week
R["site"] = {nm: met(cm & fb & (D["neutral"] == val), "model") for nm, val in (("campus", False), ("neutral", True))}
R["hfa_by_phase"] = {p: {"hfa_used_mean": float(np.mean(D["hfa_used"][cm & fb & (D["phase"] == p) & ~D["neutral"]])),
                         "campus_bias": float(np.mean((pred - margin)[cm & fb & (D["phase"] == p) & ~D["neutral"]])),
                         "n": int((cm & fb & (D["phase"] == p) & ~D["neutral"]).sum())} for p in PH}
R["hfa_final"] = {int(y): chain[y]["hfa"] for y in SEASONS}
R["fcs_level_final"] = {int(y): chain[y]["fcs"] for y in SEASONS}
R["hfa_by_week"] = {int(w): float(np.mean(D["hfa_used"][cm & (D["week"] == w) & ~D["neutral"]]))
                    for w in sorted(set(D["week"][cm].tolist())) if (cm & (D["week"] == w) & ~D["neutral"]).any()}
# as-of depth: games played by the two teams
mn = np.minimum(D["played_h"], D["played_a"])
R["depth"] = {}
for lo, hi in ((0, 1), (1, 3), (3, 6), (6, 9), (9, 99)):
    m = cm & fb & (mn >= lo) & (mn < hi)
    if m.sum():
        R["depth"][f"{lo}-{hi - 1}"] = {k: met(m, k) for k in ("model", "elo", "last", "hfa", "line")}
# prior coverage
R["prior"] = {}
for y in SEASONS:
    m = (season == y) & fb
    both = D["has_prior_h"][m] & D["has_prior_a"][m]
    R["prior"][int(y)] = {"games": int(m.sum()), "both_have_prior": int(both.sum()),
                          "no_prior_side_games": int((~both).sum())}
# newly promoted teams: FCS last season, FBS now
promo = {}
for y in SEASONS:
    prev_level = {}
    for g in games[y - 1]:
        prev_level[g["home_id"]] = g["home_level"]
        prev_level[g["away_id"]] = g["away_level"]
    newb, newf = set(), set()
    this = {}
    for g in games[y]:
        this[g["home_id"]] = g["home_level"]
        this[g["away_id"]] = g["away_level"]
    for t, lv in this.items():
        if lv == "fbs" and prev_level.get(t) == "fcs":
            newb.add(t)
        if lv == "fbs" and t not in prev_level:
            newf.add(t)
    pids = {int(i): (h, a) for i, h, a in zip(D["game"][season == y], D["has_prior_h"][season == y], D["has_prior_a"][season == y])}
    promo[int(y)] = {"promoted_from_fcs": len(newb), "fbs_without_any_prior_row": len(newf)}
    # residual (actual - pred) from the team's perspective in games vs FBS only
    res = []
    for idx in np.flatnonzero((season == y) & fb):
        hid_game = int(D["game"][idx])
        gg = next(g for g in games[y] if g["espn_id"] == hid_game)
        if gg["home_id"] in newb:
            res.append(margin[idx] - pred[idx])
        if gg["away_id"] in newb:
            res.append(-(margin[idx] - pred[idx]))
    promo[int(y)]["promoted_games_vs_fbs"] = len(res)
    promo[int(y)]["promoted_mean_resid"] = float(np.mean(res)) if res else None
R["promoted"] = promo
# calibration
R["calibration"] = {k: deciles(prob[k][cm & fb & ~np.isnan(prob[k])], margin[cm & fb & ~np.isnan(prob[k])], True)
                    for k in ("model", "elo", "last", "hfa")}
cl = cm & fb & ~np.isnan(prob["line"])
R["calibration"]["line"] = deciles(prob["line"][cl], margin[cl], True)
R["calibration_early"] = deciles(prob["model"][cm & fb & np.isin(D["phase"], ["wk0-2", "wk3-5"])],
                                 margin[cm & fb & np.isin(D["phase"], ["wk0-2", "wk3-5"])], True)
R["calibration_late"] = deciles(prob["model"][cm & fb & np.isin(D["phase"], ["wk10+", "ccg", "bowl", "cfp"])],
                                margin[cm & fb & np.isin(D["phase"], ["wk10+", "ccg", "bowl", "cfp"])], True)
# Brier decomposition on the common subset (model, elo, line, last, hfa)
R["decomp_common"] = {k: brier_decomp(prob[k][common], won[common]) for k in ("model", "elo", "line", "last", "hfa")}
R["decomp_common"]["elo_raw"] = brier_decomp(elo_raw[common], won[common])
# and on all counted FBS-v-FBS games for model vs elo (Elo exists on all)
allfb = cm & fb & ~np.isnan(base["elo"])
R["decomp_all"] = {k: brier_decomp(prob[k][allfb], won[allfb]) for k in ("model", "elo", "last", "hfa")}
R["elo_raw_brier"] = float(np.mean((elo_raw[allfb] - won[allfb]) ** 2))
R["paired_all"] = {f"model-{k}": paired(allfb, "model", k) for k in ("elo", "last", "hfa")}
# seasons model beats others (MAE) pooled counted, all weeks
wins = {}
for k in ("elo", "last", "hfa"):
    wins[k] = [int(y) for y in COUNTED if R["per_season"][y]["model"]["mae"] < R["per_season"][y][k]["mae"]]
lw = []
for y in COUNTED:
    m = (season == y) & fb & ~np.isnan(D["spread"])
    lw.append(int(y)) if np.mean(np.abs(margin[m] - pred[m])) < np.mean(np.abs(margin[m] + D["spread"][m])) else None
wins["line"] = lw
R["season_wins_mae"] = wins
# OT
R["ot"] = {"ot_games_fbs": int((D["ot"] & fb & cm).sum()), "n": int((fb & cm).sum()),
           "mae_ot": float(np.mean(np.abs(margin - pred)[D["ot"] & fb & cm])) if (D["ot"] & fb & cm).any() else None}

# HFA swap (APPROXIMATE: ratings are not refit; only the home-field term in the prediction changes)
prev_hfa = np.array([chain[y - 1]["hfa"] if (y - 1) in chain else np.nan for y in season])
alt = pred + (prev_hfa - D["hfa_used"]) * D["home"]
R["hfa_swap"] = {}
for p in PH:
    m = cm & fb & (D["phase"] == p) & ~D["neutral"]
    R["hfa_swap"][p] = {"n": int(m.sum()), "mae_fitted": float(np.mean(np.abs(margin[m] - pred[m]))),
                        "mae_prev_season_hfa": float(np.mean(np.abs(margin[m] - alt[m]))),
                        "bias_fitted": float(np.mean(pred[m] - margin[m])), "bias_prev": float(np.mean(alt[m] - margin[m]))}
m = cm & fb & ~D["neutral"]
R["hfa_swap"]["all"] = {"n": int(m.sum()), "mae_fitted": float(np.mean(np.abs(margin[m] - pred[m]))),
                        "mae_prev_season_hfa": float(np.mean(np.abs(margin[m] - alt[m]))),
                        "bias_fitted": float(np.mean(pred[m] - margin[m])), "bias_prev": float(np.mean(alt[m] - margin[m]))}
# FCS games by week
R["fcs_week"] = {}
for w in sorted(set(D["week"][cm & ~fb].tolist())):
    m = cm & ~fb & (D["week"] == w)
    lm = m & ~np.isnan(D["spread"])
    R["fcs_week"][int(w)] = {"n": int(m.sum()), "pred_mean": float(pred[m].mean()), "actual_mean": float(margin[m].mean()),
                             "bias": float(np.mean(pred[m] - margin[m])), "mae": float(np.mean(np.abs(margin[m] - pred[m]))),
                             "line_n": int(lm.sum()), "line_mae": float(np.mean(np.abs(margin[lm] + D["spread"][lm]))) if lm.any() else None}
# season x week CSV
with open(OUT / "cr0_season_week.csv", "w") as fh:
    fh.write("season,week,n_fbs_v_fbs,mae_model,mae_elo,mae_last,mae_hfa,mae_line,n_line,bias_model\n")
    for y in SEASONS:
        for w in sorted(set(D["week"][(season == y) & fb].tolist())):
            m = (season == y) & fb & (D["week"] == w)
            e = m & ~np.isnan(base["elo"])
            l = m & ~np.isnan(D["spread"])
            f = lambda k, mm: "" if not mm.any() else f"{np.mean(np.abs(margin[mm] - base[k][mm])):.3f}"
            fh.write(f"{y},{w},{int(m.sum())},{f('model', m)},{f('elo', e)},{f('last', m)},{f('hfa', m)},{f('line', l)},{int(l.sum())},{np.mean(pred[m] - margin[m]):.3f}\n")
json.dump(R, open(OUT / "cr0_report.json", "w"), indent=1, default=float)
print("done")
