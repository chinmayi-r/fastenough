"""A planner for the fire room's tasks: every order of commands, on tables of when each cell burns, floods or shuts
(llm_notes/DESIGN.md, chunk 19).

gate.py does this for the fire task: the fire never depends on the robot, so its future is one table, and a search
over orders of commands reads the table. The same holds for the alarm, glass, wind, flood and people tasks, so one
search covers them. It does not hold for the extinguisher (a spray changes the fire), which is not planned here.

  Seen              the room as tables: when each cell burns and gets wet, when the door shuts, where the pieces lie
  seen_now(skills)  what an agent is shown now, and a forecast for the rest: the planner on what is shown
  seen_true(...)    the room's own future, read off a copy of the room played forward: the reference
  act(seen, s, a)   the state after one command, or None if it cannot be done
  plan(seen, s)     exhaustive search, cut only where a cut cannot lose the best: (value banked, commands, steps)

Commands are the interface's: ("get", k), ("home",), ("clear", cell), each get and home also with True (may cross
fire) and "glass" (may step on pieces). Forecast: the fire front moves one cell per 30 ticks at p = 0.015 (gate.py,
A68), faster or slower by the wind's factor in each direction; water one cell per 30 * 0.015 / p ticks; embers are
not forecast; the wind is assumed to keep blowing as it does now; an alarm that has not sounded is assumed to fall in
the middle of the ticks still possible. These are choices, written as A123 in ASSUMPTIONS.md.
"""

from __future__ import annotations

import functools
import heapq
import math
import struct
from dataclasses import dataclass
from typing import NamedTuple

import numpy as np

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

    def __post_init__(self) -> None:
        self.nbrs = {c: [n for n in ((c[0] + a, c[1] + b) for a, b in NEIGHBOURS) if n in self.open] for c in self.open}
        self.goals = {}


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


def value(w: Seen, k: int, t: int) -> float:
    """What item k is worth at tick t if it still lies on the floor."""
    c, fl = w.cells[k], w.fl
    lost = (fl.people.drain if w.person[k] else fl.items.drain) * max(0, t - max(w.burn.get(c, INF), w.t0))
    if fl.flood is not None and not w.person[k]:
        lost += fl.flood.drain * max(0, t - max(w.wet.get(c, INF), w.t0))
    return max(0.0, w.worth[k] - w.start[k] * lost)


def live(w: Seen, s: State) -> list:
    return [k for k in range(len(w.cells)) if k not in s.taken and value(w, k, s.t) > 0]


def over(w: Seen, s: State) -> bool:
    return s.hp <= 0 or s.t >= w.t_end


def stand(w: Seen, s: State, n: int) -> State:
    """n ticks in the cell the robot is on; health is paid for the ticks in which the cell burns (gate.spend)."""
    in_fire = fire_ticks(w.burn.get(s.pos, INF), s.t, n)
    return s._replace(t=s.t + n, hp=s.hp - w.fl.health_loss_per_tick * in_fire)


def fire_ticks(burn: float, t: int, n: int) -> int:
    """Of the n ticks that begin at t, t + 1, ...: how many cost health in a cell that catches fire at tick `burn`.
    The room moves the base, lets the fire spread, and only then takes health (env.step). So a tick that begins at
    tick T costs health if the cell burns at T + 1. Until Dec 18 this counted from T, one tick too few."""
    return int(min(n, max(0, t + n - max(burn - 1, t))))


def _f32(v: float) -> float:
    """v as the 32-bit number it becomes in the action that Skills._step sends."""
    return struct.unpack("f", struct.pack("f", v))[0]


_WAYS: dict = {}  # (the point a drive begins at, its target, the slow in the first cell and in the second) -> _run


def _run(w: Seen, x: float, y: float, target: tuple, by_of) -> tuple:
    """One drive from the point (x, y) to the centre of `target`, tick by tick with the room's own arithmetic:
    (the cell the base is in after each tick, x, y at the end). by_of(cell, k): how many times slower the base is on
    tick k, standing in `cell` when the tick begins."""
    c, step = w.fl.grid, w.fl.max_base_step
    x0, y0, size = c.x_min, c.y_min, c.cell_size
    (tx, ty), cells = w.grid.center_of(*target), []
    while len(cells) < 400:
        dx, dy = tx - x, ty - y
        if max(abs(dx), abs(dy)) < 1e-4:  # Skills._drive: arrived
            break
        by = by_of((math.floor((x - x0) / size), math.floor((y - y0) / size)), len(cells))
        mx, my = _f32(min(max(dx * by, -step), step)), _f32(min(max(dy * by, -step), step))  # Skills._step: 32-bit
        if by > 1.0:
            mx, my = mx / by, my / by  # env.step: a slowed move is divided by the slow
        x, y = x + mx, y + my
        cells.append((math.floor((x - x0) / size), math.floor((y - y0) / size)))
    return tuple(cells), x, y


