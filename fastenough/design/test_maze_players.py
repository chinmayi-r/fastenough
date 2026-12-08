"""Tests for the players of the follower in the maze (maze_players.py, maze_replayed.py, maze_search.py,
maze_thinking.py, maze_report.py). No simulator, no model. The rules are tested in test_maze_grid.py.

Run from the repo root with the project's Python:
    python -X utf8 -m pytest -p no:cacheprovider -q fastenough/design/test_maze_players.py

Numbers marked "design" or "attack" are from results/tasks_dec08/designs_round2.md and attack_on_round2.md and
are reproduced here. Numbers marked "pinned" are this build's own, written down so a change is noticed.
"""

from functools import partial

import pytest

from fastenough.design.maze_grid import Room, imagine, legal, observe, on_floor, play, score, start, unfair_calls
from fastenough.design.maze_players import (built_simple, fair_simple, fair_simple_direct_home, nearest_safe,
                                            random_play, safe_now)
from fastenough.design.maze_replayed import author_simple, four_line_rule, lure_rule
from fastenough.design.maze_report import PLAYERS, main, report
from fastenough.design.maze_rooms import example_room, make_room
from fastenough.design.maze_search import plan, plan_once_then_fair_simple, plan_once_then_stand, search_player
from fastenough.design.maze_thinking import charged

AUTHOR = {"tie": "NESW", "first": "follower"}  # the design author's unwritten conventions; NESW also means the upper door
A, B, C, D, E, F, G, H = range(8)


def run(player, **settings):
    """One run of the example room. Returns (points of 13, the last state, [(command, tick it ended)])."""
    log = []
    end = play(example_room(**settings), player, log)
    return round(score(end) * 13), end, [(command, s.t) for _, command, s in log]


def test_at_second_zero_nothing_is_safe_on_the_example_room():
    s = imagine(observe(start(example_room(**AUTHOR))))
    assert on_floor(s) == [A, C, F, H] and not any(safe_now(s, k) for k in on_floor(s))  # design, part 5


def test_the_author_s_simple_rule_as_played_scores_6_of_13():
    points, end, line = run(author_simple, **AUTHOR)
    assert points == 6 and not end.caught and end.home == (A, C, F)  # design: 0.46
    assert line[:8] == [(("go", (0, 7)), 12), (("fetch", A), 70), (("fetch", C), 140), (("fetch", F), 194),
                        (("go", (0, 7)), 226), (("fetch", B), 296), (("fetch", E), 370), (("fetch", G), 444)]
    assert run(author_simple, tie="SWNE")[0] == 10  # attack, finding 5: 0.77 under another tie convention


def test_the_lure_rule_and_the_four_line_rule_as_played_score_10_and_11_of_13():
    points, end, line = run(lure_rule(), **AUTHOR)
    assert points == 10 and end.home == (A, C, D, E, F, G)  # design: 0.77
    assert (("wait", 2), 228) in line and (("fetch", G), 290) in line  # attack, finding 1: one wait of 0.2 s, then G
    assert (("go", (0, 1)), 442) in line  # design: home by the top door at second 44.2
    points, end, line = run(four_line_rule(), **AUTHOR)
    assert points == 11 and end.home == (A, C, D, E, F, H)  # attack, finding 2: 0.85
    assert line[:4] == [(("go", (0, 7)), 12), (("go", (0, 1)), 36), (("fetch", C), 114), (("fetch", H), 132)]
    assert (("go", (0, 1)), 432) in line  # attack: home at the same second as the best play, 43.2


def test_the_fixed_simple_rules_on_the_example_room():
    assert run(built_simple, **AUTHOR)[1].caught and run(built_simple, **AUTHOR)[0] == 0  # it walks into the follower
    points, end, _ = run(fair_simple, **AUTHOR)
    assert points == 11 and not end.caught  # pinned: the fair simple rule ties the best play found on this room
    assert run(fair_simple, tie="SWNE")[0] == 10  # pinned
    assert run(fair_simple_direct_home, **AUTHOR)[0] == 6  # pinned: the stricter clock check stops it fetching
    assert run(nearest_safe, **AUTHOR)[0] == 8  # pinned
    assert fair_simple(observe(start(example_room()))) == fair_simple(observe(start(example_room())))  # no memory


