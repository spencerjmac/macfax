# R-prep control: the live configuration (model 1.0) recomputed in memory (--no-write) against the stored ratings,
# full season and Selection Sunday, 2005-2027: the drift that has nothing to do with V. Read-only.
# Run: python manage.py shell -c "exec(open('<this file>').read())"
import io, json, os, statistics, time
from django.core.management import call_command
from ncaa.management.commands.compute_adjusted_ratings import Command as Solver
from ncaa.models import Season, TeamSeasonRatings
from ncaa.utils.d1 import d1_q

OUT = os.path.expanduser(os.environ.get("R_OUT", "~/Workspace/macfax-runs/rollout-v"))
rows = []
for y in range(2005, 2028):
    season = Season.objects.get(year=y)
    for pre in ((False, True) if y < 2027 else (False,)):
        stored = {t: em for t, em in TeamSeasonRatings.all_objects.filter(
            d1_q(season, "team"), season=season, is_pre_tournament=pre).values_list("team_id", "adj_em")}
        s = Solver(); t0 = time.perf_counter()
        call_command(s, season=str(y), no_write=True, pre_tournament=pre, stdout=io.StringIO())
        dt = time.perf_counter() - t0
        d = [abs((r["aor"] - r["adr"]) - stored[t]) for t, r in s.solved.items() if t in stored]
        rows.append({"season": y, "pre": pre, "teams": len(d), "max": max(d), "mean": statistics.fmean(d),
                     "over_0_01": sum(x > 0.01 for x in d), "prior": s.prior_mode, "seconds": round(dt, 1)})
        print(json.dumps(rows[-1]), flush=True)
json.dump(rows, open(os.path.join(OUT, "control_drift.json"), "w"), indent=1)
