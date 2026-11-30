"""Tests for the timed task, chunk 12d: the fast rules (part 1) and the fair oracle's redraw (part 2).

Run: python -m pytest -p no:cacheprovider -q fastenough/research/fire/tests/test_timed_agents.py   (PYTHONPATH = repo root)
"""

import csv

from fastenough.design import timed_grid
from fastenough.research.fire.oracle import FairOracle
from fastenough.research.fire.run_tasks import AGENTS, COLUMNS, TIMED_RANKS, VARIANT, main, play
from fastenough.tasks.fire.env import FireLab3DEnv
from fastenough.tasks.fire.items import SAVED
from fastenough.tasks.fire.skills import Skills


def test_the_rules_play_room_0_and_the_rule_that_waits_banks_the_best_bake_item_whole():
    env = FireLab3DEnv(level=2, task="timed", realistic_bg=False)
    try:
        skills = Skills(env)
        assert VARIANT["timed"] == "reflex_ready" and set(TIMED_RANKS) < set(AGENTS)
        timed, items, rows, bake = skills.inner.timed, skills.items, {}, {}
        for agent in ("reflex", *TIMED_RANKS):
            rows[agent] = row = play(env, skills, "timed", 0, agent)
            assert set(row) < set(COLUMNS) and (row["unfit"], row["swapped"], row["plain_share"]) == (0, 0, 0.4375)
            saved = [k for k, kind in enumerate(timed.kinds) if kind != "plain" and items.where[k] == SAVED]
            assert row["timed_saved"] == len(saved) and row["timed_value"] == round(sum(items.value[k] for k in saved), 3)
            bake[agent] = [items.value[k] for k in saved if timed.kinds[k] == "bake"]
        assert bake["reflex"] == [] and bake["reflex_ready"] == [8.0]  # item 7, worth 8 once risen: waited for, banked whole
        assert rows["reflex_ready"]["score"] > rows["reflex"]["score"] > rows["reflex"]["plain_share"]
    finally:
        env.close()


def test_the_planners_score_in_the_simulator_what_they_score_on_the_board():
    env = FireLab3DEnv(level=2, task="timed", realistic_bg=False)
    try:
        skills = Skills(env)
        for agent in ("planner_known", "planner_shown", "planner_shown_bag1"):
            row = play(env, skills, "timed", 0, agent)
            score, ticks, commands = timed_grid.play(*timed_grid.load(0), timed_grid.AGENTS[agent])
            assert (row["score"], row["ticks"], row["commands"]) == (round(score, 4), ticks, len(commands)), agent
            assert row["think_max"] >= row["think_mean"] > 0
    finally:
        env.close()


def test_the_reflex_acting_while_the_plan_is_made_scores_in_the_simulator_what_it_scores_on_the_board():
    env = FireLab3DEnv(level=2, task="timed", realistic_bg=False)
    try:
        skills = Skills(env)
        for agent, cut in (("planner_moving_20", False), ("planner_moving_cut_20", True), ("planner_moving_cut_5", True)):
            row = play(env, skills, "timed", 0, agent)
            score, ticks, _ = timed_grid.play_moving(*timed_grid.load(0), int(agent.rsplit("_", 1)[1]), cut)
            assert (row["score"], row["ticks"]) == (round(score, 4), ticks), agent
    finally:
        env.close()


def test_the_runner_plays_the_twin_room(tmp_path):
    out = tmp_path / "twin.csv"
    assert main(["--task", "timed", "--agents", "reflex_soon", "--rooms", "1", "--timed-exact", "--setting", "twin", "--out", str(out)]) == 0
    (row,) = list(csv.DictReader(out.open()))
    assert (row["setting"], row["task"], row["agent"], row["unfit"]) == ("twin", "timed", "reflex_soon", "0") and float(row["score"]) > 0


def test_the_fair_oracle_redraws_the_clocks_and_not_what_an_agent_sees():
    oracle = FairOracle("timed", ("reflex_ready",), samples=2)
    try:
        session, clocks = oracle.replay(0, [("wait", 20)]), [c for c in oracle.skills.inner.timed.clocks if c is not None]
        seen, ends = session.observe(), [c.ends(2) for c in clocks]
        oracle.redraw(0, 1, 0)
        assert session.observe() == seen and all(c.ends(2) != end for c, end in zip(clocks, ends))
        first = oracle.trial(0, [("wait", 20)], None, "reflex_ready", 0)
        assert oracle.trial(0, [("wait", 20)], None, "reflex_ready", 0) == first  # a future is fixed by its numbers
        assert oracle.finish(0, [], "reflex_ready") == 0.6875  # the real room again: no redraw outlives a reset
    finally:
        oracle.env.close()
