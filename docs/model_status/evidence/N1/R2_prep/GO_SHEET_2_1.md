# Go-sheet: model 2.1 on prod (V + luck-neutral d2 + P2f forecast weights), 2027 only

**Prepare-only.** Nothing here has been run on prod. Run each step yourself, in order, and stop where it says STOP.
Same shape as the V rollout's Option A sheet (`evidence/N1/rollout/GO_SHEET_option_a.md`): Stage 1 deploys code that
changes nothing, Stage 2 switches 2027 to 2.1 and recomputes it.

**Deploy SHA: `DEPLOY_SHA` — filled in when `rollout/ncaa-2-1` is merged to main.** Until then this sheet is a
draft: do not run Stage 1. After the merge, nothing else may be pushed to main before Stage 1 (`fab deploy --expect`
refuses if origin/main moved).

- **[L]** = on the laptop, in `~/Workspace/macfax` (uses `fab`).
- **[S]** = on the server: `ssh -p 42222 macfax@sands.usu.edu`, then `cd /opt/macfax`.
- Keep Stage 2 outside **09:30–11:15 UTC** (the nightly holds the lock about 10:00–11:00).
- Prod is on **model 2.0** (V live for 2027 since 2026-12-18, prod a1b0990 last known). The rollback target is 2.0.

## What 2.1 changes (Stage 2 only)

| Part | 2.0 (now) | 2.1 |
|---|---|---|
| 2027 solve | V prior, game efficiencies from actual points | V prior, points rescored first: free throws at the shooter's FT%, threes pulled 0.25 toward its 3P% (as-of, shrunk with k_FT 236.9, k_3 892.3 from 2026) |
| Forecast efficiency, A's offence vs B's defence | AdjO_A · AdjD_B / avg | avg + 1.058 (AdjO_A − avg) + 1.035 (AdjD_B − avg) |
| σ (win probabilities), 2027 | compute_sigma's in-sample SD (10.63 in the dry run) | 11.22196 (P2f's rule: walk-forward SD over the 12 counted seasons, a and d applied) |
| Who uses the forecast | matchup API, schedule, forecast log (snapshots), Games to Watch, SOR, WAB, game value, Power 30 résumé, bracket / Cinderella | same callers, 2.1 form for 2027 |
| Not changed | Luck metric (its own unshrunk solve and σ fit), SOS logistic, NBA, every season before 2027 | |
| Version tag | 2.0 | 2.1 (new snapshots and summaries; the Validation page's 2027 numbers are empty until 2.1 forecasts are scored, a few days) |

Dry run (local, games through 2026-12-07, against its own fresh 2.0 state): mean |ΔAdjEM| 0.95, max 3.85 (Florida A&M);
top-25 overlap 23/25 (out: Texas A&M 24→26, Ole Miss 25→28; in: Michigan 30→21, Louisville 27→25); #1–#3 unchanged
(Illinois, Houston, Duke); AdjEM spread SD 13.53→12.94; HCA 3.64→3.80; WAB mean |Δ| 0.055. Forecasts of 243
scheduled games: mean |Δmargin| 1.00 (max 3.30), mean |Δ win prob| 0.022 (max 0.096), 7 favourite flips.

---

# STAGE 1: deploy DEPLOY_SHA (model_21 stays off; ratings and API must not change)

### 1.1 [L] Lock free, right commit

```bash
fab lock-status
git fetch origin && git rev-parse origin/main
date -u
```

Expect `free`; `DEPLOY_SHA`; a UTC time outside 09:30–11:15 if Stage 2 follows the same day. Held: wait. Other SHA: stop, tell me.

### 1.2 [S] What prod is running

```bash
cd /opt/macfax
git rev-parse HEAD; git log -1 --format='%h %ci %s'; git status --short | head
docker compose ps; df -h /opt/macfax | tail -1
docker compose exec -T backend python manage.py set_ratings_prior < /dev/null
ls backups/rollout-v/s1_capture.sh
```

Expect a SHA starting `a1b0990` (or tell me the SHA: I list what the deploy adds before you go on); empty `git status`;
five services Up; ≥ 10 GB free; `current: adj_prior_mode=last_seasons (model 2.0); ...` (old output format, no
`model_21` yet); the V sheet's `s1_capture.sh` present (reused below).

From a1b0990 the deploy adds, besides 2.1 (all off): the ORDER BY on the solver's team-game load (merged with P2a0;
removes ~1e-13 run-to-run noise, nothing else), CFB EP research commands (no migrations), backtesting code, docs.
Migration: `core 0089_pipelineconfig_model_21` (one boolean column, default false).

