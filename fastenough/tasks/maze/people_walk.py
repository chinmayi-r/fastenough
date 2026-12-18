"""The people of "people walking through the room": who they are, and where each of them is at every tick.

Moved here unchanged from fastenough/design/people_walk.py on Dec 18, 2026 (the 3D room moves its people by these
timelines, and tasks may not import design); fastenough/design/people_walk.py still gives every name.

No rule about the robot is in this file; those are in people_grid.py. A person comes in by a staff door at their
entry tick, walks a shortest way over the aisles to each stop of their list in turn, picks there, walks to their
exit door, stands one step's time on it, and is gone. A person never enters the strip, and nothing a person does
depends on the robot: the whole walk of every person is worked out from the room alone, before the run.

How a person's time is counted (the paper helper's script counted the same way; see `timeline`):
    - A person stands on a cell for `person_ticks` and is then on the next cell: there is no in-between.
    - They are on their entry door from their entry tick. A pick begins on the tick they reach the stop and lasts
      its length. The step away from a stop takes person_ticks more on that cell, like any other step.
    - Where two ways are equally short they take the first direction in the room's `people_tie` that is a
      shortest way. Two people may share a cell.

Where the paper's named cells lie in a drawing (`places`). The paper names them for its one example maze only;
for the other mazes these are the builder's rules, to be reviewed by CR:
    ring corners   the four corners of the box around all aisle cells that are not the cell in front of a door.
                   In the example maze: (2, 1), (10, 1), (10, 7), (2, 7), as on the paper's page.
    staff doors    the aisle column farthest from the strip; its top cell and its bottom cell. In the example
                   maze: (10, 1) and (10, 7), as on the paper's page. In all five mazes they are two ring corners.
    ring cells     the aisle cells left when dead ends are cut away again and again: no bay, no door stub.
"""

from __future__ import annotations

from bisect import bisect_right
from functools import lru_cache
from typing import NamedTuple

from fastenough.tasks.maze.map import beside, maze_of


class Person(NamedTuple):
    """One person. `picks` is the length in ticks of the pick at each stop: HIDDEN from every fair player."""
    enter_tick: int
    enter_door: tuple
    stops: tuple
    picks: tuple
    exit_door: tuple


def way(maze, a, b, order):
    """The cells of a person's shortest walk from a to b over the aisles only, without a itself."""
    cells, cell = [], a
    while cell != b:
        here = dict(beside(cell))
        cell = next(here[d] for d in order if maze.roll.get(here[d], {}).get(b) == maze.roll[cell][b] - 1)
        cells.append(cell)
    return cells


def timeline(maze, person, person_ticks, order):
    """(cells, begins): cells[t] is the person's cell at tick t, None before they come in, and the list ends when
    they are gone. begins[n] is the tick at which the pick at stop n begins."""
    cells, begins, cell = [None] * person.enter_tick, [], person.enter_door
    for stop, pick in zip(person.stops, person.picks):
        for nxt in way(maze, cell, stop, order):
            cells += [cell] * person_ticks
            cell = nxt
        begins.append(len(cells))
        cells += [cell] * pick
    for nxt in way(maze, cell, person.exit_door, order):
        cells += [cell] * person_ticks
        cell = nxt
    return cells + [cell] * person_ticks, begins


class Crowd:
    """Where every person of a room is at every tick of a run, worked out once.
        walks[i]   (cells, begins) of person i as `timeline` gives them, cells cut or filled to ticks 0..run_ticks+1
        at[t]      the set of cells with a person on them at tick t
        into[c]    the ticks, sorted, at which a person steps into cell c (coming in by a door counts as a step)
    """

    def __init__(self, rows, people, person_ticks, order, run_ticks):
        maze, size = maze_of(rows), run_ticks + 2
        self.walks, self.into = [], {}
        for person in people:
            cells, begins = timeline(maze, person, person_ticks, order)
            cells = (cells + [None] * size)[:size]
            self.walks.append((cells, begins))
            for t, cell in enumerate(cells):
                if cell is not None and (t == 0 or cells[t - 1] != cell):
                    self.into.setdefault(cell, []).append(t)
        for ticks in self.into.values():
            ticks.sort()
        self.at = [frozenset(cells[t] for cells, _ in self.walks) - {None} for t in range(size)]

    def stepped_into(self, cell, after, upto):
        """How many times a person steps into `cell` on a tick later than `after` and not later than `upto`."""
        ticks = self.into.get(cell)
        return bisect_right(ticks, upto) - bisect_right(ticks, after) if ticks else 0


@lru_cache(maxsize=None)
def places(rows):
    """(ring corners, staff doors, ring cells) of a drawing, by the rules at the top of this file."""
    maze = maze_of(rows)
    fronts = set(maze.front.values())
    inner = [c for c in maze.aisles if c not in fronts]
    xs, ys = [c[0] for c in inner], [c[1] for c in inner]
    box = [(min(xs), min(ys)), (max(xs), min(ys)), (max(xs), max(ys)), (min(xs), max(ys))]
    column = sorted(c for c in maze.aisles if c[0] == max(xs))
    ring = set(maze.aisles)
    while True:  # cut away every dead end, until none is left
        ends = [c for c in ring if sum(n in ring for _, n in beside(c)) <= 1]
        if not ends:
            break
        ring -= set(ends)
    return tuple(c for c in box if c in inner), (column[0], column[-1]), tuple(sorted(ring))
