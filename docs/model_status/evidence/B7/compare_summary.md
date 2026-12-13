# NBA Landscape lines: drift-free definitions compared (Task 5b, read-only)

2026-11-27. Data: 5a prod pulls (`prodapi/`, regular-season final ratings, nets rounded to 0.1 as the API
serves them) and the playoff outcomes derived from playoff series (`playoff_series.json`; 16 playoff teams
per season, play-in losers excluded). 22 seasons, 2005–2026: 22 champions, 88 conference finalists
(champion, runner-up and the two conference-finals losers), 352 playoff teams, 660 team-seasons.

Methods: a team is above a line when its metric is at or under the cutoff.
- **Gap to #1** = best net − team net.
- **Gap to top-3 avg** = mean of the top-3 nets − team net.
- **Rank** = rank by adj net.

None of these move when a whole season's ratings shift by the same amount. Gap cutoffs are on the 0.1
grid, rounded up (as NCAA `landscape_lines.py` does); rank cutoffs are whole numbers. Lines are fit on all
22 seasons unless the column says otherwise. "Today" is the number of 2026-27 teams above the full-fit
cutoff. Script: `compare_methods.py` → `compare_methods.csv` (every row, including the team lists, LOYO
misses, who sits below each floor, and how each era's fit does on the other era); this table is built by
`compare_summary.py`.

| Method | Line | Cutoff | Champions above | Conf finalists above | Playoff teams above (below) | Teams above / season, median (min–max) | Share of teams above: CF / playoffs | LOYO (champion) | Era fit 2005–15 / 2016–26 | 2026-27 today |
|---|---|---|---|---|---|---|---|---|---|---|
| Gap to #1 | Champion (all 22) | ≤ 5.6 pts | 22/22 | 66/88 | 170/352 (182) | 7 (2–14) | 38% / 97% | 21/22 (miss 2016 CLE (gap1 5.6 > 4.7)) | 3.7 / 5.6 | 11 |
| Gap to #1 | Contender 75% | ≤ 5.6 pts | 22/22 | 66/88 | 170/352 (182) | 7 (2–14) | 38% / 97% |  | 4.4 / 6.5 | 11 |
| Gap to #1 | Contender 80% | ≤ 6.3 pts | 22/22 | 72/88 | 202/352 (150) | 9.5 (3–18) | 34% / 96% |  | 4.8 / 7.0 | 12 |
| Gap to #1 | Contender 85% | ≤ 6.5 pts | 22/22 | 75/88 | 217/352 (135) | 11 (3–21) | 33% / 96% |  | 5.9 / 7.2 | 12 |
| Gap to #1 | Contender 90% | ≤ 7.1 pts | 22/22 | 80/88 | 240/352 (112) | 12 (5–21) | 32% / 94% |  | 6.1 / 7.9 | 15 |
| Gap to #1 | Floor | ≤ 7.9 pts | 22/22 | 84/88 | 272/352 (80) | 14 (6–23) | 28% / 91% |  |  | 18 |
| Gap to #1 | Playoff-caliber | ≤ 8.0 pts | 22/22 | 84/88 | 273/352 (79) | 14 (6–23) | 28% / 91% |  |  | 18 |
| Gap to top-3 avg | Champion (all 22) | ≤ 4.1 pts | 22/22 | 66/88 | 157/352 (195) | 6 (3–13) | 42% / 99% | 21/22 (miss 2016 CLE (gap3 4.07 > 2.9)) | 2.8 / 4.1 | 9 |
| Gap to top-3 avg | Contender 75% | ≤ 4.1 pts | 22/22 | 66/88 | 157/352 (195) | 6 (3–13) | 42% / 99% |  | 3.2 / 4.8 | 9 |
| Gap to top-3 avg | Contender 80% | ≤ 4.6 pts | 22/22 | 73/88 | 183/352 (169) | 8 (3–13) | 39% / 98% |  | 3.6 / 5.3 | 10 |
| Gap to top-3 avg | Contender 85% | ≤ 4.8 pts | 22/22 | 75/88 | 191/352 (161) | 8.5 (4–14) | 38% / 97% |  | 4.2 / 5.5 | 10 |
| Gap to top-3 avg | Contender 90% | ≤ 5.5 pts | 22/22 | 82/88 | 233/352 (119) | 12 (6–18) | 34% / 96% |  | 4.5 / 5.6 | 11 |
| Gap to top-3 avg | Floor | ≤ 5.8 pts | 22/22 | 85/88 | 249/352 (103) | 13 (7–21) | 32% / 95% |  |  | 12 |
| Gap to top-3 avg | Playoff-caliber | ≤ 6.9 pts | 22/22 | 86/88 | 285/352 (67) | 14.5 (9–22) | 28% / 91% |  |  | 15 |
| Rank | Champion (all 22) | top 7 | 22/22 | 69/88 | 154/352 (198) | 7 (7–7) | 45% / 100% | 22/22 | 7 / 7 | 7 |
| Rank | Contender 75% | top 7 | 22/22 | 69/88 | 154/352 (198) | 7 (7–7) | 45% / 100% |  | 7 / 8 | 7 |
| Rank | Contender 80% | top 8 | 22/22 | 74/88 | 176/352 (176) | 8 (8–8) | 42% / 100% |  | 7 / 10 | 8 |
| Rank | Contender 85% | top 9 | 22/22 | 77/88 | 196/352 (156) | 9 (9–9) | 39% / 99% |  | 8 / 12 | 9 |
| Rank | Contender 90% | top 10 | 22/22 | 81/88 | 215/352 (137) | 10 (10–10) | 37% / 98% |  | 8 / 13 | 10 |
| Rank | Floor | top 13 | 22/22 | 84/88 | 270/352 (82) | 13 (13–13) | 29% / 94% |  |  | 13 |
| Rank | Playoff-caliber | top 15 | 22/22 | 86/88 | 302/352 (50) | 15 (15–15) | 26% / 92% |  |  | 15 |

Rules behind each line:
- **Champion:** the smallest cutoff with all 22 champions above it.
  - Gap methods: 2016 CLE sets the cutoff (net +6.2, #5, 5.6 behind #1, 4.07 behind the top-3 avg). When
    2016 is held out, the fit on the other 21 drops to 4.7 / 2.9 and misses CLE.
  - Rank: two champions were #7 (2011 DAL, 2023 DEN), so holding either one out leaves the cutoff at 7.
- **Contender X%:** the smallest cutoff with at least X% of the 88 conference finalists above (66 / 71 /
  75 / 80). For gap to #1 and rank, the 75% cutoff equals the Champion cutoff.
- **Floor:** the tightest cutoff with 0 champions and at most 4 conference finalists (5%) below.
  - Gap to #1 (≤ 7.9): 2017 CLE (runner-up, 8.5), 2017 BOS (CF, 8.6), 2025 NYK (CF, 9.0), 2025 IND (runner-up, 9.5).
  - Gap to top-3 avg (≤ 5.8): 2018 CLE (runner-up, 6.6), 2025 NYK (CF, 6.93), 2025 IND (runner-up, 7.43).
  - Rank (top 13): 2018 CLE #15 (runner-up), 2023 LAL #18 (CF), 2023 MIA #20 (runner-up), 2024 IND #14 (CF).
- **Playoff-caliber:** the loosest cutoff where at least 90% of the teams above made the playoffs (play-in
  losers count as missing). For all three methods the share stays at or above 90% at every tighter cutoff.
  - Rank: top 15 gives 91.5%; top 16 would fall below 90%.
  - Gap to #1: ≤ 8.0, 90.7%.
  - Gap to top-3 avg: ≤ 6.9, 91.1%.
- **Era fit:** the same rule fit on 2005–15 only and on 2016–26 only, 11 seasons each. Both gap methods
  need a looser cutoff in 2016–26:
  - Champion: 3.7 → 5.6 (gap to #1) and 2.8 → 4.1 (gap to top-3 avg).
  - Fit on 2005–15 and applied to 2016–26: catches 9/11 champions under either gap method.
  - Rank fits top 7 for champions in both eras. Its Contender cutoffs differ by 1–5 places (e.g. 90%: top 8 vs top 13).

2026-27 today (prod, 2026-11-27, ~19 games in) under the full-fit cutoffs:
- Gap to #1 (#1 MIN +6.8):
  - Champion / Contender 75% ≤ 5.6: 11 teams, MIN, HOU, SAS, POR, BOS, DET, MEM, LAL, NYK, OKC, DAL.
  - Floor ≤ 7.9 and playoff-caliber ≤ 8.0: 18 teams (the 11 + GSW, DEN, PHI, ATL, CLE, MIA, PHX).
- Gap to top-3 avg (top-3 avg +6.6):
  - Champion / Contender 75% ≤ 4.1: 9 teams, MIN through NYK.
  - Contender 90% ≤ 5.5: 11 teams.
  - Floor ≤ 5.8: 12 teams (+ GSW).
  - Playoff-caliber ≤ 6.9: 15 teams (+ DEN, PHI, ATL).
- Rank: always exactly the top N (Champion 7: MIN … MEM; Floor 13: through DEN; Playoff-caliber 15: through ATL).
- Full team lists for every line are in `compare_methods.csv` (`teams_above_2027`).
