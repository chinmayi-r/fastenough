"""Tests for the timed task, chunk 12d part 2: another future for a clock (the fair oracle's redraw). No simulator.

Run: python -m pytest -p no:cacheprovider -q fastenough/tasks/fire/tests/test_timed_redraw.py
"""

import math

import numpy as np

from fastenough.tasks.fire.items import BAG, FLOOR
from fastenough.tasks.fire.timed import KINDS, Clock, ClockRules, Timed

BAKE = KINDS["bake"].lengths


def draws(seed) -> np.ndarray:
    return np.random.default_rng(seed).normal(size=256)


def test_a_redraw_keeps_the_past_and_what_is_shown_and_gives_another_future():
    clock, tick = Clock(ClockRules(), BAKE, draws(1)), 50
    j, end = clock.stage(tick), clock.end.copy()
    shown = [clock.shown(tick, p) for p in range(3)], clock.done(tick), clock.limits(tick, 2)
    clock.redraw(tick, draws(2))
    assert (clock.end[: j + 1] == end[: j + 1]).all() and (clock.end[j + 1:] != end[j + 1:]).all()
    assert ([clock.shown(tick, p) for p in range(3)], clock.done(tick), clock.limits(tick, 2)) == shown
    assert np.abs(clock.x).max() <= math.log(clock.rules.limit)
    again = Clock(ClockRules(), BAKE, draws(1))
    again.redraw(tick, draws(2))
    assert (again.end == clock.end).all()  # a future is fixed by its draws


def test_redrawn_futures_follow_the_law_the_shown_range_states():
    real, drawn = [], []
    for seed in range(1500):
        clock, tick = Clock(ClockRules(), BAKE, draws([seed, 0])), 30 + seed % 60
        if clock.phase(tick) > 0:
            continue
        low, high = clock.shown(tick, 2)
        real.append(low <= clock.ends(2) - tick <= high)
        clock.redraw(tick, draws([seed, 1]))
        drawn.append(low <= clock.ends(2) - tick <= high)
    assert len(real) > 1000 and abs(np.mean(real) - 0.8) < 0.04 and abs(np.mean(drawn) - 0.8) < 0.04


def test_only_running_clocks_are_redrawn():
    timed = Timed()
    timed.kinds = ["bake", "bake", "ferment", "plain"]
    timed.clocks = [Clock(timed.rules.clock, KINDS[kind].lengths, draws(k)) if kind != "plain" else None
                    for k, kind in enumerate(timed.kinds)]
    ends = [c.ends(2) if c else None for c in timed.clocks]
    timed.redraw(20, [FLOOR, BAG, BAG, FLOOR], [0, 5])  # item 1 was picked: a bake clock stops in the bag
    now = [c.ends(2) if c else None for c in timed.clocks]
    assert now[0] != ends[0] and now[1] == ends[1] and now[2] != ends[2] and now[3] is None
