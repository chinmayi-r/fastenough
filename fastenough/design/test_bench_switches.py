"""Tests for the switches of the bench task (idea 6) that are not yet decided, and for the review's fixes of Dec 8.

Run: python -m pytest -p no:cacheprovider -q fastenough/design/test_bench_switches.py

  auto_grab      True (today): "fetch" on a flask stands under it and grabs by itself. False: the player must grab.
  pair_overlap   None (today's rooms), or the chance that a neighbouring pair of flasks tips together.
  think          what a search player knows of its own thinking time (0, today: nothing).
Items 0 to 4 of the example room are flasks a to e, 5 to 9 the plain items p, q, s, m, n. 10 ticks = 1 second.
"""

import dataclasses

import pytest

from fastenough.design.bench_grid import BAG, GONE, RUINED, SAVED, THERE, State, advance, example_room, make_room, observe, play, step
from fastenough.design.bench_players import fair_simple, short_rule
from fastenough.design.bench_rooms import FLASK, forced_pairs
from fastenough.design.bench_search import carry, guess, roll, search_player
from fastenough.design.bench_thinking import charged, plan_once_then_fair_simple

A, B, C, D, E, P, Q, S, M, N = range(10)
HOME = ("home",)


def start_of(room):
    return State(0, room.start, (THERE,) * len(room.items))


def test_with_auto_grab_off_a_fetch_only_walks_and_the_grab_is_the_players():
    room = example_room(auto_grab=False)  # flask a wobbles from tick 99 to 109; a grab must start by tick 104
    under = step(room, start_of(room), ("fetch", A))
    assert (under.tick, under.cell, under.where[A]) == (24, (3, 1), THERE)  # walked under it, and nothing more
    assert step(room, under, ("fetch", A)) == under and advance(room, under, ("fetch", A)) == under._replace(tick=25)
    assert step(room, under, ("grab", A)).where[A] == RUINED  # a grab before the wobble ruins it, as with auto_grab on
    for tick, where in ((99, BAG), (104, BAG), (105, THERE)):
        waited = step(room, under, ("wait", tick - 24))
        assert step(room, waited, ("fetch", A)).where[A] == THERE  # also during the wobble a fetch does not grab
        assert step(room, waited, ("grab", A)).where[A] == where
    stood = play(room, lambda obs: ("fetch", A) if obs["items"][A]["where"] == THERE else None)
    assert stood.state.where[A] == GONE and stood.caught == 0  # standing under it is not enough
    assert stood.commands[1:4] == [(24, ("fetch", A), 25), (25, ("fetch", A), 26), (26, ("fetch", A), 27)]  # asked every tick
    assert step(room, start_of(room), ("fetch", P)).where[P] == BAG  # a plain item is picked as before
    early = example_room(auto_grab=False, take_early=True)  # version 1: the fetch still only walks; the grab takes it
    assert step(early, start_of(early), ("fetch", A)).where[A] == THERE
    assert step(early, start_of(early), ("grab", A)).where[A] == BAG


def test_with_auto_grab_off_the_rules_grab_themselves_and_score_as_with_it_on():
    for player, points, caught in ((fair_simple, 14, 2), (short_rule, 17, 3)):  # the paper's hand draw, both modes
        for auto in (True, False):
            game = play(example_room(auto_grab=auto), player)
            assert (round(game.score * 24), game.caught) == (points, caught)
            assert auto or any(c[0] == "grab" for _, c, _ in game.commands)
    for auto in (True, False):
        game = play(example_room(auto_grab=auto), search_player(foresight=True), unfair=True)
        assert (round(game.score * 24), game.caught) == (22, 4)  # foresight knows the moments: it times its own grabs
    assert play(example_room(auto_grab=False, take_early=True), short_rule).score == 1.0  # version 1 by "grab"


def test_with_auto_grab_off_a_player_charged_2_ticks_catches_and_one_charged_6_never_does():
    # Under a flask, asked at tick t >= h (the wobble's start), a grab must start by h + 5. A player that stands T
    # ticks a thought is asked every T + 1 ticks: sure for T <= 2, never from T = 6 (the review, heading 6).
    for h in range(188, 200):  # the fair simple rule stands under c; c's wobble starts at each phase of its questions
        room = dataclasses.replace(example_room(auto_grab=False), hidden=(99, 217, h, 205, 326) + (None,) * 5)
        for think in (0, 1, 2):
            game = play(room, charged(fair_simple, think, "stand"))
            assert game.state.where[C] in (BAG, SAVED) and game.caught >= 1, (h, think)
        for think in (6, 10, 30):
            assert play(room, charged(fair_simple, think, "stand")).caught == 0, (h, think)
            assert play(room, charged(short_rule, think, "stand")).caught == 0, (h, think)
    caught = [play(dataclasses.replace(example_room(auto_grab=False), hidden=(99, 217, h, 205, 326) + (None,) * 5),
                   charged(fair_simple, 5, "stand")).state.where[C] in (BAG, SAVED) for h in range(188, 200)]
    assert 0 < sum(caught) < 12  # at 5 ticks: only when it happens to be asked on the very tick


