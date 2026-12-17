"""CR-2a step 3: data check for CR-2b. Read-only (SELECTs and pg_restore to text; nothing is restored).

Run from backend/:  python ../docs/model_status/evidence/C1/cr2a/cr2a_data.py DUMP OUT_JSON
DUMP = DATA-1's pre-write dump of the cfb tables (pg_dump -Fc). Reports seasons loaded per table (player game stats, rosters,
transfers, talent, recruiting, plus games / team box / returning production for context) and diffs the cfb team and venue
rows against the dump (rows changed, added, removed; which columns changed).
"""
import csv
import io
import json
import os
import subprocess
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
from django.db import connection  # noqa: E402

DUMP, OUT = sys.argv[1], Path(sys.argv[2])


def q(sql):
    with connection.cursor() as cur:
        cur.execute(sql)
        return cur.fetchall()


def by_season(sql):
    return {str(s): int(n) for s, n in q(sql)}


R = {"seasons": {
    "games": by_season("select season, count(*) from cfb_cfbgame group by 1 order by 1"),
    "player_game_stats": by_season("select g.season, count(*) from cfb_cfbplayergamestats p join cfb_cfbgame g on g.id = p.game_id group by 1 order by 1"),
    "player_game_stats_games": by_season("select g.season, count(distinct p.game_id) from cfb_cfbplayergamestats p join cfb_cfbgame g on g.id = p.game_id group by 1 order by 1"),
    "team_game_stats_games": by_season("select g.season, count(distinct t.game_id) from cfb_cfbteamgamestats t join cfb_cfbgame g on g.id = t.game_id group by 1 order by 1"),
    "rosters": by_season("select season, count(*) from cfb_cfbrosterentry group by 1 order by 1"),
    "roster_teams": by_season("select season, count(distinct team_id) from cfb_cfbrosterentry group by 1 order by 1"),
    "transfers": by_season("select season, count(*) from cfb_cfbtransfer group by 1 order by 1"),
    "transfers_dest_matched": by_season("select season, count(*) from cfb_cfbtransfer where destination_team_id is not null group by 1 order by 1"),
    "talent": by_season("select season, count(*) from cfb_cfbteamtalent group by 1 order by 1"),
    "recruits": by_season("select year, count(*) from cfb_cfbrecruit group by 1 order by 1"),
    "team_recruiting": by_season("select season, count(*) from cfb_cfbteamrecruiting group by 1 order by 1"),
    "returning_production": by_season("select season, count(*) from cfb_cfbreturningproduction group by 1 order by 1"),
    "coaches": by_season("select season, count(*) from cfb_cfbcoachseason group by 1 order by 1"),
    "fbs_team_seasons": by_season("select season, count(*) from cfb_cfbteamseason where level = 'fbs' group by 1 order by 1"),
}}


def dump_rows(table):
    """Rows of one table from the dump, as {id: {column: text}} (COPY text format, \\N = NULL)."""
    txt = subprocess.run(["pg_restore", "--data-only", "-t", table, "-f", "-", DUMP], check=True,
                         capture_output=True, text=True).stdout
    lines = txt.splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.startswith(f"COPY public.{table} "))
    cols = lines[start].split("(", 1)[1].split(")", 1)[0].replace('"', "").split(", ")
    out = {}
    for ln in lines[start + 1:]:
        if ln == "\\.":
            break
        vals = [None if v == "\\N" else v.encode().decode("unicode_escape") if "\\" in v else v for v in ln.split("\t")]
        row = dict(zip(cols, vals))
        out[row["id"]] = row
    return cols, out


def live_rows(table, cols):
    with connection.cursor() as cur:
        buf = io.StringIO()
        cur.copy_expert(f"COPY (SELECT {', '.join(cols)} FROM {table}) TO STDOUT WITH (FORMAT csv, NULL '\\N')", buf)
    buf.seek(0)
    out = {}
    for vals in csv.reader(buf):
        row = {c: (None if v == "\\N" else v) for c, v in zip(cols, vals)}
        out[row["id"]] = row
    return out


def norm(v):
    if v is None:
        return None
    if v in ("t", "true"):
        return "t"
    if v in ("f", "false"):
        return "f"
    try:
        return repr(round(float(v), 9))
    except ValueError:
        pass
    try:
        return json.dumps(json.loads(v), sort_keys=True)
    except (ValueError, TypeError):
        return v.strip()


DIFF = {}
for table in ("cfb_cfbteam", "cfb_cfbvenue", "cfb_cfbteamexternalid"):
    cols, before = dump_rows(table)
    after = live_rows(table, cols)
    changed, colcount, examples = [], {}, []
    for i in set(before) & set(after):
        cc = [c for c in cols if c not in ("updated_at", "created_at") and norm(before[i][c]) != norm(after[i][c])]
        stamp = before[i].get("updated_at") != after[i].get("updated_at") if "updated_at" in cols else None
        if cc:
            changed.append(i)
            for c in cc:
                colcount[c] = colcount.get(c, 0) + 1
            if len(examples) < 12:
                examples.append({"id": i, "name": after[i].get("school") or after[i].get("name") or after[i].get("value"),
                                 "changes": {c: [before[i][c], after[i][c]] for c in cc}})
    touched = sum(1 for i in set(before) & set(after) if "updated_at" in cols and before[i]["updated_at"] != after[i]["updated_at"])
    added = sorted(set(after) - set(before), key=int)
    DIFF[table] = {"before": len(before), "after": len(after), "added": len(added),
                   "added_rows": [{c: after[i][c] for c in cols if c in ("id", "espn_id", "school", "name", "abbreviation", "city", "state", "source", "value")} for i in added[:20]],
                   "removed": len(set(before) - set(after)), "updated_at_touched": touched,
                   "value_changed": len(changed), "changed_columns": colcount, "examples": examples}
R["dump_diff"] = DIFF
OUT.write_text(json.dumps(R, indent=1))
print(json.dumps({t: {k: v for k, v in d.items() if k not in ("examples", "added_rows")} for t, d in DIFF.items()}, indent=1))
