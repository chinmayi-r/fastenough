"""Tests for the rules of the hidden cupboards (cupboard_grid.py, cupboard_rooms.py, cupboard_belief.py,
cupboard_cart.py). No simulator, no model. Rooms 0 to 2 and the example room are seen rooms.

Run from the repo root with the project's Python:
    python -X utf8 -m pytest -p no:cacheprovider -q fastenough/design/test_cupboard_grid.py
"""

import random
from dataclasses import replace

import pytest

from fastenough.design import maze_grid, maze_rooms
from fastenough.design.cupboard_belief import full_chances, guess_fillings, worked_chance, zone_chances
from fastenough.design.cupboard_cart import safe_now
from fastenough.design.cupboard_grid import (CHANCES, Room, closed, do, imagine, inside, legal, mirror, observe, over,
                                             problem, score, start, unfair_truth)
from fastenough.design.cupboard_rooms import draw_fill, example_room, make_room, zone_of

A, B, C, D, E, F, G, H = range(8)  # the paper's letters for the example room's cupboards
KEYS = ["tick", "run_ticks", "clock", "robot", "follower", "blocked", "bag", "bag_size", "banked", "list", "zones",
        "chances", "opened", "inside", "map", "doors", "junctions", "rules"]


def after(room, *commands):
    s = start(room)
    for command in commands:
        s = do(s, command)
    return s


def test_the_example_room_is_the_papers():
    room = example_room("short_run")
    assert {k: room.cupboards[k][1] for k in range(8)} == {A: 2, B: 1, C: 3, D: 1, E: 2, F: 1, G: 1, H: 2}
    assert observe(start(room))["zones"] == {"top": [A, B, G], "right": [C, H], "bottom": [D, E, F]}
    assert [k for k in range(8) if not room.full[k]] == [A, E, G]  # the paper's draw: really there 8 points
    assert sum(room.cupboards[k][1] for k in range(8) if room.full[k]) == 8
    assert (room.run_ticks, room.follower, room.robot, room.chances) == (300, None, (0, 4), (0.5, 0.2, 0.9))
    cart = example_room()  # the default clock is the cart
    assert (cart.clock, cart.run_ticks, cart.follower, cart.follower_ticks) == ("cart", 500, (10, 4), 5)
    assert (cart.robot_ticks, cart.open_ticks, cart.pick_ticks, cart.bag) == (4, 10, 10, 3)


def test_the_durations_are_the_papers_and_the_last_tick_counts():
    room = example_room("short_run")
    s = do(start(room), ("open", C))  # the paper: 20 cells and 1 s to open, 9.0 s
    assert (s.t, s.robot, s.seen[C], s.bag) == (90, (6, 4), True, ())
    s = do(s, ("take", C))
    assert (s.t, s.bag, inside(s)) == (100, (C,), [])
    s = do(do(s, ("open", H)), ("take", H))  # 2 cells, open, take: 12.8 s
    assert (s.t, s.bag) == (128, (C, H))
    home = do(s, ("home", (0, 1)))  # H to the top door: 15 cells
    assert (home.t, home.bag, home.home, score(home)) == (188, (), (C, H), 5 / 8)
    late = do(do(s, ("wait", 112)), ("home", (0, 1)))  # it steps onto the strip exactly on the last tick: counts
    assert (late.t, late.home, over(late)) == (300, (C, H), True)
    too_late = do(do(s, ("wait", 114)), ("home", (0, 1)))  # two ticks later the last step is not made
    assert (too_late.t, too_late.home, score(too_late)) == (300, (), 0)
    cut = do(do(start(room), ("wait", 215)), ("open", C))  # the opening would end at tick 305: it shows nothing
    assert (cut.t, cut.seen[C], closed(cut) == list(range(8))) == (300, None, True)


def test_taking_from_an_unopened_cupboard_is_illegal_and_so_are_the_other_refused_commands():
    room = example_room("short_run")
    s = start(room)
    assert problem(s, ("take", C)) and not legal(observe(s), ("take", C))
    with pytest.raises(ValueError):
        do(s, ("take", C))
    s = do(s, ("open", A))  # A is empty
    assert s.seen[A] is False and problem(s, ("take", A)) and problem(s, ("open", A))  # nothing to take; not twice
    s = do(do(s, ("open", C)), ("take", C))
    assert problem(s, ("take", C))  # its item is in the bag: nothing is left to take
    for bad in (("go", (0, 1)), ("home", (2, 1)), ("go", s.robot), ("wait", 0), ("wait", 1.5), ("fetch", C), "open"):
        assert problem(s, bad), bad  # go takes a junction, home a door, wait whole ticks; fetch is the maze's word
    s = do(do(do(do(s, ("open", H)), ("take", H)), ("open", B)), ("take", B))
    assert len(s.bag) == 3 and inside(do(s, ("open", D))) == [D]  # a full bag does not stop an opening
    assert problem(do(s, ("open", D)), ("take", D)) == "the bag is full"
    assert problem(do(s, ("wait", 300)), ("wait", 1)) == "the run is over"


