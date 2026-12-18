"""Tests for the follower's ties under tie="random": the draws counted by the follower's steps, the time dial cell
for cell, every way the ties can fall (maze_ties.py), the guards built on it in the rules and in the search, and
that the seed of the hidden draws reaches no fair player. No simulator, no model. Rooms 0 to 2 are seen rooms.

Run from the repo root with the project's Python:
    python -X utf8 -m pytest -p no:cacheprovider -q fastenough/design/test_maze_ties.py
"""

from dataclasses import replace
from functools import partial

from fastenough.design import maze_ties
from fastenough.design.maze_grid import Room, State, do, imagine, observe, over, play, problem, score, start
from fastenough.design.maze_players import fair_simple, random_play, safe_now
from fastenough.design.maze_replayed import author_simple
from fastenough.design.maze_report import FORESIGHT, PLAYERS
from fastenough.design.maze_rooms import LAYOUTS, make_room
from fastenough.design.maze_search import plan, plan_once_then_stand, search_player
from fastenough.design.maze_thinking import charged
from fastenough.design.maze_ties import holds, outcomes, way_home

RING = LAYOUTS["one_ring"]
FETCH = ("fetch", 0)


def fork_room(**settings):
    """One item in the bay at (8, 2), the robot at the bottom door, the follower at (10, 5). While the robot walks
    in, the follower meets one tie. Over the top it is at the bay's mouth first and the robot is caught at tick 60.
    Round the bottom it trails behind and the fetch ends at tick 70 with the follower far off at (2, 6)."""
    return Room(RING, {0: ((8, 2), 1, 0)}, robot=(0, 7), follower=(10, 5), **settings)


def seen(s):
    return (s.t, s.robot, s.follower, s.bag, s.home, s.caught)


def test_a_random_tie_is_drawn_by_the_follower_s_step_count_not_by_the_tick():
    def first_turn(scale, seed):  # the robot at (2, 4) is 14 cells away by the top and 14 by the bottom
        room = Room(RING, {}, robot=(2, 4), follower=(10, 4), seed=seed, follower_ticks=6 * scale)
        return do(start(room), ("wait", 6 * scale)).follower
    turns = [first_turn(1, seed) for seed in range(20)]
    assert set(turns) == {(10, 3), (10, 5)}
    assert turns == [first_turn(2, seed) for seed in range(20)] == [first_turn(5, seed) for seed in range(20)]


def test_the_time_dial_leaves_the_game_the_same_cell_for_cell():
    ties_matter = 0
    for number in range(3):
        for extra in ({}, {"follower_offset": 2}, {"tie": "NESW"}):
            log = []
            play(make_room(number, **extra), fair_simple, log)  # a line of play recorded at time_scale 1
            for scale in (2, 3):
                s = start(make_room(number, time_scale=scale, **extra))
                assert (s.room.robot_ticks, s.room.follower_ticks, s.room.pick_ticks) == (4 * scale, 6 * scale, 10 * scale)
                for _, command, after in log:
                    s = do(s, (command[0], command[1] * scale) if command[0] == "wait" else command)
                    assert seen(s) == (scale * after.t,) + seen(after)[1:], (number, extra, scale, command)
            if not extra:  # the same line in a room with other draws: the follower must go another way somewhere,
                s = start(replace(make_room(number), seed="other draws"))  # or this test would say nothing of ties
                for _, command, after in log:
                    s = s if problem(s, command) else do(s, command)
                    if seen(s) != seen(after):
                        ties_matter += 1
                        break
    assert ties_matter >= 1


def test_outcomes_holds_every_way_the_ties_can_fall_and_one_way_under_a_fixed_order():
    top, bottom = do(start(fork_room(tie="NESW")), FETCH), do(start(fork_room(tie="SWNE")), FETCH)
    assert (top.t, top.caught, top.follower) == (60, True, (8, 1))
    assert (bottom.t, bottom.caught, bottom.follower, bottom.bag) == (70, False, (2, 6), (0,))
    both = outcomes(start(fork_room()), FETCH)
    assert sorted(seen(end)[:3] + (end.caught,) for end in both) == [(60, (8, 1), (8, 1), True), (70, (8, 2), (2, 6), False)]
    assert all(end.room == fork_room() for end in both)  # each is a state of the room that was asked about
    assert [seen(end) for end in outcomes(start(fork_room(tie="NESW")), FETCH)] == [seen(top)]
    for seed in range(12):  # whatever the room draws, what happens is one of the outcomes
        assert seen(do(start(fork_room(seed=seed)), FETCH)) in [seen(end) for end in both]
    for number in range(3):  # and so it is in whole games: a player's copy of the rules holds what the room then does
        for player in (fair_simple, random_play(number), random_play(number + 7)):
            log = []
            play(make_room(number), player, log)
            for obs, command, after in log:
                assert (after.t, after.robot, after.follower, after.caught) in [
                    (end.t, end.robot, end.follower, end.caught) for end in outcomes(imagine(obs), command)]


