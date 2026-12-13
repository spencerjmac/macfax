# C6 evidence sources

Produced 2026-12-12 by the C6-check (read-only; no network calls, 25 CFBD cache hits). Files are the run's own outputs and script, unmodified.

| File here | Original path | Date | Bytes | What it is |
|---|---|---|---|---|
| c6check.py | `(session scratchpad, not retained)` | 2026-12-12 | 8806 | The run script. Standalone, not a repo command: run from `backend/` with Django and the CFBD cache. Imports `load_games`, `playoff_flags`, `is_eval`, `Command._eval_table` from `cfb_backtest_l1`, and `fit_points`, `project_game` from `cfb/cfp.py` (main, same code as `59bd738`) |
| c6_preds.npz | `(session scratchpad, not retained)` | 2026-12-12 | 108615 | Per-game arrays for the 3,717 V0-2 eval games: L1 margin, projected total (NaN for 14 games in 2020 with no as-of fit), actual total, closing over/under, projected integer scores |
| c6_report.json | `(session scratchpad, not retained)` | 2026-12-12 | 14451 | Per-season, pooled, phase and score-vs-margin statistics |

Inputs, not copied: the V0-2 stored run `~/macfax-runs/cfb-v0/backtest_widened/` (report.json fold constants, eval_preds.npz; 2026-12-08), the V0-2 pre-registration `~/macfax-runs/cfb-v0/v0-2_preregistration.md`, the CFBD `/lines` cache `~/.cache/macfax/cfb/cfbd/`. The script asserts the eval set equals the stored one and that the re-run L1 predictions match it (max difference 2e-14).

**There is no pre-set bar for the total.** V0-2's pre-registration covers margin MAE, Brier and calibration only.
