"""The timed task's planners, played in the simulator (llm_notes/SLIDES_PLAN_TIMED.md, step 5).

The planners live on the board (fastenough.design.timed_grid). Here one is asked at every decision for one command,
on the board of the simulator's room as it is at that tick (timed_planner.board_from), and the simulator does it.
The fire task's planner was played the same way (fastenough.tasks.fire.planner). Thinking time is not charged; the
seconds each decision took are kept in the log.

  planner_shown        one forecast from what an agent is shown, the best plan on it, its first command
  planner_shown_bag1   the same, banking after every pick as the reflex does
  planner_known        the reference: it reads the room's own clocks, so it knows every end time
  planner_moving_N     the reflex acts while the plan is made; a thought takes N ticks; a command under way is finished
  planner_moving_cut_N the same, but the reflex's walk stops when the thought ends (timed_grid.play_moving)
"""

from __future__ import annotations

import time
from functools import partial

from fastenough.design.timed_grid import body, forecast, known, reflex, shown
from fastenough.tasks.fire.items import BAG
from fastenough.tasks.fire.skills import Result, Skills
from fastenough.tasks.fire.timed_planner import board_from, moves, plan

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
    if agent.startswith("planner_moving"):
        return run_moving(skills, int(agent.rsplit("_", 1)[1]), "_cut_" in agent, log)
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


def reflex_until(skills: Skills, until: int, cut: bool) -> list:
    """The reflex acts in the simulator until tick `until` (timed_grid.body). cut: its walk stops at the cell it is on
    when the clock reaches `until`, and no pick or drop begins after that. With nothing to do the robot stands."""
    acted = []
    while not skills.over and skills.ticks < until:
        board, s = board_from(skills)
        command = reflex(board, s)
        if command not in dict(moves(board, s, every=True)):
            skills.wait(until - skills.ticks)
            break
        if cut:
            walked = skills.walk(skills.safe if command[0] == "home" else skills.near(command[1]), until=until)
            if not walked.done or skills.ticks >= until:
                break  # the thought ended on the way, or on arrival
            result = skills.drop() if command[0] == "home" else skills.pick(command[1])
        else:
            result = do(skills, command)
        acted.append(command)
        if not result.done:
            break
    return acted


def run_moving(skills: Skills, charge: int, cut: bool, log: list | None = None) -> list:
    """timed_grid.play_moving in the simulator: the plan is made on what is shown when the thought begins, from the
    state the planner expects when it ends; the reflex acts meanwhile; then the plan's first command is done."""
    log = [] if log is None else log
    while not skills.over:
        (board, s), began, clock = board_from(skills), skills.ticks, time.perf_counter()
        seen = forecast(board, s)
        commands = plan(seen, body(seen, s, s.t + charge, cut)[0])[1]
        thought = time.perf_counter() - clock
        acted = reflex_until(skills, began + charge, cut) if charge else []
        log += [(command, None, skills.ticks, Result(0, True, "ok"), 0.0) for command in acted]
        if commands and not skills.over and commands[0] in dict(moves(*board_from(skills), every=True)):
            log.append((commands[0], None, skills.ticks, do(skills, commands[0]), thought))
        elif not acted and skills.ticks == began:
            break
    return log