def test_with_auto_grab_on_a_100_tick_thinker_still_catches():
    room = example_room()  # today's rule: the standing command waits for the wobble, whatever the thinker's speed
    assert play(room, charged(fair_simple, 100, "stand")).caught >= 1
    once = play(room, plan_once_then_fair_simple(think_ticks=100))
    assert once.caught >= 1 and once.commands[0] == (0, ("wait", 100), 100)
    off = example_room(auto_grab=False)  # the same two thinkers with auto_grab off
    assert play(off, charged(fair_simple, 100, "stand")).caught == 0
    blind = play(off, plan_once_then_fair_simple(think_ticks=100))
    line = [c for _, c, _ in blind.commands if c[0] in ("fetch", "grab")][:3]
    assert all(off.items[c[1]].kind != FLASK for c in line)  # its list holds no flask: a list cannot time a grab


def test_pair_overlap_makes_a_neighbouring_pair_tip_together(capsys):
    # What is counted: rooms 0 to 99 are built, never played. For each chance, forced_pairs reads the hidden moments
    # and says whether the room has a neighbouring pair that forces a choice. Only the three totals and the number of
    # rooms with a neighbouring pair are kept. Rooms 100 to 149 (measured) and 150 to 199 (kept back) are NOT built:
    # until the second review of Dec 8 this test built rooms 0 to 199 and its totals were 9, 53 and 104.
    counts, close = {}, 0
    for p in (None, 0.5, 1.0):
        forced = []
        for number in range(100):
            today, room = make_room(number), make_room(number, pair_overlap=p)
            assert (room.items, room.floor, room.start) == (today.items, today.floor, today.start)  # values and ranges as today
            assert all(it.lo <= m <= it.hi for it, m in zip(room.items, room.hidden) if it.kind == FLASK)
            assert p is not None or room == today
            forced.append(bool(forced_pairs(room)))
            if p == 1.0:
                columns = [it.cell[0] for it in room.items[:5]]
                pair = min(b - a for a, b in zip(columns, columns[1:])) == 1
                close += pair
                assert forced[-1] == pair  # at chance 1 every room with a neighbouring pair has a forced choice
        counts[p] = forced
    assert all(b >= a for a, b in zip(counts[None], counts[0.5])) and all(b >= a for a, b in zip(counts[0.5], counts[1.0]))
    totals = {p: sum(forced) for p, forced in counts.items()}
    with capsys.disabled():
        print(f"\nrooms 0 to 99 with a forced choice: pair_overlap None {totals[None]}, 0.5 {totals[0.5]}, 1.0 {totals[1.0]}"
              f" ({close} rooms have two flasks on neighbouring cells)")
    assert totals == {None: 3, 0.5: 26, 1.0: 58} and close == 58
    assert make_room(0, pair_overlap=0.0) == make_room(0)
    a, b = make_room(0, pair_overlap=1.0).hidden[:2]  # room 0: flasks 0 and 1 are the first neighbouring pair
    assert abs(a - b) <= 3 and forced_pairs(make_room(0, pair_overlap=1.0)) == [(0, 1)]
    wide = sum(bool(forced_pairs(make_room(n, pair_overlap=1.0, pair_within=10))) for n in range(100))  # rooms 0 to 99 again
    assert wide < 58  # starts "within 10 ticks" do not force a choice: 4 ticks apart, both can be caught
    with pytest.raises(ValueError):
        make_room(0, pair_overlap=1.5)
    with pytest.raises(ValueError):
        make_room(0, pair_overlap=0.5, reach=1)


