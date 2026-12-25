#!/usr/bin/env bash
# TASKS.md section 13 (Dec 2): the question of Dec 1, is it easier to learn WHEN to think than WHAT to do? From the very same
# reviews (the fair oracle's verdicts on the fire program's decisions in rooms 100-109, keep_learning/fire_to_<task>/
# review_round1) Opus writes, three times each: (a) a new program (compile.py --review), (b) a router over the old
# program (router.py --write). Write 1 of each exists already (keep_learning round 1, router/compiled_<task>); this
# adds writes 2 and 3 and plays them: programs on rooms 0-49, routers with the fair oracle at T = 15 and 50 on rooms 0-49.
# Dec 3: WRITES="4 5" adds more writes the same way (section 13, repeat writes); programs are also played on rooms 50-99.
#   bash fastenough/research/fire/scripts/route_or_plan.sh <python> > logs/route_or_plan.log 2>&1
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1
PY=${1:-.venv/bin/python}; WRITES=${WRITES:-2 3}; K=${K:-4}; JOBS=${JOBS:-100}; R=fastenough/research/fire/results/tasks; O=$R/route_or_plan
export PYTHONPATH="$ROOT" KT_API_BASE="${KT_API_BASE:?export KT_API_BASE (the gateway address) first}" FIRELAB_RATE_RETRIES=${FIRELAB_RATE_RETRIES:-200}
export FIRELAB_WRITER_MAX_TOKENS=${FIRELAB_WRITER_MAX_TOKENS:-40000} PY K R O
mkdir -p logs/route_or_plan "$O"
PROGRAM=$R/keep_learning/fire_to_fire/policy_round0.py; VAL=$($PY -c "import glob, json; f = glob.glob('$R/compiled_planner/fire/validation_round*.json'); print(max(f, key=lambda p: json.load(open(p))['mean']))")
export PROGRAM
for t in fire burst; do
  reviews=$R/keep_learning/fire_to_$t/review_round1
  for w in $WRITES; do
    KT_ANTHROPIC_KEY="$(cat ~/.anthropic_gateway_key)" $PY -m fastenough.research.fire.compile --task "$t" --teacher planner \
      --games "$R/planner_games/fire" --out "$O/${t}_program_w$w" --round 1 --previous "$PROGRAM" --validation "$VAL" \
      --review $reviews/review_*.json > "logs/route_or_plan/${t}_program_w$w.log" 2>&1 \
      && $PY -m fastenough.tasks.fire.validate --task "$t" --program "$O/${t}_program_w$w/policy_round1.py" --first 0 --rooms 50 \
           --out "$O/${t}_program_w${w}_rooms_0.json" >> "logs/route_or_plan/${t}_program_w$w.log" 2>&1 \
      && $PY -m fastenough.tasks.fire.validate --task "$t" --program "$O/${t}_program_w$w/policy_round1.py" --first 50 --rooms 50 \
           --out "$O/${t}_program_w${w}_rooms_50.json" >> "logs/route_or_plan/${t}_program_w$w.log" 2>&1 &
    KT_ANTHROPIC_KEY="$(cat ~/.anthropic_gateway_key)" $PY -m fastenough.research.fire.router --write --task "$t" --program "$PROGRAM" \
      --review $reviews/review_*.json --out "$O/${t}_router_w$w" > "logs/route_or_plan/${t}_router_w$w.log" 2>&1 &
  done
done
wait
echo "== written"
one() {  # task write T room
  [ -f "$O/$1_router_w$2/router.py" ] || return
  $PY -m fastenough.research.fire.router --task "$1" --program "$PROGRAM" --router "$O/$1_router_w$2/router.py" --think-ticks "$3" \
    --first "$4" --rooms 1 --samples "$K" --bases reflex+batch --out "$O/$1_router_w$2_T$3_$(printf %03d "$4").csv" \
    > "logs/route_or_plan/$1_router_w$2_$3_$4.log" 2>&1
}
export -f one
for t in fire burst; do for w in $WRITES; do for T in 15 50; do for room in $(seq 0 49); do echo "$t $w $T $room"; done; done; done; done \
  > "logs/route_or_plan/jobs_${WRITES// /_}.txt"
xargs -P "$JOBS" -L 1 bash -c 'one $0 $1 $2 $3' < "logs/route_or_plan/jobs_${WRITES// /_}.txt"
echo "== done"; grep -l "Traceback\|GatewayStop" logs/route_or_plan/*.log
