"""The timed task's planner as an anytime thinker: how good its answer is for how much search, apart from what the
wait costs (Tom, Nov 23: thinking time against performance, and an ideal anytime planner to compare with).

Grid version only: no simulator, no model, no cost. Two things are set apart for every decision:
  cap     the most states the planner's search may open. At the cap it stops and gives the best plan found so far.
          With no plan found by then it gives the reflex's command, so there is always an answer.
  charge  ticks the robot stands still before the command (10 ticks = 1 second), as timed_grid --charge.
Read the table three ways:
  charge 0, across the caps        how good the answer is for how much search (the performance profile)
  no cap, across the charges       what the wait costs with the answer held the same (the Dec 7 plot)
  a thinker that opens n states a second, given c ticks to think, is the cell with cap = n * c / 10

Run: python -m fastenough.design.timed_anytime --out <folder>
Writes rows.csv (one row a room and cell) and summary.csv (one row a cell) into the folder and prints the table.
"""

from __future__ import annotations

import argparse
import csv
import time
from multiprocessing import Pool
from pathlib import Path

from fastenough.design.timed_grid import forecast, load, play, reflex
from fastenough.tasks.fire.timed_planner import plan

CAPS = (0, 1, 2, 3, 5, 10, 30, 100, 300, 1000, 3000, None)  # None: no cap
CHARGES = (0, 5, 10, 15, 20, 30, 50)


class Capped:
    """planner_shown (timed_grid.shown) with at most `cap` states opened for one decision. It keeps count of the states
    opened, the seconds each decision really took on this machine, and the decisions it left to the reflex."""

    def __init__(self, cap: int | None) -> None:
        self.cap, self.opened, self.seconds, self.reflex = cap, [], [], 0

    def __call__(self, board, s):
        began = time.perf_counter()
        commands = plan(forecast(board, s), s, limit=self.cap, spent=self.opened)[1]
        self.seconds.append(time.perf_counter() - began)
        if commands:
            return commands[0]
        if self.cap is None or self.opened[-1] < self.cap:
            return None  # the search ended by itself: there is nothing worth doing
        self.reflex += 1
        return reflex(board, s)


def one(job: tuple) -> list:
    """Play one room in one cell. Returns the csv row."""
    room, cap, charge = job
    agent = Capped(cap)
    score = play(*load(room), agent, charge)[0]
    return [room, "all" if cap is None else cap, charge, round(score, 4), len(agent.opened), sum(agent.opened),
            round(sum(agent.seconds), 4), agent.reflex]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rooms", type=int, default=50)
    ap.add_argument("--first", type=int, default=0, help="the first room")
    ap.add_argument("--caps", nargs="+", default=["all" if c is None else str(c) for c in CAPS], help='states, or "all"')
    ap.add_argument("--charges", nargs="+", type=int, default=list(CHARGES), help="ticks; 10 ticks = 1 second")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--out", required=True, help="a folder for rows.csv and summary.csv")
    args = ap.parse_args(argv)
    caps = [None if c == "all" else int(c) for c in args.caps]
    jobs = [(room, cap, charge) for charge in args.charges for cap in caps for room in range(args.first, args.first + args.rooms)]
    began = time.perf_counter()
    with Pool(args.workers) as pool:
        rows = pool.map(one, jobs, chunksize=4)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "rows.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([["room", "cap", "charge", "score", "decisions", "opened", "seconds", "by_reflex"]] + rows)
    cells = {}
    for _, cap, charge, score, decisions, opened, seconds, by_reflex in rows:
        c = cells.setdefault((charge, cap), [0.0, 0, 0, 0.0, 0, 0])
        for i, v in enumerate((score, 1, decisions, seconds, opened, by_reflex)):
            c[i] += v
    summary = [[charge, cap, round(c[0] / c[1], 4), c[1], round(c[4] / max(c[2], 1), 1), round(1000 * c[3] / max(c[2], 1), 2),
                round(c[5] / max(c[2], 1), 3)] for (charge, cap), c in cells.items()]
    with open(out / "summary.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([["charge_ticks", "cap", "mean_score", "rooms", "opened_per_decision", "ms_per_decision",
                                  "share_by_reflex"]] + summary)
    names = ["all" if c is None else c for c in caps]
    print(f"rooms {args.first} to {args.first + args.rooms - 1}; mean score; rows = seconds charged, columns = cap in states")
    print("charged   " + "".join(f"{n!s:>7}" for n in names))
    for charge in args.charges:
        print(f"{charge / 10:5.1f} s   " + "".join(f"{cells[(charge, n)][0] / cells[(charge, n)][1]:7.3f}" for n in names))
    for label, i in (("states opened a decision", 4), ("ms a decision here", 3), ("share left to the reflex", 5)):
        scale = 1000 if i == 3 else 1
        print(f"{label:25s}" + "".join(f"{scale * cells[(args.charges[0], n)][i] / max(cells[(args.charges[0], n)][2], 1):9.2f}" for n in names))
    print(f"{len(jobs)} plays in {time.perf_counter() - began:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
