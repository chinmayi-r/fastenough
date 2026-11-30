"""Tests for the clock of the timed task (fastenough.tasks.fire.timed, chunk 12a). No simulator, no room.

Run: python -m pytest -p no:cacheprovider -q fastenough/tasks/fire/tests/test_timed_clock.py
"""

import math

import numpy as np
import pytest

from fastenough.tasks.fire.timed import Clock, ClockRules, chain, fit, stages

RULES, BAKE = ClockRules(), (120, 40, 20)  # rise, hold, burn


@pytest.fixture(scope="module", name="many")
def many_clocks():
    """20,000 bake clocks at once: the work of every stage, its phase, x, and how many ticks the stage lasts."""
    work, phase_of = stages(BAKE, RULES.gamma)
    x = chain(np.random.default_rng(7).normal(size=(20_000, len(work))), RULES)
    return work, phase_of, x, work * np.exp(x)


def one(room: int) -> Clock:
    return Clock(RULES, BAKE, np.random.default_rng([room, 8]).normal(size=256))


def look(many, p: int, j: int):
    """From the start of stage j to the end of phase p: the true ticks left, the shown range, the work left."""
    work, phase_of, x, dur = many
    last = int(np.flatnonzero(phase_of == p)[-1])
    mu, s = fit(x[:, j], work[j + 1 : last + 1], RULES)
    low, high = dur[:, j] + np.exp(mu - RULES.z * s), dur[:, j] + np.exp(mu + RULES.z * s)
    return dur[:, j : last + 1].sum(axis=1), low, high, work[j : last + 1].sum()


def test_a_stage_is_a_tenth_of_the_work_left_and_the_stages_add_up():
    work, phase_of = stages(BAKE, 0.9)
    for p, length in enumerate(BAKE):
        mine = work[phase_of == p]
        assert math.isclose(mine.sum(), length) and math.isclose(mine[0], length / 10) and mine[-1] < 1
        assert np.allclose(mine[1:-1] / mine[:-2], 0.9)


@pytest.mark.parametrize("room", range(5))
def test_every_end_time_is_fixed_by_the_room_before_the_run(room):
    a, b = one(room), one(room)
    before = [a.ends(p) for p in range(3)]
    for tick in range(0, 600, 7):  # looking changes nothing
        a.shown(tick), a.shown(tick, 2), a.done(tick), a.limits(tick)
    assert before == [a.ends(p) for p in range(3)] == [b.ends(p) for p in range(3)]
    assert before != [one(room + 1).ends(p) for p in range(3)] and before == sorted(before)


def test_the_phases_follow_each_other_and_the_share_done_runs_from_0_to_1():
    c = one(3)
    assert c.phase(0) == 0 and c.done(0) == 0 and math.isclose(c.work_left(0), 120) and math.isclose(c.work_left(0, 2), 180)
    for p in range(3):
        end = c.ends(p)
        assert c.phase(end - 1e-6) == p and c.done(end - 1e-6) > 0.999 and c.phase(end) == p + 1
    shares = [c.done(t) for t in np.linspace(0, c.ends(0) - 1e-6, 200)]
    assert shares == sorted(shares)
    after = c.ends(2) + 1
    assert c.done(after) == 1 and c.work_left(after) == 0 and c.shown(after) == (0, 0) and c.shown(c.ends(0) + 1, 0) == (0, 0)


def test_the_hard_limits_are_never_broken(many):
    _, phase_of, _, dur = many
    for p, length in enumerate(BAKE):
        ratio = dur[:, phase_of == p].sum(axis=1) / length
        assert 1 / RULES.limit <= ratio.min() and ratio.max() <= RULES.limit
    c = one(1)
    for tick in np.linspace(0, c.ends(2) - 0.5, 60):
        for p in range(c.phase(tick), 3):
            (least, most), (low, high) = c.limits(tick, p), c.shown(tick, p)
            assert least <= c.ends(p) - tick <= most and least <= low <= high <= most


def test_the_median_phase_takes_its_nominal_time(many):
    _, phase_of, _, dur = many
    for p, length in enumerate(BAKE):
        assert abs(np.median(dur[:, phase_of == p].sum(axis=1)) / length - 1) < 0.02


def test_the_truth_is_inside_the_shown_range_the_stated_share(many):
    """0.80 on average over the looks. At a single distance it is between 0.77 and 0.82 (clock_math.calibrate), so
    one look is held to 0.04 here and not to the 0.01 of the checklist: A107."""
    _, phase_of, _, _ = many
    inside = []
    for p in range(3):
        for j in range(0, int(np.flatnonzero(phase_of == p)[-1]), 6):
            truth, low, high, _ = look(many, p, j)
            inside.append(((truth >= low) & (truth <= high)).mean())
    assert abs(np.mean(inside) - RULES.cover) < 0.01 and max(abs(share - RULES.cover) for share in inside) < 0.04


def test_the_range_is_the_same_share_of_the_work_left_far_and_near_and_one_look_does_not_settle_it(many):
    _, _, x, _ = many
    shares = []
    for j in (0, 8, 16, 24):  # 120, 52, 22 and 10 ticks of work left in the rise
        truth, low, high, left = look(many, 0, j)
        shares.append((np.median(low) / left, np.median(high) / left))
        assert np.corrcoef(x[:, j], np.log(truth))[0, 1] ** 2 < 0.5  # the slowness now explains under half
    assert np.ptp([a for a, _ in shares]) < 0.03 and np.ptp([b for _, b in shares]) < 0.03
    assert 1.6 < shares[0][1] / shares[0][0] < 2.1  # the high end is about twice the low end


def test_the_clock_shows_what_the_formula_gives_and_nothing_more_at_the_last_stage():
    c = one(2)
    j = 5
    tick = float(c.end[j - 1]) + 0.25 * float(c.end[j] - c.end[j - 1])  # a quarter into stage 5 of the rise
    mu, s = fit(c.x[j], c.work[j + 1 : c.last[0] + 1], RULES)
    known = float(c.end[j]) - tick
    assert c.shown(tick) == pytest.approx((known + math.exp(mu - RULES.z * s), known + math.exp(mu + RULES.z * s)))
    assert c.shown(tick, 2)[1] > c.shown(tick, 1)[1] > c.shown(tick)[1]  # a later milestone is further off
    final = float(c.end[c.last[0] - 1]) + 1e-3  # inside the last stage of the rise: its speed is already seen
    assert c.shown(final)[0] == c.shown(final)[1] == pytest.approx(c.ends(0) - final)
