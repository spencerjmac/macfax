# S3 (1) and (3b): next-season lineup prediction, MPR vs EvanMiya and player FFI

Run 2026-12-15T01:51:48+00:00 at c104d22, local DB, read-only session. Season S ratings predict season S+1 lineup segments: 5 v 5 intervals rebuilt from stints by the RAPM dataset builder (D-I v D-I games; segments of at least one possession). Target: home margin per 100 possessions, weighted by possessions. Each forecaster is fitted by weighted least squares on even game ids and scored on odd, then the reverse: margin per 100 = k × (home five's ratings − away five's) + c × (difference in players without a rating) + h × home court. Players a forecaster set does not cover carry the fitted c, identical across the forecasters of a set, so all of them are scored on the same players and segments. Loss: possession-weighted squared error per 100 possessions. SEs cluster by game; pooled season-block SEs cluster by target season.

- **MPR**: the current code (`run_bpr_season`, truthful targets, centred, write-time caps and box fallbacks) run on the local DB with its writes captured in memory. It reads earlier seasons' stored values as the local DB holds them, which differ from prod (see notes).
- **MPR box prior** is trained on EvanMiya ratings of earlier seasons (demeaned per season), so MPR and EvanMiya are not independent; MPR–EvanMiya r ≈ 0.94 on matched players (2025).
- **EvanMiya**: adjusted BPR from the committed leaderboard dump, matched to our players with the box training matcher's rule. 2023 lacks ranks 1001–2000; those players fall outside set A that year.
- **Player FFI**: factor RAPM as `compute_player_ffi` runs it (target season, λ by CV); `wz` is the weighted z the 0–100 index is built from; the 4-margin row lets the fit choose the factor weights.
- Torvik player data (PRPG!, BPM, any WAR): not used. One request to `getadvstats.php?year=2025&csv=1` on 2026-12-15 returned HTTP 405 with a CloudFront captcha challenge (S0 had already found Torvik's pages behind a browser check). It was not retried or worked around, and Torvik publishes no player bulk file next to the team bundles. So there is no Torvik PRPG/BPM lineup comparison and no Torvik WAR closure; whether Torvik's player table carries a WAR column was not checked.

Set A covers players with MPR, box prior and EvanMiya; set B players with MPR and a player FFI (at least 100 stint possessions each way).

## Target lineups

| Target season | Team-games with substitutions in the stints | Segments | Games | Set A players / share of on-court possessions | Set B players / share |
|---|---|---|---|---|---|
| 2022 | 0% | 9625 | 4648 | 2358 / 66% | 2490 / 67% |
| 2023 | 0% | 10206 | 4927 | 2561 / 62% | 2712 / 62% |
| 2024 | 0% | 11003 | 5314 | 1765 / 41% | 2745 / 62% |
| 2025 | 27% | 42230 | 5588 | 2725 / 60% | 2838 / 60% |
| 2026 | 100% | 127141 | 5599 | 2974 / 53% | 3344 / 57% |

Through 2024 the stints hold starters only (ESPN served no substitutions), so a 2022–2024 "segment" is the two starting fives over a whole half. 2025 is mixed; 2026 has full lineups.

## MPR vs EvanMiya (set A)

| Target | Forecaster | wRMSE /100 | MSE removed vs null | Δ MSE vs MPR (SE) | k (folds) |
|---|---|---|---|---|---|
| 2022 | Null (home court + newcomer count) | 30.16 | 0.00% | +77.38 (5.47) | — |
| 2022 | MPR (current model) | 28.85 | 8.51% | — | 1.31; 1.46 |
| 2022 | MPR box prior only | 28.99 | 7.61% | +8.15 (1.99) | 1.72; 1.78 |
| 2022 | EvanMiya BPR | 28.73 | 9.28% | -7.00 (1.76) | 1.26; 1.32 |
| 2023 | Null (home court + newcomer count) | 30.09 | 0.00% | +79.07 (5.21) | — |
| 2023 | MPR (current model) | 28.75 | 8.73% | — | 1.34; 1.41 |
| 2023 | MPR box prior only | 28.88 | 7.86% | +7.93 (1.80) | 1.74; 1.73 |
| 2023 | EvanMiya BPR | 28.75 | 8.70% | +0.29 (1.68) | 1.25; 1.27 |
| 2024 | Null (home court + newcomer count) | 30.08 | 0.00% | +83.06 (5.21) | — |
| 2024 | MPR (current model) | 28.67 | 9.18% | — | 1.39; 1.48 |
| 2024 | MPR box prior only | 28.76 | 8.63% | +4.95 (1.48) | 1.75; 1.85 |
| 2024 | EvanMiya BPR | 28.64 | 9.39% | -1.89 (1.37) | 1.27; 1.35 |
| 2025 | Null (home court + newcomer count) | 48.27 | 0.00% | +90.86 (5.72) | — |
| 2025 | MPR (current model) | 47.32 | 3.90% | — | 1.41; 1.30 |
| 2025 | MPR box prior only | 47.38 | 3.66% | +5.60 (1.52) | 1.65; 1.55 |
| 2025 | EvanMiya BPR | 47.29 | 4.00% | -2.39 (1.62) | 1.32; 1.26 |
| 2026 | Null (home court + newcomer count) | 79.74 | 0.00% | +96.85 (6.47) | — |
| 2026 | MPR (current model) | 79.13 | 1.52% | — | 1.55; 1.54 |
| 2026 | MPR box prior only | 79.15 | 1.49% | +2.19 (1.74) | 1.95; 1.89 |
| 2026 | EvanMiya BPR | 79.12 | 1.57% | -3.01 (1.81) | 1.58; 1.52 |

Pooled over target seasons (negative: the forecaster beats MPR):

| Scope | Forecaster | Δ MSE vs MPR | game SE | season-block SE | seasons better than MPR |
|---|---|---|---|---|---|
| 2022–2026 | EvanMiya BPR | -2.73 | 0.74 | 1.13 | 4/5 |
| 2022–2026 | MPR box prior only | +5.72 | 0.76 | 1.05 | 0/5 |
| 2022–2026 | Null (home court + newcomer count) | +85.57 | 2.52 | 3.59 | 0/5 |
| 2025–2026 (substitution seasons) | EvanMiya BPR | -2.69 | 1.21 | 0.31 | 2/2 |
| 2025–2026 (substitution seasons) | MPR box prior only | +3.96 | 1.15 | 1.70 | 0/2 |
| 2025–2026 (substitution seasons) | Null (home court + newcomer count) | +93.73 | 4.30 | 2.99 | 0/2 |

## MPR vs player FFI (set B)

| Target | Forecaster | wRMSE /100 | MSE removed vs null | Δ MSE vs MPR (SE) | k (folds) |
|---|---|---|---|---|---|
| 2022 | Null (home court + newcomer count) | 30.17 | 0.00% | +77.82 (5.43) | — |
| 2022 | MPR (current model) | 28.85 | 8.55% | — | 1.30; 1.40 |
| 2022 | Player FFI (index z) | 29.39 | 5.09% | +31.46 (2.94) | 2.83; 3.22 |
| 2022 | Player FFI, 4 factor margins (fitted weights) | 29.37 | 5.21% | +30.36 (2.96) | 1.69, 2.26, 0.87, 0.24; 1.99, 2.24, 0.96, 0.44 |
| 2023 | Null (home court + newcomer count) | 30.19 | 0.00% | +83.41 (5.32) | — |
| 2023 | MPR (current model) | 28.78 | 9.15% | — | 1.38; 1.37 |
| 2023 | Player FFI (index z) | 29.18 | 6.58% | +23.42 (2.69) | 3.72; 4.01 |
| 2023 | Player FFI, 4 factor margins (fitted weights) | 29.19 | 6.52% | +23.95 (2.80) | 2.33, 2.13, 0.98, 0.21; 2.99, 1.96, 0.99, -0.32 |
| 2024 | Null (home court + newcomer count) | 30.22 | 0.00% | +95.90 (5.65) | — |
| 2024 | MPR (current model) | 28.59 | 10.50% | — | 1.38; 1.46 |
| 2024 | Player FFI (index z) | 29.21 | 6.57% | +35.90 (2.68) | 3.42; 3.62 |
| 2024 | Player FFI, 4 factor margins (fitted weights) | 29.21 | 6.58% | +35.76 (2.71) | 2.06, 1.91, 0.89, 0.59; 2.43, 1.77, 0.88, 0.42 |
| 2025 | Null (home court + newcomer count) | 48.37 | 0.00% | +97.26 (6.09) | — |
| 2025 | MPR (current model) | 47.35 | 4.16% | — | 1.43; 1.35 |
| 2025 | Player FFI (index z) | 47.69 | 2.77% | +32.37 (3.08) | 4.47; 4.03 |
| 2025 | Player FFI, 4 factor margins (fitted weights) | 47.70 | 2.73% | +33.45 (3.12) | 2.84, 2.79, 0.96, 0.27; 2.54, 1.78, 1.17, 0.29 |
| 2026 | Null (home court + newcomer count) | 79.79 | 0.00% | +107.33 (6.94) | — |
| 2026 | MPR (current model) | 79.12 | 1.69% | — | 1.51; 1.52 |
| 2026 | Player FFI (index z) | 79.40 | 1.00% | +43.93 (3.78) | 4.76; 4.72 |
| 2026 | Player FFI, 4 factor margins (fitted weights) | 79.39 | 1.00% | +43.50 (3.80) | 3.41, 1.85, 0.97, 0.50; 3.11, 2.00, 1.06, 0.78 |

Pooled over target seasons (negative: the forecaster beats MPR):

| Scope | Forecaster | Δ MSE vs MPR | game SE | season-block SE | seasons better than MPR |
|---|---|---|---|---|---|
| 2022–2026 | Player FFI (index z) | +33.46 | 1.37 | 3.25 | 0/5 |
| 2022–2026 | Player FFI, 4 factor margins (fitted weights) | +33.47 | 1.39 | 3.13 | 0/5 |
| 2022–2026 | Null (home court + newcomer count) | +92.62 | 2.65 | 5.05 | 0/5 |
| 2025–2026 (substitution seasons) | Player FFI (index z) | +37.91 | 2.42 | 5.77 | 0/2 |
| 2025–2026 (substitution seasons) | Player FFI, 4 factor margins (fitted weights) | +38.27 | 2.44 | 5.02 | 0/2 |
| 2025–2026 (substitution seasons) | Null (home court + newcomer count) | +102.08 | 4.60 | 5.03 | 0/2 |

