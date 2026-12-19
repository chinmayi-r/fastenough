"""Tests of the maze's rules one tick at a time (fastenough/tasks/maze/rules.py). No simulator. The test that holds
these rules to the grid version command by command is fastenough/design/test_maze_3d.py (tasks may not import design).

Run: python -m pytest -p no:cacheprovider -q fastenough/tasks/maze/tests/test_rules.py   (PYTHONPATH = repo root)
"""

from fastenough.tasks.maze.rooms import LAYOUTS, Room, example_room, make_room
from fastenough.tasks.maze.rules import Chase, run_command

A, H = 0, 7


def ticking(game):
    """A step for run_command with no simulator: the game is told of the arrival on the step's last tick."""
    return lambda cell, last: game.tick(cell if last else None)


def test_a_step_is_four_ticks_and_the_cart_steps_every_sixth():
    game = Chase(Room(LAYOUTS["one_ring"], {}, robot=(2, 1), follower=(10, 1), tie="NESW"))
    assert run_command(game, ("wait", 5), ticking(game)) == "ok" and game.state()[:3] == (5, (2, 1), (10, 1))
    run_command(game, ("wait", 1), ticking(game))
    assert game.follower == (9, 1)  # tick 6: the cart's first step
    assert run_command(game, ("go", (4, 1)), ticking(game)) == "ok"
    assert (game.t, game.robot, game.follower) == (14, (4, 1), (8, 1))  # 2 cells, 8 ticks; the cart stepped at 12


def test_a_fetch_stands_ten_ticks_and_the_last_tick_counts():
    room = example_room(tie="NESW")
    game = Chase(room)
    assert run_command(game, ("fetch", A), ticking(game)) == "ok"
    assert (game.t, game.bag, game.robot) == (9 * 4 + 10, (A,), room.items[A][0])
    late = Chase(Room(LAYOUTS["one_ring"], {A: ((2, 1), 2, 0)}, robot=(2, 2), follower=(10, 7), tie="NESW", run_ticks=14))
    assert run_command(late, ("fetch", A), ticking(late)) == "ok" and late.bag == (A,) and late.t == 14
    short = Chase(Room(LAYOUTS["one_ring"], {A: ((2, 1), 2, 0)}, robot=(2, 2), follower=(10, 7), tie="NESW", run_ticks=13))
    assert run_command(short, ("fetch", A), ticking(short)) == "over" and short.bag == () and short.t == 13


def test_caught_loses_the_bag_and_the_strip_banks_on_arrival():
    room = example_room(tie="NESW")
    game = Chase(room)
    run_command(game, ("fetch", A), ticking(game))
    assert run_command(game, ("go", (4, 1)), ticking(game)) == "caught"
    assert game.caught and game.over() and game.bag == () and game.t == 54  # as the grid version's test
    game = Chase(Room(LAYOUTS["one_ring"], {H: ((2, 1), 2, 0)}, robot=(2, 1), follower=(10, 7), tie="NESW"))
    run_command(game, ("fetch", H), ticking(game))
    assert run_command(game, ("go", (0, 1)), ticking(game)) == "ok" and game.home == (H,) and game.bag == ()


def test_blocks_and_robot_first_are_the_rooms_settings():
    game = Chase(Room(LAYOUTS["one_ring"], {}, robot=(5, 1), follower=(7, 1), tie="NESW", contact="blocks"))
    assert run_command(game, ("go", (8, 1)), ticking(game)) == "blocked"
    assert (game.t, game.robot, game.follower) == (8, (6, 1), (7, 1))
    for first, caught in (("follower", True), ("robot", False)):
        game = Chase(Room(LAYOUTS["one_ring"], {}, robot=(5, 1), follower=(3, 1), tie="NESW", first=first))
        run_command(game, ("wait", 8), ticking(game))
        run_command(game, ("go", (6, 1)), ticking(game))
        assert game.caught is caught and game.t == 12


def test_commands_are_refused_as_the_grid_version_refuses_them():
    game = Chase(make_room(0))
    assert game.problem(("go", game.robot)) and game.problem(("fetch", 99)) and game.problem(("wait", 0))
    assert game.problem(("go", game.maze.doors[0])) is None and game.problem("go") and game.problem(("x", 1))
    assert not game.start_pick(game.on_floor()[0])  # not on its cell
