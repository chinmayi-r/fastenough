"""A planner for the fire room's tasks: every order of commands, on tables of when each cell burns, floods or shuts
(llm_notes/DESIGN.md, chunk 19).

gate.py does this for the fire task: the fire never depends on the robot, so its future is one table, and a search
over orders of commands reads the table. The same holds for the alarm, glass, wind, flood and people tasks, and for
the composed tasks burst, lockdown and combo, so one search covers them. Burst: the agent is told nothing of water
until the pipe bursts, so the planner plans the fire task until a wet cell is shown, then forecasts the water from
the wet cells as in the flood task. Lockdown: the alarm is hidden, so no door is forecast until it sounds; then its
deadline is known (A138, llm_notes/ASSUMPTIONS_planner_more.md). It does not hold for the extinguisher: a spray
changes the fire. So the search carries the sprays made so far in its state, and reads the fire off the table those
sprays leave (A139, same file): a spray at tick t puts out the burning cells of the 5 x 5 square around its target
(never the fire's first cell); outside the square the table is as it was; inside, each cell catches again from a
burning neighbour one front step later, and from there the front crosses the square at its pace. What an item lost
before the spray stays lost. The episode's end tick is left as without the spray (the room ends it later, if
anything). Commands ("take",) and ("spray", cell).

  Seen              the room as tables: when each cell burns and gets wet, when the door shuts, where the pieces lie
  seen_now(skills)  what an agent is shown now, and a forecast for the rest: the planner on what is shown
  seen_true(...)    the room's own future, read off a copy of the room played forward: the reference
  act(seen, s, a)   the state after one command, or None if it cannot be done
  table_of(seen, s) the fire the state's sprays leave: (cell -> tick it burns, cell -> ticks of drain already paid)
  plan(seen, s)     exhaustive search, cut only where a cut cannot lose the best: (value banked, commands, steps)

Commands are the interface's: ("get", k), ("home",), ("clear", cell), each get and home also with True (may cross
fire) and "glass" (may step on pieces). Forecast: the fire front moves one cell per 30 ticks at p = 0.015 (gate.py,
A68), faster or slower by the wind's factor in each direction; water one cell per 30 * 0.015 / p ticks; embers are
not forecast; the wind is assumed to keep blowing as it does now; an alarm that has not sounded is assumed to fall in
the middle of the ticks still possible. These are choices, written as A123 in ASSUMPTIONS.md.
"""

from __future__ import annotations

import copy
import functools
import heapq
import math
from dataclasses import dataclass
from typing import NamedTuple

import numpy as np

from fastenough.tasks.fire import driving
from fastenough.tasks.fire.driving import fire_ticks
from fastenough.tasks.fire.fire import BLOCKED, BURNING
from fastenough.tasks.fire.gate import FRONT_TICKS
from fastenough.tasks.fire.items import BAG, FLOOR, SAVED

NEIGHBOURS = ((1, 0), (-1, 0), (0, 1), (0, -1))  # east, west, north, south: FireGrid.step's order of factors
INF = math.inf


@dataclass
class Seen:
    fl: object  # the task's settings (env.FireLabConfig)
    t0: int  # the tick the tables were made at
    open: frozenset  # cells the robot may stand on now
    safe: frozenset
    door_cells: frozenset  # cells lost when the door shuts
    door: float  # the tick it shuts (inf: never)
    burn: dict  # cell -> tick it catches fire (at most t0: burning now; inf: never)
    wet: dict  # cell -> tick it gets wet
    glass: frozenset  # cells with pieces now
    cells: list
    start: list  # what each item was worth at reset
    worth: list  # what it is worth at t0
    person: list
    t_end: int
    nbrs: dict = None  # cell -> the open cells next to it
    goals: dict = None  # (command name, its target) -> the cells it can be done from
    grid: object = None  # the room's FireGrid: a cell's centre
    ext: object = None  # the extinguisher task: an Ext, else None
    tables: dict = None  # sprays made -> the fire they leave (table_of)

    def __post_init__(self) -> None:
        self.nbrs = {c: [n for n in ((c[0] + a, c[1] + b) for a, b in NEIGHBOURS) if n in self.open] for c in self.open}
        self.goals = {}
        self.tables = {(): (self.burn, {})}


