"""
2026-27: clear the stale NET ranks on season 2027 (task 0.2, NCAA team page redesign).

Off-season the ncaa-api NET endpoint kept serving the 2025-26 final ("Through Games Apr. 06 2026"),
and fetch_net_rankings wrote it onto 2027 every night until the date guard (9d66d34). Prod 2026-11-29:
365 of 366 2027 rating rows carry a net_rank, every one equal to the team's 2025-26 final NET.
The guard keeps new stale writes out; this script clears the ones already there.

  python data_fixes/2026-11-29_clear_stale_net_2027.py                                   # rehearsal (rolled back)
  python data_fixes/2026-11-29_clear_stale_net_2027.py --apply --backup FILE [--expect N]
  python data_fixes/2026-11-29_clear_stale_net_2027.py --restore FILE [--apply]          # put the backup back

Run from backend/.

- Scope: every 2027 TeamSeasonRatings row (live and pre-tournament) whose net_rank is set.
- Payload check first: if the NET payload is dated inside the 2026-27 season, the NCAA has published the
  new NET and the nightly overwrites the stale values itself; the script then refuses (re-scope it to the
  rows that payload did not reach, alias misses, instead of clearing everything).
- --apply requires --backup FILE (must not exist). The CSV (id, team_id, team, is_pre_tournament,
  net_rank) is written and fsynced before the UPDATE, inside the same transaction; the UPDATE only
  matches rows whose net_rank still equals the backed-up value.
- --restore FILE sets net_rank back from a backup, only on 2027 rows whose net_rank is still NULL.
"""

import argparse
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()

from django.db import transaction  # noqa: E402

from ncaa.models import TeamSeasonRatings  # noqa: E402

SEASON = 2027
FIELDS = ["id", "team_id", "team", "is_pre_tournament", "net_rank"]


class Rehearsal(Exception):
    pass


def payload_check():
    """Refuse when the live NET payload is dated inside the season (the nightly is writing real NET)."""
    import requests
    from django.conf import settings

    from ncaa.management.commands.fetch_net_rankings import net_date_in_season, parse_net_updated

    base = getattr(settings, "NCAA_API_BASE_URL", "https://ncaa-api.henrygd.me").rstrip("/")
    url = f"{base}/rankings/basketball-men/d1/ncaa-mens-basketball-net-rankings"
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    updated = resp.json().get("updated")
    d = parse_net_updated(updated)
    print(f"NET payload updated: {updated!r} -> {d}")
    if net_date_in_season(d, SEASON):
        sys.exit(f"REFUSED: the payload is dated inside season {SEASON}; the nightly overwrites the stale "
                 f"NET itself. Re-scope to the rows it did not reach instead of clearing all.")
    if d is None:
        sys.exit("REFUSED: payload date unparseable; check it by hand before clearing.")


def stale_rows():
    return list(
        TeamSeasonRatings.all_objects.filter(season__year=SEASON, net_rank__isnull=False)
        .select_related("team")
        .order_by("net_rank", "id")
    )


def write_backup(path, rows):
    if os.path.exists(path):
        sys.exit(f"REFUSED: backup file {path} already exists")
    with open(path, "x", newline="") as f:
        w = csv.writer(f)
        w.writerow(FIELDS)
        for r in rows:
            w.writerow([r.id, r.team_id, r.team.name, int(r.is_pre_tournament), r.net_rank])
        f.flush()
        os.fsync(f.fileno())
    with open(path, newline="") as f:
        n = sum(1 for _ in csv.DictReader(f))
    assert n == len(rows), f"backup has {n} rows, expected {len(rows)}"
    print(f"backup: {path} ({n} rows)")


def clear(rows):
    changed = 0
    for r in rows:
        changed += TeamSeasonRatings.all_objects.filter(id=r.id, net_rank=r.net_rank).update(net_rank=None)
    return changed


def restore(path, apply):
    with open(path, newline="") as f:
        backup = list(csv.DictReader(f))
    print(f"restore from {path}: {len(backup)} rows")
    try:
        with transaction.atomic():
            changed = 0
            for b in backup:
                changed += TeamSeasonRatings.all_objects.filter(
                    id=int(b["id"]), season__year=SEASON, net_rank__isnull=True
                ).update(net_rank=int(b["net_rank"]))
            print(f"rows restored: {changed} (rows already non-NULL are left alone)")
            if not apply:
                raise Rehearsal
    except Rehearsal:
        print("REHEARSAL: rolled back (pass --apply to commit)")
        return
    print("APPLIED")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--apply", action="store_true")
    p.add_argument("--backup")
    p.add_argument("--expect", type=int)
    p.add_argument("--restore")
    p.add_argument("--skip-payload-check", action="store_true", help="tests / no network only")
    args = p.parse_args()

    if args.restore:
        restore(args.restore, args.apply)
        return
    if args.apply and not args.backup:
        sys.exit("REFUSED: --apply needs --backup FILE")
    if not args.skip_payload_check:
        payload_check()

    try:
        with transaction.atomic():
            rows = stale_rows()
            pre = sum(r.is_pre_tournament for r in rows)
            print(f"{SEASON} rows with net_rank: {len(rows)} (pre-tournament {pre})")
            for r in rows[:5]:
                print(f"  {r.team.name:<24} net_rank {r.net_rank:>3}  rank_adj_em {r.rank_adj_em}")
            if args.expect is not None:
                assert len(rows) == args.expect, f"found {len(rows)} rows, --expect {args.expect}"
            if args.backup:
                write_backup(args.backup, rows)
            changed = clear(rows)
            left = TeamSeasonRatings.all_objects.filter(season__year=SEASON, net_rank__isnull=False).count()
            print(f"rows cleared: {changed}; {SEASON} rows with net_rank after: {left}")
            assert changed == len(rows), f"cleared {changed}, expected {len(rows)}"
            assert left == 0, f"{left} rows still have net_rank"
            if not args.apply:
                raise Rehearsal
    except Rehearsal:
        print("REHEARSAL: rolled back (pass --apply --backup FILE to commit)")
        return
    print("APPLIED")


if __name__ == "__main__":
    main()
