"""
Delete the empty 2026-27 rating row of Saint Francis (PA) (task 0.13).

Prod row id 16428 (team 256, season 2027): every number 0, games_played 0, stale ranks (adj_em 154, adj_o 364,
adj_d 3) and a stale 2026 NET rank (353). Saint Francis was not D1 in 2026-27 (membership ruling 6f.1; ESPN
agrees), so the rankings API hides the row, but the ratings table still holds it: it skews the 2027 national
averages that the team projection reads (adj_o 108.127 with it, 108.423 without) and shows in any query with
no D1 filter. It is the only zero-game rating row in any season, and no table references it.

Guards: the row must be exactly id 16428, team 256, season 2027, games_played 0 and all-zero ratings, and
the team must not be D1 in 2027 by membership. Anything else aborts.

Run from backend/ (on prod through the write lock):
  python data_fixes/2026-12-05_delete_saint_francis_2027_rating.py                              # rehearsal
  python data_fixes/2026-12-05_delete_saint_francis_2027_rating.py --apply --backup DIR --expect rows=1
  python data_fixes/2026-12-05_delete_saint_francis_2027_rating.py --restore DIR [--apply]

--apply requires --backup (a new or empty directory), written and flushed before the delete: row.json (the
row as a Django fixture, restorable exactly) and row.csv (the same row for reading). --restore re-creates the
row from row.json (refuses if the id exists).
"""

import argparse
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()

from django.core import serializers  # noqa: E402
from django.db import connection, transaction  # noqa: E402

from ncaa.models import TeamSeasonMembership, TeamSeasonRatings  # noqa: E402

ROW_ID, TEAM_ID, SEASON_YEAR = 16428, 256, 2027


class Rehearsal(Exception):
    pass


def target():
    """The row, after checking every guard; raises AssertionError naming the first that fails."""
    rows = list(TeamSeasonRatings.all_objects.filter(pk=ROW_ID).select_related("team", "season"))
    assert len(rows) == 1, f"row {ROW_ID}: found {len(rows)}"
    row = rows[0]
    assert row.team_id == TEAM_ID and row.season.year == SEASON_YEAR, (
        f"row {ROW_ID} is team {row.team_id} season {row.season.year}, expected {TEAM_ID} / {SEASON_YEAR}")
    assert row.games_played == 0, f"row {ROW_ID} has games_played {row.games_played}"
    assert not (row.adj_o or row.adj_d or row.adj_em or row.adj_tempo), f"row {ROW_ID} has non-zero ratings"
    member = TeamSeasonMembership.objects.filter(team_id=TEAM_ID, season__year=SEASON_YEAR).first()
    assert member is None or not member.is_d1, f"team {TEAM_ID} is D1 in {SEASON_YEAR} by membership"
    return row


def write_backup(directory, row):
    os.makedirs(directory, exist_ok=True)
    if os.listdir(directory):
        sys.exit(f"REFUSED: backup directory {directory} is not empty")
    with open(os.path.join(directory, "row.json"), "x") as f:
        f.write(serializers.serialize("json", [row], indent=1))
        f.flush()
        os.fsync(f.fileno())
    with open(os.path.join(directory, "row.csv"), "x") as f, connection.cursor() as c:
        c.copy_expert(f"COPY (SELECT * FROM core_teamseasonratings WHERE id = {int(row.pk)}) TO STDOUT WITH CSV HEADER", f)
        f.flush()
        os.fsync(f.fileno())
    with open(os.path.join(directory, "row.csv"), newline="") as f:
        written = sum(1 for _ in csv.reader(f)) - 1
    assert written == 1, f"row.csv has {written} rows"
    print(f"backup: {directory}/row.json and row.csv (id {row.pk}, team {row.team.name}, season {row.season.year})")


def fix(apply, backup, expect):
    try:
        with transaction.atomic():
            row = target()
            print(f"row {row.pk}: {row.team.name} {row.season.year} games_played {row.games_played}, "
                  f"adj_em {row.adj_em}, rank_adj_em {row.rank_adj_em}, net_rank {row.net_rank}, "
                  f"is_pre_tournament {row.is_pre_tournament}, computed_at {row.computed_at}")
            others = TeamSeasonRatings.all_objects.filter(team_id=TEAM_ID).exclude(pk=ROW_ID).count()
            print(f"  other rating rows of this team (kept): {others}")
            if expect is not None:
                assert expect == 1, f"--expect rows={expect}, this script deletes exactly 1"
            if apply:
                write_backup(backup, row)
            deleted, _ = TeamSeasonRatings.all_objects.filter(pk=ROW_ID).delete()
            assert deleted == 1, f"deleted {deleted} rows, expected 1"
            assert not TeamSeasonRatings.all_objects.filter(pk=ROW_ID).exists()
            kept = TeamSeasonRatings.all_objects.filter(team_id=TEAM_ID).count()
            assert kept == others, f"team's other rows changed: {kept} vs {others}"
            print("after: row deleted; the team's other rating rows untouched")
            if not apply:
                raise Rehearsal
    except Rehearsal:
        print("REHEARSAL: rolled back (pass --apply --backup DIR --expect rows=1 to commit)")
        return
    print("APPLIED")


def restore(directory, apply):
    with open(os.path.join(directory, "row.json")) as f:
        objs = list(serializers.deserialize("json", f.read()))
    assert len(objs) == 1, f"row.json holds {len(objs)} objects"
    try:
        with transaction.atomic():
            obj = objs[0]
            assert not TeamSeasonRatings.all_objects.filter(pk=obj.object.pk).exists(), (
                f"row {obj.object.pk} already exists")
            obj.save()
            print(f"restore from {directory}: row {obj.object.pk} re-created")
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
    p.add_argument("--expect", help="rows=1")
    p.add_argument("--restore")
    args = p.parse_args()
    if args.restore:
        restore(args.restore, args.apply)
        return
    expect = None
    if args.expect:
        key, _, value = args.expect.partition("=")
        if key.strip() != "rows" or not value.strip().isdigit():
            sys.exit("REFUSED: --expect takes rows=1")
        expect = int(value)
    if args.apply and not (args.backup and expect is not None):
        sys.exit("REFUSED: --apply needs --backup DIR and --expect rows=1")
    fix(args.apply, args.backup, expect)


if __name__ == "__main__":
    main()
