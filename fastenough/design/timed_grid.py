"""The grid version of the timed task (PLAN.md section 13, llm_notes/SLIDES_PLAN_TIMED.md): rooms as boards, no simulator.

The fire task's rules were chosen on its rule check (gate.py, gate_grid.py), which plays a room in milliseconds. This
is the same for the timed task. `save` asks the simulator once for the floor and the items of each room. After that a
room is rebuilt from that file and the room number alone, with any settings, and played by agents on the board.

Save:   python -m fastenough.design.timed_grid --save        (builds the simulator once, 50 resets)
Report: python -m fastenough.design.timed_grid               (no simulator)
"""

from __future__ import annotations

import argparse
import json
import time
from functools import partial
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from fastenough.tasks.fire.gate import paired_interval
from fastenough.tasks.fire.timed import Timed, TimedRules, cells_away
from fastenough.tasks.fire.timed_planner import START, Board, State, board_from, moves, plan

ROOMS = Path(__file__).with_name("timed_rooms.json")


def save(rooms=range(50), path: Path = ROOMS) -> None:
    """Write the floor, the safe strip, the item cells and values and the robot's start cell of each room."""
    from fastenough.tasks.fire.env import FireLab3DEnv  # pylint: disable=import-outside-toplevel
    from fastenough.tasks.fire.skills import Skills  # pylint: disable=import-outside-toplevel
    env = FireLab3DEnv(level=2, task="timed", realistic_bg=False)
    skills, out = Skills(env), {}
    for room in rooms:
        env.reset(seed=room)
        skills.start()
        board = board_from(skills)[0]
        out[room] = {"open": sorted(board.open), "safe": sorted(board.safe), "cells": board.cells, "values": board.start,
                     "start": board.origin, "offset": board.offset}
    env.close()
    path.write_text(json.dumps(out), encoding="utf-8")


def load(room: int, rules: TimedRules = TimedRules(), path: Path = ROOMS) -> tuple:
    """(board, state at tick 0) of a saved room, with the clocks the room has under `rules`."""
    r = json.loads(path.read_text(encoding="utf-8"))[str(room)]
    cells, start, opened = [tuple(c) for c in r["cells"]], tuple(r["start"]), {tuple(c) for c in r["open"]}
    timed = Timed(rules)
    timed.place(room, cells_away(start, opened, cells))
    board = Board(opened, {tuple(c) for c in r["safe"]}, cells, r["values"], timed)
    board.origin, board.offset, board.room = start, tuple(r["offset"]), room
    return board, State(0, START if any(board.offset) else start)


def play(board: Board, s: State, choose) -> tuple:
    """Play to the end with choose(board, state) -> a command or None. Returns (score, ticks, commands)."""
    done = []
    while True:
        command = choose(board, s)
        after = dict(moves(board, s, every=True)).get(command)
        if after is None:
            return s.saved / sum(board.start), s.t, done
        s, done = after, done + [command]


def reflex(board: Board, s: State):
    """The reflex (fastenough.tasks.fire.agents.reflex_choice): home with anything in the bag, else the item worth most
    now, the nearer one on a tie; it picks on arrival."""
    if s.load:
        return ("home",)
    live = [k for k in range(len(board.cells)) if not s.gone >> k & 1 and (board.u[k][s.t] > 0 or board.risen[k] > s.t)]
    here = board.origin if s.cell == START else s.cell
    far = lambda k: abs(board.cells[k][0] - here[0]) + abs(board.cells[k][1] - here[1])
    return ("get", max(live, key=lambda k: (board.u[k][s.t], -far(k)))) if live else None


def known(board: Board, s: State):
    """The planner that knows every end time: the first command of the best plan, found again at every decision."""
    commands = plan(board, s)[1]
    return commands[0] if commands else None


def ranged(board: Board, s: State, futures: int = 8):
    """The planner that sees only what an agent is shown. It draws `futures` futures that agree with the present
    stage of every clock, scores each command by the best that can follow it in each future, and does the command
    with the best mean. Then it looks again. Within one future it plans as if it knew that future."""
    total: dict = {}
    for n in range(futures):
        f = board.future(s, [board.room, s.t, n])
        for command, after in moves(f, s, every=True):
            total[command] = total.get(command, 0.0) + plan(f, after)[0] - s.saved
    best = max(total, key=total.get, default=None)  # the first listed on a tie: a plain get before a "ready" one
    return best if best is not None and total[best] > 1e-9 else None


AGENTS = {"reflex": reflex, "planner_known": known, "planner_range": ranged}


def score(room: int, name: str) -> float:
    return play(*load(room), AGENTS[name])[0]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--save", action="store_true")
    ap.add_argument("--rooms", type=int, default=50)
    ap.add_argument("--agents", nargs="+", default=list(AGENTS))
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args(argv)
    if args.save:
        save(range(args.rooms))
    scores = {}
    for name in args.agents:
        began = time.perf_counter()
        with Pool(args.workers) as pool:
            scores[name] = np.array(pool.map(partial(score, name=name), range(args.rooms)))
        gap = scores[name] - scores["reflex"]
        lo, hi = paired_interval(gap) if gap.any() else (0.0, 0.0)
        print(f"{name:14s} {scores[name].mean():.3f}  gap to the reflex {gap.mean():+.3f} [{lo:+.3f}, {hi:+.3f}]  ahead in "
              f"{int((gap > 0.005).sum())} of {args.rooms}  ({time.perf_counter() - began:.1f} s)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
