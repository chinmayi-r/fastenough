#!/usr/bin/env bash
# TASKS.md section 11, on della-tridao: the two composed tasks (combo, burst) measured as the seven were in section 10,
# and experiment 3 (does a program break on a task it was not written for).
#   1. the fast rules (with and without batching) on rooms 0-99;
#   2. the oracle (batched bases) and the fair oracle (4 futures) on rooms 0-99, one room per job;
#   3. the fair oracle on training rooms 100-109, saving its games, then the written-program method from those games (Opus, through
#      the lab's model gateway: more_tasks_compiled.sh with TEACHER=planner);
#   4. experiment 3: the planner-taught programs of section 10 play the composed tasks, rooms 0-99 (no model):
#      fire's on burst; alarm's, glass's and people's on combo.
# KT_API_BASE must be exported; the key is read only inside the writer's commands and never printed.
#   bash fastenough/research/fire/scripts/composed.sh <python> > logs/composed.log 2>&1
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1; export PYTHONPATH="$ROOT"
PY=${1:-.venv/bin/python}; JOBS=${JOBS:-150}; K=${K:-4}; R=fastenough/research/fire/results/tasks
export PY K R
mkdir -p logs/composed "$R/composed" "$R/oracle_batch" "$R/oracle_fair" "$R/planner_games" "$R/composed_transfer"
quiet() { grep -v "inertial\|b3Warning\|_link$\|pybullet build"; }

bases() { case $1 in combo) echo "reflex+batch reflex_step+batch" ;; burst) echo "reflex+batch reflex_wet+batch" ;; esac; }
rules() { case $1 in
  combo) echo "random reflex reflex_alarm reflex_step reflex_items_first reflex+batch reflex_alarm+batch reflex_step+batch reflex_items_first+batch" ;;
  burst) echo "random reflex reflex_batch reflex_wet reflex_wet+batch" ;; esac; }
export -f bases rules
one() {  # task room mode
  local t=$1 room=$2 mode=$3 b; b=$(bases "$t")
  case $mode in
    rules) $PY -m fastenough.research.fire.run_tasks --task "$t" --first "$room" --rooms 10 --agents $(rules "$t") \
             --out "$R/composed/${t}_$(printf %03d "$room").csv" ;;
    train) $PY -m fastenough.research.fire.oracle --task "$t" --first "$room" --rooms 1 --samples "$K" --bases $b \
             --games "$R/planner_games/$t" --out "$R/planner_games/${t}_$room.csv" ;;
    fair) $PY -m fastenough.research.fire.oracle --task "$t" --first "$room" --rooms 1 --samples "$K" --bases $b \
            --out "$R/oracle_fair/${t}_$(printf %03d "$room").csv" ;;
    batch) $PY -m fastenough.research.fire.oracle --task "$t" --first "$room" --rooms 1 --bases $b \
             --out "$R/oracle_batch/${t}_$(printf %03d "$room").csv" ;;
  esac > "logs/composed/${t}_${room}_$mode.log" 2>&1
}
export -f one

best() {  # the planner-taught program of a section 10 task: the round that did best on validation
  $PY -c "import glob, json, sys; f = glob.glob('$R/compiled_planner/$1/validation_round*.json'); print(max(f, key=lambda p: json.load(open(p))['mean']).replace('validation', 'policy').replace('.json', '.py'))"
}
(  # experiment 3, no model: about an hour
  for pair in "fire burst" "alarm combo" "glass combo" "people combo"; do
    set -- $pair
    for first in 0 50; do
      $PY -m fastenough.tasks.fire.validate --task $2 --program "$(best $1)" --first $first --rooms 50 \
        --out "$R/composed_transfer/${1}_on_${2}_rooms_$first.json" > logs/composed/transfer_${1}_$2_$first.log 2>&1 &
    done
  done
  wait; echo "== experiment 3 done"
) &
(  # the 20 training rooms, then the writer
  for t in combo burst; do for room in $(seq 100 109); do echo "$t $room train"; done; done | xargs -P 20 -L 1 bash -c 'one $0 $1 $2'
  echo "== training games done"
  TEACHER=planner TASKS="combo burst" bash fastenough/research/fire/scripts/more_tasks_compiled.sh "$PY" > logs/composed_compiled.log 2>&1
  echo "== programs done"
) &
{
  for t in combo burst; do for room in $(seq 0 10 90); do echo "$t $room rules"; done; done
  for t in combo burst; do for room in $(seq 0 99); do echo "$t $room fair"; done; done
  for t in combo burst; do for room in $(seq 0 99); do echo "$t $room batch"; done; done
} > logs/composed/jobs.txt
xargs -P $((JOBS - 28)) -L 1 bash -c 'one $0 $1 $2' < logs/composed/jobs.txt
wait
echo "== done"
