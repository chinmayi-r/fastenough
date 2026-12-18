"""Tests for fastenough.tasks.fire.planner (chunk 6a): the counted search is the rule check's, and the board built in the simulator is too.

One 6-item room is built (about 6 s); 6 items keep each plan at a few hundredths of a second.
Run: venv_kinder\\Scripts\\python.exe -m pytest -p no:cacheprovider -q fastenough/tasks/fire/tests/test_planner.py
"""

import math

import pytest

import fastenough.tasks.fire  # noqa: F401
from fastenough.tasks.fire import gate
from fastenough.tasks.fire.agents import GateSkills
from fastenough.tasks.fire.env import FireLab3DEnv
from fastenough.tasks.fire.planner import plan
from fastenough.tasks.fire.skills import Skills

RULES = {"values": (1, 2, 3, 5, 8), "layout": "one_wide", "clearance": True, "reach": 1, "bag": True, "hp_loss": 2.0}
SIX = gate.Task(items=6, **RULES)


@pytest.fixture(scope="module")
def robot():
    env = FireLab3DEnv(level=2, num_items=6, realistic_bg=False)
    yield env, Skills(env)
    env.close()


@pytest.mark.parametrize("room", range(10))
def test_the_counted_search_gives_the_rule_checks_plan(room):
    board = GateSkills(gate.make_world(SIX, room))
    world, state = board.believe()
    value, actions, steps = plan(world, state)
    assert (value, actions) == gate.plan(world, state)
    assert steps > 0 and plan(world, state)[2] == steps  # the count is a property of the search, not of the machine


def test_a_plan_without_fire_crossing_has_no_such_action_and_is_worth_no_more():
    crossed = 0
    for room in range(10):
        world, state = GateSkills(gate.make_world(SIX, room)).believe()
        free_value, free_actions, _ = plan(world, state)
        value, actions, _ = plan(world, state, cross_fire=False)
        assert all(cross is False for _, _, cross in actions) and value <= free_value
        crossed += any(cross for _, _, cross in free_actions)
    assert crossed > 0  # the setting matters: some unrestricted plans do cross fire


def test_a_guarded_plan_banks_after_every_pick_and_is_worth_no_less_than_the_reflex_on_the_forecast():
    for room in range(10):
        world, state = GateSkills(gate.make_world(SIX, room)).believe()
        value, actions, _ = plan(world, state, cross_fire=False, max_bag=1)
        kinds = [kind for kind, _, _ in actions]
        assert all(a != b for a, b in zip(kinds, kinds[1:])) and (not kinds or kinds[0] == "get")  # get, home, get, home, ...
        assert value <= plan(world, state, cross_fire=False)[0]
        believed_reflex = gate.State(world.start)
        gate.run_reflex(world, believed_reflex)
        assert value >= believed_reflex.saved - 1e-9  # the reflex's own sequence is among the plans searched


def test_a_cautious_forecast_has_the_fire_arriving_sooner(robot):
    env, skills = robot
    env.reset(seed=1)
    skills.start()
    (plain, _), (wary, _) = skills.believe(), skills.believe(1.5)
    later = [c for c, lit in plain.burn.items() if lit > 0]
    assert all(wary.burn[c] <= plain.burn[c] for c in later) and any(wary.burn[c] < plain.burn[c] for c in later)
    assert wary.t_end <= plain.t_end
    board = GateSkills(gate.make_world(SIX, 1))
    assert board.believe(1.5)[0].burn == wary.burn and board.believe()[0].burn == plain.burn  # the two bodies agree


def test_the_copy_also_holds_at_eight_items():
    world, state = GateSkills(gate.make_world(gate.Task(items=8, **RULES), 0)).believe()
    value, actions, steps = plan(world, state)
    # Changed Dec 18 2026: 586 steps until then. With a walk counted as the room plays it (the start half a cell beside
    # the centre, health tick by tick) the same search opens 576 states in room 0. Still the same on any machine. The
    # frozen cost of a search step (clock.SECONDS_PER_STEP, A83) was measured on the old counts and is not changed.
    assert (value, actions) == gate.plan(world, state) and steps == 576


@pytest.mark.parametrize("room", range(3))
def test_the_simulators_board_is_the_rule_checks_forecast(robot, room):
    env, skills = robot
    board = GateSkills(gate.make_world(SIX, room))
    env.reset(seed=room)
    skills.start()
    for wait in (0, 60, 60):  # at tick 0, 60 and 120, the robot standing still in both worlds
        skills.wait(wait)
        board.wait(wait)
        (ws, ss), (wb, sb) = skills.believe(), board.believe()
        now = skills.ticks
        assert now == board.ticks == sb.t == ss.t and (ss.pos, ss.hp, ss.taken) == (sb.pos, sb.hp, sb.taken)
        assert ws.open == wb.open and ws.safe == wb.safe and ws.cells == wb.cells and ws.t_end == wb.t_end
        assert {c for c, lit in ws.burn.items() if lit <= now} == {c for c, lit in wb.burn.items() if lit <= now}
        assert {c: lit for c, lit in ws.burn.items() if lit > now} == {c: lit for c, lit in wb.burn.items() if lit > now}
        for t in (now, now + 40, now + 200):  # item values now and later
            assert [gate.value(ws, k, t) for k in range(6)] == pytest.approx([gate.value(wb, k, t) for k in range(6)])
        assert plan(ws, ss) == plan(wb, sb) and not math.isinf(ws.t_end)
        assert ss.xy == pytest.approx(gate.point(sb))  # the room's base stands where the rule check says it does


def test_the_rule_check_starts_where_the_room_puts_the_base_and_steps_as_far(robot):
    """gate.HOME_XY and gate.BASE_STEP are written out in gate.py, which knows nothing of the simulator: held here."""
    env, skills = robot
    env.reset(seed=0)
    skills.start()
    pose = skills.inner.robot.base.get_pose()
    assert (pose.x, pose.y) == pytest.approx(gate.HOME_XY) and skills.cell() == gate.START
    assert skills.inner.fl.max_base_step == gate.BASE_STEP and gate.point(gate.State(gate.START)) == gate.HOME_XY
    assert gate.GRID.center_of(*gate.START) == pytest.approx(skills.fire.center_of(*gate.START))
