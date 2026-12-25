"""Tests for the side step of "people walking through the room" (people_aside.py): the room setting step_aside,
the task doc's "Reflex alone: it steps aside". Off by default; the task as built has nobody stepping aside. No
simulator, no model. Rooms 0 to 2 are seen rooms. The ticks below were counted by hand on the paper's example room
and then checked against the code.

Run from the repo root with the project's Python:
    python -X utf8 -m pytest -p no:cacheprovider -q fastenough/design/test_people_aside.py
"""

import dataclasses

from fastenough.design import people_aside
from fastenough.design.people_grid import do, start
from fastenough.design.people_view import imagine, legal, observe, play, unfair_people
from fastenough.design.people_players import built_simple, fair_simple, random_play
from fastenough.design.people_rooms import PAPER, example_room, make_room
from fastenough.design.people_walk import Person

D, H = 3, 7  # the example room's items by the paper's letters
WEST_ON_TOP = (Person(0, (10, 1), ((2, 5),), (30,), (10, 7)),)  # walks west along the top aisle: (4, 1) at tick 36
ONE_AT_D = (Person(40, (10, 1), ((3, 4),), (30,), (10, 7)),)  # steps into D's cell, a dead end, at tick 112
BY_THE_DOOR = (Person(60, (10, 1), ((5, 1),), (30,), (10, 7)),)  # comes in by the upper staff door at tick 60
SOUTH_BY_THE_DOOR = (Person(60, (10, 1), ((10, 4),), (30,), (10, 7)),)  # the same door, then down the far aisle
TO_H_LATE = (Person(60, (10, 1), ((8, 4),), (30,), (10, 7)),)  # steps into H's cell at tick 90 and picks to 120
TO_H = (Person(51, (10, 7), ((8, 4),), (30,), (10, 7)),)  # steps into H's cell at tick 81, the pick's last tick but one
ON = {"step_aside": True}


def replay(room, commands):
    s = start(room)
    for command in commands:
        s = do(s, command)
    return s


def outcome(people, commands, **settings):
    s = replay(example_room(people=people, **settings), commands)
    return s.t, s.robot, s.contacts


def test_a_head_on_meeting_next_to_a_side_bay_costs_no_contact_and_a_delay():
    go = [("go", (10, 1))]
    assert outcome(WEST_ON_TOP, go) == (60, (10, 1), 1)  # the default: she walks into the robot's cell (4, 1) at 36
    # with the side step the body is in the bay cell (4, 2) from tick 36, she is on (4, 1) until 42, it steps back
    # from 42 to 46 and walks on: 6 cells more, 70. No contact, 10 ticks later than the contact cost it.
    for tie in ("contact", "clear"):
        assert outcome(WEST_ON_TOP, go, tie_in_time=tie, **ON) == (70, (10, 1), 0)
    room = example_room(people=WEST_ON_TOP, **ON)
    assert people_aside.side_cell(room, (4, 1), 36) == (4, 2)
    assert people_aside.aside(room, (4, 1), (4, 2), 36) == (46, (4, 1), 0)  # back on its cell at 46, nobody met


def test_in_a_dead_end_or_an_aisle_with_nowhere_to_go_it_is_still_a_contact():
    assert outcome(ONE_AT_D, [("fetch", D), ("wait", 80)], **ON) == (126, (3, 4), 1)  # D's cell: one way in, hers
    assert outcome(ONE_AT_D, [("fetch", D), ("wait", 80)]) == (126, (3, 4), 1)  # the same as without the setting
    # 8 ticks later they meet at (3, 1): shelves on both sides, she comes from (4, 1) and walks on to (2, 1)
    late = [("wait", 8), ("go", (10, 1))]
    assert people_aside.side_cell(example_room(people=WEST_ON_TOP, **ON), (3, 1), 42) is None
    assert outcome(WEST_ON_TOP, late, **ON) == outcome(WEST_ON_TOP, late) == (70, (10, 1), 1)
    # two people on one tick: the side cell must be on the way of neither
    stand = [("go", (10, 1)), ("wait", 20)]
    assert outcome(BY_THE_DOOR * 2, stand) == (72, (10, 1), 2)
    assert outcome(BY_THE_DOOR * 2, stand, **ON) == (82, (10, 1), 0)  # both walk west: it steps south, to (10, 2)
    assert outcome(BY_THE_DOOR + SOUTH_BY_THE_DOOR, stand, **ON) == (72, (10, 1), 2)  # west and south: nowhere to go


