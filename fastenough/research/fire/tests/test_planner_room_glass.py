"""Glass rooms, grid version: the planner told the future counts every command as the room plays it.

test_rooms_grid.py holds this for flood and people rooms (test_told_the_future_the_plan_counts_every_command_as_the_
room_plays_it). This file holds it for glass, where a step onto pieces costs 15 health and a sweep takes 6 ticks.
No test here starts the simulator.
"""

import pytest

from fastenough.design import rooms_grid, rooms_planner
from fastenough.research.fire.rooms_planners import follow
from fastenough.tasks.fire.interface import Session


@pytest.mark.parametrize("room, steps_on_glass, sweeps", [(1, 3, 0), (5, 1, 1)])
def test_told_the_future_the_plan_counts_every_glass_command_as_the_room_plays_it(room, steps_on_glass, sweeps):
    """The planner told the future, command by command: the tick and the health the plan counted for its first command
    are the tick and the health the room is at after it. Room 1: three steps onto pieces and two walks through fire,
    10 commands, banks 1.0. Room 5: one step onto pieces, one sweep of the doorway cell (7, 5) and a walk home through
    fire that costs 80 health, 10 commands, banks 1.0. On Dec 18 all 89 commands of rooms 0 to 9 agreed
    (paper/_work/dec18/glass_up_to_fire/glass_known_commands.log)."""
    env, skills = rooms_grid.make("glass")
    spare = rooms_grid.Room("glass")
    env.reset(seed=room)
    skills.start()
    spare.reset(seed=room)
    tables, session, commands_done, kinds = rooms_planner.true_tables(spare), Session(skills), 0, set()
    while not skills.over:
        seen, state = rooms_planner.seen_true(skills, tables), rooms_planner.state_of(skills)
        _, commands, _ = rooms_planner.plan(seen, state, 20000)
        if not commands:
            break
        counted = rooms_planner.act(seen, state, commands[0])
        assert follow(session, seen, state, commands[0]).done, (room, commands[0])
        assert (counted.t, counted.hp) == (skills.ticks, skills.info.get("health", 100.0)), (room, commands[0])
        commands_done += 1
        kinds.add(commands[0][0])
    assert commands_done >= 5 and skills.score() > 0.8
    # the room did test the glass rules: pieces were stepped on, and in room 5 a cell was swept
    assert (skills.glass.steps_on, skills.glass.swept) == (steps_on_glass, sweeps)
    assert ("clear" in kinds) == (sweeps > 0)
