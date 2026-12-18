#!/usr/bin/env bash
# TASKS.md section 15 (Dec 18): surprises or novelty? Where does thinking on the spot pay?
# Hypothesis: a hidden event does not make live thinking pay (the response to it can be prepared); a new problem does.
# Three parts, rooms 0-49:
#   A  every task's program (the write chosen on validation rooms 110-119) plays every task: a 10 x 10 matrix.
#      The loss of task A's program on task B against B's own program measures how new B is to what A prepared for.
#   B  the planner thinking at every decision while the robot stands, T = 5, 15, 50 ticks (0.5, 1.5, 5 s), on all ten
#      tasks (router.py --router always), each task with its own base rules (section 12-13 used reflex+batch only, so
#      those runs are not reused).
#   C  Opus choosing every command live on wind, flood, people, extinguisher at 0, 0.5, 1.5, 3 s a call (declared)
#      and on the real clock (the other six tasks are section 13's). The real clock waits until program_or_playbook.sh
#      is done, so its load does not slow the answers.
# A and B call no model. C goes through Terry's gateway: KT_API_BASE must be exported; the key is read from
# ~/.anthropic_gateway_key only inside the command that calls the model and never printed. 429s are waited out.
#   bash fastenough/research/fire/scripts/novelty_map.sh <python> > logs/novelty_map.log 2>&1
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1
PY=${1:-.venv/bin/python}; P=${P:-60}; P_MODEL=${P_MODEL:-20}; K=${K:-4}
ALL=${ALL:-fire alarm glass wind flood people extinguisher combo burst lockdown}; NEW=${NEW:-wind flood people extinguisher}
export PYTHONPATH="$ROOT" KT_API_BASE="${KT_API_BASE:?export KT_API_BASE (the gateway address) first}" FIRELAB_RATE_RETRIES=${FIRELAB_RATE_RETRIES:-200}
R=fastenough/research/fire/results/tasks; N=$R/novelty
mkdir -p logs/novelty "$N/programs" "$N/planner"
export PY K R N

program() {  # the chosen program of a task: the best validation round of its best write
  $PY - "$R/compiled_planner" "$1" <<'EOF'
import glob, json, sys
root, t = sys.argv[1], sys.argv[2]
files = [p for d in [f"{root}/{t}"] + sorted(glob.glob(f"{root}/{t}_w*")) for p in glob.glob(f"{d}/validation_round*.json")]
best = max(files, key=lambda p: json.load(open(p))["mean"])
print(best.replace("validation", "policy").replace(".json", ".py"))
EOF
}
bases() {
  case $1 in
    fire) echo "reflex+batch" ;; alarm) echo "reflex+batch reflex_alarm+batch" ;; glass) echo "reflex_step+batch reflex+batch" ;;
    wind) echo "reflex+batch reflex_wind+batch" ;; flood) echo "reflex+batch reflex_wet+batch" ;;
    people) echo "reflex_items_first+batch reflex+batch" ;; extinguisher) echo "reflex+batch reflex_guard+batch" ;;
    combo) echo "reflex+batch reflex_step+batch" ;; burst) echo "reflex+batch reflex_wet+batch" ;;
    lockdown) echo "reflex+batch reflex_alarm+batch" ;;
  esac
}
export -f program bases

for t in $ALL; do echo "$t $(program $t)"; done > "$N/chosen_programs.txt"
cat "$N/chosen_programs.txt"

cross() {  # source target first
  local prog; prog=$(grep "^$1 " "$N/chosen_programs.txt" | cut -d' ' -f2)
  local out="$N/programs/${1}_on_${2}_$(printf %03d "$3").json"; [ -f "$out" ] && return
  $PY -m fastenough.tasks.fire.validate --task "$2" --program "$prog" --first "$3" --rooms 10 --out "$out" \
    > "logs/novelty/cross_${1}_on_${2}_$3.log" 2>&1
}
planner() {  # task T room
  local out="$N/planner/${1}_always_T$2_$(printf %03d "$3").csv"; [ -f "$out" ] && return
  $PY -m fastenough.research.fire.router --task "$1" --program "$(grep "^$1 " "$N/chosen_programs.txt" | cut -d' ' -f2)" \
    --router always --think-ticks "$2" --first "$3" --rooms 1 --samples "$K" --bases $(bases "$1") --out "$out" \
    > "logs/novelty/planner_${1}_$2_$3.log" 2>&1
}
live() {  # task seconds|real first
  if [ "$2" = real ]; then
    KT_ANTHROPIC_KEY="$(cat ~/.anthropic_gateway_key)" FIRELAB_BUDGET_USD=1000000 $PY -m fastenough.research.fire.run_rooms --task "$1" \
      --tag "real_$1" --first "$3" --rooms 10 --agents model --model claude-opus-5-5 --call-time measured --no-board \
      > "logs/novelty/live_${1}_real_$3.log" 2>&1
  else
    KT_ANTHROPIC_KEY="$(cat ~/.anthropic_gateway_key)" FIRELAB_BUDGET_USD=1000000 $PY -m fastenough.research.fire.run_rooms --task "$1" \
      --tag "think_$1_$2s" --first "$3" --rooms 10 --agents model --model claude-opus-5-5 --call-time declared \
      --seconds-per-call "$2" --no-board > "logs/novelty/live_${1}_$2_$3.log" 2>&1
  fi
}
export -f cross planner live

# C (declared) runs beside A and B: it waits on the gateway, they on the CPU.
echo "== C, live Opus, declared times: $(date)"
( for t in $NEW; do for s in 0 0.5 1.5 3; do for f in 0 10 20 30 40; do echo "$t $s $f"; done; done; done \
    | xargs -P "$P_MODEL" -L 1 bash -c 'live "$0" "$1" "$2"'; echo "== C declared done: $(date)" ) &

echo "== A, program matrix: $(date)"
for s in $ALL; do for t in $ALL; do for f in 0 10 20 30 40; do echo "$s $t $f"; done; done; done \
  | xargs -P "$P" -L 1 bash -c 'cross "$0" "$1" "$2"'
echo "== B, planner at every decision: $(date)"
for t in $ALL; do for T in 5 15 50; do for room in $(seq 0 49); do echo "$t $T $room"; done; done; done | xargs -P "$P" -L 1 bash -c 'planner "$0" "$1" "$2"'
wait
echo "== C, live Opus, real clock (after program_or_playbook.sh): $(date)"
until grep -q "== done" logs/program_or_playbook.log 2>/dev/null; do sleep 300; done
for t in $NEW; do for f in 0 10 20 30 40; do echo "$t real $f"; done; done | xargs -P 12 -L 1 bash -c 'live "$0" "$1" "$2"'
echo "== done: $(date)"; grep -l "GatewayStop\|Traceback" logs/novelty/*.log
