"""Tests for the grid version of the follower in the maze: the rules, the follower, the maps and the rooms
(maze_grid.py, maze_follower.py, maze_map.py, maze_rooms.py). No simulator, no model. The players are tested in
test_maze_players.py.

Run from the repo root with the project's Python:
    python -X utf8 -m pytest -p no:cacheprovider -q fastenough/design/test_maze_grid.py
"""

import pytest

from fastenough.design.maze_grid import Room, State, do, imagine, legal, observe, on_floor, over, play, score, start
from fastenough.design.maze_map import facts, maze_of
from fastenough.design.maze_players import built_simple, random_play
from fastenough.design.maze_rooms import LAYOUTS, NAMES, VALUES, check, example_room, make_room

AUTHOR = {"tie": "NESW", "first": "follower"}  # the design author's unwritten conventions; NESW also means the upper door
A, B, C, D, E, F, G, H = range(8)  # the example room's items by the design's letters
# The best play found in the design, part 5, command by command (it is also calc_round2/chk.py).
BEST_PLAY = [("go", (0, 1)), ("go", (0, 7)), ("fetch", H), ("fetch", C), ("go", (10, 4)), ("go", (7, 7)), ("fetch", F),
             ("go", (7, 7)), ("go", (5, 7)), ("go", (2, 7)), ("go", (0, 7)), ("fetch", A), ("go", (4, 1)), ("go", (6, 1)),
             ("go", (8, 1)), ("fetch", E), ("fetch", D), ("go", (2, 4)), ("go", (2, 1)), ("go", (0, 1))]
# The design's "fair simple rule, second by second" as commands, with the tick at which each one ends.
SIMPLE_LINE = [(("go", (0, 7)), 12), (("fetch", A), 70), (("fetch", C), 140), (("fetch", F), 194), (("go", (0, 7)), 226),
               (("fetch", B), 296), (("fetch", E), 370), (("fetch", G), 444)]


def replay(room, commands):
    states = [start(room)]
    for command in commands:
        states.append(do(states[-1], command))
    return states


def scripted(commands):
    """A player that gives the listed commands one after another."""
    left = list(commands)
    return lambda obs: left.pop(0) if left else ("wait", 10)


def test_the_example_room_is_the_room_drawn_in_the_design():
    room, seen = example_room(), facts(example_room().rows)
    assert (len(room.rows[0]), len(room.rows)) == (12, 9) and room.robot == (0, 4) and room.follower == (10, 4)
    assert [room.items[k][1] for k in range(8)] == [2, 1, 3, 1, 2, 1, 1, 2] and room.bag == 3  # A to H, 13 in all
    assert on_floor(start(room)) == [A, C, F, H]
    assert {k: room.items[k][2] for k in (B, D, E, G)} == {B: 50, D: 100, E: 150, G: 200}
    assert seen["doors"] == [(0, 1), (0, 7)] and seen["rings"] == 1 and seen["bays"] == [1, 1, 1, 1, 2, 2, 4]
    assert sorted(room.maze.shelves) == sorted(item[0] for item in room.items.values())
    assert (room.tie, room.first, room.contact, room.follower_ticks) == ("random", "follower", "ends", 6)  # the defaults


def test_the_design_s_best_play_scores_11_of_13_and_is_home_at_tick_432():
    states = replay(example_room(**AUTHOR), BEST_PLAY)
    last, at = states[-1], {s.t: s for s in states}
    assert round(score(last) * 13) == 11 and last.t == 432 and last.robot == (0, 1) and not last.caught
    assert last.home == (A, C, D, E, F, H)
    # the follower's cells the design names: (7,1) at second 3.6, (8,1) at 14.0, (2,2) when A is picked at 26.8
    assert (at[36].follower, at[140].follower, at[268].follower) == ((7, 1), (8, 1), (2, 2))
    assert at[210].home == (C, F, H) and at[106].robot == (8, 4)  # home at 21.0 with 6 points; at H at 10.6


