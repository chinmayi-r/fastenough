"""The three conditions for the fire room's tasks, from stored rows (DESIGN.md, chunk 19). It plays nothing.

Reads the grid version's rows (results/tasks/board_rooms_0), the planners' rows (results/tasks/board_planners) and
Liane's fair oracle (results/tasks/oracle_fair), and prints one line per task on the rooms every agent has played.
Run:  python -m fastenough.design.rooms_report
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

from fastenough.tasks.fire.gate import paired_interval

R = Path(__file__).resolve().parents[1] / "research" / "fire" / "results" / "tasks"
TASKS = ("alarm", "glass", "wind", "flood", "people")


def rows(pattern: str, agent: str | None = None, folder: str = "board_planners", charge: int = 0) -> dict:
    out = {}
    for path in sorted((R / folder).glob(pattern)):
        with path.open(newline="") as f:
            for r in csv.DictReader(f):
                if (agent is None or r["agent"] == agent) and int(r.get("charge") or 0) == charge:
                    out[int(r["room"])] = r
    return out


def line(task: str) -> str:
    board = {a: rows(f"{task}.csv", a, "board_rooms_0") for a in ("random", "reflex")}
    plans = {"shown": rows(f"{task}_planner_shown_c1.0_r*.csv"), "careful": rows(f"{task}_planner_shown_c1.5_r*.csv"),
             "known": rows(f"{task}_planner_known_c1.0_r*.csv")}
    fair = rows(f"{task}_0*.csv", None, "oracle_fair")
    rooms = sorted(set(board["reflex"]) & set.intersection(*(set(p) for p in plans.values() if p)) if any(plans.values()) else [])
    if not rooms:
        return f"{task}: no planner rows yet"
    score = lambda table: np.array([float(table[k]["score"]) for k in rooms])
    reflex = score(board["reflex"])
    cells = [f"{task:6s} rooms {len(rooms):2d}", f"random {score(board['random']).mean():.3f}", f"reflex {reflex.mean():.3f}"]
    for name, table in plans.items():
        if table:
            s = score(table)
            lo, hi = paired_interval(s - reflex)
            capped = sum(int(table[k]["capped"]) for k in rooms)
            think = max(float(table[k]["think_max"]) for k in rooms)
            cells.append(f"{name} {s.mean():.3f} gap {(s - reflex).mean():+.3f} [{lo:+.3f}, {hi:+.3f}] capped {capped} slowest plan {think:.0f} s")
    if all(k in fair for k in rooms):
        cells.append(f"her fair oracle {score(fair).mean():.3f}")
    return " | ".join(cells)


if __name__ == "__main__":
    for t in TASKS:
        print(line(t))