class Ext(NamedTuple):
    """The extinguisher task's part of the tables: where it lies, its rules, the fire's first cell, and the ticks a
    front step takes in each direction (the forecast's, so a cell put out catches again at the forecast's pace)."""

    cell: tuple
    rules: object
    source: tuple
    per: tuple


class State(NamedTuple):
    pos: tuple
    t: int
    hp: float
    held: float = 0.0
    carrying: int = 0
    saved: float = 0.0
    taken: frozenset = frozenset()
    person: bool = False  # a person is with the robot
    swept: frozenset = frozenset()
    xy: tuple = None  # the exact point the base is at (None: the centre of pos). A billionth of a metre decides which
    #                   cell the base is in on the tick it crosses from one cell to the next, so the plan keeps it
    ext: bool = False  # the robot holds the extinguisher
    charges: int = 0  # sprays left
    sprays: tuple = ()  # the sprays made, each (tick it took effect, target): the key of the fire table (table_of)


def value(w: Seen, k: int, t: int, table: tuple | None = None) -> float:
    """What item k is worth at tick t if it still lies on the floor. table: the fire after sprays (table_of)."""
    c, fl = w.cells[k], w.fl
    burn, paid = table if table is not None else w.tables[()]
    lost = (fl.people.drain if w.person[k] else fl.items.drain) * (paid.get(c, 0) + max(0, t - max(burn.get(c, INF), w.t0)))
    if fl.flood is not None and not w.person[k]:
        lost += fl.flood.drain * max(0, t - max(w.wet.get(c, INF), w.t0))
    return max(0.0, w.worth[k] - w.start[k] * lost)


def live(w: Seen, s: State) -> list:
    table = table_of(w, s)
    return [k for k in range(len(w.cells)) if k not in s.taken and value(w, k, s.t, table) > 0]


def table_of(w: Seen, s: State) -> tuple:
    """The fire after the state's sprays: (cell -> the tick it burns, cell -> drain ticks paid before a spray put it
    out). Made once per list of sprays and kept on the tables."""
    if s.sprays not in w.tables:
        burn, paid = table_of(w, s._replace(sprays=s.sprays[:-1]))
        w.tables[s.sprays] = sprayed(w, burn, paid, *s.sprays[-1])
    return w.tables[s.sprays]


def sprayed(w: Seen, burn: dict, paid: dict, t: int, target: tuple) -> tuple | None:
    """The table after a spray at `target` takes effect at tick t (A139). None: nothing burning there to put out."""
    (ti, tj), r, per = target, w.ext.rules.radius, w.ext.per
    square = {c for c, b in burn.items() if b <= t and abs(c[0] - ti) <= r and abs(c[1] - tj) <= r and c != w.ext.source}
    if not square:
        return None
    paid = dict(paid)
    for c in square:
        paid[c] = paid.get(c, 0) + max(0, t - max(burn[c], w.t0))
    seeds = {}  # the fire comes back into the square from each burning neighbour outside it, one front step later
    for n in square:
        for (di, dj), ticks in zip(NEIGHBOURS, per):
            c = (n[0] - di, n[1] - dj)
            if c in burn and c not in square and burn[c] < INF:
                seeds[n] = min(seeds.get(n, INF), max(burn[c], t) + ticks)
    burn = dict(burn)
    burn.update(spread(seeds, square, per))  # inside the square only: outside, the table is as it was
    return burn, paid


def over(w: Seen, s: State) -> bool:
    return s.hp <= 0 or s.t >= w.t_end


def stand(w: Seen, s: State, n: int) -> State:
    """n ticks in the cell the robot is on; health is paid for the ticks in which the cell burns (gate.spend)."""
    in_fire = fire_ticks(table_of(w, s)[0].get(s.pos, INF), s.t, n)
    return s._replace(t=s.t + n, hp=s.hp - w.fl.health_loss_per_tick * in_fire)


