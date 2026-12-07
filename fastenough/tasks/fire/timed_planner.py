"""The planner for the timed task (PLAN.md section 13): the room as a board, and an exhaustive search on it.

The fire task has a rule check, a board that knows only cells and ticks (gate.py), and a search on it (gate.plan).
This is the same for the timed task. There is no fire here, so a walk between two cells always costs the same.

  Board            where the robot can stand, where the items lie, and what each item is worth at each tick
  State            tick, cell, which items have left the floor, the bag, and what is banked
  moves(board, s)  the commands open in a state, each with the state it leads to
  plan(board, s)   every sequence of commands, cut only where a cut cannot lose the best: (value banked, commands)

Four commands: ("get", k), ("get", k, "ready"), ("home",), ("home", "ready"). "ready" waits until nothing it concerns
is still rising: the item for a get, the bag for a home. Standing through part of a rise is not searched.

Cups (task 8, a delicate object in hand; a trial on the board only, llm_notes/SLIDES_PLAN_DELICATE.md): Board.cups
names the items that spill. A cup in the bag loses `spill` of its best value for every tick the robot walks at full
speed. With a cup in the bag every command is also offered with the word "slow" last: the walk takes `slow` times
longer and spills nothing. With no cups the board is the timed board, unchanged.
"""

from __future__ import annotations

import copy
from typing import NamedTuple

from fastenough.tasks.fire.items import BAG, FLOOR, SAVED
from fastenough.tasks.fire.timed import KINDS, Timed

NEIGHBOURS = ((1, 0), (-1, 0), (0, 1), (0, -1))  # the order of fastenough.tasks.fire.skills.Skills.route


class State(NamedTuple):
    t: int
    cell: tuple
    gone: int = 0  # bit k set: item k is no longer on the floor
    carry: tuple = ()  # items in the bag whose clocks still run (they are worth what they are worth when banked)
    fixed: float = 0.0  # the value of the rest of the bag, settled when each was picked
    saved: float = 0.0
    load: int = 0  # how many items are in the bag
    cups: tuple = ()  # cups in the bag: (item, ticks walked at full speed with it, its value when picked or None if its clock still runs)


START = ("start",)  # the robot's cell before its first step: it stands off the centre of its square (Board.origin)


