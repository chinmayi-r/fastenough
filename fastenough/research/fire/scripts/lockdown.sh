#!/usr/bin/env bash
# TASKS.md section 13 (Dec 2): the lockdown task, made so that knowing WHEN to think should pay. Everything the other
# tasks have, then the router: (1) the fast rules, rooms 0-99; (2) the oracle and the fair oracle, rooms 0-99;
# (3) the planner's games on rooms 100-109 and a program taught by them; (4) the fire program on lockdown (it never
# saw an alarm); (5) the fire program keeps learning on lockdown from the critic, 3 rounds; (6) once round 1's reviews
# exist, the routers over the fire program (never, new, compiled, always, oracle; Opus and Haiku as routers and as
# deciders); (7) Opus live at 0-10 s a call. KT_API_BASE must be exported.
#   bash fastenough/research/fire/scripts/lockdown.sh <python> > logs/lockdown.log 2>&1
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1; export PYTHONPATH="$ROOT"
PY=${1:-.venv/bin/python}; K=${K:-4}; R=fastenough/research/fire/results/tasks; S=fastenough/research/fire/scripts
export PY K R KT_API_BASE="${KT_API_BASE:?export KT_API_BASE (the gateway address) first}" FIRELAB_RATE_RETRIES=${FIRELAB_RATE_RETRIES:-200}
mkdir -p logs/lockdown "$R/composed" "$R/oracle_batch" "$R/oracle_fair" "$R/planner_games" "$R/composed_transfer"
B="reflex+batch reflex_alarm+batch"; export B
one() {  # room mode
  case $2 in
    rules) $PY -m fastenough.research.fire.run_tasks --task lockdown --first "$1" --rooms 10 \
             --agents random reflex reflex_alarm reflex+batch reflex_alarm+batch --out "$R/composed/lockdown_$(printf %03d "$1").csv" ;;
    train) $PY -m fastenough.research.fire.oracle --task lockdown --first "$1" --rooms 1 --samples "$K" --bases $B \
             --games "$R/planner_games/lockdown" --out "$R/planner_games/lockdown_$1.csv" ;;
    fair) $PY -m fastenough.research.fire.oracle --task lockdown --first "$1" --rooms 1 --samples "$K" --bases $B \
            --out "$R/oracle_fair/lockdown_$(printf %03d "$1").csv" ;;
    batch) $PY -m fastenough.research.fire.oracle --task lockdown --first "$1" --rooms 1 --bases $B \
             --out "$R/oracle_batch/lockdown_$(printf %03d "$1").csv" ;;
  esac > "logs/lockdown/${1}_$2.log" 2>&1
}
export -f one
FIRE=$($PY -c "import glob, json; f = glob.glob('$R/compiled_planner/fire/validation_round*.json'); print(max(f, key=lambda p: json.load(open(p))['mean']).replace('validation', 'policy').replace('.json', '.py'))")
for f in 0 50; do  # (4)
  $PY -m fastenough.tasks.fire.validate --task lockdown --program "$FIRE" --first $f --rooms 50 \
    --out "$R/composed_transfer/fire_on_lockdown_rooms_$f.json" > logs/lockdown/transfer_$f.log 2>&1 &
done
(  # (3)
  for room in $(seq 100 109); do echo "$room train"; done | xargs -P 10 -L 1 bash -c 'one $0 $1'
  LIMIT=100 TEACHER=planner TASKS=lockdown bash $S/more_tasks_compiled.sh "$PY" > logs/lockdown/compiled.log 2>&1; echo "== program done"
) &
STREAMS="fire:lockdown:3" bash $S/keep_learning.sh "$PY" > logs/lockdown/keep_learning.log 2>&1 &  # (5)
TASKS=lockdown BASES="$B" bash $S/router.sh "$PY" > logs/lockdown/router.log 2>&1 &  # (6), waits for the reviews
TASKS=lockdown BASES="$B" bash $S/model_routers.sh "$PY" > logs/lockdown/model_routers.log 2>&1 &
for f in 0 10 20 30 40; do  # (7)
  FIRST=$f ROOMS=10 TASKS=lockdown TIMES="0 0.5 1.5 3 5 10" CAP=1000000 bash $S/thinking_time.sh "$PY" > logs/lockdown/think_$f.log 2>&1 &
done
{ for room in $(seq 0 10 90); do echo "$room rules"; done
  for room in $(seq 0 99); do echo "$room fair"; echo "$room batch"; done; } | xargs -P 100 -L 1 bash -c 'one $0 $1'  # (1), (2)
wait
echo "== done"; grep -l "Traceback\|GatewayStop" logs/lockdown/*.log logs/router/lockdown* logs/model_routers/lockdown* logs/keep_learning/fire_to_lockdown* 2>/dev/null