def test_the_author_s_simple_line_of_play_scores_6_of_13_and_a_caught_robot_loses_its_bag():
    states = replay(example_room(**AUTHOR), [command for command, _ in SIMPLE_LINE])
    assert [s.t for s in states[1:]] == [tick for _, tick in SIMPLE_LINE]
    at, last = {s.t: s for s in states}, states[-1]
    assert (at[70].follower, at[140].follower) == ((2, 7), (8, 1)) and at[226].home == (A, C, F)  # as the design says
    assert last.follower == (3, 1) and last.bag == (B, E, G)  # second 44.4: the follower between it and the top door
    caught = do(last, ("go", (0, 1)))
    assert caught.caught and over(caught) and caught.bag == () and caught.home == (A, C, F)
    assert round(score(caught) * 13) == 6  # the bag is lost, what is on the strip counts
    late = do(do(last, ("go", (10, 4))), ("go", (0, 7)))  # the other way round is too long, as the design counts
    assert late.t == 500 and not late.caught and late.robot not in late.room.maze.on_strip and round(score(late) * 13) == 6


def test_at_second_zero_item_a_is_a_tie_and_a_tie_means_caught():
    picked = do(start(example_room(**AUTHOR)), ("fetch", A))
    assert picked.t == 9 * 4 + 10 and picked.bag == (A,)
    back = do(picked, ("go", (4, 1)))
    assert back.caught and back.t == 54  # robot 5.4 s, follower 9 cells at 0.6 s = 5.4 s


def test_who_moves_first_on_one_tick_is_a_setting():
    for first, caught in (("follower", True), ("robot", False)):
        room = Room(LAYOUTS["one_ring"], {}, robot=(5, 1), follower=(3, 1), tie="NESW", first=first)
        s = do(do(start(room), ("wait", 8)), ("go", (6, 1)))  # at tick 12 both step: the follower is one cell behind
        assert s.caught is caught and s.t == 12
        assert caught or (s.robot, s.follower) == ((6, 1), (5, 1))


def test_the_follower_s_offset_and_the_robot_s_tie_are_settings():
    def follower_after(ticks, **settings):  # the follower walks west along the top aisle, toward a robot that stands
        room = Room(LAYOUTS["one_ring"], {}, robot=(2, 1), follower=(10, 1), tie="NESW", **settings)
        return do(start(room), ("wait", ticks)).follower[0]
    assert [follower_after(t) for t in (5, 6, 11, 12)] == [10, 9, 9, 8]  # offset 0: it steps at ticks 6, 12, 18
    assert [follower_after(t, follower_offset=3) for t in (2, 3, 8, 9)] == [10, 9, 9, 8]  # offset 3: at 3, 9, 15
    assert [follower_after(t, follower_offset=-1) for t in (4, 5, 10, 11)] == [10, 9, 9, 8]  # offset -1: at 5, 11
    assert [follower_after(t, follower_offset=6) for t in (5, 6, 12)] == [10, 9, 8]  # a whole step later: as offset 0
    for order, first_cell in (("NESW", (2, 3)), ("SWNE", (2, 5)), ("WSEN", (2, 5)), ("ENWS", (2, 3))):
        # from (2, 4) to (10, 4) it is 14 cells round the top and 14 round the bottom: the robot's tie decides
        one_step = Room(LAYOUTS["one_ring"], {}, robot=(2, 4), follower=None, robot_tie=order, run_ticks=4)
        assert do(start(one_step), ("go", (10, 4))).robot == first_cell
        whole = Room(LAYOUTS["one_ring"], {}, robot=(2, 4), follower=None, robot_tie=order)
        assert (do(start(whole), ("go", (10, 4))).t, do(start(whole), ("go", (10, 4))).robot) == (56, (10, 4))
    with pytest.raises(ValueError):
        example_room(robot_tie="north")


def test_ties_between_ways_and_between_doors_follow_the_setting():
    def after_wait(tie, robot, ticks, seed=0):
        room = Room(LAYOUTS["one_ring"], {}, robot=robot, follower=(10, 4), tie=tie, seed=seed)
        return do(start(room), ("wait", ticks)).follower
    # the robot at (2, 4) is 14 cells away by the top and 14 by the bottom
    assert after_wait("NESW", (2, 4), 6) == (10, 3) and after_wait("SWNE", (2, 4), 6) == (10, 5)
    # the robot in the middle of the strip is equally far from both doors: NESW the upper door, WSEN the lower
    assert after_wait("NESW", (0, 4), 200) == (1, 1) and after_wait("WSEN", (0, 4), 200) == (1, 7)
    assert after_wait("NESW", (0, 6), 200) == (1, 7)  # no tie: the nearer door, whatever the setting
    by_chance = [after_wait("random", (0, 4), 200, seed) for seed in range(20)]
    assert set(by_chance) == {(1, 1), (1, 7)}  # both happen over 20 seeds
    assert by_chance == [after_wait("random", (0, 4), 200, seed) for seed in range(20)]  # and a seed fixes it
    first_turns = {after_wait("random", (2, 4), 6, seed) for seed in range(20)}
    assert first_turns == {(10, 3), (10, 5)}


