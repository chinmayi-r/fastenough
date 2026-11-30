"""Tests for the timed task's planner, chunk 13a: the board and the search that knows every end time. No simulator.

Run: python -m pytest -p no:cacheprovider -q fastenough/tasks/fire/tests/test_timed_planner.py
"""

import numpy as np

from fastenough.tasks.fire.timed import KINDS, Clock, Timed
from fastenough.tasks.fire.timed_planner import START, Board, State, moves, plan

OPEN = {(i, j) for i in range(7) for j in range(4)} - {(3, 1), (3, 2)}  # a 7 by 4 floor with a short wall in it
SAFE = {(i, 3) for i in range(7)}


def board(kinds, cells, values, seed=0, **rules) -> Board:
    timed, rng = Timed(), np.random.default_rng(seed)
    timed.kinds = list(kinds)
    timed.clocks = [Clock(timed.rules.clock, KINDS[kind].lengths, rng.normal(size=256)) if KINDS[kind].phases else None
                    for kind in kinds]
    return Board(OPEN, SAFE, cells, values, timed, **rules)


def every_sequence(b: Board, s: State) -> float:
    """The most that can be banked from s, by trying every command in every state: no cut of any kind."""
    return max([s.saved] + [every_sequence(b, after) for _, after in moves(b, s)])


def test_a_way_is_the_simulators_walk_around_the_wall():
    b = board(["plain"], [(5, 1)], [1.0])
    assert b.way((2, 1), 0) == (12, (4, 0)) and b.way((4, 1), 0) == (0, (4, 1))  # under the wall; already in reach
    assert b.way((2, 1), "home") == (8, (2, 3)) and b.way((2, 3), "home") == (0, (2, 3))
    b.origin, b.offset = (2, 1), (-2, 0)  # the robot starts half a square left of the centre of (2, 1)
    assert b.way(START, 0) == (12, (4, 0)) and b.way(START, "home") == (8, (2, 3))  # a first step down or up: 4 ticks
    b.origin = (0, 0)
    b._ways.clear()  # pylint: disable=protected-access
    assert b.way(START, 0) == (18, (4, 0))  # a first step to the right: 6 ticks, then three squares
    b.origin = (4, 1)
    b._ways.clear()  # pylint: disable=protected-access
    assert b.way(START, 0) == (0, START)  # no step taken: it still stands off the centre
    b.open -= {(3, 0), (3, 3)}  # the wall now runs from side to side
    b._ways.clear()  # pylint: disable=protected-access
    assert b.way((2, 1), 0) is None


def test_the_plan_waits_for_a_bake_item_and_carries_a_ferment_item_while_it_rises():
    b = board(["bake"], [(1, 1)], [5.0])
    risen = b.risen[0]
    assert 40 < risen < 340 and b.u[0][risen] == 5.0 > b.u[0][risen - 1] and b.peak[0][0] == 5.0 and b.peak[0][500] == 0.0
    assert plan(b, State(0, (2, 1))) == (5.0, (("get", 0, "ready"), ("home",)))
    hurried = board(["bake"], [(1, 1)], [5.0], max_ticks=risen)  # the episode ends before the pick could finish
    value, commands = plan(hurried, State(0, (2, 1)))
    assert commands == (("get", 0), ("home",)) and 0 < value < 5.0
    b = board(["ferment"], [(1, 1)], [3.0])
    assert plan(b, State(0, (2, 1))) == (3.0, (("get", 0), ("home", "ready")))  # it rises in the bag, at the strip
    first = dict(moves(b, State(0, (2, 1))))
    assert first[("get", 0)].t == 10 and first[("get", 0)].carry == (0,) and first[("get", 0, "ready")].t == b.risen[0] + 10


def test_the_search_finds_what_trying_every_sequence_finds():
    cells = [(0, 0), (6, 0), (5, 2), (1, 2)]
    for seed in range(40):
        rng = np.random.default_rng([seed, 1])
        kinds = list(rng.permutation(["bake", "bake", "ferment", "plain"]))
        b = board(kinds, cells, [float(v) for v in rng.choice([1, 2, 3, 5, 8], size=4)], seed, max_ticks=int(rng.choice([150, 250, 500])))
        start = State(0, (2, 1))
        value, commands = plan(b, start)
        assert value == every_sequence(b, start)
        s = start
        for command in commands:  # the plan it returns is a real one and banks what it says
            s = dict(moves(b, s))[command]
        assert s.saved == value and s.carry == () and s.fixed == 0.0 and s.load == 0


def test_at_a_decision_every_future_can_list_the_same_commands():
    b = board(["bake", "plain", "ferment"], [(0, 0), (6, 0), (5, 2)], [1.0, 2.0, 3.0])
    s = State(450, (2, 1), gone=0b010, carry=(), fixed=2.0, load=1)
    assert [c for c, _ in moves(b, s)] == [("home",)]  # tick 450: both timed items are worth nothing by now
    assert [c for c, _ in moves(b, s, every=True)] == [("get", 0), ("get", 0, "ready"), ("get", 2), ("get", 2, "ready"),
                                                         ("home",), ("home", "ready")]
