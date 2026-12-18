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