def test_the_follower_never_enters_the_strip_and_stands_in_front_of_the_nearest_door():
    for rows in LAYOUTS.values():
        maze = maze_of(rows)
        steps = {cell for a in maze.aisles for b in maze.aisles for _, cell in maze.toward(a, b)}
        assert steps <= set(maze.aisles)  # no step the follower can take leads onto the strip or into a shelf
    seen = []
    play(example_room(**AUTHOR), scripted([("wait", 1)] * 300 + [("go", (0, 7))]), seen)
    cells = [s.follower for _, _, s in seen]
    assert all(cell not in maze_of(LAYOUTS["one_ring"]).on_strip for cell in cells)
    assert cells[299] == (1, 1) and cells[150:300] == [(1, 1)] * 150 and cells[-1] == (1, 7)  # it stands, then follows
    for number in range(3):
        log = []
        play(make_room(number, contact="blocks"), random_play(number), log)
        assert log and all(s.follower in s.room.maze.aisles for _, _, s in log)


def test_a_command_is_never_interrupted_and_a_call_is_first_seen_when_it_ends():
    log = []
    play(example_room(**AUTHOR), scripted(BEST_PLAY), log)
    asked = [obs["tick"] for obs, _, _ in log]
    assert asked[:5] == [0, 12, 36, 106, 124]  # the player is asked only when a command has ended
    assert all(later == s.t for (_, _, s), later in zip(log, asked[1:]))
    at = {obs["tick"]: obs for obs, _, _ in log}
    assert sorted(at[36]["items"]) == [A, C, F, H]  # B is called at tick 50 and D at 100, during the fetch of H
    assert sorted(at[106]["items"]) == [A, B, C, D, F] and at[106]["bag"] == {H: 2}  # first seen at second 10.6


def test_contact_blocks_never_ends_a_run_and_the_robot_cannot_pass():
    room = Room(LAYOUTS["one_ring"], {}, robot=(5, 1), follower=(7, 1), tie="NESW", contact="blocks")
    s = do(start(room), ("go", (8, 1)))
    assert s.blocked and not s.caught and (s.t, s.robot, s.follower) == (8, (6, 1), (7, 1))  # neither enters
    assert not do(s, ("go", (4, 1))).blocked  # the next command starts afresh
    assert do(start(Room(LAYOUTS["one_ring"], {}, robot=(5, 1), follower=(7, 1), tie="NESW")), ("go", (8, 1))).caught
    for number in range(3):
        for player in (random_play(number), built_simple):
            end = play(make_room(number, contact="blocks"), player)
            assert not end.caught and end.t == 500
    assert play(example_room(contact="ends"), built_simple).caught  # the same rule under the default


def test_the_observation_holds_no_future_call():
    one = example_room(**AUTHOR)
    items = dict(one.items)
    items[B], items[D], items[E], items[G] = ((3, 4), 3, 77), ((8, 2), 2, 91), ((6, 2), 1, 260), ((5, 5), 1, 499)
    other = Room(one.rows, items, one.robot, one.follower, tie="NESW", seed="other")
    a, b = replay(one, BEST_PLAY[:2]), replay(other, BEST_PLAY[:2])
    assert all(observe(x) == observe(y) for x, y in zip(a, b))  # up to tick 36 nothing has been called in either
    obs = observe(start(one))
    assert sorted(obs["items"]) == [A, C, F, H] and obs["calls_left"] == 4 and len(obs["shelves"]) == 8
    assert "seed" not in obs and "seed" not in obs["rules"]  # the stream that settles random ties is not shown
    copy = imagine(obs)
    assert all(item[2] == 0 for item in copy.room.items.values()) and sorted(copy.room.items) == [A, C, F, H]
    assert copy.room.seed != one.seed and (copy.t, copy.robot, copy.follower) == (0, (0, 4), (10, 4))


