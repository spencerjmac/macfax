"""CR-2b-1: preseason roster features per FBS team-season, 2015-2026. Read-only (local DB SELECTs + the CFBD cache's /teams list).
No model work, no CFBD request.

Run from backend/:
    python ../docs/model_status/evidence/C1/cr2b/cr2b_roster_features.py
Writes evidence/C1/cr2b/roster_features.csv and evidence/C1/cr2b/roster_features_report.json.

For season S (team T = an FBS team in S, CFBTeamSeason level 'fbs'):
  S-1 production = T's players' box-score totals over T's S-1 games in our DB (every game of an FBS team; regular + postseason),
  CFBPlayerGameStats: passing YDS and attempts (C/ATT), rushing YDS, receiving YDS, defensive TOT (tackles), TFL + SACKS,
  defensive PD + interceptions INT. A player's S-1 team = the team he has the most S-1 box rows for (ties: the most yards+tackles).
  Returning share = production of S-1 players of T who are on T's season-S roster (CFBRosterEntry, ESPN athlete id) / T's total.
  Returning QB = T's S-1 leader in pass attempts is on T's S roster (1/0) + his share of T's S-1 attempts.
  From 2021 (portal era):
    transfers in  = players on T's S roster whose S-1 team (by box rows, ESPN id) is another team; their S-1 production with
                    that team, raw and as a share of T's own S-1 total (same categories); count.
    transfers out = T's S-1 players who left by transfer: on another team's S roster (id), or a season-S portal entry with origin T
                    matched to the player by name within T's S-1 box/roster players; share of T's S-1 production; count.
  Talent = CFBTeamTalent (season S). Recruiting = mean CFBRecruit rating of T's classes S-3..S (HighSchool; the DB holds no other
  type), with the count.
CFBD gaps: the 2014 and 2015 box scores have no 'defensive' category (source; raw cache checked), so tackle / TFL+sack / PBU+INT
features are empty for S = 2015 and 2016. Portal rows carry no ids (names only): team names go through CFBD's own /teams list
(school -> CFBD id = ESPN id) first, then the DB's cfbd external names.
"""
import csv
import gzip
import json
import os
import re
import sys
import unicodedata
from collections import Counter, defaultdict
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

from cfb.ingest_detail import team_by_cfbd_school  # noqa: E402

HERE = Path(__file__).resolve().parent
SEASONS = list(range(2015, 2027))
PORTAL_FROM = 2021
CATS = ["pass_yds", "rush_yds", "rec_yds", "tackles", "tfl_sacks", "pbu_int"]
DEF_CATS = ["tackles", "tfl_sacks", "pbu_int"]


def q(sql, params=None):
    with connection.cursor() as cur:
        cur.execute(sql, params or [])
        return cur.fetchall()


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def attempts(v):
    m = re.match(r"\s*(\d+)\s*/\s*(\d+)", str(v or ""))
    return float(m.group(2)) if m else 0.0


SUFFIX = {"jr", "sr", "ii", "iii", "iv", "v"}


def norm_name(first, last=None):
    s = f"{first or ''} {last or ''}" if last is not None else str(first or "")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    toks = [t for t in re.sub(r"[^a-z ]", "", s.replace("-", " ").replace(".", " ")).split() if t not in SUFFIX]
    return " ".join(toks)


# ── teams ─────────────────────────────────────────────────────────────────────────────────────
TEAM = {pk: (espn, school) for pk, espn, school in q("select id, espn_id, school from cfb_cfbteam")}
BY_ESPN = {espn: pk for pk, (espn, _) in TEAM.items()}
LEVEL = {(s, t): (lv, conf) for s, t, lv, conf in q("select season, team_id, level, conference from cfb_cfbteamseason")}
FBS = {s: sorted(t for (ss, t), (lv, _) in LEVEL.items() if ss == s and lv == "fbs") for s in SEASONS}

