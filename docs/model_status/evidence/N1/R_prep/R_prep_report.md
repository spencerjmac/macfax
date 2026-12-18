# R-prep: last-seasons prior (V) prepared for production

Branch `rollout/ncaa-v` from main 583b663. Everything ran on the local database only. Nothing ran on prod and
nothing was deployed. **The local database is back in its pre-V state:** the restore was verified against the
fingerprints, and local config is back to `projection`.

## Summary

- **Code.** V is now a `PipelineConfig` option and is off by default (`adj_prior_mode = projection`).
  - Switching it on is one command: `manage.py set_ratings_prior --mode last_seasons`.
  - While V is on, prediction snapshots and validation summaries are tagged `model_version` 2.0.
  - The production solver matches the P1 walk-forward solve. Max difference is 5e-5 at 12 as-of cutoffs, which is
    CSV rounding, and 1e-13 on full seasons.
- **Dry run.** The full 2005→2027 recompute ran with every one of 340 steps at rc 0, in 71.9 min. V changes the
  stored ratings much more than the live model does:
  - Final AdjEM moves 1.0–2.2 points per team on average in most seasons (max 5–12).
  - Strong programs move up in weak seasons. Mid-majors with short histories move down, most of all in 2021.
- **Guard flips.**
  - **The Crystal Ball checklist now fails one champion that passes today: 2013 Louisville, 14/15 instead of 15/15,
    on Elite Efficiency.** Its pre-tournament offensive rank goes from 15 to 17, and the bar is ≤ 16. The site's
    Crystal Ball has the same offensive bar, so the team page would show this too.
  - Trapezoid: 19/21 champions inside both before and after. Final Four inside goes from 45 to 46 of 84.
  - WAB: no champion crosses the 3.45, 4.6 or 5 bars.
  - Power 30 closure is exact on the V state. NBA lines are untouched.
  - The #1 team changes in 4 Selection-Sunday or full-season tables: 2005 pre, 2006 full, 2019 full and pre, and
    2024 pre.
- **Recommendation for your decision: roll V out for 2027 only, and keep 2005–2026 as they are.** Section 6 gives
  the reasons and the command order for both options.

## 1. What changed in code

| File | Change |
|---|---|
| `ncaa/models/base.py`, migration `0088_pipelineconfig_adj_prior_v` | `adj_prior_mode` (`projection` default / `last_seasons`), `adj_prior_seasons` 3, `adj_prior_season_rho` 0.5, `adj_prior_k0_games` 6, `adj_prior_decay_games` 90, `adj_prior_floor_games` 0; `ratings_model_version` property ("2.0" when `last_seasons`) |
| `ncaa/analytics/ratings_prior.py` (new) | Season deviations, centred on each source season's D-I means, from stored full-season rows. The last-3-seasons weighted deviation is ρ^(j−1), renormalised over the seasons a team has, so 2005–07 use what exists. Also `prior_k`. |
| `compute_adjusted_ratings` | New option `--prior-mode`, defaulting to config. In V mode:<br>• prior targets are national average + deviation, for off, def and **tempo**<br>• k per team = avg pace · max(F, K0 · max(0, 1 − games/G))<br>• the projection is not used<br>`--no-bpr-prior` still gives the flat solve, and `--shrinkage` overrides k. `self.prior_mode` records which prior ran. |
| `set_ratings_prior` (new) | Shows the mode, or switches it with `--mode projection\|last_seasons`. Prints the value before and after. |
| `validation` (models, snapshot_predictions, compute_validation_summaries, compute_validation_results), `api/validation_views.py` | Snapshot `model_version` comes from config: 1.0 under projection, 2.0 under V. Summaries and the validation API filter to the current version, so 1.0 and 2.0 accuracy are never pooled. Results still score every locked snapshot. |
| `ncaa/tests/test_ratings_prior_v.py` (new) | 9 tests:<br>• centring on D-I only<br>• renormalised weights<br>• no history<br>• `prior_k`<br>• default unchanged (1.0, flat)<br>• no history = flat fixed-k solve<br>• history pulls ratings and tempo<br>• `--no-bpr-prior` in V mode<br>• the switch command |

