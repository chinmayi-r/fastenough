"""Tests for the players of "people walking through the room" (people_players.py, people_search.py) and for the
report (people_report.py). No simulator, no model. The paper is results/tasks_dec08/doc_ideas_B.md, idea 5; its
hand-worked example is part 5. Thinking time is tested in test_people_thinking.py. Rooms 0 to 2 are seen rooms.

Run from the repo root with the project's Python:
    python -X utf8 -m pytest -p no:cacheprovider -q fastenough/design/test_people_players.py
"""

import csv

import pytest

from fastenough.design import people_report
from fastenough.design.people_grid import do, points, score, start
from fastenough.design.people_view import legal, observe, play, unfair_people
from fastenough.design.people_players import (built_simple, clear_fetch, fair_simple, random_play, script_short,
                                              script_simple, short_rule, three_counts)
from fastenough.design.people_rooms import EXAMPLE_PEOPLE, PAPER, example_room, make_room
from fastenough.design.people_search import Search, plan_once_then_fair_simple, search_player
from fastenough.design.people_walk import Person

A, B, C, D, E, F, G, H = range(8)  # the example room's items by the paper's letters
TOP, BOTTOM, WAIT = (0, 1), (0, 7), ("wait", 10)
# The paper's three hand lines of part 5, as (command, the tick the paper says it ends: its seconds times 10).
SIMPLE_LINE = ([(("fetch", A), 46), (("fetch", H), 114), (("fetch", B), 156), (("home", TOP), 192)]
               + [(WAIT, 202 + 10 * n) for n in range(6)] + [(("fetch", D), 286), (("home", BOTTOM), 310)]
               + [(WAIT, 320 + 10 * n) for n in range(4)]
               + [(("fetch", E), 400), (("fetch", F), 430), (("home", BOTTOM), 468)])
SHORT_LINE = ([(("fetch", A), 46), (("fetch", G), 76), (("fetch", H), 126), (("home", TOP), 186)]
              + [(WAIT, 196 + 10 * n) for n in range(6)]
              + [(("fetch", D), 286), (("home", BOTTOM), 310), (("home", TOP), 334), (("fetch", B), 380),
                 (("fetch", C), 430), (("home", TOP), 498)])
BEST_LINE = [(("fetch", E), 50), (("fetch", A), 120), (("fetch", B), 158), (("home", BOTTOM), 218), (("fetch", F), 260),
             (("fetch", H), 306), (("fetch", C), 324), (("home", TOP), 452)]


def replay(room, line):
    """Play the commands of `line`. Returns (the last state, the tick each command ended)."""
    s, ticks = start(room), []
    for command, _ in line:
        s = do(s, command)
        ticks.append(s.t)
    return s, ticks


def commands_of(room, player, until=500):
    """Play until the first ask at tick `until` or later. Returns (the state then, [(command, the tick it ended)])."""
    s, played = start(room), []
    while s.t < min(until, room.run_ticks):
        command = player(observe(s))
        s = do(s, command)
        played.append((command, s.t))
    return s, played


def test_the_paper_s_three_hand_lines_reproduce_tick_for_tick_under_the_paper_s_conventions():
    for line, of_13 in ((SIMPLE_LINE, 9), (SHORT_LINE, 10), (BEST_LINE, 11)):
        end, ticks = replay(example_room(**PAPER), line)
        assert ticks == [tick for _, tick in line] and end.contacts == 0
        assert points(end) == of_13 and score(end) == pytest.approx(of_13 / 13)  # the paper: 0.69, 0.77, 0.85
    # 4.6 to 11.4: "6.2 s, plus 0.6 s standing behind person 2". 32.4 to 45.2: 6.8 s of walking and 6.0 s standing.
    assert SIMPLE_LINE[1][1] - SIMPLE_LINE[0][1] == 62 + 6 and BEST_LINE[7][1] - BEST_LINE[6][1] == 68 + 60


def test_under_this_build_s_defaults_the_same_lines_score_the_same_and_end_up_to_2_ticks_later():
    for line, of_13, last in ((SIMPLE_LINE, 9, 470), (SHORT_LINE, 10, 500), (BEST_LINE, 11, 454)):
        end, ticks = replay(example_room(), line)
        assert points(end) == of_13 and end.contacts == 0 and ticks[-1] == last  # pinned; the paper: 468, 498, 452
        assert all(0 <= mine - paper <= 2 for mine, (_, paper) in zip(ticks, line))
    # the difference is the built-in wait alone: it looks at the next cell now, the script looked 0.2 s ahead
    assert replay(example_room(look_ahead=2), SHORT_LINE)[1][-1] == 498


