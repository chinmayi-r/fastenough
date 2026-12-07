#!/usr/bin/env bash
# Experiment 1 (TASKS.md section 12): play again the rooms that thinking_time.sh left unplayed when a process reached
# the old 12-dollar cap (Dec 2, on Liane's word: no cap). Reads lines "task seconds room" on stdin; one process per
# room, writing rows_<room>.csv beside the others in results/firelab_sim/think_<task>_<s>s/.
#   bash fastenough/research/fire/scripts/thinking_time_fill.sh <python> < missing.txt > logs/thinking_time_fill.log 2>&1
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1
PY=${1:-.venv/bin/python}
export PYTHONPATH="$ROOT" KT_API_BASE="${KT_API_BASE:?export KT_API_BASE (the gateway address) first}" FIRELAB_RATE_RETRIES=${FIRELAB_RATE_RETRIES:-200}
mkdir -p logs/thinking_time
while read -r t s room; do
  [ -z "$t" ] && continue
  KT_ANTHROPIC_KEY="$(cat ~/.anthropic_gateway_key)" FIRELAB_BUDGET_USD=1000000 $PY -m fastenough.research.fire.run_rooms \
    --task $t --tag think_${t}_${s}s --first $room --rooms 1 --agents model --model claude-opus-5-5 \
    --call-time declared --seconds-per-call $s --no-board > logs/thinking_time/${t}_${s}s_fill_$room.log 2>&1 &
done
wait
echo "== done"; grep -l "GatewayStop\|Traceback" logs/thinking_time/*_fill_*.log