"""Tests for the rules of the bench task (idea 6): bench_grid.py and bench_rooms.py. No simulator, no model.

Run: python -m pytest -p no:cacheprovider -q fastenough/design/test_bench_grid.py

The hand lines are those of the paper design, results/tasks_dec08/doc_ideas_A.md, idea 6, sections 4 and 5. The
paper counts in seconds; here 10 ticks = 1 second, so its "19.8" is tick 198. Items 0 to 4 are flasks a to e,
5 to 9 the plain items p, q, s, m, n.
"""

import dataclasses

import pytest

from fastenough.design.bench_grid import (BAG, GONE, RUINED, SAVED, THERE, WASTED, State, advance, example_room, legal,
                                          make_room, observe, play, room_from, step)
from fastenough.design.bench_rooms import SETTINGS, connected

A, B, C, D, E, P, Q, S, M, N = range(10)
HOME = ("home",)


def script(commands):
    """A player that gives a fixed list of commands, whatever it sees."""
    todo = list(commands)
    return lambda obs: todo.pop(0) if todo else None


def ends(game):
    """The tick each command of a game ended."""
    return [ended for _, _, ended in game.commands]


def fetch(*items):
    return [("fetch", k) for k in items]


def test_the_example_room_is_the_paper_designs():
    room = example_room()
    assert room.size == (14, 8) and room.start == (0, 4) and room.strip == tuple((0, y) for y in range(1, 7))
    assert [it.value for it in room.items] == [2, 3, 5, 2, 4, 2, 1, 2, 1, 2] and room.total == 24
    assert [(it.lo, it.hi) for it in room.items[:5]] == [(50, 130), (120, 220), (140, 240), (200, 320), (260, 400)]
    assert [s[0] for s in room.stands] == [(3, 1), (5, 1), (6, 1), (10, 1), (12, 1), (3, 4), (10, 4), (8, 5), (2, 6), (12, 6)]
    assert room.hidden[:5] == (99, 217, 193, 205, 326) and len(room.floor) == 13 * 6 - 4 and connected(room)
    assert room.side_cells() == 1  # the paper's "reach": one cell to the side can still be caught, two cannot


def test_hand_line_of_the_fair_simple_rule_scores_14_of_24():
    game = play(example_room(), script(fetch(C, E, N) + [HOME] + fetch(P, M) + [HOME]))
    assert ends(game)[:7] == [198, 331, 361, 409, 439, 461, 469]  # the paper: 19.8, 33.1, 36.1, 40.9, 43.9, 46.1, 46.9
    assert round(game.score * 24) == 14 and (game.caught, game.tipped) == (2, 5)


def test_hand_line_of_the_short_rule_scores_17_of_24():
    stand = lambda cell, until: [("go", cell)] + [("wait", 1)] * until
    line = fetch(P) + stand((3, 1), 60) + [HOME] + stand((6, 1), 63) + fetch(C) + stand((5, 1), 15) + fetch(B)
    line += stand((12, 1), 76) + fetch(E) + [HOME] + fetch(M, S) + [HOME]
    game = play(example_room(), script(line))
    done = [(ended, c) for _, c, ended in game.commands if c[0] != "wait"]
    # the paper: p 2.2, by a 3.4, leaves at 9.4, home 10.6, by c 13.0, c 19.8, by b 20.2, b 22.2, by e 25.0, e 33.1,
    # home 37.9, then m and s, home 48.7
    assert [tick for tick, _ in done] == [22, 34, 106, 130, 198, 202, 222, 250, 331, 379, 417, 455, 487]
    assert round(game.score * 24) == 17 and game.state.where[A] == GONE and game.state.where[D] == GONE


def test_hand_line_of_the_best_play_found_scores_18_of_24():
    game = play(example_room(), script(fetch(M, S) + [HOME] + fetch(A, C, B, E) + [HOME] + fetch(P, Q) + [HOME]))
    assert ends(game)[2] == 96 and ends(game)[3] == 124 and game.state.where[A] == GONE  # home 9.6; a is found gone
    assert ends(game)[4:8] == [198, 222, 331, 379] and ends(game)[-1] == 491  # c 19.8, b 22.2, e 33.1, home 37.9, 49.1
    assert round(game.score * 24) == 18


