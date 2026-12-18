"""Render evidence/C1/cr2b1_roster_features.md from roster_features_report.json + roster_features.csv.

    python docs/model_status/evidence/C1/cr2b/cr2b_render.py
"""
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = json.loads((HERE / "roster_features_report.json").read_text())
ROWS = list(csv.DictReader(open(HERE / "roster_features.csv")))
SEASONS = [str(s) for s in range(2015, 2027)]
L = []


def w(s=""):
    L.append(s)


def tbl(head, rows):
    w("| " + " | ".join(str(h) for h in head) + " |")
    w("|" + "|".join("---" for _ in head) + "|")
    for r in rows:
        w("| " + " | ".join(str(c) for c in r) + " |")
    w()


def mean(col, s):
    v = [float(r[col]) for r in ROWS if r["season"] == s and r[col] != ""]
    return f"{sum(v) / len(v):.3f}" if v else "–"


def pct(a, b):
    return f"{100 * a / b:.1f}%" if b else "–"


C = R["seasons"]
P = R["portal"]
T = R["roster_timing"]
w("# C1 CR-2b-1: preseason roster features per FBS team-season, 2015-2026")
w()
w("Data only, no model. `roster_features.csv` (one row per FBS team-season, "
  f"{len(ROWS)} rows, {len(ROWS[0])} columns) from `cr2b_roster_features.py` (local DB read-only + the CFBD cache's `/teams` list; "
  "**no CFBD request**). Column definitions are in the script's docstring; this file from `cr2b_render.py`.")
w()
w("**Definitions in short.** Season S, team T (FBS in S). S−1 production = box-score totals of T's players over T's S−1 games "
  "(regular + postseason). A player's S−1 team = the team with most of his S−1 box rows. Returning share = production of T's S−1 "
  "players on T's season-S roster / T's S−1 total, by ESPN athlete id (box rows and rosters carry the same id). Returning QB = T's S−1 "
  "leader in pass attempts on the S roster (1/0) + his share of T's attempts. From 2021: transfers in = players on T's S roster whose "
  "S−1 team is another team (id), their S−1 production with that team (raw and ÷ T's own S−1 total); transfers out = T's S−1 players "
  "on another team's S roster (id) or listed leaving T in the season-S portal (name-matched to T's S−1 players), ÷ T's S−1 total. "
  "Talent = CFBD talent composite, season S. Recruiting = mean rating of T's classes S−3..S (the DB holds high-school recruits only).")
w()

w("## Coverage (FBS teams with each feature)")
w()
feats = ["roster", "prev_box", "ret_pass_yds", "ret_rush_yds", "ret_rec_yds", "ret_tackles", "ret_tfl_sacks", "ret_pbu_int", "ret_qb",
         "transfers", "talent", "rec_avg4", "rec_4_classes"]
tbl(["season", "FBS teams"] + feats, [[s, C[s]["fbs_teams"]] + [C[s][f] for f in feats] for s in SEASONS])
w("- **Up from FCS** (`prev_level` ≠ fbs; S−1 box rows exist only from its games against FBS teams, if any): " +
  "; ".join(f"{s}: {', '.join(C[s]['prev_not_fbs'])}" for s in SEASONS if C[s]["prev_not_fbs"]) +
  ". Those with no such game have no S−1 box and empty shares (the `prev_box` column above); the rest get shares from a partial base.")
w("- **Defensive features empty for S = 2015 and 2016**: CFBD's 2014 and 2015 box scores have no `defensive` category (checked in the raw "
  "cache: passing / rushing / receiving / interceptions / kicking only). Source gap, not an ingest gap.")
