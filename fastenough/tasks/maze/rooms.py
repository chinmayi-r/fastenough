"""The rooms of the follower in the maze: the design's example room and a generator over five maze layouts.

Legend of a drawing (map.py):  # shelf   . aisle   o aisle cell with a shelf place   S safe strip.
Every layout is rings of aisles one cell wide with dead-end bays 1 to 4 cells deep and two doors. `make_room`
checks this with map.facts before it makes a room, and refuses a drawing that fails.

    one_ring      the maze of the design's example room: 1 ring, doors 6 steps apart on the strip
    two_rings     2 rings that share the middle aisle; the doors are 10 steps apart, at the two ends of the strip
    close_doors   1 ring, both doors in the middle of the strip, 2 steps apart
    three_rings   3 rings side by side, shallow bays
    deep_bays     1 large ring, bays up to 4 deep on both sides, doors 4 steps apart and not at the strip's ends

Moved here unchanged from fastenough/design/maze_rooms.py on Dec 18, 2026 (the 3D room must make its rooms itself,
and tasks may not import design: fastenough/test_layers.py). The one addition is the dataclass `Room` below: the
fields of the grid version's room (fastenough/design/maze_grid.py, class Room), copied so that a room can be made
here. fastenough/design/maze_rooms.py still gives every name and hands back the grid version's own Room.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from fastenough.tasks.maze.map import facts, maze_of

RULES = ("follower_ticks", "robot_ticks", "pick_ticks", "tie", "first", "contact", "robot_tie", "follower_offset")


@dataclass(frozen=True)
class Room:
    """One room, with the fields of the grid version's Room (fastenough/design/maze_grid.py, which documents every
    setting). `items` maps an item's number k to (cell, value, tick it is called); tick 0: there from the start.
    `rows` is the drawing (map.py). `seed` names the stream that settles ties under tie="random"."""
    rows: tuple
    items: dict
    robot: tuple
    follower: tuple
    bag: int = 3
    follower_ticks: int = 6
    robot_ticks: int = 4
    pick_ticks: int = 10
    run_ticks: int = 500
    tie: str = "random"
    first: str = "follower"
    contact: str = "ends"
    robot_tie: str = "NESW"
    follower_offset: int = 0
    seed: object = 0

    def __post_init__(self):
        letters = lambda order: sorted(order) == sorted("NESW")
        if not ((self.tie == "random" or letters(self.tie)) and letters(self.robot_tie)
                and self.first in ("follower", "robot") and self.contact in ("ends", "blocks")):
            raise ValueError("a setting has a value that is not listed at the top of maze_grid.py")

    @property
    def maze(self):
        return maze_of(self.rows)


LAYOUTS = {
    "one_ring": ("############",
                 "S..........#",
                 "S#.#.#o#o#.#",
                 "S#.#o#####.#",
                 "S#.o##o.o..#",
                 "S#.##o####.#",
                 "S#.##.#o##.#",
                 "S..........#",
                 "############"),
    "two_rings": ("#############",
                  "S...........#",
                  "S#.#.#o####.#",
                  "S#.#.####o..#",
                  "S#.#o##o###.#",
                  "S#.####.###.#",
                  "S#..........#",
                  "S#.######.#.#",
                  "S#.o#o###o#.#",
                  "S#.##.####o.#",
                  "S#.##.##o##.#",
                  "S...........#",
                  "#############"),
    "close_doors": ("#############",
                    "S#..........#",
                    "S#.#.#o#o##.#",
                    "S..#o######.#",
                    "S#.#.#o#o.o.#",
                    "S..#o#.####.#",
                    "S#.###o##o#.#",
                    "S#..........#",
                    "#############"),
    "three_rings": ("###############",
                    "S.............#",
                    "S#.#o#.#o#.##.#",
                    "S#.#.#.###.o#.#",
                    "S#.#o#.oo#.##.#",
                    "S#.###.###.#o.#",
                    "S#.#o#.#o#.##.#",
                    "S.............#",
                    "###############"),
    "deep_bays": ("##############",
                  "S............#",
                  "S#.#.#.#.#.#.#",
                  "S#.#o#o#.#o#.#",
                  "S#.#.###o###.#",
                  "S..#o#o#####.#",
                  "S#.###.#o.o..#",
                  "S#.#o#o#####.#",
                  "S#.#.#.##o##.#",
                  "S#...........#",
                  "##############"),
}
NAMES = list(LAYOUTS)
VALUES = [3, 2, 2, 2, 1, 1, 1, 1]  # the eight values of the design's example room: 13 in all


def example_room(**settings):
    """Exactly the 12 by 9 example room of the design, part 5. Items 0 to 7 are the design's A to H.
    Values: A 2, B 1, C 3, D 1, E 2, F 1, G 1, H 2. There at the start: A, C, F, H. Called: B at tick 50, D at 100,
    E at 150, G at 200. The robot starts at (0, 4) on the strip, the follower at (10, 4). The bag holds 3."""
    items = {0: ((4, 3), 2, 0), 1: ((8, 2), 1, 50), 2: ((6, 4), 3, 0), 3: ((3, 4), 1, 100),
             4: ((5, 5), 2, 150), 5: ((7, 6), 1, 0), 6: ((6, 2), 1, 200), 7: ((8, 4), 2, 0)}
    settings.setdefault("seed", "example")
    return Room(LAYOUTS["one_ring"], items, (0, 4), (10, 4), **settings)


def check(rows):
    """Raise ValueError unless the drawing is a maze this task can use. Returns its facts."""
    seen = facts(rows)
    wrong = [name for name, bad in (("not rectangular", not seen["rectangular"]), ("not connected", not seen["connected"]),
                                    ("an aisle is wider than one cell", not seen["one_cell_wide"]),
                                    ("no ring", seen["rings"] < 1), ("not two doors", len(seen["doors"]) != 2),
                                    ("a bay deeper than 4", any(depth > 4 for depth in seen["bays"])),
                                    ("fewer than 8 shelf places", seen["shelves"] < 8)) if bad]
    if wrong:
        raise ValueError("the drawing cannot be used: " + ", ".join(wrong))
    return seen


def make_room(room_number, layout=None, bag=3, called=4, follower_ticks=6, time_scale=1, follower=True, **settings):
    """Room number `room_number`: the same number and arguments always give the same room. Every choice by chance
    comes from random.Random(room_number), drawn in one fixed order, so a change of bag, called, follower_ticks,
    time_scale or a setting leaves the shelves, values, start cells and the order of the calls as they were.

    WHICH NUMBERS ARE FOR WHAT. This numbering is the coordinator's choice of Dec 8, 2026, to be confirmed:
        0 to 2        seen during building, by the builder, the reviewer and the fixer, with every player. So was
                      the example room. Smoke trials only; never part of a result.
        100 to 149    the fifty measured rooms, ten of each maze. Not played by anyone before the measured run.
        150 to 199    kept back. They must not be played until the owner says so.
    A room is a pure function of its number, so nothing in the code can stop a player from making it: the numbers
    above are a rule for the people and programs that run trials, not a lock.

    layout       one of NAMES; None: layout number room_number modulo 5, so 50 rooms are 10 of each maze
    called       how many of the 8 items are called during the run (0, 4 or 6: none, half, three quarters). Call n
                 comes at tick 50 n, moved by up to 10 ticks either way: "about every 5 seconds from second 5"
    time_scale   a whole number that multiplies every duration of the room: robot step, follower step, pick, run,
                 call ticks and follower_offset. This is the attack's time dial. The game is then the same cell
                 for cell: the same commands, with every wait multiplied too, lead through the same cells at
                 time_scale times the ticks, under tie="random" as well (the tie draws are counted by the
                 follower's steps). What does NOT grow with it: the waits the players give (10, 4 and 2 ticks) and
                 a thinker's think_ticks. So a player may choose otherwise at another time_scale.
    follower     False: no follower in the room, as a control
    settings     tie, first, contact, robot_tie, follower_offset (see maze_grid.py)

    Items lie on 8 of the layout's shelf places (bay ends and a few places inside deep bays), with the 8 values of
    the example room shuffled over them. The robot starts on a strip cell, the follower on one of the 3 junctions
    farthest from the doors.
    """
    rng = random.Random(room_number)
    name = NAMES[room_number % len(NAMES)] if layout is None else layout
    rows = LAYOUTS[name]
    check(rows)
    maze = maze_of(rows)
    cells = rng.sample(maze.shelves, len(VALUES))
    values = VALUES[:]
    rng.shuffle(values)
    robot = rng.choice(maze.strip)
    to_doors = lambda cell: min(maze.roll[cell][maze.front[door]] for door in maze.doors)
    cart = rng.choice(sorted(maze.junctions, key=to_doors, reverse=True)[:3])
    order = rng.sample(range(len(VALUES)), len(VALUES))  # the first `called` of these are the called items
    shift = [rng.randrange(-10, 11) for _ in VALUES]
    ticks = {k: (50 * (n + 1) + shift[n]) * time_scale for n, k in enumerate(order[:called])}
    items = {k: (cells[k], values[k], ticks.get(k, 0)) for k in range(len(VALUES))}
    if "follower_offset" in settings:
        settings["follower_offset"] *= time_scale
    return Room(rows, items, robot, cart if follower else None, bag, follower_ticks * time_scale, 4 * time_scale,
                10 * time_scale, 500 * time_scale, seed=room_number, **settings)
