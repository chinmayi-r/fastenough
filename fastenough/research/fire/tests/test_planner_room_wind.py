"""Wind rooms: the cheat planner (the search handed the room's own future) counts every command as the room plays it.

The same check as test_rooms_grid.py holds for flood and people rooms
(test_told_the_future_the_plan_counts_every_command_as_the_room_plays_it), on two wind rooms. In both the wind turns
and embers land while the robot is still playing, so the tables the plan reads hold a turn and embers.
"""

import pytest

from fastenough.design import rooms_grid, rooms_planner
from fastenough.research.fire.rooms_planners import follow
from fastenough.tasks.fire.interface import Session


@pytest.mark.parametrize("room", [3, 5])
def test_told_the_future_the_plan_counts_every_wind_command_as_the_room_plays_it(room):
    """Command by command: the tick and the health the plan counted for its first command are the tick and the health
    the room is at after it. On Dec 18 this held for all 49 commands of wind rooms 0 to 5
    (paper/_work/dec18/model_vs_room.py)."""
    env, skills = rooms_grid.make("wind")
    spare = rooms_grid.Room("wind")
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
        assert follow(session, seen, state, commands[0]).done, ("wind", room, commands[0])
        assert (counted.t, counted.hp) == (skills.ticks, skills.info.get("health", 100.0)), ("wind", room, commands[0])
        commands_done += 1
    assert commands_done >= 5 and skills.score() > 0.8
    assert skills.wind.turned(skills.ticks) and skills.wind.embers > 0, "the room's wind turned and threw embers in play"
