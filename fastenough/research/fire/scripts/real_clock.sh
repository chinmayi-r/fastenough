#!/usr/bin/env bash
# TASKS.md section 13 (Dec 2): Opus on the real clock. As experiment 1, but each call costs the robot the seconds it
# really took (--call-time measured; the gateway's 429 waits are not counted). Started after model_routers.sh ends,
# so the gateway is quieter and its load does not slow the answers. Fire, alarm, glass, combo, burst; rooms 0-49.
#   bash fastenough/research/fire/scripts/real_clock.sh <python> > logs/real_clock.log 2>&1
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1
PY=${1:-.venv/bin/python}
export PYTHONPATH="$ROOT" KT_API_BASE="${KT_API_BASE:?export KT_API_BASE (the gateway address) first}" FIRELAB_RATE_RETRIES=${FIRELAB_RATE_RETRIES:-200}
mkdir -p logs/real_clock
until grep -q "== done" logs/model_routers.log 2>/dev/null; do sleep 300; done
for t in ${TASKS:-fire alarm glass combo burst}; do  # Dec 3: TASKS=lockdown
  for f in 0 10 20 30 40; do
    KT_ANTHROPIC_KEY="$(cat ~/.anthropic_gateway_key)" $PY -m fastenough.research.fire.run_rooms --task $t --tag real_${t} \
      --first $f --rooms 10 --agents model --model claude-opus-5-5 --call-time measured --no-board \
      > logs/real_clock/${t}_$f.log 2>&1 &
  done
done
wait
echo "== done"; grep -l "GatewayStop\|Traceback" logs/real_clock/*.log
