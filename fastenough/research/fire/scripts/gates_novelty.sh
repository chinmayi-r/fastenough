#!/usr/bin/env bash
# TASKS.md section 17 (Dec 18): do gates pay once the preparation does not cover the task?
# Sections 12-13 tried gates only where the program was prepared for the task (fire's program on fire, burst,
# lockdown): there the program is already close to the planner, so calling the planner had little to add. Here the
# same gates run over a program on a task that is NEW to it (fire's program on glass and on combo: section 15's
# matrix, loss 0.26 and 0.12), and, as the control, over the task's own program. Gates: never, always (the planner
# at every decision), new (think when something new happens), oracle (thinks where the planner's choice is better;
# an upper bound that ignores the cost). The robot stands T = 5, 15, 50 ticks (0.5, 1.5, 5 s) per call. Rooms 0-49.
# No model: the slow solver is the planner (router.py, fair oracle K=4, each task's own base rules).
#   bash fastenough/research/fire/scripts/gates_novelty.sh <python> > logs/gates_novelty.log 2>&1
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1
PY=${1:-.venv/bin/python}; P=${P:-60}; K=${K:-4}
export PYTHONPATH="$ROOT"
R=fastenough/research/fire/results/tasks; G=$R/gates_novelty; C=$R/novelty/chosen_programs.txt
mkdir -p logs/gates_novelty "$G"
export PY K R G C

bases() { case $1 in glass) echo "reflex_step+batch reflex+batch" ;; combo) echo "reflex+batch reflex_step+batch" ;; esac; }
one() {  # source-program task router T room
  local prog; prog=$(grep "^$1 " "$C" | cut -d' ' -f2)
  local out="$G/${1}_on_${2}_${3}_T$4_$(printf %03d "$5").csv"; [ -f "$out" ] && return
  $PY -m fastenough.research.fire.router --task "$2" --program "$prog" --router "$3" --think-ticks "$4" --first "$5" --rooms 1 \
    --samples "$K" --bases $(bases "$2") --out "$out" > "logs/gates_novelty/${1}_on_${2}_${3}_$4_$5.log" 2>&1
}
export -f bases one

echo "== start: $(date)"
{
  for pair in "fire glass" "glass glass" "fire combo" "combo combo"; do
    set -- $pair
    for room in $(seq 0 49); do echo "$1 $2 never 0 $room"; done
    for T in 5 15 50; do for r in new oracle always; do for room in $(seq 0 49); do echo "$1 $2 $r $T $room"; done; done; done
  done
} | xargs -P "$P" -L 1 bash -c 'one "$0" "$1" "$2" "$3" "$4"'
echo "== done: $(date)"; grep -l "Traceback" logs/gates_novelty/*.log
