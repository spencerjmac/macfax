# N1 V rollout on prod (Option A: 2027 only), 2026-12-18

What was run, in order, and where the record is. Report and rollback kit for the code: `../R_prep/R_prep_report.md`.

| Step | What | Record |
|---|---|---|
| Rulings | V for 2027 only; 2005–2026 stay as stored | chat, 2026-12-18 |
| Code | `adj_prior_mode` option (531d450, migration core 0088), season guard `ADJ_PRIOR_V_FIRST_SEASON = 2027` (277ff23) | `../R_prep/R_prep_report.md` (addendum 2026-12-18) |
| Go-sheet | Two stages, prepare-only, as run | `GO_SHEET_option_a.md` (its embedded `s2_guard.py` is the exact-hash version that failed on prod; superseded by `s2_guard.py` here) |
| Stage 1 | `fab deploy --expect a1b0990` (main then, which contains 277ff23 and docs/CFB commits after it); migrations core 0088 and cfb 0006 run at the container start; mode stays `projection`. Pre- and post-deploy captures are byte-identical: all five fingerprints (ratings ≤2026, ratings 2027, national averages, game values, snapshots) and the API bodies (seasons, rankings 2026 and 2027, validation summary 2027) | `stage1_fab_deploy_log.txt` (progress bars removed; lock, `origin/main a1b0990 (as expected)`, swag reload, health 200/200, `Deploy complete`); `prod/stage1/{pre,post}/`; rankings bodies by sha256 in `prod_rankings_summary.json`. The migration and mode check of step 1.8 was terminal-only |
| Stage 2 | Backup 18:46–18:49 UTC (27 GB free; `pg_dump` 685 MB and `restore_v.sql` 18.7 MB stay on the server; 379 snapshots and 4 summaries, all 1.0). Switch 18:51:06–18:52:42 UTC: `set_ratings_prior --mode last_seasons`, 2027 chain 10 steps rc 0, 96 s. `s2_verify.py` (terminal only, as reported): OK, 365 teams, AdjEM − (AdjO − AdjD) ≤ 0.00010, mean AdjEM +0.113, 22/25 of the rehearsal's top 25. Reproduced from the switched capture (`prod_rankings_summary.py`): mean +0.1126 (before +0.2127), max identity error 0.0001, overlap 22 (in prod's top 25 only: indiana, lsu, west-virginia; rehearsal only: iowa, tennessee, texas-am), #1 Illinois, #2 Houston, #3 Duke. After the switch: ratings ≤2026, snapshots, seasons and the 2026 rankings body are unchanged; ratings 2027, national averages and 2027 game values changed, as intended; the 2027 validation summary is 2.0 with no rows (before: 1.0, 347 games) | `prod/stage2-backup.txt`, `prod/stage2-switch.txt`, `prod/chain/`, `prod/fingerprint_pre.txt`, `prod/snapshot_counts.txt`, `prod/stage1/switched/`, `prod_rankings_summary.json` |
| Guard check | `s2_guard.py` (exact hash) FAILED on prod: 2026 and 2025 solved under the config mode reported prior = projection and the guard message, yet hashed differently from `--prior-mode projection`. Diagnostic `s2_guard_diag.py` (read-only): A vs B differ by 7.1e-14 to 1.1e-13, the same as two runs of one path (8.5e-14), in both passes (autocommit and one repeatable-read snapshot); inputs unchanged during the run. **Cause confirmed:** prod plans the solver's team-game query with a parallel Gather (2 workers), and the row order changed in 8,932–9,994 of 11,502 positions between runs; the code has no ORDER BY and sums floats in row order (locally the plan is serial and the order stable). The guard works; the check was too strict | `GUARD_DIAG.md`, `s2_guard_diag.py`, `prod/s2_guard_diag.out` |
| Fix | `s2_guard.py` and `../R_prep/guard_check.py` now compare max \|diff\| ≤ 1e-9 over AdjO, AdjD, tempo and the prior terms (and need 2027 to differ from projection by > 1e-3). Local run with mode `last_seasons`: 2026 and 2025 max\|diff\| 0, 2027 1.47e+02, `S2 GUARD OK`; with the guard disabled in a temp copy it prints `S2 GUARD FAILED` | `s2_guard.py` |

Other scripts as run (copies of the go-sheet heredocs): `s1_capture.sh`, `s2_backup.sh`, `s2_switch.sh`, `s2_verify.py`, `s2_rollback.sh`.

## Not committed

The raw rankings API bodies (`stage1/*/rankings_{2026,2027}.json`, about 1 MB each) stay in `~/Workspace/macfax-runs/rollout-v/prod/`; `prod_rankings_summary.json` keeps their sha256 and the derived checks. The server-side backup (`pg_dump`, `restore_v.sql`, CSVs) stays in `/opt/macfax/backups/rollout-v/`.

## Not fixed

- The solver's non-reproducibility (~1e-13, from the parallel plan) is unchanged: an `ORDER BY` on the team-game load would remove it but changes nothing the site shows. Not done.
- `ratings_model_version` (the 1.0 / 2.0 tag on snapshots and validation summaries) follows the mode, not the season. A snapshot or summary command run for a pre-2027 season while the mode is `last_seasons` would tag it 2.0.