def test_the_two_rules_with_the_script_s_count_replay_the_paper_s_lines():
    for player, line, of_13 in ((script_simple, SIMPLE_LINE, 9), (script_short, SHORT_LINE, 10)):
        end, played = commands_of(example_room(**PAPER), player, until=line[-1][1])
        assert played == line and points(end) == of_13


def test_the_simple_rule_counts_each_of_its_three_counts_by_its_own_clock_and_so_departs_from_the_paper():
    # tick 46, the robot at A. The paper's rule fetched H here. In the longest count person 2 picks at B until 78,
    # the robot is at H first, and she walks into the deep bay behind it: no way home is clear.
    obs = observe(do(start(example_room(**PAPER)), ("fetch", A)))
    assert clear_fetch(three_counts(obs), H) is None
    assert clear_fetch(three_counts(obs), H, clock="middle") == 82  # ticks of the fetch in the middle count (68 in the run)
    assert fair_simple(obs) == ("fetch", G) and script_simple(obs) == ("fetch", H)
    scores = {name: points(play(example_room(**settings), player))
              for name, player in (("simple", fair_simple), ("short", short_rule)) for settings in (PAPER,)}
    assert scores == {"simple": 9, "short": 9}  # pinned. The paper: 9 and 10, by its script's count
    assert points(play(example_room(), fair_simple)) == 9 and points(play(example_room(), short_rule)) == 9  # pinned
    for player in (fair_simple, short_rule, script_simple, script_short):  # the paper: "all three players score 1.00"
        assert points(play(example_room(people=()), player)) == 13


def test_the_paper_s_fast_moment_at_second_0_rests_on_a_tie_in_time():
    # Part 8: "E takes 4.0 + 1.0 s, and the robot leaves the mouth of E's bay at 6.2. Person 1 reaches that mouth at
    # 6.2 at the earliest. Clear with nothing to spare. A thinker that stands 3 s first" finds the bay shut.
    paper, default = example_room(**PAPER), example_room()
    shortest = three_counts(observe(start(paper)))[1]
    assert shortest.room.crowd.into[(5, 7)][0] == 62 and do(do(shortest, ("fetch", E)), ("home", BOTTOM)).contacts == 0
    assert clear_fetch(three_counts(observe(start(paper))), E) == 50
    assert clear_fetch(three_counts(observe(do(start(paper), ("wait", 30)))), E) is None  # three seconds later
    # under this build's default, "a tie is NOT clear", the same fetch at second 0 is a contact in the shortest count
    assert clear_fetch(three_counts(observe(start(default))), E) is None
    assert clear_fetch(three_counts(observe(start(example_room(tie_in_time="clear")))), E) == 50


def test_the_built_simple_rule_does_not_look_at_people():
    end, played = commands_of(example_room(), built_simple)
    assert played[0][0] == ("fetch", C) and played[1][0] == ("home", TOP) and end.contacts == 4  # pinned: 4 contacts
    assert points(end) == 1 and sum(end.room.items[k][1] for k in end.home) == 9
    alone = commands_of(example_room(people=()), built_simple)[1]
    assert [command for command, _ in alone[:2]] == [("fetch", C), ("home", TOP)]  # the same with nobody there


def test_random_play_averages_under_a_quarter_on_the_example_room():
    scores = [score(play(example_room(), random_play(seed))) for seed in range(50)]
    assert sum(scores) / 50 == pytest.approx(0.0415, abs=0.0005)  # pinned: 0.042 over 50 plays. The paper: 0.08 over 200
    paper = [score(play(example_room(**PAPER), random_play(seed))) for seed in range(50)]
    assert sum(paper) / 50 == pytest.approx(0.0754, abs=0.0005) and sum(scores) / 50 < 0.25
    one, two = random_play(7), random_play(7)
    assert [one(observe(start(example_room()))) for _ in range(5)] == [two(observe(start(example_room()))) for _ in range(5)]


def asked(played):
    return [command for command, _ in played]


def fair_players(seed="test"):
    return {"simple": lambda: fair_simple, "short": lambda: short_rule, "built": lambda: built_simple,
            "script simple": lambda: script_simple, "search": lambda: search_player(seed),
            "plan once": lambda: plan_once_then_fair_simple(seed),
            "one thought": lambda: plan_once_then_fair_simple(seed, think_ticks=30)}


