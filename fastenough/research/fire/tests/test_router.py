"""Tests for experiments 2, 4 and 5 (TASKS.md section 11): the router (router.py) and the critic (critic.py)."""

import pytest
from pathlib import Path

from fastenough.tasks.fire.programs import audit_program, load_program

PROGRAM = Path(__file__).parents[1] / "results" / "tasks" / "compiled_planner" / "fire" / "policy_round2.py"
EXAMPLE = Path(__file__).parents[3] / "tasks" / "fire" / "examples" / "reflex_program.py"


def test_the_new_rule_sees_a_hazard_appear_the_alarm_a_hit_and_a_failure():
    from fastenough.research.fire.router import news
    base = {"health": 100.0, "alarm": None, "flood": None, "last_result": {"done": True}}
    assert news(None, base) and not news(base, dict(base))
    assert news(base, {**base, "flood": {"wet": [[1, 2]]}})
    assert news({**base, "alarm": {"on": False}}, {**base, "alarm": {"on": True}})
    assert news(base, {**base, "health": 90.0}) and news(base, {**base, "last_result": {"done": False}})


def test_a_router_file_is_audited_like_a_program(tmp_path):
    good, bad = tmp_path / "good.py", tmp_path / "bad.py"
    good.write_text("class Router:\n    def __init__(self, rules):\n        self.t = rules['think_ticks']\n"
                    "    def think(self, obs, proposed):\n        return obs['tick'] == 0\n")
    bad.write_text("import os\nclass Router:\n    def __init__(self, rules):\n        pass\n")
    assert audit_program(good, "Router", ("__init__", "think")) == []
    assert len(audit_program(bad, "Router", ("__init__", "think"))) == 2
    assert load_program(good, "Router", ("__init__", "think")).Router({"think_ticks": 15}).t == 15


@pytest.fixture
def old_give_up(monkeypatch):
    """Sections 12-13's rule: the episode ends when the program gives up (these tests count thinks under it)."""
    import fastenough.research.fire.router as rt
    monkeypatch.setattr(rt, "GIVE_UP_THINKS", False)


def test_never_is_the_program_and_thinking_costs_ticks(old_give_up):
    from fastenough.research.fire.oracle import FairOracle
    from fastenough.research.fire.router import play_room
    from fastenough.tasks.fire.validate import play_rooms
    program = load_program(EXAMPLE)
    planner = FairOracle("fire", ("reflex+batch",), samples=1)
    try:
        never = play_room("fire", program, "never", 4, planner, 15)
        assert never["thinks"] == 0 and never["score"] == play_rooms(EXAMPLE, [4], with_reflex=False)["rooms"]["4"]["score"]
        first = play_room("fire", program, load_program_from_text(), 4, planner, 15)
        assert first["thinks"] == 1 and first["ticks_thinking"] == 15
    finally:
        planner.env.close()


def load_program_from_text():
    import importlib.util
    import tempfile
    path = Path(tempfile.mkdtemp()) / "first.py"
    path.write_text("class Router:\n    def __init__(self, rules):\n        pass\n    def think(self, obs, proposed):\n        return obs['tick'] == 0\n")
    spec = importlib.util.spec_from_file_location("first_router", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_program_that_gives_up_hands_the_decision_to_the_planner_but_not_under_never():
    import importlib.util
    import tempfile
    from fastenough.research.fire.oracle import FairOracle
    from fastenough.research.fire.router import play_room
    path = Path(tempfile.mkdtemp()) / "quits.py"
    path.write_text("class Policy:\n    def __init__(self, rules):\n        pass\n    def decide(self, obs):\n        return None\n")
    spec = importlib.util.spec_from_file_location("quits", path)
    quits = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(quits)
    planner = FairOracle("fire", ("reflex+batch",), samples=1)
    try:
        never = play_room("fire", quits, "never", 4, planner, 15)
        assert never["decisions"] == 0 and never["score"] == 0.0
        new = play_room("fire", quits, "new", 4, planner, 0)
        assert new["thinks"] == new["decisions"] > 0 and new["score"] > 0.0
    finally:
        planner.env.close()


def test_a_model_router_is_charged_and_can_call_the_planner_or_pick_its_own_command(old_give_up):
    from fastenough.research.fire.models import Fake
    from fastenough.research.fire.oracle import FairOracle
    from fastenough.research.fire.router import ModelRouter, play_room
    program = load_program(EXAMPLE)
    planner = FairOracle("fire", ("reflex+batch",), samples=1)
    try:
        act = play_room("fire", program, ModelRouter("model:fake", "declared", 0.5, model=Fake(0)), 4, planner, 15)
        assert act["thinks"] == 0 and act["router_calls"] == act["decisions"] and act["router_ticks"] == 5 * act["decisions"]
        think = play_room("fire", program, ModelRouter("model:fake", "declared", 0.0, model=Fake(1)), 4, planner, 15)
        assert think["thinks"] == think["decisions"] and think["ticks_thinking"] == 15 * think["thinks"]
        own = play_room("fire", program, ModelRouter("self:fake", "declared", 0.0, model=Fake(0)), 4, planner, 15)
        assert own["thinks"] == 0 and own["router"] == "self:fake"
    finally:
        planner.env.close()
