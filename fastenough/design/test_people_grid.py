"""Tests for the grid version of "people walking through the room": the rules, the people and the rooms
(people_grid.py, people_view.py, people_walk.py, people_rooms.py). No simulator, no model. The players are tested in
test_people_players.py. Rooms 0 to 2 are seen rooms.

Run from the repo root with the project's Python:
    python -X utf8 -m pytest -p no:cacheprovider -q fastenough/design/test_people_grid.py
"""

import pytest

from fastenough.design import maze_rooms
from fastenough.design.people_grid import Room, do, on_floor, over, points, score, start
from fastenough.design.people_view import PERSON_KEYS, imagine, legal, observe, unfair_people
from fastenough.design.people_rooms import EXAMPLE_PEOPLE, LAYOUTS, LEVELS, PAPER, check, example_room, make_room
from fastenough.design.people_walk import Person, places

A, B, C, D, E, F, G, H = range(8)  # the example room's items by the paper's letters
TOP, BOTTOM = (0, 1), (0, 7)
ONE_AT_D = (Person(40, (10, 1), ((3, 4),), (30,), (10, 7)),)  # walks 12 cells and steps into D's cell at tick 112
ONE_ON_TOP = (Person(0, (10, 1), ((5, 1),), (60,), (10, 7)),)  # stands on (5, 1) from tick 30 to 96, then walks back
WEST_ON_TOP = (Person(0, (10, 1), ((2, 5),), (30,), (10, 7)),)  # walks west along the top aisle: (4, 1) at tick 36
BY_THE_DOOR = (Person(60, (10, 1), ((5, 1),), (30,), (10, 7)),)  # comes in by the upper staff door at tick 60


def replay(room, commands):
    s = start(room)
    for command in commands:
        s = do(s, command)
    return s


def test_the_example_room_is_the_room_drawn_in_the_paper():
    room = example_room()
    corners, staff, _ = places(room.rows)
    assert (len(room.rows[0]), len(room.rows)) == (12, 9) and room.robot == (0, 4) and room.bag == 3
    assert [room.items[k][1] for k in range(8)] == [2, 1, 3, 1, 2, 1, 1, 2] and on_floor(start(room)) == list(range(8))
    assert corners == ((2, 1), (10, 1), (10, 7), (2, 7)) and staff == ((10, 1), (10, 7)) and room.maze.doors == [TOP, BOTTOM]
    # the paper's part 5: when each person picks, in seconds times 10 (person 2 reaches C at 4.8 + 10 x 0.6 = 10.8)
    windows = [[(begin, begin + pick) for begin, pick in zip(begins, person.picks)]
               for (_, begins), person in zip(room.crowd.walks, room.people)]
    assert windows == [[(24, 64), (94, 124), (178, 228)], [(18, 48), (108, 158), (248, 288)],
                       [(210, 250), (304, 344)], [(330, 380), (452, 482)]]
    assert example_room(**PAPER).crowd.walks[1][1] == [18, 108, 248]  # the same under the paper's tie order
    assert (room.robot_ticks, room.pick_ticks, room.person_ticks, room.run_ticks) == (4, 10, 6, 500)
    assert (room.contact_cost, room.pick_range, room.roster_shown, room.tie_in_time, room.first) == (
        2, (20, 60), True, "contact", "people")  # the defaults


def test_the_staff_doors_are_on_the_far_side_from_the_strip_in_every_maze():
    for rows in LAYOUTS.values():
        corners, staff, ring = check(rows)
        maze = maze_rooms.maze_of(rows)
        far = max(cell[0] for cell in maze.aisles)
        assert all(door[0] == far and door in ring and door in corners for door in staff)
        column = [cell[1] for cell in maze.aisles if cell[0] == far]
        assert (staff[0][1], staff[1][1]) == (min(column), max(column)) and len(corners) == 4


def test_a_person_never_enters_the_strip_and_never_depends_on_the_robot():
    for room in [example_room()] + [make_room(n, people=8) for n in range(3)]:
        strip = room.maze.on_strip
        for (cells, _), person in zip(room.crowd.walks, room.people):
            assert not any(cell in strip for cell in cells if cell)
            assert cells[person.enter_tick] == person.enter_door and all(cell is None for cell in cells[:person.enter_tick])
    room = example_room()
    stood = replay(room, [("wait", 200)])
    walked = replay(room, [("fetch", A), ("fetch", H), ("home", TOP)])  # into the aisles and among the people
    walked = do(walked, ("wait", 200 - walked.t))
    assert walked.t == stood.t == 200 and observe(walked)["people"] == observe(stood)["people"]


