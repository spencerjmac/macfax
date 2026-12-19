#!/bin/bash
# Model 2.1 rollback R1: put back every column the 2027 chain writes (ratings, national averages incl. sigma,
# game values, WAB) and the config (last_seasons, model_21 off = model 2.0), from the stage 2 backup.
# Run it under the lock.  In /opt/macfax:
#   ops/prod-lock.sh run "spencer/rollout-21-rollback" -- bash backups/rollout-21/s2_rollback.sh
set -eu -o pipefail
B=backups/rollout-21/stage2
KIT=docs/model_status/evidence/N1/R2_prep
PSQL=${PSQL:-"docker compose exec -T db sh -c 'exec psql -X -q -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\" \"\$@\"' psql"}
M=${M:-"docker compose exec -T backend python manage.py"}
eval "$PSQL" -v ON_ERROR_STOP=1 < "$B/restore_21.sql"
eval "$PSQL" -At < "$KIT/fingerprint_21.sql" | sort | diff - "$B/fingerprint_pre.txt"
echo "fingerprints equal the pre-switch backup"
$M set_ratings_prior < /dev/null | grep -q 'model_21=off (model 2.0)' || { echo "CONFIG IS NOT MODEL 2.0" >&2; exit 1; }
$M set_ratings_prior < /dev/null
echo "S2 ROLLBACK OK $(date -u +%FT%TZ)"
