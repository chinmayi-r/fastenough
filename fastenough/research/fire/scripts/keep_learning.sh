#!/usr/bin/env bash
# TASKS.md section 11, experiments 4 and 5: the planner as a critic (critic.py), and a program that keeps learning.
# A "stream" starts from a planner-taught program of section 10 and runs CYCLES rounds of:
#   the program plays 10 training rooms of TASK while the fair oracle scores every command it chose (critic.py);
#   Opus rewrites the program from the same planner games as before plus the decisions where the planner disagreed
#   (compile.py --review); the new program is checked on rooms 110-119 and plays rooms 0-99 of TASK and of START's task
#   (did it forget?). Each round uses new training rooms (100-109, 120-129, 130-139, ...); a last critic pass measures
#   how often the final program still needs the planner.
# Experiment 4: fire -> fire and extinguisher -> extinguisher, 1 round (close the search gap).
# Experiment 5: fire -> burst and glass -> combo, 3 rounds (a hazard the program never saw; does it need the planner less?).
# Through the lab's model gateway, about 1.2 dollars a round. KT_API_BASE must be exported; the key is never printed.
#   bash fastenough/research/fire/scripts/keep_learning.sh <python> > logs/keep_learning.log 2>&1
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1
PY=${1:-.venv/bin/python}; K=${K:-4}; R=fastenough/research/fire/results/tasks
export PYTHONPATH="$ROOT" KT_API_BASE="${KT_API_BASE:?export KT_API_BASE (the gateway address) first}" FIRELAB_RATE_RETRIES=${FIRELAB_RATE_RETRIES:-20}
export FIRELAB_WRITER_MAX_TOKENS=${FIRELAB_WRITER_MAX_TOKENS:-40000}
mkdir -p logs/keep_learning
quiet() { grep -v "inertial\|b3Warning\|_link$\|pybullet build"; }
bases() { case $1 in fire|burst) echo "reflex+batch" ;; extinguisher) echo "reflex+batch reflex_guard+batch" ;;
                     combo) echo "reflex+batch reflex_step+batch" ;; lockdown) echo "reflex+batch reflex_alarm+batch" ;; esac; }
best() { $PY -c "import glob, json; f = glob.glob('$R/compiled_planner/$1/validation_round*.json'); print(max(f, key=lambda p: json.load(open(p))['mean']).replace('validation', 'policy').replace('.json', '.py'))"; }

stream() {  # start task, then the rounds
  local start=$1 task=$2 cycles=$3 name="${1}_to_$2" out prog val c first
  out=$R/keep_learning/$name; mkdir -p "$out"
  prog=$(best "$start"); val=${prog/policy/validation}; val=${val%.py}.json
  cp "$prog" "$out/policy_round0.py"
  for c in $(seq 1 "$cycles"); do
    first=$((c == 1 ? 100 : 100 + 10 * c))  # 100, 120, 130, ...
    echo "== $name round $c: critic on rooms $first-$((first + 9))"
    for room in $(seq "$first" $((first + 9))); do
      $PY -m fastenough.research.fire.critic --task "$task" --program "$prog" --first "$room" --rooms 1 --samples "$K" \
        --bases $(bases "$task") --out "$out/review_round$c" > "logs/keep_learning/${name}_critic_${c}_$room.log" 2>&1 &
    done
    wait
    echo "== $name round $c: writer"
    if KT_ANTHROPIC_KEY="$(cat ~/.anthropic_gateway_key)" $PY -m fastenough.research.fire.compile --task "$task" --teacher planner \
         --games "$R/planner_games/$start" --out "$out" --round "$c" --previous "$prog" --validation "$val" \
         --review "$out"/review_round$c/review_*.json > "logs/keep_learning/${name}_compile_$c.log" 2>&1; then
      prog=$out/policy_round$c.py; val=$out/validation_round$c.json
      $PY -m fastenough.tasks.fire.validate --task "$task" --program "$prog" --first 110 --rooms 10 --out "$val" 2>&1 | quiet | tail -1
      for t in $(echo "$task $start" | tr ' ' '\n' | sort -u); do
        for f in 0 50; do
          $PY -m fastenough.tasks.fire.validate --task "$t" --program "$prog" --first $f --rooms 50 \
            --out "$out/round${c}_${t}_rooms_$f.json" > "logs/keep_learning/${name}_test_${c}_${t}_$f.log" 2>&1 &
        done
      done
    else
      echo "$name round $c: no accepted program; the previous one stays"; tail -3 "logs/keep_learning/${name}_compile_$c.log"
    fi
  done
  wait
  first=$((100 + 10 * (cycles + 1)))
  echo "== $name: last critic, rooms $first-$((first + 9))"
  for room in $(seq "$first" $((first + 9))); do
    $PY -m fastenough.research.fire.critic --task "$task" --program "$prog" --first "$room" --rooms 1 --samples "$K" \
      --bases $(bases "$task") --out "$out/review_final" > "logs/keep_learning/${name}_critic_final_$room.log" 2>&1 &
  done
  for f in 0 50; do  # the starting program on the new task, for the comparison
    $PY -m fastenough.tasks.fire.validate --task "$task" --program "$out/policy_round0.py" --first $f --rooms 50 \
      --out "$out/round0_${task}_rooms_$f.json" > "logs/keep_learning/${name}_test_0_$f.log" 2>&1 &
  done
  wait
  echo "== $name finished"
}

if [ -n "${STREAMS:-}" ]; then  # Dec 2: other streams, "start:task:rounds ..." (e.g. STREAMS="fire:lockdown:3")
  for s in $STREAMS; do IFS=: read -r a b n <<< "$s"; stream "$a" "$b" "$n" > "logs/keep_learning/${a}_to_$b.log" 2>&1 & done
  wait; echo "== done"; exit 0
fi
stream fire fire 1 > logs/keep_learning/fire_to_fire.log 2>&1 &
stream extinguisher extinguisher 1 > logs/keep_learning/extinguisher_to_extinguisher.log 2>&1 &
if [ -z "${SKIP_NEW:-}" ]; then
  stream fire burst 3 > logs/keep_learning/fire_to_burst.log 2>&1 &
  stream glass combo 3 > logs/keep_learning/glass_to_combo.log 2>&1 &
fi
wait
echo "== done"; grep -l "GatewayStop\|Traceback" logs/keep_learning/*.log
