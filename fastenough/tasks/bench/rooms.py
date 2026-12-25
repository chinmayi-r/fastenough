"""The rooms of the bench task (idea 6): what a room is made of, the paper design's room, and rooms from a number.

The rules that play a room are in bench_grid.py. Its top docstring lists every setting; they are the fields of Room.

What make_room draws, in this order, from the stream "bench room <number>". The layout (walls, start, flask columns
and values, plain items) depends on the number, n_flasks, n_plain and size only. The shown ranges depend also on
range_widths and on `end`: a range is cut at tick end - 100, and the hidden moments are drawn inside the shown
ranges one after another, so a cut range can change every moment after it (room 0 with end=400: flask 1 shows
(203, 300), not (203, 336), and four of the five moments differ). No other setting of Room changes a room.
  1. one or two inner walls (2 to 4 cells long, lying along a row, never in the row under the bench), and the
     robot's start cell on the strip; drawn again together until every floor cell can be reached from the start
  2. whether the room is "close" (an even chance): close = at least two flasks on neighbouring bench cells, so both
     can tip within one cell of the robot; not close = no two flasks on neighbouring cells
  3. the flask columns (drawn again until they fit 2; an error if 1000 draws do not), then each flask's value
     (2 to 5), where its range starts (tick 50 to 260) and how wide it is (evenly between the two range_widths).
     In a close room the right flask of the first neighbouring pair gets a range that starts inside the first half
     of the left one's, so they overlap.
  4. the plain items: free floor cells off the strip, each worth 1 or 2
The hidden wobble starts come from a second stream, "bench hidden <number> draw <draw>": each evenly inside its range.
pair_overlap (not the default) then draws the starts of the first neighbouring pair again, from a third stream: see
`together`. Which room numbers have been seen, and which are kept back, is in make_room's own text.
"""

from __future__ import annotations

import dataclasses
import random
from collections import deque
from functools import cached_property, lru_cache
from typing import NamedTuple

FLASK, PLAIN = "flask", "plain"
THERE, BAG, RUINED, SAVED, GONE, WASTED = "there", "bag", "ruined", "saved", "gone", "wasted"  # where an item is
NEIGHBOURS = ((0, -1), (1, 0), (0, 1), (-1, 0))  # up, right, down, left
SETTINGS = ("take_early", "wobble", "grab", "reach", "bag", "step", "pick", "end", "cut_walk", "auto_grab")


class Item(NamedTuple):
    kind: str  # FLASK or PLAIN
    cell: tuple  # a flask: its cell on the bench (row 0). A plain item: the floor cell it lies on
    value: int
    lo: int | None = None  # a flask: the shown range of the tick its wobble starts, both ends possible
    hi: int | None = None


@dataclasses.dataclass(frozen=True)
class Room:
    floor: frozenset  # the cells the robot can stand on
    strip: tuple  # the safe strip, top to bottom
    start: tuple
    items: tuple
    hidden: tuple  # for each item the tick its wobble starts (None: a plain item). NO PLAYER MAY READ THIS.
    size: tuple = (14, 8)
    name: str = "example"
    take_early: bool = False
    wobble: int = 10
    grab: int = 5
    reach: int = 0
    bag: int = 3
    step: int = 4
    pick: int = 10
    end: int = 500
    cut_walk: bool = False
    auto_grab: bool = True

    @cached_property
    def stands(self) -> tuple:
        """For each item the cells it can be taken from: a plain item its own cell, a flask the cell under it first."""
        side = [d for r in range(self.reach + 1) for d in ((0,) if r == 0 else (-r, r))]
        under = lambda it: tuple(c for c in ((it.cell[0] + d, 1) for d in side) if c in self.floor)
        return tuple((it.cell,) if it.kind == PLAIN else under(it) for it in self.items)

    @cached_property
    def total(self) -> int:
        return sum(it.value for it in self.items)

    def side_cells(self) -> int:
        """How far to the side a robot asked at the instant of a wobble can still catch: the paper's "reach, one cell"."""
        return (self.wobble - self.grab) // self.step + self.reach


@lru_cache(maxsize=None)
def ways(floor: frozenset, cell: tuple) -> dict:
    """Steps from `cell` to every floor cell that can be reached from it."""
    steps, queue = {cell: 0}, deque([cell])
    while queue:
        x, y = queue.popleft()
        for dx, dy in NEIGHBOURS:
            nxt = (x + dx, y + dy)
            if nxt in floor and nxt not in steps:
                steps[nxt] = steps[(x, y)] + 1
                queue.append(nxt)
    return steps


def nearest(floor: frozenset, cell: tuple, goals) -> tuple:
    """(steps, goal) of the goal nearest to `cell`; the one listed first on a tie."""
    steps = ways(floor, cell)
    return min(((steps[g], g) for g in goals), key=lambda sg: sg[0])


