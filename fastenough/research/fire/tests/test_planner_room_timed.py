"""The timed task: the cheat planner counts every command as the 3D room plays it, on two rooms (checklist condition 11).

test_planner_room_flood.py does this for the flood task on its grid version. The timed task has no rooms_grid.Room
(its grid version is the planner's own board, fastenough.design.timed_grid), so here the room is the 3D room, as in
test_timed_agents.py. Rooms 3 and 4 are picked from the 10 rooms checked on Dec 18 with paper/_work/dec18/timed_model_vs_room.py
(rooms 0 to 9: 107 commands agreed, 0 differed). Room 3 has the lowest score of the 10 (0.8689) and the most
commands (12), so a tick miscounted on a clock would show; room 4 is the longest of the 10, 469 ticks.
"""

import pytest

from fastenough.research.fire.timed_planners import do
from fastenough.tasks.fire.env import FireLab3DEnv
from fastenough.tasks.fire.items import SAVED
from fastenough.tasks.fire.skills import Skills
from fastenough.tasks.fire.timed_planner import board_from, moves, plan


@pytest.mark.parametrize("room, score, ticks, commands", [(3, 0.8689, 346, 12), (4, 1.0, 469, 11)])
def test_told_the_future_the_timed_plan_counts_every_command_as_the_room_plays_it(room, score, ticks, commands):
    """Command by command: the tick, the value banked and the bag the plan counted for its first command are what the
    room is at after it, and the room carries the command out. The run ends on the stored score, tick and command count
    (results/tasks/timed_rooms_0/planners_000.csv, planner_known)."""
    env = FireLab3DEnv(level=2, task="timed", realistic_bg=False)
    try:
        skills = Skills(env)
        env.reset(seed=room)
        skills.start()
        commands_done = 0
        while not skills.over:
            board, state = board_from(skills)
            _, planned = plan(board, state)
            if not planned:
                break
            counted = dict(moves(board, state)).get(planned[0])
            assert counted is not None, (room, planned[0])
            assert do(skills, planned[0]).done, (room, planned[0])
            after = board_from(skills)[1]
            assert counted.t == skills.ticks == after.t, (room, planned[0])
            assert counted.saved == pytest.approx(skills.items.total(SAVED)), (room, planned[0])
            assert (counted.gone, counted.carry, counted.load) == (after.gone, after.carry, after.load), (room, planned[0])
            assert counted.fixed == pytest.approx(after.fixed), (room, planned[0])
            commands_done += 1
        assert commands_done == commands
        assert (round(skills.score(), 4), skills.ticks, skills.info.get("health", 100.0)) == (score, ticks, 100.0)
    finally:
        env.close()
