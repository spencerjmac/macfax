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