With the default config, the live model is unchanged. Before merging P1, main was checked byte-identical on the
live config, and nothing on the projection path changed here.

## 2. Closure: production V = P1's V

`v_closure.py`, output in `out/v_closure.json`:

- **As-of solves.** `compute_adjusted_ratings --as-of D --prior-mode last_seasons --out` was compared with the
  numpy walk-forward solve using P1's targets and k. There were 12 cutoffs: 2015 ×3, 2020 ×2, 2025 ×3, 2026 ×2,
  and 2027 on 11-15 and 12-06. Max |Δ| was ≤ 5.0e-5 at every cutoff, which is the `--out` CSV rounding.
- **Full-season solves.** For 2025 and 2026 (`--no-write`) the max |Δ| was 1e-13.
- **Deviations.** `last_seasons_deviations` matched a reimplementation of P1's `build_dev` to ≤ 1.6e-13, with
  the same teams missing.
- **Speed.** Each solve took 1.7–2.8 s.

**CLOSURE PASS.**

## 3. Dry run: recompute 2005→2027 with V (local)

Setup:

1. Backup: `pg_dump -Fc` of the whole local DB took 86 s (584 MB), plus CSVs of ratings, metrics, national
   averages and config.
2. Restore kit: `make_restore.sh` → `restore_v_local.sql` (18.6 MB).
3. Pre-state fingerprints.
4. `set_ratings_prior --mode last_seasons`.
5. `v_chain.sh 2005 2027`.

### What the chain wrote

- `pg_stat_user_tables`, mid-run and after: only `core_teamseasonratings`, `core_teamgamestats` and
  `core_nationalaverages` were written, with 0 inserts and 0 deletes. All three are inside the restore kit.
  (`teamseasonstats.wab` is empty locally.)

### Timings

- Season by season, 2005→2026, full plus pre-tournament: 166–242 s per season. 2027, full only: 62 s.
- **Total: 71.9 min.**

Per step, summed over the 23 seasons:

| Step | Total | Max |
|---|---|---|
| compute_wab (full / pre) | 619 s / 580 s | 34 s |
| compute_adjusted_four_factors (full / pre) | 550 s / 504 s | 30 s |
| compute_sos (full / pre) | 416 s / 397 s | 24 s |
| compute_game_value | 373 s | 22 s |
| train_four_factor_regression | 310 s | 18 s |
| compute_adjusted_ratings (full / pre) | 166 s / 120 s | 10 s |
| compute_sor | 146 s | 9 s |
| FFI, sigma, hca | 104 s | 5 s |

### Restore

- `restore_v_local.sql` took 8.6 s.
- Afterwards, every fingerprint equals the pre state (`out/fingerprints.txt`):
  - ratings `20553691…`
  - national averages `27176845…`
  - game columns `fc5cec50…`
  - config `projection`

### Control: live config recomputed vs stored

`control_drift.py` recomputes the live config and compares it with what is stored, so the V numbers below are not
read as V's effect when part of the change is existing drift (`out/control_drift.json`):

- Max |ΔAdjEM| is ≤ 0.03 in most seasons. The exceptions:

  | Season | Max \|ΔAdjEM\| |
  |---|---|
  | 2005 | 0.31 |
  | 2006 | 0.11 |
  | 2012 | 0.38 |
  | 2013 | 0.28 |

- **2027 is stale.** Stored differs from a fresh live solve by mean 1.35 and max 5.0, because local games run past
  the last stored solve. For 2027 the tables therefore also compare V with a fresh live solve.

## 4. Diff vs stored

Source: `out/v_diff.json`. Teams are D-I; ranks are by AdjEM.

### Final AdjEM change per team

