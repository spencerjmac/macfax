"""
Merge five non-D-I schools that exist as two team rows (Power 30 Task 10g). Run from backend/:
  python data_fixes/2026-12-03_merge_nond1_dup_teams.py            # rehearsal (rolled back)
  python data_fixes/2026-12-03_merge_nond1_dup_teams.py --apply

The NCAA ingest created one row per school (NCAA name, 2025-26 and 2026-27 games, no ESPN id); the
2026-11-13 history fix created a second one from ESPN (ESPN id, older seasons). 4f8dbdc stops new copies.
Each ESPN row is merged into the NCAA row, which holds the current games:
  east-west -> east-west-u                 st-josephs-brooklyn -> st-josephs-brkln
  mount-st-mary -> mt-st-mary-ny           point -> point-u
  saint-mary-of-the-woods -> st-mary-woods
Every row pointing at the ESPN row is re-pointed (games, box rows, player rows, memberships, the ESPN
external id), its name and aliases are added to the kept row, and the emptied row is deleted (five rows).
Any other referencing table, or a unique-key clash, aborts. Trinity is left alone (unconfirmed identity).
Overall W-L records of the D-I opponents are printed before and after; they must not change.
Not needed on prod: these five schools were already single rows there as of 2026-12-04.
"""

import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()

from django.db import connection, transaction  # noqa: E402

# (kept slug, merged-away slug)
PAIRS = [
    ("east-west-u", "east-west"),
    ("st-josephs-brkln", "st-josephs-brooklyn"),
    ("mt-st-mary-ny", "mount-st-mary"),
    ("point-u", "point"),
    ("st-mary-woods", "saint-mary-of-the-woods"),
]
# Tables a merged-away row may be referenced from, with the unique key that includes the team column
# (columns other than the team), or None.
ALLOWED = {
    ("core_game", "home_team_id"): None,
    ("core_game", "away_team_id"): None,
    ("core_teamgamestats", "team_id"): ["game_id"],
    ("core_teamgamestats", "opponent_id"): None,
    ("core_playergamestats", "team_id"): None,
    ("core_playerseasonstats", "team_id"): ["player_id", "season_id"],
    ("core_teamseasonmembership", "team_id"): ["season_id"],
    ("core_teamexternalid", "team_id"): ["source"],
}


class Rollback(Exception):
    pass


def q(sql, params=None):
    with connection.cursor() as c:
        c.execute(sql, params or [])
        return c.fetchall() if c.description else c.rowcount


def one(sql, params=None):
    return q(sql, params)[0][0]


def fk_columns():
    """Every (table, column) with a foreign key to core_team, from the catalog."""
    return sorted(set(q("""
        select kcu.table_name, kcu.column_name
        from information_schema.table_constraints tc
        join information_schema.key_column_usage kcu on kcu.constraint_name = tc.constraint_name
        join information_schema.constraint_column_usage ccu on ccu.constraint_name = tc.constraint_name
        where tc.constraint_type = 'FOREIGN KEY' and ccu.table_name = 'core_team'""")))


def team(slug):
    """(id, name, is_d1, aliases list) or None. The raw cursor returns jsonb as text."""
    rows = q("select id, name, is_d1, aliases from core_team where slug = %s", [slug])
    if not rows:
        return None
    tid, name, is_d1, aliases = rows[0]
    if isinstance(aliases, str):
        aliases = json.loads(aliases)
    if not isinstance(aliases or [], list):
        raise SystemExit(f"{slug}: aliases is not a list: {aliases!r}")
    return tid, name, is_d1, aliases or []


def d1_opponent_records(team_ids):
    """{(season, D-I team id, name): (wins, losses)} over all final games, for D-I teams that played one of
    team_ids that season."""
    rows = q("""
        with opp as (
            select distinct g.season_year, case when g.home_team_id = any(%(ids)s) then g.away_team_id
                                                else g.home_team_id end team_id
            from core_game g where g.home_team_id = any(%(ids)s) or g.away_team_id = any(%(ids)s)),
        d1 as (
            select o.season_year, o.team_id from opp o
            join core_season s on s.year = o.season_year
            join core_teamseasonmembership m on m.season_id = s.id and m.team_id = o.team_id and m.is_d1)
        select d1.season_year, d1.team_id, t.name,
               count(*) filter (where (g.home_team_id = d1.team_id) = (g.home_score > g.away_score)),
               count(*) filter (where (g.home_team_id = d1.team_id) <> (g.home_score > g.away_score))
        from d1
        join core_team t on t.id = d1.team_id
        join core_game g on g.season_year = d1.season_year and d1.team_id in (g.home_team_id, g.away_team_id)
        where g.status = 'final' and g.home_score is not null and g.away_score is not null
          and not (g.home_score = 0 and g.away_score = 0)
        group by 1, 2, 3 order by 1, 3""", {"ids": list(team_ids)})
    return {(y, tid, name): (w, l) for y, tid, name, w, l in rows}


