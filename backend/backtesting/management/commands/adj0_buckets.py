"""
ADJ-0 check 3 (read-only on the database): MacFax vs Barttorvik vs last season's rating, 2014-2026, by games
played, month and predicted-margin bucket. Reads the 1b-3 per-game records and the S1 Torvik bundles.

    python manage.py adj0_buckets --run-dir ~/Workspace/macfax-runs/n1-walkforward/run1 \
        --torvik-dir ~/Workspace/macfax-runs/scorecard-s1/torvik_raw --out-dir ~/Workspace/macfax-runs/adj0
"""

import json
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import connection


class Command(BaseCommand):
    help = "ADJ-0: forecast accuracy by games played, month and predicted margin (read-only)"

    def add_arguments(self, parser):
        parser.add_argument("--run-dir", required=True)
        parser.add_argument("--torvik-dir", required=True)
        parser.add_argument("--out-dir", required=True)

    def handle(self, *args, **o):
        from backtesting.adj0 import buckets
        with connection.cursor() as cur:
            cur.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
        out = Path(o["out_dir"]).expanduser()
        out.mkdir(parents=True, exist_ok=True)
        res = buckets.run(Path(o["run_dir"]).expanduser(), Path(o["torvik_dir"]).expanduser(),
                          log=lambda s: self.stdout.write(s))
        (out / "buckets.json").write_text(json.dumps(res, indent=1, default=float))
        self.stdout.write(f"wrote {out / 'buckets.json'}")