### 1.3 [S] Baseline before the deploy

```bash
bash backups/rollout-v/s1_capture.sh pre21
```

Expect `S1 CAPTURE pre21 OK` with the five fingerprint lines (`ratings2027|365|...`).

### 1.4 [L] Last nightly healthy

```bash
fab pipeline-log -n 2
```

Expect the latest run `rc=0`, every step `rc=0`.

### 1.5 [L] Deploy

```bash
fab deploy --expect DEPLOY_SHA > ~/macfax-runs/rollout-21/deploy.log 2>&1; echo "rc=$?"; tail -40 ~/macfax-runs/rollout-21/deploy.log
```

(To a file, never a pipe.) Expect the same log sequence as the V deploy (lock taken, guard, git pull, `origin/main
DEPLOY_SHA (as expected)`, build, up -d, swag reloaded, health 200s, `✓ Deploy complete`, prune, lock released) and
`rc=0`. Refusals: as in the V sheet, 1.6 (wait on a held lock or a running manage.py; stop if origin/main moved).

### 1.6 [L] API check (and the standing swag OK)

```bash
for u in "https://macfax.usu.edu/api/seasons/" "https://macfax.usu.edu/api/rankings/?season=2027&search=illinois" "https://macfax.org/"; do
  curl -s -o /dev/null -w "%{http_code}  $u\n" --max-time 30 "$u"; done
```

Three `200`. Only if an API line is 502: `ssh -p 42222 macfax@sands.usu.edu 'docker exec swag nginx -t && docker exec swag nginx -s reload'`;
if `nginx -t` fails, do not reload: send me the error.

### 1.7 [S] Verify: code, migration, constants, config, nothing changed; install the Stage 2 scripts

```bash
cd /opt/macfax
git rev-parse HEAD
docker compose exec -T backend python manage.py shell -c 'from ncaa.models import PipelineConfig as P; print("2.1", P.MODEL_21_FIRST_SEASON, P.LUCK_R, P.FORECAST_EFF_WEIGHTS, P.FORECAST_SIGMA_21, "V", P.ADJ_PRIOR_V_FIRST_SEASON)' < /dev/null
docker compose exec -T backend python manage.py showmigrations core < /dev/null | tail -2
docker compose exec -T backend python manage.py set_ratings_prior < /dev/null
bash backups/rollout-v/s1_capture.sh post21
diff -r backups/rollout-v/stage1/pre21 backups/rollout-v/stage1/post21 && echo IDENTICAL
mkdir -p backups/rollout-21 && cp docs/model_status/evidence/N1/R2_prep/gosheet/* backups/rollout-21/ && ls -la backups/rollout-21
docker compose logs --tail=20 scheduler 2>&1 | grep -ci traceback
```

Expect:

```
DEPLOY_SHA (full)
2.1 2027 0.25 (1.058, 1.035) 11.22196038753653 V 2027
 [X] 0088_pipelineconfig_adj_prior_v
 [X] 0089_pipelineconfig_model_21
current: adj_prior_mode=last_seasons model_21=off (model 2.0); seasons=3 rho=0.5 K0=6 G=90 floor=0; ...
... S1 CAPTURE post21 OK
IDENTICAL
(4 files: s2_backup.sh s2_rollback.sh s2_switch.sh s2_verify.py)
0
```

