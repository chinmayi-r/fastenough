"""Tests for the timed task, chunk 12c part 2: what an agent can say. One room is built; room 0 is played three times.

Run: python -m pytest -p no:cacheprovider -q fastenough/tasks/fire/tests/test_timed_ready.py
"""

import math
from pathlib import Path

import pytest

from fastenough.tasks.fire.env import FireLab3DEnv
from fastenough.tasks.fire.interface import Session, split_ready
from fastenough.tasks.fire.items import BAG
from fastenough.tasks.fire.programs import load_program, run_program
from fastenough.tasks.fire.skills import Skills
from fastenough.tasks.fire.text import say


@pytest.fixture(scope="module", name="room")
def timed_room():
    env = FireLab3DEnv(level=2, task="timed", realistic_bg=False)
    yield env
    env.close()


@pytest.fixture(name="session")
def room_0(room):
    room.reset(seed=0)
    return Session(Skills(room))


def test_ready_waits_by_a_rising_item_and_picks_it_at_full_value(session):
    s, timed = session.skills, session.skills.inner.timed
    bake = timed.kinds.index("bake")
    assert session.do(("get", bake)).done and 0 < s.items.value[bake] < s.items.start[bake]  # without the word: too early
    s.env.reset(seed=0)
    s.start()
    risen = math.ceil(timed.clocks[bake].ends(0))  # the first tick at which the item is no longer rising
    assert session.do(("get", bake, "ready")).done and s.items.where[bake] == BAG
    assert s.items.value[bake] == s.items.start[bake] and s.ticks == risen + s.items.rules.pick_ticks


def test_the_menu_keeps_rising_items_and_the_word_is_illegal_anywhere_else(session, monkeypatch):
    s, kinds = session.skills, session.skills.inner.timed.kinds
    obs = session.observe()
    menu = session.legal(obs)
    assert len(menu) == 9 and menu[-1] == ("wait", 10) and sorted(s.live()) == list(range(8))  # all 8, though 5 are worth 0 now
    assert sorted(c for c in menu if c[-1] == "ready") == [("get", k, "ready") for k, kind in enumerate(kinds) if kind == "bake"]
    assert "wait by it until it has risen, then pick it" in say(next(c for c in menu if c[-1] == "ready"), obs)
    plain = kinds.index("plain")
    assert session.check(("get", plain, "ready")) == "" and split_ready(["get", 3, "ready"]) == (("get", 3), True)
    assert all(session.do(bad).reason.startswith("illegal: ") for bad in (("home", "ready"), ("wait", 5, "ready"), ("ready",)))
    assert s.ticks == 3  # one tick each, and nothing else happened
    monkeypatch.setattr(s, "timed", None)  # as in every other task
    assert session.check(("get", plain, "ready")) == 'the word "ready" goes with get, in the timed task'


def test_a_program_written_before_this_task_still_runs_here(session):
    log = run_program(session, load_program(Path(__file__).parents[1] / "examples" / "reflex_program.py"))
    assert log and all(r["error"] == "" and not r["reason"].startswith("illegal") for r in log)
    assert session.skills.score() > 0
