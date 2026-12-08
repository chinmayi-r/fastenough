"""Tests for thinking time in the follower in the maze (maze_thinking.py): what a standing thought is charged for,
and the walking thinker, which plans for where it will be and checks an answer before it uses it. No simulator, no
model. The three modes on the example room are tested in test_maze_players.py. Rooms 0 to 2 are seen rooms.

Run from the repo root with the project's Python:
    python -X utf8 -m pytest -p no:cacheprovider -q fastenough/design/test_maze_thinking.py
"""

from functools import partial

from fastenough.design.maze_grid import imagine, play, score
from fastenough.design.maze_rooms import example_room, make_room
from fastenough.design.maze_search import plan
from fastenough.design.maze_thinking import charged
from fastenough.design.maze_ties import outcomes

AUTHOR = {"tie": "NESW", "first": "follower"}  # the design author's unwritten conventions
H = 7  # the example room's item H, in the deep bay


def run(player, **settings):
    """One run of the example room. Returns (points of 13, the last state, [(command, tick it ended)])."""
    log = []
    end = play(example_room(**settings), player, log)
    return round(score(end) * 13), end, [(command, s.t) for _, command, s in log]


def test_a_standing_thinker_is_charged_for_every_plan_by_default_and_for_every_command_if_asked():
    planner, log = partial(plan, width=20), []
    end = play(example_room(**AUTHOR), charged(planner, 30, "stand"), log)  # the default: per="plan"
    assert round(score(end) * 13) == 0 and end.caught  # design, part 7: it scores 0 and is caught, either way
    thoughts = [n for n, (_, command, _) in enumerate(log) if command == ("wait", 30)]
    assert [log[n][0]["tick"] for n in thoughts] == [0, 112, 204]  # pinned. Design: it thinks at seconds 10.6 and 20.6
    assert [command for _, command, _ in log[1:3]] == [("go", (0, 7)), ("fetch", H)]  # two commands on one thought
    for before, n in zip(thoughts, thoughts[1:]):  # a later thought begins only at news: an item the plan did not know
        assert set(log[n][0]["items"]) - set(log[before][0]["items"])
    assert log[3][0]["robot"] == (8, 4)  # it stands to think inside the deep bay, at H: the design's second 10.6
    every = []
    play(example_room(**AUTHOR), charged(planner, 30, "stand", per="command"), every)
    assert sum(command == ("wait", 30) for _, command, _ in every) == 3 and len(every) == 5  # pinned: caught sooner
    for mode in ("strip_only", "keep_walking"):  # the other two modes do not read `per`
        assert run(charged(planner, 30, mode, per="command"), **AUTHOR)[2] == run(charged(planner, 30, mode), **AUTHOR)[2]


def test_the_walking_thinker_plans_for_where_it_will_be_and_checks_an_answer_before_using_it():
    """Before the fix of Dec 8 the walking thinker did an answer that was worked out for another place, unchecked,
    and was caught in rooms 0 to 2 (the review: ticks 186, 162 and 180 at width 40). Rooms 0 to 2 are seen rooms."""
    for number in range(3):
        for tie in ("random", "NESW"):
            now, shown, log = {}, [], []

            def planner(obs):
                shown.append((now["obs"], obs))  # what the room showed at the question, what the planner was shown
                return plan(obs, 10)

            thinker = charged(planner, 30, "keep_walking")

            def player(obs):
                now["obs"] = obs
                return thinker(obs)

            end = play(make_room(number, tie=tie), player, log)
            walking = [(asked, seen) for asked, seen in shown if seen is not asked]  # questions put while walking
            assert walking and all(seen["tick"] >= asked["tick"] + 30 for asked, seen in walking)
            assert any(seen["robot"] != asked["robot"] for asked, seen in walking)  # planned for another cell
            assert all(set(seen["items"]) | set(seen["bag"]) <= set(asked["items"]) | set(asked["bag"])
                       and seen["calls_left"] == asked["calls_left"] for asked, seen in walking)  # nothing it did not know
            at = {obs["tick"]: obs for obs, _, _ in log}
            if tie == "NESW":  # the copy knows the follower exactly: the answer is used in the state it was made for
                assert all((at[seen["tick"]]["robot"], at[seen["tick"]]["follower"], at[seen["tick"]]["bag"])
                           == (seen["robot"], seen["follower"], seen["bag"]) for _, seen in walking if seen["tick"] in at)
            for obs, command, _ in log:  # no command it gave is one that its own copy of the rules shows caught
                assert command == ("wait", 2) or not any(after.caught for after in outcomes(imagine(obs), command))
            assert not end.caught, (number, tie)  # pinned on the seen rooms: it is no longer caught there
