"""The floor of a maze room now lives in fastenough/tasks/maze/map.py. Every name is still given here.

The file was moved unchanged on Dec 18, 2026: the 3D room of the maze (fastenough/tasks/maze/env.py) reads the
drawings there, and the layer `tasks` may not import `design` (fastenough/test_layers.py).
"""

from fastenough.tasks.maze.map import *  # noqa: F401,F403  pylint: disable=wildcard-import,unused-wildcard-import
