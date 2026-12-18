"""Play a named agent on the grid version of the fire room's tasks (fastenough.design.rooms_grid.Room).

The room is in the design layer. The agents (random, reflex and each task's fast rules) are run by run_tasks.play,
which is in this layer, so the runner is here too. Moved out of design/rooms_grid.py on Dec 18 2026, unchanged, so that
the design layer imports nothing from research (fastenough/test_layers.py).

Run:  python -m fastenough.research.fire.rooms_play --task alarm --agents random reflex reflex_alarm --rooms 50 --out alarm.csv
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

from fastenough.design.rooms_grid import make
from fastenough.research.fire import run_tasks
from fastenough.tasks.fire.env import TASKS


def play(task: str, room: int, agent: str, world: tuple | None = None) -> dict:
    """One episode of a run_tasks agent on the board. Returns run_tasks.play's row."""
    env, skills = world or make(task)
    return run_tasks.play(env, skills, task, room, agent)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--task", default="fire", choices=[t for t in TASKS if t != "timed"])
    ap.add_argument("--agents", nargs="+", default=["random", "reflex"])
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--rooms", type=int, default=50)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    world = make(args.task)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=run_tasks.COLUMNS)
        writer.writeheader()
        for room in range(args.first, args.first + args.rooms):
            for agent in args.agents:
                writer.writerow({"setting": "board", **play(args.task, room, agent, world)})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
