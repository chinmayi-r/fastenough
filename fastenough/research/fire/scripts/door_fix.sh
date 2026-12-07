#!/usr/bin/env bash
# Dec 2: everything stored for the alarm and combo tasks played again after the door fix (A124, found by Chinmayi:
# the door could shut on the back of a robot walking out and hold it; env.py _clear_of_door). Same rooms, same
# agents, same programs (no program is rewritten): (1) the fast rules, rooms 0-99; (2) the oracle and the fair oracle,
# rooms 0-99; (3) every stored program on rooms 0-99 (planner-taught, Haiku-taught, the transfers to combo, the
# glass -> combo stream's rounds); (4) the other rooms of experiment 3 for alarm and combo; (5) Opus live at the eight
# charged times, rooms 0-49 (the old rows are moved to trash/ first). KT_API_BASE must be exported.
#   bash fastenough/research/fire/scripts/door_fix.sh <python> > logs/door_fix.log 2>&1
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1; export PYTHONPATH="$ROOT"
PY=${1:-.venv/bin/python}; K=${K:-4}; R=fastenough/research/fire/results/tasks; S=fastenough/research/fire/scripts
export PY K R KT_API_BASE="${KT_API_BASE:?export KT_API_BASE (the gateway address) first}" FIRELAB_RATE_RETRIES=${FIRELAB_RATE_RETRIES:-200}
mkdir -p logs/door_fix trash/before_door_fix
for d in fastenough/research/fire/results/firelab_sim/think_alarm_* fastenough/research/fire/results/firelab_sim/think_combo_*; do
  [ -d "$d" ] && mv "$d" trash/before_door_fix/
done
bases() { case $1 in alarm) echo "reflex+batch reflex_alarm+batch" ;; combo) echo "reflex+batch reflex_step+batch" ;; esac; }
export -f bases
one() {  # task room mode
  local t=$1 room=$2 b; b=$(bases "$t")
  case $3 in
    rules) if [ "$t" = alarm ]; then
             local d=all_tasks_rooms_0; [ "$room" -ge 50 ] && d=all_tasks_rooms_50
             $PY -m fastenough.research.fire.run_tasks --task alarm --first "$room" --rooms 10 --agents random reflex reflex_alarm \
               --out "$R/$d/alarm_$(printf %03d "$room").csv"
             $PY -m fastenough.research.fire.run_tasks --task alarm --first "$room" --rooms 10 --agents reflex+batch reflex_alarm+batch \
               --out "$R/$d/alarm_batch_$(printf %03d "$room").csv"
           else
             $PY -m fastenough.research.fire.run_tasks --task combo --first "$room" --rooms 10 --agents random reflex reflex_alarm \
               reflex_step reflex_items_first reflex+batch reflex_alarm+batch reflex_step+batch reflex_items_first+batch \
               --out "$R/composed/combo_$(printf %03d "$room").csv"
           fi ;;
    fair) $PY -m fastenough.research.fire.oracle --task "$t" --first "$room" --rooms 1 --samples "$K" --bases $b \
            --out "$R/oracle_fair/${t}_$(printf %03d "$room").csv" ;;
    batch) $PY -m fastenough.research.fire.oracle --task "$t" --first "$room" --rooms 1 --bases $b \
             --out "$R/oracle_batch/${t}_$(printf %03d "$room").csv" ;;
  esac > "logs/door_fix/${t}_${room}_$3.log" 2>&1
}
export -f one
best() { $PY -c "import glob, json; f = glob.glob('$R/$1/validation_round*.json'); print(max(f, key=lambda p: json.load(open(p))['mean']).replace('validation', 'policy').replace('.json', '.py') if f else '')"; }
play() {  # task program out
  [ -f "$2" ] || return
  $PY -m fastenough.tasks.fire.validate --task "$1" --program "$2" --first 0 --rooms 50 --out "${3}_0_49.json" > /dev/null 2>&1 &
  $PY -m fastenough.tasks.fire.validate --task "$1" --program "$2" --first 50 --rooms 50 --out "${3}_50_99.json" > /dev/null 2>&1 &
}
(  # (3) the programs
  for t in alarm combo; do play $t "$(best compiled_planner/$t)" "$R/compiled_planner/$t/rooms"; done
  play alarm "$(best compiled/alarm)" "$R/compiled/alarm/rooms"
  for s in alarm glass people; do
    p=$(best compiled_planner/$s)
    for f in 0 50; do
      $PY -m fastenough.tasks.fire.validate --task combo --program "$p" --first $f --rooms 50 \
        --out "$R/composed_transfer/${s}_on_combo_rooms_$f.json" > /dev/null 2>&1 &
    done
  done
  for c in 0 1 2 3; do for f in 0 50; do
    $PY -m fastenough.tasks.fire.validate --task combo --program "$R/keep_learning/glass_to_combo/policy_round$c.py" --first $f \
      --rooms 50 --out "$R/keep_learning/glass_to_combo/round${c}_combo_rooms_$f.json" > /dev/null 2>&1 &
  done; done
  wait; echo "== programs done"
) &
(  # (4) the other rooms, alarm and combo only
  for t in alarm combo; do for c in one items4 items12 items16 left; do for f in 0 10 20 30 40; do
    p=$(best compiled_planner/$t); items=8; layout=one
    case $c in items*) items=${c#items} ;; *) layout=$c ;; esac
    $PY -m fastenough.tasks.fire.validate --task $t --program "$p" --first $f --rooms 10 --items $items --layout $layout \
      --out "$R/other_rooms/${t}_${c}_rooms_$(printf %03d $f).json" > /dev/null 2>&1 &
  done; done; done
  wait; echo "== other rooms done"
) &
for f in 0 10 20 30 40; do  # (5)
  FIRST=$f ROOMS=10 TASKS="alarm combo" TIMES="0 0.5 1.5 3 5 10 15 30" CAP=1000000 bash $S/thinking_time.sh "$PY" > logs/door_fix/think_$f.log 2>&1 &
done
{ for t in alarm combo; do for room in $(seq 0 10 90); do echo "$t $room rules"; done; done
  for t in alarm combo; do for room in $(seq 0 99); do echo "$t $room fair"; echo "$t $room batch"; done; done; } \
  | xargs -P 120 -L 1 bash -c 'one $0 $1 $2'  # (1), (2)
wait
echo "== done"; grep -l "Traceback\|GatewayStop" logs/door_fix/*.log logs/thinking_time/alarm_* logs/thinking_time/combo_* 2>/dev/null
