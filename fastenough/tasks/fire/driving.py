"""One drive of the base, counted tick by tick as the room does it. Used by every planner that predicts a walk.

A planner has to know two things about a walk before the robot makes it: at which tick it ends, and how much health
it costs. Until Dec 18 2026 the planners counted 4 ticks a cell (6 or 8 in water) and charged the health of a whole
step to the cell being entered. The room does neither exactly:
  - at reset the base stands half a cell beside its cell's centre, so the first step takes 2 or 6 ticks;
  - health is taken each tick in the cell the base is in at that moment, after the fire has spread, so the ticks
    spent leaving a burning cell cost health and some of the ticks spent entering one do not.
drive() repeats the room's own arithmetic: Skills._drive (ask for what is left, times the slow, at most one step),
Skills._step (the action is a 32-bit number), env.step (a slowed move is divided by the slow; the base moves, the
fire spreads, then health is taken). A billionth of a metre decides which cell the base is in on the tick it crosses
from one cell to the next, so a planner carries the exact point (x, y) from drive to drive.
Held to the room, command by command, by research/fire/tests/test_rooms_grid.py.
"""

from __future__ import annotations

import math
import struct

INF = math.inf
_WAYS: dict = {}  # (the grid's numbers, the point a drive begins at, its target, the two slows) -> run()


def fire_ticks(burn: float, t: int, n: int) -> int:
    """Of the n ticks that begin at t, t + 1, ...: how many cost health in a cell that catches fire at tick `burn`.
    The room moves the base, lets the fire spread, and only then takes health (env.step). So a tick that begins at
    tick T costs health if the cell burns at T + 1."""
    return int(min(n, max(0, t + n - max(burn - 1, t))))


def f32(v: float) -> float:
    """v as the 32-bit number it becomes in the action that Skills._step sends."""
    return struct.unpack("f", struct.pack("f", v))[0]


def run(grid, step: float, x: float, y: float, target: tuple, by_of) -> tuple:
    """One drive from the point (x, y) to the centre of `target`: (the cell the base is in after each tick, x, y at
    the end). grid: the room's FireGrid. by_of(cell, k): how many times slower the base is on tick k of the drive,
    standing in `cell` when that tick begins."""
    c = grid.config
    x0, y0, size = c.x_min, c.y_min, c.cell_size
    (tx, ty), cells = grid.center_of(*target), []
    while len(cells) < 400:
        dx, dy = tx - x, ty - y
        if max(abs(dx), abs(dy)) < 1e-4:  # Skills._drive: arrived
            break
        by = by_of((math.floor((x - x0) / size), math.floor((y - y0) / size)), len(cells))
        mx, my = f32(min(max(dx * by, -step), step)), f32(min(max(dy * by, -step), step))  # Skills._step: 32-bit
        if by > 1.0:
            mx, my = mx / by, my / by  # env.step: a slowed move is divided by the slow
        x, y = x + mx, y + my
        cells.append((math.floor((x - x0) / size), math.floor((y - y0) / size)))
    return tuple(cells), x, y


def drive(grid, step: float, loss: float, burn: dict, x: float, y: float, t: int, hp: float, target: tuple,
          person: float = 1.0, wet: dict | None = None, slow: float = 1.0) -> tuple:
    """A drive from the point (x, y) to the centre of `target`, begun at tick t with health hp: (x, y, t, hp) at its
    end. burn, wet: cell -> the tick it catches fire, gets wet. loss: health a tick in fire. person: how many times
    slower the base is with a person along; slow: how many times slower in water."""
    c = grid.config
    a = (math.floor((x - c.x_min) / c.cell_size), math.floor((y - c.y_min) / c.cell_size))
    wet_a, wet_b = (wet.get(a, INF), wet.get(target, INF)) if wet else (INF, INF)
    cx, cy = grid.center_of(*a)
    if wet and (t < wet_a <= t + 20 or t < wet_b <= t + 20 or abs(x - cx) > 1e-6 or abs(y - cy) > 1e-6):
        # water arrives on the way, or the drive may cut through a third cell: nothing kept, counted as it comes
        cells, x, y = run(grid, step, x, y, target, lambda here, k: person * (slow if wet.get(here, INF) <= t + k else 1.0))
    else:
        by_a, by_b = person * (slow if wet_a <= t else 1.0), person * (slow if wet_b <= t else 1.0)
        key = (c.x_min, c.y_min, c.cell_size, step, x, y, target, by_a, by_b)
        if key not in _WAYS:
            _WAYS[key] = run(grid, step, x, y, target, lambda here, k: by_a if here == a else by_b)
        cells, x, y = _WAYS[key]
    for k, cell in enumerate(cells):
        if burn.get(cell, INF) <= t + k + 1:  # the fire has spread before health is taken
            hp -= loss
    return x, y, t + len(cells), hp
