# N1 V rollout on prod (Option A: 2027 only), 2026-12-18

What was run, in order, and where the record is. Report and rollback kit for the code: `../R_prep/R_prep_report.md`.

| Step | What | Record |
|---|---|---|
| Rulings | V for 2027 only; 2005–2026 stay as stored | chat, 2026-12-18 |
| Code | `adj_prior_mode` option (531d450, migration core 0088), season guard `ADJ_PRIOR_V_FIRST_SEASON = 2027` (277ff23) | `../R_prep/R_prep_report.md` (addendum 2026-12-18) |
| Go-sheet | Two stages, prepare-only, as run | `GO_SHEET_option_a.md` (its embedded `s2_guard.py` is the exact-hash version that failed on prod; superseded by `s2_guard.py` here) |
| Stage 1 | `fab deploy --expect a1b0990` (main then, which contains 277ff23 and docs/CFB commits after it); migrations core 0088 and cfb 0006 run at the container start; mode stays `projection` | `stage1_fab_deploy_log.txt` (progress-bar noise removed; shows the lock, `origin/main a1b0990 (as expected)`, swag reload, health checks 200/200, `Deploy complete`). The Stage 1 verification outputs (migrations, mode, `diff -r` of the captures) are in Pending |
| Stage 2 | `set_ratings_prior --mode last_seasons`, 2027 chain under the lock, rc 0; `s2_verify.py` OK: 365 teams, AdjEM = AdjO − AdjD within 0.0001, mean AdjEM +0.113, top 25 overlap with the local rehearsal 22/25, #1 Illinois; stored ≤2026 ratings and the 2026 rankings API unchanged | reported by Spencer 2026-12-18; outputs: see Pending |
| Guard check | `s2_guard.py` (exact hash) FAILED on prod: 2026 and 2025 solved under the config mode reported prior = projection and the guard message, yet hashed differently from `--prior-mode projection`. Diagnostic `s2_guard_diag.py` (read-only): A vs B differ by 7e-14 to 1.1e-13, the same as two runs of one path (8.5e-14), in both passes. Cause: the solver's team-game query has no ORDER BY and sums floats in row order, so a repeated solve is reproducible only to about 1e-13. The guard is working; the check was too strict | `GUARD_DIAG.md`, `s2_guard_diag.py`; output: see Pending |
| Fix | `s2_guard.py` and `../R_prep/guard_check.py` now compare max \|diff\| ≤ 1e-9 over AdjO, AdjD, tempo and the prior terms (and need 2027 to differ from projection by > 1e-3). Local run with mode `last_seasons`: 2026 and 2025 max\|diff\| 0, 2027 1.47e+02, `S2 GUARD OK`; with the guard disabled in a temp copy it prints `S2 GUARD FAILED` | `s2_guard.py` |

Other scripts as run (copies of the go-sheet heredocs): `s1_capture.sh`, `s2_backup.sh`, `s2_switch.sh`, `s2_verify.py`, `s2_rollback.sh`.

## Pending (to be copied from the server, `backups/rollout-v/`)

`s2_guard_diag.out`, `stage1/{pre,post}/`, `stage2-switch.log`, `stage2/chain/`, the `s2_verify.py` output, `stage2/snapshot_counts.txt`. Rows for them go in `../sources.md` when they are committed.

## Not fixed

- The solver's non-reproducibility (~1e-13) is unchanged: an `ORDER BY` on the team-game load would remove it but changes nothing the site shows. Not done.
- `ratings_model_version` (the 1.0 / 2.0 tag on snapshots and validation summaries) follows the mode, not the season. A snapshot or summary command run for a pre-2027 season while the mode is `last_seasons` would tag it 2.0.
