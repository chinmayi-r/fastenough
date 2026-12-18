"""Skills: what a robot in the level-2 room can be told to do. Every agent acts through these.

A skill runs env.step once per tick until it is finished and returns Result(ticks, done, reason), so
nothing here is free: walking one 0.2 m cell costs 4 ticks, a pick 10, a drop 5, as in the rule check
(fastenough/tasks/fire/gate.py, whose route, walk, pick and drop these mirror). A skill never claims success it did
not have: done is true only if the robot got there, the item is in the bag, or the bag was banked.

The skills read the fire grid and the items from the env object directly; the same numbers are in the
state vector (A74).
"""

from __future__ import annotations

import heapq
import math
import time
from typing import Callable, NamedTuple

import numpy as np

from fastenough.tasks.fire.fire import BLOCKED, BURNING
from fastenough.tasks.fire.items import BAG, FLOOR, SAVED
from fastenough.tasks.fire.planner import board_from

NEIGHBOURS = ((1, 0), (-1, 0), (0, 1), (0, -1))
Cell = tuple[int, int]


class Result(NamedTuple):
    ticks: int  # env steps the skill used
    done: bool
    reason: str  # "ok", "no route", "blocked", "refused", "deadline" or "episode over"


class Skills:
    """Wraps one FireLab3DEnv. Call env.reset first, then start(); skills step the env themselves."""

    def __init__(self, env) -> None:
        self.env = env
        self.inner = env.unwrapped._object_centric_env  # pylint: disable=protected-access
        self.fire, self.items = self.inner.fire, self.inner.items
        self.glass, self.alarm = self.inner.glass, self.inner.alarm  # None outside the glass and alarm tasks
        self.wind, self.flood, self.extinguisher = self.inner.wind, self.inner.flood, self.inner.extinguisher  # likewise
        self.lock = self.inner.lock  # None outside the lock tasks
        self.start()

    @property
    def open(self) -> set:
        """Cells the base may centre on: none of the 9 cells around and under it is a wall or furniture (the rule
        check's rule; scripts/kinder_probe_clear_cells.py found the simulator allows the same 161), nor the shut door."""
        return self.inner.standable()

    def start(self) -> None:
        """Call after every env.reset."""
        self.over, self.ticks, self.info = False, 0, {}
        self.sim_seconds = 0.0  # wall-clock time spent inside env.step, so a runner can tell thinking from simulating

    def cell(self) -> Cell:
        pose = self.inner.robot.base.get_pose()
        return self.fire.cell_of(pose.x, pose.y)

    def _step(self, dx: float = 0.0, dy: float = 0.0, gripper: float = 0.0) -> None:
        action = np.zeros(11, dtype=np.float32)
        action[0], action[1], action[-1] = dx, dy, gripper
        began = time.perf_counter()
        *_, terminated, truncated, self.info = self.env.step(action)
        self.sim_seconds += time.perf_counter() - began
        self.ticks += 1
        self.over = terminated or truncated

    def _finish(self, since: int, done: bool, reason: str) -> Result:
        return Result(self.ticks - since, done, "ok" if done else "episode over" if self.over else reason)

    def route(self, goal: Callable[[Cell], bool], cross: bool = False, glass: bool = False) -> list[Cell] | None:
        """Breadth-first search from the robot's cell: the shortest list of cells to one where goal is true.

        cross=False keeps out of cells that are burning now. glass=False keeps off cells with pieces (glass task);
        glass=True allows them but steps on as few as it can, then walks as little as it can. None if there is no way.
        """
        if (self.glass is not None and self.glass.cells) or self.flood is not None:
            return self._glass_route(goal, cross, glass)
        start, opened = self.cell(), self.open
        prev, layer = {start: None}, [start]
        while layer:
            for c in layer:
                if goal(c):
                    path = []
                    while c != start:
                        path.append(c)
                        c = prev[c]
                    return path[::-1]
            nxt = []
            for i, j in layer:
                for di, dj in NEIGHBOURS:
                    n = (i + di, j + dj)
                    if n in prev or n not in opened or (not cross and self.fire.state[n] == BURNING):
                        continue
                    prev[n] = (i, j)
                    nxt.append(n)
            layer = nxt
        return None

    def _glass_route(self, goal: Callable[[Cell], bool], cross: bool, allow: bool) -> list[Cell] | None:
        """route() with pieces or water on the floor (Dijkstra): fewest pieces stepped on first, then the shortest time.
        The robot is slow while it stands in water, so a step from c to n costs half a cell's time in each."""
        start, opened = self.cell(), self.open
        pieces = self.glass.cells if self.glass is not None else set()
        wade = self._step_time
        best, prev, queue = {start: (0, 0)}, {start: None}, [(0, 0, start)]
        while queue:
            hurt, length, c = heapq.heappop(queue)
            if best.get(c) != (hurt, length):
                continue
            if goal(c):
                path = []
                while c != start:
                    path.append(c)
                    c = prev[c]
                return path[::-1]
            for di, dj in NEIGHBOURS:
                n = (c[0] + di, c[1] + dj)
                if n not in opened or (not cross and self.fire.state[n] == BURNING) or (not allow and n in pieces):
                    continue
                cost = (hurt + (n in pieces), length + wade(c, n))
                if n not in best or cost < best[n]:
                    best[n], prev[n] = cost, c
                    heapq.heappush(queue, (*cost, n))
        return None

    def _drive(self, cell: Cell) -> bool:
        """Drive the base to the centre of a neighbouring cell. False if kinder refuses a move."""
        tx, ty = self.fire.center_of(*cell)
        step = self.inner.fl.max_base_step
        while not self.over:
            pose = self.inner.robot.base.get_pose()
            dx, dy = tx - pose.x, ty - pose.y
            if max(abs(dx), abs(dy)) < 1e-4:
                return True
            # The env divides a slowed move by `slow`, so ask for `slow` times what is left (A125, found by Chinmayi:
            # asking for only what was left closed the last 5 cm by halves, and a wet cell took 15 ticks, not 8).
            slow = self.inner.slow_now()
            self._step(float(np.clip(dx * slow, -step, step)), float(np.clip(dy * slow, -step, step)))
            now = self.inner.robot.base.get_pose()
            if abs(now.x - pose.x) + abs(now.y - pose.y) < 1e-9:
                return False  # the move was reverted: something solid is in the way
        return False

    def walk(self, goal: Callable[[Cell], bool], cross: bool = False, until: float = math.inf, glass: bool = False) -> Result:
        """Walk until goal(cell) is true. The route is found again after every cell, since the fire moves.

        until: a deadline tick. Once the clock has reached it the walk stops at the cell it is on ("deadline").
        """
        since = self.ticks
        while not self.over and not goal(self.cell()):
            if self.ticks >= until:
                return self._finish(since, False, "deadline")
            path = self.route(goal, cross, glass)
            if path is None:
                return self._finish(since, False, "no route")
            if not self._drive(path[0]):
                return self._finish(since, False, "blocked")
        return self._finish(since, not self.over, "")

    def _step_time(self, a: Cell, b: Cell) -> float:
        """Cells of time a step from a to b takes: half of it in each cell, `slow` times longer in a wet one."""
        if self.flood is None:
            return 1.0
        slow = self.inner.fl.flood.slow
        return ((slow if self.flood.wet[a] else 1.0) + (slow if self.flood.wet[b] else 1.0)) / 2

    def walk_ticks(self, path: list[Cell] | None) -> int | None:
        """About how many ticks walking `path` takes: 4 a cell, times the flood's slow when leaving a wet cell, times
        the people's slow with a person along. None for no path."""
        if path is None:
            return None
        per = round(self.fire.config.cell_size / self.inner.fl.max_base_step)
        cells = [self.cell()] + list(path)
        slow = sum(self._step_time(a, b) for a, b in zip(cells, cells[1:]))
        if self.items.people is not None and self.items.with_person():
            slow *= self.items.people.slow
        return int(round(per * slow))

    def wait(self, ticks: int = 1) -> Result:
        since = self.ticks
        while not self.over and self.ticks - since < ticks:
            self._step()
        return self._finish(since, self.ticks - since == ticks, "")

    # what an agent may look at

    @property
    def count(self) -> int:
        return len(self.items.cells)

    def live(self) -> list[int]:
        """Items still on the floor with some value left."""
        return [k for k, place in enumerate(self.items.where) if place == FLOOR and self.items.value[k] > 0]

    def value(self, k: int) -> float:
        return self.items.value[k]

    def carrying(self) -> int:
        return self.items.where.count(BAG)

    def item_cell(self, k: int) -> Cell:
        return self.items.cells[k]

    def score(self) -> float:
        return self.items.score()

    def believe(self, caution: float = 1.0) -> tuple:
        """(world, state): the rule check's board as the robot sees it now, with the forecast fire (fastenough.tasks.fire.planner)."""
        return board_from(self, caution)

    # the two goals agents walk to

    def near(self, k: int) -> Callable[[Cell], bool]:
        """True for every cell from which item k's cell is in reach (whether or not the item is still there)."""
        (ci, cj), r = self.items.cells[k], self.items.rules.reach
        return lambda c: abs(c[0] - ci) <= r and abs(c[1] - cj) <= r

    def safe(self, c: Cell) -> bool:
        return self.inner.in_safe_strip(*self.fire.center_of(*c))

    # pick and drop, alone and after a walk

    def pick(self, k: int | None = None) -> Result:
        """Pick item k from here (10 ticks); with no k, the lowest-numbered item in reach. done = it is in the bag."""
        since, near = self.ticks, self.items.in_reach(self.cell())
        k = near[0] if k is None and near else k
        if k is None or (self.glass and self.glass.job) or not self.items.start_pick(self.cell(), k):  # by name; a gripper "close" takes the most valuable
            return self._finish(since, False, "refused")
        while not self.over and self.items.job:
            self._step()
        return self._finish(since, self.items.where[k] == BAG, "")

    def drop(self) -> Result:
        """Empty the bag here (5 ticks). Refused outside the safe strip or with nothing carried. done = it is banked."""
        since = self.ticks
        carried = [k for k, place in enumerate(self.items.where) if place == BAG]
        if not carried or not self.safe(self.cell()):
            return self._finish(since, False, "refused")
        self._step(gripper=1.0)  # gripper "open" starts the drop; this is its first tick
        while not self.over and self.items.job:
            self._step()
        return self._finish(since, all(self.items.where[k] == SAVED for k in carried), "refused")

    def get(self, k: int, cross: bool = False, until: float = math.inf, glass: bool = False) -> Result:
        """Walk into reach of item k, then pick it. A deadline stops the walk, never a pick that has begun."""
        since = self.ticks
        if self.items.where[k] != FLOOR:
            return self._finish(since, False, "refused")  # already picked
        walked = self.walk(self.near(k), cross, until, glass)
        if not walked.done:
            return self._finish(since, False, walked.reason)
        return self._finish(since, self.pick(k).done, "refused")

    def home(self, cross: bool = False, until: float = math.inf, glass: bool = False) -> Result:
        """Walk to the safe strip, then empty the bag there. A deadline stops the walk, never a drop that has begun."""
        since = self.ticks
        walked = self.walk(self.safe, cross, until, glass)
        if not walked.done:
            return self._finish(since, False, walked.reason)
        return self._finish(since, self.drop().done, "refused")

    # the glass task

    def sweep(self, cell: Cell | None = None) -> Result:
        """Sweep the pieces off `cell` (or the first cell with pieces in reach) from here. done = they are gone."""
        since = self.ticks
        if self.glass is None or self.items.job or not self.glass.start_sweep(self.cell(), cell):
            return self._finish(since, False, "refused")
        target = self.glass.job
        while not self.over and self.glass.job:
            self._step()
        return self._finish(since, target not in self.glass.cells, "")

    def clear(self, cell: Cell, cross: bool = False, until: float = math.inf, glass: bool = False) -> Result:
        """Walk into reach of `cell`, then sweep it. Like get(), but for pieces of glass."""
        since = self.ticks
        if self.glass is None or cell not in self.glass.cells:
            return self._finish(since, False, "refused")
        r = self.glass.rules.reach
        walked = self.walk(lambda c: abs(c[0] - cell[0]) <= r and abs(c[1] - cell[1]) <= r, cross, until, glass)
        if not walked.done:
            return self._finish(since, False, walked.reason)
        return self._finish(since, self.sweep(cell).done, "refused")

    # the extinguisher task

    def take(self) -> Result:
        """Take the extinguisher from here (it lies in this cell or one next to it). done = the robot holds it."""
        since, ex = self.ticks, self.extinguisher
        if ex is None or self.items.job or not ex.start_take(self.cell()):
            return self._finish(since, False, "refused")
        while not self.over and ex.job:
            self._step()
        return self._finish(since, ex.held, "")

    def fetch(self, cross: bool = False, until: float = math.inf) -> Result:
        """Walk next to the extinguisher, then take it."""
        since, ex = self.ticks, self.extinguisher
        if ex is None or ex.held:
            return self._finish(since, False, "refused")
        (ci, cj) = ex.cell
        walked = self.walk(lambda c: abs(c[0] - ci) <= 1 and abs(c[1] - cj) <= 1, cross, until)
        if not walked.done:
            return self._finish(since, False, walked.reason)
        return self._finish(since, self.take().done, "refused")

    def spray(self, cell: Cell) -> Result:
        """Spray at `cell` from here. done = no cell within the radius of it is burning afterwards (but the fire's source,
        which never goes out in the main setting)."""
        since, ex = self.ticks, self.extinguisher
        if ex is None or self.items.job or not ex.start_spray(self.cell(), tuple(cell)):
            return self._finish(since, False, "refused")
        while not self.over and ex.job:
            self._step()
        r, (ti, tj) = ex.rules.radius, cell
        source = self.fire.ignition if ex.rules.source_burns else None
        still = [c for c in self.fire.burning_cells() if abs(c[0] - ti) <= r and abs(c[1] - tj) <= r and tuple(c) != source]
        return self._finish(since, not still, "")

    def douse(self, cell: Cell, cross: bool = False, until: float = math.inf) -> Result:
        """Walk to where `cell` is in spraying reach (fetching the extinguisher first if needed), then spray at it."""
        since, ex = self.ticks, self.extinguisher
        if ex is None or (ex.held and ex.charges <= 0):
            return self._finish(since, False, "refused")
        if not ex.held:
            got = self.fetch(cross, until)
            if not got.done:
                return self._finish(since, False, got.reason)
        r, (ti, tj) = ex.rules.reach, cell
        walked = self.walk(lambda c: abs(c[0] - ti) <= r and abs(c[1] - tj) <= r, cross, until)
        if not walked.done:
            return self._finish(since, False, walked.reason)
        return self._finish(since, self.spray(cell).done, "refused")

    # the lock tasks

    def enter(self, digit: int) -> Result:
        """Enter one digit from here (the keypad in this cell or one next to it), and stand through the lockout if it
        is wrong. done = the door is open afterwards."""
        since, lk = self.ticks, self.lock
        if lk is None or self.items.job or not lk.start(self.cell(), digit):
            return self._finish(since, False, "refused")
        while not self.over and lk.job:
            self._step()
        return self._finish(since, not lk.locked, "" if not lk.locked else "wrong code")

    def code(self, digit: int, cross: bool = False, until: float = math.inf) -> Result:
        """Walk next to the keypad, then enter `digit`."""
        since, lk = self.ticks, self.lock
        if lk is None or not lk.locked or lk.attempts <= 0:
            return self._finish(since, False, "refused")
        walked = self.walk(lk.in_reach, cross, until)
        if not walked.done:
            return self._finish(since, False, walked.reason)
        entered = self.enter(digit)
        return self._finish(since, entered.done, entered.reason or "refused")
