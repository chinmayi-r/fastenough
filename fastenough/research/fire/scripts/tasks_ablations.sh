#!/usr/bin/env bash
# Rule ablations for the alarm and glass tasks (fastenough/research/fire/TASKS.md), no model, clock off, rooms 0-49, 5 processes per setting.
# Run from the clone: bash fastenough/research/fire/scripts/tasks_ablations.sh .venv/bin/python fastenough/research/fire/results/tasks/ablations
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1; export PYTHONPATH="$ROOT"
PY=${1:-.venv/bin/python}; OUT=${2:-fastenough/research/fire/results/tasks/ablations}; mkdir -p "$OUT" logs
run() {  # setting task agents... -- extra flags
  local name=$1 task=$2; shift 2
  for f in 0 10 20 30 40; do
    $PY -m fastenough.research.fire.run_tasks --setting "$name" --task "$task" --first $f --rooms 10 --out "$OUT/${name}_$(printf %03d $f).csv" "$@" > "logs/abl_${name}_$f.log" 2>&1 &
  done
}
A="--agents random reflex reflex_alarm"
G="--agents random reflex reflex_step reflex_sweep"
run fire fire --agents random reflex
run alarm_main alarm $A
run alarm_warn0 alarm $A --alarm-warning 0
run alarm_warn60 alarm $A --alarm-warning 60
run alarm_early alarm $A --alarm-range 50 150
run alarm_late alarm $A --alarm-range 200 400
run alarm_end alarm $A --alarm-effect end
run glass_main glass $G
run glass_nodoor glass $G --no-doorway-glass
run glass_dmg5 glass $G --glass-damage 5
run glass_dmg40 glass $G --glass-damage 40
run glass_many glass $G --glass-count 30
run glass_slowsweep glass $G --sweep-ticks 20
wait
echo done