# ── S-1 box production per (season, team, player) ────────────────────────────────────────────
prod = defaultdict(lambda: defaultdict(float))          # (season, team, player espn) -> cat -> value
rows = defaultdict(int)                                   # (season, team, player) -> box rows
has_def = defaultdict(bool)                               # season -> any defensive category
for season, team, pid, stats in q("""select g.season, p.team_id, pl.espn_id, p.stats from cfb_cfbplayergamestats p
                                     join cfb_cfbgame g on g.id = p.game_id join cfb_cfbplayer pl on pl.id = p.player_id
                                     where g.season between 2014 and 2026"""):
    st = stats if isinstance(stats, dict) else json.loads(stats)
    d = prod[(season, team, pid)]
    rows[(season, team, pid)] += 1
    ps, ru, re_, de, it = (st.get(k) or {} for k in ("passing", "rushing", "receiving", "defensive", "interceptions"))
    d["pass_att"] += attempts(ps.get("C/ATT"))
    d["pass_yds"] += num(ps.get("YDS"))
    d["rush_yds"] += num(ru.get("YDS"))
    d["rec_yds"] += num(re_.get("YDS"))
    if de:
        has_def[season] = True
    d["tackles"] += num(de.get("TOT"))
    d["tfl_sacks"] += num(de.get("TFL")) + num(de.get("SACKS"))
    d["pbu_int"] += num(de.get("PD")) + num(it.get("INT"))
    d["int"] += num(it.get("INT"))

by_team = defaultdict(dict)                                # (season, team) -> {player: prod}
player_teams = defaultdict(list)                           # (season, player) -> [teams]
for (season, team, pid), d in prod.items():
    by_team[(season, team)][pid] = d
    player_teams[(season, pid)].append(team)


def primary_team(season, pid):
    ts = player_teams.get((season, pid), [])
    if not ts:
        return None
    return max(ts, key=lambda t: (rows[(season, t, pid)], sum(prod[(season, t, pid)][c] for c in ("pass_yds", "rush_yds", "rec_yds", "tackles"))))


multi_team = {s: sum(1 for (ss, _), ts in player_teams.items() if ss == s and len(ts) > 1) for s in range(2014, 2027)}

# ── rosters ───────────────────────────────────────────────────────────────────────────────────
ROSTER = defaultdict(set)                                  # (season, team) -> {player espn}
ON_ROSTER = defaultdict(list)                              # (season, player) -> [teams]
ROSTER_REC = defaultdict(list)                             # (season, team, player) -> recruit ids
PNAME = {}
for season, team, pid, rec_ids in q("""select r.season, r.team_id, pl.espn_id, r.recruit_ids from cfb_cfbrosterentry r
                                       join cfb_cfbplayer pl on pl.id = r.player_id"""):
    ROSTER[(season, team)].add(pid)
    ON_ROSTER[(season, pid)].append(team)
    ids = rec_ids if isinstance(rec_ids, list) else json.loads(rec_ids or "[]")
    if ids:
        ROSTER_REC[(season, team, pid)] = ids
for pid, name, first, last in q("select espn_id, name, first_name, last_name from cfb_cfbplayer"):
    PNAME[pid] = norm_name(first, last) if (first or last) else norm_name(name)
    if not PNAME[pid]:
        PNAME[pid] = norm_name(name)
REC_YEAR = {str(cid): y for cid, y in q("select cfbd_id, year from cfb_cfbrecruit")}
REC_BY_ATHLETE = defaultdict(list)
for aid, y, team in q("select athlete_id, year, team_id from cfb_cfbrecruit where athlete_id is not null"):
    REC_BY_ATHLETE[aid].append((y, team))

# ── portal: team matching (CFBD ids first, then names) ───────────────────────────────────────
cache = Path(settings.CFB_CACHE_DIR) / "cfbd"
cfbd_teams = json.load(gzip.open(cache / "teams.json.gz"))
CFBD_ID = {}
for t in cfbd_teams:
    CFBD_ID.setdefault(t["school"], set()).add(int(t["id"]))
