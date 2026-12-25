#!/usr/bin/env bash
# TASKS.md section 10, on della-tridao. Every task, the batched fast rules as the base agents:
#   1. the fair oracle (4 redrawn futures) plays training rooms 100-109 and saves its games;
#   2. then the written-program method learns from those games (more_tasks_compiled.sh with TEACHER=planner, through the lab's model gateway),
#      while
#   3. the oracle and the fair oracle play rooms 0-99, one room per job, JOBS - 70 at once (alongside 1 and 2).
# A 429 is waited out; a connection or certificate error stops the writer. The key is read only inside the writer's
# commands and never printed.
#   bash fastenough/research/fire/scripts/oracle_fair.sh <python> > logs/oracle_fair.log 2>&1
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1; export PYTHONPATH="$ROOT"
PY=${1:-.venv/bin/python}; JOBS=${JOBS:-180}; K=${K:-4}; R=fastenough/research/fire/results/tasks
export PY K R
mkdir -p logs/oracle_fair "$R/oracle_batch" "$R/oracle_fair"

bases() {
  case $1 in
    fire) echo "reflex+batch" ;;
    alarm) echo "reflex+batch reflex_alarm+batch" ;;
    glass) echo "reflex_step+batch reflex+batch" ;;
    wind) echo "reflex+batch reflex_wind+batch" ;;
    flood) echo "reflex+batch reflex_wet+batch" ;;
    people) echo "reflex_items_first+batch reflex+batch" ;;
    extinguisher) echo "reflex+batch reflex_guard+batch" ;;
  esac
}
export -f bases
one() {  # task room mode: mode train (fair, saves games), fair or batch (the oracle that knows the future)
  local t=$1 room=$2 mode=$3 b; b=$(bases "$t")
  case $mode in
    train) $PY -m fastenough.research.fire.oracle --task "$t" --first "$room" --rooms 1 --samples "$K" --bases $b \
             --games "$R/planner_games/$t" --out "$R/planner_games/${t}_$room.csv" ;;
    fair) $PY -m fastenough.research.fire.oracle --task "$t" --first "$room" --rooms 1 --samples "$K" --bases $b \
            --out "$R/oracle_fair/${t}_$(printf %03d "$room").csv" ;;
    batch) $PY -m fastenough.research.fire.oracle --task "$t" --first "$room" --rooms 1 --bases $b \
             --out "$R/oracle_batch/${t}_$(printf %03d "$room").csv" ;;
  esac > "logs/oracle_fair/${t}_${room}_$mode.log" 2>&1
}
export -f one

SLOW_FIRST="people glass alarm extinguisher flood wind fire"
(  # the 70 training rooms at once, then the writer
  for t in $SLOW_FIRST; do for room in $(seq 100 109); do echo "$t $room train"; done; done | xargs -P 70 -L 1 bash -c 'one $0 $1 $2'
  echo "== training games done"
  TEACHER=planner TASKS="fire alarm glass wind flood people extinguisher" \
    bash fastenough/research/fire/scripts/more_tasks_compiled.sh "$PY" > logs/planner_compiled.log 2>&1
  echo "== programs done"
) &
for t in $SLOW_FIRST; do for room in $(seq 0 99); do echo "$t $room fair"; done; done > logs/oracle_fair/jobs.txt
for t in $SLOW_FIRST; do for room in $(seq 0 99); do echo "$t $room batch"; done; done >> logs/oracle_fair/jobs.txt
xargs -P $((JOBS - 70)) -L 1 bash -c 'one $0 $1 $2' < logs/oracle_fair/jobs.txt
wait
echo "== done"
