"""Tests for the timed task, chunk 12b part 2: the room in the simulator.

Run: python -m pytest -p no:cacheprovider -q fastenough/tasks/fire/tests/test_timed_room.py
"""

import math

import pytest

import fastenough.tasks.fire
from fastenough.tasks.fire.env import FireLab3DEnv, level_config
from fastenough.tasks.fire.fire import BURNING
from fastenough.tasks.fire.items import BAG, SAVED
from fastenough.tasks.fire.skills import Skills


@pytest.fixture(scope="module", name="room")
def timed_room():
    env = FireLab3DEnv(level=2, task="timed", realistic_bg=False)
    yield env, Skills(env)
    env.close()


def test_the_task_is_registered_and_has_no_fire_and_the_fire_tasks_items(room):
    env, skills = room
    assert "firelab/FireLab3D-timed-v0" in fastenough.tasks.fire.ENV_IDS
    assert level_config(2, task="timed").timed is not None and level_config(2).timed is None
    plain = FireLab3DEnv(level=2, realistic_bg=False)
    for seed in (0, 7):
        env.reset(seed=seed)
        plain.reset(seed=seed)
        mine, theirs = skills.items, plain.unwrapped._object_centric_env.items  # pylint: disable=protected-access
        assert mine.cells == theirs.cells and mine.start == theirs.start and skills.inner.task == "timed"
    plain.close()
    skills.start()
    timed = skills.inner.timed
    assert [v == 0 for v in mine.value] == [kind != "plain" for kind in timed.kinds]  # at tick 0 nothing has risen
    skills.wait(50)
    assert not (skills.fire.state == BURNING).any() and skills.info["health"] == 100 and skills.info["coverage"] == 0
    assert mine.value == [timed.value(k, 50, mine.start[k]) for k in range(8)]


def test_a_pick_fixes_a_bake_item_and_banking_fixes_a_ferment_item(room):
    env, skills = room
    env.reset(seed=0)
    skills.start()
    timed, items = skills.inner.timed, skills.items
    bake, ferment = (timed.kinds.index(kind) for kind in ("bake", "ferment"))
    assert skills.get(ferment).done and items.where[ferment] == BAG  # picked while it is still rising
    early = items.value[ferment]
    skills.wait(10)
    assert items.value[ferment] == timed.value(ferment, skills.ticks, items.start[ferment]) > early  # it rises in the bag
    skills.wait(max(1, math.ceil(timed.clocks[bake].ends(0)) - skills.ticks))  # until the bake item has risen
    assert skills.get(bake).done
    fixed = items.value[bake]
    assert fixed == timed.value(bake, skills.ticks, items.start[bake]) > 0
    skills.wait(30)
    assert items.value[bake] == fixed  # in the bag its clock has stopped
    assert skills.home().done and items.where[ferment] == SAVED
    banked, at = items.value[ferment], skills.ticks
    skills.wait(10)
    assert items.value[ferment] == banked == timed.value(ferment, at, items.start[ferment])
    assert skills.score() == pytest.approx((fixed + banked) / sum(items.start))