ALT_ID = defaultdict(set)
for t in cfbd_teams:
    for a in t.get("alternateNames") or []:
        ALT_ID[a].add(int(t["id"]))
BY_NAME = team_by_cfbd_school()


def match_team(name):
    """-> (team pk or None, route): 'id' = CFBD /teams school -> CFBD id = ESPN id of one of our teams; 'alt_id' = via a CFBD
    alternate name (unique); 'name' = DB cfbd external name only; 'cfbd_not_ours' = CFBD knows the school, not in our DB;
    'unknown' = not a CFBD school name; 'none' = empty."""
    if not name:
        return None, "none"
    ids = CFBD_ID.get(name)
    if ids and len(ids) == 1:
        tid = next(iter(ids))
        if tid in BY_ESPN:
            return BY_ESPN[tid], "id"
        if name in BY_NAME:
            return BY_NAME[name], "name"
        return None, "cfbd_not_ours"
    if name in BY_NAME:
        return BY_NAME[name], "name"
    alt = ALT_ID.get(name)
    if alt and len(alt) == 1 and next(iter(alt)) in BY_ESPN:
        return BY_ESPN[next(iter(alt))], "alt_id"
    return None, "unknown"


PORTAL = defaultdict(list)                                  # season -> rows
PMATCH = {"origin": {}, "destination": {}}
for season, first, last, pos, origin, dest, tdate, o_db, d_db in q(
        """select season, first_name, last_name, position, origin, destination, transfer_date, origin_team_id, destination_team_id
           from cfb_cfbtransfer order by season, id"""):
    o, ro = match_team(origin)
    d, rd = match_team(dest)
    PORTAL[season].append({"name": norm_name(first, last), "first": first, "last": last, "pos": pos, "origin": origin, "dest": dest,
                           "date": tdate, "o": o, "d": d, "ro": ro, "rd": rd, "o_db": o_db, "d_db": d_db})


def portal_player(season, p, team, side_season):
    """Match a portal row to an ESPN athlete id among `team`'s players (box rows in side_season or roster side_season).
    -> (pid or None, tier). Tier 'full' = normalised full name unique; 'initial' = last name + first initial unique."""
    if team is None:
        return None, "no_team"
    pool = set(by_team.get((side_season, team), {})) | ROSTER.get((side_season, team), set())
    full = [pid for pid in pool if PNAME.get(pid) == p["name"]]
    if len(full) == 1:
        return full[0], "full"
    if len(full) > 1:
        return None, "ambiguous"
    toks = p["name"].split()
    if len(toks) >= 2:
        key = (toks[0][0], toks[-1])
        ini = [pid for pid in pool if PNAME.get(pid) and (PNAME[pid].split()[0][0], PNAME[pid].split()[-1]) == key]
        if len(ini) == 1:
            return ini[0], "initial"
    return None, "unmatched"


# ── features ─────────────────────────────────────────────────────────────────────────────────
OUT = []
REP = {"seasons": {}, "portal": {}, "roster_timing": {}, "multi_team_players": multi_team,
       "has_defensive": {str(s): has_def[s] for s in range(2014, 2027)}}
