"""The timed task's fast rules and planners in one table (TASKS.md section 11). Reads rows files only; plays nothing.

For every agent: the mean score, its paired gap to the reflex with a bootstrap 95 % interval, in how many rooms it is
ahead of, level with or behind the reflex, the mean ticks, and the timed items it banked with their value per room.
Then, where the folder holds board_scores.csv (python -m fastenough.design.timed_grid --out ...): for every agent
played both on the board and in the simulator, in how many rooms the two scores are equal, and the largest difference.
For the planners also the seconds one decision took in the simulator.
Run: python fastenough/research/fire/scripts/timed_summary.py [folder]   (PYTHONPATH = repo root)
"""
import csv
import glob
import sys
from pathlib import Path

import numpy as np

from fastenough.tasks.fire.gate import paired_interval

FOLDER = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "results" / "tasks" / "timed_rooms_0"
files = sorted(glob.glob(str(FOLDER / "timed_*.csv"))) + sorted(glob.glob(str(FOLDER / "planners_*.csv")))
rows = [r for p in files for r in csv.DictReader(open(p, newline=""))]
agents = list(dict.fromkeys(r["agent"] for r in rows))
by = {a: {int(r["room"]): r for r in rows if r["agent"] == a} for a in agents}
rooms = sorted(set.intersection(*(set(by[a]) for a in agents)))
col = lambda a, key: np.array([float(by[a][k][key]) for k in rooms])
reflex, plain = col("reflex", "score"), col("reflex", "plain_share")
print(f"{len(rooms)} rooms ({rooms[0]} to {rooms[-1]}); swaps {int(col('reflex', 'swapped').sum())}, unfit {int(col('reflex', 'unfit').sum())}; "
      f"timed items hold {1 - plain.mean():.3f} of the value on average")
print(f"{'agent':16s} mean   gap to the reflex [95 %]        ahead/level/behind  ticks  timed items banked")


def line(name: str, score: np.ndarray, ticks: str = "", share: str = "") -> None:
    gap = score - reflex
    lo, hi = paired_interval(gap) if gap.any() else (0.0, 0.0)
    print(f"{name:16s} {score.mean():.3f}  {gap.mean():+.3f} [{lo:+.3f}, {hi:+.3f}]      "
          f"{int((gap > 0.005).sum()):2d}/{int((abs(gap) <= 0.005).sum()):2d}/{int((gap < -0.005).sum()):2d}          {ticks:>5s}  {share}")


line("plain items only", plain)
for a in agents:
    line(a, col(a, "score"), f"{col(a, 'ticks').mean():.0f}",
         f"{col(a, 'timed_saved').mean():.1f} items, value {col(a, 'timed_value').mean():.1f} a room")
rules = [a for a in agents if a.startswith("reflex_")]
line("best rule per room", np.max([col(a, "score") for a in rules], axis=0))

if (FOLDER / "board_scores.csv").exists():
    board = {(r["agent"], int(r["room"])): float(r["score"]) for r in csv.DictReader(open(FOLDER / "board_scores.csv", newline="")) if r["charge"] == "0"}
    print("\nboard against simulator, the same rooms:")
    for a in [a for a in agents if (a, rooms[0]) in board]:
        diff = col(a, "score") - np.array([board[a, k] for k in rooms])
        off = [(k, round(float(d), 4)) for k, d in zip(rooms, diff) if abs(d) > 0.0005]
        think = f"; a decision took {col(a, 'think_mean').mean():.2f} s on average, {col(a, 'think_max').max():.2f} s at most" if by[a][rooms[0]].get("think_mean") else ""
        print(f"{a:20s} board {np.mean([board[a, k] for k in rooms]):.3f}  simulator {col(a, 'score').mean():.3f}  equal in {len(rooms) - len(off)} of {len(rooms)}"
              f"{think}{'; differs (room, simulator - board): ' + str(off) if off else ''}")
