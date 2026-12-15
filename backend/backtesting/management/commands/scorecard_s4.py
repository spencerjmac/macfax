"""
Scorecard S4 (local DB read-only): NBA team metrics. See backtesting/scorecard/s4.py.

    python manage.py scorecard_s4 --elo ~/Workspace/macfax-runs/scorecard-s4/538/nba-elo_nbaallelo.csv \
        --out-dir ~/Workspace/macfax-runs/scorecard-s4/run1
"""

from __future__ import annotations

import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import connection


class Command(BaseCommand):
    help = "Scorecard S4: NBA matchup baselines, Four Factor Index weights, Crystal Ball leave-one-out (read-only)"

    def add_arguments(self, parser):
        parser.add_argument("--elo", required=True)
        parser.add_argument("--out-dir", required=True)

    def handle(self, *args, **o):
        from backtesting.scorecard import s4, s4_report

        with connection.cursor() as cur:
            cur.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
        out = Path(o["out_dir"]).expanduser()
        out.mkdir(parents=True, exist_ok=True)
        meta = {"started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "commit": subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                                         cwd=Path(__file__).resolve().parent).stdout.strip()}
        recs = s4.walk(lambda m: self.stdout.write(m))
        meta["elo_join"] = s4.join_elo(recs, s4.load_elo(Path(o["elo"]).expanduser()))
        s4.fit_elo_scale(recs)
        overlap = [r for r in recs if "elo_m" in r and "elof_m" in r]
        mu = {
            "all": s4.score(recs, ("adj", "prod", "raw", "last", "home")),
            "elo_overlap": s4.score(overlap, ("adj", "prod", "raw", "last", "home", "elo", "elof", "elofit")),
            "centring": s4.centring_check(recs),
        }
        self.stdout.write("matchup done")
        ffi = s4.ffi_part(recs)
        self.stdout.write("ffi done")
        cb = s4.cb_part()
        meta["finished_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        s4_report.write(out, meta, mu, ffi, cb)
        self.stdout.write(f"Done: {out}")
