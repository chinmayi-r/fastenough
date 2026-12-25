"""People walking's tick rules (fastenough/tasks/maze/people.py) held to the grid version (people_grid.py, people_view.py),
command by command and observation by observation, with the grid version's players; and the 3-room check in the
simulator (-k "not simulator" skips it).

Run: python -m pytest -p no:cacheprovider -q fastenough/design/test_people_3d.py   (PYTHONPATH = repo root)
"""

import pytest

from fastenough.design import people_rooms
from fastenough.design.people_grid import do, over, start
from fastenough.design.people_players import built_simple, fair_simple, random_play, short_rule
from fastenough.design.people_search import search_player
from fastenough.design.people_view import observe, unfair_people
from fastenough.tasks.maze import people_rooms as rooms
from fastenough.tasks.maze.people import Walkers, run_command


class Seen:
    """A stand-in for the skills' observe(): the same function on a Walkers, so the two observations can be held equal."""

    def __init__(self, game):
        from fastenough.tasks.maze.people import PeopleSkills  # pylint: disable=import-outside-toplevel
        self.game, self.observe = game, PeopleSkills.observe.__get__(self)  # pylint: disable=no-value-for-parameter


def side_by_side(room, player):
    mine = rooms.Room(**{f: getattr(room, f) for f in room.__dataclass_fields__})
    s, game, count = start(room), Walkers(mine), 0
    seen = Seen(game)
    while not over(s):
        obs = observe(s)
        assert seen.observe() == obs, (room.robot, s.t)
        command = player(obs)
        s = do(s, command)
        status = run_command(game, command, lambda cell, last: game.tick(cell if last else None))
        assert game.state() == tuple(s[1:]), (command, s.t)
        assert status in ("ok", "over")
        count += 1
    assert game.over()
    return count


@pytest.mark.parametrize("number", [0, 1, 2])
def test_the_tick_rules_play_every_player_as_the_grid_version_does(number):
    for settings in ({}, {"tie_in_time": "clear"}, {"first": "robot"}, {"roster_shown": False}, {"look_ahead": 2}):
        room = people_rooms.make_room(number, **settings)
        for player in (random_play(number), built_simple, fair_simple, short_rule):
            assert side_by_side(room, player) > 0
    room = people_rooms.make_room(number)
    assert side_by_side(room, search_player(number)) > 0
    assert side_by_side(room, search_player(number, foresight=True, truth=unfair_people(room))) > 0


def test_the_example_room_agrees_and_the_rooms_moved_to_tasks_are_the_grid_versions():
    side_by_side(people_rooms.example_room(), fair_simple)
    side_by_side(people_rooms.example_room(**people_rooms.PAPER), short_rule)
    for number in (0, 1, 2):
        mine, theirs = rooms.make_room(number), people_rooms.make_room(number)
        assert {f: getattr(mine, f) for f in mine.__dataclass_fields__} == {f: getattr(theirs, f) for f in theirs.__dataclass_fields__}
        assert type(theirs).__module__ == "fastenough.design.people_grid" and mine.crowd.at == theirs.crowd.at
    with pytest.raises(ValueError):
        Walkers(rooms.make_room(0, step_aside=True))


def test_simulator_the_3d_room_plays_rooms_0_to_2_as_the_grid_version_does():
    """The 3-room check: random, the reflex rule and the short rule on both worlds, rows held equal on score, ticks,
    contacts and every command, and the planner on room 0. Starts the simulator (about 2 minutes)."""
    from fastenough.design import people_3d  # pylint: disable=import-outside-toplevel

    how = people_3d.settings_of(people_3d.parser().parse_args([]))
    env, skills = people_3d.open_simulator(how)
    try:
        names = ("random", "reflex", "short")
        board = [people_3d.one_run(n, name, how) for n in range(3) for name in names] + [people_3d.one_run(0, "planner", how)]
        sim = [people_3d.one_run(n, name, how, skills=skills) for n in range(3) for name in names] + [people_3d.one_run(0, "planner", how, skills=skills)]
    finally:
        env.close()
    equal, differ = people_3d.compare(board, sim)
    assert not differ and equal == 10, differ
    assert all(row["ticks"] == 500 for row in sim)


def test_the_planner_made_to_wait_stands_before_every_command_and_only_the_planner_is_made_to_wait():
    """--wait N: the robot gives ("wait", N) through the grid rules before every plan, and this planner plans before
    every command (people_thinking.charged, mode "stand", per "command"), so the commands alternate wait, command, wait,
    command; the row carries the wait; the reflex rule cannot be made to wait."""
    from fastenough.design import people_3d  # pylint: disable=import-outside-toplevel

    how = people_3d.settings_of(people_3d.parser().parse_args([]))
    row = people_3d.one_run(0, "planner", how, wait=5)
    commands = row["command_list"].split()
    assert row["wait"] == 5 and row["ticks"] == 500 and len(commands) >= 4
    assert all(c == "wait:5" for c in commands[::2]) and all(c != "wait:5" for c in commands[1::2]), commands
    assert people_3d.one_run(0, "reflex", how)["wait"] == 0
    with pytest.raises(ValueError):
        people_3d.one_run(0, "reflex", how, wait=5)


def test_the_search_step_counter_changes_no_decision_and_counts_the_same_twice():
    """people_search.STEPS (Dec 18): the planner's and the cheat planner's rows on rooms 0 to 2 are the stored ones
    (results/maze_3d/people_board_rooms_0.csv) on score, ticks, contacts and every command with the counter on; the
    counts are positive and the same on two runs; a player that does not search counts 0."""
    from pathlib import Path  # pylint: disable=import-outside-toplevel

    from fastenough.design import people_3d  # pylint: disable=import-outside-toplevel

    how = people_3d.settings_of(people_3d.parser().parse_args([]))
    stored = [row for row in people_3d.read(Path(people_3d.__file__).parent / "results/maze_3d/people_board_rooms_0.csv")
              if int(row["room"]) < 3 and row["player"] in ("planner", "cheat_planner")]
    first = [people_3d.one_run(n, name, how) for n in range(3) for name in ("planner", "cheat_planner")]
    second = [people_3d.one_run(n, name, how) for n in range(3) for name in ("planner", "cheat_planner")]
    equal, differ = people_3d.compare(stored, first)
    assert not differ and equal == 6, differ
    for a, b in zip(first, second):
        assert a["steps_total"] >= a["steps_max"] > 0 and a["plans"] > 0, a
        assert (a["plans"], a["steps_max"], a["steps_total"]) == (b["plans"], b["steps_max"], b["steps_total"])
    assert people_3d.one_run(0, "reflex", how)["steps_total"] == 0
