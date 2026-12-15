"""
Scorecard S5 (local DB read-only): NBA MPR next-season stint prediction vs RAPTOR / PREDATOR / LEBRON, and NBA
Wins Added closure (with RAPTOR WAR). See backtesting/scorecard/s5.py. RAPTOR files are read from
~/Workspace/macfax-runs/scorecard-s5/538 (outside git).

    python manage.py scorecard_s5 --out-dir ~/Workspace/macfax-runs/scorecard-s5/run1            # compute + report
    python manage.py scorecard_s5 --out-dir ~/Workspace/macfax-runs/scorecard-s5/run1 --report   # report from pickle
"""

from __future__ import annotations

import pickle
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import connection


class Command(BaseCommand):
    help = "Scorecard S5: NBA MPR stint prediction vs RAPTOR/LEBRON; NBA Wins Added closure (read-only)"

    def add_arguments(self, parser):
        parser.add_argument("--out-dir", required=True)
        parser.add_argument("--report", action="store_true", help="Rebuild the reports from results.pkl only")

    def handle(self, *args, **o):
        from backtesting.scorecard import s5, s5_report

        with connection.cursor() as cur:
            cur.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
        out = Path(o["out_dir"]).expanduser()
        out.mkdir(parents=True, exist_ok=True)
        pk = out / "results.pkl"
        if o["report"]:
            meta, st, wa = pickle.load(open(pk, "rb"))
        else:
            meta = {"started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "commit": subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                                             text=True, cwd=Path(__file__).resolve().parent).stdout.strip(),
                    "dirty": bool(subprocess.run(["git", "status", "--porcelain", "--", "."], capture_output=True,
                                                 text=True, cwd=Path(__file__).resolve().parents[2]).stdout.strip())}
            log = lambda m: self.stdout.write(m)  # noqa: E731
            st = s5.stints_part(log)
            wa = s5.wadd_part(log)
            meta["finished_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            pickle.dump((meta, st, wa), open(pk, "wb"))
        s5_report.write(out, meta, st, wa)
        self.stdout.write(f"Done: {out}")
