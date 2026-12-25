"""The hidden room's tick rules (fastenough/tasks/maze/cupboard.py) held to the grid version (cupboard_grid.py),
command by command, with the grid version's players; and the 3-room check in the simulator (-k "not simulator" skips it).

Run: python -m pytest -p no:cacheprovider -q fastenough/design/test_cupboard_3d.py   (PYTHONPATH = repo root)
"""

import pytest

from fastenough.design import cupboard_rooms
from fastenough.design.cupboard_grid import do, observe, over, start, unfair_truth
from fastenough.design.cupboard_players import built_simple, fair_simple, random_play, short_rule
from fastenough.design.cupboard_search import search_player
from fastenough.tasks.maze import cupboard_rooms as rooms
from fastenough.tasks.maze.cupboard import Hidden
from fastenough.tasks.maze.rules import run_command

STATUS = {"ok": "ok", "caught": "caught", "blocked": "blocked", "over": "ok"}


def side_by_side(room, player):
    """Play `player` on the grid version and give each command to the tick rules too; the states must agree after
    every command, and so must the observations before it. Returns the number of commands."""
    mine = rooms.Room(**{f: getattr(room, f) for f in room.__dataclass_fields__})
    s, game, count = start(room), Hidden(mine), 0
    while not over(s):
        obs = observe(s)
        command = player(obs)
        s = do(s, command)
        status = run_command(game, game.as_maze_command(command), lambda cell, last: game.tick(cell if last else None))
        assert game.state() == tuple(s[1:]), (room.seed, command)
        assert STATUS[status] == ("caught" if s.caught else "blocked" if s.blocked else "ok")
        count += 1
    assert game.over()
    return count


@pytest.mark.parametrize("number", [0, 1, 2])
def test_the_tick_rules_play_every_player_as_the_grid_version_does(number):
    for clock, settings in (("cart", {}), ("cart", {"tie": "NESW"}), ("cart", {"contact": "blocks"}), ("short_run", {})):
        room = cupboard_rooms.make_room(number, clock, **settings)
        for player in (random_play(number), built_simple, fair_simple, short_rule):
            assert side_by_side(room, player) > 0
    room = cupboard_rooms.make_room(number)
    assert side_by_side(room, search_player()) > 0 and side_by_side(room, search_player(truth=unfair_truth(room))) > 0


def test_the_example_room_agrees_and_the_rooms_moved_to_tasks_are_the_grid_versions():
    side_by_side(cupboard_rooms.example_room(tie="NESW"), fair_simple)
    for number in (0, 1, 2):
        mine, theirs = rooms.make_room(number), cupboard_rooms.make_room(number)
        assert {f: getattr(mine, f) for f in mine.__dataclass_fields__} == {f: getattr(theirs, f) for f in theirs.__dataclass_fields__}
        assert mine.full == theirs.full and type(theirs).__module__ == "fastenough.design.cupboard_grid"


def test_simulator_the_3d_room_plays_rooms_0_to_2_as_the_grid_version_does():
    """The 3-room check: random, the reflex rule and the short rule on both worlds, rows held equal on score, ticks,
    caught and every command, and the planner on room 0. Starts the simulator (about 1 minute)."""
    from fastenough.design import cupboard_3d  # pylint: disable=import-outside-toplevel

    how = cupboard_3d.settings_of(cupboard_3d.parser().parse_args([]))
    env, skills = cupboard_3d.open_simulator(how)
    try:
        names = ("random", "reflex", "short")
        board = [cupboard_3d.one_run(n, name, how) for n in range(3) for name in names] + [cupboard_3d.one_run(0, "planner", how)]
        sim = [cupboard_3d.one_run(n, name, how, skills=skills) for n in range(3) for name in names] + [cupboard_3d.one_run(0, "planner", how, skills=skills)]
    finally:
        env.close()
    equal, differ = cupboard_3d.compare(board, sim)
    assert not differ and equal == 10, differ


def test_the_planner_made_to_wait_stands_before_every_plan_and_only_the_planner_is_made_to_wait():
    """--wait N: the robot gives ("wait", N) through the grid rules before every plan (cupboard_thinking.charged, mode
    "stand", per "plan"); the row carries the wait; the plain planner's row has wait 0; the reflex rule cannot be made to wait."""
    from fastenough.design import cupboard_3d  # pylint: disable=import-outside-toplevel

    how = cupboard_3d.settings_of(cupboard_3d.parser().parse_args([]))
    row = cupboard_3d.one_run(0, "planner", how, wait=5)
    commands = row["command_list"].split()
    assert row["wait"] == 5 and commands[0] == "wait:5" and commands.count("wait:5") >= 2, commands
    assert cupboard_3d.one_run(0, "reflex", how)["wait"] == 0
    with pytest.raises(ValueError):
        cupboard_3d.one_run(0, "reflex", how, wait=5)


def test_the_search_step_counter_changes_no_decision_and_counts_the_same_twice():
    """cupboard_search.STEPS (Dec 18): the planner's and the cheat planner's rows on rooms 0 to 2 are the stored ones
    (results/maze_3d/cupboard_board_rooms_0.csv) on score, ticks, caught and every command with the counter on; the
    counts are positive and the same on two runs; a player that does not search counts 0."""
    from pathlib import Path  # pylint: disable=import-outside-toplevel

    from fastenough.design import cupboard_3d  # pylint: disable=import-outside-toplevel

    how = cupboard_3d.settings_of(cupboard_3d.parser().parse_args([]))
    stored = [row for row in cupboard_3d.read(Path(cupboard_3d.__file__).parent / "results/maze_3d/cupboard_board_rooms_0.csv")
              if int(row["room"]) < 3 and row["player"] in ("planner", "cheat_planner")]
    first = [cupboard_3d.one_run(n, name, how) for n in range(3) for name in ("planner", "cheat_planner")]
    second = [cupboard_3d.one_run(n, name, how) for n in range(3) for name in ("planner", "cheat_planner")]
    equal, differ = cupboard_3d.compare(stored, first)
    assert not differ and equal == 6, differ
    for a, b in zip(first, second):
        assert a["steps_total"] >= a["steps_max"] > 0 and a["plans"] > 0, a
        assert (a["plans"], a["steps_max"], a["steps_total"]) == (b["plans"], b["steps_max"], b["steps_total"])
    assert cupboard_3d.one_run(0, "reflex", how)["steps_total"] == 0
