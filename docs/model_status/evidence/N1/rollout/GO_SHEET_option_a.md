# Go-sheet: V (last-seasons prior) on prod, Option A (2027 only)

**Prepare-only.** Nothing here has been run on prod. Run each step yourself, in order, and stop where it says STOP.
Written 2026-12-18 for main **277ff23ba20459b00e68d90f888be7acee5fda91** (`--expect 277ff23`), prod now at **3dbabef8**.
Updated the same day: the **season guard** (V applies only to seasons >= 2027; commit 277ff23 replaces d8b5b65 as the deploy SHA; the other commits between the two are docs-only CFB research). The guard check is new step 2.4b; step 1.8 checks the constant arrived.

- **[L]** = on the laptop, in `~/Workspace/macfax` (uses `fab`).
- **[S]** = on the server: `ssh -p 42222 macfax@sands.usu.edu`, then `cd /opt/macfax`. Stay in that directory; every relative path below assumes it.
- Do not push anything to main before Stage 1 is done: `--expect 277ff23` refuses if origin/main has moved. This sheet is kept out of git for that reason.
- Times: keep Stage 2 outside **09:30–11:15 UTC** (the nightly holds the lock about 10:00–11:00). Stage 1 can run any time the lock is free, but a nightly between its two captures makes `rankings_2027` differ (see 1.8).

## What was tested locally (rehearsal of exactly these scripts)

On the local copy (rehearsal at main d8b5b65, before the guard; local games through 2026-12-06), with the same scripts and a local API. The guard (277ff23) was tested separately, see the last rows:

| Step | Result |
|---|---|
| `s1_capture.sh pre` twice, diff | identical |
| `s2_backup.sh` (no dump) | 20 MB: restore SQL 18.6 MB, 2027 ratings CSV, config, snapshots, pre rankings; fingerprints = the 5 lines below |
| `s2_switch.sh` | mode switched, 2027 chain **67 s**, 10 steps all rc 0 |
| `s2_verify.py` | passed; numbers quoted in 2.3 |
| `s2_rollback.sh` / `restore_v.sql` | **3.5 s**; fingerprints equal the pre state; mode back to `projection` |
| Season guard, full-season no-write solves with the mode at `last_seasons` | **2026 identical to today's projection solve** (same hash of every rating and prior term); 2025 the same; **2027 identical to the pre-guard V solve** (the rehearsal numbers above stand). Without the guard 2026 differed. |
| `s2_guard.py` (new step 2.4b), mode flipped to `last_seasons` and back | `2026: IDENTICAL`, `2025: IDENTICAL`, `2027: V APPLIES`, `S2 GUARD OK`; mode restored to `projection` |
| Full suite on 277ff23 | 2084 tests, exit 0 (7 new guard tests; they fail with the guard removed) |

Not testable locally, so check them in the first steps: ssh/`docker compose` wrappers, `python3` and `curl` on the server host, the real `df`, the redis/swag behaviour.
Local numbers are indicative only: prod has games after 12-06 and a fresher stored 2027 than my local copy.

## What users will see (Stage 2 only; Stage 1 changes nothing visible)

- **2027 rankings and team pages reorder.** Rehearsal moves, in a stale local "before": Florida 15→5, Iowa St 29→12, Auburn 31→16, BYU 38→20, Tennessee 35→21; Nebraska 9→23, Virginia 11→22. Mean |ΔAdjEM| about 2.9, max about 10.
- **The Validation page loses its 2027 season numbers for a few days.** The API now returns only model-2.0 summaries, and none exist until 2.0 forecasts are made and games finish. `weekly` and `recent-games` are not filtered by version and keep showing.
- Rankings API is cached 5 minutes and matchup responses 30 minutes, so the public site lags the switch by up to that long. `s2_verify.py` bypasses the cache.
- 2005–2026 do not change. With the season guard, `compute_adjusted_ratings` solves any season before 2027 with the projection prior whatever the mode is, so even a recompute of a past season gives today's numbers (it prints `Season guard: ...`). One gap: the 1.0/2.0 *version tag* still follows the mode, not the season, so do not run `snapshot_predictions` or `compute_validation_summaries` for a past season while the mode is `last_seasons` (they would tag it 2.0).
- W.Add (player impact) and the stored Power 30 pick V up at their next scheduled runs.

---

# STAGE 1: deploy main 277ff23 (mode stays `projection`; ratings and API must not change)

### 1.1 [L] Lock free, right commit

```bash
fab lock-status
git fetch origin && git rev-parse origin/main
date -u
```

Expect: `free`; `277ff23ba20459b00e68d90f888be7acee5fda91`; a UTC time outside 09:30–11:15 if you plan to go on to Stage 2 the same day.
If `HELD` with a holder: wait (do not break it). If origin/main is a different SHA: stop and tell me.

### 1.2 [S] Confirm what prod is running

```bash
cd /opt/macfax
git rev-parse HEAD
git log -1 --format='%h %ci %s'
git status --short | head
docker compose ps
df -h /opt/macfax | tail -1
command -v python3 curl
```

