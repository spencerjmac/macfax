# S2: matchup baselines, leave-one-champion-out, non-D-I records

2026-12-14, branch audit/scorecard, `manage.py scorecard_s2` at f99dcd4. Local DB read-only; no network.
Evidence: `evidence/N2/S2_matchup_*`, `evidence/N8/S2_loco_*` (same files in N9), `evidence/N1/S2_non_d1_*`.
Card statuses are unchanged; these are inputs for Spencer's rulings.

## (1) Matchup tool (N2)

Games: the 1b-3 walk-forward per-game records (`games_tuned.npz`, 3a5f082). The walk-forward model is the
matchup formula (`forecast_game_unrounded`; NCAA has no OLS scale). All three forecasters use the fold's
as-of HCA and σ. Pooled over the 12 counted seasons (2014–2020, 2022–2026):

| Forecaster | Margin MAE | Brier | Total MAE (bias) |
|---|---|---|---|
| Matchup (as-of ratings) | 9.221 | 0.1833 | 14.05 (−1.08) |
| Last season's final rating | 9.873 | 0.2018 | 15.08 (−2.41) |
| Home court only / constant total | 11.118 | 0.2300 | 15.20 (+0.54) |

- Against last season, the matchup tool's margin MAE is 0.648 lower (block SE 0.083). It is better in 11/12
  seasons on MAE and 12/12 on Brier. On totals it is 1.03 lower (block SE 0.23) and better in 12/12.
