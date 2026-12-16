# CR-0: every earlier CFB run, with commit and numbers

Sources: `~/macfax-runs/cfb-v0/` (outside the repo; the reports were copied to `evidence/C1/` and `C2/` by MS-2b), `docs/model_status/C1.md, C2.md, C6.md`, `MS-1_findings.md`, and a re-run of the V0-2 harness here (`cr0/cr0_reconcile.py`, 0 network requests, `cr0_reconcile.json`). Times are local (UTC−7). Commits: `1820980` games layer (2026-12-08 15:30), `aa4f90e` L1 v0 with final constants (2026-12-08 15:59), `d6a513b` CFP projections (21:22), `5d93001` ratings page (21:53), `86144e5` MS-2c with C6 evidence (2026-12-12).

## 1. Runs

| # | Run | When | Code | Result |
|---|---|---|---|---|
| V0-2 A. narrow grid | LOYO backtest on the 12-fold design | 2026-12-08 15:45 (71 s) | working tree before `aa4f90e`; `backtest.log`; grid λ [1.0, 2.0, 4.0, 8.0, 16.0], κ [0.4, 0.55, 0.7, 0.85], cap [17.0, 21.0, 24.0, 28.0, 35.0, 100.0], λ_fcs [0.5, 2.0, 8.0] | LOYO pooled MAE 12.850 vs Elo 13.012 (-0.162 ± 0.058); Brier 0.1846 vs 0.1862; MAE wins 9/11, Brier wins 9/11; bar PASS; full-sample best {'cap': 100.0, 'lam': 2.0, 'kappa': 0.7, 'lam_fcs': 2.0} at 12.8218 |
| V0-2 B. κ-extended grid | LOYO backtest on the 12-fold design | 2026-12-08 15:46 (58 s) | working tree before `aa4f90e`; `backtest_kappa_ext.log`; grid λ [1.0, 2.0, 3.0, 4.0], κ [0.7, 0.85, 0.95, 1.0], cap [17.0, 21.0, 24.0, 28.0, 35.0, 100.0], λ_fcs [0.5, 2.0, 8.0] | LOYO pooled MAE 12.869 vs Elo 13.012 (-0.142 ± 0.054); Brier 0.1853 vs 0.1862; MAE wins 9/11, Brier wins 7/11; bar FAIL; full-sample best {'cap': 100.0, 'lam': 3.0, 'kappa': 0.7, 'lam_fcs': 2.0} at 12.8190 |
| V0-2 C. widened grid | LOYO backtest on the 12-fold design | 2026-12-08 15:57 (121 s) | working tree, committed two minutes later as `aa4f90e` (its GRID is the committed one); `backtest_widened.log`; grid λ [1.0, 2.0, 3.0, 4.0, 8.0, 16.0], κ [0.4, 0.55, 0.7, 0.85, 0.95, 1.0], cap [17.0, 21.0, 24.0, 28.0, 35.0, 100.0], λ_fcs [0.5, 2.0, 8.0] | LOYO pooled MAE 12.869 vs Elo 13.012 (-0.142 ± 0.054); Brier 0.1853 vs 0.1862; MAE wins 9/11, Brier wins 7/11; bar FAIL; full-sample best {'cap': 100.0, 'lam': 3.0, 'kappa': 0.7, 'lam_fcs': 2.0} at 12.8190 |
| Refit | Full-sample best of run C = committed `L1_V0` | 2026-12-08 15:57-15:59 | `aa4f90e` `l1.py:38-42` | cap 100, λ 3, κ 0.7, λ_fcs 2; pooled MAE **12.819** over the 11 counted seasons (the same data the constants were chosen on) |
| Rate 2026 | `cfb_rate_l1` as of 2026-12-08 with the narrow run's proposed constants, then the final ones | 2026-12-08 15:47, 15:59 | `aa4f90e` | `l1-v0-proposed`: HFA 3.48, FCS level −34.3, Georgia +30.8; `l1-v0`: HFA 3.58, FCS −34.2, Georgia +29.1 (`rate_2026.log`, `rate_2026_final.log`). V0-6 (prod deploy, 2026-12-09) shows the same as-of 2026-12-08 ratings (`v0-6/rate.log`); V0-7 refreshed as of 2026-12-15, run 2026-12-14 (902 games, 238 teams, HFA 3.58, `v0-7/local_rate.log`) |
| V0-3 | 2026 CFP projection | 2026-12-08 21:22 | `d6a513b` | Projection only, no accuracy figure (`v0-3/report.md`) |
| C1 / C2 / C6 evidence | MS-1 verification and registry cards; C6-check (projected total on the V0-2 folds) | 2026-12-12 | `14583da`, `c962d12`, `86144e5` | C1: 12.87 vs 13.01, 9/11; C2: Failed (Brier 7/11, bar 8); C6: total MAE 13.44 vs over/under 12.95 (+0.49 ± 0.07), bias −0.12, 2 of 11 seasons won, no pre-set bar |
| CR-0 | All-weeks as-of errors with `L1_V0` | 2026-12-15 | `57f3e5f` + this branch | `cr0_errors.md`: pooled 13.06 vs Elo 13.19, line 12.35 |

