"""Tests for the grid trial of task 8, a delicate object in hand. No simulator: the saved rooms are read.

Run: python -m pytest -p no:cacheprovider -q fastenough/design/test_delicate_grid.py
"""

from fastenough.design import timed_grid
from fastenough.design.delicate_grid import AGENTS, load, reflex_slow
from fastenough.tasks.fire.timed_planner import moves, plan


def test_with_no_cups_the_board_is_the_timed_board():
    plain, s = timed_grid.load(0)
    board, _ = load(0, cups=0)
    assert not board.cups and plan(board, s) == plan(plain, s)
    assert all(len(command) <= 3 and "slow" not in command for command, _ in moves(board, s, every=True))


def test_a_cup_spills_on_a_fast_walk_and_not_on_a_slow_one():
    board, s = load(0, under="none", spill=0.01)
    cup = min(board.cups)
    got = dict(moves(board, s, every=True))[("get", cup)]
    assert got.cups == ((cup, 0, board.start[cup]),) and got.fixed == 0.0 and got.load == 1
    after = dict(moves(board, got, every=True))
    fast, slow = after[("home",)], after[("home", "slow")]
    walked = fast.t - got.t - board.drop
    assert slow.t - got.t - board.drop == 2 * walked and slow.saved == board.start[cup]  # twice as long, nothing lost
    assert abs(fast.saved - max(0.0, board.start[cup] * (1 - 0.01 * walked))) < 1e-9  # 1 % of its best per fast tick
    assert ("get", cup, "slow") not in dict(moves(board, s, every=True))  # no slow walk with no cup in the bag


def test_choosing_the_speed_is_never_worse_than_one_speed_when_all_is_known():
    for under in ("timed", "none"):
        board, s = load(3, under=under, spill=0.02)
        choose = plan(board, s)[0]
        for speed in ("fast", "slow"):
            held, _ = load(3, under=under, spill=0.02)
            held.speed = speed
            assert plan(held, s)[0] <= choose + 1e-9
    board, s = load(0)
    assert reflex_slow(board, s) == timed_grid.reflex(board, s) and set(AGENTS) >= {"reflex", "reflex_slow", "planner"}
