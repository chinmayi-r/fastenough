#!/usr/bin/env bash
# Every task's fast rules with batching (run_tasks.py class Batching: before going home, pick up the items within 3
# cells), rooms 0-99, main settings, clock off, no model. TASKS.md section 10.
# Run from anywhere: bash fastenough/research/fire/scripts/batch_rules.sh <python>
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1; export PYTHONPATH="$ROOT"
PY=${1:-.venv/bin/python}; R=fastenough/research/fire/results/tasks; mkdir -p logs
run() {
  local task=$1; shift
  for first in 0 50; do
    $PY -m fastenough.research.fire.run_tasks --setting main --task "$task" --first $first --rooms 50 \
      --out "$R/all_tasks_rooms_$first/${task}_batch_$(printf %03d $first).csv" --agents "$@" > "logs/batch_${task}_$first.log" 2>&1 &
  done
}
run fire reflex+batch
run alarm reflex+batch reflex_alarm+batch
run glass reflex+batch reflex_step+batch reflex_sweep+batch
run wind reflex+batch reflex_wind+batch
run flood reflex+batch reflex_wet+batch
run people reflex+batch reflex_items_first+batch
run extinguisher reflex+batch reflex_spray+batch reflex_guard+batch
wait
echo "== done"
