"""Tests for thinking time in the follower in the maze (maze_thinking.py): what a standing thought is charged for,
and the walking thinker, which plans for where it will be and checks an answer before it uses it. No simulator, no
model. The three modes on the example room are tested in test_maze_players.py. Rooms 0 to 2 are seen rooms.

Run from the repo root with the project's Python:
    python -X utf8 -m pytest -p no:cacheprovider -q fastenough/design/test_maze_thinking.py
"""

from functools import partial

from fastenough.design.maze_fast_cart import fast_cart_rule
from fastenough.design.maze_grid import imagine, observe, play, score, start
from fastenough.design.maze_players import fair_simple
from fastenough.design.maze_report import COLUMNS, PLAYERS, report, strip_ticks
from fastenough.design.maze_rooms import example_room, make_room
from fastenough.design.maze_search import follow, new_counts, plan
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


# The second review of Dec 8, 2026, "must fix" 6 to 9: counts in the csv, the renamed row, both ways of charging a
# standing thinker, and a short rule written for a cart at 5 ticks a cell. Nothing below plays a room above 2.


def test_ticks_on_the_strip_are_counted_from_the_log_and_a_step_counts_for_the_cell_it_leaves():
    room, log = example_room(**AUTHOR), []  # the robot starts on the strip at (0, 4); the follower is far away
    script = iter([("wait", 6), ("go", (0, 1)), ("go", (2, 1)), ("go", (0, 1)), ("wait", 500)])
    end = play(room, lambda obs: next(script), log)
    assert not end.caught and [s.t for _, _, s in log] == [6, 18, 26, 34, 500]
    # 6 waiting, 12 walking up the strip, 4 leaving the door; then 4 + 4 + 4 in the aisle; from tick 34 on the strip
    assert strip_ticks(room, log) == 6 + 12 + 4 + (500 - 34) and strip_ticks(room, log[:3]) == 22
    caught = []
    over = play(room, lambda obs: ("go", (10, 4)) if obs["tick"] else ("wait", 2), caught)  # it walks into the follower
    assert over.caught and strip_ticks(room, caught) == 2 + 4 * 4  # the wait, then 3 strip cells and the door left


def test_plans_dropped_and_fall_back_commands_are_counted_and_no_command_changes():
    obs, counts = observe(start(example_room(**AUTHOR))), new_counts()
    assert follow([("fetch", 99), ("wait", 10)], obs, counts) == ("wait", 2)  # not legal: the plan is dropped
    assert counts == {"thoughts": 0, "plans_dropped": 1, "fall_back_commands": 1}
    assert follow([], obs, counts) == ("wait", 2) and counts["plans_dropped"] == 1 and counts["fall_back_commands"] == 2
    assert follow([("wait", 10)], obs, counts) == ("wait", 10) and counts["fall_back_commands"] == 2  # from the plan
    for mode in ("stand", "strip_only", "keep_walking"):
        asked, log = [], []
        player = charged(lambda seen: asked.append(seen) or plan(seen, 10), 30, mode)
        play(example_room(**AUTHOR), player, log)
        assert player.counts["thoughts"] == len(asked) > 0 and player.per == "plan"  # one count for each question put
        if mode != "keep_walking":  # these two stand through every thought; one cut short by the follower is not counted
            assert sum(command == ("wait", 30) for _, command, _ in log) == len(asked) + int(log[-1][1] == ("wait", 30))
    assert charged(partial(plan, width=10), 30, "stand", per="command").per == "command"


def test_the_report_has_the_counts_the_renamed_row_both_ways_of_charging_and_the_fast_cart_rule():
    lines, rows = [], []
    report({0: make_room(0, follower_ticks=5, tie="NESW")}, width=2, show=lines.append, rows=rows)
    assert all(set(row) == set(COLUMNS) for row in rows) and len(rows) == len(PLAYERS) == len(lines)
    assert all(isinstance(row["strip_ticks"], int) and 0 <= row["strip_ticks"] <= 500 for row in rows)
    assert all("Ticks on the strip by room: " in line for line in lines)
    by_name = {row["player"]: row for row in rows}
    simple = next(row for name, row in by_name.items() if name.startswith("THE simple rule"))
    assert (simple["thoughts"], simple["plans_dropped"], simple["fall_back_commands"], simple["charged_per"]) == ("",) * 4
    search = by_name["The search program, free thinking, no foresight"]
    assert search["thoughts"] == search["commands"] and search["plans_dropped"] == 0  # it plans at every ask
    assert not any("stands wherever it is" in name for name in by_name)  # "must fix" 7: the row's new name
    stops = {name: row for name, row in by_name.items() if "stops wherever it is, in an aisle too" in name}
    assert sorted(row["charged_per"] for row in stops.values()) == ["command", "command", "plan", "plan"]
    assert all(("for every plan, this task's default" in name) == (row["charged_per"] == "plan") for name, row in stops.items())
    assert all(("for every command, the falling object's default" in name) == (row["charged_per"] == "command")
               for name, row in stops.items())
    assert {row["charged_per"] for name, row in by_name.items() if "only on the strip" in name or "keeps following" in name} == {"plan"}
    fast = [name for name in by_name if "written for a cart at 5 ticks a cell" in name]
    assert len(fast) == 1 and "NOT the simple rule" in fast[0] and sum(name.startswith("THE simple rule") for name in by_name) == 1


def test_the_fast_cart_rule_on_the_seen_rooms_it_was_made_on_and_the_frozen_simple_rule_beside_it():
    """Pinned. These are the four rooms the rule was developed on (see maze_fast_cart.py): NOT a result."""
    at = lambda ticks: [example_room(follower_ticks=ticks, **AUTHOR)] + [make_room(n, follower_ticks=ticks, tie="NESW") for n in range(3)]
    points = lambda rooms, player: [round(score(play(room, player)) * 13) for room in rooms]
    assert points(at(5), fair_simple) == [3, 5, 9, 3] and points(at(6), fair_simple) == [11, 11, 10, 11]  # frozen, unchanged
    assert points(at(5), fast_cart_rule) == [7, 7, 6, 8] and points(at(6), fast_cart_rule) == [11, 11, 10, 11]
    for room in at(5) + [make_room(1, follower_ticks=5)]:  # the last one with random ties
        log = []
        end = play(room, fast_cart_rule, log)  # play raises on a command that is not legal
        assert not end.caught
        for obs, command, _ in log:  # line 3: with an empty bag and an item on the floor it never waits at a door
            assert command[0] != "wait" or not obs["items"] or obs["tick"] > 400 or room.tie == "random"
    slow, quick = [], []
    play(at(5)[1], fair_simple, slow), play(at(5)[1], fast_cart_rule, quick)
    assert strip_ticks(at(5)[1], quick) < strip_ticks(at(5)[1], slow) / 2  # room 0: it does not pace between the doors