for S in SEASONS:
    P = S - 1
    portal_out = defaultdict(set)                            # team -> S-1 players who left via portal S
    pst = Counter()
    for p in PORTAL.get(S, []) if S >= PORTAL_FROM else []:
        pid, tier = portal_player(S, p, p["o"], P)
        pst[tier] += 1
        if pid is not None:
            portal_out[p["o"]].add(pid)
            p["pid"] = pid
    for T in FBS[S]:
        espn, school = TEAM[T]
        cur = by_team.get((P, T), {})
        tot = {c: sum(d[c] for d in cur.values()) for c in CATS + ["pass_att"]}
        roster_raw = ROSTER.get((S, T), set())
        # stale source rows (mostly 2021): a player on T's S roster and on another team's S roster, whom the season-S portal
        # lists leaving T (name-matched to T's S-1 players), is taken off T's roster. Preseason information only.
        dropped = {pid for pid in roster_raw if len(ON_ROSTER[(S, pid)]) > 1 and pid in portal_out.get(T, set())}
        roster = roster_raw - dropped
        row = {"season": S, "team_espn_id": espn, "school": school, "conference": LEVEL[(S, T)][1],
               "prev_level": LEVEL.get((P, T), ("none", ""))[0], "roster_n": len(roster), "roster_dropped_stale_n": len(dropped), "prev_box_players": len(cur),
               **{f"prev_{c}": tot[c] for c in CATS + ["pass_att"]}}
        ok_roster = bool(roster) and bool(cur)
        stay = {pid for pid in cur if primary_team(P, pid) == T}
        # players on T's S roster who are also on another team's S roster (source duplicates; 2020-2021 mostly): their share
        # of T's S-1 yards (pass + rush + rec) and tackles, so a user can see how much of "returning" rests on them
        multi = {pid for pid in roster if len(ON_ROSTER[(S, pid)]) > 1}   # after the drop above
        row["roster_multi_n"] = len(multi)
        yd = sum(tot[c] for c in ("pass_yds", "rush_yds", "rec_yds"))
        row["ret_multi_yds_share"] = (sum(cur[pid][c] for pid in cur if pid in multi for c in ("pass_yds", "rush_yds", "rec_yds")) / yd
                                      if ok_roster and yd > 0 else None)
        for c in CATS:
            usable = ok_roster and tot[c] > 0 and (c not in DEF_CATS or has_def[P])
            row[f"ret_{c}"] = sum(cur[pid][c] for pid in cur if pid in roster) / tot[c] if usable else None
        if ok_roster and tot["pass_att"] > 0:
            qb = max(cur, key=lambda pid: (cur[pid]["pass_att"], cur[pid]["pass_yds"]))
            row["ret_qb"] = int(qb in roster)
            row["qb_prev_att_share"] = cur[qb]["pass_att"] / tot["pass_att"]
            row["qb_espn_id"] = qb
        else:
            row["ret_qb"] = row["qb_prev_att_share"] = row["qb_espn_id"] = None
        if S >= PORTAL_FROM and ok_roster:
            tin = [pid for pid in roster if (pt := primary_team(P, pid)) is not None and pt != T]
            row["tin_n"] = len(tin)
            for c in CATS:
                raw = sum(prod[(P, primary_team(P, pid), pid)][c] for pid in tin)
                usable = c not in DEF_CATS or has_def[P]
                row[f"tin_{c}"] = raw if usable else None
                row[f"tin_{c}_share"] = raw / tot[c] if usable and tot[c] > 0 else None
            elsewhere = {pid for pid in stay if any(t != T for t in ON_ROSTER.get((S, pid), []))}
            out = (elsewhere | (portal_out.get(T, set()) & set(cur))) - roster
            row["tout_n"] = len(out)
            row["tout_n_portal_only"] = len((portal_out.get(T, set()) & set(cur)) - elsewhere - roster)
            for c in CATS:
                usable = tot[c] > 0 and (c not in DEF_CATS or has_def[P])
                row[f"tout_{c}_share"] = sum(cur[pid][c] for pid in out) / tot[c] if usable else None
        else:
            row["tin_n"] = row["tout_n"] = row["tout_n_portal_only"] = None
            for c in CATS:
                row[f"tin_{c}"] = row[f"tin_{c}_share"] = row[f"tout_{c}_share"] = None
        tal = q("select talent from cfb_cfbteamtalent where season = %s and team_id = %s", [S, T])
        row["talent"] = tal[0][0] if tal else None
        rr = q("select avg(rating), count(rating) from cfb_cfbrecruit where team_id = %s and year between %s and %s and rating is not null",
               [T, S - 3, S])
        row["rec_avg4"], row["rec_n4"] = (rr[0][0], rr[0][1]) if rr and rr[0][1] else (None, 0)
        rc = q("select count(distinct year) from cfb_cfbrecruit where team_id = %s and year between %s and %s", [T, S - 3, S])
        row["rec_classes4"] = rc[0][0]
        OUT.append(row)

    # coverage
    rs = [r for r in OUT if r["season"] == S]
    cov = {"fbs_teams": len(rs), "roster": sum(r["roster_n"] > 0 for r in rs), "prev_box": sum(r["prev_box_players"] > 0 for r in rs),
           "prev_not_fbs": [r["school"] for r in rs if r["prev_level"] != "fbs"], "ret_qb": sum(r["ret_qb"] is not None for r in rs),
           "talent": sum(r["talent"] is not None for r in rs), "rec_avg4": sum(r["rec_avg4"] is not None for r in rs),
           "rec_4_classes": sum(r["rec_classes4"] == 4 for r in rs),
           "transfers": sum(r["tin_n"] is not None for r in rs)}
    for c in CATS:
        cov[f"ret_{c}"] = sum(r[f"ret_{c}"] is not None for r in rs)
    cov["no_roster"] = [r["school"] for r in rs if r["roster_n"] == 0]
    cov["no_talent"] = [r["school"] for r in rs if r["talent"] is None][:12]
    REP["seasons"][str(S)] = cov
    if S >= PORTAL_FROM:
        prs = PORTAL.get(S, [])
        REP["portal"][str(S)] = {
            "rows": len(prs), "origin_routes": dict(Counter(p["ro"] for p in prs)), "dest_routes": dict(Counter(p["rd"] for p in prs)),
            "origin_matched": sum(p["o"] is not None for p in prs), "dest_named": sum(bool(p["dest"]) for p in prs),
            "dest_matched": sum(p["d"] is not None for p in prs),
            "origin_fbs": sum(p["o"] in set(FBS.get(P, [])) for p in prs if p["o"]),
            "dest_fbs": sum(p["d"] in set(FBS[S]) for p in prs if p["d"]),
            "db_agree_origin": sum(p["o"] == p["o_db"] for p in prs if p["o_db"] or p["o"]),
            "db_differ_origin": sum(1 for p in prs if (p["o_db"] or p["o"]) and p["o"] != p["o_db"]),
            "db_agree_dest": sum(p["d"] == p["d_db"] for p in prs if p["d_db"] or p["d"]),
            "unmatched_origin_names": Counter(p["origin"] for p in prs if p["o"] is None and p["origin"]).most_common(15),
            "unmatched_dest_names": Counter(p["dest"] for p in prs if p["d"] is None and p["dest"]).most_common(15),
            "player_match_origin_fbs": dict(Counter(t for p in prs if p["o"] in set(FBS.get(P, [])) for t in [portal_player(S, p, p["o"], P)[1]])),
            "player_match": dict(pst),
            "months": dict(sorted(Counter(p["date"].strftime("%Y-%m") for p in prs if p["date"]).items())),
        }
        # agreement: id movers (on an FBS S roster, S-1 team elsewhere) vs portal (dest + name)
        movers, in_portal = 0, 0
        pdest = defaultdict(set)
        for p in prs:
            if p["d"] is not None:
                pdest[p["d"]].add(p["name"])
        for T in FBS[S]:
            for pid in ROSTER.get((S, T), set()):
                pt = primary_team(P, pid)
                if pt is not None and pt != T:
                    movers += 1
                    in_portal += PNAME.get(pid) in pdest.get(T, set())
        dest_fbs_producers = [p for p in prs if p["d"] in set(FBS[S]) and p.get("pid") is not None]
        on_dest = sum(p["pid"] in ROSTER.get((S, p["d"]), set()) for p in dest_fbs_producers)
        REP["portal"][str(S)]["id_movers_on_fbs_rosters"] = movers
        REP["portal"][str(S)]["id_movers_found_in_portal"] = in_portal
        REP["portal"][str(S)]["portal_matched_to_fbs_dest"] = len(dest_fbs_producers)
        REP["portal"][str(S)]["portal_matched_on_dest_roster"] = on_dest

