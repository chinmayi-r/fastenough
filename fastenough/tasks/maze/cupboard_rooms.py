"""The rooms of the hidden cupboards: the paper's example room and a generator over the maze task's five layouts.

Moved here from fastenough/design/cupboard_rooms.py on Dec 18, 2026 (the 3D room must make its rooms itself, and
tasks may not import design); the additions are the dataclass `Room`, the fields of the grid version's room, and
`as_maze`. fastenough/design/cupboard_rooms.py still gives every name and hands back the grid version's own Room.

The rules are in fastenough/design/cupboard_grid.py (grid version) and cupboard.py here (3D room). The layouts, their legend and the checks a layout must pass are the maze
task's (maze_rooms.py, maze_map.py). A cupboard stands on a shelf place of a layout (the `o` cells: bay ends and
a few places inside deep bays).

ZONES. In the example room the three zones are the paper's own, drawn by hand: top A, G, B; right C, H; bottom
D, E, F. For generated rooms the paper gives no rule, so one is fixed here (`zone_of`): a cupboard's zone is the
straight aisle its bay opens onto, named "row y" or "column x". That is the plot's "another shift worked some
aisles". On the example's layout this rule gives FOUR zones and not the paper's three: row 1 (A, G, B), column 10
(C, H), row 7 (E, F) and column 2 (D alone; the paper put D with the bottom). Generated rooms have 3 to 5 zones,
and a zone can hold a single cupboard, which then tells nothing about any other.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from fastenough.tasks.maze import rooms as maze_rooms
from fastenough.tasks.maze.map import maze_of

CLOCKS = {"cart": 500, "short_run": 300}  # the clock under the idea -> the ticks a run lasts (as cupboard_grid.py)
CHANCES = (0.5, 0.2, 0.9)  # a zone was worked; a cupboard is full in a worked zone; full in a zone not worked
RULES = ("follower_ticks", "robot_ticks", "open_ticks", "pick_ticks", "tie", "first", "contact", "robot_tie",
         "follower_offset")


@dataclass(frozen=True)
class Room:
    """One room, with the fields of the grid version's Room (fastenough/design/cupboard_grid.py, which documents
    every setting). `cupboards` maps a cupboard's number k to (cell, listed value, zone). `full` is HIDDEN from
    players: k -> True if the listed item is really inside. `rows` is the drawing."""
    rows: tuple
    cupboards: dict
    full: dict
    robot: tuple
    follower: tuple = None  # the cart's start cell; None under clock="short_run"
    clock: str = "cart"
    bag: int = 3
    follower_ticks: int = 5
    robot_ticks: int = 4
    open_ticks: int = 10
    pick_ticks: int = 10
    run_ticks: int = 500
    chances: tuple = CHANCES
    tie: str = "random"
    first: str = "follower"
    contact: str = "ends"
    robot_tie: str = "NESW"
    follower_offset: int = 0
    seed: object = 0

    def __post_init__(self):
        if self.clock not in CLOCKS or (self.clock == "cart") != (self.follower is not None):
            raise ValueError('clock is "cart" (with a follower cell) or "short_run" (with follower=None)')
        if sorted(self.cupboards) != list(range(len(self.cupboards))) or sorted(self.full) != sorted(self.cupboards):
            raise ValueError("cupboards are numbered 0, 1, 2, ... and `full` has one entry for each")
        as_maze(self)  # the maze room's checks of tie, first, contact and robot_tie

    @property
    def maze(self):
        return maze_of(self.rows)


NEVER = 10 ** 9  # the "ticks for one cell" of a cart that is not there: it never steps (as cupboard_grid.py)


def as_maze(room: Room, bag: int = 99) -> maze_rooms.Room:
    """This room as a room of the maze task: the cupboards are its items, all there from the start. Its bag never
    fills (99), so a full bag does not stop an opening; the hidden room's own bag rule is in cupboard.py."""
    items = {k: (cell, value, 0) for k, (cell, value, _) in room.cupboards.items()}
    every = room.follower_ticks if room.follower is not None else NEVER
    return maze_rooms.Room(room.rows, items, room.robot, room.follower, bag, every, room.robot_ticks, room.pick_ticks,
                           room.run_ticks, room.tie, room.first, room.contact, room.robot_tie, room.follower_offset, room.seed)

EXAMPLE_ZONES = {"top": (0, 6, 1), "right": (2, 7), "bottom": (3, 4, 5)}  # cupboards 0 to 7 are the paper's A to H
EXAMPLE_EMPTY = (0, 6, 4)  # the paper's draw: A, G and E are really empty; B 1, C 3, H 2, D 1, F 1 are there: 8