def drive(w: Seen, x: float, y: float, t: int, hp: float, target: tuple, person: float, burn: dict) -> tuple:
    """A drive from the point (x, y) to the centre of `target`, as the room does it: (x, y, t, hp) at the end
    (tasks/fire/driving.py, where the counting is explained). Until Dec 18 a step was 4, 6 or 8 ticks whatever the point
    it began at, and its health was charged to the cell being entered."""
    fl = w.fl
    return driving.drive(w.grid, fl.max_base_step, fl.health_loss_per_tick, burn, x, y, t, hp, target, person, w.wet,
                         fl.flood.slow if fl.flood is not None else 1.0)


def point(w: Seen, s: State) -> tuple:
    return s.xy if s.xy is not None else w.grid.center_of(*s.pos)


@functools.lru_cache(maxsize=None)
def step_ticks(slow_a: float, slow_b: float, cell: float = 0.2, step: float = 0.05) -> int:
    """Ticks to drive from the centre of one cell to the centre of the next, when the base moves 1/slow_a as far a
    tick while its centre is in the first cell and 1/slow_b in the second. This is Skills._drive on env.step, counted:
    the drive asks for `slow` times what is left, at most `step`, and the env divides the move by the slow (the fix
    of Dec 2, commit 4275c13). So a slowed tick covers step / slow: 8 ticks a cell in water or with a person, 6 where only
    one of the two cells is slow, 4 where nothing is. Before that fix the drive asked for only what was left, the last
    5 cm were closed by halves, and a slow cell took 15 ticks (A125). test_rooms_grid.py holds this to the room."""
    done, ticks = 0.0, 0
    while cell - done >= 1e-4:
        done += min(cell - done, step / (slow_a if done < cell / 2 - 1e-9 else slow_b))
        ticks += 1
    return ticks


def reach(w: Seen, s: State, cross: bool, glass: bool) -> tuple:
    """From where the robot is, the best way to every cell at once: (cost of each cell, the cell before it). A cost is
    (pieces stepped on, tick of arrival), fewest pieces first, as Skills.route. A cell is kept out of if it burns when
    the robot would get there (unless cross), has pieces (unless glass), or is behind the shut door. The door waits
    for a robot that is in the doorway when its tick comes (the fix of Dec 2, commit a5bc393), so from inside the doorway
    every way stays open; from outside, the doorway is shut from that tick on. Wading and walking with a person are
    slower."""
    fl = w.fl
    with_person = fl.people.slow if s.person else 1.0
    per = step_ticks(with_person, with_person, fl.grid.cell_size, fl.max_base_step)
    slow, wet, burn = (fl.flood.slow if fl.flood is not None else 1.0), w.wet, table_of(w, s)[0]
    pieces, nbrs, door, shut = w.glass - s.swept, w.nbrs, w.door, w.door_cells
    best, prev = {s.pos: (0, s.t)}, {s.pos: None}
    first, (x, y), (cx, cy) = None, point(w, s), w.grid.center_of(*s.pos)
    if abs(x - cx) > 1e-6 or abs(y - cy) > 1e-6:  # beside the centre (at reset): the first step is not a whole cell
        first = {n: drive(w, x, y, s.t, INF, n, with_person, burn)[2] - s.t for n in nbrs.get(s.pos, ())}
    if not wet and not pieces and first is None:  # every step costs the same, so breadth first gives the same table
        layer, t = [s.pos], s.t
        while layer:
            t, nxt = t + per, []
            for c in layer:
                for n in nbrs[c]:
                    if n in best or (not cross and burn[n] <= t) or (t >= door and n in shut and c not in shut):
                        continue  # on fire then; or behind the door, which shuts once the robot is out of the doorway
                    best[n], prev[n] = (0, t), c
                    nxt.append(n)
            layer = nxt
        return best, prev
    queue = [(0, s.t, s.pos)]
    while queue:
        hurt, t, c = heapq.heappop(queue)
        if best[c] != (hurt, t):
            continue
        wade = with_person * (slow if wet and wet.get(c, INF) <= t else 1.0)
        for n in nbrs.get(c, ()):
            if first is not None and c == s.pos:
                at = t + first[n]
            else:
                at = t + step_ticks(wade, with_person * (slow if wet and wet.get(n, INF) <= t else 1.0), fl.grid.cell_size, fl.max_base_step)
            if (not cross and burn.get(n, INF) <= at) or (at >= door and n in shut and c not in shut):
                continue
            if n in pieces:
                if not glass:
                    continue
                cost = (hurt + 1, at)
            else:
                cost = (hurt, at)
            if n not in best or cost < best[n]:
                best[n], prev[n] = cost, c
                heapq.heappush(queue, (*cost, n))
    return best, prev