- The exception is 2020, where it loses on MAE by 0.18 (game SE 0.10).
- **November**: last season's rating beats the matchup tool (MAE 10.12 vs 10.89; Brier 0.167 vs 0.175).
  From December on the tool leads by 0.7–1.2 points. This matches the S1 finding that the early-season prior
  is the weak spot (Torvik's lead was 1.73 in November and about 0 from January).
- **Live context**: 215 scored prod forecasts for Dec 7–13 had MAE 9.44, total MAE 14.38 and Brier 0.1492
  (audit/n2-live 98b5f65). These are a different season and early-season games, so they are not comparable
  game for game.

## (2) Crystal Ball, Trapezoid, Landscape title line (N8, N9)

Seasons 2005–2026 without 2020 (21 champions; UConn 2011 and 2014 exempt). Thresholds are refit on the
other 18 non-exempt champions, then the held-out champion is checked. Two variants:

- **A (strict)**: each threshold is set at the weakest training champion.
- **B (slack kept)**: each shipped threshold moves by as much as A's threshold moves when that champion is
  left out.

These differ because several shipped thresholds are looser than today's weakest champion. Refit on all 19
champions vs shipped:

| Check | Shipped | Refit on all 19 |
|---|---|---|
| title favorite | top 22 | top 7 |
| elite AdjEM | z 1.76 | z 2.05 |
| FT % | z −0.50 | z −0.30 |
| win % | z 1.31 | z 1.43 |
| trapezoid Q | 0.97 | 0.98 |

The other checks are within 0.08 z or 3 ranks of their refit value. A therefore mixes the leave-one-out
effect with the slack, and B isolates the leave-one-out effect.

The baselines flag the same number of teams as the rule in each season:

- top-N pre-tournament AdjEM;
- top-K offense and defense: the N teams with the best worse-of-the-two (offense rank, defense rank), ties by AdjEM;
- the literal "top-25 offense and top-25 defense" rule, which has its own count.

Recall and rates below are out of 19 non-exempt champions.

| Rule | Champions | Flagged per season | Title rate | Final Four rate |
|---|---|---|---|---|
| Crystal Ball, A | 11 | 2.10 | 0.250 | 0.545 |
| Crystal Ball, B | 12 | 2.38 | 0.240 | 0.500 |
| Crystal Ball, in-sample (shipped) | 19 | 2.71 | 0.333 | 0.561 |
| Top-N AdjEM at A / B / shipped N | 10 / 10 / 12 | same | 0.227 / 0.200 / 0.211 | 0.477 / 0.440 / 0.439 |
| Top-K off and def at A / B / shipped N | 7 / 7 / 7 | same | 0.16 / 0.14 / 0.12 | 0.41 / 0.36 / 0.35 |
| Trapezoid, A | 18 | 5.71 | 0.150 | 0.342 |
| Trapezoid, B (= shipped) | 19 | 7.90 | 0.114 | 0.271 |
| Top-N AdjEM at Trapezoid A / B N | 17 / 19 | same | 0.142 / 0.114 | 0.325 / 0.283 |
| Landscape title line, A = B | 18 | 5.62 | 0.153 | 0.347 |
| Top-N AdjEM at Landscape N | 18 | same | 0.153 | 0.347 |
| Literal top-25 off and top-25 def | 14 | 7.52 | 0.089 | 0.272 |

**Crystal Ball.** Out of sample, it keeps 11–12 of 19 champions, against 10 for top-N AdjEM at the same N.
That is a 1–2 champion edge, and its title rate is 0.24–0.25 vs 0.20–0.23. The in-sample 19/19 is by
construction. The champions that fail when held out are 2007 Florida, 2013 Louisville, 2015 Duke,
2016 Villanova, 2017 UNC, 2021 Baylor and 2023 UConn. Each one alone sets the bar on 1–4 checks. 2006 Florida
fails only under A, because of the slack.

**Trapezoid.** Without slack it is one champion ahead of top-N AdjEM (18 vs 17). With the shipped Q it flags
7.9 teams per season, and top-N AdjEM at that N catches the same 19 champions with a higher Final Four rate.
2006 Florida alone sets Q (Q 0.985 without them, 0.98 with them).

**Landscape title line.** It flags exactly the teams top-N AdjEM flags: same champions, same title and Final
Four rates. The top-3-average reference and the 4.6 distance add no selection beyond an AdjEM
rank cut. 2015 Duke alone sets the 4.6; without them the line is 4.3 and they fall outside.

**Literal "top-25 offense and top-25 defense".** It flags 7.5 teams per season and catches 14 of 19
champions. It loses to every other rule at its own N.

## (3) Non-D-I games and overall records (N1)

| Seasons | Our non-D-I games | Torvik W+L minus our D-I games |
|---|---|---|
| 2015–2019 | 150–202 per season | 0 (Torvik counts D-I only), except 2017: +16 |
| 2020–2025 | 106–268 per season | 331–529 per season |
| 2026 | 545 | 550 |

- From 2020 to 2025 we hold about a third to a half of the non-D-I games Torvik counts. In 2020, for example,
  Torvik's W+L exceeds our D-I games for 234 teams.
- Stored `games_played` equals our DB counts exactly in every season, so the displayed overall records are
  short by those games.
- 2017's +16 is 16 teams with one extra game each, most likely about 8 D-I v D-I games missing from our DB.
  This was not chased further.
- 2026 is nearly complete.

Pages showing the overall (all-opponent) record:

- rankings table;
- team header and Overview "Record";
- Overview "Projected record";
- matchup cards and the matchup social slide;
- Crystal Ball row record, Win % check and WAB bar (both use games_played);
- Trapezoid and Landscape tooltips;
- Cinderella;
- Bracket and VisualBracket;
- Power 30 API `record`/`overall_record`.

The Résumé tab, quadrants and Power 30 `di_record` are D-I only and unaffected. The full table is in the
evidence file.

## Caveats

- The leave-one-champion-out runs use today's stored Selection Sunday rows, not as-of rows. 2026 data may
  move with later recomputes.
- B's shift is only as good as the assumption that the shipped slack was deliberate. A is the honest
  refit-from-scratch number.
- The baselines use the same per-season N as the rule they test, so they inherit its count. The literal
  top-25/top-25 rule uses its own count.
- Torvik counts come from cached S1 bundles. Their Last-Modified date is 2026-12-01, so the files may have
  been rebuilt after the season. Only aggregate sums are committed.
