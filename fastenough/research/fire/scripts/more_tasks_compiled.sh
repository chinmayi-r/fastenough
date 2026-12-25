#!/usr/bin/env bash
# The written-program method on the wind, flood, people and extinguisher tasks (TASKS.md section 6), through the lab's model gateway:
# Haiku plays rooms 100-109, Opus writes a program from those games (two rounds, 40 000 output tokens), the program is
# checked on rooms 110-119, and the better round plays rooms 0-49 and 50-99 (no model calls there).
# One chain per task, four at once. A 429 is waited out (FIRELAB_RATE_RETRIES); a connection or certificate error stops.
# The key is read from ~/.anthropic_gateway_key only inside the commands that call the model; it is never printed.
# With TEACHER=planner the writer learns from the fair oracle's games instead (TASKS.md section 10): no Haiku; the games
# are read from $R/tasks/planner_games/<task> (scripts/oracle_fair.sh writes them) and the programs go to
# $R/tasks/compiled_planner/<task>. Dec 3: SUFFIX=_w2 writes another program from the same games into
# compiled_planner/<task>_w2 (section 13, repeat writes).
#   bash fastenough/research/fire/scripts/more_tasks_compiled.sh <python> > logs/more_tasks_compiled.log 2>&1
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1
PY=${1:-.venv/bin/python}; LIMIT=${LIMIT:-3.0}; TASKS=${TASKS:-wind flood people extinguisher}; TEACHER=${TEACHER:-model}; SUFFIX=${SUFFIX:-}
export PYTHONPATH="$ROOT" KT_API_BASE="${KT_API_BASE:?export KT_API_BASE (the gateway address) first}" FIRELAB_RATE_RETRIES=${FIRELAB_RATE_RETRIES:-20}
export FIRELAB_WRITER_MAX_TOKENS=${FIRELAB_WRITER_MAX_TOKENS:-40000}
R=fastenough/research/fire/results
mkdir -p logs
quiet() { grep -v "inertial\|b3Warning\|_link$\|pybullet build"; }

for t in $TASKS; do
  (
    if [ "$TEACHER" = planner ]; then
      OUT=$R/tasks/compiled_planner/$t$SUFFIX; GAMES=$R/tasks/planner_games/$t
    else
      OUT=$R/tasks/compiled_more/$t; TRAIN=more_haiku_${t}; GAMES=$R/firelab_sim/$TRAIN/games
      echo "== $t: Haiku plays rooms 100-109"
      KT_ANTHROPIC_KEY="$(cat ~/.anthropic_gateway_key)" FIRELAB_BUDGET_USD=0.20 $PY -m fastenough.research.fire.run_rooms --task $t \
        --tag $TRAIN --first 100 --rooms 10 --agents model --model claude-haiku-5-5 --call-time measured --no-board 2>&1 | quiet | tail -3
    fi
    prev=""; val=""; spent=0
    for round in 1 2; do
      if ! $PY -c "import sys; sys.exit(0 if $spent < $LIMIT else 1)"; then echo "$t: spent $spent, no round $round"; break; fi
      if KT_ANTHROPIC_KEY="$(cat ~/.anthropic_gateway_key)" $PY -m fastenough.research.fire.compile --task $t \
           --teacher $TEACHER --games $GAMES --out $OUT --round $round ${prev:+--previous $prev} ${val:+--validation $val} \
           > logs/${TEACHER}_compile_${t}${SUFFIX}_$round.log 2>&1; then
        $PY -m fastenough.tasks.fire.validate --task $t --program $OUT/policy_round$round.py --first 110 --rooms 10 \
          --out $OUT/validation_round$round.json 2>&1 | quiet | tail -2
        [ -f $OUT/validation_round$round.json ] && prev=$OUT/policy_round$round.py && val=$OUT/validation_round$round.json
      else
        echo "$t round $round: no accepted program"; tail -4 logs/${TEACHER}_compile_${t}${SUFFIX}_$round.log
      fi
      spent=$($PY -c "import glob, json; print(sum(json.load(open(p)).get('usage', {}).get('dollars', 0) for p in glob.glob('$OUT/compile_round*.json')))")
      echo "$t: spent $spent after round $round"
    done
    best=$($PY -c "import glob, json; f = glob.glob('$OUT/validation_round*.json'); print(max(f, key=lambda p: json.load(open(p))['mean']) if f else '')")
    [ -n "$best" ] || { echo "$t: no program played"; exit 0; }
    r=${best##*validation_round}; r=${r%.json}
    echo "$t: best round $r"
    $PY -m fastenough.tasks.fire.validate --task $t --program $OUT/policy_round$r.py --first 0 --rooms 50 --out $OUT/rooms_0_49.json 2>&1 | quiet | tail -2
    $PY -m fastenough.tasks.fire.validate --task $t --program $OUT/policy_round$r.py --first 50 --rooms 50 --out $OUT/rooms_50_99.json 2>&1 | quiet | tail -2
    echo "== $t finished"
  ) > logs/${TEACHER}_compiled_${t}${SUFFIX}.log 2>&1 &
done
wait
echo "== done"
