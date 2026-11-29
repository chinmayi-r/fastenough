"""Tests for the wind, flood, people and extinguisher tasks: the rules alone, then in the simulator.

Run: python -m pytest -p no:cacheprovider -q fastenough/tasks/fire/tests/test_more_tasks.py   (PYTHONPATH = repo root)
"""

import dataclasses
import json

import numpy as np
import pytest

import fastenough.tasks.fire
from fastenough.tasks.fire.env import FireLab3DEnv, level_config
from fastenough.tasks.fire.extinguisher import Extinguisher, ExtinguisherRules
from fastenough.tasks.fire.fire import BLOCKED, BURNING, BURNT, FireGrid
from fastenough.tasks.fire.flood import Flood, FloodRules
from fastenough.tasks.fire.interface import Session
from fastenough.tasks.fire.items import BAG, FLOOR, ItemRules, Items
from fastenough.tasks.fire.people import PeopleRules, place_people
from fastenough.tasks.fire.skills import Skills
from fastenough.tasks.fire.text import describe
from fastenough.tasks.fire.wind import Wind, WindRules

NEW = ("wind", "flood", "people", "extinguisher")


# the rules alone


def _grid(seed: int) -> FireGrid:
    g = FireGrid(rng=np.random.default_rng(seed))
    g.reset((8, 7))
    return g


def test_a_wind_of_strength_one_is_the_fire_task_and_a_strong_wind_pushes_the_fire():
    plain, calm, east = _grid(1), _grid(1), _grid(1)
    for _ in range(150):
        plain.step()
        calm.step((1.0, 1.0, 1.0, 1.0))
        east.step((4.0, 0.25, 1.0, 1.0))
    assert (plain.state == calm.state).all()
    cols = np.argwhere(east.state == BURNING)[:, 0]
    assert cols.mean() > 8.5  # the fire moved east of where it started


def test_wet_cells_never_catch_fire():
    g, wet = _grid(2), np.zeros((16, 15), dtype=bool)
    wet[9:, :] = True
    for _ in range(300):
        g.step(wet=wet)
    assert not (g.state[9:, :] == BURNING).any() and (g.state[:9, :] == BURNING).sum() > 5


@pytest.mark.parametrize("room", range(10))
def test_the_wind_turn_is_hidden_fixed_by_the_room_and_in_range(room):
    a, b = Wind(), Wind()
    a.place(room)
    b.place(room)
    assert (a.first, a.then, a.turn_at) == (b.first, b.then, b.turn_at) and a.first != a.then
    assert WindRules.earliest <= a.turn_at <= WindRules.latest
    before, after = a.seen(a.turn_at - 1), a.seen(a.turn_at)
    assert before["direction"] == a.first and before["turned_at"] is None and not before["turned"]
    assert after["direction"] == a.then and after["turned_at"] == a.turn_at
    assert a.factors(0)[["east", "west", "north", "south"].index(a.first)] == WindRules.strength
    steady = Wind(WindRules(turns=False))
    steady.place(room)
    assert steady.direction(10_000) == steady.first


def test_water_spreads_round_walls_and_fire_and_is_fixed_by_the_room():
    state = np.zeros((16, 15), dtype=np.int8)
    state[5, :] = BLOCKED
    state[7, 7] = BURNING
    floor = [(i, j) for i in range(6, 16) for j in range(15)]
    a, b = Flood(FloodRules(p_spread=0.5)), Flood(FloodRules(p_spread=0.5))
    assert a.place(floor, 4) == b.place(floor, 4)
    for _ in range(60):
        a.step(state)
        b.step(state)
    assert (a.wet == b.wet).all() and a.wet.sum() > 50
    assert not a.wet[5, :].any() and not a.wet[:5, :].any() and not a.wet[7, 7]


def test_a_spray_puts_out_the_square_it_aims_at_for_good_in_the_first_setting():
    ex = Extinguisher(ExtinguisherRules(charges=1, take_ticks=2, spray_ticks=3, reach=2, radius=1, source_burns=False))
    ex.cell = (4, 4)
    state = np.zeros((16, 15), dtype=np.int8)
    state[6:9, 4:7] = BURNING
    assert not ex.start_spray((4, 4), (7, 5))  # not held yet
    assert not ex.start_take((7, 7)) and ex.start_take((5, 5))
    ex.tick(state), ex.tick(state)
    assert ex.held and not ex.start_spray((4, 4), (7, 5))  # 3 cells away: out of reach
    assert ex.start_spray((5, 5), (7, 5))
    for _ in range(3):
        ex.tick(state)
    assert (state[6:9, 4:7] == BURNT).all() and ex.put_out == 9 and ex.charges == 0
    assert not ex.start_spray((5, 5), (7, 5))  # no charges left
    g = FireGrid(rng=np.random.default_rng(0))
    g.reset((7, 5))
    g.state[:] = state
    for _ in range(50):
        g.step()
    assert not (g.state == BURNING).any()  # nothing left to spread from


