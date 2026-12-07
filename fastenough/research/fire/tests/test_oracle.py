"""The oracle replays rooms exactly and never does worse than its base agents.

Run: python -m pytest -p no:cacheprovider -q fastenough/research/fire/tests/test_oracle.py   (PYTHONPATH = repo root)
"""

import pytest

from fastenough.research.fire.oracle import Oracle


@pytest.mark.parametrize("task", ["fire", "wind", "people"])
def test_a_replay_is_exact_and_the_oracle_is_not_worse_than_its_bases(task):
    oracle = Oracle(task, ("reflex",))
    first = oracle.finish(3, [], "reflex")
    ticks = oracle.skills.ticks
    assert oracle.finish(3, [], "reflex") == first and oracle.skills.ticks == ticks  # the same room twice
    row = oracle.play(3, max_decisions=2)
    assert row["base_score"] == round(first, 4) and row["score"] >= row["base_score"]
    oracle.env.close()


def test_the_fair_oracle_redraws_only_what_is_not_known():
    from fastenough.research.fire.oracle import FairOracle
    oracle = FairOracle("alarm", ("reflex+batch",), samples=2)
    oracle.replay(5, [])
    inner = oracle.skills.inner
    true_deadline, true_draw = inner.alarm.deadline, inner.fire.rng.random()
    oracle.replay(5, [])
    oracle.redraw(5, 0, 0)
    assert inner.fire.rng.random() != true_draw  # the fire's future is redrawn
    r = inner.alarm.rules
    assert r.earliest <= inner.alarm.deadline <= r.latest and inner.alarm.deadline > inner._tick + r.warning
    oracle.replay(5, [])
    assert inner.alarm.deadline == true_deadline  # a replay is the real room again
    inner.alarm.deadline = known = inner._tick + r.warning  # as if the alarm had gone off: its deadline is known
    assert inner.alarm.on(inner._tick)
    oracle.redraw(5, 1, 0)
    assert inner.alarm.deadline == known
    oracle.env.close()


def test_the_fair_oracle_plays_the_real_room_and_saves_its_game(tmp_path):
    import json
    from fastenough.research.fire.compile import PLANNER, build_prompt, render_game, system_for
    from fastenough.research.fire.oracle import FairOracle
    oracle = FairOracle("fire", ("reflex+batch",), samples=1, games=tmp_path)
    row = oracle.play(4, max_decisions=2)
    assert row["score"] == round(oracle.finish(4, [], "reflex+batch"), 4) or row["decisions"] > 0
    game = tmp_path / "room_004_model.jsonl"
    records = [json.loads(line) for line in game.read_text().splitlines()]
    assert records[-1]["score"] == row["score"]
    assert [r for r in records if r["type"] == "thought"][0]["options"]
    assert "expected final score" in render_game(game)
    assert PLANNER in system_for("planner") and PLANNER not in system_for("model")
    assert "games of the planner" in build_prompt("api", "x = 1", "games", teacher="planner")
    oracle.env.close()


def test_the_fair_oracle_redraws_an_unseen_burst_and_keeps_a_seen_one():
    from fastenough.research.fire.oracle import FairOracle
    oracle = FairOracle("burst", ("reflex+batch",), samples=2)
    oracle.replay(1, [])
    flood = oracle.skills.inner.flood
    truth = (flood.leak, flood.start_at)
    drawn = set()
    for k in range(6):
        oracle.replay(1, [])
        oracle.redraw(1, 0, k)
        assert flood.start_at > oracle.skills.inner._tick and not flood.wet.any() and flood.leak in flood.floor
        drawn.add((flood.leak, flood.start_at))
    assert len(drawn - {truth}) > 0  # the future burst is not the real one
    oracle.replay(1, [])
    assert (flood.leak, flood.start_at) == truth  # a replay is the real room again
    oracle.skills.wait(truth[1] + 5 - oracle.skills.ticks)  # after the burst, where and when are known
    oracle.redraw(1, 1, 0)
    assert (flood.leak, flood.start_at) == truth and flood.wet[truth[0]]
    oracle.env.close()


def test_the_fair_oracle_doubts_the_lockdown_alarm_and_stops_doubting_after_its_last_tick():
    from fastenough.research.fire.oracle import FairOracle
    from fastenough.tasks.fire.alarm import NEVER
    oracle = FairOracle("lockdown", ("reflex+batch",), samples=40)
    try:
        oracle.replay(3, [])
        draws = []
        for sample in range(40):
            oracle.redraw(3, 0, sample)
            draws.append(oracle.skills.inner.alarm.deadline)
        assert 8 <= sum(d == NEVER for d in draws) <= 32 and all(d == NEVER or 100 <= d <= 300 for d in draws)
        oracle.replay(3, [("wait", 10)] * 25)
        oracle.redraw(3, 25, 0)
        assert oracle.skills.inner.alarm.deadline == NEVER  # no alarm by tick 250: none can sound in time any more
    finally:
        oracle.env.close()
