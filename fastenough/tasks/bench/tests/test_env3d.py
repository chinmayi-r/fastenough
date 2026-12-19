"""Tests for the falling object's 3D room (fastenough/tasks/bench/env3d.py). One room is built (about 3 s) and reset.
The 3-room equality with the grid version is in fastenough/design/test_bench_3d.py (it needs the grid version's players).

Run: PYTHONPATH=. python -m pytest -p no:cacheprovider -q fastenough/tasks/bench/tests/test_env3d.py
"""

import math

import numpy as np
import pybullet as p
import pytest
from gymnasium.envs.registration import registry
from pybullet_helpers.geometry import SE2Pose

from fastenough.tasks.bench.env3d import BENCH_HEIGHT, ENV_ID, SQUARE, STEP, BenchLab3DEnv
from fastenough.tasks.bench.rooms import BAG, FLASK, PLAIN, SAVED, THERE, make_room


@pytest.fixture(scope="module")
def room():
    env = BenchLab3DEnv(realistic_bg=False)
    yield env, env.unwrapped._object_centric_env  # pylint: disable=protected-access
    env.close()


def act(dx=0.0, dy=0.0, gripper=0.0):
    a = np.zeros(11, dtype=np.float32)
    a[0], a[1], a[-1] = dx, dy, gripper
    return a


def at(inner):
    pose = inner.robot.base.get_pose()
    return pose.x, pose.y


def put(inner, cell):
    """Stand the base on a square's centre."""
    x, y = inner.plan.centre(cell)
    inner._set_robot_and_held_object(SE2Pose(x, y, math.pi / 2), inner.config.initial_joints, inner.config.initial_finger_state)  # pylint: disable=protected-access


@pytest.mark.parametrize("number", [0, 1, 2])
def test_the_room_is_built_from_its_number_with_the_robot_on_its_start_square(room, number):
    env, inner = room
    vec, _ = env.reset(seed=number)
    want = make_room(number)
    assert inner.room == want and inner.bench.tick == 0 and inner.bench.where == [THERE] * 10 and vec.shape == (71,)
    assert at(inner) == pytest.approx(inner.plan.centre(want.start), abs=1e-9)
    cid = inner.physics_client_id
    (x0, y0, _), (x1, _, z1) = p.getAABB(inner._bench_id, physicsClientId=cid)  # pylint: disable=protected-access
    assert x1 - x0 == pytest.approx(12 * SQUARE, abs=1e-6) and z1 == pytest.approx(BENCH_HEIGHT, abs=1e-6)
    assert y0 == pytest.approx(inner.plan.centre((1, 1))[1] + 0.3, abs=1e-6)  # the bench's front, from a row-1 centre
    for k, it in enumerate(want.items):  # a flask over its column on the bench, a plain item on its square
        (x, y, z), _ = p.getBasePositionAndOrientation(inner._item_ids[k], physicsClientId=cid)
        cx, cy = inner.plan.centre(it.cell)
        assert (x, y) == pytest.approx((cx, cy + SQUARE) if it.kind == FLASK else (cx, cy), abs=1e-6) and z > 0
    assert set(inner.plan.walls) == {(x, y) for x in range(1, 13) for y in range(1, 7)} - want.floor
    assert ENV_ID in registry



def test_a_square_takes_four_ticks_and_the_fence_refuses_the_edge_and_a_marked_strip(room):
    env, inner = room
    env.reset(seed=0)
    x0, y0 = at(inner)
    for _ in range(4):
        env.step(act(dx=STEP))
    assert at(inner) == pytest.approx(inner.plan.centre((1, inner.room.start[1])), abs=1e-6) and inner.bench.tick == 4
    for cell, (dx, dy) in (((0, 3), (-STEP, 0.0)), ((7, 4), (STEP, 0.0)), ((5, 1), (0.0, STEP)), ((5, 6), (0.0, -STEP))):
        put(inner, cell)  # beside the left edge; beside the marked strip (8..11, 4); under the bench; at the bottom edge
        x0, y0 = at(inner)
        for _ in range(4):
            env.step(act(dx, dy))
        gone = math.hypot(at(inner)[0] - x0, at(inner)[1] - y0)
        assert gone < SQUARE / 2, (cell, gone)  # the centre never reached the square it may not enter
        before = at(inner)
        env.step(act(dx, dy))
        assert at(inner) == before  # and the next move is refused outright


def test_a_pick_takes_ten_ticks_a_grab_five_and_the_bag_goes_down_on_the_strip_in_no_time(room):
    env, inner = room
    env.reset(seed=0)
    bench, r = inner.bench, inner.room
    k = next(k for k, it in enumerate(r.items) if it.kind == PLAIN)
    put(inner, r.items[k].cell)
    env.step(act(gripper=-1.0))  # "close" starts the pick; the robot stands while it lasts
    assert bench.job == k and bench.where[k] == THERE
    for _ in range(8):
        env.step(act(dx=STEP))
    assert bench.where[k] == THERE and at(inner) == pytest.approx(inner.plan.centre(r.items[k].cell), abs=1e-9)
    env.step(act())
    assert bench.where[k] == BAG and bench.job is None and bench.tick == 10
    f = next(k for k, it in enumerate(r.items) if it.kind == FLASK and r.hidden[k] > 10)
    put(inner, r.stands[f][0])
    while bench.tick < r.hidden[f]:
        env.step(act())
    env.step(act(gripper=-1.0))
    assert bench.job == f
    for _ in range(4):
        env.step(act())
    assert bench.where[f] == BAG and bench.caught == 1 and bench.tick == r.hidden[f] + 5
    put(inner, r.strip[0])
    env.step(act(gripper=1.0))
    assert bench.where[f] == bench.where[k] == SAVED and bench.tick == r.hidden[f] + 6
    assert env.step(act())[4]["score"] == pytest.approx((r.items[f].value + r.items[k].value) / r.total)
