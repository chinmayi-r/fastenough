#!/usr/bin/env bash
# TASKS.md section 13, repeat writes (Dec 3, on Liane's word): every result so far rests on ONE writer call, and three
# writes from the same reviews came out up to 0.18 apart. Two sets of repeats, all at once:
#   (a) route or plan: writes 4 and 5 of the rewritten program and of the router (fire, burst), so 5 of each;
#   (b) the program taught by the planner's games: writes 2-5 on fire, combo, burst and lockdown (compiled_planner/<task>_w<n>),
#       each the usual two rounds, played on rooms 0-49 and 50-99.
#   bash fastenough/research/fire/scripts/repeat_writes.sh <python> > logs/repeat_writes.log 2>&1
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1
PY=${1:-.venv/bin/python}; S=fastenough/research/fire/scripts
: "${KT_API_BASE:?export KT_API_BASE (the gateway address) first}"; export FIRELAB_RATE_RETRIES=${FIRELAB_RATE_RETRIES:-200}
WRITES="4 5" bash $S/route_or_plan.sh "$PY" > logs/route_or_plan_w45.log 2>&1 &
for w in 2 3 4 5; do
  TEACHER=planner TASKS="fire combo burst lockdown" SUFFIX=_w$w LIMIT=100 bash $S/more_tasks_compiled.sh "$PY" \
    > logs/repeat_compiled_w$w.log 2>&1 &
done
wait
echo "== done"; grep -l "Traceback\|GatewayStop" logs/route_or_plan/*_w[45]*.log logs/planner_compile_*_w*.log 2>/dev/null
