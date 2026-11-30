"""The grid version of the timed task (PLAN.md section 13, llm_notes/SLIDES_PLAN_TIMED.md): rooms as boards, no simulator.

The fire task's rules were chosen on its rule check (gate.py, gate_grid.py), which plays a room in milliseconds. This
is the same for the timed task. `save` asks the simulator once for the floor and the items of each room. After that a
room is rebuilt from that file and the room number alone, with any settings, and played by agents on the board.

Save:   python -m fastenough.design.timed_grid --save        (builds the simulator once, 50 resets)
Report: python -m fastenough.design.timed_grid               (no simulator)
Rooms 50 to 99, held out (no rule and no setting was looked at on them): add --first 50 to either line.
"""

from __future__ import annotations

import argparse
import csv
import json
import time
from functools import partial
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from fastenough.tasks.fire.gate import paired_interval
from fastenough.tasks.fire.items import BAG, FLOOR, SAVED
from fastenough.tasks.fire.timed import FALL, HOLD, KINDS, RISE, Timed, TimedRules, cells_away
from fastenough.tasks.fire.timed_planner import START, Board, State, board_from, moves, plan

ROOMS = Path(__file__).with_name("timed_rooms.json")


def save(rooms=range(50), path: Path = ROOMS) -> None:
    """Write the floor, the safe strip, the item cells and values and the robot's start cell of each room. Rooms
    already in the file and not asked for again are kept."""
    from fastenough.tasks.fire.env import FireLab3DEnv  # pylint: disable=import-outside-toplevel
    from fastenough.tasks.fire.skills import Skills  # pylint: disable=import-outside-toplevel
    env = FireLab3DEnv(level=2, task="timed", realistic_bg=False)
    skills, out = Skills(env), (json.loads(path.read_text(encoding="utf-8")) if path.exists() else {})
    for room in rooms:
        env.reset(seed=room)
        skills.start()
        board = board_from(skills)[0]
        out[str(room)] = {"open": sorted(board.open), "safe": sorted(board.safe), "cells": board.cells, "values": board.start,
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


def play(board: Board, s: State, choose, charge: int = 0) -> tuple:
    """Play to the end with choose(board, state) -> a command or None. Returns (score, ticks, commands).
    charge: ticks the robot stands still before every command, as thinking time. The agent decides for the state it
    will be in when the thought ends, as the fire task's thinker does. An agent that thinks once (class Once) is
    charged once, before its first command."""
    done = []
    while True:
        s = s._replace(t=min(s.t + (0 if done and isinstance(choose, Once) else charge), board.max_ticks))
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


class Shown:
    """The clocks as an agent is shown them at one tick, made into one forecast: every phase ends at the point `at`
    of its shown range (0 the low end, 0.5 the middle, 1 the high end). Built from Timed.seen alone, which is the
    observation's key `clock`: the phase, the share done to 0.01, the ranges in whole ticks."""

    def __init__(self, board: Board, s: State, at: float = 0.5) -> None:
        self.kinds, self.t, n = board.timed.kinds, s.t, len(board.cells)
        where = [BAG if k in s.carry else SAVED if s.gone >> k & 1 else FLOOR for k in range(n)]
        self.seen = [board.timed.seen(k, s.t, where[k]) for k in range(n)]
        self.ends = [[s.t + e["ticks"][0] + at * (e["ticks"][1] - e["ticks"][0]) for e in seen["ends"]] for seen in self.seen]
        self.now = [board.u[k][s.t] for k in range(n)]  # what a stopped or plain item is worth, as shown

    def shape(self, k: int, t: float) -> tuple:
        """(how the value moves, the share of the phase done) at tick t on the forecast."""
        seen, ends, phases = self.seen[k], self.ends[k], KINDS[self.kinds[k]].phases
        for q, end in enumerate(ends):
            if t < end:
                since, done = (self.t, seen["done"]) if q == 0 else (ends[q - 1], 0.0)
                return phases[len(phases) - len(ends) + q][2], done + (1 - done) * (t - since) / max(end - since, 1e-9)
        return "over", 1.0

    def value(self, k: int, t: float, start: float) -> float:
        if not self.seen[k]["running"]:
            return self.now[k]
        shape, f = self.shape(k, t)
        return start * (f * f if shape == RISE else 1.0 if shape == HOLD else 1 - f if shape == FALL else 0.0)

    def rising(self, k: int, t: float) -> bool:
        return self.seen[k]["running"] and self.shape(k, t)[0] == RISE


def forecast(board: Board, s: State, at: float = 0.5) -> Board:
    """The board an agent could draw for itself at state s: the same floor, the clocks as Shown forecasts them."""
    other = Board(board.open, board.safe, board.cells, board.start, Shown(board, s, at), board.reach, board.walk,
                  board.pick, board.drop, board.max_ticks, since=s.t)
    other.origin, other.offset, other._ways = board.origin, board.offset, board._ways  # pylint: disable=protected-access
    other.cups, other.spill, other.slow, other.speed = board.cups, board.spill, board.slow, board.speed  # task 8's trial
    return other


def shown(board: Board, s: State, at: float = 0.5, max_bag=None):
    """The planner held to what an agent is shown: one forecast, the best plan on it, its first command, look again.
    The fire task's planner did the same with one forecast of the fire."""
    commands = plan(forecast(board, s, at), s, max_bag)[1]
    return commands[0] if commands else None


class Once:
    """Plan once, then follow the plan: the best plan on the forecast of the first state it is asked about, done
    command by command with no second look. The fire task's check 1 had the same line ("plan once")."""

    def __init__(self) -> None:
        self.todo = None

    def __call__(self, board: Board, s: State):
        if self.todo is None:
            self.todo = list(plan(forecast(board, s), s)[1])
        return self.todo.pop(0) if self.todo else None


def steps(board: Board, cell, target) -> list | None:
    """The walk from `cell` into reach of item `target`, or to the safe strip for "home", one cell at a time:
    [(the cell stepped onto, the ticks that step takes)]. The same route as Board.way. None: no way."""
    if target == "home":
        goal = lambda c: c in board.safe
    else:
        (ci, cj), r = board.cells[target], board.reach
        goal = lambda c: abs(c[0] - ci) <= r and abs(c[1] - cj) <= r
    (c, off), out = ((board.origin, board.offset) if cell == START else (cell, (0, 0))), []
    while not goal(c):
        nxt = board._first_step(c, goal)  # pylint: disable=protected-access
        if nxt is None:
            return None
        out.append((nxt, max(abs(board.walk * (nxt[0] - c[0]) - off[0]), abs(board.walk * (nxt[1] - c[1]) - off[1]))))
        c, off = nxt, (0, 0)
    return out


def body(board: Board, s: State, until: int, cut: bool = False) -> tuple:
    """What the robot does during a thought when it does not stand: the reflex acts until the clock reaches `until`.
    cut False: a command under way is finished, so the state returned may be later than `until` (RRARA version 1's
    rule). cut True: a walk stops at the cell it is on when the clock reaches `until`, and a pick or drop that has not
    begun by then does not begin; one that has begun is finished (the fire task's gate.act with a deadline).
    With nothing to do it stands. Returns (state, the commands done whole)."""
    done = []
    while s.t < until:
        command = reflex(board, s)
        after = dict(moves(board, s, every=True)).get(command)
        if after is None:
            return s._replace(t=min(until, board.max_ticks)), done
        if cut:
            t, cell = s.t, s.cell
            for nxt, ticks in steps(board, s.cell, "home" if command[0] == "home" else command[1]) or []:
                if t >= until:
                    break
                t, cell = t + ticks, nxt
            if t >= until:  # the thought ended on the way, or on arrival: no pick or drop begins
                return s._replace(t=min(t, board.max_ticks), cell=cell), done
        s, done = after, done + [command]
    return s, done


def play_moving(board: Board, s: State, charge: int = 0, cut: bool = False) -> tuple:
    """The reflex acts while the plan is made (the fire task's gate.thinker with moving=True; RRARA's shape with a
    planner as the slow part). A thought takes `charge` ticks. It is made on what is shown when it begins, from the
    state the planner expects the robot to be in when it ends. Meanwhile the reflex acts on the real board. Then the
    plan's first command is done, if it can still be done, and the next thought begins. `cut`: see body.
    Returns (score, ticks, commands)."""
    done = []
    while s.t < board.max_ticks:
        seen, began = forecast(board, s), s.t
        commands = plan(seen, body(seen, s, s.t + charge, cut)[0])[1]
        s, acted = body(board, s, s.t + charge, cut) if charge else (s, [])
        after = dict(moves(board, s, every=True)).get(commands[0]) if commands else None
        if after is not None:
            s, acted = after, acted + [commands[0]]
        done += acted
        if not acted and s.t == began:
            break  # nothing planned that can be done, the reflex had nothing to do, and no time passed
    return s.saved / sum(board.start), s.t, done


def rule(board: Board, s: State, bag: int = 3):
    """A simple rule that waits and fills the bag: on the forecast, get the item whose pick would finish soonest,
    waiting for it to rise; go home when `bag` items are carried or nothing is left, waiting there for the bag to rise."""
    listed = dict(moves(forecast(board, s), s))
    gets = [c for c in listed if c[0] == "get" and (len(c) == 3 or ("get", c[1], "ready") not in listed)]
    if gets and s.load < bag:
        return min(gets, key=lambda c: listed[c].t)
    return ("home", "ready") if ("home", "ready") in listed else ("home",) if s.load else None


AGENTS = {"reflex": reflex, "planner_known": known, "planner_range": ranged,
          "planner_shown": shown, "planner_shown_low": partial(shown, at=0.0), "planner_shown_bag1": partial(shown, max_bag=1),
          "planner_known_bag1": lambda b, s: (plan(b, s, 1)[1] or (None,))[0], "rule_wait_bag3": rule,
          "rule_wait_bag1": partial(rule, bag=1), "planner_shown_once": Once,
          "planner_shown_moving": partial(play_moving, cut=False), "planner_shown_moving_cut": partial(play_moving, cut=True)}


def score(room: int, name: str, charge: int = 0) -> float:
    choose = AGENTS[name]
    if getattr(choose, "func", None) is play_moving:  # it plays the room itself: the reflex acts during every thought
        return choose(*load(room), charge)[0]
    return play(*load(room), choose() if isinstance(choose, type) else choose, charge)[0]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--save", action="store_true")
    ap.add_argument("--rooms", type=int, default=50)
    ap.add_argument("--first", type=int, default=0, help="the first room")
    ap.add_argument("--agents", nargs="+", default=list(AGENTS))
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--charge", type=int, default=0, help="ticks of thinking before every command (not for the reflex)")
    ap.add_argument("--out", help="a csv to add the score of every room to: room, agent, charge, score")
    args = ap.parse_args(argv)
    rooms = range(args.first, args.first + args.rooms)
    if args.save:
        save(rooms)
    scores = {}
    for name in args.agents:
        began = time.perf_counter()
        with Pool(args.workers) as pool:
            charge = 0 if name == "reflex" else args.charge
            scores[name] = np.array(pool.map(partial(score, name=name, charge=charge), rooms))
        if args.out:
            new = not Path(args.out).exists()
            with open(args.out, "a", newline="", encoding="utf-8") as f:
                csv.writer(f).writerows(([["room", "agent", "charge", "score"]] if new else [])
                                        + [[room, name, charge, round(float(v), 4)] for room, v in zip(rooms, scores[name])])
        gap = scores[name] - scores["reflex"]
        lo, hi = paired_interval(gap) if gap.any() else (0.0, 0.0)
        print(f"{name:20s} {scores[name].mean():.3f}  gap to the reflex {gap.mean():+.3f} [{lo:+.3f}, {hi:+.3f}]  ahead in "
              f"{int((gap > 0.005).sum())}, behind in {int((gap < -0.005).sum())} of {args.rooms}; full marks in "
              f"{int((scores[name] > 0.999).sum())}, least {scores[name].min():.2f}  ({time.perf_counter() - began:.1f} s)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
