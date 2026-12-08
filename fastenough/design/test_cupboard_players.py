"""Tests for the players of the hidden cupboards (cupboard_players.py, cupboard_search.py). No simulator, no model.
Rooms 0 to 2 and the example room are seen rooms: every number pinned here is a smoke number, never a result.

Run from the repo root with the project's Python:
    python -X utf8 -m pytest -p no:cacheprovider -q fastenough/design/test_cupboard_players.py
"""

from dataclasses import replace

import pytest

from fastenough.design.cupboard_cart import outcomes
from fastenough.design.cupboard_grid import do, imagine, observe, over, play, score, start, unfair_truth
from fastenough.design.cupboard_players import built_simple, fair_simple, options, random_play, short_rule, trips
from fastenough.design.cupboard_report import FORESIGHT, players
from fastenough.design.cupboard_rooms import example_room, make_room
from fastenough.design.cupboard_search import next_safe, plan, plan_once_then_fair_simple, search_player
from fastenough.design.cupboard_thinking import charged

A, B, C, D, E, F, G, H = range(8)  # the paper's letters for the example room's cupboards
TOP, BOTTOM = (0, 1), (0, 7)  # the example room's two doors


def run(room, player):
    """One run. Returns (points on the strip, [(command, tick it ended)] without the waits at the end, the log)."""
    log = []
    end = play(room, player, log)
    line = [(command, s.t) for _, command, s in log]
    while line and line[-1][0][0] == "wait":
        line.pop()
    return sum(room.cupboards[k][1] for k in end.home), line, log


def test_the_papers_hand_worked_example_reproduces_under_the_short_run_clock():
    """doc_ideas_B.md, idea 12, part 3. The paper's seconds are these ticks divided by 10. The two rules come out
    command for command and tick for tick. The two searches are other programs than the paper's: their points
    are set beside the paper's, and their lines are pinned as they are, not bent to the paper's."""
    room = example_room("short_run")
    points, line, _ = run(room, fair_simple)  # the paper: C, H, E (empty), A (empty), home at 28.0 s: 5 of 8
    assert points == 5 and line == [(("open", C), 90), (("take", C), 100), (("open", H), 118), (("take", H), 128),
                                    (("open", E), 186), (("open", A), 256), (("home", TOP), 280)]
    points, line, _ = run(room, short_rule)  # the paper: A (empty), C, H, E (empty), F, home at 28.4 s: 6 of 8
    assert points == 6 and line == [(("open", A), 46), (("open", C), 116), (("take", C), 126), (("open", H), 144),
                                    (("take", H), 154), (("open", E), 212), (("open", F), 242), (("take", F), 252),
                                    (("home", BOTTOM), 284)]
    points, line, _ = run(room, search_player())  # the paper's best play found: E, C, H, A, B, home at 30.0 s: 6 of 8
    assert points == 6  # the same points by another line, pinned: A, H, C, E, F, home at 28.4 s
    assert [command for command, _ in line if command[0] != "take"] == [
        ("open", A), ("open", H), ("open", C), ("open", E), ("open", F), ("home", BOTTOM)] and line[-1][1] == 284
    points, line, _ = run(room, search_player(truth=unfair_truth(room)))  # the paper with foresight: F, H, C, home,
    assert points == 7  # D, home: 7 of 8. Here the same four cupboards in another order, pinned:
    assert [command for command, _ in line if command[0] != "take"] == [
        ("open", D), ("home", BOTTOM), ("open", F), ("open", H), ("open", C), ("home", TOP)] and line[-1][1] == 284
    assert run(room, built_simple)[0] == 3 and run(room, plan_once_then_fair_simple())[0] == 5  # pinned only


def test_the_rules_count_what_the_paper_says():
    seen = observe(start(example_room("short_run")))
    count = {k: (round(value, 4), round(ticks, 4), kind) for value, ticks, kind, k in trips(seen)}
    assert count[C] == (1.65, 95.5, "open")  # 3 x 0.55; 20 cells x 4 ticks + 10 to open + 0.55 x 10 to pick
    assert count[A] == (1.1, 51.5, "open") and count[E] == (1.1, 55.5, "open")  # A is "nearest for its value"
    assert fair_simple(seen) == ("open", C) and short_rule(seen) == ("open", A) and built_simple(seen) == ("open", C)
    assert len(options(seen)) == 8 + 2 + 9 + 1  # 8 openings, 2 doors, 9 junctions, 1 wait: what random play picks from


def fair_cast(width=6, fillings=3):
    """A fresh copy of every fair player, with a small search so that the tests stay short."""
    thinker = lambda mode: charged(lambda obs: plan(obs, width, fillings), 30, mode)
    return {"fair_simple": fair_simple, "short_rule": short_rule, "built_simple": built_simple,
            "search": search_player(width, fillings), "plan once": plan_once_then_fair_simple(width, fillings),
            "stand": thinker("stand"), "strip_only": thinker("strip_only"), "keep_walking": thinker("keep_walking")}


