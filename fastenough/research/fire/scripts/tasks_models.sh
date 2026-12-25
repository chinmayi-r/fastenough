#!/usr/bin/env bash
# Model agents on the alarm and glass tasks (fastenough/research/fire/TASKS.md), through the lab's model gateway. Run on della-tridao from the copy:
#   bash fastenough/research/fire/scripts/tasks_models.sh 2>&1 | tee logs/tasks_models.log
# The key is read from ~/.anthropic_gateway_key only inside the commands that call the model; it is never printed.
# A 429 is waited out (FIRELAB_RATE_RETRIES); a connection/certificate error stops a process (GatewayStop).
# Spending caps: FIRELAB_BUDGET_USD per Opus process (one per task, 15 rooms), LIMIT for each task's compile rounds.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1
PY=${PY:-.venv/bin/python}; OPUS_CAP=${OPUS_CAP:-5.40}; LIMIT=${LIMIT:-0.80}; TASKS=${TASKS:-alarm glass}
export PYTHONPATH="$ROOT" KT_API_BASE="${KT_API_BASE:?export KT_API_BASE (the gateway address) first}"
mkdir -p logs fastenough/research/fire/results/tasks/compiled
quiet() { grep -v "inertial\|b3Warning\|_link$\|pybullet build"; }

# Nov 25: 8 processes at once got a 429 from the gateway, so now one chain per task (two at once), each step after the
# last, and a 429 is waited out (60 s, 120 s, ... up to 600 s, at most FIRELAB_RATE_RETRIES times; this was asked for).
# Order per task: the written-program method first (Haiku plays 100-109, Opus writes, validate on 110-119, the best plays 0-49),
# then Opus before every command on rooms 0-14 (one Opus room cost 0.32 dollars through the gateway).
export FIRELAB_RATE_RETRIES=${FIRELAB_RATE_RETRIES:-20}
for t in $TASKS; do
  (
    OUT=fastenough/research/fire/results/tasks/compiled/$t; TRAIN=tasks_haiku_${t}
    echo "== $t [B] the written-program method"
    KT_ANTHROPIC_KEY="$(cat ~/.anthropic_gateway_key)" FIRELAB_BUDGET_USD=0.10 $PY -m fastenough.research.fire.run_rooms --task $t --tag $TRAIN \
      --first 100 --rooms 10 --agents model --model claude-haiku-5-5 --call-time measured --no-board 2>&1 | quiet | tail -3
    prev=""; val=""; spent=0
    for round in 1 2; do
      if ! $PY -c "import sys; sys.exit(0 if $spent < $LIMIT else 1)"; then echo "$t: compile limit reached"; break; fi
      if KT_ANTHROPIC_KEY="$(cat ~/.anthropic_gateway_key)" $PY -m fastenough.research.fire.compile --task $t --games fastenough/research/fire/results/firelab_sim/$TRAIN/games \
           --out $OUT --round $round ${prev:+--previous $prev} ${val:+--validation $val} > logs/tasks_compile_${t}_$round.log 2>&1; then
        $PY -m fastenough.tasks.fire.validate --task $t --program $OUT/policy_round$round.py --first 110 --rooms 10 \
          --out $OUT/validation_round$round.json 2>&1 | quiet | tail -2
        [ -f $OUT/validation_round$round.json ] && prev=$OUT/policy_round$round.py && val=$OUT/validation_round$round.json
      else
        echo "$t round $round: no accepted program"
      fi
      spent=$($PY -c "import glob, json; print(sum(json.load(open(p)).get('usage', {}).get('dollars', 0) for p in glob.glob('$OUT/compile_round*.json')))")
    done
    best=$($PY -c "import glob, json; f = glob.glob('$OUT/validation_round*.json'); print(max(f, key=lambda p: json.load(open(p))['mean']) if f else '')")
    if [ -n "$best" ]; then
      r=${best##*validation_round}; r=${r%.json}
      echo "$t: best round $r"
      $PY -m fastenough.tasks.fire.validate --task $t --program $OUT/policy_round$r.py --first 0 --rooms 50 --out $OUT/rooms_0_49.json 2>&1 | quiet | tail -2
    else
      echo "$t: no program played"
    fi
    echo "== $t [A] Opus before every command, 0.15 s declared per call, rooms 0-14"
    KT_ANTHROPIC_KEY="$(cat ~/.anthropic_gateway_key)" FIRELAB_BUDGET_USD=$OPUS_CAP $PY -m fastenough.research.fire.run_rooms --task $t \
      --tag tasks_opus_${t} --first 0 --rooms 15 --agents model --model claude-opus-5-5 --call-time declared \
      --seconds-per-call 0.15 --no-board > logs/tasks_opus_${t}.log 2>&1
    echo "== $t finished"
  ) > logs/tasks_chain_${t}.log 2>&1 &
done
wait
echo "== done"; grep -h "GatewayStop\|Error" logs/tasks_opus_*.log logs/tasks_chain_*.log logs/tasks_compile_*.log | sort | uniq -c | head
