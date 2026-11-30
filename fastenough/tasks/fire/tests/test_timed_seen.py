"""Tests for the timed task, chunk 12c part 1: what an agent sees. Two without a simulator, one room for the last.

Run: python -m pytest -p no:cacheprovider -q fastenough/tasks/fire/tests/test_timed_seen.py
"""

import json

import numpy as np

from fastenough.tasks.fire.env import FireLab3DEnv
from fastenough.tasks.fire.interface import Session
from fastenough.tasks.fire.items import BAG, FLOOR
from fastenough.tasks.fire.skills import Skills
from fastenough.tasks.fire.text import describe, say
from fastenough.tasks.fire.timed import KINDS, Clock, Timed, TimedRules


def one(kind: str, eps, exact: bool = False) -> Timed:
    """One item of `kind` on the clock that the draws `eps` give."""
    timed = Timed(TimedRules(exact=exact))
    timed.kinds, timed.clocks = [kind], [Clock(timed.rules.clock, KINDS[kind].lengths, eps)]
    return timed


def test_the_view_uses_no_later_draw_and_the_twin_shows_the_same_clock_exactly():
    eps = np.random.default_rng(3).normal(size=256)
    mine, twin = one("bake", eps), one("bake", eps, exact=True)
    clock = twin.clocks[0]
    assert (mine.clocks[0].end == clock.end).all() and twin.rules_seen()["exact"] and not mine.rules_seen()["exact"]
    for tick in (0, 20, 60, 110):
        later, j = eps.copy(), clock.stage(tick)
        later[j + 1:] = np.random.default_rng(tick).normal(size=256)[j + 1:]
        other = one("bake", later)
        assert other.clocks[0].ends(2) != clock.ends(2)  # another future
        assert other.seen(0, tick, FLOOR) == mine.seen(0, tick, FLOOR)  # the same view
        a, b = mine.seen(0, tick, FLOOR), twin.seen(0, tick, FLOOR)
        assert {key: a[key] for key in a if key != "ends"} == {key: b[key] for key in b if key != "ends"}
        for q, end in enumerate(b["ends"], start=clock.phase(tick)):
            n = end["ticks"][0]  # the phase is over n ticks from now, and not one tick sooner
            assert end["ticks"] == [n, n] and clock.phase(tick + n) > q >= clock.phase(tick + n - 1)


def test_ranges_are_whole_ticks_inside_the_limits_and_the_limits_always_hold_the_truth():
    inside = []
    for seed in range(300):
        timed = one("ferment", np.random.default_rng(seed).normal(size=256))
        for tick in (0, 40, 90):
            seen = timed.seen(0, tick, BAG)  # a ferment item's clock runs on in the bag
            assert seen["running"] and seen["done"] == round(seen["done"], 2) and seen["ends"][-1]["phase"] == "sour"
            for end in seen["ends"]:
                (low, high), (least, most) = end["ticks"], end["limits"]
                truth = timed.clocks[0].ends(["rise", "hold", "sour"].index(end["phase"])) - tick
                assert all(isinstance(n, int) for n in (low, high, least, most)) and least <= low <= high <= most
                assert least <= truth <= most
                inside.append(low <= truth <= high)
    assert 0.78 <= np.mean(inside) <= 0.90  # the stated share is 0.8; rounding outward to whole ticks adds a little
    assert one("bake", np.zeros(256)).seen(0, 5, BAG) == {"kind": "bake", "running": False, "phase": None, "done": None,
                                                           "rising": False, "ends": []}  # picked: its clock has stopped


def test_the_observation_and_the_text_of_the_timed_room():
    env = FireLab3DEnv(level=2, task="timed", realistic_bg=False)
    try:
        env.reset(seed=0)
        session = Session(Skills(env))
        timed, obs = session.skills.inner.timed, session.observe()
        assert json.loads(json.dumps(obs)) == obs and obs["task"] == "timed" and obs["api_version"] == "3"
        assert obs["timed"] == {"kinds": {kind: {"phases": [list(p) for p in KINDS[kind].phases], "clock_stops": KINDS[kind].stops}
                                          for kind in ("bake", "ferment", "plain")},
                                "range_holds_truth": 0.8, "limit": 2.8, "exact": False}
        assert [i["clock"]["kind"] for i in obs["items"]] == timed.kinds
        assert all(i["clock"]["rising"] == (i["clock"]["kind"] != "plain") and i["clock"]["done"] in (None, 0.0) for i in obs["items"])
        ferment = timed.kinds.index("ferment")
        session.do(("get", ferment))
        obs = session.observe()
        assert obs["items"][ferment]["where"] == "bag" and obs["items"][ferment]["clock"]["running"]
        text = describe(obs, [say(c, obs) for c in session.legal(obs)], session.history)
        assert text.startswith("You control a robot in a room. Items lie on the floor. Some are on a clock")
        assert "burn" not in text.split("Costs:")[0] and "Timed, bake: rise for about 120 ticks, worth its value times the square" in text
        assert "Its clock stops when you bank it: it runs on in your bag." in text and "inside the range about 80 % of the time" in text
        assert f"  in the bag, item {ferment}: worth " in text and ", ferment, in rise, " in text and ", plain;" in text
    finally:
        env.close()
