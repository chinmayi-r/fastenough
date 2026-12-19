"""The numbers of llm_notes/GRID_TASKS_IN_3D.md, sections 3 and 6, counted from the tasks' own drawings.

The maze's five drawings (also the floor of people walking and of the hidden room) and the falling object's seen
rooms are laid on the floor with fastenough/tasks/grid3d/plan.py. No room is played and no simulator is started.
Run: venv_kinder\\Scripts\\python.exe -m pytest -p no:cacheprovider -q fastenough/design/test_floor_plan_fits.py
"""

import pytest

from fastenough.design import bench_rooms
from fastenough.design.maze_rooms import LAYOUTS
from fastenough.tasks.fire.fire import FireGridConfig
from fastenough.tasks.grid3d.plan import from_drawing, from_floor

GRID = FireGridConfig()
LAB_FLOOR = (GRID.x_min, GRID.x_max, GRID.y_min, GRID.y_max)  # 3.2 m by 3.0 m
FLOOR_NEEDED = {  # metres, (at 0.6 m a square with walls that fill it, at 0.4 m a square with walls 0.2 m thick)
    "one_ring": ((7.2, 5.4), (4.7, 3.4)), "two_rings": ((7.8, 7.8), (5.1, 5.0)), "close_doors": ((7.8, 5.4), (5.1, 3.4)),
    "three_rings": ((9.0, 5.4), (5.9, 3.4)), "deep_bays": ((8.4, 6.6), (5.5, 4.2))}


@pytest.mark.parametrize("name", sorted(LAYOUTS))
def test_a_maze_fits_the_base_only_on_a_larger_square_and_then_not_the_lab_floor(name):
    rows = LAYOUTS[name]
    today = from_drawing(rows, GRID.cell_size)
    assert today.clearance() == pytest.approx(-0.175) and today.ticks_a_square(0.05) == 4
    full, thin = from_drawing(rows, 0.6), from_drawing(rows, 0.4, wall=0.2)
    assert full.clearance() == pytest.approx(0.025) and thin.clearance() == pytest.approx(0.025)
    assert (full.size(), thin.size()) == (pytest.approx(FLOOR_NEEDED[name][0]), pytest.approx(FLOOR_NEEDED[name][1]))
    for plan in (full, thin):
        width, depth = plan.size()
        assert width > 3.2 and depth > 3.0  # larger than the lab floor both ways, wherever it is put
    assert (full.ticks_a_square(0.05), full.ticks_a_square(0.15)) == (12, 4)
    assert (thin.ticks_a_square(0.05), thin.ticks_a_square(0.10)) == (8, 4)


@pytest.mark.parametrize("room", [bench_rooms.example_room()] + [bench_rooms.make_room(n) for n in range(3)],
                         ids=["example", "room 0", "room 1", "room 2"])
def test_the_falling_objects_floor_fits_the_lab_floor_but_its_inner_walls_do_not_fit_the_base(room):
    square, origin = GRID.cell_size, (GRID.x_min + 0.1, GRID.y_max - 0.1)  # the board's corner square on the floor's corner
    inner = from_floor(room.floor, room.size, square, origin=origin, rim=False)  # the inner walls only
    assert 2 <= len(inner.walls) <= 8  # one or two walls of 2 to 4 squares
    assert inner.size() == pytest.approx((2.6, 1.2)) and inner.inside(LAB_FLOOR)
    assert inner.clearance() == pytest.approx(-0.175) and not inner.fits()
    no_walls = from_floor(room.floor | inner.walls, room.size, square, origin=origin, rim=False)
    assert no_walls.clearance() is None and no_walls.fits()
    beside = {c for c in room.floor if any((c[0] + a, c[1] + b) in inner.walls for a in (-1, 0, 1) for b in (-1, 0, 1))}
    assert 10 <= len(beside) <= 18  # squares a robot kept one square from a wall could not stand on