def example_room(clock="cart", follower_ticks=5, **settings):
    """The paper's example room (doc_ideas_B.md, idea 12, parts 1 and 3) with the paper's draw.
    Listed values: A 2, B 1, C 3, D 1, E 2, F 1, G 1, H 2. The robot starts at (0, 4). The paper's own play is
    clock="short_run". Under clock="cart" the cart starts at (10, 4), where the maze task's example has it; the
    paper has no cart, so that start cell is this file's choice."""
    base = maze_rooms.example_room()
    zone = {k: name for name, numbers in EXAMPLE_ZONES.items() for k in numbers}
    cupboards = {k: (cell, value, zone[k]) for k, (cell, value, _) in base.items.items()}
    full = {k: k not in EXAMPLE_EMPTY for k in cupboards}
    settings.setdefault("seed", "example")
    return Room(base.rows, cupboards, full, base.robot, base.follower if clock == "cart" else None, clock,
                follower_ticks=follower_ticks, run_ticks=CLOCKS[clock], **settings)


def zone_of(rows, cell):
    """The zone of a cupboard on `cell` in a generated room: the straight aisle its bay opens onto. Walk out of
    the bay to the junction where it opens. If the bay leaves that junction to the north or south, the aisle is
    the junction's row, "row y"; if to the east or west, its column, "column x". Cupboards in one bay share a zone."""
    maze = maze_of(tuple(rows))
    mouths = maze.near.get(cell, [])
    if len(mouths) != 1 or mouths[0] not in maze.junctions:
        raise ValueError(f"the cell {cell} is not in a dead-end bay, so it has no zone")
    mouth = mouths[0]
    first = maze.way(mouth, cell)[0]  # the first cell of the bay
    return f"row {mouth[1]}" if first[0] == mouth[0] else f"column {mouth[0]}"


def draw_fill(rng, cupboards, chances=CHANCES):
    """What the night left, drawn from `rng`: ({zone: True if it was worked}, {k: True if cupboard k is full}).
    Zones are drawn first, in the order of their names, then the cupboards in the order of their numbers.
    A room drawn empty is drawn again, from the same stream, until something is there."""
    zones = sorted({zone for _, _, zone in cupboards.values()})
    while True:
        worked = {zone: rng.random() < chances[0] for zone in zones}
        full = {k: rng.random() < (chances[1] if worked[cupboards[k][2]] else chances[2]) for k in sorted(cupboards)}
        if any(full.values()):
            return worked, full


def make_room(room_number, clock="cart", layout=None, bag=3, follower_ticks=5, open_ticks=10, pick_ticks=10,
              chances=CHANCES, **settings):
    """Room number `room_number`: the same number and arguments always give the same room.

    WHICH NUMBERS ARE FOR WHAT (the same numbering as the maze task, the coordinator's of Dec 8, 2026):
        0 to 2        seen during building, with every player. So was the example room. Smoke trials only; never
                      part of a result.
        100 to 149    the fifty measured rooms, ten of each maze. Not played by anyone before the measured run.
        150 to 199    KEPT BACK. They must not be played until the owner says so. cupboard_report.py refuses them.
    A room is a pure function of its number, so nothing here can stop a program from making it: the numbers are a
    rule for the people and programs that run trials, not a lock. A way to cheat that follows from this and that
    no code here can stop: the map and the list at tick 0 name the room number, and the number gives what the
    cupboards hold. No player in this folder does that.

    Where each draw comes from, so that none is silent:
        the maze, the 8 cupboard cells, their listed values, the robot's and the cart's start cells
                      maze_rooms.make_room(room_number, called=0): the stream random.Random(room_number). So
                      cupboard room n stands in the shelves and start cells of maze room n, with every item there
                      from the start. Listed values: 3, 2, 2, 2, 1, 1, 1, 1 shuffled, 13 in all.
        what the cupboards hold
                      a stream of its own, random.Random("cupboard fill <room_number>"), by `draw_fill`.
        the cart's ties under tie="random"
                      the maze task's stream, "maze ties <room_number>".
    clock, bag, follower_ticks, open_ticks, pick_ticks and the settings change none of these draws, so one number
    is the same room under both clocks: clock="short_run" only takes the cart out and ends the run at tick 300.
    A change of `chances` changes what the cupboards hold.

    layout       one of maze_rooms.NAMES; None: layout number room_number modulo 5
    settings     tie, first, contact, robot_tie, follower_offset (see maze_grid.py)
    Zones: by `zone_of`, the straight aisle a cupboard's bay opens onto.
    """
    base = maze_rooms.make_room(room_number, layout, bag, 0, follower_ticks, 1, clock == "cart", **settings)
    cupboards = {k: (cell, value, zone_of(base.rows, cell)) for k, (cell, value, _) in base.items.items()}
    _, full = draw_fill(random.Random(f"cupboard fill {room_number}"), cupboards, chances)
    return Room(base.rows, cupboards, full, base.robot, base.follower, clock, bag, follower_ticks, base.robot_ticks,
                open_ticks, pick_ticks, CLOCKS[clock], chances, seed=room_number, **settings)