def test_hand_line_with_foresight_scores_22_of_24():
    game = play(example_room(), script(fetch(P, S, A) + [HOME] + fetch(M, C, B) + [HOME] + fetch(Q, E, N) + [HOME]))
    assert [ends(game)[i] for i in (2, 5, 6, 9, 11)] == [104, 198, 222, 331, 409]  # a 10.4, c 19.8, b 22.2, e 33.1, 40.9
    assert round(game.score * 24) == 22 and game.state.where[D] == GONE and (game.caught, game.tipped) == (4, 5)


def test_hand_line_of_version_1_saves_everything_by_tick_427():
    line = fetch(A, B, C) + [HOME] + fetch(D, E, Q) + [HOME] + fetch(P, M, S) + [HOME] + fetch(N) + [HOME]
    game = play(example_room(take_early=True), script(line))
    assert ends(game)[:4] == [29, 42, 51, 75] and ends(game)[5] == 133 and ends(game)[-1] == 427  # 2.9, 4.2, 5.1, 7.5, 13.3, 42.7
    assert game.score == 1.0 and (game.caught, game.tipped) == (0, 0)  # taken before they tip: none is "caught"


def test_a_flask_not_grabbed_within_its_wobble_is_gone():
    room = example_room()  # flask a wobbles from tick 99 to 109; a grab takes 5, so it must start by 104
    under = State(104, (3, 1), (THERE,) * 10)
    assert step(room, under, ("fetch", A)).where[A] == BAG and step(room, under, ("fetch", A)).tick == 109
    late = step(room, under._replace(tick=105), ("fetch", A))
    assert late.where[A] == THERE and late.tick == 105  # too late to end inside the wobble: nothing happens
    assert step(room, late, ("wait", 4)).where[A] == GONE
    one_aside, two_aside = under._replace(tick=99, cell=(4, 1)), under._replace(tick=99, cell=(5, 1))
    assert step(room, one_aside, ("fetch", A)).where[A] == BAG and step(room, two_aside, ("fetch", A)).where[A] == THERE
    game = play(room, script([("wait", 120)]))  # then nothing more: the run goes on to its end without the player
    assert game.state.where[:5] == (GONE,) * 5 and (game.caught, game.tipped) == (0, 5) and game.score == 0.0
    assert not legal(observe(room, game.state), ("fetch", A))  # a gone flask cannot be asked for


def test_with_take_early_off_an_early_grab_is_worth_nothing():
    for early, where, score in ((False, WASTED, 0.0), (True, SAVED, 2 / 24)):
        room = example_room(take_early=early)
        grabbed = step(room, State(0, room.start, (THERE,) * 10), ("grab", A))
        assert grabbed.tick == 6 * 4 + 5 and grabbed.where[A] == (BAG if early else RUINED)
        assert observe(room, grabbed)["in_bag"] == (A,)  # ruined or not, it fills a place in the bag
        game = play(room, script([("grab", A), HOME]))
        assert game.state.where[A] == where and game.score == score
    fetched = step(example_room(), State(0, (0, 4), (THERE,) * 10), ("fetch", A))
    assert fetched.tick == 104 and fetched.where[A] == BAG  # "fetch" stands under it until it wobbles: never early


def test_a_command_is_never_interrupted_unless_cut_walk_is_on():
    room, start = example_room(), State(80, (0, 4), (THERE,) * 10)
    whole = step(room, start, ("fetch", N))  # 14 cells and a pick; flask a starts to wobble at 99, on the way
    assert whole.tick == 80 + 14 * 4 + 10 and whole.where[N] == BAG and whole.cell == (12, 6) and whole.where[A] == GONE
    cut = step(example_room(cut_walk=True), start, ("fetch", N))
    assert cut.tick == 100 and cut.where[N] == THERE and cut.cell == (5, 4)  # stopped at the next cell, 5 cells on
    asked, line = [], script(fetch(N) + [HOME] + fetch(C))

    def player(obs):
        asked.append(obs["tick"])
        return line(obs)

    play(room, player)
    assert asked == [0, 66, 114, 198]  # asked only when a command has ended, also while a, at 99, wobbled and went