def walk(w: Seen, s: State, ways: tuple, goal: frozenset) -> State | None:
    """Walk to the cell of `goal` that is cheapest to reach in `ways` (from reach). None: no way, or the episode ends
    on the way."""
    best, prev = ways
    ends = [c for c in goal if c in best]
    if not ends:
        return None
    end, path, pieces, burn = min(ends, key=lambda c: (best[c], c)), [], w.glass - s.swept, table_of(w, s)[0]
    c = end
    while c != s.pos:
        path.append(c)
        c = prev[c]
    (x, y), t, hp = point(w, s), s.t, s.hp
    person = w.fl.people.slow if s.person else 1.0
    for cell in reversed(path):
        x, y, t, hp = drive(w, x, y, t, hp, cell, person, burn)
        if cell in pieces:
            hp -= w.fl.glass.damage
        if hp <= 0 or t >= w.t_end:
            return None
    return s._replace(pos=end, t=t, hp=hp, xy=(x, y))


def path_of(w: Seen, s: State, command: tuple) -> list | None:
    """The cells the plan walks through for `command` from state s, in order (empty: it is done from here).
    None: no way. A runner sends these one at a time, so the room walks the way the plan counted."""
    how = (any(x is True for x in command[1:]), "glass" in command[1:]) if command[0] != "clear" else (False, False)  # `is`: item 1 == True
    best, prev = reach(w, s, *how)
    ends = [c for c in goal_of(w, command) if c in best]
    if not ends:
        return None
    c, path = min(ends, key=lambda c: (best[c], c)), []
    while c != s.pos:
        path.append(c)
        c = prev[c]
    return path[::-1]


def around(w: Seen, cell: tuple, reach: int) -> frozenset:
    """The cells the robot can stand on within `reach` of `cell`."""
    return frozenset((cell[0] + a, cell[1] + b) for a in range(-reach, reach + 1) for b in range(-reach, reach + 1)) & w.open


def goal_of(w: Seen, command: tuple) -> frozenset:
    if command[0] == "home":
        return w.safe
    key = command[:2] if command[0] != "take" else ("take",)
    if key not in w.goals:
        w.goals[key] = (around(w, w.cells[command[1]], w.fl.items.reach) if command[0] == "get"
                        else around(w, w.ext.cell, 1) if command[0] == "take"
                        else around(w, command[1], w.ext.rules.reach) if command[0] == "spray"
                        else around(w, command[1], w.fl.glass.reach))
    return w.goals[key]


