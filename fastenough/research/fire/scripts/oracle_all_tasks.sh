#!/usr/bin/env bash
# The oracle (fastenough/research/fire/oracle.py) on every task in its main setting, rooms 0-99, 10 rooms per process.
# No model. Run from anywhere: bash fastenough/research/fire/scripts/oracle_all_tasks.sh <python> [out folder]
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1; export PYTHONPATH="$ROOT"
PY=${1:-.venv/bin/python}; OUT=${2:-fastenough/research/fire/results/tasks/oracle}; mkdir -p "$OUT" logs
for t in fire alarm glass wind flood people extinguisher; do
  for f in 0 10 20 30 40 50 60 70 80 90; do
    $PY -m fastenough.research.fire.oracle --task $t --first $f --rooms 10 --out "$OUT/${t}_$(printf %03d $f).csv" \
      > "logs/oracle_${t}_$f.log" 2>&1 &
  done
done
wait
echo "== done"
