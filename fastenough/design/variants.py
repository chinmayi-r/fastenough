"""Three more task ideas tried on the timed task's grid version: reflex, planner, three conditions (DESIGN.md, chunk 20).

Each is a change of the timed task that needs no new board. Board only: nothing here is built in the simulator.
  cups    task 8, a delicate object in hand: 3 of the 8 items are cups (delicate_grid.py); slow is 4 times slower
  spoil   task 3's other examples (ice melts, soup cools): 5 items that are at their best at the start, hold it, then
          fall to nothing ("keep" in timed.KINDS), and 3 plain items. Nothing rises, so nothing is worth waiting for.
  calls   task 14, a fixed number of plans per run, on the timed task as it is: the planner may be asked K times

Agents: random (the fire task's: go, pick, drop and wait drawn at random), the reflex, the planner on what is shown, the planner that knows
every end time. Thinking time is charged with --charge (ticks the robot stands before every command of a planner).

Run:  python -m fastenough.design.variants --task cups --out results.csv
"""

from __future__ import annotations

import argparse
import csv
import math
from functools import partial
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from fastenough.design import delicate_grid, timed_grid
from fastenough.tasks.fire.gate import paired_interval
from fastenough.tasks.fire.timed import TimedRules
from fastenough.tasks.fire.timed_planner import moves, plan

SPOIL = TimedRules(mix=(("keep", 5),))
CUPS = {"under": "timed", "cups": 3, "spill": 0.01, "slow": 4}


def load(task: str, room: int) -> tuple:
    if task == "cups":
        return delicate_grid.load(room, **CUPS)
    return timed_grid.load(room, SPOIL if task == "spoil" else TimedRules())


def random_score(task: str, room: int) -> float:
    """The random agent of the fire and timed tasks (fastenough.tasks.fire.agents.random_agent) on the board: every
    step is one of go to item k, go home, pick, drop, wait, each equally likely. A walk alone picks nothing, a pick
    needs an item in reach, a drop needs the safe strip. A command that changes nothing costs a tick."""
    board, s = load(task, room)
    rng, n = np.random.default_rng(10_000 + room), len(board.cells)
    while s.t < board.max_ticks:
        c, listed, after = int(rng.integers(n + 4)), dict(moves(board, s, every=True)), None
        if c <= n:  # walk into reach of item c, or home: the walk only
            way = board.way(s.cell, c if c < n else "home")
            if way is not None and way[0] > 0:
                cups = tuple((q, fast + way[0], v) for q, fast, v in s.cups)
                after = s._replace(t=s.t + way[0], cell=way[1], cups=cups)
        elif c == n + 1:  # pick the lowest-numbered item in reach, without walking
            near = [k for k in range(n) if not s.gone >> k & 1 and (board.way(s.cell, k) or (1,))[0] == 0]
            after = listed.get(("get", near[0])) if near else None
        elif c == n + 2 and s.load and (board.way(s.cell, "home") or (1,))[0] == 0:
            after = listed.get(("home",))
        s = after if after is not None and after.t <= board.max_ticks else s._replace(t=s.t + 1)
    return s.saved / sum(board.start)


class Calls:
    """The planner on what is shown, asked at most `calls` times a run (task 14). It plans at the start and follows
    the plan. It asks again after every `stride` commands while calls are left, where stride spreads the calls over
    the first plan's length. With no call left and no plan left, the reflex acts."""

    def __init__(self, calls: int) -> None:
        self.left, self.todo, self.since, self.stride = calls, [], 0, None

    def __call__(self, board, s):
        due = self.stride is None or self.since >= self.stride or not self.todo
        if self.left > 0 and due:
            self.todo, self.left, self.since = list(plan(timed_grid.forecast(board, s), s)[1]), self.left - 1, 0
            if self.stride is None:
                self.stride = max(1, math.ceil(len(self.todo) / (self.left + 1)))
        open_now = dict(moves(board, s, every=True))
        while self.todo and self.todo[0] not in open_now:
            self.todo.pop(0)  # a planned command that can no longer be given
        self.since += 1
        return self.todo.pop(0) if self.todo else timed_grid.reflex(board, s)


def agents(task: str) -> dict:
    out = {"random": None, "reflex": timed_grid.reflex, "planner_shown": timed_grid.shown, "planner_known": timed_grid.known}
    if task == "cups":
        out.update(reflex_slow=delicate_grid.reflex_slow, planner_fast=delicate_grid.AGENTS["planner_fast"],
                   planner_slow=delicate_grid.AGENTS["planner_slow"])
    if task == "calls":
        out.update({f"calls_{k}": partial(Calls, k) for k in (1, 2, 3, 5, 8)})
    return out


def score(job: tuple) -> float:
    task, room, name, charge = job
    if name == "random":
        return random_score(task, room)
    choose = agents(task)[name]
    choose = choose() if isinstance(choose, partial) and choose.func is Calls else choose
    return timed_grid.play(*load(task, room), choose, 0 if name in ("random", "reflex", "reflex_slow") else charge)[0]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--task", required=True, choices=["cups", "spoil", "calls"])
    ap.add_argument("--rooms", type=int, default=50)
    ap.add_argument("--agents", nargs="+", default=None)
    ap.add_argument("--charge", type=int, nargs="+", default=[0])
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    names, rows, means = args.agents or list(agents(args.task)), [], {}
    with Pool(args.workers) as pool:
        for charge in args.charge:
            for name in names:
                if charge and name in ("random", "reflex", "reflex_slow", "planner_known"):
                    continue
                s = np.array(pool.map(score, [(args.task, room, name, charge) for room in range(args.rooms)]))
                means[name, charge] = s
                rows += [[args.task, room, name, charge, round(float(v), 4)] for room, v in enumerate(s)]
                gap = s - means["reflex", 0] if ("reflex", 0) in means else s * 0
                lo, hi = paired_interval(gap) if gap.any() else (0.0, 0.0)
                print(f"{args.task} {name:14s} charge {charge:3d}  {s.mean():.3f}  minus reflex {gap.mean():+.3f} [{lo:+.3f}, {hi:+.3f}]"
                      f"  at 0: {int((s == 0).sum())}  full marks: {int((s > 0.999).sum())}", flush=True)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    new = not out.exists()
    with out.open("a", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(([["task", "room", "agent", "charge", "score"]] if new else []) + rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