def test_the_source_keeps_burning_and_the_fire_comes_back():
    """The main setting: a spray over the whole fire leaves its first cell burning, and the floor put out burns again."""
    ex = Extinguisher(ExtinguisherRules(charges=1, take_ticks=1, spray_ticks=1, reach=2, radius=2))
    ex.cell = (7, 5)
    g = FireGrid(rng=np.random.default_rng(0))
    g.reset((7, 5))
    while not 1 < (g.state == BURNING).sum() <= 6:
        g.step()
    lit = int((g.state == BURNING).sum())
    assert (np.abs(np.argwhere(g.state == BURNING) - np.array([7, 5])) <= 2).all()  # all within the spray's square
    assert ex.start_take((7, 5))
    ex.tick(g.state, g.ignition)
    assert ex.start_spray((7, 5), (7, 5))
    ex.tick(g.state, g.ignition)
    assert ex.put_out == lit - 1 and (g.state == BURNING).sum() == 1 and g.state[7, 5] == BURNING
    assert not (g.state == BURNT).any()  # put out is floor again
    for _ in range(300):
        g.step()
    assert (g.state == BURNING).sum() > lit  # it spread again from the source


def test_a_person_goes_alone_and_burns_faster():
    it = Items(ItemRules(count=2, values=(4,)))
    it.place([(0, 0), (5, 5), (9, 9)], room=0)
    it.add_people(PeopleRules(value=10.0, drain=0.1, pick_ticks=3), [(1, 1)])
    assert it.is_person(2) and not it.is_person(1) and sum(it.start) == 18.0
    it.burn({it.cells[0], (1, 1)})
    assert it.value[2] == 9.0 and it.value[0] == 4.0 - 0.02 * 4
    assert it.start_pick((1, 1), 2) and it.left == 3
    for _ in range(3):
        it.tick(running=True)
    assert it.with_person() and not it.start_pick(it.cells[0])  # nothing joins a person
    it2 = Items(ItemRules(count=1, values=(4,)))
    it2.place([(0, 0)], room=0)
    it2.add_people(PeopleRules(), [(1, 1)])
    assert it2.start_pick((0, 0), 0)
    for _ in range(10):
        it2.tick(running=True)
    assert it2.where[0] == BAG and not it2.start_pick((1, 1), 1)  # a person goes alone
    cells = place_people(PeopleRules(count=2), [(i, 0) for i in range(10)], room=3)
    assert cells == place_people(PeopleRules(count=2), [(i, 0) for i in range(10)], room=3) and len(set(cells)) == 2


# in the simulator


@pytest.fixture(scope="module")
def fire_env():
    env = FireLab3DEnv(level=2, realistic_bg=False)
    yield env, Skills(env)
    env.close()


@pytest.fixture(scope="module")
def envs():
    made = {t: FireLab3DEnv(level=2, task=t, realistic_bg=False) for t in NEW}
    yield {t: (e, Skills(e)) for t, e in made.items()}
    for e in made.values():
        e.close()


def test_ids_and_settings():
    for t in NEW:
        assert f"firelab/FireLab3D-{t}-v0" in fastenough.tasks.fire.ENV_IDS
        cfg = level_config(2, task=t)
        assert sum(r is not None for r in (cfg.alarm, cfg.glass, cfg.wind, cfg.flood, cfg.people, cfg.extinguisher)) == 1


@pytest.mark.parametrize("room", [0, 7])
def test_every_new_task_keeps_the_fire_tasks_items(fire_env, envs, room):
    env, skills = fire_env
    env.reset(seed=room)
    for t in NEW:
        e, s = envs[t]
        e.reset(seed=room)
        assert s.items.cells[:8] == skills.items.cells and s.items.start[:8] == skills.items.start
        if t in ("people", "extinguisher"):  # the fire there starts the same, and only the robot changes it
            assert (s.fire.state == skills.fire.state).all()


@pytest.mark.parametrize("task", NEW)
def test_the_state_vector_round_trips(envs, task):
    env, skills = envs[task]
    env.reset(seed=2)
    skills.start()
    skills.wait(40)
    inner = skills.inner
    saved = inner._get_obs()  # pylint: disable=protected-access
    before = {o.name: np.array(saved.data[o]) for o in saved}
    skills.wait(60)  # the world moves on
    inner._set_object_states(saved)  # pylint: disable=protected-access
    after = inner._get_obs()  # pylint: disable=protected-access
    assert set(before) == {o.name for o in after}
    assert all(np.allclose(before[o.name], after.data[o]) for o in after)