def test_a_contact_costs_2_and_the_run_goes_on():
    room = example_room(people=ONE_AT_D)
    s = replay(room, [("fetch", A), ("fetch", D), ("wait", 20)])
    assert (s.t, s.robot, s.contacts) == (108, (3, 4), 0)  # the robot stands in the dead end; the person is 4 ticks off
    s = do(s, ("wait", 10))
    assert s.contacts == 1 and not over(s) and s.bag == (A, D)  # she stepped in at tick 112; nothing else is lost
    s = do(s, ("home", BOTTOM))
    assert s.home == (A, D) and points(s) == 3 - 2 and score(s) == pytest.approx(1 / 13)
    s = replay_from(s, [("fetch", E), ("home", BOTTOM)])
    assert points(s) == 5 - 2 and s.contacts == 1  # the run went on and more was brought home
    alone = replay(example_room(people=ONE_AT_D, contact_cost=5), [("fetch", D), ("wait", 80), ("home", BOTTOM)])
    assert alone.contacts == 1 and points(alone) == 0 and score(alone) == 0  # never below 0


def replay_from(s, commands):
    for command in commands:
        s = do(s, command)
    return s


def test_the_robot_s_built_in_wait_stands_behind_a_person_and_touches_nobody():
    free = replay(example_room(people=()), [("go", (10, 1))])
    assert (free.t, free.robot) == (52, (10, 1))  # 13 cells at 4 ticks
    s = replay(example_room(people=ONE_ON_TOP), [("go", (10, 1))])
    assert (s.t, s.robot, s.contacts) == (130, (10, 1), 0)  # it waited at (4, 1) and then walked behind her
    stopped = replay(example_room(people=ONE_ON_TOP), [("go", (2, 1)), ("wait", 8), ("go", (10, 1))])
    assert stopped.t == 130  # the wait is inside the command: a player need not ask for it
    # the two conventions of the wait: when it looks, and whether a cell just left counts as taken
    assert replay(example_room(people=ONE_ON_TOP, look_ahead=2), [("go", (10, 1))]).t == 128  # the paper script's
    assert replay(example_room(people=ONE_ON_TOP, first="robot"), [("go", (10, 1))]).t == 132


def test_a_tie_in_time_is_a_contact_by_default_and_clear_if_set_so():
    # the robot steps out of (2, 4) at tick 66, on the very tick the person steps into it
    line = [("fetch", D), ("wait", 12), ("home", BOTTOM)]
    walker = (Person(0, (10, 1), ((3, 4),), (30,), (10, 7)),)
    assert example_room(people=walker).crowd.into[(2, 4)][0] == 66
    assert replay(example_room(people=walker), line[:2]).t == 58  # then (2, 4) from 62 to 66
    assert replay(example_room(people=walker), line).contacts == 1
    assert replay(example_room(people=walker, tie_in_time="clear"), line).contacts == 0
    late = [("fetch", D), ("wait", 14), ("home", BOTTOM)]  # two ticks later the robot is still on the cell: a contact
    assert replay(example_room(people=walker, tie_in_time="clear"), late).contacts == 1


def test_the_observation_holds_no_pick_length_that_is_not_over():
    longer = tuple(person._replace(picks=tuple(pick + 10 for pick in person.picks)) for person in EXAMPLE_PEOPLE)
    one, two = start(example_room()), start(example_room(people=longer))
    assert set(observe(one)) == {"tick", "run_ticks", "robot", "contacts", "bag", "bag_size", "home", "items", "people",
                                 "map", "doors", "corners", "staff_doors", "rules"}
    assert all(tuple(person) == PERSON_KEYS for person in observe(one)["people"])
    for wait in (1, 23, 23):  # to tick 47: the first pick of all ends at 48 in one room and at 58 in the other
        assert observe(one) == observe(two)
        one, two = do(one, ("wait", wait)), do(two, ("wait", wait))
    assert observe(one) == observe(two) and one.t == 47
    seen = observe(do(one, ("wait", 1)))["people"]
    assert seen[1]["picks_done"] == (30,) and seen[1]["picking_for"] is None  # shown once she walks on
    assert seen[0]["picks_done"] == () and seen[0]["picking_for"] == 24 and seen[0]["cell"] == (7, 6)
    assert observe(do(two, ("wait", 1)))["people"][1]["picks_done"] == ()


