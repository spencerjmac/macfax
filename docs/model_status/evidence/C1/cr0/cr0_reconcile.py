"""CR-0 reconcile: where 12.85, 12.87 and 12.819 come from (V0-2 eval set), and that the as-of harness here
reproduces the stored V0-2 predictions. Read-only; CFBD cache only. Run from backend/ with
OMP_NUM_THREADS=1:  python ../docs/model_status/evidence/C1/cr0/cr0_reconcile.py OUT.json
"""
import json
import os
import sys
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

from cfb.l1 import L1_V0, build_season, run_chain  # noqa: E402
from cfb.management.commands.cfb_backtest_l1 import (Command, SEASONS, is_eval, load_games,  # noqa: E402
                                                     playoff_flags, closing_spreads)
from cfb.providers.cfbd import CFBDClient  # noqa: E402

RUNS = Path.home() / "macfax-runs/cfb-v0"
cfbd = CFBDClient(max_calls=0, api_key="cache-only")
games = load_games(cfbd)
playoff, spreads = playoff_flags(cfbd), closing_spreads(cfbd)
seasons = [build_season(y, games[y], is_eval if y in SEASONS else None) for y in [2013] + SEASONS]
ev = Command._eval_table(seasons, playoff, spreads)
season, margin = ev["season"], ev["margin"]
counted = [y for y in SEASONS if y != 2020]
cm = np.isin(season, counted)
out = {"requests": cfbd.requests_made, "n_eval": int(len(margin)), "n_counted": int(cm.sum())}

cache = {}


def chain_for(p):
    key = json.dumps(p, sort_keys=True)
    if key not in cache:
        cache[key] = run_chain(seasons, p)
    return cache[key]


def mae(pred, mask):
    return float(np.mean(np.abs(margin[mask] - pred[mask])))


# fixed L1_V0 on every eval row
ch = chain_for(L1_V0)
fixed = np.concatenate([ch[y]["pred"] for y in SEASONS])
out["fixed_L1_V0"] = {"mae_counted": mae(fixed, cm), "mae_with_2020": mae(fixed, np.ones(len(margin), bool)),
                      "mae_2020": mae(fixed, season == 2020)}
for name in ("backtest", "backtest_kappa_ext", "backtest_widened"):
    rep = json.load(open(RUNS / name / "report.json"))
    st = np.load(RUNS / name / "eval_preds.npz", allow_pickle=True)
    assert (st["game"] == ev["game"]).all()
    folds = {int(y): f["params"] for y, f in rep["folds"].items()}
    pred = np.zeros(len(margin))
    for y in SEASONS:
        pred[season == y] = chain_for(folds[y])[y]["pred"]
    lm = cm & ~np.isnan(ev["spread"])
    out[name] = {
        "grid": rep["grid"],
        "stored_overall_mae": rep["overall"]["model"]["mae"],
        "stored_elo_mae": rep["overall"]["elo"]["mae"],
        "stored_line_mae": rep["overall"]["line_subset"]["line"]["mae"],
        "stored_paired_model_minus_elo": rep["paired"]["model_minus_elo"],
        "stored_proposed": rep["proposed"]["params"], "stored_proposed_pooled_mae": rep["proposed"]["pooled_mae"],
        "stored_next_best": rep["proposed"]["next_best"],
        "bar": rep["bar"],
        "reproduced_fold_mae": mae(pred, cm),
        "max_abs_diff_vs_stored_model_pred": float(np.abs(pred - st["model_pred"]).max()),
        "fold_params": {y: folds[y] for y in SEASONS},
        "proposed_chain_mae_counted": mae(np.concatenate([chain_for(rep["proposed"]["params"])[y]["pred"] for y in SEASONS]), cm),
        "mae_line_subset_model": mae(pred, lm),
    }
# the widened run's top grid points, exact
rep = json.load(open(RUNS / "backtest_widened" / "report.json"))
tops = [rep["proposed"]] + [{"params": n["params"], "pooled_mae": n["pooled_mae"]} for n in rep["proposed"]["next_best"]]
out["widened_top"] = [{"params": t["params"], "pooled_mae": t["pooled_mae"]} for t in tops]
# the fixed constants also scored via per-season: model vs stored Elo on counted seasons
st = np.load(RUNS / "backtest_widened" / "eval_preds.npz", allow_pickle=True)
out["fixed_vs_elo"] = {"elo_mae_counted": mae(st["elo_pred"], cm), "fixed_minus_elo_per_game_mean":
                       float(np.mean(np.abs(margin[cm] - fixed[cm]) - np.abs(margin[cm] - st["elo_pred"][cm]))),
                       "se": float(np.std(np.abs(margin[cm] - fixed[cm]) - np.abs(margin[cm] - st["elo_pred"][cm]), ddof=1) / np.sqrt(cm.sum()))}
json.dump(out, open(sys.argv[1], "w"), indent=1, default=float)
print(json.dumps({k: v for k, v in out.items() if k in ("fixed_L1_V0", "fixed_vs_elo", "requests")}, indent=1))
for name in ("backtest", "backtest_kappa_ext", "backtest_widened"):
    o = out[name]
    print(name, o["stored_overall_mae"], o["reproduced_fold_mae"], o["max_abs_diff_vs_stored_model_pred"],
          o["proposed_chain_mae_counted"])