@pytest.mark.parametrize("clock", ["short_run", "cart"])
def test_no_fair_player_changes_a_command_when_the_hidden_fillings_change(clock):
    """Every fair player is run in the example room. Then every cupboard it never opened is given the opposite
    content, and a fresh copy of the player is run again. It saw the same things, so it must give the same
    commands, to the end of the run. The foresight reference, which is told the contents, must not."""
    room = example_room(clock)
    flipped = replace(room, full={k: not room.full[k] for k in room.full})
    for name in fair_cast():
        assert fair_cast()[name](observe(start(room))) == fair_cast()[name](observe(start(flipped))), name
        _, _, log = run(room, fair_cast()[name])
        never = [k for k, was in enumerate(log[-1][2].seen) if was is None]
        other = replace(room, full={k: room.full[k] != (k in never) for k in room.full})
        _, _, again = run(other, fair_cast()[name])
        assert never and other.full != room.full, name  # something really was changed behind closed doors
        assert [(obs, command) for obs, command, _ in log] == [(obs, command) for obs, command, _ in again], name
    told = lambda rm: run(rm, search_player(6, 3, unfair_truth(rm)))[1]
    assert told(room) != told(flipped)  # the unfair reference does read the contents: the check above has teeth


def test_the_same_room_gives_the_same_game_twice():
    for clock in ("cart", "short_run"):
        room = make_room(1, clock)
        for name in ("fair_simple", "search", "keep_walking"):
            first, second = run(room, fair_cast()[name]), run(make_room(1, clock), fair_cast()[name])
            assert first[:2] == second[:2] and [obs for obs, _, _ in first[2]] == [obs for obs, _, _ in second[2]]
        assert run(room, random_play(1))[1] == run(room, random_play(1))[1]
        assert run(room, random_play(1))[1] != run(room, random_play(2))[1]  # its stream is named by its own seed


@pytest.mark.parametrize("clock", ["cart", "short_run"])
def test_every_player_gives_only_legal_commands_on_rooms_0_to_2(clock):
    """`play` raises ValueError at the first command that may not be given. Every player of the report is run,
    with a small search (width 6, 3 guesses) so that the test stays short. Under the cart, fixed ties as well."""
    for number in range(3):
        for tie in (("random", "NESW") if clock == "cart" and number == 0 else ("random",)):
            room = make_room(number, clock, tie=tie)
            for wording, make in players():
                end = play(room, make(room, number, 6, 3))
                assert over(end) and (end.t == room.run_ticks or end.caught), (wording, number, tie)
                assert 0 <= score(end) <= 1 and (clock == "cart" or not end.caught)


def test_the_fair_rules_and_the_search_are_not_caught_on_the_seen_rooms_and_the_old_rule_is():
    """Pinned on seen rooms, cart at 5 ticks a cell, random ties. Not a result."""
    example = example_room()
    end = play(example, built_simple)  # it believes the list and walks straight at the cart
    assert end.caught and end.t == 36 and score(end) == 0
    for room in [example] + [make_room(number) for number in range(3)]:
        for player in (fair_simple, short_rule, search_player(6, 3)):
            log = []
            assert not play(room, player, log).caught
            for obs, command, _ in log:  # no command it gave is one that its own copy of the rules shows caught
                assert not any(state.caught for state in outcomes(imagine(obs), command))


def test_random_play_averages_under_a_quarter_on_the_example_room():
    """50 plays with seeds 0 to 49. The paper's random play had 0.04 over 200 plays; it chose among openings,
    takes and the two doors only. This one may also walk to a junction or wait, as the maze task's does."""
    for clock, mean in (("short_run", 0.005), ("cart", 0.0)):  # pinned: one play of 100 brought home 2 points
        room = example_room(clock)
        scores = [score(play(room, random_play(seed))) for seed in range(50)]
        assert sum(scores) / 50 < 0.25 and sum(scores) / 50 == pytest.approx(mean)


def test_a_stored_line_leaves_out_a_take_that_found_nothing_and_drops_on_any_other_failure():
    room = example_room("short_run")
    seen = observe(play_to(room, ("open", A)))  # A is empty
    line = [("take", A), ("open", C), ("take", C)]
    assert next_safe(line, seen) == ("open", C) and line == [("take", C)]  # the take from the empty A is left out
    line = [("open", A), ("open", C)]
    assert next_safe(line, seen) is None and line == []  # A is open already: the whole line is dropped
    line = [("take", C), ("open", H)]
    assert next_safe(line, seen) is None and line == []  # C was never opened: that is a failure, not a skip
    late = observe(play_to(room, ("wait", 290)))
    assert plan(late) == [] and plan(observe(start(room)))[0] == ("open", A)  # too late for anything; pinned first step
    cart = example_room()
    first = plan(observe(start(cart)))[0]  # under random ties the first command holds whichever way they fall
    assert not any(state.caught for state in outcomes(start(cart), first))
    with pytest.raises(ValueError):
        charged(plan, 30, "sprint")


def play_to(room, *commands):
    s = start(room)
    for command in commands:
        s = do(s, command)
    return s


def test_the_foresight_reference_is_named_unfair_and_no_other_player_of_the_report_reads_the_contents():
    room = make_room(0)
    flipped = replace(room, full={k: not room.full[k] for k in room.full})
    wordings = [wording for wording, _ in players()]
    assert FORESIGHT.startswith("UNFAIR") and wordings.count(FORESIGHT) == 1
    assert sum(wording.startswith("THE simple rule") for wording in wordings) == 1
    first = lambda make, rm: make(rm, 0, 4, 2)(observe(start(rm)))
    differs = [wording for wording, make in players() if first(make, room) != first(make, flipped)]
    assert differs in ([], [FORESIGHT])  # at tick 0 only the unfair reference can tell the two rooms apart
