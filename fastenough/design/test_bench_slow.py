"""Tests for what the second review of Dec 8, 2026 asked of the bench task (idea 6), its "must fix" 1, 2, 3, 5, 8, 10:
both gaps of both searches in every report, the kept-back rooms refused, a list with a blind grab, a slow planner
whose grab is a free reflex, both ways of charging a standing thinker, and the counts of what is dropped.
"Must fix" 4 (which rooms a test builds) is in test_bench_switches.py. Only the example room and room 0 are played.

Run: python -m pytest -p no:cacheprovider -q fastenough/design/test_bench_slow.py
Items 0 to 4 of the example room are flasks a to e, 5 to 9 the plain items p, q, s, m, n. 10 ticks = 1 second.
"""

import dataclasses

import pytest

from fastenough.design import bench_report
from fastenough.design.bench_grid import GONE, RUINED, SAVED, THERE, State, example_room, make_room, observe, play
from fastenough.design.bench_players import short_rule
from fastenough.design.bench_search import search_player
from fastenough.design.bench_slow import free_grab, list_once
from fastenough.design.bench_thinking import charged, plan_once_then_fair_simple

A, B, C, D, E, P, Q, S, M, N = range(10)
HOME = ("home",)


def start_of(room):
    return State(0, room.start, (THERE,) * len(room.items))


def test_the_report_gives_both_gaps_of_both_searches_and_refuses_the_kept_back_rooms(capsys):
    for first in ("150", "199", "148"):  # 148 to 150 reaches a kept-back room too
        assert bench_report.main(["--rooms", "3" if first == "148" else "1", "--first", first]) == 2
        assert "kept back" in capsys.readouterr().out
    rows = [("fair simple rule", 0.5, 0, 0, [0.4, 0.6], 0.0), ("short rule", 0.6, 0, 0, [0.6, 0.6], 0.0),
            ("search A", 0.65, 0, 0, [0.6, 0.7], 0.0), ("search B", 0.7, 0, 0, [0.8, 0.5], 0.0)]
    lines = bench_report.gaps(rows)
    assert "CR's choice and is not made" in lines[0] and len(lines) == 5
    assert lines[1] == "  search A minus the fair simple rule: +0.150 (better in 2, worse in 0 of 2 rooms)"
    assert lines[2] == "  search A minus the short rule: +0.050 (better in 1, worse in 0 of 2 rooms)"
    assert lines[3] == "  search B minus the fair simple rule: +0.200 (better in 1, worse in 1 of 2 rooms)"
    assert lines[4] == "  search B minus the short rule: +0.100 (better in 1, worse in 1 of 2 rooms)"
    assert bench_report.gaps(rows[:3])[3:] == ["  search B minus the fair simple rule: not played in this run",
                                               "  search B minus the short rule: not played in this run"]
    assert bench_report.main(["--rooms", "1", "--think", "3", "--only", "short rule, "]) == 0
    out = capsys.readouterr().out  # one charged row: its counts are printed, and the header and the gaps are still there
    assert "IS CR'S CHOICE AND IS NOT MADE" in out and "Gaps in mean score" in out and out.count("not played in this run") == 4
    assert "short rule, 3 ticks a thought, stands (charged for every command; never tries a blind grab)" in out
    assert "   thoughts " in out and "   answers dropped " in out


def test_a_list_catches_a_flask_only_by_a_grab_timed_to_the_last_tick_of_its_shown_range():
    ex = example_room(auto_grab=False)  # b's range ends at tick 220 and b starts at 217; c's range ends at 240
    lists = []
    for start, where, caught in ((240, SAVED, 2), (237, SAVED, 2), (235, SAVED, 2), (234, GONE, 1)):  # the review's own trial
        room = dataclasses.replace(ex, hidden=(99, 217, start, 205, 326) + (None,) * 5)
        player = list_once(think_ticks=30, blind=True)
        first = player(observe(room, start_of(room)))
        lists.append(list(player.todo))
        game = play(room, list_once(think_ticks=30, blind=True))
        grabs = [(began, command[1]) for began, command, _ in game.commands if command[0] == "grab"]
        assert first == ("wait", 30) and grabs == [(220, B), (240, C)]  # each on the last tick of the shown range
        assert (game.state.where[B], game.state.where[C], game.caught) == (SAVED, where, caught)
        assert RUINED not in game.state.where and "wasted" not in game.state.where  # such a grab can never ruin
    assert all(line == lists[0] for line in lists) and ("grab", C) in lists[0]  # the list does not read the moments
    plain = play(ex, list_once(think_ticks=30))  # the same list without blind grabs holds no flask: nothing is caught
    assert plain.caught == 0 and all(command[0] != "grab" for _, command, _ in plain.commands)
    assert plain.commands[-1][1] == HOME and plain.commands[-1][2] < 500  # and nothing plays on after the list
    on = example_room()  # with auto_grab on a list can take a flask anyway: "blind" changes nothing
    assert play(on, list_once(think_ticks=30, blind=True)) == play(on, list_once(think_ticks=30))


