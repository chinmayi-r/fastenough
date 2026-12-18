"""Tests for the falling object's 3D room (fastenough/tasks/bench/env3d.py). One room is built (about 3 s) and reset.

Run: PYTHONPATH=. python -m pytest -p no:cacheprovider -q fastenough/tasks/bench/tests/test_env3d.py
"""

import math

import pybullet as p
import pytest
from gymnasium.envs.registration import registry
from pybullet_helpers.geometry import SE2Pose

from fastenough.tasks.bench.env3d import BENCH_HEIGHT, ENV_ID, SQUARE, BenchLab3DEnv
from fastenough.tasks.bench.rooms import FLASK, THERE, make_room


@pytest.fixture(scope="module")
def room():
    env = BenchLab3DEnv(realistic_bg=False)
    yield env, env.unwrapped._object_centric_env  # pylint: disable=protected-access
    env.close()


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

