# C1 evidence sources

Copied 2026-12-12 (MS-2b). `Date` is the source file's modification time. Files are unmodified copies unless the note says they were written by MS-1/MS-2b.

| File here | Original path | Date | Bytes | What it is |
|---|---|---|---|---|
| v0-2_preregistration.md | `~/macfax-runs/cfb-v0/v0-2_preregistration.md` | 2026-12-08 15:38 | 2092 | V0-2 pre-registration, written 2026-12-08 before any run (not committed to the repo before the run) |
| backtest_widened_report.md | `~/macfax-runs/cfb-v0/backtest_widened/report.md` | 2026-12-08 15:57 | 4196 | widened-grid LOSO report (matches committed L1_V0) |
| backtest_narrow_report.md | `~/macfax-runs/cfb-v0/backtest/report.md` | 2026-12-08 15:45 | 4212 | earlier narrow-grid report (12.85 / -0.162 +- 0.058) |

## CR-0 (2026-12-15, branch `audit/cfb-rating`)

Read-only diagnosis of L1 v0; no code or constants changed. Written by CR-0 itself, not copied.

| File | What it is |
|---|---|
| cr0_as_is.md | L1 v0 as coded, with file:line |
| cr0_data.md | Per-season data inventory 2005-2026 (rendered from `cr0/cr0_census.json`) |
| cr0_runs.md | Every earlier CFB run; reconciles 12.85 / 12.87 / 12.819 (rendered from the stored V0-2 reports in `~/macfax-runs/cfb-v0/` and `cr0/cr0_reconcile.json`) |
| cr0_errors.md | As-of errors on every game 2014-2025 vs Elo, last-season rating, HFA-only and the closing line (rendered from `cr0/cr0_report.json`) |
| cr0/cr0_errors.py, cr0_census.py, cr0_reconcile.py | The three run scripts. Run from `backend/` with `OMP_NUM_THREADS=1` (a loaded machine makes multithreaded BLAS 1000x slower) |
| cr0/cr0_render.py, cr0_runs_render.py | Markdown renderers (stdlib only) |
| cr0/cr0_report.json, cr0_census.json, cr0_reconcile.json, cr0_baseline_coefs.json | Run outputs |
| cr0/cr0_preds.npz, cr0_season_week.csv | Per-game predictions and baselines (10,373 games); per-season-by-week MAE |

Inputs not copied: the local macfax Postgres (read-only), the CFBD raw cache `~/.cache/macfax/cfb/cfbd/` (0 network requests), and the V0-2 stored runs `~/macfax-runs/cfb-v0/backtest*/`.
