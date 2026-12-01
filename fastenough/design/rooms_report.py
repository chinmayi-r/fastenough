"""The three conditions and the charged-thinking check for the fire room's tasks, from stored rows (DESIGN.md, chunk 19).

It plays nothing. It reads the grid version's rows (results/tasks/board_rooms_0), the planners' rows
(results/tasks/board_planners_v2) and Liane's fair oracle (results/tasks/oracle_fair), and prints one block per task
on the rooms every agent in the line has played.
Run:  python -m fastenough.design.rooms_report
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

from fastenough.tasks.fire.gate import paired_interval

R = Path(__file__).resolve().parents[1] / "research" / "fire" / "results" / "tasks"
TASKS = ("alarm", "glass", "wind", "flood", "people")
PLANNERS = {"careful": "the careful planner on what is shown", "average": "the same on the average forecast",
            "known": "the planner that knows the future"}


def rows(folder: str, pattern: str, agent: str | None = None, charge: int = 0) -> dict:
    out = {}
    for path in sorted((R / folder).glob(pattern)):
        with path.open(newline="") as f:
            for r in csv.DictReader(f):
                if (agent is None or r["agent"] == agent) and int(r.get("charge") or 0) == charge:
                    out[int(r["room"])] = r
    return out


def scores(table: dict, rooms: list) -> np.ndarray:
    return np.array([float(table[k]["score"]) for k in rooms])


def gap(a: np.ndarray, b: np.ndarray) -> str:
    lo, hi = paired_interval(a - b)
    return f"{(a - b).mean():+.3f} [{lo:+.3f}, {hi:+.3f}]"


def report(task: str) -> list:
    reflex, random = rows("board_rooms_0", f"{task}.csv", "reflex"), rows("board_rooms_0", f"{task}.csv", "random")
    fair, careful = rows("oracle_fair", f"{task}_0*.csv"), rows("board_planners_v2", f"{task}_careful.csv")
    out = [f"{task}: random {scores(random, sorted(random)).mean():.3f}, reflex {scores(reflex, sorted(reflex)).mean():.3f}, "
           f"her fair oracle {scores(fair, sorted(reflex)).mean():.3f} (rooms 0 to 49)"]
    for name, what in PLANNERS.items():
        table = rows("board_planners_v2", f"{task}_{name}.csv")
        rooms = sorted(set(table) & set(reflex))
        if rooms:
            s = scores(table, rooms)
            out.append(f"  {what}: {s.mean():.3f} on {len(rooms)} rooms; minus reflex {gap(s, scores(reflex, rooms))}; "
                       f"minus her fair oracle {gap(s, scores(fair, rooms))}; rooms at 0: {int((s == 0).sum())}; "
                       f"plans cut at the cap: {sum(int(table[k]['capped']) for k in rooms)}; "
                       f"a plan {np.mean([float(table[k]['think_mean']) for k in rooms]):.2f} s on average, "
                       f"{max(float(table[k]['think_max']) for k in rooms):.1f} s at most")
    for charge in (10, 20, 50):
        table = rows("board_planners_v2", f"{task}_charged.csv", None, charge)
        rooms = sorted(set(table) & set(reflex) & set(careful))
        if rooms:
            s = scores(table, rooms)
            out.append(f"  careful planner charged {charge / 10:g} s a decision: {s.mean():.3f} on {len(rooms)} rooms "
                       f"(not charged {scores(careful, rooms).mean():.3f}, reflex {scores(reflex, rooms).mean():.3f}); "
                       f"minus reflex {gap(s, scores(reflex, rooms))}")
    return out


if __name__ == "__main__":
    for t in TASKS:
        print("\n".join(report(t)))
