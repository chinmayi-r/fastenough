"""Tests for the players of the bench task (idea 6): bench_players.py, bench_search.py, bench_thinking.py,
bench_report.py. The tests of the switches auto_grab and pair_overlap are in test_bench_switches.py.

Run: python -m pytest -p no:cacheprovider -q fastenough/design/test_bench_players.py

The paper design's numbers are those of results/tasks_dec08/doc_ideas_A.md, idea 6, sections 4 and 5, on its hand
draw. Items 0 to 4 are flasks a to e, 5 to 9 the plain items p, q, s, m, n. 10 ticks = 1 second.
"""

import dataclasses

import pytest

from fastenough.design import bench_report
from fastenough.design.bench_grid import THERE, State, example_room, legal, make_room, observe, play, room_from
from fastenough.design.bench_players import built_simple, fair_simple, random_play, short_rule
from fastenough.design.bench_search import best_plan, guess, search_player
from fastenough.design.bench_thinking import charged, plan_once_then_fair_simple

A, B, C, D, E, P, Q, S, M, N = range(10)
HOME = ("home",)


def moves(game):
    """(the tick it ended, the command) of every command of a game that is not a wait."""
    return [(ended, command) for _, command, ended in game.commands if command[0] != "wait"]


def every_player(seed):
    """A new copy of every player, by name."""
    return {"random": random_play(seed), "built": built_simple, "fair": fair_simple, "short": short_rule,
            "fair as paper": lambda obs: fair_simple(obs, as_paper=True), "short as paper": lambda obs: short_rule(obs, as_paper=True),
            "search": search_player(seed=seed, rethink=20), "search every tick": search_player(seed=seed),
            "search fixed": search_player(seed=seed, futures=8, fixed=True, rethink=20),
            "foresight": search_player(seed=seed, foresight=True), "one thought": plan_once_then_fair_simple(think_ticks=30),
            "plan once": plan_once_then_fair_simple(), "stand": charged(search_player(seed=seed, rethink=20), 30, "stand"),
            "keep going": charged(search_player(seed=seed, rethink=20), 30, "keep_going"),
            "stand aware": charged(search_player(seed=seed, think=30), 30, "stand"),
            "keep going aware": charged(search_player(seed=seed, think=30), 30, "keep_going"),
            "short stand": charged(short_rule, 30, "stand"), "short keep going": charged(short_rule, 30, "keep_going")}


def test_the_fair_simple_rule_plays_the_papers_hand_line_14_of_24():
    for as_paper in (False, True):
        game = play(example_room(), lambda obs: fair_simple(obs, as_paper))
        assert moves(game) == [(198, ("fetch", C)), (331, ("fetch", E)), (361, ("fetch", N)), (409, HOME),
                               (439, ("fetch", P)), (461, ("fetch", M)), (469, HOME)]
        assert round(game.score * 24) == 14 and (game.caught, game.tipped) == (2, 5)


def test_the_short_rule_scores_the_papers_17_of_24_but_turns_to_c_14_ticks_sooner():
    for as_paper in (False, True):
        game = play(example_room(), lambda obs: short_rule(obs, as_paper))
        # The paper: p 2.2, by a 3.4, leaves a at 9.4, home 10.6, by c 13.0. Here it leaves a at tick 80, not 94: the
        # paper's calculator let the rule look again every 2 s while it stood; here it looks again every tick. From
        # c on (19.8) the two lines are the same.
        assert moves(game)[:4] == [(22, ("fetch", P)), (34, ("go", (3, 1))), (92, HOME), (116, ("go", (6, 1)))]
        assert moves(game)[4:] == [(198, ("fetch", C)), (202, ("go", (5, 1))), (222, ("fetch", B)), (250, ("go", (12, 1))),
                                   (331, ("fetch", E)), (379, HOME), (417, ("fetch", M)), (455, ("fetch", S)), (487, HOME)]
        assert round(game.score * 24) == 17 and (game.caught, game.tipped) == (3, 5)
        assert all(n == 1 for _, c, _ in game.commands if c[0] == "wait" for n in c[1:])  # it stands in waits of one tick


