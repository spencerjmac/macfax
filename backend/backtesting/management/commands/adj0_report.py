"""
ADJ-0: assemble the report from the JSON summaries (no database access).

    python manage.py adj0_report --adj-dir ~/Workspace/macfax-runs/adj0 \
        --run1-summary ~/Workspace/macfax-runs/n1-walkforward/run1/summary.json \
        --amend-summary ~/Workspace/macfax-runs/adj0/amendA/summary.json --out docs/model_status/evidence/N1/ADJ0_report_2026-12-15.md
"""

from pathlib import Path

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "ADJ-0: markdown report from the check / PBP / bucket / rerun summaries"

    def add_arguments(self, parser):
        parser.add_argument("--adj-dir", required=True)
        parser.add_argument("--run1-summary", required=True)
        parser.add_argument("--amend-summary", default=None)
        parser.add_argument("--out", required=True)
        parser.add_argument("--log-hint", default="")

    def handle(self, *args, **o):
        from backtesting.adj0 import report
        md = report.build(Path(o["adj_dir"]).expanduser(), Path(o["run1_summary"]).expanduser(),
                          Path(o["amend_summary"]).expanduser() if o["amend_summary"] else None, o["log_hint"])
        Path(o["out"]).expanduser().write_text(md)
        self.stdout.write(f"wrote {o['out']} ({len(md)} bytes)")
