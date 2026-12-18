"""Dump full-season no-write solves to a file: snap.py <outfile> <mode|-> <season>...  (repr, so byte compare)."""
import io, sys, json, django, os
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()
from django.core.management import call_command
from ncaa.management.commands.compute_adjusted_ratings import Command
out, mode, seasons = sys.argv[1], sys.argv[2], sys.argv[3:]
from ncaa.models import PipelineConfig
cfg = PipelineConfig.get_config()
res = {}
for y in seasons:
    c = Command()
    kw = {} if mode == "-" else {"prior_mode": mode}
    call_command(c, season=y, no_write=True, stdout=io.StringIO(), **kw)
    res[y] = {"prior_mode": c.prior_mode, "solved": {str(k): v for k, v in sorted(c.solved.items())},
              "terms": {str(k): list(v) for k, v in sorted(c.team_terms.items())}}
with open(out, "w") as f:
    f.write(json.dumps(res, sort_keys=True, default=repr))
print({y: (r["prior_mode"], len(r["solved"])) for y, r in res.items()})
