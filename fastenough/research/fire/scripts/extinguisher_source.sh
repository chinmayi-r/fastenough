#!/usr/bin/env bash
# The extinguisher task after the Nov 26 change (TASKS.md section 8): the fire's source never goes out and floor put out
# can burn again. Reruns on rooms 0-99 what the first setting was measured with: the agents that need no model, the
# oracle, and the written-program method (Haiku plays rooms 100-109 again, through the lab's model gateway; about 2 dollars).
# The first setting's results are moved aside (folders ending in _forgood), not deleted.
#   bash fastenough/research/fire/scripts/extinguisher_source.sh <python> > logs/extinguisher_source.log 2>&1
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1; export PYTHONPATH="$ROOT"
PY=${1:-.venv/bin/python}; R=fastenough/research/fire/results
mkdir -p logs $R/tasks/oracle_forgood
for first in 0 50; do
  d=$R/tasks/all_tasks_rooms_$first; mkdir -p ${d}_forgood
  mv $d/extinguisher_*.csv ${d}_forgood/ 2>/dev/null
done
mv $R/tasks/oracle/extinguisher_*.csv $R/tasks/oracle_forgood/ 2>/dev/null
[ -d $R/tasks/compiled_more/extinguisher ] && mv $R/tasks/compiled_more/extinguisher $R/tasks/compiled_more/extinguisher_forgood
[ -d $R/firelab_sim/more_haiku_extinguisher ] && mv $R/firelab_sim/more_haiku_extinguisher $R/firelab_sim/more_haiku_extinguisher_forgood

for r in $(seq 0 10 90); do
  $PY -m fastenough.research.fire.run_tasks --setting main --task extinguisher --first $r --rooms 10 \
    --out "$R/tasks/all_tasks_rooms_$((r / 50 * 50))/extinguisher_$(printf %03d $r).csv" \
    --agents random reflex reflex_spray reflex_guard > logs/ext_source_rooms_$r.log 2>&1 &
  $PY -u -m fastenough.research.fire.oracle --task extinguisher --first $r --rooms 10 \
    --out "$R/tasks/oracle/extinguisher_$(printf %03d $r).csv" > logs/ext_source_oracle_$r.log 2>&1 &
done
TASKS=extinguisher bash fastenough/research/fire/scripts/more_tasks_compiled.sh $PY > logs/ext_source_compiled.log 2>&1 &
wait
echo "== done"
