#!/usr/bin/env bash
# TASKS.md section 13, experiment 2 continued (Dec 2): a language model as the router. The fire task's planner-taught
# program proposes; before each command a model decides whether to stop for the fair oracle (T ticks of standing).
#   model:<id>  asked "the program's command now, or the planner?" (a separate router model)
#   self:<id>   shown the whole menu plus "ask the planner": one model that decides for itself (Liane's question)
# The model's own answer is charged at its real time (--call-time measured; the gateway's 429 waits are not counted).
# Opus and Haiku, fire and burst, T = 15 and 50, rooms 0-49, one room per job. KT_API_BASE must be exported.
#   bash fastenough/research/fire/scripts/model_routers.sh <python> > logs/model_routers.log 2>&1
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1
PY=${1:-.venv/bin/python}; K=${K:-4}; JOBS=${JOBS:-120}; R=fastenough/research/fire/results/tasks
export PYTHONPATH="$ROOT" KT_API_BASE="${KT_API_BASE:?export KT_API_BASE (the gateway address) first}" FIRELAB_RATE_RETRIES=${FIRELAB_RATE_RETRIES:-200}
BASES=${BASES:-reflex+batch}; export PY K R BASES
mkdir -p logs/model_routers "$R/router"
PROGRAM=$($PY -c "import glob, json; f = glob.glob('$R/compiled_planner/fire/validation_round*.json'); print(max(f, key=lambda p: json.load(open(p))['mean']).replace('validation', 'policy').replace('.json', '.py'))")
export PROGRAM
one() {  # task router T room
  local tag=${2/claude-/}; tag=${tag/-5-5/}; tag=${tag/:/_}
  KT_ANTHROPIC_KEY="$(cat ~/.anthropic_gateway_key)" $PY -m fastenough.research.fire.router --task "$1" --program "$PROGRAM" \
    --router "$2" --think-ticks "$3" --first "$4" --rooms 1 --samples "$K" --bases $BASES \
    --out "$R/router/${1}_${tag}_T$3_$(printf %03d "$4").csv" > "logs/model_routers/${1}_${tag}_$3_$4.log" 2>&1
}
export -f one
TASKS=${TASKS:-fire burst}
for t in $TASKS; do for T in 15 50; do for r in model:claude-opus-5-5 self:claude-opus-5-5 model:claude-haiku-5-5 self:claude-haiku-5-5; do
  for room in $(seq 0 49); do echo "$t $r $T $room"; done; done; done; done > logs/model_routers/jobs_${TASKS// /_}.txt
xargs -P "$JOBS" -L 1 bash -c 'one $0 $1 $2 $3' < logs/model_routers/jobs_${TASKS// /_}.txt
echo "== done"; grep -l "Traceback\|GatewayStop" logs/model_routers/*.log
