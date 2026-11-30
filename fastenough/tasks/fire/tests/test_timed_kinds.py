"""Tests for the timed task, chunk 12b part 1: the kinds and the deal. The rules alone, no simulator.

Run: python -m pytest -p no:cacheprovider -q fastenough/tasks/fire/tests/test_timed_kinds.py
"""

import pytest

from fastenough.tasks.fire.items import BAG, FLOOR, SAVED, ItemRules, Items
from fastenough.tasks.fire.timed import Timed, TimedRules, cells_away

NEAR = [3] * 8  # every item three cells from the robot's start


def dealt(room: int, away=None, **rules) -> Timed:
    timed = Timed(TimedRules(**rules))
    timed.place(room, NEAR if away is None else away)
    return timed


def test_the_mix_is_dealt_and_fixed_by_the_room():
    deals = []
    for room in range(10):
        a, b = dealt(room), dealt(room)
        assert sorted(a.kinds) == ["bake"] * 3 + ["ferment"] * 2 + ["plain"] * 3 and a.kinds == b.kinds
        assert [c and c.ends(0) for c in a.clocks] == [c and c.ends(0) for c in b.clocks]
        assert (a.swapped, a.unfit) == (0, 0)
        deals.append(tuple(a.kinds))
    assert len(set(deals)) > 5


def test_an_items_draws_do_not_depend_on_the_kind_it_is_dealt():
    a, b = dealt(4, mix=(("bake", 8),)), dealt(4, mix=(("ferment", 8),))
    assert all((a.clocks[k].x[:40] == b.clocks[k].x[:40]).all() for k in range(8))
    assert a.clocks[0].ends(0) != a.clocks[1].ends(0)


def test_a_kind_dealt_too_far_away_swaps_with_a_plain_item_near_enough():
    one = (("bake", 1),)
    k = dealt(0, mix=one).kinds.index("bake")
    far = [14 if q == k else 3 for q in range(8)]  # a bake item must lie within 13 cells: 4 * 13 + 10 <= 180 / 2.8
    moved = dealt(0, far, mix=one)
    assert moved.kinds[k] == "plain" and moved.kinds.count("bake") == 1 and (moved.swapped, moved.unfit) == (1, 0)
    assert dealt(0, [None if q == k else 3 for q in range(8)], mix=one).swapped == 1  # no way to it at all
    stuck = dealt(0, [14] * 8, mix=one)
    assert stuck.kinds[k] == "bake" and (stuck.swapped, stuck.unfit) == (0, 1)
    t = Timed()
    assert t.fits("bake", 13) and not t.fits("bake", 14) and t.fits("ferment", 11) and not t.fits("ferment", 12)
    assert t.fits("plain", None) and t.fits("plain", 99) and not t.fits("keep", None)


def test_cells_away_counts_the_walk_until_the_item_is_in_reach():
    corridor = {(i, 0) for i in range(6)}
    assert cells_away((0, 0), corridor, [(5, 0), (1, 1), (0, 0), (3, 2), (9, 9)]) == [4, 0, 0, None, None]


def test_the_value_follows_the_table():
    timed = dealt(0, mix=(("bake", 1),))
    k, plain = timed.kinds.index("bake"), timed.kinds.index("plain")
    clock = timed.clocks[k]
    rise, hold, burn = (clock.ends(p) for p in range(3))
    assert timed.value(k, 0, 8.0) == 0 and timed.value(plain, 0, 8.0) == timed.value(plain, 499, 8.0) == 8.0
    assert timed.value(k, rise / 2, 8.0) == pytest.approx(8.0 * clock.done(rise / 2) ** 2) and 0 < clock.done(rise / 2) < 1
    assert timed.value(k, rise, 8.0) == timed.value(k, hold - 1e-6, 8.0) == 8.0
    middle = (hold + burn) / 2
    assert timed.value(k, middle, 8.0) == pytest.approx(8.0 * (1 - clock.done(middle))) and timed.value(k, burn, 8.0) == 0


def test_the_bag_stops_a_bake_clock_and_not_a_ferment_clock():
    timed, items = dealt(0), Items(ItemRules())
    items.start, items.value, items.where = [5.0] * 8, [1.25] * 8, [BAG] * 8
    bake, ferment = (timed.kinds.index(kind) for kind in ("bake", "ferment"))
    floor = timed.kinds.index("bake", bake + 1)
    items.where[floor] = FLOOR
    timed.tick(60, items)
    assert items.value[bake] == 1.25 and items.value[ferment] == timed.value(ferment, 60, 5.0) != 1.25
    assert items.value[floor] == timed.value(floor, 60, 5.0) != 1.25
    items.where[ferment] = SAVED
    timed.tick(90, items)
    assert items.value[ferment] == timed.value(ferment, 60, 5.0)  # banked: fixed