def test_the_observation_has_exactly_these_keys_and_nothing_about_a_closed_cupboard():
    room = example_room()
    other = replace(room, full={k: not room.full[k] for k in room.full})  # every cupboard holds the opposite
    for one, two in ((start(room), start(other)), (do(start(room), ("wait", 7)), do(start(other), ("wait", 7)))):
        seen = observe(one)
        assert list(seen) == KEYS and list(seen["rules"]) == [
            "follower_ticks", "robot_ticks", "open_ticks", "pick_ticks", "tie", "first", "contact", "robot_tie",
            "follower_offset"]
        assert seen == observe(two) and seen["opened"] == {} and seen["inside"] == []
        assert seen["list"] == {k: room.cupboards[k][:2] for k in range(8)}  # the list: cell and listed value only
        copy = imagine(seen)
        assert all(copy.room.full.values()) and copy.room.seed != room.seed  # the copy supposes the list
    looked = observe(after(room, ("home", (0, 7)), ("open", A)))  # A is empty in the room and full in `other`
    assert looked["opened"] == {A: False} and looked != observe(after(other, ("home", (0, 7)), ("open", A)))
    assert not hasattr(room, "worked") and unfair_truth(room) == room.full  # which zones were worked is stored nowhere


def test_the_belief_after_one_look_follows_the_stated_chances():
    """By hand, with w = 0.5, a = 0.2, b = 0.9 (cupboard_belief.py). Before any look every cupboard is full with
    chance 0.5 x 0.2 + 0.5 x 0.9 = 0.55. A is opened and is empty: the top zone was worked with chance
    0.5 x 0.8 / (0.5 x 0.8 + 0.5 x 0.1) = 8/9, so G and B are full with chance 8/9 x 0.2 + 1/9 x 0.9 = 2.5/9.
    C is opened and is full: the right zone was worked with chance 0.1 / (0.1 + 0.45) = 2/11, so H is full with
    chance 2/11 x 0.2 + 9/11 x 0.9 = 8.5/11."""
    room = example_room("short_run")
    assert full_chances(observe(start(room))) == pytest.approx({k: 0.55 for k in range(8)})
    seen = observe(after(room, ("open", A), ("open", C)))
    assert zone_chances(seen) == pytest.approx({"top": 8 / 9, "right": 2 / 11, "bottom": 0.5})
    assert full_chances(seen) == pytest.approx({B: 2.5 / 9, G: 2.5 / 9, H: 8.5 / 11, D: 0.55, E: 0.55, F: 0.55})
    assert worked_chance([False, False], CHANCES) == pytest.approx(0.32 / (0.32 + 0.005))  # two empties: 64/65
    guesses = guess_fillings(seen, 3000)  # the search's guesses are drawn from the same belief
    assert all(sorted(guess) == [B, D, E, F, G, H] for guess in guesses)
    share = lambda k: sum(guess[k] for guess in guesses) / len(guesses)
    assert share(G) == pytest.approx(2.5 / 9, abs=0.03) and share(H) == pytest.approx(8.5 / 11, abs=0.03)
    assert guesses == guess_fillings(seen, 3000) and guesses[:5] != guess_fillings(observe(start(room)), 5)


def test_the_draw_follows_the_stated_chances_and_an_empty_room_is_drawn_again():
    cupboards = example_room().cupboards
    draws = [draw_fill(random.Random(f"a test stream {n}"), cupboards) for n in range(4000)]
    share = lambda hits, of: sum(hits) / len(of)
    assert share([worked["top"] for worked, _ in draws], draws) == pytest.approx(0.5, abs=0.03)
    assert share([full[C] for _, full in draws], draws) == pytest.approx(0.55, abs=0.03)
    a_empty = [full for _, full in draws if not full[A]]
    assert share([full[B] for full in a_empty], a_empty) == pytest.approx(2.5 / 9, abs=0.04)  # same zone: it tells
    assert share([full[C] for full in a_empty], a_empty) == pytest.approx(0.55, abs=0.04)  # another zone: it does not

    class Scripted:  # a stream whose first 11 numbers leave every cupboard empty, and the next 11 fill every one
        numbers = [0.99] * 11 + [0.1] * 11

        def random(self):
            return self.numbers.pop(0)

    worked, full = draw_fill(Scripted(), cupboards)
    assert all(worked.values()) and all(full.values()) and Scripted.numbers == []  # the second draw was kept


