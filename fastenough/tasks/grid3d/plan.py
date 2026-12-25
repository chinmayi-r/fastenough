"""A floor plan: a board of squares laid on the 3D room's floor, in metres. No rule of any task is in this file.

The four grid-only tasks (maze, falling object, people walking, hidden room) are drawn on squares, and no file says
how large a square is or what a wall is made of. Both are the owner's to choose (llm_notes/GRID_TASKS_IN_3D.md, section
11), so both are arguments here and neither has a default. A Plan answers what every choice needs answered: where
the centre of a square is, which boxes the walls are, how much floor the board covers, and whether the robot's
base fits on every square it is meant to stand on and on every straight step between two of them.

A cell is (column, row). Rows are counted from the top, as in the tasks' drawings. In the room y grows upward, so
row 0 has the largest y. `origin` is the centre of cell (0, 0), in metres.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

BASE_HALF = (0.255, 0.275)  # half the base along x and along y: 0.51 m by 0.55 m, measured in the simulator, Dec 18 2026


@dataclass(frozen=True)
class Plan:
    walk: frozenset  # the squares the base's centre may stand on
    walls: frozenset  # the squares that are wall
    square: float  # metres from one square's centre to the next
    wall: float | None = None  # how thick a wall is, in metres, on the middle line of its square. None: it fills the square
    origin: tuple = (0.0, 0.0)

    def centre(self, cell) -> tuple:
        return (self.origin[0] + cell[0] * self.square, self.origin[1] - cell[1] * self.square)

    def cell_of(self, x: float, y: float) -> tuple:
        """The cell whose square holds the point (x, y). It need not be a cell of the plan."""
        return (math.floor((x - self.origin[0]) / self.square + 0.5), math.floor((self.origin[1] - y) / self.square + 0.5))

    def _runs(self, along: int) -> list:
        """Every unbroken line of wall cells along a row (along=0) or a column (along=1), as (first cell, last cell)."""
        ahead = lambda c, n=1: (c[0] + n, c[1]) if along == 0 else (c[0], c[1] + n)
        runs = []
        for first in sorted(c for c in self.walls if ahead(c, -1) not in self.walls):
            last = first
            while ahead(last) in self.walls:
                last = ahead(last)
            runs.append((first, last))
        return runs

    def boxes(self) -> list:
        """The walls as boxes (x0, x1, y0, y1) in metres: one for every line of wall cells along a row. A thin wall
        also gets one for every line of two or more along a column, so that walls on neighbouring rows join up."""
        t = self.square if self.wall is None else self.wall
        runs = self._runs(0) + ([r for r in self._runs(1) if r[0] != r[1]] if t < self.square else [])
        out = []
        for first, last in runs:
            (xa, ya), (xb, yb) = self.centre(first), self.centre(last)
            out.append((min(xa, xb) - t / 2, max(xa, xb) + t / 2, min(ya, yb) - t / 2, max(ya, yb) + t / 2))
        return out

    def extent(self) -> tuple:
        """(x0, x1, y0, y1) of the floor the plan covers: every square to stand on, whole, and every wall."""
        h = self.square / 2
        boxes = [(x - h, x + h, y - h, y + h) for x, y in map(self.centre, self.walk)] + self.boxes()
        return (min(b[0] for b in boxes), max(b[1] for b in boxes), min(b[2] for b in boxes), max(b[3] for b in boxes))

    def size(self) -> tuple:
        x0, x1, y0, y1 = self.extent()
        return (x1 - x0, y1 - y0)

    def inside(self, bounds) -> bool:
        """True if the plan's whole extent lies in bounds = (x0, x1, y0, y1), such as the lab floor's."""
        x0, x1, y0, y1 = self.extent()
        return x0 >= bounds[0] - 1e-9 and x1 <= bounds[1] + 1e-9 and y0 >= bounds[2] - 1e-9 and y1 <= bounds[3] + 1e-9

    def clearance(self, half=BASE_HALF) -> float | None:
        """The least free room, in metres, between the base and a wall, with the base's centre on any square of `walk`
        or anywhere on a straight step between two neighbouring ones. Below zero: the base is that deep inside a wall.
        None: the plan has no wall. The base does not turn, so it is a box of half-sizes `half` along x and y."""
        boxes, least = self.boxes(), None
        for cell in self.walk:
            for other in (cell, (cell[0] + 1, cell[1]), (cell[0], cell[1] + 1)):
                if other in self.walk:
                    (xa, ya), (xb, yb) = self.centre(cell), self.centre(other)
                    body = (min(xa, xb) - half[0], max(xa, xb) + half[0], min(ya, yb) - half[1], max(ya, yb) + half[1])
                    for box in boxes:
                        gap = max(box[0] - body[1], body[0] - box[1], box[2] - body[3], body[2] - box[3])
                        least = gap if least is None else min(least, gap)
        return least

    def fits(self, half=BASE_HALF, margin: float = 0.0) -> bool:
        """True if the base stands and steps everywhere on `walk` with at least `margin` metres to every wall."""
        room = self.clearance(half)
        return room is None or room >= margin - 1e-9

    def ticks_a_square(self, base_step: float) -> int | None:
        """Ticks the base needs for one square at `base_step` metres a tick. None if that is not a whole number."""
        ticks = self.square / base_step
        return round(ticks) if abs(ticks - round(ticks)) < 1e-9 else None


def from_drawing(rows, square: float, walk: str = ".oS", wall: float | None = None, origin: tuple = (0.0, 0.0)) -> Plan:
    """A plan from a drawing, one string for each row: a letter of `walk` is a square to stand on, any other a wall.
    The default letters are the maze's (aisle, shelf place, strip)."""
    marks = {(x, y): ch for y, row in enumerate(rows) for x, ch in enumerate(row)}
    stand = frozenset(c for c, ch in marks.items() if ch in walk)
    return Plan(stand, frozenset(marks) - stand, square, wall, origin)


def from_floor(floor, size: tuple, square: float, wall: float | None = None, origin: tuple = (0.0, 0.0), rim: bool = True) -> Plan:
    """A plan from the squares to stand on, on a board of size (columns, rows): every other square of the board is a
    wall. rim=False leaves out the walls in the board's first and last row and column, for a room whose outer walls
    are the fence and whose bench stands further back (the falling object)."""
    stand = frozenset(floor)
    board = {(x, y) for x in range(size[0]) for y in range(size[1])}
    if not rim:
        board = {(x, y) for x, y in board if 0 < x < size[0] - 1 and 0 < y < size[1] - 1}
    return Plan(stand, frozenset(board - stand), square, wall, origin)
