#!/usr/bin/env bash
# TASKS.md section 14 (Dec 18): a program or instructions? From the planner's games on rooms 100-109 that taught the
# programs (section 10), Opus writes a playbook (plain English, at most 400 words) instead of a program: 5 writes per
# task, 2 rounds each, every round played by Opus at 0 s a call on validation rooms 110-119. The best round of the best
# write (by validation mean) then plays test rooms 0-49:
#   Opus + playbook at 0, 0.5, 1.5, 3 s a call, Haiku + playbook and Haiku alone at 0 and 0.5 s,
#   and last, with fewer processes at once, all three on the real clock (measured).
# Opus alone at these times is section 13's (think_*, real_*). Tasks fire, combo, burst, lockdown.
# A 429 is waited out (FIRELAB_RATE_RETRIES); a connection or certificate error stops the process (GatewayStop).
# KT_API_BASE must be exported; the key is read from ~/.anthropic_gateway_key only inside each command that calls
# the model, and is never printed. On Liane's word (Dec 18, "money is not a problem") no spending cap.
#   bash fastenough/research/fire/scripts/program_or_playbook.sh <python> > logs/program_or_playbook.log 2>&1
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"; cd "$ROOT" || exit 1
PY=${1:-.venv/bin/python}; TASKS=${TASKS:-fire combo burst lockdown}; WRITES=${WRITES:-1 2 3 4 5}
P_WRITE=${P_WRITE:-20}; P_TEST=${P_TEST:-24}; P_REAL=${P_REAL:-12}
export PYTHONPATH="$ROOT" KT_API_BASE="${KT_API_BASE:?export KT_API_BASE (the gateway address) first}"
export FIRELAB_RATE_RETRIES=${FIRELAB_RATE_RETRIES:-200} FIRELAB_WRITER_MAX_TOKENS=${FIRELAB_WRITER_MAX_TOKENS:-40000} PY
R=fastenough/research/fire/results; PB=$R/tasks/playbook
mkdir -p logs/playbook "$PB"
KEY='KT_ANTHROPIC_KEY="$(cat ~/.anthropic_gateway_key)" FIRELAB_BUDGET_USD=1000000'  # expanded only when a job runs

# One write: two rounds of writing and validating; leaves best_playbook.txt and best.json in its folder.
write_one() {
  local t=$1 w=$2 out=$PB/${1}_w$2 prev="" val="" round
  for round in 1 2; do
    if eval "$KEY" '$PY -m fastenough.research.fire.compile --output playbook --teacher planner --task $t \
         --games $R/tasks/planner_games/$t --out $out --round $round ${prev:+--previous $prev} ${val:+--validation $val}' \
         > logs/playbook/compile_${t}_w${w}_$round.log 2>&1; then
      eval "$KEY" '$PY -m fastenough.research.fire.run_rooms --task $t --tag pbval_${t}_w${w}_r$round --first 110 --rooms 10 \
        --agents model --model claude-opus-5-5 --call-time declared --seconds-per-call 0 --no-board \
        --playbook $out/playbook_round$round.txt' > logs/playbook/val_${t}_w${w}_$round.log 2>&1
      $PY -m fastenough.research.fire.playbook --rows $R/firelab_sim/pbval_${t}_w${w}_r$round --out $out/validation_round$round.json \
        >> logs/playbook/val_${t}_w${w}_$round.log 2>&1 && prev=$out/playbook_round$round.txt && val=$out/validation_round$round.json
    else
      echo "$t w$w round $round: no accepted playbook"; tail -3 logs/playbook/compile_${t}_w${w}_$round.log
    fi
  done
  $PY - "$out" <<'EOF'
import glob, json, shutil, sys
out = sys.argv[1]
vals = [(json.load(open(p))["mean"], p) for p in glob.glob(f"{out}/validation_round*.json")]
if vals:
    mean, path = max(vals)
    r = path.rsplit("validation_round", 1)[1][:-5]
    shutil.copy(f"{out}/playbook_round{r}.txt", f"{out}/best_playbook.txt")
    json.dump({"round": int(r), "validation_mean": mean, "rounds": {p.rsplit("round", 1)[1][:-5]: m for m, p in vals}},
              open(f"{out}/best.json", "w"), indent=1)
    print(out, "best round", r, mean)
else:
    print(out, "no validated playbook")
EOF
}
export -f write_one; export R PB KEY

echo "== writing: $(date)"
for t in $TASKS; do for w in $WRITES; do echo "$t $w"; done; done | xargs -P "$P_WRITE" -L 1 bash -c 'write_one "$0" "$1"'

echo "== choosing the best write per task: $(date)"
for t in $TASKS; do
  $PY - "$PB" "$t" <<'EOF'
import glob, json, shutil, sys
pb, t = sys.argv[1], sys.argv[2]
writes = [(json.load(open(p))["validation_mean"], p.rsplit("/", 1)[0]) for p in glob.glob(f"{pb}/{t}_w*/best.json")]
if not writes:
    print(t, "no playbook at all"); sys.exit()
mean, folder = max(writes)
import os; os.makedirs(f"{pb}/{t}", exist_ok=True)
shutil.copy(f"{folder}/best_playbook.txt", f"{pb}/{t}/playbook.txt")
json.dump({"chosen": folder, "validation_mean": mean, "writes": {f.rsplit("_", 1)[1]: m for m, f in sorted(writes, key=lambda x: x[1])}},
          open(f"{pb}/{t}/chosen.json", "w"), indent=1)
print(t, "chosen", folder, mean)
EOF
done

# Test jobs: one line per (task, player, setting, block of 10 rooms).
jobs() {
  local mode=$1 t s f book
  for t in $TASKS; do
    book=$PB/$t/playbook.txt; [ -f "$book" ] || continue
    for f in 0 10 20 30 40; do
      if [ "$mode" = declared ]; then
        for s in 0 0.5 1.5 3; do echo "opus_pb $t declared $s $f"; done
        for s in 0 0.5; do echo "haiku_pb $t declared $s $f"; echo "haiku $t declared $s $f"; done
      else
        echo "opus_pb $t measured 0 $f"; echo "haiku_pb $t measured 0 $f"; echo "haiku $t measured 0 $f"
      fi
    done
  done
}
play_one() {
  local who=$1 t=$2 time=$3 s=$4 f=$5 model=claude-opus-5-5 extra="" tag
  [ "${who#haiku}" != "$who" ] && model=claude-haiku-5-5
  [ "${who%_pb}" != "$who" ] && extra="--playbook $PB/$t/playbook.txt"
  if [ "$time" = declared ]; then tag=pb_${who}_${t}_${s}s; else tag=pb_${who}_${t}_real; fi
  eval "$KEY" '$PY -m fastenough.research.fire.run_rooms --task $t --tag $tag --first $f --rooms 10 --agents model \
    --model $model --call-time $time --seconds-per-call $s --no-board $extra' > logs/playbook/${tag}_$f.log 2>&1
}
export -f play_one; export TASKS

echo "== test, declared times: $(date)"
jobs declared | xargs -P "$P_TEST" -L 1 bash -c 'play_one "$0" "$1" "$2" "$3" "$4"'
echo "== test, real clock: $(date)"
jobs measured | xargs -P "$P_REAL" -L 1 bash -c 'play_one "$0" "$1" "$2" "$3" "$4"'
echo "== done: $(date)"; grep -l "GatewayStop\|Traceback" logs/playbook/*.log
