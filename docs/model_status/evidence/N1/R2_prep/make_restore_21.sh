#!/bin/bash
# Build a self-contained restore SQL for the model 2.1 rollout (R_prep/make_restore.sh plus model_21) from the database as it is NOW (run it BEFORE the chain).
# It captures every column the 2027 chain writes:
#   core_teamseasonratings (all columns), core_nationalaverages (all columns), core_teamseasonstats.wab,
#   core_teamgamestats.game_adj_o / game_adj_d / game_value, core_pipelineconfig.adj_prior_mode and model_21.
# The restore aborts (nothing changed) if the chain created rating or national-average rows the capture does not
# have; it never deletes rows.
#
# Usage: PSQL="<psql command reading SQL on stdin>" bash make_restore_21.sh > restore_21.sql
#   local: PSQL="psql -X -q -d macfax"
#   prod:  PSQL="docker compose exec -T db sh -c 'exec psql -X -q -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\" \"\$@\"' psql"
#   (the PSQL command must pass extra arguments such as -At on to psql: hence "$@" and the trailing $0 'psql';
#   without them sh -c takes -At as $0 and psql prints aligned output with headers)
# Apply: <psql> -v ON_ERROR_STOP=1 < restore_21.sql
set -eu
: "${PSQL:?}"
q() { eval "$PSQL" -At <<< "$1"; }
cols() { q "select string_agg(quote_ident(column_name), ',' order by ordinal_position) from information_schema.columns
            where table_schema='public' and table_name='$1'"; }
sets() { q "select string_agg(quote_ident(column_name) || '=b.' || quote_ident(column_name), ',' order by ordinal_position)
            from information_schema.columns where table_schema='public' and table_name='$1' and column_name<>'id'"; }
copy() { eval "$PSQL" <<< "\\copy ($1) to stdout csv header"; }

echo "-- Model 2.1 rollout restore, captured $(date -u +%FT%TZ). Self-contained; one transaction."
echo "BEGIN;"
for t in core_teamseasonratings core_nationalaverages; do
  c=$(cols $t)
  echo "CREATE TEMP TABLE b_$t (LIKE $t) ON COMMIT DROP;"
  echo "COPY b_$t ($c) FROM STDIN CSV HEADER;"
  copy "select $c from $t order by id"
  echo '\.'
  echo "DO \$\$ BEGIN IF EXISTS (SELECT 1 FROM $t x WHERE NOT EXISTS (SELECT 1 FROM b_$t b WHERE b.id = x.id))
        THEN RAISE EXCEPTION '$t has rows the capture does not have: restore aborted'; END IF; END \$\$;"
  echo "UPDATE $t SET $(sets $t) FROM b_$t b WHERE $t.id = b.id;"
done
echo "CREATE TEMP TABLE b_tss (id bigint primary key, wab double precision) ON COMMIT DROP;"
echo "COPY b_tss FROM STDIN CSV HEADER;"
copy "select id, wab from core_teamseasonstats order by id"
echo '\.'
echo "UPDATE core_teamseasonstats t SET wab = b.wab FROM b_tss b WHERE t.id = b.id AND t.wab IS DISTINCT FROM b.wab;"
echo "CREATE TEMP TABLE b_tgs (id bigint primary key, game_adj_o double precision, game_adj_d double precision, game_value double precision) ON COMMIT DROP;"
echo "COPY b_tgs FROM STDIN CSV HEADER;"
copy "select id, game_adj_o, game_adj_d, game_value from core_teamgamestats order by id"
echo '\.'
echo "UPDATE core_teamgamestats t SET game_adj_o = b.game_adj_o, game_adj_d = b.game_adj_d, game_value = b.game_value
      FROM b_tgs b WHERE t.id = b.id AND (t.game_adj_o, t.game_adj_d, t.game_value) IS DISTINCT FROM (b.game_adj_o, b.game_adj_d, b.game_value);"
echo "UPDATE core_pipelineconfig SET adj_prior_mode = '$(q "select adj_prior_mode from core_pipelineconfig where id=1")', model_21 = '$(q "select model_21 from core_pipelineconfig where id=1")' WHERE id = 1;"
echo "COMMIT;"