w("- **Talent** missing: " + "; ".join(f"{s}: {', '.join(C[s]['no_talent'])}" for s in SEASONS if C[s]["no_talent"]) + ".")
w("- **Recruiting**: every FBS team-season has a mean; `rec_classes4` < 4 for a few (new FBS teams / missing classes).")
w("- Every FBS team-season has a season-S roster.")
w()
w("Season means (FBS teams):")
w()
mc = ["ret_pass_yds", "ret_rush_yds", "ret_rec_yds", "ret_tackles", "ret_tfl_sacks", "ret_pbu_int", "ret_qb", "qb_prev_att_share",
      "tin_n", "tin_pass_yds_share", "tin_tackles_share", "tout_n", "tout_pass_yds_share", "tout_tackles_share", "talent", "rec_avg4", "roster_n"]
tbl(["season"] + mc, [[s] + [mean(c, s) for c in mc] for s in SEASONS])
w("Returning shares fall from about 0.6 to about 0.4 after 2023 (portal era; 2023 also ends the COVID extra year). Spot checks of "
  "2024 'QB not returning' teams (USC Caleb Williams, LSU Jayden Daniels, Oklahoma Dillon Gabriel to Oregon, Ohio State Kyle McCord to "
  "Syracuse, ...) are all correct.")
w()

w("## Transfers: matching to our teams")
w()
w("CFBD's portal rows (`/player/portal`) carry **no ids**: names only, for the player and for the origin / destination schools. Team "
  "matching therefore tries ids first through CFBD's own `/teams` list: portal school name = a CFBD `/teams` school → that CFBD team id "
  "(= ESPN id) → our team (`id`); else the DB's cfbd external name (`name`); else a unique CFBD alternate name (`alt_id`). "
  "`cfbd_not_ours` = CFBD knows the school but we have no such team (it never played an FBS team in our seasons: D-II/III, NAIA, Ivy); "
  "`unknown` = not a CFBD `/teams` school name (mostly junior colleges). The id route and the DB's stored `origin_team` / "
  "`destination_team` agree on every row both matched (0 differences). The `name` route is used only for three school names CFBD "
  "lists twice under different ids (Charlotte, Troy, Saint Francis), where the id route is ambiguous.")
w()
rows = []
for s in [x for x in SEASONS if x in P]:
    p = P[s]
    o, d = p["origin_routes"], p["dest_routes"]
    rows.append([s, p["rows"], o.get("id", 0), o.get("name", 0), o.get("alt_id", 0), o.get("cfbd_not_ours", 0), o.get("unknown", 0),
                 pct(p["rows"] - p["origin_matched"], p["rows"]), p["dest_named"], d.get("id", 0), d.get("name", 0), d.get("cfbd_not_ours", 0),
                 d.get("unknown", 0), pct(p["dest_named"] - p["dest_matched"], p["dest_named"]), d.get("none", 0)])
tbl(["season", "rows", "origin: id", "name", "alt", "cfbd not ours", "unknown", "origin unmatched", "dest named", "dest: id", "name",
     "cfbd not ours", "unknown", "dest unmatched", "no dest"], rows)
w("Unmatched names are non-FBS schools we do not carry, e.g. 2024 origin: " +
  ", ".join(f"{n} ({c})" for n, c in P["2024"]["unmatched_origin_names"][:8]) + "; destination: " +
  ", ".join(f"{n.strip()} ({c})" for n, c in P["2024"]["unmatched_dest_names"][:8]) + ". None of the 429 unmatched school names is an FBS school (checked against every FBS team-season's school and cfbd name).")
w()
w("**Players.** A portal row is matched to an ESPN athlete id among its origin team's S−1 box and roster players: normalised full name "
  "(accents, punctuation and Jr/II/III dropped) unique, else last name + first initial unique.")
w()
rows = []
for s in [x for x in SEASONS if x in P]:
    m = P[s]["player_match_origin_fbs"]
    n = sum(m.values())
    rows.append([s, n, m.get("full", 0), m.get("initial", 0), m.get("ambiguous", 0), m.get("unmatched", 0), pct(m.get("ambiguous", 0) + m.get("unmatched", 0), n),
                 P[s]["id_movers_on_fbs_rosters"], pct(P[s]["id_movers_found_in_portal"], P[s]["id_movers_on_fbs_rosters"]),
                 P[s]["portal_matched_to_fbs_dest"], pct(P[s]["portal_matched_on_dest_roster"], P[s]["portal_matched_to_fbs_dest"])])