def act(w: Seen, s: State, command: tuple, ways: dict | None = None) -> State | None:
    """The state after one command, or None: no way there, the bag rules forbid it, or the episode ends first.
    ways: the reach() tables of state s made so far, by (cross, glass); a search passes one dict per state."""
    fl, name = w.fl, command[0]
    how = (any(x is True for x in command[1:]), "glass" in command[1:]) if name != "clear" else (False, False)  # `is`: item 1 == True
    if name == "get" and (command[1] in s.taken or s.person or (w.person[command[1]] and s.carrying)):
        return None  # already taken; a person goes alone, and nothing joins a person
    if name == "home" and not s.carrying:
        return None
    if (name == "take" and (w.ext is None or s.ext)) or (name == "spray" and not (s.ext and s.charges > 0)):
        return None
    ways = {} if ways is None else ways
    if how not in ways:
        ways[how] = reach(w, s, *how)
    s = walk(w, s, ways[how], goal_of(w, command))
    if s is None:
        return None
    if name == "get":
        k = command[1]
        s = stand(w, s, fl.people.pick_ticks if w.person[k] else fl.items.pick_ticks)
        s = s._replace(taken=s.taken | {k}, carrying=s.carrying + 1, held=s.held + value(w, k, s.t, table_of(w, s)),
                       person=w.person[k])
    elif name == "home":
        s = stand(w, s, fl.items.drop_ticks)
        s = s._replace(saved=s.saved + (0.0 if over(w, s) else s.held), held=0.0, carrying=0, person=False)
    elif name == "take":
        s = stand(w, s, w.ext.rules.take_ticks)._replace(ext=True)
    elif name == "spray":
        n = w.ext.rules.spray_ticks  # the room puts the fire out on the spray's last tick before it takes health
        done, sprays = s.t + n, s.sprays + ((s.t + n, command[1]),)
        if sprays not in w.tables:
            w.tables[sprays] = sprayed(w, *table_of(w, s), done, command[1])
        if w.tables[sprays] is None:
            return None  # nothing burning there then: a spray that puts out nothing is not worth a tick
        s = stand(w, stand(w, s, n - 1)._replace(sprays=sprays, charges=s.charges - 1), 1)
    else:
        s = stand(w, s, fl.glass.sweep_ticks)._replace(swept=s.swept | {command[1]})
    return None if over(w, s) else s


def in_the_way(w: Seen, s: State, goal: frozenset, ways: dict) -> tuple | None:
    """The first cell with pieces on the way to `goal` when pieces may be stepped on, if the robot can get next to it
    without stepping on any: the one worth sweeping."""
    pieces = w.glass - s.swept
    for how in ((False, True), (False, False)):
        if how not in ways:
            ways[how] = reach(w, s, *how)
    best, prev = ways[False, True]
    ends = [c for c in goal if c in best]
    if not ends:
        return None
    c, first = min(ends, key=lambda c: (best[c], c)), None
    while c != s.pos:
        first, c = (c if c in pieces else first), prev[c]
    return first if first is not None and around(w, first, w.fl.glass.reach) & ways[False, False][0].keys() else None


def options(w: Seen, s: State, ways: dict) -> list:
    """The commands worth trying in state s: items by value, home, and with glass in the way the sweep that opens it."""
    table = table_of(w, s)
    todo = sorted(live(w, s), key=lambda k: -value(w, k, s.t, table)) if not s.person else []
    todo = [k for k in todo if not (w.person[k] and s.carrying)]
    flags = [(), (True,)] + ([("glass",), (True, "glass")] if w.glass - s.swept else [])
    out = [("get", k) + flag for k in todo for flag in flags]
    out += [("home",) + flag for flag in flags] if s.carrying else []
    if w.ext is not None and todo:
        if not s.ext and w.ext.rules.charges > 0:
            out += [("take",) + flag for flag in flags]
        elif s.ext and s.charges > 0:  # spray where the three most valuable items lie; act drops one that puts out nothing
            out += [("spray", w.cells[k]) + flag for k in todo[:3] for flag in flags]
    if w.glass - s.swept:
        goals = [goal_of(w, ("get", k)) for k in todo[:2]] + ([w.safe] if s.carrying else [])
        out += [("clear", c) for c in dict.fromkeys(in_the_way(w, s, g, ways) for g in goals) if c is not None]
    return out