| Season | Full mean \|Δ\| | Full max \|Δ\| (team) | Pre mean \|Δ\| | Pre max \|Δ\| (team) | Full vs fresh live: mean / max |
|---|---|---|---|---|---|
| 2005 | 1.36 | 4.64 (texas-southern) | 1.41 | 4.55 (texas-southern) | 1.32 / 4.55 |
| 2006 | 1.06 | 3.39 (maryland-eastern-shore) | 1.00 | 3.45 (north-carolina) | 1.07 / 3.42 |
| 2007 | 1.33 | 4.99 (savannah-st) | 1.26 | 4.67 (savannah-st) | 1.31 / 4.97 |
| 2008 | 1.64 | 4.14 (savannah-st) | 1.59 | 3.91 (alabama-st) | 1.64 / 4.15 |
| 2009 | 1.81 | 5.13 (maryland-eastern-shore) | 1.76 | 4.86 (maryland-eastern-shore) | 1.81 / 5.12 |
| 2010 | 1.76 | 5.37 (ucla) | 1.73 | 5.00 (grambling-st) | 1.76 / 5.38 |
| 2011 | 1.89 | 10.03 (new-orleans) | 1.85 | 9.87 (new-orleans) | 1.89 / 10.03 |
| 2012 | 2.21 | 6.23 (southern) | 2.16 | 6.06 (kansas) | 2.18 / 6.16 |
| 2013 | 2.21 | 6.87 (southern) | 2.18 | 6.72 (southern) | 2.17 / 6.91 |
| 2014 | 1.79 | 6.97 (grambling-st) | 1.75 | 6.73 (grambling-st) | 1.79 / 6.96 |
| 2015 | 2.00 | 5.53 (grambling-st) | 1.94 | 5.26 (grambling-st) | 2.00 / 5.52 |
| 2016 | 1.86 | 7.00 (grambling-st) | 1.84 | 6.60 (grambling-st) | 1.86 / 6.99 |
| 2017 | 1.86 | 5.25 (grambling-st) | 1.81 | 4.98 (grambling-st) | 1.86 / 5.26 |
| 2018 | 1.80 | 5.38 (iowa-st) | 1.77 | 5.30 (iowa-st) | 1.80 / 5.37 |
| 2019 | 1.89 | 5.49 (villanova) | 1.88 | 5.45 (villanova) | 1.89 / 5.47 |
| 2020 | 1.83 | 6.21 (virginia) | 1.83 | 6.21 (virginia) | 1.82 / 6.19 |
| 2021 | 3.24 | 12.08 (howard) | 3.33 | 11.79 (howard) | 3.24 / 12.08 |
| 2022 | 2.07 | 6.77 (maryland-eastern-shore) | 2.04 | 6.96 (maryland-eastern-shore) | 2.07 / 6.77 |
| 2023 | 2.03 | 5.44 (iowa) | 2.00 | 5.38 (iowa) | 2.03 / 5.44 |
| 2024 | 1.88 | 5.16 (ucla) | 1.84 | 4.93 (ucla) | 1.88 / 5.16 |
| 2025 | 1.93 | 5.63 (connecticut) | 1.86 | 5.51 (connecticut) | 1.93 / 5.62 |
| 2026 | 1.92 | 5.00 (alabama) | 1.90 | 5.54 (auburn) | 1.92 / 5.00 |
| 2027 (2026-12-06 data) | 3.60 | 12.15 (michigan) | – | – | 3.09 / 10.68 |

The signed mean change is within ±0.35 in every season, so V does not shift the scale up or down. What changes is
the spread at the top:

- Champions' AdjEM rises by about 2–4 (for example 2012 Kentucky 31.3 → 34.9 and 2026 Michigan 35.2 → 38.6).
- The live model shrinks every team toward the national average at season's end (k = 150 possessions). V shrinks
  toward each team's last-3-seasons level, with k ≈ 4 games at 30 games played (6 · (1 − 30/90)).
- So in V, a program's history still weighs about 4 games' worth on its final and Selection-Sunday ratings. That is
  what P1 tuned for prediction (G at 90 games), but it now shows in every stored rating.

### Selection Sunday (pre-tournament) top-25 moves, V vs stored

Format: team old rank → new rank.

