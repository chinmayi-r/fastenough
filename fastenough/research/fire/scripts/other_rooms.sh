#!/usr/bin/env bash
# TASKS.md section 13, experiment 3 continued (Dec 2): does a program break when the room changes? Each task's best
# planner-taught program (results/tasks/compiled_planner) plays rooms 0-49 beside the reflex, in rooms it never saw:
# 4, 12 or 16 items instead of 8, the doorway moved left (columns 2-5), or two doorways (not for alarm, glass, combo,
# whose hazard is the one doorway). The reflex adapts by construction, so the program's gap to it, against the same
# gap in the usual room, says whether the program broke. No model is called.
#   bash fastenough/research/fire/scripts/other_rooms.sh <python> > logs/other_rooms.log 2>&1
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1
PY=${1:-.venv/bin/python}; JOBS=${JOBS:-120}; R=fastenough/research/fire/results/tasks; O=$R/other_rooms
export PYTHONPATH="$ROOT" PY R O
mkdir -p logs/other_rooms "$O"
one() {  # task condition first
  local prog items=8 layout=one
  prog=$($PY -c "import glob, json; f = glob.glob('$R/compiled_planner/$1/validation_round*.json'); print(max(f, key=lambda p: json.load(open(p))['mean']).replace('validation', 'policy').replace('.json', '.py'))")
  case $2 in items*) items=${2#items} ;; *) layout=$2 ;; esac
  $PY -m fastenough.tasks.fire.validate --task "$1" --program "$prog" --first "$3" --rooms 10 --items "$items" --layout "$layout" \
    --out "$O/$1_$2_rooms_$(printf %03d "$3").json" > "logs/other_rooms/$1_$2_$3.log" 2>&1
}
export -f one
for t in fire alarm glass wind flood people extinguisher combo burst; do
  for c in one items4 items12 items16 left two; do
    case "$c:$t" in two:alarm|two:glass|two:combo) continue ;; esac
    for f in 0 10 20 30 40; do echo "$t $c $f"; done
  done
done > logs/other_rooms/jobs.txt
xargs -P "$JOBS" -L 1 bash -c 'one $0 $1 $2' < logs/other_rooms/jobs.txt
echo "== done"; grep -l "Traceback" logs/other_rooms/*.log