Expect: a SHA starting `3dbabef8`; empty `git status` (a deploy `reset --hard`s, so any local edit would be lost: tell me if there are some); five services (db, redis, backend, scheduler, web) `Up`; at least 10 GB free (the deploy builds images); two paths printed for python3 and curl.
**If HEAD is not `3dbabef8…`: stop.** Something else was deployed; I will redo the commit list from the real SHA.

### 1.3 [S] Install the helper scripts (new files in `backups/rollout-v/`, nothing existing is touched)

```bash
mkdir -p backups/rollout-v
cat > backups/rollout-v/s1_capture.sh <<'GOSHEET_EOF'
#!/bin/bash
# Stage 1 capture, read-only: fingerprints of everything the V chain writes (+ snapshots) and the API bodies that
# must not change when only code is deployed.  Usage (in /opt/macfax): bash backups/rollout-v/s1_capture.sh pre|post
set -eu -o pipefail
L=${1:?label: pre or post}
D=backups/rollout-v/stage1/$L
mkdir -p "$D"
BASE=${BASE:-https://macfax.usu.edu}
PSQL=${PSQL:-"docker compose exec -T db sh -c 'exec psql -X -q -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\" \"\$@\"' psql"}
eval "$PSQL" -At <<'SQL' | sort > "$D/fingerprint.txt"
SELECT 'ratings<=2026', count(*), md5(string_agg(t::text, '|' ORDER BY t.id)) FROM core_teamseasonratings t JOIN core_season s ON s.id = t.season_id WHERE s.year <= 2026
UNION ALL SELECT 'ratings2027', count(*), md5(string_agg(t::text, '|' ORDER BY t.id)) FROM core_teamseasonratings t JOIN core_season s ON s.id = t.season_id WHERE s.year = 2027
UNION ALL SELECT 'nationalaverages', count(*), md5(string_agg(t::text, '|' ORDER BY t.id)) FROM core_nationalaverages t
UNION ALL SELECT 'teamgamestats.game_*', count(*), md5(string_agg(t.id || ':' || coalesce(t.game_adj_o::text, '') || ':' || coalesce(t.game_adj_d::text, '') || ':' || coalesce(t.game_value::text, ''), '|' ORDER BY t.id)) FROM core_teamgamestats t
UNION ALL SELECT 'predictionsnapshot', count(*), md5(string_agg(t.id || ':' || t.model_version, '|' ORDER BY t.id)) FROM validation_predictionsnapshot t;
SQL
# rankings are cached for 5 minutes (cache_page): a throwaway query parameter makes the key unique, so the body is the live one
NC=$(date +%s)
get() { curl -fsS --max-time 90 "$BASE$1" | python3 -m json.tool --sort-keys > "$D/$2.json"; }
get '/api/seasons/' seasons
get "/api/rankings/?season=2027&sort=adj_em&dir=desc&nocache=$NC" rankings_2027
get "/api/rankings/?season=2026&sort=adj_em&dir=desc&nocache=$NC" rankings_2026
get '/api/validation/summary/?season=2027' validation_summary_2027
echo "captured $L at $(date -u +%FT%TZ):"; cat "$D/fingerprint.txt"; wc -c "$D"/*.json
echo "S1 CAPTURE $L OK"
GOSHEET_EOF

cat > backups/rollout-v/s2_backup.sh <<'GOSHEET_EOF'
#!/bin/bash
# Stage 2 backup, read-only; run it under the lock (prod-lock.sh run) so nothing writes while it reads.
# In /opt/macfax: bash backups/rollout-v/s2_backup.sh     (FULL_DUMP=0 skips the full pg_dump)
set -eu -o pipefail
B=backups/rollout-v/stage2
mkdir -p "$B"
BASE=${BASE:-https://macfax.usu.edu}
PSQL=${PSQL:-"docker compose exec -T db sh -c 'exec psql -X -q -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\" \"\$@\"' psql"}
FULL_DUMP=${FULL_DUMP:-1}
FLOOR_GB=${FLOOR_GB:-10}
KIT=docs/model_status/evidence/N1/R_prep
copy() { eval "$PSQL" <<< "\\copy ($1) to stdout csv header" > "$B/$2"; }

avail=$(df -BG --output=avail . | tail -1 | tr -dc 0-9)
echo "disk: ${avail} GB free (floor ${FLOOR_GB})"
[ "$avail" -ge "$FLOOR_GB" ] || { echo "ABORT: below the ${FLOOR_GB} GB floor" >&2; exit 1; }

echo "backup started $(date -u +%FT%TZ)" > "$B/started.txt"
eval "$PSQL" -At < "$KIT/fingerprint.sql" | sort > "$B/fingerprint_pre.txt"
PSQL="$PSQL" bash "$KIT/make_restore.sh" > "$B/restore_v.sql"
tail -n 1 "$B/restore_v.sql" | grep -qx 'COMMIT;' || { echo "ABORT: restore_v.sql does not end in COMMIT;" >&2; exit 1; }
copy "select r.* from core_teamseasonratings r join core_season s on s.id = r.season_id where s.year = 2027 order by r.id" ratings_2027.csv
copy "select * from core_pipelineconfig order by id" pipelineconfig.csv
copy "select * from validation_predictionsnapshot order by id" predictionsnapshot.csv
eval "$PSQL" -At > "$B/snapshot_counts.txt" <<'SQL'
select 'snapshots', model_version, count(*), max(id), count(locked_at) from validation_predictionsnapshot group by model_version order by model_version;
select 'summaries', model_version, count(*) from validation_validationsummary group by model_version order by model_version;
SQL
curl -fsS --max-time 90 "$BASE/api/rankings/?season=2027&sort=adj_em&dir=desc&nocache=$(date +%s)" | python3 -m json.tool --sort-keys > "$B/rankings_2027_pre.json"
if [ "$FULL_DUMP" = 1 ]; then
  size_gb=$(( $(eval "$PSQL" -At <<< "select pg_database_size(current_database())") / 1073741824 + 1 ))
  [ $(( avail - size_gb )) -ge "$FLOOR_GB" ] || { echo "ABORT: a full dump (<= ${size_gb} GB) would leave under ${FLOOR_GB} GB; rerun with FULL_DUMP=0 or free space" >&2; exit 1; }
  docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' > "$B/pre-rollout-v.dump"
fi
ls -la "$B"
cat "$B/fingerprint_pre.txt" "$B/snapshot_counts.txt"
echo "S2 BACKUP OK $(date -u +%FT%TZ)"
GOSHEET_EOF

cat > backups/rollout-v/s2_switch.sh <<'GOSHEET_EOF'
#!/bin/bash
# Stage 2 switch + 2027 chain; run it under the lock (prod-lock.sh run).  In /opt/macfax:
#   bash backups/rollout-v/s2_switch.sh
# Stops at the first failure (set -e); a failed chain leaves the mode at last_seasons: see the rollback section.
set -eu
M=${M:-"docker compose exec -T backend python manage.py"}
KIT=docs/model_status/evidence/N1/R_prep
B=backups/rollout-v/stage2
$M set_ratings_prior < /dev/null
$M set_ratings_prior --mode last_seasons < /dev/null
RUN="$M" bash "$KIT/v_chain.sh" "$B/chain" 2027 2027
cat "$B/chain/summary.txt"
grep -q 'ALL DONE' "$B/chain/summary.txt" || { echo "CHAIN DID NOT FINISH" >&2; exit 1; }
! grep -v ' rc=0 ' "$B/chain/summary.txt" | grep -q ' rc=' || { echo "A CHAIN STEP FAILED (rc != 0)" >&2; exit 1; }
$M set_ratings_prior < /dev/null
echo "S2 SWITCH OK $(date -u +%FT%TZ)"
GOSHEET_EOF

cat > backups/rollout-v/s2_verify.py <<'GOSHEET_EOF'
#!/usr/bin/env python3
"""Stage 2 verification (read-only). In /opt/macfax: python3 backups/rollout-v/s2_verify.py [BASE_URL]

Checks the live 2027 rankings API after the V chain: AdjEM = AdjO - AdjD, mean AdjEM ~ 0, the top 25 against the
local dry run (local games through 2026-12-06; prod has later games, so expect most, not all, to match), and
the move against the pre-switch rankings saved by s2_backup.sh. Exit 1 on a hard failure."""
import json, sys, time, urllib.request
BASE = sys.argv[1] if len(sys.argv) > 1 else "https://macfax.usu.edu"
PRE = "backups/rollout-v/stage2/rankings_2027_pre.json"
# Local rehearsal of exactly this stage (2027-only chain on the stored 2024-26 finals, local games through 2026-12-06), in order.
DRY_RUN_TOP25 = ("illinois houston duke kansas florida vanderbilt arizona st-johns utah-st connecticut miami-fl iowa-st "
                 "texas-tech ucla gonzaga auburn michigan-st texas iowa byu tennessee virginia nebraska texas-am mississippi").split()

def get(path):
    with urllib.request.urlopen(BASE + path, timeout=90) as r:
        return json.load(r)

def rows(d):
    return d["results"] if isinstance(d, dict) and "results" in d else d

hard = []
# rankings are cached for 5 minutes; a fresh query parameter gives a new cache key, so this is the live body
now = rows(get(f"/api/rankings/?season=2027&sort=adj_em&dir=desc&nocache={int(time.time())}"))
n = len(now)
ident = max(abs(r["adj_em"] - (r["adj_o"] - r["adj_d"])) for r in now)
mean_em = sum(r["adj_em"] for r in now) / n
mean_o = sum(r["adj_o"] for r in now) / n
mean_d = sum(r["adj_d"] for r in now) / n
top = [r["team_slug"] for r in sorted(now, key=lambda r: -r["adj_em"])[:25]]
overlap = len(set(top) & set(DRY_RUN_TOP25))
print(f"teams {n}; max |AdjEM-(AdjO-AdjD)| {ident:.5f}; mean AdjEM {mean_em:+.3f} (O {mean_o:.2f}, D {mean_d:.2f})")
print(f"top 25 overlap with the local rehearsal: {overlap}/25; #1 {top[0]}, #2 {top[1]}, #3 {top[2]}")
if ident > 0.001: hard.append("AdjEM != AdjO - AdjD")
if abs(mean_em) > 0.25: hard.append("mean AdjEM is not near 0")
if overlap < 15: hard.append("top-25 overlap with the rehearsal under 15")
try:
    pre = rows(json.load(open(PRE)))
except FileNotFoundError:
    pre = None
if pre:
    prank = {r["team_slug"]: i + 1 for i, r in enumerate(sorted(pre, key=lambda r: -r["adj_em"]))}
    pmean = sum(r["adj_em"] for r in pre) / len(pre)
    moved = [(t, prank.get(t), i + 1) for i, t in enumerate(top)]
    print(f"pre-switch mean AdjEM {pmean:+.3f}; top-25 teams with rank before -> now:")
    print("  " + ", ".join(f"{t} {b}->{a}" for t, b, a in moved))
    newest = max(r["computed_at"] for r in now); oldest_pre = max(r["computed_at"] for r in pre)
    print(f"computed_at newest now {newest} vs before {oldest_pre}")
    if newest <= oldest_pre: hard.append("ratings were not recomputed (computed_at unchanged)")
v = get("/api/validation/summary/?season=2027")
print(f"validation summary: model_version {v['model_version']}, {len(v['summaries'])} summary rows (empty until 2.0 forecasts are scored)")
if v["model_version"] != "2.0": hard.append("validation API not on model 2.0")
if hard:
    print("FAIL: " + "; ".join(hard)); sys.exit(1)
print("S2 VERIFY OK")
GOSHEET_EOF

cat > backups/rollout-v/s2_rollback.sh <<'GOSHEET_EOF'
#!/bin/bash
# Stage 2 rollback R1: put back every column the V chain writes (ratings, national averages, game values, WAB) and
# the mode, from the stage 2 backup.  Run it under the lock.  In /opt/macfax:
#   ops/prod-lock.sh run "spencer/rollout-v-rollback" -- bash backups/rollout-v/s2_rollback.sh
set -eu -o pipefail
B=backups/rollout-v/stage2
KIT=docs/model_status/evidence/N1/R_prep
PSQL=${PSQL:-"docker compose exec -T db sh -c 'exec psql -X -q -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\" \"\$@\"' psql"}
M=${M:-"docker compose exec -T backend python manage.py"}
eval "$PSQL" -v ON_ERROR_STOP=1 < "$B/restore_v.sql"
eval "$PSQL" -At < "$KIT/fingerprint.sql" | sort | diff - "$B/fingerprint_pre.txt"
echo "fingerprints equal the pre-switch backup"
$M set_ratings_prior < /dev/null | grep -q 'adj_prior_mode=projection' || { echo "MODE IS NOT projection" >&2; exit 1; }
$M set_ratings_prior < /dev/null
echo "S2 ROLLBACK OK $(date -u +%FT%TZ)"
GOSHEET_EOF

cat > backups/rollout-v/s2_guard.py <<'GOSHEET_EOF'
# Season guard check (read-only, writes nothing): run in the backend container after the switch, with the
# mode at last_seasons:  docker compose exec -T backend python manage.py shell < backups/rollout-v/s2_guard.py
# A full-season no-write solve of a past season must be identical (same hash of every solved rating and
# prior term) whether the mode is last_seasons (config) or projection (--prior-mode); 2027 must use V.
import hashlib, io, json
from django.core.management import call_command
from ncaa.models import PipelineConfig
from ncaa.management.commands.compute_adjusted_ratings import Command

cfg = PipelineConfig.get_config()
first = PipelineConfig.ADJ_PRIOR_V_FIRST_SEASON
print(f"guard check: adj_prior_mode={cfg.adj_prior_mode}; V first season {first}")
bad = []
if cfg.adj_prior_mode != "last_seasons":
    bad.append("mode is not last_seasons: run this after the switch")
if first != 2027:
    bad.append(f"ADJ_PRIOR_V_FIRST_SEASON is {first}, expected 2027 (wrong code deployed?)")


def solve(year, **kw):
    c, out = Command(), io.StringIO()
    call_command(c, season=year, no_write=True, stdout=out, **kw)
    blob = json.dumps({"s": {str(k): v for k, v in sorted(c.solved.items())},
                       "t": {str(k): list(v) for k, v in sorted(c.team_terms.items())}}, sort_keys=True, default=repr)
    return c.prior_mode, hashlib.sha256(blob.encode()).hexdigest()[:16], "Season guard:" in out.getvalue(), len(c.solved)


for year in (2026, 2025):
    mode_cfg, h_cfg, said, n = solve(year)                               # the config mode (last_seasons)
    mode_proj, h_proj, _, _ = solve(year, prior_mode="projection")       # what the solve was before V
    ok = (mode_cfg == mode_proj and h_cfg == h_proj and said and mode_cfg != "last_seasons")
    print(f"{year}: config mode -> prior {mode_cfg}, hash {h_cfg}; --prior-mode projection -> {mode_proj}, "
          f"hash {h_proj}; guard message {said}; {n} teams; {'IDENTICAL' if ok else 'DIFFERENT'}")
    if not ok:
        bad.append(f"{year}: guarded solve differs from the projection solve")

mode27, h27, said27, n27 = solve(2027)
_, h27p, _, _ = solve(2027, prior_mode="projection")
ok27 = mode27 == "last_seasons" and not said27 and h27 != h27p
print(f"2027: config mode -> prior {mode27}, hash {h27}; projection hash {h27p}; guard message {said27}; "
      f"{n27} teams; {'V APPLIES' if ok27 else 'WRONG'}")
if not ok27:
    bad.append("2027 does not use V (or equals the projection solve)")
print("S2 GUARD FAILED: " + "; ".join(bad) if bad else "S2 GUARD OK")
GOSHEET_EOF
ls -la backups/rollout-v
```

