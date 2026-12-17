# C1 CR-2b-1: preseason roster features per FBS team-season, 2015-2026

Data only, no model. `roster_features.csv` (one row per FBS team-season, 1576 rows, 51 columns) from `cr2b_roster_features.py` (local DB read-only + the CFBD cache's `/teams` list; **no CFBD request**). Column definitions are in the script's docstring; this file from `cr2b_render.py`.

**Definitions in short.** Season S, team T (FBS in S). S−1 production = box-score totals of T's players over T's S−1 games (regular + postseason). A player's S−1 team = the team with most of his S−1 box rows. Returning share = production of T's S−1 players on T's season-S roster / T's S−1 total, by ESPN athlete id (box rows and rosters carry the same id). Returning QB = T's S−1 leader in pass attempts on the S roster (1/0) + his share of T's attempts. From 2021: transfers in = players on T's S roster whose S−1 team is another team (id), their S−1 production with that team (raw and ÷ T's own S−1 total); transfers out = T's S−1 players on another team's S roster (id) or listed leaving T in the season-S portal (name-matched to T's S−1 players), ÷ T's S−1 total. Talent = CFBD talent composite, season S. Recruiting = mean rating of T's classes S−3..S (the DB holds high-school recruits only).

## Coverage (FBS teams with each feature)

| season | FBS teams | roster | prev_box | ret_pass_yds | ret_rush_yds | ret_rec_yds | ret_tackles | ret_tfl_sacks | ret_pbu_int | ret_qb | transfers | talent | rec_avg4 | rec_4_classes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2015 | 128 | 128 | 127 | 127 | 127 | 127 | 0 | 0 | 0 | 127 | 0 | 128 | 128 | 128 |
| 2016 | 128 | 128 | 128 | 128 | 128 | 128 | 0 | 0 | 0 | 128 | 0 | 128 | 128 | 128 |
| 2017 | 130 | 130 | 128 | 128 | 128 | 128 | 128 | 128 | 128 | 128 | 0 | 130 | 130 | 129 |
| 2018 | 130 | 130 | 130 | 130 | 130 | 130 | 130 | 130 | 130 | 130 | 0 | 130 | 130 | 129 |
| 2019 | 130 | 130 | 130 | 130 | 130 | 130 | 130 | 130 | 130 | 130 | 0 | 130 | 130 | 130 |
| 2020 | 128 | 128 | 128 | 128 | 128 | 128 | 128 | 128 | 128 | 128 | 0 | 128 | 128 | 128 |
| 2021 | 130 | 130 | 127 | 127 | 127 | 127 | 127 | 127 | 127 | 127 | 127 | 130 | 130 | 130 |
| 2022 | 131 | 131 | 130 | 130 | 130 | 130 | 130 | 130 | 130 | 130 | 130 | 131 | 131 | 131 |
| 2023 | 133 | 133 | 133 | 133 | 133 | 133 | 133 | 133 | 133 | 133 | 133 | 133 | 133 | 133 |
| 2024 | 134 | 134 | 134 | 134 | 134 | 134 | 134 | 134 | 134 | 134 | 134 | 134 | 134 | 133 |
| 2025 | 136 | 136 | 135 | 135 | 135 | 135 | 135 | 135 | 135 | 135 | 135 | 134 | 136 | 134 |
| 2026 | 138 | 138 | 137 | 137 | 137 | 137 | 137 | 137 | 137 | 137 | 137 | 138 | 138 | 138 |

- **Up from FCS** (`prev_level` ≠ fbs; S−1 box rows exist only from its games against FBS teams, if any): 2015: Charlotte; 2017: UAB, Coastal Carolina; 2018: Liberty; 2021: UConn, Old Dominion; 2022: James Madison; 2023: Jacksonville State, Sam Houston; 2024: Kennesaw State; 2025: Delaware, Missouri State; 2026: Sacramento State, North Dakota State. Those with no such game have no S−1 box and empty shares (the `prev_box` column above); the rest get shares from a partial base.
- **Defensive features empty for S = 2015 and 2016**: CFBD's 2014 and 2015 box scores have no `defensive` category (checked in the raw cache: passing / rushing / receiving / interceptions / kicking only). Source gap, not an ingest gap.
- **Talent** missing: 2025: Air Force, Navy.
- **Recruiting**: every FBS team-season has a mean; `rec_classes4` < 4 for a few (new FBS teams / missing classes).
- Every FBS team-season has a season-S roster.

Season means (FBS teams):

| season | ret_pass_yds | ret_rush_yds | ret_rec_yds | ret_tackles | ret_tfl_sacks | ret_pbu_int | ret_qb | qb_prev_att_share | tin_n | tin_pass_yds_share | tin_tackles_share | tout_n | tout_pass_yds_share | tout_tackles_share | talent | rec_avg4 | roster_n |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2015 | 0.623 | 0.670 | 0.604 | – | – | – | 0.598 | 0.829 | – | – | – | – | – | – | 530.893 | 0.824 | 71.047 |
| 2016 | 0.609 | 0.696 | 0.631 | – | – | – | 0.609 | 0.786 | – | – | – | – | – | – | 540.997 | 0.826 | 83.891 |
| 2017 | 0.635 | 0.642 | 0.566 | 0.617 | 0.591 | 0.599 | 0.633 | 0.803 | – | – | – | – | – | – | 525.022 | 0.827 | 89.069 |
| 2018 | 0.586 | 0.645 | 0.620 | 0.615 | 0.590 | 0.599 | 0.585 | 0.777 | – | – | – | – | – | – | 545.589 | 0.831 | 94.346 |
| 2019 | 0.603 | 0.644 | 0.577 | 0.602 | 0.586 | 0.609 | 0.608 | 0.790 | – | – | – | – | – | – | 564.922 | 0.834 | 115.200 |
| 2020 | 0.582 | 0.634 | 0.648 | 0.652 | 0.626 | 0.639 | 0.586 | 0.789 | – | – | – | – | – | – | 548.166 | 0.838 | 124.641 |
| 2021 | 0.673 | 0.710 | 0.715 | 0.774 | 0.752 | 0.770 | 0.630 | 0.792 | 3.858 | 0.199 | 0.061 | 5.654 | 0.174 | 0.073 | 566.662 | 0.843 | 115.400 |
| 2022 | 0.564 | 0.581 | 0.555 | 0.590 | 0.583 | 0.588 | 0.562 | 0.787 | 6.277 | 0.199 | 0.076 | 8.600 | 0.233 | 0.098 | 570.361 | 0.847 | 118.618 |
| 2023 | 0.537 | 0.603 | 0.516 | 0.553 | 0.546 | 0.538 | 0.526 | 0.793 | 8.752 | 0.230 | 0.125 | 10.271 | 0.223 | 0.123 | 588.782 | 0.850 | 119.429 |
| 2024 | 0.407 | 0.515 | 0.507 | 0.533 | 0.517 | 0.499 | 0.373 | 0.785 | 10.701 | 0.265 | 0.157 | 12.970 | 0.307 | 0.167 | 637.810 | 0.853 | 120.866 |
| 2025 | 0.430 | 0.396 | 0.354 | 0.421 | 0.401 | 0.403 | 0.430 | 0.811 | 13.593 | 0.285 | 0.184 | 15.104 | 0.301 | 0.201 | 652.414 | 0.855 | 114.640 |
| 2026 | 0.403 | 0.420 | 0.349 | 0.413 | 0.380 | 0.395 | 0.380 | 0.808 | 15.445 | 0.269 | 0.207 | 16.109 | 0.297 | 0.221 | 672.000 | 0.859 | 114.594 |

Returning shares fall from about 0.6 to about 0.4 after 2023 (portal era; 2023 also ends the COVID extra year). Spot checks of 2024 'QB not returning' teams (USC Caleb Williams, LSU Jayden Daniels, Oklahoma Dillon Gabriel to Oregon, Ohio State Kyle McCord to Syracuse, ...) are all correct.

## Transfers: matching to our teams

CFBD's portal rows (`/player/portal`) carry **no ids**: names only, for the player and for the origin / destination schools. Team matching therefore tries ids first through CFBD's own `/teams` list: portal school name = a CFBD `/teams` school → that CFBD team id (= ESPN id) → our team (`id`); else the DB's cfbd external name (`name`); else a unique CFBD alternate name (`alt_id`). `cfbd_not_ours` = CFBD knows the school but we have no such team (it never played an FBS team in our seasons: D-II/III, NAIA, Ivy); `unknown` = not a CFBD `/teams` school name (mostly junior colleges). The id route and the DB's stored `origin_team` / `destination_team` agree on every row both matched (0 differences). The `name` route is used only for three school names CFBD lists twice under different ids (Charlotte, Troy, Saint Francis), where the id route is ambiguous.

| season | rows | origin: id | name | alt | cfbd not ours | unknown | origin unmatched | dest named | dest: id | name | cfbd not ours | unknown | dest unmatched | no dest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2021 | 1770 | 1735 | 23 | 0 | 12 | 0 | 0.7% | 1053 | 983 | 19 | 35 | 16 | 4.8% | 717 |
| 2022 | 2273 | 2220 | 22 | 0 | 30 | 1 | 1.4% | 1367 | 1306 | 8 | 47 | 6 | 3.9% | 906 |
| 2023 | 2502 | 2415 | 30 | 0 | 56 | 1 | 2.3% | 1607 | 1554 | 25 | 23 | 5 | 1.7% | 895 |
| 2024 | 3378 | 3224 | 53 | 0 | 97 | 4 | 3.0% | 2654 | 2517 | 39 | 85 | 13 | 3.7% | 724 |
| 2025 | 4499 | 4213 | 69 | 0 | 203 | 14 | 4.8% | 3770 | 3524 | 50 | 180 | 16 | 5.2% | 729 |
| 2026 | 4665 | 4223 | 54 | 0 | 362 | 26 | 8.3% | 3729 | 3628 | 36 | 61 | 4 | 1.7% | 936 |

Unmatched names are non-FBS schools we do not carry, e.g. 2024 origin: Harvard (9), Dartmouth (5), Pennsylvania (5), Cornell (5), Notre Dame College (4), Hillsdale College (3), Grand Valley State (3), Brown (3); destination: Garden City C.C. (6), Valdosta State (3), Albany State (3), Coffeyville C.C. (3), Trinity Valley C.C. (3), East Mississippi C.C. (3), Grand Valley State (2), Butler C.C. (2). None of the 429 unmatched school names is an FBS school (checked against every FBS team-season's school and cfbd name).

**Players.** A portal row is matched to an ESPN athlete id among its origin team's S−1 box and roster players: normalised full name (accents, punctuation and Jr/II/III dropped) unique, else last name + first initial unique.

| season | portal rows, FBS origin | full name | initial | ambiguous | unmatched | player unmatched | id movers onto FBS rosters | of them in portal | portal → FBS dest, player matched | on dest S roster |
|---|---|---|---|---|---|---|---|---|---|---|
| 2021 | 1652 | 1442 | 72 | 4 | 134 | 8.4% | 500 | 70.0% | 692 | 81.6% |
| 2022 | 2123 | 1774 | 98 | 12 | 239 | 11.8% | 826 | 73.0% | 930 | 94.8% |
| 2023 | 2251 | 2005 | 78 | 4 | 164 | 7.5% | 1164 | 72.9% | 1322 | 95.9% |
| 2024 | 2951 | 2640 | 84 | 9 | 218 | 7.7% | 1434 | 87.4% | 1824 | 96.1% |
| 2025 | 3686 | 3293 | 80 | 16 | 297 | 8.5% | 1841 | 91.6% | 2438 | 97.8% |
| 2026 | 3478 | 3350 | 53 | 7 | 68 | 2.2% | 2118 | 94.2% | 2933 | 97.6% |

Transfers in are counted from ids (on T's S roster, S−1 box rows for another team), so they do not depend on the name match; the portal finds 70-73% of them in 2021-2023 and 87-94% from 2024 (earlier portal lists are less complete, or players moved without a portal row we can match). Transfers out use both routes: `tout_n_portal_only` counts those found only in the portal (left T, not on any S roster: FCS/D-II destinations, or not yet on a roster).

## Does the season-S roster include players who joined after S started?

| S | FBS rosters | median size | range | recruit class > S | S box rows only for another team | on two S rosters | in portal S+1 into this team, no S box here |
|---|---|---|---|---|---|---|---|
| 2014 | 128 | 63 | 29-83 | 6 | 2 | 4 | 0 |
| 2015 | 128 | 71 | 31-95 | 22 | 2 | 5 | 0 |
| 2016 | 128 | 84 | 57-111 | 27 | 3 | 14 | 0 |
| 2017 | 130 | 89 | 46-129 | 35 | 4 | 14 | 0 |
| 2018 | 130 | 93 | 76-138 | 37 | 2 | 14 | 0 |
| 2019 | 130 | 114 | 98-174 | 49 | 1 | 2 | 0 |
| 2020 | 128 | 121 | 85-170 | 37 | 25 | 78 | 11 |
| 2021 | 130 | 116 | 90-171 | 33 | 165 | 350 | 27 |
| 2022 | 131 | 117 | 100-178 | 16 | 0 | 1 | 10 |
| 2023 | 133 | 118 | 101-180 | 3 | 1 | 1 | 1 |
| 2024 | 134 | 120 | 106-185 | 1 | 3 | 7 | 0 |
| 2025 | 136 | 112 | 98-194 | 0 | 2 | 5 | 0 |
| 2026 | 138 | 112 | 102-194 | 0 | 0 | 0 | 0 |

- **Yes, for 2015-2021 (small):** 22-49 roster entries a season belong to a recruit of class S+1 (linked by the roster's recruit id; same count by the recruit's athlete id), i.e. early enrollees who arrived in January after season S: those rosters were captured after the season. They have no S−1 production, so returning / transfer shares are unaffected; `roster_n` is slightly inflated. From 2022 the count is 0-16, and 0 for 2025-2026.
- **2020-2021 rosters carry stale rows** (CFBD source; 195 ids appear twice in the raw 2021 roster): a player who moved is listed on both his old and new team. Effect if left: the old team's returning share is too high (South Florida 2021: QB Jordan McCloud, gone to Arizona, still on USF's roster, returning passing share 1.00; Kentucky 2021, Terry Wilson: 1.00). Handling here, preseason information only: when a player is on two season-S rosters and the season-S portal lists him leaving T, his T entry is dropped (`roster_dropped_stale_n`; 72 entries in 2021, 1 in 2024; South Florida 2021 → 0.30, Kentucky → 0.11). What remains is flagged per team: `roster_multi_n` and `ret_multi_yds_share` (share of T's S−1 yards resting on players also on another S roster). 2021: 112 teams, mean 0.010, max 0.31; every other season ≤ 0.002 mean.
- 'S box rows only for another team' (on T's S roster, played S for someone else): 165 in 2021, 25 in 2020, ≤ 4 elsewhere: the same stale rows. 'In portal S+1 into this team, no S box here' (a later arrival on the S roster): 27 in 2021, 10-11 in 2020/2022, ≤ 1 elsewhere. The 2026 roster shows none of these signs.
- Roster sizes grow from a median 63 (2014) to 112-120 (2019+): 2014-2016 rosters are partial in the source. 2014-2015 returning shares rest on whoever is listed; a missing player counts as not returning.

## Not done here

No model, no feature selection, no imputation. Empty cells are real gaps (see coverage).
