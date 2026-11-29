"""Tests for the alarm and glass tasks in the simulator (TASKS.md): the door, the end, the pieces, the sweep,
the state, and the interface. Builds a few rooms (a few seconds each).

Run: python -m pytest -p no:cacheprovider -q fastenough/tasks/fire/tests/test_tasks.py
"""

import dataclasses

import numpy as np
import pytest

import fastenough.tasks.fire
from fastenough.tasks.fire.alarm import AlarmRules
from fastenough.tasks.fire.env import LEVEL2, FireLab3DEnv, level_config
from fastenough.tasks.fire.glass import GlassRules
from fastenough.tasks.fire.interface import Session, flags
from fastenough.tasks.fire.skills import Skills

NORTH = np.zeros(11, dtype=np.float32)
NORTH[1] = 0.05
HOME_CELL, NORTH_CELL = (9, 7), (9, 8)


def _env(**rules):
    env = FireLab3DEnv(firelab_config=dataclasses.replace(LEVEL2, **rules), realistic_bg=False, allow_state_access=True)
    return env, env.unwrapped._object_centric_env  # pylint: disable=protected-access


@pytest.fixture(scope="module")
def glass_room():
    env, inner = _env(glass=GlassRules(), health=100.0)
    yield env, inner
    env.close()


def test_ids_and_settings():
    assert "firelab/FireLab3D-alarm-v0" in fastenough.tasks.fire.ENV_IDS and "firelab/FireLab3D-glass-v0" in fastenough.tasks.fire.ENV_IDS
    assert level_config(2, task="alarm").alarm == AlarmRules() and level_config(2, task="alarm").glass is None
    assert level_config(2, task="glass").glass == GlassRules() and level_config(2).alarm is None
    with pytest.raises(AssertionError):
        level_config(1, task="glass")


def test_same_fire_and_items_as_the_fire_task_and_the_vector_grows_by_the_new_objects():
    shapes, rooms = {}, {}
    for task in ("fire", "alarm", "glass"):
        env = FireLab3DEnv(level=2, task=task, realistic_bg=False)
        vec, _ = env.reset(seed=4)
        inner = env.unwrapped._object_centric_env  # pylint: disable=protected-access
        shapes[task], rooms[task] = vec.shape[0], (inner.fire.state.copy(), list(inner.items.cells), list(inner.items.start))
        if task == "glass":
            doorway = {(7, 5), (8, 5)}  # the doorway cells the robot can stand on
            assert doorway <= inner.glass.cells and len(inner.glass.cells) == GlassRules.count
            assert not (inner.glass.cells - doorway) & set(inner.items.cells) and HOME_CELL not in inner.glass.cells
            assert all(j < 11 for _, j in inner.glass.cells)  # not in the safe strip
        env.close()
    assert shapes["alarm"] == shapes["fire"] + 2 and shapes["glass"] == shapes["fire"] + 3 * GlassRules.count
    for task in ("alarm", "glass"):
        assert (rooms[task][0] == rooms["fire"][0]).all() and rooms[task][1:] == rooms["fire"][1:]


def test_the_door_shuts_at_the_deadline_and_cuts_the_room_in_two():
    env, inner = _env(alarm=AlarmRules(earliest=5, latest=5, warning=2), health=1e9)
    env.reset(seed=0)
    skills = Skills(env)
    south = lambda c: c[1] <= 3
    assert skills.route(south) is not None or skills.route(south, cross=True) is not None
    session = Session(skills)
    assert not session.observe()["alarm"]["on"]
    skills.wait(3)
    seen = session.observe()["alarm"]
    assert seen["on"] and seen["deadline"] == 5 and seen["door_open"]
    skills.wait(2)
    assert inner.door_closed and not session.observe()["alarm"]["door_open"]
    assert skills.route(south, cross=True) is None  # no way to the far side, even through fire
    assert not inner.door_keep_out & skills.open
    env.close()


def test_the_end_effect_ends_the_episode_at_the_deadline():
    env, inner = _env(alarm=AlarmRules(earliest=4, latest=4, warning=1, effect="end"), health=1e9)
    env.reset(seed=0)
    for tick in range(1, 5):
        *_, terminated, _, info = env.step(np.zeros(11, dtype=np.float32))
        assert terminated == (tick == 4)
    assert info["door_open"] and not inner.door_closed
    env.close()


