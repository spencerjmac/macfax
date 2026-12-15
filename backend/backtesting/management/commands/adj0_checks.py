"""
ADJ-0 check 2 (read-only on the database): rating identities, 0-0 finals / 0.10c, fresh solve vs stored, neutral flags.

    python manage.py adj0_checks --out-dir ~/Workspace/macfax-runs/adj0
"""

import json
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import connection


class Command(BaseCommand):
    help = "ADJ-0: stored-rating identities, 0.10c status, neutral-site flags (read-only)"

    def add_arguments(self, parser):
        parser.add_argument("--out-dir", required=True)
        parser.add_argument("--skip-fresh", action="store_true")

    def handle(self, *args, **o):
        from backtesting.adj0 import checks as c
        from ncaa.models import TeamSeasonRatings
        with connection.cursor() as cur:
            cur.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
        out = Path(o["out_dir"]).expanduser()
        out.mkdir(parents=True, exist_ok=True)
        seasons = sorted(set(TeamSeasonRatings.objects.values_list("season__year", flat=True)))
        self.stdout.write(f"seasons with ratings: {seasons[0]}..{seasons[-1]} ({len(seasons)})")
        res = {"seasons": seasons}
        res["identities"] = c.identities()
        self.stdout.write("identities done")
        res["zero_zero"] = c.zero_zero(seasons)
        self.stdout.write("0-0 done")
        res["neutral_spot"] = c.neutral_spot()
        res["neutral_flags"] = c.neutral_flags(seasons)
        self.stdout.write("neutral done")
        if not o["skip_fresh"]:
            res["fresh_vs_stored"] = c.fresh_vs_stored(seasons)
            self.stdout.write("fresh done")
        (out / "checks.json").write_text(json.dumps(res, indent=1, default=str))
        self.stdout.write(f"wrote {out / 'checks.json'}")
