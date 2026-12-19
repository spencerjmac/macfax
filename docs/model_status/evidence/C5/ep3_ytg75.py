"""CR-4a-3 diagnostic (post hoc, descriptive): observed mean next-score points for 1st & 10 by yards to goal near the own 25,
2023+ seasons (2023-2025), EP rows only, with the first-EP-row-of-drive split. Run from backend/: python ../docs/model_status/evidence/C5/ep3_ytg75.py OUT.json"""
import json
import os
import sys

sys.path.insert(0, os.getcwd())
from dotenv import load_dotenv

load_dotenv(".env"); load_dotenv(".env.local", override=True)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()
import numpy as np  # noqa: E402

from cfb import ep  # noqa: E402

R = ep.load_rows(range(2023, 2026))
m = R["is_ep"] & (R["down"] == 1) & (R["distance"] == 10)
out = {}
for y in range(70, 81):
    k = m & (R["ytg"] == y)
    out[y] = {"plays": int(k.sum()), "observed_mean_next_score": float(ep.VALUES[R["y"][k]].mean())}
# share of those plays that are the FIRST EP ROW of their drive (a drive's kickoff row is not an EP row), and the observed means
# by that split. Rows are in game / sequence order.
ep_idx = np.flatnonzero(R["is_ep"])
d, g = R["drive"][ep_idx], R["game"][ep_idx]
first_ep = np.zeros(len(R["game"]), bool)
first_ep[ep_idx] = np.r_[True, (d[1:] != d[:-1]) | (g[1:] != g[:-1])]
for y in (74, 75, 76):
    k = m & (R["ytg"] == y)
    f, h = k & first_ep, k & ~first_ep
    out[f"split_{y}"] = {"first_ep_row_of_drive_share": float(f.sum() / k.sum()),
                         "observed_first": float(ep.VALUES[R["y"][f]].mean()) if f.any() else None,
                         "observed_not_first": float(ep.VALUES[R["y"][h]].mean()) if h.any() else None}
json.dump(out, open(sys.argv[1], "w"), indent=1)
print(json.dumps(out))