| Season | #1 | Entered | Left | Max / mean move, old top 25 |
|---|---|---|---|---|
| 2005 | **north-carolina → illinois** | – | – | 4 / 0.96 |
| 2006 | duke | kentucky 31→23, michigan-st 28→22, oklahoma 33→24, wisconsin 29→25 | missouri-st 21→26, nevada 22→33, notre-dame 23→28, texas-am 25→31 | 11 / 1.92 |
| 2007 | north-carolina | arizona 28→21, boston-college 30→22, syracuse 32→24 | air-force 25→27, butler 21→37, xavier 22→26 | 16 / 1.72 |
| 2008 | kansas | notre-dame 27→25, texas-am 26→23 | davidson 21→31, kansas-st 19→26 | 10 / 2.52 |
| 2009 | north-carolina | texas 27→25 | xavier 23→27 | 4 / 1.28 |
| 2010 | kansas | washington 26→25 | utah-st 16→27 | 11 / 2.0 |
| 2011 | ohio-st | georgetown 29→22, missouri 27→21, villanova 26→24 | belmont 19→40, cincinnati 23→29, unlv 24→30 | 21 / 2.4 |
| 2012 | kentucky | kansas-st 27→22, notre-dame 31→25 | belmont 22→45, virginia 24→29 | 23 / 3.48 |
| 2013 | florida | kentucky 35→24, north-carolina 31→25 | arizona 24→26, saint-louis 20→28 | 8 / 2.04 |
| 2014 | louisville | north-carolina 27→22 | vcu 23→27 | 7 / 2.36 |
| 2015 | kentucky | xavier 26→25 | smu 23→26 | 3 / 1.08 |
| 2016 | michigan-st | – | – | 6 / 1.36 |
| 2017 | gonzaga | – | – | 8 / 2.32 |
| 2018 | villanova | louisville 31→25 | saint-marys 25→31 | 6 / 1.68 |
| 2019 | **gonzaga → virginia** | maryland 27→25, villanova 26→19 | buffalo 15→29, wofford 22→44 | 22 / 2.6 |
| 2020 (no tournament: final) | kansas | florida 26→24, purdue 27→21 | butler 24→26, byu 15→29 | 14 / 3.2 |
| 2021 | gonzaga | kansas 26→13, north-carolina 28→17, purdue 30→16, texas 27→21, wisconsin 29→22 | byu 20→32, colgate 10→76, connecticut 23→26, loyola-chicago 8→28, st-bonaventure 17→37 | 66 / 8.72 |
| 2022 | gonzaga | michigan 32→22, north-carolina 30→24, ohio-st 29→21 | loyola-chicago 21→27, murray-st 24→55, san-francisco 23→34 | 31 / 3.56 |
| 2023 | houston | illinois 32→22, iowa 31→19, kentucky 26→20, maryland 28→24 | florida-atlantic 21→45, san-diego-st 15→28, texas-am 24→27, utah-st 16→33 | 24 / 3.52 |
| 2024 | **houston → connecticut** | kansas 26→22 | new-mexico 22→34 | 12 / 1.04 |
| 2025 | duke | baylor 28→22, connecticut 30→20, marquette 27→23 | louisville 22→29, saint-marys 21→26, vcu 23→30 | 7 / 1.92 |
| 2026 | duke | iowa 27→25, ohio-st 29→24 | saint-louis 25→39, saint-marys 23→28 | 14 / 2.64 |

The pattern: programs with strong recent seasons enter, and one-year mid-majors leave. Examples are Belmont 2012,
Wofford 2019, Murray St 2022, Florida Atlantic 2023, and in 2021 (short COVID season, so the prior weighs most)
Colgate 10→76 and Loyola Chicago 8→28. Florida Atlantic 2023, a Final Four team, drops from 21 to 45.

### 2027 current top 25 (local games through 2026-12-06)

