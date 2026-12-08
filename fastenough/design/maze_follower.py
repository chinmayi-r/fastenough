"""How the follower moves in the maze. The settings it reads (tie, contact, seed) are listed at the top of maze_grid.py.

The follower takes one step along a shortest way to the robot's cell. It never enters the strip: while the robot is
on the strip it goes to the aisle cell in front of the door nearest the robot, counted in steps along the strip,
and stands there. This file settles the two ties the design left open: between equally short ways, and between two
doors that are equally near the robot.

Under tie="random" a tie is settled by a numbered draw of the room's stream. Draw 0 settles the door, for the whole
run. Draw n settles the follower's n-th step of the run. The steps are counted, not the ticks, so a room whose
durations are all multiplied by one number (maze_rooms.make_room, time_scale) plays the same game cell for cell.
"""

from __future__ import annotations

import random
from functools import lru_cache

from fastenough.design.maze_map import STEP


@lru_cache(maxsize=None)
def draws(seed, most):
    """The room's stream of chance for ties: draw 0 settles the door, draw n the follower's n-th step."""
    rng = random.Random(f"maze ties {seed}")
    return tuple(rng.random() for _ in range(most + 1))


class Forks:
    """A stream of chance that a player writes itself, put in a copy of the rules in place of the seed, so that
    the player can try every way the ties can fall (maze_ties.outcomes). Draw `number` is settled as `chosen` says,
    and by the first option where it says nothing. `met` notes every tie that was met and how many options it had."""

    def __init__(self, chosen=()):
        self.chosen, self.met = dict(chosen), {}

    def take(self, number, of):
        self.met[number] = of
        return self.chosen.get(number, 0)


def pick(room, number, of):
    """Under tie="random": which of `of` equally good options draw `number` takes."""
    if isinstance(room.seed, Forks):
        return room.seed.take(number, of)
    return int(draws(room.seed, room.run_ticks)[number] * of)


def door_for(room, maze, cell):
    """The door the follower waits at while the robot stands on strip cell `cell`."""
    doors = maze.nearest_doors[cell]
    if len(doors) == 1:
        return doors[0]
    if room.tie == "random":
        return doors[pick(room, 0, len(doors))]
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
        count = -(-tick // room.follower_ticks)  # this is the follower's count-th step: its steps are that far apart
        nxt = options[pick(room, count, len(options))][1]
    else:
        ways = dict(options)
        nxt = next(ways[d] for d in room.tie if d in ways)
    return f if nxt == r and room.contact == "blocks" else nxt