## 2. Reconciling 12.85, 12.87 and 12.819 (and −0.16 vs −0.142)

All of these are the same model scored on the same 3,413 pooled V0-2 eval games (FBS-v-FBS, week ≥ 10, conference title, postseason; 11 seasons, 2020 excluded). They differ in **how the constants were chosen**:

| Figure | What it is | Source | MAE | Model − Elo MAE |
|---|---|---|---|---|
| **12.85** | Narrow grid, constants picked per held-out season on the other 10 (LOYO) | run A, `C1/backtest_narrow_report.md`; registry value | 12.8497 | -0.162 ± 0.058 |
| **12.87** | Widened grid, same LOYO design | run C and run B (identical fold choices), `C1/backtest_widened_report.md`; C1 card | 12.8692 | -0.142 ± 0.054 |
| **12.822** | Narrow grid, best single constant over all 11 seasons (λ 2, κ 0.7, λ_fcs 2): in-sample | run A `proposed` | 12.8218 | – |
| **12.819** | Widened grid, best single constant over all 11 seasons = committed `L1_V0` (λ 3, κ 0.7, λ_fcs 2, cap 100): in-sample | run C `proposed`, `l1.py:38`; re-run here with `L1_V0` on every season: 12.8190 | 12.8190 | -0.193 ± 0.051 (against the in-fold-mapped Elo, 13.012) |

- **12.85 vs 12.87 is the grid, not an error.** Run A's grid stops at κ 0.85 and has no λ 3; its held-out picks (mostly λ 2, κ 0.7/0.85) score 12.8497. Run C adds κ 0.95/1.0 and λ 3; the fold picks move to cap 35 / κ 1.0 in four seasons and λ 3 / κ 0.7 in the rest, and the held-out MAE is 12.8692 (+0.020). Run B's grid (λ ≤ 4, κ ≥ 0.7) gives the same 12.8692 because it picks the same folds as C. The registry's 12.85 / −0.16 ± 0.06 is run A; the C1 card's 12.87 / −0.142 ± 0.054 is run C. MS-1 finding 14 already says this.
- **12.819 is not a held-out number.** It is the single committed constant evaluated on the games it was chosen on. The comment at `l1.py:38-41` quotes 12.819 as the refit and 12.87 as the LOYO figure; both are right and they measure different things. The honest claim vs Elo is held-out: −0.142 ± 0.054 (run C) or −0.162 ± 0.058 (run A). In-sample with the committed constants: −0.193 ± 0.051.
- **The reproduction is exact.** Re-running the harness's chain with each run's per-fold constants reproduces its stored `model_pred` with max |difference| 0.0e+00 (A. narrow grid), 0.0e+00 (B. κ-extended grid), 0.0e+00 (C. widened grid); pooled MAEs 12.8497, 12.8692, 12.8692.
- With 2020 added (run C): 12.84 held-out; 2020 alone 12.54 vs Elo 12.93.
- **The objective is flat.** The 8 best grid points of run C (pooled MAE over the 11 seasons): λ 3 κ 0.7 λ_fcs 2 cap 100 = 12.8190; λ 2 κ 1 λ_fcs 2 cap 35 = 12.8192; λ 2 κ 1 λ_fcs 8 cap 35 = 12.8209; λ 2 κ 0.7 λ_fcs 2 cap 100 = 12.8218; λ 2 κ 0.95 λ_fcs 2 cap 35 = 12.8219; λ 2 κ 0.85 λ_fcs 2 cap 100 = 12.8224; λ 3 κ 0.85 λ_fcs 2 cap 100 = 12.8226; λ 2 κ 0.95 λ_fcs 8 cap 35 = 12.8240. The spread is 0.0051 MAE, a tenth of one standard error of the Elo comparison. The committed point (first) beats the second by 0.0003.

### Fold constants chosen (held-out season: cap/λ/κ/λ_fcs)

| Season | A narrow | B κ-extended | C widened |
|---|---|---|---|
| 2014 | 100/2/0.7/0.5 | 35/2/1/2 | 35/2/1/2 |
| 2015 | 100/2/0.85/2 | 100/3/0.7/2 | 100/3/0.7/2 |
| 2016 | 100/2/0.85/2 | 100/2/0.85/2 | 100/2/0.85/2 |
| 2017 | 35/2/0.85/2 | 35/2/1/8 | 35/2/1/8 |
| 2018 | 100/2/0.7/2 | 35/2/1/2 | 35/2/1/2 |
| 2019 | 100/2/0.85/2 | 100/3/0.7/2 | 100/3/0.7/2 |
| 2020 (not counted) | 100/2/0.7/2 | 100/3/0.7/2 | 100/3/0.7/2 |
| 2021 | 100/2/0.7/2 | 100/3/0.7/2 | 100/3/0.7/2 |
| 2022 | 100/2/0.7/2 | 100/3/0.7/2 | 100/3/0.7/2 |
| 2023 | 100/2/0.85/2 | 100/3/0.7/2 | 100/3/0.7/2 |
| 2024 | 100/2/0.85/2 | 35/2/1/2 | 35/2/1/2 |
| 2025 | 100/2/0.85/2 | 100/3/0.7/2 | 100/3/0.7/2 |

