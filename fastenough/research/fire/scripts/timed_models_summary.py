"""The timed task's model runs beside the agents without a model. Reads rows files only; plays nothing.

For every run folder given (under results/firelab_sim): the mean score on the rooms it played, its paired gap to the
reflex and to the planner on what is shown, with bootstrap 95 % intervals, the calls and seconds per call, how many of
the calls were "wait", and the dollars spent.
Run: python fastenough/research/fire/scripts/timed_models_summary.py timed_jev_rooms_0 timed_first_option_rooms_0
"""
import csv
import glob
import json
import sys
from pathlib import Path

import numpy as np

from fastenough.tasks.fire.gate import paired_interval

RESULTS = Path(__file__).resolve().parents[1] / "results"
tasks = [r for p in sorted(glob.glob(str(RESULTS / "tasks" / "timed_rooms_0" / "*.csv"))) if "board" not in p for r in csv.DictReader(open(p, newline=""))]
score = {(r["agent"], int(r["room"])): float(r["score"]) for r in tasks}

for tag in sys.argv[1:]:
    rows = [r for p in sorted(glob.glob(str(RESULTS / "firelab_sim" / tag / "rows_*.csv"))) for r in csv.DictReader(open(p, newline=""))]
    rooms = sorted(int(r["room"]) for r in rows)
    own = np.array([float(r["sim"]) for r in sorted(rows, key=lambda r: int(r["room"]))])
    calls, waits, errors = 0, 0, 0
    for room in rooms:
        game = [json.loads(line) for line in open(RESULTS / "firelab_sim" / tag / "games" / f"room_{room:03d}_model.jsonl")]
        thoughts = [g for g in game if g["type"] == "thought"]
        calls, waits = calls + len(thoughts), waits + sum(g["command"][0] == "wait" for g in thoughts)
        errors += sum(bool(g["error"]) for g in thoughts)
    seconds = sum(float(r["measured_s"]) for r in rows)
    print(f"{tag}: {len(rooms)} rooms ({rooms[0]} to {rooms[-1]}), mean {own.mean():.3f}; {calls / len(rooms):.1f} calls a room, "
          f"{waits / len(rooms):.1f} of them wait, {errors} without an answer; {seconds / max(calls, 1):.2f} s a call; "
          f"{sum(float(r['cost_usd']) for r in rows):.4f} dollars")
    for other in ("reflex", "reflex_ready", "planner_shown_bag1", "planner_shown", "planner_known"):
        base = np.array([score[other, room] for room in rooms])
        gap = own - base
        lo, hi = paired_interval(gap) if gap.any() else (0.0, 0.0)
        print(f"    against {other:20s} {base.mean():.3f}: gap {gap.mean():+.3f} [{lo:+.3f}, {hi:+.3f}], ahead in "
              f"{int((gap > 0.005).sum())}, level in {int((abs(gap) <= 0.005).sum())}, behind in {int((gap < -0.005).sum())}")
