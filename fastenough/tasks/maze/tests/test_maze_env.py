"""Tests of the maze in the 3D room (fastenough/tasks/maze/env.py). Every test starts the simulator once (about 15 s)
through the fixture; skip them all with -k "not env".

Run: python -m pytest -p no:cacheprovider -q fastenough/tasks/maze/tests/test_maze_env.py   (PYTHONPATH = repo root)
"""

import numpy as np
import pybullet as p
import pytest
from pybullet_helpers.geometry import SE2Pose

from fastenough.tasks.maze.env import LAB_FLOOR, MazeConfig, MazeLab3DEnv, plan_of
from fastenough.tasks.maze.map import STEP
from fastenough.tasks.maze.rooms import LAYOUTS, make_room

NESW = MazeConfig(settings=(("tie", "NESW"),))


@pytest.fixture(scope="module")
def env():
    room = MazeLab3DEnv(maze_config=NESW, realistic_bg=False)
    yield room, room.unwrapped._object_centric_env  # pylint: disable=protected-access
    room.close()


def move(env, dx=0.0, dy=0.0, gripper=0.0):
    action = np.zeros(11, dtype=np.float32)
    action[0], action[1], action[-1] = dx, dy, gripper
    return env.step(action)


def test_every_drawing_lies_on_the_lab_floor():
    for rows in LAYOUTS.values():
        assert plan_of(rows).inside(LAB_FLOOR) and plan_of(rows).fits(margin=-0.2)  # the base hangs over the marks


def test_env_rooms_0_to_2_build_with_the_base_the_cart_and_the_items_where_the_room_says(env):
    wrapper, inner = env
    for number in range(3):
        wrapper.reset(seed=number)
        room, game, plan = inner.room, inner.game, inner.plan
        assert room.items == make_room(number, tie="NESW").items and room.tie == "NESW"
        pose = inner.robot.base.get_pose()
        assert (pose.x, pose.y) == pytest.approx(plan.centre(room.robot), abs=1e-9) and game.robot == room.robot
        assert not inner._robot_or_held_object_collision_exists()  # pylint: disable=protected-access
        obs = inner._get_obs()  # pylint: disable=protected-access
        assert tuple(obs.data[inner._cart_obj]) == pytest.approx(plan.centre(room.follower))  # pylint: disable=protected-access
        shown = [k for k, body in enumerate(inner._item_ids)  # pylint: disable=protected-access
                 if p.getBasePositionAndOrientation(body, physicsClientId=inner.physics_client_id)[0][2] > 0]
        assert shown == game.on_floor() and len(shown) == 4  # four of the eight items are called later


def test_env_a_square_is_walked_in_4_ticks_and_the_cell_changes_on_the_last(env):
    wrapper, inner = env
    wrapper.reset(seed=0)
    game, plan, start = inner.game, inner.plan, inner.game.robot
    here = dict((d, (start[0] + dx, start[1] + dy)) for d, (dx, dy) in STEP.items())
    direction, cell = next((d, c) for d, c in here.items() if c in plan.walk)
    dx, dy = STEP[direction][0] * 0.05, -STEP[direction][1] * 0.05  # rows grow downward, y upward
    for tick in range(1, 5):
        move(wrapper, dx, dy)
        assert game.t == tick and game.robot == (cell if tick == 4 else start)
    assert inner.robot.base.get_pose().x == pytest.approx(plan.centre(cell)[0], abs=1e-9)


def test_env_a_marked_strip_and_the_fence_refuse_the_centre_and_nothing_is_solid(env):
    wrapper, inner = env
    wrapper.reset(seed=0)
    plan = inner.plan
    shelf = next(c for c in sorted(plan.walls) if any((c[0] + dx, c[1] + dy) in plan.walk for dx, dy in STEP.values()))
    beside = next((c[0] + dx, c[1] + dy) for dx, dy in STEP.values() if (c := shelf) and (c[0] + dx, c[1] + dy) in plan.walk)
    inner.robot.set_base(SE2Pose(*plan.centre(beside), np.pi / 2))
    inner.game.robot = beside
    toward = ((shelf[0] - beside[0]) * 0.05, -(shelf[1] - beside[1]) * 0.05)
    for _ in range(4):
        move(wrapper, *toward)
    pose = inner.robot.base.get_pose()
    assert plan.cell_of(pose.x, pose.y) == beside  # the centre never entered the mark
    assert (abs(pose.x - plan.centre(beside)[0]) + abs(pose.y - plan.centre(beside)[1])) == pytest.approx(0.05, abs=1e-9)
    inner.robot.set_base(SE2Pose(*plan.centre(shelf), np.pi / 2))
    assert inner._robot_or_held_object_collision_exists()  # pylint: disable=protected-access
    inner.robot.set_base(SE2Pose(-1.6, 0.0, np.pi / 2))  # off the board: the fence
    assert inner._robot_or_held_object_collision_exists()  # pylint: disable=protected-access
    assert set(inner._get_collision_object_ids()) == {inner._lab_id}  # pylint: disable=protected-access


def test_env_the_cart_moves_as_the_grid_says_and_a_pick_takes_10_ticks(env):
    wrapper, inner = env
    wrapper.reset(seed=1)
    game, plan, room = inner.game, inner.plan, inner.room
    start = game.follower
    for tick in range(1, 7):
        move(wrapper)
        assert (game.follower != start) == (tick == 6)
    cart = p.getBasePositionAndOrientation(inner._cart_id, physicsClientId=inner.physics_client_id)[0]  # pylint: disable=protected-access
    assert (cart[0], cart[1]) == pytest.approx(plan.centre(game.follower))
    k = game.on_floor()[0]
    inner.robot.set_base(SE2Pose(*plan.centre(room.items[k][0]), np.pi / 2))
    game.robot = room.items[k][0]
    move(wrapper, gripper=-1.0)
    assert game.picking == k and game.left == 9
    for _ in range(9):
        move(wrapper, dx=0.05)  # the robot stands while it picks
    assert game.bag == (k,) and game.picking is None and inner.robot.base.get_pose().x == pytest.approx(plan.centre(room.items[k][0])[0])
