"""C6-check: CFB v0 projected total backtest on the V0-2 LOSO as-of folds. Read-only. Run from a backend dir."""
import os, sys, json, math
from collections import defaultdict
from datetime import date
from pathlib import Path
from dotenv import load_dotenv
MAIN = Path.home() / "Workspace/macfax/backend"
load_dotenv(MAIN / ".env"); load_dotenv(MAIN / ".env.local", override=True)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
WT = Path.home() / "Workspace/macfax-modelstatus/backend"
sys.path.insert(0, str(WT)); os.chdir(WT)
import django; django.setup()
import numpy as np
from cfb.providers.cfbd import CFBDClient
from cfb.management.commands.cfb_backtest_l1 import (load_games, playoff_flags, is_eval, SEASONS, EXCLUDED, Command)
from cfb.l1 import build_season, run_chain, ET
from cfb.cfp import fit_points, project_game, PointsModel

OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
STORED = Path.home() / "macfax-runs/cfb-v0/backtest_widened"
rep = json.load(open(STORED / "report.json"))
fold_params = {int(y): f["params"] for y, f in rep["folds"].items()}
cfbd = CFBDClient(max_calls=0)   # cache only; any network call would raise
games = load_games(cfbd)
playoff = playoff_flags(cfbd)

# closing spread + over/under with the harness's own rule: 'consensus' provider when present, else median
spreads, totals = {}, {}
for season in SEASONS:
    for row in cfbd.get("/lines", {"year": season, "seasonType": "both"}):
        lines = row.get("lines") or []
        sp = [ln for ln in lines if ln.get("spread") is not None]
        if sp:
            c = [float(l["spread"]) for l in sp if (l.get("provider") or "").lower() == "consensus"]
            spreads[int(row["id"])] = c[0] if c else float(np.median([float(l["spread"]) for l in sp]))
        ou = [ln for ln in lines if ln.get("overUnder") is not None]
        if ou:
            c = [float(l["overUnder"]) for l in ou if (l.get("provider") or "").lower() == "consensus"]
            totals[int(row["id"])] = (c[0] if c else float(np.median([float(l["overUnder"]) for l in ou])),
                                      len(ou), bool(c))
print("network requests:", cfbd.requests_made, "cache hits:", cfbd.cache_hits)

seasons = [build_season(y, games[y], is_eval if y in SEASONS else None) for y in [2013] + SEASONS]
ev = Command._eval_table(seasons, playoff, spreads)
st = np.load(STORED / "eval_preds.npz", allow_pickle=True)
assert (st["game"] == ev["game"]).all() and (st["season"] == ev["season"]).all(), "eval set differs from V0-2 stored run"
assert np.allclose(st["margin"], ev["margin"])
print("eval set identical to stored V0-2 run:", len(ev["game"]), "games")

# L1 margin predictions, per fold constants (re-run, compare to stored)
l1 = np.zeros(len(ev["game"]))
cache = {}
for y in SEASONS:
    key = json.dumps(fold_params[y], sort_keys=True)
    if key not in cache:
        cache[key] = run_chain(seasons, fold_params[y])
    l1[ev["season"] == y] = cache[key][y]["pred"]
print("L1 re-run vs stored model_pred: max |diff| =", float(np.abs(l1 - st["model_pred"]).max()))

# points model as of each eval game's Eastern date (games strictly before), fold's lam / lam_fcs
by_id = {}
for y in SEASONS:
    for g in games[y]:
        by_id[g["espn_id"]] = g
def et(g): return g["start_date"].astimezone(ET).date()
n = len(ev["game"])
proj_total = np.full(n, np.nan); actual_total = np.zeros(n)
sc = {k: np.zeros(n) for k in ("hi", "ai", "pick_home", "score_h", "score_a", "margin_shown")}
missing = []
for y in SEASONS:
    p = fold_params[y]
    ids = np.flatnonzero(ev["season"] == y)
    by_day = defaultdict(list)
    for i in ids:
        by_day[et(by_id[int(ev["game"][i])])].append(i)
    for d, idxs in sorted(by_day.items()):
        gs = [g for g in games[y] if et(g) < d]
        fcs = {g["home_id"] for g in gs if g["home_level"] == "fcs"} | {g["away_id"] for g in gs if g["away_level"] == "fcs"}
        pm = fit_points(gs, fcs, lam=p["lam"], lam_fcs=p["lam_fcs"])
        for i in idxs:
            g = by_id[int(ev["game"][i])]
            actual_total[i] = g["home_points"] + g["away_points"]
            h, a = g["home_id"], g["away_id"]
            if h not in pm.off or a not in pm.off:
                missing.append(int(ev["game"][i])); continue
            proj_total[i] = pm.total(h, a, bool(g["is_neutral"]))
            # production projection path with the same inputs: margin = L1 pred (already includes HFA/neutral)
            fake = PointsModel(mu=proj_total[i] / 2, eta=0.0, off={h: 0.0, a: 0.0}, dfn={h: 0.0, a: 0.0})
            r = project_game(h, a, False, {h: float(l1[i]), a: 0.0}, 0.0, fake)
            sc["hi"][i], sc["ai"][i] = r["score_home_int"], r["score_away_int"]
            sc["pick_home"][i] = r["pick"] == h
            sc["score_h"][i], sc["score_a"][i], sc["margin_shown"][i] = r["score_home"], r["score_away"], r["margin_home"]
    print("season", y, "done", flush=True)
