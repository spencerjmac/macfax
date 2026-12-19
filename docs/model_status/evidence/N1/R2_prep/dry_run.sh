#!/bin/bash
# Local dry run of the model 2.1 rollout (Option A shape): 2.0 state, then 2.1, captures, guard; restore separately.
set -eu
R=~/Workspace/macfax-runs/r2prep
K=/home/spencer/Workspace/macfax-r21/docs/model_status/evidence/N1
M=$R/dj.sh
cap() { CAP_OUT=$R/cap_$1.json $M shell -c "exec(open('$K/R2_prep/capture_21.py').read())" < /dev/null; }
echo "== pre $(date -u +%T)"; cap pre
echo "== 2.0"; $M set_ratings_prior --mode last_seasons < /dev/null
RUN=$M bash $K/R_prep/v_chain.sh $R/chain_20 2027 2027; cat $R/chain_20/summary.txt
cap 20
echo "== 2.1 $(date -u +%T)"; $M set_ratings_prior --model21 on < /dev/null
RUN=$M bash $K/R_prep/v_chain.sh $R/chain_21 2027 2027; cat $R/chain_21/summary.txt
cap 21
echo "== guard"; $M shell < $K/R2_prep/guard_21.py
psql -X -q -At -d macfax < $K/R2_prep/fingerprint_21.sql | sort > $R/fingerprint_21state.txt
echo "DRY RUN DONE $(date -u +%T)"