def drive(w: Seen, x: float, y: float, t: int, hp: float, target: tuple, person: float) -> tuple:
    """A drive from the point (x, y) to the centre of `target`, as the room does it: (x, y, t, hp) at the end.
    It repeats Skills._drive (ask for what is left, times the slow, at most one step), Skills._step (the action is
    32-bit) and env.step (a slowed move is divided by the slow; the base moves, the fire spreads, and then health is
    taken in the cell the base is in). test_rooms_grid.py holds it to the room.

    Until Dec 18 a step was 4, 6 or 8 ticks whatever the point it began at, and its health was charged to the cell
    being entered. So a start beside the centre, and the ticks spent leaving a burning cell, were counted wrongly."""
    fl, burn, wet = w.fl, w.burn, w.wet
    c = fl.grid
    a = (math.floor((x - c.x_min) / c.cell_size), math.floor((y - c.y_min) / c.cell_size))
    slow = fl.flood.slow if fl.flood is not None else 1.0
    wet_a, wet_b = (wet.get(a, INF), wet.get(target, INF)) if wet else (INF, INF)
    cx, cy = w.grid.center_of(*a)
    if wet and (t < wet_a <= t + 20 or t < wet_b <= t + 20 or abs(x - cx) > 1e-6 or abs(y - cy) > 1e-6):
        # water arrives on the way, or the drive may cut through a third cell: nothing kept, counted as it comes
        cells, x, y = _run(w, x, y, target, lambda here, k: person * (slow if wet.get(here, INF) <= t + k else 1.0))
    else:
        by_a, by_b = person * (slow if wet_a <= t else 1.0), person * (slow if wet_b <= t else 1.0)
        key = (x, y, target, by_a, by_b)
        if key not in _WAYS:
            _WAYS[key] = _run(w, x, y, target, lambda here, k: by_a if here == a else by_b)
        cells, x, y = _WAYS[key]
    loss = fl.health_loss_per_tick
    for k, cell in enumerate(cells):
        if burn.get(cell, INF) <= t + k + 1:  # the fire has spread before health is taken
            hp -= loss
    return x, y, t + len(cells), hp


def point(w: Seen, s: State) -> tuple:
    return s.xy if s.xy is not None else w.grid.center_of(*s.pos)


@functools.lru_cache(maxsize=None)
def step_ticks(slow_a: float, slow_b: float, cell: float = 0.2, step: float = 0.05) -> int:
    """Ticks to drive from the centre of one cell to the centre of the next, when the base moves 1/slow_a as far a
    tick while its centre is in the first cell and 1/slow_b in the second. This is Skills._drive on env.step, counted:
    the drive asks for `slow` times what is left, at most `step`, and the env divides the move by the slow (Liane's fix
    of Dec 2, 4275c13). So a slowed tick covers step / slow: 8 ticks a cell in water or with a person, 6 where only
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
    for a robot that is in the doorway when its tick comes (Liane's fix of Dec 2, a5bc393), so from inside the doorway
    every way stays open; from outside, the doorway is shut from that tick on. Wading and walking with a person are
    slower."""
    fl = w.fl
    with_person = fl.people.slow if s.person else 1.0
    per = step_ticks(with_person, with_person, fl.grid.cell_size, fl.max_base_step)
    slow, wet, burn = (fl.flood.slow if fl.flood is not None else 1.0), w.wet, w.burn
    pieces, nbrs, door, shut = w.glass - s.swept, w.nbrs, w.door, w.door_cells
    best, prev = {s.pos: (0, s.t)}, {s.pos: None}
    first, (x, y), (cx, cy) = None, point(w, s), w.grid.center_of(*s.pos)
    if abs(x - cx) > 1e-6 or abs(y - cy) > 1e-6:  # beside the centre (at reset): the first step is not a whole cell
        first = {n: drive(w, x, y, s.t, INF, n, with_person)[2] - s.t for n in nbrs.get(s.pos, ())}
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
    end, path, pieces, burn = min(ends, key=lambda c: (best[c], c)), [], w.glass - s.swept, w.burn
    c = end
    while c != s.pos:
        path.append(c)
        c = prev[c]
    (x, y), t, hp = point(w, s), s.t, s.hp
    person = w.fl.people.slow if s.person else 1.0
    for cell in reversed(path):
        x, y, t, hp = drive(w, x, y, t, hp, cell, person)
        if cell in pieces:
            hp -= w.fl.glass.damage
        if hp <= 0 or t >= w.t_end:
            return None
    return s._replace(pos=end, t=t, hp=hp, xy=(x, y))


