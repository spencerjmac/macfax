import os, sys, json
sys.path.insert(0, os.getcwd())
from dotenv import load_dotenv
load_dotenv(".env"); load_dotenv(".env.local", override=True)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django; django.setup()
import numpy as np
from scipy.stats import norm
from cfb import ep
from cfb.management.commands.cfb_ep_build import EVAL
R = ep.load_rows(range(2014, 2026))
idx = np.flatnonzero(R["is_ep"]); S = R["season"][idx]; Y = R["y"][idx].astype(int); CELL = R["cell"][idx]
v = ep.VALUES[Y]
rep = json.load(open(sys.argv[1]))
cells = {}
for k in np.unique(CELL):
    m = CELL == k
    if m.sum() >= 500:
        cells[int(k)] = (int(m.sum()), float(v[m].std(ddof=1)))
se = {k: sd / np.sqrt(n) for k, (n, sd) in cells.items()}
exp_fail = sum(2 * norm.sf(0.25 / s) for s in se.values())
# simulate: count of cells outside 0.25 if pred = true mean, sampling noise only
rng = np.random.default_rng(0)
sims = [(np.abs(rng.normal(0, list(se.values()))) > 0.25).sum() for _ in range(20000)]
out = {"n_cells": len(cells), "expected_fails_perfect_model": exp_fail,
       "sim_fail_quantiles": {q: int(np.percentile(sims, q)) for q in (5, 50, 95, 99)},
       "p_at_most_8_or_fewer": float(np.mean(np.array(sims) <= 8)),
       "se_range": [min(se.values()), max(se.values())],
       "cells_with_se_over_0.125": sum(s > 0.125 for s in se.values())}
for m in ("M3", "M4"):
    zs = []
    allz = []
    for c in rep["models"][m]["closure_joint"]["cells"]:
        z = c["diff"] / se[c["key"]]
        allz.append(z)
        if abs(c["diff"]) > 0.25:
            zs.append({"key": c["key"], "n": c["n"], "diff": round(c["diff"], 3), "se": round(se[c["key"]], 3), "z": round(z, 2)})
    allz = np.array(allz)
    out[m] = {"failing": zs, "cells_abs_z_over_2": int((np.abs(allz) > 2).sum()), "cells_abs_z_over_3": int((np.abs(allz) > 3).sum()),
              "chi2_sum_z2": float((allz ** 2).sum()), "df": len(allz)}
print(json.dumps(out, indent=1, default=float))