| Compared with | #1 | Entered | Left | Max / mean move |
|---|---|---|---|---|
| Stored (stale) | illinois | auburn 31→16, byu 38→20, iowa-st 29→11, tennessee 35→21, texas-am 28→24 | indiana 21→26, louisville 24→28, pittsburgh 20→39, saint-marys 23→36, usc 17→33 | 19 / 6.24 |
| **Fresh live solve** | illinois | auburn 28→16, gonzaga 32→15, michigan-st 30→17, tennessee 33→21 | indiana 17→26, oklahoma-st 13→32, pittsburgh 23→39, usc 20→33 | 19 / 5.88 |

For 2027:

- WAB vs stored: mean |Δ| 0.96, max 3.0.
- SOR top-50 overlap vs stored is 24/50. That overlap includes the staleness of the stored 2027 rows; no SOR was
  recomputed on the live config to separate the two.

### Champions

| Season | Champion | Full EM rank | Pre EM rank | Pre WAB | Full WAB | Full SOR rank |
|---|---|---|---|---|---|---|
| 2005 | north-carolina | 1 → 1 | **1 → 2** | 9.86 → 9.82 | 13.08 → 13.07 | **1 → 2** |
| 2006 | florida | **1 → 2** | 7 → 7 | 6.07 → 5.96 | 9.40 → 10.10 | 4 → 4 |
| 2007 | florida | 2 → 2 | 2 → 2 | 6.30 → 6.16 | 9.28 → 8.99 | 2 → 2 |
| 2008 | kansas | 1 → 1 | 1 → 1 | 9.62 → 8.52 | 13.55 → 12.96 | 1 → 1 |
| 2009 | north-carolina | 1 → 1 | 1 → 1 | 7.92 → 8.28 | 11.46 → 11.58 | 1 → 1 |
| 2010 | duke | 1 → 1 | 2 → 2 | 8.16 → 8.10 | 11.93 → 11.76 | 2 → 2 |
| 2011 | connecticut | **12 → 11** | 16 → 16 | 6.83 → 6.07 | 9.95 → 10.60 | **5 → 4** |
| 2012 | kentucky | 1 → 1 | 1 → 1 | 10.73 → 10.90 | 14.29 → 14.22 | 1 → 1 |
| 2013 | louisville | 1 → 1 | 3 → 3 | 8.76 → 8.91 | 12.34 → 12.37 | 1 → 1 |
| 2014 | connecticut | **17 → 19** | **25 → 24** | 4.42 → 4.27 | 9.36 → 9.30 | **5 → 6** |
| 2015 | duke | 3 → 3 | **6 → 5** | 10.44 → 10.42 | 14.17 → 14.03 | **3 → 2** |
| 2016 | villanova | 1 → 1 | **5 → 6** | 8.28 → 8.84 | 11.94 → 12.54 | 2 → 2 |
| 2017 | north-carolina | 3 → 3 | 3 → 3 | 7.00 → 7.66 | 11.21 → 11.01 | 3 → 3 |
| 2018 | villanova | 1 → 1 | 1 → 1 | 9.61 → 9.93 | 13.81 → 14.21 | **2 → 1** |
| 2019 | virginia | **2 → 1** | **2 → 1** | 10.76 → 10.86 | 14.90 → 14.66 | 1 → 1 |
| 2021 | baylor | 2 → 2 | **3 → 2** | 7.00 → 6.85 | 10.96 → 10.98 | **2 → 1** |
| 2022 | kansas | 3 → 3 | **5 → 6** | 9.76 → 10.51 | 12.67 → 12.56 | 1 → 1 |
| 2023 | connecticut | 1 → 1 | 6 → 6 | 4.64 → 4.87 | 8.12 → 8.08 | **8 → 6** |
| 2024 | connecticut | 1 → 1 | **2 → 1** | 9.87 → 10.66 | 13.60 → 14.13 | 1 → 1 |
| 2025 | florida | **2 → 3** | **2 → 4** | 10.70 → 10.47 | 15.17 → 14.76 | 1 → 1 |
| 2026 | michigan | 1 → 1 | **2 → 3** | 13.05 → 12.51 | 16.75 → 17.22 | 1 → 1 |

