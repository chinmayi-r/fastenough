#!/usr/bin/env bash
# TASKS.md section 16 (Dec 18): the lock tasks. Does a problem the preparation never saw make thinking on the spot pay?
#   1. The planner (fair oracle, K=4, bases reflex+batch) plays lock rooms 100-109 and saves its games. Training
#      rooms draw only TRAIN rule kinds, and the planner replays the true room, so it knows their code: it is the
#      teacher with a solver for the training kinds only.
#   2. Opus writes 5 programs from those games (more_tasks_compiled.sh: 2 rounds, validation on rooms 110-119).
#   3. The write chosen on validation plays rooms 0-49 of lock, lock_n25, lock_n50 and lock_n100 (no model).
#   4. Opus chooses every command live on the same four tasks at 0, 0.5, 1.5 and 3 s a call (declared), and last,
#      once the other runs on the gateway are done, on the real clock.
# Steps 1-3 call no model but the writer. KT_API_BASE must be exported; the key is read from ~/.anthropic_gateway_key
# only inside the commands that call the model and never printed. 429s are waited out; no spending cap (Liane, Dec 18).
#   bash fastenough/research/fire/scripts/lock_experiment.sh <python> > logs/lock_experiment.log 2>&1
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1
PY=${1:-.venv/bin/python}; K=${K:-4}; P_MODEL=${P_MODEL:-20}
LOCKS=${LOCKS:-lock lock_n25 lock_n50 lock_n100}
export PYTHONPATH="$ROOT" KT_API_BASE="${KT_API_BASE:?export KT_API_BASE (the gateway address) first}" FIRELAB_RATE_RETRIES=${FIRELAB_RATE_RETRIES:-200}
R=fastenough/research/fire/results/tasks; L=$R/lock
mkdir -p logs/lock "$L" "$R/planner_games/lock" "$R/oracle_fair"
export PY K R L

echo "== 1. planner games, rooms 100-109: $(date)"
for room in $(seq 100 109); do
  [ -f "$R/planner_games/lock/room_${room}_model.jsonl" ] && continue
  $PY -m fastenough.research.fire.oracle --task lock --first "$room" --rooms 1 --samples "$K" --bases reflex+batch \
    --out "$R/oracle_fair/lock_train_$room.csv" --games "$R/planner_games/lock" > "logs/lock/train_$room.log" 2>&1 &
done
wait
ls "$R/planner_games/lock" | wc -l

echo "== 2. five program writes: $(date)"
for w in "" _w2 _w3 _w4 _w5; do
  TEACHER=planner TASKS=lock SUFFIX=$w LIMIT=100 bash fastenough/research/fire/scripts/more_tasks_compiled.sh "$PY" \
    > "logs/lock/compile$w.log" 2>&1 &
done
wait
PROGRAM=$($PY - "$R/compiled_planner" <<'EOF'
import glob, json, sys
root = sys.argv[1]
files = [p for d in [f"{root}/lock"] + sorted(glob.glob(f"{root}/lock_w*")) for p in glob.glob(f"{d}/validation_round*.json")]
best = max(files, key=lambda p: json.load(open(p))["mean"])
print(best.replace("validation", "policy").replace(".json", ".py"))
EOF
)
echo "chosen program: $PROGRAM"; echo "$PROGRAM" > "$L/chosen_program.txt"

echo "== 3. the program on the four tasks, rooms 0-49: $(date)"
for t in $LOCKS; do
  $PY -m fastenough.tasks.fire.validate --task "$t" --program "$PROGRAM" --first 0 --rooms 50 --out "$L/program_${t}_rooms_0_49.json" \
    > "logs/lock/program_$t.log" 2>&1 &
done

echo "== 4. Opus live, declared times: $(date)"
live() {  # task seconds|real first
  local how="--call-time declared --seconds-per-call $2" tag="think_$1_$2s"
  [ "$2" = real ] && how="--call-time measured" && tag="real_$1"
  KT_ANTHROPIC_KEY="$(cat ~/.anthropic_gateway_key)" FIRELAB_BUDGET_USD=1000000 $PY -m fastenough.research.fire.run_rooms --task "$1" \
    --tag "$tag" --first "$3" --rooms 10 --agents model --model claude-opus-5-5 $how --no-board > "logs/lock/live_$1_$2_$3.log" 2>&1
}
export -f live
for t in $LOCKS; do for s in 0 0.5 1.5 3; do for f in 0 10 20 30 40; do echo "$t $s $f"; done; done; done \
  | xargs -P "$P_MODEL" -L 1 bash -c 'live "$0" "$1" "$2"'
wait
echo "== 4. Opus live, real clock (after the other gateway runs): $(date)"
until grep -q "== done" logs/program_or_playbook.log 2>/dev/null && grep -q "== done" logs/novelty_map.log 2>/dev/null; do sleep 300; done
for t in $LOCKS; do for f in 0 10 20 30 40; do echo "$t real $f"; done; done | xargs -P 12 -L 1 bash -c 'live "$0" "$1" "$2"'
echo "== done: $(date)"; grep -l "GatewayStop\|Traceback" logs/lock/*.log