## 3. Per-season numbers (run C, held-out, V0-2 eval set)

| Season | n | MAE L1 | MAE Elo | MAE line | Brier L1 | Brier Elo | σ | HFA (season-final fit, fold constants) |
|---|---|---|---|---|---|---|---|---|
| 2014 | 320 | 13.25 | 13.13 | 13.40 | 0.1862 | 0.1798 | 16.26 | 2.13 |
| 2015 | 295 | 12.84 | 12.95 | 12.65 | 0.1789 | 0.1793 | 16.28 | 2.40 |
| 2016 | 294 | 14.41 | 14.58 | 14.03 | 0.1996 | 0.1982 | 16.08 | 2.56 |
| 2017 | 299 | 12.34 | 12.49 | 11.67 | 0.1788 | 0.1834 | 16.34 | 2.32 |
| 2018 | 300 | 13.03 | 13.29 | 12.45 | 0.1705 | 0.1718 | 16.25 | 2.14 |
| 2019 | 319 | 12.56 | 12.60 | 12.24 | 0.1685 | 0.1733 | 16.32 | 3.13 |
| 2020 (not counted) | 304 | 12.54 | 12.93 | 12.40 | 0.1796 | 0.1799 | 16.28 | 1.07 |
| 2021 | 296 | 13.27 | 13.44 | 12.63 | 0.1827 | 0.1863 | 16.26 | 2.12 |
| 2022 | 302 | 12.46 | 12.42 | 12.14 | 0.1991 | 0.1992 | 16.31 | 2.35 |
| 2023 | 308 | 12.95 | 13.32 | 12.47 | 0.1930 | 0.1979 | 16.22 | 2.74 |
| 2024 | 336 | 12.37 | 12.53 | 11.99 | 0.1973 | 0.1964 | 16.40 | 2.79 |
| 2025 | 344 | 12.25 | 12.55 | 11.98 | 0.1831 | 0.1831 | 16.40 | 3.53 |
| **Pooled (11)** | 3413 | 12.87 | 13.01 | 12.50 | 0.1853 | 0.1862 | | |

Closing line 12.50; L1 − line MAE +0.367 ± 0.058. Brier model − Elo -0.0010 ± 0.0010; seasons L1 beats Elo on MAE: [2015, 2016, 2017, 2018, 2019, 2021, 2023, 2024, 2025]; on Brier: [2015, 2017, 2018, 2019, 2021, 2022, 2023].

Calibration, run C (equal-count deciles, predicted / observed): 0.149/0.114; 0.287/0.266; 0.377/0.383; 0.459/0.493; 0.532/0.543; 0.599/0.572; 0.669/0.686; 0.748/0.739; 0.831/0.845; 0.932/0.953. Max |gap| 0.035 (bar 0.05).

## 4. How the earlier runs differ from CR-0

| | V0-2 (runs A-C) | CR-0 |
|---|---|---|
| Games scored | 3,717 FBS-v-FBS (3,413 pooled): week ≥ 10, conference title, postseason | every completed game with an FBS team, 10,373 (9,085 FBS-v-FBS; 8,551 pooled) |
| Constants | per-fold, chosen on the other seasons' eval games | `L1_V0` fixed, chosen in-sample on the V0-2 set |
| Tuning objective | MAE on the V0-2 eval games only | none here; weeks 0-9 were never in any objective |
| Elo mapping | OLS on the training seasons' eval games | OLS on the training seasons' FBS-v-FBS games, every week |
| Closing line | consensus else provider median (CFBD cache) | same rule, same cache |

## 5. Things to know when quoting these

- The C6 table (`C6.md`) uses the V0-2 folds and eval games; its margin half is run C.
- `cfb_backtest_l1.py` was run from an uncommitted working tree for A and B; run C is the committed GRID. All three reproduce exactly under the committed code.
- The 2026 stored ratings (`l1-v0`, as-of 2026-12-08 and 2026-12-15) use the committed constants; no accuracy number exists for them yet (C3, C6 grade on the 2026-27 results).
- No CFBD request was made by CR-0 (`requests_made` 0 in `cr0_errors.py` and `cr0_reconcile.py`, 25 cache hits each; `cr0_census.py` does not touch CFBD).