If `diff` differs, a nightly ran between the captures: then only `ratings<=2026`, `rankings_2026.json` and
`seasons.json` must be identical (commands as in the V sheet 1.8), and `fab pipeline-log -n 1` shows it `rc=0`.

### 1.8 STOP

Report 1.2, 1.5 (rc + tail), 1.6, 1.7. Stage 2 starts only on your go in chat.

---

# STAGE 2: switch 2027 to model 2.1 (backup, switch, 2027 chain, verify, guard)

### 2.1 [L] Lock, nightly, time

```bash
fab lock-status; fab pipeline-log -n 1; date -u
```

`free`; last run `rc=0`; outside 09:30–11:15 UTC.

### 2.2 [S] Backup (under the lock)

```bash
cd /opt/macfax
ops/prod-lock.sh run "spencer/rollout-21-backup" -- bash backups/rollout-21/s2_backup.sh > backups/rollout-21/stage2-backup.log 2>&1; echo "rc=$?"; tail -30 backups/rollout-21/stage2-backup.log
tail -n 1 backups/rollout-21/stage2/restore_21.sql
```

Expect `rc=0`, the file list (fingerprint_pre.txt, natavg_2027.csv, pipelineconfig.csv, predictionsnapshot.csv,
pre-rollout-21.dump, rankings_2027_pre.json, ratings_2027.csv, restore_21.sql ~19 MB, snapshot_counts.txt,
started.txt), the five fingerprint lines with `pipelineconfig.mode+model_21|1|last_seasons:false`, snapshot counts
(`1.0` and `2.0` rows), `S2 BACKUP OK`, and `COMMIT;`.
`ABORT: prod is not on model 2.0`: stop, send me the fingerprint file. Disk aborts: rerun with `FULL_DUMP=0`
(the restore SQL and CSVs are the rollback; the dump is extra) and tell me.

### 2.3 [S] Switch and run the 2027 chain (under the lock)

```bash
ops/prod-lock.sh run "spencer/rollout-21-switch" -- bash backups/rollout-21/s2_switch.sh > backups/rollout-21/stage2-switch.log 2>&1; echo "rc=$?"; tail -30 backups/rollout-21/stage2-switch.log
```

Expect `rc=0` and (dry-run timings):

```
current: adj_prior_mode=last_seasons model_21=off (model 2.0); ...
before:  adj_prior_mode=last_seasons model_21=off (model 2.0); ...
after:   adj_prior_mode=last_seasons model_21=on (model 2.1); ...
START <time> seasons 2027-2027
<t> 2027 compute_adjusted_ratings rc=0 6s
<t> 2027 compute_hca rc=0 3s
<t> 2027 compute_sigma rc=0 1s
<t> 2027 compute_adjusted_four_factors rc=0 15s
<t> 2027 compute_four_factor_index rc=0 2s
<t> 2027 train_four_factor_regression rc=0 6s
<t> 2027 compute_sor rc=0 1s
<t> 2027 compute_game_value rc=0 6s
<t> 2027 compute_sos rc=0 14s
<t> 2027 compute_wab rc=0 22s
2027 pre-tournament skipped (Selection Sunday '2027-03-14' not past)
2027 DONE 76s
ALL DONE <time>
current: adj_prior_mode=last_seasons model_21=on (model 2.1); ...
S2 SWITCH OK <time>
```

`backups/rollout-21/stage2/chain/2027_compute_adjusted_ratings.log` should show `Luck-neutral efficiencies (model 2.1):
... k_FT 236.9, k_3 892.3 (from 2026)`; `2027_compute_sigma.log` `stored sigma = PipelineConfig.FORECAST_SIGMA_21 11.2220`.
Anything else (`rc` not 0, `CHAIN DID NOT FINISH`, `A CHAIN STEP FAILED`, `STOPPED:`): go straight to **R1**, then
send me `stage2-switch.log` and `stage2/chain/`. Lock held (`rc=3`): nothing changed; wait.

