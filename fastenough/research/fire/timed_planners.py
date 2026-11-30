"""The timed task's planners, played in the simulator (llm_notes/SLIDES_PLAN_TIMED.md, step 5).

The planners live on the board (fastenough.design.timed_grid). Here one is asked at every decision for one command,
on the board of the simulator's room as it is at that tick (timed_planner.board_from), and the simulator does it.
The fire task's planner was played the same way (fastenough.tasks.fire.planner). Thinking time is not charged; the
seconds each decision took are kept in the log.

  planner_shown        one forecast from what an agent is shown, the best plan on it, its first command
  planner_shown_bag1   the same, banking after every pick as the reflex does
  planner_known        the reference: it reads the room's own clocks, so it knows every end time
"""

from __future__ import annotations

import time
from functools import partial

from fastenough.design.timed_grid import known, shown
from fastenough.tasks.fire.items import BAG
from fastenough.tasks.fire.skills import Result, Skills
from fastenough.tasks.fire.timed_planner import board_from

PLANNERS = {"planner_shown": shown, "planner_shown_bag1": partial(shown, max_bag=1), "planner_known": known}


def do(skills: Skills, command: tuple) -> Result:
    """Do one of the board's four commands in the simulator. ("home", "ready") has no single skill: walk to the safe
    strip, stand there while anything in the bag is still rising, then empty the bag."""
    if command[0] == "get":
        return skills.get(command[1], ready=len(command) == 3)
    since = skills.ticks
    walked = skills.walk(skills.safe)
    if not walked.done:
        return walked
    bag = [k for k, where in enumerate(skills.items.where) if where == BAG]
    while len(command) == 2 and not skills.over and any(skills.timed.rising(k, skills.ticks) for k in bag):
        skills.wait(1)
    dropped = skills.drop()
    return Result(skills.ticks - since, dropped.done, dropped.reason)


def run(skills: Skills, agent: str, log: list | None = None) -> list:
    """Play from now until the planner has nothing left to do. Log rows: (command, None, tick, result, seconds thought)."""
    log, choose = [] if log is None else log, PLANNERS[agent]
    while not skills.over:
        began = time.perf_counter()
        command = choose(*board_from(skills))
        thought = time.perf_counter() - began
        if command is None:
            break
        result = do(skills, command)
        log.append((command, None, skills.ticks, result, thought))
        if not result.done:
            break
    return log
