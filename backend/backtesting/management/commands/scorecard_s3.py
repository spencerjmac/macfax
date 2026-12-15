"""
Scorecard S3 (local DB read-only): NCAA player metrics. See backtesting/scorecard/s3.py.

Step 1, once per season (about 4 minutes each; run seasons in separate processes if memory allows):
    python manage.py scorecard_s3 --out-dir ~/Workspace/macfax-runs/scorecard-s3/run1 --compute 2021 2022
Step 2, the reports from the cached seasons:
    python manage.py scorecard_s3 --out-dir ~/Workspace/macfax-runs/scorecard-s3/run1 \
        --torvik-dir ~/Workspace/macfax-runs/scorecard-s3/torvik_raw --report
"""

from __future__ import annotations

import json
import pickle
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

KEEP = ("id", "player_id", "team_id", "mpg", "gp", "d1", "updated", "obpr", "dbpr", "bpr", "box_obpr", "box_dbpr",
        "box_bpr", "obpr_source", "dbpr_source", "bpr_source", "off_poss", "def_poss")


def commit() -> str:
    return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                          cwd=Path(__file__).resolve().parent).stdout.strip()


class Command(BaseCommand):
    help = "Scorecard S3: MPR vs EvanMiya lineups, W.Add closure, player FFI (read-only)"

    def add_arguments(self, parser):
        parser.add_argument("--out-dir", required=True)
        parser.add_argument("--compute", type=int, nargs="+", default=None)
        parser.add_argument("--report", action="store_true")
        parser.add_argument("--torvik-dir", default=None)

    def handle(self, *args, **o):
        import logging
        logging.disable(logging.WARNING)
        from backtesting.scorecard import s3
        s3.read_only()
        out = Path(o["out_dir"]).expanduser()
        (out / "cache").mkdir(parents=True, exist_ok=True)
        for y in o["compute"] or []:
            t0 = time.time()
            m = s3.mpr_capture(y)
            t1 = time.time()
            f = s3.ffi_capture(y)
            t2 = time.time()
            e = s3.em_ratings(y)
            rec = {"season": y, "commit": commit(), "computed_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                   "rows": [{k: r.get(k) for k in KEEP} for r in m["rows"]], "means": m["means"],
                   "phases": m["phases"], "truthful": m["truthful"], "ffi": f, "em": e,
                   "seconds": {"mpr": round(t1 - t0), "ffi": round(t2 - t1), "em": round(time.time() - t2)}}
            with open(out / "cache" / f"{y}.pkl", "wb") as fh:
                pickle.dump(rec, fh)
            upd = sum(1 for r in m["rows"] if r["updated"])
            self.stdout.write(f"{y}: {len(m['rows'])} rows ({upd} rewritten), ffi {len(f['qualified'])} qualified, "
                              f"EM {e['n_matched']}/{e['n_em']} matched; {rec['seconds']}")
        if o["report"]:
            from backtesting.scorecard import s3_report
            if not o["torvik_dir"]:
                raise CommandError("--report needs --torvik-dir")
            s3_report.run(out, Path(o["torvik_dir"]).expanduser(), commit(), self.stdout)