WAB and SOR over all teams, 2005–2026:

- WAB mean |Δ| is 0.2–1.4 per season, with a max of 3.2 (2021 pre).
- SOR top-50 overlap is 43–49 of 50.

## 5. Guards: before vs V

`guards.sh` ran on the V state, then again on the restored pre state. Outputs are in `out/*_before*` and
`out/*_v*`.

| Guard | Before | V | Flip |
|---|---|---|---|
| backtest_checklist (default): non-exempt champions 15/15 | 19/19 | **18/19** | **2013 Louisville 14/15, Elite Efficiency: pre-tournament off rank 15 → 17 (bar ≤ 16), def 2 → 1** |
| backtest_checklist `--exclude-reclassifying` | 19/19 | **18/19** | same |
| Checklist item champion pass (current 15) | Balanced Dominance 19/21, Elite Efficiency 19/21, Elite AdjEM 19/21 | 20/21, 18/21, 20/21 | 2011 UConn (exempt) passes Balanced Dominance and Elite AdjEM; Louisville fails Elite Efficiency |
| Candidate set | Elite Efficiency misses 2011/2014 UConn and 2015 Duke; SOS 12/21 | misses 2011/2014 UConn and 2013 Louisville; SOS 13/21 | 2015 Duke passes, Louisville fails; 2016 Villanova passes SOS |
| Champions' mean passed (current / candidate) | 14.38 / 12.14 | 14.43 / 12.19 | – |
| WAB item, champions | 20/21 (current), 19/21 (candidate) | same | none |
| Trapezoid audit: champions inside | 19/21 (out: 2011, 2014 UConn) | 19/21 (same two) | none |
| Trapezoid: Final Four inside | 45/84 | 46/84 | in: 2013 Syracuse, 2014 Wisconsin, 2022 Duke; out: 2005 Michigan St, 2013 Michigan |
| Power 30 closure (as-of SS vs stored pre, 2012–2026 excl. 2020) | max 0.38 (known 2012–13 snapshot drift) | **0.0000** in all 14 seasons | as-of solves follow config mode, so they now match stored exactly |
| NBA Landscape lines (`check_api_lines.py`) | 0 misplaced, ordered 23/23 | identical | none (NBA untouched) |
| WAB bars on champions (Crystal Ball 4.6 at 32+ games; checklist 3.45 / 5) | UConn 2023 pre 4.64, UConn 2014 4.42 | 4.87, 4.27 | none: 2023 stays above 4.6; 2014 is exempt and below either way |

**The flip that matters is Louisville 2013.** The memory rule "every non-UConn-2011/2014 champion must be 15/15"
would break, both in the backtest and on the site: `api/crystal_ball_views.py` uses the same offensive bar ≤ 16,
with defense ≤ 45. There are two ways to fix it:

- move the offensive bar to 17, which needs a re-check of the field and tourney rates; or
- not recompute history (Section 6).

## 6. Prod rollout: decision, then exact commands

### Option A (recommended): V from 2027 on; 2005–2026 untouched

- **It matches what P1 validated.** P1 built 2027's prior from the stored live finals of 2024–2026, so this is the
  validated configuration exactly. Recomputing history in order instead builds each season's prior from
  V-recomputed finals, which differ from the live finals by about 2 points. That chained setup was not validated.
- **No checklist or trapezoid flips.** History keeps the ratings the Crystal Ball thresholds were tuned on.
- **Small and quick to undo.** On prod the chain is one season (about 1 min locally) and the restore covers one
  season's rows.
- **Cost: one inconsistency.** History stays "model 1.0 ratings". A season page for 2026 and one for 2027 will be
  made with different priors. Option B can follow later, once the checklist is re-tuned.

### Option B: full history 2005→2027

This is what the dry run did. It takes about 72 min of chain time locally; prod has fewer cores, so plan for up to
about 2 h. It needs a decision on the Louisville 2013 flip first.

### Command order (prepare-only; run nothing until you say go)

