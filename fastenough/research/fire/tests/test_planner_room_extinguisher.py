"""The planner on the extinguisher task, held to the room: the cheat planner (told the room's own future) plays the
grid version command by command, and the tick and the health it counted for each command are the room's after it.

A spray changes the fire, so after one the cheat planner's tables are made again from a copy of the room
(rooms_planner.true_now); the plan's own sprays are forecast by rooms_planner.sprayed (A139). On rooms 0 to 9 every
command agreed (86 of 86, Dec 18, scratch check); two rooms where the planner sprays are kept here, and one check
that a spray in the tables puts out what the room puts out.
"""

import numpy as np
import pytest

from fastenough.design import rooms_grid, rooms_planner
from fastenough.research.fire.rooms_planners import follow
from fastenough.tasks.fire.interface import Session

TASK = "extinguisher"


@pytest.mark.parametrize("room", [3, 4])
def test_told_the_future_the_plan_counts_every_command_as_the_room_plays_it(room):
    env, skills = rooms_grid.make(TASK)
    spare = rooms_grid.Room(TASK)
    env.reset(seed=room)
    skills.start()
    spare.reset(seed=room)
    tables, session, done, sprayed = rooms_planner.true_tables(spare), Session(skills), 0, 0
    while not skills.over:
        seen = rooms_planner.seen_true(skills, rooms_planner.true_now(skills, tables))
        state = rooms_planner.state_of(skills)
        _, commands, _ = rooms_planner.plan(seen, state, 20000)
        if not commands:
            break
        counted = rooms_planner.act(seen, state, commands[0])
        assert follow(session, seen, state, commands[0]).done, (TASK, room, commands[0])
        assert (counted.t, counted.hp) == (skills.ticks, skills.info.get("health", 100.0)), (TASK, room, commands[0])
        done += 1
        sprayed += commands[0][0] == "spray"
    assert done >= 5 and sprayed >= 1 and skills.score() > 0.8


def test_a_spray_in_the_tables_puts_out_what_the_room_puts_out():
    """Room 3: a spray aimed at (6, 9) that ends at tick 207 resets, in the tables, the cells of its 5 x 5 square
    that the room has burning at tick 207 (never the fire's first cell). None of them burns again in the tables
    before one front step has passed; every cell outside the square keeps its tick."""
    env, skills = rooms_grid.make(TASK)
    spare = rooms_grid.Room(TASK)
    env.reset(seed=3)
    skills.start()
    spare.reset(seed=3)
    seen = rooms_planner.seen_true(skills, rooms_planner.true_tables(spare))
    new, paid = rooms_planner.sprayed(seen, seen.burn, {}, 207, (6, 9))
    room, zero = rooms_grid.Room(TASK), np.zeros(11, dtype=np.float32)
    room.reset(seed=3)
    for _ in range(207):  # the fire does not depend on the robot, which stands at home here and is kept alive
        room._health = room.fl.health  # pylint: disable=protected-access
        room.step(zero)
    reset = {c for c in room.fire.burning_cells() if abs(c[0] - 6) <= 2 and abs(c[1] - 9) <= 2 and c != room.fire.ignition}
    assert len(reset) > 5 and set(paid) == reset
    assert all(new[c] >= 207 + min(seen.ext.per) for c in reset)
    assert all(new[c] == seen.burn[c] for c in seen.burn if c not in reset)
