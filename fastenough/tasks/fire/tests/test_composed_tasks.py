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


def test_lockdown_hides_a_rare_alarm_until_it_sounds():
    """The lockdown task (TASKS.md section 13): half the rooms have an alarm; none is told about until it sounds."""
    from fastenough.tasks.fire.alarm import NEVER, Alarm
    from fastenough.tasks.fire.env import LOCKDOWN
    cfg = level_config(2, task="lockdown")
    assert cfg.alarm == LOCKDOWN and cfg.alarm.hidden and not (cfg.glass or cfg.flood or cfg.people)
    alarm = Alarm(LOCKDOWN)
    has = []
    for room in range(200):
        alarm.place(room)
        has.append(alarm.deadline != NEVER)
        assert alarm.deadline == NEVER or 100 <= alarm.deadline <= 300
    assert 80 <= sum(has) <= 120
    env = FireLab3DEnv(level=2, task="lockdown", realistic_bg=False)
    skills = Skills(env)
    try:
        env.reset(seed=1)  # room 1: the alarm sounds at tick 129
        skills.start()
        session = Session(skills)
        obs = session.observe()
        assert obs["task"] == "fire" and obs["alarm"] is None
        assert "alarm" not in describe(obs, ["x"]).lower() and "Alarm" not in env.unwrapped._create_variant_specific_description()
        skills.wait(128)
        assert session.observe()["alarm"] is None
        skills.wait(2)
        seen = session.observe()["alarm"]
        assert seen["on"] and seen["deadline"] == 189
    finally:
        env.close()




def test_the_door_waits_for_the_whole_base():
    """A124 (Chinmayi, Dec 1): the door shut on the back of a robot walking out and held it (room 36's reflex ended at
    0.27 with the hold, 0.83 without). The door now shuts only when no part of the base is in the doorway."""
    from fastenough.tasks.fire.agents import reflex
    env = FireLab3DEnv(level=2, task="alarm", realistic_bg=False)
    skills = Skills(env)
    try:
        inner = skills.inner
        x0, x1, y0, y1 = inner.fl.door
        mid = (x0 + x1) / 2
        assert not inner._clear_of_door(mid, y1 + 0.25) and not inner._clear_of_door(mid, y0 - 0.25)
        assert inner._clear_of_door(mid, y1 + 0.35) and inner._clear_of_door(x1 + 0.35, (y0 + y1) / 2)
        env.reset(seed=36)
        skills.start()
        reflex(skills)
        assert skills.score() > 0.8
    finally:
        env.close()


def test_a_slowed_step_takes_the_ticks_an_agent_is_told():
    """A125 (Chinmayi, Dec 1): a step in water took 15 ticks while the agent was told 8, because the last 5 cm were
    closed by halves. A dry step is 4 ticks and a wet one 8, as walk_ticks says."""
    env = FireLab3DEnv(level=2, task="flood", realistic_bg=False)
    skills = Skills(env)
    try:
        env.reset(seed=0)
        skills.start()
        inner = skills.inner
        for wet, told in ((False, 4), (True, 8)):
            inner.flood.wet[:] = wet
            c = skills.cell()
            nb = next(n for n in ((c[0], c[1] + 1), (c[0] - 1, c[1]), (c[0] + 1, c[1]), (c[0], c[1] - 1)) if n in inner.standable())
            since = skills.ticks
            assert skills.walk_ticks([nb]) == told
            assert skills._drive(nb) and skills.ticks - since == told
    finally:
        env.close()
