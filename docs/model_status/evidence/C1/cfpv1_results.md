# CFP-V1: L1 v1 vs L1 v0 for the 2026-27 CFP

Branch `cfb/cfp-v1`, 2026-12-18. Local only; no prod; stored `l1-v0` rows untouched.

## Answer

- **Champion: Georgia under both.** Every first-round pick is the same (Indiana at BYU, Tennessee, Texas, Miami).
- **Two picks differ, both from one flip.** Rose Bowl: v0 Wake Forest by 0.4 (a coin flip), v1 Texas by 3.1. That changes semifinal 1 from Georgia v Wake Forest to Georgia v Texas. Georgia still wins it (v1 29-20, v0 33-25) and the final is Georgia v Notre Dame under both (v1 30-24, v0 29-25).
- **Since a pick differs, the v1 slides were rendered** to `~/macfax-runs/cfb-v1/` (`bracket_slide1.png`, `first_round_slide1..5.png`; same approved design and renderer, projected scores and winner only). Caption label: "MacFax CFB v1: margin-based; full model launches 2027." (`caption.txt`).
- Top 25: ranks 1-3 identical (Georgia, Notre Dame, Ohio State); rank correlation over the 138 FBS teams 0.990, mean absolute rank change 3.8. Largest CFP movers: Tennessee 11 → 8, Indiana 8 → 12, Wake Forest 5 → 7, Miami 4 → 6, Texas 6 → 5.

## What was run

