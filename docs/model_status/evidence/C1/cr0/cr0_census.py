"""CR-0 data census: what the local macfax DB (and the CFBD raw cache) hold for CFB, per season 2005-2026.
Read-only. Run from backend/: python ../docs/model_status/evidence/C1/cr0/cr0_census.py OUT.json
"""
import gzip
import json
import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv

BACKEND = Path(os.getcwd())
load_dotenv(BACKEND / ".env")
load_dotenv(BACKEND / ".env.local", override=True)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
sys.path.insert(0, str(BACKEND))
import django  # noqa: E402

django.setup()
from django.conf import settings  # noqa: E402
from django.db import connection  # noqa: E402

YEARS = list(range(2005, 2027))
cur = connection.cursor()
cur.execute("set transaction read only") if False else None


def q(sql, params=None):
    cur.execute(sql, params)
    return cur.fetchall()


def by_season(sql):
    return {int(r[0]): list(r[1:]) for r in q(sql)}


R = {}
R["games"] = by_season("""
 select season, count(*), count(*) filter (where completed),
   count(*) filter (where completed and home_level='fbs' and away_level='fbs'),
   count(*) filter (where completed and (home_level='fcs' or away_level='fcs')),
   count(*) filter (where completed and is_neutral),
   count(*) filter (where completed and jsonb_array_length(coalesce(home_line_scores,'[]'::jsonb))>4),
   count(*) filter (where completed and is_conference_title),
   count(*) filter (where season_type='postseason'),
   count(*) filter (where start_time_tbd),
   count(*) filter (where completed and home_points is null),
   count(*) filter (where not completed)
 from cfb_cfbgame group by 1 order by 1""")
R["games_cols"] = ["total", "completed", "fbs_v_fbs", "fbs_v_fcs", "neutral", "ot", "conf_title", "postseason",
                   "start_tbd", "completed_no_score", "not_completed"]
R["teams"] = by_season("""select season, count(*) filter (where level='fbs'), count(*) filter (where level='fcs')
  from cfb_cfbteamseason group by 1 order by 1""")
R["plays"] = by_season("""
 select g.season, count(distinct p.game_id), count(*) from cfb_cfbplay p join cfb_cfbgame g on g.id=p.game_id
 group by 1 order by 1""")
R["drives"] = by_season("""select g.season, count(*) from cfb_cfbdrive d join cfb_cfbgame g on g.id=d.game_id
 group by 1 order by 1""")
R["checks"] = by_season("""
 select g.season, count(*), count(*) filter (where c.matches_final), count(*) filter (where not c.matches_final),
   count(*) filter (where c.source='cfbd'), count(*) filter (where c.source='espn')
 from cfb_cfbgameplaycheck c join cfb_cfbgame g on g.id=c.game_id group by 1 order by 1""")
R["flag_causes"] = {}
for season, cause, n in q("""select g.season, c.flag_cause, count(*) from cfb_cfbgameplaycheck c
   join cfb_cfbgame g on g.id=c.game_id where not c.matches_final group by 1,2 order by 1,2"""):
    R["flag_causes"].setdefault(int(season), {})[cause] = n
R["fbs_games_without_check"] = by_season("""
 select g.season, count(*) from cfb_cfbgame g left join cfb_cfbgameplaycheck c on c.game_id=g.id
 where g.completed and g.home_level='fbs' and g.away_level='fbs' and c.id is null group by 1 order by 1""")
R["lines"] = by_season("""
 select g.season, count(distinct l.game_id),
   count(distinct l.game_id) filter (where l.spread is not null),
   count(distinct l.game_id) filter (where l.provider='consensus' and l.spread is not null),
   count(distinct l.game_id) filter (where l.over_under is not null),
   count(distinct l.game_id) filter (where g.completed and g.home_level='fbs' and g.away_level='fbs' and l.spread is not null),
   count(distinct l.provider)
 from cfb_cfbgameline l join cfb_cfbgame g on g.id=l.game_id group by 1 order by 1""")
R["lines_cols"] = ["games_with_line", "with_spread", "with_consensus_spread", "with_over_under",
                   "completed_fbs_v_fbs_with_spread", "providers"]
R["elo_weekly"] = by_season("""select season, count(*), count(distinct (season_type, week)), count(distinct team_id),
   min(week) filter (where season_type='regular'), max(week) filter (where season_type='regular')
   from cfb_cfbdeloweekly group by 1 order by 1""")
