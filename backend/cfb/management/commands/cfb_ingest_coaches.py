"""
cfb_ingest_coaches: head coaches by team-season from CFBD /coaches (DATA-1).

    python manage.py cfb_ingest_coaches --from 2005 --to 2026

One CFBD call (minYear..maxYear, cached gzipped under CFB_CACHE_DIR; a rerun spends none unless --refresh). Rows are
matched to teams by CFBD teamId (= ESPN id). Replaces the coach rows of the seasons in range; writes only
cfb_cfbcoachseason. Reports rows per season and FBS team-seasons without a coach row.
"""

import sys

from django.core.management.base import BaseCommand

from cfb.disk import GIB, DiskFloorReached, check_floor
from cfb.ingest_coaches import fbs_coverage, parse_coaches, write_coaches
from cfb.models import CFBCoachSeason
from cfb.providers.cfbd import CallBudgetExceeded, CFBDClient
from cfb.providers.http import SourceBlocked


class Command(BaseCommand):
    help = "Ingest CFB head coaches by team-season from CFBD /coaches."

    def add_arguments(self, parser):
        parser.add_argument("--from", dest="first", type=int, default=2005)
        parser.add_argument("--to", dest="last", type=int, default=2026)
        parser.add_argument("--refresh", action="store_true")
        parser.add_argument("--max-calls", type=int, default=3)

    def handle(self, *args, **o):
        cfbd = CFBDClient(max_calls=o["max_calls"], disk_guard=lambda: check_floor(50 * 1024 ** 2, "fetch"))
        try:
            free = check_floor(50 * 1024 ** 2, "coaches write")
            self.stdout.write(f"Disk: {free / GIB:.2f} GiB free")
            rows = cfbd.coaches(o["first"], o["last"], refresh=o["refresh"])
            parsed = parse_coaches(rows, o["first"], o["last"])
            self.stdout.write(f"/coaches: {len(rows)} coaches, {len(parsed)} coach-team-seasons in {o['first']}-{o['last']}")
            self.stdout.write(f"Coaches: {write_coaches(parsed, o['first'], o['last'])}")
        except (SourceBlocked, CallBudgetExceeded, DiskFloorReached) as exc:
            self.stderr.write(self.style.ERROR(f"STOP: {exc}"))
            sys.exit(1)
        finally:
            self.stdout.write(f"CFBD requests this run: {cfbd.requests_made} (cache hits {cfbd.cache_hits}); "
                              f"calls counted this month: {cfbd.counter.this_month()}")
        cov = fbs_coverage(o["first"], o["last"])
        for season, c in cov.items():
            n = CFBCoachSeason.objects.filter(season=season).count()
            self.stdout.write(f"{season}: {n} coach rows; FBS team-seasons {c['fbs']}, with a coach row {c['with_coach']}"
                              + (f", missing {c['missing'][:12]}" if c["missing"] else ""))
