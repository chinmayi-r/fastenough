"""The rooms of the bench task (idea 6) now live in fastenough/tasks/bench/rooms.py. Every name is still given here.

The file was moved unchanged on Dec 18, 2026: the 3D room of the task (fastenough/tasks/bench/env.py) makes its rooms
with the same make_room, and the layer `tasks` may not import `design` (fastenough/test_layers.py). So the rooms sit
in `tasks` and the grid version (bench_grid.py and the rest) imports them from there, through this file.
"""

from fastenough.tasks.bench.rooms import *  # noqa: F401,F403  pylint: disable=wildcard-import,unused-wildcard-import
