"""The floor of a maze room, read from a drawing. No rule of the game is in this file; the rules are in maze_grid.py.

A drawing is a tuple of strings, one string per row. A cell is (column, row), counted from the top left corner.
    #  shelf (a wall)     .  aisle     o  aisle cell with a shelf place, where an item can lie     S  safe strip
A door is a strip cell that touches an aisle cell. A junction is an aisle cell with three or more aisle cells beside
it. A bay is a dead-end aisle. The robot walks on the strip and the aisles, the follower on the aisles only.
"""

from collections import deque
from functools import lru_cache

STEP = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}


def beside(cell):
    """The four cells next to `cell`, each with its direction: north first, then east, south, west."""
    return [(d, (cell[0] + dx, cell[1] + dy)) for d, (dx, dy) in STEP.items()]


class Maze:
    """Everything about a drawing that stays the same during a run."""

    def __init__(self, rows):
        self.rows = tuple(rows)
        mark = {(x, y): ch for y, row in enumerate(self.rows) for x, ch in enumerate(row)}
        self.aisles = sorted((c for c in mark if mark[c] in ".o"), key=lambda c: (c[1], c[0]))  # row by row
        self.strip = sorted(c for c in mark if mark[c] == "S")
        self.shelves = [c for c in self.aisles if mark[c] == "o"]
        self.on_strip, aisle = set(self.strip), set(self.aisles)
        opened = aisle | self.on_strip
        self.walk = {a: self._distances(a, opened) for a in self.aisles + self.strip}  # the robot's walking distances
        self.roll = {a: self._distances(a, aisle) for a in self.aisles}  # the follower's: it never enters the strip
        self.front = {s: c for s in self.strip for _, c in beside(s) if c in aisle}  # door -> the aisle cell in front
        self.doors = sorted(self.front)
        self.junctions = [c for c in self.aisles if sum(n in aisle for _, n in beside(c)) >= 3]
        self.nodes = self.junctions + self.doors  # the cells a "go" command may name
        self.near = {c: self._next_nodes(c, opened) for c in self.walk}
        self.nearest_doors = {}  # strip cell -> the door or doors fewest steps away along the strip
        for s in self.strip:
            least = min(self.walk[s].get(d, 999) for d in self.doors) if self.doors else 999
            self.nearest_doors[s] = [d for d in self.doors if self.walk[s].get(d) == least]
        self._ways, self._toward = {}, {}

    @staticmethod
    def _distances(start, allowed):
        """Steps from `start` to every cell that can be reached over the `allowed` cells."""
        far, queue = {start: 0}, deque([start])
        while queue:
            cell = queue.popleft()
            for _, nxt in beside(cell):
                if nxt in allowed and nxt not in far:
                    far[nxt] = far[cell] + 1
                    queue.append(nxt)
        return far

    def _next_nodes(self, start, allowed):
        """The junctions and doors that can be walked to from `start` without passing another junction or door."""
        seen, queue, found = {start}, deque([start]), []
        while queue:
            cell = queue.popleft()
            for _, nxt in beside(cell):
                if nxt in allowed and nxt not in seen:
                    seen.add(nxt)
                    if nxt in self.nodes:
                        found.append(nxt)
                    else:
                        queue.append(nxt)
        return found

    def way(self, a, b, order="NESW"):
        """The cells of a shortest walk of the robot from a to b, without a itself. Where two ways are equally
        short, the first direction in `order` is taken."""
        key = (a, b, order)
        if key not in self._ways:
            cells, cell = [], a
            while cell != b:
                here = dict(beside(cell))
                cell = next(here[d] for d in order if self.walk.get(here[d], {}).get(b) == self.walk[cell][b] - 1)
                cells.append(cell)
            self._ways[key] = cells
        return self._ways[key]

    def toward(self, cell, target):
        """The follower's possible next steps from `cell` to `target`: every aisle cell beside it that is one step
        nearer, as [(direction, cell)]. Empty when it is there already or there is no way."""
        key = (cell, target)
        if key not in self._toward:
            far = self.roll.get(cell, {}).get(target)
            nearer = lambda n: self.roll.get(n, {}).get(target) == far - 1
            self._toward[key] = [] if far is None else [(d, n) for d, n in beside(cell) if nearer(n)]
        return self._toward[key]


@lru_cache(maxsize=None)
def maze_of(rows):
    """The Maze of a drawing. Kept, so the distances of one drawing are worked out once."""
    return Maze(rows)


def facts(rows):
    """What a drawing is like, for the checks a layout must pass before rooms are made from it."""
    maze = maze_of(tuple(rows))
    aisle = set(maze.aisles)
    opened = aisle | maze.on_strip
    links = {c: [n for _, n in beside(c) if n in aisle] for c in maze.aisles}
    square = [c for c in opened if all((c[0] + dx, c[1] + dy) in opened for dx, dy in ((1, 0), (0, 1), (1, 1)))]
    bays = []
    for end in maze.aisles:
        if len(links[end]) == 1 and end not in maze.front.values():  # a dead end that is not the cell at a door
            depth, before, cell = 1, end, links[end][0]
            while len(links[cell]) == 2:  # walk out of the bay to the junction where it opens
                before, cell = cell, [n for n in links[cell] if n != before][0]
                depth += 1
            bays.append(depth)
    gap = maze.walk[maze.doors[0]].get(maze.doors[-1]) if maze.doors else None
    return {"rectangular": len({len(row) for row in rows}) == 1,
            "connected": bool(maze.aisles) and len(maze.walk[maze.aisles[0]]) == len(opened)
                         and len(maze.roll[maze.aisles[0]]) == len(aisle),
            "one_cell_wide": not square,  # no block of two by two open cells anywhere
            "rings": sum(len(v) for v in links.values()) // 2 - len(aisle) + 1,  # loops of aisles: links - cells + 1
            "bays": sorted(bays),  # the depth in cells of every dead-end bay
            "doors": list(maze.doors), "door_gap": gap,  # steps along the strip from the first door to the last
            "shelves": len(maze.shelves)}
