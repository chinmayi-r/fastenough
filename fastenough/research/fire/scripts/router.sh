#!/usr/bin/env bash
# TASKS.md section 11, experiment 2: when to think. The fire task's planner-taught program (section 10) plays fire and
# burst; before each command a router decides whether the robot stands still for T ticks while the fair oracle chooses
# (router.py). Routers: never, always, new (a simple rule), oracle (thinks exactly where it pays; an upper bound) and
# compiled (Opus writes it from the critic's reviews of the program on training rooms 100-109, which keep_learning.sh
# makes: keep_learning/fire_to_fire/review_round1 and fire_to_burst/review_round1). T = 15 and 50 ticks (1.5 and 5 s).
# Rooms 0-49, one room per job. The writer goes through the lab's model gateway (2 calls); KT_API_BASE must be exported.
#   bash fastenough/research/fire/scripts/router.sh <python> > logs/router.log 2>&1
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1
PY=${1:-.venv/bin/python}; K=${K:-4}; JOBS=${JOBS:-100}; R=fastenough/research/fire/results/tasks
export PYTHONPATH="$ROOT" KT_API_BASE="${KT_API_BASE:?export KT_API_BASE (the gateway address) first}" FIRELAB_RATE_RETRIES=${FIRELAB_RATE_RETRIES:-20}
BASES=${BASES:-reflex+batch}; export FIRELAB_WRITER_MAX_TOKENS=${FIRELAB_WRITER_MAX_TOKENS:-40000} PY K R BASES
mkdir -p logs/router "$R/router"
PROGRAM=$($PY -c "import glob, json; f = glob.glob('$R/compiled_planner/fire/validation_round*.json'); print(max(f, key=lambda p: json.load(open(p))['mean']).replace('validation', 'policy').replace('.json', '.py'))")
export PROGRAM

TASKS=${TASKS:-fire burst}  # Dec 2: TASKS=lockdown for the task made for the router
for t in $TASKS; do  # the compiled routers, once the reviews are there
  reviews=$R/keep_learning/fire_to_$t/review_round1
  until [ "$(ls $reviews/review_*.json 2>/dev/null | wc -l)" -ge 10 ]; do sleep 300; done
  KT_ANTHROPIC_KEY="$(cat ~/.anthropic_gateway_key)" $PY -m fastenough.research.fire.router --write --task $t --program "$PROGRAM" \
    --review $reviews/review_*.json --out "$R/router/compiled_$t" > logs/router/write_$t.log 2>&1 || echo "$t: no router accepted"
done
echo "== routers written"

one() {  # task router T room
  local r=$2; [ "$r" = compiled ] && r=$R/router/compiled_$1/router.py
  [ "$2" = compiled ] && [ ! -f "$r" ] && return
  $PY -m fastenough.research.fire.router --task "$1" --program "$PROGRAM" --router "$r" --think-ticks "$3" --first "$4" --rooms 1 \
    --samples "$K" --bases $BASES --out "$R/router/${1}_${2}_T$3_$(printf %03d "$4").csv" > "logs/router/${1}_${2}_$3_$4.log" 2>&1
}
export -f one
{
  for t in $TASKS; do for room in $(seq 0 49); do echo "$t never 0 $room"; done; done
  for t in $TASKS; do for T in 15 50; do for r in new compiled always oracle; do for room in $(seq 0 49); do echo "$t $r $T $room"; done; done; done; done
} > logs/router/jobs_${TASKS// /_}.txt
xargs -P "$JOBS" -L 1 bash -c 'one $0 $1 $2 $3' < logs/router/jobs_${TASKS// /_}.txt
echo "== done"; grep -l "Traceback\|GatewayStop" logs/router/*.log
