"""
cfb_cross_check: the weekly in-season check. For games final since a date, compare CFBD with ESPN: final score and
play count. Read-only on the database; prints mismatches.

    python manage.py cfb_cross_check --since 2026-12-05

Fetches fresh from both sources into <CFB_CACHE_DIR>/xcheck, so the ingest's raw cache (what the stored rows were
built from) is left as it is. CFBD calls: /games once, /plays once per (season type, week) with a new final; they
count in the shared monthly counter. Exit 1 on a final mismatch (plan: finals must match 100%); play-count
differences are listed and do not fail.
"""

import sys
from collections import Counter
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from cfb import ingest_detail as D
from cfb.disk import DiskFloorReached, check_floor
from cfb.ingest import level_of, parse_start
from cfb.management.commands.cfb_check_espn_finals import Command as EspnFinals
from cfb.models import CFBGame
from cfb.providers.cfbd import COUNTER_FILE, CallBudgetExceeded, CallCounter, CFBDClient
from cfb.providers.espn import ESPNClient
from cfb.providers.http import FetchFailed, SourceBlocked

ET = ZoneInfo("America/New_York")


def espn_play_count(summary: dict) -> int:
    drives = summary.get("drives") or {}
    blocks = (drives.get("previous") or []) + ([drives["current"]] if drives.get("current") else [])
    return len({p.get("id") for d in blocks for p in d.get("plays") or []})


class Command(BaseCommand):
    help = "Compare CFBD and ESPN finals and play counts for games final since --since (read-only)."

    def add_arguments(self, parser):
        parser.add_argument("--since", type=date.fromisoformat, required=True, help="US Eastern date, YYYY-MM-DD")
        parser.add_argument("--season", type=int, help="Start year (default: from --since)")
        parser.add_argument("--max-calls", type=int, default=10)

    def handle(self, *args, **o):
        since = o["since"]
        season = o["season"] or (since.year - 1 if since.month < 3 else since.year)
        root = Path(settings.CFB_CACHE_DIR)
        guard = lambda: check_floor(1024 ** 2, "fetch")  # noqa: E731
        cfbd = CFBDClient(cache_root=root / "xcheck", max_calls=o["max_calls"], disk_guard=guard)
        cfbd.counter = CallCounter(root / COUNTER_FILE)
        espn = ESPNClient(cache_root=root / "xcheck", disk_guard=guard)
        try:
            bad = self._run(cfbd, espn, season, since)
        except (SourceBlocked, CallBudgetExceeded, DiskFloorReached, FetchFailed) as exc:
            raise CommandError(f"STOP: {exc} (CFBD calls used {cfbd.requests_made})")
        finally:
            self.stdout.write(f"\nCFBD calls used: {cfbd.requests_made} (counted this month "
                              f"{cfbd.counter.this_month()}); ESPN requests {espn.requests_made}")
        if bad:
            sys.exit(1)

    def _run(self, cfbd, espn, season, since) -> int:
        new = [r for r in cfbd.games(season, refresh=True)
               if r.get("completed") and parse_start(r["startDate"]).astimezone(ET).date() >= since
               and "fbs" in (level_of(r.get("homeClassification")), level_of(r.get("awayClassification")))]
        self.stdout.write(f"{season}: {len(new)} games final since {since}")
        cfbd_plays, other_feed = Counter(), Counter()
        for st, week in sorted({(r["seasonType"], r["week"]) for r in new}):
            seen = set()
            for p in cfbd.plays(season, week, st, refresh=True):
                gid, key = int(p["gameId"]), (p["gameId"], p["id"])
                if key in seen:
                    continue
                seen.add(key)
                (cfbd_plays if D.is_espn_id(p["id"]) else other_feed)[gid] += 1
        ours = {g.espn_id: g for g in CFBGame.objects.filter(espn_id__in=[int(r["id"]) for r in new])}

        finals, counts, unknown, stale = [], [], [], []
        for r in sorted(new, key=lambda r: (r["startDate"], int(r["id"]))):
            gid = int(r["id"])
            label = f"{gid} wk{r['week']} {r.get('awayTeam')} @ {r.get('homeTeam')}"
            summary = espn.summary(gid, refresh=True)
            ev = EspnFinals._from_summary(summary)
            c, e = (r.get("homePoints"), r.get("awayPoints")), (ev["home_score"], ev["away_score"])
            if not ev["completed"] or c != e:
                finals.append(f"{label}: CFBD {c[0]}-{c[1]} | ESPN {e[0]}-{e[1]} completed={ev['completed']}")
            n_c, n_e = cfbd_plays.get(gid, 0), espn_play_count(summary)
            if n_c != n_e or not n_c:   # both empty is a mismatch too: a final game with no plays
                extra = f" (+{other_feed[gid]} CFBD other-feed rows)" if other_feed[gid] else ""
                counts.append((abs(n_c - n_e), f"{label}: CFBD {n_c}{extra} | ESPN {n_e}"))
            g = ours.get(gid)
            if g is None:
                unknown.append(label)
            elif not g.completed or (g.home_points, g.away_points) != c:
                stale.append(f"{label}: stored {g.home_points}-{g.away_points} completed={g.completed}")

        self.stdout.write(f"\nFinal mismatches: {len(finals)}")
        for line in finals:
            self.stdout.write(f"  {line}")
        self.stdout.write(f"Play-count mismatches: {len(counts)} of {len(new)} games")
        for _, line in sorted(counts, key=lambda x: -x[0]):
            self.stdout.write(f"  {line}")
        self.stdout.write(f"Not in the games layer: {len(unknown)}; stored final out of date: {len(stale)}")
        for line in unknown[:10] + stale[:10]:
            self.stdout.write(f"  {line}")
        return len(finals)