@pytest.mark.parametrize("task", NEW)
def test_the_observation_text_and_menu(envs, task):
    env, skills = envs[task]
    env.reset(seed=5)
    skills.start()
    session = Session(skills)
    obs = session.observe()
    json.dumps(obs)
    assert obs["task"] == task and obs[task] is not None and obs["api_version"] == "3"
    text = describe(obs, [str(c) for c in session.legal(obs)])
    assert task.capitalize() in text
    assert all(session.check(c) == "" for c in session.legal(obs))


def test_wading_is_slower(envs):
    env, skills = envs["flood"]
    env.reset(seed=1)
    skills.start()
    here = skills.cell()
    goal = (here[0], here[1] + 1)
    dry = skills.walk(lambda c: c == goal)
    skills.flood.wet[goal] = True  # stand in water, then walk one cell back
    wet = skills.walk(lambda c: c == here)
    slow = env.unwrapped._object_centric_env.fl.flood.slow  # pylint: disable=protected-access
    assert dry.done and wet.done and wet.ticks == round(dry.ticks * (slow + 1) / 2)  # half the way in water, half out


def test_a_person_slows_the_robot_and_is_banked_like_an_item(envs):
    env, skills = envs["people"]
    env.reset(seed=0)
    skills.start()
    k = skills.count - 1
    assert skills.items.is_person(k)
    got = skills.get(k)
    assert got.done and skills.items.with_person()
    path = skills.route(skills.safe)
    home = skills.home()
    assert home.done and skills.items.where[k] != FLOOR and skills.score() > 0
    assert home.ticks >= skills.walk_ticks(path) // 2 * 2 - 1  # about twice the dry walk (the walk_ticks estimate)


def test_the_extinguisher_puts_fire_out_in_the_simulator(envs):
    env, skills = envs["extinguisher"]
    env.reset(seed=0)
    skills.start()
    session = Session(skills)
    assert session.do(("take",)).done and skills.extinguisher.held
    while len(skills.fire.burning_cells()) < 3 and not skills.over:
        session.do(("wait", 10))
    source = tuple(skills.fire.ignition)
    assert len(skills.fire.burning_cells()) >= 3
    result = session.do(("spray", source))
    assert result.done and skills.extinguisher.put_out > 0
    assert skills.fire.state[source] == BURNING  # the source never goes out
    near = [c for c in skills.fire.burning_cells() if max(abs(c[0] - source[0]), abs(c[1] - source[1])) <= 2]
    assert near == [source] and not (skills.fire.state == BURNT).any()
    assert session.check(("take",)) != "" and session.check(("spray", (1, 1))) == ""


def test_other_tasks_refuse_the_new_commands(fire_env):
    env, skills = fire_env
    env.reset(seed=0)
    skills.start()
    session = Session(skills)
    assert session.check(("take",)) != "" and session.check(("spray", (3, 3))) != ""
    obs = session.observe()
    assert obs["wind"] is None and obs["flood"] is None and obs["people"] is None and obs["extinguisher"] is None


def test_embers_land_downwind_from_the_winds_own_stream():
    state = np.zeros((16, 15), dtype=np.int8)
    state[2, 7] = BURNING
    w = Wind(WindRules(ember=1.0, jump=3, turns=False))
    w.place(0)
    w.first = "east"
    fire_rng = np.random.default_rng(5)
    before = fire_rng.bit_generator.state
    assert w.throw_embers(state, tick=0) == [(5, 7)] and state[5, 7] == BURNING and w.embers == 1
    assert fire_rng.bit_generator.state == before  # the fire's stream is untouched
    wet = np.zeros_like(state, dtype=bool)
    wet[8, 7] = True
    assert w.throw_embers(state, tick=0, wet=wet) == []  # (5, 7) would throw onto (8, 7), which is wet
    calm = Wind(WindRules(ember=0.0))
    calm.place(0)
    assert calm.throw_embers(state, tick=0) == []  # no embers with ember 0
    side = Wind(WindRules(sideways=0.5, turns=False))
    side.place(0)
    assert sorted(side.factors(0))[:3] == [1 / 3, 0.5, 0.5]


def test_the_extinguisher_can_lie_by_the_start():
    env = FireLab3DEnv(firelab_config=dataclasses.replace(level_config(2, task="extinguisher"),
                                                          extinguisher=ExtinguisherRules(near_start=True)), realistic_bg=False)
    skills = Skills(env)
    for room in range(5):
        env.reset(seed=room)
        skills.start()
        here, ex = skills.cell(), skills.extinguisher.cell
        assert max(abs(here[0] - ex[0]), abs(here[1] - ex[1])) <= 2
    env.close()