tbl(["season", "portal rows, FBS origin", "full name", "initial", "ambiguous", "unmatched", "player unmatched", "id movers onto FBS rosters",
     "of them in portal", "portal → FBS dest, player matched", "on dest S roster"], rows)
w("Transfers in are counted from ids (on T's S roster, S−1 box rows for another team), so they do not depend on the name match; "
  "the portal finds 70-73% of them in 2021-2023 and 87-94% from 2024 (earlier portal lists are less complete, or players moved without a "
  "portal row we can match). Transfers out use both routes: `tout_n_portal_only` counts those found only in the portal (left T, not on "
  "any S roster: FCS/D-II destinations, or not yet on a roster).")
w()

w("## Does the season-S roster include players who joined after S started?")
w()
rows = []
for s in [str(x) for x in range(2014, 2027)]:
    t = T[s]
    rows.append([s, t["fbs_rosters"], t["median_size"], f"{t['min']}-{t['max']}", t["recruit_class_after_S"],
                 t["box_rows_season_S_for_other_team_only"], t["on_two_S_rosters"], t["portal_S_plus_1_into_roster_team_no_box_there"]])
tbl(["S", "FBS rosters", "median size", "range", "recruit class > S", "S box rows only for another team", "on two S rosters",
     "in portal S+1 into this team, no S box here"], rows)
w("- **Yes, for 2015-2021 (small):** 22-49 roster entries a season belong to a recruit of class S+1 (linked by the roster's recruit id; "
  "same count by the recruit's athlete id), i.e. early enrollees who arrived in January after season S: those rosters were captured "
  "after the season. They have no S−1 production, so returning / transfer shares are unaffected; `roster_n` is slightly inflated. "
  "From 2022 the count is 0-16, and 0 for 2025-2026.")
w("- **2020-2021 rosters carry stale rows** (CFBD source; 195 ids appear twice in the raw 2021 roster): a player who moved is listed on "
  "both his old and new team. Effect if left: the old team's returning share is too high (South Florida 2021: QB Jordan McCloud, "
  "gone to Arizona, still on USF's roster, returning passing share 1.00; Kentucky 2021, Terry Wilson: 1.00). Handling here, preseason information only: when a player is on two season-S rosters and "
  "the season-S portal lists him leaving T, his T entry is dropped (`roster_dropped_stale_n`; 72 entries in 2021, 1 in 2024; South Florida 2021 → 0.30, Kentucky → 0.11). "
  "What remains is flagged per team: `roster_multi_n` and `ret_multi_yds_share` (share of T's S−1 yards resting on players also on "
  "another S roster). 2021: " + f"{R['multi_effect']['2021']['teams_with_any']} teams, mean {R['multi_effect']['2021']['mean_ret_multi_yds_share']:.3f}, "
  f"max {R['multi_effect']['2021']['max_ret_multi_yds_share']:.2f}" + "; every other season ≤ 0.002 mean.")
w("- 'S box rows only for another team' (on T's S roster, played S for someone else): 165 in 2021, 25 in 2020, ≤ 4 elsewhere: "
  "the same stale rows. 'In portal S+1 into this team, no S box here' (a later arrival on the S roster): 27 in 2021, 10-11 in 2020/2022, "
  "≤ 1 elsewhere. The 2026 roster shows none of these signs.")
w("- Roster sizes grow from a median 63 (2014) to 112-120 (2019+): 2014-2016 rosters are partial in the source. 2014-2015 returning "
  "shares rest on whoever is listed; a missing player counts as not returning.")
w()
w("## Not done here")
w()
w("No model, no feature selection, no imputation. Empty cells are real gaps (see coverage).")

(HERE.parent / "cr2b1_roster_features.md").write_text("\n".join(L) + "\n")
print("wrote", len(L), "lines")
