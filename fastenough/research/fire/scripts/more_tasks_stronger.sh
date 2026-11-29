#!/usr/bin/env bash
# Stronger settings for wind (embers, less sideways spread) and the extinguisher (placed by the start; the guarding
# rule), after more_tasks_ablations.sh found both barely changed the score (TASKS.md section 6). No model, rooms 0-49.
# Run from anywhere: bash fastenough/research/fire/scripts/more_tasks_stronger.sh <python> [out folder]
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1; export PYTHONPATH="$ROOT"
PY=${1:-.venv/bin/python}; OUT=${2:-fastenough/research/fire/results/tasks/more_stronger}; mkdir -p "$OUT" logs
run() {
  local name=$1 task=$2; shift 2
  for f in 0 10 20 30 40; do
    $PY -m fastenough.research.fire.run_tasks --setting "$name" --task "$task" --first $f --rooms 10 \
      --out "$OUT/${name}_$(printf %03d $f).csv" "$@" > "logs/stronger_${name}_$f.log" 2>&1 &
  done
}
W="--agents random reflex reflex_wind --wind-ember 0"
E="--agents random reflex reflex_spray reflex_guard"
run wind_ember005 wind $W --wind-ember 0.005
run wind_ember01 wind $W --wind-ember 0.01
run wind_ember02 wind $W --wind-ember 0.02
run wind_ember01_strong wind $W --wind-ember 0.01 --wind-strength 6
run wind_ember01_narrow wind $W --wind-ember 0.01 --wind-sideways 0.5
run ext_main extinguisher $E --ext-for-good --ext-anywhere --ext-radius 1
run ext_near extinguisher $E --ext-for-good --ext-radius 1
run ext_near_wide extinguisher $E --ext-for-good --ext-radius 2
run ext_near_one extinguisher $E --ext-for-good --ext-radius 1 --ext-charges 1
run ext_near_many extinguisher $E --ext-for-good --ext-radius 1 --ext-charges 10
wait
echo "== done"
