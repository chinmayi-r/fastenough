"""Tests for the falling object's skills and session in the 3D room (fastenough/tasks/bench/skills.py). One room is
built (about 3 s). That a command here equals the grid version's, room by room, is tested where the grid version lives:
fastenough/design/test_bench_3d.py.

Run: PYTHONPATH=. python -m pytest -p no:cacheprovider -q fastenough/tasks/bench/tests/test_skills3d.py
"""

import pytest

from fastenough.tasks.bench.env3d import BenchLab3DEnv
from fastenough.tasks.bench.rooms import BAG, FLASK, PLAIN, RUINED, SAVED, SETTINGS, WASTED, nearest
from fastenough.tasks.bench.skills import Session, Skills, legal, play

KEYS = {"tick", "robot", "items", "floor", "strip", "size", "in_bag", "saved", "total", *SETTINGS}


@pytest.fixture(scope="module")
def skills():
    env = BenchLab3DEnv(realistic_bg=False)
    yield Skills(env)
    env.close()


def fresh(skills, number=0):
    skills.env.reset(seed=number)
    skills.start()
    return Session(skills), skills.room, skills.bench


def test_what_an_agent_sees_is_the_grid_versions_dictionary_and_the_menu_offers_legal_commands_only(skills):
    session, room, _ = fresh(skills)
    obs = session.observe()
    assert set(obs) == KEYS and obs["robot"] == room.start and obs["tick"] == 0 and obs["in_bag"] == () and "hidden" not in obs
    assert [i["since"] for i in obs["items"]] == [None] * 10 and obs["items"][0]["range"] == (room.items[0].lo, room.items[0].hi)
    menu = session.menu(obs)
    assert all(legal(obs, c) for c in menu) and ("fetch", 5) in menu and ("grab", 0) in menu and ("grab", 5) not in menu
    assert ("home",) not in menu and menu[-1] == ("wait", 1) and all(c != ("go", room.start) for c in menu)
    assert "hidden" in Session(skills, unfair=True).observe()
    with pytest.raises(ValueError):
        session.do(("fetch", 99))


def test_a_fetch_walks_the_shortest_way_and_picks_in_ten_ticks_and_home_puts_the_bag_down_in_no_time(skills):
    session, room, bench = fresh(skills)
    k = next(k for k, it in enumerate(room.items) if it.kind == PLAIN)
    steps, stand = nearest(room.floor, room.start, room.stands[k])
    result = session.do(("fetch", k))
    assert result.done and result.ticks == 4 * steps + 10 == bench.tick and skills.cell() == stand and bench.where[k] == BAG
    back, _ = nearest(room.floor, stand, room.strip)
    result = session.do(("home",))
    assert result.done and result.ticks == 4 * back and bench.where[k] == SAVED and skills.score() == room.items[k].value / room.total
    assert session.history == [(0, ("fetch", k), 4 * steps + 10), (4 * steps + 10, ("home",), 4 * (steps + back) + 10)]


def test_a_fetch_of_a_flask_stands_until_it_wobbles_and_grabs_in_five_ticks(skills):
    session, room, bench = fresh(skills)
    f = max((k for k, it in enumerate(room.items) if it.kind == FLASK), key=lambda k: room.hidden[k])
    steps, _ = nearest(room.floor, room.start, room.stands[f])
    assert room.hidden[f] > 4 * steps  # it arrives before the wobble, so it stands
    result = session.do(("fetch", f))
    assert result.done and bench.tick == room.hidden[f] + 5 and bench.where[f] == BAG and bench.caught == 1
    assert session.observe()["items"][f]["since"] is None  # no longer on the bench: nothing is shown of its wobble


def test_a_grab_that_is_early_ruins_the_flask_and_a_command_that_changes_nothing_costs_one_tick(skills):
    session, room, bench = fresh(skills)
    f = max((k for k, it in enumerate(room.items) if it.kind == FLASK), key=lambda k: room.hidden[k])
    steps, _ = nearest(room.floor, room.start, room.stands[f])
    assert session.do(("grab", f)).done and bench.tick == 4 * steps + 5 and bench.where[f] == RUINED and bench.caught == 0
    assert session.do(("go", skills.cell())).ticks == 1 and session.do(("home",)).ticks > 1 and bench.where[f] == WASTED
    assert session.do(("home",)).ticks == 1 and bench.tick == 4 * steps + 7 + 4 * nearest(room.floor, room.stands[f][0], room.strip)[0]
    session.do(("wait", 1000))
    assert bench.over() and bench.tick == room.end and skills.over and session.do(("wait", 1)).ticks == 0


def test_play_runs_a_player_to_the_end_and_counts_what_tipped(skills):
    todo = [("fetch", 5), ("home",)]
    game = play(skills.env, skills, 1, lambda obs: todo.pop(0) if todo else None)
    room = skills.room
    assert game.commands[0][1] == ("fetch", 5) and len(game.commands) == 2 and game.ticks == game.commands[-1][2] < room.end
    assert game.score == room.items[5].value / room.total and game.caught == 0 and game.tipped == 5  # every flask tips by the end