def test_a_slow_planner_whose_grab_is_a_free_reflex_catches_where_the_planner_alone_cannot():
    off, on = example_room(auto_grab=False), example_room()
    slow = lambda: charged(search_player(seed=0, think=30), 30, "stand")
    body = free_grab(slow())
    alone, game, ruled = play(off, slow()), play(off, body), play(on, slow())
    assert alone.caught == 0 and game.caught >= 1 and body.reflex_grabs >= game.caught
    assert sum(command == ("wait", 30) for _, command, _ in game.commands) == body.planner.thoughts  # every choice is paid
    grabs = [(began, command[1]) for began, command, _ in game.commands if command[0] == "grab"]
    assert grabs and all(began >= off.hidden[k] for began, k in grabs) and RUINED not in game.state.where  # never early
    assert (game.score, game.caught) == (ruled.score, ruled.caught)  # pinned here: the body does what auto_grab does
    assert play(on, free_grab(slow())) == ruled  # with auto_grab on the planner is passed through unchanged
    once = free_grab(list_once(think_ticks=30))
    listed = play(off, once)
    assert listed.caught >= 1 and once.planner.thoughts == 1 and listed.commands[0] == (0, ("wait", 30), 30)
    for think in (1, 2, 3, 4, 5, 6, 8):  # the thinking times the review asks for all run (room 0, the cheap rows)
        rows = bench_report.report(range(1), think=think, only=f"of {think} ticks at the start", auto_grab=False)
        assert len(rows) == 3 and all(0.0 <= mean <= 1.0 for _, mean, *_ in rows)


def test_a_standing_thinker_pays_for_every_command_by_default_and_once_a_list_if_asked_and_drops_are_counted():
    room = example_room()
    each, once = charged(search_player(seed=0, think=30), 30, "stand"), charged(search_player(seed=0, think=30), 30, "stand", per="plan")
    a, b = play(room, each), play(room, once)
    thoughts = lambda game: sum(command == ("wait", 30) for _, command, _ in game.commands)
    acts = lambda game: sum(command[0] != "wait" for _, command, _ in game.commands)
    assert thoughts(a) == each.thoughts and acts(a) <= thoughts(a)  # the default: a thought before every command
    assert (thoughts(b), once.thoughts) == (1, 2) and acts(b) > 3  # one list, followed to its end without a thought;
    assert once.thoughts < each.thoughts  # its second thought found nothing more to do, so no wait was given for it
    assert b.commands[0] == (0, ("wait", 30), 30) and b.commands[1][1][0] != "wait" and b.commands[2][1][0] != "wait"
    assert play(room, charged(short_rule, 0, "stand", per="plan")) == play(room, short_rule)  # a thought of no length
    with pytest.raises(ValueError):
        charged(short_rule, 30, "stand", per="hop")
    script = lambda obs: ("wait", 60) if obs["tick"] < 90 else ("grab", A) if obs["items"][A]["where"] == THERE else None
    stood = charged(script, 30, "stand")  # asked at tick 90 it says "grab a"; a is gone at 109, the thought ends at 120
    assert play(room, stood).commands == [(0, ("wait", 30), 30), (30, ("wait", 60), 90), (90, ("wait", 30), 120)]
    assert (stood.thoughts, stood.dropped) == (3, 1)
    listed = plan_once_then_fair_simple()
    listed.todo = [HOME, ("fetch", P), HOME]  # the first trip home, with an empty bag, is skipped
    assert play(room, listed).commands[0] == (0, ("fetch", P), 22) and listed.skipped == 1
    going = charged(search_player(seed=0, rethink=20), 30, "keep_going")
    play(room, going)
    assert going.thoughts > 3 and going.skipped >= 0 and isinstance(going.skipped, int)
    counts = {}
    bench_report.report(range(1), think=30, only="keeps going, knows", counts=counts)
    assert list(counts) == ["search A, 30 ticks a thought, keeps going, knows it is slow (never tries a blind grab)"]
    assert set(counts[list(counts)[0]]) == {"thoughts", "skipped"}


def test_the_new_players_give_only_legal_commands_under_every_switch_on_two_seen_rooms():
    new = (lambda: list_once(think_ticks=30, blind=True), lambda: free_grab(list_once(think_ticks=30)),
           lambda: free_grab(charged(search_player(seed=0, think=30), 30, "stand")),
           lambda: charged(search_player(seed=0, think=30), 30, "stand", per="plan"))
    for settings in ({}, {"take_early": True}, {"cut_walk": True}, {"auto_grab": False}, {"auto_grab": False, "take_early": True},
                     {"auto_grab": False, "cut_walk": True}, {"auto_grab": False, "pair_overlap": 1.0}):
        for number in (0, 1):
            for make in new:
                game = play(make_room(number, **settings), make())  # play raises on a command that is not legal
                assert 0.0 <= game.score <= 1.0 and game.caught <= game.tipped <= 5, (settings, number)
