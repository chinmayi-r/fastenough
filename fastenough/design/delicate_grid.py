"""A grid version for task 8, a delicate object in hand (llm_notes/SLIDES_PLAN_DELICATE.md). Board only: no simulator.

A trial, to see which rules make a task before anything is built in the simulator, as the fire task's rules were
chosen on its rule check. Some of the 8 items are cups. A cup in the bag loses `spill` of its best value for every
tick the robot walks at full speed. Walking slow takes `slow` times longer and spills nothing.

The task list says this task has no pressure by itself: it needs a clock under it. Two are tried here on the same 50
rooms: `timed` (the timed task's clocks: bake, ferment and plain items) and `none` (every item plain; the only clock
is the 50 seconds of the run). The fire as the clock under it is not on this board.

Run:  python -m fastenough.design.delicate_grid                 (every agent; 45 seconds a row on a healthy laptop)
      python -m fastenough.design.delicate_grid --lean          (the two reflexes and what each room allows; no replanning)
"""

from __future__ import annotations

import argparse
import copy
from functools import partial
from multiprocessing import Pool

import numpy as np

from fastenough.design import timed_grid
from fastenough.tasks.fire.gate import paired_interval
from fastenough.tasks.fire.timed import TimedRules
from fastenough.tasks.fire.timed_planner import plan

UNDER = {"timed": TimedRules(), "none": TimedRules(mix=())}  # the clock under the cups


def load(room: int, under: str = "timed", cups: int = 3, spill: float = 0.01, slow: int = 2) -> tuple:
    """(board, state) of a saved room with `cups` of its items made cups, drawn from the task's own stream (9)."""
    board, s = timed_grid.load(room, UNDER[under])
    board.cups = frozenset(int(k) for k in np.random.default_rng([room, 9]).permutation(len(board.cells))[:cups])
    board.spill, board.slow = spill, slow
    return board, s


def reflex_slow(board, s):
    """The reflex, walking slow whenever a cup is in the bag."""
    command = timed_grid.reflex(board, s)
    return ("home", "slow") if command == ("home",) and s.cups else command


def one_speed(choose, speed: str):
    """A planner held to one speed with a cup in the bag: "fast" or "slow"."""
    def held(board, s):
        other = copy.copy(board)
        other.speed = speed
        return choose(other, s)
    return held


AGENTS = {"reflex": timed_grid.reflex, "reflex_slow": reflex_slow,
          "planner_fast": one_speed(timed_grid.shown, "fast"), "planner_slow": one_speed(timed_grid.shown, "slow"),
          "planner": timed_grid.shown, "planner_known": timed_grid.known}


def score(room: int, name: str, **setting) -> float:
    return timed_grid.play(*load(room, **setting), AGENTS[name])[0]


def allows(room: int, speed: str = "choose", **setting) -> float:
    """What the room allows: the most that can be banked with every time known and the speed with a cup in the bag
    held to `speed` ("fast", "slow", or "choose" for either), as a share of the total. No forecast is involved."""
    board, s = load(room, **setting)
    board.speed = speed
    return plan(board, s)[0] / sum(board.start)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rooms", type=int, default=50)
    ap.add_argument("--under", nargs="+", default=list(UNDER))
    ap.add_argument("--spill", type=float, nargs="+", default=[0.0, 0.005, 0.01, 0.02, 0.04])
    ap.add_argument("--slow", type=int, nargs="+", default=[2])
    ap.add_argument("--cups", type=int, default=3)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--lean", action="store_true", help="skip the planners that plan again before every command")
    args = ap.parse_args(argv)
    names = [name for name in AGENTS if not args.lean or name.startswith("reflex")]
    print("mean score over the rooms; gap = planner minus the better of the two reflexes, with its 95 % interval")
    print("allows = the most the room allows with every time known, at one speed or choosing; choice = choosing minus the better single speed")
    print(f"{'under':6s} {'spill':>6s} {'slow':>4s}  " + "  ".join(f"{name:>13s}" for name in names) + "   gap   | allows fast, slow, choose | choice")
    with Pool(args.workers) as pool:
        for under in args.under:
            for slow in args.slow:
                for spill in args.spill:
                    setting = {"under": under, "cups": args.cups, "spill": spill, "slow": slow}
                    means = {name: np.array(pool.map(partial(score, name=name, **setting), range(args.rooms))) for name in names}
                    rule = max(("reflex", "reflex_slow"), key=lambda name: means[name].mean())
                    gap = means.get("planner", means[rule]) - means[rule]
                    lo, hi = paired_interval(gap) if gap.any() else (0.0, 0.0)
                    room = {speed: np.array(pool.map(partial(allows, speed=speed, **setting), range(args.rooms))) for speed in ("fast", "slow", "choose")}
                    choice = room["choose"] - np.maximum(room["fast"], room["slow"])  # per room: what choosing adds over the better single speed
                    one = room["choose"].mean() - max(room["fast"].mean(), room["slow"].mean())  # against one speed for all rooms
                    print(f"{under:6s} {spill:6.3f} {slow:4d}  " + "  ".join(f"{means[name].mean():13.3f}" for name in names)
                          + f"   {gap.mean():+.3f} [{lo:+.3f}, {hi:+.3f}] over {rule} | {room['fast'].mean():.3f} {room['slow'].mean():.3f} "
                          f"{room['choose'].mean():.3f} | {one:+.3f} over one speed for all rooms, {choice.mean():+.3f} over the better speed of each room, "
                          f"more than 0.01 in {int((choice > 0.01).sum())} rooms", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
