"""Tests for the lock tasks (TASKS.md section 16). One room is built per test module (a few seconds); no network.

Run: venv_kinder\\Scripts\\python.exe -m pytest -p no:cacheprovider -q fastenough/tasks/fire/tests/test_lock.py
"""

import collections

import pytest

import fastenough.tasks.fire  # noqa: F401
from fastenough.tasks.fire.env import FireLab3DEnv
from fastenough.tasks.fire.interface import Session
from fastenough.tasks.fire.lock import KINDS, NOVEL, TRAIN, TRAINING_ROOMS, Facts, Lock, LockRules
from fastenough.tasks.fire.skills import Skills
from fastenough.tasks.fire.text import describe, say

FACTS = Facts(items=(((2, 3), 8.0), ((5, 8), 1.0), ((9, 2), 5.0), ((12, 9), 2.0)), robot=(9, 7), fire=(10, 3), door_row=5)


def test_every_rule_gives_a_number_and_the_two_pools_differ():
    assert len(TRAIN) == len(NOVEL) == 6 and len({k[0] for k in KINDS}) == 12
    values = {name: fn(FACTS) for name, _, fn in KINDS}
    assert values["count_above_2"] == 2 and values["total_value"] == 16 and values["far_total"] == 13
    assert values["nearest_fire"] == 5 and values["near_robot"] == 0 and values["near_minus_far"] == 0
    assert values["best_row_col"] == 5 and values["columns_of_valuable"] == 11 and values["distinct_values"] == 4
    novel_words = ("nearest", "steps", "columns of", "different", "difference")
    assert not any(w in text for _, text, _ in TRAIN for w in novel_words)  # the new kinds use words training never shows


def test_training_rooms_draw_only_training_rules_and_the_knob_sets_the_share():
    for room in TRAINING_ROOMS:
        lock = Lock(LockRules(novel_share=1.0))
        lock.place(room, FACTS, (6, 7))
        assert not lock.novel
    share = {}
    for p in (0.0, 0.5, 1.0):
        n = 0
        rooms = [r for r in range(220) if r not in TRAINING_ROOMS]
        for room in rooms:
            lock = Lock(LockRules(novel_share=p))
            lock.place(room, FACTS, (6, 7))
            n += lock.novel
            assert lock.code == (lock.shown + KINDS[lock.kind][2](FACTS)) % 10
        share[p] = n / len(rooms)
    assert share[0.0] == 0 and share[1.0] == 1 and 0.4 < share[0.5] < 0.6


def test_a_wrong_digit_costs_the_penalty_and_an_attempt_the_right_one_opens():
    lock = Lock(LockRules(entry_ticks=2, penalty_ticks=3, attempts=2))
    lock.place(0, FACTS, (6, 7))
    assert not lock.start((9, 9), lock.code)  # not in reach
    assert lock.start((6, 8), (lock.code + 1) % 10)
    ticks = 0
    while lock.job:
        assert not lock.tick()
        ticks += 1
    assert ticks == 5 and lock.locked and lock.attempts == 1
    assert lock.start((7, 7), lock.code) and not lock.tick() and lock.tick() and not lock.locked
    assert "code" not in lock.seen() and lock.seen()["rule"] == lock.rule


@pytest.fixture(scope="module")
def room():
    env = FireLab3DEnv(level=2, task="lock_n50", realistic_bg=False)
    yield env, Skills(env)
    env.close()


def test_the_door_is_shut_until_the_code_and_the_menu_offers_digits(room):
    env, skills = room
    env.reset(seed=0)
    skills.start()
    s = Session(skills)
    obs = s.observe()
    lk = obs["lock"]
    assert skills.inner.door_closed and lk["locked"] and lk["attempts_left"] == 2 and 0 <= lk["shown"] <= 9
    menu = s.legal(obs)
    assert [c for c in menu if c[0] == "code"] == [("code", d) for d in range(10)]
    far = [i["id"] for i in obs["items"] if i["cell"][1] < lk["partition_row"]]
    assert far and not any(c[0] == "get" and c[1] in far for c in menu)
    text = describe(obs, [say(c, obs) for c in menu])
    assert "Lock: The doorway in the partition" in text and lk["rule"] in text and "K the keypad" in text
    code = skills.inner.lock.code
    wrong = s.do(("code", (code + 1) % 10))
    assert not wrong.done and wrong.reason == "wrong code" and skills.inner.door_closed and s.observe()["lock"]["attempts_left"] == 1
    right = s.do(("code", code))
    assert right.done and not skills.inner.door_closed and not s.observe()["lock"]["locked"]
    assert not any(c[0] == "code" for c in s.legal())
    assert s.check(("code", 3)) == "the door is already open"


def test_the_state_round_trip_keeps_the_lock(room):
    env, skills = room
    env.reset(seed=3)
    skills.start()
    inner = skills.inner
    before = (inner.lock.kind, inner.lock.code, inner.lock.shown, inner.lock.keypad)
    state = inner._get_obs()  # pylint: disable=protected-access
    env.reset(seed=4)
    skills.start()
    inner._set_object_states(state)  # pylint: disable=protected-access
    assert (inner.lock.kind, inner.lock.code, inner.lock.shown, inner.lock.keypad) == before and inner.door_closed


def test_codes_are_spread_over_the_digits(room):
    env, skills = room
    codes = collections.Counter()
    for r in range(40):
        env.reset(seed=r)
        codes[skills.inner.lock.code] += 1
    assert len(codes) >= 8 and max(codes.values()) <= 10