print("games without both teams in the as-of fit:", len(missing))
ok = ~np.isnan(proj_total)
line = np.array([totals.get(int(g), (np.nan,))[0] for g in ev["game"]])
season = ev["season"]; counted = [y for y in SEASONS if y != EXCLUDED]
np.savez_compressed(OUT / "c6_preds.npz", game=ev["game"], season=season, l1=l1, proj_total=proj_total,
                    actual_total=actual_total, line_total=line, **sc)

def stats(mask):
    m = mask & ok
    e = proj_total[m] - actual_total[m]
    lm = m & ~np.isnan(line)
    el = line[lm] - actual_total[lm]; em = proj_total[lm] - actual_total[lm]
    d = np.abs(em) - np.abs(el)
    return {"n": int(m.sum()), "mae": float(np.abs(e).mean()), "bias": float(e.mean()), "rmse": float(np.sqrt((e ** 2).mean())),
            "actual_mean": float(actual_total[m].mean()), "proj_mean": float(proj_total[m].mean()),
            "n_line": int(lm.sum()), "line_mae": float(np.abs(el).mean()) if lm.any() else None,
            "line_bias": float(el.mean()) if lm.any() else None,
            "model_mae_on_line": float(np.abs(em).mean()) if lm.any() else None,
            "model_bias_on_line": float(em.mean()) if lm.any() else None,
            "d_mae": float(d.mean()) if lm.any() else None, "se": float(d.std(ddof=1) / math.sqrt(lm.sum())) if lm.sum() > 1 else None}
# constant baseline: mean actual total of the other counted seasons (same LOSO logic)
const = np.zeros(n)
for y in SEASONS:
    tr = np.isin(season, [t for t in counted if t != y]) & ok
    const[season == y] = actual_total[tr].mean()
def cstats(mask):
    m = mask & ok
    return {"mae": float(np.abs(const[m] - actual_total[m]).mean()), "bias": float((const[m] - actual_total[m]).mean())}

R = {"per_season": {}, "phase": {}}
for y in SEASONS:
    R["per_season"][y] = {**stats(season == y), "const": cstats(season == y)}
cm = np.isin(season, counted)
R["pooled_11"] = {**stats(cm), "const": cstats(cm)}
R["with_2020"] = {**stats(np.isin(season, SEASONS)), "const": cstats(np.isin(season, SEASONS))}
for ph in ("wk10", "title", "bowl", "cfp"):
    R["phase"][ph] = {**stats(cm & (ev["phase"] == ph)), "const": cstats(cm & (ev["phase"] == ph))}
# line coverage + provider info
R["line_coverage"] = {int(y): int(((season == y) & ~np.isnan(line)).sum()) for y in SEASONS}
R["line_consensus_share"] = float(np.mean([totals[int(g)][2] for g in ev["game"] if int(g) in totals]))
R["missing_fit_games"] = len(missing)

# score vs L1 margin
def match(mask):
    m = mask & ok
    hi, ai, l = sc["hi"][m], sc["ai"][m], l1[m]
    imargin = hi - ai
    pick_ok = np.where(np.abs(l) < 1e-12, True, (imargin > 0) == (l > 0))
    exact_round = imargin == np.round(l)
    # fractional (unrounded) split: (score_h - score_a) reproduces the margin shown to 0.1
    shown = np.abs((sc["score_h"][m] - sc["score_a"][m]) - sc["margin_shown"][m]) <= 0.1 + 1e-9
    absdiff = np.abs(imargin - l)
    tie_fix = np.round((proj_total[m] + l) / 2) == np.round((proj_total[m] - l) / 2)
    neg = (sc["score_h"][m] < 0) | (sc["score_a"][m] < 0)
    return {"n": int(m.sum()), "winner_matches": float(pick_ok.mean()), "winner_mismatch_n": int((~pick_ok).sum()),
            "int_margin_equals_round_L1": float(exact_round.mean()), "within_1": float((absdiff <= 1).mean()),
            "mean_abs_diff": float(absdiff.mean()), "max_abs_diff": float(absdiff.max()),
            "fractional_split_matches_shown_margin": float(shown.mean()),
            "rounded_tie_adjusted": int(tie_fix.sum()), "negative_projected_score": int(neg.sum())}
R["score_match"] = {"pooled_11": match(cm), "all_12": match(np.isin(season, SEASONS))}
R["score_match_by_season"] = {int(y): match(season == y) for y in SEASONS}
json.dump(R, open(OUT / "c6_report.json", "w"), indent=1, default=float)
print(json.dumps({"pooled": R["pooled_11"], "score_match": R["score_match"]["pooled_11"]}, indent=1, default=float))