def test_the_same_room_number_gives_the_same_room_and_both_clocks_share_everything_but_the_cart():
    for number in range(3):
        cart, short = make_room(number), make_room(number, "short_run")
        assert cart == make_room(number) and short == make_room(number, "short_run")
        same = lambda room: (room.rows, room.cupboards, room.full, room.robot)
        assert same(cart) == same(short)
        assert (cart.run_ticks, short.run_ticks, short.follower) == (500, 300, None) and cart.follower is not None
        maze_room = maze_rooms.make_room(number, called=0)  # the maze task's room of the same number
        assert {k: v[:2] for k, v in cart.cupboards.items()} == {k: v[:2] for k, v in maze_room.items.items()}
        assert sorted(v[1] for v in cart.cupboards.values()) == [1, 1, 1, 1, 2, 2, 2, 3] and any(cart.full.values())
        assert make_room(number, follower_ticks=7, bag=2, tie="NESW").full == cart.full  # settings move no draw
    assert make_room(0).full != make_room(1).full or make_room(0).cupboards != make_room(1).cupboards
    assert "150 to 199    KEPT BACK" in make_room.__doc__ and "100 to 149" in make_room.__doc__
    with pytest.raises(ValueError):
        Room(cart.rows, cart.cupboards, cart.full, cart.robot, None, "cart")  # the cart clock needs a cart


def test_the_zone_rule_of_generated_rooms_is_the_aisle_a_bay_opens_onto():
    rows = maze_rooms.LAYOUTS["one_ring"]
    cells = {k: cell for k, (cell, _, _) in example_room().cupboards.items()}
    assert {k: zone_of(rows, cells[k]) for k in range(8)} == {
        A: "row 1", G: "row 1", B: "row 1", C: "column 10", H: "column 10", E: "row 7", F: "row 7", D: "column 2"}
    with pytest.raises(ValueError):
        zone_of(rows, (2, 1))  # a junction of the ring is in no bay
    for number in range(3):  # every cupboard of a generated room has a zone, and the observation lists each once
        zones = observe(start(make_room(number)))["zones"]
        assert sorted(k for numbers in zones.values() for k in numbers) == list(range(8)) and 3 <= len(zones) <= 5


def test_every_command_moves_the_robot_and_the_cart_as_the_maze_task_does():
    room = example_room(tie="NESW")
    s = do(start(room), ("home", (0, 7)))
    twin = maze_grid.do(mirror(start(room)), ("go", (0, 7)))
    assert (s.t, s.robot, s.follower) == (twin.t, twin.robot, twin.follower) == (12, (0, 7), twin.follower)
    opened = do(s, ("open", A))  # the maze task's fetch with a pick of open_ticks: same walk, same cart
    twin = maze_grid.do(mirror(s, room.open_ticks), ("fetch", A))
    assert (opened.t, opened.robot, opened.follower, opened.caught) == (twin.t, twin.robot, twin.follower, twin.caught)
    assert opened.bag == () and twin.bag == (A,)  # looking is not picking
    caught = do(start(room), ("open", C))  # straight at the cart: the run ends, as in the maze task
    assert caught.caught and over(caught) and caught.seen[C] is None and score(caught) == 0
    blocked = do(start(example_room(tie="NESW", contact="blocks")), ("open", C))
    assert blocked.blocked and not blocked.caught and blocked.seen[C] is None


def test_with_no_cart_safe_now_is_only_the_count_of_the_clock():
    room = example_room("short_run")
    maze = room.maze
    for wait in (1, 120, 150, 170, 190, 220):
        s = do(start(room), ("wait", wait))
        for k in range(8):
            cell = room.cupboards[k][0]
            ticks = (maze.walk[s.robot][cell] + min(maze.walk[cell][door] for door in maze.doors)) * 4 + 20
            assert safe_now(s, k) == (s.t + ticks <= 300), (wait, k)  # walk, open, the full pick, walk home
