#!/usr/bin/env bash
# TASKS.md section 11, experiment 1: thinking time against score (Tom's question, Dec 1). Opus decides before every
# command, and each decision is charged a fixed time whatever it really took (--call-time declared): 0, 1.5, 5, 15 and
# 30 seconds, i.e. 0 to 300 ticks of standing still. Each time is played anew, because a slower robot meets other
# states. Rooms 0-19 of fire, alarm and glass; one process per task and time (15 at once), through Terry's gateway.
# One Opus room cost about 0.32 dollars on Nov 25, so about 100 dollars in all. Dec 2, on Liane's word, no spending cap (CAP defaults to a million).
# A 429 is waited out; a connection or certificate error stops a process. KT_API_BASE must be exported; the key is read
# only inside the command that calls the model and never printed.
# Dec 1, on Liane's word ("don't be afraid of the price"), widened: FIRST/ROOMS/TASKS/TIMES pick another block
# (rooms 20-49 of the same; times 0.5, 3, 10 s; the composed tasks), each launch its own log.
#   bash fastenough/research/fire/scripts/thinking_time.sh <python> > logs/thinking_time.log 2>&1
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1
PY=${1:-.venv/bin/python}; TASKS=${TASKS:-fire alarm glass}; TIMES=${TIMES:-0 1.5 5 15 30}; ROOMS=${ROOMS:-20}; FIRST=${FIRST:-0}
export PYTHONPATH="$ROOT" KT_API_BASE="${KT_API_BASE:?export KT_API_BASE (the gateway address) first}" FIRELAB_RATE_RETRIES=${FIRELAB_RATE_RETRIES:-20}
mkdir -p logs/thinking_time
for t in $TASKS; do
  for s in $TIMES; do
    KT_ANTHROPIC_KEY="$(cat ~/.anthropic_gateway_key)" FIRELAB_BUDGET_USD=${CAP:-1000000} $PY -m fastenough.research.fire.run_rooms \
      --task $t --tag think_${t}_${s}s --first $FIRST --rooms $ROOMS --agents model --model claude-opus-5-5 \
      --call-time declared --seconds-per-call $s --no-board > logs/thinking_time/${t}_${s}s_$FIRST.log 2>&1 &
  done
done
wait
echo "== done"; grep -l "GatewayStop\|Traceback" logs/thinking_time/*.log