### 2.4 [S] Verify (read-only)

```bash
python3 backups/rollout-21/s2_verify.py
bash backups/rollout-v/s1_capture.sh switched21
diff <(grep '^ratings<=2026' backups/rollout-v/stage1/post21/fingerprint.txt) <(grep '^ratings<=2026' backups/rollout-v/stage1/switched21/fingerprint.txt) && echo HISTORY-UNCHANGED
diff backups/rollout-v/stage1/post21/rankings_2026.json backups/rollout-v/stage1/switched21/rankings_2026.json && echo 2026-UNCHANGED
```

Expect (dry-run numbers; prod has later games):

```
teams 365; max |AdjEM-(AdjO-AdjD)| 0.00010; mean AdjEM +0.075
top 25 overlap with the local dry run: 2x/25; #1 illinois, #2 houston, #3 duke
vs 2.0 (pre-switch): mean |dAdjEM| ~0.95, max ~3.8 (dry run 0.954 / 3.847); top-25 rank before -> now: ...
computed_at newest now <today> vs before <earlier>
validation summary: model_version 2.1, 0 summary rows (empty until 2.1 forecasts are scored)
S2 VERIFY OK
HISTORY-UNCHANGED
2026-UNCHANGED
```

Pass rules: identity ≤ 0.001; mean AdjEM within ±0.25; top-25 overlap 20+ (15–19: send me the moves line; under 15
fails); computed_at newer; ratings not identical to 2.0; validation on 2.1. A mean |ΔAdjEM| far above ~1 (say > 2):
stop and send me the output before anything else.

### 2.4b [S] Season guard and σ (read-only, ~40 s)

```bash
docker compose exec -T backend python manage.py shell < docs/model_status/evidence/N1/R2_prep/guard_21.py
```

Expect (dry run):

```
guard check 2.1: adj_prior_mode=last_seasons model_21=True (model 2.1); first season 2027; tolerance 1e-09
2026: luck None; prior projection; 365 teams; vs 2.0 max|diff| 0.00e+00; vs projection 0.00e+00; forecast weights None; IDENTICAL (within tolerance)
2025: luck None; prior projection; 364 teams; vs 2.0 max|diff| 0.00e+00; vs projection 0.00e+00; forecast weights None; IDENTICAL (within tolerance)
2027: luck (0.25, 236.85786261704848, 892.3165162693987); prior last_seasons; 365 teams; vs 2.0 max|diff| 36.4; forecast weights (1.058, 1.035); 2.1 APPLIES
prediction_sigma: 2027 11.22196038753653 (2.1 rule 11.22196038753653); 2026 <as stored> (as stored)
GUARD 2.1 OK
```