def plan(w: Seen, start: State, limit: int = 200_000) -> tuple:
    """Exhaustive search from `start` (gate.plan, with the tasks' rules). Returns (value banked, commands, steps).
    limit: stop opening new states after this many; the best plan found so far is returned and steps == limit."""
    best, first, fronts, steps = start.saved, (), {}, 0

    def search(s: State, done: tuple) -> None:
        nonlocal best, first, steps
        if s.saved > best:
            best, first = s.saved, done
        if steps >= limit:
            return
        steps += 1
        table = table_of(w, s)
        if s.saved + s.held + sum(value(w, k, s.t, table) for k in live(w, s)) <= best:
            return  # even banking everything left cannot beat the best found so far
        labels = fronts.setdefault((s.taken, s.pos, s.carrying, s.swept, s.ext, s.sprays), [])
        if any(t <= s.t and hp >= s.hp and held >= s.held and saved >= s.saved for t, hp, held, saved in labels):
            return  # the same items, place and sweeps, and an earlier visit was at least as good in every way
        labels.append((s.t, s.hp, s.held, s.saved))
        seen, ways = set(), {}
        for command in options(w, s, ways):
            after = act(w, s, command, ways)
            key = None if after is None else (command[:2], after.t, after.hp)
            if after is not None and key not in seen:
                seen.add(key)
                search(after, done + (command,))

    search(start, ())
    return best, first, steps


def spread(sources: dict, free, ticks_per_cell, blocked=lambda cell, at: False) -> dict:
    """When a front that is at `sources` (cell -> tick) reaches every cell of `free`, moving one cell in direction d
    per ticks_per_cell[d] ticks. inf: never."""
    when = {c: INF for c in free}
    when.update(sources)
    queue = [(t, c) for c, t in sources.items()]
    heapq.heapify(queue)
    while queue:
        t, c = heapq.heappop(queue)
        if when[c] != t:
            continue
        for (di, dj), per in zip(NEIGHBOURS, ticks_per_cell):
            n, at = (c[0] + di, c[1] + dj), t + per
            if n in when and at < when[n] and not blocked(n, at):
                when[n] = at
                heapq.heappush(queue, (at, n))
    return when


def end_tick(fl, burn: dict) -> int:
    """The tick the episode ends: the share of free floor that ends it is burning, or the cap."""
    lit = sorted(b for b in burn.values() if b < INF)
    need = math.ceil(fl.end_coverage * len(burn) - 1e-9)
    return int(min(fl.max_ticks, lit[need - 1])) if 0 < need <= len(lit) else fl.max_ticks


def state_of(skills) -> State:
    items, ex = skills.items, skills.extinguisher
    pose = skills.inner.robot.base.get_pose()
    return State(skills.cell(), skills.ticks, skills.info.get("health", skills.inner.fl.health), items.total(BAG),
                 items.where.count(BAG), items.total(SAVED),
                 frozenset(k for k, place in enumerate(items.where) if place != FLOOR), items.with_person(),
                 xy=(float(pose.x), float(pose.y)), ext=ex is not None and ex.held,
                 charges=ex.charges if ex is not None else 0)


def front_ticks(skills, caution: float) -> tuple:
    """Ticks a front step takes in each direction (NEIGHBOURS' order) in the forecast at this tick."""
    factors = skills.wind.factors(skills.ticks) if skills.wind is not None else (1.0,) * 4
    p = skills.fire.config.p_spread * caution
    return tuple(FRONT_TICKS * 0.015 / (p * f) for f in factors)


def _seen(skills, burn: dict, wet: dict, door: float, caution: float = 1.0) -> Seen:
    inner, items, fl, ex = skills.inner, skills.items, skills.inner.fl, skills.extinguisher
    opened = frozenset(skills.open)
    ext = Ext(ex.cell, ex.rules, skills.fire.ignition, front_ticks(skills, caution)) if ex is not None else None
    return Seen(fl, skills.ticks, opened, frozenset(c for c in opened if skills.safe(c)),
                frozenset() if inner.door_closed else frozenset(inner.door_keep_out), door, burn, wet,
                frozenset(skills.glass.cells) if skills.glass is not None else frozenset(), list(items.cells),
                list(items.start), list(items.value), [items.is_person(k) for k in range(len(items.cells))], end_tick(fl, burn),
                grid=skills.fire, ext=ext)


