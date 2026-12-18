"""Tests of people walking in the 3D room (fastenough/tasks/maze/people.py). The fixture starts the simulator once;
skip with -k "not people_env". The rules are held to the grid version in fastenough/design/test_people_3d.py.

Run: python -m pytest -p no:cacheprovider -q fastenough/tasks/maze/tests/test_people.py   (PYTHONPATH = repo root)
"""

import pybullet as p
import pytest

from fastenough.tasks.maze.people import PeopleConfig, PeopleLab3DEnv, PeopleSession, PeopleSkills, Walkers, run_command
from fastenough.tasks.maze.people_rooms import make_room


def ticking(game):
    return lambda cell, last: game.tick(cell if last else None)


def test_the_robot_stands_2_ticks_when_the_next_square_is_taken_and_a_contact_is_counted_by_squares():
    room = make_room(0)
    game = Walkers(room)
    door = min(room.maze.doors, key=lambda d: room.maze.walk[room.robot][d])
    assert run_command(game, ("home", door), ticking(game)) == "ok" and game.t == 4 * room.maze.walk[room.robot][door]
    # a square a person stands on: the robot does not step in; it waits in steps of wait_ticks
    front = room.maze.front[door]
    taken = next((t for t in range(1, 400) if front in room.crowd.at[t] and front in room.crowd.at[t + 4]), None)
    if taken is not None:
        game = Walkers(room)
        game.t, game.robot = taken, door
        for _ in range(2):
            game.tick()  # the built-in wait is 2 ticks
        assert game.t == taken + 2 and game.robot == door
    # a contact: the robot stands where a person steps in
    cell, ticks = next(iter(room.crowd.into.items()))
    game = Walkers(room)
    game.t, game.robot = ticks[0] - 1, cell
    game.tick()
    assert game.contacts == ticks.count(ticks[0]) >= 1 and game.points() == 0 and not game.over()  # two people on one tick: two contacts


@pytest.fixture(scope="module")
def skills():
    env = PeopleLab3DEnv(people_config=PeopleConfig(), realistic_bg=False)
    env.reset(seed=0)
    yield PeopleSkills(env)
    env.close()


def test_people_env_rooms_0_to_2_build_with_six_people_moved_as_the_timelines_say(skills):
    inner = skills.inner
    for number in range(3):
        skills.env.reset(seed=number)
        skills.start()
        room, obs = skills.game.people_room, skills.observe()
        assert room.people == make_room(number).people and len(obs["people"]) == 6 and obs["contacts"] == 0
        assert inner.game.follower is None and p.getBasePositionAndOrientation(inner._cart_id, physicsClientId=inner.physics_client_id)[0][2] < 0  # pylint: disable=protected-access
        skills.do(("wait", 7))
        for n, body in enumerate(inner._walker_ids[:6]):  # pylint: disable=protected-access
            cell = room.crowd.walks[n][0][7]
            pos = p.getBasePositionAndOrientation(body, physicsClientId=inner.physics_client_id)[0]
            assert (cell is None and pos[2] < 0) or (pos[0], pos[1]) == pytest.approx(inner.plan.centre(cell))


def test_people_env_a_run_ends_at_tick_500_only_and_the_session_charges_an_illegal_command(skills):
    skills.env.reset(seed=1)
    skills.start()
    session = PeopleSession(skills)
    assert session.menu()[-1] == ("wait", 10) and ("home", skills.room.maze.doors[0]) in session.menu()
    assert session.do(("fetch", 99)).reason.startswith("illegal") and skills.ticks == 1
    while not skills.over:
        session.do(session.menu()[0])
    assert skills.ticks == 500 and skills.game.t == 500 and 0 <= skills.score() <= 1