(On prod the past-season diffs may be ~1e-13 rather than 0; the bar is 1e-9. The 2027 "vs 2.0" figure includes the
solver's possession sums, so it is large by construction.) `GUARD 2.1 FAILED`, `DIFFERENT` or `WRONG`: R1, send me
the output.

### 2.5 Optional [S]: log 2.1 forecasts now instead of at the nightly

Writes locked rows tagged 2.1 for games in the next 24 h (2.0 rows are never touched; a game can then have both).

```bash
ops/prod-lock.sh run "spencer/rollout-21-snap" -- docker compose exec -T backend python manage.py snapshot_predictions --season 2027 --next-hours 24 < /dev/null
```

Expect `Model version: 2.1` and `Forecast: additive efficiency weights a 1.058, d 1.035; sigma 11.2220`.

### 2.6 Next morning (after ~11:15 UTC)

```bash
fab pipeline-log -n 1                          # [L]  rc=0, every step rc=0
python3 backups/rollout-21/s2_verify.py        # [S]  S2 VERIFY OK again
docker compose exec -T db sh -c 'psql -X -At -U "$POSTGRES_USER" -d "$POSTGRES_DB"' <<'SQL'
select 'snapshots', model_version, count(*), max(id) from validation_predictionsnapshot group by 1,2 order by 2;
select 'summaries', model_version, count(*) from validation_validationsummary group by 1,2 order by 2;
SQL
```

Expect 1.0 and 2.0 snapshot counts / max ids equal to `stage2/snapshot_counts.txt`; `2.1` rows > 0 once the nightly
(or 2.5) ran; no 2.1 summaries until 2.1 forecasts are scored.

---

# ROLLBACK (all [S] in `/opt/macfax`)

### R1: back to the pre-switch 2.0 state (ratings, national averages incl. σ and HCA, game values, WAB, config), under the lock

```bash
ops/prod-lock.sh run "spencer/rollout-21-rollback" -- bash backups/rollout-21/s2_rollback.sh > backups/rollout-21/stage2-rollback.log 2>&1; echo "rc=$?"; tail -8 backups/rollout-21/stage2-rollback.log
curl -fsS "https://macfax.usu.edu/api/rankings/?season=2027&sort=adj_em&dir=desc&nocache=$(date +%s)" | python3 -m json.tool --sort-keys | diff - backups/rollout-21/stage2/rankings_2027_pre.json && echo RANKINGS-BACK
```

Expect `fingerprints equal the pre-switch backup`, `current: adj_prior_mode=last_seasons model_21=off (model 2.0); ...`,
`S2 ROLLBACK OK`, `RANKINGS-BACK` (a nightly in between: differs by newer games only). One transaction; 4 s locally.

### R2: switch 2.1 off without restoring (if R1 aborts)

```bash
ops/prod-lock.sh run "spencer/rollout-21-off" -- docker compose exec -T backend python manage.py set_ratings_prior --model21 off < /dev/null
ops/prod-lock.sh run "spencer/rollout-21-chain20" -- bash -c 'RUN="docker compose exec -T backend python manage.py" bash docs/model_status/evidence/N1/R_prep/v_chain.sh backups/rollout-21/stage2/chain_20 2027 2027'
```

`before: ... model_21=on (model 2.1)` → `after: ... model_21=off (model 2.0)`; the chain recomputes 2027 as 2.0 on
today's games (so not equal to the backup).

### R3: 2.1 forecasts written before a rollback

They stay, tagged 2.1; the 2.0 summaries and the validation API ignore them. Deleting them is a deletion you
approve first: list (`select count(*), min(id), max(id) from validation_predictionsnapshot where model_version = '2.1';`),
then ask me.

### R4: code

Not needed to undo Stage 2: with model_21 off the deployed code is 2.0 exactly (off path byte-identical to main
ecd6af9 in the R2-prep check), and 0089 only adds a column.

### R5: last resort

`backups/rollout-21/stage2/pre-rollout-21.dump`: only with your explicit approval, app stopped, sequence written separately.

## Files

On the server after the sheet: `backups/rollout-21/` (the four scripts, `stage2/`, `stage2-*.log`);
`backups/rollout-v/stage1/{pre21,post21,switched21}/`. From the repo (shipped by the deploy):
`docs/model_status/evidence/N1/R2_prep/{guard_21.py, make_restore_21.sh, fingerprint_21.sql, gosheet/}`,
`docs/model_status/evidence/N1/R_prep/v_chain.sh`.

## Not rehearsed locally

The four `gosheet/` scripts were syntax-checked, not run: local disk was 7.4–7.5 GB free (other sessions), under
the 10 GB floor, after the dry run. What they call was run in the dry run: `set_ratings_prior --model21 on`,
`v_chain.sh 2027 2027`, `make_restore_21.sh` → restore (4 s, fingerprints equal), `fingerprint_21.sql`,
`guard_21.py` (before its σ line was added). `s1_capture.sh` is the V sheet's, already run on prod.