def test_a_hidden_roster_shows_a_person_only_from_the_tick_they_come_in():
    s = start(example_room(roster_shown=False))
    assert [person["id"] for person in observe(s)["people"]] == [0, 1]
    assert [person["id"] for person in observe(do(s, ("wait", 179)))["people"]] == [0, 1]
    assert [person["id"] for person in observe(do(s, ("wait", 180)))["people"]] == [0, 1, 2]
    assert len(imagine(observe(s)).room.people) == 2 and len(imagine(observe(start(example_room()))).room.people) == 4
    assert len(imagine(observe(s), people=unfair_people(s.room)).room.people) == 4  # only the UNFAIR copy holds all


def test_the_copy_of_the_rules_guesses_only_what_is_not_shown():
    at_60 = observe(do(start(example_room()), ("wait", 60)))  # person 1's pick has run 36 ticks, person 2's is over
    picks = lambda guess: [person.picks for person in imagine(at_60, guess).room.people[:2]]
    assert picks("lo") == [(37, 20, 20), (30, 20, 20)] and picks("hi") == [(60, 60, 60), (30, 60, 60)]
    assert picks("mid") == [(48, 40, 40), (30, 40, 40)]
    assert picks(lambda who, stop, least, most: least + 3) == [(40, 23, 23), (30, 23, 23)]
    paper = observe(do(start(example_room(**PAPER)), ("wait", 60)))
    assert imagine(paper, "lo").room.people[0].picks == (38, 20, 20)  # the script's clock: steps of 2 ticks
    line = [("fetch", E), ("fetch", A), ("fetch", B), ("home", BOTTOM), ("fetch", F)]
    real, copy = start(example_room()), imagine(observe(start(example_room())), people=unfair_people(example_room()))
    for command in line:
        real, copy = do(real, command), do(copy, command)
        assert real[1:] == copy[1:]  # told the truth, the copy plays as the room does


def test_the_same_number_gives_the_same_room_and_the_items_do_not_move_with_the_people():
    assert make_room(1) == make_room(1) and make_room(1) != make_room(2) and len(make_room(1).people) == 6
    for number in range(3):
        base = maze_rooms.make_room(number, called=0, follower=False)
        rooms = {count: make_room(number, people=count) for count in (0,) + LEVELS}
        for count, room in rooms.items():
            assert len(room.people) == count and room.robot == base.robot and room.rows == base.rows
            assert room.items == {k: item[:2] for k, item in base.items.items()}  # the maze task's room, all called
            for mine, widest in zip(room.people, rooms[8].people):  # person i is the same person at every level
                assert mine._replace(enter_tick=0) == widest._replace(enter_tick=0)
            assert [person.enter_tick for person in room.people[:2]] == [0, 0][:count]
            assert all(20 <= pick <= 60 for person in room.people for pick in person.picks)
            assert all(len(person.stops) in (2, 3) and person.enter_door in places(room.rows)[1] for person in room.people)
        assert 120 <= rooms[4].people[2].enter_tick <= 220 and 240 <= rooms[4].people[3].enter_tick <= 340
        assert all(60 <= person.enter_tick <= 340 for person in rooms[6].people[2:])
    assert make_room(0).items[1] == ((7, 6), 3) and make_room(0).robot == (0, 3)  # pinned: room 0 as first made
    assert make_room(0).people[0] == Person(0, (10, 7), ((4, 3), (9, 7), (6, 4)), (54, 26, 26), (10, 7))


