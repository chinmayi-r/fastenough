"""The rooms of the follower in the maze now live in fastenough/tasks/maze/rooms.py. Every name is still given here.

The file was moved unchanged on Dec 18, 2026: the 3D room of the maze (fastenough/tasks/maze/env.py) makes its rooms
with the same make_room, and the layer `tasks` may not import `design` (fastenough/test_layers.py). The rooms made
there are rooms of fastenough/tasks/maze/rooms.py; `make_room` and `example_room` here hand back the grid version's
own Room (maze_grid.Room) with the same fields, so every grid-version file plays as before.
"""

from dataclasses import fields

from fastenough.design.maze_grid import Room
from fastenough.tasks.maze import rooms as _rooms
from fastenough.tasks.maze.map import facts, maze_of  # noqa: F401  pylint: disable=unused-import
from fastenough.tasks.maze.rooms import LAYOUTS, NAMES, VALUES, check  # noqa: F401  pylint: disable=unused-import


def _as_grid(room) -> Room:
    return Room(**{field.name: getattr(room, field.name) for field in fields(room)})


def example_room(**settings) -> Room:
    return _as_grid(_rooms.example_room(**settings))


def make_room(room_number, layout=None, bag=3, called=4, follower_ticks=6, time_scale=1, follower=True, **settings) -> Room:
    return _as_grid(_rooms.make_room(room_number, layout, bag, called, follower_ticks, time_scale, follower, **settings))


example_room.__doc__, make_room.__doc__ = _rooms.example_room.__doc__, _rooms.make_room.__doc__