All commands are on sands.usu.edu in `/opt/macfax`. Times avoid the nightly (it holds the lock about 10:00–11:00
UTC).

The commands below set two variables: `PSQL` (database shell) and `M` (manage.py). Run them in one shell session,
in order. If the session drops, set both again before continuing:

```bash
PSQL="docker compose exec -T db sh -c 'exec psql -X -q -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\" \"\$@\"' psql"   # "$@" passes -At on to psql
M="docker compose exec -T backend python manage.py"
```

**0. Before anything** (local)

```bash
fab lock-status                    # must be free; not inside 10:00-11:00 UTC
fab pipeline-log                   # last nightly OK
```

Deploying main ships 32 commits since 3dbabef, the last prod commit I know of; check the real prod SHA first.
Those commits contain:

- backend only, no web changes;
- the P1 backtest code;
- the CFB L1/ingest code plus migration `cfb 0006_coach_season`;
- this branch's `core 0088`.

**1. Deploy** (local; mode stays `projection`, so ratings do not change)

```bash
fab deploy --expect <main sha after merge> > ~/macfax-runs/rollout-v/deploy.log 2>&1; tail -40 ~/macfax-runs/rollout-v/deploy.log
```

- Then check the API (`/api/rankings/?season=2027` returns 200).
- On a 502, run `nginx -t` and then a graceful swag reload, under the standing OK.
- On the server, confirm the migration and the mode:

```bash
docker compose exec -T backend python manage.py showmigrations core | tail -3   # 0088 [X]
docker compose exec -T backend python manage.py set_ratings_prior               # "projection"
```

**2. Backup** (server, `/opt/macfax`; check `df -h /opt/macfax` against the 10 GB floor first)

```bash
mkdir -p backups/rollout-v
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' > backups/rollout-v/pre-rollout-v.dump
ls -la backups/rollout-v/pre-rollout-v.dump                                          # non-empty
PSQL="$PSQL" bash docs/model_status/evidence/N1/R_prep/make_restore.sh > backups/rollout-v/restore_v.sql
tail -2 backups/rollout-v/restore_v.sql                                              # ...; COMMIT;
eval "$PSQL" -At < docs/model_status/evidence/N1/R_prep/fingerprint.sql > backups/rollout-v/fingerprint_pre.txt
cat backups/rollout-v/fingerprint_pre.txt
```

**3. Switch and recompute, under the lock** (server)

Option A:

```bash
ops/prod-lock.sh run "spencer/rollout-v" -- sh -c '
  docker compose exec -T backend python manage.py set_ratings_prior --mode last_seasons &&
  RUN="docker compose exec -T backend python manage.py" bash docs/model_status/evidence/N1/R_prep/v_chain.sh backups/rollout-v/chain 2027 2027'
```

Option B: the same command with `2005 2027` in place of `2027 2027`. Start it at or after 11:15 UTC.

Then check `backups/rollout-v/chain/summary.txt`: every step should show rc=0 and the last line should be
`ALL DONE`.

**4. Verify** (server)

```bash
eval "$PSQL" -At < docs/model_status/evidence/N1/R_prep/fingerprint.sql   # ratings/game md5 changed, mode last_seasons
docker compose exec -T backend python manage.py set_ratings_prior          # "last_seasons", model version 2.0
```

- Spot-check the API: the `/ncaa` rankings and one team page, where the 2027 top 25 should be close to Section 4's
  fresh-solve column given newer games.
- Option B only: also run `backtest_checklist` and expect the same 18/19.
- After the next nightly, check:
  - `fab pipeline-log` shows OK;
  - new `PredictionSnapshot` rows have `model_version='2.0'`;
  - the validation summary page shows 2.0, with few samples at first.

**5. Downstream that is not in the chain**

- `compute_ncaa_player_impact` (W.Add reads team adj_o/adj_d): runs in `update_ncaa_players`, so wait for the next
  players run, or run it under the lock for 2027.
- Power 30 stored rankings: the next weekly `compute_power_rankings` picks V up.
- The `use_bpr_prior` field in the résumé output will read 0 under V. It is a label only; the follow-up is to
  record `prior_mode` there instead.