def path(floor: frozenset, cell: tuple, goal: tuple) -> list:
    """The cells walked from `cell` to `goal`, one by one, without `cell` itself."""
    left, out = ways(floor, goal), []
    while cell != goal:
        cell = next(n for n in ((cell[0] + dx, cell[1] + dy) for dx, dy in NEIGHBOURS) if left.get(n, 1e9) < left[cell])
        out.append(cell)
    return out


def moments(items, seed: str) -> tuple:
    """The hidden wobble starts, each drawn evenly inside its shown range, from a stream of their own."""
    rng = random.Random(seed)
    return tuple(rng.randint(it.lo, it.hi) if it.kind == FLASK else None for it in items)


EXAMPLE = ("# # # a # b c # # # d # e #", "S . . . . . . . . . . . . #", "S . . . . . . . . . . . . #",
           "S . . . # # # # . . . . . #", "R . . p . . . . . . q . . #", "S . . . . . . . s . . . . #",
           "S . m . . . . . . . . . n #", "# # # # # # # # # # # # # #")
EXAMPLE_FLASKS = (("a", 2, 50, 130), ("b", 3, 120, 220), ("c", 5, 140, 240), ("d", 2, 200, 320), ("e", 4, 260, 400))
EXAMPLE_PLAIN = (("p", 2), ("q", 1), ("s", 2), ("m", 1), ("n", 2))
EXAMPLE_HIDDEN = (99, 217, 193, 205, 326)  # the draw the paper design plays by hand (its section 5)


def example_room(draw: int | None = None, **settings) -> Room:
    """The 14 by 8 room of the paper design. Items 0 to 4 are flasks a to e, 5 to 9 the plain items p, q, s, m, n.
    draw None: the hidden moments of the paper's hand draw. draw n: drawn again from the stream "example draw n"."""
    rows = [row.split() for row in EXAMPLE]
    spot = {c: (x, y) for y, row in enumerate(rows) for x, c in enumerate(row)}
    floor = frozenset((x, y) for y, row in enumerate(rows) for x, c in enumerate(row) if y > 0 and c != "#")
    strip = tuple(sorted((c for c in floor if c[0] == 0), key=lambda c: c[1]))
    items = tuple(Item(FLASK, spot[c], v, lo, hi) for c, v, lo, hi in EXAMPLE_FLASKS)
    items += tuple(Item(PLAIN, spot[c], v) for c, v in EXAMPLE_PLAIN)
    hidden = EXAMPLE_HIDDEN + (None,) * 5 if draw is None else moments(items, f"bench hidden example draw {draw}")
    return Room(floor, strip, spot["R"], items, hidden, (14, 8), "example", **settings)


def together(room: Room, pair: int, chance: float, within: int | None, seed: str) -> Room:
    """pair_overlap. With chance `chance` (stream `seed`) the wobble starts of flasks `pair` and `pair + 1`, which
    stand on neighbouring cells, are drawn again: the left one evenly in the part of its shown range that the right
    one's range shares, the right one evenly at most `within` ticks from it, inside its own range. within None: the
    most ticks apart at which both can NOT be caught, 2 * grab + step - wobble - 1 (3 with today's settings)."""
    within = 2 * room.grab + room.step - room.wobble - 1 if within is None else within
    left, right = room.items[pair], room.items[pair + 1]
    lo, hi = max(left.lo, right.lo), min(left.hi, right.hi)
    if within < 0 or lo > hi:
        raise ValueError(f"{room.name}: no pair of starts {within} ticks apart fits the ranges {left[3:]} and {right[3:]}")
    rng = random.Random(seed)
    if rng.random() >= chance:
        return room
    first = rng.randint(lo, hi)
    second = rng.randint(max(right.lo, first - within), min(right.hi, first + within))
    return dataclasses.replace(room, hidden=room.hidden[:pair] + (first, second) + room.hidden[pair + 2:])


def forced_pairs(room: Room) -> list:
    """The pairs of flasks on neighbouring bench cells of which only one can be caught, as (left item, right item):
    their wobbles start fewer than 2 * grab + step - wobble ticks apart (4 today: a grab, one step and a grab must end
    inside the second wobble). Counted for reach 0. It reads the hidden moments: for counting rooms, never for a player."""
    gap = 2 * room.grab + room.step - room.wobble
    flasks = sorted((it.cell[0], k) for k, it in enumerate(room.items) if it.kind == FLASK)
    return [(a, b) for (xa, a), (xb, b) in zip(flasks, flasks[1:])
            if xb - xa == 1 and abs(room.hidden[b] - room.hidden[a]) < gap]


