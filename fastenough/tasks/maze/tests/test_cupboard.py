"""Tests of the hidden room in the 3D room (fastenough/tasks/maze/cupboard.py). The fixture starts the simulator once;
skip with -k "not cupboard_env". The rules are held to the grid version in fastenough/design/test_cupboard_3d.py.

Run: python -m pytest -p no:cacheprovider -q fastenough/tasks/maze/tests/test_cupboard.py   (PYTHONPATH = repo root)
"""

import pybullet as p
import pytest

from fastenough.tasks.maze.cupboard import CupboardConfig, CupboardLab3DEnv, CupboardSession, CupboardSkills, Hidden, shelf_beside
from fastenough.tasks.maze.cupboard_rooms import make_room
from fastenough.tasks.maze.rules import run_command


def ticking(game):
    return lambda cell, last: game.tick(cell if last else None)


def test_an_opening_shows_the_content_in_10_ticks_and_a_take_takes_10_more():
    room = make_room(0, tie="NESW")
    game = Hidden(room)
    k = min(room.cupboards, key=lambda k: room.maze.walk[room.robot][room.cupboards[k][0]])
    steps = room.maze.walk[room.robot][room.cupboards[k][0]]
    assert run_command(game, game.as_maze_command(("open", k)), ticking(game)) in ("ok", "caught")
    if not game.caught:
        assert game.t == 4 * steps + 10 and game.seen[k] is room.full[k] and game.bag == ()
        assert game.problem(("open", k)) and (game.problem(("take", k)) is None) == room.full[k]
        if room.full[k]:
            run_command(game, game.as_maze_command(("take", k)), ticking(game))
            assert game.t == 4 * steps + 20 and game.bag == (k,) and game.taken == (k,) and game.problem(("take", k))
    assert shelf_beside(room.maze, room.cupboards[k][0]) not in room.maze.walk


@pytest.fixture(scope="module")
def skills():
    env = CupboardLab3DEnv(cupboard_config=CupboardConfig(settings=(("tie", "NESW"),)), realistic_bg=False)
    env.reset(seed=0)
    yield CupboardSkills(env)
    env.close()


def test_cupboard_env_rooms_0_to_2_build_with_closed_cupboards_beside_the_bay_ends(skills):
    inner = skills.inner
    for number in range(3):
        skills.env.reset(seed=number)
        skills.start()
        room, obs = skills.game.cupboard, skills.observe()
        assert room.cupboards == make_room(number, tie="NESW").cupboards and obs["opened"] == {} and obs["inside"] == []
        assert set(obs) >= {"list", "zones", "chances", "opened", "inside", "clock"} and obs["clock"] == "cart"
        for k, door in enumerate(inner._door_ids):  # pylint: disable=protected-access
            pos = p.getBasePositionAndOrientation(door, physicsClientId=inner.physics_client_id)[0]
            assert (pos[0], pos[1]) == pytest.approx(inner.plan.centre(shelf_beside(room.maze, room.cupboards[k][0]))) and pos[2] > 0
        assert all(p.getBasePositionAndOrientation(b, physicsClientId=inner.physics_client_id)[0][2] < 0 for b in inner._item_ids)  # pylint: disable=protected-access


def test_cupboard_env_an_opening_lowers_the_door_and_shows_the_item_and_the_session_charges_an_illegal_command(skills):
    skills.env.reset(seed=1)
    skills.start()
    inner, room = skills.inner, skills.game.cupboard
    k = min(room.cupboards, key=lambda k: room.maze.walk[room.robot][room.cupboards[k][0]])
    result = skills.do(("open", k))
    if result.done:
        assert result.ticks == 4 * room.maze.walk[room.robot][room.cupboards[k][0]] + 10 and skills.observe()["opened"] == {k: room.full[k]}
        door = p.getBasePositionAndOrientation(inner._door_ids[k], physicsClientId=inner.physics_client_id)[0]  # pylint: disable=protected-access
        item = p.getBasePositionAndOrientation(inner._item_ids[k], physicsClientId=inner.physics_client_id)[0]  # pylint: disable=protected-access
        assert door[2] < 0 and (item[2] > 0) == room.full[k]
    session = CupboardSession(skills)
    assert ("open", k) not in session.menu() or skills.game.caught
    before = skills.ticks
    assert session.do(("take", 99)).reason.startswith("illegal") and skills.ticks == before + (0 if skills.over else 1)
