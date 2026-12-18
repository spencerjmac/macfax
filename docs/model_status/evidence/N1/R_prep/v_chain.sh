#!/bin/bash
# Ratings chain for the last-seasons prior (V, model 2.0), oldest season first: season S's prior reads the stored
# final ratings of S-1..S-3, so each season must be finished before the next starts.
#
# Steps per season: the nightly's compute steps from compute_adjusted_ratings on (update_ncaa_teams, minus
# fetch_net_rankings and the validation/snapshot/AP steps), then the pre-tournament chain from
# compute_adjusted_ratings on (_pipeline_base.PRE_TOURNAMENT_CHAIN) for seasons with a Selection Sunday in the past.
# Metrics and national averages do not depend on the ratings and are not rerun.
# A failed compute_adjusted_ratings stops the chain (later seasons would read a wrong prior); other failures are
# logged and the season goes on, as in the daily pipeline.
#
# Usage: RUN="<manage.py prefix>" bash v_chain.sh <log dir> <first year> <last year>
#   local: RUN="/path/dj.sh"   prod: RUN="docker compose exec -T backend python manage.py"
set -u
LOG=$1; FIRST=$2; LAST=$3
: "${RUN:?set RUN to the manage.py command prefix}"
mkdir -p "$LOG"
SUMMARY="$LOG/summary.txt"
echo $$ > "$LOG/pid"
POST="compute_adjusted_ratings compute_hca compute_sigma compute_adjusted_four_factors compute_four_factor_index train_four_factor_regression compute_sor compute_game_value compute_sos compute_wab"
TODAY=$(date -u +%F)

run() {  # year command [flags...]
  local y=$1 cmd=$2; shift 2
  local tag="${y}_${cmd}${1:+_pre}" t0 rc
  t0=$(date +%s)
  $RUN "$cmd" --season "$y" "$@" < /dev/null > "$LOG/$tag.log" 2>&1
  rc=$?
  echo "$(date -u +%H:%M:%S) $y ${1:+pre }$cmd rc=$rc $(( $(date +%s) - t0 ))s" >> "$SUMMARY"
  return $rc
}

echo "START $(date -u +%FT%TZ) seasons $FIRST-$LAST" >> "$SUMMARY"
for y in $(seq "$FIRST" "$LAST"); do
  t_season=$(date +%s)
  for cmd in $POST; do
    if ! run "$y" "$cmd"; then
      if [ "$cmd" = compute_adjusted_ratings ]; then
        echo "$y STOPPED: compute_adjusted_ratings failed; later seasons not run" >> "$SUMMARY"; exit 1
      fi
    fi
  done
  ss=$($RUN shell -c "from ncaa.models import Season; s=Season.objects.get(year=$y); print(s.selection_sunday_date or '')" < /dev/null 2>/dev/null | tail -1)
  if [ -n "$ss" ] && [[ "$ss" < "$TODAY" ]]; then
    if ! run "$y" compute_adjusted_ratings --pre-tournament; then
      echo "$y STOPPED: pre-tournament compute_adjusted_ratings failed" >> "$SUMMARY"; exit 1
    fi
    run "$y" compute_adjusted_four_factors --pre-tournament
    run "$y" compute_four_factor_index --pre-tournament
    run "$y" compute_sos --pre_tournament
    run "$y" compute_wab --pre_tournament
  else
    echo "$y pre-tournament skipped (Selection Sunday '$ss' not past)" >> "$SUMMARY"
  fi
  echo "$y DONE $(( $(date +%s) - t_season ))s" >> "$SUMMARY"
done
echo "ALL DONE $(date -u +%FT%TZ)" >> "$SUMMARY"