def path_of(w: Seen, s: State, command: tuple) -> list | None:
    """The cells the plan walks through for `command` from state s, in order (empty: it is done from here).
    None: no way. A runner sends these one at a time, so the room walks the way the plan counted."""
    how = (any(x is True for x in command[1:]), "glass" in command[1:]) if command[0] != "clear" else (False, False)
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
    key = command[:2]
    if key not in w.goals:
        w.goals[key] = (around(w, w.cells[command[1]], w.fl.items.reach) if command[0] == "get"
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
    ways = {} if ways is None else ways
    if how not in ways:
        ways[how] = reach(w, s, *how)
    s = walk(w, s, ways[how], goal_of(w, command))
    if s is None:
        return None
    if name == "get":
        k = command[1]
        s = stand(w, s, fl.people.pick_ticks if w.person[k] else fl.items.pick_ticks)
        s = s._replace(taken=s.taken | {k}, carrying=s.carrying + 1, held=s.held + value(w, k, s.t), person=w.person[k])
    elif name == "home":
        s = stand(w, s, fl.items.drop_ticks)
        s = s._replace(saved=s.saved + (0.0 if over(w, s) else s.held), held=0.0, carrying=0, person=False)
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
    todo = sorted(live(w, s), key=lambda k: -value(w, k, s.t)) if not s.person else []
    todo = [k for k in todo if not (w.person[k] and s.carrying)]
    flags = [(), (True,)] + ([("glass",), (True, "glass")] if w.glass - s.swept else [])
    out = [("get", k) + flag for k in todo for flag in flags]
    out += [("home",) + flag for flag in flags] if s.carrying else []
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
        if s.saved + s.held + sum(value(w, k, s.t) for k in live(w, s)) <= best:
            return  # even banking everything left cannot beat the best found so far
        labels = fronts.setdefault((s.taken, s.pos, s.carrying, s.swept), [])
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
    items = skills.items
    pose = skills.inner.robot.base.get_pose()
    return State(skills.cell(), skills.ticks, skills.info.get("health", skills.inner.fl.health), items.total(BAG),
                 items.where.count(BAG), items.total(SAVED),
                 frozenset(k for k, place in enumerate(items.where) if place != FLOOR), items.with_person(),
                 xy=(float(pose.x), float(pose.y)))


def _seen(skills, burn: dict, wet: dict, door: float) -> Seen:
    inner, items, fl = skills.inner, skills.items, skills.inner.fl
    opened = frozenset(skills.open)
    return Seen(fl, skills.ticks, opened, frozenset(c for c in opened if skills.safe(c)),
                frozenset() if inner.door_closed else frozenset(inner.door_keep_out), door, burn, wet,
                frozenset(skills.glass.cells) if skills.glass is not None else frozenset(), list(items.cells),
                list(items.start), list(items.value), [items.is_person(k) for k in range(len(items.cells))], end_tick(fl, burn),
                grid=skills.fire)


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
    factors = skills.wind.factors(now) if skills.wind is not None else (1.0,) * 4
    p = fire.config.p_spread * caution
    burn = spread(burning, free, tuple(FRONT_TICKS * 0.015 / (p * f) for f in factors), lambda c, at: wet.get(c, INF) <= at)
    door = INF
    if skills.alarm is not None and fl.alarm.effect == "door" and not inner.door_closed:
        told = skills.alarm.seen(now)
        low = max(fl.alarm.earliest, now + fl.alarm.warning + 1)
        door = told["deadline"] if told["on"] else {"middle": (low + max(fl.alarm.latest, low)) / 2, "early": low,
                                                    "late": max(fl.alarm.latest, low)}[alarm]
    return _seen(skills, burn, wet, door)


def true_tables(room) -> tuple:
    """(burn, wet, door tick) of a room: `room` is a rooms_grid.Room just reset to it, and is played here to the cap
    with the robot standing unharmed. Nothing of this depends on the robot, in the five tasks planned here."""
    assert room.extinguisher is None, "a spray changes the fire: no table"
    nx, ny = room.fire.config.shape
    free = [(i, j) for i in range(nx) for j in range(ny) if room.fire.state[i, j] != BLOCKED]
    burn, wet = {c: INF for c in free}, {c: INF for c in free}
    zero = np.zeros(11, dtype=np.float32)
    for t in range(room.fl.max_ticks + 1):
        for c in free:
            if burn[c] == INF and room.fire.state[c] == BURNING:
                burn[c] = t
            if room.flood is not None and wet[c] == INF and room.flood.wet[c]:
                wet[c] = t
        room._health = room.fl.health  # pylint: disable=protected-access
        room.step(zero)
    door = room.alarm.deadline if room.alarm is not None and room.fl.alarm.effect == "door" else INF
    return burn, (wet if room.flood is not None else {}), door


def seen_true(skills, tables: tuple) -> Seen:
    burn, wet, door = tables
    return _seen(skills, burn, wet, INF if skills.inner.door_closed else door)
