"""The rooms of "people walking through the room": the paper's example room and a generator over the five mazes
of the maze task (maze_rooms.LAYOUTS: the paper's example maze, called one_ring there, and four more).

The items, their values and the robot's start cell of room n are those of the maze task's room n
(maze_rooms.make_room), with all eight items on the floor from the start and no follower. So a score here can be
set beside the follower's in the same room. The people come from streams of their own, one for each person, so
the items of room n are the same for any number of people, and person i of room n keeps their doors, list and
pick lengths at any number of people.

Where the staff doors are: in every maze the aisle column farthest from the safe strip, its top cell and its
bottom cell (people_walk.places). In the paper's maze that gives the paper's doors, (10, 1) and (10, 7).
"""

from __future__ import annotations

import random

from fastenough.design import maze_rooms
from fastenough.design.maze_rooms import LAYOUTS, NAMES
from fastenough.design.people_grid import Room
from fastenough.design.people_walk import Person, places

LEVELS = (2, 4, 6, 8)  # how many people; 6 is the default
# The paper's example room, part 5. Items 0 to 7 are the paper's A to H; ticks are the paper's seconds times 10.
EXAMPLE_ITEMS = {0: ((4, 3), 2), 1: ((8, 2), 1), 2: ((6, 4), 3), 3: ((3, 4), 1),
                 4: ((5, 5), 2), 5: ((7, 6), 1), 6: ((6, 2), 1), 7: ((8, 4), 2)}
EXAMPLE_PEOPLE = (Person(0, (10, 7), ((7, 6), (5, 5), (3, 4)), (40, 30, 50), (10, 1)),  # person 1: F, E, D
                  Person(0, (10, 1), ((8, 2), (6, 4), (4, 3)), (30, 50, 40), (10, 7)),  # person 2: B, C, A
                  Person(180, (10, 1), ((6, 2), (2, 5)), (40, 40), (10, 7)),            # person 3: G, (2, 5)
                  Person(300, (10, 7), ((8, 4), (5, 5)), (50, 30), (10, 1)))            # person 4: H, E
EXAMPLE_AISLE_STOPS = ((2, 5), (10, 3), (5, 1), (6, 7))  # the paper's four stops that are not bay ends
# The conventions of the paper helper's script (calc_docB/e5.py): a tie in time is clear; of two equally short ways
# the first of east, west, south, north is taken, by the robot and by people; the built-in wait looks 0.2 s ahead;
# and its clock went in steps of 0.2 s, so pick lengths are multiples of 2 ticks.
PAPER = {"robot_tie": "EWSN", "people_tie": "EWSN", "first": "people", "tie_in_time": "clear", "look_ahead": 2,
         "pick_step": 2}


def example_room(people=EXAMPLE_PEOPLE, **settings):
    """Exactly the 12 by 9 example room of the paper, part 5, with its four people. The robot starts at (0, 4),
    the bag holds 3. people=(): the same room with nobody in it, as a control. The settings are this file's
    defaults unless given; example_room(**PAPER) is the room under the paper's own conventions."""
    return Room(LAYOUTS["one_ring"], dict(EXAMPLE_ITEMS), (0, 4), tuple(people), **settings)


def check(rows):
    """Raise ValueError unless people can be put in the drawing: four ring corners, and two staff doors that are
    ring cells and not strip doors. Returns (corners, staff doors, ring cells)."""
    maze_rooms.check(rows)
    corners, staff, ring = places(rows)
    if len(corners) != 4 or staff[0] == staff[1] or not set(staff) <= set(ring):
        raise ValueError("the drawing cannot be used: it has no four ring corners or no two staff doors")
    return corners, staff, ring


def entry_tick(rng, number, people):
    """The tick person `number` comes in (the paper, part 12): the first two at tick 0. With four people the
    third at a tick drawn evenly from 120 to 220 and the fourth from 240 to 340. With any other number of
    people, each further person evenly from 60 to 340."""
    if number < 2:
        return 0
    if people == 4:
        return rng.randint(120, 220) if number == 2 else rng.randint(240, 340)
    return rng.randint(60, 340)


def make_room(room_number, layout=None, people=6, bag=3, **settings):
    """Room number `room_number` with `people` people: the same number and arguments always give the same room.

    WHICH NUMBERS ARE FOR WHAT, as in the maze task (the coordinator's numbering of Dec 8, 2026, for CR to confirm):
        0 to 2        seen during building, with every player. So was the example room. Smoke trials only; never
                      part of a result.
        100 to 149    the fifty measured rooms. Not played by anyone before the measured run.
        150 to 199    KEPT BACK. They must not be played until CR says so. people_report refuses them.
    A room is a pure function of its number, so nothing in the code can stop a player from making it: the numbers
    above are a rule for the people and programs that run trials, not a lock.

    layout     one of maze_rooms.NAMES; None: layout number room_number modulo 5, the five generated mazes in turn.
               (The paper's own maze, one_ring, is the first of the five.)
    people     how many people come in during the run: 6 by default; the levels are 2, 4, 6 and 8; 0 is a control
    settings   roster_shown, contact_cost, pick_range, pick_step, robot_tie, people_tie, first, tie_in_time,
               wait_ticks, look_ahead and the durations (see people_grid.py)

    Chance, all of it from streams named by the room number, and none shared with the items:
        items and start   random.Random(room_number), drawn inside maze_rooms.make_room
        four aisle stops  random.Random("people walking room N stops"): four ring cells that are not a staff door
        person i          random.Random("people walking room N person i"), drawn in this order: entry door and
                          exit door (each staff door with chance one half), 2 or 3 stops (chance one half), the
                          stops without repeats from the eight item cells and the four aisle stops, three pick
                          lengths evenly from pick_range in steps of pick_step (the third is unused with 2
                          stops), and the entry tick.
    """
    name = NAMES[room_number % len(NAMES)] if layout is None else layout
    rows = LAYOUTS[name]
    _, staff, ring = check(rows)
    base = maze_rooms.make_room(room_number, name, bag, called=0, follower=False)
    items = {k: item[:2] for k, item in base.items.items()}
    taken = {item[0] for item in items.values()} | set(staff)
    aisle_stops = random.Random(f"people walking room {room_number} stops").sample(
        [cell for cell in ring if cell not in taken], 4)
    stops = [items[k][0] for k in sorted(items)] + aisle_stops
    (low, high), step = settings.get("pick_range", (20, 60)), settings.get("pick_step", 1)
    crowd = []
    for number in range(people):
        rng = random.Random(f"people walking room {room_number} person {number}")
        enter, leave = rng.choice(staff), rng.choice(staff)
        chosen = tuple(rng.sample(stops, rng.choice((2, 3))))
        picks = [low + step * rng.randint(0, (high - low) // step) for _ in range(3)]
        crowd.append(Person(entry_tick(rng, number, people), enter, chosen, tuple(picks[:len(chosen)]), leave))
    return Room(rows, items, base.robot, tuple(crowd), bag, **settings)