class Board:
    """The timed room without a simulator. `timed` holds the kinds and the clocks, so the board knows every end time."""

    def __init__(self, open_cells, safe, cells, start, timed: Timed, reach=1, walk=4, pick=10, drop=5, max_ticks=500,
                 since: int = 0) -> None:
        """since: the tick the board is made at. Nothing before it is worked out (a future drawn mid-episode)."""
        self.open, self.safe, self.cells, self.start = set(open_cells), set(safe), list(cells), list(start)
        self.reach, self.walk, self.pick, self.drop, self.max_ticks = reach, walk, pick, drop, max_ticks
        ticks, n, self.timed = range(since, max_ticks + 1), len(self.cells), timed
        self.u = [[0.0] * since + [timed.value(k, t, self.start[k]) for t in ticks] for k in range(n)]  # worth, if its clock stops at t
        self.peak = [row[:] for row in self.u]  # the most it can still be worth from t on
        for row in self.peak:
            for t in range(max_ticks - 1, since - 1, -1):
                row[t] = max(row[t], row[t + 1])
        self.risen = [next((t for t in ticks if not timed.rising(k, t)), max_ticks + 1) for k in range(n)]
        self.runs_in_bag = [KINDS[kind].stops == "bank" and bool(KINDS[kind].phases) for kind in timed.kinds]
        self._ways: dict = {}
        self.origin, self.offset = None, (0, 0)  # the square the robot starts on, and how far off its centre, in ticks
        self.cups, self.spill, self.slow = frozenset(), 0.0, 2  # task 8: which items spill, how much per fast tick, how slow is slow
        self.speed = "choose"  # with a cup in the bag: "choose" offers both speeds, "fast" or "slow" only that one

    def cup_value(self, cup: tuple, t: int) -> float:
        """What a cup in the bag is worth if banked at tick t: its value less what has spilled, never below nothing."""
        k, fast, settled = cup
        return max(0.0, (self.u[k][t] if settled is None else settled) - self.spill * fast * self.start[k])

    def way(self, cell, target) -> tuple | None:
        """(ticks walked, the cell reached) from `cell` into reach of item `target`, or to the safe strip for "home".
        The simulator finds its route again after every cell (Skills.walk), so this does too. None: no way.
        From START the first step is longer or shorter by the offset: the base drives both axes at once."""
        if (cell, target) not in self._ways:
            if target == "home":
                goal = lambda c: c in self.safe
            else:
                (ci, cj), r = self.cells[target], self.reach
                goal = lambda c: abs(c[0] - ci) <= r and abs(c[1] - cj) <= r
            (c, off), steps, first = ((self.origin, self.offset) if cell == START else (cell, (0, 0))), 0, None
            while c is not None and not goal(c):
                nxt = self._first_step(c, goal)
                first = first if first is not None or nxt is None else (nxt[0] - c[0], nxt[1] - c[1])
                steps, c = steps + 1, nxt
            if c is None or steps == 0:
                self._ways[cell, target] = None if c is None else (0, cell)
            else:
                once = max(abs(self.walk * first[0] - off[0]), abs(self.walk * first[1] - off[1]))
                self._ways[cell, target] = (self.walk * (steps - 1) + once, c)
        return self._ways[cell, target]

    def future(self, s: "State", seed) -> "Board":
        """The same room at state s with another future (chunk 13c): every clock that still runs keeps the stage it is
        in, which is what an agent is shown, and gets every later stage drawn again from `seed` (Timed.redraw)."""
        timed = copy.deepcopy(self.timed)
        where = [BAG if k in s.carry else SAVED if s.gone >> k & 1 else FLOOR for k in range(len(self.cells))]
        timed.redraw(s.t, where, seed)
        other = Board(self.open, self.safe, self.cells, self.start, timed, self.reach, self.walk, self.pick, self.drop,
                      self.max_ticks, since=s.t)
        other.origin, other.offset, other._ways = self.origin, self.offset, self._ways  # the floor is the same floor
        other.cups, other.spill, other.slow, other.speed = self.cups, self.spill, self.slow, self.speed
        return other

    def _first_step(self, start, goal):
        """The first cell of the breadth-first route from `start` to a goal cell (Skills.route). None: no route."""
        prev, layer = {start: None}, [start]
        while layer:
            for c in layer:
                if goal(c):
                    while prev[c] != start:
                        c = prev[c]
                    return c
            nxt = []
            for i, j in layer:
                for di, dj in NEIGHBOURS:
                    n = (i + di, j + dj)
                    if n in self.open and n not in prev:
                        prev[n] = (i, j)
                        nxt.append(n)
            layer = nxt
        return None


def moves(board: Board, s: State, every: bool = False, max_bag: int | None = None) -> list:
    """The commands open in state s, as (command, the state after it). every: also the commands that gain nothing
    here (an item worth nothing, a wait with nothing rising), so that the list is the same in every future."""
    out, full = [], max_bag is not None and s.load >= max_bag  # max_bag 1: bank after every pick, as the reflex does
    speeds = ((1, ()), (board.slow, ("slow",)))  # a slow walk only with a cup in the bag
    speeds = speeds[:1] if not s.cups or board.speed == "fast" else speeds[1:] if board.speed == "slow" else speeds
    for k in range(len(board.cells)):
        way = None if full or s.gone >> k & 1 or not (every or board.peak[k][s.t] > 0) else board.way(s.cell, k)
        if way is None:
            continue
        for times, word in speeds:
            arrive = s.t + way[0] * times
            cups = s.cups if word else tuple((q, fast + way[0], v) for q, fast, v in s.cups)
            for wait in (False, True) if every or board.risen[k] > arrive else (False,):
                end = (max(arrive, board.risen[k]) if wait else arrive) + board.pick
                if end > board.max_ticks:
                    continue
                if k in board.cups:  # a cup: carried apart, so that what it spills is its own
                    bag = (s.carry, s.fixed, s.saved, s.load + 1,
                           tuple(sorted(cups + ((k, 0, None if board.runs_in_bag[k] else board.u[k][end]),), key=lambda c: c[0])))
                elif board.runs_in_bag[k]:
                    bag = (tuple(sorted(s.carry + (k,))), s.fixed, s.saved, s.load + 1, cups)
                else:
                    bag = (s.carry, s.fixed + board.u[k][end], s.saved, s.load + 1, cups)
                out.append((("get", k) + (("ready",) if wait else ()) + word, State(end, way[1], s.gone | 1 << k, *bag)))
    worth = s.carry or s.fixed > 0 or s.cups
    way = board.way(s.cell, "home") if s.load and (every or worth) else None  # a bag worth nothing: only if asked
    if way is not None:
        rising = [k for k in s.carry] + [q for q, _, v in s.cups if v is None]
        for times, word in speeds:
            arrive = s.t + way[0] * times
            cups = s.cups if word else tuple((q, fast + way[0], v) for q, fast, v in s.cups)
            for wait in (False, True) if every or any(board.risen[k] > arrive for k in rising) else (False,):
                end = (max([arrive] + [board.risen[k] for k in rising]) if wait else arrive) + board.drop
                if end < board.max_ticks:  # a drop that would end on the last tick is not banked: the episode ends first
                    banked = s.saved + s.fixed + sum(board.u[k][end] for k in s.carry) + sum(board.cup_value(c, end) for c in cups)
                    out.append((("home",) + (("ready",) if wait else ()) + word, State(end, way[1], s.gone, (), 0.0, banked)))
    return out


