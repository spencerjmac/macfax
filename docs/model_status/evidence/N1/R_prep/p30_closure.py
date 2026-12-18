# R-prep copy of ~/macfax-runs/power30-asof/closure.py (Power 30 Task 2 closure), output dir from R_OUT.
# Run inside: python manage.py shell -c "exec(open(<this file>).read())". Read-only (--out only).
# Read-only: every compute_adjusted_ratings call uses --out (no DB writes).
import csv
import io
import json
import os
import statistics
import time

from django.core.management import call_command
from django.db.models import Q

from ncaa.models import Season, TeamSeasonMetrics, TeamSeasonRatings
from ncaa.utils.d1 import d1_q

OUT = os.path.expanduser(os.environ["R_OUT"])
SEASONS = [2012, 2013, 2014, 2015, 2016, 2017, 2018, 2019, 2021, 2022, 2023, 2024, 2025, 2026]


def run(season, *args):
    path = os.path.join(OUT, "runs", f"{season}_{'_'.join(a.strip('-').replace('-', '') for a in args if a.startswith('--'))}.csv")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    buf = io.StringIO()
    t0 = time.perf_counter()
    call_command("compute_adjusted_ratings", "--season", str(season), *args, "--out", path, stdout=buf)
    dt = time.perf_counter() - t0
    log = buf.getvalue()
    rows = {int(r["team_id"]): r for r in csv.DictReader(open(path))}
    return rows, dt, log, path


def compare(rows, stored):
    common = rows.keys() & stored.keys()
    d = {tid: float(rows[tid]["adj_em"]) - stored[tid] for tid in common}
    absd = [abs(v) for v in d.values()]
    worst = max(d, key=lambda t: abs(d[t])) if d else None
    return dict(n=len(common), only_run=len(rows.keys() - stored.keys()), only_stored=len(stored.keys() - rows.keys()),
                max=max(absd) if absd else None, mean=statistics.fmean(absd) if absd else None,
                n_over_0_01=sum(a > 0.01 for a in absd), n_over_0_1=sum(a > 0.1 for a in absd),
                worst=(rows[worst]["team_slug"], round(d[worst], 4)) if worst else None)


results = []
for y in SEASONS:
    season = Season.objects.get(year=y)
    ss = season.selection_sunday_date
    stored = {r["team_id"]: r["adj_em"] for r in TeamSeasonRatings.all_objects.filter(
        d1_q(season, "team"), season=season, is_pre_tournament=True).values("team_id", "adj_em")}
    a_rows, a_dt, a_log, _ = run(y, "--as-of", ss.isoformat())
    b_rows, b_dt, b_log, _ = run(y, "--pre-tournament")
    c_rows, c_dt, c_log, _ = run(y, "--as-of", ss.isoformat(), "--no-bpr-prior")
    prior_on = a_rows and next(iter(a_rows.values()))["use_bpr_prior"] == "1"
    res = dict(season=y, selection_sunday=ss.isoformat(), prior=prior_on,
               asof=compare(a_rows, stored), pre=compare(b_rows, stored),
               asof_vs_pre=compare(a_rows, {t: float(r["adj_em"]) for t, r in b_rows.items()}),
               noprior_vs_asof=compare(c_rows, {t: float(r["adj_em"]) for t, r in a_rows.items()}),
               t_asof=round(a_dt, 1), t_pre=round(b_dt, 1), t_noprior=round(c_dt, 1),
               iters_asof=[l for l in a_log.splitlines() if "Converged after" in l or "Did not converge" in l],
               iters_pre=[l for l in b_log.splitlines() if "Converged after" in l or "Did not converge" in l])
    results.append(res)
    print(json.dumps(res), flush=True)
json.dump(results, open(os.path.join(OUT, "closure.json"), "w"), indent=1)
