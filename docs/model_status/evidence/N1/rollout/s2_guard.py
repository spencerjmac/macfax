# Season guard check (read-only, writes nothing): run in the backend container with the mode at
# last_seasons:  docker compose exec -T backend python manage.py shell < s2_guard.py
#
# A full-season no-write solve of a season before 2027 must equal the projection solve whatever the
# mode, and 2027 must use V. "Equal" means max |diff| <= TOL over every team's AdjO, AdjD and tempo
# and over the prior terms, not an identical hash: the solver's team-game query has no ORDER BY and
# sums floats in row order, so two solves of the same inputs on prod differ by about 1e-13 (the guard
# diagnostic measured 7e-14 to 1.1e-13 between the two paths and 8.5e-14 between two runs of one path).
import io
from django.core.management import call_command
from ncaa.models import PipelineConfig
from ncaa.management.commands.compute_adjusted_ratings import Command

TOL = 1e-9          # far above float noise (1e-13), far below any real prior effect (V vs projection: > 1)
V_MIN = 1e-3        # 2027 under V must differ from the projection solve by more than this

cfg = PipelineConfig.get_config()
first = PipelineConfig.ADJ_PRIOR_V_FIRST_SEASON
print(f"guard check: adj_prior_mode={cfg.adj_prior_mode}; V first season {first}; tolerance {TOL:g}")
bad = []
if cfg.adj_prior_mode != "last_seasons":
    bad.append("mode is not last_seasons: run this after the switch")
if first != 2027:
    bad.append(f"ADJ_PRIOR_V_FIRST_SEASON is {first}, expected 2027 (wrong code deployed?)")


def solve(year, **kw):
    c, out = Command(), io.StringIO()
    call_command(c, season=year, no_write=True, stdout=out, **kw)
    return c, "Season guard:" in out.getvalue()


def max_diff(x, y):
    """Max |diff| over teams in both solves of AdjO, AdjD, tempo and the prior terms; and the team-set mismatch."""
    ids = set(x.solved) & set(y.solved)
    mism = len(set(x.solved) ^ set(y.solved))
    m = 0.0
    for t in ids:
        for f in ("aor", "adr", "pace"):
            m = max(m, abs(x.solved[t][f] - y.solved[t][f]))
        for a, b in zip(x.team_terms[t], y.team_terms[t]):
            m = max(m, abs(a - b))
    return m, mism, len(ids)


for year in (2026, 2025):
    a, said = solve(year)                                 # the config mode (last_seasons)
    b, _ = solve(year, prior_mode="projection")           # what the solve was before V
    d, mism, n = max_diff(a, b)
    ok = a.prior_mode == b.prior_mode and a.prior_mode != "last_seasons" and said and d <= TOL and mism == 0
    print(f"{year}: config mode -> prior {a.prior_mode}; --prior-mode projection -> {b.prior_mode}; "
          f"guard message {said}; {n} teams, {mism} in one solve only; max|diff| {d:.2e}; "
          f"{'IDENTICAL (within tolerance)' if ok else 'DIFFERENT'}")
    if not ok:
        bad.append(f"{year}: guarded solve differs from the projection solve (max|diff| {d:.2e}, tolerance {TOL:g})")

c27, said27 = solve(2027)
p27, _ = solve(2027, prior_mode="projection")
d27, mism27, n27 = max_diff(c27, p27)
ok27 = c27.prior_mode == "last_seasons" and not said27 and d27 > V_MIN
print(f"2027: config mode -> prior {c27.prior_mode}; guard message {said27}; {n27} teams; "
      f"max|diff| vs the projection solve {d27:.2e}; {'V APPLIES' if ok27 else 'WRONG'}")
if not ok27:
    bad.append("2027 does not use V (or equals the projection solve)")
print("S2 GUARD FAILED: " + "; ".join(bad) if bad else "S2 GUARD OK")
