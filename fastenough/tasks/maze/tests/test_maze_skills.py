"""Tests of the maze room's skills and session (fastenough/tasks/maze/skills.py). The fixture starts the simulator
once (about 15 s); skip with -k "not skills".

Run: python -m pytest -p no:cacheprovider -q fastenough/tasks/maze/tests/test_maze_skills.py   (PYTHONPATH = repo root)
"""

import pytest

from fastenough.tasks.maze.env import MazeConfig, MazeLab3DEnv
from fastenough.tasks.maze.rooms import RULES, make_room
from fastenough.tasks.maze.skills import Session, Skills


@pytest.fixture(scope="module")
def skills():
    env = MazeLab3DEnv(maze_config=MazeConfig(settings=(("tie", "NESW"),)), realistic_bg=False)
    env.reset(seed=0)
    yield Skills(env)
    env.close()


def fresh(skills, number):
    skills.env.reset(seed=number)
    skills.start()
    return skills.observe()


def test_skills_see_what_the_grid_version_shows_and_walk_4_ticks_a_square(skills):
    obs, room = fresh(skills, 0), make_room(0, tie="NESW")
    assert set(obs) == {"tick", "run_ticks", "robot", "follower", "blocked", "bag", "bag_size", "banked", "items", "calls_left",
                        "map", "shelves", "doors", "junctions", "rules"}
    assert (obs["robot"], obs["follower"], obs["map"], obs["calls_left"]) == (room.robot, room.follower, room.rows, 4)
    assert obs["items"] == {k: item[:2] for k, item in room.items.items() if item[2] == 0} and obs["rules"] == {n: getattr(room, n) for n in RULES}
    door = min(room.maze.doors, key=lambda d: room.maze.walk[room.robot][d])
    result = skills.go(door)
    assert result.done and result.ticks == 4 * room.maze.walk[room.robot][door] and skills.cell() == door and skills.ticks == result.ticks
    assert skills.observe()["tick"] == skills.ticks and skills.wait(3) == (3, True, "ok")


def test_skills_a_fetch_walks_then_picks_in_10_ticks_and_the_strip_banks(skills):
    skills.env.reset(seed=0)
    skills.start()
    room = skills.room
    k = min(skills.observe()["items"], key=lambda k: room.maze.walk[room.robot][room.items[k][0]])
    steps = room.maze.walk[room.robot][room.items[k][0]]
    result = skills.fetch(k)
    assert result.ticks == 4 * steps + 10 and result.done and skills.observe()["bag"] == {k: room.items[k][1]}
    back = skills.go(min(room.maze.doors, key=lambda d: room.maze.walk[room.items[k][0]][d]))
    assert back.reason in ("ok", "caught")
    if back.done:
        assert skills.observe()["banked"] == room.items[k][1] and skills.score() == room.items[k][1] / 13
    with pytest.raises(ValueError):
        skills.fetch(k)  # not on the floor
    with pytest.raises(ValueError):
        skills.go(skills.cell())


def test_skills_a_run_ends_caught_or_at_tick_500_and_the_session_charges_an_illegal_command_one_tick(skills):
    fresh(skills, 2)
    session = Session(skills)
    menu = session.menu()
    assert menu[-1] == ("wait", 10) and all(c[0] == "fetch" for c in menu[:4]) and ("go", skills.cell()) not in menu
    assert session.do(("fetch", 99)).reason.startswith("illegal") and skills.ticks == 1
    assert session.do(["go", list(skills.room.maze.doors[0])]).reason in ("ok", "caught")  # lists are accepted
    while not skills.over:
        session.do(("wait", 10))
    assert skills.over and (skills.game.caught or skills.ticks == 500) and len(session.history) >= 3
