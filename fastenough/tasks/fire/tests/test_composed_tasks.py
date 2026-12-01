"""Tests for the two composed tasks (TASKS.md section 11): "combo" (alarm, glass and people at once) and "burst" (the
fire task until a pipe bursts at a hidden tick).

Run: python -m pytest -p no:cacheprovider -q fastenough/tasks/fire/tests/test_composed_tasks.py   (PYTHONPATH = repo root)
"""

import json

import numpy as np
import pytest

import fastenough.tasks.fire
from fastenough.tasks.fire.env import FireLab3DEnv, level_config
from fastenough.tasks.fire.flood import Flood, FloodRules
from fastenough.tasks.fire.interface import Session
from fastenough.tasks.fire.skills import Skills
from fastenough.tasks.fire.text import describe


def test_settings():
    combo, burst = level_config(2, task="combo"), level_config(2, task="burst")
    assert combo.alarm and combo.glass and combo.people and not (combo.wind or combo.flood or combo.extinguisher)
    assert burst.flood and burst.flood.onset == (100, 300)
    assert not (burst.alarm or burst.glass or burst.wind or burst.people or burst.extinguisher)
    for t in ("combo", "burst"):
        assert f"firelab/FireLab3D-{t}-v0" in fastenough.tasks.fire.ENV_IDS


def test_the_burst_is_hidden_fixed_by_the_room_and_in_range():
    floor = [(i, j) for i in range(16) for j in range(11)]
    seen = set()
    for room in range(20):
        a, b = Flood(FloodRules(onset=(100, 300))), Flood(FloodRules(onset=(100, 300)))
        a.place(floor, room), b.place(floor, room)
        assert (a.leak, a.start_at) == (b.leak, b.start_at) and 100 <= a.start_at <= 300
        assert not a.wet.any() and not a.started(a.start_at - 1) and a.started(a.start_at)
        assert not a.burst(a.start_at - 1) and a.burst(a.start_at) and a.wet[a.leak] and a.wet.sum() == 1
        seen.add(a.start_at)
    assert len(seen) > 10
    plain = Flood(FloodRules())  # the flood task is unchanged: wet at reset, from its own stream
    plain.place(floor, 3)
    assert plain.start_at == 0 and plain.wet.sum() == 1


@pytest.fixture(scope="module")
def envs():
    made = {t: FireLab3DEnv(level=2, task=t, realistic_bg=False) for t in ("fire", "combo", "burst")}
    yield {t: (e, Skills(e)) for t, e in made.items()}
    for e in made.values():
        e.close()


@pytest.mark.parametrize("room", [0, 7])
def test_both_keep_the_fire_tasks_items_and_burst_keeps_its_fire_until_the_pipe_bursts(envs, room):
    (fire_env, fire), (burst_env, burst) = envs["fire"], envs["burst"]
    fire_env.reset(seed=room), burst_env.reset(seed=room)
    fire.start(), burst.start()
    for t in ("combo", "burst"):
        e, s = envs[t]
        if t == "combo":
            e.reset(seed=room)
        assert s.items.cells[:8] == fire.items.cells and s.items.start[:8] == fire.items.start
    before = burst.flood.start_at - 1  # before the burst, the burst task is the fire task, draw for draw
    fire.wait(before), burst.wait(before)
    assert (fire.fire.state == burst.fire.state).all() and not burst.flood.wet.any()


def test_the_robot_is_told_nothing_until_the_pipe_bursts_then_sees_the_water(envs):
    env, skills = envs["burst"]
    env.reset(seed=1)  # the pipe bursts at tick 128; a robot standing still is alive then
    skills.start()
    session = Session(skills)
    obs = session.observe()
    assert obs["task"] == "fire" and obs["flood"] is None and all("in_water" not in it for it in obs["items"])
    assert "Flood" not in describe(obs, [str(c) for c in session.legal(obs)])
    assert "Flood" not in env.unwrapped._create_variant_specific_description()  # pylint: disable=protected-access
    skills.wait(skills.flood.start_at - skills.ticks + 20)
    assert not skills.over
    obs = session.observe()
    assert obs["flood"] is not None and len(obs["flood"]["wet"]) >= 1 and obs["flood"]["leak"] == list(skills.flood.leak)
    assert "Flood" in describe(obs, [str(c) for c in session.legal(obs)])


def test_combo_shows_all_three_hazards(envs):
    env, skills = envs["combo"]
    env.reset(seed=5)
    skills.start()
    session = Session(skills)
    obs = session.observe()
    json.dumps(obs)
    assert obs["task"] == "alarm+glass+people"
    assert obs["alarm"] is not None and obs["glass"] is not None and obs["people"] is not None
    text = describe(obs, [str(c) for c in session.legal(obs)])
    assert all(word in text for word in ("Alarm", "Glass", "People"))
    assert all(session.check(c) == "" for c in session.legal(obs))


@pytest.mark.parametrize("task", ["combo", "burst"])
def test_the_state_vector_round_trips(envs, task):
    env, skills = envs[task]
    env.reset(seed=2)
    skills.start()
    skills.wait(40)
    inner = skills.inner
    saved = inner._get_obs()  # pylint: disable=protected-access
    before = {o.name: np.array(saved.data[o]) for o in saved}
    skills.wait(60)
    inner._set_object_states(saved)  # pylint: disable=protected-access
    after = inner._get_obs()  # pylint: disable=protected-access
    assert set(before) == {o.name for o in after}
    assert all(np.allclose(before[o.name], after.data[o]) for o in after)