def plan(board: Board, start: State, max_bag: int | None = None, limit: int | None = None, spent: list | None = None) -> tuple:
    """Exhaustive search from `start`. Returns (the most value banked by the end, the commands of that plan in order).
    limit: the most states the search may open. At the limit it stops and returns the best plan found so far, which
    may be no plan. None: no limit, the search as it always was. spent: a list that is given the states opened."""
    best, labels, n, opened = [start.saved, ()], {}, len(board.cells), [0]

    def search(s: State, done: tuple) -> None:
        if limit is not None and opened[0] >= limit:
            return
        opened[0] += 1
        if s.saved > best[0]:
            best[:] = [s.saved, done]
        left = [k for k in range(n) if not s.gone >> k & 1]
        cups = sum(max(0.0, (board.peak[q][s.t] if v is None else v) - board.spill * fast * board.start[q]) for q, fast, v in s.cups)
        if s.saved + s.fixed + cups + sum(board.peak[k][s.t] for k in left) + sum(board.peak[k][s.t] for k in s.carry) <= best[0]:
            return  # even the most that everything left could still be worth cannot beat the best found
        rising = (any(board.risen[k] > s.t for k in left) or any(board.risen[k] > s.t for k in s.carry)
                  or any(v is None and board.risen[q] > s.t for q, _, v in s.cups))
        seen = labels.setdefault((s.cell, s.gone, s.carry, s.cups), [])
        if any(f >= s.fixed and v >= s.saved and (t == s.t or (t < s.t and not still)) for t, f, v, still in seen):
            return  # the same place and items, no later, with no less: and being earlier cannot hurt once nothing rises
        seen.append((s.t, s.fixed, s.saved, rising))
        for command, after in sorted(moves(board, s, max_bag=max_bag), key=lambda m: -(m[1].saved + m[1].fixed)):
            search(after, done + (command,))

    search(start, ())
    if spent is not None:
        spent.append(opened[0])
    return best[0], best[1]


def board_from(skills) -> tuple:
    """(board, state): the simulator's room as it is now (chunk 13b), as fastenough.tasks.fire.planner.board_from does
    for the fire task. The board holds the room's own clocks, so a plan on it knows every end time."""
    inner, items, rules = skills.inner, skills.items, skills.items.rules
    per_cell = round(skills.fire.config.cell_size / inner.fl.max_base_step)
    board = Board(skills.open, {c for c in skills.open if skills.safe(c)}, items.cells, items.start, inner.timed,
                  rules.reach, per_cell, rules.pick_ticks, rules.drop_ticks, inner.fl.max_ticks)
    bag = [k for k, where in enumerate(items.where) if where == BAG]
    pose, (cx, cy) = inner.robot.base.get_pose(), skills.fire.center_of(*skills.cell())
    board.origin = skills.cell()
    board.offset = (round((pose.x - cx) / inner.fl.max_base_step), round((pose.y - cy) / inner.fl.max_base_step))
    return board, State(skills.ticks, START if any(board.offset) else skills.cell(),
                        sum(1 << k for k, where in enumerate(items.where) if where != FLOOR),
                        tuple(k for k in bag if board.runs_in_bag[k]),
                        float(sum(items.value[k] for k in bag if not board.runs_in_bag[k])), float(items.total(SAVED)), len(bag))