def make_room(room_number: int, n_flasks: int = 5, n_plain: int = 5, size: tuple = (14, 8), range_widths: tuple = (80, 140),
              draw: int = 0, pair_overlap: float | None = None, pair_within: int | None = None, **settings) -> Room:
    """Room `room_number`: flasks along the bench (items 0 to n_flasks - 1, left to right), then the plain items.
    The same number gives the same room; `draw` draws only the hidden moments again. See the top of this file.

    pair_overlap None: today's rooms. A chance p from 0 to 1: in a room with two flasks on neighbouring cells, with
    chance p the true starts of the first such pair are drawn again at most pair_within ticks apart (see `together`;
    stream "bench pair <number> draw <draw>"), so that both cannot be caught and one must be chosen. Layout, values
    and shown ranges stay as today. A room forced at a smaller p is forced, with the same moments, at a larger p.

    WHICH NUMBERS TO USE. Rooms 0 to 2 and the example room have been seen with over 30 settings of the players: use
    them for smoke trials only, never in a result. Measured rooms are to be numbers 100 to 149. Numbers 150 to 199
    are kept back, not to be played until the owner says so. (This split is the coordinator's choice of Dec 8, 2026, and is
    still to be confirmed.)

    WHAT A TEST COUNTS FROM HIDDEN MOMENTS. test_bench_switches.py builds rooms 0 to 99, never plays them, and counts
    with forced_pairs (which reads the hidden moments) how many have a neighbouring pair that forces a choice, at
    pair_overlap None, 0.5 and 1.0. It keeps those three totals and the number of rooms with a neighbouring pair,
    nothing else. Until the second review of Dec 8, 2026 it built rooms 0 to 199, so the measured and the kept-back
    rooms were built too and went into its totals (9, 53, 104). It no longer builds any room from 100 up."""
    rng, (w, h) = random.Random(f"bench room {room_number}"), size
    if not 1 <= n_flasks <= w - 2:
        raise ValueError(f"{n_flasks} flasks do not fit a bench of {w - 2} cells")
    strip = tuple((0, y) for y in range(1, h - 1))
    while True:  # 1. inner walls and the start, until every floor cell can be reached
        walls = set()
        for _ in range(rng.randint(1, 2)):
            n, y = rng.randint(2, 4), rng.randint(2, h - 3)
            x = rng.randint(2, w - 2 - n)
            walls |= {(x + i, y) for i in range(n)}
        floor = frozenset((x, y) for x in range(w - 1) for y in range(1, h - 1)) - walls
        start = strip[rng.randrange(len(strip))]
        if len(ways(floor, start)) == len(floor):
            break
    close = rng.random() < 0.5  # 2.
    for _ in range(1000):  # 3. columns that fit: a close room has a neighbouring pair, any other room has none
        columns = sorted(rng.sample(range(1, w - 1), n_flasks))
        gaps = [b - a for a, b in zip(columns, columns[1:])]
        if not gaps or (min(gaps) == 1) == close:
            break
    else:
        raise ValueError(f"room {room_number}: no {n_flasks} flask columns found that are {'' if close else 'not '}close "
                         f"on a bench of {w - 2} cells (1000 draws)")
    latest, flasks = settings.get("end", 500) - 100, []
    for x in columns:
        value, lo, share = rng.randint(2, 5), rng.randint(50, 260), rng.random()
        flasks.append([x, value, lo, round(range_widths[0] + share * (range_widths[1] - range_widths[0]))])
    pair = next((i for i, gap in enumerate(gaps) if gap == 1), None)
    late = rng.random()  # drawn in every room, so that close and other rooms use the stream alike
    if pair is not None:
        flasks[pair + 1][2] = flasks[pair][2] + round(late * flasks[pair][3] / 2)
    items = tuple(Item(FLASK, (x, 0), value, lo, max(lo, min(lo + width, latest))) for x, value, lo, width in flasks)
    cells = rng.sample(sorted(floor - set(strip)), n_plain)  # 4.
    items += tuple(Item(PLAIN, cell, rng.randint(1, 2)) for cell in cells)
    hidden = moments(items, f"bench hidden {room_number} draw {draw}")
    room = Room(floor, strip, start, items, hidden, size, f"room {room_number}", **settings)
    if pair_overlap is None:
        return room
    if not 0 <= pair_overlap <= 1 or room.reach:
        raise ValueError(f"pair_overlap {pair_overlap!r}, reach {room.reach}: it is a chance, worked out for reach 0 only")
    if pair is None:  # no two flasks on neighbouring cells: nothing to draw again
        return room
    return together(room, pair, pair_overlap, pair_within, f"bench pair {room_number} draw {draw}")


def connected(room: Room) -> bool:
    """Every floor cell, so every item, standing cell and strip cell, can be reached from the start."""
    return len(ways(room.floor, room.start)) == len(room.floor)