def test_a_command_with_too_many_outcomes_counts_as_unsafe(monkeypatch):
    s = start(fork_room())
    assert len(outcomes(s, ("go", (0, 1)))) == 2 and holds(s, ("go", (0, 1)))  # along the strip: nothing can go wrong
    monkeypatch.setattr(maze_ties, "MOST", 1)
    ends = outcomes(s, ("go", (0, 1)))
    assert ends[-1].caught and not holds(s, ("go", (0, 1)))


def test_no_rule_and_no_search_gives_a_command_that_is_caught_if_the_tie_falls_the_other_way():
    lucky, unlucky = start(fork_room(tie="ESWN")), start(fork_room(tie="NESW"))
    by_chance = State(fork_room(), 24, (0, 7), (10, 5))  # the same moment 24 ticks on, ties by chance. At this tick
    search = partial(search_player, width=10)             # the copy's one guess of the ties is the lucky one:
    assert not do(imagine(observe(by_chance)), FETCH).caught  # it says "not caught", and must not be trusted
    assert sorted((end.t, end.caught) for end in outcomes(by_chance, FETCH)) == [(84, True), (94, False)]
    assert holds(lucky, FETCH) and not holds(unlucky, FETCH) and not holds(by_chance, FETCH)
    for home in (None, "one_stop"):
        assert safe_now(lucky, 0, 2, home) and not safe_now(unlucky, 0, 2, home) and not safe_now(by_chance, 0, 2, home)
    for player in (fair_simple, author_simple, search):
        assert player(observe(lucky)) == FETCH  # a fixed order that is known to fall well: straight for the item
        assert player(observe(by_chance)) != FETCH
    assert plan(observe(by_chance), 10)[0] != FETCH and FETCH in plan(observe(by_chance), 10)
    straight = [do(start(fork_room(seed=seed)), FETCH).caught for seed in range(6)]
    assert True in straight and False in straight  # over these seeds the room's draws fall both ways
    for seed in range(6):  # and nobody is caught in any of them; the rule and the search still bring the item home
        ends = [play(fork_room(seed=seed), player) for player in (fair_simple, search, author_simple, plan_once_then_stand(10))]
        assert not any(end.caught for end in ends), seed
        assert score(ends[0]) == score(ends[1]) == 1.0
    shut = start(Room(RING, {}, robot=(8, 2), follower=(8, 1)))  # at the end of a bay, the follower at its mouth
    assert not holds(shut, ("wait", 1)) and not over(do(shut, ("wait", 1)))  # not caught yet, but shut in


def test_a_player_that_gives_only_commands_that_hold_always_has_a_way_home_and_is_never_caught():
    """Rooms 0 to 2 with the follower at 5 ticks a cell, ties by chance. With the first version of `holds` (one
    walk on that is not caught) a plan-once player and the walking thinker were caught here, in rooms 1 and 0."""
    planner = partial(plan, width=6)
    for number in range(3):
        room, log = make_room(number, follower_ticks=5), []
        assert not play(room, partial(search_player, width=6), log).caught
        for obs, command, after in log:  # after every command of the search a way home that cannot fail is left
            at_home = over(after) or after.robot in room.maze.on_strip
            assert at_home or way_home(imagine(observe(after))) is not None, (number, obs["tick"], command)
        for player in (plan_once_then_stand(6), charged(planner, 30, "strip_only"), charged(planner, 30, "keep_walking"),
                       charged(planner, 100, "keep_walking")):
            assert not play(room, player).caught, number
    far_off, at_the_mouth = State(fork_room(), 0, (8, 2), (2, 6)), State(fork_room(), 0, (8, 2), (8, 1))
    assert way_home(State(fork_room(), 0, (8, 2), (10, 7))) == ("go", (0, 1))  # the follower behind: straight home
    assert way_home(far_off) == ("go", (10, 4))  # pinned: a walk to either door would meet the follower head-on,
    stop = do(far_off, ("go", (10, 4)))          # so first away from it to a junction, and from there a door is sure
    assert way_home(stop) in (("go", (0, 1)), ("go", (0, 7))) and way_home(at_the_mouth) is None  # none when shut in


def test_two_rooms_that_differ_only_in_the_seed_get_the_same_command_from_every_fair_player():
    fair = [(wording, make) for wording, make in PLAYERS if wording != FORESIGHT]
    assert len(fair) == len(PLAYERS) - 1
    diverged = 0
    for number in range(3):
        one = make_room(number)
        two = replace(one, seed="other draws")
        assert one != two and replace(two, seed=one.seed) == one  # nothing else differs
        for wording, make in fair:
            first, second, a, b = make(one, number, 4), make(two, number, 4), start(one), start(two)
            while not over(a) and not over(b):
                if observe(a) != observe(b):  # the ties have fallen differently and the players can see it
                    diverged += 1
                    break
                command = first(observe(a))
                assert command == second(observe(b)), (wording, number, a.t)
                a, b = do(a, command), do(b, command)
    assert diverged >= 3  # the seed does change the game, so the equal commands above are not an accident