R["elo_game"] = by_season("""
 select g.season, count(*) filter (where e.home_pregame_elo is not null and e.away_pregame_elo is not null),
   count(*) filter (where g.completed and g.home_level='fbs' and g.away_level='fbs' and e.home_pregame_elo is not null and e.away_pregame_elo is not null),
   count(*) filter (where g.completed and (g.home_level='fcs' or g.away_level='fcs') and (e.home_pregame_elo is not null or e.away_pregame_elo is not null))
 from cfb_cfbdgameelo e join cfb_cfbgame g on g.id=e.game_id group by 1 order by 1""")
R["recruiting_team"] = by_season("select season, count(*) from cfb_cfbteamrecruiting group by 1 order by 1")
R["recruits"] = by_season("""select year, count(*), count(*) filter (where team_id is not null),
   count(*) filter (where athlete_id is not null) from cfb_cfbrecruit group by 1 order by 1""")
R["talent"] = by_season("select season, count(*) from cfb_cfbteamtalent group by 1 order by 1")
R["returning"] = by_season("""select season, count(*), count(*) filter (where percent_ppa is not null)
   from cfb_cfbreturningproduction group by 1 order by 1""")
R["transfers"] = by_season("""select season, count(*), count(*) filter (where destination_team_id is not null),
   count(*) filter (where transfer_date is not null) from cfb_cfbtransfer group by 1 order by 1""")
R["roster"] = by_season("select season, count(*), count(distinct team_id) from cfb_cfbrosterentry group by 1 order by 1")
R["player_stats"] = by_season("""select g.season, count(*), count(distinct s.game_id) from cfb_cfbplayergamestats s
   join cfb_cfbgame g on g.id=s.game_id group by 1 order by 1""")
R["team_stats"] = by_season("""select g.season, count(*), count(distinct s.game_id) from cfb_cfbteamgamestats s
   join cfb_cfbgame g on g.id=s.game_id group by 1 order by 1""")
R["polls"] = by_season("""select season, count(*), count(distinct (season_type, week)), count(distinct poll)
   from cfb_cfbpollranking group by 1 order by 1""")
R["venues"] = by_season("""
 select g.season, count(*) filter (where g.completed), count(*) filter (where g.completed and g.venue_id is not null),
   count(*) filter (where g.completed and v.latitude is not null and v.longitude is not null),
   count(*) filter (where g.completed and v.elevation is not null),
   count(*) filter (where g.completed and v.timezone <> '' )
 from cfb_cfbgame g left join cfb_cfbvenue v on v.id=g.venue_id group by 1 order by 1""")
R["venue_totals"] = list(q("""select count(*), count(*) filter (where latitude is not null),
   count(*) filter (where elevation is not null), count(*) filter (where timezone<>''),
   count(*) filter (where dome is not null) from cfb_cfbvenue""")[0])
R["team_rating_rows"] = by_season("select season, count(*) from cfb_cfbteamrating group by 1 order by 1")
R["coach_tables"] = [r[0] for r in q("select table_name from information_schema.tables where table_name like 'cfb_%coach%'")]
R["cfb_tables"] = [r[0] for r in q("select table_name from information_schema.tables where table_name like 'cfb_%' order by 1")]

# CFBD raw cache inventory: endpoint -> years cached (any season < 2014 only for /games 2013)
root = Path(settings.CFB_CACHE_DIR) / "cfbd"
inv = {}
for f in sorted(root.iterdir()):
    if not f.name.endswith(".json.gz"):
        continue
    parts = f.name[:-8].split("__")
    m = re.search(r"year-(\d+)", f.name)
    inv.setdefault(parts[0], set()).add(int(m.group(1)) if m else 0)
R["cache"] = {k: sorted(v) for k, v in inv.items()}


# Rows in the cache (not the DB): sizes for endpoints that matter for pre-2014 and coaches.
def cache_rows(name):
    p = root / name
    if not p.exists():
        return None
    return len(json.load(gzip.open(p)))


R["cache_2013_games_rows"] = cache_rows("games__classification-fbs__seasonType-both__year-2013.json.gz")
R["cache_files_before_2014"] = sorted(f.name for f in root.iterdir() if re.search(r"year-(20(0\d|1[0-3]))\b", f.name))
json.dump(R, open(sys.argv[1], "w"), indent=1, default=str)
print("ok", sys.argv[1])
