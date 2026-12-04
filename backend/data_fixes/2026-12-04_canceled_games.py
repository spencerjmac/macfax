"""
Canceled and postponed games stored as 'final' 0-0: give them their ESPN status (task 0.10b).

Until 2026-12-04 the ESPN scoreboard path read only status.type.state ("post"), so canceled, postponed
and suspended events were stored 'final' with a 0-0 score (and all-zero team box rows). Prod:
1,794 final 0-0 games = 939 STATUS_CANCELED, 729 STATUS_POSTPONED, 6 STATUS_SUSPENDED (including game
103275, which has partial player and play data) and 120 STATUS_FINAL. The 120 (2011-12 and 2012-13)
were really played; ESPN has no score for them, so their status is left alone.

Changes, only on games that are still 'final', 0-0 and carry that ESPN status in raw_json:
  STATUS_CANCELED (or _CANCELLED) -> canceled
  STATUS_SUSPENDED                -> canceled
  STATUS_POSTPONED                -> postponed
and game_value -> NULL on the team box rows of every final 0-0 game (all five statuses, the 120
included: none has a result). Box rows and scores are otherwise left as they are.

Ship the ingest fix first (ncaa.utils.ncaa_api.espn_game_status), or a re-ingest sets them back.

Run from backend/:
  python data_fixes/2026-12-04_canceled_games.py                                   # rehearsal (rolled back)
  python data_fixes/2026-12-04_canceled_games.py --apply --backup DIR --expect canceled=939,postponed=729,suspended=6,games=1794,game_values=N
  python data_fixes/2026-12-04_canceled_games.py --restore DIR [--apply]          # undo from DIR/touched.csv

--apply requires --backup (a new or empty directory), filled before anything changes: touched.csv (every
row and field it changes, old and new) and full CSV dumps of core_game and core_teamgamestats. --expect
aborts unless the counts match exactly. --restore puts back only rows still holding the new value.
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

from ncaa.models import Game, TeamGameStats  # noqa: E402

NEW_STATUS = {
    "STATUS_CANCELED": "canceled",
    "STATUS_CANCELLED": "canceled",
    "STATUS_SUSPENDED": "canceled",
    "STATUS_POSTPONED": "postponed",
}
GROUP = {"STATUS_CANCELED": "canceled", "STATUS_CANCELLED": "canceled",
         "STATUS_SUSPENDED": "suspended", "STATUS_POSTPONED": "postponed"}
FIELDS = ["table", "id", "game_id", "season", "espn_status", "field", "old", "new"]
DUMP_TABLES = ["core_game", "core_teamgamestats"]


class Rehearsal(Exception):
    pass


def espn_name(raw) -> str:
    """The stored ESPN status.type.name (scoreboard event under raw_json._raw), or ''."""
    r = (raw or {}).get("_raw") or {}
    status = ((r.get("competitions") or [{}])[0] or {}).get("status") or r.get("status") or {}
    return ((status.get("type") or {}).get("name")) or ""


def final_zero():
    return Game.objects.filter(status="final", home_score=0, away_score=0)


def plan():
    """(status changes, game_value rows) as touched.csv records."""
    games = list(final_zero().values("id", "season_year", "raw_json").order_by("id"))
    meta = {g["id"]: (g["season_year"], espn_name(g["raw_json"])) for g in games}
    status_changes = [
        {"table": "core_game", "id": gid, "game_id": gid, "season": season, "espn_status": name,
         "field": "status", "old": "final", "new": NEW_STATUS[name]}
        for gid, (season, name) in meta.items() if name in NEW_STATUS
    ]
    values = [
        {"table": "core_teamgamestats", "id": row_id, "game_id": gid, "season": meta[gid][0],
         "espn_status": meta[gid][1], "field": "game_value", "old": repr(value), "new": ""}
        for row_id, gid, value in TeamGameStats.objects.filter(game_id__in=list(meta), game_value__isnull=False)
        .values_list("id", "game_id", "game_value").order_by("id")
    ]
    return meta, status_changes, values


def counts_of(meta, status_changes, values):
    groups = Counter(GROUP[c["espn_status"]] for c in status_changes)
    return {"canceled": groups["canceled"], "postponed": groups["postponed"], "suspended": groups["suspended"],
            "games": len(meta), "game_values": len(values)}


def parse_expect(text):
    if not text:
        return {}
    out = {}
    for part in text.split(","):
        key, _, value = part.partition("=")
        out[key.strip()] = int(value)
    unknown = set(out) - {"canceled", "postponed", "suspended", "games", "game_values"}
    if unknown:
        sys.exit(f"REFUSED: unknown --expect keys {sorted(unknown)}")
    return out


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
    for table in DUMP_TABLES:
        path = os.path.join(directory, f"{table}.csv")
        with open(path, "x") as f, connection.cursor() as c:
            c.copy_expert(f"COPY {table} TO STDOUT WITH CSV HEADER", f)
            f.flush()
            os.fsync(f.fileno())
        with connection.cursor() as c:
            c.execute(f"SELECT count(*) FROM {table}")
            rows = c.fetchone()[0]
        with open(path, newline="") as f:
            written = sum(1 for _ in csv.reader(f)) - 1
        assert written == rows, f"{table} dump has {written} rows, table has {rows}"
        print(f"backup: {path} ({written} rows)")
    print(f"backup: {directory}/touched.csv ({len(records)} changes)")


def fix(apply, backup, expect):
    try:
        with transaction.atomic():
            meta, status_changes, values = plan()
            counts = counts_of(meta, status_changes, values)
            print(f"final 0-0 games: {counts['games']}")
            print("  ESPN status:", dict(sorted(Counter(name or "(none)" for _, name in meta.values()).items())))
            print(f"  to change: canceled {counts['canceled']}, postponed {counts['postponed']}, "
                  f"suspended {counts['suspended']}; game values to clear {counts['game_values']}")
            print("  by season (status changes):", dict(sorted(Counter(c["season"] for c in status_changes).items())))
            suspended = sorted(c["id"] for c in status_changes if c["espn_status"] == "STATUS_SUSPENDED")
            print(f"  suspended game ids: {suspended}")
            for key, want in expect.items():
                assert counts[key] == want, f"{key}: found {counts[key]}, --expect {want}"
            if apply:
                write_backup(backup, status_changes + values)

            changed = 0
            for new in sorted({c["new"] for c in status_changes}):
                ids = [c["id"] for c in status_changes if c["new"] == new]
                changed += final_zero().filter(pk__in=ids).update(status=new)
            assert changed == len(status_changes), f"changed {changed} games, expected {len(status_changes)}"
            cleared = TeamGameStats.objects.filter(pk__in=[v["id"] for v in values],
                                                   game_value__isnull=False).update(game_value=None)
            assert cleared == len(values), f"cleared {cleared} values, expected {len(values)}"

            left = list(final_zero().values_list("raw_json", flat=True))
            leftover = Counter(espn_name(r) or "(none)" for r in left)
            assert not set(leftover) & set(NEW_STATUS), f"still final 0-0 with a no-result status: {leftover}"
            assert not TeamGameStats.objects.filter(game_id__in=list(meta), game_value__isnull=False).exists()
            print(f"after: games changed {changed}, values cleared {cleared}; "
                  f"final 0-0 left {len(left)} {dict(leftover)}")
            if not apply:
                raise Rehearsal
    except Rehearsal:
        print("REHEARSAL: rolled back (pass --apply --backup DIR to commit)")
        return
    print("APPLIED")


def restore(directory, apply):
    with open(os.path.join(directory, "touched.csv"), newline="") as f:
        records = list(csv.DictReader(f))
    try:
        with transaction.atomic():
            games = values = 0
            for r in records:
                if r["table"] == "core_game":
                    games += Game.objects.filter(pk=int(r["id"]), status=r["new"], home_score=0,
                                                 away_score=0).update(status=r["old"])
                else:
                    values += TeamGameStats.objects.filter(pk=int(r["id"]), game_value__isnull=True).update(
                        game_value=float(r["old"]))
            print(f"restore from {directory}: {len(records)} changes; games restored {games}, values restored {values}")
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
    p.add_argument("--expect")
    p.add_argument("--restore")
    args = p.parse_args()
    if args.restore:
        restore(args.restore, args.apply)
        return
    if args.apply and not (args.backup and args.expect):
        sys.exit("REFUSED: --apply needs --backup DIR and --expect")
    fix(args.apply, args.backup, parse_expect(args.expect))


if __name__ == "__main__":
    main()
