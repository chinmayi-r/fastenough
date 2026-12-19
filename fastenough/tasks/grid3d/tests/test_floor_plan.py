"""Tests for the floor plan (fastenough/tasks/grid3d/plan.py). The last two start the simulator once (about 10 s).

Run: venv_kinder\\Scripts\\python.exe -m pytest -p no:cacheprovider -q fastenough/tasks/grid3d/tests/test_floor_plan.py
"""

import numpy as np
import pytest

from fastenough.tasks.grid3d.plan import Plan, from_drawing, from_floor

CORNER = ("###", "#..", "#.#")  # an aisle one square wide that turns: stand on (1, 1), (2, 1) and (1, 2)
# The same corner three times on the lab floor, clear of the robot's home and of each other.
PLANS = {"0.6 m, walls fill their squares": from_drawing(CORNER, 0.6, origin=(-1.5, 0.0)),
         "0.4 m, walls 0.2 m thick": from_drawing(CORNER, 0.4, wall=0.2, origin=(0.6, -0.5)),
         "0.2 m, walls fill their squares": from_drawing(CORNER, 0.2, origin=(1.0, 0.9))}


def test_rows_are_counted_from_the_top_and_y_grows_upward():
    plan = from_drawing(CORNER, 0.6, origin=(-1.5, 0.0))
    assert plan.centre((0, 0)) == (-1.5, 0.0)
    assert plan.centre((2, 1)) == pytest.approx((-0.3, -0.6))
    assert plan.cell_of(-0.31, -0.89) == (2, 1) and plan.cell_of(-0.31, -0.91) == (2, 2)
    assert plan.walk == {(1, 1), (2, 1), (1, 2)} and len(plan.walls) == 6


def test_walls_become_few_boxes_that_cover_every_wall_square():
    rounded = lambda plan: sorted(tuple(round(v, 9) for v in box) for box in plan.boxes())
    full = from_drawing(CORNER, 0.6)
    assert rounded(full) == [(-0.3, 0.3, -1.5, -0.9), (-0.3, 0.3, -0.9, -0.3), (-0.3, 1.5, -0.3, 0.3), (0.9, 1.5, -1.5, -0.9)]
    thin = from_drawing(CORNER, 0.4, wall=0.2)
    assert (-0.1, 0.1, -0.9, 0.1) in rounded(thin)  # the left wall's three squares, joined into one box
    assert full.size() == pytest.approx((1.8, 1.8)) and thin.size() == pytest.approx((1.1, 1.1))


def test_the_base_fits_only_where_the_aisle_is_wide_enough():
    room = lambda square, wall=None: from_drawing(CORNER, square, wall=wall).clearance()
    assert room(0.2) == pytest.approx(-0.175)  # today's square: the base is 0.175 m inside the wall
    assert room(0.4) == pytest.approx(-0.075)  # twice the square, walls that fill it: still inside
    assert room(0.4, 0.2) == pytest.approx(0.025)  # twice the square, thin walls: 0.6 m of free width
    assert room(0.6) == pytest.approx(0.025)  # three times the square
    assert [plan.fits() for plan in PLANS.values()] == [True, True, False]
    assert not PLANS["0.6 m, walls fill their squares"].fits(margin=0.05)


def test_no_wall_is_no_limit_and_a_deeper_base_is_caught():
    aisle = frozenset({(0, 0), (1, 0)})
    assert Plan(aisle, frozenset(), 0.6).clearance() is None and Plan(aisle, frozenset(), 0.6).fits()
    walled = Plan(aisle, frozenset({(0, 1), (1, 1)}), 0.6)  # a wall along one side of the two squares
    assert walled.clearance() == pytest.approx(0.025)
    assert walled.clearance(half=(0.255, 0.31)) == pytest.approx(-0.01) and not walled.fits(half=(0.255, 0.31))


def test_ticks_for_one_square():
    plan = from_drawing(CORNER, 0.6)
    assert (plan.ticks_a_square(0.05), plan.ticks_a_square(0.15), plan.ticks_a_square(0.07)) == (12, 4, None)
    assert from_drawing(CORNER, 0.2).ticks_a_square(0.05) == 4


def test_a_board_from_its_floor_squares_with_and_without_the_rim():
    floor = {(x, y) for x in range(3) for y in range(1, 4)} - {(1, 2)}  # a 4 by 5 board with one inner wall square
    assert from_floor(floor, (4, 5), 0.2, rim=False).walls == {(1, 2)}
    assert len(from_floor(floor, (4, 5), 0.2).walls) == 20 - 8
    assert from_floor(floor, (4, 5), 0.2, rim=False).inside((-0.1, 0.5, -0.7, -0.1))
    assert not from_floor(floor, (4, 5), 0.2).inside((-0.1, 0.5, -0.7, -0.1))


@pytest.fixture(scope="module")
def room():
    """The fire room with the three corners' wall boxes as its partitions, and nothing else added."""
    import fastenough.tasks.fire  # noqa: F401  registers the ids and applies the Windows shim
    from fastenough.tasks.fire.env import FireLab3DEnv, FireLabConfig

    boxes = tuple(box for plan in PLANS.values() for box in plan.boxes())
    env = FireLab3DEnv(firelab_config=FireLabConfig(level=2, partitions=boxes), realistic_bg=False)
    env.reset(seed=0)
    yield env, env.unwrapped._object_centric_env  # pylint: disable=protected-access
    env.close()


def test_the_simulator_agrees_where_the_base_fits(room):
    """The real base is put on every square of each corner and kinder is asked whether it touches a wall."""
    from pybullet_helpers.geometry import SE2Pose

    _, inner = room
    for name, plan in PLANS.items():
        for cell in sorted(plan.walk):
            inner.robot.set_base(SE2Pose(*plan.centre(cell), np.pi / 2))
            touches = inner._robot_or_held_object_collision_exists()  # pylint: disable=protected-access
            assert touches == (not plan.fits()), (name, cell)


def test_the_base_drives_round_the_corner_in_the_ticks_the_plan_counts(room):
    from pybullet_helpers.geometry import SE2Pose

    env, inner = room
    plan = PLANS["0.6 m, walls fill their squares"]
    step, ticks = inner.fl.max_base_step, plan.ticks_a_square(inner.fl.max_base_step)
    inner.robot.set_base(SE2Pose(*plan.centre((1, 2)), np.pi / 2))
    for cell, move in (((1, 1), (0.0, step)), ((2, 1), (step, 0.0))):
        action = np.zeros(11, dtype=np.float32)
        action[0], action[1] = move
        for _ in range(ticks):
            env.step(action)
        pose = inner.robot.base.get_pose()
        assert (pose.x, pose.y) == pytest.approx(plan.centre(cell), abs=1e-5), cell
