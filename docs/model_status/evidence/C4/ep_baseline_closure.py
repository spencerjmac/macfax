import os, sys, json
sys.path.insert(0, os.getcwd())
from dotenv import load_dotenv
load_dotenv(".env"); load_dotenv(".env.local", override=True)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django; django.setup()
import numpy as np
from cfb import ep
from cfb.management.commands.cfb_ep_build import closure, EVAL
R = ep.load_rows(range(2014, 2027))
idx = np.flatnonzero(R["is_ep"]); S = R["season"][idx]; Y = R["y"][idx].astype(int); CELL = R["cell"][idx]
evm = np.isin(S, EVAL)
PB = np.zeros((len(idx), 7))
for s in EVAL:
    tr, te = evm & (S != s), S == s
    PB[te] = ep.BinnedBaseline.fit(CELL[tr], Y[tr]).proba(CELL[te])
c = closure(ep.expected_points(PB[evm]), ep.VALUES[Y[evm]], CELL[evm])
print(json.dumps({"baseline_loso_joint_closure": {k: v for k, v in c.items() if k != "cells"}}))