def test_time_runs_out_and_commands_that_are_not_legal_are_refused():
    late = replay(example_room(people=()), [("wait", 460), ("fetch", A)])
    assert late.t == 500 and late.bag == () and over(late)  # the pick would end at tick 506: it is not made
    just = replay(example_room(people=()), [("wait", 454), ("fetch", A)])
    assert just.t == 500 and just.bag == (A,)  # ends exactly on the last tick: it counts
    s = replay(example_room(people=()), [("fetch", A), ("fetch", G), ("fetch", H)])
    obs = observe(s)
    assert not legal(obs, ("fetch", B)) and not legal(obs, ("fetch", A)) and not legal(obs, ("go", (5, 1)))
    assert not legal(obs, ("home", (0, 4))) and not legal(obs, ("wait", 0)) and not legal(obs, ("stop", 1))
    assert legal(obs, ("home", TOP)) and legal(obs, ("go", (10, 7))) and legal(obs, ("wait", 10))
    with pytest.raises(ValueError):
        do(s, ("fetch", B))
    with pytest.raises(ValueError):
        do(late, ("wait", 10))
    for wrong in ({"tie_in_time": "maybe"}, {"first": "nobody"}, {"robot_tie": "NEWS!"},
                  {"pick_range": (20, 61), "pick_step": 2}):
        with pytest.raises(ValueError):
            example_room(**wrong)
    assert isinstance(example_room(), Room)


def test_nobody_steps_aside_so_a_head_on_meeting_in_an_aisle_is_a_contact():
    assert example_room().step_aside is False  # the default: the task as built
    for tie in ("contact", "clear"):
        room = example_room(people=WEST_ON_TOP, tie_in_time=tie)
        assert room.crowd.into[(4, 1)] == [36] and room.crowd.into[(3, 1)] == [42]
        s = replay(room, [("go", (10, 1))])
        # the robot is on (4, 1) from tick 28 and waits, because she is on (5, 1). At 36 she walks into its cell.
        assert (s.t, s.robot, s.contacts) == (60, (10, 1), 1)  # they passed through each other: 52 with nobody there
        s = replay(room, [("wait", 8), ("go", (10, 1))])  # 8 ticks later they meet one cell on, at (3, 1)
        assert (s.t, s.contacts) == (70, 1)
    # the built-in wait looks at the next cell now and on arrival: sound only while a person is slower than the robot
    for ticks in ({"person_ticks": 4}, {"person_ticks": 3}, {"robot_ticks": 6}, {"step_aside": "yes"}):
        with pytest.raises(ValueError):
            example_room(**ticks)


def test_two_people_stepping_in_on_one_tick_are_two_contacts():
    line = [("fetch", D), ("wait", 80)]
    assert replay(example_room(people=ONE_AT_D), line).contacts == 1
    both = example_room(people=ONE_AT_D * 2)
    assert both.crowd.into[(3, 4)] == [112, 112] and replay(both, line).contacts == 2
    assert points(do(replay(both, line), ("home", BOTTOM))) == 0  # D is worth 1, the two contacts cost 4


def test_a_person_coming_in_by_the_staff_door_the_robot_stands_on_is_a_contact():
    for roster in (True, False):  # the same whether or not the player was shown that she would come
        room = example_room(people=BY_THE_DOOR, roster_shown=roster)
        s = replay(room, [("go", (10, 1))])
        assert (s.t, s.robot, s.contacts) == (52, (10, 1), 0) and room.crowd.into[(10, 1)][0] == 60
        assert do(s, ("wait", 7)).contacts == 0 and do(s, ("wait", 8)).contacts == 1  # she comes in at tick 60
        assert replay(room, [("go", (10, 7)), ("wait", 20)]).contacts == 0  # on the other staff door nobody comes in


def test_home_and_go_to_the_robot_s_own_cell_are_refused():
    at_door = replay(example_room(people=()), [("home", TOP)])
    assert at_door.robot == TOP and not legal(observe(at_door), ("home", TOP)) and legal(observe(at_door), ("home", BOTTOM))
    at_corner = replay(example_room(people=()), [("go", (10, 1))])
    assert at_corner.robot == (10, 1) and not legal(observe(at_corner), ("go", (10, 1)))
    assert legal(observe(at_corner), ("go", (10, 7))) and legal(observe(at_door), ("go", (10, 1)))
    for s, own in ((at_door, ("home", TOP)), (at_corner, ("go", (10, 1)))):
        with pytest.raises(ValueError):
            do(s, own)