### Rollback (server, under the lock)

```bash
ops/prod-lock.sh run "spencer/rollout-v-rollback" -- sh -c '
  docker compose exec -T db sh -c "psql -X -q -v ON_ERROR_STOP=1 -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\"" < backups/rollout-v/restore_v.sql'
eval "$PSQL" -At < docs/model_status/evidence/N1/R_prep/fingerprint.sql | diff - backups/rollout-v/fingerprint_pre.txt && echo RESTORED
```

- The restore sets `adj_prior_mode` back to `projection` in the same transaction.
- It aborts and changes nothing if new ratings or national-average rows exist that the capture lacks. In that case,
  run `set_ratings_prior --mode projection` and rerun the nightly chain for 2027.
- Locally the restore took 8.6 s; there is no deploy rollback, because code 2.0 with mode `projection` is the old
  model.
- If a nightly ran between the chain and the rollback, its 2027 rows (from newer games) are overwritten with the
  pre-chain values. Rerun `update_ncaa_teams` for 2027, or wait for the next nightly.
- Any 2.0 snapshots written meanwhile stay tagged 2.0 and are excluded from the 1.0 summaries.

## Addendum 2026-12-18: season guard

V applies only to seasons >= `PipelineConfig.ADJ_PRIOR_V_FIRST_SEASON` (2027, a class constant, no migration).
`compute_adjusted_ratings` solves an earlier season with the projection path, whatever `adj_prior_mode` or
`--prior-mode` say, and prints `Season guard: ...`. So switching the mode cannot change 2005–2026 even if a past
season is recomputed, and the full-history chain (Option B) is no longer reachable from the mode alone.

- **Test (local data, full-season no-write solves, every solved rating and prior term, byte compare of the
  dump from `guard_snap.py`):**

| Solve | Before the guard | After the guard |
|---|---|---|
| 2026, projection | `c7a21d9a…` | `c7a21d9a…` (same) |
| 2026, `--prior-mode last_seasons` | `06ef3b7e…` (differs) | `c7a21d9a…` = the projection solve |
| 2027, `--prior-mode last_seasons` | `5cb24a68…` | `5cb24a68…` (same) |

- Unit tests (`test_ratings_prior_v`, 7 new): config mode, `--prior-mode`, season given as text, the boundary season,
  `--no-bpr-prior`, and the stored rows of a full solve are identical in either mode for a guarded season. They fail
  with the guard removed. Full suite 2084 tests, exit 0.
- `guard_check.py` is the read-only check for prod (`manage.py shell < guard_check.py`) after the switch. It compares with max |diff| ≤ 1e-9, not a hash: on prod the first (hash) version failed on float noise of about 1e-13 (`../rollout/README.md`).
- Not covered: `ratings_model_version` (hence the 1.0/2.0 tag on snapshots and validation summaries) still follows
  the global mode, not the season. A snapshot or summary command run for a past season in V mode would tag it 2.0.
  `v_closure.py` passes `prior_mode="last_seasons"` for past seasons and would now get the projection solve there;
  it is the record of the earlier run, not a rerunnable check.

## Files

| File | What |
|---|---|
| `v_closure.py` | Production V vs P1 numpy solve, as-of and full season, plus deviations |
| `control_drift.py` | Live config recomputed vs stored (2005–2027, full + pre) |
| `v_chain.sh` | Season-ordered chain (prod and local) |
| `v_diff.py` | After vs before backup and vs a fresh live solve: ΔAdjEM, top-25, WAB, SOR, champions |
| `guards.sh`, `p30_closure.py` | Checklist (both modes), Power 30 closure, trapezoid audit and NBA lines against a local API |
| `make_restore.sh`, `fingerprint.sql` | Rollback kit and fingerprints |
| `guard_snap.py`, `guard_check.py` | Season-guard solve dump (byte compare) and the prod read-only check |
| `out/` | Outputs of the runs above (see `../sources.md`) |
