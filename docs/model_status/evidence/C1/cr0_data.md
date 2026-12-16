# CR-0: CFB data inventory, per season 2005-2026

Source: local macfax Postgres (read-only) and the CFBD raw cache `~/.cache/macfax/cfb/cfbd/`; script `evidence/C1/cr0/cr0_census.py`, output `cr0_census.json`. The local DB is not prod. **2005-2013: nothing is stored; the only pre-2014 object anywhere is the raw CFBD `/games` response for 2013 (848 FBS-involved games, used as the 2014 prior seed and never written to the DB).** `–` = none. Season = start year.

## 1. Games

| Season | Games | Completed | FBS-v-FBS | FBS-v-FCS | Neutral | OT | Conf. title | Postseason | Completed w/o score | Not completed |
|---|---|---|---|---|---|---|---|---|---|---|
| 2005 | – | – | – | – | – | – | – | – | – | – |
| 2006 | – | – | – | – | – | – | – | – | – | – |
| 2007 | – | – | – | – | – | – | – | – | – | – |
| 2008 | – | – | – | – | – | – | – | – | – | – |
| 2009 | – | – | – | – | – | – | – | – | – | – |
| 2010 | – | – | – | – | – | – | – | – | – | – |
| 2011 | – | – | – | – | – | – | – | – | – | – |
| 2012 | – | – | – | – | – | – | – | – | – | – |
| 2013 | – | – | – | – | – | – | – | – | – | – |
| 2014 | 868 | 868 | 760 | 108 | 68 | 35 | 7 | 39 | 0 | 0 |
| 2015 | 870 | 870 | 765 | 105 | 68 | 36 | 8 | 41 | 0 | 0 |
| 2016 | 873 | 873 | 760 | 113 | 68 | 42 | 8 | 41 | 0 | 0 |
| 2017 | 874 | 874 | 776 | 98 | 63 | 34 | 9 | 40 | 0 | 0 |
| 2018 | 884 | 884 | 772 | 112 | 62 | 34 | 10 | 39 | 0 | 0 |
| 2019 | 888 | 888 | 774 | 114 | 59 | 30 | 10 | 40 | 0 | 0 |
| 2020 | 570 | 570 | 534 | 36 | 37 | 21 | 9 | 26 | 0 | 0 |
| 2021 | 887 | 887 | 770 | 117 | 59 | 32 | 10 | 38 | 0 | 0 |
| 2022 | 896 | 896 | 776 | 120 | 62 | 42 | 10 | 42 | 0 | 0 |
| 2023 | 910 | 910 | 792 | 118 | 63 | 36 | 10 | 42 | 0 | 0 |
| 2024 | 920 | 919 | 798 | 121 | 80 | 39 | 9 | 46 | 0 | 1 |
| 2025 | 934 | 934 | 808 | 126 | 64 | 45 | 9 | 46 | 0 | 0 |
| 2026 | 942 | 902 | 775 | 127 | 16 | 36 | 10 | 40 | 0 | 40 |

Teams per season with a level (`CFBTeamSeason`): 2014: 128 FBS, 81 FCS; 2015: 128 FBS, 80 FCS; 2016: 128 FBS, 88 FCS; 2017: 130 FBS, 82 FCS; 2018: 130 FBS, 89 FCS; 2019: 130 FBS, 87 FCS; 2020: 128 FBS, 16 FCS; 2021: 130 FBS, 97 FCS; 2022: 131 FBS, 97 FCS; 2023: 133 FBS, 96 FCS; 2024: 134 FBS, 96 FCS; 2025: 136 FBS, 94 FCS; 2026: 138 FBS, 100 FCS. FCS rows exist only for teams that played an FBS team (no FCS-v-FCS games are stored). 2020 stores 16 FCS teams (most FCS schools did not play fall 2020); 2026 is in progress (40 games not completed at the census date). 2024 has 1 game not completed.

## 2. Plays, drives and the play-by-play integrity check

`CFBGamePlayCheck` derives each game's score from its plays and compares it with the final (`matches_final`); a game that fails is **flagged** and its cause stored. Source is CFBD plays unless CFBD fails the check and ESPN's feed is used.