def test_the_observation_holds_no_hidden_moment():
    room = example_room()
    other = dataclasses.replace(room, hidden=(130, 120, 240, 320, 260) + (None,) * 5)
    start = State(0, room.start, (THERE,) * 10)
    obs = observe(room, start)
    assert obs == observe(other, start) and "hidden" not in obs and all(i["since"] is None for i in obs["items"])
    assert observe(room, start, unfair=True)["hidden"] == room.hidden
    at_99 = observe(room, start._replace(tick=99))
    assert [i["since"] for i in at_99["items"]] == [99] + [None] * 9  # a wobble is seen the tick it starts, not before
    assert observe(room, start._replace(tick=98)) == observe(other, start._replace(tick=98))
    model, state = room_from(at_99, [99, 150, 150, 250, 300] + [None] * 5)
    assert state == start._replace(tick=99) and model.floor == room.floor and model.items == room.items
    assert step(dataclasses.replace(model, hidden=room.hidden), state, ("fetch", C)) == step(room, state, ("fetch", C))
    # The exact keys of an observation: a new key (a room's name or number, a moment) must be put here on purpose.
    keys = {"tick", "robot", "items", "floor", "strip", "size", "in_bag", "saved", "total"} | set(SETTINGS)
    assert set(obs) == keys and len(obs) == len(keys) == 19 and "name" not in obs
    assert set(observe(room, start, unfair=True)) == keys | {"hidden"}
    assert all(set(i) == {"id", "kind", "cell", "stand", "value", "range", "where", "since"} for i in at_99["items"])


def test_a_command_that_changes_nothing_costs_one_tick():
    room = example_room()
    start = State(0, room.start, (THERE,) * 10)
    for nothing in (("go", room.start), HOME):  # a walk to where it stands; a trip home on the strip with an empty bag
        assert step(room, start, nothing) == start  # the bare rule: nothing changes, not even the tick
        assert advance(room, start, nothing) == start._replace(tick=1)
    gone = step(room, start, ("wait", 120))  # a is gone; b's range has begun
    copy = dataclasses.replace(room, hidden=(209,) + room.hidden[1:])  # in this copy flask a wobbles from tick 209
    late = step(copy, start._replace(cell=(3, 1)), ("wait", 215))  # under a, six ticks after its wobble began
    assert late.where[A] == THERE and step(copy, late, ("fetch", A)) == late  # too late to grab: nothing happens
    assert advance(copy, late, ("fetch", A)) == late._replace(tick=216)
    assert advance(room, gone, ("wait", 3)).tick == 123  # a command that does change something costs what it costs
    game = play(room, script([("go", room.start), HOME, ("go", (1, 4))]))
    assert game.commands == [(0, ("go", (0, 4)), 1), (1, HOME, 2), (2, ("go", (1, 4)), 6)]
    assert play(dataclasses.replace(room, end=3), script([("go", room.start)] * 9)).commands[-1][2] == 3  # never past the end


def test_only_home_saves_and_the_score_is_the_share_on_the_strip():
    room = example_room()
    walked = play(room, script(fetch(P) + [("go", (0, 4))]))
    assert walked.score == 0.0 and walked.state.where[P] == BAG  # on the strip, but the bag was never put down
    assert play(room, script(fetch(P) + [HOME])).score == 2 / 24
    late = play(room, script([("wait", 480)] + fetch(P) + [HOME]))
    assert late.state.where[P] == THERE and late.score == 0.0  # a pick that cannot end by tick 500 does not happen


