#!/usr/bin/env bash
# The written-program method on the alarm and glass tasks, second try (fastenough/research/fire/TASKS.md section 5). The first try stopped at max_tokens in all
# four rounds, so the writer now gets 40 000 output tokens (FIRELAB_WRITER_MAX_TOKENS). It reuses the Haiku games from the
# first try (fastenough/research/fire/results/firelab_sim/tasks_haiku_<task>/games) and writes to fastenough/research/fire/results/tasks/compiled_v2/<task>.
# Round 2 runs only if round 1 cost under LIMIT dollars. A 429 is waited out (FIRELAB_RATE_RETRIES); a connection or
# certificate error stops. The key is read from ~/.anthropic_gateway_key only inside the command that calls the model.
#   bash fastenough/research/fire/scripts/tasks_compile_rerun.sh > logs/tasks_compile_rerun.log 2>&1
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1
PY=${PY:-.venv/bin/python}; LIMIT=${LIMIT:-1.0}; TASKS=${TASKS:-alarm glass}
export PYTHONPATH="$ROOT" KT_API_BASE="${KT_API_BASE:?export KT_API_BASE (the gateway address) first}" FIRELAB_RATE_RETRIES=${FIRELAB_RATE_RETRIES:-20}
export FIRELAB_WRITER_MAX_TOKENS=${FIRELAB_WRITER_MAX_TOKENS:-40000}
mkdir -p logs
quiet() { grep -v "inertial\|b3Warning\|_link$\|pybullet build"; }

for t in $TASKS; do
  (
    OUT=fastenough/research/fire/results/tasks/compiled_v2/$t; GAMES=fastenough/research/fire/results/firelab_sim/tasks_haiku_${t}/games
    prev=""; val=""; spent=0
    for round in 1 2; do
      if ! $PY -c "import sys; sys.exit(0 if $spent < $LIMIT else 1)"; then echo "$t: spent $spent, no round $round"; break; fi
      if KT_ANTHROPIC_KEY="$(cat ~/.anthropic_gateway_key)" $PY -m fastenough.research.fire.compile --task $t --games $GAMES --out $OUT \
           --round $round ${prev:+--previous $prev} ${val:+--validation $val} > logs/tasks_compile_v2_${t}_$round.log 2>&1; then
        $PY -m fastenough.tasks.fire.validate --task $t --program $OUT/policy_round$round.py --first 110 --rooms 10 \
          --out $OUT/validation_round$round.json 2>&1 | quiet | tail -2
        [ -f $OUT/validation_round$round.json ] && prev=$OUT/policy_round$round.py && val=$OUT/validation_round$round.json
      else
        echo "$t round $round: no accepted program"; tail -4 logs/tasks_compile_v2_${t}_$round.log
      fi
      spent=$($PY -c "import glob, json; print(sum(json.load(open(p)).get('usage', {}).get('dollars', 0) for p in glob.glob('$OUT/compile_round*.json')))")
      echo "$t: spent $spent after round $round"
    done
    best=$($PY -c "import glob, json; f = glob.glob('$OUT/validation_round*.json'); print(max(f, key=lambda p: json.load(open(p))['mean']) if f else '')")
    [ -n "$best" ] || { echo "$t: no program played"; exit 0; }
    r=${best##*validation_round}; r=${r%.json}
    echo "$t: best round $r"
    $PY -m fastenough.tasks.fire.validate --task $t --program $OUT/policy_round$r.py --first 0 --rooms 50 --out $OUT/rooms_0_49.json 2>&1 | quiet | tail -2
  ) > logs/tasks_compile_rerun_${t}.log 2>&1 &
done
wait
echo "== done"