| Season | Games with plays | Plays | Drives | Check rows | Match final | Flagged | CFBD-sourced | ESPN-sourced | FBS-v-FBS completed with no check row |
|---|---|---|---|---|---|---|---|---|---|
| 2005 | – | – | – | – | – | – | – | – | – |
| 2006 | – | – | – | – | – | – | – | – | – |
| 2007 | – | – | – | – | – | – | – | – | – |
| 2008 | – | – | – | – | – | – | – | – | – |
| 2009 | – | – | – | – | – | – | – | – | – |
| 2010 | – | – | – | – | – | – | – | – | – |
| 2011 | – | – | – | – | – | – | – | – | – |
| 2012 | – | – | – | – | – | – | – | – | – |
| 2013 | – | – | – | – | – | – | – | – | – |
| 2014 | 853 | 158923 | 22562 | 853 | 811 | 42 | 819 | 34 | 13 |
| 2015 | 863 | 161432 | 22855 | 863 | 856 | 7 | 835 | 28 | 7 |
| 2016 | 857 | 158503 | 22515 | 857 | 844 | 13 | 832 | 25 | 13 |
| 2017 | 869 | 158468 | 22521 | 869 | 855 | 14 | 848 | 21 | 4 |
| 2018 | 881 | 160739 | 22735 | 881 | 876 | 5 | 790 | 91 | 2 |
| 2019 | 887 | 159923 | 22397 | 887 | 877 | 10 | 834 | 53 | 1 |
| 2020 | 564 | 102075 | 14081 | 564 | 559 | 5 | 496 | 68 | 5 |
| 2021 | 844 | 150692 | 20642 | 844 | 807 | 37 | 748 | 96 | 25 |
| 2022 | 859 | 152254 | 21095 | 859 | 810 | 49 | 813 | 46 | 28 |
| 2023 | 902 | 157259 | 21699 | 902 | 871 | 31 | 874 | 28 | 5 |
| 2024 | 901 | 159658 | 21403 | 901 | 855 | 46 | 870 | 31 | 15 |
| 2025 | 933 | 166029 | 21906 | 933 | 921 | 12 | 852 | 81 | 1 |
| 2026 | 902 | 160302 | 21111 | 902 | 897 | 5 | 872 | 30 | 0 |

Flagged games by cause:

| Season | ESPN's play fields contradict its own scoring list | ESPN's scoring list does not sum to the final | listed scoring play missing from the stored source's plays | the source's play ids carry different plays than ESPN's list | touchdown try missing from the source's text |
|---|---|---|---|---|---|
| 2014 | 4 | 1 | 8 | 0 | 29 |
| 2015 | 2 | 1 | 3 | 0 | 1 |
| 2016 | 0 | 1 | 11 | 0 | 1 |
| 2017 | 2 | 0 | 11 | 0 | 1 |
| 2018 | 1 | 2 | 2 | 0 | 0 |
| 2019 | 0 | 1 | 6 | 0 | 3 |
| 2020 | 2 | 0 | 3 | 0 | 0 |
| 2021 | 5 | 4 | 25 | 1 | 2 |
| 2022 | 2 | 0 | 46 | 0 | 1 |
| 2023 | 1 | 0 | 30 | 0 | 0 |
| 2024 | 4 | 0 | 42 | 0 | 0 |
| 2025 | 4 | 1 | 7 | 0 | 0 |
| 2026 | 5 | 0 | 0 | 0 | 0 |
| **Total** | 32 | 11 | 194 | 1 | 38 |

## 3. Lines (closing coverage)

`CFBGameLine`: one row per (game, provider). `consensus` is a CFBD provider name; the V0-2 harness takes `consensus` when present and otherwise the **median across providers**, so the 'closing line' is a different thing before and after 2022 (see the consensus column).

| Season | Games with any line | With spread | With `consensus` spread | With over/under | Completed FBS-v-FBS with spread | Providers |
|---|---|---|---|---|---|---|
| 2005 | – | – | – | – | – | – |
| 2006 | – | – | – | – | – | – |
| 2007 | – | – | – | – | – | – |
| 2008 | – | – | – | – | – | – |
| 2009 | – | – | – | – | – | – |
| 2010 | – | – | – | – | – | – |
| 2011 | – | – | – | – | – | – |
| 2012 | – | – | – | – | – | – |
| 2013 | – | – | – | – | – | – |
| 2014 | 865 | 865 | 810 | 760 | 760 | 3 |
| 2015 | 832 | 832 | 795 | 765 | 765 | 3 |
| 2016 | 866 | 866 | 842 | 760 | 760 | 3 |
| 2017 | 874 | 873 | 859 | 785 | 776 | 3 |
| 2018 | 869 | 869 | 800 | 851 | 772 | 4 |
| 2019 | 881 | 881 | 880 | 881 | 774 | 5 |
| 2020 | 567 | 567 | 567 | 567 | 534 | 8 |
| 2021 | 887 | 887 | 870 | 887 | 770 | 7 |
| 2022 | 892 | 892 | 880 | 892 | 776 | 5 |
| 2023 | 907 | 907 | 29 | 907 | 792 | 7 |
| 2024 | 904 | 904 | 0 | 903 | 798 | 3 |
| 2025 | 934 | 934 | 0 | 934 | 808 | 3 |
| 2026 | 942 | 942 | 0 | 942 | 775 | 2 |