def test_version_1_the_short_rule_saves_everything_as_the_paper_says():
    game = play(example_room(take_early=True), short_rule)
    assert moves(game)[:6] == [(29, ("fetch", A)), (42, ("fetch", B)), (51, ("fetch", C)), (75, HOME), (120, ("fetch", D)),
                               (133, ("fetch", E))]  # the paper: 2.9, 4.2, 5.1, home 7.5, d and e by 13.3
    assert game.score == 1.0 and moves(game)[-1] == (427, HOME)  # "everything is on the strip by 42.7 s"
    assert play(example_room(take_early=True), fair_simple).score < 1.0  # the paper: the fair simple rule is below it


def test_foresight_finds_the_papers_22_of_24_and_is_marked_unfair():
    room = example_room()
    value, line = best_plan(room, State(0, room.start, (THERE,) * 10))
    assert value == 22
    player = search_player(foresight=True)
    game = play(room, player, unfair=True)  # "unfair" is the caller's word
    assert player.foresight and round(game.score * 24) == 22 and [c for _, c in moves(game)] == [c for _, c in line]
    with pytest.raises(KeyError):
        player(observe(room, State(0, room.start, (THERE,) * 10)))  # without the unfair observation it has nothing to read
    with pytest.raises(KeyError):
        play(room, search_player(foresight=True))  # a player cannot switch foresight on for itself
    seen = []

    def claims_foresight(obs):
        seen.append("hidden" in obs)
        return ("wait", 100)

    claims_foresight.foresight = True
    play(room, claims_foresight)
    assert seen == [False] * 5


def test_the_search_player_cannot_see_the_hidden_moments():
    room, start = example_room(), State(0, example_room().start, (THERE,) * 10)
    first = search_player(seed=0)(observe(room, start))
    for draw in range(5):  # the same room, the hidden moments drawn again inside their ranges
        other = example_room(draw=draw)
        assert other.hidden != room.hidden and all(it.lo <= m <= it.hi for it, m in zip(other.items[:5], other.hidden))
        assert search_player(seed=0)(observe(other, start)) == first
        assert plan_once_then_fair_simple()(observe(other, start)) == plan_once_then_fair_simple()(observe(room, start))
    rng_free = guess(observe(room, start))  # the middle of every range, and nothing of the true moments
    assert rng_free == [90, 170, 190, 260, 330] + [None] * 5
    model, _ = room_from(observe(room, start), rng_free)
    assert model.hidden != room.hidden
    # Two rooms that differ only in hidden moments: while what is seen is the same, the commands are the same.
    late = dataclasses.replace(room, hidden=(99, 217, 193, 320, 400) + (None,) * 5)  # d and e moved; a, b, c as before
    seen = {}
    for name, r in (("room", room), ("late", late)):
        inner, seen[name] = search_player(seed=0, rethink=20), []

        def player(obs, inner=inner, log=seen[name]):
            log.append((obs, inner(obs)))
            return log[-1][1]

        play(r, player)
    pairs = list(zip(seen["room"], seen["late"]))
    n = next(i for i, (x, y) in enumerate(pairs) if x[0] != y[0])  # the first question at which the two see different things
    assert n > 20 and all(x[1] == y[1] for x, y in pairs[:n])
    assert pairs[n][0][0]["tick"] >= 205  # d wobbles at 205 in one room only; nothing differed before


def test_every_player_gives_only_legal_commands_on_three_generated_rooms():
    for number in range(3):
        for settings in ({}, {"take_early": True}, {"cut_walk": True}, {"auto_grab": False},
                         {"auto_grab": False, "take_early": True}, {"auto_grab": False, "cut_walk": True}):
            room = make_room(number, **settings)
            for name, player in every_player(number).items():
                if settings and name in ("random", "fair as paper", "short as paper", "short keep going", "short stand",
                                         "search every tick"):
                    continue  # played once, under the default settings, to keep this test short
                new = name in ("search fixed", "one thought", "stand aware", "keep going aware")  # the Dec 8 players
                if new and settings not in ({}, {"auto_grab": False}):
                    continue  # the new players: under the defaults and with auto_grab off
                if len(settings) == 2 and name not in ("built", "fair", "short", "search", "foresight", "plan once", "keep going"):
                    continue  # two switches at once: a core of the players
                asked = []

                def checked(obs, player=player, asked=asked):
                    command = player(obs)
                    assert command is None or legal(obs, command), (name, number, settings, obs["tick"], command)
                    asked.append(command)
                    return command

                game = play(room, checked, unfair=name == "foresight")  # play raises on an illegal command as well
                assert 0.0 <= game.score <= 1.0 and game.caught <= game.tipped <= 5 and asked, name


