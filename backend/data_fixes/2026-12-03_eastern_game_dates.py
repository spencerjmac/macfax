"""
core_game.game_date = the US Eastern calendar date of tip-off, every season (Power 30 Task 10h). Run from backend/:
  python data_fixes/2026-12-03_eastern_game_dates.py            # rehearsal (rolled back)
  python data_fixes/2026-12-03_eastern_game_dates.py --apply

Until 2026-12-03 the ingest stored ESPN's ISO timestamp as its UTC date (`.date()` of a ...Z time), so every game
that came from ESPN data (NCAA seasons 2005-2025, both source 'espn' and the 2005-08 'ncaa' rows built from ESPN
raw data) tipping at or after 7 PM EST / 8 PM EDT is dated one day late; e.g. the 2023 title game (Mon 2023-04-03,
9:20 PM ET) was stored 2023-04-04. The NCAA feed (2025-26, 2026-27) already stores Eastern dates, and the ingest now
writes eastern_date() (ncaa.utils.game_time).

The tip-off is read the way ncaa.utils.game_time.tip_off does: Game.start_time_utc, else the NCAA feed's
raw_json._raw.startTimeEpoch, else ESPN's ISO raw_json.date (only a ...Z timestamp is accepted). Rows without one
are left alone and counted. ESPN's placeholder times (12:00 PM or 12:00 AM ET when timeValid is false, 11:59 PM ET
for games tipping about midnight) are taken as given, like every other tip time.

Only core_game holds a game date; box rows, player rows, play-by-play and stints hang off the game by id.
Guards (any failure aborts and rolls back):
  - every row changed is dated on its UTC date now and moves exactly one day earlier;
  - nothing in 2026 or later changes;
  - afterwards every row with a tip time is on its Eastern date, and the 2023 title game is on 2023-04-03.
Printed per season: rows changed by source, rows without a tip time, games that move onto or before Selection
Sunday (they enter the pre-tournament scope, game_date <= selection_sunday_date), and 11:59 PM ET tips.
Idempotent: a second run changes nothing.
"""

import argparse
import os
from datetime import date
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()

from django.db import connection, transaction  # noqa: E402

TIP = r"""coalesce(
    g.start_time_utc,
    case when (g.raw_json->'_raw'->>'startTimeEpoch') ~ '^[1-9][0-9]*$'
         then to_timestamp((g.raw_json->'_raw'->>'startTimeEpoch')::bigint) end,
    case when (g.raw_json->>'date') ~ '^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?(\.\d+)?Z$'
         then (g.raw_json->>'date')::timestamptz end)"""
ET_DATE = f"(({TIP}) at time zone 'America/New_York')::date"
UTC_DATE = f"(({TIP}) at time zone 'UTC')::date"


class Rollback(Exception):
    pass


def q(sql, params=None):
    with connection.cursor() as c:
        c.execute(sql, params or [])
        return c.fetchall() if c.description else c.rowcount


def per_season():
    """{season: dict} for every season in core_game."""
    rows = q(f"""
        select g.season_year,
               count(*),
               count(*) filter (where {TIP} is null),
               count(*) filter (where g.game_date <> {ET_DATE}),
               count(*) filter (where g.game_date <> {ET_DATE} and g.source = 'espn'),
               count(*) filter (where g.game_date <> {ET_DATE} and g.source <> 'espn'),
               count(*) filter (where g.game_date <> {ET_DATE} and not (g.game_date = {UTC_DATE}
                                                                     and {ET_DATE} = g.game_date - 1)),
               count(*) filter (where g.game_date <> {ET_DATE} and g.game_date > s.selection_sunday_date
                                      and {ET_DATE} <= s.selection_sunday_date),
               count(*) filter (where to_char(({TIP}) at time zone 'America/New_York', 'HH24:MI') = '23:59')
        from core_game g left join core_season s on s.year = g.season_year
        group by 1 order by 1""")
    keys = ["games", "no_tip", "to_change", "espn", "other_source", "not_utc_minus_1", "cross_ss", "tip_2359"]
    return {r[0]: dict(zip(keys, r[1:])) for r in rows}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="commit (default: rehearsal, rolled back)")
    args = ap.parse_args()

    try:
        with transaction.atomic():
            q("set local time zone 'UTC'")
            before = per_season()
            print("season  games  no tip  change (espn / other source)  onto/before Sel. Sunday  11:59 PM ET tips")
            for y, r in before.items():
                print(f"  {y}  {r['games']:5d}  {r['no_tip']:6d}  {r['to_change']:6d} ({r['espn']} / {r['other_source']})"
                      f"  {r['cross_ss']:23d}  {r['tip_2359']:16d}")
            bad = {y: r["not_utc_minus_1"] for y, r in before.items() if r["not_utc_minus_1"]}
            if bad:
                raise SystemExit(f"rows not on their UTC date or not moving one day earlier: {bad}")
            late = {y: r["to_change"] for y, r in before.items() if y >= 2026 and r["to_change"]}
            if late:
                raise SystemExit(f"2026+ rows would change (NCAA feed is already Eastern): {late}")
            crossing = q(f"""
                select g.season_year, g.id, g.game_date, {ET_DATE}, s.selection_sunday_date,
                       h.name, a.name, g.raw_json->>'date'
                from core_game g join core_season s on s.year = g.season_year
                join core_team h on h.id = g.home_team_id join core_team a on a.id = g.away_team_id
                where g.game_date <> {ET_DATE} and g.game_date > s.selection_sunday_date
                  and {ET_DATE} <= s.selection_sunday_date order by 1, 2""")
            for row in crossing:
                print("  moves onto/before Selection Sunday:", row)

            changed = q(f"update core_game g set game_date = {ET_DATE}, updated_at = now() "
                        f"where {TIP} is not null and g.game_date <> {ET_DATE}")
            expected = sum(r["to_change"] for r in before.values())
            if changed != expected:
                raise SystemExit(f"updated {changed} rows, expected {expected}")

            after = per_season()
            left = {y: r["to_change"] for y, r in after.items() if r["to_change"]}
            if left:
                raise SystemExit(f"rows still off their Eastern date: {left}")
            title = q("""select g.game_date from core_game g join core_team h on h.id = g.home_team_id
                         join core_team a on a.id = g.away_team_id
                         where g.season_year = 2023 and 'Connecticut' in (h.name, a.name)
                           and 'San Diego St.' in (h.name, a.name) and g.game_date >= '2023-04-01'""")
            if [d for (d,) in title] != [date(2023, 4, 3)]:
                raise SystemExit(f"2023 title game dated {title}, expected 2023-04-03")
            print(f"\nrows updated: {changed}; every row with a tip time is on its Eastern date; "
                  f"2023 title game 2023-04-03")
            if not args.apply:
                raise Rollback
    except Rollback:
        print("REHEARSAL: rolled back. Re-run with --apply to commit.")
        return
    print("APPLIED.")


if __name__ == "__main__":
    main()
