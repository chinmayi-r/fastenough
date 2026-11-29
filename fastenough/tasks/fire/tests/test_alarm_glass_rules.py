"""Tests for fastenough.tasks.fire.alarm and .glass, the rules alone. No simulator.

Run: python -m pytest -p no:cacheprovider -q fastenough/tasks/fire/tests/test_alarm_glass_rules.py
"""

import pytest

from fastenough.tasks.fire.alarm import Alarm, AlarmRules
from fastenough.tasks.fire.glass import Glass, GlassRules


@pytest.mark.parametrize("room", range(20))
def test_the_deadline_is_in_range_and_fixed_by_the_room(room):
    a, b = Alarm(), Alarm()
    a.place(room)
    b.place(room)
    assert a.deadline == b.deadline and AlarmRules.earliest <= a.deadline <= AlarmRules.latest


def test_the_deadline_is_hidden_until_the_alarm_sounds():
    a = Alarm(AlarmRules(earliest=100, latest=100, warning=30))
    a.place(0)
    assert a.sounds_at == 70
    quiet, loud = a.seen(69), a.seen(70)
    assert not quiet["on"] and quiet["deadline"] is None and quiet["ticks_to_deadline"] is None
    assert loud["on"] and loud["deadline"] == 100 and loud["ticks_to_deadline"] == 30
    assert quiet["earliest"] == 100 and quiet["latest"] == 100 and quiet["warning"] == 30  # the rules are public
    assert not a.passed(99) and a.passed(100) and not a.seen(100)["door_open"]


def test_the_end_effect_leaves_the_door_open_and_bad_rules_are_refused():
    a = Alarm(AlarmRules(effect="end"))
    a.place(1)
    assert a.seen(a.deadline)["door_open"]
    with pytest.raises(AssertionError):
        AlarmRules(earliest=300, latest=100)
    with pytest.raises(AssertionError):
        AlarmRules(effect="flood")


def test_glass_placement_is_fixed_by_the_room_and_stays_on_the_floor_given():
    floor = [(i, j) for i in range(10) for j in range(5)]
    g1, g2 = Glass(), Glass()
    g1.place(floor, 7)
    g2.place(floor, 7)
    assert g1.placed == g2.placed and len(g1.cells) == GlassRules.count and g1.cells <= set(floor)
    small = Glass()
    small.place(floor[:3], 7)
    assert small.cells == set(floor[:3])


def test_only_stepping_onto_glass_hurts():
    g = Glass(GlassRules(damage=15.0))
    g.cells = {(2, 2)}
    assert g.entered((1, 2), (2, 2)) == 15.0  # onto it
    assert g.entered((2, 2), (2, 2)) == 0.0  # standing on it
    assert g.entered((2, 2), (3, 2)) == 0.0  # off it
    assert g.entered((3, 2), (2, 2)) == 15.0 and g.steps_on == 2  # back on


def test_a_sweep_takes_its_ticks_and_clears_one_cell_in_reach():
    g = Glass(GlassRules(sweep_ticks=3))
    g.cells = {(2, 2), (5, 5)}
    assert not g.start_sweep((0, 0))  # nothing in reach
    assert not g.start_sweep((1, 1), (5, 5))  # that one is not in reach
    assert g.start_sweep((1, 1)) and g.job == (2, 2)
    assert not g.start_sweep((1, 1))  # one at a time
    g.tick()
    g.tick()
    assert (2, 2) in g.cells
    g.tick()
    assert g.cells == {(5, 5)} and g.job is None and g.swept == 1


def test_the_doorway_cells_come_first():
    floor = [(i, j) for i in range(10) for j in range(5)]
    g = Glass(GlassRules(count=5))
    g.place(floor, 3, first=[(7, 5), (8, 5)])
    assert {(7, 5), (8, 5)} <= g.cells and len(g.cells) == 5