def merge_pair(keep_slug, dup_slug):
    keep, dup = team(keep_slug), team(dup_slug)
    if not keep:
        raise SystemExit(f"{keep_slug} not found; stop and look")
    if not dup:
        print(f"{dup_slug}: not found (already merged into {keep_slug})")
        return 0
    keep_id, dup_id = keep[0], dup[0]
    for slug, row in ((keep_slug, keep), (dup_slug, dup)):
        d1_seasons = one("select count(*) from core_teamseasonmembership where team_id = %s and is_d1", [row[0]])
        if row[2] or d1_seasons:
            raise SystemExit(f"{slug} is or was D-I; stop and look")

    self_games = one("""select count(*) from core_game where (home_team_id = %s and away_team_id = %s)
                        or (home_team_id = %s and away_team_id = %s)""", [keep_id, dup_id, dup_id, keep_id])
    if self_games:
        raise SystemExit(f"{keep_slug} and {dup_slug} played each other: not the same school")

    moved = {}
    for table, col in fk_columns():
        n = one(f"select count(*) from {table} where {col} = %s", [dup_id])
        if not n:
            continue
        if (table, col) not in ALLOWED:
            raise SystemExit(f"{dup_slug}: {n} rows in {table}.{col}, which this script does not handle")
        key = ALLOWED[(table, col)]
        if key:
            cond = " and ".join(f"k.{c} is not distinct from d.{c}" for c in key)
            clash = one(f"select count(*) from {table} d join {table} k on {cond} and k.{col} = %s "
                        f"where d.{col} = %s", [keep_id, dup_id])
            if clash:
                raise SystemExit(f"{table}: {clash} {dup_slug} rows clash with {keep_slug} on {key}")
        moved[f"{table}.{col}"] = q(f"update {table} set {col} = %s where {col} = %s", [keep_id, dup_id])

    left = [(t, c) for t, c in fk_columns() if one(f"select count(*) from {t} where {c} = %s", [dup_id])]
    if left:
        raise SystemExit(f"rows still point at {dup_slug}: {left}")

    espn_names = [n for (n,) in q("select external_name from core_teamexternalid where team_id = %s and "
                                  "source = 'espn'", [keep_id])]
    added = []
    for alias in [dup[1], *dup[3], *espn_names]:
        if alias and alias != keep[1]:
            added.append(alias)
            q("update core_team set aliases = aliases || to_jsonb(%s::text) where id = %s and not aliases ? %s",
              [alias, keep_id, alias])
    q("delete from core_team where id = %s", [dup_id])
    espn_id = q("select external_id from core_teamexternalid where team_id = %s and source = 'espn'", [keep_id])
    print(f"{dup_slug} (id {dup_id}) -> {keep_slug} (id {keep_id}): moved {moved}; "
          f"ESPN id {[e for (e,) in espn_id]}; aliases + {sorted(set(added))}; deleted {dup_slug}")
    return 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="commit (default: rehearsal, rolled back)")
    args = ap.parse_args()

    ids = [row[0] for slug in sum(PAIRS, ()) if (row := team(slug))]
    try:
        with transaction.atomic():
            before = d1_opponent_records(ids)
            deleted = sum(merge_pair(keep, dup) for keep, dup in PAIRS)
            kept = [team(keep)[0] for keep, _ in PAIRS]
            after = d1_opponent_records(kept)
            print(f"\nD-I opponents' overall records (season, team: before -> after), {len(before)} team-seasons:")
            for key in sorted(set(before) | set(after)):
                y, _, name = key
                b, a = before.get(key), after.get(key)
                print(f"  {y} {name}: {b[0]}-{b[1]} -> {a[0]}-{a[1]}" + ("" if a == b else "  CHANGED"))
            if before != after:
                raise SystemExit("D-I records changed; rolled back")
            print(f"\nteam rows deleted: {deleted}")
            if not args.apply:
                raise Rollback
    except Rollback:
        print("REHEARSAL: rolled back. Re-run with --apply to commit.")
        return
    print("APPLIED.")


if __name__ == "__main__":
    main()