1. **Games refreshed.** The local DB had 902 completed 2026 games (to 12-12); three bowl games had finished since (Tulsa, North Texas, Fresno State). `cfb_ingest_games --from 2026 --to 2026 --refresh --skip-elo-weekly` (5 CFBD requests, `ingest.log`) → 905 games, latest 2026-12-16 Eastern. The CFP first round (12-18/19) is not played yet.
2. **v1 ratings** (`evidence/C1/cfpv1/rate_l1v1.py`): the CR-2a harness head (baseline chain from 2005 for the lags, HFA prior and FCS priors) with the L1-V1 constants as pre-registered: k 4, f 0, κ 1.0, λ_fcs 2, MC weights [0.7, 0, 0.1, 0.2], new-coach shrink 0.9, γ 1.5 on within-season z of the 4-class recruiting mean, uncapped, HFA held at last season's final free HFA (3.53), FCS level held. The solve is the harness's own at the season's last cut (905 of 905 games). Written as model `l1-v1`, as of 2026-12-18, separate from `l1-v0`. The κ 0.9 re-tune from L1-V1 (held-out gain 0.006 ± 0.0095, noise) is not used.
3. **v0 comparison rows:** v0 recomputed on the same 905 games as model `l1-v0-cfpv1` (`cfb_rate_l1`, constants unchanged). The stored `l1-v0` as-of 12-15 rows (902 games) are not used or changed. Check: the same command at as-of 12-14 (902 games) reproduces the stored `l1-v0` 12-15 rows exactly (max |Δ| 0.0, 238 teams).
4. **Bracket projection:** `cfb_cfp_project` with the same config (`cfb/data/cfp/2026.json`, seeds from ESPN curated rank, unchanged) and rules: campus home field in round 1 (stored HFA of each model's rating row: v0 3.58, v1 3.53), neutral after, picks by projected margin, scores = points-model total split around the margin, no probabilities anywhere. The points model is the v0 one (λ 3, λ_fcs 2) for both, so projected totals are identical and only the margin differs. Code change: `cfb_cfp_project` takes `--label` and `--tag` (defaults unchanged, so v0 output is as before except the JSON note no longer says "failed the v0 bar").
5. **Checks:** v1 eval predictions for the 11,275 games shared with the L1-V1 run reproduce CR-3b's `pred_base` (max 3.6e-06); the harness's replication and equivalence asserts pass (2.0e-06, 1.8e-12); no game after the as-of is in the fit; the render's own self-checks pass (fonts, images, no overflow, no banned words: percent, probability, odds, chance).

Ratings as of 2026-12-18 (v0: model l1-v0-cfpv1; v1: model l1-v1); FBS teams 138. Campus HFA: v0 3.58, v1 3.53. Margins and scores only.

Rating spread (SD over FBS): v0 11.21, v1 12.53. Rank correlation over 138 FBS teams 0.990; mean |rank change| 3.8.

## Top 25 (by rank, either model)

| v0 rank | Team | v0 rating | v1 rank | v1 rating | rank Δ (v0 − v1) | CFP seed |
|---|---|---|---|---|---|---|
| 1 | Georgia | +29.1 | 1 | +32.9 | +0 | 1 |
| 2 | Notre Dame | +25.7 | 2 | +27.4 | +0 | 3 |
| 3 | Ohio State | +22.3 | 3 | +25.8 | +0 |  |
| 7 | Alabama | +20.1 | 4 | +24.4 | +3 |  |
| 6 | Texas | +20.6 | 5 | +23.9 | +1 | 5 |
| 4 | Miami | +21.9 | 6 | +22.7 | -2 | 7 |
| 5 | Wake Forest | +21.0 | 7 | +20.9 | -2 | 4 |
| 11 | Tennessee | +17.6 | 8 | +20.9 | +3 | 6 |
| 10 | Oregon | +17.7 | 9 | +20.7 | +1 |  |
| 9 | Utah | +18.8 | 10 | +20.6 | -1 | 2 |
| 12 | LSU | +17.3 | 11 | +20.0 | +1 |  |
| 8 | Indiana | +19.2 | 12 | +20.0 | -4 | 9 |
| 13 | Iowa | +16.4 | 13 | +17.9 | +0 | 11 |
| 14 | Ole Miss | +15.4 | 14 | +17.8 | +0 |  |
| 15 | Texas Tech | +15.0 | 15 | +16.5 | +0 | 10 |
| 16 | USC | +14.2 | 16 | +16.4 | +0 |  |
| 17 | BYU | +14.2 | 17 | +14.9 | +0 | 8 |
| 18 | Louisville | +12.8 | 18 | +14.6 | +0 |  |
| 19 | Oklahoma | +11.8 | 19 | +14.6 | +0 |  |
| 22 | Florida | +10.8 | 20 | +13.0 | +2 |  |
| 23 | Missouri | +10.5 | 21 | +12.7 | +2 |  |
| 20 | Arizona | +11.7 | 22 | +12.6 | -2 |  |
| 24 | Auburn | +10.4 | 23 | +12.6 | +1 |  |
| 21 | Nebraska | +11.2 | 24 | +12.5 | -3 |  |
| 31 | Penn State | +9.5 | 25 | +12.0 | +6 |  |
| 25 | UCLA | +10.2 | 27 | +11.0 | -2 |  |

CFP field, seed order:

| Seed | Team | v0 rank | v0 rating | v1 rank | v1 rating | v1 − v0 rating |
|---|---|---|---|---|---|---|
| 1 | Georgia | 1 | +29.1 | 1 | +32.9 | +3.9 |
| 2 | Utah | 9 | +18.8 | 10 | +20.6 | +1.9 |
| 3 | Notre Dame | 2 | +25.7 | 2 | +27.4 | +1.7 |
| 4 | Wake Forest | 5 | +21.0 | 7 | +20.9 | -0.1 |
| 5 | Texas | 6 | +20.6 | 5 | +23.9 | +3.3 |
| 6 | Tennessee | 11 | +17.6 | 8 | +20.9 | +3.2 |
| 7 | Miami | 4 | +21.9 | 6 | +22.7 | +0.8 |
| 8 | BYU | 17 | +14.2 | 17 | +14.9 | +0.7 |
| 9 | Indiana | 8 | +19.2 | 12 | +20.0 | +0.8 |
| 10 | Texas Tech | 15 | +15.0 | 15 | +16.5 | +1.5 |
| 11 | Iowa | 13 | +16.4 | 13 | +17.9 | +1.5 |
| 12 | Boise State | 36 | +7.1 | 38 | +7.2 | +0.1 |

## First round (campus home field)

| Game | Site | v0 margin | v0 score | v0 pick | v1 margin | v1 score | v1 pick | Pick differs |
|---|---|---|---|---|---|---|---|---|
| (8) BYU v (9) Indiana | LaVell Edwards Stadium | Indiana by 1.4 (lean) | BYU 20, Indiana 22 | Indiana | Indiana by 1.6 (lean) | BYU 20, Indiana 22 | Indiana | no |
| (6) Tennessee v (11) Iowa | Neyland Stadium | Tennessee by 4.8 | Tennessee 21, Iowa 16 | Tennessee | Tennessee by 6.5 | Tennessee 22, Iowa 15 | Tennessee | no |
| (5) Texas v (12) Boise State | DKR-Texas Memorial Stadium | Texas by 17.1 | Texas 35, Boise State 18 | Texas | Texas by 20.3 | Texas 37, Boise State 16 | Texas | no |
| (7) Miami v (10) Texas Tech | Hard Rock Stadium | Miami by 10.5 | Miami 39, Texas Tech 28 | Miami | Miami by 9.7 | Miami 38, Texas Tech 29 | Miami | no |

Raw margins (home − away), v0 / v1: R1-1 -1.4 / -1.6; R1-2 +4.8 / +6.5; R1-3 +17.1 / +20.3; R1-4 +10.5 / +9.7

## Full MacFax bracket (picks by projected margin; completed games override; later rounds neutral)

| Slot | Round | v0 game | v0 margin | v0 pick | v1 game | v1 margin | v1 pick | Differs |
|---|---|---|---|---|---|---|---|---|
| R1-1 | first_round | BYU v Indiana | Indiana by 1.4 | Indiana | BYU v Indiana | Indiana by 1.6 | Indiana | no |
| R1-2 | first_round | Tennessee v Iowa | Tennessee by 4.8 | Tennessee | Tennessee v Iowa | Tennessee by 6.5 | Tennessee | no |
| R1-3 | first_round | Texas v Boise State | Texas by 17.1 | Texas | Texas v Boise State | Texas by 20.3 | Texas | no |
| R1-4 | first_round | Miami v Texas Tech | Miami by 10.5 | Miami | Miami v Texas Tech | Miami by 9.7 | Miami | no |
| QF-PEACH | quarterfinal | Georgia v Indiana | Georgia by 9.9 | Georgia | Georgia v Indiana | Georgia by 12.9 | Georgia | no |
| QF-ROSE | quarterfinal | Wake Forest v Texas | Wake Forest by 0.4 | Wake Forest | Wake Forest v Texas | Texas by 3.1 | Texas | YES |
| QF-FIESTA | quarterfinal | Utah v Miami | Miami by 3.1 | Miami | Utah v Miami | Miami by 2.1 | Miami | no |
| QF-COTTON | quarterfinal | Notre Dame v Tennessee | Notre Dame by 8.0 | Notre Dame | Notre Dame v Tennessee | Notre Dame by 6.5 | Notre Dame | no |
| SF-1 | semifinal | Georgia v Wake Forest | Georgia by 8.1 | Georgia | Georgia v Texas | Georgia by 9.0 | Georgia | YES |
| SF-2 | semifinal | Miami v Notre Dame | Notre Dame by 3.7 | Notre Dame | Miami v Notre Dame | Notre Dame by 4.7 | Notre Dame | no |
| FINAL | championship | Georgia v Notre Dame | Georgia by 3.4 | Georgia | Georgia v Notre Dame | Georgia by 5.6 | Georgia | no |

Champion: v0 **Georgia**, v1 **Georgia**.

v0 champion path (Georgia): QF-PEACH: Georgia v Indiana (29-19, Georgia advance); SF-1: Georgia v Wake Forest (33-25, Georgia advance); FINAL: Georgia v Notre Dame (29-25, Georgia advance)

v1 champion path (Georgia): QF-PEACH: Georgia v Indiana (31-18, Georgia advance); SF-1: Georgia v Texas (29-20, Georgia advance); FINAL: Georgia v Notre Dame (30-24, Georgia advance)

Differing slots: QF-ROSE, SF-1. First-round picks that differ: none.
Lean picks (margin under 3.0): v0 QF-ROSE, R1-1; v1 QF-FIESTA, R1-1.

Any pick or champion differs: **True**.

## Caveats

- **The flip is prior-driven and small.** Both models fit the same 905 games; the differences come from the preseason prior (MC + recruiting) and the held HFA/FCS rules. Rose Bowl is 0.4 under v0 and 3.1 under v1; the LEAN mark is under 3.0, so v1's Texas pick sits 0.1 above the line. Fiesta moves the other way (Miami by 3.1 under v0, 2.1 and so LEAN under v1), same pick.
- **v1 is not an independent test.** Its pieces were chosen on 2014-2025 (L1-V1 caveats); on 2026 to date v1 − v0 was −0.46 ± 0.12 MAE. Playoff games are 2026-only out-of-sample here: nothing yet scored.
- **Wider rating scale.** v1 ratings spread more (SD 12.5 vs 11.2; Georgia +32.9 vs +29.1), so v1 margins are larger for mismatches (Texas over Boise State by 20.3 vs 17.1) and smaller or equal for close games.
- Bracket config unchanged: semifinal bowls (Orange or Sugar) still unassigned; the final is a Las Vegas neutral game. Completed CFP games would override picks after each round; none are played.
- Local DB now holds two extra 2026 rating sets: `l1-v1` and `l1-v0-cfpv1` (as of 2026-12-18). The API only serves `l1-v0`; nothing was deployed.

Files: `bracket_v0.json`, `bracket_v1.json`, `matchups_first_round_v1.json`, `compare.json` (this dir `evidence/C1/cfpv1/`); scripts `rate_l1v1.py`, `compare.py`. Slides, logs and the full run in `~/macfax-runs/cfb-v1/`.
