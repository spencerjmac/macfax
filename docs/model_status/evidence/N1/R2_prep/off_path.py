# R2-prep: the code with model_21 off must solve and forecast exactly as main before it (read-only).
# Run from each checkout's backend/: OFF_OUT=<file> python manage.py shell -c "exec(open('<this file>').read())"
# Dumps no-write solves (2027 under V and under projection, 2026 projection) and forecasts of fixed inputs.
import io
import json
import os

from django.core.management import call_command

from api.matchup_engine import forecast_game_unrounded
from ncaa.management.commands.compute_adjusted_ratings import Command

out = {}
for year, mode in ((2027, "last_seasons"), (2027, "projection"), (2026, "projection")):
    c = Command()
    call_command(c, season=year, no_write=True, prior_mode=mode, stdout=io.StringIO())
    out[f"{year} {mode}"] = {str(t): [r["aor"], r["adr"], r["pace"]] for t, r in sorted(c.solved.items())}
out["forecast"] = [forecast_game_unrounded(adj_o_a=o, adj_d_a=d, adj_em_a=o - d, tempo_a=70.0, adj_o_b=105.0,
                                           adj_d_b=104.0, adj_em_b=1.0, tempo_b=67.0, nat_avg_ortg=106.0,
                                           hca_points=3.3, sigma=10.7, site=s)
                   for o, d in ((118.0, 95.0), (100.0, 110.0)) for s in ("home", "away", "neutral")]
json.dump(out, open(os.environ["OFF_OUT"], "w"), sort_keys=True, default=repr)
print("dumped", {k: len(v) for k, v in out.items()})
