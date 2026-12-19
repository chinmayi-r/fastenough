"""The planner on the burst task, held to the room: the cheat planner (told the room's own future) plays the grid
version command by command, and the tick and the health it counted for each command are the room's after it.

On rooms 0 to 9 every command agreed (79 of 79, Dec 18, scratch check); two rooms are kept here. The pattern is
test_planner_room_flood.py and the last tests of test_rooms_grid.py.
"""

import pytest

from fastenough.design import rooms_grid, rooms_planner
from fastenough.research.fire.rooms_planners import follow
from fastenough.tasks.fire.interface import Session

TASK = "combo"


@pytest.mark.parametrize("room", [1, 8])
def test_told_the_future_the_plan_counts_every_command_as_the_room_plays_it(room):
    env, skills = rooms_grid.make(TASK)
    spare = rooms_grid.Room(TASK)
    env.reset(seed=room)
    skills.start()
    spare.reset(seed=room)
    tables, session, done = rooms_planner.true_tables(spare), Session(skills), 0
    while not skills.over:
        seen, state = rooms_planner.seen_true(skills, tables), rooms_planner.state_of(skills)
        _, commands, _ = rooms_planner.plan(seen, state, 20000)
        if not commands:
            break
        counted = rooms_planner.act(seen, state, commands[0])
        assert follow(session, seen, state, commands[0]).done, (TASK, room, commands[0])
        assert (counted.t, counted.hp) == (skills.ticks, skills.info.get("health", 100.0)), (TASK, room, commands[0])
        done += 1
    assert done >= 5 and skills.score() > 0.6  # combo is hard: the cheat planner banks 0.54 to 0.83 on rooms 0 to 9
