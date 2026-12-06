"""
Clear game values on box rows of games that were not D1 vs D1 that season (task 0.12 leftovers).

compute_game_value only writes games where both teams were D1 that season, but never cleared what an
older run left on the other rows: a non-D1 team's own box row against a D1 team, and a D1 team's row
against a non-D1 opponent (Howard's 2020-21 loss to Queens, -0.501). The game log mutes those rows and
leaves them out of averages; Best Wins / Worst Losses and anything that reads game_value directly
should not see them.

Prod count (2026-12-05, read-only): 3,961 rows over 2005-2027 (3,836 a non-D1 team's own row, 125 a D1
team's row against a non-D1 opponent). Seasons are decided by TeamSeasonMembership (ncaa.utils.d1).

compute_game_value now clears these on every run; this script does the same for all seasons at once,
with a backup, so the table is clean before the next recompute.

Run from backend/:
  python data_fixes/2026-12-05_clear_non_d1_game_values.py                       # rehearsal (rolled back)
  python data_fixes/2026-12-05_clear_non_d1_game_values.py --apply --backup DIR --expect rows=3961
  python data_fixes/2026-12-05_clear_non_d1_game_values.py --restore DIR [--apply]

--apply requires --backup (a new or empty directory), filled before anything changes: touched.csv (id,
game, season, team, opponent, old value) and rows.csv (the full box rows being changed). --expect
aborts unless the count matches exactly. --restore puts a value back only where the row is still NULL.
"""

import argparse
import csv
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()

from django.db import connection, transaction  # noqa: E402
from django.db.models import Q  # noqa: E402

from ncaa.models import Season, TeamGameStats  # noqa: E402
from ncaa.utils.d1 import d1_team_ids, has_membership  # noqa: E402

FIELDS = ["id", "game_id", "season", "team_id", "opponent_id", "category", "old"]


class Rehearsal(Exception):
    pass


def plan():
    """touched.csv records: every box row holding a game value on a game that was not D1 vs D1 that season."""
    records, unchecked = [], []
    for year in sorted(Season.objects.values_list("year", flat=True)):
        if not has_membership(year):
            unchecked.append(year)        # no membership rows: no ruling on who was D1, so leave the season alone
            continue
        d1 = d1_team_ids(year)
        rows = (TeamGameStats.objects
                .filter(game__season_year=year, game_value__isnull=False)
                .exclude(Q(team_id__in=d1) & Q(opponent_id__in=d1))
                .values_list("id", "game_id", "team_id", "opponent_id", "game_value").order_by("id"))
        for row_id, game_id, team_id, opp_id, value in rows:
            category = ("non-D1 team's own row" if team_id not in d1 else "D1 team vs non-D1 opponent")
            records.append({"id": row_id, "game_id": game_id, "season": year, "team_id": team_id,
                            "opponent_id": opp_id, "category": category, "old": repr(value)})
    return records, unchecked


def write_backup(directory, records):
    os.makedirs(directory, exist_ok=True)
    if os.listdir(directory):
        sys.exit(f"REFUSED: backup directory {directory} is not empty")
    with open(os.path.join(directory, "touched.csv"), "x", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(records)
        f.flush()
        os.fsync(f.fileno())
    path = os.path.join(directory, "rows.csv")
    ids = [r["id"] for r in records]
    with open(path, "x") as f, connection.cursor() as c:
        c.copy_expert(
            "COPY (SELECT * FROM core_teamgamestats WHERE id IN (" + ",".join(map(str, ids)) + ") ORDER BY id) "
            "TO STDOUT WITH CSV HEADER", f)
        f.flush()
        os.fsync(f.fileno())
    with open(path, newline="") as f:
        written = sum(1 for _ in csv.reader(f)) - 1
    assert written == len(ids), f"rows.csv has {written} rows, expected {len(ids)}"
    print(f"backup: {directory}/touched.csv ({len(records)} rows), rows.csv ({written} rows)")


def fix(apply, backup, expect):
    try:
        with transaction.atomic():
            records, unchecked = plan()
            print(f"box rows with a game value on a game that was not D1 vs D1 that season: {len(records)}")
            print("  by category:", dict(sorted(Counter(r["category"] for r in records).items())))
            print("  by season:", dict(sorted(Counter(r["season"] for r in records).items())))
            if unchecked:
                print(f"  seasons with no membership rows (left alone): {unchecked}")
            if expect is not None:
                assert len(records) == expect, f"rows: found {len(records)}, --expect {expect}"
            if apply:
                write_backup(backup, records)
            cleared = TeamGameStats.objects.filter(pk__in=[r["id"] for r in records],
                                                   game_value__isnull=False).update(game_value=None)
            assert cleared == len(records), f"cleared {cleared} values, expected {len(records)}"
            after, _ = plan()
            assert not after, f"{len(after)} rows still hold a value"
            print(f"after: values cleared {cleared}; rows still holding one 0")
            if not apply:
                raise Rehearsal
    except Rehearsal:
        print("REHEARSAL: rolled back (pass --apply --backup DIR --expect rows=N to commit)")
        return
    print("APPLIED")


def restore(directory, apply):
    with open(os.path.join(directory, "touched.csv"), newline="") as f:
        records = list(csv.DictReader(f))
    try:
        with transaction.atomic():
            restored = 0
            for r in records:
                restored += TeamGameStats.objects.filter(pk=int(r["id"]), game_value__isnull=True).update(
                    game_value=float(r["old"]))
            print(f"restore from {directory}: {len(records)} rows in the backup; values restored {restored}")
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
    p.add_argument("--expect", help="rows=N")
    p.add_argument("--restore")
    args = p.parse_args()
    if args.restore:
        restore(args.restore, args.apply)
        return
    expect = None
    if args.expect:
        key, _, value = args.expect.partition("=")
        if key.strip() != "rows" or not value.strip().isdigit():
            sys.exit("REFUSED: --expect takes rows=N")
        expect = int(value)
    if args.apply and not (args.backup and expect is not None):
        sys.exit("REFUSED: --apply needs --backup DIR and --expect rows=N")
    fix(args.apply, args.backup, expect)


if __name__ == "__main__":
    main()