def test_a_forced_choice_lets_one_flask_be_caught_and_not_both():
    room = make_room(0, pair_overlap=1.0)  # flasks 0 and 1 on neighbouring cells, starts 2 ticks apart
    first, second = sorted((0, 1), key=lambda k: room.hidden[k])
    under = State(room.hidden[first], room.stands[first][0], (THERE,) * 10)
    one = step(room, under, ("fetch", first))
    assert one.where[first] == BAG and step(room, one, ("fetch", second)).where[second] != BAG
    moved = room.hidden[first] + 4  # the second wobble 4 ticks after the first: a grab, one step, and a grab that just fits
    apart = dataclasses.replace(room, hidden=tuple(moved if k == second else m for k, m in enumerate(room.hidden)))
    assert (0, 1) in forced_pairs(room) and (0, 1) not in forced_pairs(apart)
    assert step(apart, step(apart, under, ("fetch", first)), ("fetch", second)).where[:2] == (BAG, BAG)


def test_the_search_settings_fixed_futures_and_think():
    room = example_room()
    obs = observe(room, start_of(room))
    player = search_player(futures=8, fixed=True, rethink=20)
    first = [model.hidden for model, _ in player.models(obs)]
    assert first == [model.hidden for model, _ in player.models(obs)] and len(first) == 8  # fixed: the same guesses again
    assert all(it.lo <= m <= it.hi for hidden in first for it, m in zip(room.items[:5], hidden))
    later = observe(room, step(room, start_of(room), ("wait", 150)))  # a is gone; b's and c's ranges have begun
    for before, after in zip(first, [model.hidden for model, _ in player.models(later)]):
        assert all(151 <= m <= it.hi and m >= old for it, m, old in zip(room.items[1:5], after[1:], before[1:]))
    new = search_player(futures=8)
    assert [m.hidden for m, _ in new.models(obs)] != [m.hidden for m, _ in new.models(later)] and new.shares is None
    assert guess(obs, shares=[0.0] * 10)[:5] == [50, 120, 140, 200, 260] and guess(obs, shares=[0.999] * 10)[:5] == [130, 220, 240, 320, 400]
    # Neither new setting lets a search see the hidden moments: the same commands in rooms that differ only in them.
    late = dataclasses.replace(room, hidden=(99, 217, 193, 320, 400) + (None,) * 5)
    for make in (lambda: search_player(futures=8, fixed=True, rethink=20), lambda: charged(search_player(think=30), 30, "stand"),
                 lambda: charged(search_player(think=30), 30, "keep_going")):
        logs = []
        for r in (room, late):
            inner, log = make(), []
            play(r, lambda obs, inner=inner, log=log: log.append((obs, inner(obs))) or log[-1][1])
            logs.append(log)
        same = next(i for i, (x, y) in enumerate(zip(*logs)) if x[0] != y[0])
        assert same >= 2 and all(x[1] == y[1] for x, y in list(zip(*logs))[:same])  # d wobbles at 205 in one room only
        assert logs[0][same][0]["tick"] >= 205 or logs[1][same][0]["tick"] >= 205


def test_a_thinker_that_knows_it_is_slow():
    room = example_room()
    model, state = room, start_of(room)
    only_p = lambda obs: ("fetch", P) if obs["items"][P]["where"] == THERE else HOME if obs["in_bag"] else None
    quick = dataclasses.replace(model, end=60)
    assert roll(quick, state, only_p) == 2  # p at tick 22, home at 34
    assert roll(quick, state, only_p, think=10) == 2  # 10, p at 32, 42, home at 54
    assert roll(quick, state, only_p, think=30) == 0  # 30, p at 52, and the second thought does not end by tick 60
    assert carry(room, state, [("fetch", P), HOME], 30)[:2] == (34, (0, 4))  # the old list is at its first question after 30
    assert carry(room, state, [], 30).tick == 30 and carry(room, state, [HOME, ("fetch", P)], 10).tick == 22  # empty home skipped
    for known in (0, 30):  # a keep-going thinker charged 30 ticks: the lists of one that knows it, and of one that does not
        inner, lines = search_player(seed=0, think=known), []
        whole = inner.line
        inner.line = lambda obs, old=(), whole=whole, lines=lines: lines.append(whole(obs, old)) or lines[-1]
        game = play(room, charged(inner, 30, "keep_going"))
        opens = [line[0][0] for line in lines if line]
        assert game.commands[0] == (0, ("wait", 30), 30) and len(opens) > 3
        if known:
            assert all(name in ("fetch", "home") for name in opens)  # no list opens with a "go" or a short wait
        else:
            assert "go" in opens  # today's default: the row "does NOT know it is slow"
    once = plan_once_then_fair_simple(think_ticks=30)
    game = play(room, once)
    assert game.commands[0] == (0, ("wait", 30), 30) and game.commands[1][0] == 30 and game.commands[1][1][0] == "fetch"
    assert play(room, plan_once_then_fair_simple(think_ticks=0)) == play(room, plan_once_then_fair_simple())
