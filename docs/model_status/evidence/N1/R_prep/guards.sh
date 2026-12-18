#!/bin/bash
# R-prep guards on the local DB as it stands (read-only): backtest_checklist (default and --exclude-reclassifying),
# Trapezoid audit and NBA Landscape lines through a local API server, the Power 30 as-of closure.
# Usage: bash guards.sh <out dir>   (env DJ: manage.py wrapper for the local DB; PY: python; PORT: API port)
set -u
OUT=$1; mkdir -p "$OUT"
HERE=$(cd "$(dirname "$0")" && pwd)
EVID=$(cd "$HERE/.." && pwd)              # docs/model_status/evidence/N1
DOCS=$(cd "$EVID/.." && pwd)              # docs/model_status/evidence
BACKEND=$(cd "$HERE/../../../../../backend" && pwd)
: "${DJ:?}"; : "${PY:?}"; PORT=${PORT:-8765}

echo "checklist"
$DJ backtest_checklist < /dev/null > "$OUT/checklist_default.txt" 2>&1; echo "  rc=$?"
cp -r "$BACKEND/backtest_output" "$OUT/checklist_default_csv" 2>/dev/null
$DJ backtest_checklist --exclude-reclassifying < /dev/null > "$OUT/checklist_exclude_reclass.txt" 2>&1; echo "  rc=$?"
cp -r "$BACKEND/backtest_output" "$OUT/checklist_exclude_reclass_csv" 2>/dev/null

echo "power 30 closure"
R_OUT="$OUT/p30" $DJ shell -c "exec(open('$HERE/p30_closure.py').read())" < /dev/null > "$OUT/p30_closure.log" 2>&1; echo "  rc=$?"

echo "api server on :$PORT"
$DJ runserver "127.0.0.1:$PORT" --noreload < /dev/null > "$OUT/runserver.log" 2>&1 &
SRV=$!
for i in $(seq 1 60); do curl -s -o /dev/null "http://127.0.0.1:$PORT/api/" && break; sleep 1; done
mkdir -p "$OUT/trap/prodapi"
for y in $(seq 2005 2027); do
  [ "$y" = 2020 ] && continue
  curl -s -f "http://127.0.0.1:$PORT/api/viz/trapezoid/?season=$y&top=400" -o "$OUT/trap/prodapi/$y.json" || echo "  trapezoid $y fetch failed"
done
cp "$DOCS/N9/trapezoid_audit.py" "$OUT/trap/"
ln -sfn "$HOME/Workspace/macfax-runs/landscape-lines" "$OUT/landscape-lines"
(cd "$OUT/trap" && $PY trapezoid_audit.py > audit_output.txt 2>&1; echo "  trapezoid rc=$?")
cp "$DOCS/B7/check_api_lines.py" "$HOME/Workspace/macfax-runs/nba-landscape/playoff_series.json" "$OUT/"
(cd "$OUT" && $PY check_api_lines.py "http://127.0.0.1:$PORT" nba_lines.json > nba_lines.txt 2>&1; echo "  nba lines rc=$?")
kill $SRV; wait $SRV 2>/dev/null
echo "guards done"
