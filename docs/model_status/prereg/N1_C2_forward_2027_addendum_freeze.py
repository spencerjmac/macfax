# Addendum freeze (N1_C2_forward_2027.md, Addendum 1): C2 refit on V+d2+P2f margins, seasons <= 2026.
# Run from backend/ with the P2f run cache (p2f_effweights at 128ff2f): ~/Workspace/macfax-runs/p2f/run.
import os, json
import django
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()
from pathlib import Path
import numpy as np
from django.db import connection
with connection.cursor() as cur:
    cur.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
from backtesting.p1 import bars as pb, run as pr
from backtesting.p2d import run as p2d
from backtesting.p2dt import calib as cb
from backtesting.p2f import run as p2
from backtesting.walkforward import run as wr
A, D = 1.058, 1.035                       # accepted P2f weights (ruling 2026-12-19: the all-season fit)
out = Path(os.path.expanduser("~/Workspace/macfax-runs/p2f/run"))
runner = p2.Runner(out, 10, print)
wr.setup(wr.ALL_SEASONS, lambda m: None)
pr.prepare_dev(wr.ALL_SEASONS)
p2d.prepare(list(wr.ALL_SEASONS) + [2027], lambda m: None)
runner.ensure_full([(y, s) for y in wr.ALL_SEASONS for s in (p2.BASE, p2.SPEC_X)])
run_b = pb.records(runner, {y: p2.BASE for y in wr.ALL_SEASONS})
m_f = {y: p2.forecast(runner.full[(y, p2.SPEC_X)], A, D)[0] + run_b["recs"][y]["hca"] for y in wr.ALL_SEASONS}
act = {y: run_b["recs"][y]["actual"] for y in wr.ALL_SEASONS}
pool = cb.training_pool(2027)
m = np.concatenate([m_f[s] for s in pool])
a = np.concatenate([act[s] for s in pool])
c2 = cb.fit_c2(m, a)
res_f = np.concatenate([act[t] - m_f[t] for t in wr.COUNTED])
res_c2 = np.concatenate([act[t] - cb.apply("c2", m_f[t], c2) for t in wr.COUNTED])
d = {"a": A, "d": D, "pool": pool, "n_games": int(len(m)), "c2_b1": repr(c2[0]), "c2_b2": repr(c2[1]),
     "sigma_F": repr(float(np.std(res_f, ddof=1))), "sigma_C2F": repr(float(np.std(res_c2, ddof=1))),
     "k_ft_2027": p2d.K[2027]["k_ft"], "k_3_2027": p2d.K[2027]["k_3"],
     "mae_F_train": float(np.abs(m - a).mean()), "mae_C2F_train": float(np.abs(cb.apply("c2", m, c2) - a).mean())}
print(json.dumps(d, indent=1))
