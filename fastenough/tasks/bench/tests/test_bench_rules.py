"""Tests for the falling object's rules one tick at a time (fastenough/tasks/bench/rules.py). No simulator.

The room is the paper design's (rooms.example_room): flask a is item 0, stands over cell (3, 1) and starts to wobble
at tick 99; plain item p is item 5 on cell (3, 4). That these rules equal the grid version's, command by command, is
tested where the grid version lives: fastenough/design/test_bench_3d.py.
Run: venv_kinder\\Scripts\\python.exe -m pytest -p no:cacheprovider -q fastenough/tasks/bench/tests/test_bench_rules.py
"""

import pytest

from fastenough.tasks.bench.rooms import BAG, GONE, RUINED, SAVED, THERE, WASTED, example_room
from fastenough.tasks.bench.rules import Bench

A, P, UNDER_A, ON_P, STRIP = 0, 5, (3, 1), (3, 4), (0, 4)


def at(tick: int, **settings) -> Bench:
    """A run of the example room that has stood still until `tick`."""
    bench = Bench(example_room(**settings))
    for _ in range(tick):
        bench.pass_tick()
    return bench


def passed(bench: Bench, ticks: int) -> Bench:
    for _ in range(ticks):
        bench.pass_tick()
    return bench


def test_a_flask_shows_its_wobble_when_it_begins_and_is_gone_when_it_ends():
    assert at(98).since(A) is None and not at(98).wobbling(A)
    assert at(99).since(A) == 99 and at(99).wobbling(A) and at(108).where[A] == THERE
    gone = at(109)
    assert gone.where[A] == GONE and not gone.wobbling(A) and gone.since(A) == 99
    assert gone.since(P) is None  # a plain item never wobbles


def test_a_pick_takes_the_rooms_pick_ticks_and_a_grab_its_grab_ticks():
    bench = at(20)
    assert bench.start(P, ON_P) and bench.job == P and bench.left == bench.room.pick == 10
    assert passed(bench, 9).where[P] == THERE and passed(bench, 1).where[P] == BAG and bench.tick == 30 and bench.job is None
    bench = at(99)
    assert bench.start(A, UNDER_A) and bench.left == bench.room.grab == 5
    assert passed(bench, 4).where[A] == THERE and passed(bench, 1).where[A] == BAG and (bench.tick, bench.caught) == (104, 1)


def test_a_grab_must_end_inside_the_wobble():
    last = at(104)  # 99 + wobble 10 - grab 5: the last tick a grab may start
    assert last.start(A, UNDER_A) and passed(last, 5).where[A] == BAG and last.tick == 109 and last.caught == 1
    late = at(105)
    assert not late.start(A, UNDER_A) and late.job is None and passed(late, 4).where[A] == GONE


def test_an_early_grab_ruins_the_flask_unless_take_early_is_on():
    early = at(50)
    assert early.start(A, UNDER_A) and passed(early, 5).where[A] == RUINED and early.caught == 0
    assert early.carried() == [A] and passed(early, 100).where[A] == RUINED  # it does not tip in the bag
    allowed = at(50, take_early=True)
    assert allowed.start(A, UNDER_A) and passed(allowed, 5).where[A] == BAG and allowed.caught == 0


def test_a_start_is_refused_from_the_wrong_cell_during_a_job_and_with_a_full_bag():
    bench = at(20)
    assert not bench.start(P, (3, 5)) and not bench.start(A, (4, 1)) and bench.takeable(ON_P) == [P]
    assert bench.start(P, ON_P) and not bench.start(P, ON_P) and not bench.put_down(STRIP)
    full = at(20, bag=1)
    assert full.start(P, ON_P) and passed(full, 10).where[P] == BAG
    assert not full.start(8, (2, 6)) and not full.start(P, ON_P) and full.takeable(ON_P) == []


def test_the_bag_is_put_down_in_no_time_and_only_on_the_strip():
    bench = at(50)
    assert bench.start(A, UNDER_A) and passed(bench, 5).start(P, ON_P) and passed(bench, 10).carried() == [A, P]
    tick = bench.tick
    assert not bench.put_down((1, 4)) and bench.put_down(STRIP) and bench.tick == tick
    assert (bench.where[A], bench.where[P]) == (WASTED, SAVED) and not bench.put_down(STRIP)
    assert bench.saved() == 2 and bench.score() == pytest.approx(2 / 24)


def test_a_job_that_cannot_end_by_the_end_of_the_run_does_nothing_and_no_tick_passes_after_it():
    bench = at(495)
    assert bench.start(P, ON_P) and passed(bench, 20).where[P] == THERE and bench.tick == 500 and bench.over()
    assert not bench.start(8, (2, 6))  # the run is over
    assert bench.where[:5] == [GONE] * 5 and bench.score() == 0
    short = at(96, end=100)  # a grab begun at 99 would end at 104
    assert passed(short, 3).start(A, UNDER_A) and passed(short, 9).where[A] == THERE and short.tick == 100