def test_illegal_commands_are_refused():
    room = example_room()
    obs = observe(room, State(0, room.start, (THERE,) * 10))
    for bad in (("fetch", 10), ("fetch", -1), ("grab", P), ("go", (4, 3)), ("go", (3, 0)), ("wait", 0), ("wait", 1.5),
                ("home", 1), ("jump",), "home", None, ("fetch", 1.0)):
        assert not legal(obs, bad)
    assert all(legal(obs, c) for c in (("fetch", A), ("fetch", P), ("grab", A), ("go", (12, 6)), ("wait", 1), HOME))
    with pytest.raises(ValueError):
        play(room, script(fetch(P, M, S, Q)))  # the bag holds 3: a fourth fetch is illegal
    with pytest.raises(ValueError):
        play(room, script(fetch(P, P)))  # p is no longer there


def test_the_same_room_number_gives_the_same_room_and_game_twice():
    from fastenough.design.bench_players import random_play, short_rule  # pylint: disable=import-outside-toplevel
    for number in range(3):
        assert make_room(number) == make_room(number) and make_room(number) != make_room(number + 1)
        assert play(make_room(number), short_rule) == play(make_room(number), short_rule)
        assert play(make_room(number), random_play(7)) == play(make_room(number), random_play(7))
        again = make_room(number, draw=1)  # the hidden moments drawn again: the same room, other moments
        assert again.items == make_room(number).items and again.hidden != make_room(number).hidden
        for name, value in (("wobble", 6), ("grab", 3), ("bag", 2), ("take_early", True), ("cut_walk", True),
                            ("auto_grab", False), ("step", 3), ("pick", 8)):
            changed = make_room(number, **{name: value})
            assert (changed.items, changed.floor, changed.start, changed.hidden) == (
                make_room(number).items, make_room(number).floor, make_room(number).start, make_room(number).hidden)
        short = make_room(number, end=400)  # `end` keeps the layout but cuts the shown ranges at tick end - 100
        assert (short.floor, short.start, [it[:3] for it in short.items]) == (
            make_room(number).floor, make_room(number).start, [it[:3] for it in make_room(number).items])
        assert all(it.hi <= 300 for it in short.items[:5])
        wide = make_room(number, range_widths=(150, 150))
        assert [it.cell for it in wide.items] == [it.cell for it in make_room(number).items]
    assert (make_room(0).items[1][3:], make_room(0, end=400).items[1][3:]) == ((203, 336), (203, 300))
    assert make_room(0, end=400).hidden != make_room(0).hidden  # so `end` is the one setting of Room that changes a room


def test_generated_rooms_are_connected_and_some_are_close_and_some_are_not():
    close = []
    for number in range(30):
        room = make_room(number)
        flasks, plain = room.items[:5], room.items[5:]
        assert connected(room) and room.start in room.strip and len(room.items) == 10
        assert all(it.kind == "flask" and it.cell[1] == 0 and (it.cell[0], 1) in room.floor for it in flasks)
        assert all(it.kind == "plain" and it.cell in room.floor and it.cell not in room.strip for it in plain)
        assert len({it.cell for it in room.items}) == 10
        assert all(50 <= it.lo <= m <= it.hi <= 400 for it, m in zip(flasks, room.hidden))
        columns = [it.cell[0] for it in flasks]
        close.append(min(b - a for a, b in zip(columns, columns[1:])) == 1)
        if close[-1]:  # the first neighbouring pair can tip close together: their ranges overlap
            i = next(i for i in range(4) if columns[i + 1] - columns[i] == 1)
            assert flasks[i].lo <= flasks[i + 1].lo <= flasks[i].hi
    assert 5 <= sum(close) <= 25
    assert len(make_room(0, n_flasks=3, n_plain=2).items) == 5 and connected(make_room(0, size=(20, 10)))


def test_the_room_maker_raises_an_error_when_no_columns_fit():
    refused = 0
    for number in range(12):  # 9 flasks on 12 bench cells always have neighbours: a "not close" room cannot be made
        try:
            columns = [it.cell[0] for it in make_room(number, n_flasks=9).items[:9]]
            assert min(b - a for a, b in zip(columns, columns[1:])) == 1
        except ValueError as error:
            refused += 1
            assert "not close" in str(error)
    assert 1 <= refused <= 11  # some coins say "close" and those rooms are made; the others are refused, not kept
