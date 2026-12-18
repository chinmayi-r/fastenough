"""The people task (a person to bring out): the planner told the future counts every command as the room plays it, on
two more rooms.

test_rooms_grid.py holds people room 0. This file holds rooms 1 and 8, picked from the 10 rooms checked on Della on
Dec 18 (rooms 0 to 9: 83 commands agreed, 0 differed). Room 1 ends on 10 health and its last command banks a load
through fire, so one tick of fire miscounted would show; room 8 is the longest of the 10, 475 ticks and 11 commands,
and walks with the person at half speed. No test here starts the simulator: the room is the grid version.
"""

import pytest

from fastenough.design import rooms_grid, rooms_planner
from fastenough.research.fire.rooms_planners import follow
from fastenough.tasks.fire.interface import Session


@pytest.mark.parametrize("room, score, ticks, health", [(1, 0.7778, 227, 10.0), (8, 0.9762, 475, 36.0)])
def test_told_the_future_the_people_plan_counts_every_command_as_the_room_plays_it(room, score, ticks, health):
    """Command by command: the tick and the health the plan counted for its first command are the tick and the health
    the room is at after it, and the room carries the command out. The run ends on the stored score, tick and health."""
    env, skills = rooms_grid.make("people")
    spare = rooms_grid.Room("people")
    env.reset(seed=room)
    skills.start()
    spare.reset(seed=room)
    tables, session, commands_done = rooms_planner.true_tables(spare), Session(skills), 0
    while not skills.over:
        seen, state = rooms_planner.seen_true(skills, tables), rooms_planner.state_of(skills)
        _, commands, _ = rooms_planner.plan(seen, state, 20000)
        if not commands:
            break
        counted = rooms_planner.act(seen, state, commands[0])
        assert counted is not None, (room, commands[0])
        assert follow(session, seen, state, commands[0]).done, (room, commands[0])
        assert (counted.t, counted.hp) == (skills.ticks, skills.info.get("health", 100.0)), (room, commands[0])
        commands_done += 1
    assert commands_done >= 5
    assert (round(skills.score(), 4), skills.ticks, skills.info.get("health", 100.0)) == (score, ticks, health)