Expect: six files listed (`s1_capture.sh`, `s2_backup.sh`, `s2_switch.sh`, `s2_verify.py`, `s2_rollback.sh`, `s2_guard.py`), each non-empty.
`git status` on the server will list `backups/` as untracked (or ignore it): harmless.

### 1.4 [S] Baseline before the deploy, and the migrations as they stand

```bash
bash backups/rollout-v/s1_capture.sh pre
for a in core cfb; do docker compose exec -T backend python manage.py showmigrations $a < /dev/null | tail -2; done
```

Expect: the capture prints

```
captured pre at <UTC time>:
nationalaverages|<n>|<md5>
predictionsnapshot|<n>|<md5>
ratings2027|365|<md5>
ratings<=2026|<n>|<md5>
teamgamestats.game_*|<n>|<md5>
<byte counts for rankings_2026.json, rankings_2027.json, seasons.json, validation_summary_2027.json>
S1 CAPTURE pre OK
```

(`ratings2027` should be 365, the D-I count; the others are prod's real counts.) The two `showmigrations` tails show `[X] 0086_game_play` and `[X] 0087_game_play_slim_indexes` for `core`, and `[X] 0004_play_check_flag_cause` and `[X] 0005_play_check_flag_evidence` for `cfb`, with no `0088` or `0006` yet.
If the capture fails with a JSON error, the API is down already: stop.

### 1.5 [L] Last nightly healthy

```bash
fab pipeline-log -n 2
```

Expect: the latest run `rc=0` with all steps `rc=0`. If it failed, tell me before deploying.

### 1.6 [L] Deploy

```bash
fab deploy --expect 277ff23 > ~/macfax-runs/rollout-v/deploy.log 2>&1; echo "rc=$?"; tail -40 ~/macfax-runs/rollout-v/deploy.log
```

(Output goes to a file, never into a pipe like `head`: a closed pipe can kill the deploy mid-way.)

Expect, in the log, in this order:

```
── prod lock taken (...)
── guard: no manage.py commands running
── git pull ──────────────────────────────
── origin/main 277ff23ba204 (as expected)
── docker compose build ──────────────────
── docker compose up -d ──────────────────
── reload swag (proxy) ───────────────────
   swag reloaded
── health check ──────────────────────────
   https://macfax.org/ 200
   https://macfax.usu.edu/api/seasons/ 200
✓ Deploy complete
── prune old macfax images and build cache ──
── prod lock released
```

and `rc=0`. It takes a few minutes (image build). The backend container runs `migrate` as it starts, so migrations apply during `up -d`.

If it stops early:

| Message | Meaning | Do |
|---|---|---|
| `Refused: the prod write lock is held by another session` | someone has the lock | wait; do not break it |
| `Deploy refused: origin/main is X, not the expected 277ff23` | something was pushed | stop, tell me |
| `Deploy refused: wait for them to finish, or pass --force` | a `manage.py` job runs in the backend container | wait until it ends; do not use `--force` |
| `Deployed, but the swag reload failed` or `... health check failed: ... 502` | proxy holds an old container IP | go to 1.7 |

### 1.7 [L] API check, and the standing swag OK

```bash
for u in "https://macfax.usu.edu/api/seasons/" "https://macfax.usu.edu/api/rankings/?season=2027&search=illinois" "https://macfax.org/"; do
  curl -s -o /dev/null -w "%{http_code}  $u\n" --max-time 30 "$u"; done
```

Expect three lines starting `200`. (The deploy already reloads swag and checks 200 itself; this is the independent check. Server-rendered web pages stay 200 during a proxy fault, so the API URLs are the ones that matter.)

**Only if an API line is 502** (standing OK from 2026-12-02, jaym agreed): first `nginx -t`, and reload only if it passes.

```bash
ssh -p 42222 macfax@sands.usu.edu 'docker exec swag nginx -t && docker exec swag nginx -s reload'
```

Expect `nginx: configuration file /etc/nginx/nginx.conf test is successful`, then no output from the reload; rerun the loop: 200s. **If `nginx -t` fails: do not reload**; copy me the error (it can be another app's config).

### 1.8 [S] Verify: code, migrations, mode, ratings and API unchanged

```bash
cd /opt/macfax
git rev-parse HEAD
docker compose ps
docker compose exec -T backend python manage.py shell -c 'from ncaa.models import PipelineConfig as P; print("V first season", P.ADJ_PRIOR_V_FIRST_SEASON)' < /dev/null
for a in core cfb; do docker compose exec -T backend python manage.py showmigrations $a < /dev/null | tail -2; done
docker compose exec -T backend python manage.py set_ratings_prior < /dev/null
bash backups/rollout-v/s1_capture.sh post
diff -r backups/rollout-v/stage1/pre backups/rollout-v/stage1/post && echo IDENTICAL
docker compose logs --tail=20 scheduler 2>&1 | grep -ci traceback
```

Expect:

```
277ff23ba20459b00e68d90f888be7acee5fda91
... five services Up (backend, web, scheduler recently created)
V first season 2027
 [X] 0087_game_play_slim_indexes
 [X] 0088_pipelineconfig_adj_prior_v          (last two lines for core)
 [X] 0005_play_check_flag_evidence
 [X] 0006_coach_season                        (last two lines for cfb)
current: adj_prior_mode=projection (model 1.0); seasons=3 rho=0.5 K0=6 G=90 floor=0; use_bpr_prior=<as before> bpr_prior_decay_games=<as before>
... S1 CAPTURE post OK
IDENTICAL
0
```

The first value after `current:` must be `projection (model 1.0)`; the last two fields are the existing config and may differ from my local copy.
`IDENTICAL` means the ratings, national averages, game values, snapshots, rankings (2026 and 2027), seasons and validation summary are byte-for-byte what they were before the deploy.

If `diff` shows differences: a nightly ran between the two captures. Then only these must still be identical: `ratings<=2026` in `fingerprint.txt`, `rankings_2026.json`, `seasons.json`. Check:

```bash
diff <(grep '^ratings<=2026' backups/rollout-v/stage1/pre/fingerprint.txt) <(grep '^ratings<=2026' backups/rollout-v/stage1/post/fingerprint.txt) && echo HISTORY-IDENTICAL
diff backups/rollout-v/stage1/pre/rankings_2026.json backups/rollout-v/stage1/post/rankings_2026.json && echo 2026-IDENTICAL
```

and `fab pipeline-log -n 1` [L] should show that nightly `rc=0`.

### 1.9 STOP

Report 1.2 (SHA), 1.6 (rc and the log tail), 1.7 (three codes), 1.8 (output). Stage 2 starts only on your go in chat.

---

# STAGE 2: switch to V for 2027 (backup, switch, 2027 chain, verify)

Prerequisite: every Stage 1 check passed, and it is outside 09:30–11:15 UTC. Each command below runs under the lock; a held lock makes it print `prod lock is held:` plus the holder and exit 3 without doing anything.

### 2.1 [L] Lock, nightly state

```bash
fab lock-status
fab pipeline-log -n 1
date -u
```

Expect `free`; last run `rc=0` and finished (so the next nightly is hours away); a UTC time outside 09:30–11:15.

### 2.2 [S] Backup (under the lock)

```bash
cd /opt/macfax
ops/prod-lock.sh run "spencer/rollout-v-backup" -- bash backups/rollout-v/s2_backup.sh > backups/rollout-v/stage2-backup.log 2>&1; echo "rc=$?"; tail -30 backups/rollout-v/stage2-backup.log
tail -n 1 backups/rollout-v/stage2/restore_v.sql
```

Expect `rc=0`, and in the log:

```
disk: <N> GB free (floor 10)
total ...
  fingerprint_pre.txt        (5 lines)
  pipelineconfig.csv         (the config row)
  predictionsnapshot.csv     (all snapshots)
  pre-rollout-v.dump         (full pg_dump -Fc; the local copy was 584 MB)
  rankings_2027_pre.json     (live API body, the "before")
  ratings_2027.csv           (the 2027 ratings rows)
  restore_v.sql              (~19 MB; the rollback)
  snapshot_counts.txt, started.txt
nationalaverages|<n>|<md5>
pipelineconfig.adj_prior_mode|1|projection
teamgamestats.game_*|<n>|<md5>
teamseasonratings|<n>|<md5>
teamseasonstats.wab|<n>|<md5 or empty>
snapshots|1.0|<count>|<max id>|<locked count>
summaries|1.0|<count>
S2 BACKUP OK <time>
```

and `COMMIT;` from the `tail -n 1`. Everything the chain writes is inside this capture (ratings, national averages, game values, WAB, mode); the chain does not touch snapshots, they are backed up as a record.
If `ABORT: below the 10 GB floor` or `a full dump ... would leave under 10 GB`: nothing is lost; free space, or rerun with `FULL_DUMP=0` (the restore SQL and CSVs are the rollback; the dump is extra insurance), and tell me.

### 2.3 [S] Switch and run the 2027 chain (under the lock)

```bash
ops/prod-lock.sh run "spencer/rollout-v-switch" -- bash backups/rollout-v/s2_switch.sh > backups/rollout-v/stage2-switch.log 2>&1; echo "rc=$?"; tail -30 backups/rollout-v/stage2-switch.log
```

Expect `rc=0` and, in the log (times are from the local rehearsal; prod will be the same order, a few minutes at most):

```
current: adj_prior_mode=projection (model 1.0); seasons=3 rho=0.5 K0=6 G=90 floor=0; use_bpr_prior=... 
before:  adj_prior_mode=projection (model 1.0); ...
after:   adj_prior_mode=last_seasons (model 2.0); ...
START <time> seasons 2027-2027
<t> 2027 compute_adjusted_ratings rc=0 5s
<t> 2027 compute_hca rc=0 2s
<t> 2027 compute_sigma rc=0 1s
<t> 2027 compute_adjusted_four_factors rc=0 12s
<t> 2027 compute_four_factor_index rc=0 1s
<t> 2027 train_four_factor_regression rc=0 6s
<t> 2027 compute_sor rc=0 1s
<t> 2027 compute_game_value rc=0 6s
<t> 2027 compute_sos rc=0 13s
<t> 2027 compute_wab rc=0 19s
2027 pre-tournament skipped (Selection Sunday '2027-03-14' not past)
2027 DONE 67s
ALL DONE <time>
current: adj_prior_mode=last_seasons (model 2.0); ...
S2 SWITCH OK <time>
```

**If anything else happens** (`rc` not 0, `CHAIN DID NOT FINISH`, `A CHAIN STEP FAILED`, `STOPPED:`): the mode is already `last_seasons` and 2027 may be half-recomputed. Do not improvise: go straight to **Rollback R1**, then send me `stage2-switch.log` and `stage2/chain/`.
If the lock was held (`rc=3`, `prod lock is held:`): nothing changed; wait.

### 2.4 [S] Verify (read-only, no lock needed)

```bash
python3 backups/rollout-v/s2_verify.py
```

Expect (rehearsal output; prod numbers will differ a little, see the pass rules):

```
teams 365; max |AdjEM-(AdjO-AdjD)| 0.00010; mean AdjEM +0.105 (O 108.13, D 108.03)
top 25 overlap with the local rehearsal: 25/25; #1 illinois, #2 houston, #3 duke
pre-switch mean AdjEM <prod's before>; top-25 teams with rank before -> now:
  illinois 1->1, houston 2->2, duke 5->3, kansas 7->4, florida 15->5, ... 
computed_at newest now <today> vs before <earlier>
validation summary: model_version 2.0, 0 summary rows (empty until 2.0 forecasts are scored)
S2 VERIFY OK
```

Pass rules (the script exits 1 on a hard failure):

- **AdjEM = AdjO − AdjD** for all 365 teams, max error ≤ 0.001 (rounding is about 0.0001).
- **Mean AdjEM within ±0.25 of 0** (rehearsal +0.105; the live model's stored mean was +0.123 locally). A mean far from 0 means the centring failed: Rollback R1.
- **Top 25 vs the rehearsal**: 20+ of 25 expected (prod has later games, so some changes are normal); 15–19: read the moves line and tell me; under 15 fails.
- `computed_at` newer than the "before" body, so the chain really rewrote the ratings.
- `model_version 2.0` from the validation API; `0 summary rows` is expected for now.

Then confirm history did not move, and the nightly-independent facts:

```bash
bash backups/rollout-v/s1_capture.sh switched
diff <(grep '^ratings<=2026' backups/rollout-v/stage1/post/fingerprint.txt) <(grep '^ratings<=2026' backups/rollout-v/stage1/switched/fingerprint.txt) && echo HISTORY-UNCHANGED
diff backups/rollout-v/stage1/post/rankings_2026.json backups/rollout-v/stage1/switched/rankings_2026.json && echo 2026-UNCHANGED
grep -E '^ratings2027|^nationalaverages|^teamgamestats' backups/rollout-v/stage1/post/fingerprint.txt backups/rollout-v/stage1/switched/fingerprint.txt
docker compose exec -T backend python manage.py set_ratings_prior < /dev/null
```

Expect `HISTORY-UNCHANGED`, `2026-UNCHANGED`, the three fingerprint lines **different** between post and switched (2027 ratings, national averages for 2027, game values for 2027 games), and `adj_prior_mode=last_seasons (model 2.0)`.
(`rankings_2027` and the validation summary are expected to differ from the Stage 1 files; that is the change.)

### 2.4b [S] Season guard check (read-only: no-write solves, nothing stored, about 30 s)

```bash
docker compose exec -T backend python manage.py shell < backups/rollout-v/s2_guard.py
```

Expect (hashes differ on prod; what matters is that the two hashes on each past-season line are equal):

```
guard check: adj_prior_mode=last_seasons; V first season 2027
2026: config mode -> prior projection, hash <h>; --prior-mode projection -> projection, hash <same h>; guard message True; 365 teams; IDENTICAL
2025: config mode -> prior projection, hash <h>; --prior-mode projection -> projection, hash <same h>; guard message True; 364 teams; IDENTICAL
2027: config mode -> prior last_seasons, hash <a>; projection hash <b, different>; guard message False; 365 teams; V APPLIES
S2 GUARD OK
```

This is the proof, with the mode at `last_seasons`, that a solve of 2025 or 2026 is the projection solve and 2027 is V. Anything else (`S2 GUARD FAILED: ...`, `DIFFERENT`, `WRONG`): Rollback R1 and send me the output; the likely cause is the wrong code on the server.

### 2.5 Optional [S]: log 2.0 forecasts now instead of waiting for the nightly

This writes rows (locked forecasts for games tipping in the next 24 hours, tagged 2.0, never replaced), so it is yours to choose. Skip it and the nightly's "Log forecasts (next 24 h)" step does the same.

```bash
ops/prod-lock.sh run "spencer/rollout-v-snap" -- docker compose exec -T backend python manage.py snapshot_predictions --season 2027 --next-hours 24 < /dev/null
docker compose exec -T db sh -c 'psql -X -At -U "$POSTGRES_USER" -d "$POSTGRES_DB"' <<'SQL'
select model_version, count(*), max(id) from validation_predictionsnapshot group by 1 order by 1;
SQL
```

Expect a log line `Model version: 2.0` and counts like `1.0|<same as snapshot_counts.txt>|<same max id>` and `2.0|<new rows>|<higher max id>`. The 1.0 count and max id must equal the backup's `snapshot_counts.txt`: existing forecasts are untouched.

### 2.6 Next morning, after the nightly (about 11:15 UTC or later)

```bash
fab pipeline-log -n 1                          # [L]  rc=0, every step rc=0, 2027 ratings step ok
python3 backups/rollout-v/s2_verify.py         # [S]  S2 VERIFY OK again (the nightly recomputed 2027 with V on newer games)
docker compose exec -T db sh -c 'psql -X -At -U "$POSTGRES_USER" -d "$POSTGRES_DB"' <<'SQL'
select 'snapshots', model_version, count(*), max(id) from validation_predictionsnapshot group by 1,2 order by 2;
select 'summaries', model_version, count(*) from validation_validationsummary group by 1,2 order by 2;
SQL
```

Expect: `snapshots|1.0|<count from the backup>|<max id from the backup>` unchanged; `snapshots|2.0|<n>|...` with n > 0 once the nightly (or 2.5) ran; summaries `1.0` rows unchanged and no `2.0` rows until 2.0 forecasts have been scored (a few days).

---

# ROLLBACK

Use R1 for any failed or unwanted Stage 2. Everything runs on [S] in `/opt/macfax`.

### R1: restore the pre-switch state (ratings, national averages, game values, WAB, mode), under the lock

```bash
ops/prod-lock.sh run "spencer/rollout-v-rollback" -- bash backups/rollout-v/s2_rollback.sh > backups/rollout-v/stage2-rollback.log 2>&1; echo "rc=$?"; tail -8 backups/rollout-v/stage2-rollback.log
```

Expect `rc=0` and

```
fingerprints equal the pre-switch backup
current: adj_prior_mode=projection (model 1.0); seasons=3 rho=0.5 K0=6 G=90 floor=0; use_bpr_prior=...
S2 ROLLBACK OK <time>
```

One transaction, about 4 s locally. It changes nothing and says why if rows exist that the backup lacks. If a nightly ran between the switch and the rollback, its 2027 values are replaced by the pre-switch ones; the next nightly recomputes them.

Check the site is back (rankings are cached 5 minutes):

```bash
curl -fsS "https://macfax.usu.edu/api/rankings/?season=2027&sort=adj_em&dir=desc&nocache=$(date +%s)" | python3 -m json.tool --sort-keys | diff - backups/rollout-v/stage2/rankings_2027_pre.json && echo RANKINGS-BACK
```

Expect `RANKINGS-BACK` (if the nightly ran in between it differs only by newer games: compare top 25).

### R2: switch the mode back without restoring (new nightlies use the 1.0 model again)

Use this if R1 aborts. 2027 ratings stay V until recomputed; the recompute uses today's games, so it will not equal the backup.

```bash
ops/prod-lock.sh run "spencer/rollout-v-mode" -- docker compose exec -T backend python manage.py set_ratings_prior --mode projection < /dev/null
```

Expect `before: ... last_seasons (model 2.0)` then `after: ... projection (model 1.0)`. Then rerun the chain under the lock: `RUN="docker compose exec -T backend python manage.py" bash docs/model_status/evidence/N1/R_prep/v_chain.sh backups/rollout-v/stage2/chain_projection 2027 2027` (inside `ops/prod-lock.sh run ... -- bash -c '...'`).

### R3: 2.0 forecasts written before the rollback

They stay, tagged 2.0, and the 1.0 summaries and the validation API ignore them. Deleting them is a deletion you would approve first: list, then ask me.

```bash
docker compose exec -T db sh -c 'psql -X -At -U "$POSTGRES_USER" -d "$POSTGRES_DB"' <<'SQL'
select count(*), min(id), max(id) from validation_predictionsnapshot where model_version = '2.0';
SQL
```

### R4: code

Not needed to undo Stage 2: with mode `projection` the deployed code is the old model, and migrations `core 0088` and `cfb 0006` only add columns and a table. Undoing the deploy itself would be a revert commit on main and another `fab deploy --expect`; `fab deploy` cannot go back to 3dbabef.

### R5: last resort

`backups/rollout-v/stage2/pre-rollout-v.dump` (full `pg_dump -Fc`). Restoring it replaces the database: only with your explicit approval, with the app stopped, and I would write that sequence separately.

---

## Files on the server after the sheet

`backups/rollout-v/`: `s1_capture.sh`, `s2_backup.sh`, `s2_switch.sh`, `s2_verify.py`, `s2_rollback.sh`, `s2_guard.py`; `stage1/{pre,post,switched}/`; `stage2/` (backup, chain logs); `stage2-*.log`.
Also used from the repo (shipped by the deploy): `docs/model_status/evidence/N1/R_prep/{v_chain.sh, make_restore.sh, fingerprint.sql}`.
