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
