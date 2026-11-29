#!/usr/bin/env bash
# Rule ablations for the wind, flood, people and extinguisher tasks (fastenough/research/fire/TASKS.md section 6), no
# model, clock off, rooms 0-49, 5 processes per setting. Also the fire task once, as the reference in the same run.
# Run from anywhere: bash fastenough/research/fire/scripts/more_tasks_ablations.sh <python> [out folder]
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1; export PYTHONPATH="$ROOT"
PY=${1:-.venv/bin/python}; OUT=${2:-fastenough/research/fire/results/tasks/more_ablations}; mkdir -p "$OUT" logs
run() {  # setting task agents... -- extra flags
  local name=$1 task=$2; shift 2
  for f in 0 10 20 30 40; do
    $PY -m fastenough.research.fire.run_tasks --setting "$name" --task "$task" --first $f --rooms 10 \
      --out "$OUT/${name}_$(printf %03d $f).csv" "$@" > "logs/more_${name}_$f.log" 2>&1 &
  done
}
W="--agents random reflex reflex_wind --wind-ember 0"  # the first settings (defaults until Nov 26)
F="--agents random reflex reflex_wet"
P="--agents random reflex reflex_items_first"
E="--agents random reflex reflex_spray --ext-anywhere"
run fire fire --agents random reflex
run wind_main wind $W
run wind_calm wind $W --wind-strength 1          # must equal the fire task
run wind_steady wind $W --wind-steady
run wind_strong wind $W --wind-strength 6
run wind_early wind $W --wind-range 50 150
run flood_main flood $F
run flood_slowspread flood $F --flood-spread 0.01
run flood_fastspread flood $F --flood-spread 0.04
run flood_deep flood $F --flood-slow 4
run flood_nodrain flood $F --flood-drain 0
run people_main people $P
run people_cheap people $P --people-value 6
run people_precious people $P --people-value 24
run people_two people $P --people-count 2
run people_light people $P --people-slow 1
run people_anywhere people $P --people-anywhere
run ext_main extinguisher $E --ext-for-good --ext-radius 1
run ext_one extinguisher $E --ext-for-good --ext-charges 1 --ext-radius 1
run ext_many extinguisher $E --ext-for-good --ext-charges 10 --ext-radius 1
run ext_wide extinguisher $E --ext-for-good --ext-radius 2
run ext_slow extinguisher $E --ext-for-good --ext-spray-ticks 20 --ext-radius 1
wait
python3 - "$OUT" <<'PY'
import csv, glob, sys, collections
rows = [r for p in sorted(glob.glob(sys.argv[1] + "/*.csv")) for r in csv.DictReader(open(p))]
by = collections.defaultdict(list)
for r in rows:
    by[(r["setting"], r["agent"])].append(float(r["score"]))
for (s, a), v in sorted(by.items()):
    print(f"{s:18s} {a:20s} n={len(v):3d} mean={sum(v) / len(v):.3f}")
PY
echo "== done"
