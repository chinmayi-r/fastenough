#!/usr/bin/env bash
# Every task in its main setting with the agents that need no model, on a block of rooms (default 50-99, rooms none of
# the settings were chosen on). Clock off. 5 processes per task.
# Run from anywhere: bash fastenough/research/fire/scripts/all_tasks_rooms.sh <python> [first room] [out folder]
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1; export PYTHONPATH="$ROOT"
PY=${1:-.venv/bin/python}; FIRST=${2:-50}; OUT=${3:-fastenough/research/fire/results/tasks/all_tasks_rooms_$FIRST}
mkdir -p "$OUT" logs
run() {
  local task=$1; shift
  for f in 0 10 20 30 40; do
    local r=$((FIRST + f))
    $PY -m fastenough.research.fire.run_tasks --setting main --task "$task" --first $r --rooms 10 \
      --out "$OUT/${task}_$(printf %03d $r).csv" --agents "$@" > "logs/rooms${FIRST}_${task}_$r.log" 2>&1 &
  done
}
run fire random reflex reflex_ratio reflex_batch
run alarm random reflex reflex_alarm
run glass random reflex reflex_step reflex_sweep
run wind random reflex reflex_wind
run flood random reflex reflex_wet
run people random reflex reflex_items_first
run extinguisher random reflex reflex_spray reflex_guard
wait
echo "== done"
