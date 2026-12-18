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
