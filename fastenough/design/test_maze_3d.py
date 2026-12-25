"""The maze's rules one tick at a time (fastenough/tasks/maze/rules.py) held to the grid version (maze_grid.py),
command by command, with the players of the grid version. No simulator here: the 3D room itself is held to the grid
version by fastenough/tasks/maze/tests/test_maze_env.py and by the 3-room check of maze_3d.py.

Run: python -m pytest -p no:cacheprovider -q fastenough/design/test_maze_3d.py   (PYTHONPATH = repo root)
"""

import pytest

from fastenough.design import maze_rooms
from fastenough.design.maze_fast_cart import fast_cart_rule
from fastenough.design.maze_grid import do, observe, over, start
from fastenough.design.maze_players import built_simple, fair_simple, random_play
from fastenough.design.maze_search import search_player
from fastenough.tasks.maze import rooms
from fastenough.tasks.maze.rules import Chase, run_command

STATUS = {"ok": "ok", "caught": "caught", "blocked": "blocked", "over": "ok"}


def ticking(game):
    return lambda cell, last: game.tick(cell if last else None)


def side_by_side(room, player):
    """Play `player` on the grid version and give each command to the tick rules too; the states must agree after
    every command. Returns the number of commands."""
    s, game, count = start(room), Chase(rooms.Room(**{f: getattr(room, f) for f in room.__dataclass_fields__})), 0
    while not over(s):
        command = player(observe(s))
        s = do(s, command)
        status = run_command(game, command, ticking(game))
        assert game.state() == (s.t, s.robot, s.follower, s.bag, s.home, s.caught, s.blocked), (room.seed, command)
        assert STATUS[status] == ("caught" if s.caught else "blocked" if s.blocked else "ok")
        count += 1
    assert game.over()
    return count


@pytest.mark.parametrize("number", [0, 1, 2])
def test_the_tick_rules_play_every_player_as_the_grid_version_does(number):
    for settings in ({}, {"follower_ticks": 5}, {"tie": "NESW"}, {"contact": "blocks"}, {"first": "robot"}):
        room = maze_rooms.make_room(number, **settings)
        for player in (random_play(number), built_simple, fair_simple, fast_cart_rule):
            assert side_by_side(room, player) > 0
    assert side_by_side(maze_rooms.make_room(number), search_player) > 0


def test_the_example_room_and_a_room_with_no_cart_agree_too():
    side_by_side(maze_rooms.example_room(tie="NESW"), fair_simple)
    side_by_side(maze_rooms.make_room(0, follower=False), random_play(0))


def test_the_rooms_moved_to_tasks_are_the_rooms_the_grid_version_had():
    """maze_rooms now hands back the grid version's Room built from tasks/maze/rooms.py; the fields are the same."""
    for number in (0, 1, 2, 100, 149):
        mine, theirs = rooms.make_room(number), maze_rooms.make_room(number)
        assert type(theirs).__module__ == "fastenough.design.maze_grid" and type(mine).__module__ == "fastenough.tasks.maze.rooms"
        assert {f: getattr(mine, f) for f in mine.__dataclass_fields__} == {f: getattr(theirs, f) for f in theirs.__dataclass_fields__}
    assert rooms.example_room().items == maze_rooms.example_room().items


def test_simulator_the_3d_room_plays_rooms_0_to_2_as_the_grid_version_does():
    """The 3-room check: every player on both worlds, rows held equal on score, ticks, caught and every command.
    Starts the simulator (about 1 minute, most of it the two search players). Skip with -k "not simulator"."""
    from fastenough.design import maze_3d  # pylint: disable=import-outside-toplevel

    how = {"follower_ticks": 6, "called": 4, "bag": 3, "follower": True, "settings": {"tie": "random", "first": "follower", "contact": "ends"}}
    env, skills = maze_3d.open_simulator(how)
    try:
        board = [maze_3d.one_run(n, name, how) for n in range(3) for name in ("random", "reflex", "fast_cart")]
        sim = [maze_3d.one_run(n, name, how, skills=skills) for n in range(3) for name in ("random", "reflex", "fast_cart")]
        board.append(maze_3d.one_run(0, "planner", how))
        sim.append(maze_3d.one_run(0, "planner", how, skills=skills))
    finally:
        env.close()
    equal, differ = maze_3d.compare(board, sim)
    assert not differ and equal == 10, differ
    assert all(row["ticks"] == 500 or row["caught"] for row in sim) and {row["world"] for row in sim} == {"simulator"}


def test_the_search_step_counter_changes_no_decision_and_counts_the_same_twice():
    """maze_search.STEPS (Dec 18): the planner's and the cheat planner's rows on rooms 0 to 2 are the stored ones
    (results/maze_3d/maze_cart6_board_rooms_0.csv) on score, ticks, caught and every command with the counter on; the
    counts are positive and the same on two runs; a player that does not search counts 0."""
    from fastenough.design import maze_3d  # pylint: disable=import-outside-toplevel
    from pathlib import Path  # pylint: disable=import-outside-toplevel

    how = maze_3d.settings_of(_defaults())
    stored = [row for row in maze_3d.read(Path(maze_3d.__file__).parent / "results/maze_3d/maze_cart6_board_rooms_0.csv")
              if int(row["room"]) < 3 and row["player"] in ("planner", "cheat_planner")]
    first = [maze_3d.one_run(n, name, how) for n in range(3) for name in ("planner", "cheat_planner")]
    second = [maze_3d.one_run(n, name, how) for n in range(3) for name in ("planner", "cheat_planner")]
    equal, differ = maze_3d.compare(stored, first)
    assert not differ and equal == 6, differ
    for a, b in zip(first, second):
        assert a["steps_total"] >= a["steps_max"] > 0 and a["plans"] > 0, a
        assert (a["plans"], a["steps_max"], a["steps_total"]) == (b["plans"], b["steps_max"], b["steps_total"])
    assert maze_3d.one_run(0, "reflex", how)["steps_total"] == 0


def _defaults():
    """maze_3d's default settings, as its command line gives them (it has no parser() of its own)."""
    import argparse  # pylint: disable=import-outside-toplevel

    return argparse.Namespace(follower_ticks=6, tie="random", first_mover="follower", contact="ends", called=4, bag=3, no_follower=False)