def seen_now(skills, caution: float = 1.0, alarm: str = "middle") -> Seen:
    """The tables an agent could write from what it is shown at this tick (the module's docstring has the forecast).
    caution: how much faster than average the fire and the water are assumed to spread (1.5: the fire task's careful
    planner, A97)."""
    inner, fire, fl, now = skills.inner, skills.fire, skills.inner.fl, skills.ticks
    nx, ny = fire.config.shape
    free = [(i, j) for i in range(nx) for j in range(ny) if fire.state[i, j] != BLOCKED]
    burning = {c: now for c in free if fire.state[c] == BURNING}
    wet = {}
    if skills.flood is not None:
        per = FRONT_TICKS * 0.015 / (fl.flood.p_spread * caution) if fl.flood.p_spread > 0 else INF
        dry = (lambda c, at: False) if fl.flood.in_safe_strip else (lambda c, at: skills.safe(c))
        wet = spread({c: now for c in free if skills.flood.wet[c]}, free, (per,) * 4, lambda c, at: c in burning or dry(c, at))
    burn = spread(burning, free, front_ticks(skills, caution), lambda c, at: wet.get(c, INF) <= at)
    door = INF
    if skills.alarm is not None and fl.alarm.effect == "door" and not inner.door_closed:
        told = skills.alarm.seen(now)
        low = max(fl.alarm.earliest, now + fl.alarm.warning + 1)
        if told["on"]:
            door = told["deadline"]
        elif not fl.alarm.hidden:  # the lockdown task's alarm is hidden: until it sounds the agent is told nothing of a
            #                        door, so none is forecast (A138, llm_notes/ASSUMPTIONS_planner_more.md)
            door = {"middle": (low + max(fl.alarm.latest, low)) / 2, "early": low, "late": max(fl.alarm.latest, low)}[alarm]
    return _seen(skills, burn, wet, door, caution)


def true_tables(room) -> tuple:
    """(burn, wet, door tick) of a room: `room` is a rooms_grid.Room just reset to it (or a copy of one part way
    through), and is played here from its tick to the cap with the robot standing unharmed. Nothing of this depends on
    the robot, except a spray in the extinguisher task: these are the tables of a room where no further spray is made
    (sprayed() then changes them locally). A cell burning at the room's tick is marked as burning from that tick."""
    nx, ny = room.fire.config.shape
    free = [(i, j) for i in range(nx) for j in range(ny) if room.fire.state[i, j] != BLOCKED]
    burn, wet = {c: INF for c in free}, {c: INF for c in free}
    zero = np.zeros(11, dtype=np.float32)
    for t in range(room._tick, room.fl.max_ticks + 1):  # pylint: disable=protected-access
        for c in free:
            if burn[c] == INF and room.fire.state[c] == BURNING:
                burn[c] = t
            if room.flood is not None and wet[c] == INF and room.flood.wet[c]:
                wet[c] = t
        room._health = room.fl.health  # pylint: disable=protected-access
        room.step(zero)
    door = room.alarm.deadline if room.alarm is not None and room.fl.alarm.effect == "door" else INF
    return burn, (wet if room.flood is not None else {}), door


def true_now(skills, tables: tuple) -> tuple:
    """The room's own future from this tick: `tables` (true_tables at reset) while they hold, which is until a spray
    has changed the fire (extinguisher task); from then on the tables of a copy of the room played on from now. The
    copy is the grid version's room: skills.inner must be a rooms_grid.Room, not the simulator."""
    ex = skills.extinguisher
    if ex is None or ex.charges == ex.rules.charges:
        return tables
    return true_tables(copy.deepcopy(skills.inner))


def seen_true(skills, tables: tuple, caution: float = 1.0) -> Seen:
    """caution: only the pace at which a cell put out by a spray catches again (extinguisher task)."""
    burn, wet, door = tables
    return _seen(skills, burn, wet, INF if skills.inner.door_closed else door, caution)