The harness (`closing_spreads`) reads the same data from the CFBD cache, not the table; for the 11 pooled seasons every FBS-v-FBS game has a spread (8,551 of 8,551 in `cr0_errors.md`). The table stores whatever CFBD returned (openers and closes are separate columns; which is the close is CFBD's labelling, not verified here).

## 4. CFBD Elo

Weekly: `CFBDEloWeekly` (team, season, season type, week, elo), regular-season weeks 0-15 (16 in 2014, 2020, 2024, 2025) plus one postseason snapshot, i.e. weekly. What week 0 means (preseason or the first week) was not checked. Per game: `CFBDGameElo` pregame and postgame Elo on the game row.

| Season | Weekly rows | Distinct (type, week) | Teams | Regular weeks | Games with both pregame Elo | Completed FBS-v-FBS with Elo | Completed FBS-v-FCS with any Elo |
|---|---|---|---|---|---|---|---|
| 2005 | – | – | – | – | – | – | – |
| 2006 | – | – | – | – | – | – | – |
| 2007 | – | – | – | – | – | – | – |
| 2008 | – | – | – | – | – | – | – |
| 2009 | – | – | – | – | – | – | – |
| 2010 | – | – | – | – | – | – | – |
| 2011 | – | – | – | – | – | – | – |
| 2012 | – | – | – | – | – | – | – |
| 2013 | – | – | – | – | – | – | – |
| 2014 | 2188 | 18 | 130 | 0-16 | 763 | 760 | 3 |
| 2015 | 2054 | 17 | 130 | 0-15 | 768 | 765 | 3 |
| 2016 | 2064 | 17 | 130 | 0-15 | 763 | 760 | 3 |
| 2017 | 2113 | 17 | 132 | 0-15 | 778 | 776 | 2 |
| 2018 | 2094 | 17 | 131 | 0-15 | 773 | 772 | 1 |
| 2019 | 2103 | 17 | 131 | 0-15 | 775 | 774 | 1 |
| 2020 | 1604 | 18 | 127 | 0-16 | 534 | 534 | 0 |
| 2021 | 2107 | 17 | 130 | 0-15 | 778 | 770 | 11 |
| 2022 | 2227 | 17 | 131 | 0-15 | 776 | 776 | 118 |
| 2023 | 2261 | 17 | 133 | 0-15 | 792 | 792 | 118 |
| 2024 | 2410 | 18 | 134 | 0-16 | 799 | 798 | 121 |
| 2025 | 2447 | 18 | 136 | 0-16 | 808 | 808 | 125 |
| 2026 | 2346 | 17 | 138 | 0-15 | 815 | 775 | 127 |

## 5. Team inputs: recruiting, talent, returning production, transfers, rosters

`recruits` are keyed by signing class (`year`), not by season; the recruit counts below are the class of that year. Talent rows (`CFBTeamTalent`, CFBD `/talent`): none for 2014, 157 rows for 2017, and only 134-138 rows from 2024 on (FBS teams only; earlier seasons list 217-233 teams). Returning production is CFBD's (PPA-based), cross-check only. Transfers (portal) start 2021. Rosters are `CFBRosterEntry` (player-season).

| Season | Team recruiting rows | Recruits in class (with team / with athlete id) | Talent rows | Returning production rows | Transfers (with destination team) | Roster rows (teams) |
|---|---|---|---|---|---|---|
| 2005 | – | – | – | – | – | – |
| 2006 | – | – | – | – | – | – |
| 2007 | – | – | – | – | – | – |
| 2008 | – | – | – | – | – | – |
| 2009 | – | – | – | – | – | – |
| 2010 | – | – | – | – | – | – |
| 2011 | – | – | – | – | – | – |
| 2012 | – | – | – | – | – | – |
| 2013 | – | – | – | – | – | – |
| 2014 | 222 | 3772 (2433 / 1786) | – | 125 | – | 9399 (221) |
| 2015 | 221 | 3516 (2317 / 1289) | 221 | 128 | – | 10509 (224) |
| 2016 | 228 | 4452 (3593 / 1655) | 225 | 128 | – | 14090 (226) |
| 2017 | 221 | 4710 (3679 / 1539) | 157 | 128 | – | 14728 (225) |
| 2018 | 218 | 4348 (3464 / 2065) | 227 | 130 | – | 15694 (228) |
| 2019 | 217 | 4455 (3502 / 2650) | 226 | 130 | – | 18212 (217) |
| 2020 | 196 | 4413 (3482 / 2611) | 217 | 130 | – | 16423 (144) |
| 2021 | 185 | 3364 (3091 / 2252) | 221 | 128 | 1770 (1002) | 18633 (227) |
| 2022 | 179 | 3955 (2976 / 2728) | 230 | 130 | 2273 (1314) | 28020 (246) |
| 2023 | 172 | 4166 (3319 / 2672) | 233 | 131 | 2502 (1579) | 21222 (247) |
| 2024 | 188 | 4236 (3414 / 2668) | 134 | 133 | 3378 (2556) | 21634 (249) |
| 2025 | 216 | 4120 (3521 / 3253) | 134 | 134 | 4499 (3574) | 27461 (250) |
| 2026 | 209 | 3987 (3595 / 2740) | 138 | 136 | 4665 (3664) | 27830 (249) |

## 6. Game-level stats, polls, coaches

| Season | Player game-stat rows (games) | Team game-stat rows (games) | Poll rows (weeks, polls) |
|---|---|---|---|
| 2005 | – | – | – |
| 2006 | – | – | – |
| 2007 | – | – | – |
| 2008 | – | – | – |
| 2009 | – | – | – |
| 2010 | – | – | – |
| 2011 | – | – | – |
| 2012 | – | – | – |
| 2013 | – | – | – |
| 2014 | 24593 (867) | 1734 (867) | 625 (17, 2) |
| 2015 | 24702 (870) | 1740 (870) | 550 (16, 2) |
| 2016 | 57769 (872) | 1744 (872) | 550 (16, 2) |
| 2017 | 57394 (874) | 1748 (874) | 550 (16, 2) |
| 2018 | 57979 (884) | 1768 (884) | 550 (16, 2) |
| 2019 | 58359 (888) | 1776 (888) | 552 (17, 2) |
| 2020 | 36603 (568) | 1136 (568) | 525 (16, 2) |
| 2021 | 58911 (887) | 1774 (887) | 550 (16, 2) |
| 2022 | 58173 (896) | 1792 (896) | 550 (16, 2) |
| 2023 | 59934 (910) | 1820 (910) | 575 (16, 2) |
| 2024 | 61329 (919) | 1838 (919) | 576 (17, 2) |
| 2025 | 63329 (934) | 1868 (934) | 575 (17, 2) |
| 2026 | 62163 (902) | 1804 (902) | 525 (15, 2) |

**Coaches: none.** No coach table or model exists (`cfb_*` tables with 'coach' in the name: none), and no `/coaches` response is in the CFBD cache. Cached endpoints (all 2014-2026 unless noted): `drives`, `games-players`, `games-teams`, `games` (2013-2026), `info` (no year), `lines`, `player-portal`, `player-returning`, `plays`, `rankings`, `ratings-elo`, `recruiting-players`, `recruiting-teams`, `roster`, `talent`, `teams-fbs`, `teams` (no year), `venues` (no year).

## 7. Venues: coordinates and elevation

`CFBVenue` has latitude, longitude, elevation, timezone, dome and grass. Columns: completed games, with a venue row, with latitude/longitude, with elevation, with a timezone.

| Season | Completed games | With venue | With lat/lon | With elevation | With timezone |
|---|---|---|---|---|---|
| 2005 | – | – | – | – | – |
| 2006 | – | – | – | – | – |
| 2007 | – | – | – | – | – |
| 2008 | – | – | – | – | – |
| 2009 | – | – | – | – | – |
| 2010 | – | – | – | – | – |
| 2011 | – | – | – | – | – |
| 2012 | – | – | – | – | – |
| 2013 | – | – | – | – | – |
| 2014 | 868 | 868 | 867 | 868 | 866 |
| 2015 | 870 | 870 | 870 | 870 | 869 |
| 2016 | 873 | 873 | 873 | 873 | 872 |
| 2017 | 874 | 874 | 874 | 874 | 873 |
| 2018 | 884 | 884 | 884 | 884 | 883 |
| 2019 | 888 | 888 | 888 | 887 | 886 |
| 2020 | 570 | 570 | 570 | 570 | 570 |
| 2021 | 887 | 887 | 887 | 880 | 879 |
| 2022 | 896 | 896 | 896 | 892 | 891 |
| 2023 | 910 | 910 | 910 | 906 | 906 |
| 2024 | 919 | 919 | 919 | 916 | 915 |
| 2025 | 934 | 934 | 932 | 929 | 929 |
| 2026 | 902 | 902 | 902 | 902 | 902 |

Venue table: 856 venues; 806 with coordinates, 379 with elevation, 364 with a timezone, 853 with a dome flag. Elevation is 'as CFBD reports it'. It is present for under half of all venue rows, but the venues that host games carry it: 99% or more of completed games each season have a venue with coordinates and with elevation (99.2% to 100% by season).

## 8. Stored ratings

`CFBTeamRating`: 2026: 476 rows. Backtest ratings are computed in memory; only 2026 ratings are stored (model `l1-v0`, two as-of dates: 2026-12-08 and 2026-12-15, 238 teams each).