def test_stepping_onto_glass_hurts_once(glass_room):
    env, inner = glass_room
    env.reset(seed=0)
    inner.glass.cells = {NORTH_CELL}
    healths = [env.step(NORTH)[-1]["health"] for _ in range(4)]
    assert inner.robot_cell() == NORTH_CELL and healths[-1] == 100.0 - GlassRules.damage
    assert inner.glass.steps_on == 1


def test_routes_keep_off_glass_unless_allowed_and_a_sweep_clears_it(glass_room):
    env, inner = glass_room
    env.reset(seed=0)
    skills = Skills(env)
    target = (9, 10)
    inner.glass.cells = {(8, 8), (9, 8), (10, 8)}  # a short wall of glass in front of the robot
    goal = lambda c: c == target
    around = skills.route(goal)
    assert not set(around) & inner.glass.cells and skills.route(goal, glass=True) == around  # glass-free first
    inner.glass.cells = {(i, 8) for i in range(16)}  # glass across the whole room
    assert skills.route(goal) is None
    over = skills.route(goal, glass=True)
    assert over[-1] == target and sum(c in inner.glass.cells for c in over) == 1  # as few pieces as it can
    inner.glass.cells = {NORTH_CELL}
    result = skills.sweep(NORTH_CELL)
    assert result.done and result.ticks == GlassRules.sweep_ticks and NORTH_CELL not in inner.glass.cells


def test_set_state_restores_the_glass_the_sweep_and_the_alarm():
    env, inner = _env(glass=GlassRules(), alarm=AlarmRules(earliest=50, latest=50))
    env.reset(seed=1)
    inner.glass.cells = {inner.glass.placed[0], inner.glass.placed[1]}
    inner.glass.start_sweep(inner.glass.placed[0], inner.glass.placed[0])
    inner.glass.left = 4
    saved = inner._get_obs()  # pylint: disable=protected-access
    inner.glass.cells, inner.glass.job, inner.alarm.deadline = set(), None, 3
    inner._set_object_states(saved)  # pylint: disable=protected-access
    assert inner.glass.cells == {inner.glass.placed[0], inner.glass.placed[1]}
    assert inner.glass.job == inner.glass.placed[0] and inner.glass.left == 4 and inner.alarm.deadline == 50
    env.close()


def test_interface_flags_menu_and_commands(glass_room):
    env, inner = glass_room
    env.reset(seed=0)
    skills = Skills(env)
    session = Session(skills)
    assert flags([3, True, "glass"]) == ([3], True, True) and flags([(1, 2)]) == ([(1, 2)], False, False)
    obs = session.observe()
    assert obs["task"] == "glass" and obs["alarm"] is None and len(obs["glass"]["cells"]) == GlassRules.count
    assert all("over_glass" in i for i in obs["items"])
    clears = [c for c in session.legal(obs) if c[0] == "clear"]
    assert 1 <= len(clears) <= 3
    assert session.check(("clear", (0, 0))) == "no pieces of glass on that cell"
    assert session.check(("get", 0, "glass")) == ""
    result = session.do(clears[0])
    assert result.done and tuple(clears[0][1]) not in inner.glass.cells


def test_the_fire_task_refuses_glass_commands():
    env = FireLab3DEnv(level=2, realistic_bg=False)
    env.reset(seed=0)
    session = Session(Skills(env))
    assert session.check(("get", 0, "glass")) == "there is no glass in this task"
    assert session.check(("sweep",)) == "there is no glass in this task"
    obs = session.observe()
    assert obs["task"] == "fire" and obs["glass"] is None and obs["alarm"] is None
    env.close()


def test_glass_in_the_doorway_cuts_the_glass_free_way_to_the_far_half(glass_room):
    env, inner = glass_room
    env.reset(seed=2)
    skills = Skills(env)
    far = lambda c: c[1] <= 3
    assert skills.route(far) is None  # walking around is not possible
    over = skills.route(far, glass=True)
    assert over is not None and sum(c in inner.glass.cells for c in over) == 1
