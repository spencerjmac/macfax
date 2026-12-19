# Model 2.1 season guard check (read-only, writes nothing): run in the backend container AFTER the switch to
# 2.1 and its 2027 chain:   docker compose exec -T backend python manage.py shell < guard_21.py
#
# With the stored config at 2.1 (last_seasons + model_21), a no-write solve of a season before 2027 must equal
# the same solve with model_21 off (and the projection solve: the V guard), carry no luck rescoring, and its
# forecasts must use no weights; 2027 must carry the rescoring and differ from the 2.0 solve. "Equal" = max |diff|
# <= TOL over AdjO, AdjD, tempo and the prior terms (repeated solves differ by ~1e-13 on prod, R_prep guard diag).
import copy
import io
from unittest import mock

from django.core.management import call_command

from api.matchup_engine import forecast_game_unrounded
from ncaa.management.commands.compute_adjusted_ratings import Command
from ncaa.models import PipelineConfig

TOL = 1e-9
MIN_21 = 1e-3       # 2027 under 2.1 must differ from 2.0 by more than this

cfg = PipelineConfig.get_config()
off = copy.copy(cfg)
off.model_21 = False      # 2.0, in memory only
print(f"guard check 2.1: adj_prior_mode={cfg.adj_prior_mode} model_21={cfg.model_21} "
      f"(model {cfg.ratings_model_version}); first season {PipelineConfig.MODEL_21_FIRST_SEASON}; tolerance {TOL:g}")
bad = []
if cfg.ratings_model_version != "2.1":
    bad.append("config is not model 2.1: run this after the switch")
if (PipelineConfig.MODEL_21_FIRST_SEASON, PipelineConfig.ADJ_PRIOR_V_FIRST_SEASON) != (2027, 2027):
    bad.append("a first-season constant is not 2027 (wrong code deployed?)")


def solve(year, conf=None, **kw):
    c, out = Command(), io.StringIO()
    if conf is None:
        call_command(c, season=year, no_write=True, stdout=out, **kw)
    else:
        with mock.patch.object(PipelineConfig, "get_config", return_value=conf):
            call_command(c, season=year, no_write=True, stdout=out, **kw)
    return c, out.getvalue()


def max_diff(x, y):
    ids = set(x.solved) & set(y.solved)
    m = 0.0
    for t in ids:
        for f in ("aor", "adr", "pace"):
            m = max(m, abs(x.solved[t][f] - y.solved[t][f]))
        for a, b in zip(x.team_terms[t], y.team_terms[t]):
            m = max(m, abs(a - b))
    return m, len(set(x.solved) ^ set(y.solved)), len(ids)


kw = dict(adj_o_a=115.0, adj_d_a=96.0, adj_em_a=19.0, tempo_a=70.0, adj_o_b=104.0, adj_d_b=103.0, adj_em_b=1.0,
          tempo_b=66.0, nat_avg_ortg=106.0, hca_points=3.2, sigma=11.0, site="home")
for year in (2026, 2025):
    a, out_a = solve(year)                         # stored config: 2.1
    b, _ = solve(year, off)                        # 2.0
    p, _ = solve(year, prior_mode="projection")    # the projection solve (what is stored for 2005-2026)
    d_ab, mism_ab, n = max_diff(a, b)
    d_ap, mism_ap, _ = max_diff(a, p)
    w = PipelineConfig.forecast_weights(year)
    f_same = forecast_game_unrounded(**kw, eff_weights=w) == forecast_game_unrounded(**kw)
    ok = (a.luck is None and "Season guard: model 2.1 applies from 2027" in out_a and w is None and f_same
          and d_ab <= TOL and d_ap <= TOL and mism_ab == mism_ap == 0 and a.prior_mode == "projection")
    print(f"{year}: luck {a.luck}; prior {a.prior_mode}; {n} teams; vs 2.0 max|diff| {d_ab:.2e}; vs projection "
          f"{d_ap:.2e}; forecast weights {w}; {'IDENTICAL (within tolerance)' if ok else 'DIFFERENT'}")
    if not ok:
        bad.append(f"{year}: guarded season is not the 2.0 / projection solve, or has luck or weights")

c27, out27 = solve(2027)
v27, _ = solve(2027, off)
d27, mism27, n27 = max_diff(c27, v27)
w27 = PipelineConfig.forecast_weights(2027)
ok27 = (c27.luck is not None and c27.prior_mode == "last_seasons" and "Season guard" not in out27
        and d27 > MIN_21 and w27 == PipelineConfig.FORECAST_EFF_WEIGHTS)
print(f"2027: luck {c27.luck}; prior {c27.prior_mode}; {n27} teams; vs 2.0 max|diff| {d27:.3f}; forecast weights "
      f"{w27}; {'2.1 APPLIES' if ok27 else 'WRONG'}")
if not ok27:
    bad.append("2027 does not run model 2.1")
from ncaa.models import NationalAverages
sig = {y: NationalAverages.objects.filter(season__year=y).values_list("prediction_sigma", flat=True).first()
       for y in (2026, 2027)}
print(f"prediction_sigma: 2027 {sig[2027]} (2.1 rule {PipelineConfig.FORECAST_SIGMA_21}); 2026 {sig[2026]} (as stored)")
if sig[2027] != PipelineConfig.FORECAST_SIGMA_21:
    bad.append("2027 prediction_sigma is not FORECAST_SIGMA_21 (compute_sigma did not run under 2.1?)")
print("GUARD 2.1 FAILED: " + "; ".join(bad) if bad else "GUARD 2.1 OK")
