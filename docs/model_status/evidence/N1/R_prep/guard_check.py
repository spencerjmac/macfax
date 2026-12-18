# Season guard check (read-only, writes nothing): run in the backend container after the switch, with the
# mode at last_seasons:  docker compose exec -T backend python manage.py shell < backups/rollout-v/s2_guard.py
# A full-season no-write solve of a past season must be identical (same hash of every solved rating and
# prior term) whether the mode is last_seasons (config) or projection (--prior-mode); 2027 must use V.
import hashlib, io, json
from django.core.management import call_command
from ncaa.models import PipelineConfig
from ncaa.management.commands.compute_adjusted_ratings import Command

cfg = PipelineConfig.get_config()
first = PipelineConfig.ADJ_PRIOR_V_FIRST_SEASON
print(f"guard check: adj_prior_mode={cfg.adj_prior_mode}; V first season {first}")
bad = []
if cfg.adj_prior_mode != "last_seasons":
    bad.append("mode is not last_seasons: run this after the switch")
if first != 2027:
    bad.append(f"ADJ_PRIOR_V_FIRST_SEASON is {first}, expected 2027 (wrong code deployed?)")


def solve(year, **kw):
    c, out = Command(), io.StringIO()
    call_command(c, season=year, no_write=True, stdout=out, **kw)
    blob = json.dumps({"s": {str(k): v for k, v in sorted(c.solved.items())},
                       "t": {str(k): list(v) for k, v in sorted(c.team_terms.items())}}, sort_keys=True, default=repr)
    return c.prior_mode, hashlib.sha256(blob.encode()).hexdigest()[:16], "Season guard:" in out.getvalue(), len(c.solved)


for year in (2026, 2025):
    mode_cfg, h_cfg, said, n = solve(year)                               # the config mode (last_seasons)
    mode_proj, h_proj, _, _ = solve(year, prior_mode="projection")       # what the solve was before V
    ok = (mode_cfg == mode_proj and h_cfg == h_proj and said and mode_cfg != "last_seasons")
    print(f"{year}: config mode -> prior {mode_cfg}, hash {h_cfg}; --prior-mode projection -> {mode_proj}, "
          f"hash {h_proj}; guard message {said}; {n} teams; {'IDENTICAL' if ok else 'DIFFERENT'}")
    if not ok:
        bad.append(f"{year}: guarded solve differs from the projection solve")

mode27, h27, said27, n27 = solve(2027)
_, h27p, _, _ = solve(2027, prior_mode="projection")
ok27 = mode27 == "last_seasons" and not said27 and h27 != h27p
print(f"2027: config mode -> prior {mode27}, hash {h27}; projection hash {h27p}; guard message {said27}; "
      f"{n27} teams; {'V APPLIES' if ok27 else 'WRONG'}")
if not ok27:
    bad.append("2027 does not use V (or equals the projection solve)")
print("S2 GUARD FAILED: " + "; ".join(bad) if bad else "S2 GUARD OK")
