"""The rooms of "people walking through the room" now live in fastenough/tasks/maze/people_rooms.py. Every name is
still given here. Moved on Dec 18, 2026: the 3D room (fastenough/tasks/maze/people.py) makes its rooms with the same
make_room, and the layer `tasks` may not import `design`. `make_room` and `example_room` here hand back the grid
version's own Room (people_grid.Room) with the same fields.
"""

from dataclasses import fields

from fastenough.design.people_grid import Room
from fastenough.tasks.maze import people_rooms as _rooms
from fastenough.tasks.maze.people_rooms import (EXAMPLE_AISLE_STOPS, EXAMPLE_ITEMS, EXAMPLE_PEOPLE, LAYOUTS,  # noqa: F401  pylint: disable=unused-import
                                                 LEVELS, NAMES, PAPER, check, entry_tick)


def _as_grid(room) -> Room:
    return Room(**{field.name: getattr(room, field.name) for field in fields(room)})


def example_room(people=EXAMPLE_PEOPLE, **settings) -> Room:
    return _as_grid(_rooms.example_room(people, **settings))


def make_room(room_number, layout=None, people=6, bag=3, **settings) -> Room:
    return _as_grid(_rooms.make_room(room_number, layout, people, bag, **settings))


example_room.__doc__, make_room.__doc__ = _rooms.example_room.__doc__, _rooms.make_room.__doc__