def test_random_play_on_the_example_room_scores_under_a_quarter():
    ends = [play(example_room(), random_play(seed)) for seed in range(50)]
    assert sum(score(s) for s in ends) / 50 < 0.25  # design: 0.002 over 200 plays, caught in all
    assert sum(s.caught for s in ends) >= 45


def test_the_search_without_foresight_does_not_read_the_calls_to_come():
    one = example_room(**AUTHOR)
    items = dict(one.items)
    items[B], items[D], items[E], items[G] = ((3, 4), 3, 77), ((8, 2), 2, 91), ((6, 2), 1, 260), ((5, 5), 1, 499)
    other = Room(one.rows, items, one.robot, one.follower, tie="NESW", seed="other")  # the same room, other calls

    def early(room):
        """What the search was asked and what it answered before tick 50, the first call of either room."""
        log = []
        play(room, partial(search_player, width=10), log)
        return [(obs["tick"], command) for obs, command, _ in log if obs["tick"] < 50]

    assert early(one) == early(other) and early(one)  # the same commands whatever is called later
    untold = plan(observe(start(one)), 10)
    assert untold == plan(observe(start(other)), 10)
    assert untold != plan(observe(start(one)), 10, unfair_calls(one))  # only the search told the calls plans otherwise
    with pytest.raises(ValueError):
        search_player(observe(start(one)), foresight=True)  # foresight must be handed the calls openly


def test_the_search_program_on_the_example_room():
    points, end, _ = run(search_player, **AUTHOR)
    assert points == 11 and not end.caught  # design: 0.85, the best play found
    once, end, line = run(plan_once_then_stand(), **AUTHOR)
    assert once == 8 and end.home == (A, C, F, H)  # design, part 6: plan once scores 0.62 and never learns of the rest
    assert line[-1][0] == ("wait", 10)
    assert run(plan_once_then_fair_simple(), **AUTHOR)[0] >= once


def test_thinking_time_is_charged_in_three_ways():
    planner = partial(plan, width=20)
    stood, end, line = run(charged(planner, 30, "stand"), **AUTHOR)
    assert stood == 0 and end.caught  # design, part 7: a thinker that stands 3 s wherever it is scores 0, caught
    assert [command for command, _ in line[0::2]] == [("wait", 30)] * len(line[0::2])  # a thought before every command
    for mode in ("strip_only", "keep_walking"):
        log = []
        end = play(example_room(**AUTHOR), charged(planner, 30, mode), log)
        thoughts = [obs for obs, command, _ in log if command == ("wait", 30)]
        assert thoughts and all(obs["robot"][0] == 0 for obs in thoughts)  # it stands to think on the strip only
        assert not end.caught and score(end) > 0.5  # pinned
    free = run(partial(search_player, width=20), **AUTHOR)
    assert run(charged(planner, 0, "stand"), **AUTHOR)[2] == free[2]  # a thought of no length: the free search
    with pytest.raises(ValueError):
        charged(planner, 30, "run")


def test_every_player_returns_only_legal_commands_on_three_generated_rooms():
    for number in range(3):
        for contact in ("ends", "blocks") if number == 0 else ("ends",):
            room = make_room(number, contact=contact)
            for wording, make in PLAYERS:
                player, asked = make(room, number, 6), []

                def checked(obs, player=player, asked=asked):
                    command = player(obs)
                    asked.append(command)
                    assert legal(obs, command), (wording, number, obs["tick"], command)
                    return command

                end = play(room, checked)
                assert asked and 0 <= score(end) <= 1 and (contact == "ends" or not end.caught)


def test_the_report_refuses_a_sweep_and_gives_one_plain_line_per_player(capsys):
    assert main(["--rooms", "4"]) == 2
    out = capsys.readouterr().out
    assert "Refused" in out and "CR's yes" in out
    lines = []
    results = report({0: make_room(0)}, width=6, show=lines.append)
    assert len(lines) == len(PLAYERS) == len(results) and all("mean score" in line and "Caught in" in line for line in lines)
