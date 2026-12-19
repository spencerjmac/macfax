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
from backtesting.walkforward import run as wr
out = Path(os.path.expanduser("~/Workspace/macfax-runs/p2dt/run"))
runner = p2d.Runner(out, 10, print)
wr.setup(wr.ALL_SEASONS, lambda m: None)
pr.prepare_dev(wr.ALL_SEASONS)
p2d.prepare(list(wr.ALL_SEASONS) + [2027], lambda m: None)
runner.ensure_full([(y, cb.SPEC_B) for y in wr.ALL_SEASONS])
run_b = pb.records(runner, {y: cb.SPEC_B for y in wr.ALL_SEASONS})
pool = cb.training_pool(2027)
m = np.concatenate([run_b["recs"][s]["model"] for s in pool])
a = np.concatenate([run_b["recs"][s]["actual"] for s in pool])
c1 = cb.fit_c1(m, a); c2 = cb.fit_c2(m, a)
res_c1 = np.concatenate([run_b["recs"][t]["actual"] - cb.apply("c1", run_b["recs"][t]["model"], (c1,)) for t in wr.COUNTED])
res_c2 = np.concatenate([run_b["recs"][t]["actual"] - cb.apply("c2", run_b["recs"][t]["model"], c2) for t in wr.COUNTED])
res_b = np.concatenate([run_b["recs"][t]["actual"] - run_b["recs"][t]["model"] for t in wr.COUNTED])
d = {"pool": pool, "n_games": int(len(m)), "c1_b": repr(c1), "c2_b1": repr(c2[0]), "c2_b2": repr(c2[1]),
     "sigma_B": repr(float(np.std(res_b, ddof=1))), "sigma_C1": repr(float(np.std(res_c1, ddof=1))),
     "sigma_C2": repr(float(np.std(res_c2, ddof=1))), "k_ft_2027": p2d.K[2027]["k_ft"], "k_3_2027": p2d.K[2027]["k_3"],
     "mae_B_train": float(np.abs(m - a).mean()), "mae_C2_train": float(np.abs(cb.apply("c2", m, c2) - a).mean())}
print(json.dumps(d, indent=1))
