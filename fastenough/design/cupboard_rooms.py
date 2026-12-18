"""The rooms of the hidden cupboards now live in fastenough/tasks/maze/cupboard_rooms.py. Every name is still given here.

The file was moved on Dec 18, 2026: the 3D room of the hidden room (fastenough/tasks/maze/cupboard.py) makes its rooms
with the same make_room, and the layer `tasks` may not import `design` (fastenough/test_layers.py). `make_room` and
`example_room` here hand back the grid version's own Room (cupboard_grid.Room) with the same fields.
"""

from dataclasses import fields

from fastenough.design.cupboard_grid import Room
from fastenough.tasks.maze import cupboard_rooms as _rooms
from fastenough.tasks.maze.cupboard_rooms import EXAMPLE_EMPTY, EXAMPLE_ZONES, draw_fill, zone_of  # noqa: F401  pylint: disable=unused-import


def _as_grid(room) -> Room:
    return Room(**{field.name: getattr(room, field.name) for field in fields(room)})


def example_room(clock="cart", follower_ticks=5, **settings) -> Room:
    return _as_grid(_rooms.example_room(clock, follower_ticks, **settings))


def make_room(room_number, clock="cart", layout=None, bag=3, follower_ticks=5, open_ticks=10, pick_ticks=10,
              chances=_rooms.CHANCES, **settings) -> Room:
    return _as_grid(_rooms.make_room(room_number, clock, layout, bag, follower_ticks, open_ticks, pick_ticks, chances, **settings))


example_room.__doc__, make_room.__doc__ = _rooms.example_room.__doc__, _rooms.make_room.__doc__
