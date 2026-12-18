"""Tests for the capped planner of the timed task (chunk 21). No simulator: the saved rooms are read.

Run: python -m pytest -p no:cacheprovider -q fastenough/design/test_timed_anytime.py
"""

from fastenough.design.timed_anytime import Capped, one
from fastenough.design.timed_grid import load, play, reflex, shown
from fastenough.tasks.fire.timed_planner import plan


def test_no_cap_is_the_planner_and_a_cap_of_nothing_is_the_reflex():
    assert play(*load(0), Capped(None))[0] == play(*load(0), shown)[0]
    assert play(*load(0), Capped(0))[0] == play(*load(0), reflex)[0]


def test_the_search_stops_at_the_cap_and_never_gets_worse_with_more():
    board, s = load(0)
    spent = []
    values = [plan(board, s, limit=cap, spent=spent)[0] for cap in (0, 1, 3, 10, 100, 1000, None)]
    assert spent[:6] == [0, 1, 3, 10, 100, 1000] and spent[6] > 1000
    assert values == sorted(values) and values[0] == 0.0 and values[-1] == plan(board, s)[0]


def test_a_row_counts_the_decisions_and_the_states():
    room, cap, charge, score, decisions, opened, _, by_reflex = one((0, 3, 10))
    assert (room, cap, charge) == (0, 3, 10) and 0.0 <= score <= 1.0
    assert opened <= 3 * decisions and by_reflex <= decisions