def test_no_fair_player_s_commands_change_when_the_hidden_pick_lengths_change():
    other = tuple(person._replace(picks=tuple(80 - pick for pick in person.picks)) for person in EXAMPLE_PEOPLE)
    for roster in (True, False):
        for name, make in fair_players().items():
            one = commands_of(example_room(roster_shown=roster), make(), until=48)[1]
            two = commands_of(example_room(people=other, roster_shown=roster), make(), until=48)[1]
            # every command asked for before tick 48, when the first pick of either room ends (48 and 68)
            assert one and asked(one) == asked(two), name
    seen = observe(start(example_room()))
    assert Search("x").plan(seen) == Search("x").plan(seen) and Search("x").pictures(seen)[0].room.people != EXAMPLE_PEOPLE


def test_with_the_roster_hidden_no_fair_player_s_commands_change_with_a_person_who_has_not_come_in():
    late = (Person(180, (10, 7), ((4, 3), (8, 4), (5, 1)), (60, 60, 60), (10, 7)),
            Person(190, (10, 1), ((3, 4), (6, 7)), (20, 20), (10, 1)))
    for name, make in fair_players().items():
        one = commands_of(example_room(roster_shown=False), make(), until=180)[1]
        two = commands_of(example_room(people=EXAMPLE_PEOPLE[:2] + late, roster_shown=False), make(), until=180)[1]
        assert one and asked(one) == asked(two), name  # every command asked for before tick 180: the third comes in
    shown = [asked(commands_of(example_room(people=people), search_player("test"), until=180)[1])
             for people in (EXAMPLE_PEOPLE, EXAMPLE_PEOPLE[:2] + late)]
    assert shown[0] != shown[1]  # the test can fail: with the roster shown the search does plan round them


def test_the_search_on_the_example_room_and_the_foresight_reference():
    room = example_room(**PAPER)
    found = play(room, search_player("example"))
    told = play(room, search_player("example", foresight=True, truth=unfair_people(room)))
    assert (points(found), found.contacts) == (11, 1) and (points(told), told.contacts) == (11, 1)  # pinned. Paper: 11
    assert len(told.home) == 8  # with foresight it brings all 13 home and pays one contact: the paper's best left D and G
    once = play(room, plan_once_then_fair_simple("example"))
    assert points(once) == 9  # pinned. The paper: plan once ties the search at 11 on this room
    for wrong in ({"foresight": True}, {"truth": unfair_people(room)}):  # foresight is never switched on by half
        with pytest.raises(ValueError):
            search_player("example", **wrong)
    hidden = example_room(roster_shown=False)
    assert len(Search("x").pictures(observe(start(hidden)))) == 4
    assert len(Search("x", truth=unfair_people(hidden)).pictures(observe(start(hidden)))[0].room.people) == 4


def test_every_player_gives_only_legal_commands_on_rooms_0_to_2():
    for number in range(3):
        for roster in (True, False):
            room = make_room(number, roster_shown=roster)
            cast = {**fair_players(number), "random": lambda: random_play(number), "script short": lambda: script_short,
                    "foresight": lambda: search_player(number, foresight=True, truth=unfair_people(room))}
            for name, make in cast.items():
                log = []
                end = play(room, make(), log)
                assert all(legal(obs, command) for obs, command, _ in log), (number, name)
                assert end.t == 500 and 0 <= score(end) <= 1
                if roster and name in ("simple", "random", "search")[:3 - (number > 0)]:  # the same game twice
                    again = []
                    assert play(make_room(number), make(), again)[1:] == end[1:]
                    assert [command for _, command, _ in again] == [command for _, command, _ in log]


def test_the_report_refuses_a_sweep_and_the_kept_back_rooms_and_writes_a_csv(tmp_path, capsys):
    assert people_report.main(["--rooms", "4"]) == 2 and "Refused" in capsys.readouterr().out
    assert people_report.main(["--rooms", "1", "--first-room", "150"]) == 2
    assert people_report.main(["--rooms", "3", "--first-room", "148"]) == 2 and "kept back" in capsys.readouterr().out
    out = tmp_path / "trial.csv"
    assert people_report.main(["--rooms", "1", "--people", "4", "--roster-hidden", "--out", str(out)]) == 0
    text = capsys.readouterr().out
    assert "Not a result: too few rooms." in text and "THE simple rule" in text and "Contacts by room" in text
    assert "best found with foresight" in text and "of 13" in text and "Roster hidden" in text
    with open(out, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == len(people_report.players()) and {row["people"] for row in rows} == {"4"}
    assert {row["roster_shown"] for row in rows} == {"False"} and {row["room"] for row in rows} == {"0"}
    assert set(rows[0]) == set(people_report.COLUMNS) and all(row["best_with_foresight"] == rows[0]["best_with_foresight"]
                                                              for row in rows)