# ── roster timing: signs that roster S includes players who joined after season S started ────
REP["multi_effect"] = {}
for S in range(2014, 2027):
    teams_fbs = set(LEVEL_k[1] for LEVEL_k in LEVEL if LEVEL_k[0] == S and LEVEL[LEVEL_k][0] == "fbs")
    other_team_box, two_rosters, later_class, later_class_ath, portal_next_in, never_box = 0, 0, 0, 0, 0, 0
    ex_other, ex_class, ex_portal = [], [], []
    nxt = defaultdict(set)
    for p in PORTAL.get(S + 1, []):
        if p["d"] is not None:
            nxt[p["d"]].add(p["name"])
    sizes = []
    for (ss, T), players in ROSTER.items():
        if ss != S or T not in teams_fbs:
            continue
        sizes.append(len(players))
        for pid in players:
            ts = player_teams.get((S, pid), [])
            if ts and T not in ts:
                other_team_box += 1
                if len(ex_other) < 8:
                    ex_other.append([TEAM[T][1], pid, [TEAM[t][1] for t in ts]])
            if len(ON_ROSTER[(S, pid)]) > 1:
                two_rosters += 1
            ys = [REC_YEAR.get(str(i)) for i in ROSTER_REC.get((S, T, pid), [])]
            if any(y and y > S for y in ys):
                later_class += 1
                if len(ex_class) < 5:
                    ex_class.append([TEAM[T][1], pid, ys])
            if any(y > S for y, _ in REC_BY_ATHLETE.get(pid, [])):
                later_class_ath += 1
            if PNAME.get(pid) in nxt.get(T, set()) and T not in ts:
                portal_next_in += 1
                if len(ex_portal) < 8:
                    ex_portal.append([TEAM[T][1], pid, PNAME.get(pid)])
    sizes.sort()
    REP["roster_timing"][str(S)] = {
        "fbs_rosters": len(sizes), "median_size": sizes[len(sizes) // 2] if sizes else None, "min": sizes[0] if sizes else None,
        "max": sizes[-1] if sizes else None, "box_rows_season_S_for_other_team_only": other_team_box, "on_two_S_rosters": two_rosters,
        "recruit_class_after_S": later_class, "recruit_class_after_S_by_athlete_id": later_class_ath,
        "portal_S_plus_1_into_roster_team_no_box_there": portal_next_in, "examples_other_team": ex_other, "examples_class": ex_class,
        "examples_portal_next": ex_portal}

for S in SEASONS:
    rs = [r for r in OUT if r["season"] == S and r["ret_multi_yds_share"] is not None]
    REP["multi_effect"][str(S)] = {"teams_with_any": sum(r["roster_multi_n"] > 0 for r in rs),
                                   "mean_ret_multi_yds_share": sum(r["ret_multi_yds_share"] for r in rs) / len(rs) if rs else None,
                                   "max_ret_multi_yds_share": max((r["ret_multi_yds_share"] for r in rs), default=None)}
cols = list(OUT[0].keys())
with open(HERE / "roster_features.csv", "w", newline="") as fh:
    wr = csv.DictWriter(fh, fieldnames=cols)
    wr.writeheader()
    for r in OUT:
        wr.writerow({k: ("" if v is None else round(v, 5) if isinstance(v, float) else v) for k, v in r.items()})
(HERE / "roster_features_report.json").write_text(json.dumps(REP, indent=1, default=str))
print("rows", len(OUT), "cols", len(cols))
print(json.dumps({s: {k: v for k, v in c.items() if not isinstance(v, list)} for s, c in REP["seasons"].items()}, indent=0)[:3000])
