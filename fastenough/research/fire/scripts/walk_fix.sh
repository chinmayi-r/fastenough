#!/usr/bin/env bash
# Dec 2: play again everything on flood, people, burst and combo after the walking fix (A125). Order:
#   1. the marker (logs/walk_fix_marker) was touched when the fix reached della; processes still running the old code
#      on those tasks were stopped then (walk_fix_stop.sh);
#   2. wait for door_fix.sh and model_routers.sh, whose job lists still start new jobs (with the new code);
#   3. every file of those tasks older than the marker is played again (walk_fix_jobs.py);
#   4. Opus live on burst and combo (experiment 1) is played again in full; the old rows go to trash/.
#   bash fastenough/research/fire/scripts/walk_fix.sh <python> > logs/walk_fix.log 2>&1
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1; export PYTHONPATH="$ROOT"
PY=${1:-.venv/bin/python}; S=fastenough/research/fire/scripts; R=fastenough/research/fire/results/tasks
export KT_API_BASE="${KT_API_BASE:?export KT_API_BASE (the gateway address) first}" FIRELAB_RATE_RETRIES=${FIRELAB_RATE_RETRIES:-200}
mkdir -p logs/walk_fix trash/before_walk_fix
for d in fastenough/research/fire/results/firelab_sim/think_burst_* fastenough/research/fire/results/firelab_sim/think_combo_*; do
  [ -d "$d" ] && mv "$d" trash/before_walk_fix/
done
for f in 0 10 20 30 40; do  # 4
  FIRST=$f ROOMS=10 TASKS="burst combo" TIMES="0 0.5 1.5 3 5 10 15 30" CAP=1000000 bash $S/thinking_time.sh "$PY" > logs/walk_fix/think_$f.log 2>&1 &
done
until grep -q "== done" logs/door_fix.log && grep -q "== done" logs/model_routers.log; do sleep 300; done  # 2
echo "== door_fix and model_routers done; listing the old files"
PROGRAM=$($PY -c "import glob, json; f = glob.glob('$R/compiled_planner/fire/validation_round*.json'); print(max(f, key=lambda p: json.load(open(p))['mean']).replace('validation', 'policy').replace('.json', '.py'))")
export PROGRAM
$PY $S/walk_fix_jobs.py "$PY" logs/walk_fix_marker > logs/walk_fix/jobs.txt  # 3
echo "== $(wc -l < logs/walk_fix/jobs.txt) jobs"
xargs -P 150 -I{} bash -c '{}' < logs/walk_fix/jobs.txt
wait
echo "== done"; grep -l "Traceback\|GatewayStop" logs/walk_fix/*.log logs/thinking_time/burst_* logs/thinking_time/combo_* 2>/dev/null