def test_random_play_averages_under_a_quarter_on_the_example_room():
    scores = [play(example_room(), random_play(seed)).score for seed in range(50)]
    assert sum(scores) / 50 < 0.25
    early = [play(example_room(take_early=True), random_play(seed)).score for seed in range(50)]
    assert sum(early) / 50 < 0.25


def test_the_built_simple_rule_goes_home_after_every_pick_and_never_waits():
    for room in (example_room(), example_room(take_early=True), make_room(0)):
        asked = []

        def player(obs, asked=asked):
            asked.append((obs["in_bag"], built_simple(obs)))
            return asked[-1][1]

        play(room, player)
        assert len(asked) > 5 and all(c is None or c[0] != "wait" for _, c in asked)
        assert all(command == HOME for in_bag, command in asked if in_bag)  # anything in the bag: home
        assert all(len(in_bag) <= 1 for in_bag, _ in asked)
    assert round(play(example_room(), built_simple).score * 24) == 8  # the five plain items and no flask


def test_thinking_time_is_charged_standing_or_going_on():
    room = example_room()
    free = play(room, short_rule)
    assert play(room, charged(short_rule, 0, "stand")) == free and play(room, charged(short_rule, 0, "keep_going")) == free
    stood = play(room, charged(short_rule, 30, "stand"))
    assert stood.commands[0] == (0, ("wait", 30), 30) and stood.commands[1] == (30, ("fetch", P), 52)
    for (_, thought, _), (_, command, _) in zip(stood.commands[::2], stood.commands[1::2]):
        assert thought == ("wait", 30) and command != ("wait", 30)  # a thought of 3 s before every command
    assert stood.score < free.score  # the paper: the short rule made to think 3 s at every question keeps little
    going = play(room, charged(search_player(seed=0, rethink=20), 30, "keep_going"))
    assert going.commands[0] == (0, ("wait", 30), 30)  # no old line at tick 0: it stands through the first thought
    assert going.commands[1][1][0] != "wait" and len(moves(going)) > 5  # after that it acts while it thinks
    with pytest.raises(ValueError):
        charged(short_rule, 30, "run")


def test_with_cut_walk_on_a_plan_made_once_finishes_a_command_that_was_cut():
    player = plan_once_then_fair_simple()
    player.todo = [("wait", 80), ("fetch", N), HOME]  # a wobbles at 99 during the walk to n, c at 193 on the way home
    game = play(example_room(cut_walk=True), player)
    assert game.commands[:5] == [(0, ("wait", 80), 80), (80, ("fetch", N), 100), (100, ("fetch", N), 146),
                                 (146, HOME, 194), (194, HOME, 194)]  # each cut command is given again, no time lost
    assert game.state.where[N] == "saved"
    room = example_room(cut_walk=True)
    assert best_plan(room, State(0, room.start, (THERE,) * 10))[0] == 22  # planned as if no walk were cut
    assert round(play(room, search_player(foresight=True), unfair=True).score * 24) == 22


def test_the_report_refuses_a_sweep_without_the_owners_yes(capsys):
    assert bench_report.main(["--rooms", "4"]) == 2
    assert "the owner's yes" in capsys.readouterr().out
    rows = bench_report.report(range(1), random_plays=2)
    assert len(rows) == 18 and all(0.0 <= mean <= 1.0 and caught <= tipped for _, mean, caught, tipped, _, _ in rows)  # 14 + 4 new
    names = [name for name, *_ in rows]
    assert [n for n in names if "UNFAIR" in n] == ["search with foresight (UNFAIR, upper reference)"]
    assert "search A" in names and "search B" in names and sum("knows it is slow" in n for n in names) == 4  # 2 + 2 new rows
    assert sum("does NOT know it is slow" in n for n in names) == 2 and sum("old reflex, for information" in n for n in names) == 1
    assert "one thought of 30 ticks at the start, then its list, then the fair simple rule (the list never tries a blind grab)" in names
    assert len(bench_report.report(range(1), random_plays=2, only="short rule")) == 2
    assert bench_report.switches(False, True, None).startswith(
        "Bench task. Switches: take_early off (version 2); auto_grab on (today: fetch grabs by itself); pair_overlap off")
    assert "auto_grab OFF" in bench_report.switches(True, False, 0.5) and "take_early ON" in bench_report.switches(True, False, 0.5)
