import os, sys, json
sys.path.insert(0, os.getcwd())
from dotenv import load_dotenv
load_dotenv(".env"); load_dotenv(".env.local", override=True)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django; django.setup()
import numpy as np
from pathlib import Path
from cfb import ep
from cfb.management.commands.cfb_ep_build import EVAL
D=('1','2-3','4-6','7-10','11-15','16+'); Y=('1-10','11-20','21-30','31-40','41-50','51-60','61-70','71-80','81-90','91-99')
nm=lambda k: f'{k//60+1} & {D[(k%60)//10]}, ytg {Y[k%10]}'
R = ep.load_rows(range(2014, 2026))
idx = np.flatnonzero(R["is_ep"]); S = R["season"][idx]; Yc = R["y"][idx].astype(int); CELL = R["cell"][idx]
v = ep.VALUES[Yc]; drive = R["drive"][idx]; drive = np.where(drive >= 0, drive, -1 - np.arange(len(idx)))
d = Path.home() / "macfax-runs/cfb-ep/ep2"
out = {}
for m, files in (("M3", ["M3_all"]), ("M4", ["M4_2014-2019", "M4_2020-2025"])):
    P = np.zeros((len(idx), 7))
    for f in files:
        z = np.load(d / f"{f}.npz")
        for s in EVAL:
            if f"P_{s}" in z: P[S == s] = z[f"P_{s}"]
    cl = ep.closure_z(ep.expected_points(P), v, CELL, drive)
    rows = sorted(cl["cells"], key=lambda c: -abs(c["z"]))
    out[m] = [{"cell": nm(c["key"]), "n": c["n"], "pred": c["pred"], "obs": c["obs"], "diff": c["diff"], "se": c["se"], "z": c["z"]} for c in rows if abs(c["z"]) > 2.58]
    print(m)
    for c in out[m]: print("  ", c["cell"], c["n"], round(c["pred"],2), round(c["obs"],2), round(c["diff"],3), round(c["se"],3), round(c["z"],2))
    by = {}
    for c in out[m]: by[int(c["cell"][0])] = by.get(int(c["cell"][0]), 0) + 1
    print("  by down", by)
    sign = sum(1 for c in out[m] if c["z"] < 0), sum(1 for c in out[m] if c["z"] > 0)
    print("  neg/pos", sign)
json.dump(out, open(Path.home() / "macfax-runs/cfb-ep/ep3_cells_over_2.58.json", "w"), indent=1)