def test_a_wait_and_a_pick_are_delayed_by_the_side_step_and_go_on():
    # she comes in on the robot's staff door at 60: aside on (10, 2) from 60, back on (10, 1) at 70, 12 ticks left
    assert outcome(BY_THE_DOOR, [("go", (10, 1)), ("wait", 20)]) == (72, (10, 1), 1)
    assert outcome(BY_THE_DOOR, [("go", (10, 1)), ("wait", 20)], **ON) == (82, (10, 1), 0)
    # she comes to pick where the robot stands: it waits deeper in the bay, on (7, 4), until she has left at 126
    assert outcome(TO_H_LATE, [("fetch", H), ("wait", 20)]) == (102, (8, 4), 1)
    assert outcome(TO_H_LATE, [("fetch", H), ("wait", 20)], **ON) == (142, (8, 4), 0)
    for settings, result in (({}, (82, (8, 4), 1)), (ON, (122, (8, 4), 0))):  # the pick had 1 tick left at tick 81
        s = replay(example_room(people=TO_H, **settings), [("fetch", H)])
        assert (s.t, s.robot, s.contacts) == result and s.bag == (H,)


def test_the_end_of_the_run_and_a_second_person_while_the_robot_is_aside():
    stand = [("go", (10, 1)), ("wait", 20)]
    assert outcome(BY_THE_DOOR, stand, run_ticks=68, **ON) == (68, (10, 2), 0)  # the run ends before it can step back
    assert outcome(BY_THE_DOOR, stand, run_ticks=62, **ON) == (62, (10, 1), 1)  # no time left for the side step itself
    # a second person walks up the far aisle and steps into the side cell (10, 2) at 66: a contact, as always.
    # At 72 she walks into (10, 1): the cell she comes from and the cell the first person is on are not free.
    second = (Person(36, (10, 7), ((5, 1),), (30,), (10, 7)),)
    assert example_room(people=second).crowd.into[(10, 2)][0] == 66
    assert outcome(BY_THE_DOOR + second, stand, **ON) == (82, (10, 1), 2)


def test_with_no_side_cell_anywhere_the_side_step_code_plays_exactly_as_the_reviewed_code(monkeypatch):
    monkeypatch.setattr(people_aside, "side_cell", lambda room, r, tick: None)
    rooms = [example_room(), example_room(**PAPER), example_room(first="robot")] + [make_room(n, people=8) for n in range(3)]
    contacts = 0
    for room in rooms:
        twin = dataclasses.replace(room, step_aside=True)
        for player in (built_simple, fair_simple, random_play(1), random_play(2)):
            log, s = [], start(twin)
            contacts += play(room, player, log).contacts
            for _, command, after in log:
                s = do(s, command)
                assert s[1:] == after[1:]  # the same tick, cell, bag, strip and contacts after every command
    assert contacts > 50  # the games were not quiet ones


def test_a_player_s_copy_of_the_rules_plays_the_side_step_too():
    assert make_room(0).step_aside is False and observe(start(make_room(0)))["rules"]["step_aside"] is False
    for number in range(3):
        room = make_room(number, people=8, **ON)
        assert imagine(observe(start(room))).room.step_aside is True
        for player in (built_simple, fair_simple, random_play(number)):
            log = []
            end = play(room, player, log)
            assert end.t == 500 and end.robot in room.maze.walk
            for obs, command, after in log:
                assert legal(obs, command)
                assert do(imagine(obs, people=unfair_people(room)), command)[1:] == after[1:]  # told the truth
