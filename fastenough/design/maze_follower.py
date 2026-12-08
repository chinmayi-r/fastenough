"""How the follower moves in the maze. The settings it reads (tie, contact, seed) are listed at the top of maze_grid.py.

The follower takes one step along a shortest way to the robot's cell. It never enters the strip: while the robot is
on the strip it goes to the aisle cell in front of the door nearest the robot, counted in steps along the strip,
and stands there. This file settles the two ties the design left open: between equally short ways, and between two
doors that are equally near the robot.
"""

from __future__ import annotations

import random
from functools import lru_cache

from fastenough.design.maze_map import STEP


@lru_cache(maxsize=None)
def draws(seed, ticks):
    """The room's stream of chance for ties: draw 0 settles the door, draw t a turn at tick t."""
    rng = random.Random(f"maze ties {seed}")
    return tuple(rng.random() for _ in range(ticks + 1))


def door_for(room, maze, cell):
    """The door the follower waits at while the robot stands on strip cell `cell`."""
    doors = maze.nearest_doors[cell]
    if len(doors) == 1:
        return doors[0]
    if room.tie == "random":
        return doors[int(draws(room.seed, room.run_ticks)[0] * len(doors))]
    for letter in room.tie:
        along = [door[0] * STEP[letter][0] + door[1] * STEP[letter][1] for door in doors]
        if max(along) != min(along):
            return doors[along.index(max(along))]
    return doors[0]


def follower_step(room, maze, f, r, tick):
    """The follower's cell after its step at `tick`, with the robot on cell r."""
    target = maze.front[door_for(room, maze, r)] if r in maze.on_strip else r
    options = maze.toward(f, target)
    if not options:
        return f  # it is there already (it stands in front of the door), or it is walled off
    if len(options) == 1:
        nxt = options[0][1]
    elif room.tie == "random":
        nxt = options[int(draws(room.seed, room.run_ticks)[tick] * len(options))][1]
    else:
        ways = dict(options)
        nxt = next(ways[d] for d in room.tie if d in ways)
    return f if nxt == r and room.contact == "blocks" else nxt
