"""
ADJ-0 check 2(e) (read-only on the database; fetches ESPN summaries, cached under --out-dir):
formula possessions against possessions counted from play-by-play, 2015-2026, a seeded sample per season.

    python manage.py adj0_pbp --out-dir ~/Workspace/macfax-runs/adj0
"""

import json
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import connection


class Command(BaseCommand):
    help = "ADJ-0: formula possessions vs play-by-play possessions on a seeded sample (read-only)"

    def add_arguments(self, parser):
        parser.add_argument("--out-dir", required=True)
        parser.add_argument("--per-season", type=int, default=50)
        parser.add_argument("--sleep", type=float, default=1.0)

    def handle(self, *args, **o):
        from backtesting.adj0 import pbp
        with connection.cursor() as cur:
            cur.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
        out = Path(o["out_dir"]).expanduser()
        out.mkdir(parents=True, exist_ok=True)
        rows = pbp.run(out, per_season=o["per_season"], sleep=o["sleep"], log=lambda s: self.stdout.write(s))
        (out / "pbp_rows.json").write_text(json.dumps(rows))
        summ = pbp.summarise(rows)
        (out / "pbp_summary.json").write_text(json.dumps(summ, indent=1))
        self.stdout.write(json.dumps(summ["all"], indent=1))