def test_the_same_room_number_gives_the_same_room_and_the_same_game():
    assert make_room(7) == make_room(7) and make_room(7) != make_room(8) and make_room(7).items != make_room(12).items
    first, second = [], []
    assert play(make_room(7), random_play(7), first) == play(make_room(7), random_play(7), second)
    assert [(c, s) for _, c, s in first] == [(c, s) for _, c, s in second] and first
    plain, slow = make_room(7), make_room(7, follower_ticks=8, bag=2, tie="WSEN", contact="blocks")
    assert (slow.items, slow.robot, slow.follower) == (plain.items, plain.robot, plain.follower)  # only the settings differ
    more = make_room(7, called=6)
    assert [item[:2] for item in more.items.values()] == [item[:2] for item in plain.items.values()]
    assert sum(item[2] > 0 for item in more.items.values()) == 6 and sum(item[2] > 0 for item in plain.items.values()) == 4
    double = make_room(7, time_scale=2)
    assert (double.robot_ticks, double.follower_ticks, double.pick_ticks, double.run_ticks) == (8, 12, 20, 1000)
    assert [item[2] for item in double.items.values()] == [2 * item[2] for item in plain.items.values()]


def test_five_layouts_are_different_connected_and_built_as_the_design_asks():
    assert len(NAMES) == 5 and len(set(LAYOUTS.values())) == 5
    seen = {name: check(LAYOUTS[name]) for name in NAMES}  # check raises if a drawing cannot be used
    for name, f in seen.items():
        assert f["connected"] and f["one_cell_wide"] and f["rings"] >= 1 and len(f["doors"]) == 2, name
        assert f["bays"] and 1 <= min(f["bays"]) and max(f["bays"]) <= 4 and f["shelves"] >= 8, name
    assert {f["rings"] for f in seen.values()} == {1, 2, 3}
    assert seen["close_doors"]["door_gap"] == 2 and seen["two_rings"]["door_gap"] == 10  # doors near and far apart
    with pytest.raises(ValueError):
        check(("#####", "S.#.#", "S.#.#", "#####"))  # two parts that do not meet, no ring
    for number in range(10):
        room = make_room(number)
        maze = room.maze
        assert room.rows == LAYOUTS[NAMES[number % 5]] and len(room.items) == 8
        assert all(item[0] in maze.shelves for item in room.items.values())
        assert len({item[0] for item in room.items.values()}) == 8
        assert sorted(item[1] for item in room.items.values()) == sorted(VALUES)
        assert room.robot in maze.on_strip and room.follower in maze.junctions
        assert sorted(item[2] for item in room.items.values() if item[2])[0] >= 40
        assert all(item[2] <= 210 for item in room.items.values())


def test_commands_that_may_not_be_given_are_refused():
    s = start(example_room(**AUTHOR))
    for bad in (("fetch", B), ("go", (3, 1)), ("go", (0, 4)), ("wait", 0), ("wait", 1.5), ("jump", 1), "fetch"):
        assert not legal(observe(s), bad)
        with pytest.raises(ValueError):
            do(s, bad)
    full = State(s.room, 0, (0, 4), (10, 4), bag=(A, C, H))
    assert not legal(observe(full), ("fetch", F)) and legal(observe(full), ("go", (0, 1)))
    with pytest.raises(ValueError):
        example_room(tie="north first")
    with pytest.raises(ValueError):
        example_room(contact="bounces")


def test_the_last_tick_counts_and_the_score_can_be_divided_by_another_number():
    on_time = replay(example_room(run_ticks=432, **AUTHOR), BEST_PLAY)[-1]
    assert on_time.t == 432 and round(score(on_time) * 13) == 11  # a step that ends on the last tick is made
    too_late = replay(example_room(run_ticks=431, **AUTHOR), BEST_PLAY[:-1])[-1]
    assert round(score(do(too_late, BEST_PLAY[-1])) * 13) == 6  # one that would end after it is not
    assert score(on_time, out_of=11) == 1.0  # the attack's change 6: divide by the best value found
    alone = make_room(3, follower=False)
    assert alone.follower is None and not play(alone, built_simple).caught  # the control with no follower
