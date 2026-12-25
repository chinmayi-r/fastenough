"""Tests for the report and for thinking time in the hidden cupboards (cupboard_report.py, cupboard_thinking.py).
No simulator, no model. Rooms 0 to 2 and the example room are seen rooms; a small search keeps the tests short.

Run from the repo root with the project's Python:
    python -X utf8 -m pytest -p no:cacheprovider -q fastenough/design/test_cupboard_report.py
"""

import csv

import pytest

from fastenough.design.cupboard_belief import likely_filling
from fastenough.design.cupboard_cart import outcomes
from fastenough.design.cupboard_grid import imagine, play
from fastenough.design.cupboard_report import COLUMNS, FORESIGHT, main, players, refusal, report
from fastenough.design.cupboard_rooms import example_room
from fastenough.design.cupboard_search import plan
from fastenough.design.cupboard_thinking import charged

THOUGHT = ("wait", 30)
small_plan = lambda obs: plan(obs, 6, 3)
on_strip = lambda obs: obs["map"][obs["robot"][1]][obs["robot"][0]] == "S"


def test_the_report_refuses_a_sweep(capsys):
    assert main(["--rooms", "4"]) == 2
    said = capsys.readouterr().out
    assert "Refused: 4 rooms" in said and "sweep needs the owner's yes" in said and "mean score" not in said
    assert refusal([0, 1, 2]) is None and refusal([0, 1, 2, 3]) and refusal([0, 1, 2, 3], allow_sweep=True) is None
    with pytest.raises(ValueError):
        report({number: None for number in range(4)})  # the function refuses too, before any room is played


def test_the_report_refuses_the_kept_back_rooms_whatever_is_passed(capsys):
    for asked in (["--first-room", "150", "--rooms", "1"], ["--first-room", "148"], ["--first-room", "199"],
                  ["--first-room", "150", "--rooms", "1", "--allow-sweep"]):
        assert main(asked) == 2
        assert "150 to 199 are kept back" in capsys.readouterr().out
    assert refusal([147, 148, 149]) is None and refusal([200]) is None and refusal([149, 150], allow_sweep=True)
    with pytest.raises(ValueError):
        report({150: None}, allow_sweep=True)


@pytest.mark.parametrize("clock", ["short_run", "cart"])
def test_the_report_prints_points_by_room_beside_the_foresight_reference_and_writes_a_csv(clock, tmp_path, capsys):
    out = tmp_path / "trial.csv"
    assert main(["--rooms", "1", "--clock", clock, "--width", "4", "--fillings", "2", "--out", str(out)]) == 0
    said = capsys.readouterr().out
    assert "Not a result: too few rooms." in said
    assert ("NO CART" in said) == (clock == "short_run") and ("the cart, 5 ticks a cell" in said) == (clock == "cart")
    lines = [line for line in said.splitlines() if "mean score" in line]
    assert len(lines) == len(players()) == 10
    assert all(" of " in line and "By room:" in line and "best found with foresight:" in line for line in lines)
    assert sum(line.startswith("THE simple rule") for line in lines) == 1
    with open(out, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert list(rows[0]) == COLUMNS and len(rows) == 10 and {row["room"] for row in rows} == {"0"}
    assert {row["clock"] for row in rows} == {clock}
    assert {row["run_ticks"] for row in rows} == {"300" if clock == "short_run" else "500"}
    assert all(0 <= int(row["points"]) <= int(row["total"]) for row in rows)
    reference = next(row for row in rows if row["player"] == FORESIGHT)
    assert all(row["best_with_foresight"] == reference["points"] for row in rows)
    assert {row["width"] for row in rows} == {"4"} and {row["fillings"] for row in rows} == {"2"}


@pytest.mark.parametrize("clock", ["short_run", "cart"])
def test_a_standing_thinker_thinks_at_the_start_and_after_every_look(clock):
    log = []
    play(example_room(clock), charged(small_plan, 30, "stand"), log)
    commands = [command for _, command, _ in log]
    assert commands[0] == THOUGHT
    for n, (obs, command, after) in enumerate(log[:-1]):
        looked = len(after.seen) - after.seen.count(None) > len(obs["opened"])  # this command opened a cupboard
        if looked and not after.caught:
            assert commands[n + 1] == THOUGHT, n  # news: it stands and thinks, where it is
    every = []
    play(example_room(clock), charged(small_plan, 30, "stand", per="command"), every)
    asked = [command for _, command, _ in every]
    assert all(command == THOUGHT for command in asked[0::2])  # per="command": a thought before every command


@pytest.mark.parametrize("clock", ["short_run", "cart"])
def test_a_thinker_on_the_strip_never_stands_to_think_in_an_aisle(clock):
    for mode in ("strip_only", "keep_walking"):
        log = []
        end = play(example_room(clock), charged(small_plan, 30, mode), log)
        assert log[0][1] == THOUGHT and all(on_strip(obs) for obs, command, _ in log if command == THOUGHT)
        assert not end.caught, mode  # pinned on the example room; a standing thinker is caught there with the cart


@pytest.mark.parametrize("clock", ["short_run", "cart"])
def test_the_walking_thinker_plans_for_where_it_will_be_and_checks_an_answer_before_using_it(clock):
    now, shown, log = {}, [], []

    def planner(obs):
        shown.append((now["obs"], obs))  # what the room showed at the question, and what the planner was shown
        return small_plan(obs)

    thinker = charged(planner, 30, "keep_walking")

    def player(obs):
        now["obs"] = obs
        return thinker(obs)

    end = play(example_room(clock), player, log)
    walking = [(asked, seen) for asked, seen in shown if seen is not asked]  # questions put while walking
    assert walking and all(seen["tick"] >= asked["tick"] + 30 for asked, seen in walking)
    assert any(seen["robot"] != asked["robot"] for asked, seen in walking)  # planned for another cell
    for asked, seen in walking:  # what it supposes it will have found meanwhile is its likely guess, not the room
        guess = likely_filling(asked)
        assert all(seen["opened"][k] == guess[k] for k in seen["opened"] if k not in asked["opened"])
    for obs, command, _ in log:  # no command it gave is one that its own copy of the rules shows caught
        assert not any(state.caught for state in outcomes(imagine(obs), command))
    assert not end.caught
