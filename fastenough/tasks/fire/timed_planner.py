"""The planner for the timed task (PLAN.md section 13): the room as a board, and an exhaustive search on it.

The fire task has a rule check, a board that knows only cells and ticks (gate.py), and a search on it (gate.plan).
This is the same for the timed task. There is no fire here, so a walk between two cells always costs the same.

  Board            where the robot can stand, where the items lie, and what each item is worth at each tick
  State            tick, cell, which items have left the floor, the bag, and what is banked
  moves(board, s)  the commands open in a state, each with the state it leads to
  plan(board, s)   every sequence of commands, cut only where a cut cannot lose the best: (value banked, commands)

Four commands: ("get", k), ("get", k, "ready"), ("home",), ("home", "ready"). "ready" waits until nothing it concerns
is still rising: the item for a get, the bag for a home. Standing through part of a rise is not searched.
"""

from __future__ import annotations

from typing import NamedTuple

from fastenough.tasks.fire.timed import KINDS, Timed

NEIGHBOURS = ((1, 0), (-1, 0), (0, 1), (0, -1))  # the order of fastenough.tasks.fire.skills.Skills.route


class State(NamedTuple):
    t: int
    cell: tuple
    gone: int = 0  # bit k set: item k is no longer on the floor
    carry: tuple = ()  # items in the bag whose clocks still run (they are worth what they are worth when banked)
    fixed: float = 0.0  # the value of the rest of the bag, settled when each was picked
    saved: float = 0.0


class Board:
    """The timed room without a simulator. `timed` holds the kinds and the clocks, so the board knows every end time."""

    def __init__(self, open_cells, safe, cells, start, timed: Timed, reach=1, walk=4, pick=10, drop=5, max_ticks=500) -> None:
        self.open, self.safe, self.cells, self.start = set(open_cells), set(safe), list(cells), list(start)
        self.reach, self.walk, self.pick, self.drop, self.max_ticks = reach, walk, pick, drop, max_ticks
        ticks, n = range(max_ticks + 1), len(self.cells)
        self.u = [[timed.value(k, t, self.start[k]) for t in ticks] for k in range(n)]  # worth, if its clock stops at t
        self.peak = [[max(row[t:]) for t in ticks] for row in self.u]  # the most it can still be worth from t on
        self.risen = [next((t for t in ticks if not timed.rising(k, t)), max_ticks + 1) for k in range(n)]
        self.runs_in_bag = [KINDS[kind].stops == "bank" and bool(KINDS[kind].phases) for kind in timed.kinds]
        self._ways: dict = {}

    def way(self, cell, target) -> tuple | None:
        """(cells walked, the cell reached) from `cell` into reach of item `target`, or to the safe strip for "home".
        The simulator finds its route again after every cell (Skills.walk), so this does too. None: no way."""
        if (cell, target) not in self._ways:
            if target == "home":
                goal = lambda c: c in self.safe
            else:
                (ci, cj), r = self.cells[target], self.reach
                goal = lambda c: abs(c[0] - ci) <= r and abs(c[1] - cj) <= r
            steps, c = 0, cell
            while c is not None and not goal(c):
                steps, c = steps + 1, self._first_step(c, goal)
            self._ways[cell, target] = None if c is None else (steps, c)
        return self._ways[cell, target]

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


def moves(board: Board, s: State, every: bool = False) -> list:
    """The commands open in state s, as (command, the state after it). every: also the commands that gain nothing
    here (an item worth nothing, a wait with nothing rising), so that the list is the same in every future."""
    out = []
    for k in range(len(board.cells)):
        way = None if s.gone >> k & 1 or not (every or board.peak[k][s.t] > 0) else board.way(s.cell, k)
        if way is None:
            continue
        arrive = s.t + board.walk * way[0]
        for wait in (False, True) if every or board.risen[k] > arrive else (False,):
            end = (max(arrive, board.risen[k]) if wait else arrive) + board.pick
            if end > board.max_ticks:
                continue
            bag = (tuple(sorted(s.carry + (k,))), s.fixed) if board.runs_in_bag[k] else (s.carry, s.fixed + board.u[k][end])
            out.append((("get", k, "ready") if wait else ("get", k), State(end, way[1], s.gone | 1 << k, *bag, s.saved)))
    way = board.way(s.cell, "home") if s.carry or s.fixed > 0 else None
    if way is not None:
        arrive = s.t + board.walk * way[0]
        for wait in (False, True) if every or any(board.risen[k] > arrive for k in s.carry) else (False,):
            end = (max([arrive] + [board.risen[k] for k in s.carry]) if wait else arrive) + board.drop
            if end <= board.max_ticks:
                banked = s.saved + s.fixed + sum(board.u[k][end] for k in s.carry)
                out.append((("home", "ready") if wait else ("home",), State(end, way[1], s.gone, (), 0.0, banked)))
    return out


def plan(board: Board, start: State) -> tuple:
    """Exhaustive search from `start`. Returns (the most value banked by the end, the commands of that plan in order)."""
    best, labels, n = [start.saved, ()], {}, len(board.cells)

    def search(s: State, done: tuple) -> None:
        if s.saved > best[0]:
            best[:] = [s.saved, done]
        left = [k for k in range(n) if not s.gone >> k & 1]
        if s.saved + s.fixed + sum(board.peak[k][s.t] for k in left) + sum(board.peak[k][s.t] for k in s.carry) <= best[0]:
            return  # even the most that everything left could still be worth cannot beat the best found
        rising = any(board.risen[k] > s.t for k in left) or any(board.risen[k] > s.t for k in s.carry)
        seen = labels.setdefault((s.cell, s.gone, s.carry), [])
        if any(f >= s.fixed and v >= s.saved and (t == s.t or (t < s.t and not still)) for t, f, v, still in seen):
            return  # the same place and items, no later, with no less: and being earlier cannot hurt once nothing rises
        seen.append((s.t, s.fixed, s.saved, rising))
        for command, after in sorted(moves(board, s), key=lambda m: -(m[1].saved + m[1].fixed)):
            search(after, done + (command,))

    search(start, ())
    return best[0], best[1]
