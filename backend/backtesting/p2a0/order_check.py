"""
P2a0 part 2: dump the production --as-of solve under V at full precision, for a before / after comparison of the
ORDER BY added to compute_adjusted_ratings' team-game load (docs/model_status/prereg/N1_P2a0_hca.md).

    python -m backtesting.p2a0.order_check dump OUT.json     # run once per code version, same database
    python -m backtesting.p2a0.order_check compare A.json B.json

dump: for the start-check cutoffs and one mid-season cutoff (Feb 1) per counted season, `compute_adjusted_ratings
--as-of` with the last-seasons prior (the guard's first season is patched in this process only); every team's
AdjO, AdjD and tempo as repr strings. Read-only (--as-of never writes).
"""
import io
import json
import os
import sys
from datetime import date

CUTOFFS = [(2015, date(2015, 1, 15)), (2020, date(2020, 2, 15)), (2025, date(2025, 3, 1))] + \
          [(y, date(y, 2, 1)) for y in (2014, 2015, 2016, 2017, 2018, 2019, 2020, 2022, 2023, 2024, 2025, 2026)]
TOL = 1e-9


def dump(out):
    import django
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    django.setup()
    from django.core.management import call_command
    from django.db import connection
    from ncaa.management.commands.compute_adjusted_ratings import Command
    from ncaa.models import PipelineConfig
    with connection.cursor() as cur:
        cur.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
    PipelineConfig.ADJ_PRIOR_V_FIRST_SEASON = 2000
    res = {}
    for year, cutoff in CUTOFFS:
        c = Command()
        call_command(c, season=year, as_of=cutoff, prior_mode="last_seasons", stdout=io.StringIO(), stderr=io.StringIO())
        assert c.prior_mode == "last_seasons", c.prior_mode
        res[f"{year}_{cutoff}"] = {str(t): [repr(r["aor"]), repr(r["adr"]), repr(r["pace"])]
                                   for t, r in sorted(c.solved.items())}
    json.dump(res, open(out, "w"))
    print(f"wrote {len(res)} solves to {out}")


def compare(a, b):
    A, B = json.load(open(a)), json.load(open(b))
    worst, n_diff, n = 0.0, 0, 0
    for k in A:
        assert set(A[k]) == set(B[k]), f"{k}: team sets differ"
        m = 0.0
        for t in A[k]:
            for x, y in zip(A[k][t], B[k][t]):
                d = abs(float(x) - float(y))
                n += 1
                n_diff += (x != y)
                m = max(m, d)
        worst = max(worst, m)
        print(f"{k}: {len(A[k])} teams, max |diff| {m:.3e}")
    print(f"overall: {len(A)} solves, {n} values, {n_diff} not bit-identical, max |diff| {worst:.3e}; "
          f"{'PASS' if worst <= TOL else 'FAIL'} (tolerance {TOL:g})")
    return worst <= TOL


if __name__ == "__main__":
    if sys.argv[1] == "dump":
        dump(sys.argv[2])
    else:
        sys.exit(0 if compare(sys.argv[2], sys.argv[3]) else 1)
